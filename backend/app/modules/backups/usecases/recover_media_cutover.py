from loguru import logger

from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.exceptions import ConflictError
from app.core.restore_gate import MEDIA_CUTOVER_JOURNAL
from app.core.usecase import UseCase
from app.modules.backups.restore_assets import recover_cutover
from app.modules.backups.restore_store import RestoreStore


class RecoverMediaCutoverUseCase(UseCase[None, None]):
    required_permission = None

    def __init__(self, restore_store: RestoreStore, config: AppConfig) -> None:
        self._store = restore_store
        self._config = config

    async def _execute(self, actor: Actor, data: None) -> None:
        # the journal holds every process off until rolled back, and a failed rollback
        # leaves no restore behind to retry it
        if not (self._store.directory / MEDIA_CUTOVER_JOURNAL).exists():
            return
        try:
            lock = self._store.lock()
        except ConflictError:
            return  # a running restore owns its cutover
        with lock:
            await recover_cutover(self._config.media_dir, self._store.directory)
        logger.warning("Rolled back an interrupted media restore")
