import asyncio
import shutil
import stat
import zipfile
from pathlib import Path
from typing import Final, Optional
from uuid import UUID

from pydantic import BaseModel

from app.core.restore_gate import MEDIA_CUTOVER_JOURNAL, RESTORE_DIRECTORY, restore_exclusively
from app.modules.backups.dto import MediaCutoverPhase
from app.modules.backups.restore_errors import BackupRestoreError

_MAX_ENTRIES: Final[int] = 100_000
_RESERVED: Final[frozenset[str]] = frozenset({"backups", RESTORE_DIRECTORY})
_CHUNK_SIZE: Final[int] = 1024 * 1024
_PREVIOUS_PREFIX: Final[str] = "previous-"


class _MediaCutover(BaseModel):
    restore_id: UUID
    phase: MediaCutoverPhase


def extract_assets(archive: Path, destination: Path) -> None:
    destination.mkdir()
    try:
        with zipfile.ZipFile(archive) as source:
            entries = source.infolist()
            if len(entries) > _MAX_ENTRIES:
                raise BackupRestoreError("The ZIP archive contains too many entries")
            if sum(entry.file_size for entry in entries) > shutil.disk_usage(destination).free:
                raise BackupRestoreError("There is not enough local disk space to extract the ZIP")
            root: Optional[str] = None
            for entry in entries:
                parts = entry.filename.rstrip("/").split("/")
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (
                    len(parts) < 2
                    or any(
                        part in {"", ".", ".."} or "\\" in part or "\x00" in part for part in parts
                    )
                    or parts[1] in _RESERVED
                    or mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                    or (root is not None and parts[0] != root)
                ):
                    raise BackupRestoreError(
                        "The ZIP archive contains an unsafe or unexpected path"
                    )
                root = parts[0]
                target = destination.joinpath(*parts[1:])
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.open(entry) as data, target.open("xb") as file:
                        shutil.copyfileobj(data, file, length=_CHUNK_SIZE)
    except BackupRestoreError:
        raise
    except (OSError, RuntimeError, zipfile.BadZipFile):
        raise BackupRestoreError("The ZIP archive is corrupt or could not be extracted") from None


def asset_stage(directory: Path, restore_id: UUID) -> Path:
    return directory / restore_id.hex / "assets"


def _previous(directory: Path, restore_id: UUID) -> Path:
    return directory / f"{_PREVIOUS_PREFIX}{restore_id}"


def drop_older_previous(directory: Path, keep: UUID) -> None:
    # one copy is enough to roll back by hand; each holds every media file
    for path in directory.glob(f"{_PREVIOUS_PREFIX}*"):
        if path != _previous(directory, keep):
            shutil.rmtree(path, ignore_errors=True)


def _write_cutover(path: Path, state: _MediaCutover) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(state.model_dump_json())
    temporary.replace(path)


def _rollback_cutover(media_dir: Path, journal: Path, state: _MediaCutover) -> None:
    previous = _previous(journal.parent, state.restore_id)
    if state.phase is MediaCutoverPhase.INSTALL:
        staged = asset_stage(journal.parent, state.restore_id)
        # the live directory holds only incoming paths at this phase
        for path in media_dir.iterdir():
            if path.name not in _RESERVED:
                target = staged / path.name
                if not target.exists() and not target.is_symlink():
                    path.rename(target)
        _write_cutover(journal, state.model_copy(update={"phase": MediaCutoverPhase.RESTORE_OLD}))
    if previous.exists():
        for path in previous.iterdir():
            path.rename(media_dir / path.name)
        previous.rmdir()
    journal.unlink()


def _recover_cutover(media_dir: Path, directory: Path) -> None:
    journal = directory / MEDIA_CUTOVER_JOURNAL
    if journal.exists():
        state = _MediaCutover.model_validate_json(journal.read_text())
        _rollback_cutover(media_dir, journal, state)


async def recover_cutover(media_dir: Path, directory: Path) -> None:
    if (directory / MEDIA_CUTOVER_JOURNAL).exists():
        async with restore_exclusively(media_dir):
            _recover_cutover(media_dir, directory)


async def recover_assets(media_dir: Path, directory: Path, restore_id: UUID) -> bool:
    await recover_cutover(media_dir, directory)
    # a worker may stop between installing the files and reporting success
    return _previous(directory, restore_id).exists()


async def unpack_assets(archive: Path, destination: Path) -> None:
    extraction = asyncio.create_task(asyncio.to_thread(extract_assets, archive, destination))
    try:
        await asyncio.shield(extraction)
    except asyncio.CancelledError:
        await extraction
        raise


async def replace_assets(media_dir: Path, directory: Path, restore_id: UUID) -> None:
    async with restore_exclusively(media_dir):
        cutover = asyncio.create_task(
            asyncio.to_thread(_replace_assets, media_dir, directory, restore_id)
        )
        try:
            await asyncio.shield(cutover)
        except asyncio.CancelledError:
            await cutover
            raise


def _replace_assets(media_dir: Path, directory: Path, restore_id: UUID) -> None:
    staged = asset_stage(directory, restore_id)
    previous = _previous(directory, restore_id)
    journal = directory / MEDIA_CUTOVER_JOURNAL
    state = _MediaCutover(restore_id=restore_id, phase=MediaCutoverPhase.MOVE_OLD)
    try:
        _write_cutover(journal, state)
        previous.mkdir()
        for path in media_dir.iterdir():
            if path.name not in _RESERVED:
                path.rename(previous / path.name)
        state = _MediaCutover(restore_id=restore_id, phase=MediaCutoverPhase.INSTALL)
        _write_cutover(journal, state)
        for path in staged.iterdir():
            path.rename(media_dir / path.name)
        journal.unlink()
    except OSError:
        _recover_cutover(media_dir, directory)
        raise BackupRestoreError("Could not replace the media files") from None
