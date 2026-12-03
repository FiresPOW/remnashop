import asyncio
from pathlib import Path
from typing import Optional
from unittest.mock import AsyncMock, Mock, call, patch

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


def _probe_settings() -> BackupSettingsDto:
    return BackupSettingsDto(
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


async def _run_probe(client: AsyncMock) -> Optional[str]:
    context = AsyncMock()
    context.__aenter__.return_value = client
    session = Mock()
    session.create_client.return_value = context
    with patch("aiobotocore.session.get_session", return_value=session):
        return await probe_bucket_write(_probe_settings())


@pytest.mark.parametrize("second_fails", [False, True])
async def test_write_probe_retries_without_version_when_store_lacks_versioning(
    second_fails: bool,
) -> None:
    client = AsyncMock()
    client.put_object.return_value = {"VersionId": "ignored-version"}
    not_implemented = {"Error": {"Code": "NotImplemented", "Message": "diagnostic"}}
    denied = {"Error": {"Code": "AccessDenied", "Message": "diagnostic"}}
    client.delete_object.side_effect = [
        ClientError(not_implemented, "DeleteObject"),
        ClientError(denied, "DeleteObject") if second_fails else {},
    ]

    outcome = await _run_probe(client)

    key = client.put_object.await_args.kwargs["Key"]
    assert client.delete_object.await_args_list == [
        call(Bucket="shop-backups", Key=key, VersionId="ignored-version"),
        call(Bucket="shop-backups", Key=key),
    ]
    assert outcome == (f"S3 request failed: AccessDenied ({key})" if second_fails else None)


async def test_write_probe_does_not_retry_a_denied_versioned_delete() -> None:
    # on a versioned bucket a delete without the version only adds a delete marker
    client = AsyncMock()
    client.put_object.return_value = {"VersionId": "test-version"}
    denied = {"Error": {"Code": "AccessDenied", "Message": "diagnostic"}}
    client.delete_object.side_effect = ClientError(denied, "DeleteObject")

    outcome = await _run_probe(client)

    client.delete_object.assert_awaited_once()
    assert client.delete_object.await_args.kwargs["VersionId"] == "test-version"
    assert outcome is not None and "AccessDenied" in outcome


async def test_write_probe_deletes_unversioned_object_by_key() -> None:
    client = AsyncMock()
    client.put_object.return_value = {}

    assert await _run_probe(client) is None

    key = client.put_object.await_args.kwargs["Key"]
    client.delete_object.assert_awaited_once_with(Bucket="shop-backups", Key=key)
