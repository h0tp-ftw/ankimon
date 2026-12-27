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


def test_export_to_pkmn_showdown_does_not_mutate_zero_evs(showdown_env):
    mod = showdown_env.module
    app = showdown_env.app
    main_pokemon = sys.modules["Ankimon.singletons"].main_pokemon
    main_pokemon.ev = {
        "hp": 252,
        "atk": 252,
        "def": 4,
        "spa": 0,
        "spd": 0,
        "spe": 0,
    }
    invalidated = []
    main_pokemon.invalidate_cp_cache = lambda: invalidated.append(True)

    mod.export_to_pkmn_showdown()

    assert main_pokemon.ev == {
        "hp": 252,
        "atk": 252,
        "def": 4,
        "spa": 0,
        "spd": 0,
        "spe": 0,
    }
    assert invalidated == []
    assert (
        "EVs: 252 HP / 252 Atk / 4 Def / 0 SpA / 0 SpD / 0 Spe"
        in app.clipboard().text()
    )


def test_export_to_pkmn_showdown_adds_one_hp_ev_when_total_is_zero(showdown_env):
    mod = showdown_env.module
    app = showdown_env.app
    main_pokemon = sys.modules["Ankimon.singletons"].main_pokemon
    main_pokemon.ev = {
        "hp": 0,
        "atk": 0,
        "def": 0,
        "spa": 0,
        "spd": 0,
        "spe": 0,
    }
    invalidated = []
    main_pokemon.invalidate_cp_cache = lambda: invalidated.append(True)

    mod.export_to_pkmn_showdown()

    assert main_pokemon.ev == {
        "hp": 0,
        "atk": 0,
        "def": 0,
        "spa": 0,
        "spd": 0,
        "spe": 0,
    }
    assert invalidated == []
    assert "EVs: 1 HP / 0 Atk / 0 Def / 0 SpA / 0 SpD / 0 Spe" in app.clipboard().text()


def test_export_main_and_collection_use_same_format_constant(showdown_env, monkeypatch):
    qt_widgets = pytest.importorskip("PyQt6.QtWidgets")
    mod = showdown_env.module
    mw = showdown_env.mw
    QDialog = showdown_env.QDialog

    assert mod.SHOWDOWN_FORMAT == "[Gen 9] Anything Goes"

    mod.export_to_pkmn_showdown()
    main_dlg = mw.findChildren(QDialog, mod.SHOWDOWN_DIALOG_OBJECT_NAME)[0]
    main_text = "\n".join(
        lbl.text() for lbl in main_dlg.findChildren(qt_widgets.QLabel)
    )
    assert mod.SHOWDOWN_FORMAT in main_text
    assert "[Gen 7] Anything Goes" not in main_text

    captured = []

    def fake_exec(self):
        captured.append(self)
        return 0

    monkeypatch.setattr(QDialog, "exec", fake_exec)
    pokemon_rows = [
        {
            "name": "Pikachu",
            "nickname": "Sparky",
            "gender": "M",
            "level": 25,
            "ability": "static",
            "type": ["electric"],
            "attacks": ["Thunderbolt"],
            "ev": {"hp": 252, "atk": 0, "def": 4, "spa": 0, "spd": 0, "spe": 252},
            "iv": {"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31},
        },
        {
            "name": "Bulbasaur",
            "nickname": "",
            "gender": "",
            "level": 10,
            "ability": "overgrow",
            "type": ["grass", "poison"],
            "attacks": ["Vine Whip"],
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
        },
    ]
    monkeypatch.setattr(
        mod.services, "db", SimpleNamespace(get_all_pokemon=lambda: pokemon_rows)
    )
    monkeypatch.setattr(
        mod,
        "show_warning_with_traceback",
        lambda **kw: (_ for _ in ()).throw(kw["exception"]),
    )

    try:
        mod.export_all_pkmn_showdown()
        assert len(captured) == 1
        all_dlg = captured[0]
        all_text = "\n".join(
            lbl.text() for lbl in all_dlg.findChildren(qt_widgets.QLabel)
        )
        assert mod.SHOWDOWN_FORMAT in all_text
        assert "[Gen 7] Anything Goes" not in all_text

        edits = all_dlg.findChildren(qt_widgets.QLineEdit)
        buttons = all_dlg.findChildren(qt_widgets.QPushButton)
        assert len(edits) == 1
        assert len(buttons) == 1
        assert buttons[0].text() == "Suggest a generation"
        assert "Fix Pokemon Export Code" not in buttons[0].text()
        assert "paste its validation message" in all_text.lower()
        clipboard_text = showdown_env.app.clipboard().text()
        assert "Sparky (Pikachu) (M)" in clipboard_text
        assert "EVs: 252 HP / 0 Atk / 4 Def / 0 SpA / 0 SpD / 252 Spe" in clipboard_text
        assert "Bulbasaur" in clipboard_text
        assert "EVs: 1 HP / 0 Atk / 0 Def / 0 SpA / 0 SpD / 0 Spe" in clipboard_text
        assert pokemon_rows[0]["ev"] == {
            "hp": 252,
            "atk": 0,
            "def": 4,
            "spa": 0,
            "spd": 0,
            "spe": 252,
        }
        assert pokemon_rows[1]["ev"] == {
            "hp": 0,
            "atk": 0,
            "def": 0,
            "spa": 0,
            "spd": 0,
            "spe": 0,
        }
    finally:
        for dlg in captured:
            dlg.close()
            dlg.deleteLater()


def test_save_error_code_reports_generation_once(monkeypatch):
    from Ankimon import utils

    warnings = []
    monkeypatch.setattr(
        utils, "show_warning_with_traceback", lambda **kw: warnings.append(kw)
    )
    calls = []
    logger = SimpleNamespace(
        log_and_showinfo=lambda kind, msg: calls.append((kind, msg))
    )

    utils.save_error_code(
        "- Pikachu's Surf can't be transferred from Gen 7.", logger=logger
    )

    assert warnings == []
    assert len(calls) == 1
    kind, msg = calls[0]
    assert kind == "info"
    assert "Please use Gen 7 or lower" in msg
    assert msg.count("Gen 7") == 1


@pytest.mark.parametrize(
    ("error_code", "expected_gen"),
    [
        (
            "- Pikachu's Surf can't be transferred from Gen 7.\n"
            "- Charizard's Toxic can't be transferred from Gen 6.",
            6,
        ),
        ("- Pikachu's Surf can't be transferred from Gen 07.", 7),
        (
            "- Pikachu's Surf can't be transferred from Gen 0.\n"
            "- Charizard's Toxic can't be transferred from Gen 5.",
            5,
        ),
    ],
)
def test_save_error_code_picks_lowest_positive_generation(
    monkeypatch, error_code, expected_gen
):
    from Ankimon import utils

    warnings = []
    monkeypatch.setattr(
        utils, "show_warning_with_traceback", lambda **kw: warnings.append(kw)
    )
    calls = []
    logger = SimpleNamespace(
        log_and_showinfo=lambda kind, msg: calls.append((kind, msg))
    )

    utils.save_error_code(error_code, logger=logger)

    assert warnings == []
    assert len(calls) == 1
    kind, msg = calls[0]
    assert kind == "info"
    assert msg == f"Please use Gen {expected_gen} or lower."


@pytest.mark.parametrize(
    "error_code",
    [
        "",
        "   ",
        "no digits here",
        "can't be transferred from Gen",
        "can't be transferred from Gen 0",
        "unrelated error 123",
        None,
    ],
)
def test_save_error_code_handles_unmatched_text_without_error(monkeypatch, error_code):
    from Ankimon import utils

    warnings = []
    monkeypatch.setattr(
        utils, "show_warning_with_traceback", lambda **kw: warnings.append(kw)
    )
    calls = []
    logger = SimpleNamespace(
        log_and_showinfo=lambda kind, msg: calls.append((kind, msg))
    )

    utils.save_error_code(error_code, logger=logger)

    assert warnings == []
    assert len(calls) == 1
    kind, msg = calls[0]
    assert kind == "info"
    assert msg.strip() != ""
    assert "can't be transferred from Gen" in msg
