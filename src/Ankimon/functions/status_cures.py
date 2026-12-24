"""Which status conditions each item cures. Aqt-free.

A lasting status stays with a Pokémon from one battle to the next, so these
items are used on the active Pokémon from the bag. Berries do nothing when held.
"""

_POISON = frozenset({"psn", "tox"})
_BURN = frozenset({"brn"})
_FREEZE = frozenset({"frz"})
_SLEEP = frozenset({"slp"})
_PARALYSIS = frozenset({"par"})
_CONFUSION = frozenset({"confusion"})
_ANY = _POISON | _BURN | _FREEZE | _SLEEP | _PARALYSIS | _CONFUSION

STATUS_CURE_ITEMS = {
    "antidote": _POISON,
    "pecha-berry": _POISON,
    "burn-heal": _BURN,
    "rawst-berry": _BURN,
    "ice-heal": _FREEZE,
    "aspear-berry": _FREEZE,
    "awakening": _SLEEP,
    "chesto-berry": _SLEEP,
    "paralyze-heal": _PARALYSIS,
    "cheri-berry": _PARALYSIS,
    "persim-berry": _CONFUSION,
    "full-heal": _ANY,
    "heal-powder": _ANY,
    "lum-berry": _ANY,
    "lava-cookie": _ANY,
    "old-gateau": _ANY,
    "rage-candy-bar": _ANY,
    "casteliacone": _ANY,
    "lumiose-galette": _ANY,
    "shalour-sable": _ANY,
    "big-malasada": _ANY,
    "pewter-crunchies": _ANY,
    # Also restores HP: see hp_recovery.HEAL_ITEMS.
    "full-restore": _ANY,
}

STATUS_NAMES = {
    "psn": "poison",
    "tox": "poison",
    "brn": "burn",
    "frz": "freezing",
    "slp": "sleep",
    "par": "paralysis",
    "confusion": "confusion",
}


def item_key(name):
    """The catalogue key of an item. Old stacks can have the display name."""
    return str(name or "").strip().lower().replace(" ", "-")


def cures_status(item_name):
    """Whether an item cures any status condition at all."""
    return item_key(item_name) in STATUS_CURE_ITEMS


def curable_statuses(item_name, pokemon):
    """The conditions that ``pokemon`` has now and the item would cure."""
    cured = STATUS_CURE_ITEMS.get(item_key(item_name), frozenset())
    status = str(getattr(pokemon, "battle_status", None) or "").strip().lower()
    volatile = getattr(pokemon, "volatile_status", None) or ()
    found = [status] if status in cured else []
    if "confusion" in cured and "confusion" in volatile:
        found.append("confusion")
    return found


def status_cure_summary(item_name):
    """One English sentence describing what an item cures, or ''."""
    cured = STATUS_CURE_ITEMS.get(item_key(item_name))
    if not cured:
        return ""
    if cured == _ANY:
        return "Cures any status condition."
    return f"Cures {STATUS_NAMES[min(cured)]}."
