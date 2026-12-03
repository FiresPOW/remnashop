from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission, PermissionPolicy
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import (
    PRIMARY_GUIDE_NAME,
    ConnectGuideDetailDto,
    UpdateConnectGuideDto,
)
from app.modules.connect_guide.events import ConnectGuideChangedEvent
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository


class UpdateConnectGuideUseCase(UseCase[UpdateConnectGuideDto, ConnectGuideDetailDto]):
    required_permission = Permission.CONNECT_GUIDE_MANAGE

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

    async def _execute(self, actor: Actor, data: UpdateConnectGuideDto) -> ConnectGuideDetailDto:
        repository = self._connect_guide_repository
        async with self._uow:
            current = await repository.get_by_id(data.guide_id)
            same_name = await repository.find_by_name(data.name)
        if current.is_primary and data.name != PRIMARY_GUIDE_NAME:
            raise ConflictError(
                "The main connect guide can't be renamed",
                code=ErrorCode.CONNECT_GUIDE_PRIMARY_LOCKED,
            )
        if not current.is_primary and (
            data.name == PRIMARY_GUIDE_NAME
            or (same_name is not None and same_name.id != current.id)
        ):
            raise ConflictError(
                f"Connect guide name '{data.name}' is taken",
                code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
            )
        # the push renames the guide's own config; another one already named so is not ours
        if data.name != current.name and any(
            ref.name == data.name and ref.uuid != current.panel_config_uuid
            for ref in await self._panel.list_configs()
        ):
            raise ConflictError(
                f"Panel config name '{data.name}' is taken",
                code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
            )
        async with self._uow:
            # a parallel rename may have taken the name during the panel call
            same_name = await repository.find_by_name(data.name)
            if same_name is not None and same_name.id != current.id:
                raise ConflictError(
                    f"Connect guide name '{data.name}' is taken",
                    code=ErrorCode.CONNECT_GUIDE_NAME_TAKEN,
                )
            guide = await repository.update(data.guide_id, data.name, data.catalog)
            await self._event_publisher.publish(
                ConnectGuideChangedEvent(actor=actor, action="update", guide_id=guide.id)
            )
        if PermissionPolicy.has_permission(actor, Permission.CONNECT_GUIDE_PUSH):
            panel_state = await self._guide_panel_sync.try_push(guide)
        else:
            panel_state = await self._guide_panel_sync.state(guide)
        async with self._uow:
            guide = await repository.get_by_id(guide.id)
        logger.info(f"{actor.log} Updated connect guide '{guide.id}'")
        return ConnectGuideDetailDto(**vars(guide), panel_state=panel_state)
