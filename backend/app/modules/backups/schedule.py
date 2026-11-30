from datetime import datetime, timedelta
from typing import Optional

from app.core.enums import BackupKind
from app.modules.backups.dto import BackupRunDto, BackupSettingsDto


def scheduled_kinds(settings: BackupSettingsDto) -> tuple[BackupKind, ...]:
    if settings.uploads_to_s3(BackupKind.ASSETS):
        return (BackupKind.DATABASE, BackupKind.ASSETS)
    return (BackupKind.DATABASE,)


def backup_due_at(
    settings: BackupSettingsDto, latest: Optional[BackupRunDto], now: datetime
) -> datetime:
    if latest is not None and latest.finished_at is not None:
        return max(now, latest.finished_at + timedelta(hours=settings.interval_hours))
    return now
