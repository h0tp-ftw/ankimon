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
from unittest.mock import patch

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

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine_hooks import battle as battle_module
from Ankimon.poke_engine_hooks.patches.conditions import _install_curse_compat
from Ankimon.poke_engine import constants, find_state_instructions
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


def _battler(name, pokemon_types, hp=150, status=None):
    def as_engine():
        value = _make_pokemon(name, pokemon_types)
        value.volatile_status = mon.volatile_status.copy()
        value.hp = hp
        value.status = status
        return value

    mon = types.SimpleNamespace(
        name=name,
        level=50,
        volatile_status=set(),
        attacks=["curse", "splash"],
        stats={},
        to_poke_engine_Pokemon=as_engine,
    )
    return mon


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

    def test_ghost_curse_cost_once_and_damage_each_turn(self):
        state = _make_state(["grass", "ghost"], ["water"])
        user, foe = state.user.active, state.opponent.active
        user.hp = user.maxhp = 135
        foe.hp = foe.maxhp = 95
        for move, expected in (("curse", 72), ("curse", 49), ("splash", 26)):
            _run_turn(state, move, "splash")
            self.assertEqual((user.hp, foe.hp), (68, expected))
            self.assertIn("curse", foe.volatile_status)

    def test_wild_ghost_can_faint_from_curse_and_damage_cannot_overkill(self):
        state = _make_state(["water"], ["ghost"])
        state.opponent.active.hp = 12
        state.user.active.hp = 10
        _run_turn(state, "splash", "curse")
        self.assertEqual((state.user.active.hp, state.opponent.active.hp), (0, 0))
        self.assertIn("curse", state.user.active.volatile_status)

    def test_blocked_ghost_curse_costs_nothing(self):
        for status in ("fly", "dig", "phantomforce"):
            with self.subTest(status=status):
                state = _make_state(["ghost"], ["water"])
                state.opponent.active.volatile_status.add(status)
                _run_turn(state, "curse", "splash")
                self.assertNotIn("curse", state.opponent.active.volatile_status)
                self.assertEqual(state.user.active.hp, 150)
        state = _make_state(["ghost"], ["water"])
        state.user.active.volatile_status.add(constants.TAUNT)
        _run_turn(state, "curse", "splash")
        self.assertNotIn("curse", state.opponent.active.volatile_status)
        self.assertEqual(state.user.active.hp, 150)

    def test_status_immunity_only_blocks_opposing_curse(self):
        for ability, foe_ability in (
            ("runaway", "goodasgold"),
            ("prankster", "runaway"),
        ):
            with self.subTest(ability=ability, foe_ability=foe_ability):
                state = _make_state(
                    ["normal"],
                    ["dark"],
                    user_ability=ability,
                    opponent_ability=foe_ability,
                )
                _run_turn(state, "curse", "splash")
                user = state.user.active
                self.assertEqual(
                    (user.attack_boost, user.defense_boost, user.speed_boost),
                    (1, 1, -1),
                )
                user.types = ["ghost"]
                _run_turn(state, "curse", "splash")
                self.assertEqual(user.hp, 150)
                self.assertNotIn("curse", state.opponent.active.volatile_status)

    def test_curse_bypasses_substitute_but_magic_guard_prevents_damage(self):
        state = _make_state(["ghost"], ["normal"], opponent_ability="magicguard")
        state.opponent.active.volatile_status.add(constants.SUBSTITUTE)
        _run_turn(state, "curse", "splash")
        self.assertEqual(state.user.active.hp, 75)
        self.assertIn("curse", state.opponent.active.volatile_status)
        self.assertEqual(state.opponent.active.hp, 150)
        state.user.active.ability = "neutralizinggas"
        _run_turn(state, "splash", "splash")
        self.assertEqual(state.opponent.active.hp, 113)
        state.opponent.active.item = "abilityshield"
        _run_turn(state, "splash", "splash")
        self.assertEqual(state.opponent.active.hp, 113)

    def test_curse_cost_and_damage_follow_only_the_acting_branch(self):
        state = _make_state(["ghost"], ["normal"])
        state.user.active.status = constants.PARALYZED
        mutator = StateMutator(state)
        outcomes = get_all_state_instructions(mutator, "curse", "splash")
        observed = set()
        for outcome in outcomes:
            self.assertEqual(
                (state.user.active.hp, state.opponent.active.hp), (150, 150)
            )
            self.assertNotIn("curse", state.opponent.active.volatile_status)
            mutator.apply(outcome.instructions)
            observed.add((state.user.active.hp, state.opponent.active.hp))
            mutator.reverse(outcome.instructions)
        self.assertEqual(observed, {(150, 150), (75, 113)})

    def test_curse_damage_uses_hp_left_after_review_scaled_poison(self):
        for hp, multiplier, expected in (
            (10, 0.5, [5, 5]),
            (40, 0.5, [9, 31]),
            (40, 2, [36, 4]),
            (100, 0.5, [9, 37]),
        ):
            with (
                self.subTest(hp=hp, multiplier=multiplier),
                patch.object(
                    battle_module, "settings_obj", {"battle.review_based_damage": True}
                ),
                patch.object(
                    battle_module,
                    "ankimon_tracker_obj",
                    types.SimpleNamespace(multiplier=multiplier),
                ),
            ):
                player = _battler("gengar", ["ghost"])
                wild = _battler("snorlax", ["normal"], hp, constants.POISON)
                info = bridge.simulate_battle_with_poke_engine(
                    player, wild, "curse", "splash", 1, None
                )[0]
                damage = [
                    action[2]
                    for action in info["instructions"]
                    if action[:2] == [constants.DAMAGE, constants.OPPONENT]
                ]
                self.assertEqual(damage, expected)
                self.assertEqual(wild.hp, hp - sum(expected))

    def test_curse_is_independent_of_review_multiplier_and_ends_with_encounter(self):
        player = _battler("gengar", ["ghost"])
        wild = _battler("duskull", ["ghost"])
        with (
            patch.object(
                battle_module, "settings_obj", {"battle.review_based_damage": True}
            ),
            patch.object(
                battle_module, "ankimon_tracker_obj", types.SimpleNamespace(multiplier=2)
            ),
        ):

            def play(move, previous=None):
                return bridge.simulate_battle_with_poke_engine(
                    player, wild, move, move, int(previous is None), previous
                )[1]

            turn = play("curse")
            self.assertEqual((player.hp, wild.hp), (38, 38))
            play("splash", turn)
            self.assertEqual((player.hp, wild.hp), (1, 1))
            play("splash")
            self.assertEqual((player.hp, wild.hp), (150, 150))

    def test_self_drops_bypass_stat_protection_only_for_curse(self):
        for ability, item in (
            ("clearbody", None),
            ("whitesmoke", None),
            ("fullmetalbody", None),
            ("runaway", "clearamulet"),
        ):
            with self.subTest(ability=ability, item=item):
                state = _make_state(
                    ["rock"], ["water"], user_ability=ability, user_item=item
                )
                _run_turn(state, "curse", "growl")
                user = state.user.active
                self.assertEqual(
                    (user.attack_boost, user.defense_boost, user.speed_boost),
                    (1, 1, -1),
                )
                user.speed_boost = -6
                _run_turn(state, "curse", "splash")
                self.assertEqual(user.speed_boost, -6)

    def test_curse_still_respects_white_herb_and_contrary(self):
        state = _make_state(
            ["water"], ["rock"], opponent_ability="clearbody", opponent_item="whiteherb"
        )
        _run_turn(state, "splash", "curse")
        self.assertEqual(state.opponent.active.speed_boost, 0)
        state = _make_state(
            ["water"],
            ["rock"],
            opponent_ability="contrary",
            opponent_item="clearamulet",
        )
        _run_turn(state, "splash", "curse")
        wild = state.opponent.active
        self.assertEqual(
            (wild.attack_boost, wild.defense_boost, wild.speed_boost), (-1, -1, 1)
        )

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
        _install_curse_compat()
        second = find_state_instructions.update_attacking_move
        _install_curse_compat()
        third = find_state_instructions.update_attacking_move

        self.assertIs(first, second)
        self.assertIs(second, third)
        self.assertTrue(getattr(third, "_ankimon_curse_compat", False))


if __name__ == "__main__":
    unittest.main()
