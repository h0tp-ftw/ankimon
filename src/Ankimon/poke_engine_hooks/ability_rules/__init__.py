"""Rules for abilities the pinned battle engine models incompletely.

One module per concern, each with an ``install()`` that registers its handlers
and wraps the engine functions it needs; ``installers`` lists them in
dependency order. ``suppression`` holds the predicates the others share: which
abilities, held items and weather the engine may act on.
"""

from . import (
    accuracy,
    blockers,
    entry,
    forms,
    held_items,
    modifiers,
    move_types,
    on_hit,
    power,
    reach,
    reactions,
    residual,
    shields_down,
    sleep,
    stat_stages,
    sturdy,
    suppression,
    traits,
    turns,
    weather,
)

#: Installed first of everything Ankimon adds to the engine (see patch_registry),
#: so that Ankimon's own patches and damage wrapper resolve strikes through them.
installers = (
    traits.install,
    suppression.install,
    blockers.install,
    stat_stages.install,
    on_hit.install,
    weather.install,
    residual.install,
    power.install,
    move_types.install,
    sturdy.install,
    held_items.install,
    sleep.install,
    shields_down.install,
    reach.install,
    modifiers.install,
    accuracy.install,
    reactions.install,
    forms.install,
    entry.install,
    turns.install,
)
