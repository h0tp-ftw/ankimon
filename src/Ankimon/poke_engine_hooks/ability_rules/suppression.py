"""Which abilities, held items and weather the battle engine may act on.

Three effects switch other effects off, and the pinned engine checks each in
some places and not in others:

* Neutralizing Gas switches off every other ability on the field, unless its
  holder wears an Ability Shield. Mold Breaker, Turboblaze and Teravolt switch
  off the defender's ability while their move is used.
* Klutz switches off its holder's held item.
* Air Lock and Cloud Nine switch off the weather's effects. The weather stays
  set and returns when the holder leaves.

Each has one predicate here. Ability checks in the hooks call them directly, and
``show_engine`` writes the results onto the Pokémon objects for the duration of
one engine call, so the engine's own inline ``pokemon.ability == ...`` checks
agree with them.
"""

from contextlib import ExitStack, contextmanager, nullcontext

from ...poke_engine import constants, find_state_instructions
from ...poke_engine import instruction_generator
from .layering import layer, layer_damage

NEUTRALIZING_GAS = "neutralizinggas"
ABILITY_SHIELD = "abilityshield"
_KLUTZ = "klutz"
_WEATHERLESS = frozenset({"airlock", "cloudnine"})
_NO_ABILITY = (None, "", "none")
# Which abilities Mold Breaker and friends can ignore stays the engine's own
# list (BYPASSABLE_ABILITIES), which test_cell_battery_item_effect pins for Klutz.
# Sturdy is on it, but the engine's damage path reads it without that check and
# probe_smart_ohko_scoring pins that a mold breaker still leaves a full-HP holder
# on 1 HP. Its immunity to OHKO moves is bypassed in moves.py.
_MOLD_BREAKER_EXEMPT = frozenset({"sturdy"})
# Volatile statuses that exist only to carry an ability's effect.
_CARRIED_VOLATILES = {
    "flashfire": ("flashfire",),
    "protosynthesis": ("protosynthesis",),
    "quarkdrive": ("quarkdrive",),
}


def switched_off(pokemon, foe, *, move_user=None, survives=()):
    """Whether the engine must act as if ``pokemon`` had no ability.

    Neutralizing Gas anywhere on the field switches it off, unless the holder
    wears an Ability Shield. And while ``move_user`` resolves a move aimed at
    ``pokemon``, its Mold Breaker, Turboblaze or Teravolt switches off an
    ability the engine lists as one it can ignore, except those named in
    ``survives``.
    """
    ability = getattr(pokemon, "ability", None)
    if ability in _NO_ABILITY:
        return True
    if ability == NEUTRALIZING_GAS or pokemon.item == ABILITY_SHIELD:
        return False
    for battler in (pokemon, foe):
        if battler is not None and battler.hp > 0 and battler.ability == NEUTRALIZING_GAS:
            return True
    return (
        move_user is not None
        and move_user is not pokemon
        and not switched_off(move_user, pokemon)
        and move_user.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
        and ability in constants.BYPASSABLE_ABILITIES
        and ability not in survives
    )


def effective_ability(pokemon, foe, *, move_user=None):
    """``pokemon``'s ability as the engine may act on it, or None when it is off.

    ``foe`` is the other active Pokémon. ``move_user`` is the Pokémon whose move
    is being resolved, when one is: its Mold Breaker, Turboblaze or Teravolt then
    also switches off the ability of the Pokémon it is aimed at.
    """
    if switched_off(pokemon, foe, move_user=move_user, survives=_MOLD_BREAKER_EXEMPT):
        return None
    return pokemon.ability


def effective_item(pokemon, foe):
    """The held item the engine may act on: None for a Klutz holder whose ability works."""
    if pokemon.item and effective_ability(pokemon, foe) == _KLUTZ:
        return None
    return pokemon.item


def effective_weather(first, second, weather):
    """The weather the engine may act on: None while Air Lock or Cloud Nine is out."""
    for pokemon, foe in ((first, second), (second, first)):
        if pokemon is None or pokemon.hp <= 0:
            continue
        if effective_ability(pokemon, foe) in _WEATHERLESS:
            return None
    return weather


#: The engine's MOVE_TARGET_OPPONENT leaves out moves that may hit any other
#: Pokémon (Dark Pulse, Gust), which in a single battle is the holder.
_ANY_OTHER = "any"


def aims_at_holder(move):
    """Whether an opponent's ``move`` targets the Pokémon facing it.

    Field-wide moves (the weather moves) and a side's own moves do not.
    """
    target = move.get(constants.TARGET)
    if target in constants.MOVE_TARGET_SELF:
        return False
    return target in constants.MOVE_TARGET_OPPONENT or target == _ANY_OTHER


@contextmanager
def shown_as(obj, **changes):
    """Write ``changes`` onto ``obj`` until the block ends, then put the old values back."""
    previous = {name: getattr(obj, name) for name in changes}
    for name, value in changes.items():
        setattr(obj, name, value)
    try:
        yield
    finally:
        for name, value in previous.items():
            setattr(obj, name, value)


@contextmanager
def without_volatiles(pokemon, names):
    """Hide volatile statuses ``names`` from the engine until the block ends.

    In place, so a list the engine is editing meanwhile stays the same list.
    Only for statuses the engine does not remove during the block.
    """
    hidden = pokemon.volatile_status.intersection(names)
    if not hidden:
        yield
        return
    pokemon.volatile_status.difference_update(hidden)
    try:
        yield
    finally:
        pokemon.volatile_status.update(hidden)


@contextmanager
def show_engine(attacker, defender, *, attacking=True, items=False):
    """Show the engine both battlers' switched-off traits as absent for one call.

    ``attacking``: ``attacker`` is using a move against ``defender``, so Mold
    Breaker and friends switch off ``defender``'s ability too. ``items``: also
    switch off a Klutz holder's item. Pass it only where nothing reads whether an
    item is held at all, as Knock Off, Trick, Poltergeist and Acrobatics do.
    """
    with ExitStack() as stack:
        for pokemon, foe, user in (
            (attacker, defender, None),
            (defender, attacker, attacker if attacking else None),
        ):
            if pokemon is None:
                continue
            ability = effective_ability(pokemon, foe, move_user=user)
            if ability == NEUTRALIZING_GAS and foe is not None and foe.item == ABILITY_SHIELD:
                # The engine's own dispatchers skip a battler's ability whenever the
                # other side has the gas, and know nothing of the shield.
                ability = None
            changes = {} if ability == pokemon.ability else {"ability": ability}
            if items and effective_item(pokemon, foe) != pokemon.item:
                changes["item"] = None
            if changes:
                stack.enter_context(shown_as(pokemon, **changes))
            if ability is None and pokemon.ability in _CARRIED_VOLATILES:
                stack.enter_context(
                    without_volatiles(pokemon, _CARRIED_VOLATILES[pokemon.ability])
                )
        yield


def weatherless(state):
    """Show an engine reader that only looks at ``state`` the weather it may act on."""
    seen = effective_weather(state.user.active, state.opponent.active, state.weather)
    return shown_as(state, weather=seen) if seen != state.weather else nullcontext()


def _actives(state, attacker, defender):
    sides = instruction_generator.get_side_from_state
    return sides(state, attacker).active, sides(state, defender).active


def _action(original):
    def resolve(
        mutator, attacking_move, defending_move, attacker, defender, first_move, instructions
    ):
        if constants.SWITCH_STRING in attacking_move:
            return original(
                mutator,
                attacking_move,
                defending_move,
                attacker,
                defender,
                first_move,
                instructions,
            )
        # An earlier hit this turn decides who is still conscious to suppress others.
        mutator.apply(instructions.instructions)
        try:
            pair = _actives(mutator.state, attacker, defender)
        finally:
            mutator.reverse(instructions.instructions)
        with show_engine(*pair):
            return original(
                mutator,
                attacking_move,
                defending_move,
                attacker,
                defender,
                first_move,
                instructions,
            )

    return resolve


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
        weather = effective_weather(attacking_pokemon, defending_pokemon, weather)
        with show_engine(attacking_pokemon, defending_pokemon):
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


def _damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        weather = (conditions or {}).get(constants.WEATHER)
        seen = effective_weather(attacker, defender, weather)
        if seen != weather:
            conditions = {**(conditions or {}), constants.WEATHER: seen}
        with show_engine(attacker, defender, items=True):
            return original(attacker, defender, move, conditions, calc_type)

    return calculate


def _by_side(state, side):
    """``side``'s active Pokémon and the one facing it."""
    if side is state.user:
        return state.user.active, state.opponent.active
    return state.opponent.active, state.user.active


def _speed(original):
    def get_effective_speed(state, side):
        pokemon, foe = _by_side(state, side)
        with weatherless(state), show_engine(pokemon, foe, attacking=False, items=True):
            return original(state, side)

    return get_effective_speed


def _turn_order(original):
    # get_effective_priority only receives the side, so this is the seam that sees both battlers.
    def user_moves_first(state, user_move, opponent_move):
        with show_engine(state.user.active, state.opponent.active, attacking=False):
            return original(state, user_move, opponent_move)

    return user_moves_first


def _switch_in(original):
    def ability_on_switch_in(
        ability_name, state, attacking_side, attacking_pokemon, defending_side, defending_pokemon
    ):
        with show_engine(attacking_pokemon, defending_pokemon, attacking=False):
            return original(
                ability_name,
                state,
                attacking_side,
                attacking_pokemon,
                defending_side,
                defending_pokemon,
            )

    return ability_on_switch_in


def _status(original):
    def immune_to_status(state, defending_pkmn, attacking_pkmn, status):
        with weatherless(state), show_engine(attacking_pkmn, defending_pkmn):
            return original(state, defending_pkmn, attacking_pkmn, status)

    return immune_to_status


def install():
    """Show the engine switched-off traits wherever it resolves an action, move or input."""
    layer(find_state_instructions, "get_state_instructions_from_move", "view.action", _action)
    layer(find_state_instructions, "update_attacking_move", "view.move", _move)
    layer_damage("view.damage", _damage)
    layer(find_state_instructions, "get_effective_speed", "view.speed", _speed)
    layer(find_state_instructions, "user_moves_first", "view.turn_order", _turn_order)
    layer(instruction_generator, "ability_on_switch_in", "view.switch_in", _switch_in)
    layer(instruction_generator, "immune_to_status", "view.status", _status)
