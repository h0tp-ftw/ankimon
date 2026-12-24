"""A hint that repeats what the screen shows only appears the first times."""

import sys
from types import SimpleNamespace

from Ankimon.reviewer_notifications import first_times


def test_a_hint_stops_after_a_few_times_on_a_computer(monkeypatch):
    meta = {}
    mw = SimpleNamespace(pm=SimpleNamespace(meta=meta))
    monkeypatch.setitem(sys.modules, "aqt", SimpleNamespace(mw=mw))

    assert [first_times("flee", 3) for _ in range(5)] == [True] * 3 + [False] * 2
    assert first_times("another", 1) and not first_times("another", 1)
    # Another computer has preferences of its own.
    meta.clear()
    assert first_times("flee", 3)


def test_a_hint_always_shows_where_nothing_can_be_remembered(monkeypatch):
    monkeypatch.setitem(sys.modules, "aqt", None)
    assert all(first_times("flee", 1) for _ in range(3))
