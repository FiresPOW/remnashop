from pathlib import Path
from typing import BinaryIO, Final, Optional
from uuid import UUID, uuid4

from app.core.config import AppConfig
from app.core.enums import BackupKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import ConflictError, NotFoundError
from app.core.restore_gate import restore_directory, restore_generation, try_lock
from app.core.utils.time import datetime_now
from app.modules.backups.dto import RestoreJobDto, RestoreStatus
from app.modules.backups.restore_database import database_was_restored

# A message abandoned before the worker gets it can be replaced.
_PENDING_SECONDS: Final[int] = 15 * 60


class RestoreStore:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._media_dir = config.media_dir

    @property
    def directory(self) -> Path:
        return restore_directory(self._media_dir)

    def lock(self) -> BinaryIO:
        handle = try_lock(self.directory / "job.lock")
        if handle is None:
            raise ConflictError(
                "Backup restore is in progress", code=ErrorCode.BACKUP_RESTORE_IN_PROGRESS
            )
        return handle

    def _read(self) -> Optional[RestoreJobDto]:
        try:
            return RestoreJobDto.model_validate_json((self.directory / "job.json").read_bytes())
        except FileNotFoundError:
            return None

    def get(self, restore_id: UUID) -> RestoreJobDto:
        job = self._read()
        if job is None or job.id != restore_id:
            raise NotFoundError("Backup restore not found", code=ErrorCode.BACKUP_RESTORE_NOT_FOUND)
        return job

    async def get_status(self, restore_id: UUID) -> RestoreJobDto:
        job = self.get(restore_id)
        if (
            job.kind is not BackupKind.DATABASE
            or job.status is not RestoreStatus.RUNNING
            or restore_generation(self._media_dir) != restore_id.hex
        ):
            return job
        try:
            lock = self.lock()
        except ConflictError:
            return job
        with lock:
            job = self.get(restore_id)
            if job.status is not RestoreStatus.RUNNING:
                return job
            # The worker may die after removing its own Redis message. The two
            # database names then tell us whether the cutover transaction committed.
            if await database_was_restored(self._config, restore_id):
                self.update(job, RestoreStatus.COMPLETED)
            else:
                self.update(
                    job,
                    RestoreStatus.FAILED,
                    error="The worker stopped before the database switch committed",
                )
            return self.get(restore_id)

    def reserve(self, kind: BackupKind) -> RestoreJobDto:
        job = self._read()
        if (
            job is not None
            and job.status in {RestoreStatus.PENDING, RestoreStatus.RUNNING}
            and (datetime_now() - job.updated_at).total_seconds() < _PENDING_SECONDS
        ):
            raise ConflictError(
                "Backup restore is in progress", code=ErrorCode.BACKUP_RESTORE_IN_PROGRESS
            )
        job = RestoreJobDto(
            id=uuid4(), kind=kind, status=RestoreStatus.PENDING, updated_at=datetime_now()
        )
        self._save(job)
        return job

    def update(
        self, job: RestoreJobDto, status: RestoreStatus, *, error: Optional[str] = None
    ) -> None:
        self._save(
            job.model_copy(update={"status": status, "updated_at": datetime_now(), "error": error})
        )

    def _save(self, job: RestoreJobDto) -> None:
        temporary = self.directory / "job.tmp"
        temporary.write_text(job.model_dump_json())
        temporary.replace(self.directory / "job.json")
