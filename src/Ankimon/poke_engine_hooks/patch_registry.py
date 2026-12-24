"""
Install Ankimon compatibility patches in the battle engine.

This is the one place that decides which move, item, condition, Pokémon, and
ability patches are active. A failed compatibility patch is reported but does not
stop Ankimon; a failure to install the shared damage wrapper does.
"""

from ..services import services

from . import ability_rules
from .ankimon_mechanics import _install_damage_mechanics
from .patches.conditions import _install_curse_compat, _install_leaf_guard_compat
from .pokemon_conversion import _patch_engine_constants, _install_form_tolerant_pokedex
from .patches.items import _install_on_hit_boost_items
from .patches.moves import (
    _install_double_shock,
    _install_fixed_damage_moves,
    _install_memento,
    _install_multi_hit_moves,
    _install_nihil_light,
    _install_ohko_reversal_flail_logic,
    _install_ramping_moves,
    _install_stancechange_compat,
    _install_two_turn_release,
    _install_weight_moves,
)
from .patches.abilities import install as install_ability_patches


def _apply_engine_patch(patch):
    """Try one compatibility patch without making battle startup fail."""
    try:
        patch()
    except Exception as error:
        logger = getattr(services, "logger", None)
        if logger is None:
            return
        try:
            logger.log(
                "error",
                "poke-engine compatibility patch "
                f"{patch.__module__}.{patch.__name__} failed: {error}",
            )
        except Exception:
            pass


def install_engine_patches():
    """Install all Ankimon-specific additions to the battle engine."""
    # First: the damage wrapper below resolves every strike through them, its
    # own second strike of Parental Bond and the one Endure reduces included.
    for patch in ability_rules.installers:
        _apply_engine_patch(patch)

    for patch in (
        _install_ohko_reversal_flail_logic,
        _install_two_turn_release,
        _patch_engine_constants,
        _install_form_tolerant_pokedex,
        _install_stancechange_compat,
        _install_double_shock,
        _install_leaf_guard_compat,
        _install_nihil_light,
        _install_curse_compat,
        _install_on_hit_boost_items,
        _install_ramping_moves,
        _install_fixed_damage_moves,
        _install_memento,
        _install_multi_hit_moves,
        _install_weight_moves,
        install_ability_patches,
    ):
        _apply_engine_patch(patch)

    # Not a compatibility patch: Endure, OHKO moves, hit markers and on-hit effects
    # all run inside this wrapper, so let a failure surface instead of playing on
    # with wrong battle results.
    _install_damage_mechanics()


install_engine_patches()
