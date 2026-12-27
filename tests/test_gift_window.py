"""The ``gift`` bridge between the pop-up on Profile and ``gift_codes.py``.

``harness.checks.probe_real_profile`` opens a gift in the real page.
"""

import http.server
import json
import re
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtWidgets import QApplication

from Ankimon.ankimon_profile_web import gift_bridge
from Ankimon.functions import gift_codes
from Ankimon.functions.mobile_sync import mobile_sync_guard
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

WEB = Path(__file__).resolve().parents[1] / "src" / "Ankimon" / "ankimon_profile_web"
MESSAGE = "Hey @bob, your gift code is `K7QM-2XPD-9RTA`!"
GIFT = {
    "id": "one",
    "pokemon": {"id": 172, "level": 50, "shiny": True},
    "note": "<b>Thanks</b>",
    "from": "Oura",
}


class Window(SimpleNamespace):
    """A shell window that only remembers what it told the page."""

    def __init__(self):
        self.answers, self.open, self.minimized = [], True, False
        page = SimpleNamespace(runJavaScript=self._run)
        self.webview_profile = SimpleNamespace(
            page=lambda: page, isVisible=lambda: self.open
        )
        self.profile_data = SimpleNamespace(_sprite_url=lambda pokemon: None)

    def _run(self, script):
        answer = re.fullmatch(
            r"if \(window\.showGift\) window\.showGift\((.*)\);", script
        )
        self.answers.append(json.loads(answer[1]))

    def objectName(self):
        return "ankimonShell"

    def isMinimized(self):
        return self.minimized


@pytest.fixture
def server(monkeypatch):
    """A gift belongs to the first one who asks for it, as on the real server."""
    fake = SimpleNamespace(reply=None, owner=None, requests=0)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fake.requests += 1
            fake.owner = fake.owner or body["claim_id"]
            taken = fake.owner != body["claim_id"]
            status, answer = fake.reply or (
                (409, {"error": "used"}) if taken else (200, {"gift": GIFT})
            )
            data = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, args=(0.01,))
        thread.start()
        url = f"http://127.0.0.1:{httpd.server_address[1]}"
        monkeypatch.setattr(gift_codes, "GIFT_SERVER_URL", url)
        yield fake
        httpd.shutdown()
        thread.join()


@pytest.fixture
def gifts(qtbot, tmp_path, monkeypatch, server):
    """The bridge on a real save. ``finish`` lets the answer of the server arrive."""
    db = AnkimonDB(db_path=tmp_path / "ankimon.db")
    settings = SimpleNamespace(config={}, get=lambda _key, default=None: default)
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "settings", settings)
    monkeypatch.setattr(services, "main_pokemon", None)
    for name in ("logger", "ui"):
        monkeypatch.setattr(services, name, MagicMock())
    waiting = []

    def run_query(task, success, failure):
        def work():
            assert threading.current_thread() is not threading.main_thread()
            try:
                result = task()
            except Exception as error:
                waiting.append(lambda error=error: failure(error))
            else:
                waiting.append(lambda: success(result))

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()

    def finish():
        waiting.pop()()
        return window.answers[-1]

    monkeypatch.setattr(gift_bridge, "run_query", run_query)
    window = Window()
    yield SimpleNamespace(
        bridge=gift_bridge.GiftBridge(window),
        window=window,
        db=db,
        finish=finish,
        server=server,
        notice=services.ui.sync_notice,
        path=tmp_path,
    )
    db.close()


def test_the_page_calls_only_slots_that_exist():
    """A renamed slot or function fails silently in the web view."""
    page = (WEB / "gift.js").read_text(encoding="utf-8")
    profile = (WEB / "profile.js").read_text(encoding="utf-8")
    bridge = (WEB / "gift_bridge.py").read_text(encoding="utf-8")
    slots = set(re.findall(r"@pyqtSlot\([^\n]*\)\n    def (\w+)\(", bridge))
    called = r"(?:\(await bridge\)|bridge\.then\(gift => gift)\.(\w+)\("
    assert slots == set(re.findall(called, page))
    offered = set(re.findall(r"window\.(\w+Gift) =", page))
    assert set(re.findall(r"window\.(\w+Gift)\(", bridge + profile)) == offered


def test_a_gift_is_asked_for_once_and_shown(gifts):
    gifts.bridge.openGift(MESSAGE)
    gifts.bridge.openGift(MESSAGE)  # Pressed twice
    assert gifts.server.requests == 1 and not gifts.window.answers
    answer = gifts.finish()
    assert answer == {
        "name": "Pichu",
        "level": 50,
        "shiny": True,
        "note": "<b>Thanks</b>",
        "from": "Oura",
        "unusable": "",
    }
    assert [mon["id"] for mon in gifts.db.get_all_pokemon()] == [172]
    gifts.notice.assert_not_called()

    gifts.bridge.openGift(MESSAGE)
    assert gifts.finish() == {"problem": gift_codes.PROBLEMS["opened"]}
    assert gifts.db.get_pokemon_count() == 1


@pytest.mark.parametrize(
    "reply, reason",
    [
        ((404, {"error": "unknown"}), "unknown"),
        ((409, {"error": "used"}), "used"),
        ((409, {"error": "choose"}), "choose"),
        ((410, {"error": "expired"}), "expired"),
        ((410, {"error": "cancelled"}), "cancelled"),
        ((500, {}), "server"),
    ],
)
def test_a_refused_gift_says_why_and_can_be_tried_again(gifts, reply, reason):
    gifts.server.reply = reply
    gifts.bridge.openGift(MESSAGE)
    answer = {"problem": gift_codes.PROBLEMS[reason]}
    # The page then has a button for it.
    assert gifts.finish() == {**answer, **({"choose": True} if reason == "choose" else {})}
    gifts.server.reply = None
    gifts.bridge.openGift(MESSAGE)
    assert gifts.finish()["name"] == "Pichu"
    services.ui.report_error.assert_not_called()


def test_what_stops_it_before_the_server_is_asked(gifts):
    gifts.bridge.openGift("hello")
    with mobile_sync_guard():
        gifts.bridge.openGift(MESSAGE)
    problems = [answer["problem"] for answer in gifts.window.answers]
    assert problems == [gift_codes.PROBLEMS[key] for key in ("unknown", "busy")]
    assert not gifts.server.requests


@pytest.mark.parametrize("unseen", [{"open": False}, {"minimized": True}])
def test_a_window_out_of_sight_does_not_lose_the_gift(gifts, unseen):
    gifts.bridge.openGift(MESSAGE)
    vars(gifts.window).update(unseen)
    gifts.finish()
    assert gifts.db.get_pokemon_count() == 1
    assert "Pichu is in your Pokémon PC" in gifts.notice.call_args.args[0]

    gifts.bridge.openGift(MESSAGE)
    gifts.finish()
    assert gift_codes.PROBLEMS["opened"] in gifts.notice.call_args.args[0]


WHY = "Locked until your trainer level is 50. You are at 0."


def test_the_player_learns_that_a_gift_is_locked(gifts):
    gifts.server.reply = (200, {"gift": {**GIFT, "unlock_level": 50}})
    gifts.bridge.openGift(MESSAGE)
    gifts.window.isMinimized = lambda: True  # So that Anki says it, too
    assert gifts.finish()["unusable"] == WHY
    gifts.notice.assert_called_once_with(
        f"Your gift is open. Pichu is in your Pokémon PC. {WHY}"
    )


def test_a_deleted_window_does_not_lose_the_gift(gifts, monkeypatch):
    """Ankimon can restart, which deletes its windows, while the server answers."""
    gifts.bridge.openGift(MESSAGE)

    def deleted():
        raise RuntimeError("wrapped C/C++ object has been deleted")

    monkeypatch.setattr(gifts.window, "objectName", deleted, raising=False)
    monkeypatch.setattr(gifts.window, "webview_profile", None)
    with pytest.raises(IndexError):
        gifts.finish()  # The page heard nothing.
    assert gifts.db.get_pokemon_count() == 1
    gifts.notice.assert_called_once()


def test_another_save_does_not_get_the_gift(gifts, monkeypatch):
    gifts.bridge.openGift(MESSAGE)
    other = AnkimonDB(db_path=gifts.path / "other.db")
    with monkeypatch.context() as patch:
        patch.setattr(services, "db", other)
        assert gifts.finish() == {"problem": gift_codes.PROBLEMS["save_changed"]}
        assert other.get_pokemon_count() == 0
    other.close()
    # Back in the save that asked for it, the same code still opens it.
    gifts.bridge.openGift(MESSAGE)
    assert gifts.finish()["name"] == "Pichu"


def test_quitting_before_the_answer_arrives_loses_nothing(gifts):
    gifts.bridge.openGift(MESSAGE)  # The server gives it away, and nobody hears it.
    assert gifts.server.owner and gifts.db.get_pokemon_count() == 0
    gifts.bridge = gift_bridge.GiftBridge(gifts.window)
    gifts.bridge.openGift(MESSAGE)
    assert gifts.finish()["name"] == "Pichu"


def test_a_gift_without_its_picture_is_still_open(gifts):
    """It is saved by then, so the same code would be refused."""
    def fail(_pokemon):
        raise OSError("disk error")

    gifts.window.profile_data._sprite_url = fail
    gifts.bridge.openGift(MESSAGE)
    assert gifts.finish()["name"] == "Pichu"
    assert gifts.db.get_pokemon_count() == 1
    services.ui.report_error.assert_not_called()


@pytest.mark.parametrize("step", ["claim_id", "request_gift", "save_gift"])
def test_another_error_is_reported(gifts, monkeypatch, step):
    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(gift_bridge, step, fail)
        gifts.bridge.openGift(MESSAGE)
        if step != "claim_id":
            gifts.finish()
    assert gifts.window.answers == [{"problem": ""}]
    (error, message), _ = services.ui.report_error.call_args
    assert str(error) == "disk full" and "same code again" in message
    gifts.bridge.openGift(MESSAGE)
    assert gifts.finish()["name"] == "Pichu"


@pytest.mark.parametrize(
    "text, code",
    [(MESSAGE, "K7QM-2XPD-9RTA"), ("k7qm2xpd9rta", "K7QM-2XPD-9RTA"), ("hello there", "")],
)
def test_the_code_in_a_pasted_text_is_found(gifts, text, code):
    assert gifts.bridge.findCode(text) == code
    assert not gifts.server.requests


def test_each_gift_has_another_show(gifts, monkeypatch):
    """The first one shows the giant. A code that was refused doesn't count."""
    files = {path.stem for path in (WEB / "gift_shows").glob("*.js")}
    assert files == {*gift_bridge.SHOWS, "engine"}
    for name in gift_bridge.SHOWS:
        script = (WEB / "gift_shows" / f"{name}.js").read_text(encoding="utf-8")
        assert re.findall(r"GiftShow\.add\('(\w+)'", script) == [name]

    seen = []
    for number in range(6):
        seen.append(gifts.bridge.nextShow())
        gifts.server.reply = (410, {"error": "expired"})
        gifts.bridge.openGift(MESSAGE)
        gifts.finish()
        assert gifts.bridge.nextShow() == seen[-1]
        gifts.server.reply = (200, {"gift": {**GIFT, "id": f"gift-{number}"}})
        gifts.bridge.openGift(MESSAGE)
        gifts.finish()
    assert seen == ["giant", "moose", "unwrap", "claw", "fireworks", "giant"]
    # Without a show the gift still opens.
    monkeypatch.setattr(gifts.db, "count_opened_gifts", MagicMock(side_effect=OSError))
    assert gifts.bridge.nextShow() == ""


def test_a_show_gets_sprites_and_nothing_else(gifts, monkeypatch):
    sprites = gifts.path / "sprites" / "front_default"
    sprites.mkdir(parents=True)
    (sprites / "25.png").write_bytes(b"picture")
    (sprites / "25.txt").write_bytes(b"secret")
    monkeypatch.setattr("Ankimon.resources.user_path", gifts.path)
    gifts.window.addon_dir = gifts.path
    front = "../user_files/sprites/front_default"
    assert gifts.bridge.picture(f"{front}/25.png") == "data:image/png;base64,cGljdHVyZQ=="
    for url in (
        f"{front}/26.png",
        f"{front}/25.txt",
        "../user_files/sprites/../ankimon.db",
        "",
    ):
        assert gifts.bridge.picture(url) == ""


def test_the_page_to_choose_a_pokemon_opens_in_the_browser(gifts, monkeypatch):
    browser = MagicMock(return_value=True)
    monkeypatch.setattr(gift_bridge.QDesktopServices, "openUrl", browser)
    monkeypatch.setattr(gift_codes, "GIFT_SERVER_URL", "https://gifts.example")
    assert gifts.bridge.choosePokemon("k7qm-2xpd-9rta") is True
    url = browser.call_args.args[0].toString()
    assert url == "https://gifts.example/choose#K7QM2XPD9RTA"
    assert gifts.bridge.choosePokemon("no code") is False
    browser.assert_called_once()


def test_a_copied_code_is_only_filled_in(gifts, monkeypatch):
    copied = SimpleNamespace(text=lambda: MESSAGE)
    monkeypatch.setattr(QApplication, "clipboard", lambda: copied)
    assert gifts.bridge.codeInClipboard() == "K7QM-2XPD-9RTA"
    assert not gifts.server.requests
    gifts.bridge.openGift(MESSAGE)
    gifts.finish()
    assert gifts.bridge.codeInClipboard() == ""  # It has been used.
    copied.text = lambda: "my password"
    assert gifts.bridge.codeInClipboard() == ""
