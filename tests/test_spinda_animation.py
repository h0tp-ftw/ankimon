"""Spinda's animated spots: painted in the background, kept only if caught."""

import json
import os
import random
import sqlite3
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import isolated_modules

from Ankimon import background_ops
from Ankimon.functions import spinda, spinda_sprites
from Ankimon.functions import sprite_functions as sf
from Ankimon.functions.encryption_constant import encryption_constant

# Not from Ankimon.resources: other test files replace that with temporary paths.
SPOT_MAP = (
    Path(__file__).parents[1] / "src/Ankimon/addon_files/spinda_spot_map.png"
).resolve()
SIZE = (61, 69)
FUR, FUR_SHADE, SPOT, SPOT_SHADE = 0xFFF0E5D6, 0xFFB2A291, 0xFFE37272, 0xFFB05552
IVS = {"hp": 19, "atk": 16, "def": 21, "spa": 17, "spd": 3, "spe": 29}
MINE = {"iv": IVS, "gender": "F", "nature": "Hardy"}
OTHER = {**MINE, "nature": "Lonely"}


# Our own registry: other test files may leave a mocked one behind.
services = SimpleNamespace()


class FakeDB:
    """Just the two reads the cleanup makes, on a real table."""

    def __init__(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute(
            "CREATE TABLE captured_pokemon (pokedex_id INTEGER, data TEXT)"
        )
        self.saved = None

    def execute(self, *args):
        return self.connection.execute(*args)

    def get_user_data(self, key, default=None):
        return self.saved if key == "current_encounter" else default

    def catch(self, pokemon, pokedex_id=327):
        data = json.dumps(pokemon)
        self.execute("INSERT INTO captured_pokemon VALUES (?, ?)", (pokedex_id, data))


@pytest.fixture(autouse=True)
def QImage():
    """The real class: other test files leave a mocked PyQt6 behind."""
    with isolated_modules("PyQt6"):
        yield pytest.importorskip("PyQt6.QtGui").QImage


@pytest.fixture
def background(monkeypatch):
    """Holds background work until the test runs it."""
    waiting = []
    monkeypatch.setattr(
        background_ops,
        "run_in_background",
        lambda task, on_done=None, **_: waiting.append((task, on_done)),
    )

    def run():
        while waiting:
            task, on_done = waiting.pop(0)
            task()
            if on_done:
                on_done(None)

    return SimpleNamespace(waiting=waiting, run=run)


@pytest.fixture(autouse=True)
def sprites(monkeypatch, tmp_path, QImage, background):
    """A sprite folder whose animated Spinda is all spots, light above shaded."""
    # The lazy imports must find these same modules: other test files leave
    # their own copies in sys.modules.
    for module in (background_ops, sf, spinda, spinda_sprites):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    for module in (sf, spinda_sprites):
        monkeypatch.setattr(module, "services", services)
    for module in (sf, spinda):
        monkeypatch.setattr(module, "SPOT_MAP_PATH", SPOT_MAP)
    services.logger = SimpleNamespace(log=lambda level, text: None)
    services.db = FakeDB()
    services.enemy_pokemon = services.main_pokemon = services.pokemon_pc = None
    sf._clear_sprite_cache()
    spinda_sprites._jobs.clear()
    spinda_sprites._requested.clear()
    root = tmp_path / "user_files" / "sprites"
    half = SIZE[0] * 34
    frame = [0] * SIZE[0] + [SPOT] * (half - SIZE[0])
    frame += [SPOT_SHADE] * (SIZE[0] * SIZE[1] - len(frame))
    (root / "front_default_gif").mkdir(parents=True)
    (root / "front_default_gif" / "327.gif").write_bytes(
        spinda.encode_gif(SIZE, [frame] * 79, [30] * 79)
    )
    (root / "front_default").mkdir()
    image = QImage(96, 96, QImage.Format.Format_ARGB32)
    image.fill(0xFFE6D5A4)
    assert image.save(str(root / "front_default" / "327.png"))
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    monkeypatch.setattr(spinda_sprites, "pkmnimgfolder", root)
    yield root
    sf._clear_sprite_cache()


def _path(pokemon, kind="gif"):
    return sf.get_sprite_path("front", kind, 327, False, "M", "spinda", pokemon)


def _painted(sprites):
    return sorted(p.name for p in sprites.rglob("spinda/*"))


def _names(pokemon, *kinds):
    return [f"{encryption_constant(pokemon):08x}.{kind}" for kind in kinds]


def _wild(pokemon, id=327):
    return SimpleNamespace(id=id, **pokemon)


@pytest.mark.parametrize("colors", [1, 2, 3, 4, 5, 16, 255])
def test_encoded_gif_reads_back_the_same(tmp_path, colors):
    """Long enough for LZW codes of every width and a full code table."""
    chance = random.Random(colors)
    frames = [
        [
            0xFF000000 | chance.randrange(colors) * 999 if chance.random() < 0.9 else 0
            for _ in range(97 * 83)
        ]
        for _ in range(3)
    ]
    path = tmp_path / "test.gif"
    path.write_bytes(spinda.encode_gif((97, 83), frames, [30, 50, 70]))
    size, decoded, delays = spinda._read_gif(path)
    assert (size, delays) == ((97, 83), [30, 50, 70])
    assert [[c if c >> 24 else 0 for c in frame] for frame in decoded] == frames


def test_encoder_ends_at_every_code_width(tmp_path):
    """The end code is read with the width that the last pixel's code causes."""
    chance = random.Random(0)
    path = tmp_path / "test.gif"
    for length in range(1, 300):
        frame = [0xFF000000 | chance.randrange(5) for _ in range(length)]
        path.write_bytes(spinda.encode_gif((length, 1), [frame], [30]))
        assert spinda._read_gif(path)[1] == [frame], length


def test_encoder_refuses_too_many_colors():
    frame = [0xFF000000 | value for value in range(256)]
    assert spinda.encode_gif((256, 1), [frame], [30]) is None


def test_static_and_animated_spots_share_positions():
    """Both read a spot's place from the same bytes, on the same sprite."""
    for constant in (0x88888888, 0x5A3C97B1, 0x00F00F88):
        covered = spinda._covered_map_values(constant)
        for x, y in spinda.spot_pixels(constant):
            # The pixel's centre, in the map's half pixels.
            assert (2 * y + 1) << 8 | (2 * x + 1) in covered


def test_painting_moves_the_spots_and_spares_the_body(sprites):
    source = sprites / "front_default_gif" / "327.gif"
    target = str(sprites / "out" / "test.gif")
    constant = encryption_constant(MINE)
    assert spinda.write_spotted_gif(source, target, constant, False)

    size, before, _ = spinda._read_gif(source)
    _, after, delays = spinda._read_gif(target)
    assert (size, len(after), set(delays)) == (SIZE, 79, {30})
    covered = spinda._covered_map_values(constant)
    cells, bare = spinda._read_spot_map(size), {SPOT: FUR, SPOT_SHADE: FUR_SHADE}
    painted = 0
    for old, new, cell in zip(before, after, cells):
        expected = list(old)
        for position, value in cell:
            if value in covered:
                painted += 1
            else:
                expected[position] = bare.get(old[position], old[position])
        assert new == expected
    assert painted


def test_an_animation_the_map_does_not_fit_is_left_alone(sprites):
    target = str(sprites / "out" / "test.gif")
    source = sprites / "other.gif"
    pixels = [SPOT] * (SIZE[0] * SIZE[1])
    for size, frames in ((SIZE, 78), (SIZE, 80), ((SIZE[1], SIZE[0]), 79)):
        source.write_bytes(spinda.encode_gif(size, [pixels] * frames, [30] * frames))
        assert not spinda.write_spotted_gif(source, target, 1, False)
    source.write_bytes(b"not a gif")
    assert not spinda.write_spotted_gif(source, target, 1, False)
    assert not os.path.exists(target)


def test_painted_in_the_background_once(sprites, background):
    plain = f"{sprites}/front_default_gif/327.gif"
    assert _path(MINE) == plain
    assert _path(MINE) == plain
    assert len(background.waiting) == 1
    assert not _painted(sprites)

    background.run()
    assert _path(MINE) == f"{sprites}/front_default_gif/spinda/{_names(MINE, 'gif')[0]}"
    assert _painted(sprites) == _names(MINE, "gif")

    sf._clear_sprite_cache()  # As after a restart: the file is still good.
    assert _path(MINE) != plain
    assert not background.waiting


def test_worker_thread_paints_at_once(sprites, background):
    """Anki refuses background work submitted from any thread but the main one."""
    found = []
    worker = threading.Thread(target=lambda: found.append(_path(MINE)))
    worker.start()
    worker.join()
    assert found == [f"{sprites}/front_default_gif/spinda/{_names(MINE, 'gif')[0]}"]
    assert _painted(sprites) == _names(MINE, "gif")
    assert not background.waiting and not spinda_sprites._requested


def test_view_that_is_drawn_once_can_wait(sprites, background):
    """Also when the same pattern is already queued for another view."""
    _path(MINE)
    found = sf.get_sprite_path("front", "gif", 327, False, "M", "spinda", MINE, True)
    assert found == f"{sprites}/front_default_gif/spinda/{_names(MINE, 'gif')[0]}"
    assert _painted(sprites) == _names(MINE, "gif")
    background.run()
    assert _path(MINE) == found


def test_failure_keeps_the_plain_animation(sprites, background, monkeypatch):
    monkeypatch.setattr(spinda_sprites, "write_spotted_gif", lambda *a: False)
    plain = f"{sprites}/front_default_gif/327.gif"
    assert _path(MINE) == plain
    background.run()
    assert _path(MINE) == plain
    assert not background.waiting


def test_works_without_anki(sprites, monkeypatch):
    def no_anki(*args, **kwargs):
        raise ImportError("aqt")

    monkeypatch.setattr(background_ops, "run_in_background", no_anki)
    assert _path(MINE) == f"{sprites}/front_default_gif/327.gif"
    spinda_sprites.schedule_cleanup()
    assert not spinda_sprites._jobs and not spinda_sprites._requested


def test_defeated_spinda_is_deleted_and_caught_one_kept(sprites, background):
    for pokemon in (MINE, OTHER):
        _path(pokemon), _path(pokemon, "png")
    background.run()
    assert len(_painted(sprites)) == 4

    services.db.catch(MINE)
    services.enemy_pokemon = _wild({"iv": {"hp": 1}}, id=25)
    spinda_sprites.schedule_cleanup()
    background.run()
    assert _painted(sprites) == sorted(_names(MINE, "gif", "png"))

    # Meeting the same pattern again paints it again.
    _path(OTHER)
    background.run()
    assert os.path.exists(_path(OTHER))
    assert os.path.exists(_path(OTHER, "png"))


def test_defeat_while_still_painting_leaves_nothing(sprites, background):
    _path(MINE)
    spinda_sprites.schedule_cleanup()
    background.run()
    assert not _painted(sprites)


@pytest.mark.parametrize("where", ["enemy", "main", "saved"])
def test_spinda_in_play_is_kept(sprites, background, where):
    _path(MINE)
    background.run()
    if where == "saved":
        services.db.saved = {"id": 327, **MINE}
    else:
        setattr(services, f"{where}_pokemon", _wild(MINE))
    spinda_sprites.delete_unneeded_sprites()
    assert _painted(sprites) == _names(MINE, "gif")


def test_nothing_is_deleted_when_the_save_cannot_be_read(sprites, background):
    _path(MINE)
    background.run()
    services.db.connection.close()
    spinda_sprites.schedule_cleanup()
    background.run()
    assert _painted(sprites) == _names(MINE, "gif")


def test_cleanup_only_touches_painted_files(sprites, background):
    folder = sprites / "front_default_gif" / "spinda"
    folder.mkdir()
    for name in ("327.gif", "notes.txt", "0123456789.gif"):
        (folder / name).touch()
    spinda_sprites.delete_unneeded_sprites()
    assert len(_painted(sprites)) == 3
    assert (sprites / "front_default_gif" / "327.gif").exists()


def test_undeletable_file_does_not_stop_the_cleanup(sprites, background, monkeypatch):
    _path(MINE), _path(OTHER)
    background.run()
    unlink, locked = os.unlink, _names(MINE, "gif")[0]

    def guarded(path):
        if str(path).endswith(locked):
            raise PermissionError(path)
        unlink(path)

    monkeypatch.setattr(spinda_sprites.os, "unlink", guarded)
    spinda_sprites.delete_unneeded_sprites()
    assert _painted(sprites) == [locked]


@pytest.mark.parametrize("kind", ["gif", "png"])
def test_a_file_deleted_later_is_painted_again(sprites, background, kind):
    _path(MINE, kind)
    background.run()
    found = _path(MINE, kind)
    os.unlink(found)
    _path(MINE, kind)
    background.run()
    assert _path(MINE, kind) == found
    assert os.path.exists(found)


def test_the_team_page_is_told_once_everything_is_painted(
    sprites, background, monkeypatch
):
    told = []
    shell = SimpleNamespace(
        show_painted_sprites=lambda: told.append(_painted(sprites)),
    )
    aqt = SimpleNamespace(mw=SimpleNamespace(state="overview", items_web_window=shell))
    monkeypatch.setitem(sys.modules, "aqt", aqt)
    utils = SimpleNamespace(is_alive=lambda window: window is not None)
    monkeypatch.setitem(sys.modules, "Ankimon.utils", utils)
    _path(MINE), _path(OTHER)
    background.run()
    both = sorted(_names(MINE, "gif") + _names(OTHER, "gif"))
    assert told and all(painted == both for painted in told)
