"""Focused Tier-1 coverage for the updater dialogs' busy-state controls.

The update windows (the prompt+progress window, the notes windows and the
legacy tabbed manager dialog) live in
``dialog_boxes/update_and_version/update_and_version.py`` now; this file
loads that module with Anki/Qt stubs and drives its mechanics directly.
"""

import contextlib
import importlib.util
import json
import string
import sys
import types
from pathlib import Path

import pytest


_SRC = Path(__file__).parent.parent / "src"

_MODULE_NAME = "Ankimon.dialog_boxes.update_and_version.update_and_version"


def _load_update_windows():
    module_names = (
        "aqt",
        "aqt.operations",
        "aqt.qt",
        "aqt.theme",
        "Ankimon",
        "Ankimon.pyobj",
        "Ankimon.dialog_boxes",
        "Ankimon.dialog_boxes.update_and_version",
        _MODULE_NAME,
        "Ankimon.pyobj.update_manager",
        "Ankimon.resources",
        "Ankimon.ankimon_items_web",
        "Ankimon.ankimon_items_web.web_theme",
        "Ankimon.services",
        "Ankimon.utils",
        "Ankimon.functions",
        "Ankimon.functions.gui_functions",
    )
    saved = {name: sys.modules.get(name) for name in module_names}
    try:
        aqt = types.ModuleType("aqt")
        aqt.mw = None
        sys.modules["aqt"] = aqt

        operations = types.ModuleType("aqt.operations")
        operations.QueryOp = object
        sys.modules["aqt.operations"] = operations

        qt = types.ModuleType("aqt.qt")
        # The prompt schedules its post-close raise on a timer the tests
        # never spin, so a no-op timer is all the stub needs.
        qt.QTimer = type(
            "QTimer", (), {"singleShot": staticmethod(lambda msec, callback: None)}
        )
        qt.Qt = types.SimpleNamespace(
            ConnectionType=types.SimpleNamespace(DirectConnection=object()),
            ContextMenuPolicy=types.SimpleNamespace(NoContextMenu=object()),
        )
        for name in (
            "QIcon",
            "QVBoxLayout",
            "QHBoxLayout",
            "QLabel",
            "QPushButton",
            "QComboBox",
            "QProgressBar",
            "QTabWidget",
            "QWidget",
            "QMessageBox",
            "QGroupBox",
            "QFrame",
            "QSizePolicy",
            "QSpacerItem",
            "QTextBrowser",
            "QCheckBox",
        ):
            setattr(qt, name, type(name, (), {}))
        # The prompt tests drive the real reject() through a fake subclass, so
        # the QDialog base needs the two dismissals it defers to.
        qt.QDialog = type(
            "QDialog",
            (),
            {"reject": lambda self: None, "accept": lambda self: None},
        )
        sys.modules["aqt.qt"] = qt

        theme = types.ModuleType("aqt.theme")
        theme.theme_manager = types.SimpleNamespace(night_mode=False)
        sys.modules["aqt.theme"] = theme

        for name, path in (
            ("Ankimon", _SRC / "Ankimon"),
            ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
            ("Ankimon.dialog_boxes", _SRC / "Ankimon" / "dialog_boxes"),
            (
                "Ankimon.dialog_boxes.update_and_version",
                _SRC / "Ankimon" / "dialog_boxes" / "update_and_version",
            ),
        ):
            package = types.ModuleType(name)
            package.__path__ = [str(path)]
            package.__package__ = name
            sys.modules[name] = package

        update_manager = types.ModuleType("Ankimon.pyobj.update_manager")
        for name in (
            "fetch_releases",
            "fetch_tags",
            "fetch_branches",
            "fetch_open_prs",
            "apply_update",
            "_download_zip_to_temp",
            "_download_branch_zip",
            "_download_pr_zip",
            "read_update_state",
            "fetch_branch_sha",
            # This tuple mirrors the module's `from ..pyobj.update_manager
            # import` list — a name added there must be added here, or this
            # module fails to import at collection time.
            "published_at_for_tag",
            "stamp_addon_mod",
            "pause_sounds_for_update",
            "resume_sounds_after_update",
            # Git-checkout helpers. The default stub returns None, so
            # is_git_clone() is falsy here and these tests keep exercising the
            # non-Git download path.
            "is_git_clone",
            "get_git_checkout_info",
            "git_checkout_source",
            "fetch_branch_relation",
        ):
            setattr(update_manager, name, lambda *args, **kwargs: None)
        sys.modules["Ankimon.pyobj.update_manager"] = update_manager

        resources = types.ModuleType("Ankimon.resources")
        resources.addon_ver = "test"
        resources.addon_dir = Path(_SRC / "Ankimon")
        resources.IS_EXPERIMENTAL_BUILD = False
        sys.modules["Ankimon.resources"] = resources

        # web_theme is pure Python, but load it through the package stub so the
        # module under test resolves it the same way production does.
        theme_spec = importlib.util.spec_from_file_location(
            "Ankimon.ankimon_items_web.web_theme",
            _SRC / "Ankimon" / "ankimon_items_web" / "web_theme.py",
        )
        web_theme = importlib.util.module_from_spec(theme_spec)
        sys.modules[theme_spec.name] = web_theme
        theme_spec.loader.exec_module(web_theme)

        # The real utils module drags half the add-on in; only the helpers
        # the module imports need standing in (restore below keeps the lazy
        # runtime imports — e.g. clear_utils_caches — on the real module).
        utils = types.ModuleType("Ankimon.utils")
        utils.read_local_file = lambda path: ""
        utils.clear_utils_caches = lambda: None
        utils.is_alive = lambda window: bool(getattr(window, "_test_alive", False))
        sys.modules["Ankimon.utils"] = utils

        services = types.ModuleType("Ankimon.services")
        services.services = types.SimpleNamespace(
            translator=None, settings=None, logger=None
        )
        sys.modules["Ankimon.services"] = services

        # The real gui_functions needs resource paths this stub lacks.
        functions = types.ModuleType("Ankimon.functions")
        functions.__path__ = [str(_SRC / "Ankimon" / "functions")]
        sys.modules["Ankimon.functions"] = functions
        gui_functions = types.ModuleType("Ankimon.functions.gui_functions")
        gui_functions.set_window_icon = lambda window: None
        sys.modules["Ankimon.functions.gui_functions"] = gui_functions

        spec = importlib.util.spec_from_file_location(
            _MODULE_NAME,
            _SRC
            / "Ankimon"
            / "dialog_boxes"
            / "update_and_version"
            / "update_and_version.py",
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


# The windows module imports real PyQt6 symbols (QObject, QUrl, ...) even
# though none of these tests build a real widget; skip where Qt is absent.
pytest.importorskip("PyQt6")

update_windows = _load_update_windows()


def _use_catalog(monkeypatch, locale="en"):
    catalog = json.loads(
        (_SRC / "Ankimon" / "lang" / f"{locale}_text.json").read_text(encoding="utf-8")
    )
    monkeypatch.setattr(
        update_windows,
        "services",
        types.SimpleNamespace(
            translator=types.SimpleNamespace(
                translate=lambda key, **kwargs: catalog[key].format(**kwargs)
            )
        ),
    )
    return catalog


class _Control:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.visible = True
        self.text = ""

    def isEnabled(self):
        return self.enabled

    def setText(self, text):
        self.text = text

    def setEnabled(self, enabled):
        self.enabled = enabled

    def setVisible(self, visible):
        self.visible = visible


class _Progress:
    def __init__(self):
        self.visible = False
        self.value = None

    def setVisible(self, visible):
        self.visible = visible

    def setValue(self, value):
        self.value = value


class _Label:
    def __init__(self):
        self.text = ""

    def setText(self, text):
        self.text = text


class _FakeQueryOp:
    last = None
    raise_on_run = False

    def __init__(self, *, parent, op, success):
        self.parent = parent
        self.op = op
        self.success = success
        self.failure_callback = None
        _FakeQueryOp.last = self

    def failure(self, callback):
        self.failure_callback = callback
        return self

    def without_collection(self):
        return self

    def run_in_background(self):
        if self.raise_on_run:
            raise RuntimeError("query submission failed")

    def fail(self, exc):
        assert self.failure_callback is not None
        self.failure_callback(exc)


class _Signal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback, *args, **kwargs):
        self.callbacks.append(callback)

    def emit(self, *args):
        for callback in self.callbacks:
            callback(*args)


class _FakeSpriteThread:
    def __init__(self, *args):
        self.progress_signal = _Signal()
        self.status_signal = _Signal()
        self.finished_signal = _Signal()
        self.finished = _Signal()
        self.started = False
        self.cancelled = False
        self.running = False

    def start(self):
        self.started = True
        self.running = True

    def cancel(self):
        self.cancelled = True

    def isRunning(self):
        return self.running


def _make_dialog():
    dialog = types.SimpleNamespace(
        progress_bar=_Progress(),
        status_label=_Label(),
        sprites_status=_Label(),
        sprites_progress=_Progress(),
        brrr_update_btn=_Control(True),
        update_latest_btn=_Control(False),
        release_btn=_Control(True),
        dev_install_btn=_Control(True),
        sprites_check_btn=_Control(True),
        sprites_update_btn=_Control(True),
        _busy_operations=set(),
        _action_button_states={},
        _closing=False,
        _close_finalized=False,
        _sprites_busy_token=None,
        sprites_thread=None,
        # Non-Git install: _run_update branches on _git_clone to choose between
        # the download and the git-checkout path, and _git_info gates the
        # fast-forward button. These fakes exercise the download path.
        _git_clone=False,
        _git_info={},
        _git_remote_sha=None,
        _git_ff_blocked=False,
    )
    dialog._action_buttons = types.MethodType(
        update_windows.UpdateDialog._action_buttons, dialog
    )
    dialog._set_action_enabled = types.MethodType(
        update_windows.UpdateDialog._set_action_enabled, dialog
    )
    dialog._begin_busy = types.MethodType(
        update_windows.UpdateDialog._begin_busy, dialog
    )
    dialog._end_busy = types.MethodType(update_windows.UpdateDialog._end_busy, dialog)
    dialog._defer_close_for_sprite_thread = types.MethodType(
        update_windows.UpdateDialog._defer_close_for_sprite_thread, dialog
    )
    return dialog, dialog._action_buttons()


def test_busy_state_disables_all_actions_and_restores_prior_state():
    dialog, buttons = _make_dialog()

    busy_token = update_windows.UpdateDialog._begin_busy(dialog)

    assert dialog.progress_bar.visible is True
    assert dialog.progress_bar.value == 0
    assert all(button.enabled is False for button in buttons)

    update_windows.UpdateDialog._end_busy(dialog, busy_token)

    assert dialog.progress_bar.visible is False
    assert [button.enabled for button in buttons] == [
        True,
        False,
        True,
        True,
        True,
        True,
    ]
    assert dialog.status_label.text == ""


def test_git_pull_button_joins_the_busy_cycle_and_restores_its_gate():
    # Git-checkout mode adds git_pull_btn. It must be disabled with the others
    # while busy and come back to the state the checkout gate chose (disabled on
    # a dirty or detached tree), because _end_busy restores from
    # _action_button_states rather than re-deriving it.
    dialog, _ = _make_dialog()
    dialog._git_clone = True
    dialog._git_info = {"branch": "main", "sha": "abc1234", "dirty": True}
    dialog._git_remote_sha = "f" * 40
    dialog._git_ff_blocked = False
    dialog.git_pull_btn = _Control(True)
    update_windows.UpdateDialog._set_action_enabled(dialog, dialog.git_pull_btn, False)
    assert dialog.git_pull_btn in dialog._action_buttons()

    busy_token = update_windows.UpdateDialog._begin_busy(dialog)
    assert dialog.git_pull_btn.enabled is False
    update_windows.UpdateDialog._end_busy(dialog, busy_token)
    assert dialog.git_pull_btn.enabled is False

    # A clean, attached checkout is allowed to pull, and that survives a cycle.
    update_windows.UpdateDialog._set_action_enabled(dialog, dialog.git_pull_btn, True)
    busy_token = update_windows.UpdateDialog._begin_busy(dialog)
    assert dialog.git_pull_btn.enabled is False
    update_windows.UpdateDialog._end_busy(dialog, busy_token)
    assert dialog.git_pull_btn.enabled is True


def test_overlapping_operations_keep_busy_and_apply_latest_button_states():
    dialog, buttons = _make_dialog()
    dialog.status_label.setText("Working...")

    first_token = update_windows.UpdateDialog._begin_busy(dialog)
    dialog.progress_bar.setValue(63)
    second_token = update_windows.UpdateDialog._begin_busy(dialog)

    assert dialog.progress_bar.value == 63
    update_windows.UpdateDialog._set_action_enabled(
        dialog, dialog.update_latest_btn, True
    )
    update_windows.UpdateDialog._set_action_enabled(dialog, dialog.release_btn, False)
    assert all(button.enabled is False for button in buttons)

    update_windows.UpdateDialog._end_busy(dialog, first_token)

    assert dialog.progress_bar.visible is True
    assert dialog.status_label.text == "Working..."
    assert all(button.enabled is False for button in buttons)

    update_windows.UpdateDialog._end_busy(dialog, second_token)

    assert dialog.progress_bar.visible is False
    assert [button.enabled for button in buttons] == [
        True,
        True,
        False,
        True,
        True,
        True,
    ]
    assert dialog.status_label.text == ""


def test_query_workflow_failures_restore_all_controls():
    original_query_op = update_windows.QueryOp
    update_windows.QueryOp = _FakeQueryOp
    try:
        for workflow in (
            update_windows.UpdateDialog._load_data,
            update_windows.UpdateDialog._load_dev_data,
        ):
            dialog, buttons = _make_dialog()
            workflow(dialog)

            assert all(button.enabled is False for button in buttons)
            _FakeQueryOp.last.fail(RuntimeError("network failed"))

            assert not dialog._busy_operations
            assert [button.enabled for button in buttons] == [
                True,
                False,
                True,
                True,
                True,
                True,
            ]
            assert "failed" in dialog.status_label.text.lower()

        _FakeQueryOp.raise_on_run = True
        for workflow in (
            update_windows.UpdateDialog._load_data,
            update_windows.UpdateDialog._load_dev_data,
        ):
            dialog, buttons = _make_dialog()
            workflow(dialog)
            assert not dialog._busy_operations
            assert any(button.enabled for button in buttons)
    finally:
        _FakeQueryOp.raise_on_run = False
        update_windows.QueryOp = original_query_op


def test_success_callback_failures_release_busy_tokens():
    original_query_op = update_windows.QueryOp
    update_windows.QueryOp = _FakeQueryOp
    dialog, buttons = _make_dialog()
    dialog._populate_brrr_ui = lambda *args: (_ for _ in ()).throw(
        RuntimeError("UI failed")
    )
    dialog._populate_ui = lambda: None
    try:
        update_windows.UpdateDialog._load_data(dialog)
        try:
            _FakeQueryOp.last.success(([], {}, None, None, []))
        except RuntimeError as exc:
            assert str(exc) == "UI failed"
        else:
            raise AssertionError("success callback should propagate the UI failure")

        assert not dialog._busy_operations
        assert any(button.enabled for button in buttons)

        dev_dialog, dev_buttons = _make_dialog()
        dev_dialog.source_combo = types.SimpleNamespace(
            currentData=lambda: (_ for _ in ()).throw(RuntimeError("UI failed"))
        )
        dev_dialog._populate_target = lambda source: None
        update_windows.UpdateDialog._load_dev_data(dev_dialog)
        try:
            _FakeQueryOp.last.success(([], [], []))
        except RuntimeError as exc:
            assert str(exc) == "UI failed"
        else:
            raise AssertionError("success callback should propagate the UI failure")

        assert not dev_dialog._busy_operations
        assert any(button.enabled for button in dev_buttons)
    finally:
        update_windows.QueryOp = original_query_op


def test_update_worker_failure_restores_controls():
    class MessageBox:
        class StandardButton:
            Yes = 1
            No = 2

        warnings = []

        @staticmethod
        def question(*args, **kwargs):
            return MessageBox.StandardButton.Yes

        @staticmethod
        def warning(*args):
            MessageBox.warnings.append(args)

        @staticmethod
        def information(*args):
            pass

    original_query_op = update_windows.QueryOp
    original_message_box = update_windows.QMessageBox
    update_windows.QueryOp = _FakeQueryOp
    update_windows.QMessageBox = MessageBox
    dialog, buttons = _make_dialog()
    try:
        update_windows.UpdateDialog._run_update(dialog, lambda **kwargs: None, "test")
        assert all(button.enabled is False for button in buttons)

        _FakeQueryOp.last.fail(RuntimeError("download crashed"))

        assert not dialog._busy_operations
        assert any(button.enabled for button in buttons)
        assert dialog.progress_bar.value == 0
        assert MessageBox.warnings

        malformed_dialog, malformed_buttons = _make_dialog()
        update_windows.UpdateDialog._run_update(
            malformed_dialog, lambda **kwargs: None, "test"
        )
        _FakeQueryOp.last.success(None)
        assert not malformed_dialog._busy_operations
        assert any(button.enabled for button in malformed_buttons)

        _FakeQueryOp.raise_on_run = True
        submission_dialog, submission_buttons = _make_dialog()
        update_windows.UpdateDialog._run_update(
            submission_dialog, lambda **kwargs: None, "test"
        )
        assert not submission_dialog._busy_operations
        assert any(button.enabled for button in submission_buttons)
    finally:
        _FakeQueryOp.raise_on_run = False
        update_windows.QueryOp = original_query_op
        update_windows.QMessageBox = original_message_box


def test_sprite_workflows_share_busy_lifecycle(tmp_path, monkeypatch):
    # The worker's cache cleanup also uses the real Pokédex paths.
    from Ankimon import resources

    monkeypatch.setattr(
        resources, "user_path_sprites", tmp_path / "ankimon-test-sprites"
    )
    original_query_op = update_windows.QueryOp
    original_mw = update_windows.mw
    saved_modules = {
        name: sys.modules.get(name)
        for name in (
            "Ankimon",
            "Ankimon.pyobj",
            "Ankimon.pyobj.sprite_updater",
        )
    }
    update_windows.QueryOp = _FakeQueryOp
    update_windows.mw = types.SimpleNamespace(
        taskman=types.SimpleNamespace(run_on_main=lambda callback: callback())
    )
    try:
        for name, path in (
            ("Ankimon", _SRC / "Ankimon"),
            ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
        ):
            package = types.ModuleType(name)
            package.__path__ = [str(path)]
            package.__package__ = name
            sys.modules[name] = package

        sprite_updater = types.ModuleType("Ankimon.pyobj.sprite_updater")
        sprite_updater.calculate_sprite_diff = lambda *args, **kwargs: None
        sprite_updater.SpriteUpdateDiffThread = _FakeSpriteThread
        sys.modules[sprite_updater.__name__] = sprite_updater

        check_dialog, check_buttons = _make_dialog()
        update_windows.UpdateDialog._check_sprites(check_dialog)
        assert all(button.enabled is False for button in check_buttons)

        _FakeQueryOp.last.fail(RuntimeError("sprite check crashed"))
        assert not check_dialog._busy_operations
        assert check_dialog.sprites_check_btn.enabled is True

        disabled_check_dialog, _buttons = _make_dialog()
        disabled_check_dialog._set_action_enabled(
            disabled_check_dialog.sprites_check_btn, False
        )
        update_windows.UpdateDialog._check_sprites(disabled_check_dialog)
        _FakeQueryOp.last.fail(RuntimeError("sprite check crashed"))
        assert disabled_check_dialog.sprites_check_btn.enabled is False

        _FakeQueryOp.raise_on_run = True
        submission_dialog, submission_buttons = _make_dialog()
        update_windows.UpdateDialog._check_sprites(submission_dialog)
        assert not submission_dialog._busy_operations
        assert any(button.enabled for button in submission_buttons)
        _FakeQueryOp.raise_on_run = False

        download_dialog, download_buttons = _make_dialog()
        download_dialog.sprites_added = []
        download_dialog.sprites_modified = []
        download_dialog.sprites_deleted = []
        download_dialog.sprites_remote_sha = "abc123"
        update_windows.UpdateDialog._start_sprites_download(download_dialog)
        assert all(button.enabled is False for button in download_buttons)
        assert download_dialog.sprites_thread.started is True

        download_dialog.sprites_thread.finished_signal.emit(False, "simulated failure")
        assert download_dialog._busy_operations
        assert all(button.enabled is False for button in download_buttons)

        download_dialog.sprites_thread.running = False
        download_dialog.sprites_thread.finished.emit()
        assert not download_dialog._busy_operations
        assert download_dialog.sprites_check_btn.enabled is True
        assert download_dialog.sprites_update_btn.enabled is True
        assert download_dialog.sprites_status.text == "Update failed: simulated failure"

        crashed_dialog, crashed_buttons = _make_dialog()
        crashed_dialog.sprites_added = []
        crashed_dialog.sprites_modified = []
        crashed_dialog.sprites_deleted = []
        crashed_dialog.sprites_remote_sha = "abc123"
        update_windows.UpdateDialog._start_sprites_download(crashed_dialog)
        assert all(button.enabled is False for button in crashed_buttons)
        crashed_thread = crashed_dialog.sprites_thread
        crashed_thread.running = False
        crashed_thread.finished.emit()
        assert not crashed_dialog._busy_operations
        assert "unexpectedly" in crashed_dialog.sprites_status.text
        crashed_thread.finished_signal.emit(False, "late result")
        assert "unexpectedly" in crashed_dialog.sprites_status.text

        replacement_dialog, replacement_buttons = _make_dialog()
        replacement_dialog.sprites_added = []
        replacement_dialog.sprites_modified = []
        replacement_dialog.sprites_deleted = []
        replacement_dialog.sprites_remote_sha = "abc123"
        update_windows.UpdateDialog._start_sprites_download(replacement_dialog)
        old_thread = replacement_dialog.sprites_thread

        update_windows.UpdateDialog._start_sprites_download(replacement_dialog)
        assert replacement_dialog.sprites_thread is old_thread
        assert len(replacement_dialog._busy_operations) == 1

        # The worker has stopped, but its queued QThread.finished callback has
        # not run yet, so a new operation can replace the stored reference.
        old_thread.running = False
        update_windows.UpdateDialog._start_sprites_download(replacement_dialog)
        replacement_thread = replacement_dialog.sprites_thread

        old_thread.progress_signal.emit(88)
        old_thread.status_signal.emit("stale status")
        old_thread.finished_signal.emit(False, "stale result")
        old_thread.finished.emit()

        assert replacement_dialog.sprites_thread is replacement_thread
        assert len(replacement_dialog._busy_operations) == 1
        assert all(button.enabled is False for button in replacement_buttons)
        assert replacement_dialog.sprites_progress.value == 0
        assert "stale status" not in replacement_dialog.sprites_status.text
        assert "stale result" not in replacement_dialog.sprites_status.text

        replacement_thread.finished_signal.emit(False, "current result")
        replacement_thread.running = False
        replacement_thread.finished.emit()
        assert replacement_dialog.sprites_thread is None
        assert not replacement_dialog._busy_operations
        assert replacement_dialog.sprites_status.text == "Update failed: current result"

        closing_dialog, closing_buttons = _make_dialog()
        closing_dialog.sprites_added = []
        closing_dialog.sprites_modified = []
        closing_dialog.sprites_deleted = []
        closing_dialog.sprites_remote_sha = "abc123"
        close_requests = []
        closing_dialog.reject = lambda: close_requests.append(True)
        update_windows.UpdateDialog._start_sprites_download(closing_dialog)
        closing_thread = closing_dialog.sprites_thread

        update_windows.UpdateDialog.reject(closing_dialog)

        assert closing_thread.cancelled is True
        assert closing_dialog._busy_operations
        assert all(button.enabled is False for button in closing_buttons)

        closing_thread.status_signal.emit("Downloading after cancellation")
        closing_thread.progress_signal.emit(99)
        assert closing_dialog.sprites_status.text == "Cancelling sprite update..."
        assert closing_dialog.sprites_progress.value == 0

        closing_thread.finished_signal.emit(False, "Update cancelled.")
        assert closing_dialog._busy_operations
        closing_thread.running = False
        closing_thread.finished.emit()

        assert not closing_dialog._busy_operations
        assert closing_dialog.sprites_thread is None
        assert close_requests == [True]
        assert closing_dialog.sprites_status.text == "Cancelling sprite update..."

        late_dialog, _buttons = _make_dialog()
        late_dialog.sprites_added = []
        late_dialog.sprites_modified = []
        late_dialog.sprites_deleted = []
        late_dialog.sprites_remote_sha = "abc123"
        late_rejects = []
        late_dialog.reject = lambda: late_rejects.append(True)
        update_windows.UpdateDialog._start_sprites_download(late_dialog)
        late_thread = late_dialog.sprites_thread
        late_dialog._closing = True
        late_dialog._close_finalized = True
        late_thread.running = False
        late_thread.finished.emit()
        assert late_rejects == []
    finally:
        _FakeQueryOp.raise_on_run = False
        update_windows.QueryOp = original_query_op
        update_windows.mw = original_mw
        for name, module in saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


@pytest.mark.parametrize("outcome", ["success", "failure", "crash", "closing"])
def test_updates_dialog_refreshes_sprite_cache(monkeypatch, tmp_path, outcome):
    """The central Updates dialog must invalidate partial sprite installations."""
    from Ankimon import resources
    from Ankimon.functions import sprite_functions as sf

    root = tmp_path / "sprites"
    (root / "front_default").mkdir(parents=True)
    (root / "front_default" / "25.png").touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    monkeypatch.setattr(
        sf.services, "logger", types.SimpleNamespace(log=lambda *args: None)
    )
    monkeypatch.setattr(resources, "user_path_sprites", root)
    worker_module = types.ModuleType("Ankimon.pyobj.sprite_updater")
    worker_module.SpriteUpdateDiffThread = _FakeSpriteThread
    monkeypatch.setitem(sys.modules, worker_module.__name__, worker_module)
    monkeypatch.setattr(
        update_windows,
        "mw",
        types.SimpleNamespace(
            taskman=types.SimpleNamespace(run_on_main=lambda fn: fn())
        ),
    )
    sf._clear_sprite_cache()
    try:
        assert sf.get_sprite_path("front", "png", 25, False, "F") == (
            f"{root}/front_default/25.png"
        )
        dialog, _buttons = _make_dialog()
        dialog.sprites_added = []
        dialog.sprites_modified = []
        dialog.sprites_deleted = []
        dialog.sprites_remote_sha = "abc123"
        dialog.reject = lambda: None
        update_windows.UpdateDialog._start_sprites_download(dialog)
        thread = dialog.sprites_thread

        preferred = root / "front_default" / "female" / "25.png"
        preferred.parent.mkdir()
        preferred.touch()
        if outcome == "closing":
            dialog._closing = True
        if outcome != "crash":
            thread.finished_signal.emit(outcome == "success", "Update finished")
        thread.running = False
        thread.finished.emit()

        # The sprite cache returns the logical web prefix (forward slashes
        # inside), which on Windows sits behind native-separator folders;
        # compare as paths so the check stays about the file, not the slashes.
        assert Path(sf.get_sprite_path("front", "png", 25, False, "F")) == preferred
    finally:
        sf._clear_sprite_cache()


def test_branch_progress_malformed_result_uses_failure_path():
    class MessageBox:
        warnings = []

        @staticmethod
        def warning(*args):
            MessageBox.warnings.append(args)

        @staticmethod
        def information(*args):
            pass

    original_query_op = update_windows.QueryOp
    original_message_box = update_windows.QMessageBox
    saved_modules = {
        name: sys.modules.get(name)
        for name in ("Ankimon", "Ankimon.pyobj", "Ankimon.pyobj.update_manager")
    }
    update_windows.QueryOp = _FakeQueryOp
    update_windows.QMessageBox = MessageBox
    try:
        for name, path in (
            ("Ankimon", _SRC / "Ankimon"),
            ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
        ):
            package = types.ModuleType(name)
            package.__path__ = [str(path)]
            package.__package__ = name
            sys.modules[name] = package

        manager = types.ModuleType("Ankimon.pyobj.update_manager")
        manager._download_branch_zip = lambda *args, **kwargs: None
        manager._download_zip_to_temp = lambda *args, **kwargs: None
        manager.apply_update = lambda *args, **kwargs: None
        manager.stamp_addon_mod = lambda *args, **kwargs: None
        sys.modules[manager.__name__] = manager

        dialog = types.SimpleNamespace(
            release=None,
            branch_name="main",
            remote_sha="abc123",
            on_progress=lambda *args: None,
            btn_close=_Control(False),
            status_label=_Label(),
            progress_bar=_Progress(),
        )
        update_windows.UpdateWindow.start_update(dialog)
        _FakeQueryOp.last.success(None)

        assert dialog.btn_close.enabled is True
        assert dialog.progress_bar.value == 0
        assert "unexpectedly" in dialog.status_label.text
        assert MessageBox.warnings
    finally:
        update_windows.QueryOp = original_query_op
        update_windows.QMessageBox = original_message_box
        for name, module in saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


# --- meta.json is stamped on the main thread, never in the worker --------------
#
# apply_update runs in a QueryOp worker and returns the date to stamp rather than
# writing it, because meta.json is Anki's file and Anki read-modify-writes it from
# the main thread. QueryOp guarantees the success callback runs there, so that is
# where the write belongs. Both tests below round-trip bg -> on_done: a tuple-arity
# mismatch between the two would otherwise surface only at runtime, as a silent
# "Update failed unexpectedly" (on_done's unpack is inside a broad except).


@pytest.fixture
def sprites_after_version(monkeypatch):
    """The part of an install that brings new sprites, and the marks it clears."""
    from unittest.mock import Mock

    updater = types.ModuleType("Ankimon.pyobj.sprite_updater")
    updater.update_sprites_with_version = Mock(return_value=None)
    updater.refresh_sprites = Mock()
    updater.marks = Mock()
    monkeypatch.setitem(sys.modules, updater.__name__, updater)
    monkeypatch.setattr(update_windows.update_notice, "set_waiting", updater.marks)
    # What the worker leaves for the main thread, to be run by the test.
    updater.main_thread = []
    window = Mock()
    window.taskman.run_on_main = updater.main_thread.append
    monkeypatch.setattr(update_windows, "mw", window)
    return updater


class _StampSpy:
    """Stands in for stamp_addon_mod, recording the timestamps it is handed.

    An empty ``calls`` list is the assertion that matters in most of these
    tests: it means no meta.json write was attempted from that phase.
    """

    def __init__(self):
        self.calls = []

    def __call__(self, timestamp):
        self.calls.append(timestamp)
        return True


def test_release_update_stamps_meta_json_from_the_success_callback():
    class MessageBox:
        class StandardButton:
            Yes = 1
            No = 2

        @staticmethod
        def question(*args, **kwargs):
            return MessageBox.StandardButton.Yes

        @staticmethod
        def warning(*args):
            pass

        @staticmethod
        def information(*args):
            pass

    original_query_op = update_windows.QueryOp
    original_message_box = update_windows.QMessageBox
    original_apply = update_windows.apply_update
    original_stamp = update_windows.stamp_addon_mod
    spy = _StampSpy()
    update_windows.QueryOp = _FakeQueryOp
    update_windows.QMessageBox = MessageBox
    update_windows.stamp_addon_mod = spy
    update_windows.apply_update = lambda *a, **k: (
        True,
        "Update applied successfully.",
        1786186950,
    )
    dialog, _buttons = _make_dialog()
    dialog._on_progress = lambda *args: None
    try:
        update_windows.UpdateDialog._run_update(
            dialog,
            lambda **kwargs: "/tmp/update.zip",
            "2.4",
            source_type="release",
            source_name="2.4",
            commit_sha="2.4",
            published_at="2026-08-08T11:02:30Z",
        )
        # Worker phase: it must not have stamped anything yet.
        result = _FakeQueryOp.last.op(None)
        assert spy.calls == []

        # Main-thread phase.
        _FakeQueryOp.last.success(result)
        assert spy.calls == [1786186950]
        assert dialog.progress_bar.value == 100
    finally:
        update_windows.QueryOp = original_query_op
        update_windows.QMessageBox = original_message_box
        update_windows.apply_update = original_apply
        update_windows.stamp_addon_mod = original_stamp


def test_release_update_does_not_stamp_when_the_install_failed():
    """The rollback guard. apply_update returns None on the rollback path, but
    the callback must refuse a stamp on any failure regardless — dating a
    restored old build as the new one would make Anki suppress the update that
    repairs it."""

    class MessageBox:
        class StandardButton:
            Yes = 1
            No = 2

        @staticmethod
        def question(*args, **kwargs):
            return MessageBox.StandardButton.Yes

        @staticmethod
        def warning(*args):
            pass

        @staticmethod
        def information(*args):
            pass

    original_query_op = update_windows.QueryOp
    original_message_box = update_windows.QMessageBox
    original_apply = update_windows.apply_update
    original_stamp = update_windows.stamp_addon_mod
    spy = _StampSpy()
    update_windows.QueryOp = _FakeQueryOp
    update_windows.QMessageBox = MessageBox
    update_windows.stamp_addon_mod = spy
    # A timestamp alongside a failure: only the success flag may authorise a write.
    update_windows.apply_update = lambda *a, **k: (
        False,
        "Update failed and was rolled back: boom",
        1786186950,
    )
    dialog, _buttons = _make_dialog()
    dialog._on_progress = lambda *args: None
    try:
        update_windows.UpdateDialog._run_update(
            dialog, lambda **kwargs: "/tmp/update.zip", "2.4", source_type="release"
        )
        _FakeQueryOp.last.success(_FakeQueryOp.last.op(None))
        assert spy.calls == []
        assert dialog.progress_bar.value == 0
    finally:
        update_windows.QueryOp = original_query_op
        update_windows.QMessageBox = original_message_box
        update_windows.apply_update = original_apply
        update_windows.stamp_addon_mod = original_stamp


def test_branch_progress_dialog_also_stamps_on_the_main_thread(sprites_after_version):
    """The second call site. It imports from update_manager locally and unpacks
    its own tuple, so it can drift out of step with the release path."""

    class MessageBox:
        @staticmethod
        def warning(*args):
            pass

        @staticmethod
        def information(*args):
            pass

    original_query_op = update_windows.QueryOp
    original_message_box = update_windows.QMessageBox
    saved_modules = {
        name: sys.modules.get(name)
        for name in ("Ankimon", "Ankimon.pyobj", "Ankimon.pyobj.update_manager")
    }
    spy = _StampSpy()
    update_windows.QueryOp = _FakeQueryOp
    update_windows.QMessageBox = MessageBox
    try:
        for name, path in (
            ("Ankimon", _SRC / "Ankimon"),
            ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
        ):
            package = types.ModuleType(name)
            package.__path__ = [str(path)]
            package.__package__ = name
            sys.modules[name] = package

        manager = types.ModuleType("Ankimon.pyobj.update_manager")
        manager._download_branch_zip = lambda *args, **kwargs: "/tmp/update.zip"
        manager._download_zip_to_temp = lambda *args, **kwargs: "/tmp/update.zip"
        manager.apply_update = lambda *a, **k: (True, "Update applied.", 1786186950)
        manager.stamp_addon_mod = spy
        sys.modules[manager.__name__] = manager

        dialog = types.SimpleNamespace(
            release=None,
            branch_name="main",
            remote_sha="abc123",
            on_progress=lambda *args: None,
            btn_close=_Control(False),
            status_label=_Label(),
            progress_bar=_Progress(),
        )
        # The sprites can take long, so the date is on its way before they start.
        waiting, before_sprites = sprites_after_version.main_thread, []
        sprites_after_version.update_sprites_with_version = lambda *_args: (
            before_sprites.append(len(waiting))
        )
        update_windows.UpdateWindow.start_update(dialog)

        result = _FakeQueryOp.last.op(None)
        assert before_sprites == [1]
        assert spy.calls == []  # worker phase writes nothing

        waiting.pop(0)()
        assert spy.calls == [1786186950]
        _FakeQueryOp.last.success(result)
        assert spy.calls == [1786186950]
        assert dialog.progress_bar.value == 100
    finally:
        update_windows.QueryOp = original_query_op
        update_windows.QMessageBox = original_message_box
        for name, module in saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def test_branch_progress_dialog_does_not_stamp_when_the_install_failed():
    """The branch path's rollback guard, which is a separate copy from the
    release path's and can drift out of step with it."""

    class MessageBox:
        @staticmethod
        def warning(*args):
            pass

        @staticmethod
        def information(*args):
            pass

    original_query_op = update_windows.QueryOp
    original_message_box = update_windows.QMessageBox
    saved_modules = {
        name: sys.modules.get(name)
        for name in ("Ankimon", "Ankimon.pyobj", "Ankimon.pyobj.update_manager")
    }
    spy = _StampSpy()
    update_windows.QueryOp = _FakeQueryOp
    update_windows.QMessageBox = MessageBox
    try:
        for name, path in (
            ("Ankimon", _SRC / "Ankimon"),
            ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
        ):
            package = types.ModuleType(name)
            package.__path__ = [str(path)]
            package.__package__ = name
            sys.modules[name] = package

        manager = types.ModuleType("Ankimon.pyobj.update_manager")
        manager._download_branch_zip = lambda *args, **kwargs: "/tmp/update.zip"
        manager._download_zip_to_temp = lambda *args, **kwargs: "/tmp/update.zip"
        # A timestamp alongside a failure: only the success flag may authorise a
        # write. Dating a rolled-back build as the new one would make Anki read
        # the restored old code as current and suppress the update that fixes it.
        manager.apply_update = lambda *a, **k: (
            False,
            "Update failed and was rolled back: boom",
            1786186950,
        )
        manager.stamp_addon_mod = spy
        sys.modules[manager.__name__] = manager

        dialog = types.SimpleNamespace(
            release=None,
            branch_name="main",
            remote_sha="abc123",
            on_progress=lambda *args: None,
            btn_close=_Control(False),
            status_label=_Label(),
            progress_bar=_Progress(),
        )
        update_windows.UpdateWindow.start_update(dialog)
        _FakeQueryOp.last.success(_FakeQueryOp.last.op(None))

        assert spy.calls == []
        assert dialog.progress_bar.value == 0
    finally:
        update_windows.QueryOp = original_query_op
        update_windows.QMessageBox = original_message_box
        for name, module in saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def _release_note_links(markdown):
    from html.parser import HTMLParser

    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.targets = []
            self.text = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                href = dict(attrs).get("href")
                if href is not None:  # an unsafe link keeps no href at all
                    self.targets.append(href)

        def handle_data(self, data):
            self.text.append(data)

    parser = Links()
    parser.feed(update_windows.release_notes_to_html(markdown))
    return parser.targets, "".join(parser.text)


def test_release_notes_preserve_query_and_literal_entity_urls():
    for url in (
        "https://example.org/notes?version=2.0&channel=stable",
        "https://example.org/notes?literal=&amp;value",
        "https://example.org/search?q=\"pokemon\"&kind='fire'",
    ):
        for markdown in (url, f"[Release details]({url})"):
            targets, _ = _release_note_links(markdown)
            # The &amp; entity names the same address once the browser reads
            # the attribute back, so the target is that URL, decoded.
            assert targets == [url.replace("&amp;", "&")]


def test_release_notes_do_not_format_urls_as_markdown():
    for url in (
        "https://example.org/search?q=*pokemon*",
        "https://example.org/search?q=**pokemon**",
        "https://example.org/search?q=~~pokemon~~",
    ):
        for prefix in ("", "# ", "## ", "### ", "- "):
            for markdown in (url, f"[**Search**]({url})"):
                targets, text = _release_note_links(prefix + markdown)
                assert targets == [url]
                assert (url if markdown == url else "Search") in text


def test_release_notes_keep_link_label_and_surrounding_formatting():
    url = "https://example.org/notes?a=1&b=2"
    html = update_windows.release_notes_to_html(f"**See [*notes*]({url}) now**")
    assert html.startswith("<p><strong>See ")
    assert html.endswith("now</strong></p>")
    assert "<em>notes</em>" in html
    assert _release_note_links(f"[A & B]({url})") == ([url], "A & B")


def test_release_notes_keep_html_escaped_and_unsafe_links_inert():
    html = update_windows.release_notes_to_html(
        "<script>alert</script> [unsafe](javascript:alert) "
        '[safe](https://example.org/?q="onmouseover"&value=<b>)'
    )
    assert "<script>" not in html
    targets, _ = _release_note_links(
        '[unsafe](javascript:alert) [safe](https://example.org/?q="onmouseover"&value=<b>)'
    )
    # The unsafe link keeps no href at all; only the safe one remains, with
    # its angle brackets percent-encoded (the same address once decoded).
    assert targets == ['https://example.org/?q="onmouseover"&value=%3Cb%3E']


def test_release_notes_link_github_shortcuts_and_cut_the_download_line():
    targets, text = _release_note_links(
        "## What's Changed\n"
        "- feat(pc): evolve #1512 by @scotej\n"
        "**Full Changelog**: https://github.com/h0tp-ftw/ankimon/compare/2.9.0...2.9.1-E\n"
        "\n"
        "**Download**: https://github.com/h0tp-ftw/ankimon/releases/download/x.ankiaddon"
    )
    assert "https://github.com/h0tp-ftw/ankimon/issues/1512" in targets
    assert "https://github.com/scotej" in targets
    assert "https://github.com/h0tp-ftw/ankimon/compare/2.9.0...2.9.1-E" in targets
    assert "Download" not in text


@pytest.mark.parametrize("action", ["update", "later", "close"])
@pytest.mark.parametrize("checked", [False, True])
@pytest.mark.parametrize("locale", ["en", "de"])
def test_release_prompt_snoozes_only_when_dismissed(
    monkeypatch, action, checked, locale
):
    """A checked snooze must not suppress the next release after Update Now."""
    from unittest.mock import Mock

    windows = []
    catalog = _use_catalog(monkeypatch, locale)
    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: True)
    monkeypatch.setattr(update_windows, "_PROMPT_WINDOW", None)

    real = update_windows.UpdateWindow

    class FakeWindow(real):
        def __init__(
            self,
            branch_name,
            remote_sha,
            parent=None,
            release=None,
            commits=None,
            channel=None,
            notes_html="",
        ):
            # The flow state the real __init__ sets, without the Qt/web host:
            # enough for _prompt_payload, the snooze persistence and reject().
            self.branch_name = branch_name
            self.remote_sha = remote_sha
            self.release = release
            self.commits = commits
            self.channel = channel
            self._kind = "release" if release else "branch"
            self._notes_html = notes_html
            self._update_succeeded = False
            self._update_started = False
            self._snooze_checked = checked
            self._notice_requested = False
            self.payload = self._prompt_payload()
            self.status_label = _Label()
            windows.append(self)

        def _send(self, _callback, _payload):
            pass

        def setWindowTitle(self, _title):
            pass

        def exec(self):
            if action == "update":
                self._on_update_now()
            else:
                if action == "later":
                    self._notice_requested = True
                self.reject()

    start_update = Mock()
    monkeypatch.setattr(real, "start_update", start_update)
    monkeypatch.setattr(update_windows, "UpdateWindow", FakeWindow)

    manager = types.ModuleType("Ankimon.pyobj.update_manager")
    manager.set_update_skip_until = Mock()
    messages = Mock()
    monkeypatch.setitem(sys.modules, manager.__name__, manager)
    monkeypatch.setattr(update_windows, "QMessageBox", messages)

    release = {"name": "2.4-E", "zipball_url": "https://example.org/archive.zip"}
    install = Mock()
    monkeypatch.setattr(update_windows, "_install_in_update_manager", install)
    update_windows.show_release_update_prompt("Experimental", release)

    assert len(windows) == 1
    payload = windows[0].payload
    assert catalog["release_data_preserved"] == payload["intro_html"]
    assert catalog["release_snooze_week"] == payload["snooze_label"]
    assert catalog["release_update_now"] == payload["update_label"]
    assert catalog["release_later"] == payload["later_label"]
    assert catalog["release_channel_experimental"] in payload["title_html"]

    # Update Now hands the install to the Update Manager; the snooze persisted
    # only when the prompt was dismissed without updating.
    assert manager.set_update_skip_until.call_count == (checked and action != "update")
    if checked and action != "update":
        import time

        skip_until = manager.set_update_skip_until.call_args.args[0]
        assert abs(skip_until - (time.time() + 604800)) < 5
    assert install.call_count == (action == "update")
    if action == "update":
        assert install.call_args.args[:4] == ("release", "2.4-E", "2.4-E", release)
        assert install.call_args.args[4] == windows[0]._start_in_window
    assert messages.information.call_count == (action == "later")


@pytest.mark.parametrize("opens", [True, False])
def test_update_now_installs_in_the_update_manager(monkeypatch, opens):
    """Every update has the same screen. The prompt's own window runs the
    download only when that screen can't open, because this update may be
    what repairs it."""
    from unittest.mock import Mock

    menu = types.ModuleType("Ankimon.menu_buttons")
    menu._open_shell = Mock(side_effect=None if opens else RuntimeError("no web view"))
    monkeypatch.setitem(sys.modules, menu.__name__, menu)
    monkeypatch.setattr(sys.modules["Ankimon"], "menu_buttons", menu, raising=False)
    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: True)
    monkeypatch.setattr(update_windows, "_PROMPT_WINDOW", None)

    real = update_windows.UpdateWindow
    windows = []
    fallbacks = []

    class FakeWindow(real):
        def __init__(
            self,
            branch_name,
            remote_sha,
            parent=None,
            release=None,
            commits=None,
            channel=None,
            notes_html="",
        ):
            self.branch_name = branch_name
            self.remote_sha = remote_sha
            self.release = release
            self.commits = commits
            self._kind = "release" if release else "branch"
            self._update_started = False
            windows.append(self)

        def _start_in_window(self):
            # Patched on the class below for the opens=False path; replaced
            # here too so the handed-back closure is observable either way.
            fallbacks.append(self)

        def exec(self):
            pass

        def accept(self):
            pass

    monkeypatch.setattr(real, "_start_in_window", FakeWindow._start_in_window)
    monkeypatch.setattr(update_windows, "UpdateWindow", FakeWindow)

    update_windows.show_branch_update_prompt("main", "b" * 40, [])
    windows[0]._on_update_now()

    menu._open_shell.assert_called_once_with("update_manager")
    start = menu._open_shell.return_value.update_bridge.install_from_prompt
    if opens:
        assert start.call_args.args[:3] == ("branch", "main", None)
        # The handoff closed the prompt; the fallback never ran.
        assert fallbacks == []
        assert windows[0]._update_started
    else:
        start.assert_not_called()
        # The screen can't open: the window runs the download itself.
        assert fallbacks == [windows[0]]


def test_release_prompt_rejects_incomplete_release(monkeypatch):
    """Malformed release data shows a warning before creating a window."""
    from unittest.mock import Mock

    messages = Mock()
    window = Mock()
    catalog = _use_catalog(monkeypatch, "de")
    monkeypatch.setattr(update_windows, "QMessageBox", messages)
    monkeypatch.setattr(update_windows, "UpdateWindow", window)

    update_windows.show_release_update_prompt("Stable", {"name": "2.4-E"})

    messages.warning.assert_called_once()
    assert messages.warning.call_args.args[1:] == (
        catalog["release_invalid_title"],
        catalog["release_invalid_body"],
    )
    window.assert_not_called()


def test_release_prompt_keys_and_placeholders_exist_in_every_catalog():
    lang_dir = _SRC / "Ankimon" / "lang"
    english = json.loads((lang_dir / "en_text.json").read_text(encoding="utf-8"))
    prompt_keys = {key for key in english if key.startswith("release_")}
    reviewed_keys = prompt_keys | {
        "ankimon_update_button",
        "nature_chart_button",
        "effect_item_consumed",
        "weather_rain_still",
    }
    formatter = string.Formatter()

    def fields(template):
        return {field for _, field, _, _ in formatter.parse(template) if field}

    for path in lang_dir.glob("*_text.json"):
        catalog = json.loads(path.read_text(encoding="utf-8"))
        for key in reviewed_keys:
            assert key in catalog, (path.name, key)
            assert fields(catalog[key]) == fields(english[key]), (path.name, key)


# --- the prompt payload and the release-notes windows --------------------------
#
# The windows are web pages now, so the labels a player reads travel through
# the payload the window pushes at load time. These tests pin what that
# payload carries, and that the two release-notes windows only build the web
# window when they are actually shown.


def test_release_prompt_formats_notes_with_the_markdown_renderer(monkeypatch):
    """The prompt's notes keep the same renderer and link handling as before."""
    from unittest.mock import Mock

    windows = []
    _use_catalog(monkeypatch, "en")
    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: True)
    monkeypatch.setattr(update_windows, "_PROMPT_WINDOW", None)

    real = update_windows.UpdateWindow

    class FakeWindow(real):
        def __init__(
            self,
            branch_name,
            remote_sha,
            parent=None,
            release=None,
            commits=None,
            channel=None,
            notes_html="",
        ):
            self.release = release
            self.channel = channel
            self._kind = "release" if release else "branch"
            self._notes_html = notes_html
            self._snooze_checked = False
            self._notice_requested = False
            windows.append(self)

        def exec(self):
            pass

    monkeypatch.setattr(update_windows, "UpdateWindow", FakeWindow)
    monkeypatch.setattr(update_windows, "QMessageBox", Mock())

    release = {
        "name": "2.4",
        "zipball_url": "https://example.org/archive.zip",
        "body": "See [the notes](https://example.org/a?b=1&c=2) and https://example.org/x.",
    }
    update_windows.show_release_update_prompt("Stable", release)

    notes = windows[0]._notes_html
    # The same renderer as the version notes: real paragraphs, both the
    # markdown link and the plain URL clickable.
    assert "See <a" in notes
    # The URL is escaped in the attribute (browsers read it back unescaped).
    assert 'href="https://example.org/a?b=1&amp;c=2"' in notes
    # The plain URL became a second, separate link.
    assert notes.count("<a ") == 2


def test_branch_prompt_payload_escapes_the_branch_and_lists_commits():
    window = object.__new__(update_windows.UpdateWindow)
    window.branch_name = "release/<b>&main"
    window.remote_sha = "abc123def4567890"
    window.commits = [{"sha": "a" * 40, "message": "fix: nickname bug"}]
    window.release = None
    window.channel = None
    window._kind = "branch"
    window._notes_html = ""

    payload = update_windows.UpdateWindow._prompt_payload(window)

    assert payload["title_html"] == "Update Available for release/&lt;b&gt;&amp;main"
    assert "<code>abc123d</code>" in payload["intro_html"]
    assert (
        "Your Pokemon database, team, and settings will be preserved."
        in payload["intro_html"]
    )
    assert payload["commits_heading"] == "What's New:"
    assert payload["commits"] == window.commits
    assert payload["snooze_label"] == "Don't notify me for 1 week"
    assert payload["update_label"] == "Update Now"


def test_bridge_only_opens_https_links(monkeypatch):
    from unittest.mock import Mock

    opened = Mock(return_value=True)
    monkeypatch.setattr(update_windows.QDesktopServices, "openUrl", opened)
    bridge = update_windows.UpdateAndVersionBridge(object())

    assert bridge.openExternalLink("javascript:alert(1)") is False
    assert bridge.openExternalLink("http://example.org/insecure") is False
    assert bridge.openExternalLink("https://example.org/release") is True
    opened.assert_called_once()


def test_version_dialog_defers_reading_updateinfos():
    """Construction must not read/convert updateinfos.md (the file is only
    written at runtime by changelog.py; eager markdown(None) used to crash)."""
    dialog = update_windows.Version_Dialog()
    assert dialog.loaded is False
    assert dialog.notes_html == ""


def test_version_dialog_retries_until_updateinfos_has_notes(monkeypatch):
    """An empty updateinfos.md shows the version placeholder and retries."""
    shown = []

    class FakeNotesWindow:
        def __init__(self, title, html_content):
            self.title = title
            self.html = html_content

        def exec(self):
            shown.append(self)

        def deleteLater(self):
            pass

    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: True)
    monkeypatch.setattr(update_windows, "UpdateNotesWindow", FakeNotesWindow)
    monkeypatch.setattr(update_windows, "read_local_file", lambda path: "")

    dialog = update_windows.Version_Dialog()
    dialog.open()

    assert dialog.loaded is False
    assert shown[-1].title == f"Ankimon {update_windows.addon_ver}"
    assert shown[-1].html == f"<p>Ankimon {update_windows.addon_ver}</p>"

    monkeypatch.setattr(update_windows, "read_local_file", lambda path: "# Notes")
    dialog.open()

    assert dialog.loaded is True
    assert shown[-1].html == "<h1>Notes</h1>"


def test_notification_window_builds_the_web_window_only_when_shown(monkeypatch):
    shown = []
    deleted = []

    class FakeNotesWindow:
        def __init__(self, title, html_content):
            shown.append((title, html_content))

        def exec(self):
            pass

        def deleteLater(self):
            deleted.append(True)

    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: True)
    monkeypatch.setattr(update_windows, "UpdateNotesWindow", FakeNotesWindow)

    window = update_windows.UpdateNotificationWindow("<b>hi</b>")
    assert shown == []

    window.exec()
    assert shown == [("Ankimon Notifications", "<b>hi</b>")]
    assert deleted == [True]  # A per-call window is released after its exec.

    # open() is the changelog-compatible alias, and is_markdown converts.
    window = update_windows.UpdateNotificationWindow("# x", is_markdown=True)
    window.open()
    assert shown[-1] == ("Ankimon Notifications", "<h1>x</h1>")


def test_notes_without_webengine_fall_back_to_inert_plain_text(monkeypatch):
    """A process that cannot render web content still delivers the notes,
    through the plain dialog the web windows replaced."""
    shown = []

    class FakePlainWindow:
        def __init__(self, title, html_content):
            shown.append((title, html_content))

        def exec(self):
            pass

        def deleteLater(self):
            pass

    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: False)
    monkeypatch.setattr(update_windows, "_PlainTextNotesWindow", FakePlainWindow)

    update_windows.UpdateNotificationWindow(
        "<p>notes</p><script>alert(1)</script>", is_markdown=False
    ).exec()

    # Delivered without the script, through the plain window.
    assert shown == [("Ankimon Notifications", "<p>notes</p>")]


def test_sanitizer_keeps_links_and_structure_but_drops_everything_executable():
    dirty = (
        '<h2>Title</h2><p onclick="pwn()">text &amp; more</p>'
        '<a href="https://example.org/a" onmouseover="pwn()">a link</a>'
        '<a href="javascript:pwn()" href="/relative">bad</a>'
        "<script>alert(1)</script><img src=x onerror=pwn()>"
        "<b>bold <i>inside</i></b>"
    )
    clean = update_windows._sanitize_notes_html(dirty)

    assert "<h2>Title</h2>" in clean
    assert "text &amp; more" in clean
    assert '<a href="https://example.org/a">a link</a>' in clean
    assert "<b>bold <i>inside</i></b>" in clean
    assert "script" not in clean.replace("</script>", "")
    assert "onmouseover" not in clean and "onclick" not in clean
    assert "<img" not in clean and "javascript:" not in clean
    assert 'href="/relative"' not in clean
    assert clean.count("<a>") == 1  # The unsafe link keeps its text, loses its href.


def test_prompt_window_is_reused_across_popups(monkeypatch):
    """One window serves every pop-up: built once, re-set for the next."""
    from unittest.mock import Mock

    catalog = _use_catalog(monkeypatch, "en")
    monkeypatch.setattr(update_windows, "_webengine_ready", lambda: True)

    built = []

    real = update_windows.UpdateWindow

    class FakeWindow(real):
        _test_alive = True

        def __init__(
            self,
            branch_name,
            remote_sha,
            parent=None,
            release=None,
            commits=None,
            channel=None,
            notes_html="",
        ):
            built.append(self)
            self.release = release
            self.channel = channel
            self.commits = commits
            self._kind = "release" if release else "branch"
            self._notes_html = notes_html
            self._snooze_checked = False
            self._notice_requested = False
            self._update_started = False

        def _setup_prompt(
            self,
            branch_name,
            remote_sha,
            release=None,
            commits=None,
            channel=None,
            notes_html="",
        ):
            # The reuse path; the constructor path sets the same fields.
            self.release = release
            self.channel = channel
            self.commits = commits
            self._kind = "release" if release else "branch"
            self._notes_html = notes_html
            self._snooze_checked = False
            self._notice_requested = False
            self._update_started = False
            self.reused = True

        def exec(self):
            pass

    monkeypatch.setattr(update_windows, "UpdateWindow", FakeWindow)
    monkeypatch.setattr(update_windows, "_PROMPT_WINDOW", None)
    monkeypatch.setattr(update_windows, "QMessageBox", Mock())

    first = {"name": "2.4", "zipball_url": "x"}
    window = update_windows._prompt_window("2.4", "2.4", first, None, "stable", "")
    assert built == [window] and getattr(window, "reused", False) is False

    second = {"name": "2.5", "zipball_url": "x"}
    window = update_windows._prompt_window("2.5", "2.5", second, None, "stable", "")
    assert built == built[:1] and window.reused is True
    assert window.release is second and window._notes_html == ""

    # A dead cached window is rebuilt, not handed out.
    update_windows._PROMPT_WINDOW._test_alive = False
    window = update_windows._prompt_window("2.6", "2.6", None, [], None, "")
    assert built == built[:1] + [window] and window.release is None


def test_branch_completion_action_matches_outcome(monkeypatch):
    """Failures dismiss the dialog; success explicitly offers to close Anki."""
    from unittest.mock import Mock

    manager = types.ModuleType("Ankimon.pyobj.update_manager")
    manager._download_branch_zip = Mock(return_value="archive.zip")
    manager._download_zip_to_temp = Mock(return_value="archive.zip")
    manager.apply_update = Mock(return_value=(True, "Installed", None))
    manager.stamp_addon_mod = Mock()
    monkeypatch.setitem(sys.modules, manager.__name__, manager)
    monkeypatch.setattr(update_windows, "QueryOp", _FakeQueryOp)
    monkeypatch.setattr(update_windows, "QMessageBox", Mock())
    main_window = Mock()
    monkeypatch.setattr(update_windows, "mw", main_window)

    for outcome in (
        "success",
        "download",
        "install",
        "worker",
        "malformed",
        "submission",
    ):
        for release in (None, {"name": "2.1", "zipball_url": "test"}):
            main_window.reset_mock()
            dialog = types.SimpleNamespace(
                release=release,
                branch_name="main",
                remote_sha="abc123",
                on_progress=lambda *args: None,
                btn_close=_Control(False),
                status_label=_Label(),
                progress_bar=_Progress(),
                _update_succeeded=False,
                accept=Mock(),
            )
            manager._download_branch_zip.return_value = (
                None if outcome == "download" else "archive.zip"
            )
            manager._download_zip_to_temp.return_value = (
                manager._download_branch_zip.return_value
            )
            manager.apply_update.return_value = (
                outcome != "install",
                "Install result",
                None,
            )
            with monkeypatch.context() as context:
                context.setattr(_FakeQueryOp, "raise_on_run", outcome == "submission")
                update_windows.UpdateWindow.start_update(dialog)
            op = _FakeQueryOp.last
            if outcome == "worker":
                op.fail(RuntimeError("download crashed"))
            elif outcome == "malformed":
                op.success(None)
            elif outcome != "submission":
                op.success(op.op(None))

            assert dialog.btn_close.enabled
            succeeded = outcome == "success"
            assert dialog.btn_close.text == ("Close Anki" if succeeded else "Close")
            assert dialog.progress_bar.value == (100 if succeeded else 0)
            if succeeded:
                assert "reopen" in dialog.status_label.text
            update_windows.UpdateWindow._on_close_clicked(dialog)
            dialog.accept.assert_called_once_with()
            assert main_window.close.call_count == int(succeeded)


# --- sounds are closed for the whole update -----------------------------------
#
# Windows refuses to delete a file that is still open, and the sound player keeps
# the last effect it played open. One hit sound therefore made the updater fail
# on that file and roll back. Both dialogs close the player on the GUI thread
# before their worker starts and let sounds play again however the update ends.


class _RecordingQueryOp(_FakeQueryOp):
    calls = None

    def run_in_background(self):
        self.calls.append("start")
        super().run_in_background()


def _record_sound_calls(monkeypatch, outcome):
    calls = []
    monkeypatch.setattr(_RecordingQueryOp, "calls", calls)
    monkeypatch.setattr(_FakeQueryOp, "raise_on_run", outcome == "not started")
    monkeypatch.setattr(update_windows, "QueryOp", _RecordingQueryOp)
    monkeypatch.setattr(
        update_windows, "pause_sounds_for_update", lambda: calls.append("pause")
    )
    monkeypatch.setattr(
        update_windows, "resume_sounds_after_update", lambda: calls.append("resume")
    )
    return calls


def _confirming_message_box(monkeypatch, answer):
    from unittest.mock import Mock

    message_box = Mock()
    message_box.StandardButton = types.SimpleNamespace(Yes=1, No=2)
    message_box.question.return_value = getattr(message_box.StandardButton, answer)
    monkeypatch.setattr(update_windows, "QMessageBox", message_box)


def _finish(outcome, results):
    op = _FakeQueryOp.last
    if outcome == "crashed":
        op.fail(RuntimeError("download crashed"))
    elif outcome != "not started":
        op.success(results[outcome])


_UPDATE_OUTCOMES = ["installed", "rolled back", "crashed", "malformed", "not started"]


@pytest.mark.parametrize("outcome", _UPDATE_OUTCOMES)
def test_update_dialog_closes_sounds_for_the_whole_update(monkeypatch, outcome):
    calls = _record_sound_calls(monkeypatch, outcome)
    _confirming_message_box(monkeypatch, "Yes")
    dialog, _buttons = _make_dialog()

    update_windows.UpdateDialog._run_update(dialog, lambda **kwargs: None, "test")

    # The file is closed before the worker can reach the removal step.
    assert calls[:2] == ["pause", "start"]
    if outcome != "not started":
        assert calls == ["pause", "start"]
    _finish(
        outcome,
        {
            "installed": (True, "Installed", [], None),
            "rolled back": (False, "Restored", [], None),
            "malformed": None,
        },
    )
    assert calls[2:] and set(calls[2:]) == {"resume"}


def test_update_dialog_leaves_sounds_alone_when_the_update_is_declined(monkeypatch):
    calls = _record_sound_calls(monkeypatch, "declined")
    _confirming_message_box(monkeypatch, "No")
    dialog, _buttons = _make_dialog()

    update_windows.UpdateDialog._run_update(dialog, lambda **kwargs: None, "test")

    assert calls == []


@pytest.mark.parametrize("outcome", _UPDATE_OUTCOMES)
def test_branch_update_closes_sounds_for_the_whole_update(monkeypatch, outcome):
    from unittest.mock import Mock

    calls = _record_sound_calls(monkeypatch, outcome)
    manager = types.ModuleType("Ankimon.pyobj.update_manager")
    manager._download_branch_zip = Mock(return_value="archive.zip")
    manager._download_zip_to_temp = Mock(return_value="archive.zip")
    manager.apply_update = Mock()
    manager.stamp_addon_mod = Mock()
    monkeypatch.setitem(sys.modules, manager.__name__, manager)
    monkeypatch.setattr(update_windows, "QMessageBox", Mock())
    monkeypatch.setattr(update_windows, "mw", Mock())
    dialog = types.SimpleNamespace(
        release=None,
        branch_name="main",
        remote_sha="abc123",
        on_progress=lambda *args: None,
        btn_close=_Control(False),
        status_label=_Label(),
        progress_bar=_Progress(),
        _update_succeeded=False,
    )

    update_windows.UpdateWindow.start_update(dialog)

    assert calls[:2] == ["pause", "start"]
    if outcome != "not started":
        assert calls == ["pause", "start"]
    _finish(
        outcome,
        {
            "installed": (True, "Installed", None),
            "rolled back": (False, "Restored", None),
            "malformed": None,
        },
    )
    assert calls[2:] and set(calls[2:]) == {"resume"}


@pytest.mark.parametrize(
    "installed, sprites, cleared",
    [
        (True, True, ["version", "sprites"]),
        (True, None, ["version", "sprites"]),
        (True, False, ["version"]),
        (False, None, []),
    ],
)
def test_prompted_update_brings_new_sprites(
    monkeypatch, sprites_after_version, installed, sprites, cleared
):
    """Only after the version is in, and a failure leaves the sprites marked."""
    from unittest.mock import Mock

    manager = types.ModuleType("Ankimon.pyobj.update_manager")
    manager._download_branch_zip = Mock(return_value="archive.zip")
    manager._download_zip_to_temp = Mock()
    manager.apply_update = Mock(return_value=(installed, "Result", None))
    manager.stamp_addon_mod = Mock()
    monkeypatch.setitem(sys.modules, manager.__name__, manager)
    monkeypatch.setattr(update_windows, "QueryOp", _FakeQueryOp)
    monkeypatch.setattr(update_windows, "QMessageBox", Mock())
    window = Mock()
    window.taskman.run_on_main = lambda callback: callback()
    monkeypatch.setattr(update_windows, "mw", window)
    dialog = types.SimpleNamespace(
        release=None,
        branch_name="main",
        remote_sha="abc123",
        on_progress=lambda *args: None,
        btn_close=_Control(False),
        status_label=_Label(),
        progress_bar=_Progress(),
    )
    bars = []

    def update(progress, status):
        for percent in (0, 50, 100):
            progress(percent)
            bars.append(dialog.progress_bar.value)
        status("Updating sprites (1/2)")
        assert dialog.status_label.text == "Updating sprites (1/2)"
        return sprites

    sprites_after_version.update_sprites_with_version = update
    update_windows.UpdateWindow.start_update(dialog)
    _FakeQueryOp.last.success(_FakeQueryOp.last.op(None))

    assert bars == ([90, 95, 100] if installed else [])
    assert [call.args[0] for call in sprites_after_version.marks.mock_calls] == cleared
    assert sprites_after_version.refresh_sprites.called is (sprites is not None)
    assert ("could not be updated" in dialog.status_label.text) is (sprites is False)


@pytest.mark.parametrize("paused", [True, False])
def test_pausing_from_the_prompt_takes_the_mark_away(monkeypatch, paused):
    from unittest.mock import Mock

    manager = types.ModuleType("Ankimon.pyobj.update_manager")
    manager.set_update_skip_until = Mock()
    monkeypatch.setitem(sys.modules, manager.__name__, manager)
    monkeypatch.setattr(update_windows, "QMessageBox", Mock())
    marks = Mock()
    monkeypatch.setattr(update_windows.update_notice, "set_waiting", marks)
    window = object.__new__(update_windows.UpdateWindow)
    window._snooze_checked = paused
    update_windows.UpdateWindow._persist_prompt_snooze(window)
    assert manager.set_update_skip_until.called is paused
    assert marks.call_args_list == ([(("version", False),)] if paused else [])
