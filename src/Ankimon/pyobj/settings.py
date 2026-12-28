import contextlib
import json
import math
import os
import shutil
from pathlib import Path
from ..resources import addon_dir, user_path
from ..services import services
from ..functions.hp_recovery import regenerates

DEFAULT_CONFIG = {
    "battle.automatic_battle": 0,
    "battle.auto_catch_scope": "collection",
    # Smart Battle: strongest move + best team member per new wild Pokémon.
    # Applies the same 50% XP penalty as Allow Choosing Moves.
    "battle.smart_battle": False,
    # Smart Battle level balancing: only send out team members within this
    # many levels of the lowest one. 0 = off.
    "battle.team_level_gap": 5,
    "battle.auto_catch_legendary": True,
    "battle.auto_catch_mythical": True,
    "battle.auto_catch_ultra": True,
    "battle.auto_catch_starter": True,
    "battle.auto_catch_mega": True,
    "battle.auto_catch_gmax": True,
    "battle.auto_catch_paradox": True,
    "battle.auto_catch_regional": True,
    "battle.auto_catch_wishlist": [25, 133],
    "battle.cards_per_round": 2,
    "battle.daily_average": 100,
    "battle.review_based_damage": True,
    "battle.ignore_learning_cards": False,
    "battle.heal_on_swap": False,
    "battle.hp_regeneration": True,
    "battle.auto_move_replacement": False,
    "evolution.friendship_time_enabled": True,
    "evolution.count_missed_move_uses": False,
    "evolution.day_start_hour": 6,
    "evolution.night_start_hour": 18,
    "evolution.timezone_auto": True,
    "evolution.timezone_offset": 0.0,
    "controls.pokemon_buttons": "on",
    "controls.shortcut_labels": "hide_reviewer",
    "controls.defeat_key": "5",
    "controls.catch_key": "6",
    # Keys that only defeat or only catch, at any time. Empty means no key.
    "controls.defeat_only_key": "",
    "controls.catch_only_key": "",
    "controls.team_cycle_key": "9",
    "controls.team_cycle_count": 3,
    "controls.key_for_opening_closing_ankimon": "Ctrl+Shift+P",
    "controls.allow_to_choose_moves": False,
    "gui.animate_time": True,
    "gui.ankidex_type_colors": True,
    "gui.gif_in_collection": True,
    "gui.gif_mode_override": False,
    # The switch in the Pokémon PC. Settings has "gui.gif_in_collection" for every window.
    "gui.pc_disable_animations": False,
    "gui.show_sprites_across_ankimon": True,
    "gui.hud_styling": True,
    "gui.web_theme": "auto",
    # Item identifiers. A wishlisted item in the daily shop gets a pop-up.
    "gui.item_wishlist": ["linking-cord"],
    "gui.pop_up_dialog_message_on_defeat": False,
    "gui.pop_up_dialog_message_on_encounter": False,
    "gui.pop_up_dialog_message_on_item": True,
    # Still pop up for a wishlisted item while the item pop-up is off.
    "gui.pop_up_dialog_message_wishlist_override": True,
    "gui.review_hp_bar_thickness": 2,
    "gui.reviewer_image_gif": True,
    "gui.show_reviewer_popups": True,
    "gui.battle_log_position": "overlay",
    "gui.show_missed_and_blocked_attacks": False,
    "gui.reviewer_text_message_box": True,
    "gui.battle_log_moves": True,
    "gui.battle_log_effects": True,
    "gui.reviewer_text_message_box_time": 3,
    "gui.show_mainpkmn_in_reviewer": 1,
    "gui.hud_hidden_on_startup": False,
    "gui.team_deck_view": True,
    "gui.view_main_front": True,
    "gui.xp_bar_location": 2,
    "gui.hud_player_sprite": True,
    "gui.hud_enemy_sprite": True,
    "gui.hud_xp_bar": True,
    "gui.hud_xp_values": False,
    "gui.hud_hp_bars": True,
    "gui.hud_hp_text": True,
    "gui.hud_pokemon_id": True,
    "gui.hud_pokemon_gen": True,
    "gui.hud_pokemon_gender": True,
    "gui.hud_pokemon_lvl": True,
    "gui.hud_pokemon_name": True,
    "gui.hud_enemy_type": False,
    "gui.hud_player_status_badge": True,
    "gui.hud_enemy_status_badge": True,
    "gui.hud_status_style": "box",
    "gui.hud_owned_indicator": True,
    "gui.hud_enemy_shiny_indicator": True,
    "gui.hud_player_shiny_indicator": True,
    "audio.sound_effects": False,
    "audio.sounds": True,
    "audio.battle_sounds": False,
    "audio.volume": 0.5,
    "misc.gen1": True,
    "misc.gen2": True,
    "misc.gen3": True,
    "misc.gen4": True,
    "misc.gen5": True,
    "misc.gen6": True,
    "misc.gen7": True,
    "misc.gen8": True,
    "misc.gen9": False,
    "misc.active_region": None,
    "misc.remove_level_cap": False,
    "misc.language": 9,
    "misc.ssh": True,
    # Whether Anki may offer Ankimon updates from AnkiWeb (ankiweb_updates.py).
    "misc.ankiweb_updates": False,
    "misc.leaderboard": False,
    "misc.YouShallNotPass_Ankimon_News": False,
    "misc.show_tip_on_startup": True,  # Added default for Tip of the Day
    "misc.discord_rich_presence": False,
    "misc.discord_rich_presence_text": 1,
    "misc.developer_mode": False,
    "trainer.name": "Ash",
    "trainer.sprite": "ash",
    "trainer.id": 0,
    "trainer.cash": 0,
    # "classic" = pre-Gen-6 behavior: one chosen holder splits XP 50/50 with
    # the active Pokémon. "oras" = Gen 6+ Key Item behavior: the active
    # Pokémon keeps full XP and the whole active team also earns a full
    # share, no holder to pick. Defaults to "classic" so existing saves keep
    # their current behavior until the player opts in.
    "trainer.xp_share_mode": "classic",
    # The holder's individual_id in "classic" mode. None: nobody holds it.
    "trainer.xp_share": None,
    "trainer.cash_reward_amount": 40,
    "trainer.cash_reward_interval": 10,
    "trainer.cash_earned_today": 0,
    "trainer.last_cash_reward_date": "",
    "trainer.mobile_cash_earned_today": 0,
    "trainer.last_mobile_cash_reward_date": "",
    "trainer.mobile_reviews_resolved_since_payout": 0,
    "trainer.level": 0,
    "trainer.xp": 0,
    "mobile.enabled": True,
    "mobile.resolution_mode": "manual",
    "mobile.inactive_companions": [],
    # Chosen on the Mobile & Web Reviews page. None follows the battle setting.
    "mobile.automatic_battle": None,
    "mobile.auto_catch_rare": None,
    # Rare entrances in battle replays: how many were seen, and the kinds turned off.
    "mobile.entrances_seen": 0,
    "mobile.entrances_off": [],
    "mobile.entrances_destructive": True,
    "mobile.entrances_more_lines": False,
    "leaderboard.username": "",
    "leaderboard.api_key": "",
}

# Switches that got a new name or were split in two. The stored value goes to every
# new key once. From then on, only the new ones count.
RENAMED_KEYS = {
    "gui.styling_in_reviewer": ("gui.hud_styling",),
    "gui.hud_status_badge": (
        "gui.hud_player_status_badge",
        "gui.hud_enemy_status_badge",
    ),
}

HUD_TOGGLE_AUTO_SYNC_KEYS = (
    "gui.hud_player_sprite",
    "gui.hud_enemy_sprite",
    "gui.hud_xp_bar",
    "gui.hud_hp_bars",
    "gui.hud_player_status_badge",
    "gui.hud_enemy_status_badge",
    "gui.hud_owned_indicator",
    "gui.hud_enemy_shiny_indicator",
    "gui.hud_player_shiny_indicator",
)

GIF_TOGGLE_AUTO_SYNC_KEYS = (
    "gui.reviewer_image_gif",
    "ankidex.spriteMode",
)


def reviewer_button_mode(value):
    """Accept the old checkbox, including Python booleans stored as text."""
    mode = str(value).strip().lower()
    if mode in ("disabled", "false", "0"):
        return "disabled"
    return "legacy" if mode == "legacy" else "on"


def shortcut_labels_visible(group):
    """Hiding hints never unbinds the reviewer's or the picker's keys."""
    mode = services.settings.get("controls.shortcut_labels")
    return mode not in ("hide_both", f"hide_{group}")


def _stored_config(config):
    """Keep the old visibility checkbox readable if the add-on is rolled back."""
    if "controls.pokemon_buttons" not in config:
        return config
    mode = reviewer_button_mode(config["controls.pokemon_buttons"])
    return {
        **config,
        "controls.pokemon_buttons": mode != "disabled",
        "controls.legacy_pokemon_buttons": mode == "legacy",
    }


# Defaults of 1.41-E and older that are different today. Anki stored them as well, so
# such a value is not a choice of the player, and today's default applies.
_DEFAULTS_BEFORE_CONFIG_OBF = {
    "controls.key_for_opening_closing_ankimon": "Ctrl+N",
    "gui.reviewer_image_gif": False,
    "misc.gen7": False,
    "misc.gen8": False,
}


def _settings_from_meta_json():
    """The settings of 1.41-E and older, which Anki kept in ``meta.json``, or ``{}``.

    Anki never removes them, so only a save that still has to be migrated gets them.
    Otherwise they would come back when a player starts over with a newer version.
    """
    if not (user_path / "mypokemon.json").is_file():
        return {}
    try:
        meta = json.loads((addon_dir / "meta.json").read_text(encoding="utf-8"))
        stored = meta["config"].items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    return {
        k: v
        for k, v in stored
        if (k in DEFAULT_CONFIG or k in RENAMED_KEYS)
        # Those versions had no lists here. A shortcut that is one stops the start.
        and not isinstance(v, (dict, list))
        and not (isinstance(v, float) and not math.isfinite(v))
        and not (
            k in _DEFAULTS_BEFORE_CONFIG_OBF and v == _DEFAULTS_BEFORE_CONFIG_OBF[k]
        )
    }


def _warned_write_failures():
    """Per-session set on ``services`` keyed by save identity token."""
    warned = getattr(services, "_warned_settings_write_failures", None)
    if warned is None:
        warned = set()
        services._warned_settings_write_failures = warned
    return warned


def _save_identity(db):
    identity_fn = getattr(db, "identity_token", None)
    if callable(identity_fn):
        try:
            return identity_fn()
        except Exception:
            pass
    return (str(getattr(db, "db_path", "")), id(db))


class Settings:
    # Why the saved settings could not be read. Nothing is saved then until Anki is
    # restarted: the defaults in use would replace the player's cash and trainer level.
    load_error = None
    _loaded_from = None

    def _report_save_failure(self, error, action):
        """Log a settings persistence failure and warn the user once per save identity."""
        message = (
            f"Ankimon could not {action} because the save file could not be written. "
            "Check that your Ankimon save file and folder are writable."
        )
        log_line = f"{message} ({error})"
        logger = getattr(services, "logger", None)
        if logger is not None and callable(getattr(logger, "log", None)):
            logger.log("error", log_line)
        else:
            print(f"Ankimon: {log_line}")

        db = services.db
        if db is None:
            return
        identity = _save_identity(db)
        warned = _warned_write_failures()
        if identity in warned:
            return
        warned.add(identity)

        ui = getattr(services, "ui", None)
        if ui is None or not callable(getattr(ui, "warn", None)):
            return
        try:
            run_on_main = getattr(ui, "run_on_main", None)
            if callable(run_on_main):
                run_on_main(lambda msg=message: ui.warn(msg))
            else:
                ui.warn(message)
        except Exception:
            pass

    def __init__(self):
        self.config = self.load_config()
        self.compute_gui_config()

    def get_description(self, key):
        return self.descriptions.get(key, "No description available.")

    def load_config(self):
        config = {}
        repaired = False
        source = getattr(services.db, "db_path", None)
        if self.load_error is not None and self._loaded_from == source:
            # The trainer card and others hold the defaults since the start. If saving
            # began again now, a level-up would write their level over the real one.
            return self.config

        # First, try to load from database
        load_error = None
        if services.db is not None:
            try:
                if services.db.has_config():
                    config = services.db.get_all_config()
                    repaired = self._apply_type_coercion(config)
            except Exception as e:
                print(f"Ankimon: Error loading config from database: {e}")
                if getattr(self, "config", None) and self._loaded_from == source:
                    # What was read earlier is still right. After a switch to
                    # another save it isn't.
                    return self.config
                config = {}
                load_error = e
        self.load_error = load_error
        self._loaded_from = source

        # If no config in database, fall back to config.obf for migration
        if not config and load_error is None:
            obfuscated_config_path = user_path / "config.obf"
            if obfuscated_config_path.is_file():
                try:
                    from ..pyobj.ankimon_sync import AnkimonDataSync

                    sync_handler = AnkimonDataSync()

                    with open(obfuscated_config_path, "r", encoding="utf-8") as f:
                        obfuscated_str = f.read()
                    config = sync_handler._deobfuscate_data(obfuscated_str)

                    # Migration: remove legacy keys
                    if "items" in config and isinstance(config["items"], list):
                        del config["items"]
                    if "trainer.team" in config:
                        del config["trainer.team"]

                    self._apply_type_coercion(config)

                    # Migrate config to database
                    if services.db is not None:
                        try:
                            services.db.save_all_config(config)
                            print(
                                "Ankimon: Migrated config from config.obf to database"
                            )

                            # Archive config.obf after successful migration
                            try:
                                backup_dir = user_path / "json"
                                backup_dir.mkdir(exist_ok=True)
                                dest = backup_dir / "config.obf"
                                shutil.move(str(obfuscated_config_path), str(dest))
                                print(f"Ankimon: Archived config.obf to {backup_dir}")
                            except Exception as e:
                                print(f"Ankimon: Failed to archive config.obf: {e}")

                        except Exception as e:
                            print(f"Ankimon: Failed to migrate config to database: {e}")

                except Exception as e:
                    print(
                        f"Ankimon: Error loading config from config.obf: {e}. Falling back to default config."
                    )
                    config = {}
            else:
                config = _settings_from_meta_json()
                self._apply_type_coercion(config)

        # Normalize a DB scalar-encoding artifact: the config table stores
        # plain scalars via str(), so a persisted Python None comes back as
        # the string "None". Restore a real None for keys whose schema default
        # is None (misc.active_region) so "unset" survives a save/load
        # round-trip instead of becoming a truthy string.
        for key, default in DEFAULT_CONFIG.items():
            if default is None and config.get(key) == "None":
                config[key] = None

        # Carry the value of a renamed key across once. The new keys are
        # authoritative from then on, so a legacy row that somehow reappears can
        # never overwrite them.
        renamed = [key for key in RENAMED_KEYS if key in config]
        for legacy_key in renamed:
            value = config.pop(legacy_key)
            if isinstance(value, str):  # An old build stored the switch as text.
                value = value.lower() == "true"
            for key in RENAMED_KEYS[legacy_key]:
                config.setdefault(key, value)

        # Ensure all default settings are present. A stored value of ``None``
        # is treated as "unset" and reseeded from the DEFAULT_CONFIG value —
        # except for keys whose schema default is itself None: reseeding those
        # would flag the config as modified (and rewrite it to the DB) on
        # every single load.
        legacy_sprite_mode_migrated = (
            "ankidex.spriteMode" not in config and "pokedex_v2.spriteMode" in config
        )
        if legacy_sprite_mode_migrated:
            config["ankidex.spriteMode"] = config["pokedex_v2.spriteMode"]

        gif_mode_override_migrated = (
            "gui.gif_mode_override" not in config and "ankidex.spriteMode" in config
        )
        if gif_mode_override_migrated:
            config["gui.gif_mode_override"] = True

        modified = (
            repaired
            or bool(renamed)
            or legacy_sprite_mode_migrated
            or gif_mode_override_migrated
        )
        # Present one three-way choice to both settings windows. The boolean
        # from an older build remains authoritative if it hides the buttons.
        buttons = config.get("controls.pokemon_buttons")
        legacy = config.pop("controls.legacy_pokemon_buttons", False)
        if not isinstance(buttons, bool):
            modified = True
        config["controls.pokemon_buttons"] = (
            "legacy"
            if buttons is True and legacy is True
            else reviewer_button_mode(buttons)
        )
        # A profile that stored the collection GIF choice but never a reviewer
        # one must not pick up the (now True) reviewer default against it.
        if config.get("gui.reviewer_image_gif") is None and isinstance(
            config.get("gui.gif_in_collection"), bool
        ):
            config["gui.reviewer_image_gif"] = config["gui.gif_in_collection"]
            modified = True
        for key in DEFAULT_CONFIG:
            if key not in config or (
                config[key] is None and DEFAULT_CONFIG[key] is not None
            ):
                modified = True
                config[key] = DEFAULT_CONFIG[key]

        if modified:
            # Persist schema/default migration without triggering behavioral
            # side effects such as visibility autosync. Existing user HUD and
            # GIF preferences must survive newly introduced master keys.
            self.save_config(config, apply_visibility_autosync=False)

        # Drop a renamed key's row, but only once its new keys are really in the
        # store. save_all_config upserts and never deletes, so a row left behind
        # is read back on every load: it would re-seed the migration forever and
        # revert the user's own choice at every startup. save_config swallows a
        # failed DB write, though, so "it returned" is not "it persisted" —
        # deleting on a failed save would destroy the stored value outright,
        # where leaving the row simply retries the migration on the next load.
        for legacy_key in renamed if services.db is not None else ():
            try:
                if all(
                    services.db.get_config_value(key) is not None
                    for key in RENAMED_KEYS[legacy_key]
                ):
                    services.db.delete_config_value(legacy_key)
            except Exception as e:
                print(
                    f"Ankimon: Failed to delete legacy config key '{legacy_key}': {e}"
                )

        # Preserve the identity of ``self.config`` across (re)loads: external
        # holders of the dict keep observing updates instead of a stale rebind.
        if not hasattr(self, "config"):
            self.config = {}
        if self.config is not config:
            self.config.clear()
            self.config.update(config)
        self.compute_gui_config()
        return self.config

    def _apply_type_coercion(self, config):
        """Restore setting types after decoding SQLite scalars.

        Returns whether a number was repaired and has to be saved again.
        """
        # Numeric hotkeys would otherwise become number fields in web settings,
        # preventing a switch from e.g. 5 to a letter or key combination.
        for key in (
            "controls.defeat_key",
            "controls.catch_key",
            "controls.defeat_only_key",
            "controls.catch_only_key",
            "controls.team_cycle_key",
        ):
            if isinstance(config.get(key), int):
                config[key] = str(config[key])
        keys_to_coerce_to_int = [
            "battle.automatic_battle",
            "battle.team_level_gap",
            "battle.daily_average",
            "gui.reviewer_text_message_box_time",
            "gui.xp_bar_location",
            "misc.discord_rich_presence_text",
            "trainer.cash_reward_amount",
            "trainer.cash_reward_interval",
            "trainer.cash_earned_today",
            "trainer.mobile_cash_earned_today",
            "controls.team_cycle_count",
        ]
        for key in keys_to_coerce_to_int:
            if key in config and isinstance(config[key], str):
                try:
                    config[key] = int(config[key])
                except ValueError:
                    print(
                        f"Ankimon: Warning: Could not convert '{config[key]}' for key '{key}' to int."
                    )

        # Start-up can't go on without these. The repaired number is saved too,
        # because phone rewards and AnkiSync read the stored text with int().
        repaired = False
        for key in (
            "misc.language",
            "trainer.cash",
            "trainer.level",
            "trainer.total_xp",
            "trainer.xp",
        ):
            if key not in config or type(config[key]) is int:
                continue
            try:
                number = int(config[key])
            except (TypeError, ValueError, OverflowError):
                number = DEFAULT_CONFIG.get(key, 0)
                print(
                    f"Ankimon: Warning: '{config[key]}' is not a number for key '{key}'. Using {number}."
                )
            config[key] = number
            repaired = True
        return repaired

    def _apply_hud_toggle_autosync(
        self, config, previous_value=None, explicit_overrides=None
    ):
        """When the main sprite visibility setting changes, mirror that choice
        into the reviewer HUD toggles for the listed elements.

        The global setting is authoritative for HUD toggles the user did not
        explicitly override in the same save transaction.
        """
        if not isinstance(config, dict):
            return []

        main_key = "gui.show_sprites_across_ankimon"
        if main_key not in config:
            return []

        current_value = config.get(main_key, True)

        # Autosync is a change-side effect, not a migration/default-seeding
        # side effect. A missing previous value means there is no user-initiated
        # transition to mirror.
        if previous_value is None or previous_value == current_value:
            return []

        explicit_overrides = set(explicit_overrides or ())

        changed_keys = []
        for key in HUD_TOGGLE_AUTO_SYNC_KEYS:
            if key in explicit_overrides:
                continue
            if config.get(key, True) != current_value:
                config[key] = current_value
                changed_keys.append(key)

        return changed_keys

    def _apply_gif_toggle_autosync(
        self, config, previous_value=None, explicit_overrides=None
    ):
        """Mirror the global GIF choice into per-surface animation settings."""
        if not isinstance(config, dict):
            return []

        main_key = "gui.gif_in_collection"
        if main_key not in config:
            return []

        current_value = config.get(main_key, True)
        if previous_value is None or previous_value == current_value:
            return []

        explicit_overrides = set(explicit_overrides or ())
        animated_mode = "animated" if current_value else "static"
        changed_keys = []
        for key in GIF_TOGGLE_AUTO_SYNC_KEYS:
            if key == "ankidex.spriteMode" and config.get(
                "gui.gif_mode_override", False
            ):
                continue
            if key in explicit_overrides:
                continue
            value = current_value if key == "gui.reviewer_image_gif" else animated_mode
            if config.get(key) != value:
                config[key] = value
                changed_keys.append(key)

        return changed_keys

    def _restart_rest_clocks_if_toggled(self, was_regenerating):
        """Restart every rest clock (HP and status) when HP regeneration is
        turned on or off.

        A benched Pokémon's clock only settles at startup or when it becomes
        active, so without this, turning regeneration back on would credit it
        with the time regeneration was off.
        """
        if was_regenerating == regenerates(self.config) or services.db is None:
            return
        try:
            services.db.regenerate_pokemon_hp(heal=False)
        except Exception as e:
            print(f"Ankimon: Failed to restart HP regeneration clocks: {e}")
        try:
            from ..functions.hp_recovery import current_timestamp
            from .pokemon_obj import settle_status_rest

            settle_status_rest(current_timestamp())
        except Exception as e:
            print(f"Ankimon: Failed to restart status rest clocks: {e}")

    def save_config(
        self, config, explicit_overrides=None, apply_visibility_autosync=True
    ) -> bool:
        """Apply and persist ``config``. Returns whether a store took the
        write — the database, or the legacy file on a pre-migration profile —
        so a caller can tell a durable save from an in-memory one."""
        previous_value = None
        previous_gif_value = None
        was_regenerating = None
        if hasattr(self, "config") and self.config is not None:
            previous_value = self.config.get("gui.show_sprites_across_ankimon", True)
            previous_gif_value = self.config.get("gui.gif_in_collection", True)
            was_regenerating = regenerates(self.config)

        if apply_visibility_autosync:
            self._apply_hud_toggle_autosync(config, previous_value, explicit_overrides)
            self._apply_gif_toggle_autosync(
                config, previous_gif_value, explicit_overrides
            )

        had_config = hasattr(self, "config") and self.config is not None
        previous_config = dict(self.config) if had_config else None

        # 1. Always save to database if available
        persisted = False
        db_error = None
        if services.db is not None and self.load_error is None:
            try:
                services.db.save_all_config(_stored_config(config))
                persisted = True
                _warned_write_failures().discard(_save_identity(services.db))
            except Exception as e:
                db_error = e

        # 2. Also save to obfuscated file if it exists (legacy support).
        # Preserve the identity of ``self.config`` (clear/update in place) so
        # external holders of the dict observe the update across reloads.
        if not hasattr(self, "config"):
            self.config = {}
        if self.config is not config:
            self.config.clear()
            self.config.update(config)
        if db_error is not None:
            if self._can_fallback_to_legacy_obf() and self._save_legacy_obf_if_present():
                print(f"Ankimon: Failed to save config to database: {db_error}")
                persisted = True
            else:
                if had_config:
                    self.config.clear()
                    self.config.update(previous_config)
                self.compute_gui_config()
                self._report_save_failure(db_error, "save settings")
                return False
        else:
            persisted = self._mirror_legacy_obf() or persisted
        self.compute_gui_config()
        if was_regenerating is not None:
            self._restart_rest_clocks_if_toggled(was_regenerating)
            self._settle_waiting_moves()
        return persisted

    def _settle_waiting_moves(self):
        """Let Auto Move Replacement decide about mobile offers that still wait.

        Left until after the next replay, the change would block that replay's
        Undo. This does nothing if no offers are waiting.
        """
        if services.db is None or not self.config.get("battle.auto_move_replacement"):
            return
        from ..functions.mobile_moves import schedule_mobile_moves

        schedule_mobile_moves(services.db)

    def _mirror_legacy_obf(self) -> bool:
        """Mirror ``self.config`` into legacy ``config.obf`` when present,
        deferring until commit if a SQLite ``write_batch`` is open so a
        rolled-back batch never leaves stale state in ``config.obf``."""
        db = services.db
        defer = getattr(db, "after_write_batch", None) if db is not None else None
        if callable(defer) and defer(self._save_legacy_obf_if_present):
            return False
        return self._save_legacy_obf_if_present()

    def _can_fallback_to_legacy_obf(self) -> bool:
        """Whether ``config.obf`` is still the profile's readable settings
        source and safe to use as a standalone fallback when SQLite fails."""
        if self.load_error is not None or not (user_path / "config.obf").is_file():
            return False
        db = services.db
        if db is None:
            return True
        in_batch = getattr(db, "in_write_batch", None)
        if callable(in_batch) and in_batch():
            return False
        has_config = getattr(db, "has_config", None)
        if callable(has_config):
            try:
                if has_config():
                    return False
            except Exception:
                return False
        return True

    def _save_legacy_obf_if_present(self) -> bool:
        """Mirror self.config into a legacy config.obf, only if one still exists
        (pre-migration profiles). Migrated profiles archived it, so this is a no-op.
        Note: once moved to the archive folder this file is no longer found here.
        Returns whether the file was actually written."""
        obfuscated_config_path = user_path / "config.obf"
        if self.load_error is not None or not obfuscated_config_path.is_file():
            return False
        try:
            # Imported lazily, and only when a legacy config.obf is present, so this
            # module never drags in ankimon_sync (and thus aqt) at import time.
            from ..pyobj.ankimon_sync import AnkimonDataSync

            sync_handler = AnkimonDataSync()  # Re-use the obfuscation logic
            obfuscated_str = sync_handler._obfuscate_data(_stored_config(self.config))
            warning_message = "WARNING: This file contains important user data. Do not delete or modify this file. Deleting or modifying this file can lead to data loss in the Ankimon addon.\n---"
            file_content = warning_message + obfuscated_str
            with open(obfuscated_config_path, "w", encoding="utf-8") as f:
                f.write(file_content)
        except Exception as e:
            print(f"Ankimon: Could not save obfuscated config: {e}")
            return False
        return True

    def get(self, key, default=None):
        # Resolve a None (unset) value to the caller default, then to the schema
        # default in DEFAULT_CONFIG, so newly-added keys always yield a value.
        value = self.config.get(key)
        if value is not None:
            return value
        if key in RENAMED_KEYS:
            # Onigiri's HUD has one switch where Ankimon has two now, and asks for it by
            # its old name.
            return any(self.get(new) for new in RENAMED_KEYS[key])
        if default is not None:
            return default
        return DEFAULT_CONFIG.get(key)

    def set(self, key, value, explicit_overrides=None) -> bool:
        """Set ``key`` and persist it. Returns whether a store took the write,
        like :meth:`save_config`."""
        if key == "controls.pokemon_buttons":
            value = reviewer_button_mode(value)
        previous_value = self.config.get("gui.show_sprites_across_ankimon", True)
        previous_gif_value = self.config.get("gui.gif_in_collection", True)
        previous_sprite_mode = self.config.get("ankidex.spriteMode")
        was_regenerating = regenerates(self.config)
        previous_config = dict(self.config)
        self.config[key] = value
        changed_keys = []
        if key == "ankidex.spriteMode" and value != previous_sprite_mode:
            expected_mode = "animated" if previous_gif_value else "static"
            mode_override = value != expected_mode
            if self.config.get("gui.gif_mode_override", False) != mode_override:
                self.config["gui.gif_mode_override"] = mode_override
                changed_keys.append("gui.gif_mode_override")
        changed_keys.extend(
            self._apply_hud_toggle_autosync(
                self.config, previous_value, explicit_overrides
            )
        )
        changed_keys.extend(
            self._apply_gif_toggle_autosync(
                self.config, previous_gif_value, explicit_overrides
            )
        )

        # Persist ONLY the changed key. The previous implementation re-saved the
        # entire config (~60 rows + a commit) on every set; the battle loop awards
        # cash per review, so a single battle rewrote all of config dozens of times.
        persisted = False
        db_error = None
        if services.db is not None and self.load_error is None:
            try:
                batch_ctx = (
                    services.db.write_batch()
                    if changed_keys
                    and callable(getattr(services.db, "write_batch", None))
                    else contextlib.nullcontext()
                )
                with batch_ctx:
                    if key == "controls.pokemon_buttons":
                        # Upsert both parts of the choice in one transaction.
                        services.db.save_all_config(_stored_config({key: value}))
                    else:
                        services.db.set_config_value(key, value)
                    for changed_key in changed_keys:
                        services.db.set_config_value(
                            changed_key, self.config[changed_key]
                        )
                persisted = True
                _warned_write_failures().discard(_save_identity(services.db))
            except Exception as e:
                db_error = e
        else:
            # No DB yet (very early boot / legacy), or its settings could not be
            # read — fall back to the full save, which then only changes the memory.
            return self.save_config(self.config, explicit_overrides)
        if db_error is not None:
            if self._can_fallback_to_legacy_obf() and self._save_legacy_obf_if_present():
                print(f"Ankimon: Failed to save config key '{key}': {db_error}")
                persisted = True
            else:
                self.config.clear()
                self.config.update(previous_config)
                self.compute_gui_config()
                self._report_save_failure(db_error, f"save setting '{key}'")
                return False
        else:
            persisted = self._mirror_legacy_obf() or persisted
        self.compute_gui_config()
        self._restart_rest_clocks_if_toggled(was_regenerating)
        return persisted

    def compute_gui_config(self):
        # Manage conditional GUI settings
        config = self.config
        sound_effects = config.get("audio.sound_effects", False)

        view_main_front = config.get("gui.view_main_front", True)
        reviewer_image_gif = config.get("gui.reviewer_image_gif", False)
        self.view_main_front = -1 if view_main_front and reviewer_image_gif else 1

        animate_time = config.get("gui.animate_time", False)
        self.animate_time = 0.8 if animate_time else 0

        xp_bar_location = config.get("gui.xp_bar_location", 0)
        xp_bar_config = config.get("gui.hud_xp_bar", True)
        if xp_bar_config:
            if xp_bar_location == 1:
                self.xp_bar_location = "top"
                self.xp_bar_spacer = 0
            elif xp_bar_location == 2:
                self.xp_bar_location = "bottom"
                self.xp_bar_spacer = 20
        else:
            self.xp_bar_spacer = 0

        hp_bar_config = config.get("gui.hud_hp_bars", True)
        if not hp_bar_config:
            self.hp_only_spacer = 15
            self.wild_hp_spacer = 65
        else:
            self.hp_only_spacer = 0
            self.wild_hp_spacer = 0

    def compute_special_variable(self, key):
        # Dynamically compute and return the requested GUI variable
        if key == "view_main_front":
            view_main_front = self.config.get("gui.view_main_front", True)
            reviewer_image_gif = self.config.get("gui.reviewer_image_gif", False)
            return -1 if view_main_front and reviewer_image_gif else 1

        elif key == "animate_time":
            animate_time = self.config.get("gui.animate_time", False)
            return 0.8 if animate_time else 0

        else:
            raise ValueError(f"Unknown key: {key}")
