"""Sturdy: a Pokémon at full HP keeps 1 HP through any one hit.

The engine takes 1 HP off every hit that lands on a full-HP holder instead, so
a weak hit dealt one less than it should. Here the strike gets the cap a
voluntary Endure already gets (``patches.moves``): its damage is cut to one
below the holder's HP, which only matters when it would have knocked the holder
out. The engine's own subtraction is hidden for that strike.

The engine folds the hits of a multi-hit move into one strike. Sturdy keeps its
holder up through the first of them only: the next one meets a holder that is no
longer at full HP. So such a strike gets no cap.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from .layering import layer
from .suppression import effective_ability, shown_as

STURDY = "sturdy"
#: Set on a move that meets a working Sturdy; read by the strike wrapper below.
_SETTLED = "_ankimon_sturdy"
_ENDURE_CAP = "_ankimon_endure_damage"


def holds_at_full_hp(attacker, defender):
    """Whether ``defender``'s Sturdy is in force against a move ``attacker`` uses."""
    return (
        defender.ability == STURDY
        and defender.hp == defender.maxhp
        and effective_ability(defender, attacker, move_user=attacker) == STURDY
    )


def _caps(original):
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        resolved = original(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        # An OHKO move has already failed against it (patches.moves).
        if resolved.get(
            constants.CATEGORY
        ) in constants.DAMAGING_CATEGORIES and holds_at_full_hp(attacker, defender):
            resolved = {**resolved, _SETTLED: True}
            if not resolved.get("multihit"):
                resolved[_ENDURE_CAP] = max(0, defender.hp - 1)
        return resolved

    return update_attacking_move


def _strike(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        if attacking_move.get(_SETTLED):
            holder = instruction_generator.get_side_from_state(mutator.state, defender).active
            with shown_as(holder, ability=None):
                return original(mutator, defender, damage, accuracy, attacking_move, instruction)
        return original(mutator, defender, damage, accuracy, attacking_move, instruction)

    return get_instructions_from_damage


def install():
    layer(find_state_instructions, "update_attacking_move", "sturdy", _caps)
    layer(instruction_generator, "get_instructions_from_damage", "sturdy", _strike)
