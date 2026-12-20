"""Regression tests for Curse targeting (#390).

In poke_engine's moves.json, Curse carries target="normal",
boosts={"attack": 1, "defense": 1, "speed": -1}, and volatileStatus="curse".
Without adjustment in update_attacking_move, non-Ghost users buff/debuff the
opponent and apply the "curse" volatile status to the opponent, and Ghost-type
users also grant those stat changes to the opponent.
"""

import sys
import types
import unittest
from collections import defaultdict
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


def _ensure_pkg(name):
    """Establish ``name`` as a package rooted at src/ without importing Ankimon/__init__.py."""
    mod = sys.modules.get(name)
    if not isinstance(mod, types.ModuleType) or not getattr(mod, "__path__", None):
        stub = types.ModuleType(name)
        stub.__path__ = [str(_SRC / name.replace(".", "/"))]
        stub.__package__ = name
        sys.modules[name] = stub


for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
    _ensure_pkg(_pkg)

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.poke_engine import constants, find_state_instructions
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.data import all_move_json
from Ankimon.poke_engine.find_state_instructions import get_all_state_instructions
from Ankimon.poke_engine.objects import Pokemon, Side, State, StateMutator


def _make_pokemon(identifier, types, speed=100, ability="runaway", item=None):
    return Pokemon(
        identifier=identifier,
        level=50,
        types=list(types),
        hp=150,
        maxhp=150,
        ability=ability,
        item=item,
        attack=100,
        defense=100,
        special_attack=100,
        special_defense=100,
        speed=speed,
        status=None,
    )


def _make_state(
    user_types,
    opponent_types,
    *,
    user_ability="runaway",
    user_item=None,
    opponent_ability="runaway",
    opponent_item=None,
):
    ShowdownConfig.damage_calc_type = "average"
    return State(
        Side(
            _make_pokemon(
                "user_mon",
                user_types,
                speed=120,
                ability=user_ability,
                item=user_item,
            ),
            {},
            (0, 0),
            defaultdict(int),
            (0, "none"),
        ),
        Side(
            _make_pokemon(
                "opp_mon",
                opponent_types,
                speed=80,
                ability=opponent_ability,
                item=opponent_item,
            ),
            {},
            (0, 0),
            defaultdict(int),
            (0, "none"),
        ),
        None,
        None,
        False,
    )


def _run_turn(state, user_move, opponent_move):
    mutator = StateMutator(state)
    outcomes = get_all_state_instructions(mutator, user_move, opponent_move)
    assert len(outcomes) == 1, f"Expected deterministic outcome, got {len(outcomes)}"
    mutator.apply(outcomes[0].instructions)
    return state


class TestCurseTargeting(unittest.TestCase):
    def test_non_ghost_user_curse_boosts_self(self):
        state = _run_turn(_make_state(["normal"], ["normal"]), "curse", "splash")

        self.assertEqual(state.user.active.attack_boost, 1)
        self.assertEqual(state.user.active.defense_boost, 1)
        self.assertEqual(state.user.active.speed_boost, -1)
        self.assertNotIn("curse", state.user.active.volatile_status)

        self.assertEqual(state.opponent.active.attack_boost, 0)
        self.assertEqual(state.opponent.active.defense_boost, 0)
        self.assertEqual(state.opponent.active.speed_boost, 0)
        self.assertNotIn("curse", state.opponent.active.volatile_status)

    def test_non_ghost_opponent_curse_boosts_self(self):
        # Repro from #390: wild non-Ghost Pokemon using Curse must buff itself,
        # not the player's Pokemon.
        state = _run_turn(_make_state(["normal"], ["rock"]), "splash", "curse")

        self.assertEqual(state.opponent.active.attack_boost, 1)
        self.assertEqual(state.opponent.active.defense_boost, 1)
        self.assertEqual(state.opponent.active.speed_boost, -1)
        self.assertNotIn("curse", state.opponent.active.volatile_status)

        self.assertEqual(state.user.active.attack_boost, 0)
        self.assertEqual(state.user.active.defense_boost, 0)
        self.assertEqual(state.user.active.speed_boost, 0)
        self.assertNotIn("curse", state.user.active.volatile_status)

    def test_ghost_user_curse_applies_volatile_without_opponent_boosts(self):
        state = _run_turn(_make_state(["ghost"], ["normal"]), "curse", "splash")

        self.assertIn("curse", state.opponent.active.volatile_status)
        self.assertEqual(state.opponent.active.attack_boost, 0)
        self.assertEqual(state.opponent.active.defense_boost, 0)
        self.assertEqual(state.opponent.active.speed_boost, 0)

        self.assertEqual(state.user.active.attack_boost, 0)
        self.assertEqual(state.user.active.defense_boost, 0)
        self.assertEqual(state.user.active.speed_boost, 0)

    def test_curse_move_json_is_not_mutated(self):
        _run_turn(_make_state(["normal"], ["normal"]), "curse", "splash")
        _run_turn(_make_state(["ghost"], ["normal"]), "curse", "splash")

        curse = all_move_json["curse"]
        self.assertEqual(curse[constants.TARGET], "normal")
        self.assertEqual(
            curse[constants.BOOSTS],
            {constants.ATTACK: 1, constants.DEFENSE: 1, constants.SPEED: -1},
        )
        self.assertEqual(curse[constants.VOLATILE_STATUS], "curse")

    def test_non_ghost_curse_ignores_opponent_defiant(self):
        state = _run_turn(
            _make_state(["normal"], ["normal"], opponent_ability="defiant"),
            "curse",
            "splash",
        )
        self.assertEqual(state.user.active.attack_boost, 1)
        self.assertEqual(state.user.active.defense_boost, 1)
        self.assertEqual(state.user.active.speed_boost, -1)
        self.assertEqual(state.opponent.active.attack_boost, 0)

    def test_non_ghost_curse_ignores_opponent_competitive(self):
        state = _run_turn(
            _make_state(["normal"], ["normal"], opponent_ability="competitive"),
            "curse",
            "splash",
        )
        self.assertEqual(state.user.active.attack_boost, 1)
        self.assertEqual(state.user.active.defense_boost, 1)
        self.assertEqual(state.user.active.special_attack_boost, 0)
        self.assertEqual(state.user.active.speed_boost, -1)
        self.assertEqual(state.opponent.active.special_attack_boost, 0)

    def test_non_ghost_curse_ignores_opponent_contrary(self):
        state = _run_turn(
            _make_state(["normal"], ["normal"], opponent_ability="contrary"),
            "curse",
            "splash",
        )
        self.assertEqual(state.user.active.attack_boost, 1)
        self.assertEqual(state.user.active.defense_boost, 1)
        self.assertEqual(state.user.active.speed_boost, -1)

    def test_non_ghost_curse_applies_attacker_contrary(self):
        state = _run_turn(
            _make_state(["normal"], ["normal"], user_ability="contrary"),
            "curse",
            "splash",
        )
        self.assertEqual(state.user.active.attack_boost, -1)
        self.assertEqual(state.user.active.defense_boost, -1)
        self.assertEqual(state.user.active.speed_boost, 1)

    def test_non_ghost_curse_applies_attacker_whiteherb(self):
        state = _run_turn(
            _make_state(["normal"], ["normal"], user_item="whiteherb"),
            "curse",
            "splash",
        )
        self.assertEqual(state.user.active.attack_boost, 1)
        self.assertEqual(state.user.active.defense_boost, 1)
        self.assertEqual(state.user.active.speed_boost, 0)

    def test_install_curse_compat_is_idempotent(self):
        first = find_state_instructions.update_attacking_move
        bridge._install_curse_compat()
        second = find_state_instructions.update_attacking_move
        bridge._install_curse_compat()
        third = find_state_instructions.update_attacking_move

        self.assertIs(first, second)
        self.assertIs(second, third)
        self.assertTrue(getattr(third, "_ankimon_curse_compat", False))


if __name__ == "__main__":
    unittest.main()
