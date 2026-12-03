from uuid import UUID

from app.modules.backups.dto import RestoreJobDto
from app.modules.backups.restore_store import RestoreStore


class GetBackupRestoreStatusUseCase:
    # no actor: a database restore revokes the session that started it
    def __init__(self, restore_store: RestoreStore) -> None:
        self._restore_store = restore_store

    async def execute(self, restore_id: UUID) -> RestoreJobDto:
        return await self._restore_store.get_status(restore_id)
