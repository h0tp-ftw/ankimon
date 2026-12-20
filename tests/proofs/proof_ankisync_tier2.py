"""Run directly to exercise AnkiSync's real Qt choices, including keyboard defaults."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run_proof():
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import (
        QApplication,
        QDialog,
        QDialogButtonBox,
        QLabel,
        QListWidget,
    )

    from harness.real_driver import RealDriver

    # The harness suppresses all blocking dialogs at boot. Re-enable this one.
    native_exec = QDialog.exec
    driver = RealDriver(first_encounter=False)
    from Ankimon.gui_presenter import QtPresenter
    from Ankimon.sync_code import format_pairing_code

    presenter = QtPresenter()
    sample = "Trainer <b>Test</b>"
    errors = []

    def act():
        dialog = driver.env.app.activeModalWidget()
        try:
            label = next(w for w in dialog.findChildren(QLabel) if sample in w.text())
            assert label.textFormat() == Qt.TextFormat.PlainText
            box = dialog.findChild(QDialogButtonBox)
            assert box.button(QDialogButtonBox.StandardButton.Cancel).isDefault()
            confirm = box.button(QDialogButtonBox.StandardButton.Ok)
            if len(choices) > 1:
                assert not confirm.isEnabled()  # focus alone is not selection
                actions = dialog.findChild(QListWidget)
                assert (actions.verticalScrollBar().maximum() > 0) == (len(choices) > 6)
                actions.setCurrentRow(len(choices) - 1)
            assert confirm.isEnabled()
            if key is None:
                QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
            else:
                QTest.keyClick(dialog, key)
        except Exception as exc:
            errors.append(exc)
            dialog.reject()

    from unittest.mock import patch

    code = format_pairing_code("01" * 16)

    def copy_code():
        dialog = driver.env.app.activeModalWidget()
        try:
            assert code in [label.text() for label in dialog.findChildren(QLabel)]
            box = dialog.findChild(QDialogButtonBox)
            assert box.button(QDialogButtonBox.StandardButton.Close).isDefault()
            copy = next(b for b in box.buttons() if b.text() == "Copy code")
            QTest.mouseClick(copy, Qt.MouseButton.LeftButton)
            clipboard.return_value.setText.assert_called_once_with(code)
            assert dialog.isVisible()
        except Exception as exc:
            errors.append(exc)
        finally:
            dialog.reject()

    with patch.object(QDialog, "exec", lambda dialog: native_exec(dialog)):
        for choices in (
            ["Use this save"],
            ["Use incoming", "Publish local"],
            ["Use incoming\nTrainer details", "Publish local"],
            list("123456789"),
        ):
            for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape, None):
                QTimer.singleShot(10, act)
                selected = presenter.choose_sync("Test", sample, choices)
                if errors:
                    raise errors[0]
                assert selected == (len(choices) - 1 if key is None else None)
                driver.env.app.processEvents()
        with patch.object(QApplication, "clipboard") as clipboard:
            QTimer.singleShot(10, copy_code)
            presenter.choose_sync("Pairing code", sample, pairing_code=code)
            if errors:
                raise errors[0]
    assert not any(event["type"] == "error" for event in driver.drain_events())
    print(
        "Real Qt: safe defaults, plain text, keyboard cancellation and explicit selection passed"
    )
    return True


if __name__ == "__main__":
    run_proof()
