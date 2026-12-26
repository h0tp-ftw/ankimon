"""The Item Wishlist pop-up window, and where it is found.

The window and its page live together in ``dialog_boxes/item_wishlist/``. The
page finds its stylesheets by a path relative to itself, and the presenter
reaches the window by a lazy import, so moving the files breaks both without
any other test noticing. The window's module is the genuine one; only its Qt
import surface is stubbed, because Anki is absent headlessly (see
``test_item_wishlist_settings``).
"""

import ast
import importlib
import re
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from conftest import isolated_modules

_SRC = Path(__file__).parent.parent / "src"
_MODULE = "Ankimon.dialog_boxes.item_wishlist.wishlist_popup"


@pytest.fixture(scope="module")
def window():
    """Import the real pop-up window once, headlessly."""
    aqt = types.ModuleType("aqt")
    aqt.__path__ = []
    for name in ("QDialog", "QVBoxLayout", "QWebEngineView", "QWebEnginePage"):
        setattr(aqt, name, type(name, (), {"__init__": lambda self, *a, **k: None}))
    aqt.mw = MagicMock()
    aqt.gui_hooks = MagicMock()
    aqt_qt = types.ModuleType("aqt.qt")
    for name in ("Qt", "QUrl", "QWebEngineProfile"):
        setattr(aqt_qt, name, MagicMock())
    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = MagicMock()

    with isolated_modules(
        "PyQt6",
        "aqt",
        extra=(
            "Ankimon.dialog_boxes",
            "Ankimon.dialog_boxes.item_wishlist",
            _MODULE,
        ),
    ):
        sys.modules["aqt"] = aqt
        sys.modules["aqt.qt"] = aqt_qt
        sys.modules["aqt.theme"] = aqt_theme
        yield importlib.import_module(_MODULE)


def test_the_window_loads_the_page_that_sits_beside_it(window):
    page = Path(window.__file__).with_name("wishlist_popup.html")

    assert window.PAGE == page
    assert page.is_file()


def test_the_page_finds_its_parts_from_where_it_lives(window):
    """Stylesheets and script are linked relative to the page itself."""
    page = window.PAGE
    linked = [
        ref.split("?")[0]
        for ref in re.findall(r'(?:href|src)="([^"]+)"', page.read_text(encoding="utf-8"))
        if not ref.startswith("qrc:")
    ]
    # The shared parts, the light theme, and the page's own layout and script.
    assert {Path(ref).name for ref in linked} == {
        "theme.css",
        "pixel-ui.css",
        "wishlist_popup.css",
        "wishlist_popup.js",
    }
    missing = [ref for ref in linked if not (page.parent / ref).is_file()]
    assert not missing, f"linked from {page.parent}, but not there: {missing}"


def test_the_presenter_reaches_this_window(window):
    """The import is lazy, inside the method, so a stale path would first fail
    when a player gets a pop-up."""
    presenter = ast.parse((_SRC / "Ankimon" / "gui_presenter.py").read_text(encoding="utf-8"))
    method = next(
        node
        for node in ast.walk(presenter)
        if isinstance(node, ast.FunctionDef) and node.name == "show_wishlist_popup"
    )
    (target,) = [node for node in ast.walk(method) if isinstance(node, ast.ImportFrom)]

    assert target.level == 1  # From the add-on's package, wherever it is installed.
    assert [alias.name for alias in target.names] == ["show_wishlist_popup"]
    assert importlib.import_module(f"Ankimon.{target.module}") is window
    assert callable(window.show_wishlist_popup)


def test_visiting_the_shop_settles_the_days_notice(window):
    """"Visit shop" writes the day marker before anything else, so the notice
    never shows again today; "Remind me later" is the plain close button and
    writes nothing."""
    tree = ast.parse(
        (Path(window.__file__).with_name("wishlist_popup.py").read_text(encoding="utf-8"))
    )
    open_shop = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "openShop"
    )
    def call_name(node):
        func = node.func
        return func.id if isinstance(func, ast.Name) else func.attr

    names = [
        call_name(node)
        for statement in open_shop.body
        for node in ast.walk(statement)
        if isinstance(node, ast.Call)
    ]
    assert names[0] == "mark_shop_checked_today", (
        "opening the shop must settle the day's notice first"
    )
    assert "open_item_shop" in names

    # The page's wording: the dismissive button asks, it does not settle.
    script = Path(window.__file__).with_name("wishlist_popup.js").read_text(encoding="utf-8")
    assert "'Remind me later'" in script
    assert "'Later'" not in script
    assert "mark_shop_checked_today" not in script  # Only the bridge settles it.
