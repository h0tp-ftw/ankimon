"""Regression coverage for PR #850's recovery scheduling and menu failures."""

from concurrent.futures import Future, ThreadPoolExecutor
import os
from pathlib import Path
import sqlite3
import threading
import sys
import zipfile
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.usefixtures("save_transfer_host")

from test_save_transfer import _Logger, _make_save, st
from test_save_transfer_safety import transfer


@pytest.fixture
def media_host(transfer, tmp_path, monkeypatch):
    """Queue workers explicitly while retaining the real profile sync guard."""
    # Retry callbacks are valid only while this profile has an open collection.
    monkeypatch.setattr(st.mw, "col", transfer.col)
    media = tmp_path / "collection.media"
    media.mkdir()
    queued = []
    # The user's own preference, read through whatever guard gets installed.
    preference = [True]
    pm = SimpleNamespace(
        profile={},
        profileFolder=lambda: str(tmp_path),
        media_syncing_enabled=lambda: preference[0],
        save=lambda: None,
    )
    monkeypatch.setattr(st.mw, "pm", pm)
    monkeypatch.setattr(st, "_MIGRATION_SCAN_STATE", {"running": False, "rerun": False})
    monkeypatch.setattr(
        st.mw.taskman,
        "run_in_background",
        lambda work, done, **kwargs: queued.append((work, done)),
    )

    def finish():
        work, done = queued.pop(0)
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(work)
            future.result()
        done(future)

    return SimpleNamespace(
        media=media, pm=pm, queued=queued, finish=finish, preference=preference
    )


@pytest.mark.parametrize("readable", [False, True])
def test_preservation_io_runs_on_worker_with_sync_guard(
    transfer, media_host, monkeypatch, readable
):
    """Neither SQLite copying nor full raw ZIP writes may run on profile-open."""
    host = media_host
    source = host.media / "ankimon.db"
    if readable:
        _make_save(source, pokemon=2)
    else:
        source.write_bytes(b"unreadable database" * 100)
    gui_thread = threading.get_ident()
    preserve = st._protect_bare_saves
    seen = []

    def checked_preserve(media):
        seen.append(threading.get_ident())
        assert threading.get_ident() != gui_thread
        assert host.pm.media_syncing_enabled() is False
        return preserve(media)

    monkeypatch.setattr(st, "_protect_bare_saves", checked_preserve)
    st.start_media_migration(None, _Logger())
    assert not seen
    assert host.pm.media_syncing_enabled() is False
    host.finish()
    assert len(seen) == 1
    assert host.pm.media_syncing_enabled() is True
    copies = list(st._recovery_store(host.media).iterdir())
    assert len(copies) == 1
    assert copies[0].suffix == (".db" if readable else ".zip")


def test_unchanged_unreadable_save_has_retry_delay_but_changes_rearm(
    transfer, media_host, monkeypatch
):
    """Repeated sync stops cannot repeatedly archive the same corrupt file."""
    source = media_host.media / "ankimon.db"
    source.write_bytes(b"corrupt" * 100)
    now = [100.0]
    monkeypatch.setattr(st.time, "monotonic", lambda: now[0])
    st.start_media_migration(None, _Logger())
    media_host.finish()
    for _ in range(5):
        st.start_media_migration(None, _Logger())
    assert media_host.queued == []
    assert media_host.pm.media_syncing_enabled() is True

    now[0] += 61
    st.start_media_migration(None, _Logger())
    assert len(media_host.queued) == 1
    media_host.finish()
    source.write_bytes(b"different corrupt save" * 100)
    st.start_media_migration(None, _Logger())
    assert len(media_host.queued) == 1
    assert media_host.pm.media_syncing_enabled() is False
    media_host.finish()


def test_dispatch_failure_keeps_guard_and_can_retry(transfer, media_host, monkeypatch):
    """A stopped executor leaves original files protected by the sync gate."""
    source = _make_save(media_host.media / "ankimon.db", pokemon=17)
    enqueue = st.mw.taskman.run_in_background

    def refused(*args, **kwargs):
        raise RuntimeError("executor stopped")

    monkeypatch.setattr(st.mw.taskman, "run_in_background", refused)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False
    assert st.get_db_stats(source)["pokemon"] == 17
    assert not st._recovery_store(media_host.media).exists()
    assert "paused" in st.showWarning.call_args.args[0].lower()
    monkeypatch.setattr(st.mw.taskman, "run_in_background", enqueue)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert media_host.pm.media_syncing_enabled() is True


def test_removing_uncaptured_save_releases_guard_on_previously_settled_folder(
    transfer,
    media_host,
    monkeypatch,
):
    """Moving a failed save elsewhere must not leave media sync paused forever."""
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()
    source = _make_save(media_host.media / "ankimon.db", pokemon=17)

    def refused(*args, **kwargs):
        raise RuntimeError("executor stopped")

    monkeypatch.setattr(st.mw.taskman, "run_in_background", refused)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False
    source.rename(source.parent.parent / "moved-save.db")
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is True


def test_cancel_menu_reports_manifest_lock_without_losing_pending_import(
    transfer, monkeypatch
):
    """A locked manifest keeps the staged save and produces an actionable warning."""
    from Ankimon import save_import

    info = save_import.stage_import(transfer.incoming, transfer.active)
    unlink, open_path = Path.unlink, Path.open

    # A lock that keeps the cancellation from being written keeps it from
    # happening at all, so it must hold the writer out as well as the unlink.
    def locked_unlink(path, *args, **kwargs):
        if path.name == "pending.json":
            raise PermissionError("manifest locked")
        return unlink(path, *args, **kwargs)

    def locked_open(path, mode="r", *args, **kwargs):
        if path.name == "pending.json" and mode != "r":
            raise PermissionError("manifest locked")
        return open_path(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", locked_unlink)
    monkeypatch.setattr(Path, "open", locked_open)
    st.cancel_pending_save_import()
    assert save_import.pending_import_info(transfer.active)["token"] == info["token"]
    assert "could not be cancelled" in st.showWarning.call_args.args[0]
    assert "try again" in st.showWarning.call_args.args[0]


@pytest.mark.skipif(os.name == "nt", reason="POSIX directory permissions")
def test_browse_tightens_existing_recovery_directory(transfer, monkeypatch):
    """Opening the browser cannot leave local credential backups world-readable."""

    recovery = transfer.active.parent / "ankimon_recovery"
    recovery.mkdir(mode=0o755)
    opened = []
    monkeypatch.setattr(
        sys.modules["aqt.utils"],
        "openFolder",
        lambda path: opened.append(path),
        raising=False,
    )
    st.browse_recovered_saves()
    assert recovery.stat().st_mode & 0o777 == 0o700
    assert opened == [str(recovery)]


@pytest.mark.skipif(os.name == "nt", reason="POSIX directory permissions")
def test_browse_still_opens_a_folder_whose_permissions_cannot_change(
    transfer, monkeypatch
):
    """A FAT or exFAT volume refuses chmod; the folder can still be shown."""
    import errno

    recovery = transfer.active.parent / "ankimon_recovery"
    recovery.mkdir()
    opened = []
    monkeypatch.setattr(
        sys.modules["aqt.utils"],
        "openFolder",
        lambda path: opened.append(path),
        raising=False,
    )

    def fixed_permissions(self, mode, *args, **kwargs):
        raise PermissionError(errno.EPERM, "Operation not permitted", str(self))

    monkeypatch.setattr(Path, "chmod", fixed_permissions)
    st.browse_recovered_saves()
    assert opened == [str(recovery)]
    st.showWarning.assert_not_called()


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="POSIX ownership")
def test_browse_does_not_open_another_accounts_recovery_folder(transfer, monkeypatch):
    """chmod refuses another account's folder with the same EPERM as a FAT volume.

    Every recovery write refuses that folder, so Browse must not tighten it or show
    it as the place the save's copies are kept.
    """
    import errno

    recovery = transfer.active.parent / "ankimon_recovery"
    recovery.mkdir()
    opened = []
    monkeypatch.setattr(
        sys.modules["aqt.utils"],
        "openFolder",
        lambda path: opened.append(path),
        raising=False,
    )
    chmod, getuid = Path.chmod, os.getuid

    def not_owned(self, mode, *args, **kwargs):
        if self == recovery:
            raise PermissionError(errno.EPERM, "Operation not permitted", str(self))
        return chmod(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "chmod", not_owned)
    monkeypatch.setattr(os, "getuid", lambda: getuid() + 1)
    st.browse_recovered_saves()
    assert opened == []
    assert "could not be opened" in st.showWarning.call_args.args[0]


def test_scan_result_is_discarded_when_the_media_save_changes_mid_scan(
    transfer,
    media_host,
    monkeypatch,
):
    """A save rewritten during capture must not be compared or offered."""
    source = _make_save(media_host.media / "ankimon.db", pokemon=9)
    applied = []
    monkeypatch.setattr(
        st, "_apply_migration_result", lambda result, logger: applied.append(result)
    )

    st.start_media_migration(None, _Logger())
    work, done = media_host.queued.pop(0)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(work)
        future.result()
    # A download lands between the worker finishing and its callback running.
    source.unlink()
    _make_save(source, pokemon=40)
    done(future)

    # Nothing from the obsolete pass reaches the user, sync stays paused, and
    # the coalesced rerun is what finally applies a result.
    assert applied == []
    assert media_host.pm.media_syncing_enabled() is False
    assert len(media_host.queued) == 1
    media_host.finish()
    assert len(applied) == 1


def test_capture_is_bound_to_a_revision_observed_across_the_copy(
    transfer,
    media_host,
    monkeypatch,
):
    """A writer landing INSIDE the capture must not look like a settled scan.

    _preserve verifies the bytes it wrote, not that the source held still while
    it read them. Recording the source signature only afterwards described the
    new version while the recovery copy held the old one, so the callback
    compared new against new, agreed, and released the sync guard over progress
    that had never been preserved.
    """
    source = _make_save(media_host.media / "ankimon.db", pokemon=2)
    applied = []
    monkeypatch.setattr(
        st, "_apply_migration_result", lambda result, logger: applied.append(result)
    )
    preserve, overwritten = st._preserve, []

    def preserve_then_overwrite(at_risk, *args, **kwargs):
        protected = preserve(at_risk, *args, **kwargs)
        if Path(at_risk) == source and not overwritten:
            overwritten.append(True)
            source.unlink()
            _make_save(source, pokemon=9)
        return protected

    monkeypatch.setattr(st, "_preserve", preserve_then_overwrite)
    st.start_media_migration(None, _Logger())
    media_host.finish()

    # What is in the folder now was never captured, so nothing from this pass
    # may be offered and media sync stays paused.
    assert overwritten == [True]
    assert applied == []
    assert media_host.pm.media_syncing_enabled() is False
    recovery = st._recovery_store(media_host.media)
    assert [st.get_db_stats(copy)["pokemon"] for copy in recovery.glob("*.db")] == [2]
    assert st.get_db_stats(source)["pokemon"] == 9

    # The coalesced rerun captures what is actually there, and only that
    # releases the guard.
    assert len(media_host.queued) == 1
    media_host.finish()
    assert len(applied) == 1
    assert media_host.pm.media_syncing_enabled() is True
    assert sorted(
        st.get_db_stats(copy)["pokemon"] for copy in recovery.glob("*.db")
    ) == [2, 9]


def test_an_untouched_capture_still_settles_in_one_pass(
    transfer, media_host, monkeypatch
):
    """The stability check must not cost an extra pass on the normal path."""
    _make_save(media_host.media / "ankimon.db", pokemon=2)
    applied = []
    monkeypatch.setattr(
        st, "_apply_migration_result", lambda result, logger: applied.append(result)
    )

    st.start_media_migration(None, _Logger())
    media_host.finish()

    assert len(applied) == 1
    assert applied[0]["stable"] is True
    assert media_host.queued == []
    assert media_host.pm.media_syncing_enabled() is True


@pytest.fixture
def media_syncer(monkeypatch, save_transfer_host):
    """Record what Ankimon asks Anki's media syncer to do.

    Set the host state the resume actually consults and record sync requests.
    """
    started = []
    monkeypatch.setattr(
        st.mw, "media_syncer", SimpleNamespace(start=lambda *args: started.append(args))
    )
    monkeypatch.setattr(st.mw, "col", object())
    monkeypatch.setattr(st.mw, "restoring_backup", False)
    return started


def test_a_sync_turned_away_by_the_guard_is_restarted_after_capture(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
):
    """Clearing the guard only permits the NEXT sync; the skipped one is lost.

    Anki reads media_syncing_enabled() once, as a collection sync starts, and
    passes that answer into the backend call. A request that saw False finishes
    without media, and its later start_monitoring() call only watches; nothing
    re-requests media for it.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())

    # Anki asks as its startup collection sync begins, and is turned away.
    assert media_host.pm.media_syncing_enabled() is False
    assert media_syncer == []

    media_host.finish()
    assert media_host.pm.media_syncing_enabled() is True
    # Marked periodic, like Anki's own unattended timer: nobody clicked for
    # this request, and MediaSyncer only keeps a failure out of a dialog when
    # the request says it is periodic.
    assert media_syncer == [(True,)]


def test_capture_does_not_start_a_sync_nobody_asked_for(
    transfer,
    media_host,
    media_syncer,
):
    """Only a suppressed request is resumed, not every completed scan."""
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    media_host.finish()

    assert media_host.pm.media_syncing_enabled() is True
    assert media_syncer == []


def test_media_sync_switched_off_by_the_user_is_never_resumed(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
):
    """The guard defers requests; it must not manufacture one."""
    monkeypatch.setattr(media_host.pm, "media_syncing_enabled", lambda: False)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())

    assert media_host.pm.media_syncing_enabled() is False
    media_host.finish()
    assert media_host.pm.media_syncing_enabled() is False
    assert media_syncer == []


def test_a_restore_in_progress_suppresses_the_resumed_sync(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
):
    """Anki's own unattended sync stands down during a backup restore."""
    monkeypatch.setattr(st.mw, "restoring_backup", True)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False

    media_host.finish()
    # The guard still lifts; only the extra request we would have made is held.
    assert media_host.pm.media_syncing_enabled() is True
    assert media_syncer == []


def test_a_deferred_sync_is_resumed_only_once(transfer, media_host, media_syncer):
    """A later settled pass must not re-request the sync it already restarted."""
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False
    media_host.finish()
    assert media_syncer == [(True,)]

    (media_host.media / "ankimon.db").unlink()
    st.start_media_migration(None, _Logger())
    if media_host.queued:
        media_host.finish()
    assert media_syncer == [(True,)]


def test_opening_preferences_does_not_report_media_sync_as_switched_off(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
):
    """The guard delays a sync; it must never edit the user's setting.

    Anki's Preferences dialog reads this same gate to tick "Synchronize audio
    and images too", then writes whatever the box shows back into the profile
    when the user presses OK. A blocked answer there would silently turn real
    AnkiWeb media sync off for good.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    # Read the guard's own state, not the gate: calling the gate is what a
    # sync request does, and this test is about a caller that is not one.
    assert media_host.media in media_host.pm._ankimon_media_protection_guard["blocked"]

    # A function whose module really is aqt.preferences, the way the dialog's
    # setup_network is, doing exactly what it does to draw the checkbox.
    dialog = {"__name__": "aqt.preferences", "pm": media_host.pm}
    exec("def setup_network():\n    return pm.media_syncing_enabled()\n", dialog)
    assert dialog["setup_network"]() is True

    # Drawing a checkbox is not a request, so nothing is replayed either.
    media_host.finish()
    assert media_syncer == []


def test_the_gate_and_the_release_cannot_interleave(
    transfer,
    media_host,
    media_syncer,
):
    """Anki reads the gate on a worker thread while release runs on the GUI.

    aqt's sync_collection evaluates media_syncing_enabled() inside the lambda
    it hands to the task manager, so the read lands on a background thread
    while _guard_uncaptured_media runs on the main one. Unless recording a
    turned-away request and replaying it are one atomic step, a request can be
    remembered just after the release that would have replayed it and be
    dropped anyway -- the same lost sync, reached through a race.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    state = media_host.pm._ankimon_media_protection_guard
    answers, about_to_read = [], threading.Event()

    def anki_sync_worker():
        about_to_read.set()
        answers.append(media_host.pm.media_syncing_enabled())

    with state["lock"]:
        worker = threading.Thread(target=anki_sync_worker)
        worker.start()
        # Wait for the worker to reach the gate, so an empty `answers` below
        # means it is blocked on the lock rather than simply not scheduled yet.
        assert about_to_read.wait(5)
        worker.join(0.25)
        # A release is mid-flight, so the gate may not answer yet.
        assert worker.is_alive()
        assert answers == []

    worker.join(5)
    assert answers == [False]
    assert media_host.media in state["deferred"]

    # And the request that was recorded under that lock is the one replayed.
    media_host.finish()
    assert media_syncer == [(True,)]


def _make_wal_save(path: Path, **kwargs) -> None:
    """A save in WAL journal mode, as a peer's synced copy can easily be.

    Closed cleanly, so no sidecar is on disk: the next reader materialises them.
    """
    _make_save(path, **kwargs)
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("INSERT INTO items VALUES ('elixir', 1)")
        conn.commit()
    finally:
        conn.close()


def test_capture_signature_ignores_reader_created_shm(transfer, media_host):
    """Reading a WAL save restamps its -shm; that is not somebody else writing.

    The capture signature is compared before and after preservation to decide
    whether a writer landed mid-copy. Counting the scan's own -shm churn as a
    change would make every pass over a WAL-mode media save look unstable.
    """
    source = media_host.media / "ankimon.db"
    _make_wal_save(source, pokemon=2)
    # The first reader materialises -wal and -shm; both are absent after a
    # clean close. Settle that before measuring a reader's ongoing effect.
    assert st.get_db_stats(source, timeout=5) is not None
    shm = Path(str(source) + "-shm")
    if not shm.is_file():
        # A build or VFS that removes the index when the reader closes cannot
        # restamp it, so the churn this test guards against cannot happen there.
        pytest.skip("this SQLite build removes -shm when a read-only reader closes")
    before_shm = shm.stat()
    _, before = st._pending_media_protection(media_host.media, source)

    assert st.get_db_stats(source, timeout=5) is not None
    # A read's own restamp is not reliably observable inside one test run, so
    # apply the change a reader makes explicitly as well.
    stamp = before_shm.st_mtime_ns + 5_000_000_000
    os.utime(shm, ns=(stamp, stamp))
    assert shm.stat().st_mtime_ns != before_shm.st_mtime_ns

    _, after = st._pending_media_protection(media_host.media, source)
    assert after == before


def test_wal_media_save_settles_instead_of_rescanning_forever(transfer, media_host):
    """A WAL save must not re-arm the scan on its own sidecars, pass after pass.

    ``stable`` gates the guard release, so a signature the scan perturbs itself
    would keep dispatching workers and keep media sync paused indefinitely.
    """
    source = media_host.media / "ankimon.db"
    _make_wal_save(source, pokemon=2)
    st.start_media_migration(None, _Logger())
    passes = 0
    while media_host.queued and passes < 8:
        media_host.finish()
        passes += 1
    assert not media_host.queued, "the scan never stopped re-dispatching itself"
    # One extra pass is expected and bounded: the first reader creates -wal,
    # which is a real content sidecar and stays in the signature.
    assert passes <= 2
    assert media_host.pm.media_syncing_enabled() is True


def test_a_deferral_the_resume_stands_down_from_is_kept_for_later(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
):
    """Standing down is not being done: the request is still owed.

    During a backup restore Anki has switched its own unattended sync off, so a
    request dropped here is gone for the session -- and that is precisely when
    the user has just synced by hand to get their media back.
    """
    monkeypatch.setattr(st.mw, "restoring_backup", True)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False

    media_host.finish()
    assert media_host.pm.media_syncing_enabled() is True
    assert media_syncer == []

    # The restore finishes (Anki clears this on the next profile open) and the
    # guard is released again: the request that was held now goes.
    monkeypatch.setattr(st.mw, "restoring_backup", False)
    (media_host.media / "ankimon.db").unlink()
    st.start_media_migration(None, _Logger())
    assert media_syncer == [(True,)]


def test_a_guard_that_stays_up_schedules_its_own_rescan(
    transfer,
    media_host,
    monkeypatch,
):
    """The guard suppresses the only hook that would have brought the retry.

    MediaSyncer.start returns before start_monitoring when the gate says no, so
    no media_sync_did_start_or_stop fires while the guard is up -- and that hook
    is this scan's only recurring trigger. Without a clock of its own the
    recorded retry delay never arrives.
    """
    source = media_host.media / "ankimon.db"
    _make_save(source, pokemon=5)

    def captures_nothing(media_dir):
        return {
            "protected": {},
            "unprotected": [source],
            "archives": [],
            "archived_sources": [],
            "log": [],
        }

    monkeypatch.setattr(st, "_protect_bare_saves", captures_nothing)
    timers = []
    monkeypatch.setattr(
        st.mw.progress, "single_shot", lambda ms, func, *args: timers.append((ms, func))
    )
    now = [100.0]
    monkeypatch.setattr(st.time, "monotonic", lambda: now[0])

    st.start_media_migration(None, _Logger())
    media_host.finish()

    assert media_host.pm.media_syncing_enabled() is False, (
        "the guard should still be up"
    )
    # A rescue offer also uses this timer, at zero delay; the retry is the one
    # scheduled past the throttle it has to outlast.
    retries = [entry for entry in timers if entry[0] > st._MIGRATION_RETRY_DELAY * 1000]
    assert len(retries) == 1

    # Firing it asks for the pass the throttle was waiting for.
    now[0] += st._MIGRATION_RETRY_DELAY + 1
    retries[0][1]()
    assert media_host.queued, "the scheduled retry did not dispatch a scan"


def test_the_gate_fails_open_when_the_profile_folder_cannot_be_read(
    transfer,
    media_host,
    monkeypatch,
):
    """Anki's own media_syncing_enabled is a dict lookup and cannot raise.

    Three callers read this gate -- the Preferences dialog, the periodic timer's
    Qt slot and the sync worker -- and none of them expect an exception from it.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False

    folder_reads = []

    def gone():
        folder_reads.append(True)
        raise OSError("the profile volume went away")

    monkeypatch.setattr(media_host.pm, "profileFolder", gone)
    assert media_host.pm.media_syncing_enabled() is True
    assert folder_reads == [True]

    # A user who has media sync switched off is answered without touching disk,
    # by the guard that is installed rather than by a replacement for it.
    media_host.preference[0] = False
    assert media_host.pm.media_syncing_enabled() is False
    assert folder_reads == [True]


def test_a_deferred_sync_that_cannot_be_restarted_is_logged_and_kept(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
):
    """The request stays owed for a later release; the log is the only trace why."""
    from Ankimon.services import services

    def refuse(*args):
        raise RuntimeError("the media syncer is shutting down")

    monkeypatch.setattr(st.mw.media_syncer, "start", refuse)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False

    media_host.finish()

    assert media_host.media in media_host.pm._ankimon_media_protection_guard["deferred"]
    assert any(
        "deferred media sync" in message and "shutting down" in message
        for message in services.logger.errors
    )


def test_a_retry_that_cannot_run_still_lets_another_be_scheduled(
    transfer,
    media_host,
    monkeypatch,
):
    """The scheduled flag is the only thing stopping a second timer.

    Anki's own timer gate drops a call outright when the collection is gone
    rather than deferring it, so a retry that returns without clearing the flag
    would cost the profile every later retry for the life of the process.
    """
    source = media_host.media / "ankimon.db"
    _make_save(source, pokemon=5)

    def captures_nothing(media_dir):
        return {
            "protected": {},
            "unprotected": [source],
            "archives": [],
            "archived_sources": [],
            "log": [],
        }

    monkeypatch.setattr(st, "_protect_bare_saves", captures_nothing)
    timers = []
    monkeypatch.setattr(
        st.mw.progress,
        "single_shot",
        lambda ms, func, *args: timers.append((ms, func, args)),
    )
    now = [100.0]
    monkeypatch.setattr(st.time, "monotonic", lambda: now[0])

    st.start_media_migration(None, _Logger())
    media_host.finish()
    retries = [entry for entry in timers if entry[0] > st._MIGRATION_RETRY_DELAY * 1000]
    assert len(retries) == 1
    # Asked for unconditionally, because Anki's own condition would drop it.
    assert retries[0][2] == (False,)

    # The profile closes inside the delay.
    monkeypatch.setattr(st.mw, "col", None)
    now[0] += st._MIGRATION_RETRY_DELAY + 1
    retries[0][1]()
    assert media_host.queued == []
    assert st._MIGRATION_SCAN_STATE.get("retry_scheduled") is False

    # A later pass can still arm one.
    st._schedule_migration_retry(None, _Logger())
    assert (
        len([entry for entry in timers if entry[0] > st._MIGRATION_RETRY_DELAY * 1000])
        == 2
    )


def test_reopening_a_profile_captured_earlier_this_session_resumes_media_sync(
    transfer,
    media_host,
):
    """A reopen must neither pause media sync again nor leave it paused.

    The scan that follows finds the folder already settled and returns early.
    Nothing after that return lifted the guard, and while it is up no media-sync
    hook fires to bring a rescan: media sync stayed paused until Anki restarted.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=1)
    log = _Logger()
    st.guard_media_saves_now(log)
    st.start_media_migration(None, log)
    media_host.finish()
    assert st._migration_done()
    assert media_host.pm.media_syncing_enabled() is True

    # File > Switch Profile, and back to this one.
    st.guard_media_saves_now(log)
    assert media_host.pm.media_syncing_enabled() is True
    st.start_media_migration(None, log)

    assert media_host.pm.media_syncing_enabled() is True
    # Confirming the rest of the folder is still settled means listing it, which
    # a worker does; media sync does not wait for it.
    assert len(media_host.queued) == 1
    media_host.finish()
    assert media_host.queued == []
    assert media_host.pm.media_syncing_enabled() is True


def _restart(host, monkeypatch):
    """Only the profile and the files outlive Anki."""
    monkeypatch.setattr(st, "_MIGRATION_SCAN_STATE", {"running": False, "rerun": False})
    vars(host.pm).pop("_ankimon_media_protection_guard", None)
    host.pm.media_syncing_enabled = lambda: host.preference[0]


@pytest.mark.parametrize("readable", [True, False])
def test_an_old_save_with_a_copy_does_not_pause_media_sync_at_every_start(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
    readable,
):
    """The old AnkiWeb Sync left it there for good, and AnkiSync took the pause for
    media sync that is switched off."""
    source = media_host.media / "ankimon.db"
    if readable:
        _make_save(source, pokemon=5)
    else:
        source.write_bytes(b"unreadable database" * 100)
    st.guard_media_saves_now(_Logger())
    assert media_host.pm.media_syncing_enabled() is False
    st.start_media_migration(None, _Logger())
    media_host.finish()
    media_syncer.clear()

    for _ in range(2):
        _restart(media_host, monkeypatch)
        st.guard_media_saves_now(_Logger())
        assert media_host.pm.media_syncing_enabled() is True
        st.start_media_migration(None, _Logger())
        assert media_host.pm.media_syncing_enabled() is True
        # The bytes are still checked, only nobody waits for it.
        assert len(media_host.queued) == 1
        media_host.finish()
        assert media_host.pm.media_syncing_enabled() is True
    assert media_syncer == []
    assert len(list(st._recovery_store(media_host.media).iterdir())) == 1


@pytest.mark.parametrize(
    "change",
    [
        "save",
        "journal",
        "second_save",
        "no_copy",
        "short_copy",
        # The linked changes build symlinks; Windows denies creating those.
        pytest.param(
            "linked_copy",
            marks=pytest.mark.skipif(
                os.name == "nt", reason="creating symlinks needs privileges on Windows"
            ),
        ),
        pytest.param(
            "linked_folder",
            marks=pytest.mark.skipif(
                os.name == "nt", reason="creating symlinks needs privileges on Windows"
            ),
        ),
        "no_record",
        "damaged_record",
    ],
)
def test_anything_new_pauses_media_sync_again_after_a_restart(
    transfer,
    media_host,
    monkeypatch,
    tmp_path,
    change,
):
    source = _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    recovery = st._recovery_store(media_host.media)
    (copy,) = recovery.iterdir()
    if change == "save":
        source.unlink()
        _make_save(source, pokemon=6)
    elif change == "journal":
        Path(f"{source}-journal").write_bytes(b"new")
    elif change == "second_save":
        _make_save(media_host.media / "ankimonDEV.db", pokemon=1, name="ankimonDEV.db")
    elif change == "no_copy":
        copy.unlink()
    elif change == "short_copy":
        copy.write_bytes(copy.read_bytes()[:-1])
    elif change == "linked_copy":
        copy.symlink_to(copy.rename(tmp_path / "elsewhere.db"))
    elif change == "linked_folder":
        recovery.symlink_to(recovery.rename(tmp_path / "elsewhere"))
    elif change == "no_record":
        del media_host.pm.profile[st._CAPTURED_FLAG]
    else:
        media_host.pm.profile[st._CAPTURED_FLAG] = "[1"

    _restart(media_host, monkeypatch)
    st.guard_media_saves_now(_Logger())
    assert media_host.pm.media_syncing_enabled() is False
    st.start_media_migration(None, _Logger())
    assert media_host.pm.media_syncing_enabled() is False


def test_a_damaged_copy_is_replaced_and_a_failed_replacement_pauses(
    transfer,
    media_host,
    monkeypatch,
):
    """Same size, other bytes: only the scan can tell. It runs in a settled profile too."""
    _make_save(media_host.media / "ankimon.db", pokemon=1)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()
    recovery = st._recovery_store(media_host.media)
    (copy,) = recovery.iterdir()
    copy.write_bytes(b"x" * copy.stat().st_size)

    _restart(media_host, monkeypatch)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert any(st.get_db_stats(path) for path in recovery.iterdir())
    assert media_host.pm.media_syncing_enabled() is True

    # Nothing can be copied now, so what was remembered no longer counts.
    _restart(media_host, monkeypatch)
    monkeypatch.setattr(
        st,
        "_protect_bare_saves",
        lambda media: {
            "protected": {},
            "unprotected": [media / "ankimon.db"],
            "archives": [],
            "archived_sources": [],
            "log": [],
            "store_error": "refused",
        },
    )
    monkeypatch.setattr(st.mw.progress, "single_shot", lambda *a: None)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert media_host.pm.media_syncing_enabled() is False
    _restart(media_host, monkeypatch)
    st.guard_media_saves_now(_Logger())
    assert media_host.pm.media_syncing_enabled() is False


def test_one_copy_does_not_speak_for_both_old_saves(transfer, media_host, monkeypatch):
    protect = st._protect_bare_saves
    other = media_host.media / "ankimonDEV.db"

    def one_is_locked(media):
        result = protect(media)
        del result["protected"][other]
        result["unprotected"].append(other)
        return result

    monkeypatch.setattr(st, "_protect_bare_saves", one_is_locked)
    monkeypatch.setattr(st.mw.progress, "single_shot", lambda *a: None)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    _make_save(other, pokemon=5, name=other.name)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    _restart(media_host, monkeypatch)
    st.guard_media_saves_now(_Logger())
    assert media_host.pm.media_syncing_enabled() is False


@pytest.mark.parametrize("remembered", [True, False])
@pytest.mark.parametrize("failure", ["scan", "dispatch"])
def test_a_failed_check_reports_no_missing_copy_when_there_is_one(
    transfer,
    media_host,
    monkeypatch,
    failure,
    remembered,
):
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    if remembered:
        st.start_media_migration(None, _Logger())
        media_host.finish()
        _restart(media_host, monkeypatch)
    reports = []
    monkeypatch.setattr(st, "_report_protection", lambda *a: reports.append(a))

    def broken(*args, **kwargs):
        raise RuntimeError("broken")

    if failure == "dispatch":
        monkeypatch.setattr(st.mw.taskman, "run_in_background", broken)
        st.start_media_migration(None, _Logger())
    else:
        st.start_media_migration(None, _Logger())
        failed = Future()
        failed.set_exception(RuntimeError("broken"))
        media_host.queued.pop(0)[1](failed)
    assert len(reports) == (not remembered)
    assert media_host.pm.media_syncing_enabled() is remembered


@pytest.mark.parametrize("reaches_the_disk", [True, False])
def test_only_a_copy_that_reached_the_disk_is_remembered(
    transfer,
    media_host,
    monkeypatch,
    reaches_the_disk,
):
    """The record outlives a power cut, so the copy has to as well."""
    from Ankimon import save_import

    synced = []

    def fsync(path):
        synced.append(path)
        if not reaches_the_disk:
            raise OSError("no space")

    monkeypatch.setattr(save_import, "_fsync_file", fsync)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert not media_host.pm.profile.get(st._CAPTURED_FLAG)
    media_host.finish()
    # This session has seen the copy, so nothing waits any longer.
    assert media_host.pm.media_syncing_enabled() is True
    assert synced == list(st._recovery_store(media_host.media).iterdir())
    _restart(media_host, monkeypatch)
    st.guard_media_saves_now(_Logger())
    assert media_host.pm.media_syncing_enabled() is reaches_the_disk


@pytest.mark.parametrize("asked", [False, True])
def test_the_end_of_a_pause_starts_the_ankisync_check_once(
    transfer,
    media_host,
    media_syncer,
    monkeypatch,
    asked,
):
    from Ankimon.services import services

    scans = []
    session = SimpleNamespace(scan=lambda: scans.append(1))
    monkeypatch.setattr(services, "_save_sync", session, raising=False)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    if asked:
        media_host.pm.media_syncing_enabled()
    assert st.media_sync_paused(media_host.pm)
    media_host.finish()
    assert not st.media_sync_paused(media_host.pm)
    # The end of a resumed media sync starts it as well.
    assert (len(media_syncer), len(scans)) == ((1, 0) if asked else (0, 1))
    st.start_media_migration(None, _Logger())
    assert len(scans) == (not asked)


def test_a_pause_does_not_hide_the_players_own_setting(
    transfer, media_host, media_syncer
):
    pm = media_host.pm
    assert st.media_sync_wanted(pm) and not st.media_sync_paused(pm)
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    assert st.media_sync_wanted(pm) and st.media_sync_paused(pm)
    media_host.preference[0] = False
    assert not st.media_sync_wanted(pm)
    media_host.preference[0] = True
    media_host.finish()
    # Asking about the setting isn't a request for a sync.
    assert media_syncer == []


def test_arming_the_guard_on_profile_open_lists_no_directory(
    transfer, media_host, monkeypatch
):
    """The guard runs on the GUI thread before profile open does anything else.

    It globbed the whole of collection.media twice, for a fingerprint it then
    discarded: two scans of a folder that can hold tens of thousands of files,
    on every profile open, for nothing.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=1)
    listings = []

    def counted(name, real):
        def listing(*args, **kwargs):
            listings.append((name, args))
            return real(*args, **kwargs)

        return listing

    monkeypatch.setattr(Path, "glob", counted("glob", Path.glob))
    monkeypatch.setattr(os, "scandir", counted("scandir", os.scandir))
    monkeypatch.setattr(os, "listdir", counted("listdir", os.listdir))

    st.guard_media_saves_now(_Logger())

    assert listings == []
    assert media_host.pm.media_syncing_enabled() is False


def test_a_retry_that_fires_before_the_throttle_ends_arms_another(
    transfer,
    media_host,
    monkeypatch,
):
    """Qt rounds a 30 s timer to whole seconds and can fire it half a second early.

    The throttle turns that retry away, as it does a timer armed for an earlier
    pass after a later failed pass moved retry_at on. The return scheduled
    nothing, so the guard stayed up with no retry left to lift it.
    """
    source = media_host.media / "ankimon.db"
    _make_save(source, pokemon=5)

    def captures_nothing(media_dir):
        return {
            "protected": {},
            "unprotected": [source],
            "archives": [],
            "archived_sources": [],
            "log": [],
        }

    monkeypatch.setattr(st, "_protect_bare_saves", captures_nothing)
    timers = []
    monkeypatch.setattr(
        st.mw.progress, "single_shot", lambda ms, func, *args: timers.append((ms, func))
    )
    now = [100.0]
    monkeypatch.setattr(st.time, "monotonic", lambda: now[0])

    st.start_media_migration(None, _Logger())
    media_host.finish()
    [(_, retry)] = [
        entry for entry in timers if entry[0] > st._MIGRATION_RETRY_DELAY * 1000
    ]

    now[0] += st._MIGRATION_RETRY_DELAY - 0.5
    timers.clear()
    retry()
    assert media_host.queued == []
    assert media_host.pm.media_syncing_enabled() is False
    # One more timer, for what is left of the throttle rather than a full delay.
    [(delay, retry)] = timers
    assert 500 <= delay < st._MIGRATION_RETRY_DELAY * 1000

    now[0] += delay / 1000
    retry()
    assert len(media_host.queued) == 1, "the re-armed retry did not dispatch a scan"


def test_a_rerun_for_a_profile_that_closed_mid_scan_is_dropped(
    transfer,
    media_host,
    monkeypatch,
):
    """File > Switch Profile during a scan leaves the profile manager showing.

    The media folder still resolves by profile name, so a pass dispatched then
    put its warnings and the rescue prompt over the profile picker.
    """
    from Ankimon.services import services

    _make_save(media_host.media / "ankimon.db", pokemon=5)
    st.start_media_migration(None, _Logger())
    st.start_media_migration(None, _Logger())  # a media-sync stop during the scan
    assert st._MIGRATION_SCAN_STATE["rerun"] is True

    monkeypatch.setattr(services, "col", None)
    monkeypatch.setattr(st.mw, "col", None, raising=False)
    media_host.finish()

    assert media_host.queued == []
    assert st._MIGRATION_SCAN_STATE["rerun"] is False


def test_an_unreadable_wal_save_is_archived_once_however_often_it_is_read(
    transfer,
    media_host,
):
    """Every read-only open restamps -shm, so archiving it made each pass new.

    Each pass then wrote another full-size archive and showed the warning again.
    """
    source = media_host.media / "ankimon.db"
    source.write_bytes(b"unreadable database" * 100)
    Path(str(source) + "-wal").write_bytes(b"wal frames" * 10)
    shm = Path(str(source) + "-shm")
    shm.write_bytes(b"index" * 10)
    first = st._protect_bare_saves(media_host.media)
    shm.write_bytes(b"rebuilt index" * 10)
    stamp = shm.stat().st_mtime_ns + 5_000_000_000
    os.utime(shm, ns=(stamp, stamp))
    second = st._protect_bare_saves(media_host.media)

    assert first["archives"] == second["archives"]
    [archive] = first["archives"]
    with zipfile.ZipFile(archive) as bundle:
        assert sorted(bundle.namelist()) == ["ankimon.db", "ankimon.db-wal"]


def _pause_notice():
    [text] = [
        call.args[0]
        for call in st.showWarning.call_args_list
        if "Media sync is paused" in call.args[0]
    ]
    return text


def test_the_pause_notice_promises_a_timed_retry_when_one_is_armed(
    transfer,
    media_host,
    monkeypatch,
):
    """The guard rescans by itself; a restart mid-review is what its timer avoids."""
    source = media_host.media / "ankimon.db"
    _make_save(source, pokemon=1)

    def captures_nothing(media_dir):
        return {
            "protected": {},
            "unprotected": [source],
            "archives": [],
            "archived_sources": [],
            "log": [],
        }

    monkeypatch.setattr(st, "_protect_bare_saves", captures_nothing)
    monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
    monkeypatch.setattr(st.mw.progress, "single_shot", lambda *args: None)
    st.start_media_migration(None, _Logger())
    media_host.finish()

    assert st._MIGRATION_SCAN_STATE.get("retry_scheduled") is True
    text = _pause_notice()
    assert "about every 30 seconds" in text
    assert "restart Anki to retry" not in text


def test_a_scan_that_could_not_be_dispatched_promises_no_timed_retry(
    transfer,
    media_host,
    monkeypatch,
):
    """No timer is armed there, and arming one would repeat its own warning.

    The dispatch failure shows a second warning of its own, so a 30-second timer
    would bring both back every 30 seconds for as long as the executor refused.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=17)

    def refused(*args, **kwargs):
        raise RuntimeError("executor stopped")

    monkeypatch.setattr(st.mw.taskman, "run_in_background", refused)
    monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
    st.start_media_migration(None, _Logger())

    assert not st._MIGRATION_SCAN_STATE.get("retry_scheduled")
    text = _pause_notice()
    assert "restart Anki to retry" in text
    assert "about every 30 seconds" not in text


def test_reopening_within_the_throttle_restores_a_verdict_that_released_the_guard(
    transfer,
    media_host,
    monkeypatch,
):
    """An archived but unverified save leaves nothing uncaptured and arms no retry.

    A reopen inside the 30-second throttle re-arms the stat-only guard, and the
    throttled return is all that runs next. Only putting that pass's verdict
    back lifts the guard: without it media sync stayed paused with no timer.
    """
    source = media_host.media / "ankimon.db"
    _make_save(source, pokemon=1)
    archive = media_host.media.parent / "ankimon-media-recovery" / "unverified.zip"

    def archives_without_verifying(media_dir):
        return {
            "protected": {},
            "unprotected": [source],
            "archives": [archive],
            "archived_sources": [source],
            "log": [],
        }

    monkeypatch.setattr(st, "_protect_bare_saves", archives_without_verifying)
    monkeypatch.setattr(st.time, "monotonic", lambda: 100.0)
    log = _Logger()
    st.guard_media_saves_now(log)
    st.start_media_migration(None, log)
    media_host.finish()
    assert media_host.pm.media_syncing_enabled() is True
    assert not st._MIGRATION_SCAN_STATE.get("retry_scheduled")

    # File > Switch Profile and back, well inside the throttle.
    st.guard_media_saves_now(log)
    assert media_host.pm.media_syncing_enabled() is False
    st.start_media_migration(None, log)

    assert media_host.queued == []
    assert media_host.pm.media_syncing_enabled() is True


@pytest.mark.skipif(
    os.name == "nt", reason="creating symlinks needs privileges on Windows"
)
def test_a_media_recovery_folder_that_is_a_link_is_not_written_through(
    transfer,
    media_host,
    tmp_path,
    monkeypatch,
):
    """The copies hold the save's credentials, and a link carries them elsewhere.

    Nothing is written, not even a raw archive to throw away on every retry.
    Media sync stays paused, and the notice says why: closing programs cannot
    fix this.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=5)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    st._recovery_store(media_host.media).symlink_to(elsewhere, target_is_directory=True)
    monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
    prefixes, mkstemp = [], st.tempfile.mkstemp

    def recorded(*args, **kwargs):
        prefixes.append(kwargs.get("prefix"))
        return mkstemp(*args, **kwargs)

    monkeypatch.setattr(st.tempfile, "mkstemp", recorded)

    st.start_media_migration(None, _Logger())
    media_host.finish()

    assert list(elsewhere.iterdir()) == []
    assert media_host.pm.media_syncing_enabled() is False
    assert "ankimon-unverified-" not in prefixes
    notice = _pause_notice()
    assert "is a link to another folder" in notice
    assert "locking" not in notice
    # Fixing the folder is enough while the retry timer runs; no restart needed.
    assert ("about every 30 seconds" in notice) is bool(
        st._MIGRATION_SCAN_STATE.get("retry_scheduled")
    )


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="POSIX ownership")
@pytest.mark.parametrize("owned", [True, False])
def test_a_media_recovery_folder_that_refuses_chmod_is_used_only_when_owned(
    transfer,
    media_host,
    monkeypatch,
    owned,
):
    """FAT and exFAT volumes refuse chmod, and so does another account's folder.

    The first can never be tightened, so refusing it would pause media sync for
    good. The second is no place for a copy of the save.
    """
    import errno

    _make_save(media_host.media / "ankimon.db", pokemon=5)
    store = st._recovery_store(media_host.media)
    chmod, getuid = Path.chmod, os.getuid

    def fixed_permissions(self, mode, *args, **kwargs):
        if self == store:
            raise PermissionError(errno.EPERM, "Operation not permitted", str(self))
        return chmod(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "chmod", fixed_permissions)
    if not owned:
        monkeypatch.setattr(os, "getuid", lambda: getuid() + 1)

    monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
    st.start_media_migration(None, _Logger())
    media_host.finish()

    assert bool(list(store.iterdir())) is owned
    assert media_host.pm.media_syncing_enabled() is owned
    if not owned:
        notice = _pause_notice()
        assert "Operation not permitted" in notice
        assert "locking" not in notice


@pytest.mark.skipif(
    os.name == "nt", reason="creating symlinks needs privileges on Windows"
)
def test_a_linked_media_recovery_store_is_not_searched_for_rescues(
    transfer, media_host, tmp_path
):
    """A save behind a link would be ranked and offered for installation.

    That holds for a linked folder and for a linked copy inside a real one.
    """
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    planted = _make_save(
        elsewhere / st._protected_copy_name("ankimon.db", "0" * 32), pokemon=99
    )
    store = st._recovery_store(media_host.media)
    store.symlink_to(elsewhere, target_is_directory=True)
    assert st._recovery_candidate_paths(media_host.media, "ankimon.db") == []

    store.unlink()
    store.mkdir()
    (store / planted.name).symlink_to(planted)
    assert st._recovery_candidate_paths(media_host.media, "ankimon.db") == []


@pytest.mark.skipif(
    os.name == "nt", reason="creating symlinks needs privileges on Windows"
)
def test_browse_does_not_open_or_change_a_linked_recovery_folder(
    transfer, tmp_path, monkeypatch
):
    """mkdir, chmod and the file manager would all act on wherever the link points."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    elsewhere.chmod(0o755)
    (transfer.active.parent / "ankimon_recovery").symlink_to(
        elsewhere, target_is_directory=True
    )
    opened = []
    monkeypatch.setattr(
        sys.modules["aqt.utils"],
        "openFolder",
        lambda path: opened.append(path),
        raising=False,
    )

    st.browse_recovered_saves()

    assert opened == []
    assert elsewhere.stat().st_mode & 0o777 == 0o755
    assert "is a link" in st.showWarning.call_args.args[0]


@pytest.mark.skipif(
    os.name == "nt", reason="creating symlinks needs privileges on Windows"
)
@pytest.mark.parametrize("readable", [True, False])
def test_a_linked_copy_in_the_media_recovery_store_is_never_adopted(
    transfer,
    media_host,
    tmp_path,
    readable,
):
    """A link holds a copy's name, but its bytes live wherever it points.

    Adopting it as the protected copy, or as the raw archive, would release the
    media-sync guard over a copy outside the store and offer it as a rescue.
    """
    source = media_host.media / "ankimon.db"
    if readable:
        _make_save(source, pokemon=5)
    else:
        source.write_bytes(b"unreadable database" * 100)

    def kept():
        result = st._protect_bare_saves(media_host.media)
        return result["protected"][source] if readable else result["archives"][0]

    first = kept()
    outside = tmp_path / "outside"
    outside.write_bytes(first.read_bytes())
    first.unlink()
    first.symlink_to(outside)

    again = kept()

    assert not again.is_symlink()
    assert again.parent == first.parent
    assert again != first


@pytest.mark.skipif(
    os.name == "nt", reason="creating symlinks needs privileges on Windows"
)
def test_a_linked_media_recovery_store_keeps_the_scan_armed(
    transfer, media_host, tmp_path
):
    """Refused is not empty: the copies behind the link were never read.

    Settling as empty would never look again, so after the link is replaced
    with an ordinary folder its copies would never be offered.
    """
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    st._recovery_store(media_host.media).symlink_to(elsewhere, target_is_directory=True)

    result = st._migration_scan(media_host.media, transfer.active)

    assert result["outcome"] == "armed"
    assert any("is a link" in message for _, message in result["log"])


def test_a_junction_is_refused_wherever_a_linked_recovery_folder_is(
    transfer, media_host, monkeypatch
):
    """A junction is not a symlink, so every recovery-folder check asks about both."""
    from Ankimon import save_import

    store = st._recovery_store(media_host.media)
    pre_import = transfer.active.parent / "ankimon_recovery"
    store.mkdir(exist_ok=True)
    pre_import.mkdir(exist_ok=True)
    monkeypatch.setattr(
        save_import, "_is_junction", lambda path: Path(path) in (store, pre_import)
    )
    opened = []
    monkeypatch.setattr(
        sys.modules["aqt.utils"],
        "openFolder",
        lambda path: opened.append(path),
        raising=False,
    )

    for create in (False, True):
        with pytest.raises(OSError, match="is a link"):
            st._recovery_store(media_host.media, create=create)
    st.browse_recovered_saves()

    assert opened == []
    assert "is a link" in st.showWarning.call_args.args[0]


@pytest.mark.parametrize("bare_save", [False, True])
def test_checking_a_settled_profile_lists_collection_media_only_on_the_worker(
    transfer,
    media_host,
    monkeypatch,
    bare_save,
):
    """Profile open and every media-sync stop start this on the GUI thread.

    Confirming that a settled profile was still settled listed collection.media
    there four times -- twice for the fingerprint in the throttle key and twice
    more to compare it with the settled one -- and a scan's callback listed it
    twice again. A folder of tens of thousands of cards' media stalled the GUI
    for about a third of a second on every sync, whether or not the profile ever
    had the removed feature on. Only the two fixed save names are looked at there.
    """
    if bare_save:
        _make_save(media_host.media / "ankimon.db", pokemon=1)
    for index in range(20):
        (media_host.media / f"card-{index}.jpg").write_bytes(b"image")
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()

    gui = threading.get_ident()
    listings = []

    def counted(name, real):
        def listing(*args, **kwargs):
            listings.append((name, threading.get_ident()))
            return real(*args, **kwargs)

        return listing

    monkeypatch.setattr(Path, "glob", counted("glob", Path.glob))
    monkeypatch.setattr(Path, "iterdir", counted("iterdir", Path.iterdir))
    monkeypatch.setattr(os, "scandir", counted("scandir", os.scandir))
    monkeypatch.setattr(os, "listdir", counted("listdir", os.listdir))

    # File > Switch Profile and back: profile open arms the guard, then scans.
    st.guard_media_saves_now(_Logger())
    st.start_media_migration(None, _Logger())
    assert [name for name, thread in listings if thread == gui] == []
    assert media_host.pm.media_syncing_enabled() is True
    while media_host.queued:
        media_host.finish()

    assert [name for name, thread in listings if thread == gui] == []
    assert [name for name, thread in listings if thread != gui], (
        "nothing checked the folder"
    )
    assert media_host.pm.media_syncing_enabled() is True
    assert st._MIGRATION_SCAN_STATE["running"] is False


def test_a_save_that_lands_after_a_profile_settled_is_still_scanned(
    transfer,
    media_host,
    monkeypatch,
):
    """Whichever thread confirms a settled profile, it must still see a newcomer.

    A media sync can bring an older client's copy under a legacy name long after
    the profile settled. Answering "settled" from the two fixed names alone would
    leave it unscanned until Anki restarted. The scan's callback lists nothing on
    the GUI thread either.
    """
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()
    scans = []
    scan = st._migration_scan

    def recorded(*args, **kwargs):
        scans.append(args)
        return scan(*args, **kwargs)

    monkeypatch.setattr(st, "_migration_scan", recorded)

    st.start_media_migration(None, _Logger())
    while media_host.queued:
        media_host.finish()
    assert scans == []

    _make_save(
        media_host.media / "_addons21_ankimon.db", pokemon=42, badges=8, history=99
    )
    gui, listings = threading.get_ident(), []

    def counted(real):
        def listing(*args, **kwargs):
            listings.append(threading.get_ident())
            return real(*args, **kwargs)

        return listing

    monkeypatch.setattr(Path, "glob", counted(Path.glob))
    monkeypatch.setattr(os, "scandir", counted(os.scandir))
    monkeypatch.setattr(os, "listdir", counted(os.listdir))
    st.start_media_migration(None, _Logger())
    while media_host.queued:
        media_host.finish()
    assert len(scans) == 1
    assert listings and gui not in listings


def test_a_media_sync_stop_does_not_pause_a_settled_profile_while_its_check_runs(
    transfer,
    media_host,
    media_syncer,
):
    """Every media-sync stop starts a pass, not only a profile open.

    A save this session captured, and that is unchanged since, stays covered
    whatever the rest of the folder holds. Raising the guard for the worker's
    listing turned the media part of a sync starting in that window away on
    every stop, to be replayed afterwards as a periodic sync.
    """
    _make_save(media_host.media / "ankimon.db", pokemon=1)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()
    assert media_host.pm.media_syncing_enabled() is True

    st.start_media_migration(None, _Logger())  # media_sync_did_start_or_stop(False)
    assert len(media_host.queued) == 1
    assert media_host.pm.media_syncing_enabled() is True
    media_host.finish()

    assert media_host.pm.media_syncing_enabled() is True
    assert media_syncer == []  # nothing was turned away to replay


@pytest.mark.parametrize("stale", [False, True])
def test_a_settled_check_that_cannot_be_dispatched_warns_only_when_the_settle_is_stale(
    transfer,
    media_host,
    monkeypatch,
    stale,
):
    """Whether the settle still holds is the question the worker was dispatched for.

    A failed dispatch cannot leave it unanswered. Treating any stored settle as
    current stayed silent about a legacy save that had just landed, where a
    failed dispatch has always warned.
    """
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()
    if stale:
        _make_save(
            media_host.media / "_addons21_ankimon.db", pokemon=42, badges=8, history=99
        )

    def refused(*args, **kwargs):
        raise RuntimeError("executor stopped")

    monkeypatch.setattr(st.mw.taskman, "run_in_background", refused)
    st.showWarning.reset_mock()
    st.start_media_migration(None, _Logger())

    assert st.showWarning.called is stale
    assert st._MIGRATION_SCAN_STATE["running"] is False
    assert media_host.pm.media_syncing_enabled() is True


def test_a_failed_scan_does_not_report_a_save_this_session_captured_as_uncaptured(
    transfer,
    media_host,
    monkeypatch,
):
    """Media sync stays on for that save, so calling it uncaptured and paused is wrong twice."""
    _make_save(media_host.media / "ankimon.db", pokemon=1)
    st.start_media_migration(None, _Logger())
    media_host.finish()
    assert st._migration_done()
    _make_save(
        media_host.media / "_addons21_ankimon.db", pokemon=42, badges=8, history=99
    )

    def broken(*args, **kwargs):
        raise RuntimeError("scan failed")

    monkeypatch.setattr(st, "_migration_scan", broken)
    monkeypatch.setattr(st, "_LAST_PROTECTION_NOTICE", None)
    st.showWarning.reset_mock()
    st.start_media_migration(None, _Logger())
    work, done = media_host.queued.pop(0)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(work)
        assert isinstance(future.exception(), RuntimeError)
    done(future)

    warnings = [call.args[0] for call in st.showWarning.call_args_list]
    assert any("comparison failed" in text for text in warnings)
    assert not any(
        "Could not create a verified recovery save" in text for text in warnings
    )
    assert media_host.pm.media_syncing_enabled() is True
