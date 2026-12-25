from ..resources import icon_path


def set_window_icon(window):
    """Give an Ankimon window the shared Poké Ball icon (docs/design.md)."""
    from PyQt6.QtGui import QIcon  # Lazy, so this module imports without Qt.

    window.setWindowIcon(QIcon(str(icon_path)))
