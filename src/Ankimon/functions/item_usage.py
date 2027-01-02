"""Item restrictions shared by the Bag, PC and held-item persistence."""

from ..services import services
from .ivs import BOTTLE_CAP, BOTTLE_CAPS, GOLD_BOTTLE_CAP
from .status_cures import STATUS_CURE_ITEMS, cures_status, item_key

KUBFU_SCROLLS = ("scroll-of-darkness", "scroll-of-waters")

# These work from the Bag itself, even if the inventory row lacks a category.
# A Full Restore is like the potions, which a Pokémon can hold.
BAG_ONLY_ITEMS = frozenset(
    {"shiny-charm", "rotom-catalog", *KUBFU_SCROLLS, *STATUS_CURE_ITEMS}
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


# In lang/, because the games' own texts only say that the caps are pretty.
_BOTTLE_CAP_EFFECTS = {BOTTLE_CAP: "trains_one_iv", GOLD_BOTTLE_CAP: "trains_all_ivs"}


def bottle_cap_summary(name: str) -> str:
    """What a Bottle Cap does, in the player's language, or ""."""
    effect = _BOTTLE_CAP_EFFECTS.get(item_key(name))
    return services.translator.translate(effect) if effect else ""


def is_unavailable_berry_or_gem(name: str) -> bool:
    """Temporary restriction until the effects tracked in #1174 are available.

    Berries that cure a status condition already work from the bag.
    """
    if cures_status(name):
        return False
    # Legacy stacks can use the display name instead of the catalogue key.
    return name.strip().lower().endswith(("-berry", "-gem", " berry", " gem"))


def is_unavailable_consumable(name: str) -> bool:
    return name.lower() in UNIMPLEMENTED_ABILITY_ITEMS or is_unavailable_berry_or_gem(
        name
    )


def is_non_holdable(name: str) -> bool:
    """Reject new assignments without preventing removal from older saves."""
    return (
        item_key(name) in BAG_ONLY_ITEMS
        or item_key(name) in BOTTLE_CAPS
        or is_unavailable_consumable(name)
    )


def is_unavailable_in_picker(name: str) -> bool:
    return name.lower() in _UNAVAILABLE_EQUIPMENT or is_unavailable_consumable(name)
