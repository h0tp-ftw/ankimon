"""The native Ankimon menu, built on the GUI thread after startup."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from aqt import mw
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import QMenu

from .functions import gift_codes
from .functions.url_functions import browse_issues, open_leaderboard_url
from .gui_classes.check_files import FileCheckerApp
from .pyobj.download_sprites import show_agreement_and_download_dialog
from .pyobj.save_transfer import (
    browse_recovered_saves,
    cancel_pending_save_import_async,
    export_save,
    import_save,
)
from . import update_notice
from .services import services
from .utils import is_alive, is_dev_mode, is_main_thread

if TYPE_CHECKING:
    from .gui_entities import (
        Credits,
        IDTableWidget,
        License,
        NatureTableWidget,
        TableWidget,
        Version_Dialog,
    )
    from .pokedex.pokedex_obj import Pokedex
    from .pyobj.achievement_window import AchievementWindow
    from .pyobj.ankimon_shop import PokemonShopManager
    from .pyobj.ankimon_tracker_window import AnkimonTrackerWindow
    from .pyobj.backup_manager import BackupManager
    from .pyobj.InfoLogger import ShowInfoLogger
    from .pyobj.item_window import ItemWindow
    from .pyobj.settings import Settings
    from .pyobj.settings_window import SettingsWindow
    from .pyobj.test_window import TestWindow
    from .pyobj.trainer_card import TrainerCard


_MENU_RECORD = "_ankimon_menubar_menu"
_mobile_battles_action: Optional[QAction] = None
_update_actions: tuple = ()  # The Help menu and its Check for Updates
_open_shell: Optional[Callable] = None  # Opens Ankimon's window at a screen


def _menu_text(key: str) -> str:
    # Qt interprets a single ampersand as a keyboard mnemonic on Windows.
    return services.translator.translate(key).replace("&", "&&")


def _submenu(parent: QMenu, key: str) -> QMenu:
    menu = parent.addMenu(_menu_text(key))
    menu.menuAction().setMenuRole(QAction.MenuRole.NoRole)
    return menu


def _action(
    menu: QMenu, key: str, callback: Callable, shortcut: Optional[str] = None
) -> QAction:
    action = QAction(_menu_text(key), menu)
    # macOS otherwise moves e.g. Settings and About into Anki's app menu.
    action.setMenuRole(QAction.MenuRole.NoRole)
    if shortcut:
        action.setShortcut(QKeySequence(shortcut))
    # Don't pass triggered(bool) to callbacks with optional parameters.
    action.triggered.connect(lambda checked=False: callback())
    menu.addAction(action)
    return action


def _add_leaderboard_menu(parent: QMenu, open_shell_at: Callable) -> None:
    from .gui_classes import home_leaderboard, streak_popup

    menu = _submenu(parent, "leaderboard_button")
    _action(
        menu,
        "open_leaderboard_button",
        lambda: open_shell_at("leaderboard"),
        "Alt+Shift+L",
    )
    _action(menu, "sync_leaderboard_button", home_leaderboard.sync_now, "Alt+Shift+S")
    _action(
        menu,
        "leaderboard_settings_button",
        lambda: open_shell_at("settings").open_setting(home_leaderboard.SETTING),
        "Alt+Shift+C",
    )
    home = _action(menu, "home_leaderboard_button", home_leaderboard.toggle_home)
    home.setCheckable(True)
    menu.aboutToShow.connect(lambda: home.setChecked(home_leaderboard._shown()))
    _action(menu, "streak_button", streak_popup.show_streak)
    _action(menu, "leaderboard_website_button", open_leaderboard_url)
    _action(
        menu,
        "reset_window_button",
        lambda: open_shell_at("leaderboard").reset_geometry(),
    )


def create_menu_actions(
    database_complete: bool,
    item_window: ItemWindow,
    test_window: TestWindow,
    achievement_bag: AchievementWindow,
    open_team_builder: Callable,
    export_to_pkmn_showdown: Callable,
    export_all_pkmn_showdown: Callable,
    flex_pokemon_collection: Callable,
    eff_chart: TableWidget,
    gen_id_chart: IDTableWidget,
    nature_chart: NatureTableWidget,
    credits: Credits,
    license: License,
    open_help_window: Callable,
    report_bug: Callable,
    rate_addon_url: Callable,
    version_dialog: Version_Dialog,
    trainer_card: TrainerCard,
    ankimon_tracker_window: AnkimonTrackerWindow,
    logger: ShowInfoLogger,
    settings_window: SettingsWindow,
    shop_manager: PokemonShopManager,
    pokedex_window: Pokedex,
    ankimon_key,
    join_discord_url: Callable,
    settings_obj: Settings,
    addon_dir: Path,
    backup_manager: BackupManager,
):
    from .pyobj.db_diagnostics import trigger_database_diagnostics
    from .reloader import restart_ankimon
    from .singletons import get_items_window, get_nature_chart, swap_ankimon_account

    # Keep the two live submenu handles used by the battle and challenge harnesses.
    global game_menu, profile_menu, _mobile_battles_action, _update_actions, _open_shell
    root = QMenu("&" + _menu_text("ankimon_button_title"), mw)
    root.menuAction().setMenuRole(QAction.MenuRole.NoRole)

    def _open_shell_at(screen, view=None, action=None):
        # Every web-shell screen (Items/Shop, Ankidex, Profile, Team, PC, Settings,
        # Mobile) lives in the one unified shell window, resolved through the
        # singletons factory (never raw mw). `view` (Items only) forces the Mart
        # vs Bag filter; `action` (Profile only) selects the trainer card, sprite
        # picker, gift code or badge case even if Profile is already open. Both are
        # consumed by the next push. Only touch the profile action when actually opening
        # Profile, so opening another screen can't clobber a queued action (or
        # leave a stale one behind).
        w = get_items_window(backup_manager=backup_manager)
        if view is not None:
            w.pending_view = view
        if screen == "profile":
            w._pending_profile_action = action
        elif screen == "leaderboard":
            w.pending_trainer = action
        if w.isMinimized():
            w.showNormal()
        if w.current_screen != screen:
            w.load_screen(screen)
        elif (
            (view is not None or action) and screen in w.ready_screens and w.isVisible()
        ):
            # Already on this fully-loaded screen — re-push so the requested
            # view/action applies immediately. Hidden/loading screens get it via
            # the showEvent / loadFinished push.
            w.push_screen_data()
        w.show()
        w.raise_()
        w.activateWindow()
        return w

    _open_shell = _open_shell_at

    def _open_settings_from_addons():
        # Tools -> Add-ons -> Config can be clicked with no profile open.
        if getattr(mw, "col", None) is None or services.settings is None:
            return
        _open_shell_at("settings")

    addon_manager = getattr(mw, "addonManager", None)
    if (
        addon_manager is not None
        and callable(getattr(addon_manager, "addonFromModule", None))
        and callable(getattr(addon_manager, "setConfigAction", None))
    ):
        addon_package = addon_manager.addonFromModule(__name__.split(".")[0])
        if addon_package:
            addon_manager.setConfigAction(addon_package, _open_settings_from_addons)

    # Play. Keep the shop available even if the resource download is incomplete.
    game_menu = _submenu(root, "ankimon_game_button_title")
    if database_complete:
        _action(
            game_menu,
            "open_ankimon_window_button",
            test_window.open_dynamic_window,
            ankimon_key,
        )

        def _refresh_flee_action():
            flee_action.setChecked(
                bool(getattr(services.tracker, "flee_requested", False))
            )

        def _toggle_flee():
            from .reviewer_ui import flee_menu_function

            flee_menu_function()
            _refresh_flee_action()

        flee_action = _action(game_menu, "flee_menu_action", _toggle_flee)
        flee_action.setCheckable(True)
        # A new encounter can also clear a queued flee.
        game_menu.aboutToShow.connect(_refresh_flee_action)
        game_menu.addSeparator()
        _action(game_menu, "itembag_button", lambda: _open_shell_at("items", "owned"))
    _action(game_menu, "item_shop_button", lambda: _open_shell_at("items", "in_shop"))

    collection_menu = _submenu(root, "ankimon_collection_button_title")
    if database_complete:
        _action(collection_menu, "pokemon_pc_button", lambda: _open_shell_at("pc"))
    _action(
        collection_menu, "choose_pokemon_team_button", lambda: _open_shell_at("team")
    )
    if database_complete:
        _action(collection_menu, "ankidex_button", lambda: _open_shell_at("ankidex"))

    profile_menu = _submenu(root, "ankimon_profile_button_title")
    _action(
        profile_menu,
        "trainer_card_button",
        lambda: _open_shell_at("profile", action="card"),
        "Ctrl+Shift+Q",
    )
    _action(
        profile_menu,
        "choose_trainer_sprite_button",
        lambda: _open_shell_at("profile", action="sprite"),
    )
    if gift_codes.GIFT_SERVER_URL:
        _action(
            profile_menu,
            "gift_code_button",
            lambda: _open_shell_at("profile", action="gift"),
        )
    if database_complete:

        def _open_monthly_challenge():
            from .pyobj.pokemon_trade import check_and_award_monthly_pokemon

            check_and_award_monthly_pokemon(logger, reclaim=True)

        profile_menu.addSeparator()
        _action(
            profile_menu,
            "achievements_button",
            lambda: _open_shell_at("profile", action="badges"),
        )
        monthly = _action(
            profile_menu, "monthly_challenge_button", _open_monthly_challenge
        )
        monthly.setObjectName("ankimon_monthly_challenge")

    # Keep the pending count visible without having to open a submenu.
    _mobile_battles_action = _action(
        root, "mobile_reviews_button", lambda: _open_shell_at("mobile")
    )
    _mobile_battles_action.setData(_mobile_battles_action.text())
    try:
        # Profile-open may already have restored the badge before the menu existed.
        update_mobile_badge(services.db.get_pending_mobile_count())
    except Exception:
        pass

    root.addSeparator()
    charts_menu = _submenu(root, "ankimon_charts_button_title")
    _action(charts_menu, "eff_chart_button", eff_chart.show_eff_chart)
    _action(
        charts_menu,
        "nature_chart_button",
        lambda: get_nature_chart().show_nature_chart(),
    )
    _action(charts_menu, "gen_chart_button", gen_id_chart.show_gen_chart)

    if database_complete:
        export_menu = _submenu(root, "ankimon_export_button_title")
        _action(export_menu, "export_main_pokemon_button", export_to_pkmn_showdown)
        _action(export_menu, "export_all_pokemon_button", export_all_pkmn_showdown)
        _action(export_menu, "open_showdown_teambuilder_button", open_team_builder)
        export_menu.addSeparator()
        _action(
            export_menu,
            "export_all_pokemon_to_pokepaste_button",
            flex_pokemon_collection,
        )

    community_menu = _submenu(root, "ankimon_community_button_title")
    _add_leaderboard_menu(community_menu, _open_shell_at)
    _action(community_menu, "join_discord_button", join_discord_url)
    _action(community_menu, "rate_this_button", rate_addon_url)

    def _open_save_sync():
        session = getattr(services, "_save_sync", None)
        if session is not None:
            session.menu()
        else:
            services.ui.warn(
                "Open a profile with Anki media sync support to use AnkiSync."
            )

    # A save can need recovery even on an installation missing game assets.
    def _cancel_pending_save_import_in_backup_manager():
        window = _open_shell_at("backup_manager")
        try:
            context = backup_manager.capture_context(require_backup_path=False)
            cancel_pending_save_import_async(context, notify=window.show_backup_notice)
        except Exception as error:
            window.show_backup_notice(str(error), True)

    root.addSeparator()
    saves_menu = _submenu(root, "ankimon_saves_button_title")
    _action(
        saves_menu, "backup_manager_button", lambda: _open_shell_at("backup_manager")
    )
    _action(saves_menu, "ankisync_button", _open_save_sync)
    saves_menu.addSeparator()
    _action(saves_menu, "export_save_button", lambda: export_save(mw))
    _action(saves_menu, "import_save_button", lambda: import_save(mw))
    saves_menu.addSeparator()
    _action(
        saves_menu,
        "cancel_save_import_button",
        _cancel_pending_save_import_in_backup_manager,
    )
    _action(saves_menu, "recovery_saves_button", browse_recovered_saves)

    tools_menu = _submenu(root, "ankimon_tools_button_title")
    _action(tools_menu, "download_resources_button", show_agreement_and_download_dialog)
    _action(tools_menu, "ankimon_file_checker_button", lambda: FileCheckerApp().exec())
    tools_menu.addSeparator()
    _action(tools_menu, "database_diagnostics_button", trigger_database_diagnostics)
    _action(tools_menu, "logger_button", logger.toggle_log_window, "Ctrl+Shift+L")

    def _open_encounter_simulator():
        from .pyobj.encounter_simulator_dialog import EncounterSimulatorDialog

        # Keep the parentless WebEngine dialog alive after the callback returns.
        if not is_alive(getattr(mw, "_encounter_simulator_dialog", None)):
            mw._encounter_simulator_dialog = EncounterSimulatorDialog(addon_dir)
        dlg = mw._encounter_simulator_dialog
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    developer_menu = _submenu(root, "ankimon_debug_button_title")
    _action(
        developer_menu,
        "ankimon_tracker_button",
        ankimon_tracker_window.toggle_window,
        "Ctrl+Shift+K",
    )
    _action(developer_menu, "encounter_simulator_button", _open_encounter_simulator)
    developer_menu.addSeparator()
    _action(developer_menu, "switch_account_button", swap_ankimon_account)
    _action(developer_menu, "restart_ankimon_button", restart_ankimon)

    def update_dev_actions_visibility():
        enabled = is_dev_mode()
        developer_menu.menuAction().setVisible(enabled)
        # A hidden submenu alone doesn't disable its keyboard shortcuts.
        for action in developer_menu.actions():
            action.setEnabled(enabled)
        # The dedicated startup shortcut is the only owner of Ctrl+Shift+R.
        for shortcut in getattr(services, "_reload_shortcuts", ()) or ():
            if is_alive(shortcut):
                shortcut.setEnabled(enabled)

    root.aboutToShow.connect(update_dev_actions_visibility)
    update_dev_actions_visibility()

    _action(root, "ankimon_settings_button", lambda: _open_shell_at("settings"))

    help_menu = _submenu(root, "ankimon_help_button_title")
    _action(help_menu, "open_help_guide_button", open_help_window)
    _action(help_menu, "report_bug_button", report_bug)
    _action(help_menu, "browse_issues_button", browse_issues)
    help_menu.addSeparator()
    update_action = _action(
        help_menu, "ankimon_update_button", lambda: _open_shell_at("update_manager")
    )
    _update_actions = (help_menu.menuAction(), update_action)
    for marked in _update_actions:
        marked.setData(marked.text())
    update_update_badge(len(update_notice.waiting()))
    _action(help_menu, "ankimon_version_button", version_dialog.open)
    help_menu.addSeparator()
    _action(help_menu, "ankimon_credits_button", credits.show_window)
    _action(help_menu, "ankimon_about_and_license_button", license.show_window)

    # Install only the complete tree. Its child menus own their actions, so a
    # second startup retires the old shortcuts along with the old menu.
    previous = getattr(services, _MENU_RECORD, None)
    if is_alive(previous):
        mw.form.menubar.removeAction(previous.menuAction())
        previous.deleteLater()
    mw.pokemenu = root
    mw.form.menubar.addMenu(root)
    setattr(services, _MENU_RECORD, root)


def _set_badge(action: Optional[QAction], count: int) -> None:
    """Update the translated label only when the menu exists on the GUI thread."""
    try:
        if not is_main_thread() or not is_alive(action):
            return
        label = action.data()
        action.setText(f"({count}) {label}" if count and count > 0 else label)
    except Exception:
        pass  # A badge update must never interrupt sync or profile startup.


def update_mobile_badge(count: int) -> None:
    _set_badge(_mobile_battles_action, count)


def update_update_badge(count: int) -> None:
    """Mark Check for Updates, and Help, which it is in."""
    for action in _update_actions:
        _set_badge(action, count)
