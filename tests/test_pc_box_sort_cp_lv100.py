"""Headless regression tests for sorting PC Box by projected CP at Level 100 (#1100)."""

import ast
import contextlib
import importlib
import importlib.util
import json
import math
import re
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

_MODULE_NAME = "Ankimon.pyobj.pc_box"
_SRC = Path(__file__).parent.parent / "src"
_LANG_DIR = _SRC / "Ankimon" / "lang"

_EXPECTED_LANG_FILES = (
    "ch_text.json",
    "cz_text.json",
    "de_text.json",
    "en_text.json",
    "es_latam_text.json",
    "fr_text.json",
    "it_text.json",
    "jp_text.json",
    "kr_text.json",
    "po_text.json",
    "sp_text.json",
)

_EXPECTED_CP_LV100_LABELS = {
    "ch_text.json": "CP (Lv. 100)",
    "cz_text.json": "CP (Lv. 100)",
    "de_text.json": "WP (Lv. 100)",
    "en_text.json": "CP (Lv. 100)",
    "es_latam_text.json": "PC (Nv. 100)",
    "fr_text.json": "PC (Niv. 100)",
    "it_text.json": "PL (Lv. 100)",
    "jp_text.json": "CP (Lv. 100)",
    "kr_text.json": "CP (Lv. 100)",
    "po_text.json": "PC (Nv. 100)",
    "sp_text.json": "PC (Nv. 100)",
}

_MEWTWO_BASE_STATS = {
    "hp": 106,
    "atk": 110,
    "def": 90,
    "spa": 154,
    "spd": 90,
    "spe": 130,
}
_CATERPIE_BASE_STATS = {
    "hp": 45,
    "atk": 30,
    "def": 35,
    "spa": 20,
    "spd": 20,
    "spe": 45,
}
_ALL_31_IV = {k: 31 for k in _MEWTWO_BASE_STATS}
_ALL_10_IV = {k: 10 for k in _CATERPIE_BASE_STATS}
_ALL_0_EV = {k: 0 for k in _MEWTWO_BASE_STATS}
_MEWTWO_LONG_STATS = {
    "hp": 106,
    "attack": 110,
    "defense": 90,
    "special-attack": 154,
    "special-defense": 90,
    "speed": 130,
}
_MEWTWO_UNDERSCORE_STATS = {
    "hp": 106,
    "attack": 110,
    "defense": 90,
    "special_attack": 154,
    "special_defense": 90,
    "speed": 130,
}
_MEWTWO_MEGA_X_BASE_STATS = {
    "hp": 106,
    "atk": 190,
    "def": 100,
    "spa": 154,
    "spd": 100,
    "spe": 130,
}
_FAKE_POKEDEX_BASE_STATS = {
    "mewtwo": dict(_MEWTWO_BASE_STATS),
    "mewtwomegax": dict(_MEWTWO_MEGA_X_BASE_STATS),
    "caterpie": dict(_CATERPIE_BASE_STATS),
}
_FAKE_POKEDEX_ID_INDEX = {
    10: "caterpie",
    150: "mewtwo",
    10043: "mewtwomegax",
}


def _stub_is_valid_base_stats(base_stats) -> bool:
    if not isinstance(base_stats, dict):
        return False
    for key in ("hp", "atk", "def", "spa", "spd", "spe"):
        value = base_stats.get(key)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            return False
    return True


def _stub_search_pokedex(name, variable):
    if variable == "baseStats" and isinstance(name, str):
        key = name.strip().lower()
        if key in _FAKE_POKEDEX_BASE_STATS:
            return dict(_FAKE_POKEDEX_BASE_STATS[key])
        if "-" in key:
            base = key.split("-", 1)[0]
            if base in _FAKE_POKEDEX_BASE_STATS:
                return dict(_FAKE_POKEDEX_BASE_STATS[base])
    return []


def _stub_search_pokedex_by_id(species_id):
    try:
        return _FAKE_POKEDEX_ID_INDEX.get(int(species_id), "Pokémon not found")
    except (TypeError, ValueError):
        return "Pokémon not found"


def _make_module(name, **attrs):
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    return mod


def _load_pc_box_headless():
    """Load Ankimon.pyobj.pc_box without PyQt6 or Anki, using real business.py."""
    if str(_SRC) not in sys.path:
        sys.path.insert(0, str(_SRC))

    class _DummyBase:
        def showEvent(self, event):
            pass

    class _AutoMockModule(types.ModuleType):
        def __getattr__(self, name):
            if name in ("QDialog", "QWidget", "QFrame", "QScrollArea"):
                return _DummyBase
            if name == "pyqtSignal":
                return lambda *a, **k: mock.MagicMock()
            return mock.MagicMock()

    services_obj = types.SimpleNamespace(db=None, achievements={})

    class _Stub:
        def __init__(self, *a, **k):
            pass

        @classmethod
        def from_dict(cls, *a, **k):
            return cls()

        @staticmethod
        def calc_stat(*a, **k):
            return 1

    stub_specs = {
        "Ankimon.pyobj.pokemon_obj": {"PokemonObject": _Stub},
        "Ankimon.pyobj.reviewer_obj": {"Reviewer_Manager": _Stub},
        "Ankimon.pyobj.test_window": {"TestWindow": _Stub},
        "Ankimon.pyobj.translator": {"Translator": _Stub},
        "Ankimon.pyobj.collection_dialog": {"MainPokemon": _Stub},
        "Ankimon.gui_classes.pokemon_details": {
            "PokemonCollectionDetailsSplit": lambda *a, **k: (None, None, None, {}),
            "remember_attack": mock.MagicMock(),
        },
        "Ankimon.pyobj.InfoLogger": {"ShowInfoLogger": _Stub},
        "Ankimon.pyobj.move_picker": {"MovePickerDialog": _Stub},
        "Ankimon.pyobj.evolution_window": {"EvoWindow": _Stub},
        "Ankimon.pyobj.settings": {"Settings": _Stub},
        "Ankimon.functions.friendship_evolution": {
            "current_time_label": lambda *a, **k: "Day",
            "evolution_readiness": lambda *a, **k: {"ready": False, "method": None},
        },
        "Ankimon.functions.item_usage": {
            "BAG_ONLY_ITEMS": set(),
            "is_unavailable_in_picker": lambda *a, **k: False,
        },
        "Ankimon.functions.sprite_functions": {"get_sprite_path": lambda *a, **k: ""},
        "Ankimon.functions.tm_learnset": {"get_tm_learnset": lambda *a, **k: []},
        "Ankimon.utils": {
            "load_custom_font": lambda *a, **k: mock.MagicMock(),
            "get_tier_by_id": lambda *a, **k: "Normal",
            "repair_pokemon_tier": lambda *a, **k: None,
            "sql_tier_membership_clause": lambda *a, **k: "data LIKE ?",
            "is_alive": lambda obj: obj is not None,
            "format_move_name": lambda s: str(s).replace("-", " ").title(),
            "format_pokemon_name": lambda s: str(s).title(),
        },
        "Ankimon.resources": {
            "icon_path": Path("/nonexistent/icon.png"),
            "items_path": Path("/nonexistent/items"),
            "csv_file_items_cost": Path("/nonexistent/items_cost.csv"),
            "poke_evo_path": Path("/nonexistent/evo"),
            "pokemon_tm_learnset_path": Path("/nonexistent/tm.json"),
            "addon_dir": Path("/nonexistent/addon"),
            "csv_file_items": Path("/nonexistent/items.csv"),
            "csv_file_descriptions": Path("/nonexistent/descriptions.csv"),
            "effectiveness_chart_file_path": (
                _SRC / "Ankimon" / "addon_files" / "eff_chart.json"
            ),
        },
        "Ankimon.functions.spinda": {
            "SPINDA_ID": 327,
        },
        "Ankimon.functions.pokedex_functions": {
            "add_form_to_name": lambda name, _id=None: name,
            "find_details_move": lambda m: {"type": "Normal"},
            "get_all_pokemon_moves": lambda *a, **k: [],
            "get_form_ids": lambda *a, **k: [],
            "format_lore_name": lambda s: s,
            "get_pretty_name_for_name": lambda s: str(s).title(),
            "search_pokedex_by_id": _stub_search_pokedex_by_id,
            "items_cost_index_for": lambda *a, **k: None,
            "normalize_item_identifier": lambda s: s,
            "search_pokedex": _stub_search_pokedex,
            "is_valid_base_stats": _stub_is_valid_base_stats,
        },
        "Ankimon.functions.gui_functions": {
            "type_icon_path": lambda *a, **k: Path("/nonexistent"),
            "move_category_path": lambda *a, **k: Path("/nonexistent"),
            "set_window_icon": lambda *a, **k: None,
        },
    }

    parent_pkgs = (
        "Ankimon",
        "Ankimon.functions",
        "Ankimon.pyobj",
        "Ankimon.gui_classes",
    )
    qt_mods = {
        "aqt": _make_module("aqt", mw=mock.MagicMock(), gui_hooks=mock.MagicMock()),
        "aqt.qt": _AutoMockModule("aqt.qt"),
        "aqt.theme": _make_module(
            "aqt.theme", theme_manager=types.SimpleNamespace(night_mode=False)
        ),
        "PyQt6": _AutoMockModule("PyQt6"),
        "PyQt6.QtWidgets": _AutoMockModule("PyQt6.QtWidgets"),
        "PyQt6.QtCore": _AutoMockModule("PyQt6.QtCore"),
        "PyQt6.QtGui": _AutoMockModule("PyQt6.QtGui"),
    }
    to_install = {
        **qt_mods,
        "Ankimon.services": _make_module("Ankimon.services", services=services_obj),
        **{name: _make_module(name, **attrs) for name, attrs in stub_specs.items()},
    }
    tracked = (*to_install, *parent_pkgs, "Ankimon.business", _MODULE_NAME)
    saved = {name: sys.modules.get(name) for name in tracked}

    def cleanup():
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val

    try:
        for pkg in parent_pkgs:
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod
        for name, mod in to_install.items():
            sys.modules[name] = mod

        sys.modules.pop("Ankimon.business", None)
        business_spec = importlib.util.spec_from_file_location(
            "Ankimon.business", _SRC / "Ankimon" / "business.py"
        )
        business = importlib.util.module_from_spec(business_spec)
        sys.modules["Ankimon.business"] = business
        business_spec.loader.exec_module(business)

        spec = importlib.util.spec_from_file_location(
            _MODULE_NAME, _SRC / "Ankimon" / "pyobj" / "pc_box.py"
        )
        pc_box = importlib.util.module_from_spec(spec)
        sys.modules[_MODULE_NAME] = pc_box
        spec.loader.exec_module(pc_box)
    finally:
        cleanup()

    return pc_box, business, services_obj


class _FakeCheckBox:
    def __init__(self, checked: bool):
        self._checked = checked

    def isChecked(self) -> bool:
        return self._checked


class _FakeSortCombo:
    def __init__(self, data, text):
        self._data = data
        self._text = text

    def currentData(self):
        return self._data

    def currentText(self):
        return self._text


def _make_memory_db(rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE captured_pokemon (
            individual_id TEXT PRIMARY KEY,
            name TEXT,
            level INTEGER,
            pokedex_id INTEGER,
            shiny INTEGER,
            data TEXT
        )
        """
    )
    for row in rows:
        conn.execute(
            """
            INSERT INTO captured_pokemon (individual_id, name, level, pokedex_id, shiny, data)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                row["individual_id"],
                row["name"],
                row["level"],
                row["pokedex_id"],
                int(row.get("shiny", 0)),
                json.dumps(row["data"]),
            ),
        )
    conn.commit()
    return conn


def _parse_cp_at_100_from_tooltip(tooltip: str) -> int:
    match = re.search(r"CP at Level 100:\s*([\d,]+)", tooltip)
    if not match:
        raise AssertionError(f"Could not find CP at Level 100 in tooltip: {tooltip!r}")
    return int(match.group(1).replace(",", ""))


class TestPCBoxSortCPLv100(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pc_box, cls.business, cls.services_obj = _load_pc_box_headless()

    def setUp(self):
        self.rows = [
            {
                "individual_id": "mewtwo-lv5",
                "name": "mewtwo",
                "level": 5,
                "pokedex_id": 150,
                "data": {
                    "base_stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            },
            {
                "individual_id": "caterpie-lv50",
                "name": "caterpie",
                "level": 50,
                "pokedex_id": 10,
                "data": {
                    "stats": dict(_CATERPIE_BASE_STATS),
                    "iv": dict(_ALL_10_IV),
                    "ev": dict(_ALL_0_EV),
                },
            },
        ]
        self.conn = _make_memory_db(self.rows)
        self.services_obj.db = self.conn

    def tearDown(self):
        self.conn.close()
        self.services_obj.db = None

    def _make_pc_stub(self, sort_key: str, desc: bool = True):
        pc = self.pc_box.PokemonPC.__new__(self.pc_box.PokemonPC)
        pc.search_edit = None
        pc.type_combo = None
        pc.generation_combo = None
        pc.tier_combo = None
        pc.filter_shiny = None
        pc.filter_favorites = None
        pc.filter_is_holding_item = None
        pc.sort_combo = None
        pc.desc_sort = _FakeCheckBox(desc)
        pc.selected_sort_key = sort_key
        pc._pokemon_cache = None
        pc._last_filter_state = None
        pc._total_pokemon_count = 0
        pc._is_grid_outdated = False
        pc.logger = None
        return pc

    def test_cp_lv100_desc_orders_mewtwo_above_caterpie_while_cp_reverses(self):
        pc_cp = self._make_pc_stub("cp", desc=True)
        cp_results = pc_cp.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in cp_results],
            ["caterpie-lv50", "mewtwo-lv5"],
        )

        pc_lv100 = self._make_pc_stub("cp_lv100", desc=True)
        lv100_results = pc_lv100.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in lv100_results],
            ["mewtwo-lv5", "caterpie-lv50"],
        )

    def test_cp_lv100_ascending_vs_descending(self):
        pc_desc = self._make_pc_stub("cp_lv100", desc=True)
        desc_ids = [r["individual_id"] for r in pc_desc.fetch_filtered_pokemon()]

        pc_asc = self._make_pc_stub("cp_lv100", desc=False)
        asc_ids = [r["individual_id"] for r in pc_asc.fetch_filtered_pokemon()]

        self.assertEqual(desc_ids, ["mewtwo-lv5", "caterpie-lv50"])
        self.assertEqual(asc_ids, ["caterpie-lv50", "mewtwo-lv5"])

    def test_cache_invalidation_between_cp_and_cp_lv100_when_sort_combo_is_none(self):
        pc = self._make_pc_stub("cp", desc=True)
        first = pc.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in first],
            ["caterpie-lv50", "mewtwo-lv5"],
        )

        pc.selected_sort_key = "cp_lv100"
        second = pc.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in second],
            ["mewtwo-lv5", "caterpie-lv50"],
        )

        pc.selected_sort_key = "cp"
        third = pc.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in third],
            ["caterpie-lv50", "mewtwo-lv5"],
        )

    def test_sort_value_matches_cp_breakdown_tooltip_for_base_stats_and_stats_fallback(self):
        pc = self._make_pc_stub("cp_lv100", desc=True)
        results = pc.fetch_filtered_pokemon()
        by_id = {r["individual_id"]: r for r in results}

        for row in self.rows:
            payload = dict(row["data"], level=row["level"])
            expected_cp_100 = _parse_cp_at_100_from_tooltip(
                self.business.cp_breakdown_tooltip(payload)
            )
            self.assertEqual(
                by_id[row["individual_id"]]["_sort_value"],
                expected_cp_100,
                msg=f"Mismatch for {row['individual_id']}",
            )

    def test_cache_invalidation_with_non_none_sort_combo_data_and_text_fallback(self):
        pc = self._make_pc_stub("cp", desc=True)
        # Same display text across switches verifies currentData() drives the cache key.
        pc.sort_combo = _FakeSortCombo("cp", "Power")
        first = pc.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in first],
            ["caterpie-lv50", "mewtwo-lv5"],
        )
        self.assertEqual(pc._last_filter_state["sort"], "cp")

        pc.sort_combo = _FakeSortCombo("cp_lv100", "Power")
        pc.selected_sort_key = "cp_lv100"
        second = pc.fetch_filtered_pokemon()
        self.assertEqual(
            [r["individual_id"] for r in second],
            ["mewtwo-lv5", "caterpie-lv50"],
        )
        self.assertEqual(pc._last_filter_state["sort"], "cp_lv100")

        # When currentData() is None, currentText() is used as the cache key fallback.
        pc.sort_combo = _FakeSortCombo(None, "CP (Lv. 100)")
        pc.selected_sort_key = "cp_lv100"
        third = pc.fetch_filtered_pokemon()
        self.assertEqual(pc._last_filter_state["sort"], "CP (Lv. 100)")
        self.assertEqual(
            [r["individual_id"] for r in third],
            ["mewtwo-lv5", "caterpie-lv50"],
        )

        pc.sort_combo = _FakeSortCombo(None, "CP")
        pc.selected_sort_key = "cp"
        fourth = pc.fetch_filtered_pokemon()
        self.assertEqual(pc._last_filter_state["sort"], "CP")
        self.assertEqual(
            [r["individual_id"] for r in fourth],
            ["caterpie-lv50", "mewtwo-lv5"],
        )

    def test_level_above_100_normalized_to_projected_lv100_cp(self):
        overleveled_row = {
            "individual_id": "mewtwo-lv120",
            "name": "mewtwo",
            "level": 120,
            "pokedex_id": 150,
            "data": {
                "base_stats": dict(_MEWTWO_BASE_STATS),
                "iv": dict(_ALL_31_IV),
                "ev": dict(_ALL_0_EV),
            },
        }
        conn = _make_memory_db([overleveled_row])
        try:
            self.services_obj.db = conn
            pc_cp = self._make_pc_stub("cp", desc=True)
            actual_cp = pc_cp.fetch_filtered_pokemon()[0]["_sort_value"]

            pc_lv100 = self._make_pc_stub("cp_lv100", desc=True)
            projected_cp = pc_lv100.fetch_filtered_pokemon()[0]["_sort_value"]

            payload = dict(overleveled_row["data"], level=120)
            expected_lv100 = _parse_cp_at_100_from_tooltip(
                self.business.cp_breakdown_tooltip(payload)
            )
            self.assertEqual(projected_cp, expected_lv100)
            self.assertGreater(actual_cp, projected_cp)
        finally:
            conn.close()
            self.services_obj.db = self.conn

    def test_base_stats_wins_over_stats_and_empty_base_stats_falls_back(self):
        rows = [
            {
                "individual_id": "both-present",
                "name": "mewtwo",
                "level": 10,
                "pokedex_id": 150,
                "data": {
                    "base_stats": dict(_MEWTWO_BASE_STATS),
                    "stats": dict(_CATERPIE_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            },
            {
                "individual_id": "empty-base-stats",
                "name": "caterpie",
                "level": 10,
                "pokedex_id": 10,
                "data": {
                    "base_stats": {},
                    "stats": dict(_CATERPIE_BASE_STATS),
                    "iv": dict(_ALL_10_IV),
                    "ev": dict(_ALL_0_EV),
                },
            },
        ]
        conn = _make_memory_db(rows)
        try:
            self.services_obj.db = conn
            pc = self._make_pc_stub("cp_lv100", desc=True)
            by_id = {r["individual_id"]: r for r in pc.fetch_filtered_pokemon()}

            expected_mewtwo = self.business.calculate_cp_from_dict(
                {
                    "level": 100,
                    "base_stats": _MEWTWO_BASE_STATS,
                    "iv": _ALL_31_IV,
                    "ev": _ALL_0_EV,
                }
            )
            expected_caterpie = self.business.calculate_cp_from_dict(
                {
                    "level": 100,
                    "stats": _CATERPIE_BASE_STATS,
                    "iv": _ALL_10_IV,
                    "ev": _ALL_0_EV,
                }
            )
            self.assertEqual(by_id["both-present"]["_sort_value"], expected_mewtwo)
            self.assertEqual(
                by_id["empty-base-stats"]["_sort_value"], expected_caterpie
            )
        finally:
            conn.close()
            self.services_obj.db = self.conn

    def test_on_sort_changed_uses_current_data_for_cp_lv100(self):
        pc = self._make_pc_stub("cp", desc=True)
        pc.sort_combo = _FakeSortCombo("cp_lv100", "PC (Niv. 100)")
        visited = []
        pc.go_to_box = visited.append

        pc.on_sort_changed("PC (Niv. 100)")

        self.assertEqual(pc.selected_sort_key, "cp_lv100")
        self.assertEqual(visited, [0])

    def test_sort_options_places_cp_lv100_immediately_after_cp(self):
        source = (_SRC / "Ankimon" / "pyobj" / "pc_box.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        found = None
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Assign)
                and any(
                    isinstance(t, ast.Name) and t.id == "sort_options"
                    for t in node.targets
                )
                and isinstance(node.value, ast.List)
            ):
                keys = []
                for elt in node.value.elts:
                    if isinstance(elt, ast.Tuple) and len(elt.elts) == 2:
                        if isinstance(elt.elts[1], ast.Constant):
                            keys.append(elt.elts[1].value)
                found = keys
                break

        self.assertIsNotNone(found, "sort_options assignment not found in pc_box.py")
        cp_idx = found.index("cp")
        self.assertEqual(found[cp_idx + 1], "cp_lv100")

    def test_ev_gain_invalidates_fetch_filtered_pokemon_cache_when_count_unchanged(self):
        rows = [
            {
                "individual_id": "mewtwo-a",
                "name": "mewtwo",
                "level": 50,
                "pokedex_id": 150,
                "data": {
                    "base_stats": dict(_MEWTWO_BASE_STATS),
                    "iv": {k: 15 for k in _MEWTWO_BASE_STATS},
                    "ev": dict(_ALL_0_EV),
                },
            },
            {
                "individual_id": "mewtwo-b",
                "name": "mewtwo",
                "level": 50,
                "pokedex_id": 150,
                "data": {
                    "base_stats": dict(_MEWTWO_BASE_STATS),
                    "iv": {k: 10 for k in _MEWTWO_BASE_STATS},
                    "ev": dict(_ALL_0_EV),
                },
            },
        ]
        raw_conn = _make_memory_db(rows)
        versioned = _VersionedConn(raw_conn, version=0)
        try:
            self.services_obj.db = versioned
            pc = self._make_pc_stub("cp_lv100", desc=True)

            first = pc.fetch_filtered_pokemon()
            self.assertEqual(
                [r["individual_id"] for r in first], ["mewtwo-a", "mewtwo-b"]
            )

            # Mutate EVs in place (COUNT(*) remains 2) and bump collection_version.
            boosted_data = dict(rows[1]["data"])
            boosted_data["ev"] = {k: 252 for k in _MEWTWO_BASE_STATS}
            raw_conn.execute(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                (json.dumps(boosted_data), "mewtwo-b"),
            )
            raw_conn.commit()
            versioned.collection_version = 1

            second = pc.fetch_filtered_pokemon()
            self.assertEqual(
                [r["individual_id"] for r in second], ["mewtwo-b", "mewtwo-a"]
            )
        finally:
            raw_conn.close()
            self.services_obj.db = self.conn

    def test_ev_gain_invalidates_show_event_when_count_unchanged(self):
        versioned = _VersionedConn(self.conn, version=0)
        self.services_obj.db = versioned
        pc = self._make_pc_stub("cp_lv100", desc=True)
        pc.pokemon_grid = _FakeGrid(count=len(self.rows))
        pc._last_collection_version = None
        refreshed = []

        def _fake_refresh():
            refreshed.append(versioned.collection_version)
            pc._pokemon_cache = None
            pc.fetch_filtered_pokemon()

        pc.refresh_pokemon_grid = _fake_refresh

        # Prime cache at version 0.
        pc.fetch_filtered_pokemon()

        # Same count + same version -> no redundant rebuild.
        pc.showEvent(mock.MagicMock())
        self.assertEqual(refreshed, [])

        # Same count + incremented collection_version -> must rebuild.
        versioned.collection_version = 1
        pc.showEvent(mock.MagicMock())
        self.assertEqual(refreshed, [1])

        # Subsequent showEvent at version 1 -> settled again.
        pc.showEvent(mock.MagicMock())
        self.assertEqual(refreshed, [1])

    def test_legacy_mewtwo_rows_yield_12297_not_600(self):
        cases = [
            ("missing-both", "mewtwo", 150, {"iv": dict(_ALL_31_IV), "ev": dict(_ALL_0_EV)}),
            (
                "none-base-xp-stats",
                "mewtwo",
                150,
                {
                    "base_stats": None,
                    "stats": {"xp": 0},
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "empty-both",
                "mewtwo",
                150,
                {
                    "base_stats": {},
                    "stats": {},
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "xp-dict-both",
                "mewtwo",
                150,
                {
                    "base_stats": {"xp": 0},
                    "stats": {"xp": 0},
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "empty-base-valid-stats",
                "mewtwo",
                150,
                {
                    "base_stats": {},
                    "stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "xp-base-valid-stats",
                "mewtwo",
                150,
                {
                    "base_stats": {"xp": 0},
                    "stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "long-key-stats",
                "mewtwo",
                150,
                {
                    "stats": dict(_MEWTWO_LONG_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "underscore-key-stats",
                "mewtwo",
                150,
                {
                    "stats": dict(_MEWTWO_UNDERSCORE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "id-fallback",
                "mewtwo-legacy",
                150,
                {
                    "stats": {"xp": 0},
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
        ]
        rows = [
            {
                "individual_id": ind_id,
                "name": name,
                "level": 5,
                "pokedex_id": pokedex_id,
                "data": data,
            }
            for ind_id, name, pokedex_id, data in cases
        ]
        conn = _make_memory_db(rows)
        try:
            self.services_obj.db = conn
            pc = self._make_pc_stub("cp_lv100", desc=True)
            by_id = {r["individual_id"]: r for r in pc.fetch_filtered_pokemon()}
            for ind_id, _name, _pid, _data in cases:
                with self.subTest(case=ind_id):
                    self.assertEqual(by_id[ind_id]["_sort_value"], 12297)
        finally:
            conn.close()
            self.services_obj.db = self.conn

    def test_business_calculate_cp_from_dict_legacy_shapes(self):
        legacy_cases = [
            (
                "empty-base-valid-stats",
                {
                    "level": 100,
                    "base_stats": {},
                    "stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "none-base-valid-stats",
                {
                    "level": 100,
                    "base_stats": None,
                    "stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "invalid-base-valid-stats",
                {
                    "level": 100,
                    "base_stats": {"xp": 0},
                    "stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "long-key-base-stats",
                {
                    "level": 100,
                    "base_stats": dict(_MEWTWO_LONG_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "long-key-stats",
                {
                    "level": 100,
                    "stats": dict(_MEWTWO_LONG_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
            (
                "underscore-key-stats",
                {
                    "level": 100,
                    "stats": dict(_MEWTWO_UNDERSCORE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            ),
        ]
        for label, payload in legacy_cases:
            with self.subTest(case=label):
                self.assertEqual(self.business.calculate_cp_from_dict(payload), 12297)
                self.assertEqual(
                    _parse_cp_at_100_from_tooltip(
                        self.business.cp_breakdown_tooltip(payload)
                    ),
                    12297,
                )

        # Preserve existing contracts: empty stats clamps to 10; corrupt non-dict raises.
        self.assertEqual(
            self.business.calculate_cp_from_dict({"stats": {}, "level": 1}), 10
        )
        with self.assertRaises(Exception):
            self.business.calculate_cp_from_dict({"stats": "corrupt", "level": 50})
        # Corrupt base_stats with empty stats must still raise rather than clamp to 10.
        with self.assertRaises(Exception):
            self.business.calculate_cp_from_dict(
                {"base_stats": "corrupt", "stats": {}, "level": 50}
            )
        # Non-empty partial base_stats takes precedence over {"xp": 0} stats (matches pc_box.py).
        partial_base = {
            "hp": 106,
            "atk": 110,
            "def": 90,
            "spa": 154,
            "spd": 90,
        }
        partial_cp = self.business.calculate_cp_from_dict(
            {"base_stats": partial_base, "stats": {"xp": 0}, "level": 100}
        )
        self.assertGreater(partial_cp, 10)

    def test_form_id_takes_precedence_over_hyphen_stripped_name(self):
        expected_mega_x = self.business.calculate_cp_from_dict(
            {
                "level": 100,
                "base_stats": dict(_MEWTWO_MEGA_X_BASE_STATS),
                "iv": dict(_ALL_31_IV),
                "ev": dict(_ALL_0_EV),
            }
        )
        self.assertNotEqual(expected_mega_x, 12297)
        rows = [
            {
                "individual_id": "mega-hyphen",
                "name": "mewtwo-legacy",
                "level": 5,
                "pokedex_id": 10043,
                "data": {
                    "stats": {"xp": 0},
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            },
            {
                "individual_id": "mega-base-name",
                "name": "mewtwo",
                "level": 5,
                "pokedex_id": 10043,
                "data": {
                    "stats": {"xp": 0},
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            },
        ]
        conn = _make_memory_db(rows)
        try:
            self.services_obj.db = conn
            pc = self._make_pc_stub("cp_lv100", desc=True)
            by_id = {r["individual_id"]: r for r in pc.fetch_filtered_pokemon()}
            self.assertEqual(by_id["mega-hyphen"]["_sort_value"], expected_mega_x)
            self.assertEqual(by_id["mega-base-name"]["_sort_value"], expected_mega_x)
        finally:
            conn.close()
            self.services_obj.db = self.conn

    def test_db_instance_replacement_with_same_filename_invalidates_cache(self):
        class _SameNameDB:
            def __init__(self, conn, path_name="ankimon.db", version=0):
                self._conn = conn
                self.db_path = Path(path_name)
                self.collection_version = version

            def execute(self, *args, **kwargs):
                return self._conn.execute(*args, **kwargs)

        row_a = [
            {
                "individual_id": "mewtwo-only",
                "name": "mewtwo",
                "level": 50,
                "pokedex_id": 150,
                "data": {
                    "base_stats": dict(_MEWTWO_BASE_STATS),
                    "iv": dict(_ALL_31_IV),
                    "ev": dict(_ALL_0_EV),
                },
            }
        ]
        row_b = [
            {
                "individual_id": "caterpie-only",
                "name": "caterpie",
                "level": 50,
                "pokedex_id": 10,
                "data": {
                    "base_stats": dict(_CATERPIE_BASE_STATS),
                    "iv": dict(_ALL_10_IV),
                    "ev": dict(_ALL_0_EV),
                },
            }
        ]
        conn_a = _make_memory_db(row_a)
        conn_b = _make_memory_db(row_b)
        db_a = _SameNameDB(conn_a, "ankimon.db", version=0)
        db_b = _SameNameDB(conn_b, "ankimon.db", version=0)
        try:
            self.services_obj.db = db_a
            pc = self._make_pc_stub("cp_lv100", desc=True)
            pc.pokemon_grid = _FakeGrid(count=1)
            refreshed = []

            def _fake_refresh():
                refreshed.append(self.services_obj.db)
                pc._pokemon_cache = None
                pc.fetch_filtered_pokemon()

            pc.refresh_pokemon_grid = _fake_refresh
            first = pc.fetch_filtered_pokemon()
            self.assertEqual([r["individual_id"] for r in first], ["mewtwo-only"])

            self.services_obj.db = db_b
            pc.showEvent(mock.MagicMock())
            self.assertEqual(len(refreshed), 1)
            second = pc.fetch_filtered_pokemon()
            self.assertEqual([r["individual_id"] for r in second], ["caterpie-only"])
        finally:
            conn_a.close()
            conn_b.close()
            self.services_obj.db = self.conn

    def test_all_lang_files_have_cp_lv100_label_no_duplicates_and_match_en_keys(self):
        def _load_no_dupes(path: Path):
            seen = []

            def _hook(pairs):
                keys = [k for k, _ in pairs]
                dupes = {k for k in keys if keys.count(k) > 1}
                if dupes:
                    raise AssertionError(
                        f"Duplicate keys in {path.name}: {sorted(dupes)}"
                    )
                seen.extend(keys)
                return dict(pairs)

            data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_hook)
            return data

        actual_files = tuple(sorted(p.name for p in _LANG_DIR.glob("*_text.json")))
        self.assertEqual(actual_files, _EXPECTED_LANG_FILES)

        en_data = _load_no_dupes(_LANG_DIR / "en_text.json")
        self.assertIn("cp_lv100_label", en_data)
        en_keys = set(en_data.keys())

        for filename in _EXPECTED_LANG_FILES:
            data = _load_no_dupes(_LANG_DIR / filename)
            self.assertIn("cp_lv100_label", data, msg=f"Missing in {filename}")
            self.assertEqual(
                data["cp_lv100_label"],
                _EXPECTED_CP_LV100_LABELS[filename],
                msg=f"Unexpected cp_lv100_label in {filename}",
            )
            self.assertEqual(
                set(data.keys()),
                en_keys,
                msg=f"Key set mismatch in {filename}",
            )


class _VersionedConn:
    """Thin proxy around sqlite3.Connection that exposes ``collection_version``."""

    def __init__(self, conn, version: int = 0):
        self._conn = conn
        self.collection_version = version

    def execute(self, *args, **kwargs):
        return self._conn.execute(*args, **kwargs)

    def commit(self):
        return self._conn.commit()

    def close(self):
        return self._conn.close()


class _FakeGrid:
    def __init__(self, count: int):
        self._count = count

    def count(self) -> int:
        return self._count


def _load_database_manager_headless():
    """Load Ankimon.pyobj.database_manager cleanly and restore sys.modules."""
    if str(_SRC) not in sys.path:
        sys.path.insert(0, str(_SRC))
    tracked = (
        "aqt",
        "Ankimon",
        "Ankimon.resources",
        "Ankimon.pyobj",
        "Ankimon.pyobj.database_manager",
        "Ankimon.pyobj.legacy_migration",
        "Ankimon.functions",
        "Ankimon.functions.pokedex_functions",
        "Ankimon.functions.hp_recovery",
        "Ankimon.services",
        "Ankimon.save_import",
        "Ankimon.utils",
    )
    saved = {name: sys.modules.get(name) for name in tracked}
    try:
        sys.modules["aqt"] = None
        for name in (
            "Ankimon.resources",
            "Ankimon.pyobj.database_manager",
            "Ankimon.pyobj.legacy_migration",
            "Ankimon.functions.pokedex_functions",
            "Ankimon.functions.hp_recovery",
            "Ankimon.services",
            "Ankimon.save_import",
            "Ankimon.utils",
        ):
            sys.modules.pop(name, None)
        for pkg in ("Ankimon", "Ankimon.pyobj", "Ankimon.functions"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod
        resources = importlib.import_module("Ankimon.resources")
        db_mod = importlib.import_module("Ankimon.pyobj.database_manager")
        return db_mod, resources
    finally:
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val


class TestDBCollectionVersion(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self._saved_modules = {
            name: mod
            for name, mod in sys.modules.items()
            if name == "aqt" or name == "Ankimon" or name.startswith("Ankimon.")
        }
        self.db_mod, self.resources = _load_database_manager_headless()
        # Keep lightweight package markers during method calls that lazy-import siblings;
        # tearDown restores sys.modules identically.
        sys.modules["aqt"] = None
        for pkg in ("Ankimon", "Ankimon.pyobj", "Ankimon.functions"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod
        self._orig_user_path = self.db_mod.user_path
        self.db_mod.user_path = self.tmp_path
        self.db = self.db_mod.AnkimonDB(db_path=self.tmp_path / "main.db")

    def tearDown(self):
        try:
            self.db.close()
        finally:
            self.db_mod.user_path = self._orig_user_path
            for name in list(sys.modules):
                if (
                    name == "aqt" or name == "Ankimon" or name.startswith("Ankimon.")
                ) and name not in self._saved_modules:
                    sys.modules.pop(name, None)
            for name, val in self._saved_modules.items():
                sys.modules[name] = val
            self._tmpdir.cleanup()

    def _base_pokemon(self, ind_id="poke-1", name="mewtwo", species_id=150, **extra):
        record = {
            "individual_id": ind_id,
            "name": name,
            "id": species_id,
            "level": 50,
            "xp": 0,
            "current_hp": 100,
            "base_stats": dict(_MEWTWO_BASE_STATS),
            "iv": dict(_ALL_31_IV),
            "ev": dict(_ALL_0_EV),
            "attacks": ["psychic"],
        }
        record.update(extra)
        return record

    def test_collection_version_increments_on_every_mutation_and_lifecycle_change(self):
        v0 = self.db.collection_version
        self.assertIsInstance(v0, int)

        # save_pokemon insert & update
        self.assertTrue(self.db.save_pokemon(self._base_pokemon("p1")))
        v1 = self.db.collection_version
        self.assertGreater(v1, v0)

        updated = self._base_pokemon("p1", ev={k: 100 for k in _MEWTWO_BASE_STATS})
        self.assertTrue(self.db.save_pokemon(updated))
        v2 = self.db.collection_version
        self.assertGreater(v2, v1)

        # save_main_pokemon
        self.assertTrue(self.db.save_main_pokemon(self._base_pokemon("p1")))
        v3 = self.db.collection_version
        self.assertGreater(v3, v2)

        # _patch_pokemon declined does not bump; committed does bump
        self.assertIsNone(self.db._patch_pokemon("p1", lambda _d: None))
        self.assertEqual(self.db.collection_version, v3)

        def _gain_ev(data):
            data["ev"] = {k: 200 for k in _MEWTWO_BASE_STATS}
            return data

        self.assertIsNotNone(self.db._patch_pokemon("p1", _gain_ev))
        v4 = self.db.collection_version
        self.assertGreater(v4, v3)

        # consume_item_and_save_main_pokemon rollback/miss does not bump; commit does
        self.db.add_item("Protein", 1)
        self.assertFalse(
            self.db.consume_item_and_save_main_pokemon(
                "Protein",
                self._base_pokemon("p1"),
                expected_pokemon_data={"individual_id": "wrong"},
            )
        )
        self.assertEqual(self.db.collection_version, v4)

        current_p1 = self.db.get_main_pokemon()
        next_p1 = dict(current_p1)
        next_p1["ev"] = dict(current_p1["ev"], atk=210)
        self.assertTrue(
            self.db.consume_item_and_save_main_pokemon(
                "Protein",
                next_p1,
                expected_pokemon_data=current_p1,
            )
        )
        v5 = self.db.collection_version
        self.assertGreater(v5, v4)

        # pokemon_reward_transaction
        with self.db.pokemon_reward_transaction("p1") as rec:
            rec["ev"]["spe"] = 252
        v6 = self.db.collection_version
        self.assertGreater(v6, v5)

        # update_pokemon_attacks
        current_p1 = self.db.get_pokemon("p1")
        self.assertIsNotNone(
            self.db.update_pokemon_attacks("p1", current_p1, ["psychic", "shadow-ball"])
        )
        v7 = self.db.collection_version
        self.assertGreater(v7, v6)

        # set_main_pokemon with second pokemon
        self.assertTrue(self.db.save_pokemon(self._base_pokemon("p2", "caterpie", 10)))
        v8 = self.db.collection_version
        self.assertGreater(v8, v7)
        self.assertTrue(self.db.set_main_pokemon("p2"))
        v9 = self.db.collection_version
        self.assertGreater(v9, v8)

        # replace_pokemon
        self.assertTrue(
            self.db.replace_pokemon(self._base_pokemon("p2-replaced", "caterpie", 10), "p2")
        )
        v10 = self.db.collection_version
        self.assertGreater(v10, v9)

        # delete_pokemon
        self.assertTrue(self.db.delete_pokemon("p2-replaced"))
        v11 = self.db.collection_version
        self.assertGreater(v11, v10)

        # regenerate_pokemon_hp (wounded pokemon)
        def _wound(data):
            data["current_hp"] = 1
            data["hp_regen_at"] = 0
            return data

        self.assertIsNotNone(self.db._patch_pokemon("p1", _wound))
        v12 = self.db.collection_version
        gained = self.db.regenerate_pokemon_hp("p1", now=10**9, heal=True)
        self.assertTrue(gained)
        v13 = self.db.collection_version
        self.assertGreater(v13, v12)

        # switch_database
        self.assertTrue(self.db.switch_database("other.db"))
        v14 = self.db.collection_version
        self.assertGreater(v14, v13)

        # close (_close_locked)
        self.assertTrue(self.db.close())
        v15 = self.db.collection_version
        self.assertGreater(v15, v14)

    def test_collection_version_deferred_until_outer_commit_and_cleared_on_rollback(self):
        self.assertTrue(self.db.save_pokemon(self._base_pokemon("p1")))
        v0 = self.db.collection_version

        conn = self.db._get_connection()
        conn._disable_commit = True
        try:
            with conn:
                with self.db.pokemon_reward_transaction("p1") as rec:
                    rec["ev"]["atk"] = 252
                # Still uncommitted inside outer transaction -> version must NOT bump yet.
                self.assertEqual(self.db.collection_version, v0)
                self.assertTrue(conn._dirty_collection_version)
        finally:
            conn._disable_commit = False

        # Outer commit completed -> version must now have bumped.
        v1 = self.db.collection_version
        self.assertGreater(v1, v0)
        self.assertFalse(conn._dirty_collection_version)

        # Rollback path must clear dirty flag without bumping version.
        conn._disable_commit = True
        try:
            with self.assertRaises(RuntimeError):
                with conn:
                    with self.db.pokemon_reward_transaction("p1") as rec:
                        rec["ev"]["def"] = 252
                    self.assertTrue(conn._dirty_collection_version)
                    raise RuntimeError("abort outer tx")
        finally:
            conn._disable_commit = False
        self.assertEqual(self.db.collection_version, v1)
        self.assertFalse(conn._dirty_collection_version)

    def test_mobile_undo_bumps_collection_version_even_if_refresh_fails(self):
        self.assertTrue(self.db.save_pokemon(self._base_pokemon("p1")))
        v_before = self.db.collection_version

        mobile_undo_path = _SRC / "Ankimon" / "functions" / "mobile_undo.py"
        fake_sync = _make_module(
            "Ankimon.functions.mobile_sync",
            mobile_permission=lambda _db: "ok",
            mobile_sync_guard=lambda wait=False: contextlib.nullcontext(),
            _publish_mobile_queue=lambda *a, **k: None,
        )
        fake_events = _make_module(
            "Ankimon.events",
            events=types.SimpleNamespace(emit=lambda *a, **k: None),
        )
        fake_services_mod = _make_module(
            "Ankimon.services",
            services=types.SimpleNamespace(db=None, logger=None),
        )
        saved = {
            name: sys.modules.get(name)
            for name in (
                "Ankimon.functions.mobile_sync",
                "Ankimon.events",
                "Ankimon.services",
                "Ankimon.functions.mobile_undo",
                "Ankimon.save_sync",
            )
        }
        try:
            sys.modules["Ankimon.functions.mobile_sync"] = fake_sync
            sys.modules["Ankimon.events"] = fake_events
            sys.modules["Ankimon.services"] = fake_services_mod
            importlib.import_module("Ankimon.save_sync")
            spec = importlib.util.spec_from_file_location(
                "Ankimon.functions.mobile_undo", mobile_undo_path
            )
            mobile_undo = importlib.util.module_from_spec(spec)
            sys.modules["Ankimon.functions.mobile_undo"] = mobile_undo
            spec.loader.exec_module(mobile_undo)

            conn = self.db._get_connection()
            conn.execute(
                "INSERT INTO pending_mobile_battles "
                "(id, revlog_id, card_id, ease, review_time, review_type, queued_at, resolved) "
                "VALUES (1, 1001, 1, 3, 1000, 1, 1000, 0)"
            )
            conn.commit()
            with conn:
                with mobile_undo.record(conn, "bulk"):
                    conn.execute(
                        "UPDATE pending_mobile_battles SET resolved = 1 WHERE id = 1"
                    )
                    conn.execute("DELETE FROM captured_pokemon WHERE individual_id = 'p1'")
            self.db.mobile_move_connection = lambda: contextlib.nullcontext(conn)
            latest = mobile_undo.latest(self.db)
            self.assertIsNotNone(latest)

            # Even when services.db is NOT self.db, undo must bump collection_version.
            undone = mobile_undo.undo(self.db, latest["id"])
            self.assertEqual(undone, 1)
            self.assertGreater(self.db.collection_version, v_before)
        finally:
            for name, val in saved.items():
                if val is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = val


if __name__ == "__main__":
    unittest.main()
