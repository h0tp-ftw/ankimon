"""Convert Ankimon Pokémon objects to engine data and handle engine lookups for alternate forms."""

from ..poke_engine import constants
from ..poke_engine.data import pokedex as _engine_pokedex
from ..poke_engine.helpers import normalize_name

_pokedex_key_cache = {}


def is_engine_move(move_name: str) -> bool:
    """Whether the engine can simulate ``move_name`` (it raises on unknown moves)."""
    from ..poke_engine.data import all_move_json
    return normalize_name(move_name) in all_move_json


def is_engine_type(type_name: str) -> bool:
    """Whether the engine knows the type ``type_name`` (it raises on unknown types)."""
    from ..poke_engine.damage_calculator import pokemon_type_indicies

    return normalize_name(type_name) in pokemon_type_indicies


def resolve_pokedex_key(name):
    """Find the known base species for a form name, if the engine has one."""
    if name in _engine_pokedex:
        return name
    if name in _pokedex_key_cache:
        return _pokedex_key_cache[name]
    best = None
    for key in _engine_pokedex:
        if name.startswith(key) and (best is None or len(key) > len(best)):
            best = key
    _pokedex_key_cache[name] = best
    return best


def _species_with_weight(name):
    """The longest species name ``name`` starts with whose weight is known."""
    known = (
        key
        for key, entry in _engine_pokedex.items()
        if name.startswith(key) and entry.get(constants.WEIGHT)
    )
    return max(known, key=len, default=None)


class _FormTolerantPokedex:
    """Look up alternate form ids through their base species when needed.

    The data gives Gigantamax forms and Eternamax Eternatus a weight of 0, for
    unknown. They weigh as much as their species here, or Heavy Slam would do
    nothing for them and Low Kick next to nothing against them.
    """
    __slots__ = ("_base", "_weighed")
    _FALLBACK = {constants.WEIGHT: 100.0}

    def __init__(self, base):
        self._base = base
        self._weighed = {}

    def __getitem__(self, key):
        base = self._base
        if key in base:
            entry = base[key]
            if entry.get(constants.WEIGHT):
                return entry
            if key not in self._weighed:
                species = base.get(_species_with_weight(key), self._FALLBACK)
                self._weighed[key] = {**entry, constants.WEIGHT: species[constants.WEIGHT]}
            return self._weighed[key]
        resolved = resolve_pokedex_key(key)
        return base[resolved] if resolved is not None else self._FALLBACK

    def __contains__(self, key):
        return key in self._base

    def __iter__(self):
        return iter(self._base)

    def __len__(self):
        return len(self._base)

    def get(self, key, default=None):
        return self._base.get(key, default)

    def keys(self):
        return self._base.keys()

    def values(self):
        return self._base.values()

    def items(self):
        return self._base.items()


def _patch_engine_constants():
    """Make doubles-targeted ally moves affect the user in Ankimon battles, and name
    the Flash Fire boost for the battle text."""
    if "allies" not in constants.MOVE_TARGET_SELF:
        constants.MOVE_TARGET_SELF.append("allies")
    constants.KNOWN_VOLATILE_STATUSES.add("flashfire")


def _install_form_tolerant_pokedex():
    """Allow engine lookups to use a form's base-species entry as a fallback."""
    from ..poke_engine.special_effects.moves import modify_move
    from ..poke_engine import damage_calculator

    view = _FormTolerantPokedex(_engine_pokedex)
    modify_move.pokedex = view
    damage_calculator.pokedex = view
