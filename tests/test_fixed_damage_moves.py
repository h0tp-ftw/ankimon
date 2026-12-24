"""Fixed-damage move regression tests for Dragon Rage and Sonic Boom (#357)."""

import subprocess
import sys
import types
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

def _ensure_pkg(name):
    """(Re)establish ``name`` as a real package rooted at src/."""
    mod = sys.modules.get(name)
    if not isinstance(mod, types.ModuleType) or not getattr(mod, "__path__", None):
        stub = types.ModuleType(name)
        stub.__path__ = [str(_SRC / name.replace(".", "/"))]
        stub.__package__ = name
        sys.modules[name] = stub
    return sys.modules[name]


_ankimon_pkg = _ensure_pkg("Ankimon")
_functions_pkg = _ensure_pkg("Ankimon.functions")
_pyobj_pkg = _ensure_pkg("Ankimon.pyobj")
_ankimon_pkg.functions = _functions_pkg
_ankimon_pkg.pyobj = _pyobj_pkg

# The real poke_engine is needed; drop any non-real stand-ins so the actual
# modules load under Ankimon.__path__.
for _name in [n for n in list(sys.modules) if n.startswith("Ankimon.poke_engine")]:
    _m = sys.modules[_name]
    if not isinstance(_m, types.ModuleType) or getattr(_m, "__file__", None) is None:
        del sys.modules[_name]

from Ankimon.poke_engine_hooks.patches import moves as bridge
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
    item=None,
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
        item=item,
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
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "dragonrage", "splash"
                    ),
                    [0],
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
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    ),
                    [0],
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

    def test_sonic_boom_blocked_by_neutralizing_gas_against_ghost(self):
        for ability in ("scrappy", "mindseye"):
            with self.subTest(ability=ability):
                attacker = _engine_pokemon(
                    "attacker", level=50, types=("normal",), ability=ability
                )
                defender = _engine_pokemon(
                    "gengar", level=50, types=("ghost",), ability="neutralizinggas"
                )
                state = _state(attacker, defender)
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    ),
                    [0],
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "sonicboom"),
                    set(),
                )

    def test_wonder_guard_blocks_non_super_effective_fixed_damage_moves(self):
        shedinja = _engine_pokemon(
            "shedinja", level=50, types=("bug", "ghost"), ability="wonderguard", hp=1
        )
        normal_bug = _engine_pokemon(
            "dummy", level=50, types=("bug", "normal"), ability="wonderguard", hp=50
        )
        dragon_wg = _engine_pokemon(
            "dragonwg", level=50, types=("dragon",), ability="wonderguard", hp=50
        )

        attacker = _engine_pokemon("charmeleon", level=50, types=("fire",))
        mold_breaker = _engine_pokemon(
            "haxorus", level=50, types=("dragon",), ability="moldbreaker"
        )
        scrappy = _engine_pokemon(
            "kangaskhan", level=50, types=("normal",), ability="scrappy"
        )

        # Dragon Rage vs Shedinja (neutral) -> blocked
        state = _state(attacker, shedinja)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "dragonrage", "splash"
            ),
            [0],
        )
        self.assertEqual(_damage_values_against_opponent(state, "dragonrage"), set())

        # Dragon Rage vs hypothetical Dragon + Wonder Guard (super effective) -> 40
        state = _state(attacker, dragon_wg)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "dragonrage", "splash"
            ),
            [40],
        )
        self.assertEqual(_damage_values_against_opponent(state, "dragonrage"), {40})

        # Dragon Rage with Mold Breaker bypasses Wonder Guard (clamped to Shedinja's 1 HP)
        state = _state(mold_breaker, shedinja)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "dragonrage", "splash"
            ),
            [40],
        )
        self.assertEqual(_damage_values_against_opponent(state, "dragonrage"), {1})

        # Sonic Boom vs bug/normal Wonder Guard -> blocked (Normal is never super effective)
        state = _state(attacker, normal_bug)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "sonicboom", "splash"
            ),
            [0],
        )
        self.assertEqual(_damage_values_against_opponent(state, "sonicboom"), set())

        # Sonic Boom with Scrappy vs Shedinja -> Ghost bypassed, Wonder Guard still blocks
        state = _state(scrappy, shedinja)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "sonicboom", "splash"
            ),
            [0],
        )
        self.assertEqual(_damage_values_against_opponent(state, "sonicboom"), set())

        # Sonic Boom with Mold Breaker bypasses Wonder Guard on non-Ghost defender
        state = _state(mold_breaker, normal_bug)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "sonicboom", "splash"
            ),
            [20],
        )
        self.assertEqual(_damage_values_against_opponent(state, "sonicboom"), {20})

        # Sonic Boom with Mold Breaker still blocked by Ghost type immunity
        state = _state(mold_breaker, shedinja)
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "sonicboom", "splash"
            ),
            [0],
        )
        self.assertEqual(_damage_values_against_opponent(state, "sonicboom"), set())

    def test_review_based_damage_multiplier_scales_fixed_damage_once(self):
        attacker = _engine_pokemon("charmeleon", level=50, types=("fire",))
        cases = [
            ("dragonrage", ("normal",), {60}, True),
            ("dragonrage", ("fairy",), set(), True),
            ("sonicboom", ("normal",), {30}, True),
            ("sonicboom", ("ghost",), set(), True),
        ]
        for move, def_types, expected_damages, expected_applied in cases:
            with self.subTest(move=move, defender_types=def_types):
                defender = _engine_pokemon("target", level=50, types=def_types)
                mutator = StateMutator(_state(attacker, defender))
                mutator.review_based_damage_multiplier = 1.5
                branches = find_state_instructions.get_all_state_instructions(
                    mutator, move, "splash"
                )
                damages = {
                    instr[2]
                    for branch in branches
                    for instr in branch.instructions
                    if instr[0] == constants.MUTATOR_DAMAGE
                    and instr[1] == constants.OPPONENT
                }
                self.assertEqual(damages, expected_damages)
                self.assertIs(
                    getattr(mutator, "review_based_damage_multiplier_applied", False),
                    expected_applied,
                )

    def test_sonic_boom_respects_post_ability_move_type_for_ghost_and_wonder_guard(
        self,
    ):
        for ability in ("pixilate", "aerilate", "refrigerate", "galvanize"):
            with self.subTest(ability=ability, target="ghost"):
                state = _state(
                    _engine_pokemon("porygonz", types=("normal",), ability=ability),
                    _engine_pokemon("gengar", types=("ghost",)),
                )
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    ),
                    [20],
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, "sonicboom"), {20}
                )

        # Aerilate makes Sonic Boom Flying-type (2x vs Bug/Ghost Shedinja).
        shedinja_state = _state(
            _engine_pokemon("swellow", types=("normal",), ability="aerilate"),
            _engine_pokemon(
                "shedinja", types=("bug", "ghost"), ability="wonderguard", hp=1
            ),
        )
        self.assertEqual(
            damage_calculator.calculate_damage(
                shedinja_state, constants.USER, "sonicboom", "splash"
            ),
            [20],
        )
        # Shedinja has 1 HP, so battle damage clamps to {1}.
        self.assertEqual(
            _damage_values_against_opponent(shedinja_state, "sonicboom"), {1}
        )

        # Non-super-effective transformed types remain blocked by Wonder Guard.
        for ability in ("pixilate", "refrigerate", "galvanize"):
            with self.subTest(ability=ability, target="shedinja"):
                state = _state(
                    _engine_pokemon("porygonz", types=("normal",), ability=ability),
                    _engine_pokemon(
                        "shedinja", types=("bug", "ghost"), ability="wonderguard", hp=1
                    ),
                )
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, "sonicboom", "splash"
                    ),
                    [0],
                )

    def test_sonic_boom_neutralizing_gas_suppresses_type_changing_ability_vs_ghost(
        self,
    ):
        state = _state(
            _engine_pokemon("porygonz", types=("normal",), ability="pixilate"),
            _engine_pokemon("weezinggalar", types=("ghost",), ability="neutralizinggas"),
        )
        self.assertEqual(
            damage_calculator.calculate_damage(
                state, constants.USER, "sonicboom", "splash"
            ),
            [0],
        )

    def test_fixed_damage_moves_respect_semi_invulnerability_and_no_guard(self):
        volatiles = (
            "fly",
            "bounce",
            "dig",
            "dive",
            "phantomforce",
            "shadowforce",
            "skydrop",
        )
        for move, expected in (("dragonrage", 40), ("sonicboom", 20)):
            for volatile in volatiles:
                with self.subTest(move=move, volatile=volatile, mode="blocked"):
                    attacker = _engine_pokemon("attacker", level=50, types=("fire",))
                    defender = _engine_pokemon("defender", level=50, types=("normal",))
                    defender.volatile_status.add(volatile)
                    state = _state(attacker, defender)
                    self.assertEqual(
                        damage_calculator.calculate_damage(
                            state, constants.USER, move, "splash"
                        ),
                        [0],
                    )
                    self.assertEqual(_damage_values_against_opponent(state, move), set())

            for noguard_side in ("attacker", "defender"):
                with self.subTest(move=move, noguard_side=noguard_side):
                    attacker = _engine_pokemon(
                        "attacker",
                        level=50,
                        types=("fire",),
                        ability="noguard" if noguard_side == "attacker" else "runaway",
                    )
                    defender = _engine_pokemon(
                        "defender",
                        level=50,
                        types=("normal",),
                        ability="noguard" if noguard_side == "defender" else "runaway",
                    )
                    defender.volatile_status.add("fly")
                    state = _state(attacker, defender)
                    self.assertEqual(
                        damage_calculator.calculate_damage(
                            state, constants.USER, move, "splash"
                        ),
                        [expected],
                    )
                    self.assertEqual(
                        _damage_values_against_opponent(state, move), {expected}
                    )

            with self.subTest(move=move, mode="neutralizinggas_suppresses_noguard"):
                attacker = _engine_pokemon(
                    "machamp", level=50, types=("fighting",), ability="noguard"
                )
                defender = _engine_pokemon(
                    "weezing", level=50, types=("poison",), ability="neutralizinggas"
                )
                defender.volatile_status.add("dig")
                state = _state(attacker, defender)
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, move, "splash"
                    ),
                    [0],
                )
                self.assertEqual(_damage_values_against_opponent(state, move), set())

            with self.subTest(move=move, mode="abilityshield_preserves_noguard"):
                attacker = _engine_pokemon(
                    "machamp",
                    level=50,
                    types=("fighting",),
                    ability="noguard",
                    item="abilityshield",
                )
                defender = _engine_pokemon(
                    "weezing", level=50, types=("poison",), ability="neutralizinggas"
                )
                defender.volatile_status.add("dig")
                state = _state(attacker, defender)
                self.assertEqual(
                    damage_calculator.calculate_damage(
                        state, constants.USER, move, "splash"
                    ),
                    [expected],
                )
                self.assertEqual(
                    _damage_values_against_opponent(state, move), {expected}
                )

    def test_no_effect_costs_no_life_orb_hp(self):
        cases = [
            ("dragonrage", ("fairy",), None),
            ("sonicboom", ("ghost",), None),
            ("dragonrage", ("normal",), "dig"),
        ]
        for move, def_types, volatile in cases:
            with self.subTest(move=move, defender_types=def_types, volatile=volatile):
                attacker = _engine_pokemon("gyarados", item="lifeorb")
                defender = _engine_pokemon("target", types=def_types)
                if volatile:
                    defender.volatile_status.add(volatile)
                branches = find_state_instructions.get_all_state_instructions(
                    StateMutator(_state(attacker, defender)), move, "splash"
                )
                self.assertEqual([b.instructions for b in branches], [[]])

    def test_bootstrap_survives_pathless_ankimon_and_fake_poke_engine_stubs(self):
        repo_root = Path(__file__).resolve().parent.parent
        script = (
            "import sys, types\n"
            "from unittest.mock import MagicMock\n"
            f"sys.path.insert(0, {str(repo_root)!r})\n"
            "sys.modules['Ankimon'] = types.ModuleType('Ankimon')\n"
            "sys.modules['Ankimon.pyobj'] = MagicMock()\n"
            "fake_engine = types.ModuleType('Ankimon.poke_engine')\n"
            "sys.modules['Ankimon.poke_engine'] = fake_engine\n"
            "sys.modules['Ankimon.poke_engine.constants'] = types.ModuleType('Ankimon.poke_engine.constants')\n"
            "import tests.test_fixed_damage_moves as mod\n"
            "assert mod.damage_calculator.SPECIAL_LOGIC_MOVES['dragonrage']\n"
            "assert mod.damage_calculator.SPECIAL_LOGIC_MOVES['sonicboom']\n"
            "assert hasattr(sys.modules['Ankimon'], 'functions')\n"
            "assert hasattr(sys.modules['Ankimon'], 'pyobj')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
