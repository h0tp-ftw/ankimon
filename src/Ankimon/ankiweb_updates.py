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

from .services import services

SETTING = "misc.ankiweb_updates"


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
