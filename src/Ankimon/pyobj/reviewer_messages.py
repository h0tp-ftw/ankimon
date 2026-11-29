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
    """A temporary row between Anki's card and its answer controls."""

    def __init__(self, parent):
        super().__init__(parent)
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
        label.setText(message)
        label.setStyleSheet(f"background-color: {color}; color: black; padding: 2px;")
        column.addWidget(label)
        label.expiry.timeout.connect(lambda: self.dismiss(position, label))
        label.expiry.start(period)
        label.show()
        self.show()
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
        # Keep long turn logs scrollable and leave room for the card in short windows.
        height = self.row.heightForWidth(max(1, self.viewport().width()))
        content_height = max(height, self.row.minimumSize().height())
        self.setFixedHeight(
            min(content_height, max(1, self.parentWidget().height() // 4))
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.columns and event.size().width() != event.oldSize().width():
            self._fit_content()
