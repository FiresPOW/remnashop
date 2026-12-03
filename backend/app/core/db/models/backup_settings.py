from typing import Optional

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import S3_ENDPOINT_MAX_LENGTH
from app.core.db.base import BaseSql
from app.core.db.encrypted_string import EncryptedString
from app.core.db.timestamp import TimestampMixin
from app.core.enums import S3AddressingStyle


class BackupSettings(BaseSql, TimestampMixin):
    __tablename__ = "backup_settings"

    id: Mapped[int] = mapped_column(primary_key=True)

    enabled: Mapped[bool] = mapped_column(Boolean(), default=False, server_default="false")
    interval_hours: Mapped[int] = mapped_column(default=24, server_default="24")
    max_files: Mapped[int] = mapped_column(default=7, server_default="7")

    s3_enabled: Mapped[bool] = mapped_column(default=False, server_default="false")
    s3_addressing_style: Mapped[S3AddressingStyle] = mapped_column(
        String(7), default=S3AddressingStyle.PATH, server_default=S3AddressingStyle.PATH
    )
    s3_endpoint: Mapped[Optional[str]] = mapped_column(String(S3_ENDPOINT_MAX_LENGTH))
    s3_bucket: Mapped[Optional[str]] = mapped_column(String(63))
    s3_region: Mapped[Optional[str]] = mapped_column(String(64))
    s3_access_key: Mapped[Optional[str]] = mapped_column(EncryptedString())
    s3_secret_key: Mapped[Optional[str]] = mapped_column(EncryptedString())
    s3_database: Mapped[bool] = mapped_column(default=True, server_default="true")
    s3_assets: Mapped[bool] = mapped_column(default=False, server_default="false")
