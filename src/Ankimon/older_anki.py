"""What only older versions of Anki need.

Anki 26.05 and later comes with Qt 6.11 and does none of this: each part asks for the
version first, and a version that can't be read counts as new. So a fix in here can't
change anything there. The other modules and pages don't know about older versions, and
``addon.json`` has the oldest one that Ankimon supports.
"""

import inspect
import json
import logging
import re
from pathlib import Path

NEWEST = (9999,)
WEB = Path(__file__).parent / "web"


def _version(text):
    """``(25, 9, 5)`` for "25.09.5", and NEWEST for anything that isn't a version."""
    if not isinstance(text, str) or not re.match(r"\d+(\.\d+)*", text):
        return NEWEST
    return tuple(int(part) for part in re.match(r"\d+(\.\d+)*", text)[0].split("."))


def _anki():
    try:
        from anki.buildinfo import version
    except Exception:
        return NEWEST
    return _version(version)


def _chromium():
    try:
        from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion

        return _version(qWebEngineChromiumVersion())
    except Exception:
        return NEWEST


def prepare():
    """Fill the gaps of an older Anki. This runs once, before the rest of the add-on."""
    anki = _anki()
    if anki < (23, 10):
        from aqt.operations import QueryOp

        # Its operations share one pool, so none of them waits for the collection.
        if not hasattr(QueryOp, "without_collection"):
            QueryOp.without_collection = lambda self: self
    if anki < (24, 11):
        from aqt.mediasync import MediaSyncer

        # Ankimon starts a media sync that it held back as one that nobody clicked for,
        # which keeps a failure out of a window. These versions can't be told that.
        if not inspect.signature(MediaSyncer.start).parameters.keys() - {"self"}:
            start = MediaSyncer.start
            MediaSyncer.start = lambda self, is_periodic_sync=False: start(self)
    if anki < (24, 4):
        # Anki has no log yet. Python then prints a warning to stderr, and Anki opens an
        # error window for each, such as when the battle engine doesn't know a move.
        # Errors go to our own log instead. The warnings would fill it at every turn.
        log = logging.getLogger(__package__)
        log.handlers = [_OwnLog(logging.ERROR)]
        log.propagate = False  # Another add-on may print whatever reaches it.
    if (25, 2) <= anki < (26, 5):
        from aqt import gui_hooks

        gui_hooks.theme_did_change.append(_undo_forced_dark)


class _OwnLog(logging.Handler):
    """Write to ``app.log``, as soon as ``ShowInfoLogger`` has opened it."""

    def emit(self, record):
        for handler in logging.getLogger("ShowInfoLogger").handlers:
            handler.handle(record)


def _undo_forced_dark():
    """Keep our colors in the reviewer when the theme turns dark while Anki is open.

    Anki 25.02 to 25.09 then lets Chromium darken its pages, until the next start. That
    inverts the sprites and hides the gold name of a shiny Pokémon, and a page can't
    refuse it while the system itself is light. Cards with colors of their own keep them
    too, as they do after a start in the dark.
    """
    from aqt import mw
    from aqt.qt import QWebEngineSettings

    forced = getattr(QWebEngineSettings.WebAttribute, "ForceDarkMode", None)
    if forced is not None:
        mw.web.page().settings().setAttribute(forced, False)


def fix_pages(pages):
    """Add ``web/older-anki.css`` to a ``QWebEnginePage``, or to all of a profile."""
    if _chromium() >= (134,):  # Qt 6.10
        return
    from aqt.qt import QWebEngineScript

    styles = json.dumps((WEB / "older-anki.css").read_text(encoding="utf-8"))
    code = (WEB / "older-anki.js").read_text(encoding="utf-8")
    script = QWebEngineScript()
    script.setName("older-anki")
    script.setSourceCode(f"(styles => {{{code}}})({styles});")
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    pages.scripts().insert(script)
