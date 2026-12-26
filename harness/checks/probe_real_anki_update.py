"""The window about updating Anki, in the real add-on: before the update, and with the reward.

ANKIMON_PROOF_SCREENSHOTS=<folder> saves pictures of it.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtCore import Qt, QTimer

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

HIDDEN = Qt.WidgetAttribute.WA_DontShowOnScreen
SHOTS = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")


def main() -> int:
    # Under this name, as in Anki, the page gets the sprites of ANKIMON_SPRITE_CACHE.
    folder = Path(tempfile.mkdtemp(prefix="ankimon_real_")) / "user_files"
    folder.mkdir()
    session = start_real_session(
        folder, first_run=True, webengine=True, require_webengine=True
    )
    from aqt import mw
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    from Ankimon.dialog_boxes.anki_update import anki_update_window
    from Ankimon.functions import anki_update

    services = session.services
    services.settings.set("gui.web_theme", os.environ.get("ANKIMON_PROOF_THEME", "dark"))
    services._start_failed = False
    services.startup_finished = True
    services.db.save_main_pokemon(
        {"individual_id": "abc", "name": "charizard", "id": 6, "level": 60}
    )
    mw.pm = SimpleNamespace(meta={})
    buildinfo = sys.modules["anki.buildinfo"]

    def windows():
        kind = anki_update_window.AnkiUpdateWindow
        return [w for w in QApplication.topLevelWidgets() if isinstance(w, kind)]

    def is_open():
        return any(w.isVisible() and not w.testAttribute(HIDDEN) for w in windows())

    def start(version):
        """Start Anki in this version, and return the window if there is one."""
        buildinfo.version = version
        services._anki_update_shown = False
        anki_update.on_profile_open()

    def the_window():
        assert _wait_until(is_open), "the window doesn't open"
        (window,) = windows()
        return window, window.view.page()

    def quiet(why):
        assert not _wait_until(is_open, timeout_seconds=1.5), why

    def text(page, name):
        return _run_javascript(page, f"document.getElementById('{name}').innerText")

    def shot(window, name):
        if SHOTS:
            _wait_until(lambda: False, timeout_seconds=0.4)
            window.grab().save(str(Path(SHOTS) / f"anki-update-{name}.png"))

    def press(page, name):
        _run_javascript(page, f"document.getElementById('{name}').click()")

    def gone():
        assert _wait_until(lambda: not windows()), "the window stays after it is closed"

    start("0.0.0-headless")
    quiet("a version that nobody knows")
    mw.state, state = "review", getattr(mw, "state", None)
    start("25.09.5")
    quiet("over a card")
    mw.state = state

    mw.pm.meta.clear()
    start("26.11")
    quiet("a reward without an update")

    # Before the update
    with patch.object(anki_update, "can_run_wanted", lambda: True):
        start("25.09.5")
        window, page = the_window()
        assert window.isModal() and not window.testAttribute(HIDDEN)
        assert text(page, "title") == "Update Anki"
        assert "update to Anki 26.11 or newer" in text(page, "line")
        assert "Upgrade/Downgrade" in text(page, "points")
        assert text(page, "leave") == "Remind me later"
        drawn = "document.getElementById('view').toDataURL().length"
        assert _run_javascript(page, drawn) > 5000, "the landscape is empty"
        fits = "[document.documentElement.scrollHeight - innerHeight, innerWidth]"
        assert _run_javascript(page, fits) == [0, window.width()]
        shot(window, "old")
        opened = []
        with patch.object(
            anki_update_window,
            "QDesktopServices",
            SimpleNamespace(openUrl=lambda url: opened.append(url.toString()) or True),
        ):
            press(page, "act")
            press(page, "act")
            assert _wait_until(lambda: "browser" in text(page, "detail"))
        assert opened == ["https://apps.ankiweb.net/#downloads"]
        assert text(page, "leave") == "Done"
        shot(window, "downloaded")
        anki_update.on_profile_open()  # Another profile
        press(page, "leave")
        gone()
        quiet("again while Anki runs")
        start("25.09.5")
        quiet("again on the next day")
        assert anki_update._LATERS not in mw.pm.meta, '"Done" counts as a "later"'
        del mw.pm.meta[anki_update._PAUSED_UNTIL]
        start("25.09.5")
        window, page = the_window()
        QTest.keyClick(window.view.focusProxy() or window.view, Qt.Key.Key_Escape)
        gone()
        del mw.pm.meta[anki_update._PAUSED_UNTIL]
        start("25.09.5")
        window, page = the_window()
        assert text(page, "leave") == "Don’t ask again"
        shot(window, "last")
        press(page, "leave")
        gone()
        del mw.pm.meta[anki_update._PAUSED_UNTIL]
        start("25.09.5")
        quiet("again after the second time")

    # The profile closes. Unlike the harness, Anki loops over the hooks themselves, so a
    # window that takes its own away at once makes Anki skip the next one.
    hooks, ran = [], []
    fake = SimpleNamespace(profile_will_close=hooks)
    with patch.object(anki_update_window, "gui_hooks", fake):
        start("26.11")
        the_window()
        hooks.append(lambda: ran.append("the next hook"))
        QTimer.singleShot(0, lambda: [hook() for hook in hooks])
        gone()
        assert ran == ["the next hook"]
        assert _wait_until(lambda: len(hooks) == 1), "the window leaves its hook"

    # The reward
    start("26.11")
    window, page = the_window()
    assert text(page, "title") == "Your reward" and text(page, "leave") == "Not now"
    shot(window, "ready")
    press(page, "leave")
    gone()
    assert anki_update._PAUSED_UNTIL not in mw.pm.meta, "the reward waits for a week"
    caught = services.db.get_pokemon_count()
    services.settings.set("trainer.level", 50)
    with patch.object(anki_update, "draw_species", lambda *_args: 249):
        start("26.11")
        window, page = the_window()
        press(page, "act")
        press(page, "act")
        press(page, "leave")  # It is on the way, so the window stays.
        assert _wait_until(lambda: "joined you" in text(page, "line"), 30), text(page, "line")
    assert text(page, "line") == "Lugia joined you." and text(page, "leave") == "Close"
    shot(window, "opened")
    assert services.db.get_pokemon_count() == caught + 1
    newest = json.loads(
        services.db.execute(
            "SELECT data FROM captured_pokemon ORDER BY rowid DESC LIMIT 1"
        ).fetchone()[0]
    )["individual_id"]
    _wait_until(lambda: False, timeout_seconds=0.7)
    press(page, "act")
    gone()
    from Ankimon.singletons import get_items_window

    shell = get_items_window()
    assert shell.isVisible() and shell.current_screen == "pc"
    opened_in_pc = "document.querySelector('.mon[aria-current=true]')?.dataset.id"
    assert _wait_until(
        lambda: _run_javascript(shell.webview_pc.page(), opened_in_pc) == newest
    ), "the PC doesn't open the new Pokémon"
    shell.close()
    start("26.11")
    quiet("the reward a second time")

    # The page dies, and Anki must not stay locked.
    services.db.execute("DELETE FROM pokemon_history")
    start("26.11")
    window, page = the_window()
    crashed = page.RenderProcessTerminationStatus.CrashedTerminationStatus
    QTimer.singleShot(0, lambda: page.renderProcessTerminated.emit(crashed, 1))
    gone()
    print("probe_real_anki_update: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
