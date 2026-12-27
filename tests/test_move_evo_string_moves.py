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
