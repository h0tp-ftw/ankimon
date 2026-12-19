from functools import partial

from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QLabel
from PyQt6.QtGui import QFont, QPixmap, QShortcut, QKeySequence
from PyQt6.QtCore import Qt, QEvent, QTimer

from ..functions.pokedex_functions import find_details_move
from ..move_names import format_move_name, format_move_description
from ..resources import addon_dir
from ..services import services
from ..ui_port import FLEE_CHOICE
from ..utils import load_custom_font
import random


def _is_mariomon_move_ui() -> bool:
    """Return True when the active battle/companion uses the Mariomon UI."""
    try:
        tracker = getattr(services, "tracker", None)
        scene = str(getattr(tracker, "battlescene_file", "") or "")
        if scene.startswith("mariomon_"):
            return True
        settings = getattr(services, "settings", None)
        main_pkmn = getattr(services, "main_pokemon", None)
        pid = int(getattr(main_pkmn, "id", 0) or 0)
        if settings is not None and settings.get("misc.mariomon", False) and 20001 <= pid <= 20162:
            return True
    except Exception:
        pass
    return False


# Digit selection exists only for Key_1..Key_9, so one range bounds both the
# QShortcut loop and the keyPressEvent handler, and the two cannot drift apart
# into different limits. An unmodified digit is claimed by the shortcut whether
# it arrives from a real keyboard or from sendEvent(), which reaches
# QApplication::notify and so consults the shortcut map too; keyPressEvent
# handles the digits the shortcut cannot match, Shift+digit above all.
DIGIT_SHORTCUT_COUNT = Qt.Key.Key_9 - Qt.Key.Key_1 + 1

# Ctrl/Alt/Meta chords belong to Anki or another add-on. Shift is deliberately
# NOT in this set: on AZERTY-style layouts the digit row *is* Shift+key, so
# excluding it makes 1-9 unreachable there, and a controller mapper that emits
# its digits with Shift held would silently do nothing.
CHORD_MODIFIERS = (Qt.KeyboardModifier.ControlModifier
                   | Qt.KeyboardModifier.AltModifier
                   | Qt.KeyboardModifier.MetaModifier)

class MoveSelectionDialog(QDialog):
    def __init__(self, mainpokemon_attacks, parent=None):
        """``parent`` should always be the main window: a parentless dialog
        can spawn with no stacking/focus cue on some window managers, so
        exec() blocks the calling turn on a dialog nobody can see."""
        super().__init__(parent)
        self.setWindowTitle("Select a Move")
        self.resize(300, 200)
        self.selected_move = None
        self.mainpokemon_attacks = list(mainpokemon_attacks)
        # What each row selects: the moves, then fleeing as the last row.
        self.choices = [*self.mainpokemon_attacks, FLEE_CHOICE] if self.mainpokemon_attacks else []
        self.current_selection = 0
        self._mariomon_ui = _is_mariomon_move_ui() and bool(self.mainpokemon_attacks)
        self._move_details = []

        # Close on the next event-loop turn so a controller's synchronous
        # press/release pair finishes before exec() returns to the presenter.
        # Owning the timer lets hide/reject cancel it and destruction clean it up.
        self._accept_timer = QTimer(self)
        self._accept_timer.setSingleShot(True)
        self._accept_timer.timeout.connect(self.accept)

        self.move_labels = []
        if self._mariomon_ui:
            self._build_mariomon_layout()
        else:
            self._build_default_layout()
        self.update_highlight()

    def _build_default_layout(self):
        layout = QVBoxLayout(self)
        if self.mainpokemon_attacks:
            title = ("Press a number or click to select a move.\n"
                     "Use Up/Down, then Enter or Space.")
        else:
            # The usual title names three actions that cannot work here. Say
            # what the dialog is and how to leave it instead.
            title = ("No moves available.\n"
                     "Press Escape or Enter to close.")
        title_label = QLabel(title)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setFont(QFont("Arial", 14, QFont.Weight.Bold))
        layout.addWidget(title_label)

        self.move_labels = []
        for index, move in enumerate(self.choices):
            if index < DIGIT_SHORTCUT_COUNT:
                shortcut = QShortcut(QKeySequence(str(index + 1)), self)
                # Controller tools that send keys to focusObject() need only
                # window-scoped shortcuts once the presenter activates this modal.
                shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
                shortcut.setAutoRepeat(False)
                shortcut.activated.connect(partial(self.select_move, index))

            if move == FLEE_CHOICE:
                flee_text = services.translator.translate("flee_menu_action")
                move_label = QLabel(f"{index + 1}. {flee_text}")
            else:
                # find_details_move returns None on its exception path; fall back to
                # the raw name rather than raising out of the constructor, which
                # would kill the turn before exec() ever ran.
                move_detail = find_details_move(move) or {}
                move_name = format_move_name(move_detail.get('name', move))
                short_desc = format_move_description(move, move_detail.get('shortDesc', 'Unknown'))
                long_desc = format_move_description(move, move_detail.get('desc', 'No description available'))
                move_label = QLabel(f"{index + 1}. {move_name}({move_detail.get('basePower', 'Unknown')}): {short_desc}")
                move_label.setToolTip(long_desc)
            move_label.setFont(QFont("Arial", 12))
            move_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            # One filter on the dialog, rather than a closure per label: an
            # assigned mousePressEvent holds label -> closure -> dialog -> label
            # alive every turn until the cycle collector gets to it.
            move_label.installEventFilter(self)
            layout.addWidget(move_label)
            self.move_labels.append(move_label)

    def _build_mariomon_layout(self):
        self.setWindowTitle("Select a Move")
        self.resize(560, 195)
        self.setStyleSheet(
            "QDialog { background-color: #384048; }"
            "QFrame#mariomonPanel { background-color: #F8F8F8; border: 4px solid #8E7AE6; border-radius: 4px; }"
        )
        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(6)

        moves_panel = QFrame(self)
        moves_panel.setObjectName("mariomonPanel")
        grid = QGridLayout(moves_panel)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)

        move_font = load_custom_font(28, 1)
        flee_font = load_custom_font(22, 1)
        move_count = len(self.mainpokemon_attacks)
        self.move_labels = []
        for index, move in enumerate(self.choices):
            if index < DIGIT_SHORTCUT_COUNT:
                shortcut = QShortcut(QKeySequence(str(index + 1)), self)
                shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
                shortcut.setAutoRepeat(False)
                shortcut.activated.connect(partial(self.select_move, index))

            if move == FLEE_CHOICE:
                flee_text = services.translator.translate("flee_menu_action")
                self._move_details.append(
                    {
                        "name": f"{index + 1}. {flee_text}",
                        "type": "Run",
                        "power": "—",
                        "short": "End the wild encounter without gaining EXP or catching.",
                        "is_flee": True,
                    }
                )
                lbl = QLabel(f"  {index + 1}. {flee_text}")
                lbl.setFont(flee_font)
                lbl.setToolTip(flee_text)
                lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                lbl.setCursor(Qt.CursorShape.PointingHandCursor)
                lbl.installEventFilter(self)
                grid.addWidget(lbl, (move_count + 1) // 2, 0, 1, 2)
                self.move_labels.append(lbl)
                continue

            move_detail = find_details_move(move) or {}
            move_name = format_move_name(move_detail.get("name", move))
            short_desc = format_move_description(move, move_detail.get("shortDesc", ""))
            long_desc = format_move_description(move, move_detail.get("desc", "No description available"))
            self._move_details.append(
                {
                    "name": move_name,
                    "type": str(move_detail.get("type") or "Normal"),
                    "power": move_detail.get("basePower", "—"),
                    "short": short_desc,
                }
            )
            lbl = QLabel(f"  {move_name}")
            lbl.setFont(move_font)
            lbl.setToolTip(long_desc)
            lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            lbl.setCursor(Qt.CursorShape.PointingHandCursor)
            lbl.installEventFilter(self)
            grid.addWidget(lbl, index // 2, index % 2)
            self.move_labels.append(lbl)

        info_panel = QFrame(self)
        info_panel.setObjectName("mariomonPanel")
        info_panel.setMinimumWidth(195)
        info_layout = QVBoxLayout(info_panel)
        info_layout.setContentsMargins(12, 10, 12, 10)
        info_layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self._info_type_icon = QLabel(info_panel)
        self._info_type_icon.setFixedHeight(22)
        self._info_pwr_label = QLabel("PWR —", info_panel)
        self._info_pwr_label.setFont(load_custom_font(26, 1))
        self._info_pwr_label.setStyleSheet("color: #384048; background: transparent;")
        top_row.addWidget(self._info_type_icon)
        top_row.addWidget(self._info_pwr_label, 1)

        self._info_type_label = QLabel("TYPE/Normal", info_panel)
        self._info_type_label.setFont(load_custom_font(26, 1))
        self._info_type_label.setStyleSheet("color: #384048; background: transparent;")

        self._info_desc_label = QLabel("", info_panel)
        self._info_desc_label.setFont(QFont("Arial", 9))
        self._info_desc_label.setWordWrap(True)
        self._info_desc_label.setStyleSheet("color: #5C6370; background: transparent;")

        info_layout.addLayout(top_row)
        info_layout.addWidget(self._info_type_label)
        info_layout.addWidget(self._info_desc_label, 1)

        outer.addWidget(moves_panel, 3)
        outer.addWidget(info_panel, 2)

    def update_highlight(self):
        """Highlight the currently selected move using the active Qt palette."""
        if self._mariomon_ui:
            for i, label in enumerate(self.move_labels):
                name = self._move_details[i]["name"] if i < len(self._move_details) else ""
                if i == self.current_selection:
                    label.setText(f"▶ {name}")
                    label.setStyleSheet(
                        "color: #1F242D; background-color: #EAE4FF; border-radius: 3px; padding: 4px 6px;"
                    )
                else:
                    label.setText(f"  {name}")
                    label.setStyleSheet(
                        "color: #384048; background-color: transparent; padding: 4px 6px;"
                    )
            if 0 <= self.current_selection < len(self._move_details):
                det = self._move_details[self.current_selection]
                if det.get("is_flee"):
                    self._info_pwr_label.setText("RUN")
                    self._info_type_label.setText("ACTION/Flee")
                    self._info_desc_label.setText(det["short"])
                    self._info_type_icon.clear()
                else:
                    pwr = det["power"] if det["power"] not in (None, 0, "") else "—"
                    self._info_pwr_label.setText(f"PWR {pwr}")
                    self._info_type_label.setText(f"TYPE/{det['type']}")
                    self._info_desc_label.setText(det["short"])
                    icon_file = addon_dir / "addon_sprites" / "Types" / "mariomon" / f"{det['type'].lower()}.png"
                    if icon_file.is_file():
                        pix = QPixmap(str(icon_file)).scaledToHeight(
                            20, Qt.TransformationMode.FastTransformation
                        )
                        self._info_type_icon.setPixmap(pix)
                    else:
                        self._info_type_icon.clear()
            return
        for i, label in enumerate(self.move_labels):
            if i == self.current_selection:
                label.setStyleSheet("border: 2px solid palette(highlight); border-radius: 4px; "
                                    "background-color: palette(highlight); color: palette(highlighted-text);")
            else:
                label.setStyleSheet("border: 1px solid #ccc; border-radius: 0px; background-color: transparent;")

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and obj in self.move_labels):
            self.select_move(self.move_labels.index(obj))
            return True
        return super().eventFilter(obj, event)

    def select_move(self, index):
        """Latch one choice until the dialog closes; duplicate input is harmless."""
        if (not self.isVisible() or self.selected_move is not None
                or not 0 <= index < len(self.choices)):
            return
        self.selected_move = self.choices[index]
        self.current_selection = index
        self.update_highlight()
        self._accept_timer.start(0)

    def _index_for_digit(self, key):
        """Map Key_1..Key_9 to a row index, or None when there is no such row."""
        if not Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            return None
        index = key - Qt.Key.Key_1
        return index if index < len(self.choices) else None

    def handle_navigation_key(self, key) -> bool:
        """Handle plain keys delivered to this dialog, including synthetic input."""
        if not self.mainpokemon_attacks:
            # Nothing to choose. Close on confirm rather than swallowing it —
            # QDialog's default Return handler would otherwise accept an empty
            # choice, and swallowing leaves Escape as the only way out.
            if key in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Space):
                self.reject()
                return True
            return False
        if self.selected_move is not None:
            return True
        n = len(self.choices)
        if key == Qt.Key.Key_Up:
            if self._mariomon_ui:
                if self.current_selection == n - 1 and self.mainpokemon_attacks:
                    last_row = (len(self.mainpokemon_attacks) - 1) // 2
                    self.current_selection = last_row * 2
                else:
                    target = self.current_selection - 2
                    self.current_selection = target if target >= 0 else n - 1
            else:
                self.current_selection = (self.current_selection - 1) % n
            self.update_highlight()
            return True
        if key == Qt.Key.Key_Down:
            if self._mariomon_ui:
                if self.current_selection == n - 1:
                    self.current_selection = 0
                else:
                    target = self.current_selection + 2
                    self.current_selection = (
                        target if target < len(self.mainpokemon_attacks) else n - 1
                    )
            else:
                self.current_selection = (self.current_selection + 1) % n
            self.update_highlight()
            return True
        if self._mariomon_ui and key == Qt.Key.Key_Left:
            self.current_selection = (self.current_selection - 1) % n
            self.update_highlight()
            return True
        if self._mariomon_ui and key == Qt.Key.Key_Right:
            self.current_selection = (self.current_selection + 1) % n
            self.update_highlight()
            return True
        if key in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.select_move(self.current_selection)
            return True
        move_index = self._index_for_digit(key)
        if move_index is not None:
            self.select_move(move_index)
            return True
        return False

    def keyPressEvent(self, event):
        # Keypad Enter/digits and Shift-qualified digits are ordinary choices;
        # Ctrl/Alt/Meta chords belong to Anki or another add-on. Escape must
        # still cancel a pending choice.
        if event.key() == Qt.Key.Key_Escape:
            super().keyPressEvent(event)
        elif event.modifiers() & CHORD_MODIFIERS:
            event.ignore()
        elif event.isAutoRepeat() and event.key() not in (
            Qt.Key.Key_Up,
            Qt.Key.Key_Down,
            Qt.Key.Key_Left,
            Qt.Key.Key_Right,
        ):
            event.accept()
        elif self.handle_navigation_key(event.key()):
            event.accept()
        else:
            super().keyPressEvent(event)

    def showEvent(self, event):
        # Reset the highlight too: a reused dialog that paints a row it has not
        # latched turns a bare Enter into last turn's choice.
        self.selected_move = None
        self.current_selection = 0
        self.update_highlight()
        super().showEvent(event)

    def reject(self):
        # Cancelling must not leave a latched move behind for any reader that
        # does not also check the dialog's result code.
        self.selected_move = None
        super().reject()

    def hideEvent(self, event):
        self._accept_timer.stop()
        super().hideEvent(event)
