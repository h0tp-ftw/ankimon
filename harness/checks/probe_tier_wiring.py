"""Wire the Paradox tier through every stored/Pokemon-tier consumer.

A Pokemon's tier lives in its own row (``data.tier``) and is written when it is
caught, so tier membership is not just the two static lists: the collection
filter, the desktop/mobile always-catch checks and the trainer XP lookup all
read that one stored value. This probe pins the pieces that were previously
single-valued:

* Paradox Legendaries are listed in BOTH tier tables (they are Paradox and
  Legendary), and ``get_tier_by_id`` returns both memberships.
* Wild rolls draw Paradox Legendaries from the Legendary pool only: the
  Paradox pool excludes them, so their encounter rarity is a Legendary's.
* Legacy rows (caught before a tier existed, or before a species moved) are
  rewired by the DB migration, without moving unrelated classifications.
* The PC Box filter predicate matches a tier inside a multi-tier field.
"""

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.bootstrap import bootstrap

PARADOX_SPECIES = (984, 995, 1005, 1006)
PARADOX_LEGENDARIES = (1007, 1008, 1009, 1010, 1020, 1021, 1022, 1023)


def _table_membership(resources, encounter_data):
    for pid in PARADOX_LEGENDARIES:
        assert pid in resources.POKEMON_TIERS["Paradox"], pid
        assert pid in resources.POKEMON_TIERS["Legendary"], pid
        assert pid in encounter_data.PARADOX, pid
        assert pid in encounter_data.LEGENDARY, pid
    assert 1009 not in resources.POKEMON_TIERS["Normal"]
    return len(PARADOX_LEGENDARIES)


def _encounter_pools(encounter_functions):
    paradox_pool = encounter_functions.get_all_pokemon_in_tier("Paradox")
    legendary_pool = encounter_functions.get_all_pokemon_in_tier("Legendary")
    # A Paradox roll must not surface a Paradox Legendary; only the Legendary
    # roll can, at the same odds as any other Legendary in that pool.
    for pid in PARADOX_LEGENDARIES:
        assert pid not in paradox_pool, pid
        assert pid in legendary_pool, pid
    for pid in PARADOX_SPECIES:
        assert pid in paradox_pool, pid
    return len(PARADOX_LEGENDARIES)


def _tier_labels(utils):
    # Every Paradox Legendary carries both memberships, Koraidon/Miraidon included.
    for pid in PARADOX_LEGENDARIES:
        assert utils.get_tier_by_id(pid) == "Paradox, Legendary", (
            pid,
            utils.get_tier_by_id(pid),
        )
    assert utils.get_tier_by_id(1007) == "Paradox, Legendary"  # Koraidon
    assert utils.get_tier_by_id(1008) == "Paradox, Legendary"  # Miraidon
    assert utils.get_tier_by_id(984) == "Paradox"
    assert utils.get_tier_by_id(144) == "Legendary"  # Articuno
    # Unrelated overlaps keep their original first-listed tier.
    assert utils.get_tier_by_id(6) == "Starter"  # Charizard
    # Koraidon/Miraidon are not in the Normal pool: their Paradox membership is
    # an addition, not a relocation.
    assert not utils.has_tier(utils.get_tier_by_id(1007), "Normal")

    assert utils.split_tiers("Paradox, Legendary") == ["Paradox", "Legendary"]
    assert utils.has_tier("Paradox, Legendary", "Paradox")
    assert utils.has_tier("Paradox, Legendary", "legendary")
    assert not utils.has_tier("Paradox", "Legendary")
    assert not utils.has_tier(None, "Paradox")
    return 5


def _stored_tier_repair(utils, db):
    def save(pid, tier):
        db.save_pokemon(
            {
                "name": "probe",
                "id": pid,
                "level": 50,
                "tier": tier,
                "individual_id": f"tier-wiring-{pid}",
            }
        )

    # Caught before the Paradox tier existed / as single-tier Legendaries.
    save(984, "Normal")  # Great Tusk
    save(1007, "Legendary")  # Koraidon
    save(1008, "Legendary")  # Miraidon
    save(1009, "Legendary")  # Walking Wake
    save(6, "Normal")  # wild Charizard: not a Paradox membership

    db.execute("DELETE FROM metadata WHERE key = 'tier_wiring'")
    db._normalize_pokemon_tiers()

    assert db.get_pokemon("tier-wiring-984")["tier"] == "Paradox"
    assert db.get_pokemon("tier-wiring-1007")["tier"] == "Paradox, Legendary"
    assert db.get_pokemon("tier-wiring-1008")["tier"] == "Paradox, Legendary"
    assert db.get_pokemon("tier-wiring-1009")["tier"] == "Paradox, Legendary"
    # The migration only repairs Paradox wiring; the pool a Pokemon was caught
    # from must not be rewritten (wild starters are in the Normal pool).
    assert db.get_pokemon("tier-wiring-6")["tier"] == "Normal"

    # Already-correct rows are left byte-identical.
    before = db.get_pokemon("tier-wiring-1009")["tier"]
    db._normalize_pokemon_tiers()
    assert db.get_pokemon("tier-wiring-1009")["tier"] == before
    return 3


def _pc_filter_predicate(utils):
    clause = utils.sql_tier_membership_clause()
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE TABLE captured_pokemon (data TEXT)")
        for tier in ("Paradox", "Paradox, Legendary", "Legendary", "Normal", None):
            conn.execute(
                "INSERT INTO captured_pokemon VALUES (?)",
                (json.dumps({"tier": tier}),),
            )

        def matches(tier):
            query = f"SELECT COUNT(*) FROM captured_pokemon WHERE {clause}"
            return conn.execute(query, (tier,)).fetchone()[0]

        assert matches("Paradox") == 2, matches("Paradox")
        assert matches("Legendary") == 2, matches("Legendary")
        assert matches("Normal") == 1
        assert matches("Mythical") == 0
    finally:
        conn.close()
    return 4


def run_probe():
    with tempfile.TemporaryDirectory(prefix="ankimon-tier-wiring-") as profile:
        bootstrap(user_path=profile)
        from harness.driver import Driver
        from Ankimon import utils, resources
        from Ankimon.functions import encounter_data, encounter_functions

        driver = Driver(user_path=profile, first_encounter=False)
        db = driver.services.db
        try:
            print(f"  tables: {_table_membership(resources, encounter_data)} OK")
            print(f"  pools: {_encounter_pools(encounter_functions)} OK")
            print(f"  labels: {_tier_labels(utils)} OK")
            print(f"  repair: {_stored_tier_repair(utils, db)} OK")
            print(f"  filter: {_pc_filter_predicate(utils)} OK")
        finally:
            # Windows locks the SQLite file while the handle is open, which
            # makes TemporaryDirectory.cleanup() mask the real assertion.
            try:
                db.close()
            except Exception:
                pass
    print("probe_tier_wiring: OK")
    return True


if __name__ == "__main__":
    run_probe()
