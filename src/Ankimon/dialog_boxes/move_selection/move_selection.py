"""The move-selection windows and the modal mechanism that presents them.

The dialogs moved here from ``pyobj/attack_dialog.py``,
``pyobj/moveset_dialog.py`` and ``classes/choose_move_dialog.py`` without a
change in behaviour; ``gui_presenter`` only calls the ``show_*`` entries at
the bottom. Every entry shows the pixel-UI web page first
(:mod:`Ankimon.dialog_boxes.move_selection.move_selection_bridge`) and falls
back to the native dialog here when QtWebEngine cannot host it.
"""

import re
from functools import partial

from PyQt6.QtCore import QEvent, QRect, Qt, QTimer
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QShortcut, QKeySequence
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ...functions.gui_functions import set_window_icon
from ...functions.pokedex_functions import _load_moves_cache, find_details_move
from ...localized_text import type_name
from ...move_names import format_move_description, format_move_name, normalize_move_id
from ...pyobj.pixel_qt import (
    GUTTER,
    About,
    PixelDialog,
    draw_cursor,
    draw_text,
    pixel_font,
    pixel_label,
    theme,
)
from ...services import services
from ...ui_port import FLEE_CHOICE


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

    def reject(self):
        # Cancelling must not leave a latched move behind for any reader that
        # does not also check the dialog's result code.
        self.selected_move = None
        super().reject()

    def hideEvent(self, event):
        self._accept_timer.stop()
        super().hideEvent(event)


MAX_MOVES = 4


def _lookup_move(attack):
    """Fetch a move record by raw id without any fallback or warning.

    ``find_details_move`` substitutes Tackle (and raises a UI warning) for an
    unknown id, which a tooltip must never do, so this reads the move table
    directly.

    Parameters
    ----------
    attack : str
        Raw move id, e.g. ``"sleeppowder"``.

    Returns
    -------
    dict or None
        The move record, or None when the id is not in the table.
    """
    key = re.sub(r"[^a-z0-9]", "", str(attack).lower())
    try:
        return _load_moves_cache().get(key)
    except Exception:
        return None


def _move_tooltip(attack):
    """Build the hover text describing what a move does.

    Parameters
    ----------
    attack : str
        Raw move id.

    Returns
    -------
    str
        Multi-line summary: name, type and category, power / accuracy / PP,
        then the short description. Falls back to a "details unavailable"
        line rather than raising or warning, so a tooltip can never
        interrupt the dialog.
    """
    name = format_move_name(attack)
    move = _lookup_move(attack)
    if not move:
        return f"{name}\n(details unavailable)"
    power = move.get("basePower") or "—"
    accuracy = move.get("accuracy")
    # Showdown stores "always hits" as True; bool must be tested before int.
    accuracy = "—" if isinstance(accuracy, bool) or accuracy is None else f"{accuracy}%"
    description = format_move_description(attack, move.get("shortDesc") or "")
    return (
        f"{name} — {move.get('type', '?')} · {move.get('category', '?')}\n"
        f"Power {power} · Accuracy {accuracy} · PP {move.get('pp', '?')}\n"
        f"{description}"
    )


class MovesetDialog(QDialog):
    """Pick up to 4 moves from the current set plus every newly learnable one.

    Shown once per Pokemon per battle when an XP Share recipient has levelled
    into more moves than it has free slots. A single checklist replaces one
    AttackDialog per new move, which gets tedious when a low-level recipient
    jumps several levels off one win. Moves left unchecked are not lost: the
    Pokémon PC can teach them later.

    Parameters
    ----------
    pokemon_name : str
        Display name of the Pokemon learning the moves.
    attacks : Sequence[str]
        Raw move ids the Pokemon currently knows; pre-checked.
    new_attacks : Sequence[str]
        Raw move ids newly available from the levels just gained; unchecked.
    parent : QWidget, optional
        Should always be a real window: a parentless dialog can spawn with
        no stacking/focus cue on some window managers, so ``exec()`` blocks
        the calling flow on a dialog nobody can see.

    Attributes
    ----------
    selected_moves : list of str or None
        Raw move ids the user confirmed, or None until confirmed.
    """

    def __init__(self, pokemon_name, attacks, new_attacks, parent=None):
        super().__init__(parent)
        set_window_icon(self)
        self.pokemon_name = pokemon_name
        # Legacy/traded records can contain multiple spellings of one move.
        # Display each identity once while retaining the first original raw ID.
        seen = set()
        self.attacks = []
        self.new_attacks = []
        for moves, target in ((attacks, self.attacks), (new_attacks, self.new_attacks)):
            for move in moves:
                key = normalize_move_id(move)
                if key not in seen:
                    seen.add(key)
                    target.append(move)
        self.selected_moves = None
        self._checkboxes = []
        self.initUI()

    def initUI(self):
        """Build the checklist: current moves pre-checked, new moves unchecked."""
        # Only the first letter: display names and nicknames ("Mr. Mime",
        # "McQueen") keep their own casing.
        display_name = str(self.pokemon_name)
        display_name = display_name[:1].upper() + display_name[1:]
        self.setWindowTitle(f"{display_name} wants to learn new moves")
        layout = QVBoxLayout()
        layout.addWidget(
            QLabel(
                f"{display_name} can learn "
                f"{', '.join(format_move_name(a) for a in self.new_attacks)}.\n"
                f"Choose exactly {MAX_MOVES} moves to keep. Unchecked moves can be "
                "learned later in the Pokémon PC."
            )
        )
        layout.addWidget(QLabel("Current moves:"))
        for attack in self.attacks:
            self._add_checkbox(layout, attack, checked=True)
        layout.addWidget(QLabel("New moves:"))
        for attack in self.new_attacks:
            self._add_checkbox(layout, attack, checked=False)

        self.count_label = QLabel()
        layout.addWidget(self.count_label)

        buttons = QHBoxLayout()
        self.confirm_button = QPushButton("Confirm")
        self.confirm_button.clicked.connect(self.movesetSelected)
        keep_button = QPushButton("Keep current moves")
        keep_button.clicked.connect(self.reject)
        buttons.addWidget(self.confirm_button)
        buttons.addWidget(keep_button)
        layout.addLayout(buttons)
        self.setLayout(layout)
        self._refresh_count()

    def _add_checkbox(self, layout, attack, checked):
        """Add one move checkbox to ``layout`` and track it.

        Parameters
        ----------
        layout : QLayout
            Layout the checkbox is appended to.
        attack : str
            Raw move id; shown human-readable but stored raw on the widget so
            the returned moveset can be saved as-is.
        checked : bool
            Initial checked state.
        """
        box = QCheckBox(format_move_name(attack))
        box.setProperty("raw_move", attack)
        box.setToolTip(_move_tooltip(attack))
        box.setChecked(checked)
        box.toggled.connect(self._refresh_count)
        layout.addWidget(box)
        self._checkboxes.append(box)

    def _checked_moves(self):
        """Return the raw move ids currently checked, in display order.

        Returns
        -------
        list of str
        """
        return [box.property("raw_move") for box in self._checkboxes if box.isChecked()]

    def _refresh_count(self):
        """Update the counter label and gate Confirm on exactly MAX_MOVES checked."""
        chosen = self._checked_moves()
        count = len({normalize_move_id(move) for move in chosen})
        self.count_label.setText(f"{count}/{MAX_MOVES} moves selected")
        # Exactly four, like the games: the dialog only opens on a full set,
        # so the player can never accidentally confirm their way down to fewer.
        self.confirm_button.setEnabled(count == len(chosen) == MAX_MOVES)

    def movesetSelected(self):
        """Store the checked moves in ``selected_moves`` and accept the dialog."""
        chosen = self._checked_moves()
        if (
            len(chosen) != MAX_MOVES
            or len({normalize_move_id(move) for move in chosen}) != MAX_MOVES
        ):
            self._refresh_count()
            return
        self.selected_moves = chosen
        self.accept()


class AttackDialog(QDialog):
    def __init__(self, attacks, new_attack, parent=None):
        """``parent`` should always be a real window: a parentless dialog
        can spawn with no stacking/focus cue on some window managers, so
        exec() blocks the calling flow on a dialog nobody can see."""
        super().__init__(parent)
        set_window_icon(self)
        self.attacks = attacks
        self.new_attack = new_attack
        self.selected_attack = None
        self.initUI()

    def initUI(self):
        # Display human-readable move names (e.g. "Thunderbolt") while the
        # dialog still returns the RAW move id in ``self.selected_attack`` so
        # callers can index the real ``attacks`` list. The raw move is stashed
        # on each button via a dynamic property and read back in attackSelected.
        new_attack_display = format_move_name(self.new_attack)
        self.setWindowTitle("Ankimon")
        layout = QVBoxLayout()
        layout.addWidget(
            QLabel(f"Select which Attack to Replace with {new_attack_display}")
        )
        for attack in self.attacks:
            button = QPushButton(format_move_name(attack))
            button.setProperty("raw_move", attack)
            button.clicked.connect(self.attackSelected)
            layout.addWidget(button)
        reject_button = QPushButton("Reject Attack")
        reject_button.clicked.connect(self.attackNoneSelected)
        layout.addWidget(reject_button)
        self.setLayout(layout)

    def attackSelected(self):
        sender = self.sender()
        # Return the RAW move id (not the formatted label) so callers can index
        # the underlying ``attacks`` list correctly.
        self.selected_attack = sender.property("raw_move")
        self.accept()

    def attackNoneSelected(self):
        sender = self.sender()
        self.selected_attack = sender.text()
        self.reject()


# ---------------------------------------------------------------------------
# The modal mechanism and the show_* entries that gui_presenter calls.
# ---------------------------------------------------------------------------


def run_modal(dialog, attribute):
    """Show ``dialog`` modally, foregrounded, and return what it selected.

    The raise/activate is queued for the next event-loop iteration, so exec()
    establishes modality before the visible dialog is brought to the front: a
    parentless or buried dialog would block the turn on something nobody can
    see. The chosen value is read from ``attribute`` on accept, None on
    cancel. The web picker is persistent — hiding instead of deleting keeps
    its page loaded for the next review.
    """
    QTimer.singleShot(
        0,
        lambda: (
            dialog.raise_(),
            dialog.activateWindow(),
        ),
    )
    try:
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
    finally:
        if getattr(dialog, "persistent", False):
            dialog.hide()
        else:
            dialog.deleteLater()
    return getattr(dialog, attribute, None) if accepted else None


def _web_dialog(open_web):
    """The shared web dialog with the question queued, or None if it can't."""
    try:
        from . import move_selection_bridge as bridge

        return open_web(bridge)
    except Exception as error:
        # A broken web page must not lose the choice: fall through to the
        # native dialog, which is the behaviour everything before this
        # package relied on.
        logger = getattr(services, "logger", None)
        if logger is not None:
            logger.log("warning", f"Web move selection unavailable: {error!r}")
    return None


def _answer_or_native(open_web, run_native, attribute):
    """The web page's answer, or the native dialog's when the page can't.

    None from a loaded page is the player's answer (keep the move, keep the
    current set). Only a page that never came up — it failed to load or timed
    out, which the dialog reports through ``_load_failed`` — hands the
    question to the native dialog, so a broken page never swallows it.
    """
    dialog = _web_dialog(open_web)
    if dialog is None:
        return run_native()
    value = run_modal(dialog, attribute)
    if value is None and getattr(dialog, "_load_failed", False):
        logger = getattr(services, "logger", None)
        if logger is not None:
            logger.log("warning", "Web move selection page did not come up; "
                                  "the native dialog takes the question.")
        return run_native()
    return value


def show_choose_move(attacks, parent=None):
    """Ask which of ``attacks`` to use (or to flee). Raw move id, or None."""
    attacks = list(attacks)
    if not attacks:
        # A zero-row modal has nothing to select and nothing to explain, so
        # never open one: the caller already falls back to its own move when
        # this returns None.
        return None

    def open_web(bridge):
        return bridge.open_choose_move(attacks, parent)

    def run_native():
        return run_modal(MoveSelectionDialog(attacks, parent=parent), "selected_move")

    return _answer_or_native(open_web, run_native, "selected_move")


def show_replace_attack(attacks, new_attack, parent=None):
    """Ask which of ``attacks`` to overwrite with ``new_attack``.

    Returns the raw move id to replace, or None to keep the current set.
    """
    attacks = list(attacks)

    def open_web(bridge):
        return bridge.open_replace_attack(attacks, new_attack, parent)

    def run_native():
        return run_modal(AttackDialog(attacks, new_attack, parent=parent), "selected_attack")

    return _answer_or_native(open_web, run_native, "selected_attack")


def show_moveset(pokemon_name, attacks, new_attacks, parent=None):
    """Ask which moves to keep from ``attacks`` plus ``new_attacks``.

    Returns exactly MAX_MOVES raw move ids, or None to keep the current set.
    """
    attacks = list(attacks)
    new_attacks = list(new_attacks)

    def open_web(bridge):
        return bridge.open_moveset(pokemon_name, attacks, new_attacks, parent)

    def run_native():
        return run_modal(
            MovesetDialog(pokemon_name, attacks, new_attacks, parent=parent),
            "selected_moves",
        )

    return _answer_or_native(open_web, run_native, "selected_moves")
