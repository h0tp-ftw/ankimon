"""
gui_presenter.py — the Qt implementation of the UI presenter port.

Production wires ``services.ui`` to a ``QtPresenter`` so the few interactive
moments in the core logic (choose a move, overwrite a move when learning a 5th,
report an error) show the real dialogs. The headless agent harness keeps the
default :class:`Ankimon.ui_port.HeadlessPresenter` instead.

This module imports aqt/PyQt6 and the dialog classes, so it is GUI-only and must
never be imported headless. See :mod:`Ankimon.ui_port` for the contract.
"""

from __future__ import annotations

from aqt import gui_hooks, mw
from aqt.qt import QDialog, QTimer
from aqt.utils import showInfo, showWarning

from .classes.choose_move_dialog import MoveSelectionDialog
from .pyobj.attack_dialog import AttackDialog
from .pyobj.moveset_dialog import MovesetDialog
from .pyobj.error_handler import show_warning_with_traceback
from .utils import is_alive


def _visible_box(path):
    """The part of a sprite that isn't empty, as x, y, width, height from 0 to 1."""
    from aqt.qt import QBitmap, QImage, QRegion

    image = QImage(str(path))
    box = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
    if image.isNull() or box.isEmpty():
        return None
    width, height = image.width(), image.height()
    return [
        box.x() / width,
        box.y() / height,
        box.width() / width,
        box.height() / height,
    ]


def _save_for_page(save):
    """Replace the active Pokémon of a save summary with what the page shows."""
    from .ankimon_profile_web.card_export import picture_file
    from .ankimon_profile_web.profile_data import _local_species_name
    from .functions.sprite_functions import get_relative_sprite_path
    from .resources import addon_dir, user_path

    main = save["main"]
    if not main:
        return {**save, "main": "", "main_level": 0, "main_sprite": ""}
    sprite = get_relative_sprite_path(
        main["id"], main["shiny"], main["gender"], main["name"]
    )
    return {
        **save,
        "main": _local_species_name(main["name"], main["id"]),
        "main_level": main["level"],
        "main_shiny": main["shiny"],
        "main_gift": main["gift"],
        "main_sprite": sprite,
        "main_box": _visible_box(picture_file(sprite, addon_dir, user_path) or ""),
    }


class QtPresenter:
    """Shows real Qt dialogs for the UI-port interactions."""

    def __init__(self):
        self._battle_items = None
        self._sync_window = None
        gui_hooks.reviewer_will_end.append(self._close_battle_items)

    def _close_battle_items(self) -> None:
        if self._battle_items is not None:
            self._battle_items.reject()

    def show_battle_items(self) -> None:
        """Open one picker without blocking the reviewer's WebEngine callback."""
        from .pyobj.battle_items import BattleItemsDialog
        from .singletons import get_item_window

        if self._battle_items is not None:
            return
        dialog = BattleItemsDialog(get_item_window(), parent=mw)
        self._battle_items = dialog
        dialog.finished.connect(self._battle_items_closed)
        dialog.show()
        dialog.activateWindow()

    def _battle_items_closed(self) -> None:
        self._battle_items.deleteLater()
        self._battle_items = None
        if getattr(mw, "state", None) == "review":
            mw.activateWindow()
            mw.reviewer.web.setFocus()

    def get_evolution_window(self):
        from .singletons import get_evo_window

        return get_evo_window()

    def run_on_main(self, callback):
        """Run ``callback`` on the GUI thread (e.g. after a worker commits)."""
        mw.taskman.run_on_main(callback)

    def confirm_ev_reset(self, pokemon_name, evs):
        from aqt.qt import QApplication, QMessageBox, Qt

        labels = {
            "hp": "HP",
            "atk": "Attack",
            "def": "Defense",
            "spa": "Sp. Attack",
            "spd": "Sp. Defense",
            "spe": "Speed",
        }
        spread = ", ".join(
            f"{evs[key]} {label}" for key, label in labels.items() if evs.get(key)
        )
        dialog = QMessageBox(QApplication.activeWindow() or mw)
        dialog.setWindowTitle("Fresh-Start Mochi")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(f"Reset {pokemon_name}’s EVs to zero?")
        dialog.setInformativeText(
            f"This removes {spread} and uses one Fresh-Start Mochi."
        )
        cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
        reset = dialog.addButton("Reset EVs", QMessageBox.ButtonRole.AcceptRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        try:
            dialog.exec()
            return dialog.clickedButton() == reset
        finally:
            dialog.deleteLater()

    def choose_move(self, attacks):
        attacks = list(attacks)
        if not attacks:
            # A zero-row modal has nothing to select and nothing to explain, so
            # never open one: the caller already falls back to its own move when
            # this returns None.
            return None
        # Parent to mw and force it to the front: a parentless QDialog can
        # spawn behind the main Anki window (or the Ankimon battle popup)
        # with no taskbar/focus cue on some window managers — exec() still
        # blocks the calling turn on it, so the battle silently freezes with
        # nothing in the logs, since nothing actually failed; the dialog is
        # just invisible. (finding: turns stopped advancing despite correct
        # review answers, with controls.allow_to_choose_moves enabled.)
        dialog = MoveSelectionDialog(attacks, parent=mw)
        # Let exec() establish modality and show the dialog first, then raise
        # and activate it on the next event-loop iteration so it cannot appear
        # behind the Anki/battle windows.
        QTimer.singleShot(
            0,
            lambda: (
                dialog.raise_(),
                dialog.activateWindow(),
            ),
        )
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_move:
                return dialog.selected_move
            return None
        finally:
            dialog.deleteLater()

    def choose_attack_to_replace(self, attacks, new_attack):
        dialog = AttackDialog(list(attacks), new_attack, parent=mw)
        QTimer.singleShot(
            0,
            lambda: (
                dialog.raise_(),
                dialog.activateWindow(),
            ),
        )
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                return dialog.selected_attack
            return None
        finally:
            dialog.deleteLater()

    def choose_moveset(self, pokemon_name, attacks, new_attacks):
        """Show :class:`MovesetDialog` and return the user's choice.

        Parameters
        ----------
        pokemon_name : str
            Display name of the Pokemon learning the moves.
        attacks : Sequence[str]
            Raw move ids the Pokemon currently knows.
        new_attacks : Sequence[str]
            Raw move ids newly available from the levels just gained.

        Returns
        -------
        list of str or None
            The chosen moveset, or None if the user kept the current moves.
        """
        dialog = MovesetDialog(
            pokemon_name, list(attacks), list(new_attacks), parent=mw
        )
        QTimer.singleShot(
            0,
            lambda: (
                dialog.raise_(),
                dialog.activateWindow(),
            ),
        )
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                return dialog.selected_moves
            return None
        finally:
            dialog.deleteLater()

    def refresh_mobile(self):
        """Update the open review screen without creating a window or sending stats."""
        from .singletons import _items_web_window as window

        if is_alive(window) and window.current_screen == "mobile":
            window.refresh_live_screen()

    def enter_sync_code(self, back=False):
        return self._ask_sync(
            {
                "step": "join",
                "window": "AnkiSync",
                "title": "Type the words from your other computer",
                "message": "",
                "options": ["Join"],
                "back": back,
            }
        )

    def choose_sync(
        self,
        title,
        message,
        options=(),
        *,
        step="ask",
        window="Ankimon",
        flip=None,
        **details,
    ):
        """Show one step in the AnkiSync window. Closing it means Cancel."""
        if details.get("save"):
            details["save"] = _save_for_page(details["save"])
        if "saves" in details:
            details["saves"] = [_save_for_page(save) for save in details["saves"]]
        options = list(options)
        if step == "ask" and len(options) > 1:
            step = "menu"  # One row for each, instead of one button
        return self._ask_sync(
            {
                "step": step,
                "window": window,
                "title": title,
                "message": message,
                "options": options,
                **details,
            },
            flip,
        )

    def _ask_sync(self, step, flip=None):
        from .pyobj.ankisync_window import AnkiSyncWindow

        # Steps that follow each other share one window. It is taken out while
        # it waits, so that a nested question gets a window of its own.
        window, self._sync_window = self._sync_window, None
        if not is_alive(window):
            window = AnkiSyncWindow(mw)
        try:
            return window.ask(step, flip)
        finally:
            self._retire_sync_window()
            self._sync_window = window
            # The next step often waits for a worker. Its page is loaded already.
            QTimer.singleShot(5000, self._retire_sync_window)

    def _retire_sync_window(self):
        window, self._sync_window = self._sync_window, None
        if is_alive(window):
            window.deleteLater()

    def sync_error(self, message, action=""):
        """Say why AnkiSync stopped. True if the player chose ``action``."""
        answer = self.choose_sync(
            "AnkiSync is paused",
            message,
            [action] if action else [],
            window="AnkiSync",
            dismiss="Close",
        )
        return answer == 0

    def sync_notice(self, message):
        from html import escape
        from aqt.utils import tooltip

        tooltip(escape(message).replace("\n", "<br>"), parent=mw, period=6000)

    def notify(self, level, message):
        if level == "warning":
            showWarning(str(message))
        else:
            showInfo(str(message))

    def show_rare_encounter_alert(
        self,
        name,
        *,
        shiny=False,
        groups=(),
        pokemon_id=0,
        pokemon_name=None,
        gender="N",
        individual=None,
    ):
        """Show the Rare Encounter Alert pop-up (dialog_boxes/rare_encounter_alerts)."""
        from .dialog_boxes.rare_encounter_alerts.rare_encounter_alerts import (
            show_rare_encounter_alert,
        )

        return bool(
            show_rare_encounter_alert(
                name,
                shiny=shiny,
                groups=groups,
                pokemon_id=pokemon_id,
                pokemon_name=pokemon_name,
                gender=gender,
                individual=individual,
            )
        )

    def show_anki_update(self, news):
        """Open the window about updating Anki. Its page loads first."""
        from .dialog_boxes.anki_update.anki_update_window import AnkiUpdateWindow

        AnkiUpdateWindow(news)

    def show_wishlist_popup(self, message, *, detail="", items=(), shop_button=False):
        """Open the Item Wishlist pop-up. It never blocks a review.

        Returns True once the notice went to a loaded page, so the caller can
        tell a delivered alert from one still waiting for the window."""
        from .dialog_boxes.item_wishlist.wishlist_popup import show_wishlist_popup

        return bool(
            show_wishlist_popup(
                message, detail=detail, items=items, shop_button=shop_button
            )
        )

    def warn(self, message):
        showWarning(str(message))

    def report_error(self, exception, message=""):
        show_warning_with_traceback(exception=exception, message=message)
