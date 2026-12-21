"""The six numbered AnkiSync words, shown in the same order on both computers."""

import re

from aqt.qt import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QIcon,
    QLabel,
    QLineEdit,
    Qt,
    QVBoxLayout,
    QWidget,
)

from ..resources import icon_path
from ..sync_code import parse_pairing_code


class PairingWords(QWidget):
    def __init__(self, code=None):
        super().__init__()
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(10)
        self.entries = []
        words = code.split() if code else ()
        for i in range(6):
            row, col = divmod(i, 3)
            number = QLabel(str(i + 1))
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field = QLineEdit()
            field.setAccessibleName(f"Word {i + 1} of 6")
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.setMinimumHeight(37)
            font = field.font()
            font.setPointSizeF(font.pointSizeF() + 2)
            font.setBold(bool(words))
            field.setFont(font)
            if words:
                field.setText(words[i])
                field.setReadOnly(True)
                field.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            layout.addWidget(number, row, col * 2)
            layout.addWidget(field, row, col * 2 + 1)
            layout.setColumnStretch(col * 2 + 1, 1)
            if not words and self.entries:
                self.setTabOrder(self.entries[-1], field)
            self.entries.append(field)


class JoinDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Join AnkiSync")
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumWidth(min(570, self.screen().availableGeometry().width() - 32))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(14)
        title = QLabel("Enter your pairing code")
        font = title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() + 3)
        title.setFont(font)
        layout.addWidget(title)
        self.instructions = QLabel()
        self.instructions.setWordWrap(True)
        layout.addWidget(self.instructions)
        self.words = PairingWords()
        layout.addWidget(self.words)
        self.legacy = QLineEdit()
        self.legacy.setAccessibleName("Older pairing code")
        layout.addWidget(self.legacy)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.feedback)

        buttons = QDialogButtonBox()
        self.switch = buttons.addButton(
            "Older code", QDialogButtonBox.ButtonRole.ActionRole
        )
        self.switch.setAutoDefault(False)
        self.switch.clicked.connect(lambda: self._mode(self.legacy.isHidden()))
        self.join = buttons.addButton(QDialogButtonBox.StandardButton.Ok)
        self.join.setText("Apply code")
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.join.setDefault(True)
        self.setTabOrder(self.words.entries[-1], self.join)
        for field in self.words.entries:
            field.textEdited.connect(self._edited)
        self.legacy.textEdited.connect(self._check)
        self._mode(False)
        self.resize(
            self.minimumWidth(), layout.totalHeightForWidth(self.minimumWidth())
        )

    def _mode(self, older):
        self.words.setVisible(not older)
        self.legacy.setVisible(older)
        self.switch.setText("Six words" if older else "Older code")
        self.instructions.setText(
            "Enter your older 12-word or 32-character AnkiSync code."
            if older
            else "Use Tab to move between words, or paste the full code into any box."
        )
        (self.legacy if older else self.words.entries[0]).setFocus()
        self._check()

    def _edited(self, text):
        # textEdited only fires for user input, so distributing a paste does
        # not recursively submit anything. Never discard excess words.
        words = text.replace("-", " ").split()
        if len(words) == 6:
            for entry, word in zip(self.words.entries, words):
                entry.setText(word.lower())
            self.words.entries[-1].setFocus()
        elif len(words) == 12 or re.fullmatch(
            "[a-fA-F0-9]{32}", text.strip().replace("-", "")
        ):
            self.legacy.setText(text.strip())
            self._mode(True)
            return
        self._check()

    def code(self):
        if not self.legacy.isHidden():
            return self.legacy.text().strip()
        return " ".join(entry.text().strip().lower() for entry in self.words.entries)

    def _check(self):
        message = (
            "Wait for the first computer to finish syncing, then click Apply code. "
            "Anki will sync this computer automatically."
        )
        code = self.code()
        complete = bool(code)
        if self.legacy.isHidden():
            values = [entry.text().strip() for entry in self.words.entries]
            complete = all(values)
            if any(len(value.replace("-", " ").split()) > 1 for value in values):
                message = "Type one word per box or paste all six words together."
                complete = False
        if complete:
            try:
                parse_pairing_code(code)
            except (ValueError, OSError) as error:
                message = str(error)
                complete = False
        self.feedback.setText(message)
        self.join.setEnabled(complete)
