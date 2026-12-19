"""Tests for nature-based split evolution (Toxel -> Toxtricity Amped vs. Low-Key).

Covers:
* ``pokedex_functions.filter_nature_split_forms`` across all 25 Pokémon natures
  (13 Amped, 12 Low-Key), missing/unknown values, and non-split lists.
* ``pokedex_functions.check_evolution_for_pokemon`` narrowing Toxel (848) at Lv 30+
  to ``849`` (Amped) vs ``10184`` (Low-Key) while failing open when ``nature`` is
  ``None``.
* ``friendship_evolution.evolution_readiness`` returning the matching form on the
  PC Box / Details manual evolution path (dict and object shapes).
"""

import importlib.util
import sys
import unittest.mock as mock
from datetime import datetime
from pathlib import Path

import pytest

_SRC = Path(__file__).parent.parent / "src"

_AMPED_NATURES = (
    "Hardy",
    "Brave",
    "Adamant",
    "Naughty",
    "Docile",
    "Impish",
    "Lax",
    "Hasty",
    "Jolly",
    "Naive",
    "Rash",
    "Sassy",
    "Quirky",
)

_LOW_KEY_NATURES = (
    "Lonely",
    "Bold",
    "Relaxed",
    "Timid",
    "Serious",
    "Modest",
    "Mild",
    "Quiet",
    "Bashful",
    "Calm",
    "Gentle",
    "Careful",
)


class _FakeSettings:
    def __init__(self):
        self.values = {
            "misc.active_region": None,
            "evolution.day_start_hour": 6,
            "evolution.night_start_hour": 18,
            "evolution.timezone_auto": True,
            "evolution.timezone_offset": 0.0,
            "evolution.friendship_time_enabled": True,
        }

    def get(self, key, default=None):
        return self.values.get(key, default)


@pytest.fixture(scope="module")
def evo_mods():
    """Load real ``pokedex_functions`` and ``friendship_evolution`` in isolation."""
    mod_names = (
        "aqt",
        "aqt.qt",
        "aqt.utils",
        "Ankimon.pyobj.error_handler",
        "Ankimon.singletons",
        "Ankimon.resources",
        "Ankimon.functions.pokedex_functions",
        "Ankimon.functions.friendship_evolution",
    )
    saved = {name: sys.modules.get(name) for name in mod_names}
    from Ankimon.services import services

    saved_settings = services.settings
    saved_db = services.db

    try:
        sys.modules["aqt"] = mock.MagicMock()
        sys.modules["aqt.qt"] = mock.MagicMock()
        sys.modules["aqt.utils"] = mock.MagicMock()
        sys.modules["Ankimon.pyobj.error_handler"] = mock.MagicMock()

        fake_settings = _FakeSettings()
        singletons_stub = importlib.util.module_from_spec(
            importlib.util.spec_from_loader("Ankimon.singletons", loader=None)
        )
        singletons_stub.settings_obj = fake_settings
        sys.modules["Ankimon.singletons"] = singletons_stub
        services.settings = fake_settings

        res_spec = importlib.util.spec_from_file_location(
            "Ankimon.resources", _SRC / "Ankimon" / "resources.py"
        )
        resources = importlib.util.module_from_spec(res_spec)
        sys.modules["Ankimon.resources"] = resources
        res_spec.loader.exec_module(resources)

        pf_spec = importlib.util.spec_from_file_location(
            "Ankimon.functions.pokedex_functions",
            _SRC / "Ankimon" / "functions" / "pokedex_functions.py",
        )
        pf = importlib.util.module_from_spec(pf_spec)
        sys.modules["Ankimon.functions.pokedex_functions"] = pf
        pf_spec.loader.exec_module(pf)

        fe_spec = importlib.util.spec_from_file_location(
            "Ankimon.functions.friendship_evolution",
            _SRC / "Ankimon" / "functions" / "friendship_evolution.py",
        )
        fe = importlib.util.module_from_spec(fe_spec)
        sys.modules["Ankimon.functions.friendship_evolution"] = fe
        fe_spec.loader.exec_module(fe)

        yield pf, fe
    finally:
        services.settings = saved_settings
        services.db = saved_db
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod


def test_nature_sets_partition_all_25_natures():
    assert len(_AMPED_NATURES) == 13
    assert len(_LOW_KEY_NATURES) == 12
    assert set(_AMPED_NATURES).isdisjoint(_LOW_KEY_NATURES)


@pytest.mark.parametrize("nature", _AMPED_NATURES)
def test_filter_nature_split_forms_amped_natures(evo_mods, nature):
    pf, _ = evo_mods
    assert pf.filter_nature_split_forms([849, 10184], nature) == [849]
    assert pf.filter_nature_split_forms([849, 10184], f" {nature.lower()} ") == [849]


@pytest.mark.parametrize("nature", _LOW_KEY_NATURES)
def test_filter_nature_split_forms_low_key_natures(evo_mods, nature):
    pf, _ = evo_mods
    assert pf.filter_nature_split_forms([849, 10184], nature) == [10184]
    assert pf.filter_nature_split_forms([849, 10184], f" {nature.lower()} ") == [10184]


def test_filter_nature_split_forms_edge_cases(evo_mods):
    pf, _ = evo_mods
    for missing_or_bad in (None, "", "unknown", 123):
        assert pf.filter_nature_split_forms([849, 10184], missing_or_bad) == [
            849,
            10184,
        ]
    # Single candidate or non-Toxtricity siblings remain untouched.
    assert pf.filter_nature_split_forms([849], "Modest") == [849]
    assert pf.filter_nature_split_forms([10184], "Adamant") == [10184]
    assert pf.filter_nature_split_forms([134, 135, 136], "Modest") == [134, 135, 136]


def test_check_evolution_for_toxel_respects_nature(evo_mods):
    pf, _ = evo_mods
    evo_window = mock.MagicMock()
    assert (
        pf.check_evolution_for_pokemon("t-1", 848, 30, evo_window, nature="Modest")
        == 10184
    )
    assert (
        pf.check_evolution_for_pokemon("t-2", 848, 30, evo_window, nature="Adamant")
        == 849
    )
    # Callers without nature keep the historical Amped-first fallback.
    assert pf.check_evolution_for_pokemon("t-3", 848, 30, evo_window) == 849
    # Level gate, Everstone, and rejection still apply.
    assert (
        pf.check_evolution_for_pokemon("t-4", 848, 29, evo_window, nature="Modest")
        is None
    )
    assert (
        pf.check_evolution_for_pokemon(
            "t-5", 848, 30, evo_window, everstone=True, nature="Modest"
        )
        is None
    )
    assert (
        pf.check_evolution_for_pokemon(
            "t-6", 848, 30, evo_window, evolution_rejected=True, nature="Modest"
        )
        is None
    )


def test_evolution_readiness_for_toxel_respects_nature(evo_mods):
    _, fe = evo_mods
    noon = datetime(2026, 6, 1, 12, 0)

    low_key = fe.evolution_readiness(
        {"id": 848, "level": 30, "nature": "Timid"}, now=noon
    )
    assert low_key["ready"] is True
    assert low_key["evo_id"] == 10184
    assert low_key["evo_name"] == "Toxtricity-Low-Key"

    amped = fe.evolution_readiness(
        {"id": 848, "level": 30, "nature": "Jolly"}, now=noon
    )
    assert amped["ready"] is True
    assert amped["evo_id"] == 849
    assert amped["evo_name"] == "Toxtricity"

    # The PC button checks the raw record, while the panel passes an explicit None.
    legacy = {"id": 848, "level": 30}
    assert fe.evolution_readiness(legacy, now=noon)["evo_id"] == 849
    assert fe.evolution_readiness({**legacy, "nature": None}, now=noon)["evo_id"] == 849
    assert (
        fe.evolution_readiness({**legacy, "nature": "serious"}, now=noon)["evo_id"]
        == 10184
    )

    # Object attribute shape and under-level readiness preview.
    class _ToxelObj:
        id = 848
        level = 29
        nature = "Calm"
        gender = "M"
        everstone = False
        friendship = 0
        evolution_rejected = False

    preview = fe.evolution_readiness(_ToxelObj(), now=noon)
    assert preview["ready"] is False
    assert preview["evo_id"] == 10184
    assert "Toxtricity-Low-Key" in preview["status_text"]
