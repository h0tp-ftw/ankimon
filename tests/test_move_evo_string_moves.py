"""Regression tests for stringified move lists in move-evolution paths (#1210)."""

from types import SimpleNamespace

from Ankimon.functions import encounter_functions, evolution_routes, friendship_evolution, pokedex_functions
from Ankimon.functions.move_locks import known_moves, parse_moves


def test_parse_moves_and_known_moves_handle_repr_json_empty_and_malformed():
    assert parse_moves("['Mimic', 'Tackle']") == ["Mimic", "Tackle"]
    assert parse_moves('["Ancient Power", 123, "Rollout"]') == ["Ancient Power", "Rollout"]
    assert parse_moves("[]") == []
    assert parse_moves("charm") == []
    assert parse_moves("[broken") == []
    assert parse_moves(None) == []

    assert known_moves({"attacks": "['Mimic', 'Tackle']"}) == ["Mimic", "Tackle"]
    assert known_moves(SimpleNamespace(attacks='["Dragon Pulse"]')) == ["Dragon Pulse"]
    assert known_moves({"attacks": "charm"}) == []


def test_move_evolution_checks_accept_stringified_lists_and_reject_garbage():
    res = evolution_routes.evolution_routes(
        {
            "individual_id": "mime-jr-1",
            "id": 439,
            "name": "mimejr",
            "level": 20,
            "attacks": "['Mimic', 'Confusion']",
            "friendship": 0,
            "gender": "M",
        },
        now=None,
    )
    mr_mime = [r for r in res["routes"] if r["id"] == 122]
    assert mr_mime and mr_mime[0]["ready"] is True

    res_bad = evolution_routes.evolution_routes(
        {
            "individual_id": "mime-jr-2",
            "id": 439,
            "name": "mimejr",
            "level": 20,
            "attacks": "mimic",
            "friendship": 0,
            "gender": "M",
        },
        now=None,
    )
    mr_mime_bad = [r for r in res_bad["routes"] if r["id"] == 122]
    assert mr_mime_bad and mr_mime_bad[0]["ready"] is False

    readiness = friendship_evolution.evolution_readiness(
        {
            "id": 439,
            "name": "mimejr",
            "level": 20,
            "attacks": "['Mimic']",
            "friendship": 0,
            "gender": "M",
        }
    )
    assert readiness["ready"] is True and readiness["evo_id"] == 122
    from unittest.mock import Mock

    evo_window_bad = Mock()
    assert (
        pokedex_functions.check_evolution_for_pokemon(
            "mime-bad", 439, 20, evo_window_bad, current_attacks="mimic"
        )
        is None
    )
    evo_window_bad.ask_pokemon_evo.assert_not_called()

    evo_window_ok = Mock()
    assert (
        pokedex_functions.check_evolution_for_pokemon(
            "mime-ok", 439, 20, evo_window_ok, current_attacks="['Mimic']"
        )
        == 122
    )
    evo_window_ok.ask_pokemon_evo.assert_called_once_with("mime-ok", 439, 122)


def test_refresh_live_progress_updates_empty_json_list_but_skips_garbage():
    class _Live:
        def __init__(self):
            self.xp = 0
            self.level = 10
            self.ev = {}
            self.friendship = 0
            self.pokemon_defeated = 0
            self.attacks = ["tackle"]
            self.hp = 10
            self.current_hp = 10
            self.max_hp = 20
            self.battle_status = "fighting"

        def invalidate_cp_cache(self):
            pass

        def update_stats(self):
            pass

    live = _Live()
    encounter_functions._refresh_live_progress(live, {"attacks": "charm"}, 0)
    assert live.attacks == ["tackle"]

    encounter_functions._refresh_live_progress(live, {"attacks": "[]"}, 0)
    assert live.attacks == []

    encounter_functions._refresh_live_progress(
        live, {"attacks": "['Mimic', 'Tackle']"}, 0
    )
    assert live.attacks == ["Mimic", "Tackle"]


def test_save_main_pokemon_progress_keeps_defeat_processing_for_string_moves(monkeypatch):
    from contextlib import contextmanager
    from unittest.mock import Mock

    record = {
        "individual_id": "yanma-1",
        "id": 193,
        "name": "yanma",
        "level": 20,
        "xp": 0,
        "ev": {},
        "friendship": 0,
        "pokemon_defeated": 1,
        "attacks": "['Ancient Power', 'Tackle', 'Sonic Boom', 'Detect']",
        "everstone": False,
        "evolution_rejected": False,
        "gender": "M",
        "nature": "Hardy",
    }

    class _FakeDB:
        db_path = "fake.db"

        @contextmanager
        def pokemon_reward_transaction(self, individual_id, expected_db_identity=None):
            yield record

        def _derived_max_hp(self, rec):
            return 40

        def identity_token(self):
            return "tok"

        update_pokemon_attacks = Mock()

    db = _FakeDB()
    evo_check = Mock(return_value=None)
    messages = []

    def _fake_reward(rec, *args, **kwargs):
        rec["level"] = 21
        return ([], [], ["Bug Buzz"])

    import Ankimon.functions.mobile_sync as mobile_sync

    monkeypatch.setattr(mobile_sync, "_calculate_mobile_reward", _fake_reward)
    monkeypatch.setattr(encounter_functions.services, "db", db)
    monkeypatch.setattr(
        encounter_functions.services,
        "logger",
        SimpleNamespace(log=lambda *a, **kw: None, game_log=lambda *a, **kw: None),
    )
    monkeypatch.setattr(encounter_functions, "check_evolution_for_pokemon", evo_check)
    monkeypatch.setattr(
        encounter_functions,
        "check_friendship_evolution_for_pokemon",
        lambda *a, **kw: None,
    )
    monkeypatch.setattr(
        encounter_functions, "find_experience_for_level", lambda *a, **kw: 100
    )
    monkeypatch.setattr(
        encounter_functions, "show_message", lambda msg, *a, **kw: messages.append(msg)
    )
    monkeypatch.setattr(encounter_functions, "keep_rest_clock", lambda *a, **kw: None)
    monkeypatch.setattr(
        encounter_functions, "check_for_badge", lambda *a, **kw: True
    )
    monkeypatch.setattr(
        encounter_functions,
        "translator",
        SimpleNamespace(translate=lambda k, **kw: k),
    )
    monkeypatch.setattr(
        encounter_functions,
        "settings_obj",
        SimpleNamespace(get=lambda *a, **kw: False),
    )
    monkeypatch.setattr(
        encounter_functions, "_refresh_live_progress", lambda *a, **kw: None
    )
    monkeypatch.setattr(encounter_functions, "_in_bulk_resolve", lambda: False)

    main_pokemon = SimpleNamespace(
        individual_id="yanma-1",
        id=193,
        name="yanma",
        nickname="",
        level=20,
        xp=0,
        ev={},
        friendship=0,
        pokemon_defeated=1,
        attacks=["Tackle"],
        everstone=False,
        evolution_rejected=False,
        gender="M",
        nature="Hardy",
        growth_rate="medium-fast",
        hp=40,
        current_hp=40,
        max_hp=40,
        battle_status="fighting",
        update_stats=lambda: None,
    )
    enemy_pokemon = SimpleNamespace(id=1, name="bulbasaur", nickname="", ev_yield={})
    logger = SimpleNamespace(log=lambda *a, **kw: None)

    result = encounter_functions.save_main_pokemon_progress(
        main_pokemon,
        enemy_pokemon,
        50,
        {},
        logger,
        Mock(),
    )
    assert result == 21
    assert main_pokemon.level == 21
    db.update_pokemon_attacks.assert_not_called()
    assert evo_check.called
    assert evo_check.call_args.kwargs["current_attacks"] == [
        "Ancient Power",
        "Tackle",
        "Sonic Boom",
        "Detect",
    ]
    assert "mainpokemon_gained_xp" in messages
