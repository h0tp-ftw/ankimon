"""Run directly to exercise AnkiSync's real Qt choices, including keyboard defaults."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run_proof():
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget

    from harness.real_driver import RealDriver

    # The harness suppresses all blocking dialogs at boot. Re-enable this one.
    native_exec = QDialog.exec
    driver = RealDriver(first_encounter=False)
    from Ankimon.gui_presenter import QtPresenter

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
                dialog.findChild(QListWidget).setCurrentRow(len(choices) - 1)
            assert confirm.isEnabled()
            if key is None:
                QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
            else:
                QTest.keyClick(dialog, key)
        except Exception as exc:
            errors.append(exc)
            dialog.reject()

    from unittest.mock import patch

    with patch.object(QDialog, "exec", lambda dialog: native_exec(dialog)):
        for choices in (
            ["Use this save"],
            ["Use incoming", "Publish local"],
            list("123456789"),
        ):
            for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape, None):
                QTimer.singleShot(10, act)
                selected = presenter.choose_sync("Test", sample, choices)
                if errors:
                    raise errors[0]
                assert selected == (len(choices) - 1 if key is None else None)
                driver.env.app.processEvents()
    assert not any(event["type"] == "error" for event in driver.drain_events())
    print(
        "Real Qt: safe defaults, plain text, keyboard cancellation and explicit selection passed"
    )
    return True


if __name__ == "__main__":
    run_proof()
