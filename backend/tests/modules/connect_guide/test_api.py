import datetime
from datetime import timedelta, timezone
from typing import AsyncIterator, Optional

import httpx
import pytest
from dishka import AsyncContainer
from fastapi import FastAPI

from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.enums import Locale, Role, SessionAudience
from app.core.security import create_access_token, hash_password, hash_refresh_token
from app.modules.auth.dto import CreateSessionDto
from app.modules.auth.repository import SessionRepository
from app.modules.users.dto import CreateUserDto, UserDto
from app.modules.users.repository import UserRepository


@pytest.fixture
async def client(
    test_container: AsyncContainer, api_app: FastAPI
) -> AsyncIterator[httpx.AsyncClient]:
    # same fixture as tests/modules/users/test_admin_router.py
    app = api_app
    app.state.dishka_container = test_container
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


async def _issue_token(
    user_id: int, session_repository: SessionRepository, config: AppConfig
) -> str:
    session = await session_repository.create(
        CreateSessionDto(
            user_id=user_id,
            refresh_token_hash=hash_refresh_token("test-refresh-token"),
            ip_address="127.0.0.1",
            user_agent=None,
            expires_at=datetime.datetime.now(timezone.utc) + timedelta(days=30),
            audience=SessionAudience.DASHBOARD,
        )
    )
    return create_access_token(user_id, session.id, config.jwt_secret.get_secret_value())


async def _create_user(
    user_repository: UserRepository,
    uow: UnitOfWork,
    config: AppConfig,
    role: Role,
    login: str,
    revokes: Optional[list[str]] = None,
) -> UserDto:
    async with uow:
        user = await user_repository.create(
            CreateUserDto(
                login=login,
                password_hash=await hash_password("x", config.crypt_key.get_secret_value()),
                name=login,
                role=role,
                language=Locale.EN,
                permission_revokes=revokes,
            )
        )
        await uow.commit()
    return user


@pytest.fixture
async def owner_headers(
    user_repository: UserRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
    config: AppConfig,
) -> dict[str, str]:
    owner = await _create_user(user_repository, uow, config, Role.OWNER, "cgowner")
    return {"Authorization": f"Bearer {await _issue_token(owner.id, session_repository, config)}"}


async def test_list_update_settings_flow(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    listed = await client.get("/api/v1/connect-guides", headers=owner_headers)
    assert listed.status_code == 200
    primary = listed.json()["items"][0]
    assert primary["is_primary"] is True

    detail = await client.get(f"/api/v1/connect-guides/{primary['id']}", headers=owner_headers)
    catalog = detail.json()["catalog"]
    updated = await client.put(
        f"/api/v1/connect-guides/{primary['id']}",
        json={"name": primary["name"], "catalog": catalog},
        headers=owner_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["panel_state"] in {"SYNCED", "UNREACHABLE", "NOT_PUSHED", "MISSING"}

    switched = await client.put(
        "/api/v1/connect-guides/settings", json={"enabled": False}, headers=owner_headers
    )
    assert switched.json() == {"enabled": False}
    after = await client.get("/api/v1/connect-guides", headers=owner_headers)
    assert after.json()["enabled"] is False


async def test_primary_cannot_be_deleted(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    primary = (await client.get("/api/v1/connect-guides", headers=owner_headers)).json()["items"][0]
    response = await client.delete(f"/api/v1/connect-guides/{primary['id']}", headers=owner_headers)
    assert response.status_code == 409
    assert response.json()["code"] == "CONNECT_GUIDE_PRIMARY_LOCKED"


async def test_detail_needs_its_own_permission(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
    config: AppConfig,
) -> None:
    admin = await _create_user(
        user_repository, uow, config, Role.ADMIN, "cgadmin", ["CONNECT_GUIDE_DETAIL_VIEW"]
    )
    headers = {
        "Authorization": f"Bearer {await _issue_token(admin.id, session_repository, config)}"
    }
    response = await client.get("/api/v1/connect-guides/1", headers=headers)
    assert response.status_code == 403
