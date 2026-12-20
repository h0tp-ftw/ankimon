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


def study_day_start(day_cutoff=None) -> datetime:
    """Local start of this study day, or local midnight without a scheduler."""
    if day_cutoff is None:
        col = active_collection()
        if col is not None:
            # Anki computes next_day_at with the *current* UTC offset. Across
            # DST, decoding it in tomorrow's offset can shift the hour or date.
            try:
                hour = col.get_preferences().scheduling.rollover
            except Exception:
                hour = None
            if type(hour) is int and 0 <= hour < 24:
                now = datetime.now()
                # A repeated hour starts at its first occurrence.
                start = now.replace(
                    hour=hour, minute=0, second=0, microsecond=0, fold=0
                )
                return start if now >= start else start - timedelta(days=1)

            # Older hosts may only expose the scheduler cutoff.
            try:
                day_cutoff = col.sched.day_cutoff
            except Exception:
                pass
    if type(day_cutoff) in (int, float) and day_cutoff > 0:
        try:
            # Subtract a calendar day in local time. A day spanning a daylight
            # saving change can be 23 or 25 hours long.
            return datetime.fromtimestamp(day_cutoff) - timedelta(days=1)
        except (OverflowError, OSError, ValueError):
            pass
    return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)


def study_day_key() -> str:
    return study_day_start().date().isoformat()
