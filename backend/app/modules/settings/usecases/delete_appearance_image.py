from typing import Final

from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import NotFoundError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.settings.appearance_storage import delete_appearance_image
from app.modules.settings.dto import (
    AppearanceImageKind,
    AppearanceSettingsDto,
    DeleteAppearanceImageDto,
)
from app.modules.settings.events import AppearanceAction, AppearanceSettingsChangedEvent
from app.modules.settings.repository import SettingsRepository

_ACTIONS: Final[dict[AppearanceImageKind, AppearanceAction]] = {
    AppearanceImageKind.LOGO: "logo_delete",
    AppearanceImageKind.FAVICON: "favicon_delete",
    AppearanceImageKind.APP_ICON: "app_icon_delete",
}


class DeleteAppearanceImageUseCase(UseCase[DeleteAppearanceImageDto, AppearanceSettingsDto]):
    required_permission = Permission.APPEARANCE_IMAGE_DELETE

    def __init__(
        self,
        settings_repository: SettingsRepository,
        config: AppConfig,
        uow: UnitOfWork,
        event_publisher: EventPublisher,
    ) -> None:
        self._settings_repository = settings_repository
        self._config = config
        self._uow = uow
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: DeleteAppearanceImageDto) -> AppearanceSettingsDto:
        async with self._uow:
            meta = await self._settings_repository.find_appearance_image_meta(
                data.target, data.kind
            )
            if meta is None:
                raise NotFoundError(
                    f"Appearance image not set: {data.kind}",
                    code=ErrorCode.APPEARANCE_IMAGE_NOT_SET,
                )
            settings = await self._settings_repository.clear_appearance_image(
                data.target, data.kind
            )
            await self._event_publisher.publish(
                AppearanceSettingsChangedEvent(
                    actor=actor, action=_ACTIONS[data.kind], target=data.target
                )
            )
        delete_appearance_image(self._config.media_dir, data.target, data.kind, meta[0])
        return settings
