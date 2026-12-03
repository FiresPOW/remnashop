import asyncio
import fcntl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import BinaryIO, Final, Optional

RESTORE_DIRECTORY: Final[str] = ".restore"
MEDIA_CUTOVER_JOURNAL: Final[str] = "media-cutover.json"
# a task holds its lease to the end: a drain that misses gives the shop back before the next try
_DRAIN_TIMEOUT: Final[int] = 15
_DRAIN_PAUSE: Final[int] = 30
_CUTOVER_TIMEOUT: Final[int] = 60 * 60
_POLL_INTERVAL: Final[float] = 0.01


def restore_directory(media_dir: Path) -> Path:
    directory = media_dir / RESTORE_DIRECTORY
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def _open(path: Path) -> BinaryIO:
    try:
        return path.open("ab")
    except FileNotFoundError:
        # created on first use, so the hot path doesn't mkdir on every call
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        return path.open("ab")


def try_lock(path: Path, *, shared: bool = False) -> Optional[BinaryIO]:
    handle = _open(path)
    try:
        fcntl.flock(handle.fileno(), (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    except BaseException:
        handle.close()
        raise
    return handle


def try_activity(media_dir: Path) -> Optional[BinaryIO]:
    directory = media_dir / RESTORE_DIRECTORY
    intent = try_lock(directory / "maintenance.lock", shared=True)
    if intent is None:
        return None
    with intent:
        if (directory / MEDIA_CUTOVER_JOURNAL).exists():
            return None
        return try_lock(directory / "activity.lock", shared=True)


def cutover_running(media_dir: Path) -> bool:
    intent = try_lock(media_dir / RESTORE_DIRECTORY / "maintenance.lock", shared=True)
    if intent is None:
        return True
    intent.close()
    return False


def try_activity_lease(media_dir: Path) -> Optional[BinaryIO]:
    # no maintenance check: a producer mid-activity finishes while the barrier drains
    return try_lock(media_dir / RESTORE_DIRECTORY / "activity.lock", shared=True)


def restore_generation(media_dir: Path) -> str:
    try:
        return (media_dir / RESTORE_DIRECTORY / "generation").read_text()
    except FileNotFoundError:
        return ""


def set_restore_generation(media_dir: Path, generation: str) -> None:
    directory = restore_directory(media_dir)
    temporary = directory / "generation.tmp"
    temporary.write_text(generation)
    temporary.replace(directory / "generation")


async def _wait_lock(path: Path) -> BinaryIO:
    while (handle := try_lock(path)) is None:
        await asyncio.sleep(_POLL_INTERVAL)
    return handle


async def _drain(directory: Path) -> tuple[BinaryIO, BinaryIO]:
    while True:
        # every request holds it shared for an instant
        intent = await _wait_lock(directory / "maintenance.lock")
        try:
            async with asyncio.timeout(_DRAIN_TIMEOUT):
                return intent, await _wait_lock(directory / "activity.lock")
        except TimeoutError:
            intent.close()
        except BaseException:
            intent.close()
            raise
        await asyncio.sleep(_DRAIN_PAUSE)


@asynccontextmanager
async def restore_exclusively(media_dir: Path) -> AsyncIterator[None]:
    async with asyncio.timeout(_CUTOVER_TIMEOUT):
        intent, activity = await _drain(restore_directory(media_dir))
    with intent, activity:
        yield
