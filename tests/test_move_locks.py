"""Locked moves, and taking back the last automatic change (#1359).

The rules, both save functions and XP Share. The same rules are tested with the
fixtures of the other ways to learn or switch:

* active Pokémon: harness/checks/probe_main_levelup_moveset.py
* mobile replay, Resolve All, waiting offers: test_mobile_move_choices.py
* evolution, Shedinja: test_evolution_item_consumption.py
* switching: test_main_pokemon_switch_preserves_state.py (PC),
  test_reviewer_team_cycle_hp.py (shortcut), test_smart_battle_switch_contract.py
"""

import json
import threading
from unittest.mock import Mock

import pytest

from test_auto_move_replacement import choose  # noqa: F401
from test_xp_share_moves import BULBASAUR, FULL_BULBASAUR_SET, xp_share  # noqa: F401

from Ankimon.functions.move_locks import (
    carry,
    change_moves,
    known_moves,
    last_change,
    locked_move_ids,
    saved_moves,
    set_lock,
    take_back,
)

MOVES = ["tackle", "growl", "vinewhip", "razorleaf"]
AFTER = ["tackle", "sleeppowder", "vinewhip", "razorleaf"]
CHANGE = {"before": MOVES, "after": AFTER}


def _pokemon(**fields):
    return {"individual_id": "p", "id": 1, "name": "bulbasaur", "attacks": MOVES, **fields}


# --- The rules ---------------------------------------------------------------


def test_a_forgotten_move_loses_its_lock_and_only_automatic_changes_are_recorded():
    pokemon = _pokemon(locked_moves=["growl", "tackle"])
    change_moves(pokemon, AFTER)
    assert pokemon == _pokemon(attacks=AFTER, locked_moves=["tackle"])

    pokemon = _pokemon()
    change_moves(pokemon, AFTER, automatic=True)
    assert pokemon == _pokemon(attacks=AFTER, last_auto_moves=CHANGE)
    # The same moves again are no newer change.
    change_moves(pokemon, AFTER)
    assert last_change(pokemon) == (MOVES, AFTER)
    change_moves(pokemon, [*AFTER[:3], "synthesis"])
    assert "last_auto_moves" not in pokemon


def test_a_reward_in_several_steps_is_taken_back_as_one():
    pokemon = _pokemon()
    change_moves(pokemon, AFTER, automatic=True, before=MOVES)
    final = [*AFTER[:3], "synthesis"]
    change_moves(pokemon, final, automatic=True, before=MOVES)
    assert last_change(pokemon) == (MOVES, final)
    # Back at the start, nothing is left to take back.
    change_moves(pokemon, MOVES, automatic=True, before=MOVES)
    assert pokemon == _pokemon()


def test_take_back_restores_the_order_and_locks_what_returns():
    pokemon = _pokemon(
        attacks=AFTER, last_auto_moves=CHANGE, locked_moves=["razorleaf", "sleeppowder"]
    )
    assert take_back(pokemon)
    assert pokemon == _pokemon(locked_moves=["growl", "razorleaf"])
    assert not take_back(pokemon)


@pytest.mark.parametrize(
    "change",
    [
        None,
        "x",
        [],
        {},
        {"before": MOVES},
        {"before": [], "after": AFTER},
        {"before": [1], "after": AFTER},
        {"before": AFTER, "after": AFTER},
        {"before": AFTER, "after": MOVES[:3]},
    ],
)
def test_undo_data_that_does_not_fit_is_ignored(change):
    pokemon = _pokemon(attacks=AFTER, last_auto_moves=change)
    assert last_change(pokemon) is None
    assert not take_back(pokemon) and pokemon["attacks"] == AFTER


def test_locks_compare_display_names_and_ignore_what_is_unreadable():
    pokemon = _pokemon(attacks=json.dumps(["King's Shield", "Quick Attack"]))
    set_lock(pokemon, "kingsshield", True)
    assert locked_move_ids(pokemon) == {"kingsshield"}
    set_lock(pokemon, "King's Shield", False)
    assert pokemon["locked_moves"] == []
    for locks in (None, 3, "tackle", [None], {"tackle": 1}):
        assert locked_move_ids(_pokemon(locked_moves=locks)) == set()
    assert locked_move_ids(_pokemon(attacks=None, locked_moves=["tackle"])) == set()


def test_a_broken_entry_does_not_hide_the_other_moves():
    moves = [MOVES[0], None, MOVES[1], 7, MOVES[2]]
    for attacks in (moves, json.dumps(moves)):
        pokemon = _pokemon(attacks=attacks)
        assert known_moves(pokemon) == MOVES[:3]
        set_lock(pokemon, MOVES[1], True)
        assert locked_move_ids(pokemon) == {MOVES[1]}
        # What changes moves by itself doesn't guess.
        assert saved_moves(pokemon) is None
    for attacks in (None, [], [None], {"a": 1}, "[unreadable"):
        assert known_moves(_pokemon(attacks=attacks)) == []


def test_carry_only_fills_in_what_still_fits():
    stored = _pokemon(
        attacks=AFTER, locked_moves=["razorleaf", "tackle"], last_auto_moves=CHANGE
    )
    assert carry(stored, _pokemon(attacks=AFTER)) == stored
    # Other moves: the lock of a move that is gone goes too, and so does the change.
    other = _pokemon(attacks=["tackle"])
    assert carry(stored, other) == {**other, "locked_moves": ["tackle"]}
    unlocked = _pokemon(attacks=AFTER, locked_moves=[])
    assert carry(stored, unlocked) == {**unlocked, "last_auto_moves": CHANGE}
    assert carry(_pokemon(), other) == other


# --- Choosing ----------------------------------------------------------------


@pytest.mark.parametrize("move", MOVES)
def test_a_locked_move_is_never_replaced(choose, move):
    offers = ["flamethrower", "icebeam", "thunderbolt", "earthquake", "surf"]
    pokemon = dict(name="Bulbasaur", level=50, stats={"atk": 60, "spa": 60})
    assert move not in choose(MOVES, offers, **pokemon)
    chosen = choose(MOVES, offers, locked_moves=[move], **pokemon)
    assert chosen.index(move) == MOVES.index(move)
    assert set(chosen) - {move} <= set(offers)


def test_a_lock_counts_even_with_an_unknown_move_or_an_evolution_move(choose):
    moves = ["Old Custom Move", "splash", "growl", "leer"]
    chosen = choose(moves, ["mimic", "surf"], name="Bonsly", locked_moves=["splash"])
    assert chosen[:2] == moves[:2] and set(chosen[2:]) == {"mimic", "surf"}


def test_a_stale_lock_does_not_favor_an_offered_move(choose):
    moves = ["flamethrower", "icebeam", "thunderbolt", "earthquake"]
    assert choose(moves, ["splash"], locked_moves=["splash"]) == moves


def test_four_locks_skip_the_choice_even_if_it_would_fail(choose, xp_share, monkeypatch):
    broken = Mock(side_effect=ValueError)
    monkeypatch.setattr(xp_share.trainer, "best_moves", broken)
    assert choose(MOVES, ["surf"], locked_moves=MOVES) == MOVES
    broken.assert_not_called()


# --- Saving ------------------------------------------------------------------


@pytest.mark.parametrize("save", ["save_pokemon", "save_main_pokemon"])
def test_a_whole_record_save_and_a_restart_keep_the_locks(xp_share, save):
    db = xp_share.db
    full = _pokemon(attacks=AFTER, locked_moves=["tackle"], last_auto_moves=CHANGE)
    db.save_pokemon(full)
    # What PokemonObject.to_dict() leaves out.
    assert getattr(db, save)(_pokemon(attacks=AFTER, level=7))
    # Unlocking everything is saved too.
    db.save_pokemon(_pokemon(individual_id="unlocked", locked_moves=["tackle"]))
    getattr(db, save)(_pokemon(individual_id="unlocked", locked_moves=[]))
    getattr(db, save)(_pokemon(individual_id="unlocked"))
    # A record from before this feature gets no new fields.
    getattr(db, save)(_pokemon(individual_id="old"))
    getattr(db, save)(_pokemon(individual_id="old", level=7))

    assert db.close()
    reopened = type(db)(Mock(), db_path=db.db_path)
    try:
        assert reopened.get_pokemon("p") == {**full, "level": 7}
        assert reopened.get_pokemon("unlocked")["locked_moves"] == []
        assert reopened.get_pokemon("old") == _pokemon(individual_id="old", level=7)
    finally:
        reopened.close()


def test_a_manual_change_does_not_get_its_undo_data_back_from_the_row(xp_share):
    db = xp_share.db
    db.save_pokemon(_pokemon(attacks=AFTER, last_auto_moves=CHANGE))
    for moves in ([*AFTER[:3], "synthesis"], AFTER):
        pokemon = db.get_pokemon("p")
        change_moves(pokemon, moves)
        db.save_pokemon(pokemon)
        assert db.get_pokemon("p") == _pokemon(attacks=moves)


def test_a_save_waits_for_a_lock_that_another_connection_is_writing(xp_share):
    db = xp_share.db
    db.save_pokemon(_pokemon())
    stale = db.get_pokemon("p")
    writing, done = threading.Event(), []

    def lock():
        other = type(db)(Mock(), db_path=db.db_path)
        try:
            with other.pokemon_reward_transaction("p") as saved:
                set_lock(saved, "growl", True)
                writing.set()
                # The save below has to wait here instead of reading the old row.
                threading.Event().wait(0.2)
            done.append(True)
        finally:
            other.close()

    thread = threading.Thread(target=lock)
    thread.start()
    assert writing.wait(5)
    db.save_main_pokemon(stale)
    thread.join(5)
    assert done and db.get_pokemon("p")["locked_moves"] == ["growl"]


def test_an_old_file_imported_over_a_locked_pokemon_passes_its_read_back(xp_share, tmp_path):
    from Ankimon.pyobj.legacy_migration import LegacyMigration

    db = xp_share.db
    pokemon = _pokemon(individual_id="0b6f8b52-6f0c-4d6f-9a4b-3a9a3f1f7e01", level=5)
    db.save_pokemon({**pokemon, "locked_moves": ["growl"]})
    paths = {"mypokemon": tmp_path / "mypokemon.json", "mainpokemon": tmp_path / "main.json"}
    for path in paths.values():
        path.write_text(json.dumps([pokemon]))
    stats = LegacyMigration(db, paths).run()
    assert not stats.get("errors") and not stats.get("integrity_issues"), stats
    assert db.get_main_pokemon()["locked_moves"] == ["growl"]


# --- XP Share ----------------------------------------------------------------


@pytest.fixture
def holder(xp_share):
    """A level 14 Bulbasaur that is offered two powders at level 15."""
    s = xp_share
    s.settings["battle.auto_move_replacement"] = True
    s.save("active", BULBASAUR, 50, ["solarbeam"])
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])

    def level_up(moves=FULL_BULBASAUR_SET, **fields):
        s.save("holder", {**BULBASAUR, **fields}, 14, moves)
        s.grant(s.xp_to_reach(BULBASAUR, 14, 15))
        saved = s.db.get_pokemon("holder")
        assert saved["level"] == 15
        return saved

    s.level_up = level_up
    return s


def test_xp_share_keeps_a_locked_move_and_the_change_can_be_taken_back(holder):
    s = holder
    unlocked = s.level_up()
    assert "growl" not in unlocked["attacks"]
    assert last_change(unlocked) == (FULL_BULBASAUR_SET, unlocked["attacks"])
    assert "locked_moves" not in unlocked  # A move learned automatically isn't locked.

    # The next automatic choice may not undo what the player took back.
    with s.db.pokemon_reward_transaction("holder") as saved:
        assert take_back(saved)
        saved["level"], saved["xp"] = 14, 0
    returned = set(FULL_BULBASAUR_SET) - set(unlocked["attacks"])
    s.grant(s.xp_to_reach(BULBASAUR, 14, 15))
    saved = s.db.get_pokemon("holder")
    assert saved["level"] == 15 and returned <= set(saved["attacks"])
    assert saved["attacks"] != FULL_BULBASAUR_SET
    assert saved["locked_moves"] == sorted(returned)
    s.ui.choose_moveset.assert_not_called()


def test_xp_share_leaves_four_locked_moves_alone(holder):
    saved = holder.level_up(locked_moves=sorted(FULL_BULBASAUR_SET))
    assert saved["attacks"] == FULL_BULBASAUR_SET
    assert "last_auto_moves" not in saved
    holder.ui.choose_moveset.assert_not_called()


def test_with_the_setting_off_only_the_players_answer_changes_anything(holder):
    s = holder
    s.settings["battle.auto_move_replacement"] = False
    plain = s.level_up()
    s.ui.choose_moveset.assert_called_once()
    assert plain["attacks"] == FULL_BULBASAUR_SET
    filled = s.level_up(FULL_BULBASAUR_SET[:2])
    assert filled["attacks"] == ["tackle", "growl", "poisonpowder", "sleeppowder"]
    for saved in (plain, filled):
        assert not {"locked_moves", "last_auto_moves"} & set(saved)

    # The player may give up a locked move. The answer locks nothing by itself.
    s.ui.choose_moveset.return_value = ["tackle", "vinewhip", "razorleaf", "sleeppowder"]
    old = {"before": ["leer"], "after": FULL_BULBASAUR_SET}
    saved = s.level_up(locked_moves=["growl", "tackle"], last_auto_moves=old)
    assert saved["attacks"] == ["tackle", "sleeppowder", "vinewhip", "razorleaf"]
    assert saved["locked_moves"] == ["tackle"]
    assert "last_auto_moves" not in saved
