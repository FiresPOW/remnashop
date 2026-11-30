from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import (
    PRIMARY_GUIDE_NAME,
    ConnectGuideDetailDto,
    CreateConnectGuideDto,
)
from app.modules.connect_guide.events import ConnectGuideChangedEvent
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.panel_format import platforms_hash
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository


class CreateConnectGuideUseCase(UseCase[CreateConnectGuideDto, ConnectGuideDetailDto]):
    required_permission = Permission.CONNECT_GUIDE_CREATE

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        panel_subpage_configs: PanelSubpageConfigs,
        guide_panel_sync: GuidePanelSync,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._panel = panel_subpage_configs
        self._guide_panel_sync = guide_panel_sync
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: CreateConnectGuideDto) -> ConnectGuideDetailDto:
        repository = self._connect_guide_repository
        async with self._uow:
            taken = await repository.find_by_name(data.name)
        if taken is not None or data.name == PRIMARY_GUIDE_NAME:
            raise ConflictError(
                f"Connect guide name '{data.name}' is taken",
                code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
            )
        # the clone is named after the guide, so the name must be free in the panel too
        if any(ref.name == data.name for ref in await self._panel.list_configs()):
            raise ConflictError(
                f"Panel config name '{data.name}' is taken",
                code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
            )
        clone = await self._panel.clone_default(data.name)
        uuid = clone.uuid
        try:
            async with self._uow:
                # the clone's own platforms: a failed first push reads as not pushed yet
                guide = await repository.create(data.name, uuid, None, platforms_hash(clone.config))
                await self._event_publisher.publish(
                    ConnectGuideChangedEvent(actor=actor, action="create", guide_id=guide.id)
                )
        except Exception:
            # the clone stays in the panel; the admin can link it later
            logger.warning(f"Connect guide '{data.name}' not saved, panel config '{uuid}' left")
            raise
        panel_state = await self._guide_panel_sync.try_push(guide)
        async with self._uow:
            guide = await repository.get_by_id(guide.id)
        logger.info(f"{actor.log} Created connect guide '{guide.id}'")
        return ConnectGuideDetailDto(**vars(guide), panel_state=panel_state)
