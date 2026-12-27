"""Tests for Issue #1125 — recharge moves enforce a recharge turn.

Verifies:
  * All 10 recharge moves apply their recharge volatile when hitting.
  * The following turn skips the attack (0 damage even if another move is
    passed), removes the recharge volatile, and lets the opponent act.
  * A subsequent turn allows attacking normally again.
  * Misses, immunities, Protect, and pre-move freezes (flinch/sleep) do NOT
    apply recharge.
  * Hitting a Substitute (both breaking it and absorbed without breaking) DOES
    apply recharge.
  * ``pending_two_turn_moves`` returns the recharging move for user/opponent
    when recharging, and ``_resolve_me_first_move`` returns ``None`` if the
    opponent is recharging.
  * ``battle_functions._process_battle_effects`` renders localized
    ``"{name} must recharge!"`` / ``"{name} finishes recharging!"`` messages
    (never ``volatile_status_unknown_*``) for classic and new recharge moves.
  * All 11 ``src/Ankimon/lang/*_text.json`` files include the 8 new recharge
    keys with zero duplicate keys and exact key-set parity with ``en_text.json``.
  * ``_install_recharge_moves()`` is idempotent.
"""

import copy
import json
from pathlib import Path
import random
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

_src = Path(__file__).parent.parent / "src"
_lang_dir = _src / "Ankimon" / "lang"


_MISSING = object()


def _ensure_pkg(name):
    """(Re)establish ``name`` as a real package rooted at src/."""
    mod = sys.modules.get(name)
    if not isinstance(mod, types.ModuleType) or not getattr(mod, "__path__", None):
        stub = types.ModuleType(name)
        stub.__path__ = [str(_src / name.replace(".", "/"))]
        stub.__package__ = name
        sys.modules[name] = stub


for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
    _ensure_pkg(_pkg)

# Drop non-real poke_engine stand-ins so the real engine modules load cleanly.
for _name in [n for n in list(sys.modules) if n.startswith("Ankimon.poke_engine")]:
    _m = sys.modules[_name]
    if not isinstance(_m, types.ModuleType) or getattr(_m, "__file__", None) is None:
        del sys.modules[_name]

# Temporarily stub leaf modules only for import time so MagicMocks never linger
# in sys.modules during sibling test collection (see test_cell_battery_item_effect.py).
_TEMP_STUBS = {
    "Ankimon.services": MagicMock(),
    "Ankimon.pyobj.error_handler": MagicMock(),
    "Ankimon.pyobj.database_manager": MagicMock(is_shedinja=lambda *_a, **_kw: False),
}
_saved_stubs = {}
for _name, _stub in _TEMP_STUBS.items():
    if _name not in sys.modules:
        _saved_stubs[_name] = _MISSING
        sys.modules[_name] = _stub

try:
    from Ankimon import poke_engine_hooks as hook
    from Ankimon.functions import battle_functions
    from Ankimon.poke_engine import constants, find_state_instructions
    from Ankimon.poke_engine.data import all_move_json
    from Ankimon.poke_engine.objects import Pokemon, State, StateMutator
finally:
    for _name, _original in _saved_stubs.items():
        if _original is _MISSING:
            sys.modules.pop(_name, None)
        else:
            sys.modules[_name] = _original

ALL_RECHARGE_MOVES = (
    "blastburn",
    "eternabeam",
    "frenzyplant",
    "gigaimpact",
    "hydrocannon",
    "hyperbeam",
    "meteorassault",
    "prismaticlaser",
    "roaroftime",
    "rockwrecker",
)

NEW_LANG_KEYS = (
    "volatile_eternabeam_apply",
    "volatile_eternabeam_remove",
    "volatile_meteorassault_apply",
    "volatile_meteorassault_remove",
    "volatile_prismaticlaser_apply",
    "volatile_prismaticlaser_remove",
    "volatile_mustrecharge_apply",
    "volatile_mustrecharge_remove",
)


def _make_engine_pokemon(
    ident="snorlax",
    *,
    level=50,
    maxhp=500,
    hp=500,
    types_list=("normal",),
    stats=None,
    ability="immunity",
    item=None,
    status=None,
    volatile_status=None,
):
    pkmn = Pokemon(
        identifier=ident,
        level=level,
        types=list(types_list),
        hp=hp,
        maxhp=maxhp,
        ability=ability,
        item=item,
        attack=stats["atk"] if stats else 120,
        defense=stats["def"] if stats else 100,
        special_attack=stats["spa"] if stats else 120,
        special_defense=stats["spd"] if stats else 100,
        speed=stats["spe"] if stats else 100,
        status=status,
    )
    pkmn.volatile_status = set(volatile_status or ())
    return pkmn


def _make_state(user_pkmn, opp_pkmn):
    return hook._AnkimonEngineState(
        hook.reset_side(user_pkmn),
        hook.reset_side(opp_pkmn),
        None,
        None,
        False,
    )


class _DummyPokemon:
    def __init__(
        self,
        name,
        *,
        level=50,
        max_hp=500,
        hp=500,
        types_list=("normal",),
        attacks=("gigaimpact", "tackle"),
        stats=None,
        ability="immunity",
        held_item=None,
        individual_id=None,
    ):
        self.name = name
        self.display_name = name
        self.level = level
        self.max_hp = max_hp
        self.hp = hp
        self.current_hp = hp
        self.types = list(types_list)
        self.attacks = list(attacks)
        self.stats = dict(
            stats or {"hp": max_hp, "atk": 120, "def": 100, "spa": 120, "spd": 100, "spe": 100}
        )
        self.ability = ability
        self.held_item = held_item
        self.individual_id = individual_id
        self.nature = "hardy"
        self.ev = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
        self.volatile_status = set()
        self.stat_stages = {}
        self.battle_status = "fighting"

    def to_poke_engine_Pokemon(self):
        return _make_engine_pokemon(
            ident=hook.normalize_name(self.name),
            level=self.level,
            maxhp=self.max_hp,
            hp=self.current_hp,
            types_list=self.types,
            stats=self.stats,
            ability=self.ability,
            item=self.held_item,
            volatile_status=self.volatile_status,
        )


def _load_json_no_dupes(path):
    def _no_dupes(pairs):
        data = {}
        for k, v in pairs:
            if k in data:
                raise AssertionError(f"Duplicate key {k!r} in {path}")
            data[k] = v
        return data

    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_no_dupes)


class _DictTranslator:
    def __init__(self, data):
        self._data = data

    def translate(self, key, **kwargs):
        return self._data[key].format(**kwargs)


class TestRechargeMoves(unittest.TestCase):
    def test_all_ten_recharge_moves_discovered(self):
        self.assertEqual(sorted(hook._recharge_move_ids()), list(ALL_RECHARGE_MOVES))

    def test_all_ten_recharge_moves_apply_volatile_on_hit(self):
        for move_id in ALL_RECHARGE_MOVES:
            with self.subTest(move=move_id):
                user = _make_engine_pokemon(
                    "mew", types_list=("normal",), maxhp=1000, hp=1000
                )
                opp = _make_engine_pokemon(
                    "blissey", types_list=("normal",), maxhp=2000, hp=2000
                )
                state = _make_state(user, opp)
                mutator = StateMutator(state)
                outcomes = find_state_instructions.get_all_state_instructions(
                    mutator, move_id, "splash"
                )
                hit_outcomes = [
                    o
                    for o in outcomes
                    if any(
                        i[0] == constants.MUTATOR_DAMAGE
                        and i[1] == constants.OPPONENT
                        and i[2] > 0
                        for i in o.instructions
                    )
                ]
                self.assertTrue(hit_outcomes, f"{move_id} produced no hitting outcome")
                for o in hit_outcomes:
                    self.assertIn(
                        (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, move_id),
                        o.instructions,
                        f"{move_id} did not apply recharge volatile on hit",
                    )

    def test_recharge_turn_skips_attack_removes_volatile_and_next_turn_attacks(self):
        player = _DummyPokemon(
            "Snorlax",
            max_hp=1000,
            hp=1000,
            stats={"hp": 1000, "atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 120},
            attacks=["gigaimpact", "tackle"],
            individual_id=1,
        )
        enemy = _DummyPokemon(
            "Blissey",
            max_hp=2000,
            hp=2000,
            stats={"hp": 2000, "atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 50},
            attacks=["tackle"],
            individual_id=2,
        )

        # Turn 1: pick the hitting branch for Giga Impact.
        real_choices = random.choices

        def pick_hitting(seq, weights=None, k=1):
            for item in seq:
                if any(
                    i[0] == constants.MUTATOR_DAMAGE
                    and i[1] == constants.OPPONENT
                    and i[2] > 0
                    for i in item.instructions
                ):
                    return [item]
            return real_choices(seq, weights=weights, k=k)

        with patch.object(random, "choices", side_effect=pick_hitting):
            res1 = hook.simulate_battle_with_poke_engine(
                player, enemy, "gigaimpact", "splash", 1, None
            )
        self.assertIsNotNone(res1)
        info1, state1, _, dmg1, reset1, changes1 = res1
        self.assertGreater(dmg1, 0)
        self.assertIn("gigaimpact", state1.user.active.volatile_status)
        self.assertEqual(reset1, 0)
        self.assertTrue(
            any(
                c["key"] == "user.active.volatile_status" and "gigaimpact" in c["after"]
                for c in changes1
            )
        )

        # Snapshot before Turn 2 mutates state1 in place so res2b also sees the recharge volatile.
        state1_copy = copy.deepcopy(state1)

        # Turn 2: recharging Pokemon passes "tackle" AND opponent attacks with "tackle".
        # Player deals 0 damage, clears "gigaimpact", and opponent's Tackle still lands.
        res2 = hook.simulate_battle_with_poke_engine(
            player, enemy, "tackle", "tackle", reset1, state1
        )
        self.assertIsNotNone(res2)
        info2, state2, dmg_to_player2, dmg_to_enemy2, reset2, changes2 = res2
        self.assertEqual(dmg_to_enemy2, 0)
        self.assertGreater(dmg_to_player2, 0)
        self.assertNotIn("gigaimpact", state2.user.active.volatile_status)

        # Turn 2 also skips when "gigaimpact" itself is passed.
        res2b = hook.simulate_battle_with_poke_engine(
            player, enemy, "gigaimpact", "splash", reset1, state1_copy
        )
        self.assertIsNotNone(res2b)
        _, state2b, _, dmg_to_enemy2b, _, _ = res2b
        self.assertEqual(dmg_to_enemy2b, 0)
        self.assertNotIn("gigaimpact", state2b.user.active.volatile_status)

        # Turn 3: after recharge volatile is removed, player attacks normally again.
        res3 = hook.simulate_battle_with_poke_engine(
            player, enemy, "tackle", "splash", reset2, state2
        )
        self.assertIsNotNone(res3)
        _, state3, _, dmg_to_enemy3, _, _ = res3
        self.assertGreater(dmg_to_enemy3, 0)
        self.assertNotIn("gigaimpact", state3.user.active.volatile_status)

    def test_miss_does_not_apply_recharge(self):
        # 90%-accurate move produces a frozen miss branch with no recharge volatile.
        user = _make_engine_pokemon("mew", maxhp=1000, hp=1000)
        opp = _make_engine_pokemon("blissey", maxhp=2000, hp=2000)
        state = _make_state(user, opp)
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(state), "hyperbeam", "splash"
        )
        miss_outcomes = [
            o
            for o in outcomes
            if not any(
                i[0] == constants.MUTATOR_DAMAGE and i[1] == constants.OPPONENT
                for i in o.instructions
            )
        ]
        self.assertTrue(miss_outcomes, "Expected a miss outcome for hyperbeam")
        for o in miss_outcomes:
            self.assertNotIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "hyperbeam"),
                o.instructions,
            )

    def test_immunity_does_not_apply_recharge(self):
        # Ankimon's vendored damage_calculator converts classic type immunities
        # (Normal->Ghost, Dragon->Fairy) into 1/8 resistance damage, so true
        # 0-damage immunities are ability-based (Wonder Guard, Bulletproof,
        # Flash Fire, Water Absorb).
        cases = (
            ("gigaimpact", ("normal",), "wonderguard"),
            ("hyperbeam", ("normal",), "wonderguard"),
            ("roaroftime", ("normal",), "wonderguard"),
            ("eternabeam", ("normal",), "wonderguard"),
            ("rockwrecker", ("normal",), "bulletproof"),
            ("blastburn", ("normal",), "flashfire"),
            ("hydrocannon", ("normal",), "waterabsorb"),
        )
        for move_id, defender_types, defender_ability in cases:
            with self.subTest(move=move_id, defender_ability=defender_ability):
                user = _make_engine_pokemon("mew", maxhp=1000, hp=1000)
                opp = _make_engine_pokemon(
                    "target",
                    types_list=defender_types,
                    ability=defender_ability,
                    maxhp=1000,
                    hp=1000,
                )
                outcomes = find_state_instructions.get_all_state_instructions(
                    StateMutator(_make_state(user, opp)), move_id, "splash"
                )
                self.assertTrue(outcomes)
                for o in outcomes:
                    self.assertFalse(
                        any(
                            i[0] == constants.MUTATOR_DAMAGE
                            and i[1] == constants.OPPONENT
                            and i[2] > 0
                            for i in o.instructions
                        ),
                        f"{move_id} unexpectedly damaged {defender_ability} defender",
                    )
                    self.assertNotIn(
                        (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, move_id),
                        o.instructions,
                    )

    def test_protect_does_not_apply_recharge(self):
        user = _make_engine_pokemon(
            "mew",
            maxhp=1000,
            hp=1000,
            stats={"atk": 120, "def": 100, "spa": 120, "spd": 100, "spe": 50},
        )
        opp = _make_engine_pokemon(
            "blissey",
            maxhp=1000,
            hp=1000,
            stats={"atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 120},
        )
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(user, opp)), "gigaimpact", "protect"
        )
        for o in outcomes:
            self.assertNotIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "gigaimpact"),
                o.instructions,
            )

    def test_pre_move_freeze_flinch_and_sleep_do_not_apply_recharge(self):
        # Sleep: engine produces both stay-asleep (no recharge) and wake-up (hits + recharge) branches.
        asleep_user = _make_engine_pokemon(
            "mew", maxhp=1000, hp=1000, status=constants.SLEEP
        )
        opp = _make_engine_pokemon("blissey", maxhp=2000, hp=2000)
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(asleep_user, opp)), "gigaimpact", "splash"
        )
        stayed_asleep = [
            o
            for o in outcomes
            if (constants.MUTATOR_REMOVE_STATUS, constants.USER, constants.SLEEP)
            not in o.instructions
        ]
        self.assertTrue(stayed_asleep, "Expected stay-asleep branch")
        for o in stayed_asleep:
            self.assertNotIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "gigaimpact"),
                o.instructions,
            )

        # Flinch (pre-move flinch volatile prevents Giga Impact completely)
        flinched_user = _make_engine_pokemon(
            "mew",
            maxhp=1000,
            hp=1000,
            stats={"atk": 120, "def": 100, "spa": 120, "spd": 100, "spe": 50},
            volatile_status={constants.FLINCH},
        )
        fast_opp = _make_engine_pokemon(
            "aerodactyl",
            maxhp=2000,
            hp=2000,
            stats={"atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 150},
        )
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(flinched_user, fast_opp)), "gigaimpact", "splash"
        )
        self.assertTrue(outcomes)
        for o in outcomes:
            self.assertNotIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "gigaimpact"),
                o.instructions,
            )

    def test_hitting_substitute_applies_recharge_both_breaking_and_surviving(self):
        # Breaking substitute (user hits hard enough to exceed 25% of maxhp)
        user = _make_engine_pokemon(
            "mew",
            maxhp=1000,
            hp=1000,
            stats={"atk": 200, "def": 100, "spa": 200, "spd": 100, "spe": 120},
        )
        opp_fragile = _make_engine_pokemon(
            "blissey",
            maxhp=400,
            hp=300,
            stats={"atk": 80, "def": 50, "spa": 80, "spd": 50, "spe": 50},
            volatile_status={constants.SUBSTITUTE},
        )
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(user, opp_fragile)), "meteorassault", "splash"
        )
        sub_breaks = [
            o
            for o in outcomes
            if (
                constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                constants.OPPONENT,
                constants.SUBSTITUTE,
            )
            in o.instructions
        ]
        self.assertTrue(sub_breaks, "Expected Substitute to break")
        for o in sub_breaks:
            self.assertIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "meteorassault"),
                o.instructions,
            )

        # Surviving substitute (damage < 25% of maxhp)
        weak_user = _make_engine_pokemon(
            "mew",
            level=20,
            maxhp=1000,
            hp=1000,
            stats={"atk": 20, "def": 100, "spa": 20, "spd": 100, "spe": 120},
        )
        tank_opp = _make_engine_pokemon(
            "blissey",
            level=100,
            maxhp=2000,
            hp=1500,
            stats={"atk": 80, "def": 500, "spa": 80, "spd": 500, "spe": 50},
            volatile_status={constants.SUBSTITUTE},
        )
        outcomes_survive = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(weak_user, tank_opp)), "meteorassault", "splash"
        )
        self.assertTrue(outcomes_survive)
        for o in outcomes_survive:
            self.assertIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "meteorassault"),
                o.instructions,
            )

    def test_pending_two_turn_moves_and_me_first_when_recharging(self):
        player = _DummyPokemon("Snorlax", individual_id=1)
        user_eng = _make_engine_pokemon("snorlax", volatile_status={"gigaimpact"})
        opp_eng = _make_engine_pokemon("blissey", volatile_status={"hyperbeam"})
        state = _make_state(user_eng, opp_eng)
        state._ankimon_main_individual_id = 1

        self.assertEqual(
            hook.pending_two_turn_moves(state, player, 0), ("gigaimpact", "hyperbeam")
        )
        self.assertEqual(
            hook.pending_two_turn_moves(state, player, 1), (None, None)
        )

        # Me First must return None when opponent is recharging.
        fresh_user = _make_engine_pokemon(
            "ninjask",
            stats={"atk": 120, "def": 100, "spa": 120, "spd": 100, "spe": 300},
        )
        recharging_opp = _make_engine_pokemon(
            "snorlax",
            stats={"atk": 120, "def": 100, "spa": 120, "spd": 100, "spe": 50},
            volatile_status={"gigaimpact"},
        )
        mf_state = _make_state(fresh_user, recharging_opp)
        self.assertIsNone(
            hook._resolve_me_first_move(mf_state, "mefirst", "tackle")
        )
        self.assertIsNone(
            hook._resolve_me_first_move(mf_state, "mefirst", "splash", copy_source="tackle")
        )

    def test_battle_functions_renders_localized_recharge_messages(self):
        en = _load_json_no_dupes(_lang_dir / "en_text.json")
        translator = _DictTranslator(en)
        main = _DummyPokemon("Snorlax")
        enemy = _DummyPokemon("Blissey")
        for move_id in ("gigaimpact", "eternabeam", "meteorassault", "prismaticlaser"):
            with self.subTest(move=move_id):
                self.assertIn(move_id, constants.KNOWN_VOLATILE_STATUSES)
                apply_msgs = battle_functions._process_battle_effects(
                    [],
                    translator,
                    main_pokemon=main,
                    enemy_pokemon=enemy,
                    changes=[
                        {
                            "key": "user.volatile_status",
                            "before": set(),
                            "after": {move_id},
                        }
                    ],
                )
                self.assertIn("Snorlax must recharge!", apply_msgs)

                remove_msgs = battle_functions._process_battle_effects(
                    [],
                    translator,
                    main_pokemon=main,
                    enemy_pokemon=enemy,
                    changes=[
                        {
                            "key": "user.volatile_status",
                            "before": {move_id},
                            "after": set(),
                        }
                    ],
                )
                self.assertIn("Snorlax finishes recharging!", remove_msgs)

    def test_all_lang_files_have_recharge_keys_no_dupes_and_parity(self):
        en = _load_json_no_dupes(_lang_dir / "en_text.json")
        en_keys = set(en.keys())
        for key in NEW_LANG_KEYS:
            self.assertIn(key, en_keys)
        lang_files = sorted(_lang_dir.glob("*_text.json"))
        self.assertEqual(len(lang_files), 11)
        for path in lang_files:
            with self.subTest(lang=path.name):
                data = _load_json_no_dupes(path)
                self.assertEqual(set(data.keys()), en_keys)
                for move_id in ("eternabeam", "meteorassault", "prismaticlaser", "mustrecharge"):
                    self.assertEqual(
                        data[f"volatile_{move_id}_apply"],
                        data["volatile_gigaimpact_apply"],
                    )
                    self.assertEqual(
                        data[f"volatile_{move_id}_remove"],
                        data["volatile_gigaimpact_remove"],
                    )

    def test_substitute_with_protect_variants_does_not_apply_recharge(self):
        for protect_move in ("banefulbunker", "spikyshield", "silktrap"):
            with self.subTest(protect_move=protect_move):
                user = _make_engine_pokemon(
                    "mew",
                    maxhp=1000,
                    hp=1000,
                    stats={"atk": 120, "def": 100, "spa": 120, "spd": 100, "spe": 50},
                )
                opp = _make_engine_pokemon(
                    "blissey",
                    maxhp=1000,
                    hp=750,
                    stats={"atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 150},
                    volatile_status={constants.SUBSTITUTE},
                )
                outcomes = find_state_instructions.get_all_state_instructions(
                    StateMutator(_make_state(user, opp)), "gigaimpact", protect_move
                )
                self.assertTrue(outcomes)
                for o in outcomes:
                    self.assertNotIn(
                        (
                            constants.MUTATOR_APPLY_VOLATILE_STATUS,
                            constants.USER,
                            "gigaimpact",
                        ),
                        o.instructions,
                    )

    def test_substitute_with_absorb_abilities_does_not_apply_recharge(self):
        cases = (
            ("hydrocannon", "waterabsorb"),
            ("hydrocannon", "dryskin"),
            ("hydrocannon", "stormdrain"),
            ("frenzyplant", "sapsipper"),
            ("blastburn", "wellbakedbody"),
        )
        for move_id, ability in cases:
            with self.subTest(move=move_id, ability=ability):
                user = _make_engine_pokemon("mew", maxhp=1000, hp=1000)
                opp = _make_engine_pokemon(
                    "target",
                    types_list=("normal",),
                    ability=ability,
                    maxhp=1000,
                    hp=750,
                    volatile_status={constants.SUBSTITUTE},
                )
                outcomes = find_state_instructions.get_all_state_instructions(
                    StateMutator(_make_state(user, opp)), move_id, "splash"
                )
                self.assertTrue(outcomes)
                for o in outcomes:
                    self.assertNotIn(
                        (
                            constants.MUTATOR_APPLY_VOLATILE_STATUS,
                            constants.USER,
                            move_id,
                        ),
                        o.instructions,
                    )

    def test_endure_at_one_hp_applies_recharge(self):
        user = _make_engine_pokemon(
            "mew",
            maxhp=1000,
            hp=1000,
            stats={"atk": 160, "def": 100, "spa": 120, "spd": 100, "spe": 50},
        )
        opp = _make_engine_pokemon(
            "blissey",
            maxhp=500,
            hp=1,
            stats={"atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 150},
        )
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(user, opp)), "gigaimpact", "endure"
        )
        # Endure at 1 HP strips MUTATOR_DAMAGE; hit branches have no miss (percentage
        # matches 90% accuracy for Giga Impact). Verify the Endure hit branch applies
        # recharge while keeping 0 direct damage on the defender.
        hit_endure = [
            o
            for o in outcomes
            if (
                constants.MUTATOR_APPLY_VOLATILE_STATUS,
                constants.OPPONENT,
                constants.VOLATILE_ENDURE,
            )
            in o.instructions
            and o.percentage > 0.2
        ]
        self.assertTrue(hit_endure, f"Expected Endure hit branch, got {outcomes}")
        for o in hit_endure:
            self.assertIn(
                (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "gigaimpact"),
                o.instructions,
            )

    def test_flinch_cleared_on_recharge_turn_without_steadfast_boost(self):
        # Pre-existing flinch entering recharge turn on a Steadfast Pokemon:
        # both gigaimpact and flinch are removed, no Speed boost is granted,
        # and next turn attacks normally.
        user = _make_engine_pokemon(
            "lucario",
            maxhp=1000,
            hp=1000,
            ability="steadfast",
            stats={"atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 50},
            volatile_status={"gigaimpact", constants.FLINCH},
        )
        opp = _make_engine_pokemon(
            "blissey",
            maxhp=2000,
            hp=2000,
            stats={"atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 150},
        )
        state = _make_state(user, opp)
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(state), "tackle", "splash"
        )
        self.assertEqual(len(outcomes), 1)
        instrs = outcomes[0].instructions
        self.assertIn(
            (constants.MUTATOR_REMOVE_VOLATILE_STATUS, constants.USER, "gigaimpact"),
            instrs,
        )
        self.assertIn(
            (constants.MUTATOR_REMOVE_VOLATILE_STATUS, constants.USER, constants.FLINCH),
            instrs,
        )
        self.assertFalse(
            any(
                i[0] == constants.MUTATOR_BOOST
                and i[1] == constants.USER
                and i[2] == constants.SPEED
                for i in instrs
            ),
            f"Unexpected Steadfast boost on recharge turn: {instrs}",
        )

        # Flinch applied by a faster move during the recharge turn is also cleared
        # so the following turn is not skipped.
        player = _DummyPokemon(
            "Lucario",
            max_hp=1000,
            hp=1000,
            ability="steadfast",
            stats={"hp": 1000, "atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 50},
            attacks=["gigaimpact", "tackle"],
            individual_id=1,
        )
        enemy = _DummyPokemon(
            "Aerodactyl",
            max_hp=2000,
            hp=2000,
            stats={"hp": 2000, "atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 150},
            attacks=["ironhead"],
            individual_id=2,
        )
        s_recharge = _make_state(
            _make_engine_pokemon(
                "lucario",
                maxhp=1000,
                hp=1000,
                ability="steadfast",
                stats={"atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 50},
                volatile_status={"gigaimpact"},
            ),
            _make_engine_pokemon(
                "aerodactyl",
                maxhp=2000,
                hp=2000,
                stats={"atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 150},
            ),
        )
        s_recharge._ankimon_main_individual_id = 1
        s_recharge._ankimon_enemy_key = (enemy.name, enemy.individual_id)
        s_recharge._ankimon_main_stats = dict(player.stats)
        s_recharge._ankimon_equipped_item = player.held_item
        s_recharge._ankimon_bench_items = {}
        s_recharge._ankimon_booster_sides = set()

        real_choices = random.choices

        def pick_flinching(seq, weights=None, k=1):
            for item in seq:
                if (
                    constants.MUTATOR_APPLY_VOLATILE_STATUS,
                    constants.USER,
                    constants.FLINCH,
                ) in item.instructions:
                    return [item]
            return real_choices(seq, weights=weights, k=k)

        with patch.object(random, "choices", side_effect=pick_flinching):
            res_recharge = hook.simulate_battle_with_poke_engine(
                player, enemy, "tackle", "ironhead", 0, s_recharge
            )
        self.assertIsNotNone(res_recharge)
        _, state_after_recharge, _, dmg_recharge, reset_after, _ = res_recharge
        self.assertEqual(dmg_recharge, 0)
        self.assertNotIn("gigaimpact", state_after_recharge.user.active.volatile_status)
        self.assertNotIn(
            constants.FLINCH, state_after_recharge.user.active.volatile_status
        )
        self.assertEqual(state_after_recharge.user.active.speed_boost, 0)

        # Next turn attacks normally.
        res_next = hook.simulate_battle_with_poke_engine(
            player, enemy, "tackle", "splash", reset_after, state_after_recharge
        )
        self.assertIsNotNone(res_next)
        _, _, _, dmg_next, _, _ = res_next
        self.assertGreater(dmg_next, 0)

    def test_me_first_copying_gigaimpact_applies_recharge_to_copier(self):
        player = _DummyPokemon(
            "Ninjask",
            max_hp=1000,
            hp=1000,
            stats={"hp": 1000, "atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 250},
            attacks=["mefirst"],
            individual_id=1,
        )
        enemy = _DummyPokemon(
            "Snorlax",
            max_hp=2000,
            hp=2000,
            stats={"hp": 2000, "atk": 80, "def": 100, "spa": 80, "spd": 100, "spe": 50},
            attacks=["gigaimpact"],
            individual_id=2,
        )
        real_choices = random.choices

        def pick_hitting(seq, weights=None, k=1):
            for item in seq:
                if any(
                    i[0] == constants.MUTATOR_DAMAGE
                    and i[1] == constants.OPPONENT
                    and i[2] > 0
                    for i in item.instructions
                ):
                    return [item]
            return real_choices(seq, weights=weights, k=k)

        with patch.object(random, "choices", side_effect=pick_hitting):
            res = hook.simulate_battle_with_poke_engine(
                player, enemy, "mefirst", "gigaimpact", 1, None
            )
        self.assertIsNotNone(res)
        info, state, _, dmg, reset, _ = res
        self.assertEqual(info["me_first_copied"], "gigaimpact")
        self.assertGreater(dmg, 0)
        self.assertIn("gigaimpact", state.user.active.volatile_status)
        self.assertEqual(hook.pending_two_turn_moves(state, player, reset)[0], "gigaimpact")

    def test_install_recharge_moves_is_idempotent(self):
        before = find_state_instructions.get_state_instructions_from_move
        self.assertTrue(getattr(before, "_ankimon_recharge_moves", False))
        hook._install_recharge_moves()
        after = find_state_instructions.get_state_instructions_from_move
        self.assertIs(before, after)

    def test_install_recharge_moves_wraps_get_all_state_instructions_idempotently(self):
        before = find_state_instructions.get_all_state_instructions
        self.assertTrue(getattr(before, "_ankimon_recharge_moves", False))
        self.assertIs(hook.get_all_state_instructions, before)
        hook._install_recharge_moves()
        self.assertIs(find_state_instructions.get_all_state_instructions, before)
        self.assertIs(hook.get_all_state_instructions, before)

    def test_heal_to_full_and_prepare_battle_state_clear_recharge_volatiles(self):
        from Ankimon.functions import mobile_sync

        clone = _DummyPokemon("Snorlax", max_hp=500, hp=120, individual_id=1)
        clone.volatile_status = {"gigaimpact", "confusion"}
        mobile_sync._heal_to_full(clone)
        self.assertEqual(clone.hp, 500)
        self.assertEqual(clone.current_hp, 500)
        self.assertEqual(clone.volatile_status, set())

        # Direct prepare_battle_state(state=None, reset=1) must strip recharge volatiles
        # from both sides even when no previous engine state object is passed.
        player = _DummyPokemon("Snorlax", max_hp=500, hp=500, individual_id=1)
        player.volatile_status = {"gigaimpact", "mustrecharge"}
        enemy = _DummyPokemon("Blissey", max_hp=500, hp=500, individual_id=2)
        enemy.volatile_status = {"hyperbeam"}
        fresh_state = hook.prepare_battle_state(player, enemy, None, 1)
        self.assertEqual(fresh_state.user.active.volatile_status, set())
        self.assertEqual(fresh_state.opponent.active.volatile_status, set())

        # Desktop fallback clone inside load_active_team_clones must also drop stale volatiles.
        desktop_main = _DummyPokemon("Snorlax", max_hp=500, hp=200, individual_id=1)
        desktop_main.volatile_status = {"gigaimpact"}
        clones = mobile_sync.load_active_team_clones(None, None, desktop_main)
        self.assertEqual(len(clones), 1)
        self.assertEqual(clones[0].volatile_status, set())

    def test_sequential_mobile_encounters_do_not_leak_recharge_or_drift_xp(self):
        from Ankimon.functions import mobile_sync

        # Encounter 1: Snorlax KOs fragile wild Pokemon 1 with Giga Impact.
        def _make_weak_enemy(ident):
            return _DummyPokemon(
                "Caterpie",
                level=5,
                max_hp=20,
                hp=20,
                stats={"hp": 20, "atk": 20, "def": 20, "spa": 20, "spd": 20, "spe": 20},
                attacks=["tackle"],
                individual_id=ident,
            )

        reused = _DummyPokemon(
            "Snorlax",
            level=50,
            max_hp=500,
            hp=500,
            stats={"hp": 500, "atk": 160, "def": 100, "spa": 100, "spd": 100, "spe": 120},
            attacks=["gigaimpact"],
            individual_id=1,
        )
        fresh = _DummyPokemon(
            "Snorlax",
            level=50,
            max_hp=500,
            hp=500,
            stats={"hp": 500, "atk": 160, "def": 100, "spa": 100, "spd": 100, "spe": 120},
            attacks=["gigaimpact"],
            individual_id=1,
        )
        real_choices = random.choices

        def pick_hitting(seq, weights=None, k=1):
            for item in seq:
                if any(
                    i[0] == constants.MUTATOR_DAMAGE
                    and i[1] == constants.OPPONENT
                    and i[2] > 0
                    for i in item.instructions
                ):
                    return [item]
            return real_choices(seq, weights=weights, k=k)

        with patch.object(random, "choices", side_effect=pick_hitting):
            res1 = hook.simulate_battle_with_poke_engine(
                reused, _make_weak_enemy(10), "gigaimpact", "splash", 1, None
            )
            self.assertIsNotNone(res1)
            self.assertIn("gigaimpact", reused.volatile_status)

            # Between encounters, mobile_sync calls _heal_to_full on the reused clone
            # and starts the next encounter with engine_state=None, mutator_full_reset=1.
            mobile_sync._heal_to_full(reused)
            res2_reused = hook.simulate_battle_with_poke_engine(
                reused, _make_weak_enemy(11), "gigaimpact", "tackle", 1, None
            )
            res2_fresh = hook.simulate_battle_with_poke_engine(
                fresh, _make_weak_enemy(11), "gigaimpact", "tackle", 1, None
            )

        _, _, dmg_to_reused, dmg_by_reused, _, _ = res2_reused
        _, _, dmg_to_fresh, dmg_by_fresh, _, _ = res2_fresh
        self.assertGreater(dmg_by_reused, 0)
        self.assertEqual(dmg_by_reused, dmg_by_fresh)
        self.assertEqual(dmg_to_reused, dmg_to_fresh)

    def test_mobile_replay_turns_log_omits_recharging_move_name(self):
        from Ankimon.functions import mobile_sync

        snorlax = _DummyPokemon(
            "Snorlax",
            level=50,
            max_hp=1000,
            hp=1000,
            stats={"hp": 1000, "atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 120},
            attacks=["gigaimpact"],
            individual_id="comp-1",
        )
        snorlax.id = 143
        snorlax.type = ["Normal"]
        snorlax.shiny = False
        snorlax.gift_id = None
        snorlax.gender = "M"
        snorlax.base_stats = {"hp": 160, "atk": 110, "def": 65, "spa": 65, "spd": 110, "spe": 30}
        snorlax.ev = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
        snorlax.iv = {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
        snorlax.growth_rate = "slow"
        snorlax.base_experience = 189
        snorlax.ev_yield = {"hp": 2}
        snorlax.tier = "Normal"

        class _FakeCursor:
            def __init__(self, row):
                self._row = row

            def fetchone(self):
                return self._row

            def fetchall(self):
                return []

        class _FakeDB:
            def execute(self, sql, *args):
                if "COUNT(*)" in sql:
                    return _FakeCursor((0,))
                return _FakeCursor(None)

            def get_team(self):
                return []

            def identity_token(self):
                return ("tok",)

        class _FakeSettings:
            def get(self, key, default=None):
                if key == "battle.cards_per_round":
                    return 1
                return default

        enc_data = {
            "name": "Blissey",
            "id": 242,
            "level": 50,
            "ability": "immunity",
            "type": ["Normal"],
            "base_stats": {"hp": 255, "atk": 10, "def": 10, "spa": 75, "spd": 135, "spe": 55},
            "attacks": ["tackle"],
            "base_experience": 255,
            "growth_rate": "fast",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "iv": {"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31},
            "gender": "F",
            "battle_status": "fighting",
            "battle_stats": {},
            "tier": "Normal",
            "ev_yield": {"hp": 3},
            "shiny": False,
            "nature": "bold",
        }
        reviews = [
            {"id": 1, "revlog_id": 101, "card_id": 1, "ease": 3, "review_time": 1000, "review_type": 1, "queued_at": 1, "resolved": 0},
            {"id": 2, "revlog_id": 102, "card_id": 2, "ease": 3, "review_time": 1000, "review_type": 1, "queued_at": 2, "resolved": 0},
        ]
        real_choices = random.choices

        def pick_hitting(seq, weights=None, k=1):
            for item in seq:
                if any(
                    i[0] == constants.MUTATOR_DAMAGE
                    and i[1] == constants.OPPONENT
                    and i[2] > 0
                    for i in item.instructions
                ):
                    return [item]
            return real_choices(seq, weights=weights, k=k)

        fake_enemy = _DummyPokemon(
            "Blissey",
            level=50,
            max_hp=2000,
            hp=2000,
            stats={"hp": 2000, "atk": 20, "def": 100, "spa": 20, "spd": 100, "spe": 50},
            attacks=["tackle"],
            individual_id="enemy-1",
        )
        fake_enemy.id = 242
        fake_enemy.shiny = False
        fake_enemy.tier = "Normal"
        fake_enemy.gender = "F"
        fake_enemy.ev_yield = {"hp": 3}
        fake_enemy.base_experience = 255
        fake_pokemon_obj_mod = types.ModuleType("Ankimon.pyobj.pokemon_obj")
        fake_pokemon_obj_mod.PokemonObject = lambda **_kw: fake_enemy
        fake_utils_mod = types.ModuleType("Ankimon.utils")
        fake_utils_mod.load_collected_pokemon_ids = lambda: set()
        fake_utils_mod.has_tier = lambda *_a, **_kw: False
        fake_business_mod = types.ModuleType("Ankimon.business")
        fake_business_mod.calc_experience = lambda *_a, **_kw: 50
        fake_sprite_mod = types.ModuleType("Ankimon.functions.sprite_functions")
        fake_sprite_mod.get_relative_sprite_path = lambda *_a, **_kw: "sprite.png"
        fake_move_names_mod = types.ModuleType("Ankimon.move_names")
        fake_move_names_mod.format_move_name = lambda m: "Giga Impact" if hook.normalize_name(m) == "gigaimpact" else str(m).title()
        fake_move_names_mod.normalize_move_id = lambda m: hook.normalize_name(m)
        fake_move_names_mod._current_lang_code = lambda: "en"
        fake_cond_evo_mod = types.ModuleType("Ankimon.functions.condition_evolutions")
        fake_cond_evo_mod.tracked_move = lambda *_a, **_kw: None
        fake_cond_evo_mod.counts_as_use = lambda *_a, **_kw: None
        fake_cond_evo_mod.add_hp_lost = lambda *_a, **_kw: 0
        fake_cond_evo_mod.hp_loss_needed = lambda *_a, **_kw: 0
        fake_dex_mod = types.ModuleType("Ankimon.functions.pokedex_functions")
        fake_dex_mod._load_moves_cache = lambda: {}

        temp_mods = {
            "Ankimon.pyobj.pokemon_obj": fake_pokemon_obj_mod,
            "Ankimon.utils": fake_utils_mod,
            "Ankimon.business": fake_business_mod,
            "Ankimon.functions.sprite_functions": fake_sprite_mod,
            "Ankimon.move_names": fake_move_names_mod,
            "Ankimon.functions.condition_evolutions": fake_cond_evo_mod,
            "Ankimon.functions.pokedex_functions": fake_dex_mod,
        }
        saved = {k: sys.modules.get(k, _MISSING) for k in temp_mods}
        sys.modules.update(temp_mods)
        try:
            with patch.object(mobile_sync, "_generate_encounter", return_value=enc_data), \
                 patch.object(mobile_sync, "load_active_team_clones", return_value=[snorlax]), \
                 patch.object(mobile_sync, "select_best_companion", return_value=snorlax), \
                 patch.object(random, "choices", side_effect=pick_hitting):
                out = mobile_sync._run_mobile_battles_impl(
                    reviews=reviews,
                    commit=False,
                    db=_FakeDB(),
                    settings_obj=_FakeSettings(),
                    tracker=None,
                    trainer_card=None,
                    main_pokemon=snorlax,
                    mode="next",
                    day_cutoff=1,
                )
        finally:
            for k, orig in saved.items():
                if orig is _MISSING:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = orig

        turns = out["result"]["turns"]
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0]["user_attack"], "Giga Impact")
        self.assertEqual(turns[1]["user_attack"], "")
        self.assertIs(turns[0].get("user_recharging"), False)
        self.assertIs(turns[0].get("enemy_recharging"), False)
        self.assertIs(turns[1].get("user_recharging"), True)
        self.assertIs(turns[1].get("enemy_recharging"), False)

    def test_sucker_punch_focus_punch_avalanche_against_recharging_both_sides(self):
        def _damage_to(outcomes, target_side):
            damages = [
                i[2]
                for o in outcomes
                for i in o.instructions
                if i[0] == constants.MUTATOR_DAMAGE and i[1] == target_side
            ]
            return damages

        for recharging_side in (constants.USER, constants.OPPONENT):
            attacker_side = (
                constants.OPPONENT if recharging_side == constants.USER else constants.USER
            )

            def _pair(recharging_vol=None):
                a = _make_engine_pokemon(
                    "machamp",
                    maxhp=1000,
                    hp=1000,
                    stats={"atk": 140, "def": 100, "spa": 80, "spd": 100, "spe": 120},
                )
                b = _make_engine_pokemon(
                    "snorlax",
                    maxhp=2000,
                    hp=2000,
                    stats={"atk": 140, "def": 100, "spa": 80, "spd": 100, "spe": 50},
                    volatile_status={recharging_vol} if recharging_vol else (),
                )
                return _make_state(b, a) if recharging_side == constants.USER else _make_state(a, b)

            def _run(state, atk_move, def_move):
                if recharging_side == constants.USER:
                    return find_state_instructions.get_all_state_instructions(
                        StateMutator(state), def_move, atk_move
                    )
                return find_state_instructions.get_all_state_instructions(
                    StateMutator(state), atk_move, def_move
                )

            with self.subTest(recharging_side=recharging_side, move="suckerpunch"):
                outcomes = _run(_pair("gigaimpact"), "suckerpunch", "gigaimpact")
                self.assertEqual(_damage_to(outcomes, recharging_side), [])
                # Non-recharging control: Sucker Punch hits active Tackle.
                ctrl = _run(_pair(None), "suckerpunch", "tackle")
                self.assertTrue(any(d > 0 for d in _damage_to(ctrl, recharging_side)))

            with self.subTest(recharging_side=recharging_side, move="focuspunch"):
                outcomes = _run(_pair("gigaimpact"), "focuspunch", "gigaimpact")
                baseline = _run(_pair(None), "focuspunch", "splash")
                dmg = _damage_to(outcomes, recharging_side)
                base_dmg = _damage_to(baseline, recharging_side)
                self.assertTrue(dmg and all(d > 0 for d in dmg))
                self.assertEqual(sorted(dmg), sorted(base_dmg))
                # Non-recharging control: Focus Punch fails (0 damage) vs Tackle.
                ctrl = _run(_pair(None), "focuspunch", "tackle")
                self.assertEqual(_damage_to(ctrl, recharging_side), [])

            with self.subTest(recharging_side=recharging_side, move="avalanche"):
                outcomes = _run(_pair("gigaimpact"), "avalanche", "gigaimpact")
                baseline = _run(_pair(None), "avalanche", "splash")
                doubled = _run(_pair(None), "avalanche", "tackle")
                dmg = _damage_to(outcomes, recharging_side)
                base_dmg = _damage_to(baseline, recharging_side)
                doubled_dmg = _damage_to(doubled, recharging_side)
                self.assertTrue(dmg)
                self.assertEqual(sorted(dmg), sorted(base_dmg))
                self.assertLess(max(dmg), max(doubled_dmg))

        # Verify _all_state_instructions (Me First path) also treats recharging side as DO_NOTHING_MOVE.
        recharging_user = _make_engine_pokemon(
            "snorlax",
            maxhp=2000,
            hp=2000,
            stats={"atk": 140, "def": 100, "spa": 80, "spd": 100, "spe": 50},
            volatile_status={"gigaimpact"},
        )
        foe = _make_engine_pokemon(
            "machamp",
            maxhp=1000,
            hp=1000,
            stats={"atk": 140, "def": 100, "spa": 80, "spd": 100, "spe": 120},
        )
        mf_outcomes = hook._all_state_instructions(
            StateMutator(_make_state(recharging_user, foe)),
            "gigaimpact",
            "suckerpunch",
            dict(all_move_json["gigaimpact"]),
        )
        self.assertEqual(_damage_to(mf_outcomes, constants.USER), [])

    def test_recharge_turn_battle_log_healthy_and_paralyzed(self):
        en = _load_json_no_dupes(_lang_dir / "en_text.json")
        translator = _DictTranslator(en)

        for status in ("fighting", constants.PARALYZED):
            with self.subTest(status=status):
                player = _DummyPokemon(
                    "Snorlax",
                    max_hp=1000,
                    hp=1000,
                    stats={"hp": 1000, "atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 120},
                    attacks=["gigaimpact"],
                    individual_id=1,
                )
                player.battle_status = status
                enemy = _DummyPokemon(
                    "Blissey",
                    max_hp=2000,
                    hp=2000,
                    stats={"hp": 2000, "atk": 20, "def": 100, "spa": 20, "spd": 100, "spe": 50},
                    attacks=["splash"],
                    individual_id=2,
                )
                s_recharge = _make_state(
                    _make_engine_pokemon(
                        "snorlax",
                        maxhp=1000,
                        hp=1000,
                        status=None if status == "fighting" else status,
                        volatile_status={"gigaimpact"},
                    ),
                    _make_engine_pokemon("blissey", maxhp=2000, hp=2000),
                )
                s_recharge._ankimon_main_individual_id = 1
                s_recharge._ankimon_enemy_key = (enemy.name, enemy.individual_id)
                s_recharge._ankimon_main_stats = dict(player.stats)
                s_recharge._ankimon_equipped_item = player.held_item
                s_recharge._ankimon_bench_items = {}
                s_recharge._ankimon_booster_sides = set()

                res = hook.simulate_battle_with_poke_engine(
                    player, enemy, "gigaimpact", "splash", 0, s_recharge
                )
                self.assertIsNotNone(res)
                info, state_after, dmg_to_player, dmg_to_enemy, _, changes = res
                self.assertEqual(dmg_to_enemy, 0)
                self.assertEqual(
                    info["battle_header"]["recharging"],
                    {constants.USER: True, constants.OPPONENT: False},
                )
                self.assertEqual(
                    info["recharging"],
                    {constants.USER: True, constants.OPPONENT: False},
                )

                log = battle_functions.process_battle_data(
                    battle_info=info,
                    multiplier=1.0,
                    main_pokemon=player,
                    enemy_pokemon=enemy,
                    user_attack="gigaimpact",
                    enemy_attack="splash",
                    dmg_from_user_move=dmg_to_enemy,
                    dmg_from_enemy_move=dmg_to_player,
                    user_hp_after=state_after.user.active.hp,
                    opponent_hp_after=state_after.opponent.active.hp,
                    battle_status=status,
                    pokemon_encounter=1,
                    translator=translator,
                    changes=changes,
                    review_based_damage=False,
                )
                self.assertIn("Snorlax finishes recharging!", log)
                self.assertNotIn("used Giga Impact", log)
                self.assertNotIn("paralyzed", log.lower())

        # Opponent recharging (paralyzed) also skips announcement and paralysis text.
        player = _DummyPokemon("Blissey", max_hp=2000, hp=2000, individual_id=1)
        enemy = _DummyPokemon("Snorlax", max_hp=1000, hp=1000, individual_id=2)
        enemy.battle_status = constants.PARALYZED
        s_opp = _make_state(
            _make_engine_pokemon("blissey", maxhp=2000, hp=2000),
            _make_engine_pokemon(
                "snorlax",
                maxhp=1000,
                hp=1000,
                status=constants.PARALYZED,
                volatile_status={"gigaimpact"},
            ),
        )
        s_opp._ankimon_main_individual_id = 1
        s_opp._ankimon_enemy_key = (enemy.name, enemy.individual_id)
        s_opp._ankimon_main_stats = dict(player.stats)
        s_opp._ankimon_equipped_item = player.held_item
        s_opp._ankimon_bench_items = {}
        s_opp._ankimon_booster_sides = set()
        res_opp = hook.simulate_battle_with_poke_engine(
            player, enemy, "splash", "gigaimpact", 0, s_opp
        )
        info_opp, state_opp, dmg_p, dmg_e, _, changes_opp = res_opp
        self.assertEqual(
            info_opp["battle_header"]["recharging"],
            {constants.USER: False, constants.OPPONENT: True},
        )
        log_opp = battle_functions.process_battle_data(
            battle_info=info_opp,
            multiplier=1.0,
            main_pokemon=player,
            enemy_pokemon=enemy,
            user_attack="splash",
            enemy_attack="gigaimpact",
            dmg_from_user_move=dmg_e,
            dmg_from_enemy_move=dmg_p,
            user_hp_after=state_opp.user.active.hp,
            opponent_hp_after=state_opp.opponent.active.hp,
            battle_status="fighting",
            pokemon_encounter=1,
            translator=translator,
            changes=changes_opp,
            review_based_damage=False,
        )
        self.assertIn("Snorlax finishes recharging!", log_opp)
        self.assertNotIn("used Giga Impact", log_opp)
        self.assertNotIn("paralyzed", log_opp.lower())

    def test_track_move_suppressed_on_recharge_turn(self):
        player = _DummyPokemon("Snorlax", max_hp=1000, hp=1000, individual_id=1)
        enemy = _DummyPokemon("Blissey", max_hp=2000, hp=2000, individual_id=2)
        s_recharge = _make_state(
            _make_engine_pokemon("snorlax", maxhp=1000, hp=1000, volatile_status={"gigaimpact"}),
            _make_engine_pokemon("blissey", maxhp=2000, hp=2000),
        )
        s_recharge._ankimon_main_individual_id = 1
        s_recharge._ankimon_enemy_key = (enemy.name, enemy.individual_id)
        s_recharge._ankimon_main_stats = dict(player.stats)
        s_recharge._ankimon_equipped_item = player.held_item
        s_recharge._ankimon_bench_items = {}
        s_recharge._ankimon_booster_sides = set()

        with patch.object(hook, "_track_user_move", wraps=hook._track_user_move) as spy:
            res = hook.simulate_battle_with_poke_engine(
                player,
                enemy,
                "gigaimpact",
                "splash",
                0,
                s_recharge,
                track_move="gigaimpact",
            )
        self.assertIsNotNone(res)
        info = res[0]
        spy.assert_not_called()
        self.assertFalse(info["user_move_used"])
        self.assertFalse(info["user_move_hit"])
        self.assertFalse(info["user_move_landed"])

    def test_mobile_js_recharge_narration_and_animation_skip(self):
        import json as _json
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        mobile_js = (
            Path(__file__).resolve().parent.parent
            / "src"
            / "Ankimon"
            / "ankimon_mobile_web"
            / "mobile.js"
        )
        script = f"""
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync({_json.dumps(str(mobile_js))}, 'utf8');
// Minimal fake DOM + window to load MOBILE_I18N and check recharge turn rendering.
const makeClassList = () => {{
  const s = new Set();
  return {{
    add: (...xs) => xs.forEach(x => s.add(x)),
    remove: (...xs) => xs.forEach(x => s.delete(x)),
    contains: x => s.has(x),
    _set: s,
  }};
}};
const makeEl = (id) => ({{
  id,
  innerHTML: '',
  textContent: '',
  disabled: false,
  style: {{}},
  className: '',
  classList: makeClassList(),
  appendChild: () => {{}},
  addEventListener: () => {{}},
  setAttribute: () => {{}},
  querySelector: () => makeEl('sub'),
  querySelectorAll: () => [],
}});
const els = new Map();
const getEl = (id) => {{ if (!els.has(id)) els.set(id, makeEl(id)); return els.get(id); }};
const ctx = {{
  window: {{ __ankimonLang: 'en', addEventListener: () => {{}} }},
  qt: {{ webChannelTransport: {{}} }},
  QWebChannel: function() {{}},
  document: {{
    getElementById: getEl,
    querySelector: () => makeEl('q'),
    querySelectorAll: () => [],
    createElement: (t) => makeEl(t),
    addEventListener: () => {{}},
    body: makeEl('body'),
  }},
  setTimeout: (fn) => {{ fn(); return 1; }},
  clearTimeout: () => {{}},
  console,
  Math,
  Date,
  Object,
  Array,
  String,
  Number,
  Boolean,
  JSON,
  parseInt,
  parseFloat,
  isNaN,
}};
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(src + '; this.__i18n = MOBILE_I18N; this.__mt = mt;', ctx);
for (const lang of ['en', 'jp', 'sp', 'es_latam']) {{
  const table = ctx.__i18n[lang];
  if (!table || !table.companion_recharging || !table.enemy_recharging) {{
    console.error('MISSING_KEY:' + lang);
    process.exit(1);
  }}
}}
// Check source handles user_recharging / enemy_recharging and skips attack-dash / damaged.
if (!src.includes('user_recharging') || !src.includes('enemy_recharging')) {{
  console.error('NO_RECHARGE_BRANCH');
  process.exit(2);
}}
console.log('OK');
"""
        proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_recharge_turn_preserves_residual_status_logs_and_magic_guard_still(self):
        import json as _json

        en_text = _json.loads(
            (
                Path(__file__).resolve().parent.parent
                / "src"
                / "Ankimon"
                / "lang"
                / "en_text.json"
            ).read_text(encoding="utf-8")
        )
        translator = _DictTranslator(en_text)

        cases = [
            (constants.BURN, "runaway", "Snorlax is hurt by its burn!", "still burned"),
            (constants.POISON, "runaway", "Snorlax is hurt by poison!", "still poisoned"),
            (constants.TOXIC, "runaway", "Snorlax is badly poisoned!", "still badly poisoned"),
            (constants.BURN, "magicguard", "Snorlax is still burned!", "is hurt by its burn"),
            (constants.POISON, "poisonheal", "Snorlax is still poisoned!", "is hurt by poison"),
        ]
        for status, ability, expected_in, expected_out in cases:
            with self.subTest(status=status, ability=ability):
                player = _DummyPokemon(
                    "Snorlax",
                    max_hp=1000,
                    hp=1000,
                    ability=ability,
                    stats={"hp": 1000, "atk": 140, "def": 100, "spa": 100, "spd": 100, "spe": 50},
                    attacks=["gigaimpact", "tackle"],
                    individual_id=1,
                )
                player.battle_status = status
                enemy = _DummyPokemon(
                    "Blissey",
                    max_hp=2000,
                    hp=2000,
                    stats={"hp": 2000, "atk": 20, "def": 100, "spa": 20, "spd": 100, "spe": 50},
                    attacks=["splash"],
                    individual_id=2,
                )
                s_recharge = _make_state(
                    _make_engine_pokemon(
                        "snorlax",
                        maxhp=1000,
                        hp=1000,
                        ability=ability,
                        status=status,
                        volatile_status={"gigaimpact"},
                    ),
                    _make_engine_pokemon("blissey", maxhp=2000, hp=2000),
                )
                s_recharge._ankimon_main_individual_id = 1
                s_recharge._ankimon_enemy_key = (enemy.name, enemy.individual_id)
                s_recharge._ankimon_main_stats = dict(player.stats)
                s_recharge._ankimon_equipped_item = player.held_item
                s_recharge._ankimon_bench_items = {}
                s_recharge._ankimon_booster_sides = set()

                res = hook.simulate_battle_with_poke_engine(
                    player, enemy, "gigaimpact", "splash", 0, s_recharge
                )
                self.assertIsNotNone(res)
                info, state_after, dmg_to_player, dmg_to_enemy, _, changes = res
                log = battle_functions.process_battle_data(
                    battle_info=info,
                    multiplier=1.0,
                    main_pokemon=player,
                    enemy_pokemon=enemy,
                    user_attack="gigaimpact",
                    enemy_attack="splash",
                    dmg_from_user_move=dmg_to_enemy,
                    dmg_from_enemy_move=dmg_to_player,
                    user_hp_after=state_after.user.active.hp,
                    opponent_hp_after=state_after.opponent.active.hp,
                    battle_status=status,
                    pokemon_encounter=1,
                    translator=translator,
                    changes=changes,
                    review_based_damage=False,
                )
                self.assertIn("Snorlax finishes recharging!", log)
                self.assertIn(expected_in, log)
                self.assertNotIn(expected_out, log)
                self.assertNotIn("used Giga Impact", log)

    def test_prankster_recharging_does_not_outspeed_faster_boltbeak(self):
        def _dmg_to_user(outcomes):
            return [
                i[2]
                for o in outcomes
                for i in o.instructions
                if i[0] == constants.MUTATOR_DAMAGE and i[1] == constants.USER
            ]

        prankster_recharging = _make_engine_pokemon(
            "whimsicott",
            maxhp=1000,
            hp=1000,
            ability="prankster",
            stats={"atk": 60, "def": 100, "spa": 60, "spd": 100, "spe": 50},
            volatile_status={"gigaimpact"},
        )
        prankster_active = _make_engine_pokemon(
            "whimsicott",
            maxhp=1000,
            hp=1000,
            ability="prankster",
            stats={"atk": 60, "def": 100, "spa": 60, "spd": 100, "spe": 50},
        )
        dracozolt_a = _make_engine_pokemon(
            "dracozolt",
            maxhp=1000,
            hp=1000,
            stats={"atk": 120, "def": 100, "spa": 80, "spd": 100, "spe": 150},
        )
        dracozolt_b = _make_engine_pokemon(
            "dracozolt",
            maxhp=1000,
            hp=1000,
            stats={"atk": 120, "def": 100, "spa": 80, "spd": 100, "spe": 150},
        )
        recharging_outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(prankster_recharging, dracozolt_a)),
            "gigaimpact",
            "boltbeak",
        )
        # Control: Dracozolt (spe=150) moves before Whimsicott (spe=50) using priority-0 Tackle.
        control_outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(prankster_active, dracozolt_b)),
            "tackle",
            "boltbeak",
        )
        dmg_recharge = _dmg_to_user(recharging_outcomes)
        dmg_ctrl = _dmg_to_user(control_outcomes)
        self.assertTrue(dmg_recharge)
        self.assertEqual(sorted(set(dmg_recharge)), sorted(set(dmg_ctrl)))

    def test_all_state_instructions_preserves_switch_string_for_recharging_side(self):
        user = _make_engine_pokemon(
            "snorlax",
            maxhp=1000,
            hp=1000,
            volatile_status={"gigaimpact"},
        )
        reserve = _make_engine_pokemon("chansey", maxhp=1000, hp=1000)
        opp = _make_engine_pokemon("blissey", maxhp=1000, hp=1000)
        state = _make_state(user, opp)
        state.user.reserve["chansey"] = reserve
        switch_move = find_state_instructions.lookup_move("switch chansey")
        outcomes = hook._all_state_instructions(
            StateMutator(state), "switch chansey", "splash", switch_move
        )
        switched = any(
            i[0] == constants.MUTATOR_SWITCH and i[1] == constants.USER
            for o in outcomes
            for i in o.instructions
        )
        self.assertTrue(switched, f"Expected switch instruction, got: {outcomes}")

    def test_build_recharge_move_ids_tolerates_stub_data_without_all_move_json(self):
        from Ankimon.poke_engine_hooks.patches import moves as move_patches

        stub_data = types.ModuleType("Ankimon.poke_engine.data")
        with patch.dict(sys.modules, {"Ankimon.poke_engine.data": stub_data}):
            self.assertEqual(move_patches._build_recharge_move_ids(), frozenset())

    def test_recharge_residual_status_lines_are_battle_lines_for_both_sides(self):
        en_text = json.loads(
            (_lang_dir / "en_text.json").read_text(encoding="utf-8")
        )
        translator = _DictTranslator(en_text)
        for side_label, user_vol, opp_vol, expected_side in (
            ("user", {"gigaimpact"}, set(), constants.USER),
            ("opponent", set(), {"gigaimpact"}, constants.OPPONENT),
        ):
            with self.subTest(side=side_label):
                player = _DummyPokemon(
                    "Snorlax",
                    max_hp=1000,
                    hp=1000,
                    attacks=["gigaimpact"],
                    ability="immunity",
                )
                enemy = _DummyPokemon(
                    "Blissey",
                    max_hp=1000,
                    hp=1000,
                    attacks=["gigaimpact"],
                    ability="immunity",
                )
                if side_label == "user":
                    player.battle_status = constants.BURN
                    user_status, opp_status = constants.BURN, None
                    battle_status = constants.BURN
                else:
                    enemy.battle_status = constants.BURN
                    user_status, opp_status = None, constants.BURN
                    battle_status = "fighting"
                state = _make_state(
                    _make_engine_pokemon(
                        "snorlax",
                        maxhp=1000,
                        hp=1000,
                        ability="immunity",
                        status=user_status,
                        volatile_status=user_vol,
                    ),
                    _make_engine_pokemon(
                        "blissey",
                        maxhp=1000,
                        hp=1000,
                        ability="immunity",
                        status=opp_status,
                        volatile_status=opp_vol,
                    ),
                )
                state._ankimon_main_individual_id = 1
                state._ankimon_enemy_key = (enemy.name, enemy.individual_id)
                state._ankimon_main_stats = dict(player.stats)
                state._ankimon_equipped_item = player.held_item
                state._ankimon_bench_items = {}
                state._ankimon_booster_sides = set()
                res = hook.simulate_battle_with_poke_engine(
                    player, enemy, "gigaimpact", "gigaimpact", 0, state
                )
                self.assertIsNotNone(res)
                info, state_after, dmg_to_player, dmg_to_enemy, _, changes = res
                lines = battle_functions.battle_lines(
                    battle_info=info,
                    multiplier=1.0,
                    main_pokemon=player,
                    enemy_pokemon=enemy,
                    user_attack="gigaimpact",
                    enemy_attack="gigaimpact",
                    dmg_from_user_move=dmg_to_enemy,
                    dmg_from_enemy_move=dmg_to_player,
                    user_hp_after=state_after.user.active.hp,
                    opponent_hp_after=state_after.opponent.active.hp,
                    battle_status=battle_status,
                    pokemon_encounter=1,
                    translator=translator,
                    changes=changes,
                    review_based_damage=False,
                )
                self.assertTrue(lines)
                self.assertTrue(
                    all(isinstance(line, battle_functions.BattleLine) for line in lines),
                    f"Expected BattleLine objects, got: {lines!r}",
                )
                burn_lines = [
                    line for line in lines if "hurt by its burn" in line.lower()
                ]
                self.assertEqual(len(burn_lines), 1)
                self.assertEqual(burn_lines[0].side, expected_side)

    def test_choice_band_recharge_turn_does_not_disable_moves(self):
        user = _make_engine_pokemon(
            "snorlax",
            maxhp=1000,
            hp=1000,
            item="choiceband",
            volatile_status={"gigaimpact"},
        )
        user.moves = [
            {"id": "gigaimpact", "disabled": False},
            {"id": "tackle", "disabled": False},
        ]
        opp = _make_engine_pokemon("blissey", maxhp=1000, hp=1000)
        opp.moves = [{"id": "splash", "disabled": False}]
        outcomes = find_state_instructions.get_all_state_instructions(
            StateMutator(_make_state(user, opp)),
            "gigaimpact",
            "splash",
        )
        self.assertTrue(outcomes)
        disabled_user = [
            ins
            for o in outcomes
            for ins in o.instructions
            if ins[0] == constants.MUTATOR_DISABLE_MOVE and ins[1] == constants.USER
        ]
        self.assertEqual(disabled_user, [])


if __name__ == "__main__":
    unittest.main()
