import pytest


@pytest.fixture(autouse=True)
def reset_random_item_cache():
    """Each sprite-directory scenario starts with its own item cache."""
    import Ankimon.utils as utils

    utils.clear_utils_caches()
    yield
    utils.clear_utils_caches()


def test_random_item_returns_none_when_sprite_directory_is_missing(monkeypatch, tmp_path):
    import Ankimon.utils as utils

    missing = tmp_path / "missing-items"
    granted = []
    monkeypatch.setattr(utils, "items_path", missing)
    monkeypatch.setattr(utils, "give_item", granted.append)


    # We mock _BUNDLED_ITEM_SPRITES to empty so that it tests purely on items_path
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    assert utils.random_item() is None

    assert granted == []


def test_random_item_returns_none_when_no_eligible_sprites_exist(monkeypatch, tmp_path):
    import Ankimon.utils as utils

    (tmp_path / "master-ball.png").write_bytes(b"")
    (tmp_path / "fresh-start-mochi.png").touch()
    (tmp_path / "readme.txt").write_text("not a sprite", encoding="utf-8")
    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "give_item", granted.append)


    # We mock _BUNDLED_ITEM_SPRITES to empty so that it tests purely on items_path
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    assert utils.random_item() is None

    assert granted == []


def test_random_item_grants_an_eligible_item(monkeypatch, tmp_path):
    import Ankimon.utils as utils

    (tmp_path / "potion.png").write_bytes(b"")
    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "give_item", granted.append)


    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    assert utils.random_item() == "potion"

    assert granted == ["potion"]


def test_random_item_uses_registered_bundled_sprites(monkeypatch, tmp_path):
    import Ankimon.utils as utils

    bundled_sprite = tmp_path / "bundled" / "linking-cord.png"
    bundled_sprite.parent.mkdir()
    bundled_sprite.touch()
    (bundled_sprite.parent / "unregistered-item.png").touch()
    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path / "missing-downloads")
    monkeypatch.setattr(
        utils, "_BUNDLED_ITEM_SPRITES", {"linking-cord": bundled_sprite}
    )
    monkeypatch.setattr(utils, "give_item", granted.append)

    assert utils.random_item() == "linking-cord"
    assert granted == ["linking-cord"]
    assert utils.get_item_sprite_path("linking-cord") == bundled_sprite


def test_random_item_pool_is_cached_until_cleared(monkeypatch, tmp_path):
    import Ankimon.utils as utils

    (tmp_path / "super-potion.png").touch()
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(utils, "give_item", lambda _name: None)
    monkeypatch.setattr(utils.random, "choice", lambda names: sorted(names)[0])

    assert utils.random_item() == "super-potion"
    (tmp_path / "hyper-potion.png").touch()
    assert utils._random_item_cache == ["super-potion"]

    utils.clear_utils_caches()
    assert utils.random_item() == "hyper-potion"
    assert set(utils._random_item_cache) == {"super-potion", "hyper-potion"}


def test_random_item_drops_poke_balls_but_not_held_balls(monkeypatch, tmp_path):
    from Ankimon import utils

    for name in ("poke-ball", "master-ball", "light-ball", "smoke-ball"):
        (tmp_path / f"{name}.png").touch()
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(utils, "give_item", lambda item_name: None)

    utils.random_item()
    assert utils._random_item_cache == ["poke-ball"]


def test_random_item_falls_back_to_regular_pool_when_tm_data_fails_to_load(
    monkeypatch, tmp_path
):
    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    bad_learnsets = tmp_path / "broken_tm_learnset.json"
    bad_learnsets.write_text("{not valid json", encoding="utf-8")

    class _FakeDb:
        def get_all_items(self):
            return []

    logged = []

    class _FakeLogger:
        def log(self, level, message):
            logged.append((level, message))

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(utils, "give_item", lambda name, item_type=None: granted.append((name, item_type)))
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(utils.services, "logger", _FakeLogger())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", bad_learnsets)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "choice", lambda seq: sorted(seq)[-1])

    picked = utils.random_item()

    assert picked == "potion"
    assert granted == [("potion", None)]
    assert utils._tm_move_types_cache is None
    assert logged and logged[0][0] == "error"

    # Once TM data becomes readable again, the unset cache allows retry.
    bad_learnsets.write_text('{"charizard": ["flamethrower"]}', encoding="utf-8")
    moves_file = tmp_path / "moves.json"
    moves_file.write_text('{"flamethrower": {"type": "Fire"}}', encoding="utf-8")
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)
    monkeypatch.setattr(utils.random, "choice", lambda seq: seq[-1])

    picked_retry = utils.random_item()

    assert picked_retry == "flamethrower"
    assert granted[-1] == ("flamethrower", "TM")
    assert utils._tm_move_types_cache == {"flamethrower": "fire"}


def test_random_item_leaves_empty_tm_mapping_uncached_for_retry(
    monkeypatch, tmp_path
):
    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text("{}", encoding="utf-8")

    class _FakeDb:
        def get_all_items(self):
            return []

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "choice", lambda seq: sorted(seq)[-1])

    assert utils.random_item() == "potion"
    assert granted == [("potion", None)]
    assert utils._tm_move_types_cache is None

    # Once TM data is repaired and warmed, TM rewards resume without clearing utils cache.
    learnsets_file.write_text('{"charizard": ["flamethrower"]}', encoding="utf-8")
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    tm_learnset.warm_tm_learnset_cache()
    moves_file = tmp_path / "moves.json"
    moves_file.write_text('{"flamethrower": {"type": "Fire"}}', encoding="utf-8")
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)
    monkeypatch.setattr(utils.random, "choice", lambda seq: seq[-1])

    assert utils.random_item() == "flamethrower"
    assert granted[-1] == ("flamethrower", "TM")
    assert utils._tm_move_types_cache == {"flamethrower": "fire"}


def test_random_item_handles_unreadable_moves_json_without_ui_warnings_and_retries(
    monkeypatch, tmp_path
):
    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text(
        '{"charizard": ["flamethrower", "unknownmove"]}', encoding="utf-8"
    )
    moves_file = tmp_path / "moves.json"
    moves_file.write_text("[]", encoding="utf-8")

    class _FakeDb:
        def get_all_items(self):
            return []

    logged = []
    warnings = []

    class _FakeLogger:
        def log(self, level, message):
            logged.append((level, message))

    class _FakeUi:
        def warn(self, message):
            warnings.append(message)

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(utils.services, "logger", _FakeLogger())
    monkeypatch.setattr(utils.services, "ui", _FakeUi())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "choice", lambda seq: sorted(seq)[-1])

    assert utils.random_item() == "potion"
    assert granted == [("potion", None)]
    assert utils._tm_move_types_cache is None
    assert len(logged) == 1 and logged[0][0] == "error"
    assert warnings == []

    # Repairing moves.json restores TM drops; missing move ids are skipped quietly.
    moves_file.write_text('{"flamethrower": {"type": "Fire"}}', encoding="utf-8")
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)
    monkeypatch.setattr(utils.random, "choice", lambda seq: seq[-1])

    assert utils.random_item() == "flamethrower"
    assert granted[-1] == ("flamethrower", "TM")
    assert utils._tm_move_types_cache == {"flamethrower": "fire"}
    assert warnings == []


def test_random_item_does_not_cache_invalid_tm_learnset_members_and_retries(
    monkeypatch, tmp_path
):
    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text('{"charizard": [{}]}', encoding="utf-8")
    moves_file = tmp_path / "moves.json"
    moves_file.write_text('{"flamethrower": {"type": "Fire"}}', encoding="utf-8")

    class _FakeDb:
        def get_all_items(self):
            return []

    logged = []

    class _FakeLogger:
        def log(self, level, message):
            logged.append((level, message))

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(utils.services, "logger", _FakeLogger())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "choice", lambda seq: sorted(seq)[-1])

    assert utils.random_item() == "potion"
    assert granted == [("potion", None)]
    assert tm_learnset._tm_learnsets_cache is None
    assert tm_learnset._tm_moves_cache is None
    assert utils._tm_move_types_cache is None
    assert len(logged) == 1 and logged[0][0] == "error"

    learnsets_file.write_text('{"charizard": ["flamethrower"]}', encoding="utf-8")
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)
    monkeypatch.setattr(utils.random, "choice", lambda seq: seq[-1])

    assert utils.random_item() == "flamethrower"
    assert granted[-1] == ("flamethrower", "TM")
    assert utils._tm_move_types_cache == {"flamethrower": "fire"}


def test_random_item_uses_fixed_tm_drop_share(monkeypatch, tmp_path):
    import json

    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    tm_moves = ["flamethrower", "fireblast", "heatwave", "overheat", "flareblitz"]
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text(json.dumps({"charizard": tm_moves}), encoding="utf-8")
    moves_file = tmp_path / "moves.json"
    moves_file.write_text(
        json.dumps({move: {"type": "Fire"} for move in tm_moves}), encoding="utf-8"
    )

    class _FakeDb:
        def get_all_items(self):
            return []

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "choice", lambda seq: sorted(seq)[0])

    # Just below the 10% threshold drops a TM.
    monkeypatch.setattr(utils.random, "random", lambda: 0.09)
    assert utils.random_item() == "fireblast"
    assert granted[-1] == ("fireblast", "TM")

    # At or above the 10% threshold drops a regular item.
    for roll in (0.10, 0.50):
        monkeypatch.setattr(utils.random, "random", lambda r=roll: r)
        assert utils.random_item() == "potion"
        assert granted[-1] == ("potion", None)

    # When no regular items are available, an eligible TM still drops regardless of roll.
    (tmp_path / "potion.png").unlink()
    utils.clear_utils_caches()
    monkeypatch.setattr(utils.random, "random", lambda: 0.99)
    assert utils.random_item() == "fireblast"
    assert granted[-1] == ("fireblast", "TM")


def test_random_item_never_drops_tm_metronome(monkeypatch, tmp_path):
    import json

    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_normal_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text(json.dumps({"snorlax": ["metronome"]}), encoding="utf-8")
    moves_file = tmp_path / "moves.json"
    moves_file.write_text(
        json.dumps(
            {
                "metronome": {"type": "Normal"},
                "protect": {"type": "Normal"},
            }
        ),
        encoding="utf-8",
    )

    class _FakeDb:
        def get_all_items(self):
            # Empty Bag simulates Metronome currently held by a Pokémon.
            return []

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)
    monkeypatch.setattr(utils.random, "choice", lambda seq: sorted(seq)[0])

    assert utils.random_item() == "potion"
    assert granted[-1] == ("potion", None)

    # Without regular items and with only TM Metronome eligible, nothing drops.
    (tmp_path / "potion.png").unlink()
    utils.clear_utils_caches()
    assert utils.random_item() is None
    assert len(granted) == 1

    # Adding another Normal TM drops that TM while still excluding Metronome.
    learnsets_file.write_text(
        json.dumps({"snorlax": ["metronome", "protect"]}), encoding="utf-8"
    )
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    utils.clear_utils_caches()
    assert utils.random_item() == "protect"
    assert granted[-1] == ("protect", "TM")


def test_random_item_filters_owned_colliding_and_bad_extra_data_rows(
    monkeypatch, tmp_path
):
    import json

    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "metronome.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    (tmp_path / "Bag_TM_normal_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text(
        json.dumps({"charizard": ["flamethrower", "fireblast", "tackle"]}),
        encoding="utf-8",
    )
    moves_file = tmp_path / "moves.json"
    moves_file.write_text(
        json.dumps(
            {
                "flamethrower": {"type": "Fire"},
                "fireblast": {"type": "Fire"},
                "tackle": {"type": "Normal"},
            }
        ),
        encoding="utf-8",
    )

    rows = [
        # Owned TM: must never drop again.
        {"item_name": "flamethrower", "category_id": 37, "quantity": 1, "extra_data": {"type": "TM"}},
        # Zero-quantity TM row: still eligible to drop.
        {"item_name": "fireblast", "category_id": 37, "quantity": 0, "extra_data": {"type": "TM"}},
        # Zero-quantity TM row colliding with a regular item: regular item must be skipped.
        {"item_name": "metronome", "category_id": 37, "quantity": 0, "extra_data": {"type": "TM"}},
        # Non-TM row colliding with a TM move name + corrupt non-dict extra_data.
        {"item_name": "tackle", "category_id": 12, "quantity": 1, "extra_data": "corrupt"},
    ]

    class _FakeDb:
        def get_all_items(self):
            return rows

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", _FakeDb())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)

    # TM roll: only "fireblast" is eligible ("flamethrower" owned, "tackle" collides).
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)
    monkeypatch.setattr(utils.random, "choice", lambda seq: list(seq)[0])
    assert utils.random_item() == "fireblast"
    assert granted[-1] == ("fireblast", "TM")

    # Regular item roll: "metronome" is excluded due to its TM row, leaving only "potion".
    monkeypatch.setattr(utils.random, "random", lambda: 0.9)
    seen_choices = []
    monkeypatch.setattr(
        utils.random,
        "choice",
        lambda seq: seen_choices.append(list(seq)) or list(seq)[0],
    )
    assert utils.random_item() == "potion"
    assert seen_choices[-1] == ["potion"]


def test_random_item_fails_closed_and_logs_when_db_read_raises(monkeypatch, tmp_path):
    import json

    from Ankimon import utils
    from Ankimon.functions import tm_learnset

    (tmp_path / "potion.png").touch()
    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text(
        json.dumps({"charizard": ["flamethrower"]}), encoding="utf-8"
    )
    moves_file = tmp_path / "moves.json"
    moves_file.write_text(
        json.dumps({"flamethrower": {"type": "Fire"}}), encoding="utf-8"
    )

    logged = []

    class _FakeLogger:
        def log(self, level, message):
            logged.append((level, message))

    class _BrokenDb:
        def get_all_items(self):
            raise RuntimeError("sqlite unavailable")

    granted = []
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(
        utils,
        "give_item",
        lambda name, item_type=None: granted.append((name, item_type)),
    )
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", _BrokenDb())
    monkeypatch.setattr(utils.services, "logger", _FakeLogger())
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)

    assert utils.random_item() == "potion"
    assert granted == [("potion", None)]
    assert len(logged) == 1 and logged[0][0] == "error"
    assert "sqlite unavailable" in logged[0][1]


def test_add_item_disambiguates_metronome_tm_vs_held_item(tmp_path):
    from Ankimon.pyobj.database_manager import AnkimonDB

    tm_db = AnkimonDB(db_path=tmp_path / "tm.db")
    assert tm_db.add_item("metronome", quantity=1, extra_data={"type": "TM"}) is True
    tm_row = tm_db.get_item("metronome")
    assert tm_row is not None
    assert tm_row["id"] == 20118
    assert tm_row["category_id"] == 37

    held_db = AnkimonDB(db_path=tmp_path / "held.db")
    assert held_db.add_item("metronome", quantity=1, extra_data=None) is True
    held_row = held_db.get_item("metronome")
    assert held_row is not None
    assert held_row["id"] == 254
    assert held_row["category_id"] == 12


def test_random_item_restores_zero_quantity_tm_row_with_real_db_and_give_item(
    monkeypatch, tmp_path
):
    import json

    from Ankimon import utils
    from Ankimon.functions import tm_learnset
    from Ankimon.pyobj.database_manager import AnkimonDB

    (tmp_path / "Bag_TM_fire_SV_Sprite.png").touch()
    learnsets_file = tmp_path / "tm_learnset.json"
    learnsets_file.write_text(
        json.dumps({"charizard": ["flamethrower"]}), encoding="utf-8"
    )
    moves_file = tmp_path / "moves.json"
    moves_file.write_text(
        json.dumps({"flamethrower": {"type": "Fire"}}), encoding="utf-8"
    )

    db = AnkimonDB(db_path=tmp_path / "zero_tm.db")
    assert db.add_item("flamethrower", quantity=1, extra_data={"type": "TM"}) is True
    before = db.get_item("flamethrower")
    assert before is not None
    # Simulate a legacy/depleted TM row with quantity=0 and custom metadata.
    assert (
        db.save_item(
            before["id"],
            "flamethrower",
            0,
            {"type": "TM", "source": "legacy"},
            category_id=37,
            cost=before["cost"],
            fling_power=before["fling_power"],
            fling_effect_id=before["fling_effect_id"],
        )
        is True
    )
    assert db.get_item("flamethrower")["quantity"] == 0

    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_BUNDLED_ITEM_SPRITES", {})
    monkeypatch.setattr(utils, "moves_file_path", moves_file)
    monkeypatch.setattr(utils.services, "db", db)
    monkeypatch.setattr(tm_learnset, "pokemon_tm_learnset_path", learnsets_file)
    monkeypatch.setattr(tm_learnset, "_tm_learnsets_cache", None)
    monkeypatch.setattr(tm_learnset, "_tm_moves_cache", None)
    monkeypatch.setattr(utils.random, "random", lambda: 0.0)

    assert utils.random_item() == "flamethrower"

    restored = db.get_item("flamethrower")
    assert restored is not None
    assert restored["id"] == before["id"]
    assert restored["category_id"] == 37
    assert restored["quantity"] == 1
    assert restored["extra_data"] == {"type": "TM", "source": "legacy"}
    assert restored["cost"] == before["cost"]
    # Once restored to quantity=1, it must no longer drop.
    assert utils.random_item() is None
