"""Leaves Ankimon out of Anki's own add-on updates, which come from AnkiWeb.

Ankimon has its own updater, so Anki only offers it when the player turns on
AnkiWeb updates in Settings, or when Ankimon fails to start: that version may need
its fix from AnkiWeb.

Anki has a switch for this, ``update_enabled`` in meta.json, but it falls short.
The pop-up still lists the add-on when another one has an update, and updating
everything there turns the switch back on. Worse, while a switched off add-on has
an update, Anki stops looking for new versions of itself, because
``aqt.addons.prompt_to_update`` returns without calling ``on_done``.
"""

import contextlib
import sys
import threading

from .services import services

SETTING = "misc.ankiweb_updates"
WAIT_SECONDS = 5  # For the main thread, and for whatever still uses the save.


def leave_out_of_anki_updates(manager, package: str) -> None:
    """Take Ankimon out of the updates that Anki's add-on ``manager`` finds.

    The setting is read at every check, so a change needs no restart.
    """
    # Anki 2.1.66 and older call it updates_required.
    for name in ("get_updated_addons", "updates_required"):
        # A reload replaces our function instead of wrapping it again.
        original = vars(manager).get(f"_ankimon_orig_{name}") or getattr(
            manager, name, None
        )
        if original is not None:
            setattr(manager, f"_ankimon_orig_{name}", original)
            setattr(manager, name, _without_ankimon(original, package))
            return


def _without_ankimon(original, package: str):
    def updated_addons(items):
        updates = original(items)
        if _anki_may_offer_ankimon():
            return updates
        others = [update for update in updates if str(update.id) != package]
        # With others left, Anki opens its pop-up, and a second one would be too many.
        services._skipped_anki_update = bool(updates) and not others
        return others

    return updated_addons


def _anki_may_offer_ankimon() -> bool:
    if getattr(services, "_start_failed", False):
        return True
    # There are no settings yet while Ankimon waits for AnkiSync.
    return services.settings is not None and bool(services.settings.get(SETTING))


def start_failed(mw) -> None:
    services._start_failed = True
    repeat_skipped_check(mw)


def repeat_skipped_check(mw) -> None:
    """Let Anki look again if its daily check came before the answer changed."""
    if getattr(services, "_skipped_anki_update", False) and _anki_may_offer_ankimon():
        services._skipped_anki_update = False
        mw.pm.set_last_addon_update_check(0)
        mw.maybe_check_for_addon_updates()


def close_files_while_anki_installs(mw, package: str) -> None:
    """Let Anki replace Ankimon on Windows, where a folder with an open file can't move.

    Anki first moves ``user_files`` away, then deletes the rest. Without this, it stops
    at the save, which is open all the time, and the player stays on the old version.
    """
    manager = mw.addonManager
    # A reload replaces our function instead of wrapping it again.
    original = vars(manager).get("_ankimon_orig_install") or getattr(
        manager, "_install", None
    )
    if original is None:
        return

    def install(module, *args, **kwargs):
        if module != package:
            return original(module, *args, **kwargs)
        with contextlib.ExitStack() as reopen:
            try:
                _close_files(mw, reopen)
            except Exception as error:
                print(f"Ankimon: could not close its files for the update: {error}")
            return original(module, *args, **kwargs)

    manager._ankimon_orig_install = original
    manager._install = install


def _close_files(mw, reopen) -> None:
    """Close what Ankimon has open, until ``reopen`` ends.

    The save comes last, and only if the rest is closed. While it is open, Anki stops
    before it has changed anything. Any other open file would stop it halfway through
    deleting the add-on.
    """
    # Not imported here: after a start that failed early, an import would start Ankimon
    # again. What was never loaded has nothing open.
    utils = sys.modules.get(f"{__package__}.utils")
    logger = sys.modules.get(f"{__package__}.pyobj.InfoLogger")
    if utils is not None:
        # This runs on a background thread, unless the player installs from a file.
        # Queued like the call below, so that it can't come before it.
        reopen.callback(mw.taskman.run_on_main, utils.resume_audio)
        if not _call_on_main(mw, utils.suspend_audio):
            return
    if logger is not None:
        reopen.enter_context(logger.log_file_closed())
    if services.db is not None:
        # Nothing can open the save again before Anki is done.
        reopen.enter_context(services.db.quiesce(WAIT_SECONDS))


def _call_on_main(mw, function) -> bool:
    """Run ``function`` on the main thread. False if that took too long."""
    if threading.current_thread() is threading.main_thread():
        function()
        return True
    done = threading.Event()

    def call():
        function()
        done.set()

    mw.taskman.run_on_main(call)
    return done.wait(WAIT_SECONDS)
