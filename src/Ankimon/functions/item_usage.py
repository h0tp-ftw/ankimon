"""Item restrictions shared by the Bag, PC and held-item persistence."""

from .ev_items import EV_REDUCING_BERRIES, is_ev_reducing_berry
from .status_cures import STATUS_CURE_ITEMS, cures_status, item_key

KUBFU_SCROLLS = ("scroll-of-darkness", "scroll-of-waters")

# These work from the Bag itself, even if the inventory row lacks a category.
# A Full Restore is like the potions, which a Pokémon can hold.
BAG_ONLY_ITEMS = frozenset(
    {
        "shiny-charm",
        "rotom-catalog",
        *KUBFU_SCROLLS,
        *STATUS_CURE_ITEMS,
        *EV_REDUCING_BERRIES,
    }
) - {"full-restore"}

# These are never used up, so the Mart sells each of them once and none drop.
ONE_TIME_ITEMS = frozenset({"shiny-charm", "rotom-catalog"})

# These consumables have no held effect and cannot change abilities yet.
UNIMPLEMENTED_ABILITY_ITEMS = frozenset({"ability-capsule", "ability-patch"})

# Other held items the native Bag, PC and reviewer already exclude.
_UNAVAILABLE_EQUIPMENT = frozenset(
    {
        "focus-sash",
        "focus-band",
        "white-herb",
        "mental-herb",
        "power-herb",
        "throat-spray",
        "weakness-policy",
    }
)


def is_unavailable_berry_or_gem(name: str) -> bool:
    """Temporary restriction until the effects tracked in #1174 are available.

    Status-curing and EV-reducing berries already work from the bag.
    """
    if cures_status(name) or is_ev_reducing_berry(name):
        return False
    # Legacy stacks can use the display name instead of the catalogue key.
    return name.strip().lower().endswith(("-berry", "-gem", " berry", " gem"))


def is_unavailable_consumable(name: str) -> bool:
    return name.lower() in UNIMPLEMENTED_ABILITY_ITEMS or is_unavailable_berry_or_gem(
        name
    )


def is_non_holdable(name: str) -> bool:
    """Reject new assignments without preventing removal from older saves."""
    return item_key(name) in BAG_ONLY_ITEMS or is_unavailable_consumable(name)


def is_unavailable_in_picker(name: str) -> bool:
    return name.lower() in _UNAVAILABLE_EQUIPMENT or is_unavailable_consumable(name)
