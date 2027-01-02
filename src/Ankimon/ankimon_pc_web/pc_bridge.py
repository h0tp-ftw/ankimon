"""The ``pc`` bridge: what the Pokémon PC page can ask for and do."""

from functools import lru_cache

from PyQt6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QObject,
    QTimer,
    QUrl,
    pyqtSlot,
)
from PyQt6.QtGui import QBitmap, QDesktopServices, QImage, QRegion
from PyQt6.QtWidgets import QApplication

from ..ankimon_profile_web.card_export import PNG_PREFIX, picture_file
from ..functions.gift_codes import GIFT_DISCORD_URL
from ..resources import addon_dir, user_path
from ..services import services
from .pc_data import Refused
from .trade_data import TradeDesk, sprite_of


@lru_cache(maxsize=4096)
def visible_part(path):
    """``[left, top, width, height, picture width, picture height]`` of what isn't empty.

    Sprites have an empty edge. The page centers the Pokémon, and not its picture.
    """
    image = QImage(path)
    if image.isNull():
        return None
    part = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
    if part.isEmpty():
        return None
    size = image.width(), image.height()
    return [part.x(), part.y(), part.width(), part.height(), *size]


def first_picture(url):
    """The first picture of a sprite as a data URL, or "". Only for files of Ankimon."""
    path = picture_file(url, addon_dir, user_path)
    image = QImage(str(path)) if path else QImage()
    if image.isNull():
        return ""
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return PNG_PREFIX + bytes(data.toBase64()).decode("ascii")


class PcBridge(QObject):
    """Passes calls on to ``PcData`` and ``TradeDesk``, and opens the evolution window."""

    def __init__(self, window):
        super().__init__()
        self._w = window
        self._data = window.pc_data
        self._desk = TradeDesk(window.pc_data, first_picture)

    # Lists come in as JSON: PyQt can fail to unpack a QVariant on the first call.
    @pyqtSlot(str, result="QVariant")
    def getBox(self, query_json):
        return self._data.box(query_json)

    @pyqtSlot(str, result="QVariant")
    def getDetails(self, individual_id):
        return self._data.details(individual_id)

    @pyqtSlot(str, result="QVariant")
    def getMoveChoices(self, individual_id):
        return self._data.move_choices(individual_id)

    @pyqtSlot(result="QVariant")
    def getItemChoices(self):
        return self._data.item_choices()

    @pyqtSlot(result="QVariant")
    def getClock(self):
        return self._data.clock()

    @pyqtSlot(bool, result="QVariant")
    def disableAnimations(self, disabled):
        return self._data.disable_animations(disabled)

    @pyqtSlot(str, int, str, str, result="QVariant")
    def teachMove(self, individual_id, slot, move, expected_json):
        return self._data.teach_move(individual_id, slot, move, expected_json)

    @pyqtSlot(str, int, str, result="QVariant")
    def forgetMove(self, individual_id, slot, expected_json):
        return self._data.forget_move(individual_id, slot, expected_json)

    @pyqtSlot(str, str, bool, result="QVariant")
    def lockMove(self, individual_id, move, locked):
        return self._data.lock_move(individual_id, move, locked)

    @pyqtSlot(str, str, result="QVariant")
    def takeBack(self, individual_id, expected_json):
        return self._data.take_back(individual_id, expected_json)

    @pyqtSlot(str, bool, result="QVariant")
    def setFavorite(self, individual_id, favorite):
        return self._data.set_favorite(individual_id, favorite)

    @pyqtSlot(str, str, result="QVariant")
    def rename(self, individual_id, nickname):
        return self._data.rename(individual_id, nickname)

    @pyqtSlot(str, str, result="QVariant")
    def giveItem(self, individual_id, item):
        return self._data.give_item(individual_id, item)

    @pyqtSlot(str, result="QVariant")
    def takeItem(self, individual_id):
        return self._data.take_item(individual_id)

    @pyqtSlot(str, str, str, result="QVariant")
    def train(self, individual_id, cap, stat):
        """Use a Bottle Cap. A gold one trains every stat, so ``stat`` is empty."""
        return self._data.train(individual_id, cap, stat)

    @pyqtSlot(str, result="QVariant")
    def release(self, individual_id):
        return self._data.release(individual_id)

    @pyqtSlot(str, result="QVariant")
    def makeActive(self, individual_id):
        return self._data.act(self._make_active, individual_id)

    @pyqtSlot(str, result="QVariant")
    def openTrade(self, individual_id):
        return self._desk.open(individual_id)

    @pyqtSlot(str, str, result="QVariant")
    def copyForTrade(self, individual_id, what):
        return self._data.answer(self._copy_for_trade, individual_id, what)

    @pyqtSlot(str, str, result="QVariant")
    def pasteForTrade(self, individual_id, text):
        """Without a text, what is in the clipboard. The page only gets a code from it."""
        return self._desk.paste(individual_id, text or QApplication.clipboard().text())

    @pyqtSlot(str, result="QVariant")
    def renewTrade(self, individual_id):
        return self._desk.renew(individual_id)

    @pyqtSlot(int, result=str)
    def spriteOf(self, species):
        """For the shows at the end of a trade, as a data URL."""
        return sprite_of(species)

    @pyqtSlot(str, str, result="QVariant")
    def finishTrade(self, individual_id, offer):
        return self._desk.swap(individual_id, offer)

    @pyqtSlot(str, result="QVariant")
    def copyGiftId(self, individual_id):
        return self._data.answer(self._copy_gift_id, individual_id)

    @pyqtSlot(result="QVariant")
    def openDiscord(self):
        """Where gifts are given away. The page only says when, not which address."""
        if QDesktopServices.openUrl(QUrl(GIFT_DISCORD_URL)):
            return {"ok": True}
        address = GIFT_DISCORD_URL.removeprefix("https://")
        return {"ok": False, "message": f"Your browser didn't open. Go to {address}"}

    @pyqtSlot(result="QVariant")
    def openActiveRegion(self):
        self._w.open_setting("misc.active_region")
        return {"ok": True}

    @pyqtSlot(str, int, result="QVariant")
    def evolve(self, individual_id, target):
        return self._data.act(self._evolve, individual_id, target)

    def _make_active(self, individual_id):
        from ..pyobj.collection_dialog import MainPokemon
        from ..utils import is_alive

        window = services.test_window
        result = MainPokemon(
            self._data.record(individual_id),
            services.main_pokemon,
            services.logger,
            services.translator,
            services.reviewer,
            window if is_alive(window) else None,
        )
        if not result["ok"]:
            raise Refused(result["message"])
        return result["message"]

    def _copy_gift_id(self, individual_id):
        gift_id = self._data.record(individual_id)["gift_id"]
        QApplication.clipboard().setText(str(gift_id))
        return {"message": "The gift ID is copied."}

    def _copy_for_trade(self, individual_id, what):
        QApplication.clipboard().setText(self._desk.text(individual_id, what))
        return {}

    def _evolve(self, individual_id, target):
        species, item = self._data.possible_evolution(individual_id, target)

        def open_window():
            from ..singletons import get_evo_window

            prompt = get_evo_window()
            prompt.ask_pokemon_evo(individual_id, species, target, item_name=item)
            # It can still be open behind this window from the last evolution.
            if prompt.isMinimized():
                prompt.showNormal()
            prompt.raise_()
            prompt.activateWindow()

        self._after_the_answer(open_window)

    @staticmethod
    def _after_the_answer(open_window):
        """Open a window once the page has its answer, so that it doesn't stand still."""

        def run():
            try:
                open_window()
            except Exception as error:
                services.ui.report_error(error, "The window could not be opened.")

        QTimer.singleShot(0, run)
