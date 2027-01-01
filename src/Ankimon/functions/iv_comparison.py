"""Whether a wild Pokémon is stronger than what you have: its IVs add up to more than
those of any Pokémon you own in its evolution line. Levels don't count.

The HUD's IV+, the automatic catches and Auto-Resolve All share this.
"""

from collections import defaultdict
from functools import lru_cache

from ..services import services
from .pokedex_functions import (
    _load_poke_species_cache,
    _load_pokedex_id_index,
    get_species_id,
    safe_int,
)

STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def _line(pokemon_id):
    """The number of its evolution line, which every form of a species shares."""
    species = _load_poke_species_cache().get(get_species_id(pokemon_id)) or {}
    return safe_int(species.get("evolution_chain_id"), default=None)


@lru_cache(maxsize=1)
def _members():
    """The ids in each evolution line. They never change while Anki runs."""
    members = defaultdict(list)
    for pokemon_id in _load_pokedex_id_index():
        members[_line(pokemon_id)].append(pokemon_id)
    return members


def _total(pokemon):
    iv = getattr(pokemon, "iv", None)
    try:
        return sum(int(iv[stat]) for stat in STATS)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


class OwnedIVs:
    """The best total you own in each evolution line, read when it is first needed.

    Auto-Resolve All keeps one for all its battles and adds what it catches."""

    def __init__(self, db):
        self._db, self._best = db, {}

    def _best_of(self, line):
        if line not in self._best:
            self._best[line] = self._db.best_iv_total(_members()[line])
        return self._best[line]

    def beaten_by(self, pokemon):
        line, total = _line(pokemon.id), _total(pokemon)
        if line is None or total is None:
            return False
        best = self._best_of(line)
        return best is not None and total > best

    def add(self, pokemon):
        line, total = _line(pokemon.id), _total(pokemon)
        if line is not None and total is not None:
            self._best[line] = max(total, self._best_of(line) or 0)


def is_stronger(pokemon):
    return services.db is not None and OwnedIVs(services.db).beaten_by(pokemon)


def always_catches_stronger(pokemon, settings):
    """Whether **Always catch stronger Pokémon** wants it, in an automatic battle."""
    return bool(settings.get("battle.auto_catch_better_iv", False)) and is_stronger(
        pokemon
    )
