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
    assert {t.lower() for t in types} == set(
        re.findall(r'\[data-type="(\w+)"\] \{ --type', css)
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js runs the page's code")
def test_matchups_count_the_team():
    """Runs the shipped chart. Charizard, Wartortle and Pikachu, by their types."""
    script = (TEAM / "team.js").read_text(encoding="utf-8")
    chart = script[
        script.index("const TYPES") : script.index("// ---------------- What")
    ]
    team = (
        "[{types: ['Fire', 'Flying']}, {types: ['Water']}, null, {types: ['Electric']}]"
    )
    code = f"const state = {{team: {team}}};{chart}"
    result = subprocess.run(
        ["node", "-e", code + "console.log(JSON.stringify(matchups()))"],
        capture_output=True,
        text=True,
        check=True,
    )
    rows = {r.pop("type"): list(r.values()) for r in json.loads(result.stdout)}
    # [strong against, weak to, resists]
    assert rows["Rock"] == [1, 1, 0]
    assert rows["Electric"] == [0, 2, 1]
    assert rows["Water"] == [1, 1, 1]
    assert rows["Ground"] == [1, 1, 1]  # Flying is immune to it.
    assert rows["Grass"] == [1, 1, 1]
    assert "Dragon" not in rows, "a type that affects nobody must be left out"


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
