"""A desktop defeat adds its reward on top of what the save holds right now.

A mobile Resolve All runs on another thread and connection. It can commit XP,
friendship and battles for the active Pokémon while the desktop's live object
still holds older values, or while a desktop level-up waits on the
level-up moveset prompt. The desktop reward must land on top of that reward,
not overwrite it with the older values.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class DefeatRewardRace(unittest.TestCase):
    def setUp(self):
        self.driver = Driver(
            seed={"main": {
                "species": "Stantler",
                "level": 20,
                "moves": ["tackle", "growl", "astonish", "hypnosis"],
            }},
            first_encounter=False,
        )
        self.services = self.driver.services
        self.db = self.services.db
        self.main = self.services.main_pokemon

    def other_device_reward(self, xp=0, friendship=0, battles=0):
        """Commit a reward on another connection, as a Resolve All worker does."""
        other = type(self.db)(db_path=self.db.db_path)
        try:
            with other.pokemon_reward_transaction(self.main.individual_id) as record:
                record["xp"] = int(record.get("xp") or 0) + xp
                record["friendship"] = int(record.get("friendship") or 0) + friendship
                record["pokemon_defeated"] = int(record.get("pokemon_defeated") or 0) + battles
        finally:
            other.close()

    def saved(self):
        return self.db.get_pokemon(self.main.individual_id)

    def defeat(self):
        self.driver.set_enemy(species="Magikarp", level=5)
        self.services.enemy_pokemon.hp = 0
        events = self.driver.defeat()
        self.assertFalse([e for e in events if e["type"] == "error"], events)
        return events

    def test_a_reward_committed_elsewhere_survives_the_next_defeat(self):
        start = self.saved()
        self.defeat()  # a control defeat: how much one Magikarp is worth
        control = self.saved()
        xp_per_defeat = control["xp"] - start["xp"]
        self.assertGreater(xp_per_defeat, 0)

        # The other device's reward is committed; the live object is not told.
        self.other_device_reward(xp=7, friendship=40, battles=3)
        self.defeat()
        after = self.saved()

        self.assertEqual(after["level"], control["level"])
        self.assertEqual(after["xp"], control["xp"] + 7 + xp_per_defeat)
        self.assertEqual(after["pokemon_defeated"], control["pokemon_defeated"] + 3 + 1)
        self.assertGreaterEqual(after["friendship"], control["friendship"] + 40 + 5)
        # The live Pokémon now mirrors the save.
        self.assertEqual(
            (self.main.xp, self.main.friendship, self.main.pokemon_defeated),
            (after["xp"], after["friendship"], after["pokemon_defeated"]),
        )

    def test_a_reward_committed_during_the_move_prompt_survives(self):
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        # One more point of XP reaches level 21, where Stantler learns
        # Psyshield Bash and Take Down; with four moves known, it asks.
        cost = int(find_experience_for_level(self.main.growth_rate, self.main.level, False))
        with self.db.pokemon_reward_transaction(self.main.individual_id) as record:
            record["xp"] = cost
        self.main.xp = cost
        before = self.saved()
        asked = []

        def prompt(name, attacks, new_attacks):
            # One checklist for both moves; learn Psyshield Bash over Growl.
            asked.append(list(new_attacks))
            self.other_device_reward(friendship=40, battles=3)
            return ["tackle", "psyshieldbash", "astonish", "hypnosis"]

        with patch.object(self.services.ui, "choose_moveset", prompt):
            self.defeat()
        after = self.saved()

        self.assertEqual(len(asked), 1)
        self.assertEqual(sorted(asked[0]), ["psyshieldbash", "takedown"])
        self.assertEqual(after["level"], before["level"] + 1)
        self.assertEqual(after["attacks"], ["tackle", "psyshieldbash", "astonish", "hypnosis"])
        self.assertEqual(after["pokemon_defeated"], before["pokemon_defeated"] + 3 + 1)
        self.assertGreaterEqual(after["friendship"], before["friendship"] + 40 + 5)
        # A move learned on level-up is usable at once, not after a restart.
        self.assertEqual(self.main.attacks, after["attacks"])
        self.assertEqual(self.main.level, after["level"])

    def test_a_parked_reward_survives_a_failed_save_too(self):
        start = self.saved()
        self.defeat()
        xp_per_defeat = self.saved()["xp"] - start["xp"]

        self.db._get_connection()._conn.execute("PRAGMA busy_timeout=50")
        other = type(self.db)(db_path=self.db.db_path)
        try:
            with other.pokemon_reward_transaction(self.main.individual_id):
                self.defeat()  # parked: the save is busy
        finally:
            other.close()
        mobile_sync = sys.modules["Ankimon.functions.mobile_sync"]

        def fail(*args, **kwargs):
            raise RuntimeError("injected failure")

        with patch.object(mobile_sync, "_calculate_mobile_reward", fail):
            # A failed save loses its own reward, but not the parked one.
            self.driver.set_enemy(species="Magikarp", level=5)
            self.services.enemy_pokemon.hp = 0
            self.driver.defeat()
        self.defeat()

        after = self.saved()
        self.assertEqual(after["pokemon_defeated"], start["pokemon_defeated"] + 3)
        self.assertEqual(after["xp"], start["xp"] + 3 * xp_per_defeat)

    def test_a_moveset_changed_during_the_prompt_is_kept_live_and_saved(self):
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        cost = int(find_experience_for_level(self.main.growth_rate, self.main.level, False))
        with self.db.pokemon_reward_transaction(self.main.individual_id) as record:
            record["xp"] = cost
        self.main.xp = cost
        asked = []

        def prompt(name, attacks, new_attacks):
            asked.append(list(new_attacks))
            other = type(self.db)(db_path=self.db.db_path)
            try:  # another writer edits the moves while the prompt is open
                with other.pokemon_reward_transaction(self.main.individual_id) as record:
                    record["attacks"] = ["tackle", "growl", "astonish", "leer"]
            finally:
                other.close()
            return ["tackle", "psyshieldbash", "astonish", "hypnosis"]

        with patch.object(self.services.ui, "choose_moveset", prompt):
            self.defeat()

        self.assertEqual(len(asked), 1)
        self.assertEqual(self.saved()["attacks"], ["tackle", "growl", "astonish", "leer"])
        self.assertEqual(self.main.attacks, self.saved()["attacks"])

    def test_the_reward_goes_to_the_active_pokemon_not_a_stray_main_row(self):
        # is_main has no uniqueness constraint; a stray flag on another row
        # must not redirect the reward (the old save wrote it to that row).
        decoy = dict(self.saved(), individual_id="decoy", nickname="Decoy")
        self.db.save_pokemon(decoy)
        self.db.execute(
            "UPDATE captured_pokemon SET is_main = "
            "CASE WHEN individual_id = 'decoy' THEN 1 ELSE 0 END"
        )
        self.db._get_connection().commit()
        before, decoy_before = self.saved(), self.db.get_pokemon("decoy")

        self.defeat()

        self.assertEqual(self.saved()["pokemon_defeated"], before["pokemon_defeated"] + 1)
        self.assertEqual(self.db.get_pokemon("decoy"), decoy_before)

    def test_a_save_busy_past_the_timeout_keeps_the_reward_for_the_next_defeat(self):
        start = self.saved()
        self.defeat()
        xp_per_defeat = self.saved()["xp"] - start["xp"]

        conn = self.db._get_connection()._conn
        conn.execute("PRAGMA busy_timeout=50")
        other = type(self.db)(db_path=self.db.db_path)
        try:
            with other.pokemon_reward_transaction(self.main.individual_id):
                self.defeat()  # gives up waiting, without losing the reward
        finally:
            other.close()
        self.assertEqual(self.saved()["pokemon_defeated"], start["pokemon_defeated"] + 1)

        self.defeat()  # saves the waiting reward along with its own
        after = self.saved()
        self.assertEqual(after["pokemon_defeated"], start["pokemon_defeated"] + 3)
        self.assertEqual(after["xp"], start["xp"] + 3 * xp_per_defeat)
        self.assertEqual(self.main.xp, after["xp"])


if __name__ == "__main__":
    unittest.main()
