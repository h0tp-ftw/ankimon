"""The window about updating Anki, and its reward, on a real database."""

import json
import random
import re
import sqlite3
import subprocess
import sys
import threading
from collections import Counter
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from Ankimon import background_ops, reviewer_notifications, save_sync
from Ankimon.ankidex.ankidex_data import caught_and_seen
from Ankimon.ankimon_pc_web.pc_data import PcData
from Ankimon.events import events
from Ankimon.functions import anki_update, encounter_functions, sprite_functions
from Ankimon.functions.anki_update import (
    REWARD,
    RewardProblem,
    can_run_wanted,
    draw_species,
    installed_version,
    for_page,
    open_reward,
    reward_pool,
    status,
)
from Ankimon.functions.encounter_data import (
    BABY,
    LEGENDARY,
    MYTHICAL,
    NORMAL,
    PARADOX,
    ULTRA,
)
from Ankimon.functions.encounter_functions import check_min_generate_level
from Ankimon.functions.gift_codes import build_pokemon, save_gift, why_not_traded
from Ankimon.functions.mobile_sync import mobile_sync_guard
from Ankimon.functions.pokedex_functions import (
    saved_pokemon_name,
    search_pokedex_by_id,
)
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.settings import Settings
from Ankimon.services import services

ROOT = Path(__file__).resolve().parents[1]
CLAIM = "reward:anki-26.11"
HAD_OLDER = "ankimon.anki_before_26.11"
HISTORY = "SELECT individual_id FROM pokemon_history ORDER BY id"
GIFT = {
    "id": "3f2c9a10",
    "pokemon": {"id": 172, "level": 5, "shiny": False},
    "note": "",
    "from": "Oura",
}

FIRST = "Close Anki, then install the new version over this one. Your cards and Pokémon stay."
OLD_ADDONS = "Some older add-ons may need an update, too."
NO_MENU = "Tools → Upgrade/Downgrade can’t install this version, so use the download."
MENU = "On Windows and Mac, Tools → Check for Updates works, too."


@pytest.fixture
def anki(monkeypatch):
    """Say which version of Anki this is."""

    def install(version):
        buildinfo = ModuleType("anki.buildinfo")
        buildinfo.version = version
        monkeypatch.setitem(sys.modules, "anki", ModuleType("anki"))
        monkeypatch.setitem(sys.modules, "anki.buildinfo", buildinfo)

    return install


@pytest.fixture
def open_save(monkeypatch):
    """Start Ankimon on a save, as a restart or another computer does."""
    opened = []

    def start(path):
        for db in opened:
            db.close()
        db = AnkimonDB(db_path=path)
        opened.append(db)
        monkeypatch.setattr(services, "db", db)
        monkeypatch.setattr(services, "settings", Settings())
        monkeypatch.setattr(encounter_functions, "settings_obj", services.settings)
        return db

    monkeypatch.setattr(services, "main_pokemon", None)
    monkeypatch.setattr(services, "logger", SimpleNamespace(log=lambda *_args: None))
    yield start
    for db in opened:
        db.close()


@pytest.fixture
def meta(monkeypatch):
    """Anki's preferences on a computer that had an older Anki."""
    meta = {HAD_OLDER: True}
    aqt = ModuleType("aqt")
    aqt.mw = SimpleNamespace(pm=SimpleNamespace(meta=meta))
    monkeypatch.setitem(sys.modules, "aqt", aqt)
    return meta


@pytest.fixture
def db(open_save, tmp_path, anki, meta, monkeypatch):
    """A save with an active Eevee, in the Anki that the reward is for."""
    anki("26.11")
    monkeypatch.setattr(anki_update, "can_run_wanted", lambda: True)
    db = open_save(tmp_path / "ankimon.db")
    db.save_main_pokemon(
        {"individual_id": "abc", "name": "eevee", "id": 133, "level": 26}
    )
    return db


def history(db):
    return [row[0] for row in db.execute(HISTORY).fetchall()]


def refusal(function=open_reward, **kwargs):
    with pytest.raises(RewardProblem) as problem:
        function(**kwargs)
    return str(problem.value)


OPENED = "You have already opened this reward."
COMMON = ["Normal", "Baby"]
EEVEE = {
    "name": "Eevee",
    "front": "../user_files/sprites/front_default/133.png",
    "back": "../user_files/sprites/back_default/133.png",
}


@pytest.fixture(autouse=True)
def sprites(monkeypatch):
    """Every sprite is there."""

    def path(side, kind, species, shiny, *_args):
        folder = f"{side}_default/shiny" if shiny else f"{side}_default"
        return str(
            Path(sprite_functions.addon_dir)
            / "user_files"
            / "sprites"
            / folder
            / f"{species}.{kind}"
        )

    monkeypatch.setattr(sprite_functions, "get_sprite_path", path)


# ---------------- The version ----------------
@pytest.mark.parametrize(
    ("text", "version"),
    [
        ("2.1.66", (2, 1, 66)),
        ("23.12.1", (23, 12, 1)),
        ("25.09.5", (25, 9, 5)),
        ("26.05", (26, 5)),
        ("26.11", (26, 11)),
        ("26.11.1", (26, 11, 1)),
        ("26.12b1", (26, 12)),
        ("27.02rc2", (27, 2)),
    ],
)
def test_the_version_of_anki(anki, text, version):
    anki(text)
    assert installed_version() == version


@pytest.mark.parametrize(
    "text",
    ["0.0.0-headless", "0.0.0-test", "", "dev", "26", "v26.11", None, 26.11, (26, 11)],
)
def test_an_unknown_version_has_no_page_and_no_reward(db, anki, text):
    anki(text)
    assert installed_version() is None
    assert status() is None
    assert refusal() == "This reward is for Anki 26.11 or newer."
    assert history(db) == []


def test_without_anki_there_is_no_version(monkeypatch):
    monkeypatch.setitem(sys.modules, "anki", None)
    monkeypatch.setitem(sys.modules, "anki.buildinfo", None)
    assert installed_version() is None


@pytest.mark.parametrize(
    ("version", "point"),
    [
        ("2.1.66", OLD_ADDONS),
        ("24.11", OLD_ADDONS),
        ("25.02.7", OLD_ADDONS),
        ("25.07", NO_MENU),
        ("25.09.5", NO_MENU),
        ("26.04.9", NO_MENU),
        ("26.05", MENU),
        ("26.05.1", MENU),
        ("26.10", MENU),
    ],
)
def test_an_older_anki_is_asked_to_update(db, anki, version, point):
    anki(version)
    assert status() == {
        "installed": version,
        "wanted": "26.11",
        "state": "old",
        "last": False,
        "points": [FIRST, point],
        "partner": EEVEE,
    }
    assert refusal() == "This reward is for Anki 26.11 or newer."
    assert history(db) == [] and db.get_pokemon_count() == 1


# ---------------- The computer ----------------
def mac(version):
    return "darwin", {"mac_ver": lambda: (version, ("", "", ""), "arm64")}, {}


def windows(build, machine="AMD64"):
    # What an old program is told, next to the real version
    version = SimpleNamespace(build=9200, platform_version=(10, 0, build))
    return "win32", {"machine": lambda: machine}, {"version": version}


def linux(libc, machine="x86_64", flatpak=False):
    return "linux", {"machine": lambda: machine}, {"libc": libc, "flatpak": flatpak}


@pytest.mark.parametrize(
    ("computer", "can"),
    [
        (mac("10.13.6"), False),
        (mac("10.15.7"), False),
        (mac("10.16"), True),  # Any macOS since 11, for an old Python
        (mac("11.7.10"), False),
        (mac("12.7"), False),
        (mac("13.0"), True),
        (mac("26.1"), True),
        (mac(""), True),
        (windows(17134), False),
        (windows(17763), True),
        (windows(26100), True),
        (windows(26100, "ARM64"), True),
        (windows(19045, "x86"), False),
        (windows(None), True),
        (linux("glibc 2.31"), False),
        (linux("glibc 2.35"), True),
        (linux("glibc 2.35", "aarch64"), False),
        (linux("glibc 2.39", "aarch64"), True),
        (linux("glibc 2.31", flatpak=True), True),
        (linux("glibc 2.31", "riscv64"), True),
        (linux("musl 1.2"), True),
        (linux(None), True),
        (("freebsd14", {}, {}), True),
    ],
)
def test_only_a_computer_that_is_too_old_for_certain(monkeypatch, computer, can):
    system, functions, facts = computer
    fakes = {
        "sys": SimpleNamespace(
            platform=system, getwindowsversion=lambda: facts["version"]
        ),
        "platform": SimpleNamespace(**functions),
        "os": SimpleNamespace(
            confstr=lambda _name: facts["libc"],
            path=SimpleNamespace(
                exists=lambda path: path == "/.flatpak-info" and facts["flatpak"]
            ),
        ),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(anki_update, name, fake)
    assert can_run_wanted() is can


def test_a_computer_that_is_too_old_is_told_nothing(db, anki, monkeypatch):
    monkeypatch.setattr(anki_update, "can_run_wanted", lambda: False)
    anki("25.09.5")
    assert status() is None
    # If the new one runs after all, its reward is there.
    anki("26.11")
    assert status()["state"] == "ready"
    assert open_reward()


# ---------------- The reward ----------------
@pytest.mark.parametrize("version", ["26.11", "26.11.1", "26.12b1", "27.02"])
def test_the_reward_waits_until_it_is_opened(db, anki, version):
    anki(version)
    assert status() == {
        "installed": version,
        "wanted": "26.11",
        "state": "ready",
        "last": False,
        "points": [],
        "partner": EEVEE,
    }
    json.dumps(status())
    pokemon = open_reward()
    assert db.get_pokemon(pokemon["individual_id"]) == pokemon
    assert pokemon["level"] == 26 and pokemon["id"] in db.get_caught_ids()
    assert status() is None
    folder = "front_default/shiny" if pokemon["shiny"] else "front_default"
    assert for_page(pokemon) == {
        "name": saved_pokemon_name(pokemon),
        "level": 26,
        "shiny": pokemon["shiny"],
        "types": pokemon["type"],
        "sprite": f"../user_files/sprites/{folder}/{pokemon['id']}.png",
    }
    json.dumps(for_page(pokemon))


@pytest.mark.parametrize(
    ("species_id", "internal_name", "expected"),
    [
        (29, "Nidoran-F", "Nidoran♀"),
        (32, "Nidoran-M", "Nidoran♂"),
    ],
)
def test_for_page_uses_display_name_for_nidoran(
    db, species_id, internal_name, expected
):
    pokemon = {
        "id": species_id,
        "name": internal_name,
        "level": 26,
        "shiny": False,
        "type": ["Poison"],
    }
    assert for_page(pokemon)["name"] == expected
    assert saved_pokemon_name(pokemon) == expected


def test_the_active_pokemon_looks_like_the_players_own(db):
    db.save_main_pokemon({**db.get_main_pokemon(), "shiny": True, "nickname": "Buzz"})
    partner = status()["partner"]
    assert partner["name"] == "Buzz"
    assert partner["back"] == "../user_files/sprites/back_default/shiny/133.png"


def test_without_a_sprite_the_page_draws_a_ball(db, monkeypatch):
    def missing(*_args):
        raise OSError("no sprites")

    monkeypatch.setattr(sprite_functions, "get_sprite_path", missing)
    assert status()["partner"] == {"name": "Eevee", "front": "", "back": ""}


def test_it_is_opened_once(db, open_save):
    events.enable()
    try:
        opened = open_reward()
        (event,) = [e for e in events.drain() if e["type"] in ("reward", "gift")]
        assert event["type"] == "reward"
        assert event["individual_id"] == opened["individual_id"]
        assert refusal() == OPENED
        assert "reward" not in [e["type"] for e in events.drain()]
    finally:
        events.disable()
    db = open_save(db.db_path)
    assert refusal() == OPENED and status() is None
    assert db.get_pokemon_count() == 2 and history(db) == [CLAIM]


@pytest.mark.parametrize("how", ["released", "traded"])
def test_a_released_or_traded_one_does_not_come_back(db, open_save, how):
    opened = open_reward()["individual_id"]
    if how == "released":
        PcData()._release(opened)
    else:
        db.replace_pokemon({"individual_id": "new", "name": "mew", "id": 151}, opened)
    db = open_save(db.db_path)
    assert refusal() == OPENED and status() is None
    assert db.get_pokemon(opened) is None
    # The release still has its own row.
    assert history(db) == [CLAIM] + [opened] * (how == "released")


def test_a_claim_that_cannot_be_read_still_counts(db):
    open_reward()
    for damaged in ("", "{", '"nothing"', "{}", '{"reward_pokemon": 7}'):
        db.execute("UPDATE pokemon_history SET data = ?", (damaged,))
        assert status() is None, damaged
        assert refusal() == OPENED


def test_an_older_anki_is_not_promised_it_again(db, anki):
    """Another computer that shares the save, or this one after a downgrade."""
    open_reward()
    anki("25.09.5")
    assert status() is None


def test_two_at_once_get_one(db):
    """Two Ankis can have the same save open."""
    others = [AnkimonDB(db_path=db.db_path) for _ in range(2)]
    start, saved = threading.Barrier(2), []

    def claim(other):
        pokemon = build_pokemon(25, 5, False)
        start.wait()
        saved.append(other.save_reward_pokemon(pokemon, REWARD))
        other.close()

    threads = [threading.Thread(target=claim, args=(other,)) for other in others]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(saved) == [False, True]
    assert history(db) == [CLAIM] and db.get_pokemon_count() == 2
    assert refusal() == OPENED


@pytest.mark.parametrize("step", ["_carry_locks_and_gift", "_carry_rest_clock"])
def test_a_failed_save_leaves_neither_half(db, monkeypatch, step):
    def fail(*_args):
        raise RuntimeError("power cut")

    with monkeypatch.context() as patch:
        patch.setattr(db, step, fail)
        with pytest.raises(RuntimeError):
            open_reward()
    assert history(db) == [] and db.get_pokemon_count() == 1
    db.set_user_data("rate_this", True)  # The next commit must not save a leftover.
    assert history(db) == [] and status()
    open_reward()
    assert history(db) == [CLAIM] and db.get_pokemon_count() == 2


def test_a_crash_before_the_commit_leaves_neither_half(db):
    """Another connection sees nothing until both halves are there."""
    seen = []
    write = db._carry_rest_clock

    def look(cursor, pokemon):
        with sqlite3.connect(db.db_path) as other:
            seen.append(other.execute(HISTORY).fetchall())
        return write(cursor, pokemon)

    db._carry_rest_clock = look
    open_reward()
    assert seen == [[]] and history(db) == [CLAIM]


def test_what_stops_it(db, open_save, tmp_path, anki):
    before = db.identity_token()
    with mobile_sync_guard():
        assert refusal() == (
            "Mobile battles are being resolved. Finish or stop them first."
        )
    other = open_save(tmp_path / "other.db")
    changed = refusal(expected_db_identity=before)
    assert changed == "Your save changed in the meantime. Try again."
    # A new player has none yet, and chooses one before anything else opens.
    assert status() is None
    anki("25.09.5")
    assert status() is None
    anki("26.11")
    now = other.identity_token()
    assert refusal(expected_db_identity=now) == (
        "Choose your first Pokémon. Then open the reward."
    )
    assert history(other) == [] and other.get_pokemon_count() == 0
    other.save_main_pokemon(
        {"individual_id": "abc", "name": "eevee", "id": 133, "level": 5}
    )
    assert open_reward(expected_db_identity=now)["level"] == 5


@pytest.mark.parametrize(
    ("level", "drawn"), [(1, 1), (100, 100), (117, 100), (0, 1), (None, 1), ("26", 26)]
)
def test_it_has_the_level_of_the_active_pokemon(db, level, drawn):
    main = {**db.get_main_pokemon(), "level": level}
    db.execute("UPDATE captured_pokemon SET data = ?", (db._obfuscate(main),))
    assert open_reward()["level"] == drawn


@pytest.mark.parametrize("shiny", [True, False])
def test_it_can_be_shiny(db, monkeypatch, shiny):
    monkeypatch.setattr(anki_update, "shiny_chance", lambda: shiny)
    assert open_reward()["shiny"] is shiny


# ---------------- It is no gift, and no release ----------------
def test_it_is_no_gift(db, open_save):
    save_gift(GIFT)
    opened = open_reward()
    db = open_save(db.db_path)  # Restores the marks of gifts
    record = db.get_pokemon(opened["individual_id"])
    assert record == opened and not {"gift_id", "gift_from"} & record.keys()
    assert why_not_traded(record) == ""
    assert db.count_opened_gifts() == 1
    assert history(db) == ["gift-claim:3f2c9a10", CLAIM]


def test_nothing_takes_the_claim_for_a_pokemon(db, open_save):
    """What reads pokemon_history, after the Pokémon itself was traded away."""
    opened = open_reward()
    db.replace_pokemon(
        {"individual_id": "new", "name": "mew", "id": 151}, opened["individual_id"]
    )
    before = db.get_caught_ids(), db.get_seen_ids()
    db = open_save(db.db_path)  # Reconciles the lists with the history.
    assert (db.get_caught_ids(), db.get_seen_ids()) == before
    caught, _seen = caught_and_seen(db)
    assert caught == {133, 151, opened["id"]}
    ids = db.execute("SELECT json_extract(data, '$.id') FROM pokemon_history")
    assert [row[0] for row in ids.fetchall()] == [None]
    # The old Pokédex window counts the rows.
    source = (ROOT / "src/Ankimon/pokedex/pokedex_obj.py").read_text(encoding="utf-8")
    query = re.search(r'"(SELECT COUNT.* FROM pokemon_history.*)"', source).group(1)
    assert tuple(db.execute(query).fetchone()) == (0, None)
    db.add_to_history({"individual_id": "gone", "id": 19, "pokemon_defeated": 3})
    assert tuple(db.execute(query).fetchone()) == (1, 3)


def test_ankisync_takes_the_claim_along(db, open_save, tmp_path):
    opened = open_reward()
    db.close()
    with sqlite3.connect(db.db_path) as here:
        game = save_sync._read(here)
    assert save_sync._summary(game).caught == 2  # And refuses nothing.
    there = open_save(tmp_path / "there.db")
    there.close()
    with sqlite3.connect(there.db_path) as other:
        save_sync._replace(other, game)
    there = open_save(there.db_path)
    assert refusal() == OPENED
    assert there.get_pokemon(opened["individual_id"]) == opened


# ---------------- Which Pokémon ----------------
def generations(*on):
    for number in range(1, 10):
        services.settings.config[f"misc.gen{number}"] = number in on


@pytest.mark.parametrize("level", [1, 5, 60, 100])
def test_the_pool_is_what_is_wild_at_this_level(db, level):
    generations(*range(1, 10))
    pool = reward_pool(COMMON, level, set())
    # Each once, so that all have the same odds
    assert len(pool) == len(set(pool)) and set(pool) <= {*NORMAL, *BABY}
    least = {
        s: check_min_generate_level(search_pokedex_by_id(s)) for s in (*NORMAL, *BABY)
    }
    assert set(pool) == {s for s, lowest in least.items() if lowest <= level}
    assert {19, 172} <= set(pool)  # Rattata and Pichu
    assert (20 in pool) == (level >= 20)  # Raticate
    assert (26 in pool) == (level == 100)  # Raichu, which needs a stone
    # Starters, legendaries, fossils and forms
    assert not set(pool) & {1, 144, 151, 138, 793} and max(pool) <= 1025


def test_the_pool_follows_the_generations(db):
    assert max(reward_pool(COMMON, 100, set())) <= 905  # The ninth is off for new players.
    generations(2, 9)
    pool = reward_pool(COMMON, 5, set())
    assert pool and all(152 <= s <= 251 or s >= 906 for s in pool)
    generations()
    everything = reward_pool(COMMON, 5, set())
    generations(*range(1, 10))
    assert everything == reward_pool(COMMON, 5, set())


def test_new_species_come_first(db):
    pool = reward_pool(COMMON, 100, set())
    assert reward_pool(COMMON, 100, set(pool[5:])) == pool[:5]
    assert reward_pool(COMMON, 100, set(pool)) == pool  # A complete collection
    assert 1025 not in pool and reward_pool(COMMON, 100, {1025}) == pool
    # A form of a species: Alolan Rattata, and Burmy in another cloak
    assert set(pool) - set(reward_pool(COMMON, 100, {10091, 20001})) == {19, 412}


def test_a_form_that_the_player_has_is_not_new(db):
    """Giratina's Origin Forme is among the legendaries, for those who have Giratina."""
    generations(*range(1, 10))
    needed = {483, 484}  # Dialga and Palkia come before Giratina.

    def giratina(*caught):
        return {487, 10007} & set(reward_pool(["Legendary"], 100, {*needed, *caught}))

    assert giratina() == {487} and giratina(487) == {10007}
    assert giratina(487, 10007) == set()


def test_what_the_player_released_was_caught_too(db, monkeypatch):
    generations(8)
    pool = reward_pool(COMMON, 1, set())
    for species in pool[1:]:
        db.mark_as_caught(species)
    db.execute("UPDATE captured_pokemon SET data = json_set(data, '$.level', 1)")
    assert open_reward()["id"] == pool[0]


def test_the_draw_is_fair(db, monkeypatch):
    pool, seed = reward_pool(COMMON, 1, set())[:10], random.Random(26)
    monkeypatch.setattr(anki_update, "reward_pool", lambda *_args: pool)
    drawn = Counter(draw_species(1, 1, set(), seed) for _ in range(1000))
    assert drawn.keys() == set(pool)
    assert all(60 <= times <= 145 for times in drawn.values())


RARE = {*ULTRA, *PARADOX, *LEGENDARY, *MYTHICAL}


@pytest.fixture
def quick(monkeypatch):
    """Build each pool once, for thousands of draws."""
    pools = {}

    def pool(tiers, level, caught):
        key = (*tiers, level)
        if key not in pools:
            pools[key] = reward_pool(tiers, level, caught)
        return pools[key]

    monkeypatch.setattr(anki_update, "reward_pool", pool)


def rare_share(trainer_level, level=100, times=2000):
    """How many of 100 are rare."""
    seed = random.Random(26)
    drawn = [draw_species(trainer_level, level, set(), seed) for _ in range(times)]
    return 100 * sum(species in RARE for species in drawn) / times


@pytest.mark.parametrize(
    ("trainer_level", "share"), [(1, 1), (10, 10), (30, 30), (50, 50), (99, 50)]
)
def test_a_higher_trainer_level_makes_a_rare_one_likelier(
    db, quick, trainer_level, share
):
    generations(*range(1, 10))
    assert abs(rare_share(trainer_level) - share) < 3.5


def test_a_rare_one_is_as_strong_as_in_the_wild(db, quick):
    generations(*range(1, 10))
    # Ultra Beasts from level 30, legendaries from 50, paradoxes from 55, mythicals from 75
    assert rare_share(50, 29, 300) == 0
    seed = random.Random(26)
    drawn = {draw_species(50, 49, set(), seed) for _ in range(500)} & RARE
    assert drawn and drawn <= set(ULTRA)
    drawn = {draw_species(50, 100, set(), seed) for _ in range(3000)}
    assert all(drawn & set(tier) for tier in (ULTRA, PARADOX, LEGENDARY, MYTHICAL))


def test_without_a_generation_there_are_no_rare_ones_of_it(db, quick):
    generations()  # Then only the common ones are there.
    assert rare_share(50, 100, 300) == 0


@pytest.mark.parametrize(("saved", "used"), [(35, 35), (0, 1), ("12", 12), (None, 1)])
def test_the_trainer_level_of_the_player_counts(db, monkeypatch, saved, used):
    seen = []
    services.settings.config["trainer.level"] = saved
    monkeypatch.setattr(
        anki_update, "draw_species", lambda level, *_args: seen.append(level) or 19
    )
    assert open_reward()["id"] == 19 and seen == [used]


def test_every_species_can_be_drawn(db):
    generations(*range(1, 10))
    for tiers, level in ((COMMON, 1), (COMMON, 100), (list(anki_update.RARE_TIERS), 100)):
        for species in reward_pool(tiers, level, set()):
            pokemon = build_pokemon(species, level, False)
            assert (pokemon["id"], pokemon["level"]) == (species, level)
            assert pokemon["attacks"] and pokemon["type"] and pokemon["ability"]


def test_it_needs_no_anki_and_no_qt(tmp_path):
    code = (
        "import sys\nsys.modules.update(aqt=None, PyQt6=None, anki=None)\n"
        "from harness.bootstrap import bootstrap\nbootstrap(sys.argv[1])\n"
        "from Ankimon.functions.anki_update import status\n"
        "assert status() is None"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr


# ---------------- When Anki starts ----------------
@pytest.fixture
def start(db, anki, meta, monkeypatch):
    """Start Anki, and say what the window showed."""
    meta.clear()
    shown, waits = [], []
    monkeypatch.setattr(
        background_ops,
        "call_when_anki_idle",
        lambda callback, *_args, **_kwargs: waits.append(callback),
    )
    ui = SimpleNamespace(show_anki_update=lambda news: shown.append(news["state"]))
    monkeypatch.setattr(services, "ui", ui)
    monkeypatch.setattr(services, "_start_failed", False, raising=False)

    def run(version, *, finished=True, reviewing=False, failed=False):
        anki(version)
        shown.clear()
        waits.clear()
        monkeypatch.setattr(services, "_anki_update_shown", False, raising=False)
        monkeypatch.setattr(services, "startup_finished", finished, raising=False)
        monkeypatch.setattr(services, "_start_failed", failed, raising=False)
        monkeypatch.setattr(reviewer_notifications, "reviewing", lambda: reviewing)
        anki_update.on_profile_open()
        if waits:
            waits.pop()()
        return list(shown)

    run.meta, run.waits, run.shown = meta, waits, shown
    return run


def test_it_opens_at_every_start_until_the_player_answers(start):
    assert start("25.09.5") == ["old"] == start("25.09.5")
    assert start("26.11") == ["ready"] == start("26.11")
    open_reward()
    assert start("26.11") == []


def test_only_an_update_is_rewarded(start):
    """Not an Anki that was new enough before Ankimon asked."""
    assert start("26.11") == [] == start("26.12") and start.meta == {}
    assert start("25.09.5") == ["old"] and start.meta == {HAD_OLDER: True}
    assert start("26.12") == ["ready"]


def test_an_older_anki_counts_even_if_the_window_stayed_closed(start):
    assert start("25.09.5", reviewing=True) == []
    assert start("26.11") == ["ready"]


def test_it_opens_once_while_anki_runs(start, monkeypatch):
    assert start("25.09.5") == ["old"]
    monkeypatch.setattr(services, "_anki_update_shown", True)  # The window says so.
    start.shown.clear()
    anki_update.on_profile_open()  # Another profile
    assert start.waits == [] and start.shown == []


def test_it_waits_until_ankimon_has_started(start, monkeypatch):
    assert start("25.09.5", finished=False) == [] and len(start.waits) == 1
    monkeypatch.setattr(services, "startup_finished", True)
    start.waits.pop()()
    assert start.shown == ["old"]


def test_it_never_opens_over_a_card_or_after_a_failed_start(start):
    assert start("25.09.5", reviewing=True) == [] and start.waits == []
    assert start("25.09.5", failed=True) == [] and start.waits == []


def test_later_means_in_a_week(start, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr(anki_update, "time", SimpleNamespace(time=lambda: now[0]))
    assert start("25.09.5") == ["old"]
    anki_update.pause()
    assert start("25.09.5") == []
    assert start("26.11") == ["ready"]  # The reward doesn't wait that long.
    now[0] += 7 * 24 * 60 * 60 - 60
    assert start("25.09.5") == []
    now[0] += 120
    assert start("25.09.5") == ["old"]
    # The clock was years ahead back then, or the value is no time.
    for wrong in (now[0] + 10**8, "soon", None):
        start.meta["ankimon.anki_update_paused_until"] = wrong
        assert start("25.09.5") == ["old"]


def test_after_the_second_later_it_never_asks_again(start, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr(anki_update, "time", SimpleNamespace(time=lambda: now[0]))

    def next_week(version="25.09.5"):
        now[0] += 8 * 24 * 60 * 60
        return start(version)

    assert next_week() == ["old"] and not status()["last"]
    anki_update.pause()  # "Done" after the download is no "later".
    assert start("25.09.5") == []
    assert next_week() == ["old"] and not status()["last"]
    anki_update.later()
    anki_update.later()  # A double click
    assert start("25.09.5") == []
    assert next_week() == ["old"] and status()["last"]
    anki_update.later()
    assert next_week() == [] == next_week("26.10")
    # Whoever updates after all still gets the reward.
    assert next_week("26.11") == ["ready"] and not status()["last"]


def test_a_count_that_cannot_be_read_is_none(start):
    for wrong in ("often", None, [], {}):
        start.meta["ankimon.anki_update_laters"] = wrong
        assert start("25.09.5") == ["old"] and not status()["last"]
