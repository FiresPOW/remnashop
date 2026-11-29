from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.modules.connect_guide.defaults import DEFAULT_CATALOG
from app.modules.connect_guide.repository import ConnectGuideRepository


async def test_primary_is_created_once(session: AsyncSession) -> None:
    repository = ConnectGuideRepository(session)
    first = await repository.get_or_create_primary()
    second = await repository.get_or_create_primary()
    assert first.id == second.id
    assert first.name == "Default"
    assert first.panel_config_uuid == UUID(int=0)
    assert first.is_builtin is True
    assert first.is_primary is True


async def test_list_puts_primary_first(session: AsyncSession) -> None:
    repository = ConnectGuideRepository(session)
    await repository.create("b", uuid4(), None, None)
    await repository.create("a", uuid4(), None, None)
    await repository.get_or_create_primary()
    assert [guide.name for guide in await repository.list()] == ["Default", "a", "b"]


async def test_update_null_catalog_is_builtin(session: AsyncSession) -> None:
    repository = ConnectGuideRepository(session)
    guide = await repository.create("a", uuid4(), None, None)
    updated = await repository.update(guide.id, "x", None)
    assert (updated.name, updated.catalog, updated.is_builtin) == ("x", DEFAULT_CATALOG, True)


async def test_get_by_id_missing_raises(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await ConnectGuideRepository(session).get_by_id(999_999)


async def test_settings_default_enabled(session: AsyncSession) -> None:
    repository = ConnectGuideRepository(session)
    assert (await repository.get_settings()).enabled is True
    assert (await repository.save_settings(False)).enabled is False
    assert (await repository.get_settings()).enabled is False
