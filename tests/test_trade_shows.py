"""The shows at the end of a trade (ankimon_pc_web/trade_shows). engine.js says how one is made."""

import re
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[1] / "src/Ankimon/ankimon_pc_web/trade_shows"
SHOWS = sorted(path.stem for path in FOLDER.glob("*.js") if path.stem != "engine")


def test_every_show_has_its_turn():
    script = (FOLDER.parent / "trade.js").read_text(encoding="utf-8")
    listed = re.findall(r"'([\w-]+)'", re.search(r"const ENDINGS = \[(.*?)\]", script, re.S)[1])
    assert sorted(listed) == SHOWS


@pytest.mark.parametrize("name", SHOWS)
def test_a_show_keeps_to_the_rules(name):
    script = (FOLDER / f"{name}.js").read_text(encoding="utf-8")
    assert re.findall(r"TradeShow\.add\('([\w-]+)'", script) == [name]
    length = int(re.search(r"\blength: (\d+)", script)[1])
    assert 4000 <= length <= 7000, "It is an ending, and not a film."
    assert re.search(r"\bstill\b", script), "Nothing would stay behind the words."
    # The engine turns the clock, and takes everything away when the pop-up closes.
    for word in ("setTimeout", "setInterval", "requestAnimationFrame", "Math.random", "Date.now"):
        assert word not in script, word
    for word in ("document.", "fetch(", "new Image", "import(", "localStorage", "http"):
        assert word not in script, word
