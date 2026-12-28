"""The Rare Encounter Alert pop-up window, and how it is reached.

The window and its page live together in
``dialog_boxes/rare_encounter_alerts/``. The page finds its stylesheets by a
path relative to itself, and the presenter reaches the window by a lazy
import, so moving the files breaks both without any other test noticing. The
window's module is the genuine one; only its Qt import surface is stubbed,
because Anki is absent headlessly (same contract as the Item Wishlist pop-up).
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
_MODULE = "Ankimon.dialog_boxes.rare_encounter_alerts.rare_encounter_alerts"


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
            "Ankimon.dialog_boxes.rare_encounter_alerts",
            _MODULE,
        ),
    ):
        sys.modules["aqt"] = aqt
        sys.modules["aqt.qt"] = aqt_qt
        sys.modules["aqt.theme"] = aqt_theme
        yield importlib.import_module(_MODULE)


def test_the_window_loads_the_page_that_sits_beside_it(window):
    page = Path(window.__file__).with_name("rare_encounter_alerts.html")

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
        "rare_encounter_alerts.css",
        "rare_encounter_alerts.js",
    }
    missing = [ref for ref in linked if not (page.parent / ref).is_file()]
    assert not missing, f"linked from {page.parent}, but not there: {missing}"


def test_the_page_has_exactly_one_button(window):
    """The alert offers one action: Close."""
    page = window.PAGE.read_text(encoding="utf-8")

    buttons = re.findall(r"<button[^>]*>([^<]*)</button>", page)
    assert buttons == ["Close"], buttons


def test_the_presenter_reaches_this_window(window):
    """The import is lazy, inside the method, so a stale path would first fail
    when a player gets an alert."""
    presenter = ast.parse(
        (_SRC / "Ankimon" / "gui_presenter.py").read_text(encoding="utf-8")
    )
    method = next(
        node
        for node in ast.walk(presenter)
        if isinstance(node, ast.FunctionDef)
        and node.name == "show_rare_encounter_alert"
    )
    (target,) = [node for node in ast.walk(method) if isinstance(node, ast.ImportFrom)]

    assert target.level == 1  # From the add-on's package, wherever it is installed.
    assert [alias.name for alias in target.names] == ["show_rare_encounter_alert"]
    assert importlib.import_module(f"Ankimon.{target.module}") is window
    assert callable(window.show_rare_encounter_alert)


def test_the_headless_presenter_records_the_alert():
    """Without a GUI the port records a dialog event and counts the alert as out."""
    from Ankimon.events import events
    from Ankimon.ui_port import HeadlessPresenter

    presenter = HeadlessPresenter()
    events.enable()
    events.drain()
    try:
        out = presenter.show_rare_encounter_alert(
            "Mewtwo", shiny=False, groups=("legendary", "mega"), pokemon_id=150
        )
        recorded = events.drain()
    finally:
        events.disable()
        events.drain()

    assert out is True
    alert = [e for e in recorded if e.get("dialog") == "rare_encounter_alert"]
    assert len(alert) == 1, recorded
    assert alert[0]["pokemon"] == "Mewtwo"
    assert alert[0]["groups"] == ["legendary", "mega"]


def test_the_pop_up_respects_show_sprites(window, monkeypatch):
    """Show Sprites Across Ankimon decides whether the picture shows.

    The page hides its picture from the payload's ``sprites`` flag; this
    proves the flag really follows the setting at the window's door.
    """
    from Ankimon.services import services

    class _AlivePopup:
        """Stands in for the open window, so the test never builds Qt."""

        def objectName(self):
            return "RareEncounterAlertPopup"

        def __init__(self):
            self.payload = None

        def show_content(self, payload):
            self.payload = payload
            return True

    fake = _AlivePopup()
    monkeypatch.setattr(window, "_popup", fake)
    settings = types.SimpleNamespace(get=lambda key, default=None: default)
    monkeypatch.setattr(services, "settings", settings)

    # Sprites on (the setting's default): the flag goes out true.
    assert window.show_rare_encounter_alert("Mewtwo", groups=("legendary",), pokemon_id=150) is True
    assert fake.payload["sprites"] is True
    assert fake.payload["groups"] == ["legendary"]
    assert fake.payload["new_encounter"] is False

    # Sprites off: the flag says so, and the page hides the picture.
    settings.get = lambda key, default=None: (
        False if key == "gui.show_sprites_across_ankimon" else default
    )
    assert window.show_rare_encounter_alert("Pikachu", pokemon_id=25) is True
    assert fake.payload["sprites"] is False
