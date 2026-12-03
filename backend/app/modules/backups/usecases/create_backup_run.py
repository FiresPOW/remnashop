from functools import partial

from loguru import logger

from app.core.actor import Actor
from app.core.db.uow import UnitOfWork
from app.core.ports import EventPublisher
from app.core.security.permissions import Permission
from app.core.usecase import UseCase
from app.modules.backups.dispatch import RunBackupDispatch
from app.modules.backups.dto import BackupRunDto, StartBackupRunDto
from app.modules.backups.repository import BackupRepository
from app.modules.backups.run_start import create_backup_run


class CreateBackupRunUseCase(UseCase[StartBackupRunDto, BackupRunDto]):
    required_permission = Permission.BACKUPS_RUN_CREATE

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        run_backup_dispatch: RunBackupDispatch,
        event_publisher: EventPublisher,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._run_backup_dispatch = run_backup_dispatch
        self._event_publisher = event_publisher

    async def _execute(self, actor: Actor, data: StartBackupRunDto) -> BackupRunDto:
        async with self._uow:
            run = await create_backup_run(
                self._backup_repository, self._event_publisher, actor, data.kind
            )
            await self._uow.after_commit(
                partial(self._run_backup_dispatch.kiq, kind=data.kind.value, run_id=run.id)
            )
        logger.info(f"{actor.log} Enqueued backup run '{run.id}' ('{run.kind.value}')")
        return run
