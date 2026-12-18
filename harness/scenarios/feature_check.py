"""
harness/scenarios/feature_check.py — validate a FEATURE works as intended (Tier 2).

mega_fuzz proves a feature doesn't *crash*. This proves it does the *right thing*:
drive the real feature the way a user would, then assert the intended OUTCOME (the
DB / game state / event changed exactly as it should) — and that no error fired.

This is the TEMPLATE for "an agent, given guidance, validates a new feature." When
someone adds a menu/button/action and says "it should do Y", you write a check():

    def check_my_feature(d, app, db, pc, pool):
        before = <observe state>
        <drive the feature: open a window, find the widget, click/type, or fire the
         exact callback the menu wires>
        after = <observe state>
        return ("my_feature", after == expected, "before=%s after=%s" % (before, after))

The runner boots ONE real seeded session (real Qt windows offscreen), runs every
check, drains error events after each, and prints PASS/FAIL + a final verdict. Each
check operates on its own box Pokemon so they don't interfere. Add a check to CHECKS
and it joins the suite — so this doubles as a regression gate for existing features.

    source .tier2/env.sh
    python3 harness/scenarios/feature_check.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

SEED = {
    "main": {"species": "Gengar", "level": 50},
    "box": [{"species": s, "level": 10 + i}
            for i, s in enumerate(["Pikachu", "Bulbasaur", "Squirtle", "Eevee", "Snorlax", "Lapras"])],
    "items": {"Pokeball": 25, "Potion": 10},
}


def _find(app, cls, **match):
    """First visible widget of `cls` whose getter() text contains a substring."""
    for w in app.allWidgets():
        if not isinstance(w, cls) or not w.isVisible():
            continue
        for getter, sub in match.items():
            try:
                val = getattr(w, getter)() or ""
            except Exception:
                val = ""
            if sub.lower() in str(val).lower():
                return w
    return None


# --- feature checks (each: drive the real feature, assert the intended outcome) ---

def check_rename(d, app, db, pc, pool):
    """The 'Rename Pokémon' feature (full real GUI drive): open a Pokemon's details,
    type a nickname into the real field, click the real button → DB nickname updates."""
    from PyQt6.QtWidgets import QLineEdit, QPushButton
    from PyQt6.QtTest import QTest
    iid = pool.pop()
    pkmn = db.get_pokemon(iid)
    before = pkmn.get("nickname", "")
    pc.show_pokemon_details(pkmn)
    app.processEvents()
    # Exact placeholder: a substring match ("Nickname") also hits the PC search
    # box ("Search Pokémon (by nickname, name)") and, depending on widget order,
    # typed the nickname into the search filter, emptying the grid for every
    # later check (flaky party failures).
    edit = _find(app, QLineEdit, placeholderText="Enter a new Nickname for your Pokémon")
    btn = _find(app, QPushButton, text="Rename")
    if not edit or not btn:
        return ("rename (full GUI)", False, "could not find the rename field/button in the details window")
    edit.clear()
    QTest.keyClicks(edit, "Sparky")
    btn.click()
    app.processEvents()
    after = (db.get_pokemon(iid) or {}).get("nickname", "")
    search_clean = pc.search_edit.text() == ""
    return ("rename (full GUI)", after == "Sparky" and search_clean,
            "nickname %r -> %r (intended 'Sparky'); search box untouched: %s" % (before, after, search_clean))


def check_make_favorite(d, app, db, pc, pool):
    """The right-click 'Make favorite' context action (its real wired callback):
    toggling flips is_favorite in the DB, and toggling again flips it back."""
    iid = pool.pop()
    start = bool((db.get_pokemon(iid) or {}).get("is_favorite", False))
    pc.toggle_favorite(db.get_pokemon(iid))
    on = bool((db.get_pokemon(iid) or {}).get("is_favorite", False))
    pc.toggle_favorite(db.get_pokemon(iid))
    back = bool((db.get_pokemon(iid) or {}).get("is_favorite", False))
    ok = (on == (not start)) and (back == start)
    return ("make_favorite (context action)", ok,
            "is_favorite %s -> %s -> %s (intended: flip then flip back)" % (start, on, back))


def check_catch_grows_collection(d, app, db, pc, pool):
    """The catch feature (real reviewer catch path): when the wild Pokemon has
    fainted, catching it adds exactly one to the collection."""
    before = db.get_pokemon_count()
    d.services.enemy_pokemon.hp = 0          # catch is only valid on a fainted wild
    d.services.enemy_pokemon.current_hp = 0
    d.catch()
    app.processEvents()
    after = db.get_pokemon_count()
    return ("catch_grows_collection", after == before + 1,
            "collection %d -> %d (intended +1)" % (before, after))


def check_update_channel(d, app, db, pc, pool):
    """The user-selectable auto-update channel (real update dialog): the dropdown
    offers stable/experimental/main and PERSISTS the choice through
    update_manager.get/set_update_channel, and the release-channel poll raises the
    update prompt when a newer release exists on the channel. All monkeypatches are
    restored + the channel reset so the shared session stays clean for other checks."""
    from Ankimon.pyobj import update_manager as um
    import Ankimon.pyobj.update_dialog as ud
    from Ankimon import changelog

    # Only the source pickers touch the network; stub them so the dialog builds
    # offline. The channel row itself is built in __init__, independent of this.
    saved_fetch = {fn: getattr(ud, fn) for fn in ("fetch_releases", "fetch_tags", "fetch_branches", "fetch_open_prs")}
    saved_um_fetch = {fn: getattr(um, fn) for fn in ("fetch_branch_sha", "fetch_commit_date", "fetch_branch_commits")}
    for fn in saved_fetch:
        setattr(ud, fn, lambda *a, **k: [])
    for fn in saved_um_fetch:
        # bind per iteration: a late-bound `fn` would make every stub return []
        setattr(um, fn, (lambda *a, _fn=fn, **k: [] if _fn == "fetch_branch_commits" else None))
    # Preserve the original channel setting to restore after the test
    original_channel = d.services.settings.get("misc.update_channel")
    dlg = None
    try:
        dlg = ud.UpdateDialog()
        app.processEvents()
        combo = dlg.channel_combo
        channels = [combo.itemData(i) for i in range(combo.count())]
        if channels != [um.CHANNEL_STABLE, um.CHANNEL_EXPERIMENTAL, um.CHANNEL_MAIN]:
            return ("update_channel (dropdown + release poll)", False, "channels=%s" % channels)

        # Drive the real combo -> the choice must round-trip through the settings.
        combo.setCurrentIndex(combo.findData(um.CHANNEL_EXPERIMENTAL))
        app.processEvents()
        persisted = (um.get_update_channel() == um.CHANNEL_EXPERIMENTAL
                     and d.services.settings.get("misc.update_channel") == um.CHANNEL_EXPERIMENTAL)

        # A newer release on the channel must reach the update prompt.
        seen = {}
        orig_prompt = ud.show_release_update_prompt
        saved_um = {k: getattr(um, k) for k in ("is_git_clone", "read_update_state", "latest_release_for_channel")}
        ud.show_release_update_prompt = lambda ch, rel: seen.update(ch=ch, rel=rel)
        um.is_git_clone = lambda: False
        um.read_update_state = lambda: {}
        um.latest_release_for_channel = lambda ch: {"name": "99.9", "body": "", "zipball_url": "x"}
        try:
            changelog._poll_release_channel("stable")   # synchronous QueryOp -> prompt inline
            app.processEvents()
        finally:
            ud.show_release_update_prompt = orig_prompt
            for k, v in saved_um.items():
                setattr(um, k, v)
        prompted = seen.get("ch") == "stable" and (seen.get("rel") or {}).get("name") == "99.9"

        return ("update_channel (dropdown persists + release poll prompts)", persisted and prompted,
                "channels=%s persist=%s prompt=%s" % (channels, persisted, prompted))
    finally:
        for fn, orig in saved_fetch.items():
            setattr(ud, fn, orig)
        for fn, orig in saved_um_fetch.items():
            setattr(um, fn, orig)
        try:                                            # restore original channel setting
            d.services.settings.set("misc.update_channel", original_channel)
        except Exception:
            pass
        if dlg is not None:                             # don't linger into interpreter teardown
            dlg.close()
            dlg.deleteLater()
            app.processEvents()


def check_update_dialog_git_mode(d, app, db, pc, pool):
    """The updater on a Git checkout: the dialog must build with the Git banner,
    land on the Developer tab, and gate its buttons on the checkout state. This is
    the only place the real __init__ ordering is exercised (the busy-state unit
    tests use fakes), so it guards the "tab change before progress_bar exists"
    crash. Every checkout state is driven through the real dialog."""
    from Ankimon.pyobj import update_manager as um
    import Ankimon.pyobj.update_dialog as ud

    saved_fetch = {fn: getattr(ud, fn) for fn in ("fetch_releases", "fetch_tags", "fetch_branches", "fetch_open_prs",
                                                  "is_git_clone", "get_git_checkout_info")}
    saved_um_fetch = {fn: getattr(um, fn) for fn in ("fetch_branch_sha", "fetch_commit_date", "fetch_branch_commits",
                                                     "fetch_branch_relation")}
    for fn in ("fetch_releases", "fetch_tags", "fetch_branches", "fetch_open_prs"):
        setattr(ud, fn, lambda *a, **k: [])
    um.fetch_commit_date = lambda *a, **k: None
    um.fetch_branch_commits = lambda *a, **k: []
    # The canonical branch is one commit AHEAD of the checkout, so the clean case
    # must light the Branch tab's update button; dirty/detached must not, and only
    # the gates under test can make that difference.
    um.fetch_branch_sha = lambda *a, **k: "f" * 40
    um.fetch_branch_relation = lambda *a, **k: "ahead"
    ud.is_git_clone = lambda: True

    local = "a" * 40
    cases = [
        ("clean", {"is_git": True, "branch": "main", "sha": local[:7], "full_sha": local, "dirty": False},
         dict(pull=True, brrr=True)),
        ("dirty", {"is_git": True, "branch": "feat", "sha": local[:7], "full_sha": local, "dirty": True},
         dict(pull=False, brrr=False)),
        ("detached", {"is_git": True, "branch": "HEAD", "sha": local[:7], "full_sha": local, "dirty": False},
         dict(pull=False, brrr=False)),
    ]
    problems = []
    try:
        for label, info, expect in cases:
            ud.get_git_checkout_info = lambda info=info: info
            dlg = None
            try:
                dlg = ud.UpdateDialog()
                app.processEvents()
                if dlg.tabs.currentIndex() != 2:
                    problems.append("%s: tab=%s" % (label, dlg.tabs.currentIndex()))
                if dlg.git_pull_btn.isEnabled() != expect["pull"]:
                    problems.append("%s: pull_enabled=%s" % (label, dlg.git_pull_btn.isEnabled()))
                if dlg._busy_operations:
                    problems.append("%s: still busy after load" % label)
                # The Branch tab must offer the fast-forward only when it can
                # succeed: never on a detached HEAD (the label is not a ref) or a
                # dirty tree.
                if dlg.brrr_update_btn.isEnabled() != expect["brrr"]:
                    problems.append("%s: brrr_enabled=%s" % (label, dlg.brrr_update_btn.isEnabled()))
            except Exception as e:
                problems.append("%s: raised %s: %s" % (label, type(e).__name__, e))
            finally:
                if dlg is not None:
                    dlg.close()
                    app.processEvents()
    finally:
        for fn, orig in saved_fetch.items():
            setattr(ud, fn, orig)
        for fn, orig in saved_um_fetch.items():
            setattr(um, fn, orig)
    return ("update_dialog (git checkout mode)", not problems, "; ".join(problems) or "3 checkout states OK")


def check_party_add_remove(d, app, db, pc, pool):
    """The PC box 'Add to team' / 'Remove from team' context actions (their real wired
    callbacks): adding appends the Pokemon to the team table and the party column and
    hides it from the box grid; removing puts it back."""
    iid = pool.pop()
    team_before = [r["individual_id"] for r in db.get_team()]
    pc.add_to_team(db.get_pokemon(iid))
    app.processEvents()
    team_added = [r["individual_id"] for r in db.get_team()]
    grid_after_add = {p["individual_id"] for p in pc._filtered_pokemon}
    slots_after_add = [s._individual_id for s in pc.party_slots]
    pc.remove_from_team(db.get_pokemon(iid))
    app.processEvents()
    team_removed = [r["individual_id"] for r in db.get_team()]
    grid_after_remove = {p["individual_id"] for p in pc._filtered_pokemon}
    ok = (
        team_added == team_before + [iid]
        and iid not in grid_after_add
        and iid in slots_after_add
        and team_removed == team_before
        and iid in grid_after_remove
    )
    return ("party add/remove (context actions)", ok,
            "team %d -> %d -> %d members; hidden from grid after add: %s; back after remove: %s"
            % (len(team_before), len(team_added), len(team_removed),
               iid not in grid_after_add, iid in grid_after_remove))


def check_party_drag_drop(d, app, db, pc, pool):
    """Drag-and-drop between the boxes and the party column (the real drop callbacks
    the slot widgets fire): box -> empty party slot appends, box -> occupied slot
    swaps the occupant out, party -> party reorders, party -> box grid removes."""
    def team():
        """Ordered ids currently in the team table."""
        return [r["individual_id"] for r in db.get_team()]

    a, b = pool.pop(), pool.pop()
    base = team()
    pc.on_party_slot_drop(len(base), a, "box"); app.processEvents()
    appended = team() == base + [a]
    pc.on_party_slot_drop(len(base), b, "box"); app.processEvents()   # onto a's slot
    swapped = team() == base + [b] and a in {p["individual_id"] for p in pc._filtered_pokemon}
    pc.on_party_slot_drop(0, b, "party"); app.processEvents()
    reordered = team() == [b] + base
    pc.on_box_drop(b, "party"); app.processEvents()
    removed = team() == base
    ok = appended and swapped and reordered and removed
    return ("party drag/drop (drop callbacks)", ok,
            "append=%s swap=%s reorder=%s remove=%s" % (appended, swapped, reordered, removed))


def check_pc_fits_1024x768(d, app, db, pc, pool):
    """The PC must still fit a 1024x768 screen: at that size the party column
    switches to compact sprite tiles, the layout minimum stays within the window,
    and every main control (party, grid, search, filters, details with a Pokemon
    selected, trade/release/rename) is fully inside the window."""
    iid = pool[-1]
    # A long nickname must wrap inside the details panel, not widen the window.
    pkmn = db.get_pokemon(iid); pkmn["nickname"] = "Review Pikachu Longname"; db.save_pokemon(pkmn)
    pc.show_pokemon_details(db.get_pokemon(iid)); app.processEvents(); app.processEvents()
    pc.resize(1024, 768); app.processEvents(); app.processEvents()
    layout_min = pc.layout().minimumSize()
    controls = {
        "party_slot": pc.party_slots[0], "grid": pc.scroll_area, "search": pc.search_edit,
        "type_filter": pc.type_combo, "details": pc.details_panel_stack,
    }
    clipped = [name for name, w in controls.items()
               if not w.isVisible() or not pc.rect().contains(w.mapTo(pc, w.rect().bottomRight()))]
    compact_ok = pc._party_compact and pc.party_panel.width() <= pc.party_compact_width + 4
    small_w, small_h = pc.width(), pc.height()
    fits = small_w <= 1024 and small_h <= 768 and layout_min.width() <= pc.minimumWidth() <= 1024
    # Nothing inside the details panel may be squeezed off its right edge.
    from PyQt6.QtWidgets import QWidget
    ds = pc.details_panel_stack
    squeezed = [type(w).__name__ for w in ds.findChildren(QWidget)
                if w.isVisible() and w.mapTo(ds, w.rect().bottomRight()).x() > ds.width() + 1]
    pc.resize(1300, 800); app.processEvents()
    restored = not pc._party_compact
    ok = fits and compact_ok and not clipped and not squeezed and restored
    return ("pc fits 1024x768 (compact party column)", ok,
            "window %dx%d layout_min %dx%d compact=%s clipped=%s details_squeezed=%s full_mode_back=%s"
            % (small_w, small_h, layout_min.width(), layout_min.height(),
               compact_ok, clipped or "none", squeezed[:3] or "none", restored))


def check_flee_from_game_menu(d, app, db, pc, pool):
    """The Ankimon > Game menu's "Flee" entry: clicking it queues a flee (and
    ticks the entry); the next battle turn ends the battle with no exp and no
    capture, rolls a new wild encounter and unticks the entry. Anki's own More
    menu no longer carries it."""
    from PyQt6.QtWidgets import QMenu
    from Ankimon import menu_buttons

    s = d.services
    d.encounter()
    s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = max(1, s.enemy_pokemon.max_hp)
    s.settings.set("battle.cards_per_round", 2)
    s.tracker.cards_battle_round = 0
    token = getattr(s.enemy_pokemon, "_ankimon_encounter_token", None)
    count, xp = db.get_pokemon_count(), s.main_pokemon.xp

    more = QMenu()
    d.gui_hooks.reviewer_will_show_context_menu(None, more)   # Anki builds "More" this way
    in_more = any(a.text().startswith("Flee") for a in more.actions())
    game_menu = menu_buttons.game_menu
    flee = [a for a in game_menu.actions() if a.text().startswith("Flee")]
    if len(flee) != 1 or in_more:
        return ("flee_from_game_menu", False, "in More=%s, Game entries=%r"
                % (in_more, [a.text() for a in game_menu.actions()]))
    flee = flee[0]

    def ticked():
        game_menu.aboutToShow.emit()   # what opening the menu does
        return flee.isChecked()

    # A fainted enemy can't be fled from: nothing is queued or ticked.
    hp = s.enemy_pokemon.hp
    s.enemy_pokemon.hp = 0
    flee.trigger()
    refused = not s.tracker.flee_requested and not flee.isChecked()
    s.enemy_pokemon.hp = hp

    # Click, click again to cancel, click once more to queue it for real.
    flee.trigger()
    queued = s.tracker.flee_requested and ticked()
    flee.trigger()
    cancelled = not s.tracker.flee_requested and not ticked()
    flee.trigger()
    app.processEvents()

    first = [e["type"] for e in d.answer("good")]    # not a battle turn yet
    second = [e["type"] for e in d.answer("good")]   # completes the round -> flee
    app.processEvents()
    new_encounter = getattr(s.enemy_pokemon, "_ankimon_encounter_token", None) is not token
    ok = (refused and queued and cancelled and not ticked()
          and "flee" not in first and "flee" in second and "battle" not in second
          and new_encounter and not s.tracker.flee_requested
          and db.get_pokemon_count() == count and s.main_pokemon.xp == xp)
    return ("flee_from_game_menu", ok,
            "refused_on_faint=%s queued=%s cancelled=%s turn1=%s turn2=%s new_encounter=%s caught %d->%d xp %s->%s"
            % (refused, queued, cancelled, "flee" in first, "flee" in second, new_encounter,
               count, db.get_pokemon_count(), xp, s.main_pokemon.xp))


CHECKS = [check_rename, check_make_favorite, check_catch_grows_collection, check_update_channel,
          check_update_dialog_git_mode, check_flee_from_game_menu, check_party_add_remove,
          check_party_drag_drop, check_pc_fits_1024x768]


def _boot():
    from harness.real_driver import RealDriver
    from harness.fixtures import seed_db
    from PyQt6.QtWidgets import QApplication

    d = RealDriver(first_run=True, first_encounter=True)
    import Ankimon.singletons as S          # import AFTER boot (RealDriver sets up the path)
    import Ankimon.utils as u
    u.close_anki = lambda *a, **k: None
    seed_db(SEED, d.services.db)
    app = QApplication.instance()
    pc = S.pokemon_pc
    # Open the PC box (exactly what the menu action does: qconnect(..., pokemon_pc.show))
    # so its grid + details panel are live and visible, like a user opening it.
    pc.show()
    app.processEvents()
    return d, app, d.services.db, pc


def run(verbose=True):
    d, app, db, pc = _boot()
    pool = [r[0] for r in db.execute(
        "SELECT individual_id FROM captured_pokemon WHERE is_main = 0").fetchall()]
    results = []
    for chk in CHECKS:
        db_events = d.events.drain()                      # clear before
        try:
            name, ok, detail = chk(d, app, db, pc, pool)
        except Exception as e:
            name, ok, detail = chk.__name__, False, "raised %s: %s" % (type(e).__name__, e)
        errs = [e for e in d.events.drain() if isinstance(e, dict) and e.get("type") == "error"]
        if errs:
            ok = False
            detail += " | ERROR event: %s" % (errs[0].get("message") or errs[0].get("exception"))
        results.append((name, ok, detail))
        if verbose:
            print("  [%s] %-32s %s" % ("PASS" if ok else "FAIL", name, detail))
    n_ok = sum(1 for _, ok, _ in results if ok)
    if verbose:
        print("\nfeature_check: %d/%d features behave as intended" % (n_ok, len(results)))
    return results


if __name__ == "__main__":
    res = run()
    sys.exit(0 if all(ok for _, ok, _ in res) else 1)
