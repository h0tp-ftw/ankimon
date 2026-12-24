"""How strong a move is for one ability, and against which defense.

The engine's handlers for Transistor, Reckless and Dry Skin stop short of what
the abilities do, and its damage formula reads Unaware on the defender against
the wrong stat: a special move still gets the attacker's stat stages.

Psyshock and its like are special moves that hit Defense. The engine gives them
the ratio of the target's two defenses as extra power, and leaves out what else
changes either one: an Assault Vest, a sandstorm, Fur Coat.
"""

from ...poke_engine import constants
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.items import modify_attack_against as items_against
from ...poke_engine.special_effects.moves import modify_move
from .layering import layer_damage, layer_lookup
from .on_hit import turns_away
from .suppression import effective_ability, shown_as

UNAWARE = "unaware"
#: Moves whose user crashes on a miss, which the engine's move data does not say.
_CRASHES_TOO = frozenset({"supercellslam"})
#: Special moves that hit Defense.
_HITS_DEFENSE = frozenset({"psyshock", "psystrike", "secretsword"})
#: The volatile statuses with which Protosynthesis and Quark Drive raise a defense.
_RAISED_DEFENSE = frozenset({"protosynthesisdef", "quarkdrivedef"})
_RAISED_SPECIAL_DEFENSE = frozenset({"protosynthesisspd", "quarkdrivespd"})


def _times_power(attacking_move, factor):
    attacking_move = attacking_move.copy()
    attacking_move[constants.BASE_POWER] *= factor
    return attacking_move


def _transistor(
    attacking_move, defending_move, attacking_pokemon, defending_pokemon, first_move, weather
):
    """Transistor: Electric moves are 1.3 times as strong (the engine has its Gen 8 value)."""
    if attacking_move[constants.TYPE] == "electric":
        attacking_move = _times_power(attacking_move, 1.3)
    return attacking_move


def _reckless(
    attacking_move, defending_move, attacking_pokemon, defending_pokemon, first_move, weather
):
    """Reckless: moves that hurt their own user, by recoil or by crashing, are
    1.2 times as strong."""
    if (
        constants.RECOIL in attacking_move
        or constants.CRASH in attacking_move
        or attacking_move[constants.ID] in _CRASHES_TOO
    ):
        attacking_move = _times_power(attacking_move, 1.2)
    return attacking_move


def _dry_skin(attacking_move, attacking_pokemon, defending_pokemon):
    """Dry Skin: a Water move heals the holder as it does a Water Absorb holder, and
    Fire hurts it a quarter more."""
    attacking_move = turns_away(attacking_move, attacking_pokemon, defending_pokemon)
    if (
        attacking_move[constants.TYPE] == "fire"
        and attacking_move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
    ):
        attacking_move = _times_power(attacking_move, 1.25)
    return attacking_move


def _hits_defense(side, move, other_move, attacker, defender, first, weather, terrain):
    """Psyshock, Psystrike, Secret Sword: hit Defense instead of Special Defense.

    The damage formula divides by the Special Defense of a special move's target,
    with all it finds that raises it. The power makes up for exactly that, and
    divides by Defense as the formula has it for a physical move.
    """
    if effective_ability(attacker, defender) == UNAWARE:
        special, physical = defender.special_defense, defender.defense
    else:
        stats = defender.calculate_boosted_stats()
        special, physical = stats[constants.SPECIAL_DEFENSE], stats[constants.DEFENSE]
    if weather == constants.SAND and "rock" in defender.types:
        special = int(special * 1.5)
    elif weather == constants.SNOW and "ice" in defender.types:
        physical = int(physical * 1.5)
    if not _RAISED_SPECIAL_DEFENSE.isdisjoint(defender.volatile_status):
        special *= 1.3
    if not _RAISED_DEFENSE.isdisjoint(defender.volatile_status):
        physical *= 1.3
    return _times_power(move, special / physical)


def _by_defense(original):
    """Have what raises one defense only treat ``_HITS_DEFENSE`` as physical moves."""

    def against(attacking_move, attacking_pokemon, defending_pokemon):
        if attacking_move[constants.ID] not in _HITS_DEFENSE:
            return original(attacking_move, attacking_pokemon, defending_pokemon)
        physical = {**attacking_move, constants.CATEGORY: constants.PHYSICAL}
        changed = original(physical, attacking_pokemon, defending_pokemon)
        return {**changed, constants.CATEGORY: attacking_move[constants.CATEGORY]}

    return against


def _damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        # Zero stages make the engine's own Unaware branch land on the plain stat.
        # Photon Geyser and Moongeist Beam ignore the target's ability.
        if (
            defender.ability == UNAWARE
            and isinstance(move, dict)
            and move.get(constants.CATEGORY) == constants.SPECIAL
            and not move.get("ignoreAbility")
            and effective_ability(defender, attacker, move_user=attacker) == UNAWARE
        ):
            with shown_as(attacker, special_attack_boost=0):
                return original(attacker, defender, move, conditions, calc_type)
        return original(attacker, defender, move, conditions, calc_type)

    return calculate


def install():
    modify_attack_being_used.ability_lookup.update(
        transistor=_transistor, reckless=_reckless
    )
    modify_attack_against.ability_lookup["dryskin"] = _dry_skin
    modify_move.move_lookup.update(dict.fromkeys(_HITS_DEFENSE, _hits_defense))
    for ability in ("furcoat", "marvelscale"):
        layer_lookup(
            modify_attack_against.ability_lookup, ability, "power.defense", _by_defense
        )
    layer_lookup(items_against.item_lookup, "assaultvest", "power.defense", _by_defense)
    layer_damage("power", _damage)
