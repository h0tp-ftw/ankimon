import json
import re

from aqt import mw
from aqt.qt import (
    QColor,
    QEvent,
    QFontMetrics,
    QFrame,
    QLabel,
    QPainter,
    QPoint,
    QRect,
    QScrollArea,
    QSizePolicy,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
)

from ..pixel_theme import colors
from ..utils import is_alive
from .pixel_qt import is_dark, night_mode, pixel_font

EDGE = 14  # Space to the window's sides, and to the HUD or the answer buttons
NEAR = 6  # Over the card, the sides are closer to the HP numbers than that
GAP = 5
APART = 24  # The least space between the two sides
LEAST = 72  # Details don't wrap to less than this, about two words
PAD = 6  # Between the text and what is left of the card's text beside it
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


def ink(part):
    """The colors for text on the card, which can be dark while Anki is light."""
    while part is not None and not isinstance(part, ReviewerMessages):
        part = part.parentWidget()
    card = part and part.card_color
    return colors(is_dark(card) if card else night_mode())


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
        self.width_needed = self.fontMetrics().size(0, text).width()

    def mousePressEvent(self, event):
        event.accept()
        self.expiry.start(0)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(QColor(ink(self)[self.tone]))
        painter.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            self.text(),
        )


class Side(BattleMessage):
    """What one Pokémon did in the turn, centered over its HP number.

    While the HUD shows the Pokémon, there is no need for its name here. Its HP changes
    are beside its HP number then, if there is room for them.
    """

    # "Espeon −30 HP". Some languages put the word for HP before the number.
    CHANGE = re.compile(r".* ([+−]\d+ \S+|\S+ [+−]\d+)")

    def __init__(self, parent):
        super().__init__("", "")
        self.setParent(parent)
        self.hide()
        self.lines = []
        self.changes = []
        self.in_hud = self.change_in_hud = False

    def amounts(self):
        """The HP changes as the HUD shows them: ["−30", "+12"]."""
        return [re.search(r"[+−]\d+", text)[0] for text, _ in self.changes]

    def add_change(self, text, tone):
        self.changes = [*self.changes[-1:], (text, tone)]  # A loss and a heal at most.

    def rows(self):
        """What to paint: (text, font, color). Only the details are gray."""
        rows = []
        if not self.change_in_hud:
            for text, tone in self.changes:
                amount = self.CHANGE.fullmatch(text) if self.in_hud else None
                text = amount[1] if amount else text
                rows.append((text, pixel_font(14, bold=True), tone))
        for line in self.lines:
            size, tone = (14, "text-bright") if line.headline else (12, "text-muted")
            text = line.short if self.in_hud and line.short is not None else line
            if text:
                rows.append((str(text), pixel_font(size), tone))
        return rows

    def refresh(self):
        self.setText("\n".join(text for text, *_ in self.rows()))

    def main_width(self):
        """The width of its longest line that isn't a detail, such as the move."""
        return max(
            (
                QFontMetrics(font).horizontalAdvance(text) + 2
                for text, font, tone in self.rows()
                if tone != "text-muted"
            ),
            default=0,
        )

    def places(self, width):
        """Each row with the room it takes, from the top."""
        top, places = 0, []
        for text, font, tone in self.rows():
            wrapped = QFontMetrics(font).boundingRect(
                QRect(0, 0, width, 0), Qt.TextFlag.TextWordWrap, text
            )
            places.append((QRect(0, top, width, wrapped.height()), text, font, tone))
            top += wrapped.height()
        return places

    def width_in(self, room):
        """The width it takes, at most ``room``. Wrapped lines can need less."""
        widths = (
            QFontMetrics(font)
            .boundingRect(QRect(0, 0, room, 0), Qt.TextFlag.TextWordWrap, text)
            .width()
            for text, font, _ in self.rows()
        )
        return min(room, max(widths, default=-2) + 2)

    def height_for(self, width):
        places = self.places(width)
        return places[-1][0].bottom() + 1 if places else 0

    def paintEvent(self, event):
        palette = ink(self)
        painter = QPainter(self)
        center = Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap
        for rect, text, font, tone in self.places(self.width()):
            if rect.bottom() >= self.height():
                break  # A very low window has no room for the details.
            painter.setFont(font)
            painter.setPen(QColor(palette[tone]))
            painter.drawText(rect, center, text)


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
            color = QColor(ink(self)["text-muted"])
            for i in range(3):
                half = 1 + 2 * i
                painter.fillRect(
                    self.width() - 6 - half,
                    self.height() - 3 - 2 * i,
                    2 * half,
                    2,
                    color,
                )


class ReviewerMessages(QWidget):
    """What happened in the turn, as text between the two Pokémon or below the card.

    Your Pokémon's part is left of the middle and the wild one's right of it, each
    centered over its HP number. Other news, such as a level-up, is centered on the far
    side of them.
    Everything has the card's own background, so it looks like part of it.
    """

    def __init__(self, parent, *, overlay=False):
        super().__init__(parent)
        self.overlay = overlay
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.hide()
        self.sides = [Side(self), Side(self)]
        for side in self.sides:
            side.expiry.timeout.connect(lambda side=side: self.dismiss(side))
        self.box = Log(self)
        self.box.bar.valueChanged.connect(self.update)
        self.log = QVBoxLayout(self.box.text)
        self.log.setContentsMargins(0, 0, 0, 0)
        self.log.setSpacing(GAP)
        # How far the centers of the HP numbers are from the middle of the card, or None
        # for a number that isn't on its Pokémon's side of it.
        self._numbers = [None, None]
        # The first message of the turn. A long log scrolls to it.
        self._newest = None
        # The usual height of the HUD, until the page says where there is room.
        self._hud_height = 75
        self._room = parent.height()
        # The background of the card, which a note type can change.
        self.card_color = None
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

    def something_left(self):
        return bool(self.log.count() or any(s.lines or s.changes for s in self.sides))

    def display(self, message, color, position, period, lines=None):
        """Show a turn's ``lines``, the HP change of the Pokémon at ``position`` (yours
        is negative), or another message. A turn can have no lines to show."""
        if lines is not None:
            for side, name in zip(self.sides, ("user", "opponent")):
                side.lines = [line for line in lines if line.side == name]
                side.changes = []
                side.expiry.start(period)
            if not self.something_left():
                self._close()
                return
        elif position:
            side = self.sides[position > 0]
            side.add_change(message.strip(), TONES.get(color, "text-bright"))
            side.expiry.start(period)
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
        if label in self.sides:
            label.expiry.stop()
            label.lines, label.changes = [], []
            label.hide()
        else:
            self.log.removeWidget(label)
            label.hide()
            label.deleteLater()
        if label is self._newest:
            self._newest = None
        if self.something_left():
            self._soon.start(0)
        else:
            self._close()

    def _close(self):
        for part in (*self.sides, self.box, self):
            part.hide()

    def new_opponent(self, healed):
        """The wild Pokémon is gone. So is your last loss, if you are ``healed``."""
        mine, wild = self.sides
        if healed:
            mine.changes = []
        if self.isVisible():
            self.dismiss(wild)

    def hideEvent(self, event):
        # The changes beside the HP numbers go with the messages.
        if is_alive(mw.web) and hasattr(mw.web, "eval"):
            mw.web.eval("window.__ankimonHud?.hpChanges?.([], []);")
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and self.isVisible():
            # Keep the last inset while dragging. Chromium lays out its
            # viewport after the Qt resize, so recheck when the drag settles.
            self._place()
            self._soon.start(40)
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        if self.card_color is not None:
            painter = QPainter(self)
            for area in self._covered():
                painter.fillRect(area, self.card_color)

    def _covered(self):
        """The parts with text. Over the card, it stays visible everywhere else."""
        if not self.overlay:
            return [self.rect()]
        areas = []
        for side in self.sides:
            if side.isVisible():
                areas.append(side.geometry().adjusted(-PAD, 0, PAD, 0))
        if self.box.isVisible():
            for label in self.messages():
                area = QRect(label.mapTo(self, QPoint(0, 0)), label.size())
                spare = max(0, area.width() - label.width_needed) // 2
                area = area.adjusted(spare - PAD, 0, PAD - spare, 0)
                areas.append(area & self.box.geometry().adjusted(-PAD, 0, PAD, 0))
        return areas

    def _ask_card(self):
        """Ask the page what is around the messages, then lay them out."""
        if not self.isVisible():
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
        fit = width, sides, log_height, _ = self._fit()
        zoom = card.zoomFactor()

        def answered(value):
            if not is_alive(self) or card.size() != size:
                return  # A newer question is on its way.
            place, color, hud = value or (None, None, None)
            rgb = re.fullmatch(r"rgb\((\d+), (\d+), (\d+)\)", str(color))
            if rgb:
                self.card_color = QColor(*map(int, rgb.groups()))
            else:  # Behind a gradient or a see-through card is Anki's own color.
                page = card.page().backgroundColor()
                self.card_color = page if page.alpha() == 255 else None
            self.update()
            for i, (side, shown) in enumerate(zip(self.sides, hud or ())):
                side.in_hud, side.change_in_hud, number = shown
                if number is not None:
                    number = (number * zoom - card.width() / 2) * (1 if i else -1)
                    # The narrow battle view has the numbers at the opposite ends.
                    number = number if number > 0 else None
                self._numbers[i] = number
            if self._fit()[:3] != fit[:3]:
                # What it said changes how much there is to show. It has less to say
                # about the place now, so ask again.
                self._soon.start(0)
                return
            if place:
                self._hud_height, self._room = (round(v * zoom) for v in place)
            self._place()

        amounts = ", ".join(json.dumps(side.amounts()) for side in self.sides)
        height = sides + log_height + GAP * bool(sides and log_height)
        self._fallback.start(150)
        card.evalWithCallback(
            f"[window.__ankimonHud?.battleLogPlace?.({width / zoom},"
            f" {(height + (NEAR if sides else EDGE)) / zoom}),"
            " window.__ankimonHud?.cardColor?.(),"
            f" window.__ankimonHud?.hpChanges?.({amounts})]",
            answered,
        )

    def _columns(self, room):
        """The width of each side, and how far its center is from the middle."""
        clear = APART / 2  # Neither side comes closer to the middle.
        most = max(1, int(min(room, READABLE + APART) / 2 - clear))
        widths = []
        for side, number in zip(self.sides, self._numbers):
            limit = most
            if number is not None:
                # Long details wrap, so that everything stays centered on the number.
                fits = int(2 * (number - clear))
                limit = min(most, max(fits, LEAST, side.main_width()))
            widths.append(side.width_in(limit))
        # Without a number, a side is as far out as the other one.
        usual = [number for number in self._numbers if number is not None]
        usual = max([clear + width / 2 for width in widths] + usual)
        return [
            (
                width,
                min(
                    max(usual if number is None else number, clear + width / 2),
                    room / 2 - width / 2,
                ),
            )
            for width, number in zip(widths, self._numbers)
        ]

    def _fit(self):
        """Return the width of it all, the heights of the sides and of the log, and the
        columns of the sides."""
        parent = self.parentWidget()
        if self.overlay:
            room, tallest = parent.width(), parent.height() // 2
        else:
            room = parent.layout().contentsRect().width()
            tallest = self.window().height() // 4 - EDGE
        room = max(1, room - 2 * EDGE)
        columns = self._columns(room)
        sides = min(
            tallest,
            max(
                side.height_for(width) for side, (width, _) in zip(self.sides, columns)
            ),
        )
        # The middle of the card stays the middle.
        width = max(
            (round(2 * center + wide) for wide, center in columns if wide), default=0
        )
        messages = self.messages()
        if not messages:
            return width, sides, 0, columns
        tallest -= sides + GAP * bool(sides)
        text = max(message.width_needed for message in messages) + 2
        for limit in (READABLE, room):
            wide = max(width, min(text, limit, room))
            height = self.log.heightForWidth(wide)
            if height <= tallest:
                break
        return wide, sides, min(height, tallest), columns

    def _place(self):
        self._fallback.stop()
        if not self.isVisible():
            return
        parent = self.parentWidget()
        width, sides, log_height, columns = self._fit()
        gap = GAP * bool(sides and log_height)
        edge = NEAR if self.overlay and sides else EDGE
        bottom = parent.height() - self._hud_height - edge
        if log_height:
            # Grow upward, then scroll. Even if there is hardly any room, keep
            # one line readable.
            if self.overlay:
                room = min(self._room - edge, bottom)
                log_height = min(log_height, room - sides - gap)
            log_height = max(log_height, self.messages()[0].fontMetrics().height())
        height = sides + gap + log_height
        if self.overlay:
            x = PAD
            sides_top, log_top = log_height + gap, 0
            self.setGeometry(
                (parent.width() - width) // 2 - PAD,
                max(0, bottom - height),
                width + 2 * PAD,
                height,
            )
            middle = parent.width() / 2 - self.x()
        else:
            room = parent.layout().contentsRect().width()
            x, middle = (room - width) // 2, room / 2
            sides_top, log_top = 0, sides + gap
            self.setFixedHeight(
                min(height + EDGE, self.window().height() // 4) if height else 0
            )

        for side, (wide, center), way in zip(self.sides, columns, (-1, 1)):
            side.refresh()
            tall = min(sides, side.height_for(wide)) if sides else 0
            side.setVisible(tall > 0)
            if tall:
                left = round(middle + way * center - wide / 2)
                side.setGeometry(left, sides_top, wide, tall)
        self.box.setVisible(bool(log_height))
        if log_height:
            self.box.setGeometry(x, log_top, width, log_height)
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
