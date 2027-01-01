"""Reads Ankimon's trainer leaderboard. Needs no Qt.

Everything here is public and only read. ``pyobj/ankimon_leaderboard.py`` sends the
player's own stats. Names and numbers come from other players, so nothing from the
server is passed on without a check.
"""

import datetime
import json
import math
import re
import time

import requests

from ..resources import trainer_sprites_path
from ..services import services

API_URL = "https://leaderboard.ankimon.com/api/v2/"
WEBSITE_URL = "https://leaderboard.ankimon.com/leaderboard"
PAGE_SIZE = 50
KEEP_SECONDS = 30  # The next pages of a ranking come from the same answer.
TIMEOUT = 15
MAX_BYTES = 8_000_000
# Longer lists would not fit in the address that the server is asked for.
MAX_NAMES = 100

PERIODS = ("all", "week", "month")
SORTS = (
    "rank",
    "trainerName",
    "score",
    "level",
    "amountPokemon",
    "shinies",
    "pokedexEntries",
)
_NUMBERS = (
    "rank",
    "score",
    "level",
    "amountPokemon",
    "shinies",
    "pokedexEntries",
    "highestLevel",
    "pointsNeeded",
)
_SPRITE = re.compile(r"[\w.-]+\.png")
_TIME = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+Z")
_DAY = re.compile(r"\d{4}-\d\d-\d\d")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")

SIZES = (0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2)

# Grade: the share of all trainers that is at least this good
GRADES = (
    *(("A+", 0.1), ("A", 0.2), ("B+", 0.3), ("B", 0.4), ("C+", 0.5)),
    *(("C", 0.6), ("D+", 0.7), ("D", 0.8), ("E", 0.9), ("F", 1)),
)
# The rows of the home screen's board. The player can change each color.
COLORS = {
    "me": ("You", "#51f564", "#0aad1d"),
    "friend": ("Friends", "#2176ff", "#0058e6"),
    "first": ("1st", "#ffd700", "#ccac00"),
    "second": ("2nd", "#c0c0c0", "#999999"),
    "third": ("3rd", "#bf8970", "#a7684a"),
    "odd": ("Odd rows", "#ffffff", "#303030"),
    "even": ("Even rows", "#f5f5f5", "#3c3c3c"),
}


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def days_ago(days):
    """A time in the form that the server writes, so that the two can be compared."""
    return (_now() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")


def grade(place, total):
    """The grade of a place, and the share of trainers it belongs to."""
    share = place / max(total, 1)
    return next((name, most) for name, most in GRADES if share <= most or most == 1)


def default_colors():
    return {
        theme: {name: color[at] for name, color in COLORS.items()}
        for at, theme in ((1, "light"), (2, "dark"))
    }


def clean_colors(saved):
    """Only known rows with a color like #0aad1d, as the saved value goes into CSS."""
    saved = saved if isinstance(saved, dict) else {}
    usual, clean = default_colors(), {}
    for theme, rows in usual.items():
        mine = saved.get(theme)
        for name, color in mine.items() if isinstance(mine, dict) else ():
            if (
                name in rows
                and isinstance(color, str)
                and _COLOR.fullmatch(color)
                and color.lower() != rows[name]
            ):
                clean.setdefault(theme, {})[name] = color.lower()
    return clean


_rankings = {}  # What was asked: when, and the trainers


def _get(path, **query):
    with requests.get(
        API_URL + path, params=query, timeout=TIMEOUT, stream=True
    ) as answer:
        answer.raise_for_status()
        body = b""
        for part in answer.iter_content(65536):
            body += part
            if len(body) > MAX_BYTES:
                raise ValueError("The leaderboard's answer is too long.")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("The leaderboard's answer has an unknown form.")
    return data


def _number(value):
    """A whole number from 0, as some entries hold fractions and negative ones."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, round(value)) if math.isfinite(value) else 0


def _text(value, limit=40):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _sprite(value):
    """The file name of a trainer sprite that this version of Ankimon has, or ""."""
    if not isinstance(value, str) or not _SPRITE.fullmatch(value):
        return ""
    return value if (trainer_sprites_path / value).is_file() else ""


def _trainer(entry):
    # The username is the key for every later request, so it stays as it is.
    username = entry.get("username") if isinstance(entry, dict) else None
    if not isinstance(username, str) or not username or len(username) > 200:
        return None
    seen = entry.get("lastSyncedAt")
    return {
        **{key: _number(entry.get(key)) for key in _NUMBERS},
        "username": username,
        "name": _text(entry.get("trainerName")) or _text(username),
        "title": _text(entry.get("trainerRank")),
        "sprite": _sprite(entry.get("trainerSprite")),
        "seen": seen if isinstance(seen, str) and _TIME.fullmatch(seen) else None,
    }


def _trainers(entries):
    entries = entries if isinstance(entries, list) else []
    return [trainer for trainer in map(_trainer, entries) if trainer]


def names(key):
    """The usernames in a setting that holds a list of them."""
    saved = services.settings.get(key) if services.settings is not None else None
    if not isinstance(saved, list):
        return []
    return [name for name in dict.fromkeys(saved) if isinstance(name, str) and name]


def account():
    """What the page needs to know about the player."""
    settings = services.settings
    username = settings.get("leaderboard.username", "") if settings else ""
    username = username.strip() if isinstance(username, str) else ""
    return {
        "username": username,
        # Without all three, the player's own entry never changes.
        "sends": bool(
            settings
            and username
            and settings.get("misc.leaderboard")
            and settings.get("leaderboard.api_key", "")
        ),
        "friends": names("leaderboard.friends"),
        "hidden": names("leaderboard.hidden"),
        "view": {
            name: settings.get(f"leaderboard.{key}") if settings else None
            for name, key in _VIEW.items()
        },
    }


_VIEW = {
    "board": "home_board",
    "startAtMe": "start_at_me",
    "trainers": "show_trainers",
    "medals": "show_medals",
    "online": "show_online",
    "blur": "blur_names",
    "mini": "mini",
    "size": "size",
    "font": "font",
}


def set_view(name, value):
    """Keep a choice that the Leaderboard page offers itself."""
    if name == "mini":
        services.settings.set("leaderboard.mini", value is True)
    elif name == "size" and value in SIZES:
        services.settings.set("leaderboard.size", float(value))
    return account()


def friends_text():
    """The friends as a text file has them, one on each line."""
    return "".join(f"{name}\n" for name in names("leaderboard.friends"))


def add_friends(text):
    """Add the usernames of such a file. Returns how many were new."""
    friends = names("leaderboard.friends")
    found = dict.fromkeys(line.strip() for line in text.lstrip("\ufeff").splitlines())
    new = [name for name in found if 0 < len(name) <= 200 and name not in friends]
    new = new[: max(0, MAX_NAMES - len(friends))]
    services.settings.set("leaderboard.friends", [*friends, *new])
    return len(new)


def set_listed(key, username, listed):
    """Add a trainer to the friends or the hidden trainers, or take them off."""
    if not isinstance(username, str) or not username or len(username) > 200:
        return account()
    others = [name for name in names(key) if name != username]
    if listed:
        others = [*others, username][-MAX_NAMES:]
    services.settings.set(key, others)
    return account()


def _has_played(trainer):
    """Whether this account ever sent stats. Most of them are empty."""
    return (
        trainer["highestLevel"] > 0
        or trainer["amountPokemon"] > 1
        or trainer["shinies"] > 0
    )


def ranking(query, username="", friends=None):
    """Every trainer of a ranking who belongs there, in the order that is asked for.

    The server also sends accounts without any stats, and for a week or a month the
    trainers without points. It can't leave them out, so all pages come from here.
    """
    period, sort = query.get("period"), query.get("sort")
    asked = {
        "period": period if period in PERIODS else "all",
        "sort": sort if sort in SORTS else "rank",
        "order": "desc" if query.get("order") == "desc" else "asc",
    }
    search = _text(query.get("search"))
    if search:
        asked["search"] = search
    if friends is not None:
        # Friends are ranked with the player among them.
        group = dict.fromkeys([*friends, *([username] if username else [])])
        asked["friends"] = json.dumps(list(group), ensure_ascii=False)
    key = (*asked.items(), username)
    now = time.monotonic()
    for old in [
        k for k, (read, _) in list(_rankings.items()) if now - read > KEEP_SECONDS
    ]:
        _rankings.pop(old, None)
    kept = _rankings.get(key)
    if kept:
        return kept[1]
    # Without a limit, the server sends every trainer.
    trainers = [
        trainer
        for trainer in _trainers(_get("leaderboard", **asked).get("leaderboard"))
        if (
            trainer["score"] > 0
            if asked["period"] != "all"
            else trainer["username"] == username or _has_played(trainer)
        )
    ]
    _rankings[key] = (now, trainers)
    return trainers


def board(query, username="", friends=None):
    """One page of a ranking, and the player's own entry if they are in it."""
    trainers = ranking(query, username, friends)
    everyone = trainers
    if username and _text(query.get("search")):
        # The page still compares other trainers with the player.
        everyone = ranking({**query, "search": ""}, username, friends)
    start = (max(1, _number(query.get("page"))) - 1) * PAGE_SIZE
    return {
        "trainers": trainers[start : start + PAGE_SIZE],
        "total": len(trainers),
        "me": next((t for t in everyone if t["username"] == username), None),
        "size": PAGE_SIZE,
    }


def rank_history(username):
    """A trainer's rank on each of the last seven days that the server knows."""
    progress = _get("profile", name=username).get("progress")
    points = progress.get("points") if isinstance(progress, dict) else None
    points = points if isinstance(points, list) else []
    ranks = [_number(point.get("rank")) for point in points if isinstance(point, dict)]
    return [rank for rank in ranks if rank][-7:]


def winners():
    """The latest winner of a week and of a month, and how often each trainer won."""
    events = _get("events")
    entries, resets = events.get("winners"), events.get("resets")
    latest, wins, won = {}, {}, {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("username"), str):
            continue
        name, period = entry["username"], entry.get("period")
        if period not in ("week", "month"):
            continue
        wins[name] = wins.get(name, 0) + 1
        end = _text(entry.get("end"))
        won.setdefault(name, []).append({"period": period, "end": end})
        if period not in latest or end > latest[period][0]:
            latest[period] = (end, _text(name))
    return {
        "latest": {period: name for period, (_, name) in latest.items()},
        "wins": wins,
        "won": won,
        "left": days_left(resets),
    }


def days_left(resets):
    """How many days the weekly and the monthly ranking still run."""
    today = _now().date()
    month = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    left = {"month": (month - today).days}
    if isinstance(resets, str) and _DAY.fullmatch(resets):
        try:
            week = datetime.date.fromisoformat(resets)
        except ValueError:
            return left
        left["week"] = max(0, (week - today).days)
    return left


def active_users():
    """How many trainers sent their stats in the last month."""
    month = days_ago(31)
    everyone = ranking({}, str(services.settings.get("leaderboard.username") or ""))
    return sum(1 for trainer in everyone if (trainer["seen"] or "") > month)


def home_board(name, sort, username):
    """A whole ranking for Anki's home screen, with each trainer's place."""
    friends = names("leaderboard.friends") if name == "friends" else None
    query = {
        "period": "all" if name == "friends" else name,
        "sort": "rank" if sort == "score" else sort,
        "order": "asc" if sort == "score" else "desc",
    }
    ranked = ranking(query, username, friends)
    hidden = set(names("leaderboard.hidden")) - {username}
    try:
        events = winners()
    except (OSError, ValueError):
        # The ranking is worth showing without the medals.
        events = {"wins": {}, "left": days_left(None)}
    try:
        active = active_users()
    except (OSError, ValueError):
        active = 0
    return {
        "ranking": name,
        "trainers": [
            {**trainer, "place": place}
            for place, trainer in enumerate(ranked, 1)
            if trainer["username"] not in hidden
        ],
        "total": len(ranked),
        "active": active,
        "wins": events["wins"],
        "left": events["left"].get(name),
    }
