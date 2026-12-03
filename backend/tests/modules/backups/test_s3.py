import asyncio
from pathlib import Path
from typing import Optional
from unittest.mock import AsyncMock, Mock, patch

import pytest
from botocore.exceptions import ClientError
from pydantic import SecretStr

from app.core.enums import S3AddressingStyle
from app.modules.backups.dto import BackupSettingsDto
from app.modules.backups.s3 import S3Error, _upload_multipart, probe_bucket_write


async def test_canceled_multipart_is_aborted(tmp_path: Path) -> None:
    archive = tmp_path / "assets.zip"
    archive.write_bytes(b"archive")
    client = AsyncMock()
    client.create_multipart_upload.return_value = {"UploadId": "upload-1"}
    client.upload_part.side_effect = asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await _upload_multipart(
            client, "shop-backups", "assets.zip", archive, archive.stat().st_size
        )

    client.abort_multipart_upload.assert_awaited_once_with(
        Bucket="shop-backups", Key="assets.zip", UploadId="upload-1"
    )
    client.complete_multipart_upload.assert_not_awaited()


@pytest.mark.parametrize("fails", [None, "put", "delete"])
async def test_write_probe_cleans_only_its_own_version(fails: Optional[str]) -> None:
    settings = BackupSettingsDto(
        enabled=False,
        interval_hours=24,
        max_files=7,
        s3_enabled=False,
        s3_addressing_style=S3AddressingStyle.PATH,
        s3_endpoint="https://s3.example.test",
        s3_bucket="shop-backups",
        s3_region="us-east-1",
        s3_access_key=SecretStr("test-key"),
        s3_secret_key=SecretStr("test-secret"),
        s3_database=True,
        s3_assets=False,
    )
    client = AsyncMock()
    client.put_object.return_value = {"VersionId": "test-version"}
    response = {"Error": {"Code": "AccessDenied", "Message": "provider diagnostic with a secret"}}
    if fails == "put":
        client.put_object.side_effect = ClientError(response, "PutObject")
    elif fails == "delete":
        client.delete_object.side_effect = ClientError(response, "DeleteObject")
    context = AsyncMock()
    context.__aenter__.return_value = client
    session = Mock()
    session.create_client.return_value = context

    with patch("aiobotocore.session.get_session", return_value=session):
        if fails == "put":
            with pytest.raises(S3Error, match=r"^S3 request failed: AccessDenied$"):
                await probe_bucket_write(settings)
            client.delete_object.assert_not_awaited()
            return
        outcome = await probe_bucket_write(settings)

    written_key = client.put_object.await_args.kwargs["Key"]
    assert written_key.startswith("remnashop/.connection-test-")
    client.delete_object.assert_awaited_once_with(
        Bucket="shop-backups", Key=written_key, VersionId="test-version"
    )
    assert outcome == (f"S3 request failed: AccessDenied ({written_key})" if fails else None)
