import zipfile
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.restore_gate import MEDIA_CUTOVER_JOURNAL, restore_directory, try_activity
from app.modules.backups.restore_assets import (
    asset_stage,
    extract_assets,
    recover_assets,
    replace_assets,
)
from app.modules.backups.restore_errors import BackupRestoreError


@pytest.mark.parametrize(
    "name",
    ["media/../escape", "/media/file", "media/.restore/job.json", "media/backups/keep.zip"],
)
def test_extraction_rejects_unsafe_paths(tmp_path: Path, name: str) -> None:
    archive = tmp_path / "assets.zip"
    with zipfile.ZipFile(archive, "w") as source:
        source.writestr(name, "bad")

    with pytest.raises(BackupRestoreError, match="unsafe or unexpected"):
        extract_assets(archive, tmp_path / "staging")
    assert not (tmp_path / "escape").exists()


async def test_cutover_replaces_media_and_keeps_backups(tmp_path: Path) -> None:
    directory = restore_directory(tmp_path)
    restore_id = uuid4()
    stage = asset_stage(directory, restore_id)
    stage.parent.mkdir()
    (tmp_path / "backups").mkdir()
    (tmp_path / "obsolete").write_text("old")
    archive = stage.parent / "assets.zip"
    with zipfile.ZipFile(archive, "w") as source:
        source.writestr("media/banners/new.png", "new")
    extract_assets(archive, stage)

    await replace_assets(tmp_path, directory, restore_id)

    assert (tmp_path / "banners" / "new.png").read_text() == "new"
    assert (tmp_path / "backups").is_dir()
    assert not (tmp_path / "obsolete").exists()
    assert (directory / f"previous-{restore_id}" / "obsolete").read_text() == "old"
    assert await recover_assets(tmp_path, directory, restore_id)


async def test_worker_can_recover_an_interrupted_cutover(tmp_path: Path) -> None:
    directory = restore_directory(tmp_path)
    restore_id = uuid4()
    stage = asset_stage(directory, restore_id)
    stage.mkdir(parents=True)
    (stage / "uninstalled").touch()
    (tmp_path / "installed").write_text("incoming")
    previous = directory / f"previous-{restore_id}"
    previous.mkdir()
    (previous / "installed").write_text("original")
    (previous / "old-only").touch()
    journal = directory / MEDIA_CUTOVER_JOURNAL
    journal.write_text(f'{{"restore_id":"{restore_id}","phase":"INSTALL"}}')

    assert try_activity(tmp_path) is None
    assert not await recover_assets(tmp_path, directory, restore_id)
    assert (tmp_path / "installed").read_text() == "original"
    assert (tmp_path / "old-only").exists()
    assert (stage / "installed").read_text() == "incoming"
    assert not journal.exists()
    activity = try_activity(tmp_path)
    assert activity is not None
    activity.close()
