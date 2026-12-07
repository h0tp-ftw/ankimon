"""Repair concurrency and process interruption through the real add-on startup.

Run with the Tier-2 Python/Qt environment in a fresh process. Only the Anki
host, scheduling, user confirmation and interruption timing are substituted.
All profiles are temporary. No network or existing save is used.
"""

from concurrent.futures import ThreadPoolExecutor
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from types import ModuleType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def boot(folder):
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["ANKIMON_SPRITE_CACHE"] = str(folder / "no-external-cache")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from harness.real_driver import RealDriver

    original_handler = logging.FileHandler

    def log_handler(filename, *args, **kwargs):
        return original_handler(folder / Path(filename).name, *args, **kwargs)

    with patch.object(logging, "FileHandler", log_handler):
        return RealDriver(user_path=folder, first_run=True, first_encounter=False)


def seed(driver):
    from harness.fixtures import seed_db
    from Ankimon.functions.update_main_pokemon import update_main_pokemon

    seed_db(
        {
            "main": {"species": "Pikachu", "level": 30, "individual_id": "keeper"},
            "box": [{"species": "Eevee", "level": 20, "individual_id": "second"}],
        },
        driver.services.db,
    )
    driver.services.settings.set("trainer.cash", 4321)
    update_main_pokemon(driver.services.main_pokemon)
    for window in driver.env.app.topLevelWidgets():
        if window.windowTitle() == "Choose a Starter":
            window.close()


def check_boot(folder):
    driver = boot(folder)
    db = driver.services.db
    assert driver.services.startup_finished
    assert db.get_pokemon_count() == 2 and db.get_pokemon("second")
    assert db.get_config_value("trainer.cash") == 4321
    assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert driver.services.main_pokemon.individual_id == "keeper"
    assert not any(
        widget.isVisible() and widget.windowTitle() == "Choose a Starter"
        for widget in driver.env.app.topLevelWidgets()
    )
    driver.services.db.close()


def repair_race(folder):
    driver = boot(folder)
    seed(driver)
    db = driver.services.db
    from Ankimon.pyobj import db_diagnostics
    from Ankimon.functions.mobile_sync import _attribute_xp_and_evs_to_companion
    import aqt.operations

    damaged = db.get_pokemon("keeper")
    damaged.pop("base_stats")
    db.save_pokemon(damaged)
    writer_started = threading.Event()
    original_connect = sqlite3.connect
    writer = None

    class Snapshot(sqlite3.Connection):
        def iterdump(self):
            nonlocal writer
            yield from super().iterdump()
            writer = pool.submit(mobile_writer)
            assert writer_started.wait(5)

    def connect(path, *args, **kwargs):
        if Path(path) == db.db_path:
            kwargs["factory"] = Snapshot
        return original_connect(path, *args, **kwargs)

    def run_in_background(operation):
        result = pool.submit(operation._op, None).result(timeout=10)
        operation._success(result)  # GUI thread, as in Anki.

    def mobile_writer():
        writer_started.set()
        db.set_config_value("trainer.cash", 9876)
        _attribute_xp_and_evs_to_companion(
            "keeper",
            7,
            {"atk": 2},
            driver.services.settings,
            battles_fought=1,
            db=db,
            logger=driver.services.logger,
        )

    driver.aqt.mw.reviewer.card = None
    driver.aqt.mw.unloadProfile = lambda *args: None
    with (
        ThreadPoolExecutor(max_workers=2) as pool,
        patch.object(aqt.operations.QueryOp, "run_in_background", run_in_background),
        patch.object(sqlite3, "connect", connect),
        patch.object(db_diagnostics, "askUser", return_value=True),
        patch.object(db_diagnostics, "showInfo") as notices,
    ):
        db_diagnostics.trigger_database_diagnostics()
        writer.result(timeout=10)
    assert "Repair Successful" in notices.call_args.args[0]
    db.close()
    pokemon = db.get_pokemon("keeper")
    assert db.get_config_value("trainer.cash") == 9876 and pokemon["xp"] == 7
    assert pokemon["ev"]["atk"] == 2 and pokemon["pokemon_defeated"] == 1
    assert pokemon["friendship"] > 0 and pokemon["base_stats"]
    db.close()


def interrupt_repair(folder, when):
    driver = boot(folder)
    target = driver.services.db.db_path
    original_replace = Path.replace

    def replace(source, destination):
        if Path(destination) == target and when == "before":
            os._exit(77)
        result = original_replace(source, destination)
        if Path(destination) == target and when == "after":
            os._exit(77)
        return result

    with patch.object(Path, "replace", replace):
        driver.services.db.repair_database()
    raise AssertionError("Repair publication boundary was not reached")


def legacy_interruption(folder):
    target = folder / "ankimon.db"
    backup = Path(str(target) + ".corrupt_backup")
    assert not target.exists() and backup.exists()
    before = backup.read_bytes()
    from PyQt6.QtWidgets import QApplication

    # Only the Anki host is faked here. Deliver the recovery notice with Qt.
    addons = ModuleType("aqt.addons")

    class AbortAddonImport(Exception):
        pass

    addons.AbortAddonImport = AbortAddonImport
    with patch.dict(sys.modules, {"aqt.addons": addons}):
        try:
            boot(folder)
        except AbortAddonImport:
            import aqt.utils

            with patch.object(aqt.utils, "showWarning") as warning:
                QApplication.processEvents()
                warning.assert_called_once()
                assert str(backup) in warning.call_args.args[0]
        else:
            raise AssertionError("Loaded Ankimon over a missing save")
    assert not target.exists() and backup.read_bytes() == before


def child(mode, folder):
    if mode == "seed":
        driver = boot(folder)
        seed(driver)
        driver.services.db.close()
    elif mode in ("before", "after"):
        interrupt_repair(folder, mode)
    else:
        {"race": repair_race, "boot": check_boot, "legacy": legacy_interruption}[mode](
            folder
        )


def call(mode, folder, expected=0):
    result = subprocess.run(
        [sys.executable, __file__, mode, str(folder)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == expected, (mode, result.stdout, result.stderr)


def run():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        call("race", root / "race")
        seeded = root / "seed"
        call("seed", seeded)
        for boundary in ("before", "after"):
            profile = root / boundary
            shutil.copytree(seeded, profile)
            call(boundary, profile, expected=77)
            call("boot", profile)
        target = seeded / "ankimon.db"
        target.rename(seeded / "ankimon.db.corrupt_backup")
        call("legacy", seeded)
    print("PASS: native repair writer ordering and full-startup recovery")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        child(sys.argv[1], Path(sys.argv[2]))
    else:
        run()
