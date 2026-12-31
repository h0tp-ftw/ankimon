"""What the Team page is told about XP Share and the rotation, and its wording."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from Ankimon.ankimon_profile_web import profile_data

ROOT = Path(__file__).resolve().parents[1]
TEAM = ROOT / "src" / "Ankimon" / "ankimon_profile_web"


def _team_data(monkeypatch, settings):
    db = SimpleNamespace(get_team=list, get_main_pokemon=lambda: None)
    monkeypatch.setattr(profile_data, "services", SimpleNamespace(db=db))
    return profile_data.ProfileData("", None, settings, None).get_team_data()


@pytest.mark.parametrize(
    "saved, mode, key",
    [
        ({}, "classic", "9"),
        (
            {"trainer.xp_share_mode": "oras", "controls.team_cycle_key": "8"},
            "oras",
            "8",
        ),
        ({"controls.team_cycle_key": ""}, "classic", ""),
    ],
)
def test_page_knows_the_xp_share_mode_and_the_rotation_key(
    monkeypatch, saved, mode, key
):
    data = _team_data(monkeypatch, saved)
    assert (data["xp_share_mode"], data["team_cycle_key"]) == (mode, key)


def test_unreadable_settings_fall_back_to_the_defaults(monkeypatch):
    class Broken:
        def get(self, *_args):
            raise RuntimeError("locked")

    data = _team_data(monkeypatch, Broken())
    assert (data["xp_share_mode"], data["team_cycle_key"]) == ("classic", "9")
    assert (data["xp_share"], data["team_cycle_count"]) == (None, 3)


def test_released_holder_is_nobody_but_an_unreadable_one_is_kept(monkeypatch):
    """The next Save Team stores what the page was told, so it must not lose a
    holder only because the save could not be read for a moment."""

    def locked(_id):
        raise RuntimeError("locked")

    def holder(get_pokemon):
        db = SimpleNamespace(
            get_team=list, get_main_pokemon=lambda: None, get_pokemon=get_pokemon
        )
        monkeypatch.setattr(profile_data, "services", SimpleNamespace(db=db))
        settings = {"trainer.xp_share": "abc"}
        data = profile_data.ProfileData("", None, settings, None).get_team_data()
        return data["xp_share"], data["xp_share_info"]

    assert holder(lambda _id: None) == (None, None)
    assert holder(locked) == ("abc", None)


def test_type_chart_covers_every_type_and_has_a_label_color():
    script = (TEAM / "team.js").read_text(encoding="utf-8")
    types = re.findall(
        r"'(\w+)'", script[script.index("const TYPES") : script.index("];")]
    )
    chart = script[script.index("const TYPE_FX") : script.index("const damage")]
    rows = dict(re.findall(r"^        (\w+): \{(.*?)\},?$", chart, re.MULTILINE))
    assert len(types) == 18 and list(rows) == types
    assert {t for row in rows.values() for t in re.findall(r"(\w+):", row)} <= set(
        types
    )
    css = (ROOT / "src/Ankimon/web/pixel-ui.css").read_text(encoding="utf-8")
    colors = set(re.findall(r"--type-(\w+): #", css)) - {"ink", "paper"}
    assert {t.lower() for t in types} == colors


def test_matchups_has_a_top_right_type_order_stepper():
    page = (TEAM / "team.html").read_text(encoding="utf-8")
    css = (TEAM / "team.css").read_text(encoding="utf-8")
    script = (TEAM / "team.js").read_text(encoding="utf-8")
    header_start = page.index('<div class="save-actions">')
    header = page[header_start : page.index("</header>", header_start)]
    assert 'id="matchup-order"' in header
    assert 'px-stepper' in header
    assert 'class="px-arrow previous"' in header
    assert 'class="px-arrow next"' in header
    assert 'aria-label="Type order"' in header
    assert 'px-heading' not in header
    assert 'matchup-tools' not in page
    assert re.search(r"\.save-actions\s*\{[^}]*align-items:\s*center", css)
    assert "$('matchup-order').classList.toggle('hidden', tab !== 'matchups')" in script
    assert "$('matchup-order-choice').value = state.matchupOrder" in script
    assert "if (dy < 0 && from.matches('.foe')) return document.querySelector(" in script
    mobile = css[css.index("@media (max-width: 760px)") :]
    assert re.search(r"\.top-bar\s*\{[^}]*display:\s*grid", mobile)
    assert re.search(r"\.save-actions\s*\{[^}]*flex-wrap:\s*nowrap", mobile)
    assert re.search(r"\.nav-switcher\s*\{[^}]*width:\s*fit-content", mobile)
    assert re.search(r"\.nav-trigger\s*\{[^}]*width:\s*auto", mobile)
    assert re.search(r"\.nav-trigger h1\s*\{[^}]*flex:\s*0 0 auto", mobile)
    narrow = css[css.index("@media (max-width: 420px)") :]
    assert re.search(r"\.top-bar\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)", narrow)
    assert re.search(r"\.nav-switcher\s*\{[^}]*grid-row:\s*1", narrow)
    assert re.search(r"\.nav-switcher\s*\{[^}]*width:\s*fit-content", narrow)
    assert re.search(r"\.nav-trigger\s*\{[^}]*width:\s*auto", narrow)
    assert re.search(r"\.nav-trigger h1\s*\{[^}]*flex:\s*0 0 auto", narrow)
    assert re.search(r"\.save-actions\s*\{[^}]*grid-row:\s*2", narrow)
    assert re.search(
        r'<select[^>]*id="matchup-order-choice"[^>]*>.*?'
        r'<option value="favorability">Favorability</option>.*?'
        r'<option value="alphabetical">Alphabetical</option>',
        header,
        re.DOTALL,
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js runs the page's code")
def test_arena_places_the_team_and_sorts_the_types():
    """Runs the shipped chart for Charizard, Wartortle, Pikachu and an empty slot."""
    script = (TEAM / "team.js").read_text(encoding="utf-8")
    chart = script[
        script.index("const TYPES") : script.index("// ---------------- What")
    ]
    team = (
        "[{types: ['Fire', 'Flying']}, {types: ['Water']}, null, {types: ['Electric']}]"
    )
    code = f"""
        const state = {{team: {team}, foe: null}};{chart}
        const favored = arenas();
        const rows = favored.map((type) => [type, fighters().map((m) => matchup(m, type))]);
        const open = currentFoe();
        setMatchupOrder('alphabetical');
        const alphabetical = arenas();
        const retained = currentFoe();
        state.foe = null;
        const reopened = currentFoe();
        stepMatchupOrder(-1);
        const steppedBack = state.matchupOrder;
        stepMatchupOrder(1);
        const steppedForward = state.matchupOrder;
        console.log(JSON.stringify({{
            rows, open, favored, alphabetical, retained, reopened, steppedBack, steppedForward
        }}));
    """
    result = subprocess.run(
        ["node", "-e", code], capture_output=True, text=True, check=True
    )
    answer = json.loads(result.stdout)
    rows = dict(answer["rows"])
    # What each one takes: 4x, 2x, 1x, 1/2, 1/4 and nothing at all.
    assert [m["takes"] for m in rows["Rock"]] == [4, 1, 1]
    assert [m["takes"] for m in rows["Electric"]] == [2, 2, 0.5]
    assert [m["takes"] for m in rows["Grass"]] == [0.25, 2, 1]
    assert [m["takes"] for m in rows["Ground"]] == [0, 1, 2]
    # Deep in the ground, in it, level, and one step up for each good thing.
    assert [m["height"] for m in rows["Rock"]] == [0, 3, 2]
    assert [m["height"] for m in rows["Electric"]] == [1, 1, 3]
    assert [m["height"] for m in rows["Grass"]] == [4, 1, 2]
    # The best arena comes first and opens first, and the worst comes last.
    worth = [sum(m["height"] - 2 for m in team) for _type, team in answer["rows"]]
    assert len(worth) == 18 and worth == sorted(worth, reverse=True)
    assert worth[0] > 0 > worth[-1] and answer["open"] == answer["rows"][0][0]
    assert answer["favored"] == [type for type, _team in answer["rows"]]
    assert answer["alphabetical"] == sorted(answer["alphabetical"])
    assert answer["retained"] == answer["open"]
    assert answer["reopened"] == answer["open"]
    assert answer["steppedBack"] == "favorability"
    assert answer["steppedForward"] == "alphabetical"


def test_guides_name_the_controls_as_the_page_does():
    """The player guides send people to these controls by name."""
    page = (TEAM / "team.html").read_text(encoding="utf-8")
    assert re.search(r'id="rotation-label">Rotation</span>', page)
    for guide in (
        "src/Ankimon/config.md",
        "src/Ankimon/lang/setting_description.json",
        "assets/HelpInfos/HelpInfos.html",
        "docs/reviewer-battle-actions.md",
    ):
        assert "Team Rotation" not in (ROOT / guide).read_text(encoding="utf-8"), guide
