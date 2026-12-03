from loguru import logger
from remnapy.exceptions import ApiError as RemnawaveApiError

from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import NotFoundError, RemnawavePanelUnavailableError
from app.modules.connect_guide.branding import ShopBranding
from app.modules.connect_guide.dto import ConnectGuideDto, PanelState
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.panel_format import platforms_hash, to_panel_config
from app.modules.connect_guide.repository import ConnectGuideRepository


class GuidePanelSync:
    """Writes a guide into its panel config and tells how the two compare. Panel calls run
    outside any transaction; the caller must not hold one open."""

    def __init__(
        self,
        panel: PanelSubpageConfigs,
        connect_guide_repository: ConnectGuideRepository,
        uow: UnitOfWork,
        branding: ShopBranding,
    ) -> None:
        self._panel = panel
        self._connect_guide_repository = connect_guide_repository
        self._uow = uow
        self._branding = branding

    async def push(self, guide: ConnectGuideDto) -> None:
        panel_config = await self._panel.find_config(guide.panel_config_uuid)
        if panel_config is None:
            raise NotFoundError(
                f"Panel config '{guide.panel_config_uuid}' not found",
                code=ErrorCode.CONNECT_GUIDE_PANEL_CONFIG_MISSING,
            )
        # the shop's name, logo and support link go along: the subscription page shows its brand
        branding = await self._branding.read()
        new = to_panel_config(panel_config.config, guide.catalog, branding)
        await self._panel.save_config(guide.panel_config_uuid, guide.name, new)
        async with self._uow:
            await self._connect_guide_repository.set_pushed_hash(guide.id, platforms_hash(new))

    async def try_push(self, guide: ConnectGuideDto) -> PanelState:
        try:
            await self.push(guide)
        except RemnawavePanelUnavailableError as error:
            logger.warning(f"Connect guide '{guide.id}' not pushed to the panel: {error}")
            return PanelState.UNREACHABLE
        except NotFoundError:
            logger.warning(f"Connect guide '{guide.id}' not pushed: panel config missing")
            return PanelState.MISSING
        except RemnawaveApiError as error:
            logger.warning(f"Connect guide '{guide.id}' not pushed to the panel: {error}")
            return await self.state(guide)
        return PanelState.SYNCED

    async def state(self, guide: ConnectGuideDto) -> PanelState:
        try:
            panel_config = await self._panel.find_config(guide.panel_config_uuid)
        except (RemnawavePanelUnavailableError, RemnawaveApiError) as error:
            logger.warning(f"Panel config of connect guide '{guide.id}' unreadable: {error}")
            return PanelState.UNREACHABLE
        if panel_config is None:
            return PanelState.MISSING
        config = panel_config.config
        expected = platforms_hash(to_panel_config(config, guide.catalog))
        actual = platforms_hash(config)
        if actual == expected:
            return PanelState.SYNCED
        if actual == guide.pushed_hash:
            return PanelState.NOT_PUSHED
        return PanelState.CHANGED_IN_PANEL
