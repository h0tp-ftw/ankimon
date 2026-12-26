import copy
import json
from html import escape
from typing import Union

from anki.hooks import wrap
from aqt.reviewer import Reviewer
from aqt.utils import tr

from .reviewer_notifications import (
    first_times,
    reviewer_popups_muted,
    reviewer_tooltip as tooltip,
)
from .services import services
from .shortcut_conflicts import find_shortcut_conflict
from .singletons import (
    enemy_pokemon,
    main_pokemon,
    ankimon_tracker_obj,
    get_test_window,
    reviewer_obj,
)
from .functions.encounter_functions import (
    get_auto_battle_setting,
    new_pokemon,
    toggle_auto_battle_override,
)
from .functions.encounter_persistence import changes_encounter
from .texts import _bottomHTML_template

# Developer-mode gate (detects "dev_"/"_dev" in the profile or trainer name).
# Guards the dev-only test-encounter hotkey ('0'); default-off so it stays hidden.
from .utils import is_dev_mode


_collected_pokemon_ids = set()

# === TEAM CYCLING STATE ===
_team_cycle_index = 0
_team_cycle_pokemon_ids = []  # cache of the first N team member ids


def _tell(message):
    """Show a tooltip, unless the player turned pop-ups off. Onigiri puts its own
    function in place of ``tooltip`` in this module, and that one doesn't ask."""
    if not reviewer_popups_muted():
        tooltip(message)


def _team_cycle_count():
    """Rotation size from settings (default 3), via the service seam."""
    try:
        return int(services.settings.get("controls.team_cycle_count", 3))
    except Exception:
        return 3


def get_team_pokemon_list():
    """Load the first N team member individual_ids from the DB (seam: services.db)."""
    global _team_cycle_pokemon_ids
    try:
        db = services.db
        team_data = db.get_team()  # list of dicts with 'individual_id'
        cycle_count = _team_cycle_count()
        _team_cycle_pokemon_ids = [
            entry.get("individual_id")
            for entry in team_data[:cycle_count]
            if entry.get("individual_id")
        ]
        return _team_cycle_pokemon_ids
    except Exception as e:
        print(f"Error loading team pokemon from database: {e}")
        return []


def get_pokemon_from_collection(individual_id):
    """Load a full pokemon record from the DB by individual_id (seam: services.db)."""
    try:
        db = services.db
        return db.get_pokemon(individual_id)
    except Exception as e:
        print(f"Error loading pokemon {individual_id} from database: {e}")
        return None


def cycle_team_pokemon():
    """Cycle the active (main) pokemon to the next team slot and repaint the HUD."""
    global _team_cycle_index, _team_cycle_pokemon_ids

    try:
        from .functions.update_main_pokemon import (
            _apply_loaded_hp,
        )
        from .functions.hp_recovery import (
            USER_ACTION_WAIT_MS,
            credit_rest,
            swap_heals,
        )

        cycle_count = _team_cycle_count()
        if cycle_count <= 1:
            _tell("Team cycling is disabled (set rotation limit > 1 in Team Select)")
            return

        team_ids = get_team_pokemon_list()
        if not team_ids or len(team_ids) < 2:
            _tell("Not enough team members to cycle (need at least 2)")
            return

        # Sync the cycle index to the active pokemon's slot so a swap made
        # outside this hotkey (Team Select / PC) still advances to the member
        # *after* the current one. Fall back to the running index (with a bounds
        # check) when the active pokemon is not among the cycled team slots.
        active_id = getattr(main_pokemon, "individual_id", None)
        try:
            _team_cycle_index = team_ids.index(active_id)
        except ValueError:
            if _team_cycle_index >= len(team_ids):
                _team_cycle_index = 0

        _team_cycle_index = (_team_cycle_index + 1) % len(team_ids)
        next_id = team_ids[_team_cycle_index]

        pokemon_data = get_pokemon_from_collection(next_id)
        if not pokemon_data or not pokemon_data.get("id"):
            _tell("Invalid pokemon data")
            return
        if str(active_id) == str(next_id):
            return
        # The incoming Pokémon has been resting on the bench.
        pokemon_data = credit_rest(
            services.db,
            pokemon_data,
            getattr(services, "logger", None),
            getattr(services, "settings", None),
        )

        try:
            from .functions.pokedex_functions import (
                search_pokedex_by_id,
                search_pokedex,
            )

            pokemon_name = pokemon_data.get("name")
            if not pokemon_name:
                pokemon_name = search_pokedex_by_id(pokemon_data.get("id", 1))
                pokemon_data["name"] = pokemon_name

            # search_pokedex returns [] (not None) when the name is unknown.
            # base_stats must be a dict with an "hp" key, or update_stats ->
            # calculate_max_hp would raise on base_stats["hp"] AFTER partially
            # mutating main_pokemon. Guard before touching main_pokemon.
            base_stats = search_pokedex(pokemon_name, "baseStats")
            if not isinstance(base_stats, dict) or "hp" not in base_stats:
                _tell(f"Error: base stats not found for {pokemon_name}")
                return
            pokemon_data["base_stats"] = base_stats

            # The mutable main singleton is about to represent another
            # individual. The pending faint belongs to the previous one.
            from .battle_loop import (
                _cancel_main_faint_deferral,
                mark_swap_turn_lost,
                outgoing_hp_for_swap,
                publish_active_hp,
            )

            outgoing_id = getattr(main_pokemon, "individual_id", None)
            if outgoing_id and services.db.get_main_pokemon():
                if not services.db.update_pokemon_current_hp(
                    str(outgoing_id),
                    outgoing_hp_for_swap(main_pokemon),
                    wait_ms=USER_ACTION_WAIT_MS,
                ):
                    _tell("Could not save the active Pokémon; switch cancelled.")
                    return

            from .pyobj.pokemon_obj import bench_outgoing, with_session_status

            incoming = copy.copy(main_pokemon)
            # The outgoing Pokémon is benched only once the switch is saved.
            incoming.update_stats(bench=False, **with_session_status(pokemon_data))
            # Apply the incoming row's saved HP to the runtime battle object.
            _apply_loaded_hp(incoming, pokemon_data)
            if swap_heals(getattr(services, "settings", None)):
                # Classic swap rule: the incoming Pokémon arrives fully healed.
                incoming.hp = incoming.current_hp = incoming.max_hp
                incoming.battle_status = "fighting"
            incoming.reset_bonuses()

            # to_dict() carries no rest clock, so the save keeps the stored one.
            # Starting a new clock here would drop the part of an HP this
            # Pokémon has already rested for.
            if not services.db.save_main_pokemon(incoming.to_dict()):
                _tell("Could not save the selected Pokémon; switch cancelled.")
                return
            _cancel_main_faint_deferral()
            bench_outgoing(main_pokemon)
            main_pokemon.__dict__.update(incoming.__dict__)
            # Swapping straight back returns to a battle that kept the old HP.
            publish_active_hp(main_pokemon)
            mark_swap_turn_lost()
        except Exception as e:
            print(f"Error updating pokemon: {e}")
            _tell(f"Error switching pokemon: {e}")
            return

        # Repaint immediately through the HUD's single repaint entry point.
        try:
            reviewer_obj.refresh_hud()
        except Exception as e:
            print(f"Error updating HUD: {e}")

        pkmn_name = pokemon_data.get("nickname") or pokemon_data.get("name", "Unknown")
        pkmn_level = pokemon_data.get("level", "?")
        # main_pokemon now holds the switched-in Pokémon (update_stats above), so
        # its display_name gives the localized species / regional-form name and
        # honours a genuinely custom nickname.
        display_name = getattr(main_pokemon, "display_name", None) or pkmn_name
        try:
            switch_msg = services.translator.translate(
                "switched_pokemon", pokemon_name=display_name, level=pkmn_level
            )
        except Exception:
            switch_msg = f"Switched to {display_name}! Lv {pkmn_level}"

        # The HUD refresh above only repaints the bottom-of-reviewer bars —
        # the separate Ankimon Window popup has its own sprite/name label and
        # message box, and was never told a swap happened, so it kept showing
        # the pokemon (and battle text) from before the cycle. Routes the
        # switch message into the window's own message box rather than
        # leaving it to the floating Anki tooltip below — with the window
        # open the two used to visually overlap/compete for the same
        # on-screen space.
        shown_in_window = False
        try:
            from .functions.drawing_utils import show_in_ankimon_window

            shown_in_window = show_in_ankimon_window(switch_msg)
        except Exception as e:
            print(f"Error updating Ankimon Window: {e}")

        # Only float the tooltip when the window did NOT take the message —
        # otherwise the same sentence appears twice at once, which is the
        # overlap show_in_ankimon_window() exists to remove.
        if not shown_in_window:
            _tell(switch_msg)

    except Exception as e:
        print(f"Unexpected error: {e}")
        import traceback

        traceback.print_exc()
        _tell(f"Error: {str(e)}")


def set_collected_ids(ids):
    global _collected_pokemon_ids
    _collected_pokemon_ids = ids


def catch_shortcut_function():
    if enemy_pokemon.hp < 1:
        from .hook_registry import CatchPokemonHook

        CatchPokemonHook(_collected_pokemon_ids)
    else:
        if get_auto_battle_setting(services.settings) == 0:
            # Auto-battle disabled - show the original message
            _tell("Throw a ball from Items, or catch it once it faints.")
        else:
            # Auto-battle enabled - toggle override
            toggle_auto_battle_override("catch")


def defeat_shortcut_function():
    if enemy_pokemon.hp < 1:
        from .hook_registry import DefeatPokemonHook

        DefeatPokemonHook()
    else:
        if get_auto_battle_setting(services.settings) == 0:
            # Auto-battle disabled - show the original message
            _tell("Wild pokemon has to be fainted to defeat it!")
        else:
            # Auto-battle enabled - toggle override
            toggle_auto_battle_override("defeat")


def flee_menu_function():
    """Queue (or cancel) fleeing from the wild Pokemon on the next battle turn.

    The flee itself happens in battle_loop.on_review_card, so the player still
    has to answer cards to reach the next encounter.
    """
    translate = services.translator.translate
    enemy = services.enemy_pokemon
    tracker = services.tracker
    if enemy.hp < 1:
        _tell(translate("flee_enemy_fainted"))
        return
    name = enemy.display_name or enemy.name
    if not tracker.flee_requested:
        from .poke_engine_hooks.patches.abilities import traps_player
        from .localized_text import ability_name

        if traps_player(enemy, services.main_pokemon):
            _tell(
                translate(
                    "flee_trapped",
                    pokemon_name=name,
                    ability=ability_name("shadowtag", "Shadow Tag"),
                )
            )
            return
    tracker.flee_requested = not tracker.flee_requested
    key = "flee_queued" if tracker.flee_requested else "flee_cancelled"
    refresh_battle_buttons()
    _say_flee(translate(key, pokemon_name=name))


def _say_flee(message):
    """The Flee button shows that it is queued, so say it only the first times."""
    from aqt import mw

    reviewing = getattr(mw, "state", None) == "review"
    if reviewing and _button_mode != "disabled" and not first_times("flee", 3):
        return
    if reviewing and services.settings.get("gui.reviewer_text_message_box"):
        from .functions.drawing_utils import show_message

        show_message(message, "#F0B27A")
    else:
        _tell(message)


def team_cycle_shortcut_function():
    """Callback for the team-cycle hotkey."""
    cycle_team_pokemon()


@changes_encounter
def test_encounter_shortcut_function():
    """Dev-only hotkey (0): trigger a new pokemon encounter immediately."""
    if is_dev_mode():
        new_pokemon(
            enemy_pokemon,
            get_test_window(),
            ankimon_tracker_obj,
            reviewer_obj,
            update_hud=True,
        )
        _tell("New encounter triggered (Test Hotkey 0)")


# The wrappers are installed once and read the latest settings on each call.
# "defeat" and "catch" are shared with Flee and Items. The two "only" keys do
# nothing else, and are empty until the player chooses them.
_current_keys = {
    "catch": "6",
    "defeat": "5",
    "team_cycle": "9",
    "catch_only": "",
    "defeat_only": "",
}
_original_shortcutkeys_wrapped = False
_ui_hooks_installed = False
_button_mode = "disabled"
_last_button_state = None


def _battle_actions_active():
    # Disabled hides the bar only. The shortcuts follow the same battle state.
    return _button_mode != "legacy" and services.enemy_pokemon.hp > 0


def _flee_or_defeat():
    if _battle_actions_active():
        flee_menu_function()
    else:
        defeat_shortcut_function()


def _items_or_catch():
    if _battle_actions_active():
        services.ui.show_battle_items()
    else:
        catch_shortcut_function()


def _add_more_actions(reviewer, menu):
    """Keep per-encounter overrides available even while the bar shows Flee and Items."""
    from .functions.encounter_functions import get_auto_battle_override

    alive = services.enemy_pokemon.hp > 0
    automatic = bool(get_auto_battle_setting(services.settings))
    override = get_auto_battle_override()
    encounter = getattr(services.enemy_pokemon, "_ankimon_encounter_token", None)
    translate = services.translator.translate

    def trigger(callback):
        # Auto-advance can change the target while the menu is open.
        enemy = services.enemy_pokemon
        if (
            getattr(enemy, "_ankimon_encounter_token", None) is not encounter
            or (enemy.hp > 0) != alive
        ):
            return
        if reviewer is not None and getattr(reviewer, "mw", None) is not None:
            if reviewer.mw.state != "review":
                return
            reviewer.mw.activateWindow()
            reviewer.web.setFocus()
        callback()

    # Anki binds 5 and 6 to audio controls by default. Its last binding wins.
    # Keep those actions clickable without advertising keys we have taken over.
    for action in menu.actions():
        if action.shortcut().toString().lower() in _current_keys.values():
            action.setShortcut("")
    menu.addSeparator()
    for name, callback in (
        ("defeat", defeat_shortcut_function),
        ("catch", catch_shortcut_function),
    ):
        label = f"reviewer_{name}_at_zero" if alive else f"reviewer_{name}"
        action = menu.addAction(translate(label))
        action.setEnabled(not alive or automatic)
        if alive and automatic:
            action.setCheckable(True)
            action.setChecked(override == name)
        action.triggered.connect(lambda checked=False, fn=callback: trigger(fn))


def _button_state() -> tuple[bool, bool, bool]:
    return (
        _button_mode != "disabled",
        _battle_actions_active(),
        bool(services.tracker.flee_requested),
    )


def refresh_battle_buttons() -> None:
    """Push only state transitions to Anki's long-lived bottom webview."""
    global _last_button_state
    if not _ui_hooks_installed:
        return
    from aqt import mw

    bottom = getattr(mw, "bottomWeb", None)
    if getattr(mw, "state", None) != "review" or bottom is None:
        return
    state = _button_state()
    if state != _last_button_state:
        try:
            bottom.eval(f"window.ankimonSetActions?.(...{json.dumps(state)});")
        except RuntimeError:
            # Qt may have destroyed the bottom webview during reviewer teardown.
            return
        _last_button_state = state


def _button_keys():
    """The key for each button. An action's own key comes before the shared one."""
    keys = _current_keys
    return {
        "flee": keys["defeat"],
        "items": keys["catch"],
        "defeat": keys["defeat_only"] or keys["defeat"],
        "catch": keys["catch_only"] or keys["catch"],
        "team_cycle": keys["team_cycle"],
    }


def _shortcut_labels():
    from .pyobj.settings import shortcut_labels_visible

    if not shortcut_labels_visible("reviewer"):
        return {}
    return {name: key.title() for name, key in _button_keys().items() if key}


def _shortcut_titles():
    return {
        name: tr.actions_shortcut_key(val=key) if key else ""
        for name, key in _button_keys().items()
    }


def _resolve_team_cycle_key(team_cycle_shortcut):
    """4th-arg default: read controls.team_cycle_key via services.settings.

    Lets base's unmodified 3-arg setup_reviewer_ui() call keep working (the key
    comes from settings) while the settings-aware 4-arg call passes it explicitly.
    """
    if team_cycle_shortcut is not None:
        return str(team_cycle_shortcut).lower()
    try:
        return str(services.settings.get("controls.team_cycle_key", "9")).lower()
    except Exception:
        return "9"


def _warn_skipped_shortcuts(keys):
    warned = getattr(services, "_warned_shortcut_conflicts", None)
    if warned is None:
        warned = set()
        services._warned_shortcut_conflicts = warned
    fresh = [k for k in keys if k.casefold() not in warned]
    if not fresh:
        return
    warned.update(k.casefold() for k in fresh)
    joined = ", ".join(k.upper() for k in fresh)
    msg = f"Ankimon skipped battle shortcut {joined} because Anki already uses it."
    log = getattr(services, "logger", None)
    if log is not None and hasattr(log, "log"):
        log.log("warning", msg)
    else:
        print(msg)
    try:
        _tell(msg)
    except Exception:
        pass


def setup_reviewer_ui(
    catch_shortcut: str,
    defeat_shortcut: str,
    reviewer_buttons: Union[bool, str],
    team_cycle_shortcut: str = None,
):
    """Install reviewer hotkeys / bottom-bar buttons.

    Idempotent: the Reviewer method wrapping happens once and stores the pristine
    methods as ``Reviewer._ankimon_orig_*`` (the reload-teardown contract shared
    with the reloader). Repeat calls (e.g. saving settings) only refresh
    ``_current_keys`` and button visibility.
    """
    from aqt import gui_hooks
    from .pyobj.settings import reviewer_button_mode

    global _button_mode, _original_shortcutkeys_wrapped, _ui_hooks_installed

    _button_mode = reviewer_button_mode(reviewer_buttons)
    old_keys = _current_keys.copy()
    _current_keys["catch"] = str(catch_shortcut).lower()
    _current_keys["defeat"] = str(defeat_shortcut).lower()
    _current_keys["team_cycle"] = _resolve_team_cycle_key(team_cycle_shortcut)
    for name in ("catch_only", "defeat_only"):
        key = services.settings.get(f"controls.{name}_key", "")
        _current_keys[name] = str(key or "").lower()
    services._warned_shortcut_conflicts = set()

    if not _original_shortcutkeys_wrapped:
        # Reload-teardown contract: capture the pristine method once, and always
        # wrap the pristine version — never an already-wrapped copy. A module
        # re-exec (add-on reload) resets _original_shortcutkeys_wrapped while the
        # Reviewer class persists with the previous boot's wrapper installed, so
        # restore the pristine first; otherwise wrap() below would stack a second
        # layer and every Ankimon shortcut would fire twice.
        if hasattr(Reviewer, "_ankimon_orig_shortcutKeys"):
            Reviewer._shortcutKeys = Reviewer._ankimon_orig_shortcutKeys
        else:
            Reviewer._ankimon_orig_shortcutKeys = Reviewer._shortcutKeys

        def _shortcutKeys_wrap(self, _old):
            original = _old(self)
            # Resolve the action when the key is pressed. The same shortcuts
            # stay installed across many encounters in a single review.
            # Anki uses the last action on a key, so a key that only catches or
            # defeats wins over a shared one.
            shortcuts = [
                (_current_keys["catch"], _items_or_catch),
                (_current_keys["defeat"], _flee_or_defeat),
                (_current_keys["team_cycle"], lambda: team_cycle_shortcut_function()),
                (_current_keys["catch_only"], lambda: catch_shortcut_function()),
                (_current_keys["defeat_only"], lambda: defeat_shortcut_function()),
            ]
            if is_dev_mode():
                shortcuts.append(("0", lambda: test_encounter_shortcut_function()))
            main_window = getattr(self, "mw", None)
            if main_window is None:
                from aqt import mw as main_window
            state_shortcuts = getattr(main_window, "stateShortcuts", None) or ()
            kept = []
            skipped = []
            for key, handler in shortcuts:
                if not key:
                    continue
                if find_shortcut_conflict(
                    main_window, key, exclude_shortcuts=state_shortcuts
                ):
                    skipped.append(key)
                    continue
                kept.append((key, handler))
            if skipped:
                _warn_skipped_shortcuts(skipped)
            original.extend(kept)
            return original

        Reviewer._shortcutKeys = wrap(
            Reviewer._shortcutKeys, _shortcutKeys_wrap, "around"
        )
        _original_shortcutkeys_wrapped = True

    if not _ui_hooks_installed:
        gui_hooks.reviewer_will_show_context_menu.append(_add_more_actions)

        def _linkHandler_wrap(self, url, _old):
            command, _, height = url.partition(":")
            if command == "ankimon_resize":
                # Anki can hide the bar. It sets the height when it shows it again.
                # Onigiri hides it with a height of 0.
                web = self.bottom.web
                if getattr(web, "hidden", False) or web.maximumHeight() == 0:
                    return True
                if height.isdecimal():
                    # Onigiri undoes adjustHeightToFit, so its bar gets the exact height.
                    web.setFixedHeight(int(height))
                else:
                    web.adjustHeightToFit()
                return True
            if _button_mode == "disabled":
                return _old(self, url)
            if url == "ankimon_flee":
                if _battle_actions_active():
                    flee_menu_function()
            elif url == "ankimon_items":
                if _battle_actions_active():
                    services.ui.show_battle_items()
            elif url == "catch":
                if not _battle_actions_active():
                    catch_shortcut_function()
            elif url == "defeat":
                if not _battle_actions_active():
                    defeat_shortcut_function()
            elif url == "team_cycle":
                team_cycle_shortcut_function()
            else:
                return _old(self, url)
            # A click moves the focus to the bar, but key 8 is read by the card's page.
            from aqt import mw

            mw.reviewer.web.setFocus()
            return True

        def _bottomHTML_wrap(self, _old):
            global _last_button_state
            # Preserve Anki's own HTML (including other add-ons' changes).
            bottom = _old(self)
            _last_button_state = _button_state()
            translate = services.translator.translate
            titles = {name: escape(text) for name, text in _shortcut_titles().items()}
            return bottom + _bottomHTML_template % dict(
                actions=json.dumps(_last_button_state),
                keys=json.dumps(_shortcut_labels()).replace("<", "\\u003c"),
                flee=escape(translate("reviewer_flee")),
                flee_title=escape(translate("flee_menu_action")),
                items=escape(translate("reviewer_items")),
                battle_items=escape(translate("battle_items")),
                catch=escape(translate("reviewer_catch")),
                defeat=escape(translate("reviewer_defeat")),
                cycle_team=escape(translate("reviewer_cycle_team")),
                FleeKey=titles["flee"],
                ItemsKey=titles["items"],
                CatchKey=titles["catch"],
                DefeatKey=titles["defeat"],
                TeamCycleKey=titles["team_cycle"],
            )

        # Reload-teardown contract (same as _shortcutKeys above): capture the
        # pristine methods once and always wrap the pristine version. On a module
        # re-exec the Reviewer class keeps the previous wrappers, so restore the
        # originals before re-wrapping to avoid stacking a second layer.
        if hasattr(Reviewer, "_ankimon_orig_linkHandler"):
            Reviewer._linkHandler = Reviewer._ankimon_orig_linkHandler
        else:
            Reviewer._ankimon_orig_linkHandler = Reviewer._linkHandler
        if hasattr(Reviewer, "_ankimon_orig_bottomHTML"):
            Reviewer._bottomHTML = Reviewer._ankimon_orig_bottomHTML
        else:
            Reviewer._ankimon_orig_bottomHTML = Reviewer._bottomHTML

        Reviewer._linkHandler = wrap(Reviewer._linkHandler, _linkHandler_wrap, "around")
        Reviewer._bottomHTML = wrap(Reviewer._bottomHTML, _bottomHTML_wrap, "around")
        _ui_hooks_installed = True
    else:
        refresh_battle_buttons()
        _refresh_reviewer_keys(rebind=old_keys != _current_keys)


def _refresh_reviewer_keys(*, rebind):
    """Refresh hints on save, re-registering shortcuts only for a key remap."""
    from aqt import mw

    if getattr(mw, "state", None) != "review":
        return
    if rebind:
        mw.clearStateShortcuts()
        mw.setStateShortcuts(mw.reviewer._shortcutKeys())
    bottom = getattr(mw, "bottomWeb", None)
    if bottom is None:
        return
    try:
        bottom.eval(
            f"window.ankimonSetKeys?.({json.dumps(_shortcut_labels())}, {json.dumps(_shortcut_titles())});"
        )
    except RuntimeError:
        # The next bottom bar will pick up the labels in _bottomHTML.
        return
