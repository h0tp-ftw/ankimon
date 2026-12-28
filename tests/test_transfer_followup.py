"""Real-file regressions for the follow-up safety review of #797."""

import json
import os
import re
import sqlite3
import urllib.parse
import zipfile
from pathlib import Path
from concurrent.futures import Future
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.usefixtures("save_transfer_host")

from test_save_transfer import _make_save, _Logger, st, _protected
from test_save_transfer_safety import transfer


@pytest.mark.parametrize("failure", [None, "redaction", "publication"])
def test_export_never_places_secrets_in_destination(
    transfer, tmp_path, monkeypatch, failure
):
    secret = b"synthetic-secret-destination-observer"
    with sqlite3.connect(transfer.active) as conn:
        conn.execute(
            "INSERT INTO config VALUES ('leaderboard.api_key', ?)", (secret.decode(),)
        )
    destination = tmp_path / "shared"
    destination.mkdir()
    exported = destination / "portable.db"
    monkeypatch.setattr(
        st.QFileDialog, "getSaveFileName", lambda *a, **k: (str(exported), "")
    )
    observed = []

    def observe():
        for path in destination.iterdir():
            if path.is_file():
                observed.append(path.read_bytes())

    backup, redact, replace = st._sqlite_backup, st._strip_local_secrets, os.replace

    def snapshot(*args, **kwargs):
        backup(*args, **kwargs)
        observe()

    def sanitise(path):
        observe()
        if failure == "redaction":
            raise OSError("injected redaction failure")
        redact(path)
        observe()

    def publish(src, dst):
        observe()
        if failure == "publication" and Path(dst) == exported:
            raise OSError("injected publication failure")
        replace(src, dst)
        observe()

    monkeypatch.setattr(st, "_sqlite_backup", snapshot)
    monkeypatch.setattr(st, "_strip_local_secrets", sanitise)
    monkeypatch.setattr(st.os, "replace", publish)
    assert st.export_save() is (failure is None)
    assert all(secret not in content for content in observed)
    assert secret in transfer.active.read_bytes()
    assert list(destination.iterdir()) == ([exported] if failure is None else [])


def test_export_statistics_describe_snapshot_after_picker(
    transfer, tmp_path, monkeypatch
):
    dest = tmp_path / "export.db"

    def picker(*args):
        with sqlite3.connect(transfer.active) as conn:
            conn.execute(
                "INSERT INTO captured_pokemon VALUES ('during-picker', 0, '{}')"
            )
        return str(dest), ""

    monkeypatch.setattr(st.QFileDialog, "getSaveFileName", picker)
    assert st.export_save()
    assert st.get_db_stats(dest)["pokemon"] == 4
    assert "Pokemon: 4" in st.showInfo.call_args.args[0]


@pytest.mark.parametrize("change", ["replace", "delete"])
def test_both_bare_saves_are_guarded_until_worker_captures_them(
    transfer, tmp_path, monkeypatch, change
):
    media = tmp_path / "collection.media"
    media.mkdir()
    for name in ("ankimon.db", "ankimonDEV.db"):
        _make_save(media / name, pokemon=10, name=name)
    monkeypatch.setattr(st, "_media_dir", lambda: media)
    monkeypatch.setattr(st, "_migration_done", lambda: False)
    monkeypatch.setattr(st, "_MIGRATION_SCAN_STATE", {"running": False, "rerun": False})
    pm = SimpleNamespace(
        profileFolder=lambda: str(tmp_path), media_syncing_enabled=lambda: True
    )
    monkeypatch.setattr(st.mw, "pm", pm)
    work = []
    monkeypatch.setattr(
        st.mw.taskman,
        "run_in_background",
        lambda scan, done, **kw: work.append((scan, done)),
    )
    st.start_media_migration(None, _Logger())
    assert pm.media_syncing_enabled() is False
    assert _protected(media) == []
    assert len(work) == 1
    scan, done = work[0]
    future = Future()
    future.set_result(scan())
    assert pm.media_syncing_enabled() is False
    done(future)
    assert pm.media_syncing_enabled() is True
    for name in ("ankimon.db", "ankimonDEV.db"):
        (media / name).unlink()
        if change == "replace":
            _make_save(media / name, pokemon=1)
        copies = _protected(media, name)
        assert any(st.get_db_stats(path)["pokemon"] == 10 for path in copies)
    assert len(work) == 1


def test_verified_recovery_copies_stay_outside_anki_media_sync(transfer, tmp_path):
    media = tmp_path / "collection.media"
    media.mkdir()
    source = _make_save(media / "ankimon.db", pokemon=7)
    with sqlite3.connect(source) as conn:
        conn.execute(
            "INSERT INTO config VALUES ('leaderboard.api_key', 'local-private-key')"
        )

    result = st._protect_bare_saves(media)

    protected = result["protected"][source]
    assert protected.parent == st._recovery_store(media)
    assert protected.parent != media
    assert not list(media.glob("_ankimon_save_*.db"))
    with sqlite3.connect(protected) as conn:
        assert (
            conn.execute(
                "SELECT value FROM config WHERE key='leaderboard.api_key'"
            ).fetchone()[0]
            == "local-private-key"
        )


def test_media_preservation_captures_wal(transfer, tmp_path):
    media = tmp_path / "collection.media"
    media.mkdir()
    source = _make_save(media / "ankimon.db", pokemon=3)
    writer = sqlite3.connect(source)
    try:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        with writer:
            writer.execute("INSERT INTO captured_pokemon VALUES ('wal-only', 0, '{}')")
        protected = st._preserve(source, media, source.name, [], [], [])
        assert protected is not None
        assert st.get_db_stats(protected)["pokemon"] == 4
    finally:
        writer.close()


def test_existing_digest_copy_must_verify_before_being_reported_protected(
    transfer, tmp_path
):
    media = tmp_path / "collection.media"
    media.mkdir()
    source = _make_save(media / "ankimon.db", pokemon=17)
    snapshot = tmp_path / "copied.db"
    st._sqlite_backup(source, snapshot)
    recovery = st._recovery_store(media, create=True)
    existing = recovery / st._protected_copy_name(
        source.name, st._content_digest(snapshot)
    )
    existing.write_bytes(b"damaged existing save")

    protection = st._protect_bare_saves(media)

    numbered = existing.with_name(f"{existing.stem}-1.db")
    assert protection["protected"] == {source: numbered}
    assert protection["unprotected"] == []
    assert st.get_db_stats(numbered)["pokemon"] == 17
    assert existing.read_bytes() == b"damaged existing save"


def test_locked_media_archive_is_never_claimed_verified(
    transfer, tmp_path, monkeypatch
):
    media = tmp_path / "collection.media"
    media.mkdir()
    source = _make_save(media / "ankimon.db", pokemon=17)
    original = source.read_bytes()
    writer = sqlite3.connect(source)
    writer.execute("BEGIN EXCLUSIVE")
    try:
        monkeypatch.setattr(st, "MIGRATION_PROBE_TIMEOUT", 0.01)
        result = st._protect_bare_saves(media)
        assert result["protected"] == {}
        assert result["unprotected"] == [source]
        assert len(result["archives"]) == 1
        assert result["archives"][0].parent == st._recovery_store(media)
        assert not list(media.glob("_ankimon_unverified_*.zip"))
        with zipfile.ZipFile(result["archives"][0]) as archive:
            assert archive.read("ankimon.db") == original
        monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
        st._report_protection(result, _Logger())
        assert "unverified" in st.showWarning.call_args.args[0]
    finally:
        writer.rollback()
        writer.close()


def test_damaged_existing_raw_archive_is_not_reported_as_a_retained_copy(
    transfer, tmp_path, monkeypatch
):
    media = tmp_path / "collection.media"
    media.mkdir()
    source = _make_save(media / "ankimon.db", pokemon=17)
    original = source.read_bytes()
    writer = sqlite3.connect(source)
    writer.execute("BEGIN EXCLUSIVE")
    monkeypatch.setattr(st, "MIGRATION_PROBE_TIMEOUT", 0.01)
    try:
        first = st._protect_bare_saves(media)
        damaged = first["archives"][0]
        damaged.write_bytes(b"damaged archive")

        retried = st._protect_bare_saves(media)

        assert len(retried["archives"]) == 1
        assert retried["archives"][0] != damaged
        assert damaged.read_bytes() == b"damaged archive"
        with zipfile.ZipFile(retried["archives"][0]) as archive:
            assert archive.read("ankimon.db") == original
    finally:
        writer.rollback()
        writer.close()


@pytest.mark.skipif(os.name == "nt", reason="POSIX unreadable-file reproduction")
@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root bypasses the mode bits this test relies on",
)
def test_uncaptured_original_pauses_only_its_profile_and_successful_retry_restores_sync(
    transfer,
    tmp_path,
    monkeypatch,
):
    profiles = [tmp_path / "profile-a", tmp_path / "profile-b"]
    for path in profiles:
        (path / "collection.media").mkdir(parents=True)
    active_profile = [profiles[0]]
    preferences = {"syncMedia": True, "autoSync": True}
    pm = SimpleNamespace(
        profile=preferences,
        profileFolder=lambda: str(active_profile[0]),
        media_syncing_enabled=lambda: preferences["syncMedia"],
    )
    monkeypatch.setattr(st.mw, "pm", pm)
    monkeypatch.setattr(st, "_migration_done", lambda: False)
    monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
    monkeypatch.setattr(st, "_MIGRATION_SCAN_STATE", {"running": False, "rerun": False})
    callbacks = []
    monkeypatch.setattr(
        st.mw.taskman,
        "run_in_background",
        lambda scan, done, **kw: callbacks.append((scan, done)),
    )
    source = _make_save(profiles[0] / "collection.media" / "ankimon.db", pokemon=17)
    original_mode = source.stat().st_mode
    source.chmod(0)
    try:
        st.start_media_migration(None, _Logger())
        assert pm.media_syncing_enabled() is False
        guarded_method = pm.media_syncing_enabled
        assert preferences == {"syncMedia": True, "autoSync": True}
        active_profile[0] = profiles[1]
        assert pm.media_syncing_enabled() is True
        active_profile[0] = profiles[0]
        assert pm.media_syncing_enabled() is False

        scan, done = callbacks.pop(0)
        failed = Future()
        failed.set_result(scan())
        done(failed)
        assert pm.media_syncing_enabled() is False
        assert any(
            "Media sync is paused" in call.args[0]
            for call in st.showWarning.call_args_list
        )
    finally:
        source.chmod(original_mode)

    st.start_media_migration(None, _Logger())
    assert pm.media_syncing_enabled is guarded_method
    assert pm.media_syncing_enabled() is False
    scan, done = callbacks.pop(0)
    recovered = Future()
    recovered.set_result(scan())
    done(recovered)
    assert pm.media_syncing_enabled() is True
    assert preferences.pop(st._CAPTURED_FLAG)
    assert preferences == {"syncMedia": True, "autoSync": True}
    preferences["syncMedia"] = False
    assert pm.media_syncing_enabled() is False


def test_dispatch_failure_guards_files_without_running_scan(
    transfer, tmp_path, monkeypatch
):
    media = tmp_path / "collection.media"
    media.mkdir()
    _make_save(media / "ankimon.db", pokemon=17)
    monkeypatch.setattr(st, "_media_dir", lambda: media)
    monkeypatch.setattr(st, "_migration_done", lambda: False)
    monkeypatch.setattr(st, "_MIGRATION_SCAN_STATE", {"running": False, "rerun": False})

    def refused(*args, **kwargs):
        raise RuntimeError("executor stopped")

    def forbidden(*args, **kwargs):
        pytest.fail("comparison ran on GUI thread")

    monkeypatch.setattr(st.mw.taskman, "run_in_background", refused)
    monkeypatch.setattr(st, "_migration_scan", forbidden)
    st.start_media_migration(None, _Logger())
    assert st.get_db_stats(media / "ankimon.db")["pokemon"] == 17
    assert _protected(media) == []
    assert media in st.mw.pm._ankimon_media_protection_guard["blocked"]
    assert "retried" in st.showWarning.call_args.args[0]


@pytest.mark.parametrize("shutdown", ["keep_editing", "exception", "sync"])
def test_import_keeps_old_runtime_on_original_database(transfer, monkeypatch, shutdown):
    def queued_old_write(*args):
        with sqlite3.connect(transfer.active) as conn:
            conn.execute(
                "UPDATE config SET value='Old runtime' WHERE key='trainer.name'"
            )

    monkeypatch.setattr(st, "showInfo", queued_old_write)

    def close(**kwargs):
        if shutdown == "exception":
            raise RuntimeError("shutdown failed")
        if shutdown == "sync":
            with sqlite3.connect(transfer.active) as conn:
                conn.execute(
                    "INSERT INTO captured_pokemon VALUES ('shutdown-sync', 0, '{}')"
                )
        # Keep Editing never invokes Anki's completion callback.

    monkeypatch.setattr(st, "close_anki", close)
    st.import_save()
    assert st.get_db_stats(transfer.active)["pokemon"] == (
        4 if shutdown == "sync" else 3
    )
    assert st.get_db_stats(transfer.active)["trainer_name"] == "Old runtime"
    from Ankimon.save_import import pending_import_info

    pending = pending_import_info(transfer.active)
    assert pending is not None
    assert st.get_db_stats(pending["pending_path"])["pokemon"] == 42
    assert st.get_db_stats(pending["pending_path"])["trainer_name"] == "Offered"


def test_import_without_config_cannot_resurrect_legacy_local_credentials(
    transfer, tmp_path, monkeypatch
):
    from Ankimon.pyobj import settings as settings_module
    from Ankimon.pyobj.ankimon_sync import AnkimonDataSync
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.services import services

    transfer.incoming.unlink()
    incoming_db = AnkimonDB(_Logger(), db_path=transfer.incoming)
    incoming_db.close()
    with sqlite3.connect(transfer.incoming) as conn:
        conn.execute("DROP TABLE config")
    (tmp_path / "config.obf").write_text(
        AnkimonDataSync()._obfuscate_data(
            {
                "leaderboard.username": "LegacyLocalAccount",
                "leaderboard.api_key": "synthetic-legacy-local-api-key",
            }
        )
    )
    monkeypatch.setattr(settings_module, "user_path", tmp_path)

    assert st.import_save()
    imported_db = AnkimonDB(_Logger(), db_path=transfer.active)
    monkeypatch.setattr(services, "db", imported_db)
    try:
        loaded = settings_module.Settings()
        assert loaded.get("leaderboard.username") == ""
        assert loaded.get("leaderboard.api_key") == ""
    finally:
        imported_db.close()


@pytest.mark.parametrize("outcome", ["staged", "already_pending"])
def test_an_armed_import_is_never_reported_as_aborted_when_qt_fails(
    transfer, monkeypatch, outcome
):
    """Losing the notice must not turn a published import into "nothing changed".

    Both of these branches exist to say an import IS coming. They reach Qt
    through mw.app.activeWindow() from a shutdown-adjacent stack, so the call
    can raise -- and unguarded it lands in import_save's generic handler, which
    tells the user nothing was replaced while the save is armed to install.
    """
    from Ankimon import save_import as importer

    error = (
        importer.ImportStagedError(
            "injected durability failure", token="injected-token"
        )
        if outcome == "staged"
        else importer.ImportAlreadyPendingError("an import is already staged")
    )

    def refuse(*args, **kwargs):
        raise error

    monkeypatch.setattr(importer, "stage_import", refuse)

    shown = []

    def torn_down_qt(message):
        shown.append(message)
        if len(shown) == 1:
            raise RuntimeError("wrapped C/C++ object of type AnkiQt has been deleted")

    monkeypatch.setattr(st, "showWarning", torn_down_qt)

    assert st.import_save() is True
    assert len(shown) == 1, f"a second message followed the lost notice: {shown[1:]}"
    assert "pending" in shown[0].lower()
    assert "aborted" not in shown[0].lower()


def _install_without_cleanup(transfer):
    """The state a failed post-install cleanup leaves: installed, record kept."""
    import shutil

    from Ankimon.save_import import stage_import

    staged = stage_import(transfer.incoming, transfer.active)
    shutil.copyfile(staged["pending_path"], transfer.active)
    return staged


def test_cancelling_a_record_for_an_installed_import_does_not_claim_nothing_changed(
    transfer, monkeypatch
):
    """The save IS the imported one here, so "unchanged" is the opposite of true."""
    from Ankimon.save_import import pending_import_info

    _install_without_cleanup(transfer)
    shown = []
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()

    assert pending_import_info(transfer.active) is None
    assert len(shown) == 1
    assert "already installed" in shown[0].lower()
    assert "unchanged" not in shown[0].lower()


@pytest.mark.parametrize("kept", [True, False])
def test_cancel_points_at_a_recovery_copy_only_when_one_exists(
    transfer, monkeypatch, kept
):
    """An install into a save that no longer existed replaced nothing and kept nothing."""
    import shutil

    staged = _install_without_cleanup(transfer)
    if kept:
        staged["recovery_path"].parent.mkdir(parents=True)
        shutil.copyfile(transfer.incoming, staged["recovery_path"])
    shown = []
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()

    assert len(shown) == 1
    assert "ALREADY installed" in shown[0]
    assert ("Browse Pre-import Recovery Saves" in shown[0]) is kept
    assert ("No pre-import recovery copy exists" in shown[0]) is not kept


def test_a_second_import_is_not_told_the_installed_one_is_still_coming(
    transfer, monkeypatch
):
    """ "Will install at the next restart" describes a replacement already made."""
    _install_without_cleanup(transfer)
    shown = []
    monkeypatch.setattr(st, "showWarning", lambda message: shown.append(message))

    assert st.import_save() is True

    assert len(shown) == 1
    assert "already installed" in shown[0].lower()
    assert "will install at the next" not in shown[0].lower()


def test_cancel_reaches_an_import_staged_against_the_other_save_mode(
    transfer, tmp_path, monkeypatch
):
    """Startup tries both modes and blames Cancel when either fails.

    Resolving only the active save made that advice answer "there is no pending
    save import" to somebody looking at a warning about the other one.
    """
    from Ankimon.save_import import pending_import_info, stage_import

    monkeypatch.setattr(st, "user_path", tmp_path)
    developer = _make_save(tmp_path / "ankimonDEV.db", pokemon=1, name="Dev")
    stage_import(transfer.incoming, developer)
    assert pending_import_info(developer) is not None

    shown = []
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()

    assert pending_import_info(developer) is None
    assert len(shown) == 1
    assert "ankimonDEV.db" in shown[0]
    assert "no pending save import" not in shown[0]


def test_a_partial_cancellation_names_what_was_cancelled_as_well_as_what_failed(
    transfer, tmp_path, monkeypatch
):
    """One mode can cancel while the other fails, its event already emitted.

    A warning naming only the failure tells the user nothing was cancelled.
    """
    from Ankimon import save_import

    monkeypatch.setattr(st, "user_path", tmp_path)
    developer = _make_save(tmp_path / "ankimonDEV.db", pokemon=1, name="Dev")
    save_import.stage_import(transfer.incoming, transfer.active)
    save_import.stage_import(transfer.incoming, developer)
    cancel = save_import.cancel_pending_import

    def locked_for_developer(target):
        if Path(target).name == "ankimonDEV.db":
            raise PermissionError("manifest locked")
        return cancel(target)

    monkeypatch.setattr(save_import, "cancel_pending_import", locked_for_developer)

    st.cancel_pending_save_import()

    message = st.showWarning.call_args.args[0]
    assert "ankimonDEV.db: manifest locked" in message
    assert "ankimon.db: the pending import was cancelled" in message
    assert save_import.pending_import_info(transfer.active) is None
    assert save_import.pending_import_info(developer) is not None


def test_a_partial_cancellation_does_not_call_an_installed_import_cancelled(
    transfer, tmp_path, monkeypatch
):
    """The side that succeeded may be a record for an import that already installed."""
    from Ankimon import save_import

    monkeypatch.setattr(st, "user_path", tmp_path)
    developer = _make_save(tmp_path / "ankimonDEV.db", pokemon=1, name="Dev")
    _install_without_cleanup(transfer)
    save_import.stage_import(transfer.incoming, developer)
    cancel = save_import.cancel_pending_import

    def locked_for_developer(target):
        if Path(target).name == "ankimonDEV.db":
            raise PermissionError("manifest locked")
        return cancel(target)

    monkeypatch.setattr(save_import, "cancel_pending_import", locked_for_developer)

    st.cancel_pending_save_import()

    message = st.showWarning.call_args.args[0]
    assert "ankimonDEV.db: manifest locked" in message
    assert "ankimon.db: that import had ALREADY installed" in message
    assert "ankimon.db: the pending import was cancelled" not in message


def test_mixed_outcomes_are_each_named_against_their_own_save(
    transfer, tmp_path, monkeypatch
):
    """An installed record for one save must not speak for the other save's cancel."""
    import shutil

    from Ankimon import save_import

    monkeypatch.setattr(st, "user_path", tmp_path)
    developer = _make_save(tmp_path / "ankimonDEV.db", pokemon=1, name="Dev")
    save_import.stage_import(transfer.incoming, transfer.active)
    staged = save_import.stage_import(transfer.incoming, developer)
    shutil.copyfile(staged["pending_path"], developer)
    shown = []
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()

    assert len(shown) == 1
    assert (
        "ankimon.db: the pending import was cancelled. This save is unchanged."
        in shown[0]
    )
    assert "ankimonDEV.db: that import had ALREADY installed" in shown[0]


def test_a_record_whose_install_state_cannot_be_read_is_cancelled_without_guessing(
    transfer, monkeypatch
):
    """A damaged record or a locked save gives no answer in time; neither guess is safe."""
    from Ankimon import save_import

    save_import.stage_import(transfer.incoming, transfer.active)
    monkeypatch.setattr(save_import, "pending_import_is_installed", lambda target: None)
    shown = []
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()

    assert save_import.pending_import_info(transfer.active) is None
    assert len(shown) == 1
    assert "could not tell whether" in shown[0]
    assert "could not read the save" not in shown[0]
    assert "unchanged" not in shown[0].lower()
    assert "is the imported one" not in shown[0]


def test_a_second_import_over_a_record_of_unknown_state_claims_neither_answer(
    transfer, monkeypatch
):
    from Ankimon import save_import

    save_import.stage_import(transfer.incoming, transfer.active)
    monkeypatch.setattr(save_import, "pending_import_is_installed", lambda target: None)
    shown = []
    monkeypatch.setattr(st, "showWarning", lambda message: shown.append(message))

    assert st.import_save() is True

    assert len(shown) == 1
    assert "could not tell whether" in shown[0]
    assert "will install at the next" not in shown[0].lower()
    assert "is the save you are playing" not in shown[0]


def test_every_menu_path_an_import_or_recovery_notice_names_exists():
    """Check the actual English labels, including paths in the two web managers."""
    root = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
    menu = (root / "menu_buttons.py").read_text(encoding="utf-8")
    labels = json.loads((root / "lang/en_text.json").read_text(encoding="utf-8"))
    title = labels["ankimon_saves_button_title"]
    keys = re.findall(r'_action\(\s*saves_menu,\s*"([^"]+)"', menu)
    paths = [f"Ankimon → {title} → {labels[key]}" for key in keys]
    assert len(paths) >= 6

    checked = 0
    for path in (
        root / "save_import.py",
        root / "profile_hooks.py",
        root / "pyobj/save_transfer.py",
        root / "pyobj/ankiweb_sync.py",
        root / "pyobj/backup_manager.py",
        root / "ankimon_items_web/shop_obj.py",
        root / "ankimon_manager_web/backup_manager/backup_manager.js",
        root / "ankimon_manager_web/update_manager/update_manager.js",
    ):
        # Join implicitly concatenated literals, so a path split across two
        # source lines is read the way the user reads it.
        text = re.sub(r'"\s*\n\s*f?"', "", path.read_text(encoding="utf-8"))
        text = text.replace("\\u2192", "→")
        for match in re.finditer("Ankimon → ", text):
            rest = text[match.start() :]
            assert rest.startswith(tuple(paths)), f"{path.name}: {rest[:80]!r}"
            checked += 1
    assert checked >= 10


def test_every_read_only_open_works_on_a_network_path(transfer, tmp_path, monkeypatch):
    """Path.as_uri gives a UNC path a server authority, and SQLite refuses it.

    On a redirected AppData folder every one of these failed: stats, verification,
    snapshots and backups alike.
    """
    from Ankimon.pyobj.ankimon_sync import _verify_sqlite_integrity
    from Ankimon.pyobj.backup_manager import BackupManager

    save = _make_save(tmp_path / "shared-ankimon.db", pokemon=4)
    copy, snapshot = tmp_path / "copy.db", tmp_path / "snapshot.db"
    with monkeypatch.context() as patched:
        patched.setattr(
            Path, "as_uri", lambda self: "file://server" + urllib.parse.quote(str(self))
        )
        assert st.get_db_stats(save)["pokemon"] == 4
        assert _verify_sqlite_integrity(save) is True
        st._sqlite_backup(save, copy)
        BackupManager._snapshot_database(save, snapshot)
    assert st.get_db_stats(copy)["pokemon"] == 4
    assert st.get_db_stats(snapshot)["pokemon"] == 4


def test_cancel_says_where_the_journals_of_a_missing_save_went(
    transfer, tmp_path, monkeypatch
):
    """Cancelling moves them into the import's recovery folder first; say so."""
    from Ankimon.save_import import pending_import_info, stage_import

    monkeypatch.setattr(st, "user_path", tmp_path)
    developer = _make_save(tmp_path / "ankimonDEV.db", pokemon=1, name="Dev")
    staged = stage_import(transfer.incoming, developer)
    developer.unlink()
    journal = Path(str(developer) + "-journal")
    journal.write_bytes(b"unfinished transaction" * 64)
    shown = []
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()

    assert pending_import_info(developer) is None
    assert not journal.exists()
    assert [path.read_bytes() for path in staged["recovery_path"].parent.iterdir()] == [
        b"unfinished transaction" * 64
    ]
    [message] = shown
    outcome = message.split("ankimonDEV.db:", 1)[1]
    assert "journals" in outcome and "Browse Pre-import Recovery Saves" in outcome
    assert "This save is unchanged" not in outcome


def test_a_cancel_that_moved_the_journals_before_failing_still_says_where_they_are(
    transfer,
    tmp_path,
    monkeypatch,
):
    """Moving them comes before the cancellation is committed, and that can still fail.

    By then they are in the recovery folder, both on the failed attempt and on the
    retry, which finds nothing beside the save any more.
    """
    import importlib

    from Ankimon.save_import import pending_import_info, stage_import

    save_import = importlib.import_module("Ankimon.save_import")
    monkeypatch.setattr(st, "user_path", tmp_path)
    developer = _make_save(tmp_path / "ankimonDEV.db", pokemon=1, name="Dev")
    stage_import(transfer.incoming, developer)
    developer.unlink()
    journal = Path(str(developer) + "-journal")
    journal.write_bytes(b"unfinished transaction" * 64)
    write = save_import._write_cancelled_record

    def locked(*args, **kwargs):
        raise PermissionError(13, "Permission denied", "pending.json")

    monkeypatch.setattr(save_import, "_write_cancelled_record", locked)
    warned, shown = [], []
    monkeypatch.setattr(st, "showWarning", lambda message: warned.append(message))
    monkeypatch.setattr(st, "showInfo", lambda message: shown.append(message))

    st.cancel_pending_save_import()
    assert pending_import_info(developer) is not None
    assert not journal.exists()
    [warning] = warned
    assert "Browse Pre-import Recovery Saves" in warning.split("ankimonDEV.db:", 1)[1]

    monkeypatch.setattr(save_import, "_write_cancelled_record", write)
    st.cancel_pending_save_import()
    assert pending_import_info(developer) is None
    [message] = shown
    outcome = message.split("ankimonDEV.db:", 1)[1]
    assert "journals" in outcome and "Browse Pre-import Recovery Saves" in outcome
