import asyncio
import fcntl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import BinaryIO, Final, Optional

RESTORE_DIRECTORY: Final[str] = ".restore"
MEDIA_CUTOVER_JOURNAL: Final[str] = "media-cutover.json"
_DRAIN_TIMEOUT: Final[int] = 60


def restore_directory(media_dir: Path) -> Path:
    directory = media_dir / RESTORE_DIRECTORY
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def try_lock(path: Path, *, shared: bool = False) -> Optional[BinaryIO]:
    handle = path.open("ab")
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
    directory = restore_directory(media_dir)
    intent = try_lock(directory / "maintenance.lock", shared=True)
    if intent is None:
        return None
    with intent:
        if (directory / MEDIA_CUTOVER_JOURNAL).exists():
            return None
        return try_lock(directory / "activity.lock", shared=True)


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


@asynccontextmanager
async def restore_exclusively(media_dir: Path) -> AsyncIterator[None]:
    directory = restore_directory(media_dir)
    intent = try_lock(directory / "maintenance.lock")
    if intent is None:
        raise RuntimeError("Another restore is in progress")
    with intent:
        async with asyncio.timeout(_DRAIN_TIMEOUT):
            while (activity := try_lock(directory / "activity.lock")) is None:
                await asyncio.sleep(0.1)
        with activity:
            yield
