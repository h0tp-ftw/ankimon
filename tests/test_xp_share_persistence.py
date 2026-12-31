"""XP Share move prompts must not overwrite changes committed while they are open."""

import importlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from test_xp_share_moves import (
    BULBASAUR,
    CHARMANDER,
    FULL_BULBASAUR_SET,
    xp_share,
)


CHOICE = ["tackle", "vinewhip", "poisonpowder", "sleeppowder"]
CHOSEN_SLOTS = ["tackle", "poisonpowder", "vinewhip", "sleeppowder"]


def _persisted(s, individual_id="holder", db_path=None):
    """Read from another SQLite connection, proving changes are committed."""
    with sqlite3.connect(db_path or s.db.db_path) as connection:
        row = connection.execute(
            "SELECT data FROM captured_pokemon WHERE individual_id = ?",
            (individual_id,),
        ).fetchone()
    return s.db._deobfuscate(row[0]) if row else None


def _full_holder(s, monkeypatch):
    s.save("active", BULBASAUR, 50, ["solarbeam"])
    s.save("holder", BULBASAUR, 14, FULL_BULBASAUR_SET)
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)
    monkeypatch.setattr(
        s.trainer, "check_evolution_for_pokemon", lambda *args, **kwargs: None
    )


def _commit_mobile_reward(s):
    """Use the production mobile reward writer on its own database thread."""
    mobile = importlib.import_module("Ankimon.functions.mobile_sync")

    def award():
        before = s.db.get_pokemon("holder")
        mobile._attribute_xp_and_evs_to_companion(
            "holder",
            s.xp_to_reach(BULBASAUR, before["level"], 17),
            {"atk": 2},
            s.settings,
            battles_fought=3,
            db=s.db,
            logger=s.logger,
            xp_share=True,
        )
        latest = s.db.get_pokemon("holder")
        latest.update(
            nickname="Phone renamed me", held_item="leftovers", custom_note="keep me"
        )
        assert s.db.save_pokemon(latest)
        return latest

    # Completion happens before the presenter returns, reproducing a worker
    # finishing while the modal event loop still owns the old desktop snapshot.
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(award).result(timeout=10)


@pytest.mark.parametrize("outcome", ["cancel", "accept", "exception"])
def test_prompt_preserves_a_committed_mobile_reward(xp_share, monkeypatch, outcome):
    s = xp_share
    _full_holder(s, monkeypatch)
    seen = {}

    def answer(*args):
        seen["at_prompt"] = _persisted(s)
        seen["mobile"] = _commit_mobile_reward(s)
        seen["after_mobile"] = _persisted(s)
        if outcome == "exception":
            raise RuntimeError("dialog closed after the mobile worker finished")
        return CHOICE if outcome == "accept" else None

    s.ui.choose_moveset.side_effect = answer

    s.grant(s.xp_to_reach(BULBASAUR, 14, 15))

    # The desktop XP and friendship are durable before any modal input.
    assert seen["at_prompt"]["level"] == 15
    assert seen["at_prompt"]["xp"] == 1
    assert seen["at_prompt"]["friendship"] == 71
    assert seen["after_mobile"] == seen["mobile"]
    assert seen["mobile"]["level"] == 17
    assert seen["mobile"]["friendship"] == 72
    assert seen["mobile"]["pokemon_defeated"] == 3
    expected = dict(seen["mobile"])
    expected["attacks"] = CHOSEN_SLOTS if outcome == "accept" else FULL_BULBASAUR_SET
    assert _persisted(s) == expected
    s.ui.choose_moveset.assert_called_once()


@pytest.mark.parametrize("outcome", ["cancel", "accept", "exception"])
def test_autofilled_moves_survive_prompt_and_newer_rewards(
    xp_share, monkeypatch, outcome
):
    s = xp_share
    _full_holder(s, monkeypatch)
    original = ["tackle", "growl", "vinewhip"]
    s.save("holder", BULBASAUR, 14, original)
    seen = {}

    def answer(display_name, attacks, candidates):
        seen["offered"] = (list(attacks), list(candidates))
        seen["mobile"] = _commit_mobile_reward(s)
        if outcome == "exception":
            raise RuntimeError("dialog failed after automatic learning")
        return CHOICE if outcome == "accept" else None

    s.ui.choose_moveset.side_effect = answer

    s.grant(s.xp_to_reach(BULBASAUR, 14, 15))

    autofilled = original + ["poisonpowder"]
    assert seen["offered"] == (autofilled, ["sleeppowder"])
    expected = dict(seen["mobile"])
    expected["attacks"] = (
        ["tackle", "sleeppowder", "vinewhip", "poisonpowder"]
        if outcome == "accept"
        else autofilled
    )
    assert _persisted(s) == expected
    assert expected["level"] == 17
    assert expected["friendship"] == 72
    s.ui.choose_moveset.assert_called_once()


@pytest.mark.parametrize(
    "change",
    [
        {"attacks": ["tackle", "growl", "leechseed", "razorleaf"]},
        {"id": 2, "name": "ivysaur"},
        {"attacks": "damaged moves written by another editor"},
        {"attacks": None},
    ],
    ids=["changed-moves", "evolved-species", "corrupt-moves", "missing-moves"],
)
def test_stale_move_answer_keeps_the_newer_record(xp_share, monkeypatch, change):
    s = xp_share
    _full_holder(s, monkeypatch)
    seen = {}

    def answer(*args):
        latest = s.db.get_pokemon("holder")
        latest.update(change)
        latest.update(level=19, xp=47, nickname="Another editor")
        assert s.db.save_pokemon(latest)
        seen["updated"] = latest
        return CHOICE

    s.ui.choose_moveset.side_effect = answer

    s.grant(s.xp_to_reach(BULBASAUR, 14, 15))

    assert _persisted(s) == seen["updated"]
    s.ui.choose_moveset.assert_called_once()


@pytest.mark.parametrize("outcome", ["cancel", "accept", "exception"])
def test_prompt_cannot_resurrect_a_deleted_recipient(xp_share, monkeypatch, outcome):
    s = xp_share
    _full_holder(s, monkeypatch)
    deleted = []

    def answer(*args):
        deleted.append(s.db.delete_pokemon("holder"))
        if outcome == "exception":
            raise RuntimeError("recipient was released while the dialog was open")
        return CHOICE if outcome == "accept" else None

    s.ui.choose_moveset.side_effect = answer

    s.grant(s.xp_to_reach(BULBASAUR, 14, 15))

    assert deleted == [True]
    assert _persisted(s) is None


def test_oras_keeps_distributing_after_recipient_disappears(xp_share, monkeypatch):
    s = xp_share
    _full_holder(s, monkeypatch)
    active = _persisted(s, "active")
    s.save("mate", CHARMANDER, 3, ["scratch"])
    s.db.save_team(
        [
            {"individual_id": "active"},
            {"individual_id": "holder"},
            {"individual_id": "mate"},
        ]
    )

    def answer(*args):
        s.db.delete_pokemon("holder")
        return CHOICE

    s.ui.choose_moveset.side_effect = answer

    award = s.xp_to_reach(BULBASAUR, 14, 15)
    assert s.grant(award, mode="oras") == award

    assert _persisted(s) is None
    assert _persisted(s, "active") == active
    mate = _persisted(s, "mate")
    assert mate["level"] > 3
    assert mate["friendship"] == 71
    assert "ember" in mate["attacks"]


@pytest.mark.parametrize("mode", ["classic", "oras"])
@pytest.mark.parametrize("switch_kind", ["manager-replaced", "same-manager"])
def test_save_switch_during_prompt_does_not_modify_destination(
    xp_share, monkeypatch, mode, switch_kind
):
    s = xp_share
    _full_holder(s, monkeypatch)
    s.save("mate", CHARMANDER, 3, ["scratch"])
    s.db.save_team(
        [
            {"individual_id": "active"},
            {"individual_id": "holder"},
            {"individual_id": "mate"},
        ]
    )
    original_path = s.db.db_path
    destination_path = original_path.with_name("other-save.db")
    destination = type(s.db)(s.logger, db_path=destination_path)
    target = dict(s.db.get_pokemon("holder"), level=30, xp=99, nickname="Other save")
    mate = dict(s.db.get_pokemon("mate"), level=40, xp=321, nickname="Other teammate")
    assert destination.save_pokemon(target)
    assert destination.save_pokemon(mate)
    checks = []
    switched = []
    monkeypatch.setattr(
        s.trainer,
        "check_evolution_for_pokemon",
        lambda *args, **kwargs: checks.append(args),
    )

    def answer(*args):
        if switch_kind == "manager-replaced":
            s.trainer.services.db = destination
        else:
            assert s.db.switch_database(destination_path.name)
        switched.append(True)
        return CHOICE

    s.ui.choose_moveset.side_effect = answer

    try:
        s.grant(s.xp_to_reach(BULBASAUR, 14, 15), mode=mode)

        assert switched == [True]
        assert _persisted(s, db_path=destination_path) == target
        assert _persisted(s, "mate", destination_path) == mate
        assert checks == []
        original = _persisted(s, db_path=original_path)
        assert original["level"] == 15
        assert original["friendship"] == 71
        assert original["attacks"] == FULL_BULBASAUR_SET
    finally:
        destination.close()


def test_evolution_reads_latest_reward_and_committed_move_choice(xp_share, monkeypatch):
    s = xp_share
    _full_holder(s, monkeypatch)
    checks = []
    seen = {}

    def answer(*args):
        seen["mobile"] = _commit_mobile_reward(s)
        return CHOICE

    def check(individual_id, species_id, level, window, *args, **kwargs):
        checks.append(
            (species_id, level, kwargs["current_attacks"], _persisted(s, individual_id))
        )
        return None

    s.ui.choose_moveset.side_effect = answer
    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", check)

    s.grant(s.xp_to_reach(BULBASAUR, 14, 15))

    expected = dict(seen["mobile"], attacks=CHOSEN_SLOTS)
    assert checks == [(1, 17, CHOSEN_SLOTS, expected)]
    assert _persisted(s) == expected


@pytest.mark.parametrize("mode", ["classic", "oras"])
def test_active_pokemon_rewards_are_saved_before_xp_share_move_prompt(
    xp_share, monkeypatch, mode
):
    """Issue #1340: active XP, EVs, and defeats must be committed before the modal."""
    s = xp_share
    encounter = importlib.import_module("Ankimon.functions.encounter_functions")
    pokemon_obj_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")
    from unittest.mock import Mock

    active_record = s.save("active", CHARMANDER, 20, ["scratch"])
    active_record.update(
        {
            "type": ["Fire"],
            "shiny": False,
            "ability": "Blaze",
            "captured_date": "2026-01-01 00:00:00",
            "tier": "Starter",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "base_stats": {
                "hp": 39,
                "atk": 52,
                "def": 43,
                "spa": 60,
                "spd": 50,
                "spe": 65,
            },
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "nature": "Hardy",
            "stats": {
                "hp": 50,
                "atk": 30,
                "def": 25,
                "spa": 30,
                "spd": 25,
                "spe": 35,
            },
            "current_hp": 50,
            "pokemon_defeated": 2,
        }
    )
    assert s.db.save_pokemon(active_record)
    s.save("holder", BULBASAUR, 14, FULL_BULBASAUR_SET)
    team = [{"individual_id": "active"}, {"individual_id": "holder"}]
    if mode == "oras":
        s.save("mate", CHARMANDER, 3, ["scratch"])
        team.append({"individual_id": "mate"})
    s.db.save_team(team)

    # Calculate enemy base_experience so the holder receives enough XP to reach 15.
    holder_needed = s.xp_to_reach(BULBASAUR, 14, 15)
    # In classic mode, kill_pokemon halves exp for the holder.
    raw_exp = holder_needed * 2 if mode == "classic" else holder_needed

    s.settings["trainer.xp_share_mode"] = mode
    s.settings["trainer.xp_share"] = "holder"
    s.settings["controls.allow_to_choose_moves"] = False
    s.settings["battle.smart_battle"] = False
    s.settings["misc.remove_level_cap"] = False
    s.settings["gui.pop_up_dialog_message_on_defeat"] = False

    main = pokemon_obj_mod.PokemonObject(**dict(active_record, max_hp=50))
    main.hp = main.current_hp = 50
    enemy = pokemon_obj_mod.PokemonObject(
        id=16,
        name="pidgey",
        level=20,
        base_experience=100,
        type=["Normal", "Flying"],
        shiny=False,
        ability="Keen Eye",
        captured_date=None,
        tier="Normal",
        gender="M",
        growth_rate="medium-slow",
        individual_id="enemy",
        ev_yield={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 2},
    )
    s.trainer.services.main_pokemon = main
    monkeypatch.setattr(encounter, "settings_obj", s.settings)
    monkeypatch.setattr(encounter, "ankimon_tracker_obj", Mock())
    translator = Mock()
    translator.translate.side_effect = lambda key, **kwargs: key
    monkeypatch.setattr(encounter, "translator", translator)
    monkeypatch.setattr(encounter, "calc_experience", lambda *args: raw_exp)
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)

    evo_calls = []

    def fake_evo(individual_id, species_id, level, window, *args, **kwargs):
        evo_calls.append(
            (
                individual_id,
                species_id,
                level,
                list(kwargs.get("current_attacks") or []),
            )
        )
        return None

    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", fake_evo)
    monkeypatch.setattr(encounter, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )
    monkeypatch.setattr(
        encounter, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )

    seen = {}

    def on_move_prompt(display_name, attacks, candidates):
        seen["active_at_prompt"] = _persisted(s, "active")
        seen["holder_at_prompt"] = _persisted(s, "holder")
        if mode == "oras":
            seen["mate_at_prompt"] = _persisted(s, "mate")
        return CHOICE

    s.ui.choose_moveset.side_effect = on_move_prompt

    encounter.kill_pokemon(
        main_pokemon=main,
        enemy_pokemon=enemy,
        evo_window=Mock(),
        logger=s.logger,
        achievements={},
        trainer_card=None,
    )

    # Assert active Pokémon's rewards were already persisted when the modal opened.
    active_at_prompt = seen["active_at_prompt"]
    assert active_at_prompt["pokemon_defeated"] == 3
    assert active_at_prompt["ev"]["spe"] == 2
    assert (
        active_at_prompt["level"] > active_record["level"]
        or active_at_prompt["xp"] > active_record["xp"]
    )
    # In ORAS mode, other teammates are also committed before the first dialog.
    if mode == "oras":
        assert seen["mate_at_prompt"]["level"] > 3
    # The holder's move prompt and evolution check both ran exactly once.
    s.ui.choose_moveset.assert_called_once()
    assert _persisted(s, "holder")["attacks"] == CHOSEN_SLOTS
    expected_evo = [("holder", 1, 15, CHOSEN_SLOTS)]
    if mode == "oras":
        expected_evo.append(("mate", 4, 9, ["scratch", "ember", "smokescreen"]))
    assert evo_calls == expected_evo
    # Final persisted active reward matches the snapshot taken at prompt time.
    final_active = _persisted(s, "active")
    assert final_active["pokemon_defeated"] == 3
    assert final_active["ev"]["spe"] == 2
    assert final_active["xp"] == active_at_prompt["xp"]
    assert final_active["level"] == active_at_prompt["level"]


def test_deferred_prompt_runs_even_if_xp_share_raises_after_commit(
    xp_share, monkeypatch
):
    """If XP Share raises after queuing a prompt, active saves first and prompt runs."""
    encounter = importlib.import_module("Ankimon.functions.encounter_functions")
    pokemon_obj_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")
    from unittest.mock import Mock

    s = xp_share
    active_record = s.save("active", CHARMANDER, 20, ["scratch"])
    active_record.update(
        {
            "type": ["Fire"],
            "shiny": False,
            "ability": "Blaze",
            "captured_date": "2026-01-01 00:00:00",
            "tier": "Starter",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "base_stats": {
                "hp": 39,
                "atk": 52,
                "def": 43,
                "spa": 60,
                "spd": 50,
                "spe": 65,
            },
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "nature": "Hardy",
            "stats": {
                "hp": 50,
                "atk": 30,
                "def": 25,
                "spa": 30,
                "spd": 25,
                "spe": 35,
            },
            "current_hp": 50,
            "pokemon_defeated": 0,
        }
    )
    assert s.db.save_pokemon(active_record)
    s.save("holder", BULBASAUR, 14, FULL_BULBASAUR_SET)
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])
    holder_needed = s.xp_to_reach(BULBASAUR, 14, 15)
    s.settings["trainer.xp_share_mode"] = "classic"
    s.settings["trainer.xp_share"] = "holder"
    s.settings["controls.allow_to_choose_moves"] = False
    s.settings["battle.smart_battle"] = False
    s.settings["misc.remove_level_cap"] = False
    s.settings["gui.pop_up_dialog_message_on_defeat"] = False

    main = pokemon_obj_mod.PokemonObject(**dict(active_record, max_hp=50))
    main.hp = main.current_hp = 50
    enemy = pokemon_obj_mod.PokemonObject(
        id=16,
        name="pidgey",
        level=20,
        base_experience=100,
        type=["Normal", "Flying"],
        shiny=False,
        ability="Keen Eye",
        captured_date=None,
        tier="Normal",
        gender="M",
        growth_rate="medium-slow",
        individual_id="enemy",
        ev_yield={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 1},
    )
    s.trainer.services.main_pokemon = main
    monkeypatch.setattr(encounter, "settings_obj", s.settings)
    monkeypatch.setattr(encounter, "ankimon_tracker_obj", Mock())
    translator = Mock()
    translator.translate.side_effect = lambda key, **kwargs: key
    monkeypatch.setattr(encounter, "translator", translator)
    monkeypatch.setattr(encounter, "calc_experience", lambda *args: holder_needed * 2)
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)
    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(encounter, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )
    monkeypatch.setattr(
        encounter, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )

    actual_share = encounter.xp_share_gain_exp

    def failing_share(*args, **kwargs):
        actual_share(*args, **kwargs)
        raise RuntimeError("boom after commit")

    monkeypatch.setattr(encounter, "xp_share_gain_exp", failing_share)
    seen = {}

    def on_move_prompt(*args):
        seen["active_at_prompt"] = _persisted(s, "active")
        return CHOICE

    s.ui.choose_moveset.side_effect = on_move_prompt

    encounter.kill_pokemon(
        main_pokemon=main,
        enemy_pokemon=enemy,
        evo_window=Mock(),
        logger=s.logger,
        achievements={},
        trainer_card=None,
    )

    assert seen["active_at_prompt"]["pokemon_defeated"] == 1
    assert seen["active_at_prompt"]["ev"]["spe"] == 1
    assert _persisted(s, "holder")["attacks"] == CHOSEN_SLOTS
    s.ui.choose_moveset.assert_called_once()


def test_direct_grant_xp_to_pokemon_runs_prompts_synchronously(xp_share, monkeypatch):
    """Direct callers of _grant_xp_to_pokemon keep the default synchronous flow."""
    from unittest.mock import Mock

    s = xp_share
    _full_holder(s, monkeypatch)
    events = []

    def answer(*args):
        events.append("move_prompt")
        return CHOICE

    def evo_check(individual_id, *args, **kwargs):
        events.append(
            ("evo_check", individual_id, list(kwargs.get("current_attacks") or []))
        )
        return None

    s.ui.choose_moveset.side_effect = answer
    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", evo_check)

    ok = s.trainer._grant_xp_to_pokemon(
        s.logger,
        s.settings,
        Mock(),
        "holder",
        s.xp_to_reach(BULBASAUR, 14, 15),
    )

    assert ok is True
    assert events == ["move_prompt", ("evo_check", "holder", CHOSEN_SLOTS)]
    assert _persisted(s, "holder")["attacks"] == CHOSEN_SLOTS


@pytest.mark.parametrize("levels_gained", [False, True], ids=["no-levelup", "levelup"])
@pytest.mark.parametrize("mutation", ["deleted", "replaced", "everstone"])
def test_deferred_prompt_refreshes_recipient_after_active_save(
    xp_share, monkeypatch, levels_gained, mutation
):
    """Deferred prompts must not use a stale recipient snapshot after active save."""
    from unittest.mock import Mock

    encounter = importlib.import_module("Ankimon.functions.encounter_functions")
    pokemon_obj_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")

    s = xp_share
    active_record = s.save("active", CHARMANDER, 20, ["scratch"])
    active_record.update(
        {
            "type": ["Fire"],
            "shiny": False,
            "ability": "Blaze",
            "captured_date": "2026-01-01 00:00:00",
            "tier": "Starter",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "base_stats": {
                "hp": 39,
                "atk": 52,
                "def": 43,
                "spa": 60,
                "spd": 50,
                "spe": 65,
            },
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "nature": "Hardy",
            "stats": {
                "hp": 50,
                "atk": 30,
                "def": 25,
                "spa": 30,
                "spd": 25,
                "spe": 35,
            },
            "current_hp": 50,
            "pokemon_defeated": 0,
        }
    )
    assert s.db.save_pokemon(active_record)
    s.save("holder", BULBASAUR, 14, FULL_BULBASAUR_SET)
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])

    holder_needed = s.xp_to_reach(BULBASAUR, 14, 15)
    raw_exp = holder_needed * 2 if levels_gained else max(2, holder_needed - 2)
    s.settings["trainer.xp_share_mode"] = "classic"
    s.settings["trainer.xp_share"] = "holder"
    s.settings["controls.allow_to_choose_moves"] = False
    s.settings["battle.smart_battle"] = False
    s.settings["misc.remove_level_cap"] = False
    s.settings["gui.pop_up_dialog_message_on_defeat"] = False

    main = pokemon_obj_mod.PokemonObject(**dict(active_record, max_hp=50))
    main.hp = main.current_hp = 50
    enemy = pokemon_obj_mod.PokemonObject(
        id=16,
        name="pidgey",
        level=20,
        base_experience=100,
        type=["Normal", "Flying"],
        shiny=False,
        ability="Keen Eye",
        captured_date=None,
        tier="Normal",
        gender="M",
        growth_rate="medium-slow",
        individual_id="enemy",
        ev_yield={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 1},
    )
    s.trainer.services.main_pokemon = main
    monkeypatch.setattr(encounter, "settings_obj", s.settings)
    monkeypatch.setattr(encounter, "ankimon_tracker_obj", Mock())
    translator = Mock()
    translator.translate.side_effect = lambda key, **kwargs: key
    monkeypatch.setattr(encounter, "translator", translator)
    monkeypatch.setattr(encounter, "calc_experience", lambda *args: raw_exp)
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)
    monkeypatch.setattr(encounter, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(
        encounter, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )

    evo_calls = []
    friendship_evo_calls = []

    def fake_evo(
        individual_id, species_id, level, window, everstone, rejected, *args, **kwargs
    ):
        evo_calls.append(
            (everstone, rejected, list(kwargs.get("current_attacks") or []))
        )
        return None

    def fake_friendship_evo(
        individual_id, species_id, window, everstone, friendship, rejected, **kwargs
    ):
        friendship_evo_calls.append((everstone, rejected))
        return None

    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", fake_evo)
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", fake_friendship_evo
    )

    refreshed_attacks = ["tackle", "growl", "leechseed", "razorleaf"]
    real_save_main = encounter.save_main_pokemon_progress

    def save_main_with_mutation(*args, **kwargs):
        level = real_save_main(*args, **kwargs)
        if mutation == "deleted":
            assert s.db.delete_pokemon("holder")
        elif mutation == "replaced":
            replacement = s.db.get_pokemon("holder")
            replacement.update(id=4, name="charmander", attacks=["scratch"])
            assert s.db.save_pokemon(replacement)
        elif mutation == "everstone":
            latest = s.db.get_pokemon("holder")
            latest.update(
                everstone=True,
                evolution_rejected=True,
                attacks=list(refreshed_attacks),
            )
            assert s.db.save_pokemon(latest)
        return level

    monkeypatch.setattr(
        encounter, "save_main_pokemon_progress", save_main_with_mutation
    )

    offered_attacks = []

    def on_move_prompt(display_name, attacks, candidates):
        offered_attacks.append(list(attacks))
        return None

    s.ui.choose_moveset.side_effect = on_move_prompt

    encounter.kill_pokemon(
        main_pokemon=main,
        enemy_pokemon=enemy,
        evo_window=Mock(),
        logger=s.logger,
        achievements={},
        trainer_card=None,
    )

    if mutation in ("deleted", "replaced"):
        s.ui.choose_moveset.assert_not_called()
        assert evo_calls == []
        assert friendship_evo_calls == []
    else:
        assert evo_calls == [(True, True, refreshed_attacks)]
        assert friendship_evo_calls == [(True, True)]
        if levels_gained:
            assert offered_attacks == [refreshed_attacks]
        else:
            s.ui.choose_moveset.assert_not_called()


def test_sync_grant_xp_to_pokemon_avoids_extra_get_pokemon_read(xp_share, monkeypatch):
    """Synchronous _grant_xp_to_pokemon does not add a pre-check DB read."""
    from unittest.mock import Mock

    s = xp_share
    _full_holder(s, monkeypatch)
    reads = []
    real_get = s.db.get_pokemon

    def counting_get(individual_id):
        reads.append(individual_id)
        return real_get(individual_id)

    monkeypatch.setattr(s.db, "get_pokemon", counting_get)
    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )

    ok = s.trainer._grant_xp_to_pokemon(
        s.logger,
        s.settings,
        Mock(),
        "holder",
        max(1, s.xp_to_reach(BULBASAUR, 14, 15) - 1),
    )

    assert ok is True
    assert reads == []


@pytest.mark.parametrize("second_defeat_levels_holder", [False, True])
def test_xp_share_prompts_stay_deferred_while_active_save_is_locked(
    xp_share, monkeypatch, second_defeat_levels_holder
):
    """Prompts stay queued until save_main_pokemon_progress commits after a lock error."""
    from unittest.mock import Mock

    encounter = importlib.import_module("Ankimon.functions.encounter_functions")
    pokemon_obj_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")

    s = xp_share
    active_record = s.save("active", CHARMANDER, 20, ["scratch"])
    active_record.update(
        {
            "type": ["Fire"],
            "shiny": False,
            "ability": "Blaze",
            "captured_date": "2026-01-01 00:00:00",
            "tier": "Starter",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "base_stats": {
                "hp": 39,
                "atk": 52,
                "def": 43,
                "spa": 60,
                "spd": 50,
                "spe": 65,
            },
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "nature": "Hardy",
            "stats": {
                "hp": 50,
                "atk": 30,
                "def": 25,
                "spa": 30,
                "spd": 25,
                "spe": 35,
            },
            "current_hp": 50,
            "pokemon_defeated": 2,
        }
    )
    assert s.db.save_pokemon(active_record)
    s.save("holder", BULBASAUR, 14, FULL_BULBASAUR_SET)
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])

    s.settings["trainer.xp_share_mode"] = "classic"
    s.settings["trainer.xp_share"] = "holder"
    s.settings["controls.allow_to_choose_moves"] = False
    s.settings["battle.smart_battle"] = False
    s.settings["misc.remove_level_cap"] = False
    s.settings["gui.pop_up_dialog_message_on_defeat"] = False

    main = pokemon_obj_mod.PokemonObject(**dict(active_record, max_hp=50))
    main.hp = main.current_hp = 50
    enemy = pokemon_obj_mod.PokemonObject(
        id=16,
        name="pidgey",
        level=20,
        base_experience=100,
        type=["Normal", "Flying"],
        shiny=False,
        ability="Keen Eye",
        captured_date=None,
        tier="Normal",
        gender="M",
        growth_rate="medium-slow",
        individual_id="enemy",
        ev_yield={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 2},
    )
    s.trainer.services.main_pokemon = main
    monkeypatch.setattr(encounter, "settings_obj", s.settings)
    monkeypatch.setattr(encounter, "ankimon_tracker_obj", Mock())
    translator = Mock()
    translator.translate.side_effect = lambda key, **kwargs: key
    monkeypatch.setattr(encounter, "translator", translator)
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)
    monkeypatch.setattr(encounter, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )
    monkeypatch.setattr(
        encounter, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )

    evo_calls = []

    def fake_evo(individual_id, species_id, level, window, *args, **kwargs):
        evo_calls.append(
            (
                individual_id,
                species_id,
                level,
                list(kwargs.get("current_attacks") or []),
            )
        )
        return None

    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", fake_evo)

    seen = {}

    def on_move_prompt(display_name, attacks, candidates):
        seen["active_at_prompt"] = _persisted(s, "active")
        return CHOICE

    s.ui.choose_moveset.side_effect = on_move_prompt

    lock_active = {"locked": True}
    real_tx = s.db.pokemon_reward_transaction

    def locked_tx(individual_id, *args, **kwargs):
        if lock_active["locked"] and individual_id == "active":
            raise sqlite3.OperationalError("database is locked")
        return real_tx(individual_id, *args, **kwargs)

    monkeypatch.setattr(s.db, "pokemon_reward_transaction", locked_tx)

    reward_key = (str(s.db.db_path), "active")
    first_raw_exp = s.xp_to_reach(BULBASAUR, 14, 15) * 2
    monkeypatch.setattr(encounter, "calc_experience", lambda *args: first_raw_exp)

    try:
        encounter.kill_pokemon(
            main_pokemon=main,
            enemy_pokemon=enemy,
            evo_window=Mock(),
            logger=s.logger,
            achievements={},
            trainer_card=None,
        )

        # Active reward failed to commit: no dialog or evo check may open yet.
        s.ui.choose_moveset.assert_not_called()
        assert evo_calls == []
        active_after_lock = _persisted(s, "active")
        assert active_after_lock["pokemon_defeated"] == 2
        assert active_after_lock["ev"]["spe"] == 0
        holder_after_lock = _persisted(s, "holder")
        assert holder_after_lock["level"] == 15
        assert holder_after_lock["attacks"] == FULL_BULBASAUR_SET
        assert reward_key in encounter._unsaved_defeat_rewards
        assert reward_key in getattr(s.db, "_deferred_xp_share_prompts", {})

        lock_active["locked"] = False
        second_raw_exp = (
            s.xp_to_reach(BULBASAUR, 15, 16) * 2 if second_defeat_levels_holder else 2
        )
        monkeypatch.setattr(encounter, "calc_experience", lambda *args: second_raw_exp)

        encounter.kill_pokemon(
            main_pokemon=main,
            enemy_pokemon=enemy,
            evo_window=Mock(),
            logger=s.logger,
            achievements={},
            trainer_card=None,
        )

        expected_level = 16 if second_defeat_levels_holder else 15
        assert seen["active_at_prompt"]["pokemon_defeated"] == 4
        assert seen["active_at_prompt"]["ev"]["spe"] == 4
        s.ui.choose_moveset.assert_called_once()
        final_holder = _persisted(s, "holder")
        assert final_holder["attacks"] == CHOSEN_SLOTS
        assert final_holder["level"] == expected_level
        assert evo_calls
        assert all(call[3] == CHOSEN_SLOTS for call in evo_calls)
        assert ("holder", 1, expected_level, CHOSEN_SLOTS) in evo_calls
        assert reward_key not in encounter._unsaved_defeat_rewards
        assert reward_key not in getattr(s.db, "_deferred_xp_share_prompts", {})
    finally:
        encounter._unsaved_defeat_rewards.pop(reward_key, None)


def test_queued_prompts_still_run_when_active_friendship_evo_raises(
    xp_share, monkeypatch
):
    """Post-commit UI failure on the active Pokémon must not drop XP Share prompts."""
    from unittest.mock import Mock

    encounter = importlib.import_module("Ankimon.functions.encounter_functions")
    pokemon_obj_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")

    s = xp_share
    active_record = s.save("active", CHARMANDER, 20, ["scratch"])
    active_record.update(
        {
            "type": ["Fire"],
            "shiny": False,
            "ability": "Blaze",
            "captured_date": "2026-01-01 00:00:00",
            "tier": "Starter",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "base_stats": {
                "hp": 39,
                "atk": 52,
                "def": 43,
                "spa": 60,
                "spd": 50,
                "spe": 65,
            },
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "nature": "Hardy",
            "stats": {
                "hp": 50,
                "atk": 30,
                "def": 25,
                "spa": 30,
                "spd": 25,
                "spe": 35,
            },
            "current_hp": 50,
            "pokemon_defeated": 0,
        }
    )
    assert s.db.save_pokemon(active_record)
    s.save("holder", BULBASAUR, 14, FULL_BULBASAUR_SET)
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])

    holder_needed = s.xp_to_reach(BULBASAUR, 14, 15)
    s.settings["trainer.xp_share_mode"] = "classic"
    s.settings["trainer.xp_share"] = "holder"
    s.settings["controls.allow_to_choose_moves"] = False
    s.settings["battle.smart_battle"] = False
    s.settings["misc.remove_level_cap"] = False
    s.settings["gui.pop_up_dialog_message_on_defeat"] = False

    main = pokemon_obj_mod.PokemonObject(**dict(active_record, max_hp=50))
    main.hp = main.current_hp = 50
    enemy = pokemon_obj_mod.PokemonObject(
        id=16,
        name="pidgey",
        level=20,
        base_experience=100,
        type=["Normal", "Flying"],
        shiny=False,
        ability="Keen Eye",
        captured_date=None,
        tier="Normal",
        gender="M",
        growth_rate="medium-slow",
        individual_id="enemy",
        ev_yield={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 1},
    )
    s.trainer.services.main_pokemon = main
    monkeypatch.setattr(encounter, "settings_obj", s.settings)
    monkeypatch.setattr(encounter, "ankimon_tracker_obj", Mock())
    translator = Mock()
    translator.translate.side_effect = lambda key, **kwargs: key
    monkeypatch.setattr(encounter, "translator", translator)
    monkeypatch.setattr(encounter, "calc_experience", lambda *args: holder_needed * 2)
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)
    monkeypatch.setattr(encounter, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(s.trainer, "check_evolution_for_pokemon", lambda *a, **kw: None)
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )
    monkeypatch.setattr(
        encounter,
        "check_friendship_evolution_for_pokemon",
        Mock(
            side_effect=RuntimeError(
                "wrapped C/C++ object of type EvoWindow has been deleted"
            )
        ),
    )

    seen = {}

    def on_move_prompt(*args):
        seen["active_at_prompt"] = _persisted(s, "active")
        return CHOICE

    s.ui.choose_moveset.side_effect = on_move_prompt

    reward_key = (str(s.db.db_path), "active")
    try:
        encounter.kill_pokemon(
            main_pokemon=main,
            enemy_pokemon=enemy,
            evo_window=Mock(),
            logger=s.logger,
            achievements={},
            trainer_card=None,
        )

        assert seen["active_at_prompt"]["pokemon_defeated"] == 1
        assert seen["active_at_prompt"]["ev"]["spe"] == 1
        s.ui.choose_moveset.assert_called_once()
        assert _persisted(s, "holder")["attacks"] == CHOSEN_SLOTS
        assert reward_key not in encounter._unsaved_defeat_rewards
        assert reward_key not in getattr(s.db, "_deferred_xp_share_prompts", {})

        # A subsequent defeat must apply only one defeat's reward, not repeat the first.
        monkeypatch.setattr(encounter, "calc_experience", lambda *args: 2)
        encounter.kill_pokemon(
            main_pokemon=main,
            enemy_pokemon=enemy,
            evo_window=Mock(),
            logger=s.logger,
            achievements={},
            trainer_card=None,
        )
        assert _persisted(s, "active")["pokemon_defeated"] == 2
        assert _persisted(s, "active")["ev"]["spe"] == 2
    finally:
        encounter._unsaved_defeat_rewards.pop(reward_key, None)


def test_kill_pokemon_serializes_active_and_recipient_evolution_offers(
    xp_share, monkeypatch
):
    """Recipient evolution offers must queue behind an already-open active offer."""
    from unittest.mock import Mock

    encounter = importlib.import_module("Ankimon.functions.encounter_functions")
    pokemon_obj_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")

    s = xp_share
    active_record = s.save("active", CHARMANDER, 15, ["scratch"])
    active_record.update(
        {
            "type": ["Fire"],
            "shiny": False,
            "ability": "Blaze",
            "captured_date": "2026-01-01 00:00:00",
            "tier": "Starter",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "base_stats": {
                "hp": 39,
                "atk": 52,
                "def": 43,
                "spa": 60,
                "spd": 50,
                "spe": 65,
            },
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "nature": "Hardy",
            "stats": {
                "hp": 50,
                "atk": 30,
                "def": 25,
                "spa": 30,
                "spd": 25,
                "spe": 35,
            },
            "current_hp": 50,
            "pokemon_defeated": 0,
        }
    )
    assert s.db.save_pokemon(active_record)
    s.save("holder", BULBASAUR, 15, FULL_BULBASAUR_SET)
    s.db.save_team([{"individual_id": "active"}, {"individual_id": "holder"}])

    active_needed = s.xp_to_reach(CHARMANDER, 15, 16)
    holder_needed = s.xp_to_reach(BULBASAUR, 15, 16)
    raw_exp = max(active_needed, holder_needed) * 2
    s.settings["trainer.xp_share_mode"] = "classic"
    s.settings["trainer.xp_share"] = "holder"
    s.settings["controls.allow_to_choose_moves"] = False
    s.settings["battle.smart_battle"] = False
    s.settings["misc.remove_level_cap"] = False
    s.settings["gui.pop_up_dialog_message_on_defeat"] = False

    main = pokemon_obj_mod.PokemonObject(**dict(active_record, max_hp=50))
    main.hp = main.current_hp = 50
    enemy = pokemon_obj_mod.PokemonObject(
        id=16,
        name="pidgey",
        level=20,
        base_experience=100,
        type=["Normal", "Flying"],
        shiny=False,
        ability="Keen Eye",
        captured_date=None,
        tier="Normal",
        gender="M",
        growth_rate="medium-slow",
        individual_id="enemy",
        ev_yield={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 1},
    )
    s.trainer.services.main_pokemon = main
    monkeypatch.setattr(encounter, "settings_obj", s.settings)
    monkeypatch.setattr(encounter, "ankimon_tracker_obj", Mock())
    translator = Mock()
    translator.translate.side_effect = lambda key, **kwargs: key
    monkeypatch.setattr(encounter, "translator", translator)
    monkeypatch.setattr(encounter, "calc_experience", lambda *args: raw_exp)
    monkeypatch.setattr(s.trainer.random, "randint", lambda *args: 1)

    class _QueueingEvoWindow:
        def __init__(self):
            self.displayed = None
            self.queued = []

        def ask_pokemon_evo(self, individual_id, prevo_id, evo_id, item_name=None):
            raise AssertionError("Direct ask_pokemon_evo must not replace open offer")

        def queue_pokemon_evo(self, individual_id, prevo_id, evo_id, item_name=None):
            offer = (individual_id, prevo_id, evo_id, item_name)
            if self.displayed is None:
                self.displayed = offer
            else:
                self.queued.append(offer)

        def dismiss(self):
            self.displayed = self.queued.pop(0) if self.queued else None

    evo_window = _QueueingEvoWindow()
    monkeypatch.setattr(
        encounter,
        "check_evolution_for_pokemon",
        lambda ind_id, pid, lvl, win, *a, **kw: (
            win.ask_pokemon_evo(ind_id, pid, 5) or 5
        ),
    )
    monkeypatch.setattr(
        s.trainer,
        "check_evolution_for_pokemon",
        lambda ind_id, pid, lvl, win, *a, **kw: (
            win.ask_pokemon_evo(ind_id, pid, 2) or 2
        ),
    )
    monkeypatch.setattr(
        encounter, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )
    monkeypatch.setattr(
        s.trainer, "check_friendship_evolution_for_pokemon", lambda *a, **kw: None
    )
    s.ui.choose_moveset.return_value = None

    encounter.kill_pokemon(
        main_pokemon=main,
        enemy_pokemon=enemy,
        evo_window=evo_window,
        logger=s.logger,
        achievements={},
        trainer_card=None,
    )

    assert evo_window.displayed == ("active", 4, 5, None)
    assert evo_window.queued == [("holder", 1, 2, None)]
    evo_window.dismiss()
    assert evo_window.displayed == ("holder", 1, 2, None)
    assert evo_window.queued == []
