from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies.admin import require_admin
from app.api.errors import error_responses
from app.core.actor import Actor
from app.modules.connect_guide.api.schemas import (
    ConnectGuideDetailResponse,
    ConnectGuideListResponse,
    ConnectGuideSettingsRequest,
    ConnectGuideSettingsResponse,
    ConnectGuideSummaryResponse,
    CreateConnectGuideRequest,
    LinkConnectGuideRequest,
    LinkedConnectGuideResponse,
    PanelConfigListResponse,
    PanelConfigResponse,
    UpdateConnectGuideRequest,
)
from app.modules.connect_guide.dto import (
    ConnectGuideSettingsDto,
    CreateConnectGuideDto,
    LinkConnectGuideDto,
    UpdateConnectGuideDto,
)
from app.modules.connect_guide.usecases import (
    CreateConnectGuideUseCase,
    DeleteConnectGuideUseCase,
    GetConnectGuideUseCase,
    LinkConnectGuideUseCase,
    ListConnectGuidesUseCase,
    ListPanelConfigsUseCase,
    PushConnectGuideUseCase,
    ResetConnectGuideUseCase,
    UpdateConnectGuideSettingsUseCase,
    UpdateConnectGuideUseCase,
)

router = APIRouter(prefix="/connect-guides", tags=["connect-guide"])


@router.get("", response_model=ConnectGuideListResponse)
@inject
async def list_connect_guides(
    use_case: FromDishka[ListConnectGuidesUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideListResponse:
    guides = await use_case(actor)
    return ConnectGuideListResponse(
        items=[
            ConnectGuideSummaryResponse.model_validate(guide, from_attributes=True)
            for guide in guides.items
        ],
        total=guides.total,
        enabled=guides.enabled,
    )


@router.put("/settings", response_model=ConnectGuideSettingsResponse)
@inject
async def update_connect_guide_settings(
    body: ConnectGuideSettingsRequest,
    use_case: FromDishka[UpdateConnectGuideSettingsUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideSettingsResponse:
    settings = await use_case(actor, ConnectGuideSettingsDto(enabled=body.enabled))
    return ConnectGuideSettingsResponse.model_validate(settings, from_attributes=True)


@router.get(
    "/panel-configs", response_model=PanelConfigListResponse, responses=error_responses(502, 503)
)
@inject
async def list_panel_configs(
    use_case: FromDishka[ListPanelConfigsUseCase],
    actor: Actor = Depends(require_admin),
) -> PanelConfigListResponse:
    configs = await use_case(actor)
    items = [PanelConfigResponse.model_validate(config, from_attributes=True) for config in configs]
    return PanelConfigListResponse(items=items, total=len(items))


@router.get(
    "/{guide_id:int}", response_model=ConnectGuideDetailResponse, responses=error_responses(404)
)
@inject
async def get_connect_guide(
    guide_id: int,
    use_case: FromDishka[GetConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideDetailResponse:
    return ConnectGuideDetailResponse.from_dto(await use_case(actor, guide_id))


@router.post(
    "",
    response_model=ConnectGuideDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(409, 502, 503),
)
@inject
async def create_connect_guide(
    body: CreateConnectGuideRequest,
    use_case: FromDishka[CreateConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideDetailResponse:
    detail = await use_case(actor, CreateConnectGuideDto(name=body.name))
    return ConnectGuideDetailResponse.from_dto(detail)


@router.post(
    "/actions/link",
    response_model=LinkedConnectGuideResponse,
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(404, 409, 502, 503),
)
@inject
async def link_connect_guide(
    body: LinkConnectGuideRequest,
    use_case: FromDishka[LinkConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> LinkedConnectGuideResponse:
    linked = await use_case(actor, LinkConnectGuideDto(panel_config_uuid=body.panel_config_uuid))
    return LinkedConnectGuideResponse.from_dto(linked)


@router.put(
    "/{guide_id:int}",
    response_model=ConnectGuideDetailResponse,
    responses=error_responses(404, 409),
)
@inject
async def update_connect_guide(
    guide_id: int,
    body: UpdateConnectGuideRequest,
    use_case: FromDishka[UpdateConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideDetailResponse:
    detail = await use_case(
        actor, UpdateConnectGuideDto(guide_id=guide_id, name=body.name, catalog=body.catalog)
    )
    return ConnectGuideDetailResponse.from_dto(detail)


@router.post(
    "/{guide_id:int}/actions/push",
    response_model=ConnectGuideDetailResponse,
    responses=error_responses(404, 502, 503),
)
@inject
async def push_connect_guide(
    guide_id: int,
    use_case: FromDishka[PushConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideDetailResponse:
    return ConnectGuideDetailResponse.from_dto(await use_case(actor, guide_id))


@router.post(
    "/{guide_id:int}/actions/reset",
    response_model=ConnectGuideDetailResponse,
    responses=error_responses(404),
)
@inject
async def reset_connect_guide(
    guide_id: int,
    use_case: FromDishka[ResetConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> ConnectGuideDetailResponse:
    return ConnectGuideDetailResponse.from_dto(await use_case(actor, guide_id))


@router.delete(
    "/{guide_id:int}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=error_responses(404, 409),
)
@inject
async def delete_connect_guide(
    guide_id: int,
    use_case: FromDishka[DeleteConnectGuideUseCase],
    actor: Actor = Depends(require_admin),
) -> Response:
    await use_case(actor, guide_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
