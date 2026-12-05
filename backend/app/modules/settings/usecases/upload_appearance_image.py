from typing import Final

from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.settings.appearance_images import check_appearance_image
from app.modules.settings.appearance_storage import delete_appearance_image, save_appearance_image
from app.modules.settings.dto import (
    AppearanceImageKind,
    AppearanceSettingsDto,
    UploadAppearanceImageDto,
)
from app.modules.settings.events import AppearanceAction, AppearanceSettingsChangedEvent
from app.modules.settings.repository import SettingsRepository

_ACTIONS: Final[dict[AppearanceImageKind, AppearanceAction]] = {
    AppearanceImageKind.LOGO: "logo_upload",
    AppearanceImageKind.FAVICON: "favicon_upload",
    AppearanceImageKind.APP_ICON: "app_icon_upload",
}


class UploadAppearanceImageUseCase(UseCase[UploadAppearanceImageDto, AppearanceSettingsDto]):
    required_permission = Permission.APPEARANCE_IMAGE_UPLOAD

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

    async def _execute(self, actor: Actor, data: UploadAppearanceImageDto) -> AppearanceSettingsDto:
        image_format = check_appearance_image(data.kind, data.content_type, data.data)
        async with self._uow:
            existing = await self._settings_repository.find_appearance_image_meta(
                data.target, data.kind
            )
            settings = await self._settings_repository.set_appearance_image(
                data.target, data.kind, data.content_type, image_format.value
            )
            await self._event_publisher.publish(
                AppearanceSettingsChangedEvent(
                    actor=actor, action=_ACTIONS[data.kind], target=data.target
                )
            )
        # files change only after the row commits: a failed commit must not
        # leave the row pointing at a file already overwritten or deleted
        media_dir = self._config.media_dir
        save_appearance_image(media_dir, data.target, data.kind, image_format.value, data.data)
        if existing is not None and existing[0] != image_format.value:
            delete_appearance_image(media_dir, data.target, data.kind, existing[0])
        return settings
