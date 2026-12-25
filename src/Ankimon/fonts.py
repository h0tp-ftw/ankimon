"""Loads Ankimon's own font files into Qt."""

from pathlib import Path


def register_font(path):
    """Make a font file available to Qt. Returns its id, or -1 if that failed.

    Always use this instead of ``QFontDatabase.addApplicationFont(path)``. Qt before
    6.8 lets Windows open the file itself, and Windows then refuses to delete it
    until Anki closes, which made every update of Ankimon fail.
    """
    # Lazy, so that modules that only need fonts under Anki import without Qt.
    from PyQt6.QtGui import QFontDatabase

    try:
        data = Path(path).read_bytes()
    except OSError:
        return -1
    return QFontDatabase.addApplicationFontFromData(data)
