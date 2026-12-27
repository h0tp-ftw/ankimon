"""Exercise the shipped Qt menu in a clean process, outside pytest's Anki mocks."""

import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import Mock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "src/Ankimon"


def test_menu_translations():
    source = (ADDON / "menu_buttons.py").read_text(encoding="utf-8")
    keys = set(re.findall(r'"(\w+_(?:button|button_title|menu_action))"', source))
    assert {
        "report_bug_button",
        "ankimon_saves_button_title",
        "flee_menu_action",
    } <= keys
    for path in (ADDON / "lang").glob("*_text.json"):
        labels = json.loads(path.read_text(encoding="utf-8"))
        for key in keys:
            assert labels.get(key, "").strip(), (path.name, key)
        assert labels["ankimon_update_button"] in labels["release_later_body"], (
            path.name
        )


@pytest.mark.tier2
@pytest.mark.parametrize("assets", ["ready", "missing"])
def test_desktop_menu(tmp_path, assets):
    result = subprocess.run(
        [sys.executable, __file__, str(tmp_path), assets],
        cwd=ROOT,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode == 77:
        pytest.skip("Requires PyQt6")
    assert result.returncode == 0, result.stdout + result.stderr


def _entries(menu):
    actions = [a for a in menu.actions() if not a.isSeparator() and a.isVisible()]
    entries = {a.text().replace("&&", "&"): a for a in actions}
    assert entries and len(entries) == len(actions), list(entries)
    return entries


def _exercise_menu(profile, ready):
    try:
        from PyQt6.QtGui import QAction, QKeySequence
    except ImportError:
        sys.exit(77)

    sys.path.insert(0, str(ROOT))
    from harness.real_env import start_real_session

    session = start_real_session(user_path=profile, first_run=ready)
    from Ankimon import menu_buttons, singletons

    mw = session.aqt.mw
    menu = mw.pokemenu
    menu.aboutToShow.emit()
    root = _entries(menu)
    assert list(root)[:4] == ["Game", "Collection", "Profile", "Mobile & Web Reviews"]
    assert "Developer" not in root and "Debug" not in root
    assert ("Share Pokémon" in root) == ready
    groups = {key: _entries(a.menu()) for key, a in root.items() if a.menu()}
    for group in [root, *groups.values()]:
        for action in group.values():
            assert action.menuRole() == QAction.MenuRole.NoRole, action.text()

    assert ("Pokémon PC" in groups["Collection"]) == ready
    assert ("Flee from Wild Pokémon" in groups["Game"]) == ready
    assert ("Monthly Challenge" in groups["Profile"]) == ready
    assert "Use a Gift Code" in groups["Profile"]
    assert "Verify and Repair Database" in groups["Tools"]
    assert "Download Resources" in groups["Tools"]
    assert groups["Tools"]["View Logs"].shortcut() == QKeySequence("Ctrl+Shift+L")
    assert groups["Profile"]["Trainer Card"].shortcut() == QKeySequence("Ctrl+Shift+Q")
    assert list(groups["Saves & Backups"]) == [
        "Backup Manager",
        "AnkiSync…",
        "Export Save File…",
        "Import Save File…",
        "Cancel Pending Save Import",
        "Browse Pre-import Recovery Saves…",
    ]

    # The active sync session can change after the menu is built.
    sync_action = groups["Saves & Backups"]["AnkiSync…"]
    with patch.object(session.services, "_save_sync", create=True) as sync:
        sync_action.trigger()
        sync.menu.assert_called_once_with()
    with (
        patch.object(session.services, "_save_sync", None, create=True),
        patch.object(session.services.ui, "warn") as warn,
    ):
        sync_action.trigger()
        warn.assert_called_once()
        assert "AnkiSync" in warn.call_args.args[0]

    # Changing profiles can change developer access after the tree has been built.
    mw.pm.name = "dev_Test"
    menu.aboutToShow.emit()
    dev = _entries(menu)["Developer"]
    tracker = _entries(dev.menu())["Ankimon Tracker"]
    (reload_shortcut,) = session.services._reload_shortcuts
    assert tracker.shortcut() == QKeySequence("Ctrl+Shift+K")
    assert tracker.isEnabled() and reload_shortcut.isEnabled()
    mw.pm.name = "User"
    menu.aboutToShow.emit()
    assert not (dev.isVisible() or tracker.isEnabled() or reload_shortcut.isEnabled())

    mobile = root["Mobile & Web Reviews"]
    menu_buttons.update_mobile_badge(4)
    assert _entries(menu)["(4) Mobile & Web Reviews"] is mobile
    menu_buttons.update_mobile_badge(0)
    assert _entries(menu)["Mobile & Web Reviews"] is mobile

    # Check for Updates is in the Help menu, so that is marked too.
    update = groups["Help"]["Check for Updates"]
    assert update.data() == "Check for Updates", "marked while the menu was built"
    menu_buttons.update_update_badge(2)
    assert _entries(menu)["(2) Help"].menu().actions().count(update) == 1
    assert update.text() == "(2) Check for Updates"
    menu_buttons.update_update_badge(0)
    assert update.text() == "Check for Updates" and "Help" in _entries(menu)

    _check_help_and_links(groups)
    _check_web_destinations(root, groups, singletons)

    # The check for updates can answer before the menu is there.
    from Ankimon import update_notice

    parts = {
        name: Mock()
        for name in inspect.signature(menu_buttons.create_menu_actions).parameters
    }
    with (
        patch.dict(update_notice._waiting, {"version": True}),
        patch.object(menu_buttons.gift_codes, "GIFT_SERVER_URL", ""),
    ):
        menu_buttons.create_menu_actions(**parts | {"database_complete": False})
    assert "(1) Help" in _entries(mw.pokemenu)
    assert "Use a Gift Code" not in _entries(menu_buttons.profile_menu)


def _check_help_and_links(groups):
    from PyQt6.QtGui import QDesktopServices
    from PyQt6.QtWidgets import QDialog, QLabel
    from Ankimon import singletons
    from Ankimon.dialog_boxes.update_and_version import (
        update_and_version as update_windows,
    )
    from Ankimon.pyobj.error_handler import build_dialog_ui

    tracker_url = "https://github.com/h0tp-ftw/ankimon/issues"
    template = "bug_report.md"
    assert (ROOT / ".github/ISSUE_TEMPLATE" / template).is_file()
    report_url = f"{tracker_url}/new?template={template}"
    with patch.object(QDesktopServices, "openUrl") as open_url:
        groups["Help"]["Report a Bug on GitHub…"].trigger()
        groups["Help"]["Browse Issues on GitHub"].trigger()
        groups["Community"]["Trainer Leaderboard"].trigger()
        groups["Community"]["Join Discord"].trigger()
        groups["Community"]["Rate Ankimon on AnkiWeb"].trigger()
        urls = [
            report_url,
            tracker_url,
            "https://leaderboard.ankimon.com/leaderboard",
            "https://discord.gg/hcq53X5mcu",
            "https://ankiweb.net/shared/review/1908235722",
        ]
        if "Share Pokémon" in groups:
            groups["Share Pokémon"]["Open Showdown Teambuilder"].trigger()
            urls.append("https://play.pokemonshowdown.com/teambuilder")
        assert [call.args[0].toString() for call in open_url.call_args_list] == urls

    dialog = QDialog()
    build_dialog_ui(dialog, "Test", ValueError("test"), {"path": ""})
    assert any(
        f'href="{report_url}"' in label.text() and label.openExternalLinks()
        for label in dialog.findChildren(QLabel)
    )

    version = singletons.get_version_dialog()
    notes_windows = []

    class FakeNotesWindow:
        # The real window boots the web engine; the menu test only needs the
        # deferred loading and what would be shown.
        def __init__(self, title, html_content):
            self.title = title
            self.html = html_content

        def exec(self):
            notes_windows.append(self)

        def deleteLater(self):
            pass

    with (
        patch.object(update_windows, "_webengine_ready", lambda: True),
        patch.object(update_windows, "UpdateNotesWindow", FakeNotesWindow),
        patch.object(
            update_windows, "read_local_file", side_effect=[None, "# Release notes"]
        ),
    ):
        groups["Help"]["Version & Release Notes"].trigger()
        # No notes yet: the title-only placeholder, and a retry on the next open.
        assert version.loaded is False
        assert version.notes_html == ""
        assert notes_windows[-1].title == f"Ankimon {update_windows.addon_ver}"
        assert notes_windows[-1].html == f"<p>Ankimon {update_windows.addon_ver}</p>"
        groups["Help"]["Version & Release Notes"].trigger()
        assert version.loaded is True
        assert notes_windows[-1].html == "<h1>Release notes</h1>"


def _check_web_destinations(root, groups, singletons):
    # Drive the real callbacks, stopping at the boundary of the shared web shell.
    shell = Mock(current_screen=None, ready_screens={"profile", "items"})
    shell.isMinimized.return_value = False
    shell.load_screen.side_effect = lambda screen: setattr(
        shell, "current_screen", screen
    )
    with patch.object(singletons, "_items_web_window", shell):
        for action, screen in (
            (root["Mobile & Web Reviews"], "mobile"),
            (groups["Collection"]["Pokémon Team"], "team"),
            (groups["Saves & Backups"]["Backup Manager"], "backup_manager"),
            (root["Settings…"], "settings"),
            (groups["Help"]["Check for Updates"], "update_manager"),
        ):
            action.trigger()
            assert shell.current_screen == screen
        groups["Profile"]["Choose Trainer Sprite"].trigger()
        assert (
            shell.current_screen == "profile"
            and shell._pending_profile_action == "sprite"
        )
        groups["Profile"]["Trainer Card"].trigger()
        assert shell._pending_profile_action == "card"
        shell.push_screen_data.assert_called_once()
        groups["Profile"]["Use a Gift Code"].trigger()
        assert shell._pending_profile_action == "gift"
        if "Achievements" in groups["Profile"]:
            groups["Profile"]["Achievements"].trigger()
            assert shell._pending_profile_action == "badges"
            groups["Game"]["Item Bag"].trigger()
            assert shell.current_screen == "items" and shell.pending_view == "owned"
            groups["Game"]["Item Shop"].trigger()
            assert shell.pending_view == "in_shop"
            assert shell.push_screen_data.call_count == 4
            groups["Collection"]["Pokémon PC"].trigger()
            assert shell.current_screen == "pc"


if __name__ == "__main__":
    _exercise_menu(sys.argv[1], sys.argv[2] == "ready")
