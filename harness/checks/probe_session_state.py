"""
harness/checks/probe_session_state.py — every piece of module-level state is
declared, and state that belongs to one profile is cleared when it closes.

Anki keeps the add-on loaded across a profile switch (and reopens a profile
without reloading add-ons), so a module-level dict, set, cache or flag lives
for the whole Anki process. Bugs from that keep recurring: a profile's caches
served to the next profile (F20), an auto-battle override carried into another
profile, encounter ownership lost on reopen (#1122), benched statuses leaking
between profiles (#1150). Each was found by review, after the fact.

This check makes the question impossible to skip. It reads the source (no
imports, no Anki) and finds:

  * module-level dicts/lists/sets (lowercase names; UPPERCASE ones only if
    something mutates them, since those are otherwise constant tables),
  * names rebound through a ``global`` statement,
  * module-level ``functools.lru_cache`` / ``functools.cache`` functions,

and requires each to be listed in ``session_state_manifest.py`` with a scope.
For PROFILE entries it also checks that the named reset function exists,
actually resets the state, and is reachable from the profile close or open
hook (``profile_hooks._on_profile_close`` / ``_on_profile_did_open``).

Run:  python3 harness/checks/probe_session_state.py
"""

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from harness.checks.session_state_manifest import (  # noqa: E402
    KEYED,
    PROCESS,
    PROFILE,
    SCOPES,
    STATE,
    UNREVIEWED,
)

PKG_DIR = os.path.join(ROOT, "src", "Ankimon")
# Vendored code, and user data; not the add-on's own logic.
SKIP_DIRS = {"poke_engine", "pypresence", "user_files", "__pycache__"}
# A reset counts if either profile boundary reaches it: clearing on close and
# clearing on open both stop one profile's state reaching the next.
PROFILE_HOOKS = (
    ("Ankimon.profile_hooks", "_on_profile_close"),
    ("Ankimon.profile_hooks", "_on_profile_did_open"),
)

_CONTAINER_CALLS = {
    "dict",
    "list",
    "set",
    "defaultdict",
    "OrderedDict",
    "deque",
    "Counter",
    "WeakValueDictionary",
    "WeakKeyDictionary",
    "WeakSet",
}
_MUTATORS = {
    "add",
    "append",
    "appendleft",
    "clear",
    "discard",
    "extend",
    "insert",
    "move_to_end",
    "pop",
    "popitem",
    "popleft",
    "remove",
    "setdefault",
    "update",
}
_CACHE_DECORATORS = {"lru_cache", "cache"}


def _call_name(node):
    func = getattr(node, "func", None)
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _is_container(value):
    if isinstance(value, (ast.Dict, ast.List, ast.Set, ast.DictComp, ast.ListComp, ast.SetComp)):
        return True
    return isinstance(value, ast.Call) and _call_name(value) in _CONTAINER_CALLS


def _is_cache_decorated(fn):
    for dec in fn.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", None)
        if name in _CACHE_DECORATORS:
            return True
    return False


def _modules():
    """(module name, path, tree) for every importable module of the add-on."""
    for dirpath, dirnames, filenames in os.walk(PKG_DIR):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            # A name with a space can't be imported, so it holds no live state
            # (tests/test_addon_integrity.py rejects such files anyway).
            if not fn.endswith(".py") or " " in fn:
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, os.path.dirname(PKG_DIR))[:-3]
            parts = rel.split(os.sep)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=path)
            yield ".".join(parts), path, tree


def _mutated_names(tree):
    """Bare names this module mutates in place (x[k] = v, x.add(..), del x[k])."""
    names = set()
    for node in ast.walk(tree):
        targets = []
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        elif isinstance(node, ast.Delete):
            targets = node.targets
        for t in targets:
            if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
                names.add(t.value.id)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _MUTATORS
            and isinstance(node.func.value, ast.Name)
        ):
            names.add(node.func.value.id)
    return names


_BLOCKS = (ast.If, ast.Try, ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)
if hasattr(ast, "TryStar"):
    _BLOCKS += (ast.TryStar,)


def _module_statements(body):
    """Statements that run at module scope: the top level plus the bodies of
    module-level if/try/with/loops, but never inside a function or class."""
    for node in body:
        yield node
        if isinstance(node, _BLOCKS):
            for field in ("body", "orelse", "finalbody"):
                yield from _module_statements(getattr(node, field, []))
            for handler in getattr(node, "handlers", []):
                yield from _module_statements(handler.body)


def discover(modules):
    """{"module:name": (kind, path, line)} for all module-level state."""
    mutated_anywhere = set()
    for _, _, tree in modules:
        mutated_anywhere |= _mutated_names(tree)

    found = {}
    for mod, path, tree in modules:
        top = {}

        def record(name, node):
            # Keep the first assignment, unless a later one makes a container.
            old = top.get(name)
            if old is None or (
                not (old.value is not None and _is_container(old.value))
                and node.value is not None
                and _is_container(node.value)
            ):
                top[name] = node

        for node in _module_statements(tree.body):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        record(t.id, node)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                record(node.target.id, node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if _is_cache_decorated(node):
                    found["%s:%s" % (mod, node.name)] = ("lru_cache", path, node.lineno)

        for name, node in top.items():
            if name.startswith("__") or node.value is None or not _is_container(node.value):
                continue
            if name.isupper() and name not in mutated_anywhere:
                continue  # a constant table
            found["%s:%s" % (mod, name)] = ("container", path, node.lineno)

        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                for name in node.names:
                    key = "%s:%s" % (mod, name)
                    if key not in found:
                        line = top[name].lineno if name in top else node.lineno
                        found[key] = ("global", path, line)
    return found


def _functions(modules):
    """{(module, function name): FunctionDef} for every function, nested included."""
    out = {}
    for mod, _, tree in modules:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.setdefault((mod, node.name), node)
    return out


_DEFERRED = (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _direct_calls(fn):
    """Calls ``fn`` makes when it runs. A lambda or nested def in its body is
    skipped: it is usually a callback (a button, a timer) that runs later, if
    ever, so it does not reset anything at the profile boundary. A nested def
    that ``fn`` calls by name is still followed through that call, and one it
    returns is followed here: that is a factory returning the real hook, like
    profile_hooks._on_profile_did_open."""
    returned = {
        n.value.id
        for n in ast.walk(fn)
        if isinstance(n, ast.Return) and isinstance(n.value, ast.Name)
    }
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in returned:
            stack.extend(ast.iter_child_nodes(node))
            continue
        if isinstance(node, _DEFERRED):
            continue
        if isinstance(node, ast.Call):
            yield node
        stack.extend(ast.iter_child_nodes(node))


def _reachable_from_hooks(functions, hooks=PROFILE_HOOKS):
    """Names of functions reachable from the profile open/close hooks.

    Resolution is by bare function name across the package: imprecise (two
    functions sharing a name are both assumed reachable), but it errs toward
    passing, and a reset that is not called at all is still caught. Calls
    inside a lambda or nested def are not followed (see _direct_calls).
    """
    by_name = {}
    for (_, name), node in functions.items():
        by_name.setdefault(name, []).append(node)
    stack = []
    for hook in hooks:
        if hook not in functions:
            raise SystemExit("FAIL: %s.%s not found; update PROFILE_HOOKS" % hook)
        stack.append(functions[hook])
    seen = set()
    while stack:
        fn = stack.pop()
        for node in _direct_calls(fn):
            name = _call_name(node)
            if name and name not in seen and name in by_name:
                seen.add(name)
                stack.extend(by_name[name])
    return seen


def _resets(fn, name):
    """True if ``fn`` rebinds ``name`` (via global) or clears it in place."""
    declared_global = any(
        isinstance(n, ast.Global) and name in n.names for n in ast.walk(fn)
    )
    for node in ast.walk(fn):
        if declared_global and isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("clear", "cache_clear")
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == name
        ):
            return True
    return False


HOW_TO = """\
Add it to harness/checks/session_state_manifest.py with one of these scopes:
  PROCESS  the same for every profile (bundled data, Qt handles, hook registries)
  KEYED    survives a profile switch on purpose, keyed by save so it cannot leak
  PROFILE  belongs to one profile: name the reset function (same module), which
           must be called from profile_hooks._on_profile_close or _on_profile_did_open
Prefer not adding module state at all: put per-profile state on an object the
profile owns, or on `services`."""


_SELF_TEST_STATE = """
try:
    in_try = {}
except ImportError:
    in_try = None
if True:
    in_if = []
"""

_SELF_TEST_HOOKS = """
def reset_now(): pass
def reset_later(): pass
def reset_in_handler(): pass

def on_close():
    reset_now()
    button.clicked.connect(lambda: reset_later())
    def on_click():
        reset_later()

def on_open():
    def handler():
        reset_in_handler()
    return handler
"""


def _self_test():
    """Regression cases for the probe itself, on small made-up modules."""
    found = discover([("t", "t.py", ast.parse(_SELF_TEST_STATE))])
    for name in ("in_try", "in_if"):
        if "t:%s" % name not in found:
            return "self-test: module state set inside a module-level if/try was missed"
    functions = _functions([("t", "t.py", ast.parse(_SELF_TEST_HOOKS))])
    reachable = _reachable_from_hooks(functions, (("t", "on_close"), ("t", "on_open")))
    if "reset_now" not in reachable or "reset_in_handler" not in reachable:
        return "self-test: a reset called directly by a profile hook was not found"
    if "reset_later" in reachable:
        return "self-test: a reset only in a callback counted as run by a profile hook"
    return None


def main():
    problem = _self_test()
    if problem:
        print("FAIL: " + problem)
        return 1
    modules = list(_modules())
    found = discover(modules)
    errors = []

    for key in sorted(set(found) - set(STATE)):
        kind, path, line = found[key]
        errors.append(
            "undeclared module state %s (%s, %s:%d)"
            % (key, kind, os.path.relpath(path, ROOT), line)
        )
    for key in sorted(set(STATE) - set(found)):
        errors.append("stale manifest entry %s: it no longer exists; remove it" % key)

    functions = _functions(modules)
    reachable = _reachable_from_hooks(functions)
    for key, entry in sorted(STATE.items()):
        scope, detail = entry
        if scope not in SCOPES:
            errors.append("%s: unknown scope %r" % (key, scope))
            continue
        if not detail or not detail.strip():
            errors.append("%s: give a reason (or, for PROFILE, the reset function)" % key)
            continue
        if scope != PROFILE or key not in found:
            continue
        mod, name = key.split(":")
        fn = functions.get((mod, detail))
        if fn is None:
            errors.append("%s: reset function %s() not found in %s" % (key, detail, mod))
        elif not _resets(fn, name):
            errors.append("%s: %s() does not reset %s" % (key, detail, name))
        elif detail not in reachable:
            errors.append(
                "%s: %s() is not called when a profile opens or closes "
                "(profile_hooks._on_profile_close / _on_profile_did_open), so the "
                "state survives a profile switch" % (key, detail)
            )

    if errors:
        print("FAIL: module-level state check\n")
        for e in errors:
            print("  - " + e)
        print("\n" + HOW_TO)
        return 1

    counts = {s: 0 for s in SCOPES}
    for scope, _ in STATE.values():
        counts[scope] += 1
    print(
        "session state: %d declared (%d process, %d keyed, %d profile-reset, "
        "%d unreviewed)"
        % (len(STATE), counts[PROCESS], counts[KEYED], counts[PROFILE], counts[UNREVIEWED])
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
