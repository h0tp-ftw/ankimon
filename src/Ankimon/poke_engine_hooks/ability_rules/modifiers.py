"""Abilities that change how strong a move is: the ones the engine has no rule for.

The engine never rolls a critical hit. The only ones it knows are those of the moves
that always land one, which are half again as strong, so that is what Merciless gives,
Sniper adds to, and Battle Armor and Shell Armor take away.
"""

from ...poke_engine import constants, damage_calculator, find_state_instructions
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.moves import modify_move
from .layering import layer, layer_damage, layer_lookup
from .power import _HITS_DEFENSE, _times_power
from .suppression import effective_ability, effective_weather, shown_as
from .traits import trait

CHARGE = "charge"
SUNNY = frozenset({constants.SUN, constants.DESOLATE_LAND})
#: Moves the engine already gives the power of their sure critical hit.
_SURE_CRITS = frozenset({"flowertrick", "surgingstrikes", "wickedblow"})
#: Set on a move that lands a critical hit, to how much stronger that makes it.
_CRIT = "_ankimon_crit"
_WEIGHT_FACTORS = {"heavymetal": 2, "lightmetal": 0.5}


def lands_crit(move):
    """Whether the resolved ``move`` is one of the critical hits the engine knows."""
    return crit_factor(move) > 1


def crit_factor(move):
    return move.get(_CRIT, 1.5 if move[constants.ID] in _SURE_CRITS else 1)


# --- The attacker's --------------------------------------------------------------


def _merciless(move, other_move, attacker, defender, first_move, weather):
    """Merciless: every hit on a poisoned target is a critical one."""
    if (
        defender.status in (constants.POISON, constants.TOXIC)
        and move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
        and not lands_crit(move)
    ):
        return {**_times_power(move, 1.5), _CRIT: 1.5}
    return move


def _sniper(move, other_move, attacker, defender, first_move, weather):
    """Sniper: critical hits are half again as strong as others'."""
    if lands_crit(move):
        return {**_times_power(move, 1.5), _CRIT: crit_factor(move) * 1.5}
    return move


def _flare_boost(move, other_move, attacker, defender, first_move, weather):
    """Flare Boost: special moves are half again as strong while its holder is burned."""
    if (
        attacker.status == constants.BURN
        and move[constants.CATEGORY] == constants.SPECIAL
    ):
        return _times_power(move, 1.5)
    return move


def _rivalry(move, other_move, attacker, defender, first_move, weather):
    """Rivalry: a quarter stronger against its own gender, a quarter weaker against the other."""
    own, other = (trait(p, "_ankimon_gender") for p in (attacker, defender))
    if not {own, other} <= {"M", "F"}:
        return move
    return _times_power(move, 1.25 if own == other else 0.75)


def _long_reach(move, other_move, attacker, defender, first_move, weather):
    """Long Reach: its holder's moves never touch the target."""
    flags = move[constants.FLAGS]
    if constants.CONTACT not in flags:
        return move
    kept = {name: on for name, on in flags.items() if name != constants.CONTACT}
    return {**move, constants.FLAGS: kept}


# --- The defender's --------------------------------------------------------------


def _no_crits(move, attacker, defender):
    """Battle Armor, Shell Armor: no hit on the holder is a critical one."""
    if lands_crit(move):
        return {**_times_power(move, 1 / crit_factor(move)), _CRIT: 1}
    return move


def _heatproof(move, attacker, defender):
    """Heatproof: Fire moves are half as strong. ``turns`` halves its burn damage."""
    return _times_power(move, 0.5) if move[constants.TYPE] == "fire" else move


# --- Moves -----------------------------------------------------------------------


def _weight(pokemon):
    return modify_move.pokedex[pokemon.id][constants.WEIGHT] * _WEIGHT_FACTORS.get(
        pokemon.ability, 1
    )


def _by_target_weight(original):
    """Low Kick, Grass Knot against a Heavy Metal or Light Metal holder."""

    def modify(side, move, other_move, attacker, defender, *turn):
        if defender.ability not in _WEIGHT_FACTORS:
            return original(side, move, other_move, attacker, defender, *turn)
        weight = _weight(defender)
        for limit, power in ((10, 20), (25, 40), (50, 60), (100, 80), (200, 100)):
            if weight < limit:
                break
        else:
            power = 120
        return {**move, constants.BASE_POWER: power}

    return modify


def _by_both_weights(original):
    """Heavy Slam, Heat Crash with a Heavy Metal or Light Metal holder on either side."""

    def modify(side, move, other_move, attacker, defender, *turn):
        if _WEIGHT_FACTORS.keys().isdisjoint((attacker.ability, defender.ability)):
            return original(side, move, other_move, attacker, defender, *turn)
        own, other = _weight(attacker), _weight(defender)
        for times, power in ((5, 120), (4, 100), (3, 80), (2, 60)):
            if own >= other * times:
                break
        else:
            power = 40
        return {**move, constants.BASE_POWER: power}

    return modify


def _judgment(side, move, other_move, attacker, *turn):
    """Judgment takes the type of its user's plate."""
    kind = held_type(attacker, "plate")
    return {**move, constants.TYPE: kind} if kind else move


#: The type each plate gives Arceus. A memory has its type in its name.
_PLATES = {
    "dracoplate": "dragon",
    "dreadplate": "dark",
    "earthplate": "ground",
    "fistplate": "fighting",
    "flameplate": "fire",
    "icicleplate": "ice",
    "insectplate": "bug",
    "ironplate": "steel",
    "meadowplate": "grass",
    "mindplate": "psychic",
    "pixieplate": "fairy",
    "skyplate": "flying",
    "splashplate": "water",
    "spookyplate": "ghost",
    "stoneplate": "rock",
    "toxicplate": "poison",
    "zapplate": "electric",
}


def held_type(pokemon, kind):
    """The type of the ``kind`` ("plate" or "memory") ``pokemon`` holds, or None."""
    item = pokemon.item or ""
    if kind == "plate":
        return _PLATES.get(item)
    held = item.removesuffix("memory")
    return held if held != item and held in damage_calculator.pokemon_type_indicies else None


# --- What depends on the field ---------------------------------------------------


def _stat_changes(attacker, defender, move, conditions):
    """The stats each battler is to have for this move, by its ability and the field."""
    own = effective_ability(attacker, defender)
    other = effective_ability(defender, attacker, move_user=attacker)
    weather = effective_weather(attacker, defender, conditions.get(constants.WEATHER))
    sunny = weather in SUNNY
    attack = special = 1
    if own == "orichalcumpulse" and sunny:
        attack = 4 / 3
    elif own == "flowergift" and sunny:
        attack = 1.5
    elif own == "slowstart" and trait(attacker, "_ankimon_slow"):
        attack = 0.5
    elif (
        own == "hadronengine"
        and conditions.get(constants.TERRAIN) == constants.ELECTRIC_TERRAIN
    ):
        special = 4 / 3
    strikes = {}
    if attack != 1:
        strikes["attack"] = attacker.attack * attack
    if special != 1:
        strikes["special_attack"] = attacker.special_attack * special
    # ``power`` has Psyshock and its like divided by the plain Special Defense.
    if other == "flowergift" and sunny and move[constants.ID] not in _HITS_DEFENSE:
        return strikes, {"special_defense": defender.special_defense * 1.5}
    return strikes, {}


def _power_factor(attacker, defender, move):
    factor = 1
    if CHARGE in attacker.volatile_status and move[constants.TYPE] == "electric":
        factor *= 2
    if (
        defender.ability == "terashell"
        and defender.hp == defender.maxhp
        and effective_ability(defender, attacker, move_user=attacker) == "terashell"
    ):
        # Tera Shell: at full HP nothing is more than not very effective.
        effect = damage_calculator.type_effectiveness_modifier(
            move[constants.TYPE], defender.types
        )
        if effect > 0.5:
            factor *= 0.5 / effect
    return factor


def _damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        if (
            not isinstance(move, dict)
            or move.get(constants.CATEGORY) not in constants.DAMAGING_CATEGORIES
        ):
            return original(attacker, defender, move, conditions, calc_type)
        factor = _power_factor(attacker, defender, move)
        if factor != 1:
            move = _times_power(move, factor)
        strikes, stands = _stat_changes(attacker, defender, move, conditions or {})
        with shown_as(attacker, **strikes), shown_as(defender, **stands):
            return original(attacker, defender, move, conditions, calc_type)

    return calculate


def _speed(original):
    def get_effective_speed(state, side):
        speed = original(state, side)
        holder = side.active
        if holder.ability == "slowstart" and trait(holder, "_ankimon_slow"):
            foe = state.opponent if side is state.user else state.user
            if effective_ability(holder, foe.active) == "slowstart":
                speed = int(speed / 2)
        return speed

    return get_effective_speed


def install():
    modify_attack_being_used.ability_lookup.update(
        flareboost=_flare_boost,
        longreach=_long_reach,
        merciless=_merciless,
        # Its accuracy is in ``accuracy``.
        mindseye=modify_attack_being_used.scrappy,
        rivalry=_rivalry,
        sniper=_sniper,
    )
    modify_attack_against.ability_lookup.update(
        battlearmor=_no_crits, shellarmor=_no_crits, heatproof=_heatproof
    )
    for move in ("grassknot", "lowkick"):
        layer_lookup(modify_move.move_lookup, move, "modifiers", _by_target_weight)
    for move in ("heatcrash", "heavyslam"):
        layer_lookup(modify_move.move_lookup, move, "modifiers", _by_both_weights)
    modify_move.move_lookup["judgment"] = _judgment
    layer_damage("modifiers", _damage)
    layer(find_state_instructions, "get_effective_speed", "modifiers", _speed)
