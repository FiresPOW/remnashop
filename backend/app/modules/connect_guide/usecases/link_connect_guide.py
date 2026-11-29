from typing import Final

from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError, NotFoundError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.connect_guide.dto import (
    ConnectGuideDetailDto,
    LinkConnectGuideDto,
    LinkedConnectGuideDto,
    PanelState,
)
from app.modules.connect_guide.events import ConnectGuideChangedEvent
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.panel_format import (
    from_panel_config,
    platforms_hash,
    to_panel_config,
)
from app.modules.connect_guide.repository import ConnectGuideRepository

_NAME_MAX_LENGTH: Final[int] = 30


class LinkConnectGuideUseCase(UseCase[LinkConnectGuideDto, LinkedConnectGuideDto]):
    required_permission = Permission.CONNECT_GUIDE_LINK

    def __init__(
        self,
        connect_guide_repository: ConnectGuideRepository,
        panel_subpage_configs: PanelSubpageConfigs,
        event_publisher: EventPublisher,
        uow: UnitOfWork,
    ) -> None:
        self._connect_guide_repository = connect_guide_repository
        self._panel = panel_subpage_configs
        self._event_publisher = event_publisher
        self._uow = uow

    async def _execute(self, actor: Actor, data: LinkConnectGuideDto) -> LinkedConnectGuideDto:
        repository = self._connect_guide_repository
        async with self._uow:
            # the main guide owns the default config; without it a link would claim that uuid
            await repository.get_or_create_primary()
            linked = await repository.find_by_panel_config(data.panel_config_uuid)
        if linked is not None:
            raise ConflictError(
                f"Panel config '{data.panel_config_uuid}' is already linked",
                code=ErrorCode.CONNECT_GUIDE_ALREADY_LINKED,
            )
        config = await self._panel.get_config(data.panel_config_uuid)
        if config is None:
            raise NotFoundError(
                f"Panel config '{data.panel_config_uuid}' not found",
                code=ErrorCode.CONNECT_GUIDE_PANEL_CONFIG_MISSING,
            )
        refs = await self._panel.list_configs()
        name = next((ref.name for ref in refs if ref.uuid == data.panel_config_uuid), None)
        if name is None:
            raise NotFoundError(
                f"Panel config '{data.panel_config_uuid}' not found",
                code=ErrorCode.CONNECT_GUIDE_PANEL_CONFIG_MISSING,
            )
        imported = from_panel_config(config)
        async with self._uow:
            name = await self._free_name(name)
            guide = await repository.create(
                name, data.panel_config_uuid, imported.catalog, platforms_hash(config)
            )
            await self._event_publisher.publish(
                ConnectGuideChangedEvent(actor=actor, action="link", guide_id=guide.id)
            )
        # the hash just stored is the panel's own, so only a lossy import can differ
        in_sync = platforms_hash(to_panel_config(config, imported.catalog)) == platforms_hash(
            config
        )
        panel_state = PanelState.SYNCED if in_sync else PanelState.NOT_PUSHED
        logger.info(f"{actor.log} Linked connect guide '{guide.id}'")
        return LinkedConnectGuideDto(
            detail=ConnectGuideDetailDto(guide=guide, panel_state=panel_state),
            skipped=imported.skipped,
        )

    async def _free_name(self, name: str) -> str:
        base = name[:_NAME_MAX_LENGTH]
        candidate, number = base, 1
        while await self._connect_guide_repository.find_by_name(candidate) is not None:
            number += 1
            suffix = f" {number}"
            candidate = base[: _NAME_MAX_LENGTH - len(suffix)] + suffix
        return candidate
