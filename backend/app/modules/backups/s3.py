import asyncio
import re
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING, Final, Optional
from uuid import uuid4

from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
    SSLError,
)

from app.core.enums import BackupKind
from app.modules.backups.dto import BackupSettingsDto, S3BackupObjectDto

if TYPE_CHECKING:
    from types_aiobotocore_s3 import S3Client
    from types_aiobotocore_s3.type_defs import CompletedPartTypeDef

_UPLOAD_TIMEOUT: Final[int] = 45 * 60  # leave time for cleanup before the next hourly tick
_ABORT_TIMEOUT: Final[int] = 15
_PROBE_TIMEOUT: Final[int] = 15
_PROBE_CLEANUP_TIMEOUT: Final[int] = 5
_LIST_TIMEOUT: Final[int] = 30
_MAX_LIST_PAGES: Final[int] = 100
_DOWNLOAD_CHUNK: Final[int] = 1024 * 1024
_KEY_PREFIX: Final[str] = "remnashop/"
_CHUNK_SIZE: Final[int] = 16 * 1024 * 1024
_MAX_PARTS: Final[int] = 10000  # S3's multipart limit
_ERROR_CODE: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]{1,64}")
_BACKUP_NAMES: Final[dict[BackupKind, re.Pattern[str]]] = {
    BackupKind.DATABASE: re.compile(r"DATABASE_[0-9-]{10}_[0-9-]{8}_[0-9]{1,20}\.dump"),
    BackupKind.ASSETS: re.compile(r"ASSETS_[0-9-]{10}_[0-9-]{8}_[0-9]{1,20}\.zip"),
}


class S3Error(RuntimeError):
    """Message safe to show in the dashboard."""


def _failure_reason(error: Exception) -> str:
    if isinstance(error, (TimeoutError, ConnectTimeoutError, ReadTimeoutError)):
        return "S3 request timed out"
    if isinstance(error, SSLError):
        return "S3 endpoint TLS certificate validation failed"
    if isinstance(error, EndpointConnectionError):
        return "Could not reach the S3 endpoint"
    if isinstance(error, ClientError):
        code = str(error.response.get("Error", {}).get("Code", ""))
        detail = code if _ERROR_CODE.fullmatch(code) else "provider error"
        return f"S3 request failed: {detail}"
    # provider exception text may carry signed URLs or credentials
    return f"S3 request failed: {type(error).__name__}"


@asynccontextmanager
async def _s3_client(settings: BackupSettingsDto) -> AsyncIterator[tuple["S3Client", str]]:
    bucket = settings.s3_bucket
    access_key = settings.s3_access_key
    secret_key = settings.s3_secret_key
    if not (bucket and access_key and secret_key and settings.s3_endpoint and settings.s3_region):
        raise S3Error("S3 connection settings are incomplete")

    # imported here: aiobotocore adds ~55 MB to every process that loads it
    from aiobotocore.config import AioConfig  # noqa: PLC0415
    from aiobotocore.session import get_session  # noqa: PLC0415

    client_config = AioConfig(
        signature_version="s3v4",
        s3={"addressing_style": settings.s3_addressing_style.value},
        connect_timeout=10,
        read_timeout=60,
        retries={"mode": "standard", "total_max_attempts": 3},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    )
    try:
        async with get_session().create_client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            region_name=settings.s3_region,
            aws_access_key_id=access_key.get_secret_value(),
            aws_secret_access_key=secret_key.get_secret_value(),
            config=client_config,
        ) as client:
            yield client, bucket
    except S3Error:
        raise
    except Exception as error:
        raise S3Error(_failure_reason(error)) from None


def is_backup_key(key: str, kind: BackupKind) -> bool:
    return key.startswith(_KEY_PREFIX) and bool(
        _BACKUP_NAMES[kind].fullmatch(key.removeprefix(_KEY_PREFIX))
    )


async def list_backup_objects(
    settings: BackupSettingsDto, kind: BackupKind
) -> list[S3BackupObjectDto]:
    objects: list[S3BackupObjectDto] = []
    async with _s3_client(settings) as (client, bucket), asyncio.timeout(_LIST_TIMEOUT):
        pages = client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=f"{_KEY_PREFIX}{kind.value}_"
        )
        page_count = 0
        async for page in pages:
            page_count += 1
            if page_count > _MAX_LIST_PAGES:
                raise S3Error("Too many S3 backup objects to list")
            for entry in page.get("Contents", []):
                key = entry.get("Key", "")
                if is_backup_key(key, kind) and entry.get("ETag") and entry.get("Size", 0) > 0:
                    objects.append(
                        S3BackupObjectDto(
                            key=key,
                            modified_at=entry["LastModified"],
                            size_bytes=entry["Size"],
                            etag=entry["ETag"],
                        )
                    )
    return sorted(objects, key=lambda item: (item.modified_at, item.key), reverse=True)


async def download_backup_object(
    settings: BackupSettingsDto, key: str, etag: str, path: Path
) -> None:
    async with _s3_client(settings) as (client, bucket), asyncio.timeout(_UPLOAD_TIMEOUT):
        response = await client.get_object(Bucket=bucket, Key=key, IfMatch=etag)
        body = response["Body"]
        async with body:
            length = response["ContentLength"]
            if length <= 0 or length >= shutil.disk_usage(path.parent).free:
                raise S3Error("The archive is empty or there is not enough local disk space")
            downloaded = 0
            with path.open("wb") as stream:
                while downloaded < length:
                    chunk = await body.read(min(_DOWNLOAD_CHUNK, length - downloaded))
                    if not chunk:
                        raise S3Error("The S3 download was incomplete")
                    stream.write(chunk)
                    downloaded += len(chunk)


async def upload_backup(settings: BackupSettingsDto, path: Path) -> None:
    key = f"{_KEY_PREFIX}{path.name}"
    async with _s3_client(settings) as (client, bucket), asyncio.timeout(_UPLOAD_TIMEOUT):
        size = path.stat().st_size
        if size <= _CHUNK_SIZE:
            body = await asyncio.to_thread(_read_part, path, 0, size)
            await client.put_object(Bucket=bucket, Key=key, Body=body)
        else:
            await _upload_multipart(client, bucket, key, path, size)


async def probe_bucket_write(settings: BackupSettingsDto) -> Optional[str]:
    key = f"{_KEY_PREFIX}.connection-test-{uuid4().hex}"
    async with _s3_client(settings) as (client, bucket):
        async with asyncio.timeout(_PROBE_TIMEOUT):
            result = await client.put_object(
                Bucket=bucket, Key=key, Body=b"Remnashop S3 write test"
            )
        try:
            async with asyncio.timeout(_PROBE_CLEANUP_TIMEOUT):
                await _delete_probe_object(client, bucket, key, result.get("VersionId"))
        except Exception as error:
            # a write-only credential is enough for backups; a denied delete is only a warning
            return f"{_failure_reason(error)} ({key})"
    return None


async def _delete_probe_object(
    client: "S3Client", bucket: str, key: str, version: Optional[str]
) -> None:
    if not version:
        await client.delete_object(Bucket=bucket, Key=key)
        return
    try:
        await client.delete_object(Bucket=bucket, Key=key, VersionId=version)
    except ClientError as error:
        # S3-compatible stores without versioning (Cloudflare R2) answer a versioned delete
        # with NotImplemented even though they return a version id on write
        if error.response.get("Error", {}).get("Code") != "NotImplemented":
            raise
        await client.delete_object(Bucket=bucket, Key=key)


def _read_part(path: Path, offset: int, length: int) -> bytes:
    with path.open("rb") as stream:
        stream.seek(offset)
        body = stream.read(length)
    if len(body) != length:
        raise OSError("Backup archive size changed during upload")
    return body


async def _upload_multipart(
    client: "S3Client", bucket: str, key: str, path: Path, size: int
) -> None:
    # one part at a time: bounded memory, no orphaned transfers on cancel
    chunk_size = max(_CHUNK_SIZE, (size + _MAX_PARTS - 1) // _MAX_PARTS)
    upload = await client.create_multipart_upload(Bucket=bucket, Key=key)
    upload_id = upload["UploadId"]
    parts: list[CompletedPartTypeDef] = []
    try:
        for number, offset in enumerate(range(0, size, chunk_size), start=1):
            body = await asyncio.to_thread(_read_part, path, offset, min(chunk_size, size - offset))
            part = await client.upload_part(
                Bucket=bucket, Key=key, UploadId=upload_id, PartNumber=number, Body=body
            )
            parts.append({"PartNumber": number, "ETag": part["ETag"]})
        await client.complete_multipart_upload(
            Bucket=bucket, Key=key, UploadId=upload_id, MultipartUpload={"Parts": parts}
        )
    except (Exception, asyncio.CancelledError):
        with suppress(Exception):
            async with asyncio.timeout(_ABORT_TIMEOUT):
                await client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)
        raise
