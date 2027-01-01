"""Reads Ankimon's trainer leaderboard. Needs no Qt.

Everything here is public and only read. ``pyobj/ankimon_leaderboard.py`` sends the
player's own stats. Names and numbers come from other players, so nothing from the
server is passed on without a check.
"""

import json
import math
import re

import requests

from ..resources import trainer_sprites_path
from ..services import services

API_URL = "https://leaderboard.ankimon.com/api/v2/"
WEBSITE_URL = "https://leaderboard.ankimon.com/leaderboard"
PAGE_SIZE = 50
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
    }


def set_listed(key, username, listed):
    """Add a trainer to the friends or the hidden trainers, or take them off."""
    if not isinstance(username, str) or not username or len(username) > 200:
        return account()
    others = [name for name in names(key) if name != username]
    if listed:
        others = [*others, username][-MAX_NAMES:]
    services.settings.set(key, others)
    return account()


def board(query, username="", friends=None, everyone=False):
    """One page of the ranking, or all of it. ``friends`` limits it to these usernames."""
    period, sort = query.get("period"), query.get("sort")
    asked = {
        "period": period if period in PERIODS else "all",
        "sort": sort if sort in SORTS else "rank",
        "order": "desc" if query.get("order") == "desc" else "asc",
        "page": max(1, _number(query.get("page"))),
    }
    if not everyone:
        asked["limit"] = PAGE_SIZE  # Without a limit, the server sends every trainer.
    search = _text(query.get("search"))
    if search:
        asked["search"] = search
    if username:
        asked["pin"] = username
    if friends is not None:
        # Friends are ranked with the player among them.
        group = dict.fromkeys([*friends, *([username] if username else [])])
        asked["friends"] = json.dumps(list(group), ensure_ascii=False)
    data = _get("leaderboard", **asked)
    return {
        "trainers": _trainers(data.get("leaderboard")),
        "total": _number(data.get("total")),
        "me": _trainer(data.get("pinned")),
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
    entries = _get("events").get("winners")
    latest, wins = {}, {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("username"), str):
            continue
        name, period = entry["username"], entry.get("period")
        if period not in ("week", "month"):
            continue
        wins[name] = wins.get(name, 0) + 1
        end = _text(entry.get("end"))
        if period not in latest or end > latest[period][0]:
            latest[period] = (end, _text(name))
    return {
        "latest": {period: name for period, (_, name) in latest.items()},
        "wins": wins,
    }


def home_board(ranking, sort, username):
    """A whole ranking for Anki's home screen, with each trainer's place."""
    friends = names("leaderboard.friends") if ranking == "friends" else None
    query = {
        "period": "all" if ranking == "friends" else ranking,
        "sort": "rank" if sort == "score" else sort,
        "order": "asc" if sort == "score" else "desc",
    }
    ranked = board(query, username, friends, everyone=True)["trainers"]
    hidden = set(names("leaderboard.hidden")) - {username}
    try:
        wins = winners()["wins"]
    except (OSError, ValueError):
        wins = {}  # The ranking is worth showing without the medals.
    return {
        "ranking": ranking,
        "trainers": [
            {**trainer, "place": place}
            for place, trainer in enumerate(ranked, 1)
            if trainer["username"] not in hidden
        ],
        "total": len(ranked),
        "wins": wins,
    }
