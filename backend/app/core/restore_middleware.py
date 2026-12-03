import re
from pathlib import Path
from typing import Final

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.error_codes import ErrorCode
from app.core.restore_gate import try_activity

# probes: an unhealthy api keeps the worker that rolls a stuck cutover back from starting
_ALWAYS_OPEN: Final[frozenset[str]] = frozenset({"/health", "/readyz", "/metrics"})


class RestoreMaintenanceMiddleware:
    def __init__(self, app: ASGIApp, media_dir: Path, open_get_path: re.Pattern[str]) -> None:
        self._app = app
        self._media_dir = media_dir
        # the restore's own status, polled while everything else is held
        self._open_get_path = open_get_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["path"] in _ALWAYS_OPEN
            or (scope["method"] == "GET" and self._open_get_path.fullmatch(scope["path"]))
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
