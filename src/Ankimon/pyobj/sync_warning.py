"""The red OUT OF SYNC banner above the grading buttons.

It is a native widget because it has to show even when the battle graphics are
off. The shapes and colors follow the pixel UI (docs/design-system.md).
"""

from aqt import mw
from aqt.qt import (
    QColor,
    QEvent,
    QFont,
    QFontMetrics,
    QPainter,
    QPointF,
    QPolygonF,
    QRect,
    QSizePolicy,
    Qt,
    QTimer,
    QWidget,
)
from aqt.theme import theme_manager

from ..ankimon_items_web import web_theme
from ..services import services

# White text is only readable on the red of the light palette, so the strip uses
# it in both themes. The rest follows the theme. Names are from pixel-ui.css.
ALARM = "#b91c28"  # light --danger
COLORS = {
    web_theme.DARK: {
        "--danger": "#ff8e8e",
        "--bg-card": "#161b22",
        "--text-bright": "#f1f5fb",
        "--text-main": "#c9d1d9",
    },
    web_theme.LIGHT: {
        "--danger": "#b91c28",
        "--bg-card": "#ffffff",
        "--text-bright": "#0b0f14",
        "--text-main": "#1f2328",
    },
}
TITLE = "OUT OF SYNC"
HINT = "Close and reopen Anki"
TEXT = (
    "This game is out of sync with your other devices.",
    "If you keep playing without closing and reopening Anki, "
    "you can lose progress for good.",
    "Click to compare your saves.",
)

# The picture: two computers whose link cable has come apart at the title. One
# character is one art pixel, which is PIXEL screen pixels wide. "1" is the top
# half of the ball on the screen, red on this computer and blue on the other.
PIXEL = 2
ROWS = 24
INK = {
    "k": "#24060a",
    "w": "#ffffff",
    "g": "#d5dde6",
    "s": "#8ea3ba",
    "d": "#0d1117",
    "y": "#ffce63",
    "l": "#5be08a",
}
BALLS = "#ff5a5f", "#58a6ff"
TAPE = "#ffe7a8", "#ffce63", "#e08a1e"  # Lit, plain and in the shade.
SHINE, SHADE = "#dc4350", "#8a121d"
COMPUTER = (
    ".kkkkkkkkkkkkkkkkkk.",
    "kggggggggggggggggggk",
    "kgkkkkkkkkkkkkkkkkgk",
    "kgkddddd1111dddddkgk",
    "kgkdddd111111ddddkgk",
    "kgkddd11w11111dddkgk",
    "kgkdddkkkkkkkkdddkgk",
    "kgkdddwwwkkwwwdddkgk",
    "kgkddddwwwwwwddddkgk",
    "kgkdddddwwwwdddddkgk",
    "kgkkkkkkkkkkkkkkkkgk",
    "kgssssssssssssssylsk",
    ".kkkkkkkkkkkkkkkkkk.",
    ".......kgsssk.......",
    "....kkkkgssskkkk....",
    "....kggggggggssk....",
    "....kkkkkkkkkkkk....",
)
PLUG = (
    "..kkkkk....",
    "kkkgggkkkk.",
    "ssskggkyyyk",
    "ssskggkkkk.",
    "kkkgggkyyyk",
    "..kkkkkkkk.",
)
SOCKET = (
    "...kkkkk..",
    ".kkkgggkkk",
    "kddkggksss",
    ".kkkggksss",
    "kddkgggkkk",
    ".kkkkkkk..",
)
SPARK = (
    "...kkkk",
    "..kyyk.",
    ".kyyk..",
    "kyyyykk",
    "kkkyyk.",
    ".kyyk..",
    ".kyk...",
    ".kk....",
)
LETTERS = {
    "O": (".wwww.", "wwwwww", *["ww..ww"] * 5, "wwwwww", ".wwww."),
    "U": (*["ww..ww"] * 7, "wwwwww", ".wwww."),
    "T": ("wwwwww", "wwwwww", *["..ww.."] * 7),
    "F": ("wwwwww", "wwwwww", *["ww...."] * 2, *["wwwww."] * 2, *["ww...."] * 3),
    "S": (
        ".wwwww",
        "wwwwww",
        "ww....",
        "wwwww.",
        "wwwwww",
        ".wwwww",
        "....ww",
        "wwwwww",
        "wwwww.",
    ),
    "Y": (*["ww..ww"] * 3, "wwwwww", ".wwww.", *["..ww.."] * 4),
    "N": (
        "ww...ww",
        "www..ww",
        *["wwww.ww"] * 2,
        "wwwwwww",
        *["ww.wwww"] * 2,
        "ww..www",
        "ww...ww",
    ),
    "C": (".wwwww", "wwwwww", *["ww...."] * 5, "wwwwww", ".wwwww"),
}
SPACE = 4
TITLE_WIDTH = sum(len(LETTERS[c][0]) + 1 if c != " " else SPACE for c in TITLE) - 1


def _palette():
    choice = services.settings.get("gui.web_theme", web_theme.MATCH_ANKI)
    return COLORS[web_theme.resolve_theme(choice, theme_manager.night_mode)]


def _font(widget, pixels, weight=QFont.Weight.Medium):
    font = QFont(widget.font())
    font.setPixelSize(pixels)
    font.setWeight(weight)
    return font


def _stepped(rect, step, count=1):
    """A rectangle that loses ``count`` steps of ``step`` pixels at each corner."""
    x, y, right, bottom = rect.x(), rect.y(), rect.right() + 1, rect.bottom() + 1
    corner = []  # From the top edge to the left edge.
    for i in range(count):
        corner += [((count - i) * step, i * step), ((count - i) * step, (i + 1) * step)]
    corner.append((0, count * step))
    points = [(x + dx, y + dy) for dx, dy in corner]
    points += [(x + dx, bottom - dy) for dx, dy in reversed(corner)]
    points += [(right - dx, bottom - dy) for dx, dy in corner]
    points += [(right - dx, y + dy) for dx, dy in reversed(corner)]
    return QPolygonF([QPointF(px, py) for px, py in points])


def _dot(painter, color, x, y, width=1, height=1):
    painter.fillRect(x * PIXEL, y * PIXEL, width * PIXEL, height * PIXEL, QColor(color))


def _paint(painter, picture, x, y, **ink):
    """Draw a picture with its top left corner at an art pixel."""
    ink = {**INK, **ink}
    for dy, row in enumerate(picture):
        for dx, cell in enumerate(row):
            if cell in ink:
                _dot(painter, ink[cell], x + dx, y + dy)


class _WarningText(QWidget):
    """The full warning, in a small pixel box just above the strip."""

    PADDING = 20, 14

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def show_above(self, strip):
        area = self.parentWidget().width()
        width = min(430, area - 12)
        left, top = self.PADDING
        metrics = QFontMetrics(_font(self, 14))
        flags = int(Qt.TextFlag.TextWordWrap)
        self.lines, y = [], top
        for text in TEXT:
            box = QRect(left, y, width - 2 * left, 1000)
            box = metrics.boundingRect(box, flags, text)
            self.lines.append((QRect(left, y, width - 2 * left, box.height()), text))
            y += box.height() + 3
        height = y - 3 + top
        self.setGeometry((area - width) // 2, strip.y() - height - 6, width, height)
        self.raise_()
        self.show()

    def paintEvent(self, event):
        colors = _palette()
        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["--danger"]))
        painter.drawPolygon(_stepped(self.rect(), 4, 2))
        painter.setBrush(QColor(colors["--bg-card"]))
        painter.drawPolygon(_stepped(self.rect().adjusted(3, 3, -3, -3), 4, 2))
        painter.setFont(_font(self, 14))
        for i, (rect, text) in enumerate(self.lines):
            painter.setPen(QColor(colors["--text-main" if i else "--text-bright"]))
            painter.drawText(rect, int(Qt.TextFlag.TextWordWrap), text)


class SyncWarning(QWidget):
    """Stays until the saves match. It never takes the focus from the card."""

    def __init__(self, parent=None, on_click=None):
        super().__init__(parent)
        self._on_click = on_click
        self.setFixedHeight(ROWS * PIXEL)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{TITLE}. {HINT}.")
        self.setAccessibleDescription(" ".join(TEXT))
        self.text = _WarningText(parent) if parent is not None else None
        # The mouse crosses the strip on its way to the grading buttons.
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(150)
        self._delay.timeout.connect(lambda: self.text.show_above(self))
        # The sparks jump for three seconds. After that nothing may pull the
        # eye away from the card.
        self._beats = 8
        self._sparks = QTimer(self)
        self._sparks.setInterval(380)
        self._sparks.timeout.connect(self._spark)
        reduce_motion = getattr(getattr(mw, "pm", None), "reduce_motion", None)
        if not (callable(reduce_motion) and reduce_motion() is True):
            self._sparks.start()

    def _spark(self):
        self._beats -= 1
        if self._beats <= 0:
            self._sparks.stop()
        self.update()

    def enterEvent(self, event):
        if self.text is not None:
            self._delay.start()

    def leaveEvent(self, event):
        self._close_text()

    def hideEvent(self, event):
        self._close_text()

    def resizeEvent(self, event):
        self._close_text()

    def _close_text(self):
        self._delay.stop()
        if self.text is not None:
            self.text.hide()

    def remove(self):
        """Take the strip and its text out of the reviewer."""
        self._sparks.stop()
        self.hide()
        self.deleteLater()
        if self.text is not None:
            self.text.deleteLater()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
            and self._on_click is not None
        ):
            self._close_text()
            self._on_click()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            self.update()
        super().changeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        width, height = self.width(), self.height()
        painter.setPen(Qt.PenStyle.NoPen)
        dark = _palette() is COLORS[web_theme.DARK]
        painter.setBrush(QColor(_palette()["--danger"] if dark else SHADE))
        painter.drawPolygon(_stepped(self.rect(), PIXEL))
        inner = self.rect().adjusted(PIXEL, PIXEL, -PIXEL, -PIXEL)
        painter.fillRect(inner, QColor(ALARM))
        painter.fillRect(inner.adjusted(0, 0, 0, PIXEL - inner.height()), QColor(SHINE))
        painter.fillRect(
            inner.adjusted(0, inner.height() - 2 * PIXEL, 0, 0), QColor(SHADE)
        )

        columns = width // PIXEL
        left = (columns - TITLE_WIDTH) // 2
        self._paint_sides(painter, columns, left)
        x = left
        for letter in TITLE:
            if letter == " ":
                x += SPACE
                continue
            _paint(painter, LETTERS[letter], x + 1, 4, w=INK["k"])
            _paint(painter, LETTERS[letter], x, 3)
            x += len(LETTERS[letter][0]) + 1
        painter.setPen(QColor("white"))
        painter.setFont(_font(self, 13, QFont.Weight.DemiBold))
        painter.drawText(
            QRect(0, 13 * PIXEL, width, 8 * PIXEL),
            int(Qt.AlignmentFlag.AlignCenter),
            HINT,
        )

    def _paint_sides(self, painter, columns, left):
        """Tape, a computer, its half of the cable and a spark on each side.

        All of it fits in the ``left`` columns before the title. A narrow window
        loses the tape first and then the computers.
        """
        room = left - 8
        if room < 34:
            return
        edge = min(8, (room - 34) // 3 + 2)
        if room >= 78:
            tape = 26
            edge = tape + 4
            for y in range(1, ROWS - 1):
                lit = TAPE[0 if y < 3 else 2 if y > ROWS - 5 else 1]
                for x in range(1, tape - y + 1):
                    striped = x < tape - y and (x + y) // 7 % 2 == 0
                    color = lit if striped else INK["k"]
                    _dot(painter, color, x, y)
                    _dot(painter, color, columns - 1 - x, y)

        computer = len(COMPUTER[0])
        for x, ball in zip((edge, columns - edge - computer), BALLS):
            _paint(painter, COMPUTER, x, 3, **{"1": ball})
        start, end = edge + computer, left - 10 - len(PLUG[0])
        length = max(1, end - start - 1)
        sag = min(4, (end - start) // 14)
        for x in range(start, end):
            t = (x - start) / length
            y = 10 + round(4 * sag * t * (1 - t))
            for column in (x, columns - 1 - x):
                _dot(painter, INK["k"], column, y - 1, 1, 4)
                _dot(painter, INK["g"], column, y)
                _dot(painter, INK["s"], column, y + 1)
        _paint(painter, PLUG, end, 8)
        _paint(painter, SOCKET, columns - end - len(SOCKET[0]), 8)
        high, low = (2, 13) if self._beats % 2 == 0 else (13, 2)
        _paint(painter, SPARK, left - 9, high)
        mirrored = [row[::-1] for row in SPARK]
        _paint(painter, mirrored, left + TITLE_WIDTH + 2, low)
