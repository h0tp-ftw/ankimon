"""EV-training item effects: vitamins, wings, mochi, effort candies, and EV berries.

Stat keys match ``PokemonObject.ev`` ("hp"/"atk"/"def"/"spa"/"spd"/"spe").
Vitamins grant +10 EV with no soft cap (unlike the mainline games' 100-EV
vitamin ceiling — deliberately dropped here so a vitamin never "does
nothing" short of the real 252/510 limits). Wings and mochi share the same
+1-per-use effect (mochi is the Kitakami-region reskin of wings in
Scarlet/Violet). The candy tiers mirror Legends: Arceus' S/M/L effort
candies (+2/+10/+999 — the last always hitting the per-stat cap), mapped
onto this game's base/``-l``/``-xl`` item names.

EV-reducing berries lower one stat by up to 10 (clamped at 0) and raise
friendship by +10 / +5 / +2 (for friendship <100 / 100-199 / >=200), capped
at 255 without lowering friendship already above 255.

Fresh-Start Mochi removes the entire EV spread.
"""

from __future__ import annotations

FRESH_START_MOCHI = "fresh-start-mochi"

VITAMINS = {
    "hp-up": "hp",
    "protein": "atk",
    "iron": "def",
    "calcium": "spa",
    "zinc": "spd",
    "carbos": "spe",
}

EV_REDUCING_BERRIES = {
    "pomeg-berry": "hp",
    "kelpsy-berry": "atk",
    "qualot-berry": "def",
    "hondew-berry": "spa",
    "grepa-berry": "spd",
    "tamato-berry": "spe",
}
_EV_REDUCING_BERRY_AMOUNT = 10
_BERRY_FRIENDSHIP_CAP = 255

_WING_MOCHI_STATS = {
    "health": "hp",
    "muscle": "atk",
    "resist": "def",
    "genius": "spa",
    "clever": "spd",
    "swift": "spe",
}
WINGS = {f"{prefix}-wing": stat for prefix, stat in _WING_MOCHI_STATS.items()}
MOCHI = {f"{prefix}-mochi": stat for prefix, stat in _WING_MOCHI_STATS.items()}

_CANDY_STATS = {
    "health": "hp",
    "mighty": "atk",
    "tough": "def",
    "smart": "spa",
    "courage": "spd",
    "quick": "spe",
}
CANDIES = {}
for _prefix, _stat in _CANDY_STATS.items():
    CANDIES[f"{_prefix}-candy"] = (_stat, 2)
    CANDIES[f"{_prefix}-candy-l"] = (_stat, 10)
    CANDIES[f"{_prefix}-candy-xl"] = (_stat, 999)
del _prefix, _stat

# Standard mainline caps. A single item only ever trains ONE stat, unlike a
# defeated enemy's multi-stat ev_yield (see utils.limit_ev_yield), so the
# randomized overflow reduction that needs is unnecessary here — capping the
# one proposed stat against both ceilings is exactly equivalent.
_STAT_CAP = 252
_TOTAL_CAP = 510


def _cap_single_stat_gain(current_ev: dict, stat: str, amount: int) -> int:
    """How many of ``amount`` EV points can land on ``stat`` right now."""
    per_stat_room = _STAT_CAP - current_ev.get(stat, 0)
    total_room = _TOTAL_CAP - sum(current_ev.values())
    return max(0, min(amount, per_stat_room, total_room))


def _normalize_ev_item_name(item_name: str) -> str:
    return str(item_name or "").strip().lower().replace(" ", "-")


def is_ev_reducing_berry(item_name: str) -> bool:
    """Whether ``item_name`` is one of the six EV-reducing berries."""
    return _normalize_ev_item_name(item_name) in EV_REDUCING_BERRIES


def _berry_friendship_gain(friendship: int) -> int:
    """Main-series friendship boost for EV-reducing berries, capped at 255.

    Ankimon keeps lifetime friendship uncapped for battle and XP Share gains,
    so a Pokémon already at or above 255 gains 0 and is never lowered.
    """
    current = int(0 if friendship is None else friendship)
    if current >= _BERRY_FRIENDSHIP_CAP:
        return 0
    if current < 100:
        gain = 10
    elif current < 200:
        gain = 5
    else:
        gain = 2
    return min(gain, _BERRY_FRIENDSHIP_CAP - current)


def apply_ev_reducing_berry(
    current_ev: dict, current_friendship: int, item_name: str
) -> tuple[dict, int, int, int]:
    """Apply an EV-reducing berry to a stat spread and friendship.

    Returns ``(new_ev, ev_change, new_friendship, friendship_gain)`` where
    ``ev_change`` is negative or 0 and ``friendship_gain`` is non-negative.
    """
    name = _normalize_ev_item_name(item_name)
    new_ev = dict(current_ev)
    friendship = int(0 if current_friendship is None else current_friendship)
    stat = EV_REDUCING_BERRIES.get(name)
    if stat is None:
        return new_ev, 0, friendship, 0

    ev_val = new_ev.get(stat, 0)
    removed = min(_EV_REDUCING_BERRY_AMOUNT, max(0, ev_val))
    new_ev[stat] = ev_val - removed
    friendship_gain = _berry_friendship_gain(friendship)
    return new_ev, -removed, friendship + friendship_gain, friendship_gain


def ev_item_stat(item_name: str) -> str | None:
    """Which EV stat ``item_name`` affects, or None if it isn't an EV item."""
    name = _normalize_ev_item_name(item_name)
    if name in VITAMINS:
        return VITAMINS[name]
    if name in WINGS:
        return WINGS[name]
    if name in MOCHI:
        return MOCHI[name]
    if name in CANDIES:
        return CANDIES[name][0]
    if name in EV_REDUCING_BERRIES:
        return EV_REDUCING_BERRIES[name]
    return None


def apply_ev_item(current_ev: dict, item_name: str) -> tuple[dict, int]:
    """Apply a training item, EV-reducing berry, or Fresh-Start Mochi.

    Returns the updated spread and signed change in total EVs.
    """
    name = _normalize_ev_item_name(item_name)
    if name == FRESH_START_MOCHI:
        return dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 0), -sum(current_ev.values())

    if name in EV_REDUCING_BERRIES:
        new_ev, ev_change, _, _ = apply_ev_reducing_berry(current_ev, 0, name)
        return new_ev, ev_change

    new_ev = dict(current_ev)
    if name in VITAMINS:
        stat, amount = VITAMINS[name], 10
    elif name in WINGS:
        stat, amount = WINGS[name], 1
    elif name in MOCHI:
        stat, amount = MOCHI[name], 1
    elif name in CANDIES:
        stat, amount = CANDIES[name]
    else:
        return new_ev, 0

    if amount <= 0:
        return new_ev, 0

    granted = _cap_single_stat_gain(current_ev, stat, amount)
    new_ev[stat] = current_ev.get(stat, 0) + granted
    return new_ev, granted
