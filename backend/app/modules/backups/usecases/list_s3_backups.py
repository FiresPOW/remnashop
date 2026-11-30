from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dto import ListS3BackupsDto, S3BackupObjectDto
from app.modules.backups.repository import BackupRepository
from app.modules.backups.s3 import S3UploadError, list_backup_objects
from app.modules.backups.s3_settings import require_s3_connection


class ListS3BackupsUseCase(UseCase[ListS3BackupsDto, tuple[list[S3BackupObjectDto], int]]):
    required_permission = Permission.BACKUPS_RESTORE

    def __init__(self, backup_repository: BackupRepository, uow: UnitOfWork) -> None:
        self._backup_repository = backup_repository
        self._uow = uow

    async def _execute(
        self, actor: Actor, data: ListS3BackupsDto
    ) -> tuple[list[S3BackupObjectDto], int]:
        async with self._uow:
            settings = await self._backup_repository.get_settings()
        require_s3_connection(settings)
        try:
            items = await list_backup_objects(settings, data.kind)
        except S3UploadError as error:
            raise ValidationError(str(error), code=ErrorCode.BACKUP_S3_LIST_FAILED) from error
        return items, len(items)
