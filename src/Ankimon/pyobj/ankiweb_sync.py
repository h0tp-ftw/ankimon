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

_PENDING_SYNC = object()


class _BattleChanged(RuntimeError):
    """The game moved on while a worker was reading its snapshot."""


def _account(profile):
    user = (profile.get("syncUser") or "").strip()
    server = (profile.get("customSyncUrl") or "").rstrip("/")
    return hashlib.sha256(
        repr((user if server else user.casefold(), server)).encode()
    ).hexdigest()


def _owner(folder, account):
    return hashlib.sha256((str(folder.resolve()) + account).encode()).hexdigest()


def _check_profile(mw, profile):
    if (
        not mw.pm.sync_auth()
        or not profile.get("syncUser")
        or not mw.pm.media_syncing_enabled()
        or getattr(mw, "restoring_backup", False)
    ):
        raise ValueError(
            "Sign in to Anki sync and enable media sync. Wait for any restore or media recovery to finish."
        )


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
        self.out_of_sync_targets = set()
        self.pairing = None
        self._pending_join = None
        self._join_media_started = False
        self.mobile_ready = None
        self.mobile_compare = None
        self.mobile_wait = "Finish syncing in Anki before resolving mobile reviews."
        self.generation = getattr(services, "_background_generation", 0)

    def paired(self, path):
        # Cache for record_desktop_review. Never stat the pairing on a card.
        if os.path.lexists(pairing_path(path)):
            self.paired_targets.add(path)
            return True
        self.paired_targets.discard(path)
        return False

    def active(self):
        return services.db is not None and self.paired(services.db.db_path)

    def _set_out_of_sync(self, target, incoming):
        # Only a current comparison can establish a mismatch. Dismissing a
        # dialog or staging a save for restart leaves the live game unchanged.
        if (target in self.out_of_sync_targets) == incoming:
            return
        if incoming:
            self.out_of_sync_targets.add(target)
        else:
            self.out_of_sync_targets.discard(target)
        reviewer = getattr(services, "reviewer", None)
        if reviewer is not None:
            reviewer.refresh_sync_warning()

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

    def _error(self, error, manual=False):
        services.logger.log("warning", f"AnkiSync: {error}")
        services.ui.refresh_mobile()
        if not manual and isinstance(error, _BattleChanged):
            services.ui.sync_notice(f"AnkiSync skipped this check. {error}")
            return
        if isinstance(error, ImportStagedError):
            text = "The save is pending despite a cleanup error. Restart Anki or use Cancel Pending Save Import."
        else:
            text = f"AnkiSync paused. {error}\n\nRetry from Ankimon → Saves & Backups → AnkiSync…"
        if manual or text not in self.seen:
            self.seen.add(text)
            services.ui.warn(text)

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
                    self._error(error, manual)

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
            self._join_media_started = self._pending_join is not None
        if running and not self.closing and self.mobile_ready:
            services.ui.refresh_mobile()
        elif not running:
            self.scan()

    def close(self):
        # Anki still syncs after profile_will_close. Send the final game,
        # but don't show choices or mutate the ledger during shutdown.
        self.closing = True
        self.scan_number += 1
        self._pending_join = None
        self.pairing = None
        for target in tuple(self.out_of_sync_targets):
            self._set_out_of_sync(target, False)

    def scan(self, *, manual=False, history=False, joining=False):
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
                            services.ui.warn(
                                "Wait for Anki to finish syncing media, then try again."
                            )
                        return
                    store = self._capture()

                    def display(view):
                        if number != self.scan_number or view is None:
                            return
                        if view is _PENDING_SYNC:
                            # Reloading an add-on can replace this session
                            # without installing the save chosen for restart.
                            self._set_out_of_sync(services.db.db_path, True)
                            return
                        if view.heads:
                            # Use the guarded live path, which may have an add-on
                            # symlink. The reviewer must not resolve paths on a card.
                            self._set_out_of_sync(services.db.db_path, view.incoming)
                        ready = bool(view.heads) and not view.incoming
                        if ready:
                            self.mobile_ready = (number, store, object())
                        else:
                            self.mobile_compare = number
                            self.mobile_wait = (
                                "Restart Anki to load the newer game before resolving reviews, or compare saves here."
                                if view.can_receive
                                else "Choose which game to continue before resolving reviews."
                            )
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
                            self._compare(store, view, manual, history, joining=joining)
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
                        return store.inspect(history=history)

                    self._run(store, inspect, display, manual=manual, read_only=True)
                except Exception as exc:
                    self._error(exc, manual)

            call_when_anki_idle(check, "AnkiSync comparison")
        except Exception as exc:
            self._defer_error(exc)

    def menu(self):
        ui = services.ui
        try:
            if self.pairing is not None:
                ui.sync_notice(
                    "AnkiSync is pairing this computer. Wait for it to finish."
                )
                return
            if self.active():
                automatic = automatic_enabled(services.db.db_path)
                index = ui.choose_sync(
                    "AnkiSync",
                    (
                        "Automatic receiving is on. When Anki starts, it loads progress from your other computer if this game is unchanged."
                        if automatic
                        else "Manual receiving is on. You choose when to apply incoming saves."
                    )
                    + " Wait for media sync before comparing computers.",
                    [
                        "Compare or publish saves",
                        "Browse earlier revisions",
                        "Show pairing code",
                        "Switch to manual receiving"
                        if automatic
                        else "Turn on automatic receiving",
                        "Disconnect this save",
                    ],
                )
                if index in (0, 1):
                    self.scan(manual=True, history=index == 1)
                elif index == 2:
                    store = self._capture()
                    self._run(
                        store,
                        lambda _: store.pairing_code(),
                        lambda code: self._show_code(store, code),
                        manual=True,
                        read_only=True,
                        uses_collection=True,
                    )
                elif index == 3:
                    store = self._capture()
                    self._run(
                        store,
                        lambda _: store.set_automatic(not automatic),
                        lambda _: ui.sync_notice(
                            "AnkiSync will ask before applying incoming saves."
                            if automatic
                            else "AnkiSync will check for a continuation when Anki starts."
                        ),
                        manual=True,
                    )
                elif index == 4:
                    store = self._capture(disconnect=True)
                    if (
                        ui.choose_sync(
                            "Disconnect AnkiSync?",
                            "Keep your local game and media files. Save your pairing code first if you plan to reconnect.",
                            ["Disconnect"],
                        )
                        == 0
                    ):

                        def disconnected(_):
                            self._set_out_of_sync(services.db.db_path, False)
                            ui.notify("info", "AnkiSync disconnected.")

                        self._run(
                            store,
                            lambda _: store.disconnect(),
                            disconnected,
                            manual=True,
                            pairing=True,
                        )
                return

            store = self._capture()
            game = "developer save" if store.target.name == "ankimonDEV.db" else "game"
            index = ui.choose_sync(
                "Set up AnkiSync",
                f"Share this {game} through your Anki account. Any device syncing media can read your progress, trainer and Pokémon names, battle history and review IDs. Credentials and device settings stay here.\n\n"
                "Anki syncs a random pairing value in the collection settings. Keep your code private.\n\n"
                "Anki sends changes when it syncs. After setup, incoming progress loads at startup if this game is unchanged. You can switch to manual receiving here.\n\n"
                "Resolve mobile reviews on either computer. Finish syncing before switching computers.",
                ["Start with this computer’s save", "Join using a pairing code"],
            )
            if index == 0:
                self._show_code(store, store.new_code(), create=True)
            elif index == 1:
                code = ui.enter_sync_code()
                if code:
                    self._sync_for_pairing(store, code)
        except Exception as exc:
            self._error(exc, True)

    def _show_code(self, store, code, *, create=False):
        enter = (
            "Choose Older code and enter the 12 words."
            if len(code.split()) == 12
            else "Copy the six words into the numbered boxes."
        )
        action = services.ui.choose_sync(
            "Pair your computers",
            "1. On the other computer, open AnkiSync → Join using a pairing code. "
            f"{enter} Don’t sync or apply the code yet.\n\n"
            "2. Click Sync now on this computer. Wait for media sync to finish, then quit Anki here.\n\n"
            "3. On the other computer, click Apply code.",
            ["Sync now"],
            pairing_code=code,
        )
        if action != 0 or self.closing or self.mw.col is None:
            return
        if create:
            # The other desktop may sync on open while the words are copied.
            # Only write the collection setting when the sender is ready.
            self._check_pairing_profile(store)
            self._run(
                store,
                lambda _: store.create(invitation=code),
                lambda _: self._sync_for_pairing(store),
                manual=True,
                pairing=True,
            )
        else:
            self._sync_for_pairing(store)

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

    def _sync_for_pairing(self, store, code=None):
        """Sync now sends the game. Apply code fetches it before attempting to join."""
        if self.closing or self.mw.col is None:
            return
        self._check_pairing_profile(store)
        if self.pairing is not None:
            raise RuntimeError("A pairing is already in progress.")
        if self.mw.media_syncer.is_syncing():
            # A click during another transfer would only open the sync log.
            self._after_media(store, lambda: self._sync_for_pairing(store, code))
            return
        if code:
            # Hold mobile payouts until we know which game to use. Arm the
            # request before Anki starts media synchronously on 2.1.66.
            self.pairing = store.target
            self._pending_join = (store, code)
            self._join_media_started = False
        try:
            self.mw.on_sync_button_clicked()
        except Exception:
            self._pending_join = None
            self.pairing = None
            raise

    def _collection_finished(self):
        if self._pending_join is None:
            return
        store, code = self._pending_join
        self._pending_join = None

        def join():
            retry = "Anki didn’t finish syncing. Try Apply code again."
            if not self._join_media_started or not _media_completed(
                self.mw.media_syncer
            ):
                raise RuntimeError(retry)
            col = self.mw.col
            auth = self.mw.pm.sync_auth()

            def join_if_synced(_):
                # 2.1.66 can download media before a full collection download
                # is declined. Both paths still fire sync_did_finish.
                status = col.sync_status(auth)
                if status.required != status.NO_CHANGES:
                    raise RuntimeError(retry)
                store.join(code)

            self._run(
                store,
                join_if_synced,
                lambda _: self.scan(manual=True, joining=True),
                manual=True,
                pairing=True,
            )

        # 2.1.66 can finish media before collection sync. Newer versions
        # normally finish it afterwards. Anki calls back immediately if idle.
        self._after_media(store, join)

    def _compare(self, store, view, manual, history, *, joining=False):
        number = self.scan_number
        key = (store.target, tuple(r.id for r in view.heads))
        if not manual and key in self.seen:
            return
        self.seen.add(key)
        ui = services.ui
        choices = (
            list(view.older)
            if history
            else [r for r in view.heads if view.changed or r.id != view.base]
        )
        if history and not choices:
            ui.notify("info", "No earlier AnkiSync revisions are available here.")
            return
        title = "Earlier AnkiSync revisions" if history else "Compare AnkiSync saves"
        text = "This computer" + (f" · based on {view.base[:8]}" if view.base else "")
        text += "\n" + view.local.describe(local=True)
        # The second computer has no shared ancestor on its first join. A
        # single incoming game is expected, but multiple tips still conflict.
        first_choice = joining and len(view.heads) == 1 and not view.base
        if not view.heads:
            text += "\n\nNo paired revision found. Finish media sync on both computers before republishing."
        elif history:
            text += "\n\nChoose an earlier save to restore after restarting Anki."
        elif first_choice:
            text += "\n\nSelect the save from your other computer to continue that game here. Publishing this computer’s save instead will make it the shared game."
        elif view.conflict:
            text += "\n\nThese saves have different histories. Choose one complete game. Progress cannot be combined. If you’re unsure, cancel and check both computers before playing again."
        elif view.overlap:
            text += (
                f"\n\nUnverified local reviews: {view.overlap}. The other computer already checked this period. "
                "Using its save removes these reviews from this queue. Continue here to keep them."
            )
        elif view.incoming:
            text += "\n\nAnother computer continued this save."
        elif not history and not view.changed:
            ui.choose_sync(
                title,
                text
                + "\n\nYour game matches the latest save in this media folder. Run Anki Sync to send or receive updates.",
            )
            return
        elif not history:
            text += "\n\nThere are unpublished changes on this computer."
        actions = ["Use " + r.describe() for r in choices]
        if (
            history
            and len(view.heads) == 1
            and not view.incoming
            and len(view.heads[0].history) > 2
        ):
            actions.append("Move older versions out of synced media…")
        elif not history:
            actions.append("Continue with this computer and publish its save")
        index = ui.choose_sync(
            title,
            text,
            actions,
            conflict=view.conflict and not history and not first_choice,
        )
        if index is None:
            return
        if history and index == len(choices):
            if (
                ui.choose_sync(
                    "Archive older revisions?",
                    "Keep the current revision and two recent predecessors in media. "
                    "Moving older versions removes them from other devices at the next sync. "
                    "You can still browse the copies here with your pairing code.\n\n"
                    + str(store.archive),
                    ["Archive on this computer"],
                )
                == 0
            ):
                self._run(
                    store,
                    lambda _: store.archive_old(view),
                    lambda n: ui.notify("info", f"Archived {n} earlier revisions."),
                    manual=True,
                )
            return
        choice = choices[index] if index < len(choices) else None
        if choice:
            confirm = (
                "After restarting Anki you’ll continue with\n"
                + choice.describe()
                + "\n\nAnkimon will keep your current game in Pre-import Recovery Saves. "
                "You can still use Cancel Pending Save Import before restarting."
            )
        else:
            confirm = "Continue with the local game on this account? The other versions will remain in Earlier revisions."
        if ui.choose_sync("Confirm AnkiSync choice", confirm, ["Use this save"]) != 0:
            return

        def completed(result):
            if not choice:
                self._published(True)
                ui.notify(
                    "info",
                    "Save ready in media. Run Anki Sync and wait for media to finish.",
                )
                if self.scan_number == number:
                    self.scan()
                return
            events.emit("save_sync_staged", revision=choice.id)
            services.ui.refresh_mobile()
            if (
                ui.choose_sync(
                    "AnkiSync ready",
                    "Quit and restart Anki to apply the save. Further changes will block installation. To discard this request use Cancel Pending Save Import.\n\nRecovery copy on restart\n"
                    + str(result["recovery_path"]),
                    ["Quit Anki now"],
                )
                == 0
            ):
                from ..utils import close_anki

                try:
                    close_anki(raise_on_error=True)
                except Exception:
                    ui.warn(
                        "The save is still pending. Quit and restart Anki, or use Cancel Pending Save Import."
                    )

        self._run(
            store,
            lambda lease: store.choose(view, choice.id if choice else None, lease),
            completed,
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
