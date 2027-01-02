"""The rules of a trade between two players. It needs no Qt and no server.

Each player sends the other a code with the numbers of their Pokémon. The two codes
together make two passwords, one for each player, and each needs the one of the other.
So both know that they agreed on the same two Pokémon. See docs/pokemon_trade/trade_code.md.

Players on other versions must be able to trade with this one: a code and its password may
never change. Read everything a code says before a password is shown. A code that fails
later costs a player their Pokémon, because the partner can be done by then.
"""

import hashlib
import random
import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from .collection_repair import add_missing_fields
from .encounter_data import ALL_NATURES, GMAX, MEGA
from .gift_lock import UNLOCK_LEVEL, is_unlock_level, unlock_level
from .ivs import ALL_TRAINED, STATS, add_training, stats_in, training_number
from .learnset_retrieval import get_random_moves_for_pokemon
from .pokedex_functions import (
    _load_moves_cache,
    _load_pokedex_cache,
    get_base_experience,
    get_growth_rate,
    search_pokedex_by_id,
)
from ..utils import get_tier_by_id

NATURES = tuple(nature.lower() for nature in ALL_NATURES)
SERIOUS = NATURES.index("serious")
TACKLE = 33

# The end of a password. Older versions refuse the one of a locked gift, and the one of a
# Pokémon that Bottle Caps trained, and ask for an update.
VERSION = "02"
LOCKED_VERSION = "03"
TRAINED_VERSION = "04"

# Species that Ankimon 2.1 to 2.7.1 don't have. They notice it after the passwords, when
# this player's trade is done. The code of a lock makes them refuse it before that.
# A species that is added later belongs in here, too.
LATER_SPECIES = frozenset({10314, 20001, 20002})

MAX_LEVEL = 100
MAX_MOVES = 4
MAX_EV, MAX_EVS, MAX_IV = 252, 510, 31
# Older versions of Ankimon gave out EVs up to 255 and IVs from 1 to 32. Those players did
# nothing wrong, so their codes are read, and what is too much is cut off.
OLD_MAX_EV, OLD_MAX_IV = 255, 32

_CODE = re.compile(r"(?<![\w.,-])-?\d+(?:\s*,\s*-?\d+){15,}(?:\s*,)?")
_PASSWORD = re.compile(r"(?<![0-9a-z])[0-9a-f]{32}\d{2}(?![0-9a-z])", re.IGNORECASE)


class TradeProblem(ValueError):
    """Why a trade isn't possible, as a sentence for the player."""


@dataclass(frozen=True)
class Offer:
    """What a trade code says."""

    code: str
    versioned: bool  # False for a code from Ankimon 2.03 or older, which has no nature
    lock: int  # The trainer level that the Pokémon needs, or 0
    training: int  # The ``training_number`` of what Bottle Caps trained, or 0
    species: int
    level: int
    gender: int
    shiny: int
    evs: tuple
    ivs: tuple
    nature: int
    moves: tuple

    @property
    def canonical(self):
        """The numbers in the order that both players' passwords are made from."""
        moves = (*self.moves, *[TACKLE] * MAX_MOVES)[:MAX_MOVES]
        more = [self.lock, self.training] if self.training else [self.lock] if self.lock else []
        return _join(
            self.species, self.level, self.gender, self.shiny,
            *self.evs, *self.ivs, self.nature, *moves, *more,
        )  # fmt: skip

    @property
    def version(self):
        """The end that a password needs for this Pokémon."""
        if self.training:
            return TRAINED_VERSION
        return LOCKED_VERSION if self.lock else VERSION


def _join(*numbers):
    return ",".join(map(str, numbers))


def _number(value):
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0


# ---------------- Writing a code ----------------
def trade_code(record):
    """The code for a Pokémon, from its record."""
    numbers = [
        _number(record.get("id")),
        max(1, _number(record.get("level"))),
        {"M": 0, "F": 1}.get(record.get("gender"), 2),
        1 if record.get("shiny") else 0,
        *_cut_evs(_six(record.get("ev"))),
        *(min(iv, MAX_IV) for iv in _six(record.get("iv"))),
    ]
    moves = [_move_number(move) for move in _moves_of(record)]
    lock, training = unlock_level(record), training_number(record)
    if training:
        # Versions without the species can't read this start either.
        start = [-202, training, lock]
    else:
        lock = lock or (1 if numbers[0] in LATER_SPECIES else 0)
        start = [-201, lock] if lock else [-200]
    nature = str(record.get("nature") or "").lower()
    nature = NATURES.index(nature) if nature in NATURES else SERIOUS
    return _join(*start, *numbers, nature, *moves)


def old_format(offer):
    """The code of an own Pokémon for a partner with Ankimon 2.03 or older."""
    return _join(
        offer.species, offer.level, offer.gender, offer.shiny,
        *offer.evs, *offer.ivs, *offer.moves,
    )  # fmt: skip


def why_not_old_format(offer, name):
    """Why a partner with Ankimon 2.03 or older can't get this Pokémon, or ""."""
    if offer.training:
        return "Your partner's code is too old for a Pokémon with Bottle Cap training. Ask them to update."
    # A newer version makes the same code when they tick its Legacy Mode.
    update = "Ask them to update, or to turn off Legacy Mode."
    if offer.lock and offer.species not in LATER_SPECIES:
        return f"Your partner's code is too old for a locked Pokémon. {update}"
    # They only find a species by its number in the Pokédex. Their trade would fail at the
    # very end, after yours is done.
    if (species_data(offer.species) or {}).get("species_id") != offer.species:
        return f"Your partner's code is too old for {name}. {update}"
    return ""


def _six(stats):
    """The six values in the order of a code, whatever the order in the save."""
    stats = stats if isinstance(stats, dict) else {}
    return [max(0, _number(stats.get(key))) for key in STATS]


def _cut_evs(evs):
    evs = [min(ev, MAX_EV) for ev in evs]
    too_many = sum(evs) - MAX_EVS
    for i in reversed(range(len(evs))):
        if too_many <= 0:
            break
        cut = min(evs[i], too_many)
        evs[i] -= cut
        too_many -= cut
    return evs


def _moves_of(record):
    moves = record.get("attacks")
    moves = moves if isinstance(moves, list) else []
    return [move for move in moves if isinstance(move, str) and move][:MAX_MOVES]


def _move_number(name):
    moves = _load_moves_cache()
    name = name.lower()
    # Older trades saved names as they are shown, such as King's Shield.
    move = moves.get(name) or moves.get(re.sub(r"[^a-z0-9]", "", name))
    if not move:
        move = next((m for m in moves.values() if m["name"].lower() == name), {})
    return move.get("num", TACKLE)


# ---------------- Reading a code ----------------
def split_code(code):
    """The normal code in one that says more, the trainer level that the Pokémon needs, or
    0, and the ``training_number`` of what Bottle Caps trained, or 0.

    A locked gift has "-201,<level>," in place of "-200,", and a trained Pokémon has
    "-202,<training>,<level or 0>,". Older versions of Ankimon can't read that. They would
    not notice another number at the end, and lose what it says.
    """
    start, *rest = (part.strip() for part in str(code).strip().split(","))
    extra = {"-201": 1, "-202": 2}.get(start)
    if not extra or len(rest) < extra or not all(n.isdecimal() for n in rest[:extra]):
        return code, 0, 0
    *training, level = map(int, rest[:extra])
    training = training[0] if training else 0
    if start == "-202" and not 1 <= training <= ALL_TRAINED:
        return code, 0, 0
    if not (is_unlock_level(level) or (training and level == 0)):
        return code, 0, 0
    return ",".join(["-200", *rest[extra:]]), level, training


def find_code(text):
    """The trade code in a message, or "". Players copy the words around it, too."""
    # A password can follow the last comma and start with digits.
    found = _CODE.search(_PASSWORD.sub(" ", str(text)[:20000]))
    if not found:
        return ""
    # Spaces and line ends come from the chat. The password needs every other character.
    code = re.sub(r"\s", "", found[0])
    if start := re.search(r"-20[012],", code):  # After a number of the sentence
        code = code[start.start() :]
    # Older versions end the code of a Pokémon without moves in a comma, and it counts for
    # their password. After anything else, it belongs to the sentence.
    ends_in_comma = code.endswith(",") and code.count(",") == 16
    return code if ends_in_comma else code.rstrip(",")


def find_password(text):
    """The password in a message, or ""."""
    found = _PASSWORD.search(str(text)[:20000])
    return found[0].lower() if found else ""


def read_code(code, *, high_levels=False):
    """The ``Offer`` in a code from ``find_code``, checked in full.

    ``high_levels`` is whether this player has removed the level cap.
    """
    normal, lock, training = split_code(code)
    parts = str(normal).split(",")
    if parts[-1] == "":
        parts.pop()
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        raise TradeProblem("That isn't a trade code.") from None
    versioned = numbers[:1] == [-200]
    if versioned:
        numbers = numbers[1:]
    if len(numbers) < (17 if versioned else 16):
        raise TradeProblem("Some of this code is missing. Copy all of it.")
    species, level, gender, shiny = numbers[:4]
    evs, ivs = tuple(numbers[4:10]), tuple(numbers[10:16])
    nature = numbers[16] if versioned else SERIOUS
    moves = tuple(numbers[17 if versioned else 16 :])
    possible = (
        0 < species < 10**9
        and 1 <= level < 10**9  # The PC takes more for damage.
        and gender in (0, 1, 2, 3)  # 3 was for a Pokémon without a gender in the save
        and shiny in (0, 1)
        and all(0 <= ev <= OLD_MAX_EV for ev in evs)
        and all(0 <= iv <= OLD_MAX_IV for iv in ivs)
        and 0 <= nature < len(NATURES)
        and len(moves) <= MAX_MOVES
    )
    if not possible:
        raise TradeProblem("No Pokémon can be like the one in this code.")
    if species_data(species) is None:
        raise TradeProblem("Your Ankimon doesn't know this Pokémon. Update it first.")
    if level > MAX_LEVEL and not high_levels:
        raise TradeProblem(
            f"This Pokémon is Lv {level}. To get it, turn on Remove Level Cap in Settings."
        )
    return Offer(
        code, versioned, lock, training,
        species, level, gender, shiny, evs, ivs, nature, moves,
    )  # fmt: skip


def species_data(species):
    """What the Pokédex has about a species or form, or None if it isn't there."""
    data = _load_pokedex_cache().get(search_pokedex_by_id(species))
    return data if data and data.get("baseStats") else None


# ---------------- The password ----------------
def passwords(mine, theirs):
    """The password of this player, and the one they need from the partner.

    Both players' versions of Ankimon have to work out the same two from the two offers.
    """
    version = max(mine.version, theirs.version)
    # An older version makes them from the text of the codes, and not from the numbers.
    as_text = version == VERSION and not (mine.versioned and theirs.versioned)
    a, b = (mine.code, theirs.code) if as_text else (mine.canonical, theirs.canonical)
    digest = hashlib.sha256("|".join(sorted((a, b))).encode()).hexdigest()
    halves = digest[:32] + version, digest[32:] + version
    return halves if a < b else halves[::-1]


# ---------------- The Pokémon that arrives ----------------
def received_pokemon(offer):
    """The record of the Pokémon in a code. What a code can't say starts new."""
    data = species_data(offer.species)
    name = search_pokedex_by_id(offer.species)
    base_stats = dict(data["baseStats"])
    abilities = [
        ability for key, ability in data.get("abilities", {}).items() if key.isdigit()
    ]
    # Another version can have moves that this one doesn't know. The others stay.
    moves = [move for number in offer.moves if (move := _move_name(number))]
    pokemon = {
        "name": name,
        "nickname": "",
        "ability": random.choice(abilities) if abilities else "No Ability",
        "id": offer.species,
        "tier": _tier(offer.species),
        "gender": {0: "M", 1: "F"}.get(offer.gender, "N"),
        "level": offer.level,
        "type": list(data["types"]),
        "stats": base_stats,
        "base_stats": dict(base_stats),
        "ev": dict(zip(STATS, _cut_evs(offer.evs))),
        "iv": dict(zip(STATS, (min(iv, MAX_IV) for iv in offer.ivs))),
        "attacks": moves or get_random_moves_for_pokemon(name, offer.level),
        "growth_rate": get_growth_rate(data["species_id"]),
        "base_experience": get_base_experience(offer.species),
        "friendship": 0,
        "pokemon_defeated": 0,
        "everstone": False,
        "shiny": bool(offer.shiny),
        "nature": NATURES[offer.nature],
        "mega": False,
        "special_form": None,
        "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "individual_id": str(uuid.uuid4()),
        "xp": 0,
    }
    if offer.lock and not (offer.lock == 1 and offer.species in LATER_SPECIES):
        pokemon[UNLOCK_LEVEL] = offer.lock
    add_training(pokemon, stats_in(offer.training))
    # It arrives healthy. The same formula as for every other Pokémon in the save.
    from ..pyobj.database_manager import AnkimonDB

    pokemon["current_hp"] = AnkimonDB._pokemon_max_hp(pokemon) or 1
    # Without a held item of its own, it could get a copy of another one's.
    add_missing_fields(pokemon)
    return pokemon


def _tier(species):
    for tier, members in (("Gmax", GMAX), ("Mega", MEGA)):
        if species in members:
            return tier
    return get_tier_by_id(species) or "Normal"


def _move_name(number):
    moves = _load_moves_cache()
    return next((key for key, move in moves.items() if move.get("num") == number), None)
