import json
import os
import re

from aqt import gui_hooks, mw

from ..functions.create_css_for_reviewer import create_css_for_reviewer
from ..functions.create_gui_functions import (
    Battler,
    plain_hud_html,
    sprite_html,
    styled_hud_html,
)
from ..functions.hp_values import safe_hp_pair
from ..functions.iv_comparison import get_iv_total, is_better_iv_than_owned
from ..functions.pokemon_functions import find_experience_for_level
from ..localized_text import type_name
from ..pixel_theme import NOTCH, TYPES
from ..services import services

_BETTER_IV_BADGE_STYLED = (
    '<span id="better-iv-badge" class="better-iv-badge" '
    'title="Higher total IVs than your owned evolution line" '
    'aria-label="Better IVs">IV+</span>'
)
_BETTER_IV_BADGE_PLAIN = (
    '<span id="better-iv-badge" class="Ankimon better-iv-plain" '
    'title="Higher total IVs than your owned evolution line" '
    'aria-label="Better IVs">[IV+]</span>'
)
_BETTER_IV_CSS_STYLED = f"""
#ankimon-hud .better-iv-badge {{
    --step: 2px;
    display: inline-block;
    padding: 1px 5px;
    font-size: 11px;
    font-weight: 700;
    line-height: 14px;
    letter-spacing: 0.03em;
    color: var(--type-paper);
    background: var(--hp);
    clip-path: {NOTCH};
    text-shadow: none;
    box-shadow: none;
    vertical-align: middle;
    align-self: center;
}}
#ankimon-hud.night_mode .better-iv-badge {{
    color: var(--type-ink);
    background: var(--hp);
}}
"""
_BETTER_IV_CSS_PLAIN = """
#ankimon-hud .better-iv-plain { font-weight: 700; }
"""


def _inject_better_iv_badge(hud_html, styled):
    """Insert the better-IV badge into the wild Pokémon section without altering owned-ball logic."""
    if styled:
        name_line = '<div id="name-display" class="name-line">'
        if name_line in hud_html:
            owned_match = re.search(
                r'(<div id="name-display" class="name-line">\s*<img id="owned-indicator-badge"[^>]*>)',
                hud_html,
            )
            if owned_match:
                end = owned_match.end()
                return f"{hud_html[:end]} {_BETTER_IV_BADGE_STYLED}{hud_html[end:]}"
            return hud_html.replace(
                name_line, f"{name_line}{_BETTER_IV_BADGE_STYLED} ", 1
            )
        info_match = re.search(
            r'(<div id="enemy-details" class="side wild">.*?<div class="info">)',
            hud_html,
            flags=re.S,
        )
        if info_match:
            end = info_match.end()
            return (
                f"{hud_html[:end]}"
                f'<div id="name-display" class="name-line">{_BETTER_IV_BADGE_STYLED}</div>'
                f"{hud_html[end:]}"
            )
        enemy_match = re.search(r'<div id="enemy-details" class="side wild">', hud_html)
        if enemy_match:
            end = enemy_match.end()
            return (
                f"{hud_html[:end]}"
                f'<div class="stats"><div class="info">'
                f'<div id="name-display" class="name-line">{_BETTER_IV_BADGE_STYLED}</div>'
                f"</div></div>"
                f"{hud_html[end:]}"
            )
        return hud_html

    plain_name = re.search(
        r'(<div id="name-display" class="Ankimon">.*?)(</div>)',
        hud_html,
        flags=re.S,
    )
    if plain_name:
        return (
            f"{hud_html[: plain_name.start(2)]} {_BETTER_IV_BADGE_PLAIN}"
            f"{hud_html[plain_name.start(2) :]}"
        )
    plain_status = re.search(
        r'(<div id="pokestatus-container" class="Ankimon">.*?)(</div>)',
        hud_html,
        flags=re.S,
    )
    if plain_status:
        return (
            f"{hud_html[: plain_status.start(2)]} {_BETTER_IV_BADGE_PLAIN}"
            f"{hud_html[plain_status.start(2) :]}"
        )
    root_match = re.search(r'<div id="ankimon-hud"[^>]*>', hud_html)
    if root_match:
        end = root_match.end()
        return (
            f"{hud_html[:end]}"
            f'<div id="better-iv-container" class="Ankimon">{_BETTER_IV_BADGE_PLAIN}</div>'
            f"{hud_html[end:]}"
        )
    return hud_html


def _anki_night_mode():
    """Anki's resolved night-mode flag, or False if the theme layer is
    unavailable (older Anki, or a headless context without a theme manager).
    The HUD only uses it to pick a class, so degrading to light is harmless."""
    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:
        return False


class Reviewer_Manager:
    def __init__(self, settings_obj, main_pokemon, enemy_pokemon, ankimon_tracker):
        self.settings = settings_obj
        self.main_pokemon = main_pokemon
        self.enemy_pokemon = enemy_pokemon
        self.ankimon_tracker = ankimon_tracker
        self.life_bar_injected = False
        self._battle_messages = None
        self._sync_warning = None
        self.seconds = 0
        self.myseconds = 0
        # === PERFORMANCE STATE ===
        self._ownership_cache = {}  # {pokemon_id: bool} — cache HUD ownership DB reads
        self._last_state = None  # skip redundant HUD repaints when nothing changed
        self._hp_sync_key = None  # live HP already reconciled with the saved row
        self._hp_synced = False  # whether this repaint has saved the live HP
        self._listener_registered = (
            False  # JS keydown listener registered once per view
        )

        # Register the functions for the hooks. Reload safety (F31 registry-anchored
        # pattern, matching __init__.py's _review_card_handlers): the (hook, handler)
        # records live on the services registry, which survives a re-construction of
        # this manager. A rebuilt instance therefore removes the PREVIOUS instance's
        # handlers before appending its own — a self-only remove cannot, since a
        # bound method of a new instance never compares equal to the old one.
        _RECORD_ATTR = "_reviewer_hook_handlers"
        for _hook, _handler in getattr(services, _RECORD_ATTR, ()):
            try:
                _hook.remove(_handler)
            except (ValueError, AttributeError):
                pass
        _handlers = (
            (gui_hooks.reviewer_will_end, self.reviewer_reset_life_bar_inject),
            (gui_hooks.reviewer_did_answer_card, self.update_life_bar),
            # Anki announces a theme flip by toggling classes on <html>/<body>
            # (aqt.webview.on_theme_did_change); it never reloads the page.
            # That signal cannot cross the HUD's closed shadow boundary, so the
            # HUD has to repaint itself or it keeps the old palette until the
            # next answered card. The same hook covers an OS flip while Anki is
            # set to "Automatic" -- theme_manager fires it either way -- which
            # is what @media (prefers-color-scheme: dark) used to handle live.
            (gui_hooks.theme_did_change, self.refresh_hud),
        )
        for _hook, _handler in _handlers:
            _hook.append(_handler)
        setattr(services, _RECORD_ATTR, _handlers)

    def show_battle_message(self, message, color, position, period, lines=None):
        if getattr(mw, "state", None) != "review":
            return False
        active_window = mw.app.activeWindow()
        if active_window is not None and active_window is not mw:
            return False
        overlay = self.settings.get("gui.battle_log_position") == "overlay"
        if (
            self._battle_messages is not None
            and self._battle_messages.overlay != overlay
        ):
            self._clear_battle_messages()
        if self._battle_messages is None:
            from .reviewer_messages import ReviewerMessages

            if overlay:
                # A child of the card can float over its content without
                # reserving a row or covering the answer buttons.
                self._battle_messages = ReviewerMessages(mw.web, overlay=True)
            else:
                layout = mw.mainLayout
                index = layout.indexOf(mw.bottomWeb)
                if index < 0:
                    return False
                self._battle_messages = ReviewerMessages(layout.parentWidget())
                layout.insertWidget(index, self._battle_messages)
        self._battle_messages.display(message, color, position, period, lines)
        return True

    def _clear_battle_messages(self):
        if self._battle_messages is not None:
            self._battle_messages.hide()
            self._battle_messages.deleteLater()
            self._battle_messages = None

    def refresh_sync_warning(self):
        """Update only the warning strip, without a HUD repaint or a save read."""
        sync = getattr(services, "_save_sync", None)
        warning = None
        if (
            getattr(mw, "state", None) == "review"
            and sync is not None
            and services.db is not None
        ):
            warning = sync.out_of_sync_targets.get(services.db.db_path)
        if not warning:
            self._clear_sync_warning()
            return
        if self._sync_warning is None:
            from .sync_warning import SyncWarning

            # A row below the HUD, so the strip never covers card content, HP
            # bars or grading buttons, even in a narrow window.
            layout = mw.mainLayout
            index = layout.indexOf(mw.bottomWeb)
            if index < 0:
                return
            self._sync_warning = SyncWarning(
                layout.parentWidget(), lambda: sync.scan(manual=True)
            )
            layout.insertWidget(index, self._sync_warning)
            self._sync_warning.show()
        self._sync_warning.set_warning(*warning)

    def _clear_sync_warning(self):
        if self._sync_warning is not None:
            self._sync_warning.hide()
            self._sync_warning.deleteLater()
            self._sync_warning = None

    def reviewer_reset_life_bar_inject(self):
        """Clear per-session HUD state when the battle/review session ends."""
        self._clear_battle_messages()
        self._clear_sync_warning()
        self.life_bar_injected = False
        self._ownership_cache.clear()
        self._last_state = None
        self._hp_sync_key = None

        # The Ankimon Window popup keeps showing its last battle line (e.g.
        # "Oshawott used Tackle!") after the deck runs out and the review
        # session ends — nothing else tells it the battle is over. Clear it
        # so a fresh encounter (or a stale re-show) doesn't display leftover
        # text from the previous session.
        try:
            from ..utils import is_alive

            test_window = services.test_window
            if is_alive(test_window):
                test_window.last_message_text = ""
                if test_window.current_view == "battle":
                    # force_ bypasses the render debounce: this fires right
                    # after the turn's own display_battle() call, well inside
                    # the 50ms window, so a plain display_battle() would
                    # silently no-op and the stale text would stay on screen.
                    test_window.force_display_battle()
        except Exception:
            pass

    def invalidate_hud_cache(self):
        """Clear the per-encounter HUD perf caches so the next repaint rebuilds.

        Public entry point for external callers (e.g. a new wild encounter) that
        need the HUD to forget the previous Pokémon's ownership/state without
        reaching into these private attributes directly.
        """
        self._last_state = None
        self._hp_sync_key = None
        if isinstance(self._ownership_cache, dict):
            self._ownership_cache.clear()
        messages = getattr(self, "_battle_messages", None)
        if messages is not None:
            main = self.main_pokemon
            messages.new_opponent(healed=main.hp >= main.max_hp)

    def inject_life_bar(self, web_content, context):
        """This function is now a no-op. The HUD is injected via the Shadow DOM portal."""
        return web_content

    def refresh_hud(self):
        """Re-render the HUD against the live reviewer webview.

        Builds the tiny reviewer shim ``update_life_bar`` expects (an object with
        a ``.web``) from ``mw.reviewer`` and calls it. Guarded so a missing
        reviewer/webview — or no Anki at all (the agent harness uses a recording
        fake instead of this class) — is a silent no-op, not a crash. This is the
        single entry point battle_loop / encounter_functions use to repaint.

        NOTE: this also saves the live battle HP and updates the buttons, so callers
        on the battle path get both by routing through here.
        """
        self._hp_synced = False
        try:
            from aqt import mw

            class _ReviewerShim:
                pass

            shim = _ReviewerShim()
            shim.web = mw.reviewer.web
            self.update_life_bar(shim, 0, 0)
        except Exception:
            pass
        # update_life_bar does both of these too, but Onigiri's HUD puts its own function
        # in its place. Damage was then undone by a restart, and Flee and Items stayed
        # after the wild Pokémon fainted.
        try:
            if not self._hp_synced:
                self._sync_live_hp()
        except Exception:
            pass
        try:
            if mw.state == "review":
                from ..reviewer_ui import refresh_battle_buttons

                refresh_battle_buttons()
        except Exception:
            pass
        try:
            from ..singletons import show_ball_odds

            show_ball_odds()
        except Exception:
            pass

    def _resolve_addon_package(self):
        """Return the add-on package name for building /_addons/ media URLs."""
        try:
            addon_package = mw.addonManager.addonFromModule(__name__)
        except Exception:
            addon_package = None
        if not addon_package:
            # Fallback add-on folder names (AnkiWeb id / source checkout).
            try:
                folder = mw.addonManager.addonsFolder()
                for name in ["1908235722", "Ankimon"]:
                    if os.path.exists(os.path.join(folder, name)):
                        addon_package = name
                        break
            except Exception:
                pass
        return addon_package or "1908235722"

    def _persist_live_hp(self, individual_id, saved, hp, max_hp):
        """Write the live battle HP back to the DB so the HUD and item checks
        read the current value instead of a stale saved row.

        Called from ``_sync_live_hp`` after the live HP has been clamped and
        assigned back onto ``self.main_pokemon``. Only writes when the stored
        value actually differs, to avoid churn on every repaint. Any DB failure
        is non-fatal: the HUD still renders the live value, and the next turn
        retries the write.

        Returns True when the saved row now holds the live HP.
        """
        try:
            previous = saved.get("current_hp") if saved else None
            if previous is not None and not isinstance(previous, bool):
                try:
                    if int(previous) == int(hp):
                        return True
                except (TypeError, ValueError, OverflowError):
                    pass
            return (
                services.db.update_pokemon_current_hp(str(individual_id), int(hp))
                is True
            )
        except Exception as exc:
            if services.logger is not None:
                services.logger.log(
                    "error", f"Could not persist reviewer HP to database: {exc}"
                )
            return False

    def _live_hp_sync_key(self, individual_id):
        """Identify the live HP together with this connection's last write.

        While the key is unchanged since a repaint that reconciled the saved
        row, nothing has moved on either side, so the per-card repaint can skip
        the database. ``None`` (no id, or a database without ``write_token``)
        never matches, which keeps the read.
        """
        if not individual_id:
            return None
        try:
            token = services.db.write_token()
        except Exception:
            return None
        if not isinstance(token, tuple):
            return None
        main = self.main_pokemon
        return (
            token,
            str(individual_id),
            getattr(main, "current_hp", None),
            getattr(main, "hp", None),
            getattr(main, "max_hp", None),
        )

    def _sync_live_hp(self):
        """Clamp the live HP and save it, if it or the saved row has changed.

        Returns it with the maximum, or None if the active Pokémon has no valid HP."""
        self._hp_synced = True
        individual_id = getattr(self.main_pokemon, "individual_id", None)
        sync_key = self._live_hp_sync_key(individual_id)
        hp_in_sync = sync_key is not None and sync_key == self._hp_sync_key
        saved = None
        if not hp_in_sync:
            try:
                saved = (
                    services.db.get_pokemon(str(individual_id))
                    if individual_id
                    else None
                )
            except Exception as exc:
                if services.logger is not None:
                    services.logger.log(
                        "error", f"Could not read reviewer HP from database: {exc}"
                    )

        if saved:
            # Only a base-stats maximum outranks the live one: a row without
            # base stats may hold legacy base HP in stats.hp. A row behind the
            # live level (a level-up not yet saved) would shrink max HP and cut
            # the fresh full heal, so the live max wins then too.
            max_hp = services.db._derived_max_hp(saved)
            try:
                if int(saved.get("level")) < int(self.main_pokemon.level):
                    max_hp = None
            except (AttributeError, TypeError, ValueError, OverflowError):
                pass
            if max_hp is None:
                max_hp = getattr(self.main_pokemon, "max_hp", None)
        else:
            max_hp = getattr(self.main_pokemon, "max_hp", None)
        try:
            main_max = int(max_hp)
        except (TypeError, ValueError, OverflowError):
            main_max = 1
        if main_max < 1:
            main_max = 1

        live_hp = getattr(self.main_pokemon, "current_hp", None)
        if live_hp is None:
            live_hp = getattr(self.main_pokemon, "hp", None)
        if live_hp is None and saved:
            live_hp = saved.get("current_hp")
        if isinstance(live_hp, bool) or live_hp is None:
            return None

        try:
            main_hp = max(0, min(int(live_hp), main_max))
        except (TypeError, ValueError, OverflowError):
            return None

        self.main_pokemon.max_hp = main_max
        self.main_pokemon.hp = main_hp
        self.main_pokemon.current_hp = main_hp

        if saved and individual_id:
            persisted = self._persist_live_hp(individual_id, saved, main_hp, main_max)
            # Keyed after the write, so the write itself does not invalidate it.
            self._hp_sync_key = (
                self._live_hp_sync_key(individual_id) if persisted else None
            )
        elif not hp_in_sync:
            self._hp_sync_key = None
        return main_hp, main_max

    def _wild_types(self):
        """The types the wild Pokémon has now, as (key, name in the player's language)."""
        types = getattr(self.enemy_pokemon, "type", None)
        try:
            from ..battle_loop import _state
            from ..poke_engine_hooks import current_wild_types

            types = current_wild_types(_state.new_state, self.enemy_pokemon)
        except Exception:
            pass
        if not isinstance(types, (list, tuple)):
            return ()
        keys = [str(name).lower() for name in types]
        # A broken save can hold something else, and the engine has "typeless".
        return tuple((key, type_name(key)) for key in keys if key in TYPES)

    def update_life_bar(self, reviewer, card, ease):
        # GUARD: only repaint on direct calls (refresh_hud / battle_loop pass
        # card=0, ease=0). The reviewer_did_answer_card hook fires with a real
        # Card object and a non-zero ease; those are handled by battle_loop's
        # refresh_hud() call, so short-circuit here to avoid a redundant repaint.
        if isinstance(ease, int) and ease != 0:
            return  # Hook from reviewer_did_answer_card
        if card is not None and not isinstance(card, int):
            return  # Hook received a Card object

        self.refresh_sync_warning()
        if self.enemy_pokemon is None or self.main_pokemon is None:
            self._last_state = None
            return

        enemy_hp, enemy_max_hp = safe_hp_pair(
            self.enemy_pokemon.hp, self.enemy_pokemon.max_hp
        )

        synced = self._sync_live_hp()
        if synced is None:
            if services.logger is not None:
                services.logger.log(
                    "error",
                    "Could not read reviewer HP from database: "
                    "Active Pokémon has invalid current_hp",
                )
            reviewer.web.eval("if(window.__ankimonHud) window.__ankimonHud.clear();")
            self._last_state = None
            return
        main_hp, main_max = synced

        # The bottom bar is independent of the HUD. Update it after saving HP
        # but before a hidden or cached HUD can skip the repaint.
        if getattr(mw, "state", None) == "review":
            from ..reviewer_ui import refresh_battle_buttons

            refresh_battle_buttons()

        # Hidden HUDs still need to save damage before another UI reloads HP.
        if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) == 3:
            reviewer.web.eval("if(window.__ankimonHud) window.__ankimonHud.clear();")
            self._last_state = None
            return

        main_hp, main_max_hp = safe_hp_pair(main_hp, main_max)

        # The Pokeball records a previous catch, including released or evolved
        # Pokemon. Keep exact form IDs and cache the result for this encounter.
        is_pokemon_owned = self._ownership_cache.get(self.enemy_pokemon.id)
        if is_pokemon_owned is None:
            is_pokemon_owned = False
            try:
                is_pokemon_owned = self.enemy_pokemon.id in services.db.get_caught_ids()
                self._ownership_cache[self.enemy_pokemon.id] = is_pokemon_owned
            except Exception:
                pass

        # Compare total IVs freshly against owned members of this evolution line
        # so the badge never carries over between encounters of the same species.
        enemy_iv_total = get_iv_total(getattr(self.enemy_pokemon, "iv", None))
        is_better_iv = (
            is_better_iv_than_owned(self.enemy_pokemon, services.db)
            if enemy_iv_total is not None
            else False
        )

        # Register keydown listener (8) to toggle HUD visibility. Called every
        # time because Anki reloads the webview on card switches; the JS itself
        # guards against duplicate listeners (window.ankimonKeyListener).
        reviewer.web.eval("""
            (function() {
                if (window.ankimonKeyListener) return;
                window.ankimonKeyListener = true;
                let originalParent = null;
                let hudHost = null;

                // In a text field, 8 is part of the answer. The path also finds
                // a field inside a shadow root.
                function isTyping(event) {
                    const field = event.composedPath()[0];
                    return field.isContentEditable || Boolean(field.closest?.(
                        'textarea, select, input:not([type=checkbox])' +
                        ':not([type=radio]):not([type=button])'
                    ));
                }

                document.addEventListener('keydown', function(event) {
                    if (event.key === '8' && !isTyping(event)) {
                        if (!hudHost) {
                            hudHost = document.getElementById('ankimon-hud-host');
                            if (hudHost) {
                                originalParent = hudHost.parentNode;
                            } else {
                                console.error('Ankimon: ankimon-hud-host not found.');
                                return;
                            }
                        }

                        // First time: render if not yet rendered
                        if (!window.__ankimonHudRendered && window.__ankimonHudData && window.__ankimonHud) {
                            window.__ankimonHud.update(window.__ankimonHudData.html, window.__ankimonHudData.css);
                            window.__ankimonHudRendered = true;
                            originalParent = hudHost.parentNode;
                            // Toggle visibility on first render
                            window.__ankimonHudHidden = !window.__ankimonHudHidden;
                            // If should be hidden, remove it from DOM
                            if (window.__ankimonHudHidden && originalParent) {
                                originalParent.removeChild(hudHost);
                            }
                        } else if (window.__ankimonHudRendered) {
                            // Already rendered, toggle visibility
                            window.__ankimonHudHidden = !window.__ankimonHudHidden;

                            // If showing (unhiding), update with latest data
                            if (!window.__ankimonHudHidden && window.__ankimonHudData && window.__ankimonHud) {
                                window.__ankimonHud.update(window.__ankimonHudData.html, window.__ankimonHudData.css);
                            }

                            // Toggle DOM visibility
                            if (hudHost.parentNode) {
                                hudHost.parentNode.removeChild(hudHost);
                            } else if (originalParent) {
                                originalParent.appendChild(hudHost);
                            }
                        }
                    }
                });
            })();
        """)

        # 2. State-based update check (avoid redundant eval() calls for HTML/CSS).
        def _boost_snapshot(pkmn):
            # Hashable snapshot of the stat boosts rendered into the HUD name
            # display; stat-only moves (Growl/Swords Dance) change these without
            # touching hp/status/xp, so they must be part of the repaint key.
            stages = getattr(pkmn, "stat_stages", None)
            if isinstance(stages, dict):
                return tuple(sorted(stages.items()))
            return None

        # A level-100 Pokémon's XP readout is derived from the cap setting, so
        # toggling it has to invalidate the repaint cache or "All Maxed!" and
        # the full bar outlive the setting until HP or XP next changes.
        xp_at_level_cap = (
            not self.settings.get("misc.remove_level_cap")
            and self.main_pokemon.level >= 100
        )

        wild_types = self._wild_types()
        current_state = (
            self.enemy_pokemon.id,
            enemy_hp,
            enemy_max_hp,
            self.enemy_pokemon.battle_status,
            self.main_pokemon.id,
            main_hp,
            main_max_hp,
            self.main_pokemon.battle_status,
            self.main_pokemon.xp,
            self.settings.get("gui.show_mainpkmn_in_reviewer"),
            self.settings.get("gui.gif_in_collection"),
            self.settings.get("gui.show_sprites_across_ankimon"),
            self.settings.get("gui.reviewer_image_gif"),
            self.settings.get("misc.language"),
            _boost_snapshot(self.enemy_pokemon),
            _boost_snapshot(self.main_pokemon),
            self.settings.get("gui.hud_styling", True),
            self.settings.get("gui.hud_player_sprite"),
            self.settings.get("gui.hud_enemy_sprite"),
            self.settings.get("gui.hud_xp_bar"),
            self.settings.get("gui.hud_xp_values"),
            self.settings.get("gui.hud_hp_bars"),
            self.settings.get("gui.hud_hp_text"),
            self.settings.get("gui.hud_pokemon_id"),
            self.settings.get("gui.hud_pokemon_gen"),
            self.settings.get("gui.hud_pokemon_gender"),
            # The symbol is rendered from these, and two encounters of the same
            # species can otherwise share every other value in this key.
            getattr(self.enemy_pokemon, "gender", None),
            getattr(self.main_pokemon, "gender", None),
            wild_types,
            self.settings.get("gui.hud_pokemon_lvl"),
            self.settings.get("gui.hud_pokemon_name"),
            self.settings.get("gui.hud_enemy_type"),
            self.settings.get("gui.hud_player_status_badge"),
            self.settings.get("gui.hud_enemy_status_badge"),
            self.settings.get("gui.hud_status_style"),
            self.settings.get("gui.hud_owned_indicator"),
            self.settings.get("battle.automatic_battle", 0),
            self.settings.get("gui.hud_enemy_shiny_indicator"),
            self.settings.get("gui.hud_player_shiny_indicator"),
            self.settings.get("gui.reviewer_text_message_box"),
            self.settings.get("gui.review_hp_bar_thickness"),
            self.settings.get("gui.xp_bar_location"),
            # Anki's theme drives a class on the HUD, so a theme flip has to
            # invalidate the repaint cache or the HUD keeps the old palette
            # until some other piece of state happens to change.
            _anki_night_mode(),
            xp_at_level_cap,
            enemy_iv_total,
            is_better_iv,
        )
        if self._last_state == current_state and card is not None:
            return  # No changes, skip update
        self._last_state = current_state

        image_format = "gif" if self.settings.get("gui.reviewer_image_gif") else "png"

        addon_package = self._resolve_addon_package()

        # 3. Serve sprites via the Anki media server (/_addons/...) instead of
        # inlining base64 — a large repaint-cost saving on every HUD refresh.
        def get_sprite_url(pkmn, side):
            try:
                abs_path = pkmn.get_sprite_path(side, image_format)
                norm = str(abs_path).replace("\\", "/")
                for marker in ("user_files/sprites/", "addon_sprites/pokemon/"):
                    idx = norm.find(marker)
                    if idx != -1:
                        return f"/_addons/{addon_package}/{norm[idx:]}"
            except Exception:
                pass
            return ""

        # The wild sprite is always the front one. The player's is the back one,
        # except for a GIF with "view main front" on, which is turned around.
        enemy_sprite = main_sprite = ""
        if self.settings.get("gui.hud_enemy_sprite"):
            enemy_sprite = sprite_html(
                get_sprite_url(self.enemy_pokemon, "front"),
                f'style="animation: ankimon-shake-normal {self.seconds}s ease;"',
            )
        layout = int(self.settings.get("gui.show_mainpkmn_in_reviewer"))
        if layout > 0 and self.settings.get("gui.hud_player_sprite"):
            front = self.settings.compute_special_variable("view_main_front") == -1
            main_sprite = sprite_html(
                get_sprite_url(self.main_pokemon, "front" if front else "back"),
                'class="force-flip"'
                if front
                else f'style="animation: ankimon-shake-flipped {self.myseconds}s ease;"',
            )

        enemy = Battler(
            self.enemy_pokemon,
            enemy_hp,
            enemy_max_hp,
            enemy_sprite,
            wild=True,
            owned=is_pokemon_owned,
            types=wild_types,
        )
        main = None
        if layout > 0:
            main = Battler(
                self.main_pokemon, main_hp, main_max_hp, main_sprite, wild=False
            )
        experience_for_next_lvl = int(
            find_experience_for_level(
                self.main_pokemon.growth_rate,
                self.main_pokemon.level,
                self.settings.get("misc.remove_level_cap"),
            )
        )

        # The HUD carries Anki's theme as its own class: it lives in a closed
        # shadow root, so it can't see the class that Anki sets on <body>.
        # night_mode is the resolved value, so "Automatic" follows the OS.
        dark = _anki_night_mode()
        styled = bool(self.settings.get("gui.hud_styling", True))
        hud_html = (
            '<div id="ankimon-hud" class="night_mode">'
            if dark
            else '<div id="ankimon-hud">'
        )
        hud_html += (styled_hud_html if styled else plain_hud_html)(
            enemy,
            main,
            self.settings,
            int(self.main_pokemon.xp or 0),
            experience_for_next_lvl,
            xp_at_level_cap,
        )
        hud_html += "</div>"
        hud_css = create_css_for_reviewer(styled, dark)
        if is_better_iv:
            hud_html = _inject_better_iv_badge(hud_html, styled)
            hud_css += _BETTER_IV_CSS_STYLED if styled else _BETTER_IV_CSS_PLAIN

        # Use reviewer.web.eval to call the portal
        # Store HUD data and auto-render if not hidden on startup
        hud_hidden_on_startup = bool(self.settings.get("gui.hud_hidden_on_startup"))
        js_code = f"""
        (function(h,c,hiddenOnStartup){{
            if(window.__ankimonHud){{
                // Always update the stored data, regardless of visibility
                window.__ankimonHudData = {{html: h, css: c}};

                // Only initialize on first call - preserve user's toggle state on subsequent updates
                if(window.__ankimonHudHidden === undefined){{
                    window.__ankimonHudHidden = hiddenOnStartup;
                    window.__ankimonHudRendered = false;
                }}

                // If HUD should be visible on startup, render it now
                if(!hiddenOnStartup && !window.__ankimonHudRendered){{
                    window.__ankimonHud.update(h,c);
                    window.__ankimonHudRendered = true;
                }}
                // If HUD is already rendered and visible, update it with new data
                else if(window.__ankimonHudRendered && !window.__ankimonHudHidden){{
                    window.__ankimonHud.update(h,c);
                }}
                // If HUD is hidden, data is still stored in __ankimonHudData for when it's toggled on
            }}
        }})({json.dumps(hud_html)}, {json.dumps(hud_css)}, {str(hud_hidden_on_startup).lower()});
        """
        reviewer.web.eval(js_code)
