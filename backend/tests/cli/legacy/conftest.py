import uuid
from typing import AsyncIterator, Awaitable, Callable, Final

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.cli.legacy.schema import upgrade_legacy
from app.core.config import AppConfig
from app.core.constants import ALEMBIC_INI

NEW_HEAD: Final[str] = str(ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head())


@pytest.fixture
async def legacy_engine(config: AppConfig) -> AsyncIterator[AsyncEngine]:
    name = f"remnashop_legacy_{uuid.uuid4().hex[:8]}"
    admin = create_async_engine(config.database.dsn, isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(text(f'CREATE DATABASE "{name}"'))
    database = config.database.model_copy(update={"name": name})
    engine = create_async_engine(database.dsn)
    try:
        yield engine
    finally:
        await engine.dispose()
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        await admin.dispose()


@pytest.fixture(scope="session")
async def _legacy_templates() -> AsyncIterator[dict[str, str]]:
    """revision -> a database already upgraded to it: the legacy chain costs ~2 s,
    copying a template a fraction of that"""
    templates: dict[str, str] = {}
    yield templates
    admin = create_async_engine(AppConfig.get().database.dsn, isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        for name in templates.values():
            await connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    await admin.dispose()


@pytest.fixture
def legacy_at(
    config: AppConfig, _legacy_templates: dict[str, str]
) -> Callable[[AsyncEngine, str], Awaitable[None]]:
    async def upgrade_to(engine: AsyncEngine, revision: str) -> None:
        admin = create_async_engine(config.database.dsn, isolation_level="AUTOCOMMIT")
        template = _legacy_templates.get(revision)
        if template is None:
            template = f"remnashop_legacy_tpl_{uuid.uuid4().hex[:8]}"
            async with admin.connect() as connection:
                await connection.execute(text(f'CREATE DATABASE "{template}"'))
            template_engine = create_async_engine(
                config.database.model_copy(update={"name": template}).dsn
            )
            async with template_engine.connect() as connection:
                await connection.run_sync(upgrade_legacy, revision)
            await template_engine.dispose()
            _legacy_templates[revision] = template
        name = engine.url.database
        await engine.dispose()
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
            await connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
        await admin.dispose()

    return upgrade_to
