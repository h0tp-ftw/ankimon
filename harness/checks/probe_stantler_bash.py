"""Drive a move-use evolution (Stantler -> Wyrdeer) through the real review path.

A use counts when Psyshield Bash lands (see functions/condition_evolutions.py):
the engine's own branch decides, so each turn here picks the branch to play.
"""

import sqlite3
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver

STANTLER, WYRDEER = 234, 899


class _StantlerProbe(unittest.TestCase):
    """A seeded Stantler main in battle, and helpers to play and check turns."""

    def setUp(self):
        self.driver = Driver(
            seed={
                "main": {
                    "species": "Stantler",
                    "level": 25,
                    "moves": ["Psyshield Bash"],
                }
            },
            first_encounter=False,
            evolution_policy="ignore",  # A persisted decline would hide repeat offers.
            settings_overrides={
                "battle.cards_per_round": 1,
                "battle.smart_battle": False,
                "battle.review_based_damage": False,
            },
        )
        self.driver.set_enemy(species="Snorlax", level=80, moves=["splash"])
        from Ankimon import battle_loop
        from Ankimon import poke_engine_hooks as bridge
        from Ankimon.functions import condition_evolutions

        condition_evolutions._unsaved.clear()
        self.addCleanup(condition_evolutions._unsaved.clear)
        self.bridge = bridge
        self.battle_loop = battle_loop
        self.db = self.driver.services.db
        self.player = self.driver.services.main_pokemon
        self.state = bridge.prepare_battle_state(
            self.player, self.driver.services.enemy_pokemon, None, 1
        )
        battle_loop._state.new_state = self.state
        battle_loop._state.mutator_full_reset = 0

    def play(self, branch="hit", grade="good"):
        """Answer one card, playing the engine branch named by ``branch``.

        hit: the Bash lands; miss: it is used but misses; prevented: it is
        never used (flinch, paralysis, fainting first). Other moves' turns take
        the likeliest outcome.
        """
        bridge = self.bridge
        original_choices = bridge.random.choices
        wanted = {
            "hit": lambda o: bridge._USER_MOVE_HIT in o.instructions,
            "miss": lambda o: bridge._USER_MOVE_USED in o.instructions
            and bridge._USER_MOVE_HIT not in o.instructions,
            "prevented": lambda o: bridge._USER_MOVE_USED not in o.instructions,
            "likeliest": lambda o: True,
        }[branch]

        def choose(outcomes, weights=None, *, k=1):
            if not outcomes or not hasattr(outcomes[0], "percentage"):
                return original_choices(outcomes, weights=weights, k=k)
            tracked = any(
                marker in o.instructions
                for o in outcomes
                for marker in bridge._USER_MOVE_MARKERS
            )
            candidates = [o for o in outcomes if wanted(o)] if tracked else outcomes
            self.assertTrue(candidates, f"no {branch!r} branch this turn")
            return [max(candidates, key=lambda outcome: outcome.percentage)]

        with patch.object(bridge.random, "choices", choose):
            events = self.driver.answer(grade)
        self.assertFalse([e for e in events if e["type"] == "error"], events)
        return events

    def answer(self, expected_count, prompts=0, grade="good", branch="hit"):
        """Answer one card; check the saved count and the evolution offers."""
        events = self.play(branch, grade)
        record = self.db.get_pokemon(self.player.individual_id)
        self.assertEqual(record.get("evo_condition", 0), expected_count)
        self.assertEqual(self.player.evo_condition or 0, expected_count)
        self.assertEqual(
            self.offers(events),
            [(self.player.individual_id, STANTLER, WYRDEER)] * prompts,
        )
        return events

    @staticmethod
    def offers(events):
        return [
            (e["individual_id"], e["prevo_id"], e["evo_id"])
            for e in events
            if e["type"] == "evolution_prompt"
        ]

    def set_counter(self, count, individual_id=None):
        with self.db.pokemon_reward_transaction(
            individual_id or self.player.individual_id
        ) as record:
            record["evo_condition"] = count
        if individual_id in (None, self.player.individual_id):
            self.player.evo_condition = count


class StantlerBash(_StantlerProbe):
    def test_each_landed_use_counts_and_the_twentieth_offers_once_in_hisui(self):
        self.set_counter(18)
        self.driver.set_setting("misc.active_region", "Hisui")
        self.answer(19)
        self.answer(20, prompts=1)
        # Counting stops once the evolution is due; no more writes.
        self.answer(20)

    def test_a_miss_does_not_count(self):
        self.set_counter(3)
        self.answer(3, branch="miss")
        self.answer(4, branch="hit")

    def test_the_forgiving_rule_counts_a_miss_but_not_a_prevented_turn(self):
        from Ankimon.poke_engine import constants

        self.driver.set_setting("evolution.count_missed_move_uses", True)
        self.set_counter(3)
        self.answer(4, branch="miss")
        self.answer(5, branch="hit")
        self.state = self.battle_loop._state.new_state
        self.state.user.active.status = constants.PARALYZED
        self.answer(5, branch="prevented")  # fully paralysed: it never moved

    def test_a_flinch_or_full_paralysis_does_not_count(self):
        from Ankimon.poke_engine import constants

        self.set_counter(3)
        # A foe only strikes back after a weak answer.
        self.answer(4, grade="again")
        # A faster foe's Iron Head can make Stantler flinch before it moves.
        self.driver.set_enemy(species="Jolteon", level=80, moves=["ironhead"])
        self.state = self.bridge.prepare_battle_state(
            self.player, self.driver.services.enemy_pokemon, None, 1
        )
        self.battle_loop._state.new_state = self.state
        self.battle_loop._state.mutator_full_reset = 0
        self.player.hp = self.player.current_hp = self.state.user.active.hp = (
            self.state.user.active.maxhp
        )
        events = self.answer(4, grade="again", branch="prevented")
        self.assertEqual(
            [
                (e["user_move"], e["enemy_move"])
                for e in events
                if e["type"] == "battle"
            ],
            [("psyshieldbash", "ironhead")],
        )

        self.driver.set_enemy(species="Snorlax", level=80, moves=["splash"])
        self.state = self.bridge.prepare_battle_state(
            self.player, self.driver.services.enemy_pokemon, None, 1
        )
        self.battle_loop._state.new_state = self.state
        self.battle_loop._state.mutator_full_reset = 0
        self.state.user.active.status = constants.PARALYZED
        self.answer(4, branch="prevented")  # fully paralysed
        self.state = self.battle_loop._state.new_state
        self.state.user.active.status = constants.PARALYZED
        self.answer(5, branch="hit")  # paralysed, but it moved

    def test_outside_hisui_it_waits_then_offers_at_the_next_battle(self):
        self.set_counter(19)
        self.driver.set_setting("misc.active_region", "Johto")
        self.answer(20)
        # Wyrdeer needs the uses, not the move: forgetting Bash keeps the offer.
        self.player.attacks = ["splash"]
        with self.db.pokemon_reward_transaction(self.player.individual_id) as record:
            record["attacks"] = ["splash"]
        self.driver.set_setting("misc.active_region", "Hisui")
        self.driver.encounter()
        self.driver.set_enemy(species="Snorlax", level=80, moves=["splash"])
        self.answer(20, prompts=1, branch="likeliest")
        self.answer(20, branch="likeliest")

    def test_progress_survives_a_catch_and_a_faint(self):
        # Both battle endings re-save the main Pokémon's whole record.
        self.set_counter(5)
        self.driver.set_setting("battle.automatic_battle", 1)  # auto-catch
        self.state.opponent.active.hp = 1
        self.answer(6)

        self.driver.set_enemy(species="Snorlax", level=100, moves=["gigaimpact"])
        self.player.hp = self.player.current_hp = 1
        self.answer(7)  # A good review: Snorlax does not strike back.
        # On "again" the faster Snorlax strikes first: Stantler faints before
        # it can use Bash, so nothing counts.
        events = self.answer(7, grade="again", branch="prevented")
        self.assertIn(("faint", "main"), [(e["type"], e.get("who")) for e in events])

    def test_a_level_up_on_the_twentieth_use_offers_only_once(self):
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        self.set_counter(19)
        self.driver.set_setting("misc.active_region", "Hisui")
        self.driver.set_setting("battle.automatic_battle", 2)
        old_level = self.player.level
        # The save holds the progress a defeat adds to; one more point levels up.
        cost = find_experience_for_level(self.player.growth_rate, old_level)
        with self.db.pokemon_reward_transaction(self.player.individual_id) as record:
            record["xp"] = cost
        self.player.xp = cost
        self.driver.services.enemy_pokemon.base_experience = 1
        self.state.opponent.active.hp = 1
        self.answer(20, prompts=1)
        self.assertEqual(self.player.level, old_level + 1)

    def test_a_busy_database_never_blocks_and_the_use_is_saved_later(self):
        self.set_counter(18)
        self.driver.set_setting("misc.active_region", "Hisui")
        add = self.db.add_pokemon_evo_condition
        refused = []

        def while_another_writer_holds_the_lock(*args, **kwargs):
            other = sqlite3.connect(self.db.db_path)
            try:
                other.execute("BEGIN IMMEDIATE")
                result = add(*args, **kwargs)
            finally:
                other.rollback()
                other.close()
            refused.append(result)
            return result

        with patch.object(
            self.db, "add_pokemon_evo_condition", while_another_writer_holds_the_lock
        ):
            events = self.play()
            self.assertEqual(self.offers(events), [])
            events = self.play()  # The 20th, counting the one still unsaved.
        # Each turn retries the unsaved use first, then adds the new one.
        self.assertEqual(refused, [False, False, False])
        self.assertEqual(
            self.offers(events), [(self.player.individual_id, STANTLER, WYRDEER)]
        )
        self.assertEqual(
            self.db.get_pokemon(self.player.individual_id)["evo_condition"], 18
        )

        # The next turn saves both uses, whatever move it plays.
        self.player.attacks = ["splash"]
        self.play("likeliest")
        self.assertEqual(
            self.db.get_pokemon(self.player.individual_id)["evo_condition"], 20
        )
        self.assertEqual(self.player.evo_condition, 20)

    def test_a_companion_switch_on_the_twentieth_use_still_offers_it(self):
        from Ankimon.functions import smart_team_switch

        self.set_counter(19)
        self.driver.set_setting("misc.active_region", "Hisui")
        self.driver.set_setting("battle.smart_battle", True)
        self.driver.set_setting("battle.automatic_battle", 2)
        stantler = self.player.individual_id
        pikachu = dict(self.db.get_pokemon(stantler))
        pikachu.update(
            individual_id=str(uuid.uuid4()),
            name="pikachu",
            id=25,
            attacks=["thunderbolt"],
            level=25,
        )
        pikachu.pop("evo_condition", None)
        self.db.save_pokemon(pikachu)
        self.db.save_team(
            [{"individual_id": stantler}, {"individual_id": pikachu["individual_id"]}]
        )
        self.state.opponent.active.hp = 1
        with patch.object(
            smart_team_switch,
            "pick_best",
            lambda *args, **kwargs: pikachu["individual_id"],
        ):
            events = self.play()
        # Winning switched in Pikachu; the offer still goes to the Stantler.
        self.assertEqual(self.player.individual_id, pikachu["individual_id"])
        self.assertEqual(self.offers(events), [(stantler, STANTLER, WYRDEER)])
        self.assertEqual(self.db.get_pokemon(stantler)["evo_condition"], 20)
        self.assertNotIn("evo_condition", self.db.get_pokemon(pikachu["individual_id"]))


class StantlerBashOnMobile(_StantlerProbe):
    """Mobile reviews count landed uses too, on the same individual's record."""

    def setUp(self):
        super().setUp()
        from Ankimon.functions import mobile_sync
        from harness.fixtures import _species_data

        self.mobile = mobile_sync
        self.wild = _species_data(
            {"species": "Snorlax", "level": 60, "moves": ["splash"]}
        )
        patcher = patch.object(
            mobile_sync, "_generate_encounter", lambda *args, **kwargs: dict(self.wild)
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.reviews = 0
        self.db.save_team([{"individual_id": self.player.individual_id}])

    def queue_a_won_battle(self):
        """Only a battle that ends can be saved: a weaker Snorlax, reviews to spare."""
        self.wild["level"] = 12
        self.queue(40)

    def queue(self, count):
        reviews = []
        for _ in range(count):
            self.reviews += 1
            reviews.append(
                {
                    "id": 1_760_000_000_000 + self.reviews,
                    "cid": 7,
                    "ease": 3,
                    "time": 900,
                    "type": 1,
                }
            )
        self.assertEqual(self.db.queue_mobile_battles(reviews), count)

    def preview(self):
        s = self.driver.services
        replay = self.mobile.resolve_next(
            self.player.individual_id,
            self.db,
            s.settings,
            s.tracker,
            s.trainer_card,
            self.player,
            day_cutoff=1,
        )
        outcome = replay["current_pending_outcome"]
        return outcome, outcome["move_uses"].get(
            self.player.individual_id, [STANTLER, 0]
        )[1]

    def commit(self, outcome):
        s = self.driver.services
        return self.mobile.commit_replay_outcome(
            "defeat",
            outcome,
            self.db,
            s.settings,
            s.trainer_card,
            self.player,
        )

    def saved(self):
        return self.db.get_pokemon(self.player.individual_id).get("evo_condition")

    def test_a_mobile_replay_completes_the_count_and_the_next_battle_offers_it(self):
        self.driver.set_setting("misc.active_region", "Hisui")
        self.queue_a_won_battle()
        outcome, uses = self.preview()
        self.assertGreater(uses, 0)
        self.set_counter(20 - uses)

        result = self.commit(outcome)
        self.assertTrue(result["success"], result)
        self.assertEqual(self.saved(), 20)
        self.assertEqual(self.player.evo_condition, 20)
        # Replaying the same preview again awards nothing.
        self.assertTrue(self.commit(outcome)["stale"])
        self.assertEqual(self.saved(), 20)

        self.driver.encounter()
        self.driver.set_enemy(species="Snorlax", level=80, moves=["splash"])
        self.answer(20, prompts=1, branch="likeliest")
        self.answer(20, branch="likeliest")

    def test_a_bulk_resolve_counts_landed_uses(self):
        s = self.driver.services
        self.set_counter(3)

        def resolve_all(limit=None):
            result = self.mobile.resolve_all(
                self.db,
                s.settings,
                s.tracker,
                s.trainer_card,
                self.player,
                day_cutoff=1,
                limit=limit,
            )
            self.assertTrue(result["success"], result)

        # Four reviews can't beat this Snorlax. The battle waits, and so do its uses.
        self.queue(4)
        self.assertGreater(self.preview()[1], 0)
        resolve_all()
        self.assertEqual(self.saved(), 3)
        self.assertEqual(self.db.get_pending_mobile_count(), 4)

        self.queue_a_won_battle()
        outcome, uses = self.preview()  # the bulk run replays this very battle
        battle = len(outcome["review_ids"])
        # The paused level-60 Snorlax is kept across syncs (#1211), and
        # add_move_uses caps Stantler's evolution counter at 20.
        expected = min(20, 3 + uses)
        resolve_all(limit=battle)
        self.assertEqual(self.saved(), expected)
        self.assertEqual(self.player.evo_condition, expected)
        self.assertEqual(self.db.get_pending_mobile_count(), 44 - battle)

    def test_a_refused_desktop_use_and_a_mobile_replay_add_up(self):
        self.set_counter(5)
        add = self.db.add_pokemon_evo_condition

        def while_another_writer_holds_the_lock(*args, **kwargs):
            other = sqlite3.connect(self.db.db_path)
            try:
                other.execute("BEGIN IMMEDIATE")
                return add(*args, **kwargs)
            finally:
                other.rollback()
                other.close()

        with patch.object(
            self.db, "add_pokemon_evo_condition", while_another_writer_holds_the_lock
        ):
            self.play()
        self.assertEqual((self.saved(), self.player.evo_condition), (5, 5))

        self.queue_a_won_battle()
        outcome, uses = self.preview()
        self.assertTrue(self.commit(outcome)["success"])
        self.assertEqual(self.saved(), 5 + uses)

        # The next desktop turn saves the refused use on top.
        self.player.attacks = ["splash"]
        self.play("likeliest")
        self.assertEqual(self.saved(), 5 + uses + 1)
        self.assertEqual(self.player.evo_condition, 5 + uses + 1)


if __name__ == "__main__":
    unittest.main()
