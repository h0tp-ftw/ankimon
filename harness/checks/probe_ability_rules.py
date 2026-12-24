"""The abilities the pinned engine handled only partly do what the games say.

One check per rule (some rules are shared by several abilities) from the audit
of 31 half-implemented abilities. Every check drives the real battle engine
through the bridge, so Ankimon's patches are in force, and reads what a turn
leaves behind. ``test_neutralizing_gas_reaches_every_ability`` runs one
scenario per ability with Neutralizing Gas across the field and expects the
Pokémon to behave as if it had no ability at all.

The rules follow Pokémon Showdown's simulator. Every simulated turn also has to
leave the battle it was given exactly as it was: the bridge applies the outcome
it picks to that same battle.
"""

import copy
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
# Tier-1 probe even under a Python with Qt installed.
sys.modules["aqt"] = None
sys.modules["PyQt6"] = None

from harness.bootstrap import bootstrap

_PROFILE = tempfile.TemporaryDirectory(prefix="ankimon_ability_rules_")
bootstrap(_PROFILE.name)

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine_hooks.ankimon_mechanics import _review_damage_fallback
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.battle import Pokemon as BattlePokemon
from Ankimon.poke_engine.config import ShowdownConfig

# --- Building and running real engine turns ---------------------------------------

H = 1000  # max HP: large, so damage ratios are not lost to integer rounding
GAS = "neutralizinggas"
ATK = constants.ATTACK
DEF = constants.DEFENSE
SPA = constants.SPECIAL_ATTACK
SPD = constants.SPECIAL_DEFENSE
SPE = constants.SPEED
USER, FOE = "user", "opponent"


def mon(ability=None, types=None, hp=H, speed=100, item=None, status=None):
    p = bridge.Pokemon.from_state_pokemon_dict(BattlePokemon("mew", 50).to_dict())
    p.types = [t.lower() for t in (types or p.types)]
    p.ability = ability
    p.item = item
    p.maxhp = H
    p.hp = hp
    p.attack = p.special_attack = 300
    p.defense = p.special_defense = 100
    p.speed = speed
    p.status = status
    return p


def frail(ability=None, **kwargs):
    """A Pokémon every hit hurts, so that only Sturdy can keep it up."""
    p = mon(ability=ability, speed=1, **kwargs)
    p.defense = p.special_defense = 1
    return p


def minior(species, hp=H, speed=None):
    """A Minior with the real stats of its species, able to change form."""
    p = bridge.Pokemon.from_state_pokemon_dict(BattlePokemon(species, 50).to_dict())
    p.types = [t.lower() for t in p.types]
    p.ability = "shieldsdown"
    p.maxhp = H
    p.hp = hp
    if speed is not None:
        p.speed = speed
    return p


def state(user, opponent, weather=None):
    st = bridge._AnkimonEngineState(
        bridge.reset_side(user), bridge.reset_side(opponent), weather, None, False
    )
    st._ankimon_booster_sides = set()
    st._ankimon_bench_items = {}
    return st


def everything_in(st):
    """Every value the engine can read from ``st``, to compare two battles by."""
    sides = []
    for side in (st.user, st.opponent):
        active = side.active
        values = {name: copy.deepcopy(getattr(active, name)) for name in type(active).__slots__}
        conditions = {name: count for name, count in side.side_conditions.items() if count}
        sides.append((values, conditions, side.wish, side.future_sight))
    return sides, st.weather, st.field, st.trick_room


def outcomes(st, user_move, opponent_move):
    """[(probability, resulting state)] for one turn."""
    results = []
    live = copy.deepcopy(st)
    before = everything_in(live)
    found = bridge.get_all_state_instructions(bridge.StateMutator(live), user_move, opponent_move)
    if everything_in(live) != before:
        raise AssertionError(f"{user_move} / {opponent_move} changed the live battle")
    for outcome in found:
        after = copy.deepcopy(st)
        bridge.StateMutator(after).apply(outcome.instructions)
        results.append((outcome.percentage, after))
    return results


def simulate(user, opponent, user_move, opponent_move="splash", weather=None):
    """(instructions, resulting state) per outcome, as ``outcomes`` for one turn."""
    st = state(copy.deepcopy(user), copy.deepcopy(opponent), weather)
    mutator = bridge.StateMutator(copy.deepcopy(st))
    mutator.review_based_damage_multiplier = 2.0
    return mutator, bridge.get_all_state_instructions(mutator, user_move, opponent_move)


def damage(attacker, defender, move, weather=None):
    """Expected damage the user's ``move`` deals the opponent, who does nothing."""
    before = defender.hp
    return sum(p * (before - s.opponent.active.hp) for p, s in outcomes(state(attacker, defender, weather), move, "splash"))


def ratio(move, ability):
    """Damage the user's ``move`` deals with ``ability`` divided by without it."""
    plain = damage(mon(speed=200), mon(), move)
    return damage(mon(ability=ability, speed=200), mon(), move) / plain


def stage(pokemon, stat):
    return pokemon.get_boost_from_boost_string(stat)


def taken(pokemon):
    return H - pokemon.hp


class Rules(unittest.TestCase):
    def setUp(self):
        calc = mock.patch.object(ShowdownConfig, "damage_calc_type", "average")
        calc.start()
        self.addCleanup(calc.stop)

    # --- Reading a turn -------------------------------------------------------------

    @staticmethod
    def active(after, side):
        return getattr(after, side).active

    def turn(self, user, foe, user_move, foe_move="splash", weather=None):
        return outcomes(state(copy.deepcopy(user), copy.deepcopy(foe), weather), user_move, foe_move)

    def seen(self, turn, side, read):
        """Every value ``read`` returns over a turn's outcomes."""
        return {read(self.active(after, side)) for _, after in turn}

    def hp(self, turn, side):
        return self.seen(turn, side, lambda p: p.hp)

    def lost(self, turn, side):
        return self.seen(turn, side, taken)

    def stage(self, turn, side, stat):
        return self.seen(turn, side, lambda p: stage(p, stat))

    def volatiles(self, turn, side):
        return self.seen(turn, side, lambda p: frozenset(p.volatile_status))

    def status(self, turn, side):
        return self.seen(turn, side, lambda p: p.status)

    @staticmethod
    def behind_a_substitute(pokemon):
        pokemon.volatile_status.add("substitute")
        return pokemon

    def assertRatio(self, want, got, delta=0.02, msg=None):
        self.assertAlmostEqual(got / want, 1.0, delta=delta, msg=msg or f"{got} is not {want}")

    @staticmethod
    def holder(ability):
        return mon(ability=ability, speed=1)

    # --- Moves that never reach their target ----------------------------------------

    def test_armortail_and_queenlymajesty_stop_priority_aimed_at_the_holder(self):
        for ability in ("armortail", "queenlymajesty"):
            with self.subTest(ability=ability):
                holder = self.holder(ability)
                for move in ("quickattack", "extremespeed", "machpunch", "iceshard"):
                    self.assertEqual(damage(mon(speed=200), holder, move), 0, move)
                    self.assertGreater(
                        damage(mon(speed=200, ability=GAS), holder, move), 0, f"{move} under gas"
                    )
                    self.assertGreater(
                        damage(mon(speed=200, ability="moldbreaker"), holder, move), 0, f"{move} with Mold Breaker"
                    )
                # Priority the user's ability or the terrain adds counts as well.
                turn = self.turn(mon(ability="prankster", speed=200), holder, "thunderwave")
                self.assertEqual(self.status(turn, FOE), {None})
                self.assertEqual(damage(mon(ability="galewings", speed=200), holder, "acrobatics"), 0)
                self.assertGreater(
                    damage(mon(ability="galewings", speed=200, hp=900), holder, "acrobatics"), 0, "not at full HP"
                )
                self.assertEqual(damage(mon(ability="triage", speed=200), holder, "drainingkiss"), 0)
                # A two-turn move is aimed at the holder only once it comes down.
                flyer = mon(ability="galewings", speed=200)
                turn = self.turn(flyer, holder, "fly")
                self.assertEqual(self.volatiles(turn, USER), {frozenset({"fly"})})
                flyer.volatile_status.add("fly")
                self.assertEqual(self.hp(self.turn(flyer, holder, "fly"), FOE), {H})
                grassy = state(mon(speed=200), copy.deepcopy(holder))
                grassy.field = constants.GRASSY_TERRAIN
                self.assertEqual({s.opponent.active.hp for _, s in outcomes(grassy, "grassyglide", "splash")}, {H})
                # A stopped move is not a miss.
                policy = mon(item="blunderpolicy", speed=200)
                self.assertEqual(self.stage(self.turn(policy, holder, "quickattack"), USER, SPE), {0})
                # What the opponent does to itself is not aimed at the holder.
                turn = self.turn(mon(ability="prankster", speed=200), holder, "swordsdance")
                self.assertEqual(self.stage(turn, USER, ATK), {2})
                turn = self.turn(mon(speed=200), holder, "protect", "endure")
                self.assertEqual({after.user.side_conditions["protect"] for _, after in turn}, {1})
                turn = self.turn(mon(speed=200), holder, "nastyplot")
                self.assertEqual(self.stage(turn, USER, SPA), {2})
                # Nor is what the holder uses itself.
                self.assertGreater(damage(holder, mon(speed=1), "quickattack"), 0)

    def test_good_as_gold_stops_status_moves_aimed_at_the_holder(self):
        holder = mon(ability="goodasgold", speed=1, item="leftovers")
        for move in ("thunderwave", "toxic", "taunt", "leechseed", "willowisp", "trick"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.status(turn, FOE), {None})
                self.assertEqual(self.volatiles(turn, FOE), {frozenset()})
                self.assertEqual(self.seen(turn, FOE, lambda p: p.item), {"leftovers"})
        self.assertGreater(damage(mon(speed=200), self.holder("goodasgold"), "tackle"), 0, "attacks still land")
        # The opponent's status moves on itself still work.
        turn = self.turn(mon(speed=200), holder, "swordsdance")
        self.assertEqual(self.stage(turn, USER, ATK), {2})
        turn = self.turn(mon(speed=200), holder, "nastyplot")
        self.assertEqual(self.stage(turn, USER, SPA), {2})
        turn = self.turn(mon(speed=200), holder, "protect")
        self.assertEqual({after.user.side_conditions["protect"] for _, after in turn}, {1})
        turn = self.turn(mon(speed=200, hp=400), holder, "recover")
        self.assertEqual(self.hp(turn, USER), {900.0}, "half of the max HP back")
        # A Ghost's Curse is aimed at the holder; anyone else's raises the user's own stats.
        turn = self.turn(mon(types=["ghost"], speed=200), holder, "curse")
        self.assertEqual(self.volatiles(turn, FOE), {frozenset()})
        turn = self.turn(mon(types=["normal"], speed=200), holder, "curse")
        self.assertEqual(self.stage(turn, USER, ATK), {1})
        for ability in (GAS, "moldbreaker", "teravolt", "turboblaze"):
            with self.subTest(attacker=ability):
                turn = self.turn(mon(speed=200, ability=ability), holder, "thunderwave")
                self.assertIn("par", self.status(turn, FOE))

    def test_oblivious_and_own_tempo_keep_their_statuses_off(self):
        for ability, move, status in (
            ("oblivious", "taunt", "taunt"),
            ("oblivious", "attract", "attract"),
            ("owntempo", "confuseray", "confusion"),
        ):
            with self.subTest(ability=ability, move=move):
                turn = self.turn(mon(speed=200), mon(), move)
                self.assertTrue(any(status in seen for seen in self.volatiles(turn, FOE)), "without the ability")
                turn = self.turn(mon(speed=200), self.holder(ability), move)
                self.assertEqual(self.volatiles(turn, FOE), {frozenset()})

    def test_a_stopped_move_still_gives_protean_its_type(self):
        for foe, move, wanted in (("goodasgold", "toxic", "poison"), (None, "dreameater", "psychic")):
            with self.subTest(move=move):
                user = mon(ability="protean", types=["water", "dark"], speed=200)
                turn = self.turn(user, mon(ability=foe), move)
                self.assertEqual(self.seen(turn, USER, lambda p: tuple(p.types)), {(wanted,)})

    def test_a_stopped_attack_is_still_an_attack_its_user_chose(self):
        def aegislash():
            user = bridge.Pokemon.from_state_pokemon_dict(BattlePokemon("aegislash", 50).to_dict())
            user.types, user.ability, user.speed = ["steel", "ghost"], "stancechange", 200
            return user

        for ability in ("queenlymajesty", "armortail"):
            with self.subTest(stopped_by=ability):
                turn = self.turn(aegislash(), self.holder(ability), "shadowsneak")
                self.assertEqual(self.hp(turn, FOE), {H})
                reached = self.turn(aegislash(), self.holder("leafguard"), "shadowsneak")
                self.assertEqual(
                    self.seen(turn, USER, lambda p: (p.attack, p.defense)),
                    self.seen(reached, USER, lambda p: (p.attack, p.defense)),
                    "Stance Change comes first",
                )
        # Only the player's own hits grow with the review, not poison.
        for ability, move in (("flashfire", "ember"), ("windrider", "gust"), ("armortail", "quickattack")):
            with self.subTest(turned_away_by=ability):
                poisoned = mon(ability=ability, status="psn", speed=1)
                mutator, found = simulate(mon(speed=200), poisoned, move)
                losses = [
                    step[2]
                    for outcome in found
                    for step in _review_damage_fallback(mutator, outcome.instructions)
                    if step[:2] == (constants.MUTATOR_DAMAGE, FOE)
                ]
                self.assertEqual(losses, [H // 8])

    # --- What reaches its target -----------------------------------------------------

    def test_a_status_move_that_is_stopped_does_nothing(self):
        def left(turn):
            return {
                (p.hp, p.status, p.item, frozenset(p.volatile_status), tuple(stage(p, s) for s in (ATK, DEF, SPA, SPD, SPE)))
                for p in (self.active(s, FOE) for _, s in turn)
            }

        def target(ability=None, types=("normal",), volatile=None, speed=1):
            found = mon(ability=ability, types=list(types), speed=speed)
            if volatile:
                found.volatile_status.add(volatile)
            return found

        moves = ("leechseed", "confuseray", "taunt", "encore", "yawn", "swagger", "toxic", "growl", "partingshot", "trick")
        for move in moves:
            user = mon(types=["normal"], item="lifeorb" if move == "trick" else None)
            prankster = mon(ability="prankster", types=["normal"], item=user.item, speed=200)
            works = left(self.turn(user, target(), move))
            idle = left(self.turn(user, target(), "splash"))
            self.assertNotEqual(works, idle, move)
            for name, turn, wanted in (
                ("Protect", self.turn(user, target(speed=300), move, "protect"), idle),
                ("Detect", self.turn(user, target(speed=300), move, "detect"), idle),
                ("Baneful Bunker", self.turn(user, target(speed=300), move, "banefulbunker"), idle),
                ("Spiky Shield", self.turn(user, target(speed=300), move, "spikyshield"), idle),
                ("Silk Trap", self.turn(user, target(speed=300), move, "silktrap"), works),
                ("Obstruct", self.turn(user, target(speed=300), move, "obstruct"), works),
                (
                    "underground",
                    self.turn(user, target(volatile="dig"), move),
                    left(self.turn(user, target(volatile="dig"), "splash")),
                ),
                ("Prankster", self.turn(prankster, target(), move), works),
                (
                    "Prankster into a Dark type",
                    self.turn(prankster, target(types=["dark"]), move),
                    left(self.turn(prankster, target(types=["dark"]), "splash")),
                ),
            ):
                with self.subTest(move=move, into=name):
                    self.assertEqual(left(turn), wanted)
        for hidden in ("dig", "fly", "dive", "phantomforce", "shadowforce"):
            with self.subTest("No Guard reaches everywhere", hidden=hidden):
                turn = self.turn(mon(ability="noguard", speed=200), target(volatile=hidden), "growl")
                self.assertEqual(self.stage(turn, FOE, ATK), {-1})
                turn = self.turn(mon(speed=200), target("noguard", volatile=hidden), "growl")
                self.assertEqual(self.stage(turn, FOE, ATK), {-1})
        for types, status in ((["poison"], "tox"), (["normal"], None)):
            turn = self.turn(mon(types=types, speed=200), target(volatile="fly"), "toxic")
            self.assertIn(status, self.status(turn, FOE))
        turn = self.turn(mon(types=["normal"], speed=200), target("soundproof"), "supersonic")
        self.assertEqual(self.volatiles(turn, FOE), {frozenset()})
        turn = self.turn(mon(speed=1), target(speed=200), "swordsdance", "protect")
        self.assertEqual(self.stage(turn, USER, ATK), {2}, "a move of one's own is not stopped")
        turn = self.turn(mon(speed=1), target(speed=200), "whirlwind", "protect")
        self.assertTrue(turn)
        turn = self.turn(mon(speed=1), mon(speed=200), "memento", "silktrap")
        self.assertEqual((self.hp(turn, USER), self.stage(turn, FOE, ATK)), ({0}, {-2}))

    def test_a_dark_type_stops_only_the_prankster_moves_aimed_at_it(self):
        user, dark = mon(ability="prankster", hp=500), mon(types=["dark"])
        self.assertEqual(self.stage(self.turn(user, dark, "swordsdance"), USER, ATK), {2})
        self.assertEqual(self.stage(self.turn(user, dark, "growl"), FOE, ATK), {0})
        self.assertEqual(self.hp(self.turn(user, dark, "recover"), USER), {H})
        turn = self.turn(user, dark, "spikes")
        self.assertEqual({s.opponent.side_conditions["spikes"] for _, s in turn}, {1})
        self.assertEqual({s.weather for _, s in self.turn(user, dark, "raindance")}, {constants.RAIN})

    def test_fixed_damage_does_not_reach_underground_either(self):
        for move in ("seismictoss", "nightshade", "superfang", "endeavor", "painsplit", "sonicboom", "dragonrage"):
            with self.subTest(move=move):
                hidden = mon(types=["water"], speed=1)
                self.assertLess(min(self.hp(self.turn(mon(speed=200, hp=400), hidden, move), FOE)), H)
                hidden.volatile_status.add("dig")
                turn = self.turn(mon(speed=200, hp=400), hidden, move)
                self.assertEqual((self.hp(turn, FOE), self.hp(turn, USER)), ({H}, {400}))
                turn = self.turn(mon(ability="noguard", speed=200, hp=400), hidden, move)
                self.assertNotEqual(self.hp(turn, FOE), {H}, "No Guard reaches it")

    def test_fixed_damage_that_cannot_hurt_the_target_costs_its_user_nothing(self):
        for move, immune, item in (
            ("finalgambit", "ghost", None), ("seismictoss", "ghost", "lifeorb"), ("nightshade", "normal", "lifeorb"),
        ):
            with self.subTest(move=move):
                turn = self.turn(mon(types=["water"], speed=200, item=item), mon(types=[immune], speed=1), move)
                self.assertEqual((self.hp(turn, USER), self.hp(turn, FOE)), ({H}, {H}))
        turn = self.turn(mon(types=["water"], speed=200, hp=300), mon(types=["water"], speed=1), "finalgambit")
        self.assertEqual((self.hp(turn, USER), self.hp(turn, FOE)), ({0}, {700}))

    # --- Stat stages ----------------------------------------------------------------

    def test_clear_body_and_friends_refuse_only_what_others_cause(self):
        for ability in ("clearbody", "fullmetalbody", "whitesmoke"):
            with self.subTest(ability=ability):
                holder = mon(ability=ability, speed=200)
                turn = self.turn(holder, mon(), "closecombat")
                self.assertEqual(self.stage(turn, USER, DEF), {-1})
                self.assertEqual(self.stage(turn, USER, SPD), {-1})
                turn = self.turn(holder, mon(), "superpower")
                self.assertEqual(self.stage(turn, USER, ATK), {-1})
                holder = self.holder(ability)
                turn = self.turn(mon(speed=200), holder, "growl")
                self.assertEqual(self.stage(turn, FOE, ATK), {0})
                turn = self.turn(mon(speed=200, ability=GAS), holder, "growl")
                self.assertEqual(self.stage(turn, FOE, ATK), {-1})

    def test_a_substitute_does_not_undo_the_holders_protection(self):
        holders = [mon(ability=a, speed=1) for a in ("clearbody", "fullmetalbody", "whitesmoke")]
        for holder in (*holders, mon(item="clearamulet", speed=1)):
            shielded = self.behind_a_substitute(holder)
            for move, stat in (("growl", ATK), ("screech", DEF), ("leer", DEF), ("crunch", DEF), ("icywind", SPE)):
                with self.subTest(holder=holder.ability or holder.item, move=move):
                    turn = self.turn(mon(speed=200), shielded, move)
                    self.assertEqual(self.stage(turn, FOE, stat), {0})
        cutter = self.behind_a_substitute(self.holder("hypercutter"))
        self.assertEqual(self.stage(self.turn(mon(speed=200), cutter, "growl"), FOE, ATK), {0})

    def test_what_the_opponent_turns_back_on_a_moves_user_is_the_opponents_doing(self):
        """Tangling Hair, Silk Trap and Magic Bounce reach the attacker through its own move."""
        hair, bounce = mon(ability="tanglinghair", speed=1), mon(ability="magicbounce", speed=1)
        cases = (
            ("tangling hair", hair, "tackle", "splash", SPE),
            ("silk trap", mon(speed=1), "tackle", "silktrap", SPE),
            ("magic bounce", bounce, "growl", "splash", ATK),
        )
        for name, foe, move, answer, stat in cases:
            for user, wanted in (
                (mon(speed=200), -1),
                (mon(ability="clearbody", speed=200), 0),
                (mon(ability="whitesmoke", speed=200), 0),
                (mon(ability="fullmetalbody", speed=200), 0),
                (mon(item="clearamulet", speed=200), 0),
                (mon(ability="contrary", speed=200), 1),
                (mon(ability="simple", speed=200), -2),
                (mon(ability="mirrorarmor", speed=200), 0),
            ):
                with self.subTest(by=name, user=user.ability or user.item):
                    turn = self.turn(user, foe, move, answer)
                    self.assertEqual(self.stage(turn, USER, stat), {wanted})
                    back = -1 if user.ability == "mirrorarmor" else 0
                    self.assertEqual(self.stage(turn, FOE, stat), {back})
        for user, move, wanted in (
            (mon(speed=200), "firepunch", -1),
            (mon(speed=200), "earthquake", 0),
            (mon(item="protectivepads", speed=200), "tackle", 0),
        ):
            with self.subTest(move=move, item=user.item):
                self.assertEqual(self.stage(self.turn(user, hair, move), USER, SPE), {wanted}, "contact only")
        turn = self.turn(mon(speed=200), hair, "closecombat")
        self.assertEqual((self.stage(turn, USER, SPE), self.stage(turn, USER, DEF)), ({-1}, {-1}))

    def test_silk_trap_is_the_opponents_doing_whatever_move_springs_it(self):
        for move in ("tackle", "dive", "fly", "dig", "bounce", "counter", "comeuppance"):
            for user in (mon(ability="clearbody"), mon(ability="whitesmoke"), mon(item="clearamulet")):
                with self.subTest(move=move, user=user.ability or user.item):
                    turn = self.turn(user, mon(speed=200), move, "silktrap")
                    self.assertEqual(self.stage(turn, USER, SPE), {0})
        turn = self.turn(mon(ability="clearbody"), mon(speed=200), "curse", "silktrap")
        self.assertEqual(self.stage(turn, USER, SPE), {-1}, "what the user does to itself is no trap")

    def test_a_clear_amulet_that_changed_hands_never_stops_its_holders_own_drops(self):
        turn = self.turn(mon(item="clearamulet", speed=200), mon(item="leftovers"), "trick", "closecombat")
        self.assertEqual(self.seen(turn, FOE, lambda p: (p.item, stage(p, DEF))), {("clearamulet", -1)})

    def test_hyper_cutter_refuses_only_attack_drops(self):
        holder = self.holder("hypercutter")
        turn = self.turn(mon(speed=200), holder, "growl")
        self.assertEqual(self.stage(turn, FOE, ATK), {0})
        turn = self.turn(mon(speed=200), holder, "confide")
        self.assertEqual(self.stage(turn, FOE, SPA), {-1})
        turn = self.turn(mon(speed=200, ability=GAS), holder, "growl")
        self.assertEqual(self.stage(turn, FOE, ATK), {-1})
        turn = self.turn(mon(ability="hypercutter", speed=200), mon(), "closecombat")
        self.assertEqual(self.stage(turn, USER, DEF), {-1})

    def test_simple_doubles_every_stage_change(self):
        user = mon(ability="simple", speed=200)
        turn = self.turn(user, mon(), "swordsdance")
        self.assertEqual(self.stage(turn, USER, ATK), {4})
        turn = self.turn(user, mon(), "closecombat")
        self.assertEqual(self.stage(turn, USER, DEF), {-2})
        self.assertEqual(self.stage(turn, USER, SPD), {-2})
        holder = self.holder("simple")
        turn = self.turn(mon(speed=200), holder, "growl")
        self.assertEqual(self.stage(turn, FOE, ATK), {-2})
        turn = self.turn(mon(speed=200, ability="simple"), mon(ability="cottondown", speed=1), "tackle")
        self.assertEqual(self.stage(turn, USER, SPE), {-2}, "the drop Cotton Down deals it")
        policy = mon(ability="simple", item="blunderpolicy", speed=200)
        turn = self.turn(policy, mon(), "fireblast")
        self.assertEqual({s for s in self.stage(turn, USER, SPE) if s}, {4})
        turn = self.turn(mon(speed=200, ability="intimidate"), holder, "splash", "splash")
        bridge._apply_switch_in_effects(bridge.StateMutator(turn[0][1]), both_enter=True)
        self.assertEqual(stage(self.active(turn[0][1], FOE), ATK), -2)

    def test_a_blunder_policy_waits_for_a_miss(self):
        for ability, raised in ((None, 2), ("simple", 4)):
            with self.subTest(ability=ability):
                policy = mon(ability=ability, item="blunderpolicy", speed=200)
                for move, missable in (("willowisp", True), ("bodyslam", False), ("icebeam", False)):
                    turn = self.turn(policy, mon(), move)
                    self.assertEqual(self.stage(turn, USER, SPE), {0, raised} if missable else {0}, move)
        turn = self.turn(mon(), mon(ability="static", types=["water"], item="blunderpolicy"), "tackle")
        self.assertEqual(self.stage(turn, FOE, SPE), {0}, "Static that does not follow is no miss")

    def test_simple_blunder_policy_never_raises_past_the_stage_limit(self):
        for start, reached in ((0, 4), (3, 6), (4, 6), (5, 6), (6, 6)):
            with self.subTest(start=start):
                policy = mon(ability="simple", item="blunderpolicy", speed=200)
                policy.speed_boost = start
                turn = self.turn(policy, mon(speed=1), "fireblast")
                self.assertEqual(self.stage(turn, USER, SPE), {start} | {reached})
                # What a landed hit would have cost it is no part of the miss.
                for ability in ("cottondown", "tanglinghair"):
                    turn = self.turn(policy, mon(ability=ability, speed=1), "hyperfang")
                    self.assertEqual(self.stage(turn, USER, SPE), {max(start - 2, -6), reached})
                # Without Simple it raises Speed by two, and no further than the limit either.
                policy.ability = None
                turn = self.turn(policy, mon(speed=1), "fireblast")
                self.assertEqual(self.stage(turn, USER, SPE), {start, min(6, start + 2)})

    def test_mirror_armor_reflects_every_drop_another_causes(self):
        for move, drops in (
            ("growl", {ATK: -1}),
            ("charm", {ATK: -2}),
            ("tickle", {ATK: -1, DEF: -1}),
            ("bulldoze", {SPE: -1}),
            ("strengthsap", {ATK: -1}),
        ):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), self.holder("mirrorarmor"), move)
                for stat, landed in drops.items():
                    self.assertEqual(self.stage(turn, FOE, stat), {0}, "on the holder")
                    self.assertEqual(self.stage(turn, USER, stat), {landed}, "back on the source")
        # The source's own ability and held item apply to what comes back at it.
        cases = (
            (mon(speed=200, ability="clearbody"), 0),
            (mon(speed=200, ability="contrary"), 1),
            (mon(speed=200, item="clearamulet"), 0),
            (mon(speed=200, ability="simple"), -2),
        )
        for source, wanted in cases:
            with self.subTest(source=source.ability or source.item):
                turn = self.turn(source, self.holder("mirrorarmor"), "growl")
                self.assertEqual(self.stage(turn, USER, ATK), {wanted})
                self.assertEqual(self.stage(turn, FOE, ATK), {0})
        for ability in ("simple", "contrary"):
            turn = self.turn(mon(speed=200), self.behind_a_substitute(self.holder(ability)), "leer")
            self.assertEqual(self.stage(turn, FOE, DEF), {0}, "a Substitute takes the move for its holder")
        shielded = self.behind_a_substitute(self.holder("mirrorarmor"))
        for move, stat, back in (("leer", DEF, 0), ("growl", ATK, -1), ("playnice", ATK, -1)):
            with self.subTest(behind_a_substitute=move):
                turn = self.turn(mon(speed=200), shielded, move)
                self.assertEqual(self.stage(turn, USER, stat), {back}, "only some moves get past a Substitute")
                self.assertEqual(self.stage(turn, FOE, stat), {0})
        turn = self.turn(mon(speed=200), shielded, "defog")
        self.assertEqual(self.seen(turn, USER, lambda p: p.evasion_boost), {0}, "Defog only clears the field")
        turn = self.turn(mon(speed=200), self.holder("mirrorarmor"), "defog")
        self.assertEqual(self.seen(turn, USER, lambda p: p.evasion_boost), {-1})
        turn = self.turn(mon(ability="infiltrator", speed=200), shielded, "leer")
        self.assertEqual(self.stage(turn, USER, DEF), {-1}, "Infiltrator gets past it with any move")
        breaker = mon(speed=200)
        breaker.attack = 2000
        for move, stat in (("rocktomb", SPE), ("breakingswipe", ATK)):
            with self.subTest(breaks_the_substitute=move):
                turn = self.turn(breaker, shielded, move)
                self.assertIn(frozenset(), self.volatiles(turn, FOE))
                self.assertEqual((self.stage(turn, USER, stat), self.stage(turn, FOE, stat)), ({0}, {0}))
        turn = self.turn(mon(), mon(ability="mirrorarmor", speed=200), "growl", "protect")
        self.assertEqual(self.stage(turn, USER, ATK), {0}, "nothing gets past Protect")
        lowest = self.holder("mirrorarmor")
        lowest.attack_boost = -6
        turn = self.turn(mon(speed=200), lowest, "growl")
        self.assertEqual(self.stage(turn, USER, ATK), {0}, "a stat that can't go lower sends nothing back")
        turn = self.turn(mon(speed=200), mon(ability="mirrorarmor", item="clearamulet", speed=1), "growl")
        self.assertEqual(self.stage(turn, USER, ATK), {0}, "the amulet stops the drop first")
        turn = self.turn(mon(speed=200), mon(ability="mirrorarmor", hp=5, speed=1), "bulldoze")
        self.assertEqual(self.stage(turn, USER, SPE), {0}, "a fainted holder sends nothing back")
        for ability in ("moldbreaker", "teravolt", "turboblaze"):
            with self.subTest(attacker=ability):
                turn = self.turn(mon(speed=200, ability=ability), self.holder("mirrorarmor"), "growl")
                self.assertEqual((self.stage(turn, USER, ATK), self.stage(turn, FOE, ATK)), ({0}, {-1}))

    def test_mementos_user_faints_only_if_the_move_reaches_its_target(self):
        def underground():
            target = mon(speed=200)
            target.volatile_status.add("dig")
            return target

        shielded = self.behind_a_substitute(mon(speed=1))
        cases = (
            ("nothing in the way", None, mon(speed=1), "splash", 0, -2),
            ("Clear Body", None, self.holder("clearbody"), "splash", 0, 0),
            ("Substitute", None, shielded, "splash", H, 0),
            ("Substitute, Infiltrator", "infiltrator", shielded, "splash", 0, -2),
            ("Protect", None, mon(speed=200), "protect", H, 0),
            ("Baneful Bunker", None, mon(speed=200), "banefulbunker", H, 0),
            ("Spiky Shield", None, mon(speed=200), "spikyshield", H, 0),
            ("underground", None, underground(), "splash", H, 0),
            ("Good as Gold", None, self.holder("goodasgold"), "splash", H, 0),
        )
        for name, ability, target, answer, hp, stages in cases:
            with self.subTest(name):
                turn = self.turn(mon(ability=ability), target, "memento", answer)
                self.assertEqual(self.hp(turn, USER), {hp})
                self.assertEqual(self.stage(turn, FOE, ATK), {stages})
                self.assertEqual(self.stage(turn, FOE, SPA), {stages})

        turn = self.turn(mon(speed=1), mon(speed=200), "memento", "memento")
        self.assertEqual((self.hp(turn, USER), self.hp(turn, FOE)), ({H}, {0}), "no one is left to use it on")

    def test_mirror_armor_has_no_one_to_send_memento_back_to(self):
        turn = self.turn(mon(speed=200), self.holder("mirrorarmor"), "memento")
        self.assertEqual(self.hp(turn, USER), {0})
        for side in (USER, FOE):
            self.assertEqual((self.stage(turn, side, ATK), self.stage(turn, side, SPA)), ({0}, {0}), side)
        turn = self.turn(mon(speed=200), mon(speed=1), "memento")
        self.assertEqual((self.stage(turn, FOE, ATK), self.stage(turn, FOE, SPA)), ({-2}, {-2}))

    def test_mirror_armor_reflection_misses_with_the_move(self):
        turn = self.turn(mon(speed=200), self.holder("mirrorarmor"), "screech")
        self.assertEqual(len(turn), 2, "the move still rolls its accuracy")
        self.assertEqual({round(p, 2) for p, _ in turn}, {0.85, 0.15})
        self.assertEqual(self.stage(turn, USER, DEF), {-2, 0}, "the reflection only where it hit")
        self.assertEqual(self.stage(turn, FOE, DEF), {0})

    # --- Reactions to a hit ---------------------------------------------------------

    def test_rattled_raises_speed_for_dark_bug_and_ghost_hits(self):
        holder = self.holder("rattled")
        for move in ("crunch", "darkpulse", "bugbuzz", "shadowball", "hex"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.stage(turn, FOE, SPE), {1})
        for move in ("tackle", "psychic", "airslash"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.stage(turn, FOE, SPE), {0})
        turn = self.turn(mon(speed=200), mon(ability="rattled", hp=5), "crunch")
        self.assertEqual(self.hp(turn, FOE), {0})
        self.assertEqual(self.stage(turn, FOE, SPE), {0}, "a fainted holder gains nothing")
        shielded = self.holder("rattled")
        shielded.volatile_status.add("substitute")
        turn = self.turn(mon(speed=200), shielded, "crunch")
        self.assertEqual(self.stage(turn, FOE, SPE), {0})
        breaker = mon(speed=200)
        breaker.attack = 1000
        turn = self.turn(breaker, shielded, "crunch")
        self.assertEqual(self.stage(turn, FOE, SPE), {0}, "a hit that breaks the Substitute never reaches the holder")
        self.assertEqual(self.volatiles(turn, FOE), {frozenset()}, "the Substitute is still broken")
        turn = self.turn(mon(speed=200), holder, "crunch", "protect")
        self.assertEqual(self.stage(turn, FOE, SPE), {0})
        turn = self.turn(mon(speed=200, ability=GAS), holder, "crunch")
        self.assertEqual(self.stage(turn, FOE, SPE), {0})

    def test_endure_at_one_hp_keeps_hit_reactions_but_not_beast_boost(self):
        holder = mon(ability="cottondown", speed=1, hp=1)
        holder.volatile_status.add("endure")
        turn = self.turn(mon(ability="contrary", speed=200), holder, "crunch")
        self.assertEqual(self.hp(turn, FOE), {1}, "the endured hit leaves nothing behind")
        self.assertEqual(self.stage(turn, USER, SPE), {1}, "Cotton Down's drop, inverted by Contrary")
        turn = self.turn(mon(ability="beastboost", speed=200), holder, "crunch")
        self.assertEqual(self.stage(turn, USER, ATK), {0}, "no Beast Boost for a knockout that never happened")
        turn = self.turn(mon(speed=1), mon(ability="rattled", speed=200, hp=1), "bite", "endure")
        self.assertEqual(self.seen(turn, FOE, lambda p: (p.hp, stage(p, SPE))), {(1, 1)}, "Rattled lives to react")
        turn = self.turn(mon(ability="mirrorarmor", speed=200), holder, "crunch")
        self.assertEqual((self.stage(turn, USER, SPE), self.stage(turn, FOE, SPE)), ({0}, {-1}), "and can be sent it back")

    def test_being_hit_counts_whatever_else_the_move_does(self):
        cases = {
            "stamina": {
                "tackle": {DEF: 1}, "bodyslam": {DEF: 1}, "thunderbolt": {DEF: 1}, "closecombat": {DEF: 1},
                "seismictoss": {DEF: 1}, "dualwingbeat": {DEF: 2}, "bulletseed": {DEF: 3}, "thunderwave": {},
            },
            "justified": {"crunch": {ATK: 1}, "darkpulse": {ATK: 1}, "knockoff": {ATK: 1}, "tackle": {}, "bodyslam": {}},
            "weakarmor": {
                "tackle": {DEF: -1, SPE: 2}, "firepunch": {DEF: -1, SPE: 2}, "closecombat": {DEF: -1, SPE: 2},
                "dualwingbeat": {DEF: -2, SPE: 4}, "darkpulse": {}, "surf": {},
            },
            "steamengine": {"surf": {SPE: 6}, "scald": {SPE: 6}, "flamethrower": {SPE: 6}, "willowisp": {}, "tackle": {}},
            "thermalexchange": {"ember": {ATK: 1}, "firefang": {ATK: 1}, "flamecharge": {ATK: 1}, "scald": {}, "willowisp": {}},
            "watercompaction": {"surf": {DEF: 2}, "scald": {DEF: 2}, "surgingstrikes": {DEF: 6}, "tackle": {}},
        }
        for ability, moves in cases.items():
            for move, wanted in moves.items():
                with self.subTest(ability=ability, move=move):
                    holder = mon(ability=ability, types=["normal"], speed=1)
                    turn = self.turn(mon(types=["normal"], speed=200), holder, move)
                    if wanted:
                        turn = [(p, s) for p, s in turn if self.active(s, FOE).hp < H]
                    self.assertTrue(turn)
                    for stat in (ATK, DEF, SPA, SPD, SPE):
                        found = self.stage(turn, FOE, stat)
                        if move == "crunch" and stat == DEF:
                            self.assertEqual(found, {0, -1}, "Crunch's own effect is still there")
                        else:
                            self.assertEqual(found, {wanted.get(stat, 0)}, stat)
        turn = self.turn(mon(speed=200), mon(ability="thermalexchange", types=["normal"], speed=1), "flamecharge")
        self.assertEqual(self.stage(turn, USER, SPE), {1}, "and so is Flame Charge's")
        turn = self.turn(mon(speed=200), mon(ability="thermalexchange", types=["normal"], speed=1), "ember")
        self.assertEqual(self.status(turn, FOE), {None}, "it cannot be burned")

    def test_only_a_hit_that_reaches_a_standing_holder_counts(self):
        def after(holder, move="bodyslam", foe_move="splash", **user):
            turn = self.turn(mon(types=["normal"], **{"speed": 200, **user}), holder, move, foe_move)
            return self.stage(turn, FOE, DEF)

        def holder(ability="stamina", **kwargs):
            return mon(ability=ability, types=["normal"], **{"speed": 1, **kwargs})

        self.assertEqual(after(self.behind_a_substitute(holder())), {0}, "a Substitute took it")
        self.assertEqual(after(holder(speed=300), "bodyslam", "protect"), {0})
        self.assertEqual(after(holder(hp=1)), {0}, "it fainted")
        self.assertEqual(after(holder(), ability=GAS), {0})
        self.assertEqual(after(holder(), ability="moldbreaker"), {1}, "Mold Breaker lets it be")
        self.assertEqual(after(holder("weakarmor", item="clearamulet")), {-1}, "it lowers its own Defense")
        turn = self.turn(mon(ability="moldbreaker", speed=200), holder("thermalexchange"), "flamecharge")
        self.assertEqual(self.stage(turn, FOE, ATK), {0}, "Mold Breaker ignores this one")

    def test_a_user_that_faints_by_its_own_move_loses_no_speed_to_cotton_down(self):
        turn = self.turn(mon(ability="mirrorarmor", speed=200), mon(ability="cottondown", speed=1), "explosion")
        self.assertEqual(self.hp(turn, USER), {0})
        self.assertEqual(self.stage(turn, USER, SPE), {0})
        self.assertEqual(self.stage(turn, FOE, SPE), {0}, "so Mirror Armor has nothing to send back")

    def test_contact_costs_the_attacker_a_part_of_its_hp_for_every_hit(self):
        def lost(holder, move="tackle", answer="splash", **user):
            attacker = mon(types=["normal"], **{"speed": 200, **user})
            turn = self.turn(attacker, holder, move, answer)
            landed = [(p, s) for p, s in turn if self.active(s, FOE).hp < holder.hp] or turn
            (left,) = self.hp(landed, USER)
            return round(attacker.hp - left, 2)

        def holder(ability=None, **kwargs):
            return mon(ability=ability, types=["normal"], **{"speed": 1, **kwargs})

        eighth, sixth, tenth = H // 8, H // 6, H // 10
        helmet = holder(item="rockyhelmet")
        both = holder("roughskin", item="rockyhelmet")
        cases = (
            ("Rough Skin", lost(holder("roughskin")), eighth),
            ("Iron Barbs", lost(holder("ironbarbs")), eighth),
            ("Rocky Helmet", lost(helmet), sixth),
            ("Rough Skin with a Rocky Helmet", lost(both), eighth + sixth),
            ("and a Life Orb", lost(both, item="lifeorb"), eighth + sixth + tenth),
            ("two hits", lost(helmet, "dualwingbeat"), 2 * sixth),
            ("three hits", lost(helmet, "surgingstrikes"), 3 * sixth),
            ("no contact", lost(helmet, "surf"), 0),
            ("Protective Pads", lost(both, item="protectivepads"), 0),
            ("Magic Guard", lost(both, ability="magicguard"), 0),
            ("a Klutz's helmet", lost(holder("klutz", item="rockyhelmet")), 0),
            ("a Substitute", lost(self.behind_a_substitute(holder("roughskin", item="rockyhelmet"))), 0),
            ("Protect", lost(holder("roughskin", item="rockyhelmet", speed=300), answer="protect"), 0),
            ("Mold Breaker", lost(holder("roughskin"), ability="moldbreaker"), eighth),
            ("Neutralizing Gas", lost(holder("roughskin"), ability=GAS), 0),
            ("a holder that faints", lost(holder("roughskin", hp=1)), eighth),
            ("no more than there is", lost(both, hp=50), 50),
            ("Knock Off takes the helmet too late", lost(both, "knockoff"), eighth + sixth),
        )
        for name, got, wanted in cases:
            with self.subTest(name):
                self.assertEqual(got, wanted)
        # The helmet the attacker held is on the other head by the time it strikes.
        swapped = self.turn(mon(types=["normal"], speed=1, item="rockyhelmet"), holder(speed=200), "tackle", "trick")
        self.assertEqual(self.hp(swapped, USER), {H - sixth})
        entered = state(mon(types=["normal"], speed=200), holder())
        newcomer = holder("stamina", item="rockyhelmet")
        newcomer.id = "snorlax"
        entered.opponent.reserve = {"snorlax": newcomer}
        turn = outcomes(entered, "tackle", "switch snorlax")
        self.assertEqual((self.hp(turn, USER), self.stage(turn, FOE, DEF)), ({H - sixth}, {1}), "it has just come in")

    def test_weakness_policy_counts_a_hit_that_is_endured(self):
        def raised(move, hp):
            target = mon(types=["rock"], speed=200, hp=hp, item="weaknesspolicy")
            return self.stage(self.turn(mon(types=["normal"], speed=1), target, move, "endure"), FOE, ATK)

        self.assertEqual(raised("surf", 1), {2})
        self.assertEqual(raised("surf", 10), {2})
        self.assertEqual(raised("tackle", 1), {0}, "not very effective")

    def test_a_rocky_helmet_is_still_suggested_against_contact(self):
        from harness.fixtures import build_pokemon

        main = build_pokemon({"species": "Snorlax", "level": 40})
        foe = build_pokemon({"species": "Machamp", "level": 40})
        for attacks, wanted in ((["Close Combat"], "contact"), (["Earthquake"], None)):
            with self.subTest(attacks):
                foe.attacks = attacks
                match = bridge.battle_item_matchups(main, foe, ["rocky-helmet"]).get("rocky-helmet")
                self.assertEqual(match and match.kind, wanted)

    def test_cotton_down_lowers_the_attackers_speed_for_every_damaging_hit(self):
        holder = self.holder("cottondown")
        for move in ("earthquake", "crunch", "waterfall", "thunderbolt", "darkpulse", "closecombat"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.stage(turn, USER, SPE), {-1})
        for move in ("growl", "thunderwave", "toxic", "nastyplot", "protect", "painsplit"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200, hp=600), holder, move)
                self.assertEqual(self.stage(turn, USER, SPE), {0})
        shielded = self.holder("cottondown")
        shielded.volatile_status.add("substitute")
        turn = self.turn(mon(speed=200), shielded, "tackle")
        self.assertEqual(self.stage(turn, USER, SPE), {0})
        breaker = mon(speed=200)
        breaker.attack = 1000
        turn = self.turn(breaker, shielded, "crunch")
        self.assertEqual(self.stage(turn, USER, SPE), {0}, "the hit broke the Substitute, not into the holder")
        turn = self.turn(mon(speed=200), mon(ability="cottondown", hp=5), "tackle")
        self.assertEqual(self.stage(turn, USER, SPE), {-1}, "even when the holder faints")
        self.assertEqual(self.hp(turn, FOE), {0})
        for hp in (50, 1):
            turn = self.turn(mon(speed=200), mon(ability="cottondown", hp=hp), "tackle", "endure")
            self.assertEqual(self.stage(turn, USER, SPE), {-1}, f"behind Endure at {hp} HP")
            self.assertEqual(self.hp(turn, FOE), {1})
        # The drop is a stage change like any other for the one receiving it.
        for ability, wanted in (("clearbody", 0), ("simple", -2), ("contrary", 1), ("hypercutter", -1)):
            with self.subTest(attacker=ability):
                turn = self.turn(mon(speed=200, ability=ability), holder, "tackle")
                self.assertEqual(self.stage(turn, USER, SPE), {wanted})
        turn = self.turn(mon(speed=200, ability=GAS), holder, "tackle")
        self.assertEqual(self.stage(turn, USER, SPE), {0})
        for hp, back in ((H, -1), (5, 0)):
            turn = self.turn(mon(speed=200, ability="mirrorarmor"), mon(ability="cottondown", hp=hp), "tackle")
            self.assertEqual((self.stage(turn, USER, SPE), self.stage(turn, FOE, SPE)), ({0}, {back}))

    def test_each_hit_of_a_multi_hit_move_sets_off_the_reaction(self):
        cotton, hair = mon(ability="cottondown", types=["normal"]), mon(ability="tanglinghair", types=["normal"])
        rattled = mon(ability="rattled", types=["normal"])
        for user, holder, move, side, wanted in (
            (mon(speed=200), cotton, "dragondarts", USER, -2),
            (mon(speed=200), cotton, "surgingstrikes", USER, -3),
            (mon(speed=200), cotton, "bulletseed", USER, -3),
            (mon(speed=200, ability="skilllink"), cotton, "bulletseed", USER, -5),
            (mon(speed=200, ability="simple"), cotton, "dragondarts", USER, -4),
            (mon(speed=200, ability="contrary"), cotton, "dragondarts", USER, 2),
            (mon(speed=200), cotton, "populationbomb", USER, -6),
            (mon(speed=200), hair, "doublekick", USER, -2),
            (mon(speed=200), rattled, "twineedle", FOE, 2),
            (mon(speed=200), rattled, "pinmissile", FOE, 3),
        ):
            with self.subTest(user=user.ability, holder=holder.ability, move=move):
                missed = {0}
                self.assertEqual(self.stage(self.turn(user, holder, move), side, SPE) - missed, {wanted})
        # The move ends with the hit that knocks the holder out.
        plain = damage(mon(speed=200), mon(types=["normal"]), "surgingstrikes")
        for hp, hits in ((plain // 3 - 1, 1), (plain // 3 + 2, 2), (plain - 1, 3)):
            with self.subTest(hp=hp):
                fragile = mon(ability="cottondown", types=["normal"], hp=hp)
                turn = self.turn(mon(speed=200), fragile, "surgingstrikes")
                self.assertEqual((self.hp(turn, FOE), self.stage(turn, USER, SPE)), ({0}, {-hits}))

    def test_wind_rider_turns_wind_away_and_rises_with_its_own_tailwind(self):
        holder = self.holder("windrider")
        for move in ("gust", "petalblizzard", "icywind", "hurricane", "aeroblast"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.hp(turn, FOE), {H}, "no damage, hit or miss")
                self.assertIn(1, self.stage(turn, FOE, ATK))
                self.assertEqual(self.stage(turn, FOE, ATK) - {0, 1}, set())
        turn = self.turn(mon(speed=200), holder, "tackle")
        self.assertEqual(self.stage(turn, FOE, ATK), {0})
        turn = self.turn(mon(speed=200), holder, "whirlwind")
        self.assertEqual(self.stage(turn, FOE, ATK), {1})
        turn = self.turn(mon(speed=200), holder, "tailwind")
        self.assertEqual(self.stage(turn, FOE, ATK), {0}, "the opponent's Tailwind is not its own")
        rider = mon(ability="windrider", speed=200)
        turn = self.turn(rider, mon(), "tailwind")
        self.assertEqual(self.stage(turn, USER, ATK), {1})
        turn = self.turn(rider, mon(ability="windrider"), "tailwind")
        self.assertEqual(self.stage(turn, USER, ATK), {1})
        self.assertEqual(self.stage(turn, FOE, ATK), {0})
        turn = self.turn(mon(speed=200), mon(), "tailwind")
        self.assertEqual(self.stage(turn, USER, ATK), {0})
        for ability in (GAS, "moldbreaker"):
            turn = self.turn(mon(speed=200, ability=ability), holder, "gust")
            self.assertLess(next(iter(self.hp(turn, FOE))), H)
            self.assertEqual(self.stage(turn, FOE, ATK), {0})
        turn = self.turn(mon(speed=200, item="lifeorb"), holder, "gust")
        self.assertEqual(self.hp(turn, USER), {H}, "a Life Orb costs nothing for no damage")

    def test_wind_rider_gains_from_a_tailwind_it_enters_into(self):
        for ability, side, foe, wanted in (
            ("windrider", USER, None, 1),
            ("windrider", FOE, None, 0),
            ("windrider", None, None, 0),
            ("windrider", USER, GAS, 0),
            (None, USER, None, 0),
        ):
            with self.subTest(ability=ability, tailwind=side, foe=foe):
                st = state(mon(ability=ability), mon(ability=foe))
                if side:
                    getattr(st, side).side_conditions["tailwind"] = 1
                bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=False)
                self.assertEqual(stage(st.user.active, ATK), wanted)
        st = state(mon(ability="windrider"), mon())
        st.user.active.attack_boost = 6
        st.user.side_conditions["tailwind"] = 1
        bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=False)
        self.assertEqual(stage(st.user.active, ATK), 6, "never past the highest stage")

    def test_a_move_turned_away_sets_off_nothing_else(self):
        for move in ("firepunch", "flareblitz", "flamewheel"):
            for answer in ("splash", "protect"):
                with self.subTest(move=move, answer=answer):
                    holder = mon(ability="flashfire", item="rockyhelmet", speed=200)
                    turn = self.turn(mon(item="lifeorb", hp=100), holder, move, answer)
                    self.assertEqual(self.hp(turn, USER), {100}, "no contact, so no helmet")
                    self.assertEqual(self.hp(turn, FOE), {H})
        turn = self.turn(mon(speed=200), mon(ability="flashfire", speed=1), "overheat")
        self.assertEqual(self.stage(turn, USER, SPA), {0})

    def test_a_move_that_never_reaches_the_holder_gives_it_nothing(self):
        cases = (
            ("flashfire", "willowisp", lambda p: "flashfire" in p.volatile_status, True, False),
            ("flashfire", "ember", lambda p: "flashfire" in p.volatile_status, True, False),
            ("windrider", "whirlwind", lambda p: stage(p, ATK), 1, 0),
            ("windrider", "gust", lambda p: stage(p, ATK), 1, 0),
        )
        for ability, move, read, gained, nothing in cases:
            with self.subTest(ability=ability, move=move):
                holder = self.holder(ability)
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.seen(turn, FOE, read), {gained})
                turn = self.turn(mon(speed=200), self.behind_a_substitute(copy.deepcopy(holder)), move)
                self.assertEqual(self.seen(turn, FOE, read), {gained}, "it acts before a Substitute does")
                hidden = copy.deepcopy(holder)
                hidden.volatile_status.add("dig")
                turn = self.turn(mon(speed=200), hidden, move)
                self.assertEqual(self.seen(turn, FOE, read), {nothing}, "underground")
                turn = self.turn(mon(speed=200), holder, move, "protect")
                past_protect = move == "whirlwind"
                self.assertEqual(self.seen(turn, FOE, read), {gained if past_protect else nothing}, "behind Protect")
                fast = mon(ability=ability, speed=300)
                turn = self.turn(mon(speed=1, hp=5), fast, move, "tackle")
                self.assertEqual(self.seen(turn, FOE, read), {nothing}, "its user fainted first")
                taunted = mon(speed=1)
                taunted.volatile_status.add("taunt")
                turn = self.turn(taunted, holder, move)
                status = move in ("willowisp", "whirlwind")
                self.assertEqual(self.seen(turn, FOE, read), {nothing if status else gained}, "its user was taunted")
                # Full paralysis: only the outcomes where the move is used count.
                turn = self.turn(mon(speed=200, status="par"), holder, move)
                self.assertEqual({read(self.active(s, FOE)): round(p, 2) for p, s in turn}, {gained: 0.75, nothing: 0.25})
        flying = self.holder("windrider")
        flying.volatile_status.add("fly")
        turn = self.turn(mon(speed=200), flying, "gust")
        self.assertEqual(self.stage(turn, FOE, ATK), {1}, "Gust reaches the air")
        turn = self.turn(mon(ability="turboblaze", speed=200), mon(ability="flashfire", types=["fire"]), "willowisp")
        self.assertEqual(self.volatiles(turn, FOE), {frozenset()}, "Turboblaze ignores Flash Fire")

    def test_flash_fire_wakes_and_then_powers_fire_moves(self):
        first = self.turn(mon(speed=1), mon(ability="flashfire", speed=200), "flamethrower")
        self.assertEqual(self.hp(first, FOE), {H})
        self.assertEqual(self.volatiles(first, FOE), {frozenset({"flashfire"})})
        woke = self.active(first[0][1], FOE)
        plain = damage(mon(speed=200), mon(), "flamethrower")
        self.assertRatio(1.5, damage(woke, mon(), "flamethrower") / plain, 0.03)
        turn = self.turn(mon(speed=200), woke, "flamethrower")
        self.assertEqual(self.volatiles(turn, FOE), {frozenset({"flashfire"})}, "woken once is enough")
        gassed = damage(woke, mon(ability=GAS), "flamethrower")
        self.assertRatio(1.0, gassed / damage(mon(speed=200), mon(ability=GAS), "flamethrower"), 0.01)
        turn = self.turn(mon(speed=1), mon(ability="flashfire", speed=200), "willowisp")
        self.assertIn(frozenset({"flashfire"}), self.volatiles(turn, FOE))
        self.assertEqual(self.status(turn, FOE), {None})
        # A wisp its user never lets fly turns nothing away.
        flinched = mon(speed=1)
        flinched.volatile_status.add(constants.FLINCH)
        turn = self.turn(mon(ability="flashfire", speed=200), flinched, "splash", "willowisp")
        self.assertEqual(self.volatiles(turn, USER), {frozenset()}, "the wisp's user flinched")
        turn = self.turn(mon(speed=200), mon(ability="flashfire", speed=1), "firepunch", "protect")
        self.assertEqual(self.volatiles(turn, FOE), {frozenset()})
        for ability in (GAS, "moldbreaker"):
            with self.subTest(attacker=ability):
                turn = self.turn(mon(speed=200, ability=ability), mon(ability="flashfire", speed=1), "flamethrower")
                self.assertLess(next(iter(self.hp(turn, FOE))), H)

    def test_a_mold_breaker_leaves_what_flash_fire_already_gave(self):
        for ability in ("moldbreaker", "teravolt", "turboblaze", GAS, None):
            with self.subTest(foe=ability):
                woke = mon(ability="flashfire", speed=200)
                woke.volatile_status.update({"flashfire", "leechseed"})
                # Haze ends it before the foe moves, which used to crash the turn.
                turn = self.turn(woke, mon(ability=ability, speed=1), "haze", "tackle")
                self.assertEqual(len(turn), 1)
                self.assertLess(self.active(turn[0][1], USER).hp, H)
                turn = self.turn(woke, mon(ability=ability, speed=1), "splash", "flamethrower")
                self.assertIn("flashfire", next(iter(self.volatiles(turn, USER))))
                woke.volatile_status.discard("leechseed")
                stronger = damage(woke, mon(ability=ability), "flamethrower")
                stronger /= damage(mon(speed=200), mon(ability=ability), "flamethrower")
                self.assertRatio(1.0 if ability == GAS else 1.5, stronger, 0.03)

    def test_flash_fire_ends_with_the_battle(self):
        """Mobile battles hand the next one the same companion and no old state."""
        from harness.fixtures import build_pokemon

        main = build_pokemon({"species": "Arcanine", "ability": "Flash Fire", "level": 40})
        foe = build_pokemon({"species": "Snorlax", "level": 40})
        main.volatile_status = {"flashfire"}
        self.assertIn("flashfire", main.to_poke_engine_Pokemon().volatile_status, "it lasts the battle")
        self.assertIn("flashfire", constants.KNOWN_VOLATILE_STATUSES, "and the battle text names it")
        st = bridge.prepare_battle_state(main, foe, None, 1)
        self.assertEqual(st.user.active.volatile_status, set())

    # --- Sturdy ---------------------------------------------------------------------

    def test_sturdy_keeps_one_hp_only_from_a_knocking_out_hit(self):
        weak = mon(speed=200)
        weak.attack = 60
        self.assertEqual(damage(weak, frail(ability="sturdy"), "tackle"), damage(weak, frail(), "tackle"))
        for attacker, kept in (("sturdy", 1), ("moldbreaker", 0), ("teravolt", 0), ("turboblaze", 0), (GAS, 0)):
            with self.subTest(attacker=attacker):
                turn = self.turn(mon(speed=200, ability=attacker), frail(ability="sturdy"), "tackle")
                self.assertEqual(self.hp(turn, FOE), {kept})
        turn = self.turn(mon(speed=200, ability=GAS), frail(ability="sturdy", item="abilityshield"), "tackle")
        self.assertEqual(self.hp(turn, FOE), {1})
        turn = self.turn(mon(speed=200), frail(ability="sturdy", hp=900), "tackle")
        self.assertEqual(self.hp(turn, FOE), {0})

    def test_sturdy_holds_through_the_first_of_several_hits_only(self):
        for move in ("doublekick", "dragondarts", "tripleaxel", "bulletseed", "populationbomb"):
            with self.subTest(move=move):
                turn = self.turn(mon(speed=200), frail(ability="sturdy", types=["normal"]), move)
                self.assertEqual(min(self.hp(turn, FOE)), 0)
                self.assertNotIn(1, self.hp(turn, FOE))
                enduring = frail(ability="sturdy", types=["normal"])
                enduring.volatile_status.add("endure")
                self.assertEqual(min(self.hp(self.turn(mon(speed=200), enduring, move), FOE)), 1, "Endure holds through all")
        weak = mon(speed=200)
        weak.attack = 60
        plain, sturdy = mon(types=["normal"]), mon(ability="sturdy", types=["normal"])
        self.assertEqual(damage(weak, sturdy, "doublekick"), damage(weak, plain, "doublekick"), "no hit loses 1 HP")

    # --- Damage that no attack deals -------------------------------------------------

    def test_what_a_move_costs_its_user_whether_or_not_it_works(self):
        def left(move, answer="splash", target=None, **user):
            """The HP the user can have left, of 1000."""
            target = target or mon(types=["normal"], speed=200)
            turn = self.turn(mon(types=["normal"], speed=1, **user), target, move, answer)
            return {round(hp) for hp in self.hp(turn, USER)}

        def foe(**kwargs):
            volatile = kwargs.pop("volatile", None)
            target = mon(**{"types": ["normal"], "speed": 200, **kwargs})
            if volatile:
                target.volatile_status.add(volatile)
            return target

        evasive = foe()
        evasive.evasion_boost = 6
        everything = {"explosion": 0, "selfdestruct": 0, "mistyexplosion": 0, "mindblown": 500, "steelbeam": 500}
        for move, hp in everything.items():
            for name, answer, target in (
                ("a hit", "splash", foe()),
                ("Protect", "protect", foe()),
                ("underground", "splash", foe(volatile="dig")),
                ("a miss", "splash", evasive),
                ("a Substitute", "splash", foe(volatile="substitute")),
                ("Wonder Guard", "splash", foe(ability="wonderguard")),
            ):
                with self.subTest(move=move, into=name):
                    self.assertEqual(left(move, answer, target), {hp})
            with self.subTest(move=move, item="Life Orb"):
                # The orb's own tenth is due only where the move did hit.
                hit = max(0, hp - 100)
                self.assertEqual(left(move, item="lifeorb") - {hp}, {hit} - {hp})
                self.assertEqual(left(move, "protect", item="lifeorb"), {hp})
            with self.subTest(move=move, ability="Magic Guard"):
                guarded = {0} if hp == 0 else {H}
                self.assertEqual(left(move, ability="magicguard", item="lifeorb"), guarded)
                self.assertEqual(left(move, "protect", ability="magicguard"), guarded)
            if move != "steelbeam":
                with self.subTest(move=move, into="Damp"):
                    self.assertEqual(left(move, target=foe(ability="damp")), {H}, "Damp stops it")
        self.assertEqual(left("mindblown", "protect", hp=300), {0}, "no more than there is")
        self.assertEqual(left("chloroblast", "protect"), {H}, "this one is paid for a hit only")
        self.assertEqual(left("tackle", item="lifeorb"), {900})
        flinched = mon(types=["normal"], speed=1)
        flinched.volatile_status.add(constants.FLINCH)
        turn = self.turn(flinched, foe(), "explosion")
        self.assertEqual(self.hp(turn, USER), {H}, "it was never used")
        turn = self.turn(mon(types=["normal"], speed=1), foe(), "explosion", "memento")
        self.assertEqual(self.hp(turn, USER), {H}, "the battle is over by then")
        for status, hps in ((None, {0}), ("par", {0, H})):
            turn = self.turn(mon(ability="galvanize", speed=1, status=status), foe(types=["ground"]), "explosion")
            self.assertEqual(self.hp(turn, USER), hps, "Electric into a Ground type")
            self.assertEqual(self.hp(turn, FOE), {H})
        turn = self.turn(mon(item="lifeorb", hp=900, speed=1), foe(hp=100), "painsplit")
        self.assertEqual((self.hp(turn, USER), self.hp(turn, FOE)), ({500}, {500}), "Pain Split is no attack")

    def test_a_life_orb_costs_nothing_when_the_move_is_absorbed(self):
        # Behind these shields, contact leaves its mark on the attacker all the same.
        for shield, mark in (("splash", 0), ("protect", 0), ("silktrap", 0), ("spikyshield", 125)):
            with self.subTest(shield=shield):
                holder = mon(ability="voltabsorb", types=["normal"], speed=200)
                turn = self.turn(mon(types=["normal"], item="lifeorb", speed=1), holder, "thunderpunch", shield)
                self.assertEqual(self.hp(turn, USER), {H - mark})

    def test_strength_sap_heals_no_one_when_it_is_absorbed(self):
        for ability, answer, hp in (("sapsipper", "splash", 300), ("sapsipper", "protect", 300), (None, "splash", 600)):
            with self.subTest(ability=ability, answer=answer):
                turn = self.turn(mon(hp=300, speed=1), mon(ability=ability, types=["normal"], speed=200), "strengthsap", answer)
                self.assertEqual({round(left, -2) for left in self.hp(turn, USER)}, {hp})

    def test_magic_guard_keeps_out_everything_but_attacks(self):
        holder = self.holder("magicguard")
        for weather in (constants.SAND, constants.HAIL):
            with self.subTest(weather=weather):
                turn = self.turn(mon(), holder, "splash", weather=weather)
                self.assertEqual(self.lost(turn, FOE), {0})
        for status in ("brn", "tox", "psn"):
            with self.subTest(status=status):
                turn = self.turn(mon(), mon(ability="magicguard", speed=1, status=status), "splash")
                self.assertEqual(self.lost(turn, FOE), {0})
        for volatile in ("leechseed", "partiallytrapped", "saltcure", "curse"):
            with self.subTest(volatile=volatile):
                hurt = self.holder("magicguard")
                hurt.volatile_status.add(volatile)
                turn = self.turn(mon(speed=200), hurt, "splash")
                self.assertEqual(self.lost(turn, FOE), {0})
        for item, move, plain_lost in ((None, "woodhammer", {49}), (None, "highjumpkick", {0, 500}), ("lifeorb", "tackle", {100})):
            with self.subTest(source=move):
                guard = mon(ability="magicguard", item=item, speed=200)
                turn = self.turn(guard, mon(), move)
                self.assertEqual(self.lost(turn, USER), {0})
                plain = mon(item=item, speed=200)
                turn = self.turn(plain, mon(), move)
                self.assertEqual(self.lost(turn, USER), plain_lost)
        self.assertEqual(
            damage(mon(ability="magicguard", item="lifeorb", speed=200), mon(), "tackle"),
            damage(mon(item="lifeorb", speed=200), mon(), "tackle"),
            "the orb still powers the move up",
        )
        turn = self.turn(mon(ability="magicguard", speed=200), mon(ability="liquidooze"), "gigadrain")
        self.assertEqual(self.lost(turn, USER), {0})
        turn = self.turn(mon(speed=200), mon(ability="liquidooze"), "gigadrain")
        self.assertEqual(self.lost(turn, USER), {46})
        turn = self.turn(mon(ability=GAS), mon(ability="magicguard", status="brn", speed=1), "splash")
        self.assertEqual(self.lost(turn, FOE), {62})

    def test_magic_guard_holds_against_what_starts_this_turn(self):
        """The hidden status is added by the very branch that is being resolved."""
        for move in (
            "bind", "clamp", "firespin", "infestation", "magmastorm", "saltcure",
            "sandtomb", "snaptrap", "thundercage", "whirlpool", "wrap",
        ):
            with self.subTest(move=move):
                status = "saltcure" if move == "saltcure" else "partiallytrapped"
                attacker = mon(speed=200, types=["dragon"])
                turn = self.turn(attacker, mon(ability="magicguard", speed=1, types=["dragon"]), move)
                hit = [s.opponent.active for _, s in turn if status in s.opponent.active.volatile_status]
                self.assertEqual(len(hit), 1, "the status still lands")
                other = [s.opponent.active for _, s in turn if s.opponent.active not in hit]
                self.assertEqual([p.hp for p in other if p.volatile_status], [], "and only where the move hit")
                plain = self.turn(attacker, mon(speed=1, types=["dragon"]), move)
                hurt = next(s.opponent.active for _, s in plain if status in s.opponent.active.volatile_status)
                self.assertEqual(hit[0].hp, hurt.hp + H // 8, "only the hit itself hurts")

    def test_magic_guard_keeps_out_what_hurts_an_attacker(self):
        def lost(ability, foe, move, answer="splash", item=None):
            return self.lost(self.turn(mon(ability=ability, item=item, speed=200), foe, move, answer), USER)

        cases = [
            (mon(ability="roughskin"), "tackle", "splash", None),
            (mon(ability="ironbarbs"), "tackle", "splash", None),
            (mon(item="rockyhelmet"), "tackle", "splash", None),
            (mon(), "tackle", "spikyshield", None),
            (mon(), "splash", "splash", "blacksludge"),
            (mon(), "steelbeam", "splash", None),
            (mon(), "steelbeam", "splash", "lifeorb"),
            (mon(), "mindblown", "splash", None),
            (mon(), "chloroblast", "splash", None),
        ]
        for foe, move, answer, item in cases:
            with self.subTest(foe=foe.ability or foe.item, move=move, answer=answer, item=item):
                self.assertNotIn(0, lost(None, foe, move, answer, item) - {0} or {0})
                self.assertEqual(lost("magicguard", foe, move, answer, item), {0})
                self.assertNotEqual(lost("magicguard", mon(ability=GAS, item=foe.item), "steelbeam"), {0})

    def test_magic_guard_leaves_what_a_move_does_to_its_user_on_purpose(self):
        for item in (None, "lifeorb"):
            guard = mon(ability="magicguard", item=item, speed=200)
            hurt = mon(ability="magicguard", item=item, speed=200, hp=400)
            with self.subTest(item=item):
                for move in ("recover", "moonlight", "softboiled", "roost"):
                    self.assertEqual(self.hp(self.turn(hurt, mon(), move), USER), {900.0}, move)
                self.assertEqual(self.hp(self.turn(guard, mon(), "bellydrum"), USER), {500.0})
                self.assertEqual(self.hp(self.turn(guard, mon(), "substitute"), USER), {750.0})
                self.assertEqual(self.hp(self.turn(guard, mon(), "explosion"), USER), {0})
                self.assertNotIn(H, self.hp(self.turn(guard, mon(), "clangoroussoul"), USER))
                self.assertNotIn(H, self.hp(self.turn(guard, mon(), "filletaway"), USER))

    def test_overcoat_keeps_out_weather_damage(self):
        holder = self.holder("overcoat")
        for weather in (constants.SAND, constants.HAIL):
            with self.subTest(weather=weather):
                turn = self.turn(mon(), holder, "splash", weather=weather)
                self.assertEqual(self.lost(turn, FOE), {0})
        burned = mon(ability="overcoat", speed=1, status="brn")
        turn = self.turn(mon(), burned, "splash")
        self.assertEqual(self.lost(turn, FOE), {62})

    # --- Weather --------------------------------------------------------------------

    def test_air_lock_and_cloud_nine_switch_the_weather_off(self):
        for ability in ("airlock", "cloudnine"):
            with self.subTest(ability=ability):
                holder = mon(ability=ability, speed=1)
                for weather in (constants.SAND, constants.HAIL):
                    turn = self.turn(mon(types=["normal"]), mon(speed=1), "splash", weather=weather)
                    self.assertEqual(self.lost(turn, USER), {62}, "without the holder")
                    turn = self.turn(mon(types=["normal"]), holder, "splash", weather=weather)
                    self.assertEqual(self.lost(turn, USER), {0}, "the chip is off for both sides")
                    self.assertEqual(self.lost(turn, FOE), {0})
                plain = damage(mon(speed=200), mon(), "flamethrower")
                in_sun = damage(mon(speed=200), mon(), "flamethrower", constants.SUN)
                under_lock = damage(mon(speed=200), holder, "flamethrower", constants.SUN)
                self.assertRatio(1.5, in_sun / plain, 0.03)
                self.assertRatio(1.0, under_lock / plain, 0.01)
                turn = self.turn(mon(speed=200), mon(speed=1), "thunder", weather=constants.RAIN)
                self.assertEqual(self.lost(turn, FOE), {135.0}, "rain makes Thunder sure")
                turn = self.turn(mon(speed=200), holder, "thunder", weather=constants.RAIN)
                self.assertIn(0, self.lost(turn, FOE), "under the holder it can miss")
                turn = self.turn(mon(speed=200), holder, "auroraveil", weather=constants.HAIL)
                self.assertEqual({after.user.side_conditions["auroraveil"] for _, after in turn}, {0})
                for start in ("hail", "snowscape"):
                    for foe, veils in ((ability, 0), (None, 1)):
                        turn = self.turn(mon(speed=1), mon(ability=foe, speed=200), "auroraveil", start)
                        self.assertEqual({after.user.side_conditions["auroraveil"] for _, after in turn}, {veils}, start)
                rainy = state(mon(ability="raindish", hp=800), mon(ability=ability), constants.RAIN)
                self.assertEqual({s.user.active.hp for _, s in outcomes(rainy, "splash", "splash")}, {800})
                turn = self.turn(mon(speed=200), holder, "raindance")
                self.assertEqual({after.weather for _, after in turn}, {constants.RAIN}, "the weather is still set")
                # Gas switches the holder off.
                turn = self.turn(mon(ability=GAS), mon(ability=ability), "splash", weather=constants.SAND)
                self.assertEqual(self.lost(turn, USER), {62})
                self.assertEqual(self.lost(turn, FOE), {62})
                # So does the holder fainting before the end of the turn.
                turn = self.turn(mon(), mon(ability=ability, speed=1, hp=5), "tackle", weather=constants.SAND)
                self.assertEqual({(after.opponent.active.hp, after.user.active.hp) for _, after in turn}, {(0, H - 62)})
                # The weather starting this same turn is off for its chip too.
                turn = self.turn(mon(speed=200), holder, "sandstorm", "splash")
                self.assertEqual(self.hp(turn, FOE), {H})
                self.assertEqual({after.weather for _, after in turn}, {constants.SAND}, "still set")
                turn = self.turn(mon(speed=200), mon(speed=1), "sandstorm", "splash")
                self.assertEqual(self.hp(turn, FOE), {H - 62}, "without the holder the chip lands")

    def test_dark_aura_is_one_boost_that_aura_break_reverses(self):
        base = damage(mon(speed=200), mon(), "darkpulse")
        cases = ((None, None, 1.0), ("darkaura", None, 1.33), (None, "darkaura", 1.33), ("darkaura", "darkaura", 1.33))
        for defender, attacker, wanted in cases:
            with self.subTest(defender=defender, attacker=attacker):
                got = damage(mon(speed=200, ability=attacker), mon(ability=defender), "darkpulse")
                self.assertRatio(wanted, got / base, 0.02)
        got = damage(mon(speed=200, ability="aurabreak"), mon(ability="darkaura"), "darkpulse")
        self.assertRatio(0.75, got / base, 0.03)
        got = damage(mon(speed=200, ability="aurabreak"), mon(), "darkpulse")
        self.assertRatio(1.0, got / base, 0.01)
        got = damage(mon(speed=200), mon(ability="fairyaura"), "dazzlinggleam")
        self.assertRatio(1.33, got / damage(mon(speed=200), mon(), "dazzlinggleam"), 0.02)

    # --- Suppression shared by the Mold Breaker family --------------------------------

    def test_mold_breaker_family_share_the_suppression(self):
        rows = {}
        for ability in ("moldbreaker", "teravolt", "turboblaze"):
            with self.subTest(ability=ability):
                breaker = mon(speed=200, ability=ability)
                self.assertGreater(damage(breaker, mon(ability="levitate", types=["normal"]), "earthquake"), 0)
                turn = self.turn(breaker, mon(ability="clearbody"), "growl")
                self.assertEqual(self.stage(turn, FOE, ATK), {-1})
                turn = self.turn(breaker, mon(ability="sturdy"), "fissure")
                self.assertIn(0, self.hp(turn, FOE), "the immunity to an OHKO is bypassed")
                turn = self.turn(breaker, frail(ability="sturdy"), "tackle")
                self.assertEqual(self.hp(turn, FOE), {0}, "and so is the survival with 1 HP")
                turn = self.turn(breaker, mon(ability="flashfire"), "flamethrower")
                flash_fire = self.lost(turn, FOE)
                turn = self.turn(breaker, mon(ability="dryskin"), "flamethrower")
                dry_skin = self.lost(turn, FOE)
                rows[ability] = (flash_fire, dry_skin)
        self.assertEqual(rows["teravolt"], rows["moldbreaker"])
        self.assertEqual(rows["turboblaze"], rows["moldbreaker"])

    def test_mold_breaker_ignores_the_newer_abilities_too(self):
        def with_and_without(ability, move, read, **foe):
            seen = []
            for attacker in (None, "moldbreaker"):
                turn = self.turn(mon(speed=200, ability=attacker), mon(ability=ability, speed=1, **foe), move)
                seen.append(self.seen(turn, FOE, read))
            return seen

        for ability, move in (("eartheater", "earthquake"), ("wellbakedbody", "flamethrower"), ("icescales", "icebeam")):
            with self.subTest(ability=ability):
                kept, ignored = with_and_without(ability, move, lambda p: p.hp)
                self.assertLess(max(ignored), min(kept))
        kept, ignored = with_and_without("purifyingsalt", "toxic", lambda p: p.status)
        self.assertEqual(kept, {None})
        self.assertIn("tox", ignored)

    def test_a_mold_breaker_ignores_abilities_only_with_its_own_move(self):
        for ability in ("insomnia", "vitalspirit", "purifyingsalt"):
            with self.subTest(rest_with=ability):
                turn = self.turn(mon(ability=ability, speed=200, hp=400), mon(ability="moldbreaker"), "rest")
                self.assertEqual(self.status(turn, USER), {None})
        turn = self.turn(mon(ability="immunity"), mon(ability="moldbreaker", speed=200), "tackle", "banefulbunker")
        self.assertEqual(self.status(turn, USER), {None})
        turn = self.turn(mon(ability="moldbreaker", speed=200), mon(ability="purifyingsalt"), "toxic")
        self.assertIn("tox", self.status(turn, FOE))

    def test_abilities_that_cure_their_holder_do_so_after_a_mold_breakers_move(self):
        cases = (
            ("immunity", "toxic"), ("pastelveil", "poisonpowder"), ("limber", "thunderwave"), ("limber", "bodyslam"),
            ("insomnia", "spore"), ("vitalspirit", "spore"), ("waterveil", "willowisp"), ("waterveil", "scald"),
            ("waterbubble", "willowisp"), ("thermalexchange", "willowisp"), ("magmaarmor", "icebeam"),
            ("oblivious", "taunt"), ("oblivious", "attract"), ("owntempo", "confuseray"),
        )

        def left_with(ability, attacker, move):
            turn = self.turn(mon(ability=attacker, speed=200), mon(ability=ability, types=["normal"], speed=1), move)
            return self.seen(turn, FOE, lambda p: (p.status, frozenset(p.volatile_status))) - {(None, frozenset())}

        for ability, move in cases:
            with self.subTest(ability=ability, move=move):
                self.assertTrue(left_with(None, "moldbreaker", move))
                for attacker in (None, "moldbreaker", "teravolt", "turboblaze"):
                    self.assertFalse(left_with(ability, attacker, move), attacker)
                self.assertTrue(left_with(ability, GAS, move), "under gas it cures nothing")
        self.assertTrue(left_with("sweetveil", "moldbreaker", "spore"), "this one only keeps sleep off")

    def test_what_landed_under_gas_goes_with_the_gas(self):
        for ability, status, foe, left in (
            ("immunity", "tox", None, None),
            ("limber", "par", None, None),
            ("immunity", "tox", GAS, "tox"),
            ("immunity", "brn", None, "brn"),
            ("sweetveil", "slp", None, "slp"),
        ):
            for ill in (USER, FOE):
                with self.subTest(ability=ability, status=status, foe=foe, side=ill):
                    battlers = [mon(ability=ability, status=status), mon(ability=foe)]
                    st = state(*(battlers if ill == USER else battlers[::-1]))
                    getattr(st, ill).active.volatile_status.add("confusion")
                    bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=False)
                    self.assertEqual(getattr(st, ill).active.status, left)
                    self.assertEqual(getattr(st, ill).active.volatile_status, {"confusion"})
        # The Pokémon itself is cured with it, and the battle text says so.
        from harness.fixtures import build_pokemon
        from Ankimon.functions.battle_functions import update_pokemon_battle_status

        for ability, left in (("Immunity", "fighting"), ("Thick Fat", "tox")):
            with self.subTest(after_a_whole_turn=ability):
                main = build_pokemon({"species": "Snorlax", "ability": ability, "level": 40, "moves": ["Splash"]})
                foe = build_pokemon({"species": "Blissey", "level": 40, "moves": ["Splash"]})
                main.battle_status = "tox"
                info, *_, changes = bridge.simulate_battle_with_poke_engine(main, foe, "Splash", "Splash", 1, None)
                update_pokemon_battle_status(info, foe, main)
                self.assertEqual(main.battle_status, left)
                self.assertEqual(any(c["key"] == "user.active.status" for c in changes), left == "fighting")
        calm = mon(ability="owntempo")
        calm.volatile_status.add("confusion")
        st = state(mon(), calm)
        bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=False)
        self.assertEqual(calm.volatile_status, set())

    def test_an_ability_shield_keeps_mold_breaker_out(self):
        for ability, move in (("levitate", "earthquake"), ("windrider", "gust"), ("flashfire", "flamethrower")):
            with self.subTest(ability=ability):
                holder = mon(ability=ability, types=["normal"], item="abilityshield", speed=1)
                self.assertEqual(damage(mon(ability="moldbreaker", speed=200), holder, move), 0)

    # --- Who moves first ------------------------------------------------------------

    def moves_first(self, user, foe, move="tackle", weather=None):
        """Whether the user's ``move`` lands on a foe with 1 HP before that foe attacks."""
        turn = self.turn(user, mon(ability=foe.ability, speed=foe.speed, hp=1), move, "tackle", weather)
        (untouched,) = self.seen(turn, USER, lambda p: p.hp == H)
        return untouched

    def test_what_is_switched_off_changes_no_speed(self):
        cases = (
            ("Swift Swim", mon(ability="swiftswim", speed=60), "tackle", constants.RAIN),
            ("Prankster", mon(ability="triage", speed=60), "drainingkiss", None),
        )
        for name, user, move, weather in cases:
            with self.subTest(switched_off=name):
                self.assertTrue(self.moves_first(user, mon(), move, weather))
                self.assertFalse(self.moves_first(user, mon(ability=GAS), move, weather))
        for ability in ("airlock", "cloudnine"):
            with self.subTest(weather_off_under=ability):
                swimmer = mon(ability="swiftswim", speed=60)
                self.assertFalse(self.moves_first(swimmer, mon(ability=ability), weather=constants.RAIN))
        self.assertTrue(self.moves_first(mon(item="choicescarf", speed=70), mon()))
        self.assertFalse(self.moves_first(mon(item="choicescarf", ability="klutz", speed=70), mon()))

    def test_what_is_switched_off_changes_no_speed_for_the_foe_either(self):
        for name, foe, weather in (
            ("Klutz with a Choice Scarf", mon(ability="klutz", item="choicescarf", speed=70), None),
            ("Swift Swim under gas", mon(ability="swiftswim", speed=60), constants.RAIN),
        ):
            with self.subTest(switched_off=name):
                user = mon(ability=GAS if foe.ability == "swiftswim" else None, hp=1)
                turn = self.turn(user, foe, "tackle", "tackle", weather)
                self.assertLess(max(self.hp(turn, FOE)), H, "the user strikes first")
                foe.ability = None if foe.ability == "klutz" else "swiftswim"
                turn = self.turn(mon(hp=1), foe, "tackle", "tackle", weather)
                self.assertEqual(self.hp(turn, FOE), {H}, "and not where it works")

    def test_an_ability_shield_keeps_an_entry_ability_working_under_gas(self):
        for item, wanted in (("abilityshield", constants.RAIN), (None, None)):
            with self.subTest(item=item):
                st = state(mon(ability="drizzle", item=item), mon(ability=GAS))
                bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=False)
                self.assertEqual(st.weather, wanted)

    # --- Power ----------------------------------------------------------------------

    def test_transistor_is_a_third_against(self):
        self.assertRatio(1.3, ratio("thunderbolt", "transistor"), 0.01)
        self.assertRatio(1.0, ratio("psychic", "transistor"), 0.01)

    def test_reckless_covers_recoil_and_crash(self):
        self.assertRatio(1.2, ratio("woodhammer", "reckless"), 0.01)
        self.assertRatio(1.2, ratio("headcharge", "reckless"), 0.01)
        self.assertRatio(1.2, ratio("highjumpkick", "reckless"), 0.02)
        self.assertRatio(1.2, ratio("supercellslam", "reckless"), 0.02)
        self.assertRatio(1.0, ratio("tackle", "reckless"), 0.01)

    def test_stored_power_and_power_trip_grow_with_every_raised_stage(self):
        for move in ("storedpower", "powertrip"):
            def dealt(**stages):
                user = mon(types=["normal"], speed=200)
                for name, value in stages.items():
                    setattr(user, f"{name}_boost", value)
                return damage(user, mon(types=["normal"]), move)

            for stages, times in (
                ({"speed": 1}, 2),
                ({"speed": 2}, 3),
                ({"speed": 6, "defense": 6}, 13),
                ({"speed": 2, "defense": -2}, 3),
                ({"evasion": 1, "accuracy": 1}, 3),
                ({"defense": -1}, 1),
            ):
                with self.subTest(move=move, stages=stages):
                    self.assertRatio(times, dealt(**stages) / dealt(), 0.06)

    def test_supercell_slam_crashes_when_it_fails(self):
        for name, target, answer, left in (
            ("a hit", mon(types=["normal"], speed=200), "splash", H),
            ("Protect", mon(types=["normal"], speed=200), "protect", 500),
            ("Volt Absorb", mon(ability="voltabsorb", types=["normal"], speed=200), "splash", 500),
            ("a Ground type", mon(types=["ground"], speed=200), "splash", 500),
        ):
            with self.subTest(name):
                turn = self.turn(mon(speed=1), target, "supercellslam", answer)
                hit = [(p, s) for p, s in turn if self.active(s, FOE).hp < H]
                self.assertEqual(self.hp(hit or turn, USER), {left})
        for types in (["ground"], ["normal"]):
            for move in ("supercellslam", "highjumpkick"):
                with self.subTest("the target has just fainted", types=types, move=move):
                    turn = self.turn(mon(speed=1), mon(types=types, speed=200), move, "memento")
                    self.assertEqual(self.hp(turn, USER), {H})
        for target, answer in ((mon(speed=200), "protect"), (mon(types=["ground"], speed=200), "splash")):
            turn = self.turn(mon(ability="magicguard", speed=1), target, "supercellslam", answer)
            self.assertEqual(self.hp(turn, USER), {H})

    def test_infernal_parade_is_twice_as_strong_against_a_status(self):
        def dealt(**kwargs):
            # A burn it leaves behind would add its own damage.
            return damage(mon(types=["normal"], speed=200), mon(types=["water"], item="covertcloak", speed=1, **kwargs), "infernalparade")

        for target in ({"status": "par"}, {"status": "slp"}, {"ability": "comatose"}):
            with self.subTest(target):
                self.assertRatio(2.0, dealt(**target) / dealt(), 0.04)

    def test_grass_pelt_raises_defense_in_grassy_terrain(self):
        def dealt(ability, move, terrain=constants.GRASSY_TERRAIN, attacker=None):
            st = state(mon(ability=attacker, types=["normal"], speed=200), mon(ability=ability, types=["normal"], speed=1))
            st.field = terrain
            return sum(p * (H - s.opponent.active.hp) for p, s in outcomes(st, move, "splash"))

        for move, wanted in (("tackle", 2 / 3), ("psyshock", 2 / 3), ("psychic", 1)):
            with self.subTest(move=move):
                self.assertRatio(wanted, dealt("grasspelt", move) / dealt(None, move), 0.05)
                self.assertRatio(1, dealt("grasspelt", move, None) / dealt(None, move, None), 0.01)
                for breaker in ("moldbreaker", GAS):
                    self.assertRatio(1, dealt("grasspelt", move, attacker=breaker) / dealt(None, move, attacker=breaker), 0.01)

    def test_dry_skin_hurts_a_quarter_more_from_fire_and_heals_from_water(self):
        self.assertRatio(1.25, damage(mon(speed=200), mon(ability="dryskin"), "flamethrower") / damage(mon(speed=200), mon(), "flamethrower"), 0.03)
        self.assertRatio(1.0, damage(mon(speed=200), mon(ability="dryskin"), "tackle") / damage(mon(speed=200), mon(), "tackle"), 0.01)
        turn = self.turn(mon(speed=200), mon(ability="dryskin", speed=1, hp=500), "watergun")
        self.assertEqual(self.hp(turn, FOE), {750.0})
        gassed = damage(mon(speed=200, ability=GAS), mon(ability="dryskin"), "flamethrower")
        self.assertRatio(1.0, gassed / damage(mon(speed=200, ability=GAS), mon(), "flamethrower"), 0.01)

    def test_an_absorbed_move_does_nothing_but_what_its_ability_makes_of_it(self):
        def everything(turn):
            """Both Pokémon as each outcome leaves them, but for what the ability gives."""
            return {
                (
                    self.active(s, USER).hp,
                    tuple(stage(self.active(s, side), stat) for side in (USER, FOE) for stat in (ATK, DEF, SPA, SPD, SPE, "accuracy")),
                    self.active(s, FOE).hp,
                    self.active(s, FOE).status,
                    frozenset(self.active(s, FOE).volatile_status),
                )
                for _, s in turn
            }

        absorbers = {
            "voltabsorb": ("thunderpunch", ("thunderwave", "eerieimpulse", "thundercage", "electrify", "zapcannon")),
            "motordrive": ("thunderpunch", ("thunderwave", "eerieimpulse", "thundercage", "nuzzle")),
            "lightningrod": ("thunderpunch", ("thunderwave", "eerieimpulse", "thundercage", "voltswitch")),
            "waterabsorb": ("surf", ("whirlpool", "waterpulse", "clamp", "scald")),
            "dryskin": ("surf", ("whirlpool", "waterpulse", "clamp", "scald")),
            "stormdrain": ("surf", ("whirlpool", "waterpulse", "clamp", "scald")),
            "sapsipper": ("gigadrain", ("spore", "stunspore", "leechseed", "cottonspore", "snaptrap", "chloroblast")),
            "eartheater": ("earthquake", ("sandattack", "sandtomb", "thousandarrows")),
            "wellbakedbody": ("flamethrower", ("willowisp", "firespin", "fireblast", "overheat")),
        }
        gains = {
            "motordrive": (SPE, 1), "lightningrod": (SPA, 1), "stormdrain": (SPA, 1),
            "sapsipper": (ATK, 1), "wellbakedbody": (DEF, 2),
        }
        for ability, (plain, others) in absorbers.items():
            for item in (None, "rockyhelmet"):
                holder = mon(ability=ability, types=["normal"], speed=1, hp=500, item=item)
                wanted = everything(self.turn(mon(speed=200), holder, plain))
                turn = self.turn(mon(speed=200), holder, plain)
                self.assertEqual(self.hp(turn, USER), {H}, "it never touched the helmet")
                if ability in gains:
                    stat, stages = gains[ability]
                    self.assertEqual(self.stage(turn, FOE, stat), {stages})
                    self.assertEqual(self.hp(turn, FOE), {500})
                else:
                    self.assertEqual(self.hp(turn, FOE), {750.0})
                for move in others:
                    with self.subTest(ability=ability, move=move, item=item):
                        self.assertEqual(everything(self.turn(mon(speed=200), holder, move)), wanted)

    def test_an_absorbing_ability_leaves_alone_what_is_not_aimed_at_it(self):
        cases = (
            ("waterabsorb", "raindance"), ("waterabsorb", "dive"), ("voltabsorb", "electricterrain"),
            ("lightningrod", "electricterrain"), ("sapsipper", "solarbeam"), ("eartheater", "dig"),
            ("wellbakedbody", "sunnyday"),
        )
        for ability, move in cases:
            with self.subTest(ability=ability, move=move):
                holder = mon(ability=ability, types=["normal"], speed=1, hp=500)
                turn = self.turn(mon(speed=200), holder, move)
                self.assertEqual(self.hp(turn, FOE), {500})
                for side in (USER, FOE):
                    for stat in (ATK, DEF, SPA, SPE):
                        self.assertEqual(self.stage(turn, side, stat), {0})
        diver = mon(speed=200)
        diver.volatile_status.add("dive")
        turn = self.turn(diver, mon(ability="waterabsorb", types=["normal"], hp=500, speed=1), "dive")
        self.assertEqual(self.hp(turn, FOE), {750.0}, "it surfaces into Water Absorb")
        self.assertEqual(self.volatiles(turn, USER), {frozenset()})

    def test_an_absorbing_ability_acts_before_its_holders_immunity(self):
        for ability, types, move, stat in (
            ("lightningrod", ["ground", "rock"], "thunderbolt", SPA),
            ("lightningrod", ["ground"], "thunderwave", SPA),
            ("sapsipper", ["grass"], "spore", ATK),
        ):
            with self.subTest(types=types, move=move):
                turn = self.turn(mon(speed=200), mon(ability=ability, types=types, speed=1), move)
                self.assertEqual(self.stage(turn, FOE, stat), {1})
                self.assertEqual(self.status(turn, FOE), {None})
                self.assertEqual(self.hp(turn, FOE), {H})
                turn = self.turn(mon(ability="moldbreaker", speed=200), mon(ability=ability, types=types, speed=1), move)
                self.assertEqual(self.stage(turn, FOE, stat), {0}, "Mold Breaker ignores the ability")
                self.assertEqual(self.status(turn, FOE), {None}, "but not the type")

        floating = mon(ability="eartheater", types=["normal"], hp=500, speed=1)
        floating.volatile_status.add("magnetrise")
        self.assertEqual(self.hp(self.turn(mon(speed=200), floating, "earthquake"), FOE), {750.0})

    def test_a_move_of_fixed_damage_is_absorbed_whole(self):
        for ability, left in (("voltabsorb", 750.0), ("motordrive", 500), ("lightningrod", 500)):
            for move in ("sonicboom", "superfang", "endeavor", "painsplit"):
                with self.subTest(ability=ability, move=move):
                    holder = mon(ability=ability, types=["normal"], hp=500, speed=1)
                    turn = self.turn(mon(ability="galvanize", hp=300, speed=200), holder, move)
                    self.assertEqual(self.hp(turn, FOE), {left})
                    self.assertEqual(self.hp(turn, USER), {300})

    def test_absorbing_a_move_heals_no_further_than_it_should(self):
        for hp, left in ((900, H), (H, H), (500, 750.0)):
            with self.subTest(hp=hp):
                turn = self.turn(mon(speed=200), mon(ability="waterabsorb", types=["normal"], hp=hp, speed=1), "surf")
                self.assertEqual(self.hp(turn, FOE), {left})
        turn = self.turn(mon(speed=1), mon(ability="waterabsorb", types=["normal"], hp=100, speed=200), "surf", "lifedew")
        self.assertEqual(self.hp(turn, FOE), {600.0}, "healing as much of its own first takes nothing away")
        turn = self.turn(mon(speed=1), mon(ability="waterabsorb", types=["normal"], speed=200), "surf", "memento")
        self.assertEqual(self.hp(turn, FOE), {0}, "no one gets up again for it")

    def test_moves_that_always_cost_their_user_do_so_when_absorbed(self):
        turn = self.turn(mon(speed=200), mon(ability="wellbakedbody", speed=1), "mindblown")
        self.assertEqual(self.hp(turn, USER), {500.0})
        self.assertEqual(self.stage(turn, FOE, DEF), {2})
        turn = self.turn(mon(ability="galvanize", speed=200), mon(ability="lightningrod", speed=1), "explosion")
        self.assertEqual(self.hp(turn, USER), {0})
        self.assertEqual(self.stage(turn, FOE, SPA), {1})

    def test_nothing_is_absorbed_through_protect(self):
        cases = (
            ("dryskin", "surf"), ("waterabsorb", "surf"), ("waterabsorb", "aquajet"),
            ("voltabsorb", "thunderbolt"), ("eartheater", "earthquake"),
        )
        for ability, move in cases:
            hurt = mon(ability=ability, types=["normal"], speed=200, hp=500)
            with self.subTest(ability=ability, move=move):
                self.assertEqual(self.hp(self.turn(mon(speed=1), hurt, move), FOE), {750.0})
                for shield in ("protect", "banefulbunker", "spikyshield", "silktrap"):
                    self.assertEqual(self.hp(self.turn(mon(speed=1), hurt, move, shield), FOE), {500}, shield)
        fist = mon(ability="unseenfist", speed=1)
        hurt = mon(ability="waterabsorb", types=["normal"], speed=200, hp=500)
        self.assertEqual(self.hp(self.turn(fist, hurt, "aquajet", "protect"), FOE), {750.0}, "Unseen Fist gets past it")

    def test_unaware_on_the_defender_reads_the_plain_special_attack(self):
        for attribute in ("special_attack_boost", "attack_boost"):
            with self.subTest(stat=attribute):
                attacker = mon(speed=200)
                setattr(attacker, attribute, 2)
                move = "psychic" if attribute == "special_attack_boost" else "tackle"
                self.assertEqual(
                    damage(attacker, mon(ability="unaware"), move),
                    damage(mon(speed=200), mon(ability="unaware"), move),
                    "the stages do not count against Unaware",
                )
                self.assertRatio(2.0, damage(attacker, mon(), move) / damage(mon(speed=200), mon(), move), 0.05)
        lowered = mon()
        lowered.defense_boost = lowered.special_defense_boost = -2
        for move in ("tackle", "psychic"):
            with self.subTest(attacker_unaware=move):
                self.assertEqual(damage(mon(ability="unaware"), lowered, move), damage(mon(ability="unaware"), mon(), move))
        raised = mon(speed=200)
        raised.special_attack_boost = 2
        for move in ("photongeyser", "moongeistbeam"):
            with self.subTest(ignores_abilities=move):
                self.assertEqual(damage(raised, mon(ability="unaware"), move), damage(raised, mon(), move))
        attacker = mon(speed=200, ability=GAS)
        attacker.special_attack_boost = 2
        self.assertRatio(2.0, damage(attacker, mon(ability="unaware"), "psychic") / damage(mon(speed=200, ability=GAS), mon(ability="unaware"), "psychic"), 0.05)

    def test_an_unaware_attackers_psyshock_ignores_the_targets_stages(self):
        def dealt(ability, move, foe=None, **stages):
            target = mon(ability=foe, types=["normal"])
            for name, value in stages.items():
                setattr(target, name, value)
            return damage(mon(ability=ability, speed=200), target, move)

        for move in ("psyshock", "psystrike", "secretsword"):
            for stages in ({"defense_boost": 2}, {"defense_boost": -2}, {"special_defense_boost": 2}):
                with self.subTest(move=move, stages=stages):
                    self.assertEqual(dealt("unaware", move, **stages), dealt("unaware", move))
                    self.assertEqual(dealt("unaware", move, GAS, **stages), dealt(None, move, GAS, **stages))
            self.assertRatio(0.5, dealt(None, move, defense_boost=2) / dealt(None, move), 0.05)

    def test_psyshock_meets_what_raises_defense_and_not_special_defense(self):
        def dealt(move, weather=None, volatile=None, types=("normal",), attacker=None, **kwargs):
            target = mon(types=list(types), speed=1, **kwargs)
            if volatile:
                target.volatile_status.add(volatile)
            return damage(mon(ability=attacker, types=["normal"], speed=200), target, move, weather)

        sand, snow = constants.SAND, constants.SNOW
        # What the target has, what it is measured against, and what is left of
        # the damage of Psyshock and of a move that hits Special Defense.
        cases = (
            ("Assault Vest", {"item": "assaultvest"}, {}, 1, 2 / 3),
            ("Eviolite", {"item": "eviolite"}, {}, 2 / 3, 2 / 3),
            ("a sandstorm on Rock", {"types": ["rock"], "weather": sand}, {"types": ["rock"]}, 1, 2 / 3),
            ("a sandstorm on Ground", {"types": ["ground"], "weather": sand}, {"types": ["ground"]}, 1, 1),
            ("snow on Ice", {"types": ["ice"], "weather": snow}, {"types": ["ice"]}, 2 / 3, 1),
            ("Quark Drive, Defense", {"volatile": "quarkdrivedef"}, {}, 1 / 1.3, 1),
            ("Protosynthesis, Special Defense", {"volatile": "protosynthesisspd"}, {}, 1, 1 / 1.3),
            ("Fur Coat", {"ability": "furcoat"}, {}, 1 / 2, 1),
            ("Marvel Scale", {"ability": "marvelscale", "status": "par"}, {}, 2 / 3, 1),
            ("Marvel Scale, healthy", {"ability": "marvelscale"}, {}, 1, 1),
            ("Ice Scales", {"ability": "icescales"}, {}, 1 / 2, 1 / 2),
            ("Fur Coat, Mold Breaker", {"ability": "furcoat", "attacker": "moldbreaker"}, {}, 1, 1),
            ("a Klutz's Assault Vest", {"item": "assaultvest", "ability": "klutz"}, {}, 1, 1),
        )
        for name, target, against, defense, special_defense in cases:
            for move in ("psyshock", "psystrike", "secretsword", "psychic"):
                with self.subTest(name, move=move):
                    wanted = special_defense if move == "psychic" else defense
                    self.assertRatio(wanted, dealt(move, **target) / dealt(move, **against), 0.02)

    # --- Held items -----------------------------------------------------------------

    def test_klutz_switches_the_held_item_off(self):
        bare = mon(speed=200)
        moves = ("tackle", "psychic", "absorb", "populationbomb")
        for item in ("choiceband", "choicespecs", "lifeorb", "miracleseed", "silkscarf", "widelens"):
            with self.subTest(item=item):
                user = mon(item=item, ability="klutz", speed=200)
                working = mon(item=item, speed=200)
                self.assertTrue(any(damage(working, mon(), move) != damage(bare, mon(), move) for move in moves), "the item does something")
                for move in moves:
                    self.assertEqual(damage(user, mon(), move), damage(bare, mon(), move), move)
        holder = mon(item="leftovers", ability="klutz", speed=1, hp=500)
        turn = self.turn(mon(speed=1), holder, "splash", "splash")
        self.assertEqual(self.hp(turn, FOE), {500})
        holder = mon(item="airballoon", ability="klutz", speed=1)
        self.assertGreater(damage(mon(speed=200), holder, "earthquake"), 0)
        for ability, terrain, slept in (
            ("klutz", constants.MISTY_TERRAIN, False),
            ("klutz", constants.ELECTRIC_TERRAIN, False),
            (None, constants.MISTY_TERRAIN, True),
        ):
            grounded = state(mon(speed=200), mon(item="airballoon", ability=ability, speed=1))
            grounded.field = terrain
            statuses = {s.opponent.active.status for _, s in outcomes(grounded, "spore", "splash")}
            self.assertEqual("slp" in statuses, slept, "the terrain reaches whoever stands on it")
        holder = mon(item="clearamulet", ability="klutz", speed=1)
        turn = self.turn(mon(speed=200), holder, "growl")
        self.assertEqual(self.stage(turn, FOE, ATK), {-1})
        holder = mon(item="cellbattery", ability="klutz", speed=1)
        turn = self.turn(mon(speed=200), holder, "thunderbolt")
        self.assertEqual(self.stage(turn, FOE, ATK), {0})
        holder = mon(item="protectivepads", ability="klutz", speed=200)
        turn = self.turn(holder, mon(ability="static", types=["normal"]), "tackle")
        self.assertIn("par", self.status(turn, USER))
        holder = mon(item="blunderpolicy", ability="klutz", speed=200)
        turn = self.turn(holder, mon(), "fireblast")
        self.assertEqual(self.stage(turn, USER, SPE), {0})
        for ability, raised in (("klutz", 0), (None, 2), ("simple", 4)):
            turn = self.turn(mon(ability=ability), mon(item="blunderpolicy", speed=200), "fireblast", "trick")
            self.assertEqual(self.stage(turn, USER, SPE), {0, raised}, "one it was handed this turn")
        # Gas hands the item back.
        holder = mon(item="lifeorb", ability=GAS, speed=200)
        turn = self.turn(holder, mon(), "tackle")
        self.assertEqual(self.lost(turn, USER), {100.0})
        # The item is still held, for the moves that ask.
        self.assertGreater(
            damage(mon(speed=200), mon(item="leftovers", ability="klutz"), "poltergeist"),
            damage(mon(speed=200), mon(), "poltergeist"),
        )
        trader = mon(item="leftovers", ability="klutz", speed=200)
        turn = self.turn(trader, mon(item="choicescarf"), "trick")
        self.assertEqual({(after.user.active.item, after.opponent.active.item) for _, after in turn}, {("choicescarf", "leftovers")})

    def test_the_item_picker_suggests_nothing_klutz_switches_off(self):
        from harness.fixtures import build_pokemon
        from Ankimon.functions.battle_item_priority import BattleItemChoice, _equipment

        choices = [BattleItemChoice(key, key, 1, "equip") for key in ("leftovers", "choice-band", "choice-scarf")]

        def suggested(ability, foe_ability):
            main = build_pokemon({"species": "Golurk", "ability": ability, "level": 40, "hp": 20, "moves": ["Earthquake"]})
            foe = build_pokemon({"species": "Snorlax", "ability": foe_ability, "level": 40, "moves": ["Tackle"]})
            return set(_equipment(choices, main, foe, None, False))

        useful = suggested("Iron Fist", "Thick Fat")
        self.assertGreater(len(useful), 1, "Leftovers and something for the fight")
        self.assertIn("leftovers", useful)
        self.assertEqual(suggested("Klutz", "Thick Fat"), set())
        self.assertEqual(suggested("Klutz", "Neutralizing Gas"), useful, "Gas switches Klutz off in turn")

    def test_a_klutz_holder_ends_with_the_item_the_chosen_outcome_gives_it(self):
        """``outcomes`` checks that no outcome leaves the traded item on the live battle."""
        for move in ("trick", "switcheroo"):
            for status in (None, "par", "slp", "frz"):
                with self.subTest(move=move, status=status):
                    trader = mon(item="leftovers", speed=200, status=status)
                    turn = self.turn(trader, mon(item="lifeorb", ability="klutz"), move)
                    items = {(s.user.active.item, s.opponent.active.item) for _, s in turn}
                    stopped = {("leftovers", "lifeorb")} if status else set()
                    self.assertEqual(items, {("lifeorb", "leftovers")} | stopped)

    # --- Double Shock ---------------------------------------------------------------

    def test_double_shock_works_for_a_user_that_moves_second(self):
        user = mon(types=["electric", "fighting"], speed=1)
        for foe in (None, "rattled", "cottondown"):
            with self.subTest(foe=foe):
                for _, after in self.turn(user, mon(ability=foe, speed=200), "doubleshock", "crunch"):
                    self.assertLess(after.opponent.active.hp, H)

    # --- Sleep ----------------------------------------------------------------------

    def test_comatose_is_asleep_for_dream_eater_and_awake_for_everything_else(self):
        holder = self.holder("comatose")
        turn = self.turn(mon(speed=200, hp=400), holder, "dreameater")
        self.assertGreater(next(iter(self.hp(turn, USER))), 400, "the user heals half of what it dealt")
        turn = self.turn(mon(speed=200, hp=400), mon(speed=1), "dreameater")
        self.assertEqual(self.hp(turn, FOE), {H}, "an awake target is no use")
        for attacker in (None, GAS, "moldbreaker"):
            turn = self.turn(mon(speed=200, ability=attacker), holder, "dreameater")
            self.assertLess(max(self.hp(turn, FOE)), H, "nothing switches Comatose off")
            for move in ("thunderwave", "toxic", "willowisp"):
                with self.subTest(attacker=attacker, move=move):
                    turn = self.turn(mon(speed=200, ability=attacker), holder, move)
                    self.assertEqual(self.status(turn, FOE), {None})
        for orb in ("flameorb", "toxicorb"):
            turn = self.turn(mon(), mon(ability="comatose", item=orb), "splash")
            self.assertEqual(self.status(turn, FOE), {None}, orb)
        turn = self.turn(mon(ability="baddreams"), mon(ability="comatose", speed=1), "splash", "splash")
        self.assertEqual(self.hp(turn, FOE), {875}, "Bad Dreams reaches it")
        turn = self.turn(mon(ability="comatose", speed=200), mon(), "tackle")
        self.assertGreater(next(iter(self.lost(turn, FOE))), 0, "it is not too sleepy to move")

    def test_hex_and_wake_up_slap_are_twice_as_strong_against_a_sleeper(self):
        def dealt(move, attacker=None, **target):
            return damage(mon(ability=attacker, speed=200), mon(types=["water"], speed=1, **target), move)

        for move in ("hex", "wakeupslap"):
            with self.subTest(move=move):
                plain = dealt(move)
                self.assertRatio(2.0, dealt(move, status="slp") / plain, 0.03)
                for attacker in (None, GAS, "moldbreaker"):
                    self.assertRatio(2.0, dealt(move, attacker, ability="comatose") / plain, 0.03)
        self.assertRatio(2.0, dealt("hex", status="par") / dealt("hex"), 0.03)
        self.assertRatio(1.0, dealt("wakeupslap", status="par") / dealt("wakeupslap"), 0.01)

    def test_wake_up_slap_wakes_whom_it_hits(self):
        sleeper = mon(speed=1, status="slp")
        turn = self.turn(mon(speed=200), sleeper, "wakeupslap", "tackle")
        self.assertEqual(self.status(turn, FOE), {None})
        self.assertLess(max(self.hp(turn, USER)), H, "in time to move")
        shielded = self.turn(mon(speed=200), self.behind_a_substitute(sleeper), "wakeupslap")
        self.assertIn("slp", self.status(shielded, FOE), "a Substitute sleeps through it")

    def test_rest_fails_for_whoever_cannot_be_put_to_sleep(self):
        cases = (
            ("plain", mon(speed=200, hp=300), mon(), True),
            ("comatose", mon(speed=200, hp=300, ability="comatose"), mon(), False),
            ("comatose under gas", mon(speed=200, hp=300, ability="comatose"), mon(ability=GAS), False),
            ("comatose with a shield", mon(speed=200, hp=300, ability="comatose", item="abilityshield"), mon(ability=GAS), False),
            ("minior, shields up", minior("miniormeteor", 600), mon(), False),
            ("minior, shields down", minior("miniormeteor", 300), mon(), True),
        )
        for name, user, foe, sleeps in cases:
            with self.subTest(who=name):
                turn = self.turn(user, foe, "rest")
                self.assertEqual(self.status(turn, USER), {"slp" if sleeps else None})
                self.assertEqual(self.hp(turn, USER), {float(H) if sleeps else user.hp})

    # --- Shields Down ---------------------------------------------------------------

    def test_shields_down_follows_the_hp(self):
        core, meteor = "minior", "miniormeteor"
        for species in (core, meteor):
            with self.subTest(species=species):
                for label, hp, shielded in (("above half", 700, True), ("half", 500, False), ("below", 200, False)):
                    turn = self.turn(mon(speed=200), minior(species, hp, speed=1), "thunderwave")
                    self.assertEqual(self.status(turn, FOE), {None} if shielded else {None, "par"}, label)
                    turn = self.turn(mon(speed=200, ability=GAS), minior(species, hp, speed=1), "thunderwave")
                    self.assertEqual(self.status(turn, FOE), {None} if shielded else {None, "par"}, "gas can't reach it")
                    orb = minior(species, hp)
                    orb.item = "flameorb"
                    turn = self.turn(mon(), orb, "splash")
                    self.assertEqual(self.status(turn, FOE), {None} if shielded else {"brn"}, label)
                    # The shields are no cover from the weather.
                    turn = self.turn(mon(), minior(species, hp), "splash", weather=constants.HAIL)
                    self.assertEqual(self.hp(turn, FOE), {hp - 62}, label)
                # The shields decide the form, not the species.
                other = meteor if species == core else core
                self.assertEqual(
                    damage(mon(speed=200), minior(species, H), "tackle"),
                    damage(mon(speed=200), minior(other, H), "tackle"),
                    "the damage taken with the shields up",
                )
                self.assertEqual(
                    damage(minior(species, 200), mon(), "tackle"),
                    damage(minior(other, 200), mon(), "tackle"),
                    "the damage dealt with the shields down",
                )
        orange = minior(core)
        orange.id = "miniororange"
        for hp in (H, 200):
            orange.hp = hp
            self.assertEqual(
                damage(mon(speed=200), orange, "tackle"), damage(mon(speed=200), minior(core, hp), "tackle"), "any colour"
            )
        shown = minior(core, 200)

        def stats(pokemon):
            return (pokemon.attack, pokemon.defense, pokemon.special_attack, pokemon.special_defense, pokemon.speed)

        before = stats(shown)
        damage(mon(speed=200), shown, "tackle")
        outcomes(state(shown, mon()), "splash", "splash")
        self.assertEqual(stats(shown), before, "only the engine's view of the stats changes")

    def test_shields_down_does_nothing_for_anyone_but_minior(self):
        other = mon(ability="shieldsdown", types=["normal"], speed=1)
        turn = self.turn(mon(speed=200), other, "toxic")
        self.assertIn("tox", self.status(turn, FOE))
        turn = self.turn(mon(ability="shieldsdown", speed=200, hp=600), mon(), "rest")
        self.assertEqual(self.status(turn, USER), {"slp"})
        orb = mon(ability="shieldsdown", types=["normal"], item="flameorb")
        self.assertEqual(self.status(self.turn(mon(), orb, "splash"), FOE), {"brn"})

    def test_shields_down_waits_for_the_end_of_the_turn(self):
        core, meteor = "minior", "miniormeteor"

        def answer(species, hp, first, move="rockslide"):
            """The damage a slower Minior at ``hp`` deals after the foe's ``first``."""
            foe = mon(speed=200)
            turn = self.turn(foe, minior(species, hp, speed=1), first, move)
            return {H - s.user.active.hp for _, s in turn if s.user.active.hp < H}

        for species in (core, meteor):
            with self.subTest(species=species):
                broken = self.turn(mon(speed=200), minior(species, 505, speed=1), "tackle")
                self.assertTrue(max(self.hp(broken, FOE)) <= 500, "the hit brings it to half")
                self.assertEqual(answer(species, 505, "tackle"), answer(species, 505, "splash"))
                self.assertNotEqual(answer(species, 500, "splash"), answer(species, 505, "splash"))
                # Scald's burn comes after the damage that brings it below half.
                turn = self.turn(mon(speed=200), minior(species, 505, speed=1), "scald")
                self.assertLess(max(self.hp(turn, FOE)), 501)
                self.assertEqual(self.status(turn, FOE), {None}, "still shielded this turn")
                # So does the orb at the end of it.
                hurt = minior(species, 505, speed=1)
                hurt.item = "flameorb"
                turn = self.turn(mon(speed=200), hurt, "tackle")
                self.assertEqual(self.status(turn, FOE), {None}, "the orb works before the shields drop")
                # Nihil Light works out its damage on a target of its own making.
                hurt = {}
                for move in ("splash", "takedown"):
                    user, foe = minior(species, 503, speed=200), mon(types=["dragon"], speed=1)
                    before = min(self.hp(self.turn(user, foe, move), USER))
                    self.assertEqual(before > 500, move == "splash", "the recoil brings it below half")
                    after = min(self.hp(self.turn(user, foe, move, "nihillight"), USER))
                    hurt[move] = before - after
                self.assertEqual(hurt["takedown"], hurt["splash"])
        # Its form sets who moves first, too: Core is the faster one.
        for species in (core, meteor):
            for hp, fast in ((H, False), (200, True)):
                with self.subTest(species=species, hp=hp):
                    between = (minior(core).speed + minior(meteor).speed) // 2
                    turn = self.turn(minior(species, hp), mon(speed=between, hp=1), "tackle", "tackle")
                    self.assertEqual(self.hp(turn, USER) == {hp}, fast)
        # Moves that set their power by a stat read the form's as well.
        for move in ("foulplay", "gyroball", "electroball"):
            for hp in (H, 200):
                with self.subTest(move=move, hp=hp):
                    self.assertEqual(
                        damage(mon(speed=200), minior(core, hp), move),
                        damage(mon(speed=200), minior(meteor, hp), move),
                    )

    def test_shields_down_shifts_each_stat_by_its_own_training(self):
        """Each form stat follows its own level, IVs, EVs and nature — not one
        line fitted across them."""
        from Ankimon.poke_engine_hooks.ability_rules import shields_down

        def ankimon_stat(base, ev, multiplier):
            return int((5 + int((2 * base + 31 + int(ev / 4)) * 50 / 100)) * multiplier)

        holder = minior("minior", 700, speed=1)  # shields up: the Meteor stats show
        holder.nature = "modest"  # -Attack, +Special Attack
        holder.evs = (0, 0, 84, 252, 0, 0)
        holder.attack = ankimon_stat(100, 0, 0.9)
        holder.defense = ankimon_stat(60, 84, 1.0)
        holder.special_attack = ankimon_stat(100, 252, 1.1)
        holder.special_defense = ankimon_stat(60, 0, 1.0)
        holder.speed = ankimon_stat(120, 0, 1.0)
        self.assertEqual(
            shields_down._stats_shown(holder),
            {
                "attack": ankimon_stat(60, 0, 0.9),
                "defense": ankimon_stat(100, 84, 1.0),
                "special_attack": ankimon_stat(60, 252, 1.1),
                "special_defense": ankimon_stat(100, 0, 1.0),
                "speed": ankimon_stat(60, 0, 1.0),
            },
            "Meteor's stats for a trained Core, each by its own inputs",
        )

    def test_shields_down_finds_the_other_forms_stat_for_any_training(self):
        from Ankimon.poke_engine_hooks.ability_rules import shields_down

        def stat(base, iv, ev, level, multiplier):
            return int((5 + int((2 * base + iv + int(ev / 4)) * level / 100)) * multiplier)

        worst = 0
        for nature, multiplier in (("calm", 1.1), ("serious", 1.0), ("rash", 0.9)):
            for level in (5, 17, 50, 60, 83, 100):
                for iv in range(32):
                    for ev in (0, 37, 252):
                        for own, other in ((60, 100), (100, 60)):
                            shown = shields_down._form_stat(
                                stat(own, iv, ev, level, multiplier), own, other, level, ev, "spd", nature
                            )
                            worst = max(worst, abs(shown - stat(other, iv, ev, level, multiplier)))
        self.assertLessEqual(worst, 2)

    # --- Neutralizing Gas -----------------------------------------------------------

    def test_neutralizing_gas_reaches_every_ability(self):
        """One scenario per ability: with no ability, with it, with it under gas."""
        plain = self.holder
        cases = [
            # ability, holder, the move the foe uses, what to read, on which side
            ("armortail", plain("armortail"), "quickattack", lambda p: p.hp, FOE),
            ("queenlymajesty", plain("queenlymajesty"), "quickattack", lambda p: p.hp, FOE),
            ("goodasgold", plain("goodasgold"), "thunderwave", lambda p: p.status, FOE),
            ("clearbody", plain("clearbody"), "growl", lambda p: stage(p, ATK), FOE),
            ("fullmetalbody", plain("fullmetalbody"), "growl", lambda p: stage(p, ATK), FOE),
            ("whitesmoke", plain("whitesmoke"), "growl", lambda p: stage(p, ATK), FOE),
            ("hypercutter", plain("hypercutter"), "growl", lambda p: stage(p, ATK), FOE),
            ("rattled", plain("rattled"), "crunch", lambda p: stage(p, SPE), FOE),
            ("oblivious", plain("oblivious"), "taunt", lambda p: "taunt" in p.volatile_status, FOE),
            ("owntempo", plain("owntempo"), "confuseray", lambda p: "confusion" in p.volatile_status, FOE),
            ("mirrorarmor", plain("mirrorarmor"), "growl", lambda p: stage(p, ATK), USER),
            ("sturdy", frail(ability="sturdy"), "tackle", lambda p: p.hp, FOE),
            ("flashfire", plain("flashfire"), "flamethrower", lambda p: p.hp, FOE),
            ("dryskin", plain("dryskin"), "flamethrower", taken, FOE),
            ("magicguard", mon(ability="magicguard", speed=1, status="brn"), "splash", lambda p: p.hp, FOE),
            ("overcoat", plain("overcoat"), "splash", lambda p: p.hp, FOE),
            ("windrider", plain("windrider"), "gust", lambda p: p.hp, FOE),
            ("cottondown", plain("cottondown"), "tackle", lambda p: stage(p, SPE), USER),
            ("unaware", plain("unaware"), "psychic", taken, FOE),
            ("darkaura", plain("darkaura"), "darkpulse", taken, FOE),
        ]
        for ability, holder, move, read, side in cases:
            weather = constants.SAND if ability == "overcoat" else None
            with self.subTest(ability=ability):
                foe = mon(speed=200)
                gas = mon(speed=200, ability=GAS)
                if ability == "unaware":
                    foe.special_attack_boost = gas.special_attack_boost = 2
                bare = copy.deepcopy(holder)
                bare.ability = None
                shielded = copy.deepcopy(holder)
                shielded.item = "abilityshield"
                # The foe uses the move: against the holder, against the holder
                # without its ability, and against the holder from under gas.
                runs = ((foe, holder), (foe, bare), (gas, holder))
                with_it, without_it, under_gas = [
                    self.seen(self.turn(user, other, move, weather=weather), side, read)
                    for user, other in runs
                ]
                self.assertNotEqual(with_it, without_it, "the ability changes nothing here")
                self.assertEqual(under_gas, without_it, "under gas it behaves as if it had no ability")
                kept = self.seen(self.turn(gas, shielded, move, weather=weather), side, read)
                self.assertEqual(kept, with_it, "an Ability Shield keeps it working under gas")

    def test_neutralizing_gas_leaves_stance_change_alone(self):
        def stance(ability):
            user = bridge.Pokemon.from_state_pokemon_dict(BattlePokemon("aegislash", 50).to_dict())
            user.types = ["steel", "ghost"]
            user.ability = "stancechange"
            turn = self.turn(user, mon(ability=ability, speed=1), "ironhead")
            return self.seen(turn, USER, lambda p: p.attack), self.lost(turn, FOE)

        self.assertEqual(stance(GAS), stance(None))

    def test_neutralizing_gas_reaches_the_weather_the_items_and_the_attackers_own_abilities(self):
        for ability in ("airlock", "cloudnine"):
            with self.subTest(ability=ability):
                turn = self.turn(mon(types=["normal"]), mon(ability=ability), "splash", weather=constants.SAND)
                self.assertEqual(self.lost(turn, USER), {0})
                turn = self.turn(mon(types=["normal"], ability=GAS), mon(ability=ability), "splash", weather=constants.SAND)
                self.assertEqual(self.lost(turn, USER), {62})
        holder = mon(ability="klutz", item="lifeorb", speed=200)
        turn = self.turn(mon(speed=1), holder, "splash", "tackle")
        self.assertEqual(self.lost(turn, FOE), {0})
        turn = self.turn(mon(speed=1, ability=GAS), holder, "splash", "tackle")
        self.assertEqual(self.lost(turn, FOE), {100.0})
        for ability, move, wanted in (("transistor", "thunderbolt", 1.3), ("reckless", "woodhammer", 1.2)):
            with self.subTest(ability=ability):
                user = mon(ability=ability, speed=200)
                self.assertRatio(wanted, damage(user, mon(), move) / damage(mon(speed=200), mon(), move), 0.01)
                under_gas = self.turn(user, mon(ability=GAS), move)
                without = self.turn(mon(speed=200), mon(ability=GAS), move)
                self.assertEqual(next(iter(self.lost(under_gas, FOE))), next(iter(self.lost(without, FOE))))

    def test_neutralizing_gas_ends_where_the_branch_leaves_its_holder(self):
        """The mask reads the state the resolution acts on. Turn so far
        reversed, a fainted holder would stand up again and a knocked-off
        Ability Shield would be back in hand."""
        dancer = mon(ability="simple", speed=1)
        gas = mon(ability=GAS, speed=200, hp=1)
        turn = self.turn(dancer, gas, "swordsdance", "flareblitz")
        self.assertEqual(self.stage(turn, USER, ATK), {4}, "the Gas holder fainted on its own recoil")
        dancer = mon(ability="simple", speed=1, item="abilityshield")
        gas = mon(ability=GAS, speed=200)
        turn = self.turn(dancer, gas, "swordsdance", "knockoff")
        self.assertEqual(self.stage(turn, USER, ATK), {2}, "Knock Off took the shield before the dance")
        gas = mon(ability=GAS, speed=200)
        turn = self.turn(dancer, gas, "swordsdance", "splash")
        self.assertEqual(self.stage(turn, USER, ATK), {4}, "with the shield the Simple stays")

    def test_the_mask_follows_the_phases_of_the_end_of_a_turn(self):
        """Weather chip that faints the Neutralizing Gas holder mid-pass frees
        the other battler's Magic Guard before the burn resolves."""
        burned = mon(ability="magicguard", speed=200, status=constants.BURN)
        burned.types = ["steel"]
        gas = mon(ability=GAS, speed=1, hp=62)
        turn = self.turn(burned, gas, "splash", "splash", weather=constants.SAND)
        self.assertEqual(self.hp(turn, FOE), {0}, "the sand fainted the Gas holder")
        self.assertEqual(self.hp(turn, USER), {H}, "and the burn never resolved on it")
        gas = mon(ability=GAS, speed=1)
        turn = self.turn(burned, gas, "splash", "splash", weather=constants.SAND)
        self.assertEqual(self.hp(turn, USER), {H - 62}, "with the Gas holder standing the burn lands")

    def test_overcoat_takes_no_sand_bonus_against_a_delayed_hit(self):
        def delayed(side, weather):
            """The HP Future Sight costs a holder on ``side`` on the turn it lands."""
            battlers = [mon(ability="overcoat"), mon()]
            st = state(*(battlers if side == USER else battlers[::-1]), weather)
            other = getattr(st, FOE if side == USER else USER)
            other.future_sight = (1, other.active.id)
            (landed,) = self.lost(outcomes(st, "splash", "splash"), side)
            return landed

        for side in (USER, FOE):
            with self.subTest(side=side):
                self.assertGreater(delayed(side, None), 0)
                self.assertEqual(
                    delayed(side, constants.SAND),
                    delayed(side, None),
                    "the sand's Special Defence bonus is not an Overcoat holder's",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
