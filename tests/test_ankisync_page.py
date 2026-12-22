"""The AnkiSync pop-up and banner stay on the pixel UI and match what Python sends."""

import ast
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
PIXEL_UI = (ADDON / "web" / "pixel-ui.css").read_text(encoding="utf-8")
PAGE, STYLE, SCRIPT = (
    (ADDON / "ankisync_web" / f"ankisync.{kind}").read_text(encoding="utf-8")
    for kind in ("html", "css", "js")
)
CONTROLLER = (ADDON / "pyobj" / "ankiweb_sync.py").read_text(encoding="utf-8")
PRESENTER = (ADDON / "gui_presenter.py").read_text(encoding="utf-8")
BANNER = (ADDON / "pyobj" / "sync_warning.py").read_text(encoding="utf-8")


def _palette(selector):
    block = PIXEL_UI.split(selector, 1)[1].split("\n}", 1)[0]
    return dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-f]{6})\b", block))


def _constant(name):
    for node in ast.parse(BANNER).body:
        if isinstance(node, ast.Assign) and node.targets[0].id == name:
            return node.value
    raise AssertionError(f"{name} is missing")


def test_page_uses_the_shared_stylesheet_and_only_does_layout():
    assert PAGE.index("../web/pixel-ui.css") < PAGE.index("ankisync.css")
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', PAGE)
    # A one-off shade is written var(--name, <dark value>), as in pixel-ui.css.
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"var\([^()]*\)", "", STYLE))
    assert set(re.findall(r"border-radius:\s*([^;]+);", STYLE)) <= {"0"}
    assert "http" not in re.sub(r"https?://www\.w3\.org\S*", "", PAGE + STYLE + SCRIPT)


def test_page_never_reads_a_name_as_html():
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML", SCRIPT)


def test_page_has_a_layout_for_every_step_that_python_sends():
    steps = "ask setup code join compare history confirm ready menu notice".split()
    for step in steps:
        assert f'"{step}"' in CONTROLLER + PRESENTER, f"Python never sends {step}"
        assert re.search(rf"\b{step}\b", SCRIPT), f"ankisync.js ignores {step}"


def test_banner_colors_come_from_the_pixel_ui():
    dark, light = _palette(":root {"), _palette(':root[data-theme="light"] {')
    assert ast.literal_eval(_constant("ALARM")) == light["--danger"]
    themes = [ast.literal_eval(value) for value in _constant("COLORS").values]
    for colors, palette in zip(themes, (dark, light)):
        assert colors == {name: palette[name] for name in colors}
