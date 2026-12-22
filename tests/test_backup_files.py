"""Rotation of the rolling startup backups in user_files/backups (#1124)."""

import importlib.util
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from Ankimon import save_import

_SOURCE = Path(__file__).parent.parent / "src/Ankimon/pyobj/backup_files.py"


@pytest.fixture
def backups(tmp_path, monkeypatch):
    """The real module, with its paths and logger pointed at a temporary save."""
    for name in ("aqt", "aqt.utils"):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    spec = importlib.util.spec_from_file_location(
        "Ankimon.pyobj._backup_files_under_test", _SOURCE
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    save = tmp_path / "ankimon.db"
    save.write_text("current")
    root = tmp_path / "backups"
    logged = []
    logger = SimpleNamespace(log=lambda level, message: logged.append((level, message)))
    monkeypatch.setattr(module, "services", SimpleNamespace(db=None, logger=logger))
    monkeypatch.setattr(module, "files_to_backup", [save])
    monkeypatch.setattr(
        module, "backup_folders", [str(root / f"backup_{i}") for i in (1, 2, 3)]
    )
    monkeypatch.setattr(save_import, "_FILE_LOCK_RETRY_DELAYS", (0, 0))
    # Retries are Windows-only; let the simulated refusals below use them anywhere.
    monkeypatch.setattr(
        save_import,
        "_is_file_lock_error",
        lambda error: isinstance(error, PermissionError),
    )

    def add(*numbers):
        for number in numbers:
            folder = root / f"backup_{number}"
            folder.mkdir(parents=True)
            (folder / "ankimon.db").write_text(f"old {number}")
            (folder / "backup_info.txt").write_text(
                "Backup created on: 2020-01-01 00:00:00"
            )

    def contents():
        return {
            folder.name: (folder / "ankimon.db").read_text()
            for folder in sorted(root.iterdir())
        }

    return SimpleNamespace(
        module=module, root=root, logged=logged, add=add, contents=contents
    )


ROTATED = {"backup_1": "current", "backup_2": "old 1", "backup_3": "old 2"}


def test_full_rotation_drops_only_the_oldest_backup(backups):
    backups.add(1, 2, 3)
    backups.module.run_backup()
    assert backups.contents() == ROTATED


@pytest.mark.parametrize("read_only", ["ankimon.db", "."], ids=["file", "folder"])
def test_read_only_oldest_backup_is_deleted(backups, read_only):
    # On Windows this is the reported "[WinError 5] Access is denied".
    backups.add(1, 2, 3)
    entry = backups.root / "backup_3" / read_only
    if os.name == "nt" or entry.is_file():
        entry.chmod(stat.S_IREAD)
    backups.module.run_backup()
    assert backups.contents() == ROTATED


def test_brief_lock_on_the_oldest_backup_is_retried(backups, monkeypatch):
    backups.add(1, 2, 3)
    rmtree = backups.module.shutil.rmtree
    refused = []

    def scanner_lets_go(path, **kwargs):
        if not refused:
            refused.append(path)
            raise PermissionError(13, "simulated scanner")
        return rmtree(path, **kwargs)

    monkeypatch.setattr(backups.module.shutil, "rmtree", scanner_lets_go)
    backups.module.run_backup()
    assert len(refused) == 1
    assert backups.contents() == ROTATED


def test_undeletable_backup_is_logged_and_keeps_the_others(backups, monkeypatch):
    backups.add(1, 2, 3)

    def refuse(path, **kwargs):
        raise PermissionError(13, "simulated lock")

    with monkeypatch.context() as patch:
        patch.setattr(backups.module.shutil, "rmtree", refuse)
        backups.module.run_backup()  # must not raise: startup would show a popup
    assert backups.contents() == {f"backup_{i}": f"old {i}" for i in (1, 2, 3)}
    assert [level for level, _ in backups.logged] == ["warning"]

    # The backup is still due, so the next startup makes it.
    backups.module.run_backup()
    assert backups.contents() == ROTATED


def test_interrupted_shift_resumes_without_losing_a_backup(backups, monkeypatch):
    backups.add(1, 2, 3)
    rename = os.rename

    def refuse_newest(source, destination):
        if Path(source).name == "backup_1":
            raise PermissionError(13, "simulated lock")
        return rename(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(backups.module.os, "rename", refuse_newest)
        backups.module.run_backup()
    assert backups.contents() == {"backup_1": "old 1", "backup_3": "old 2"}

    backups.module.run_backup()
    assert backups.contents() == ROTATED


@pytest.mark.skipif(os.name != "nt", reason="needs native Windows file locks")
def test_file_open_in_another_program_does_not_break_startup(backups):
    backups.add(1, 2, 3)
    with open(backups.root / "backup_3" / "ankimon.db"):
        backups.module.run_backup()
    assert [level for level, _ in backups.logged] == ["warning"]
    backups.module.run_backup()
    assert backups.contents() == ROTATED


def test_other_errors_are_still_reported(backups, monkeypatch):
    def broken(folder_path):
        raise RuntimeError("disk full")

    monkeypatch.setattr(backups.module, "create_backup_folder", broken)
    with pytest.raises(RuntimeError, match="disk full"):
        backups.module.run_backup()
