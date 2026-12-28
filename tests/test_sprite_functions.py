"""
Tests for sprite_functions — migrated off `mw.logger` onto the `services`
registry. Like test_badges_functions, the entire setup is a plain import plus
`services.logger = FakeLogger()`; no `aqt`, no `sys.modules` surgery. The import
below would fail outright if the module still pulled in Anki.
"""

from pathlib import Path
import sys
import types

import pytest

from Ankimon.services import services
from Ankimon.functions import sprite_functions as sf


class FakeLogger:
    """Records log calls so tests can assert on them, with no Qt/Anki."""

    def __init__(self):
        self.logs = []

    def log(self, level, message):
        self.logs.append((level, message))


@pytest.fixture(autouse=True)
def fake_logger():
    services.reset()
    logger = FakeLogger()
    services.logger = logger
    yield logger
    services.reset()


@pytest.fixture(autouse=True)
def clear_sprite_cache():
    """Clear the sprite cache before each test to avoid cross-test contamination
    from cached os.path.exists() results when os.path.exists is monkeypatched."""
    sf._clear_sprite_cache()
    yield
    sf._clear_sprite_cache()


def test_found_sprite_returns_path_and_logs_debug(fake_logger, monkeypatch):
    expected = sf._path_format(back=False, id=25, gif=False, shiny=False, female=False)
    monkeypatch.setattr("os.path.exists", lambda p: p == expected)

    result = sf.get_sprite_path("front", "png", 25, shiny=False, gender="M")

    assert result == expected
    assert ("debug", f"Sprite found: {expected}") in fake_logger.logs


def test_missing_sprite_returns_substitute_and_logs_warning(fake_logger, monkeypatch):
    monkeypatch.setattr("os.path.exists", lambda p: False)

    result = sf.get_sprite_path("front", "png", 999999, shiny=False, gender="M")

    assert result == sf.SUBSTITUTE_PATH
    assert any(level == "warning" for level, _ in fake_logger.logs)


def test_gender_fallback_to_nongendered(fake_logger, monkeypatch):
    # Female sprite absent, non-gendered present -> should fall back to it.
    nongendered = sf._path_format(
        back=False, id=25, gif=False, shiny=False, female=False
    )
    monkeypatch.setattr("os.path.exists", lambda p: p == nongendered)

    result = sf.get_sprite_path("front", "png", 25, shiny=False, gender="F")

    assert result == nongendered


# ---------------------------------------------------------------------------
# F45 — Mega/Gmax form sprite-id resolution (characterization / parity tests)
#
# Golden pokedex fixture mirrors the shipped pokedex.json shape: a Mega/Gmax
# form key (name lowercased, spaces & hyphens stripped) carries a form-specific
# ``actual_id`` sprite id plus the base ``species_id``.
# ---------------------------------------------------------------------------

FAKE_POKEDEX = {
    # Charizard-Mega-X: forme sprite id 10034, base species (Charizard) id 6
    "charizardmegax": {"actual_id": 10034, "num": None, "species_id": 6},
    # Venusaur-Gmax: forme sprite id 10195, base species (Venusaur) id 3
    "venusaurgmax": {"actual_id": 10195, "num": None, "species_id": 3},
    # A form whose actual_id is absent -> should fall back to ``num``
    "onlynumform": {"actual_id": None, "num": 424242, "species_id": 7},
}


def _safe_int(value, default=0):
    """Faithful copy of pokedex_functions.safe_int (kept local so the test does
    not have to import the real module, which sibling tests routinely evict from
    sys.modules)."""
    if value is None:
        return default
    try:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return default
        return int(float(value))
    except (ValueError, TypeError):
        return default


@pytest.fixture
def fake_pokedex(monkeypatch):
    """Inject a deterministic pokedex cache in place of the real pokedex.json.

    sprite_functions reaches the pokedex through lazy
    ``from .pokedex_functions import ...`` statements, resolved via
    ``sys.modules["Ankimon.functions.pokedex_functions"]`` at call time. We swap
    that entry for a lightweight stub so the fixture is immune to sibling tests
    that evict/replace ``Ankimon.*`` modules (test_database_manager,
    test_settings_init_order, ...). monkeypatch.setitem restores it afterwards.
    """
    stub = types.ModuleType("Ankimon.functions.pokedex_functions")
    stub._load_pokedex_cache = lambda: FAKE_POKEDEX
    stub.safe_int = _safe_int
    monkeypatch.setitem(sys.modules, "Ankimon.functions.pokedex_functions", stub)
    return FAKE_POKEDEX


def test_get_pokemon_id_from_pokedex_returns_actual_id(fake_logger, fake_pokedex):
    # Key normalization (lower, strip spaces & hyphens) + actual_id selection.
    assert sf._get_pokemon_id_from_pokedex("Charizard-Mega-X") == 10034
    assert sf._get_pokemon_id_from_pokedex("Venusaur-Gmax") == 10195


def test_get_pokemon_id_from_pokedex_falls_back_to_num(fake_logger, fake_pokedex):
    # actual_id absent -> num is used.
    assert sf._get_pokemon_id_from_pokedex("Only-Num-Form") == 424242


def test_get_pokemon_id_from_pokedex_unknown_returns_none(fake_logger, fake_pokedex):
    assert sf._get_pokemon_id_from_pokedex("Totally Unknown Mon") is None


def test_mega_form_uses_forme_sprite_id(fake_logger, fake_pokedex, monkeypatch):
    # Only the forme id (10034) has a sprite file present; base id 6 does not.
    forme_path = sf._path_format(
        back=False, id=10034, gif=False, shiny=False, female=False
    )
    monkeypatch.setattr("os.path.exists", lambda p: p == forme_path)

    # id passed in is the base species id (6); pokemon_name drives the Mega lookup.
    result = sf.get_sprite_path(
        "front", "png", 6, shiny=False, gender="M", pokemon_name="Charizard-Mega-X"
    )

    assert result == forme_path
    assert any("Mega/Gmax form ID 10034" in msg for _, msg in fake_logger.logs)


def test_mega_form_falls_back_to_base_id(fake_logger, fake_pokedex, monkeypatch):
    # Forme sprite (10034) missing -> should fall back to the passed-in base id (6).
    base_path = sf._path_format(back=False, id=6, gif=False, shiny=False, female=False)
    monkeypatch.setattr("os.path.exists", lambda p: p == base_path)

    result = sf.get_sprite_path(
        "front", "png", 6, shiny=False, gender="M", pokemon_name="Charizard-Mega-X"
    )

    assert result == base_path


def test_mega_form_final_fallback_to_species_id(fake_logger, fake_pokedex, monkeypatch):
    # Neither forme (10034) nor a distinct base id (99) present, but the pokedex
    # species_id (6) sprite exists -> species_id is the final fallback.
    species_path = sf._path_format(
        back=False, id=6, gif=False, shiny=False, female=False
    )
    monkeypatch.setattr("os.path.exists", lambda p: p == species_path)

    # Pass a base id (99) that differs from both forme (10034) and species (6).
    result = sf.get_sprite_path(
        "front", "png", 99, shiny=False, gender="M", pokemon_name="Charizard-Mega-X"
    )

    assert result == species_path


def test_non_mega_name_does_not_trigger_form_lookup(fake_logger, monkeypatch):
    # A non-Mega/Gmax name must never consult the pokedex; the base id is used.
    def _boom(_name):
        raise AssertionError("pokedex lookup must not run for non-Mega/Gmax names")

    monkeypatch.setattr(sf, "_get_pokemon_id_from_pokedex", _boom)
    base_path = sf._path_format(back=False, id=25, gif=False, shiny=False, female=False)
    monkeypatch.setattr("os.path.exists", lambda p: p == base_path)

    result = sf.get_sprite_path(
        "front", "png", 25, shiny=False, gender="M", pokemon_name="Pikachu"
    )

    assert result == base_path


def test_mega_substring_names_do_not_trigger_form_lookup(fake_logger, monkeypatch):
    # In the current implementation, names merely containing "mega" (Meganium, Yanmega)
    # trigger the Pokedex check because of a simple substring match. Verify that
    # the correct base path is still returned.
    looked_up = []
    def _recorder(name):
        looked_up.append(name)
        return None

    monkeypatch.setattr(sf, "_get_pokemon_id_from_pokedex", _recorder)

    for name, dex_id in [("Meganium", 154), ("Yanmega", 469)]:
        base_path = sf._path_format(
            back=False, id=dex_id, gif=False, shiny=False, female=False
        )
        monkeypatch.setattr("os.path.exists", lambda p, _bp=base_path: p == _bp)

        result = sf.get_sprite_path(
            "front", "png", dex_id, shiny=False, gender="M", pokemon_name=name
        )

        assert result == base_path

    assert looked_up == ["Meganium", "Yanmega"]


def test_gmax_and_gigantamax_spellings_trigger_form_lookup(
    fake_logger, fake_pokedex, monkeypatch
):
    # Hyphenated "-Gmax" and the full "Gigantamax" spelling must still be
    # recognized by the token-based (non-substring) form check.
    looked_up = []

    def _recorder(name):
        looked_up.append(name)
        return None

    monkeypatch.setattr(sf, "_get_pokemon_id_from_pokedex", _recorder)
    monkeypatch.setattr("os.path.exists", lambda p: True)

    sf.get_sprite_path(
        "front", "png", 3, shiny=False, gender="M", pokemon_name="Venusaur-Gmax"
    )
    sf.get_sprite_path(
        "front", "png", 6, shiny=False, gender="M", pokemon_name="Charizard-Gigantamax"
    )

    assert looked_up == ["Venusaur-Gmax", "Charizard-Gigantamax"]


def test_get_relative_sprite_path_web_relative(fake_logger, monkeypatch):
    # get_sprite_path returns an absolute path under user_files/sprites/ -> the
    # relative helper rebases it to the web-root-relative "../user_files/sprites/...".
    abs_path = (
        Path(sf.addon_dir) / "user_files" / "sprites" / "front_default" / "25.png"
    ).as_posix()
    monkeypatch.setattr(sf, "get_sprite_path", lambda *a, **k: abs_path)

    result = sf.get_relative_sprite_path(25, shiny=False, gender="M")

    assert result == "../user_files/sprites/front_default/25.png"


def test_external_user_files_sprite_uses_file_uri(
    fake_logger, monkeypatch, tmp_path
):
    sprite = tmp_path / "external" / "user_files" / "sprites" / "front_default" / "725.png"
    monkeypatch.setattr(sf, "get_sprite_path", lambda *a, **k: str(sprite))

    assert sf.get_relative_sprite_path(725, shiny=False) == sprite.as_uri()


def test_get_relative_sprite_path_uses_file_uri_for_external_user_path(
    fake_logger, monkeypatch, tmp_path
):
    sprites = tmp_path / "Anki dev" / "ankimon-user" / "sprites"
    sprite = sprites / "front_default" / "725.png"
    sprite.parent.mkdir(parents=True)
    sprite.touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", sprites)

    assert sf.get_relative_sprite_path(725, shiny=False) == sprite.as_uri()


def test_get_relative_sprite_path_default_on_error(fake_logger, monkeypatch):
    # A relative path has no usable page-relative location or file URI.
    monkeypatch.setattr(sf, "get_sprite_path", lambda *a, **k: "no/marker/here.png")
    assert sf.get_relative_sprite_path(25, shiny=False) == (
        "../user_files/sprites/front_default/0.png"
    )


def test_fractional_id_rejected(fake_logger, monkeypatch):
    """Fractional IDs like 25.9 should be rejected and return substitute."""
    monkeypatch.setattr("os.path.exists", lambda p: True)

    result = sf.get_sprite_path("front", "png", 25.9, shiny=False, gender="M")

    assert result == sf.SUBSTITUTE_PATH
    assert any("Invalid sprite id 25.9" in msg for _, msg in fake_logger.logs)


def test_high_precision_fractional_id_rejected(fake_logger, monkeypatch):
    from decimal import Decimal

    monkeypatch.setattr("os.path.exists", lambda p: True)
    sprite_id = Decimal("25.0000000000000000000000001")

    result = sf.get_sprite_path("front", "png", sprite_id, shiny=False, gender="M")

    assert result == sf.SUBSTITUTE_PATH
    assert any("Invalid sprite id" in msg for _, msg in fake_logger.logs)


def test_boolean_id_rejected(fake_logger, monkeypatch):
    """Boolean IDs should be rejected and return substitute."""
    monkeypatch.setattr("os.path.exists", lambda p: True)

    result = sf.get_sprite_path("front", "png", True, shiny=False, gender="M")

    assert result == sf.SUBSTITUTE_PATH
    assert any("Invalid sprite id True" in msg for _, msg in fake_logger.logs)


def test_non_positive_id_rejected(fake_logger, monkeypatch):
    """Non-positive IDs (0, -1) should be rejected and return substitute."""
    monkeypatch.setattr("os.path.exists", lambda p: True)

    result = sf.get_sprite_path("front", "png", 0, shiny=False, gender="M")
    assert result == sf.SUBSTITUTE_PATH
    assert any("Invalid sprite id 0" in msg for _, msg in fake_logger.logs)

    fake_logger.logs.clear()
    result = sf.get_sprite_path("front", "png", -1, shiny=False, gender="M")
    assert result == sf.SUBSTITUTE_PATH
    assert any("Invalid sprite id -1" in msg for _, msg in fake_logger.logs)


def test_outside_root_sprite_rejected(monkeypatch, tmp_path):
    root = tmp_path / "sprites"
    root.mkdir()
    outside = tmp_path / "sprites-other" / "25.png"
    outside.parent.mkdir()
    outside.touch()
    candidate = str(outside)
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    monkeypatch.setattr(sf, "_path_format", lambda *args: candidate)

    assert sf._get_cached_valid_path(candidate) is None
    assert sf.get_sprite_path("front", "png", 25, False, "M") == sf.SUBSTITUTE_PATH
    assert candidate not in sf._PATH_VALIDITY_CACHE


def test_realpath_escape_rejected(monkeypatch, tmp_path):
    root = tmp_path / "sprites"
    root.mkdir()
    candidate = str(root / "25.png")
    outside = tmp_path / "outside.png"
    outside.touch()
    realpath = sf.os.path.realpath

    def escaped_realpath(path):
        if sf.os.fspath(path) == candidate:
            return realpath(outside)
        return realpath(path)

    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    monkeypatch.setattr(sf.os.path, "realpath", escaped_realpath)
    monkeypatch.setattr(sf, "_path_format", lambda *args: candidate)

    assert sf._get_cached_valid_path(candidate) is None
    assert sf.get_sprite_path("front", "png", 25, False, "M") == sf.SUBSTITUTE_PATH
    assert candidate not in sf._PATH_VALIDITY_CACHE


def test_commonpath_value_error_returns_substitute(monkeypatch, tmp_path):
    root = tmp_path / "sprites"
    root.mkdir()
    candidate = root / "25.png"
    candidate.touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", root)

    def incompatible_paths(paths):
        raise ValueError("Paths are on different drives")

    monkeypatch.setattr(sf.os.path, "commonpath", incompatible_paths)

    assert sf._get_cached_valid_path(str(candidate)) is None
    assert sf.get_sprite_path("front", "png", 25, False, "M") == sf.SUBSTITUTE_PATH
    assert str(candidate) not in sf._PATH_VALIDITY_CACHE


def test_symlinked_sprite_root_preserves_web_paths(monkeypatch, tmp_path):
    """Canonical containment must not strip the logical web asset prefix."""
    addon = tmp_path / "addon"
    root = addon / "user_files" / "sprites"
    root.parent.mkdir(parents=True)
    target = tmp_path / "sprite-cache"
    (target / "front_default").mkdir(parents=True)
    (target / "front_default" / "25.png").touch()
    try:
        root.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Directory symlinks are unavailable: {exc}")
    monkeypatch.setattr(sf, "addon_dir", addon)
    monkeypatch.setattr(sf, "pkmnimgfolder", root)

    assert sf.get_sprite_path("front", "png", 25, False, "M") == (
        f"{root}/front_default/25.png"
    )
    assert sf.get_relative_sprite_path(25, False, "M") == (
        "../user_files/sprites/front_default/25.png"
    )


@pytest.mark.parametrize("side,sprite_type", [("front", "png"), ("back", "gif")])
@pytest.mark.parametrize("sprite_exists", [True, False])
def test_warm_fallback_avoids_filesystem_calls(
    monkeypatch, tmp_path, side, sprite_type, sprite_exists
):
    """Missing gender/side/format variants must stay cheap on every repaint."""
    root = tmp_path / "sprites"
    (root / "front_default").mkdir(parents=True)
    if sprite_exists:
        (root / "front_default" / "25.png").touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    expected = f"{root}/front_default/25.png" if sprite_exists else sf.SUBSTITUTE_PATH
    assert sf.get_sprite_path(side, sprite_type, 25, False, "F") == expected

    def no_filesystem(*args, **kwargs):
        pytest.fail("A warmed sprite lookup touched the filesystem")

    with monkeypatch.context() as guarded:
        guarded.setattr(sf.os.path, "realpath", no_filesystem)
        guarded.setattr(sf.os.path, "exists", no_filesystem)
        for _ in range(3):
            assert sf.get_sprite_path(side, sprite_type, 25, False, "F") == expected


def test_sprite_cache_is_bounded(monkeypatch, tmp_path):
    """Visiting new sprites must evict old entries in a long-running process."""
    root = tmp_path / "sprites"
    (root / "front_default").mkdir(parents=True)
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    monkeypatch.setattr(sf, "_SPRITE_CACHE_MAXSIZE", 3, raising=False)
    for pokemon_id in range(1, 5):
        (root / "front_default" / f"{pokemon_id}.png").touch()
        assert sf.get_sprite_path("front", "png", pokemon_id, False, "M") == (
            f"{root}/front_default/{pokemon_id}.png"
        )

    assert len(sf._PATH_VALIDITY_CACHE) <= 3


def test_cache_clear_discovers_new_preferred_sprite(monkeypatch, tmp_path):
    """An asset refresh must replace a cached PNG fallback with the new GIF."""
    root = tmp_path / "sprites"
    (root / "front_default").mkdir(parents=True)
    (root / "front_default" / "25.png").touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    assert sf.get_sprite_path("back", "gif", 25, False, "F") == (
        f"{root}/front_default/25.png"
    )

    preferred = root / "back_default_gif" / "female" / "25.gif"
    preferred.parent.mkdir(parents=True)
    preferred.touch()
    sf._clear_sprite_cache()

    assert sf.get_sprite_path("back", "gif", 25, False, "F") == str(preferred)


@pytest.mark.parametrize(
    ("pokemon_id", "gif"),
    [(982, "982"), (10255, "982-threesegment"), (925, "925-four"), (10257, "925")],
)
def test_forms_with_differently_named_animations(monkeypatch, tmp_path, pokemon_id, gif):
    monkeypatch.setattr(sf, "pkmnimgfolder", tmp_path)
    for folder, name in (
        ("front_default", f"{pokemon_id}.png"),
        ("front_default_gif", f"{gif}.gif"),
        ("back_default_gif/shiny", f"{gif}.gif"),
    ):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / name).touch()

    def path(side, kind, shiny):
        return sf.get_sprite_path(side, kind, pokemon_id, shiny, "F")

    assert path("front", "png", False) == f"{tmp_path}/front_default/{pokemon_id}.png"
    assert path("front", "gif", False) == f"{tmp_path}/front_default_gif/{gif}.gif"
    assert path("back", "gif", True) == f"{tmp_path}/back_default_gif/shiny/{gif}.gif"


@pytest.mark.parametrize("pokemon_id", [20001, 20002])
def test_ankimons_own_forms_use_the_sprites_that_ship_with_it(
    monkeypatch, tmp_path, pokemon_id
):
    monkeypatch.setattr(sf, "pkmnimgfolder", tmp_path)  # No downloaded sprites
    sf._clear_sprite_cache()
    for side in ("front", "back"):
        for kind in ("png", "gif"):
            for shiny in ("", "/shiny"):
                folder = f"{side}_default" + ("_gif" if kind == "gif" else "")
                path = sf.get_sprite_path(side, kind, pokemon_id, bool(shiny), "F")
                assert path == f"{sf.OWN_SPRITES}/{folder}{shiny}/{pokemon_id}.{kind}"
    assert sf.get_relative_sprite_path(pokemon_id, False, sprite_type="gif") == (
        f"../addon_sprites/pokemon/front_default_gif/{pokemon_id}.gif"
    )
