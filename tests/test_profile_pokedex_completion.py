"""Profile Pokédex-completion count (F18).

Dynamically loads the real ``AnkimonDB`` + ``ProfileData`` (+ the real
``pokedex_functions`` for its dedup helpers) against lightweight stand-ins for
the aqt/anki and sibling Ankimon modules, so the pure data logic can be exercised
without an Anki runtime.

Hermetic: every ``sys.modules`` entry is installed via ``monkeypatch.setitem``
so it is restored at teardown — the module-level stand-ins do NOT leak into the
rest of the Tier-1 suite. ProfileData reads state through the service seam
(``services.db``), not ``aqt.mw``, so the test injects the real temp DB there.
"""

import sys
import json
import types
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_src = Path(__file__).parent.parent / "src"


class MockLogger:
    def log(self, level, msg):
        pass

    def log_and_showinfo(self, level, msg):
        pass

    def _log(self, level, msg):
        pass


def _load_module(name, filepath, monkeypatch):
    """Load a real source file under ``name``, registered (and later restored)
    through monkeypatch so it never leaks into the wider test session."""
    spec = importlib.util.spec_from_file_location(name, filepath)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, mod)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def profile_env(tmp_path, monkeypatch):
    """Hermetic loader for AnkimonDB + ProfileData + pokedex_functions."""

    # --- aqt / anki stand-ins (never actually exercised here) ---
    for name in [
        "aqt",
        "aqt.qt",
        "aqt.utils",
        "aqt.gui_hooks",
        "aqt.operations",
        "aqt.reviewer",
        "aqt.webview",
        "aqt.main",
        "anki",
        "anki.hooks",
        "anki.collection",
        "anki.models",
        "anki.notes",
        "anki.template",
        "anki.buildinfo",
    ]:
        monkeypatch.setitem(sys.modules, name, MagicMock())

    class MockResources:
        user_path = tmp_path

        def __getattr__(self, name):
            return tmp_path / name

    # --- Ankimon parent-package stand-ins so relative imports resolve without
    #     pulling the aqt-coupled addon composition root. ---
    monkeypatch.setitem(sys.modules, "Ankimon", types.ModuleType("Ankimon"))
    monkeypatch.setitem(sys.modules, "Ankimon.resources", MockResources())
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.utils", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj", MagicMock())
    monkeypatch.setitem(
        sys.modules, "Ankimon.functions", types.ModuleType("Ankimon.functions")
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.ankimon_profile_web",
        types.ModuleType("Ankimon.ankimon_profile_web"),
    )

    # Service seam stand-in: the test injects the real temp DB onto services.db.
    services_mod = types.ModuleType("Ankimon.services")
    services_mod.services = types.SimpleNamespace(
        db=None, main_pokemon=None, settings=None
    )
    monkeypatch.setitem(sys.modules, "Ankimon.services", services_mod)

    # pokedex_functions imports these sibling modules at top level; the test
    # path never calls into them, so lightweight mocks satisfy the imports.
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.error_handler", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.pokemon_obj", MagicMock())
    monkeypatch.setitem(
        sys.modules, "Ankimon.functions.learnset_retrieval", MagicMock()
    )
    # No Pokémon here has locked moves to carry over when it is saved again.
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.move_locks",
        types.SimpleNamespace(carry=lambda stored, pokemon: pokemon),
    )
    _load_module(
        "Ankimon.functions.monthly_challenges",
        _src / "Ankimon" / "functions" / "monthly_challenges.py",
        monkeypatch,
    )

    # --- load the real modules under test against the stand-ins ---
    db_mod = _load_module(
        "Ankimon.pyobj.database_manager",
        _src / "Ankimon" / "pyobj" / "database_manager.py",
        monkeypatch,
    )
    monkeypatch.setattr(db_mod, "user_path", tmp_path, raising=False)

    pf = _load_module(
        "Ankimon.functions.pokedex_functions",
        _src / "Ankimon" / "functions" / "pokedex_functions.py",
        monkeypatch,
    )

    profile_mod = _load_module(
        "Ankimon.ankimon_profile_web.profile_data",
        _src / "Ankimon" / "ankimon_profile_web" / "profile_data.py",
        monkeypatch,
    )

    db = db_mod.AnkimonDB(MockLogger())

    return types.SimpleNamespace(
        db=db,
        ProfileData=profile_mod.ProfileData,
        describe_sprite=profile_mod._describe_sprite,
        pf=pf,
        services=services_mod.services,
    )


def test_profile_pokedex_completion(profile_env):
    """
    Verifies that the Profile Pokédex count (ProfileData._collection_stats,
    routed through the service seam ``services.db``):
    1. Deduplicates special forms (Megas, regional variants) to their base
       species_id, so a Mega and its base species count once.
    2. Counts currently-owned box Pokémon.

    NOTE: exp's version also folded in released-history and explicitly-marked
    caught IDs (the ``get_all_pokemon_ids`` history/caught merge +
    ``mark_as_caught``). That merge is a separate, later pokedex-completion DB
    leaf that is not part of this web-shell unit, so this test exercises the
    dedup path against currently-owned Pokémon only.
    """
    db = profile_env.db
    pf = profile_env.pf
    ProfileData = profile_env.ProfileData

    # Region-returning settings stub + inject the real DB onto the seam.
    settings_obj = MagicMock()
    settings_obj.get.return_value = "red"
    profile_env.services.db = db
    profile_env.services.settings = settings_obj

    # Miniature in-memory Pokédex caches (bypass the JSON file load).
    pf._pokedex_cache = {
        "charizard": {"species_id": 6, "actual_id": 3, "name": "Charizard"},
        "charizardmega": {
            "species_id": 6,
            "actual_id": 10091,
            "name": "Charizard-Mega-X",
        },
        "bulbasaur": {"species_id": 1, "actual_id": 1, "name": "Bulbasaur"},
        "vulpix": {"species_id": 37, "actual_id": 37, "name": "Vulpix"},
        "vulpixalola": {"species_id": 37, "actual_id": 10100, "name": "Vulpix-Alola"},
        "oddish": {"species_id": 43, "actual_id": 43, "name": "Oddish"},
    }
    pf._pokedex_id_index = {
        3: "charizard",
        10091: "charizardmega",
        1: "bulbasaur",
        37: "vulpix",
        10100: "vulpixalola",
        43: "oddish",
    }

    # Currently-owned box Pokémon spanning a base species, its Mega, and a
    # regional form of a different species. The Mega must dedupe onto the base
    # species, so the dex count treats 4 owned Pokémon as 3 species.
    db.save_pokemon(
        {
            "individual_id": "c1",
            "id": 3,
            "name": "Charizard",
            "level": 50,
            "shiny": False,
        }
    )
    # Mega Charizard X (species_id 6) -> deduplicated onto base Charizard.
    db.save_pokemon(
        {
            "individual_id": "c2",
            "id": 10091,
            "name": "Charizard-Mega-X",
            "level": 60,
            "shiny": False,
        }
    )
    db.save_pokemon(
        {
            "individual_id": "b1",
            "id": 1,
            "name": "Bulbasaur",
            "level": 15,
            "shiny": False,
        }
    )
    # Alolan Vulpix (species_id 37) — regional form of Vulpix.
    db.save_pokemon(
        {
            "individual_id": "v1",
            "id": 10100,
            "name": "Vulpix-Alola",
            "level": 20,
            "shiny": False,
        }
    )

    # Oddish (species_id 43) is in history (released/no longer owned).
    # This should be included in the unique Pokedex count (dex_seen), but not in the currently owned box count (caught).
    db.add_to_history(
        {
            "individual_id": "odd1",
            "id": 43,
            "name": "Oddish",
            "level": 12,
            "shiny": False,
        }
    )

    trainer_card = MagicMock()
    trainer_card.highest_pokemon_level.return_value = 60
    profile = ProfileData(
        addon_dir=Path("/tmp"),
        trainer_card=trainer_card,
        settings_obj=settings_obj,
        logger=MagicMock(),
    )

    stats = profile._collection_stats()

    # Caught currently in box = 4 (2 Charizards + Bulbasaur + Alolan Vulpix).
    assert stats["caught"] == 4
    # Dex unique base species caught = 4 (species 6 + 1 + 37 + 43); Mega Charizard X
    # dedupes onto base Charizard (species 6), and Oddish from history is included.
    assert stats["dex_seen"] == 4
    assert stats["shinies"] == 0
    assert stats["highest_level"] == 60


@pytest.mark.parametrize("secret", [20, 21, 32, 46, 48, 60, 64, 68, 69])
def test_secret_badge_stays_hidden_until_earned(profile_env, monkeypatch, secret):
    """The Profile must not give away an easter egg, even as a locked badge."""
    badges = _load_module(
        "Ankimon.functions.badges_functions",
        _src / "Ankimon" / "functions" / "badges_functions.py",
        monkeypatch,
    )
    profile_env.services.db = profile_env.db
    monkeypatch.setattr(profile_env.db, "is_migrated", lambda: True)
    assert secret in badges.SECRET_BADGES and len(badges.SECRET_BADGES) == 9

    def grid():
        card = types.SimpleNamespace(badges=badges.get_achieved_badges())
        profile = profile_env.ProfileData(_src / "Ankimon", card, None, None)
        badge_grid = profile._badge_grid()
        for badge in badge_grid:  # The page counts all but the secret ones.
            assert badge["secret"] == (badge["id"] in badges.SECRET_BADGES)
        return {badge["id"]: badge["unlocked"] for badge in badge_grid}

    before = grid()
    assert secret not in before
    assert before[1] is False  # Ordinary locked badges are still listed.

    achievements = {}
    badges.receive_badge(secret, achievements)
    assert grid() == {**before, secret: True}


def test_new_profile_has_no_placeholder_text(profile_env, monkeypatch):
    """Before the first catch the main Pokémon is a stand-in that asks for a restart.

    The Profile used to show its name as the favorite Pokémon.
    """
    _load_module(
        "Ankimon.functions.badges_functions",
        _src / "Ankimon" / "functions" / "badges_functions.py",
        monkeypatch,
    )
    settings = {"trainer.sprite": "ash"}
    profile_env.services.db = profile_env.db
    profile_env.services.settings = settings
    card = types.SimpleNamespace(
        refresh=lambda: None,
        trainer_name="Ash",
        favorite_pokemon="Please Restart Anki",
        level=0,
        xp=0,
        total_xp=0,
        cash=0,
        league="Novice Trainer",
        badges=[],
        xp_for_next_level=lambda: 0,
        highest_pokemon_level=lambda: 0,
    )
    data = profile_env.ProfileData(
        _src / "Ankimon", card, settings, None
    ).get_profile_data()

    assert "Restart" not in str(data)
    assert data["favorite"] is data["highest"] is data["friendship"] is None
    assert data["team"] == data["recent"] == []
    assert data["caught"] == data["dex_seen"] == data["shinies"] == 0


@pytest.mark.parametrize("gift", [False, True])
@pytest.mark.parametrize("shiny", [False, True])
def test_every_stub_says_if_the_pokemon_is_shiny_or_a_gift(
    profile_env, monkeypatch, shiny, gift
):
    """Profile and Team draw the name of the first in gold and of the second in purple."""
    profile_env.services.db = profile_env.db
    monkeypatch.setattr(profile_env.ProfileData, "_sprite_url", lambda self, p: "")
    pd = profile_env.ProfileData.__new__(profile_env.ProfileData)
    pd._roster_cache = None
    mon = {"individual_id": "a", "id": 25, "name": "pikachu", "level": 9, "shiny": shiny}
    profile_env.db.save_main_pokemon(mon | {"gift_id": "one"} if gift else mon)
    profile_env.db.save_team([{"individual_id": "a"}])
    team = pd._team_member_stubs()
    stubs = [
        *(pd._favorite_stub(), pd._highest_stub(), pd._friendship_stub()),
        *(*team, *pd._recent_catches(), *pd.get_roster_data()["choices"]),
        *(pd._resolve_stub("a", team), pd._resolve_stub("a")),
    ]
    assert len(stubs) == 8
    looks = {(bool(stub.get("s")), bool(stub.get("g"))) for stub in stubs}
    assert looks == {(shiny, gift)}


@pytest.mark.parametrize(
    "name, sublabel",
    [("red", ""), ("red-gen1", "Gen 1"), ("red-gen3frlg", "Gen 3 FRLG"), ("blue-gen1rbchampion", "Gen 1 RB Champion")],
)
def test_sprite_details_are_plain_words(profile_env, name, sublabel):
    assert profile_env.describe_sprite(name, {"red", "blue"})[1] == sublabel


def test_badge_names_are_tidy():
    """Names stay short, and the badge pop-up adds its own "!"."""
    badges = json.loads(
        (_src / "Ankimon" / "addon_files" / "badges.json").read_text(encoding="utf-8")
    )
    names = [name for name in badges.values() if name not in ("changed", "Add")]
    assert len(names) == len(set(names)) == 28
    for name in names:
        assert len(name) <= 33 and not name.endswith("!"), name
        assert "Pokemon" not in name, name
def test_spinda_stubs_carry_what_places_the_spots(profile_env, monkeypatch):
    """Every profile query must hand Spinda's IVs, gender and nature to the
    sprite lookup, which places the spots by them. Checks the column positions of each query too."""
    db = profile_env.db
    settings_obj = MagicMock()
    settings_obj.get.side_effect = lambda key, default=None: default
    profile_env.services.db = db
    profile_env.services.settings = settings_obj

    iv = {"hp": 19, "atk": 16, "def": 21, "spa": 17, "spd": 3, "spe": 29}
    db.save_pokemon(
        {
            "individual_id": "s1",
            "id": 327,
            "name": "spinda",
            "level": 33,
            "shiny": False,
            "gender": "F",
            "friendship": 70,
            "iv": iv,
            "nature": "Hardy",
        }
    )
    seen = []
    monkeypatch.setattr(
        profile_env.ProfileData,
        "_sprite_url",
        lambda self, p: (
            seen.append((p.get("iv"), p.get("gender"), p.get("nature")))
            or "spotted.png"
        ),
    )
    pd = profile_env.ProfileData.__new__(profile_env.ProfileData)
    pd.settings_obj = settings_obj
    pd._roster_cache = None

    assert pd._highest_stub()["l"] == 33
    assert pd._friendship_stub()["fr"] == 70
    assert pd._recent_catches()[0]["sprite"] == "spotted.png"
    assert pd.get_roster_data()["choices"][0]["sprite"] == "spotted.png"
    assert seen == [(iv, "F", "Hardy")] * 4


@pytest.mark.parametrize(
    "gif_in_collection,team_mode,kinds",
    [
        (False, "animated", ["gif", "png"]),
        (True, "static", ["gif", "png"]),
        (False, "static", ["png"]),
    ],
)
def test_animated_team_page_has_spinda_painted(
    profile_env, monkeypatch, gif_in_collection, team_mode, kinds
):
    """The team page has its own sprite mode, apart from the collection's."""
    values = {
        "gui.gif_in_collection": gif_in_collection,
        "ankidex.spriteMode": team_mode,
    }
    settings_obj = MagicMock()
    settings_obj.get.side_effect = lambda key, default=None: values.get(key, default)
    profile_env.services.settings = settings_obj
    asked = []
    spinda = types.ModuleType("Ankimon.functions.spinda")
    spinda.SPINDA_ID = 327
    sprites = types.ModuleType("Ankimon.functions.sprite_functions")
    sprites.get_relative_sprite_path = lambda *args: asked.append(args[4]) or args[4]
    monkeypatch.setitem(sys.modules, spinda.__name__, spinda)
    monkeypatch.setitem(sys.modules, sprites.__name__, sprites)
    pd = profile_env.ProfileData.__new__(profile_env.ProfileData)
    pd.settings_obj = settings_obj

    assert pd._sprite_url({"id": 327, "name": "spinda", "iv": {"hp": 1}}) == "png"
    assert asked == kinds


def test_switching_the_team_page_to_animated_requests_every_spinda(
    profile_env, monkeypatch
):
    db = profile_env.db
    profile_env.services.db = db
    settings_obj = MagicMock()
    settings_obj.get.side_effect = lambda key, default=None: default
    profile_env.services.settings = settings_obj
    spinda = types.ModuleType("Ankimon.functions.spinda")
    spinda.SPINDA_ID = 327
    monkeypatch.setitem(sys.modules, spinda.__name__, spinda)
    for number, (id, name) in enumerate([(327, "spinda"), (327, "spinda"), (1, "x")]):
        db.save_pokemon(
            {
                "individual_id": f"p{number}",
                "id": id,
                "name": name,
                "level": 5,
                "gender": "F",
                "iv": {"hp": number},
                "nature": "Hardy",
            }
        )
    seen = []
    monkeypatch.setattr(
        profile_env.ProfileData, "_sprite_url", lambda self, p: seen.append(p)
    )
    pd = profile_env.ProfileData.__new__(profile_env.ProfileData)
    pd.settings_obj = settings_obj
    pd.request_spinda_animations()
    assert [(p["id"], p["iv"], p["gender"], p["nature"]) for p in seen] == [
        (327, {"hp": 0}, "F", "Hardy"),
        (327, {"hp": 1}, "F", "Hardy"),
    ]
