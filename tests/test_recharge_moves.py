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
    from Ankimon.functions import ankimon_hooks_to_poke_engine as hook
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


if __name__ == "__main__":
    unittest.main()
