"""Which abilities, held items and weather the battle engine may act on.

Three effects switch other effects off, and the pinned engine checks each in
some places and not in others:

* Neutralizing Gas switches off every other ability on the field, except the few
  nothing can suppress and those whose holder wears an Ability Shield. Mold
  Breaker, Turboblaze and Teravolt switch off the defender's ability while
  their move is used.
* Klutz switches off its holder's held item.
* Air Lock and Cloud Nine switch off the weather's effects. The weather stays
  set and returns when the holder leaves.

Each has one predicate here. Ability checks in the hooks call them directly, and
``show_engine`` writes the results onto the Pokémon objects for the duration of
one engine call, so the engine's own inline ``pokemon.ability == ...`` checks
agree with them.
"""

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar

from ...poke_engine import constants, find_state_instructions
from ...poke_engine import instruction_generator
from .layering import layer, layer_damage
from .traits import changes_ability

NEUTRALIZING_GAS = "neutralizinggas"
ABILITY_SHIELD = "abilityshield"
KLUTZ = "klutz"
_WEATHERLESS = frozenset({"airlock", "cloudnine"})
_NO_ABILITY = (None, "", "none")
#: Abilities Neutralizing Gas leaves alone: Showdown's ``cantsuppress`` flag.
_GAS_PROOF = frozenset(
    {
        "asoneglastrier",
        "asonespectrier",
        "battlebond",
        "comatose",
        "disguise",
        "gulpmissile",
        "iceface",
        "multitype",
        "powerconstruct",
        "rkssystem",
        "schooling",
        "shieldsdown",
        "stancechange",
        "terashift",
        "zenmode",
        "zerotohero",
    }
)
#: Abilities Showdown flags ``breakable`` that the engine's own list
#: (BYPASSABLE_ABILITIES), last updated for Gen 8, leaves out. ``install`` adds
#: them to it, for the engine's own checks as well.
_BREAKABLE_SINCE = frozenset(
    {
        "armortail",
        "aurabreak",
        "eartheater",
        "goodasgold",
        "grasspelt",
        "guarddog",
        "icescales",
        "illuminate",
        "mindseye",
        "mirrorarmor",
        "purifyingsalt",
        "terashell",
        "thermalexchange",
        "wellbakedbody",
        "windrider",
    }
)
#: What each ability cures its holder of at once (Showdown's ``onUpdate``). A mold
#: breaker's move can cause it, but the ability works again as soon as it is over.
_POISONS = frozenset({constants.POISON, constants.TOXIC})
_CURES = {
    "immunity": _POISONS,
    "insomnia": frozenset({constants.SLEEP}),
    "limber": frozenset({constants.PARALYZED}),
    "magmaarmor": frozenset({constants.FROZEN}),
    "oblivious": frozenset({"taunt", "attract"}),
    "owntempo": frozenset({"confusion"}),
    "pastelveil": _POISONS,
    "thermalexchange": frozenset({constants.BURN}),
    "vitalspirit": frozenset({constants.SLEEP}),
    "waterbubble": frozenset({constants.BURN}),
    "waterveil": frozenset({constants.BURN}),
}
#: The Pokémon the move being resolved is aimed at, and its ability once that is over.
_target = ContextVar("ankimon_move_target", default=(None, None))
#: The abilities both have while a move is resolved, whatever the engine is shown.
_held = ContextVar("ankimon_held_abilities", default={})
# Volatile statuses that exist only to carry an ability's effect. The engine
# names the Paradox ones after the stat they raise (items.on_switch_in).
_CARRIED_VOLATILES = {
    "flashfire": frozenset({"flashfire"}),
    "protosynthesis": frozenset(
        {f"protosynthesis{suffix}" for suffix in ("atk", "def", "spa", "spd", "spe")}
    ),
    "quarkdrive": frozenset(
        {f"quarkdrive{suffix}" for suffix in ("atk", "def", "spa", "spd", "spe")}
    ),
}


def switched_off(pokemon, foe, *, move_user=None):
    """Whether the engine must act as if ``pokemon`` had no ability.

    Neutralizing Gas anywhere on the field switches it off, unless it is one the
    gas cannot reach or the holder wears an Ability Shield. And while
    ``move_user`` resolves a move aimed at ``pokemon``, its Mold Breaker,
    Turboblaze or Teravolt switches off an ability the engine lists as one it
    can ignore.
    """
    ability = getattr(pokemon, "ability", None)
    if ability in _NO_ABILITY:
        return True
    if ability == NEUTRALIZING_GAS or pokemon.item == ABILITY_SHIELD:
        return False
    if (
        ability not in _GAS_PROOF
        and foe is not None
        and foe.hp > 0
        and foe.ability == NEUTRALIZING_GAS
    ):
        return True
    return (
        move_user is not None
        and move_user is not pokemon
        and not switched_off(move_user, pokemon)
        and move_user.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
        and ability in constants.BYPASSABLE_ABILITIES
    )


def effective_ability(pokemon, foe, *, move_user=None):
    """``pokemon``'s ability as the engine may act on it, or None when it is off.

    ``foe`` is the other active Pokémon. ``move_user`` is the Pokémon whose move
    is being resolved, when one is: its Mold Breaker, Turboblaze or Teravolt then
    also switches off the ability of the Pokémon it is aimed at.
    """
    if switched_off(pokemon, foe, move_user=move_user):
        return None
    return pokemon.ability


def effective_item(pokemon, foe):
    """The held item the engine may act on: None for a Klutz holder whose ability works."""
    if (
        pokemon.item
        and pokemon.ability == KLUTZ
        and effective_ability(pokemon, foe) == KLUTZ
    ):
        return None
    return pokemon.item


def effective_weather(first, second, weather):
    """The weather the engine may act on: None while Air Lock or Cloud Nine is out."""
    for pokemon, foe in ((first, second), (second, first)):
        if (
            weather is not None
            and pokemon is not None
            and pokemon.ability in _WEATHERLESS
            and pokemon.hp > 0
            and effective_ability(pokemon, foe) is not None
        ):
            return None
    return weather


def real_ability(pokemon):
    """``pokemon``'s own ability, also while the engine is shown it without."""
    return _held.get().get(pokemon, pokemon.ability)


def keeps_off(ability, status):
    """Whether a working ``ability`` leaves its holder without ``status``, whatever causes it."""
    return status in _CURES.get(ability, ())


def stays_clear_of(pokemon, status):
    """``keeps_off`` for a battler as the engine is shown it."""
    target, ability = _target.get()
    return keeps_off(ability if pokemon is target else pokemon.ability, status)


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


def charges_first(move, user):
    """Whether ``user`` only gets ready for ``move`` now, so that it is not aimed at
    anyone yet."""
    return (
        constants.CHARGE in move[constants.FLAGS]
        and move[constants.ID] not in user.volatile_status
    )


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


def _suppresses(first, second, items):
    """Whether anything on the field can switch a trait off at all.

    Only what a hit does changes an ability within a turn (``changes_ability``), so
    for most battles this settles the question for the whole turn.
    """
    return any(
        pokemon is not None
        and (
            pokemon.ability == NEUTRALIZING_GAS
            or pokemon.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
            or (items and pokemon.ability == KLUTZ)
        )
        for pokemon in (first, second)
    )


def masks(first, second, *, attacking=True, items=False):
    """What the engine must be shown differently, as ``(pokemon, attributes, volatile
    statuses to hide)`` per battler.

    Reads the traits as they are now: call it on the state the engine will act
    on, the turn so far applied. ``attacking`` and ``items`` are as for
    ``show_engine``.
    """
    if not _suppresses(first, second, items):
        return []
    found = []
    for pokemon, foe, user in (
        (first, second, None),
        (second, first, first if attacking else None),
    ):
        if pokemon is None:
            continue
        held_ability = pokemon.ability
        ability = effective_ability(pokemon, foe, move_user=user)
        if foe is not None and (
            (ability == NEUTRALIZING_GAS and effective_ability(foe, pokemon) is not None)
            or (
                attacking
                and pokemon is first
                and ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
                and foe.item == ABILITY_SHIELD
            )
        ):
            # The engine's own dispatchers skip a battler's ability for any of
            # these across the field, and know no exception.
            ability = None
        changes = {} if ability == held_ability else {"ability": ability}
        if items and effective_item(pokemon, foe) != pokemon.item:
            changes["item"] = None
        carried = _CARRIED_VOLATILES.get(held_ability, ())
        if carried and effective_ability(pokemon, foe) is not None:
            # A mold breaker's move ignores the ability, not what its holder has
            # already gained from it.
            carried = ()
        if changes or carried:
            found.append((pokemon, changes, carried))
    return found


class EngineView:
    """What the engine is shown of a battle while it works through one call.

    ``decide`` reads the real battle and returns ``(object, attributes, volatile
    statuses to hide)`` for everything to be shown differently. ``lift`` puts the
    real battle back and ``show`` decides again. Every change of state has to
    happen between the two: applied to a masked battle, it would be undone with
    the mask, or fail on a status the mask has hidden.
    """

    def __init__(self, decide):
        self._decide = decide
        self._shown = []

    def show(self):
        # Decide everything before writing any of it: each decision reads both battlers.
        for obj, changes, statuses in list(self._decide()):
            real = {name: getattr(obj, name) for name in changes}
            hidden = obj.volatile_status.intersection(statuses) if statuses else ()
            for name, value in changes.items():
                setattr(obj, name, value)
            if hidden:
                # In place, so a set the engine holds stays the same set.
                obj.volatile_status.difference_update(hidden)
            self._shown.append((obj, real, hidden))

    def lift(self):
        while self._shown:
            obj, real, hidden = self._shown.pop()
            for name, value in real.items():
                setattr(obj, name, value)
            if hidden:
                obj.volatile_status.update(hidden)

    def real(self, obj, name):
        """``obj``'s own ``name``, whatever is shown in its place."""
        for shown, real, _ in self._shown:
            if shown is obj and name in real:
                return real[name]
        return getattr(obj, name)

    def __enter__(self):
        self.show()
        return self

    def __exit__(self, *_exc):
        self.lift()


def show_engine(attacker, defender, *, attacking=True, items=False):
    """Show the engine both battlers' switched-off traits as absent for one call.

    ``attacking``: ``attacker`` is using a move against ``defender``, so Mold
    Breaker and friends switch off ``defender``'s ability too. ``items``: also
    switch off a Klutz holder's item. Pass it only where nothing reads whether an
    item is held at all, as Knock Off, Trick, Poltergeist and Acrobatics do.
    """
    found = masks(attacker, defender, attacking=attacking, items=items)
    return EngineView(lambda: found) if found else nullcontext()


class SteppedMutator:
    """A mutator for a call the engine resolves in phases, under an ``EngineView``.

    The engine's phases move the state between reads: weather chip can faint the
    Neutralizing Gas holder before burn resolves, and the branch itself can
    start a weather the view hides. So the view is lifted for every step and
    decided again after it.
    """

    def __init__(self, mutator, view):
        self._mutator = mutator
        self._view = view

    def __getattr__(self, name):
        return getattr(self._mutator, name)

    def _step(self, change, instructions):
        self._view.lift()
        try:
            change(instructions)
        finally:
            self._view.show()

    def apply_one(self, instruction):
        self._step(self._mutator.apply_one, instruction)

    def apply(self, instructions):
        self._step(self._mutator.apply, instructions)

    def reverse(self, instructions):
        self._step(self._mutator.reverse, instructions)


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
        if constants.SWITCH_STRING in attacking_move or not (
            mutator.state.user.reserve
            or mutator.state.opponent.reserve
            or _suppresses(*_actives(mutator.state, attacker, defender), False)
            or changes_ability(instructions.instructions)
        ):
            return original(
                mutator,
                attacking_move,
                defending_move,
                attacker,
                defender,
                first_move,
                instructions,
            )
        # An earlier hit this turn decides who is still conscious to suppress
        # others: decide the mask on the state the resolver is about to act on,
        # the same one its own ``mutator.apply`` reads — with that turn
        # reversed, a fainted Neutralizing Gas holder would stand up again and
        # a knocked-off Ability Shield would be back in hand.
        mutator.apply(instructions.instructions)
        try:
            user, target = _actives(mutator.state, attacker, defender)
            found = masks(user, target)
            token = _target.set((target, effective_ability(target, user)))
            held = _held.set({user: user.ability, target: target.ability})
        finally:
            mutator.reverse(instructions.instructions)
        try:
            with EngineView(lambda: found):
                return original(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )
        finally:
            _held.reset(held)
            _target.reset(token)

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


def _speed(original):
    def get_effective_speed(state, side):
        # Outside a move the view treats both battlers alike.
        battlers = state.user.active, state.opponent.active
        with weatherless(state), show_engine(*battlers, attacking=False, items=True):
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
    # The engine asks this for the holder's own Rest or orb as well, and names
    # the other side as the attacker. Where a mold breaker's move is what causes
    # the status, ``_action`` has already switched the ability off.
    def immune_to_status(state, defending_pkmn, attacking_pkmn, status):
        with weatherless(state), show_engine(
            attacking_pkmn, defending_pkmn, attacking=False, items=True
        ):
            return stays_clear_of(defending_pkmn, status) or original(
                state, defending_pkmn, attacking_pkmn, status
            )

    return immune_to_status


def install():
    """Show the engine switched-off traits wherever it resolves an action, move or input."""
    constants.BYPASSABLE_ABILITIES.update(_BREAKABLE_SINCE)
    layer(find_state_instructions, "get_state_instructions_from_move", "view.action", _action)
    layer(find_state_instructions, "update_attacking_move", "view.move", _move)
    layer_damage("view.damage", _damage)
    layer(find_state_instructions, "get_effective_speed", "view.speed", _speed)
    layer(find_state_instructions, "user_moves_first", "view.turn_order", _turn_order)
    layer(instruction_generator, "ability_on_switch_in", "view.switch_in", _switch_in)
    layer(instruction_generator, "immune_to_status", "view.status", _status)
