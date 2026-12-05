from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.settings.dto import ReviewAccessDto
from app.modules.settings.repository import SettingsRepository
from app.modules.settings.review_access import review_access_view
from app.modules.users import UserRepository


class GetReviewAccessUseCase(UseCase[None, ReviewAccessDto]):
    required_permission = Permission.CABINET_REVIEW_ACCESS_VIEW

    def __init__(
        self,
        settings_repository: SettingsRepository,
        user_repository: UserRepository,
        uow: UnitOfWork,
        config: AppConfig,
    ) -> None:
        self._settings_repository = settings_repository
        self._user_repository = user_repository
        self._uow = uow
        self._config = config

    async def _execute(self, actor: Actor, data: None) -> ReviewAccessDto:
        async with self._uow:
            settings = await self._settings_repository.get_cabinet_auth_settings()
            access = await self._settings_repository.get_access_settings()
            account = await self._user_repository.find_review_account()
        return review_access_view(settings, access, self._config, account is not None)
