"""Tier-1 contract for the Ankidex 'Available' badge source (ankidex_data).

build_encounterable_ids() must mark a species 'Available' only when the live
wild-encounter roll can actually produce it — i.e. it must gate every candidate
through encounter_functions.get_all_pokemon_in_tier() + check_id_ok(), NOT union
the raw encounter_data tier lists. The regression this pins:

* Starters never appear (get_all_pokemon_in_tier('Starter') is [] — starters
  come only from the one-time starter picker).
* Generation-disabled species (e.g. Gen 9 legendaries when misc.gen9 is off)
  never appear, because check_id_ok() rejects them.
* UNAVAILABLE ids and generation-disabled regional forms never appear.

Qt-free: ankidex_data.py imports no Qt; encounter_functions / encounter_data are
stubbed so the test controls the gate and never touches the real 1000-line data.
"""

import importlib.util
import sys
import types
from pathlib import Path

import pytest

_src = Path(__file__).parent.parent / "src"

# Simulated live-roll pool. Starter is empty on purpose (matches the real
# get_all_pokemon_in_tier('Starter') == []).
_TIER_POOL = {
    "Normal": [1, 4, 7],
    "Baby": [172],
    "Ultra": [793],
    "Legendary": [1007, 888],  # 1007 = Gen 9 (disabled below), 888 = Gen 8
    "Mythical": [1024],  # Gen 9 (disabled)
    "Mega": [],
    "Gmax": [],
    "Starter": [],  # never wild-spawnable
}

# Ids the generation toggle rejects (stand-in for misc.gen9 == False, plus a
# disabled regional form).
_DISABLED = {1007, 1024, 10101}


def _fake_get_all_pokemon_in_tier(tier):
    return _TIER_POOL.get(tier, [])


def _fake_check_id_ok(pid):
    return pid not in _DISABLED


class _Settings:
    def __init__(self, region=None):
        self._region = region

    def get(self, key, default=None):
        if key == "misc.active_region":
            return self._region
        return default


@pytest.fixture
def ankidex_data(monkeypatch):
    # Stub encounter_data (top-level import) and encounter_functions (lazy import
    # inside build_encounterable_ids) so the gate is fully under test control.
    ed = types.ModuleType("Ankimon.functions.encounter_data")
    ed.UNAVAILABLE = [4]  # Normal-tier id that is explicitly excluded
    ed.REGIONAL_FORMS = {"alola": [10100, 10101]}
    ed.PREREQUISITES = {}
    ed.REGIONAL_FORM_REGION = {}
    ed.FORM_WEIGHTS = {7: {7: 1, 20001: 1, 10247: 1}, 4: {4: 1, 20002: 1}}
    monkeypatch.setitem(sys.modules, "Ankimon.functions.encounter_data", ed)

    ef = types.ModuleType("Ankimon.functions.encounter_functions")
    ef.check_id_ok = _fake_check_id_ok
    ef.get_all_pokemon_in_tier = _fake_get_all_pokemon_in_tier
    # 10247 stands in for a form that needs its region.
    ef.get_wild_forms = lambda species_id, region: {
        form_id: weight
        for form_id, weight in ed.FORM_WEIGHTS[species_id].items()
        if form_id != 10247 or region == "hisui"
    }
    monkeypatch.setitem(sys.modules, "Ankimon.functions.encounter_functions", ef)

    # ``from ..functions import x`` prefers the package's attribute, which is the
    # real module once anything has imported it.
    functions = sys.modules["Ankimon.functions"]
    monkeypatch.setattr(functions, "encounter_data", ed, raising=False)
    monkeypatch.setattr(functions, "encounter_functions", ef, raising=False)

    spec = importlib.util.spec_from_file_location(
        "Ankimon.ankidex.ankidex_data", _src / "Ankimon" / "ankidex" / "ankidex_data.py"
    )
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "Ankimon.ankidex.ankidex_data", mod)
    spec.loader.exec_module(mod)
    return mod


def test_encounterable_excludes_generation_disabled_legendaries(ankidex_data):
    ids = ankidex_data.build_encounterable_ids(_Settings())
    # The exact reported bug: a Gen-9-disabled legendary/mythical shown Available.
    assert 1007 not in ids
    assert 1024 not in ids
    # A gen-enabled legendary from the same tier list still shows.
    assert 888 in ids


def test_encounterable_excludes_starters(ankidex_data):
    ids = ankidex_data.build_encounterable_ids(_Settings())
    # Starter tier yields [] — no starter can leak in as wild-Available.
    assert ids == {1, 7, 20001, 172, 793, 888}


def test_encounterable_applies_unavailable_exclusion(ankidex_data):
    ids = ankidex_data.build_encounterable_ids(_Settings())
    assert 4 not in ids  # in UNAVAILABLE


def test_encounterable_regional_forms_are_generation_gated(ankidex_data):
    ids = ankidex_data.build_encounterable_ids(_Settings(region="alola"))
    assert 10100 in ids  # enabled regional form for the active region
    assert 10101 not in ids  # disabled regional form must not appear


def test_stats_key_removed_from_empty_payload(ankidex_data):
    # The dead 'stats' block (2 aggregate SQL queries nothing in the UI read) is
    # gone from the payload shape.
    assert "stats" not in ankidex_data._empty_payload()


def test_encounterable_forms_follow_their_species_and_region(ankidex_data):
    ids = ankidex_data.build_encounterable_ids(_Settings())
    assert 20001 in ids and 10247 not in ids
    assert 20002 not in ids  # Its species is never in the wild.
    assert 10247 in ankidex_data.build_encounterable_ids(_Settings("Hisui"))
