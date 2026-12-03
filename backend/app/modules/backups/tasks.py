from typing import Final
from uuid import UUID

from dishka.integrations.taskiq import FromDishka, inject
from loguru import logger
from redis.asyncio import Redis

from app.core.broker import broker
from app.core.enums import BackupKind
from app.core.utils.lock import cron_lock
from app.modules.backups.dto import RunBackupDto, RunS3RestoreDto, S3UploadMode
from app.modules.backups.usecases import (
    RecoverMediaCutoverUseCase,
    RunBackupUseCase,
    RunS3RestoreUseCase,
    RunScheduledBackupUseCase,
)

_AUTO_BACKUP_LOCK_TTL_S: Final[int] = 55 * 60  # under the hourly cron interval


@broker.task(backup_restore=True)
@inject(patch_module=True)
async def restore_s3_task(
    restore_id: str, key: str, etag: str, use_case: FromDishka[RunS3RestoreUseCase]
) -> None:
    await use_case.system(RunS3RestoreDto(restore_id=UUID(restore_id), key=key, etag=etag))


# labeled as a restore: the cutover journal holds every other task off
@broker.task(backup_restore=True, schedule=[{"cron": "*/5 * * * *"}])
@inject(patch_module=True)
async def recover_media_cutover_task(use_case: FromDishka[RecoverMediaCutoverUseCase]) -> None:
    await use_case.system()


@broker.task
@inject(patch_module=True)
async def run_backup_task(
    kind: str, run_id: int, use_case: FromDishka[RunBackupUseCase], *, upload_to_s3: bool = False
) -> None:
    await use_case.system(
        RunBackupDto(
            kind=BackupKind(kind),
            run_id=run_id,
            s3_upload=S3UploadMode.MANUAL if upload_to_s3 else None,
        )
    )


@broker.task(schedule=[{"cron": "0 * * * *"}])
@inject(patch_module=True)
async def auto_backup_task(
    use_case: FromDishka[RunScheduledBackupUseCase], redis: FromDishka[Redis]
) -> None:
    async with cron_lock(redis, "auto_backup", ttl_seconds=_AUTO_BACKUP_LOCK_TTL_S) as acquired:
        if not acquired:
            logger.debug("auto_backup_task already running, skipping this tick")
            return
        await use_case.system()
