import random
from datetime import datetime
import json

from ..services import services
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
MARIOMON_ITEM_NAMES = frozenset(
    {
        "red-shell",
        "blue-shell",
        "yellow-shell",
        "green-shell",
        "star-bits",
        "mushroom",
        "nut",
        "super-nut",
        "yoshi-cookie",
        "super-shroom",
        "ultra-nut",
        "max-nut",
        "ultra-shroom",
        "max-mushroom",
        "golden-shroom",
        "1-up-mushroom",
        "1-up-dx",
        "plumber-cap",
        "baseball-cap",
        "helmet-cap",
        "crown-cap",
        "employee-cap",
        "chef-cap",
        "pirate-cap",
        "party-cap",
        "scuba-cap",
        "fedora-cap",
        "sombrero-cap",
        "football-cap",
        "cowboy-cap",
        "top-cap",
        "explorer-cap",
        "legacy-cap",
        "warp-pipe",
        "hp-bean",
        "atk-bean",
        "def-bean",
        "spa-bean",
        "spd-bean",
        "speed-bean",
        "goomba-boots",
        "sturdy-shell",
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

    def _get_active_daily_pool(self):
        pool = get_daily_items_pool()
        if self.settings_obj.get("misc.mariomon"):
            return pool
        return [it for it in pool if it.get("name") not in MARIOMON_ITEM_NAMES]

    def get_daily_items(self):
        """Generate daily items based on the current date."""
        db = services.db
        shop_data = db.get_user_data("todays_shop")
        if shop_data:
            if shop_data.get("items") and shop_data.get(
                "date"
            ) == datetime.now().strftime("%Y-%m-%d"):
                items = shop_data.get("items")
                if self.settings_obj.get("misc.mariomon") or not any(
                    it.get("name") in MARIOMON_ITEM_NAMES for it in items
                ):
                    return items

        seed = datetime.now().strftime("%Y-%m-%d")
        rng = random.Random(seed)
        pool = self._get_active_daily_pool()
        num_items = min(self.number_of_daily_items, len(pool))
        return rng.sample(pool, num_items)

    def get_daily_tms(self):
        """Works like get_daily_items, but for TMs"""
        db = services.db
        shop_data = db.get_user_data("todays_shop")
        if shop_data:
            if shop_data.get("technical_machines") and shop_data.get(
                "date"
            ) == datetime.now().strftime("%Y-%m-%d"):
                saved = shop_data.get("technical_machines")
                active_names = {tm["name"] for tm in self.get_tm_pool()}
                if all(tm.get("name") in active_names for tm in saved):
                    return saved

        tm_pool = self.get_tm_pool()
        seed = datetime.now().strftime("%Y-%m-%d")
        rng = random.Random(seed)
        num_tms = min(self.number_of_daily_items, len(tm_pool))
        return rng.sample(tm_pool, num_tms)

    def get_tm_pool(self) -> list[dict]:
        # Cached per Mariomon setting: pokemon_tm_learnset.json is immutable at
        # runtime, and this is on the hot path of the Items window's data fetch.
        mariomon_on = (
            bool(self.settings_obj.get("misc.mariomon"))
            if getattr(self, "settings_obj", None) is not None
            else False
        )
        cache = getattr(self, "_tm_pool_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self._tm_pool_cache = cache
        if mariomon_on in cache:
            return cache[mariomon_on]

        with open(pokemon_tm_learnset_path, "r") as f:
            pokemon_tm_learnset = json.load(f)

        mariomon_keys: set[str] = set()
        if not mariomon_on:
            from ..const import MARIOMON_MAX_ID, MARIOMON_MIN_ID
            from ..functions.pokedex_functions import _load_pokedex_cache

            pokedex = _load_pokedex_cache()
            mariomon_keys = {
                key
                for key, entry in pokedex.items()
                if isinstance(entry, dict)
                and isinstance(entry.get("species_id"), int)
                and MARIOMON_MIN_ID <= entry["species_id"] <= MARIOMON_MAX_ID
            }

        def flatten(xss):
            return [x for xs in xss for x in xs]

        all_tms = flatten(
            moves
            for species_key, moves in pokemon_tm_learnset.items()
            if species_key not in mariomon_keys
        )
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

        cache[mariomon_on] = all_tms
        return all_tms
