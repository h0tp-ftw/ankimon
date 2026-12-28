"""Regression tests for ShowInfoLogger.log_and_showinfo() dialog ownership/title.

Issue #1353: parentless QMessageBox("Log Message") dialogs did not belong to
the window that triggered them and could open behind it, freezing Anki.
"""

import os
import subprocess
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"

_SUBPROCESS_PREAMBLE = """
import sys, types
sys.path.insert(0, {src!r})

for pkg in ("Ankimon", "Ankimon.pyobj"):
    m = types.ModuleType(pkg)
    m.__path__ = [{src!r} + "/Ankimon" + pkg[len("Ankimon"):].replace(".", "/")]
    m.__package__ = pkg
    sys.modules[pkg] = m
"""


def _run_qt(body: str):
    code = _SUBPROCESS_PREAMBLE.format(src=str(_SRC)) + body
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"subprocess failed (exit {proc.returncode})\n"
        f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    assert "OK" in proc.stdout, f"incomplete output:\n{proc.stdout}\n{proc.stderr}"


def test_log_and_showinfo_attaches_to_and_centers_on_active_window(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
owner = QDialog()
owner.setGeometry(100, 100, 400, 300)
owner.show()
app.processEvents()

captured = []
titles = []
orig_set_title = QMessageBox.setWindowTitle
orig_exec = QMessageBox.exec


def spy_set_title(self, title):
    titles.append(title)
    return orig_set_title(self, title)


def spy_exec(self):
    def inspect_and_close():
        try:
            captured.append({{
                "title_arg": titles[-1] if titles else None,
                "window_title": self.windowTitle(),
                "parent": self.parent(),
                "transient": self.windowHandle().transientParent() if self.windowHandle() else None,
                "box_center": (self.frameGeometry().center().x(), self.frameGeometry().center().y()),
                "owner_center": (owner.frameGeometry().center().x(), owner.frameGeometry().center().y()),
                "owner_handle": owner.windowHandle(),
                "is_modal": self.isModal(),
            }})
        finally:
            self.accept()

    QTimer.singleShot(0, inspect_and_close)
    return orig_exec(self)


QMessageBox.setWindowTitle = spy_set_title
QMessageBox.exec = spy_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: owner)

try:
    logger = ShowInfoLogger(name="test-1353-owner", log_filename={log_path!r})
    logger.log_and_showinfo("info", "hello owner")
finally:
    QMessageBox.setWindowTitle = orig_set_title
    QMessageBox.exec = orig_exec

assert len(captured) == 1, f"expected 1 dialog, got {{len(captured)}}"
info = captured[0]
assert info["is_modal"], "real exec() after show() must remain modal"
assert info["title_arg"] == "Ankimon", f"unexpected title arg: {{info['title_arg']!r}}"
# Qt on macOS ignores QMessageBox.setWindowTitle() per Apple HIG.
if sys.platform != "darwin":
    assert info["window_title"] == "Ankimon", (
        f"unexpected windowTitle: {{info['window_title']!r}}"
    )
assert info["parent"] is None, "must not pass owner as QWidget parent (stylesheet leak)"
assert info["owner_handle"] is not None, "premise: visible owner has a windowHandle"
assert info["transient"] is info["owner_handle"], (
    f"expected transientParent={{info['owner_handle']!r}}, got {{info['transient']!r}}"
)
dx = abs(info["box_center"][0] - info["owner_center"][0])
dy = abs(info["box_center"][1] - info["owner_center"][1])
assert dx <= 2 and dy <= 2, (
    f"dialog center {{info['box_center']}} not centered on owner {{info['owner_center']}}"
)
print("OK")
"""
    )


def test_log_and_showinfo_prefers_active_modal_widget_over_active_window(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
bg_win = QDialog()
bg_win.setGeometry(50, 50, 300, 200)
bg_win.show()

modal_win = QDialog()
modal_win.setGeometry(400, 300, 260, 180)
modal_win.show()
app.processEvents()

captured = []
titles = []
orig_set_title = QMessageBox.setWindowTitle
orig_exec = QMessageBox.exec


def spy_set_title(self, title):
    titles.append(title)
    return orig_set_title(self, title)


def fake_exec(self):
    captured.append({{
        "title_arg": titles[-1] if titles else None,
        "parent": self.parent(),
        "transient": self.windowHandle().transientParent() if self.windowHandle() else None,
        "modal_handle": modal_win.windowHandle(),
    }})
    return 0


QMessageBox.setWindowTitle = spy_set_title
QMessageBox.exec = fake_exec
QApplication.activeModalWidget = staticmethod(lambda: modal_win)
QApplication.activeWindow = staticmethod(lambda: bg_win)

try:
    logger = ShowInfoLogger(name="test-1353-modal", log_filename={log_path!r})
    logger.log_and_showinfo("warning", "hello modal")
finally:
    QMessageBox.setWindowTitle = orig_set_title
    QMessageBox.exec = orig_exec

assert len(captured) == 1
assert captured[0]["title_arg"] == "Ankimon", f"unexpected title: {{captured[0]['title_arg']!r}}"
assert captured[0]["parent"] is None
assert captured[0]["transient"] is captured[0]["modal_handle"]
print("OK")
"""
    )


def test_log_and_showinfo_without_active_window_shows_titled_dialog(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtWidgets import QApplication, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
captured = []
titles = []
orig_set_title = QMessageBox.setWindowTitle
orig_exec = QMessageBox.exec


def spy_set_title(self, title):
    titles.append(title)
    return orig_set_title(self, title)


def fake_exec(self):
    captured.append({{
        "title_arg": titles[-1] if titles else None,
        "window_title": self.windowTitle(),
        "parent": self.parent(),
        "text": self.text(),
    }})
    return 0


QMessageBox.setWindowTitle = spy_set_title
QMessageBox.exec = fake_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: None)

try:
    logger = ShowInfoLogger(name="test-1353-none", log_filename={log_path!r})
    logger.log_and_showinfo("error", "no owner here")
finally:
    QMessageBox.setWindowTitle = orig_set_title
    QMessageBox.exec = orig_exec

assert len(captured) == 1
assert captured[0]["title_arg"] == "Ankimon", f"unexpected title: {{captured[0]['title_arg']!r}}"
if sys.platform != "darwin":
    assert captured[0]["window_title"] == "Ankimon"
assert captured[0]["parent"] is None
assert captured[0]["text"] == "no owner here"
print("OK")
"""
    )


def test_log_and_showinfo_headless_without_qapplication_records_event(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtWidgets import QApplication
from Ankimon.events import events
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

assert QApplication.instance() is None
seen = []
events.enable(sink=seen.append)
try:
    logger = ShowInfoLogger(name="test-1353-headless", log_filename={log_path!r})
    logger.log_and_showinfo("info", "headless event")
finally:
    events.disable()

assert any(
    ev.get("type") == "log" and ev.get("level") == "info" and ev.get("message") == "headless event"
    for ev in seen
), f"expected log event, got {{seen!r}}"
print("OK")
"""
    )


def test_log_and_showinfo_deleted_owner_still_shows_unowned_dialog(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6 import sip
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
owner = QDialog()
owner.show()
app.processEvents()
sip.delete(owner)

captured = []
titles = []
orig_set_title = QMessageBox.setWindowTitle
orig_exec = QMessageBox.exec


def spy_set_title(self, title):
    titles.append(title)
    return orig_set_title(self, title)


def fake_exec(self):
    captured.append({{
        "title_arg": titles[-1] if titles else None,
        "window_title": self.windowTitle(),
        "parent": self.parent(),
        "transient": self.windowHandle().transientParent() if self.windowHandle() else None,
    }})
    return 0


QMessageBox.setWindowTitle = spy_set_title
QMessageBox.exec = fake_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: owner)

try:
    logger = ShowInfoLogger(name="test-1353-deleted", log_filename={log_path!r})
    logger.log_and_showinfo("info", "deleted owner")
finally:
    QMessageBox.setWindowTitle = orig_set_title
    QMessageBox.exec = orig_exec

assert len(captured) == 1, f"expected 1 dialog, got {{len(captured)}}"
info = captured[0]
assert info["title_arg"] == "Ankimon", f"unexpected title arg: {{info['title_arg']!r}}"
if sys.platform != "darwin":
    assert info["window_title"] == "Ankimon"
assert info["parent"] is None
assert info["transient"] is None, f"expected no transientParent, got {{info['transient']!r}}"
print("OK")
"""
    )


def test_log_and_showinfo_hidden_and_minimized_owners_not_attached(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])

hidden_owner = QDialog()
hidden_owner.show()
app.processEvents()
hidden_owner.hide()
app.processEvents()
assert not hidden_owner.isVisible()
assert hidden_owner.windowHandle() is not None, "premise: hidden window retains windowHandle"

minimized_owner = QDialog()
minimized_owner.show()
app.processEvents()
minimized_owner.showMinimized()
app.processEvents()
# Offscreen QPA may not honor showMinimized(); patch isMinimized if needed.
orig_is_minimized = minimized_owner.isMinimized
minimized_owner.isMinimized = lambda: True

captured = []
orig_exec = QMessageBox.exec


def fake_exec(self):
    captured.append({{
        "parent": self.parent(),
        "transient": self.windowHandle().transientParent() if self.windowHandle() else None,
    }})
    return 0


QMessageBox.exec = fake_exec
QApplication.activeModalWidget = staticmethod(lambda: None)

try:
    logger = ShowInfoLogger(name="test-1353-hidden-min", log_filename={log_path!r})
    QApplication.activeWindow = staticmethod(lambda: hidden_owner)
    logger.log_and_showinfo("info", "hidden owner")
    QApplication.activeWindow = staticmethod(lambda: minimized_owner)
    logger.log_and_showinfo("info", "minimized owner")
finally:
    QMessageBox.exec = orig_exec
    minimized_owner.isMinimized = orig_is_minimized

assert len(captured) == 2, f"expected 2 dialogs, got {{len(captured)}}"
for label, info in (("hidden", captured[0]), ("minimized", captured[1])):
    assert info["parent"] is None, f"{{label}}: expected parent=None"
    assert info["transient"] is None, (
        f"{{label}}: expected transientParent=None, got {{info['transient']!r}}"
    )
print("OK")
"""
    )


def test_log_and_showinfo_clamps_dialog_inside_screen_for_offscreen_owner(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
owner = QDialog()
avail = app.primaryScreen().availableGeometry()

captured = []
orig_exec = QMessageBox.exec


def fake_exec(self):
    ok = self.button(QMessageBox.StandardButton.Ok)
    assert ok is not None, "premise: shown QMessageBox has an OK button"
    ok_tl = ok.mapToGlobal(ok.rect().topLeft())
    ok_br = ok.mapToGlobal(ok.rect().bottomRight())
    captured.append({{
        "frame": self.frameGeometry(),
        "avail": (owner.screen() or app.primaryScreen()).availableGeometry(),
        "ok_tl": ok_tl,
        "ok_br": ok_br,
        "is_modal": self.isModal(),
    }})
    return 0


QMessageBox.exec = fake_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: owner)

try:
    logger = ShowInfoLogger(name="test-1353-clamp", log_filename={log_path!r})
    # Bottom-right partly off-screen, then top-left partly off-screen.
    for x, y in (
        (avail.right() - 80, avail.bottom() - 80),
        (avail.left() - 250, avail.top() - 200),
    ):
        owner.setGeometry(x, y, 400, 300)
        owner.show()
        app.processEvents()
        logger.log_and_showinfo("info", "owner partly off-screen")
finally:
    QMessageBox.exec = orig_exec

assert len(captured) == 2
for idx, info in enumerate(captured):
    frame = info["frame"]
    screen_avail = info["avail"]
    assert info["is_modal"], f"case {{idx}}: dialog must remain modal"
    assert screen_avail.contains(frame), (
        f"case {{idx}}: frame {{frame.getRect()}} outside {{screen_avail.getRect()}}"
    )
    assert screen_avail.contains(info["ok_tl"]) and screen_avail.contains(info["ok_br"]), (
        f"case {{idx}}: OK button outside {{screen_avail.getRect()}}"
    )
print("OK")
"""
    )


def test_log_and_showinfo_centers_long_notice_using_post_show_size(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
avail = app.primaryScreen().availableGeometry()
owner = QDialog()
owner.setGeometry(
    avail.left() + 100,
    avail.top() + 100,
    max(300, avail.width() - 200),
    max(300, avail.height() - 200),
)
owner.show()
app.processEvents()

long_msg = (
    "This is a long diagnostic message explaining what happened during battle. " * 12
)

# Confirm premise: pre-show adjustSize() differs from post-show wrapped size.
probe = QMessageBox()
probe.setWindowTitle("Ankimon")
probe.setText(long_msg)
probe.setIcon(QMessageBox.Icon.Information)
probe.adjustSize()
pre_show_size = (probe.size().width(), probe.size().height())
probe.close()

captured = []
orig_exec = QMessageBox.exec


def spy_exec(self):
    def inspect_and_close():
        try:
            captured.append({{
                "size": (self.size().width(), self.size().height()),
                "box_center": (self.frameGeometry().center().x(), self.frameGeometry().center().y()),
                "owner_center": (owner.frameGeometry().center().x(), owner.frameGeometry().center().y()),
                "frame": self.frameGeometry(),
            }})
        finally:
            self.accept()

    QTimer.singleShot(0, inspect_and_close)
    return orig_exec(self)


QMessageBox.exec = spy_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: owner)

try:
    logger = ShowInfoLogger(name="test-1353-long-center", log_filename={log_path!r})
    logger.log_and_showinfo("info", long_msg)
finally:
    QMessageBox.exec = orig_exec

assert len(captured) == 1
info = captured[0]
assert info["size"] != pre_show_size, (
    f"premise: expected post-show size {{info['size']}} to differ from pre-show {{pre_show_size}}"
)
assert avail.contains(info["frame"]), (
    f"frame {{info['frame'].getRect()}} outside {{avail.getRect()}}"
)
dx = abs(info["box_center"][0] - info["owner_center"][0])
dy = abs(info["box_center"][1] - info["owner_center"][1])
assert dx <= 2 and dy <= 2, (
    f"long dialog center {{info['box_center']}} not centered on owner {{info['owner_center']}}"
)
print("OK")
"""
    )


def test_log_and_showinfo_very_long_message_offscreen_owner_keeps_ok_visible(tmp_path):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
avail = app.primaryScreen().availableGeometry()
owner = QDialog()
owner.setGeometry(avail.right() - 60, avail.bottom() - 60, 400, 300)
owner.show()
app.processEvents()

very_long_msg = (
    "This is a very long diagnostic message explaining what happened during battle. " * 40
)

captured = []
orig_exec = QMessageBox.exec


def spy_exec(self):
    def inspect_and_close():
        try:
            ok = self.button(QMessageBox.StandardButton.Ok)
            assert ok is not None, "expected OK button on shown QMessageBox"
            captured.append({{
                "is_modal": self.isModal(),
                "frame_h": self.frameGeometry().height(),
                "ok_tl": ok.mapToGlobal(ok.rect().topLeft()),
                "ok_br": ok.mapToGlobal(ok.rect().bottomRight()),
                "avail": (owner.screen() or app.primaryScreen()).availableGeometry(),
            }})
        finally:
            self.accept()

    QTimer.singleShot(0, inspect_and_close)
    return orig_exec(self)


QMessageBox.exec = spy_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: owner)

try:
    logger = ShowInfoLogger(name="test-1353-very-long", log_filename={log_path!r})
    logger.log_and_showinfo("info", very_long_msg)
finally:
    QMessageBox.exec = orig_exec

assert len(captured) == 1
info = captured[0]
screen_avail = info["avail"]
assert info["is_modal"], "real exec() after show() must remain modal"
assert screen_avail.contains(info["ok_tl"]) and screen_avail.contains(info["ok_br"]), (
    f"OK button ({{info['ok_tl'].x()}}, {{info['ok_tl'].y()}})..({{info['ok_br'].x()}}, {{info['ok_br'].y()}}) "
    f"outside {{screen_avail.getRect()}} (frame_h={{info['frame_h']}})"
)
print("OK")
"""
    )


def test_log_and_showinfo_falls_back_to_primary_screen_when_owner_screen_is_none(
    tmp_path,
):
    log_path = str(tmp_path / "app.log")
    _run_qt(
        f"""
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
from Ankimon.pyobj.InfoLogger import ShowInfoLogger

app = QApplication([])
primary_avail = app.primaryScreen().availableGeometry()
owner = QDialog()
owner.setGeometry(primary_avail.right() + 500, primary_avail.bottom() + 500, 400, 300)
owner.show()
app.processEvents()
owner.screen = lambda: None

captured = []
orig_exec = QMessageBox.exec


def fake_exec(self):
    ok = self.button(QMessageBox.StandardButton.Ok)
    assert ok is not None
    captured.append({{
        "frame": self.frameGeometry(),
        "ok_tl": ok.mapToGlobal(ok.rect().topLeft()),
        "ok_br": ok.mapToGlobal(ok.rect().bottomRight()),
    }})
    return 0


QMessageBox.exec = fake_exec
QApplication.activeModalWidget = staticmethod(lambda: None)
QApplication.activeWindow = staticmethod(lambda: owner)

try:
    logger = ShowInfoLogger(name="test-1353-primary-fallback", log_filename={log_path!r})
    logger.log_and_showinfo("info", "owner has no screen")
finally:
    QMessageBox.exec = orig_exec

assert len(captured) == 1
info = captured[0]
assert primary_avail.contains(info["frame"]), (
    f"frame {{info['frame'].getRect()}} outside primary {{primary_avail.getRect()}}"
)
assert primary_avail.contains(info["ok_tl"]) and primary_avail.contains(info["ok_br"]), (
    f"OK button outside primary {{primary_avail.getRect()}}"
)
print("OK")
"""
    )
