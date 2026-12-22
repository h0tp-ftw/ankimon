import json
import os
from html import escape as html_escape

from aqt import gui_hooks, mw, utils
from aqt.utils import showInfo

from ..const import status_colors_html
from ..functions.create_css_for_reviewer import create_css_for_reviewer
from ..functions.create_gui_functions import create_status_html
from ..functions.pokemon_functions import find_experience_for_level
from ..services import services
from .pokemon_obj import PokemonObject


def _anki_night_mode():
    """Anki's resolved night-mode flag, or False if the theme layer is
    unavailable (older Anki, or a headless context without a theme manager).
    The HUD only uses it to pick a class, so degrading to light is harmless."""
    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:
        return False


def _hud_gender_symbol(pokemon, name_shown):
    """The ♂/♀ part for a Pokémon's HUD name line, or "" for none.

    Gender is stored as "M"/"F", with "N" or "Genderless" for genderless
    species. Older saves may use "Male"/"Female", and saves can lack the field.
    Anything unrecognised shows nothing. Some species already carry the symbol
    in their name (Nidoran♀/♂), so skip it when the name is shown.
    """
    gender = str(getattr(pokemon, "gender", None) or "").strip().upper()
    if gender in ("M", "MALE"):
        symbol = "♂"
    elif gender in ("F", "FEMALE"):
        symbol = "♀"
    else:
        return ""
    if name_shown and symbol in str(getattr(pokemon, "display_name", "") or ""):
        return ""
    return symbol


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

    def show_battle_message(self, message, color, position, period):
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
        self._battle_messages.display(message, color, position, period)
        return True

    def _clear_battle_messages(self):
        if self._battle_messages is not None:
            self._battle_messages.hide()
            self._battle_messages.deleteLater()
            self._battle_messages = None

    def refresh_sync_warning(self):
        """Update only the warning row, without a HUD repaint or a save read."""
        sync = getattr(services, "_save_sync", None)
        if (
            getattr(mw, "state", None) != "review"
            or sync is None
            or services.db is None
            or services.db.db_path not in sync.out_of_sync_targets
        ):
            self._clear_sync_warning()
            return
        if self._sync_warning is None:
            from .sync_warning import SyncWarning

            # Reserve a row below the HUD so the warning never covers card
            # content, HP bars or grading buttons, even on a narrow window.
            layout = mw.mainLayout
            index = layout.indexOf(mw.bottomWeb)
            if index >= 0:
                self._sync_warning = SyncWarning(
                    layout.parentWidget(), lambda: sync.scan(manual=True)
                )
                layout.insertWidget(index, self._sync_warning)
                self._sync_warning.show()

    def _clear_sync_warning(self):
        if self._sync_warning is not None:
            self._sync_warning.remove()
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

    def get_boost_values_string(
        self, pokemon: PokemonObject, display_neutral_boost: bool = False
    ) -> str:
        """Generates a formatted string representing the stat boost multipliers of a Pokémon."""
        pokemon_dict = pokemon.to_engine_format()
        boosts = {
            "atk": pokemon_dict.get("attack_boost", 0),
            "def": pokemon_dict.get("defense_boost", 0),
            "SpA": pokemon_dict.get("special_attack_boost", 0),
            "SpD": pokemon_dict.get("special_defense_boost", 0),
            "SPE": pokemon_dict.get("speed_boost", 0),
            "ACC": pokemon_dict.get("accuracy_boost", 0),
            "EVD": pokemon_dict.get("evasion_boost", 0),
        }

        boost_to_mult = {
            0: "x1",
            1: "x1.5",
            2: "x2",
            3: "x2.5",
            4: "x3",
            5: "x3.5",
            6: "x4",
            -1: "x0.67",
            -2: "x0.5",
            -3: "x0.4",
            -4: "x0.33",
            -5: "x0.29",
            -6: "x0.25",
        }

        boost_display = " "
        for key, boost_val in boosts.items():
            if display_neutral_boost is False and boost_val == 0:
                continue
            mult_str = boost_to_mult[boost_val]
            boost_display += f" | {key} {mult_str} | "

        return boost_display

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

        NOTE: ``update_life_bar`` persists the live battle HP to the DB before
        building the HUD, so callers on the ordinary battle path (battle_loop
        line 615) get the DB sync for free by routing through here.
        """
        try:
            from aqt import mw

            class _ReviewerShim:
                pass

            shim = _ReviewerShim()
            shim.web = mw.reviewer.web
            self.update_life_bar(shim, 0, 0)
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

    @staticmethod
    def _safe_hp_pair(hp, max_hp):
        """Return numeric HP values that are safe for HUD rendering."""
        try:
            safe_hp = int(hp) if hp is not None else 0
        except (TypeError, ValueError, OverflowError):
            safe_hp = 0

        try:
            safe_max_hp = int(max_hp) if max_hp is not None else 1
        except (TypeError, ValueError, OverflowError):
            safe_max_hp = 1

        safe_max_hp = max(1, safe_max_hp)
        safe_hp = min(max(0, safe_hp), safe_max_hp)
        return safe_hp, safe_max_hp

    def _persist_live_hp(self, individual_id, saved, hp, max_hp):
        """Write the live battle HP back to the DB so the HUD and item checks
        read the current value instead of a stale saved row.

        Called from ``update_life_bar`` after the live HP has been clamped and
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

        enemy_hp, enemy_max_hp = self._safe_hp_pair(
            self.enemy_pokemon.hp, self.enemy_pokemon.max_hp
        )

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
            if services.logger is not None:
                services.logger.log(
                    "error",
                    "Could not read reviewer HP from database: "
                    "Active Pokémon has invalid current_hp",
                )
            reviewer.web.eval("if(window.__ankimonHud) window.__ankimonHud.clear();")
            self._last_state = None
            return

        try:
            main_hp = max(0, min(int(live_hp), main_max))
        except (TypeError, ValueError, OverflowError):
            if services.logger is not None:
                services.logger.log(
                    "error",
                    "Could not read reviewer HP from database: "
                    "Active Pokémon has invalid current_hp",
                )
            reviewer.web.eval("if(window.__ankimonHud) window.__ankimonHud.clear();")
            self._last_state = None
            return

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

        main_hp, main_max_hp = self._safe_hp_pair(main_hp, main_max)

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

        # Register keydown listener (8) to toggle HUD visibility. Called every
        # time because Anki reloads the webview on card switches; the JS itself
        # guards against duplicate listeners (window.ankimonKeyListener).
        reviewer.web.eval("""
            (function() {
                if (window.ankimonKeyListener) return;
                window.ankimonKeyListener = true;
                let originalParent = null;
                let hudHost = null;

                document.addEventListener('keydown', function(event) {
                    if (event.key === '8') {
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
            self.settings.get("gui.hud_pokemon_lvl"),
            self.settings.get("gui.hud_pokemon_name"),
            self.settings.get("gui.hud_status_badge"),
            self.settings.get("gui.hud_owned_indicator"),
            self.settings.get("battle.automatic_battle", 0),
            self.settings.get("gui.hud_enemy_shiny_indicator"),
            self.settings.get("gui.hud_player_shiny_indicator"),
            self.settings.get("gui.reviewer_text_message_box"),
            # Anki's theme drives a class on the HUD, so a theme flip has to
            # invalidate the repaint cache or the HUD keeps the old palette
            # until some other piece of state happens to change.
            _anki_night_mode(),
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
                marker = "user_files/sprites/"
                idx = norm.find(marker)
                if idx != -1:
                    rel_path = norm[idx:]
                    return f"/_addons/{addon_package}/{rel_path}"
            except Exception:
                pass
            return ""

        enemy_sprite_url = get_sprite_url(self.enemy_pokemon, "front")

        main_pkmn_sprite_url = None
        side = "back"  # Default side
        if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) > 0:
            if image_format == "gif":
                if self.settings.compute_special_variable("view_main_front") == -1:
                    side = "front"
                else:
                    side = "back"
            else:  # png
                side = "back"
            main_pkmn_sprite_url = get_sprite_url(self.main_pokemon, side)

        pokemon_hp_percent = int((enemy_hp / enemy_max_hp) * 50)
        if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) > 0:
            mainpkmn_hp_percent = int((main_hp / main_max_hp) * 50)
        else:
            mainpkmn_hp_percent = 0  # Not used in this mode

        enemy_hp_true_percent = (enemy_hp / enemy_max_hp) * 100
        main_hp_true_percent = (main_hp / main_max_hp) * 100
        xp_values_enabled = bool(self.settings.get("gui.hud_xp_values", False))
        hud_styling_enabled = bool(self.settings.get("gui.hud_styling", True))
        xp_current = int(self.main_pokemon.xp or 0)
        experience_for_next_lvl = int(
            find_experience_for_level(
                self.main_pokemon.growth_rate,
                self.main_pokemon.level,
                self.settings.get("misc.remove_level_cap"),
            )
        )

        # Build hud_html. The HUD carries Anki's theme as its own class: its
        # stylesheet lives in a closed shadow root, so it cannot see the
        # night-mode class Anki sets on <body>. theme_manager.night_mode is the
        # resolved value, so "Automatic" follows the OS correctly.
        hud_html = (
            '<div id="ankimon-hud" class="night_mode">'
            if _anki_night_mode()
            else '<div id="ankimon-hud">'
        )
        if hud_styling_enabled and self.settings.get("gui.hud_hp_bars"):
            hud_html += '<div id="life-bar" class="Ankimon"></div>'
        xp_bar_enabled = bool(self.settings.get("gui.hud_xp_bar"))
        if hud_styling_enabled and xp_bar_enabled:
            xp_value_markup = (
                f'<span id="xp-values" class="Ankimon">XP: {xp_current}/{experience_for_next_lvl}</span>'
                if xp_values_enabled
                else ""
            )
            hud_html += (
                '<div id="xp-bar" class="Ankimon"><div id="xp-bar-fill"></div>'
                f"{xp_value_markup}</div>"
            )
            if not xp_values_enabled:
                hud_html += '<div id="xp_text" class="Ankimon">XP:</div>'
        if not hud_styling_enabled and xp_values_enabled:
            hud_html += f'<div id="xp-values" class="Ankimon">XP: {xp_current}/{experience_for_next_lvl}</div>'
        elif hud_styling_enabled and not xp_bar_enabled and xp_values_enabled:
            hud_html += f'<div id="xp-values" class="Ankimon">XP: {xp_current}/{experience_for_next_lvl}</div>'

        # display_name handles translations, regional forms, megas and gmax.
        # Every value in these lists is rendered into an HTML text-node context.
        # Escape the data fields individually rather than the completed fragment:
        # the boost and status helpers below intentionally return trusted markup.
        enemy_lang_name = html_escape(str(self.enemy_pokemon.display_name))
        pokedex_id = getattr(self.enemy_pokemon, "pokedex_id", self.enemy_pokemon.id)
        generation = getattr(self.enemy_pokemon, "generation", 1)

        enemy_parts = []
        if self.settings.get("gui.hud_pokemon_id"):
            enemy_parts.append(f"[#{html_escape(str(pokedex_id))}]")
        if self.settings.get("gui.hud_pokemon_name"):
            enemy_parts.append(enemy_lang_name)
        if self.settings.get("gui.hud_pokemon_gender"):
            enemy_gender = _hud_gender_symbol(
                self.enemy_pokemon, bool(self.settings.get("gui.hud_pokemon_name"))
            )
            if enemy_gender:
                enemy_parts.append(enemy_gender)
        if self.enemy_pokemon.shiny and self.settings.get(
            "gui.hud_enemy_shiny_indicator"
        ):
            enemy_parts.append("⭐")
        if self.settings.get("gui.hud_pokemon_gen"):
            enemy_parts.append(f"(Gen {html_escape(str(generation))})")
        if self.settings.get("gui.hud_pokemon_lvl"):
            enemy_parts.append(f"LvL: {html_escape(str(self.enemy_pokemon.level))}")

        enemy_hud_html = ""
        main_hud_html = ""
        automatic_battle_enabled = int(
            self.settings.get("battle.automatic_battle", 0) or 0
        ) in (1, 2, 3)
        plain_automatic_battle = not hud_styling_enabled and automatic_battle_enabled
        show_plain_conditions = not hud_styling_enabled and bool(
            self.settings.get("gui.hud_status_badge")
        )

        def plain_condition_suffix(pokemon, hp):
            if not show_plain_conditions or hp <= 0:
                return ""
            status = str(getattr(pokemon, "battle_status", "") or "").lower()
            if status in ("", "fighting", "fainted"):
                return ""
            status_info = status_colors_html.get(status)
            if not status_info:
                return ""
            return f" | *{status_info['name'].upper()}"

        show_stat_boosts = hud_styling_enabled or bool(
            self.settings.get("gui.hud_status_badge")
        )
        enemy_condition = plain_condition_suffix(self.enemy_pokemon, enemy_hp)
        enemy_name_html = ""
        if enemy_parts:
            name_display_text = " ".join(enemy_parts)
            if (
                show_plain_conditions
                and enemy_condition
                and is_pokemon_owned
                and self.settings.get("gui.hud_owned_indicator")
            ):
                name_display_text += ' <span id="captured-state">[CAPTURED]</span>'
            elif (
                plain_automatic_battle
                and is_pokemon_owned
                and self.settings.get("gui.hud_owned_indicator")
            ):
                name_display_text += ' <span id="captured-state">[CAPTURED]</span>'
            if show_stat_boosts:
                name_display_text += self.get_boost_values_string(
                    self.enemy_pokemon, display_neutral_boost=False
                )
            name_display_text += enemy_condition
            enemy_name_html = (
                f'<div id="name-display" class="Ankimon">{name_display_text}</div>'
            )
        elif enemy_condition or (
            plain_automatic_battle
            and is_pokemon_owned
            and self.settings.get("gui.hud_owned_indicator")
        ):
            captured_label = (
                ' <span id="captured-state">[CAPTURED]</span>'
                if is_pokemon_owned
                and self.settings.get("gui.hud_owned_indicator")
                and (enemy_condition or plain_automatic_battle)
                else ""
            )
            enemy_name_html = f'<div id="name-display" class="Ankimon">{captured_label}{enemy_condition}</div>'

        enemy_status_html = ""
        if not plain_automatic_battle and not (
            show_plain_conditions and enemy_hp > 0 and enemy_condition
        ):
            if enemy_hp > 0:
                enemy_status_html = create_status_html(
                    f"{self.enemy_pokemon.battle_status}",
                    self.settings,
                    is_pokemon_owned and not hud_styling_enabled,
                    addon_package,
                    plain_text=not hud_styling_enabled,
                )
            else:
                enemy_status_html = create_status_html(
                    "fainted",
                    self.settings,
                    is_pokemon_owned and not hud_styling_enabled,
                    addon_package,
                    plain_text=not hud_styling_enabled,
                )

        if hud_styling_enabled:
            captured_icon = ""
            if is_pokemon_owned and self.settings.get("gui.hud_owned_indicator"):
                pokeball_url = f"/_addons/{addon_package}/web/images/pokeball.png"
                captured_icon = (
                    f'<img id="owned-indicator-badge" src="{pokeball_url}" '
                    'alt="Captured" class="Ankimon">'
                )
            status_row_class = " has-captured-icon" if captured_icon else ""
            enemy_hud_html += (
                '<div id="enemy-details" class="Ankimon">'
                f'<div id="enemy-status-row" class="Ankimon{status_row_class}">'
                f"{enemy_status_html}</div>"
                '<div id="enemy-name-row" class="Ankimon">'
                f"{captured_icon}{enemy_name_html}"
                "</div></div>"
            )
        else:
            enemy_hud_html += enemy_name_html + enemy_status_html

        if self.settings.get("gui.hud_hp_text"):
            enemy_hud_html += f'<div id="hp-display" class="Ankimon">HP: {enemy_hp}/{enemy_max_hp}</div>'

        if self.settings.get("gui.hud_enemy_sprite"):
            enemy_poke_animation_style = (
                f"animation: ankimon-shake-normal {self.seconds}s ease;"
            )
            enemy_hud_html += f'<div id="PokeImage" class="Ankimon"><img src="{enemy_sprite_url}" alt="PokeImage" style="{enemy_poke_animation_style}"></div>'

        if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) > 0:
            if self.settings.get("gui.hud_player_sprite"):
                my_poke_html_attributes = ""
                # SPECIAL CASE: For front-facing GIFs, the animation conflicts with the transform.
                # We will sacrifice the animation in this case to force the flip using a static class.
                if image_format == "gif" and side == "front":
                    my_poke_html_attributes = 'class="force-flip"'
                else:
                    # For all other cases, the flipped animation works correctly.
                    animation_style = (
                        f"animation: ankimon-shake-flipped {self.myseconds}s ease;"
                    )
                    my_poke_html_attributes = f'style="{animation_style}"'

                main_hud_html += (
                    f'<div id="MyPokeImage" class="Ankimon">'
                    f'<img src="{main_pkmn_sprite_url}" alt="MyPokeImage" {my_poke_html_attributes}>'
                    f"</div>"
                )

            main_lang_name = html_escape(str(self.main_pokemon.display_name))
            main_pokedex_id = getattr(
                self.main_pokemon, "pokedex_id", self.main_pokemon.id
            )
            main_generation = getattr(self.main_pokemon, "generation", 1)

            main_parts = []
            if self.settings.get("gui.hud_pokemon_id"):
                main_parts.append(f"[#{html_escape(str(main_pokedex_id))}]")
            if self.settings.get("gui.hud_pokemon_name"):
                main_parts.append(main_lang_name)
            if self.settings.get("gui.hud_pokemon_gender"):
                main_gender = _hud_gender_symbol(
                    self.main_pokemon, bool(self.settings.get("gui.hud_pokemon_name"))
                )
                if main_gender:
                    main_parts.append(main_gender)
            if self.main_pokemon.shiny and self.settings.get(
                "gui.hud_player_shiny_indicator"
            ):
                main_parts.append("⭐")
            if self.settings.get("gui.hud_pokemon_gen"):
                main_parts.append(f"(Gen {html_escape(str(main_generation))})")
            if self.settings.get("gui.hud_pokemon_lvl"):
                main_parts.append(f"LvL: {html_escape(str(self.main_pokemon.level))}")

            main_name_html = ""
            if main_parts:
                main_name_display_text = " ".join(main_parts)
                main_condition = plain_condition_suffix(self.main_pokemon, main_hp)
                if show_stat_boosts:
                    main_name_display_text += self.get_boost_values_string(
                        self.main_pokemon, display_neutral_boost=False
                    )
                main_name_display_text += main_condition
                main_name_html = f'<div id="myname-display" class="Ankimon">{main_name_display_text}</div>'

            # Styled mode shows the player's status as a badge above its name,
            # mirroring the enemy. "fighting" (Battling) is the resting state,
            # so it is left out rather than shown on every review. A faint heals
            # the Pokémon at once but leaves "fainted" set until the next round,
            # so that badge follows HP, not the status.
            main_status_html = ""
            if hud_styling_enabled and self.settings.get("gui.hud_status_badge"):
                main_status = (
                    "fainted"
                    if main_hp <= 0
                    else str(self.main_pokemon.battle_status or "").lower()
                )
                if main_status in status_colors_html and (
                    main_hp <= 0 or main_status not in ("fighting", "fainted")
                ):
                    main_status_html = create_status_html(
                        main_status, self.settings, False, addon_package
                    )

            if main_status_html:
                main_hud_html += (
                    '<div id="main-details" class="Ankimon">'
                    f'<div id="main-status-row" class="Ankimon">{main_status_html}</div>'
                    f"{main_name_html}</div>"
                )
            else:
                main_hud_html += main_name_html
            if self.settings.get("gui.hud_hp_text"):
                main_hud_html += f'<div id="myhp-display" class="Ankimon">HP: {main_hp}/{main_max_hp}</div>'
            if hud_styling_enabled and self.settings.get("gui.hud_hp_bars"):
                main_hud_html += '<div id="mylife-bar" class="Ankimon"></div>'

        # Styled HUD elements use fixed CSS positions, so DOM order does not
        # affect their layout. Plain mode keeps the wild Pokémon above the
        # player's Pokémon, after the XP display.
        if hud_styling_enabled:
            hud_html += main_hud_html + enemy_hud_html
        else:
            hud_html += enemy_hud_html + main_hud_html
        hud_html += "</div>"

        # Build hud_css
        if hud_styling_enabled:
            xp_bar_enabled = bool(self.settings.get("gui.hud_xp_bar"))
            xp_bar_location = self.settings.compute_special_variable(
                "xp_bar_location"
            ) or (
                "top"
                if int(self.settings.get("gui.xp_bar_location", 2)) == 1
                else "bottom"
            )
            xp_bar_spacer = int(self.settings.compute_special_variable("xp_bar_spacer"))
            if xp_bar_enabled:
                xp_bar_spacer += 10 if xp_values_enabled else 5
            if xp_values_enabled and not xp_bar_enabled and xp_bar_location == "bottom":
                # The standalone XP pill is centred 21px from the bottom and
                # is ~26px tall; 30px keeps the HP bars clear of it, the same
                # clearance the XP bar + values layout gets (20 + 10).
                xp_bar_spacer = 30
            hud_css = create_css_for_reviewer(
                int(self.settings.get("gui.show_mainpkmn_in_reviewer")),
                pokemon_hp_percent,
                self.settings.get("gui.review_hp_bar_thickness") * 4,
                xp_bar_spacer,
                -1
                if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) == 1
                else self.settings.compute_special_variable("view_main_front"),
                mainpkmn_hp_percent,
                int(self.settings.compute_special_variable("hp_only_spacer")),
                int(self.settings.compute_special_variable("wild_hp_spacer")),
                self.settings.get("gui.hud_xp_bar"),
                self.main_pokemon,
                experience_for_next_lvl,
                xp_bar_location,
                enemy_hp_true_percent,
                main_hp_true_percent,
                xp_values_enabled,
            )
            enemy_details_bottom = (
                20 + xp_bar_spacer
                if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) == 2
                else 15
                + xp_bar_spacer
                + self.settings.get("gui.review_hp_bar_thickness") * 4
            )
            # Same bottom offset create_css_for_reviewer gives #myname-display.
            main_details_bottom = (
                25 if int(self.settings.get("gui.show_mainpkmn_in_reviewer")) == 2 else 15
            ) + xp_bar_spacer + self.settings.get("gui.review_hp_bar_thickness") * 4
            hud_css += f"""
            #ankimon-hud #enemy-details {{
                position: fixed;
                right: 10px;
                bottom: {enemy_details_bottom}px;
                z-index: 9999;
                width: max-content;
            }}
            /* The badge is out of flow, so the wrapper is sized by the name
               row alone and the pill never moves. The badge hugs the pill's
               inner (left) edge; the row is at least as wide as the pill and
               grows leftward, so a badge wider than a short pill ends at the
               pill's right edge rather than overflowing off the screen. */
            #ankimon-hud #enemy-status-row {{
                position: absolute;
                right: 0;
                bottom: calc(100% + 8px);
                min-width: 100%;
                width: max-content;
                display: flex;
                justify-content: flex-start;
                pointer-events: none;
            }}
            /* Skip the captured icon (22px + 8px gap) so the badge lines up
               with the name pill, not the icon. */
            #ankimon-hud #enemy-status-row.has-captured-icon {{
                min-width: calc(100% - 30px);
            }}
            #ankimon-hud #main-details {{
                position: fixed;
                left: 10px;
                bottom: {main_details_bottom}px;
                z-index: 9999;
                width: max-content;
                /* Let a long pill wrap in a narrow window, as it does without
                   the wrapper, so the badge stays on screen. */
                max-width: calc(100vw - 20px);
            }}
            /* The badge is out of flow, so the wrapper is sized by the name
               pill alone and the pill never moves. Mirroring #enemy-details,
               the badge hugs the pill's inner (right) edge; the row is at
               least as wide as the pill and grows rightward, so a badge
               wider than a short pill starts at the pill's left edge rather
               than overflowing off the left of the screen. */
            #ankimon-hud #main-status-row {{
                position: absolute;
                left: 0;
                bottom: calc(100% + 8px);
                min-width: 100%;
                width: max-content;
                display: flex;
                justify-content: flex-end;
                pointer-events: none;
            }}
            #ankimon-hud #main-details #myname-display {{
                position: static !important;
                left: auto !important;
                bottom: auto !important;
            }}
            #ankimon-hud #enemy-status-row #pokestatus-container,
            #ankimon-hud #main-status-row #pokestatus-container {{
                position: static !important;
                right: auto !important;
                bottom: auto !important;
                margin: 0 !important;
            }}
            #ankimon-hud #enemy-status-row #pokestatus,
            #ankimon-hud #main-status-row #pokestatus {{
                margin: 0 !important;
            }}
            #ankimon-hud #enemy-name-row {{
                display: flex;
                align-items: center;
                gap: 8px;
            }}
            #ankimon-hud #owned-indicator-badge {{
                display: block;
                flex: 0 0 22px;
                width: 22px;
                height: 22px;
                background-color: var(--ankimon-outline);
                border-radius: 50%;
                padding: 2px;
                box-sizing: border-box;
            }}
            #ankimon-hud #enemy-details #name-display {{
                position: static !important;
                right: auto !important;
                bottom: auto !important;
                flex: 0 0 auto;
                text-align: left;
            }}
            """
            # Theme selectors are anchored on #ankimon-hud itself (see the
            # ``night_mode`` class added in hud_html above), never on an
            # ancestor such as ``.night_mode``/``html.dark``. The HUD lives in
            # a closed shadow root whose host is appended to <html>, so a class
            # Anki sets on <body> is neither reachable across the shadow
            # boundary nor an ancestor of the host — those rules never matched.
            #
            # XP values share the HP value pill styling; only their position
            # differs so they can sit centered over the XP track.
            hud_css += """
            #ankimon-hud #name-display, #ankimon-hud #myname-display, #ankimon-hud #hp-display, #ankimon-hud #myhp-display, #ankimon-hud #xp-values {
                font-family: Arial, sans-serif;
                background: white !important;
                color: var(--text-fg, #6D6D6E);
                border-radius: 5px !important;
                padding: 4px 8px !important;
            }

            /* Dark mode keys off Anki's own theme, not the OS. There is no
               @media (prefers-color-scheme: dark) rule here on purpose:
               theme_manager.night_mode already resolves Anki's "Automatic"
               setting against the OS, so a media query adds nothing when the
               two agree and actively contradicts Anki when they differ — a
               user on a dark OS who deliberately runs Anki in light mode got
               dark HUD pills. */
            #ankimon-hud.night_mode #name-display, #ankimon-hud.night_mode #myname-display,
            #ankimon-hud.night_mode #hp-display, #ankimon-hud.night_mode #myhp-display,
            #ankimon-hud.night_mode #xp-values {
                font-family: Arial, sans-serif;
                background: #1f1f1f !important;
                color: white !important;
                border-radius: 5px !important;
                padding: 4px 8px !important;
            }
            """
        else:
            hud_css = ""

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
