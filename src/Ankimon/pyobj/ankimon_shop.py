import random
import json

from ..services import services
from ..study_day import study_day_key
from ..utils import daily_item_list
from ..resources import pokemon_tm_learnset_path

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

# Sold every day beside the random stock, and how many of each. In the random stock
# alone, a cure would hardly ever be there on the day that a player needs it.
DAILY_LIMITS = {
    "antidote": 3,
    "burn-heal": 3,
    "ice-heal": 3,
    "awakening": 3,
    "paralyze-heal": 3,
}


def get_daily_items_pool():
    """Return the daily-shop item pool, building it once on first call."""
    global _DAILY_ITEMS_POOL
    if _DAILY_ITEMS_POOL is None:
        _DAILY_ITEMS_POOL = [
            i for i in daily_item_list() or [] if i["name"] not in DAILY_LIMITS
        ]
    return _DAILY_ITEMS_POOL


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

        rng = random.Random(today)
        pool = get_daily_items_pool()
        num_items = min(self.number_of_daily_items, len(pool))
        return rng.sample(pool, num_items)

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

        with open(pokemon_tm_learnset_path, "r") as f:
            pokemon_tm_learnset = json.load(f)

        def flatten(xss):
            return [x for xs in xss for x in xs]

        all_tms = flatten(pokemon_tm_learnset.values())
        all_tms = set(all_tms)
        all_tms = list(
            {
                "name": tm,
                "description": f"Allows a Pokemon to be taught the move {tm} (if able).",
                "price": self.tm_price,
                "item_type": "TM",
            }
            for tm in all_tms
        )

        # Ensure deterministic order
        all_tms.sort(key=lambda tm: tm["name"])

        self._tm_pool_cache = all_tms
        return all_tms
