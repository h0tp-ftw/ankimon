"""Item restrictions shared by the Bag, PC and held-item persistence."""

KUBFU_SCROLLS = ("scroll-of-darkness", "scroll-of-waters")

# These work from the Bag itself, even if the inventory row lacks a category.
BAG_ONLY_ITEMS = frozenset({"shiny-charm", *KUBFU_SCROLLS})

# These consumables have no held effect and cannot change abilities yet.
UNIMPLEMENTED_ABILITY_ITEMS = frozenset({"ability-capsule", "ability-patch"})

NON_HOLDABLE_ITEMS = BAG_ONLY_ITEMS | UNIMPLEMENTED_ABILITY_ITEMS
