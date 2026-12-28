"""Every Mega and Primal ability does what it should in a real battle turn (#1143, #1146).

Walks every ability a Mega or Primal form has in ``pokedex.json``. Each one must
either pass a check below that drives the real engine (through the bridge, so
Ankimon's patches are in force) or sit in NO_BATTLE_EFFECT with the reason it
cannot do anything in Ankimon's one-on-one wild battles. A Mega added later with
an ability nobody checked fails this probe instead of silently doing nothing.
"""

import copy
import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
# Tier-1 probe even under a Python with Qt installed.
sys.modules["aqt"] = None
sys.modules["PyQt6"] = None

from harness.bootstrap import bootstrap

_PROFILE = tempfile.TemporaryDirectory(prefix="ankimon_mega_abilities_")
bootstrap(_PROFILE.name)

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine_hooks.patches import abilities as battle_abilities
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.battle import Pokemon as BattlePokemon
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.find_state_instructions import get_effective_speed

ROOT = pathlib.Path(__file__).resolve().parents[2]
POKEDEX = json.loads(
    (ROOT / "src/Ankimon/data_files/pokedex.json").read_text(encoding="utf-8")
)

NO_BATTLE_EFFECT = {
    "healer": "cures an adjacent ally's status; Ankimon battles have no allies",
    "stalwart": "ignores move redirection, which only exists in double battles",
    "regenerator": "heals on switching out; Ankimon swaps team members outside the engine",
}


def _id(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def is_mega_or_primal(entry):
    """Some forms have more to their name: Tatsugiri's is "Curly-Mega"."""
    forme = entry.get("forme") or ""
    return "Mega" in forme.split("-") or forme == "Primal"


def mega_abilities():
    out = {}
    for key, entry in POKEDEX.items():
        if is_mega_or_primal(entry):
            for ability in (entry.get("abilities") or {}).values():
                out.setdefault(_id(ability), []).append(key)
    return out


# --- Building and running real engine turns ---------------------------------------

H = 1000  # max HP: large, so damage ratios are not lost to integer rounding


def mon(name="mew", ability=None, types=None, hp=H, speed=100, item=None, status=None):
    p = bridge.Pokemon.from_state_pokemon_dict(BattlePokemon(name, 50).to_dict())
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


def state(user, opponent, weather=None, field=None):
    st = bridge._AnkimonEngineState(
        bridge.reset_side(user), bridge.reset_side(opponent), weather, field, False
    )
    st._ankimon_booster_sides = set()
    st._ankimon_bench_items = {}
    return st


def outcomes(st, user_move, opponent_move):
    """[(probability, resulting state)] for one turn."""
    results = []
    for outcome in bridge.get_all_state_instructions(
        bridge.StateMutator(copy.deepcopy(st)), user_move, opponent_move
    ):
        after = copy.deepcopy(st)
        bridge.StateMutator(after).apply(outcome.instructions)
        results.append((outcome.percentage, after))
    return results


def expected(st, user_move, opponent_move, read):
    return sum(p * read(after) for p, after in outcomes(st, user_move, opponent_move))


def damage(attacker, defender, move, weather=None, field=None):
    """Expected damage the user's ``move`` deals the opponent, who does nothing."""
    st = state(attacker, defender, weather, field)
    before = defender.hp
    return expected(st, move, "splash", lambda s: before - s.opponent.active.hp)


def ratio(
    move,
    holder_side,
    ability,
    *,
    attacker=None,
    defender=None,
    weather=None,
    field=None,
):
    """Damage with ``ability`` on ``holder_side`` divided by damage without it."""

    def run(with_ability):
        a = copy.deepcopy(attacker) if attacker else mon()
        d = copy.deepcopy(defender) if defender else mon()
        (a if holder_side == "attacker" else d).ability = (
            ability if with_ability else None
        )
        return damage(a, d, move, weather, field)

    base = run(False)
    return run(True) / base if base else float("inf")


def acts_like(t, weather, plain):
    """``weather`` does to moves and Speed what ``plain`` rain or sun does."""
    for move in ("thunder", "hurricane", "weatherball", "solarbeam"):
        for side in ("user", "opponent"):

            def odds(sky):
                st = state(mon(speed=200), mon(types=["ghost"]), sky)
                pair = (move, "splash") if side == "user" else ("splash", move)
                foe = "opponent" if side == "user" else "user"
                return expected(st, *pair, lambda s: getattr(s, foe).active.hp < H)

            t.assertAlmostEqual(odds(weather), odds(plain), msg=(move, side))
    t.assertAlmostEqual(
        damage(mon(), mon(types=["ghost"]), "weatherball", weather),
        damage(mon(), mon(types=["ghost"]), "weatherball", plain),
    )
    for move in ("synthesis", "morningsun", "moonlight", "growth"):

        def after(sky):
            return [
                (a.user.active.hp, boost(a.user.active, constants.ATTACK))
                for _, a in outcomes(state(mon(hp=100), mon(), sky), move, "splash")
            ]

        t.assertEqual(after(weather), after(plain), move)
        if move != "growth" or plain == constants.SUN:
            t.assertNotEqual(after(weather), after(None), move)
    for ability in ("swiftswim", "chlorophyll"):

        def speed(sky):
            st = state(mon(ability=ability), mon(), sky)
            return get_effective_speed(st, st.user)

        t.assertEqual(speed(weather), speed(plain), ability)
        # Air Lock and Cloud Nine switch these off like any other weather.
        st = state(mon(ability=ability), mon(ability="cloudnine"), weather)
        t.assertEqual(get_effective_speed(st, st.user), speed(None), ability)


def enter(st, both=True):
    bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=both)
    return st


def boost(pokemon, stat):
    return pokemon.get_boost_from_boost_string(stat)


# --- Checks, one per ability ----------------------------------------------------------


class Checks:
    """``check_<abilityid>(t)``: assert the ability's effect with ``t`` (a TestCase)."""

    # Primal and Delta Stream weather -------------------------------------------------
    def check_primordialsea(self, t):
        for side in ("user", "opponent"):
            holder = mon("kyogre", "primordialsea", ["water"])
            foe = mon("charizard", None, ["fire", "flying"])
            st = enter(state(*((holder, foe) if side == "user" else (foe, holder))))
            t.assertEqual(st.weather, constants.HEAVY_RAIN, side)
        st = enter(
            state(
                mon("charizard", "drought"), mon("kyogre", "primordialsea", ["water"])
            )
        )
        t.assertEqual(st.weather, constants.HEAVY_RAIN, "Drought cannot replace it")
        t.assertEqual(
            damage(mon(), mon(types=["water"]), "flamethrower", constants.HEAVY_RAIN), 0
        )
        st = state(mon(), mon(), constants.HEAVY_RAIN)
        after = outcomes(st, "sunnyday", "splash")
        t.assertTrue(
            all(s.weather == constants.HEAVY_RAIN for _, s in after), "Sunny Day fails"
        )
        acts_like(t, constants.HEAVY_RAIN, constants.RAIN)
        t.assertTrue(
            all(
                a.opponent.active.hp < H
                for _, a in outcomes(
                    state(mon(), mon(), constants.HEAVY_RAIN), "thunder", "splash"
                )
            ),
            "Thunder never misses",
        )

    def check_desolateland(self, t):
        st = enter(
            state(
                mon("blastoise", None, ["water"]),
                mon("groudon", "desolateland", ["ground"]),
            )
        )
        t.assertEqual(st.weather, constants.DESOLATE_LAND)
        t.assertEqual(
            damage(mon(), mon(types=["ground"]), "surf", constants.DESOLATE_LAND), 0
        )
        acts_like(t, constants.DESOLATE_LAND, constants.SUN)
        t.assertGreater(
            damage(mon(), mon(), "solarbeam", constants.DESOLATE_LAND), 0, "no charging"
        )

    def check_deltastream(self, t):
        for side in ("user", "opponent"):
            holder = mon("rayquaza", "deltastream", ["dragon", "flying"])
            foe = mon("lapras", None, ["water", "ice"])
            st = enter(state(*((holder, foe) if side == "user" else (foe, holder))))
            t.assertEqual(st.weather, battle_abilities.DELTA_STREAM, side)
        rayquaza = mon("rayquaza", None, ["dragon", "flying"])
        calm = damage(mon(), rayquaza, "icebeam")
        windy = damage(mon(), rayquaza, "icebeam", battle_abilities.DELTA_STREAM)
        t.assertAlmostEqual(
            windy / calm, 0.5, delta=0.05, msg="Flying's Ice weakness is gone"
        )
        t.assertAlmostEqual(
            damage(mon(), rayquaza, "dragonpulse", battle_abilities.DELTA_STREAM)
            / damage(mon(), rayquaza, "dragonpulse"),
            1.0,
            delta=0.02,
            msg="Dragon's own weakness stays",
        )
        st = enter(
            state(
                mon("kyogre", "drizzle"),
                mon("rayquaza", "deltastream", ["dragon", "flying"]),
            )
        )
        t.assertEqual(
            st.weather, battle_abilities.DELTA_STREAM, "Drizzle cannot replace it"
        )
        after = outcomes(
            state(mon(), mon(), battle_abilities.DELTA_STREAM), "raindance", "splash"
        )
        t.assertTrue(all(s.weather == battle_abilities.DELTA_STREAM for _, s in after))
        # It ends once its source has left (a companion switch replaced the holder).
        st = state(mon(), mon("lapras"), battle_abilities.DELTA_STREAM)
        enter(st, both=False)
        t.assertIsNone(st.weather)
        st = state(mon("rayquaza", "deltastream"), mon(), battle_abilities.DELTA_STREAM)
        enter(st, both=False)
        t.assertEqual(st.weather, battle_abilities.DELTA_STREAM)

    # Mega abilities the engine lacked --------------------------------------------------
    def check_watercompaction(self, t):
        st = state(mon(), mon(ability="watercompaction"))
        for _, after in outcomes(st, "watergun", "splash"):
            t.assertEqual(boost(after.opponent.active, constants.DEFENSE), 2)
        for _, after in outcomes(st, "tackle", "splash"):
            t.assertEqual(boost(after.opponent.active, constants.DEFENSE), 0)

    def check_berserk(self, t):
        st = state(mon(speed=200), mon(ability="berserk", hp=H // 2 + 10))
        crossed = [
            boost(a.opponent.active, constants.SPECIAL_ATTACK)
            for _, a in outcomes(st, "tackle", "splash")
            if 0 < a.opponent.active.hp <= H // 2
        ]
        t.assertTrue(crossed and all(b == 1 for b in crossed))
        st = state(mon(speed=200), mon(ability="berserk"))
        for _, after in outcomes(st, "tackle", "splash"):
            t.assertEqual(boost(after.opponent.active, constants.SPECIAL_ATTACK), 0)

    def check_spicyspray(self, t):
        for _, after in outcomes(
            state(mon(), mon(ability="spicyspray")), "tackle", "splash"
        ):
            t.assertEqual(after.user.active.status, constants.BURN)
        for _, after in outcomes(
            state(mon(types=["fire"]), mon(ability="spicyspray")), "tackle", "splash"
        ):
            t.assertIsNone(after.user.active.status, "Fire types do not burn")

    def check_innardsout(self, t):
        st = state(mon(speed=200), mon(ability="innardsout", hp=40))
        for _, after in outcomes(st, "tackle", "splash"):
            if after.opponent.active.hp == 0:
                t.assertEqual(after.user.active.hp, H - 40)
                break
        else:
            t.fail("the holder never fainted")
        st = state(
            mon(ability="magicguard", speed=200), mon(ability="innardsout", hp=40)
        )
        for _, after in outcomes(st, "tackle", "splash"):
            t.assertEqual(
                after.user.active.hp, H, "Magic Guard takes no indirect damage"
            )

    def check_eelevate(self, t):
        t.assertEqual(damage(mon(), mon(ability="eelevate"), "earthquake"), 0)
        t.assertGreater(
            damage(mon(ability="moldbreaker"), mon(ability="eelevate"), "earthquake"), 0
        )
        t.assertFalse(mon(ability="eelevate").is_grounded())
        st = state(mon(ability="eelevate", speed=200), mon(hp=5))
        for _, after in outcomes(st, "tackle", "splash"):
            best = after.user.active.get_highest_stat()
            t.assertEqual(
                boost(after.user.active, best), 1, "a knockout raises its best stat"
            )

    def check_soulheart(self, t):
        st = state(mon(ability="soulheart", speed=200), mon(hp=5))
        for _, after in outcomes(st, "tackle", "splash"):
            t.assertEqual(boost(after.user.active, constants.SPECIAL_ATTACK), 1)

    def check_steadfast(self, t):
        # The engine plays Fake Out without its first-turn flinch, so start flinched.
        for ability, speed in (("steadfast", 1), (None, 0)):
            holder = mon(ability=ability)
            holder.volatile_status.add(constants.FLINCH)
            for _, after in outcomes(state(holder, mon()), "tackle", "splash"):
                t.assertEqual(after.opponent.active.hp, H, "the flinch stops the move")
                t.assertEqual(boost(after.user.active, constants.SPEED), speed, ability)

    def check_baddreams(self, t):
        st = state(mon(ability="baddreams"), mon(status=constants.SLEEP))
        asleep = [
            a
            for _, a in outcomes(st, "splash", "splash")
            if a.opponent.active.status == constants.SLEEP
        ]
        t.assertTrue(asleep)
        for after in asleep:
            t.assertEqual(after.opponent.active.hp, H - H // 8)
        st = state(mon(ability="baddreams"), mon())
        t.assertEqual(
            expected(st, "splash", "splash", lambda s: s.opponent.active.hp), H
        )

    def check_trace(self, t):
        st = enter(state(mon(ability="trace"), mon(ability="intimidate")))
        t.assertEqual(st.user.active.ability, "intimidate")
        t.assertEqual(
            boost(st.opponent.active, constants.ATTACK),
            -1,
            "the traced Intimidate fires",
        )
        st = enter(state(mon(ability="levitate"), mon(ability="trace")))
        t.assertEqual(st.opponent.active.ability, "levitate")
        st = enter(state(mon(ability="trace"), mon(ability="stancechange")))
        t.assertEqual(st.user.active.ability, "trace", "Stance Change cannot be traced")

    def check_auraguard(self, t):
        t.assertAlmostEqual(ratio("tackle", "defender", "auraguard"), 0.5, delta=0.06)
        t.assertAlmostEqual(ratio("swift", "defender", "auraguard"), 1.0, delta=0.02)
        breaker = mon(ability="moldbreaker")
        t.assertAlmostEqual(
            damage(breaker, mon(ability="auraguard"), "tackle")
            / damage(breaker, mon(), "tackle"),
            1.0,
            delta=0.02,
        )

    def check_firemane(self, t):
        t.assertAlmostEqual(
            ratio("flamethrower", "attacker", "firemane"), 1.5, delta=0.06
        )
        t.assertAlmostEqual(ratio("surf", "attacker", "firemane"), 1.0, delta=0.02)

    def check_dragonize(self, t):
        self._type_changer(t, "dragonize", "dragon")
        # Ankimon's type chart turns immunities into 1/8, not 0.
        t.assertLess(
            ratio("bodyslam", "attacker", "dragonize", defender=mon(types=["fairy"])),
            0.2,
        )

    def check_megasol(self, t):
        rain = ratio("flamethrower", "attacker", "megasol", weather=constants.RAIN)
        t.assertAlmostEqual(
            rain, 3.0, delta=0.2, msg="sun's 1.5x instead of rain's 0.5x"
        )
        t.assertAlmostEqual(ratio("surf", "attacker", "megasol"), 0.5, delta=0.06)
        st = state(mon(ability="megasol", speed=200), mon())
        t.assertTrue(
            all(
                a.opponent.active.hp < H for _, a in outcomes(st, "solarbeam", "splash")
            ),
            "Solar Beam fires without charging",
        )
        st = state(mon(speed=200), mon())
        t.assertTrue(
            all(
                a.opponent.active.hp == H
                for _, a in outcomes(st, "solarbeam", "splash")
            )
        )
        t.assertEqual(
            damage(mon(ability="megasol"), mon(), "flamethrower", constants.HEAVY_RAIN),
            0,
            "Primordial Sea still washes out Fire moves",
        )

    def check_piercingdrill(self, t):
        def through_protect(ability, move):
            st = state(mon(ability=ability, speed=50), mon(speed=200))
            return expected(st, move, "protect", lambda s: H - s.opponent.active.hp)

        open_hit = damage(mon(ability="piercingdrill"), mon(), "tackle")
        t.assertAlmostEqual(
            through_protect("piercingdrill", "tackle") / open_hit, 0.25, delta=0.06
        )
        t.assertEqual(
            through_protect("piercingdrill", "swift"), 0, "only contact moves pierce"
        )
        t.assertEqual(through_protect(None, "tackle"), 0)

    def check_parentalbond(self, t):
        st = state(mon(ability="parentalbond", speed=200), mon())
        for _, after in outcomes(st, "poweruppunch", "splash"):
            t.assertEqual(
                boost(after.user.active, constants.ATTACK), 2, "Power-Up Punch twice"
            )
        plain = state(mon(speed=200), mon())
        for _, after in outcomes(plain, "poweruppunch", "splash"):
            t.assertEqual(boost(after.user.active, constants.ATTACK), 1)
        bond = damage(mon(ability="parentalbond"), mon(), "bodyslam")
        once = damage(mon(), mon(), "bodyslam")
        t.assertAlmostEqual(bond / once, 1.25, delta=0.06)
        t.assertEqual(
            damage(mon(ability="parentalbond"), mon(), "seismictoss"),
            100,
            "two full hits",
        )
        t.assertAlmostEqual(
            ratio("doublekick", "attacker", "parentalbond"),
            1.0,
            delta=0.02,
            msg="multi-hit moves are not doubled",
        )
        # Endure lasts the turn: the second hit must not finish the first's 1 HP.
        for hp in (100, 1):
            st = state(mon(ability="parentalbond", speed=50), mon(hp=hp, speed=200))
            for _, after in outcomes(st, "bodyslam", "endure"):
                t.assertEqual(after.opponent.active.hp, 1, f"Endure from {hp} HP")
        # Each hit brings what the move does besides damage.
        bond = mon(ability="parentalbond", speed=200)

        def chance(move, happened, target=None):
            return expected(state(bond, target or mon()), move, "splash", happened)

        def target_boost(stat):
            return lambda s: boost(s.opponent.active, stat)

        t.assertEqual(chance("icywind", target_boost(constants.SPEED)), -2 * 0.95)
        for move, stat, single in (
            ("crunch", constants.DEFENSE, 0.2),
            ("psychic", constants.SPECIAL_DEFENSE, 0.1),
        ):
            t.assertAlmostEqual(chance(move, target_boost(stat)), -2 * single, msg=move)
        paralyzed = chance(
            "bodyslam", lambda s: s.opponent.active.status == constants.PARALYZED
        )
        t.assertAlmostEqual(paralyzed, 1 - 0.7**2)
        t.assertEqual(
            chance("superpower", lambda s: boost(s.user.active, constants.ATTACK)), -2
        )
        t.assertEqual(
            chance(
                "superpower",
                lambda s: boost(s.user.active, constants.ATTACK),
                mon(hp=10),
            ),
            -1,
            "a knocked-out target is hit once",
        )
        # The first hit breaks a Substitute, and the second gets through.
        strong = mon(ability="parentalbond", speed=200)
        strong.attack = 900
        st = state(strong, mon())
        st.opponent.active.volatile_status.add("substitute")
        for _, after in outcomes(st, "return", "splash"):
            t.assertNotIn("substitute", after.opponent.active.volatile_status)
            t.assertLess(after.opponent.active.hp, H)
        # A target that flinched doesn't get to move.
        st = state(bond, mon())
        flinched = expected(
            st,
            "headbutt",
            "swordsdance",
            lambda s: not target_boost(constants.ATTACK)(s),
        )
        t.assertAlmostEqual(flinched, 1 - 0.7**2)
        shielded, bare = mon(ability="multiscale"), mon()
        t.assertAlmostEqual(
            damage(bond, shielded, "return") / damage(mon(), bare, "return"),
            0.5 + 0.25,
            delta=0.02,
            msg="the second hit finds no Multiscale",
        )

    def check_skilllink(self, t):
        # The engine folds Bullet Seed's average 3.2 hits into its power.
        t.assertAlmostEqual(
            ratio("bulletseed", "attacker", "skilllink"), 5 / 3.2, delta=0.08
        )
        t.assertAlmostEqual(
            ratio("bonerush", "attacker", "skilllink"), 5 / 3.2, delta=0.08
        )
        t.assertAlmostEqual(
            ratio("scaleshot", "attacker", "skilllink"), 5 / 3.2, delta=0.08
        )

    def check_shadowtag(self, t):
        class P:
            def __init__(self, ability, type_=("Normal",), held_item=None, hp=100):
                self.ability, self.type, self.held_item, self.hp = (
                    ability,
                    list(type_),
                    held_item,
                    hp,
                )

        gengar = P("Shadow Tag", ("Ghost", "Poison"))
        t.assertTrue(battle_abilities.traps_player(gengar, P("Overgrow")))
        t.assertFalse(battle_abilities.traps_player(gengar, P("Levitate", ("Ghost",))))
        t.assertFalse(battle_abilities.traps_player(gengar, P("Run Away")))
        t.assertFalse(battle_abilities.traps_player(gengar, P("Neutralizing Gas")))
        t.assertFalse(
            battle_abilities.traps_player(gengar, P("Overgrow", held_item="Smoke Ball"))
        )
        t.assertFalse(battle_abilities.traps_player(gengar, P("Shadow Tag")))
        t.assertFalse(battle_abilities.traps_player(P("Levitate"), P("Overgrow")))

    # Mega abilities the engine already had (#1146 spot checks) -------------------------
    def check_contrary(self, t):
        st = enter(state(mon(ability="intimidate"), mon(ability="contrary")))
        t.assertEqual(boost(st.opponent.active, constants.ATTACK), 1)
        for _, after in outcomes(
            state(mon(ability="contrary", speed=200), mon()), "closecombat", "splash"
        ):
            t.assertEqual(boost(after.user.active, constants.DEFENSE), 1)

    def check_intimidate(self, t):
        st = enter(state(mon(ability="intimidate"), mon()))
        t.assertEqual(boost(st.opponent.active, constants.ATTACK), -1)

    def check_defiant(self, t):
        st = enter(state(mon(ability="intimidate"), mon(ability="defiant")))
        t.assertEqual(boost(st.opponent.active, constants.ATTACK), 1)
        for ability, stat in (
            ("defiant", constants.ATTACK),
            ("competitive", constants.SPECIAL_ATTACK),
        ):
            for move in ("leer", "stringshot", "icywind", "screech"):
                for side in ("user", "opponent"):
                    foe, holder = mon(speed=200), mon(ability=ability)
                    pair = (foe, holder) if side == "opponent" else (holder, foe)
                    moves = (move, "splash") if side == "opponent" else ("splash", move)
                    raised = {
                        boost(getattr(a, side).active, stat)
                        for _, a in outcomes(state(*pair), *moves)
                    }
                    t.assertIn(2, raised, (ability, move, side))
        for _, after in outcomes(
            state(mon(), mon(ability="defiant")), "growl", "splash"
        ):
            t.assertEqual(boost(after.opponent.active, constants.ATTACK), 1)
        # Each stat counts, but only one that really fell.
        noble = state(mon(speed=200), mon(ability="competitive"))
        for _, after in outcomes(noble, "nobleroar", "splash"):
            t.assertEqual(boost(after.opponent.active, constants.SPECIAL_ATTACK), 3)
        for change in ("item", "defense_boost"):
            holder = mon(ability="defiant")
            st = state(mon(speed=200), holder)
            setattr(
                st.opponent.active, change, "clearamulet" if change == "item" else -6
            )
            for _, after in outcomes(st, "leer", "splash"):
                t.assertEqual(boost(after.opponent.active, constants.ATTACK), 0, change)
        # A drop that comes back at the holder is the other Pokémon's doing.
        for ability, move, want in (
            ("magicbounce", "growl", 1),
            ("mirrorarmor", "growl", 1),
            ("cottondown", "return", 2),
        ):
            st = state(mon(ability="defiant", speed=200), mon(ability=ability))
            for _, after in outcomes(st, move, "splash"):
                t.assertEqual(boost(after.user.active, constants.ATTACK), want, ability)
        # What the holder does to itself doesn't count, and neither does a boost.
        for move in ("closecombat", "swordsdance"):
            for _, after in outcomes(
                state(mon(ability="defiant"), mon()), move, "splash"
            ):
                want = 2 if move == "swordsdance" else 0
                t.assertEqual(boost(after.user.active, constants.ATTACK), want, move)

    def check_drought(self, t):
        t.assertEqual(
            enter(state(mon(ability="drought"), mon())).weather, constants.SUN
        )

    def check_sandstream(self, t):
        t.assertEqual(
            enter(state(mon(ability="sandstream"), mon())).weather, constants.SAND
        )

    def check_snowwarning(self, t):
        t.assertEqual(
            enter(state(mon(ability="snowwarning"), mon())).weather,
            constants.ICE_WEATHER,
        )

    def check_electricsurge(self, t):
        t.assertEqual(
            enter(state(mon(ability="electricsurge"), mon())).field,
            constants.ELECTRIC_TERRAIN,
        )

    def check_adaptability(self, t):
        t.assertAlmostEqual(
            ratio("psychic", "attacker", "adaptability"), 2 / 1.5, delta=0.06
        )

    def _type_changer(self, t, ability, new_type):
        # A Normal move into a Ghost type does 1/8 (Ankimon's immunity); once the
        # ability retypes it, it lands normally.
        t.assertGreater(
            ratio("bodyslam", "attacker", ability, defender=mon(types=["ghost"])),
            5,
            new_type,
        )

    def check_aerilate(self, t):
        self._type_changer(t, "aerilate", "flying")

    def check_pixilate(self, t):
        self._type_changer(t, "pixilate", "fairy")

    def check_refrigerate(self, t):
        self._type_changer(t, "refrigerate", "ice")

    def check_fairyaura(self, t):
        t.assertAlmostEqual(
            ratio("moonblast", "attacker", "fairyaura"), 4 / 3, delta=0.06
        )

    def check_aurabreak(self, t):
        aura = mon(ability="fairyaura")
        broken = damage(aura, mon(ability="aurabreak"), "moonblast") / damage(
            aura, mon(), "moonblast"
        )
        t.assertAlmostEqual(broken, 0.75 / (4 / 3), delta=0.06)

    def check_hugepower(self, t):
        t.assertAlmostEqual(ratio("tackle", "attacker", "hugepower"), 2, delta=0.12)

    def check_purepower(self, t):
        t.assertAlmostEqual(ratio("tackle", "attacker", "purepower"), 2, delta=0.12)

    def check_ironfist(self, t):
        t.assertAlmostEqual(ratio("megapunch", "attacker", "ironfist"), 1.2, delta=0.06)

    def check_megalauncher(self, t):
        t.assertAlmostEqual(
            ratio("darkpulse", "attacker", "megalauncher"), 1.5, delta=0.06
        )

    def check_strongjaw(self, t):
        t.assertAlmostEqual(ratio("crunch", "attacker", "strongjaw"), 1.5, delta=0.06)

    def check_toughclaws(self, t):
        t.assertAlmostEqual(ratio("tackle", "attacker", "toughclaws"), 1.3, delta=0.06)

    def check_sharpness(self, t):
        t.assertAlmostEqual(ratio("slash", "attacker", "sharpness"), 1.5, delta=0.06)

    def check_technician(self, t):
        t.assertAlmostEqual(ratio("tackle", "attacker", "technician"), 1.5, delta=0.06)
        for move in ("dualwingbeat", "bulletseed", "tailslap", "doublekick"):
            t.assertAlmostEqual(
                ratio(move, "attacker", "technician"), 1.5, delta=0.06, msg=move
            )
        t.assertEqual(ratio("return", "attacker", "technician"), 1)

    def check_sheerforce(self, t):
        # Crunch's secondary effect deals no damage of its own, unlike a burn.
        t.assertAlmostEqual(ratio("crunch", "attacker", "sheerforce"), 1.3, delta=0.06)
        for move, cost in (("crunch", 0), ("earthquake", H / 10)):
            st = state(mon(ability="sheerforce", item="lifeorb"), mon())
            for _, after in outcomes(st, move, "splash"):
                t.assertEqual(H - after.user.active.hp, cost, move)
        st = state(mon(ability="sheerforce", item="lifeorb"), mon())
        t.assertAlmostEqual(
            expected(st, "crunch", "splash", lambda s: H - s.opponent.active.hp)
            / damage(mon(ability="sheerforce"), mon(), "crunch"),
            1.3,
            delta=0.02,
            msg="the orb still adds its power",
        )

    def check_sandforce(self, t):
        t.assertAlmostEqual(
            ratio(
                "rockslide",
                "attacker",
                "sandforce",
                weather=constants.SAND,
                defender=mon(types=["ground"]),
            ),
            1.3,
            delta=0.06,
        )  # a Ground-type target takes no sandstorm chip damage

    def check_solarpower(self, t):
        t.assertAlmostEqual(
            ratio("psychic", "attacker", "solarpower", weather=constants.SUN),
            1.5,
            delta=0.06,
        )
        for weather in (constants.SUN, constants.DESOLATE_LAND):
            t.assertEqual(ratio("crunch", "attacker", "solarpower", weather=weather), 1)

    def check_filter(self, t):
        t.assertAlmostEqual(ratio("shadowball", "defender", "filter"), 0.75, delta=0.06)

    def check_multiscale(self, t):
        t.assertAlmostEqual(ratio("tackle", "defender", "multiscale"), 0.5, delta=0.06)

    def check_thickfat(self, t):
        t.assertAlmostEqual(
            ratio("flamethrower", "defender", "thickfat"), 0.5, delta=0.06
        )

    def check_levitate(self, t):
        t.assertEqual(damage(mon(), mon(ability="levitate"), "earthquake"), 0)

    def check_moldbreaker(self, t):
        t.assertGreater(
            damage(mon(ability="moldbreaker"), mon(ability="levitate"), "earthquake"), 0
        )

    def check_voltabsorb(self, t):
        t.assertEqual(
            damage(mon(), mon(ability="voltabsorb", hp=H // 2), "thunderbolt"), -H // 4
        )

    def check_lightningrod(self, t):
        t.assertEqual(damage(mon(), mon(ability="lightningrod"), "thunderbolt"), 0)

    def check_bulletproof(self, t):
        t.assertEqual(damage(mon(), mon(ability="bulletproof"), "shadowball"), 0)

    def check_scrappy(self, t):
        t.assertGreater(
            ratio("tackle", "attacker", "scrappy", defender=mon(types=["ghost"])), 5
        )
        ghost, water = mon(types=["ghost"]), mon(types=["water"])
        for ability in ("scrappy", "mindseye"):
            lopunny = mon(ability=ability, types=["normal", "fighting"])
            for move in ("return", "closecombat", "superfang", "seismictoss"):
                t.assertEqual(
                    damage(lopunny, ghost, move), damage(lopunny, water, move), move
                )
            t.assertAlmostEqual(
                damage(lopunny, mon(types=["ghost", "ice"]), "closecombat")
                / damage(lopunny, ghost, "closecombat"),
                2,
                delta=0.02,
                msg="the other type still counts",
            )
        for move in ("shadowball", "payback", "thunderbolt"):
            t.assertEqual(
                ratio(move, "attacker", "scrappy", defender=ghost), 1, "only two types"
            )
        ground = mon(types=["ghost", "ground"])
        t.assertEqual(damage(mon(ability="scrappy"), ground, "thunderbolt"), 0)
        absorbing = mon(types=["ghost"], ability="voltabsorb")
        t.assertEqual(damage(mon(ability="scrappy"), absorbing, "thunderbolt"), 0)
        gas = mon(types=["ghost"], ability="neutralizinggas")
        t.assertEqual(
            damage(mon(ability="scrappy"), gas, "tackle"), damage(mon(), gas, "tackle")
        )
        st = state(mon(ability="scrappy"), ghost)
        t.assertAlmostEqual(
            expected(st, "guillotine", "splash", lambda s: s.opponent.active.hp == 0),
            0.3,
            msg="one-hit knockouts too",
        )

    def check_noguard(self, t):
        st = state(mon(ability="noguard", speed=200), mon())
        t.assertTrue(
            all(
                a.opponent.active.hp < H
                for _, a in outcomes(st, "dynamicpunch", "splash")
            )
        )
        for volatile in ("phantomforce", "shadowforce", "fly", "dig"):
            for holder in ("user", "opponent", None):
                hidden = mon(ability="noguard" if holder == "opponent" else None)
                hidden.volatile_status.add(volatile)
                user = mon(ability="noguard" if holder == "user" else None, speed=200)
                st = state(user, hidden)
                st.opponent.active.volatile_status.add(volatile)
                hit = expected(
                    st, "return", "splash", lambda s: s.opponent.active.hp < H
                )
                t.assertEqual(hit, 1 if holder else 0, (volatile, holder))

    def check_shellarmor(self, t):
        for ability in ("shellarmor", "battlearmor"):
            for move in ("wickedblow", "flowertrick", "surgingstrikes"):
                t.assertAlmostEqual(
                    ratio(move, "defender", ability), 1 / 1.5, delta=0.03, msg=move
                )
            t.assertEqual(ratio("return", "defender", ability), 1)

    def check_specialorder(self, t):
        for side in ("user", "opponent"):
            holder, foe = mon(ability="specialorder"), mon()
            st = enter(state(*((holder, foe) if side == "user" else (foe, holder))))
            raised = boost(getattr(st, side).active, constants.SPECIAL_ATTACK)
            t.assertEqual(raised, 1, side)

    def check_unseenfist(self, t):
        st = state(mon(ability="unseenfist", speed=50), mon(speed=200))
        t.assertGreater(
            expected(st, "tackle", "protect", lambda s: H - s.opponent.active.hp), 0
        )

    def check_infiltrator(self, t):
        foe = mon()
        foe.volatile_status.add(constants.SUBSTITUTE)
        st = state(mon(ability="infiltrator", speed=200), foe)
        t.assertTrue(
            all(a.opponent.active.hp < H for _, a in outcomes(st, "tackle", "splash"))
        )

    def check_magicbounce(self, t):
        st = state(mon(speed=200), mon(ability="magicbounce"))
        for _, after in outcomes(st, "toxic", "splash"):
            t.assertIsNone(after.opponent.active.status)

    def check_insomnia(self, t):
        for _, after in outcomes(
            state(mon(speed=200), mon(ability="insomnia")), "spore", "splash"
        ):
            t.assertIsNone(after.opponent.active.status)

    def check_innerfocus(self, t):
        for ability, always in (("innerfocus", True), (None, False)):
            st = state(mon(ability=ability, speed=50), mon(speed=200))
            acted = [
                boost(a.user.active, constants.ATTACK) == 2
                for _, a in outcomes(st, "swordsdance", "ironhead")
            ]
            t.assertEqual(all(acted), always, "Iron Head's flinch")

    def check_prankster(self, t):
        st = state(mon(ability="prankster", speed=50), mon(speed=200))
        t.assertTrue(
            any(
                a.user.active.hp == H for _, a in outcomes(st, "thunderwave", "tackle")
            ),
            "paralysis lands first, so the foe can be fully paralyzed",
        )

    def check_protean(self, t):
        st = state(mon(ability="protean", speed=200), mon())
        for _, after in outcomes(st, "flamethrower", "splash"):
            t.assertEqual(after.user.active.types, ["fire"])

    def check_speedboost(self, t):
        for _, after in outcomes(
            state(mon(ability="speedboost"), mon()), "splash", "splash"
        ):
            t.assertEqual(boost(after.user.active, constants.SPEED), 1)

    def check_icebody(self, t):
        st = state(mon(ability="icebody", hp=100), mon(), constants.ICE_WEATHER)
        hp = expected(st, "splash", "splash", lambda s: s.user.active.hp)
        t.assertGreater(hp, 100)

    def check_swiftswim(self, t):
        st = state(mon(ability="swiftswim", speed=100), mon(speed=150), constants.RAIN)
        t.assertGreater(
            get_effective_speed(st, st.user), get_effective_speed(st, st.opponent)
        )

    def check_thermalexchange(self, t):
        for _, after in outcomes(
            state(mon(), mon(ability="thermalexchange")), "ember", "splash"
        ):
            t.assertEqual(boost(after.opponent.active, constants.ATTACK), 1)
        for _, after in outcomes(
            state(mon(speed=200), mon(ability="thermalexchange")), "willowisp", "splash"
        ):
            t.assertIsNone(after.opponent.active.status)


class MegaAbilityTests(unittest.TestCase):
    def setUp(self):
        ShowdownConfig.damage_calc_type = "average"

    def test_every_mega_ability_is_covered(self):
        abilities = mega_abilities()
        self.assertGreater(len(abilities), 60)
        unchecked = sorted(
            a
            for a in abilities
            if a not in NO_BATTLE_EFFECT and not hasattr(Checks, f"check_{a}")
        )
        self.assertEqual(unchecked, [], "Mega/Primal abilities with no battle check")

    def test_every_mega_has_one_ability(self):
        """Its base species' other abilities aren't its own (Mega Baxcalibur had two)."""
        several = {
            key: list(entry["abilities"].values())
            for key, entry in POKEDEX.items()
            if is_mega_or_primal(entry) and len(entry["abilities"]) != 1
        }
        self.assertEqual(several, {})

    def test_mega_abilities_behave(self):
        checks = Checks()
        for ability, holders in sorted(mega_abilities().items()):
            if ability in NO_BATTLE_EFFECT:
                continue
            with self.subTest(ability=ability, holders=holders[:3]):
                getattr(checks, f"check_{ability}")(self)

    def switched(self, wild, *team):
        """The battle against ``wild`` as each of ``team`` in turn faces it."""
        from harness.fixtures import build_pokemon

        def build(species, ability):
            return build_pokemon(
                {
                    "species": species,
                    "ability": ability,
                    "moves": ["splash"],
                    "level": 50,
                }
            )

        wild, battle, reset = build(*wild), None, 1
        for member in team:
            battle = bridge.prepare_battle_state(build(*member), wild, battle, reset)
            reset = bridge.COMPANION_SWITCH
        return battle

    def test_a_wild_trace_waits_for_an_ability_it_can_copy(self):
        wild = ("alakazammega", "Trace")
        untraceable = ("aegislash", "Stance Change")
        battle = self.switched(wild, untraceable)
        self.assertEqual(battle.opponent.active.ability, "trace")
        battle = self.switched(wild, untraceable, ("gyarados", "Intimidate"))
        self.assertEqual(battle.opponent.active.ability, "intimidate")
        self.assertEqual(boost(battle.user.active, constants.ATTACK), -1)
        # One that has copied an ability keeps it.
        battle = self.switched(
            wild, ("gyarados", "Intimidate"), ("ninetales", "Drought")
        )
        self.assertEqual(battle.opponent.active.ability, "intimidate")

    def test_neutralizing_gas_ends_a_primal_weather_until_it_leaves(self):
        gas, other = ("weezing", "Neutralizing Gas"), ("snorlax", "Immunity")
        for wild, weather in (
            (("kyogreprimal", "Primordial Sea"), constants.HEAVY_RAIN),
            (("groudonprimal", "Desolate Land"), constants.DESOLATE_LAND),
            (("rayquazamega", "Delta Stream"), battle_abilities.DELTA_STREAM),
        ):
            with self.subTest(wild=wild):
                self.assertEqual(self.switched(wild, other).weather, weather)
                self.assertIsNone(self.switched(wild, other, gas).weather)
                self.assertEqual(self.switched(wild, gas, other).weather, weather)
                again = self.switched(wild, other, gas, gas, other)
                self.assertEqual(again.weather, weather)
        # Zacian's sword rises once in a battle, whatever comes and goes.
        zacian = ("zacian", "Intrepid Sword")
        battle = self.switched(zacian, other, gas, other, gas, other)
        self.assertEqual(boost(battle.opponent.active, constants.ATTACK), 1)
        # An ability that was never switched off doesn't start over.
        battle = self.switched(("gyarados", "Intimidate"), other, other)
        self.assertEqual(boost(battle.user.active, constants.ATTACK), 0)

    def test_install_is_idempotent(self):
        from Ankimon.poke_engine import damage_calculator, instruction_generator

        modifier = damage_calculator.calculate_modifier
        flinched = instruction_generator.get_instructions_from_flinched
        battle_abilities.install()
        battle_abilities.install()
        self.assertEqual(
            damage_calculator.calculate_modifier._ankimon_wrapped_function,
            modifier._ankimon_wrapped_function,
        )
        self.assertEqual(
            instruction_generator.get_instructions_from_flinched._ankimon_wrapped_function,
            flinched._ankimon_wrapped_function,
        )
        self.assertAlmostEqual(
            ratio("bulletseed", "attacker", "skilllink"), 5 / 3.2, delta=0.08
        )
        self.assertAlmostEqual(
            ratio("flamethrower", "attacker", "firemane"), 1.5, delta=0.06
        )


if __name__ == "__main__":
    unittest.main()
