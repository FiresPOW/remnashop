import asyncio
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from loguru import logger
from redis.asyncio import Redis

from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.db.uow import UnitOfWork
from app.core.enums import BackupKind
from app.core.exceptions import ConflictError, NotFoundError
from app.core.restore_gate import MEDIA_CUTOVER_JOURNAL
from app.core.usecase import UseCase
from app.modules.backups.dto import BackupSettingsDto, RestoreStatus, RunS3RestoreDto
from app.modules.backups.repository import BackupRepository
from app.modules.backups.restore_assets import (
    asset_stage,
    recover_assets,
    replace_assets,
    unpack_assets,
)
from app.modules.backups.restore_database import restore_database_from_archive
from app.modules.backups.restore_errors import BackupRestoreError
from app.modules.backups.restore_store import RestoreStore
from app.modules.backups.s3 import S3UploadError, download_backup_object, is_backup_key


class RunS3RestoreUseCase(UseCase[RunS3RestoreDto, None]):
    required_permission = None

    def __init__(
        self,
        backup_repository: BackupRepository,
        uow: UnitOfWork,
        restore_store: RestoreStore,
        config: AppConfig,
        redis: Redis,
    ) -> None:
        self._backup_repository = backup_repository
        self._uow = uow
        self._store = restore_store
        self._config = config
        self._redis = redis

    async def _execute(self, actor: Actor, data: RunS3RestoreDto) -> None:
        # A delivery can race the API's final enqueue acknowledgement. Wait briefly
        # for it to leave the reservation lock before declaring the delivery failed.
        with await self._claim():
            try:
                job = self._store.get(data.restore_id)
            except NotFoundError:
                return
            if job.status in {RestoreStatus.COMPLETED, RestoreStatus.FAILED}:
                return
            self._store.update(job, RestoreStatus.RUNNING)
            try:
                await self._restore(job.kind, data)
            except asyncio.CancelledError:
                # The broker can redeliver an interrupted restore.
                raise
            except Exception as error:
                if isinstance(error, (S3UploadError, BackupRestoreError)):
                    detail = str(error)
                elif isinstance(error, TimeoutError):
                    detail = "The restore timed out while waiting for an operation"
                else:
                    detail = f"Backup restore failed: {type(error).__name__}"
                logger.warning(f"Backup restore '{job.id}' failed: {detail}")
                self._store.update(job, RestoreStatus.FAILED, error=detail)
            else:
                self._store.update(job, RestoreStatus.COMPLETED)

    async def _claim(self) -> BinaryIO:
        async with asyncio.timeout(10):
            while True:
                try:
                    return self._store.lock()
                except ConflictError:
                    await asyncio.sleep(0.1)

    async def _restore(self, kind: BackupKind, data: RunS3RestoreDto) -> None:
        if not is_backup_key(data.key, kind):
            raise BackupRestoreError("Invalid S3 backup object")
        async with self._uow:
            settings = await self._backup_repository.get_settings()
        if kind is BackupKind.ASSETS:
            await self._restore_assets(settings, data)
            return
        with TemporaryDirectory(dir=self._store.directory) as working:
            archive = Path(working) / "download"
            await download_backup_object(settings, data.key, data.etag, archive)
            await restore_database_from_archive(self._config, self._redis, archive, data.restore_id)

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
        finally:
            if not (directory / MEDIA_CUTOVER_JOURNAL).exists():
                shutil.rmtree(staged.parent, ignore_errors=True)
