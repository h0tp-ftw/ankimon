"""The engine's per-branch report of whether the player's tracked move was used and hit.

Move-use evolutions (Stantler -> Wyrdeer) count a turn only when the move lands
(functions/condition_evolutions.py). The engine marks that on each simulated
branch; this checks the marks against the real engine's own probabilities.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class MoveUseMarkers(unittest.TestCase):
    def setUp(self):
        self.driver = Driver(
            seed={"main": {"species": "Stantler", "level": 25, "moves": ["Psyshield Bash"]}},
            first_encounter=False,
            settings_overrides={"battle.review_based_damage": False},
        )
        from Ankimon import poke_engine_hooks as bridge
        from Ankimon.poke_engine_hooks.patches import moves as move_patches
        from Ankimon.poke_engine import constants
        from Ankimon.poke_engine.config import ShowdownConfig

        self.bridge = bridge
        self.move_patches = move_patches
        self.constants = constants
        calc = patch.object(ShowdownConfig, "damage_calc_type", "average")
        calc.start()
        self.addCleanup(calc.stop)
        self.set_enemy("Snorlax", 30, ["splash"])

    def set_enemy(self, species, level, moves):
        self.driver.set_enemy(species=species, level=level, moves=moves)
        services = self.driver.services
        self.state = self.bridge.State(
            self.bridge.reset_side(services.main_pokemon.to_poke_engine_Pokemon()),
            self.bridge.reset_side(services.enemy_pokemon.to_poke_engine_Pokemon()),
            None,
            None,
            False,
        )

    def outcomes(self, user_move="psyshieldbash", enemy_move="splash", tracked=True):
        mutator = self.bridge.StateMutator(self.state)
        if tracked:
            self.bridge._track_user_move(mutator, "psyshieldbash")
        return self.bridge.get_all_state_instructions(mutator, user_move, enemy_move)

    def chances(self, **kwargs):
        """P(used), P(hit) over every branch of one turn."""
        outcomes = self.outcomes(**kwargs)
        used = sum(o.percentage for o in outcomes if self.bridge._USER_MOVE_USED in o.instructions)
        hit = sum(o.percentage for o in outcomes if self.bridge._USER_MOVE_HIT in o.instructions)
        for outcome in outcomes:
            if self.bridge._USER_MOVE_HIT in outcome.instructions:
                self.assertIn(self.bridge._USER_MOVE_USED, outcome.instructions)
            for marker in self.bridge._USER_MOVE_MARKERS:
                self.assertLessEqual(outcome.instructions.count(marker), 1)
        return round(used, 3), round(hit, 3)

    def test_a_used_bash_hits_nine_times_in_ten(self):
        self.assertEqual(self.chances(), (1.0, 0.9))

    def test_protect_blocks_the_hit_but_the_move_was_used(self):
        self.assertEqual(self.chances(enemy_move="protect"), (1.0, 0.0))

    def test_full_paralysis_is_no_use(self):
        self.state.user.active.status = self.constants.PARALYZED
        self.assertEqual(self.chances(), (0.75, 0.675))

    def test_fainting_before_moving_is_no_use(self):
        self.set_enemy("Jolteon", 80, ["thunderbolt"])
        self.state.user.active.hp = 1
        self.assertEqual(self.chances(enemy_move="thunderbolt"), (0.0, 0.0))

    def test_other_moves_and_unarmed_turns_carry_no_markers(self):
        for outcomes in (
            self.outcomes(user_move="tackle"),
            self.outcomes(tracked=False),
        ):
            for outcome in outcomes:
                for marker in self.bridge._USER_MOVE_MARKERS:
                    self.assertNotIn(marker, outcome.instructions)

    def test_an_older_pre_move_hook_still_reports_uses(self):
        # An in-process reload keeps the pre-move hook it found (it is guarded by
        # a flag, not a version). Model one that never marks a use: the
        # versioned damage wrapper still does, for every strike it resolves.
        with patch.object(self.move_patches, "_charging_turn", lambda move: True):
            self.assertEqual(self.chances(), (1.0, 0.9))

    def simulate(self, branch, track_move="psyshieldbash", user_move="psyshieldbash", state=None):
        bridge = self.bridge
        original = bridge.random.choices

        def choose(outcomes, weights=None, *, k=1):
            if not outcomes or not hasattr(outcomes[0], "percentage"):
                return original(outcomes, weights=weights, k=k)
            pick = {
                "hit": lambda o: bridge._USER_MOVE_HIT in o.instructions,
                "miss": lambda o: bridge._USER_MOVE_USED in o.instructions
                and bridge._USER_MOVE_HIT not in o.instructions,
                "any": lambda o: True,
            }[branch]
            return [max((o for o in outcomes if pick(o)), key=lambda o: o.percentage)]

        services = self.driver.services
        with patch.object(bridge.random, "choices", choose):
            info = bridge.simulate_battle_with_poke_engine(
                services.main_pokemon, services.enemy_pokemon, user_move, "splash",
                0 if state else 1, state, None, track_move=track_move,
            )[0]
        for instruction in info["instructions"]:
            self.assertFalse(str(instruction[0]).startswith("_ankimon_user_move"), info)
        return info["user_move"], info["user_move_used"], info["user_move_hit"], info["user_move_landed"]

    def test_simulate_reports_and_strips_the_markers(self):
        self.assertEqual(self.simulate("hit"), ("psyshieldbash", True, True, True))
        self.assertEqual(self.simulate("miss"), ("psyshieldbash", True, False, False))
        self.assertEqual(
            self.simulate("any", track_move=None), ("psyshieldbash", False, False, False)
        )

    def test_a_fainted_target_is_never_struck(self):
        services = self.driver.services
        state = self.bridge.prepare_battle_state(
            services.main_pokemon, services.enemy_pokemon, None, 1
        )
        state.opponent.active.hp = 0
        self.assertEqual(self.simulate("any", state=state), ("splash", False, False, False))

    def test_a_status_move_lands_when_it_is_used(self):
        self.driver.services.main_pokemon.attacks = ["swordsdance"]
        self.assertEqual(
            self.simulate("any", track_move="Swords Dance", user_move="swordsdance"),
            ("swordsdance", True, False, True),
        )


if __name__ == "__main__":
    unittest.main()
