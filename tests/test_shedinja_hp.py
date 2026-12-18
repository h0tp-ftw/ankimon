"""Regression tests for Shedinja's fixed 1 max HP invariant (#1109)."""

import importlib
from types import SimpleNamespace

import pytest

from conftest import isolated_modules

SHEDINJA_BASE_STATS = {
    "hp": 1,
    "atk": 90,
    "def": 45,
    "spa": 30,
    "spd": 30,
    "spe": 40,
}
NINJASK_BASE_STATS = {
    "hp": 61,
    "atk": 90,
    "def": 45,
    "spa": 50,
    "spd": 50,
    "spe": 160,
}
ZERO_EVS = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}


_ISOLATED = (
    "Ankimon.pyobj.database_manager",
    "Ankimon.pyobj.pokemon_obj",
    "Ankimon.functions.battle_functions",
    # to_dict() computes CP through ..business, imported lazily at call time.
    "Ankimon.business",
)


@pytest.fixture
def real():
    """The genuine HP modules, whatever stand-ins earlier tests left behind.

    Several test files install stubs for these modules in ``sys.modules``.
    Importing them here in isolation keeps this file true in any order; left
    to plain imports, ``calculate_hp`` was a leaked 4-argument stub whenever
    ``test_pokemon_obj_persistence.py`` ran first, and ``to_dict()`` raised
    when ``test_evolution_item_consumption.py`` had left ``business`` a bare
    mock.
    """
    with isolated_modules(extra=_ISOLATED):
        yield SimpleNamespace(
            db=importlib.import_module("Ankimon.pyobj.database_manager"),
            PokemonObject=importlib.import_module(
                "Ankimon.pyobj.pokemon_obj"
            ).PokemonObject,
            calculate_hp=importlib.import_module(
                "Ankimon.functions.battle_functions"
            ).calculate_hp,
        )


def _make_shedinja(PokemonObject, **overrides):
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
        base_stats=dict(SHEDINJA_BASE_STATS),
        ev=dict(ZERO_EVS),
        iv={"hp": 12, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
        attacks=["Shadow Claw", "Bug Bite"],
    )
    defaults.update(overrides)
    return PokemonObject(**defaults)


def test_is_shedinja_matching(real):
    is_shedinja = real.db.is_shedinja

    assert is_shedinja(292, None) is True
    assert is_shedinja("292", None) is True
    assert is_shedinja(None, "Shedinja") is True
    assert is_shedinja(None, " shedinja ") is True
    assert is_shedinja(25, "Pikachu") is False
    assert is_shedinja(True, None) is False


def test_shedinja_pokemon_object_always_has_one_max_hp(real):
    shedinja = _make_shedinja(real.PokemonObject)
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


def test_non_shedinja_uses_standard_hp_formula(real):
    ninjask = _make_shedinja(
        real.PokemonObject,
        name="Ninjask",
        id=291,
        base_stats=dict(NINJASK_BASE_STATS),
    )
    assert ninjask.max_hp > 1
    assert (
        real.calculate_hp(
            1, 33, {"hp": 0}, {"hp": 12}, pokemon_id=292, pokemon_name="Shedinja"
        )
        == 1
    )
    assert real.calculate_hp(1, 33, {"hp": 0}, {"hp": 12}) == 47


def test_calc_stat_reports_one_hp_for_shedinja(real):
    """``calc_stat("hp", ...)`` is the formula behind every other HP display.

    It is what the mobile level-up, the collection stats panel and the PC box
    sort go through, so it needs the species just as much as the others.
    """
    calc_stat = real.PokemonObject.calc_stat

    # By id and by name, at any level / IV / EV spread.
    assert calc_stat("hp", 1, 33, 12, 0, "serious", pokemon_id=292) == 1
    assert calc_stat("hp", 1, 33, 12, 0, "serious", pokemon_id="292") == 1
    assert calc_stat("hp", 1, 100, 31, 252, "serious", pokemon_name="Shedinja") == 1

    # Without the species the plain formula is what callers get.
    assert calc_stat("hp", 1, 33, 12, 0, "serious") == 47

    # Other stats, and other species, are untouched.
    assert calc_stat("atk", 90, 33, 12, 0, "serious", pokemon_id=292) == 68
    assert (
        calc_stat(
            "hp", 61, 33, 12, 0, "serious", pokemon_id=291, pokemon_name="ninjask"
        )
        == 87
    )


def test_shedinja_saved_stats_agree_with_its_max_hp(real):
    """``to_dict()`` persists ``stats``; its hp entry must not contradict max HP.

    Catching a Pokemon saves this record, so a formula-derived 47 here wrote a
    47 HP "max" into the row of a Pokemon whose real maximum is 1.
    """
    shedinja = _make_shedinja(
        real.PokemonObject,
        level=33,
        ev=dict(ZERO_EVS),
        iv={"hp": 12, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
    )
    record = shedinja.to_dict()

    assert record["stats"]["hp"] == shedinja.max_hp == 1
    assert record["current_hp"] == 1
    assert record["stats"]["atk"] == shedinja.stats["atk"]

    # The other stats still follow the formula.
    assert record["stats"]["spe"] == real.PokemonObject.calc_stat(
        "spe", 40, 33, 15, 0, "serious"
    )


def test_database_canonicalization_clamps_shedinja_hp_to_one(real):
    AnkimonDB = real.db.AnkimonDB
    canonicalize_pokemon_record = real.db.canonicalize_pokemon_record

    record = {
        "id": 292,
        "name": "Shedinja",
        "level": 33,
        "base_stats": dict(SHEDINJA_BASE_STATS),
        "ev": {"hp": 0},
        "iv": {"hp": 12},
        "current_hp": 47,
    }
    assert AnkimonDB._pokemon_max_hp(record) == 1
    canonical = canonicalize_pokemon_record(record)
    assert canonical["current_hp"] == 1


def test_database_max_hp_honours_the_legacy_species_id_alias(real):
    """Older rows name their species with ``species_id`` instead of ``id``."""
    AnkimonDB = real.db.AnkimonDB

    record = {
        "species_id": 292,  # no "id", no "name"
        "level": 33,
        "base_stats": {"hp": 1},
        "ev": {"hp": 0},
        "iv": {"hp": 12},
        "current_hp": 47,
    }
    assert AnkimonDB._pokemon_max_hp(record) == 1
    assert real.db.canonicalize_pokemon_record(record)["current_hp"] == 1
