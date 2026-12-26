"""Windows must be able to delete Ankimon's fonts while Anki has them loaded.

Qt before 6.8 passes a font's path on to Windows, which then keeps the file open. Run
this with such a version: later ones read the file into memory and prove nothing.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "Ankimon"

# In its own process: the font database that matters needs the real "windows"
# platform, and a font stays loaded until the process ends.
SCRIPT = """
import importlib.util, os, sys
from PyQt6.QtGui import QFont, QFontDatabase, QFontInfo, QGuiApplication

module, by_path, from_memory = sys.argv[1:]
spec = importlib.util.spec_from_file_location("fonts", module)
fonts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fonts)
app = QGuiApplication([])

def deletable(path, register):
    font_id = register(path)
    assert font_id >= 0, path
    family = QFontDatabase.applicationFontFamilies(font_id)[0]
    assert QFontInfo(QFont(family)).family() == family
    try:
        os.unlink(path)
    except OSError as error:
        print(type(error).__name__, error, file=sys.stderr)
        return "locked"
    return "deleted"

print(deletable(from_memory, fonts.register_font))
print(deletable(by_path, QFontDatabase.addApplicationFont))
"""


@pytest.mark.skipif(os.name != "nt", reason="only Windows locks loaded fonts")
def test_registered_fonts_can_be_deleted(tmp_path):
    pytest.importorskip("PyQt6.QtGui")
    # Two different fonts, so that one can't answer for the other.
    by_path = shutil.copy(SRC / "addon_files" / "Early GameBoy.ttf", tmp_path)
    from_memory = shutil.copy(SRC / "addon_files" / "pkmn_w.ttf", tmp_path)

    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(SRC / "fonts.py"), by_path, from_memory],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "QT_QPA_PLATFORM": "windows"},
    )

    assert result.returncode == 0, result.stderr
    ours, qt = result.stdout.split()
    assert ours == "deleted", result.stderr
    if qt == "deleted":
        pytest.skip("this Qt version doesn't lock fonts, so this proves nothing")
