"""Damage that no attack deals, what a move costs its user, and the abilities that
keep the damage out.

Magic Guard leaves its holder to be hurt by attacks only. The engine knows that
for weather, poison, burn and Leech Seed, and not for recoil, Life Orb, binding
moves, Salt Cure, Liquid Ooze, Black Sludge, or what Rough Skin, Rocky Helmet,
Spiky Shield and moves like Steel Beam do to the attacker. What a move costs its
user on purpose, as Belly Drum does, is not damage. Overcoat keeps out weather
damage only.

A move has room for one loss of its user's HP, so a Life Orb's tenth took the place
of what Explosion, Mind Blown or Steel Beam cost. And the engine charges only for a
move that did something, while these cost their user whether or not they do.

``guards_indirect`` is the one Magic Guard check. The engine's own checks read
the ability straight off the Pokémon, so they are shown a switched-off ability
as absent.
"""

from contextvars import ContextVar

from ...poke_engine import (
    constants,
    damage_calculator,
    find_state_instructions,
    instruction_generator,
)
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.items import end_of_turn
from ...poke_engine.special_effects.items import modify_attack_being_used as items_being_used
from .layering import layer, strike_start
from .suppression import (
    NEUTRALIZING_GAS,
    EngineView,
    SteppedMutator,
    effective_ability,
    effective_weather,
    masks,
    shown_as,
)

MAGIC_GUARD = "magicguard"
OVERCOAT = "overcoat"
LIFE_ORB = "lifeorb"
#: Volatile statuses whose end-of-turn damage the engine adds without a check.
_UNCHECKED_VOLATILES = frozenset({"partiallytrapped", "saltcure"})
#: The types the engine's weather damage passes over: Ice in hail, Rock in sand.
_WEATHER_PROOF_TYPES = ("ice", "rock")

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state

#: Abilities that make the end of a turn different from what the engine reads.
_AT_END_OF_TURN = frozenset(
    {MAGIC_GUARD, OVERCOAT, NEUTRALIZING_GAS, "klutz", "airlock", "cloudnine"}
)
#: How a move that makes its user faint, such as Explosion, says so.
_FAINTS = [-1, 1]
#: What part of its HP a move costs its user even if it fails.
_PAID_ANYWAY = {
    "explosion": 1,
    "mindblown": 1 / 2,
    "mistyexplosion": 1,
    "selfdestruct": 1,
    "steelbeam": 1 / 2,
}

#: What the engine is shown of the end of the turn being resolved.
_view = ContextVar("ankimon_end_of_turn_view", default=None)


def guards_indirect(pokemon, foe):
    """Whether ``pokemon``'s working ability keeps out damage that no attack dealt."""
    return pokemon.ability == MAGIC_GUARD and effective_ability(pokemon, foe) == MAGIC_GUARD


def _seen_at_end_of_turn(state):
    """What the engine is shown of ``state``: ``suppression``'s view, extended by
    this module's rules.

    The engine has no check for a binding move or Salt Cure: it reads the
    volatile status. And it decides weather damage by type.
    """
    first, second = state.user.active, state.opponent.active
    weather = effective_weather(first, second, state.weather)
    if weather != state.weather:
        yield state, {"weather": weather}, ()
    yield from masks(first, second, attacking=False, items=True)
    for pokemon, foe in ((first, second), (second, first)):
        if pokemon.hp <= 0:
            continue
        ability = effective_ability(pokemon, foe)
        if ability == MAGIC_GUARD:
            yield pokemon, {}, _UNCHECKED_VOLATILES
        elif ability == OVERCOAT:
            yield pokemon, {"types": [*pokemon.types, *_WEATHER_PROOF_TYPES]}, ()


def _end_of_turn(original):
    def get_end_of_turn_instructions(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        state = mutator.state
        if not _AT_END_OF_TURN.intersection(
            (state.user.active.ability, state.opponent.active.ability)
        ):
            return original(mutator, instruction, bot_move, opponent_move, bot_moves_first)
        with EngineView(lambda: _seen_at_end_of_turn(state)) as view:
            token = _view.set(view)
            try:
                return original(
                    SteppedMutator(mutator, view),
                    instruction,
                    bot_move,
                    opponent_move,
                    bot_moves_first,
                )
            finally:
                _view.reset(token)

    return get_end_of_turn_instructions


def _delayed(original):
    """Future Sight, the one hit the end of a turn calculates, against real types.

    A Rock type added during a sandstorm would earn the damage formula's Special
    Defence bonus.
    """

    def calculate_futuresight_damage(state, *args):
        view = _view.get()
        if view is None:
            return original(state, *args)
        first, second = state.user.active, state.opponent.active
        with shown_as(first, types=view.real(first, "types")):
            with shown_as(second, types=view.real(second, "types")):
                return original(state, *args)

    return calculate_futuresight_damage


def _no_recoil(
    attacking_move, defending_move, attacking_pokemon, defending_pokemon, first_move, weather
):
    """Magic Guard: the user takes no recoil or crash damage from its own move.

    The same place the engine's Rock Head handler removes it.
    """
    if constants.RECOIL in attacking_move or constants.CRASH in attacking_move:
        attacking_move = {
            key: value
            for key, value in attacking_move.items()
            if key not in (constants.RECOIL, constants.CRASH)
        }
    return attacking_move


def _life_orb(original):
    """The orb's cost comes on top of the move's own, and Magic Guard keeps it out."""

    def lifeorb(attacking_move, attacking_pokemon, defending_pokemon):
        if attacking_move[constants.ID] == "painsplit":
            # An attack only to the engine, which evens out the HP that way.
            return attacking_move
        powered = original(attacking_move, attacking_pokemon, defending_pokemon)
        if powered is attacking_move:
            return powered
        own = attacking_move.get(constants.HEAL)
        if guards_indirect(attacking_pokemon, defending_pokemon):
            cost = own
        elif own and attacking_move.get(constants.HEAL_TARGET) == constants.SELF:
            lost, of = own
            orb, tenth = powered[constants.HEAL]
            cost = [lost * tenth + orb * of, of * tenth]
            if cost[0] <= -cost[1]:
                cost = _FAINTS
        else:
            return powered
        return {
            **powered,
            constants.HEAL: cost,
            constants.HEAL_TARGET: attacking_move.get(constants.HEAL_TARGET),
        }

    return lifeorb


def _move(original):
    # Rough Skin, Rocky Helmet, Spiky Shield, Steel Beam: the engine writes each
    # as healing the attacker by less than nothing.
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        resolved = original(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        healing = resolved.get(constants.HEAL)
        if (
            healing
            and healing[0] < 0
            and list(healing) != _FAINTS
            and move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
            and resolved.get(constants.HEAL_TARGET) == constants.SELF
            and guards_indirect(attacker, defender)
        ):
            resolved = {**resolved, constants.HEAL: None}
        return resolved

    return update_attacking_move


def _black_sludge(original):
    def blacksludge(state, side, holder, other_side, opponent):
        step = original(state, side, holder, other_side, opponent)
        if (
            step is not None
            and step[0] == constants.MUTATOR_DAMAGE
            and guards_indirect(holder, opponent)
        ):
            return None
        return step

    return blacksludge


def _charge_anyway(mutator, defender, attacking_move, results):
    """Have the user pay on every outcome on which the move did nothing: a miss, a
    Protect or an immunity. The engine charges for the others itself."""
    part = _PAID_ANYWAY.get(attacking_move.get(constants.ID))
    # Damp stops the move, and says so by a cost of zero.
    if not part or (attacking_move.get(constants.HEAL) or [-1])[0] == 0:
        return
    user = _OPPOSITE[defender]
    for outcome in results:
        if not outcome.frozen:
            continue
        mutator.apply(outcome.instructions)
        try:
            striker = _ACTIVE(mutator.state, user).active
            target = _ACTIVE(mutator.state, defender).active
            lost = min(striker.hp, striker.maxhp * part)
            # Once the other Pokémon has fainted, the battle ends before the move.
            # Magic Guard keeps out a loss that is damage, but not fainting.
            due = target.hp > 0 and (part == 1 or not guards_indirect(striker, target))
        finally:
            mutator.reverse(outcome.instructions)
        if due and lost:
            outcome.add_instruction((constants.MUTATOR_HEAL, user, -lost))


def _running(original):
    # An Electric move ends here against a Ground type, and never gets to its damage.
    def get_instructions_from_statuses_that_freeze_the_state(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        stopped = instruction.frozen
        outcomes = original(mutator, attacker, defender, move, opponent_move, instruction)
        if instruction.frozen and not stopped:
            # The outcomes on which the user slept or was paralysed are copies.
            _charge_anyway(mutator, defender, move, [instruction])
        return outcomes

    return get_instructions_from_statuses_that_freeze_the_state


def _damage(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        start = strike_start(instruction)
        results = original(mutator, defender, damage, accuracy, attacking_move, instruction)
        if start is not None and damage is not None:
            _charge_anyway(mutator, defender, attacking_move, results)
        if start is not None and attacking_move.get(constants.DRAIN):
            attacker = _OPPOSITE[defender]
            striker = _ACTIVE(mutator.state, attacker).active
            holder = _ACTIVE(mutator.state, defender).active
            if guards_indirect(striker, holder):
                # Liquid Ooze turns the drain into a loss (``liquidooze`` flips its sign).
                for outcome in results:
                    outcome.instructions[start:] = [
                        step
                        for step in outcome.instructions[start:]
                        if not (
                            step[:2] == (constants.MUTATOR_HEAL, attacker)
                            and step[2] < 0
                        )
                    ]
        return results

    return get_instructions_from_damage


def install():
    modify_attack_being_used.ability_lookup[MAGIC_GUARD] = _no_recoil
    layer(items_being_used, LIFE_ORB, "residual.life_orb", _life_orb)
    layer(find_state_instructions, "update_attacking_move", "residual.self_damage", _move)
    layer(end_of_turn, "blacksludge", "residual.black_sludge", _black_sludge)
    layer(instruction_generator, "get_instructions_from_damage", "residual", _damage)
    layer(
        instruction_generator,
        "get_instructions_from_statuses_that_freeze_the_state",
        "residual.running",
        _running,
    )
    layer(instruction_generator, "get_end_of_turn_instructions", "residual", _end_of_turn)
    layer(
        damage_calculator,
        "calculate_futuresight_damage",
        "residual.futuresight",
        _delayed,
    )
