"""How strong a move is for one ability, and against which defense.

The engine's handlers for Transistor, Reckless, Technician, Solar Power and Dry Skin
aren't what the abilities do, it has none for Grass Pelt and Shell Armor, and its damage
formula reads Unaware on the defender against the wrong stat: a special move still gets
the attacker's stat stages.

Psyshock and its like are special moves that hit Defense. The engine gives them
the ratio of the target's two defenses as extra power, and leaves out what else
changes either one: an Assault Vest, a sandstorm, Fur Coat.
"""

from ...poke_engine import constants, instruction_generator
from ...poke_engine.data import all_move_json
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.items import modify_attack_against as items_against
from ...poke_engine.special_effects.items import modify_attack_being_used as items_used
from ...poke_engine.special_effects.moves import modify_move
from .layering import layer, layer_damage, layer_lookup
from .on_hit import turns_away
from .suppression import effective_ability, shown_as

UNAWARE = "unaware"
GRASS_PELT = "grasspelt"
#: Special moves that hit Defense.
_HITS_DEFENSE = frozenset({"psyshock", "psystrike", "secretsword"})
#: The volatile statuses with which Protosynthesis and Quark Drive raise a defense.
_RAISED_DEFENSE = frozenset({"protosynthesisdef", "quarkdrivedef"})
_RAISED_SPECIAL_DEFENSE = frozenset({"protosynthesisspd", "quarkdrivespd"})
#: Moves that always land a critical hit, which the engine has as 1.5 times the power.
_ALWAYS_CRITICAL = frozenset({"flowertrick", "surgingstrikes", "wickedblow"})
#: Marks a move that Sheer Force made stronger.
_SHEER_FORCE = "_ankimon_sheer_force"


def _times_power(attacking_move, factor):
    attacking_move = attacking_move.copy()
    attacking_move[constants.BASE_POWER] *= factor
    return attacking_move


def _transistor(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Transistor: Electric moves are 1.3 times as strong (the engine has its Gen 8 value)."""
    if attacking_move[constants.TYPE] == "electric":
        attacking_move = _times_power(attacking_move, 1.3)
    return attacking_move


def _reckless(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Reckless: moves that hurt their own user, by recoil or by crashing, are
    1.2 times as strong."""
    if constants.RECOIL in attacking_move or constants.CRASH in attacking_move:
        attacking_move = _times_power(attacking_move, 1.2)
    return attacking_move


def _technician(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Technician: moves of up to 60 power are 1.5 times as strong. It looks at one hit,
    where the engine has put the hits of some moves together by now."""
    power = attacking_move[constants.BASE_POWER]
    if attacking_move.get("multihit"):
        known = all_move_json.get(attacking_move[constants.ID], attacking_move)
        power = min(power, known[constants.BASE_POWER])
    return _times_power(attacking_move, 1.5) if power <= 60 else attacking_move


def _solar_power(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Solar Power: half as much Special Attack again in the sun, so no physical move."""
    if (
        weather in (constants.SUN, constants.DESOLATE_LAND)
        and attacking_move[constants.CATEGORY] == constants.SPECIAL
    ):
        attacking_move = _times_power(attacking_move, 1.5)
    return attacking_move


def _marks_sheer_force(original):
    def sheerforce(attacking_move, *battle):
        changed = original(attacking_move, *battle)
        if changed is attacking_move:
            return changed
        return {**changed, _SHEER_FORCE: True}

    return sheerforce


def _spares_sheer_force(original):
    """A Life Orb costs nothing for a move that Sheer Force made stronger."""

    def lifeorb(attacking_move, attacking_pokemon, defending_pokemon):
        powered = original(attacking_move, attacking_pokemon, defending_pokemon)
        if powered is attacking_move or not attacking_move.get(_SHEER_FORCE):
            return powered
        kept = {
            key: attacking_move.get(key)
            for key in (constants.HEAL, constants.HEAL_TARGET)
        }
        return {**powered, **kept}

    return lifeorb


def _shell_armor(attacking_move, attacking_pokemon, defending_pokemon):
    """Shell Armor, Battle Armor: no critical hits, and so none that are certain."""
    if attacking_move[constants.ID] in _ALWAYS_CRITICAL:
        attacking_move = _times_power(attacking_move, 1 / 1.5)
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


def _crash_when_stopped(original):
    """Supercell Slam: its user also crashes into a Ground type.

    The engine ends an Electric move against one before the step that has users crash.
    """

    def get_instructions_from_statuses_that_freeze_the_state(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        stopped = instruction.frozen
        outcomes = original(
            mutator, attacker, defender, move, opponent_move, instruction
        )
        crash = move.get(constants.CRASH)
        if crash and instruction.frozen and not stopped:
            mutator.apply(instruction.instructions)
            user = instruction_generator.get_side_from_state(
                mutator.state, attacker
            ).active
            lost = min(user.hp, int(user.maxhp * crash[0] / crash[1]))
            mutator.reverse(instruction.instructions)
            instruction.add_instruction((constants.MUTATOR_DAMAGE, attacker, lost))
        return outcomes

    return get_instructions_from_statuses_that_freeze_the_state


def _grass_pelt(original):
    """Grass Pelt: half as much Defense again in Grassy Terrain."""

    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        if (
            defender.ability != GRASS_PELT
            or not isinstance(move, dict)
            or (conditions or {}).get(constants.TERRAIN) != constants.GRASSY_TERRAIN
            or effective_ability(defender, attacker, move_user=attacker) != GRASS_PELT
        ):
            return original(attacker, defender, move, conditions, calc_type)
        # The formula has ``_HITS_DEFENSE`` divide by Special Defense: see there.
        stat = "special_defense" if move[constants.ID] in _HITS_DEFENSE else "defense"
        with shown_as(defender, **{stat: getattr(defender, stat) * 1.5}):
            return original(attacker, defender, move, conditions, calc_type)

    return calculate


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
        transistor=_transistor,
        reckless=_reckless,
        technician=_technician,
        solarpower=_solar_power,
    )
    modify_attack_against.ability_lookup.update(
        dryskin=_dry_skin, shellarmor=_shell_armor, battlearmor=_shell_armor
    )
    layer_lookup(
        modify_attack_being_used.ability_lookup,
        "sheerforce",
        "power.sheer_force",
        _marks_sheer_force,
    )
    layer(items_used, "lifeorb", "power.sheer_force", _spares_sheer_force)
    modify_move.move_lookup.update(dict.fromkeys(_HITS_DEFENSE, _hits_defense))
    for ability in ("furcoat", "marvelscale"):
        layer_lookup(
            modify_attack_against.ability_lookup, ability, "power.defense", _by_defense
        )
    layer_lookup(items_against.item_lookup, "assaultvest", "power.defense", _by_defense)
    layer_damage("power", _damage)
    layer_damage("power.grass_pelt", _grass_pelt)
    # The engine's move data leaves out that its user crashes when it fails.
    all_move_json["supercellslam"][constants.CRASH] = [1, 2]
    layer(
        instruction_generator,
        "get_instructions_from_statuses_that_freeze_the_state",
        "power.crash",
        _crash_when_stopped,
    )
