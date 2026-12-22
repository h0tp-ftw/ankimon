"""The suite's own guarantee: files and tests cannot see each other's state."""

import os
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from module_isolation import ModuleWorlds, preserve_state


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
    import json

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
        os.chdir(tmp_path)
    assert sys.modules.get("aqt") is before
    assert "Ankimon.pyobj.not_real" not in sys.modules
    assert not hasattr(sys.modules["Ankimon.pyobj"], "leftover")
    assert services.db is None
    assert "ANKIMON_ISOLATION_PROBE" not in os.environ
    assert os.getcwd() == cwd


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
    worlds.finish("a", test_module)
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
