import re
from itertools import zip_longest

from aqt import mw
from aqt.qt import (
    QColor,
    QEvent,
    QFontMetrics,
    QFrame,
    QLabel,
    QPainter,
    QScrollArea,
    QSizePolicy,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
)

from ..utils import is_alive
from .pixel_qt import pixel_font, theme

EDGE = 14  # Space to the window's sides, and to the HUD or the answer buttons
GAP = 5
APART = 20  # Between two HP changes in a row
READABLE = 440  # The log gets wider than this only if it would be too tall

# What the colors that callers pass mean here. Any other is normal text.
TONES = {
    "#6A4DAC": "value",  # Level-ups and new moves
    "#a17cf7": "value",  # XP and catches
    "#68FA94": "hp",  # Healed
    "#F06060": "danger",  # Hurt
    "#E74C3C": "danger",  # Can't flee
    "#E12939": "danger",  # Fainted
}


class BattleMessage(QLabel):
    """One message of the log. It closes after a while or on a click."""

    def __init__(self, text, color, size=14):
        super().__init__(text)
        self.tone = TONES.get(color, "text-bright")
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setFont(pixel_font(size))
        self.one_line = self.fontMetrics().size(0, text).width()

    def mousePressEvent(self, event):
        event.accept()
        self.expiry.start(0)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(QColor(theme()[self.tone]))
        painter.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            self.text(),
        )


class HpChange(BattleMessage):
    """ "Espeon −30 HP", with the amount in color."""

    HEIGHT = 20
    # Some languages put the word for HP before the number.
    PARTS = re.compile(r"(.*) ([+−]\d+ \S+|\S+ [+−]\d+)")

    def __init__(self, text, color, left):
        super().__init__(text, color)
        self.left = left
        parts = self.PARTS.fullmatch(text)
        self.name, self.amount = parts.groups() if parts else ("", text)
        self.bold = pixel_font(14, bold=True)
        self.amount_width = QFontMetrics(self.bold).horizontalAdvance(self.amount) + 1
        self.full_width = self.amount_width
        if self.name:
            self.full_width += self.fontMetrics().horizontalAdvance(self.name) + 6

    def paintEvent(self, event):
        palette = theme()
        painter = QPainter(self)
        middle = Qt.AlignmentFlag.AlignVCenter
        painter.setPen(QColor(palette["text-bright"]))
        name = self.name
        if self.width() < self.full_width:
            name = self.fontMetrics().elidedText(
                name,
                Qt.TextElideMode.ElideRight,
                self.width() - self.amount_width - 6,
            )
        painter.drawText(self.rect(), middle, name)
        painter.setPen(QColor(palette[self.tone]))
        painter.setFont(self.bold)
        painter.drawText(self.rect(), middle | Qt.AlignmentFlag.AlignRight, self.amount)


class Log(QWidget):
    """The messages. There is no scroll bar, so an arrow shows that there is more."""

    def __init__(self, parent):
        super().__init__(parent)
        self.hide()
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text = QWidget()
        self.scroll.setWidget(self.text)
        self.text.setAutoFillBackground(False)
        self.scroll.viewport().setAutoFillBackground(False)
        self.bar = self.scroll.verticalScrollBar()
        self.bar.valueChanged.connect(self.update)
        self.bar.rangeChanged.connect(self.update)

    def paintEvent(self, event):
        if self.bar.value() < self.bar.maximum():
            painter = QPainter(self)
            color = QColor(theme()["text-muted"])
            for i in range(3):
                half = 1 + 2 * i
                painter.fillRect(
                    self.width() - 6 - half,
                    self.height() - 3 - 2 * i,
                    2 * half,
                    2,
                    color,
                )


def row_width(changes):
    return sum(change.full_width for change in changes) + APART * (len(changes) - 1)


class ReviewerMessages(QWidget):
    """What happened in the turn, as centered text above the HUD or below the card.

    The HP changes come first: the player's Pokémon on the left, the wild one on the
    right. Everything has the card's own background, so it looks like part of it.
    """

    def __init__(self, parent, *, overlay=False):
        super().__init__(parent)
        self.overlay = overlay
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.hide()
        self.changes = []
        self.box = Log(self)
        self.log = QVBoxLayout(self.box.text)
        self.log.setContentsMargins(0, 0, 0, 0)
        self.log.setSpacing(GAP)
        # The first message of the turn. A long log scrolls to it.
        self._newest = None
        # The usual height of the HUD, until the page says where there is room.
        self._hud_height = 75
        self._room = parent.height()
        # The background of the card, which a note type can change.
        self._card_color = None
        # A turn has several messages. Measure and lay out once for all of them.
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.timeout.connect(self._ask_card)
        # For when the page doesn't answer, such as while it reloads.
        self._fallback = QTimer(self)
        self._fallback.setSingleShot(True)
        self._fallback.timeout.connect(self._place)
        parent.installEventFilter(self)

    def messages(self):
        return [self.log.itemAt(i).widget() for i in range(self.log.count())]

    def display(self, message, color, position, period):
        if position:
            label = HpChange(message.strip(), color, left=position < 0)
            label.setParent(self)
            self.changes.append(label)
            if len(self.changes) > 4:  # All that one turn can have.
                self.dismiss(self.changes[0])
        else:
            label = BattleMessage(message.strip(), color)
            self.log.addWidget(label)
            self._newest = self._newest or label
        # Level-up and XP announcements can arrive in the same turn. Give each
        # its own timer so the reviewer can read both.
        label.expiry.timeout.connect(lambda: self.dismiss(label))
        label.expiry.start(period)
        self.show()  # Its parts stay hidden until they have their places.
        self._soon.start(0)

    def dismiss(self, label):
        if label in self.changes:
            self.changes.remove(label)
        else:
            self.log.removeWidget(label)
        if label is self._newest:
            self._newest = None
        label.hide()
        label.deleteLater()
        if self.changes or self.log.count():
            self._soon.start(0)
        else:
            self.box.hide()
            self.hide()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and self.isVisible():
            # Keep the last inset while dragging. Chromium lays out its
            # viewport after the Qt resize, so recheck when the drag settles.
            self._place()
            self._soon.start(40)
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        if self._card_color is not None:
            QPainter(self).fillRect(self.rect(), self._card_color)

    def _ask_card(self):
        """Ask the page what is around the messages, then lay them out."""
        if not self.changes and not self.log.count():
            return
        # Ask again while they are up. A sprite can load late, and key 8, the zoom
        # and the next card also change what is around them.
        self._soon.start(250)
        card = mw.web
        if not hasattr(card, "evalWithCallback"):
            self._place()
            return

        # Use CSS pixels and the webview zoom. During a resize the viewport
        # can still have its old height, so don't scale by the card height.
        size = card.size()
        width, _, top, log_height = self._fit()
        zoom = card.zoomFactor()

        def answered(value):
            if not is_alive(self) or card.size() != size or self._fit()[0] != width:
                return  # A newer question is on its way.
            place, color = value or (None, None)
            if place:
                self._hud_height, self._room = (round(v * zoom) for v in place)
            rgb = re.fullmatch(r"rgb\((\d+), (\d+), (\d+)\)", str(color))
            self._card_color = QColor(*map(int, rgb.groups())) if rgb else None
            self.update()
            self._place()

        self._fallback.start(150)
        card.evalWithCallback(
            f"[window.__ankimonHud?.battleLogPlace?.({width / zoom},"
            f" {(top + log_height + EDGE) / zoom}),"
            " getComputedStyle(document.body).backgroundColor]",
            answered,
        )

    def _rows(self, room):
        """Return the rows of HP changes and their width. They share one row if they
        fit, or else each row has one of each Pokémon."""
        left = [change for change in self.changes if change.left]
        right = [change for change in self.changes if not change.left]
        rows = [left + right]
        if row_width(rows[0]) > min(room, READABLE):
            rows = [
                [change for change in pair if change]
                for pair in zip_longest(left, right)
            ]
        if max(map(row_width, rows)) > room:
            rows = [[change] for change in left + right]
        return rows, min(room, max(map(row_width, rows)))

    def _fit(self):
        """Return the width of it all, the rows of HP changes, where the log starts
        and the height that the log may have."""
        parent = self.parentWidget()
        if self.overlay:
            room, tallest = parent.width(), parent.height() // 2
        else:
            room = parent.layout().contentsRect().width()
            tallest = self.window().height() // 4 - EDGE
        room = max(1, room - 2 * EDGE)
        rows, rows_width = self._rows(room) if self.changes else ([], 0)
        top = len(rows) * (HpChange.HEIGHT + GAP)
        messages = self.messages()
        if not messages:
            return rows_width, rows, top - GAP, 0
        text = max(message.one_line for message in messages) + 2
        for limit in (READABLE, room):
            width = max(rows_width, min(text, limit, room))
            height = self.log.heightForWidth(width)
            if top + height <= tallest:
                break
        return width, rows, top, min(height, tallest - top)

    def _place(self):
        self._fallback.stop()
        if not self.changes and not self.log.count():
            return
        parent = self.parentWidget()
        width, rows, top, log_height = self._fit()
        bottom = parent.height() - self._hud_height - EDGE
        if log_height:
            # Grow upward, then scroll. Even if there is hardly any room, keep
            # one line readable.
            if self.overlay:
                log_height = min(log_height, self._room - EDGE - top, bottom - top)
            log_height = max(log_height, self.messages()[0].fontMetrics().height())
        height = top + log_height
        if self.overlay:
            x = 0
            self.setGeometry(
                (parent.width() - width) // 2, max(0, bottom - height), width, height
            )
        else:
            x = (parent.layout().contentsRect().width() - width) // 2
            self.setFixedHeight(min(height + EDGE, self.window().height() // 4))

        for i, row in enumerate(rows):
            left = x + max(0, width - row_width(row)) // 2
            for change in row:
                change.setGeometry(
                    left,
                    i * (HpChange.HEIGHT + GAP),
                    min(change.full_width, width),
                    HpChange.HEIGHT,
                )
                change.show()
                left += change.width() + APART
        self.box.setVisible(bool(log_height))
        if log_height:
            self.box.setGeometry(x, top, width, log_height)
            scroll = self.box.scroll
            scroll.setGeometry(self.box.rect())
            text_height = self.log.heightForWidth(scroll.width())
            self.box.text.resize(scroll.width(), text_height)
            self.log.activate()
            if self._newest is not None:
                self.box.bar.setValue(self._newest.y())
                self._newest = None
        if self.overlay:
            self.raise_()
