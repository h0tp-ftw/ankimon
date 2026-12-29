"""Press Update Now in the pop-ups that open by themselves, with real Chromium.

Run with python -m harness.checks.probe_real_update_prompt. Both pop-ups install in
the Update Manager, so that every update has the same screen and an animation. The
plain window is left for a page that doesn't load. Only local fixtures are installed,
into a temporary folder.
"""

import json
import os
import threading
import time
import zipfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session


class ThreadedQueryOp:
    """Like Anki's: the work in a thread and its result on the main thread."""

    def __init__(self, *, parent=None, op=None, success=None):
        self.op, self.success, self.fail = op, success, None

    def failure(self, callback):
        self.fail = callback
        return self

    def without_collection(self):
        return self

    def run_in_background(self):
        from aqt import mw

        def work():
            try:
                result = self.op(None)
            except Exception as error:
                mw.taskman.run_on_main(lambda error=error: self.fail(error))
            else:
                mw.taskman.run_on_main(lambda: self.success(result))

        threading.Thread(target=work, daemon=True).start()


def main():
    session = start_real_session(webengine=True, require_webengine=True)
    from aqt.qt import QDialog
    from PyQt6.QtCore import QCoreApplication, QEvent, QThread, pyqtSignal
    from PyQt6.QtGui import QHideEvent
    from PyQt6.QtTest import QTest

    from Ankimon import singletons
    from Ankimon.dialog_boxes.update_and_version import (
        update_and_version as update_dialog,
    )
    from Ankimon.pyobj import (
        sprite_updater,
        update_manager as updater,
        update_manager_web as web,
    )

    class SpriteThread(QThread):
        """An update of the sprites that goes on until it is cancelled."""

        progress_signal = pyqtSignal(int)
        status_signal = pyqtSignal(str)
        finished_signal = pyqtSignal(bool, str)

        def __init__(self, *_args):
            super().__init__()
            self.stop = threading.Event()

        def cancel(self):
            pass  # It takes a moment. The check ends it.

        def run(self):
            self.stop.wait(20)
            self.finished_signal.emit(False, "Cancelled")

    class Minimized(QHideEvent):
        """What the window gets from the system. Only that is spontaneous."""

        def spontaneous(self):
            return True

    db, ui = session.services.db, session.services.ui
    addon = Path(session.user_path) / "test-addon"
    (addon / "user_files").mkdir(parents=True)
    (addon / "user_files" / "ankimon.db").write_bytes(b"example progress")
    manifest = addon / "manifest.json"
    bundle = Path(session.user_path) / "new.zip"

    def release(tag):
        return {"tag_name": tag, "zipball_url": tag, "published_at": None, "body": ""}

    offered = {"name": "2.9.0-E", "zipball_url": "2.9.0-E", "body": "- a change"}
    online = {
        "releases?per_page=100": [release("2.9.0-E"), release("2.5.2-E")],
        "branches/main": {"commit": {"sha": "b" * 40}},
        "branches/feat%2Fhats": {"commit": {"sha": "c" * 40}},
        "tags?per_page=100": [],
        "pulls?state=open&per_page=100": [],
        "branches": [{"name": "main"}, {"name": "feat/hats"}],
    }
    answers = dict(online)
    hold = threading.Event()

    def download(*_args, progress_cb=None, **_kwargs):
        progress = progress_cb or _args[1]
        progress(50, 100)
        hold.wait(20)
        with zipfile.ZipFile(bundle, "w") as archive:
            prefix = "ankimon-new/src/Ankimon/"
            archive.writestr(prefix + "__init__.py", "")
            archive.writestr(prefix + "manifest.json", '{"version": "2.9.0-E"}')
        return str(bundle)

    def press_update_now(dialog):
        """What the player does in the pop-up, instead of waiting for a click.

        The pop-up is the pixel page now; Update Now reaches the flow through
        the same handler the page's button uses."""
        dialog._on_update_now()
        return dialog.result()

    plain = []

    def turns():
        rows = db.execute(
            "SELECT name FROM update_animations WHERE times_used > 0"
        ).fetchall()
        return {row["name"] for row in rows}

    def js(script):
        page = singletons._items_web_window.webview_update.page()
        return _run_javascript(page, script)

    def wait(condition, seconds=20):
        assert _wait_until(lambda: js(condition), seconds), (
            condition,
            js("document.body.innerText")[:600],
        )

    def text(selector):
        return js(f"document.querySelector({json.dumps(selector)}).textContent")

    def capture(name):
        directory = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
            QTest.qWait(900)
            picture = singletons._items_web_window.webview_update.grab()
            assert picture.save(str(Path(directory) / f"prompt-{name}.png"))

    def installed(source=None):
        """Back to an older version, which came from this source."""
        hold.clear()
        plain.clear()
        manifest.write_text(json.dumps({"version": "2.5.2-E"}), encoding="utf-8")
        state = addon / "update_state.json"
        with patch.object(updater, "addon_dir", addon):
            state = updater.get_update_state_path()
        # A freshly written state file is a momentary antivirus target on
        # Windows; outlast the hold instead of failing the round on it.
        for _ in range(60):
            try:
                state.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(0.5)
        if source:
            updater.save_update_state("branch", source, "a" * 40)

    def plays(title, tab, section):
        """The install runs in front of the player, with an animation of that section."""
        wait(
            f"document.querySelector('#update-question').textContent === {json.dumps(title)}"
        )
        window = singletons._items_web_window
        assert window.isVisible() and window.webview_update.isVisible()
        assert js(
            "document.querySelector('#update-modal').classList.contains('hidden')"
        )
        assert js(f"document.querySelector({json.dumps(tab)}).ariaCurrent") == "true"
        wait("document.querySelector('#update-progress output').textContent === '18%'")
        name = window.update_bridge._animations[section]
        wait(
            f"[...document.styleSheets].some((sheet) => !sheet.disabled && sheet.href?.endsWith('/{name}.css'))"
        )
        return name

    def finishes(name=None):
        hold.set()
        wait(
            "document.querySelector('#update-question').textContent === 'Update complete'"
        )
        assert json.loads(manifest.read_text())["version"] == "2.9.0-E"
        assert (addon / "user_files" / "ankimon.db").read_bytes() == b"example progress"
        assert not plain, "the plain window is not for a page that works"
        # Seen to its end, it has had its turn.
        assert not name or _wait_until(lambda: name in turns()), (name, turns())

    with (
        patch.object(QDialog, "exec", press_update_now),
        # The plain-window fallback records itself; its download is not
        # driven here, exactly like the pop-up's window in the flow above.
        patch.object(
            update_dialog.UpdateWindow,
            "_start_in_window",
            lambda self: plain.append(self),
        ),
        patch.object(web, "QueryOp", ThreadedQueryOp),
        patch.object(web, "_PAGE_WAIT_MS", 20_000),
        patch.object(updater, "addon_dir", addon),
        patch.object(web, "manifest_path", manifest),
        patch.object(updater, "_api_get", side_effect=lambda path: answers.get(path)),
        patch.object(updater, "_download_zip_to_temp", side_effect=download),
        patch.object(updater, "_download_branch_zip", side_effect=download),
        patch.object(updater, "_fetch_gitignore_patterns", return_value=[]),
        patch.object(updater, "_fetch_submodule_sha", return_value=None),
        patch.object(updater, "_engine_files", return_value=nullcontext({})),
        patch.object(updater, "stamp_addon_mod"),
        patch.object(sprite_updater, "update_sprites_with_version", return_value=None),
        patch.object(ui, "notify") as notify,
    ):
        # A new release, in a session that hasn't opened Ankimon's window yet.
        installed()
        assert singletons._items_web_window is None
        update_dialog.show_release_update_prompt("experimental", offered)
        first = plays(
            "Installing 2.9.0-E", '[data-release-view="experimental"]', "experimental"
        )
        capture("release")
        window = singletons._items_web_window
        assert window.backup_manager is not None, "Backup Manager works from here too"
        finishes(first)
        capture("release-done")
        assert updater.read_update_state()["source_name"] == "2.9.0-E"

        # The pre-release, while the page is still open. It isn't asked for twice, and a
        # question that is open there goes away. Its animation isn't loaded yet when the
        # install begins, and still has its beginning.
        installed("main")
        js("""(() => {
            window.states = {};
            window.updateAnimations = new Proxy(window.updateAnimations, {
                set(all, name, play) {
                    all[name] = (state) => { (states[name] ||= []).push(state.phase); play(state); };
                    return true;
                },
            });
            document.querySelector('[data-tab="releases"]').click();
            document.querySelector('[data-release-view="experimental"]').click();
            document.querySelector('#release-select [data-value="2.5.2-E"]').click();
            document.querySelector('#latest-release-btn').click();
        })()""")
        assert text("#release-value") == "2.5.2-E"
        assert not js(
            "document.querySelector('#update-modal').classList.contains('hidden')"
        )
        update_dialog.show_branch_update_prompt("main", "b" * 40, [])
        plays(
            "Updating the pre-release",
            '[data-release-view="pre-release"]',
            "pre-release",
        )
        name = window.update_bridge._animations["pre-release"]
        mine = f"(states[{json.dumps(name)}] || [])"
        assert _wait_until(lambda: js(f"{mine}.length >= 2")), (
            f"expected at least 2 animation phase updates for {name}, got {js(mine)!r}"
        )
        assert js(f"{mine}.slice(0, 2).join()") == "idle,installing"
        js("document.querySelector('[data-tab=\"sprites\"]').click()")
        js("states = {}")
        js("document.querySelector('[data-tab=\"releases\"]').click()")
        assert _wait_until(lambda: js(f"{mine}.length"))
        assert js(f"{mine}[0]") == "installing", "it goes on, and doesn't begin again"
        capture("pre-release")
        finishes()
        assert updater.read_update_state()["commit_sha"] == "b" * 40

        # A side branch is installed under Developer. The window was closed before.
        installed("feat/hats")
        window.close()
        update_dialog.show_branch_update_prompt("feat/hats", "c" * 40, [])
        plays(
            "Updating branch feat/hats", '[data-developer-view="current"]', "developer"
        )
        capture("branch")
        # Developer was opened without a click, and still has its lists.
        assert _wait_until(
            lambda: "feat/hats" in [b["name"] for b in window.update_bridge._branches]
        )

        # Closed halfway, the install goes on without the window. A finished
        # update pops no system modal — it says so on the page when the
        # player looks; only a failed install interrupts (#1342). The state
        # is also the sync point: nothing may reset it before the install
        # wrote it, or the next round starts on a half-written file.
        notify.assert_not_called()
        window.close()
        hold.set()
        assert _wait_until(
            lambda: updater.read_update_state()["commit_sha"] == "c" * 40,
            timeout_seconds=60,
        ), "the install outlives its closed window"
        notify.assert_not_called()
        assert updater.read_update_state()["commit_sha"] == "c" * 40

        # GitHub doesn't answer any more. What the pop-up offered is still installed.
        installed()
        answers.clear()
        update_dialog.show_release_update_prompt("experimental", offered)
        again = plays(
            "Installing 2.9.0-E", '[data-release-view="experimental"]', "experimental"
        )
        assert again == first, "a section keeps its animation until Anki restarts"
        finishes()
        answers.update(online)

        # An animation that breaks never stops the update.
        installed()
        js(f"window.updateAnimations[{json.dumps(first)}] = null")
        js("document.querySelector('[data-tab=\"sprites\"]').click()")
        js(
            f"window.updateAnimations[{json.dumps(first)}] = () => {{ throw new Error('broken'); }}"
        )
        update_dialog.show_release_update_prompt("experimental", offered)
        wait("document.querySelector('#update-progress output').textContent === '18%'")
        finishes()

        # Closing the window before the install begins calls it off.
        installed()
        release_answers = threading.Event()
        with patch.object(
            updater,
            "fetch_releases",
            side_effect=lambda **_: release_answers.wait(20) and [],
        ):
            update_dialog.show_release_update_prompt("experimental", offered)
            assert _wait_until(
                lambda: "load" in window.update_bridge._active_operations
            )
            window.close()
            release_answers.set()
            assert _wait_until(
                lambda: "load" not in window.update_bridge._active_operations
            )
            QTest.qWait(300)
        assert "install" not in window.update_bridge._active_operations and not plain
        assert json.loads(manifest.read_text())["version"] == "2.5.2-E"

        # The install waits for a check of the sprites. Closing the window calls it off then
        # too, and in a minimized window it still comes.
        for closed in (True, False):
            found = threading.Event()
            with patch.object(
                sprite_updater,
                "calculate_sprite_diff",
                side_effect=lambda *_a, **_k: (
                    found.wait(20) and {"status": "up_to_date", "new": False}
                ),
            ):
                window.show()
                # The player looked at another version. The pop-up's is installed.
                js("""['[data-tab="releases"]', '[data-release-view="experimental"]']
                    .forEach((part) => document.querySelector(part).click())""")
                other = (
                    "document.querySelector('#release-select [data-value=\"2.5.2-E\"]')"
                )
                wait(f"Boolean({other})")
                js(f"{other}.click()")
                assert text("#release-value") == "2.5.2-E"
                window.update_bridge.checkSprites()
                update_dialog.show_release_update_prompt("experimental", offered)
                assert _wait_until(lambda: window.update_bridge._prompted["loaded"])
                QTest.qWait(300)
                if closed:
                    window.close()
                else:
                    window.hideEvent(Minimized())
                found.set()
                if closed:
                    assert _wait_until(
                        lambda: not window.update_bridge._active_operations
                    )
                    QTest.qWait(300)
                    assert not window.update_bridge._active_operations
                    assert json.loads(manifest.read_text())["version"] == "2.5.2-E"
                else:
                    plays(
                        "Installing 2.9.0-E",
                        '[data-release-view="experimental"]',
                        "experimental",
                    )
                    assert text("#release-value") == "2.9.0-E"
                    finishes()
            assert not plain

        # Closing it during an update of the sprites is put off until that has stopped. The
        # install is called off at once.
        installed()
        with patch.object(sprite_updater, "SpriteUpdateDiffThread", SpriteThread):
            bridge = window.update_bridge
            bridge._sprite_diff = {"status": "update_available", "added": ["a.png"]}
            js("document.querySelector('[data-tab=\"sprites\"]').click()")
            bridge.installSprites()
            update_dialog.show_release_update_prompt("experimental", offered)
            assert _wait_until(lambda: bridge._prompted["loaded"])
            window.close()
            assert window.isVisible() and bridge._prompted is None
            bridge._sprite_thread.stop.set()
            assert _wait_until(lambda: not window.isVisible())
            QTest.qWait(300)
        assert not bridge._active_operations and not plain
        assert json.loads(manifest.read_text())["version"] == "2.5.2-E"

        # A Git checkout is updated by the player, with a button that works.
        git = {"branch": "feat/hats", "full_sha": "a" * 40, "sha": "aaaaaaa"}
        with (
            patch.object(updater, "is_git_clone", return_value=True),
            patch.object(updater, "get_git_checkout_info", return_value=git),
            patch.object(updater, "fetch_branch_relation", return_value="ahead"),
        ):
            update_dialog.show_branch_update_prompt("feat/hats", "c" * 40, [])
            wait(
                "document.querySelector('[data-tab=\"developer\"]').ariaCurrent === 'true'"
            )
            wait("document.querySelector('#git-pull-btn').getClientRects().length > 0")
            QTest.qWait(300)
            assert not js(
                "document.querySelector('#branch-update-btn').getClientRects().length"
            )
            assert "install" not in window.update_bridge._active_operations
            window.close()

        # A page that doesn't load can still be repaired by an update, in the plain window.
        js("window.refreshUpdateManager = null")
        with patch.object(web, "_PAGE_WAIT_MS", 300):
            update_dialog.show_release_update_prompt("experimental", offered)
            assert _wait_until(lambda: plain)
        assert len(plain) == 1 and plain[0].release is offered
        assert not window.isVisible()
        with patch(
            "Ankimon.menu_buttons._open_shell", side_effect=RuntimeError("no web")
        ):
            update_dialog.show_release_update_prompt("experimental", offered)
        assert len(plain) == 2
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    print("probe_real_update_prompt: OK")


if __name__ == "__main__":
    main()
