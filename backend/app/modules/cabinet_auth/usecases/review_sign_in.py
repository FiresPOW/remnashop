import hmac
import math
from typing import Optional

from app.core.constants import TTL_30D
from app.core.db.uow import UnitOfWork
from app.core.enums import Locale
from app.core.error_codes import ErrorCode
from app.core.exceptions import AuthenticationError
from app.core.utils.time import datetime_now
from app.modules.auth import IssuedSession
from app.modules.cabinet_auth.sign_in import CabinetSignIn
from app.modules.settings import SettingsRepository
from app.modules.users import CabinetSignInMethod, UserDto, UserRepository


def _matches(given: str, expected: Optional[str]) -> bool:
    return hmac.compare_digest(given.encode(), (expected or "").encode())


class ReviewSignInUseCase:
    """The site-review account's login and password, issued from the dashboard."""

    def __init__(
        self,
        settings_repository: SettingsRepository,
        user_repository: UserRepository,
        sign_in: CabinetSignIn,
        uow: UnitOfWork,
    ) -> None:
        self._settings_repository = settings_repository
        self._user_repository = user_repository
        self._sign_in = sign_in
        self._uow = uow

    async def execute(
        self,
        login: str,
        password: str,
        client_ip: str,
        user_agent: Optional[str],
        legal_locale: Optional[Locale] = None,
    ) -> tuple[UserDto, IssuedSession]:
        async with self._uow:
            settings = await self._settings_repository.get_cabinet_auth_settings()
            account = await self._user_repository.find_review_account()
        now = datetime_now()
        expected_password = (
            settings.review_password.get_secret_value() if settings.review_password else None
        )
        # both compared every time, so the answer's timing says nothing about which was wrong
        login_ok = _matches(login, settings.review_login)
        password_ok = _matches(password, expected_password)
        if (
            account is None
            or settings.review_expires_at is None
            or not settings.is_review_access_active(now)
            or not (login_ok and password_ok)
        ):
            raise AuthenticationError(
                "Invalid login or password", code=ErrorCode.INVALID_CREDENTIALS
            )
        # the session ends with the access, not a month after it
        ttl = min(TTL_30D, math.ceil((settings.review_expires_at - now).total_seconds()))
        return await self._sign_in.issue_for(
            account,
            client_ip,
            user_agent,
            CabinetSignInMethod.REVIEW,
            session_ttl=ttl,
            legal_locale=legal_locale,
        )
