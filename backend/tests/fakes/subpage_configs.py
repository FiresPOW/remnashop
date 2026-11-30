from copy import deepcopy
from typing import Any, Optional
from uuid import UUID, uuid4

from app.core.exceptions import RemnawavePanelUnavailableError
from app.modules.connect_guide.branding import ShopBranding
from app.modules.connect_guide.dto import (
    DEFAULT_PANEL_CONFIG_UUID,
    PanelBrandingDto,
    PanelConfigRefDto,
    PanelSubpageConfigDto,
)
from app.modules.connect_guide.panel import PanelSubpageConfigs


class FakePanelSubpageConfigs(PanelSubpageConfigs):
    """Panel configs without a panel. `configs`: uuid -> (name, config), `squads`: external
    squad -> its config uuid. `unreachable` makes every call raise RemnawavePanelUnavailableError;
    `fail_with` raises that exception on the next call only, or on the next call of the method named
    by `fail_on` (config_for_squad returns None instead, as the real one never raises)."""

    def __init__(
        self,
        configs: Optional[dict[UUID, tuple[str, dict[str, Any]]]] = None,
        squads: Optional[dict[UUID, Optional[UUID]]] = None,
        unreachable: bool = False,
        fail_with: Optional[Exception] = None,
        fail_on: Optional[str] = None,
    ) -> None:
        self.configs = configs if configs is not None else {}
        self.squads = squads if squads is not None else {}
        self.unreachable = unreachable
        self.fail_with = fail_with
        self.fail_on = fail_on

    def _check(self, method: str) -> None:
        if self.fail_with is not None and self.fail_on in (None, method):
            error, self.fail_with = self.fail_with, None
            raise error
        if self.unreachable:
            raise RemnawavePanelUnavailableError("fake panel unreachable")

    async def list_configs(self) -> list[PanelConfigRefDto]:
        self._check("list_configs")
        return [PanelConfigRefDto(uuid=uuid, name=name) for uuid, (name, _) in self.configs.items()]

    async def find_config(self, uuid: UUID) -> Optional[PanelSubpageConfigDto]:
        self._check("find_config")
        row = self.configs.get(uuid)
        if row is None:
            return None
        return PanelSubpageConfigDto(uuid=uuid, name=row[0], config=deepcopy(row[1]))

    async def clone_default(self, name: str) -> PanelSubpageConfigDto:
        self._check("clone_default")
        uuid = uuid4()
        default = self.configs.get(DEFAULT_PANEL_CONFIG_UUID, ("", {}))[1]
        self.configs[uuid] = (name, deepcopy(default))
        return PanelSubpageConfigDto(uuid=uuid, name=name, config=deepcopy(default))

    async def save_config(self, uuid: UUID, name: str, config: dict[str, Any]) -> None:
        self._check("save_config")
        self.configs[uuid] = (name, config)

    async def config_for_squad(self, squad: UUID) -> Optional[UUID]:
        if self.fail_with is not None and self.fail_on in (None, "config_for_squad"):
            self.fail_with = None
            return None
        if self.unreachable:
            return None
        return self.squads.get(squad)


class FakeShopBranding(ShopBranding):
    """The shop's branding without settings rows: `branding` is what a push writes."""

    def __init__(self, branding: Optional[PanelBrandingDto] = None) -> None:
        self.branding = branding if branding is not None else PanelBrandingDto()

    async def read(self) -> PanelBrandingDto:
        return self.branding
