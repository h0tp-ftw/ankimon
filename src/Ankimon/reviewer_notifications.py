"""Presentation of notifications that can interrupt card review."""

import sys

from .services import services


def reviewer_popups_muted():
    """Apply the preference only while Anki is in a review session."""
    mw = getattr(sys.modules.get("aqt"), "mw", None)
    return (
        getattr(mw, "state", None) == "review"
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


def show_battle_info(logger, message):
    """Keep the battle record even when its informational dialog is muted."""
    if reviewer_popups_muted():
        logger.log("info", message)
    else:
        logger.log_and_showinfo("info", message)
