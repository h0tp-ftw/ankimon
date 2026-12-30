"""Recovery dialog for damaged or empty Ankimon saves.

Follows Anki's light/dark theme via ``PixelDialog`` (no rounded boxes or
borders) so it looks native whether Ankimon's web shell can load or not.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from PyQt6.QtCore import QEvent, QRect, QSize, Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..functions.save_recovery import (
    RestoreFinalizationError,
    ValidBackup,
    cancel_pending_import_for_recovery,
    format_backup_detail,
    has_pending_import,
    restore_backup_atomic,
    stage_backup_restore,
)
from .pixel_qt import (
    EDGE,
    GUTTER,
    WIDTH,
    PixelDialog,
    RoundButton,
    draw_cursor,
    draw_text,
    pixel_label,
)

_DIALOG_WIDTH = max(WIDTH, 500)


class _BackupRow(QWidget):
    """One selectable backup row with the gold pixel cursor."""

    HEIGHT = 48

    def __init__(self, backup: ValidBackup, index: int):
        super().__init__()
        self.backup = backup
        self.index = index
        self.selected = False
        self.setFixedHeight(self.HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(str(backup.db_file))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(_DIALOG_WIDTH - 2 * EDGE, self.HEIGHT)

    def set_selected(self, selected: bool) -> None:
        if self.selected != selected:
            self.selected = selected
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if self.selected:
            draw_cursor(painter, 0, self.HEIGHT // 2)
        text_left = GUTTER
        text_width = max(40, self.width() - text_left - 4)
        top_rect = QRect(text_left, 6, text_width, 20)
        sub_rect = QRect(text_left, 25, text_width, 18)
        draw_text(
            painter,
            top_rect,
            self.backup.label,
            "text-bright" if self.selected else "text-main",
            size=14,
            bold=self.selected,
        )
        draw_text(
            painter,
            sub_rect,
            format_backup_detail(self.backup),
            "text-muted",
            size=12,
        )


class SaveRecoveryDialog(PixelDialog):
    """Prompt the user to pick a verified backup for a damaged/empty save."""

    def __init__(
        self,
        db_path: Path,
        backups: List[ValidBackup],
        *,
        error_message: str = "",
        is_zero_byte: bool = False,
        db_manager=None,
        on_restore: Optional[Callable[[ValidBackup], Optional[Path]]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.db_path = Path(db_path)
        self.backups = list(backups)
        self.error_message = error_message
        self.is_zero_byte = is_zero_byte
        self._db_manager = db_manager
        self._on_restore = on_restore
        self.selected_index = 0
        self.restored_backup: Optional[ValidBackup] = None
        self.preserved_path: Optional[Path] = None
        self.staged_for_restart: bool = False
        self.finalization_warning: Optional[str] = None
        self._rows: List[_BackupRow] = []

        self.setWindowTitle("Ankimon Save Recovery")
        self.setFixedWidth(_DIALOG_WIDTH)

        header = self.add_block(spacing=6)
        title = pixel_label("Ankimon Save Recovery", 18, "text-bright", bold=True)
        header.addWidget(title)

        if is_zero_byte:
            summary_text = (
                f"{self.db_path.name} is empty (0 bytes), but valid backups were found."
            )
        else:
            detail = f" ({error_message})" if error_message else ""
            summary_text = f"Ankimon could not open {self.db_path.name}{detail}."
        summary = pixel_label(summary_text, 13, "text-main")
        summary.setWordWrap(True)
        header.addWidget(summary)

        path_label = pixel_label(str(self.db_path), 11, "text-muted")
        path_label.setWordWrap(True)
        header.addWidget(path_label)

        note = pixel_label(
            "Choose a backup to restore. The current file is kept as a .damaged copy first.",
            12,
            "text-muted",
        )
        note.setWordWrap(True)
        header.addWidget(note)

        self.body.addSpacing(6)

        list_container = QWidget()
        list_layout = QVBoxLayout(list_container)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(2)
        for index, backup in enumerate(self.backups):
            row = _BackupRow(backup, index)
            row.installEventFilter(self)
            list_layout.addWidget(row)
            self._rows.append(row)
        list_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        list_container.setStyleSheet("background: transparent;")
        scroll.setWidget(list_container)
        visible_rows = min(max(len(self._rows), 1), 5)
        scroll.setFixedHeight(visible_rows * (_BackupRow.HEIGHT + 2) + 4)
        self._scroll = scroll
        self.body.addWidget(scroll)

        self._status_label = pixel_label("", 12, "text-muted")
        self._status_label.setWordWrap(True)
        self._status_label.setVisible(False)
        self.cancel_import_button = RoundButton("Cancel Pending Save Import")
        self.cancel_import_button.setVisible(False)
        self.cancel_import_button.clicked.connect(self._handle_cancel_pending_import)
        status_block = self.add_block(spacing=6)
        status_block.addWidget(self._status_label)
        status_block.addWidget(
            self.cancel_import_button, alignment=Qt.AlignmentFlag.AlignLeft
        )

        self.body.addSpacing(6)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(GUTTER, 0, 0, 0)
        buttons.setSpacing(10)
        buttons.addStretch(1)
        self.cancel_button = RoundButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self.restore_button = RoundButton("Restore Backup")
        self.restore_button.setDefault(True)
        self.restore_button.setEnabled(bool(self._rows))
        self.restore_button.clicked.connect(self._handle_restore)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.restore_button)
        self.body.addLayout(buttons)

        self._select(0)
        self._sync_pending_import_ui()

    def _select(self, index: int) -> None:
        if not self._rows:
            return
        self.selected_index = max(0, min(index, len(self._rows) - 1))
        for row in self._rows:
            row.set_selected(row.index == self.selected_index)
        self._scroll.ensureWidgetVisible(self._rows[self.selected_index])

    def eventFilter(self, obj, event) -> bool:
        if isinstance(obj, _BackupRow):
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._select(obj.index)
                return True
            if event.type() == QEvent.Type.MouseButtonDblClick:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._select(obj.index)
                    self._handle_restore()
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Up:
            self._select(self.selected_index - 1)
            event.accept()
            return
        if key == Qt.Key.Key_Down:
            self._select(self.selected_index + 1)
            event.accept()
            return
        if key == Qt.Key.Key_Home:
            self._select(0)
            event.accept()
            return
        if key == Qt.Key.Key_End:
            self._select(len(self._rows) - 1)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.restore_button.isEnabled():
                self._handle_restore()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.reject()
            event.accept()
            return
        super().keyPressEvent(event)

    def _show_error(self, message: str) -> None:
        self._status_label.setText(message)
        self._status_label.setVisible(True)

    def _sync_pending_import_ui(self, error_message: Optional[str] = None) -> None:
        pending = has_pending_import(self.db_path)
        self.cancel_import_button.setVisible(pending)
        self.cancel_import_button.setEnabled(pending)
        if error_message:
            self._show_error(error_message)
        elif pending:
            self._show_error(
                f"A save import is already pending for {self.db_path.name}; "
                "cancel it before restoring a backup."
            )
        self.adjustSize()

    def _handle_cancel_pending_import(self) -> None:
        try:
            cancelled = cancel_pending_import_for_recovery(self.db_path)
        except Exception as error:
            self._show_error(f"Could not cancel pending save import: {error}")
            return
        still_pending = has_pending_import(self.db_path)
        self.cancel_import_button.setVisible(still_pending)
        self.cancel_import_button.setEnabled(still_pending)
        if still_pending:
            self._show_error(
                f"A pending save import record still blocks {self.db_path.name}."
            )
        elif cancelled:
            self._show_error(
                "Pending save import cancelled. You can now restore a backup."
            )
        else:
            self._show_error(
                "No active pending save import remained. You can now restore a backup."
            )
        self.adjustSize()

    def _restore_selected(self, backup: ValidBackup) -> Optional[Path]:
        if self._on_restore is not None:
            return self._on_restore(backup)
        from .. import save_import

        reserve = getattr(save_import, "reserve_save_operation", None)
        operation = reserve() if callable(reserve) else None
        try:
            if self._db_manager is not None:
                try:
                    stage_backup_restore(
                        backup.db_file,
                        self.db_path,
                        label=backup.label,
                        wait_for_staging=False,
                    )
                except RestoreFinalizationError:
                    self.staged_for_restart = True
                    raise
                self.staged_for_restart = True
                return None
            return restore_backup_atomic(
                backup.db_file,
                self.db_path,
                wait_for_staging=False,
            )
        finally:
            if operation is not None:
                operation.release()

    def _handle_restore(self) -> None:
        if not self._rows:
            return
        backup = self.backups[self.selected_index]
        try:
            preserved = self._restore_selected(backup)
        except RestoreFinalizationError as error:
            self.restored_backup = backup
            self.preserved_path = error.preserved_path
            self.finalization_warning = str(error)
            self.accept()
            return
        except Exception as error:
            self._sync_pending_import_ui(
                error_message=f"Could not restore backup: {error}"
            )
            return
        self.restored_backup = backup
        self.preserved_path = preserved
        self.accept()
