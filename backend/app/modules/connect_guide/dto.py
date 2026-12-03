from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final, Optional
from uuid import UUID

from app.modules.connect_guide.catalog import ConnectCatalog, PlatformId

DEFAULT_PANEL_CONFIG_UUID: Final[UUID] = UUID(int=0)
PRIMARY_GUIDE_NAME: Final[str] = "Default"
GUIDE_NAME_PATTERN: Final[str] = r"^[A-Za-z0-9_\s-]+$"
GUIDE_NAME_MIN_LENGTH: Final[int] = 2


class PanelState(StrEnum):
    SYNCED = "SYNCED"
    NOT_PUSHED = "NOT_PUSHED"
    CHANGED_IN_PANEL = "CHANGED_IN_PANEL"
    MISSING = "MISSING"
    UNREACHABLE = "UNREACHABLE"


class ImportSkipReason(StrEnum):
    EMPTY_TEXT = "EMPTY_TEXT"
    EMPTY_APP = "EMPTY_APP"
    NOT_HTTPS = "NOT_HTTPS"
    UNSUPPORTED_TEMPLATE = "UNSUPPORTED_TEMPLATE"
    FORBIDDEN_SCHEME = "FORBIDDEN_SCHEME"
    OVER_LIMIT = "OVER_LIMIT"


@dataclass(frozen=True, kw_only=True)
class PanelBrandingDto:
    """The shop's name, logo and support link for the panel config's branding.
    None keeps the panel's."""

    title: Optional[str] = None
    logo_url: Optional[str] = None
    support_url: Optional[str] = None


@dataclass(frozen=True, kw_only=True)
class ConnectGuideDto:
    id: int
    name: str
    panel_config_uuid: UUID
    catalog: ConnectCatalog
    # catalog not saved: the built-in one, which follows the release
    is_builtin: bool
    pushed_hash: Optional[str]

    @property
    def is_primary(self) -> bool:
        return self.panel_config_uuid == DEFAULT_PANEL_CONFIG_UUID


@dataclass(frozen=True, kw_only=True)
class ConnectGuideDetailDto(ConnectGuideDto):
    panel_state: PanelState


@dataclass(frozen=True, kw_only=True)
class ConnectGuideListDto:
    items: list[ConnectGuideDto]
    total: int
    enabled: bool


@dataclass(frozen=True, kw_only=True)
class ConnectGuideSettingsDto:
    enabled: bool


@dataclass(frozen=True, kw_only=True)
class PanelConfigRefDto:
    uuid: UUID
    name: str


@dataclass(frozen=True, kw_only=True)
class PanelSubpageConfigDto:
    uuid: UUID
    name: str
    config: dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class PanelConfigDto:
    uuid: UUID
    name: str
    linked_guide_id: Optional[int]


@dataclass(frozen=True, kw_only=True)
class SkippedItemDto:
    platform: PlatformId
    app: Optional[str] = None
    # 1-based
    step: Optional[int] = None
    button: Optional[int] = None
    reason: ImportSkipReason


@dataclass(frozen=True, kw_only=True)
class ImportedCatalogDto:
    catalog: ConnectCatalog
    skipped: list[SkippedItemDto]


@dataclass(frozen=True, kw_only=True)
class LinkedConnectGuideDto:
    guide: ConnectGuideDetailDto
    skipped: list[SkippedItemDto]


@dataclass(frozen=True, kw_only=True)
class CreateConnectGuideDto:
    name: str


@dataclass(frozen=True, kw_only=True)
class LinkConnectGuideDto:
    panel_config_uuid: UUID


@dataclass(frozen=True, kw_only=True)
class UpdateConnectGuideDto:
    guide_id: int
    name: str
    catalog: ConnectCatalog
