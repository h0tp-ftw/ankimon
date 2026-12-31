"""Every ability in the Pokédex does something in battle, or has a reason not to (#1147).

``test_every_ability_is_accounted_for`` walks the Pokédex. An ability has to be handled by
the engine or its hooks, be checked here, or be in NO_BATTLE_EFFECT with the reason it has
nothing to act on in Ankimon's one-on-one wild battles. The other tests play real engine
turns for the abilities the engine had no rule for. The rules follow Pokémon Showdown.
"""

import copy
import json
import pathlib
import re
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
# Tier-1 probe even under a Python with Qt installed.
sys.modules["aqt"] = None
sys.modules["PyQt6"] = None

from harness.bootstrap import bootstrap

_PROFILE = tempfile.TemporaryDirectory(prefix="ankimon_all_abilities_")
bootstrap(_PROFILE.name)

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine import constants as C
from Ankimon.poke_engine.battle import Pokemon as BattlePokemon
from Ankimon.poke_engine.config import ShowdownConfig
from Ankimon.poke_engine.find_state_instructions import get_effective_speed
from Ankimon.poke_engine_hooks import battle, battle_state
from Ankimon.poke_engine_hooks.ability_rules import installers, traits
from Ankimon.poke_engine_hooks.patches.abilities import traps_player

SRC = pathlib.Path(__file__).resolve().parents[2] / "src/Ankimon"
POKEDEX = json.loads((SRC / "data_files/pokedex.json").read_text(encoding="utf-8"))

_ALLIES = "acts on or through allies, and Ankimon battles are one on one"
_BERRIES = "needs a Berry, and Ankimon's Pokémon cannot hold one yet (#1174)"
_TELLS = "only tells the player something about the foe"
_OUTSIDE = "acts outside of battle"
NO_BATTLE_EFFECT = {
    **dict.fromkeys(
        (
            "battery",
            "commander",
            "costar",
            "curiousmedicine",
            "flowerveil",
            "friendguard",
            "healer",
            "hospitality",
            "minus",
            "plus",
            "powerofalchemy",
            "powerspot",
            "propellertail",
            "receiver",
            "stalwart",
            "symbiosis",
            "telepathy",
        ),
        _ALLIES,
    ),
    **dict.fromkeys(
        ("cheekpouch", "cudchew", "gluttony", "harvest", "ripen", "unnerve"), _BERRIES
    ),
    **dict.fromkeys(("anticipation", "forewarn", "frisk"), _TELLS),
    **dict.fromkeys(("ballfetch", "honeygather"), _OUTSIDE),
    "emergencyexit": "switches out in mid-turn, and Ankimon swaps outside the engine",
    "wimpout": "switches out in mid-turn, and Ankimon swaps outside the engine",
    "illusion": "looks like the last party member; a wild Pokémon has no party",
    "pressure": "uses up more PP, which Ankimon does not count",
    "suctioncups": "stops being forced out, which no move does in Ankimon",
    "superluck": "raises the critical-hit rate; the engine never rolls one",
    "supremeoverlord": "counts fainted party members, which the engine does not know",
}

USER, FOE = C.USER, C.OPPONENT
ATK, DEF, SPA, SPD, SPE = (
    C.ATTACK,
    C.DEFENSE,
    C.SPECIAL_ATTACK,
    C.SPECIAL_DEFENSE,
    C.SPEED,
)
H = 960  # large, and divisible by all the fractions of HP


def mon(ability=None, name="mew", hp=H, speed=100, gender=None, **values):
    raw = BattlePokemon(name, 50).to_dict()
    p = traits.as_battler(bridge.Pokemon.from_state_pokemon_dict(raw), gender)
    p.types = [t.lower() for t in values.pop("types", p.types)]
    p.ability, p.maxhp, p.hp, p.speed, p.item = ability, H, hp, speed, None
    if name == "mew":
        p.attack = p.special_attack = 300
        p.defense = p.special_defense = 100
    for key, value in values.items():
        setattr(p, key, value)
    return p


def state(user, foe, weather=None, field=None):
    st = bridge._AnkimonEngineState(
        bridge.reset_side(user), bridge.reset_side(foe), weather, field, False
    )
    st._ankimon_booster_sides, st._ankimon_bench_items = set(), {}
    return st


def everything_in(st):
    def values(pokemon):
        slots = [n for cls in type(pokemon).__mro__ for n in cls.__dict__.get("__slots__", ())]
        return {name: copy.deepcopy(getattr(pokemon, name)) for name in slots}

    sides = [
        (values(s.active), {k: v for k, v in s.side_conditions.items() if v})
        for s in (st.user, st.opponent)
    ]
    return sides, st.weather, st.field


def turn(st, user_move="splash", foe_move="splash"):
    """[(probability, resulting state)]. The state it was given has to stay as it was."""
    live = copy.deepcopy(st)
    before = everything_in(live)
    found = bridge.get_all_state_instructions(bridge.StateMutator(live), user_move, foe_move)
    if everything_in(live) != before:
        raise AssertionError(f"{user_move} / {foe_move} changed the live battle")
    results = []
    for outcome in found:
        after = copy.deepcopy(st)
        mutator = bridge.StateMutator(after)
        mutator.apply(outcome.instructions)
        reached = copy.deepcopy(after)
        mutator.reverse(outcome.instructions)
        if everything_in(after) != before:
            raise AssertionError(f"{user_move} / {foe_move} cannot be undone")
        results.append((outcome.percentage, reached))
    if abs(sum(p for p, _ in results) - 1) > 1e-6:
        raise AssertionError(f"the outcomes add up to {sum(p for p, _ in results)}")
    return results


def turn_outcomes(user, foe, move):
    return bridge.get_all_state_instructions(
        bridge.StateMutator(state(user, foe)), move, move
    )


def chance(results, holds):
    return sum(p for p, st in results if holds(st))


def dealt(attacker, defender, move, weather=None, field=None):
    """Expected damage of ``move``, without what the end of a turn takes."""

    def left(used):
        results = turn(state(attacker, defender, weather, field), used)
        return sum(p * st.opponent.active.hp for p, st in results)

    return left("splash") - left(move)


def enter(user, foe, weather=None, field=None):
    st = state(user, foe, weather, field)
    bridge._apply_switch_in_effects(bridge.StateMutator(st), both_enter=False)
    return st


def stage(pokemon, stat):
    return pokemon.get_boost_from_boost_string(stat)


def only(results):
    """The state of a turn with one outcome."""
    ((_, st),) = results
    return st


def ability_id(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


class Abilities(unittest.TestCase):
    def setUp(self):
        ShowdownConfig.damage_calc_type = "average"

    def ratio(self, expected, move, attacker=None, defender=None, delta=0.04, **field):
        """How the ability of either battler changes what ``move`` deals."""
        attacker, defender = attacker or mon(), defender or mon()
        plain = copy.deepcopy(attacker), copy.deepcopy(defender)
        for pokemon in plain:
            pokemon.ability = None
        base = dealt(*plain, move, **field)
        self.assertAlmostEqual(
            dealt(attacker, defender, move, **field) / base, expected, delta=delta, msg=move
        )

    def chance(self, expected, results, holds):
        self.assertAlmostEqual(chance(results, holds), expected, places=3)

    # --- Coverage ---------------------------------------------------------------------

    def test_every_ability_is_accounted_for(self):
        abilities = {
            ability_id(name)
            for entry in POKEDEX.values()
            for name in (entry.get("abilities") or {}).values()
        }
        self.assertGreater(len(abilities), 300)
        roots = ("poke_engine/special_effects", "poke_engine_hooks")
        paths = [p for root in roots for p in (SRC / root).rglob("*.py")]
        engine = ("constants", "instruction_generator", "find_state_instructions")
        paths += [SRC / f"poke_engine/{name}.py" for name in (*engine, "damage_calculator")]
        code = "\n".join(p.read_text(encoding="utf-8") for p in paths)
        # A string, the name of a handler, or a keyword that registers one.
        found = re.findall(r"""['"]([a-z]+)['"]|^def ([a-z]+)\(|^\s+([a-z]+)=""", code, re.M)
        named = {name for groups in found for name in groups if name}
        self.assertEqual(sorted(abilities - named - set(NO_BATTLE_EFFECT)), [])
        self.assertEqual(sorted(set(NO_BATTLE_EFFECT) - abilities), [], "no such ability")

    def test_installing_twice_changes_nothing(self):
        before = dealt(mon("merciless"), mon(status=C.POISON), "tackle")
        for install in installers:
            install()
        self.assertEqual(dealt(mon("merciless"), mon(status=C.POISON), "tackle"), before)

    # --- Power ------------------------------------------------------------------------

    def test_attackers_power(self):
        self.ratio(1.5, "swift", mon("flareboost", status=C.BURN))
        self.ratio(1, "tackle", mon("flareboost", status=C.BURN))
        self.ratio(1.25, "tackle", mon("rivalry", gender="M"), mon(gender="M"))
        self.ratio(0.75, "tackle", mon("rivalry", gender="M"), mon(gender="F"))
        self.ratio(1, "tackle", mon("rivalry", gender="M"), mon(gender="N"))
        self.ratio(1.5, "tackle", mon("merciless"), mon(status=C.TOXIC))
        self.ratio(1, "tackle", mon("merciless"), mon())
        self.ratio(1.5, "wickedblow", mon("sniper"))
        self.ratio(1, "tackle", mon("sniper"))
        self.ratio(0.5, "tackle", mon("slowstart", _ankimon_slow=3))
        self.ratio(1, "swift", mon("slowstart", _ankimon_slow=3))
        self.ratio(4 / 3, "tackle", mon("orichalcumpulse"), weather=C.SUN)
        self.ratio(1, "tackle", mon("orichalcumpulse"))
        self.ratio(4 / 3, "swift", mon("hadronengine"), field=C.ELECTRIC_TERRAIN)
        self.ratio(1.5, "tackle", mon("flowergift"), weather=C.SUN)

    def test_defenders_power(self):
        for armor in ("battlearmor", "shellarmor"):
            self.ratio(1 / 1.5, "wickedblow", defender=mon(armor))
            self.ratio(1, "tackle", defender=mon(armor))
            self.assertAlmostEqual(
                dealt(mon("merciless"), mon(armor, status=C.POISON), "tackle"),
                dealt(mon(), mon(status=C.POISON), "tackle"),
                delta=2,
            )
        self.ratio(0.5, "flamethrower", defender=mon("heatproof"))
        self.ratio(1 / 1.5, "swift", defender=mon("flowergift"), weather=C.SUN)
        self.ratio(1, "psyshock", defender=mon("flowergift"), weather=C.SUN)
        shell = dict(types=["fighting"])
        self.ratio(0.25, "psychic", defender=mon("terashell", **shell))
        self.ratio(1, "psychic", defender=mon("terashell", hp=H - 1, **shell))
        self.ratio(1, "psychic", mon("moldbreaker"), mon("terashell", **shell))

    def test_heatproof_halves_burns(self):
        for ability, part in (("heatproof", 32), (None, 16)):
            st = only(turn(state(mon(ability, status=C.BURN), mon())))
            self.assertEqual(st.user.active.hp, H - H // part)

    def test_weight(self):
        # Mew weighs 4 kg.
        snorlax = mon(name="snorlax")
        self.ratio(2, "lowkick", defender=mon("heavymetal", name="pikachu"), delta=0.1)
        self.ratio(0.6 / 0.8, "lowkick", defender=mon("lightmetal", name="gyarados"), delta=1)
        heavy = mon("heavymetal", name="metagross")
        self.assertGreater(
            dealt(heavy, snorlax, "heavyslam"),
            dealt(mon(name="metagross"), snorlax, "heavyslam"),
        )

    def test_normalize(self):
        ghost = mon(types=["ghost"])
        self.assertLess(
            dealt(mon("normalize"), ghost, "psychic") / dealt(mon(), ghost, "psychic"), 0.3
        )
        self.ratio(1.2, "tackle", mon("normalize"))

    def test_minds_eye(self):
        ghost = mon(types=["ghost"])
        self.assertGreater(
            dealt(mon("mindseye"), ghost, "tackle"), 4 * dealt(mon(), ghost, "tackle")
        )

    def test_long_reach_makes_no_contact(self):
        for ability, lost in (("longreach", 0), (None, H // 8)):
            st = only(turn(state(mon(ability), mon("roughskin")), "tackle"))
            self.assertEqual(H - st.user.active.hp, lost)

    # --- Accuracy ---------------------------------------------------------------------

    def hits(self, attacker, defender, move="bodyslam", weather=None):
        results = turn(state(attacker, defender, weather), move)
        return chance(results, lambda st: st.opponent.active.hp < H)

    def test_accuracy(self):
        for ability, weather in (
            ("sandveil", C.SAND),
            ("snowcloak", C.SNOW),
            ("snowcloak", C.HAIL),
        ):
            hidden = mon(ability, types=["ice", "rock"], hp=H)
            self.assertAlmostEqual(self.hits(mon(), hidden, weather=weather), 0.8)
            self.assertAlmostEqual(self.hits(mon(), hidden), 1)
            self.assertAlmostEqual(
                self.hits(mon("moldbreaker"), hidden, weather=weather), 1
            )
        dizzy = mon("tangledfeet", volatile_status={"confusion"})
        self.assertAlmostEqual(self.hits(mon(), dizzy), 0.5)
        self.assertAlmostEqual(self.hits(mon("victorystar"), mon(), "hydropump"), 0.88)
        for ability in ("victorystar", "compoundeyes"):
            results = turn(state(mon(ability), mon()), "stringshot")
            self.chance(1, results, lambda st: st.opponent.active.speed_boost == -2)
        wonder = turn(state(mon(), mon("wonderskin")), "thunderwave")
        self.chance(0.5, wonder, lambda st: st.opponent.active.status == C.PARALYZED)
        for ability in ("illuminate", "keeneye", "mindseye"):
            evasive = mon(evasion_boost=6)
            self.assertAlmostEqual(self.hits(mon(ability), evasive), 1)
            self.assertAlmostEqual(self.hits(mon(), evasive), 1 / 3)
            st = only(turn(state(mon(), mon(ability)), "sandattack"))
            self.assertEqual(st.opponent.active.accuracy_boost, 0)

    def test_big_pecks(self):
        st = only(turn(state(mon(), mon("bigpecks")), "leer"))
        self.assertEqual(st.opponent.active.defense_boost, 0)
        st = only(turn(state(mon(), mon("bigpecks")), "growl"))
        self.assertEqual(st.opponent.active.attack_boost, -1)

    # --- Contact ----------------------------------------------------------------------

    def test_contact_conditions(self):
        poisoned = turn(state(mon(), mon("poisonpoint")), "tackle")
        self.chance(0.3, poisoned, lambda st: st.user.active.status == C.POISON)
        untouched = turn(state(mon(), mon("poisonpoint")), "swift")
        self.chance(0, untouched, lambda st: st.user.active.status)
        spores = turn(state(mon(), mon("effectspore")), "tackle")
        for status, part in ((C.SLEEP, 0.11), (C.PARALYZED, 0.10), (C.POISON, 0.09)):
            self.chance(part, spores, lambda st: st.user.active.status == status)
        grass = turn(state(mon(types=["grass"]), mon("effectspore")), "tackle")
        self.chance(0, grass, lambda st: st.user.active.status)

    def test_poisoning_attackers(self):
        for ability, move, status in (
            ("poisontouch", "tackle", C.POISON),
            ("toxicchain", "swift", C.TOXIC),
        ):
            results = turn(state(mon(ability, speed=1), mon()), move)
            self.chance(0.3, results, lambda st: st.opponent.active.status == status)
            shielded = turn(state(mon(ability), mon("shielddust")), move)
            self.chance(0, shielded, lambda st: st.opponent.active.status)

    def test_stench(self):
        results = turn(state(mon("stench", speed=200), mon()), "swift", "swordsdance")
        self.chance(0.9, results, lambda st: st.opponent.active.attack_boost == 2)

    def test_infatuation(self):
        charmed = state(mon(gender="M"), mon("cutecharm", gender="F"))
        results = turn(charmed, "tackle")
        self.chance(0.3, results, lambda st: "attract" in st.user.active.volatile_status)
        same = state(mon(gender="F"), mon("cutecharm", gender="F"))
        self.chance(
            0, turn(same, "tackle"), lambda st: "attract" in st.user.active.volatile_status
        )
        smitten = state(mon(volatile_status={"attract"}), mon())
        results = turn(smitten, "tackle")
        self.chance(0.5, results, lambda st: st.opponent.active.hp == H)
        veiled = state(mon(gender="M"), mon("aromaveil", gender="F"))
        for move in ("attract", "taunt"):
            st = only(turn(veiled, move))
            self.assertEqual(st.opponent.active.volatile_status, set(), move)

    def test_ability_changes(self):
        for ability in ("mummy", "lingeringaroma"):
            st = only(turn(state(mon("hugepower"), mon(ability)), "tackle"))
            self.assertEqual(st.user.active.ability, ability)
            for safe, item in (("disguise", None), ("hugepower", "abilityshield")):
                st = only(turn(state(mon(safe, item=item), mon(ability)), "tackle"))
                self.assertEqual(st.user.active.ability, safe)
        st = only(turn(state(mon("hugepower"), mon("wanderingspirit")), "tackle"))
        self.assertEqual(
            (st.user.active.ability, st.opponent.active.ability),
            ("wanderingspirit", "hugepower"),
        )
        # Mold Breaker is not shown to the engine against an Ability Shield.
        st = only(turn(state(mon("moldbreaker"), mon("mummy")), "tackle", "tackle"))
        self.assertEqual(st.user.active.ability, "mummy")

    def test_cursed_body(self):
        results = turn(state(mon(), mon("cursedbody")), "swift")
        cursed = [
            (p, st) for p, st in results if "disable" in st.user.active.volatile_status
        ]
        self.assertAlmostEqual(sum(p for p, _ in cursed), 0.3)
        st = cursed[0][1]
        hurt = st.opponent.active.hp
        for _ in range(4):
            self.assertIn("disable", st.user.active.volatile_status)
            st = only(turn(st, "swift"))
            self.assertEqual(st.opponent.active.hp, hurt)
        self.assertNotIn("disable", st.user.active.volatile_status)

    def test_perish_body(self):
        st = only(turn(state(mon(), mon("perishbody")), "tackle"))
        for _ in range(3):
            self.assertGreater(min(st.user.active.hp, st.opponent.active.hp), 0)
            st = only(turn(st))
        self.assertEqual((st.user.active.hp, st.opponent.active.hp), (0, 0))

    def test_aftermath(self):
        for attacker, lost in ((mon(), H // 4), (mon("magicguard"), 0), (mon("damp"), 0)):
            st = only(turn(state(attacker, mon("aftermath", hp=5)), "tackle"))
            self.assertEqual(H - st.user.active.hp, lost)

    def test_gooey(self):
        st = only(turn(state(mon(), mon("gooey")), "tackle"))
        self.assertEqual(st.user.active.speed_boost, -1)

    def test_items_change_hands(self):
        st = only(turn(state(mon(item="leftovers"), mon("pickpocket")), "tackle"))
        self.assertEqual((st.user.active.item, st.opponent.active.item), (None, "leftovers"))
        st = only(turn(state(mon("magician"), mon(item="leftovers")), "swift"))
        self.assertEqual((st.user.active.item, st.opponent.active.item), ("leftovers", None))
        st = only(turn(state(mon("magician"), mon("stickyhold", item="leftovers")), "swift"))
        self.assertIsNone(st.user.active.item)

    def test_pickup(self):
        foe = mon(item="cellbattery")
        results = turn(state(mon("pickup"), foe), "thundershock")
        self.chance(1, results, lambda st: st.user.active.item == "cellbattery")
        results = turn(state(mon("pickup"), mon(item="leftovers")), "knockoff")
        self.chance(0, results, lambda st: st.user.active.item)

    # --- Other reactions to a hit ---------------------------------------------------------

    def test_reactions(self):
        st = only(turn(state(mon(), mon("colorchange")), "swift"))
        self.assertEqual(st.opponent.active.types, ["normal"])
        st = only(turn(state(mon(types=["rock"]), mon("sandspit", types=["rock"])), "swift"))
        self.assertEqual(st.weather, C.SAND)
        st = only(turn(state(mon(), mon("seedsower")), "swift"))
        self.assertEqual(st.field, C.GRASSY_TERRAIN)
        for move, laid in (("tackle", 1), ("swift", 0)):
            st = only(turn(state(mon(), mon("toxicdebris")), move))
            self.assertEqual(st.user.side_conditions[C.TOXIC_SPIKES], laid)
        for move, stages in (("wickedblow", 6), ("tackle", 0)):
            st = only(turn(state(mon(), mon("angerpoint", types=["normal"])), move))
            self.assertEqual(st.opponent.active.attack_boost, stages)

    def test_anger_shell(self):
        st = only(turn(state(mon(), mon("angershell", hp=H // 2 + 5)), "tackle"))
        shell = st.opponent.active
        self.assertEqual([stage(shell, s) for s in (ATK, DEF, SPA, SPD, SPE)], [1, -1, 1, -1, 1])

    def test_charge(self):
        for ability, move in (("electromorphosis", "swift"), ("windpower", "gust")):
            st = only(turn(state(mon(), mon(ability)), move))
            self.assertIn("charge", st.opponent.active.volatile_status)
        st = only(turn(state(mon("windpower"), mon()), "tailwind"))
        self.assertIn("charge", st.user.active.volatile_status)
        charged = mon(volatile_status={"charge"}, speed=200)
        self.assertAlmostEqual(
            dealt(charged, mon(), "thundershock") / dealt(mon(speed=200), mon(), "thundershock"),
            2,
            delta=0.05,
        )
        results = turn(state(charged, mon()), "thundershock")
        self.chance(0, results, lambda st: "charge" in st.user.active.volatile_status)

    def test_synchronize(self):
        for move, status in (("thunderwave", C.PARALYZED), ("toxic", C.TOXIC)):
            results = turn(state(mon(), mon("synchronize")), move)
            self.assertTrue(chance(results, lambda st: st.user.active.status == status))
            for _, st in results:
                self.assertEqual(st.user.active.status, st.opponent.active.status)
        results = turn(state(mon(), mon("synchronize")), "spore")
        self.chance(0, results, lambda st: st.user.active.status)

    def test_poison_puppeteer(self):
        results = turn(state(mon("poisonpuppeteer"), mon()), "toxic")
        for _, st in results:
            confused = "confusion" in st.opponent.active.volatile_status
            self.assertEqual(confused, st.opponent.active.status == C.TOXIC)

    def test_knockouts(self):
        for ability, stats in (
            ("moxie", [ATK]),
            ("chillingneigh", [ATK]),
            ("asoneglastrier", [ATK]),
            ("grimneigh", [SPA]),
            ("asonespectrier", [SPA]),
            ("battlebond", [ATK, SPA, SPE]),
        ):
            st = only(turn(state(mon(ability), mon(hp=5)), "tackle"))
            raised = [s for s in (ATK, SPA, SPE) if stage(st.user.active, s) == 1]
            self.assertEqual(raised, stats, ability)

    def test_opportunist(self):
        st = only(turn(state(mon(), mon("opportunist")), "swordsdance"))
        self.assertEqual(st.opponent.active.attack_boost, 2)
        st = only(turn(state(mon("opportunist"), mon()), "leer"))
        self.assertEqual(st.user.active.defense_boost, 0)
        # It also copies the raise with which Defiant answers its holder's move.
        st = only(turn(state(mon("opportunist"), mon("defiant")), "leer"))
        self.assertEqual(st.opponent.active.attack_boost, 2)
        self.assertEqual(st.user.active.attack_boost, 2)

    def test_dazzling(self):
        self.assertEqual(dealt(mon(), mon("dazzling"), "quickattack"), 0)
        self.assertGreater(dealt(mon(), mon("dazzling"), "tackle"), 0)

    # --- Order and action -----------------------------------------------------------------

    def first_to_hit(self, user, foe, moves=("tackle", "tackle")):
        """The chance that the user knocks the foe out before it can act."""
        foe.hp = 5
        return chance(turn(state(user, foe), *moves), lambda st: st.user.active.hp == H)

    def test_order(self):
        self.assertEqual(self.first_to_hit(mon(speed=200), mon()), 1)
        self.assertEqual(self.first_to_hit(mon("stall", speed=200), mon()), 0)
        self.assertEqual(self.first_to_hit(mon(speed=1), mon("stall")), 1)
        self.assertAlmostEqual(self.first_to_hit(mon("quickdraw", speed=1), mon()), 0.3)
        self.assertEqual(
            self.first_to_hit(mon("quickdraw", speed=1), mon(), ("tackle", "quickattack")), 0
        )

    def test_mycelium_might(self):
        st = state(mon("myceliummight", speed=200), mon("wonderskin"))
        results = turn(st, "spore")
        self.chance(1, results, lambda st: st.opponent.active.status == C.SLEEP)
        # It goes last, so the foe has hit before.
        results = turn(state(mon("myceliummight", speed=200), mon()), "spore", "tackle")
        self.chance(1, results, lambda st: st.user.active.hp < H)

    def test_truant(self):
        st, hp = state(mon("truant"), mon()), [H]
        for _ in range(4):
            st = only(turn(st, "swift"))
            hp.append(st.opponent.active.hp)
        acted = [after < before for before, after in zip(hp, hp[1:])]
        self.assertEqual(acted, [True, False, True, False])

    def test_slow_start(self):
        st = enter(mon("slowstart"), mon())
        self.assertEqual(get_effective_speed(st, st.user), 50)
        for _ in range(5):
            self.assertTrue(st.user.active._ankimon_slow)
            st = only(turn(st))
        self.assertEqual(get_effective_speed(st, st.user), 100)

    def test_sleep_and_shedding(self):
        for ability, awake in (("earlybird", 0.66), (None, 0.33)):
            results = turn(state(mon(ability, status=C.SLEEP), mon()))
            self.chance(awake, results, lambda st: st.user.active.status is None)
        results = turn(state(mon("shedskin", status=C.BURN), mon()))
        self.chance(0.33, results, lambda st: st.user.active.status is None)
        self.chance(0.33, results, lambda st: st.user.active.hp == H)
        poisoned = state(mon("shedskin", status=C.TOXIC), mon())
        poisoned.user.side_conditions[C.TOXIC_COUNT] = 5
        self.chance(
            0.33, turn(poisoned), lambda st: not st.user.side_conditions[C.TOXIC_COUNT]
        )

    def test_moody(self):
        seen = set()
        for _ in range(60):
            holder = only(turn(state(mon("moody"), mon()))).user.active
            stages = tuple(stage(holder, s) for s in (ATK, DEF, SPA, SPD, SPE))
            self.assertEqual(sorted(stages), [-1, 0, 0, 0, 2])
            seen.add(stages)
        self.assertGreater(len(seen), 5)

    def test_turns_stay_short(self):
        """No ability multiplies the outcomes of a turn, whose damage has 16 rolls each."""
        ShowdownConfig.damage_calc_type = "all"
        for ability, move in (("moody", "flamethrower"), ("dancer", "fierydance")):
            plain = len(turn_outcomes(mon(), mon(), move))
            self.assertLessEqual(
                len(turn_outcomes(mon(ability), mon(ability), move)), 2 * plain, ability
            )

    def test_dancer(self):
        st = only(turn(state(mon(), mon("dancer")), "swordsdance"))
        self.assertEqual((st.user.active.attack_boost, st.opponent.active.attack_boost), (2, 2))
        results = turn(state(mon(speed=200), mon("dancer")), "fierydance")
        self.chance(1, results, lambda st: st.user.active.hp < H)
        results = turn(state(mon(speed=200), mon("dancer", status=C.SLEEP)), "swordsdance")
        self.chance(0, results, lambda st: st.opponent.active.attack_boost)
        away = mon("dancer", volatile_status={"fly"})
        results = turn(state(mon(speed=200), away), "swordsdance", "fly")
        self.chance(0, results, lambda st: st.opponent.active.attack_boost)

    # --- Entering ---------------------------------------------------------------------------

    def test_entry_stages(self):
        for ability, stat in (
            ("specialorder", SPA),
            ("embodyaspectteal", SPE),
            ("embodyaspecthearthflame", ATK),
            ("embodyaspectwellspring", SPD),
            ("embodyaspectcornerstone", DEF),
        ):
            self.assertEqual(stage(enter(mon(ability), mon()).user.active, stat), 1, ability)
        for foe, stat in ((mon(defense=50), ATK), (mon(), SPA), (mon(special_defense=50), SPA)):
            self.assertEqual(stage(enter(mon("download"), foe).user.active, stat), 1)
        for ability, stages in ((None, -1), ("clearbody", 0), ("contrary", 1), ("simple", -2)):
            st = enter(mon("supersweetsyrup"), mon(ability))
            self.assertEqual(st.opponent.active.evasion_boost, stages, ability)

    def test_entry_fields(self):
        self.assertEqual(enter(mon("orichalcumpulse"), mon()).weather, C.SUN)
        self.assertEqual(enter(mon("hadronengine"), mon()).field, C.ELECTRIC_TERRAIN)
        st = enter(mon("teraformzero"), mon(), C.RAIN, C.MISTY_TERRAIN)
        self.assertEqual((st.weather, st.field), (None, None))

    def test_imposter(self):
        foe = mon("moxie", name="garchomp", attack_boost=2)
        foe.moves = [{"id": "tackle"}, {"id": "swordsdance"}]
        ditto = enter(mon("imposter", name="ditto"), foe).user.active
        self.assertEqual(
            (ditto.attack, ditto.attack_boost, ditto.types, ditto.ability, ditto.hp),
            (foe.attack, 2, foe.types, "moxie", H),
        )
        self.assertEqual(ditto.id, "ditto")
        self.assertIn(battle._move_instead("transform", ["Transform"], ditto), ("tackle", "swordsdance"))
        self.assertIsNone(battle._move_instead("splash", ["Transform"], ditto))
        cowed = enter(mon("imposter", name="ditto"), mon("intimidate"))
        self.assertEqual(cowed.opponent.active.attack_boost, -1)

    def test_imposter_does_not_act_when_neutralizing_gas_lifts(self):
        gas, plain = mon("neutralizinggas"), mon()
        self.assertTrue(battle_state._gas_lifts(mon("download"), gas, plain))
        self.assertFalse(battle_state._gas_lifts(mon("imposter"), gas, plain))

    # --- Forms --------------------------------------------------------------------------------

    def test_forecast_and_mimicry(self):
        castform = mon("forecast", name="castform")
        st = enter(castform, mon(), C.SUN)
        self.assertEqual(st.user.active.types, ["fire"])
        st = only(turn(st, "splash", "raindance"))
        self.assertEqual(st.user.active.types, ["water"])
        self.assertEqual(enter(castform, mon("cloudnine"), C.SUN).user.active.types, ["normal"])
        st = enter(mon("mimicry", types=["steel"]), mon(), None, C.GRASSY_TERRAIN)
        self.assertEqual(st.user.active.types, ["grass"])
        st = only(turn(st, "splash", "defog"))
        self.assertEqual(st.user.active.types, ["steel"])

    def test_held_types(self):
        arceus = mon("multitype", name="arceus", item="flameplate")
        self.assertEqual(enter(arceus, mon()).user.active.types, ["fire"])
        self.assertAlmostEqual(
            dealt(arceus, mon(types=["grass"]), "judgment")
            / dealt(arceus, mon(types=["water"]), "judgment"),
            4,
            delta=0.2,
        )
        silvally = mon("rkssystem", name="silvally", item="ghostmemory")
        self.assertEqual(enter(silvally, mon()).user.active.types, ["ghost"])

    def test_zen_mode(self):
        st = only(turn(state(mon("zenmode", name="darmanitan", hp=H // 2), mon())))
        zen = st.user.active
        self.assertEqual(zen.types, ["fire", "psychic"])
        self.assertGreater(zen.special_attack, 2 * zen.attack)
        zen.hp = H
        back = only(turn(st)).user.active
        self.assertEqual((back.types, back.attack > back.special_attack), (["fire"], True))

    def test_schooling(self):
        school = enter(mon("schooling", name="wishiwashi"), mon())
        self.assertGreater(school.user.active.attack, 100)
        school.user.active.hp = H // 4
        self.assertLess(only(turn(school)).user.active.attack, 60)
        young = enter(mon("schooling", name="wishiwashi", level=19), mon())
        self.assertLess(young.user.active.attack, 60)

    def test_power_construct(self):
        for name in ("zygarde", "zygarde10"):
            st = only(turn(state(mon("powerconstruct", name=name, hp=H // 2), mon())))
            whole = st.user.active
            self.assertEqual(whole._ankimon_form, "zygardecomplete")
            self.assertTrue(H // 2 < whole.hp < H)
            self.assertEqual(only(turn(st)).user.active.hp, whole.hp)

    def test_hunger_switch(self):
        st = state(mon("hungerswitch", name="morpeko"), mon(types=["psychic"]))
        fed = dealt(st.user.active, st.opponent.active, "aurawheel")
        st = only(turn(st))
        self.assertAlmostEqual(
            dealt(st.user.active, st.opponent.active, "aurawheel") / fed, 2, delta=0.1
        )
        self.assertEqual(only(turn(st)).user.active._ankimon_form, "morpeko")

    def test_disguise(self):
        mimikyu = mon("disguise", name="mimikyu", speed=1)
        results = turn(state(mon(), mimikyu), "psychic")
        self.chance(1, results, lambda st: st.opponent.active.hp == H - H // 8)
        broken = results[0][1]
        results = turn(broken, "psychic")
        self.chance(1, results, lambda st: st.opponent.active.hp < H - H // 8 - 50)
        self.chance(
            1,
            turn(state(mon("moldbreaker"), mimikyu), "psychic"),
            lambda st: "disguise" not in st.opponent.active._ankimon_spent,
        )
        results = turn(state(mon(), mimikyu), "bravebird")
        self.chance(1, results, lambda st: st.user.active.hp == H)
        frail = mon("disguise", name="mimikyu", types=["fairy"], hp=200, defense=3)
        st = only(turn(state(mon("beastboost"), frail), "tackle"))
        self.assertEqual((st.opponent.active.hp, st.user.active.attack_boost), (80, 0))
        helmet = mon("disguise", name="mimikyu", types=["fairy"], item="rockyhelmet")
        st = only(turn(state(mon(), helmet), "tackle"))
        self.assertEqual(st.user.active.hp, H - H // 6)

    def test_ice_face(self):
        eiscue = mon("iceface", name="eiscue", speed=1)
        st = only(turn(state(mon(), eiscue), "tackle"))
        face = st.opponent.active
        self.assertEqual((face.hp, face._ankimon_form), (H, "eiscuenoice"))
        self.assertLess(face.defense, eiscue.defense)
        self.assertLess(only(turn(st, "tackle")).opponent.active.hp, H)
        self.assertGreater(dealt(mon(), eiscue, "swift"), 0)
        st = only(turn(st, "snowscape"))
        self.assertEqual(st.opponent.active._ankimon_form, "eiscue")

    def test_gulp_missile(self):
        for hp, check in (
            (H, lambda p: p.defense_boost == -1),
            (H // 2, lambda p: p.status == C.PARALYZED),
        ):
            st = only(turn(state(mon("gulpmissile", name="cramorant", hp=hp), mon()), "surf"))
            results = turn(st, "splash", "swift")
            self.chance(1, results, lambda s: s.opponent.active.hp == st.opponent.active.hp - H // 4)
            self.chance(1, results, lambda s: check(s.opponent.active))
            self.chance(1, results, lambda s: s.user.active._ankimon_form is None)

    def test_tera_shift(self):
        terapagos = enter(mon("terashift", name="terapagos"), mon()).user.active
        self.assertEqual(terapagos.ability, "terashell")
        self.assertGreater(terapagos.attack, 80)

    # --- Neutralizing Gas ----------------------------------------------------------------------

    def test_neutralizing_gas(self):
        gas = "neutralizinggas"
        st = only(turn(state(mon(gas), mon("mummy")), "tackle"))
        self.assertEqual(st.user.active.ability, gas)
        for ability in ("poisonpoint", "cursedbody", "effectspore", "electromorphosis"):
            hit = only(turn(state(mon(gas), mon(ability)), "tackle"))
            self.assertIsNone(hit.user.active.status, ability)
            self.assertEqual(hit.opponent.active.volatile_status, set(), ability)
        self.assertEqual(len(turn(state(mon(gas), mon("moody")))), 1)
        st = state(mon("truant", _ankimon_loafing=True), mon(gas))
        self.chance(1, turn(st, "swift"), lambda s: s.opponent.active.hp < H)
        self.assertEqual(enter(mon("download"), mon(gas)).user.active.special_attack_boost, 0)
        self.assertEqual(enter(mon("imposter"), mon(gas)).user.active.ability, "imposter")

    # --- Outside the engine ----------------------------------------------------------------------

    def test_fleeing(self):
        def pokemon(ability, types=("Normal",), item=None):
            return SimpleNamespace(ability=ability, type=list(types), held_item=item, hp=1)

        for trap, main, held in (
            ("Arena Trap", pokemon("Overgrow"), True),
            ("Arena Trap", pokemon("Overgrow", ("Flying",)), False),
            ("Arena Trap", pokemon("Levitate"), False),
            ("Arena Trap", pokemon("Run Away"), False),
            ("Magnet Pull", pokemon("Overgrow", ("Steel",)), True),
            ("Magnet Pull", pokemon("Overgrow"), False),
            ("Magnet Pull", pokemon("Overgrow", ("Steel", "Ghost")), False),
        ):
            found = traps_player(pokemon(trap), main)
            self.assertEqual(found, ability_id(trap) if held else None, (trap, main))

    def test_what_a_switch_keeps(self):
        """Disguise stays broken and Palafin comes back a hero, until the next encounter."""

        def saved(name, ability, individual, **values):
            engine = mon(ability, name=name, **values)
            return SimpleNamespace(
                name=name,
                gender="M",
                individual_id=individual,
                stats={},
                attacks=["tackle"],
                to_poke_engine_Pokemon=lambda: copy.deepcopy(engine),
            )

        foe = saved("mew", None, "wild")
        palafin = saved("palafin", "zerotohero", "p")
        mimikyu = saved("mimikyu", "disguise", "m")
        prepare = battle_state.prepare_battle_state
        st = prepare(palafin, foe, None, 1)
        self.assertLess(st.user.active.attack, 120)
        st = prepare(mimikyu, foe, st, battle_state.COMPANION_SWITCH)
        st = turn(st, "splash", "tackle")[0][1]
        self.assertIn("disguise", st.user.active._ankimon_spent)
        st = prepare(palafin, foe, st, battle_state.COMPANION_SWITCH)
        self.assertGreater(st.user.active.attack, 150)
        st = prepare(mimikyu, foe, st, battle_state.COMPANION_SWITCH)
        self.assertIn("disguise", st.user.active._ankimon_spent)
        st = prepare(palafin, foe, st, 1)
        self.assertLess(st.user.active.attack, 120)

        # The broken Ice Face and the complete Zygarde last as well.
        eiscue = saved("eiscue", "iceface", "e")
        st = turn(prepare(eiscue, foe, None, 1), "splash", "tackle")[0][1]
        st = prepare(mimikyu, foe, st, battle_state.COMPANION_SWITCH)
        st = prepare(eiscue, foe, st, battle_state.COMPANION_SWITCH)
        self.assertEqual(st.user.active._ankimon_form, "eiscuenoice")
        zygarde = saved("zygarde", "powerconstruct", "z", hp=H // 2)
        st = only(turn(prepare(zygarde, foe, None, 1)))
        st = prepare(mimikyu, foe, st, battle_state.COMPANION_SWITCH)
        st = prepare(zygarde, foe, st, battle_state.COMPANION_SWITCH)
        self.assertEqual(st.user.active._ankimon_form, "zygardecomplete")
        self.assertEqual(only(turn(st)).user.active.hp, H // 2)

    def test_a_plate_equipped_in_battle_works_at_once(self):
        st = enter(mon("multitype", name="arceus", types=["normal"]), mon())
        st._ankimon_main_individual_id = "a"
        arceus = SimpleNamespace(individual_id="a", held_item="flame-plate")
        self.assertTrue(bridge.sync_active_pokemon_item(st, arceus))
        self.assertEqual(st.user.active.types, ["fire"])

    def test_smart_battle_leaves_out_a_disabled_move(self):
        from Ankimon.functions.smart_move_selection import choose_best_move

        def saved(individual, attacks):
            return SimpleNamespace(
                name="mew",
                individual_id=individual,
                attacks=attacks,
                stats={},
                to_poke_engine_Pokemon=mon,
            )

        main, foe = saved("m", ["hyperbeam", "tackle", "explosion"]), saved("w", [])
        st = battle_state.prepare_battle_state(main, foe, None, 1)
        self.assertEqual(choose_best_move(main, foe, live_state=st, mutator_full_reset=0), "hyperbeam")
        st.user.active.volatile_status.add("disable")
        st.user.active._ankimon_disabled = ("hyperbeam", 3)
        self.assertEqual(choose_best_move(main, foe, live_state=st, mutator_full_reset=0), "tackle")


if __name__ == "__main__":
    unittest.main()
