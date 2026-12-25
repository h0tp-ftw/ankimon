"""Battle text for a strike that did no damage: a miss, Protect, or a Substitute.

Each of these leaves the target's HP untouched, and before these messages the turn
read as "X used Y!" with nothing after it, which players reported as attacks that
should have done damage doing none. The damage wrapper in
``poke_engine_hooks`` tags the branch with why, keyed by the attacking
side, and ``process_battle_data`` prints the game's own line for it.

The lines are the official Scarlet/Violet text (common message bank), so every
language file must carry all six keys with the ``{pokemon_name}`` placeholder.
"""

import importlib.util
import importlib
import json
import math
import sys
import types
from collections import defaultdict
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_src = Path(__file__).parent.parent / "src"
_HOOK_PACKAGE = "Ankimon._isolated_poke_engine_hooks"
_HOOK_PATH = _src / "Ankimon" / "poke_engine_hooks"


def _ensure_pkg(name):
    """(Re)establish ``name`` as a real package rooted at src/.

    Sibling test modules pollute ``sys.modules`` (e.g. test_database_manager
    replaces ``sys.modules["Ankimon"]`` with a path-less ModuleType), which breaks
    ``from Ankimon.*`` imports for whichever test runs next.
    """
    mod = sys.modules.get(name)
    if not isinstance(mod, types.ModuleType) or not getattr(mod, "__path__", None):
        stub = types.ModuleType(name)
        stub.__path__ = [str(_src / name.replace(".", "/"))]
        stub.__package__ = name
        sys.modules[name] = stub


for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
    _ensure_pkg(_pkg)

# The real poke_engine IS needed (these assert on genuine engine output); drop any
# non-real stand-ins so the actual modules load under Ankimon.__path__.
for _name in [n for n in list(sys.modules) if n.startswith("Ankimon.poke_engine")]:
    _m = sys.modules[_name]
    if not isinstance(_m, types.ModuleType) or getattr(_m, "__file__", None) is None:
        del sys.modules[_name]

from Ankimon.poke_engine import (
    constants,
    damage_calculator,
    find_state_instructions,
    instruction_generator,
)
from Ankimon.poke_engine.battle import Pokemon as StatePokemon
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.find_state_instructions import get_all_state_instructions
from Ankimon.poke_engine.objects import Pokemon, Side, State, StateMutator
from Ankimon.poke_engine.objects import TransposeInstruction
from Ankimon.poke_engine.special_effects.items import modify_attack_against
from Ankimon.poke_engine.special_effects.moves import modify_move

def _load_hook():
    """Load outcome tracking without running the full patch registry."""
    package = types.ModuleType(_HOOK_PACKAGE)
    package.__path__ = [str(_HOOK_PATH)]
    package.__package__ = _HOOK_PACKAGE
    sys.modules[_HOOK_PACKAGE] = package
    hook = importlib.import_module(f"{_HOOK_PACKAGE}.move_tracking")
    moves = importlib.import_module(f"{_HOOK_PACKAGE}.patches.moves")
    moves._install_ohko_reversal_flail_logic()
    mechanics = importlib.import_module(f"{_HOOK_PACKAGE}.ankimon_mechanics")
    mechanics._install_damage_mechanics()
    return hook


@pytest.fixture(scope="module", autouse=True)
def _installed():
    """Install only outcome-related patches in isolation and restore engine state."""
    global hook
    prefix = _HOOK_PACKAGE + "."
    previous_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == _HOOK_PACKAGE or name.startswith(prefix)
    }
    for name in previous_modules:
        sys.modules.pop(name, None)
    previous_damage_fn = instruction_generator.get_instructions_from_damage
    previous_calc_type = ShowdownConfig.damage_calc_type
    patched_attributes = (
        (instruction_generator, "can_be_volatile_statused"),
        (instruction_generator, "get_end_of_turn_instructions"),
        (
            instruction_generator,
            "get_instructions_from_statuses_that_freeze_the_state",
        ),
        (damage_calculator, "_calculate_damage"),
        (damage_calculator, "calculate_futuresight_damage"),
        (find_state_instructions, "update_attacking_move"),
        (find_state_instructions, "_calculate_damage"),
    )
    previous_attributes = [
        (module, name, getattr(module, name)) for module, name in patched_attributes
    ]
    previous_move_lookup = dict(modify_move.move_lookup)
    try:
        ShowdownConfig.damage_calc_type = "average"
        hook = _load_hook()
        yield hook
    finally:
        instruction_generator.get_instructions_from_damage = previous_damage_fn
        ShowdownConfig.damage_calc_type = previous_calc_type
        for module, name, value in previous_attributes:
            setattr(module, name, value)
        modify_move.move_lookup.clear()
        modify_move.move_lookup.update(previous_move_lookup)
        for name in tuple(sys.modules):
            if name == _HOOK_PACKAGE or name.startswith(prefix):
                sys.modules.pop(name, None)
        sys.modules.update(previous_modules)


def _side(species, level=50):
    side = Side(
        Pokemon.from_state_pokemon_dict(StatePokemon(species, level).to_dict()),
        {},
        (0, 0),
        defaultdict(lambda: 0),
        (0, "some_pkmn"),
    )
    # to_dict() yields capitalised types; the damage tables are lowercase.
    side.active.types = [t.lower() for t in side.active.types]
    return side


def _outcomes(user_move, opponent_move, user="snorlax", opponent="rockruff",
              user_volatile=None, user_ability=None, armed=True, user_status=None):
    """Every branch of one turn; the opponent attacks the USER side."""
    state = State(_side(user), _side(opponent), None, None, False)
    if user_status is not None:
        state.user.active.status = user_status
    if user_volatile is not None:
        state.user.active.volatile_status.add(user_volatile)
    if user_ability is not None:
        state.user.active.ability = user_ability
    mutator = StateMutator(state)
    if armed:
        hook._track_move_outcomes(mutator)
    return get_all_state_instructions(mutator, user_move, opponent_move)


def _marks(outcome, side=constants.OPPONENT):
    return [
        instr[2]
        for instr in outcome.instructions
        if instr[0] == hook._MOVE_OUTCOME and instr[1] == side
    ]


def _user_damaged(outcome):
    return any(
        instr[0] == constants.MUTATOR_DAMAGE and instr[1] == constants.USER
        for instr in outcome.instructions
    )


def test_a_miss_is_marked_on_the_miss_branch_only():
    # Thunder is 70% accurate, so the turn has both a hit and a miss branch.
    outcomes = _outcomes("splash", "thunder")
    hit = [o for o in outcomes if _user_damaged(o)]
    missed = [o for o in outcomes if not _user_damaged(o)]
    assert hit and missed, outcomes
    for outcome in hit:
        assert _marks(outcome) == []
    for outcome in missed:
        assert _marks(outcome) == [hook.MOVE_MISSED]
    assert math.isclose(sum(o.percentage for o in missed), 0.3, abs_tol=0.005)


def test_a_sure_hit_is_never_marked():
    for outcome in _outcomes("splash", "tackle"):
        assert _marks(outcome) == []


def test_a_hit_into_protect_is_marked_protected_not_missed():
    outcomes = _outcomes("protect", "tackle")
    assert outcomes
    for outcome in outcomes:
        assert not _user_damaged(outcome)
        assert _marks(outcome) == [hook.MOVE_PROTECTED]


def test_a_hit_on_a_substitute_is_marked():
    outcomes = _outcomes("splash", "tackle", user_volatile=constants.SUBSTITUTE)
    assert outcomes
    for outcome in outcomes:
        assert not _user_damaged(outcome)
        assert _marks(outcome) == [hook.MOVE_HIT_SUBSTITUTE]


def test_a_sound_move_through_a_substitute_is_not_marked():
    outcomes = _outcomes("splash", "hypervoice", user_volatile=constants.SUBSTITUTE)
    assert any(_user_damaged(o) for o in outcomes)
    for outcome in outcomes:
        assert _marks(outcome) == []


def test_an_immunity_is_not_reported_as_a_miss():
    # Shadow Ball into a Normal type: damage 0, which the engine never rolls.
    for outcome in _outcomes("splash", "shadowball"):
        assert _marks(outcome) == []


def test_an_ohko_into_protect_is_marked_protected():
    # The OHKO calculator returns [0] for a protected strike, and the engine then
    # freezes and returns the original instruction rather than a miss copy.
    outcomes = _outcomes("protect", "fissure")
    assert outcomes
    for outcome in outcomes:
        assert not _user_damaged(outcome)
        assert _marks(outcome) == [hook.MOVE_PROTECTED]


def test_an_ohko_into_an_immune_target_is_not_marked():
    # Fissure into a Flying type: an immunity, not Protect and not a miss.
    for outcome in _outcomes("splash", "fissure", user="pidgeot"):
        assert _marks(outcome) == []


@pytest.mark.parametrize(
    "ability, move",
    [("soundproof", "hypervoice"), ("armortail", "quickattack")],
)
def test_an_ability_that_blocks_the_move_is_not_called_protect(ability, move):
    # The engine blocks both with accuracy False, the same signal as Protect, but
    # the game does not say "protected itself" for them.
    for outcome in _outcomes("splash", move, user_ability=ability):
        assert not _user_damaged(outcome)
        assert _marks(outcome) == []


def test_the_players_own_miss_is_keyed_to_the_user_side():
    outcomes = _outcomes("thunder", "splash", user="zapdos", opponent="snorlax")
    assert any(_marks(o, constants.USER) == [hook.MOVE_MISSED] for o in outcomes)
    assert all(_marks(o, constants.OPPONENT) == [] for o in outcomes)


def test_an_unarmed_mutator_gets_no_markers():
    # Mutators outside simulate_battle_with_poke_engine have no no-op registered
    # for the marker, and applying one there would raise KeyError.
    for outcome in _outcomes("splash", "thunder", armed=False):
        assert _marks(outcome) == []


def _acted(outcome, side=constants.USER):
    return hook._ACTED[side] in outcome.instructions


def test_full_paralysis_is_the_only_branch_that_did_not_act():
    outcomes = _outcomes("tackle", "splash", user_status=constants.PARALYZED)
    stopped = [o for o in outcomes if not _acted(o)]
    assert stopped and any(_acted(o) for o in outcomes)
    assert math.isclose(
        sum(o.percentage for o in stopped), constants.FULLY_PARALYZED_PERCENT,
        abs_tol=0.005,
    )
    assert all(_acted(o, constants.OPPONENT) for o in outcomes)


def test_a_miss_still_acted():
    for outcome in _outcomes("splash", "thunder"):
        assert _acted(outcome, constants.OPPONENT)


def test_an_unarmed_mutator_gets_no_acted_markers():
    for outcome in _outcomes("tackle", "tackle", armed=False):
        assert not _acted(outcome) and not _acted(outcome, constants.OPPONENT)


def test_move_outcomes_reads_the_first_marker_per_side():
    instructions = [
        (constants.MUTATOR_DAMAGE, constants.OPPONENT, 10),
        (hook._MOVE_OUTCOME, constants.USER, hook.MOVE_HIT_SUBSTITUTE),
        (hook._MOVE_OUTCOME, constants.USER, hook.MOVE_MISSED),
        (hook._MOVE_OUTCOME, constants.OPPONENT, hook.MOVE_PROTECTED),
    ]
    assert hook._move_outcomes(instructions) == {
        constants.USER: hook.MOVE_HIT_SUBSTITUTE,
        constants.OPPONENT: hook.MOVE_PROTECTED,
    }


# --- The text --------------------------------------------------------------------

_LANG = _src / "Ankimon" / "lang"
_KEYS = (
    "battle_attack_avoided",
    "battle_attack_avoided_wild",
    "battle_protected_itself",
    "battle_protected_itself_wild",
    "battle_substitute_took_damage",
    "battle_substitute_took_damage_wild",
)


@pytest.mark.parametrize("path", sorted(_LANG.glob("*_text.json")), ids=lambda p: p.name)
def test_every_language_has_the_outcome_lines(path):
    texts = json.loads(path.read_text(encoding="utf-8"))
    for key in _KEYS:
        assert "{pokemon_name}" in texts.get(key, ""), (path.name, key)


class _Translator:
    def __init__(self):
        self.texts = json.loads((_LANG / "en_text.json").read_text(encoding="utf-8"))

    def translate(self, key, **kwargs):
        return self.texts[key].format(**kwargs)


class _Mon:
    def __init__(self, name, battle_status=None, ability=None):
        self.display_name = name
        self.battle_status = battle_status
        self.ability = ability


_BATTLE_FUNCTIONS_PATH = _src / "Ankimon" / "functions" / "battle_functions.py"
_BATTLE_FUNCTIONS_STUBS = ("Ankimon.pyobj.error_handler", "Ankimon.move_names")


@pytest.fixture(scope="module")
def battle_functions():
    """battle_functions read straight from its file.

    Other test modules leave a MagicMock under its name in ``sys.modules``, so a
    plain import can hand back a mock. Its two helper imports are stubbed for the
    load and put back afterwards, as ``_load_hook`` does.
    """
    saved = {k: sys.modules.get(k) for k in _BATTLE_FUNCTIONS_STUBS}
    for name in _BATTLE_FUNCTIONS_STUBS:
        sys.modules[name] = MagicMock()
    spec = importlib.util.spec_from_file_location(
        "Ankimon.functions.battle_functions", _BATTLE_FUNCTIONS_PATH
    )
    mod = importlib.util.module_from_spec(spec)
    saved[spec.name] = sys.modules.get(spec.name)
    sys.modules[spec.name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous
    # Move names follow the player's language setting; these tests are about the
    # outcome lines, so a plain title-cased name stands in.
    mod.format_move_name = lambda move: move.title()
    return mod


@pytest.fixture
def message(battle_functions):
    def render(move_outcomes, battle_status="fighting", explain_no_damage=True,
               acted=None, enemy_status=None, ability=None, enemy_ability=None,
               state=None, changes=(), idle=None):
        battle_info = {"instructions": [], "move_outcomes": move_outcomes}
        if idle is not None:
            battle_info["idle"] = idle
        if acted is not None:
            battle_info["acted"] = acted
        if state is not None:
            battle_info["state"] = state
        return battle_functions.process_battle_data(
            battle_info,
            1.0,
            _Mon("Sandslash", battle_status, ability),
            _Mon("Snorunt", enemy_status, enemy_ability),
            "rollout",
            "tackle",
            0,
            0,
            100,
            100,
            battle_status,
            0,
            _Translator(),
            list(changes),
            review_based_damage=False,
            explain_no_damage=explain_no_damage,
        ).split("\n")

    return render


def test_the_players_miss_names_the_wild_target_after_the_move(message):
    assert message({constants.USER: hook.MOVE_MISSED}) == [
        "Snorunt used Tackle!",
        "Sandslash used Rollout!",
        "The wild Snorunt avoided the attack!",
    ]


def test_the_wild_pokemons_strikes_name_the_players_pokemon(message):
    lines = message({constants.OPPONENT: hook.MOVE_HIT_SUBSTITUTE})
    assert lines[:2] == ["Snorunt used Tackle!", "The substitute took damage for Sandslash!"]
    lines = message({constants.OPPONENT: hook.MOVE_PROTECTED})
    assert lines[1] == "Sandslash protected itself!"


def test_no_outcome_adds_no_line(message):
    assert message({}) == ["Snorunt used Tackle!", "Sandslash used Rollout!"]


def test_burn_hurts_after_the_move_and_its_outcome(message):
    # A burned Pokemon still attacks, and the burn hurts at the end of the turn.
    assert message({constants.USER: hook.MOVE_MISSED}, battle_status="brn") == [
        "Snorunt used Tackle!",
        "Sandslash used Rollout!",
        "The wild Snorunt avoided the attack!",
        "Sandslash is hurt by its burn!",
    ]


def test_full_paralysis_replaces_the_move(message):
    both_acted = {constants.USER: False, constants.OPPONENT: True}
    for acted in (both_acted, None):  # None: a turn that did not record it
        assert message({}, battle_status="par", acted=acted) == [
            "Snorunt used Tackle!",
            "Sandslash is paralyzed! It can't move!",
        ]


def test_a_paralyzed_pokemon_that_moves_says_only_that_it_moved(message):
    # The reported bug: "Sandslash is paralyzed! It can't move!" followed by
    # "Sandslash used Rollout!".
    acted = {constants.USER: True, constants.OPPONENT: True}
    assert message({}, battle_status="par", acted=acted) == [
        "Snorunt used Tackle!",
        "Sandslash used Rollout!",
    ]


def test_a_recorded_outcome_means_the_paralyzed_pokemon_moved(message):
    assert message({constants.USER: hook.MOVE_MISSED}, battle_status="par") == [
        "Snorunt used Tackle!",
        "Sandslash used Rollout!",
        "The wild Snorunt avoided the attack!",
    ]


def test_confusion_comes_before_the_move(message):
    acted = {constants.USER: True, constants.OPPONENT: True}
    assert message({}, battle_status="confusion", acted=acted) == [
        "Snorunt used Tackle!",
        "Sandslash is confused!",
        "Sandslash used Rollout!",
    ]


def test_the_wild_pokemons_full_paralysis_replaces_its_move(message):
    acted = {constants.USER: True, constants.OPPONENT: False}
    assert message({}, acted=acted, enemy_status="par") == [
        "Snorunt is paralyzed! It can't move!",
        "Sandslash used Rollout!",
    ]


def test_the_setting_off_hides_only_the_outcome_lines(message):
    # "Show Missed & Blocked Attacks" off: the turn reads as it did before.
    outcomes = {constants.USER: hook.MOVE_MISSED, constants.OPPONENT: hook.MOVE_PROTECTED}
    assert message(outcomes, explain_no_damage=False) == [
        "Snorunt used Tackle!",
        "Sandslash used Rollout!",
    ]
    assert message({constants.USER: hook.MOVE_MISSED}, battle_status="brn",
                   explain_no_damage=False) == [
        "Snorunt used Tackle!",
        "Sandslash used Rollout!",
        "Sandslash is hurt by its burn!",
    ]


def _engine_turn(user_ability=None, opponent_ability=None):
    """What a real turn carries for the "still <status>" reminder: the resulting
    state and its change list (here one no-op change)."""
    from types import SimpleNamespace as NS
    state = NS(weather=None,
               user=NS(active=NS(ability=user_ability, item=None, hp=50)),
               opponent=NS(active=NS(ability=opponent_ability, item=None, hp=50)))
    return {"state": state, "changes": [{"key": "user.hp", "before": 50, "after": 50}]}


def test_burn_damage_states_the_hurt_line_once_without_a_reminder(message):
    lines = message({}, battle_status="brn", **_engine_turn())
    assert lines[-1] == "Sandslash is hurt by its burn!"
    assert "Sandslash is still burned!" not in lines


def test_magic_guard_takes_no_burn_damage_so_only_the_reminder_shows(message):
    # The engine skips burn damage under Magic Guard, so "is hurt by its burn!"
    # would be wrong; the neutral reminder shows instead.
    lines = message({}, enemy_status="brn", enemy_ability="Magic Guard", **_engine_turn())
    assert "Snorunt is hurt by its burn!" not in lines
    assert "Snorunt is still burned!" in lines


def test_poison_heal_and_magic_guard_take_no_poison_damage(message):
    for status, reminder in (("psn", "Sandslash is still poisoned!"),
                             ("tox", "Sandslash is still badly poisoned!")):
        for ability in ("Poison Heal", "Magic Guard"):
            lines = message({}, battle_status=status, ability=ability, **_engine_turn())
            assert "Sandslash is hurt by poison!" not in lines
            assert "Sandslash is badly poisoned!" not in lines
            assert reminder in lines


def test_poison_heal_does_not_stop_burn_damage(message):
    lines = message({}, battle_status="brn", ability="Poison Heal", **_engine_turn())
    assert lines[-1] == "Sandslash is hurt by its burn!"


def test_the_ability_is_read_from_the_turns_engine_state(message):
    # The engine state wins over the stored ability (e.g. changed mid-battle).
    lines = message({}, battle_status="brn", ability="Blaze",
                    **_engine_turn(user_ability="magicguard"))
    assert "Sandslash is hurt by its burn!" not in lines
    assert "Sandslash is still burned!" in lines


def test_neutralizing_gas_lets_the_burn_hurt_a_magic_guard_holder(message):
    lines = message({}, battle_status="brn", ability="Magic Guard",
                    **_engine_turn(user_ability="magicguard", opponent_ability="neutralizinggas"))
    assert lines[-1] == "Sandslash is hurt by its burn!"
    assert "Sandslash is still burned!" not in lines


# --- The table against the engine ------------------------------------------------
#
# battle_functions._NO_RESIDUAL_DAMAGE restates the engine's rule for which abilities
# take no burn or poison damage. This runs the engine's real end-of-turn step for
# EVERY ability it knows, so an engine update that adds, drops or changes a blocking
# ability fails here, naming it, instead of quietly bringing the wrong line back.


def _engine_ability_names():
    from Ankimon.poke_engine.data import pokedex
    from Ankimon.poke_engine.helpers import normalize_name
    from Ankimon.poke_engine.special_effects.abilities import end_of_turn

    names = {
        normalize_name(ability)
        for entry in pokedex.values()
        for ability in entry.get(constants.ABILITIES, {}).values()
    }
    # Any ability the end-of-turn step handles, even one no species lists.
    names.update(
        name
        for name, fn in vars(end_of_turn).items()
        if callable(fn)
        and getattr(fn, "__module__", None) == end_of_turn.__name__
        and name != "ability_end_of_turn"  # the dispatcher, not an ability
    )
    return sorted(names)


def _user_damage(ability, status):
    """Per outcome of one end of turn (no moves), the damage the user takes, as a
    Counter of amounts. Healing is left out on purpose: Poison Heal's heal must not
    hide poison damage that is still dealt."""
    from collections import Counter

    state = State(_side("pikachu"), _side("pikachu"), None, None, False)
    active = state.user.active
    active.ability = ability
    active.status = status
    active.hp = active.maxhp // 2  # an ability that heals gets the chance to
    noop = {constants.ID: constants.DO_NOTHING_MOVE}
    branches = instruction_generator.get_end_of_turn_instructions(
        StateMutator(state), TransposeInstruction(1.0, [], False), noop, noop, True
    )
    return [
        Counter(
            ins[2]
            for ins in branch.instructions
            if ins[0] == constants.MUTATOR_DAMAGE and ins[1] == constants.USER
        )
        for branch in branches
    ]


def test_the_no_residual_damage_table_matches_the_engine(battle_functions):
    table = battle_functions._NO_RESIDUAL_DAMAGE
    found = {status: set() for status in table}
    for ability in _engine_ability_names():
        baseline = _user_damage(ability, None)
        for status in table:
            # Burn or poison hurt when an outcome has damage that the same turn
            # without the status does not; what the ability does anyway is in both.
            hurt = any(
                all(outcome - base for base in baseline)
                for outcome in _user_damage(ability, status)
            )
            if not hurt:
                found[status].add(ability)
    assert found == {status: set(abilities) for status, abilities in table.items()}


# --- Lines for abilities (#1147) ------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "line"),
    [
        ("truant", "Sandslash is loafing around!"),
        ("attract", "Sandslash is immobilized by love!"),
    ],
)
def test_an_idle_pokemon_does_not_use_its_move(message, reason, line):
    text = "\n".join(message({}, acted={"user": False, "opponent": True}, idle={"user": reason}))
    assert line in text
    assert "Rollout" not in text
    assert "Tackle" in text


def test_an_idle_pokemon_was_not_stopped_by_its_paralysis(message):
    text = "\n".join(
        message({}, battle_status="par", acted={"user": False}, idle={"user": "attract"})
    )
    assert "Sandslash is immobilized by love!" in text
    assert "can't move" not in text


def _change(key, before, after):
    return {"key": key, "before": before, "after": after}


def test_a_taken_item_is_not_reported_as_used_up(message):
    taken = _change("user.active.item", "leftovers", None)
    text = "\n".join(message({}, changes=[taken, _change("opponent.active.item", None, "leftovers")]))
    assert "Snorunt got Sandslash's Leftovers!" in text
    assert text.count("Leftovers") == 1
    assert "got" not in "\n".join(message({}, changes=[taken]))


def test_a_changed_ability_is_named(message):
    changed = _change("user.active.ability", "hugepower", "mummy")
    assert "Sandslash's Ability became Mummy!" in message({}, changes=[changed])
    form = _change("user.active.ability", "terashift", "terashell")
    assert "Ability became" not in "\n".join(message({}, changes=[form]))
