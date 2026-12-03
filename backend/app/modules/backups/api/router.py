from uuid import UUID

from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, Response

from app.api.dependencies.rate_limit import rate_limit
from app.api.errors import error_responses
from app.core.constants import TIME_1M
from app.modules.backups.api.schemas import BackupRestoreJobResponse
from app.modules.backups.usecases import GetBackupRestoreStatusUseCase

router = APIRouter(prefix="/backups/restores", tags=["backups"])


@router.get(
    "/{restore_id:uuid}",
    response_model=BackupRestoreJobResponse,
    responses=error_responses(404),
    dependencies=[
        Depends(rate_limit(key="backup_restore_status", limit=60, window_seconds=TIME_1M))
    ],
)
@inject
async def get_backup_restore_status(
    restore_id: UUID, response: Response, use_case: FromDishka[GetBackupRestoreStatusUseCase]
) -> BackupRestoreJobResponse:
    # the random id is the capability: no session survives a database restore
    response.headers["Cache-Control"] = "no-store"
    return BackupRestoreJobResponse.model_validate(
        await use_case.execute(restore_id), from_attributes=True
    )
