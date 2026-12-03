import datetime
from datetime import timedelta, timezone
from typing import AsyncIterator
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from dishka import AsyncContainer, Provider, Scope, provide
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import AppConfig
from app.core.constants import API_V1
from app.core.db.uow import UnitOfWork
from app.core.enums import Locale, Role, SessionAudience
from app.core.security import create_access_token, hash_password, hash_refresh_token
from app.modules.auth.dto import CreateSessionDto
from app.modules.auth.repository import SessionRepository
from app.modules.backups.dispatch import RunBackupDispatch
from app.modules.backups.dto import BackupSettingsDto
from app.modules.backups.repository import BackupRepository
from app.modules.backups.s3 import S3Error
from app.modules.backups.usecases import (
    CreateBackupRunUseCase,
    CreateS3BackupRunsUseCase,
    DeleteBackupRunUseCase,
    DownloadBackupRunUseCase,
    GetBackupRunUseCase,
    GetBackupSettingsUseCase,
    GetBackupStatsUseCase,
    ListBackupRunsUseCase,
    ResetBackupSettingsUseCase,
    UpdateBackupSettingsUseCase,
)
from app.modules.backups.usecases import (
    TestS3ConnectionUseCase as ProbeS3ConnectionUseCase,
)
from app.modules.users.dto import CreateUserDto, UserDto
from app.modules.users.repository import UserRepository
from tests.fakes.container import make_test_container

_S3_CONNECTION = {
    "s3_endpoint": "https://s3.example.test",
    "s3_bucket": "shop-backups",
    "s3_region": "us-east-1",
    "s3_access_key": "test-key",
    "s3_secret_key": "test-secret",
}


class _FakeTaskDispatch:
    async def kiq(self, *, kind: str, run_id: int, upload_to_s3: bool = False) -> None:
        return None


class _BackupsProvider(Provider):
    scope = Scope.REQUEST

    backup_repository = provide(BackupRepository)
    get_backup_settings_use_case = provide(GetBackupSettingsUseCase)
    get_backup_stats_use_case = provide(GetBackupStatsUseCase)
    update_backup_settings_use_case = provide(UpdateBackupSettingsUseCase)
    reset_backup_settings_use_case = provide(ResetBackupSettingsUseCase)
    create_backup_run_use_case = provide(CreateBackupRunUseCase)
    create_s3_backup_runs_use_case = provide(CreateS3BackupRunsUseCase)
    test_s3_connection_use_case = provide(ProbeS3ConnectionUseCase)
    list_backup_runs_use_case = provide(ListBackupRunsUseCase)
    get_backup_run_use_case = provide(GetBackupRunUseCase)
    download_backup_run_use_case = provide(DownloadBackupRunUseCase)
    delete_backup_run_use_case = provide(DeleteBackupRunUseCase)

    @provide
    def run_backup_dispatch(self) -> RunBackupDispatch:
        return _FakeTaskDispatch()  # type: ignore[return-value]


@pytest.fixture
async def test_container(session: AsyncSession, config: AppConfig) -> AsyncIterator[AsyncContainer]:
    container = make_test_container(session, config, _BackupsProvider())
    yield container
    await container.close()


@pytest.fixture
async def client(
    test_container: AsyncContainer, api_app: FastAPI
) -> AsyncIterator[httpx.AsyncClient]:
    app = api_app
    app.state.dishka_container = test_container
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


async def _create_user(
    user_repository: UserRepository, uow: UnitOfWork, config: AppConfig, role: Role, login: str
) -> UserDto:
    async with uow:
        user = await user_repository.create(
            CreateUserDto(
                login=login,
                password_hash=await hash_password("x", config.crypt_key.get_secret_value()),
                name=login,
                role=role,
                language=Locale.EN,
            )
        )
        await uow.commit()
    return user


async def _issue_token(
    user_id: int, session_repository: SessionRepository, config: AppConfig
) -> str:
    session = await session_repository.create(
        CreateSessionDto(
            user_id=user_id,
            refresh_token_hash=hash_refresh_token(f"test-refresh-token-backups-{user_id}"),
            ip_address="127.0.0.1",
            user_agent=None,
            expires_at=datetime.datetime.now(timezone.utc) + timedelta(days=30),
            audience=SessionAudience.DASHBOARD,
        )
    )
    # Committed, not just flushed: a request that raises rolls its own
    # transaction back, which would otherwise take this session row with it.
    await session_repository.session.commit()
    return create_access_token(user_id, session.id, config.jwt_secret.get_secret_value())


@pytest.fixture
async def owner_headers(
    user_repository: UserRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
    config: AppConfig,
) -> dict[str, str]:
    # BACKUPS_* are OWNER/SYSTEM-only by default, so an ADMIN gets 403
    owner = await _create_user(user_repository, uow, config, Role.OWNER, "backupsowner")
    token = await _issue_token(owner.id, session_repository, config)
    return {"Authorization": f"Bearer {token}"}


async def test_get_settings_requires_auth(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API_V1}/backups/settings")
    assert response.status_code == 401


async def test_owner_can_get_and_update_settings(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.get(f"{API_V1}/backups/settings", headers=owner_headers)
    assert response.status_code == 200
    assert response.json()["enabled"] is False

    response = await client.patch(
        f"{API_V1}/backups/settings",
        json={"enabled": True, "max_files": 3},
        headers=owner_headers,
    )
    assert response.status_code == 200
    assert response.json()["enabled"] is True
    assert response.json()["max_files"] == 3

    response = await client.post(f"{API_V1}/backups/settings/actions/reset", headers=owner_headers)
    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["max_files"] == 7


async def test_update_settings_rejects_zero_max_files(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.patch(
        f"{API_V1}/backups/settings", json={"max_files": 0}, headers=owner_headers
    )
    assert response.status_code == 422


async def test_s3_settings_keep_credentials_write_only(
    client: httpx.AsyncClient, owner_headers: dict[str, str], session: AsyncSession
) -> None:
    url = f"{API_V1}/backups/settings"
    response = await client.patch(
        url,
        json={
            "s3_enabled": True,
            "s3_addressing_style": "virtual",
            "s3_endpoint": "https://s3.example.test",
            "s3_bucket": "shop-backups",
            "s3_region": "us-east-1",
            "s3_access_key": "test-key",
            "s3_secret_key": "test-secret",
        },
        headers=owner_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["s3_enabled"] and data["s3_database"]
    assert data["s3_addressing_style"] == "virtual"
    assert data["is_s3_access_key_configured"] and data["is_s3_secret_key_configured"]
    assert "s3_access_key" not in data and "s3_secret_key" not in data
    encrypted_key, encrypted_secret = (
        await session.execute(text("SELECT s3_access_key, s3_secret_key FROM backup_settings"))
    ).one()
    assert encrypted_key and encrypted_key != "test-key"
    assert encrypted_secret and encrypted_secret != "test-secret"

    response = await client.patch(url, json={"s3_database": False}, headers=owner_headers)
    assert response.status_code == 400
    assert response.json()["code"] == "BACKUP_S3_CONTENT_REQUIRED"

    response = await client.patch(
        url, json={"s3_database": False, "s3_assets": True}, headers=owner_headers
    )
    assert response.status_code == 200
    assert response.json()["s3_assets"] and not response.json()["s3_database"]
    assert (
        response.json()["is_s3_access_key_configured"]
        and response.json()["is_s3_secret_key_configured"]
    )

    response = await client.post(f"{url}/actions/reset", headers=owner_headers)
    assert response.status_code == 200
    assert not response.json()["s3_enabled"]
    assert (
        not response.json()["is_s3_access_key_configured"]
        and not response.json()["is_s3_secret_key_configured"]
    )


async def test_s3_enable_requires_connection(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    url = f"{API_V1}/backups/settings"
    response = await client.patch(url, json={"s3_enabled": True}, headers=owner_headers)
    assert response.status_code == 400
    assert response.json()["code"] == "BACKUP_S3_CONFIGURATION_INCOMPLETE"
    assert not (await client.get(url, headers=owner_headers)).json()["s3_enabled"]


async def test_s3_probe_uses_unsaved_connection_and_reuses_stored_keys(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    url = f"{API_V1}/backups/settings"
    saved = await client.patch(url, json=_S3_CONNECTION, headers=owner_headers)
    assert saved.status_code == 200
    with patch(
        "app.modules.backups.usecases.test_s3_connection.probe_bucket_write",
        AsyncMock(side_effect=S3Error("S3 request failed: AccessDenied")),
    ) as probe:
        response = await client.post(
            f"{url}/actions/test-s3-connection",
            json={"s3_bucket": "draft-backups", "s3_region": "eu-central-1"},
            headers=owner_headers,
        )
    assert response.status_code == 200
    assert response.json() == {
        "ok": False,
        "error": "S3 request failed: AccessDenied",
        "cleanup_error": None,
    }
    connection: BackupSettingsDto = probe.await_args.args[0]
    assert connection.s3_bucket == "draft-backups"
    assert connection.s3_region == "eu-central-1"
    assert connection.s3_access_key.get_secret_value() == "test-key"
    assert connection.s3_secret_key.get_secret_value() == "test-secret"
    assert (await client.get(url, headers=owner_headers)).json() == saved.json()


@pytest.mark.parametrize(
    ("method", "path"), [("post", "/actions/test-s3-connection"), ("patch", "")]
)
async def test_saved_s3_keys_never_go_to_a_new_endpoint(
    client: httpx.AsyncClient, owner_headers: dict[str, str], method: str, path: str
) -> None:
    url = f"{API_V1}/backups/settings"
    assert (await client.patch(url, json=_S3_CONNECTION, headers=owner_headers)).status_code == 200
    with patch(
        "app.modules.backups.usecases.test_s3_connection.probe_bucket_write", AsyncMock()
    ) as probe:
        response = await client.request(
            method,
            f"{url}{path}",
            json={"s3_endpoint": "https://elsewhere.example.test"},
            headers=owner_headers,
        )
    assert response.status_code == 400
    assert response.json()["code"] == "BACKUP_S3_KEYS_REQUIRED"
    probe.assert_not_awaited()


async def test_s3_endpoint_longer_than_its_column_is_refused(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    endpoint = "https://s3.example.test/" + "a" * 2048
    response = await client.patch(
        f"{API_V1}/backups/settings", json={"s3_endpoint": endpoint}, headers=owner_headers
    )
    assert response.status_code == 422


async def test_s3_run_permission_alone_starts_s3_backups(
    client: httpx.AsyncClient,
    owner_headers: dict[str, str],
    user_repository: UserRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
    config: AppConfig,
) -> None:
    saved = await client.patch(
        f"{API_V1}/backups/settings",
        json={**_S3_CONNECTION, "s3_enabled": True},
        headers=owner_headers,
    )
    assert saved.status_code == 200
    async with uow:
        admin = await user_repository.create(
            CreateUserDto(
                login="s3runner",
                password_hash=await hash_password("x", config.crypt_key.get_secret_value()),
                name="s3runner",
                role=Role.ADMIN,
                language=Locale.EN,
                permission_grants=["BACKUPS_RUN_S3_CREATE"],
            )
        )
        await uow.commit()
    token = await _issue_token(admin.id, session_repository, config)

    response = await client.post(
        f"{API_V1}/backups/runs/actions/run-s3", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 202
    assert [run["kind"] for run in response.json()["items"]] == ["DATABASE"]


async def test_manual_s3_run_starts_both_saved_kinds_with_schedule_off(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    url = f"{API_V1}/backups"
    assert (
        await client.post(f"{url}/runs/actions/run-s3", headers=owner_headers)
    ).status_code == 400
    saved = await client.patch(
        f"{url}/settings",
        json={**_S3_CONNECTION, "s3_enabled": True, "s3_assets": True},
        headers=owner_headers,
    )
    assert saved.status_code == 200 and saved.json()["enabled"] is False
    response = await client.post(f"{url}/runs/actions/run-s3", headers=owner_headers)
    assert response.status_code == 202
    runs = response.json()
    assert runs["total"] == 2
    assert {run["kind"] for run in runs["items"]} == {"DATABASE", "ASSETS"}
    assert all(run["status"] == "PENDING" and run["triggered_by"] for run in runs["items"])


async def test_manual_s3_conflict_leaves_no_partial_run(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    url = f"{API_V1}/backups"
    saved = await client.patch(
        f"{url}/settings",
        json={**_S3_CONNECTION, "s3_enabled": True, "s3_assets": True},
        headers=owner_headers,
    )
    assert saved.status_code == 200
    existing = await client.post(f"{url}/runs", json={"kind": "ASSETS"}, headers=owner_headers)
    assert existing.status_code == 202
    response = await client.post(f"{url}/runs/actions/run-s3", headers=owner_headers)
    assert response.status_code == 409
    history = await client.get(f"{url}/runs", headers=owner_headers)
    assert history.json()["items"] == [existing.json()]


async def test_update_settings_rejects_zero_interval_hours(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.patch(
        f"{API_V1}/backups/settings", json={"interval_hours": 0}, headers=owner_headers
    )
    assert response.status_code == 422


async def test_owner_can_trigger_and_list_runs(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.post(
        f"{API_V1}/backups/runs", json={"kind": "DATABASE"}, headers=owner_headers
    )
    assert response.status_code == 202
    run_id = response.json()["id"]
    assert response.json()["status"] == "PENDING"

    response = await client.get(f"{API_V1}/backups/runs", headers=owner_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 1

    response = await client.get(f"{API_V1}/backups/runs/{run_id}", headers=owner_headers)
    assert response.status_code == 200
    assert response.json()["id"] == run_id


async def test_second_concurrent_run_returns_409(
    client: httpx.AsyncClient,
    owner_headers: dict[str, str],
    backup_repository: BackupRepository,
    uow: UnitOfWork,
) -> None:
    first = await client.post(
        f"{API_V1}/backups/runs", json={"kind": "DATABASE"}, headers=owner_headers
    )
    assert first.status_code == 202
    async with uow:
        await backup_repository.mark_running(first.json()["id"])

    second = await client.post(
        f"{API_V1}/backups/runs", json={"kind": "DATABASE"}, headers=owner_headers
    )
    assert second.status_code == 409


async def test_download_denied_with_only_run_view_permission(
    client: httpx.AsyncClient,
    user_repository: UserRepository,
    session_repository: SessionRepository,
    uow: UnitOfWork,
    config: AppConfig,
) -> None:
    async with uow:
        admin = await user_repository.create(
            CreateUserDto(
                login="backupsviewer",
                password_hash=await hash_password("x", config.crypt_key.get_secret_value()),
                name="backupsviewer",
                role=Role.ADMIN,
                language=Locale.EN,
                permission_grants=["BACKUPS_RUN_VIEW"],
            )
        )
        await uow.commit()
    token = await _issue_token(admin.id, session_repository, config)
    headers = {"Authorization": f"Bearer {token}"}

    # the grant passes the run-view permission check (404 = not found, not 403)...
    assert (await client.get(f"{API_V1}/backups/runs/1", headers=headers)).status_code == 404
    # ...but downloading the dump file needs BACKUPS_RUN_DOWNLOAD
    response = await client.get(f"{API_V1}/backups/runs/1/download", headers=headers)
    assert response.status_code == 403


async def test_download_returns_404_for_non_completed_run(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.post(
        f"{API_V1}/backups/runs", json={"kind": "DATABASE"}, headers=owner_headers
    )
    run_id = response.json()["id"]

    response = await client.get(f"{API_V1}/backups/runs/{run_id}/download", headers=owner_headers)

    assert response.status_code == 404


async def test_owner_can_delete_run(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    response = await client.post(
        f"{API_V1}/backups/runs", json={"kind": "DATABASE"}, headers=owner_headers
    )
    run_id = response.json()["id"]

    response = await client.delete(f"{API_V1}/backups/runs/{run_id}", headers=owner_headers)
    assert response.status_code == 204

    response = await client.get(f"{API_V1}/backups/runs/{run_id}", headers=owner_headers)
    assert response.status_code == 404


async def test_owner_can_get_stats(
    client: httpx.AsyncClient, owner_headers: dict[str, str]
) -> None:
    await client.post(f"{API_V1}/backups/runs", json={"kind": "DATABASE"}, headers=owner_headers)
    await client.patch(f"{API_V1}/backups/settings", json={"enabled": True}, headers=owner_headers)

    response = await client.get(f"{API_V1}/backups/summary", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["completed_count"] == 0  # the run is still PENDING
    assert body["last_database_backup"] is None
    assert body["next_run_at"] is not None
