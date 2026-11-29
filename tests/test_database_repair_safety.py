"""Repair must preserve committed saves across writers and filesystem failures."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from functools import partial
import json
import os
from pathlib import Path
import sqlite3
import stat
import multiprocessing
import threading
import time
from unittest.mock import patch

import pytest

from conftest import isolated_modules


@contextmanager
def database_module(root):
    with isolated_modules("Ankimon"), pytest.MonkeyPatch.context() as env:
        env.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        env.setenv("ANKIMON_USER_PATH", str(root))
        from harness.bootstrap import bootstrap

        bootstrap()
        from Ankimon.pyobj import database_manager

        yield database_manager


@pytest.fixture
def repair_env(tmp_path):
    with database_module(tmp_path) as module, closing(module.AnkimonDB()) as db:
        db.set_config_value("trainer.cash", 100)
        db.save_item(1, "potion", 7)
        yield module, db


def persisted_cash(path):
    assert path.is_file(), "Reading the result must not create a new database"
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        row = conn.execute(
            "SELECT value FROM config WHERE key='trainer.cash'"
        ).fetchone()
        return json.loads(row[0])


@pytest.fixture
def use_connection_type(repair_env, monkeypatch):
    """Substitute only the SQLite connections used by managed operations."""
    module, db = repair_env
    real_connect = sqlite3.connect

    def install(connection_type):
        db.close()

        def connect(*args, **kwargs):
            if not db._is_repairing:
                kwargs["factory"] = connection_type
            return real_connect(*args, **kwargs)

        monkeypatch.setattr(module.sqlite3, "connect", connect)

    return install


@pytest.mark.parametrize("persistent", [False, True])
def test_get_pokemon_count_releases_failed_cursor_for_repair(
    repair_env, monkeypatch, persistent
):
    module, db = repair_env
    db.save_pokemon({"individual_id": "test", "name": "pikachu", "id": 25})
    original_execute = module.CursorWrapper.execute
    attempts = 0

    def fail_count(cursor, query, parameters=()):
        nonlocal attempts
        if query == "SELECT COUNT(*) FROM captured_pokemon":
            attempts += 1
            if attempts == 1 or persistent:
                raise sqlite3.DatabaseError("database disk image is malformed")
        return original_execute(cursor, query, parameters)

    monkeypatch.setattr(module.CursorWrapper, "execute", fail_count)
    if persistent:
        with pytest.raises(sqlite3.DatabaseError, match="malformed") as failure:
            db.get_pokemon_count()
        # While pytest retains the failed cursor in the retry's traceback,
        # subsequent repair or shutdown must still be able to drain its lease.
        assert failure.traceback
        assert db.close()
    else:
        assert db.get_pokemon_count() == 1
    assert attempts == 2
    assert persisted_cash(db.db_path.with_suffix(".db.corrupt_backup")) == 100


@pytest.mark.parametrize("persistent", [False, True])
def test_connection_execute_retries_corruption_once(
    repair_env, use_connection_type, persistent
):
    _, db = repair_env
    db.save_pokemon({"individual_id": "test", "name": "pikachu", "id": 25})
    attempts = []

    class FailCount(sqlite3.Connection):
        def execute(self, query, *args):
            if query == "SELECT COUNT(*) FROM captured_pokemon":
                attempts.append(query)
                if len(attempts) == 1 or persistent:
                    error = sqlite3.DatabaseError("simulated corrupt index")
                    error.sqlite_errorcode = 11 | (3 << 8)
                    raise error
            return super().execute(query, *args)

    use_connection_type(FailCount)
    if persistent:
        with pytest.raises(sqlite3.DatabaseError, match="corrupt index") as failure:
            db._get_connection().execute("SELECT COUNT(*) FROM captured_pokemon")
        assert failure.traceback and db.close()
    else:
        with db._get_connection().execute(
            "SELECT COUNT(*) FROM captured_pokemon"
        ) as cursor:
            assert cursor.fetchone()[0] == 1
    assert len(attempts) == 2
    assert persisted_cash(db.db_path.with_suffix(".db.corrupt_backup")) == 100


def test_stale_cursor_operation_only_reconnects_to_the_original_profile(repair_env):
    _, db = repair_env
    raw_closed = db._get_connection()
    raw_closed._conn.close()
    with raw_closed.execute("SELECT 1") as cursor:
        assert cursor.fetchone()[0] == 1
    old_profile = db._get_connection()
    db.switch_database("other.db")
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        old_profile.execute("INSERT INTO badges VALUES ('stale', 'true')")
    assert db.get_badge("stale") is None


def test_rollback_corruption_keeps_the_original_transaction_error(
    repair_env, use_connection_type
):
    _, db = repair_env

    class DeadRollback(sqlite3.Connection):
        def rollback(self):
            self.close()
            raise sqlite3.DatabaseError("database disk image is malformed")

    use_connection_type(DeadRollback)
    with pytest.raises(ValueError, match="cancel badge"):
        with db._get_connection() as conn:
            conn.execute("INSERT INTO badges VALUES ('42', 'true')")
            raise ValueError("cancel badge")
    assert db.db_path.with_suffix(".db.corrupt_backup").is_file()
    assert db.get_badge("42") is None


def test_get_pokemon_defers_repair_until_its_callers_lease_ends(
    repair_env, monkeypatch
):
    module, db = repair_env
    db.save_pokemon({"individual_id": "test", "name": "pikachu", "id": 25})
    original_execute = module.CursorWrapper.execute

    def fail_lookup(cursor, query, parameters=()):
        if parameters == ("test",):
            raise sqlite3.DatabaseError("database disk image is malformed")
        return original_execute(cursor, query, parameters)

    backup = db.db_path.with_suffix(".db.corrupt_backup")
    with monkeypatch.context() as patch:
        patch.setattr(module.CursorWrapper, "execute", fail_lookup)
        with db.lease_connection():
            with pytest.raises(sqlite3.DatabaseError, match="malformed"):
                db.get_pokemon("test")
            assert not backup.exists()
    assert backup.is_file()
    assert db.get_pokemon("test")["id"] == 25


@pytest.mark.parametrize("hold_cursor", [False, True])
def test_save_badge_repairs_failed_commit_after_the_last_cursor_closes(
    repair_env, use_connection_type, hold_cursor
):
    _, db = repair_env

    class BadCommit(sqlite3.Connection):
        def commit(self):
            raise sqlite3.DatabaseError("database disk image is malformed")

    use_connection_type(BadCommit)
    conn = db._get_connection()
    cursor = conn.cursor() if hold_cursor else None
    backup = db.db_path.with_suffix(".db.corrupt_backup")
    try:
        with pytest.raises(sqlite3.DatabaseError, match="malformed"):
            db.save_badge("42", {"achieved": "true"})
        if hold_cursor:
            assert not conn.in_transaction
            assert not backup.exists()
    finally:
        if cursor:
            cursor.close()
    assert backup.is_file()
    assert db.get_badge("42") is None


class CorruptBadgeId:
    """Inject an extended SQLITE_CORRUPT result while SQLite binds this value."""

    def __conform__(self, protocol):
        error = sqlite3.DatabaseError("simulated corrupt index")
        error.sqlite_errorcode = 11 | (3 << 8)  # SQLITE_CORRUPT_INDEX
        raise error


def test_bad_json_is_a_statement_error_and_preserves_the_transaction(repair_env):
    _, db = repair_env
    with db._get_connection() as conn:
        conn.execute("INSERT INTO badges VALUES ('42', 'true')")
        with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
            db.execute("SELECT json_extract(?, '$.field')", ("{",))
    assert db.get_badge("42")["achieved"] == "true"
    assert not db.db_path.with_suffix(".db.corrupt_backup").exists()


def test_nested_transaction_repairs_after_rollback_if_statement_error_was_caught(
    repair_env,
):
    _, db = repair_env
    conn = db._get_connection()
    backup = db.db_path.with_suffix(".db.corrupt_backup")
    with pytest.raises(sqlite3.DatabaseError, match="corrupt index"):
        with conn:
            conn.execute("INSERT INTO badges VALUES ('42', 'true')")
            with conn:
                with pytest.raises(sqlite3.DatabaseError, match="corrupt index"):
                    conn.execute(
                        "INSERT INTO badges VALUES (?, 'true')", (CorruptBadgeId(),)
                    )
            assert not backup.exists()
    assert backup.is_file()
    assert db.get_badge("42") is None


@pytest.mark.parametrize("batch", [False, True])
def test_repair_does_not_replay_a_partial_write(repair_env, batch):
    _, db = repair_env
    conn = db._get_connection()
    if batch:
        # A one-shot iterator can be partway through even with no open transaction.
        conn._conn.isolation_level = None
        with pytest.raises(sqlite3.DatabaseError, match="corrupt index"):
            conn.executemany(
                "INSERT INTO badges VALUES (?, 'true')",
                iter([("42",), (CorruptBadgeId(),), ("43",)]),
            )
        assert db.get_badge("42")["achieved"] == "true"
        assert db.get_badge("43") is None
    else:
        conn.execute("INSERT INTO badges VALUES ('42', 'true')")
        assert conn.in_transaction
        with pytest.raises(sqlite3.DatabaseError, match="corrupt index"):
            conn.execute("INSERT INTO badges VALUES (?, 'true')", (CorruptBadgeId(),))
        assert db.get_badge("42") is None
    assert db.db_path.with_suffix(".db.corrupt_backup").is_file()
    assert db.get_badge("bad") is None


def test_repair_blocks_writer_from_snapshot_through_publication(
    repair_env, monkeypatch
):
    module, db = repair_env
    dumped = threading.Event()
    resume = threading.Event()
    write_started = threading.Event()
    write_finished = threading.Event()

    class PausedDump(sqlite3.Connection):
        def iterdump(self):
            yield from super().iterdump()
            dumped.set()
            assert resume.wait(5)

    monkeypatch.setattr(
        module.sqlite3, "connect", partial(sqlite3.connect, factory=PausedDump)
    )

    def write():
        write_started.set()
        db.set_config_value("trainer.cash", 9876)
        write_finished.set()

    with ThreadPoolExecutor(2) as pool:
        repairing = pool.submit(db.repair_database)
        try:
            assert dumped.wait(5)
            writing = pool.submit(write)
            assert write_started.wait(5)
            assert not write_finished.wait(0.1), "A write escaped the repair barrier"
        finally:
            resume.set()
        repairing.result(timeout=5)
        writing.result(timeout=5)
    assert persisted_cash(db.db_path) == 9876
    assert persisted_cash(db.db_path.with_suffix(".db.corrupt_backup")) == 100
    assert db.get_item("potion")["quantity"] == 7


def test_repair_waits_for_committed_leased_writer_before_dump(repair_env, monkeypatch):
    module, db = repair_env
    draining = threading.Event()
    original_close = db._close_locked
    monkeypatch.setattr(module, "_is_main_thread", lambda: False)

    def close(wait_seconds):
        draining.set()
        return original_close(wait_seconds)

    monkeypatch.setattr(db, "_close_locked", close)
    with ThreadPoolExecutor(1) as pool:
        with db.lease_connection() as conn:
            conn.execute(
                "UPDATE config SET value='9876' WHERE key='trainer.cash'"
            ).close()
            repair = pool.submit(db.repair_database)
            assert draining.wait(5)
            conn.commit()
        repair.result(timeout=5)
    assert persisted_cash(db.db_path) == 9876
    assert persisted_cash(db.db_path.with_suffix(".db.corrupt_backup")) == 9876


def test_repair_closes_stale_handles_and_preserves_wal_commits(repair_env):
    _, db = repair_env
    db.close()
    db._wal = True
    stale = db._get_connection()
    db.set_config_value("trainer.cash", 4321)
    assert Path(str(db.db_path) + "-wal").is_file()
    db.repair_database()
    assert stale._closed
    assert persisted_cash(db.db_path) == 4321
    assert persisted_cash(db.db_path.with_suffix(".db.corrupt_backup")) == 4321
    with stale.execute("SELECT value FROM config WHERE key='trainer.cash'") as cursor:
        assert json.loads(cursor.fetchone()[0]) == 4321


def test_repair_with_an_outstanding_cursor_aborts_without_taking_a_snapshot(repair_env):
    _, db = repair_env
    original = db.db_path.read_bytes()
    with db._get_connection().cursor() as cursor:
        cursor.execute("SELECT 1")
        with pytest.raises(RuntimeError, match="active operations did not finish"):
            db.repair_database()
        assert cursor.fetchone()[0] == 1
    assert db.db_path.read_bytes() == original
    assert list(db.db_path.parent.glob("ankimon.db.*")) == []
    assert not db._is_repairing
    db.repair_database()
    assert persisted_cash(db.db_path) == 100


def test_repair_refuses_an_external_wal_snapshot(repair_env):
    _, db = repair_env
    db.close()
    db._wal = True
    db.set_config_value("trainer.cash", 111)
    with closing(sqlite3.connect(db.db_path)) as reader:
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM config").fetchall()
        db.set_config_value("trainer.cash", 9876)
        start = time.monotonic()
        with pytest.raises(RuntimeError, match="checkpoint|journals remain"):
            db.repair_database()
        assert time.monotonic() - start < 2, "WAL checkpoint waited under the GUI lock"
        assert persisted_cash(db.db_path) == 9876
    db.repair_database()
    assert persisted_cash(db.db_path) == 9876


def test_repeated_publication_failures_preserve_one_copy_of_each_save(
    repair_env, monkeypatch
):
    module, db = repair_env
    active = db.db_path
    real_replace = Path.replace

    def fail_publish(source, target):
        if target == active:
            raise PermissionError("cannot replace active save")
        return real_replace(source, target)

    def fail_and_inventory():
        with pytest.raises(PermissionError, match="cannot replace active save"):
            db.repair_database()
        return {path: path.read_bytes() for path in active.parent.glob("ankimon.db.*")}

    monkeypatch.setattr(Path, "replace", fail_publish)
    first = fail_and_inventory()
    assert len(first) == 2
    assert fail_and_inventory() == first
    db.close()
    # A fresh manager has only the files left by the previous session.
    db = module.AnkimonDB(db_path=active)
    try:
        assert fail_and_inventory() == first
        db.set_config_value("trainer.cash", 222)
        both = fail_and_inventory()
        assert len(both) == 4
        assert first.items() <= both.items()
        assert fail_and_inventory() == both
        monkeypatch.undo()
        db.repair_database()
        assert persisted_cash(active) == 222
        assert {
            path: path.read_bytes() for path in active.parent.glob("ankimon.db.*")
        } == both
    finally:
        db.close()


@pytest.mark.parametrize("can_sync", [True, False])
def test_protected_matching_backup_never_blocks_repair(
    repair_env, monkeypatch, can_sync
):
    _, db = repair_env
    db.close()
    active = db.db_path
    prior = active.with_suffix(".db.corrupt_backup")
    prior.write_bytes(active.read_bytes())
    prior.chmod(stat.S_IMODE(active.stat().st_mode))
    original = prior.stat()
    real_replace, real_fsync = Path.replace, os.fsync

    def sync(fd):
        if not can_sync and os.path.samestat(original, os.fstat(fd)):
            raise PermissionError("cannot sync old backup")
        return real_fsync(fd)

    def replace(path, target):
        if target == prior:
            pytest.fail("must not replace the protected prior recovery file")
        if target == active and block_install:
            raise PermissionError("active save is busy")
        return real_replace(path, target)

    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(Path, "replace", replace)
    # A real read handle also denies replacement on Windows. Exercise a retry
    # while the unusable candidate remains beside the fresh durable backup.
    with prior.open("rb"):
        block_install = True
        with pytest.raises(PermissionError, match="active save is busy"):
            db.repair_database()
        backups = set(active.parent.glob(active.name + ".corrupt_backup*"))
        assert len(backups) == (1 if can_sync else 2)
        block_install = False
        db.repair_database()
        assert set(active.parent.glob(active.name + ".corrupt_backup*")) == backups
    assert os.path.samestat(prior.stat(), original)
    assert persisted_cash(active) == persisted_cash(prior) == 100


def test_repair_copy_comparison_skips_links_and_distinct_files(repair_env, tmp_path):
    module, db = repair_env
    source = db.db_path
    try:
        (tmp_path / "copy-link").symlink_to(source)
    except OSError:
        pytest.skip("requires local symlink support")
    (tmp_path / "copy-different").write_bytes(bytes(source.stat().st_size))
    assert module._matching_repair_copy(source, "copy-*") is None
    valid = tmp_path / "copy-valid"
    valid.write_bytes(source.read_bytes())
    assert module._matching_repair_copy(source, "copy-*") == valid


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX file permissions")
@pytest.mark.parametrize(
    "source_mode, different_group, expected_mode",
    [(0o640, False, 0o640), (0o640, True, 0o600), (0o400, False, 0o400)],
)
def test_repair_files_start_private_and_preserve_original_mode(
    repair_env, monkeypatch, source_mode, different_group, expected_mode
):
    _, db = repair_env
    db.close()
    source = db.db_path
    source.chmod(source_mode)
    original_stat, original_touch = Path.stat, Path.touch
    created = []

    def touch(path, *args, **kwargs):
        original_touch(path, *args, **kwargs)
        created.append(path)
        assert stat.S_IMODE(path.stat().st_mode) == 0o600

    def source_group(path, *args, **kwargs):
        info = original_stat(path, *args, **kwargs)
        if path == source and different_group:
            fields = list(info)
            fields[stat.ST_GID] += 1
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(Path, "touch", touch)
    monkeypatch.setattr(Path, "stat", source_group)
    previous_umask = os.umask(0)
    try:
        db.repair_database()
        assert len(created) == 2
        for path in (source, source.with_suffix(".db.corrupt_backup")):
            assert stat.S_IMODE(path.stat().st_mode) == expected_mode
            assert persisted_cash(path) == 100
    finally:
        os.umask(previous_umask)
        source.chmod(0o600)


@pytest.mark.skipif(os.name != "nt", reason="requires a real Windows sharing violation")
@pytest.mark.parametrize("release_handle", [True, False])
def test_windows_scanner_handle_retries_or_preserves_repair(
    repair_env, monkeypatch, release_handle
):
    _, db = repair_env
    import Ankimon.save_import as filesystem

    # Python's Windows file handle does not grant FILE_SHARE_DELETE. The OS,
    # not an injected exception, must refuse replacement until it is closed.
    handle = db.db_path.open("rb")
    real_replace = os.replace
    failures = []

    def replace(source, target):
        try:
            return real_replace(source, target)
        except OSError as error:
            if Path(target) == db.db_path:
                failures.append(error)
                if release_handle:
                    handle.close()
            raise

    monkeypatch.setattr(os, "replace", replace)
    try:
        if release_handle:
            db.repair_database()
        else:
            with pytest.raises(OSError):
                db.repair_database()
            assert list(db.db_path.parent.glob("*.repair-*.tmp"))
        assert failures and filesystem._is_file_lock_error(failures[0])
        assert persisted_cash(db.db_path) == 100
        assert persisted_cash(db.db_path.with_suffix(".db.corrupt_backup")) == 100
    finally:
        handle.close()


@pytest.mark.parametrize(
    "operation, fail_on",
    [
        ("copyfile", 1),
        ("chmod", 1),
        ("chmod", 2),
        ("_fsync_file", 1),
        ("_fsync_file", 2),
        ("replace", 1),
        ("replace", 2),
        ("_fsync_directory", 1),
        ("_fsync_directory", 2),
    ],
)
def test_repair_failure_preserves_active_and_previous_backup(
    repair_env, monkeypatch, operation, fail_on
):
    module, db = repair_env
    import Ankimon.save_import as filesystem

    active = db.db_path
    old_backup = active.with_suffix(".db.corrupt_backup")
    old_backup.write_bytes(b"previous recovery artifact")
    active.chmod(0o600)
    old_backup.chmod(0o600)
    owner = {"copyfile": module.shutil, "chmod": Path, "replace": Path}.get(
        operation, filesystem
    )
    original = getattr(owner, operation)
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == fail_on:
            raise OSError("injected repair failure")
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(owner, operation, fail)
        with pytest.raises(OSError, match="injected repair failure"):
            db.repair_database()
    assert persisted_cash(active) == 100
    if os.name == "posix":
        for path in active.parent.glob("ankimon.db*"):
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
    retained = {path: path.read_bytes() for path in active.parent.glob("*.tmp")}
    db.repair_database()
    assert persisted_cash(active) == 100
    assert old_backup.read_bytes() == b"previous recovery artifact"
    assert all(path.read_bytes() == content for path, content in retained.items())


def test_repair_rejects_incomplete_backup(repair_env, monkeypatch):
    module, db = repair_env
    original = db.db_path.read_bytes()
    monkeypatch.setattr(
        module.shutil, "copyfile", lambda src, dst: dst.write_bytes(b"partial")
    )
    with pytest.raises(RuntimeError, match="backup verification failed"):
        db.repair_database()
    assert db.db_path.read_bytes() == original
    assert not list(db.db_path.parent.glob("*.corrupt_backup*"))


@pytest.mark.parametrize(
    "artifact", [".tmp", ".corrupt_backup", ".corrupt_backup-old", ".repair-old.tmp"]
)
def test_missing_active_with_legacy_repair_artifacts_never_creates_blank_save(
    repair_env, artifact
):
    module, db = repair_env
    db.close()
    recovery = Path(str(db.db_path) + artifact)
    db.db_path.replace(recovery)
    original = recovery.read_bytes()
    with pytest.raises(RuntimeError, match="interrupted repair") as error:
        module.AnkimonDB(db_path=db.db_path)
    assert str(recovery) in str(error.value)
    assert not db.db_path.exists()
    assert recovery.read_bytes() == original


def _interrupt_repair(active, boundary):
    original_replace = Path.replace

    def crash_at_boundary(path, target):
        stage = "publish" if target == active else "backup"
        if boundary == "before_" + stage:
            os._exit(77)
        result = original_replace(path, target)
        if boundary == "after_" + stage:
            os._exit(77)
        return result

    with (
        database_module(active.parent) as module,
        patch.object(Path, "replace", crash_at_boundary),
    ):
        module.AnkimonDB(db_path=active).repair_database()


@pytest.mark.parametrize(
    "boundary", ["before_backup", "after_backup", "before_publish", "after_publish"]
)
def test_process_exit_at_repair_publication_keeps_a_populated_save(
    repair_env, boundary
):
    module, db = repair_env
    active = db.db_path
    db.close()
    active.chmod(0o600)
    process = multiprocessing.get_context("spawn").Process(
        target=_interrupt_repair, args=(active, boundary)
    )
    process.start()
    try:
        process.join(20)
        assert process.exitcode == 77
    finally:
        if process.is_alive():
            process.kill()
            process.join()
    if os.name == "posix":
        assert all(
            stat.S_IMODE(path.stat().st_mode) == 0o600
            for path in active.parent.glob("ankimon.db*")
        )
    assert persisted_cash(active) == 100
    with closing(module.AnkimonDB(db_path=active)) as reopened:
        assert reopened.get_item("potion")["quantity"] == 7
