import asyncio
import contextlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

from loguru import logger
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.core.config import AppConfig
from app.core.constants import ALEMBIC_INI
from app.core.db.crypt_key import assert_crypt_key_matches
from app.core.db.standalone import connect_args, standalone_session
from app.core.enums import BackupKind
from app.core.restore_gate import restore_exclusively, set_restore_generation
from app.core.utils.time import datetime_now
from app.modules.auth import revoke_restored_sessions
from app.modules.backups.provenance import ProvenanceStatus, verify_backup_file
from app.modules.backups.repository import BackupRepository
from app.modules.backups.restore_errors import BackupRestoreError
from app.modules.event_log import close_restored_outbox
from app.modules.gateways import YooKassaPaymentMode
from app.modules.recurring_payments import pause_restored_recurring

_IMPORT_TIMEOUT: Final[int] = 45 * 60
_MIGRATION_TIMEOUT: Final[int] = 15 * 60
_INTERRUPTED_RUN_ERROR: Final[str] = "Interrupted by database restore"
_PREVIOUS_DATABASE_PREFIX: Final[str] = "remnashop_before_"


async def _prepare_restored_state(config: AppConfig) -> YooKassaPaymentMode:
    # the staging database has no container: modules get the bare session
    async with standalone_session(config) as session:
        paused_mode = await pause_restored_recurring(session)
        await close_restored_outbox(session)
        await revoke_restored_sessions(session)
        backups = BackupRepository(session)
        for kind in BackupKind:
            await backups.fail_stale(kind, before=datetime_now(), error=_INTERRUPTED_RUN_ERROR)
        await session.commit()
    return paused_mode


def _identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


async def _command(*args: str, env: dict[str, str], timeout: int, failure: str) -> None:
    proc = await asyncio.create_subprocess_exec(
        *args, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    try:
        async with asyncio.timeout(timeout):
            status = await proc.wait()
    except (TimeoutError, asyncio.CancelledError):
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
        raise
    if status != 0:
        raise BackupRestoreError(f"{failure} (exit code {status})")


async def _prepare_stage(config: AppConfig, archive: Path) -> YooKassaPaymentMode:
    db = config.database
    env = {**os.environ, "PGPASSWORD": db.password.get_secret_value(), "DATABASE_NAME": db.name}
    await _command(
        "pg_restore",
        "--clean",
        "--if-exists",
        "--single-transaction",
        "--no-owner",
        "--no-acl",
        "-h",
        db.host,
        "-p",
        str(db.port),
        "-U",
        db.user,
        "-d",
        db.name,
        str(archive),
        env=env,
        timeout=_IMPORT_TIMEOUT,
        failure="PostgreSQL rejected the backup archive",
    )
    async with standalone_session(config) as session:
        revision = await session.scalar(text("SELECT version_num FROM public.alembic_version"))
    if not isinstance(revision, str) or not revision.isdigit() or int(revision) < 1000:
        raise BackupRestoreError("The backup belongs to an unsupported version of Remnashop")
    await _command(
        "alembic",
        "-c",
        str(ALEMBIC_INI),
        "upgrade",
        "head",
        env=env,
        timeout=_MIGRATION_TIMEOUT,
        failure="Could not migrate the restored database",
    )
    await assert_crypt_key_matches(config)
    return await _prepare_restored_state(config)


async def _disconnect(con: AsyncConnection, db_name: str) -> None:
    await con.execute(
        text("SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity WHERE datname = :name"),
        {"name": db_name},
    )
    await con.commit()


@asynccontextmanager
async def _admin_connection(config: AppConfig) -> AsyncIterator[AsyncConnection]:
    admin = config.database.model_copy(update={"name": "postgres"})
    engine = create_async_engine(admin.dsn, connect_args=connect_args(admin))
    try:
        async with engine.connect() as con:
            yield con
    finally:
        await engine.dispose()


async def database_was_restored(config: AppConfig, restore_id: UUID) -> bool:
    async with _admin_connection(config) as con:
        return await _database_exists(con, _previous_database(restore_id))


async def _database_exists(con: AsyncConnection, name: str) -> bool:
    return bool(
        await con.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = :name)"), {"name": name}
        )
    )


def _previous_database(restore_id: UUID) -> str:
    return f"{_PREVIOUS_DATABASE_PREFIX}{restore_id.hex}"


async def _drop_older_copies(config: AppConfig, keep: str) -> None:
    # one copy is enough to roll back by hand; each is a whole database
    try:
        async with _admin_connection(config) as con:
            await con.execution_options(isolation_level="AUTOCOMMIT")
            names = await con.scalars(
                text("SELECT datname FROM pg_database WHERE starts_with(datname, :prefix)"),
                {"prefix": _PREVIOUS_DATABASE_PREFIX},
            )
            for name in names.all():
                if name != keep:
                    await con.exec_driver_sql(
                        f"DROP DATABASE IF EXISTS {_identifier(name)} WITH (FORCE)"
                    )
    except SQLAlchemyError:
        logger.warning("Could not remove the databases kept by earlier restores")


async def restore_database_from_archive(
    config: AppConfig, redis: Redis, archive: Path, restore_id: UUID
) -> YooKassaPaymentMode:
    """YooKassa's mode before the restore; "single" also on a redelivery after the switch."""
    signature = await asyncio.to_thread(
        verify_backup_file, archive, config.crypt_key.get_secret_value()
    )
    if signature.status is not ProvenanceStatus.NATIVE:
        raise BackupRestoreError("The database backup signature does not match this installation")
    name = config.database.name
    if name == "postgres":
        raise BackupRestoreError(
            "The database must have a separate name from the PostgreSQL maintenance database"
        )
    stage_name = f"remnashop_restore_{restore_id.hex}"
    previous_name = _previous_database(restore_id)
    stage = config.model_copy(
        update={"database": config.database.model_copy(update={"name": stage_name})}
    )

    try:
        async with _admin_connection(config) as con:
            await con.execution_options(isolation_level="AUTOCOMMIT")
            if await _database_exists(con, previous_name):
                return "single"
            await con.exec_driver_sql(
                f"DROP DATABASE IF EXISTS {_identifier(stage_name)} WITH (FORCE)"
            )
            await con.exec_driver_sql(
                f"CREATE DATABASE {_identifier(stage_name)} TEMPLATE template0"
            )
    except SQLAlchemyError:
        raise BackupRestoreError(
            "Could not create a staging database. Check maintenance access and CREATEDB"
        ) from None
    try:
        paused_mode = await _prepare_stage(stage, archive)
        async with restore_exclusively(config.media_dir), _admin_connection(config) as con:
            await _disconnect(con, name)
            async with con.begin():
                await con.exec_driver_sql(
                    f"ALTER DATABASE {_identifier(name)} RENAME TO {_identifier(previous_name)}"
                )
                await con.exec_driver_sql(
                    f"ALTER DATABASE {_identifier(stage_name)} RENAME TO {_identifier(name)}"
                )
                # queued ids would point at other rows after the switch
                set_restore_generation(config.media_dir, restore_id.hex)
                await redis.flushdb()
    except RedisError:
        raise BackupRestoreError(
            "Could not clear previous background jobs. The database switch was rolled back"
        ) from None
    except SQLAlchemyError:
        raise BackupRestoreError(
            "Could not switch databases. Check the PostgreSQL role and active connections"
        ) from None
    finally:
        try:
            async with _admin_connection(config) as con:
                await con.execution_options(isolation_level="AUTOCOMMIT")
                await con.exec_driver_sql(
                    f"DROP DATABASE IF EXISTS {_identifier(stage_name)} WITH (FORCE)"
                )
        except SQLAlchemyError:
            logger.warning(f"Could not remove staging database '{stage_name}'")
    await _drop_older_copies(config, keep=previous_name)
    return paused_mode
