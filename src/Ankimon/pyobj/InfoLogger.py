import contextlib
import logging
import os

from ..events import events


@contextlib.contextmanager
def log_file_closed():
    """Close ``app.log``, and drop messages instead of opening it again.

    The first message afterwards opens the file, or a new one if it is gone.
    """
    handlers = {
        handler
        for name in ("ShowInfoLogger", "GameLogger")
        for handler in logging.getLogger(name).handlers
        if isinstance(handler, logging.FileHandler)
    }
    for handler in handlers:
        handler.addFilter(_drop)
        handler.close()
    try:
        yield
    finally:
        for handler in handlers:
            handler.removeFilter(_drop)


def _drop(_record):
    return False


def _find_visible_owner(app_cls):
    """Return the visible, non-minimized top-level window owning the notice."""
    try:
        active_modal = getattr(app_cls, "activeModalWidget", None)
        active_window = getattr(app_cls, "activeWindow", None)
        owner = (active_modal() if callable(active_modal) else None) or (
            active_window() if callable(active_window) else None
        )
        if owner is None:
            return None
        owner_win = owner.window()
        if (
            owner_win is not None
            and owner_win.isVisible()
            and not owner_win.isMinimized()
        ):
            return owner_win
    except Exception:
        return None
    return None


def _clamp_top_left(frame, avail):
    """Return a top-left point keeping ``frame`` inside ``avail``.

    When ``frame`` is larger than ``avail``, clamp the bottom/right edges last
    so the OK button stays inside ``avail`` rather than blocking Anki.
    """
    max_x = avail.left() + avail.width() - frame.width()
    max_y = avail.top() + avail.height() - frame.height()
    return (
        min(max(frame.left(), avail.left()), max_x),
        min(max(frame.top(), avail.top()), max_y),
    )


def _position_message_box(msg_box, owner_win, app_cls):
    """Size, center on ``owner_win`` (if any), and clamp inside the screen."""
    msg_box.adjustSize()
    frame = msg_box.frameGeometry()
    if owner_win is not None:
        frame.moveCenter(owner_win.frameGeometry().center())
    screen = owner_win.screen() if owner_win is not None else msg_box.screen()
    if screen is None:
        primary_screen = getattr(app_cls, "primaryScreen", None)
        screen = primary_screen() if callable(primary_screen) else None
    if screen is not None:
        avail = screen.availableGeometry()
        if avail.isValid() and avail.width() > 0 and avail.height() > 0:
            x, y = _clamp_top_left(frame, avail)
            if (x, y) != (
                msg_box.frameGeometry().left(),
                msg_box.frameGeometry().top(),
            ):
                msg_box.move(x, y)
            return
    if owner_win is not None:
        msg_box.move(frame.topLeft())


class ShowInfoLogger:
    def __init__(self, name="ShowInfoLogger", log_filename="app.log"):
        # Determine the path of the current script and set log file path
        script_directory = os.path.dirname(os.path.abspath(__file__))
        self.log_file = os.path.join(script_directory, log_filename)

        # Check if log file exists, and create it if it doesn't
        if not os.path.exists(self.log_file):
            with open(self.log_file, "w") as f:
                f.write("")  # Create an empty file

        # Set up logging
        self.logger = logging.getLogger(name)
        if not self.logger.handlers:
            self.logger.setLevel(logging.DEBUG)
            file_handler = logging.FileHandler(
                self.log_file, encoding="utf-8"
            )  # Explicit UTF-8 encoding
            file_handler.setLevel(logging.DEBUG)
            formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
            file_handler.setFormatter(formatter)
            self.logger.addHandler(file_handler)

        # Create a separate handler for the game log messages
        self.game_logger = logging.getLogger("GameLogger")
        if not self.game_logger.handlers:
            game_file_handler = logging.FileHandler(self.log_file, encoding="utf-8")
            game_file_handler.setLevel(logging.DEBUG)
            game_formatter = logging.Formatter(
                "%(asctime)s - GAME - %(message)s"
            )  # Custom format for game messages
            game_file_handler.setFormatter(game_formatter)
            self.game_logger.addHandler(game_file_handler)

        # Track the log viewer dialog
        self.log_dialog = None

    def _record(self, level, message):
        """Write to the file log and emit a structured event. No GUI here.

        This is the aqt-free core of logging: it runs identically inside Anki
        and headless. The blocking QMessageBox (info/warning/error) is layered
        on top in ``log_and_showinfo`` and only when a Qt GUI is available.
        """
        # Structured event first so observers (the agent harness, a dev console)
        # see every log line even if the file handler or Qt is unavailable.
        try:
            events.emit("log", level=level, message=message)
        except Exception:
            pass

        if level == "info":
            self.logger.info(message)
        elif level == "warning":
            self.logger.warning(message)
        elif level == "error":
            self.logger.error(message)
        elif level == "game":
            self.game_logger.info(message)

    def log_and_showinfo(self, level, message):
        # Log + emit always; show a blocking dialog only under a Qt GUI.
        self._record(level, message)

        if level in ["info", "warning", "error"]:
            # Lazy, guarded import keeps this module loadable headless. When
            # there is no Qt runtime (the agent harness / tests), the structured
            # event above is the observable record instead of a popup.
            try:
                from PyQt6.QtWidgets import QApplication, QMessageBox

                # The try/except alone is NOT enough, and this is the seam where
                # that matters: PyQt6 being importable is not the same as an
                # application running. Constructing a QWidget without a
                # widget-capable QApplication makes Qt call abort() — a process
                # death, not an exception — so a dev box that happens to have
                # PyQt6 installed would kill the harness here rather than fall
                # through to the event-only path this comment promises.
                #
                # isinstance, not `is None`: QApplication.instance() is inherited
                # from QCoreApplication and hands back whatever application
                # exists, so a console-only QCoreApplication reads as non-None
                # and a QWidget built after it aborts just the same.
                if not isinstance(QApplication.instance(), QApplication):
                    return

                msg_box = QMessageBox()
                msg_box.setWindowTitle("Ankimon")
                msg_box.setText(message)
                msg_box.setIcon(QMessageBox.Icon.Information)
                try:
                    owner_win = _find_visible_owner(QApplication)
                    if owner_win is not None:
                        msg_box.winId()
                        box_handle = msg_box.windowHandle()
                        owner_handle = owner_win.windowHandle()
                        if owner_handle is None:
                            owner_win.winId()
                            owner_handle = owner_win.windowHandle()
                        if box_handle is not None and owner_handle is not None:
                            box_handle.setTransientParent(owner_handle)
                    # QMessageBox computes its wrapped size and default button
                    # inside showEvent(), so show before adjusting and placing.
                    msg_box.ensurePolished()
                    msg_box.show()
                    _position_message_box(msg_box, owner_win, QApplication)
                except Exception:
                    pass
                msg_box.exec()
            except Exception:
                pass

    def log(self, level, message):
        self._record(level, message)

    def game_log(self, message):
        # Log a game-specific message with the GAME- prefix
        self._record("game", message)

    def toggle_log_window(self):
        # Imported lazily so the logger module never hard-depends on Qt.
        from PyQt6.QtWidgets import QTextEdit, QVBoxLayout, QDialog, QPushButton
        from PyQt6.QtCore import Qt
        from ..functions.gui_functions import set_window_icon

        if self.log_dialog and self.log_dialog.isVisible():
            # Close the dialog if it's open and currently focused
            self.log_dialog.close()
            self.log_dialog = None
        else:
            # Create and show the dialog if it's not open
            self.log_dialog = QDialog()
            set_window_icon(self.log_dialog)
            self.log_dialog.setWindowTitle("Log Viewer")
            self.log_dialog.resize(400, 300)

            # Set dialog as a tool window to prevent it from taking focus from the main window
            self.log_dialog.setWindowFlag(Qt.WindowType.Tool)

            # Text edit widget for displaying log content with scroll functionality
            text_edit = QTextEdit()
            text_edit.setReadOnly(True)

            # Load and display the log file contents
            with open(self.log_file, "r", encoding="utf-8") as f:
                log_content = f.read()
                text_edit.setPlainText(log_content)

            # Add a refresh button to reload the log content
            refresh_button = QPushButton("Refresh")
            refresh_button.clicked.connect(
                lambda: text_edit.setPlainText(open(self.log_file).read())
            )

            # Add a clear button to clear the log file content
            clear_button = QPushButton("Clear")
            clear_button.clicked.connect(self.clear_log_file)

            # Layout setup
            layout = QVBoxLayout()
            layout.addWidget(text_edit)
            layout.addWidget(refresh_button)
            layout.addWidget(clear_button)  # Add the Clear button
            self.log_dialog.setLayout(layout)

            # Show the dialog without taking focus away from other windows
            self.log_dialog.show()

    def clear_log_file(self):
        # Clear the log file
        with open(self.log_file, "w") as f:
            f.write("")  # Empty the log file

        # Update the log viewer with the cleared content
        if self.log_dialog:
            from PyQt6.QtWidgets import QTextEdit

            text_edit = self.log_dialog.findChild(QTextEdit)
            if text_edit:
                text_edit.setPlainText("")  # Clear the displayed content in the viewer
