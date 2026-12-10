"""Regression tests for Shedinja's fixed 1 max HP invariant (#1109)."""


def _make_shedinja(**overrides):
    from Ankimon.pyobj.pokemon_obj import PokemonObject

    defaults = dict(
        name="Shedinja",
        id=292,
        level=33,
        ability="Wonder Guard",
        type=["Bug", "Ghost"],
        gender="N",
        growth_rate="erratic",
        captured_date="2026-12-09 00:00:00",
        tier="Normal",
        individual_id="shedinja-test-id",
        shiny=False,
        base_stats={"hp": 1, "atk": 90, "def": 45, "spa": 30, "spd": 30, "spe": 40},
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        iv={"hp": 12, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
        attacks=["Shadow Claw", "Bug Bite"],
    )
    defaults.update(overrides)
    return PokemonObject(**defaults)


def test_is_shedinja_matching():
    from Ankimon.pyobj.database_manager import is_shedinja

    assert is_shedinja(292, None) is True
    assert is_shedinja("292", None) is True
    assert is_shedinja(None, "Shedinja") is True
    assert is_shedinja(None, " shedinja ") is True
    assert is_shedinja(25, "Pikachu") is False
    assert is_shedinja(True, None) is False


def test_shedinja_pokemon_object_always_has_one_max_hp():
    shedinja = _make_shedinja()
    assert shedinja.max_hp == 1
    assert shedinja.hp == 1
    assert shedinja.current_hp == 1

    engine_mon = shedinja.to_poke_engine_Pokemon()
    assert engine_mon.maxhp == 1
    assert engine_mon.hp == 1

    # Leveling up or loading stale higher HP must still clamp to 1.
    shedinja.update_stats(
        level=50,
        current_hp=47,
        ev={"hp": 252, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
    )
    assert shedinja.max_hp == 1
    assert shedinja.hp == 1
    assert shedinja.current_hp == 1


def test_non_shedinja_uses_standard_hp_formula():
    from Ankimon.functions.battle_functions import calculate_hp

    ninjask = _make_shedinja(
        name="Ninjask",
        id=291,
        base_stats={"hp": 61, "atk": 90, "def": 45, "spa": 50, "spd": 50, "spe": 160},
    )
    assert ninjask.max_hp > 1
    assert (
        calculate_hp(1, 33, {"hp": 0}, {"hp": 12}, pokemon_id=292, pokemon_name="Shedinja")
        == 1
    )
    assert calculate_hp(1, 33, {"hp": 0}, {"hp": 12}) == 47


def test_database_canonicalization_clamps_shedinja_hp_to_one():
    from Ankimon.pyobj.database_manager import AnkimonDB, canonicalize_pokemon_record

    record = {
        "id": 292,
        "name": "Shedinja",
        "level": 33,
        "base_stats": {"hp": 1, "atk": 90, "def": 45, "spa": 30, "spd": 30, "spe": 40},
        "ev": {"hp": 0},
        "iv": {"hp": 12},
        "current_hp": 47,
    }
    assert AnkimonDB._pokemon_max_hp(record) == 1
    canonical = canonicalize_pokemon_record(record)
    assert canonical["current_hp"] == 1
