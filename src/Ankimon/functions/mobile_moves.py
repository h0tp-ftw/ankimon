"""Recover level-up choices after mobile battles commit or a profile reopens."""

import threading

from ..events import events
from ..move_names import normalize_move_id
from ..services import services


def _warn(message):
    if services.logger:
        services.logger.log("warning", message)


def schedule_mobile_moves(db):
    """Wait for startup, sync progress and other modal dialogs to finish."""
    from ..background_ops import call_when_anki_idle

    try:
        if services.db is not db or not db.has_pending_mobile_moves():
            return
        identity = db.identity_token()
        call_when_anki_idle(
            lambda: offer_mobile_moves(db, identity), "mobile level-up moves"
        )
    except Exception as error:
        # Never report a committed battle as failed if the GUI is closing.
        _warn(f"Could not schedule mobile move choices: {error}")


def _choose_moves(pokemon, moves):
    """Resolve pending moves using the preference in effect at recovery."""
    from .auto_move_replacement import (
        MAX_MOVES,
        auto_move_replacement_enabled,
        saved_moves,
    )
    from .trainer_functions import _apply_moveset_choice, auto_learn_moves

    original = saved_moves(pokemon)
    if original is None:
        raise ValueError("Unreadable saved moveset")
    # Read the live preference in case it changed while these choices waited.
    if auto_move_replacement_enabled(services.settings):
        chosen = auto_learn_moves(pokemon, original, moves)
        if chosen is None:
            # Settling would throw the offers away. They wait instead.
            raise ValueError("No automatic choice could be made")
        return chosen if chosen != original else None

    # Legacy saves can occupy multiple slots with spellings of the same move.
    attacks, new = [], []
    seen = set()
    for source, target in ((original, attacks), (moves, new)):
        for move in source:
            key = normalize_move_id(move)
            if key not in seen:
                seen.add(key)
                target.append(move)
    if not new:
        return None
    free = max(0, MAX_MOVES - len(attacks))
    attacks.extend(new[:free])
    remaining = new[free:]
    if remaining:
        from .pokedex_functions import saved_pokemon_name

        name = saved_pokemon_name(pokemon)
        chosen = services.ui.choose_moveset(name, attacks, remaining)
        if chosen is not None:
            attacks = _apply_moveset_choice(attacks, remaining, chosen)
            if attacks is None:
                raise ValueError("Invalid mobile moveset choice")
    return attacks if attacks != original else None


def _offer_recipient(db, identity, rows, same_save):
    from .auto_move_replacement import auto_move_replacement_enabled, saved_moves
    from .trainer_functions import learned_moves_message, show_learned_moves

    individual_id = rows[0]["individual_id"]
    pokemon_id = rows[0]["pokemon_id"]
    # A concurrent edit invalidates the offer. Try once with the new moveset,
    # then leave the choices pending if the record keeps changing.
    automatic = auto_move_replacement_enabled(services.settings)
    for _ in range(2):
        with db.mobile_move_connection() as conn:
            if not same_save() or conn.in_transaction:
                return False
            pokemon = db.get_pokemon(individual_id)
        attacks = None
        if pokemon and str(pokemon.get("id")) == pokemon_id:
            attacks = _choose_moves(pokemon, [row["move"] for row in rows])
        if not same_save():
            return False
        if not db.settle_mobile_moves(
            rows,
            pokemon,
            attacks,
            expected_db_identity=identity,
            automatic=automatic,
        ):
            continue
        if attacks is not None:
            main = services.main_pokemon
            if (
                main is not None
                and str(main.individual_id) == individual_id
                and str(main.id) == pokemon_id
            ):
                main.attacks = list(attacks)
            events.emit("moves_changed", individual_id=individual_id, attacks=attacks)
            try:
                from ..singletons import notify_stats_changed

                notify_stats_changed()
            except Exception:
                pass  # An open Ankimon window shows the moves at its next refresh.
            if automatic:
                from .pokedex_functions import saved_pokemon_name

                show_learned_moves(
                    learned_moves_message(
                        saved_pokemon_name(pokemon), saved_moves(pokemon), attacks
                    )
                )
        return attacks is not None
    _warn(f"Mobile moves still pending for {individual_id}: moveset changed")
    return False


def offer_mobile_moves(db, identity):
    """Read each recipient afresh. No database lock spans a modal event loop."""
    from .. import utils

    if threading.current_thread() is not threading.main_thread():
        return
    if services.ui is None or getattr(services, "_offering_mobile_moves", False):
        return
    generation = getattr(services, "_background_generation", 0)

    def same_save():
        return (
            services.db is db
            and db.identity_token() == identity
            and getattr(services, "_background_generation", 0) == generation
            and services._offering_mobile_moves
        )

    settled = []
    services._offering_mobile_moves = True
    try:
        if not same_save() or getattr(utils, "in_bulk_resolve", False):
            return
        groups = {}
        for row in db.get_pending_mobile_moves():
            key = (row["individual_id"], row["pokemon_id"])
            groups.setdefault(key, []).append(row)
        for (individual_id, _), rows in groups.items():
            if not same_save():
                return
            try:
                if _offer_recipient(db, identity, rows, same_save):
                    settled.append(individual_id)
            except Exception as error:
                _warn(f"Mobile moves still pending for {individual_id}: {error}")
    except Exception as error:
        _warn(f"Could not read pending mobile moves: {error}")
    finally:
        services._offering_mobile_moves = False
    if (
        settled
        and services.db is db
        and db.identity_token() == identity
        and getattr(services, "_background_generation", 0) == generation
        and not getattr(utils, "in_bulk_resolve", False)
    ):
        from .mobile_sync import _EvolutionCheck, _enqueue_evolution_checks
        from .mobile_undo import current_mobile_action

        action = current_mobile_action(db)
        _enqueue_evolution_checks(
            [_EvolutionCheck(db, identity, cid, action) for cid in settled]
        )
