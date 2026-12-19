"""Catch if uncollected must agree in mobile estimates and Resolve All (#1106)."""

import pytest

from test_mobile_sync import (
    _Settings,
    _bash_turns,
    _queue,
    _stub_mobile_host,
    friendship_companion as friendship_companion,
)


@pytest.mark.parametrize(
    "mode,scope,catches",
    [
        (3, None, 1),  # A profile without the new setting uses its current PC.
        (3, "history", 0),
        (3, "collection", 1),
        (3, "unknown", 1),
        (0, "collection", 0),  # Manual mode's mobile fallback still uses history.
        (1, "collection", 2),
        (2, "collection", 0),
    ],
)
def test_mobile_auto_catch_scope(
    friendship_companion, monkeypatch, mode, scope, catches
):
    state = friendship_companion
    _stub_mobile_host()
    db = state.db
    main = state.create(active=True)
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 2)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    settings = _Settings(
        {
            "battle.cards_per_round": 1,
            "battle.automatic_battle": mode,
            "battle.auto_catch_wishlist": [],
        }
    )
    if scope is not None:
        settings.set("battle.auto_catch_scope", scope)

    # Snorlax was released. Its history still counts for encounter unlocks
    # even when only the first of two identical encounters should be caught.
    db.set_user_data("pokedex_caught", [25, 143])
    enemy = main.to_dict()
    enemy.update(
        id=143, name="snorlax", base_experience=7, battle_status="fighting", ev_yield={}
    )
    histories = []

    def encounter(level, tracker, collected_ids, *args):
        histories.append(set(collected_ids))
        return enemy.copy()

    monkeypatch.setattr(state.sync, "_generate_encounter", encounter)
    preview = state.sync.run_mobile_battles(
        db=db,
        settings_obj=settings,
        main_pokemon=main,
        tracker=None,
        trainer_card=None,
        day_cutoff=1,
        commit=False,
    )
    assert preview["catches_count"] == catches
    assert len(preview["defeated"]) == 2 - catches
    assert db.get_all_pokemon_ids() == {25}
    assert db.get_pending_mobile_count() == 2

    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert result["success"], result
    assert result["catches"] == catches
    assert result["xp_gained"] == preview["xp"]
    assert sum(p["id"] == 143 for p in db.get_all_pokemon()) == catches
    assert db.get_pending_mobile_count() == 0
    assert histories == [{25, 143}] * 4
