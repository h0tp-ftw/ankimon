"""Which wild Pokémon get an entrance in a mobile battle replay.

Rare tiers turn up more often as the trainer levels up, so the common ones stop
getting an entrance at a certain trainer level. After a few entrances the player
finds a hidden menu that switches each kind off.
"""

from ..utils import has_tier

DIANCIE = "Diancie"
DIANCIE_IDS = frozenset({719, 10075})  # Mega Diancie too

# Rarest first: a Pokémon with several gets the first that is on. The number is
# the trainer level at which that kind stops, or None if it never does.
ENTRANCES = {
    DIANCIE: None,
    "Shiny": None,
    "Mythical": None,
    "Legendary": None,
    "Mega": None,
    "Paradox": 40,
    "Starter": 40,
    "Gmax": 30,
    "Ultra": 20,
}
# The menu appears after this many entrances.
ENTRANCES_BEFORE_MENU = 3

SEEN = "mobile.entrances_seen"
OFF = "mobile.entrances_off"
# The switches at the top of the hidden menu, and how they start.
EFFECTS = {"destructive": True, "more_lines": False}


def _count(value):
    return value if type(value) is int and value > 0 else 0


def _off(settings):
    saved = settings.get(OFF) if settings else None
    return (
        {kind for kind in saved if kind in ENTRANCES}
        if isinstance(saved, list)
        else set()
    )


def _level(trainer_card, settings):
    level = getattr(trainer_card, "level", None)
    if not isinstance(level, (int, float)) and settings:
        level = settings.get("trainer.level", 0)
    return level if isinstance(level, (int, float)) else 0


def _outgrown(kind, level):
    limit = ENTRANCES[kind]
    return limit is not None and level >= limit


def entrance_for(pokemon, trainer_card, settings):
    """The kind of entrance a wild Pokémon gets, or "" for none."""
    off = _off(settings)
    level = _level(trainer_card, settings)
    for kind in ENTRANCES:
        if kind in off or _outgrown(kind, level):
            continue
        if kind == DIANCIE:
            matches = pokemon.id in DIANCIE_IDS
        elif kind == "Shiny":
            matches = bool(pokemon.shiny)
        else:
            matches = has_tier(pokemon.tier, kind)
        if matches:
            return kind
    return ""


def _effect(settings, name):
    saved = settings.get(f"mobile.entrances_{name}") if settings else None
    return saved if isinstance(saved, bool) else EFFECTS[name]


def entrance_effects(pokemon, settings):
    """How hard the entrance hits the page ("", "less" or "max"), and its lines.

    ``turn`` counts the entrances so far. The page uses it to take the ways of
    blowing itself apart in turn.
    """
    blast = ""
    if _effect(settings, "destructive"):
        best = pokemon.id in DIANCIE_IDS or (
            pokemon.shiny and has_tier(pokemon.tier, "Legendary")
        )
        blast = "max" if best else "less"
    return {
        "blast": blast,
        "turn": _count(settings.get(SEEN)) if settings else 0,
        "more_lines": _effect(settings, "more_lines"),
    }


def effect_choices(settings):
    return [{"effect": name, "on": _effect(settings, name)} for name in EFFECTS]


def set_effect(settings, name, on):
    if name not in EFFECTS:
        raise ValueError("Unknown effect.")
    settings.set(f"mobile.entrances_{name}", bool(on))


def menu_found(settings):
    return _count(settings.get(SEEN)) >= ENTRANCES_BEFORE_MENU


def entrance_played(settings):
    """Count an entrance. True when this one reveals the hidden menu."""
    seen = _count(settings.get(SEEN)) + 1
    settings.set(SEEN, seen)
    return seen == ENTRANCES_BEFORE_MENU


def entrance_choices(trainer_card, settings):
    """The rows of the hidden menu, with Diancie last."""
    off = _off(settings)
    level = _level(trainer_card, settings)
    kinds = [kind for kind in ENTRANCES if kind != DIANCIE] + [DIANCIE]
    return [
        {
            "kind": kind,
            "on": kind not in off,
            "until": ENTRANCES[kind] if _outgrown(kind, level) else None,
        }
        for kind in kinds
    ]


def set_entrance(settings, kind, on):
    if kind not in ENTRANCES:
        raise ValueError("Unknown entrance.")
    off = _off(settings)
    off.discard(kind) if on else off.add(kind)
    settings.set(OFF, sorted(off))
