"""Give Anki's startup sync a chance to finish before building game objects."""

import threading
import time
from pathlib import Path

from ..background_ops import call_when_anki_idle, run_in_background
from ..services import services


def start_after_sync(mw, hooks, folder, start):
    # No change to startup for unpaired users, manual mode or add-on reloads.
    if (
        services.db is not None
        or getattr(mw, "col", None) is not None
        or not (Path(folder) / "ankimon_sync").is_dir()
        or not hasattr(hooks, "media_sync_did_start_or_stop")
        or not hasattr(hooks, "sync_will_start")
    ):
        return start()

    from ..events import events
    from ..save_import import pending_import_info
    from ..save_sync import SyncStore, automatic_enabled, pairing_path
    from .ankiweb_sync import (
        _account,
        _check_profile,
        _exclusive,
        _owner,
        _publication_hook,
        _queue_publication,
        _same_profile,
    )
    from .save_transfer import guard_media_saves_now

    normal = Path(folder) / "ankimon.db"
    paths = (normal, normal.with_name("ankimonDEV.db"))
    # Manual requests get the ordinary restart installer first. That path
    # also publishes the result of a confirmed fork before Anki's first sync.
    try:
        pending = any(pending_import_info(t) for t in paths)
    except (OSError, ValueError):
        pending = True
    if pending:
        return start()
    targets = [path for path in paths if automatic_enabled(path)]
    if not targets:
        return start()

    # The profile may close before the worker finishes. Hold this lock only
    # around a final rename or SQLite commit, never while reading media.
    lock = threading.Lock()
    current = None
    media_generation = 0

    def close():
        nonlocal current
        with lock:
            current = None

    def media_changed(running):
        nonlocal media_generation
        with lock:
            media_generation += 1

    def capture(saves):
        profile = mw.pm.profile
        _check_profile(mw, profile)
        root = Path(mw.pm.profileFolder())
        account = _account(profile)
        owner = _owner(root, account)
        session, generation = current, media_generation

        def guard(operation):
            with lock:
                if (
                    current is not session
                    or generation != media_generation
                    or services.db is not None
                    or not _same_profile(profile, account)
                ):
                    raise RuntimeError("Profile or media changed during sync.")
                return operation()

        return [
            SyncStore(t, root / "collection.media", owner, guard, account=account)
            for t in saves
        ]

    def send():
        # The regular hooks don't exist yet. Preserve any unsent local
        # progress (e.g. an offline quit) before the first collection sync.
        if current is None:
            return
        session = current
        try:
            if not pairing_path(normal).is_file():
                return
            store = capture([normal])[0]
        except Exception:
            return  # the normal profile scan reports missing auth/media

        def done(future):
            if session is current:
                try:
                    if future.result():
                        events.emit("save_sync_published")
                except Exception as error:
                    failures.append(error)

        try:
            _queue_publication(mw, lambda: _exclusive(lambda _: store.publish()), done)
        except Exception as error:
            failures.append(error)

    failures = []

    def opened():
        nonlocal current
        guard_media_saves_now(None)
        failures.clear()
        current = session = object()
        profile = mw.pm.profile
        deadline = None

        def boot(future=None, *, error=None):
            if session is not current:
                return
            close()
            send_hook.remove(send_callback)
            hooks.profile_did_open.remove(opened)
            hooks.profile_will_close.remove(close)
            hooks.media_sync_did_start_or_stop.remove(media_changed)
            start(profile_open=True)
            if services.db is None:
                return
            if error:
                services.logger.log("warning", f"AnkiSync startup check: {error}")
            received = []
            if future is not None:
                try:
                    received, errors = future.result()
                    failures.extend(errors)
                except Exception as exc:
                    failures.append(exc)
            for error in failures:
                session_sync = getattr(services, "_save_sync", None)
                if session_sync:
                    session_sync._defer_error(error)
            for target, revision in received:
                events.emit("save_sync_received", revision=revision.id)
                if target == Path(services.db.db_path):
                    services.ui.sync_notice(
                        f"AnkiSync loaded save {revision.id[:8]} from another computer.\n"
                        "Find your previous game in Pre-import Recovery Saves."
                    )

        def complete(future):
            if session is current:
                call_when_anki_idle(lambda: boot(future), "AnkiSync completion")

        def check():
            nonlocal deadline
            if session is not current:
                return
            if services.db is not None or mw.pm.profile is not profile:
                return boot()
            try:
                busy = mw.media_syncer.is_syncing()
            except Exception as error:
                return boot(error=error)

            # Auto-sync begins just after profile_did_open. Once Anki is
            # usable, allow at most two seconds for the media queue.
            now = time.monotonic()
            if deadline is not None and now >= deadline:
                return boot()
            if busy:
                if deadline is None:
                    deadline = now + 2
                return call_when_anki_idle(check, "AnkiSync media", delay_ms=100)

            try:
                stores = capture(targets)
                run_in_background(
                    lambda: _exclusive(lambda _: _receive(stores)),
                    complete,
                    taskman=mw.taskman,
                )
            except Exception as error:
                boot(error=error)

        call_when_anki_idle(check, "AnkiSync startup")

    send_hook, send_callback = _publication_hook(mw, hooks, send)
    hooks.profile_did_open.append(opened)
    hooks.profile_will_close.append(close)
    hooks.media_sync_did_start_or_stop.append(media_changed)
    send_hook.append(send_callback)


def _receive(stores):
    received, failures = [], []
    for store in stores:
        try:
            revision = store.receive_at_startup()
            if revision:
                received.append((store.target, revision))
        except Exception as error:
            failures.append(error)
    return received, failures
