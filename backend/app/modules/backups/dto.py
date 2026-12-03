from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final, Optional
from uuid import UUID

from pydantic import BaseModel, SecretStr

from app.core.constants import DEFAULT_PAGE_SIZE
from app.core.dto import BaseDto, TimestampMixin
from app.core.enums import BackupKind, BackupRunStatus, S3AddressingStyle


class BackupSettingsDto(BaseDto, TimestampMixin):
    enabled: bool
    interval_hours: int
    max_files: int
    s3_enabled: bool = False
    s3_addressing_style: S3AddressingStyle = S3AddressingStyle.PATH
    s3_endpoint: Optional[str] = None
    s3_bucket: Optional[str] = None
    s3_region: Optional[str] = None
    s3_access_key: Optional[SecretStr] = None
    s3_secret_key: Optional[SecretStr] = None
    s3_database: bool = True
    s3_assets: bool = False

    @property
    def is_s3_access_key_configured(self) -> bool:
        return bool(self.s3_access_key)

    @property
    def is_s3_secret_key_configured(self) -> bool:
        return bool(self.s3_secret_key)

    @property
    def is_s3_configured(self) -> bool:
        return all(
            (
                self.s3_endpoint,
                self.s3_bucket,
                self.s3_region,
                self.is_s3_access_key_configured,
                self.is_s3_secret_key_configured,
            )
        )

    def uploads_to_s3(self, kind: BackupKind) -> bool:
        return (
            self.enabled
            and self.s3_enabled
            and self.is_s3_configured
            and (self.s3_database if kind is BackupKind.DATABASE else self.s3_assets)
        )

    @property
    def s3_kinds(self) -> list[BackupKind]:
        return [
            kind
            for kind, selected in (
                (BackupKind.DATABASE, self.s3_database),
                (BackupKind.ASSETS, self.s3_assets),
            )
            if selected
        ]


@dataclass(frozen=True, kw_only=True)
class S3ConnectionSettingsDto:
    s3_addressing_style: Optional[S3AddressingStyle] = None
    s3_endpoint: Optional[str] = None
    s3_bucket: Optional[str] = None
    s3_region: Optional[str] = None
    s3_access_key: Optional[str] = field(default=None, repr=False)
    s3_secret_key: Optional[str] = field(default=None, repr=False)


@dataclass(frozen=True, kw_only=True)
class UpdateBackupSettingsDto(S3ConnectionSettingsDto):
    enabled: Optional[bool] = None
    interval_hours: Optional[int] = None
    max_files: Optional[int] = None
    s3_enabled: Optional[bool] = None
    s3_database: Optional[bool] = None
    s3_assets: Optional[bool] = None


@dataclass(frozen=True, kw_only=True)
class S3ConnectionTestDto:
    error: Optional[str] = None
    cleanup_error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass(frozen=True, kw_only=True)
class S3BackupObjectDto:
    key: str
    modified_at: datetime
    size_bytes: int
    etag: str


@dataclass(frozen=True, kw_only=True)
class ListS3BackupsDto:
    kind: BackupKind


@dataclass(frozen=True, kw_only=True)
class StartS3RestoreDto:
    kind: BackupKind
    key: str
    etag: str


class RestoreStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class RestoreJobDto(BaseModel):
    id: UUID
    kind: BackupKind
    status: RestoreStatus
    updated_at: datetime
    error: Optional[str] = None


@dataclass(frozen=True, kw_only=True)
class RunS3RestoreDto:
    restore_id: UUID
    key: str
    etag: str


class BackupRunDto(BaseDto, TimestampMixin):
    id: int
    kind: BackupKind
    status: BackupRunStatus
    file_path: Optional[str] = None
    size_bytes: Optional[int] = None
    checksum_sha256: Optional[str] = None
    triggered_by: Optional[int] = None
    error: Optional[str] = None
    finished_at: Optional[datetime] = None
    s3_uploaded_at: Optional[datetime] = None
    s3_error: Optional[str] = None


@dataclass(frozen=True, kw_only=True)
class CreateBackupRunDto:
    kind: BackupKind
    triggered_by: Optional[int] = None


class BackupStatsDto(BaseDto):
    completed_count: int = 0
    failed_count: int = 0
    total_size_bytes: int = 0
    last_database_backup: Optional[BackupRunDto] = None
    next_run_at: Optional[datetime] = None


@dataclass(frozen=True, kw_only=True)
class ListBackupRunsDto:
    kind: Optional[BackupKind] = None
    status: Optional[BackupRunStatus] = None
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE


class S3UploadMode(StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"


@dataclass(frozen=True, kw_only=True)
class RunBackupDto:
    kind: BackupKind
    run_id: int
    s3_upload: Optional[S3UploadMode] = None


@dataclass(frozen=True, kw_only=True)
class StartBackupRunDto:
    kind: BackupKind
    upload_to_s3: bool = False


# a run older than this was stranded by a killed worker; a real dump finishes well within it
STALE_RUN_AFTER: Final[timedelta] = timedelta(hours=2)
