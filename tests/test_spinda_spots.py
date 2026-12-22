"""Spinda's spots: the pattern follows the individual and stays on the face."""

import os

import pytest

from Ankimon.functions import spinda
from Ankimon.functions import sprite_functions as sf
from Ankimon.services import services
from conftest import isolated_modules

FUR, FUR_SHADE = 0xFFE6D5A4, 0xFFCDA473
SPOT, SPOT_SHADE = 0xFFEE524A, 0xFFBD4A31
OUTLINE = 0xFF101010
IVS = {"hp": 19, "atk": 16, "def": 21, "spa": 17, "spd": 3, "spe": 29}
OTHER_IVS = {**IVS, "spe": 28}


class FakeLogger:
    def log(self, level, message):
        pass


@pytest.fixture(autouse=True)
def QImage():
    """The real class: other test files leave a mocked PyQt6 behind."""
    with isolated_modules("PyQt6"):
        yield pytest.importorskip("PyQt6.QtGui").QImage


@pytest.fixture(autouse=True)
def sprites(monkeypatch, tmp_path, QImage):
    """A sprite folder whose Spinda are plain fur with an outlined column."""
    services.reset()
    services.logger = FakeLogger()
    sf._clear_sprite_cache()
    root = tmp_path / "user_files" / "sprites"
    for folder in ("front_default", "front_default/shiny", "back_default"):
        (root / folder).mkdir(parents=True, exist_ok=True)
        image = QImage(96, 96, QImage.Format.Format_ARGB32)
        image.fill(FUR)
        for y in range(96):
            image.setPixel(37, y, OUTLINE)
            for x in range(50, 96):
                image.setPixel(x, y, FUR_SHADE)
        assert image.save(str(root / folder / "327.png"))
    (root / "front_default" / "25.png").touch()
    (root / "front_default_gif").mkdir()
    (root / "front_default_gif" / "327.gif").touch()
    (root / "back_default_gif").mkdir()
    (root / "back_default_gif" / "327.gif").touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    yield root
    services.reset()
    sf._clear_sprite_cache()


def _path(ivs, side="front", kind="png", id=327, shiny=False):
    return sf.get_sprite_path(side, kind, id, shiny, "M", "spinda", ivs)


def test_each_nibble_moves_its_own_spot():
    """Byte n belongs to spot n: low nibble right, high nibble down."""
    ox, oy = spinda._SPRITE_OFFSET
    base = spinda.spot_pixels(0)
    # First pixel of the first spot at offset (0, 0), from Platinum's table.
    assert (27 - 8 + ox, 15 - 8 + oy) in base

    left_ear = {(x, y) for x, y in base if x < 40 and y < 27}
    moved = spinda.spot_pixels(0x000000F1)
    assert {(x + 1, y + 15) for x, y in left_ear} <= moved
    assert base - left_ear <= moved

    for index in range(4):
        assert spinda.spot_pixels(1 << (8 * index)) != base


def test_spots_never_reach_the_body():
    lowest = spinda.spot_pixels(0xFFFFFFFF)
    assert max(y for _, y in lowest) == spinda._CHIN_ROW + spinda._SPRITE_OFFSET[1]


def test_personality_is_stable_and_tolerates_bad_records():
    value = spinda.personality_from_ivs(IVS)
    assert value == spinda.personality_from_ivs({k: str(v) for k, v in IVS.items()})
    assert value != spinda.personality_from_ivs(OTHER_IVS)
    assert 0 <= value <= 0xFFFFFFFF
    # Unusable stats count as 15, as PokemonObject loads them.
    assert spinda.personality_from_ivs(
        {"hp": None, "atk": "x"}
    ) == spinda.personality_from_ivs(dict.fromkeys(IVS, 15))
    for nothing in (None, {}, [], "31"):
        assert spinda.personality_from_ivs(nothing) is None


@pytest.mark.parametrize(
    "shiny,spot,shade",
    [(False, SPOT, SPOT_SHADE), (True, 0xFFA4CD10, 0xFF7B9C00)],
)
def test_only_fur_under_a_spot_is_repainted(QImage, shiny, spot, shade):
    image = QImage(_path(IVS, shiny=shiny))
    covered = spinda.spot_pixels(spinda.personality_from_ivs(IVS))
    seen = set()
    for x in range(96):
        for y in range(96):
            fur = OUTLINE if x == 37 else FUR_SHADE if x >= 50 else FUR
            painted = {FUR: spot, FUR_SHADE: shade}.get(fur, fur)
            expected = painted if (x, y) in covered else fur
            assert image.pixel(x, y) == expected, (x, y)
            seen.add(expected)
    assert {spot, shade} <= seen


def test_individuals_get_their_own_sprite(sprites):
    mine = _path(IVS)
    assert mine == _path(IVS)
    assert mine != _path(OTHER_IVS)
    assert os.path.dirname(mine) == f"{sprites}/front_default/spinda"
    relative = sf.get_relative_sprite_path(327, False, "M", "spinda", ivs=IVS)
    assert relative == "../user_files/sprites/front_default/spinda/" + (
        os.path.basename(mine)
    )
    assert not list(sprites.rglob("*.tmp"))


def test_other_sprites_are_untouched(sprites):
    assert _path(None) == f"{sprites}/front_default/327.png"
    assert _path(IVS, id=25) == f"{sprites}/front_default/25.png"
    assert _path(IVS, side="back") == f"{sprites}/back_default/327.png"
    assert _path(IVS, side="back", kind="gif") == (
        f"{sprites}/back_default_gif/327.gif"
    )
    assert not list(sprites.rglob("spinda"))


def test_warm_lookup_does_not_paint_again(monkeypatch):
    path = _path(IVS)
    monkeypatch.setattr(
        sf, "write_spotted_sprite", lambda *a: pytest.fail("painted again")
    )
    assert _path(IVS) == path


def test_updated_sprite_is_painted_again(sprites, QImage):
    path = _path(IVS)
    source = sprites / "front_default" / "327.png"
    image = QImage(96, 96, QImage.Format.Format_ARGB32)
    image.fill(OUTLINE)
    assert image.save(str(source))
    later = os.path.getmtime(path) + 10
    os.utime(source, (later, later))
    sf._clear_sprite_cache()  # As the sprite updater does.

    assert _path(IVS) == path
    assert QImage(path).pixel(30, 30) == OUTLINE


def test_failure_falls_back_to_the_plain_sprite(monkeypatch, sprites):
    calls = []
    monkeypatch.setattr(sf, "write_spotted_sprite", lambda *a: calls.append(a) or False)
    plain = f"{sprites}/front_default/327.png"
    assert _path(IVS) == plain
    assert _path(IVS) == plain
    assert len(calls) == 1


def test_unreadable_sprite_falls_back(sprites):
    source = sprites / "front_default" / "327.png"
    source.write_bytes(b"not a png")
    assert _path(IVS) == str(source)
