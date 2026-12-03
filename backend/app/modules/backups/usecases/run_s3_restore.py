import asyncio
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO, Final

from loguru import logger
from redis.asyncio import Redis

from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.enums import BackupKind
from app.core.exceptions import ConflictError, NotFoundError
from app.core.ports import BotSignals, EventPublisher
from app.core.restore_gate import MEDIA_CUTOVER_JOURNAL
from app.core.usecase import UseCase
from app.modules.backups.dto import BackupSettingsDto, RestoreStatus, RunS3RestoreDto
from app.modules.backups.events import BackupRestoredEvent
from app.modules.backups.repository import BackupRepository
from app.modules.backups.restore_assets import (
    asset_stage,
    drop_older_previous,
    recover_assets,
    replace_assets,
    unpack_assets,
)
from app.modules.backups.restore_database import restore_database_from_archive
from app.modules.backups.restore_errors import BackupRestoreError
from app.modules.backups.restore_store import RestoreStore
from app.modules.backups.s3 import S3Error, download_backup_object, is_backup_key
from app.modules.gateways import YooKassaPaymentMode

# a run's own dump, not the legacy-migration one, a temporary file or a media archive:
# the kept pre-restore database holds what a newer dump did, nothing holds newer media
_RUN_DUMP: Final[re.Pattern[str]] = re.compile(
    r"DATABASE_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_\d+\.dump"
)


class RunS3RestoreUseCase(UseCase[RunS3RestoreDto, None]):
    required_permission = None

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        restore_store: RestoreStore,
        config: AppConfig,
        redis: Redis,
        event_publisher: EventPublisher,
        bot_signals: BotSignals,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._store = restore_store
        self._config = config
        self._redis = redis
        self._event_publisher = event_publisher
        self._bot_signals = bot_signals

    async def _execute(self, actor: Actor, data: RunS3RestoreDto) -> None:
        # the api may still hold the job lock right after its enqueue
        with await self._claim():
            try:
                job = self._store.get(data.restore_id)
            except NotFoundError:
                return
            if job.status in {RestoreStatus.COMPLETED, RestoreStatus.FAILED}:
                return
            self._store.update(job, RestoreStatus.RUNNING)
            try:
                paused_mode = await self._restore(job.kind, data)
            except asyncio.CancelledError:
                # the broker redelivers an interrupted restore
                raise
            except Exception as error:
                if isinstance(error, (S3Error, BackupRestoreError)):
                    detail = str(error)
                elif isinstance(error, TimeoutError):
                    detail = "The restore timed out while waiting for an operation"
                else:
                    detail = f"Backup restore failed: {type(error).__name__}"
                logger.warning(f"Backup restore '{job.id}' failed: {detail}")
                self._store.update(job, RestoreStatus.FAILED, error=detail)
            else:
                if job.kind is BackupKind.DATABASE:
                    await self._drop_unlisted_backups()
                    # the bot caches dialogs, texts and its token from the replaced database
                    await self._bot_signals.restart()
                self._store.update(job, RestoreStatus.COMPLETED)
                logger.info(f"Backup restore '{job.id}' ('{job.kind.value}') completed")
                async with self._uow:
                    await self._event_publisher.publish(
                        BackupRestoredEvent(
                            restore_id=str(job.id),
                            kind=job.kind,
                            key=data.key,
                            paused_recurring_mode=paused_mode,
                        )
                    )

    async def _drop_unlisted_backups(self) -> None:
        # dumps made after the snapshot aren't in the restored history, so rotation
        # would never reach them
        async with self._uow:
            listed = {Path(path).name for path in await self._backup_repository.list_file_paths()}
        try:
            for path in (self._config.media_dir / "backups").iterdir():
                if _RUN_DUMP.fullmatch(path.name) and path.name not in listed:
                    path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove the backups the restored history doesn't list")

    async def _claim(self) -> BinaryIO:
        async with asyncio.timeout(10):
            while True:
                try:
                    return self._store.lock()
                except ConflictError:
                    await asyncio.sleep(0.1)

    async def _restore(self, kind: BackupKind, data: RunS3RestoreDto) -> YooKassaPaymentMode:
        if not is_backup_key(data.key, kind):
            raise BackupRestoreError("Invalid S3 backup object")
        async with self._uow:
            settings = await self._backup_repository.get_settings()
        if kind is BackupKind.ASSETS:
            await self._restore_assets(settings, data)
            return "single"
        with TemporaryDirectory(dir=self._store.directory) as working:
            archive = Path(working) / "download"
            await download_backup_object(settings, data.key, data.etag, archive)
            return await restore_database_from_archive(
                self._config, self._redis, archive, data.restore_id
            )

    async def _restore_assets(self, settings: BackupSettingsDto, data: RunS3RestoreDto) -> None:
        directory = self._store.directory
        media_dir = self._config.media_dir
        staged = asset_stage(directory, data.restore_id)
        if await recover_assets(media_dir, directory, data.restore_id):
            shutil.rmtree(staged.parent, ignore_errors=True)
            return
        shutil.rmtree(staged.parent, ignore_errors=True)
        staged.parent.mkdir()
        try:
            archive = staged.parent / "download"
            await download_backup_object(settings, data.key, data.etag, archive)
            await unpack_assets(archive, staged)
            await replace_assets(media_dir, directory, data.restore_id)
            drop_older_previous(directory, keep=data.restore_id)
        finally:
            if not (directory / MEDIA_CUTOVER_JOURNAL).exists():
                shutil.rmtree(staged.parent, ignore_errors=True)
