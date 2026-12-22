"""Waiting updates are marked, and never open anything by themselves."""

import sys
import types

import pytest

from Ankimon import update_notice

DIFF = {"status": "update_available", "added": ["front_default/1.png"]}


@pytest.fixture
def shown(monkeypatch):
    """What the menus were told, as (count, sentence)."""
    seen = []
    menu = types.ModuleType("Ankimon.menu_buttons")
    menu.update_update_badge = lambda count: seen.append((count,))
    shell = types.ModuleType("Ankimon.singletons")
    shell.show_waiting_updates = lambda: seen.append(
        seen.pop() + (update_notice.sentence(),)
    )
    monkeypatch.setitem(sys.modules, menu.__name__, menu)
    monkeypatch.setitem(sys.modules, shell.__name__, shell)
    monkeypatch.setattr(update_notice, "_waiting", {})
    return seen


def test_the_mark_says_what_waits(shown):
    update_notice.set_waiting("sprites", DIFF)
    update_notice.set_waiting("version", True)
    update_notice.set_waiting("sprites", None)
    update_notice.set_waiting("version", False)
    assert shown == [
        (1, "New sprites are waiting"),
        (2, "A new version and new sprites are waiting"),
        (1, "A new version is waiting"),
        (0, ""),
    ]


def test_nothing_is_drawn_again_without_a_change(shown):
    update_notice.set_waiting("version", False)
    update_notice.set_waiting("sprites", None)
    update_notice.clear_waiting()
    assert shown == []
    update_notice.set_waiting("sprites", DIFF)
    update_notice.set_waiting("sprites", dict(DIFF))
    assert len(shown) == 1


def test_another_profile_starts_without_marks(shown):
    update_notice.set_waiting("version", True)
    update_notice.clear_waiting()
    assert update_notice.waiting() == {} and shown[-1] == (0, "")


def test_a_menu_that_breaks_does_not_stop_the_update(shown, monkeypatch):
    def broken(*_args):
        raise RuntimeError("deleted")

    monkeypatch.setattr(
        sys.modules["Ankimon.menu_buttons"], "update_update_badge", broken
    )
    monkeypatch.setattr(
        sys.modules["Ankimon.singletons"], "show_waiting_updates", broken
    )
    update_notice.set_waiting("version", True)
    assert update_notice.waiting() == {"version": True}
