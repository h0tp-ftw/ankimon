"""Exercise ordinary direct hits through Endure in the real engine (#1094)."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class EndureDamage(unittest.TestCase):
    def setUp(self):
        driver = Driver(
            seed={"main": {"species": "Machamp", "level": 100}},
            first_encounter=False,
        )
        driver.set_enemy(species="Vigoroth", level=100)
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
        from Ankimon.poke_engine.config import ShowdownConfig
        from Ankimon.poke_engine.find_state_instructions import (
            get_all_state_instructions,
        )

        self.bridge = bridge
        self.get_all_state_instructions = get_all_state_instructions
        self.services = driver.services
        self.state = bridge.State(
            bridge.reset_side(driver.services.main_pokemon.to_poke_engine_Pokemon()),
            bridge.reset_side(driver.services.enemy_pokemon.to_poke_engine_Pokemon()),
            None,
            None,
            False,
        )
        self.atk = self.state.user.active
        self.atk.hp = 75
        self.atk.ability = "beastboost"
        self.defender = self.state.opponent.active
        self.defender.hp = 10
        self.mutator = bridge.StateMutator(self.state)
        calc = patch.object(ShowdownConfig, "damage_calc_type", "average")
        calc.start()
        self.addCleanup(calc.stop)

    def turns(self, attack):
        return self.get_all_state_instructions(self.mutator, attack, "endure")

    def test_scaled_hits_and_damage_dependent_effects(self):
        self.mutator.review_based_damage_multiplier = 2
        for attack, effect, stages in (
            ("drainpunch", "heal", 4),  # half of 9 HP
            ("doubleedge", "damage", 3),  # one third of 9 HP
        ):
            with self.subTest(attack=attack):
                (outcome,) = self.turns(attack)
                self.assertIn(("damage", "opponent", 9), outcome.instructions)
                self.assertIn((effect, "user", stages), outcome.instructions)
                self.assertFalse(any(i[0] == "boost" for i in outcome.instructions))
        self.mutator.review_based_damage_multiplier = 0
        (outcome,) = self.turns("strength")
        self.assertIn(("damage", "opponent", 1), outcome.instructions)

    def test_full_health_sturdy_and_residual_damage(self):
        self.defender.hp = self.defender.maxhp = 10
        self.defender.ability = "sturdy"
        (outcome,) = self.turns("strength")
        self.assertIn(("damage", "opponent", 9), outcome.instructions)
        self.defender.ability = "pressure"
        self.defender.maxhp = 300
        self.defender.status = "brn"
        (outcome,) = self.turns("strength")
        self.assertEqual(
            [i[2] for i in outcome.instructions if i[:2] == ("damage", "opponent")],
            [9, 1],
        )

    def test_one_hp_keeps_hit_miss_and_after_move_effects(self):
        self.defender.hp = 1
        self.defender.ability = "roughskin"
        self.defender.item = "leftovers"
        self.atk.item = "blunderpolicy"
        for outcome in self.turns("megakick"):
            self.assertFalse(
                any(i[:2] == ("damage", "opponent") for i in outcome.instructions)
            )
            boosts = [i for i in outcome.instructions if i[0] == "boost"]
            if boosts:
                self.assertEqual(boosts, [("boost", "user", "speed", 2)])
                self.assertAlmostEqual(outcome.percentage, 0.25)
            else:
                self.assertAlmostEqual(outcome.percentage, 0.75)
                self.assertTrue(
                    any(
                        i[:2] == ("heal", "user") and i[2] < 0
                        for i in outcome.instructions
                    )
                )
        (outcome,) = self.turns("knockoff")
        self.assertIn(
            ("change_item", "opponent", None, "leftovers"), outcome.instructions
        )

    def test_substitute_absorbs_strike_and_sound_bypasses(self):
        self.defender.hp = 1
        self.defender.volatile_status.add("substitute")
        (outcome,) = self.turns("closecombat")
        self.assertIn(
            ("remove_volatile_status", "opponent", "substitute"), outcome.instructions
        )
        (outcome,) = self.turns("round")
        self.assertNotIn(
            ("remove_volatile_status", "opponent", "substitute"), outcome.instructions
        )
        self.assertFalse(
            any(i[:2] == ("damage", "opponent") for i in outcome.instructions)
        )

    def test_delayed_future_sight_uses_endure_at_impact(self):
        for attack in ("futuresight", "splash"):
            (outcome,) = self.get_all_state_instructions(
                self.mutator, attack, "splash"
            )
            self.mutator.apply(outcome.instructions)
        self.assertEqual(self.state.user.future_sight[0], 1)
        for multiplier, status, expected_hits in (
            (2.0, None, [9]),
            (0.0, None, [1]),
            (2.0, "brn", [9, 1]),
        ):
            with self.subTest(multiplier=multiplier, status=status):
                self.mutator = self.bridge.StateMutator(self.state)
                self.mutator.review_based_damage_multiplier = multiplier
                self.defender.status = status
                (outcome,) = self.turns("splash")
                self.assertEqual(
                    [
                        i[2]
                        for i in outcome.instructions
                        if i[:2] == ("damage", "opponent")
                    ],
                    expected_hits,
                )
                self.assertTrue(self.mutator.review_based_damage_multiplier_applied)

    def test_lethal_future_sight_prevents_leftovers_recovery(self):
        from Ankimon.poke_engine.damage_calculator import calculate_futuresight_damage

        self.mutator.review_based_damage_multiplier = 0.5
        self.state.user.future_sight = (1, self.atk.id)
        (raw_damage,) = calculate_futuresight_damage(self.state, "user", self.atk.id)
        # One point of overkill previously left negative HP, allowing recovery.
        self.defender.hp = raw_damage // 2 - 1
        self.defender.item = "leftovers"
        (outcome,) = self.get_all_state_instructions(
            self.mutator, "splash", "splash"
        )
        self.assertIn(("damage", "opponent", self.defender.hp), outcome.instructions)
        self.mutator.apply(outcome.instructions)
        self.assertEqual(self.defender.hp, 0)

    def test_paralyzed_endure_scales_both_future_sight_branches(self):
        self.services.settings.set("battle.review_based_damage", True)
        simulate = self.bridge.simulate_battle_with_poke_engine
        player, enemy = self.services.main_pokemon, self.services.enemy_pokemon
        original = simulate(player, enemy, "splash", "splash", 1)[1]
        original.user.future_sight = (1, original.user.active.id)
        original.opponent.active.status = "par"
        original.opponent.active.hp = 120

        def play(attack, defense, protected):
            def choose(outcomes, weights, k):
                guard = ("apply_volatile_status", "opponent", "endure")
                return [
                    next(o for o in outcomes if (guard in o.instructions) == protected)
                ]

            with patch.object(self.bridge.random, "choices", choose):
                result = simulate(player, enemy, attack, defense, 0, deepcopy(original))
                return result[1].opponent.active.hp

        for multiplier in (0.5, 2.0):
            self.services.tracker.multiplier = multiplier
            for attack in ("strength", "splash"):
                with self.subTest(multiplier=multiplier, attack=attack):
                    control = play(attack, "splash", False)
                    self.assertEqual(play(attack, "endure", False), control)
                    self.assertEqual(play(attack, "endure", True), max(1, control))


if __name__ == "__main__":
    for qt in ("aqt", "PyQt5", "PyQt6"):
        sys.modules[qt] = None
    unittest.main()
