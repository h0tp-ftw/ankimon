"""Drive Stantler's evolution counter through the real review and engine paths."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class StantlerBash(unittest.TestCase):
    def setUp(self):
        self.driver = Driver(
            seed={"main": {"species": "Stantler", "level": 25, "moves": ["Psyshield Bash"]}},
            first_encounter=False,
            evolution_policy="ignore",  # A persisted decline would hide duplicate offers.
            settings_overrides={
                "battle.cards_per_round": 1,
                "battle.smart_battle": False,
                "battle.review_based_damage": False,
            },
        )
        self.driver.set_enemy(species="Snorlax", level=80, moves=["splash"])
        from Ankimon import battle_loop
        from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
        from Ankimon.poke_engine.config import ShowdownConfig

        self.bridge = bridge
        self.player = self.driver.services.main_pokemon
        self.state = bridge.prepare_battle_state(
            self.player, self.driver.services.enemy_pokemon, None, 1
        )
        battle_loop._state.new_state = self.state
        battle_loop._state.mutator_full_reset = 0
        calc = patch.object(ShowdownConfig, "damage_calc_type", "average")
        calc.start()
        self.addCleanup(calc.stop)

    def answer(self, chance, expected_count, prompts=0):
        # With an average damage roll, Bash generates a 90% hit and a 10%
        # miss. A prevented move has a single 100% outcome.
        original_choices = self.bridge.random.choices

        def choose(outcomes, weights=None, *, k=1):
            if not outcomes or not hasattr(outcomes[0], "percentage"):
                return original_choices(outcomes, weights=weights, k=k)
            return [next(o for o in outcomes if abs(o.percentage - chance) < 1e-6)]

        with patch.object(self.bridge.random, "choices", choose):
            events = self.driver.answer("good")
        self.assertFalse([e for e in events if e["type"] == "error"], events)
        (turn,) = [e for e in events if e["type"] == "battle"]
        record = self.driver.services.db.get_pokemon(self.player.individual_id)
        self.assertEqual(record.get("evo_condition", 0), expected_count)
        offered = [
            (e["individual_id"], e["prevo_id"], e["evo_id"])
            for e in events if e["type"] == "evolution_prompt"
        ]
        self.assertEqual(offered, [(self.player.individual_id, 234, 899)] * prompts)
        return turn

    def set_counter(self, count):
        db = self.driver.services.db
        with db.pokemon_reward_transaction(self.player.individual_id) as record:
            record["evo_condition"] = count
        self.player.evo_condition = count

    def test_twentieth_bash_offers_once_in_hisui(self):
        self.set_counter(19)
        self.driver.set_setting("misc.active_region", "Hisui")
        self.answer(0.9, 20, prompts=1)
        self.answer(0.9, 21)

    def test_travel_after_forgetting_bash_offers_on_next_encounter(self):
        self.set_counter(19)
        self.driver.set_setting("misc.active_region", "Johto")
        self.answer(0.9, 20)
        self.player.attacks = ["splash"]
        db = self.driver.services.db
        with db.pokemon_reward_transaction(self.player.individual_id) as record:
            record["attacks"] = ["splash"]
        self.driver.set_setting("misc.active_region", "Hisui")
        self.driver.encounter()
        self.driver.set_enemy(species="Snorlax", level=80, moves=["splash"])
        self.answer(1.0, 20, prompts=1)
        self.answer(1.0, 20)

    def test_twentieth_bash_and_level_up_offer_only_once(self):
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        self.set_counter(19)
        self.driver.set_setting("misc.active_region", "Hisui")
        self.driver.set_setting("battle.automatic_battle", 2)
        old_level = self.player.level
        self.player.xp = find_experience_for_level(self.player.growth_rate, old_level)
        self.driver.services.enemy_pokemon.base_experience = 1
        self.state.opponent.active.hp = 1
        self.answer(0.9, 20, prompts=1)
        self.assertEqual(self.player.level, old_level + 1)

    def test_hit_and_miss(self):
        self.assertGreater(self.answer(0.9, 1)["dmg_to_enemy"], 0)
        self.assertEqual(self.answer(0.1, 1)["dmg_to_enemy"], 0)

    def test_flinch_with_burn_damage(self):
        self.state.user.active.volatile_status.add("flinch")
        self.state.opponent.active.status = "brn"
        self.assertGreater(self.answer(1.0, 0)["dmg_to_enemy"], 0)

    def test_substitute_hit_and_miss_at_defense_cap(self):
        self.state.opponent.active.volatile_status.add("substitute")
        self.state.user.active.defense_boost = 6
        # Without the secondary effect, these two outcomes have identical
        # engine instructions except for whether the Bash actually landed.
        self.state.user.active.ability = "sheerforce"
        self.assertEqual(self.answer(0.9, 1)["dmg_to_enemy"], 0)
        self.assertEqual(self.answer(0.1, 1)["dmg_to_enemy"], 0)

    def test_protect_with_burn_damage(self):
        self.state.opponent.active.volatile_status.add("protect")
        self.state.opponent.active.status = "brn"
        self.assertGreater(self.answer(1.0, 0)["dmg_to_enemy"], 0)

    def test_opponents_bash_does_not_count_for_player(self):
        self.state.user.active.volatile_status.add("flinch")

        def choose_hit(outcomes, weights, k):
            return [next(o for o in outcomes if any(
                i[:2] == ("damage", "user") for i in o.instructions
            ))]

        with patch.object(self.bridge.random, "choices", choose_hit):
            info, _, damage, *_ = self.bridge.simulate_battle_with_poke_engine(
                self.player, self.driver.services.enemy_pokemon,
                "psyshieldbash", "psyshieldbash", 0, self.state,
            )
        self.assertGreater(damage, 0)
        self.assertFalse(info["user_psyshield_bash_landed"])


if __name__ == "__main__":
    unittest.main()
