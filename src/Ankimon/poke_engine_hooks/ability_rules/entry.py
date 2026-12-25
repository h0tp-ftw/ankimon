"""Abilities that act as their holder enters the battle.

``patches.abilities`` runs them with every other entry ability, outside the turn, so
none of them can split it.
"""

from ...poke_engine import constants
from ...poke_engine.special_effects.abilities import on_switch_in
from . import forms
from .stat_stages import _as_simple_doubles_it, refuses_drop, through_contrary
from .suppression import ABILITY_SHIELD, effective_ability, effective_item
from .traits import becomes, trait

_MAX = constants.MAX_BOOSTS
#: The stat each of Ogerpon's masks raises.
_MASKS = {
    "embodyaspectcornerstone": constants.DEFENSE,
    "embodyaspecthearthflame": constants.ATTACK,
    "embodyaspectteal": constants.SPEED,
    "embodyaspectwellspring": constants.SPECIAL_DEFENSE,
}
_SYRUP = "supersweetsyrup"
IMPOSTER = "imposter"


def _changed(side, pokemon, stat, stages):
    """A clamped change of ``pokemon``'s ``stat``, as instructions."""
    now = pokemon.get_boost_from_boost_string(stat)
    change = max(-_MAX, min(_MAX, now + stages)) - now
    return [(constants.MUTATOR_BOOST, side, stat, change)] if change else []


def _raises(stat):
    def enter(state, side, entrant, other_side, foe):
        return _changed(side, entrant, stat, 1)

    return enter


def _download(state, side, entrant, other_side, foe):
    """Download: raises the attack the foe has the lower defense against."""
    if foe.hp <= 0:
        return None
    stats = foe.calculate_boosted_stats()
    physical = stats[constants.DEFENSE] < stats[constants.SPECIAL_DEFENSE]
    return _changed(
        side, entrant, constants.ATTACK if physical else constants.SPECIAL_ATTACK, 1
    )


def _supersweet_syrup(state, side, entrant, other_side, foe):
    """Supersweet Syrup: once in a battle, the foe becomes less evasive."""
    spent = trait(entrant, "_ankimon_spent")
    if _SYRUP in spent or foe.hp <= 0:
        return None
    used = becomes(side, entrant, _ankimon_spent=spent | {_SYRUP})
    steps = [used] if used else []
    stat = constants.EVASION
    if constants.SUBSTITUTE in foe.volatile_status:
        return steps
    stages = _as_simple_doubles_it(foe.ability, through_contrary({stat: -1}, entrant, foe)[stat])
    if stages < 0:
        if refuses_drop(foe.ability, effective_item(foe, entrant), stat):
            return steps
        if foe.ability == "mirrorarmor":
            return steps + _changed(side, entrant, stat, stages)
    return steps + _changed(other_side, foe, stat, stages)


def _brings_sun(state, side, entrant, other_side, foe):
    return on_switch_in.drought(state, side, entrant, other_side, foe)


def _charges_ground(state, side, entrant, other_side, foe):
    return on_switch_in.electricsurge(state, side, entrant, other_side, foe)


def _clears_field(state, side, entrant, other_side, foe):
    """Teraform Zero: every weather and terrain ends."""
    steps = []
    if state.weather is not None:
        steps.append((constants.MUTATOR_WEATHER_START, None, state.weather))
    if state.field is not None:
        steps.append((constants.MUTATOR_FIELD_END, state.field))
    return steps


def _starts_slowly(state, side, entrant, other_side, foe):
    step = becomes(side, entrant, _ankimon_slow=5)
    return [step] if step else None


def transform(mutator, side, other):
    """Imposter: the entrant turns into the Pokémon it faces, its HP aside.

    It takes over the ability as well, which then acts as its holder enters.
    """
    entrant, foe = mutator.get_side(side).active, mutator.get_side(other).active
    if (
        entrant.ability != IMPOSTER
        or effective_ability(entrant, foe) != IMPOSTER
        or foe.hp <= 0
        or constants.SUBSTITUTE in foe.volatile_status
        or constants.TRANSFORM in foe.volatile_status
        or not hasattr(entrant, "_ankimon_copied")
    ):
        return
    copied = (
        "attack",
        "defense",
        "special_attack",
        "special_defense",
        "speed",
        "attack_boost",
        "defense_boost",
        "special_attack_boost",
        "special_defense_boost",
        "speed_boost",
        "accuracy_boost",
        "evasion_boost",
    )
    values = {name: getattr(foe, name) for name in copied}
    values["types"] = list(foe.types)
    if entrant.item != ABILITY_SHIELD and foe.ability != IMPOSTER:
        values["ability"] = foe.ability
    values["_ankimon_copied"] = tuple(move[constants.ID] for move in foe.moves)
    mutator.apply(
        (
            becomes(side, entrant, **values),
            (constants.MUTATOR_APPLY_VOLATILE_STATUS, side, constants.TRANSFORM),
        )
    )


def install():
    on_switch_in.ability_lookup.update(
        download=_download,
        hadronengine=_charges_ground,
        orichalcumpulse=_brings_sun,
        slowstart=_starts_slowly,
        specialorder=_raises(constants.SPECIAL_ATTACK),
        supersweetsyrup=_supersweet_syrup,
        teraformzero=_clears_field,
        **{ability: _raises(stat) for ability, stat in _MASKS.items()},
        **forms.ENTRIES,
    )
