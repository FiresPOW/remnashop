from functools import partial

from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dispatch import RunBackupDispatch
from app.modules.backups.dto import BackupRunDto
from app.modules.backups.repository import BackupRepository
from app.modules.backups.run_start import create_backup_run
from app.modules.backups.s3_settings import require_s3_connection


class CreateS3BackupRunsUseCase(UseCase[None, list[BackupRunDto]]):
    required_permission = Permission.BACKUPS_RUN_S3_CREATE

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        run_backup_dispatch: RunBackupDispatch,
        event_publisher: EventPublisher,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._run_backup_dispatch = run_backup_dispatch
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: None) -> list[BackupRunDto]:
        async with self._uow:
            settings = await self._backup_repository.get_settings(for_update=True)
            if not settings.s3_enabled:
                raise ValidationError("S3 backups are disabled", code=ErrorCode.BACKUP_S3_DISABLED)
            require_s3_connection(settings)
            if not settings.s3_kinds:
                raise ValidationError(
                    "Select at least one backup type for S3",
                    code=ErrorCode.BACKUP_S3_CONTENT_REQUIRED,
                )
            runs = []
            # a busy kind rolls back the whole request, the other kind's dispatch included
            for kind in settings.s3_kinds:
                run = await create_backup_run(
                    self._backup_repository, self._event_publisher, actor, kind
                )
                await self._uow.after_commit(
                    partial(
                        self._run_backup_dispatch.kiq,
                        kind=kind.value,
                        run_id=run.id,
                        upload_to_s3=True,
                    )
                )
                runs.append(run)
        logger.info(f"{actor.log} Enqueued S3 backup runs {[run.id for run in runs]}")
        return runs
