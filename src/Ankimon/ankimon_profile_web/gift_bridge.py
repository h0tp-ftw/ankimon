"""The ``gift`` bridge: the pop-up on the Profile page that opens a gift code."""

import json

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication

from ..background_ops import run_query
from ..functions.gift_codes import (
    GiftProblem,
    choose_url,
    claim_id,
    read_code,
    request_gift,
    save_gift,
)
from ..functions.gift_lock import why_locked
from ..services import services
from ..utils import is_alive, png_to_base64
from .card_export import picture_file
from .profile_data import _local_species_name

# In gift_shows. The first gift of a player shows the first of them, and so on.
SHOWS = ("giant", "moose", "unwrap", "claw", "fireworks")


class GiftBridge(QObject):
    """Follows the four steps in ``gift_codes.py``, one gift at a time.

    The answer goes to ``window.showGift``. If the player closed the window in the
    meantime, Anki says it too.
    """

    def __init__(self, window):
        super().__init__()
        self._w = window
        self._busy = False
        self._opened = None  # The code of the last gift

    @pyqtSlot(str, result=str)
    def findCode(self, text):
        """The code in what a player pasted, which can be the whole message, or ""."""
        code = read_code(text)
        return f"{code[:4]}-{code[4:8]}-{code[8:]}" if code else ""

    @pyqtSlot(result=str)
    def codeInClipboard(self):
        code = self.findCode(QApplication.clipboard().text())
        return "" if code.replace("-", "") == self._opened else code

    @pyqtSlot(result=str)
    def nextShow(self):
        try:
            return SHOWS[services.db.count_opened_gifts() % len(SHOWS)]
        except Exception as error:
            services.logger.log("error", f"No show for a gift: {error}")
            return ""

    @pyqtSlot(str, result=str)
    def picture(self, url):
        """A sprite as a data URL, or "": the page can't read the pixels of a file."""
        from ..resources import user_path

        path = picture_file(url, self._w.addon_dir, user_path)
        return png_to_base64(str(path)) if path and path.suffix == ".png" else ""

    @pyqtSlot(str, result=bool)
    def choosePokemon(self, text):
        """Open the page where the player picks the Pokémon for this code."""
        code = read_code(text)
        return bool(code and QDesktopServices.openUrl(QUrl(choose_url(code))))

    @pyqtSlot(str)
    def openGift(self, text):
        if self._busy:
            return
        self._busy = True
        try:
            code = read_code(text)
            if code is None:
                raise GiftProblem("unknown")
            claim, save = claim_id(code), services.db.identity_token()
            run_query(
                lambda: request_gift(code, claim),
                lambda gift: self._save(gift, code, save),
                self._refuse,
            )
        except Exception as error:
            self._refuse(error)

    def _save(self, gift, code, save):
        try:
            pokemon = save_gift(gift, expected_db_identity=save)
        except Exception as error:
            self._refuse(error)
            return
        self._opened = code
        name = _local_species_name(pokemon["name"], pokemon["id"])
        unusable = why_locked(pokemon, services.db)
        answer = {
            "name": name,
            "level": pokemon["level"],
            "shiny": pokemon["shiny"],
            "note": gift["note"],
            "from": gift["from"],
            "unusable": unusable,
            **self._picture(pokemon),
        }
        notice = f"Your gift is open. {name} is in your Pokémon PC. {unusable}"
        self._answer(answer, notice.rstrip())

    def _picture(self, pokemon):
        """Empty without a sprite, and if it fails: the gift is saved and has to be shown."""
        from ..ankimon_pc_web.pc_bridge import visible_part

        try:
            sprite = self._w.profile_data._sprite_url(pokemon)
            if not sprite:
                return {}
            # Its address is relative to the page.
            path = self._w.addon_dir / "ankimon_profile_web" / sprite
            return {"sprite": sprite, "art": visible_part(str(path))}
        except Exception as error:
            services.logger.log("error", f"The picture of a gift can't be shown: {error}")
            return {}

    def _refuse(self, error):
        if isinstance(error, GiftProblem):
            answer = {"problem": str(error)}
            if error.reason == "choose":
                answer["choose"] = True
            self._answer(answer, f"Your gift was not opened. {error}")
            return
        self._answer({"problem": ""})
        try:
            raise error  # The report needs a traceback, also of an error from the worker.
        except Exception:
            services.ui.report_error(
                error, "The gift could not be opened. Try the same code again."
            )

    def _answer(self, answer, notice=""):
        self._busy = False
        seen = False
        if is_alive(self._w):  # Ankimon can restart while the server answers.
            view = self._w.webview_profile
            view.page().runJavaScript(
                f"if (window.showGift) window.showGift({json.dumps(answer)});"
            )
            seen = view.isVisible() and not self._w.isMinimized()
        if notice and not seen:
            services.ui.sync_notice(notice)
