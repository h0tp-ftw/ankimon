"""The Leaderboard screen: what it asks the server for, and what it lets through."""

import json
import re
import sys
from types import SimpleNamespace

import pytest

from Ankimon.ankimon_leaderboard_web import leaderboard_data as data


class FakeSettings(dict):
    def set(self, key, value):
        self[key] = value


class Answer:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, size):
        for start in range(0, len(self.body), size):
            yield self.body[start : start + size]


@pytest.fixture
def settings(monkeypatch):
    saved = FakeSettings(
        {
            "leaderboard.username": "Red",
            "leaderboard.api_key": "key",
            "misc.leaderboard": True,
            "leaderboard.friends": [],
            "leaderboard.hidden": [],
        }
    )
    monkeypatch.setattr(data, "services", SimpleNamespace(settings=saved))
    return saved


@pytest.fixture
def server(monkeypatch):
    """Records each request and answers with ``server.answers[path]``."""
    fake = SimpleNamespace(asked=[], answers={})

    def get(url, params, timeout, stream):
        path = url.removeprefix(data.API_URL)
        fake.asked.append((path, params))
        answer = fake.answers[path]
        answer = answer(params) if callable(answer) else answer
        if isinstance(answer, Exception):
            raise answer
        return Answer(
            answer if isinstance(answer, bytes) else json.dumps(answer).encode()
        )

    monkeypatch.setattr(data.requests, "get", get)
    return fake


def entry(rank, **changes):
    return {
        "username": f"user{rank}",
        "trainerName": f"Trainer {rank}",
        "trainerRank": "Rookie",
        "trainerSprite": "ash.png",
        "rank": rank,
        "score": 1000.4 - rank,
        "level": 5,
        "amountPokemon": 10,
        "shinies": 1,
        "pokedexEntries": 9,
        "highestLevel": 50,
        "pointsNeeded": 3.6,
        "lastSyncedAt": "2026-12-29T10:39:33.189Z",
        **changes,
    }


def test_a_page_of_the_ranking(settings, server):
    server.answers["leaderboard"] = {
        "leaderboard": [entry(1)],
        "total": 2157,
        "pinned": entry(334, username="Red"),
    }
    query = {"period": "week", "sort": "shinies", "order": "desc", "page": 2}
    page = data.board({**query, "search": "  as  h "}, "Red")

    path, asked = server.asked[0]
    assert path == "leaderboard" and "friends" not in asked
    assert asked == {**query, "limit": 50, "search": "as h", "pin": "Red"}
    assert page["total"] == 2157 and page["me"]["rank"] == 334
    (first,) = page["trainers"]
    assert first["name"] == "Trainer 1" and first["score"] == 999
    assert first["pointsNeeded"] == 4 and first["sprite"] == "ash.png"


def test_the_page_can_only_ask_for_what_exists(settings, server):
    server.answers["leaderboard"] = {}
    data.board({"period": "x", "sort": "password", "order": 1, "page": "-3"})
    assert server.asked[0][1] == {
        "period": "all",
        "sort": "rank",
        "order": "asc",
        "page": 1,
        "limit": 50,
    }


def test_friends_are_ranked_with_the_player(settings, server):
    server.answers["leaderboard"] = {}
    data.board({}, "Red", ["Blue", "Red", "Ünal"])
    assert json.loads(server.asked[0][1]["friends"]) == ["Blue", "Red", "Ünal"]
    data.board({}, "Red", [])
    assert json.loads(server.asked[1][1]["friends"]) == ["Red"]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "text",
        {},
        {"username": ""},
        {"username": 5},
        {"username": "x" * 201},
    ],
)
def test_an_entry_without_a_username_is_left_out(settings, server, bad):
    server.answers["leaderboard"] = {"leaderboard": [bad, entry(2)], "pinned": bad}
    page = data.board({})
    assert [trainer["rank"] for trainer in page["trainers"]] == [2]
    assert page["me"] is None


def test_odd_values_of_other_players_are_harmless(settings, server):
    server.answers["leaderboard"] = (
        b'{"leaderboard": [{"username": "a", "trainerName": "  x\\n y ", "shinies": -1e-09,'
        b' "highestLevel": -0.67, "score": NaN, "level": Infinity, "rank": "1",'
        b' "trainerSprite": "../../../secret.png", "lastSyncedAt": "<b>"}], "total": null}'
    )
    page = data.board({})
    (trainer,) = page["trainers"]
    assert trainer["name"] == "x y" and trainer["sprite"] == "" and not trainer["seen"]
    assert {
        trainer[key] for key in ("shinies", "highestLevel", "score", "level", "rank")
    } == {0}
    assert page["total"] == 0
    json.dumps(page, allow_nan=False)


@pytest.mark.parametrize(
    "sprite", ["no-such-trainer.png", "ash.gif", "a/ash.png", None, 3]
)
def test_a_sprite_has_to_be_one_that_ships(sprite):
    assert data._sprite(sprite) == ""


@pytest.mark.parametrize(
    "body",
    [b"[]", b"<html>", b" " * (data.MAX_BYTES + 1)],
    ids=["list", "page", "too long"],
)
def test_an_answer_in_another_form_is_an_error(settings, server, body):
    server.answers["leaderboard"] = body
    with pytest.raises(ValueError):
        data.board({})


def test_rank_history_and_winners(settings, server):
    server.answers["profile"] = {
        "progress": {"points": [{"rank": r} for r in (9, 8, 7, None, 6, 5, 4, 3, 2)]}
    }
    assert data.rank_history("Red") == [8, 7, 6, 5, 4, 3, 2]
    server.answers["profile"] = {"progress": None}
    assert data.rank_history("Red") == []

    server.answers["events"] = {
        "winners": [
            {"username": "New", "period": "week", "end": "2026-12-28"},
            {"username": "Old", "period": "week", "end": "2026-12-21"},
            {"username": "New", "period": "month", "end": "2026-12-01"},
            {"username": "Odd", "period": "year", "end": "2026-12-01"},
            None,
        ]
    }
    assert data.winners() == {
        "latest": {"week": "New", "month": "New"},
        "wins": {"New": 2, "Old": 1},
    }


def test_friends_and_hidden_trainers_are_saved_once(settings):
    data.set_listed("leaderboard.friends", "Blue", True)
    assert data.set_listed("leaderboard.friends", "Blue", True)["friends"] == ["Blue"]
    assert data.set_listed("leaderboard.friends", "Blue", False)["friends"] == []
    assert data.set_listed("leaderboard.hidden", "", True)["hidden"] == []
    settings["leaderboard.friends"] = "broken"
    assert data.account()["friends"] == []


def test_the_page_never_gets_the_api_key(settings):
    assert "key" not in json.dumps(data.account())
    assert data.account()["sends"] is True
    settings["leaderboard.api_key"] = ""
    assert data.account()["sends"] is False


def ranking_of(total, me=None):
    def ranking(asked):
        first = (asked["page"] - 1) * 50 + 1
        entries = [
            entry(n, username="Red") if n == me else entry(n)
            for n in range(first, min(first + 50, total + 1))
        ]
        pinned = entry(me, username="Red") if me else None
        return {"leaderboard": entries, "total": total, "pinned": pinned}

    return ranking


def test_the_home_screen_gets_the_whole_ranking_in_one_answer(settings, server):
    server.answers["leaderboard"] = lambda asked: {
        "leaderboard": [entry(n) for n in range(1, 401)],
        "total": 400,
    }
    server.answers["events"] = {"winners": []}
    shown = data.home_board("all", "score", "Red")
    assert [trainer["place"] for trainer in shown["trainers"]] == list(range(1, 401))
    assert shown["total"] == 400
    assert [
        "limit" in asked for path, asked in server.asked if path == "leaderboard"
    ] == [False]


def test_the_home_screen_leaves_out_hidden_trainers_and_can_do_without_medals(
    settings, server
):
    server.answers["leaderboard"] = ranking_of(3)
    server.answers["events"] = OSError("offline")
    settings["leaderboard.hidden"] = ["user2"]
    shown = data.home_board("week", "level", "")
    assert [trainer["place"] for trainer in shown["trainers"]] == [1, 3]
    assert shown["wins"] == {}
    asked = server.asked[0][1]
    assert (asked["period"], asked["sort"], asked["order"]) == ("week", "level", "desc")


@pytest.fixture
def home(monkeypatch, settings):
    from Ankimon.gui_classes import home_leaderboard

    monkeypatch.setattr(
        home_leaderboard, "services", SimpleNamespace(settings=settings)
    )
    settings[home_leaderboard.SETTING] = True
    addons = SimpleNamespace(addonFromModule=lambda _: "ankimon")
    monkeypatch.setattr(
        home_leaderboard, "mw", SimpleNamespace(state="review", addonManager=addons)
    )
    home_leaderboard.forget()
    yield home_leaderboard
    home_leaderboard.forget()


def test_the_home_screen_has_the_board_by_default(home):
    from Ankimon.pyobj.settings import DEFAULT_CONFIG

    assert DEFAULT_CONFIG[home.SETTING] is True


def test_saving_the_settings_draws_the_home_screen_again_when_the_board_changed(
    home, settings, monkeypatch
):
    draws = []
    anki = SimpleNamespace(
        state="deckBrowser",
        deckBrowser=SimpleNamespace(refresh=lambda: draws.append(1)),
    )
    monkeypatch.setattr(home, "mw", anki)
    monkeypatch.setattr(home, "_refresh", lambda: None)

    def draw():
        home.deck_browser_will_render(None, SimpleNamespace(stats=""))

    settings[home.SETTING] = False
    draw()
    home.settings_saved()
    assert draws == []
    settings[home.SETTING] = True
    home.settings_saved()
    assert len(draws) == 1
    draw()
    home.settings_saved()
    assert len(draws) == 1
    settings["leaderboard.username"] = "Someone else"
    home.settings_saved()
    assert len(draws) == 2
    anki.state = "review"
    home.settings_saved()
    assert len(draws) == 2


def test_the_home_screen_is_left_alone_when_the_board_is_off(
    home, settings, monkeypatch
):
    settings[home.SETTING] = False
    monkeypatch.setattr(home, "_refresh", lambda: pytest.fail("asked the server"))
    content = SimpleNamespace(stats="Studied 5 cards")
    home.deck_browser_will_render(None, content)
    assert content.stats == "Studied 5 cards"


def answer(*trainers, **changes):
    return {
        "ranking": "all",
        "trainers": [
            {**data._trainer(entry(n, username=name)), "name": shown, "place": n}
            for n, name, shown in trainers
        ],
        "total": 400,
        "wins": {},
        **changes,
    }


def test_the_home_screen_escapes_names_and_colors_the_rows(home, settings, monkeypatch):
    settings["leaderboard.username"] = "Red"
    settings["leaderboard.friends"] = ["Blue"]
    monkeypatch.setattr(home, "_refresh", lambda: None)
    home._state["answer"] = answer(
        (1, "a", "<img src=x>"), (2, "Red", "Red"), (3, "Blue", "Blue"), (4, "b", "b")
    )
    content = SimpleNamespace(stats="Studied 5 cards")
    home.deck_browser_will_render(None, content)
    board = home._board()
    assert content.stats.startswith("Studied 5 cards") and board in content.stats
    assert "<img src=x" not in board and "&lt;img src=x&gt;" in board
    assert re.findall(r"--lb-(\w+)\)", board) == ["1", "me", "friend"]


def test_the_home_screen_draws_no_sprites_when_they_are_off(home, settings):
    settings["gui.show_sprites_across_ankimon"] = False
    home._state["answer"] = answer((1, "a", "a"))
    assert "<img" not in home._board()


@pytest.fixture
def questions(home, monkeypatch):
    """What the board asks the server for. Each one is a function that answers it."""
    started = []

    class FakeQueryOp:
        def __init__(self, parent, op, success):
            self.success = success

        def failure(self, _failed):
            return self

        def without_collection(self):
            return self

        def run_in_background(self):
            started.append(self.success)

    monkeypatch.setitem(
        sys.modules, "aqt.operations", SimpleNamespace(QueryOp=FakeQueryOp)
    )
    return started


def test_the_home_screen_asks_once_and_forgets_a_closed_profile(home, questions):
    home._refresh()
    home._refresh()
    assert len(questions) == 1
    home.forget()
    questions[0](answer((1, "Red", "Red")))
    assert home._state["answer"] is None
    home._refresh()
    questions[1](answer((1, "Red", "Red")))
    assert "Red" in home._board()


def test_the_board_on_the_home_screen_scrolls_through_every_trainer(
    home, settings, questions
):
    everyone = [(n, "Red" if n == 334 else f"user{n}", f"T{n}") for n in range(1, 401)]
    home._state.update(answer=answer(*everyone), username="Red")
    settings["leaderboard.username"] = "Red"

    def send(message):
        return home.on_js_message((False, None), home.MESSAGE + message, None)[1]

    def places(rows):
        """The places on the page, once the gaps make up for all others."""
        found = [int(n) for n in re.findall(r">T(\d+)<", rows)]
        above, below = (int(px) for px in re.findall(r'"height: (\d+)px"><td', rows))
        assert above == (found[0] - 1) * home.ROW_HEIGHT
        assert below == (400 - found[-1]) * home.ROW_HEIGHT
        assert found == list(range(found[0], found[-1] + 1))
        return found

    assert home._first() == 328  # The player's row is the sixth of ten.
    assert 334 in places(home._board())
    for first in (0, 25, 200, 390, 9999):
        found = places(send(f"show:{first}"))
        assert set(range(first + 1, min(first + 50, 400) + 1)) <= set(found)
        assert len(found) <= 130
    send("at:57")
    assert home._first() == 57  # Also when Anki draws the home screen again
    send("go:top")
    assert home._first() == 0
    send("go:me")
    assert home._first() == 328
    send("rows:20")
    assert home._first() == 323
    assert questions == []


def test_the_controls_on_the_home_screen(home, settings, questions, monkeypatch):
    from Ankimon import menu_buttons

    opened = []
    monkeypatch.setattr(
        menu_buttons, "_open_shell", lambda screen, action=None: opened.append(action)
    )

    def click(message):
        assert home.on_js_message((False, None), home.MESSAGE + message, None)[0]

    assert home.on_js_message((False, None), "decks", None) == (False, None)
    home._state.update(answer=answer((1, "Red", "Red")), username="Red")
    asked = len(questions)
    for message in ("board:nonsense", "sort:rank", "rows:9999", "go:x", "at:-1", "x"):
        click(message)
    assert len(questions) == asked
    click("board:week")
    click("sort:level")
    click("rows:20")
    assert home._view() == {"ranking": "week", "sort": "level", "rows": 20}
    # Only the answer to the last question counts.
    questions[0](answer((1, "old", "old")))
    assert "old" not in home._board()
    click("trainer:0")
    click("trainer:7")
    assert [(o["ranking"], o["trainer"]["username"]) for o in opened] == [
        ("all", "Red")
    ]
    monkeypatch.setattr(menu_buttons, "_open_shell", None)
    click("open")
