"""Moves that hit several times, and moves that go by weight, deal what they should.

The engine resolves a multi-hit move as one strike whose power stands for all the
hits. Double Kick, Triple Kick and eleven others had no such rule and dealt the
damage of a single hit. Every check runs a real turn through the bridge.
"""

import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.checks import probe_ability_rules as engine
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.data import all_move_json

#: Every hit rolls its accuracy again: the power these have on average.
AVERAGE = {"tripleaxel": 94, "triplekick": 47, "populationbomb": 105}
#: Always a critical hit, which the engine adds to the power.
CRITS = {"surgingstrikes": 1.5}
MULTI_HIT = {name: move["multihit"] for name, move in all_move_json.items() if move.get("multihit")}


def mon(species="mew", ability=None):
    # No type: neither a same-type bonus nor an effectiveness.
    pokemon = engine.mon(ability=ability, types=["typeless"], speed=200)
    pokemon.id = species
    return pokemon


def power(move, ability=None, user="mew", target="mew"):
    """The power ``move`` hits with, measured against Tackle's 40."""
    unit = engine.damage(mon(), mon(), "tackle") / 40
    dealt = engine.damage(mon(user, ability), mon(target), move) / unit
    accuracy = all_move_json[move]["accuracy"]
    return dealt if move in AVERAGE or accuracy is True else dealt * 100 / accuracy


class Moves(unittest.TestCase):
    def setUp(self):
        calc = mock.patch.object(ShowdownConfig, "damage_calc_type", "average")
        calc.start()
        self.addCleanup(calc.stop)

    def assertPower(self, actual, expected):
        self.assertAlmostEqual(actual, expected, delta=2 + expected * 0.03)

    def test_every_multi_hit_move_deals_all_its_hits(self):
        self.assertGreater(len(MULTI_HIT), 25)
        for move, hits in MULTI_HIT.items():
            if move in ("populationbomb", "twineedle"):
                continue  # One has its own checks; the other's poison adds damage.
            with self.subTest(move=move):
                hits = 3.2 if isinstance(hits, list) else hits
                all_hits = all_move_json[move]["basePower"] * hits * CRITS.get(move, 1)
                self.assertPower(power(move), AVERAGE.get(move, all_hits))

    def test_twineedle_hits_twice(self):
        self.assertGreater(power("twineedle"), 48)

    def test_skill_link_lands_every_hit_once(self):
        for move, hits in MULTI_HIT.items():
            if isinstance(hits, list):
                with self.subTest(move=move):
                    five = 5 * all_move_json[move]["basePower"]
                    self.assertPower(power(move, "skilllink"), five)
        self.assertPower(power("triplekick", "skilllink"), 60)
        self.assertPower(power("doublekick", "skilllink"), 60)

    def test_technician_goes_by_the_power_of_one_hit(self):
        for move in set(MULTI_HIT) - {"twineedle"}:
            with self.subTest(move=move):
                self.assertPower(power(move, "technician"), 1.5 * power(move))
        self.assertPower(power("tackle", "technician"), 60)
        self.assertPower(power("bodyslam", "technician"), power("bodyslam"))

    def test_low_kick_and_grass_knot_go_by_the_targets_weight(self):
        targets = {
            "pikachu": 20,  # 6 kg
            "ivysaur": 40,  # 13 kg
            "pheromosa": 60,  # 25 kg
            "lucario": 80,  # 54 kg
            "charizardmegax": 100,  # 110.5 kg
            "snorlax": 120,  # 460 kg
            "snorlaxgmax": 120,
        }
        for move in ("lowkick", "grassknot"):
            for target, expected in targets.items():
                with self.subTest(move=move, target=target):
                    self.assertPower(power(move, target=target), expected)

    def test_heavy_slam_and_heat_crash_work_for_gigantamax_forms(self):
        for move in ("heavyslam", "heatcrash"):
            for user in ("copperajah", "copperajahgmax"):
                with self.subTest(move=move, user=user):
                    self.assertPower(power(move, user=user, target="pikachu"), 120)
                    self.assertPower(power(move, user=user, target="copperajahgmax"), 40)


if __name__ == "__main__":
    unittest.main()
