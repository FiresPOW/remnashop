import re
from pathlib import Path
from typing import Final

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.constants import API_V1
from app.core.error_codes import ErrorCode
from app.core.restore_gate import try_activity

_STATUS_PATH: Final[re.Pattern[str]] = re.compile(rf"{API_V1}/backups/restores/[0-9a-f-]{{36}}")


class RestoreMaintenanceMiddleware:
    def __init__(self, app: ASGIApp, media_dir: Path) -> None:
        self._app = app
        self._media_dir = media_dir

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["path"] == "/health"
            or (scope["method"] == "GET" and _STATUS_PATH.fullmatch(scope["path"]))
        ):
            await self._app(scope, receive, send)
            return
        handle = try_activity(self._media_dir)
        if handle is None:
            response = JSONResponse(
                {
                    "detail": "Backup restore in progress",
                    "code": ErrorCode.BACKUP_RESTORE_IN_PROGRESS,
                },
                status_code=503,
                headers={"Retry-After": "5"},
            )
            await response(scope, receive, send)
            return
        with handle:
            await self._app(scope, receive, send)
