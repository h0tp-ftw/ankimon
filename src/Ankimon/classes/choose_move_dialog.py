from functools import partial

from PyQt6.QtWidgets import QHBoxLayout, QLabel
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QShortcut, QKeySequence
from PyQt6.QtCore import QEvent, QRect, Qt, QTimer

from ..functions.pokedex_functions import find_details_move
from ..localized_text import type_name
from ..move_names import format_move_name, format_move_description
from ..pyobj.pixel_qt import (
    GUTTER,
    About,
    PixelDialog,
    draw_cursor,
    draw_text,
    pixel_font,
    pixel_label,
    theme,
)
from ..services import services
from ..ui_port import FLEE_CHOICE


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


class _MoveRow(QLabel):
    """One choice. ``cells`` are a move's type, category, power and accuracy.

    It paints itself, but as a label it is something that screen readers read.
    """

    KEY, GAP, DOT = 10, 14, 10

    def __init__(self, number, name, type_="", cells=(), widths=()):
        super().__init__()
        self.number, self.name, self.type = str(number), name, type_
        self.cells, self.widths = cells, widths
        self.current = False
        self.setAccessibleName(f"{number}. " + ", ".join((name, *cells)))
        self.setFixedHeight(38)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        middle = self.height() // 2
        if self.current:
            draw_cursor(painter, 0, middle)
        key = QRect(GUTTER, 0, self.KEY, self.height())
        draw_text(painter, key, self.number, "text-muted")
        rest = self.rect()
        rest.setLeft(key.right() + self.GAP)
        for column in reversed(range(len(self.cells))):
            cell = QRect(rest)
            cell.setLeft(rest.right() + 1 - self.widths[column])
            if not column and self.type:
                self._draw_dot(painter, cell.x(), middle)
                cell.setLeft(cell.x() + self.DOT + 7)
            ink, number = ("text-bright", True) if column > 1 else ("text-main", False)
            draw_text(painter, cell, self.cells[column], ink, right=number)
            rest.setRight(cell.x() - self.GAP)
        ink = "text-active" if self.current else "text-bright"
        draw_text(painter, rest, self.name, ink, bold=self.current)

    def _draw_dot(self, painter, x, middle):
        """A small stepped dot in the color of the type. The word is beside it."""
        color = QColor(theme().get(f"type-{self.type}", theme()["text-muted"]))
        dot = QRect(x, middle - self.DOT // 2, self.DOT, self.DOT)
        painter.fillRect(dot.adjusted(0, 2, 0, -2), color)
        painter.fillRect(dot.adjusted(2, 0, -2, 0), color)


class MoveSelectionDialog(PixelDialog):
    def __init__(self, mainpokemon_attacks, parent=None):
        """``parent`` should always be the main window: a parentless dialog
        can spawn with no stacking/focus cue on some window managers, so
        exec() blocks the calling turn on a dialog nobody can see."""
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        translate = services.translator.translate
        self.setWindowTitle(translate("choose_move"))
        self.selected_move = None
        self.mainpokemon_attacks = list(mainpokemon_attacks)
        # What each row selects: the moves, then fleeing as the last row.
        self.choices = [*self.mainpokemon_attacks, FLEE_CHOICE] if self.mainpokemon_attacks else []
        self.current_selection = 0

        # Close on the next event-loop turn so a controller's synchronous
        # press/release pair finishes before exec() returns to the presenter.
        # Owning the timer lets hide/reject cancel it and destruction clean it up.
        self._accept_timer = QTimer(self)
        self._accept_timer.setSingleShot(True)
        self._accept_timer.timeout.connect(self.accept)

        self.move_labels = []
        if not self.choices:
            # Say what the dialog is and how to leave it.
            text = "No moves available.\nPress Escape or Enter to close."
            self.about = About([text])
            self.about.explain(text)
            self.add_block().addWidget(self.about)
            return

        moves = [self._read_move(move) for move in self.mainpokemon_attacks]
        flee = (translate("reviewer_flee"), translate("choose_move_flee"), "", ())
        self.explanations = [about for _, about, _, _ in (*moves, flee)]
        self.about = About(self.explanations)
        headings = ("", "", translate("move_power"), translate("move_accuracy"))
        text, small = QFontMetrics(pixel_font(14)), QFontMetrics(pixel_font(12))
        widths = [
            2 + max(small.horizontalAdvance(heading), *map(text.horizontalAdvance, column))
            for heading, column in zip(headings, zip(*(cells for *_, cells in moves)))
        ]
        widths[0] += _MoveRow.DOT + 7

        top = QHBoxLayout()
        top.setSpacing(_MoveRow.GAP)
        top.addWidget(pixel_label(self.windowTitle(), 18, "text-bright", bold=True), 1)
        for heading, width in zip(headings[2:], widths[2:]):
            label = pixel_label(heading, 12, "text-muted")
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
            label.setFixedWidth(width)
            label.setContentsMargins(0, 0, 0, 2)  # On the title's baseline
            top.addWidget(label)
        self.add_block().addLayout(top)
        self.body.setSpacing(0)
        self.body.addSpacing(4)

        for index, (name, _, type_, cells) in enumerate((*moves, flee)):
            if index < DIGIT_SHORTCUT_COUNT:
                shortcut = QShortcut(QKeySequence(str(index + 1)), self)
                # Controller tools that send keys to focusObject() need only
                # window-scoped shortcuts once the presenter activates this modal.
                shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
                shortcut.setAutoRepeat(False)
                shortcut.activated.connect(partial(self.select_move, index))
            if not cells:
                self.body.addSpacing(10)  # Fleeing isn't a move.
            row = _MoveRow(index + 1, name, type_, cells, widths)
            # One filter on the dialog, rather than a closure per row: an
            # assigned mousePressEvent holds row -> closure -> dialog -> row
            # alive every turn until the cycle collector gets to it.
            row.installEventFilter(self)
            self.body.addWidget(row)
            self.move_labels.append(row)
        self.body.addSpacing(12)
        self.add_block().addWidget(self.about)
        self.update_highlight()

    def _read_move(self, move):
        """The name, description, type and table cells of a move."""
        # find_details_move returns None on its exception path; fall back to
        # the raw name rather than raising out of the constructor, which
        # would kill the turn before exec() ever ran.
        details = find_details_move(move) or {}
        about = details.get("desc") or ""
        if len(about) > 170:  # More than there is room for.
            about = details.get("shortDesc") or ""
        type_ = (details.get("type") or "").lower()
        category = (details.get("category") or "").lower()
        if category in ("physical", "special", "status"):
            category = services.translator.translate(f"move_{category}")
        accuracy = details.get("accuracy")
        cells = (
            type_name(type_) if type_ else "—",
            category or "—",
            str(details.get("basePower") or "—"),
            # True means that the move never misses.
            "—" if accuracy in (None, True) else str(accuracy),
        )
        name = format_move_name(details.get("name", move))
        return name, format_move_description(move, about), type_, cells

    def update_highlight(self):
        """Move the cursor to the current row and explain that row."""
        for i, row in enumerate(self.move_labels):
            row.current = i == self.current_selection
            row.update()
        if self.move_labels:
            self.about.explain(self.explanations[self.current_selection])

    def eventFilter(self, obj, event):
        if obj in self.move_labels:
            index = self.move_labels.index(obj)
            if (event.type() == QEvent.Type.MouseButtonPress
                    and event.button() == Qt.MouseButton.LeftButton):
                self.select_move(index)
                return True
            # Only a real movement counts, not a window that opens under the pointer.
            if (event.type() == QEvent.Type.MouseMove and self.selected_move is None
                    and index != self.current_selection):
                self.current_selection = index
                self.update_highlight()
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
        if key == Qt.Key.Key_Up:
            self.current_selection = (self.current_selection - 1) % len(self.choices)
            self.update_highlight()
            return True
        if key == Qt.Key.Key_Down:
            self.current_selection = (self.current_selection + 1) % len(self.choices)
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
        elif event.isAutoRepeat() and event.key() not in (Qt.Key.Key_Up, Qt.Key.Key_Down):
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
        focus_widget = self.focusWidget()
        if focus_widget is None or focus_widget is self:
            self.setFocus(Qt.FocusReason.PopupFocusReason)

    def reject(self):
        # Cancelling must not leave a latched move behind for any reader that
        # does not also check the dialog's result code.
        self.selected_move = None
        super().reject()

    def hideEvent(self, event):
        self._accept_timer.stop()
        super().hideEvent(event)
