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
resets the state directly, and is called on the normal path of the profile
close or open hook (``profile_hooks._on_profile_close`` / ``_on_profile_did_open``).

Run:  python3 harness/checks/probe_session_state.py
"""

import ast
from importlib.util import resolve_name
import os
import symtable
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
    if isinstance(
        value, (ast.Dict, ast.List, ast.Set, ast.DictComp, ast.ListComp, ast.SetComp)
    ):
        return True
    return isinstance(value, ast.Call) and _call_name(value) in _CONTAINER_CALLS


def _is_cache_decorated(fn):
    for dec in fn.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        name = (
            target.attr
            if isinstance(target, ast.Attribute)
            else getattr(target, "id", None)
        )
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


def _assignments(stmt):
    """Pair names with their values, including literal tuple/list unpacking."""

    def unpack(target, value):
        if isinstance(target, ast.Name):
            yield target.id, value
        elif isinstance(target, (ast.Tuple, ast.List)):
            items = value.elts if isinstance(value, (ast.Tuple, ast.List)) else ()
            if len(items) != len(target.elts):
                items = [None] * len(target.elts)
            for part, item in zip(target.elts, items):
                yield from unpack(part, item)

    if isinstance(stmt, ast.Assign):
        for target in stmt.targets:
            yield from unpack(target, stmt.value)
    elif isinstance(stmt, (ast.AnnAssign, ast.AugAssign)):
        yield from unpack(stmt.target, stmt.value)


def discover(modules):
    """{"module:name": (kind, path, line)} for all module-level state."""
    mutated_anywhere = set()
    for _, _, tree in modules:
        mutated_anywhere |= _mutated_names(tree)

    found = {}
    for mod, path, tree in modules:
        top = {}

        for node in _module_statements(tree.body):
            for name, value in _assignments(node):
                # Prefer a container to a placeholder or fallback value.
                if name not in top or _is_container(value):
                    top[name] = (node.lineno, value)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if _is_cache_decorated(node):
                    found["%s:%s" % (mod, node.name)] = ("lru_cache", path, node.lineno)

        for name, (line, value) in top.items():
            if name.startswith("__") or not _is_container(value):
                continue
            if name.isupper() and name not in mutated_anywhere:
                continue  # a constant table
            found["%s:%s" % (mod, name)] = ("container", path, line)

        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                for name in node.names:
                    key = "%s:%s" % (mod, name)
                    if key not in found:
                        line = top[name][0] if name in top else node.lineno
                        found[key] = ("global", path, line)
    return found


def _straight_line(body):
    """Follow ordinary statements, including the normal path through try.

    A reset under a condition, in an exception handler or inside a delayed
    callback cannot guarantee cleanup for every profile. Return True to
    stop the containing block after an unconditional return or raise.
    """
    for stmt in body:
        if isinstance(stmt, ast.Try):
            exits = yield from _straight_line(stmt.body)
            if not exits:
                exits = yield from _straight_line(stmt.orelse)
            final_exits = yield from _straight_line(stmt.finalbody)
            if exits or final_exits:
                return True
        elif isinstance(stmt, ast.With):
            if (yield from _straight_line(stmt.body)):
                return True
        else:
            yield stmt
            if isinstance(stmt, (ast.Return, ast.Raise)):
                return True
    return False


def _bindings(statements, package):
    """Resolve functions and explicit imports. Other bindings mask outer names."""
    for stmt in statements:
        if isinstance(stmt, ast.FunctionDef):
            yield stmt.name, stmt
        elif isinstance(stmt, ast.ImportFrom):
            source = resolve_name("." * stmt.level + (stmt.module or ""), package)
            for alias in stmt.names:
                yield alias.asname or alias.name, (source, alias.name)
        else:
            for name, _ in _assignments(stmt):
                yield name, None


def _functions(modules):
    """Keep module definitions separate from nested helpers with the same name."""
    functions = {}
    for mod, path, tree in modules:
        package = (
            mod if os.path.basename(path) == "__init__.py" else mod.rpartition(".")[0]
        )
        scope = dict(_bindings(_module_statements(tree.body), package))
        scope["__package__"] = package
        functions[mod] = scope
    return functions


def _reachable_from_hooks(functions, hooks=PROFILE_HOOKS):
    """Follow direct calls and the actual handler returned by a hook factory."""
    seen = set()

    def visit(mod, fn, outer, *, hook=False):
        if fn in seen:
            return
        seen.add(fn)
        package = functions[mod]["__package__"]
        scope = dict(outer)
        # Python treats a name bound anywhere in the function as local.
        # Credit the binding only once execution reaches its definition.
        for arg in ast.iter_child_nodes(fn.args):
            if isinstance(arg, ast.arg):
                scope.pop(arg.arg, None)
        for name, _ in _bindings(_module_statements(fn.body), package):
            scope.pop(name, None)
        for stmt in _straight_line(fn.body):
            scope.update(_bindings((stmt,), package))
            value = getattr(stmt, "value", None)
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
                target = scope.get(value.func.id)
            elif hook and isinstance(stmt, ast.Return) and isinstance(value, ast.Name):
                target = scope.get(value.id)
            else:
                continue
            if isinstance(target, tuple):
                owner, name = target
                imported = functions.get(owner, {}).get(name)
                if isinstance(imported, ast.FunctionDef):
                    visit(owner, imported, functions[owner])
            elif isinstance(target, ast.FunctionDef):
                # A nested helper closes over this scope. A module-level helper
                # sees only its own module's bindings.
                outer_scope = (
                    functions[mod]
                    if functions[mod].get(target.name) is target
                    else scope
                )
                visit(mod, target, outer_scope)

    for mod, name in hooks:
        fn = functions.get(mod, {}).get(name)
        if not isinstance(fn, ast.FunctionDef):
            raise SystemExit(
                "FAIL: %s.%s not found; update PROFILE_HOOKS" % (mod, name)
            )
        visit(mod, fn, functions[mod], hook=True)
    return seen


def _resets(fn, name):
    """Only direct writes to the module binding count, never a local shadow."""
    # Let Python resolve parameters, assignments and imports that shadow the
    # module name, including bindings later in the body.
    table = symtable.symtable(ast.unparse(fn), "<reset>", "exec").get_children()[0]
    if name not in table.get_identifiers() or not table.lookup(name).is_global():
        return False
    for stmt in _straight_line(fn.body):
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value is not None:
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return True
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            method = stmt.value.func
            if (
                isinstance(method, ast.Attribute)
                and method.attr in ("clear", "cache_clear")
                and isinstance(method.value, ast.Name)
                and method.value.id == name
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
cache, (pending, count) = {}, ([], 0)
"""

_SELF_TEST_HOOKS = """
def reset_now(): pass
def reset_later(): pass
def reset_in_handler(): pass
def reset_in_helper(): pass
def reset_shadowed(): pass
def reset_parameter(): pass
def helper(): reset_later()

def on_close(reset_parameter=lambda: None):
    reset_now()
    reset_shadowed = lambda: None
    reset_shadowed()
    reset_parameter()
    def helper():
        reset_in_helper()
    helper()
    if enabled:
        reset_later()
    button.clicked.connect(lambda: reset_later())
    def on_click():
        reset_later()

def on_open():
    def handler():
        reset_in_handler()
    return handler

def deferred_reset():
    def later():
        cache.clear()

def shadowed_reset():
    cache = {}
    cache.clear()

def conditional_reset():
    if enabled:
        cache.clear()

def unreachable_reset():
    try:
        return
    finally:
        pass
    cache.clear()

def normal_reset():
    try:
        pass
    except Exception:
        pass
    else:
        cache.clear()

def final_reset():
    try:
        return
    finally:
        cache.clear()
"""


def _self_test():
    """Regression cases for the probe itself, on small made-up modules."""
    found = discover([("t", "t.py", ast.parse(_SELF_TEST_STATE))])
    if set(found) != {"t:in_try", "t:in_if", "t:cache", "t:pending"}:
        return "self-test: wrong module-level containers in if/try or unpacking"
    functions = _functions([("t", "t.py", ast.parse(_SELF_TEST_HOOKS))])
    reachable = _reachable_from_hooks(functions, (("t", "on_close"), ("t", "on_open")))
    expected = ("reset_now", "reset_in_handler", "reset_in_helper")
    if any(functions["t"][name] not in reachable for name in expected):
        return "self-test: a reset called directly by a profile hook was not found"
    for name in ("reset_later", "reset_shadowed", "reset_parameter"):
        if functions["t"][name] in reachable:
            return "self-test: %s counted as a reachable reset" % name
    for name in ("normal_reset", "final_reset"):
        if not _resets(functions["t"][name], "cache"):
            return "self-test: %s missed a normal-path reset" % name
    for name in (
        "deferred_reset",
        "shadowed_reset",
        "conditional_reset",
        "unreachable_reset",
    ):
        if _resets(functions["t"][name], "cache"):
            return "self-test: %s counted as a module cache reset" % name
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
            errors.append(
                "%s: give a reason (or, for PROFILE, the reset function)" % key
            )
            continue
        if scope != PROFILE or key not in found:
            continue
        mod, name = key.split(":")
        fn = functions.get(mod, {}).get(detail)
        if not isinstance(fn, ast.FunctionDef):
            errors.append(
                "%s: reset function %s() not found in %s" % (key, detail, mod)
            )
        elif not _resets(fn, name):
            errors.append("%s: %s() does not reset %s" % (key, detail, name))
        elif fn not in reachable:
            errors.append(
                "%s: cannot verify an unconditional call to %s() from "
                "profile_hooks._on_profile_close or _on_profile_did_open"
                % (key, detail)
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
        % (
            len(STATE),
            counts[PROCESS],
            counts[KEYED],
            counts[PROFILE],
            counts[UNREVIEWED],
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
