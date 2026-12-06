"""Deterministic real-engine regressions for OHKO moves, Reversal and Flail (#1030)."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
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

    def simulate_outcome(self, index, *args, **kwargs):
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge

        chances = []

        def choose(outcomes, weights, k):
            self.assertEqual(k, 1)
            chances.extend(weights)
            return [outcomes[index]]

        with patch.object(bridge.random, "choices", choose):
            return self.simulate(*args, **kwargs), chances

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

    def test_smart_battle_selects_a_move_that_can_hit_on_this_rating(self):
        from Ankimon import battle_loop

        self.driver.services.settings.set("battle.smart_battle", True)
        self.main.attacks = ["strength", "fissure"]
        self.enemy.attacks = ["splash"]
        for grade, expected in (
            ("again", "strength"),
            ("hard", "strength"),
            ("good", "fissure"),
            ("easy", "fissure"),
        ):
            with self.subTest(grade=grade):
                self.reset_hp()
                battle_loop._state.mutator_full_reset = 1
                events = self.driver.answer(grade)
                (turn,) = (event for event in events if event["type"] == "battle")
                self.assertEqual(turn["user_move"], expected)

    def test_smart_battle_prefers_rest_to_a_blocked_ohko(self):
        from Ankimon.functions.smart_move_selection import choose_best_move

        self.main.attacks = ["fissure", "explosion", "rest"]
        self.main.hp = self.main.current_hp = self.main.max_hp // 2
        for grade in ("again", "hard", "good", "easy"):
            for fallback in self.main.attacks:
                with self.subTest(grade=grade, fallback=fallback):
                    self.assertEqual(
                        choose_best_move(
                            self.main, self.enemy, fallback=fallback, review_grade=grade
                        ),
                        "rest" if grade in ("again", "hard") else "fissure",
                    )
        self.main.attacks = ["fissure"]
        self.assertEqual(
            choose_best_move(
                self.main, self.enemy, fallback="fissure", review_grade="hard"
            ),
            "fissure",
        )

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
        from Ankimon.poke_engine import constants, damage_calculator
        from Ankimon.poke_engine.data import all_move_json

        state = self.simulate("splash")[1]
        with self.assertRaises(ValueError):
            damage_calculator.calculate_damage(
                state, constants.USER, "fissure", "splash", "invalid-roll"
            )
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
        from Ankimon.functions.smart_move_selection import score_moves

        self.main.stat_stages["accuracy"] = -4
        self.enemy.stat_stages["evasion"] = 3
        self.main.held_item = "blunder-policy"
        for ability, grade in (("Compound Eyes", "good"), ("Hustle", "easy")):
            self.main.ability = ability
            for index, expected_hp in ((0, 0), (1, 300)):
                self.reset_hp()
                (score,) = score_moves(self.main, self.enemy)
                self.assertEqual(score[1], 240)  # 300 HP times an 80% OHKO chance
                result, chances = self.simulate_outcome(index, grade=grade)
                self.assertAlmostEqual(chances[0], 0.8)
                self.assertAlmostEqual(chances[1], 0.2)
                self.assertEqual(self.enemy.current_hp, expected_hp)
                if index == 1:
                    self.assertEqual(
                        result[0]["instructions"], []
                    )  # no Blunder Policy boost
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

    def test_endure_stops_the_strike_for_one_turn(self):
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge

        for hp in (300, 1):
            with self.subTest(hp=hp):
                self.enemy.hp = self.enemy.current_hp = hp
                self.enemy.ability = "Rough Skin"
                self.main.attacks = ["guillotine"]
                info, state, incoming, outgoing, *_ = self.simulate(
                    "guillotine", "endure"
                )
                self.assertIn(
                    ["apply_volatile_status", "opponent", "endure"],
                    info["instructions"],
                )
                self.assertNotIn("endure", state.opponent.active.volatile_status)
                self.assertEqual((outgoing, self.enemy.hp), (hp - 1, 1))
                self.assertGreater(incoming, 0)  # even at 1 HP this was a contact hit
                # Endure shares Protect's consecutive-use rule in the engine.
                self.assertEqual(state.opponent.side_conditions["protect"], 1)
                next_turn = bridge.simulate_battle_with_poke_engine(
                    self.main,
                    self.enemy,
                    "guillotine",
                    "endure" if hp == 1 else "splash",
                    0,
                    state,
                    "good",
                )
                self.assertEqual((next_turn[3], self.enemy.current_hp), (1, 0))

    def test_endure_preserves_misses_and_residual_damage(self):
        self.main.ability = "Guts"
        (_, state, _, damage, *_), chances = self.simulate_outcome(
            1, "fissure", "endure"
        )
        self.assertAlmostEqual(chances[1], 0.2)
        self.assertEqual((damage, state.opponent.active.hp), (0, 300))
        self.assertNotIn("endure", state.opponent.active.volatile_status)
        self.main.ability = "No Guard"
        self.enemy.battle_status = "brn"
        info, _, *_ = self.simulate("fissure", "endure")
        self.assertEqual(
            [i[2] for i in info["instructions"] if i[:2] == ["damage", "opponent"]],
            [299, 1],
        )

    def test_fissure_observes_grounding_from_previous_turn(self):
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
        from Ankimon.functions.smart_move_selection import score_moves

        for setup, species, ability, expected_hit in (
            ("telekinesis", "Vigoroth", "Vital Spirit", False),
            ("smackdown", "Skarmory", "Keen Eye", True),
            ("smackdown", "Flygon", "Levitate", True),
            ("smackdown", "Skarmory", "Sturdy", False),
        ):
            with self.subTest(setup=setup, species=species, ability=ability):
                self.driver.set_enemy(
                    species=species, level=100, moves=["splash"], ability=ability
                )
                self.enemy.volatile_status = set()
                self.main.attacks = [setup, "fissure"]
                self.enemy.hp = self.enemy.current_hp = self.enemy.max_hp = 800
                info, state, *_ = self.simulate(setup)
                self.assertIn(
                    ["apply_volatile_status", "opponent", setup], info["instructions"]
                )
                hp_before = self.enemy.hp
                saved_types = tuple(state.opponent.active.types)
                scores = score_moves(
                    self.main, self.enemy, live_state=state, mutator_full_reset=0
                )
                self.assertEqual(
                    dict((name, value) for name, value, _ in scores)["fissure"],
                    hp_before if expected_hit else 0,
                )
                result = bridge.simulate_battle_with_poke_engine(
                    self.main, self.enemy, "fissure", "splash", 0, state, "good"
                )
                self.assertEqual(self.enemy.hp, 0 if expected_hit else hp_before)
                self.assertEqual(tuple(result[1].opponent.active.types), saved_types)
                self.assertEqual(
                    result[1].opponent.active.ability, state.opponent.active.ability
                )

    def test_identified_ghosts_and_other_ohko_immunities(self):
        from Ankimon.functions.ankimon_hooks_to_poke_engine import (
            simulate_battle_with_poke_engine,
        )
        from Ankimon.poke_engine import constants, damage_calculator

        for setup, species, strike, hits in (
            ("foresight", "Gengar", "horndrill", True),
            ("odorsleuth", "Gengar", "guillotine", True),
            ("splash", "Gengar", "horndrill", False),
            ("foresight", "Drifblim", "fissure", False),
            ("odorsleuth", "Froslass", "sheercold", False),
        ):
            with self.subTest(setup=setup, species=species, strike=strike):
                self.driver.set_enemy(species=species, level=100, moves=["splash"])
                self.enemy.volatile_status = set()
                self.main.attacks = [setup, strike]
                state = self.simulate(setup)[1]
                target = state.opponent.active
                self.assertEqual(
                    "foresight" in target.volatile_status, setup != "splash"
                )
                hp_before = target.hp
                damage = hp_before if hits else 0
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, strike, "splash"
                    ),
                    [damage],
                )
                turn = simulate_battle_with_poke_engine(
                    self.main, self.enemy, strike, "splash", 0, state, "good"
                )
                self.assertEqual(
                    (turn[3], self.enemy.current_hp), (damage, hp_before - damage)
                )

    def test_sturdy_bypass_and_ability_absorption(self):
        self.main.ability, self.enemy.ability = "Mold Breaker", "Sturdy"
        self.enemy.hp = self.enemy.current_hp = self.enemy.max_hp
        (_, state, _, damage, *_), _ = self.simulate_outcome(0)
        self.assertEqual((damage, self.enemy.hp), (self.enemy.max_hp, 0))
        self.assertEqual(state.opponent.active.ability, "sturdy")

        self.reset_hp()
        self.main.ability, self.enemy.ability = "No Guard", "Earth Eater"
        failed = self.simulate(grade="hard")
        self.assertEqual(failed[0]["instructions"], [])
        self.assertEqual(self.enemy.current_hp, 300)
        self.simulate(grade="good")
        self.assertGreater(self.enemy.current_hp, 300)

    def test_scrappy_and_semi_invulnerable_targets(self):
        self.main.ability = "Scrappy"
        self.enemy.type = ["ghost", "flying"]
        self.assertEqual(self.simulate_outcome(0)[0][3], 0)
        self.enemy.type, self.enemy.ability = ["ghost"], "Levitate"
        self.assertEqual(self.simulate_outcome(0)[0][3], 0)
        self.assertEqual(self.simulate_outcome(0, "guillotine")[0][3], 300)

        self.enemy.type, self.enemy.ability = ["normal"], "Vital Spirit"
        for volatile in ("phantomforce", "shadowforce"):
            self.reset_hp()
            self.enemy.volatile_status = {volatile}
            self.assertEqual(self.simulate()[3], 0)
            self.main.ability = "No Guard"
            self.assertEqual(self.simulate()[3], 300)
            self.main.ability = "Scrappy"

    def test_low_hp_substitute_and_infiltrator(self):
        self.enemy.current_hp = self.enemy.hp = 17
        self.enemy.volatile_status = {"substitute"}
        info, state, _, damage, *_ = self.simulate()
        self.assertEqual(damage, 0)
        self.assertEqual(
            info["instructions"], [["remove_volatile_status", "opponent", "substitute"]]
        )
        self.assertNotIn("substitute", state.opponent.active.volatile_status)
        self.enemy.volatile_status = {"substitute"}
        self.main.ability = "Infiltrator"
        (_, state, _, damage, *_), _ = self.simulate_outcome(0)
        self.assertEqual(damage, 17)
        self.assertIn("substitute", state.opponent.active.volatile_status)

    def test_mobile_learning_round_uses_last_pressed_rating(self):
        from Ankimon.functions import mobile_sync

        services = self.driver.services
        services.settings.set("battle.cards_per_round", 2)
        services.settings.set("battle.ignore_learning_cards", True)
        services.db.save_team([{"individual_id": self.main.individual_id}])
        services.db.queue_mobile_battles(
            [
                {"id": i, "cid": i, "time": 1000, "type": 0, "ease": rating}
                for i, rating in enumerate((4, 2, 1, 3), start=1)
            ]
        )
        encounter = self.enemy.to_dict()
        encounter.update(attacks=["splash"], ev_yield={}, battle_status="fighting")
        with (
            patch.dict(sys.modules, aqt=SimpleNamespace(mw=None)),
            patch.object(mobile_sync, "_generate_encounter", return_value=encounter),
        ):
            result = mobile_sync.run_mobile_battles(
                mode="next",
                commit=False,
                db=services.db,
                settings_obj=services.settings,
                tracker=services.tracker,
                trainer_card=services.trainer_card,
                main_pokemon=self.main,
            )
        turns = result["result"]["turns"]
        self.assertEqual([turn["enemy_hp_pct"] for turn in turns], [100, 0])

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
