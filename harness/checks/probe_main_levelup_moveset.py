"""The active Pokémon learns level-up moves through ONE moveset checklist (#973).

Free slots fill automatically. Moves with no free slot are offered together in a
single ``choose_moveset`` prompt — the same one XP Share recipients get —
instead of one ``choose_attack_to_replace`` prompt per move.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


def learned_messages(events):
    return [
        e["message"]
        for e in events
        if e["type"] == "tooltip" and "learned" in e["message"]
    ]


class MainLevelUpMoveset(unittest.TestCase):
    def boot(self, species, level, moves, nickname=""):
        self.driver = Driver(
            seed={
                "main": {
                    "species": species,
                    "level": level,
                    "moves": moves,
                    "nickname": nickname,
                }
            },
            first_encounter=False,
        )
        self.services = self.driver.services
        self.db = self.services.db
        self.main = self.services.main_pokemon
        # One more point of XP reaches the next level.
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        cost = int(
            find_experience_for_level(self.main.growth_rate, self.main.level, False)
        )
        with self.db.pokemon_reward_transaction(self.main.individual_id) as record:
            record["xp"] = cost
        self.main.xp = cost
        self.asked = []

    def saved(self):
        return self.db.get_pokemon(self.main.individual_id)

    def defeat(self, answer=None):
        def prompt(name, attacks, new_attacks):
            self.asked.append((name, list(attacks), list(new_attacks)))
            return answer

        def old_prompt(*args):
            raise AssertionError("the per-move replace prompt must not open")

        ui = self.services.ui
        with (
            patch.object(ui, "choose_moveset", prompt),
            patch.object(ui, "choose_attack_to_replace", old_prompt),
        ):
            self.driver.set_enemy(species="Magikarp", level=5)
            self.services.enemy_pokemon.hp = 0
            events = self.driver.defeat()
        self.assertFalse([e for e in events if e["type"] == "error"], events)
        return events

    def test_a_free_slot_is_filled_without_a_prompt(self):
        self.boot("Charmander", 7, ["scratch", "ember", "growl"])
        events = self.defeat()
        self.assertEqual(self.asked, [])
        self.assertEqual(
            learned_messages(events), ["Your Charmander learned Smokescreen !"]
        )
        self.assertEqual(
            self.saved()["attacks"], ["scratch", "ember", "growl", "smokescreen"]
        )
        self.assertEqual(self.main.attacks, self.saved()["attacks"])

    def test_two_new_moves_at_one_level_share_one_prompt(self):
        self.boot("Bulbasaur", 14, ["tackle", "growl", "vinewhip", "leechseed"])
        events = self.defeat(
            answer=["tackle", "poisonpowder", "vinewhip", "sleeppowder"]
        )
        # One message naming both moves, worded like XP Share's.
        self.assertEqual(
            learned_messages(events),
            ["Your Bulbasaur learned Poison Powder, Sleep Powder !"],
        )
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(self.asked[0][2], ["poisonpowder", "sleeppowder"])
        # Kept moves stay in their slots; new moves fill the freed ones.
        expected = ["tackle", "poisonpowder", "vinewhip", "sleeppowder"]
        self.assertEqual(self.saved()["attacks"], expected)
        self.assertEqual(self.main.attacks, expected)

    def test_a_free_slot_fills_first_and_the_rest_is_asked_once(self):
        self.boot("Stantler", 20, ["tackle", "growl", "astonish"])
        self.defeat(answer=None)  # keep current moves
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(
            self.asked[0][1], ["tackle", "growl", "astonish", "psyshieldbash"]
        )
        self.assertEqual(self.asked[0][2], ["takedown"])
        self.assertEqual(
            self.saved()["attacks"], ["tackle", "growl", "astonish", "psyshieldbash"]
        )

    def test_mixed_prompt_only_announces_the_moves_kept(self):
        original = ["tackle", "growl", "vinewhip"]
        for answer, expected, names in (
            (original + ["sleeppowder"], original + ["sleeppowder"], "Sleep Powder"),
            (None, original + ["poisonpowder"], "Poison Powder"),
            (
                ["tackle", "vinewhip", "poisonpowder", "sleeppowder"],
                ["tackle", "sleeppowder", "vinewhip", "poisonpowder"],
                "Sleep Powder, Poison Powder",
            ),
        ):
            with self.subTest(answer=answer):
                self.boot("Bulbasaur", 14, original)
                events = self.defeat(answer=answer)
                self.assertEqual(self.saved()["attacks"], expected)
                self.assertEqual(self.main.attacks, expected)
                self.assertEqual(
                    learned_messages(events), [f"Your Bulbasaur learned {names} !"]
                )

    def test_a_stale_choice_does_not_announce_the_automatic_move(self):
        original = ["tackle", "growl", "vinewhip"]
        self.boot("Bulbasaur", 14, original)
        with patch.object(self.db, "update_pokemon_attacks", return_value=None) as save:
            events = self.defeat(answer=original + ["sleeppowder"])
        save.assert_called_once()
        self.assertEqual(learned_messages(events), [])

    def test_auto_move_replacement_picks_the_best_four_and_announces_only_those(self):
        for count in (3, 4):
            with self.subTest(count=count):
                moves = ["tackle", "growl", "vinewhip", "leechseed"][:count]
                self.boot("Bulbasaur", 14, moves)
                self.driver.set_setting("battle.auto_move_replacement", True)
                events = self.defeat()
                # Kept moves stay in their slots, and new ones fill the others
                # in the order they were offered.
                expected = (
                    ["tackle", "poisonpowder", "vinewhip", "sleeppowder"]
                    if count == 3
                    else ["tackle", "sleeppowder", "vinewhip", "leechseed"]
                )
                self.assertEqual(self.asked, [])
                self.assertEqual(self.saved()["level"], 15)
                self.assertEqual(self.saved()["attacks"], expected)
                self.assertEqual(self.main.attacks, expected)
                names = "Poison Powder, Sleep Powder" if count == 3 else "Sleep Powder"
                self.assertEqual(
                    learned_messages(events),
                    [f"Your Bulbasaur forgot Growl and learned {names}!"],
                )

    def test_a_move_that_a_later_reward_replaced_is_not_announced(self):
        from Ankimon.functions import encounter_functions
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        self.boot("Charmander", 7, ["scratch", "dragonclaw", "ember"])
        self.driver.set_setting("battle.auto_move_replacement", True)

        def cost(start, end):
            levels = range(start, end)
            rate = self.main.growth_rate
            return sum(int(find_experience_for_level(rate, n, False)) for n in levels)

        before = self.saved()["attacks"]
        # Two rewards that a busy save kept back. The first fills the free slot
        # with Smokescreen and the second replaces it.
        key = (str(self.db.db_path), self.main.individual_id)
        encounter_functions._unsaved_defeat_rewards[key] = [
            (1, {}, None),
            (cost(8, 40) + 1, {}, None),
        ]
        events = self.defeat()
        attacks = self.saved()["attacks"]
        self.assertNotIn("smokescreen", attacks)
        self.assertEqual(self.main.attacks, attacks)
        (message,) = learned_messages(events)
        self.assertNotIn("Smokescreen", message)
        self.assertEqual(
            self.saved()["last_auto_moves"], {"before": before, "after": attacks}
        )

    def test_a_locked_move_stays_and_the_change_can_be_taken_back(self):
        from Ankimon.functions.move_locks import take_back

        moves = ["tackle", "growl", "vinewhip", "leechseed"]
        self.boot("Bulbasaur", 14, moves)
        self.driver.set_setting("battle.auto_move_replacement", True)
        with self.db.pokemon_reward_transaction(self.main.individual_id) as record:
            record["locked_moves"] = ["growl"]
        self.defeat()
        saved = self.saved()
        self.assertEqual(self.asked, [])
        self.assertIn("growl", saved["attacks"])
        self.assertNotEqual(saved["attacks"], moves)
        self.assertEqual(saved["locked_moves"], ["growl"])
        self.assertEqual(
            saved["last_auto_moves"], {"before": moves, "after": saved["attacks"]}
        )
        self.assertTrue(take_back(saved))
        self.assertEqual(saved["attacks"], moves)

    def test_four_locked_moves_stay_without_a_prompt(self):
        moves = ["tackle", "growl", "vinewhip", "leechseed"]
        self.boot("Bulbasaur", 14, moves)
        self.driver.set_setting("battle.auto_move_replacement", True)
        with self.db.pokemon_reward_transaction(self.main.individual_id) as record:
            record["locked_moves"] = sorted(moves)
        events = self.defeat()
        self.assertEqual((self.asked, learned_messages(events)), ([], []))
        saved = self.saved()
        self.assertEqual((saved["level"], saved["attacks"]), (15, moves))
        self.assertEqual(self.main.attacks, moves)
        self.assertEqual(saved["locked_moves"], sorted(moves))
        self.assertNotIn("last_auto_moves", saved)

    def test_an_answer_in_the_checklist_can_give_up_a_locked_move(self):
        self.boot("Bulbasaur", 14, ["tackle", "growl", "vinewhip", "leechseed"])
        with self.db.pokemon_reward_transaction(self.main.individual_id) as record:
            record["locked_moves"] = ["growl", "tackle"]
        self.defeat(answer=["tackle", "poisonpowder", "vinewhip", "leechseed"])
        saved = self.saved()
        self.assertEqual(saved["attacks"][1], "poisonpowder")
        self.assertEqual(saved["locked_moves"], ["tackle"])
        self.assertNotIn("last_auto_moves", saved)

    def test_an_unreadable_moveset_is_kept_without_a_prompt(self):
        for auto in (False, True):
            with self.subTest(auto=auto):
                self.boot("Bulbasaur", 14, ["tackle"])
                self.driver.set_setting("battle.auto_move_replacement", auto)
                with self.db.pokemon_reward_transaction(
                    self.main.individual_id
                ) as record:
                    record["attacks"] = "[unreadable"
                events = self.defeat()
                self.assertEqual(self.asked, [])
                self.assertEqual(self.saved()["level"], 15)
                self.assertEqual(self.saved()["attacks"], "[unreadable")
                self.assertEqual(learned_messages(events), [])

    def test_eevee_can_still_become_espeon_or_umbreon(self):
        moves = ["covet", "growl", "tackle", "quickattack"]
        for known in (moves, moves[:3]):
            with self.subTest(known=known):
                self.boot("Eevee", 14, known)
                self.driver.set_setting("battle.auto_move_replacement", True)
                self.defeat()
                self.assertEqual(self.asked, [])
                self.assertEqual(self.saved()["level"], 15)
                self.assertEqual(self.saved()["attacks"], known)

    def test_auto_move_replacement_can_keep_all_four(self):
        moves = ["flamethrower", "dragonclaw", "brickbreak", "rockslide"]
        self.boot("Charmander", 7, moves)
        self.driver.set_setting("battle.auto_move_replacement", True)
        events = self.defeat()
        self.assertEqual(self.asked, [])
        self.assertEqual(self.saved()["attacks"], moves)
        self.assertEqual(self.main.attacks, moves)
        self.assertEqual(learned_messages(events), [])

    def test_auto_move_replacement_learns_mimic_before_bonsly_evolves(self):
        self.boot("Bonsly", 15, ["copycat", "faketears", "flail", "rockthrow"])
        self.driver.set_setting("battle.auto_move_replacement", True)
        events = self.defeat()
        self.assertEqual(self.asked, [])
        self.assertIn("mimic", self.saved()["attacks"])
        self.assertEqual(self.main.attacks, self.saved()["attacks"])
        self.assertEqual(
            [e["evo_id"] for e in events if e["type"] == "evolution_offered"],
            [185],
        )

    def test_declining_keeps_the_moves_and_the_level(self):
        self.boot("Charmander", 7, ["scratch", "ember", "growl", "leer"])
        before = self.saved()
        self.defeat(answer=None)
        self.assertEqual(len(self.asked), 1)
        after = self.saved()
        self.assertEqual(after["attacks"], before["attacks"])
        self.assertEqual(after["level"], before["level"] + 1)

    def test_duplicate_moves_keep_the_confirmed_selection(self):
        # Remember Attacks can store the same move twice; the confirmed
        # checklist must be what gets saved (review on #974).
        self.boot("Charmander", 7, ["scratch", "ember", "growl", "growl"])
        self.defeat(answer=["scratch", "ember", "growl", "smokescreen"])
        self.assertEqual(
            self.saved()["attacks"], ["scratch", "ember", "growl", "smokescreen"]
        )

    def test_the_prompt_shows_the_nickname(self):
        self.boot(
            "Charmander", 7, ["scratch", "ember", "growl", "leer"], nickname="Sparky"
        )
        self.defeat(answer=None)
        self.assertEqual(self.asked[0][0], "Sparky")

    def test_the_prompt_shows_the_localized_name(self):
        self.boot("Charmander", 7, ["scratch", "ember", "growl", "leer"])
        self.driver.set_setting("misc.language", 6)  # German
        self.defeat(answer=None)
        self.assertEqual(self.asked[0][0], "Glumanda")

    def test_bulk_resolve_never_prompts(self):
        from Ankimon import utils

        self.boot("Charmander", 7, ["scratch", "ember", "growl", "leer"])
        with patch.object(utils, "in_bulk_resolve", True, create=True):
            self.defeat(answer=["scratch", "ember", "growl", "smokescreen"])
        self.assertEqual(self.asked, [])
        self.assertEqual(self.saved()["attacks"], ["scratch", "ember", "growl", "leer"])

    def test_the_evolution_check_sees_the_move_just_learned(self):
        from Ankimon.functions import encounter_functions

        seen = []

        def check(*args, **kwargs):
            seen.append(list(kwargs.get("current_attacks") or []))

        self.boot("Charmander", 7, ["scratch", "ember", "growl", "leer"])
        with patch.object(encounter_functions, "check_evolution_for_pokemon", check):
            self.defeat(answer=["scratch", "ember", "smokescreen", "leer"])
        self.assertEqual(seen, [["scratch", "ember", "smokescreen", "leer"]])


if __name__ == "__main__":
    unittest.main()
