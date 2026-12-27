"""Opens a gift: a Pokémon that a maintainer of Ankimon gives away with a code.

A window needs four steps, in this order:

1. ``read_code(text)`` finds the code in what the player pasted.
2. ``claim_id(code)`` and ``services.db.identity_token()``, on the main thread.
3. ``request_gift(code, claim)``, in the background. It only talks to the server.
4. ``save_gift(gift, expected_db_identity=...)``, on the main thread.

Whatever a player can do something about raises ``GiftProblem``, with a sentence to show.
After any of them, and after a crash, the same code can be tried again.
"""

import contextlib
import hashlib
import json
import random
import re
import secrets
import time
import unicodedata
import uuid
from datetime import datetime
from urllib.parse import urlsplit

import requests

from ..const import gen_ids
from ..events import events
from ..pyobj.pokemon_obj import PokemonObject
from ..services import services
from ..utils import get_tier_by_id
from .encounter_data import ALL_NATURES, GMAX
from .gift_lock import UNLOCK_LEVEL, is_unlock_level
from .learnset_retrieval import get_random_moves_for_pokemon
from .mobile_sync import MobileSyncBusy, mobile_sync_guard
from .pokedex_functions import (
    get_base_experience,
    get_growth_rate,
    maybe_grant_shiny_charm,
    search_pokedex,
    search_pokedex_by_id,
)
from .pokemon_functions import pick_random_gender

# Without a "/" at the end. Empty: gifts are not set up yet, and the menu hides them.
GIFT_SERVER_URL = "https://ankimon-gifts.ankimon.workers.dev"
# Where players can get one. The PC shows it to those who have none.
GIFT_DISCORD_URL = "https://discord.gg/p7hNh2YjUt"

PROBLEMS = {
    "not_set_up": "Gifts aren't ready yet.",
    "offline": "The gift server can't be reached. Check your connection and try again.",
    "server": "The gift server has a problem. Try again later.",
    "unknown": "There is no gift with this code. Check it and try again.",
    "used": "This gift has already been opened.",
    "choose": "Choose your Pokémon first. Then open the gift.",
    "expired": "This code has expired. Ask for a new one.",
    "cancelled": "This gift was taken back.",
    "opened": "You have already opened this gift.",
    "busy": "Mobile battles are being resolved. Finish or stop them first.",
    "save_changed": "Your save changed in the meantime. Enter the code again.",
}

_REFUSALS = (
    (404, "unknown"),
    (409, "used"),
    (409, "choose"),
    (410, "expired"),
    (410, "cancelled"),
)
_MAX_REPLY = 8 * 1024
_MAX_SECONDS = 20

# Three groups of four, as in K7QM-2XPD-9RTA. There is no U in a code.
_GROUP = "([0-9A-TV-Za-tv-z]{4})"
_GAP = r"(\s{0,3}[-\u2010-\u2015\u2212]\s{0,3}|\s{1,3}|)"
_CODE = re.compile(
    # A lookahead, so that the next try can start inside this one.
    rf"(?<![^\W_])(?<![^\W_]-)(?={_GROUP}{_GAP}{_GROUP}{_GAP}{_GROUP}(?!-?[^\W_]))"
)
# "Your code is `", or "gift code " and then the first group.
_BEFORE = re.compile(r"code\W*(?:is\W*)?$", re.IGNORECASE)
_MISREAD = str.maketrans("OIL", "011")
_GIFT_ID = re.compile("[0-9A-Za-z-]{1,64}")
# Letters and a symbol that look like a space
_BLANK = "\u115f\u1160\u2800\u3164\uffa0"

# 15 digits, which JavaScript can still hold: the settings page gets every setting.
_SMALLEST_TRAINER_ID = 10**14


class GiftProblem(Exception):
    """Why a gift can't be opened: a ``reason`` for code, and words for the player."""

    def __init__(self, reason):
        super().__init__(PROBLEMS[reason])
        self.reason = reason


def read_code(text):
    """The gift code somewhere in ``text``, in capitals and without dashes, or None."""
    if not isinstance(text, str):
        return None
    text = unicodedata.normalize("NFKC", text)
    found = [match for match in _CODE.finditer(text) if _code_score(match)]
    if not found:
        return None
    # The note of a gift can have something like a code in it, too.
    best = max(
        found,
        key=lambda match: (
            bool(_BEFORE.search(text, max(0, match.start() - 20), match.start())),
            _code_score(match),
        ),
    )
    return "".join(best.group(1, 3, 5)).upper().translate(_MISREAD)


def _code_score(match):
    """How much this looks like a code and not like three words. 0: it doesn't."""
    groups = match.group(1, 3, 5)
    text = "".join(groups)
    gaps = {"-" if gap.strip() else bool(gap) for gap in match.group(2, 4)}
    mixed = sum(not group.isalpha() and not group.isdigit() for group in groups)
    if gaps == {"-"}:
        # One code in 90 has no digit. In capitals and with dashes it still is one.
        return 10 + mixed if mixed or text.isupper() else 0
    # "code K7QM 2XPD" is not the start of one, and neither is "come here 2027".
    same_case = text.isupper() or text.islower()
    return mixed if len(gaps) == 1 and same_case else 0


def claim_id(code):
    """Who opens the gift, in 32 hex characters. A gift belongs to the first one it gets.

    It has to be the same after a crash and on the player's other computers, so it comes
    from the save. AnkiSync has always copied ``trainer.id``, but nothing ever set it: it
    is 0 until the first gift gives it a number.
    The code is part of the hash, so the server can't tell which gifts one player opened.
    """
    with _saving():
        player = services.db.get_config_value("trainer.id")
        if type(player) is not int or player < _SMALLEST_TRAINER_ID:
            player = _SMALLEST_TRAINER_ID + secrets.randbelow(9 * _SMALLEST_TRAINER_ID)
            # Not Settings.set(), which hides a failed write.
            with services.db.lease_connection() as conn:
                try:
                    services.db.set_config_value("trainer.id", player)
                except Exception:
                    conn.rollback()  # Or the next try finds a number that isn't saved.
                    raise
        services.settings.config["trainer.id"] = player
    return hashlib.sha256(f"ankimon-gift:{player}:{code}".encode()).hexdigest()[:32]


def request_gift(code, claim):
    """Ask the server for the gift. Uses no database and no Qt, so it can run anywhere."""
    try:
        with requests.post(
            _claim_url(),
            # The server gives a locked gift only to an Ankimon that knows locks.
            json={"code": code, "claim_id": claim, "locks": True},
            headers={"User-Agent": "Ankimon"},
            timeout=(5, 10),
            allow_redirects=False,
            stream=True,
        ) as response:
            answer = _read_answer(response)
        if response.status_code == 200:
            return _checked_gift(answer.get("gift"))
    except (
        requests.ConnectionError,
        requests.Timeout,
        requests.exceptions.ChunkedEncodingError,
    ):
        raise GiftProblem("offline") from None
    except (requests.RequestException, ValueError, RecursionError):
        raise GiftProblem("server") from None
    refusal = (response.status_code, answer.get("error"))
    raise GiftProblem(refusal[1] if refusal in _REFUSALS else "server")


def _claim_url():
    url = urlsplit(GIFT_SERVER_URL)
    # The tests have a server on this computer.
    if url.scheme != "https" and (url.scheme, url.hostname) != ("http", "127.0.0.1"):
        raise GiftProblem("not_set_up")
    return f"{GIFT_SERVER_URL}/claim"


def choose_url(code):
    """The page where the player picks the Pokémon. The part after # stays in the browser."""
    return f"{GIFT_SERVER_URL}/choose#{code}"


def _read_answer(response):
    body = b""
    deadline = time.monotonic() + _MAX_SECONDS
    # Byte by byte: a larger chunk could take longer than the deadline to fill.
    for byte in response.iter_content(1):
        body += byte
        if len(body) > _MAX_REPLY or time.monotonic() > deadline:
            raise ValueError("The reply is too long.")
    answer = json.loads(body)
    if not isinstance(answer, dict):
        raise ValueError("The reply is not an object.")
    return answer


def _checked_gift(gift):
    """The parts of a gift that Ankimon uses. Raises ValueError if one of them is wrong."""
    pokemon = gift.get("pokemon") if isinstance(gift, dict) else None
    if not isinstance(pokemon, dict):
        raise ValueError("The gift has no Pokémon.")
    gift_id, note = gift.get("id"), gift.get("note")
    species, level, shiny = (pokemon.get(key) for key in ("id", "level", "shiny"))
    if not isinstance(gift_id, str) or not _GIFT_ID.fullmatch(gift_id):
        raise ValueError("The gift has no usable id.")
    # type() and not isinstance(), because True is an int.
    if type(species) is not int or not (
        1 <= species <= max(gen_ids.values()) or species in GMAX
    ):
        raise ValueError("The gift has an unknown species.")
    if type(level) is not int or not 1 <= level <= 100 or type(shiny) is not bool:
        raise ValueError("The gift has a wrong level or shiny value.")
    unlock_level = gift.get(UNLOCK_LEVEL) or 0
    # Without this error, a lock that can't be read would be no lock.
    if unlock_level and not is_unlock_level(unlock_level):
        raise ValueError("The gift has a wrong trainer level.")
    return {
        "id": gift_id,
        "pokemon": {"id": species, "level": level, "shiny": shiny},
        "note": note[:200] if isinstance(note, str) else "",
        "from": giver_name(gift.get("from")),
        # Only a clear no from the giver
        "tradable": gift.get("tradable") is not False,
        # The trainer level that the player needs to use it, or 0
        UNLOCK_LEVEL: unlock_level,
    }


def giver_name(name):
    """Who a gift is from, in at most 32 characters, or "". Show it as text, never as HTML."""
    if not isinstance(name, str):
        return ""
    # Controls, line ends, and what is invisible or turns the direction of the text
    hidden = ("Cc", "Cf", "Cs", "Zl", "Zp")
    seen = "".join(c for c in name if unicodedata.category(c) not in hidden)
    seen = seen.strip()[:32].rstrip()
    blank = all(c in _BLANK or unicodedata.category(c)[0] in "MZ" for c in seen)
    return "" if blank else seen


def why_not_traded(pokemon):
    """Why the player can't trade the Pokémon with this record, or "" if they can.

    Only this decides it for the PC and the trade window. Both also refuse the one in battle.
    """
    gift_id = pokemon.get("gift_id")
    if not gift_id or services.db.is_gift_tradable(gift_id):
        return ""
    name = giver_name(pokemon.get("gift_from"))
    keep = f"{name} gave you this one" if name else "You got this gift"
    return f"{keep} to keep, so it can't be traded."


def build_gift_pokemon(gift):
    """The record of a new Pokémon, with the marks of its gift."""
    gift = _checked_gift(gift)
    species, level, shiny = (gift["pokemon"][key] for key in ("id", "level", "shiny"))
    pokemon = build_pokemon(species, level, shiny)
    # An older Ankimon can lose all of them. AnkimonDB puts them back at its start.
    marks = {"gift_id": gift["id"], "gift_from": gift["from"]}
    if gift[UNLOCK_LEVEL]:
        marks[UNLOCK_LEVEL] = gift[UNLOCK_LEVEL]
    return {**pokemon, **marks}


def build_pokemon(species, level, shiny):
    """A new record like that of a caught Pokémon. The rest is rolled as for a wild one."""
    name = search_pokedex_by_id(species)
    base_stats = search_pokedex(name, "baseStats")
    abilities = search_pokedex(name, "abilities")
    pokemon = PokemonObject(
        individual_id=str(uuid.uuid4()),
        name=name,
        id=species,
        level=level,
        shiny=shiny,
        type=list(search_pokedex(name, "types")),
        base_stats=base_stats,
        # The hidden ability has the key "H".
        ability=random.choice([abilities[key] for key in abilities if key.isdigit()]),
        nature=random.choice(ALL_NATURES),
        gender=pick_random_gender(name),
        iv={stat: random.randint(0, 31) for stat in base_stats},
        attacks=get_random_moves_for_pokemon(name, level),
        growth_rate=get_growth_rate(species),
        base_experience=get_base_experience(species),
        tier="Gmax" if species in GMAX else get_tier_by_id(species) or "Normal",
        captured_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    return pokemon.to_dict()


def save_gift(gift, *, expected_db_identity=None):
    """Put the Pokémon of a gift in the collection and return it, once for each gift.

    ``expected_db_identity`` is ``services.db.identity_token()`` from before the request:
    the claim belongs to that save, and the player can have switched to another one.
    """
    db = services.db
    gift = _checked_gift(gift)
    pokemon = build_gift_pokemon(gift)
    with _saving():
        if expected_db_identity not in (None, db.identity_token()):
            raise GiftProblem("save_changed")
        if not db.save_gift_pokemon(
            pokemon, gift["id"], gift["note"], gift["tradable"]
        ):
            raise GiftProblem("opened")
    after_opening("gift", pokemon)
    return pokemon


def after_opening(event, pokemon):
    """What follows once a Pokémon that was given out is saved."""
    maybe_grant_shiny_charm(services.db)
    from .fossil_completion import maybe_show_fossil_completion_hint

    maybe_show_fossil_completion_hint(db=services.db)
    events.emit(
        event,
        pokemon=pokemon["name"],
        id=pokemon["id"],
        level=pokemon["level"],
        shiny=pokemon["shiny"],
        individual_id=pokemon["individual_id"],
    )
    try:
        from ..singletons import notify_stats_changed

        notify_stats_changed()
    except Exception:
        pass


@contextlib.contextmanager
def _saving():
    """A paused replay of mobile battles keeps the save locked. Don't make Anki wait."""
    try:
        with mobile_sync_guard():
            yield
    except MobileSyncBusy:
        raise GiftProblem("busy") from None
