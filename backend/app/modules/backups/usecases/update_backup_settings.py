from dataclasses import fields

from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.events import changed_fields
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dto import BackupSettingsDto, UpdateBackupSettingsDto
from app.modules.backups.events import BackupChangedEvent
from app.modules.backups.repository import BackupRepository
from app.modules.backups.s3_settings import (
    require_keys_for_new_endpoint,
    require_s3_connection,
    validate_s3_keys,
)


class UpdateBackupSettingsUseCase(UseCase[UpdateBackupSettingsDto, BackupSettingsDto]):
    required_permission = Permission.BACKUPS_SETTINGS_MANAGE

    def __init__(
        self, backup_repository: BackupRepository, uow: UnitOfWork, event_publisher: EventPublisher
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: UpdateBackupSettingsDto) -> BackupSettingsDto:
        validate_s3_keys(data)
        async with self._uow:
            before = await self._backup_repository.get_settings(for_update=True)
            require_keys_for_new_endpoint(before, data)
            settings = await self._backup_repository.update_settings(data)
            if settings.s3_enabled:
                require_s3_connection(settings)
                if not settings.s3_database and not settings.s3_assets:
                    raise ValidationError(
                        "Select at least one backup type for S3",
                        code=ErrorCode.BACKUP_S3_CONTENT_REQUIRED,
                    )
            await self._event_publisher.publish(
                BackupChangedEvent(
                    actor=actor,
                    action="settings",
                    changed_fields=changed_fields(before, settings, (f.name for f in fields(data))),
                )
            )
        logger.info(f"{actor.log} Updated backup settings")
        return settings
