"""
Patch weather and status behavior in the battle engine.
This module keeps field conditions (weather) and condition-based abilities working for Ankimon.
"""

from ...poke_engine import constants, instruction_generator
from ..ankimon_mechanics import _review_damage_fallback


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


def _ability_after_gas(active, foe):
    if (
        foe.hp > 0
        and foe.ability == "neutralizinggas"
        and active.item != "abilityshield"
    ):
        return None
    return active.ability


def _curse_damage(mon, side, divisor):
    return (constants.MUTATOR_DAMAGE, side, min(mon.hp, max(1, mon.maxhp // divisor)))


def _curse_effects(mutator, attacker, defender, move):
    user = mutator.get_side(attacker).active
    target = mutator.get_side(defender).active
    if move[constants.TARGET] == constants.SELF:
        # The engine blocks *all* negative stages on these holders. Add back
        # only Curse's self-drops left by Contrary and White Herb.
        if (
            user.ability in constants.IMMUNE_TO_STAT_LOWERING_ABILITIES
            or user.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
        ):
            for stat, delta in move[constants.BOOSTS].items():
                if delta < 0:
                    current = user.get_boost_from_boost_string(stat)
                    drop = max(delta, -constants.MAX_BOOSTS - current)
                    if drop:
                        yield (constants.MUTATOR_BOOST, attacker, stat, drop)
        return

    if (
        not move[constants.ACCURACY]
        or target.hp <= 0
        or "curse" in target.volatile_status
    ):
        return
    if target.volatile_status.intersection(
        ("fly", "bounce", "dig", "dive", "phantomforce", "shadowforce", "skydrop")
    ) and "noguard" not in (
        _ability_after_gas(user, target),
        _ability_after_gas(target, user),
    ):
        return
    # Curse bypasses Substitute. Apply the status and pay only on success,
    # even when paying the cost makes the user faint.
    yield (constants.MUTATOR_APPLY_VOLATILE_STATUS, defender, "curse")
    cost = _curse_damage(user, attacker, 2)
    if attacker == constants.OPPONENT and hasattr(
        mutator, "review_based_damage_multiplier"
    ):
        # Exempt the exact cost, not another hit of the same size.
        if not hasattr(mutator, "curse_costs"):
            mutator.curse_costs = []
        mutator.curse_costs.append(cost)
    yield cost


def _install_curse_compat():
    """Resolve both forms of Curse on the current turn's engine state."""
    from functools import wraps

    from ...poke_engine import find_state_instructions

    update = find_state_instructions.update_attacking_move
    if getattr(update, "_ankimon_curse_compat", False):
        return

    @wraps(update)
    def patched_update_attacking_move(
        attacking_side,
        attacking_pokemon,
        defending_pokemon,
        attacking_move,
        defending_move,
        first_move,
        weather,
        terrain,
    ):
        # Rewrite Curse BEFORE calling the engine's update_attacking_move so
        # ability/item hooks (Contrary, White Herb, Defiant, Competitive) see
        # the real target and boosts rather than the raw moves.json entry.
        is_curse = attacking_move and attacking_move.get(constants.ID) == "curse"
        if is_curse:
            attacking_move = dict(attacking_move)
            attacking_move.pop(constants.VOLATILE_STATUS, None)
            attacker_types = {
                str(t).lower()
                for t in (getattr(attacking_pokemon, "types", None) or ())
            }
            if "ghost" not in attacker_types:
                attacking_move[constants.TARGET] = constants.SELF
                attacking_move[constants.BOOSTS] = dict(
                    attacking_move.get(constants.BOOSTS)
                    or {constants.ATTACK: 1, constants.DEFENSE: 1, constants.SPEED: -1}
                )
            else:
                attacking_move.pop(constants.BOOSTS, None)
        move = update(
            attacking_side,
            attacking_pokemon,
            defending_pokemon,
            attacking_move,
            defending_move,
            first_move,
            weather,
            terrain,
        )
        if is_curse and move[constants.TARGET] == constants.SELF:
            # Good as Gold and Prankster's Dark immunity only block opposing moves.
            move[constants.ACCURACY] = True
        return move

    freeze = instruction_generator.get_instructions_from_statuses_that_freeze_the_state
    end_turn = instruction_generator.get_end_of_turn_instructions

    @wraps(freeze)
    def resolve_curse(mutator, attacker, defender, move, opponent_move, instruction):
        outcomes = freeze(mutator, attacker, defender, move, opponent_move, instruction)
        if move.get(constants.ID) == "curse":
            for outcome in outcomes:
                if outcome.frozen:
                    continue
                mutator.apply(outcome.instructions)
                try:
                    effects = list(_curse_effects(mutator, attacker, defender, move))
                finally:
                    mutator.reverse(outcome.instructions)
                outcome.instructions.extend(effects)
        return outcomes

    @wraps(end_turn)
    def curse_end_turn(mutator, instruction, bot_move, opponent_move, bot_moves_first):
        outcomes = end_turn(
            mutator, instruction, bot_move, opponent_move, bot_moves_first
        )
        if (
            bot_move.get(constants.ID) != "curse"
            and opponent_move.get(constants.ID) != "curse"
            and "curse" not in mutator.state.user.active.volatile_status
            and "curse" not in mutator.state.opponent.active.volatile_status
        ):
            return outcomes
        # Finalize the fallback in every branch before capping Curse against
        # the HP left by poison, weather, etc. A scaled hit can change a KO.
        for outcome in outcomes:
            outcome.instructions = _review_damage_fallback(
                mutator, outcome.instructions
            )
            damage = []
            mutator.apply(outcome.instructions)
            try:
                user = mutator.state.user.active
                foe = mutator.state.opponent.active
                for side, mon, other in (
                    (constants.USER, user, foe),
                    (constants.OPPONENT, foe, user),
                ):
                    if (
                        mon.hp > 0
                        and "curse" in mon.volatile_status
                        and _ability_after_gas(mon, other) != "magicguard"
                    ):
                        damage.append(_curse_damage(mon, side, 4))
            finally:
                mutator.reverse(outcome.instructions)
            outcome.instructions.extend(damage)
        mutator.curse_turn_resolved = True
        return outcomes

    patched_update_attacking_move._ankimon_curse_compat = True
    find_state_instructions.update_attacking_move = patched_update_attacking_move
    instruction_generator.get_instructions_from_statuses_that_freeze_the_state = (
        resolve_curse
    )
    instruction_generator.get_end_of_turn_instructions = curse_end_turn
