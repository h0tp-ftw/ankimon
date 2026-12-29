"""Mobile/web review replay and the legacy save transfer primitives.

The mutable AnkiWeb database copy was retired in #797. Paired save sync
(pyobj/ankiweb_sync.py) defers review detection until it has inspected media.
Unpaired profiles continue to use the collection hook alone (#586).
"""

import base64
import contextlib
import errno
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable, Any

from aqt import mw, gui_hooks

from ..reviewer_notifications import reviewer_tooltip as tooltip
from ..save_import import (
    _FILE_LOCK_RETRY_DELAYS as _SYNC_LOCK_RETRY_DELAYS,
    _FILE_LOCK_WINERRORS as _SYNC_LOCK_WINERRORS,  # noqa: F401 -- tests classify with it
    _is_file_lock_error as _is_lock_error,
)


# --------------------------------------------------------------------------
# File-lock tolerance (issue #636)
# --------------------------------------------------------------------------
# On Windows, a file-sync client (OneDrive / Google Drive / Dropbox) or an
# antivirus scanner briefly opens files in the Anki folder to read/upload them.
# While such a handle is open WITHOUT FILE_SHARE_DELETE, os.replace() cannot
# rename over (or delete) the file and raises PermissionError [WinError 5], or
# the sharing/lock-violation variants (32/33). These holds are transient — on a
# small just-created file they typically clear within a second — so the fix is a
# bounded retry (the retry, not the message, is the primary fix), falling back
# to a single friendly, actionable message only if the lock persists.
#
# Which errors count as such a lock (``_is_lock_error``: on Windows only, a
# PermissionError or WinError 32 or 33) and the backoff between tries (~2.5 s
# worst case) are imported
# from ``save_import``. The save import's startup install has to load without
# Anki, and it retries the same locks with the same schedule.

# One friendly, actionable message reused by every manual (modal) entry point.
SYNC_LOCK_MESSAGE = (
    "Access Denied: another program is holding your Ankimon data file open, so "
    "the sync could not finish.\n\n"
    "This is usually OneDrive, Google Drive, Dropbox, or an antivirus that scans "
    "the Anki folder. Please pause it (or exclude your Anki folder from syncing) "
    "and try again.\n\n"
    "Your existing Ankimon data has NOT been changed."
)


def _retry_on_lock(op: Callable[[], Any], delays=None) -> Any:
    """Run ``op()``, retrying while it fails with a transient file-lock error,
    with a bounded backoff between tries. A non-lock error propagates
    immediately; if every attempt is exhausted the last lock error is re-raised
    for the caller to translate into a friendly message.

    A blocking lock is held by ANOTHER process (OneDrive/antivirus), so there is
    no handle of ours to reclaim here, and nothing a full-heap ``gc.collect()``
    between tries could release."""
    if delays is None:
        delays = _SYNC_LOCK_RETRY_DELAYS
    attempts = len(delays) + 1
    for i in range(attempts):
        try:
            return op()
        except OSError as e:
            if not _is_lock_error(e) or i == attempts - 1:
                raise
            time.sleep(delays[i])


def _synctmp_path(target_file: Path) -> Path:
    """Choose a path for the temp copy that ``os.replace`` will atomically rename
    over ``target_file``. Prefer the system temp dir when it is on the SAME
    volume — ``os.replace`` is only atomic within one filesystem — because it
    lives OUTSIDE the cloud-synced subtree, so OneDrive/Dropbox never opens the
    freshly-created temp file and cannot lock the rename SOURCE (the dominant
    cause of issue #636). Fall back to a sibling ``.synctmp`` in the target's own
    directory (the previous behaviour, guaranteed same-filesystem) when the temp
    dir is on a different volume or anything goes wrong."""
    fallback = target_file.with_name(target_file.name + ".synctmp")
    try:
        sys_tmp = Path(tempfile.gettempdir())
        if os.stat(sys_tmp).st_dev == os.stat(target_file.parent).st_dev:
            fd, name = tempfile.mkstemp(
                prefix="ankimon-", suffix=".synctmp", dir=str(sys_tmp)
            )
            os.close(fd)
            return Path(name)
    except Exception:
        pass
    return fallback


def _is_cross_device_error(exc: BaseException) -> bool:
    """True if ``exc`` is an OS 'not on the same filesystem' error (POSIX EXDEV /
    Windows ERROR_NOT_SAME_DEVICE 17): ``os.replace`` can't rename across
    volumes. This is NOT a lock — it means ``_synctmp_path`` put the temp on a
    different volume than the destination (an ``st_dev`` value it couldn't foresee
    as lying: cloned disks, junctions, some overlay/network mounts)."""
    return isinstance(exc, OSError) and (
        getattr(exc, "errno", None) == errno.EXDEV
        or getattr(exc, "winerror", None) == 17
    )


def _atomic_write_over(
    src: Path, dest: Path, before_replace: Callable[[], Any] = None
) -> None:
    """Copy ``src`` over ``dest`` atomically: write a temp on the same volume as
    ``dest`` (``_synctmp_path`` prefers the system temp dir, else a sibling), then
    ``os.replace`` it into place, retrying a transient OneDrive/antivirus lock so
    a lock or interruption can't leave a half-written destination (issue #636).
    ``before_replace``, if given, runs once after the copy and just before the
    replace (e.g. to close a live DB handle on ``dest`` first).

    If the chosen temp turns out to be cross-device — an ``st_dev`` match that
    ``_synctmp_path`` trusted but ``os.replace`` rejects with EXDEV / WinError 17
    — retry once via a guaranteed same-directory sibling temp, so the atomic
    replace still completes instead of surfacing a spurious traceback (the old
    plain ``shutil.copy2`` never hit this because it wrote straight to ``dest``)."""
    # Reap a same-named sibling orphaned by an earlier crash between copy and
    # replace, so a stray '<dest>.synctmp' can't accumulate in — and, for an
    # export into collection.media, be uploaded to AnkiWeb from — the dest dir.
    sibling = dest.with_name(dest.name + ".synctmp")
    try:
        sibling.unlink(missing_ok=True)
    except Exception:
        pass

    tmp = _synctmp_path(dest)
    try:
        shutil.copy2(src, tmp)
        if before_replace is not None:
            before_replace()
        try:
            _retry_on_lock(lambda: os.replace(tmp, dest))
        except OSError as e:
            if not _is_cross_device_error(e) or tmp == sibling:
                raise
            try:
                shutil.copy2(src, sibling)
                _retry_on_lock(lambda: os.replace(sibling, dest))
            finally:
                try:
                    sibling.unlink(missing_ok=True)
                except Exception:
                    pass
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass


def _verify_sqlite_integrity(db_file: Path, timeout: float = 30.0) -> bool:
    """True only if ``db_file`` is a readable, non-empty Ankimon SQLite DB that
    passes a quick integrity check and carries the core ``captured_pokemon``
    table. Guards the live save against being overwritten by a truncated /
    corrupt / foreign file — whether that file came from the media folder or
    from a file the user picked in the Import dialog.

    ``timeout`` bounds the wait on a locked file. It used to be unset, which is
    sqlite3's 5 s default — and when the media migration still ran on the
    profile-open stack, a single locked save visibly froze Anki's startup.
    User-initiated Import/Export wait the full 30 s; the migration passes
    ``save_transfer.MIGRATION_PROBE_TIMEOUT`` and rescans later instead.
    """
    try:
        db_file = Path(db_file)
        if not db_file.is_file() or db_file.stat().st_size < 512:
            return False
        import sqlite3
        from ..save_import import _sqlite_uri

        # A percent-encoded read-only URI, so a profile path with spaces or
        # unicode (e.g. C:\Users\John Doe\...) or on a network share
        # (\\server\share\...) opens — a raw f-string URI, or as_uri()'s
        # server-in-the-authority form, would fail to open a perfectly valid
        # DB and wrongly refuse the import.
        uri = _sqlite_uri(db_file, "ro")
        conn = sqlite3.connect(uri, uri=True, timeout=timeout)
        # connect(timeout=) bounds only the wait for a LOCK. PRAGMA quick_check
        # scans the whole database, so on a big enough save it can run well past
        # `timeout` with no lock involved at all. A progress handler is the only
        # real wall-clock bound: SQLite calls it every N VM instructions and
        # aborts the statement when it returns non-zero, which surfaces as
        # OperationalError and is caught below as "could not read this file" —
        # leaving the migration armed to retry rather than concluding anything.
        _deadline = time.monotonic() + timeout
        conn.set_progress_handler(
            lambda: 1 if time.monotonic() > _deadline else 0, 2000
        )
        try:
            row = conn.execute("PRAGMA quick_check;").fetchone()
            if not row or str(row[0]).lower() != "ok":
                return False
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            return "captured_pokemon" in tables
        finally:
            conn.close()
    except Exception:
        return False


class AnkimonDataSync:
    """Save-file primitives shared by the manual save transfer and the
    sync-removal migration.

    This class NO LONGER SYNCS ANYTHING. It used to drive an automatic
    bidirectional copy of ``user_files/ankimon.db`` through Anki's media folder;
    that path is gone (see this module's docstring). What survives here is the
    part that was hard-won and is still correct: the legacy ``config.obf``
    obfuscation helpers that ``settings.py`` still needs to read a pre-SQLite
    config, the integrity gate, and the live-DB quiescence that
    ``pyobj/save_transfer.py`` holds while a rescue checks the local save has
    not changed. An import stages its save for the next start, so nothing here
    replaces the live file. The atomic copy with its Windows file-lock tolerance
    (issue #636) is the module-level ``_atomic_write_over``.
    """

    _OBFUSCATION_KEY = "H0tP-!s-N0t-4-C@tG!rL_v2"

    def _obfuscate_data(self, data: dict) -> str:
        """Obfuscates dictionary data into a string."""
        json_str = json.dumps(data)
        obfuscated_bytes = bytearray()
        key_bytes = self._OBFUSCATION_KEY.encode("utf-8")
        for i, byte in enumerate(json_str.encode("utf-8")):
            obfuscated_bytes.append(byte ^ key_bytes[i % len(key_bytes)])
        return base64.b64encode(obfuscated_bytes).decode("utf-8")

    def _deobfuscate_data(self, obfuscated_str: str) -> dict:
        """De-obfuscates string back into a dictionary."""
        new_separator = "---DATA_START---"
        old_separator = "\n---"

        if new_separator in obfuscated_str:
            parts = obfuscated_str.split(new_separator)
            obfuscated_data = parts[1]
        elif old_separator in obfuscated_str:
            parts = obfuscated_str.split(old_separator)
            obfuscated_data = parts[1]
        else:
            obfuscated_data = obfuscated_str  # Fallback for old format

        obfuscated_bytes = base64.b64decode(obfuscated_data)
        deobfuscated_bytes = bytearray()
        key_bytes = self._OBFUSCATION_KEY.encode("utf-8")
        for i, byte in enumerate(obfuscated_bytes):
            deobfuscated_bytes.append(byte ^ key_bytes[i % len(key_bytes)])
        return json.loads(deobfuscated_bytes.decode("utf-8"))

    def _close_live_db_connection(
        self, target_file: Path, *, required: bool = False
    ) -> bool:
        """Close the live DB when it targets ``target_file``."""
        try:
            from ..services import services

            db = services.db
            if db is None:
                return True
            db_path = getattr(db, "db_path", None)
            if (
                db_path is None
                or Path(db_path).resolve() != Path(target_file).resolve()
            ):
                return True
            closed = bool(db.close(2.0))
            if required and not closed:
                raise RuntimeError(
                    "Database replacement aborted because active operations did not finish"
                )
            return closed
        except Exception:
            if required:
                raise
            return False

    @contextlib.contextmanager
    def _quiesce_live_db_connection(self, target_file: Path):
        """Close the live save's connections and hold new ones off for the block.

        Yields whether they all closed in time. The media rescue holds it only
        while it checks that the local save's digest still matches the one
        taken when the rescue was offered, so nothing writes to the save while
        it is read. Nothing replaces the file under it: the import is staged
        for the next start. A ``target_file`` that is not the live save yields
        True untouched; a DB manager without ``quiesce`` gets a plain close,
        which cannot hold new connections off.
        """
        from ..services import services

        db = services.db
        db_path = getattr(db, "db_path", None) if db is not None else None
        if (
            db is None
            or db_path is None
            or Path(db_path).resolve() != Path(target_file).resolve()
        ):
            yield True
            return

        quiesce = getattr(db, "quiesce", None)
        if quiesce is None:
            closed = bool(db.close(2.0))
            yield closed
            return

        with quiesce(2.0) as closed:
            yield closed

    @staticmethod
    def _verify_sqlite_integrity(db_file: Path, timeout: float = 30.0) -> bool:
        """Delegates to the module-level ``_verify_sqlite_integrity``.

        Kept as a method so callers and tests that reach for
        ``AnkimonDataSync._verify_sqlite_integrity`` keep working, while
        ``save_transfer`` can import the plain function without constructing an
        ``AnkimonDataSync`` (which needs a loaded Anki profile).
        """
        return _verify_sqlite_integrity(db_file, timeout=timeout)


# Global instance for easy access - but will be lazy initialized
_ankimon_sync_instance = None

# One-shot guard so a persistent mobile-detection failure surfaces a tooltip
# once per session instead of spamming it on every sync.
_mobile_detection_warned = False

# Reload safety (F31): the (hook, handler) pairs this module last registered,
# stored on the services registry so they survive a re-execution of this module
# (unlike a module-level flag) and can be removed before re-appending. The KEY
# STRING must not change: an add-on reload from a pre-removal version stored the
# old two-hook tuple under this exact name, and reading it back is the only way
# that version's ``sync_will_start`` handler gets unregistered.
_SYNC_HOOK_RECORD = "_ankimon_sync_hook_handlers"


def get_ankimon_sync() -> AnkimonDataSync:
    """Get the global AnkimonDataSync instance, creating it if needed."""
    global _ankimon_sync_instance
    if _ankimon_sync_instance is None:
        _ankimon_sync_instance = AnkimonDataSync()
    return _ankimon_sync_instance


def schedule_mobile_sync(callback, reason):
    """Retry GUI mobile work after Anki and any existing replay become idle."""
    from ..background_ops import call_when_anki_idle
    from ..functions.mobile_sync import MobileSyncBusy
    from ..services import services

    expected_db = services.db
    expected_col = services.col if services.col is not None else mw.col

    def attempt():
        current_col = services.col if services.col is not None else mw.col
        if services.db is not expected_db or current_col is not expected_col:
            return
        try:
            callback()
        except MobileSyncBusy:
            call_when_anki_idle(attempt, reason=reason, delay_ms=100)

    call_when_anki_idle(attempt, reason=reason)


def setup_ankimon_sync_hooks(
    settings_obj, logger, *, before_detection=None, save_sync=None
):
    """Register the post-sync hook that turns mobile/web reviews into battles.

    Registered UNCONDITIONALLY (not gated on any setting) so that mobile-review
    detection actually runs for every user. Mobile reviews arrive via Anki's own
    AnkiWeb COLLECTION sync, so gating detection behind the old
    ``misc.ankiweb_sync`` file-sync toggle (default False, and never
    auto-enabled) meant ``on_sync_did_finish`` was never attached and a
    mid-session sync never turned phone reviews into battles — the regression
    #586 fixed. The block inside keeps its own narrower guard and self-gates on
    ``mobile.enabled``.
    """
    from ..services import services

    def approved_reviews():
        # A later sync may deliver peer reviews before its media. Recheck the
        # approval on every idle or replay-lock retry, even on the same save.
        number = save_sync.scan_number
        identity = services.db.identity_token()

        def attempt():
            if (
                number == save_sync.scan_number
                and identity == services.db.identity_token()
            ):
                process_reviews(approved=True)

        schedule_mobile_sync(attempt, "mobile reviews after AnkiSync")

    def on_sync_did_finish():
        if save_sync and save_sync.active():
            save_sync.scan()
        # Collection sync alone is sufficient for either unpaired save.
        schedule_mobile_sync(process_reviews, "mobile reviews after sync")

    if save_sync:
        save_sync.resume_reviews = approved_reviews

    def process_reviews(*, approved=False):
        """Detect mobile reviews on the GUI once Anki is idle."""
        if save_sync and getattr(save_sync, "closing", False) is True:
            return
        # === Mobile-review sync engine (F29): dual-DB detection + queueing ===
        # Runs regardless of the AnkiWeb-config auto-sync toggle below — mobile
        # review detection is independent of Ankimon-config file syncing.
        try:
            db = services.db
            if db is None:
                return
            current = db.db_path
            other = current.with_name(
                "ankimonDEV.db" if current.name == "ankimon.db" else "ankimon.db"
            )
            pairing = getattr(save_sync, "pairing", None)
            process_active = (
                current != pairing
                and bool(save_sync and save_sync.active()) == approved
            )
            process_other = (
                not approved
                and other != pairing
                and other.is_file()
                and not (save_sync and save_sync.paired(other))
            )
            if not process_active and not process_other:
                return
            if (
                process_active
                and before_detection is not None
                and before_detection() is False
            ):
                return
            col = services.col if services.col is not None else mw.col
            if col is not None and settings_obj.get("mobile.enabled", True):
                from ..functions.mobile_sync import (
                    detect_mobile_reviews,
                    get_desktop_session_revlog_ids,
                    clear_desktop_session,
                    mobile_sync_guard,
                    persist_resolved_desktop_card_ids,
                    replay_in_progress,
                    review_window_watermark,
                    MOBILE_QUEUE_CAP,
                )
                from ..menu_buttons import update_mobile_badge
                from ..save_import import rebase_after_import

                queued = {}
                cap_warnings = []

                def _cap_mobile(reviews):
                    # Bound each queueing pass to the same MOBILE_QUEUE_CAP the
                    # startup pass (process_mobile_reviews_after_sync) applies, so
                    # a huge backlog is handled consistently regardless of which
                    # trigger fires first. Keep the newest N (list is ASC) and
                    # warn — the dropped oldest are permanently discarded.
                    if len(reviews) > MOBILE_QUEUE_CAP:
                        discarded = len(reviews) - MOBILE_QUEUE_CAP
                        msg = (
                            f"Mobile sync: {len(reviews)} new reviews exceed the "
                            f"{MOBILE_QUEUE_CAP} system cap — the {discarded} oldest "
                            f"were discarded and will not become mobile battles."
                        )
                        cap_warnings.append(msg)
                        return reviews[-MOBILE_QUEUE_CAP:]
                    return reviews

                # Keep the live save's identity stable while its media scan is
                # in flight. A switch and switch back would retire that scan.
                with mobile_sync_guard():
                    desktop_ids = get_desktop_session_revlog_ids(col)
                    max_revlog_id = col.db.scalar("SELECT MAX(id) FROM revlog")

                    with contextlib.ExitStack() as stack:
                        sibling = None
                        if process_other:
                            from .database_manager import AnkimonDB
                            from ..save_import import refuse_to_open_over_journals

                            refuse_to_open_over_journals(other)
                            sibling = stack.enter_context(
                                contextlib.closing(AnkimonDB(logger, db_path=other))
                            )
                        if sibling is not None and process_active and not approved:
                            desktop_ids |= sibling.get_desktop_processed_revlog_ids()

                        def enqueue(save):
                            rebase_after_import(save, col)
                            own_desktop_ids = (
                                save.get_desktop_processed_revlog_ids()
                                if (save is not db or not approved)
                                else set()
                            )
                            excluded = desktop_ids | own_desktop_ids
                            boundary = save.get_mobile_watermark()
                            if save is db or not approved:
                                persist_resolved_desktop_card_ids(save, col, boundary)
                            if not approved:
                                missing = [
                                    r_id
                                    for r_id in desktop_ids
                                    if r_id > boundary and r_id not in own_desktop_ids
                                ]
                                if missing:
                                    save.record_desktop_processed_reviews(missing)
                            # Already-queued and resolved battles above the watermark
                            # must stay excluded while the lookback window stays open.
                            # For linked saves, a second desktop may also have paid
                            # these reviews, so keep the shared boundary behind any
                            # unclaimed answers.
                            known = save.execute(
                                "SELECT revlog_id, resolved FROM pending_mobile_battles WHERE revlog_id>?",
                                (boundary,),
                            ).fetchall()
                            excluded = excluded.union(row[0] for row in known)
                            reviews = detect_mobile_reviews(col, boundary, excluded)
                            if approved:
                                # Leave excess reviews in Anki for a later pass.
                                # Never turn a queue limit into a permanent skip.
                                if reviews:
                                    room = max(
                                        0,
                                        MOBILE_QUEUE_CAP
                                        - save.get_pending_mobile_count(),
                                    )
                                    if room:
                                        queued[save.db_path.name] = (
                                            save.queue_mobile_battles(reviews[:room])
                                        )
                                else:
                                    from ..save_sync import paired_review_boundary

                                    last = paired_review_boundary(
                                        boundary, desktop_ids, known
                                    )
                                    if last > boundary:
                                        save.set_mobile_watermark(last)
                                return
                            discarded_max_id = None
                            if reviews:
                                if len(reviews) > MOBILE_QUEUE_CAP:
                                    discarded_max_id = reviews[-MOBILE_QUEUE_CAP - 1][
                                        "id"
                                    ]
                                reviews = _cap_mobile(reviews)
                                queued[save.db_path.name] = save.queue_mobile_battles(
                                    reviews
                                )
                            new_watermark = review_window_watermark(
                                boundary,
                                max_revlog_id,
                                discarded_max_id=discarded_max_id,
                            )
                            if new_watermark > boundary:
                                save.set_mobile_watermark(new_watermark)

                        if process_active:
                            enqueue(db)
                        if sibling is not None:
                            enqueue(sibling)

                # Clear desktop session to prevent indefinite exclusion-set accumulation
                if process_active:
                    clear_desktop_session()

                # A warning opens a nested Qt event loop. Release the lock first.
                for message in cap_warnings:
                    try:
                        logger.log_and_showinfo("warning", message)
                    except Exception:
                        logger.log("warning", message)

                # Always update the badge with the TOTAL pending count of the active DB
                total_pending = db.get_pending_mobile_count()
                update_mobile_badge(total_pending)

                msg_parts = [
                    f"{queued[name]} in {label}"
                    for name, label in (
                        ("ankimon.db", "Normal"),
                        ("ankimonDEV.db", "Dev"),
                    )
                    if queued.get(name)
                ]

                if msg_parts:
                    resolution_mode = settings_obj.get(
                        "mobile.resolution_mode", "manual"
                    )

                    # A peer's revlog rows can arrive before its media. Until
                    # its ledger arrives they look identical to phone reviews.
                    automatic = (
                        process_active
                        and resolution_mode == "auto"
                        and not (save_sync and save_sync.active())
                    )
                    # A sync must not finish the battles of a paused replay.
                    if automatic and not replay_in_progress(db):
                        try:
                            from ..ankimon_items_web.shop_obj import MobileBridge

                            bridge = MobileBridge(mw)
                            result = bridge.resolveAll()
                            if result.get("success"):
                                xp_gained = result.get("xp_gained", 0)
                                cash_gained = result.get("cash_gained", 0)
                                caught_list = result.get("caught_list", [])
                                resolved = result.get("resolved", 0)
                                caught_names = [p["name"] for p in caught_list]
                                caught_str = (
                                    f" Caught: {', '.join(caught_names)}."
                                    if caught_names
                                    else ""
                                )
                                battles = "battle" if resolved == 1 else "battles"
                                # A battle that ran out of reviews keeps them.
                                kept = result.get("unfinished_reviews", 0)
                                if kept and not resolved:
                                    tooltip(
                                        f"⚔ Mobile/web reviews synced: {', '.join(msg_parts)}! "
                                        "They can't finish a battle yet, so they wait in the queue."
                                    )
                                else:
                                    kept_str = (
                                        f" The last battle isn't over, so {kept} "
                                        f"{'review waits' if kept == 1 else 'reviews wait'} in the queue."
                                        if kept
                                        else ""
                                    )
                                    tooltip(
                                        f"⚔ Auto-resolved {resolved} mobile/web {battles}! +{xp_gained:,} XP, +{cash_gained:,}¥.{caught_str}{kept_str}"
                                    )
                                logger.log(
                                    "info",
                                    f"Auto-resolved {resolved} mobile/web {battles} on active DB. +{xp_gained:,} XP, +{cash_gained:,}¥.{caught_str} Kept for an unfinished battle: {kept}.",
                                )
                            else:
                                error_msg = result.get("error", "Unknown error")
                                tooltip(
                                    f"⚠ Auto-resolve failed: {error_msg}. Please resolve manually."
                                )
                                logger.log("error", f"Auto-resolve failed: {error_msg}")
                        except Exception as ex:
                            tooltip(
                                f"⚠ Auto-resolve error: {ex}. Please resolve manually."
                            )
                            logger.log("error", f"Auto-resolve error: {ex}")
                    else:
                        next_step = (
                            "Auto-resolve is waiting for the replay you paused. "
                            "Finish it in Ankimon → Mobile & Web Reviews."
                            if automatic
                            else "Open Ankimon → Mobile & Web Reviews to resolve."
                        )
                        tooltip(
                            f"⚔ Mobile/web reviews synced: {', '.join(msg_parts)}! {next_step}"
                        )
                        logger.log(
                            "info",
                            f"Mobile/web reviews synced: {', '.join(msg_parts)}. Total active pending: {total_pending}.",
                        )
                logger.log(
                    "info",
                    f"Mobile review detection complete. Active DB: {db.db_path.name}",
                )
                try:
                    from ..events import events

                    events.emit("stats_changed")
                    from ..singletons import notify_stats_changed

                    notify_stats_changed()
                except Exception:
                    pass
            elif approved:
                # Even with detection disabled an existing queue can be unlocked.
                services.ui.refresh_mobile()
        except Exception as e:
            from ..functions.mobile_sync import MobileSyncBusy

            if isinstance(e, MobileSyncBusy):
                raise
            logger.log("error", f"Mobile review detection failed: {e}")
            # Surface a hard failure to the user ONCE per session — a silent log
            # is exactly what hid the original "sync not working" bug. Guarded so
            # a persistent failure can't spam a tooltip on every sync.
            global _mobile_detection_warned
            if not _mobile_detection_warned:
                _mobile_detection_warned = True
                try:
                    tooltip(
                        "Ankimon: couldn't process mobile reviews after sync — see "
                        "the Ankimon log. Your card reviews themselves are unaffected."
                    )
                except Exception:
                    pass
        # === END mobile-review sync engine ===

    # Reload safety (F31 registry-anchored guard): a second boot in the same
    # Anki session (the F26 branch self-updater reloading add-on code, or any
    # re-run of register_profile_hooks) must not stack a second
    # on_sync_did_finish — that would double the dual-DB queueing pass, double
    # the tooltip, and in auto mode fire MobileBridge.resolveAll() twice per
    # sync. Remove the previously recorded handlers first; gui_hooks' remove()
    # tolerates already-absent callbacks, and the closure above is a NEW object
    # each call, so only the stored originals can be found and removed.
    #
    # The record KEY is deliberately unchanged across this refactor. An add-on
    # reload from a pre-removal version stored a 2-tuple here including the old
    # ``sync_will_start`` handler; reading the same key is what lets that stale
    # handler be unregistered instead of being left attached to a module whose
    # file-sync functions no longer exist.
    for hook, handler in getattr(services, _SYNC_HOOK_RECORD, ()):
        hook.remove(handler)

    _handlers = ((gui_hooks.sync_did_finish, on_sync_did_finish),)
    for hook, handler in _handlers:
        hook.append(handler)
    setattr(services, _SYNC_HOOK_RECORD, _handlers)

    logger.log("info", "Ankimon mobile-review sync hook registered")
    return on_sync_did_finish
