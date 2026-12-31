"""The Item Wishlist's own logic, without Anki.

What can be wished for, what the bag offers, how items are named, the shop
check that runs once a study day, and what an edit made in Settings saves.
The module is the genuine one; only the database, the settings, the shop and
the sprite folder are stand-ins.
"""

import importlib
import re
from datetime import timedelta

import pytest


class _Database:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.user_data = {}

    def get_all_items(self):
        return [dict(row) for row in self.rows]

    def get_item(self, name):
        return next((dict(row) for row in self.rows if row["item_name"] == name), None)

    def get_user_data(self, key, default=None):
        return self.user_data.get(key, default)

    def set_user_data(self, key, value):
        self.user_data[key] = value


class _Settings:
    def __init__(self, wishlist=()):
        self.values = {"gui.item_wishlist": list(wishlist), "misc.language": 9}

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


class _Shop:
    """Today's stock, as ``PokemonShopManager`` reports it."""

    def __init__(self, items=(), tms=()):
        self.items = [{"name": name} for name in items]
        self.tms = [{"name": name} for name in tms]

    def get_daily_items(self):
        return self.items

    def get_daily_tms(self):
        return self.tms


@pytest.fixture
def wishlist(monkeypatch, tmp_path):
    """The module over a sprite folder that ``items_path`` points at."""
    module = importlib.import_module("Ankimon.functions.item_wishlist")
    utils = importlib.import_module("Ankimon.utils")
    resources = importlib.import_module("Ankimon.resources")
    services = importlib.import_module("Ankimon.services").services

    sprites = tmp_path / "sprites" / "items"
    monkeypatch.setattr(resources, "items_path", sprites)
    monkeypatch.setattr(utils, "items_path", sprites)
    monkeypatch.setattr(resources, "user_path_sprites", tmp_path / "sprites")
    # A warmed reward cache is an earlier test's leftover: the pool starts cold.
    monkeypatch.setattr(utils, "_random_item_cache", None)
    services.db = _Database()
    services.settings = _Settings()
    module.sprites = sprites  # A test drops sprite files in here to install them.
    yield module
    module.on_profile_close()
    services.reset()


def _install(module, *names):
    """Lay the sprites down. There is no ``download_complete.flag``: Ankimon 1.52-E
    and older kept it elsewhere or wrote none, and their sprites are still in use."""
    module.sprites.mkdir(parents=True)
    for name in names:
        (module.sprites / f"{name}.png").write_bytes(b"")


def test_pool_holds_rewards_shop_items_and_tms(wishlist):
    _install(wishlist, "potion", "moon-stone")
    pool = wishlist.item_pool()
    assert "potion" in pool
    assert "moon-stone" in pool
    assert "linking-cord" in pool  # A bundled sprite: review reward and shop stock.
    assert "firepunch" in pool  # A TM, named by its move.
    assert pool == sorted(set(pool))


def test_pool_before_the_sprites_are_downloaded(wishlist):
    """The default wish, and what the shop sells even then."""
    from Ankimon.pyobj.ankimon_shop import DAILY_LIMITS

    assert {"linking-cord", *DAILY_LIMITS} <= set(wishlist.item_pool())


def test_clean_wishlist_keeps_pool_items_and_what_was_saved(wishlist):
    _install(wishlist, "potion")  # A sprite makes Potion wishable in this run.
    saved = wishlist.clean_wishlist(
        ["potion", "not-an-item", "potion", 7, None, "linking-cord", "gone-item"],
        saved=["gone-item"],
    )
    assert saved == ["potion", "linking-cord", "gone-item"]


def test_clean_wishlist_saves_nothing_for_a_value_that_is_not_a_list(wishlist):
    assert wishlist.clean_wishlist("potion", saved="linking-cord") == []


def test_an_item_is_named_and_drawn_like_the_items_screen_shows_it(wishlist):
    entry = wishlist.describe("linking-cord")
    assert entry["id"] == "linking-cord"
    assert entry["name"] == "Linking Cord"
    assert entry["is_tm"] is False
    assert entry["image_url"].endswith("/linking-cord.png")


def test_a_tm_is_named_by_its_move_and_drawn_in_its_type(wishlist):
    entry = wishlist.describe("firepunch")
    assert entry["name"] == "Fire Punch"
    assert entry["is_tm"] is True
    assert entry["image_url"].endswith("/Bag_TM_fire_SV_Sprite.png")


def test_shop_message_names_up_to_two_items_and_counts_the_rest(wishlist):
    one = wishlist.display_name("potion")
    two = wishlist.display_name("moon-stone")
    assert wishlist.shop_message(["potion"])[0] == f"{one} is in today's shop."
    assert wishlist.shop_message(["potion", "moon-stone"])[0] == f"{one} and {two} are in today's shop."
    many = wishlist.shop_message(["potion", "moon-stone", "linking-cord", "ether"])
    assert many[0] == f"{one} and 3 more are in today's shop."
    assert many[1] == "These will disappear when the shop refreshes."
    assert wishlist.shop_message(["potion"])[1] == "This will disappear when the shop refreshes."


def _wish(module, *items, **bag):
    module.services.settings = _Settings(items)
    module.services.db = _Database([{"item_name": name, "quantity": count} for name, count in bag.items()])


def test_an_item_leaves_the_wishlist_when_the_bag_holds_its_goal(wishlist):
    _wish(wishlist, "potion", "ether", potion=9)
    wishlist.set_goal("potion", 10)

    wishlist.drop_reached_goal("potion")
    assert wishlist.wished_items() == ["potion", "ether"]  # Nine of ten.
    assert wishlist.received_detail("potion") == "It was on your Item Wishlist."

    wishlist.services.db.rows[0]["quantity"] = 10
    wishlist.drop_reached_goal("potion")
    assert wishlist.wished_items() == ["ether"]
    assert wishlist.goals() == {}
    assert "off your Item Wishlist" in wishlist.received_detail("potion")


def test_a_wish_without_a_goal_stays(wishlist):
    _wish(wishlist, "potion", potion=500)
    wishlist.drop_reached_goal("potion")
    assert wishlist.wished_items() == ["potion"]


def test_a_new_wish_does_not_get_the_goal_of_an_old_one(wishlist):
    _wish(wishlist, "potion", "ether")
    wishlist.set_goal("potion", 10)
    wishlist.set_goal("ether", 5)
    wishlist.services.settings.set("gui.item_wishlist", ["ether"])
    wishlist.forget_old_goals()
    wishlist.services.settings.set("gui.item_wishlist", ["ether", "potion"])
    assert wishlist.goals() == {"ether": 5}


@pytest.mark.parametrize("saved", [None, "", [], {"potion": "10"}, {"potion": -1}, {"potion": True}, {"potion": 10**9}])
def test_a_goal_the_game_cannot_use_is_no_goal(wishlist, saved):
    _wish(wishlist, "potion", potion=3)
    wishlist.services.db.set_user_data("item_wishlist_goals", saved)
    assert wishlist.goals() == {}


def test_a_failing_goal_check_never_undoes_the_gift(wishlist):
    _wish(wishlist, "potion", potion=10)
    wishlist.set_goal("potion", 10)
    del wishlist.services.db.rows  # The save cannot say how many there are.
    wishlist.drop_reached_goal("potion")
    assert wishlist.wished_items() == ["potion"]


def test_failed_wishlist_removal_keeps_goal_and_skips_event(wishlist):
    from Ankimon.events import events

    _wish(wishlist, "potion", potion=10)
    wishlist.set_goal("potion", 10)
    wishlist.services.settings.set = lambda key, value: False

    events.enable()
    try:
        events.drain()
        wishlist.drop_reached_goal("potion")
        emitted = events.drain()
    finally:
        events.disable()

    assert wishlist.wished_items() == ["potion"]
    assert wishlist.goals() == {"potion": 10}
    assert [e for e in emitted if e.get("type") == "wishlist_goal"] == []


def test_received_message_names_the_item(wishlist):
    message = wishlist.received_message("linking-cord")
    assert re.fullmatch(
        r"(Congratulations|Your hard work paid off|Keep going), "
        r"you received a (cool|great) Linking Cord!",
        message,
    )


def _popups(events):
    """Every Item Wishlist pop-up the events asked for."""
    return [e for e in events if e.get("dialog") == "item_wishlist"]


def test_shop_check_names_the_wished_items_in_the_shop_once_a_study_day(wishlist, monkeypatch):
    from Ankimon.events import events

    events.enable()
    try:
        _install(wishlist, "potion")
        today, tomorrow = "2026-06-16", "2026-06-17"
        monkeypatch.setattr(wishlist, "study_day_key", lambda: today)
        from Ankimon.services import services

        services.settings.values["gui.item_wishlist"] = ["ether", "potion", "firepunch"]
        shop = _Shop(items=["potion", "master-ball"], tms=["firepunch", "thunderbolt"])

        # Ether is wished for but not in stock; the Master Ball is in stock but not wished for.
        assert wishlist.notify_shop_wishlist(shop) == ["potion", "firepunch"]
        popup = _popups(events.drain())
        assert len(popup) == 1
        assert popup[0]["title"] == "Wish comes true!"
        assert popup[0]["message"] == "Potion and Fire Punch are in today's shop."
        assert popup[0]["items"] == ["potion", "firepunch"]
        assert popup[0]["shop_button"] is True
        # Showing the notice is not the day's check: the pop-up's buttons settle it.
        assert services.db.user_data == {}
        assert wishlist._asked_today() is True

        # The same session stays quiet while the notice waits on the player.
        assert wishlist.notify_shop_wishlist(shop) == []
        assert _popups(events.drain()) == []

        # "Visit shop" settles the day: quiet for today, restart or not.
        assert wishlist.mark_shop_checked_today() is True
        setattr(services, wishlist._ASKED_RECORD, None)  # As a restart would.
        assert wishlist.notify_shop_wishlist(shop) == []
        assert services.db.user_data == {"wishlist_shop_checked_day": today}

        # The next study day rolls the shop, so it is checked again.
        monkeypatch.setattr(wishlist, "study_day_key", lambda: tomorrow)
        assert wishlist.notify_shop_wishlist(shop) == ["potion", "firepunch"]
        assert len(_popups(events.drain())) == 1
    finally:
        events.disable()


def test_what_the_shop_has_every_day_can_be_wished_for_but_is_no_news(wishlist, monkeypatch):
    from Ankimon.pyobj import ankimon_shop

    _install(wishlist, "antidote", "potion")
    monkeypatch.setattr(ankimon_shop, "_DAILY_ITEMS_POOL", None)
    services = wishlist.services
    services.settings.set("gui.item_wishlist", ["antidote", "potion"])
    today = wishlist.study_day_key()
    services.db.set_user_data("todays_shop", {"date": today, "items": [{"name": "potion"}]})
    shop = ankimon_shop.PokemonShopManager(None, services.settings, None, None)

    # The random stock leaves it out, but a review can still give the player one.
    assert "antidote" not in {item["name"] for item in ankimon_shop.get_daily_items_pool()}
    assert "antidote" in wishlist.item_pool()
    assert shop.stock_left(today)["antidote"] > 0
    assert wishlist.notify_shop_wishlist(shop) == ["potion"]


def test_shop_check_waits_for_the_sprites_and_does_not_count_as_the_days_check(wishlist, monkeypatch):
    from Ankimon.events import events

    events.enable()
    try:
        monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
        from Ankimon.services import services

        services.settings.values["gui.item_wishlist"] = ["potion"]
        shop = _Shop(items=["potion"])

        # A fresh install has no sprites, so the shop has nothing to read yet.
        assert wishlist.item_sprites_installed() is False
        assert wishlist.notify_shop_wishlist(shop) == []
        assert services.db.user_data == {}

        # The download finishes: the same day's shop is read after all.
        _install(wishlist, "potion")
        assert wishlist.notify_shop_wishlist(shop) == ["potion"]
        assert _popups(events.drain())
    finally:
        events.disable()


def test_a_finished_download_starts_the_days_check_over(wishlist, monkeypatch):
    """A cancelled extraction leaves some pictures behind, and with them a smaller
    shop. A check that found nothing there must not count for the whole one."""
    from Ankimon import background_ops

    _install(wishlist, "ether")
    monkeypatch.setattr(background_ops, "call_when_anki_idle", lambda check, _name: check())
    stock = _Shop(items=["ether"])
    monkeypatch.setattr(wishlist, "_shop_manager", lambda: stock)
    wishlist.services.settings.set("gui.item_wishlist", ["potion"])
    asked = []
    monkeypatch.setattr(
        wishlist.services, "ui",
        type("Ui", (), {"show_wishlist_popup": lambda self, message, **_: asked.append(message) or True})(),
    )

    wishlist._check_shop()
    assert wishlist._checked_today() and not asked
    stock.items = [{"name": "potion"}]
    wishlist.on_sprites_installed()
    assert asked == ["Potion is in today's shop."]
    # Also after a notice about the smaller shop.
    wishlist.on_sprites_installed()
    assert len(asked) == 2


def test_the_shop_does_not_announce_what_the_player_can_only_have_once(wishlist):
    """The shop refuses to sell a second one."""
    _install(wishlist, "potion")
    _wish(wishlist, "firepunch", "rotom-catalog", "potion", potion=3)
    shop = _Shop(items=["rotom-catalog", "potion"], tms=["firepunch"])
    assert wishlist.shop_stock(shop) == {"rotom-catalog", "potion", "firepunch"}

    for name in ("rotom-catalog", "firepunch"):
        wishlist.services.db.rows.append({"item_name": name, "quantity": 1})
    assert wishlist.notify_shop_wishlist(shop) == ["potion"]


def test_an_undelivered_notice_is_not_the_days_check(wishlist, monkeypatch):
    """A presenter that cannot open the window — the page has not loaded —
    leaves the check retryable instead of spending the day on a notice nobody
    saw. A delivered notice waits on the player, not on the day marker."""
    from types import SimpleNamespace

    from Ankimon.events import events
    from Ankimon.services import services

    _install(wishlist, "potion")
    monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
    services.settings.values["gui.item_wishlist"] = ["potion"]

    def pending(message, **_):
        return False  # The notice waits on the window; it is not out yet.

    services.ui = SimpleNamespace(show_wishlist_popup=pending)
    events.enable()
    try:
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == ["potion"]
        assert services.db.user_data == {}
        assert wishlist._asked_today() is False

        # The window opens: the notice is out, and this session asks no more.
        services.ui = SimpleNamespace(show_wishlist_popup=lambda *a, **k: True)
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == ["potion"]
        assert services.db.user_data == {}
        assert wishlist._asked_today() is True
    finally:
        events.drain()  # Leave nothing for the next test's buffer.
        events.disable()


def test_a_notice_that_opens_late_is_not_shown_again(wishlist, schedule, monkeypatch):
    """The first notice of a session opens once its page has loaded, after the check
    is over. The retry ten minutes later must not show it a second time."""
    from types import SimpleNamespace

    from Ankimon.services import services

    _install(wishlist, "potion")
    monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
    monkeypatch.setattr(wishlist, "_shop_manager", lambda: _Shop(items=["potion"]))
    services.settings.values["gui.item_wishlist"] = ["potion"]
    shown = []
    services.ui = SimpleNamespace(show_wishlist_popup=lambda message, **_: shown.append(message))

    wishlist._check_shop(wishlist._RETRIES)
    wishlist.mark_shop_asked_today()  # The window opens.
    wishlist._check_shop(wishlist._RETRIES - 1)

    assert len(shown) == 1
    assert schedule[-1] == ("next day",)


def test_remind_me_later_asks_again_on_the_next_restart(wishlist, monkeypatch):
    """"Remind me later" writes nothing: the session stays quiet, and the day
    marker unset means the next restart asks again."""
    from types import SimpleNamespace

    from Ankimon.events import events
    from Ankimon.services import services

    _install(wishlist, "potion")
    monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
    services.settings.values["gui.item_wishlist"] = ["potion"]

    def deliver(message, **_):
        events.emit("dialog", dialog="item_wishlist", title="Wish comes true!", message=message)
        return True  # The window opened.

    services.ui = SimpleNamespace(show_wishlist_popup=deliver)
    events.enable()
    try:
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == ["potion"]
        assert len(_popups(events.drain())) == 1  # The notice is out.
        # "Remind me later" is the pop-up's own close button: it touches nothing.
        assert services.db.user_data == {}

        # For the rest of this session the notice does not come back.
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == []
        assert _popups(events.drain()) == []

        # A restart forgets the session, and the unset marker asks again.
        wishlist.on_profile_close()
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == ["potion"]
        assert len(_popups(events.drain())) == 1
    finally:
        events.drain()
        events.disable()


def test_a_day_marked_without_the_session_record_stays_quiet(wishlist, monkeypatch):
    """"Visit shop" writes the marker: quiet even for a session that never
    asked, and on the next restart too."""
    from types import SimpleNamespace

    from Ankimon.events import events
    from Ankimon.services import services

    _install(wishlist, "potion")
    monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
    services.settings.values["gui.item_wishlist"] = ["potion"]
    services.ui = SimpleNamespace(show_wishlist_popup=lambda *a, **k: True)
    events.enable()
    try:
        assert wishlist.mark_shop_checked_today() is True
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == []
        assert _popups(events.drain()) == []
        assert wishlist._asked_today() is False
    finally:
        events.drain()
        events.disable()


def test_shop_check_is_quiet_during_a_review(wishlist, monkeypatch):
    from Ankimon.events import events
    import Ankimon.reviewer_notifications as reviewer_notifications

    monkeypatch.setattr(reviewer_notifications, "reviewing", lambda: True)
    events.enable()
    try:
        _install(wishlist, "potion")
        monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
        from Ankimon.services import services

        services.settings.values["gui.item_wishlist"] = ["potion"]

        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == []
        assert _popups(events.drain()) == []
        # Not this day's check: the end of the review asks again.
        assert services.db.user_data == {}
    finally:
        events.disable()


def test_shop_check_with_nothing_wished_still_counts_as_the_days_check(wishlist, monkeypatch):
    from Ankimon.events import events

    monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
    _install(wishlist, "potion")
    events.enable()
    try:
        assert wishlist.notify_shop_wishlist(_Shop(items=["potion"])) == []
        assert _popups(events.drain()) == []
    finally:
        events.disable()
    from Ankimon.services import services

    assert services.db.user_data == {"wishlist_shop_checked_day": "2026-06-16"}


def test_shop_check_outside_anki_has_no_shop_to_read(wishlist, monkeypatch):
    monkeypatch.setattr(wishlist, "_shop_manager", lambda: None)
    assert wishlist.notify_shop_wishlist() == []


# --- The schedule -------------------------------------------------------------


@pytest.fixture
def schedule(wishlist, monkeypatch):
    """Where the schedule would arm a Qt timer, it records its decision."""
    calls = []
    monkeypatch.setattr(
        wishlist, "_arm", lambda delay, retries: calls.append(("arm", delay, retries))
    )
    monkeypatch.setattr(
        wishlist, "_start_rollover_timer", lambda: calls.append(("next day",))
    )
    return calls


def test_a_check_that_could_not_run_is_tried_again_soon(wishlist, schedule, monkeypatch):
    monkeypatch.setattr(wishlist, "notify_shop_wishlist", lambda shop_manager=None: [])
    monkeypatch.setattr(wishlist, "_checked_today", lambda: False)

    wishlist._check_shop(wishlist._RETRIES)
    assert schedule == [("arm", timedelta(minutes=10), wishlist._RETRIES - 1)]


def test_a_finished_check_waits_for_the_next_study_day(wishlist, schedule, monkeypatch):
    monkeypatch.setattr(wishlist, "notify_shop_wishlist", lambda shop_manager=None: ["potion"])
    monkeypatch.setattr(wishlist, "_checked_today", lambda: True)

    wishlist._check_shop(wishlist._RETRIES)
    assert schedule == [("next day",)]


def test_a_notice_waiting_on_the_player_waits_for_the_next_study_day(
    wishlist, schedule, monkeypatch
):
    """A delivered notice must not come back ten minutes later, whatever the
    player decides; the day marker is the pop-up's buttons' to write."""
    monkeypatch.setattr(wishlist, "notify_shop_wishlist", lambda shop_manager=None: ["potion"])
    monkeypatch.setattr(wishlist, "_checked_today", lambda: False)
    monkeypatch.setattr(wishlist, "_asked_today", lambda: True)

    wishlist._check_shop(wishlist._RETRIES)
    assert schedule == [("next day",)]


def test_asking_again_gives_up_after_an_hour_and_resumes_tomorrow(
    wishlist, schedule, monkeypatch
):
    monkeypatch.setattr(wishlist, "notify_shop_wishlist", lambda shop_manager=None: [])
    monkeypatch.setattr(wishlist, "_checked_today", lambda: False)

    wishlist._check_shop(1)
    wishlist._check_shop(0)
    assert schedule == [("arm", timedelta(minutes=10), 0), ("next day",)]


def test_shop_news_waits_for_the_end_of_the_review(wishlist, schedule, monkeypatch):
    """A pop-up over a card takes the keyboard, and Space would open the shop."""
    import Ankimon.background_ops as background_ops
    import Ankimon.reviewer_notifications as reviewer_notifications
    from Ankimon.events import events

    _install(wishlist, "potion")
    monkeypatch.setattr(wishlist, "study_day_key", lambda: "2026-06-16")
    monkeypatch.setattr(wishlist, "_shop_manager", lambda: _Shop(items=["potion"]))
    from Ankimon.services import services

    services.settings.values["gui.item_wishlist"] = ["potion"]
    review = {"on": True}
    monkeypatch.setattr(reviewer_notifications, "reviewing", lambda: review["on"])
    monkeypatch.setattr(
        background_ops, "call_when_anki_idle", lambda callback, reason: callback()
    )
    events.enable()
    try:
        wishlist._check_shop()
        assert services.db.user_data == {}
        assert _popups(events.drain()) == []
        assert schedule == [("next day",)]

        # From one card, or one other screen, to the next: nothing ended.
        wishlist.on_review_end("review", "review")
        wishlist.on_review_end("overview", "deckBrowser")
        # Switching profile in a review closes the profile first.
        wishlist.on_review_end("profileManager", "review")
        assert len(schedule) == 1

        # The review is over.
        review["on"] = False
        schedule.clear()
        wishlist.on_review_end("overview", "review")
        # The notice is out and waits on the player; the day marker is theirs
        # to write, with "Visit shop".
        assert services.db.user_data == {}
        assert wishlist._asked_today() is True
        shown = _popups(events.drain())
        assert [p["message"] for p in shown] == ["Potion is in today's shop."]
        assert schedule == [("next day",)]
    finally:
        events.disable()


def test_the_timer_runs_the_next_check_and_stops_with_the_profile(
    wishlist, monkeypatch, request
):
    """The real timer, where there is Qt to make one. Its timeout is set off by
    hand, as Qt's event loop would."""
    QtCore = pytest.importorskip("PyQt6.QtCore")
    if request.config.pluginmanager.hasplugin("pytest-qt"):
        request.getfixturevalue("qapp")  # A timer needs a Qt application.
    from Ankimon.services import services

    ran = []
    failing = {"now": True}

    def check(shop_manager=None):
        if failing["now"]:
            raise RuntimeError("the save is closed")
        ran.append("check")

    monkeypatch.setattr(wishlist, "notify_shop_wishlist", check)
    monkeypatch.setattr(wishlist, "_checked_today", lambda: False)

    def fires(timer):
        timer.stop()  # As Qt does for a single-shot timer before it emits.
        timer.timeout.emit()

    wishlist._arm(timedelta(hours=1), wishlist._RETRIES)
    first = getattr(services, wishlist._TIMER_RECORD)
    assert isinstance(first, QtCore.QTimer) and first.isActive()

    # A failing check is logged, not let into Qt's event loop, and the next one
    # is still armed: with one try fewer, as the day is not checked yet.
    fires(first)
    second = getattr(services, wishlist._TIMER_RECORD)
    assert isinstance(second, QtCore.QTimer) and second is not first and second.isActive()
    assert ran == []

    failing["now"] = False
    fires(second)
    third = getattr(services, wishlist._TIMER_RECORD)
    assert ran == ["check"] and third is not second and third.isActive()

    wishlist.on_profile_close()
    assert getattr(services, wishlist._TIMER_RECORD) is None
    assert not third.isActive()


# --- Settings -----------------------------------------------------------------

_SRC = importlib.import_module("Ankimon.resources").addon_dir


def _labels(settings):
    return [s for s in settings if isinstance(s, str)]


def _page(schema, group_label, page_label):
    for group in schema.GROUPS:
        if group["label"] != group_label:
            continue
        for page in group.get("subgroups", []):
            if page["label"] == page_label:
                return _labels(page["settings"])
    raise AssertionError(f"no page {page_label!r} in {group_label!r}")


@pytest.mark.parametrize(
    "key, name, default",
    [
        ("gui.item_wishlist", "Item Wishlist", ["linking-cord"]),
        (
            "gui.pop_up_dialog_message_wishlist_override",
            "Pop-Up on Wishlist Item Receive",
            True,
        ),
    ],
)
def test_setting_is_registered_in_every_settings_surface(key, name, default):
    """Both windows list settings by display name, and existing players get
    the key from the defaults, so a missing entry ships the setting invisible."""
    import json

    lang = _SRC / "lang"
    names = json.loads((lang / "setting_name.json").read_text(encoding="utf-8"))
    descriptions = json.loads(
        (lang / "setting_description.json").read_text(encoding="utf-8")
    )
    assert names.get(key) == name
    assert key in descriptions

    config = json.loads((_SRC / "config.json").read_text(encoding="utf-8"))
    defaults = importlib.import_module("Ankimon.pyobj.settings").DEFAULT_CONFIG
    assert config[key] == default
    assert defaults[key] == default

    schema = importlib.import_module("Ankimon.ankimon_items_web.settings_schema")
    web = [
        label
        for group in schema.GROUPS
        for page in [group, *group.get("subgroups", [])]
        for label in _labels(page.get("settings", []))
    ]
    assert name in web, "%r is missing from the Settings screen" % name

    legacy = (_SRC / "pyobj" / "settings_window.py").read_text(encoding="utf-8")
    assert '"%s"' % name in legacy, "%r is missing from the desktop window" % name


def test_item_wishlist_sits_with_the_other_rewards():
    schema = importlib.import_module("Ankimon.ankimon_items_web.settings_schema")
    page = _page(schema, "Training", "XP and rewards")

    # A reward of its own kind, under its own heading, after XP and Cash.
    assert page.index("Cash Reward Per Interval") < page.index("Item Wishlist")
    assert page.index("Cards Per Cash Reward") < page.index("Item Wishlist")
    assert page[-1] == "Item Wishlist"


def test_wishlist_alert_sits_with_the_other_alerts():
    schema = importlib.import_module("Ankimon.ankimon_items_web.settings_schema")
    page = _page(schema, "HUD & reviewer", "Messages")

    assert page.index("Pop-Up on Item Receive") + 1 == page.index(
        "Pop-Up on Wishlist Item Receive"
    )


def test_settings_page_offers_every_item_and_then_a_search():
    """The picker opens on the whole wishlist pool, and searches beyond it."""
    web = _SRC / "ankimon_items_web"
    script = (web / "settings.js").read_text(encoding="utf-8")
    shell = (web / "shop_obj.py").read_text(encoding="utf-8")

    assert "'gui.item_wishlist'" in script
    for call in ("getWishlistItems", "searchWishlistItems"):
        assert call in script, "the picker does not ask for %s" % call
        assert "def %s(" % call in shell, "the shell does not answer %s" % call
    assert "Every item you can wish for" in script
    # The wording the player reads and searches with.
    assert "'gui.item_wishlist': 'Item wishlist'" in script
    assert "'gui.pop_up_dialog_message_wishlist_override': 'Wishlist item alert'" in script


# --- The shop's stock follows the sprites -------------------------------------


def test_shop_pool_rebuilds_when_a_download_lands_during_its_first_build(monkeypatch, tmp_path):
    shop = importlib.import_module("Ankimon.pyobj.ankimon_shop")
    monkeypatch.setattr(shop, "_DAILY_ITEMS_POOL", None)
    monkeypatch.setattr(shop, "items_path", tmp_path)
    stock = []
    builds = []

    def daily_item_list():
        builds.append(1)
        if len(builds) == 1:
            # The first read finds no sprites and opens the download
            # agreement, which finishes before the read returns.
            shop.invalidate_daily_items_pool()
            return []
        return [{"name": "potion"}]

    monkeypatch.setattr(shop, "daily_item_list", daily_item_list)
    assert shop.get_daily_items_pool() == [{"name": "potion"}]
    assert len(builds) == 2
    # Built once: the next call reads the cache.
    assert shop.get_daily_items_pool() == [{"name": "potion"}]
    assert len(builds) == 2


def test_a_failed_download_is_offered_once(monkeypatch, tmp_path):
    """The caches are cleared after a failure too, but there is nothing to build from."""
    shop = importlib.import_module("Ankimon.pyobj.ankimon_shop")
    offers = []

    def daily_item_list():
        offers.append(1)
        shop.invalidate_daily_items_pool()
        return []

    monkeypatch.setattr(shop, "_DAILY_ITEMS_POOL", None)
    monkeypatch.setattr(shop, "items_path", tmp_path / "missing")
    monkeypatch.setattr(shop, "daily_item_list", daily_item_list)
    assert shop.get_daily_items_pool() == shop.get_daily_items_pool() == []
    assert len(offers) == 1


def test_clearing_the_item_caches_also_drops_the_shops_stock(monkeypatch):
    shop = importlib.import_module("Ankimon.pyobj.ankimon_shop")
    utils = importlib.import_module("Ankimon.utils")

    monkeypatch.setattr(shop, "_DAILY_ITEMS_POOL", [{"name": "potion"}])
    utils.clear_utils_caches()
    assert shop._DAILY_ITEMS_POOL is None
    assert utils._random_item_cache is None
