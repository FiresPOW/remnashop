from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, SecretStr, StringConstraints, field_validator

from app.core.constants import S3_ENDPOINT_MAX_LENGTH
from app.core.dto import ResponseModel
from app.core.enums import BackupKind, BackupRunStatus, S3AddressingStyle
from app.modules.backups.dto import RestoreStatus


class BackupSettingsResponse(ResponseModel):
    enabled: bool
    interval_hours: int
    max_files: int
    s3_enabled: bool
    s3_addressing_style: S3AddressingStyle
    s3_endpoint: Optional[str]
    s3_bucket: Optional[str]
    s3_region: Optional[str]
    is_s3_access_key_configured: bool
    is_s3_secret_key_configured: bool
    is_s3_configured: bool
    s3_database: bool
    s3_assets: bool


class S3ConnectionSettingsRequest(BaseModel):
    s3_addressing_style: Optional[S3AddressingStyle] = None
    s3_endpoint: Optional[HttpUrl] = None
    s3_bucket: Optional[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$"),
        ]
    ] = None
    s3_region: Optional[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9-]{0,63}$"),
        ]
    ] = None
    s3_access_key: Optional[SecretStr] = Field(default=None, json_schema_extra={"writeOnly": True})
    s3_secret_key: Optional[SecretStr] = Field(default=None, json_schema_extra={"writeOnly": True})

    @field_validator("s3_endpoint")
    @classmethod
    def validate_s3_endpoint(cls, endpoint: Optional[HttpUrl]) -> Optional[HttpUrl]:
        if endpoint is None:
            return None
        if any(
            part is not None
            for part in (endpoint.username, endpoint.password, endpoint.query, endpoint.fragment)
        ):
            raise ValueError("S3 endpoint must not contain credentials, a query or a fragment")
        if len(str(endpoint)) > S3_ENDPOINT_MAX_LENGTH:
            raise ValueError("S3 endpoint is too long")
        return endpoint


class UpdateBackupSettingsRequest(S3ConnectionSettingsRequest):
    enabled: Optional[bool] = None
    interval_hours: Optional[int] = Field(default=None, ge=1, le=8760)
    max_files: Optional[int] = Field(default=None, ge=1, le=365)
    s3_enabled: Optional[bool] = None
    s3_database: Optional[bool] = None
    s3_assets: Optional[bool] = None


class S3ConnectionTestResponse(ResponseModel):
    ok: bool
    error: Optional[str]
    cleanup_error: Optional[str]


class S3BackupObjectResponse(ResponseModel):
    key: str
    modified_at: datetime
    size_bytes: int
    etag: str


class S3BackupListResponse(ResponseModel):
    items: list[S3BackupObjectResponse]
    total: int


class StartS3RestoreRequest(BaseModel):
    kind: BackupKind
    key: str = Field(min_length=1, max_length=255)
    etag: str = Field(min_length=1, max_length=128, pattern=r'^["A-Za-z0-9_-]+$')


class BackupRestoreJobResponse(ResponseModel):
    id: UUID
    kind: BackupKind
    status: RestoreStatus
    updated_at: datetime
    error: Optional[str]


class CreateBackupRunRequest(BaseModel):
    kind: BackupKind


class BackupRunResponse(ResponseModel):
    id: int
    kind: BackupKind
    status: BackupRunStatus
    size_bytes: Optional[int] = None
    checksum_sha256: Optional[str] = None
    triggered_by: Optional[int] = None
    error: Optional[str] = None
    created_at: datetime
    finished_at: Optional[datetime] = None
    s3_uploaded_at: Optional[datetime] = None
    s3_error: Optional[str] = None


class BackupRunPageResponse(ResponseModel):
    items: list[BackupRunResponse]
    total: int


class S3BackupRunListResponse(ResponseModel):
    items: list[BackupRunResponse]
    total: int


class BackupStatsResponse(ResponseModel):
    completed_count: int
    failed_count: int
    total_size_bytes: int
    last_database_backup: Optional[BackupRunResponse] = None
    next_run_at: Optional[datetime] = None
