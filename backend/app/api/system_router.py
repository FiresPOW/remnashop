from datetime import datetime
from typing import Optional

from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends
from redis.asyncio import Redis

from app.api.cabinet_build import read_cabinet_build
from app.api.dependencies.admin import require_admin, require_admin_user
from app.api.system_schemas import (
    CabinetBuildResponse,
    GitInfoResponse,
    PermissionCatalogEntryResponse,
    PermissionCatalogResponse,
    SystemMetadataResponse,
)
from app.core.actor import Actor
from app.core.config import AppConfig
from app.core.constants import CABINET_REPOSITORY, REPOSITORY
from app.core.enums import Role
from app.core.security.permissions import (
    PERMISSION_METADATA,
    ROLE_PERMISSIONS,
    TOKEN_GRANTABLE_PERMISSIONS,
)
from app.modules.users import UserDto

router = APIRouter(tags=["system"])


def parse_commit_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


@router.get("/system/metadata", response_model=SystemMetadataResponse)
@inject
async def get_system_metadata(
    config: FromDishka[AppConfig],
    redis: FromDishka[Redis],
    _: Actor = Depends(require_admin),
) -> SystemMetadataResponse:
    # only a CI-built artifact can be compared against GitHub releases
    git = GitInfoResponse(
        commit_sha=config.build.commit,
        commit_date=parse_commit_date(config.build.time),
        branch=config.build.branch,
        is_official_build=config.build.is_set,
    )
    cabinet = None
    if config.cabinet.domain:
        build = await read_cabinet_build(redis)
        cabinet = CabinetBuildResponse(
            repository_url=CABINET_REPOSITORY,
            version=build.version if build else None,
            # the cabinet's nginx sends its build only from a CI image
            git=GitInfoResponse(
                commit_sha=build.commit if build else None,
                commit_date=parse_commit_date(build.time if build else None),
                branch=build.branch if build else None,
                is_official_build=build is not None,
            ),
        )
    return SystemMetadataResponse(
        version=config.build.version, repository_url=REPOSITORY, git=git, cabinet=cabinet
    )


@router.get("/permissions/catalog", response_model=PermissionCatalogResponse)
async def get_permissions_catalog(
    _: UserDto = Depends(require_admin_user),
) -> PermissionCatalogResponse:
    items = [
        PermissionCatalogEntryResponse(
            permission=permission,
            resource=meta.resource,
            kind=meta.kind,
            token_grantable=permission in TOKEN_GRANTABLE_PERMISSIONS,
            admin_default=permission in ROLE_PERMISSIONS[Role.ADMIN],
        )
        for permission, meta in PERMISSION_METADATA.items()
    ]
    return PermissionCatalogResponse(items=items, total=len(items))
