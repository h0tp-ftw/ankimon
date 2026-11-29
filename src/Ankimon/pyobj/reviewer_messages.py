from aqt.qt import QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, Qt, QTimer, QWidget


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
        self.messages = {}

    def display(self, message, color, position, period):
        label = self.messages.get(position)
        if label is None:
            label = BattleMessage()
            label.expiry.timeout.connect(lambda: self.dismiss(position))
            index = sum(key < position for key in self.messages)
            self.row.insertWidget(index + 1, label)
            self.messages[position] = label

        label.setText(message)
        label.setStyleSheet(f"background-color: {color}; color: black; padding: 2px;")
        label.expiry.start(period)
        self.show()
        self._fit_content()

    def dismiss(self, position):
        label = self.messages.pop(position)
        label.expiry.stop()
        self.row.removeWidget(label)
        label.hide()
        label.deleteLater()
        if self.messages:
            self._fit_content()
        else:
            self.hide()

    def _fit_content(self):
        # Keep long turn logs scrollable and leave room for the card in short windows.
        height = self.row.heightForWidth(max(1, self.viewport().width()))
        content_height = max(height, self.row.minimumSize().height())
        self.setFixedHeight(min(content_height, max(1, self.parentWidget().height() // 4)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.messages and event.size().width() != event.oldSize().width():
            self._fit_content()
