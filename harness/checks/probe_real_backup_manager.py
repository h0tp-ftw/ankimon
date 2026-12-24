"""Exercise Backup Manager with real SQLite, Chromium, WebChannel and Qt events.

Anki's host is disposable. QueryOp uses a worker thread and delivers through Qt,
so a status read waiting on import staging must not hold the GUI event loop.
Active-database filtering and queued native cancellation also cross the real
WebChannel boundary, including cancellation failure and dialog destruction.
Run: python -m harness.checks.probe_real_backup_manager
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import threading
import time
from unittest.mock import patch

os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu --disable-dev-shm-usage"
)

from PyQt6.QtCore import (
    QCoreApplication,
    QEvent,
    QObject,
    QPoint,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineWidgets import QWebEngineView

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.real_env import start_real_session
from harness.checks.probe_real_webengine import _run_javascript, _wait_until


class WorkerQueryOp(QObject):
    completed = pyqtSignal(object, object)
    active = set()
    gate = threading.Event()
    gate.set()

    def __init__(self, *, parent, op, success):
        super().__init__(parent)
        self.op, self.success = op, success
        self.failed = lambda error: (_ for _ in ()).throw(error)
        self.completed.connect(self.deliver)

    def failure(self, callback):
        self.failed = callback
        return self

    def without_collection(self):
        return self

    def run_in_background(self):
        self.active.add(self)

        def run():
            try:
                if not self.gate.wait(10):
                    raise TimeoutError("Controlled worker was not released")
                value = self.op(None)
            except Exception as error:
                self.completed.emit(None, error)
            else:
                self.completed.emit(value, None)

        threading.Thread(target=run, daemon=True).start()

    def deliver(self, value, error):
        self.active.discard(self)
        if error is not None:
            self.failed(error)
        else:
            self.success(value)
        self.deleteLater()


def main():
    session = start_real_session(webengine=True, require_webengine=True)
    from Ankimon.ankimon_items_web import shop_obj
    from Ankimon.singletons import get_items_window
    from Ankimon import save_import, utils
    from Ankimon.pyobj import save_transfer
    import aqt.operations

    aqt.operations.QueryOp = WorkerQueryOp
    manager = session.Ankimon.backup_manager
    db = session.services.db
    # Real saves and summaries, including the permitted maximum-length name.
    db.set_config_value("trainer.name", "W" * 24)
    assert manager.create_backup(
        manual=True, show_notifications=False, context=manager.capture_context()
    )
    window = get_items_window(backup_manager=manager)
    window.load_screen(shop_obj.SCREEN_BACKUP)
    window.resize(1180, 720)
    window.show()
    view = window.webview_backup
    assert isinstance(view, QWebEngineView)
    page = view.page()

    def js(script):
        return _run_javascript(page, script)

    def wait(predicate, message):
        assert _wait_until(predicate), message

    wait(
        lambda: js("document.querySelectorAll('.backup-row').length") >= 1,
        "Backups were not loaded through WebChannel",
    )
    wait(lambda: not WorkerQueryOp.active, "Initial refresh did not finish")
    assert js("document.querySelector('.current')") is None
    assert not js("document.getElementById('current-save').matches('.hidden')")

    # A restore row must contain the active database, rather than merely some
    # save mode. Exercise filtering through real WebChannel status responses.
    original_trainers = js(
        "[...document.querySelectorAll('.backup-row .backup-trainer strong')].map(e => e.textContent)"
    )
    snapshot = pathlib.Path(manager.get_backups()[0]["path"]) / "ankimon.db"
    fixture_directories = []
    for index, databases in enumerate(
        (
            {"ankimon.db": "NormalOnly"},
            {"ankimonDEV.db": "DeveloperOnly"},
            {"ankimon.db": "BothNormal", "ankimonDEV.db": "BothDeveloper"},
            {"custom-save.db": "CustomOnly"},
        )
    ):
        directory = manager.backups_path / f"backup_2000-01-0{index + 1}_00-00-00"
        directory.mkdir()
        fixture_directories.append(directory)
        summary = {"date": f"2000-01-0{index + 1} 00-00-00"}
        for filename, trainer in databases.items():
            shutil.copyfile(snapshot, directory / filename)
            key = "dev_stats" if filename == "ankimonDEV.db" else "normal_stats"
            summary[key] = {"trainer_name": trainer}
        (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")

    filtering_cases = (
        ("ankimon.db", original_trainers + ["NormalOnly", "BothNormal"]),
        ("ankimonDEV.db", ["DeveloperOnly", "BothDeveloper"]),
        ("custom-save.db", ["CustomOnly"]),
        ("ankimon.db", original_trainers + ["NormalOnly", "BothNormal"]),
    )
    for filename, expected in filtering_cases:
        if db.db_path.name != filename:
            assert db.switch_database(filename)
        js("window.refreshBackups()")
        wait(
            lambda: (
                sorted(
                    js(
                        "[...document.querySelectorAll('.backup-row .backup-trainer strong')].map(e => e.textContent)"
                    )
                )
                == sorted(expected)
            ),
            f"Backup rows did not match active database {filename}: {expected}",
        )
        wait(lambda: not WorkerQueryOp.active, "Mode filtering refresh did not finish")
    for directory in fixture_directories:
        shutil.rmtree(directory)
    js("window.refreshBackups()")
    wait(
        lambda: (
            js(
                "[...document.querySelectorAll('.backup-row .backup-trainer strong')].map(e => e.textContent)"
            )
            == original_trainers
        ),
        "Filtering fixtures were not removed from the rendered list",
    )
    wait(lambda: not WorkerQueryOp.active, "Filtering cleanup refresh did not finish")

    # Measure actual Chromium colours, including native pointer hover. Small
    # action labels need 4.5:1 contrast in either state.
    for selector in (".restore-btn", ".delete-btn"):
        for hovered in (False, True):
            point = js(f"""(() => {{
                const r = document.querySelector('{selector}').getBoundingClientRect();
                return {{x: r.x + r.width / 2, y: r.y + r.height / 2}};
            }})()""")
            QTest.mouseMove(
                view.focusProxy(),
                QPoint(int(point["x"]), int(point["y"])) if hovered else QPoint(2, 2),
            )
            QTest.qWait(100)
            contrast = js(f"""(() => {{
                const button = document.querySelector('{selector}');
                // The label is on the plate. The button itself is the line around it.
                const plate = getComputedStyle(button, '::before').backgroundColor;
                const luminance = color => {{
                    const linear = color.match(/[\\d.]+/g).slice(0, 3).map(Number)
                        .map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
                    return linear.reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
                }};
                const values = [luminance(getComputedStyle(button).color), luminance(plate)].sort((a, b) => a - b);
                return {{ratio: (values[1] + .05) / (values[0] + .05), hovered: button.matches(':hover')}};
            }})()""")
            assert contrast["hovered"] == hovered, (selector, contrast)
            assert contrast["ratio"] >= 4.5, (selector, hovered, contrast)

    # The cursor waits for the player, then follows the mouse and the arrow keys.
    # Create is left of the backups and View backup files is above them.
    def press(key):
        QTest.keyClick(view.focusProxy(), key)

    def focused(expected):
        wait(
            lambda: (
                js("document.activeElement.className + document.activeElement.id")
                == expected
            ),
            f"The arrow keys did not reach {expected}",
        )

    js("document.activeElement.blur(); window.focus()")
    view.focusProxy().setFocus()
    for key, expected in (
        (Qt.Key.Key_Down, "backup-date px-name"),
        (Qt.Key.Key_Right, "restore-btn px-button"),
        (Qt.Key.Key_Right, "delete-btn px-button danger"),
        (Qt.Key.Key_Left, "restore-btn px-button"),
        (Qt.Key.Key_Left, "backup-date px-name"),
        (Qt.Key.Key_Left, "px-button primarymanual-backup-btn"),
        (Qt.Key.Key_Right, "backup-date px-name"),
        (Qt.Key.Key_Up, "px-button jaggedopen-folder-btn"),
        (Qt.Key.Key_Down, "backup-date px-name"),
    ):
        press(key)
        focused(expected)
    assert js("document.querySelectorAll('.backup-row.current').length") == 1

    # Every way out of a prompt leaves the saves alone. Each prompt names its
    # backup, and the restore prompt shows the save that it replaces too.
    def modal_hidden():
        return js(
            "document.getElementById('backup-modal').classList.contains('hidden')"
        )

    def saves():
        return [row["path"] for row in manager.get_backups()]

    untouched = saves()
    for button, words in (
        (".restore-btn", ("Restore this backup?", "Current save")),
        (".delete-btn", ("undo",)),
        ("#manual-backup-btn", ("copy of your game", "until you manually delete it")),
    ):
        for leave in ("cancel", "escape", "backdrop"):
            js(f"document.querySelector('{button}').click()")
            text = js("document.getElementById('backup-modal').textContent")
            assert "W" * 24 in text and all(word in text for word in words), text
            if leave == "cancel":
                js("document.getElementById('backup-modal-cancel').click()")
            elif leave == "escape":
                press(Qt.Key.Key_Escape)
            else:
                js("document.getElementById('backup-modal').click()")
            wait(modal_hidden, f"{leave} did not close the prompt")
            js("document.getElementById('backup-modal-confirm').click()")
    QTest.qWait(200)
    assert saves() == untouched
    assert not window.backup_bridge._action_active
    assert save_import.pending_import_info(db.db_path) is None

    # Create, then delete, through the page. The list follows each change.
    js("document.getElementById('manual-backup-btn').click()")
    js("document.getElementById('backup-modal-confirm').click()")
    wait(
        lambda: (
            js("document.querySelectorAll('.backup-row').length") == len(untouched) + 1
        ),
        "The new backup is not in the list",
    )
    assert js("document.getElementById('toast').textContent") == "Backup created."
    assert js("document.querySelector('.backup-row').matches('.current')")
    assert len(saves()) == len(untouched) + 1
    with patch.object(
        type(manager), "delete_backup", side_effect=OSError("Simulated failure")
    ):
        js("document.querySelector('.delete-btn').click()")
        js("document.getElementById('backup-modal-confirm').click()")
        wait(
            lambda: js("document.getElementById('toast').matches('.visible.error')"),
            "Delete failure not shown",
        )
    assert len(saves()) == len(untouched) + 1
    wait(lambda: not WorkerQueryOp.active, "Failed delete refresh did not finish")
    js("document.querySelector('.delete-btn').click()")
    js("document.getElementById('backup-modal-confirm').click()")
    wait(
        lambda: js("document.querySelectorAll('.backup-row').length") == len(untouched),
        "The deleted backup is still in the list",
    )
    assert js("document.getElementById('toast').textContent") == "Backup deleted."
    assert saves() == untouched
    wait(lambda: not WorkerQueryOp.active, "Delete refresh did not finish")

    # Without backups, the page still offers the first one and shows the save.
    with patch.object(type(manager), "get_backups", return_value=[]):
        js("window.refreshBackups()")
        wait(
            lambda: (
                js("document.getElementById('backup-title').textContent")
                == "No backups yet"
            ),
            "The empty list is not announced",
        )
        assert js("document.querySelectorAll('.backup-row').length") == 0
        status = js("document.getElementById('backup-status').textContent")
        assert "first backup" in status
        assert f"the newest {manager.MAX_BACKUPS}. Yours stay until" in status
        assert not js("document.getElementById('manual-backup-btn').disabled")
        wait(lambda: not WorkerQueryOp.active, "Empty refresh did not finish")

        # Developer mode keeps more, and the page says so without a reload.
        setting = manager.settings_obj.get
        with patch.object(
            manager.settings_obj,
            "get",
            side_effect=lambda key, *default: (
                key == "misc.developer_mode" or setting(key, *default)
            ),
        ):
            js("window.refreshBackups()")
            wait(
                lambda: (
                    f"any from the last {manager.MAX_BACKUP_AGE_DAYS} days. Yours stay"
                    in js("document.getElementById('backup-status').textContent")
                ),
                "The page does not describe developer mode",
            )
            wait(lambda: not WorkerQueryOp.active, "Mode refresh did not finish")
    js("window.refreshBackups()")
    wait(
        lambda: js("document.querySelectorAll('.backup-row').length") == len(untouched),
        "The backups did not come back",
    )
    wait(lambda: not WorkerQueryOp.active, "Refill refresh did not finish")

    opener = (
        (os, "startfile")
        if hasattr(os, "startfile")
        else (
            shop_obj.QDesktopServices,
            "openUrl",
        )
    )
    with patch.object(*opener, return_value=True) as opened:
        js("document.getElementById('open-folder-btn').click()")
        wait(lambda: opened.called, "View backup files did not open the folder")
    wait(
        lambda: not js("document.getElementById('open-folder-btn').disabled"),
        "The page stayed busy after opening the folder",
    )

    # A real status worker queues behind staging. The GUI timer must fire while
    # that lock is still held, not merely once the worker finally releases it.
    held, release = threading.Event(), threading.Event()

    def hold_staging():
        with save_import._STAGING_LOCK:
            held.set()
            assert release.wait(10)

    holder = threading.Thread(target=hold_staging)
    holder.start()
    assert held.wait(5)
    fired = []
    start = time.monotonic()
    QTimer.singleShot(30, lambda: fired.append(time.monotonic() - start))
    try:
        js("window.dispatchEvent(new Event('focus'))")
        wait(lambda: bool(fired), "GUI timer froze behind staging")
        assert fired[0] < 0.5, fired
        assert WorkerQueryOp.active, "Status unexpectedly bypassed the held lock"
        # Repeated focus events coalesce to one worker; an old reply may not
        # replace data from a newer profile/page request.
        js("for(let i=0;i<8;i++) window.dispatchEvent(new Event('focus'))")
        assert len(WorkerQueryOp.active) == 1
    finally:
        release.set()
        holder.join(5)
    wait(lambda: not WorkerQueryOp.active, "Status worker never completed")
    QTest.qWait(250)
    wait(lambda: not WorkerQueryOp.active, "Coalesced refresh never completed")

    sizes = [
        (1180, 720, 1),
        (840, 590, 1),
        (420, 640, 1),
        (1024, 720, 1),
        (1180, 720, 2),
    ]
    for width, height, zoom, sprites in [
        (*size, sprites) for size in sizes for sprites in (True, False)
    ]:
        view.setZoomFactor(zoom)
        window.resize(width, height)
        js(
            "document.body.classList.toggle('ankimon-sprites-hidden', "
            f"{json.dumps(not sprites)})"
        )
        QTest.qWait(100)
        layout = js("""(() => {
            const viewport = document.querySelector('.content-scroll').getBoundingClientRect();
            const buttons = [...document.querySelectorAll('.backup-actions button')].map(b => b.getBoundingClientRect());
            // Every fact and control stays inside the window, unclipped.
            const parts = [...document.querySelectorAll('.save-pair, button:not(.nav-menu-item), #backup-status, h1, h2')]
                .filter(e => e.offsetParent && !e.closest('#backup-modal'));
            return {
                actions: buttons.every(r => r.left >= viewport.left && r.right <= viewport.right + 1 && r.width > 0),
                clipped: parts.filter(e => e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > innerWidth)
                    .map(e => e.className + e.id + e.textContent),
                sideways: document.documentElement.scrollWidth > innerWidth,
            };
        })()""")
        assert layout == {"actions": True, "clipped": [], "sideways": False}, (
            width,
            height,
            zoom,
            sprites,
            layout,
        )
        for button in (".restore-btn", ".delete-btn", "#manual-backup-btn"):
            js(f"document.querySelector('{button}').click()")
            assert js("""[...document.querySelectorAll('#backup-modal :is(h2, p, button, .save-pair)')]
                .filter(e => e.offsetParent).map(e => e.getBoundingClientRect())
                .every(r => r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth)"""), (
                width,
                height,
                zoom,
                button,
                "The prompt does not fit",
            )
            js("document.getElementById('backup-modal-cancel').click()")
        # Reach and open a prompt with the keys alone, then with the mouse alone.
        js("document.activeElement.blur()")
        for key, expected in (
            (Qt.Key.Key_Down, "backup-date px-name"),
            (Qt.Key.Key_Right, "restore-btn px-button"),
            (Qt.Key.Key_Right, "delete-btn px-button danger"),
        ):
            press(key)
            focused(expected)
        press(Qt.Key.Key_Return)
        wait(lambda: not modal_hidden(), "Enter did not open the prompt")
        press(Qt.Key.Key_Escape)
        wait(modal_hidden, "Escape did not close the prompt")
        point = js("""(() => {
            const r = document.querySelector('.restore-btn').getBoundingClientRect();
            return {x: r.x + r.width / 2, y: r.y + r.height / 2};
        })()""")
        QTest.mouseClick(
            view.focusProxy(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(int(point["x"] * zoom), int(point["y"] * zoom)),
        )
        wait(lambda: not modal_hidden(), "A click did not open the prompt")
        js("document.getElementById('backup-modal-cancel').click()")
    assert saves() == untouched
    js("document.body.classList.remove('ankimon-sprites-hidden')")
    view.setZoomFactor(1)
    window.resize(1180, 720)

    js(
        "document.querySelector('.restore-btn').focus(); document.querySelector('.restore-btn').click()"
    )
    assert js("document.activeElement.id") == "backup-modal-cancel"
    assert js("document.querySelector('.app-container').inert")
    assert js(
        "document.getElementById('backup-modal-saves').textContent.includes('W'.repeat(24))"
    )
    for modifier in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
        for _ in range(5):
            QTest.keyClick(view.focusProxy(), Qt.Key.Key_Tab, modifier)
            assert js("document.activeElement.closest('#backup-modal') !== null")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Escape)
    # Native Qt key delivery can complete before Chromium handles Escape.
    wait(
        lambda: js(
            "document.getElementById('backup-modal').classList.contains('hidden')"
        ),
        "Escape did not close the backup confirmation",
    )
    assert js("document.activeElement.classList.contains('restore-btn')")

    # Native menu navigation and window hide also retire destructive callbacks.
    for leave in ("navigation", "hide"):
        js("document.querySelector('.delete-btn').click()")
        if leave == "navigation":
            window.load_screen(shop_obj.SCREEN_ITEMS)
            window.load_screen(shop_obj.SCREEN_BACKUP)
        else:
            window.hide()
            window.show()
        wait(
            lambda: js(
                "document.getElementById('backup-modal').classList.contains('hidden')"
            ),
            "Destructive confirmation survived leaving the page",
        )
        js("document.getElementById('backup-modal-confirm').click()")
        assert manager.get_backups(), "Stale confirmation deleted the backup"
    js("window.dispatchEvent(new Event('focus'))")
    QTest.qWait(300)
    wait(lambda: not WorkerQueryOp.active, "Reentry refresh did not finish")

    # Dispatch through the real bridge, then switch Normal -> Developer ->
    # Normal before the worker starts. The unchanged final pathname must not
    # disguise the intervening database generation.
    for action in ("create", "restore"):
        paths_before = {
            row["path"] for row in manager.get_backups(include_inactive=True)
        }
        confirmed = window.backup_bridge._context_token()
        WorkerQueryOp.gate.clear()
        try:
            if action == "create":
                result = window.backup_bridge.createBackup(confirmed)
            else:
                result = window.backup_bridge.restoreBackup(
                    manager.get_backups()[0]["path"], confirmed
                )
            assert result.get("pending"), result
            assert db.switch_database("ankimonDEV.db")
            assert db.switch_database("ankimon.db")
        finally:
            WorkerQueryOp.gate.set()
        wait(lambda: not WorkerQueryOp.active, "Invalidated action did not finish")
        assert not window.backup_bridge._action_active
        assert {
            row["path"] for row in manager.get_backups(include_inactive=True)
        } == paths_before
        for name in ("ankimon.db", "ankimonDEV.db"):
            assert save_import.pending_import_info(db.db_path.parent / name) is None
    js("window.refreshBackups()")
    QTest.qWait(300)
    wait(lambda: not WorkerQueryOp.active, "Account-change refresh did not finish")

    # Real restore through Chromium, with an explicit warning persisted by the
    # staged-save API. Folder integration failure must keep every row and the
    # armed restore's restart/cancellation guidance visible.
    js(
        "document.querySelector('.restore-btn').click(); document.getElementById('backup-modal-confirm').click()"
    )
    wait(
        lambda: js(
            "document.getElementById('backup-status').textContent.includes('Restart') || document.getElementById('backup-status').textContent.includes('restart')"
        ),
        "Restore did not retain restart guidance",
    )
    wait(lambda: not WorkerQueryOp.active, "Restore worker did not finish")
    pending = save_import.pending_import_info(db.db_path)
    assert pending is not None
    save_import.set_pending_import_warning(
        db.db_path,
        "Damaged save preserved for recovery.",
        expected_token=pending["token"],
    )
    js("window.dispatchEvent(new Event('focus'))")
    wait(
        lambda: js(
            "document.getElementById('backup-status').textContent.includes('Damaged save')"
        ),
        "Warning not displayed",
    )

    # Nothing but its own buttons leaves the restart screen, which names the
    # backup. Its warning arrived after it opened.
    def modal_kind():
        return js(
            "document.getElementById('backup-modal').matches('.hidden') ? ''"
            " : document.getElementById('backup-modal').dataset.kind"
        )

    # Check each way out before a refresh could bring the screen back.
    js(
        "window.probeKeys = 0; document.addEventListener('keydown', () => { window.probeKeys += 1; })"
    )
    press(Qt.Key.Key_Escape)
    wait(lambda: js("window.probeKeys") == 1, "Escape did not reach the page")
    assert modal_kind() == "restart"
    js("document.getElementById('backup-modal').click()")
    assert modal_kind() == "restart"
    js("window.dispatchEvent(new Event('focus'))")
    QTest.qWait(300)
    wait(lambda: not WorkerQueryOp.active, "Restart refresh did not finish")
    assert modal_kind() == "restart"
    with patch.object(type(manager), "get_backups", side_effect=OSError("Locked")):
        js("window.refreshBackups()")
        wait(
            lambda: js("document.querySelector('.backup-error') !== null"),
            "The failed refresh was not shown",
        )
        wait(lambda: not WorkerQueryOp.active, "Failed refresh did not finish")
    assert modal_kind() == "restart"
    js("window.refreshBackups()")
    wait(
        lambda: js("document.querySelectorAll('.backup-row').length") >= 1,
        "The backups did not come back after a failed refresh",
    )
    wait(lambda: not WorkerQueryOp.active, "Refresh after a failure did not finish")
    assert js("document.querySelector('.app-container').inert")
    text = js("document.getElementById('backup-modal').textContent")
    assert "W" * 24 in text and "Damaged save" in text, text

    # While another save operation runs, both buttons say so in front of the screen,
    # and the button that was pressed keeps the focus.
    operation = save_import.reserve_save_operation()
    try:
        for button in ("backup-modal-confirm", "backup-modal-cancel"):
            js("document.getElementById('toast').classList.remove('visible')")
            js(
                f"document.getElementById('{button}').focus(); document.getElementById('{button}').click()"
            )
            wait(
                lambda: js(
                    "document.getElementById('toast').matches('.visible.error')"
                ),
                f"{button} did not say why it was refused",
            )
            assert js("document.activeElement.id") == button
            assert modal_kind() == "restart"
        assert js(
            "Number(getComputedStyle(document.getElementById('toast')).zIndex)"
            " > Number(getComputedStyle(document.getElementById('backup-modal')).zIndex)"
        )
    finally:
        operation.release()
    assert save_import.pending_import_info(db.db_path)["token"] == pending["token"]

    # Close Anki asks Anki itself. If that fails, the screen says so and stays.
    with patch.object(utils, "close_anki") as closed:
        js("document.getElementById('backup-modal-confirm').click()")
        wait(lambda: closed.called, "Close Anki did not reach Anki")
    assert modal_kind() == "restart"
    with patch.object(utils, "close_anki", side_effect=OSError("Simulated refusal")):
        assert window.backup_bridge.closeAnki() == {"ok": True}
        wait(
            lambda: (
                "Simulated refusal"
                in js("document.getElementById('backup-modal-message').textContent")
            ),
            "The failure to close Anki was not shown",
        )
    js("window.refreshBackups()")
    QTest.qWait(300)
    wait(lambda: not WorkerQueryOp.active, "Refresh after refusal did not finish")
    assert modal_kind() == "restart"
    assert not js("document.getElementById('backup-modal-confirm').disabled")
    assert save_import.pending_import_info(db.db_path)["token"] == pending["token"]

    # Cancel restore, on a fresh restart screen, removes the prepared save.
    js("window.beforeReload = true; location.reload()")
    wait(
        lambda: (
            js(
                "!window.beforeReload && document.getElementById('backup-modal')?.dataset.kind"
            )
            == "restart"
        ),
        "The restart screen did not come back",
    )
    wait(lambda: not WorkerQueryOp.active, "Reload refresh did not finish")
    js("document.getElementById('backup-modal-cancel').click()")
    wait(lambda: modal_kind() == "prompt", "Cancel restore did not report its outcome")
    assert save_import.pending_import_info(db.db_path) is None
    js("document.getElementById('backup-modal-confirm').click()")
    wait(lambda: not WorkerQueryOp.active, "Cancel restore did not finish")
    wait(
        lambda: js("!document.querySelector('.restore-btn').disabled"),
        "Restore controls stayed disabled after Cancel restore",
    )
    js(
        "document.querySelector('.restore-btn').click(); document.getElementById('backup-modal-confirm').click()"
    )
    wait(lambda: modal_kind() == "restart", "The second restore was not prepared")
    wait(lambda: not WorkerQueryOp.active, "Second restore did not finish")
    pending = save_import.pending_import_info(db.db_path)

    before = js("document.getElementById('backup-status').textContent")
    cards = js("document.querySelectorAll('.backup-row').length")

    def assert_folder_open_failure():
        js("document.getElementById('open-folder-btn').click()")
        wait(
            lambda: js("document.getElementById('toast').classList.contains('error')"),
            "Folder failure not shown",
        )

    if hasattr(os, "startfile"):
        with patch.object(
            os, "startfile", side_effect=OSError("Simulated folder-open failure")
        ):
            assert_folder_open_failure()
    else:
        with patch.object(shop_obj.QDesktopServices, "openUrl", return_value=False):
            assert_folder_open_failure()
    assert js("document.querySelectorAll('.backup-row').length") == cards
    assert js("document.getElementById('backup-status').textContent") == before
    assert "Cancel Pending Save Import" in before
    assert save_import.pending_import_info(db.db_path)["token"] == pending["token"]

    # Reserve a native cancellation before its worker can run. A fresh status
    # must disable the Web UI, and even a direct stale-page restore request must
    # refuse while cancellation is queued. Release it, then prepare a new save
    # through Chromium: the older cancellation must not remove that new import.
    cancel_entered, allow_cancel = threading.Event(), threading.Event()
    cancel_targets = save_transfer._cancel_import_targets

    def queued_cancel(targets, validate=None, operation=None):
        cancel_entered.set()
        if not allow_cancel.wait(30):
            raise TimeoutError("Controlled cancellation was not released")
        return cancel_targets(targets, validate, operation)

    with patch.object(save_transfer, "_cancel_import_targets", queued_cancel):
        try:
            save_transfer.cancel_pending_save_import_async(
                manager.capture_context(), notify=window.show_backup_notice
            )
            assert cancel_entered.wait(5), "Cancellation worker did not queue"
            assert save_import.save_operation_busy()
            confirmed = window.backup_bridge._context_token()
            rejected = window.backup_bridge.restoreBackup(
                manager.get_backups()[0]["path"], confirmed
            )
            assert rejected.get("ok") is False and not rejected.get("pending"), rejected
            assert (
                save_import.pending_import_info(db.db_path)["token"] == pending["token"]
            )
            js("window.refreshBackups()")
            wait(
                lambda: js("document.querySelector('.restore-btn').disabled"),
                "Queued native cancellation did not disable restore controls",
            )
            assert js("document.getElementById('manual-backup-btn').disabled")
            js("document.querySelector('.restore-btn').click()")
            assert modal_kind() == "restart"
        finally:
            allow_cancel.set()
        wait(lambda: not WorkerQueryOp.active, "Cancellation did not complete")
    assert not save_import.save_operation_busy()
    assert save_import.pending_import_info(db.db_path) is None
    wait(
        lambda: modal_kind() == "prompt",
        "Native cancellation did not report its outcome",
    )
    js(
        "document.getElementById('backup-modal-confirm').click(); window.refreshBackups()"
    )
    wait(
        lambda: js("!document.querySelector('.restore-btn').disabled"),
        "Restore controls stayed disabled after cancellation",
    )
    js(
        "document.querySelector('.restore-btn').click(); document.getElementById('backup-modal-confirm').click()"
    )
    wait(
        lambda: save_import.pending_import_info(db.db_path) is not None,
        "A restore after cancellation was not staged",
    )
    wait(lambda: not WorkerQueryOp.active, "New restore did not complete")
    replacement = save_import.pending_import_info(db.db_path)
    assert replacement["token"] != pending["token"]
    QTest.qWait(100)
    assert save_import.pending_import_info(db.db_path)["token"] == replacement["token"]

    # Worker failure must release the reservation and preserve the prepared
    # replacement. If the user navigates away while cancellation is queued,
    # its error must also appear when they return to the cached backup page.
    for navigate_away in (False, True):
        message = f"Cancellation probe failure (navigation={navigate_away})"
        with patch.object(
            save_transfer, "_cancel_import_targets", side_effect=OSError(message)
        ):
            WorkerQueryOp.gate.clear()
            try:
                save_transfer.cancel_pending_save_import_async(
                    manager.capture_context(), notify=window.show_backup_notice
                )
                if navigate_away:
                    window.load_screen(shop_obj.SCREEN_ITEMS)
                    wait(
                        lambda: shop_obj.SCREEN_ITEMS in window.ready_screens,
                        "Items did not load while cancellation was queued",
                    )
            finally:
                WorkerQueryOp.gate.set()
            wait(
                lambda: not WorkerQueryOp.active, "Failed cancellation did not complete"
            )
        assert not save_import.save_operation_busy()
        assert (
            save_import.pending_import_info(db.db_path)["token"] == replacement["token"]
        )
        if navigate_away:
            assert window._pending_backup_notice == (
                f"The pending save import could not be cancelled: {message}",
                True,
            )
            window.load_screen(shop_obj.SCREEN_BACKUP)
        wait(
            lambda: js(
                "!document.getElementById('backup-modal').classList.contains('hidden')"
                f" && document.getElementById('backup-modal-message').textContent.includes({json.dumps(message)})"
            ),
            "Native cancellation failure was not reported on the backup page",
        )
        assert window._pending_backup_notice is None
        js(
            "document.getElementById('backup-modal-confirm').click(); window.refreshBackups()"
        )
        wait(
            lambda: js("!document.querySelector('.restore-btn').disabled"),
            "Restore controls stayed disabled after cancellation failure",
        )
        wait(lambda: not WorkerQueryOp.active, "Failure refresh did not complete")
    screenshot = os.environ.get("ANKIMON_BACKUP_PROBE_SCREENSHOT")
    if screenshot:
        assert view.grab().save(screenshot)

    # Native cancellation belongs to mw rather than the originating dialog. Its
    # worker must finish and release the reservation even if that dialog dies.
    cancel_entered.clear()
    allow_cancel.clear()
    with patch.object(save_transfer, "_cancel_import_targets", queued_cancel):
        try:
            save_transfer.cancel_pending_save_import_async(
                manager.capture_context(), notify=window.show_backup_notice
            )
            assert cancel_entered.wait(5), "Final cancellation worker did not queue"
            destroyed = []
            window.destroyed.connect(lambda: destroyed.append(True))
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            assert destroyed, "The originating dialog was not destroyed"
        finally:
            allow_cancel.set()
        wait(
            lambda: not WorkerQueryOp.active,
            "Cancellation did not survive dialog deletion",
        )
    assert save_import.pending_import_info(db.db_path) is None
    assert not save_import.save_operation_busy()
    session.app.processEvents()
    print(
        json.dumps(
            {
                "backup_manager": "passed",
                "gui_timer_seconds": fired[0],
                "layout_cases": 2 * len(sizes),
                "active_database_filtering_cases": len(filtering_cases),
                "native_cancellation_cases": 4,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
