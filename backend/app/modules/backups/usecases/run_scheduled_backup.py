from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.enums import BackupKind
from app.core.usecase import UseCase
from app.core.utils.time import datetime_now
from app.modules.backups.dto import (
    STALE_RUN_AFTER,
    BackupSettingsDto,
    CreateBackupRunDto,
    RunBackupDto,
    S3UploadMode,
)
from app.modules.backups.repository import BackupRepository
from app.modules.backups.schedule import backup_due_at, scheduled_kinds
from app.modules.backups.usecases.run_backup import RunBackupUseCase


class RunScheduledBackupUseCase(UseCase[None, None]):
    required_permission = None

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        run_backup_use_case: RunBackupUseCase,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._run_backup_use_case = run_backup_use_case

    async def _execute(self, actor: Actor, data: None) -> None:
        async with self._uow:
            settings = await self._backup_repository.get_settings()
        if settings.enabled:
            for kind in scheduled_kinds(settings):
                await self._run_if_due(settings, kind)

    async def _run_if_due(self, settings: BackupSettingsDto, kind: BackupKind) -> None:
        upload = settings.uploads_to_s3(kind)
        async with self._uow:
            await self._backup_repository.lock_kind(kind)
            now = datetime_now()
            # a failed upload doesn't make the run due again: the next one retries it,
            # and local rotation keeps its history
            latest = await self._backup_repository.find_latest_completed(kind)
            if backup_due_at(settings, latest, now) > now:
                return
            if await self._backup_repository.has_active(kind, started_after=now - STALE_RUN_AFTER):
                return

            run = await self._backup_repository.create_run(CreateBackupRunDto(kind=kind))

        await self._run_backup_use_case.system(
            RunBackupDto(
                kind=kind, run_id=run.id, s3_upload=S3UploadMode.SCHEDULED if upload else None
            )
        )
