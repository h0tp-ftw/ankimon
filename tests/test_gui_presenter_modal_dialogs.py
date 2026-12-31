"""Regression tests for the modal move-selection dialogs in ``QtPresenter``.

The windows and their modal mechanism live in
``Ankimon.dialog_boxes.move_selection.move_selection``; the presenter only
delegates to it (the pixel-UI web page first, the native dialogs as fallback).
One test pins that delegation, another the ordering of the mechanism itself:
a foregrounded dialog must already block the other application windows, and
the native dialog is deleted afterwards.
"""

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest


_SRC = Path(__file__).parent.parent / "src"
_MODULE_NAME = "Ankimon.gui_presenter"
_MOVE_SELECTION = "Ankimon.dialog_boxes.move_selection.move_selection"


class _DialogCode:
    Accepted = 1
    Rejected = 0


class _QDialog:
    DialogCode = _DialogCode


@pytest.fixture
def presenter_module(monkeypatch):
    """Load the real presenter with only its Anki imports isolated."""
    for package_name in ("Ankimon", "Ankimon.pyobj"):
        package = types.ModuleType(package_name)
        package.__path__ = [str(_SRC / package_name.replace(".", "/"))]
        package.__package__ = package_name
        monkeypatch.setitem(sys.modules, package_name, package)

    aqt = types.ModuleType("aqt")
    aqt.mw = object()
    aqt.gui_hooks = MagicMock()
    monkeypatch.setitem(sys.modules, "aqt", aqt)

    aqt_qt = types.ModuleType("aqt.qt")
    # The presenter keeps a sync window warm for its next step with a timer.
    aqt_qt.QTimer = MagicMock()
    monkeypatch.setitem(sys.modules, "aqt.qt", aqt_qt)

    aqt_utils = types.ModuleType("aqt.utils")
    aqt_utils.showInfo = lambda *_args, **_kwargs: None
    aqt_utils.showWarning = lambda *_args, **_kwargs: None
    monkeypatch.setitem(sys.modules, "aqt.utils", aqt_utils)

    error_handler = types.ModuleType("Ankimon.pyobj.error_handler")
    error_handler.show_warning_with_traceback = lambda *_args, **_kwargs: None
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.error_handler", error_handler)

    spec = importlib.util.spec_from_file_location(
        _MODULE_NAME, _SRC / "Ankimon" / "gui_presenter.py"
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, _MODULE_NAME, module)
    spec.loader.exec_module(module)
    return module


def _install_dialog_mechanism_mock(monkeypatch):
    """Stand in for the dialog package so no Qt is loaded."""
    for package_name in (
        "Ankimon.dialog_boxes",
        "Ankimon.dialog_boxes.move_selection",
    ):
        package = types.ModuleType(package_name)
        package.__path__ = [str(_SRC / package_name.replace(".", "/"))]
        package.__package__ = package_name
        monkeypatch.setitem(sys.modules, package_name, package)

    fake = types.ModuleType(_MOVE_SELECTION)
    fake.show_choose_move = MagicMock(return_value="tackle")
    fake.show_replace_attack = MagicMock(return_value="growl")
    fake.show_moveset = MagicMock(return_value=["growl", "tackle", "ember", "leer"])
    monkeypatch.setitem(sys.modules, _MOVE_SELECTION, fake)
    return fake


@pytest.mark.parametrize(
    ("method_name", "show_name", "arguments", "expected"),
    [
        ("choose_move", "show_choose_move", (["tackle"],), "tackle"),
        (
            "choose_attack_to_replace",
            "show_replace_attack",
            (["growl"], "tackle"),
            "growl",
        ),
        (
            "choose_moveset",
            "show_moveset",
            ("Charmander", ["growl", "scratch", "ember", "leer"], ["tackle"]),
            ["growl", "tackle", "ember", "leer"],
        ),
    ],
)
def test_presenter_delegates_to_the_dialog_mechanism(
    monkeypatch, presenter_module, method_name, show_name, arguments, expected
):
    fake = _install_dialog_mechanism_mock(monkeypatch)

    result = getattr(presenter_module.QtPresenter(), method_name)(*arguments)

    assert result == expected
    shown = getattr(fake, show_name)
    shown.assert_called_once()
    # The dialogs are parented to Anki's main window, like every other one.
    assert shown.call_args.kwargs.get("parent") is presenter_module.mw


def test_presenter_skips_the_dialog_with_no_moves(monkeypatch, presenter_module):
    _install_dialog_mechanism_mock(monkeypatch)

    assert presenter_module.QtPresenter().choose_move([]) is None


def _load_move_selection_module():
    spec = importlib.util.spec_from_file_location(
        _MOVE_SELECTION,
        _SRC / "Ankimon" / "dialog_boxes" / "move_selection" / "move_selection.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MOVE_SELECTION] = module
    spec.loader.exec_module(module)
    return module


def test_mechanism_establishes_modality_before_showing_dialog(monkeypatch):
    """The queued raise/activate must run inside the dialog's modal loop."""
    module = _load_move_selection_module()
    events = []
    callbacks = []

    class ProbeTimer:
        @staticmethod
        def singleShot(interval, callback):
            assert interval == 0
            events.append("scheduled")
            callbacks.append(callback)

    class ProbeDialog:
        persistent = False
        selected_move = "tackle"

        def raise_(self):
            events.append("raise")

        def activateWindow(self):
            events.append("activate")

        def exec(self):
            events.append("exec")
            while callbacks:
                callbacks.pop(0)()
            return _QDialog.DialogCode.Accepted

        def deleteLater(self):
            events.append("delete")

    monkeypatch.setattr(module, "QTimer", ProbeTimer, raising=False)

    result = module.run_modal(ProbeDialog(), "selected_move")

    assert result == "tackle"
    assert events == ["scheduled", "exec", "raise", "activate", "delete"]


def test_mechanism_returns_none_when_cancelled(monkeypatch):
    module = _load_move_selection_module()

    class ProbeDialog:
        persistent = True
        selected_move = None

        def raise_(self):
            pass

        def activateWindow(self):
            pass

        def exec(self):
            return _QDialog.DialogCode.Rejected

        def hide(self):
            self.hidden = True

    dialog = ProbeDialog()
    assert module.run_modal(dialog, "selected_move") is None
    # The persistent web picker is hidden for its next use, not deleted.
    assert getattr(dialog, "hidden", False) is True
