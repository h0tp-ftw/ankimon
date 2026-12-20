"""Mega Zygarde's signature move from the shipped learnset through a battle turn."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules["aqt"] = sys.modules["PyQt6"] = None

from harness.bootstrap import bootstrap
from harness.fixtures import build_pokemon

_PROFILE = tempfile.TemporaryDirectory()
bootstrap(_PROFILE.name)

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.functions.learnset_retrieval import get_all_pokemon_moves
from Ankimon.functions.mobile_sync import select_best_companion
from Ankimon.functions.smart_move_selection import choose_best_move
from Ankimon.functions.pokedex_functions import find_details_move, search_pokedex_by_id
from Ankimon.functions.tm_learnset import get_tm_learnset
from Ankimon.move_names import format_move_name
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.damage_calculator import calculate_damage
from Ankimon.poke_engine.data import all_move_json


class NihilLightTests(unittest.TestCase):
    def test_mega_substitutes_only_core_enforcer_in_the_inherited_pool(self):
        mega = search_pokedex_by_id(10301)
        for level in (1, 50, 100):
            base = set(get_all_pokemon_moves("zygarde", level))
            self.assertIn("coreenforcer", base)
            self.assertNotIn("nihillight", base)
            self.assertEqual(
                set(get_all_pokemon_moves(mega, level)),
                (base - {"coreenforcer"}) | {"nihillight"},
            )
        for form in ("Zygarde-Complete", "Zygarde-10%"):
            self.assertNotIn("nihillight", get_all_pokemon_moves(form, 100))
        self.assertNotIn("nihillight", get_all_pokemon_moves(mega, 100, generation=8))
        self.assertNotIn("nihillight", get_tm_learnset(mega))
        self.assertEqual(format_move_name("nihillight"), "Nihil Light")
        details = find_details_move("Nihil Light")
        self.assertEqual(details["num"], 920)
        # Legends: Z-A gives it 200 power, double Core Enforcer's (#1159).
        self.assertEqual(details["basePower"], 200)
        self.assertEqual(all_move_json["coreenforcer"]["basePower"], 100)
        engine = all_move_json["nihillight"]
        for field in (
            "name",
            "pp",
            "basePower",
            "accuracy",
            "priority",
            "target",
            "flags",
        ):
            self.assertEqual(engine[field], details[field])
        for field in ("type", "category"):
            self.assertEqual(engine[field], details[field].lower())

    def setUp(self):
        attacker = build_pokemon({"id": 10301, "level": 50, "moves": ["nihillight"]})
        defender = build_pokemon({"id": 151, "level": 50, "moves": ["splash"]})
        self.state = bridge.State(
            bridge.reset_side(attacker.to_poke_engine_Pokemon()),
            bridge.reset_side(defender.to_poke_engine_Pokemon()),
            None,
            None,
            False,
        )
        self.target = self.state.opponent.active
        self.target.hp = self.target.maxhp = 1000
        ShowdownConfig.damage_calc_type = "average"

    def outcomes(self, defending_move="splash"):
        return bridge.get_all_state_instructions(
            bridge.StateMutator(self.state), "nihillight", defending_move
        )

    def test_fairy_matchups_and_stat_stages_in_scoring_and_battle(self):
        for other_type in ("normal", "steel", "dragon"):
            with self.subTest(other_type=other_type):
                self.target.types = [other_type]
                self.target.special_defense_boost = self.target.evasion_boost = 0
                # Baseline: the same target without the Fairy type or boosts.
                (expected,) = calculate_damage(
                    self.state, "user", "nihillight", "splash"
                )
                (core_enforcer,) = calculate_damage(
                    self.state, "user", "coreenforcer", "splash"
                )
                # Twice Core Enforcer's power, give or take the engine's rounding.
                self.assertGreater(core_enforcer, 0)
                self.assertAlmostEqual(expected / core_enforcer, 2, delta=0.05)
                self.target.types = [other_type, "fairy"]
                self.target.special_defense_boost = self.target.evasion_boost = 6
                self.assertEqual(
                    calculate_damage(self.state, "user", "nihillight", "splash"),
                    [expected],
                )
                for outcome in self.outcomes():
                    self.assertIn(
                        ("damage", "opponent", expected), outcome.instructions
                    )
                self.assertEqual(self.target.types, [other_type, "fairy"])
                self.assertEqual(self.target.special_defense_boost, 6)
                self.assertEqual(self.target.evasion_boost, 6)

    def test_lowered_user_accuracy_and_protect_can_still_prevent_damage(self):
        self.target.types = ["fairy"]
        self.target.evasion_boost = 6
        self.state.user.active.accuracy_boost = -2

        def did_hit(outcome):
            return any(i[:2] == ("damage", "opponent") for i in outcome.instructions)

        hits = sum(o.percentage for o in self.outcomes() if did_hit(o))
        self.target.evasion_boost = 0
        self.assertGreater(hits, 0)
        self.assertLess(hits, 1)
        self.assertAlmostEqual(
            hits, sum(o.percentage for o in self.outcomes() if did_hit(o))
        )
        self.assertFalse(any(did_hit(o) for o in self.outcomes("protect")))

    def test_evasion_cannot_create_a_miss_on_a_guaranteed_hit(self):
        for stage in range(-6, 7):
            self.target.evasion_boost = stage
            with self.subTest(stage=stage):
                for outcome in self.outcomes():
                    self.assertTrue(
                        any(
                            i[:2] == ("damage", "opponent")
                            for i in outcome.instructions
                        )
                    )

    def test_smart_battle_prefers_nihil_light_once_evasion_hurts_the_rival(self):
        zygarde = build_pokemon({"id": 10301, "moves": ["focusblast", "nihillight"]})
        # Registeel resists Dragon and is weak to Fighting, so the inaccurate
        # super-effective Focus Blast out-scores Nihil Light at neutral evasion.
        registeel = build_pokemon({"id": 379, "moves": ["splash"]})
        registeel.stat_stages["evasion"] = 6
        # A new encounter clears old stages. A boost gained during play is live.
        self.assertEqual(choose_best_move(zygarde, registeel), "focusblast")
        state = bridge.prepare_battle_state(zygarde, registeel, None, 1)
        state.opponent.active.evasion_boost = 6
        self.assertEqual(
            choose_best_move(
                zygarde, registeel, live_state=state, mutator_full_reset=0
            ),
            "nihillight",
        )

    def test_mobile_companion_selection_respects_the_targets_second_type(self):
        zygarde = build_pokemon({"id": 10301, "level": 25, "moves": ["nihillight"]})
        gengar = build_pokemon({"id": 94, "level": 65, "moves": ["shadowball"]})
        team = [zygarde, gengar]
        # Against Klefki (Steel/Fairy), Shadow Ball beats a resisted Nihil Light.
        # Against Spritzee (Fairy) and Mega Altaria (Dragon/Fairy), Nihil Light wins.
        for species_id, expected in ((707, gengar), (682, zygarde), (10067, zygarde)):
            foe = build_pokemon({"id": species_id})
            with self.subTest(foe=foe.name):
                self.assertIs(select_best_companion(team, foe), expected)
        zygarde.attacks = ["coreenforcer"]
        self.assertIs(select_best_companion(team, foe), gengar)


if __name__ == "__main__":
    unittest.main()
