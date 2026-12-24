"""Static checks for rules that AGENTS.md used to state only in prose.

Each test reads source or data and needs no Anki, Qt or network. A failure
message says what the rule is and why it exists.
"""

import ast
import graphlib
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "Ankimon"
ENGINE = SRC / "poke_engine"

# Code that runs on every card review. Static data must come from the caches
# built at startup, never from a file read mid-review.
REVIEW_PATH = (
    "battle_loop.py",
    "card_hooks.py",
    "pyobj/reviewer_obj.py",
    "functions/encounter_functions.py",
)


def _addon_files(*suffixes):
    for path in SRC.rglob("*"):
        rel = path.relative_to(SRC).parts
        if rel[0] in ("user_files", "poke_engine") or "__pycache__" in rel:
            continue
        if path.suffix in suffixes and path.is_file():
            yield path


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_encounter_prerequisites_form_a_dag():
    """A cycle in the prerequisite chains makes the species impossible to unlock."""
    from Ankimon.functions import encounter_data

    graph = {}
    for species, required in encounter_data.PREREQUISITES.items():
        if isinstance(required, tuple) and required[0] == "OR":
            required = required[1]
        graph[species] = set(required)
    try:
        tuple(graphlib.TopologicalSorter(graph).static_order())
    except graphlib.CycleError as e:
        raise AssertionError(f"PREREQUISITES has a cycle: {e.args[1]}") from None


def test_no_backdrop_blur_in_web_views():
    """backdrop-filter: blur() makes QWebEngine flicker under the Windows DWM compositor."""
    pattern = re.compile(r"backdrop-filter\s*:[^;\"'}]*blur\(")
    bad = []
    for path in _addon_files(".css", ".html", ".js", ".py"):
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
        ):
            if pattern.search(line):
                bad.append(f"{path.relative_to(SRC)}:{lineno}")
    assert not bad, "backdrop-filter blur flickers on Windows:\n" + "\n".join(bad)


# Helpers the review path calls, as (module, Class.method or function). These
# modules also run startup code that may read files, so only the named
# function is checked.
REVIEW_PATH_HELPERS = (("pyobj/translator.py", "Translator.translate"),)


def _file_reads(node, where):
    bad = []
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        fn = call.func
        name = (
            fn.id
            if isinstance(fn, ast.Name)
            else fn.attr
            if isinstance(fn, ast.Attribute)
            else None
        )
        if name in ("open", "read_text", "read_bytes") or (
            name == "load"
            and isinstance(fn, ast.Attribute)
            and getattr(fn.value, "id", None) == "json"
        ):
            bad.append(f"{where}:{call.lineno} {name}()")
    return bad


def _find_def(tree, qualname):
    scope = tree.body
    found = None
    for part in qualname.split("."):
        found = next(
            n
            for n in scope
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == part
        )
        scope = found.body
    return found


def test_review_path_reads_no_files():
    """A disk read in the review path stalls every card. Use the startup caches
    (search_pokedex_by_id, _get_learnset_moves) instead."""
    bad = []
    for rel in REVIEW_PATH:
        bad += _file_reads(_tree(SRC / rel), rel)
    for rel, qualname in REVIEW_PATH_HELPERS:
        bad += _file_reads(_find_def(_tree(SRC / rel), qualname), f"{rel} {qualname}")
    assert not bad, "file reads in the review path:\n" + "\n".join(bad)


# Functions that another add-on replaces with its own, as (module, Class.method or
# function): the parameters that its replacement takes. Onigiri's HUD does this.
REPLACED_BY_ADD_ONS = {
    (
        "functions/drawing_utils.py",
        "tooltipWithColour",
    ): "msg, color, x=0, y=20, xref=1, parent=None, width=0, height=0, centered=False",
    (
        "pyobj/reviewer_obj.py",
        "Reviewer_Manager.update_life_bar",
    ): "self, reviewer, card, ease",
}


def test_functions_that_add_ons_replace_keep_their_parameters():
    """An argument that the replacement doesn't know is an error in every review
    (#1289, #1290). Send new data along in one that it has, as BattleLog does."""
    for (module, name), parameters in REPLACED_BY_ADD_ONS.items():
        args = _find_def(_tree(SRC / module), name).args
        for arg in ast.walk(args):
            if isinstance(arg, ast.arg):
                arg.annotation = None  # A type hint changes nothing for a caller.
        found = ast.unparse(args)
        wanted = ast.unparse(ast.parse(f"def f({parameters}): pass").body[0].args)
        assert found == wanted, f"{module}: {name}({found}) must stay ({wanted})"


def test_messages_go_through_ankimons_own_switches():
    """Onigiri puts its own function in place of ``tooltipWithColour``, and of
    ``tooltip`` in two modules. Those show all that they get, so ``show_message`` and
    ``_tell`` leave out what the player turned off."""
    bad = []
    for path in _addon_files(".py"):
        rel = path.relative_to(SRC).as_posix()
        tree = _tree(path)
        if rel != "functions/drawing_utils.py":
            for node in ast.walk(tree):
                names = [getattr(node, "id", None), getattr(node, "attr", None)]
                if isinstance(node, ast.ImportFrom):
                    names += [alias.name for alias in node.names]
                if "tooltipWithColour" in names:
                    bad.append(f"{rel}:{node.lineno} call show_message instead")
        if rel in ("reviewer_ui.py", "functions/encounter_functions.py"):
            allowed = {id(n) for n in ast.walk(_find_def(tree, "_tell"))}
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "id", None) == "tooltip"
                    and id(node) not in allowed
                ):
                    bad.append(f"{rel}:{node.lineno} call _tell instead")
    assert not bad, "\n".join(bad)


def _is_addon_module(name):
    """True for Ankimon or any of its modules outside the engine itself."""
    parts = name.split(".")
    return parts[0] == "Ankimon" and parts[1:2] != ["poke_engine"]


def test_fonts_are_not_registered_by_path():
    """Windows can't delete a font that Qt registered by path, so Ankimon could not
    update itself. Use fonts.register_font()."""
    bad = [
        f"{path.relative_to(SRC)}:{node.lineno}"
        for path in _addon_files(".py")
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.Attribute) and node.attr == "addApplicationFont"
    ]
    assert not bad, "Use fonts.register_font() instead:\n" + "\n".join(bad)


def test_poke_engine_imports_nothing_from_ankimon():
    """The engine is an upstream submodule; it must not depend on the add-on."""
    bad = []
    for path in ENGINE.rglob("*.py"):
        rel = path.relative_to(ENGINE)
        if rel.parts[0] == "tests":
            continue
        depth = len(rel.parts) - 1  # packages between the engine root and this file
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.ImportFrom) and node.level > depth + 1:
                bad.append(f"poke_engine/{rel}:{node.lineno}")
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                if _is_addon_module(node.module or ""):
                    bad.append(f"poke_engine/{rel}:{node.lineno}")
            elif isinstance(node, ast.Import):
                if any(_is_addon_module(alias.name) for alias in node.names):
                    bad.append(f"poke_engine/{rel}:{node.lineno}")
    assert not bad, "poke_engine reaches outside its package:\n" + "\n".join(bad)


def test_addon_never_imports_the_harness():
    """harness/ is dev-only and not shipped; the dependency runs one way."""
    bad = []
    for path in _addon_files(".py"):
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            if any(n == "harness" or n.startswith("harness.") for n in names):
                bad.append(f"{path.relative_to(SRC)}:{node.lineno}")
    assert not bad, "the shipped add-on imports harness/:\n" + "\n".join(bad)


def test_no_user_data_is_committed():
    """user_files/ holds each user's runtime data (DB, sprites, saves)."""
    import pytest

    try:
        out = subprocess.run(
            ["git", "ls-files", "src/Ankimon/user_files"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    tracked = [f for f in out.splitlines() if f != "src/Ankimon/user_files/README.txt"]
    assert not tracked, "user data is committed:\n" + "\n".join(tracked)


# Services singletons.py mirrors onto mw for other add-ons. Ankimon reads `services`.
MW_SHIMS = {"ankimon_db", "logger", "translator", "settings_obj"}


def _is_mw(node):
    return (isinstance(node, ast.Name) and node.id == "mw") or (
        isinstance(node, ast.Attribute) and node.attr == "mw"
    )


def test_addon_reads_services_not_mw():
    """mw.<service> is a back-compat mirror set in singletons.py. Reading it ties
    the code to Anki's main window, so it cannot run headless; read `services`."""
    bad = []
    for path in _addon_files(".py"):
        if path == SRC / "singletons.py":
            continue
        for node in ast.walk(_tree(path)):
            if (
                isinstance(node, ast.Attribute)
                and node.attr in MW_SHIMS
                and _is_mw(node.value)
            ):
                bad.append(f"{path.relative_to(SRC)}:{node.lineno} mw.{node.attr}")
            elif (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", None) in ("getattr", "hasattr", "setattr")
                and len(node.args) >= 2
                and _is_mw(node.args[0])
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value in MW_SHIMS
            ):
                bad.append(
                    f"{path.relative_to(SRC)}:{node.lineno} {node.func.id}(mw, {node.args[1].value!r})"
                )
    assert not bad, (
        "use services.db/logger/translator/settings instead of:\n" + "\n".join(bad)
    )


def _language_keys(path, bad):
    """The file's keys; a repeated key is reported, since JSON keeps only the last."""
    pairs = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=list)
    seen = set()
    for key, _ in pairs:
        if key in seen:
            bad.append(f"{path.name} repeats key: {key}")
        seen.add(key)
    return seen


def test_language_files_have_every_english_key():
    """A key missing from a language falls back to English, so the player sees
    mixed languages. Add every new en_text.json key to each *_text.json, once."""
    lang = SRC / "lang"
    bad = []
    english = _language_keys(lang / "en_text.json", bad)
    for path in sorted(lang.glob("*_text.json")):
        if path.name == "en_text.json":
            continue
        keys = _language_keys(path, bad)
        if missing := sorted(english - keys):
            bad.append(f"{path.name} lacks: {', '.join(missing)}")
        if extra := sorted(keys - english):
            bad.append(f"{path.name} has keys en_text.json lacks: {', '.join(extra)}")
    assert not bad, "language files out of step with en_text.json:\n" + "\n".join(bad)


def _self_calls(cls):
    return {
        n.func.attr
        for n in ast.walk(cls)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and getattr(n.func.value, "id", None) == "self"
    }


def _calls_icon_helper(cls):
    return any(
        isinstance(n, ast.Call)
        and getattr(n.func, "id", None) == "set_window_icon"
        and n.args
        and getattr(n.args[0], "id", None) == "self"
        for n in ast.walk(cls)
    )


def _missing_inline_icons(fn):
    """Check named dialogs in this function, including self.dialog assignments."""
    windows = {}
    icons = set()
    pending = list(fn.body)
    while pending:
        node = pending.pop()
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue  # A callback may reuse the same variable name.
        pending.extend(ast.iter_child_nodes(node))
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            ctor = node.value.func
            if (getattr(ctor, "id", None) or getattr(ctor, "attr", None)) in {
                "QDialog",
                "QMainWindow",
            }:
                windows[ast.unparse(node.targets[0])] = node.lineno
        if isinstance(node, ast.Call):
            if getattr(node.func, "id", None) == "set_window_icon" and node.args:
                icons.add(ast.unparse(node.args[0]))
            elif getattr(node.func, "attr", None) == "setWindowIcon":
                icons.add(ast.unparse(node.func.value))
    for name, line in windows.items():
        if name not in icons:
            yield line, name


def test_windows_use_pokeball_icon():
    """Windows shows a window's own icon in its title bar; without one it shows
    Anki's. Call set_window_icon(window) (functions/gui_functions.py) for
    subclasses and for dialogs created inside functions."""
    bad = []
    for path in _addon_files(".py"):
        for cls in ast.walk(_tree(path)):
            if isinstance(cls, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for line, name in _missing_inline_icons(cls):
                    bad.append(f"{path.relative_to(SRC)}:{line} {name}")
            if not isinstance(cls, ast.ClassDef):
                continue
            bases = {
                getattr(b, "id", None) or getattr(b, "attr", None) for b in cls.bases
            }
            calls = _self_calls(cls)
            is_window = bases & {"QDialog", "QMainWindow"} or (
                "QWidget" in bases and "setWindowTitle" in calls
            )
            if (
                is_window
                and "setWindowIcon" not in calls
                and not _calls_icon_helper(cls)
            ):
                bad.append(f"{path.relative_to(SRC)}:{cls.lineno} {cls.name}")
    assert not bad, "windows without the Poké Ball icon:\n" + "\n".join(bad)
