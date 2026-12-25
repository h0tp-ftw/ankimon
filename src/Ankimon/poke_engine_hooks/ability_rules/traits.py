"""What the abilities have to remember about a Pokémon that the engine has no field for.

``Battler`` is the engine's Pokémon with those fields added. A turn changes them, and
the ability, types and stats an ability gives its holder, through one instruction of
Ankimon's own, so that they belong to the outcome that is played and are undone with
the others, as every change the engine makes is.
"""

from ...poke_engine import constants
from ...poke_engine.objects import Pokemon, StateMutator
from .layering import layer

#: ``(SET, side, new values, old values)``, each a tuple of (attribute, value) pairs.
SET = "_ankimon_set"
#: ``(IDLE, side, why)`` tells the battle text why a Pokémon did not use its move.
IDLE = "_ankimon_idle"
LOAFING = "truant"
IN_LOVE = "attract"

_DEFAULTS = {
    #: "M", "F", "N" when it has none, or None when it is not known.
    "_ankimon_gender": None,
    #: The form an ability brought its holder into, by Pokédex key. None for its own.
    "_ankimon_form": None,
    #: Its types from before Mimicry and the like changed them.
    "_ankimon_own_types": None,
    #: Abilities that work once in a battle and have.
    "_ankimon_spent": frozenset(),
    "_ankimon_loafing": False,
    #: Turns Slow Start still lasts.
    "_ankimon_slow": 0,
    #: ``(move, turns left)`` that Cursed Body disabled.
    "_ankimon_disabled": None,
    #: Turns until Perish Body has it faint.
    "_ankimon_perish": None,
    #: The moves Imposter copied.
    "_ankimon_copied": None,
}


class Battler(Pokemon):
    """The engine's Pokémon, with what Ankimon's ability rules remember about it."""

    __slots__ = tuple(_DEFAULTS)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, value in _DEFAULTS.items():
            setattr(self, name, value)


def as_battler(pokemon, gender=None):
    """``pokemon``, an engine Pokémon, as a ``Battler``."""
    if not isinstance(pokemon, Pokemon):
        return pokemon
    battler = Battler.__new__(Battler)
    for name in Pokemon.__slots__:
        setattr(battler, name, getattr(pokemon, name))
    for name, value in _DEFAULTS.items():
        setattr(battler, name, value)
    battler._ankimon_gender = gender if gender in ("M", "F") else gender and "N"
    return battler


def trait(pokemon, name):
    """One of ``_DEFAULTS``, also for a plain engine Pokémon, which has none of them."""
    return getattr(pokemon, name, _DEFAULTS[name])


def becomes(side, pokemon, **values):
    """The instruction that gives ``pokemon`` these ``values``, or None if it has them."""
    changed = {
        name: value
        for name, value in values.items()
        if hasattr(pokemon, name) and getattr(pokemon, name) != value
    }
    if not changed:
        return None
    old = tuple((name, getattr(pokemon, name)) for name in changed)
    return (SET, side, tuple(changed.items()), old)


def changes_ability(instructions):
    """Whether any of ``instructions`` gives a Pokémon another ability."""
    return any(
        step[0] == SET and any(name == "ability" for name, _ in step[2])
        for step in instructions
    )


def _mutator(original):
    def __init__(self, state):
        original(self, state)

        def write(side, values):
            pokemon = self.get_side(side).active
            for name, value in values:
                setattr(pokemon, name, value)

        self.apply_instructions[SET] = lambda side, new, old: write(side, new)
        self.reverse_instructions[SET] = lambda side, new, old: write(side, old)
        for steps in (self.apply_instructions, self.reverse_instructions):
            steps[IDLE] = lambda *_: None

    return __init__


def install():
    layer(StateMutator, "__init__", "traits", _mutator)
    # Named in the battle text, like the volatile statuses the engine already lists.
    constants.KNOWN_VOLATILE_STATUSES.update({"attract", "transform"})
