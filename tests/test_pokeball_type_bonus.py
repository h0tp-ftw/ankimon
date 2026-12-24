"""Regression tests for case-insensitive Poké Ball type bonuses (#1336)."""

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_SRC = Path(__file__).resolve().parent.parent / "src"


class _MockQWidget:
    def __init__(self, *args, **kwargs):
        pass


def _force_load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def item_window_mod():
    """Load the real ``item_window`` with a stubbed Qt/addon runtime."""
    parent_pkgs = ("Ankimon", "Ankimon.functions", "Ankimon.pyobj")
    stub_names = [
        "aqt",
        "aqt.utils",
        "aqt.qt",
        "PyQt6",
        "PyQt6.QtGui",
        "PyQt6.QtWidgets",
        "PyQt6.QtCore",
        "Ankimon.pyobj.evolution_window",
        "Ankimon.pyobj.InfoLogger",
        "Ankimon.pyobj.pc_box",
        "Ankimon.pyobj.pokemon_obj",
        "Ankimon.pyobj.settings",
        "Ankimon.pyobj.starter_window",
        "Ankimon.pyobj.error_handler",
        "Ankimon.business",
        "Ankimon.functions.pokedex_functions",
        "Ankimon.functions.badges_functions",
        "Ankimon.functions.pokemon_functions",
        "Ankimon.functions.update_main_pokemon",
        "Ankimon.resources",
        "Ankimon.utils",
        "Ankimon.pyobj.item_window",
    ]
    saved = {
        name: sys.modules.get(name)
        for name in (*stub_names, *parent_pkgs, "Ankimon.services")
    }
    try:
        for pkg in parent_pkgs:
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod
        for name in stub_names:
            sys.modules[name] = MagicMock()
        sys.modules["PyQt6.QtWidgets"].QWidget = _MockQWidget
        _force_load("Ankimon.services", _SRC / "Ankimon" / "services.py")
        yield _force_load(
            "Ankimon.pyobj.item_window", _SRC / "Ankimon" / "pyobj" / "item_window.py"
        )
    finally:
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val


@pytest.mark.parametrize(
    ("ball", "enemy_types", "expected"),
    [
        ("net-ball", ["Water"], 60),
        ("net-ball", ["Bug", "Flying"], 60),
        ("net-ball", ["water"], 60),
        ("net-ball", ["Fire"], 50),
        ("dive-ball", ["Water", "Ground"], 60),
        ("dive-ball", ["Grass"], 50),
        ("iron-ball", ["Steel", "Psychic"], 60),
        ("iron-ball", ["Normal"], 50),
        ("net-ball", [], 50),
        ("net-ball", None, 50),
    ],
)
def test_modified_pokeball_chances_matches_types_case_insensitively(
    item_window_mod, ball, enemy_types, expected
):
    win = item_window_mod.ItemWindow.__new__(item_window_mod.ItemWindow)
    win.enemy_pokemon = types.SimpleNamespace(type=enemy_types)
    win.logger = MagicMock()
    assert win.modified_pokeball_chances(ball, 50) == expected
