"""Catch if uncollected must agree in mobile estimates and Resolve All (#1106)."""

import sqlite3
import time
from types import SimpleNamespace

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


@pytest.mark.parametrize(
    "wishlist,catches", [([774], 2), ([10141], 2), ([10140], 0), ([], 0)]
)
def test_a_wishlisted_species_is_caught_in_every_form(
    friendship_companion, monkeypatch, wishlist, catches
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
            "battle.automatic_battle": 2,
            "battle.auto_catch_wishlist": wishlist,
        }
    )
    enemy = main.to_dict()
    enemy.update(
        id=10141,
        name="miniorindigo",
        base_experience=7,
        battle_status="fighting",
        ev_yield={},
    )
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a: enemy.copy())
    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert result["success"], result
    assert result["catches"] == catches


@pytest.mark.parametrize(
    "battle,own,used",
    [
        (2, None, 2),  # Nothing chosen on the page: follow the battle setting.
        (0, None, 0),
        (2, 1, 1),  # Chosen on the page: the battle setting no longer matters.
        (1, 3, 3),
        (2, "1", 2),  # Saved data is untrusted.
        (2, 7, 2),
        (2, True, 2),
        ("broken", None, 3),
    ],
)
def test_the_page_keeps_its_own_auto_battle(friendship_companion, battle, own, used):
    settings = _Settings(
        {"battle.automatic_battle": battle, "mobile.automatic_battle": own}
    )
    assert friendship_companion.sync.mobile_auto_battle(settings) == used
    assert settings.get("battle.automatic_battle") == battle


def test_the_page_keeps_its_own_rare_switch(friendship_companion):
    sync = friendship_companion.sync
    tiers = {f"battle.auto_catch_{kind}": False for kind in sync.RARE_KINDS}
    some = _Settings({**tiers, "battle.auto_catch_ultra": True})
    assert sync.mobile_rare_catches(some) == {"ultra"}
    some.set("mobile.auto_catch_rare", False)
    assert sync.mobile_rare_catches(some) == set()
    some.set("mobile.auto_catch_rare", True)
    assert sync.mobile_rare_catches(some) == {"ultra"}
    assert some.get("battle.auto_catch_ultra") is True

    # On must do something even if every tier is off in Settings.
    none = _Settings(tiers)
    assert sync.mobile_rare_catches(none) == set()
    none.set("mobile.auto_catch_rare", True)
    assert sync.mobile_rare_catches(none) == set(sync.RARE_KINDS)


@pytest.mark.parametrize("own,catches", [(None, 0), (1, 2), (2, 0)])
def test_auto_resolve_uses_the_choice_made_on_the_page(
    friendship_companion, monkeypatch, own, catches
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
            "battle.automatic_battle": 2,
            "battle.auto_catch_wishlist": [],
            "mobile.automatic_battle": own,
        }
    )
    enemy = main.to_dict()
    enemy.update(
        id=143, name="snorlax", base_experience=7, battle_status="fighting", ev_yield={}
    )
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a: enemy.copy())
    preview = state.sync.run_mobile_battles(
        db=db,
        settings_obj=settings,
        main_pokemon=main,
        tracker=None,
        trainer_card=None,
        day_cutoff=1,
        commit=False,
    )
    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert preview["catches_count"] == result["catches"] == catches
    assert settings.get("battle.automatic_battle") == 2


@pytest.mark.parametrize(
    "log,counts,unused",
    [
        # (days ago, grade) in Anki's review log, then the queue.
        ([(1, 1), (2, 3)], {"1": 3, "3": 9}, [2, 4]),
        ([(1, 3), (5, 2)], {"3": 9}, [4]),
        ([(1, 3), (29, 4)], {"3": 9}, [2]),
        ([(1, 3), (31, 4), (40, 2)], {"3": 9}, [2, 4]),  # Not used lately.
        ([(1, 3)], {"2": 1, "3": 9, "4": 0}, [4]),  # Waiting reviews always show.
        ([], {"3": 9}, []),  # Nothing to judge by.
        ([(1, 0)], {"3": 9}, []),  # A manual reschedule is not a grade.
    ],
)
def test_grades_the_player_leaves_out(friendship_companion, log, counts, unused):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE revlog (id INTEGER PRIMARY KEY, ease INTEGER)")
    now = time.time()
    conn.executemany(
        "INSERT INTO revlog VALUES (?, ?)",
        [(int((now - days * 86400) * 1000) + i, g) for i, (days, g) in enumerate(log)],
    )
    db = SimpleNamespace(list=lambda sql, *a: [r[0] for r in conn.execute(sql, a)])
    col = SimpleNamespace(db=db)
    assert friendship_companion.sync.unused_grades(col, counts) == unused


@pytest.mark.parametrize(
    "tier,shiny,rare",
    [
        ("Normal", False, False),
        ("Baby", False, False),
        ("Normal", True, True),
        ("Legendary", False, True),
        ("Paradox, Legendary", False, True),
        ("mythical", False, True),
        (None, False, False),
    ],
)
def test_which_wild_pokemon_get_a_rare_entrance(tier, shiny, rare):
    from Ankimon.functions.encounter_functions import is_rare_encounter

    assert is_rare_encounter(SimpleNamespace(tier=tier, shiny=shiny)) is rare


def test_mobile_cosmetic_auto_catch_disables_on_query_error(
    friendship_companion, monkeypatch
):
    state = friendship_companion
    _stub_mobile_host()
    db = state.db
    main = state.create(active=True)
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 1)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    settings = _Settings(
        {
            "battle.cards_per_round": 1,
            "battle.automatic_battle": 2,
            "battle.auto_catch_wishlist": [],
            "battle.auto_catch_scope": "history",
            "battle.auto_catch_cosmetic_forms": True,
        }
    )

    conn = db._get_connection()
    conn.execute(
        "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
        ("owned-unown-b", db._obfuscate({"id": 201, "special_form": "b"})),
    )
    conn.execute(
        "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
        ("corrupt-history", "{not valid json"),
    )
    conn.commit()

    enemy = main.to_dict()
    enemy.update(
        id=201,
        name="unown",
        special_form="b",
        base_experience=7,
        battle_status="fighting",
        ev_yield={},
    )
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a: enemy.copy())

    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert result["success"], result
    assert result["catches"] == 0
