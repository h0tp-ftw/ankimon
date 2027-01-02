"""Regression tests for save recovery safety and deferred startup hooks."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import types

import pytest

from conftest import isolated_modules


@contextmanager
def _headless_ankimon():
    with isolated_modules("Ankimon"), pytest.MonkeyPatch.context() as env:
        env.delattr(sys, "_ankimon_save_import_process", raising=False)
        env.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        from harness.bootstrap import bootstrap

        bootstrap()
        yield env


def _simulate_new_process(monkeypatch) -> None:
    monkeypatch.delattr(sys, "_ankimon_save_import_process", raising=False)


def _make_valid_db(path: Path, marker: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS captured_pokemon (individual_id TEXT PRIMARY KEY, is_main INTEGER DEFAULT 0, data TEXT NOT NULL)")
        conn.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES ('marker', ?)",
            (marker,),
        )
        conn.commit()


def _read_marker(path: Path) -> str:
    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("SELECT value FROM metadata WHERE key='marker'").fetchone()
        return row[0]


def test_restore_refuses_to_move_journals_held_by_another_process(tmp_path):
    with _headless_ankimon():
        from Ankimon.functions.save_recovery import restore_backup_atomic

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(backup, "backup")
        _make_valid_db(target, "live")

        with closing(sqlite3.connect(target)) as setup:
            setup.execute("PRAGMA journal_mode=WAL")
            setup.execute("INSERT OR REPLACE INTO metadata (key, value) VALUES ('marker', 'wal-live')")
            setup.commit()

        # External process holds an open WAL connection (which holds -shm lock).
        proc = subprocess.Popen(
            [
                sys.executable,
                "-c",
                (
                    "import sqlite3, sys, time; "
                    "c = sqlite3.connect(sys.argv[1]); "
                    "c.execute(\"SELECT value FROM metadata WHERE key='marker'\").fetchone(); "
                    "sys.stdout.write('ready\\n'); sys.stdout.flush(); "
                    "time.sleep(5)"
                ),
                str(target),
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            assert proc.stdout.readline().strip() == "ready"
            with pytest.raises(RuntimeError, match="Another process"):
                restore_backup_atomic(backup, target, timestamp="20261229-010203")
            assert target.exists()
            assert Path(str(target) + "-wal").exists()
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def test_interrupted_restore_resolves_wal_before_opening_save(tmp_path):
    with _headless_ankimon():
        from Ankimon.functions.save_recovery import (
            _digest,
            _restore_journal_path,
            resolve_pending_restore,
        )

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(backup, "restored")
        _make_valid_db(target, "original")

        # Simulate WAL sidecar moved aside right before os.replace(staged, target)
        wal = Path(str(target) + "-wal")
        wal.write_bytes(b"wal-bytes")
        moved_wal = Path(str(wal) + ".damaged-20261229-010203")
        wal.replace(moved_wal)

        staged = target.with_name(f"{target.name}.restore-abc123.tmp")
        staged.write_bytes(backup.read_bytes())
        journal = _restore_journal_path(target)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "in_progress",
                    "target": str(target),
                    "staged_path": str(staged),
                    "staged_digest": _digest(staged),
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [{"original": str(wal), "moved": str(moved_wal)}],
                }
            ),
            encoding="utf-8",
        )

        result = resolve_pending_restore(target)
        assert result is not None
        assert result["status"] == "recovered_forward"
        assert _read_marker(target) == "restored"
        assert moved_wal.exists()
        assert not wal.exists()
        assert not journal.exists()

        # If staged file was lost before replacement, rollback restores moved WAL.
        _make_valid_db(target, "original")
        wal.write_bytes(b"wal-bytes")
        wal.replace(moved_wal)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "in_progress",
                    "target": str(target),
                    "staged_path": str(staged),
                    "staged_digest": "0" * 64,
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [{"original": str(wal), "moved": str(moved_wal)}],
                }
            ),
            encoding="utf-8",
        )
        rollback = resolve_pending_restore(target)
        assert rollback is not None
        assert rollback["status"] == "rolled_back"
        assert wal.exists() and wal.read_bytes() == b"wal-bytes"
        assert not moved_wal.exists()
        assert not journal.exists()


def test_fsync_failure_after_replace_keeps_displaced_sidecars_away(tmp_path, monkeypatch):
    with _headless_ankimon():
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(backup, "restored")
        target.write_bytes(b"corrupt-bytes")
        wal = Path(str(target) + "-wal")
        wal.write_bytes(b"old-corrupt-wal")

        real_fsync_dir = save_recovery._fsync_directory
        calls = 0

        def fail_post_replace_fsync(path):
            nonlocal calls
            calls += 1
            # Calls: 1) preserve_damaged_save, 2) _write_json_atomic, 3) post-replace sync
            if calls == 3:
                raise OSError("disk I/O error on directory sync")
            return real_fsync_dir(path)

        monkeypatch.setattr(save_recovery, "_fsync_directory", fail_post_replace_fsync)

        with pytest.raises(save_recovery.RestoreFinalizationError) as exc_info:
            save_recovery.restore_backup_atomic(
                backup, target, timestamp="20261229-010203"
            )

        assert exc_info.value.preserved_path is not None
        assert _read_marker(target) == "restored"
        assert not wal.exists()
        assert Path(str(wal) + ".damaged-20261229-010203").exists()

        # Startup cleanup recognizes the target already matches staged_digest and retires the journal.
        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "completed"
        assert not wal.exists()


def test_standalone_execute_retries_after_release_repair_but_transaction_does_not(
    tmp_path, monkeypatch
):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon.pyobj import database_manager

        with closing(database_manager.AnkimonDB()) as db:
            db.set_config_value("trainer.cash", 555)
            repaired = []
            real_repair = db.repair_database

            def tracked_repair():
                repaired.append(True)
                return real_repair()

            monkeypatch.setattr(db, "repair_database", tracked_repair)

            original_run = database_manager.CursorWrapper._run
            calls = 0

            def fail_first_select(cursor, method, args, kwargs):
                nonlocal calls
                if method == "execute" and args and "SELECT value FROM config" in args[0]:
                    calls += 1
                    if calls == 1:
                        raise sqlite3.DatabaseError("database disk image is malformed")
                return original_run(cursor, method, args, kwargs)

            monkeypatch.setattr(database_manager.CursorWrapper, "_run", fail_first_select)

            row = db.execute("SELECT value FROM config WHERE key='trainer.cash'").fetchone()
            assert json.loads(row[0]) == 555
            assert len(repaired) == 1

            # Inside an explicit transaction, corruption must NOT silently retry.
            calls = 0
            repaired.clear()
            with pytest.raises(sqlite3.DatabaseError, match="malformed"):
                with db._get_connection():
                    db.execute("SELECT value FROM config WHERE key='trainer.cash'")
            assert len(repaired) == 1


def test_live_session_recovery_stages_for_next_start_without_overwriting_backup(
    tmp_path,
):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon.functions.encounter_persistence import (
            load_current_encounter,
            mark_encounter_active,
            save_encounter_on_close,
        )
        from Ankimon.functions.save_recovery import (
            ValidBackup,
            resolve_pending_restore,
            stage_backup_restore,
        )
        from Ankimon.pyobj import database_manager

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backups" / "backup_2026-12-29_10-00-00" / "ankimon.db"
        backup.parent.mkdir(parents=True)

        # Create backup containing encounter A ("bulbasaur")
        with closing(database_manager.AnkimonDB(db_path=backup)) as bdb:
            bdb.set_user_data(
                "current_encounter",
                {
                    "name": "bulbasaur",
                    "id": 1,
                    "level": 5,
                    "type": ["Grass"],
                    "attacks": ["Tackle"],
                    "base_stats": {"hp": 45, "atk": 49, "def": 49, "spa": 65, "spd": 65, "spe": 45},
                    "current_hp": 20,
                },
            )

        with closing(database_manager.AnkimonDB(db_path=target)) as live_db:
            mark_encounter_active(live_db)
            live_enemy = types.SimpleNamespace(
                name="charmander",
                id=4,
                level=7,
                type=["Fire"],
                attacks=["Scratch"],
                base_stats={"hp": 39, "atk": 52, "def": 43, "spa": 60, "spd": 50, "spe": 65},
                current_hp=15,
            )

            # Live session stages backup for next start rather than swapping live DB.
            valid = ValidBackup(
                db_file=backup,
                backup_dir=backup.parent,
                source="user_files/backups",
                label="2026-12-29 10:00:00",
                mtime=0.0,
                size_bytes=backup.stat().st_size,
            )
            stage_backup_restore(valid.db_file, target, label=valid.label)

            # Shutdown hook writes live encounter B ("charmander") to the old live DB.
            save_encounter_on_close(live_db, live_enemy)

        # Next startup installs the staged backup before AnkimonDB opens.
        _simulate_new_process(env)
        resolved = resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "installed"

        with closing(database_manager.AnkimonDB(db_path=target)) as reopened:
            restored = load_current_encounter(reopened)
            assert restored is not None
            assert restored["name"] == "bulbasaur"


def test_zero_byte_deferred_startup_hook_is_one_shot(tmp_path, monkeypatch):
    with isolated_modules("Ankimon"), pytest.MonkeyPatch.context() as env:
        env.syspath_prepend(str(Path(__file__).resolve().parents[1] / "src"))
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))

        user_db = tmp_path / "ankimon.db"
        user_db.write_bytes(b"")

        class _AbortAddonImport(Exception):
            pass

        hooks_obj = types.SimpleNamespace(profile_did_open=[])
        addons_mod = types.ModuleType("aqt.addons")
        addons_mod.AbortAddonImport = _AbortAddonImport
        gui_hooks_mod = types.ModuleType("aqt.gui_hooks")
        gui_hooks_mod.profile_did_open = hooks_obj.profile_did_open
        gui_hooks_mod.webview_will_set_content = []
        webview_mod = types.ModuleType("aqt.webview")
        webview_mod.WebContent = object

        mw = types.SimpleNamespace(
            col=None,
            pm=types.SimpleNamespace(profileFolder=lambda: None),
            addonManager=types.SimpleNamespace(
                addonFromModule=lambda _name: "Ankimon",
                setWebExports=lambda *_a, **_kw: None,
            ),
        )
        aqt_mod = types.ModuleType("aqt")
        aqt_mod.gui_hooks = gui_hooks_mod
        aqt_mod.mw = mw
        aqt_mod.utils = types.SimpleNamespace(showWarning=lambda *_a: None, showInfo=lambda *_a: None)

        monkeypatch.setitem(sys.modules, "aqt", aqt_mod)
        monkeypatch.setitem(sys.modules, "aqt.addons", addons_mod)
        monkeypatch.setitem(sys.modules, "aqt.gui_hooks", gui_hooks_mod)
        monkeypatch.setitem(sys.modules, "aqt.webview", webview_mod)

        # Stub startup tail modules so importing Ankimon only exercises _start_ankimon.
        engine_mod = types.ModuleType("Ankimon.engine_install")
        engine_mod.MissingEngineError = RuntimeError
        engine_mod.ensure_engine = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.engine_install", engine_mod)

        ankiweb_mod = types.ModuleType("Ankimon.ankiweb_updates")
        ankiweb_mod.close_files_while_anki_installs = lambda *_a: None
        ankiweb_mod.leave_out_of_anki_updates = lambda *_a: None
        ankiweb_mod.repeat_skipped_check = lambda *_a: None
        ankiweb_mod.start_failed = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.ankiweb_updates", ankiweb_mod)

        sync_mod = types.ModuleType("Ankimon.pyobj.sync_startup")
        sync_mod.start_after_sync = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.pyobj.sync_startup", sync_mod)

        older_mod = types.ModuleType("Ankimon.older_anki")
        older_mod.prepare = lambda: None
        monkeypatch.setitem(sys.modules, "Ankimon.older_anki", older_mod)

        res_mod = types.ModuleType("Ankimon.resources")
        res_mod.ensure_ankimon_infrastructure = lambda *_a: None
        res_mod.user_path = str(tmp_path)
        res_mod.addon_dir = str(tmp_path)
        monkeypatch.setitem(sys.modules, "Ankimon.resources", res_mod)

        save_import_mod = types.ModuleType("Ankimon.save_import")
        save_import_mod.ImportUnsafeToOpenError = RuntimeError
        save_import_mod._digest = lambda *_a: ""
        save_import_mod._fsync_directory = lambda *_a: None
        save_import_mod._fsync_file = lambda *_a: None
        save_import_mod._is_link = lambda p: Path(p).is_symlink()
        save_import_mod._is_lock_error = lambda *_a: False
        save_import_mod._retry_on_file_lock = lambda fn, *_a: fn()
        save_import_mod._sqlite_uri = lambda p, m: f"{Path(p).as_uri()}?mode={m}"
        monkeypatch.setitem(sys.modules, "Ankimon.save_import", save_import_mod)

        import Ankimon

        with pytest.raises(_AbortAddonImport):
            Ankimon._start_ankimon(profile_open=False)

        assert len(gui_hooks_mod.profile_did_open) == 1
        calls = []
        monkeypatch.setattr(
            Ankimon, "_start_ankimon", lambda **kw: calls.append(kw)
        )
        for cb in list(gui_hooks_mod.profile_did_open):
            cb()
        assert calls == [{"profile_open": True}]
        assert gui_hooks_mod.profile_did_open == []


def test_journal_cleanup_failure_retains_installed_mode_and_never_rolls_back(
    tmp_path, monkeypatch
):
    with _headless_ankimon():
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(backup, "restored")
        _make_valid_db(target, "corrupt-live")

        wal = Path(str(target) + "-wal")
        wal.write_bytes(b"old-corrupt-wal")

        journal_path = save_recovery._restore_journal_path(target)
        real_unlink = Path.unlink

        def fail_journal_unlink(self, *args, **kwargs):
            if self == journal_path:
                raise OSError("cannot unlink journal")
            return real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", fail_journal_unlink)

        with pytest.raises(save_recovery.RestoreFinalizationError):
            save_recovery.restore_backup_atomic(
                backup, target, timestamp="20261229-010203"
            )

        assert journal_path.exists()
        assert json.loads(journal_path.read_text(encoding="utf-8"))["mode"] == "installed"
        assert not wal.exists()

        # Player opens the restored save and advances progress (digest changes).
        with closing(sqlite3.connect(target)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES ('marker', 'newer-progress')"
            )
            conn.commit()

        # Next startup cleans up the installed journal without restoring the old WAL.
        monkeypatch.undo()
        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "completed"
        assert not journal_path.exists()
        assert not wal.exists()
        assert _read_marker(target) == "newer-progress"


def test_completed_digest_match_moves_remaining_sidecars_before_clearing_journal(
    tmp_path, monkeypatch
):
    with _headless_ankimon():
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(backup, "restored")
        target.write_bytes(backup.read_bytes())

        wal = Path(str(target) + "-wal")
        wal.write_bytes(b"stale-wal-bytes")
        moved_wal = Path(str(wal) + ".damaged-20261229-010203")
        staged = target.with_name(f"{target.name}.restore-abc123.tmp")
        journal = save_recovery._restore_journal_path(target)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "in_progress",
                    "target": str(target),
                    "staged_path": str(staged),
                    "staged_digest": save_recovery._digest(backup),
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [{"original": str(wal), "moved": str(moved_wal)}],
                }
            ),
            encoding="utf-8",
        )

        # If moving the remaining sidecar fails, retain the journal and fail loudly.
        real_replace = save_recovery.os.replace

        def fail_wal_move(src, dst, *args, **kwargs):
            if Path(src) == wal:
                raise OSError("wal locked")
            return real_replace(src, dst, *args, **kwargs)

        monkeypatch.setattr(save_recovery.os, "replace", fail_wal_move)
        with pytest.raises(OSError, match="wal locked"):
            save_recovery.resolve_pending_restore(target)
        assert journal.exists()
        assert wal.exists()

        monkeypatch.undo()
        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "completed"
        assert not journal.exists()
        assert not wal.exists()
        assert moved_wal.exists() and moved_wal.read_bytes() == b"stale-wal-bytes"


def test_interrupted_restore_retires_matching_pending_but_keeps_unrelated_pending(
    tmp_path,
):
    with _headless_ankimon():
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup_a = tmp_path / "backup_a.db"
        backup_b = tmp_path / "backup_b.db"
        _make_valid_db(target, "original")
        _make_valid_db(backup_a, "backup-a")
        _make_valid_db(backup_b, "backup-b")

        staged_a = save_recovery.stage_backup_restore(backup_a, target, label="A")
        pending_path = save_recovery._pending_restore_path(target)
        pending_a_record = json.loads(pending_path.read_text(encoding="utf-8"))

        # Simulate interrupted restore of backup A where target already received staged_a.
        target.write_bytes(staged_a.read_bytes())
        journal = save_recovery._restore_journal_path(target)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "in_progress",
                    "target": str(target),
                    "staged_path": str(target.with_name(f"{target.name}.restore-111.tmp")),
                    "staged_digest": pending_a_record["staged_digest"],
                    "pending_token": pending_a_record["token"],
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [],
                }
            ),
            encoding="utf-8",
        )

        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "completed"
        assert not journal.exists()
        assert not pending_path.exists()
        assert not staged_a.exists()

        # Subsequent startup must not reinstall backup A over new progress.
        with closing(sqlite3.connect(target)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES ('marker', 'after-a')"
            )
            conn.commit()
        assert save_recovery.resolve_pending_restore(target) is None
        assert _read_marker(target) == "after-a"

        # Now stage an unrelated newer backup B while a journal for A completes.
        staged_b = save_recovery.stage_backup_restore(backup_b, target, label="B")
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "in_progress",
                    "target": str(target),
                    "staged_path": str(target.with_name(f"{target.name}.restore-222.tmp")),
                    "staged_digest": save_recovery._digest(backup_a),
                    "pending_token": "old-token-a",
                    "timestamp": "20261229-010204",
                    "preserved_path": None,
                    "sidecars": [],
                }
            ),
            encoding="utf-8",
        )
        # Complete A forward from a staged copy while B is pending.
        forward_staged = target.with_name(f"{target.name}.restore-222.tmp")
        forward_staged.write_bytes(backup_a.read_bytes())
        resolved_a = save_recovery.resolve_pending_restore(target)
        assert resolved_a is not None
        assert resolved_a["status"] == "recovered_forward"
        assert pending_path.exists()
        assert staged_b.exists()


def test_pending_import_and_backup_recovery_mutually_exclude_and_startup_preserves_backup(
    tmp_path, monkeypatch
):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager
        from Ankimon.services import services

        target = tmp_path / "ankimon.db"
        imported = tmp_path / "imported.db"
        backup = tmp_path / "backup.db"
        for db_file, marker in (
            (target, "live"),
            (imported, "imported"),
            (backup, "backup"),
        ):
            with closing(database_manager.AnkimonDB(db_path=db_file)) as db:
                db.set_config_value("trainer.name", marker)

        # 1. Pending import blocks staging/atomic backup restore.
        save_import.stage_import(imported, target)
        with pytest.raises(save_import.ImportAlreadyPendingError):
            save_recovery.stage_backup_restore(backup, target, label="B")
        with pytest.raises(save_import.ImportAlreadyPendingError):
            save_recovery.restore_backup_atomic(backup, target)
        save_import.cancel_pending_import(target)

        # 2. Pending backup restore blocks staging an import.
        save_recovery.stage_backup_restore(backup, target, label="B")
        with pytest.raises(RuntimeError, match="backup recovery"):
            save_import.stage_import(imported, target)

        # 3. Even if an import record was also present from an earlier state, startup
        #    does not silently install it over the just-installed recovery backup.
        _simulate_new_process(env)
        monkeypatch.setattr(
            save_import,
            "pending_import_info",
            lambda _t: {"token": "0" * 32, "process": "other-process"},
        )
        monkeypatch.setattr(
            save_import,
            "commit_pending_import",
            lambda *_a, **_kw: (_ for _ in ()).throw(
                AssertionError("commit_pending_import must not overwrite restored backup")
            ),
        )
        database_manager.reset_db()
        services._save_import_warnings = []
        with closing(database_manager.get_db(db_path=target)) as db:
            assert db.get_config_value("trainer.name") == "backup"
        assert any("skipped pending save import" in msg for msg in services._save_import_warnings)
        database_manager.reset_db()


def test_run_quick_check_uses_unc_safe_sqlite_uri(tmp_path, monkeypatch):
    with _headless_ankimon():
        from Ankimon.functions import save_recovery

        db_file = tmp_path / "backup.db"
        _make_valid_db(db_file, "ok")

        seen_uris = []
        real_connect = save_recovery.sqlite3.connect

        def spy_connect(target_arg, *args, **kwargs):
            seen_uris.append(target_arg)
            return real_connect(target_arg, *args, **kwargs)

        monkeypatch.setattr(
            save_recovery,
            "_sqlite_uri",
            lambda path, mode: f"file:{Path(path).resolve()}?mode={mode}",
        )
        monkeypatch.setattr(save_recovery.sqlite3, "connect", spy_connect)

        assert save_recovery._run_quick_check(db_file, immutable=True) is True
        assert seen_uris == [f"file:{db_file.resolve()}?mode=ro&immutable=1"]


def test_stage_backup_restore_keeps_staged_file_when_dir_sync_fails_after_publish(
    tmp_path, monkeypatch
):
    with _headless_ankimon() as env:
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(target, "live")
        _make_valid_db(backup, "backup")

        monkeypatch.setattr(
            save_recovery,
            "_fsync_directory",
            lambda _path: (_ for _ in ()).throw(OSError("dir sync failed")),
        )

        with pytest.raises(
            save_recovery.RestoreFinalizationError, match="Scheduled restore"
        ):
            save_recovery.stage_backup_restore(backup, target, label="B")

        pending_path = save_recovery._pending_restore_path(target)
        assert pending_path.exists()
        record = json.loads(pending_path.read_text(encoding="utf-8"))
        staged_path = Path(record["staged_path"])
        assert staged_path.exists()

        monkeypatch.undo()
        _simulate_new_process(env)
        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "installed"
        assert _read_marker(target) == "backup"


def test_installed_journal_preserves_new_wal_progress_on_restart(tmp_path):
    with _headless_ankimon():
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        _make_valid_db(backup, "restored")
        _make_valid_db(target, "newer-progress")

        wal = Path(str(target) + "-wal")
        wal.write_bytes(b"new-wal-progress")
        moved_wal = Path(str(wal) + ".damaged-20261229-010203")
        staged = target.with_name(f"{target.name}.restore-abc123.tmp")
        journal = save_recovery._restore_journal_path(target)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "installed",
                    "target": str(target),
                    "staged_path": str(staged),
                    "staged_digest": save_recovery._digest(backup),
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [{"original": str(wal), "moved": str(moved_wal)}],
                }
            ),
            encoding="utf-8",
        )

        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "completed"
        assert not journal.exists()
        assert wal.exists() and wal.read_bytes() == b"new-wal-progress"
        assert not moved_wal.exists()


def test_completed_interrupted_restore_skips_conflicting_pending_import(
    tmp_path, monkeypatch
):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager
        from Ankimon.services import services

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        with closing(database_manager.AnkimonDB(db_path=backup)) as db:
            db.set_config_value("trainer.name", "backup")
        target.write_bytes(backup.read_bytes())

        journal = save_recovery._restore_journal_path(target)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "installed",
                    "target": str(target),
                    "staged_path": str(target.with_name(f"{target.name}.restore-111.tmp")),
                    "staged_digest": save_recovery._digest(backup),
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [],
                }
            ),
            encoding="utf-8",
        )

        monkeypatch.setattr(
            save_import,
            "pending_import_info",
            lambda _t: {"token": "0" * 32, "process": "other-process"},
        )
        monkeypatch.setattr(
            save_import,
            "commit_pending_import",
            lambda *_a, **_kw: (_ for _ in ()).throw(
                AssertionError("commit_pending_import must not overwrite completed restore")
            ),
        )
        database_manager.reset_db()
        services._save_import_warnings = []
        with closing(database_manager.get_db(db_path=target)) as db:
            assert db.get_config_value("trainer.name") == "backup"
        assert any("skipped pending save import" in msg for msg in services._save_import_warnings)
        database_manager.reset_db()


def test_early_startup_restore_protects_against_conflicting_pending_import_in_get_db(
    tmp_path, monkeypatch
):
    with isolated_modules("Ankimon"), pytest.MonkeyPatch.context() as env:
        env.syspath_prepend(str(Path(__file__).resolve().parents[1] / "src"))
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))

        class _StopAfterSingletons(Exception):
            pass

        hooks_obj = types.SimpleNamespace(profile_did_open=[])
        addons_mod = types.ModuleType("aqt.addons")
        addons_mod.AbortAddonImport = RuntimeError
        gui_hooks_mod = types.ModuleType("aqt.gui_hooks")
        gui_hooks_mod.profile_did_open = hooks_obj.profile_did_open
        gui_hooks_mod.webview_will_set_content = []
        webview_mod = types.ModuleType("aqt.webview")
        webview_mod.WebContent = object

        mw = types.SimpleNamespace(
            col=None,
            pm=types.SimpleNamespace(profileFolder=lambda: str(tmp_path)),
            addonManager=types.SimpleNamespace(
                addonFromModule=lambda _name: "Ankimon",
                setWebExports=lambda *_a, **_kw: None,
            ),
        )
        aqt_mod = types.ModuleType("aqt")
        aqt_mod.gui_hooks = gui_hooks_mod
        aqt_mod.mw = mw
        aqt_mod.utils = types.SimpleNamespace(showWarning=lambda *_a: None, showInfo=lambda *_a: None)
        monkeypatch.setitem(sys.modules, "aqt", aqt_mod)
        monkeypatch.setitem(sys.modules, "aqt.addons", addons_mod)
        monkeypatch.setitem(sys.modules, "aqt.gui_hooks", gui_hooks_mod)
        monkeypatch.setitem(sys.modules, "aqt.webview", webview_mod)

        engine_mod = types.ModuleType("Ankimon.engine_install")
        engine_mod.MissingEngineError = RuntimeError
        engine_mod.ensure_engine = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.engine_install", engine_mod)

        ankiweb_mod = types.ModuleType("Ankimon.ankiweb_updates")
        ankiweb_mod.close_files_while_anki_installs = lambda *_a: None
        ankiweb_mod.leave_out_of_anki_updates = lambda *_a: None
        ankiweb_mod.repeat_skipped_check = lambda *_a: None
        ankiweb_mod.start_failed = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.ankiweb_updates", ankiweb_mod)

        sync_mod = types.ModuleType("Ankimon.pyobj.sync_startup")
        sync_mod.start_after_sync = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.pyobj.sync_startup", sync_mod)

        older_mod = types.ModuleType("Ankimon.older_anki")
        older_mod.prepare = lambda: None
        monkeypatch.setitem(sys.modules, "Ankimon.older_anki", older_mod)

        import Ankimon
        from Ankimon import resources, save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager
        from Ankimon.services import services

        monkeypatch.setattr(resources, "ensure_ankimon_infrastructure", lambda *_a: None)

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        with closing(database_manager.AnkimonDB(db_path=target)) as db:
            db.set_config_value("trainer.name", "live")
        with closing(database_manager.AnkimonDB(db_path=backup)) as db:
            db.set_config_value("trainer.name", "backup")
        save_recovery.stage_backup_restore(backup, target, label="B")

        monkeypatch.setattr(
            save_import,
            "pending_import_info",
            lambda _t: {"token": "0" * 32, "process": "other-process"},
        )
        monkeypatch.setattr(
            save_import,
            "commit_pending_import",
            lambda *_a, **_kw: (_ for _ in ()).throw(
                AssertionError("commit_pending_import must not overwrite early-restored save")
            ),
        )

        class _SingletonsProbe(types.ModuleType):
            def __getattr__(self, name):
                raise _StopAfterSingletons()

        singletons_mod = _SingletonsProbe("Ankimon.singletons")
        monkeypatch.setitem(sys.modules, "Ankimon.singletons", singletons_mod)

        _simulate_new_process(monkeypatch)
        with pytest.raises(_StopAfterSingletons):
            Ankimon._start_ankimon(profile_open=False)

        database_manager.reset_db()
        services._save_import_warnings = []
        with closing(database_manager.get_db(db_path=target)) as db:
            assert db.get_config_value("trainer.name") == "backup"
        assert any("skipped pending save import" in msg for msg in services._save_import_warnings)
        database_manager.reset_db()



def test_restored_saves_mark_import_rebase_pending_without_modifying_backup(tmp_path):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager

        backup = tmp_path / "backup.db"
        with closing(database_manager.AnkimonDB(db_path=backup)) as bdb:
            bdb.set_mobile_watermark(42)
            bdb.set_config_value("trainer.name", "backup")

        original_backup_digest = save_recovery._digest(backup)

        # 1. Atomic restore marks import_rebase_pending='1' and triggers rebase_after_import.
        target_atomic = tmp_path / "atomic.db"
        target_atomic.write_bytes(b"corrupt")
        save_recovery.restore_backup_atomic(backup, target_atomic)
        assert save_recovery._digest(backup) == original_backup_digest

        with closing(database_manager.AnkimonDB(db_path=target_atomic)) as db:
            row = db.execute(
                "SELECT value FROM metadata WHERE key='import_rebase_pending'"
            ).fetchone()
            assert row is not None and row[0] == "1"
            assert save_import.rebase_after_import(
                db, col=None, collection_watermark=999
            )
            assert db.get_mobile_watermark() == 999
            assert (
                db.execute(
                    "SELECT value FROM metadata WHERE key='import_rebase_pending'"
                ).fetchone()
                is None
            )

        # 2. Staged restore also marks import_rebase_pending='1' before digesting.
        target_staged = tmp_path / "staged.db"
        _make_valid_db(target_staged, "live")
        staged = save_recovery.stage_backup_restore(backup, target_staged, label="B")
        assert save_recovery._digest(backup) == original_backup_digest
        with closing(sqlite3.connect(staged)) as conn:
            row = conn.execute(
                "SELECT value FROM metadata WHERE key='import_rebase_pending'"
            ).fetchone()
            assert row is not None and row[0] == "1"

        _simulate_new_process(env)
        resolved = save_recovery.resolve_pending_restore(target_staged)
        assert resolved is not None
        assert resolved["status"] == "installed"
        with closing(sqlite3.connect(target_staged)) as conn:
            row = conn.execute(
                "SELECT value FROM metadata WHERE key='import_rebase_pending'"
            ).fetchone()
            assert row is not None and row[0] == "1"


def test_save_recovery_pending_import_helpers(tmp_path):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager

        target = tmp_path / "ankimon.db"
        imported = tmp_path / "imported.db"
        backup = tmp_path / "backup.db"
        with closing(database_manager.AnkimonDB(db_path=target)) as db:
            db.set_config_value("trainer.name", "live")
        with closing(database_manager.AnkimonDB(db_path=imported)) as db:
            db.set_config_value("trainer.name", "imported")
        with closing(database_manager.AnkimonDB(db_path=backup)) as db:
            db.set_config_value("trainer.name", "backup")

        assert save_recovery.has_pending_import(target) is False
        save_import.stage_import(imported, target)
        assert save_recovery.has_pending_import(target) is True

        with pytest.raises(save_import.ImportAlreadyPendingError):
            save_recovery.restore_backup_atomic(backup, target)

        assert save_recovery.cancel_pending_import_for_recovery(target) is True
        assert save_recovery.has_pending_import(target) is False

        save_recovery.restore_backup_atomic(backup, target)
        with closing(database_manager.AnkimonDB(db_path=target)) as db:
            assert db.get_config_value("trainer.name") == "backup"


def test_save_recovery_dialog_cancels_pending_import_before_restoring(tmp_path):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert app is not None

    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        theme_mod = types.ModuleType("aqt.theme")
        theme_mod.theme_manager = types.SimpleNamespace(night_mode=False)
        env.setitem(sys.modules, "aqt.theme", theme_mod)

        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager
        from Ankimon.pyobj.save_recovery_dialog import SaveRecoveryDialog

        target = tmp_path / "ankimon.db"
        imported = tmp_path / "imported.db"
        backup_dir = tmp_path / "backups" / "backup_2026-12-29_10-00-00"
        backup_dir.mkdir(parents=True)
        backup = backup_dir / "ankimon.db"

        with closing(database_manager.AnkimonDB(db_path=target)) as db:
            db.set_config_value("trainer.name", "live")
        with closing(database_manager.AnkimonDB(db_path=imported)) as db:
            db.set_config_value("trainer.name", "imported")
        with closing(database_manager.AnkimonDB(db_path=backup)) as db:
            db.set_config_value("trainer.name", "backup")

        # Stage an import against a healthy save, then corrupt the save.
        save_import.stage_import(imported, target)
        target.write_bytes(b"corrupt-save-bytes")

        valid = save_recovery.ValidBackup(
            db_file=backup,
            backup_dir=backup_dir,
            source="user_files/backups",
            label="2026-12-29 10:00:00",
            mtime=0.0,
            size_bytes=backup.stat().st_size,
        )
        dialog = SaveRecoveryDialog(target, [valid], error_message="file is not a database")
        try:
            assert dialog.cancel_import_button.isHidden() is False
            assert dialog.cancel_import_button.isEnabled() is True

            # Mutual exclusion still refuses restore until the pending import is cancelled.
            dialog.restore_button.click()
            assert dialog.restored_backup is None
            assert "pending" in dialog._status_label.text().lower()

            # Explicit cancellation in Save Recovery clears the block so retry succeeds.
            dialog.cancel_import_button.click()
            assert save_import.pending_import_info(target) is None
            assert dialog.cancel_import_button.isHidden() is True

            dialog.restore_button.click()
            assert dialog.restored_backup == valid
            assert dialog.preserved_path is not None
            with closing(database_manager.AnkimonDB(db_path=target)) as db:
                assert db.get_config_value("trainer.name") == "backup"
        finally:
            dialog.close()


def test_save_recovery_dialog_returns_busy_without_blocking_when_staging_lock_held(
    tmp_path,
):
    pytest.importorskip("PyQt6")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert app is not None

    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        theme_mod = types.ModuleType("aqt.theme")
        theme_mod.theme_manager = types.SimpleNamespace(night_mode=False)
        env.setitem(sys.modules, "aqt.theme", theme_mod)

        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager
        from Ankimon.pyobj.save_recovery_dialog import SaveRecoveryDialog

        target = tmp_path / "ankimon.db"
        backup_dir = tmp_path / "backups" / "backup_2026-12-29_10-00-00"
        backup_dir.mkdir(parents=True)
        backup = backup_dir / "ankimon.db"

        with closing(database_manager.AnkimonDB(db_path=target)) as db:
            db.set_config_value("trainer.name", "live")
        with closing(database_manager.AnkimonDB(db_path=backup)) as db:
            db.set_config_value("trainer.name", "backup")

        valid = save_recovery.ValidBackup(
            db_file=backup,
            backup_dir=backup_dir,
            source="user_files/backups",
            label="2026-12-29 10:00:00",
            mtime=0.0,
            size_bytes=backup.stat().st_size,
        )

        lock_acquired = threading.Event()
        release_lock = threading.Event()

        def hold_staging_lock():
            with save_import._process_staging_lock():
                lock_acquired.set()
                release_lock.wait(timeout=5.0)

        worker = threading.Thread(target=hold_staging_lock)
        worker.start()
        assert lock_acquired.wait(timeout=5.0)

        dialog = SaveRecoveryDialog(
            target,
            [valid],
            error_message="damaged",
            db_manager=object(),
        )
        try:
            # Must not block the GUI thread waiting on the worker's staging lock.
            dialog.restore_button.click()
            assert dialog.restored_backup is None
            assert dialog.staged_for_restart is False
            assert "still loading" in dialog._status_label.text().lower()
            assert save_recovery.has_pending_restore(target) is False

            release_lock.set()
            worker.join(timeout=5.0)

            dialog.restore_button.click()
            assert dialog.restored_backup == valid
            assert dialog.staged_for_restart is True
            assert save_recovery.has_pending_restore(target) is True
        finally:
            release_lock.set()
            worker.join(timeout=5.0)
            dialog.close()


def test_staged_backup_restore_stays_pending_across_developer_reload(
    tmp_path, monkeypatch
):
    with isolated_modules("Ankimon"), pytest.MonkeyPatch.context() as env:
        env.delattr(sys, "_ankimon_save_import_process", raising=False)
        env.syspath_prepend(str(Path(__file__).resolve().parents[1] / "src"))
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))

        class _StopAfterSingletons(Exception):
            pass

        hooks_obj = types.SimpleNamespace(profile_did_open=[])
        addons_mod = types.ModuleType("aqt.addons")
        addons_mod.AbortAddonImport = RuntimeError
        gui_hooks_mod = types.ModuleType("aqt.gui_hooks")
        gui_hooks_mod.profile_did_open = hooks_obj.profile_did_open
        gui_hooks_mod.webview_will_set_content = []
        webview_mod = types.ModuleType("aqt.webview")
        webview_mod.WebContent = object

        mw = types.SimpleNamespace(
            col=None,
            pm=types.SimpleNamespace(profileFolder=lambda: str(tmp_path)),
            addonManager=types.SimpleNamespace(
                addonFromModule=lambda _name: "Ankimon",
                setWebExports=lambda *_a, **_kw: None,
            ),
        )
        aqt_mod = types.ModuleType("aqt")
        aqt_mod.gui_hooks = gui_hooks_mod
        aqt_mod.mw = mw
        aqt_mod.utils = types.SimpleNamespace(
            showWarning=lambda *_a: None, showInfo=lambda *_a: None
        )
        monkeypatch.setitem(sys.modules, "aqt", aqt_mod)
        monkeypatch.setitem(sys.modules, "aqt.addons", addons_mod)
        monkeypatch.setitem(sys.modules, "aqt.gui_hooks", gui_hooks_mod)
        monkeypatch.setitem(sys.modules, "aqt.webview", webview_mod)

        engine_mod = types.ModuleType("Ankimon.engine_install")
        engine_mod.MissingEngineError = RuntimeError
        engine_mod.ensure_engine = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.engine_install", engine_mod)

        ankiweb_mod = types.ModuleType("Ankimon.ankiweb_updates")
        ankiweb_mod.close_files_while_anki_installs = lambda *_a: None
        ankiweb_mod.leave_out_of_anki_updates = lambda *_a: None
        ankiweb_mod.repeat_skipped_check = lambda *_a: None
        ankiweb_mod.start_failed = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.ankiweb_updates", ankiweb_mod)

        sync_mod = types.ModuleType("Ankimon.pyobj.sync_startup")
        sync_mod.start_after_sync = lambda *_a: None
        monkeypatch.setitem(sys.modules, "Ankimon.pyobj.sync_startup", sync_mod)

        older_mod = types.ModuleType("Ankimon.older_anki")
        older_mod.prepare = lambda: None
        monkeypatch.setitem(sys.modules, "Ankimon.older_anki", older_mod)

        from Ankimon import resources
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager

        monkeypatch.setattr(resources, "ensure_ankimon_infrastructure", lambda *_a: None)

        target = tmp_path / "ankimon.db"
        backup = tmp_path / "backup.db"
        with closing(database_manager.AnkimonDB(db_path=target)) as db:
            db.set_config_value("trainer.name", "live")
        with closing(database_manager.AnkimonDB(db_path=backup)) as db:
            db.set_config_value("trainer.name", "backup")

        save_recovery.stage_backup_restore(backup, target, label="B")
        assert save_recovery.has_pending_restore(target) is True

        # Simulate developer reload: purge Ankimon submodules while preserving
        # Ankimon.services and the process-lifetime identity on sys.
        for mod_name in list(sys.modules):
            if mod_name == "Ankimon.services":
                continue
            if mod_name == "Ankimon" or mod_name.startswith("Ankimon."):
                if mod_name in (
                    "Ankimon.engine_install",
                    "Ankimon.ankiweb_updates",
                    "Ankimon.pyobj.sync_startup",
                    "Ankimon.older_anki",
                ):
                    continue
                del sys.modules[mod_name]

        class _SingletonsProbe(types.ModuleType):
            def __getattr__(self, name):
                raise _StopAfterSingletons()

        monkeypatch.setitem(
            sys.modules, "Ankimon.singletons", _SingletonsProbe("Ankimon.singletons")
        )
        import Ankimon as reloaded_ankimon
        from Ankimon import resources as reloaded_resources
        from Ankimon.functions import save_recovery as reloaded_recovery
        from Ankimon.pyobj import database_manager as reloaded_db_mgr

        monkeypatch.setattr(
            reloaded_resources, "ensure_ankimon_infrastructure", lambda *_a: None
        )

        with pytest.raises(_StopAfterSingletons):
            reloaded_ankimon._start_ankimon(profile_open=False)

        assert reloaded_recovery.has_pending_restore(target) is True
        with closing(reloaded_db_mgr.get_db(db_path=target)) as db:
            assert db.get_config_value("trainer.name") == "live"
        reloaded_db_mgr.reset_db()

        # A subsequent new process installs the pending restore before opening.
        _simulate_new_process(monkeypatch)
        with closing(reloaded_db_mgr.get_db(db_path=target)) as db:
            assert db.get_config_value("trainer.name") == "backup"
        assert reloaded_recovery.has_pending_restore(target) is False
        reloaded_db_mgr.reset_db()


def test_switch_database_resolves_interrupted_restore_and_refuses_on_failure(
    tmp_path, monkeypatch
):
    with _headless_ankimon() as env:
        env.setenv("ANKIMON_USER_PATH", str(tmp_path))
        from Ankimon import save_import
        from Ankimon.functions import save_recovery
        from Ankimon.pyobj import database_manager
        from Ankimon.services import services

        monkeypatch.setattr(database_manager, "user_path", tmp_path)

        main_db = tmp_path / "ankimon.db"
        dev_db = tmp_path / "ankimonDEV.db"
        dev_backup = tmp_path / "dev_backup.db"
        with closing(database_manager.AnkimonDB(db_path=main_db)) as db:
            db.set_config_value("trainer.name", "main-live")
        with closing(database_manager.AnkimonDB(db_path=dev_db)) as db:
            db.set_config_value("trainer.name", "dev-corrupt")
        with closing(database_manager.AnkimonDB(db_path=dev_backup)) as db:
            db.set_config_value("trainer.name", "dev-restored")

        # Simulate an interrupted restore on inactive ankimonDEV.db whose WAL was
        # already moved aside before os.replace(staged, dev_db).
        dev_wal = Path(str(dev_db) + "-wal")
        dev_wal.write_bytes(b"stale-dev-wal")
        moved_dev_wal = Path(str(dev_wal) + ".damaged-20261229-010203")
        dev_wal.replace(moved_dev_wal)

        staged = dev_db.with_name(f"{dev_db.name}.restore-abc123.tmp")
        staged.write_bytes(dev_backup.read_bytes())
        journal = save_recovery._restore_journal_path(dev_db)
        journal.write_text(
            json.dumps(
                {
                    "version": 1,
                    "mode": "in_progress",
                    "target": str(dev_db),
                    "staged_path": str(staged),
                    "staged_digest": save_recovery._digest(staged),
                    "timestamp": "20261229-010203",
                    "preserved_path": None,
                    "sidecars": [{"original": str(dev_wal), "moved": str(moved_dev_wal)}],
                }
            ),
            encoding="utf-8",
        )

        # Startup cannot resolve ankimonDEV.db while another process holds it open,
        # so it continues opening ankimon.db with ankimonDEV.db's restore journal active.
        real_check_locks = save_recovery._release_sqlite_journals_and_check_locks
        dev_locked = True

        def check_dev_locks(target_arg):
            if dev_locked and Path(target_arg) == dev_db:
                raise RuntimeError("Another process is holding ankimonDEV.db open.")
            return real_check_locks(target_arg)

        monkeypatch.setattr(
            save_recovery, "_release_sqlite_journals_and_check_locks", check_dev_locks
        )
        database_manager.reset_db()
        services._save_import_errors = []
        runtime = database_manager.get_db()
        try:
            assert runtime.db_path == main_db
            assert any(
                "Another process is holding ankimonDEV.db open." in err
                for err in services._save_import_errors
            )
            assert journal.exists()

            # Switching to ankimonDEV.db while its interrupted restore still fails
            # must be refused before opening or modifying ankimonDEV.db.
            with pytest.raises(
                save_import.ImportUnsafeToOpenError,
                match="Another process is holding ankimonDEV.db open.",
            ):
                runtime.switch_database("ankimonDEV.db")
            assert runtime.db_path == main_db
            assert runtime.get_config_value("trainer.name") == "main-live"
            assert journal.exists()
            with closing(database_manager.AnkimonDB(db_path=dev_db)) as check_dev:
                assert check_dev.get_config_value("trainer.name") == "dev-corrupt"

            # Once the lock clears, switching resolves the interrupted restore
            # before opening ankimonDEV.db.
            dev_locked = False
            assert runtime.switch_database("ankimonDEV.db") is True
            assert runtime.db_path == dev_db
            assert runtime.get_config_value("trainer.name") == "dev-restored"
            assert not journal.exists()
        finally:
            database_manager.reset_db()


def test_immediate_restore_retires_superseded_pending_restore_only_after_success(
    tmp_path,
):
    with _headless_ankimon() as env:
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup_a = tmp_path / "backup_a.db"
        backup_b = tmp_path / "backup_b.db"
        corrupt_b = tmp_path / "corrupt_b.db"
        _make_valid_db(target, "live")
        _make_valid_db(backup_a, "backup-a")
        _make_valid_db(backup_b, "backup-b")
        corrupt_b.write_bytes(b"not-a-sqlite-db")

        staged_a = save_recovery.stage_backup_restore(backup_a, target, label="A")
        pending_path = save_recovery._pending_restore_path(target)
        assert pending_path.exists()
        assert staged_a.exists()
        # Same-process startup check continues to keep A pending.
        assert save_recovery.resolve_pending_restore(target) is None
        assert pending_path.exists()
        assert staged_a.exists()

        # Failed immediate restore must leave pending A and its staged copy intact.
        with pytest.raises(ValueError, match="integrity check"):
            save_recovery.restore_backup_atomic(corrupt_b, target)
        assert pending_path.exists()
        assert staged_a.exists()
        assert _read_marker(target) == "live"

        # Successful immediate restore of B retires pending A and its staged copy.
        save_recovery.restore_backup_atomic(backup_b, target)
        assert _read_marker(target) == "backup-b"
        assert not pending_path.exists()
        assert not staged_a.exists()
        assert save_recovery.has_pending_restore(target) is False

        # Next startup must not overwrite B with A.
        _simulate_new_process(env)
        assert save_recovery.resolve_pending_restore(target) is None
        assert _read_marker(target) == "backup-b"


def test_immediate_restore_finalization_failure_retires_superseded_pending_restore(
    tmp_path, monkeypatch
):
    with _headless_ankimon() as env:
        from Ankimon.functions import save_recovery

        target = tmp_path / "ankimon.db"
        backup_a = tmp_path / "backup_a.db"
        backup_b = tmp_path / "backup_b.db"
        _make_valid_db(target, "live")
        _make_valid_db(backup_a, "backup-a")
        _make_valid_db(backup_b, "backup-b")

        staged_a = save_recovery.stage_backup_restore(backup_a, target, label="A")
        pending_path = save_recovery._pending_restore_path(target)
        assert pending_path.exists()
        assert staged_a.exists()

        real_fsync_dir = save_recovery._fsync_directory
        calls = 0

        def fail_post_replace_fsync(path):
            nonlocal calls
            calls += 1
            # Calls: 1) preserve_damaged_save, 2) _write_json_atomic, 3) post-replace sync
            if calls == 3:
                raise OSError("disk I/O error on directory sync")
            return real_fsync_dir(path)

        monkeypatch.setattr(save_recovery, "_fsync_directory", fail_post_replace_fsync)
        with pytest.raises(save_recovery.RestoreFinalizationError):
            save_recovery.restore_backup_atomic(backup_b, target)

        assert _read_marker(target) == "backup-b"
        assert not pending_path.exists()
        assert not staged_a.exists()

        # Next startup finishes B's journal and keeps B instead of installing A.
        monkeypatch.setattr(save_recovery, "_fsync_directory", real_fsync_dir)
        _simulate_new_process(env)
        resolved = save_recovery.resolve_pending_restore(target)
        assert resolved is not None
        assert resolved["status"] == "completed"
        assert _read_marker(target) == "backup-b"
