from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dto import BackupRunDto, StartBackupRunDto
from app.modules.backups.repository import BackupRepository
from app.modules.backups.s3_settings import require_s3_connection
from app.modules.backups.usecases.create_backup_run import CreateBackupRunUseCase


class CreateS3BackupRunsUseCase(UseCase[None, tuple[list[BackupRunDto], int]]):
    required_permission = Permission.BACKUPS_RUN_S3_CREATE

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        create_backup_run_use_case: CreateBackupRunUseCase,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._create_backup_run_use_case = create_backup_run_use_case

    async def _execute(self, actor: Actor, data: None) -> tuple[list[BackupRunDto], int]:
        async with self._uow:
            settings = await self._backup_repository.get_settings(for_update=True)
            if not settings.s3_enabled:
                raise ValidationError("S3 backups are disabled", code=ErrorCode.BACKUP_S3_DISABLED)
            require_s3_connection(settings)
            kinds = settings.s3_kinds
            if not kinds:
                raise ValidationError(
                    "Select at least one backup type for S3",
                    code=ErrorCode.BACKUP_S3_CONTENT_REQUIRED,
                )
            # a busy kind rolls back the whole request, the other kind's dispatch included
            runs = [
                await self._create_backup_run_use_case(
                    actor, StartBackupRunDto(kind=kind, upload_to_s3=True)
                )
                for kind in kinds
            ]
        logger.info(f"{actor.log} Started manual S3 backup")
        return runs, len(runs)
