"""Check level-up learnset resolution against the shipped Pokédex and learnsets, without Anki/Qt."""

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.modules["aqt"] = None
sys.modules["PyQt6"] = None

from harness.bootstrap import bootstrap
from harness.fixtures import build_pokemon

_PROFILE = tempfile.TemporaryDirectory(prefix="ankimon_learnset_forms_")
bootstrap(_PROFILE.name)

from Ankimon.functions.learnset_retrieval import (
    get_all_pokemon_moves,
    get_levelup_move_for_pokemon,
    get_random_moves_for_pokemon,
)
from Ankimon.functions.mobile_sync import _calculate_mobile_reward
from Ankimon.functions.pokedex_functions import (
    _load_pokedex_cache,
    search_pokedex_by_id,
)
from Ankimon.functions.pokemon_functions import find_experience_for_level


class LearnsetFormTests(unittest.TestCase):
    def test_maushold_four_matches_maushold_learnset(self):
        canonical = search_pokedex_by_id(925)
        self.assertEqual(canonical, "mausholdfour")
        for level in (1, 41, 53, 100):
            expected = set(get_all_pokemon_moves("maushold", level))
            self.assertTrue(expected)
            for name in (canonical, "Maushold-Four"):
                self.assertEqual(set(get_all_pokemon_moves(name, level)), expected)
                rand_moves = get_random_moves_for_pokemon(name, level)
                self.assertTrue(rand_moves)
                self.assertTrue(set(rand_moves) <= expected)
        self.assertIn("populationbomb", get_levelup_move_for_pokemon(canonical, 53))

    def test_affected_forms_sharing_species_id_resolve_moves(self):
        for form_name in (
            "cherrimsunshine",
            "arceusbug",
            "genesectdouse",
            "xerneasneutral",
            "zygardecomplete",
            "silvallybug",
            "miniormeteor",
            "miniororange",
            "polteageistantique",
            "mausholdfour",
            "ogerpontealtera",
            "ogerponwellspring",
            "ogerponwellspringtera",
            "Ogerpon-Wellspring-Mask",
        ):
            with self.subTest(form=form_name):
                self.assertTrue(get_all_pokemon_moves(form_name, 100))

    def test_darmanitan_galar_zen_inherits_galar_learnset(self):
        moves = set(get_all_pokemon_moves("darmanitangalarzen", 100))
        self.assertIn("iciclecrash", moves)
        self.assertNotIn("flareblitz", moves)

    def test_every_bundled_species_resolves_non_empty_learnset(self):
        missing = [
            name for name in _load_pokedex_cache() if not get_all_pokemon_moves(name, 100)
        ]
        self.assertEqual(missing, [])

    def test_mausholdfour_levelup_reward_auto_learns_move(self):
        record = build_pokemon({"id": 925, "level": 52}).to_dict()
        self.assertEqual(record["name"], "mausholdfour")
        self.assertTrue(record["attacks"])
        record["attacks"] = ["pound"]
        record["xp"] = int(find_experience_for_level(record["growth_rate"], 52, False)) + 1
        _notes, learned, _pending = _calculate_mobile_reward(
            record, 0, {}, None, 1, xp_share=False
        )
        self.assertEqual(record["level"], 53)
        self.assertIn("populationbomb", learned)
        self.assertIn("populationbomb", record["attacks"])


if __name__ == "__main__":
    unittest.main()
