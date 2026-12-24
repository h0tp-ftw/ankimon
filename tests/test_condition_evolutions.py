"""Move-use evolutions (Stantler -> Wyrdeer): counting landed uses and saving them."""

import importlib
import sys
from types import SimpleNamespace

import pytest

from Ankimon.functions import condition_evolutions as ce
from conftest import isolated_modules


@pytest.fixture
def db(tmp_path, monkeypatch):
    with isolated_modules(
        "aqt", extra=("Ankimon.resources", "Ankimon.pyobj.database_manager")
    ):
        sys.modules["aqt"] = None
        module = importlib.import_module("Ankimon.pyobj.database_manager")
        db = module.AnkimonDB(db_path=tmp_path / "stantler.db")
        monkeypatch.setattr(ce.services, "db", db)
        monkeypatch.setattr(ce.services, "main_pokemon", None)
        monkeypatch.setattr(ce, "_unsaved", {})
        for individual_id, count in (("stantler-a", 19), ("stantler-b", 4)):
            db.save_pokemon({
                "individual_id": individual_id,
                "name": "stantler",
                "id": 234,
                "evo_condition": count,
                "xp": 0,
            })
        try:
            yield db
        finally:
            db.close()


def _stantler(individual_id="stantler-a", count=19):
    return SimpleNamespace(id=234, individual_id=individual_id, evo_condition=count)


def _turn(move="psyshieldbash", landed=True):
    """What the engine reports for a turn on which the move was tracked."""
    return {"user_move": move, "user_move_landed": landed}


def _hold_write_lock(db):
    """Another connection holding the write lock, as a mobile reward does."""
    other = type(db)(db_path=db.db_path)
    return other, other.pokemon_reward_transaction("stantler-b")


def test_the_requirement_comes_from_the_pokedex_data():
    assert ce.move_use_evolution(234) == ("psyshieldbash", 20)
    assert ce.tracked_move(234) == "psyshieldbash"
    assert ce.move_use_evolution(25) is None  # Pikachu
    assert ce.tracked_move(25) is None
    assert ce.move_use_evolution(899) is None  # Wyrdeer evolves no further


def test_only_a_landed_use_of_the_evolution_move_counts():
    assert ce.counts_as_use(234, _turn()) == ("psyshieldbash", 20)
    # A miss, a Protect, an immunity, a flinch or a full paralysis.
    assert ce.counts_as_use(234, _turn(landed=False)) is None
    assert ce.counts_as_use(234, {"user_move": "psyshieldbash"}) is None
    assert ce.counts_as_use(234, _turn("tackle")) is None
    # The target was already down, so the engine resolved Splash instead.
    assert ce.counts_as_use(234, _turn("splash")) is None
    assert ce.counts_as_use(25, _turn()) is None
    assert ce.counts_as_use(234, None) is None


def test_due_once_the_count_meets_the_requirement(db):
    assert not ce.move_use_evolution_due(_stantler(count=None))
    assert not ce.move_use_evolution_due(_stantler(count=19))
    assert ce.move_use_evolution_due(_stantler(count=20))


def test_each_landed_use_is_saved_to_that_individual(db):
    stantler = _stantler()

    assert ce.record_move_use(stantler, _turn()) is True  # the 20th
    assert stantler.evo_condition == db.get_pokemon("stantler-a")["evo_condition"] == 20
    assert db.get_pokemon("stantler-b")["evo_condition"] == 4


def test_counting_stops_once_the_evolution_is_due(db):
    stantler = _stantler(count=20)
    with db.pokemon_reward_transaction("stantler-a") as record:
        record["evo_condition"] = 20
    writes = []
    original = db.add_pokemon_evo_condition
    db.add_pokemon_evo_condition = lambda *a, **k: writes.append(a) or original(*a, **k)

    assert ce.record_move_use(stantler, _turn()) is False
    assert writes == []
    assert stantler.evo_condition == db.get_pokemon("stantler-a")["evo_condition"] == 20


def test_misses_other_moves_and_other_species_are_not_counted(db):
    stantler = _stantler()
    pikachu = SimpleNamespace(id=25, individual_id="stantler-b", evo_condition=None)

    assert ce.record_move_use(stantler, _turn(landed=False)) is False
    assert ce.record_move_use(stantler, _turn("tackle")) is False
    assert ce.record_move_use(pikachu, _turn()) is False
    assert stantler.evo_condition == db.get_pokemon("stantler-a")["evo_condition"] == 19
    assert pikachu.evo_condition is None
    assert db.get_pokemon("stantler-b")["evo_condition"] == 4


def test_a_record_without_a_count_starts_at_one(db):
    db.save_pokemon({"individual_id": "legacy", "name": "stantler", "id": 234, "xp": 0})
    legacy = _stantler("legacy", None)

    ce.record_move_use(legacy, _turn())
    assert legacy.evo_condition == db.get_pokemon("legacy")["evo_condition"] == 1


def test_a_busy_save_never_blocks_and_is_saved_by_the_next_turn(db):
    stantler = _stantler(count=18)
    with db.pokemon_reward_transaction("stantler-a") as record:
        record["evo_condition"] = 18
    other, lock = _hold_write_lock(db)
    try:
        with lock:
            assert ce.record_move_use(stantler, _turn()) is False
            # The 20th counts the use still waiting for the database.
            assert ce.record_move_use(stantler, _turn()) is True
            assert ce.shown_count(stantler) == 20
            assert ce.move_use_evolution_due(stantler)
            assert ce.move_use_requirement_text(stantler, _wyrdeer(), "hisui") == ""
            assert ce.recorded_move_uses("stantler-a", 18) == 20
    finally:
        other.close()
    assert (stantler.evo_condition, db.get_pokemon("stantler-a")["evo_condition"]) == (18, 18)

    ce.flush_unsaved_move_uses()
    assert ce._unsaved == {}
    assert db.get_pokemon("stantler-a")["evo_condition"] == 20


def test_a_refused_desktop_use_and_a_mobile_reward_both_count(db):
    stantler = _stantler(count=10)
    with db.pokemon_reward_transaction("stantler-a") as record:
        record["evo_condition"] = 10
    other, lock = _hold_write_lock(db)
    try:
        with lock:
            ce.record_move_use(stantler, _turn())
    finally:
        other.close()
    # A mobile replay commits three uses while the desktop one is unsaved.
    assert ce.add_move_uses(db, "stantler-a", 234, 3) == 13
    ce.record_move_use(stantler, _turn())  # adds the unsaved use too

    assert db.get_pokemon("stantler-a")["evo_condition"] == 15
    assert stantler.evo_condition == 15
    assert ce._unsaved == {}


def test_a_desktop_use_after_mobile_met_the_requirement_offers_it(db):
    stantler = _stantler(count=18)  # The live cache predates the mobile sync.
    assert ce.add_move_uses(db, "stantler-a", 234, 5) == 20  # capped at 20

    assert ce.record_move_use(stantler, _turn()) is True
    assert stantler.evo_condition == db.get_pokemon("stantler-a")["evo_condition"] == 20


def test_mobile_uses_skip_an_evolved_or_missing_companion(db):
    with db.pokemon_reward_transaction("stantler-b") as record:
        record["id"] = 899  # Evolved into Wyrdeer after the replay was simulated.
        record.pop("evo_condition")

    assert ce.add_move_uses(db, "stantler-b", 234, 3) is None
    assert ce.add_move_uses(db, "missing", 234, 3) is None
    assert ce.add_move_uses(db, "stantler-a", 25, 3) is None  # Pikachu: no such evolution
    assert "evo_condition" not in db.get_pokemon("stantler-b")
    assert db.get_pokemon("stantler-a")["evo_condition"] == 19


def test_mobile_uses_roll_back_with_their_battle(db):
    conn = db._get_connection()
    with pytest.raises(RuntimeError):
        with conn:
            assert ce.add_move_uses(db, "stantler-a", 234, 1) == 20
            raise RuntimeError("the reward transaction failed")
    assert db.get_pokemon("stantler-a")["evo_condition"] == 19


def test_unsaved_uses_belong_to_their_save_file(db, tmp_path):
    stantler = _stantler(count=10)
    other, lock = _hold_write_lock(db)
    try:
        with lock:
            ce.record_move_use(stantler, _turn())
    finally:
        other.close()
    assert ce.shown_count(stantler) == 11

    module = type(db)
    elsewhere = module(db_path=tmp_path / "other-profile.db")
    try:
        ce.services.db = elsewhere
        assert ce.shown_count(stantler) == 10
        ce.flush_unsaved_move_uses()  # never written into another profile
        assert elsewhere.get_pokemon("stantler-a") is None
    finally:
        ce.services.db = db
        elsewhere.close()
    assert ce.shown_count(stantler) == 11


def test_the_database_counter_never_goes_backwards(db):
    add = db.add_pokemon_evo_condition
    assert add("stantler-a", 234, 3, limit=20) == 20
    assert add("stantler-b", 234, 2) == 6
    assert add("missing", 234, 1) is None
    assert add("stantler-b", 25, 1) is None  # another species
    with db.pokemon_reward_transaction("stantler-b") as record:
        record["evo_condition"] = 25  # a legacy over-count
    assert add("stantler-b", 234, 1, limit=20) == 25

    conn = db._get_connection()
    with conn:
        conn.execute("SELECT 1")
        # Never commits a caller's transaction: refused, so retried later.
        assert add("stantler-a", 234, 1, limit=20) is False


@pytest.mark.parametrize("save", ["save_pokemon", "save_main_pokemon"])
def test_a_stale_whole_record_save_keeps_the_saved_count(db, save):
    stale = db.get_pokemon("stantler-a")
    assert ce.add_move_uses(db, "stantler-a", 234, 1) == 20
    stale["xp"] = 50
    getattr(db, save)(stale)
    saved = db.get_pokemon("stantler-a")
    assert (saved["evo_condition"], saved["xp"]) == (20, 50)

    # A record written before the first use has no count at all.
    fresh = {"individual_id": "fresh", "name": "stantler", "id": 234, "xp": 0}
    db.save_pokemon(dict(fresh))
    assert ce.add_move_uses(db, "fresh", 234, 2) == 2
    getattr(db, save)(dict(fresh, xp=1))
    assert db.get_pokemon("fresh")["evo_condition"] == 2


def test_an_evolution_save_still_clears_the_count(db):
    evolved = db.get_pokemon("stantler-a")
    evolved.update(id=899, name="wyrdeer")
    evolved.pop("evo_condition")
    db.save_pokemon(evolved)
    assert "evo_condition" not in db.get_pokemon("stantler-a")


def test_other_species_saves_are_untouched(db):
    db.save_pokemon({"individual_id": "pika", "name": "pikachu", "id": 25, "evo_condition": 3})
    db.save_pokemon({"individual_id": "pika", "name": "pikachu", "id": 25})
    assert "evo_condition" not in db.get_pokemon("pika")


def test_live_main_shows_a_committed_count_only_for_the_same_save(db, monkeypatch):
    main = _stantler(count=19)
    monkeypatch.setattr(ce.services, "main_pokemon", main)
    identity = db.identity_token()
    ce.add_move_uses(db, "stantler-a", 234, 1)

    ce.refresh_live_move_uses(db, ("other.db", 0), "stantler-a")
    assert main.evo_condition == 19
    ce.refresh_live_move_uses(db, identity, "stantler-b")
    assert main.evo_condition == 19
    ce.refresh_live_move_uses(db, identity, "stantler-a")
    assert main.evo_condition == 20


def _wyrdeer():
    return {"evoMove": "Psyshield Bash", "evoMoveUses": 20, "evoRegion": "Hisui", "prevo": "Stantler"}


def test_the_forgiving_rule_counts_misses_but_never_a_prevented_turn(monkeypatch):
    miss = {"user_move": "psyshieldbash", "user_move_used": True, "user_move_landed": False}
    prevented = {"user_move": "psyshieldbash", "user_move_used": False, "user_move_landed": False}

    assert ce.misses_count() is False  # lore-accurate unless the player opts in
    assert ce.counts_as_use(234, miss) is None
    monkeypatch.setattr(ce.services, "settings", {"evolution.count_missed_move_uses": True})
    assert ce.misses_count() is True
    assert ce.counts_as_use(234, miss) == ("psyshieldbash", 20)
    assert ce.counts_as_use(234, prevented) is None  # flinch, sleep, paralysis...
    assert ce.counts_as_use(234, {"user_move": "tackle", "user_move_used": True}) is None
    # A truthy stand-in is not an opt-in: only a real True switches the rule.
    monkeypatch.setattr(ce.services, "settings", {"evolution.count_missed_move_uses": "yes"})
    assert ce.misses_count() is False


def test_requirement_text_follows_the_rule(monkeypatch):
    stantler = {"individual_id": "x", "evo_condition": 12}
    assert ce.move_use_requirement_text(stantler, _wyrdeer(), "Johto").startswith(
        "Need to land Psyshield Bash 8 more times"
    )
    monkeypatch.setattr(ce.services, "settings", {"evolution.count_missed_move_uses": True})
    assert ce.move_use_requirement_text(stantler, _wyrdeer(), "Johto").startswith(
        "Need to use Psyshield Bash 8 more times"
    )


def test_the_setting_is_registered_off_by_default():
    import json
    from pathlib import Path

    root = Path(ce.__file__).resolve().parents[1]
    names = json.loads((root / "lang" / "setting_name.json").read_text(encoding="utf-8"))
    descriptions = json.loads(
        (root / "lang" / "setting_description.json").read_text(encoding="utf-8")
    )
    key = "evolution.count_missed_move_uses"
    assert '"evolution.count_missed_move_uses": False,' in (
        root / "pyobj" / "settings.py"
    ).read_text(encoding="utf-8")
    assert names[key] in (root / "ankimon_items_web" / "settings_schema.py").read_text(
        encoding="utf-8"
    )
    assert "Legends: Arceus" in descriptions[key] and "misses" in descriptions[key]


def test_requirement_text_names_landed_uses_then_the_region(db):
    assert ce.move_use_requirement_text(
        {"individual_id": "x", "evo_condition": 12}, _wyrdeer(), "Johto"
    ) == "Need to land Psyshield Bash 8 more times to evolve (current: 12/20)"
    assert ce.move_use_requirement_text(
        {"individual_id": "x", "evo_condition": 19}, _wyrdeer(), "Johto"
    ) == "Need to land Psyshield Bash 1 more time to evolve (current: 19/20)"
    assert ce.move_use_requirement_text(
        {"individual_id": "x", "evo_condition": 20}, _wyrdeer(), "Johto"
    ) == "To evolve, set Active region to Hisui in Settings → Wild Pokémon → Encounters"
    assert ce.move_use_requirement_text(
        {"individual_id": "x", "evo_condition": 20}, _wyrdeer(), "hisui"
    ) == ""


def test_the_region_text_leads_to_the_setting(db):
    """Moving or renaming the setting must change the text too (#1405)."""
    import json
    from pathlib import Path

    from Ankimon.ankimon_items_web.settings_schema import GROUPS

    root = Path(ce.__file__).resolve().parents[1]
    names = json.loads((root / "lang" / "setting_name.json").read_text(encoding="utf-8"))
    path = next(
        f"Settings → {group['label']} → {page['label']}"
        for group in GROUPS
        for page in group.get("subgroups", ())
        if names["misc.active_region"] in page["settings"]
    )
    text = ce.move_use_requirement_text(
        {"individual_id": "x", "evo_condition": 20}, _wyrdeer(), None
    )
    assert text == f"To evolve, set Active region to Hisui in {path}"
    # The Settings screen shows its own, shorter labels.
    assert "'misc.active_region': 'Active region'" in (
        root / "ankimon_items_web" / "settings.js"
    ).read_text(encoding="utf-8")


def test_galarian_yamask_must_lose_enough_hp_in_one_battle(db):
    db.save_pokemon(
        {"individual_id": "yamask", "name": "yamaskgalar", "id": 10179, "xp": 0}
    )
    yamask = SimpleNamespace(id=10179, individual_id="yamask", evo_condition=None)
    assert ce.tracked_move(10179) is None
    assert not ce.record_hp_lost(yamask, 48)
    assert not ce.move_use_evolution_due(yamask)
    assert ce.record_hp_lost(yamask, 49)
    assert ce.move_use_evolution_due(yamask)
    assert db.get_pokemon("yamask")["evo_condition"] == 1
    assert not ce.record_hp_lost(yamask, 60)  # already due
    assert not ce.record_hp_lost(_stantler(), 200)


@pytest.mark.parametrize(
    "instructions, lost",
    [
        ([["damage", "user", 20], ["damage", "opponent", 30]], 20),
        # Life Orb, Rough Skin, Iron Barbs and Belly Drum take HP this way.
        ([["damage", "user", 20], ["heal", "user", -13]], 33),
        ([["heal", "opponent", -13]], 0),
        # Healing gives none back, also when Pain Split does it.
        ([["damage", "user", 20], ["heal", "user", 8], ["damage", "user", -8]], 20),
    ],
)
def test_every_way_to_lose_hp_counts(instructions, lost):
    battle_info = {"instructions": instructions}
    assert ce.add_hp_lost(5, 1, battle_info) == 5 + lost
    assert ce.add_hp_lost(5, 0, battle_info) == 0  # it fainted
