from aqt.qt import (
    QEvent,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
)

from ..utils import is_alive


class SyncWarning(QLabel):
    """Persistent AnkiSync warning, independent of the optional battle graphics."""

    def __init__(self, parent=None):
        super().__init__("⚠︎  OUT OF SYNC", parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet(
            "background-color: #b91c1c; color: white; padding: 8px;"
            "font-size: 19px; font-weight: bold;"
        )
        message = (
            "This version is out of sync with your other devices.\n"
            "Continuing to play without closing and reopening Anki\n"
            "can result in irrecoverable data loss."
        )
        self.setToolTip(message)
        self.setAccessibleDescription(message)


class BattleMessage(QLabel):
    def __init__(self):
        super().__init__()
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)

    def mousePressEvent(self, event):
        event.accept()
        self.expiry.start(0)


class ReviewerMessages(QScrollArea):
    """Timed messages below the card or floating just above the reviewer HUD."""

    def __init__(self, parent, *, overlay=False):
        super().__init__(parent)
        self.overlay = overlay
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidgetResizable(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        content = QWidget()
        self.row = QHBoxLayout(content)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(2)
        self.row.addStretch()
        self.row.addStretch()
        self.setWidget(content)
        if overlay:
            self.viewport().setAutoFillBackground(False)
            content.setAutoFillBackground(False)
            # Start at the usual HP row until the first measurement arrives.
            # Coalesce a turn's attack, damage and reward labels into one read.
            self._hud_height = 75
            self._measure = QTimer(self)
            self._measure.setSingleShot(True)
            self._measure.timeout.connect(self._measure_hud)
        self.columns = {}
        parent.installEventFilter(self)

    def display(self, message, color, position, period):
        column = self.columns.get(position)
        if column is None:
            column = QVBoxLayout()
            index = sum(key < position for key in self.columns)
            self.row.insertLayout(index + 1, column)
            self.columns[position] = column

        # Level-up and XP announcements can arrive in the same turn and position.
        # Give each its own timer so the reviewer can read both.
        label = BattleMessage()
        if self.overlay and position:
            # Keep the short HP totals together beside the start of a long log.
            column.setAlignment(Qt.AlignmentFlag.AlignTop)
            label.setWordWrap(False)
        label.setText(message)
        label.setStyleSheet(f"background-color: {color}; color: black; padding: 2px;")
        column.addWidget(label)
        label.expiry.timeout.connect(lambda: self.dismiss(position, label))
        label.expiry.start(period)
        label.show()
        if self.isHidden():
            self.show()
            # The first show can change line wrapping. Let Qt lay out the
            # labels at the final height so the first message isn't clipped.
            self.row.invalidate()
        if self.overlay:
            self.raise_()
        self._fit_content()

    def dismiss(self, position, label):
        column = self.columns[position]
        column.removeWidget(label)
        label.hide()
        label.deleteLater()
        if not column.count():
            del self.columns[position]
            self.row.removeItem(column)
            column.deleteLater()
        if self.columns:
            self._fit_content()
        else:
            self.hide()

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.Type.Resize
            and watched is self.parentWidget()
            and self.columns
        ):
            # Keep the last inset while dragging. Chromium lays out its
            # viewport after the Qt resize, so recheck when the drag settles.
            self._fit_content(measure=False)
            if self.overlay:
                self._measure.start(40)
        return super().eventFilter(watched, event)

    def _fit_content(self, *, measure=True):
        parent = self.parentWidget()
        # Only the below-card row takes space away from the card. Give floating
        # messages more room before scrolling, especially on short windows.
        max_height = max(1, parent.height() // (2 if self.overlay else 4))
        if self.overlay:
            # Reserve scrollbar space so showing it cannot wrap the message
            # again or leave the scrollbar stuck after a resize.
            width = min(
                parent.width(),
                self.row.sizeHint().width()
                + self.verticalScrollBar().sizeHint().width(),
            )
        else:
            width = self.viewport().width()
        height = self.row.heightForWidth(max(1, width))
        height = min(max(height, self.row.minimumSize().height()), max_height)
        if self.overlay:
            # Grow upward, then scroll. Even if the HUD fills a very short
            # card, keep at least one line and its padding readable.
            bottom = parent.height() - self._hud_height - 8
            height = min(height, max(self.fontMetrics().height() + 4, bottom))
            self.setFixedSize(width, height)
            x = parent.rect().center().x() - self.rect().center().x()
            self.move(x, max(0, bottom - height))
            if measure:
                self._measure.start(0)
        else:
            self.setFixedHeight(height)

    def _measure_hud(self):
        card = self.parentWidget()
        if not self.columns or not hasattr(card, "evalWithCallback"):
            return

        # Use CSS pixels and the webview zoom. During a resize the viewport
        # can still have its old height, so don't scale by the card height.
        size = card.size()
        width = self.width()
        zoom = card.zoomFactor()

        def measured(inset):
            if not is_alive(self) or not self.columns:
                return
            if card.size() != size or self.width() != width:
                return  # A resize has already queued a new measurement.
            if isinstance(inset, (int, float)) and 0 <= inset <= size.height() / zoom:
                hud_height = round(inset * zoom)
                if hud_height != self._hud_height:
                    self._hud_height = hud_height
                    self._fit_content(measure=False)

        card.evalWithCallback(
            f"window.__ankimonHud?.battleLogInset?.({width / zoom})",
            measured,
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if (
            not self.overlay
            and self.columns
            and event.size().width() != event.oldSize().width()
        ):
            self._fit_content()
