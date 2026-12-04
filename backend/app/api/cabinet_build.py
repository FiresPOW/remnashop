import re
import time
from typing import Final, Optional

from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import Request
from loguru import logger
from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis

from app.core.constants import (
    CABINET_BRANCH_HEADER,
    CABINET_BUILD_TIME_HEADER,
    CABINET_COMMIT_HEADER,
    CABINET_VERSION_HEADER,
    REDIS_KEY_PREFIX,
    TTL_1H,
    TTL_7D,
)
from app.core.utils.http import is_cabinet_proxied

_CABINET_BUILD_KEY: Final[str] = f"{REDIS_KEY_PREFIX}cabinet:build"
# the values end up in GitHub URLs the dashboard opens
_VERSION_RE: Final[re.Pattern[str]] = re.compile(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$")
_COMMIT_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{7,40}$")
_BRANCH_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
_TIME_RE: Final[re.Pattern[str]] = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
# the build last written by this process and when: every cabinet request carries it
_recorded: Final[dict[str, float]] = {}


class CabinetBuild(BaseModel):
    version: str
    commit: Optional[str]
    branch: Optional[str]
    time: Optional[str]


def _matching(value: Optional[str], pattern: re.Pattern[str]) -> Optional[str]:
    return value if value is not None and pattern.match(value) else None


def parse_cabinet_build(request: Request) -> Optional[CabinetBuild]:
    version = _matching(request.headers.get(CABINET_VERSION_HEADER), _VERSION_RE)
    # without the secret anyone could put any version on the dashboard
    if version is None or not is_cabinet_proxied(request):
        return None
    return CabinetBuild(
        version=version.removeprefix("v"),
        commit=_matching(request.headers.get(CABINET_COMMIT_HEADER), _COMMIT_RE),
        branch=_matching(request.headers.get(CABINET_BRANCH_HEADER), _BRANCH_RE),
        time=_matching(request.headers.get(CABINET_BUILD_TIME_HEADER), _TIME_RE),
    )


@inject
async def record_cabinet_build(request: Request, redis: FromDishka[Redis]) -> None:
    build = parse_cabinet_build(request)
    if build is None:
        return

    payload = build.model_dump_json()
    now = time.monotonic()
    if payload in _recorded and now - _recorded[payload] < TTL_1H:
        return

    try:
        await redis.set(_CABINET_BUILD_KEY, payload, ex=TTL_7D)
    except Exception:  # only the dashboard's build info depends on it
        logger.warning("Failed to record the cabinet build")
        return
    _recorded.clear()
    _recorded[payload] = now


async def read_cabinet_build(redis: Redis) -> Optional[CabinetBuild]:
    payload = await redis.get(_CABINET_BUILD_KEY)
    if payload is None:
        return None
    try:
        return CabinetBuild.model_validate_json(payload)
    except ValidationError:
        return None
