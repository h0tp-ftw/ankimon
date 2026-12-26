"""Updating from 1.41-E or older keeps cash, trainer and settings (#1462).

Those versions kept them in Anki's ``meta.json``. The Pokémon are imported later, by the
migration dialog, but the settings are loaded before it opens.
"""

import json

import pytest

from Ankimon.pyobj import settings as settings_module
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.settings import DEFAULT_CONFIG, Settings
from Ankimon.services import services

# As 1.39 wrote it, shortened.
OLD_CONFIG = {
    "battle.card_max_time": 60,
    "battle.cards_per_round": 5,
    "controls.catch_key": "c",
    "controls.pokemon_buttons": True,
    "gui.styling_in_reviewer": False,
    "misc.gen9": True,
    "misc.language": 2,
    "trainer.cash": 54521,
    "trainer.level": 37,
    "trainer.name": "Lea",
    "trainer.team": [{"individual_id": "a"}],
    "trainer.xp": 555,
    "trainer.xp_share": "a",
}


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Start Ankimon on the same folder, as often as a test likes."""
    user_path = tmp_path / "user_files"
    user_path.mkdir()
    monkeypatch.setattr(settings_module, "addon_dir", tmp_path)
    monkeypatch.setattr(settings_module, "user_path", user_path)
    open_saves = []

    def boot():
        for db in open_saves:
            db.close()
        db = AnkimonDB(db_path=user_path / "ankimon.db")
        open_saves.append(db)
        monkeypatch.setattr(services, "db", db)
        return Settings()

    boot.addon, boot.user_files = tmp_path, user_path
    yield boot
    for db in open_saves:
        db.close()


def _old_version(start, meta):
    (start.user_files / "mypokemon.json").write_text("[]")
    (start.addon / "meta.json").write_text(json.dumps(meta))


def test_settings_of_an_old_version_are_kept(start):
    _old_version(start, {"name": "Ankimon", "mod": 1, "config": OLD_CONFIG})
    settings = start()
    for key in ("trainer.cash", "trainer.level", "trainer.name", "trainer.xp_share"):
        assert settings.get(key) == OLD_CONFIG[key]
    assert settings.get("battle.cards_per_round") == 5
    assert settings.get("misc.language") == 2
    assert settings.get("gui.hud_styling") is False
    # What Ankimon no longer knows stays behind. The team comes from team.json.
    assert not {"battle.card_max_time", "trainer.team"} & set(settings.config)


def test_an_old_default_is_not_taken_for_a_choice(start):
    """Anki stored the defaults too. Gen 7 and 8 were off, and would be missing now."""
    old_defaults = {
        "controls.key_for_opening_closing_ankimon": "Ctrl+N",
        "gui.gif_in_collection": True,
        "gui.reviewer_image_gif": False,
        "misc.gen7": False,
        "misc.gen8": False,
    }
    _old_version(start, {"config": {**OLD_CONFIG, **old_defaults}})
    settings = start()
    for key in old_defaults:
        assert settings.get(key) == DEFAULT_CONFIG[key]


def test_a_changed_value_is_a_choice(start):
    changed = {"controls.key_for_opening_closing_ankimon": "F9", "misc.gen6": False}
    _old_version(start, {"config": {**OLD_CONFIG, **changed}})
    settings = start()
    assert {key: settings.get(key) for key in changed} == changed


def test_they_are_taken_over_only_once(start):
    _old_version(start, {"config": OLD_CONFIG})
    start().set("trainer.cash", 7)
    assert start().get("trainer.cash") == 7


def test_a_new_game_does_not_bring_them_back(start):
    """Anki keeps meta.json for good, also when the player starts over years later."""
    (start.addon / "meta.json").write_text(json.dumps({"config": OLD_CONFIG}))
    assert start().get("trainer.cash") == 0


def test_config_obf_is_newer(start):
    _old_version(start, {"config": OLD_CONFIG})
    (start.user_files / "config.obf").write_text("damaged")
    assert start().get("trainer.cash") == 0


@pytest.mark.parametrize("meta", [[], {}, {"config": None}, {"config": ["a"]}])
def test_an_unusable_meta_json_means_the_defaults(start, meta):
    _old_version(start, meta)
    assert start().get("trainer.name") == DEFAULT_CONFIG["trainer.name"]
