"""Tests for IV comparison cache invalidation and mobile better-IV auto-catch (#1213)."""

import json
import sqlite3
from types import SimpleNamespace

import pytest

from test_mobile_sync import (
    _Settings,
    _bash_turns,
    _queue,
    _stub_mobile_host,
    friendship_companion as friendship_companion,
)


def _iv(value):
    return {stat: value for stat in ("hp", "atk", "def", "spa", "spd", "spe")}


def _rattata(main, individual_id, iv_each, *, pokedex_id=19, name="rattata", shiny=False):
    data = main.to_dict()
    data.update(
        individual_id=individual_id,
        id=pokedex_id,
        name=name,
        shiny=shiny,
        iv=_iv(iv_each),
        base_experience=7,
        battle_status="fighting",
        ev_yield={},
    )
    return data


def test_iv_cache_ignores_review_and_hp_writes_but_tracks_collection_changes(
    friendship_companion, monkeypatch, tmp_path
):
    from Ankimon.functions import iv_comparison

    state = friendship_companion
    db = state.db
    main = state.create(active=True)
    db.save_pokemon(_rattata(main, "rat-1", 10))  # total IV = 60

    calls = 0
    real_get_all = db.get_all_pokemon

    def counting_get_all():
        nonlocal calls
        calls += 1
        return real_get_all()

    monkeypatch.setattr(db, "get_all_pokemon", counting_get_all)
    iv_comparison.clear_iv_comparison_cache()

    assert iv_comparison.is_better_iv_than_owned(
        SimpleNamespace(id=19, iv=_iv(20)), db=db
    ) is True
    assert calls == 1

    # Ordinary card review log and HP writes must not invalidate the cached collection.
    db.record_desktop_processed_review(123456, card_id=99)
    assert db.update_pokemon_current_hp("rat-1", 5) is True
    assert iv_comparison.is_better_iv_than_owned(
        SimpleNamespace(id=19, iv=_iv(20)), db=db
    ) is True
    assert calls == 1

    # Catching a stronger member updates the revision and invalidates the cache.
    db.save_pokemon(_rattata(main, "rat-2", 25))  # total IV = 150
    assert iv_comparison.is_better_iv_than_owned(
        SimpleNamespace(id=19, iv=_iv(20)), db=db
    ) is False
    assert calls == 2

    # Updating IVs from a separate SQLite connection invalidates the cache.
    other = sqlite3.connect(str(db.db_path))
    try:
        rat2 = json.loads(
            other.execute(
                "SELECT data FROM captured_pokemon WHERE individual_id = 'rat-2'"
            ).fetchone()[0]
        )
        rat2["iv"] = _iv(5)  # total IV = 30
        other.execute(
            "UPDATE captured_pokemon SET data = ? WHERE individual_id = 'rat-2'",
            (json.dumps(rat2),),
        )
        other.commit()
    finally:
        other.close()

    assert iv_comparison.is_better_iv_than_owned(
        SimpleNamespace(id=19, iv=_iv(20)), db=db
    ) is True
    assert calls == 3

    # Releasing a Pokémon invalidates the cache.
    assert db.delete_pokemon("rat-1") is True
    assert iv_comparison.is_better_iv_than_owned(
        SimpleNamespace(id=19, iv=_iv(10)), db=db
    ) is True
    assert calls == 4

    # Replacing (trading) a Pokémon invalidates the cache.
    assert db.replace_pokemon(_rattata(main, "rat-3", 28), "rat-2") is True  # total = 168
    assert iv_comparison.is_better_iv_than_owned(
        SimpleNamespace(id=19, iv=_iv(20)), db=db
    ) is False
    assert calls == 5

    # Species evolution (changing id without changing iv) invalidates the cache.
    evolved = _rattata(main, "rat-3", 28, pokedex_id=20, name="raticate")
    db.save_pokemon(evolved)
    assert iv_comparison.get_best_owned_iv_for_line(20, db=db) == 168
    assert calls == 6

    # Uncommitted transactions must not cache rolled-back state.
    conn = db._get_connection()
    conn.execute("BEGIN")
    try:
        conn.execute(
            "DELETE FROM captured_pokemon WHERE individual_id = 'rat-3'"
        )
        assert db.collection_iv_revision() is None
        assert iv_comparison.get_best_owned_iv_for_line(20, db=db) is None
    finally:
        conn.rollback()
    assert iv_comparison.get_best_owned_iv_for_line(20, db=db) == 168

    # Switching database files invalidates via identity_token even if revision is 0.
    other_db_path = tmp_path / "other.db"
    db.switch_database(str(other_db_path))
    assert iv_comparison.get_best_owned_iv_for_line(20, db=db) is None


@pytest.mark.parametrize(
    "desktop_mode,mobile_mode,better_iv,expected_catches",
    [
        # Unset mobile mode inherits desktop mode 2: IV 120 beats owned 60; next IV 100 loses; IV 150 beats 120.
        (2, None, True, 2),
        # Same when better-IV catching is disabled: none caught.
        (2, None, False, 0),
        # Explicit mobile mode 3 with better-IV enabled behaves identically for already-owned line.
        (0, 3, True, 2),
        # Manual mode fallback (0) does not enable better-IV auto-catching (matches desktop).
        (0, None, True, 0),
    ],
)
def test_mobile_auto_resolve_and_preview_apply_better_iv_rule(
    friendship_companion,
    monkeypatch,
    desktop_mode,
    mobile_mode,
    better_iv,
    expected_catches,
):
    from Ankimon.functions import iv_comparison

    state = friendship_companion
    _stub_mobile_host()
    db = state.db
    main = state.create(active=True)
    db.save_team([{"individual_id": main.individual_id}])
    db.save_pokemon(_rattata(main, "owned-rat", 10))  # total IV = 60
    db.set_user_data("pokedex_caught", [25, 19])
    _queue(db, 3)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)

    settings = _Settings(
        {
            "battle.cards_per_round": 1,
            "battle.automatic_battle": desktop_mode,
            "mobile.automatic_battle": mobile_mode,
            "battle.auto_catch_better_iv": better_iv,
            "battle.auto_catch_wishlist": [],
            "battle.auto_catch_scope": "collection",
        }
    )

    # Sequence of wild non-shiny Rattata: total IVs 120, 96, 150.
    sequence = [
        _rattata(main, "w1", 20),  # 120 > 60 -> catch (batch max becomes 120)
        _rattata(main, "w2", 16),  # 96 <= 120 -> defeat
        _rattata(main, "w3", 25),  # 150 > 120 -> catch (batch max becomes 150)
    ]
    encounters = iter(sequence * 2)
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a: next(encounters).copy())

    iv_comparison.clear_iv_comparison_cache()
    preview = state.sync.run_mobile_battles(
        db=db,
        settings_obj=settings,
        main_pokemon=main,
        tracker=None,
        trainer_card=None,
        day_cutoff=1,
        commit=False,
    )
    assert preview["catches_count"] == expected_catches
    assert len(preview["defeated"]) == 3 - expected_catches
    # Preview must not mutate the shared cache or persist catches.
    assert iv_comparison.get_best_owned_iv_for_line(19, db=db) == 60
    assert sum(p["id"] == 19 for p in db.get_all_pokemon()) == 1

    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert result["success"], result
    assert result["catches"] == expected_catches
    assert result["xp_gained"] == preview["xp"]
    assert sum(p["id"] == 19 for p in db.get_all_pokemon()) == 1 + expected_catches


def test_mobile_better_iv_tracks_earlier_uncollected_and_evolution_catches_in_batch(
    friendship_companion, monkeypatch
):
    state = friendship_companion
    _stub_mobile_host()
    db = state.db
    main = state.create(active=True)
    db.save_team([{"individual_id": main.individual_id}])
    db.save_pokemon(_rattata(main, "owned-rat", 10))  # Rattata IV 60
    db.set_user_data("pokedex_caught", [25, 19])
    _queue(db, 3)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)

    settings = _Settings(
        {
            "battle.cards_per_round": 1,
            "battle.automatic_battle": 3,
            "battle.auto_catch_better_iv": True,
            "battle.auto_catch_wishlist": [],
            "battle.auto_catch_scope": "collection",
        }
    )

    sequence = [
        _rattata(main, "w1", 25, pokedex_id=20, name="raticate"),  # uncollected Raticate (150) -> caught; chain max = 150
        _rattata(main, "w2", 20),  # Rattata (120) beats initial 60, loses to batch Raticate 150 -> defeated
        _rattata(main, "w3", 26),  # Rattata (156) beats 150 -> caught
    ]
    encounters = iter(sequence * 2)
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a: next(encounters).copy())

    preview = state.sync.run_mobile_battles(
        db=db,
        settings_obj=settings,
        main_pokemon=main,
        tracker=None,
        trainer_card=None,
        day_cutoff=1,
        commit=False,
    )
    assert preview["catches_count"] == 2
    assert len(preview["defeated"]) == 1

    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert result["success"], result
    assert result["catches"] == 2
    assert result["xp_gained"] == preview["xp"]
