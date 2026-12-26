"""Abilities that make moves hit more often, or miss.

Victory Star helps its holder's own moves. Sand Veil and Snow Cloak hide the holder in
their weather, Tangled Feet while it is confused, and Wonder Skin from status moves.
Keen Eye, Illuminate and Mind's Eye look past how evasive the target has become.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from .layering import layer
from .suppression import aims_at_holder, effective_ability, effective_weather

SEES_CLEARLY = frozenset({"illuminate", "keeneye", "mindseye"})
_HIDDEN_BY = {
    "sandveil": frozenset({constants.SAND}),
    "snowcloak": frozenset(constants.HAIL_OR_SNOW),
}


def _adjusted(accuracy, move, attacker, defender, weather):
    if effective_ability(attacker, defender) == "victorystar":
        accuracy *= 1.1
    if not aims_at_holder(move):
        return accuracy
    ability = effective_ability(defender, attacker, move_user=attacker)
    if ability == "wonderskin" and move[constants.CATEGORY] == constants.STATUS:
        accuracy = min(accuracy, 50)
    elif ability == "tangledfeet" and "confusion" in defender.volatile_status:
        accuracy *= 0.5
    elif weather in _HIDDEN_BY.get(ability, ()):
        accuracy *= 0.8
    return accuracy


def _move(original):
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        resolved = original(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        accuracy = resolved[constants.ACCURACY]
        # True always hits and False never does.
        if isinstance(accuracy, bool) or resolved.get("ohko"):
            return resolved
        seen = effective_weather(attacker, defender, weather)
        # The engine takes a stat change's chance from here without a limit, so
        # Compound Eyes would give it more than one.
        adjusted = min(100, _adjusted(accuracy, resolved, attacker, defender, seen))
        if adjusted == accuracy:
            return resolved
        return {**resolved, constants.ACCURACY: adjusted}

    return update_attacking_move


def _strike(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        attacker = instruction_generator.opposite_side[defender]
        user = instruction_generator.get_side_from_state(mutator.state, attacker).active
        if user.ability in SEES_CLEARLY and not isinstance(accuracy, bool):
            mutator.apply(instruction.instructions)
            target = instruction_generator.get_side_from_state(mutator.state, defender).active
            evasion = target.evasion_boost
            sees = effective_ability(user, target) in SEES_CLEARLY
            mutator.reverse(instruction.instructions)
            if evasion > 0 and sees:
                # The engine divides by it again.
                accuracy *= instruction_generator.accuracy_multiplier_lookup[evasion]
        return original(mutator, defender, damage, accuracy, attacking_move, instruction)

    return get_instructions_from_damage


def install():
    layer(find_state_instructions, "update_attacking_move", "accuracy", _move)
    layer(instruction_generator, "get_instructions_from_damage", "accuracy", _strike)
