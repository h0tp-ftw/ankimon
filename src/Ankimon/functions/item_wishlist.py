"""The Item Wishlist: tell the player when a wished item is in the shop.

The shop's stock rolls on the study day, so the shop is checked once per
study day: when a profile opens, and again just after each new study day
starts for as long as the profile stays open. The news never interrupts a
review: it waits until the review ends. The last day it ran is kept in the
save, so reopening Anki on the same day stays quiet. A check that something
kept from running, such as a failing save, is tried again later that day.

A wished item can also arrive as a review reward. battle_loop asks
:func:`received_message` for that pop-up.

A wish can have a goal: how many the player wants in the bag. The item leaves
the wishlist when it is reached (:func:`drop_reached_goal`).

Everything here runs without Anki. The shop itself only exists inside Anki
(``singletons.shop_manager``); :func:`notify_shop_wishlist` takes it as an
argument so the headless harness can pass its own.
"""

import random
from datetime import datetime, timedelta
from pathlib import Path

from ..events import events
from ..services import services
from .item_usage import ONE_TIME_ITEMS
from ..study_day import study_day_key, study_day_start

SETTING_KEY = "gui.item_wishlist"
POPUP_TITLE = "Wish comes true!"
# user_data key: the study day the shop was last checked for wished items.
_CHECKED_DAY_KEY = "wishlist_shop_checked_day"
# user_data key: {item: how many of it the player wants in the bag}.
_GOALS_KEY = "item_wishlist_goals"
MAX_GOAL = 999
# services attribute that holds the rollover timer. The registry outlives an
# add-on reload, so the next load can find and stop the timer it left behind.
_TIMER_RECORD = "_item_wishlist_rollover_timer"
# services attribute: the study day whose shop notice this session already
# showed and that still waits on the player's choice ("Visit shop" settles the
# day; "Remind me later" leaves it for the next restart). Session-only.
_ASKED_RECORD = "_item_wishlist_asked_day"

_RECEIVED_GREETINGS = ("Congratulations", "Your hard work paid off", "Keep going")
_RECEIVED_QUALITIES = ("cool", "great")
# How soon, and how many times, to try a day's check again when something kept
# it from running.
_RETRY_DELAY = timedelta(minutes=10)
_RETRIES = 6


def wished_items() -> list[str]:
    """The Item Wishlist's item identifiers, in the order they were added."""
    settings = services.settings
    wishlist = settings.get(SETTING_KEY, []) if settings is not None else []
    if not isinstance(wishlist, (list, tuple)):
        return []
    return [item for item in wishlist if isinstance(item, str) and item]


def is_wished(item_id) -> bool:
    return isinstance(item_id, str) and item_id in wished_items()


def goals() -> dict[str, int]:
    """The goals of the wished items that have one."""
    saved = services.db.get_user_data(_GOALS_KEY) if services.db is not None else None
    if not isinstance(saved, dict):
        return {}
    return {
        item: saved[item]
        for item in wished_items()
        if type(saved.get(item)) is int and 0 < saved[item] <= MAX_GOAL
    }


def set_goal(item_id: str, goal: int) -> None:
    """Save the goal of a wished item. 0 removes it."""
    current = goals()
    current.pop(item_id, None)
    if goal:
        current[item_id] = goal
    services.db.set_user_data(_GOALS_KEY, current)


def forget_old_goals() -> None:
    """Drop the goals of items that left the wishlist, so that a new wish for
    one starts without a goal."""
    if services.db is None:
        return
    saved = services.db.get_user_data(_GOALS_KEY)
    if isinstance(saved, dict) and saved != goals():
        services.db.set_user_data(_GOALS_KEY, goals())


def owned_count(item_id: str) -> int:
    """How many of an item are in the bag, as the Items screen counts them."""
    row = services.db.get_item(item_id) if services.db is not None else None
    return int((row or {}).get("quantity") or 0)


def drop_reached_goal(item_id: str) -> None:
    """Take an item off the wishlist once the bag holds its goal.

    ``give_item`` calls this after every item. The player already has the item,
    so a failure here is logged and never undoes the gift.
    """
    try:
        goal = goals().get(item_id)
        if goal is None or owned_count(item_id) < goal:
            return
        removed = services.settings.set(
            SETTING_KEY, [item for item in wished_items() if item != item_id]
        )
        if removed is False:
            _log_error(
                f"Could not remove {item_id} from the Item Wishlist after reaching goal {goal}."
            )
            return
        forget_old_goals()
        events.emit("wishlist_goal", item=item_id, goal=goal)
    except Exception as exc:
        _log_error(f"Could not check the Item Wishlist goal of {item_id}: {exc}")


def item_sprites_installed() -> bool:
    """True once the item sprites have been downloaded.

    Checked before the shop's stock is read. On a fresh install the first read
    opens the sprite-download agreement, and a shop with nothing in it must
    not count as the day's check.
    """
    try:
        from ..resources import items_path

        return items_path.is_dir() and any(
            path.suffix == ".png" for path in items_path.iterdir()
        )
    except OSError:
        return False


def item_pool() -> list[str]:
    """Every item a player can wish for: review rewards, the shop's stock and
    its TMs.

    Bundled sprites come in through the review rewards, so the default wish
    stays saveable on a fresh install that has not downloaded its sprites yet.
    """
    from ..pyobj.ankimon_shop import DAILY_LIMITS, get_daily_items_pool, tm_move_names
    from ..utils import get_review_item_pool

    names = {*get_review_item_pool(), *DAILY_LIMITS}
    if item_sprites_installed():
        names.update(item["name"] for item in get_daily_items_pool())
    names.update(tm_move_names())
    return sorted(names)


def clean_wishlist(incoming, saved=()) -> list[str]:
    """The wishlist to store for an edit made in Settings.

    Keeps only items the wishlist can hold, and ones that were already saved,
    so a stale wish is not dropped by an unrelated save. Each item appears
    once, in the order chosen. Anything that is not a list saves as empty.
    """
    allowed = set(item_pool()) | {
        item for item in (saved if isinstance(saved, list) else []) if isinstance(item, str)
    }
    return list(
        dict.fromkeys(
            item
            for item in (incoming if isinstance(incoming, list) else [])
            if isinstance(item, str) and item in allowed
        )
    )


def _file_url(path) -> str:
    try:
        return Path(path).resolve().as_uri()
    except (OSError, ValueError):
        return ""


def display_name(item_id: str) -> str:
    """What the Items screen calls an item. A TM is named by its move."""
    from ..localized_text import item_name as localized_item_name
    from ..move_names import format_move_name
    from ..pyobj.ankimon_shop import tm_move_names

    if item_id in tm_move_names():
        return format_move_name(item_id)
    return localized_item_name(item_id, item_id.replace("-", " ").title())


def describe(item_id: str) -> dict:
    """An item the way the Items screen shows it.

    ``id`` is the identifier the wishlist saves. A TM is drawn with the sprite
    of its move's type. ``image_url`` is empty when the picture has no file
    address.
    """
    from ..functions.pokedex_functions import find_details_move
    from ..pyobj.ankimon_shop import tm_move_names
    from ..utils import get_item_sprite_path

    if item_id in tm_move_names():
        move_type = (find_details_move(item_id) or {}).get("type") or "Normal"
        picture = get_item_sprite_path(f"Bag_TM_{move_type.lower()}_SV_Sprite")
        is_tm = True
    else:
        picture = get_item_sprite_path(item_id)
        is_tm = False
    return {
        "id": item_id,
        "name": display_name(item_id),
        "is_tm": is_tm,
        "image_url": _file_url(picture),
    }


def shop_stock(shop_manager) -> set[str]:
    """What is news in today's shop: its items and its TMs.

    What the shop has every day (``DAILY_LIMITS``) is left out. It would be news
    every single day, and it doesn't disappear when the shop refreshes. So is a TM
    or a one-time item that the player owns, as the shop doesn't sell a second one.
    """

    def names(stock):
        return {
            item["name"]
            for item in stock or []
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }

    items, tms = names(shop_manager.get_daily_items()), names(shop_manager.get_daily_tms())
    only_once = tms | (items & ONE_TIME_ITEMS)
    return (items | tms) - {name for name in only_once if owned_count(name)}


def shop_message(found: list[str]) -> tuple[str, str]:
    """The pop-up's sentence and detail for wished items in today's shop."""
    names = [display_name(item) for item in found]
    if len(names) > 2:
        listed = f"{names[0]} and {len(names) - 1} more"
        verb = "are"
    elif len(names) == 2:
        listed = f"{names[0]} and {names[1]}"
        verb = "are"
    else:
        listed = names[0]
        verb = "is"
    these = "This" if len(names) == 1 else "These"
    return (
        f"{listed} {verb} in today's shop.",
        f"{these} will disappear when the shop refreshes.",
    )


def received_message(item_id: str) -> str:
    """The pop-up's sentence for a wished item that a review gave the player."""
    greeting = random.choice(_RECEIVED_GREETINGS)
    quality = random.choice(_RECEIVED_QUALITIES)
    return f"{greeting}, you received a {quality} {display_name(item_id)}!"


def received_detail(item_id: str) -> str:
    """The pop-up's second line. The gift may have been the last one wished for."""
    if is_wished(item_id):
        return "It was on your Item Wishlist."
    return "You reached your goal, so it's off your Item Wishlist."


def _shop_manager():
    """The shop, or None outside Anki, as in the headless harness."""
    try:
        from ..singletons import shop_manager
    except ImportError:
        return None
    return shop_manager


def _log_error(message: str) -> None:
    if services.logger is not None:
        services.logger.log("error", message)


def _asked_today() -> bool:
    """Whether this session already showed today's notice. False when the save
    cannot say."""
    return getattr(services, _ASKED_RECORD, None) == study_day_key()


def mark_shop_asked_today() -> None:
    """Remember that this session has shown today's notice.

    The pop-up calls this when it opens. Its page is still loading when the first
    notice of a session arrives, so :func:`notify_shop_wishlist` cannot tell that it
    was shown, and would show it again ten minutes later.
    """
    setattr(services, _ASKED_RECORD, study_day_key())


def mark_shop_checked_today() -> bool:
    """Settle today's shop notice: write the day marker so it stays quiet for
    today, even after a restart. The pop-up's "Visit shop" calls this."""
    db = services.db
    if db is None:
        return False
    try:
        db.set_user_data(_CHECKED_DAY_KEY, study_day_key())
    except Exception as exc:
        _log_error(f"Could not settle the Item Wishlist shop notice: {exc}")
        return False
    return True


def notify_shop_wishlist(shop_manager=None) -> list[str]:
    """Pop up when a wished item is in today's shop, once per study day.

    Returns the wished items that were found. Showing the notice does not by
    itself settle the day: "Visit shop" on the pop-up marks
    ``wishlist_shop_checked_day``, while "Remind me later" leaves it unset, so
    the next restart asks again. Until the player chooses (or dismisses), a
    session that has shown the notice does not show it twice; a check that
    could not run, that failed, or whose notice never opened is retried by
    :func:`_check_shop`. During a review nothing is checked:
    :func:`on_review_end` brings the check back.
    """
    db = services.db
    if db is None or services.settings is None:
        return []
    from ..reviewer_notifications import reviewing

    if reviewing():
        return []
    try:
        today = study_day_key()
        if db.get_user_data(_CHECKED_DAY_KEY) == today:
            return []
        if _asked_today():
            return []
        shop = shop_manager or _shop_manager()
        if shop is None or not item_sprites_installed():
            # There is no shop to read yet, so this doesn't count as a check.
            return []
        stock = shop_stock(shop)
        found = [item for item in wished_items() if item in stock]
        delivered = True
        if found:
            message, detail = shop_message(found)
            delivered = bool(
                services.ui.show_wishlist_popup(
                    message, detail=detail, items=found, shop_button=True
                )
            )
        if delivered and found:
            # The notice is in the player's hands now. Not the day's check:
            # "Visit shop" settles it, "Remind me later" defers it, and a
            # restart asks again either way until then.
            mark_shop_asked_today()
        elif delivered:
            db.set_user_data(_CHECKED_DAY_KEY, today)
    except Exception as exc:
        _log_error(f"Could not check the Item Wishlist against the shop: {exc}")
        return []
    events.emit("wishlist_shop", items=found)
    return found


def _stop_rollover_timer() -> None:
    timer = getattr(services, _TIMER_RECORD, None)
    setattr(services, _TIMER_RECORD, None)
    if timer is None:
        return
    try:
        timer.stop()
        timer.deleteLater()
    except RuntimeError:
        pass  # Qt already deleted its C++ object.


def _checked_today() -> bool:
    """Whether the day's check has run. False when the save cannot say."""
    db = services.db
    if db is None:
        return False
    try:
        return db.get_user_data(_CHECKED_DAY_KEY) == study_day_key()
    except Exception:
        return False


def _arm(delay: timedelta, retries_left: int) -> None:
    """Run :func:`_check_shop` after ``delay``, with ``retries_left`` tries
    still to spare."""
    try:
        from PyQt6.QtCore import QTimer
    except ImportError:
        return  # There is nowhere to wait outside Anki.

    _stop_rollover_timer()
    timer = QTimer()
    timer.setSingleShot(True)

    def _fire():
        setattr(services, _TIMER_RECORD, None)
        # Nothing may escape into Qt's event loop, least of all before the
        # next check is armed.
        try:
            _check_shop(retries_left)
        except Exception as exc:
            _log_error(f"Item Wishlist daily check failed: {exc}")

    timer.timeout.connect(_fire)
    timer.start(int(max(0.0, delay.total_seconds()) * 1000))
    setattr(services, _TIMER_RECORD, timer)


def _start_rollover_timer() -> None:
    """Check the shop again a minute after the next study day starts."""
    _arm(study_day_start() + timedelta(days=1, minutes=1) - datetime.now(), _RETRIES)


def _check_shop(retries_left: int = _RETRIES) -> None:
    """Today's check, and when to make the next one.

    Sprites still downloading or a failing save can keep the check from
    running. Rather than go without it for the day, it is tried again ten
    minutes later, at most ``retries_left`` times. A check that ran, or whose
    notice is waiting on the player, waits for the next study day instead, and
    so does one during a review, unless the review ends first.
    """
    from ..reviewer_notifications import reviewing

    try:
        notify_shop_wishlist()
    except Exception as exc:
        _log_error(f"Item Wishlist daily check failed: {exc}")
    if reviewing() or _checked_today() or _asked_today() or retries_left <= 0:
        _start_rollover_timer()
    else:
        _arm(_RETRY_DELAY, retries_left - 1)


def on_profile_open() -> None:
    """A profile opened: check today's shop once Anki's own dialogs are done,
    then again at the start of each study day while the profile stays open."""
    from ..background_ops import call_when_anki_idle

    call_when_anki_idle(_check_shop, "Item Wishlist shop notice")


def on_sprites_installed() -> None:
    """A sprite download finished, and the shop's stock comes from the sprites. So
    today's check starts over, whatever a cancelled download had left in the shop."""
    try:
        services.db.set_user_data(_CHECKED_DAY_KEY, None)
    except Exception as exc:
        _log_error(f"Could not start the Item Wishlist's shop check over: {exc}")
    setattr(services, _ASKED_RECORD, None)
    on_profile_open()


def on_review_end(new_state, old_state) -> None:
    """Anki left the reviewer (``state_did_change``): tell what waited for it.
    Not when the player switches profile: this one is closed by then."""
    if old_state == "review" and new_state not in ("review", "profileManager"):
        on_profile_open()


def on_profile_close() -> None:
    """A profile is closing: nothing of it may fire later."""
    _stop_rollover_timer()
    setattr(services, _ASKED_RECORD, None)
