from typing import Optional
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.uow import UnitOfWork
from app.modules.connect_guide.catalog import ConnectCatalog
from app.modules.connect_guide.defaults import DEFAULT_CATALOG
from app.modules.connect_guide.repository import ConnectGuideRepository
from app.modules.connect_guide.usecases import GetPublicConnectGuideUseCase
from tests.fakes.subpage_configs import FakePanelSubpageConfigs

_SQUAD = uuid4()
_CONFIG = uuid4()
_LINKED = DEFAULT_CATALOG.model_copy(update={"platforms": DEFAULT_CATALOG.platforms[:1]})


def _use_case(
    session: AsyncSession, uow: UnitOfWork, panel: FakePanelSubpageConfigs
) -> tuple[GetPublicConnectGuideUseCase, ConnectGuideRepository]:
    repository = ConnectGuideRepository(session)
    return GetPublicConnectGuideUseCase(repository, panel, uow), repository


@pytest.mark.parametrize(
    ("squad", "squads", "unreachable"),
    [
        (None, {}, False),
        (uuid4(), {}, False),
        (_SQUAD, {_SQUAD: None}, False),
        (_SQUAD, {_SQUAD: uuid4()}, False),
        (_SQUAD, {_SQUAD: _CONFIG}, True),
    ],
    ids=["no-param", "unknown-squad", "no-config", "config-without-guide", "panel-down"],
)
async def test_falls_back_to_primary(
    session: AsyncSession,
    uow: UnitOfWork,
    squad: Optional[UUID],
    squads: dict[UUID, Optional[UUID]],
    unreachable: bool,
) -> None:
    panel = FakePanelSubpageConfigs(squads=squads, unreachable=unreachable)
    use_case, repository = _use_case(session, uow, panel)
    await repository.create("Linked", _CONFIG, _LINKED, None)
    assert await use_case.execute(squad) == DEFAULT_CATALOG


async def test_squad_picks_the_linked_guide(session: AsyncSession, uow: UnitOfWork) -> None:
    use_case, repository = _use_case(
        session, uow, FakePanelSubpageConfigs(squads={_SQUAD: _CONFIG})
    )
    await repository.create("Linked", _CONFIG, _LINKED, None)
    assert await use_case.execute(_SQUAD) == _LINKED


async def test_switched_off_is_empty(session: AsyncSession, uow: UnitOfWork) -> None:
    use_case, repository = _use_case(
        session, uow, FakePanelSubpageConfigs(squads={_SQUAD: _CONFIG})
    )
    await repository.create("Linked", _CONFIG, _LINKED, None)
    await repository.save_settings(False)
    assert await use_case.execute(_SQUAD) == ConnectCatalog()
