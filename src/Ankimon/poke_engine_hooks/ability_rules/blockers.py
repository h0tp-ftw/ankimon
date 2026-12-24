"""Abilities that stop an opposing move from reaching their holder.

Armor Tail and Queenly Majesty stop priority moves and Good as Gold stops status
moves. The engine's handlers stop more than the games do: they run for every
move the holder's opponent uses, so that opponent cannot even protect itself or
raise its own stats. And they read a move's own priority, which Prankster, Gale
Wings, Triage and Grassy Terrain raise only for the turn order. Oblivious
(Taunt, infatuation) and Own Tempo (confusion) have no handler at all.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.abilities import modify_attack_against
from .layering import do_nothing, layer
from .suppression import aims_at_holder, effective_ability, show_engine

GOOD_AS_GOLD = "goodasgold"
_PRIORITY_STOPPERS = frozenset({"armortail", "queenlymajesty"})

#: Volatile statuses each ability keeps off its holder.
_UNAFFECTED_BY = {
    "oblivious": frozenset({"taunt", "attract"}),
    "owntempo": frozenset({"confusion"}),
}


def _outranks(attacking_side, attacking_move, defending_pokemon, terrain):
    """Whether the move goes out with raised priority, as the turn order sees it."""
    if (
        constants.CHARGE in attacking_move[constants.FLAGS]
        and attacking_move[constants.ID] not in attacking_side.active.volatile_status
    ):
        # The turn a move charges on is not aimed at anyone yet.
        return False
    with show_engine(attacking_side.active, defending_pokemon):
        return (
            find_state_instructions.get_effective_priority(
                attacking_side, attacking_move, terrain
            )
            > 0
        )


def _stopped(attacking_side, attacking_pokemon, defending_pokemon, attacking_move, terrain):
    """Whether the holder's ability turns ``attacking_move`` into one that does nothing."""
    ability = defending_pokemon.ability
    if (
        (ability != GOOD_AS_GOLD and ability not in _PRIORITY_STOPPERS)
        or not aims_at_holder(attacking_move)
        or effective_ability(
            defending_pokemon, attacking_pokemon, move_user=attacking_pokemon
        )
        is None
    ):
        return False
    if ability in _PRIORITY_STOPPERS:
        return _outranks(attacking_side, attacking_move, defending_pokemon, terrain)
    if attacking_move.get(constants.CATEGORY) != constants.STATUS:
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
        # not: Trick, status moves that only apply a volatile status, and a
        # Blunder Policy, which is for a miss.
        if _stopped(
            attacking_side, attacking_pokemon, defending_pokemon, attacking_move, terrain
        ):
            attacking_move = do_nothing(attacking_move)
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
    # ``_move`` above stops the moves. The engine's own handlers would still
    # fail the opponent's self-targeting ones with an accuracy of False.
    modify_attack_against.ability_lookup.update(
        dict.fromkeys((GOOD_AS_GOLD, *_PRIORITY_STOPPERS), _unblocked)
    )
    layer(find_state_instructions, "update_attacking_move", "blockers.move", _move)
    layer(instruction_generator, "can_be_volatile_statused", "blockers.volatile", _volatile)
