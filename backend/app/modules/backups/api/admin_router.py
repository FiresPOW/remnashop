from typing import Optional

from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import FileResponse

from app.api.dependencies.admin import require_admin
from app.api.errors import error_responses
from app.core.actor import Actor
from app.core.constants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from app.core.enums import BackupKind, BackupRunStatus
from app.modules.backups.api.schemas import (
    BackupRestoreJobResponse,
    BackupRunPageResponse,
    BackupRunResponse,
    BackupSettingsResponse,
    BackupStatsResponse,
    CreateBackupRunRequest,
    S3BackupListResponse,
    S3BackupObjectResponse,
    S3BackupRunListResponse,
    S3ConnectionSettingsRequest,
    S3ConnectionTestResponse,
    StartS3RestoreRequest,
    UpdateBackupSettingsRequest,
)
from app.modules.backups.dto import (
    ListBackupRunsDto,
    ListS3BackupsDto,
    S3ConnectionSettingsDto,
    StartBackupRunDto,
    StartS3RestoreDto,
    UpdateBackupSettingsDto,
)
from app.modules.backups.usecases import (
    CancelBackupRunUseCase,
    CreateBackupRunUseCase,
    CreateS3BackupRunsUseCase,
    DeleteBackupRunUseCase,
    DownloadBackupRunUseCase,
    GetBackupRunUseCase,
    GetBackupSettingsUseCase,
    GetBackupStatsUseCase,
    ListBackupRunsUseCase,
    ListS3BackupsUseCase,
    ResetBackupSettingsUseCase,
    StartS3RestoreUseCase,
    TestS3ConnectionUseCase,
    UpdateBackupSettingsUseCase,
)

router = APIRouter(prefix="/backups", tags=["backups"])


@router.get("/settings", response_model=BackupSettingsResponse)
@inject
async def get_backup_settings(
    use_case: FromDishka[GetBackupSettingsUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupSettingsResponse:
    settings = await use_case(actor)
    return BackupSettingsResponse.model_validate(settings, from_attributes=True)


@router.patch("/settings", response_model=BackupSettingsResponse, responses=error_responses(400))
@inject
async def update_backup_settings(
    body: UpdateBackupSettingsRequest,
    use_case: FromDishka[UpdateBackupSettingsUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupSettingsResponse:
    settings = await use_case(
        actor,
        UpdateBackupSettingsDto(
            enabled=body.enabled,
            interval_hours=body.interval_hours,
            max_files=body.max_files,
            s3_enabled=body.s3_enabled,
            s3_addressing_style=body.s3_addressing_style,
            s3_endpoint=str(body.s3_endpoint) if body.s3_endpoint is not None else None,
            s3_bucket=body.s3_bucket,
            s3_region=body.s3_region,
            s3_access_key=(
                body.s3_access_key.get_secret_value() if body.s3_access_key is not None else None
            ),
            s3_secret_key=(
                body.s3_secret_key.get_secret_value() if body.s3_secret_key is not None else None
            ),
            s3_database=body.s3_database,
            s3_assets=body.s3_assets,
        ),
    )
    return BackupSettingsResponse.model_validate(settings, from_attributes=True)


@router.post(
    "/settings/actions/test-s3-connection",
    response_model=S3ConnectionTestResponse,
    responses=error_responses(400),
)
@inject
async def test_s3_backup_connection(
    body: S3ConnectionSettingsRequest,
    use_case: FromDishka[TestS3ConnectionUseCase],
    actor: Actor = Depends(require_admin),
) -> S3ConnectionTestResponse:
    result = await use_case(
        actor,
        S3ConnectionSettingsDto(
            s3_addressing_style=body.s3_addressing_style,
            s3_endpoint=str(body.s3_endpoint) if body.s3_endpoint is not None else None,
            s3_bucket=body.s3_bucket,
            s3_region=body.s3_region,
            s3_access_key=(
                body.s3_access_key.get_secret_value() if body.s3_access_key is not None else None
            ),
            s3_secret_key=(
                body.s3_secret_key.get_secret_value() if body.s3_secret_key is not None else None
            ),
        ),
    )
    return S3ConnectionTestResponse.model_validate(result, from_attributes=True)


@router.post("/settings/actions/reset", response_model=BackupSettingsResponse)
@inject
async def reset_backup_settings(
    use_case: FromDishka[ResetBackupSettingsUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupSettingsResponse:
    settings = await use_case(actor)
    return BackupSettingsResponse.model_validate(settings, from_attributes=True)


@router.get("/summary", response_model=BackupStatsResponse)
@inject
async def get_backup_summary(
    use_case: FromDishka[GetBackupStatsUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupStatsResponse:
    stats = await use_case(actor)
    return BackupStatsResponse.model_validate(stats, from_attributes=True)


@router.post(
    "/runs",
    response_model=BackupRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=error_responses(409),
)
@inject
async def create_backup_run(
    body: CreateBackupRunRequest,
    use_case: FromDishka[CreateBackupRunUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupRunResponse:
    run = await use_case(actor, StartBackupRunDto(kind=body.kind))
    return BackupRunResponse.model_validate(run, from_attributes=True)


@router.post(
    "/runs/actions/run-s3",
    response_model=S3BackupRunListResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=error_responses(400, 409),
)
@inject
async def create_s3_backup_runs(
    use_case: FromDishka[CreateS3BackupRunsUseCase],
    actor: Actor = Depends(require_admin),
) -> S3BackupRunListResponse:
    runs = await use_case(actor)
    return S3BackupRunListResponse(
        items=[BackupRunResponse.model_validate(run, from_attributes=True) for run in runs],
        total=len(runs),
    )


@router.get("/runs", response_model=BackupRunPageResponse)
@inject
async def list_backup_runs(
    use_case: FromDishka[ListBackupRunsUseCase],
    actor: Actor = Depends(require_admin),
    kind: Optional[BackupKind] = Query(default=None),
    status_filter: Optional[BackupRunStatus] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
) -> BackupRunPageResponse:
    runs, total = await use_case(
        actor, ListBackupRunsDto(kind=kind, status=status_filter, page=page, page_size=page_size)
    )
    return BackupRunPageResponse(
        items=[BackupRunResponse.model_validate(r, from_attributes=True) for r in runs],
        total=total,
    )


@router.get("/runs/{run_id:int}", response_model=BackupRunResponse, responses=error_responses(404))
@inject
async def get_backup_run(
    run_id: int,
    use_case: FromDishka[GetBackupRunUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupRunResponse:
    run = await use_case(actor, run_id)
    return BackupRunResponse.model_validate(run, from_attributes=True)


@router.get("/runs/{run_id:int}/download", response_class=Response, responses=error_responses(404))
@inject
async def download_backup_run(
    run_id: int,
    use_case: FromDishka[DownloadBackupRunUseCase],
    actor: Actor = Depends(require_admin),
) -> FileResponse:
    path = await use_case(actor, run_id)
    return FileResponse(path, filename=path.name, media_type="application/octet-stream")


@router.post(
    "/runs/{run_id:int}/actions/cancel",
    response_model=BackupRunResponse,
    responses=error_responses(400, 404),
)
@inject
async def cancel_backup_run(
    run_id: int,
    use_case: FromDishka[CancelBackupRunUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupRunResponse:
    run = await use_case(actor, run_id)
    return BackupRunResponse.model_validate(run, from_attributes=True)


@router.delete(
    "/runs/{run_id:int}", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(404)
)
@inject
async def delete_backup_run(
    run_id: int,
    use_case: FromDishka[DeleteBackupRunUseCase],
    actor: Actor = Depends(require_admin),
) -> None:
    await use_case(actor, run_id)


@router.get("/s3/objects", response_model=S3BackupListResponse, responses=error_responses(400))
@inject
async def list_s3_backup_objects(
    kind: BackupKind,
    use_case: FromDishka[ListS3BackupsUseCase],
    actor: Actor = Depends(require_admin),
) -> S3BackupListResponse:
    items, total = await use_case(actor, ListS3BackupsDto(kind=kind))
    return S3BackupListResponse(
        items=[S3BackupObjectResponse.model_validate(item, from_attributes=True) for item in items],
        total=total,
    )


@router.post(
    "/restores",
    response_model=BackupRestoreJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=error_responses(400, 409),
)
@inject
async def start_s3_backup_restore(
    body: StartS3RestoreRequest,
    use_case: FromDishka[StartS3RestoreUseCase],
    actor: Actor = Depends(require_admin),
) -> BackupRestoreJobResponse:
    result = await use_case(actor, StartS3RestoreDto(kind=body.kind, key=body.key, etag=body.etag))
    return BackupRestoreJobResponse.model_validate(result, from_attributes=True)
