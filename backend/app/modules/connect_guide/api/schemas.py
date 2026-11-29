from typing import Annotated, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.constants import CONNECT_GUIDE_NAME_MAX_LENGTH
from app.core.dto import ResponseModel
from app.modules.connect_guide.catalog import ConnectCatalog, ConnectPlatform
from app.modules.connect_guide.dto import (
    GUIDE_NAME_MIN_LENGTH,
    GUIDE_NAME_PATTERN,
    ConnectGuideDetailDto,
    ImportSkipReason,
    LinkedConnectGuideDto,
    PanelState,
)

GuideName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        pattern=GUIDE_NAME_PATTERN,
        min_length=GUIDE_NAME_MIN_LENGTH,
        max_length=CONNECT_GUIDE_NAME_MAX_LENGTH,
    ),
]


class PublicConnectGuideResponse(ResponseModel):
    # empty while the guide is switched off: the cabinet falls back to its plain link page
    platforms: list[ConnectPlatform]


class ConnectHandoffVerifyRequest(BaseModel):
    # SHA-256 of the subscription link, never the link itself: the request may be logged on the way
    model_config = ConfigDict(extra="forbid")

    digest: str = Field(min_length=43, max_length=43)
    signature: str = Field(min_length=43, max_length=43)


class ConnectHandoffVerifyResponse(ResponseModel):
    valid: bool


class ConnectGuideSummaryResponse(ResponseModel):
    id: int
    name: str
    panel_config_uuid: UUID
    is_primary: bool
    is_builtin: bool


class ConnectGuideListResponse(ResponseModel):
    items: list[ConnectGuideSummaryResponse]
    total: int
    enabled: bool


class ConnectGuideSettingsRequest(BaseModel):
    enabled: bool


class ConnectGuideSettingsResponse(ResponseModel):
    enabled: bool


class ConnectGuideDetailResponse(ResponseModel):
    id: int
    name: str
    panel_config_uuid: UUID
    is_primary: bool
    is_builtin: bool
    catalog: ConnectCatalog
    panel_state: PanelState

    @classmethod
    def from_dto(cls, detail: ConnectGuideDetailDto) -> "ConnectGuideDetailResponse":
        guide = detail.guide
        return cls(
            id=guide.id,
            name=guide.name,
            panel_config_uuid=guide.panel_config_uuid,
            is_primary=guide.is_primary,
            is_builtin=guide.is_builtin,
            catalog=guide.catalog,
            panel_state=detail.panel_state,
        )


class CreateConnectGuideRequest(BaseModel):
    name: GuideName


class UpdateConnectGuideRequest(BaseModel):
    name: GuideName
    catalog: ConnectCatalog


class LinkConnectGuideRequest(BaseModel):
    panel_config_uuid: UUID


class SkippedItemResponse(ResponseModel):
    path: str
    reason: ImportSkipReason


class LinkedConnectGuideResponse(ResponseModel):
    guide: ConnectGuideDetailResponse
    skipped: list[SkippedItemResponse]

    @classmethod
    def from_dto(cls, linked: LinkedConnectGuideDto) -> "LinkedConnectGuideResponse":
        return cls(
            guide=ConnectGuideDetailResponse.from_dto(linked.detail),
            skipped=[
                SkippedItemResponse.model_validate(item, from_attributes=True)
                for item in linked.skipped
            ],
        )


class PanelConfigResponse(ResponseModel):
    uuid: UUID
    name: str
    linked_guide_id: Optional[int] = None


class PanelConfigListResponse(ResponseModel):
    items: list[PanelConfigResponse]
    total: int
