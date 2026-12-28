"""
harness/checks/probe_rare_encounter_alerts.py — the Rare Encounter Alert is wired.

Proves the chain Settings → which wild Pokémon count as rare → the alert:
1. Each switch in Settings → HUD & reviewer → Messages → Rare encounter
   customisation gates its own group: tier groups (Legendary/Mythical/Ultra
   Beast/Paradox/Mega/Gigantamax), Regional Form (by exact form id), New
   Encounters (a form outside the collection, by the What Counts as
   Collected? choice) and the Always Catch Wishlist. Shiny Pokémon alert
   with every switch off.
2. The real encounter path (new_pokemon, the same call a review turn makes)
   asks the UI port once per rare encounter: the headless presenter records a
   ``rare_encounter_alert`` dialog event with the groups it matched, and no
   dialog event once the matching switch is off.

Run:  python3 harness/checks/probe_rare_encounter_alerts.py
"""

import os
import sys

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from harness.driver import Driver

MASTER = "gui.pop_up_dialog_message_on_encounter"


def _dialogs(events):
    return [e for e in events if e["type"] == "dialog" and e.get("dialog") == "rare_encounter_alert"]


def _uncollected_id(d):
    """A real species id the fresh save does not have."""
    from Ankimon.utils import load_collected_pokemon_ids

    caught = load_collected_pokemon_ids()
    return next(i for i in range(1, 400) if i not in caught)


def check_switches():
    d = Driver(settings_overrides={MASTER: True})
    from Ankimon.functions.encounter_functions import (
        _ENCOUNTER_ALERT_TIERS,
        is_rare_encounter,
        rare_encounter_reasons,
    )
    from Ankimon.functions.encounter_data import REGIONAL_FORM_REGION

    # Tier groups: on by default, and each switch answers for itself.
    legendary = type("P", (), {"tier": "Legendary", "shiny": False, "id": 150})
    assert rare_encounter_reasons(legendary) == ["Legendary"], rare_encounter_reasons(legendary)
    for key, _tier, _label in _ENCOUNTER_ALERT_TIERS:
        d.set_setting(key, False)
    assert rare_encounter_reasons(legendary) == []
    assert not is_rare_encounter(legendary)
    d.set_setting("gui.encounter_alert_legendary", True)
    assert rare_encounter_reasons(legendary) == ["Legendary"]
    for key, _tier, _label in _ENCOUNTER_ALERT_TIERS:
        d.set_setting(key, True)

    # Every stored tier name alerts under its Settings words (Ultra and Gmax
    # are stored names; Settings calls them Ultra Beast and Gigantamax).
    labels = {tier: label for _key, tier, label in _ENCOUNTER_ALERT_TIERS}
    for tier, label in labels.items():
        wild = type("P", (), {"tier": tier, "shiny": False, "id": 1})
        assert rare_encounter_reasons(wild) == [label], (
            tier,
            rare_encounter_reasons(wild),
        )

    # Overlapping tiers both report (Paradox Legendaries belong to both).
    paradox = type("P", (), {"tier": "Paradox, Legendary", "shiny": False, "id": 1001})
    assert rare_encounter_reasons(paradox) == ["Legendary", "Paradox"]

    # A shiny alone still alerts, with no group of its own.
    shiny = type("P", (), {"tier": "Normal", "shiny": True, "id": 25})
    assert is_rare_encounter(shiny) and rare_encounter_reasons(shiny) == []

    # Regional Form: by exact form id, whatever its tier says. On by default.
    regional_id = next(iter(REGIONAL_FORM_REGION))
    regional = type("P", (), {"tier": "Normal", "shiny": False, "id": regional_id})
    assert rare_encounter_reasons(regional) == ["Regional Form"]
    d.set_setting("gui.encounter_alert_regional", False)
    assert rare_encounter_reasons(regional) == []
    d.set_setting("gui.encounter_alert_regional", True)

    # New Encounters: a form outside the collection.
    new_id = _uncollected_id(d)
    fresh = type("P", (), {"tier": "Normal", "shiny": False, "id": new_id})
    assert rare_encounter_reasons(fresh) == []
    d.set_setting("gui.encounter_alert_new", True)
    assert rare_encounter_reasons(fresh) == ["New Encounter"]
    d.set_setting("gui.encounter_alert_new", False)

    # Always Catch Wishlist: exact form or its species.
    d.set_setting("gui.encounter_alert_wishlist", True)
    d.set_setting("battle.auto_catch_wishlist", [150])
    assert rare_encounter_reasons(legendary) == ["Legendary", "Wishlist"]
    d.set_setting("battle.auto_catch_wishlist", [])
    assert rare_encounter_reasons(legendary) == ["Legendary"]
    d.set_setting("gui.encounter_alert_wishlist", False)

    print("probe_rare_encounter_alerts: switches OK")
    return d


def check_real_encounter_path(d):
    """new_pokemon asks the UI port for exactly the encounters a switch allows."""
    import Ankimon.functions.encounter_functions as ef

    real_generate = ef.generate_random_pokemon

    def pinned(level, tracker, **kw):
        parts = list(real_generate(level, tracker, **kw))
        parts[0], parts[1], parts[14], parts[16] = "mewtwo", 150, "Legendary", False
        return tuple(parts)

    ef.generate_random_pokemon = pinned
    try:
        events = d.encounter()
        dialogs = _dialogs(events)
        assert len(dialogs) == 1, dialogs
        assert dialogs[0].get("pokemon") == "Mewtwo", dialogs[0]
        assert dialogs[0].get("groups") == ["legendary"], dialogs[0]
        assert not [e for e in events if e["type"] == "error"], events

        # Off means off: the same encounter stays quiet.
        d.set_setting("gui.encounter_alert_legendary", False)
        events = d.encounter()
        assert not _dialogs(events), _dialogs(events)

        # The master switch silences the whole alert.
        d.set_setting("gui.encounter_alert_legendary", True)
        d.set_setting(MASTER, False)
        events = d.encounter()
        assert not _dialogs(events), _dialogs(events)
    finally:
        ef.generate_random_pokemon = real_generate
    print("probe_rare_encounter_alerts: encounter path OK")


def check_settings_schema():
    """The Settings page lists exactly the switches the alert reads, and every
    key it lists exists in DEFAULT_CONFIG (a typo would break the page)."""
    from Ankimon.ankimon_items_web import settings_schema
    from Ankimon.functions.encounter_functions import _ENCOUNTER_ALERT_TIERS
    from Ankimon.pyobj.settings import DEFAULT_CONFIG

    chip_groups = {}
    for group in settings_schema.GROUPS:
        for page in group.get("subgroups", []) or [{"settings": group.get("settings", [])}]:
            for setting in page.get("settings", []):
                if isinstance(setting, dict) and "chip_group" in setting:
                    chip_groups[setting["chip_group"]["label"]] = setting["chip_group"]["keys"]

    keys = chip_groups["Rare encounter customisation"]
    # The six tier switches lead, in the alert's own order, followed by the
    # three groups that are not tiers.
    assert [key for key, _label in keys[: len(_ENCOUNTER_ALERT_TIERS)]] == [
        key for key, _tier, _label in _ENCOUNTER_ALERT_TIERS
    ], keys
    assert [key for key, _label in keys[len(_ENCOUNTER_ALERT_TIERS):]] == [
        "gui.encounter_alert_regional",
        "gui.encounter_alert_new",
        "gui.encounter_alert_wishlist",
    ], keys
    for key, label in keys:
        assert isinstance(DEFAULT_CONFIG.get(key), bool), (key, DEFAULT_CONFIG.get(key))

    print("probe_rare_encounter_alerts: schema OK")


def run_probe():
    d = check_switches()
    check_real_encounter_path(d)
    check_settings_schema()
    print("probe_rare_encounter_alerts: OK")


if __name__ == "__main__":
    run_probe()
