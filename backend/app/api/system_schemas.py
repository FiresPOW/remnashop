from datetime import datetime
from typing import Literal, Optional

from app.core.dto import ResponseModel
from app.core.security.permissions import Permission


class GitInfoResponse(ResponseModel):
    commit_sha: Optional[str]
    commit_date: Optional[datetime]
    branch: Optional[str]
    is_official_build: bool


class CabinetBuildResponse(ResponseModel):
    repository_url: str
    # unknown until the cabinet's proxy forwards a request with its build
    version: Optional[str]
    git: GitInfoResponse


class SystemMetadataResponse(ResponseModel):
    version: str
    repository_url: str
    git: GitInfoResponse
    # null when no cabinet is deployed
    cabinet: Optional[CabinetBuildResponse]


class PermissionCatalogEntryResponse(ResponseModel):
    permission: Permission
    resource: str
    kind: Literal["read", "write"]
    token_grantable: bool
    admin_default: bool


class PermissionCatalogResponse(ResponseModel):
    items: list[PermissionCatalogEntryResponse]
    total: int
