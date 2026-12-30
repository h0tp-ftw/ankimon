"""Stored-XSS regressions for the Profile, Team, PC, and Mobile History screens.

These pages consume values that can originate in an imported SQLite save.  Keep
the tests close to the JavaScript sinks so a future template refactor cannot
quietly reintroduce raw attribute interpolation or ``innerHTML`` rendering.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROFILE_JS = ROOT / "src" / "Ankimon" / "ankimon_profile_web" / "profile.js"
TEAM_JS = ROOT / "src" / "Ankimon" / "ankimon_profile_web" / "team.js"
PC_JS = ROOT / "src" / "Ankimon" / "ankimon_pc_web" / "pc.js"
HISTORY_JS = ROOT / "src" / "Ankimon" / "ankimon_mobile_web" / "history.js"
NODE = shutil.which("node")


def _function_block(source: str, name: str, next_name: str) -> str:
    start = source.index(f"function {name}(")
    end = source.index(f"function {next_name}(", start)
    return source[start:end]


def test_team_escapes_text_and_quoted_attributes():
    """Quotes must be escaped too: text-node serialisation alone is unsafe in
    ``src``, ``alt``, and ``data-*`` attributes built with template strings.
    """

    helper = _function_block(TEAM_JS.read_text(encoding="utf-8"), "esc", "num")

    assert re.search(r"replace\(/\[&<>\"'\]/g", helper)
    for entity in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;"):
        assert entity in helper
    assert "document.createElement" not in helper
    assert ".innerHTML" not in helper


@pytest.mark.skipif(NODE is None, reason="Node.js is required for the JavaScript proof")
def test_shipped_escape_helper_blocks_attribute_breakout():
    """Execute the exact shipped helper against a quote-breakout payload."""

    source = TEAM_JS.read_text(encoding="utf-8")
    helper = _function_block(source, "esc", "num").strip()
    payload = "\"><img src=x onerror=globalThis.pwned=1 data-test='"
    expected = "&quot;&gt;&lt;img src=x onerror=globalThis.pwned=1 data-test=&#39;"
    probe = """
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const esc = vm.runInNewContext(`(${input.helper})`);
process.stdout.write(esc(input.payload));
"""
    result = subprocess.run(
        [NODE, "-e", probe],
        input=json.dumps({"helper": helper, "payload": payload}),
        text=True,
        capture_output=True,
        check=True,
    )

    assert result.stdout == expected


def test_profile_never_builds_html_from_a_string():
    """Names and image paths are set as DOM properties, so nothing needs escaping.

    ``harness.checks.probe_real_profile`` shows a hostile name in the real page.
    """
    source = PROFILE_JS.read_text(encoding="utf-8")
    # The note of a gift comes from a server.
    gift = PROFILE_JS.with_name("gift.js").read_text(encoding="utf-8")

    shows = "".join(
        path.read_text(encoding="utf-8")
        for path in sorted(PROFILE_JS.with_name("gift_shows").glob("*.js"))
    )

    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert sink not in source + gift + shows
    assert "element.textContent = text" in source


def test_pc_builds_its_page_without_html():
    """Nicknames, item names and moves can all come from an imported save or a trade."""
    source = PC_JS.read_text(encoding="utf-8")
    others = "".join(
        PC_JS.with_name(name).read_text(encoding="utf-8")
        for name in ("evolution.js", "trade.js")
    ) + "".join(
        path.read_text(encoding="utf-8")
        for path in sorted((PC_JS.parent / "trade_shows").glob("*.js"))
    )

    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert sink not in source + others
    assert "node.textContent = value" in source


def test_team_escapes_every_value_from_the_save():
    source = TEAM_JS.read_text(encoding="utf-8")

    assert 'src="${esc(spriteUrl(m))}"' in source
    # A name, level, id or localized type label in a template must go through
    # esc(). Text set with textContent, such as the dialogue box, needs nothing.
    templates = re.findall(r"`[^`]*<[^`]*`", source)
    assert templates
    raw = [
        value
        for template in templates
        for value in re.findall(r"\$\{([^{}]*)\}", template)
        if re.search(r"\.(n|l|id|ti|types|sprite)\b", value) and "esc(" not in value
    ]
    assert not raw, f"escape these values: {raw}"
    assert "${esc(label || type)}" in source  # A localized type
    assert 'data-pick="${esc(' in source  # A sentence with the name in it


@pytest.mark.skipif(NODE is None, reason="Node.js is required for the JavaScript proof")
@pytest.mark.parametrize("shiny", [False, True])
@pytest.mark.parametrize("name", ["<img src=x onerror=a=1>", "P"])
def test_team_escapes_a_name_in_a_sentence(name, shiny):
    """The tip and the line under the picker put a shiny Pokémon's name in foil, and
    never a letter of another word."""
    source = TEAM_JS.read_text(encoding="utf-8")
    code = source[source.index("function esc(") : source.index("const typeColor")]
    probe = """
const {code, name, shiny} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const box = {};
const {say, nameIn} = new Function(code + '; return {say, nameIn};')();
say(box, `Put ${nameIn({n: name, s: shiny})} in slot 2.`);
process.stdout.write(box.innerHTML);
"""
    html = subprocess.run(
        [NODE, "-e", probe],
        input=json.dumps({"code": code, "name": name, "shiny": shiny}),
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    escaped = name.replace("<", "&lt;").replace(">", "&gt;")
    assert "<img" not in html and html.count(f">{escaped}<") == shiny
    assert html.startswith("Put ") and html.endswith(" in slot 2.")


def test_history_builds_untrusted_rows_with_dom_text_nodes():
    source = HISTORY_JS.read_text(encoding="utf-8")
    render = _function_block(source, "renderHistory", "clearHistory")

    # No value from an imported history row may be reparsed as markup.
    assert ".innerHTML" not in render
    assert ".outerHTML" not in render
    assert "insertAdjacentHTML" not in render
    assert "makeElement" in render
    assert "element.textContent = String(text)" in source

    # Class names are limited to the four known outcomes; nominally numeric DB
    # fields are coerced before display even though textContent is also safe.
    assert "Object.prototype.hasOwnProperty.call(OUTCOME_META, entry.outcome)" in render
    assert "finiteNumber(entry.companion_level, 5)" in render
    assert "finiteNumber(entry.enemy_level, 5)" in render
    for field in ("xp_gained", "trainer_xp_gained", "cash_gained"):
        assert f"entry.{field}" in render
    assert "positiveNumber(rawValue)" in render


def test_history_rejects_non_array_and_non_object_payload_shapes():
    source = HISTORY_JS.read_text(encoding="utf-8")
    render = _function_block(source, "renderHistory", "clearHistory")

    assert "Array.isArray(historyList) ? historyList : []" in render
    assert "if (!entry || typeof entry !== 'object') return;" in render


@pytest.mark.skipif(NODE is None, reason="Node.js is required for the DOM proof")
def test_history_payloads_remain_text_and_numeric_fields_are_coerced():
    """Drive the shipped renderer with hostile imported database values.

    The tiny DOM fake deliberately has no HTML parser: if the renderer regresses
    to ``innerHTML`` the probe fails, while text-node rendering records the
    payload literally and creates no attacker-selected element.
    """

    probe = r"""
const fs = require('fs');
const vm = require('vm');

class FakeClassList {
    add() {}
    remove() {}
}

class FakeNode {
    constructor(tag, text = '') {
        this.tagName = tag.toUpperCase();
        this.className = '';
        this.children = [];
        this._text = String(text);
        this.classList = new FakeClassList();
        this.dataset = {};
    }
    set textContent(value) {
        this._text = String(value);
        this.children = [];
    }
    get textContent() {
        return this._text + this.children.map((child) => child.textContent).join('');
    }
    get childNodes() { return this.children; }
    appendChild(child) { this.children.push(child); return child; }
    replaceChildren(...children) { this.children = children; this._text = ''; }
}

const elements = {
    'history-empty': new FakeNode('div'),
    'history-list': new FakeNode('div'),
};
const document = {
    createElement: (tag) => new FakeNode(tag),
    createTextNode: (text) => new FakeNode('#text', text),
    getElementById: (id) => elements[id] || null,
    body: new FakeNode('body'),
};
const context = {
    document,
    window: {},
    qt: { webChannelTransport: {} },
    QWebChannel: function () {},
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(0, 'utf8'), context);

context.renderHistory([
    {
        outcome: 'caught\" onclick=globalThis.outcomePwned=1',
        companion_name: '<img src=x onerror=globalThis.namePwned=1>',
        enemy_name: '<svg onload=globalThis.enemyPwned=1>',
        companion_level: '<img src=x onerror=globalThis.levelPwned=1>',
        enemy_level: '\"><script>globalThis.enemyLevelPwned=1</script>',
        xp_gained: '<img src=x onerror=globalThis.rewardPwned=1>',
        trainer_xp_gained: 'Infinity',
        cash_gained: '\"><svg onload=globalThis.cashPwned=1>',
        timestamp: '<img src=x onerror=globalThis.timePwned=1>',
    },
    {
        outcome: 'caught', companion_name: 'Pikachu', enemy_name: 'Eevee',
        companion_shiny: true,
        companion_level: '7', enemy_level: 8,
        xp_gained: '10', trainer_xp_gained: 20, cash_gained: '30',
        timestamp: 1,
    },
]);

function walk(node, found = []) {
    found.push({ tag: node.tagName, className: node.className, text: node.textContent });
    node.children.forEach((child) => walk(child, found));
    return found;
}
const list = elements['history-list'];
process.stdout.write(JSON.stringify({
    nodes: walk(list),
    text: list.textContent,
    rows: list.children.length,
    sentences: list.children.map((row) => row.sentence
        .map((part) => (part.className ? `<${part.className}>` : '') + (part.textContent ?? part)).join('')),
    levels: walk(list).filter((node) => node.className === 'number level').map((node) => node.text),
    rewards: walk(list).filter((node) => /^number( trainer-xp)?( none)?$/.test(node.className)).map((node) => node.text),
}));
"""
    result = subprocess.run(
        [NODE, "-e", probe],
        input=HISTORY_JS.read_text(encoding="utf-8"),
        text=True,
        capture_output=True,
        check=True,
    )
    rendered = json.loads(result.stdout)

    assert rendered["rows"] == 2
    assert all(
        node["tag"] not in {"IMG", "SVG", "SCRIPT"} for node in rendered["nodes"]
    )
    assert all("outcomePwned" not in node["className"] for node in rendered["nodes"])
    classes = {node["className"] for node in rendered["nodes"]}
    assert "history-item px-row outcome-caught" in classes
    assert "outcome-badge badge-caught px-name" in classes
    assert "Caught" in rendered["text"]
    assert "<img src=x onerror=globalThis.namePwned=1>" in rendered["text"]
    assert "<svg onload=globalThis.enemyPwned=1>" in rendered["text"]
    # The dialogue box gets the same nodes. A shiny Pokémon's name is in foil there too.
    assert rendered["sentences"] == [
        (
            "<img src=x onerror=globalThis.namePwned=1> (Lv 5) met a wild "
            "<svg onload=globalThis.enemyPwned=1> (Lv 5)."
        ),
        "You caught the wild Eevee (Lv 8) with <px-shiny>Shiny Pikachu (Lv 7).",
    ]
    # Text where a level belongs falls back to 5; numbers are kept.
    assert rendered["levels"] == ["5", "5", "7", "8"]
    assert "rewardPwned" not in rendered["text"]
    assert rendered["rewards"] == ["–", "–", "–", "+10", "+20", "+30¥"]


@pytest.mark.skipif(NODE is None, reason="Node.js is required for the JavaScript proof")
@pytest.mark.parametrize(
    ("static", "animated"),
    [
        ("327.png", "327.gif"),
        ("spinda/abcdefab.png", "spinda/abcdefab.gif"),
        ("spinda/abcde925.png", "spinda/abcde925.gif"),
        ("shiny/925.png", "shiny/925-four.gif"),
        ("10257.png", "925.gif"),
    ],
)
def test_team_animation_falls_back_to_its_own_static_sprite(static, animated):
    """A missing animation shows the static sprite, then the placeholder."""
    source = TEAM_JS.read_text(encoding="utf-8")
    start = source.index("const GIF_NAMES")
    code = source[start : source.index("function num(", start)]
    base = "../user_files/sprites/front_default/"
    probe = """
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const FALLBACK = input.base + '0.png';
const state = { spriteMode: 'animated' };
const [url, attributes] = new Function('FALLBACK', 'state', 'stub',
    input.code + '; return [spriteUrl(stub), spriteFallback(stub)];'
)(FALLBACK, state, { sprite: input.sprite });
const image = { src: url, dataset: { still: /data-still="([^"]*)"/.exec(attributes)[1] } };
const failed = new Function(/onerror="([^"]*)"/.exec(attributes)[1]);
image.onerror = failed;
const shown = [url];
while (image.onerror && shown.length < 9) { failed.call(image); shown.push(image.src); }
process.stdout.write(JSON.stringify(shown));
"""
    result = subprocess.run(
        [NODE, "-e", probe],
        input=json.dumps({"code": code, "base": base, "sprite": base + static}),
        text=True,
        capture_output=True,
        check=True,
    )
    assert json.loads(result.stdout) == [
        base.replace("front_default", "front_default_gif") + animated,
        base + static,
        base + "0.png",
    ]
