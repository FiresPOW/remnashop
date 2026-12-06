from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission, PermissionPolicy
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import ConnectGuideDetailDto
from app.modules.connect_guide.events import ConnectGuideChangedEvent
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository


class ResetConnectGuideUseCase(UseCase[int, ConnectGuideDetailDto]):
    required_permission = Permission.CONNECT_GUIDE_MANAGE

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
            repository = self._connect_guide_repository
            current = await repository.get_by_id(data)
            guide = await repository.update(data, current.name, None)
            await self._event_publisher.publish(
                ConnectGuideChangedEvent(actor=actor, action="reset", guide_id=guide.id)
            )
        if PermissionPolicy.has_permission(actor, Permission.CONNECT_GUIDE_PUSH):
            panel_state = await self._guide_panel_sync.try_push(guide)
        else:
            panel_state = await self._guide_panel_sync.state(guide)
        async with self._uow:
            guide = await repository.get_by_id(guide.id)
        logger.info(f"{actor.log} Reset connect guide '{guide.id}'")
        return ConnectGuideDetailDto(**vars(guide), panel_state=panel_state)
