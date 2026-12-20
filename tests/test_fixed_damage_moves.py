"""Fixed-damage move regression tests for Dragon Rage and Sonic Boom (#357)."""

import sys
import types
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

for _pkg in ("Ankimon", "Ankimon.functions"):
    if _pkg not in sys.modules:
        _mod = types.ModuleType(_pkg)
        _mod.__path__ = [str(_SRC / _pkg.replace(".", "/"))]
        _mod.__package__ = _pkg
        sys.modules[_pkg] = _mod

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.functions import smart_move_selection
from Ankimon.poke_engine import constants, damage_calculator, find_state_instructions
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon
from Ankimon.poke_engine.objects import Side, State, StateMutator


def _engine_pokemon(
    name,
    *,
    level=10,
    types=("normal",),
    ability="runaway",
    hp=150,
    special_attack=20,
    special_defense=200,
    speed=100,
):
    return EnginePokemon(
        identifier=name,
        level=level,
        types=list(types),
        hp=hp,
        maxhp=hp,
        ability=ability,
        item=None,
        attack=50,
        defense=50,
        special_attack=special_attack,
        special_defense=special_defense,
        speed=speed,
        status=None,
    )


def _state(attacker, defender):
    return State(
        user=Side(
            active=attacker,
            reserve={},
            wish=(0, 0),
            side_conditions=defaultdict(lambda: 0),
            future_sight=(0, 0),
        ),
        opponent=Side(
            active=defender,
            reserve={},
            wish=(0, 0),
            side_conditions=defaultdict(lambda: 0),
            future_sight=(0, 0),
        ),
        weather=None,
        field=None,
        trick_room=False,
    )


def _damage_values_against_opponent(state, user_move, opponent_move="splash"):
    mutator = StateMutator(state)
    branches = find_state_instructions.get_all_state_instructions(
        mutator, user_move, opponent_move
    )
    damages = set()
    for branch in branches:
        for instr in branch.instructions:
            if (
                instr[0] == constants.MUTATOR_DAMAGE
                and instr[1] == constants.OPPONENT
            ):
                damages.add(instr[2])
    return damages


class TestFixedDamageMoves(unittest.TestCase):
    def test_dragon_rage_deals_40_to_non_fairy_defender(self):
        attacker = _engine_pokemon("charmander", level=10, types=("fire",))
        for def_types in (("normal",), ("steel",), ("dragon",)):
            with self.subTest(defender_types=def_types):
                defender = _engine_pokemon("target", level=80, types=def_types)
                state = _state(attacker, defender)
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "dragonrage", "splash"
                    ),
                    [40],
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "dragonrage"),
                    {40},
                )

    def test_dragon_rage_deals_no_damage_to_fairy_defender(self):
        attacker = _engine_pokemon("charmander", level=50, types=("dragon",))
        for def_types in (("fairy",), ("water", "fairy"), ("Fairy",)):
            with self.subTest(defender_types=def_types):
                defender = _engine_pokemon("clefairy", level=50, types=def_types)
                state = _state(attacker, defender)
                self.assertIsNone(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "dragonrage", "splash"
                    )
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "dragonrage"),
                    set(),
                )

    def test_sonic_boom_deals_20_to_non_ghost_defender(self):
        attacker = _engine_pokemon("magnemite", level=10, types=("electric", "steel"))
        for def_types in (("normal",), ("rock",), ("steel",)):
            with self.subTest(defender_types=def_types):
                defender = _engine_pokemon("target", level=80, types=def_types)
                state = _state(attacker, defender)
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    ),
                    [20],
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "sonicboom"),
                    {20},
                )

    def test_sonic_boom_deals_no_damage_to_ghost_defender(self):
        attacker = _engine_pokemon("magnemite", level=50, types=("normal",))
        for def_types in (("ghost",), ("ghost", "poison"), ("Ghost",)):
            with self.subTest(defender_types=def_types):
                defender = _engine_pokemon("gengar", level=50, types=def_types)
                state = _state(attacker, defender)
                self.assertIsNone(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    )
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "sonicboom"),
                    set(),
                )

    def test_sonic_boom_hits_ghost_with_scrappy_or_mindseye(self):
        for ability in ("scrappy", "mindseye"):
            with self.subTest(ability=ability):
                attacker = _engine_pokemon(
                    "attacker", level=50, types=("normal",), ability=ability
                )
                defender = _engine_pokemon("gengar", level=50, types=("ghost",))
                state = _state(attacker, defender)
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    ),
                    [20],
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "sonicboom"),
                    {20},
                )

    def test_install_fixed_damage_moves_is_idempotent(self):
        bridge._install_fixed_damage_moves()
        dragon_rage_fn = damage_calculator.SPECIAL_LOGIC_MOVES["dragonrage"]
        sonic_boom_fn = damage_calculator.SPECIAL_LOGIC_MOVES["sonicboom"]

        bridge._install_fixed_damage_moves()
        self.assertIs(damage_calculator.SPECIAL_LOGIC_MOVES["dragonrage"], dragon_rage_fn)
        self.assertIs(damage_calculator.SPECIAL_LOGIC_MOVES["sonicboom"], sonic_boom_fn)

    def test_me_first_does_not_boost_dragon_rage_or_sonic_boom(self):
        for move in ("dragonrage", "sonicboom"):
            with self.subTest(move=move):
                user = _engine_pokemon("persian", level=50, speed=150)
                enemy = _engine_pokemon("rattata", level=50, speed=60)
                state = _state(user, enemy)
                copied = bridge._resolve_me_first_move(state, "mefirst", move)
                self.assertIsNotNone(copied)
                self.assertIsNone(copied.get(bridge._ME_FIRST_BOOST_KEY))

    def test_smart_move_scoring_uses_fixed_damage_and_immunities(self):
        def _battler(name, moves, types, ability="runaway"):
            return SimpleNamespace(
                name=name,
                level=50,
                attacks=list(moves),
                stats={
                    "hp": 150,
                    "atk": 50,
                    "def": 50,
                    "spa": 20,
                    "spd": 200,
                    "spe": 100,
                },
                to_poke_engine_Pokemon=lambda: _engine_pokemon(
                    name, level=50, types=types, ability=ability
                ),
            )

        def _scores(attacker, defender):
            return {
                m: s
                for m, s, _ in smart_move_selection.score_moves(
                    attacker, defender, "splash"
                )
            }

        dragon_user = _battler("charmeleon", ["dragonrage", "sonicboom"], ("fire",))
        normal_def = _battler("snorlax", ["tackle"], ("normal",))
        fairy_def = _battler("clefairy", ["tackle"], ("fairy",))
        ghost_def = _battler("gengar", ["tackle"], ("ghost",))
        scrappy_user = _battler(
            "kangaskhan", ["sonicboom"], ("normal",), ability="scrappy"
        )

        self.assertAlmostEqual(_scores(dragon_user, normal_def)["dragonrage"], 40.0)
        self.assertAlmostEqual(_scores(dragon_user, normal_def)["sonicboom"], 18.0)
        self.assertAlmostEqual(_scores(dragon_user, fairy_def)["dragonrage"], 0.0)
        self.assertAlmostEqual(_scores(dragon_user, ghost_def)["sonicboom"], 0.0)
        self.assertAlmostEqual(_scores(scrappy_user, ghost_def)["sonicboom"], 18.0)


if __name__ == "__main__":
    unittest.main()
