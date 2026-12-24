"""Plain mode's faint line stays readable in both themes, and nothing says "battling".

Plain mode (gui.hud_styling off) draws no background, and `#hud-root` is reset with
`all: initial !important`, so text colour does not inherit from Anki's card. The faint
line is explicitly black, and one rule in `create_css_for_reviewer` lightens all plain
text in dark mode.
"""

import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "Ankimon"


@pytest.fixture
def gui_module(monkeypatch):
    """Load create_gui_functions with only the stubs this test owns.

    Use ``monkeypatch.setitem`` so the module cache is restored per-test
    without snapshotting and rewriting the whole ``sys.modules`` table. This
    keeps the collection-time ``MockResources``/``MagicMock`` entries (set by
    ``restore_package_stubs`` and used by other module-scoped fixtures) intact.
    """
    pkg = types.ModuleType("_plain_status_pkg")
    pkg.__path__ = [str(SRC)]
    monkeypatch.setitem(sys.modules, "_plain_status_pkg", pkg)

    functions_pkg = types.ModuleType("_plain_status_pkg.functions")
    functions_pkg.__path__ = [str(SRC / "functions")]
    monkeypatch.setitem(sys.modules, "_plain_status_pkg.functions", functions_pkg)

    for name, path in (
        ("_plain_status_pkg.const", SRC / "const.py"),
        ("_plain_status_pkg.pixel_theme", SRC / "pixel_theme.py"),
        (
            "_plain_status_pkg.functions.create_css_for_reviewer",
            SRC / "functions" / "create_css_for_reviewer.py",
        ),
        (
            "_plain_status_pkg.functions.create_gui_functions",
            SRC / "functions" / "create_gui_functions.py",
        ),
    ):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, mod)
        spec.loader.exec_module(mod)

    return sys.modules["_plain_status_pkg.functions.create_gui_functions"]


class _Settings:
    def __init__(self, **values):
        self.values = {
            "gui.hud_enemy_status_badge": True,
            "gui.hud_owned_indicator": True,
            **values,
        }

    def get(self, key, default=None):
        return self.values.get(key, default)


def _line(gui_module, status="fighting", hp=1, owned=False):
    pokemon = types.SimpleNamespace(battle_status=status)
    battler = gui_module.Battler(pokemon, hp, 1, "", wild=True, owned=owned)
    return gui_module._plain_state(battler, _Settings())


def test_plain_faint_line_has_an_explicit_colour(gui_module):
    """The span must carry an explicit inline colour rather than relying on
    inheritance through #hud-root, which is reset by ``all: initial``."""
    html = _line(gui_module, hp=0)
    assert '<span id="pokestatus" style="color: #000000;">— FAINTED</span>' in html


def test_dark_mode_lightens_plain_text_over_that_inline_colour(gui_module):
    """Black can't be read on Anki's dark card, and only !important beats the
    inline colour of the status."""
    css = sys.modules[
        "_plain_status_pkg.functions.create_css_for_reviewer"
    ].create_css_for_reviewer
    bright = sys.modules["_plain_status_pkg.pixel_theme"].colors(True)["text-bright"]
    assert re.search(
        rf"#ankimon-hud\.night_mode \* \{{\s*color: {bright} !important;",
        css(False, True),
    )
    assert css(False, False) == ""


def test_plain_line_shows_captured_once(gui_module):
    assert _line(gui_module, hp=0, owned=True).count("[CAPTURED]") == 1
    assert _line(gui_module, owned=True).count("[CAPTURED]") == 1


@pytest.mark.parametrize("status", ["fighting", "Fighting", "", None])
def test_nothing_says_that_a_pokemon_is_only_battling(gui_module, status):
    assert _line(gui_module, status) == ""
    pokemon = types.SimpleNamespace(battle_status=status)
    assert gui_module._status(gui_module.Battler(pokemon, 1, 1, "", wild=True)) == ""
