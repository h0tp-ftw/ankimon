"""Cloaks, sizes, colors and other forms: how often they appear, and what they become.

Run:  python3 harness/checks/probe_wild_forms.py
"""

import os
import random
import sys
from collections import Counter
from datetime import datetime
from unittest.mock import patch

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from harness.driver import Driver

BURMY, SANDY, TRASH = 412, 20001, 20002


def wild(driver, species, region, rolls=1500):
    """The share of each form when only this species can appear."""
    from Ankimon.functions import encounter_functions as ef

    driver.set_setting("misc.active_region", region)
    count = Counter()
    with (
        patch.object(ef, "get_all_pokemon_in_tier", lambda tier: [species]),
        patch.object(ef, "check_min_generate_level", lambda name: 1),
    ):
        for _ in range(rolls):
            found = ef.generate_random_pokemon(50, driver.services.tracker)
            count[found[1]] += 1
            assert found[14] in (
                "Normal",
                "Mythical",
                "Legendary",
                "Ultra",
                "Mega",
                "Gmax",
                "Paradox",
                "Baby",
            ), found[14]
    return {form: number / rolls for form, number in count.items()}


def check_frequencies(driver):
    def close(shares, wanted):
        assert set(shares) == set(wanted), (shares, wanted)
        for form, share in wanted.items():
            assert abs(shares[form] - share) < 0.06, (shares, wanted)

    for medium, small, large, jumbo in (
        (710, 10027, 10028, 10029),
        (711, 10030, 10031, 10032),
    ):
        close(
            wild(driver, medium, "No Region"),
            {medium: 10 / 22, large: 10 / 22, small: 1 / 22, jumbo: 1 / 22},
        )
    third = 1 / 3
    close(wild(driver, BURMY, "No Region"), {BURMY: third, SANDY: third, TRASH: third})
    close(wild(driver, 413, "No Region"), {413: third, 10004: third, 10005: third})
    for forms in (
        [741, 10123, 10124, 10125],  # Oricorio's styles
        [774, *range(10136, 10143)],  # Minior's shell and cores
        [931, 10260, 10261, 10262],  # Squawkabilly's plumages
        [978, 10258, 10259],  # Tatsugiri's shapes
    ):
        close(
            wild(driver, forms[0], "No Region"),
            {form: 1 / len(forms) for form in forms},
        )
    # Only the Rotom Catalog changes Rotom.
    assert set(wild(driver, 479, "No Region", 200)) == {479}
    for region in ("No Region", "Unova", "Galar", "Alola"):
        close(wild(driver, 550, region), {550: 0.5, 10016: 0.5})
        assert set(wild(driver, 902, region, 100)) == {902}, region
    for region in ("hisui", "Paldea"):
        close(wild(driver, 550, region), {550: third, 10016: third, 10247: third})
        close(wild(driver, 902, region), {902: 0.5, 10248: 0.5})
    driver.set_setting("misc.active_region", "No Region")


def check_boost():
    """The few species with a form in a region don't take its boost for themselves."""
    d = Driver()
    from Ankimon.functions import encounter_functions as ef

    for region, gen in (("paldea", 9), ("hisui", 8)):
        d.set_setting("misc.active_region", region)
        for is_on in (True, False):
            d.set_setting(f"misc.gen{gen}", is_on)
            assert ef._has_regional_wild_form(550, region) == is_on, region
            assert 10247 in ef.get_wild_forms(550, region), region
    # Paldea without Gen 9, which is off by default, has nothing else to boost.
    d.set_setting("misc.gen8", True)
    d.set_setting("misc.active_region", "paldea")
    found = [ef.generate_random_pokemon(30, d.services.tracker)[1] for _ in range(300)]
    assert sum(id_ in (550, 10016, 10247) for id_ in found) < 15, Counter(found)


def check_wishlist():
    """A wishlisted species is caught in every form, and a form only as itself."""
    d = Driver(
        settings_overrides={
            "battle.cards_per_round": 1,
            "battle.automatic_battle": 2,
            "misc.gen9": True,
        },
        seed={"main": {"species": "mewtwo", "level": 90, "moves": ["psychic"]}},
    )
    from Ankimon.functions.battle_item_priority import _xp_opportunity

    services = d.services
    for wishlist, foe, wanted in (
        ([774], 774, "catch"),
        ([774], 10141, "catch"),
        ([BURMY], TRASH, "catch"),
        ([10141], 10141, "catch"),
        ([10141], 10140, "defeat"),
        ([10141], 774, "defeat"),
        ([25], 10141, "defeat"),
        ([], SANDY, "defeat"),
    ):
        case = (wishlist, foe)
        d.set_setting("battle.auto_catch_wishlist", wishlist)
        d.set_enemy(id=foe, level=3)
        enemy = services.enemy_pokemon
        enemy.shiny, enemy.hp = False, 1
        # Lucky Egg is only worth it for a defeat.
        is_defeat = _xp_opportunity(services.main_pokemon, enemy, None)
        assert is_defeat == (wanted == "defeat"), case
        ends = []
        for _ in range(20):
            events = d.answer("good")
            assert not any(e["type"] == "error" for e in events), (case, events)
            ends = [e["type"] for e in events if e["type"] in ("catch", "defeat")]
            if ends:
                break
        assert ends == [wanted], (case, ends)


def check_dusk_lycanroc(driver):
    """Dusk Form is wild in Paldea, in the last hour before night, and only then."""
    from Ankimon.ankidex.ankidex_data import build_encounterable_ids
    from Ankimon.functions import friendship_evolution

    for region, hour, night, appears in (
        ("Paldea", 17, 18, True),
        ("paldea", 19, 20, True),
        ("Paldea", 16, 18, False),
        ("Paldea", 18, 18, False),
        ("Paldea", 17, 20, False),
        ("Alola", 17, 18, False),
        ("No Region", 17, 18, False),
    ):
        case = (region, hour, night)
        driver.set_setting("evolution.night_start_hour", night)
        now = datetime(2026, 1, 1, hour, 30)
        with patch.object(friendship_evolution, "_now_in_configured_tz", lambda: now):
            shares = wild(driver, 745, region, 600)
            in_dex = 10152 in build_encounterable_ids(driver.services.settings)
        assert set(shares) == ({745, 10152} if appears else {745}), (case, shares)
        assert not appears or abs(shares[10152] - 0.5) < 0.1, (case, shares)
        assert in_dex == appears, case
    driver.set_setting("evolution.night_start_hour", 18)
    driver.set_setting("misc.active_region", "No Region")


def check_cloaks(nickname):
    d = Driver(seed={"main": {"id": BURMY, "level": 10, "gender": "F"}})
    main, db = d.services.main_pokemon, d.services.db
    record = db.get_main_pokemon()
    record["nickname"] = main.nickname = nickname
    db.save_pokemon(record)
    for foe, cloak in (
        ("Geodude", SANDY),
        ("Rattata", BURMY),
        ("Magnemite", TRASH),
        ("Gastly", TRASH),
        ("Tentacool", SANDY),  # Water and Poison: Sandy wins.
        ("Pidgey", BURMY),
        ("Sneasel", SANDY),
    ):
        d.set_enemy(species=foe, level=3)
        d.services.enemy_pokemon.hp = 0
        for event in d.defeat():
            assert event["type"] != "error", event
        saved = db.get_main_pokemon()
        assert main.id == saved["id"] == cloak, (foe, main.id, saved["id"])
        assert main.name == saved["name"]
        assert main.nickname == saved["nickname"] == nickname
        assert main.display_name == nickname
        assert cloak in db.get_caught_ids()

    # Catching is not defeating.
    d.set_enemy(species="Rattata", level=3)
    d.services.enemy_pokemon.hp = 0
    d.catch()
    assert main.id == SANDY


def check_evolution():
    for gender, foe, wanted in (
        ("F", "Geodude", 10004),
        ("F", "Magnemite", 10005),
        ("F", "Rattata", 413),
        ("M", "Geodude", 414),
    ):
        d = Driver(seed={"main": {"id": BURMY, "level": 19, "gender": gender}})
        d.set_enemy(species=foe, level=100)
        d.services.enemy_pokemon.hp = 0
        d.services.enemy_pokemon.base_experience = 5000
        offers = [e["evo_id"] for e in d.defeat() if e["type"] == "evolution_offered"]
        assert offers == [wanted], (gender, foe, offers)


def check_moves_and_genders():
    from Ankimon.functions.learnset_retrieval import get_all_pokemon_moves
    from Ankimon.functions.pokemon_functions import pick_random_gender

    rotom = set(get_all_pokemon_moves("rotom", 100))
    for form, move in (
        ("heat", "overheat"),
        ("wash", "hydropump"),
        ("frost", "blizzard"),
        ("fan", "airslash"),
        ("mow", "leafstorm"),
    ):
        assert set(get_all_pokemon_moves("rotom" + form, 100)) == rotom | {move}, form
    for color in ("", "orange", "yellow", "green", "blue", "indigo", "violet"):
        assert pick_random_gender("minior" + color) == "N", color


def check_forms_fight():
    """Every new form has moves and gets through a battle in the engine."""
    d = Driver(settings_overrides={"battle.cards_per_round": 1})
    from Ankimon.functions.encounter_data import FORM_WEIGHTS, FOSSIL_PAIRS
    from Ankimon.functions.rotom import DEVICES

    forms = [form for weights in FORM_WEIGHTS.values() for form in weights]
    for form in (*forms, 696, 698, *FOSSIL_PAIRS, *DEVICES):
        d.set_enemy(id=form, level=30)
        enemy = d.services.enemy_pokemon
        assert enemy.id == form and enemy.attacks, (form, enemy.attacks)
        events = d.answer("good")
        assert any(e["type"] == "battle" for e in events), (form, events)
        assert not any(e["type"] == "error" for e in events), (form, events)


def check_mobile():
    from Ankimon.functions.mobile_sync import _attribute_xp_and_evs_to_companion

    d = Driver(seed={"main": {"id": BURMY, "level": 10}})
    main, db = d.services.main_pokemon, d.services.db
    pay = (main.individual_id, 5, {}, d.services.settings)
    _attribute_xp_and_evs_to_companion(*pay, db=db, xp_share=True)
    assert main.id == BURMY
    _attribute_xp_and_evs_to_companion(*pay, db=db, defeated_id=74)
    assert main.id == db.get_main_pokemon()["id"] == SANDY
    assert SANDY in db.get_caught_ids()


def check_undo():
    """Undo takes back a mobile Resolve All that gave Burmy a new cloak."""
    everything = {*range(1, 1026), *range(10001, 10400)} - {SANDY, TRASH}
    for known in (everything, everything - set(range(100, 140))):
        d = Driver(
            seed={"main": {"id": BURMY, "level": 5, "moves": ["tackle"]}},
            settings_overrides={
                "battle.cards_per_round": 1,
                "battle.automatic_battle": 3,
            },
            first_encounter=False,
        )
        from Ankimon.functions import mobile_sync, mobile_undo

        services, db = d.services, d.services.db
        # Only the new cloak is news to the Ankidex, or a caught species is too.
        db.set_user_data("pokedex_caught", sorted(known))
        db.set_user_data("pokedex_seen", sorted(known))
        db.queue_mobile_battles(
            [
                {"id": 1760000000000 + i, "cid": 7, "ease": 4, "time": 900, "type": 1}
                for i in range(120)
            ]
        )
        before = db.get_main_pokemon()
        random.seed(4)
        result = mobile_sync.resolve_all(
            db,
            services.settings,
            services.tracker,
            services.trainer_card,
            services.main_pokemon,
            logger=services.logger,
        )
        assert result["success"], result
        cloak = db.get_main_pokemon()["id"]
        assert services.main_pokemon.id == cloak
        new = db.get_caught_ids() - known
        assert cloak != BURMY and cloak in new, (cloak, new)
        assert (new == {cloak}) == (known is everything), new
        mobile_undo.undo(db, mobile_undo.latest(db)["id"])
        assert db.get_caught_ids() == db.get_seen_ids() == known
        assert db.get_main_pokemon() == before and services.main_pokemon.id == BURMY


def check_names():
    """Messages use the name that the player knows, never one like "burmysandy"."""
    from Ankimon.functions.mobile_sync import _attribute_xp_and_evs_to_companion

    raw = ("burmysandy", "burmy-sandy", "burmytrash", "rotomwash", "rotom-wash")
    for nickname, shown in ((None, "Burmy"), ("Twiggy", "Twiggy")):
        d = Driver(
            seed={
                "main": {"id": SANDY, "level": 9, "gender": "M"},
                "team": [{"id": 10009, "level": 9, "moves": ["tackle"]}],
            }
        )
        main, db = d.services.main_pokemon, d.services.db
        record = db.get_main_pokemon()
        record["nickname"] = main.nickname = nickname
        db.save_pokemon(record)
        rotom = next(p for p in db.get_all_pokemon() if p["id"] == 10009)
        d.set_setting("trainer.xp_share", rotom["individual_id"])
        d.set_enemy(species="Geodude", level=60)
        d.services.enemy_pokemon.hp = 0
        d.services.enemy_pokemon.base_experience = 900
        d.drain_events()
        events = d.defeat()
        # The mobile page pays its rewards in another way.
        pay = {"individual_id": main.individual_id, "xp_gained": 4000}
        _attribute_xp_and_evs_to_companion(
            pay["individual_id"], pay["xp_gained"], {}, d.services.settings, db=db
        )
        events += d.drain_events()
        said = [str(e["message"]) for e in events if e["type"] == "tooltip"]
        assert not any(name in text.lower() for text in said for name in raw), said
        levels = [text for text in said if "is now level" in text]
        assert len(levels) > 2, said
        assert all(f"Your {shown} is now level" in text for text in levels), levels
        assert any("Rotom learned" in text for text in said), said


def main():
    random.seed(1)
    check_frequencies(Driver(settings_overrides={"misc.gen9": True}))
    check_boost()
    check_dusk_lycanroc(Driver(settings_overrides={"misc.gen9": True}))
    check_wishlist()
    check_cloaks("Burmy")
    check_cloaks("Twiggy")
    check_evolution()
    check_moves_and_genders()
    check_forms_fight()
    check_mobile()
    check_names()
    check_undo()
    print("probe_wild_forms: OK")


if __name__ == "__main__":
    main()
