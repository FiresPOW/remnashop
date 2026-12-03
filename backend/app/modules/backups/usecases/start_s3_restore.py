from functools import partial

from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.error_codes import ErrorCode
from app.core.exceptions import ValidationError
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dispatch import RestoreS3Dispatch
from app.modules.backups.dto import RestoreJobDto, RestoreStatus, StartS3RestoreDto
from app.modules.backups.events import BackupChangedEvent
from app.modules.backups.repository import BackupRepository
from app.modules.backups.restore_store import RestoreStore
from app.modules.backups.s3 import is_backup_key
from app.modules.backups.s3_settings import require_s3_connection


class StartS3RestoreUseCase(UseCase[StartS3RestoreDto, RestoreJobDto]):
    required_permission = Permission.BACKUPS_RESTORE

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        restore_store: RestoreStore,
        restore_s3_dispatch: RestoreS3Dispatch,
        event_publisher: EventPublisher,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._store = restore_store
        self._restore_s3_dispatch = restore_s3_dispatch
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: StartS3RestoreDto) -> RestoreJobDto:
        if not is_backup_key(data.key, data.kind):
            raise ValidationError(
                "Invalid S3 backup object", code=ErrorCode.BACKUP_S3_OBJECT_INVALID
            )
        with self._store.lock():
            async with self._uow:
                require_s3_connection(await self._backup_repository.get_settings())
            job = self._store.reserve(data.kind)
            try:
                async with self._uow:
                    await self._event_publisher.publish(
                        BackupChangedEvent(actor=actor, action="restore", kind=data.kind)
                    )
                    await self._uow.after_commit(
                        partial(
                            self._restore_s3_dispatch.kiq,
                            restore_id=str(job.id),
                            key=data.key,
                            etag=data.etag,
                        )
                    )
            except Exception:
                self._store.update(
                    job, RestoreStatus.FAILED, error="Could not queue backup restore"
                )
                raise
        logger.info(f"{actor.log} Started backup restore '{job.id}' ('{data.kind.value}')")
        return job
