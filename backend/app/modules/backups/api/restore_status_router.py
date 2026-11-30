from uuid import UUID

from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Response

from app.api.errors import error_responses
from app.modules.backups.api.schemas import BackupRestoreJobResponse
from app.modules.backups.restore_store import RestoreStore

router = APIRouter(prefix="/backups/restores", tags=["backups"])


@router.get(
    "/{restore_id:uuid}", response_model=BackupRestoreJobResponse, responses=error_responses(404)
)
@inject
async def get_backup_restore_status(
    restore_id: UUID, response: Response, restore_store: FromDishka[RestoreStore]
) -> BackupRestoreJobResponse:
    # The random job ID is a read-only capability. The original login session
    # no longer exists after a database restore.
    response.headers["Cache-Control"] = "no-store"
    return BackupRestoreJobResponse.model_validate(
        await restore_store.get_status(restore_id), from_attributes=True
    )
