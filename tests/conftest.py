"""Shared test configuration.

Stub the Ankimon package in sys.modules so that individual submodules can be
imported without triggering Ankimon/__init__.py, which depends on Anki internals.
"""

import contextlib
import os
import pkgutil
import shutil
import sys
import tempfile
import types
import uuid
from pathlib import Path
from unittest import mock

import pytest

import module_isolation
from module_isolation import install_package_stubs, preserve_state

_src = Path(__file__).parent.parent / "src"

install_package_stubs()

# Python 3.9, which Anki had up to 25.02, looks for what a test patches in the package
# around it, and not in sys.modules. Later versions do it like this.
if hasattr(mock, "_importer"):
    mock._importer = pkgutil.resolve_name

_temp_root = None
_temp_before = None
_worlds = None
_timers = None
_tests_left = {}


@pytest.fixture
def anki_host(tmp_path, monkeypatch):
    """Install a fresh Anki host without mutating shared MagicMock modules."""
    from anki_fakes import make_anki_host

    host = make_anki_host(tmp_path)
    # Keep already installed child-module stubs available through the parent
    # as well as sys.modules (e.g. dotted monkeypatch/import paths).
    for name, module in list(sys.modules.items()):
        if name.startswith("aqt.") and name.count(".") == 1:
            setattr(host, name.split(".")[1], module)
    monkeypatch.setitem(sys.modules, "aqt", host)
    return host


@pytest.fixture
def save_transfer_host(anki_host, monkeypatch):
    """Bind both lazy Anki imports and save_transfer's captured UI references."""
    from anki_fakes import make_file_dialog
    from test_save_transfer import st

    monkeypatch.setattr(st, "mw", anki_host.mw)
    monkeypatch.setattr(st, "QFileDialog", make_file_dialog())
    return anki_host


def pytest_configure(config):
    # Everything a test leaves in the temp folder goes in here, child processes
    # included, and is deleted at the end. pytest's own tmp_path stays where it
    # was, so a failed test's files can still be inspected.
    global _temp_root, _temp_before
    names = ("TMPDIR", "PYTEST_DEBUG_TEMPROOT")
    _temp_before = (tempfile.tempdir, {name: os.environ.get(name) for name in names})
    os.environ.setdefault("PYTEST_DEBUG_TEMPROOT", tempfile.gettempdir())
    # Resolved, because macOS keeps its temp folder behind a symlink and the add-on
    # compares real paths.
    _temp_root = os.path.realpath(tempfile.mkdtemp(prefix="ankimon_tests_"))
    os.environ["TMPDIR"] = tempfile.tempdir = _temp_root

    # The Tier-2 wrapper boots the whole add-on under real Qt, which the
    # harness.yml tier2 job also does. Registering the marker lets a fast run
    # deselect it with -m "not tier2" instead of paying for a second boot.
    config.addinivalue_line(
        "markers", "tier2: requires the optional real-Qt Tier-2 environment"
    )


def pytest_sessionstart(session):
    # After every plugin has loaded: pytest-qt imports part of PyQt6 itself.
    global _worlds, _timers
    _tests_left.clear()
    # Before the worlds are made, so that it also covers imports at the top of a file.
    if _NoRealSingletons not in sys.meta_path:
        sys.meta_path.insert(0, _NoRealSingletons)
    _worlds = module_isolation.ModuleWorlds(_temp_root)
    _timers = module_isolation.TestTimers()


def pytest_collection_finish(session):
    for item in session.items:
        module = item.getparent(pytest.Module)
        if module is not None:
            _tests_left[module.nodeid] = _tests_left.get(module.nodeid, 0) + 1


def pytest_unconfigure(config):
    tempfile.tempdir, environ = _temp_before
    for name, value in environ.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_temp_root, ignore_errors=True)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_make_collect_report(collector):
    """Import each test file as if it were the only one."""
    if not isinstance(collector, pytest.Module):
        return (yield)
    _worlds.enter(collector.nodeid)
    return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    """Run each test with the modules its own file imported."""
    module = item.getparent(pytest.Module)
    if module is None:
        return (yield)
    _worlds.enter(module.nodeid)
    result = yield
    _timers.next_test()
    _tests_left[module.nodeid] -= 1
    if not _tests_left[module.nodeid]:
        _timers.stop_windows()
        _worlds.finish(module.nodeid, module.obj)
    return result


class _NoRealSingletons:
    """Refuse to import the real ``singletons``, which starts the whole game.

    Production code imports it lazily to reach a window or refresh a screen. If
    nothing has stubbed it, that import opens a database, replaces everything in
    ``services`` halfway through the test and builds the Qt windows.
    """

    @staticmethod
    def find_spec(name, path=None, target=None):
        if name == "Ankimon.singletons":
            raise ImportError("tests must stub Ankimon.singletons to use it")
        return None


def _load_real(name, filename):
    """Load the real module, keeping the current one if that fails."""
    import importlib.util

    previous = sys.modules.get(name)
    spec = importlib.util.spec_from_file_location(name, _src / "Ankimon" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        # A half-loaded module would break every later import.
        if previous is not None:
            sys.modules[name] = previous
        else:
            sys.modules.pop(name, None)
        raise


def _github_api_namespaces(test_module):
    """Every copy of ``github_api`` a test can reach.

    A test file keeps the updater it imported even after another one replaced
    it in ``sys.modules``, so the file's own modules are looked at as well.
    """
    for name, module in list(sys.modules.items()):
        if name.endswith("pyobj.github_api"):
            yield module
    for module in list(vars(test_module).values()):
        if isinstance(module, types.ModuleType):
            yield vars(module).get("github_api")
            yield vars(module).get("get_sprite_metadata")


@pytest.fixture(autouse=True)
def fresh_github_answers(request, tmp_path_factory):
    """Start every test without saved GitHub answers or a rate-limit pause.

    The updater keeps both for the whole Anki session, and saves answers in
    user_files. The folder is only created when a test saves an answer.
    """
    for found in _github_api_namespaces(request.module):
        # A module, or a function that still belongs to a replaced one.
        if isinstance(found, types.FunctionType):
            namespace = found.__globals__
        elif isinstance(found, types.ModuleType):
            namespace = vars(found)
        else:
            continue
        folder = tmp_path_factory.getbasetemp() / f"github-{uuid.uuid4().hex}"
        namespace["answers"] = namespace["SavedAnswers"](folder)
        namespace["access"]._paused_until.clear()
    yield


@pytest.fixture(autouse=True)
def restore_package_stubs():
    """Start each test from its file's own state, and return to it afterwards.

    A file may leave stand-ins for the add-on's packages, ``resources`` or
    ``utils`` behind when it is imported; tests get the real ones. A file that
    needs a stand-in while a test runs installs it from a fixture.

    ``singletons`` is never loaded: see ``_NoRealSingletons``.
    """
    from unittest.mock import MagicMock

    install_package_stubs()
    resources = sys.modules.get("Ankimon.resources")
    pokedex_path = str(getattr(resources, "pokedex_path", ""))
    if (
        not isinstance(resources, type(sys))
        or pokedex_path in ("", "dummy")
        or not pokedex_path.startswith(str(_src))
    ):
        _load_real("Ankimon.resources", "resources.py")
    utils = sys.modules.get("Ankimon.utils")
    # Some stubs carry only the one function a test fakes.
    if isinstance(utils, MagicMock) or not hasattr(utils, "get_ev_spread"):
        _load_real("Ankimon.utils", "utils.py")

    with preserve_state():
        yield


# Sentinel for "this parent package had no such attribute before the block".
_MISSING = object()


@contextlib.contextmanager
def isolated_modules(*prefixes, extra=()):
    """Clear the named module namespaces, then restore ``sys.modules`` EXACTLY.

    Several tests have to import a module against the *genuine* PyQt6 (and a
    synthetic ``aqt``) even though earlier suite modules have replaced those
    entries with ``MagicMock``s. Dropping the mocks is the easy half; putting
    things back is the half that is easy to get wrong.

    Restoring only the saved keys is not enough. A block that drops ``PyQt6.*``
    so the real package can load leaves the freshly imported submodules behind,
    so a later test that installs a mocked ``PyQt6`` parent ends up with that
    mock and genuine children such as ``PyQt6.QtWebChannel`` hanging off it —
    order-dependent, and dependent on which test ran first. Likewise a fixture
    that installs synthetic ``aqt``/``aqt.qt``/``aqt.utils`` modules must take
    them away again.

    So: on entry every module whose top-level name is in ``prefixes`` (plus any
    exact name in ``extra``) is removed; on exit everything added under those
    same names is removed and the original entries are put back, along with the
    parent-package ATTRIBUTE for any tracked module whose parent outlives the
    block (see the comment on ``saved_attrs`` — ``sys.modules`` alone leaves
    ``Ankimon.pyobj.InfoLogger`` and ``sys.modules[...]`` disagreeing).
    Untracked namespaces are left alone. Exceptions still restore, so an import
    failure inside the block cannot leak state either.

    Args:
        *prefixes: Top-level package names to isolate (e.g. ``"PyQt6"``).
        extra: Exact module names to isolate as well (e.g. a single submodule
            that must be re-executed against the swapped-in dependencies).
    """
    tracked = set(extra)

    def _is_tracked(name):
        return name.split(".")[0] in prefixes or name in tracked

    saved = {name: mod for name, mod in sys.modules.items() if _is_tracked(name)}

    # ``sys.modules`` is not the whole story: importing ``a.b`` also binds ``b``
    # as an attribute of package ``a``. Restoring only ``sys.modules`` therefore
    # leaves the two identities disagreeing whenever a tracked module's parent
    # SURVIVES the block — ``Ankimon.pyobj.InfoLogger`` the attribute would keep
    # pointing at the module re-imported in here while
    # ``sys.modules["Ankimon.pyobj.InfoLogger"]`` points at the original. Which
    # one a later test sees depends on whether it writes ``from ..pyobj import
    # InfoLogger`` (attribute) or ``import Ankimon.pyobj.InfoLogger``
    # (sys.modules), and that is precisely the order-dependent breakage this
    # helper exists to prevent.
    #
    # A tracked parent needs none of this: it is restored as a whole object and
    # brings its own attributes back with it. Parents are re-resolved by name on
    # the way out so a parent that was itself swapped mid-block (conftest's
    # ``restore_package_stubs`` rebuilds the Ankimon stubs) is not written to
    # through a stale reference.
    saved_attrs = []
    for name in set(saved) | tracked:
        parent_name, _, attr = name.rpartition(".")
        if not parent_name or _is_tracked(parent_name):
            continue
        parent = sys.modules.get(parent_name)
        # A parent that isn't imported yet still gets an entry: importing the
        # child in here imports the parent too and binds the attribute, and the
        # parent — being untracked — then survives the block carrying a name
        # bound to a module that is no longer in sys.modules. Recording
        # _MISSING makes the exit path delete it.
        previous = _MISSING if parent is None else getattr(parent, attr, _MISSING)
        saved_attrs.append((parent_name, attr, previous))

    for name in saved:
        del sys.modules[name]
    try:
        yield
    finally:
        for name in [n for n in list(sys.modules) if _is_tracked(n) and n not in saved]:
            del sys.modules[name]
        sys.modules.update(saved)
        for parent_name, attr, previous in saved_attrs:
            parent = sys.modules.get(parent_name)
            if parent is None:
                continue
            if previous is _MISSING:
                # The attribute did not exist before; an import in here created
                # it. Leaving it behind is the same leak in reverse.
                try:
                    delattr(parent, attr)
                except AttributeError:
                    pass
            else:
                setattr(parent, attr, previous)
