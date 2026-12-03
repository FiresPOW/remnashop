from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import PanelConfigDto
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.repository import ConnectGuideRepository


class ListPanelConfigsUseCase(UseCase[None, list[PanelConfigDto]]):
    required_permission = Permission.CONNECT_GUIDE_PANEL_CONFIGS_VIEW

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        panel_subpage_configs: PanelSubpageConfigs,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._panel = panel_subpage_configs
        self._uow = uow

    async def _execute(self, actor: Actor, data: None) -> list[PanelConfigDto]:
        refs = await self._panel.list_configs()
        async with self._uow:
            guides = await self._connect_guide_repository.list()
        linked = {guide.panel_config_uuid: guide.id for guide in guides}
        return [
            PanelConfigDto(uuid=ref.uuid, name=ref.name, linked_guide_id=linked.get(ref.uuid))
            for ref in refs
        ]
