"""What the Leaderboard page may ask for."""

import json

from aqt.operations import QueryOp
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from . import leaderboard_data as data


class LeaderboardBridge(QObject):
    # The number of the request, then its answer as JSON. It is null after an error.
    answered = pyqtSignal(int, str)

    def __init__(self, window, logger):
        super().__init__(window)
        self._w = window
        self._logger = logger

    @pyqtSlot(result=str)
    def getAccount(self):
        return json.dumps(data.account())

    @pyqtSlot(int, str)
    def requestBoard(self, number, query):
        query = json.loads(query)
        me = data.account()
        friends = me["friends"] if query.get("friends") else None
        self._ask(number, lambda: data.board(query, me["username"], friends))

    @pyqtSlot(int, str)
    def requestHistory(self, number, username):
        self._ask(number, lambda: data.rank_history(username))

    @pyqtSlot(int)
    def requestWinners(self, number):
        self._ask(number, data.winners)

    @pyqtSlot(str, bool, result=str)
    def setFriend(self, username, listed):
        return json.dumps(data.set_listed("leaderboard.friends", username, listed))

    @pyqtSlot(str, bool, result=str)
    def setHidden(self, username, listed):
        return json.dumps(data.set_listed("leaderboard.hidden", username, listed))

    @pyqtSlot()
    def openAccount(self):
        self._w.open_setting("leaderboard.username")

    @pyqtSlot()
    def openWebsite(self):
        from ..functions.url_functions import open_leaderboard_url

        open_leaderboard_url()

    def _ask(self, number, read):
        def failed(error):
            self._logger.log("warning", f"The leaderboard did not answer: {error}")
            self.answered.emit(number, "null")

        QueryOp(
            parent=self._w,
            op=lambda _col: read(),
            success=lambda answer: self.answered.emit(number, json.dumps(answer)),
        ).failure(failed).without_collection().run_in_background()
