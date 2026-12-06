"""Deterministic real-engine regressions for OHKO moves, Reversal and Flail (#1030)."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class FixedDamageMoves(unittest.TestCase):
    def setUp(self):
        self.driver = Driver(
            seed={
                "main": {
                    "species": "Machamp",
                    "level": 100,
                    "ability": "No Guard",
                    "moves": ["fissure"],
                }
            },
            first_encounter=False,
            settings_overrides={
                "battle.cards_per_round": 1,
                "battle.smart_battle": False,
                "battle.automatic_battle": 0,
            },
        )
        self.driver.set_enemy(
            species="Vigoroth", level=50, moves=["tackle"], ability="Vital Spirit"
        )
        self.main = self.driver.services.main_pokemon
        self.enemy = self.driver.services.enemy_pokemon
        self.enemy.max_hp = 350
        self.reset_hp()

    def reset_hp(self):
        self.enemy.hp = self.enemy.current_hp = 300
        self.main.hp = self.main.current_hp = self.main.max_hp

    def simulate(self, player_move="fissure", enemy_move="splash", grade="good"):
        from Ankimon.functions.ankimon_hooks_to_poke_engine import (
            simulate_battle_with_poke_engine,
        )

        return simulate_battle_with_poke_engine(
            self.main,
            self.enemy,
            player_move,
            enemy_move,
            1,
            None,
            grade,
        )

    def test_actual_review_buttons(self):
        from Ankimon import battle_loop

        for enabled in (False, True):
            self.driver.services.settings.set("battle.review_based_damage", enabled)
            for grade in ("again", "hard", "good", "easy"):
                with self.subTest(grade=grade, scaling=enabled):
                    self.reset_hp()
                    self.enemy.level = 100  # the original equal-level report
                    battle_loop._state.mutator_full_reset = 1
                    events = self.driver.answer(grade)
                    self.assertFalse(
                        [e for e in events if e["type"] == "error"], events
                    )
                    (turn,) = [e for e in events if e["type"] == "battle"]
                    failed = grade in ("again", "hard")
                    hp = 300 if failed else 0
                    self.assertEqual(turn["user_move"], "fissure")
                    self.assertEqual(turn["dmg_to_enemy"], 300 - hp)
                    self.assertEqual(
                        (
                            battle_loop._state.new_state.opponent.active.hp,
                            self.enemy.hp,
                            self.enemy.current_hp,
                        ),
                        (hp, hp, hp),
                    )
                    (log,) = [
                        e["message"]
                        for e in events
                        if e["type"] == "tooltip" and "Fissure" in e["message"]
                    ]
                    self.assertIn("used Fissure", log)
                    if failed:
                        self.assertNotIn("fainted", log.lower())
                        self.assertNotIn("one-hit", log.lower())

    def test_fixed_and_ordinary_damage_scaling(self):
        from Ankimon.poke_engine.config import ShowdownConfig

        self.driver.services.settings.set("battle.review_based_damage", True)
        tracker = self.driver.services.tracker
        with patch.object(ShowdownConfig, "damage_calc_type", "average"):
            tracker.multiplier = 1
            raw = self.simulate("tackle")[3]
            self.assertGreater(raw, 4)
            for multiplier in (0.25, 0.5, 1.0):
                tracker.multiplier = multiplier
                self.reset_hp()
                info, state, _, damage, *_ = self.simulate()
                self.assertEqual(info["instructions"], [["damage", "opponent", 300]])
                self.assertEqual(
                    (damage, state.opponent.active.hp, self.enemy.current_hp),
                    (300, 0, 0),
                )
                self.reset_hp()
                self.assertEqual(self.simulate("tackle")[3], int(raw * multiplier))

    def test_each_ohko_uses_the_defenders_remaining_hp(self):
        from Ankimon.poke_engine.data import all_move_json

        moves = [move_id for move_id, move in all_move_json.items() if move.get("ohko")]
        self.assertEqual(
            set(moves), {"fissure", "guillotine", "horndrill", "sheercold"}
        )
        for move in moves:
            with self.subTest(move=move):
                self.main.attacks = [move]
                self.enemy.hp = self.enemy.current_hp = 17
                info, state, *_ = self.simulate(move)
                self.assertEqual(info["instructions"], [["damage", "opponent", 17]])
                self.assertEqual((self.enemy.hp, state.opponent.active.hp), (0, 0))

    def test_failure_effects_and_opponent_turn(self):
        self.main.attacks = ["guillotine"]
        self.enemy.ability = "Rough Skin"
        for grade in ("again", "hard"):
            self.reset_hp()
            info, state, incoming, outgoing, *_ = self.simulate(
                "guillotine", "tackle", grade
            )
            self.assertGreater(incoming, 0)
            self.assertEqual(outgoing, 0)
            self.assertEqual(info["battle_header"]["user"]["move"], "guillotine")
            self.assertTrue(
                all(i[:2] == ["damage", "user"] for i in info["instructions"])
            )
            self.assertEqual(state.user.active.moves, [{"id": "guillotine"}])
            self.assertEqual(len(info["instructions"]), 1)  # no contact damage

        # The same move on both sides distinguishes ownership unambiguously.
        self.main.attacks = self.enemy.attacks = ["fissure"]
        self.enemy.level = 100
        self.reset_hp()
        info, state, *_ = self.simulate("fissure", "fissure", "hard")
        self.assertEqual(info["instructions"], [["damage", "user", self.main.max_hp]])
        self.assertEqual((self.main.current_hp, self.enemy.current_hp), (0, 300))
        # Ankimon's turn simulator represents moves by ID; it tracks no PP.
        self.assertEqual(state.user.active.moves, [{"id": "fissure"}])
        self.assertEqual(state.opponent.active.moves, [{"id": "fissure"}])

    def test_accuracy_immunities_and_protection(self):
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge

        self.main.ability = "Guts"
        self.main.stat_stages["accuracy"] = -4
        self.enemy.stat_stages["evasion"] = 3
        for grade in ("good", "easy"):
            # Select each genuine engine branch and assert its exact weight.
            for index, expected_hp in ((0, 0), (1, 300)):
                self.reset_hp()

                def choose(outcomes, weights, k):
                    self.assertEqual(k, 1)
                    self.assertAlmostEqual(weights[0], 0.80)  # 30 + (100 - 50)
                    self.assertAlmostEqual(weights[1], 0.20)
                    return [outcomes[index]]

                with patch.object(bridge.random, "choices", choose):
                    self.simulate(grade=grade)
                self.assertEqual(self.enemy.current_hp, expected_hp)
        self.main.ability = "No Guard"
        for move, types, ability, item, level, volatile in (
            ("fissure", ["normal"], None, None, 101, set()),
            # Ground is strong against Fire. Flying still makes Charizard immune.
            ("fissure", ["fire", "flying"], None, None, 50, set()),
            ("fissure", ["normal"], "Levitate", None, 50, set()),
            ("fissure", ["normal"], None, "Air Balloon", 50, set()),
            ("horndrill", ["ghost"], None, None, 50, set()),
            ("guillotine", ["normal"], "Sturdy", None, 50, set()),
            ("sheercold", ["ice"], None, None, 50, set()),
            ("fissure", ["normal"], None, None, 50, {"protect"}),
        ):
            with self.subTest(
                move=move,
                types=types,
                ability=ability,
                item=item,
                level=level,
                volatile=volatile,
            ):
                self.reset_hp()
                self.enemy.type, self.enemy.ability, self.enemy.held_item = (
                    types,
                    ability,
                    item,
                )
                self.enemy.level, self.enemy.volatile_status = level, volatile
                self.assertEqual(self.simulate(move)[3], 0)

    def test_sturdy_bypass_and_ability_absorption(self):
        # No Guard on the defender is unnecessary here: select a real hit
        # and verify both fainting and restoration of the bypassed ability.
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge

        self.main.ability, self.enemy.ability = "Mold Breaker", "Sturdy"
        self.enemy.hp = self.enemy.current_hp = self.enemy.max_hp
        with patch.object(
            bridge.random, "choices", side_effect=lambda outcomes, **kw: outcomes[:1]
        ):
            _, state, _, damage, *_ = self.simulate()
        self.assertEqual((damage, self.enemy.hp), (self.enemy.max_hp, 0))
        self.assertEqual(state.opponent.active.ability, "sturdy")

        self.reset_hp()
        self.main.ability, self.enemy.ability = "No Guard", "Earth Eater"
        failed = self.simulate(grade="hard")
        self.assertEqual(failed[0]["instructions"], [])
        self.assertEqual(self.enemy.current_hp, 300)
        self.simulate(grade="good")
        self.assertGreater(self.enemy.current_hp, 300)

    def test_mobile_uses_the_pressed_rating_for_learning_cards(self):
        from Ankimon.functions.mobile_sync import (
            _mobile_review_grade,
            ease_for_multiplier,
        )

        learning = {"ease": 2, "review_type": 0}
        self.assertEqual(ease_for_multiplier(learning, True), 3)
        self.assertEqual(_mobile_review_grade(learning), "hard")

    def test_unrelated_damage_in_the_same_turn(self):
        self.driver.services.settings.set("battle.review_based_damage", True)
        self.driver.services.tracker.multiplier = 0.25
        self.enemy.battle_status = "brn"
        info, _, _, total, *_ = self.simulate(grade="hard")
        self.assertGreater(total, 0)
        self.assertEqual(
            info["instructions"], [["damage", "opponent", int(self.enemy.max_hp / 16)]]
        )

    def test_reversal_and_flail_hp_boundaries(self):
        from Ankimon.poke_engine import damage_calculator
        from Ankimon.poke_engine.constants import USER
        from Ankimon.poke_engine.find_state_instructions import (
            lookup_move,
            update_attacking_move,
        )

        state = self.simulate("splash")[1]
        attacker, defender = state.user.active, state.opponent.active
        attacker.maxhp = 480
        for name in ("reversal", "flail"):
            move = lookup_move(name)
            previous_damage = 0
            for hp, expected in (
                (480, 20),
                (330, 20),
                (329, 40),
                (170, 40),
                (169, 80),
                (100, 80),
                (99, 100),
                (50, 100),
                (49, 150),
                (20, 150),
                (19, 200),
                (1, 200),
            ):
                attacker.hp = hp
                resolved = update_attacking_move(
                    state.user,
                    attacker,
                    defender,
                    move,
                    lookup_move("splash"),
                    True,
                    None,
                    None,
                )
                self.assertEqual(resolved["basePower"], expected)
                (damage,) = damage_calculator.calculate_damage(
                    state, USER, name, "splash"
                )
                self.assertGreaterEqual(damage, previous_damage)
                self.assertGreater(damage, 0)
                previous_damage = damage
            self.assertEqual(move["basePower"], 0)
            self.reset_hp()
            full_hp_damage = self.simulate(name)[3]
            self.reset_hp()
            self.main.current_hp = self.main.hp = 1
            self.assertGreater(self.simulate(name)[3], full_hp_damage)


if __name__ == "__main__":
    for qt in ("aqt", "PyQt6", "PyQt5"):
        sys.modules[qt] = None
    unittest.main()
