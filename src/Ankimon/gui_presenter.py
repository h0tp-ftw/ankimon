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


class QtPresenter:
    """Shows real Qt dialogs for the UI-port interactions."""

    def __init__(self):
        self._battle_items = None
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
        from .singletons import _items_web_window as window, is_alive

        if is_alive(window) and window.current_screen == "mobile":
            window.refresh_live_screen()

    def enter_sync_code(self):
        from aqt.qt import QInputDialog

        code, ok = QInputDialog.getMultiLineText(
            mw,
            "Join AnkiSync",
            "Enter all 12 words from your other computer.\n"
            "You can also paste an older 32-character pairing code.",
        )
        return code if ok else None

    def choose_sync(self, title, message, options=(), *, pairing_code=None):
        """Keep player names plain text and make Cancel the default."""
        from aqt.qt import (
            QApplication,
            QDialogButtonBox,
            QLabel,
            QListWidget,
            Qt,
            QVBoxLayout,
        )

        from .functions.gui_functions import set_window_icon

        dialog = QDialog(mw)
        set_window_icon(dialog)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(570)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(14)
        heading = QLabel(title)
        font = heading.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() + 3)
        heading.setFont(font)
        layout.addWidget(heading)
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        label.setText(message)
        layout.addWidget(label)
        buttons = QDialogButtonBox()
        standard = QDialogButtonBox.StandardButton
        if pairing_code:
            words = QLabel()
            words.setTextFormat(Qt.TextFormat.PlainText)
            words.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
                | Qt.TextInteractionFlag.TextSelectableByKeyboard
            )
            words.setFont(font)
            words.setText(pairing_code)
            layout.addWidget(words)
            copy = buttons.addButton(
                "Copy code", QDialogButtonBox.ButtonRole.ActionRole
            )
            copy.setAutoDefault(False)

            def copy_code():
                QApplication.clipboard().setText(pairing_code)
                copy.setText("Copied")

            copy.clicked.connect(copy_code)
        if options:
            proceed = buttons.addButton(standard.Ok)
            proceed.setAutoDefault(False)
            if len(options) == 1:
                proceed.setText(options[0])
            else:
                actions = QListWidget()
                actions.addItems(list(options))
                actions.setWordWrap(True)
                # Draw focus at the row edge. The native Windows focus rect
                # otherwise paints a second highlight inside the padding.
                actions.setStyleSheet(
                    "QListWidget { outline: none; }"
                    "QListWidget::item { padding: 6px; border: 1px solid transparent; }"
                    "QListWidget::item:selected { background: palette(highlight);"
                    " color: palette(highlighted-text); }"
                    "QListWidget::item:focus { border-color: palette(text); }"
                )
                layout.addWidget(actions)
                actions.ensurePolished()
                actions.setFixedHeight(
                    sum(actions.sizeHintForRow(i) for i in range(min(6, len(options))))
                    + 2 * actions.frameWidth()
                )
                proceed.setText("Continue")
                proceed.setEnabled(False)
                # Qt can give row zero focus on show without a selection.
                actions.itemSelectionChanged.connect(
                    lambda: proceed.setEnabled(bool(actions.selectedItems()))
                )
            buttons.accepted.connect(dialog.accept)
        cancel = buttons.addButton(standard.Cancel if options else standard.Close)
        cancel.setDefault(True)
        cancel.setFocus()
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.resize(
            dialog.minimumWidth(), layout.totalHeightForWidth(dialog.minimumWidth())
        )
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted and options:
                if len(options) == 1:
                    return 0
                selected = actions.selectedItems()
                return actions.row(selected[0]) if selected else None
            return None
        finally:
            dialog.deleteLater()

    def sync_notice(self, message):
        from html import escape
        from aqt.utils import tooltip

        tooltip(escape(message).replace("\n", "<br>"), parent=mw, period=6000)

    def notify(self, level, message):
        if level == "warning":
            showWarning(str(message))
        else:
            showInfo(str(message))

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
