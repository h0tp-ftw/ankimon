"""Stored Pokemon pick up a form's corrected ability (#1145).

A Pokemon keeps the ability it was caught with, so when pokedex.json corrected
36 Mega abilities (#1134), every Mega caught before that kept the old one: a
Mega Dragonite stayed on Inner Focus, a Mega Staraptor on Intimidate. The
startup refresh rewrites a stored ability only where the form has exactly one,
and leaves every legitimate choice alone.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.bootstrap import bootstrap


def _refresh(db):
    from Ankimon.functions.pokedex_functions import search_pokedex
    from Ankimon.pyobj.database_manager import SPECIES_ABILITY_REFRESH

    marker = db.execute(
        "SELECT value FROM metadata WHERE key = 'species_ability_refresh'"
    ).fetchone()
    assert marker and marker[0] == SPECIES_ABILITY_REFRESH, marker

    def save(key, name, ability):
        pid = int(search_pokedex(key, "actual_id") or search_pokedex(key, "num"))
        db.save_pokemon(
            {
                "name": name,
                "id": pid,
                "level": 50,
                "ability": ability,
                "individual_id": f"ability-refresh-{key}",
            }
        )

    save("dragonitemega", "dragonitemega", "Inner Focus")  # caught before #1134
    save("staraptormega", "staraptormega", "Intimidate")
    save("heatranmega", "heatranmega", "Flash Fire")
    save("kyogreprimal", "kyogreprimal", "Primordial Sea")  # already right
    save("dragonite", "dragonite", "Multiscale")  # hidden ability: a real choice
    save("pikachu", "pikachu", "Lightning Rod")

    db._refresh_species_abilities()

    def ability(key):
        return db.get_pokemon(f"ability-refresh-{key}")["ability"]

    assert ability("dragonitemega") == "Multiscale", ability("dragonitemega")
    assert ability("staraptormega") == "Contrary", ability("staraptormega")
    assert ability("heatranmega") == "Water Compaction", ability("heatranmega")
    assert ability("kyogreprimal") == "Primordial Sea"
    assert ability("dragonite") == "Multiscale"
    assert ability("pikachu") == "Lightning Rod"

    # A name that does not match its id's form is never guessed at.
    from Ankimon.pyobj.database_manager import required_species_ability

    assert (
        required_species_ability(
            {"name": "Dragonite-Something", "id": 149, "ability": "Inner Focus"}
        )
        is None
    )
    assert (
        required_species_ability(
            {"name": "Dragonite-Mega", "id": 10281, "ability": "Inner Focus"}
        )
        == "Multiscale"
    )
    return 6


def _next_start(db):
    """A save that an earlier version already refreshed gets later corrections too."""
    from Ankimon.pyobj.database_manager import AnkimonDB

    db.save_pokemon(
        {
            "name": "Baxcalibur-Mega",
            "id": 10325,
            "level": 80,
            "ability": "Ice Body",  # no longer its ability since #1552
            "individual_id": "ability-refresh-next-start",
        }
    )
    db.execute("UPDATE metadata SET value = '1' WHERE key = 'species_ability_refresh'")
    db._get_connection().commit()
    reopened = AnkimonDB(db_path=db.db_path)
    try:
        found = reopened.get_pokemon("ability-refresh-next-start")["ability"]
    finally:
        reopened.close()
    assert found == "Thermal Exchange", found
    return 1


def _saved_encounter(driver, db):
    """A wild Mega saved before the update is restored, and so caught, with the fix."""
    from Ankimon.functions import encounter_persistence as persistence

    driver.set_enemy(id=10281, level=40)  # Mega Dragonite
    enemy = driver.services.enemy_pokemon
    enemy.ability = "Inner Focus"
    db.set_user_data(persistence.ENCOUNTER_KEY, persistence.encounter_to_dict(enemy))
    restored = persistence.load_current_encounter(db)
    assert restored and restored["ability"] == "Multiscale", restored
    driver.set_enemy(id=149, level=40)  # Dragonite: two abilities, left alone
    enemy = driver.services.enemy_pokemon
    enemy.ability = "Inner Focus"
    db.set_user_data(persistence.ENCOUNTER_KEY, persistence.encounter_to_dict(enemy))
    assert persistence.load_current_encounter(db)["ability"] == "Inner Focus"
    return 2


def run_probe():
    with tempfile.TemporaryDirectory(prefix="ankimon-ability-refresh-") as profile:
        bootstrap(user_path=profile)
        from harness.driver import Driver

        driver = Driver(user_path=profile, first_encounter=False)
        db = driver.services.db
        try:
            print(f"  refresh: {_refresh(db)} OK")
            print(f"  next start: {_next_start(db)} OK")
            print(f"  saved encounter: {_saved_encounter(driver, db)} OK")
        finally:
            try:
                db.close()
            except Exception:
                pass
    print("probe_species_ability_refresh: OK")
    return True


if __name__ == "__main__":
    run_probe()
