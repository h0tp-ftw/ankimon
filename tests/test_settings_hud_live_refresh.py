"""Regression tests for issue #1347: HUD settings must refresh immediately on save.

Both ``AnkimonItemsWeb._refresh_native_windows()`` and
``SettingsWindow._refresh_live_windows()`` previously guarded
``services.reviewer.refresh_hud()`` with ``is_alive(services.reviewer)``.
``is_alive()`` probes ``obj.objectName()`` (a Qt ``QObject`` method), whereas
``Reviewer_Manager`` is a plain Python class with no ``objectName()`` — so the
guard always returned ``False`` and saving HUD settings never refreshed the live
reviewer HUD until the next card.
"""

import importlib
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from conftest import isolated_modules

_SRC = Path(__file__).parent.parent / "src"


class _PlainReviewer:
    """Plain Python object matching Reviewer_Manager (no QObject.objectName())."""

    def __init__(self):
        self.calls = 0

    def refresh_hud(self):
        self.calls += 1


def _install_qt_stubs():
    aqt = types.ModuleType("aqt")
    aqt.__path__ = []
    for cls_name in (
        "QDialog",
        "QVBoxLayout",
        "QWebEngineView",
        "QWebEnginePage",
    ):
        setattr(
            aqt,
            cls_name,
            type(cls_name, (), {"__init__": lambda self, *a, **k: None}),
        )
    aqt.mw = types.SimpleNamespace(state="review")
    aqt.gui_hooks = MagicMock()

    aqt_qt = types.ModuleType("aqt.qt")
    for name in ("Qt", "QUrl", "QFrame", "QWebEngineProfile", "QWebEngineScript"):
        setattr(aqt_qt, name, MagicMock())
    for cls_name in (
        "QWidget",
        "QVBoxLayout",
        "QLabel",
        "QLineEdit",
        "QPushButton",
        "QRadioButton",
        "QHBoxLayout",
        "QMainWindow",
        "QScrollArea",
        "QButtonGroup",
        "QComboBox",
        "QMessageBox",
        "QPixmap",
        "QPainter",
        "QPainterPath",
        "QRectF",
    ):
        setattr(
            aqt_qt,
            cls_name,
            type(cls_name, (), {"__init__": lambda self, *a, **k: None}),
        )

    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = MagicMock()

    aqt_utils = types.ModuleType("aqt.utils")
    aqt_utils.tooltip = lambda *a, **k: None
    aqt_utils.showInfo = lambda *a, **k: None
    aqt_utils.showWarning = lambda *a, **k: None

    sys.modules["aqt"] = aqt
    sys.modules["aqt.qt"] = aqt_qt
    sys.modules["aqt.theme"] = aqt_theme
    sys.modules["aqt.utils"] = aqt_utils
    return aqt


def _ensure_packages():
    for pkg in (
        "Ankimon",
        "Ankimon.functions",
        "Ankimon.pyobj",
        "Ankimon.ankimon_items_web",
    ):
        mod = sys.modules.get(pkg)
        if mod is None or not hasattr(mod, "__path__"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod


@pytest.fixture(scope="module")
def web_and_legacy_settings():
    _ensure_packages()
    with isolated_modules(
        "PyQt6",
        "aqt",
        extra=(
            "Ankimon.ankimon_items_web.shop_obj",
            "Ankimon.pyobj.settings_window",
            "Ankimon.singletons",
        ),
    ):
        _install_qt_stubs()
        shop_mod = importlib.import_module("Ankimon.ankimon_items_web.shop_obj")
        settings_mod = importlib.import_module("Ankimon.pyobj.settings_window")
        singletons_mod = types.ModuleType("Ankimon.singletons")
        singletons_mod._WINDOW_CACHE = {}
        singletons_mod._items_web_window = None
        sys.modules["Ankimon.singletons"] = singletons_mod
        yield shop_mod, settings_mod, singletons_mod


def _make_fake_aqt(state):
    aqt = types.ModuleType("aqt")
    aqt.mw = types.SimpleNamespace(state=state)
    return aqt


def _call_web_refresh(shop_mod, singletons_mod, reviewer, state):
    stub_self = types.SimpleNamespace()
    with (
        patch.dict(
            sys.modules,
            {"aqt": _make_fake_aqt(state), "Ankimon.singletons": singletons_mod},
        ),
        patch.object(shop_mod.services, "reviewer", reviewer),
        patch.object(shop_mod.services, "trainer_card", None),
        patch.object(singletons_mod, "_WINDOW_CACHE", {}),
    ):
        shop_mod.AnkimonItemsWeb._refresh_native_windows(stub_self)


def _call_legacy_refresh(settings_mod, singletons_mod, reviewer, state):
    stub_self = types.SimpleNamespace(config={})
    fake_aqt = _make_fake_aqt(state)
    with (
        patch.dict(
            sys.modules,
            {"aqt": fake_aqt, "Ankimon.singletons": singletons_mod},
        ),
        patch.object(settings_mod, "mw", fake_aqt.mw),
        patch.object(settings_mod.services, "reviewer", reviewer),
        patch.object(settings_mod.services, "trainer_card", None),
        patch.object(singletons_mod, "_WINDOW_CACHE", {}),
        patch.object(singletons_mod, "_items_web_window", None),
    ):
        settings_mod.SettingsWindow._refresh_live_windows(stub_self)


@pytest.mark.parametrize("target", ["web", "legacy"])
def test_refresh_hud_called_during_review_for_plain_reviewer(
    web_and_legacy_settings, target
):
    shop_mod, settings_mod, singletons_mod = web_and_legacy_settings
    reviewer = _PlainReviewer()
    assert not hasattr(reviewer, "objectName")

    if target == "web":
        _call_web_refresh(shop_mod, singletons_mod, reviewer, "review")
    else:
        _call_legacy_refresh(settings_mod, singletons_mod, reviewer, "review")

    assert reviewer.calls == 1


@pytest.mark.parametrize("target", ["web", "legacy"])
@pytest.mark.parametrize("state", ["deckBrowser", "overview"])
def test_refresh_hud_skipped_outside_review(web_and_legacy_settings, target, state):
    shop_mod, settings_mod, singletons_mod = web_and_legacy_settings
    reviewer = _PlainReviewer()

    if target == "web":
        _call_web_refresh(shop_mod, singletons_mod, reviewer, state)
    else:
        _call_legacy_refresh(settings_mod, singletons_mod, reviewer, state)

    assert reviewer.calls == 0


@pytest.mark.parametrize("target", ["web", "legacy"])
def test_refresh_hud_noop_when_reviewer_is_none(web_and_legacy_settings, target):
    shop_mod, settings_mod, singletons_mod = web_and_legacy_settings

    if target == "web":
        _call_web_refresh(shop_mod, singletons_mod, None, "review")
    else:
        _call_legacy_refresh(settings_mod, singletons_mod, None, "review")
