"""What the Leaderboard page may ask for."""

import json

from aqt.operations import QueryOp
from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QFileDialog

from . import leaderboard_data as data

MAX_FILE = 100_000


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

    @pyqtSlot(int)
    def requestActive(self, number):
        self._ask(number, data.active_users)

    @pyqtSlot(str, str, result=str)
    def setView(self, name, value):
        account = data.set_view(name, json.loads(value))
        if name == "mini":
            self._w.fit_mini()
        return json.dumps(account)

    @pyqtSlot(int)
    def importFriends(self, number):
        self._with_file(number, self._import_friends)

    @pyqtSlot(int)
    def exportFriends(self, number):
        self._with_file(number, self._export_friends)

    def _with_file(self, number, use):
        """Ask for a file once the page's call has ended. Null: nothing was done."""

        def run():
            try:
                answer = use()
            except (OSError, ValueError) as error:
                self._logger.log("warning", f"The friends file did not work: {error}")
                answer = {"failed": True}
            self.answered.emit(number, json.dumps(answer or {}))

        QTimer.singleShot(0, run)

    def _import_friends(self):
        path, _ = QFileDialog.getOpenFileName(
            self._w, "Import friends", "", "Text files (*.txt);;All files (*)"
        )
        if not path:
            return None
        with open(path, encoding="utf-8") as file:
            added = data.add_friends(file.read(MAX_FILE))
        return {"added": added, "account": data.account()}

    def _export_friends(self):
        path, _ = QFileDialog.getSaveFileName(
            self._w, "Export friends", "ankimon-friends.txt", "Text files (*.txt)"
        )
        if not path:
            return None
        with open(path, "w", encoding="utf-8") as file:
            file.write(data.friends_text())
        return {"saved": True}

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
