"""The sprite settings and sprite addresses that the windows and web pages share."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from Ankimon.functions import sprite_functions
from Ankimon.functions.sprite_settings import (
    dex_sprite_mode,
    sprite_type,
    sprites_animated,
    sprites_shown,
)

ADDON = Path(__file__).resolve().parents[1] / "src/Ankimon"
SHOWN, ANIMATED = "gui.show_sprites_across_ankimon", "gui.gif_in_collection"


@pytest.mark.parametrize("settings", [None, {}])
def test_sprites_are_shown_and_move_by_default(settings):
    assert sprites_shown(settings)
    assert sprites_animated(settings)
    assert sprite_type(settings) == "gif"


def test_a_changed_setting_counts_at_once():
    settings = {SHOWN: True, ANIMATED: True}
    settings.update({SHOWN: False, ANIMATED: False})
    assert not sprites_shown(settings)
    assert not sprites_animated(settings)
    assert sprite_type(settings) == "png"


@pytest.mark.parametrize(
    ("settings", "mode"),
    [
        (None, "static"),
        ({}, "animated"),
        ({ANIMATED: False}, "static"),
        ({ANIMATED: False, "pokedex_v2.spriteMode": "animated"}, "animated"),
        (
            {"pokedex_v2.spriteMode": "animated", "ankidex.spriteMode": "static"},
            "static",
        ),
    ],
)
def test_the_ankidex_mode_falls_back_to_the_old_one_then_the_setting(settings, mode):
    assert dex_sprite_mode(settings) == mode


@pytest.mark.parametrize(
    ("path", "trimmed"),
    [
        (
            r"C:\Anki\addons21\1\user_files\sprites\front_default\1.png",
            "user_files/sprites/front_default/1.png",
        ),
        (
            "/a/addon_sprites/pokemon/front_default/20001.png",
            "addon_sprites/pokemon/front_default/20001.png",
        ),
        ("/somewhere/else.png", None),
    ],
)
def test_a_sprite_path_is_trimmed_to_the_part_inside_the_addon(path, trimmed):
    assert sprite_functions.path_in_addon(path) == trimmed


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_the_web_pages_and_the_addon_agree_where_sprites_are(monkeypatch):
    monkeypatch.setattr(sprite_functions, "pkmnimgfolder", "../user_files/sprites")
    monkeypatch.setattr(sprite_functions, "OWN_SPRITES", "../addon_sprites/pokemon")
    ids = [25, 20000, 20001, *sprite_functions._GIF_NAMES]
    script = f"""
{(ADDON / "web/pokemon-sprites.js").read_text(encoding="utf-8")}
const ids = {json.dumps(ids)};
console.log(JSON.stringify(ids.flatMap(id => ['', 'shiny/'].map(folder => [
    pokemonSprite(id, folder), pokemonSprite(id, folder, true),
    animatedSprite(pokemonSprite(id, folder)),
]))));
"""
    result = subprocess.run(
        ["node", "-e", script], check=True, capture_output=True, text=True
    )
    expected = []
    for id_ in ids:
        for shiny in (False, True):
            still, moving = (
                sprite_functions._path_format(False, id_, gif, shiny, False)
                for gif in (False, True)
            )
            expected.append([still, moving, moving])
    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize(
    ("page", "script"),
    [
        ("ankidex/ankidex.html", "ankidex.js"),
        ("ankimon_profile_web/team.html", "team.js"),
        ("ankimon_items_web/shop.html", "shop.js"),
        ("ankimon_items_web/settings.html", "settings.js"),
    ],
)
def test_pages_load_the_shared_script_before_their_own(page, script):
    html = (ADDON / page).read_text(encoding="utf-8")
    shared = html.index('<script src="../web/pokemon-sprites.js?v=')
    assert shared < html.index(f'<script src="{script}?v=')
