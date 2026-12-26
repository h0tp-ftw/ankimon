"""Presentation of notifications that can interrupt card review."""

import sys

from .services import services


def reviewing():
    """Whether a card is on the screen. False outside Anki."""
    mw = getattr(sys.modules.get("aqt"), "mw", None)
    return getattr(mw, "state", None) == "review"


def reviewer_popups_muted():
    """Apply the preference only while Anki is in a review session."""
    return (
        reviewing()
        and services.settings is not None
        and not services.settings.get("gui.show_reviewer_popups", True)
    )


def reviewer_tooltip(message):
    if reviewer_popups_muted():
        return
    try:
        from aqt.utils import tooltip
    except ImportError:
        print(f"[Ankimon Tooltip] {message}")
        return
    tooltip(message)


def first_times(name, times):
    """Whether a hint is still new on this computer. Counts each call.

    Anki's global preferences stay on the computer, unlike the save, which can be
    synced. They are shared by its profiles.
    """
    pm = getattr(getattr(sys.modules.get("aqt"), "mw", None), "pm", None)
    meta = getattr(pm, "meta", None)
    if not isinstance(meta, dict):
        return True
    key = f"ankimon.hints.{name}"
    count = meta.get(key, 0)
    if count >= times:
        return False
    meta[key] = count + 1
    return True


def show_battle_info(logger, message):
    """Keep the battle record even when its informational dialog is muted."""
    if reviewer_popups_muted():
        logger.log("info", message)
    else:
        logger.log_and_showinfo("info", message)
