import csv
import json
import os
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

ANKIMON_SRC = Path(__file__).resolve().parent.parent / "src"
ANKIMON_DIR = ANKIMON_SRC / "Ankimon"
DATA_DIR = ANKIMON_DIR / "data_files"
SPRITES_DIR = ANKIMON_DIR / "user_files" / "sprites"
BUNDLED_ITEMS_DIR = ANKIMON_DIR / "addon_sprites" / "items"


try:
    import pytest

    @pytest.fixture(autouse=True)
    def _isolate_sys_modules():
        """Snapshot and restore sys.modules so this suite never leaks or inherits mocks."""
        saved = dict(sys.modules)
        for mod_name in list(sys.modules):
            if mod_name == "Ankimon" or mod_name.startswith("Ankimon."):
                sys.modules.pop(mod_name, None)
        try:
            yield
        finally:
            for key in list(sys.modules):
                if key not in saved:
                    sys.modules.pop(key, None)
            sys.modules.update(saved)
except ImportError:
    pass


def _ensure_mock_ankimon_env():
    def mock_pkg(name):
        if name not in sys.modules:
            m = MagicMock()
            m.__path__ = []
            sys.modules[name] = m

    for mod in (
        "aqt",
        "aqt.utils",
        "aqt.gui_hooks",
        "aqt.qt",
        "aqt.webview",
        "aqt.theme",
        "markdown",
        "requests",
        "PyQt6",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "PyQt6.QtWidgets",
        "PyQt6.QtMultimedia",
        "anki",
        "anki.buildinfo",
        "anki.hooks",
        "anki.utils",
    ):
        if mod.startswith("aqt"):
            # Never mutate a preloaded aqt module from another test: replace
            # it with a scoped stub that _isolate_sys_modules / _with_clean_modules restores.
            existing = sys.modules.get(mod)
            if getattr(existing, "_mariomon_test_stub", None) is not True:
                m = MagicMock()
                m.__path__ = []
                m._mariomon_test_stub = True
                sys.modules[mod] = m
        else:
            mock_pkg(mod)
    aqt_mod = sys.modules["aqt"]
    aqt_mod.mw = MagicMock()
    aqt_mod.mw.pm.name = "test_profile"
    if str(ANKIMON_SRC) not in sys.path:
        sys.path.insert(0, str(ANKIMON_SRC))
    if "Ankimon" not in sys.modules:
        pkg = types.ModuleType("Ankimon")
        pkg.__path__ = [str(ANKIMON_DIR)]
        sys.modules["Ankimon"] = pkg


def test_default_flag_and_schema():
    cfg = json.loads((ANKIMON_DIR / "config.json").read_text("utf-8"))
    assert cfg.get("misc.mariomon") is False

    settings_src = (ANKIMON_DIR / "pyobj" / "settings.py").read_text("utf-8")
    assert '"misc.mariomon": False' in settings_src

    schema_src = (ANKIMON_DIR / "ankimon_items_web" / "settings_schema.py").read_text(
        "utf-8"
    )
    assert '"Pokémon Generations"' in schema_src
    assert '"key": "misc.mariomon"' in schema_src


def test_data_files_and_moves_integrity():
    pdex = json.loads((DATA_DIR / "pokedex.json").read_text("utf-8"))
    ls = json.loads((DATA_DIR / "learnsets.json").read_text("utf-8"))
    mv = json.loads((DATA_DIR / "moves.json").read_text("utf-8"))
    flavor = json.loads(
        (ANKIMON_DIR / "ankidex" / "pokedex_flavor.json").read_text("utf-8")
    )

    mariomon_by_id = {
        v["actual_id"]: k
        for k, v in pdex.items()
        if isinstance(v.get("actual_id"), int) and 20001 <= v["actual_id"] <= 20162
    }
    assert len(mariomon_by_id) == 162
    assert "hammerthrow" in mv

    for aid in range(20001, 20163):
        key = mariomon_by_id[aid]
        assert key in ls
        assert str(aid) in flavor and flavor[str(aid)]
        for move_key in ls[key]["learnset"]:
            assert move_key in mv, f"Missing move {move_key} in data_files/moves.json"

    for csv_name, col in (
        ("pokemon.csv", "id"),
        ("pokemon_stats.csv", "pokemon_id"),
        ("pokemon_species_names.csv", "pokemon_species_id"),
        ("pokemon_species_flavor_text.csv", "species_id"),
    ):
        with open(DATA_DIR / csv_name, "r", encoding="utf-8") as f:
            ids = {int(r[col]) for r in csv.DictReader(f) if r[col].isdigit()}
        for aid in range(20001, 20163):
            assert aid in ids, f"Missing {aid} in {csv_name}"

    with open(DATA_DIR / "pokemon_species.csv", "r", encoding="utf-8") as f:
        species_ids = {int(r["id"]) for r in csv.DictReader(f) if r["id"].isdigit()}
    for aid in range(20001, 20153):
        assert aid in species_ids, f"Missing {aid} in pokemon_species.csv"

    with open(DATA_DIR / "items.csv", "r", encoding="utf-8") as f:
        item_ids = {
            int(r["id"]): r["identifier"]
            for r in csv.DictReader(f)
            if r["id"].isdigit()
        }
    expected_items = (
        (30001, "red-shell"),
        (30002, "blue-shell"),
        (30003, "yellow-shell"),
        (30004, "green-shell"),
        (30005, "star-bits"),
        (30006, "mushroom"),
        (30007, "nut"),
        (30008, "super-nut"),
        (30009, "yoshi-cookie"),
        (30010, "super-shroom"),
        (30011, "ultra-nut"),
        (30012, "max-nut"),
        (30013, "ultra-shroom"),
        (30014, "max-mushroom"),
        (30015, "golden-shroom"),
        (30016, "1-up-mushroom"),
        (30017, "1-up-dx"),
        (30018, "plumber-cap"),
        (30019, "baseball-cap"),
        (30020, "helmet-cap"),
        (30021, "crown-cap"),
        (30022, "employee-cap"),
        (30023, "chef-cap"),
        (30024, "pirate-cap"),
        (30025, "party-cap"),
        (30026, "scuba-cap"),
        (30027, "fedora-cap"),
        (30028, "sombrero-cap"),
        (30029, "football-cap"),
        (30030, "cowboy-cap"),
        (30031, "top-cap"),
        (30032, "explorer-cap"),
        (30033, "legacy-cap"),
        (30034, "warp-pipe"),
        (30035, "hp-bean"),
        (30036, "atk-bean"),
        (30037, "def-bean"),
        (30038, "spa-bean"),
        (30039, "spd-bean"),
        (30040, "speed-bean"),
    )
    items_json = json.loads(
        (ANKIMON_DIR / "addon_files" / "items.json").read_text("utf-8")
    )
    with open(DATA_DIR / "item_names.csv", "r", encoding="utf-8") as f:
        name_ids = {
            int(r["item_id"]) for r in csv.DictReader(f) if r["item_id"].isdigit()
        }
    with open(DATA_DIR / "item_flavor_text.csv", "r", encoding="utf-8") as f:
        flavor_ids = {
            int(r["item_id"]) for r in csv.DictReader(f) if r["item_id"].isdigit()
        }
    for iid, ident in expected_items:
        assert item_ids.get(iid) == ident
        assert iid in name_ids, f"Missing {iid} in item_names.csv"
        assert iid in flavor_ids, f"Missing {iid} in item_flavor_text.csv"
        assert f"{ident}.png" in items_json, f"Missing {ident}.png in items.json"
        assert (BUNDLED_ITEMS_DIR / f"{ident}.png").is_file()


def test_tiers_consistent_between_encounter_data_and_resources():
    _ensure_mock_ankimon_env()
    from Ankimon.functions import encounter_data
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "res_probe", ANKIMON_DIR / "resources.py"
    )
    res = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(res)

    all_mariomon = set(range(20001, 20163))
    battle_only = {20153, 20154, 20155, 20156, 20157, 20158, 20159, 20162}
    wild_mariomon = all_mariomon - battle_only
    ed_sets = {
        "Normal": set(encounter_data.NORMAL) & all_mariomon,
        "Baby": set(encounter_data.BABY) & all_mariomon,
        "Legendary": set(encounter_data.LEGENDARY) & all_mariomon,
        "Mythical": set(encounter_data.MYTHICAL) & all_mariomon,
    }
    res_sets = {
        k: set(res.POKEMON_TIERS[k]) & all_mariomon
        for k in ("Normal", "Baby", "Legendary", "Mythical")
    }
    assert ed_sets == res_sets
    assert battle_only.issubset(set(encounter_data.UNAVAILABLE))
    union = set().union(*ed_sets.values())
    assert union == wild_mariomon
    assert sum(len(v) for v in ed_sets.values()) == 154


def test_name_normalization_and_evolutions():
    _ensure_mock_ankimon_env()
    for sub in (
        "Ankimon.services",
        "Ankimon.poke_engine",
        "Ankimon.poke_engine.objects",
        "Ankimon.pyobj.pokemon_obj",
        "Ankimon.pyobj.error_handler",
        "Ankimon.pyobj.translator",
    ):
        if sub not in sys.modules:
            sys.modules[sub] = MagicMock()

    from Ankimon.functions.learnset_retrieval import get_random_moves_for_pokemon
    from Ankimon.functions.pokedex_functions import (
        check_evolution_by_item,
        search_pokedex,
    )
    from Ankimon.functions.pokemon_functions import pick_random_gender

    for display_name in (
        "Piranha Plant",
        "King Bob-Omb",
        "Mr. Blizzard",
        "Elite X-Naut",
        "Super Sonic",
        "Rex (Squished)",
    ):
        assert search_pokedex(display_name, "actual_id") >= 20001
        assert pick_random_gender(display_name) in ("M", "F", "N")
        moves = get_random_moves_for_pokemon(display_name, 50)
        assert len(moves) >= 1

    assert (
        check_evolution_by_item(20038, 30001) == 20040
    )  # Yoshi + Red Shell -> Red Yoshi
    assert (
        check_evolution_by_item(20038, 30002) == 20041
    )  # Yoshi + Blue Shell -> Blue Yoshi
    assert (
        check_evolution_by_item(20038, 30003) == 20042
    )  # Yoshi + Yellow Shell -> Yellow Yoshi
    assert (
        check_evolution_by_item(20044, 30004) == 20045
    )  # Crazee Dayzee + Green Shell -> Amazy Dayzee
    assert check_evolution_by_item(20109, 30005) == 20110  # Luma + Star Bits -> Lubba
    assert check_evolution_by_item(20075, 30001) == 20076  # Mollusque-Lanceur
    assert check_evolution_by_item(20123, 30002) == 20124  # Mr. Blizzard
    assert check_evolution_by_item(20131, 30003) == 20132  # Spindrift
    assert check_evolution_by_item(20001, 30001) is None


def test_encounter_toggle_sprites_and_credits():
    _ensure_mock_ankimon_env()
    for sub in (
        "Ankimon.singletons",
        "Ankimon.services",
        "Ankimon.pyobj.ankimon_tracker",
        "Ankimon.pyobj.pokemon_obj",
        "Ankimon.pyobj.reviewer_obj",
        "Ankimon.pyobj.test_window",
        "Ankimon.pyobj.trainer_card",
        "Ankimon.pyobj.InfoLogger",
        "Ankimon.pyobj.evolution_window",
        "Ankimon.pyobj.attack_dialog",
        "Ankimon.pyobj.translator",
        "Ankimon.functions.trainer_functions",
        "Ankimon.functions.badges_functions",
        "Ankimon.functions.drawing_utils",
        "Ankimon.business",
        "Ankimon.utils",
    ):
        if sub not in sys.modules:
            sys.modules[sub] = MagicMock()

    from Ankimon.functions import encounter_functions

    orig_settings = encounter_functions.settings_obj
    try:
        encounter_functions.settings_obj = {"misc.mariomon": False}
        assert encounter_functions.check_id_ok(20001) is False
        assert encounter_functions.check_id_ok(20162) is False
        encounter_functions.settings_obj = {"misc.mariomon": True}
        assert encounter_functions.check_id_ok(20001) is True
        assert encounter_functions.check_id_ok(20162) is True
    finally:
        encounter_functions.settings_obj = orig_settings

    # Opt-in full-pack validation: check every manifest path in the installed pack
    if os.environ.get("ANKIMON_VALIDATE_MARIOMON_PACK") == "1":
        from Ankimon.pyobj.sprite_updater import _mariomon_sprite_paths

        missing_paths = [
            rel for rel in _mariomon_sprite_paths() if not (SPRITES_DIR / rel).is_file()
        ]
        assert not missing_paths, (
            f"Missing {len(missing_paths)} Mariomon assets in {SPRITES_DIR}: "
            f"{missing_paths[:10]}"
        )
        assert (SPRITES_DIR / "front_default" / "20001.png").is_file()
        assert (SPRITES_DIR / "front_default" / "female" / "20099.png").is_file()
        assert (SPRITES_DIR / "front_default" / "shiny" / "20162.png").is_file()
        assert (SPRITES_DIR / "front_default" / "20152.png").is_file()
        assert (SPRITES_DIR / "front_default" / "shiny" / "20152.png").is_file()
        assert (SPRITES_DIR / "back_default" / "20152.png").is_file()
        assert (SPRITES_DIR / "back_default" / "shiny" / "20152.png").is_file()

    credits_html = (ANKIMON_DIR / "credits.html").read_text("utf-8")
    assert "Jordanos" in credits_html
    assert "Too Many Productions" in credits_html


def test_ankidex_gating_and_config_docs():
    _ensure_mock_ankimon_env()
    import importlib
    import sqlite3
    import tempfile

    # Import ankidex_data cleanly (uses Ankimon.functions.encounter_data only at top level).
    from Ankimon.ankidex import ankidex_data

    assert ankidex_data._empty_payload()["mariomonEnabled"] is False

    # Build a minimal SQLite DB stub matching get_ankidex_data expectations.
    class _FakeDB:
        def __init__(self):
            self.conn = sqlite3.connect(":memory:")
            self.conn.execute(
                "CREATE TABLE captured_pokemon (pokedex_id INTEGER, shiny INTEGER)"
            )
            self.conn.execute("CREATE TABLE pokemon_history (data TEXT)")

        def execute(self, sql, *args):
            return self.conn.execute(sql, *args)

        def get_caught_ids(self):
            return set()

        def get_seen_ids(self):
            return set()

    with tempfile.TemporaryDirectory(prefix="ankimon_dex_probe_") as tmpdir:
        fake_db = _FakeDB()
        orig_build = ankidex_data.build_encounterable_ids
        orig_i18n = ankidex_data._ankidex_i18n
        res_mod = importlib.import_module("Ankimon.resources")
        orig_user_sprites = res_mod.user_path_sprites
        try:
            ankidex_data.build_encounterable_ids = lambda _settings: set()
            ankidex_data._ankidex_i18n = lambda _settings, _ids=None: {}
            res_mod.user_path_sprites = ANKIMON_DIR / "user_files" / "sprites"
            payload_off = ankidex_data.get_ankidex_data(
                fake_db, {"misc.mariomon": False}
            )
            assert payload_off["mariomonEnabled"] is False
            assert payload_off["userSpritesBase"] == ""

            res_mod.user_path_sprites = Path(tmpdir) / "sprites"
            payload_on = ankidex_data.get_ankidex_data(fake_db, {"misc.mariomon": True})
            assert payload_on["mariomonEnabled"] is True
            assert payload_on["userSpritesBase"] == (Path(tmpdir) / "sprites").resolve().as_uri()
        finally:
            res_mod.user_path_sprites = orig_user_sprites
            ankidex_data.build_encounterable_ids = orig_build
            ankidex_data._ankidex_i18n = orig_i18n
            fake_db.conn.close()

    ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
    for token in (
        "shouldShowMariomon",
        "rebuildVisibleCatalog",
        "mariomonEnabled",
        "lastGlobalTotal",
    ):
        assert token in ankidex_js, f"Missing {token} in ankidex.js"

    config_md = (ANKIMON_DIR / "config.md").read_text("utf-8")
    assert "`misc.mariomon`" in config_md


def test_poke_engine_hammerthrow_registration():
    if not (ANKIMON_DIR / "poke_engine" / "objects.py").is_file():
        return

    def _run():
        _ensure_mock_ankimon_env()
        # Pop mocked or previously imported Ankimon/poke_engine modules so importing
        # the bridge tests genuine startup registration without calling _install_*.
        for mod_name in list(sys.modules):
            if mod_name == "Ankimon.poke_engine" or mod_name.startswith(
                "Ankimon.poke_engine."
            ) or mod_name == "Ankimon.functions.ankimon_hooks_to_poke_engine":
                sys.modules.pop(mod_name, None)

        import importlib

        from Ankimon.poke_engine import constants
        from Ankimon.poke_engine.data import all_move_json
        from Ankimon.poke_engine.special_effects.moves import modify_move

        all_move_json.pop("hammerthrow", None)
        modify_move.move_lookup.pop("hammerthrow", None)

        importlib.import_module("Ankimon.functions.ankimon_hooks_to_poke_engine")

        assert "hammerthrow" in all_move_json
        assert all_move_json["hammerthrow"]["basePower"] == 25
        assert all_move_json["hammerthrow"]["multihit"] == [2, 5]
        assert "hammerthrow" in modify_move.move_lookup

        move_copy = dict(all_move_json["hammerthrow"])
        regular_atk = types.SimpleNamespace(ability="runaway")
        scaled = modify_move.move_lookup["hammerthrow"](
            constants.USER, move_copy, {}, regular_atk, {}, True, None, None
        )
        assert scaled[constants.BASE_POWER] == 25 * 3.2

        skilllink_atk = types.SimpleNamespace(ability="skilllink")
        unscaled = modify_move.move_lookup["hammerthrow"](
            constants.USER, dict(all_move_json["hammerthrow"]), {}, skilllink_atk, {}, True, None, None
        )
        assert unscaled[constants.BASE_POWER] == 25

    _with_clean_modules(_run)


def test_mariomon_items_functionality_and_battle_scenes():
    _ensure_mock_ankimon_env()
    import importlib
    import struct

    for mod_name in ("Ankimon.utils", "Ankimon.services", "Ankimon.events"):
        if isinstance(sys.modules.get(mod_name), MagicMock):
            sys.modules.pop(mod_name, None)

    utils = importlib.import_module("Ankimon.utils")
    from Ankimon.functions.ev_items import (
        BEANS,
        apply_ev_item,
        ev_item_stat,
    )
    from Ankimon.functions.hp_recovery import HEAL_ITEMS, heal_item_amount
    from Ankimon.pyobj.ankimon_shop import MARIOMON_ITEM_NAMES
    from Ankimon.services import services

    assert len(MARIOMON_ITEM_NAMES) == 42
    for name in MARIOMON_ITEM_NAMES:
        assert name in utils._BUNDLED_ITEM_SPRITES
        assert utils._BUNDLED_ITEM_SPRITES[name].is_file()
    assert {"goomba-boots", "sturdy-shell"} <= MARIOMON_ITEM_NAMES

    # All 12 ROM healing mushrooms, nuts & cookie scale monotonically
    for h_item in (
        "mushroom",
        "nut",
        "super-nut",
        "yoshi-cookie",
        "super-shroom",
        "ultra-nut",
        "max-nut",
        "ultra-shroom",
        "max-mushroom",
        "golden-shroom",
        "1-up-mushroom",
        "1-up-dx",
    ):
        assert h_item in HEAL_ITEMS
        assert heal_item_amount(h_item, 300) >= 20

    # All 6 EV Beans (+10 each)
    assert len(BEANS) == 6
    for item_name, stat in BEANS.items():
        assert ev_item_stat(item_name) == stat
        updated, granted = apply_ev_item(
            {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}, item_name
        )
        assert updated[stat] == 10 and granted == 10

    # 10 ROM battle scenes present in both battle_scenes/ (556x371) and without_dialog (555x258)
    expected_scenes = (
        "mariomon_world1_pkmnbattlescene.png",
        "mariomon_peachcastle_pkmnbattlescene.png",
        "mariomon_mushroom_pkmnbattlescene.png",
        "mariomon_desert_pkmnbattlescene.png",
        "mariomon_rainbow_pkmnbattlescene.png",
        "mariomon_snow_pkmnbattlescene.png",
        "mariomon_newdonk_pkmnbattlescene.png",
        "mariomon_smb3_pkmnbattlescene.png",
        "mariomon_casino_pkmnbattlescene.png",
        "mariomon_cave_pkmnbattlescene.png",
    )
    for fname in expected_scenes:
        p1 = ANKIMON_DIR / "addon_sprites" / "battle_scenes" / fname
        p2 = ANKIMON_DIR / "addon_sprites" / "battle_scenes_without_dialog" / fname
        assert p1.is_file() and p2.is_file()
        w1, h1 = struct.unpack(">II", p1.read_bytes()[16:24])
        w2, h2 = struct.unpack(">II", p2.read_bytes()[16:24])
        assert (w1, h1) == (556, 371)
        assert (w2, h2) == (555, 258)

    orig_settings = getattr(services, "settings", None)
    try:
        services.settings = {"misc.mariomon": False}
        for _ in range(30):
            chosen = utils.random_battle_scene(enemy_id=20001)
            assert not chosen.startswith("mariomon_")

        services.settings = {"misc.mariomon": True}
        for _ in range(20):
            chosen = utils.random_battle_scene(enemy_id=20001)
            assert chosen.startswith("mariomon_")
    finally:
        services.settings = orig_settings


def test_mariomon_trainer_sprites_and_profile_gating():
    _ensure_mock_ankimon_env()
    import importlib
    import struct

    expected_trainers = (
        "mario-mariomon",
        "luigi-mariomon",
        "peach-mariomon",
        "daisy-mariomon",
        "rosalina-mariomon",
        "pauline-mariomon",
        "toad-mariomon",
        "captaintoad-mariomon",
        "toadette-mariomon",
        "bowser-mariomon",
        "bowserjr-mariomon",
        "kamek-mariomon",
        "wario-mariomon",
        "waluigi-mariomon",
        "donkeykong-mariomon",
        "egadd-mariomon",
        "mrl-mariomon",
        "ashley-mariomon",
        "lakitu-mariomon",
        "rawkhawk-mariomon",
    )
    trainers_dir = ANKIMON_DIR / "addon_sprites" / "trainers"
    for slug in expected_trainers:
        p = trainers_dir / f"{slug}.png"
        assert p.is_file(), f"Missing trainer sprite: {p}"
        w, h = struct.unpack(">II", p.read_bytes()[16:24])
        assert (w, h) == (80, 80)

    for mod_name in (
        "Ankimon.utils",
        "Ankimon.services",
        "Ankimon.ankimon_profile_web.profile_data",
    ):
        if isinstance(sys.modules.get(mod_name), MagicMock):
            sys.modules.pop(mod_name, None)

    profile_data_mod = importlib.import_module(
        "Ankimon.ankimon_profile_web.profile_data"
    )
    pd_off = profile_data_mod.ProfileData(
        ANKIMON_DIR, None, {"misc.mariomon": False, "trainer.sprite": "red"}, None
    )
    off_names = {s["name"] for s in pd_off.get_sprite_data()["sprites"]}
    assert not any(n.endswith("-mariomon") for n in off_names)

    # Equipped Mariomon sprite remains visible even when the flag is off
    pd_eq = profile_data_mod.ProfileData(
        ANKIMON_DIR,
        None,
        {"misc.mariomon": False, "trainer.sprite": "mario-mariomon"},
        None,
    )
    eq_names = {s["name"] for s in pd_eq.get_sprite_data()["sprites"]}
    assert "mario-mariomon" in eq_names

    pd_on = profile_data_mod.ProfileData(
        ANKIMON_DIR, None, {"misc.mariomon": True, "trainer.sprite": "red"}, None
    )
    by_name = {s["name"]: s for s in pd_on.get_sprite_data()["sprites"]}
    assert set(expected_trainers) <= set(by_name)
    assert by_name["mario-mariomon"]["label"] == "Mario"
    assert by_name["mario-mariomon"]["sublabel"] == "Mariomon"
    assert by_name["captaintoad-mariomon"]["label"] == "Captain Toad"
    assert by_name["bowserjr-mariomon"]["label"] == "Bowser Jr."
    assert by_name["egadd-mariomon"]["label"] == "Prof. E. Gadd"


def test_mariomon_held_items_and_poke_engine_effects():
    _ensure_mock_ankimon_env()
    import importlib
    from types import SimpleNamespace

    with open(
        ANKIMON_DIR / "data_files" / "items.csv", newline="", encoding="utf-8"
    ) as f:
        items_by_id = {int(r["id"]): r for r in csv.DictReader(f)}
    assert items_by_id[30041]["identifier"] == "goomba-boots"
    assert items_by_id[30041]["category_id"] == "12"
    assert items_by_id[30042]["identifier"] == "sturdy-shell"
    assert items_by_id[30042]["category_id"] == "12"

    items_json = json.loads((ANKIMON_DIR / "addon_files" / "items.json").read_text())
    assert "goomba-boots.png" in items_json
    assert "sturdy-shell.png" in items_json

    for key in list(sys.modules):
        if key == "Ankimon.poke_engine" or key.startswith("Ankimon.poke_engine."):
            if isinstance(sys.modules.get(key), MagicMock):
                sys.modules.pop(key, None)
    for key in (
        "Ankimon.functions.ankimon_hooks_to_poke_engine",
        "Ankimon.services",
        "Ankimon.pyobj.error_handler",
    ):
        if isinstance(sys.modules.get(key), MagicMock):
            sys.modules.pop(key, None)

    hooks = importlib.import_module("Ankimon.functions.ankimon_hooks_to_poke_engine")
    hooks._install_mariomon_held_items()

    from Ankimon.poke_engine import constants
    from Ankimon.poke_engine.find_state_instructions import get_effective_speed
    from Ankimon.poke_engine.special_effects.items.modify_attack_against import (
        item_modify_attack_against,
    )

    def _side(mon_id, item, ability="runaway", speed=100):
        mon = SimpleNamespace(
            id=mon_id,
            item=item,
            ability=ability,
            status=None,
            volatile_status=set(),
            calculate_boosted_stats=lambda: {constants.SPEED: speed},
        )
        return SimpleNamespace(active=mon, side_conditions={constants.TAILWIND: False})

    state = SimpleNamespace(weather=None, field=None)
    assert get_effective_speed(state, _side("goomba", "goombaboots")) == 200
    assert get_effective_speed(state, _side("goombastack", "goombaboots")) == 200
    assert (
        get_effective_speed(state, _side("goomba", "goombaboots", ability="klutz"))
        == 100
    )
    assert get_effective_speed(state, _side("pikachu", "goombaboots")) == 100

    phys_move = {constants.CATEGORY: constants.PHYSICAL, constants.BASE_POWER: 90}
    spec_move = {constants.CATEGORY: constants.SPECIAL, constants.BASE_POWER: 90}
    attacker = SimpleNamespace(id="goomba")

    koopa_mod = item_modify_attack_against(
        "sturdyshell", phys_move, attacker, SimpleNamespace(id="koopatroopa")
    )
    assert abs(koopa_mod[constants.BASE_POWER] - 60.0) < 1e-6

    koopa_spec = item_modify_attack_against(
        "sturdyshell", spec_move, attacker, SimpleNamespace(id="drybones")
    )
    assert koopa_spec[constants.BASE_POWER] == 90

    non_koopa = item_modify_attack_against(
        "sturdyshell", phys_move, attacker, SimpleNamespace(id="pikachu")
    )
    assert non_koopa[constants.BASE_POWER] == 90


def test_mushroom_kingdom_region_boost_and_badges():
    _ensure_mock_ankimon_env()
    import importlib

    for mod_name in (
        "Ankimon.functions.encounter_functions",
        "Ankimon.functions.badges_functions",
        "Ankimon.ankimon_items_web.settings_schema",
        "Ankimon.ankidex.ankidex_data",
        "Ankimon.ankimon_profile_web.profile_data",
        "Ankimon.services",
    ):
        if isinstance(sys.modules.get(mod_name), MagicMock):
            sys.modules.pop(mod_name, None)

    ef = importlib.import_module("Ankimon.functions.encounter_functions")
    assert ef.get_boosted_gens_for_region("mushroom_kingdom") == [200]
    assert ef.get_base_species_gen(20001) == 200
    assert ef.get_base_species_gen(20162) == 200
    assert ef.get_base_species_gen(1) == 1
    assert ef.get_base_species_gen(1025) == 9

    schema = importlib.import_module("Ankimon.ankimon_items_web.settings_schema")
    assert any(
        opt.get("value") == "mushroom_kingdom" for opt in schema.ACTIVE_REGION_OPTIONS
    )
    gen_group = next(g for g in schema.GROUPS if g["label"] == "Generations")
    assert gen_group["chip_group"]["label"] == "Pokémon Generations"
    assert [k for k, _ in gen_group["chip_group"]["keys"]] == [
        f"misc.gen{i}" for i in range(1, 10)
    ]
    assert any(
        s.get("key") == "misc.mariomon"
        for sub in gen_group.get("subgroups", [])
        for s in sub.get("settings", [])
    )

    ankidex_data = importlib.import_module("Ankimon.ankidex.ankidex_data")
    orig_ef_settings = ef.settings_obj
    try:
        mock_settings = {
            "misc.mariomon": True,
            **{f"misc.gen{i}": True for i in range(1, 10)},
        }
        ef.settings_obj = mock_settings
        payload = ankidex_data.get_ankidex_data(
            settings=mock_settings,
            db=MagicMock(
                get_all_pokemon_ids=MagicMock(return_value=set()),
                get_caught_ids=MagicMock(return_value=set()),
                execute=MagicMock(
                    return_value=MagicMock(fetchall=MagicMock(return_value=[]))
                ),
            ),
        )
    finally:
        ef.settings_obj = orig_ef_settings
    assert payload["regional_data"]["boosts"]["mushroom_kingdom"] == [200]

    badges_json = json.loads((ANKIMON_DIR / "addon_files" / "badges.json").read_text())
    assert badges_json["21"] == "changed"
    assert badges_json["22"] == "changed"
    assert badges_json["201"] == "Caught first Mariomon"
    assert badges_json["202"] == "Caught a Mushroom Kingdom Legend"

    import struct

    for bid in (201, 202):
        badge_png = ANKIMON_DIR / "addon_sprites" / "badges" / f"{bid}.png"
        assert badge_png.is_file(), badge_png
        w, h = struct.unpack(">II", badge_png.read_bytes()[16:24])
        assert (w, h) == (96, 96)

    profile_data_mod = importlib.import_module(
        "Ankimon.ankimon_profile_web.profile_data"
    )
    import tempfile

    orig_badges_path = profile_data_mod._user_badges_path
    with tempfile.TemporaryDirectory() as empty_badges_dir:
        profile_data_mod._user_badges_path = Path(empty_badges_dir)
        try:
            card_none = MagicMock(badges=[])
            grid_off = profile_data_mod.ProfileData(
                ANKIMON_DIR, card_none, {"misc.mariomon": False}, None
            )._badge_grid()
            assert {201, 202}.isdisjoint({b["id"] for b in grid_off})

            card_one = MagicMock(badges=[201])
            grid_unlocked = profile_data_mod.ProfileData(
                ANKIMON_DIR, card_one, {"misc.mariomon": False}, None
            )._badge_grid()
            assert 201 in {b["id"] for b in grid_unlocked}

            grid_on = profile_data_mod.ProfileData(
                ANKIMON_DIR, card_none, {"misc.mariomon": True}, None
            )._badge_grid()
            by_id = {b["id"]: b for b in grid_on}
            assert {201, 202} <= set(by_id)
            assert by_id[201]["url"] == "../addon_sprites/badges/201.png"
            assert by_id[202]["url"] == "../addon_sprites/badges/202.png"
        finally:
            profile_data_mod._user_badges_path = orig_badges_path

    from Ankimon.functions import badges_functions as bf
    from Ankimon.services import services as _srv

    saved_badges = []
    orig_db = _srv.db
    _srv.db = MagicMock(
        get_all_badges=MagicMock(return_value=[]),
        save_badge=lambda k, v: saved_badges.append((k, v)),
    )
    try:
        ach = {"1": True, "201": False}
        bf.receive_badge(201, ach)
        assert ach["201"] is True
        assert ("201", {"id": 201, "achieved": True}) in saved_badges
    finally:
        _srv.db = orig_db


def test_mariomon_local_back_and_gif_sprites():
    if os.environ.get("ANKIMON_VALIDATE_MARIOMON_PACK") != "1":
        return
    sprites_dir = ANKIMON_DIR / "user_files" / "sprites"
    sample = sprites_dir / "back_default" / "20001.png"
    assert sample.is_file(), sample
    for pid in range(20001, 20163):
        assert (sprites_dir / "back_default" / f"{pid}.png").is_file()
        assert (sprites_dir / "back_default" / "shiny" / f"{pid}.png").is_file()
        assert (sprites_dir / "front_default_gif" / f"{pid}.gif").is_file()
        assert (sprites_dir / "front_default_gif" / "shiny" / f"{pid}.gif").is_file()


def test_mariomon_metadata_ankidex_and_disable_sync():
    _ensure_mock_ankimon_env()
    import importlib

    pd = json.loads((ANKIMON_DIR / "data_files" / "pokedex.json").read_text("utf-8"))
    for k, entry in pd.items():
        if isinstance(entry, dict) and 20001 <= entry.get("actual_id", 0) <= 20162:
            for eg in entry.get("eggGroups", []):
                assert not str(eg).isdigit() and eg != "---", (k, eg)
    for k in (
        "tiptron",
        "exor",
        "antasma",
        "madpiano",
        "hooktail",
        "spoiler",
        "supersonic",
    ):
        assert pd[k]["eggGroups"] == ["Undiscovered"]
    for k in ("tiptron", "exor"):
        assert pd[k]["gender"] == "N"
        assert "genderRatio" not in pd[k]

    move_names = json.loads(
        (ANKIMON_DIR / "data_files" / "move_names.json").read_text("utf-8")
    )
    assert move_names["hammerthrow"] == "Hammer Throw"

    ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
    assert "getDiscoveredMariomonSpecies" in ankidex_js

    schema = importlib.import_module("Ankimon.ankimon_items_web.settings_schema")
    out_off, adj_off = schema.validate_and_clamp(
        {"misc.mariomon": False, "misc.active_region": "mushroom_kingdom"}
    )
    assert out_off["misc.active_region"] == "mushroom_kingdom"
    assert out_off["misc.mariomon"] is True
    assert adj_off

    out_on, adj_on = schema.validate_and_clamp(
        {"misc.mariomon": True, "misc.active_region": "mushroom_kingdom"}
    )
    assert out_on["misc.active_region"] == "mushroom_kingdom"
    assert not adj_on


def test_mariomon_mid_battle_form_abilities():
    _ensure_mock_ankimon_env()
    import importlib

    for key in list(sys.modules):
        if key == "Ankimon.poke_engine" or key.startswith("Ankimon.poke_engine."):
            if isinstance(sys.modules.get(key), MagicMock):
                sys.modules.pop(key, None)
    for key in (
        "Ankimon.functions.ankimon_hooks_to_poke_engine",
        "Ankimon.services",
        "Ankimon.pyobj.error_handler",
    ):
        if isinstance(sys.modules.get(key), MagicMock):
            sys.modules.pop(key, None)

    hooks = importlib.import_module("Ankimon.functions.ankimon_hooks_to_poke_engine")
    hooks._install_mariomon_form_abilities()

    from Ankimon.poke_engine import constants
    from Ankimon.poke_engine.find_state_instructions import (
        get_state_instructions_from_move,
    )
    from Ankimon.poke_engine.objects import (
        Pokemon,
        Side,
        State,
        StateMutator,
        TransposeInstruction,
    )
    from Ankimon.poke_engine.special_effects.abilities.before_move import (
        ability_before_move,
    )
    from Ankimon.poke_engine.special_effects.abilities.on_switch_in import (
        ability_on_switch_in,
    )

    def _make_mon(
        mon_id,
        level=50,
        types=None,
        hp=200,
        maxhp=200,
        ability="runaway",
        stats=(100, 100, 100, 100, 100),
    ):
        atk, df, spa, spd, spe = stats
        return Pokemon(
            mon_id,
            level,
            types or ["normal"],
            hp,
            maxhp,
            ability,
            None,
            atk,
            df,
            spa,
            spd,
            spe,
            "serious",
            (85, 85, 85, 85, 85, 85),
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            False,
            set(),
            [{"id": "tackle", "disabled": False, "current_pp": 35}],
        )

    def _make_state(user_mon, opp_mon, weather=None):
        from collections import defaultdict

        return State(
            Side(user_mon, {}, (0, None), defaultdict(int), (0, None)),
            Side(opp_mon, {}, (0, None), defaultdict(int), (0, None)),
            weather,
            None,
            False,
        )

    # 1. Schooling: Fuzzy -> Fuzzy Swarm at >25% HP (Lv >= 20), back to Fuzzy at <=25% HP
    fuzzy = _make_mon(
        "fuzzy",
        level=50,
        types=["bug", "dark"],
        hp=120,
        maxhp=120,
        ability="schooling",
        stats=(30, 35, 30, 40, 60),
    )
    foe = _make_mon("goomba")
    st_school = _make_state(fuzzy, foe)
    mut = StateMutator(st_school)
    instrs = ability_on_switch_in(
        "schooling", st_school, constants.USER, fuzzy, constants.OPPONENT, foe
    )
    assert instrs is not None
    mut.apply(instrs)
    assert fuzzy.attack > 100 and fuzzy.defense > 100 and fuzzy.maxhp == 120
    mut.reverse(instrs)
    assert (fuzzy.attack, fuzzy.defense) == (30, 35)

    fuzzy_low = _make_mon(
        "fuzzy",
        level=50,
        types=["bug", "dark"],
        hp=20,
        maxhp=120,
        ability="schooling",
        stats=(140, 145, 140, 145, 60),
    )
    st_low = _make_state(fuzzy_low, foe)
    instrs_low = ability_before_move(
        "schooling",
        st_low,
        constants.USER,
        {"id": "bite", "category": "physical"},
        fuzzy_low,
        foe,
    )
    assert instrs_low is not None
    StateMutator(st_low).apply(instrs_low)
    assert fuzzy_low.attack < 60 and fuzzy_low.defense < 65

    fuzzy_lvl10 = _make_mon("fuzzy", level=10, hp=40, maxhp=40, ability="schooling")
    assert (
        ability_on_switch_in(
            "schooling",
            _make_state(fuzzy_lvl10, foe),
            constants.USER,
            fuzzy_lvl10,
            constants.OPPONENT,
            foe,
        )
        is None
    )

    # 2. Power Construct: Spoiler -> Super Sonic at <=50% HP once per battle
    spoiler_hi = _make_mon(
        "spoiler", level=50, hp=150, maxhp=150, ability="powerconstruct"
    )
    assert (
        ability_before_move(
            "powerconstruct",
            _make_state(spoiler_hi, foe),
            constants.USER,
            {"id": "tackle", "category": "physical"},
            spoiler_hi,
            foe,
        )
        is None
    )
    spoiler_lo = _make_mon(
        "spoiler",
        level=50,
        hp=70,
        maxhp=150,
        ability="powerconstruct",
        stats=(150, 60, 140, 60, 230),
    )
    st_pc = _make_state(spoiler_lo, foe)
    pc_instrs = ability_before_move(
        "powerconstruct",
        st_pc,
        constants.USER,
        {"id": "tackle", "category": "physical"},
        spoiler_lo,
        foe,
    )
    assert pc_instrs is not None
    mut_pc = StateMutator(st_pc)
    mut_pc.apply(pc_instrs)
    assert "powerconstruct_transformed" in spoiler_lo.volatile_status
    assert spoiler_lo.maxhp > 150 and spoiler_lo.hp > 70
    assert (
        ability_before_move(
            "powerconstruct",
            st_pc,
            constants.USER,
            {"id": "tackle", "category": "physical"},
            spoiler_lo,
            foe,
        )
        is None
    )
    mut_pc.reverse(pc_instrs)
    assert spoiler_lo.maxhp == 150 and spoiler_lo.hp == 70
    assert "powerconstruct_transformed" not in spoiler_lo.volatile_status

    # 3. Forecast: Hammer Bro adapts types to Sun/Snow/Rain/Clear
    hb = _make_mon("hammerbro", types=["normal"], ability="forecast")
    for w, exp in (
        (constants.SUN, ["fire"]),
        (constants.SNOW, ["ice"]),
        (constants.RAIN, ["flying"]),
        (None, ["normal"]),
    ):
        st_fc = _make_state(hb, foe, weather=w)
        fc_instrs = ability_on_switch_in(
            "forecast", st_fc, constants.USER, hb, constants.OPPONENT, foe
        )
        if exp != hb.types:
            assert fc_instrs is not None
            StateMutator(st_fc).apply(fc_instrs)
        assert hb.types == exp

    # 4. Disguise on Uproot: absorbs first damaging hit with 1/8 maxHP chip
    uproot = _make_mon(
        "uproot", types=["grass", "dark"], hp=160, maxhp=160, ability="disguise"
    )
    attacker = _make_mon("goomba", types=["fire"], stats=(120, 80, 80, 80, 80))
    fire_move = {
        constants.ID: "flamethrower",
        constants.NAME: "Flamethrower",
        constants.TYPE: "fire",
        constants.CATEGORY: constants.SPECIAL,
        constants.BASE_POWER: 90,
        constants.ACCURACY: 100,
        constants.PRIORITY: 0,
        constants.FLAGS: {},
        constants.SECONDARY: None,
        constants.TARGET: "normal",
    }
    st_dis = _make_state(attacker, uproot)
    mut_dis = StateMutator(st_dis)
    first_outcomes = get_state_instructions_from_move(
        mut_dis,
        fire_move,
        {"id": "tackle", "category": "physical"},
        constants.USER,
        constants.OPPONENT,
        True,
        TransposeInstruction(1.0, [], False),
    )
    assert len(first_outcomes) == 1
    mut_dis.apply(first_outcomes[0].instructions)
    assert uproot.hp == 140  # 160 - 160 // 8
    assert "disguise_busted" in uproot.volatile_status

    # Second hit deals full damage (no longer blocked)
    second_outcomes = get_state_instructions_from_move(
        mut_dis,
        fire_move,
        {"id": "tackle", "category": "physical"},
        constants.USER,
        constants.OPPONENT,
        True,
        TransposeInstruction(1.0, [], False),
    )
    assert any(
        instr[0] == constants.MUTATOR_DAMAGE and instr[2] > 20
        for instr in second_outcomes[0].instructions
    )

    # Mold Breaker bypasses intact Disguise
    uproot_fresh = _make_mon(
        "uproot", types=["grass", "dark"], hp=160, maxhp=160, ability="disguise"
    )
    mb_atk = _make_mon(
        "bowser", types=["fire"], ability="moldbreaker", stats=(120, 80, 80, 80, 80)
    )
    mb_outcomes = get_state_instructions_from_move(
        StateMutator(_make_state(mb_atk, uproot_fresh)),
        fire_move,
        {"id": "tackle", "category": "physical"},
        constants.USER,
        constants.OPPONENT,
        True,
        TransposeInstruction(1.0, [], False),
    )
    assert any(
        instr[0] == constants.MUTATOR_DAMAGE and instr[2] > 20
        for instr in mb_outcomes[0].instructions
    )

    # Status move (e.g. Growl) does NOT bust Disguise
    uproot_status = _make_mon(
        "uproot", types=["grass", "dark"], hp=160, maxhp=160, ability="disguise"
    )
    status_move = dict(
        fire_move,
        **{
            constants.ID: "growl",
            constants.NAME: "Growl",
            constants.TYPE: "normal",
            constants.CATEGORY: constants.STATUS,
            constants.BASE_POWER: 0,
        },
    )
    status_outcomes = get_state_instructions_from_move(
        StateMutator(_make_state(attacker, uproot_status)),
        status_move,
        {"id": "tackle", "category": "physical"},
        constants.USER,
        constants.OPPONENT,
        True,
        TransposeInstruction(1.0, [], False),
    )
    assert all("disguise_busted" not in str(o.instructions) for o in status_outcomes)


def _with_clean_modules(fn):
    """Run ``fn`` against a clean sys.modules snapshot so real imports never leak."""
    saved = dict(sys.modules)
    try:
        return fn()
    finally:
        for key in list(sys.modules):
            if key not in saved:
                sys.modules.pop(key, None)
        sys.modules.update(saved)


def _install_web_shell_stubs(mock_pokemon_obj=True, mock_starter_window=True):
    """Install minimal Qt/aqt stubs so item_window/shop_obj/pokemon_obj load headlessly."""
    for mod_name in list(sys.modules):
        if mod_name == "Ankimon" or mod_name.startswith("Ankimon."):
            sys.modules.pop(mod_name, None)

    for pkg in (
        "Ankimon",
        "Ankimon.functions",
        "Ankimon.pyobj",
        "Ankimon.ankimon_items_web",
        "Ankimon.ankimon_profile_web",
        "Ankimon.ankimon_sync",
        "Ankimon.ankidex",
        "Ankimon.classes",
        "Ankimon.gui_classes",
        "Ankimon.pokedex",
    ):
        mod = types.ModuleType(pkg)
        mod.__path__ = [str(ANKIMON_SRC / pkg.replace(".", "/"))]
        mod.__package__ = pkg
        sys.modules[pkg] = mod

    aqt = types.ModuleType("aqt")
    aqt.__path__ = []
    for cls_name in ("QDialog", "QVBoxLayout", "QWebEngineView", "QWebEnginePage"):
        setattr(aqt, cls_name, type(cls_name, (), {}))
    aqt.mw = MagicMock()

    def _stub_qt_getattr(name):
        if name[:1] == "Q":
            return type(name, (), {})
        return MagicMock()

    aqt_qt = types.ModuleType("aqt.qt")
    for name in (
        "Qt",
        "QUrl",
        "QFrame",
        "QWebEngineProfile",
        "QGridLayout",
        "QPixmap",
    ):
        setattr(aqt_qt, name, MagicMock())
    aqt_qt.__getattr__ = _stub_qt_getattr
    aqt_utils = types.ModuleType("aqt.utils")
    aqt_utils.tooltip = MagicMock()
    aqt_utils.showInfo = MagicMock()
    aqt_utils.showWarning = MagicMock()
    aqt_ops = types.ModuleType("aqt.operations")
    aqt_ops.QueryOp = MagicMock()
    sys.modules["aqt"] = aqt
    sys.modules["aqt.qt"] = aqt_qt
    sys.modules["aqt.utils"] = aqt_utils
    sys.modules["aqt.operations"] = aqt_ops
    sys.modules["aqt.gui_hooks"] = MagicMock()
    sys.modules["aqt.theme"] = MagicMock()

    pyqt6 = types.ModuleType("PyQt6")
    pyqt6.__path__ = []
    qt_core = types.ModuleType("PyQt6.QtCore")
    qt_core.QObject = type("QObject", (), {})
    qt_core.pyqtSignal = lambda *a, **k: MagicMock()

    def _slot(*a, **k):
        return lambda f: f

    qt_core.pyqtSlot = _slot
    qt_core.QTimer = MagicMock()
    qt_core.QByteArray = MagicMock()
    qt_core.QVariant = MagicMock()
    qt_core.Qt = MagicMock()
    qt_core.QUrl = MagicMock()
    qt_core.__getattr__ = _stub_qt_getattr
    qt_core.__all__ = []

    qt_gui = types.ModuleType("PyQt6.QtGui")
    for name in ("QColor", "QDesktopServices", "QIcon"):
        setattr(qt_gui, name, MagicMock())
    qt_gui.__getattr__ = _stub_qt_getattr
    qt_gui.__all__ = []

    qt_wc = types.ModuleType("PyQt6.QtWebChannel")
    qt_wc.QWebChannel = MagicMock()

    qt_widgets = types.ModuleType("PyQt6.QtWidgets")
    for name in (
        "QStackedWidget",
        "QLabel",
        "QPushButton",
        "QVBoxLayout",
        "QWidget",
        "QHBoxLayout",
        "QComboBox",
        "QLineEdit",
        "QScrollArea",
        "QInputDialog",
    ):
        setattr(qt_widgets, name, type(name, (), {}))
    qt_widgets.__getattr__ = _stub_qt_getattr
    qt_widgets.__all__ = []

    sys.modules["PyQt6"] = pyqt6
    sys.modules["PyQt6.QtCore"] = qt_core
    sys.modules["PyQt6.QtGui"] = qt_gui
    sys.modules["PyQt6.QtWebChannel"] = qt_wc
    sys.modules["PyQt6.QtWidgets"] = qt_widgets
    sys.modules["PyQt6.QtMultimedia"] = MagicMock()
    siblings = [
        "Ankimon.pyobj.evolution_window",
        "Ankimon.pyobj.pc_box",
        "Ankimon.pyobj.InfoLogger",
        "Ankimon.pyobj.error_handler",
        "Ankimon.pyobj.settings",
    ]
    if mock_starter_window:
        siblings.append("Ankimon.pyobj.starter_window")
    if mock_pokemon_obj:
        siblings.append("Ankimon.pyobj.pokemon_obj")
    for sib in siblings:
        if sib not in sys.modules:
            sys.modules[sib] = MagicMock()


def test_web_bag_escape_categorization():
    import importlib

    def _run():
        _install_web_shell_stubs()
        shop_obj = importlib.import_module("Ankimon.ankimon_items_web.shop_obj")
        stub = types.SimpleNamespace(
            item_window=types.SimpleNamespace(
                hp_heal_items={"mushroom": 25},
                fossil_pokemon={},
                escape_items={
                    "warp-pipe": True,
                    "poke-doll": True,
                    "smoke-ball": True,
                    "fluffy-tail": True,
                },
                pokeball_chances={"smoke-ball": 1, "plumber-cap": 8},
                evolution_items={"red-shell"},
                ev_items={"hp-bean"},
            )
        )
        cat = shop_obj.AnkimonItemsWeb._categorize
        assert cat(stub, "warp-pipe", False) == "escape"
        assert cat(stub, "poke-doll", False) == "escape"
        assert cat(stub, "smoke-ball", False) == "escape"
        assert cat(stub, "fluffy-tail", False) == "escape"
        assert cat(stub, "plumber-cap", False) == "pokeball"
        assert cat(stub, "red-shell", False) == "evolution"
        assert cat(stub, "hp-bean", False) == "ev"
        assert cat(stub, "goomba-boots", False) == "other"

    _with_clean_modules(_run)
    shop_js = (ANKIMON_DIR / "ankimon_items_web" / "shop.js").read_text("utf-8")
    assert "escape: 'Escape'" in shop_js
    assert "case 'escape': return 'Escape from Battle';" in shop_js
    assert (
        "item.category === 'escape'"
        not in shop_js.split("function onUse", 1)[1].split("openPicker", 1)[0]
    )


def test_odyssey_capture_cap_bonuses():
    import importlib

    def _run():
        _install_web_shell_stubs()
        iw = importlib.import_module("Ankimon.pyobj.item_window")
        fn = iw.ItemWindow.modified_pokeball_chances
        db_stub = types.SimpleNamespace(get_all_pokemon_ids=lambda: {20010})
        orig_db = iw.services.db
        iw.services.db = db_stub
        try:

            def _win(enemy):
                return types.SimpleNamespace(enemy_pokemon=enemy, logger=MagicMock())

            water_bug = types.SimpleNamespace(
                id=20015, type=["Water"], level=25, hp=50, max_hp=100
            )
            fire_hi = types.SimpleNamespace(
                id=25, type=["Fire"], level=50, hp=100, max_hp=100
            )
            rock_lo = types.SimpleNamespace(
                id=20010, type=["Rock"], level=20, hp=30, max_hp=100
            )
            dark_half = types.SimpleNamespace(
                id=20050, type=["Dark"], level=40, hp=40, max_hp=100
            )

            assert fn(_win(water_bug), "pirate-cap", 12) == 22
            assert fn(_win(fire_hi), "pirate-cap", 12) == 12
            assert fn(_win(water_bug), "scuba-cap", 11) == 21
            assert fn(_win(rock_lo), "scuba-cap", 11) == 11
            assert fn(_win(water_bug), "party-cap", 12) == 22
            assert fn(_win(fire_hi), "party-cap", 12) == 12
            assert fn(_win(fire_hi), "football-cap", 13) == 23
            assert fn(_win(water_bug), "football-cap", 13) == 13
            assert fn(_win(dark_half), "sombrero-cap", 13) == 23
            assert fn(_win(fire_hi), "sombrero-cap", 13) == 13
            assert fn(_win(rock_lo), "explorer-cap", 10) == 20
            assert fn(_win(fire_hi), "explorer-cap", 10) == 10
            assert fn(_win(rock_lo), "cowboy-cap", 12) == 22
            assert fn(_win(fire_hi), "cowboy-cap", 12) == 12
            assert fn(_win(water_bug), "legacy-cap", 12) == 22
            assert fn(_win(fire_hi), "legacy-cap", 12) == 12
            assert fn(_win(dark_half), "fedora-cap", 11) == 21
        finally:
            iw.services.db = orig_db

    _with_clean_modules(_run)


def test_mariomon_mid_battle_form_sprite_resolution():
    import importlib

    def _run():
        _install_web_shell_stubs(mock_pokemon_obj=False)
        hooks = importlib.import_module(
            "Ankimon.functions.ankimon_hooks_to_poke_engine"
        )
        pokemon_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")
        resolve = hooks.resolve_mariomon_battle_form

        # Schooling
        assert resolve(
            types.SimpleNamespace(
                id="fuzzy",
                ability="schooling",
                level=30,
                attack=95,
                nature="serious",
                evs=(0, 0, 0, 0, 0, 0),
                volatile_status=set(),
                types=["bug", "dark"],
            )
        ) == (20153, "fuzzyswarm")
        assert resolve(
            types.SimpleNamespace(
                id="fuzzyswarm",
                ability="schooling",
                level=30,
                attack=20,
                nature="serious",
                evs=(0, 0, 0, 0, 0, 0),
                volatile_status=set(),
                types=["bug", "dark"],
            )
        ) == (20023, "fuzzy")
        # Power Construct & Disguise & Forecast
        assert resolve(
            types.SimpleNamespace(
                id="spoiler",
                ability="powerconstruct",
                volatile_status={"powerconstruct_transformed"},
            )
        ) == (20162, "supersonic")
        assert resolve(
            types.SimpleNamespace(
                id="uproot",
                ability="disguise",
                volatile_status={"disguise_busted"},
            )
        ) == (20158, "uprootnaked")
        assert resolve(
            types.SimpleNamespace(id="hammerbro", ability="forecast", types=["fire"])
        ) == (20156, "hammerbrofire")
        assert resolve(
            types.SimpleNamespace(id="hammerbro", ability="forecast", types=["ice"])
        ) == (20157, "hammerbroice")
        assert resolve(
            types.SimpleNamespace(id="hammerbro", ability="forecast", types=["flying"])
        ) == (20155, "hammerbroboomerang")
        assert (
            resolve(
                types.SimpleNamespace(
                    id="hammerbro", ability="forecast", types=["normal"]
                )
            )
            is None
        )

        captured_calls = []

        def _fake_get_sprite_path(
            side, stype, pkmn_id, shiny, gender, pokemon_name=None
        ):
            captured_calls.append((side, stype, pkmn_id, pokemon_name))
            return f"/fake/{side}/{pkmn_id}.{stype}"

        pokemon_mod.get_sprite_path = _fake_get_sprite_path
        mon = pokemon_mod.PokemonObject(
            type=["Grass", "Dark"],
            name="Uproot",
            id=20080,
            shiny=False,
            level=35,
            ability="Disguise",
            gender="M",
            growth_rate="medium",
            captured_date=None,
            tier="Normal",
            individual_id="test-uproot-1",
        )
        assert mon.get_sprite_path("front", "png") == "/fake/front/20080.png"
        mon.battle_form_id = 20158
        mon.battle_form_name = "uprootnaked"
        assert mon.get_sprite_path("front", "png") == "/fake/front/20158.png"
        assert captured_calls[-1] == ("front", "png", 20158, "uprootnaked")
        mon.clear_battle_form()
        assert mon.get_sprite_path("front", "png") == "/fake/front/20080.png"

    _with_clean_modules(_run)


def test_mariomon_missing_sprite_notice_and_settings_data():
    import importlib
    import tempfile

    def _run():
        _install_web_shell_stubs()
        shop_obj = importlib.import_module("Ankimon.ankimon_items_web.shop_obj")
        with tempfile.TemporaryDirectory(prefix="ankimon_sprite_notice_") as tmp:
            fake_front = Path(tmp) / "front_default"
            fake_front.mkdir(parents=True)
            orig_front = shop_obj.resources.frontdefault
            shop_obj.resources.frontdefault = fake_front
            try:
                assert shop_obj._has_mariomon_sprites() is False

                saved_configs = []

                class _SettingsStub:
                    def __init__(self):
                        self.config = {"misc.mariomon": False}

                    def load_config(self):
                        return dict(self.config)

                    def set(self, k, v, overrides=None):
                        self.config[k] = v

                    def save_config(self, cfg, overrides=None):
                        saved_configs.append(dict(cfg))

                settings_stub = _SettingsStub()
                win = types.SimpleNamespace(
                    shop_manager=types.SimpleNamespace(settings_obj=settings_stub),
                    _load_lang_json=lambda _name: {},
                    _serialize_settings_list=lambda *a, **k: [],
                    _serialize_chip_group=lambda *a, **k: {},
                    _coerce_incoming=lambda old, new: bool(new),
                    _apply_sprite_visibility=lambda _show: None,
                    _refresh_reviewer_hotkeys=lambda _cfg: None,
                    _refresh_native_windows=lambda: None,
                )
                data_missing = shop_obj.AnkimonItemsWeb.get_settings_data(win)
                assert data_missing["mariomon_sprites_present"] is False

                res = shop_obj.AnkimonItemsWeb.handle_save_settings(
                    win,
                    {"misc.mariomon": True},
                )
                assert res["ok"] is True
                assert any("20001.png" in msg for msg in res.get("adjustments", []))

                # Stale marker + 20001.png alone must NOT skip missing manifest files
                su_mod = importlib.import_module("Ankimon.pyobj.sprite_updater")
                orig_paths_fn = su_mod._mariomon_sprite_paths
                su_mod._mariomon_sprite_paths = lambda: [
                    "front_default/20001.png",
                    "back_default/20153.png",
                ]
                try:
                    (fake_front / "20001.png").write_bytes(b"png")
                    (Path(tmp) / ".mariomon_sprites_complete").write_text("ok\n", encoding="utf-8")
                    settings_stub.config["misc.mariomon"] = False
                    data_stale = shop_obj.AnkimonItemsWeb.get_settings_data(win)
                    assert data_stale["mariomon_sprites_present"] is False

                    # Completing all manifest entries flips flag True with no warning
                    fake_back = Path(tmp) / "back_default"
                    fake_back.mkdir(parents=True, exist_ok=True)
                    (fake_back / "20153.png").write_bytes(b"png")
                    settings_stub.config["misc.mariomon"] = False
                    data_present = shop_obj.AnkimonItemsWeb.get_settings_data(win)
                    assert data_present["mariomon_sprites_present"] is True
                    res2 = shop_obj.AnkimonItemsWeb.handle_save_settings(
                        win,
                        {"misc.mariomon": True},
                    )
                    assert res2["ok"] is True
                    assert not res2.get("adjustments")

                    # Removing a non-sentinel file after completion makes pack incomplete again
                    (fake_back / "20153.png").unlink()
                    assert shop_obj._has_mariomon_sprites() is False
                finally:
                    su_mod._mariomon_sprite_paths = orig_paths_fn
            finally:
                shop_obj.resources.frontdefault = orig_front

    _with_clean_modules(_run)


def test_mariomon_only_runs_starters_and_settings_guard():
    import importlib

    settings_src = (ANKIMON_DIR / "pyobj" / "settings_window.py").read_text("utf-8")
    schema_src = (ANKIMON_DIR / "ankimon_items_web" / "settings_schema.py").read_text(
        "utf-8"
    )
    assert "all_gen_setting_keys" in settings_src
    assert "all_gen_setting_keys" in schema_src

    def _run():
        _install_web_shell_stubs(mock_starter_window=False)
        ef = importlib.import_module("Ankimon.functions.encounter_functions")
        sw = importlib.import_module("Ankimon.pyobj.starter_window")

        orig_settings = ef.settings_obj
        try:
            ef.settings_obj = {
                **{f"misc.gen{i}": False for i in range(1, 10)},
                "misc.mariomon": True,
            }
            assert ef.check_id_ok(19) is False
            assert ef.check_id_ok(20010) is True
        finally:
            ef.settings_obj = orig_settings

        fake_sw = types.SimpleNamespace(
            settings_obj={
                **{f"misc.gen{i}": False for i in range(1, 10)},
                "misc.mariomon": True,
            },
            current_gen=0,
        )
        fake_sw._is_starter_gen_enabled = lambda sid: (
            sw.StarterWindow._is_starter_gen_enabled(fake_sw, sid)
        )
        water, fire, grass = sw.StarterWindow.get_starters_of_gen(fake_sw)
        assert (water, fire, grass) == ("blooper", "bobomb", "piranhaplant")

    _with_clean_modules(_run)


def test_mariomon_signature_abilities_and_rex_wiggler_forms():
    import importlib

    pdex = json.loads((DATA_DIR / "pokedex.json").read_text("utf-8"))
    assert pdex["antasma"]["abilities"] == {"0": "Bad Dreams"}

    def _run():
        _install_web_shell_stubs()
        for k in list(sys.modules):
            if k == "Ankimon.poke_engine" or k.startswith("Ankimon.poke_engine."):
                sys.modules.pop(k, None)
        hooks = importlib.import_module(
            "Ankimon.functions.ankimon_hooks_to_poke_engine"
        )
        hooks._install_mariomon_form_abilities()

        from Ankimon.poke_engine import constants
        from Ankimon.poke_engine.objects import Pokemon, Side, State, StateMutator
        from Ankimon.poke_engine.special_effects.abilities.before_move import (
            ability_before_move,
        )
        from Ankimon.poke_engine.special_effects.abilities.end_of_turn import (
            ability_end_of_turn,
        )
        from Ankimon.poke_engine.special_effects.abilities.modify_attack_being_used import (
            ability_modify_attack_being_used,
        )

        # 1. Transmutate: Normal -> Psychic with 1.2x power
        toady = Pokemon(
            "toady",
            50,
            ["psychic", "flying"],
            100,
            100,
            "transmutate",
            None,
            50,
            60,
            85,
            80,
            60,
            "serious",
            (0,) * 6,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            False,
            set(),
        )
        foe = Pokemon(
            "goomba",
            50,
            ["normal"],
            160,
            160,
            "runaway",
            None,
            80,
            80,
            80,
            80,
            80,
            "serious",
            (0,) * 6,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            False,
            set(),
        )
        normal_mv = {
            constants.ID: "tackle",
            constants.NAME: "Tackle",
            constants.TYPE: "normal",
            constants.CATEGORY: constants.PHYSICAL,
            constants.BASE_POWER: 100,
        }
        mod_mv = ability_modify_attack_being_used(
            "transmutate", normal_mv, normal_mv, toady, foe, True, None
        )
        assert mod_mv[constants.TYPE] == "psychic"
        assert mod_mv[constants.BASE_POWER] == 120

        # 2. Bad Dreams: 1/8 maxHP damage to sleeping foe (ignored if awake or Magic Guard)
        antasma = Pokemon(
            "antasma",
            50,
            ["dark"],
            150,
            150,
            "baddreams",
            None,
            60,
            70,
            120,
            70,
            110,
            "serious",
            (0,) * 6,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            False,
            set(),
        )
        sleep_foe = Pokemon(
            "goomba",
            50,
            ["normal"],
            160,
            160,
            "runaway",
            None,
            80,
            80,
            80,
            80,
            80,
            "serious",
            (0,) * 6,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            constants.SLEEP,
            False,
            set(),
        )
        from collections import defaultdict

        st_bd = State(
            Side(antasma, {}, (0, None), defaultdict(int), (0, None)),
            Side(sleep_foe, {}, (0, None), defaultdict(int), (0, None)),
            None,
            None,
            False,
        )
        bd_instr = ability_end_of_turn(
            "baddreams", st_bd, constants.USER, antasma, constants.OPPONENT, sleep_foe
        )
        assert bd_instr == (constants.MUTATOR_DAMAGE, constants.OPPONENT, 20)
        awake_foe = Pokemon(
            "goomba",
            50,
            ["normal"],
            160,
            160,
            "runaway",
            None,
            80,
            80,
            80,
            80,
            80,
            "serious",
            (0,) * 6,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            False,
            set(),
        )
        assert (
            ability_end_of_turn(
                "baddreams",
                st_bd,
                constants.USER,
                antasma,
                constants.OPPONENT,
                awake_foe,
            )
            is None
        )

        # 3. Chaos Emeralds alias triggers Spoiler -> Super Sonic
        spoiler = Pokemon(
            "spoiler",
            50,
            ["electric", "fighting"],
            70,
            150,
            "chaosemeralds",
            None,
            100,
            70,
            100,
            70,
            120,
            "serious",
            (85,) * 6,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            False,
            set(),
        )
        st_ce = State(
            Side(spoiler, {}, (0, None), defaultdict(int), (0, None)),
            Side(foe, {}, (0, None), defaultdict(int), (0, None)),
            None,
            None,
            False,
        )
        ce_instrs = ability_before_move(
            "chaosemeralds", st_ce, constants.USER, normal_mv, spoiler, foe
        )
        assert ce_instrs is not None
        StateMutator(st_ce).apply(ce_instrs)
        assert hooks.resolve_mariomon_battle_form(spoiler) == (20162, "supersonic")

        # 4. Rex (Defeatist) & Wiggler (Anger Point) battle form resolution
        assert hooks.resolve_mariomon_battle_form(
            types.SimpleNamespace(id="rex", ability="defeatist", hp=50, maxhp=100)
        ) == (20154, "rexsquished")
        assert (
            hooks.resolve_mariomon_battle_form(
                types.SimpleNamespace(id="rex", ability="defeatist", hp=51, maxhp=100)
            )
            is None
        )
        assert hooks.resolve_mariomon_battle_form(
            types.SimpleNamespace(
                id="wiggler", ability="angerpoint", hp=100, maxhp=100, attack_boost=6
            )
        ) == (20159, "wigglerangry")

    _with_clean_modules(_run)


def test_mariomon_cries_and_discovery_map_prerequisites():
    _ensure_mock_ankimon_env()
    from Ankimon.functions.encounter_data import PREREQUISITES

    # 1. Verify strict DAG across all PREREQUISITES (zero cycles) and Mariomon chains
    assert PREREQUISITES[20146] == {20003, 20006, 20009}
    assert PREREQUISITES[20149] == {20147, 20148}
    assert PREREQUISITES[20150] == {20033, 20094}
    assert PREREQUISITES[20152] == {20146, 20149, 20150, 20151}
    for node_id in (20146, 20149, 20150, 20152):
        assert node_id in PREREQUISITES

    visiting = set()
    visited = set()

    def _dfs(nid):
        if nid in visited:
            return
        assert nid not in visiting, f"Cycle detected at {nid}"
        visiting.add(nid)
        reqs = PREREQUISITES.get(nid)
        if reqs:
            deps = reqs[1] if isinstance(reqs, tuple) and reqs[0] == "OR" else reqs
            for dep in deps:
                _dfs(dep)
        visiting.remove(nid)
        visited.add(nid)

    for key in PREREQUISITES:
        _dfs(key)

    ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
    assert "MARIOMON_APEX_IDS" in ankidex_js
    assert "MARIOMON_TARGET_IDS" in ankidex_js

    # 2. Opt-in ROM cries validation: missing 20001.ogg fails loudly
    sounds_dir = SPRITES_DIR / "sounds"
    if os.environ.get("ANKIMON_VALIDATE_MARIOMON_PACK") == "1":
        assert (sounds_dir / "20001.ogg").is_file()
        for pid in range(20001, 20163):
            ogg = sounds_dir / f"{pid}.ogg"
            assert ogg.is_file(), ogg
            raw = ogg.read_bytes()
            assert raw[:4] == b"OggS" and len(raw) > 1000, ogg


def test_mariomon_flavor_text_cleanups_and_dex_denominator_gating():
    flav = json.loads(
        (ANKIMON_DIR / "ankidex" / "pokedex_flavor.json").read_text("utf-8")
    )
    for pid in range(20001, 20163):
        txt = flav[str(pid)]
        for bad in ("Mariomon Mariomon", "Theiving", "World 4 -1", "  "):
            assert bad not in txt, f"{pid} still has {bad!r}: {txt}"

    import importlib

    def _run():
        _install_web_shell_stubs()
        ef = importlib.import_module("Ankimon.functions.encounter_functions")
        sim = importlib.import_module("Ankimon.pyobj.encounter_simulator_dialog")

        fake_db = MagicMock(
            get_all_pokemon_ids=MagicMock(return_value={1, 25}),
            get_all_pokemon=MagicMock(return_value=[]),
        )
        orig_ef_db, orig_ef_settings = ef.services.db, ef.settings_obj
        orig_sim_db, orig_sim_settings = sim.services.db, sim.services.settings
        orig_tc, orig_tr, orig_mp = (
            sim.services.trainer_card,
            sim.services.tracker,
            sim.services.main_pokemon,
        )
        try:
            ef.services.db = fake_db
            ef.settings_obj = {"misc.mariomon": False}
            ep_off = ef.calculate_mastery_index_ep(0, 100, 1)

            ef.settings_obj = {"misc.mariomon": True}
            ep_on = ef.calculate_mastery_index_ep(0, 100, 1)
            # With 2 vanilla caught: 2/1025 > 2/1177 -> higher EP when Mariomon is off
            assert ep_off > ep_on

            sim.services.db = fake_db
            sim.services.trainer_card = types.SimpleNamespace(level=10)
            sim.services.tracker = types.SimpleNamespace(get_total_reviews=lambda: 50)
            sim.services.main_pokemon = types.SimpleNamespace(level=20)
            sim.services.settings = {
                "misc.mariomon": False,
                "battle.daily_average": 100,
                "misc.active_region": None,
            }
            bridge = sim.SimulatorBridge(None)
            st_off = json.loads(bridge.get_initial_state())
            assert st_off["mariomon_enabled"] is False
            assert st_off["species_count_vanilla"] == 1025
            assert st_off["species_count_mariomon"] == 1177
            assert st_off["dex_completion"] == st_off["dex_completion_vanilla"]
        finally:
            ef.services.db, ef.settings_obj = orig_ef_db, orig_ef_settings
            sim.services.db, sim.services.settings = orig_sim_db, orig_sim_settings
            (
                sim.services.trainer_card,
                sim.services.tracker,
                sim.services.main_pokemon,
            ) = (
                orig_tc,
                orig_tr,
                orig_mp,
            )

    _with_clean_modules(_run)


def test_reviewer_hud_mariomon_gen_label_and_web_settings_gen_guard():
    import importlib

    def _run():
        _install_web_shell_stubs()
        rev = importlib.import_module("Ankimon.pyobj.reviewer_obj")
        schema = importlib.import_module("Ankimon.ankimon_items_web.settings_schema")

        assert rev._format_generation_badge(20010, 9) == "(Mariomon)"
        assert rev._format_generation_badge(20023, 9) == "(Mariomon)"
        assert rev._format_generation_badge(25, 1) == "(Gen 1)"

        all_off = {f"misc.gen{i}": False for i in range(1, 10)} | {
            "misc.mariomon": False
        }
        orig_gen1 = {f"misc.gen{i}": (i == 1) for i in range(1, 10)} | {
            "misc.mariomon": False
        }
        reverted, adj_reverted = schema.validate_and_clamp(dict(all_off), orig_gen1)
        assert reverted["misc.gen1"] is True
        assert any("At least one generation" in m for m in adj_reverted)

        fallback, adj_fallback = schema.validate_and_clamp(dict(all_off), None)
        assert fallback["misc.gen1"] is True
        assert any("At least one generation" in m for m in adj_fallback)

        mariomon_only = {f"misc.gen{i}": False for i in range(1, 10)} | {
            "misc.mariomon": True
        }
        kept, adj_kept = schema.validate_and_clamp(dict(mariomon_only), orig_gen1)
        assert kept["misc.mariomon"] is True
        assert all(kept[f"misc.gen{i}"] is False for i in range(1, 10))
        assert adj_kept == []

    _with_clean_modules(_run)


def test_play_sound_user_path_and_legacy_pokedex_mariomon():
    import importlib
    import tempfile

    def _run():
        _install_web_shell_stubs()
        utils = importlib.import_module("Ankimon.utils")
        ev_mod = importlib.import_module("Ankimon.events")
        bus = ev_mod.events

        with tempfile.TemporaryDirectory() as td:
            sounds_dir = Path(td) / "sounds"
            sounds_dir.mkdir(parents=True, exist_ok=True)
            (sounds_dir / "20010.ogg").write_bytes(b"OggS-test")

            orig_folder = utils.pkmnimgfolder
            utils.pkmnimgfolder = Path(td)
            bus.drain()
            bus.enable()
            try:
                settings = {"audio.sounds": True, "audio.volume": 50}
                utils.play_sound(20010, settings)
                emitted = bus.drain()
                assert any(
                    e.get("type") == "sound"
                    and e.get("kind") == "cry"
                    and e.get("pokemon_id") == 20010
                    for e in emitted
                ), emitted

                utils.play_sound(20999, settings)
                assert bus.drain() == []
            finally:
                utils.pkmnimgfolder = orig_folder
                bus.disable()
                bus.drain()

        names = json.loads(
            (ANKIMON_DIR / "pokedex" / "pokemon_names.json").read_text("utf-8")
        )
        assert len(names) == 1179
        assert names["20001"] == "Piranha Plant"
        assert names["20010"] == "Goomba"
        assert names["20152"] == "Tiptron"

        pokedex_html = (ANKIMON_DIR / "pokedex" / "pokedex.html").read_text("utf-8")
        assert 'urlParams.get("mariomon")' in pokedex_html
        assert "20152" in pokedex_html

        pokedex_obj_src = (ANKIMON_DIR / "pokedex" / "pokedex_obj.py").read_text(
            "utf-8"
        )
        assert 'query.addQueryItem("mariomon"' in pokedex_obj_src

    _with_clean_modules(_run)


def test_mariomon_non_english_fallback_and_legacy_achievements_badges():
    import importlib

    def _run():
        _install_web_shell_stubs()
        pf = importlib.import_module("Ankimon.functions.pokedex_functions")

        assert pf.get_pokemon_diff_lang_name(20010, 1) == "Goomba"
        assert pf.get_pokemon_diff_lang_name(20153, 7) == "Fuzzy Swarm"
        assert pf.get_pokemon_descriptions(20010, 5) != "Description not found."
        assert (
            pf.get_pokemon_diff_lang_name(999999, 1)
            == "No Translation in this language"
        )
        assert pf.get_pokemon_descriptions(999999, 5) == "Description not found."

        ach_html = (ANKIMON_DIR / "achievements" / "achievements.html").read_text(
            "utf-8"
        )
        assert "../addon_sprites/badges/" in ach_html
        assert "triedBundled" in ach_html

        pdex = json.loads((DATA_DIR / "pokedex.json").read_text("utf-8"))
        assert pdex["mawmaw"]["abilities"]["H"] == "Dragon's Maw"
        assert pdex["strollinstu"]["name"] == "Strollin' Stu"
        legacy_names = json.loads(
            (ANKIMON_DIR / "pokedex" / "pokemon_names.json").read_text("utf-8")
        )
        assert legacy_names["20082"] == "Strollin' Stu"

    _with_clean_modules(_run)


def test_coderabbit_crown_cap_recruitment_and_tm_pool_gating():
    import importlib

    def _run():
        _install_web_shell_stubs()
        services_mod = importlib.import_module("Ankimon.services")
        iw_mod = importlib.import_module("Ankimon.pyobj.item_window")
        shop_mod = importlib.import_module("Ankimon.pyobj.ankimon_shop")
        enc_mod = importlib.import_module("Ankimon.functions.encounter_functions")
        bl_mod = importlib.import_module("Ankimon.battle_loop")

        class _BagDB:
            def __init__(self, stock):
                self.stock = dict(stock)

            def get_item(self, name):
                qty = self.stock.get(name, 0)
                return {"item": name, "quantity": qty} if qty > 0 else None

            def consume_item(self, name):
                if self.stock.get(name, 0) > 0:
                    self.stock[name] -= 1
                    return True
                return False

            def refund_item(self, item):
                name = item["item"]
                self.stock[name] = self.stock.get(name, 0) + 1
                return True

        fake_db = _BagDB({"crown-cap": 1})
        tracker = types.SimpleNamespace(caught=0)
        enemy = types.SimpleNamespace(
            id=20010, name="goomba", level=10, hp=30, max_hp=30, type=["Normal"]
        )
        main = types.SimpleNamespace(
            id=20001, name="piranhaplant", level=20, hp=50, current_hp=50, max_hp=50
        )
        fake_logger = MagicMock()
        services_mod.services.populate(
            db=fake_db,
            tracker=tracker,
            logger=fake_logger,
            main_pokemon=main,
            enemy_pokemon=enemy,
            settings=MagicMock(),
            test_window=None,
            reviewer=None,
        )

        # Build a lightweight ItemWindow instance bypassing Qt widget setup
        bag = iw_mod.ItemWindow.__new__(iw_mod.ItemWindow)
        bag.logger = fake_logger
        bag.settings_obj = services_mod.services.settings
        bag.main_pokemon = main
        bag.enemy_pokemon = enemy
        bag.achievements = {}
        bag._item_action_in_progress = False
        bag._refresh_bag = MagicMock()
        bag.hp_heal_items = {}
        bag.fossil_pokemon = {}
        bag.escape_items = {}
        bag.pokeball_chances = {"crown-cap": 100}

        captured_calls = []
        resolved_calls = []
        spawned_calls = []
        call_order = []
        orig_catch = enc_mod.catch_pokemon
        orig_new = enc_mod.new_pokemon
        orig_resolve = bl_mod._resolve_main_faint_for_enemy

        def _fake_catch(ep, trk, **kwargs):
            trk.caught += 1
            captured_calls.append(ep.id)
            call_order.append(("catch", ep.id))

        def _fake_resolve(m, e):
            resolved_calls.append(e.id)
            call_order.append(("resolve", e.id))

        def _fake_new_pokemon(ep, *a, **k):
            spawned_calls.append(ep.id)
            call_order.append(("respawn", ep.id))
            ep.id = 20019

        enc_mod.catch_pokemon = _fake_catch
        enc_mod.new_pokemon = _fake_new_pokemon
        bl_mod._resolve_main_faint_for_enemy = _fake_resolve
        try:
            # Successful crown-cap throw consumes 1 cap, recruits target, settles & respawns
            res = bag.dispatch_use("crown-cap")
            assert res["ok"] is True
            assert fake_db.stock["crown-cap"] == 0
            assert captured_calls == [20010]
            assert resolved_calls == [20010]
            assert spawned_calls == [20010]
            assert call_order == [
                ("catch", 20010),
                ("resolve", 20010),
                ("respawn", 20010),
            ]
            assert enemy.id == 20019

            # Empty bag must NOT recruit or report success
            tracker.caught = 0
            res_empty = bag.dispatch_use("crown-cap")
            assert res_empty["ok"] is False
            assert captured_calls == [20010]
        finally:
            enc_mod.catch_pokemon = orig_catch
            enc_mod.new_pokemon = orig_new
            bl_mod._resolve_main_faint_for_enemy = orig_resolve

        # Daily TM pool must exclude Mariomon-only moves (moonblast) when Mariomon is off
        class _SettingsObj:
            def __init__(self, flag):
                self.flag = flag

            def get(self, key, default=None):
                if key == "misc.mariomon":
                    return self.flag
                return default

        shop_obj = shop_mod.PokemonShopManager.__new__(shop_mod.PokemonShopManager)
        shop_obj.tm_price = 1000
        shop_obj.settings_obj = _SettingsObj(False)
        pool_off = {tm["name"] for tm in shop_obj.get_tm_pool()}
        assert "moonblast" not in pool_off

        shop_obj.settings_obj = _SettingsObj(True)
        pool_on = {tm["name"] for tm in shop_obj.get_tm_pool()}
        assert "moonblast" in pool_on

    _with_clean_modules(_run)


def test_coderabbit_sniffit_evo_moves_and_minion_flavor():
    import importlib

    def _run():
        _ensure_mock_ankimon_env()
        lr = importlib.import_module("Ankimon.functions.learnset_retrieval")
        lv1_moves = lr._get_learnset_moves("sniffit", 1, generation=9)
        assert "mirrorshot" in lv1_moves and "lockon" in lv1_moves
        evo_moves = lr.get_evolution_moves_for_pokemon("sniffit", 26, generation=9)
        assert "mirrorshot" in evo_moves and "lockon" in evo_moves

        flavor_json = json.loads(
            (ANKIMON_DIR / "ankidex" / "pokedex_flavor.json").read_text("utf-8")
        )
        assert "2026-12-06" not in flavor_json["20098"]
        assert ".Gift" not in flavor_json["20098"]
        assert "Found in:" not in flavor_json["20098"]
        assert "snake king" in flavor_json["20098"]

        with open(DATA_DIR / "pokemon_species_flavor_text.csv", encoding="utf-8") as f:
            rows = {r[0]: r[3] for r in csv.reader(f) if r and r[0] == "20098"}
        assert "20098" in rows
        assert "2026-12-06" not in rows["20098"]
        assert ".Gift" not in rows["20098"]
        assert "Found in:" not in rows["20098"]
        assert "snake king" in rows["20098"]

    _with_clean_modules(_run)


def test_coderabbit_form_ivs_powerconstruct_hp_and_disguise_fly():
    if not (ANKIMON_DIR / "poke_engine" / "objects.py").is_file():
        return
    import importlib

    def _run():
        _ensure_mock_ankimon_env()
        for mod_name in list(sys.modules):
            if mod_name == "Ankimon.poke_engine" or mod_name.startswith(
                "Ankimon.poke_engine."
            ) or mod_name == "Ankimon.functions.ankimon_hooks_to_poke_engine":
                sys.modules.pop(mod_name, None)

        hooks = importlib.import_module("Ankimon.functions.ankimon_hooks_to_poke_engine")
        from Ankimon.poke_engine import constants
        from Ankimon.poke_engine.find_state_instructions import (
            get_state_instructions_from_move,
        )
        from Ankimon.poke_engine.helpers import calculate_stats
        from Ankimon.poke_engine.objects import Pokemon, Side, StateMutator, TransposeInstruction
        from Ankimon.poke_engine.special_effects.abilities import before_move

        # 1. Schooling & Power Construct preserve side IVs (0 IV != 31 IV)
        fuzzy_zero_atk = calculate_stats(
            hooks._mariomon_schooling_forms()["fuzzy"],
            50,
            ivs=(0, 0, 0, 0, 0, 0),
            evs=(0, 0, 0, 0, 0, 0),
            nature="serious",
        )[constants.ATTACK]
        fuzzy_perf_atk = calculate_stats(
            hooks._mariomon_schooling_forms()["fuzzy"],
            50,
            ivs=(31, 31, 31, 31, 31, 31),
            evs=(0, 0, 0, 0, 0, 0),
            nature="serious",
        )[constants.ATTACK]
        assert fuzzy_zero_atk < fuzzy_perf_atk

        fuzzy_eng = Pokemon("fuzzy", 50, ["dark"], 10, 100, "schooling", None, 200, 100, 100, 100, 50, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "bite"}])
        foe = Pokemon("goomba", 50, ["normal"], 100, 100, "runaway", None, 50, 50, 50, 50, 50, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        st_school = hooks._AnkimonEngineState(
            Side(fuzzy_eng, {}, (0, 0), {}, (0, 0)),
            Side(foe, {}, (0, 0), {}, (0, 0)),
            None,
            None,
            False,
        )
        st_school._ankimon_side_ivs = {constants.USER: (0, 0, 0, 0, 0, 0), constants.OPPONENT: (31,) * 6}
        instrs = before_move.schooling(st_school, constants.USER, {"id": "bite"}, fuzzy_eng, foe)
        assert instrs and instrs[0][2][1] == fuzzy_zero_atk

        spoiler_eng = Pokemon("spoiler", 50, ["electric"], 40, 140, "powerconstruct", None, 100, 80, 100, 80, 100, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        st_pc = hooks._AnkimonEngineState(
            Side(spoiler_eng, {}, (0, 0), {}, (0, 0)),
            Side(foe, {}, (0, 0), {}, (0, 0)),
            None,
            None,
            False,
        )
        st_pc._ankimon_side_ivs = {constants.USER: (0, 0, 0, 0, 0, 0), constants.OPPONENT: (31,) * 6}
        st_pc._ankimon_main_individual_id = "pc-ind-1"
        pc_instrs = before_move.powerconstruct(st_pc, constants.USER, {"id": "tackle"}, spoiler_eng, foe)
        expected_sonic = calculate_stats(
            {
                constants.HITPOINTS: 124,
                constants.ATTACK: 153,
                constants.DEFENSE: 75,
                constants.SPECIAL_ATTACK: 143,
                constants.SPECIAL_DEFENSE: 75,
                constants.SPEED: 230,
            },
            50,
            ivs=(0, 0, 0, 0, 0, 0),
            evs=(0, 0, 0, 0, 0, 0),
            nature="serious",
        )
        assert pc_instrs[0][2][1] == expected_sonic[constants.ATTACK]
        assert pc_instrs[0][2][0] == expected_sonic[constants.HITPOINTS]

        # 2. sync_active_pokemon_hp preserves transformed maxhp after potion heal
        spoiler_eng.volatile_status.add("powerconstruct_transformed")
        spoiler_eng.maxhp = expected_sonic[constants.HITPOINTS]
        spoiler_eng.hp = 100
        main_stub = types.SimpleNamespace(
            individual_id="pc-ind-1",
            max_hp=140,
            current_hp=160,
            battle_max_hp=expected_sonic[constants.HITPOINTS],
        )
        assert hooks.sync_active_pokemon_hp(st_pc, main_stub) is True
        assert spoiler_eng.maxhp == expected_sonic[constants.HITPOINTS]
        assert spoiler_eng.hp == 160

        # 3. Disguise preserves two-turn Fly cleanup (MUTATOR_REMOVE_VOLATILE_STATUS)
        fly_atk = Pokemon("pidgeot", 50, ["normal", "flying"], 150, 150, "keeneye", None, 100, 80, 70, 70, 100, "serious", (0, 0, 0, 0, 0, 0), volatile_status={"fly"}, moves=[{"id": "fly"}])
        uproot_def = Pokemon("uproot", 50, ["grass", "dark"], 160, 160, "disguise", None, 90, 90, 80, 90, 80, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        st_fly = hooks._AnkimonEngineState(
            hooks.reset_side(fly_atk),
            hooks.reset_side(uproot_def),
            None,
            None,
            False,
        )
        fly_move = {
            constants.ID: "fly",
            constants.NAME: "Fly",
            constants.TYPE: "flying",
            constants.CATEGORY: constants.PHYSICAL,
            constants.BASE_POWER: 90,
            constants.ACCURACY: 100,
            constants.PP: 15,
            constants.PRIORITY: 0,
            constants.FLAGS: {"charge": 1, "contact": 1, "protect": 1, "mirror": 1},
            constants.SECONDARY: None,
            constants.TARGET: "normal",
        }
        fly_outcomes = get_state_instructions_from_move(
            StateMutator(st_fly),
            fly_move,
            {"id": "tackle", "category": "physical"},
            constants.USER,
            constants.OPPONENT,
            True,
            TransposeInstruction(1.0, [], False),
        )
        busted = [o for o in fly_outcomes if "disguise_busted" in str(o.instructions)]
        assert busted, fly_outcomes
        assert (constants.MUTATOR_REMOVE_VOLATILE_STATUS, constants.USER, "fly") in busted[0].instructions

    _with_clean_modules(_run)


def test_coderabbit_ui_starter_ankidex_and_simulator_fixes():
    import importlib

    def _run():
        _install_web_shell_stubs(mock_starter_window=False)
        sw_mod = importlib.import_module("Ankimon.pyobj.starter_window")

        class _SettingsObj:
            def __init__(self, overrides):
                self.overrides = overrides

            def get(self, key, default=True):
                return self.overrides.get(key, default)

        win = sw_mod.StarterWindow.__new__(sw_mod.StarterWindow)
        win.current_gen = 0
        # Default misc.gen9=False and misc.mariomon=False -> 8 groups wrapping cleanly
        win.settings_obj = _SettingsObj({"misc.gen9": False, "misc.mariomon": False})
        groups_8 = win._enabled_starter_groups()
        assert [g[0] for g in groups_8] == [f"Gen {i}" for i in range(1, 9)]
        win.current_gen = 7  # On Gen 8 -> next group wraps to Gen 1, not Gen 9
        assert groups_8[(win.current_gen + 1) % len(groups_8)][0] == "Gen 1"

        # All vanilla + Mariomon -> after Gen 9 comes Mariomon, then Gen 1
        win.settings_obj = _SettingsObj({"misc.mariomon": True})
        groups_all = win._enabled_starter_groups()
        assert [g[0] for g in groups_all] == [f"Gen {i}" for i in range(1, 10)] + ["Mariomon"]
        assert groups_all[(8 + 1) % len(groups_all)][0] == "Mariomon"
        assert groups_all[(9 + 1) % len(groups_all)][0] == "Gen 1"

        ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
        assert "state.rawAllPokemon && state.rawAllPokemon.length > 0" in ankidex_js
        assert "const totalChains = visualChains.length;" in ankidex_js
        assert "MARIOMON_APEX_IDS.has(id) || MARIOMON_TARGET_IDS.has(id)" in ankidex_js
        sim_js = (ANKIMON_DIR / "encounter_simulator" / "simulator.js").read_text("utf-8")
        assert "Mushroom Kingdom +30% boost" not in sim_js
        assert "includes Mariomon dex denominator" in sim_js

    _with_clean_modules(_run)


def test_mariomon_type_badges_in_ankidex_and_pc_box():
    _ensure_mock_ankimon_env()
    from Ankimon.functions.gui_functions import type_icon_path

    expected_types = (
        "normal",
        "fire",
        "water",
        "grass",
        "electric",
        "ice",
        "fighting",
        "poison",
        "ground",
        "flying",
        "psychic",
        "bug",
        "rock",
        "ghost",
        "dragon",
        "dark",
        "steel",
        "fairy",
    )
    mariomon_types_dir = ANKIMON_DIR / "addon_sprites" / "Types" / "mariomon"
    for t_name in expected_types:
        asset = mariomon_types_dir / f"{t_name}.png"
        assert asset.is_file(), f"Missing Mariomon type asset: {asset}"
        assert asset.stat().st_size > 0
        m_path = Path(str(type_icon_path(t_name.capitalize(), mariomon=True)))
        v_path = Path(str(type_icon_path(t_name.capitalize())))
        assert m_path.name == f"{t_name}.png"
        assert m_path.parent.name == "mariomon"
        assert v_path.parent.name == "Types"

    ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
    assert "MARIOMON_TYPE_ABBR" in ankidex_js
    assert "function renderTypeFilters()" in ankidex_js
    assert "function useMariomonTypesForSpecies(p)" in ankidex_js

    ankidex_css = (ANKIMON_DIR / "ankidex" / "ankidex.css").read_text("utf-8")
    assert ".mariomon-type-badge" in ankidex_css
    assert ".mini-type.mariomon-type" in ankidex_css

    details_src = (ANKIMON_DIR / "gui_classes" / "pokemon_details.py").read_text(
        "utf-8"
    )
    assert "mariomon=True" in details_src
    assert "MARIOMON_MIN_ID <= _tid <= MARIOMON_MAX_ID" in details_src

    pc_box_src = (ANKIMON_DIR / "pyobj" / "pc_box.py").read_text("utf-8")
    assert "type_icon_path(m_type.lower(), mariomon=True)" in pc_box_src


def test_coderabbit_pr1105_fixes():
    """Regression coverage for PR #1105 CodeRabbit fixes."""
    import importlib
    import inspect
    import tempfile

    def _run():
        _ensure_mock_ankimon_env()
        _install_web_shell_stubs(mock_pokemon_obj=False, mock_starter_window=False)

        # 1. Ankidex per-species badge helper uses actual_id
        ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
        assert "isMariomonId(p.actual_id)" in ankidex_js

        # 2. _FormTolerantPokedex resolves Mariomon weights (not 100 kg fallback)
        hook_mod = importlib.import_module(
            "Ankimon.functions.ankimon_hooks_to_poke_engine"
        )
        from Ankimon.poke_engine import constants
        from Ankimon.poke_engine import find_state_instructions
        from Ankimon.poke_engine.objects import Pokemon, Side, State, StateMutator, TransposeInstruction

        hook_mod._install_form_tolerant_pokedex()
        from Ankimon.poke_engine.special_effects.moves import modify_move

        assert modify_move.pokedex["piranhaplant"][constants.WEIGHT] == 7.0
        assert modify_move.pokedex["exor"][constants.WEIGHT] == 400.0
        assert modify_move.pokedex["pikachu"][constants.WEIGHT] == 6.0

        # 3 & 4. Disguise removes blocked-KO Beast Boost and scales drain/recoil to chip
        from collections import defaultdict

        hook_mod._install_mariomon_form_abilities()

        def _eng_mon(mon_id, hp, maxhp, ability, types, stats):
            atk, df, spa, spd, spe = stats
            return Pokemon(
                mon_id,
                50,
                types,
                hp,
                maxhp,
                ability,
                None,
                atk,
                df,
                spa,
                spd,
                spe,
                "serious",
                (0, 0, 0, 0, 0, 0),
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                None,
                False,
                set(),
                [{"id": "tackle", "disabled": False, "current_pp": 35}],
            )

        uproot = _eng_mon("uproot", 160, 160, "disguise", ["grass", "dark"], (100, 50, 100, 50, 100))
        attacker = _eng_mon("charizard", 100, 200, "beastboost", ["fire", "flying"], (180, 100, 220, 100, 150))
        flare_blitz = {
            constants.ID: "flareblitz",
            constants.NAME: "Flare Blitz",
            constants.TYPE: "fire",
            constants.CATEGORY: constants.PHYSICAL,
            constants.BASE_POWER: 120,
            constants.ACCURACY: 100,
            constants.PP: 15,
            constants.TARGET: constants.NORMAL,
            constants.PRIORITY: 0,
            constants.FLAGS: {constants.CONTACT: 1},
            constants.SECONDARY: None,
            constants.RECOIL: [1, 3],
        }
        giga_drain = {
            constants.ID: "gigadrain",
            constants.NAME: "Giga Drain",
            constants.TYPE: "grass",
            constants.CATEGORY: constants.SPECIAL,
            constants.BASE_POWER: 120,
            constants.ACCURACY: 100,
            constants.PP: 10,
            constants.TARGET: constants.NORMAL,
            constants.PRIORITY: 0,
            constants.FLAGS: {},
            constants.SECONDARY: None,
            constants.DRAIN: [1, 2],
        }
        for mv_dict, expect_recoil, expect_drain in (
            (flare_blitz, int((1 / 3) * 20), None),
            (giga_drain, None, int((1 / 2) * 20)),
        ):
            st = State(
                Side(attacker, {}, (0, None), defaultdict(int), (0, None)),
                Side(uproot, {}, (0, None), defaultdict(int), (0, None)),
                None,
                None,
                False,
            )
            outcomes = find_state_instructions.get_state_instructions_from_move(
                StateMutator(st),
                mv_dict,
                {"id": "tackle", "category": "physical"},
                constants.USER,
                constants.OPPONENT,
                True,
                TransposeInstruction(1.0, [], False),
            )
            assert outcomes, mv_dict[constants.ID]
            for o in outcomes:
                # Uproot only takes 20 chip damage, so Beast Boost must NOT activate
                assert not any(
                    ins[0] == constants.MUTATOR_BOOST and ins[1] == constants.USER
                    for ins in o.instructions
                ), o.instructions
                assert not o.frozen
                if expect_recoil is not None:
                    atk_dmgs = [
                        ins[2]
                        for ins in o.instructions
                        if ins[0] == constants.MUTATOR_DAMAGE and ins[1] == constants.USER
                    ]
                    assert atk_dmgs == [expect_recoil], atk_dmgs
                if expect_drain is not None:
                    atk_heals = [
                        ins[2]
                        for ins in o.instructions
                        if ins[0] == constants.MUTATOR_HEAL and ins[1] == constants.USER
                    ]
                    assert atk_heals == [expect_drain], atk_heals

        # 5. sync_active_pokemon_stats applies HP training to transformed Spoiler
        from Ankimon.pyobj.pokemon_obj import PokemonObject
        from Ankimon.functions.pokedex_functions import search_pokedex

        spoiler_entry = {
            k: search_pokedex("spoiler", k)
            for k in ("name", "species_id", "types", "baseStats", "growthRate", "base_experience")
        }
        mon = PokemonObject(
            name=spoiler_entry["name"],
            gender="M",
            level=55,
            id=spoiler_entry["species_id"],
            ability="Power Construct",
            type=spoiler_entry["types"],
            base_stats=spoiler_entry["baseStats"],
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31},
            attacks=["Tackle"],
            base_experience=spoiler_entry["base_experience"] or 100,
            current_hp=100,
            growth_rate=spoiler_entry["growthRate"] or "slow",
            individual_id="spoiler-train-id",
            shiny=False,
            captured_date="2026-01-01 00:00:00",
            tier="Mythical",
        )
        wild = PokemonObject(
            name="Goomba",
            gender="M",
            level=10,
            id=20010,
            ability="Run Away",
            type=["Normal"],
            base_stats={"hp": 40, "atk": 40, "def": 40, "spa": 40, "spd": 40, "spe": 40},
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            attacks=["Tackle"],
            base_experience=50,
            current_hp=20,
            growth_rate="medium",
            individual_id="wild-goomba-id",
            shiny=False,
            captured_date="2026-01-01 00:00:00",
            tier="Normal",
        )
        eng_state = hook_mod._AnkimonEngineState(
            hook_mod.reset_side(mon.to_poke_engine_Pokemon()),
            hook_mod.reset_side(wild.to_poke_engine_Pokemon()),
            None,
            None,
            False,
        )
        eng_state._ankimon_main_individual_id = "spoiler-train-id"
        eng_state._ankimon_main_stats = dict(mon.stats)
        eng_state._ankimon_side_ivs = {constants.USER: hook_mod.extract_ivs_tuple(mon)}
        eng_state.user.active.volatile_status.add("powerconstruct_transformed")
        eng_state.user.active.maxhp = 218  # Supersonic L55 31 IV 0 EV HP
        eng_state.user.active.hp = 200
        mon.ev["hp"] = 4
        assert hook_mod.sync_active_pokemon_stats(eng_state, mon) is True
        assert eng_state.user.active.maxhp == 219, eng_state.user.active.maxhp

        # 6. _credit_rest_to_active regenerates transformed Spoiler from live HP
        bl_mod = importlib.import_module("Ankimon.battle_loop")
        srv_mod = importlib.import_module("Ankimon.services")
        hp_rec = importlib.import_module("Ankimon.functions.hp_recovery")

        bl_mod._last_rest_credit = None
        mon_rest = types.SimpleNamespace(
            individual_id="spoiler-rest-id",
            name="Spoiler",
            max_hp=130,
            battle_max_hp=184,
            current_hp=164,
            hp=164,
            _battle_hp_regen_at=1000.0,
        )
        updated_db_hps = []
        fake_db = MagicMock()
        fake_db.update_pokemon_current_hp = lambda iid, hp: updated_db_hps.append((iid, hp))
        fake_db.regenerate_pokemon_hp = MagicMock(return_value={})
        srv_mod.services.db = fake_db
        bl_mod.settings_obj = MagicMock(get=lambda k, d=None: True if k == "battle.hp_regeneration" else d)
        orig_ts = bl_mod.current_timestamp
        bl_mod.current_timestamp = lambda: 1000.0 + hp_rec.REGEN_FULL_HEAL_SECONDS / 2
        try:
            bl_mod._credit_rest_to_active(mon_rest, None)
        finally:
            bl_mod.current_timestamp = orig_ts
        assert mon_rest.current_hp == 184, mon_rest.current_hp
        assert updated_db_hps == [("spoiler-rest-id", 130)], updated_db_hps
        fake_db.regenerate_pokemon_hp.assert_not_called()

        # 7. random_item excludes Mariomon capture caps, NOT vanilla bottle-cap
        utils_mod = importlib.import_module("Ankimon.utils")
        utils_mod.clear_utils_caches()
        with tempfile.TemporaryDirectory() as tmp_items:
            tmp_p = Path(tmp_items)
            for nm in ("bottle-cap.png", "gold-bottle-cap.png", "plumber-cap.png", "potion.png"):
                (tmp_p / nm).write_bytes(b"png")
            orig_items_path = utils_mod.items_path
            utils_mod.items_path = tmp_p
            try:
                utils_mod.clear_utils_caches()
                # Populate cache
                utils_mod.random_item()
                pool = set(utils_mod._random_item_cache or [])
                assert "bottle-cap" in pool
                assert "gold-bottle-cap" in pool
                assert "plumber-cap" not in pool
            finally:
                utils_mod.items_path = orig_items_path
                utils_mod.clear_utils_caches()

        # 8. get_daily_tms filters stale Mariomon TMs when misc.mariomon is disabled
        shop_mod = importlib.import_module("Ankimon.pyobj.ankimon_shop")
        mgr = shop_mod.PokemonShopManager.__new__(shop_mod.PokemonShopManager)
        mgr.settings_obj = MagicMock(get=lambda k, d=None: False if k == "misc.mariomon" else d)
        mgr.tm_price = 1000
        srv_mod.services.trainer_card = types.SimpleNamespace(level=5)
        from datetime import datetime as _real_dt

        class _FrozenDateTime:
            @classmethod
            def now(cls, tz=None):
                return _real_dt(2026, 6, 15, 12, 0, 0, tzinfo=tz)

        today = "2026-06-15"
        srv_mod.services.db = MagicMock(
            get_user_data=MagicMock(
                return_value={
                    "date": today,
                    "technical_machines": [
                        {"name": "moonblast", "description": "x", "price": 100},
                    ],
                }
            )
        )
        orig_shop_dt = shop_mod.datetime
        shop_mod.datetime = _FrozenDateTime
        try:
            tms = mgr.get_daily_tms()
        finally:
            shop_mod.datetime = orig_shop_dt
        assert tms, "stale daily TMs must be replaced, not emptied"
        assert all(tm["name"] != "moonblast" for tm in tms), tms

        # 9. Failed DB save in Handle_Pokeball refunds cap and keeps tracker.caught == 0;
        # post-save failure (e.g. events.emit) does NOT refund.
        iw_mod = importlib.import_module("Ankimon.pyobj.item_window")
        enc_mod = importlib.import_module("Ankimon.functions.encounter_functions")
        events_mod = importlib.import_module("Ankimon.events")

        class _CatchDB:
            def __init__(self, fail_save):
                self.stock = {"crown-cap": 1}
                self.fail_save = fail_save
                self.saved = []

            def get_item(self, name):
                return {"item": name, "quantity": self.stock[name]} if self.stock.get(name, 0) > 0 else None

            def consume_item(self, item_name, count=1):
                if self.stock.get(item_name, 0) >= count:
                    self.stock[item_name] -= count
                    return {"item": item_name, "quantity": self.stock[item_name] + count}
                return None

            def refund_item(self, item):
                self.stock[item["item"]] = self.stock.get(item["item"], 0) + 1
                return True

            def save_pokemon(self, data):
                if self.fail_save:
                    raise RuntimeError("disk full")
                self.saved.append(data)
                return True

            def get_all_pokemon(self):
                return self.saved

        for fail_mode in ("save_raises", "emit_raises"):
            cdb = _CatchDB(fail_save=(fail_mode == "save_raises"))
            trk = types.SimpleNamespace(caught=0, pokemon_encounter=1, general_card_count_for_battle=0)
            enemy_mon = PokemonObject(
                name="Goomba",
                gender="M",
                level=10,
                id=20010,
                ability="Run Away",
                type=["Normal"],
                base_stats={"hp": 40, "atk": 40, "def": 40, "spa": 40, "spd": 40, "spe": 40},
                ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                iv={"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
                attacks=["Tackle"],
                base_experience=50,
                current_hp=10,
                growth_rate="medium",
                individual_id="goomba-save-test",
                shiny=False,
                captured_date="2026-01-01 00:00:00",
                tier="Normal",
            )
            srv_mod.services.populate(
                db=cdb,
                tracker=trk,
                logger=MagicMock(),
                main_pokemon=mon,
                enemy_pokemon=enemy_mon,
                settings=MagicMock(get=lambda k, d=None: d),
                test_window=None,
                reviewer=None,
            )
            enc_mod.ankimon_db = cdb
            enc_mod.settings_obj = srv_mod.services.settings
            enc_mod.translator = MagicMock(translate=lambda k, **kw: k)
            bag = iw_mod.ItemWindow.__new__(iw_mod.ItemWindow)
            bag.logger = srv_mod.services.logger
            bag.settings_obj = srv_mod.services.settings
            bag.main_pokemon = mon
            bag.enemy_pokemon = enemy_mon
            bag.achievements = None
            bag._item_action_in_progress = False
            bag._refresh_bag = MagicMock()
            bag.hp_heal_items = {}
            bag.fossil_pokemon = {}
            bag.escape_items = {}
            bag.pokeball_chances = {"crown-cap": 100}

            orig_emit = events_mod.events.emit
            if fail_mode == "emit_raises":
                def _boom(*a, **kw):
                    if a and a[0] == "catch":
                        raise RuntimeError("emit failed")
                    return orig_emit(*a, **kw)
                events_mod.events.emit = _boom
            try:
                res = bag.dispatch_use("crown-cap")
                assert res["ok"] is False
                if fail_mode == "save_raises":
                    assert cdb.stock["crown-cap"] == 1
                    assert trk.caught == 0
                else:
                    assert cdb.stock["crown-cap"] == 0
                    assert trk.caught == 1
            finally:
                events_mod.events.emit = orig_emit

        # 10. StarterWindow.choose_pokemon refuses Mariomon starter when disabled
        sw_mod = importlib.import_module("Ankimon.pyobj.starter_window")
        sw = sw_mod.StarterWindow.__new__(sw_mod.StarterWindow)
        sw.settings_obj = MagicMock(get=lambda k, d=None: False if k == "misc.mariomon" else d)
        sw.logger = MagicMock()
        mock_sw_db = MagicMock()
        srv_mod.services.db = mock_sw_db
        sw.choose_pokemon("piranhaplant")
        mock_sw_db.save_pokemon.assert_not_called()
        sw.logger.log_and_showinfo.assert_called_once()

        # 11. Mariomon sprite downloader manifest, commit-pinned SHA verification & PR #5 fallback
        su_mod = importlib.import_module("Ankimon.pyobj.sprite_updater")
        paths = su_mod._mariomon_sprite_paths()
        assert len(paths) == 1140, len(paths)
        assert "front_default/20001.png" in paths
        assert "front_default/female/20099.png" in paths
        assert "badges/201.png" in paths and "badges/202.png" in paths
        assert "sounds/20162.ogg" in paths
        assert not hasattr(su_mod, "_MARIOMON_UPSTREAM_RAW_BASE")

        valid_bytes = b"pngbytes"
        existing_bytes = b"existing"
        valid_sha = su_mod._git_blob_sha1(valid_bytes)
        existing_sha = su_mod._git_blob_sha1(existing_bytes)
        tree_items = [
            {
                "path": rel,
                "type": "blob",
                "sha": existing_sha if rel == "front_default/20001.png" else valid_sha,
            }
            for rel in paths
        ]

        class _FakeResp:
            def __init__(self, status_code, content=b"data", json_data=None):
                self.status_code = status_code
                self.content = content
                self._json_data = json_data

            def json(self):
                return self._json_data

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise RuntimeError(f"HTTP {self.status_code}")

        seen_urls = []
        corrupt_path = {"target": None}

        class _FakeSession:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def close(self):
                pass

            def get(self, url, timeout=15):
                seen_urls.append(("GET", url))
                if url.endswith("/commits/main"):
                    return _FakeResp(404)
                if f"/repos/{su_mod._MARIOMON_PR_REPO}/git/trees/{su_mod._MARIOMON_PR_COMMIT_SHA}" in url:
                    return _FakeResp(200, json_data={"truncated": False, "tree": tree_items})
                if corrupt_path["target"] and url.endswith("/" + corrupt_path["target"]):
                    return _FakeResp(200, content=b"tampered")
                if url.endswith("/front_default/20001.png"):
                    return _FakeResp(200, content=existing_bytes)
                return _FakeResp(200, content=valid_bytes)

        orig_session = getattr(su_mod.requests, "Session", None)
        su_mod.requests.Session = _FakeSession
        try:
            with tempfile.TemporaryDirectory() as tmp_sp:
                sp_dir = Path(tmp_sp)
                # Pre-seed 1 matching file (skipped) + 1 stale-SHA file (re-downloaded)
                (sp_dir / "front_default").mkdir(parents=True)
                (sp_dir / "front_default" / "20001.png").write_bytes(existing_bytes)
                (sp_dir / "front_default" / "20002.png").write_bytes(b"stale-revision")
                dl, fail = su_mod.download_mariomon_sprites(sp_dir)
                assert dl == 1139 and fail == 0, (dl, fail)
                marker = json.loads((sp_dir / ".mariomon_sprites_complete").read_text("utf-8"))
                assert marker["commit_sha"] == su_mod._MARIOMON_PR_COMMIT_SHA
                assert marker["files"] == 1140
                assert su_mod.has_mariomon_sprites(sp_dir) is True
                assert (sp_dir / "front_default" / "20001.png").read_bytes() == existing_bytes
                assert (sp_dir / "front_default" / "20002.png").read_bytes() == valid_bytes
                assert (sp_dir / "badges" / "201.png").read_bytes() == valid_bytes
                assert (sp_dir / "sounds" / "20162.ogg").read_bytes() == valid_bytes
                assert any(
                    op == "GET" and su_mod._MARIOMON_PR_RAW_BASE in u
                    for op, u in seen_urls
                )
                assert not any("/main/" in u for _, u in seen_urls)

            # Corrupt payload must be rejected by SHA check and leave no completion marker
            with tempfile.TemporaryDirectory() as tmp_bad:
                bad_dir = Path(tmp_bad)
                corrupt_path["target"] = "badges/202.png"
                dl_bad, fail_bad = su_mod.download_mariomon_sprites(bad_dir)
                assert dl_bad == 1139 and fail_bad == 1, (dl_bad, fail_bad)
                assert not (bad_dir / "badges" / "202.png").exists()
                assert not (bad_dir / ".mariomon_sprites_complete").exists()
        finally:
            if orig_session is None:
                delattr(su_mod.requests, "Session")
            else:
                su_mod.requests.Session = orig_session

        # start_mariomon_sprite_download invalidates cached sprite misses BEFORE on_complete runs
        def _test_mariomon_cache_invalidation():
            from unittest.mock import patch

            sf_mod = importlib.import_module("Ankimon.functions.sprite_functions")
            bg_mod = importlib.import_module("Ankimon.background_ops")
            with tempfile.TemporaryDirectory() as tmp_cache:
                sp_root = Path(tmp_cache) / "sprites"
                (sp_root / "front_default").mkdir(parents=True)
                orig_folder = sf_mod.pkmnimgfolder
                orig_buildinfo = sys.modules.get("anki.buildinfo")
                orig_run_query = bg_mod.run_query
                orig_dl = su_mod.download_mariomon_sprites
                orig_active = su_mod._mariomon_download_active
                aqt_mod = sys.modules["aqt"]
                orig_mw = getattr(aqt_mod, "mw", None)
                sf_mod.pkmnimgfolder = str(sp_root)
                sf_mod._clear_sprite_cache()
                try:
                    # Warm a miss in _PATH_VALIDITY_CACHE for 20001.png before download
                    miss = sf_mod.get_sprite_path("front", "png", 20001, False, "M")
                    assert miss.endswith("substitute.png"), miss

                    def _fake_dl():
                        target = sp_root / "front_default" / "20001.png"
                        target.write_bytes(b"new-sprite")
                        return (1, 0)

                    observed_on_complete = []
                    sys.modules["anki.buildinfo"] = types.SimpleNamespace(version="24.11")
                    aqt_mod.mw = types.SimpleNamespace(col=object())
                    su_mod._mariomon_download_active = False
                    su_mod.download_mariomon_sprites = _fake_dl
                    bg_mod.run_query = lambda fn, done, fail: done(fn())

                    def _on_complete(dl_count, fail_count):
                        observed_on_complete.append(
                            (
                                dl_count,
                                fail_count,
                                sf_mod.get_sprite_path("front", "png", 20001, False, "M"),
                            )
                        )

                    with patch.dict(os.environ, {}, clear=False):
                        os.environ.pop("ANKIMON_SKIP_MARIOMON_DOWNLOAD", None)
                        started = su_mod.start_mariomon_sprite_download(
                            on_complete=_on_complete
                        )
                    assert started is True
                    assert len(observed_on_complete) == 1
                    assert observed_on_complete[0][0:2] == (1, 0)
                    assert observed_on_complete[0][2].endswith("/front_default/20001.png"), (
                        observed_on_complete[0]
                    )
                finally:
                    sf_mod._clear_sprite_cache()
                    sf_mod.pkmnimgfolder = orig_folder
                    su_mod.download_mariomon_sprites = orig_dl
                    su_mod._mariomon_download_active = orig_active
                    bg_mod.run_query = orig_run_query
                    aqt_mod.mw = orig_mw
                    if orig_buildinfo is None:
                        sys.modules.pop("anki.buildinfo", None)
                    else:
                        sys.modules["anki.buildinfo"] = orig_buildinfo

        _test_mariomon_cache_invalidation()

        # 12. Mariomon adaptations: move_category_path (case-safe), HUD badge, SFX path check, shop.js
        gui_fn_mod = importlib.import_module("Ankimon.functions.gui_functions")
        cat_vanilla = gui_fn_mod.move_category_path("Physical", mariomon=False)
        cat_mario = gui_fn_mod.move_category_path("Physical", mariomon=True)
        assert cat_vanilla.name == "physical_move.png" and cat_vanilla.is_file()
        assert cat_mario.name == "physical_move.png" and cat_mario.is_file()

        cgf_mod = importlib.import_module("Ankimon.functions.create_gui_functions")
        hud_settings = MagicMock(
            compute_special_variable=lambda k: 0,
            get=lambda k, d=None: {
                "gui.hud_owned_indicator": True,
                "gui.hud_status_badge": True,
                "gui.review_hp_bar_thickness": 2,
                "gui.show_mainpkmn_in_reviewer": 1,
            }.get(k, 1 if d is None else d),
        )
        html_mario = cgf_mod.create_status_html(
            "par",
            hud_settings,
            is_pokemon_owned=True,
            addon_package="ankimon",
            plain_text=False,
            is_mariomon=True,
        )
        html_pkmn = cgf_mod.create_status_html(
            "par",
            hud_settings,
            is_pokemon_owned=True,
            addon_package="ankimon",
            plain_text=False,
            is_mariomon=False,
        )
        assert "plumber-cap.png" in html_mario
        assert "pokeball.png" in html_pkmn
        assert (ANKIMON_DIR / "web" / "images" / "plumber-cap.png").is_file()

        # play_effect_sound(..., mariomon=True) selects vanilla file when sounds/mariomon/ absent, themed when present
        sfx_settings = MagicMock(get=lambda k, d=None: True if k == "audio.sound_effects" else 0.5)
        with tempfile.TemporaryDirectory() as sfx_tmp:
            vanilla_snd = Path(sfx_tmp) / "HurtNormal.mp3"
            vanilla_snd.write_bytes(b"vanilla")
            played_srcs = []
            fake_player = MagicMock(setSource=lambda u: played_srcs.append(str(u)))
            orig_hurt = utils_mod.hurt_normal_sound_path
            orig_have_audio = utils_mod._HAVE_AUDIO
            orig_get_player = utils_mod._get_media_player
            orig_audio_out = utils_mod.audio_output
            qt_core = sys.modules["PyQt6.QtCore"]
            orig_qurl = getattr(qt_core, "QUrl", None)
            qt_core.QUrl = types.SimpleNamespace(fromLocalFile=lambda p: p)
            utils_mod.hurt_normal_sound_path = vanilla_snd
            utils_mod._HAVE_AUDIO = True
            utils_mod._get_media_player = lambda: fake_player
            utils_mod.audio_output = MagicMock()
            try:
                utils_mod.play_effect_sound(sfx_settings, "HurtNormal", mariomon=True)
                assert played_srcs[-1] == str(vanilla_snd)
                mario_dir = Path(sfx_tmp) / "mariomon"
                mario_dir.mkdir()
                mario_snd = mario_dir / "HurtNormal.mp3"
                mario_snd.write_bytes(b"mario")
                utils_mod.play_effect_sound(sfx_settings, "HurtNormal", mariomon=True)
                assert played_srcs[-1] == str(mario_snd)
            finally:
                utils_mod.hurt_normal_sound_path = orig_hurt
                utils_mod._HAVE_AUDIO = orig_have_audio
                utils_mod._get_media_player = orig_get_player
                utils_mod.audio_output = orig_audio_out
                qt_core.QUrl = orig_qurl

        shop_js = (ANKIMON_DIR / "ankimon_items_web" / "shop.js").read_text("utf-8")
        assert "Throw at Wild Mariomon" in shop_js

        # 13. CodeRabbit PR #1105 follow-ups: overview_team OverflowError + Disguise multi-hit & maxhp snapshot
        _install_web_shell_stubs()
        ot_mod = importlib.import_module("Ankimon.gui_classes.overview_team")
        sf_mod = importlib.import_module("Ankimon.functions.sprite_functions")
        orig_ot_logger = sf_mod.services.logger
        sf_mod.services.logger = MagicMock()
        try:
            card_html_sprite = ot_mod._build_card_html(
                {"name": "Ditto", "id": float("inf"), "level": 5, "current_hp": 10, "type": ["Normal"]},
                "team",
            )
            assert "Ditto" in card_html_sprite
        finally:
            sf_mod.services.logger = orig_ot_logger

        for mod_name in list(sys.modules):
            if mod_name == "Ankimon.poke_engine" or mod_name.startswith(
                "Ankimon.poke_engine."
            ) or mod_name == "Ankimon.functions.ankimon_hooks_to_poke_engine":
                sys.modules.pop(mod_name, None)

        hooks_mod = importlib.import_module("Ankimon.functions.ankimon_hooks_to_poke_engine")
        from Ankimon.poke_engine import constants as pe_const
        from Ankimon.poke_engine.find_state_instructions import get_state_instructions_from_move
        from Ankimon.poke_engine.objects import Pokemon as PE_Pokemon, Side as PE_Side, StateMutator, TransposeInstruction

        # Multi-hit move (dualwingbeat) removes hit 1 on Disguise and deals chip + hit 2
        mh_atk = PE_Pokemon("pidgeot", 50, ["normal", "flying"], 150, 150, "keeneye", None, 100, 80, 70, 70, 100, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "dualwingbeat"}])
        mh_uproot = PE_Pokemon("uproot", 50, ["grass", "dark"], 160, 160, "disguise", None, 90, 90, 80, 90, 80, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        mh_plain = PE_Pokemon("uproot", 50, ["grass", "dark"], 160, 160, "runaway", None, 90, 90, 80, 90, 80, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        st_mh = hooks_mod._AnkimonEngineState(
            hooks_mod.reset_side(mh_atk),
            hooks_mod.reset_side(mh_uproot),
            None,
            None,
            False,
        )
        st_plain = hooks_mod._AnkimonEngineState(
            hooks_mod.reset_side(mh_atk),
            hooks_mod.reset_side(mh_plain),
            None,
            None,
            False,
        )
        dual_move = {
            pe_const.ID: "dualwingbeat",
            pe_const.NAME: "Dual Wingbeat",
            pe_const.TYPE: "flying",
            pe_const.CATEGORY: pe_const.PHYSICAL,
            pe_const.BASE_POWER: 40,
            pe_const.ACCURACY: 90,
            pe_const.PP: 10,
            pe_const.PRIORITY: 0,
            pe_const.FLAGS: {"contact": 1, "protect": 1, "mirror": 1},
            pe_const.SECONDARY: None,
            pe_const.TARGET: "normal",
            "multihit": 2,
        }
        plain_outcomes = get_state_instructions_from_move(
            StateMutator(st_plain),
            dual_move,
            {"id": "tackle", "category": "physical"},
            pe_const.USER,
            pe_const.OPPONENT,
            True,
            TransposeInstruction(1.0, [], False),
        )
        plain_dmgs = [
            instr[2]
            for o in plain_outcomes
            for instr in o.instructions
            if instr[0] == pe_const.MUTATOR_DAMAGE and instr[1] == pe_const.OPPONENT
        ]
        mh_outcomes = get_state_instructions_from_move(
            StateMutator(st_mh),
            dual_move,
            {"id": "tackle", "category": "physical"},
            pe_const.USER,
            pe_const.OPPONENT,
            True,
            TransposeInstruction(1.0, [], False),
        )
        mh_busted = [o for o in mh_outcomes if "disguise_busted" in str(o.instructions)]
        assert mh_busted, mh_outcomes
        chip_only = max(1, mh_uproot.maxhp // 8)
        busted_dmgs = sorted({
            instr[2]
            for o in mh_busted
            for instr in o.instructions
            if instr[0] == pe_const.MUTATOR_DAMAGE and instr[1] == pe_const.OPPONENT
        })
        expected_busted = sorted({chip_only + max(1, int(d / 2)) for d in plain_dmgs})
        assert busted_dmgs == expected_busted, (busted_dmgs, expected_busted)
        assert all(d > chip_only for d in busted_dmgs) and max(busted_dmgs) < max(plain_dmgs)

        # Rest prefix heals defender to full before reversal; def_hp snapshot caps follow-up damage against healed HP
        rest_uproot = PE_Pokemon("uproot", 50, ["grass", "dark"], 80, 160, "disguise", None, 90, 90, 80, 90, 80, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        strong_atk = PE_Pokemon("pidgeot", 50, ["normal", "flying"], 150, 150, "keeneye", None, 220, 80, 70, 70, 100, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "dualwingbeat"}])
        st_rest = hooks_mod._AnkimonEngineState(
            hooks_mod.reset_side(strong_atk),
            hooks_mod.reset_side(rest_uproot),
            None,
            None,
            False,
        )
        rest_prefix = TransposeInstruction(
            1.0,
            [(pe_const.MUTATOR_HEAL, pe_const.OPPONENT, 80)],
            False,
        )
        rest_outcomes = get_state_instructions_from_move(
            StateMutator(st_rest),
            dual_move,
            {"id": "tackle", "category": "physical"},
            pe_const.USER,
            pe_const.OPPONENT,
            True,
            rest_prefix,
        )
        rest_dmgs = [
            instr[2]
            for o in rest_outcomes
            for instr in o.instructions[len(rest_prefix.instructions):]
            if instr[0] == pe_const.MUTATOR_DAMAGE and instr[1] == pe_const.OPPONENT
        ]
        # With pre-reversal healed def_hp=160 (vs wounded def_mon.hp=80), chip=20 and total exceeds 80
        assert rest_dmgs and max(rest_dmgs) > 80, rest_dmgs

        # Drain move cap snapshots atk_mon.maxhp before reversal restores original maxhp
        spoiler_atk = PE_Pokemon("spoiler", 50, ["electric"], 65, 130, "powerconstruct", None, 100, 80, 70, 70, 100, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "drainpunch"}])
        drain_uproot = PE_Pokemon("uproot", 50, ["grass", "dark"], 251, 251, "disguise", None, 90, 90, 80, 90, 80, "serious", (0, 0, 0, 0, 0, 0), moves=[{"id": "tackle"}])
        st_drain = hooks_mod._AnkimonEngineState(
            hooks_mod.reset_side(spoiler_atk),
            hooks_mod.reset_side(drain_uproot),
            None,
            None,
            False,
        )
        drain_move = {
            pe_const.ID: "drainpunch",
            pe_const.NAME: "Drain Punch",
            pe_const.TYPE: "fighting",
            pe_const.CATEGORY: pe_const.PHYSICAL,
            pe_const.BASE_POWER: 75,
            pe_const.ACCURACY: 100,
            pe_const.PP: 10,
            pe_const.PRIORITY: 0,
            pe_const.FLAGS: {"contact": 1, "protect": 1, "mirror": 1, "punch": 1, "heal": 1},
            pe_const.SECONDARY: None,
            pe_const.TARGET: "normal",
            pe_const.DRAIN: [1, 2],
        }
        prefix = TransposeInstruction(
            1.0,
            [
                (pe_const.MUTATOR_CHANGE_STATS, pe_const.USER, (184, 100, 80, 70, 70, 100), (130, 100, 80, 70, 70, 100)),
                (pe_const.MUTATOR_HEAL, pe_const.USER, 54),
            ],
            False,
        )
        drain_outcomes = get_state_instructions_from_move(
            StateMutator(st_drain),
            drain_move,
            {"id": "tackle", "category": "physical"},
            pe_const.USER,
            pe_const.OPPONENT,
            True,
            prefix,
        )
        post_heals = [
            instr[2]
            for o in drain_outcomes
            for instr in o.instructions[len(prefix.instructions):]
            if instr[0] == pe_const.MUTATOR_HEAL and instr[1] == pe_const.USER
        ]
        # Disguise chip on 251 maxhp = 31; 50% drain = 15 (not capped to 130 - 119 = 11)
        assert post_heals and post_heals[0] == 15, post_heals

        # 14. Tier 1-3 1:1 Mariomon adaptations
        def _test_real_generation():
            _ensure_mock_ankimon_env()
            sys.modules.pop("Ankimon.pyobj.pokemon_obj", None)
            sys.modules.pop("Ankimon.const", None)
            po_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")
            mario_obj = po_mod.PokemonObject.__new__(po_mod.PokemonObject)
            mario_obj.id = 20001
            assert mario_obj.generation == 200
            pikachu_obj = po_mod.PokemonObject.__new__(po_mod.PokemonObject)
            pikachu_obj.id = 25
            assert pikachu_obj.generation == 1

        _with_clean_modules(_test_real_generation)

        # Wishlist search gates Mariomon 20001..20162 on misc.mariomon
        shop_obj = importlib.import_module("Ankimon.ankimon_items_web.shop_obj")
        search_win_off = types.SimpleNamespace(
            shop_manager=types.SimpleNamespace(
                settings_obj=MagicMock(get=lambda k, d=None: False if k == "misc.mariomon" else d)
            )
        )
        res_off = shop_obj.AnkimonItemsWeb.handle_pokemon_search(search_win_off, "goomba")
        assert all(not (20001 <= r["id"] <= 20162) for r in res_off["results"]), res_off
        search_win_on = types.SimpleNamespace(
            shop_manager=types.SimpleNamespace(
                settings_obj=MagicMock(get=lambda k, d=None: True if k == "misc.mariomon" else d)
            )
        )
        res_on = shop_obj.AnkimonItemsWeb.handle_pokemon_search(search_win_on, "goomba")
        assert any(r["id"] == 20010 for r in res_on["results"]), res_on

        # ankidex.js, team.js, shop.js, profile.js, mobile.js, achievements.html, table_gen_id.html, tips.json, pokedex.html
        ankidex_js_txt = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
        assert "if (shouldShowMariomon())" in ankidex_js_txt
        assert "All Mariomon" in ankidex_js_txt
        assert "No Mariomon found" in ankidex_js_txt

        team_js_txt = (ANKIMON_DIR / "ankimon_profile_web" / "team.js").read_text("utf-8")
        assert "isMariomonId" in team_js_txt
        assert "../addon_sprites/Types/mariomon/" in team_js_txt

        shop_js_txt = (ANKIMON_DIR / "ankimon_items_web" / "shop.js").read_text("utf-8")
        assert "Balls & Caps" in shop_js_txt
        assert "categoryLabelFor" in shop_js_txt
        assert "Evolve which ${_evoNoun}?" in shop_js_txt

        profile_js_txt = (ANKIMON_DIR / "ankimon_profile_web" / "profile.js").read_text("utf-8")
        assert "Favorite Mariomon" in profile_js_txt

        mobile_js_txt = (ANKIMON_DIR / "ankimon_mobile_web" / "mobile.js").read_text("utf-8")
        assert "Caught Mariomon" in mobile_js_txt

        ach_html = (ANKIMON_DIR / "achievements" / "achievements.html").read_text("utf-8")
        assert "mariomonEnabled" in ach_html
        assert "badgeIdInt === 201 || badgeIdInt === 202" in ach_html

        table_html = (ANKIMON_DIR / "addon_files" / "table_gen_id.html").read_text("utf-8")
        assert "Mushroom Kingdom" in table_html and "152 (+10 forms)" in table_html

        tips_txt = (ANKIMON_DIR / "addon_files" / "tips.json").read_text("utf-8")
        assert "Mariomon" in tips_txt

        pokedex_html_txt = (ANKIMON_DIR / "pokedex" / "pokedex.html").read_text("utf-8")
        assert "Pokémon / Mariomon" in pokedex_html_txt

        # Native widgets wording & fixes
        pd_src = (ANKIMON_DIR / "gui_classes" / "pokemon_details.py").read_text("utf-8")
        assert "int(pokemon_id)" not in pd_src
        assert 'Release {_noun}' in pd_src

        iw_src = (ANKIMON_DIR / "pyobj" / "item_window.py").read_text("utf-8")
        assert "Poké Balls / Caps" in iw_src
        assert "Try catching wild Mariomon" in iw_src

        sw_src = (ANKIMON_DIR / "pyobj" / "starter_window.py").read_text("utf-8")
        assert "Choose your Starter Mariomon" in sw_src

        evo_src = (ANKIMON_DIR / "pyobj" / "evolution_window.py").read_text("utf-8")
        assert "Your {_evo_noun} is about to Evolve" in evo_src

        tr_src = (ANKIMON_DIR / "pyobj" / "pokemon_trade.py").read_text("utf-8")
        assert "_placeholder_icon_pixmap" in tr_src

        tw_src = (ANKIMON_DIR / "pyobj" / "ankimon_tracker_window.py").read_text("utf-8")
        assert "Main {'Mariomon'" in tw_src

        pc_src = (ANKIMON_DIR / "pyobj" / "pc_box.py").read_text("utf-8")
        assert "Choose a {noun} to view its stats" in pc_src

        # Tier 4 checks
        tw_win_src = (ANKIMON_DIR / "pyobj" / "test_window.py").read_text("utf-8")
        assert "_enemy_is_mariomon" in tw_win_src
        assert "_current_battle_ui_path" in tw_win_src
        assert "_draw_mariomon_text" in tw_win_src
        assert "shadow_color" in (ANKIMON_DIR / "functions" / "drawing_utils.py").read_text("utf-8")
        assert (
            ANKIMON_DIR / "addon_sprites" / "battle_scenes" / "mariomon_battle_ui.png"
        ).is_file()
        assert (
            ANKIMON_DIR / "addon_sprites" / "battle_scenes" / "mariomon_font.json"
        ).is_file()
        cm_src = (ANKIMON_DIR / "classes" / "choose_move_dialog.py").read_text("utf-8")
        assert "_is_mariomon_move_ui" in cm_src and "_build_mariomon_layout" in cm_src
        rui_src = (ANKIMON_DIR / "reviewer_ui.py").read_text("utf-8")
        assert "You only catch a {noun} once it's fainted!" in rui_src
        assert "Wild {noun} has to be fainted to defeat it!" in rui_src
        disc_mod = importlib.import_module("Ankimon.functions.discord_function")
        fake_dp = disc_mod.DiscordPresence.__new__(disc_mod.DiscordPresence)
        assert fake_dp._format_mon_name(types.SimpleNamespace(name="piranhaplant")) == "Piranha Plant"
        cd_src = (ANKIMON_DIR / "pyobj" / "collection_dialog.py").read_text("utf-8")
        assert "_switch_noun" in cd_src
        settings_js_txt = (ANKIMON_DIR / "ankimon_items_web" / "settings.js").read_text("utf-8")
        assert "Pokémon / Mariomon" in settings_js_txt
        assert "Mariomon" in (ANKIMON_DIR / "ankimon_profile_web" / "team.js").read_text("utf-8")

        # Tier 5 checks
        ef_src = (ANKIMON_DIR / "functions" / "encounter_functions.py").read_text("utf-8")
        assert 'xp_msg.replace("Pokémon", "Mariomon")' in ef_src
        assert 'caught_msg.replace("Pokémon", "Mariomon")' in ef_src
        assert 'picked_msg.replace("Pokémon", "Mariomon")' in cd_src
        sd_src = (ANKIMON_DIR / "functions" / "pokemon_showdown_functions.py").read_text("utf-8")
        assert "[Gen 9] Mariomon Custom Game" in sd_src
        assert "Export All Ankimon to Pokeathlon" in sd_src

        # Review follow-ups: Pokeathlon button opens Pokeathlon directly; HUD label sync; safe type badge fallback
        assert "open_pokeathlon_btn.clicked.connect(open_pokeathlon)" in sd_src
        assert "def open_pokeathlon" in (ANKIMON_DIR / "functions" / "url_functions.py").read_text("utf-8")
        sn_json = json.loads((ANKIMON_DIR / "lang" / "setting_name.json").read_text("utf-8"))
        assert sn_json["gui.hud_owned_indicator"] == "Show Pokéball / Cap Icon"
        assert "'Pokéball / Cap Icon'" in settings_js_txt
        team_js_review = (ANKIMON_DIR / "ankimon_profile_web" / "team.js").read_text("utf-8")
        assert "ankimonTypeBadgeFallback" in team_js_review
        assert "outerHTML" not in team_js_review
        assert "syncWishlistMariomonLabels" in settings_js_txt
        assert "https://play.pokeathlon.com/" in (ANKIMON_DIR / "functions" / "url_functions.py").read_text("utf-8")

        # 15. Pokeathlon export routing: Main / mixed Team / captured Mariomon rules
        def _test_pokeathlon_routing():
            _ensure_mock_ankimon_env()
            opened_urls = []
            qt_gui = sys.modules["PyQt6.QtGui"]
            qt_core = sys.modules["PyQt6.QtCore"]
            orig_qds = getattr(qt_gui, "QDesktopServices", None)
            orig_qurl = getattr(qt_core, "QUrl", None)
            qt_gui.QDesktopServices = types.SimpleNamespace(
                openUrl=lambda u: opened_urls.append(u)
            )
            qt_core.QUrl = lambda u: u
            try:
                sys.modules.pop("Ankimon.functions.url_functions", None)
                uf_mod = importlib.import_module("Ankimon.functions.url_functions")
                srv_mod = importlib.import_module("Ankimon.services")

                class _FakeTeamDB:
                    def __init__(self, team_ids, captured_ids=None):
                        self._rows = {f"ind-{i}": {"id": pid} for i, pid in enumerate(team_ids)}
                        self._captured = [{"id": pid} for pid in (captured_ids if captured_ids is not None else team_ids)]

                    def get_team(self):
                        return [{"individual_id": k} for k in self._rows]

                    def get_pokemon(self, ind_id):
                        return self._rows.get(ind_id)

                    def get_all_pokemon(self):
                        return list(self._captured)

                orig_main = srv_mod.services.main_pokemon
                orig_db = srv_mod.services.db
                try:
                    # 1. Pure Pokemon -> Showdown everywhere
                    srv_mod.services.main_pokemon = types.SimpleNamespace(id=25)
                    srv_mod.services.db = _FakeTeamDB([25, 1, 4, 7, 132, 150])
                    assert uf_mod.is_main_mariomon() is False
                    assert uf_mod.has_mariomon_in_team() is False
                    assert uf_mod.has_any_mariomon_captured() is False
                    before = len(opened_urls)
                    uf_mod.open_team_builder()
                    assert len(opened_urls) == before + 1
                    assert opened_urls[-1] == "https://play.pokemonshowdown.com/teambuilder"

                    # 2. Mixed team (Main=Pokemon, Team has 1 Mariomon) -> Pokeathlon teambuilder, Showdown main
                    srv_mod.services.main_pokemon = types.SimpleNamespace(id=25)
                    srv_mod.services.db = _FakeTeamDB([25, 20010])
                    assert uf_mod.is_main_mariomon() is False
                    assert uf_mod.has_mariomon_in_team() is True
                    assert uf_mod.has_any_mariomon_captured() is True
                    before = len(opened_urls)
                    uf_mod.open_team_builder()
                    assert len(opened_urls) == before + 1
                    assert opened_urls[-1] == "https://play.pokeathlon.com/"

                    # 3. Main=Mariomon (even with Pokemon team) -> Pokeathlon teambuilder & main export
                    srv_mod.services.main_pokemon = types.SimpleNamespace(id=20001)
                    srv_mod.services.db = _FakeTeamDB([25])
                    assert uf_mod.is_main_mariomon() is True
                    before = len(opened_urls)
                    uf_mod.open_team_builder()
                    assert len(opened_urls) == before + 1
                    assert opened_urls[-1] == "https://play.pokeathlon.com/"

                    # 4. Captured-only Mariomon (not on Main or Team) -> Pokepaste/Export All switch, Teambuilder stays Showdown
                    srv_mod.services.main_pokemon = types.SimpleNamespace(id=25)
                    srv_mod.services.db = _FakeTeamDB([25], captured_ids=[25, 20010])
                    assert uf_mod.is_main_mariomon() is False
                    assert uf_mod.has_mariomon_in_team() is False
                    assert uf_mod.has_any_mariomon_captured() is True
                    before = len(opened_urls)
                    uf_mod.open_team_builder()
                    assert len(opened_urls) == before + 1
                    assert opened_urls[-1] == "https://play.pokemonshowdown.com/teambuilder"
                finally:
                    srv_mod.services.main_pokemon = orig_main
                    srv_mod.services.db = orig_db
            finally:
                qt_gui.QDesktopServices = orig_qds
                qt_core.QUrl = orig_qurl

        _with_clean_modules(_test_pokeathlon_routing)

        # 16. CodeRabbit PR #1105 final regressions: profile_data stub p, pokedex Virus forms, EV battle HP preserve
        def _test_final_cr_fixes():
            _ensure_mock_ankimon_env()
            pd_mod = importlib.import_module("Ankimon.ankimon_profile_web.profile_data")
            pd_inst = pd_mod.ProfileData.__new__(pd_mod.ProfileData)
            pd_inst._sprite_url = lambda p: f"front_default/{p['id']}.png"
            stub = pd_inst._row_to_stub((20001, "piranhaplant", 0, "M"))
            assert stub and stub["p"] == 20001 and stub["n"] == "Piranha Plant", stub

            sys.modules.pop("Ankimon.pyobj.pokemon_obj", None)
            po_mod = importlib.import_module("Ankimon.pyobj.pokemon_obj")
            sp = po_mod.PokemonObject(
                name="spoiler",
                id=20151,
                level=50,
                ability="powerconstruct",
                type=["Electric"],
                base_stats={"hp": 70, "atk": 95, "def": 60, "spa": 90, "spd": 60, "spe": 120},
                attacks=["Tackle"],
                ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                iv={"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
                shiny=False,
                gender="M",
                growth_rate="medium",
                captured_date="2026-06-15",
                tier="Normal",
                individual_id="sp-ev-1",
            )
            sp.battle_form_id = 20162
            sp.battle_form_name = "supersonic"
            sp.battle_max_hp = 184
            sp.update_stats(
                id=20151,
                name="spoiler",
                individual_id="sp-ev-1",
                ev={"hp": 4, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                current_hp=164,
            )
            assert sp.battle_form_id == 20162 and sp.hp == 164 and sp.max_hp < 184, (
                sp.battle_form_id,
                sp.hp,
                sp.max_hp,
            )
            # Intrinsic revert & engine format must clamp transient battle-form HP <= intrinsic max_hp
            sp.clear_battle_form()
            assert sp.battle_form_id is None and sp.battle_max_hp is None
            assert sp.hp == sp.max_hp and sp.current_hp == sp.max_hp
            # Defense-in-depth inside to_engine_format even if current_hp was raised above max_hp
            sp.current_hp = 164
            eng = sp.to_engine_format()
            assert eng["hp"] == sp.max_hp and eng["maxhp"] == sp.max_hp
            assert "clear_battle_form()" in (ANKIMON_DIR / "functions" / "encounter_functions.py").read_text("utf-8")

            # Verify AnkiDex searchbar cap icon, Yoshi back-sprite empty state, and Mariomon colors
            ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
            ankidex_css = (ANKIMON_DIR / "ankidex" / "ankidex.css").read_text("utf-8")
            ankidex_html = (ANKIMON_DIR / "ankidex" / "ankidex.html").read_text("utf-8")
            assert "mariomon-cap-icon" in ankidex_js and "mariomon-cap-icon" in ankidex_css
            assert "20037.png" in ankidex_js and 'class="empty-icon"' in ankidex_html
            assert "updateScopeChrome()" in ankidex_js

            dex_all = json.loads((ANKIMON_DIR / "data_files" / "pokedex.json").read_text("utf-8"))
            assert dex_all["yoshi"]["color"] == "Green"
            assert dex_all["blueyoshi"]["color"] == "Blue"
            assert dex_all["yellowyoshi"]["color"] == "Yellow"
            assert dex_all["boo"]["color"] == "White"
            assert dex_all["goomba"]["color"] == "Brown"
            mariomon_colors = {
                v["color"] for v in dex_all.values()
                if 20001 <= (v.get("actual_id") or v.get("species_id") or 0) <= 20162
            }
            assert len(mariomon_colors) >= 8, mariomon_colors

            pnames = json.loads((ANKIMON_DIR / "pokedex" / "pokemon_names.json").read_text("utf-8"))
            assert pnames["20160"] == "Virus (Fever)" and pnames["20161"] == "Virus (Weird)"
            phtml = (ANKIMON_DIR / "pokedex" / "pokedex.html").read_text("utf-8")
            assert "allNumbers.push(20160, 20161)" in phtml

        _with_clean_modules(_test_final_cr_fixes)

        # 17. PokemonTrade Mariomon version isolation, domain-separated password, and catalogue checks
        def _test_mariomon_trade_contract():
            from unittest.mock import patch

            _ensure_mock_ankimon_env()
            class _FakeFont:
                Weight = types.SimpleNamespace(Bold=75)

                def __init__(self, *a, **kw):
                    pass

            pt_mod = importlib.import_module("Ankimon.pyobj.pokemon_trade")
            pt_mod.QFrame = lambda *a, **kw: MagicMock()
            pt_mod.QVBoxLayout = lambda *a, **kw: MagicMock()
            pt_mod.QHBoxLayout = lambda *a, **kw: MagicMock()
            pt_mod.QLabel = lambda *a, **kw: MagicMock()
            pt_mod.QPushButton = lambda *a, **kw: MagicMock()
            pt_mod.QFont = _FakeFont

            class _FakeLineEdit:
                def __init__(self, text=""):
                    self._text = text
                    self.hidden = False

                def text(self):
                    return self._text

                def setText(self, val):
                    self._text = val

                def setReadOnly(self, val):
                    pass

                def setFont(self, font):
                    pass

                def setPlaceholderText(self, text):
                    pass

                def hide(self):
                    self.hidden = True

            pt_mod.QLineEdit = _FakeLineEdit

            class _FakeCheckbox:
                def __init__(self, checked=False):
                    self._checked = checked

                def isChecked(self):
                    return self._checked

            class _FakeWidget:
                def __init__(self):
                    self.hidden = False

                def hide(self):
                    self.hidden = True

            class _FakeWindow:
                def layout(self):
                    return types.SimpleNamespace(addWidget=lambda *a: None)

            def _make_trade(species_id, code1, code2, legacy=False):
                tr = pt_mod.PokemonTrade.__new__(pt_mod.PokemonTrade)
                tr.id = species_id
                tr.name = "piranhaplant" if species_id >= 20001 else "pikachu"
                tr.display_name = tr.name
                tr.individual_id = "ind-1"
                tr.parent_window = None
                tr.logger = MagicMock()
                tr.trade_code_display = _FakeLineEdit(code1)
                tr.trade_code_input = _FakeLineEdit(code2)
                tr.legacy_checkbox = _FakeCheckbox(legacy)
                tr.your_code_label = _FakeWidget()
                tr.copy_button = _FakeWidget()
                tr.their_code_label = _FakeWidget()
                tr.trade_button = _FakeWidget()
                tr.other_password_input = _FakeLineEdit("")
                return tr

            mario_code = "-200,20001,15,0,0,0,0,0,0,0,0,15,15,15,15,15,15,12,33,33,33,33"
            vanilla_code = "-200,25,15,0,0,0,0,0,0,0,0,15,15,15,15,15,15,12,33,33,33,33"
            bulba_code = "-200,1,15,0,0,0,0,0,0,0,0,15,15,15,15,15,15,12,33,33,33,33"
            unknown_code = "-200,999999,15,0,0,0,0,0,0,0,0,15,15,15,15,15,15,12,33,33,33,33"
            legacy_vanilla = "25,15,0,0,0,0,0,0,0,0,15,15,15,15,15,15,33,33,33,33"

            # Vanilla <-> Vanilla preserves TRADE_VERSION "02" and base hash
            t_van = _make_trade(25, vanilla_code, bulba_code)
            with patch.object(pt_mod, "showWarning") as warn_mock:
                t_van.generate_and_show_passwords(_FakeWindow())
                warn_mock.assert_not_called()
            assert t_van._expected_trade_version == pt_mod.PokemonTrade.TRADE_VERSION
            assert t_van._their_password_part.endswith("02")

            # Mariomon <-> Vanilla requires MARIOMON_TRADE_VERSION "M2" and rejects both "02" and spoofed "02"->"M2"
            t_mario = _make_trade(20001, mario_code, vanilla_code)
            t_partner = _make_trade(25, vanilla_code, mario_code)
            with patch.object(pt_mod, "showWarning") as warn_mock:
                t_mario.generate_and_show_passwords(_FakeWindow())
                t_partner.generate_and_show_passwords(_FakeWindow())
                warn_mock.assert_not_called()
            assert t_mario._expected_trade_version == "M2"
            assert t_mario._their_password_part.endswith("M2")

            # Base-client un-namespaced password (suffix "02" or suffix swapped to "M2") must fail
            _base_my, base_their = t_mario._compute_trade_password_parts(
                mario_code,
                vanilla_code,
                pt_mod.parse_to_canonical(mario_code),
                pt_mod.parse_to_canonical(vanilla_code),
                False,
                pt_mod.PokemonTrade.TRADE_VERSION,
            )
            assert base_their.endswith("02")
            spoofed_m2 = base_their[:-2] + "M2"
            assert spoofed_m2 != t_mario._their_password_part

            for bad_pwd in (base_their, spoofed_m2):
                t_mario.other_password_input.setText(bad_pwd)
                with (
                    patch.object(pt_mod, "showWarning") as warn_mock,
                    patch.object(t_mario, "confirm_trade") as confirm_mock,
                ):
                    t_mario.handle_trade_with_password(_FakeWindow())
                    warn_mock.assert_called_once()
                    confirm_mock.assert_not_called()

            # Valid partner M2 password succeeds
            t_mario.other_password_input.setText(t_mario._their_password_part)
            with (
                patch.object(pt_mod, "showWarning") as warn_mock,
                patch.object(t_mario, "confirm_trade") as confirm_mock,
            ):
                t_mario.handle_trade_with_password(_FakeWindow())
                warn_mock.assert_not_called()
                confirm_mock.assert_called_once()

            # Legacy mode or unversioned code with Mariomon is rejected before hiding inputs
            t_leg = _make_trade(20001, mario_code, legacy_vanilla)
            with patch.object(pt_mod, "showWarning") as warn_mock:
                t_leg.generate_and_show_passwords(_FakeWindow())
                warn_mock.assert_called_once()
            assert t_leg.trade_code_input.hidden is False

            # Unknown species ID is rejected before password generation
            t_unk = _make_trade(25, vanilla_code, unknown_code)
            with patch.object(pt_mod, "showWarning") as warn_mock:
                t_unk.generate_and_show_passwords(_FakeWindow())
                warn_mock.assert_called_once()
            assert t_unk.trade_code_input.hidden is False

        _with_clean_modules(_test_mariomon_trade_contract)

    _with_clean_modules(_run)


def test_coderabbit_round2_fixes():
    """Regression coverage for CodeRabbit round-2 findings on PR #1105."""
    import importlib
    from collections import defaultdict
    from unittest.mock import patch

    def _run():
        _ensure_mock_ankimon_env()
        _install_web_shell_stubs(mock_pokemon_obj=False, mock_starter_window=False)

        # 1. Ankidex retained Mariomon chains must not gate completion on mariomonEnabled
        ankidex_js = (ANKIMON_DIR / "ankidex" / "ankidex.js").read_text("utf-8")
        assert "state.mariomonEnabled && (MARIOMON_APEX_IDS" not in ankidex_js
        assert "state.mariomonEnabled && MARIOMON_APEX_IDS" not in ankidex_js
        assert "MARIOMON_TARGET_IDS.has(id)" in ankidex_js

        # 2. Bad Dreams handler only applies to Antasma, leaving Darkrai unchanged
        hooks_mod = importlib.import_module("Ankimon.functions.ankimon_hooks_to_poke_engine")
        hooks_mod._install_mariomon_form_abilities()
        from Ankimon.poke_engine import constants as pe_const
        from Ankimon.poke_engine.objects import Pokemon as PE_Mon, Side as PE_Side, State as PE_State
        from Ankimon.poke_engine.special_effects.abilities.end_of_turn import ability_end_of_turn

        darkrai = PE_Mon("darkrai", 50, ["dark"], 145, 145, "baddreams", None, 90, 90, 135, 90, 125, "serious", (0,) * 6)
        sleep_target = PE_Mon("goomba", 50, ["normal"], 160, 160, "runaway", None, 80, 80, 80, 80, 80, "serious", (0,) * 6, status=pe_const.SLEEP)
        st_dark = PE_State(PE_Side(darkrai, {}, (0, None), defaultdict(int), (0, None)), PE_Side(sleep_target, {}, (0, None), defaultdict(int), (0, None)), None, None, False)
        assert ability_end_of_turn("baddreams", st_dark, pe_const.USER, darkrai, pe_const.OPPONENT, sleep_target) is None
        antasma = PE_Mon("antasma", 50, ["dark"], 150, 150, "baddreams", None, 60, 70, 120, 70, 110, "serious", (0,) * 6)
        st_ant = PE_State(PE_Side(antasma, {}, (0, None), defaultdict(int), (0, None)), PE_Side(sleep_target, {}, (0, None), defaultdict(int), (0, None)), None, None, False)
        assert ability_end_of_turn("baddreams", st_ant, pe_const.USER, antasma, pe_const.OPPONENT, sleep_target) == (pe_const.MUTATOR_DAMAGE, pe_const.OPPONENT, 20)

        # 3. Uproot Disguise multi-hit uses uncapped raw aggregate damage (KO at 100/160 HP)
        from Ankimon.poke_engine.find_state_instructions import get_state_instructions_from_move
        from Ankimon.poke_engine.objects import StateMutator, TransposeInstruction

        bb_atk = PE_Mon("pidgeot", 50, ["normal", "flying"], 150, 150, "beastboost", None, 220, 80, 70, 70, 100, "serious", (0,) * 6, moves=[{"id": "dualwingbeat"}])
        hurt_uproot = PE_Mon("uproot", 50, ["grass", "dark"], 100, 160, "disguise", None, 90, 90, 80, 90, 80, "serious", (0,) * 6, moves=[{"id": "tackle"}])
        st_ko = hooks_mod._AnkimonEngineState(hooks_mod.reset_side(bb_atk), hooks_mod.reset_side(hurt_uproot), None, None, False)
        dual_mv = {
            pe_const.ID: "dualwingbeat",
            pe_const.NAME: "Dual Wingbeat",
            pe_const.TYPE: "flying",
            pe_const.CATEGORY: pe_const.PHYSICAL,
            pe_const.BASE_POWER: 40,
            pe_const.ACCURACY: 100,
            pe_const.PP: 10,
            pe_const.PRIORITY: 0,
            pe_const.FLAGS: {"contact": 1, "protect": 1, "mirror": 1},
            pe_const.SECONDARY: None,
            pe_const.TARGET: "normal",
            "multihit": 2,
        }
        ko_outcomes = get_state_instructions_from_move(
            StateMutator(st_ko),
            dual_mv,
            {"id": "tackle", "category": "physical"},
            pe_const.USER,
            pe_const.OPPONENT,
            True,
            TransposeInstruction(1.0, [], False),
        )
        assert len(ko_outcomes) == 1
        dmg_taken = sum(
            i[2] for i in ko_outcomes[0].instructions
            if i[0] == pe_const.MUTATOR_DAMAGE and i[1] == pe_const.OPPONENT
        )
        assert dmg_taken == 100
        assert (pe_const.MUTATOR_BOOST, pe_const.USER, pe_const.ATTACK, 1) in ko_outcomes[0].instructions
        ko_mut = StateMutator(st_ko)
        ko_mut.apply(ko_outcomes[0].instructions)
        assert st_ko.opponent.active.hp == 0
        ko_mut.reverse(ko_outcomes[0].instructions)

        # 4. EV reset lowering transformed max HP clamps live PokemonObject HP too
        from Ankimon.pyobj.pokemon_obj import PokemonObject

        supersonic = PokemonObject(
            name="Spoiler",
            gender="M",
            level=55,
            id=20161,
            ability="Chaos Emeralds",
            type=["Electric"],
            base_stats={"hp": 70, "atk": 95, "def": 70, "spa": 115, "spd": 80, "spe": 120},
            ev={"hp": 4, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31},
            attacks=["Tackle"],
            base_experience=200,
            current_hp=219,
            growth_rate="medium",
            individual_id="sp-ev-clamp",
            shiny=False,
            captured_date="2026-01-01 00:00:00",
            tier="Normal",
        )
        supersonic.battle_max_hp = 219
        supersonic.hp = supersonic.current_hp = 219
        supersonic.battle_form_id = 20162
        supersonic.battle_form_name = "supersonic"
        eng_ss = PE_Mon("spoiler", 55, ["electric", "flying"], 219, 219, "chaosemeralds", None, 100, 100, 100, 100, 100, "serious", (4, 0, 0, 0, 0, 0), volatile_status={"powerconstruct_transformed"})
        st_ss = hooks_mod._AnkimonEngineState(PE_Side(eng_ss, {}, (0, None), defaultdict(int), (0, None)), PE_Side(sleep_target, {}, (0, None), defaultdict(int), (0, None)), None, None, False)
        st_ss._ankimon_main_individual_id = "sp-ev-clamp"
        st_ss._ankimon_main_stats = dict(supersonic.stats)
        supersonic.update_stats(ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0})
        assert supersonic.current_hp == 219  # EV=4 -> EV=0 kept intrinsic 159 unchanged
        assert hooks_mod.sync_active_pokemon_stats(st_ss, supersonic) is True
        assert supersonic.battle_max_hp == 218
        assert supersonic.current_hp == supersonic.hp == 218

        # 5 & 6. Transformed rest credit stays pending if DB refuses save; healing clears regen clock
        bl_mod = importlib.import_module("Ankimon.battle_loop")
        srv_mod = importlib.import_module("Ankimon.services")
        events_mod = importlib.import_module("Ankimon.events")
        events_mod.events.clear()
        events_mod.events.enable()
        tr_mon = PokemonObject(
            name="Spoiler",
            gender="M",
            level=50,
            id=20161,
            ability="Chaos Emeralds",
            type=["Electric"],
            base_stats={"hp": 70, "atk": 95, "def": 70, "spa": 115, "spd": 80, "spe": 120},
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31},
            attacks=["Tackle"],
            base_experience=200,
            current_hp=100,
            growth_rate="medium",
            individual_id="sp-rest-pending",
            shiny=False,
            captured_date="2026-01-01 00:00:00",
            tier="Normal",
        )
        tr_mon.battle_max_hp = 200
        tr_mon.hp = tr_mon.current_hp = 100
        tr_mon._battle_hp_regen_at = 1000.0
        refusing_db = MagicMock()
        refusing_db.update_pokemon_current_hp.return_value = False
        srv_mod.services.db = refusing_db
        bl_mod._last_rest_credit = None
        try:
            with (
                patch.object(bl_mod, "settings_obj", MagicMock(get=lambda k, d=None: True if k == "battle.hp_regeneration" else d)),
                patch.object(bl_mod, "logger", MagicMock()),
                patch.object(bl_mod, "current_timestamp", return_value=5000.0),
                patch.object(bl_mod, "sync_active_pokemon_hp"),
            ):
                bl_mod._credit_rest_to_active(tr_mon, None)
            assert tr_mon.current_hp == 100
            assert tr_mon._battle_hp_regen_at == 1000.0
            assert bl_mod._last_rest_credit is None
            assert not [e for e in events_mod.events.drain() if e.get("type") == "regen"]
        finally:
            events_mod.events.disable()

        # Healing item filling transformed max HP clears _battle_hp_regen_at
        iw_mod = importlib.import_module("Ankimon.pyobj.item_window")
        heal_bag = iw_mod.ItemWindow.__new__(iw_mod.ItemWindow)
        heal_bag.logger = MagicMock()
        heal_bag.settings_obj = MagicMock(get=lambda k, d=None: d)
        heal_bag.main_pokemon = tr_mon
        heal_bag.enemy_pokemon = None
        heal_bag.achievements = {}
        heal_bag._refresh_bag = MagicMock()
        heal_db = MagicMock()
        heal_db.get_main_pokemon.return_value = tr_mon.to_dict()
        heal_db.update_pokemon_current_hp.return_value = True
        heal_db._derived_max_hp.return_value = tr_mon.max_hp
        heal_db.consume_item_and_save_main_pokemon.return_value = True
        srv_mod.services.db = heal_db
        srv_mod.services.reviewer = None
        tr_mon._battle_hp_regen_at = 1000.0
        assert heal_bag.Check_Heal_Item("Spoiler", 0, "full-restore", heal_bag.achievements) is True
        assert tr_mon.current_hp == 200 and tr_mon._battle_hp_regen_at is None

        # 7. Badge reconciliation recovers missed Mariomon badges (201/202) independently of future catches
        bf_mod = importlib.import_module("Ankimon.functions.badges_functions")
        rec_db = MagicMock()
        rec_db.is_migrated.return_value = True
        rec_db.get_caught_ids.return_value = {25, 20150}
        rec_db.get_all_badges.return_value = []
        ach_map = {str(i): False for i in range(1, 69)}
        bf_mod.reconcile_mariomon_badges(ach_map, db=rec_db)
        assert ach_map["201"] is True and ach_map["202"] is True

        # 8. Sprite update up_to_date triggers Mariomon installer when assets are missing
        su_mod = importlib.import_module("Ankimon.pyobj.sprite_updater")
        srv_mod.services.settings = MagicMock(get=lambda k, d=None: True if k == "misc.mariomon" else d)
        with (
            patch.object(su_mod, "has_mariomon_sprites", return_value=False),
            patch.object(su_mod, "start_mariomon_sprite_download", return_value=True) as mock_dl,
        ):
            assert su_mod._maybe_repair_mariomon_sprites_after_update() is True
            mock_dl.assert_called_once()

        # 9. TestWindow scales long Mariomon names ("Horned Ant Trooper") before Lv label
        qt_core = sys.modules["PyQt6.QtCore"]
        orig_qrect = getattr(qt_core, "QRect", None)
        orig_tw = sys.modules.pop("Ankimon.pyobj.test_window", None)
        qt_core.QRect = lambda *a, **kw: MagicMock()
        try:
            tw_mod = importlib.import_module("Ankimon.pyobj.test_window")
            tw = tw_mod.TestWindow.__new__(tw_mod.TestWindow)
            fake_painter = MagicMock()
            fake_painter.font.return_value = MagicMock(pointSize=lambda: 15)
            draw_name, scale, _ = tw._fit_mariomon_hud_name(fake_painter, "Horned Ant Trooper", False, "♂", 138)
            assert scale == 1 and tw._measure_mariomon_text(draw_name, scale=scale) + 2 + tw._measure_mariomon_text("♂", scale=scale) <= 138
            trim_name, trim_scale, _ = tw._fit_mariomon_hud_name(fake_painter, "SuperUltraLongMariomonName12345", False, "♀", 138)
            assert trim_scale == 1 and trim_name.endswith("...")
            assert tw._measure_mariomon_text(trim_name, scale=1) + 2 + tw._measure_mariomon_text("♀", scale=1) <= 138
        finally:
            if orig_qrect is None:
                delattr(qt_core, "QRect")
            else:
                qt_core.QRect = orig_qrect
            sys.modules.pop("Ankimon.pyobj.test_window", None)
            if orig_tw is not None:
                sys.modules["Ankimon.pyobj.test_window"] = orig_tw

    _with_clean_modules(_run)


if __name__ == "__main__":
    for _fn in (
        test_default_flag_and_schema,
        test_data_files_and_moves_integrity,
        test_tiers_consistent_between_encounter_data_and_resources,
        test_name_normalization_and_evolutions,
        test_encounter_toggle_sprites_and_credits,
        test_ankidex_gating_and_config_docs,
        test_poke_engine_hammerthrow_registration,
        test_mariomon_items_functionality_and_battle_scenes,
        test_mariomon_trainer_sprites_and_profile_gating,
        test_mariomon_held_items_and_poke_engine_effects,
        test_mushroom_kingdom_region_boost_and_badges,
        test_mariomon_local_back_and_gif_sprites,
        test_mariomon_metadata_ankidex_and_disable_sync,
        test_mariomon_mid_battle_form_abilities,
        test_web_bag_escape_categorization,
        test_odyssey_capture_cap_bonuses,
        test_mariomon_mid_battle_form_sprite_resolution,
        test_mariomon_missing_sprite_notice_and_settings_data,
        test_mariomon_only_runs_starters_and_settings_guard,
        test_mariomon_signature_abilities_and_rex_wiggler_forms,
        test_mariomon_cries_and_discovery_map_prerequisites,
        test_mariomon_flavor_text_cleanups_and_dex_denominator_gating,
        test_reviewer_hud_mariomon_gen_label_and_web_settings_gen_guard,
        test_play_sound_user_path_and_legacy_pokedex_mariomon,
        test_mariomon_non_english_fallback_and_legacy_achievements_badges,
        test_coderabbit_crown_cap_recruitment_and_tm_pool_gating,
        test_coderabbit_sniffit_evo_moves_and_minion_flavor,
        test_coderabbit_form_ivs_powerconstruct_hp_and_disguise_fly,
        test_coderabbit_ui_starter_ankidex_and_simulator_fixes,
        test_mariomon_type_badges_in_ankidex_and_pc_box,
        test_coderabbit_pr1105_fixes,
        test_coderabbit_round2_fixes,
    ):
        _with_clean_modules(_fn)
    print("ALL MARIOMON INTEGRATION TESTS PASSED")
