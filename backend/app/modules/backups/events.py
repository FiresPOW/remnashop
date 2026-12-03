from dataclasses import dataclass, field
from typing import ClassVar, Literal, Optional

from app.core.enums import BackupKind
from app.core.events import ActorEvent, EventCategory, SystemEvent
from app.modules.gateways import YooKassaPaymentMode


@dataclass(frozen=True, kw_only=True)
class BackupFailedEvent(SystemEvent):
    category: ClassVar[EventCategory] = EventCategory.INFRASTRUCTURE
    run_id: int
    kind: BackupKind
    error: str


@dataclass(frozen=True, kw_only=True)
class BackupChangedEvent(ActorEvent):
    category: ClassVar[EventCategory] = EventCategory.SETTINGS
    action: Literal["cancel", "delete", "run", "settings", "settings_reset", "restore"]
    run_id: Optional[int] = None
    kind: Optional[BackupKind] = None
    changed_fields: list[str] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class BackupCompletedEvent(SystemEvent):
    category: ClassVar[EventCategory] = EventCategory.INFRASTRUCTURE
    run_id: int
    kind: BackupKind
    size_bytes: int


@dataclass(frozen=True, kw_only=True)
class BackupS3UploadFailedEvent(SystemEvent):
    # the local copy is there; only the off-site one is missing
    category: ClassVar[EventCategory] = EventCategory.INFRASTRUCTURE
    run_id: int
    kind: BackupKind
    error: str


@dataclass(frozen=True, kw_only=True)
class BackupRestoredEvent(SystemEvent):
    category: ClassVar[EventCategory] = EventCategory.SETTINGS
    restore_id: str
    kind: BackupKind
    key: str
    # YooKassa's mode before the restore paused auto-renewal; "single": nothing paused
    paused_recurring_mode: YooKassaPaymentMode = "single"
