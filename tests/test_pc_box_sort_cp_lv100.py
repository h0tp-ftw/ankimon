"""Headless regression tests for sorting PC Box by projected CP at Level 100 (#1100)."""

import ast
import importlib.util
import json
import re
import sqlite3
import sys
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
        "Ankimon.functions.pokedex_functions": {
            "find_details_move": lambda m: {"type": "Normal"},
            "get_all_pokemon_moves": lambda *a, **k: [],
            "format_lore_name": lambda s: s,
            "get_pretty_name_for_name": lambda s: str(s).title(),
            "search_pokedex_by_id": lambda i: "pikachu",
            "items_cost_index_for": lambda *a, **k: None,
            "normalize_item_identifier": lambda s: s,
            "search_pokedex": lambda *a, **k: [],
        },
        "Ankimon.functions.gui_functions": {
            "type_icon_path": lambda *a, **k: Path("/nonexistent"),
            "move_category_path": lambda *a, **k: Path("/nonexistent"),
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
    except BaseException:
        cleanup()
        raise

    return pc_box, business, services_obj, cleanup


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
        cls.pc_box, cls.business, cls.services_obj, cls._cleanup = (
            _load_pc_box_headless()
        )

    @classmethod
    def tearDownClass(cls):
        cls._cleanup()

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


if __name__ == "__main__":
    unittest.main()
