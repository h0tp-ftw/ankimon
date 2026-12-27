"""The AnkiSync window stays on the pixel UI and matches what Python sends."""

import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
PAGE, STYLE, SCRIPT = (
    (ADDON / "ankisync_web" / f"ankisync.{kind}").read_text(encoding="utf-8")
    for kind in ("html", "css", "js")
)
PYTHON = "".join(
    (ADDON / name).read_text(encoding="utf-8")
    for name in ("pyobj/ankiweb_sync.py", "gui_presenter.py")
)


def test_page_only_does_layout():
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", STYLE), "Colors are in pixel-ui.css"
    assert "http" not in PAGE + STYLE + SCRIPT


def test_page_never_reads_a_name_as_html():
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML", SCRIPT)


def test_page_has_a_layout_for_every_step_that_python_sends():
    layouts = SCRIPT.split("const layouts = {", 1)[1].split("\n    };", 1)[0]
    steps = set(re.findall(r"^        (\w+)(?:: \(|\()", layouts, re.M))
    assert steps == {"menu", "words", "join", "compare", "history", "ask"}
    sent = set(re.findall(r'(?:step=|"step": )"(\w+)"', PYTHON))
    assert sent == steps


def test_page_marks_a_problem_only_in_the_ways_it_knows():
    tones = set(re.findall(r'"?tone"?(?:: |=)"(\w+)"', PYTHON))
    assert tones == set(re.findall(r"step\.tone === '(\w+)'", SCRIPT))
