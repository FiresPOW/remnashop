import secrets
import string
from datetime import timedelta
from typing import Final

from loguru import logger

from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.enums import Locale
from app.core.ports import EventPublisher
from app.core.security import generate_password
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.core.utils.time import datetime_now
from app.modules.settings.dto import ReviewAccessDto
from app.modules.settings.events import CabinetReviewAccessChangedEvent
from app.modules.settings.repository import SettingsRepository
from app.modules.settings.review_access import review_access_view
from app.modules.users import (
    CabinetSignInMethod,
    RegisterCabinetUserDto,
    RegisterCabinetUserUseCase,
    SessionRevoker,
    UserRepository,
)

_ACCOUNT_NAME: Final[str] = "Проверка магазина"
_LOGIN_PREFIX: Final[str] = "review-"
_LOGIN_SUFFIX_LENGTH: Final[int] = 6
_LOGIN_ALPHABET: Final[str] = string.ascii_lowercase + string.digits
_PASSWORD_LENGTH: Final[int] = 16
# long enough for a payment provider's review, short enough not to be forgotten
_ACCESS_TTL: Final[timedelta] = timedelta(days=30)


class IssueReviewAccessUseCase(UseCase[None, ReviewAccessDto]):
    """Creates the site-review account on first use and gives it a new login and
    password; earlier credentials and sessions stop working."""

    required_permission = Permission.CABINET_REVIEW_ACCESS_ISSUE

    def __init__(
        self,
        settings_repository: SettingsRepository,
        user_repository: UserRepository,
        register_cabinet_user_use_case: RegisterCabinetUserUseCase,
        session_revoker: SessionRevoker,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
        config: AppConfig,
    ) -> None:
        self._settings_repository = settings_repository
        self._user_repository = user_repository
        self._register_cabinet_user_use_case = register_cabinet_user_use_case
        self._session_revoker = session_revoker
        self._event_publisher = event_publisher
        self._uow = uow
        self._config = config

    async def _execute(self, actor: Actor, data: None) -> ReviewAccessDto:
        async with self._uow:
            account = await self._user_repository.find_review_account()
            if account is None:
                account = await self._register_cabinet_user_use_case.system(
                    RegisterCabinetUserDto(
                        name=_ACCOUNT_NAME,
                        language=Locale.EN,
                        method=CabinetSignInMethod.REVIEW,
                        is_review_account=True,
                    )
                )
            login = _LOGIN_PREFIX + "".join(
                secrets.choice(_LOGIN_ALPHABET) for _ in range(_LOGIN_SUFFIX_LENGTH)
            )
            settings = await self._settings_repository.set_review_access(
                login, generate_password(_PASSWORD_LENGTH), datetime_now() + _ACCESS_TTL
            )
            access = await self._settings_repository.get_access_settings()
            await self._session_revoker.revoke_all_by_user(account.id)
            await self._event_publisher.publish(
                CabinetReviewAccessChangedEvent(actor=actor, action="issue")
            )
        logger.info(f"{actor.log} Issued site review access for {account.log}")
        return review_access_view(settings, access, self._config, account_exists=True)
