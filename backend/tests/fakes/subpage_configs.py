from copy import deepcopy
from typing import Any, Optional
from uuid import UUID, uuid4

from app.core.exceptions import RemnawavePanelUnavailableError
from app.modules.connect_guide.dto import DEFAULT_PANEL_CONFIG_UUID, PanelConfigRefDto
from app.modules.connect_guide.panel import PanelSubpageConfigs


class FakePanelSubpageConfigs(PanelSubpageConfigs):
    """Panel configs without a panel. `configs`: uuid -> (name, config), `squads`: external
    squad -> its config uuid. `unreachable` makes every call raise RemnawavePanelUnavailableError;
    `fail_with` raises that exception on the next call only (config_for_squad returns None instead,
    as the real one never raises)."""

    def __init__(
        self,
        configs: Optional[dict[UUID, tuple[str, dict[str, Any]]]] = None,
        squads: Optional[dict[UUID, Optional[UUID]]] = None,
        unreachable: bool = False,
        fail_with: Optional[Exception] = None,
    ) -> None:
        self.configs = configs if configs is not None else {}
        self.squads = squads if squads is not None else {}
        self.unreachable = unreachable
        self.fail_with = fail_with

    def _check(self) -> None:
        if self.fail_with is not None:
            error, self.fail_with = self.fail_with, None
            raise error
        if self.unreachable:
            raise RemnawavePanelUnavailableError("fake panel unreachable")

    async def list_configs(self) -> list[PanelConfigRefDto]:
        self._check()
        return [PanelConfigRefDto(uuid=uuid, name=name) for uuid, (name, _) in self.configs.items()]

    async def get_config(self, uuid: UUID) -> Optional[dict[str, Any]]:
        self._check()
        row = self.configs.get(uuid)
        return None if row is None else deepcopy(row[1])

    async def clone_default(self, name: str) -> UUID:
        self._check()
        uuid = uuid4()
        default = self.configs.get(DEFAULT_PANEL_CONFIG_UUID, ("", {}))[1]
        self.configs[uuid] = (name, deepcopy(default))
        return uuid

    async def save_config(self, uuid: UUID, name: str, config: dict[str, Any]) -> None:
        self._check()
        self.configs[uuid] = (name, config)

    async def config_for_squad(self, squad: UUID) -> Optional[UUID]:
        if self.unreachable or self.fail_with is not None:
            self.fail_with = None
            return None
        return self.squads.get(squad)
