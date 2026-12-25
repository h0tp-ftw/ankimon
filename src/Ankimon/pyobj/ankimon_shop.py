import heapq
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

# Always for sale, next to the daily stock. Without a ball a new trainer can't throw.
ALWAYS_IN_STOCK = "poke-ball"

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
    """Return the daily-shop item pool, building it once on first call."""
    global _DAILY_ITEMS_POOL
    if _DAILY_ITEMS_POOL is None:
        _DAILY_ITEMS_POOL = daily_item_list() or []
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

    def get_daily_items(self, today=None):
        """Generate daily items based on the current date."""
        today = today or study_day_key()
        shop_data = services.db.get_user_data("todays_shop") or {}
        if shop_data.get("date") == today and shop_data.get("items"):
            return shop_data["items"]

        return self.pick_items(random.Random(today))

    def pick_items(self, rng):
        """A random stock without repeats or Poké Balls, which are always for sale.
        Every item is equally likely, except that
        every 5 trainer levels, up to 50, make the better balls more so: twice as
        likely as another item at level 5 and 11 times at level 50.
        """
        slots = self.number_of_daily_items
        weight = min(slots - 2, 11)

        def key(item):
            return rng.random() ** (1 / (weight if item["name"] in _BETTER_BALLS else 1))

        pool = (i for i in get_daily_items_pool() if i["name"] != ALWAYS_IN_STOCK)
        return heapq.nlargest(slots, pool, key=key)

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
