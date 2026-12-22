"""The suite's own guarantee: files and tests cannot see each other's state."""

import gc
import importlib
import json
import os
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from module_isolation import ModuleWorlds, _in_repository, preserve_state


@pytest.fixture
def worlds(tmp_path):
    """A second set of worlds, with this file's own state put back afterwards."""
    modules, environ = dict(sys.modules), dict(os.environ)
    path, meta_path = list(sys.path), list(sys.meta_path)
    # A session starts before any of the add-on has been imported.
    for name in [n for n in modules if n.startswith("Ankimon.")]:
        del sys.modules[name]
    try:
        yield ModuleWorlds(tmp_path)
    finally:
        sys.modules.clear()
        sys.modules.update(modules)
        os.environ.clear()
        os.environ.update(environ)
        sys.path[:] = path
        sys.meta_path[:] = meta_path


def test_stand_ins_stay_with_the_file_that_installed_them(worlds):
    worlds.enter("a")
    fake_aqt, fake_markdown = MagicMock(), types.ModuleType("markdown")
    sys.modules["aqt"] = fake_aqt
    sys.modules["markdown"] = fake_markdown
    sys.modules["PyQt6.QtCore"] = MagicMock()

    worlds.enter("b")
    assert sys.modules.get("aqt") is not fake_aqt
    assert sys.modules.get("markdown") is not fake_markdown
    assert not isinstance(sys.modules.get("PyQt6.QtCore"), MagicMock)

    worlds.enter("a")
    assert sys.modules["aqt"] is fake_aqt
    assert sys.modules["markdown"] is fake_markdown


def test_each_file_imports_its_own_copy_of_the_addon(worlds):
    worlds.enter("a")
    from Ankimon.services import services as first

    first.db = "file a"
    worlds.enter("b")
    from Ankimon.services import services as second

    assert second is not first
    assert second.db is None
    worlds.enter("a")
    assert sys.modules["Ankimon.services"].services is first


def test_a_removed_or_replaced_library_comes_back(worlds):
    worlds.enter("a")
    sys.modules["json"] = MagicMock()
    del sys.modules["types"]
    worlds.enter("b")
    assert sys.modules["json"] is json
    assert sys.modules["types"] is types


def test_environment_and_import_path_are_per_file(worlds):
    worlds.enter("a")
    os.environ["ANKIMON_ISOLATION_PROBE"] = "a"
    sys.path.insert(0, "/file-a")
    user_dir = os.environ["ANKIMON_USER_PATH"]

    worlds.enter("b")
    assert "ANKIMON_ISOLATION_PROBE" not in os.environ
    assert "/file-a" not in sys.path
    assert os.environ["ANKIMON_USER_PATH"] != user_dir

    worlds.enter("a")
    assert os.environ["ANKIMON_ISOLATION_PROBE"] == "a"
    assert sys.path[0] == "/file-a"
    assert os.environ["ANKIMON_USER_PATH"] == user_dir


def test_a_test_cannot_leave_state_for_the_next_one(tmp_path):
    from Ankimon.services import services

    before = sys.modules.get("aqt")
    cwd = os.getcwd()
    with preserve_state():
        sys.modules["aqt"] = MagicMock()
        sys.modules["Ankimon.pyobj.not_real"] = MagicMock()
        sys.modules["Ankimon.pyobj"].leftover = True
        services.db = "leftover"
        os.environ["ANKIMON_ISOLATION_PROBE"] = "1"
        os.environ["PYTEST_ISOLATION_PROBE"] = "1"
        sys.modules["json"] = MagicMock()
        del sys.modules["types"]
        os.chdir(tmp_path)
    assert sys.modules["json"] is json
    assert sys.modules["types"] is types
    assert "PYTEST_ISOLATION_PROBE" not in os.environ
    assert sys.modules.get("aqt") is before
    assert "Ankimon.pyobj.not_real" not in sys.modules
    assert not hasattr(sys.modules["Ankimon.pyobj"], "leftover")
    assert services.db is None
    assert "ANKIMON_ISOLATION_PROBE" not in os.environ
    assert os.getcwd() == cwd


def test_a_module_imported_by_one_test_is_new_in_the_next():
    """In every package of the add-on, not only the ones stubbed for all files."""
    import Ankimon.poke_engine  # noqa: F401

    name = "Ankimon.poke_engine.instruction_generator"
    assert name not in sys.modules
    seen = []
    for _ in range(2):
        with preserve_state():
            from Ankimon.poke_engine import instruction_generator

            assert instruction_generator is importlib.import_module(name)
            seen.append(instruction_generator)
    assert seen[0] is not seen[1]


def test_a_helper_file_goes_with_the_addon_module_it_uses():
    name = "test_save_transfer"
    assert name not in sys.modules
    for _ in range(2):
        with preserve_state():
            helper = importlib.import_module(name)
            assert helper.st is importlib.import_module(helper.st.__name__)
    assert name not in sys.modules


def test_a_checkout_opened_through_a_symlink_is_still_this_repository(tmp_path):
    link = tmp_path / "link"
    try:
        link.symlink_to(Path(__file__).parent, target_is_directory=True)
    except OSError:
        pytest.skip("this account cannot make symlinks")
    module = types.ModuleType("test_a")
    module.__file__ = str(link / "test_a.py")
    assert _in_repository(module)


def test_the_save_folder_has_no_symlink_in_its_path():
    """macOS keeps its temp folder behind one, and the add-on compares real paths."""
    user_dir = os.environ["ANKIMON_USER_PATH"]
    assert user_dir == os.path.realpath(user_dir)


def test_the_developers_save_and_the_real_game_are_out_of_reach():
    from Ankimon import resources

    addon = Path(resources.addon_dir)
    assert addon not in Path(resources.user_path).parents
    with pytest.raises(ImportError, match="must stub"):
        import Ankimon.singletons  # noqa: F401


def test_qt_is_only_ever_loaded_once(worlds):
    """Two copies of PyQt6's base types in one process crash it."""
    pytest.importorskip("PyQt6.QtCore")
    worlds.enter("a")
    from PyQt6 import QtCore as first, sip as first_sip

    for name in [n for n in sys.modules if n.split(".")[0] == "PyQt6"]:
        del sys.modules[name]
    from PyQt6 import QtCore as second, sip as second_sip

    assert second is first
    assert second_sip.wrapper is first_sip.wrapper


def test_a_finished_file_is_let_go(worlds):
    worlds.enter("a")
    sys.modules["aqt"] = MagicMock()
    test_module = types.ModuleType("test_a")
    test_module.data = object()
    sys.modules["test_a"] = test_module
    worlds.finish("a", test_module)
    assert "test_a" not in sys.modules
    assert not hasattr(test_module, "data")
    worlds.enter("a")
    assert "aqt" not in sys.modules or not isinstance(sys.modules["aqt"], MagicMock)


def test_a_timer_does_not_fire_in_a_later_test(request):
    pytest.importorskip("PyQt6.QtTest")
    request.getfixturevalue("qapp")
    import conftest
    from PyQt6.QtCore import QTimer
    from PyQt6.QtTest import QTest

    fired = []
    QTimer.singleShot(0, lambda: fired.append("same test"))
    QTest.qWait(20)
    QTimer.singleShot(0, lambda: fired.append("later test"))
    conftest._timers.next_test()
    QTest.qWait(20)
    assert fired == ["same test"]


def test_a_timer_treats_its_callback_as_qt_does(request):
    pytest.importorskip("PyQt6.QtTest")
    request.getfixturevalue("qapp")
    from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
    from PyQt6.QtTest import QTest

    fired = []

    class Window(QObject):
        closed = pyqtSignal()

        def refresh(self):
            fired.append("method")

    for not_callable in (None, 5):
        with pytest.raises(TypeError):
            QTimer.singleShot(0, not_callable)

    window, fake = Window(), MagicMock()
    window.closed.connect(lambda: fired.append("signal"))
    QTimer.singleShot(0, window.refresh)
    QTimer.singleShot(0, window.closed)
    QTimer.singleShot(0, Qt.TimerType.PreciseTimer, lambda: fired.append("lambda"))
    QTimer.singleShot(0, fake.refresh)
    QTest.qWait(20)
    assert sorted(fired) == ["lambda", "method", "signal"]
    fake.refresh.assert_called_once_with()

    # Nothing else holds the window, so Qt never makes these two calls.
    fired.clear()
    QTimer.singleShot(0, window.refresh)
    QTimer.singleShot(0, window.closed)
    del window
    gc.collect()
    QTest.qWait(20)
    assert fired == []


def _run_python(tmp_path, code):
    environ = {**os.environ, "TMPDIR": str(tmp_path)}
    environ.pop("PYTEST_DEBUG_TEMPROOT", None)
    return subprocess.run(
        [sys.executable, "-c", code, str(Path(__file__).parent)],
        cwd=tmp_path,
        env=environ,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_a_file_cannot_import_the_real_game_at_its_top(tmp_path):
    code = """
import sys
sys.path.insert(0, sys.argv[1])
import conftest
conftest.pytest_sessionstart.__globals__["_temp_root"] = "."
conftest.pytest_sessionstart(None)
conftest._worlds.enter("a")
import Ankimon.singletons
"""
    result = _run_python(tmp_path, code)
    assert "tests must stub Ankimon.singletons" in result.stderr


def test_the_temp_folder_is_put_back_after_each_run(tmp_path):
    """Including when one process runs pytest twice."""
    code = """
import os, pytest, sys, tempfile
before = tempfile.gettempdir()
for _ in range(2):
    file = os.path.join(sys.argv[1], "test_anki_fakes.py")
    assert pytest.main(["-q", "-p", "no:cacheprovider", file]) == 0
    assert tempfile.gettempdir() == before == os.environ["TMPDIR"]
    tempfile.mkdtemp()
"""
    result = _run_python(tmp_path, code)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not list(tmp_path.glob("ankimon_tests_*"))
