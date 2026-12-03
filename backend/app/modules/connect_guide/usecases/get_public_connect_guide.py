from typing import Optional
from uuid import UUID

from app.core.db.uow import UnitOfWork
from app.modules.connect_guide.catalog import ConnectCatalog
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.repository import ConnectGuideRepository


class GetPublicConnectGuideUseCase:
    """Zero-session: the cabinet's connect screen, and the browser page a Mini App deep link hops
    through, which has no cabinet session. A switched-off guide is an empty catalog. The guide is
    the one linked to the squad's panel config; anything else falls back to the primary one."""

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        panel_subpage_configs: PanelSubpageConfigs,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._panel_subpage_configs = panel_subpage_configs
        self._uow = uow

    async def execute(self, external_squad: Optional[UUID]) -> ConnectCatalog:
        # a panel call never runs inside the transaction
        config = (
            await self._panel_subpage_configs.config_for_squad(external_squad)
            if external_squad is not None
            else None
        )
        async with self._uow:
            repository = self._connect_guide_repository
            if not (await repository.get_settings()).enabled:
                return ConnectCatalog()
            guide = await repository.find_by_panel_config(config) if config is not None else None
            if guide is None:
                guide = await repository.get_or_create_primary()
        return guide.catalog
