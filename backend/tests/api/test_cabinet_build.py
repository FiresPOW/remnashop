from datetime import datetime, timedelta, timezone
from typing import AsyncIterator

import httpx
import pytest
from dishka.integrations.fastapi import ContainerMiddleware
from fastapi import FastAPI
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.app import get_app
from app.api.cabinet_build import _recorded, read_cabinet_build
from app.core.config import AppConfig
from app.core.config.cabinet import CabinetConfig
from app.core.constants import API_V1
from app.core.db.uow import UnitOfWork
from app.core.enums import Locale, Role, SessionAudience
from app.core.security import create_access_token, hash_refresh_token
from app.modules.auth.dto import CreateSessionDto
from app.modules.auth.repository import SessionRepository
from app.modules.users.dto import CreateUserDto
from app.modules.users.repository import UserRepository
from tests.fakes.container import make_test_container

_SECRET = "s3cret"
_BUILD = {
    "X-Cabinet-Version": "v1.0.1",
    "X-Cabinet-Commit": "0cba683",
    "X-Cabinet-Branch": "main",
    "X-Cabinet-Build-Time": "2026-12-04T10:00:00Z",
}


def _cabinet_config() -> AppConfig:
    cabinet = CabinetConfig(domain="cabinet.example.com", proxy_secret=SecretStr(_SECRET))
    return AppConfig.get().model_copy(update={"cabinet": cabinet})


@pytest.fixture(scope="module")
def cabinet_app() -> FastAPI:
    app = get_app(_cabinet_config())
    app.add_middleware(ContainerMiddleware)
    return app


@pytest.fixture
async def cabinet_client(
    cabinet_app: FastAPI, session: AsyncSession
) -> AsyncIterator[httpx.AsyncClient]:
    container = make_test_container(session, _cabinet_config())
    cabinet_app.state.dishka_container = container
    _recorded.clear()
    transport = httpx.ASGITransport(app=cabinet_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    await container.close()


async def test_the_proxied_build_is_recorded(
    cabinet_client: httpx.AsyncClient, redis: Redis
) -> None:
    await cabinet_client.get("/health", headers={**_BUILD, "X-Cabinet-Proxy-Secret": _SECRET})

    build = await read_cabinet_build(redis)
    assert build is not None
    assert (build.version, build.commit, build.branch, build.time) == (
        "1.0.1",
        "0cba683",
        "main",
        "2026-12-04T10:00:00Z",
    )


@pytest.mark.parametrize(
    "headers",
    [
        _BUILD,
        {**_BUILD, "X-Cabinet-Proxy-Secret": "wrong"},
        {**_BUILD, "X-Cabinet-Proxy-Secret": _SECRET, "X-Cabinet-Version": "1.0.1<script>"},
    ],
)
async def test_an_unproven_or_malformed_build_is_ignored(
    cabinet_client: httpx.AsyncClient, redis: Redis, headers: dict[str, str]
) -> None:
    await cabinet_client.get("/health", headers=headers)

    assert await read_cabinet_build(redis) is None


async def test_a_malformed_commit_is_dropped(
    cabinet_client: httpx.AsyncClient, redis: Redis
) -> None:
    await cabinet_client.get(
        "/health",
        headers={**_BUILD, "X-Cabinet-Proxy-Secret": _SECRET, "X-Cabinet-Commit": "../evil"},
    )

    build = await read_cabinet_build(redis)
    assert build is not None
    assert build.commit is None


async def test_metadata_shows_the_cabinet_build(
    cabinet_client: httpx.AsyncClient,
    user_repository: UserRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
    config: AppConfig,
) -> None:
    async with uow:
        owner = await user_repository.create(
            CreateUserDto(
                login="buildowner", name="buildowner", role=Role.OWNER, language=Locale.EN
            )
        )
        session = await session_repository.create(
            CreateSessionDto(
                user_id=owner.id,
                refresh_token_hash=hash_refresh_token("cabinet-build"),
                ip_address="127.0.0.1",
                user_agent=None,
                expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                audience=SessionAudience.DASHBOARD,
            )
        )
    token = create_access_token(owner.id, session.id, config.jwt_secret.get_secret_value())
    bearer = {"Authorization": f"Bearer {token}"}

    unknown = await cabinet_client.get(f"{API_V1}/system/metadata", headers=bearer)
    assert unknown.json()["cabinet"]["version"] is None
    assert unknown.json()["cabinet"]["git"]["is_official_build"] is False

    await cabinet_client.get("/health", headers={**_BUILD, "X-Cabinet-Proxy-Secret": _SECRET})
    known = await cabinet_client.get(f"{API_V1}/system/metadata", headers=bearer)

    assert known.json()["cabinet"] == {
        "repository_url": "https://github.com/remnashop/cabinet",
        "version": "1.0.1",
        "git": {
            "commit_sha": "0cba683",
            "commit_date": "2026-12-04T10:00:00Z",
            "branch": "main",
            "is_official_build": True,
        },
    }
