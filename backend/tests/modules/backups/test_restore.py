import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from taskiq import BrokerMessage
from taskiq_redis import RedisStreamBroker

from app.core.db.models import EventOutboxEntry
from app.core.db.uow import UnitOfWork
from app.core.enums import (
    BackupKind,
    BackupRunStatus,
    Locale,
    PaymentGatewayType,
    Role,
    SessionAudience,
)
from app.core.events import EventCategory
from app.core.exceptions import ConflictError, NotFoundError
from app.core.restore_gate import restore_exclusively, try_activity
from app.core.restore_middleware import RestoreMaintenanceMiddleware
from app.core.security import hash_refresh_token
from app.core.stream_broker import AckedStreamBroker
from app.core.utils.time import datetime_now
from app.modules.auth import revoke_restored_sessions
from app.modules.auth.dto import CreateSessionDto
from app.modules.auth.repository import SessionRepository
from app.modules.backups.dto import (
    CreateBackupRunDto,
    RestoreStatus,
    RunS3RestoreDto,
)
from app.modules.backups.repository import BackupRepository
from app.modules.backups.restore_assets import drop_older_previous
from app.modules.backups.restore_errors import BackupRestoreError
from app.modules.backups.restore_store import RestoreStore
from app.modules.backups.usecases import RunS3RestoreUseCase
from app.modules.event_log import close_restored_outbox
from app.modules.gateways import GatewayRepository
from app.modules.recurring_payments import pause_restored_recurring
from app.modules.users.dto import CreateUserDto
from app.modules.users.repository import UserRepository

_DATABASE_KEY = "remnashop/DATABASE_2026-12-01_10-00-00_5.dump"
_RUN_S3_RESTORE = "app.modules.backups.usecases.run_s3_restore"
_RESTORE_ID = "0c52c5b3-1489-4800-be98-427741ebf6ae"


@pytest.fixture
def store(config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> RestoreStore:
    monkeypatch.setattr(config, "media_dir", tmp_path)
    return RestoreStore(config)


@pytest.mark.parametrize(
    ("mode", "paused"), [("both", "both"), ("recurring", "recurring"), ("single", "single")]
)
async def test_restored_database_pauses_auto_renewal(
    gateway_repository: GatewayRepository, session: AsyncSession, mode: str, paused: str
) -> None:
    await gateway_repository.update_settings(PaymentGatewayType.YOOKASSA, {"payment_mode": mode})

    assert await pause_restored_recurring(session) == paused
    settings = await gateway_repository.get_raw_settings(PaymentGatewayType.YOOKASSA)
    assert settings["payment_mode"] == "single"


async def test_restored_database_revokes_every_session(
    session: AsyncSession, user_repository: UserRepository, session_repository: SessionRepository
) -> None:
    user = await user_repository.create(
        CreateUserDto(login="restored-admin", name="restored", role=Role.ADMIN, language=Locale.EN)
    )
    for audience in SessionAudience:
        await session_repository.create(
            CreateSessionDto(
                user_id=user.id,
                refresh_token_hash=hash_refresh_token(f"token-{audience}"),
                ip_address="203.0.113.1",
                user_agent="pytest",
                expires_at=datetime_now() + timedelta(days=30),
                audience=audience,
            )
        )

    await revoke_restored_sessions(session)

    assert await session_repository.list_active_by_user(user.id) == []


async def test_restored_database_closes_the_snapshot_outbox(session: AsyncSession) -> None:
    entry = EventOutboxEntry(
        category=EventCategory.AUTH,
        event_type="LoginFailedEvent",
        occurred_at=datetime.now(timezone.utc),
        payload={},
    )
    session.add(entry)
    await session.flush()

    await close_restored_outbox(session)
    await session.refresh(entry)

    assert entry.processed_at is not None


async def test_fail_stale_without_exclusion_fails_every_active_run(
    backup_repository: BackupRepository, uow: UnitOfWork
) -> None:
    async with uow:
        pending = await backup_repository.create_run(CreateBackupRunDto(kind=BackupKind.DATABASE))
        failed = await backup_repository.fail_stale(
            BackupKind.DATABASE, before=datetime_now() + timedelta(seconds=1), error="restored"
        )

    assert pending.id in failed
    assert (await backup_repository.get_run(pending.id)).status is BackupRunStatus.FAILED


def test_restore_store_refuses_a_second_job_while_one_is_fresh(store: RestoreStore) -> None:
    job = store.reserve(BackupKind.DATABASE)

    with pytest.raises(ConflictError):
        store.reserve(BackupKind.ASSETS)
    assert store.get(job.id).status is RestoreStatus.PENDING


def test_restore_store_replaces_an_abandoned_job(store: RestoreStore) -> None:
    job = store.reserve(BackupKind.DATABASE)
    store._save(job.model_copy(update={"updated_at": datetime_now() - timedelta(hours=1)}))

    replacement = store.reserve(BackupKind.ASSETS)

    assert replacement.id != job.id
    with pytest.raises(NotFoundError):
        store.get(job.id)


def test_restore_store_lock_is_exclusive(store: RestoreStore) -> None:
    with store.lock(), pytest.raises(ConflictError):
        store.lock()


def _run_s3_restore(
    backup_repository: BackupRepository,
    uow: UnitOfWork,
    store: RestoreStore,
    config,
    redis: Redis,
    event_publisher,
) -> RunS3RestoreUseCase:
    return RunS3RestoreUseCase(backup_repository, uow, store, config, redis, event_publisher)


async def _restored_events(session: AsyncSession) -> list[dict]:
    rows = await session.scalars(
        select(EventOutboxEntry).where(EventOutboxEntry.event_type == "BackupRestoredEvent")
    )
    return [row.payload for row in rows]


async def test_database_restore_reports_the_paused_auto_renewal(
    backup_repository: BackupRepository,
    uow: UnitOfWork,
    store: RestoreStore,
    config,
    redis: Redis,
    event_publisher,
    session: AsyncSession,
) -> None:
    job = store.reserve(BackupKind.DATABASE)
    with (
        patch(f"{_RUN_S3_RESTORE}.download_backup_object", AsyncMock()),
        patch(f"{_RUN_S3_RESTORE}.restore_database_from_archive", AsyncMock(return_value="both")),
    ):
        await _run_s3_restore(backup_repository, uow, store, config, redis, event_publisher).system(
            RunS3RestoreDto(restore_id=job.id, key=_DATABASE_KEY, etag='"etag"')
        )

    assert store.get(job.id).status is RestoreStatus.COMPLETED
    [payload] = await _restored_events(session)
    assert payload["restore_id"] == str(job.id)
    assert payload["paused_recurring_mode"] == "both"


async def test_failed_restore_is_reported_on_the_job_only(
    backup_repository: BackupRepository,
    uow: UnitOfWork,
    store: RestoreStore,
    config,
    redis: Redis,
    event_publisher,
    session: AsyncSession,
) -> None:
    job = store.reserve(BackupKind.DATABASE)
    with (
        patch(f"{_RUN_S3_RESTORE}.download_backup_object", AsyncMock()),
        patch(
            f"{_RUN_S3_RESTORE}.restore_database_from_archive",
            AsyncMock(side_effect=BackupRestoreError("signature does not match")),
        ),
    ):
        await _run_s3_restore(backup_repository, uow, store, config, redis, event_publisher).system(
            RunS3RestoreDto(restore_id=job.id, key=_DATABASE_KEY, etag='"etag"')
        )

    failed = store.get(job.id)
    assert failed.status is RestoreStatus.FAILED
    assert failed.error == "signature does not match"
    assert await _restored_events(session) == []


def test_drop_older_previous_keeps_only_the_latest_copy(tmp_path: Path) -> None:
    older, latest = uuid4(), uuid4()
    for restore_id in (older, latest):
        (tmp_path / f"previous-{restore_id}").mkdir()
        (tmp_path / f"previous-{restore_id}" / "logo.png").write_bytes(b"png")

    drop_older_previous(tmp_path, keep=latest)

    assert not (tmp_path / f"previous-{older}").exists()
    assert (tmp_path / f"previous-{latest}" / "logo.png").exists()


async def _ok(_request) -> PlainTextResponse:
    return PlainTextResponse("ok")


@pytest.mark.parametrize(
    ("method", "path", "held"),
    [
        ("GET", "/api/v1/users", True),
        ("POST", "/api/v1/users", True),
        ("GET", "/health", False),
        ("GET", f"/api/v1/backups/restores/{_RESTORE_ID}", False),
        ("POST", f"/api/v1/backups/restores/{_RESTORE_ID}", True),
    ],
)
async def test_maintenance_middleware_holds_requests_during_a_restore(
    tmp_path: Path, method: str, path: str, held: bool
) -> None:
    app = Starlette(routes=[Route("/{path:path}", _ok, methods=["GET", "POST"])])
    app.add_middleware(
        RestoreMaintenanceMiddleware,
        media_dir=tmp_path,
        open_get_path=re.compile(r"/api/v1/backups/restores/[0-9a-f-]{36}"),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.request(method, path)).status_code == 200
        async with restore_exclusively(tmp_path):
            response = await client.request(method, path)
    assert response.status_code == (503 if held else 200)


async def test_restore_waits_for_running_activity(tmp_path: Path) -> None:
    activity = try_activity(tmp_path)
    assert activity is not None
    with activity, patch("app.core.restore_gate._DRAIN_TIMEOUT", 0.3):
        with pytest.raises(TimeoutError):
            async with restore_exclusively(tmp_path):
                pass
    async with restore_exclusively(tmp_path):
        assert try_activity(tmp_path) is None


async def test_broker_skips_a_kick_during_the_cutover(config, tmp_path: Path) -> None:
    broker = AckedStreamBroker(config.redis.dsn, queue_name="test-restore-gate", media_dir=tmp_path)
    message = BrokerMessage(task_id="1", task_name="some_task", message=b"{}", labels={})
    with patch.object(RedisStreamBroker, "kick", AsyncMock()) as kick:
        async with restore_exclusively(tmp_path):
            await broker.kick(message)
        kick.assert_not_awaited()
        await broker.kick(message)
        kick.assert_awaited_once()
