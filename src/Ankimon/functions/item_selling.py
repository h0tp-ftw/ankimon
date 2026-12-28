"""Selling items from the Bag to the shop. Runs without Anki."""

from ..events import events
from ..services import services
from .item_usage import ONE_TIME_ITEMS
from .pokedex_functions import load_items_cost_index, normalize_item_identifier

# As in most Pokémon games. Drops are free, so a higher share would soon be worth more
# than the cash from reviews.
SELL_PERCENT = 50


def sell_price(item_name: str) -> int:
    """What the shop pays for one, or 0 for an item that it doesn't take.

    That is an item without a price, and one that is never used up: a player could buy
    it, use it and get half of the money back. A complete Pokédex even gives a new Shiny
    Charm for each one that is gone.
    """
    from ..pyobj.ankimon_shop import tm_move_names

    key = normalize_item_identifier(item_name)
    # The held item Metronome has the name of a TM, and the Bag can't tell them apart.
    if key in ONE_TIME_ITEMS or key in tm_move_names():
        return 0
    # Not get_item_price: it answers 1000 when it can't read the prices.
    row = load_items_cost_index().get(key) or {}
    return int(row.get("cost") or 0) * SELL_PERCENT // 100


def sell(item_name: str, count: int) -> dict:
    """Sell ``count`` of an item. Returns {ok, message} for the Items screen."""
    from .item_wishlist import display_name
    from .mobile_sync import MobileSyncBusy, mobile_sync_guard, refresh_trainer

    name = display_name(item_name)
    price = sell_price(item_name) * count
    if price <= 0:
        return {"ok": False, "message": f"{name} can't be sold."}
    if getattr(services.settings, "load_error", None) is not None:
        # What the player buys costs nothing until the restart, so a sale could be repeated.
        return {
            "ok": False,
            "message": "Your settings could not be read. Restart Anki to sell items.",
        }
    db = services.db
    try:
        with mobile_sync_guard():
            cash = db.sell_item(item_name, count, price)
    except MobileSyncBusy as busy:
        return {"ok": False, "message": str(busy)}
    except Exception as exc:
        services.logger.log("error", f"Could not sell {item_name}: {exc}")
        return {"ok": False, "message": "The sale could not be saved. You still have everything."}
    if cash is None:
        return {"ok": False, "message": "You don't have that many."}
    # The sale is saved, so nothing after this may call it a failure.
    try:
        refresh_trainer(db, services.settings, services.trainer_card, ("trainer.cash",))
    except Exception as exc:
        services.logger.log("error", f"Could not show the cash from a sale: {exc}")
    events.emit("sell", item=item_name, count=count, price=price, cash=cash)
    amount = f" ×{count}" if count > 1 else ""
    return {"ok": True, "message": f"Sold {name}{amount} for {price:,}¥"}
