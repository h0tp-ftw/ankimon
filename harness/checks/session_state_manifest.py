"""
Every piece of module-level state in src/Ankimon, and why it may live there.

Read by probe_session_state.py, which fails on anything new that is not listed
here, and on any entry that no longer exists. See that file for why.

Entries are "module:name": (scope, detail).

  PROCESS     The same for every profile: bundled game data, Qt handles, hook
              registries, constants built at import. detail = why.
  KEYED       Survives a profile switch on purpose, and is keyed by save file,
              database or individual so one profile cannot read another's.
              detail = what it is keyed by.
  PROFILE     Belongs to one profile. detail = the reset function, in the same
              module; the probe checks that it resets the name and that a
              profile close or open reaches it.
  UNREVIEWED  Existed before this check and nobody has decided yet. These are
              not known bugs; each is a question. Resolve one by reclassifying
              it, fixing it, or moving the state onto something the profile owns.
              Do not add new entries here.
"""

PROCESS = "process"
KEYED = "keyed"
PROFILE = "profile"
UNREVIEWED = "unreviewed"
SCOPES = (PROCESS, KEYED, PROFILE, UNREVIEWED)

_BUNDLED = "parsed from a file bundled with the add-on; the same for every profile"
_QT = "a Qt object or hook-installation flag for this Anki process"
_BOOT = (
    "set once by _start_ankimon, which runs once per Anki process "
    "(sync_startup removes its hooks before calling it); public for integrations"
)

STATE = {
    # --- Per-profile caches, cleared by profile_hooks._on_profile_close (F20) ---
    "Ankimon.functions.pokedex_functions:_pokedex_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_poke_species_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_pokemon_csv_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_stats_csv_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_moves_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_pokedex_id_index": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_pokemon_names_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_pokemon_descriptions_cache": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.pokedex_functions:_items_cost_cache": (PROCESS, _BUNDLED),
    "Ankimon.functions.pokedex_functions:_items_cost_index": (PROCESS, _BUNDLED),
    "Ankimon.functions.pokedex_functions:_evolution_row_gender_id_cached": (
        PROFILE,
        "clear_pokedex_caches",
    ),
    "Ankimon.functions.learnset_retrieval:_learnset_cache": (
        PROFILE,
        "clear_learnset_cache",
    ),
    "Ankimon.functions.encounter_functions:_percentages_cache": (
        PROFILE,
        "clear_encounter_cache",
    ),
    "Ankimon.functions.encounter_functions:_auto_battle_override": (
        PROFILE,
        "clear_auto_battle_override",
    ),
    "Ankimon.utils:_random_item_cache": (PROFILE, "clear_utils_caches"),
    "Ankimon.functions.pokemon_functions:_shiny_charm_cache": (
        PROFILE,
        "invalidate_shiny_charm_cache",
    ),
    # Session statuses of benched Pokemon (#1150), keyed by individual id of this profile's save.
    "Ankimon.pyobj.pokemon_obj:_benched_statuses": (PROFILE, "clear_session_statuses"),
    "Ankimon.pyobj.pokemon_obj:_status_rest_since": (PROFILE, "clear_session_statuses"),
    # Cleared when a profile opens.
    "Ankimon.functions.mobile_sync:_desktop_session_revlog_ids": (
        PROFILE,
        "clear_desktop_session",
    ),
    "Ankimon.functions.mobile_sync:_desktop_session_card_ids": (
        PROFILE,
        "clear_desktop_session",
    ),
    "Ankimon.update_notice:_waiting": (PROFILE, "clear_waiting"),
    # --- Kept across a profile switch, keyed so it cannot leak ---
    "Ankimon.functions.condition_evolutions:_unsaved": (
        KEYED,
        "(save file, individual_id)",
    ),
    "Ankimon.functions.encounter_functions:_unsaved_defeat_rewards": (
        KEYED,
        "(save file, individual_id)",
    ),
    "Ankimon.functions.encounter_functions:_shiny_charm_catch_scan_save": (
        KEYED,
        "database identity",
    ),
    "Ankimon.functions.encounter_persistence:_owner": (
        KEYED,
        "(db, db_path); kept across a reopen on purpose (#1122)",
    ),
    "Ankimon.battle_loop:_last_rest_credit": (
        KEYED,
        "individual_id; a once-per-tick throttle",
    ),
    "Ankimon.battle_loop:_main_faint_context": (
        KEYED,
        "the active individuals and encounter, checked before use",
    ),
    # --- Bundled data and constants ---
    "Ankimon.functions.pokedex_functions:_poke_evo_cache": (
        PROCESS,
        "bundled evolution CSV, kept warm across profiles on purpose (preserve_evolution=True)",
    ),
    "Ankimon.functions.pokedex_functions:_poke_evo_index": (
        PROCESS,
        "index over _poke_evo_cache, kept with it",
    ),
    "Ankimon.business:_load_type_chart": (PROCESS, _BUNDLED),
    "Ankimon.localized_text:_load": (PROCESS, _BUNDLED),
    "Ankimon.move_names:_english_move_names": (PROCESS, _BUNDLED),
    "Ankimon.functions.friendship_evolution:get_friendship_evolutions_for_species": (
        PROCESS,
        _BUNDLED,
    ),
    "Ankimon.functions.friendship_evolution:get_item_evolutions_for_species": (
        PROCESS,
        _BUNDLED,
    ),
    "Ankimon.functions.friendship_evolution:get_level_evolutions_for_species": (
        PROCESS,
        _BUNDLED,
    ),
    "Ankimon.poke_engine_hooks.pokemon_conversion:_pokedex_key_cache": (
        PROCESS,
        "lookups into the engine's bundled pokedex",
    ),
    "Ankimon.poke_engine_hooks.ankimon_mechanics:_original_get_instructions_from_damage": (
        PROCESS,
        "the unwrapped engine damage function, installed once per process",
    ),
    "Ankimon.functions.encounter_functions:_regional_lookup_built": (PROCESS, _BUNDLED),
    "Ankimon.functions.pokemon_functions:_next_lvl_cache": (PROCESS, _BUNDLED),
    "Ankimon.functions.tm_learnset:_tm_learnsets_cache": (PROCESS, _BUNDLED),
    "Ankimon.pyobj.ankimon_shop:_DAILY_ITEMS_POOL": (PROCESS, _BUNDLED),
    "Ankimon.pyobj.ankimon_shop:_DAILY_ITEMS_POOL_GENERATION": (
        PROCESS,
        "only ever compared with itself, to reject a build interrupted by a sprite download",
    ),
    "Ankimon.pyobj.ankimon_shop:tm_move_names": (PROCESS, _BUNDLED),
    "Ankimon.functions.sprite_functions:_PATH_VALIDITY_CACHE": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.functions.sprite_functions:_PATH_VALIDITY_CACHE_GENERATION": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.functions.spinda_sprites:_jobs": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.functions.spinda_sprites:_requested": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.gui_classes.home_leaderboard:_state": (PROFILE, "forget"),
    "Ankimon.ankimon_leaderboard_web.leaderboard_data:_rankings": (
        PROCESS,
        "a public answer, used only for the same question",
    ),
    "Ankimon.gui_classes.overview_team:_SPRITE_URI_CACHE": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.ankimon_pc_web.pc_bridge:visible_part": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.ankimon_pc_web.pc_data:_english_entries": (
        PROCESS,
        "texts that ship with the add-on",
    ),
    "Ankimon.const:gen_ids": (PROCESS, "constant table"),
    "Ankimon.const:status_names": (PROCESS, "constant table"),
    "Ankimon.pixel_theme:_palettes": (PROCESS, _BUNDLED),
    "Ankimon.pyobj.battle_items:_english_descriptions": (PROCESS, _BUNDLED),
    "Ankimon.pyobj.pixel_qt:_load_font": (PROCESS, _QT),
    "Ankimon.functions.ev_items:CANDIES": (
        PROCESS,
        "constant table, filled in at import",
    ),
    "Ankimon.utils:_BUNDLED_ITEM_SPRITES": (
        PROCESS,
        "constant table, filled in at import",
    ),
    "Ankimon.functions.migration:affected_starters": (PROCESS, "constant table"),
    "Ankimon.pyobj.backup_files:backup_folders": (PROCESS, "paths fixed at import"),
    "Ankimon.pyobj.backup_files:files_to_backup": (PROCESS, "paths fixed at import"),
    "Ankimon.resources:backup_folders": (PROCESS, "paths fixed at import"),
    # --- Qt objects, hooks and process-wide bookkeeping ---
    "Ankimon.hook_registry:catch_pokemon_hooks": (
        PROCESS,
        "integrations register once per process",
    ),
    "Ankimon.hook_registry:defeat_pokemon_hooks": (
        PROCESS,
        "integrations register once per process",
    ),
    "Ankimon.menu_buttons:_mobile_battles_action": (PROCESS, _QT),
    "Ankimon.menu_buttons:_open_shell": (PROCESS, "rebuilt with the menu"),
    "Ankimon.menu_buttons:_update_actions": (PROCESS, _QT),
    "Ankimon.singletons:_WINDOW_CACHE": (PROCESS, _QT),
    "Ankimon.singletons:_items_web_window": (PROCESS, _QT),
    "Ankimon.dialog_boxes.item_wishlist.wishlist_popup:_popup": (PROCESS, _QT),
    "Ankimon.singletons:_ankidex_window": (PROCESS, _QT),
    "Ankimon.startup:_file_check_dialog": (PROCESS, _QT),
    "Ankimon.pyobj.test_window:badges": (PROCESS, _QT),
    "Ankimon.pyobj.test_window:merged_pixmap": (PROCESS, _QT),
    "Ankimon.pyobj.test_window:message_box_text": (PROCESS, _QT),
    "Ankimon.pyobj.test_window:window": (PROCESS, _QT),
    "Ankimon.reviewer_ui:_current_keys": (
        PROCESS,
        "shortcut keys from settings, refreshed by setup_reviewer_ui()",
    ),
    "Ankimon.reviewer_ui:_button_mode": (
        PROCESS,
        "button mode from settings, refreshed by setup_reviewer_ui()",
    ),
    "Ankimon.reviewer_ui:_last_button_state": (
        PROCESS,
        "what the bottom webview shows; reset whenever Anki rebuilds that HTML",
    ),
    "Ankimon.reviewer_ui:_original_shortcutkeys_wrapped": (PROCESS, _QT),
    "Ankimon.reviewer_ui:_ui_hooks_installed": (PROCESS, _QT),
    "Ankimon.utils:audio_output": (PROCESS, _QT),
    "Ankimon.utils:media_player": (PROCESS, _QT),
    "Ankimon.utils:_audio_suspended": (
        PROCESS,
        "set while the updater replaces the add-on's files",
    ),
    "Ankimon.utils:_registered_fonts": (
        PROCESS,
        "fonts already handed to QFontDatabase",
    ),
    "Ankimon.pyobj.ankimon_leaderboard:_last_sync_outcome": (
        PROCESS,
        "log de-duplication",
    ),
    "Ankimon.pyobj.trainer_card:_last_leaderboard_sync": (
        PROCESS,
        "rate limit; module-level on purpose so a rebuilt TrainerCard keeps it",
    ),
    "Ankimon.pyobj.ankimon_sync:_mobile_detection_warned": (
        PROCESS,
        "one tooltip per Anki session",
    ),
    "Ankimon.pyobj.save_transfer:_LAST_PROTECTION_NOTICE": (
        PROCESS,
        "notice de-duplication",
    ),
    "Ankimon.pyobj.update_manager_web:_sprite_check_up_to_date": (
        PROCESS,
        "sprite files are shared by every profile",
    ),
    "Ankimon.menu_buttons:game_menu": (PROCESS, _QT),
    "Ankimon.menu_buttons:profile_menu": (PROCESS, _QT),
    "Ankimon.functions.encounter_persistence:_revision": (
        PROCESS,
        "an identity marker compared with `is`; holds no save data",
    ),
    "Ankimon.sync_code:_words": (PROCESS, _BUNDLED),
    # --- Boot results (#1151 moved the boot into _start_ankimon) ---
    "Ankimon:settings_obj": (PROCESS, _BOOT),
    "Ankimon:logger": (PROCESS, _BOOT),
    "Ankimon:translator": (PROCESS, _BOOT),
    "Ankimon:ankimon_tracker_obj": (PROCESS, _BOOT),
    "Ankimon:shop_manager": (PROCESS, _BOOT),
    "Ankimon:trainer_card": (PROCESS, _BOOT),
    "Ankimon:backup_manager": (PROCESS, _BOOT),
    "Ankimon:services": (PROCESS, _BOOT),
    "Ankimon:events": (PROCESS, _BOOT),
    "Ankimon:on_webview_will_set_content": (PROCESS, _BOOT),
    "Ankimon:online_connectivity": (PROCESS, _BOOT),
    "Ankimon:ssh": (PROCESS, _BOOT),
    "Ankimon:no_more_news": (PROCESS, _BOOT),
    "Ankimon:start_asynchronous_startup": (PROCESS, _BOOT),
    "Ankimon:_on_review_card_gated": (PROCESS, _BOOT),
    # --- Not yet decided ---
    "Ankimon:collected_pokemon_ids": (
        UNREVIEWED,
        "filled with .update() at startup and never emptied: does a second profile see the first one's caught IDs?",
    ),
    "Ankimon.reviewer_ui:_collected_pokemon_ids": (
        UNREVIEWED,
        "the same set as Ankimon:collected_pokemon_ids",
    ),
    "Ankimon.reviewer_ui:_team_cycle_pokemon_ids": (
        UNREVIEWED,
        "is the team cache rebuilt before its first use in a new profile?",
    ),
    "Ankimon.reviewer_ui:_team_cycle_index": (
        UNREVIEWED,
        "goes with _team_cycle_pokemon_ids",
    ),
    "Ankimon.battle_loop:_state": (
        UNREVIEWED,
        "init_battle_state() resets only some BattleState fields: which others must not cross profiles?",
    ),
    "Ankimon.battle_loop:_main_faint_deferred": (
        UNREVIEWED,
        "can a deferral pending at profile close block the next profile?",
    ),
    "Ankimon.card_hooks:_PRE_ANSWER_STATE": (
        UNREVIEWED,
        "keyed by card id, which is per collection; normally popped by the next hook",
    ),
    "Ankimon.pyobj.ankimon_sync:_ankimon_sync_instance": (
        UNREVIEWED,
        "created once per process: is anything in it tied to the first profile?",
    ),
    "Ankimon.pyobj.database_manager:_db_instance": (
        UNREVIEWED,
        "one AnkimonDB per process; a profile switch is expected to repoint it",
    ),
    "Ankimon.pyobj.save_transfer:_MIGRATION_SCAN_STATE": (
        UNREVIEWED,
        "a background scan in flight across a profile switch",
    ),
}
