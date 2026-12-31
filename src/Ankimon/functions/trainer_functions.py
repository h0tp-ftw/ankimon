import json
import random
from .badges_functions import get_achieved_badges
from .pokemon_functions import find_experience_for_level
from .pokedex_functions import (
    check_evolution_for_pokemon,
    get_pretty_name_for_name,
    return_name_for_id,
)
from .friendship_evolution import check_friendship_evolution_for_pokemon
from .learnset_retrieval import get_levelup_move_for_pokemon
from .auto_move_replacement import MAX_MOVES, auto_move_replacement_enabled, best_moves
from .gift_lock import why_locked
from .move_locks import locked_move_ids
from .drawing_utils import show_message
from ..move_names import format_move_name, normalize_move_id
from ..services import services

LEVEL_UP_COLOR = "#6A4DAC"


def auto_learn_moves(pokemon, attacks, new_attacks):
    """Fill free slots and automatically choose any replacements, without UI.

    None means that no choice could be made, so the caller must not treat the
    offered moves as declined.
    """
    if not isinstance(attacks, (list, tuple)) or not all(
        isinstance(m, str) for m in attacks
    ):
        return None
    known = {}
    for move in attacks:
        known.setdefault(normalize_move_id(move), move)
    offered = {}
    for move in new_attacks:
        if not isinstance(move, str) or not move.strip():
            continue
        key = normalize_move_id(move)
        if key not in known:
            offered.setdefault(key, move)
    if not offered:
        return list(attacks)
    if len(locked_move_ids({**pokemon, "attacks": list(attacks)})) >= MAX_MOVES:
        # There is nothing to choose, so nobody is asked either.
        return list(attacks)
    if len(known) > MAX_MOVES:
        return None

    current = list(known.values())
    candidates = list(offered.values())
    try:
        chosen = best_moves(pokemon, current, candidates)
    except Exception as error:
        # A scoring problem must not abort a reward or erase a player's moves.
        if services.logger:
            services.logger.log(
                "warning", f"Keeping moves after auto selection failed: {error}"
            )
        return None
    if set(chosen) == set(current):
        return list(attacks)
    if len(chosen) < MAX_MOVES:
        return chosen
    # Kept moves stay in their slots. Legacy trades can repeat a filler move,
    # and a new move takes the repeated slot first.
    return _apply_moveset_choice(attacks, candidates, chosen)


def _in_bulk_resolve() -> bool:
    """Report whether the mobile-sync bulk resolver is replaying reviews.

    Mirrors ``encounter_functions._in_bulk_resolve``; no dialog may open
    while a backlog is being replayed.

    Returns
    -------
    bool
        True while ``utils.in_bulk_resolve`` is set, False otherwise
        (including when ``utils`` cannot be imported headless).
    """
    try:
        from .. import utils
    except Exception:
        return False

    return bool(getattr(utils, "in_bulk_resolve", False))


def _learn_levelup_moves(logger, pokemon, start_level, end_level):
    """Teach an XP Share recipient the moves of every level it just gained.

    Mirrors the active Pokemon's level-up in ``encounter_functions``, with one
    difference: a recipient can jump several levels off a single win, so all
    new moves are collected first. Free slots are filled silently; if moves
    remain and the set is full, the user gets at most one ``choose_moveset``
    prompt for this Pokemon. Skipped moves remain available in the Pokémon PC.

    Parameters
    ----------
    logger : ShowInfoLogger
        Logger used for the learn / discard messages.
    pokemon : dict
        Committed Pokemon record; only its attacks are updated in the database.
        Left untouched (and nothing is learned) when it is not a list of move
        ids, so a corrupt record can never be overwritten by this step.
    start_level : int
        Level before the XP was applied (exclusive).
    end_level : int
        Level after the XP was applied (inclusive).

    Returns
    -------
    None
    """
    display_name = get_pretty_name_for_name(pokemon.get("name", ""))
    db = services.db
    db_identity = db.identity_token()
    expected_pokemon = dict(pokemon)
    attacks = pokemon.get("attacks")
    if isinstance(attacks, str):
        try:
            attacks = json.loads(attacks)
        except Exception:
            attacks = None
    if not isinstance(attacks, list) or not all(isinstance(m, str) for m in attacks):
        # Never rebuild a moveset we cannot read. The reward is already saved,
        # and a bad guess here would overwrite the stored moves.
        logger.log(
            "error",
            f"Skipping level-up moves for {display_name}: stored attacks are not a list of move ids ({pokemon.get('attacks')!r}).",
        )
        return
    attacks = list(attacks)
    original_attacks = list(attacks)

    # A learnset failure must not affect the already committed XP reward.
    try:
        new_attacks = _collect_new_levelup_moves(
            str(pokemon.get("name", "")).lower(), attacks, start_level, end_level
        )
    except Exception as error:
        logger.log(
            "error", f"Could not look up level-up moves for {display_name}: {error}"
        )
        return
    if not new_attacks:
        return

    automatic = auto_move_replacement_enabled(services.settings)
    attacks = fit_new_moves(logger, display_name, attacks, new_attacks, pokemon=pokemon)

    if attacks == original_attacks:
        return
    if services.db is not db or db.identity_token() != db_identity:
        logger.log(
            "warning", f"Skipping moveset update for {display_name}: save changed."
        )
        return
    # The modal runs a nested event loop. Patch the current row under the
    # database writer lock, retaining any rewards or other edits made meanwhile.
    updated = db.update_pokemon_attacks(
        pokemon["individual_id"],
        expected_pokemon,
        attacks,
        expected_db_identity=db_identity,
        automatic=automatic,
    )
    if updated is None:
        logger.log(
            "warning",
            f"Skipping stale moveset choice for {display_name}; the Pokémon PC can teach the moves later.",
        )
        return
    pokemon.update(updated)
    try:
        from ..singletons import notify_stats_changed

        notify_stats_changed()
    except Exception:
        pass  # An open Ankimon window shows the moves at its next refresh.
    msg = learned_moves_message(display_name, original_attacks, updated["attacks"])
    if msg:
        logger.log("info", msg)
        if not _in_bulk_resolve():
            show_message(msg, LEVEL_UP_COLOR)


def learned_moves_message(display_name, before, after):
    """Say what a Pokemon learned, or return None if it learned nothing.

    The player chose the forgotten move in the checklist. With Auto Move
    Replacement nobody asked them, so the message has to name it as well.
    """

    def missing(moves, others):
        others = {_normalize_move_id(m) for m in others}
        return ", ".join(
            format_move_name(m) for m in moves if _normalize_move_id(m) not in others
        )

    learned, forgotten = missing(after, before), missing(before, after)
    if not learned:
        return None
    if forgotten and auto_move_replacement_enabled(services.settings):
        return _translate(
            "pokemon_replaced_moves",
            "Your {main_pokemon_name} forgot {old_attack_name} and learned {new_attack_name}!",
            main_pokemon_name=display_name,
            old_attack_name=forgotten,
            new_attack_name=learned,
        )
    return _translate(
        "mainpokemon_learned_new_attack",
        "Your {main_pokemon_name} learned {new_attack_name} !",
        main_pokemon_name=display_name,
        new_attack_name=learned,
    )


def show_learned_moves(*messages):
    """Report automatic choices in the log and in one tooltip, on the GUI thread."""
    messages = [message for message in messages if message]
    if not messages:
        return
    if services.logger:
        for message in messages:
            services.logger.log("info", message)
    show_message("\n".join(messages), LEVEL_UP_COLOR)


def fit_new_moves(logger, display_name, attacks, new_attacks, *, pokemon=None):
    """Fill free slots, then choose automatically or ask once about the rest.

    Shared by the active Pokemon's level-up and XP Share recipients, so both
    get the same ``choose_moveset`` checklist instead of one prompt per move.

    Parameters
    ----------
    logger : ShowInfoLogger
        Logger for the learn / discard messages.
    display_name : str
        Name shown in the dialog and messages (nickname or localized name).
    attacks : list of str
        The moves the Pokemon knows now.
    new_attacks : list of str
        Newly available moves, in level order. Moves already known are skipped.
    pokemon : dict, optional
        Recipient record for automatic moveset selection.

    Returns
    -------
    list of str
        The moveset to store; equal to ``attacks`` when nothing was learned.
    """
    auto = auto_move_replacement_enabled(services.settings)
    if auto:
        chosen = auto_learn_moves(pokemon or {}, attacks, new_attacks)
        if chosen is not None:
            return chosen
    attacks = list(attacks)
    known = {_normalize_move_id(move) for move in attacks}
    new_attacks = [m for m in new_attacks if _normalize_move_id(m) not in known]
    if not new_attacks:
        return attacks

    # A legacy four-slot record may contain fewer than four actual moves.
    # If even the complete offered pool cannot fill four distinct slots, teach
    # it automatically instead of opening a dialog that can never confirm.
    if len(known) + len(new_attacks) < MAX_MOVES:
        unique = {}
        for move in attacks:
            unique.setdefault(_normalize_move_id(move), move)
        attacks = list(unique.values())

    while new_attacks and len(attacks) < MAX_MOVES:
        attacks.append(new_attacks.pop(0))
    if new_attacks and not auto:
        if _in_bulk_resolve():
            # Never pop a dialog while replaying a bulk backlog; the moves are
            # still reachable in the Pokémon PC.
            logger.log(
                "info",
                f"[Bulk Resolve] Discarded learning new moves {new_attacks} on {display_name}.",
            )
        else:
            attacks = _choose_moveset_or_keep(
                logger, display_name, attacks, new_attacks
            )
    return attacks


def _normalize_move_id(move):
    """Normalise a move id the way the move-evolution gate does.

    Parameters
    ----------
    move : str
        Raw move id or display name.

    Returns
    -------
    str
        Lower-cased id with spaces and hyphens removed.
    """
    return normalize_move_id(move)


def _collect_new_levelup_moves(name, attacks, start_level, end_level):
    """Gather the moves learned on each gained level, in level order.

    Parameters
    ----------
    name : str
        Lower-cased species name used for the learnset lookup.
    attacks : list of str
        Moves the Pokemon already knows; these are never offered again.
    start_level : int
        Level before the XP was applied (exclusive).
    end_level : int
        Level after the XP was applied (inclusive).

    Returns
    -------
    list of str
        Raw move ids not yet known, first occurrence kept, ascending by level.
    """
    known = {_normalize_move_id(m) for m in attacks}
    new_attacks = []
    for level in range(start_level + 1, end_level + 1):
        for move in get_levelup_move_for_pokemon(name, level):
            key = _normalize_move_id(move)
            if key not in known:
                known.add(key)
                new_attacks.append(move)
    return new_attacks


def _translate(key, fallback, **kwargs):
    """Translate ``key`` through ``services.translator`` when one is wired.

    Parameters
    ----------
    key : str
        Translation key from the ``lang/*_text.json`` files.
    fallback : str
        English template used headless or when the translator fails.
    **kwargs
        Placeholders substituted into the template.

    Returns
    -------
    str
    """
    translator = getattr(services, "translator", None)
    if translator is not None:
        try:
            return translator.translate(key, **kwargs)
        except Exception:
            pass
    return fallback.format(**kwargs)


def _apply_moveset_choice(attacks, new_attacks, chosen):
    """Validate a ``choose_moveset`` answer and lay it out slot by slot.

    Parameters
    ----------
    attacks : list of str
        The current (full) moveset that was offered.
    new_attacks : list of str
        The new candidates that were offered, in level order.
    chosen : object
        Whatever the presenter returned.

    Returns
    -------
    list of str or None
        Exactly the selected moves, with each retained move keeping its first
        slot in the first ``MAX_MOVES`` slots. Selected new moves fill vacancies
        in candidate order, followed by any selected current moves beyond those
        slots. None if ``chosen`` is not exactly ``MAX_MOVES`` distinct move
        identities from the offered pool.
    """
    if not isinstance(chosen, (list, tuple)):
        return None
    chosen = list(chosen)
    if len(chosen) != MAX_MOVES or not all(isinstance(m, str) for m in chosen):
        return None
    if not isinstance(attacks, (list, tuple)) or not isinstance(
        new_attacks, (list, tuple)
    ):
        return None
    offered = list(attacks) + list(new_attacks)
    if not all(isinstance(m, str) for m in offered) or not set(chosen) <= set(offered):
        return None
    selected = {_normalize_move_id(move): move for move in chosen}
    if len(selected) != MAX_MOVES:
        return None

    # A repeated stored move owns only its first slot. Reserve all retained
    # slots before filling holes, so a new move cannot displace a later one.
    remaining = set(selected)
    result = [None] * MAX_MOVES
    for slot, move in enumerate(attacks[:MAX_MOVES]):
        key = _normalize_move_id(move)
        if key in remaining:
            result[slot] = selected[key]
            remaining.remove(key)

    incoming = []
    for move in list(new_attacks) + list(attacks):
        key = _normalize_move_id(move)
        if key in remaining:
            incoming.append(selected[key])
            remaining.remove(key)
    incoming = iter(incoming)
    return [next(incoming) if move is None else move for move in result]


def _choose_moveset_or_keep(logger, display_name, attacks, new_attacks):
    """Ask the presenter for a moveset; on cancel, error or bad answer keep ``attacks``.

    Parameters
    ----------
    logger : ShowInfoLogger
        Logger for the outcome message.
    display_name : str
        Capitalised Pokemon name for messages and the dialog.
    attacks : list of str
        The current (full) moveset.
    new_attacks : list of str
        New candidates that found no free slot.

    Returns
    -------
    list of str
        The moveset to store.
    """
    try:
        chosen = services.ui.choose_moveset(display_name, attacks, new_attacks)
    except Exception as error:
        # The reward is still saved by the caller; only the prompt is lost.
        logger.log(
            "error",
            f"Moveset prompt failed for {display_name}: {error}; keeping current moves.",
        )
        return attacks
    if chosen is None:
        logger.log(
            "info",
            f"{display_name} did not learn {new_attacks}; the Pokémon PC can teach them later.",
        )
        return attacks
    applied = _apply_moveset_choice(attacks, new_attacks, chosen)
    if applied is None:
        logger.log(
            "warning",
            f"Ignoring invalid moveset choice {chosen!r} for {display_name}; keeping current moves.",
        )
        return attacks
    logger.log("info", f"Selected moves for {display_name}: {applied}")
    return applied


def find_trainer_rank(highest_level, trainer_level):
    """
    Determines the Pokémon rank based on the player's achievements like Pokémon caught (from Pokedex),
    highest level Pokémon, trainer XP, trainer level, shiny Pokémon count, and badges.

    Args:
    highest_level (int): The highest level Pokémon the player owns.
    trainer_level (int): The level of the trainer.

    Returns:
    str: The Pokémon rank (Grand Champion, Champion, Elite, Veteran, Rookie, etc.).
    """
    try:
        # Count the amount of Pokémon caught based on the Pokedex
        caught_pokemon = services.db.execute(
            "SELECT COUNT(DISTINCT pokedex_id) FROM captured_pokemon"
        ).fetchone()[0]

        # Count the number of shiny Pokémon
        shiny_pokemon_count = services.db.get_shiny_count()

        # Count badges
        badge_count = len(get_achieved_badges())

        # Determine rank based on achievements
        if (
            caught_pokemon >= 900
            and highest_level >= 99
            and trainer_level >= 100
            and shiny_pokemon_count >= 50
        ):
            rank = "Legendary Trainer"
        elif (
            caught_pokemon >= 800
            and highest_level >= 95
            and trainer_level >= 80
            and shiny_pokemon_count >= 25
        ):
            rank = "Grand Champion"
        elif (
            caught_pokemon >= 700
            and highest_level >= 90
            and trainer_level >= 70
            and shiny_pokemon_count >= 20
        ):
            rank = "Champion"
        elif (
            caught_pokemon >= 600
            and highest_level >= 80
            and trainer_level >= 60
            and shiny_pokemon_count >= 10
            and badge_count >= 8
        ):
            rank = "Master Trainer"
        elif (
            caught_pokemon >= 500
            and highest_level >= 75
            and trainer_level >= 50
            and shiny_pokemon_count >= 5
            and badge_count > 6
        ):
            rank = "Elite"
        elif (
            caught_pokemon >= 400
            and highest_level >= 70
            and trainer_level >= 45
            and shiny_pokemon_count >= 3
            and badge_count > 5
        ):
            rank = "Elite Trainer"
        elif (
            caught_pokemon >= 350
            and highest_level >= 60
            and trainer_level >= 40
            and shiny_pokemon_count >= 2
            and badge_count > 4
        ):
            rank = "Advanced Trainer"
        elif (
            caught_pokemon >= 300
            and highest_level >= 50
            and trainer_level >= 30
            and shiny_pokemon_count > 0
            and badge_count > 3
        ):
            rank = "Veteran"
        elif (
            caught_pokemon >= 250
            and highest_level >= 40
            and trainer_level >= 20
            and shiny_pokemon_count > 0
        ):
            rank = "Skilled Trainer"
        elif caught_pokemon >= 150 and highest_level >= 30 and trainer_level >= 10:
            rank = "Rookie"
        else:
            rank = "Novice Trainer"  # Default rank for beginners

        return rank

    except FileNotFoundError:
        print("Error: One of the files (Pokedex or MyPokemon) could not be found.")
        return "Unknown Rank"


def _grant_xp_to_pokemon(
    logger,
    settings_obj,
    evo_window,
    individual_id,
    exp,
    *,
    deferred_prompts=None,
):
    """Apply XP and uncapped friendship to one stored Pokémon by individual_id.

    Save level-ups and rewards before evolution prompts. Shared by both
    XP Share modes below (classic grants this to one chosen holder; ORAS
    grants it to every other team member). When ``deferred_prompts`` is a list,
    move-learning and evolution checks are appended to it instead of running
    immediately so callers can finish saving other rewards before any dialog
    opens. Returns False if the Pokémon no longer exists (released/traded
    since it was selected/added to the team), True otherwise."""
    from ..business import update_saved_cp

    db = services.db
    db_identity = db.identity_token()
    remove_level_cap = settings_obj.get("misc.remove_level_cap")

    msg = ""
    evolution_triggered = False

    # Zero rewards do not write or trigger friendship/evolution.
    if exp <= 0:
        return db.get_pokemon(individual_id) is not None
    # Serialize the reward itself as well as the later moveset patch. No modal
    # may open inside this transaction.
    with db.pokemon_reward_transaction(
        individual_id, expected_db_identity=db_identity
    ) as pokemon:
        if pokemon is None:
            return False
        current_level = int(pokemon["level"])  # MODIFIED: Use local variable for level

        def at_level_cap(level):
            return not remove_level_cap and level >= 100

        if at_level_cap(current_level):
            # Freeze XP at the cap; the reward still earns friendship below.
            exp = 0
            current_xp = pokemon.get("xp") or pokemon.get("stats", {}).get("xp", 0)
        else:
            if pokemon.get("held_item") == "lucky-egg":
                exp = int(exp * 1.5)  # Multiply by 1.5 if pokemon holds lucky egg
                msg += f"{pokemon['name']}'s Lucky Egg boosts its XP gained!\n"
            current_xp = pokemon.get("xp") or pokemon.get("stats", {}).get("xp", 0)
        growth_rate = pokemon[
            "growth_rate"
        ]  # MODIFIED: Use local variable for growth rate
        experience_needed = int(
            find_experience_for_level(growth_rate, current_level, remove_level_cap)
        )  # MODIFIED: Pre-calculate needed XP
        evo_id = None  # Initialize variable

        levels_gained = 0
        logger.log("info", "Running XP share function")
        if not at_level_cap(current_level):
            if experience_needed > exp + current_xp:
                pokemon["xp"] = current_xp + exp
            else:
                while exp + current_xp > experience_needed:
                    if remove_level_cap or current_level < 100:
                        if levels_gained >= 10:
                            logger.log(
                                "error",
                                f"XP Share level-up loop exceeded safety cap of 10 for {pokemon['name']}",
                            )
                            exp = max(0, experience_needed - 1)
                            current_xp = 0
                            break
                        levels_gained += 1
                        current_level += 1
                        exp = exp + current_xp - experience_needed
                        current_xp = 0
                        experience_needed = int(
                            find_experience_for_level(
                                growth_rate, current_level, remove_level_cap
                            )
                        )  # MODIFIED: Recalculate needed XP
                        msg += f"XP increased for {pokemon['name']} with level {current_level} and XP {exp}\n"
                    else:
                        break
                pokemon["level"] = current_level
                # The loop folds current_xp into exp on its first pass only; an
                # exact threshold hit runs it zero times, so the stored progress
                # still has to be carried over here.
                pokemon["xp"] = 0 if exp < 0 else exp + current_xp
                if levels_gained > 0:
                    # Levelling up fully heals the Pokemon to its new max HP.
                    # _derived_max_hp, not _pokemon_max_hp: the latter falls back
                    # to stats.hp, which legacy saves used for *base* HP.
                    new_max_hp = db._derived_max_hp(pokemon)
                    if new_max_hp is not None:
                        pokemon["current_hp"] = int(new_max_hp)
                        pokemon.pop("hp", None)
                        if (
                            str(pokemon.get("battle_status") or "").strip().lower()
                            == "fainted"
                        ):
                            pokemon["battle_status"] = "fighting"

        # Passive XP Share earns less friendship than battling; neither is capped.
        friendship_gain = random.randint(1, 2)
        if pokemon.get("held_item") == "soothe-bell":
            friendship_gain = int(friendship_gain * 1.5)
        pokemon["friendship"] = pokemon.get("friendship", 0) + friendship_gain

        update_saved_cp(pokemon)

    def _finish_grant():
        nonlocal msg, pokemon, evolution_triggered
        if services.db is not db or db.identity_token() != db_identity:
            return True

        def _load_matching_pokemon(expected_id, expected_name):
            from ..pyobj.database_manager import canonical_pokemon_name

            fresh = db.get_pokemon(individual_id)
            if not isinstance(fresh, dict):
                return None
            if (
                str(fresh.get("individual_id")) != str(individual_id)
                or fresh.get("id") != expected_id
                or canonical_pokemon_name(fresh.get("name"))
                != canonical_pokemon_name(expected_name)
            ):
                return None
            return fresh

        expected_id = pokemon.get("id")
        expected_name = pokemon.get("name")
        if deferred_prompts is not None:
            fresh = _load_matching_pokemon(expected_id, expected_name)
            if fresh is None:
                return False
            pokemon = fresh

        fresh_level = pokemon.get("level")
        if (
            levels_gained > 0
            and isinstance(fresh_level, int)
            and not isinstance(fresh_level, bool)
            and fresh_level >= current_level
        ):
            try:
                _learn_levelup_moves(
                    logger, pokemon, current_level - levels_gained, current_level
                )
            except Exception as error:
                logger.log(
                    "error",
                    f"XP Share move learning failed for {individual_id}: {error}",
                )
            if services.db is not db or db.identity_token() != db_identity:
                return True
            pokemon = _load_matching_pokemon(expected_id, expected_name)
            if pokemon is None:
                return False

        # Check for evolution
        evo_id = check_evolution_for_pokemon(
            pokemon["individual_id"],
            pokemon["id"],
            pokemon["level"],
            evo_window,
            pokemon.get("everstone", False),
            pokemon.get("evolution_rejected", False),
            current_attacks=pokemon.get("attacks"),
            gender=pokemon.get("gender"),
            nature=pokemon.get("nature"),
        )

        if evo_id is not None:
            evo_disp_name = return_name_for_id(evo_id)
            evo_disp_name = (
                get_pretty_name_for_name(evo_disp_name)
                if evo_disp_name
                else str(evo_id)
            )
            msg += f"{get_pretty_name_for_name(pokemon['name'])} is about to evolve to {evo_disp_name} at level {pokemon['level']}"
            evolution_triggered = True

        # Secondary friendship/time-of-day evolution check. Only fires if the level
        # check above did not already prompt an evolution (avoids double-prompting).
        if not evolution_triggered and evo_window is not None:
            try:
                friendship_evo_id = check_friendship_evolution_for_pokemon(
                    pokemon["individual_id"],
                    pokemon["id"],
                    evo_window,
                    pokemon.get("everstone", False),
                    pokemon.get("friendship", 0),
                    pokemon.get("evolution_rejected", False),
                    # Both values are already loaded in `pokemon`; passing them
                    # avoids a synchronous DB read on the XP-share review path.
                    attacks=pokemon.get("attacks"),
                    pokemon_defeated=pokemon.get("pokemon_defeated", 0),
                    gender=pokemon.get("gender"),
                )
            except RuntimeError as error:
                # A deleted Qt window cannot prompt, but its recipient's reward is
                # already committed. Continue distributing ORAS rewards to the
                # rest of the team; a later victory can offer this evolution again.
                logger.log(
                    "error",
                    f"XP Share evolution prompt failed for {individual_id}: {error}",
                )
                return True
            if friendship_evo_id is not None:
                friendship_evo_name = return_name_for_id(friendship_evo_id)
                friendship_evo_name = (
                    get_pretty_name_for_name(friendship_evo_name)
                    if friendship_evo_name
                    else str(friendship_evo_id)
                )
                msg += evo_window.translator.translate(
                    "pokemon_about_to_evolve_friendship",
                    main_pokemon_name=get_pretty_name_for_name(pokemon["name"]),
                    evo_pokemon_name=friendship_evo_name,
                )
                evolution_triggered = True

        logger.log("info", f"{msg}")
        return True

    if deferred_prompts is not None:
        deferred_prompts.append(_finish_grant)
        return True
    return _finish_grant()


def xp_share_gain_exp(
    logger,
    settings_obj,
    evo_window,
    main_pokemon_id,
    exp,
    xp_share_individual_id,
    *,
    deferred_prompts=None,
):
    """Grant XP Share's cut of ``exp``. Two modes, picked by
    ``trainer.xp_share_mode`` (default "classic" — never silently changes
    behavior for existing saves):

    * "classic" (pre-Gen-6 item behavior): one chosen holder Pokémon
      (``xp_share_individual_id``) splits ``exp`` 50/50 with the active
      Pokémon — both are reduced.
    * "oras" (Gen 6+ Key Item behavior): the active Pokémon keeps its FULL,
      un-reduced experience, and EVERY other Pokémon on the active team also
      earns that same full amount, as if each had battled too — no holder to
      choose, XP Share is just "on" for the whole team.

    When ``deferred_prompts`` is a list, each recipient's move-learning and
    evolution checks are appended to it instead of running immediately.

    Returns the amount the ACTIVE Pokémon should be credited.
    """
    mode = settings_obj.get("trainer.xp_share_mode", "classic")

    if mode == "oras":
        db = services.db
        try:
            db_identity = db.identity_token()
            team_rows = db.get_team() or []
        except Exception:
            team_rows = []
        for row in team_rows:
            if services.db is not db or db.identity_token() != db_identity:
                break
            ind_id = row.get("individual_id")
            if not ind_id or ind_id == main_pokemon_id:
                continue
            _grant_xp_to_pokemon(
                logger,
                settings_obj,
                evo_window,
                ind_id,
                exp,
                deferred_prompts=deferred_prompts,
            )
        return exp  # the active Pokémon's own, full, unreduced share

    # --- classic mode ---
    if not xp_share_individual_id or xp_share_individual_id == main_pokemon_id:
        return exp

    holder = services.db.get_pokemon(xp_share_individual_id)
    if holder is None:
        # The XP-Share target may have been released or traded away since it
        # was selected, leaving a dangling individual_id in settings. Clear
        # the stale setting. Nobody shares, so the active Pokémon gets it all.
        settings_obj.set("trainer.xp_share", None)
        logger.log("info", "XP Share target no longer exists; cleared the setting.")
        return exp
    if why_locked(holder, services.db):
        return exp

    original_exp = int(exp * 0.5)
    half_exp = int(exp * 0.5)
    _grant_xp_to_pokemon(
        logger,
        settings_obj,
        evo_window,
        xp_share_individual_id,
        half_exp,
        deferred_prompts=deferred_prompts,
    )
    return original_exp
