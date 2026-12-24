"""Compare Smart Battle's choices with review-scaled strikes and Substitute."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class SmartDamageScoring(unittest.TestCase):
    def setUp(self):
        self.driver = Driver(
            seed={
                "main": {
                    "species": "Machamp",
                    "level": 100,
                    "ability": "No Guard",
                    "moves": ["strength", "fissure"],
                }
            },
            settings_overrides={
                "battle.cards_per_round": 2,
                "battle.smart_battle": True,
                "battle.review_based_damage": True,
                "battle.automatic_battle": 0,
            },
            first_encounter=False,
        )
        self.driver.set_enemy(species="Vigoroth", level=100, moves=["splash"])
        self.main = self.driver.services.main_pokemon
        self.enemy = self.driver.services.enemy_pokemon

    def mixed_round(self, scaling):
        from Ankimon.functions.smart_move_selection import score_moves
        from Ankimon.poke_engine.config import ShowdownConfig

        self.driver.services.settings.set("battle.review_based_damage", scaling)
        with patch.object(ShowdownConfig, "damage_calc_type", "average"):
            raw_strength = score_moves(self.main, self.enemy)[0][1]
            # Strength knocks out the target at full power but not at half power.
            hp = int(raw_strength * 0.75)
            self.enemy.hp = self.enemy.current_hp = hp
            self.driver.answer("again")
            events = self.driver.answer("good")
            (turn,) = [e for e in events if e["type"] == "battle"]
        self.assertEqual(self.driver.services.tracker.multiplier, 0.5)
        self.assertEqual(turn["dmg_to_enemy"], hp)
        return turn["user_move"]

    def test_good_after_again_uses_actual_grade_and_scaled_damage(self):
        self.assertEqual(self.mixed_round(True), "fissure")

    def test_unscaled_round_keeps_the_stronger_strike_for_tied_knockouts(self):
        self.assertEqual(self.mixed_round(False), "strength")

    def test_substitute_scores_direct_damage_and_prefers_a_break_to_splash(self):
        from Ankimon.functions.smart_move_selection import choose_best_move, score_moves

        self.enemy.volatile_status = {"substitute"}
        # This is below the threshold for breaking the Substitute.
        self.enemy.hp = self.enemy.current_hp = 17
        self.main.attacks = ["fissure", "tackle", "round"]
        scores = {name: score for name, score, _ in score_moves(self.main, self.enemy)}
        self.assertEqual(scores, {"fissure": 0, "tackle": 0, "round": 17})
        self.assertEqual(
            choose_best_move(self.main, self.enemy, fallback="fissure"), "round"
        )

        self.main.attacks = ["splash", "fissure"]
        self.assertEqual(
            choose_best_move(self.main, self.enemy, fallback="splash"), "fissure"
        )
        self.assertEqual(
            choose_best_move(
                self.main, self.enemy, fallback="fissure", review_grade="hard"
            ),
            "splash",
        )
        self.main.ability = "Infiltrator"
        self.enemy.level = 30  # Fissure hits with certainty without No Guard.
        self.assertEqual(score_moves(self.main, self.enemy)[1][1], 17)

    def test_sturdy_and_endure_match_the_direct_hit(self):
        from Ankimon.poke_engine_hooks import (
            simulate_battle_with_poke_engine,
        )
        from Ankimon.functions.smart_move_selection import choose_best_move, score_moves

        self.main.attacks = ["closecombat", "fissure"]
        self.main.ability = "Mold Breaker"
        self.enemy.level = 20
        self.enemy.max_hp = 50
        self.enemy.ability = "Sturdy"
        for endure, expected in [(False, [50, 50]), (True, [49, 49])]:
            with self.subTest(endure=endure):
                self.enemy.hp = self.enemy.current_hp = 50
                self.enemy.volatile_status = {"endure"} if endure else set()
                self.assertEqual(
                    [score for _, score, _ in score_moves(self.main, self.enemy)],
                    expected,
                )
                if not endure:
                    # Both knock the holder out: the stronger strike is chosen.
                    self.assertEqual(choose_best_move(self.main, self.enemy), "closecombat")
                for move, damage in zip(self.main.attacks, expected):
                    self.enemy.hp = self.enemy.current_hp = 50
                    self.enemy.volatile_status = {"endure"} if endure else set()
                    result = simulate_battle_with_poke_engine(
                        self.main, self.enemy, move, "splash", 1, None, "good"
                    )
                    self.assertEqual(result[3], damage)


if __name__ == "__main__":
    for qt in ("aqt", "PyQt6", "PyQt5"):
        sys.modules[qt] = None
    unittest.main()
