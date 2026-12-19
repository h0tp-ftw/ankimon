"""Smart Battle (battle.smart_battle): move choice, team switch, level
balancing and the XP penalty. Pure-logic tests: matchup/move scoring is stubbed so each case pins
one decision rule."""

import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

_src = Path(__file__).parent.parent / "src"


def _ensure_pkg(name):
    mod = sys.modules.get(name)
    if not isinstance(mod, types.ModuleType) or not getattr(mod, "__path__", None):
        stub = types.ModuleType(name)
        stub.__path__ = [str(_src / name.replace(".", "/"))]
        stub.__package__ = name
        sys.modules[name] = stub


for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
    _ensure_pkg(_pkg)

for _name in [n for n in list(sys.modules) if n.startswith("Ankimon.poke_engine")]:
    _m = sys.modules[_name]
    if not isinstance(_m, types.ModuleType) or getattr(_m, "__file__", None) is None:
        del sys.modules[_name]

from Ankimon.functions import smart_battle as sb  # noqa: E402
from Ankimon.functions import smart_move_selection as sms  # noqa: E402
from Ankimon.functions import smart_team_switch as sts  # noqa: E402


def _mon(ind_id, level, hp=50, **kw):
    return SimpleNamespace(individual_id=ind_id, level=level, hp=hp, **kw)


class _Settings(dict):
    def get(self, key, default=None):
        return super().get(key, default)


# ---------------------------------------------------------------- move choice


def test_choose_best_move_picks_highest_damage(monkeypatch):
    monkeypatch.setattr(
        sms, "score_moves",
        lambda *a, **k: [("tackle", 10.0, False), ("thunderbolt", 40.0, False),
                         ("growl", 0.0, True)],
    )
    assert sms.choose_best_move(None, None, fallback="tackle") == "thunderbolt"


def test_choose_best_move_never_falls_back_to_self_ko(monkeypatch):
    # Both moves score as status (Explosion is excluded), so nothing damages.
    monkeypatch.setattr(
        sms, "score_moves",
        lambda *a, **k: [("explosion", 0.0, True), ("splash", 0.0, True)],
    )
    assert sms.choose_best_move(None, None, fallback="explosion") == "splash"


def test_choose_best_move_keeps_self_ko_when_it_is_the_only_move(monkeypatch):
    monkeypatch.setattr(sms, "score_moves", lambda *a, **k: [("explosion", 0.0, True)])
    assert sms.choose_best_move(None, None, fallback="explosion") == "explosion"


def test_choose_best_move_returns_fallback_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("engine failure")

    monkeypatch.setattr(sms, "score_moves", boom)
    assert sms.choose_best_move(None, None, fallback="tackle") == "tackle"


def test_preview_uses_a_copy_of_the_bound_battle(monkeypatch):
    from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge

    monkeypatch.setattr(bridge, "prepare_battle_state", lambda main, enemy, state, reset: state)
    live = SimpleNamespace(_ankimon_main_individual_id="lead", field="electricterrain")
    for selected in ("lead", "bench"):
        preview = sms._build_state(SimpleNamespace(individual_id=selected), None, live, 0)
        assert preview is not live and preview.field == live.field
    assert sms._build_state(None, None, SimpleNamespace(), 0) is None


# ---------------------------------------------------------------- team switch


def test_pick_best_keeps_current_on_close_calls(monkeypatch):
    scores = {"a": 1.0, "b": 1.1}  # b is better, but under the 1.15 margin
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: scores[p.individual_id])
    cands = [("a", _mon("a", 50)), ("b", _mon("b", 50))]
    assert sts.pick_best(cands, None, current_id="a") is None


def test_pick_best_switches_past_the_margin(monkeypatch):
    scores = {"a": 1.0, "b": 1.2}
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: scores[p.individual_id])
    cands = [("a", _mon("a", 50)), ("b", _mon("b", 50))]
    assert sts.pick_best(cands, None, current_id="a") == "b"


def test_pick_best_skips_fainted(monkeypatch):
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: None if p.hp <= 0 else 1.0)
    cands = [("a", _mon("a", 50, hp=0)), ("b", _mon("b", 50))]
    assert sts.pick_best(cands, None, current_id="a") == "b"


# ---------------------------------------------------------------- level balance


def test_balance_benches_members_far_above_the_lowest():
    team = [("miraidon", _mon("m", 106)), ("x", _mon("x", 80)), ("y", _mon("y", 83))]
    kept = [i for i, _ in sts.balance_by_level(team, 5)]
    assert kept == ["x", "y"]


def test_balance_ignores_fainted_members_for_the_floor():
    team = [("low", _mon("l", 10, hp=0)), ("a", _mon("a", 80)), ("b", _mon("b", 84))]
    kept = [i for i, _ in sts.balance_by_level(team, 5)]
    assert kept == ["a", "b"]


def test_balance_off_when_gap_is_zero():
    team = [("m", _mon("m", 106)), ("x", _mon("x", 80))]
    assert sts.balance_by_level(team, 0) == team


def test_benched_current_pokemon_is_replaced_without_margin(monkeypatch):
    # Miraidon is out and has by far the best matchup, but it is 26 levels
    # ahead, so the best of the balanced members goes out instead.
    scores = {"m": 9.0, "x": 0.5, "y": 0.7}
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: scores[p.individual_id])
    team = [("m", _mon("m", 106)), ("x", _mon("x", 80)), ("y", _mon("y", 82))]
    balanced = sts.balance_by_level(team, 5)
    assert sts.pick_best(balanced, None, current_id="m") == "y"


@pytest.mark.parametrize("raw, expected", [
    (None, 5), ("7", 7), (-3, 0), (500, 100), ("junk", 5),
])
def test_level_gap_setting_is_clamped(raw, expected):
    settings = _Settings()
    if raw is not None:
        settings["battle.team_level_gap"] = raw
    assert sts.level_gap(settings) == expected


# ---------------------------------------------------------------- switch guards


def test_no_switch_while_the_active_pokemon_is_fainted(monkeypatch):
    # Double faint: the faint handler must see the fainted Pokémon first.
    monkeypatch.setattr(sts.services, "db", object(), raising=False)
    settings = _Settings({"battle.smart_battle": True})
    fainted = _mon("a", 50, hp=0)
    assert sts.smart_switch_for_new_enemy(fainted, _mon("e", 50), settings) is None


def test_no_switch_when_smart_battle_is_off(monkeypatch):
    monkeypatch.setattr(sts.services, "db", object(), raising=False)
    settings = _Settings({"battle.smart_battle": False})
    assert sts.smart_switch_for_new_enemy(_mon("a", 50), _mon("e", 50), settings) is None


class _SwitchMain:
    """Just enough of PokemonObject for the switch path."""

    def __init__(self):
        self.individual_id = "a"
        self.level = 50
        self.hp = self.current_hp = 40
        self.max_hp = 100
        self.held_item = "leftovers"
        self.display_name = "Pikachu"

    def update_stats(self, **data):
        # Mirrors the real method: keys the record lacks are left alone.
        for k, v in data.items():
            setattr(self, k, v)

    def reset_bonuses(self):
        pass

    def reset_stats(self):
        self.battle_status = "fighting"

    def to_dict(self):
        return dict(self.__dict__)


class _SwitchDB:
    def __init__(self, outgoing_ok=True, incoming_ok=True):
        self.outgoing_ok, self.incoming_ok = outgoing_ok, incoming_ok
        self.calls = []

    def get_main_pokemon(self):
        return {"individual_id": "a"}

    def regenerate_pokemon_hp(self, individual_id, heal=True):
        return {}

    def update_pokemon_current_hp(self, individual_id, hp, wait_ms=0):
        self.calls.append(("outgoing", individual_id, hp, wait_ms))
        return self.outgoing_ok

    def save_main_pokemon(self, data):
        self.calls.append(("incoming", dict(data)))
        return self.incoming_ok


def _run_switch(monkeypatch, db, settings_extra=None):
    """Force a switch from "a" to "b" (Lv. 48, 30 HP, no held item)."""
    record = {"individual_id": "b", "name": "eevee", "level": 48, "hp": 30,
              "base_stats": {"hp": 55}}
    monkeypatch.setattr(sts.services, "db", db, raising=False)
    monkeypatch.setattr(sts, "_team_ids", lambda s: ["a", "b"])
    monkeypatch.setattr(
        sts, "_load_candidate",
        lambda m, i: (_mon("b", 48, hp=30), dict(record)),
    )
    monkeypatch.setattr(sts, "pick_best", lambda *a, **k: "b")
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: 1.0)

    def _apply_loaded_hp(p, d):
        p.hp = p.current_hp = d.pop("hp")
        p.max_hp = 120

    fake_update = types.ModuleType("Ankimon.functions.update_main_pokemon")
    fake_update._apply_loaded_hp = _apply_loaded_hp
    fake_battle = types.ModuleType("Ankimon.battle_loop")
    fake_battle.events = []
    fake_battle._cancel_main_faint_deferral = lambda: fake_battle.events.append("cancel")
    fake_battle.mark_swap_turn_lost = lambda: fake_battle.events.append("swap_turn")
    fake_battle.outgoing_hp_for_swap = lambda p: p.current_hp
    fake_battle.publish_active_hp = lambda p: fake_battle.events.append("publish")
    monkeypatch.setitem(sys.modules, "Ankimon.functions.update_main_pokemon", fake_update)
    monkeypatch.setitem(sys.modules, "Ankimon.battle_loop", fake_battle)

    settings = _Settings({"battle.smart_battle": True, "battle.team_level_gap": 0,
                          **(settings_extra or {})})
    main = _SwitchMain()
    msg = sts.smart_switch_for_new_enemy(main, _mon("e", 50), settings)
    return main, msg, fake_battle.events


def test_switch_applies_the_new_members_held_item(monkeypatch):
    db = _SwitchDB()
    main, msg, _ = _run_switch(monkeypatch, db)

    assert msg and "Lv. 48" in msg
    # The team record had no held item, so the old Leftovers must not carry over.
    assert main.held_item is None
    assert db.calls[-1][0] == "incoming" and db.calls[-1][1]["held_item"] is None


def test_switch_saves_the_outgoing_hp_before_the_incoming_row(monkeypatch):
    db = _SwitchDB()
    main, msg, events = _run_switch(monkeypatch, db)

    assert msg
    # Outgoing first, with its live HP, and without waiting on a busy DB
    # (this runs automatically on the review path).
    assert db.calls[0] == ("outgoing", "a", 40, 0)
    assert db.calls[1][0] == "incoming" and db.calls[1][1]["individual_id"] == "b"
    assert (main.individual_id, main.current_hp) == ("b", 30)
    assert events == ["cancel", "publish", "swap_turn"]


@pytest.mark.parametrize("outgoing_ok, incoming_ok", [(False, True), (True, False)])
def test_refused_save_leaves_the_active_pokemon_in_place(monkeypatch, outgoing_ok, incoming_ok):
    db = _SwitchDB(outgoing_ok=outgoing_ok, incoming_ok=incoming_ok)
    main, msg, events = _run_switch(monkeypatch, db)

    assert msg is None
    assert (main.individual_id, main.current_hp, main.held_item) == ("a", 40, "leftovers")
    assert events == []
    if not outgoing_ok:
        assert [c[0] for c in db.calls] == ["outgoing"]


def test_heal_on_swap_brings_the_incoming_pokemon_in_at_full_hp(monkeypatch):
    db = _SwitchDB()
    main, msg, _ = _run_switch(monkeypatch, db, {"battle.heal_on_swap": True})

    assert msg
    assert main.current_hp == main.hp == main.max_hp == 120
    assert db.calls[-1][1]["current_hp"] == 120


def _decide(monkeypatch, team, scores, current="g", gap=5):
    """Which member smart_switch_for_new_enemy switches to (None = keep)."""
    mons = {i: _mon(i, lvl) for i, lvl in team}
    chosen = []
    monkeypatch.setattr(sts.services, "db", object(), raising=False)
    monkeypatch.setattr(sts, "_team_ids", lambda s: [i for i, _ in team])
    monkeypatch.setattr(sts, "_load_candidate", lambda m, i: (mons[i], {"level": mons[i].level}))
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: scores[p.individual_id])
    monkeypatch.setattr(sts, "_switch_to", lambda m, i, d, s: chosen.append(i) or d)
    settings = _Settings({"battle.smart_battle": True, "battle.team_level_gap": gap})
    sts.smart_switch_for_new_enemy(mons[current], _mon("e", 40), settings)
    return chosen[0] if chosen else None


def test_a_member_that_cannot_attack_never_sets_the_level_floor(monkeypatch):
    # Splash-only Magikarp Lv10 under Gyarados Lv40 / Pikachu Lv38, gap 5:
    # it must neither be sent out nor bench the members that can fight.
    team = [("g", 40), ("m", 10), ("p", 38)]
    assert _decide(monkeypatch, team, {"g": 1.0, "m": 0.0, "p": 1.1}) is None
    assert _decide(monkeypatch, team, {"g": 1.0, "m": 0.0, "p": 2.0}) == "p"


def test_an_active_member_that_cannot_attack_is_replaced(monkeypatch):
    team = [("m", 10), ("p", 38)]
    assert _decide(monkeypatch, team, {"m": 0.0, "p": 0.5}, current="m") == "p"


def test_no_switch_when_nobody_can_attack(monkeypatch):
    team = [("g", 40), ("m", 10), ("p", 38)]
    assert _decide(monkeypatch, team, {"g": 0.0, "m": 0.0, "p": None}) is None


def test_pick_best_never_returns_a_member_that_cannot_attack(monkeypatch):
    monkeypatch.setattr(sts, "matchup_score", lambda p, e: 0.0)
    cands = [("a", _mon("a", 50)), ("b", _mon("b", 50))]
    assert sts.pick_best(cands, None, current_id="x") is None


# ---------------------------------------------------------------- toggle + XP


@pytest.mark.parametrize("raw, on", [
    (True, True), ("true", True), (1, True), ("1", True),
    (False, False), ("false", False), (0, False), (None, False),
])
def test_smart_battle_toggle_reads_stored_values(raw, on):
    assert sb.smart_battle_enabled(_Settings({"battle.smart_battle": raw})) is on


def test_smart_battle_is_off_by_default():
    assert sb.smart_battle_enabled(_Settings()) is False


@pytest.mark.parametrize("choose, smart, half", [
    (False, False, False),
    (True, False, True),
    (False, True, True),
    (True, True, True),  # not stacked: still just 50%
])
def test_xp_penalty_matches_allow_choosing_moves(choose, smart, half):
    settings = _Settings({
        "controls.allow_to_choose_moves": choose,
        "battle.smart_battle": smart,
    })
    assert sb.reduced_xp(settings) is half


class _RestedNamelessDB(_SwitchDB):
    """Rest is credited, and the re-read row has no stored name."""

    def regenerate_pokemon_hp(self, individual_id, heal=True):
        return {individual_id: 10}

    def get_pokemon(self, individual_id):
        return {"individual_id": individual_id, "name": None, "level": 48, "hp": 40}


def test_credited_rest_keeps_the_backfilled_name(monkeypatch):
    db = _RestedNamelessDB()
    main, msg, _ = _run_switch(monkeypatch, db)

    assert msg
    assert main.name == "eevee"  # _load_candidate's pokedex backfill
    assert main.current_hp == 40  # the rested HP from the re-read row
    assert db.calls[-1][1]["name"] == "eevee"


# ---------------------------------------------------------------- encounter level


class _RowsDB:
    def __init__(self, rows):
        self.rows = rows

    def get_pokemon(self, individual_id):
        return self.rows.get(individual_id)


def _encounter_level(monkeypatch, main, rows, gap=5, smart=True):
    monkeypatch.setattr(sts.services, "db", _RowsDB(rows), raising=False)
    monkeypatch.setattr(sts, "_team_ids", lambda s: [main.individual_id] + list(rows))
    settings = _Settings({"battle.smart_battle": smart, "battle.team_level_gap": gap})
    return sts.encounter_level(main, settings)


def _row(level, hp=50, attacks=("tackle",)):
    return {"level": level, "current_hp": hp, "attacks": list(attacks)}


def test_encounter_is_rolled_for_the_band_when_the_lead_will_be_benched(monkeypatch):
    ace = _mon("ace", 80, attacks=["outrage"])
    rows = {"p": _row(20), "b": _row(21)}
    assert _encounter_level(monkeypatch, ace, rows) == 20


def test_encounter_level_is_the_leads_when_nothing_is_benched(monkeypatch):
    lead = _mon("lead", 22, attacks=["tackle"])
    rows = {"p": _row(20), "b": _row(21)}
    assert _encounter_level(monkeypatch, lead, rows) == 22
    ace = _mon("ace", 80, attacks=["outrage"])
    assert _encounter_level(monkeypatch, ace, rows, gap=0) == 80
    assert _encounter_level(monkeypatch, ace, rows, smart=False) == 80


def test_encounter_level_ignores_members_that_cannot_attack_or_have_fainted(monkeypatch):
    ace = _mon("ace", 40, attacks=["outrage"])
    # A Splash-only Magikarp and a fainted Pikachu must not drag the roll down.
    rows = {"karp": _row(10, attacks=["splash"]), "p": _row(12, hp=0), "g": _row(38)}
    assert _encounter_level(monkeypatch, ace, rows) == 40
