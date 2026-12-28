"""Anki lifecycle and user decisions for the opt-in save transport."""

import hashlib
import os
from concurrent.futures import TimeoutError as WorkerTimeout
from pathlib import Path

from ..background_ops import call_when_anki_idle, run_in_background
from ..events import events
from ..functions.encounter_persistence import encounter_revision, live_encounter
from ..functions.mobile_sync import mobile_sync_guard
from ..save_import import ImportStagedError, pending_import_info, reserve_save_operation
from ..save_sync import SyncStore, automatic_enabled, pairing_path
from ..services import services
from ..sync_code import collection_seed
from ..ui_port import BACK

_PENDING_SYNC = object()
_WATCH = "AnkiSync, whether Anki gave up the sync"

# What the red strip in the reviewer says, and its tip
# It isn't updated on every card, so it must stay true when the player goes on.
_LOST = "What you do here from now on is lost if you pick the other save."
_RESTART = "Restart Anki before you play on"
NEWER = _RESTART, f"Your other computer has a newer save. {_LOST}"
UNDECIDED = "Choose which save to keep", _LOST
CHOSEN = _RESTART, "The save you chose loads then, but not if you play on here first."

PAUSED = (
    "Anki can’t sync media until Ankimon has copied an old save from your media "
    "folder. Try again in a moment."
)

KEPT = 4  # Earlier saves that stay when the player clears them: one page
LIMIT = 50  # Earlier saves before Ankimon clears the oldest by itself


class _BattleChanged(RuntimeError):
    """The game moved on while a worker was reading its snapshot."""


class _SyncUnfinished(RuntimeError):
    """Anki stopped before both parts of a sync were done. ``retry`` starts it again."""

    def __init__(self, retry, message="Anki didn’t finish syncing."):
        super().__init__(message)
        self.retry = retry


def _account(profile):
    user = (profile.get("syncUser") or "").strip()
    server = (profile.get("customSyncUrl") or "").rstrip("/")
    return hashlib.sha256(
        repr((user if server else user.casefold(), server)).encode()
    ).hexdigest()


def _owner(folder, account):
    return hashlib.sha256((str(folder.resolve()) + account).encode()).hexdigest()


def _check_profile(mw, profile):
    from .save_transfer import media_sync_wanted

    if getattr(mw, "restoring_backup", False):  # Until Anki or the profile closes
        raise ValueError("You restored an Anki backup. Restart Anki to use AnkiSync.")
    if not mw.pm.sync_auth():
        raise ValueError("Sign in to sync in Anki first.")
    if not profile.get("syncUser"):
        raise ValueError(
            "Anki doesn’t know your account name. Log out of sync in Anki’s "
            "preferences, then sign in again."
        )
    # Not Anki's own question: Ankimon answers that one with no during a pause.
    if not media_sync_wanted(mw.pm):
        raise ValueError("Turn on media sync in Anki’s preferences first.")


def _media_paused(mw):
    from .save_transfer import media_sync_paused

    return media_sync_paused(mw.pm)


def _same_profile(profile, account, *, disconnect=False):
    return account == _account(profile) and (
        disconnect or (profile.get("syncKey") and profile.get("syncMedia", True))
    )


def _exclusive(task):
    """Do not race an import, a restore or a paused mobile replay."""
    lease = reserve_save_operation()
    try:
        with mobile_sync_guard(wait=False):
            return task(lease)
    finally:
        lease.release()


def _publication_hook(mw, hooks, send):
    # In Anki 2.1.66 sync_will_start fires AFTER the media worker starts.
    # Its media-start hook runs just before the worker is submitted instead.
    if hasattr(mw.media_syncer, "start_monitoring"):
        return hooks.sync_will_start, send
    return (
        hooks.media_sync_did_start_or_stop,
        lambda running: send() if running else None,
    )


def _media_completed(syncer):
    # Anki fires the stop hook on failure too, then records the result in
    # the user's language. Read it only after leaving that callback stack.
    from aqt.utils import tr

    result = getattr(syncer, "last_progress", None)
    if result is None and hasattr(syncer, "entries"):  # Anki 2.1.66
        entries = syncer.entries()
        result = entries[-1].entry if entries else None
    return result == tr.sync_media_complete()


def _queue_publication(mw, work, done):
    # Anki 23.10+ queues these jobs in order on the collection executor.
    # 2.1.66 has a shared pool. Give only the outgoing snapshot a bounded
    # head start there. Never wait for a GUI callback or scan on this hook.
    future = mw.taskman.run_in_background(work, done)
    if not hasattr(mw.media_syncer, "start_monitoring"):
        try:
            future.exception(timeout=0.5)
        except WorkerTimeout:
            raise TimeoutError(
                "Anki began syncing before the save was ready. Run Sync again to send it."
            ) from None


def _reviews(count):
    return "1 phone review" if count == 1 else f"{count} phone reviews"


def _comparison(view, choices, joining):
    """What the player is asked, and the option under each save, this one first.

    ``load`` is the question after picking another save than this one.
    """
    several = len(choices) > 1
    step = {
        "message": "",
        "names": ["This computer", "Other computer"],
        "options": ["Keep this save", "Use this save"],
        "load": "Load the other computer’s save?",
    }
    if several:
        others = range(1, len(choices) + 1)
        step["names"] = ["This computer", *(f"Other save {n}" for n in others)]
        step["options"] = ["Keep this save", *("Use this save" for _ in others)]
    # Nothing links this save to the shared one after a first join, a restored
    # backup or an import, so nobody can say who played. Several shared saves
    # still conflict with each other.
    if len(view.heads) == 1 and not view.base:
        first = {"reason": "first", "title": "Which save do you want to play here?"}
        if not joining:  # The shared one can come from this computer, too.
            first["names"] = ["This computer", "Shared save"]
            first["load"] = "Load the shared save?"
        return {**step, **first}
    if view.elsewhere:
        return {
            **step,
            "reason": "elsewhere",
            "title": "Your other computer has a different save",
            "message": "Pick that one to go on with it here.",
        }
    if view.conflict:
        return {
            **step,
            "reason": "conflict",
            "tone": "alarm",
            "title": "Merge Conflict",
            "message": f"You played on {'several' if several else 'both'} computers. "
            "Pick one save to keep.",
        }
    if view.overlap:
        return {
            **step,
            "reason": "overlap",
            "title": f"Keep {_reviews(view.overlap)}?",
            "message": "The save on your other computer has already moved past "
            + ("it." if view.overlap == 1 else "them."),
            "options": ["Keep it", "Drop it"]
            if view.overlap == 1
            else ["Keep them", "Drop them"],
            "load": f"Drop {_reviews(view.overlap)}?",
        }
    if view.incoming:
        return {
            **step,
            "reason": "incoming",
            "title": "Your other computer has a newer save",
        }
    return {
        "reason": "unpublished",
        "title": "Share your new progress?",
        "message": "",
        "names": ["This computer", "Last shared"],
        "options": ["Share this save", "Go back to this"],
        "load": "Go back to the last shared save?",
    }


def _standing(view):
    """The shared save in a few words, a second line, and whether to compare it."""
    if not view.heads:
        return "No shared save has arrived", "", True
    if view.elsewhere:
        return "Your other computer has a different save", "", True
    if view.conflict:
        return "Your saves are out of sync", "", True
    if view.overlap:
        return "Your phone reviews need a choice", "", True
    if view.incoming:
        restart = "Restart Anki to load it." if view.can_receive else ""
        return "Your other computer has a newer save", restart, True
    if view.changed:
        return "You have progress to share", "Anki shares it when it syncs.", True
    return "Your shared save is up to date", "", False


class SaveSync:
    """One profile lifetime. The backup context also checks save generation."""

    def __init__(self, mw, manager):
        self.mw = mw
        self.manager = manager
        self.hooks = []
        self.seen = set()
        self.resume_reviews = None
        self.scan_number = 0
        self.closing = False
        self.paired_targets = set()
        self.out_of_sync_targets = {}  # Each with what the player can do about it
        self.pairing = None
        self.unsent = None  # The save that Anki has not sent since it was shared
        self._pending_sync = None
        self._sync_media_started = False
        self._media_ran = False
        self.mobile_ready = None
        self.mobile_compare = None
        self.mobile_wait = "Finish syncing in Anki before resolving mobile reviews."
        self.generation = getattr(services, "_background_generation", 0)

    def paired(self, path):
        # Remembered, so mobile_permission can tell when the pairing file is lost.
        if os.path.lexists(pairing_path(path)):
            self.paired_targets.add(path)
            return True
        self.paired_targets.discard(path)
        return False

    def active(self):
        return services.db is not None and self.paired(services.db.db_path)

    def _set_out_of_sync(self, target, warning):
        # Only a current comparison can establish a mismatch. Dismissing a
        # dialog or staging a save for restart leaves the live game unchanged.
        if self.out_of_sync_targets.get(target) == warning:
            return
        if warning:
            self.out_of_sync_targets[target] = warning
        else:
            del self.out_of_sync_targets[target]
        reviewer = getattr(services, "reviewer", None)
        if reviewer is not None:
            reviewer.refresh_sync_warning()

    def _ask(self, title, message, options=(), *, back=None, **details):
        """The index of the player's choice, or None. ``back`` opens the step before."""
        answer = services.ui.choose_sync(
            title,
            message,
            options,
            window="AnkiSync",
            back=back is not None,
            **details,
        )
        # The profile can close behind a question. Then nothing was decided.
        if self.closing or self.mw.col is None:
            return None
        if answer == BACK:
            back()
            return None
        return answer

    def mobile_permission(self, db):
        """Recheck the exact profile and media scan before paying any reviews.

        Safe on a worker. A new sync invalidates even an already open replay.
        """
        if self.closing or services.db is not db or self.pairing == db.db_path:
            raise ValueError("Wait for the current save operation to finish.")
        if pending_import_info(db.db_path):
            raise ValueError("Restart Anki or cancel the pending import first.")
        if not os.path.lexists(pairing_path(db.db_path)):
            if db.db_path in self.paired_targets:
                raise ValueError(
                    "Check the pairing in Ankimon → Saves & Backups → AnkiSync…"
                )
            return None
        ready = self.mobile_ready
        if not ready or ready[0] != self.scan_number or ready[1].target != db.db_path:
            raise ValueError(self.mobile_wait)
        ready[1].guard(lambda: None)
        ready[1].check_pairing()
        return ready[2]

    def _capture(self, *, disconnect=False):
        mw = self.mw
        ctx = self.manager.capture_context(require_backup_path=False)
        if ctx.target.name not in ("ankimon.db", "ankimonDEV.db"):
            raise ValueError("AnkiSync requires a normal or developer save.")
        pm = mw.pm
        folder = Path(pm.profileFolder())
        profile = pm.profile
        account = _account(profile)
        if not disconnect:
            _check_profile(mw, profile)
        revision = encounter_revision()
        col = mw.col

        def check_snapshot():
            # A capture started during a modal reward must also be refused.
            if revision is None or encounter_revision() is not revision:
                raise _BattleChanged(
                    "The battle changed during capture. Run Sync again."
                )

        def guard(operation):
            # Only plain data and the existing lifecycle locks on the worker.
            def checked():
                if (
                    getattr(services, "_save_sync", None) is not self
                    or self.generation != getattr(services, "_background_generation", 0)
                    or not _same_profile(profile, account, disconnect=disconnect)
                ):
                    raise RuntimeError(
                        "Sync account or settings changed. Please check again."
                    )
                return operation()

            return ctx.publish(checked)

        def pairing_seed(*, create):
            if self.closing or col is None:
                raise RuntimeError("Reopen this Anki profile before pairing.")
            guard(lambda: None)
            return collection_seed(col, create=create)

        return SyncStore(
            ctx.target,
            folder / "collection.media",
            _owner(folder, account),
            guard,
            account=account,
            pairing_seed=pairing_seed,
            check_snapshot=check_snapshot,
            encounter=live_encounter(
                services.db, getattr(services, "enemy_pokemon", None)
            ),
        )

    def _error(self, error, manual=False, back=None):
        """Say what went wrong. ``back`` opens the step that led to it afterwards."""
        services.logger.log("warning", f"AnkiSync: {error}")
        services.ui.refresh_mobile()
        if not manual and isinstance(error, _BattleChanged):
            services.ui.sync_notice(f"AnkiSync skipped this check. {error}")
            return
        retry = getattr(error, "retry", None)
        text = str(error)
        if isinstance(error, ImportStagedError):
            text = (
                "The save is pending, but Ankimon couldn’t clean up after it. "
                "Restart Anki, or use Cancel Pending Save Import."
            )
        elif not manual:  # It came by itself, so say where it belongs.
            text += "\n\nTo retry, open Ankimon → Saves & Backups → AnkiSync…"
        if not manual and text in self.seen:
            return
        self.seen.add(text)
        if services.ui.sync_error(text, "Try again" if retry else "") and retry:
            try:
                retry()
            except Exception as exc:
                self._error(exc, True, back)
        elif back is not None and not self.closing and self.mw.col is not None:
            back()

    def _run(
        self,
        store,
        task,
        success,
        *,
        manual=False,
        before_sync=False,
        read_only=False,
        pairing=False,
        uses_collection=False,
        back=None,
    ):
        """Serialize publication against restore/import and paused replays."""

        def work():
            store.guard(lambda: None)
            # A comparison reads a consistent snapshot and is rechecked on
            # selection. Don't let a long history scan block sync or a replay.
            if read_only:
                return task(None)
            return _exclusive(task)

        def done(future):
            if pairing:
                self.pairing = None
            if self.closing:
                if future.exception():
                    services.logger.log("warning", f"AnkiSync: {future.exception()}")
                return
            if self.mw.col is None or services._save_sync is not self:
                return
            if manual and not read_only:
                self.paired(store.target)

            def deliver():
                if (
                    self.closing
                    or services._save_sync is not self
                    or self.mw.col is None
                ):
                    return
                try:
                    result = future.result()
                    store.guard(lambda: None)
                    success(result)
                    if pairing:
                        services.ui.refresh_mobile()
                except Exception as error:
                    self._error(error, manual, back)

            call_when_anki_idle(deliver, "AnkiSync")

        if before_sync:
            _queue_publication(self.mw, work, done)
        else:
            if pairing:
                if self.pairing is not None:
                    raise RuntimeError("A pairing is already in progress.")
                self.scan_number += 1
                self.mobile_ready = None
                self.mobile_wait = (
                    "Finish syncing in Anki before resolving mobile reviews."
                )
                self.pairing = store.target
            try:
                if pairing or uses_collection:
                    # Reading or creating the pairing value must run on
                    # Anki's collection queue, serialized with normal sync.
                    self.mw.taskman.run_in_background(work, done)
                else:
                    run_in_background(work, done, taskman=self.mw.taskman)
            except Exception:
                if pairing:
                    self.pairing = None
                raise

    def before_sync(self):
        try:
            if self.active():
                self.mobile_wait = "Wait for Anki to finish syncing the game."
                self.scan_number += 1
                store = self._capture()
                self._run(
                    store, lambda _: store.publish(), self._published, before_sync=True
                )
        except Exception as exc:
            self._defer_error(exc)

    def _defer_error(self, error):
        if self.closing:
            services.logger.log("warning", f"AnkiSync: {error}")
            return
        try:
            call_when_anki_idle(lambda: self._error(error), "AnkiSync warning")
        except Exception as exc:
            services.logger.log("warning", f"AnkiSync: {error} ({exc})")

    def media_changed(self, running):
        self.mobile_wait = "Wait for Anki to finish syncing the game."
        self.scan_number += 1
        if running:
            # A later transfer can replace the logged result before we go idle.
            self._sync_media_started = self._pending_sync is not None
            self._media_ran = True
        if running and not self.closing and self.mobile_ready:
            services.ui.refresh_mobile()
        elif not running:
            self.scan()

    def close(self):
        # Anki still syncs after profile_will_close. Send the final game,
        # but don't show choices or mutate the ledger during shutdown.
        self.closing = True
        self.scan_number += 1
        self._pending_sync = None
        self.pairing = None
        for target in tuple(self.out_of_sync_targets):
            self._set_out_of_sync(target, None)

    def scan(self, *, manual=False, history=False, joining=False, back=None):
        """A stop includes errors and aborts. Inspect only what arrived."""
        try:
            if self.closing or not self.active():
                return
            self.scan_number += 1
            number = self.scan_number
            self.mobile_wait = (
                "Waiting for AnkiSync to check this game. Run Sync again if needed."
            )

            def check():
                if number != self.scan_number or services._save_sync is not self:
                    return
                try:
                    if self.mw.media_syncer.is_syncing():
                        if manual:
                            raise RuntimeError(
                                "Wait for Anki to finish syncing media, then try again."
                            )
                        return
                    if not manual and _media_paused(self.mw):
                        # Your other computer's save can still be on its way. The
                        # end of the pause starts this check again.
                        self.mobile_wait = PAUSED
                        services.ui.refresh_mobile()
                        return
                    store = self._capture()

                    def display(view):
                        if number != self.scan_number or view is None:
                            return
                        if view is _PENDING_SYNC:
                            # Reloading an add-on can replace this session
                            # without installing the save chosen for restart.
                            self._set_out_of_sync(services.db.db_path, CHOSEN)
                            return
                        if view.heads:
                            # Use the guarded live path, which may have an add-on
                            # symlink. The reviewer must not resolve paths on a card.
                            self._set_out_of_sync(
                                services.db.db_path,
                                None
                                if not view.incoming
                                else NEWER
                                if view.can_receive
                                else UNDECIDED,
                            )
                        paused = _media_paused(self.mw)
                        ready = bool(view.heads) and not view.incoming and not paused
                        if ready:
                            self.mobile_ready = (number, store, object())
                        elif paused:
                            self.mobile_wait = PAUSED
                        else:
                            self.mobile_compare = number
                            self.mobile_wait = (
                                "Restart Anki to load the newer game before resolving reviews, or compare saves here."
                                if view.can_receive
                                else "Choose which game to continue before resolving reviews."
                            )
                        if ready and not manual and store.shared > LIMIT + 1:
                            self._clear_by_itself(store)
                        if not ready or not self.resume_reviews:
                            services.ui.refresh_mobile()
                        if not manual and view.can_receive:
                            key = ("downloaded", view.heads[0].id)
                            if key not in self.seen:
                                self.seen.add(key)
                                services.ui.sync_notice(
                                    "AnkiSync downloaded an update. Restart Anki to load it.\n"
                                    "Keep playing here and you’ll choose between saves."
                                )
                        elif manual or view.incoming or not view.heads:
                            self._compare(
                                store, view, manual, history, joining=joining, back=back
                            )
                        if (
                            self.resume_reviews
                            and ready
                            and self.scan_number == number
                            and not pending_import_info(store.target)
                        ):
                            self.resume_reviews()

                    def inspect(_):
                        if not manual:
                            pending = pending_import_info(store.target)
                            if pending:
                                return (
                                    _PENDING_SYNC if "sync_guard" in pending else None
                                )
                        view = store.inspect(history=history)
                        if view.elsewhere:
                            try:
                                if _exclusive(lambda _: store.recognize(view)):
                                    view = store.inspect(history=history)
                            except Exception as exc:  # A replay runs. Ask as before.
                                services.logger.log("info", f"AnkiSync: {exc}")
                        return view

                    self._run(
                        store,
                        inspect,
                        display,
                        manual=manual,
                        read_only=True,
                        back=back,
                    )
                except Exception as exc:
                    self._error(exc, manual, back)

            call_when_anki_idle(check, "AnkiSync comparison")
        except Exception as exc:
            self._defer_error(exc)

    def menu(self):
        try:
            if self.pairing is not None:
                services.ui.sync_notice(
                    "AnkiSync is pairing this computer. Wait for it to finish."
                )
            elif self.active():
                self._open_menu()
            else:
                store = self._capture()
                self._run(
                    store,
                    lambda _: store.local(),
                    lambda local: self._setup(store, local),
                    manual=True,
                    read_only=True,
                )
        except Exception as exc:
            self._error(exc, True)

    def _setup(self, store, local):
        index = self._ask(
            "Play one game on all your computers",
            "Share your save with other computers linked to your AnkiSync account. "
            "Start on the computer that has the save you want to share.",
            ["Share this save", "Join a shared save"],
            step="menu",
            save=local.card(),
        )
        if index == 0:
            self._share(store, local)
        elif index == 1:
            code = services.ui.enter_sync_code(back=True)
            if self.closing or self.mw.col is None:
                return
            if code == BACK:
                self._setup(store, local)
            elif code:
                self._join(store, code)

    # ---- Pairing: both computers let Anki sync before anything else happens ----

    def _share(self, store, local):
        """Pair this computer, send its save, and only then show the words."""
        self._check_pairing_profile(store)
        code = store.new_code()
        self._run(
            store,
            lambda _: store.create(invitation=code),
            lambda _: self._send_first(store, code, local),
            manual=True,
            pairing=True,
        )

    def _send_first(self, store, code, local, back=None):
        self.unsent, self._media_ran = store.target, False

        def sent(words):
            self.unsent = None
            self._show_words(words, local, back)

        self._sync_then(
            store,
            # A full download can replace the collection, and with it what makes the
            # six words work. Then these are the twelve that still do.
            lambda _: store.pairing_code(),
            sent,
            retry=lambda: self._send_first(self._capture(), code, local, back),
        )

    def _show_words(self, code, local, back=None):
        words = code.split()
        self._ask(
            "Type these words on your other computer",
            "On your other computer(s), click Join. Don’t quit Anki on this computer."
            if len(words) == 6
            # A pairing from before the six words. The boxes make room for them.
            else "On your other computer(s), click Join and type all 12 words.",
            ["Done"],
            back=back,
            step="words",
            words=words,
            save=local.card() if local else None,
        )

    def _join(self, store, code):
        self._sync_then(
            store,
            lambda _: store.join(code),
            lambda _: self.scan(manual=True, joining=True),
            retry=lambda: self._join(self._capture(), code),
        )

    def _check_pairing_profile(self, store):
        # A modal dialog or sync can run a nested event loop.
        store.guard(lambda: None)
        _check_profile(self.mw, self.mw.pm.profile)
        if _account(self.mw.pm.profile) != store.account:
            raise RuntimeError("Sync account changed. Please check again.")

    def _after_media(self, store, action):
        """Reserve the pairing while Anki finishes media, then leave its hook stack."""
        self.pairing = store.target

        def ready():
            self.pairing = None
            if self.closing or self.mw.col is None or services._save_sync is not self:
                return
            try:
                self._check_pairing_profile(store)
                if self.mw.media_syncer.is_syncing():
                    raise RuntimeError("Wait for media sync to finish and try again.")
                action()
            except Exception as exc:
                self._error(exc, True)

        try:
            self.mw.media_syncer.show_diag_until_finished(
                lambda: call_when_anki_idle(ready, "AnkiSync pairing")
            )
        except Exception as exc:
            self.pairing = None
            self._defer_error(exc)

    def _sync_then(self, store, task, success, *, retry):
        """Let Anki sync. ``task`` runs on a worker only if all of it arrived."""
        if self.closing or self.mw.col is None:
            return
        self._check_pairing_profile(store)
        if self.pairing is not None:
            raise RuntimeError("A pairing is already in progress.")
        if self.mw.media_syncer.is_syncing():
            # A click during another transfer would only open the sync log.
            self._after_media(
                store, lambda: self._sync_then(store, task, success, retry=retry)
            )
            return
        if _media_paused(self.mw):
            # Anki would sync without media, and say that it finished.
            raise _SyncUnfinished(retry, PAUSED)
        # Hold mobile payouts until we know which game to use. Arm the
        # request before Anki starts media synchronously on 2.1.66.
        self.pairing = store.target
        self._pending_sync = pending = (store, task, success, retry)
        self._sync_media_started = False
        try:
            self.mw.on_sync_button_clicked()
        except Exception:
            self._pending_sync = None
            self.pairing = None
            raise

        def idle():
            # Anki asks before a full sync. When the player closes that question by its
            # title bar, the sync is over, but sync_did_finish never comes.
            if self._pending_sync is pending:
                self._pending_sync = None
                self.pairing = None
                self._error(_SyncUnfinished(retry), True)

        call_when_anki_idle(idle, _WATCH)

    def _collection_finished(self):
        if self._pending_sync is None:
            return
        store, task, success, retry = self._pending_sync
        self._pending_sync = None

        def finish():
            if not self._sync_media_started or not _media_completed(
                self.mw.media_syncer
            ):
                raise _SyncUnfinished(retry)
            col = self.mw.col
            auth = self.mw.pm.sync_auth()

            def run_if_synced(lease):
                # 2.1.66 can download media before a full collection download
                # is declined. Both paths still fire sync_did_finish.
                status = col.sync_status(auth)
                if status.required != status.NO_CHANGES:
                    raise _SyncUnfinished(retry)
                return task(lease)

            self._run(store, run_if_synced, success, manual=True, pairing=True)

        # 2.1.66 can finish media before collection sync. Newer versions
        # normally finish it afterwards. Anki calls back immediately if idle.
        self._after_media(store, finish)

    # ---- Once paired ----

    def _open_menu(self):
        """Look at the shared save first, so that the menu can say how it stands."""
        try:
            store = self._capture()
        except Exception as exc:
            # A player who is signed out can still disconnect.
            self._show_menu(None, "AnkiSync is paused", str(exc))
            return
        if self.mw.media_syncer.is_syncing():
            self._show_menu(
                None, "Anki is still syncing", "Open this again afterwards."
            )
            return
        if _media_paused(self.mw):
            self._show_menu(None, "AnkiSync is paused", PAUSED)
            return

        unsent = self.unsent == store.target
        media = unsent and self._media_ran and _media_completed(self.mw.media_syncer)
        col, auth = self.mw.col, self.mw.pm.sync_auth()

        def look(_):
            if media:  # The player can have synced without this window.
                try:
                    status = col.sync_status(auth)
                    if status.required == status.NO_CHANGES:
                        self.unsent = None
                except Exception as exc:  # Offline, so it stays unsent.
                    services.logger.log("info", f"AnkiSync: {exc}")
            try:
                view = store.inspect()
                if view.elsewhere and _exclusive(lambda _: store.recognize(view)):
                    view = store.inspect()
                return view, None
            except Exception as exc:
                return None, exc

        def show(result):
            view, error = result
            if view is None:
                self._show_menu(None, "AnkiSync is paused", str(error))
            elif self.unsent == store.target:
                self._show_menu(view, "Your save hasn’t been sent yet", "")
            else:
                self._show_menu(view, *_standing(view))

        self._run(
            store, look, show, manual=True, read_only=True, uses_collection=bool(media)
        )

    def _show_menu(self, view, title, message, compare=False):
        def back(note=""):
            self._show_menu(view, title, note or message, compare)

        entries = []
        if self.unsent == services.db.db_path:
            entries.append(("Sync now", lambda: self._find_words(view, back)))
        elif compare:
            entries.append(("Compare saves", lambda: self.scan(manual=True, back=back)))
        automatic, toggle = automatic_enabled(services.db.db_path), len(entries)
        entries += [
            ("Load newer saves at start", None),
            (
                "Earlier saves",
                lambda: self.scan(manual=True, history=True, back=back),
            ),
            ("Pairing words", lambda: self._find_words(view, back)),
            ("Disconnect", lambda: self._disconnect(back)),
        ]

        def flip():
            nonlocal automatic
            try:
                store = self._capture()
                _exclusive(lambda _: store.set_automatic(not automatic))
                automatic = not automatic
                # A restart only loads a newer save while this is on.
                restart = automatic or not (view and view.can_receive)
                return {"on": automatic, "message": message if restart else ""}
            except Exception as exc:
                return {"message": str(exc)}

        index = self._ask(
            title,
            message,
            [name for name, _ in entries],
            step="menu",
            save=view.local.card() if view else None,
            toggle=toggle,
            on=automatic,
            flip=flip,
        )
        if index is not None:
            entries[index][1]()

    def _find_words(self, view, back):
        try:
            store = self._capture()
            if _media_paused(self.mw):  # The save may never have been sent.
                raise RuntimeError(PAUSED)
        except Exception as exc:
            self._error(exc, True, back)
            return
        local = view.local if view else None

        def found(code):
            # Nobody can join with them before Anki has sent the save.
            if self.unsent == store.target:
                # The menu says that it hasn't been sent, so open a new one after this.
                self._send_first(store, code, local, self._open_menu)
            else:
                self._show_words(code, local, back)

        self._run(
            store,
            lambda _: store.pairing_code(),
            found,
            manual=True,
            read_only=True,
            uses_collection=True,
            back=back,
        )

    def _disconnect(self, back):
        store = self._capture(disconnect=True)
        if (
            self._ask(
                "Disconnect this computer?",
                "Your save stays. You need the pairing words to join again.",
                ["Disconnect"],
                back=back,
                tone="danger",
            )
            != 0
        ):
            return

        def disconnected(_):
            self._set_out_of_sync(services.db.db_path, None)
            self.unsent = None
            services.ui.sync_notice("AnkiSync is disconnected on this computer.")

        self._run(
            store,
            lambda _: store.disconnect(),
            disconnected,
            manual=True,
            pairing=True,
        )

    # ---- Choosing between saves ----

    def _compare(self, store, view, manual, history, *, joining=False, back=None):
        number = self.scan_number
        key = (store.target, tuple(r.id for r in view.heads))
        if not manual and key in self.seen:
            return
        self.seen.add(key)
        if history:
            self._earlier_saves(store, view, back)
            return
        if not view.heads:
            self._nothing_arrived(store, view, number, back)
            return
        if not view.incoming and not view.changed:
            services.ui.sync_notice("Your shared save is up to date.")
            return
        # This computer's own last save only matters while there is no other one.
        choices = [r for r in view.heads if r.id != view.base] or list(view.heads)
        step = _comparison(view, choices, joining)
        reason, load = step["reason"], step.pop("load")
        index = self._ask(
            step.pop("title"),
            step.pop("message"),
            step.pop("options"),
            back=back,
            step="compare",
            saves=[view.local.card(), *(r.card() for r in choices)],
            **step,
        )
        if index is None:
            return

        def again():
            self._compare(store, view, True, False, joining=joining, back=back)

        if index == 0:
            self._keep(store, view, reason, number, again)
            return
        self._load(store, view, choices[index - 1], load, step["names"][index], again)

    def _nothing_arrived(self, store, view, number, back):
        index = self._ask(
            "No shared save has arrived",
            "Sync Anki on your other computer first, then here.",
            ["Sync now", "Share this save instead"],
            back=back,
        )
        if index == 0:
            self.mw.on_sync_button_clicked()  # A scan follows by itself.
        elif index == 1:
            self._send(store, view, number)

    def _earlier_saves(self, store, view, back, at=0):
        """One page of saves after the other. ``at`` is the one to start with."""
        choices = list(view.older)
        if not choices:
            nothing = "There are no earlier saves on this computer yet."
            back(nothing) if back else services.ui.sync_notice(nothing)
            return

        # Clearing is only offered when nothing waits for a choice.
        old = len(choices) - KEPT
        clear = old > 0 and len(view.heads) == 1 and not view.incoming
        index = self._ask(
            "Earlier saves",
            "",
            ["Go back to this save"] * len(choices)
            + ["Clear old saves"] * clear,
            back=back,
            step="history",
            saves=[r.card() for r in choices],
            at=at,
        )
        if index is None:
            return

        def again():
            self._earlier_saves(store, view, back, index % len(choices))

        if index < len(choices):
            self._load(
                store,
                view,
                choices[index],
                "Go back to this save?",
                "Earlier save",
                again,
            )
        elif (
            self._ask(
                "Clear 1 old save?" if old == 1 else f"Clear {old} old saves?",
                "The newest four stay. "
                + ("The other one is" if old == 1 else "The others are")
                + " deleted on all your computers for good.",
                ["Clear saves"],
                back=again,
                tone="danger",
            )
            == 0
        ):
            self._run(
                store,
                lambda _: store.clear_old(KEPT, view),
                lambda _: self.scan(manual=True, history=True, back=back),
                manual=True,
                back=again,
            )

    def _clear_by_itself(self, store):
        """Keep the list, and what every computer downloads, from growing forever."""

        def clear(_):
            try:
                _exclusive(lambda _: store.clear_old(LIMIT))
            except Exception as exc:  # The next sync tries again.
                services.logger.log("info", f"AnkiSync: {exc}")

        self._run(store, clear, lambda _: None, read_only=True)

    def _keep(self, store, view, reason, number, back):
        if reason == "unpublished":
            title, action = "Share this computer’s save?", "Sync now"
            message = "Your other computer loads it the next time Anki syncs and starts there."
        else:
            # The other computer never replaces a save of its own without asking.
            title, action = "Keep this computer’s save?", "Keep and sync"
            message = (
                "The other save moves to Earlier saves. Your other computer asks once "
                "more, so pick this save there too."
            )
        if (
            self._ask(
                title,
                message,
                [action],
                back=back,
                save=view.local.card(),
                name="This computer",
            )
            == 0
        ):
            self._send(store, view, number)

    def _send(self, store, view, number):
        """Make this computer's save the shared one, and let Anki send it."""

        def sent(changed):
            self._published(changed)
            current = self.scan_number == number
            self.mw.on_sync_button_clicked()
            if current:
                self.scan()

        self._run(
            store,
            lambda lease: store.choose(view, None, lease),
            sent,
            manual=True,
        )

    def _load(self, store, view, choice, title, name, back):
        """Stage a save for the next start, and quit Anki."""
        if (
            self._ask(
                title,
                "Open Anki again after it quits. The save you have here now is kept "
                "under Pre-import Recovery Saves.",
                ["Quit Anki now"],
                back=back,
                save=choice.card(),
                name=name,
            )
            != 0
        ):
            return

        def staged(_):
            from ..utils import close_anki

            events.emit("save_sync_staged", revision=choice.id)
            services.ui.refresh_mobile()
            self._set_out_of_sync(services.db.db_path, CHOSEN)
            try:
                close_anki(raise_on_error=True)
            except Exception:
                services.ui.sync_error(
                    "Anki couldn’t quit. Quit it yourself to load the save, or use "
                    "Cancel Pending Save Import."
                )

        self._run(
            store,
            lambda lease: store.choose(view, choice.id, lease),
            staged,
            manual=True,
        )

    @staticmethod
    def _published(changed):
        if changed:
            events.emit("save_sync_published")


def register_save_sync(mw, hooks, manager):
    previous = getattr(services, "_save_sync", None)
    if previous:
        previous.close()
        for hook, callback in previous.hooks:
            hook.remove(callback)
    session = SaveSync(mw, manager)
    session.hooks = (
        (hooks.media_sync_did_start_or_stop, session.media_changed),
        (hooks.sync_did_finish, session._collection_finished),
        _publication_hook(mw, hooks, session.before_sync),
        (hooks.profile_will_close, session.close),
    )
    for hook, callback in session.hooks:
        hook.append(callback)
    services._save_sync = session
    # The DB outlives Anki profiles. Invalidate automatic publishing for
    # both modes before a different profile can start the next game.
    if services.db is not None:
        for filename in ("ankimon.db", "ankimonDEV.db"):
            target = Path(services.db.db_path).with_name(filename)
            if session.paired(target):
                folder = Path(mw.pm.profileFolder())
                owner = _owner(folder, _account(mw.pm.profile))
                try:
                    SyncStore(
                        target, folder / "collection.media", owner
                    ).pause_if_foreign()
                except Exception as error:
                    # A corrupt pairing must not silently turn automatic mobile
                    # rewards back on or bypass checks for the other save mode.
                    session._defer_error(error)
    return session
