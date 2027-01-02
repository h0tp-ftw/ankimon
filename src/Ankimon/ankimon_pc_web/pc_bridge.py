"""The ``pc`` bridge: what the Pokémon PC page can ask for and do."""

from functools import lru_cache

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSlot
from PyQt6.QtGui import QBitmap, QDesktopServices, QImage, QRegion
from PyQt6.QtWidgets import QApplication

from ..functions.gift_codes import GIFT_DISCORD_URL
from ..services import services
from .pc_data import Refused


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


class PcBridge(QObject):
    """Passes calls on to ``PcData``, and opens the Qt windows for a trade or evolution."""

    def __init__(self, window):
        super().__init__()
        self._w = window
        self._data = window.pc_data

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

    @pyqtSlot(str, bool, result="QVariant")
    def setTeamMember(self, individual_id, member):
        """Add the Pokémon to the team, or take it out."""
        return self._data.act(self._team_member, individual_id, member)

    @pyqtSlot(str, bool, result="QVariant")
    def setXpShare(self, individual_id, share):
        """Let the Pokémon hold the XP Share, or take it back."""
        return self._data.act(self._xp_share, individual_id, share)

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
    def trade(self, individual_id):
        return self._data.act(self._trade, individual_id)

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

    def _team_member(self, individual_id, member):
        return self._saved(
            self._w.profile_data.handle_set_team_member(individual_id, member)
        )

    def _xp_share(self, individual_id, share):
        return self._saved(
            self._w.profile_data.handle_set_xp_share(individual_id, share)
        )

    @staticmethod
    def _saved(result):
        """The team screen's save answer as the message of a PC action."""
        if not result.get("ok"):
            raise Refused(result.get("message") or "Your team was not saved.")
        return result.get("message") or "Team saved."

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

    def _trade(self, individual_id):
        record, row = self._data.tradable(individual_id)

        def open_window():
            from ..pyobj.pokemon_trade import PokemonTrade

            # Its constructor returns when the player closes the window.
            PokemonTrade(
                record["name"],
                record["id"],
                record["level"],
                record["ability"],
                record["iv"],
                record["ev"],
                record["gender"],
                record["attacks"],
                individual_id,
                record.get("shiny", False),
                services.logger,
                lambda: self._traded(record, row),
                parent_window=self._w,
                nature=record.get("nature") or "serious",
            )

        self._after_the_answer(open_window)

    def _traded(self, record, row):
        """Show the Pokémon that took the place of the traded one."""
        self._w.pending_pc_pokemon = self._data.traded(record, row)
        self._w.push_screen_data()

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
