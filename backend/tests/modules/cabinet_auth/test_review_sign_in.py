from datetime import datetime, timedelta
from typing import Any

import httpx

from app.core.constants import API_V1
from app.core.db.uow import UnitOfWork
from app.core.enums import SessionAudience
from app.core.utils.time import datetime_now
from app.modules.auth.repository import SessionRepository
from app.modules.auth.session_cookies import SESSION_COOKIES
from app.modules.settings.repository import SettingsRepository
from app.modules.users.dto import CreateUserDto, UserDto
from app.modules.users.repository import UserRepository

_URL = f"{API_V1}/auth/review"
_LOGIN = "review-abc123"
_PASSWORD = "Sup3rSecretPassw0rd"


async def _review_access(
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    uow: UnitOfWork,
    expires_at: datetime,
    **changes: Any,
) -> UserDto:
    async with uow:
        user = await user_repository.create(
            CreateUserDto(name="Проверка магазина", is_review_account=True, **changes)
        )
        await settings_repository.set_review_access(_LOGIN, _PASSWORD, expires_at)
    return user


async def _sign_in(client: httpx.AsyncClient, login: str, password: str) -> httpx.Response:
    return await client.post(_URL, json={"login": login, "password": password})


async def test_signs_in_with_issued_credentials(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    uow: UnitOfWork,
) -> None:
    await _review_access(
        user_repository, settings_repository, uow, datetime_now() + timedelta(days=30)
    )

    response = await _sign_in(client, _LOGIN, _PASSWORD)

    assert response.status_code == 200, response.text
    assert response.json()["access_token"]
    assert SESSION_COOKIES[SessionAudience.CABINET].refresh in response.cookies


async def test_wrong_login_wrong_password_and_disabled_fail_alike(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    uow: UnitOfWork,
) -> None:
    await _review_access(
        user_repository, settings_repository, uow, datetime_now() + timedelta(days=30)
    )
    wrong_login = await _sign_in(client, "review-zzz999", _PASSWORD)
    wrong_password = await _sign_in(client, _LOGIN, "not the password")
    async with uow:
        await settings_repository.set_review_access(None, None, None)
    disabled = await _sign_in(client, _LOGIN, _PASSWORD)

    answers = {
        (r.status_code, r.json()["code"], r.json()["detail"])
        for r in (wrong_login, wrong_password, disabled)
    }
    assert answers == {(401, "INVALID_CREDENTIALS", "Invalid login or password")}


async def test_expired_access_is_refused(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    uow: UnitOfWork,
) -> None:
    await _review_access(
        user_repository, settings_repository, uow, datetime_now() - timedelta(minutes=1)
    )

    response = await _sign_in(client, _LOGIN, _PASSWORD)

    assert (response.status_code, response.json()["code"]) == (401, "INVALID_CREDENTIALS")


async def test_session_does_not_outlive_the_access(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
) -> None:
    expires_at = datetime_now() + timedelta(days=1)
    user = await _review_access(user_repository, settings_repository, uow, expires_at)

    response = await _sign_in(client, _LOGIN, _PASSWORD)

    assert response.status_code == 200
    (session,) = await session_repository.list_active_by_user(user.id)
    assert session.expires_at <= expires_at + timedelta(seconds=1)


async def test_last_second_sign_in_still_gets_a_live_session(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
) -> None:
    user = await _review_access(
        user_repository, settings_repository, uow, datetime_now() + timedelta(milliseconds=900)
    )

    response = await _sign_in(client, _LOGIN, _PASSWORD)

    assert response.status_code == 200
    assert len(await session_repository.list_active_by_user(user.id)) == 1


async def test_blocked_review_account_is_refused(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    settings_repository: SettingsRepository,
    uow: UnitOfWork,
) -> None:
    await _review_access(
        user_repository,
        settings_repository,
        uow,
        datetime_now() + timedelta(days=30),
        is_blocked=True,
    )

    response = await _sign_in(client, _LOGIN, _PASSWORD)

    assert (response.status_code, response.json()["code"]) == (403, "USER_BLOCKED")
