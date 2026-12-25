"""Regression tests for EvoWindow dark-mode button contrast and species name formatting (#1333)."""

import ast
import importlib.util
import re
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SRC = _ROOT / "src"
_EVO_PATH = _SRC / "Ankimon" / "pyobj" / "evolution_window.py"


class _RecordingLayout:
    def __init__(self):
        self._items = []

    def count(self):
        return len(self._items)

    def takeAt(self, index):
        item = self._items.pop(index)
        wrapper = MagicMock()
        wrapper.widget.return_value = item
        return wrapper

    def addWidget(self, widget):
        self._items.append(widget)


class _RecordingWidget:
    def __init__(self, *args, **kwargs):
        self._stylesheet = ""
        self._layout = _RecordingLayout()

    def setStyleSheet(self, stylesheet):
        self._stylesheet = stylesheet

    def styleSheet(self):
        return self._stylesheet

    def setWindowIcon(self, *args):
        pass

    def setWindowTitle(self, *args):
        pass

    def setPixmap(self, *args):
        pass

    def setFixedSize(self, *args):
        pass

    def setMaximumWidth(self, *args):
        pass

    def setMaximumHeight(self, *args):
        pass

    def layout(self):
        return self._layout

    def setLayout(self, layout):
        self._layout = layout

    def close(self):
        pass

    def show(self):
        pass

    def hide(self):
        pass

    def setParent(self, *args):
        pass

    def deleteLater(self):
        pass


class _RecordingButton(_RecordingWidget):
    def __init__(self, text="", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._text = text
        self.clicked = MagicMock()

    def text(self):
        return self._text


@pytest.fixture(autouse=True)
def _restore_sys_modules():
    saved_modules = sys.modules.copy()
    try:
        yield
    finally:
        for key in set(sys.modules) - set(saved_modules):
            del sys.modules[key]
        sys.modules.update(saved_modules)


def _force_load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_evo_window():
    for pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
        if pkg not in sys.modules or isinstance(sys.modules[pkg], MagicMock):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod

    for name in (
        "aqt",
        "aqt.utils",
        "aqt.gui_hooks",
        "aqt.operations",
        "aqt.reviewer",
        "aqt.webview",
        "aqt.main",
        "aqt.theme",
        "PyQt6",
        "PyQt6.QtWidgets",
        "PyQt6.QtGui",
        "PyQt6.QtCore",
        "anki",
        "anki.hooks",
        "anki.collection",
        "Ankimon.singletons",
        "Ankimon.pyobj.error_handler",
        "Ankimon.pyobj.attack_dialog",
        "Ankimon.pyobj.settings",
        "Ankimon.pyobj.pokemon_obj",
        "Ankimon.pyobj.InfoLogger",
        "Ankimon.pyobj.translator",
        "Ankimon.pyobj.test_window",
        "Ankimon.pyobj.reviewer_obj",
        "Ankimon.resources",
        "Ankimon.business",
        "Ankimon.utils",
        "Ankimon.functions.pokemon_functions",
        "Ankimon.functions.battle_functions",
        "Ankimon.functions.update_main_pokemon",
        "Ankimon.functions.badges_functions",
    ):
        sys.modules[name] = MagicMock()

    aqt_qt = MagicMock()
    aqt_qt.QWidget = _RecordingWidget
    aqt_qt.QDialog = _RecordingWidget
    aqt_qt.QLabel = _RecordingWidget
    aqt_qt.QVBoxLayout = _RecordingLayout
    aqt_qt.qconnect = lambda signal, cb: signal.connect(cb)
    sys.modules["aqt.qt"] = aqt_qt

    qt_widgets = MagicMock()
    qt_widgets.QPushButton = _RecordingButton
    sys.modules["PyQt6.QtWidgets"] = qt_widgets

    pokedex_funcs = _force_load(
        "Ankimon.functions.pokedex_functions",
        _SRC / "Ankimon" / "functions" / "pokedex_functions.py",
    )
    evo_mod = _force_load("Ankimon.pyobj.evolution_window", _EVO_PATH)
    return evo_mod, pokedex_funcs


def _make_evo_window(evo_mod):
    class LocalEvoWindow(evo_mod.EvoWindow):
        def __init__(self):
            super().__init__(
                logger=MagicMock(),
                settings_obj=MagicMock(),
                main_pokemon=None,
                translator=MagicMock(),
                reviewer_obj=MagicMock(),
                test_window=MagicMock(),
                achievements={},
            )

    win = LocalEvoWindow()
    win._should_show_sprites = lambda: False
    return win


def _parse_rgb_channels(color_val: str):
    if color_val == "white":
        return (255, 255, 255)
    hex_match = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", color_val)
    if hex_match:
        h = hex_match.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))
    rgb_match = re.fullmatch(
        r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", color_val
    )
    if rgb_match:
        return tuple(int(c) for c in rgb_match.groups())
    return None


def _assert_has_light_text_color(stylesheet: str):
    assert "background-color" in stylesheet, f"Missing background-color: {stylesheet!r}"
    match = re.search(r"(?:^|[;\s])color\s*:\s*([^;]+)", stylesheet, re.IGNORECASE)
    assert match is not None, f"Dark stylesheet missing explicit text color: {stylesheet!r}"
    color_val = match.group(1).strip().lower()
    channels = _parse_rgb_channels(color_val)
    assert channels is not None and all(200 <= c <= 255 for c in channels), (
        f"Expected light text color, got {color_val!r} in {stylesheet!r}"
    )


@pytest.mark.parametrize("bad_color", ["#f00000", "#e00000", "#111111", "rgb(255, 0, 0)"])
def test_assert_has_light_text_color_rejects_non_light_colors(bad_color):
    with pytest.raises(AssertionError):
        _assert_has_light_text_color(f"background-color: rgb(44,44,44); color: {bad_color};")


def test_evo_complete_and_prompt_set_light_text_color_on_window_and_buttons():
    evo_mod, pokedex_funcs = _load_evo_window()
    pokedex_funcs.get_pretty_name_for_id = lambda pid: "Charmander" if pid == 4 else "Charmeleon"
    win = _make_evo_window(evo_mod)

    with (
        patch.object(evo_mod, "return_name_for_id", side_effect=lambda pid: "charmander" if pid == 4 else "charmeleon"),
        patch.object(evo_mod, "add_form_to_name", side_effect=lambda name, _pid: name),
    ):
        win._show_evo_complete(4, 5, b"")
        _assert_has_light_text_color(win.styleSheet())
        complete_buttons = [w for w in win.layout()._items if isinstance(w, _RecordingButton)]
        assert [b.text() for b in complete_buttons] == ["Close"]
        for btn in complete_buttons:
            _assert_has_light_text_color(btn.styleSheet())

        win._show_evolution_prompt("uuid-1", 4, 5, None, None)
        _assert_has_light_text_color(win.styleSheet())
        prompt_buttons = [w for w in win.layout()._items if isinstance(w, _RecordingButton)]
        assert [b.text() for b in prompt_buttons] == ["Evolve Pokémon", "Cancel Evolution"]
        for btn in prompt_buttons:
            _assert_has_light_text_color(btn.styleSheet())


def test_start_display_loading_and_failure_buttons_set_light_text_color():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)

    class _FailingQueryOp:
        def __init__(self, *, parent, op, success):
            self._failure = None

        def failure(self, cb):
            self._failure = cb
            return self

        def without_collection(self):
            return self

        def run_in_background(self):
            self._failure(RuntimeError("boom"))

    with patch.object(evo_mod, "QueryOp", _FailingQueryOp):
        win._start_display(lambda _col: None, lambda _res: None, 600, 530)

    _assert_has_light_text_color(win.styleSheet())
    buttons = [w for w in win.layout()._items if isinstance(w, _RecordingButton)]
    assert [b.text() for b in buttons] == ["Retry", "Close"]
    for btn in buttons:
        _assert_has_light_text_color(btn.styleSheet())


def test_all_dark_stylesheets_in_evolution_window_source_declare_light_text():
    source = _EVO_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    const_strings = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                const_strings[node.targets[0].id] = node.value.value

    checked = 0
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "setStyleSheet"
            and node.args
        ):
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                val = arg.value
            elif isinstance(arg, ast.Name) and arg.id in const_strings:
                val = const_strings[arg.id]
            else:
                continue
            if "background-color" in val:
                _assert_has_light_text_color(val)
                checked += 1
    assert checked >= 5


@pytest.mark.parametrize(
    ("pretty_result", "fallback", "expected"),
    [
        ("Charmander", "charmander", "Charmander"),
        ("Mr. Mime", "mr-mime", "Mr. Mime"),
        ("Ho-Oh", "ho-oh", "Ho-Oh"),
        ("Pokémon not found", "charmander", "Charmander"),
        ("", "charmander", "Charmander"),
        (None, "charmander", "Charmander"),
        ("charmander", "charmander", "Charmander"),
        ("mr. mime", "mr-mime", "Mr. Mime"),
        ("Pokémon not found", "mr-mime", "Mr Mime"),
        ("Pokémon not found", "farfetch'd", "Farfetch'd"),
    ],
)
def test_shown_name_formats_and_falls_back(pretty_result, fallback, expected):
    evo_mod, pokedex_funcs = _load_evo_window()
    pokedex_funcs.get_pretty_name_for_id = lambda _pid: pretty_result
    assert evo_mod._shown_name(4, fallback) == expected


def test_evolution_complete_and_rejected_messages_use_formatted_names():
    evo_mod, pokedex_funcs = _load_evo_window()
    pokedex_funcs.get_pretty_name_for_id = lambda pid: {
        4: "Charmander",
        5: "Charmeleon",
    }.get(int(pid), "Pokémon not found")

    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "individual_id": "char-uuid",
        "id": 4,
        "name": "Charmander",
        "nickname": "Charmander",
        "level": 16,
        "attacks": ["scratch"],
        "iv": {},
        "ev": {},
        "xp": 0,
    }
    mock_db.save_pokemon.return_value = True
    evo_mod.services.db = mock_db

    win = _make_evo_window(evo_mod)
    win.display_evo_complete = MagicMock()

    p = "Ankimon.pyobj.evolution_window."
    with (
        patch(p + "return_name_for_id", side_effect=lambda pid: "charmander" if int(pid) == 4 else "charmeleon"),
        patch(p + "search_pokedex", side_effect=lambda _n, k: ["Fire"] if k == "types" else {"hp": 58} if k == "baseStats" else {"0": "Blaze"}),
        patch(p + "_moves_gained_on_evolution", return_value=[]),
        patch(p + "calculate_hp", return_value=60),
        patch(p + "get_growth_rate", return_value="medium-slow"),
        patch(p + "get_base_experience", return_value=142),
        patch(p + "calculate_cp_from_dict", return_value=300),
        patch(p + "update_main_pokemon", return_value=(None, None)),
        patch(p + "check_for_badge", return_value=True),
        patch(p + "is_alive", return_value=False),
        patch(p + "get_levelup_move_for_pokemon", return_value=[]),
    ):
        # Complete layout banner text
        win._display_evo_complete_layout(4, 5, b"")
        win.logger.log.assert_called_with("game", "Charmander has evolved to Charmeleon !")

        # Evolve completion notification
        win.evolve_pokemon("char-uuid", 4, "charmander", 5, "charmeleon", None)
        win.translator.translate.assert_any_call(
            "mainpokemon_has_evolved",
            prevo_name="Charmander",
            evo_name="Charmeleon",
        )

        # Rejection notification (also verify lowercase/missing pretty-name fallback)
        win.logger.reset_mock()
        pokedex_funcs.get_pretty_name_for_id = lambda _pid: "charmander"
        win.cancel_evolution("char-uuid", "charmander")
        win.logger.log_and_showinfo.assert_called_with(
            "info",
            "Evolution rejected for Charmander. You can still evolve it anytime from the Pokémon PC.",
        )

        win.logger.reset_mock()
        pokedex_funcs.get_pretty_name_for_id = lambda _pid: "Pokémon not found"
        win.cancel_evolution("char-uuid", "charmander")
        win.logger.log_and_showinfo.assert_called_with(
            "info",
            "Evolution rejected for Charmander. You can still evolve it anytime from the Pokémon PC.",
        )
