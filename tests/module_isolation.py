"""Keep test files, and the tests inside them, from seeing each other's state.

Most tests here load one add-on module against stand-ins for Anki, Qt or other
add-on modules, and many put those stand-ins in ``sys.modules`` while the file
is being imported. pytest imports every file before it runs any test, so without
help the last file collected decides what all the others see: results depend on
which files share a process, and on their order.

``ModuleWorlds`` gives each test file its own view of that state. A file is
imported in a clean process-like state, what it set up is put away, and the same
state is brought back whenever one of its tests runs. ``preserve_state`` does the
smaller job inside a file: it undoes what one test changed.

Ordinary libraries stay loaded for the whole run. Only these are per file:

* anything named in ``ISOLATED_PACKAGES`` (the add-on, Anki, Qt);
* modules loaded from this repository, including other test files;
* stand-ins, whatever they are called.
"""

import contextlib
import importlib.machinery
import os
import sys
import types
from pathlib import Path
from unittest.mock import NonCallableMock

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

STUB_PACKAGES = (
    "Ankimon",
    "Ankimon.functions",
    "Ankimon.pyobj",
    "Ankimon.ankimon_items_web",
)

ISOLATED_PACKAGES = frozenset({"Ankimon", "anki", "aqt", "Anki", "PyQt6"})

# pytest holds on to these, so replacing them would leave two copies in use.
_SHARED = frozenset({"conftest", "module_isolation", "__main__"})

# pytest changes this one itself, before and after each phase of a test.
_ENV_IGNORED = "PYTEST_CURRENT_TEST"


def install_package_stubs():
    """Stub the parent packages so submodules import without the real __init__."""
    for name in STUB_PACKAGES:
        current = sys.modules.get(name)
        if type(current) is not types.ModuleType or not hasattr(current, "__path__"):
            module = types.ModuleType(name)
            module.__path__ = [str(SRC / name.replace(".", "/"))]
            module.__package__ = name
            sys.modules[name] = module
    for name in STUB_PACKAGES[1:]:
        setattr(sys.modules["Ankimon"], name.partition(".")[2], sys.modules[name])


def _in_repository(module):
    location = getattr(module, "__file__", None)
    if not isinstance(location, str):
        try:
            location = next(iter(module.__path__))
        except Exception:
            return False
    # ROOT is resolved too: the checkout may have been opened through a symlink.
    path = Path(os.path.realpath(str(location)))
    # A virtual environment is often kept inside the checkout.
    return (
        ROOT in path.parents
        and Path(sys.prefix).resolve() not in path.parents
        and "site-packages" not in path.parts
    )


def _is_stand_in(name, module):
    if module is None or isinstance(module, NonCallableMock):
        return True
    if not isinstance(module, types.ModuleType):
        # Libraries do put odd objects here; only the top-level ones are ours.
        return "." not in name
    # Libraries also build submodules by hand (``six.moves``), so a module with
    # no spec only counts when it does not hang off a genuine package.
    if getattr(module, "__spec__", None) is not None:
        return False
    parent = sys.modules.get(name.partition(".")[0])
    return parent is module or getattr(parent, "__spec__", None) is None


class _LoadOnce:
    """Import finder that runs the real Anki and Qt modules once per process.

    Each file still starts without them in ``sys.modules``, but importing them
    again hands back the same module. Running Qt's compiled code twice makes a
    second set of base types, and the process crashes when objects from both
    sets meet. Anki is only slow and large: a copy per file adds up.
    """

    PACKAGES = frozenset({"anki", "aqt", "PyQt6"})

    def __init__(self):
        self._loaded = {
            name: module
            for name, module in sys.modules.items()
            if name.partition(".")[0] in self.PACKAGES
            and getattr(module, "__spec__", None) is not None
        }
        self._brought_in = {}

    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] not in self.PACKAGES:
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path, target)
        if spec is None or spec.loader is None:
            return None
        spec.loader = _LoadOnceLoader(spec.loader, self._loaded, self._brought_in)
        return spec


class _LoadOnceLoader:
    def __init__(self, loader, loaded, brought_in):
        self._loader = loader
        self._loaded = loaded
        self._brought_in = brought_in

    def __getattr__(self, name):
        # Resource lookups such as get_data belong to the real loader.
        return getattr(self._loader, name)

    def create_module(self, spec):
        return self._loaded.get(spec.name) or self._loader.create_module(spec)

    def exec_module(self, module):
        name = module.__spec__.name
        if name in self._loaded:
            # Bring back what it imported, as running it again would have.
            for child in self._brought_in.get(name, ()):
                sys.modules.setdefault(child, self._loaded[child])
            return
        before = set(sys.modules)
        self._loader.exec_module(module)
        self._loaded[name] = module
        self._brought_in[name] = [
            n for n in sys.modules if n not in before and n in self._loaded
        ]


class _Snapshot:
    """The process-wide state that belongs to one test file."""

    def __init__(self, modules, environ, path, meta_path):
        self.modules = modules
        self.environ = environ
        self.path = path
        self.meta_path = meta_path


def _environ():
    return {k: v for k, v in os.environ.items() if k != _ENV_IGNORED}


def _restore_environ(wanted):
    for name in _environ():
        if name not in wanted:
            del os.environ[name]
    for name, value in wanted.items():
        if os.environ.get(name) != value:
            os.environ[name] = value


class ModuleWorlds:
    """One ``sys.modules`` view, environment and import path per test file."""

    def __init__(self, user_root):
        self._user_root = Path(user_root)
        self._user_dirs = 0
        if not any(isinstance(f, _LoadOnce) for f in sys.meta_path):
            sys.meta_path.insert(0, _LoadOnce())
        self._shared = dict(sys.modules)
        self._shared_kind = {}
        self._baseline = _Snapshot(
            {n: m for n, m in sys.modules.items() if self._is_isolated(n, m)},
            _environ(),
            list(sys.path),
            list(sys.meta_path),
        )
        for name in self._baseline.modules:
            del self._shared[name]
        self._worlds = {}
        self._active = None

    def _is_isolated(self, name, module):
        if name.partition(".")[0] in ISOLATED_PACKAGES:
            return True
        if name in _SHARED:
            return False
        if name in self._shared and self._shared[name] is module:
            # Already judged; this runs for every module on every switch.
            kind = self._shared_kind.get(name)
            if kind is None:
                kind = self._shared_kind[name] = _in_repository(module)
            return kind
        return _is_stand_in(name, module) or _in_repository(module)

    def _leave(self):
        """Put the active file's state away, leaving only shared libraries."""
        if self._active is None:
            return
        modules = {n: m for n, m in sys.modules.items() if self._is_isolated(n, m)}
        for name, module in sys.modules.items():
            if name not in modules:
                self._shared.setdefault(name, module)
        self._worlds[self._active] = _Snapshot(
            modules, _environ(), list(sys.path), list(sys.meta_path)
        )
        self._active = None

    def _show(self, world):
        """Make ``world`` the state the process sees."""
        for name, module in list(sys.modules.items()):
            if self._is_isolated(name, module):
                del sys.modules[name]
        sys.modules.update(self._shared)
        sys.modules.update(world.modules)
        _restore_environ(world.environ)
        sys.path[:] = world.path
        sys.meta_path[:] = world.meta_path

    def enter(self, key):
        """Bring back ``key``'s state, starting from the baseline the first time."""
        if self._active == key:
            return
        self._leave()
        world = self._worlds.get(key)
        fresh = world is None
        self._show(self._baseline if fresh else world)
        self._active = key
        if fresh:
            for name in STUB_PACKAGES:
                sys.modules.pop(name, None)
            install_package_stubs()
            # resources.py reads this as it is imported, so a fixture is too late.
            self._user_dirs += 1
            user_dir = self._user_root / f"user_files_{self._user_dirs}"
            user_dir.mkdir()
            os.environ["ANKIMON_USER_PATH"] = str(user_dir)

    def finish(self, key, test_module):
        """Let go of a file whose tests have all run.

        Each file has its own copy of the add-on and its game data, and pytest
        keeps every test function until the end. Emptying the test module is
        what lets those copies be freed; together they take gigabytes.
        """
        self._leave()
        self._worlds.pop(key, None)
        self._show(self._baseline)
        vars(test_module).clear()


class TestTimers:
    """Drop Qt timers that outlive the test that started them.

    Windows animate by queueing ``QTimer.singleShot`` calls. One that is still
    waiting when its test ends would fire inside a later test, against a dead
    window and that test's stand-ins, and fail it or crash the process.

    Each callback is connected to a signal of its own, so Qt still decides what a
    valid one is, and still skips a method whose object has gone.
    """

    __test__ = False

    def __init__(self):
        self._waiting = {}
        self._qt = sys.modules.get("PyQt6.QtCore")
        self._widgets = sys.modules.get("PyQt6.QtWidgets")
        if self._qt is not None:

            class Relay(self._qt.QObject):
                fired = self._qt.pyqtSignal()

            self._relay = Relay
            self._single_shot = self._qt.QTimer.singleShot
            self._qt.QTimer.singleShot = staticmethod(self._confined_single_shot)

    def _confined_single_shot(self, msec, *args):
        *timer_type, slot = args
        key = object()
        relay = self._relay()
        relay.fired.connect(slot)

        def run():
            relay = self._waiting.pop(key, None)
            if relay is not None:
                relay.fired.emit()

        self._single_shot(msec, *timer_type, run)
        self._waiting[key] = relay

    def next_test(self):
        """Make every timer queued so far do nothing, and let go of its callback."""
        self._waiting.clear()

    def stop_windows(self):
        """Stop the repeating timers of windows a finished file left open."""
        if self._widgets is None or self._widgets.QApplication.instance() is None:
            return
        for window in self._widgets.QApplication.topLevelWidgets():
            for timer in window.findChildren(self._qt.QTimer):
                timer.stop()


@contextlib.contextmanager
def preserve_state():
    """Undo what the block does to modules, shared services and the process.

    Modules the block imported are forgotten and ones it replaced are put back,
    both in ``sys.modules`` and as attributes of the add-on's packages. Ordinary
    libraries it imported for the first time stay loaded.
    """
    modules = dict(sys.modules)
    packages = [
        (module, dict(vars(module)))
        for name, module in modules.items()
        if name.partition(".")[0] == "Ankimon"
        and type(module) is types.ModuleType
        and hasattr(module, "__path__")
    ]
    registry = getattr(sys.modules.get("Ankimon.services"), "services", None)
    services = dict(vars(registry)) if hasattr(registry, "__dict__") else None
    environ, path, meta_path, cwd = (
        _environ(),
        list(sys.path),
        list(sys.meta_path),
        os.getcwd(),
    )
    try:
        yield
    finally:
        for name, module in list(sys.modules.items()):
            if name not in modules and (
                name.partition(".")[0] in ISOLATED_PACKAGES
                or _is_stand_in(name, module)
                or _in_repository(module)
            ):
                del sys.modules[name]
        sys.modules.update(modules)
        for package, attributes in packages:
            vars(package).clear()
            vars(package).update(attributes)
        if services is not None:
            vars(registry).clear()
            vars(registry).update(services)
        _restore_environ(environ)
        sys.path[:] = path
        sys.meta_path[:] = meta_path
        os.chdir(cwd)
