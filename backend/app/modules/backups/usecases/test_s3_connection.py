from dataclasses import fields

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dto import (
    BackupSettingsDto,
    S3ConnectionSettingsDto,
    S3ConnectionTestDto,
)
from app.modules.backups.repository import BackupRepository
from app.modules.backups.s3 import S3Error, probe_bucket_write
from app.modules.backups.s3_settings import (
    require_keys_for_new_endpoint,
    require_s3_connection,
    validate_s3_keys,
)


class TestS3ConnectionUseCase(UseCase[S3ConnectionSettingsDto, S3ConnectionTestDto]):
    required_permission = Permission.BACKUPS_S3_CONNECTION_TEST

    def __init__(self, backup_repository: BackupRepository, uow: UnitOfWork) -> None:
        self._backup_repository = backup_repository
        self._uow = uow

    async def _execute(self, actor: Actor, data: S3ConnectionSettingsDto) -> S3ConnectionTestDto:
        validate_s3_keys(data)
        async with self._uow:
            saved = await self._backup_repository.get_settings()
        require_keys_for_new_endpoint(saved, data)
        values = {
            entry.name: value
            for entry in fields(data)
            if (value := getattr(data, entry.name)) is not None
        }
        settings = BackupSettingsDto.model_validate({**saved.model_dump(), **values})
        require_s3_connection(settings)
        try:
            cleanup_error = await probe_bucket_write(settings)
        except S3Error as error:
            return S3ConnectionTestDto(error=str(error))
        return S3ConnectionTestDto(cleanup_error=cleanup_error)
