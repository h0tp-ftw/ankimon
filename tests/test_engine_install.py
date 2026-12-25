"""Regression for #1432. No Anki profile or network needed."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import pytest

from Ankimon import engine_install as engine

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("fault", [None, "missing", "corrupt", "wrong manifest"])
def test_release_contains_the_engine_from_the_tag(tmp_path, monkeypatch, fault):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import check_release_version as release

    path = tmp_path / "Ankimon.ankiaddon"
    data = b"engine"
    pin = json.dumps({"files": {"constants.py": hashlib.sha256(data).hexdigest()}})
    with zipfile.ZipFile(path, "w") as addon:
        addon.writestr("manifest.json", '{"version": "2.8.0"}')
        addon.writestr(engine.MANIFEST, "{}" if fault == "wrong manifest" else pin)
        if fault != "missing":
            addon.writestr(
                "poke_engine/constants.py", b"bad" if fault == "corrupt" else data
            )
    result = release.check_addon("2.8.0", path, pin)
    if fault:
        assert result and ("constants.py" in result[0] or "battle engine" in result[0])
    else:
        assert result == []


def test_shipped_engine_manifest_tracks_the_gitlink(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import engine_manifest

    if not (ROOT / ".git").exists() or not (engine_manifest.ENGINE / ".git").exists():
        pytest.skip("requires a Git checkout with an initialized engine submodule")
    expected = engine_manifest.manifest(engine_manifest.engine_archive())
    assert engine.REQUIRED <= expected["files"].keys()
    assert engine.engine_manifest() == expected, (
        "Run python3 scripts/engine_manifest.py"
    )


@pytest.mark.parametrize("fault", ["omitted", "path", "checksum", "revision"])
def test_invalid_manifest_is_rejected(fault):
    pin = engine.engine_manifest()
    if fault == "omitted":
        del pin["files"]["__init__.py"]
    elif fault == "path":
        pin["files"]["../other.py"] = "0" * 64
    elif fault == "checksum":
        pin["files"]["constants.py"] = "invalid"
    else:
        pin["commit"] = "main"
    with pytest.raises(ValueError):
        engine.engine_manifest(json.dumps(pin))


def test_only_the_running_version_needs_our_required_files(tmp_path, monkeypatch):
    pin = engine.engine_manifest()
    del pin["files"]["data/parse_smogon_stats.py"]
    data = json.dumps(pin)
    assert engine.engine_manifest(data) == pin
    shipped = tmp_path / engine.MANIFEST
    shipped.parent.mkdir()
    shipped.write_text(data)
    monkeypatch.setattr(engine, "__file__", str(tmp_path / "engine_install.py"))
    with pytest.raises(ValueError):
        engine.engine_manifest()


def test_required_covers_every_engine_module_loaded_at_startup():
    # A fresh interpreter: other tests may have loaded more of the engine.
    code = """
import json, sys, types
package = types.ModuleType("Ankimon")
package.__path__ = [sys.argv[1]]
sys.modules["Ankimon"] = package
import Ankimon.poke_engine_hooks
print(json.dumps([
    module.__file__
    for name, module in list(sys.modules.items())
    if name.startswith("Ankimon.poke_engine.") and getattr(module, "__file__", None)
]))
"""
    addon = ROOT / "src/Ankimon"
    output = subprocess.check_output(
        [sys.executable, "-c", code, str(addon)], text=True
    )
    files = [Path(name) for name in json.loads(output.splitlines()[-1])]
    loaded = {
        path.relative_to(addon / "poke_engine").as_posix()
        for path in files
        if path.stat().st_size
    }
    assert loaded and loaded <= engine.REQUIRED


@pytest.fixture
def backup(tmp_path, monkeypatch):
    # Supply only the pinned files plus two files we must never restore.
    folder = (
        tmp_path / "user_files/update_backups/ankimon_update_backup_123/poke_engine"
    )
    hashes = {}
    for name in sorted(engine.REQUIRED):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
        hashes[name] = hashlib.sha256(name.encode()).hexdigest()
    (folder / "unexpected.py").write_text("not in the manifest")
    (folder / "constants.pyc").write_bytes(b"never use cached code")
    monkeypatch.setattr(engine, "engine_manifest", lambda: {"files": hashes})
    return folder


@pytest.mark.parametrize("cached", [False, True])
def test_start_after_old_updater_stopped_during_download(tmp_path, backup, cached):
    if cached:
        cache = tmp_path / "poke_engine/data/__pycache__"
        cache.mkdir(parents=True)
        (cache / "helpers.cpython-313.pyc").write_bytes(b"old bytecode")
    before = {p: p.read_bytes() for p in backup.rglob("*") if p.is_file()}
    save = tmp_path / "user_files/ankimon.db"
    save.write_bytes(b"save")
    engine.ensure_engine(tmp_path)
    live = tmp_path / "poke_engine"
    assert {
        p.relative_to(live).as_posix() for p in live.rglob("*") if p.is_file()
    } == engine.REQUIRED
    assert all((live / name).read_bytes() == name.encode() for name in engine.REQUIRED)
    assert all(path.read_bytes() == data for path, data in before.items())
    assert save.read_bytes() == b"save"


@pytest.mark.parametrize("fault", ["changed", "missing", "linked", "write failed"])
def test_never_publish_an_unverified_or_partial_backup(
    tmp_path, backup, monkeypatch, fault
):
    file = backup / "objects.py"
    if fault == "changed":
        file.write_text("different engine")
    elif fault == "missing":
        file.unlink()
    elif fault == "linked":
        source = tmp_path / "elsewhere.py"
        file.rename(source)
        try:
            file.symlink_to(source)
        except OSError:
            pytest.skip("cannot create symlinks here")
    else:

        def fail(*args):
            raise OSError("disk full")

        monkeypatch.setattr(Path, "write_bytes", fail)
    with pytest.raises(engine.MissingEngineError, match="Install from file"):
        engine.ensure_engine(tmp_path)
    assert not (tmp_path / "poke_engine").exists()
    assert backup.is_dir()


def test_normal_start_does_not_inspect_backups_or_hash_the_engine(
    tmp_path, monkeypatch
):
    live = tmp_path / "poke_engine"
    for name in engine.REQUIRED:
        path = live / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"installed")
    monkeypatch.setattr(engine, "engine_manifest", lambda: pytest.fail("read manifest"))
    engine.ensure_engine(tmp_path)


def test_recovery_never_replaces_an_existing_file(tmp_path, backup):
    partial = tmp_path / "poke_engine/constants.py"
    partial.parent.mkdir()
    partial.write_bytes(b"existing code")
    with pytest.raises(engine.MissingEngineError):
        engine.ensure_engine(tmp_path)
    assert partial.read_bytes() == b"existing code"
    assert not (partial.parent / "objects.py").exists()


def test_stopping_late_in_the_extraction_offers_repair(tmp_path, backup):
    live = tmp_path / "poke_engine"
    for name in engine.REQUIRED:
        if not name.startswith("special_effects/"):
            path = live / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
    with pytest.raises(engine.MissingEngineError, match="Install from file"):
        engine.ensure_engine(tmp_path)


def test_failed_cleanup_after_recovery_does_not_ask_for_a_repair(
    tmp_path, backup, monkeypatch
):
    class Locked(tempfile.TemporaryDirectory):
        def __exit__(self, *args):
            super().__exit__(*args)
            raise PermissionError("in use")

    monkeypatch.setattr(engine.tempfile, "TemporaryDirectory", Locked)
    engine.ensure_engine(tmp_path)
    assert engine.matches_engine(
        tmp_path / "poke_engine", engine.engine_manifest()["files"]
    )


def test_recovery_restores_old_directory_if_publish_fails(
    tmp_path, backup, monkeypatch
):
    live = tmp_path / "poke_engine"
    cache = live / "__pycache__/old.pyc"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"cached")
    rename = Path.rename

    def fail_publish(path, dest):
        if path.name == "poke_engine" and dest == live:
            raise OSError("locked")
        return rename(path, dest)

    monkeypatch.setattr(Path, "rename", fail_publish)
    with pytest.raises(engine.MissingEngineError):
        engine.ensure_engine(tmp_path)
    assert cache.read_bytes() == b"cached"
    assert not (live / "constants.py").exists()
