"""
Patch weather and status behavior in the battle engine.
This module keeps field conditions (weather) and condition-based abilities working for Ankimon.
"""

from ...poke_engine import constants, instruction_generator


def _leaf_guard_protects(weather, holder, opponent, *, opposing_move=False):
    if holder.ability != "leafguard" or holder.item == "utilityumbrella":
        return False
    if opponent.hp > 0 and opponent.ability in (
        "airlock",
        "cloudnine",
        "neutralizinggas",
    ):
        return False
    if (
        opposing_move
        and opponent.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
    ):
        return False
    return weather in (constants.SUN, constants.DESOLATE_LAND)


def _track_paradox_field_changes(mutator):
    """Keep Paradox ability boosts synchronized with reversible field changes."""
    state = mutator.state
    from .abilities import _PARADOX_ABILITIES, _refresh_booster_energy

    abilities = _PARADOX_ABILITIES
    if (
        state.user.active.ability not in abilities
        and state.opponent.active.ability not in abilities
    ):
        return
    from functools import partial

    holders = [
        pokemon
        for pokemon in (state.user.active, state.opponent.active)
        if pokemon.ability in abilities
    ]
    snapshots = []

    def apply_field(apply, *args):
        snapshots.append(
            (
                state._ankimon_booster_sides.copy(),
                [(holder.item, holder.volatile_status.copy()) for holder in holders],
            )
        )
        apply(*args)
        _refresh_booster_energy(mutator)

    def reverse_field(reverse, *args):
        reverse(*args)
        sources, previous = snapshots.pop()
        state._ankimon_booster_sides = sources
        for holder, (item, volatiles) in zip(holders, previous):
            holder.item = item
            holder.volatile_status = volatiles

    for opcode in (
        constants.MUTATOR_WEATHER_START,
        constants.MUTATOR_FIELD_START,
        constants.MUTATOR_FIELD_END,
    ):
        mutator.apply_instructions[opcode] = partial(
            apply_field, mutator.apply_instructions[opcode]
        )
        mutator.reverse_instructions[opcode] = partial(
            reverse_field, mutator.reverse_instructions[opcode]
        )


def _install_leaf_guard_compat():
    """Add sunlight status immunity and cover the engine effects that bypass it."""
    from functools import partial

    from ...poke_engine import find_state_instructions
    from ...poke_engine.special_effects.items import end_of_turn

    original_immunity = instruction_generator.immune_to_status
    if getattr(original_immunity, "_ankimon_leaf_guard", False):
        return
    original_move = find_state_instructions.update_attacking_move


    def immune_to_status(state, defending_pkmn, attacking_pkmn, status):
        if defending_pkmn.ability == "leafguard":
            opponent = state.opponent.active
            if defending_pkmn is opponent:
                opponent = state.user.active
            # Toxic Spikes passes the holder as both arguments.
            if _leaf_guard_protects(
                state.weather,
                defending_pkmn,
                opponent,
                opposing_move=attacking_pkmn is not defending_pkmn,
            ):
                return True
        return original_immunity(state, defending_pkmn, attacking_pkmn, status)


    def status_orb(original, state, side, holder, other_side, opponent):
        if _leaf_guard_protects(state.weather, holder, opponent):
            return None
        return original(state, side, holder, other_side, opponent)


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
        move = original_move(
            attacking_side,
            attacking_pokemon,
            defending_pokemon,
            attacking_move,
            defending_move,
            first_move,
            weather,
            terrain,
        )
        # Rest has a separate healing effect and Yawn sets a volatile status.
        # Read the resolved target so Magic Bounce can reflect Yawn.
        if move[constants.ID] in ("rest", "yawn"):
            if move[constants.TARGET] == constants.SELF:
                protected = _leaf_guard_protects(
                    weather, attacking_pokemon, defending_pokemon
                )
            else:
                protected = _leaf_guard_protects(
                    weather, defending_pokemon, attacking_pokemon, opposing_move=True
                )
            if protected:
                return find_state_instructions.lookup_move(constants.DO_NOTHING_MOVE)
        return move

    immune_to_status._ankimon_leaf_guard = True
    instruction_generator.immune_to_status = immune_to_status
    end_of_turn.flameorb = partial(status_orb, end_of_turn.flameorb)
    end_of_turn.toxicorb = partial(status_orb, end_of_turn.toxicorb)
    find_state_instructions.update_attacking_move = update_attacking_move
