"""
Make the battle engine tolerate Ankimon Pokemon forms.

This module resolves alternate names to known engine Pokedex entries and patches
the small engine lookups that need that fallback.
"""

from ...poke_engine import constants
from ...poke_engine.data import pokedex as _engine_pokedex

_pokedex_key_cache = {}


def resolve_pokedex_key(name):
    """Return an engine-pokedex key for ``name`` (itself if canonical, else the
    longest base-species key it starts with), or ``None`` if nothing matches."""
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


class _FormTolerantPokedex:
    """Read-through view of the engine pokedex that resolves non-canonical form
    ids to their base species so id-keyed lookups (notably weight-based moves)
    never KeyError. Every other mapping operation delegates to the real pokedex."""

    __slots__ = ("_base",)
    # Only ever returned for a totally unresolvable id (no base-species prefix
    # exists) — eff. impossible for real data, since base species are always
    # present; a neutral weight keeps weight-based moves functional regardless.
    _FALLBACK = {constants.WEIGHT: 100.0}

    def __init__(self, base):
        self._base = base

    def __getitem__(self, key):
        base = self._base
        if key in base:
            return base[key]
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
    # 'allies' is the doubles target for Howl, Life Dew, Jungle Healing and Lunar
    # Blessing, but the engine never listed it as self-targeting, so anything keyed
    # on MOVE_TARGET_SELF resolved to the defender. In practice that is Howl alone:
    # the boost target in find_state_instructions flipped to the opponent, so the
    # player buffed the wild Pokemon's Attack. (The heals are unaffected -- recovery
    # goes through get_instructions_from_attacker_recovery, which keys on
    # heal_target, not on this list.) Ankimon is singles-only, so 'allies' is always
    # the user.
    if "allies" not in constants.MOVE_TARGET_SELF:
        constants.MOVE_TARGET_SELF.append("allies")


def _install_form_tolerant_pokedex():
    # Patch the modules whose lookups are keyed by a live battler's id/name. The
    # weight moves in modify_move are the confirmed crash; damage_calculator's
    # (terastallize-gated) STAB lookup is guarded defensively too. Always wraps the
    # raw dict so a module reload can't nest views.
    from ...poke_engine.special_effects.moves import modify_move
    from ...poke_engine import damage_calculator

    view = _FormTolerantPokedex(_engine_pokedex)
    modify_move.pokedex = view
    damage_calculator.pokedex = view
