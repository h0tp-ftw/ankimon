"""Anki can replace Ankimon while it runs, also on Windows.

Windows can't move or delete a file that is open. The first test therefore proves most
there, with Anki's real installer; elsewhere it looks at the open files itself.
"""

import ast
import importlib.metadata
import json
import logging
import os
import sys
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from Ankimon import ankiweb_updates, utils
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.InfoLogger import ShowInfoLogger
from Ankimon.services import services

PACKAGE = "1908235722"


class MainThread:
    """Anki's task manager. What it gets waits until the main thread has time."""

    def __init__(self):
        self.waiting = []
        self.ran = []

    def run_on_main(self, call):
        self.waiting.append(call)

    def work(self):
        while self.waiting:
            self.waiting.pop(0)()
            self.ran.append(threading.current_thread() is threading.main_thread())


@pytest.fixture
def addon(tmp_path, monkeypatch):
    """Ankimon's folder, with the save, the log and a sound open as in a session."""
    folder = tmp_path / "addons21" / PACKAGE
    (folder / "user_files").mkdir(parents=True)
    (folder / "pyobj").mkdir()
    (folder / "sounds").mkdir()
    (folder / "__init__.py").write_text("old")
    (folder / "sounds" / "HurtNormal.mp3").write_text("sound")

    db = AnkimonDB(db_path=folder / "user_files" / "ankimon.db")
    db.set_config_value("trainer.cash", 987654)
    monkeypatch.setattr(services, "db", db)

    names = ("ShowInfoLogger", "GameLogger")
    before = {name: logging.getLogger(name).handlers[:] for name in names}
    for name in names:
        logging.getLogger(name).handlers = []
    logger = ShowInfoLogger(log_filename=str(folder / "pyobj" / "app.log"))
    logger.log("info", "before")

    sound = SimpleNamespace(file=open(folder / "sounds" / "HurtNormal.mp3"), on=True)

    def suspend():
        assert threading.current_thread() is threading.main_thread()
        sound.on = False
        sound.file.close()

    monkeypatch.setattr(utils, "suspend_audio", suspend)
    monkeypatch.setattr(utils, "resume_audio", lambda: setattr(sound, "on", True))

    yield SimpleNamespace(folder=folder, db=db, logger=logger, sound=sound)

    sound.file.close()
    db.close(wait_seconds=1)
    for name in names:
        for handler in logging.getLogger(name).handlers:
            handler.close()
        logging.getLogger(name).handlers = before[name]


def _mw(manager):
    manager.mw = SimpleNamespace(addonManager=manager, taskman=MainThread())
    return manager.mw


def _in_background(mw, call):
    """Run ``call`` as Anki does for a download, while the main thread goes on."""
    result = []

    def run():
        try:
            result.append(call())
        except Exception as error:
            result.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    while thread.is_alive():
        mw.taskman.work()
        thread.join(0.01)
    mw.taskman.work()
    return result[0]


def _open_files(folder):
    """The files of ``folder`` that this process has open (not on Windows)."""
    names = []
    for number in os.listdir("/dev/fd"):
        try:
            if sys.platform == "darwin":
                import fcntl

                name = fcntl.fcntl(int(number), 50, bytes(1024))  # F_GETPATH
                names.append(name.split(b"\0")[0].decode())
            else:
                names.append(os.readlink(f"/proc/self/fd/{number}"))
        except OSError:
            pass  # The one that listed the folder is closed again.
    return [name for name in names if name.startswith(os.path.realpath(folder))]


@pytest.mark.parametrize("in_background", [True, False])
@pytest.mark.parametrize("fixed", [True, False])
def test_anki_replaces_ankimon(addon, tmp_path, monkeypatch, in_background, fixed):
    addons = pytest.importorskip("aqt.addons")
    if not isinstance(getattr(addons, "AddonManager", None), type):
        pytest.skip("Anki is not installed")

    class Manager(addons.AddonManager):
        def __init__(self):
            pass  # The real one connects Anki's menu.

        def addonsFolder(self, module=None):
            return str(addon.folder.parent / (module or ""))

        def backupUserFiles(self, module):
            if os.name != "nt" and _open_files(addon.folder):
                raise PermissionError(_open_files(addon.folder))
            super().backupUserFiles(module)

    if os.name != "nt":
        import shutil

        # Keep the test out of the trash. Windows' own deletes a folder in its own way.
        monkeypatch.setattr(addons, "send_to_trash", shutil.rmtree)

    new = tmp_path / "Ankimon.ankiaddon"
    with zipfile.ZipFile(new, "w") as package:
        package.writestr("manifest.json", json.dumps({"package": PACKAGE, "name": "A"}))
        package.writestr("__init__.py", "new")
        package.writestr("pyobj/__init__.py", "")

    manager = Manager()
    mw = _mw(manager)
    if fixed:
        ankiweb_updates.close_files_while_anki_installs(mw, PACKAGE)

    def install():
        try:
            return manager.install(str(new))
        except PermissionError as error:
            return error

    result = _in_background(mw, install) if in_background else install()
    mw.taskman.work()

    code = (addon.folder / "__init__.py").read_text()
    if not fixed:
        # What a player on Windows had: an error, and still the old version.
        assert isinstance(result, PermissionError)
        assert code == "old"
        return
    assert isinstance(result, addons.InstallOk), result
    assert code == "new"
    # Until the restart, the old code goes on with the same save and a new log.
    assert addon.db.get_config_value("trainer.cash") == 987654
    addon.logger.log("info", "after")
    assert "after" in (addon.folder / "pyobj" / "app.log").read_text()
    assert addon.sound.on


class Manager:
    """Only the step that the fix wraps. ``seen`` is what was open during it."""

    def __init__(self, addon=None, fails=False):
        self.addon, self.fails, self.seen = addon, fails, None

    def _install(self, module, zfile):
        if self.addon is not None:
            handlers = logging.getLogger("ShowInfoLogger").handlers
            self.seen = {
                "save": self.addon.db._connection is not None,
                "log": handlers[0].stream is not None,
                "sound": not self.addon.sound.file.closed,
            }
        if self.fails:
            raise OSError("disk full")
        return module, zfile


ALL_CLOSED = {"save": False, "log": False, "sound": False}


def test_nothing_opens_a_file_again_before_anki_is_done(addon):
    manager = Manager()
    read = []

    def install(module, zfile):
        reader = threading.Thread(
            target=lambda: read.append(addon.db.get_config_value("trainer.cash"))
        )
        reader.start()
        addon.logger.log("info", "during")
        addon.logger.game_log("during")
        reader.join(0.2)
        assert not read
        assert all(
            handler.stream is None
            for name in ("ShowInfoLogger", "GameLogger")
            for handler in logging.getLogger(name).handlers
        )
        return reader

    manager._install = install
    ankiweb_updates.close_files_while_anki_installs(_mw(manager), PACKAGE)
    manager._install(PACKAGE, None).join(5)
    assert read == [987654]
    addon.logger.log("info", "after")
    log = (addon.folder / "pyobj" / "app.log").read_text()
    assert "during" not in log and "after" in log


def test_a_failed_installation_leaves_ankimon_working(addon):
    manager = Manager(addon, fails=True)
    mw = _mw(manager)
    ankiweb_updates.close_files_while_anki_installs(mw, PACKAGE)
    with pytest.raises(OSError, match="disk full"):
        manager._install(PACKAGE, None)
    mw.taskman.work()
    assert manager.seen == ALL_CLOSED
    assert addon.db.get_config_value("trainer.cash") == 987654
    addon.logger.log("info", "after")
    assert "after" in (addon.folder / "pyobj" / "app.log").read_text()
    assert addon.sound.on


def test_the_save_stays_open_if_a_sound_does(addon, monkeypatch):
    """Anki then stops at the save, before it has deleted half of the add-on."""
    manager = Manager(addon)
    mw = _mw(manager)
    ankiweb_updates.close_files_while_anki_installs(mw, PACKAGE)
    monkeypatch.setattr(ankiweb_updates, "WAIT_SECONDS", 0.05)
    done = []
    thread = threading.Thread(target=lambda: done.append(manager._install(PACKAGE, 1)))
    thread.start()
    thread.join(5)
    assert done == [(PACKAGE, 1)]
    assert manager.seen["save"] and manager.seen["sound"]
    # The main thread gets to it late. Sounds must not stay off.
    mw.taskman.work()
    assert addon.sound.on


def test_an_error_while_closing_does_not_stop_anki(addon, monkeypatch):
    def broken():
        raise RuntimeError("no sound device")

    monkeypatch.setattr(utils, "suspend_audio", broken)
    manager = Manager(addon)
    ankiweb_updates.close_files_while_anki_installs(_mw(manager), PACKAGE)
    assert manager._install(PACKAGE, "zip") == (PACKAGE, "zip")
    assert manager.seen["save"]


def test_before_the_save_is_open(addon, monkeypatch):
    """Ankimon has no save yet while it waits for AnkiSync."""
    manager = Manager(addon)
    monkeypatch.setattr(services, "db", None)
    ankiweb_updates.close_files_while_anki_installs(_mw(manager), PACKAGE)
    assert manager._install(PACKAGE, "zip") == (PACKAGE, "zip")


def test_after_a_start_that_failed_early(addon, monkeypatch):
    """Importing a missing module would start Ankimon again, on Anki's own thread."""
    names = ("Ankimon.utils", "Ankimon.pyobj.InfoLogger")
    for name in names:
        monkeypatch.delitem(sys.modules, name)
    manager = Manager(addon)
    ankiweb_updates.close_files_while_anki_installs(_mw(manager), PACKAGE)
    assert manager._install(PACKAGE, "zip") == (PACKAGE, "zip")
    assert not manager.seen["save"]
    assert not set(names) & set(sys.modules)


def test_other_add_ons_are_left_alone(addon):
    manager = Manager(addon)
    ankiweb_updates.close_files_while_anki_installs(_mw(manager), PACKAGE)
    assert manager._install("1322529746", "zip") == ("1322529746", "zip")
    assert manager.seen == {"save": True, "log": True, "sound": True}


def test_a_reload_replaces_the_function(addon):
    manager = Manager(addon)
    mw = _mw(manager)
    ankiweb_updates.close_files_while_anki_installs(mw, PACKAGE)
    original = manager._ankimon_orig_install
    ankiweb_updates.close_files_while_anki_installs(mw, PACKAGE)
    assert manager._ankimon_orig_install == original
    assert manager._install(PACKAGE, "zip") == (PACKAGE, "zip")
    assert manager.seen == ALL_CLOSED


def test_an_anki_without_this_step_is_left_alone():
    manager = SimpleNamespace()
    ankiweb_updates.close_files_while_anki_installs(_mw(manager), PACKAGE)
    assert set(vars(manager)) == {"mw"}


def test_anki_still_installs_in_this_step():
    """If a new Anki does it in another way, Windows players can't update again."""
    try:
        anki = importlib.metadata.distribution("aqt")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("Anki is not installed")
    source = Path(anki.locate_file("aqt/addons.py")).read_text(encoding="utf-8")
    functions = {
        node.name: ast.unparse(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef)
    }
    assert "self._install(package, zfile)" in functions["install"]
    assert "self.backupUserFiles(module)" in functions["_install"]
