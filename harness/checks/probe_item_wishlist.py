"""The Item Wishlist: a wished item in the daily shop is announced once a study
day, and a wished review reward is announced while item pop-ups are off."""

import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver


class Shop:
    """Today's stock, standing in for the shop Anki builds."""

    def __init__(self, items=(), tms=()):
        self.items = list(items)
        self.tms = list(tms)

    def get_daily_items(self, today=None):
        return [{"name": name} for name in self.items]

    def get_daily_tms(self, today=None):
        return [{"name": name} for name in self.tms]


def popups(events):
    """Every Item Wishlist pop-up the headless presenter was asked for."""
    return [e for e in events if e.get("dialog") == "item_wishlist"]


def main():
    d = Driver(
        clock_start=datetime(2026, 6, 16, 3, 59),
        first_encounter=False,
        settings_overrides={
            "gui.item_wishlist": ["potion", "linking-cord"],
            "battle.cards_per_round": 1,
        },
    )
    from Ankimon import battle_loop, utils
    from Ankimon.functions import item_wishlist as wishlist

    s = d.services
    db = s.db
    # Anki's scheduler starts the day at 4, so 3:59 still belongs to June 15.
    s.col = SimpleNamespace(
        get_preferences=lambda: SimpleNamespace(
            scheduling=SimpleNamespace(rollover=4)
        )
    )
    d.drain_events()
    checked = "wishlist_shop_checked_day"

    # A fresh install has no item sprites. The check waits for the download
    # rather than reading an empty shop and calling it the day's check.
    shop = Shop(items=["potion"], tms=["firepunch"])
    assert wishlist.item_sprites_installed() is False
    with patch.object(wishlist, "_shop_manager", return_value=shop):
        assert wishlist.notify_shop_wishlist() == []
    assert db.get_user_data(checked) is None

    # The sprites arrive, as a download leaves them: the pictures, and the
    # completion flag the daily check waits for.
    utils.items_path.mkdir(parents=True, exist_ok=True)
    for name in ("potion.png", "super-potion.png"):
        (utils.items_path / name).touch()
    (utils.items_path.parent / "download_complete.flag").touch()
    assert wishlist.item_sprites_installed() is True

    # The pool holds the review rewards, the shop's stock and its TMs.
    pool = wishlist.item_pool()
    assert {"potion", "super-potion", "linking-cord", "firepunch"} <= set(pool)

    with patch.object(wishlist, "_shop_manager", return_value=shop):
        # Fire Punch is in stock but not wished for; Linking Cord is wished for
        # but not in stock.
        assert wishlist.notify_shop_wishlist() == ["potion"]
        assert wishlist.notify_shop_wishlist() == []  # This session asks once.
    shown = popups(d.drain_events())
    assert len(shown) == 1
    assert (shown[0]["title"], shown[0]["items"], shown[0]["shop_button"]) == (
        "Wish comes true!",
        ["potion"],
        True,
    )
    assert "Potion is in today's shop." == shown[0]["message"]
    # Showing the notice is not the day's check: the pop-up's buttons settle it.
    assert db.get_user_data(checked) is None
    assert wishlist._asked_today() is True

    # "Visit shop" settles the day: quiet for today, restart or not.
    assert wishlist.mark_shop_checked_today() is True
    setattr(s, wishlist._ASKED_RECORD, None)  # As a restart would.
    with patch.object(wishlist, "_shop_manager", return_value=shop):
        assert wishlist.notify_shop_wishlist() == []
    assert db.get_user_data(checked) == "2026-06-15"

    # Two minutes later the study day, and with it the shop, has rolled over.
    d.advance_time(minutes=2)
    with patch.object(wishlist, "_shop_manager", return_value=shop):
        assert wishlist.notify_shop_wishlist() == ["potion"]
    assert len(popups(d.drain_events())) == 1
    # The notice waits on the player again; the settled day stays written.
    assert db.get_user_data(checked) == "2026-06-15"
    assert wishlist._asked_today() is True

    # A reward the player wished for is announced while item pop-ups are off.
    d.set_setting("gui.pop_up_dialog_message_on_item", False)

    def forced_reward():
        utils.give_item("potion")
        return "potion"

    before = {i["item_name"]: i["quantity"] for i in db.get_all_items()}
    with patch.object(battle_loop, "random_item", forced_reward):
        battle_loop._state.item_receive_value = 1
        events = d.answer("good")
    assert not [e for e in events if e["type"] == "error"]
    shown = popups(events)
    assert len(shown) == 1
    assert shown[0]["items"] == ["potion"] and shown[0]["shop_button"] is False
    assert "Potion" in shown[0]["message"]
    after = {i["item_name"]: i["quantity"] for i in db.get_all_items()}
    assert after["potion"] == before.get("potion", 0) + 1
    assert sum(after.values()) - sum(before.values()) == 1  # Once, not twice.

    # With item pop-ups back on, the wish adds nothing: the item already pops up.
    d.set_setting("gui.pop_up_dialog_message_on_item", True)
    with patch.object(battle_loop, "random_item", forced_reward):
        battle_loop._state.item_receive_value = 1
        events = d.answer("good")
    assert popups(events) == []
    assert [e for e in events if e["type"] == "ui" and e.get("method") == "display_item"]

    # The reward pool is a copy, and follows a new sprite once caches clear.
    review = utils.get_review_item_pool()
    review.remove("potion")
    assert "potion" in utils.get_review_item_pool()
    (utils.items_path / "revive.png").touch()
    assert "revive" not in utils.get_review_item_pool()
    utils.clear_utils_caches()
    assert "revive" in utils.get_review_item_pool()
    assert "revive" in wishlist.item_pool()

    # The study day has rolled over again while the profile stayed open. A
    # review with pop-ups muted keeps the day's check from running, so the
    # schedule asks again soon rather than go without it.
    import Ankimon.reviewer_notifications as reviewer_notifications

    d.advance_time(days=1)
    with (
        patch.object(wishlist, "_shop_manager", return_value=shop),
        patch.object(wishlist, "_arm") as arm,
        patch.object(wishlist, "_start_rollover_timer") as rollover,
    ):
        with patch.object(reviewer_notifications, "reviewer_popups_muted", return_value=True):
            wishlist._check_shop(wishlist._RETRIES)
        assert arm.call_args.args == (wishlist._RETRY_DELAY, wishlist._RETRIES - 1)
        assert db.get_user_data(checked) == "2026-06-15"  # Still the old check.
        assert not rollover.called

        # Ten minutes later the review is over: the notice goes out, and the
        # schedule waits for the next study day while the player decides.
        wishlist._check_shop(wishlist._RETRIES - 1)
        assert db.get_user_data(checked) == "2026-06-15"
        assert wishlist._asked_today() is True
        assert len(popups(d.drain_events())) == 1
        rollover.assert_called_once_with()
        assert arm.call_count == 1

        # "Remind me later" would leave it like this: the session stays quiet,
        # and with no day marker the next restart asks again.
        wishlist.on_profile_close()
        with patch.object(wishlist, "_shop_manager", return_value=shop):
            assert wishlist.notify_shop_wishlist() == ["potion"]
        assert len(popups(d.drain_events())) == 1

    # Nothing of the profile is left armed when it closes.
    wishlist.on_profile_close()
    print("probe_item_wishlist: OK")


if __name__ == "__main__":
    main()
