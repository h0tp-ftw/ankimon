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
    """Timed messages in a row below the card or centered over the card."""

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
            self._fit_content()
        return super().eventFilter(watched, event)

    def _fit_content(self):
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
            self.setFixedSize(width, height)
            self.move(parent.rect().center() - self.rect().center())
        else:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if (
            not self.overlay
            and self.columns
            and event.size().width() != event.oldSize().width()
        ):
            self._fit_content()
