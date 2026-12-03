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
        # counted from the hour the last run finished in: a run ending at 15:00:01
        # would otherwise miss the next 15:00 tick and slip an hour every time
        finished_hour = latest.finished_at.replace(minute=0, second=0, microsecond=0)
        return max(now, finished_hour + timedelta(hours=settings.interval_hours))
    return now
