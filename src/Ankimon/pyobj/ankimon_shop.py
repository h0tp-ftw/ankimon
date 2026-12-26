import heapq
import random
import json
from functools import lru_cache

from ..services import services
from ..study_day import study_day_key
from ..utils import daily_item_list
from ..resources import items_path, pokemon_tm_learnset_path

# Daily Rotating Items Pool, built on first use rather than at import time.
#
# `daily_item_list()` scans the sprites directory and, when it is missing, opens
# the sprite-download agreement dialog. Doing that at module scope made merely
# importing this module scan the disk and potentially pop a modal — and this
# module is imported by `singletons`, which `battle_loop` imports lazily from
# inside `on_review_card`. So the first card review of a fresh profile could
# surface a download dialog from inside a stats notification, and a headless
# run (the agent harness) aborted outright on the QWidget construction.
_DAILY_ITEMS_POOL = None
# Bumped by invalidate_daily_items_pool(). A build commits only while the
# generation is still the one it started in.
_DAILY_ITEMS_POOL_GENERATION = 0

# Sold every day beside the random stock, and how many of each. In the random stock
# alone, a cure would hardly ever be there on the day that a player needs it, and a new
# trainer would have no ball to throw.
DAILY_LIMITS = {
    "poke-ball": 10,
    "antidote": 3,
    "burn-heal": 3,
    "ice-heal": 3,
    "awakening": 3,
    "paralyze-heal": 3,
}

# The balls worth saving up for. Heal and Luxury Balls catch no better than a Poké Ball,
# and Nest and Timer Balls hardly ever beat an Ultra Ball.
_BETTER_BALLS = frozenset(
    {
        "great-ball",
        "ultra-ball",
        "quick-ball",
        "net-ball",
        "dive-ball",
        "dusk-ball",
        "repeat-ball",
    }
)


def get_daily_items_pool():
    """Return the daily-shop item pool, building it once on first call.

    ``daily_item_list()`` can open the sprite-download agreement, and a
    finished download invalidates this pool while the build is still running.
    A build that returns after that describes the sprites from before the
    download, so it is not committed: the loop builds again. Without this, a
    download from the agreement left an empty shop until Anki restarted
    (#1025). After a failed download there is still nothing to build from, and
    building again would only ask for the download again.
    """
    global _DAILY_ITEMS_POOL
    for _ in range(3):
        if _DAILY_ITEMS_POOL is not None:
            break
        generation = _DAILY_ITEMS_POOL_GENERATION
        built = [
            i for i in daily_item_list() or [] if i["name"] not in DAILY_LIMITS
        ]
        if generation == _DAILY_ITEMS_POOL_GENERATION or not items_path.is_dir():
            _DAILY_ITEMS_POOL = built
    return _DAILY_ITEMS_POOL or []


def invalidate_daily_items_pool():
    """Drop the cached daily-shop pool so the next call rebuilds it.

    Call it when the item sprites change, such as after a download, so the
    shop and the Item Wishlist see the new items without an Anki restart.
    """
    global _DAILY_ITEMS_POOL, _DAILY_ITEMS_POOL_GENERATION
    _DAILY_ITEMS_POOL = None
    _DAILY_ITEMS_POOL_GENERATION += 1


@lru_cache(maxsize=1)
def tm_move_names() -> frozenset[str]:
    """The moves the shop sells as TMs, named as in the bundled learnsets.

    The Item Wishlist stores a TM by this name, so this is also how to tell
    a TM from an item.
    """
    with open(pokemon_tm_learnset_path, "r") as f:
        pokemon_tm_learnset = json.load(f)
    return frozenset(tm for tms in pokemon_tm_learnset.values() for tm in tms)


class PokemonShopManager:
    """Daily Mart data provider.

    The retro ``QDialog`` storefront that used to live here (toggle_window /
    create_gui / _create_* / buy_item / reroll_daily_items + their theme helpers)
    was retired when the web shell took over the Mart UI: menu_buttons.py now
    routes the shop action to ``_open_shell_at("items", "in_shop")`` and
    ``ankimon_items_web/shop_obj.py`` reimplements buy/reroll against these data
    methods. Only the data surface the web shell reads remains — the daily
    item/TM pools plus the cash callbacks it uses.
    """

    def __init__(self, logger, settings_obj, set_callback, get_callback):
        self.logger = logger
        self.settings_obj = settings_obj
        self.set_callback = set_callback
        self.get_callback = get_callback
        self.daily_items_reroll_cost = 100
        self.todays_daily_items = []
        self.todays_daily_tms = []
        self.tm_price = 1000

    @property
    def number_of_daily_items(self):
        trainer_level = int(self.settings_obj.get("trainer.level", 1))
        # 3 base slots + 1 for every 5 levels
        slots = 3 + (trainer_level // 5)
        return slots

    def bought_today(self, today):
        """How many of each everyday item the player bought today.

        It is saved with the stock, so it follows the save to other devices.
        """
        shop_data = services.db.get_user_data("todays_shop") or {}
        bought = shop_data.get("bought")
        if shop_data.get("date") != today or not isinstance(bought, dict):
            return {}
        # A damaged count must not keep the whole Items screen from opening.
        return {k: n for k, n in bought.items() if isinstance(n, int) and n > 0}

    def stock_left(self, today):
        """How many of each everyday item the shop still has today."""
        bought = self.bought_today(today)
        return {
            name: max(0, limit - bought.get(name, 0))
            for name, limit in DAILY_LIMITS.items()
        }

    def count_purchase(self, name):
        """Take one everyday item out of today's stock."""
        today = study_day_key()
        bought = self.bought_today(today)
        bought[name] = bought.get(name, 0) + 1
        shop_data = services.db.get_user_data("todays_shop") or {}
        if shop_data.get("date") != today:
            shop_data = {}  # Yesterday's
        services.db.set_user_data(
            "todays_shop", {**shop_data, "date": today, "bought": bought}
        )

    def get_daily_items(self, today=None):
        """Generate daily items based on the current date."""
        today = today or study_day_key()
        shop_data = services.db.get_user_data("todays_shop") or {}
        if shop_data.get("date") == today and shop_data.get("items"):
            return shop_data["items"]

        return self.pick_items(random.Random(today))

    def pick_items(self, rng):
        """A random stock without repeats. Every item is equally likely, except that
        every 5 trainer levels, up to 50, make the better balls more so: twice as
        likely as another item at level 5 and 11 times at level 50.
        """
        slots = self.number_of_daily_items
        weight = min(slots - 2, 11)

        def key(item):
            return rng.random() ** (1 / (weight if item["name"] in _BETTER_BALLS else 1))

        return heapq.nlargest(slots, get_daily_items_pool(), key=key)

    def get_daily_tms(self, today=None):
        """Works like get_daily_items, but for TMs"""
        today = today or study_day_key()
        shop_data = services.db.get_user_data("todays_shop") or {}
        if shop_data.get("date") == today and shop_data.get("technical_machines"):
            return shop_data["technical_machines"]

        tm_pool = self.get_tm_pool()
        rng = random.Random(today)
        num_tms = min(self.number_of_daily_items, len(tm_pool))
        return rng.sample(tm_pool, num_tms)

    def get_tm_pool(self) -> list[dict]:
        # Cached: pokemon_tm_learnset.json is immutable at runtime, and this
        # is on the hot path of the Items window's data fetch.
        cached = getattr(self, "_tm_pool_cache", None)
        if cached is not None:
            return cached

        all_tms = [
            {
                "name": tm,
                "description": f"Allows a Pokemon to be taught the move {tm} (if able).",
                "price": self.tm_price,
                "item_type": "TM",
            }
            for tm in tm_move_names()
        ]

        # Ensure deterministic order
        all_tms.sort(key=lambda tm: tm["name"])

        self._tm_pool_cache = all_tms
        return all_tms
