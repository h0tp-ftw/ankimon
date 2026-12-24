#!/usr/bin/env python3
"""
Tier 2 Focused Proof Template for PR Review.

Boots genuine Ankimon with real PyQt6 in offscreen mode.
Use this template to author a NEW test proving that a UI/widget or state persistence feature works.
"""

import sys
from pathlib import Path

# Ensure repo root is on sys.path
for candidate in (*Path(__file__).resolve().parents, Path.cwd(), *Path.cwd().parents):
    if (candidate / "harness" / "driver.py").is_file() and (
        candidate / "src" / "Ankimon"
    ).is_dir():
        REPO_ROOT = str(candidate)
        break
else:
    raise RuntimeError(
        "Save this proof inside the Ankimon checkout or run it from the checkout root."
    )
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def _find_widget(parent, cls, **match):
    """Find a visible child matching every supplied text getter."""
    for w in parent.findChildren(cls):
        if not w.isVisible():
            continue
        if all(
            sub.casefold() in str(getattr(w, getter)() or "").casefold()
            for getter, sub in match.items()
        ):
            return w
    return None


def run_proof():
    """Example rename proof; adapt the actual interaction and assertion to the PR."""
    from harness.real_driver import RealDriver
    from harness.fixtures import build_pokemon
    # RealDriver has no seed argument. Boot a throwaway profile, then insert
    # this non-main Pokemon through the existing fixture and database APIs.
    d = RealDriver(
        first_encounter=False,
        settings_overrides={
            "audio.sounds": False,
            "audio.sound_effects": False,
        },
    )
    app = d.env.app
    db = d.services.db
    pokemon = build_pokemon(
        {"species": "Gengar", "level": 50, "nickname": "OriginalNick"}
    )
    iid = pokemon.individual_id
    db.save_pokemon(pokemon.to_dict())
    assert db.get_pokemon(iid)["nickname"] == "OriginalNick"

    from Ankimon.singletons import get_items_window

    # What the page of the Pokémon PC calls when the player renames a Pokémon. To work the
    # page itself, see harness/checks/probe_real_pc.py. For a Qt window, use _find_widget.
    window = get_items_window()
    try:
        answer = window.pc_bridge.rename(iid, "NewNick")
        app.processEvents()
        assert answer["ok"], answer

        updated_pkmn = db.get_pokemon(iid)
        assert updated_pkmn["nickname"] == "NewNick", "Rename must persist in SQLite"
        events = d.drain_events()
        errors = [e for e in events if e.get("type") == "error"]
        assert not errors, f"Unexpected error events fired: {errors}"

        print("✅ Tier 2 sample PASSED: A rename in the PC persisted in SQLite.")
        return True
    finally:
        window.close()
        app.processEvents()


if __name__ == "__main__":
    success = run_proof()
    sys.exit(0 if success else 1)
