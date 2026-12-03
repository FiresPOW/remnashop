from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import ConnectGuideDetailDto, PanelState
from app.modules.connect_guide.events import ConnectGuideChangedEvent
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository


class PushConnectGuideUseCase(UseCase[int, ConnectGuideDetailDto]):
    required_permission = Permission.CONNECT_GUIDE_PUSH

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        guide_panel_sync: GuidePanelSync,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._guide_panel_sync = guide_panel_sync
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: int) -> ConnectGuideDetailDto:
        async with self._uow:
            guide = await self._connect_guide_repository.get_by_id(data)
        # panel errors surface to the admin as they are
        await self._guide_panel_sync.push(guide)
        async with self._uow:
            guide = await self._connect_guide_repository.get_by_id(data)
            await self._event_publisher.publish(
                ConnectGuideChangedEvent(actor=actor, action="push", guide_id=guide.id)
            )
        logger.info(f"{actor.log} Pushed connect guide '{guide.id}' to the panel")
        return ConnectGuideDetailDto(**vars(guide), panel_state=PanelState.SYNCED)
