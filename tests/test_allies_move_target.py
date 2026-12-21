"""Regression test for the 'allies' move-target patch in the poke-engine hooks.

Howl, Life Dew, Jungle Healing and Lunar Blessing carry Showdown's doubles target
``allies``. poke_engine's ``constants.MOVE_TARGET_SELF`` never listed it, so
``find_state_instructions`` resolved Howl's boost to the *defender* -- answering a
card with Howl raised the WILD Pokemon's Attack. The hook registry applies
``_patch_engine_constants`` to add ``allies`` to that list.

The patch runs inside the compatibility-patch registry, so a regression here would
be silent in production; these checks are what make it loud. Covered:
  * the patch adds ``allies`` to the self-target constant,
  * Howl's boost instruction lands on ``user``, end to end through the engine,
  * the append is idempotent when the registry applies it again,
  * the three ``allies`` healing moves are untouched -- they key on ``heal_target``,
    not on this list, and already recovered the attacker.
"""

import importlib
import sys
import types
from collections import defaultdict

import pytest

_src = __import__("pathlib").Path(__file__).parent.parent / "src"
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

# The real poke_engine IS needed (this asserts on genuine engine output); drop any
# non-real stand-ins so the actual modules load under Ankimon.__path__.
for _name in [n for n in list(sys.modules) if n.startswith("Ankimon.poke_engine")]:
    _m = sys.modules[_name]
    if not isinstance(_m, types.ModuleType) or getattr(_m, "__file__", None) is None:
        del sys.modules[_name]

from Ankimon.poke_engine import constants
from Ankimon.poke_engine.battle import Pokemon as StatePokemon
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.find_state_instructions import get_all_state_instructions
from Ankimon.poke_engine.objects import Pokemon, Side, State, StateMutator

def _load_hook():
    """Load conversion helpers without importing the patch-installing facade."""
    package = types.ModuleType(_HOOK_PACKAGE)
    package.__path__ = [str(_HOOK_PATH)]
    package.__package__ = _HOOK_PACKAGE
    sys.modules[_HOOK_PACKAGE] = package
    return importlib.import_module(f"{_HOOK_PACKAGE}.pokemon_conversion")

hook = None


@pytest.fixture(autouse=True)
def _install_and_restore_move_target_patch():
    global hook
    prefix = _HOOK_PACKAGE + "."
    previous_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == _HOOK_PACKAGE or name.startswith(prefix)
    }
    for name in previous_modules:
        sys.modules.pop(name, None)
    previous_targets = list(constants.MOVE_TARGET_SELF)
    previous_calc_type = ShowdownConfig.damage_calc_type
    try:
        hook = _load_hook()
        hook._patch_engine_constants()
        yield
    finally:
        constants.MOVE_TARGET_SELF[:] = previous_targets
        ShowdownConfig.damage_calc_type = previous_calc_type
        for name in tuple(sys.modules):
            if name == _HOOK_PACKAGE or name.startswith(prefix):
                sys.modules.pop(name, None)
        sys.modules.update(previous_modules)


def _state():
    """Singles state with both actives at half HP, so heals have room to show."""
    ShowdownConfig.damage_calc_type = "average"
    state = State(
        Side(
            Pokemon.from_state_pokemon_dict(StatePokemon("rockruff", 50).to_dict()),
            {},
            (0, 0),
            defaultdict(lambda: 0),
            (0, "some_pkmn"),
        ),
        Side(
            Pokemon.from_state_pokemon_dict(StatePokemon("snorlax", 50).to_dict()),
            {},
            (0, 0),
            defaultdict(lambda: 0),
            (0, "some_pkmn"),
        ),
        None,
        None,
        False,
    )
    for side in (state.user, state.opponent):
        # to_dict() yields capitalised types; the damage tables are lowercase.
        side.active.types = [t.lower() for t in side.active.types]
        side.active.hp = side.active.maxhp // 2
    return state


def _instructions(move):
    mutator = StateMutator(_state())
    return [
        i
        for t in get_all_state_instructions(mutator, move, "splash")
        for i in t.instructions
    ]


def test_allies_is_a_self_target_after_patch_installation():
    assert callable(hook._patch_engine_constants)
    assert "allies" in constants.MOVE_TARGET_SELF


def test_howl_boosts_the_user_not_the_opponent():
    instructions = _instructions("howl")
    assert ("boost", "user", constants.ATTACK, 1) in instructions
    assert not [i for i in instructions if i[0] == "boost" and i[1] == "opponent"]


def test_patch_is_idempotent_across_reload():
    hook._patch_engine_constants()
    assert constants.MOVE_TARGET_SELF.count("allies") == 1


def test_ally_target_heals_still_recover_the_user():
    # These never depended on MOVE_TARGET_SELF (recovery keys on heal_target), so the
    # patch must leave them exactly as they were.
    for move in ("lifedew", "junglehealing", "lunarblessing"):
        heals = [i for i in _instructions(move) if i[0] == "heal"]
        assert heals, f"{move} produced no heal instruction"
        assert all(i[1] == "user" for i in heals), (
            f"{move} healed the opponent: {heals}"
        )


def test_opponent_targets_are_unchanged():
    # The append must not make an opponent-directed boost resolve to the user.
    assert "allies" not in constants.MOVE_TARGET_OPPONENT
    instructions = _instructions("growl")
    assert ("boost", "opponent", constants.ATTACK, -1) in instructions
