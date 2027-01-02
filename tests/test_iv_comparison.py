"""Which wild Pokémon count as stronger than what you have, and that Auto-Resolve All
catches them (#1213). ``probe_stronger_catch`` plays the same rule on the desktop."""

from types import SimpleNamespace

import pytest

from test_mobile_sync import (
    _Settings,
    _bash_turns,
    _queue,
    _stub_mobile_host,
    friendship_companion as friendship_companion,
)

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
RATTATA, ALOLAN_RATTATA, RATICATE, PIKACHU = 19, 10091, 20, 25
WORMADAM, TRASH_BURMY = 413, 20002


def _iv(value):
    return dict.fromkeys(STATS, value)


def _wild(pokemon_id, iv):
    return SimpleNamespace(id=pokemon_id, iv=iv)


def _pokemon(main, individual_id, iv, pokemon_id=RATTATA, name="rattata"):
    data = main.to_dict()
    data.update(
        individual_id=individual_id,
        id=pokemon_id,
        name=name,
        shiny=False,
        iv=iv,
        base_experience=7,
        battle_status="fighting",
        ev_yield={},
    )
    return data


@pytest.fixture
def owned(friendship_companion):
    """A save, and a function that puts a Pokémon into it."""
    main = friendship_companion.create(active=True)
    db = friendship_companion.db

    def add(name, iv, pokemon_id=RATTATA):
        assert db.save_pokemon(_pokemon(main, name, iv, pokemon_id))

    return db, add


def _is_stronger(db, pokemon_id, iv):
    from Ankimon.functions.iv_comparison import OwnedIVs

    return OwnedIVs(db).beaten_by(_wild(pokemon_id, iv))


def test_only_a_higher_total_than_the_best_of_the_line_counts(owned):
    db, add = owned
    assert not _is_stronger(db, RATTATA, _iv(31)), "none of the line is owned"
    add("weak", _iv(3))
    add("best", {**_iv(10), "spe": 20}, RATICATE)
    for pokemon_id in (RATTATA, RATICATE, ALOLAN_RATTATA):
        assert _is_stronger(db, pokemon_id, {**_iv(10), "hp": 21})
        assert not _is_stronger(db, pokemon_id, {**_iv(10), "hp": 20}), "a tie"
        assert not _is_stronger(db, pokemon_id, _iv(4))
    db.delete_pokemon("best")
    assert _is_stronger(db, RATTATA, _iv(4)), "the best one was released"


def test_a_stat_that_a_bottle_cap_trained_counts_as_31(owned):
    db, add = owned
    add("mine", _iv(10))
    wild = {**_iv(10), "hp": 31}
    assert _is_stronger(db, RATTATA, wild)
    db.save_pokemon({**db.get_pokemon("mine"), "hyper_trained": ["atk"]})
    assert db.get_pokemon("mine")["iv"] == _iv(10)
    assert not _is_stronger(db, RATTATA, wild), "a tie"
    assert _is_stronger(db, RATTATA, {**wild, "spa": 11})
    db.save_pokemon({**db.get_pokemon("mine"), "hyper_trained": list(STATS)})
    assert not _is_stronger(db, RATTATA, _iv(31))


def test_a_form_belongs_to_the_line_of_its_species(owned):
    db, add = owned
    add("cloak", _iv(5), TRASH_BURMY)
    assert _is_stronger(db, WORMADAM, _iv(6))
    assert not _is_stronger(db, WORMADAM, _iv(5))


@pytest.mark.parametrize("broken", [None, "31", {}, {"hp": 31}, _iv(None), _iv("x")])
def test_broken_ivs_never_count(owned, broken):
    db, add = owned
    add("fine", _iv(1))
    assert not _is_stronger(db, RATTATA, broken)
    add("broken", broken)
    assert _is_stronger(db, RATTATA, _iv(2)), "the fine one is still compared"


def test_a_weaker_catch_never_lowers_the_best_of_a_line(owned):
    from Ankimon.functions.iv_comparison import OwnedIVs

    db, add = owned
    add("best", _iv(20))
    batch = OwnedIVs(db)
    batch.add(_wild(RATICATE, _iv(5)))  # Caught before anything of the line was compared
    assert not batch.beaten_by(_wild(RATTATA, _iv(20)))
    batch.add(_wild(RATTATA, _iv(25)))
    assert not batch.beaten_by(_wild(RATTATA, _iv(25)))
    assert batch.beaten_by(_wild(RATTATA, _iv(26)))


def test_both_settings_are_off_by_default(friendship_companion):
    from Ankimon.pyobj.settings import DEFAULT_CONFIG

    assert DEFAULT_CONFIG["battle.auto_catch_better_iv"] is False
    assert DEFAULT_CONFIG["gui.hud_better_iv"] is False


def _mobile(state, monkeypatch, wild, **settings):
    """Plays ``wild`` with Auto-Resolve All. Returns the preview, the result and the save."""
    _stub_mobile_host()
    db, main = state.db, state.create(active=True)
    db.save_team([{"individual_id": main.individual_id}])
    db.save_pokemon(_pokemon(main, "owned", _iv(10)))
    db.set_user_data("pokedex_caught", [PIKACHU, RATTATA])
    _queue(db, len(wild))
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    settings = _Settings(
        {
            "battle.cards_per_round": 1,
            "battle.auto_catch_wishlist": [],
            "battle.auto_catch_scope": "collection",
            **settings,
        }
    )
    wild = [
        _pokemon(main, f"wild-{i}", _iv(iv), *species)
        for i, (iv, *species) in enumerate(wild)
    ]
    # The preview plays them first.
    encounters = iter([dict(one) for one in wild * 2])
    monkeypatch.setattr(
        state.sync, "_generate_encounter", lambda *args: next(encounters)
    )
    preview = state.sync.run_mobile_battles(
        db=db,
        settings_obj=settings,
        main_pokemon=main,
        tracker=None,
        trainer_card=None,
        day_cutoff=1,
        commit=False,
    )
    assert len(db.get_all_pokemon()) == 2, "a preview saves nothing"
    result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    assert result["success"], result
    assert (result["catches"], result["xp_gained"]) == (
        preview["catches_count"],
        preview["xp"],
    )
    return result["catches"]


@pytest.mark.parametrize(
    "desktop, mobile, on, catches",
    [
        (2, None, True, 2),
        (2, None, False, 0),
        (0, 3, True, 2),
        # Manual shows "Catch new" on the page, so it has to catch like it.
        (0, None, True, 2),
        (0, None, False, 0),
        (2, 1, False, 3),
    ],
)
def test_auto_resolve_all_catches_stronger_ones(
    friendship_companion, monkeypatch, desktop, mobile, on, catches
):
    # The second one beats yours, but not the first one.
    assert catches == _mobile(
        friendship_companion,
        monkeypatch,
        [(20,), (16,), (25,)],
        **{
            "battle.automatic_battle": desktop,
            "mobile.automatic_battle": mobile,
            "battle.auto_catch_better_iv": on,
        },
    )


def test_a_new_evolution_in_the_batch_counts_for_its_line(
    friendship_companion, monkeypatch
):
    # The Raticate is caught because it's new. Only the last Rattata beats it.
    assert 2 == _mobile(
        friendship_companion,
        monkeypatch,
        [(25, RATICATE, "raticate"), (20,), (26,)],
        **{"battle.automatic_battle": 3, "battle.auto_catch_better_iv": True},
    )
