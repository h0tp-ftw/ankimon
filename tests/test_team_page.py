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


@pytest.mark.parametrize(
    "move, verdicts",
    [
        # Each form has its own TMs, and Ditto has none.
        ("bodypress", ["cannot", "can", "cannot"]),
        ("icebeam", ["knows", "cannot", "cannot"]),
    ],
)
def test_who_in_the_team_can_learn_a_tm(monkeypatch, move, verdicts):
    team = [
        {"individual_id": "a", "id": 194, "name": "Wooper", "attacks": '["Ice Beam"]'},
        {"individual_id": "b", "id": 10253, "name": "Wooper-Paldea", "attacks": []},
        {"individual_id": "c", "id": 132, "name": "Ditto"},
    ]
    db = SimpleNamespace(
        get_team=lambda: [{"individual_id": p["individual_id"]} for p in team],
        get_pokemons_by_individual_ids=lambda _ids: team,
    )
    monkeypatch.setattr(profile_data, "services", SimpleNamespace(db=db))
    members = profile_data.ProfileData("", None, {}, None).get_tm_team(move)
    assert [member["tm"] for member in members] == verdicts


@pytest.mark.parametrize(
    "level, attacks, verdict",
    [(29, [], "can"), (30, [], "level"), (30, ["Fire Fang"], "knows")],
)
def test_no_tm_is_needed_for_a_move_that_the_level_gives(
    monkeypatch, level, attacks, verdict
):
    flareon = {"individual_id": "a", "id": 136, "name": "Flareon"}
    flareon.update(level=level, attacks=attacks)
    db = SimpleNamespace(
        get_team=lambda: [{"individual_id": "a"}],
        get_pokemons_by_individual_ids=lambda _ids: [flareon],
    )
    monkeypatch.setattr(profile_data, "services", SimpleNamespace(db=db))
    (member,) = profile_data.ProfileData("", None, {}, None).get_tm_team("firefang")
    assert member["tm"] == verdict


def test_an_unreadable_team_is_not_an_empty_one(monkeypatch):
    def locked():
        raise RuntimeError("locked")

    for get_team, answer in ((list, []), (locked, None)):
        db = SimpleNamespace(get_team=get_team)
        monkeypatch.setattr(profile_data, "services", SimpleNamespace(db=db))
        assert profile_data.ProfileData("", None, {}, None).get_tm_team("surf") == answer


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
        const rows = arenas().map((type) => [type, fighters().map((m) => matchup(m, type))]);
        console.log(JSON.stringify({{rows, open: currentFoe()}}));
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
