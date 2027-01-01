"""The player's review streak in Anki, and when to celebrate it. Needs no Qt."""


def count_streak(days):
    """Reviewed days in a row. ``days`` says how many days ago each one was.

    A streak goes on until a whole day without reviews, so today may still be missing.
    """
    days = set(days)
    day = first = 0 if 0 in days else 1
    while day in days:
        day += 1
    return day - first


def read_streak(col):
    """The streak, and whether the player has reviewed today."""
    # Kinds from 4 on are changes of a due date, not answers.
    days = col.db.list(
        "select distinct (? - id / 1000) / 86400 from revlog where ease > 0 and type < 4",
        # One second less, so that the first second of a day belongs to that day
        col.sched.day_cutoff - 1,
    )
    return count_streak(days), 0 in days


def is_milestone(days):
    """Whether this number of days gets a pop-up."""
    digits = str(days)
    return days > 0 and (
        days in (7, 31, 60)
        or days % 100 == 0
        or days % 365 == 0
        or (len(digits) >= 3 and len(set(digits)) == 1)
    )


def years_line(days):
    """How many whole years that is, or "" in the first one."""
    years = days // 365
    return "" if not years else "1 year" if years == 1 else f"{years:,} years"
