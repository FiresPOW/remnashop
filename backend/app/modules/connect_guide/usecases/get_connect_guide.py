from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import ConnectGuideDetailDto
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository


class GetConnectGuideUseCase(UseCase[int, ConnectGuideDetailDto]):
    required_permission = Permission.CONNECT_GUIDE_DETAIL_VIEW

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        guide_panel_sync: GuidePanelSync,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._guide_panel_sync = guide_panel_sync
        self._uow = uow

    async def _execute(self, actor: Actor, data: int) -> ConnectGuideDetailDto:
        async with self._uow:
            guide = await self._connect_guide_repository.get_by_id(data)
        return ConnectGuideDetailDto(
            **vars(guide), panel_state=await self._guide_panel_sync.state(guide)
        )
