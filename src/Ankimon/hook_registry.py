from .singletons import (
    enemy_pokemon,
    main_pokemon,
    ankimon_tracker_obj,
    get_test_window,
    get_evo_window,
    logger,
    achievements,
    trainer_card,
    reviewer_obj,
)
from .functions.encounter_functions import (
    catch_pokemon,
    kill_pokemon,
    new_pokemon,
)
from .functions.encounter_persistence import changes_encounter

catch_pokemon_hooks = []
defeat_pokemon_hooks = []


def add_catch_pokemon_hook(func):
    catch_pokemon_hooks.append(func)


def add_defeat_pokemon_hook(func):
    defeat_pokemon_hooks.append(func)


def _run_hooks(hooks):
    # A hook can change its public bucket while it runs. Iterate a snapshot
    # so later hooks still run, as they do when one fails.
    for hook in list(hooks):
        try:
            hook()
        except Exception as exc:
            logger.log("error", f"The hook {hook!r} failed: {exc}")


def run_catch_hooks():
    _run_hooks(catch_pokemon_hooks)


@changes_encounter
def CatchPokemonHook(collected_pokemon_ids):
    if enemy_pokemon.hp < 1:
        catch_pokemon(
            enemy_pokemon,
            ankimon_tracker_obj,
            logger,
            "",
            collected_pokemon_ids,
            achievements,
        )
        # Resolve while this is still the defeated encounter. new_pokemon()
        # mutates the enemy singleton, so its identity cannot be checked later.
        from .battle_loop import _resolve_main_faint_for_enemy

        _resolve_main_faint_for_enemy(main_pokemon, enemy_pokemon)
        new_pokemon(
            enemy_pokemon,
            get_test_window(),
            ankimon_tracker_obj,
            reviewer_obj,
            update_hud=True,
        )
    run_catch_hooks()


@changes_encounter
def DefeatPokemonHook():
    if enemy_pokemon.hp < 1:
        kill_pokemon(
            main_pokemon,
            enemy_pokemon,
            get_evo_window(),
            logger,
            achievements,
            trainer_card,
        )
        from .battle_loop import _resolve_main_faint_for_enemy

        _resolve_main_faint_for_enemy(main_pokemon, enemy_pokemon)
        new_pokemon(
            enemy_pokemon,
            get_test_window(),
            ankimon_tracker_obj,
            reviewer_obj,
            update_hud=True,
        )
    _run_hooks(defeat_pokemon_hooks)
