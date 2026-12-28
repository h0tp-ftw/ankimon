"""Abilities that give a move another type do what the games say (#1549).

Pixilate, Aerilate, Refrigerate, Galvanize, Dragonize and Normalize make the moves
they change 1.2 times as strong, and the holder's same-type bonus comes on top. Every
check drives the real battle engine through the bridge, for the player's Pokémon and
for the wild one. The rules follow Pokémon Showdown's simulator.
"""

import copy
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
# Tier-1 probe even under a Python with Qt installed.
sys.modules["aqt"] = None
sys.modules["PyQt6"] = None

from harness.bootstrap import bootstrap

_PROFILE = tempfile.TemporaryDirectory(prefix="ankimon_move_types_")
bootstrap(_PROFILE.name)

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.battle import Pokemon as BattlePokemon
from Ankimon.poke_engine.config import ShowdownConfig

H = 10000  # max HP: large, so that damage ratios are not lost to rounding
USER, FOE = "user", "opponent"
NEW_TYPES = {
    "pixilate": "fairy",
    "aerilate": "flying",
    "refrigerate": "ice",
    "galvanize": "electric",
    "dragonize": "dragon",
}
# Not one of the types above, and neutral to all of them and to Normal.
OTHER = "psychic"
# Moves that decide their own type. Natural Gift has no power without a berry.
OWN_TYPE = (
    "judgment",
    "multiattack",
    "revelationdance",
    "struggle",
    "technoblast",
    "terrainpulse",
    "weatherball",
)


def mon(ability=None, types=(OTHER,), item=None, speed=100):
    p = bridge.Pokemon.from_state_pokemon_dict(BattlePokemon("mew", 50).to_dict())
    p.types = list(types)
    p.ability = ability
    p.item = item
    p.maxhp = p.hp = H
    p.attack = p.special_attack = 3000
    p.defense = p.special_defense = 100
    p.speed = speed
    return p


def turn(attacker, target, move, side=USER, weather=None, reply="splash"):
    """[(probability, attacker after, target after)] when ``side`` uses ``move``."""
    pair = [bridge.reset_side(copy.deepcopy(p)) for p in (attacker, target)]
    st = bridge._AnkimonEngineState(
        *(pair if side == USER else pair[::-1]), weather, None, False
    )
    st._ankimon_booster_sides = set()
    st._ankimon_bench_items = {}
    moves = (move, reply) if side == USER else (reply, move)
    results = []
    for found in bridge.get_all_state_instructions(
        bridge.StateMutator(copy.deepcopy(st)), *moves
    ):
        after = copy.deepcopy(st)
        bridge.StateMutator(after).apply(found.instructions)
        sides = (after.user.active, after.opponent.active)
        results.append((found.percentage, *(sides if side == USER else sides[::-1])))
    return results


def damage(attacker, target, move, side=USER, weather=None):
    return sum(
        p * (H - t.hp) for p, _, t in turn(attacker, target, move, side, weather)
    )


class MoveTypeAbilities(unittest.TestCase):
    def setUp(self):
        calc = mock.patch.object(ShowdownConfig, "damage_calc_type", "average")
        calc.start()
        self.addCleanup(calc.stop)

    def assertRatio(self, want, got, msg=None):
        self.assertAlmostEqual(got / want, 1.0, delta=0.01, msg=msg)

    def test_the_boost_and_the_same_type_bonus_multiply(self):
        """1.2 times, and 1.8 times for a holder of the new type."""
        for side in (USER, FOE):
            for move in ("bodyslam", "hypervoice"):
                plain = damage(mon(), mon(), move, side)
                for ability, new_type in (*NEW_TYPES.items(), ("normalize", "normal")):
                    with self.subTest(ability=ability, move=move, side=side):
                        other = damage(mon(ability), mon(), move, side)
                        same = damage(mon(ability, (new_type,)), mon(), move, side)
                        self.assertRatio(1.2, other / plain)
                        self.assertRatio(1.8, same / plain)

    def test_a_changed_move_loses_the_bonus_of_its_old_type(self):
        plain = damage(mon(), mon(), "bodyslam")
        for ability in NEW_TYPES:
            with self.subTest(ability=ability):
                got = damage(mon(ability, ("normal",)), mon(), "bodyslam")
                self.assertRatio(1.2, got / plain)

    def test_only_normal_moves_change(self):
        plain = damage(mon(), mon(), "flamethrower")
        for ability in NEW_TYPES:
            with self.subTest(ability=ability):
                self.assertEqual(plain, damage(mon(ability), mon(), "flamethrower"))

    def test_moves_that_decide_their_own_type_stay_as_they_are(self):
        for move in OWN_TYPE:
            plain = damage(mon(), mon(), move)
            self.assertGreater(plain, 0, move)
            for ability in (*NEW_TYPES, "normalize"):
                with self.subTest(ability=ability, move=move):
                    self.assertEqual(plain, damage(mon(ability), mon(), move))
        # In the snow, Weather Ball is an Ice move. Refrigerate adds nothing to it.
        plain = damage(mon(), mon(), "weatherball", weather=constants.SNOW)
        got = damage(mon("refrigerate"), mon(), "weatherball", weather=constants.SNOW)
        self.assertEqual(plain, got)

    def test_hidden_power_is_a_normal_move(self):
        """In the games it always has another type. Normalize still leaves it alone."""
        plain = damage(mon(), mon(), "hiddenpower")
        self.assertEqual(plain, damage(mon("normalize"), mon(), "hiddenpower"))
        for ability, new_type in NEW_TYPES.items():
            with self.subTest(ability=ability):
                got = damage(mon(ability, (new_type,)), mon(), "hiddenpower")
                self.assertRatio(1.8, got / plain)

    def test_normalize_makes_every_move_normal(self):
        """A Normal type gets its bonus for Surf, which a Fire type no longer fears."""
        plain = damage(mon(), mon(), "surf")
        got = damage(mon("normalize", ("normal",)), mon(types=("fire",)), "surf")
        self.assertRatio(1.8, got / plain)

    def test_neutralizing_gas_switches_them_off(self):
        gas = mon("neutralizinggas")
        plain = damage(mon(), mon(), "bodyslam")
        for ability in (*NEW_TYPES, "normalize"):
            with self.subTest(ability=ability):
                self.assertEqual(plain, damage(mon(ability), gas, "bodyslam"))

    def test_normalized_thunder_wave_follows_the_normal_type(self):
        """It reaches a Ground type, and no longer a Ghost type."""
        for ability, target, works in (
            (None, "ground", False),
            (None, "ghost", True),
            ("normalize", "ground", True),
            ("normalize", "ghost", False),
        ):
            for side in (USER, FOE):
                with self.subTest(ability=ability, target=target, side=side):
                    found = turn(
                        mon(ability), mon(types=(target,)), "thunderwave", side
                    )
                    hit = any(t.status == constants.PARALYZED for _, _, t in found)
                    self.assertEqual(works, hit)

    def test_electric_status_moves_work_in_front_of_a_ground_type(self):
        """Only attacks and Thunder Wave stop at a type that they cannot hurt."""

        cases = (
            ("galvanize", "defensecurl", lambda u, t: u.defense_boost == 1),
            ("galvanize", "substitute", lambda u, t: u.hp < H),
            ("galvanize", "growl", lambda u, t: t.attack_boost == -1),
            (None, "charge", lambda u, t: u.special_defense_boost == 1),
            (None, "eerieimpulse", lambda u, t: t.special_attack_boost == -2),
            (None, "magnetrise", lambda u, t: "magnetrise" in u.volatile_status),
        )
        for ability, move, worked in cases:
            for side in (USER, FOE):
                with self.subTest(ability=ability, move=move, side=side):
                    found = turn(mon(ability), mon(types=("ground",)), move, side)
                    self.assertTrue(all(worked(u, t) for _, u, t in found))
        for side in (USER, FOE):
            with self.subTest(ability="galvanize", move="protect", side=side):
                user, target = mon("galvanize", speed=200), mon(types=("ground",))
                found = turn(user, target, "protect", side, reply="tackle")
                self.assertTrue(all(u.hp == H for _, u, _ in found))
            with self.subTest(ability="galvanize", move="painsplit", side=side):
                user = mon("galvanize")
                user.hp = H // 2
                found = turn(user, mon(types=("ground",)), "painsplit", side)
                self.assertEqual(
                    {(H * 3 // 4,) * 2}, {(u.hp, t.hp) for _, u, t in found}
                )

    def test_fixed_damage_goes_by_the_new_type(self):
        """Only an immunity to the type the move has now stops Super Fang and Endeavor."""
        for ability, target, works in (
            (None, "water", True),
            (None, "ghost", False),
            ("refrigerate", "ghost", True),
            ("pixilate", "ghost", True),
            ("aerilate", "ghost", True),
            ("dragonize", "ghost", True),
            ("dragonize", "fairy", False),
            ("dragonize", "steel", True),
            ("galvanize", "ground", False),
            ("normalize", "ghost", False),
        ):
            for move in ("superfang", "endeavor", "ruination", "naturesmadness"):
                if ability != "normalize" and move not in ("superfang", "endeavor"):
                    continue
                for side in (USER, FOE):
                    with self.subTest(
                        ability=ability, target=target, move=move, side=side
                    ):
                        user = mon(ability)
                        user.hp = H // 2
                        found = turn(user, mon(types=(target,)), move, side)
                        left = {t.hp for _, _, t in found}
                        self.assertEqual(works, H // 2 in left)
                        self.assertLessEqual(left, {H, H // 2})
        for move, stopped_by in (
            ("seismictoss", "ghost"),
            ("nightshade", "normal"),
            ("finalgambit", "ghost"),
            ("naturesmadness", None),
            ("ruination", None),
        ):
            for target in ("ghost", "normal", "water"):
                with self.subTest(move=move, target=target):
                    got = damage(mon(), mon(types=(target,)), move)
                    self.assertEqual(target == stopped_by, got == 0)

    def test_electric_attacks_still_stop_at_a_ground_type(self):
        for ability, move in (("galvanize", "bodyslam"), (None, "thunderbolt")):
            with self.subTest(move=move):
                got = damage(mon(ability), mon(types=("ground",)), move)
                self.assertEqual(0, got)


if __name__ == "__main__":
    unittest.main(verbosity=2)
