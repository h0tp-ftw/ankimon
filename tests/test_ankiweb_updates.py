"""Anki offers Ankimon updates from AnkiWeb only when the player turned them on."""

import ast
import importlib.metadata
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from Ankimon import ankiweb_updates
from Ankimon.pyobj.settings import DEFAULT_CONFIG
from Ankimon.services import services

ANKIMON = SimpleNamespace(id=1908235722)
OTHER = SimpleNamespace(id=1322529746)


class Manager:
    """Anki's AddonManager, which finds every add-on in the list outdated."""

    def get_updated_addons(self, items):
        return list(items)


class OldManager:
    """The same in Anki 2.1.66 and older."""

    def updates_required(self, items):
        return list(items)


@pytest.fixture
def settings(monkeypatch):
    values = dict(DEFAULT_CONFIG)
    monkeypatch.setattr(services, "settings", values)
    monkeypatch.setattr(services, "_skipped_anki_update", False, raising=False)
    monkeypatch.setattr(services, "_start_failed", False, raising=False)
    return values


def _manager(kind=Manager):
    manager = kind()
    ankiweb_updates.leave_out_of_anki_updates(manager, "1908235722")
    return manager


def test_anki_does_not_offer_ankimon_by_default(settings):
    assert _manager().get_updated_addons([ANKIMON, OTHER]) == [OTHER]
    # Nothing left means no pop-up, and Anki goes on to look for its own updates.
    assert _manager().get_updated_addons([ANKIMON]) == []


def test_the_setting_needs_no_restart(settings):
    manager = _manager()
    settings["misc.ankiweb_updates"] = True
    assert manager.get_updated_addons([ANKIMON, OTHER]) == [ANKIMON, OTHER]
    settings["misc.ankiweb_updates"] = False
    assert manager.get_updated_addons([ANKIMON, OTHER]) == [OTHER]


def test_older_anki(settings):
    assert _manager(OldManager).updates_required([ANKIMON, OTHER]) == [OTHER]


def test_anki_without_either_method_is_left_alone(settings):
    manager = _manager(SimpleNamespace)
    assert vars(manager) == {}


def test_a_reload_replaces_the_filter(settings):
    manager = _manager()
    original = manager._ankimon_orig_get_updated_addons
    ankiweb_updates.leave_out_of_anki_updates(manager, "1908235722")
    assert manager._ankimon_orig_get_updated_addons == original
    assert manager.get_updated_addons([ANKIMON, OTHER]) == [OTHER]


ASKED_AGAIN = [
    # Without this one first, Anki would wait until tomorrow.
    call.pm.set_last_addon_update_check(0),
    call.maybe_check_for_addon_updates(),
]


@pytest.mark.parametrize("wanted", [True, False])
def test_a_check_before_the_settings_are_there(settings, monkeypatch, wanted):
    """With AnkiSync, Ankimon can start after Anki's daily check."""
    manager = _manager()
    monkeypatch.setattr(services, "settings", None)
    assert manager.get_updated_addons([ANKIMON]) == []

    settings["misc.ankiweb_updates"] = wanted
    monkeypatch.setattr(services, "settings", settings)
    mw = Mock()
    ankiweb_updates.repeat_skipped_check(mw)
    ankiweb_updates.repeat_skipped_check(mw)
    assert mw.mock_calls == (ASKED_AGAIN if wanted else [])


@pytest.mark.parametrize("found", [[], [OTHER], [ANKIMON, OTHER]])
def test_the_check_is_only_repeated_for_ankimon(settings, monkeypatch, found):
    """Anki's pop-up for another add-on is open already; don't open a second one."""
    settings["misc.ankiweb_updates"] = True
    manager = _manager()
    monkeypatch.setattr(services, "settings", None)
    manager.get_updated_addons(found)
    monkeypatch.setattr(services, "settings", settings)
    mw = Mock()
    ankiweb_updates.repeat_skipped_check(mw)
    assert mw.mock_calls == []


@pytest.mark.parametrize("checked_before", [True, False])
def test_anki_offers_the_fix_when_ankimon_fails_to_start(settings, checked_before):
    manager = _manager()
    if checked_before:
        assert manager.get_updated_addons([ANKIMON]) == []
    mw = Mock()
    ankiweb_updates.start_failed(mw)
    assert mw.mock_calls == (ASKED_AGAIN if checked_before else [])
    assert manager.get_updated_addons([ANKIMON]) == [ANKIMON]


def test_anki_still_asks_its_add_on_manager():
    """If a new Anki finds updates in another way, the pop-up would be back."""
    try:
        anki = importlib.metadata.distribution("aqt")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("Anki is not installed")
    source = anki.locate_file("aqt/addons.py").read_text(encoding="utf-8")
    functions = {
        node.name: ast.unparse(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef)
    }
    # The second is that of Anki 2.1.66.
    assert any(
        call in functions["handle_update_info"]
        for call in ("mgr.get_updated_addons(items)", "mgr.updates_required(")
    )
