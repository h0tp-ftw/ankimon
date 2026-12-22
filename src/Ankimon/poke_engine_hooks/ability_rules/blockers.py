"""Abilities that stop an opposing move from reaching their holder.

Armor Tail and Queenly Majesty stop priority moves and Good as Gold stops status
moves. The engine's handlers stop more than the games do: they run for every
move the holder's opponent uses, so that opponent cannot even protect itself or
raise its own stats. Oblivious (Taunt, infatuation) and Own Tempo (confusion)
have no handler at all.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.abilities import modify_attack_against
from .layering import layer
from .suppression import aims_at_holder, effective_ability

GOOD_AS_GOLD = "goodasgold"

#: Volatile statuses each ability keeps off its holder.
_UNAFFECTED_BY = {
    "oblivious": frozenset({"taunt", "attract"}),
    "owntempo": frozenset({"confusion"}),
}


def stops_priority(attacking_move, attacking_pokemon, defending_pokemon):
    """Armor Tail, Queenly Majesty: a priority move aimed at the holder fails."""
    if attacking_move[constants.PRIORITY] > 0 and aims_at_holder(attacking_move):
        attacking_move = attacking_move.copy()
        attacking_move[constants.ACCURACY] = False
    return attacking_move


def _stopped_by_good_as_gold(attacking_move, attacking_pokemon, defending_pokemon):
    """Whether Good as Gold turns ``attacking_move`` into a move that does nothing."""
    if (
        effective_ability(defending_pokemon, attacking_pokemon, move_user=attacking_pokemon)
        != GOOD_AS_GOLD
    ):
        return False
    category = attacking_move.get(constants.CATEGORY)
    if category != constants.STATUS or not aims_at_holder(attacking_move):
        return False
    # A non-Ghost user's Curse raises its own stats (see patches.conditions).
    return attacking_move.get(constants.ID) != "curse" or "ghost" in attacking_pokemon.types


def _move(original):
    def update_attacking_move(
        attacking_side,
        attacking_pokemon,
        defending_pokemon,
        attacking_move,
        defending_move,
        first_move,
        weather,
        terrain,
    ):
        # Stopping the move outright also covers what an accuracy of False does
        # not: Trick, and status moves that only apply a volatile status.
        if _stopped_by_good_as_gold(attacking_move, attacking_pokemon, defending_pokemon):
            attacking_move = find_state_instructions.lookup_move(constants.DO_NOTHING_MOVE)
        return original(
            attacking_side,
            attacking_pokemon,
            defending_pokemon,
            attacking_move,
            defending_move,
            first_move,
            weather,
            terrain,
        )

    return update_attacking_move


def _volatile(original):
    def can_be_volatile_statused(side, volatile_status, first_move):
        # Inside an action the engine already sees the holder's ability switched off if it is.
        if volatile_status in _UNAFFECTED_BY.get(side.active.ability, ()):
            return False
        return original(side, volatile_status, first_move)

    return can_be_volatile_statused


def _unblocked(attacking_move, attacking_pokemon, defending_pokemon):
    """A handler that changes nothing, for one the engine must no longer apply."""
    return attacking_move


def install():
    priority_stoppers = {"armortail": stops_priority, "queenlymajesty": stops_priority}
    # Good as Gold stops status moves in ``_move`` above, where a stopped move
    # becomes Splash. The engine's own handler would still fail the opponent's
    # self-targeting status moves with an accuracy of False.
    modify_attack_against.ability_lookup.update(priority_stoppers, goodasgold=_unblocked)
    layer(find_state_instructions, "update_attacking_move", "blockers.move", _move)
    layer(instruction_generator, "can_be_volatile_statused", "blockers.volatile", _volatile)
