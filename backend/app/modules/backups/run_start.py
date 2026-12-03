from app.core.actor import Actor, actor_user_id
from app.core.enums import BackupKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError
from app.core.ports import EventPublisher
from app.core.utils.time import datetime_now
from app.modules.backups.dto import STALE_RUN_AFTER, BackupRunDto, CreateBackupRunDto
from app.modules.backups.events import BackupChangedEvent
from app.modules.backups.repository import BackupRepository


async def create_backup_run(
    backup_repository: BackupRepository,
    event_publisher: EventPublisher,
    actor: Actor,
    kind: BackupKind,
) -> BackupRunDto:
    """Runs inside the caller's unit of work; the caller schedules the dispatch."""
    await backup_repository.lock_kind(kind)
    if await backup_repository.has_active(kind, started_after=datetime_now() - STALE_RUN_AFTER):
        raise ConflictError(
            f"A '{kind.value}' backup is already running", code=ErrorCode.BACKUP_ALREADY_RUNNING
        )
    run = await backup_repository.create_run(
        CreateBackupRunDto(kind=kind, triggered_by=actor_user_id(actor))
    )
    await event_publisher.publish(
        BackupChangedEvent(actor=actor, action="run", run_id=run.id, kind=kind)
    )
    return run
