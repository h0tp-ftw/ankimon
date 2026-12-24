"""Regression tests for GitHub issue #1344 (single Showdown export dialog)."""

import importlib
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from conftest import isolated_modules

_SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture
def showdown_env(monkeypatch):
    """Load ``pokemon_showdown_functions`` with real PyQt6 and a real QWidget ``mw``."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    with isolated_modules("PyQt6", "aqt", "Ankimon"):
        qt_core = pytest.importorskip("PyQt6.QtCore")
        qt_widgets = pytest.importorskip("PyQt6.QtWidgets")
        Qt = qt_core.Qt
        QApplication = qt_widgets.QApplication
        QDialog = qt_widgets.QDialog
        QLabel = qt_widgets.QLabel
        QVBoxLayout = qt_widgets.QVBoxLayout
        QWidget = qt_widgets.QWidget

        app = QApplication.instance() or QApplication([])

        for pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod

        mw = QWidget()
        mw.app = app

        aqt_mod = types.ModuleType("aqt")
        aqt_mod.mw = mw
        aqt_qt = types.ModuleType("aqt.qt")
        aqt_qt.QDialog = QDialog
        aqt_qt.QLabel = QLabel
        aqt_qt.Qt = Qt
        aqt_qt.QVBoxLayout = QVBoxLayout
        sys.modules["aqt"] = aqt_mod
        sys.modules["aqt.qt"] = aqt_qt

        gui_functions = types.ModuleType("Ankimon.functions.gui_functions")
        gui_functions.set_window_icon = lambda _w: None
        sys.modules["Ankimon.functions.gui_functions"] = gui_functions

        pokedex_functions = types.ModuleType("Ankimon.functions.pokedex_functions")
        pokedex_functions.search_pokedex = lambda _name, _key: "OU"
        sys.modules["Ankimon.functions.pokedex_functions"] = pokedex_functions

        url_functions = types.ModuleType("Ankimon.functions.url_functions")
        url_functions.open_browser_window = lambda *_a, **_kw: None
        sys.modules["Ankimon.functions.url_functions"] = url_functions

        utils = types.ModuleType("Ankimon.utils")
        utils.save_error_code = lambda *_a, **_kw: None
        sys.modules["Ankimon.utils"] = utils

        singletons = types.ModuleType("Ankimon.singletons")
        singletons.main_pokemon = SimpleNamespace(
            name="Pikachu",
            gender="M",
            ability="Static",
            level=25,
            type=["electric"],
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31},
            attacks=["Thunderbolt"],
            invalidate_cp_cache=lambda: None,
        )
        singletons.logger = MagicMock()
        sys.modules["Ankimon.singletons"] = singletons

        services_mod = types.ModuleType("Ankimon.services")
        services_mod.services = SimpleNamespace(db=None)
        sys.modules["Ankimon.services"] = services_mod

        error_handler = types.ModuleType("Ankimon.pyobj.error_handler")
        error_handler.show_warning_with_traceback = lambda **_kw: None
        sys.modules["Ankimon.pyobj.error_handler"] = error_handler

        if str(_SRC) not in sys.path:
            sys.path.insert(0, str(_SRC))

        module = importlib.import_module("Ankimon.functions.pokemon_showdown_functions")
        try:
            yield SimpleNamespace(
                module=module,
                mw=mw,
                app=app,
                QDialog=QDialog,
                Qt=Qt,
            )
        finally:
            for dlg in mw.findChildren(QDialog):
                dlg.close()
                dlg.deleteLater()
            mw.close()
            mw.deleteLater()
            app.processEvents()


def test_export_to_pkmn_showdown_closes_previous_dialog_and_deletes_on_close(
    showdown_env,
):
    mod = showdown_env.module
    mw = showdown_env.mw
    app = showdown_env.app
    QDialog = showdown_env.QDialog
    Qt = showdown_env.Qt

    unrelated = QDialog(mw)
    unrelated.setObjectName("UnrelatedDialog")
    unrelated.show()

    mod.export_to_pkmn_showdown()
    dialogs_after_first = mw.findChildren(QDialog, mod.SHOWDOWN_DIALOG_OBJECT_NAME)
    assert len(dialogs_after_first) == 1
    first = dialogs_after_first[0]
    assert first.objectName() == mod.SHOWDOWN_DIALOG_OBJECT_NAME
    assert first.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose) is True
    assert first.isVisible() is True

    destroyed = []
    first.destroyed.connect(lambda *_: destroyed.append(True))

    mod.export_to_pkmn_showdown()
    assert first.isVisible() is False

    app.processEvents()
    assert destroyed == [True]

    dialogs_after_second = mw.findChildren(QDialog, mod.SHOWDOWN_DIALOG_OBJECT_NAME)
    assert len(dialogs_after_second) == 1
    second = dialogs_after_second[0]
    assert second is not first
    assert second.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose) is True
    assert second.isVisible() is True
    assert unrelated.isVisible() is True


def test_export_to_pkmn_showdown_after_user_closes_previous_dialog(showdown_env):
    mod = showdown_env.module
    mw = showdown_env.mw
    app = showdown_env.app
    QDialog = showdown_env.QDialog

    mod.export_to_pkmn_showdown()
    first = mw.findChildren(QDialog, mod.SHOWDOWN_DIALOG_OBJECT_NAME)[0]

    first.close()
    app.processEvents()
    assert mw.findChildren(QDialog, mod.SHOWDOWN_DIALOG_OBJECT_NAME) == []

    mod.export_to_pkmn_showdown()
    dialogs = mw.findChildren(QDialog, mod.SHOWDOWN_DIALOG_OBJECT_NAME)
    assert len(dialogs) == 1
    assert dialogs[0].isVisible() is True
