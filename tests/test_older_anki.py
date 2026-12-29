"""Fixes for older Anki versions work there, and leave the newest one alone."""

import json
import logging
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from Ankimon import older_anki

SRC = Path(older_anki.__file__).parent
NEW = ["26.05", "26.11", "27.01", "", None, "dev"]


@pytest.fixture
def anki(monkeypatch):
    """Pretend to be a version of Anki, and return what the add-on can change in it."""

    def pretend(version, chromium="140.0.7339.225"):
        query_op = type("QueryOp", (), {})
        if version not in ("2.1.66",):
            query_op.without_collection = lambda self: "Anki's own"
        if version in ("2.1.66", "23.10"):

            def start(self):
                return "quiet"

        else:

            def start(self, is_periodic_sync=False):
                return is_periodic_sync

        syncer = type("MediaSyncer", (), {"start": start})
        hooks = SimpleNamespace(theme_did_change=[])
        modules = {
            "anki": {},
            "anki.buildinfo": {"version": version},
            "aqt": {"gui_hooks": hooks},
            "aqt.mediasync": {"MediaSyncer": syncer},
            "aqt.operations": {"QueryOp": query_op},
            "aqt.qt": {"QWebEngineScript": _Script},
            "PyQt6.QtWebEngineCore": {"qWebEngineChromiumVersion": lambda: chromium},
        }
        for name, attributes in modules.items():
            module = ModuleType(name)
            module.__dict__.update(attributes)
            monkeypatch.setitem(sys.modules, name, module)
        return SimpleNamespace(QueryOp=query_op, MediaSyncer=syncer, hooks=hooks)

    log = logging.getLogger("Ankimon")
    monkeypatch.setattr(log, "handlers", log.handlers[:])
    monkeypatch.setattr(log, "propagate", True)
    return pretend


class _Script:
    InjectionPoint = SimpleNamespace(DocumentCreation="at the start")
    ScriptWorldId = SimpleNamespace(MainWorld="with the page")

    def setName(self, name):
        self.name = name

    def setSourceCode(self, code):
        self.code = code

    def setInjectionPoint(self, point):
        self.point = point

    def setWorldId(self, world):
        self.world = world


class _Pages:
    def __init__(self):
        self.inserted = []

    def scripts(self):
        return SimpleNamespace(insert=self.inserted.append)


@pytest.mark.parametrize(
    "version, answer", [("2.1.66", "quiet"), ("23.10", "quiet"), ("24.06", True)]
)
def test_a_media_sync_that_was_held_back_can_start(anki, version, answer):
    """The oldest ones can't be told that nobody clicked for it."""
    found = anki(version)
    older_anki.prepare()
    assert found.MediaSyncer().start(True) == answer
    assert found.MediaSyncer().start() in ("quiet", False)


@pytest.mark.parametrize("version", NEW)
def test_nothing_happens_on_the_newest_anki(anki, version):
    """Also not when the version can't be read."""
    found = anki(version)
    own, handlers = vars(found.QueryOp).copy(), logging.getLogger("Ankimon").handlers[:]
    start = found.MediaSyncer.start
    older_anki.prepare()
    assert vars(found.QueryOp) == own
    assert found.MediaSyncer.start is start
    assert logging.getLogger("Ankimon").handlers == handlers
    assert found.hooks.theme_did_change == []


@pytest.mark.parametrize("chromium", ["134.0.6998.208", "140.0.7339.225", "", None])
def test_the_newest_browser_gets_no_extra_styles(anki, chromium):
    anki("26.11", chromium)
    older_anki.fix_pages(object())  # It isn't even asked for its scripts.


@pytest.mark.parametrize(
    "chromium", ["108.0.5359.220", "112.0.5615.213", "122.0.6261.171", "130.0.6723.192"]
)
def test_older_browsers_get_the_styles(anki, chromium):
    anki("25.09.5", chromium)
    pages = _Pages()
    older_anki.fix_pages(pages)
    [script] = pages.inserted
    styles = (SRC / "web" / "older-anki.css").read_text(encoding="utf-8")
    assert script.code.endswith(f"({json.dumps(styles)});")


def test_the_pages_dont_know_the_styles_for_older_versions():
    """Loaded from a page, they would reach the newest Anki too."""
    names = [
        # Forward slashes, so the expected names hold on every platform.
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*")
        if path.suffix in (".html", ".css", ".js", ".py")
        and "user_files" not in path.parts
        and re.search(
            r"older-anki\.(css|js)", path.read_text(encoding="utf-8", errors="replace")
        )
    ]
    assert sorted(names) == ["older_anki.py", "web/older-anki.js"]


def test_anki_2_1_66_gets_the_missing_choice(anki):
    query = anki("2.1.66").QueryOp()
    older_anki.prepare()
    assert query.without_collection() is query


def test_anki_23_10_keeps_its_own(anki):
    query = anki("23.10").QueryOp()
    older_anki.prepare()
    assert query.without_collection() == "Anki's own"


@pytest.mark.parametrize(
    "version, silent", [("2.1.66", True), ("23.12.1", True), ("24.04", False)]
)
def test_warnings_open_no_error_windows_before_anki_had_a_log(anki, version, silent):
    anki(version)
    log = logging.getLogger("Ankimon")
    log.handlers[:] = []
    older_anki.prepare()
    assert bool(log.handlers) is silent
    assert log.propagate is not silent


def test_errors_go_to_our_own_log_instead(anki, monkeypatch, capsys):
    """Only once, also after a reload, and never to what another add-on prints."""

    def keep(name):
        records, handler = [], logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        monkeypatch.setattr(logging.getLogger(name), "handlers", [handler])
        return records

    anki("2.1.66")
    own, printed = keep("ShowInfoLogger"), keep(None)
    older_anki.prepare()
    older_anki.prepare()
    log = logging.getLogger("Ankimon.card_hooks")
    log.warning("not a known move")
    log.error("nothing was saved")
    assert (own, printed) == (["nothing was saved"], [])
    logging.getLogger("ShowInfoLogger").handlers = []  # It isn't open yet.
    log.error("too early")
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "version, listens",
    [("24.11", False), ("25.02", True), ("25.09.5", True), ("26.05", False)],
)
def test_only_versions_that_darken_pages_are_undone(anki, version, listens):
    assert bool(_prepared(anki, version).hooks.theme_did_change) is listens


def test_the_reviewer_is_not_darkened(anki, monkeypatch):
    [undo] = _prepared(anki, "25.09.5").hooks.theme_did_change
    changed = []
    settings = SimpleNamespace(setAttribute=lambda *change: changed.append(change))
    page = SimpleNamespace(settings=lambda: settings)
    monkeypatch.setattr(
        sys.modules["aqt"],
        "mw",
        SimpleNamespace(web=SimpleNamespace(page=lambda: page)),
        raising=False,
    )
    attributes = SimpleNamespace(ForceDarkMode="force dark")
    monkeypatch.setattr(
        sys.modules["aqt.qt"],
        "QWebEngineSettings",
        SimpleNamespace(WebAttribute=attributes),
        raising=False,
    )
    undo()
    assert changed == [("force dark", False)]
    del attributes.ForceDarkMode  # Qt before 6.7
    undo()
    assert len(changed) == 1


def _prepared(anki, version):
    found = anki(version)
    older_anki.prepare()
    return found
