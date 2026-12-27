"""Moves that grow stronger on successive turns, and the Rollout / Ice Ball lock-in.

Fury Cutter, Rollout and Ice Ball double with each successive hit, Echoed Voice adds
its base power for each successive turn it is used, and Defense Curl doubles the
rolling moves. None of it may outlive the fight that built it up.
"""

import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver

BIG_HP = 1_000_000


def start(main, enemy, **settings):
    driver = Driver(
        seed={"main": main},
        first_encounter=False,
        settings_overrides={
            "battle.cards_per_round": 1,
            "battle.smart_battle": False,
            "battle.review_based_damage": False,
            **settings,
        },
    )
    driver.set_enemy(enemy)
    from Ankimon.poke_engine.config import ShowdownConfig

    ShowdownConfig.damage_calc_type = "average"
    return driver


def damage_to(outcome, side):
    return sum(i[2] for i in outcome.instructions if i[:2] == ("damage", side))


class Connects:
    """Make every strike land, or miss, whatever its accuracy."""

    def __init__(self):
        self.hit = True
        self.original = random.choices

    def __call__(self, outcomes, weights=None, *, k=1, **kwargs):
        if not outcomes or not hasattr(outcomes[0], "percentage"):
            return self.original(outcomes, weights=weights, k=k, **kwargs)

        def total(outcome):
            return damage_to(outcome, "user") + damage_to(outcome, "opponent")

        return [max(outcomes, key=total) if self.hit else min(outcomes, key=total)]


class RampingPower(unittest.TestCase):
    """Power turn by turn, on a battle state whose target never runs out of HP."""

    def setUp(self):
        self.driver = start(
            {"species": "Snorlax", "level": 100, "moves": ["Tackle"]},
            {"species": "Blissey", "level": 100, "moves": ["splash"]},
        )
        from Ankimon import poke_engine_hooks as bridge

        self.bridge = bridge
        self.main = self.driver.services.main_pokemon
        self.enemy = self.driver.services.enemy_pokemon
        self.connects = Connects()
        patcher = patch.object(random, "choices", self.connects)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.new_fight()

    def new_fight(self):
        self.state = self.bridge.prepare_battle_state(self.main, self.enemy, None, 1)
        self.reset = 0
        self.state.opponent.active.attack = (
            400  # enough for doubling to outweigh rounding
        )
        self.heal()

    def heal(self):
        for side in (self.state.user, self.state.opponent):
            side.active.hp = side.active.maxhp = BIG_HP

    def turn(self, move="splash", enemy_move="splash", hit=True):
        """Play one turn; returns (damage to enemy, damage to player)."""
        self.connects.hit = hit
        results = self.bridge.simulate_battle_with_poke_engine(
            self.main, self.enemy, move, enemy_move, self.reset, self.state
        )
        self.state, self.reset = results[1], results[4]
        for instruction in results[0]["instructions"]:
            self.assertFalse(str(instruction[0]).startswith("_ankimon"), instruction)
        self.heal()
        return results[3], results[2]

    def assert_powers(self, damages, multipliers):
        self.assertGreater(damages[0], 0)
        self.assertEqual(len(damages), len(multipliers))
        for damage, multiplier in zip(damages, multipliers):
            self.assertAlmostEqual(
                damage / damages[0],
                multiplier,
                delta=0.06 * multiplier,
                msg=str(damages),
            )

    def test_fury_cutter_doubles_twice_then_holds(self):
        self.assert_powers(
            [self.turn("furycutter")[0] for _ in range(5)], [1, 2, 4, 4, 4]
        )

    def test_rolling_moves_double_for_five_hits_then_start_over(self):
        for move in ("rollout", "iceball"):
            with self.subTest(move):
                self.new_fight()
                self.assert_powers(
                    [self.turn(move)[0] for _ in range(6)], [1, 2, 4, 8, 16, 1]
                )

    def test_echoed_voice_adds_its_power_up_to_five_times(self):
        self.assert_powers(
            [self.turn("echoedvoice")[0] for _ in range(6)], [1, 2, 3, 4, 5, 5]
        )

    def test_an_ordinary_move_never_changes(self):
        self.assert_powers([self.turn("tackle")[0] for _ in range(3)], [1, 1, 1])

    def test_a_miss_restarts_moves_that_count_hits(self):
        for move in ("furycutter", "rollout", "iceball"):
            with self.subTest(move):
                self.new_fight()
                damages = [self.turn(move)[0], self.turn(move)[0]]
                self.assertEqual(self.turn(move, hit=False)[0], 0)
                damages.append(self.turn(move)[0])
                self.assert_powers(damages, [1, 2, 1])

    def test_protect_restarts_fury_cutter(self):
        first = self.turn("furycutter")[0]
        self.assertEqual(self.turn("furycutter", "protect")[0], 0)
        self.assert_powers([first, self.turn("furycutter")[0]], [1, 1])

    def test_echoed_voice_keeps_building_through_protect(self):
        first = self.turn("echoedvoice")[0]
        self.assertEqual(self.turn("echoedvoice", "protect")[0], 0)
        self.assert_powers([first, self.turn("echoedvoice")[0]], [1, 3])

    def test_another_move_restarts_every_ramp(self):
        for move in ("furycutter", "rollout", "iceball", "echoedvoice"):
            with self.subTest(move):
                self.new_fight()
                first = self.turn(move)[0]
                self.turn("tackle")
                self.assert_powers([first, self.turn(move)[0]], [1, 1])

    def test_successive_uses_are_counted_per_move(self):
        # Fury Cutter, Fury Cutter, Rollout: that Rollout is a first use, not a third.
        moves = ("furycutter", "rollout", "iceball", "echoedvoice")
        for built_up in moves:
            for move in moves:
                if move == built_up:
                    continue
                with self.subTest(f"{built_up}, {built_up}, {move}"):
                    self.new_fight()
                    fresh = self.turn(move)[0]
                    self.new_fight()
                    ramp = [self.turn(built_up)[0] for _ in range(2)]
                    self.assert_powers(ramp, [1, 2])
                    self.assert_powers([fresh, self.turn(move)[0]], [1, 1])
                    # The new move then builds up from its own first use.
                    self.assert_powers([fresh, self.turn(move)[0]], [1, 2])

    def test_defense_curl_doubles_rolling_moves_only(self):
        for move, bonus in (("rollout", 2), ("iceball", 2), ("furycutter", 1)):
            with self.subTest(move):
                self.new_fight()
                plain = self.turn(move)[0]
                self.new_fight()
                self.turn("defensecurl")
                self.assert_powers([plain, self.turn(move)[0]], [1, bonus])

    def test_the_wild_pokemon_ramps_too(self):
        damages = [self.turn("splash", "furycutter")[1] for _ in range(4)]
        self.assert_powers(damages, [1, 2, 4, 4])

    def test_each_side_counts_its_own_hits(self):
        self.turn("furycutter")
        both = [self.turn("furycutter", "furycutter") for _ in range(2)]
        self.assert_powers([both[0][0], both[1][0]], [1, 2])
        self.assert_powers([both[0][1], both[1][1]], [1, 2])

    def test_echoed_voice_is_shared_by_both_sides(self):
        fresh = self.turn("echoedvoice")[0]
        self.new_fight()
        self.turn("splash", "echoedvoice")
        self.assert_powers([fresh, self.turn("echoedvoice")[0]], [1, 2])

    def test_a_companion_switch_restarts_the_count(self):
        first = self.turn("furycutter")[0]
        self.turn("furycutter")
        self.reset = self.bridge.COMPANION_SWITCH
        self.assert_powers([first, self.turn("furycutter")[0]], [1, 1])

    def test_a_knockout_clears_every_counter_at_once(self):
        fresh = self.turn("furycutter", "furycutter")
        self.state.opponent.active.hp = 1
        results = self.bridge.simulate_battle_with_poke_engine(
            self.main, self.enemy, "furycutter", "splash", 0, self.state
        )
        self.state = results[1]
        self.assertEqual(self.state.opponent.active.hp, 0)
        self.heal()
        after = self.turn("furycutter", "furycutter")
        self.assert_powers([fresh[0], after[0]], [1, 1])
        self.assert_powers([fresh[1], after[1]], [1, 1])

    def test_defense_curl_does_not_reach_the_next_fight(self):
        # Mobile bulk sync reuses the companion with no previous engine state.
        self.turn("rollout")
        self.new_fight()
        plain = self.turn("rollout")[0]
        self.turn("defensecurl")
        self.assertIn("defensecurl", self.main.volatile_status)
        self.new_fight()
        self.assert_powers([plain, self.turn("rollout")[0]], [1, 1])

    def test_smart_battle_scores_the_built_up_power(self):
        from Ankimon.functions.smart_move_selection import score_moves

        def score():
            return score_moves(
                self.main, self.enemy, live_state=self.state, mutator_full_reset=0
            )[0][1]

        self.main.attacks = ["furycutter"]
        fresh = score()
        self.turn("furycutter")
        self.assert_powers([fresh, score()], [1, 2])


class RollingLockIn(unittest.TestCase):
    """The lock-in, through the real review loop."""

    def setUp(self):
        self.connects = Connects()
        patcher = patch.object(random, "choices", self.connects)
        patcher.start()
        self.addCleanup(patcher.stop)

    def review(self, grade="good"):
        events = self.driver.answer(grade)
        self.assertFalse([e for e in events if e["type"] == "error"], events)
        (turn,) = [e for e in events if e["type"] == "battle"]
        return turn

    def play(self, pick, grade="good"):
        self.driver.set_move(pick)
        return self.review(grade)["user_move"].lower()

    def start_rolling(self, move="rollout", enemy=None):
        self.driver = start(
            {"species": "Snorlax", "level": 5, "moves": [move, "tackle"]},
            enemy or {"species": "Blissey", "level": 100, "moves": ["splash"]},
            **{"controls.allow_to_choose_moves": True},
        )
        self.assertEqual(self.play(move), move)

    def test_the_player_is_locked_in_for_five_turns(self):
        for move in ("rollout", "iceball"):
            with self.subTest(move):
                self.start_rolling(move)
                self.assertEqual([self.play("tackle") for _ in range(4)], [move] * 4)
                self.assertEqual(self.play("tackle"), "tackle")

    def start_copying(self, move):
        # Good answers leave the opponent idle. Only the copied attack can
        # advance the streak, and the player knows only Me First and Tackle.
        self.driver = start(
            {"species": "Lucario", "level": 50, "moves": ["mefirst", "tackle"]},
            {"species": "Snorlax", "level": 100, "moves": [move]},
            **{"controls.allow_to_choose_moves": True},
        )

    def test_me_first_builds_power_on_successive_copies(self):
        for move in ("echoedvoice", "furycutter"):
            with self.subTest(move):
                self.start_copying(move)
                damage = []
                for _ in range(2):
                    self.driver.set_move("mefirst")
                    turn = self.review()
                    self.assertEqual(turn["user_move"], "mefirst")
                    self.assertEqual(turn["enemy_move"], "splash")
                    damage.append(turn["dmg_to_enemy"])
                self.assertGreater(damage[0], 0)
                self.assertGreater(damage[1], damage[0])

    def test_me_first_forces_four_follow_up_rolls(self):
        for move in ("rollout", "iceball"):
            with self.subTest(move):
                self.start_copying(move)
                self.assertEqual(self.play("mefirst"), "mefirst")
                self.assertEqual([self.play("tackle") for _ in range(4)], [move] * 4)
                self.assertEqual(self.play("tackle"), "tackle")

    def test_forgetting_me_first_releases_a_copied_roll(self):
        self.start_copying("rollout")
        self.play("mefirst")
        self.assertEqual(self.play("tackle"), "rollout")
        self.driver.services.main_pokemon.attacks = ["tackle"]
        self.assertEqual(self.play("tackle"), "tackle")

    def test_fury_cutter_does_not_lock(self):
        self.start_rolling("furycutter")
        self.assertEqual(self.play("tackle"), "tackle")

    def test_a_miss_ends_the_lock(self):
        self.start_rolling()
        self.connects.hit = False
        self.assertEqual(self.play("tackle"), "rollout")
        self.assertEqual(self.play("tackle"), "tackle")

    def test_a_forgotten_move_is_not_forced(self):
        self.start_rolling()
        self.driver.services.main_pokemon.attacks = ["tackle"]
        self.assertEqual(self.play("tackle"), "tackle")

    def test_the_lock_ends_when_the_enemy_faints(self):
        from Ankimon import battle_loop

        # 0 leaves the catch/defeat choice to the player; 2 defeats automatically.
        for automatic in (0, 2):
            with self.subTest(automatic_battle=automatic):
                self.start_rolling()
                self.driver.set_setting("battle.automatic_battle", automatic)
                fight = battle_loop._state.new_state
                self.assertEqual(fight.user.hit_streak, ("rollout", 1))
                fight.opponent.active.hp = 1
                self.assertEqual(self.play("tackle"), "rollout")
                if automatic == 0:
                    self.assertEqual(self.driver.services.enemy_pokemon.hp, 0)
                    self.assertEqual(
                        battle_loop._state.new_state.user.hit_streak, (None, 0)
                    )
                    self.driver.defeat()
                # The next wild Pokémon is the game's own, met without any reset here.
                self.assertGreater(self.driver.services.enemy_pokemon.hp, 0)
                self.driver.services.main_pokemon.attacks = ["rollout", "tackle"]
                self.assertEqual(self.play("tackle"), "tackle")

    def test_the_wild_pokemon_rolls_on_until_a_correct_answer(self):
        self.driver = start(
            {"species": "Blissey", "level": 100, "moves": ["splash"]},
            {"species": "Geodude", "level": 5, "moves": ["rollout", "tackle"]},
        )
        original, pick = random.choice, "rollout"

        def choose(options):
            return pick if "rollout" in options else original(options)

        with patch.object(random, "choice", choose):
            self.review("again")  # the session's first review carries multiplier 1
            first = self.review("again")
            self.assertEqual(first["enemy_move"], "rollout")
            pick = "tackle"
            second = self.review("again")
            self.assertEqual(second["enemy_move"], "rollout")
            self.assertGreater(second["dmg_to_user"], first["dmg_to_user"])
            # A correct answer still spares the player, and breaks the roll.
            spared = self.review("good")
            self.assertEqual(
                (spared["enemy_move"], spared["dmg_to_user"]), ("splash", 0)
            )
            self.assertEqual(self.review("again")["enemy_move"], "tackle")


class MobileLockIn(unittest.TestCase):
    """Mobile's wild Pokémon attack every turn, so a correct answer only ends a roll."""

    def setUp(self):
        self.driver = start(
            {"species": "Snorlax", "level": 50, "moves": ["rollout", "tackle"]},
            {"species": "Blissey", "level": 100, "moves": ["rollout", "tackle"]},
        )
        from Ankimon import poke_engine_hooks as bridge
        from Ankimon.functions.mobile_sync import _mobile_turn_moves

        self.select = _mobile_turn_moves
        self.main = self.driver.services.main_pokemon
        self.enemy = self.driver.services.enemy_pokemon
        self.bridge = bridge
        self.state, self.reset = None, 1
        self.play("rollout", "rollout")

    def play(self, move, enemy_move):
        with patch.object(random, "choices", Connects()):
            results = self.bridge.simulate_battle_with_poke_engine(
                self.main, self.enemy, move, enemy_move, self.reset, self.state
            )
        self.state, self.reset = results[1], results[4]
        return results[2]

    def moves(self, multiplier, pick="tackle"):
        with patch.object(random, "choice", lambda options: pick):
            return self.select(
                self.main, self.enemy, self.state, self.reset, multiplier
            )

    def test_both_sides_stay_locked_on_a_wrong_answer(self):
        self.assertEqual(self.moves(0.5), ("rollout", "rollout"))

    def test_me_first_locks_the_player_when_copying_a_real_attack(self):
        # Use the faster battler as the companion so Me First goes first.
        self.main, self.enemy = self.enemy, self.main
        self.main.attacks = ["mefirst", "tackle"]
        self.state, self.reset = None, 1
        self.play("mefirst", "rollout")
        self.assertEqual(self.moves(0.5), ("rollout", "rollout"))
        self.assertEqual(self.moves(1.0), ("rollout", "tackle"))

    def test_a_correct_answer_releases_only_the_wild_pokemon(self):
        self.assertEqual(self.moves(1.0), ("rollout", "tackle"))

    def test_a_correct_answer_restarts_a_roll_picked_again(self):
        first = self.state.opponent.hit_streak
        self.assertEqual(first, ("rollout", 1))
        self.assertEqual(self.moves(1.0, pick="rollout"), ("rollout", "rollout"))
        self.play("splash", "rollout")
        self.assertEqual(self.state.opponent.hit_streak, ("rollout", 1))

    def test_a_new_fight_locks_nobody(self):
        self.state, self.reset = None, 1
        self.assertEqual(self.moves(0.5), ("tackle", "tackle"))

    def test_a_correct_answer_does_not_interrupt_a_two_turn_move(self):
        self.enemy.attacks = ["dig", "tackle"]
        self.play("splash", "dig")
        self.assertEqual(self.moves(1.0)[1], "dig")


if __name__ == "__main__":
    unittest.main()
