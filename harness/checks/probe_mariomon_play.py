"""Tier-1 headless play & invariant probe for Super Mariomon integration."""

import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver

_BATTLE_ONLY_MARIOMON = frozenset(
    {20153, 20154, 20155, 20156, 20157, 20158, 20159, 20162}
)
_WILD_COLOR_MARIOMON = frozenset({20160, 20161})


def main():
    random.seed(42)
    with tempfile.TemporaryDirectory(prefix="ankimon-mariomon-play-") as tmp_dir:
        d = Driver(
            user_path=Path(tmp_dir),
            seed={"main": {"id": 20003, "name": "peteypiranha", "level": 60}},
            settings_overrides={
                "battle.cards_per_round": 1,
                "battle.automatic_battle": 0,
                "audio.sounds": False,
                "audio.sound_effects": False,
                **{f"misc.gen{i}": False for i in range(1, 10)},
                "misc.mariomon": True,
                "misc.active_region": "mushroom_kingdom",
            },
        )
        try:
            _run(d)
        finally:
            try:
                d.services.db.close()
            except Exception:
                pass


def _run(d: Driver):

    from Ankimon import const, resources
    from Ankimon.functions import encounter_data, pokedex_functions

    assert const.MARIOMON_GEN_ID == 200
    assert const.MARIOMON_GEN_ID >= 100
    assert const.all_gen_setting_keys()[-1] == "misc.mariomon"
    assert len(const.all_gen_setting_keys()) == len(const.gen_ids) + 1

    unavail = set(encounter_data.UNAVAILABLE)
    assert _BATTLE_ONLY_MARIOMON.issubset(unavail)
    wild_pool = (
        set(encounter_data.NORMAL)
        | set(encounter_data.BABY)
        | set(encounter_data.LEGENDARY)
        | set(encounter_data.MYTHICAL)
    )
    res_pool = (
        set(resources.POKEMON_TIERS["Normal"])
        | set(resources.POKEMON_TIERS["Baby"])
        | set(resources.POKEMON_TIERS["Legendary"])
        | set(resources.POKEMON_TIERS["Mythical"])
    )
    assert not (_BATTLE_ONLY_MARIOMON & wild_pool)
    assert not (_BATTLE_ONLY_MARIOMON & res_pool)
    assert _WILD_COLOR_MARIOMON.issubset(set(encounter_data.NORMAL))

    for base, expected_target, item_id in (
        (20038, 20040, 30001),
        (20038, 20041, 30002),
        (20038, 20042, 30003),
        (20044, 20045, 30004),
        (20075, 20076, 30001),
        (20109, 20110, 30005),
        (20123, 20124, 30002),
        (20131, 20132, 30003),
    ):
        assert (
            pokedex_functions.check_evolution_by_item(base, item_id) == expected_target
        )

    seen_species = set()
    resolutions = 0
    catches = 0
    defeats = 0
    errors = []

    st0 = d.get_state()
    seen_species.add(st0["enemy"]["id"])

    for _i in range(120):
        evts = d.answer("good")
        st = d.get_state()
        for who in ("main", "enemy"):
            mon = st[who]
            assert 0 <= mon["hp"] <= mon["max_hp"], f"{who} HP out of range: {mon}"
        if st["enemy"]["hp"] == 0:
            fainted_id = st["enemy"]["id"]
            if catches <= defeats:
                res_evts = d.catch()
                expected_type = "catch"
            else:
                res_evts = d.defeat()
                expected_type = "defeat"
            evts += res_evts
            matched = any(
                e.get("type") == expected_type and e.get("id") == fainted_id
                for e in res_evts
            )
            assert matched, (
                f"Expected {expected_type} event for fainted species {fainted_id}, "
                f"got {res_evts}"
            )
            if expected_type == "catch":
                catches += 1
            else:
                defeats += 1
            resolutions += 1
            st = d.get_state()
        seen_species.add(st["enemy"]["id"])
        for e in evts:
            if e.get("type") == "error":
                errors.append(e)
            elif e.get("type") == "encounter" and e.get("id"):
                seen_species.add(e["id"])

    assert not errors, f"Unexpected errors during Mariomon play: {errors}"
    assert resolutions >= 5, f"Too few battle resolutions: {resolutions}"
    assert catches > 0 and defeats > 0, (
        f"Both resolution paths must run: catches={catches}, defeats={defeats}"
    )
    assert all(20001 <= sid <= 20162 for sid in seen_species), seen_species
    assert not (seen_species & _BATTLE_ONLY_MARIOMON), (
        seen_species & _BATTLE_ONLY_MARIOMON
    )
    print(
        f"probe_mariomon_play: OK (120 turns, {resolutions} resolutions "
        f"[{catches} catch, {defeats} defeat], {len(seen_species)} Mariomon species, 0 errors)"
    )


if __name__ == "__main__":
    main()
