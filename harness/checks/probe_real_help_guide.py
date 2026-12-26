"""Tier-2 WebEngine probe: the Help Guide with a slow, missing or late download.

Opens the real window with the real guide, answers its download by hand and checks
that (#1326, #1343, #1356):

* the window is there before the download has an answer, and shows the saved copy;
* the same text changes nothing, so the player stays on their page;
* a new text is shown and saved;
* without a copy that can be read, the window says so and links to the first steps on
  GitHub, and the link opens in the browser. The next opening tries the download again;
* Escape, Skip Tour and Finish close the window;
* an answer that comes after that is saved, and the closed window is left alone.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_help_guide
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

# Configures Chromium and imports WebEngine before creating QApplication.
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

GUIDE = pathlib.Path(__file__).resolve().parents[2] / "assets/HelpInfos/HelpInfos.html"


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        return check(pathlib.Path(folder) / "HelpInfos.html")


def check(saved: pathlib.Path) -> int:
    start_real_session(webengine=True, require_webengine=True)
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QDesktopServices
    from PyQt6.QtTest import QTest

    from Ankimon.pyobj import help_window

    guide = GUIDE.read_text(encoding="utf-8")
    whole = guide.encode()
    # What is left when the copy is cut off in the middle of a character.
    cut_off = whole[: whole.index("é".encode()) + 1]
    downloads, browser = [], []
    # Keep the copy out of the source tree and hold every download until answer().
    help_window.GUIDE_COPY = saved
    help_window.run_query = lambda *query: downloads.append(query)
    QDesktopServices.openUrl = staticmethod(lambda url: browser.append(url.toString()))

    def js(window, script):
        return _run_javascript(window.web_view.page(), script)

    def wait_for(window, script, message):
        last_error = None

        def ready():
            nonlocal last_error
            try:
                return bool(js(window, script))
            except AssertionError as exc:
                last_error = exc
                return False

        if not _wait_until(ready):
            try:
                body = js(window, "document.body?.innerText")
            except AssertionError as exc:
                body = f"<js failed: {exc}>"
            raise AssertionError(
                (message, body, str(last_error) if last_error else None)
            )

    def saved_text():
        return saved.read_text(encoding="utf-8")

    def open_guide(copy):
        saved.write_bytes(copy)
        window = help_window.HelpWindow()
        assert len(downloads) == 1, "the window waited for the download"
        window.show()
        window.activateWindow()
        text = "1 of" if copy == whole else "Downloading the guide"
        wait_for(window, f"document.body?.innerText?.includes('{text}')", text)
        return window

    def answer(reply):
        def read_github_file(url):
            if isinstance(reply, Exception):
                raise reply
            return reply

        help_window.read_github_file = read_github_file
        task, success, failure = downloads.pop()
        try:
            result = task()
        except Exception as error:
            failure(error)
        else:
            success(result)

    def press_escape(window):
        assert _wait_until(window.isActiveWindow), "the window has no keyboard focus"
        window.web_view.setFocus()
        QTest.keyClick(window.web_view.focusProxy(), Qt.Key.Key_Escape)

    def click(element):
        return lambda window: js(
            window, f"document.getElementById('{element}').click()"
        )

    def finish(window):
        js(window, "document.querySelector('.dot:last-child').click()")
        assert js(window, "document.getElementById('next-btn').innerText") == "Finish"
        click("next-btn")(window)

    # The saved copy is there at once, and each way out closes it.
    for name, close in (
        ("Escape", press_escape),
        ("Skip Tour", click("skip-btn")),
        ("Finish", finish),
    ):
        window = open_guide(whole)
        close(window)
        assert _wait_until(lambda: not window.isVisible(), 3), f"{name} did nothing"
        # The answer comes too late for this window, but not for the next one.
        answer("<p>late</p>")
        assert saved_text() == "<p>late</p>"
        late = "document.body.innerText === 'late'"
        assert not _wait_until(lambda: js(window, late), 0.5), name

    # The same text or no answer keeps the player on their page.
    for reply in (guide, None, OSError("no connection")):
        window = open_guide(whole)
        js(window, "document.getElementById('next-btn').click(); window.kept = true")
        answer(reply)
        assert not _wait_until(lambda: not js(window, "window.kept"), 0.5), reply
        assert "2 of" in js(window, "document.body.innerText")
        assert saved_text() == guide
        window.close()

    # A new text takes the place of the old one.
    window = open_guide(whole)
    answer("<p>New guide</p>")
    wait_for(window, "document.body.innerText === 'New guide'", "still the old guide")
    assert saved_text() == "<p>New guide</p>"
    window.close()

    # Start-up makes an empty copy. Then the window says why there is no guide.
    for copy, reply in ((b"", OSError("no connection")), (b"", None), (cut_off, None)):
        window = open_guide(copy)
        answer(reply)
        wait_for(
            window,
            "document.body.innerText.includes('could not be downloaded')",
            "no reason given",
        )
        assert saved.read_bytes() == copy
        js(window, "document.querySelector('a').click()")
        assert _wait_until(lambda: browser), "the link did nothing"
        assert browser.pop() == help_window.FIRST_STEPS_URL
        assert "could not be" in js(window, "document.body.innerText"), "text is gone"
        press_escape(window)
        assert _wait_until(lambda: not window.isVisible(), 3), "Escape did nothing"

    # The next opening tries again, and the guide works as usual.
    for copy in (b"", cut_off):
        window = open_guide(copy)
        answer(guide)
        wait_for(window, "document.body?.innerText?.includes('1 of')", "no guide")
        assert saved_text() == guide
        click("skip-btn")(window)
        assert _wait_until(lambda: not window.isVisible(), 3), "Skip Tour did nothing"

    print("probe_real_help_guide: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
