"""TM and level-up moves in the Pokémon PC, backed by throwaway SQLite.

Run ``python -m harness.checks.probe_real_tm_learnsets``. It asks the bridge of the
real web shell for its two lists of moves and teaches from them, as the page does. The
page itself is checked by ``probe_real_pc``.
"""

import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from harness.fixtures import build_pokemon
from harness.real_driver import RealDriver

# Independent expected bundled tables, not keys derived by the resolver.
CASES = (
    (681, "aegislashshield", "protect"),
    (386, "deoxysnormal", "protect"),
    (678, "meowsticmale", "protect"),
    (10025, "meowsticfemale", "protect"),
    (876, "indeedeemale", "protect"),
    (10186, "indeedeefemale", "protect"),
    (925, "mausholdfamilyoffour", "protect"),
    (931, "squawkabillygreenplumage", "protect"),
    (10251, "taurospaldeablazebreed", "willowisp"),
    (10177, "darmanitangalarstandard", "protect"),
    (10149, "marowaktotem", "shadowball"),
    (10078, "groudon", "heatcrash"),
    (10053, "aggron", "bodypress"),
    (10228, "toxtricitylowkey", "thunderbolt"),
    (10227, "urshifurapidstrike", "waterfall"),
    (10296, "floetteeternal", "protect"),
    (10318, "magearnaoriginal", "protect"),
)
# Include tempting but illegal base-species TMs: Blaze Tauros must not show
# Thunderbolt/Surf, Floette-Mega must not show Light Screen, and Original
# Magearna-Mega must not show Metal Sound/Gravity.
OWNED = {
    "protect",
    "willowisp",
    "thunderbolt",
    "surf",
    "shadowball",
    "waterfall",
    "lightscreen",
    "metalsound",
    "gravity",
    "heatcrash",
    "bodypress",
}


class TMLearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = RealDriver(
            first_encounter=False,
            settings_overrides={
                "audio.sounds": False,
                "audio.sound_effects": False,
            },
        )
        from Ankimon.functions import tm_learnset
        from Ankimon.singletons import get_items_window

        cls.tm = tm_learnset
        cls.db = cls.driver.services.db
        cls.pc = get_items_window().pc_bridge
        for move in OWNED:
            assert cls.db.add_item(move, 1, {"type": "TM"})

    def setUp(self):
        # Startup must have warmed the actual TM cache. The PC may not read the
        # file again while the player waits for a list.
        self.assertTrue(self.tm._tm_learnsets_cache)
        cold = patch.object(
            self.tm, "open", create=True, side_effect=AssertionError("cold TM cache")
        )
        cold.start()
        self.addCleanup(cold.stop)

    def tearDown(self):
        self.assertFalse(
            [e for e in self.driver.drain_events() if e["type"] == "error"]
        )

    def _caught(self, species_id):
        """A saved Pokémon that only knows Tackle, and both of its lists of moves."""
        pokemon = build_pokemon({"id": species_id, "level": 50, "moves": ["tackle"]})
        self.db.save_pokemon(pokemon.to_dict())
        choices = self.pc.getMoveChoices(pokemon.individual_id)
        self.assertTrue(choices["ok"], choices)
        lists = [{move["m"] for move in choices[key]} for key in ("level", "tms")]
        return pokemon.individual_id, *lists

    def _teach(self, individual_id, slot, move):
        shown = json.dumps(self._moves(individual_id))
        return self.pc.teachMove(individual_id, slot, move, shown)

    def _moves(self, individual_id):
        return self.db.get_pokemon(individual_id)["attacks"]

    def test_form_tms_are_filtered_learned_and_saved(self):
        for species_id, table_key, target in CASES:
            with self.subTest(species=species_id):
                iid, _, tms = self._caught(species_id)
                expected = set(self.tm._tm_learnsets_cache[table_key]) & OWNED
                self.assertEqual(tms, expected)
                answer = self._teach(iid, -1, target)
                self.assertTrue(answer["ok"], answer)
                self.assertEqual(self._moves(iid), ["tackle", target])
                shown = [move["m"] for move in answer["details"]["moves"]]
                self.assertEqual(shown, ["tackle", target])

    def test_a_tm_for_another_form_is_refused(self):
        for species_id, _, _ in CASES:
            iid, level, tms = self._caught(species_id)
            for move in OWNED - tms - level:
                with self.subTest(species=species_id, move=move):
                    answer = self._teach(iid, -1, move)
                    self.assertFalse(answer["ok"])
                    self.assertTrue(answer["message"])
                    self.assertEqual(self._moves(iid), ["tackle"])

    def test_looking_at_the_moves_changes_nothing(self):
        iid, _, tms = self._caught(CASES[0][0])
        self.assertIn(CASES[0][2], tms)
        self.assertEqual(self._moves(iid), ["tackle"])

    def test_pc_relearns_nihil_light_from_a_saved_move_pool(self):
        from Ankimon.functions.learnset_retrieval import get_all_pokemon_moves

        attacks = ["thousandarrows", "coreenforcer", "thousandwaves", "crunch"]
        pokemon = build_pokemon({"id": 10301, "level": 50, "moves": attacks})
        row = pokemon.to_dict()
        # The released 2.3-E PC saved this snapshot after editing a move.
        row["all_attacks"] = get_all_pokemon_moves("zygarde", 50)
        self.assertIn("coreenforcer", row["all_attacks"])
        self.assertNotIn("nihillight", row["all_attacks"])
        self.db.save_pokemon(row)

        iid = pokemon.individual_id
        choices = self.pc.getMoveChoices(iid)
        self.assertIn("nihillight", [move["m"] for move in choices["level"]])
        self.assertTrue(self._teach(iid, 1, "nihillight")["ok"])
        expected = ["thousandarrows", "nihillight", "thousandwaves", "crunch"]
        self.assertEqual(self._moves(iid), expected)
        shown = [move["m"] for move in self.pc.getDetails(iid)["moves"]]
        self.assertEqual(shown, expected)


if __name__ == "__main__":
    unittest.main()
