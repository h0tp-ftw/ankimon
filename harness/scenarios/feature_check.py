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
from copy import deepcopy

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

SEED = {
    "main": {"species": "Gengar", "level": 50},
    "box": [
        {"species": s, "level": 10 + i}
        for i, s in enumerate(
            ["Pikachu", "Bulbasaur", "Squirtle", "Eevee", "Snorlax", "Lapras"]
        )
    ],
    "items": {"poke-ball": 25, "Potion": 10, "smoke-ball": 2},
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
    # The PC search field also mentions "nickname".
    edit = _find(app, QLineEdit, placeholderText="new Nickname")
    btn = _find(app, QPushButton, text="Rename")
    if not edit or not btn:
        return (
            "rename (full GUI)",
            False,
            "could not find the rename field/button in the details window",
        )
    edit.clear()
    QTest.keyClicks(edit, "Sparky")
    btn.click()
    app.processEvents()
    after = (db.get_pokemon(iid) or {}).get("nickname", "")
    return (
        "rename (full GUI)",
        after == "Sparky",
        "nickname %r -> %r (intended 'Sparky')" % (before, after),
    )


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
    return (
        "make_favorite (context action)",
        ok,
        "is_favorite %s -> %s -> %s (intended: flip then flip back)"
        % (start, on, back),
    )


def check_catch_grows_collection(d, app, db, pc, pool):
    """The catch feature (real reviewer catch path): when the wild Pokemon has
    fainted, catching it adds exactly one to the collection."""
    before = db.get_pokemon_count()
    d.services.enemy_pokemon.hp = 0  # catch is only valid on a fainted wild
    d.services.enemy_pokemon.current_hp = 0
    d.catch()
    app.processEvents()
    after = db.get_pokemon_count()
    return (
        "catch_grows_collection",
        after == before + 1,
        "collection %d -> %d (intended +1)" % (before, after),
    )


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
    saved_fetch = {
        fn: getattr(ud, fn)
        for fn in ("fetch_releases", "fetch_tags", "fetch_branches", "fetch_open_prs")
    }
    saved_um_fetch = {
        fn: getattr(um, fn)
        for fn in ("fetch_branch_sha", "fetch_commit_date", "fetch_branch_commits")
    }
    for fn in saved_fetch:
        setattr(ud, fn, lambda *a, **k: [])
    for fn in saved_um_fetch:
        # bind per iteration: a late-bound `fn` would make every stub return []
        setattr(
            um,
            fn,
            (lambda *a, _fn=fn, **k: [] if _fn == "fetch_branch_commits" else None),
        )
    # Preserve the original channel setting to restore after the test
    original_channel = d.services.settings.get("misc.update_channel")
    dlg = None
    try:
        dlg = ud.UpdateDialog()
        app.processEvents()
        combo = dlg.channel_combo
        channels = [combo.itemData(i) for i in range(combo.count())]
        if channels != [um.CHANNEL_STABLE, um.CHANNEL_EXPERIMENTAL, um.CHANNEL_MAIN]:
            return (
                "update_channel (dropdown + release poll)",
                False,
                "channels=%s" % channels,
            )

        # Experimental builds already display Experimental on first run. Start
        # on Stable so the test actually fires currentIndexChanged on both builds.
        combo.setCurrentIndex(combo.findData(um.CHANNEL_STABLE))
        combo.setCurrentIndex(combo.findData(um.CHANNEL_EXPERIMENTAL))
        app.processEvents()
        persisted = (
            um.get_update_channel() == um.CHANNEL_EXPERIMENTAL
            and d.services.settings.get("misc.update_channel")
            == um.CHANNEL_EXPERIMENTAL
        )

        # A newer release on the channel must reach the update prompt.
        seen = {}
        orig_prompt = ud.show_release_update_prompt
        saved_um = {
            k: getattr(um, k)
            for k in ("is_git_clone", "read_update_state", "latest_release_for_channel")
        }
        ud.show_release_update_prompt = lambda ch, rel: seen.update(ch=ch, rel=rel)
        um.is_git_clone = lambda: False
        um.read_update_state = lambda: {}
        um.latest_release_for_channel = lambda ch: {
            "name": "99.9",
            "body": "",
            "zipball_url": "x",
        }
        try:
            changelog._poll_release_channel(
                "stable"
            )  # synchronous QueryOp -> prompt inline
            app.processEvents()
        finally:
            ud.show_release_update_prompt = orig_prompt
            for k, v in saved_um.items():
                setattr(um, k, v)
        prompted = (
            seen.get("ch") == "stable" and (seen.get("rel") or {}).get("name") == "99.9"
        )

        return (
            "update_channel (dropdown persists + release poll prompts)",
            persisted and prompted,
            "channels=%s persist=%s prompt=%s" % (channels, persisted, prompted),
        )
    finally:
        for fn, orig in saved_fetch.items():
            setattr(ud, fn, orig)
        for fn, orig in saved_um_fetch.items():
            setattr(um, fn, orig)
        try:  # restore original channel setting
            d.services.settings.set("misc.update_channel", original_channel)
        except Exception:
            pass
        if dlg is not None:  # don't linger into interpreter teardown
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

    saved_fetch = {
        fn: getattr(ud, fn)
        for fn in (
            "fetch_releases",
            "fetch_tags",
            "fetch_branches",
            "fetch_open_prs",
            "is_git_clone",
            "get_git_checkout_info",
        )
    }
    saved_um_fetch = {
        fn: getattr(um, fn)
        for fn in (
            "fetch_branch_sha",
            "fetch_commit_date",
            "fetch_branch_commits",
            "fetch_branch_relation",
        )
    }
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
        (
            "clean",
            {
                "is_git": True,
                "branch": "main",
                "sha": local[:7],
                "full_sha": local,
                "dirty": False,
            },
            dict(pull=True, brrr=True),
        ),
        (
            "dirty",
            {
                "is_git": True,
                "branch": "feat",
                "sha": local[:7],
                "full_sha": local,
                "dirty": True,
            },
            dict(pull=False, brrr=False),
        ),
        (
            "detached",
            {
                "is_git": True,
                "branch": "HEAD",
                "sha": local[:7],
                "full_sha": local,
                "dirty": False,
            },
            dict(pull=False, brrr=False),
        ),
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
                    problems.append(
                        "%s: pull_enabled=%s" % (label, dlg.git_pull_btn.isEnabled())
                    )
                if dlg._busy_operations:
                    problems.append("%s: still busy after load" % label)
                # The Branch tab must offer the fast-forward only when it can
                # succeed: never on a detached HEAD (the label is not a ref) or a
                # dirty tree.
                if dlg.brrr_update_btn.isEnabled() != expect["brrr"]:
                    problems.append(
                        "%s: brrr_enabled=%s" % (label, dlg.brrr_update_btn.isEnabled())
                    )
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
    return (
        "update_dialog (git checkout mode)",
        not problems,
        "; ".join(problems) or "3 checkout states OK",
    )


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
    from PyQt6.QtCore import QRect
    from PyQt6.QtWidgets import QPushButton

    iid = pool[-1]
    # A long nickname must wrap inside the details panel, not widen the window.
    pkmn = db.get_pokemon(iid); pkmn["nickname"] = "Review Pikachu Longname"; db.save_pokemon(pkmn)
    pc.show_pokemon_details(db.get_pokemon(iid)); app.processEvents(); app.processEvents()
    # The header clock's text depends on the time of day; pin the wide night
    # form so that the result is the same at any hour.
    if pc.time_label is not None and pc.time_label.isVisible():
        pc._set_time_label_text("\U0001F319 Night \u00b7 22:37 \u00b7 UTC-5")
    pc.resize(1024, 768); app.processEvents(); app.processEvents()
    layout_min = pc.layout().minimumSize()
    controls = {
        "party_slot": pc.party_slots[0], "grid": pc.scroll_area, "search": pc.search_edit,
        "type_filter": pc.type_combo, "details": pc.details_panel_stack,
    }
    # The details panel is rebuilt per Pokémon, so find its buttons by their text.
    for text in ("Trade", "Release", "Rename"):
        found = [b for b in pc.details_panel_stack.findChildren(QPushButton)
                 if text in b.text() and b.isVisible()]
        controls[text.lower()] = found[0] if found else None
    clipped = [name for name, w in controls.items()
               if w is None or not w.isVisible()
               or not pc.rect().contains(QRect(w.mapTo(pc, w.rect().topLeft()), w.size()))]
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
    d.gui_hooks.reviewer_will_show_context_menu(
        None, more
    )  # Anki builds "More" this way
    in_more = any(a.text().startswith("Flee") for a in more.actions())
    game_menu = menu_buttons.game_menu
    flee = [a for a in game_menu.actions() if a.text().startswith("Flee")]
    if len(flee) != 1 or in_more:
        return (
            "flee_from_game_menu",
            False,
            "in More=%s, Game entries=%r"
            % (in_more, [a.text() for a in game_menu.actions()]),
        )
    flee = flee[0]

    def ticked():
        game_menu.aboutToShow.emit()  # what opening the menu does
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

    first = [e["type"] for e in d.answer("good")]  # not a battle turn yet
    second = [e["type"] for e in d.answer("good")]  # completes the round -> flee
    app.processEvents()
    new_encounter = (
        getattr(s.enemy_pokemon, "_ankimon_encounter_token", None) is not token
    )
    ok = (
        refused
        and queued
        and cancelled
        and not ticked()
        and "flee" not in first
        and "flee" in second
        and "battle" not in second
        and new_encounter
        and not s.tracker.flee_requested
        and db.get_pokemon_count() == count
        and s.main_pokemon.xp == xp
    )
    return (
        "flee_from_game_menu",
        ok,
        "refused_on_faint=%s queued=%s cancelled=%s turn1=%s turn2=%s new_encounter=%s caught %d->%d xp %s->%s"
        % (
            refused,
            queued,
            cancelled,
            "flee" in first,
            "flee" in second,
            new_encounter,
            count,
            db.get_pokemon_count(),
            xp,
            s.main_pokemon.xp,
        ),
    )


def check_reviewer_shortcuts(d, app, db, pc, pool):
    """One set of installed shortcuts follows the mode and the current encounter."""
    from types import SimpleNamespace
    from unittest.mock import patch

    from aqt.reviewer import Reviewer
    from PyQt6.QtWidgets import QMenu
    from Ankimon import reviewer_ui as ui
    from Ankimon.functions.encounter_functions import get_auto_battle_override
    from harness.fixtures import set_enemy

    s = d.services
    set_enemy(s, d.events, {"species": "Pidgey", "level": 10})
    reviewer = Reviewer()
    keys = dict(reviewer._shortcutKeys())

    def more():
        menu = QMenu()
        audio = menu.addAction("Pause audio")
        audio.setShortcut("5")
        d.gui_hooks.reviewer_will_show_context_menu(reviewer, menu)
        assert audio.shortcut().isEmpty() and audio.isEnabled()
        assert len(menu.actions()) == 4
        return menu

    said, hints = [], {}
    with (
        patch.object(d.aqt.mw, "pm", SimpleNamespace(meta=hints), create=True),
        patch(
            "Ankimon.functions.drawing_utils.tooltipWithColour",
            lambda message, color: said.append(message),
        ),
        patch.object(d.aqt.mw, "state", "review", create=True),
        patch.object(d.aqt.mw, "bottomWeb", None, create=True),
        patch.dict(s.settings.config, {"battle.automatic_battle": 2}),
        patch.object(s.ui, "show_battle_items") as items,
    ):
        for mode in ("on", "disabled"):
            ui.setup_reviewer_ui("6", "5", mode)
            keys["5"]()
            assert s.tracker.flee_requested
            keys["5"]()
            assert not s.tracker.flee_requested
            keys["6"]()
            assert get_auto_battle_override() is None
        assert items.call_count == 2
        # The Flee button shows that it is queued, so the message is only for the
        # first times on a computer. Without the button, it always shows.
        for mode, count in (("on", 3), ("legacy", 3), ("disabled", 6)):
            said.clear()
            hints.clear()
            ui.setup_reviewer_ui("6", "5", mode)
            for _ in range(6):
                ui.flee_menu_function()
            assert len(said) == count, (mode, said)
        assert not s.tracker.flee_requested
        menu = more()
        defeat, catch = menu.actions()[-2:]
        assert [defeat.text(), catch.text()] == ["Defeat at 0 HP", "Catch at 0 HP"]
        catch.trigger()
        assert get_auto_battle_override() == "catch"
        menu = more()
        assert menu.actions()[-1].isChecked()
        menu.actions()[-2].trigger()
        assert get_auto_battle_override() == "defeat"
        ui.setup_reviewer_ui("6", "5", "legacy")
        keys["5"]()
        assert get_auto_battle_override() is None
        keys["6"]()
        assert get_auto_battle_override() == "catch"
        keys["6"]()
        assert get_auto_battle_override() is None and items.call_count == 2
        s.settings.config["battle.automatic_battle"] = 0
        menu = more()
        assert not any(a.isEnabled() for a in menu.actions()[-2:])
        ui.setup_reviewer_ui("6", "5", "on")
        s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 0
        menu = more()
        assert [a.text() for a in menu.actions()[-2:]] == ["Defeat", "Catch"]
        with (
            patch.object(ui, "defeat_shortcut_function") as defeat,
            patch.object(ui, "catch_shortcut_function") as catch,
        ):
            keys["5"]()
            keys["6"]()
            defeat.assert_called_once_with()
            catch.assert_called_once_with()

        # A key of its own catches or defeats at any time, in all three modes. The
        # shared keys keep opening Items and queueing Flee during a fight.
        s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 10
        s.settings.config.update(
            {
                "battle.automatic_battle": 3,
                "controls.catch_only_key": "7",
                "controls.defeat_only_key": "Ctrl+D",
            }
        )
        items.reset_mock()
        for mode in ("on", "disabled", "legacy"):
            ui.setup_reviewer_ui("6", "5", mode)
            # Saved during a review, the keys work at once.
            own = d.aqt.mw.stateShortcuts
            assert "" not in own
            own["7"]()
            assert get_auto_battle_override() == "catch", mode
            own["ctrl+d"]()
            assert get_auto_battle_override() == "defeat", mode
            own["ctrl+d"]()
            assert get_auto_battle_override() is None, mode
        assert items.call_count == 0
        ui.setup_reviewer_ui("6", "5", "on")
        own["6"]()
        assert items.call_count == 1 and get_auto_battle_override() is None
        s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 0
        with (
            patch.object(ui, "defeat_shortcut_function") as defeat,
            patch.object(ui, "catch_shortcut_function") as catch,
        ):
            own["7"]()
            own["6"]()
            assert catch.call_count == 2 and not defeat.called
        # Back on 6, as before Items had a key. Items has none until it gets one.
        s.settings.config["controls.catch_only_key"] = "6"
        s.settings.config["controls.defeat_only_key"] = ""
        ui.setup_reviewer_ui("", "5", "on")
        s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 10
        own = d.aqt.mw.stateShortcuts
        assert "" not in own and "7" not in own
        own["6"]()
        assert get_auto_battle_override() == "catch" and items.call_count == 1
        own["6"]()
    ui.setup_reviewer_ui("6", "5", "on")
    return (
        "reviewer_shortcuts",
        True,
        "5/6 in all three modes, own Catch/Defeat keys and More overrides",
    )


def check_catch_key_saves_a_duplicate(d, app, db, pc, pool):
    """With "Catch if uncollected", one key press catches a Pokemon you already own."""
    from unittest.mock import patch

    from aqt.reviewer import Reviewer
    from Ankimon import reviewer_ui as ui
    from harness.fixtures import set_enemy

    s = d.services
    config = {
        "battle.automatic_battle": 3,
        "battle.cards_per_round": 1,
        "controls.catch_only_key": "7",
        # FakeMW has no mainLayout for the catch notification.
        "gui.reviewer_text_message_box": False,
    }
    rattata = {"species": "Rattata", "level": 3, "shiny": False, "hp": 1}

    def fight(press):
        """Answer cards until this one is gone. Returns how many more Rattata you own."""
        set_enemy(s, d.events, rattata)
        encounter = s.enemy_pokemon._ankimon_encounter_token
        before = db.get_pokemon_count()
        if press:
            dict(Reviewer()._shortcutKeys())["7"]()
        for _ in range(30):
            # Its own HP can recover, and a miss leaves it standing.
            s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 1
            d.answer("good")
            if s.enemy_pokemon._ankimon_encounter_token is not encounter:
                return db.get_pokemon_count() - before
        raise AssertionError("the wild Rattata never fainted")

    with patch.dict(s.settings.config, config):
        ui.setup_reviewer_ui("6", "5", "on")
        # The first one is new. After that, only the key catches another, once.
        caught = [fight(press) for press in (False, False, True, False)]
    ui.setup_reviewer_ui("6", "5", "on")
    return (
        "catch_key_saves_a_duplicate",
        caught == [1, 0, 1, 0],
        "new, duplicate, duplicate with the key, duplicate: caught %s" % caught,
    )


def check_reviewer_battle_actions(d, app, db, pc, pool):
    """Drive one bottom bar through a flee, a potion, a faint and a catch."""
    from types import SimpleNamespace
    from unittest.mock import patch

    from aqt.reviewer import Reviewer
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QPushButton
    from Ankimon import menu_buttons
    from Ankimon.functions.hp_recovery import heal_item_amount
    from Ankimon.pyobj.battle_items import BattleItemsDialog
    from harness.fixtures import set_enemy

    s = d.services
    main = s.main_pokemon
    main.update_stats(**db.get_main_pokemon())
    main.current_hp = main.hp = 1
    set_enemy(s, d.events, {"species": "Pidgey", "level": 10})
    menu = menu_buttons.game_menu
    flee = next(a for a in menu.actions() if a.text().startswith("Flee"))
    reviewer = Reviewer()
    mw = d.aqt.mw
    updates = []
    bottom = SimpleNamespace(eval=updates.append)

    def open_picker():
        reviewer._linkHandler("ankimon_items")
        app.processEvents()
        (dialog,) = (w for w in mw.findChildren(BattleItemsDialog) if w.isVisible())
        items = dialog.items
        rows = {
            row.data(0, Qt.ItemDataRole.UserRole).key: row
            for row in (items.topLevelItem(i) for i in range(items.topLevelItemCount()))
        }
        return dialog, rows

    with (
        patch.object(mw, "state", "review", create=True),
        patch.object(mw, "bottomWeb", bottom, create=True),
        # FakeMW has no mainLayout for the catch notification.
        patch.dict(s.settings.config, {"gui.reviewer_text_message_box": False}),
    ):
        # Only the initial render calls _bottomHTML. Everything else has to
        # arrive on the existing webview, including menu-initiated changes.
        assert "[true, true, false]" in reviewer._bottomHTML()
        reviewer._linkHandler("ankimon_flee")
        menu.aboutToShow.emit()
        assert flee.isChecked() and "[true, true, true]" in updates[-1]
        flee.trigger()
        assert not s.tracker.flee_requested and "[true, true, false]" in updates[-1]

        before = db.get_item("Potion")["quantity"]
        round_cards = s.tracker.cards_battle_round
        reviewer._linkHandler("ankimon_items")  # a second click must reuse this picker
        dialog, rows = open_picker()
        assert rows["poke-ball"].isDisabled() and not rows["smoke-ball"].isDisabled()
        dialog.items.setCurrentItem(rows["Potion"])
        use = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Use")
        use.click()
        use.click()
        assert not dialog.isVisible()
        assert db.get_item("Potion")["quantity"] == before - 1
        healed = 1 + heal_item_amount("potion", main.max_hp)
        assert db.get_main_pokemon()["current_hp"] == main.current_hp == healed
        assert s.tracker.cards_battle_round == round_cards
        assert len(updates) == 2, "healing should not redraw the bottom bar"

        # Return must use the selected item, even on platforms where Qt
        # otherwise makes another button the default.
        token = s.enemy_pokemon._ankimon_encounter_token
        smoke_balls = db.get_item("smoke-ball")["quantity"]
        dialog, rows = open_picker()
        dialog.items.setCurrentItem(rows["smoke-ball"])
        QTest.keyClick(dialog.search, Qt.Key.Key_Return)
        assert db.get_item("smoke-ball")["quantity"] == smoke_balls - 1
        assert s.enemy_pokemon._ankimon_encounter_token is not token

        # The bar can disappear before the final HUD repaint. Damage still
        # has to be saved, and a failed bar update must be retried.
        stale, rows = open_picker()
        stale.items.setCurrentItem(rows["Potion"])
        main.current_hp = main.hp = healed - 1
        s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 0
        with patch.object(bottom, "eval", side_effect=RuntimeError("deleted webview")):
            from Ankimon.reviewer_ui import setup_reviewer_ui

            setup_reviewer_ui("6", "5", "on")
            s.reviewer.refresh_hud()
        assert db.get_main_pokemon()["current_hp"] == healed - 1
        s.reviewer.refresh_hud()
        assert "[true, false, false]" in updates[-1]
        # A picker that outlives this battle must not spend anything.
        stale.items.itemActivated.emit(stale.items.currentItem(), 0)
        assert not stale.isVisible() and db.get_item("Potion")["quantity"] == before - 1
        reviewer._linkHandler("ankimon_items")
        assert not any(w.isVisible() for w in mw.findChildren(BattleItemsDialog))
        count = db.get_pokemon_count()
        reviewer._linkHandler("catch")
        assert db.get_pokemon_count() == count + 1
        assert s.enemy_pokemon.hp > 0 and "[true, true, false]" in updates[-1]
        # Onigiri's HUD puts its own function here. The bar still follows the battle.
        with patch.object(type(s.reviewer), "update_life_bar", lambda *args: None):
            s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = 0
            s.reviewer.refresh_hud()
        assert "[true, false, false]" in updates[-1]
    return (
        "reviewer_battle_actions",
        True,
        f"Flee/Items → Defeat/Catch → Flee/Items, menu synced, one Potion, HP 1 → {healed}",
    )


def _check_item_box_place(mw, app, open_picker):
    """It is a quick menu above the Items button, and points at it."""
    from unittest.mock import patch

    from PyQt6.QtCore import QPoint
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QWidget

    class Bar(QWidget):
        """The bottom bar, with an answer about where its Items button is."""

        spot, asked = [200, 20], 0

        def evalWithCallback(self, script, callback):
            assert "#ankimon-battle" in script
            self.asked += 1
            self.callback = callback
            if self.spot != "nothing":
                callback(self.spot)

        def zoomFactor(self):
            return 1.25

    size = mw.size()
    mw.resize(760, 700)
    bar = Bar(mw)
    bar.setGeometry(0, 620, 760, 80)
    bar.show()
    app.processEvents()

    def tip(dialog):
        """Where the arrow ends, or the middle of the lower edge without one."""
        x = dialog.width() // 2 if dialog.arrow is None else dialog.arrow
        y = dialog.height() - 1 - dialog.SHADOW + dialog.ARROW
        return dialog.mapToGlobal(QPoint(x, y))

    with patch.object(mw, "bottomWeb", bar, create=True):
        # The page's pixels are zoomed. The button is near the left edge here, so the
        # box stays in the window and only its arrow goes there.
        for x in (100, 300, 580):
            bar.spot = [x, 20]
            dialog = open_picker()
            button = bar.mapToGlobal(QPoint(round(x * 1.25), 25))
            assert abs(tip(dialog).x() - button.x()) <= 1, (x, dialog.arrow)
            assert 0 < button.y() - tip(dialog).y() <= 5
            place = dialog.geometry()
            assert mw.mapToGlobal(QPoint(0, 0)).x() <= place.left()
            assert place.right() <= mw.mapToGlobal(QPoint(mw.width(), 0)).x()
            assert dialog.windowOpacity() == 1
            dialog.reject()
        # It follows the button. All ten rows show, also if Anki's window is low.
        dialog = open_picker()
        asked = bar.asked
        for height in (500, 700):
            mw.move(0, 700 - height)
            mw.resize(760, height)
            bar.move(0, height - 80)
            QTest.qWait(100)
            button = bar.mapToGlobal(QPoint(725, 25))
            assert 0 < button.y() - tip(dialog).y() <= 5
            assert dialog.y() >= 0
            assert dialog.items.height() == 10 * dialog.items.ROW
            assert dialog.outside.geometry() == mw.rect()
        assert 2 <= bar.asked - asked <= 6  # Not for every step of a drag
        dialog.reject()
        # Without its buttons, it opens above the middle of the bar, with no arrow.
        bar.spot = None
        dialog = open_picker()
        assert dialog.arrow is None
        middle = bar.mapToGlobal(QPoint(bar.width() // 2, 0))
        assert abs(tip(dialog).x() - middle.x()) <= 1 and tip(dialog).y() < middle.y()
        dialog.reject()
        # A low window at the top of the screen: there is no room above the button, so
        # the box goes down over it. No row is missing.
        bar.spot = [300, 20]
        mw.move(0, 0)
        mw.resize(760, 400)
        bar.move(0, 320)
        dialog = open_picker()
        assert dialog.items.height() == 10 * dialog.items.ROW
        assert dialog.arrow is None and dialog.y() == 0
        dialog.reject()
        mw.resize(760, 700)
        bar.move(0, 620)
        # Anki can hide the bar. It keeps answering, but there is no button to see.
        bar.spot, bar.hidden = [300, 20], True
        dialog = open_picker()
        edge = mw.mapToGlobal(QPoint(0, mw.height())).y()
        assert dialog.arrow is None and edge - 20 < tip(dialog).y() <= edge
        dialog.reject()
        bar.hidden = False
        # Anki's window goes below the screen, so the button can't be seen either.
        mw.move(0, 400)
        dialog = open_picker()
        screen = dialog.screen().availableGeometry()
        box = dialog.geometry().adjusted(0, 0, 0, -dialog.SHADOW)
        assert dialog.arrow is None and screen.contains(box)
        dialog.reject()
        mw.move(0, 0)
        # A bar that is loading doesn't answer. The box has the keys all the time.
        bar.spot = "nothing"
        dialog = open_picker()
        assert dialog.windowOpacity() == 0 and dialog.search.hasFocus()
        QTest.qWait(200)
        assert dialog.windowOpacity() == 1 and dialog.arrow is None
        dialog.reject()
        bar.callback([10, 10])  # Too late
        assert not dialog.isVisible()
    # In a window smaller than the box, all of it is still on the screen.
    mw.resize(300, 200)
    dialog = open_picker()
    assert dialog.screen().availableGeometry().contains(dialog.geometry())
    dialog.reject()
    bar.deleteLater()
    mw.resize(size)


def _check_item_box_and_other_addons(d, app, open_picker):
    """The box isn't modal, so it has to keep things away from Anki by itself."""
    from unittest.mock import patch

    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QColor, QKeyEvent, QPalette
    from Ankimon.pyobj import pixel_qt
    from Ankimon.pyobj.pixel_qt import is_dark

    mw = d.aqt.mw
    plain = Qt.KeyboardModifier.NoModifier
    control, shift = (
        Qt.KeyboardModifier.ControlModifier,
        Qt.KeyboardModifier.ShiftModifier,
    )
    hidden = mw.isHidden()
    mw.show()
    dialog = open_picker()

    def blocked(key, modifiers=plain, text=""):
        event = QKeyEvent(QEvent.Type.ShortcutOverride, key, modifiers, text)
        event.ignore()
        app.sendEvent(dialog, event)
        return event.isAccepted()

    # Anki's full screen and another add-on's shortcuts, but not its own keys.
    assert blocked(Qt.Key.Key_F11) and blocked(Qt.Key.Key_K, control)
    keypad = Qt.KeyboardModifier.KeypadModifier
    for key, modifiers, text in (
        (Qt.Key.Key_Escape, plain, ""),
        (Qt.Key.Key_F, control, ""),
        (Qt.Key.Key_2, plain, "2"),
        (Qt.Key.Key_2, keypad, "2"),
        (Qt.Key.Key_2, shift, "2"),
        (Qt.Key.Key_Plus, shift, "+"),
    ):
        assert not blocked(key, modifiers, text), (key, modifiers)
    # A tool can send a digit without its text.
    app.sendEvent(dialog.search, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_2, plain))
    assert dialog.items.currentItem() is dialog.items.topLevelItem(1)
    assert dialog.silentlyClose
    dialog.reject()
    # The end of the review closes it, and other add-ons' handlers all run.
    ui, ran = d.services.ui, []
    with patch.object(mw, "state", "review", create=True):
        ui.show_battle_items()
    handlers = [lambda i=i: ran.append(i) for i in range(3)]
    for handler in handlers:
        d.gui_hooks.reviewer_will_end.append(handler)
    assert ui._battle_items.isVisible()
    d.gui_hooks.reviewer_will_end()
    assert ui._battle_items is None and ran == [0, 1, 2]
    for handler in handlers:
        d.gui_hooks.reviewer_will_end.remove(handler)

    _check_item_box_place(mw, app, open_picker)

    # The text can be read, also if a theme's window color is the wrong way round.
    before = app.palette()
    for dark in (False, True):
        with patch.object(pixel_qt, "night_mode", lambda dark=dark: dark):
            for color in ("#1e1e2e", "#eff1f5"):
                palette = QPalette(before)
                palette.setColor(QPalette.ColorRole.Window, QColor(color))
                app.setPalette(palette)
                dialog = open_picker()
                picture = dialog.grab().toImage()
                inside = picture.pixelColor(picture.width() // 2, dialog.SHADOW + 8)
                assert is_dark(inside) == dark
                assert picture.pixelColor(0, 0).alpha() == 0  # Round corners
                dialog.reject()
    app.setPalette(before)
    mw.setHidden(hidden)


def check_reviewer_item_pages(d, app, db, pc, pool):
    """Typing filters by name. A number moves the cursor, and Return uses that item."""
    from types import SimpleNamespace
    from unittest.mock import patch

    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QKeyEvent, QMouseEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QLabel, QPushButton
    from Ankimon.functions.hp_recovery import HEAL_ITEMS
    from Ankimon.pyobj.battle_items import BattleItemsDialog, _describe
    from Ankimon.singletons import get_item_window
    from harness.fixtures import set_enemy

    s, mw = d.services, d.aqt.mw
    set_enemy(s, d.events, {"species": "Pidgey", "level": 10})
    main = s.main_pokemon
    main.update_stats(**db.get_main_pokemon())
    main.current_hp = main.hp = 1
    db.save_main_pokemon(main.to_dict())
    for key in (*HEAL_ITEMS, "flame-plate", "x-speed", "revive", "oran-berry"):
        if key != "potion":
            db.add_item(key, 2)

    def open_picker():
        dialog = BattleItemsDialog(get_item_window(), mw)
        dialog.show()
        dialog.activateWindow()
        app.processEvents()
        assert dialog.search.hasFocus() and not dialog.windowIcon().isNull()
        return dialog

    def search(dialog, text):
        QTest.keyClick(dialog.search, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(dialog.search, text)
        assert dialog.search.text() == text and dialog.search.hasFocus()
        assert dialog.isVisible() and dialog.page == 0

    def press(dialog, *keys):
        for key in keys:
            QTest.keyClick(dialog.search, key)

    with (
        patch.object(mw, "state", "review", create=True),
        patch.dict(s.settings.config, {"gui.reviewer_text_message_box": False}),
    ):
        round_cards = s.tracker.cards_battle_round
        for mode in ("hide_reviewer", "hide_items", "hide_both", "all"):
            with patch.dict(s.settings.config, {"controls.shortcut_labels": mode}):
                hidden = mode in ("hide_items", "hide_both")
                dialog = open_picker()
                assert dialog.items.isColumnHidden(0) == hidden
                assert (dialog.previous.text(), dialog.next.text()) == ("−", "+")
                assert dialog.next.width() == dialog.previous.width() < 30  # Circles
                for key, page in ((Qt.Key.Key_Equal, 1), (Qt.Key.Key_Minus, 0)) * 2:
                    press(dialog, key)
                    assert dialog.page == page and dialog.search.text() == ""
                search(dialog, "zzz")
                empty = dialog.items.topLevelItem(0)
                assert not dialog.matches and not dialog.use.isEnabled()
                assert any(
                    not dialog.items.isColumnHidden(i)
                    and empty.text(i) == dialog.tr_text("battle_item_no_matches")
                    for i in range(dialog.items.columnCount())
                )
                press(dialog, Qt.Key.Key_Escape)
                assert not dialog.isVisible() and dialog.outside is None
        _check_item_box_and_other_addons(d, app, open_picker)
        # A click beside the box closes it too, and nothing else gets that click.
        dialog = open_picker()
        outside = dialog.outside
        assert outside.parentWidget() is mw and outside.geometry() == mw.rect()
        QTest.mouseClick(outside, Qt.MouseButton.LeftButton)
        assert not dialog.isVisible()
        dialog = open_picker()
        tree = dialog.items
        dialog._fit(2000)  # As in a high window
        app.processEvents()
        assert "".join(tree.topLevelItem(i).text(0) for i in range(10)) == "1234567890"
        assert (
            tree.visualItemRect(tree.topLevelItem(9)).bottom()
            < tree.viewport().height()
        )
        tenth = tree.topLevelItem(9).data(0, Qt.ItemDataRole.UserRole)
        assert tenth.action == "heal" and not dialog.previous.isEnabled()
        # In a low window the list gets shorter and the buttons stay in it.
        full = dialog.sizeHint().height()
        assert tree.height() == 10 * tree.ROW
        dialog._fit(450)
        assert dialog.sizeHint().height() <= 450 and dialog.use.isEnabled()
        assert tree.height() % tree.ROW == 0  # No row is cut.
        dialog._fit(2000)
        assert dialog.sizeHint().height() == full
        # Return works the button that has the gold line, and spends nothing.
        dialog.next.setFocus()
        QTest.keyClick(dialog.next, Qt.Key.Key_Return)
        assert dialog.isVisible() and dialog.search.hasFocus()
        assert dialog.page == 1 and not dialog.next.isEnabled()
        current = tree.currentItem()
        press(dialog, Qt.Key.Key_Equal, Qt.Key.Key_0)  # no tenth row on the last page
        assert dialog.isVisible() and dialog.page == 1
        assert tree.currentItem() is current
        press(dialog, Qt.Key.Key_Minus)
        assert dialog.page == 0
        press(dialog, Qt.Key.Key_3)
        assert tree.currentItem() is tree.topLevelItem(2)
        press(dialog, Qt.Key.Key_0)
        assert dialog.isVisible() and tree.currentItem() is tree.topLevelItem(9)
        assert dialog.search.text() == ""
        # The same number again uses the item, but not if it is only held down,
        # and not after the cursor went somewhere else.
        note = dialog.note
        assert note.again and (note.key, note.text) == (
            "0",
            dialog.tr_text("battle_item_again_use"),
        )
        held = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_0,
            Qt.KeyboardModifier.NoModifier,
            "0",
            True,
        )
        app.sendEvent(dialog.search, held)
        press(dialog, Qt.Key.Key_Up)
        assert not note.again and note.text == note.held == ""
        press(dialog, Qt.Key.Key_0)
        assert dialog.isVisible() and note.again
        press(dialog, Qt.Key.Key_0)
        assert not dialog.isVisible()
        assert db.get_item(tenth.key)["quantity"] == tenth.quantity - 1
        assert db.get_main_pokemon()["current_hp"] == min(main.max_hp, 1 + tenth.heal)
        dialog = open_picker()
        for query in ("revive", "oran-berry"):
            search(dialog, query.replace("-", " "))
            assert dialog.items.topLevelItem(0).isDisabled()
            press(dialog, Qt.Key.Key_1, Qt.Key.Key_Return)
            assert dialog.isVisible() and db.get_item(query)["quantity"] == 2
        # Pointing at a row or walking to it explains it, and spends nothing.
        dialog.search.clear()
        bag = {i["item_name"]: i["quantity"] for i in db.get_all_items()}
        rows = [dialog.items.topLevelItem(i) for i in range(10)]

        def explained(row):
            return _describe(row.data(0, Qt.ItemDataRole.UserRole)) or row.text(3)

        for row in reversed(rows):
            viewport = dialog.items.viewport()
            center = dialog.items.visualItemRect(row).center()
            move = QMouseEvent(
                QEvent.Type.MouseMove,
                QPointF(center),
                QPointF(viewport.mapToGlobal(center)),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            app.sendEvent(viewport, move)
            assert dialog.items.currentItem() is row
            assert dialog.about.text() == explained(row)
        dialog._turn_page(1)
        count = dialog.items.topLevelItemCount()
        assert dialog.items.topLevelItem(count - 1).isDisabled()
        for _ in range(count):
            press(dialog, Qt.Key.Key_Down)
        last = dialog.items.currentItem()
        assert last is dialog.items.topLevelItem(count - 1)
        assert dialog.about.text() == explained(last) and not dialog.use.isEnabled()
        # Use can't keep the focus on a disabled row. The list takes it.
        dialog.items.point_at(dialog.items.topLevelItem(0))
        dialog.use.setFocus()
        assert dialog.use.hasFocus()
        dialog.items.point_at(last)
        assert dialog.search.hasFocus()
        assert dialog.isVisible()
        assert bag == {i["item_name"]: i["quantity"] for i in db.get_all_items()}
        search(dialog, "xspeed")
        assert dialog.use.isEnabled()
        # A profile switch or save recovery can invalidate the dialog while
        # the reviewer still has the same companion and wild Pokémon.
        with patch.object(db, "identity_token", return_value=object()):
            press(dialog, Qt.Key.Key_1, Qt.Key.Key_Return)
        assert not dialog.isVisible() and db.get_item("x-speed")["quantity"] == 2
        with patch.dict(s.settings.config, {"controls.shortcut_labels": "hide_both"}):
            dialog = open_picker()
        assert dialog.use.isDefault()
        search(dialog, "flame plate")
        # Two slow clicks, on different parts of the row
        place = dialog.items.visualItemRect(dialog.items.topLevelItem(0)).center()
        for x in (60, 300):
            assert dialog.isVisible()
            place.setX(x)
            QTest.mouseClick(
                dialog.items.viewport(), Qt.MouseButton.LeftButton, pos=place
            )
            QTest.qWait(app.doubleClickInterval() + 50)
        assert not dialog.isVisible()
        assert main.held_item == db.get_main_pokemon()["held_item"] == "flame-plate"
        assert db.get_item("flame-plate")["quantity"] == 1
        dialog = open_picker()
        # What it holds is beside the button, and makes room for the hint.
        note = dialog.note
        assert note.text == note.held == "Holding Flame Plate"
        assert note.geometry().right() < dialog.use.x(), (
            note.geometry(),
            dialog.use.geometry(),
        )
        first = dialog.items.topLevelItem(0)
        press(dialog, Qt.Key.Key_1)
        assert note.again and note.text != note.held, first.text(1)
        press(dialog, Qt.Key.Key_Down)
        assert not note.again and note.text == note.held
        # There is nothing above the search field and no other text.
        labels = [w.text() for w in dialog.findChildren(QLabel) if w.isVisible()]
        assert labels == [dialog.about.text(), dialog.page_label.text()], labels
        assert dialog.search.y() < 2 * dialog.SHADOW
        assert not any(b.text() == "Cancel" for b in dialog.findChildren(QPushButton))
        # What it holds is the first row of the second page.
        plus = Qt.Key.Key_Plus
        press(dialog, plus)
        row = dialog.items.topLevelItem(0)
        assert dialog.page == 1 and row is dialog.items.currentItem()
        assert (row.text(1), row.text(3)) == ("Flame Plate", "Equipped")
        assert dialog.use.text() == "Unequip" and dialog.use.isEnabled()
        assert row.text(2) == "×1"  # There is one more in the bag.
        # Its name finds it too, and says what it does.
        search(dialog, "flame plate")
        row = dialog.items.topLevelItem(0)
        assert len(dialog.matches) == 1 and row.text(3) == "Equipped"
        assert "Fire-type" in dialog.about.text(), dialog.about.text()
        # The same number twice takes it off. Nothing is lost and no turn is spent.
        press(dialog, Qt.Key.Key_1)
        assert dialog.note.text == "Press again to unequip" and main.held_item
        from Ankimon.battle_loop import _state

        engine = SimpleNamespace(
            _ankimon_main_individual_id=main.individual_id,
            user=SimpleNamespace(active=SimpleNamespace(item="flameplate")),
        )
        with patch.object(_state, "new_state", engine):
            press(dialog, Qt.Key.Key_1)
        assert engine.user.active.item is None
        assert not dialog.isVisible() and s.tracker.cards_battle_round == round_cards
        assert main.held_item is None and not db.get_main_pokemon()["held_item"]
        assert db.get_item("flame-plate")["quantity"] == 2
        dialog = open_picker()
        assert dialog.note.text == ""
        assert not any(c.action == "equipped" for c in dialog.choices)
        # The last copy went out of the bag when it was equipped. It comes back whole.
        db.save_item(None, "metal-coat", 1, category_id=19, cost=2000)
        dialog.reject()
        for equipped in ("metal-coat", None):
            dialog = open_picker()
            search(dialog, "metal coat")
            press(dialog, Qt.Key.Key_1, Qt.Key.Key_1)
            assert main.held_item == equipped == db.get_main_pokemon()["held_item"]
            assert bool(db.get_item("metal-coat")) == (equipped is None)
        assert db.get_item("metal-coat")["category_id"] is not None
        # A Pokémon that changed in the meantime keeps its item.
        db.save_item(None, "metal-coat", 2, category_id=19, cost=2000)
        dialog = open_picker()
        search(dialog, "metal coat")
        press(dialog, Qt.Key.Key_1, Qt.Key.Key_1)
        dialog = open_picker()
        search(dialog, "metal coat")
        stored = db.get_main_pokemon()
        db.save_main_pokemon({**stored, "held_item": "leftovers"})
        press(dialog, Qt.Key.Key_1, Qt.Key.Key_1)
        assert db.get_main_pokemon()["held_item"] == "leftovers"
        assert db.get_item("metal-coat")["quantity"] == 1
        db.save_main_pokemon(stored)
    return (
        "reviewer_item_pages",
        True,
        "typing, 1–0, − and +, outside click, heal, equip",
    )


def check_reviewer_item_priority(d, app, db, pc, pool):
    """The first shortcut adapts on open. Filtering preserves the same priorities."""
    from unittest.mock import patch

    from Ankimon.pyobj.battle_items import BattleItemsDialog, _battle_items
    from Ankimon.singletons import get_item_window
    from harness.fixtures import build_pokemon

    bag = get_item_window()
    main = build_pokemon(
        {"species": "Espeon", "level": 52, "moves": ["Psychic", "Growl"]}
    )
    enemy = build_pokemon({"species": "Pidgey"})
    stacks = {
        "Potion": 8,
        "berry-juice": 1,
        "super-potion": 3,
        "hyper-potion": 1,
        "max-potion": 2,
        "choice-band": 1,
        "choice-specs": 2,
        "twisted-spoon": 1,
        "smoke-ball": 1,
        "leftovers": 1,
        "black-sludge": 1,
        "life-orb": 1,
        "expert-belt": 1,
        "revive": 1,
        "oran-berry": 1,
        "Psychic-Gem": 1,
    }

    def inventory():
        return [{"item": k, "quantity": q, "type": None} for k, q in stacks.items()]

    def order(damage):
        main.current_hp = main.hp = main.max_hp - damage
        before = deepcopy((main.to_dict(), enemy.to_dict()))
        choices = _battle_items(bag, main, enemy)
        assert before == (main.to_dict(), enemy.to_dict())
        held = (main.held_item or "").lower()
        equipped = [c for c in choices if c.action == "equipped"]
        assert [c.key.lower() for c in equipped] == ([held] if held else [])
        if held:
            assert choices.index(equipped[0]) == 10 and equipped[0].quantity == 2
            choices.remove(equipped[0])
        assert sorted(c.key for c in choices) == sorted(k for k in stacks if k != held)
        assert [c.usable for c in choices] == sorted(
            (c.usable for c in choices), reverse=True
        )
        return [c.key for c in choices if c.usable]

    with patch.object(bag, "read_items_file", side_effect=inventory):
        assert order(4)[:4] == ["Potion", "leftovers", "choice-specs", "twisted-spoon"]
        assert order(50)[0] == "super-potion"
        assert order(89)[0] == "hyper-potion"
        full = order(0)
        assert full[:3] == ["choice-specs", "life-orb", "twisted-spoon"]
        assert not any("potion" in key.lower() for key in full)
        with (
            patch.object(d.services, "main_pokemon", main),
            patch.object(d.services, "enemy_pokemon", enemy),
        ):
            dialog = BattleItemsDialog(bag, d.aqt.mw)
            for key, hint in (
                ("choice-specs", "↑ Sp. Atk"),
                ("twisted-spoon", "↑ Psychic"),
            ):
                dialog.search.setText(key)
                row = dialog.items.topLevelItem(0)
                assert row.text(3) == hint, row.text(3)
            for key in ("oran-berry", "Psychic-Gem"):
                dialog.search.setText(key)
                row = dialog.items.topLevelItem(0)
                assert row.isDisabled() and row.text(3) == "Unavailable"
                why = dialog.tr_text("item_effect_unavailable")
                assert dialog.about.text() == why
                assert not dialog.use.isEnabled()
            dialog.reject()
            dialog.deleteLater()
        main.held_item = "Choice-Specs"
        held = order(0)
        assert "choice-specs" not in held
        assert held[:2] == ["leftovers", "smoke-ball"]  # Avoid suggesting a downgrade.
        # Holding one Smoke Ball or Berry Juice doesn't use up the others.
        for key, action in (("smoke-ball", "escape"), ("berry-juice", "heal")):
            main.held_item = key
            main.current_hp = main.hp = 1
            rows = [c for c in _battle_items(bag, main, enemy) if c.key == key]
            assert [c.action for c in rows] == [action, "equipped"], rows
            assert rows[0].usable and rows[0].quantity == stacks[key]
            assert rows[1].quantity == 0
        main.held_item = None
        enemy.ability = "Shadow Tag"
        assert order(89)[0] == "smoke-ball"
        main.ability = "Run Away"
        assert order(89)[0] == "hyper-potion"
        del stacks["hyper-potion"], stacks["max-potion"]
        assert order(89)[0] == "super-potion"  # No item can cover the full deficit.
        enemy.type = ["Poison"]
        vulnerable = order(0)
        assert vulnerable.index("expert-belt") < vulnerable.index("smoke-ball")
        enemy.type = ["Dark"]
        main.attacks.append("unknown-move")
        assert order(0)[:2] == ["leftovers", "smoke-ball"]  # Resists Psychic.
        main.type = ["Poison"]
        assert order(4)[1] == "black-sludge"
        main.attacks = ["Tackle"]
        assert order(0)[0] == "choice-band"

        with (
            patch.object(d.services, "main_pokemon", main),
            patch.object(d.services, "enemy_pokemon", enemy),
        ):
            dialog = BattleItemsDialog(bag, d.aqt.mw)
            main.current_hp = 1
            dialog.search.setText("potion")
            assert not dialog.use.isEnabled()  # Snapshot was at full HP.
            dialog.search.clear()
            assert dialog.matches[0].key == "choice-band"
            dialog.search.setText("choice-specs")
            assert dialog.items.topLevelItem(0).text(3) == "Equip"  # Tackle only.
            dialog.reject()
            dialog.deleteLater()
    return (
        "reviewer_item_priority",
        True,
        "heal size, move boosts, resistance, traps, disabled rows",
    )


CHECKS = [
    check_rename,
    check_make_favorite,
    check_catch_grows_collection,
    check_update_channel,
    check_update_dialog_git_mode,
    check_flee_from_game_menu,
    check_reviewer_shortcuts,
    check_catch_key_saves_a_duplicate,
    check_reviewer_battle_actions,
    check_reviewer_item_pages,
    check_reviewer_item_priority,
    check_party_add_remove,
    check_party_drag_drop,
    check_pc_fits_1024x768,
]


def _boot():
    from harness.real_driver import RealDriver
    from harness.fixtures import seed_db
    from PyQt6.QtWidgets import QApplication

    d = RealDriver(first_run=True, first_encounter=True)
    import Ankimon.singletons as S  # import AFTER boot (RealDriver sets up the path)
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
    pool = [
        r[0]
        for r in db.execute(
            "SELECT individual_id FROM captured_pokemon WHERE is_main = 0"
        ).fetchall()
    ]
    results = []
    for chk in CHECKS:
        db_events = d.events.drain()  # clear before
        try:
            name, ok, detail = chk(d, app, db, pc, pool)
        except Exception as e:
            name, ok, detail = (
                chk.__name__,
                False,
                "raised %s: %s" % (type(e).__name__, e),
            )
        errs = [
            e
            for e in d.events.drain()
            if isinstance(e, dict) and e.get("type") == "error"
        ]
        if errs:
            ok = False
            detail += " | ERROR event: %s" % (
                errs[0].get("message") or errs[0].get("exception")
            )
        results.append((name, ok, detail))
        if verbose:
            print("  [%s] %-32s %s" % ("PASS" if ok else "FAIL", name, detail))
    n_ok = sum(1 for _, ok, _ in results if ok)
    if verbose:
        print(
            "\nfeature_check: %d/%d features behave as intended" % (n_ok, len(results))
        )
    return results


if __name__ == "__main__":
    res = run()
    sys.exit(0 if all(ok for _, ok, _ in res) else 1)
