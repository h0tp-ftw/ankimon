"""Anki's study day for daily rewards, streaks and shop stock."""

import sys
import threading
from datetime import datetime, timedelta

from .services import services


def active_collection():
    """Only the GUI thread may consult Anki's live collection."""
    if threading.current_thread() is not threading.main_thread():
        return None
    if services.col is not None:
        return services.col
    # The add-on can load before a profile opens. Never import Anki headlessly.
    mw = getattr(sys.modules.get("aqt"), "mw", None)
    return getattr(mw, "col", None)


def current_day_cutoff():
    """Capture the next rollover before dispatching work. Zero means unavailable."""
    try:
        col = active_collection()
        cutoff = col.sched.day_cutoff if col is not None else 0
    except Exception:
        # The backend can be unavailable while opening or closing a profile.
        return 0
    return cutoff if type(cutoff) in (int, float) else 0


def study_day_start(day_cutoff=None) -> datetime:
    """Local start of this study day, or local midnight without a scheduler."""
    if day_cutoff is None:
        day_cutoff = current_day_cutoff()
    if type(day_cutoff) in (int, float) and day_cutoff > 0:
        try:
            # Subtract a calendar day in local time. A day spanning a daylight
            # saving change can be 23 or 25 hours long.
            return datetime.fromtimestamp(day_cutoff) - timedelta(days=1)
        except (OverflowError, OSError, ValueError):
            pass
    return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)


def study_day_key(day_cutoff=None) -> str:
    return study_day_start(day_cutoff).date().isoformat()
