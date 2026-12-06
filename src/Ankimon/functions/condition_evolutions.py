"""Helpers for persistence and readiness of condition-based evolutions."""

import sqlite3
import time

from ..services import services

STANTLER_ID = 234
STANTLER_MOVE_ID = "psyshieldbash"
STANTLER_MOVE_USE_REQUIREMENT = 20


def move_use_requirement_text(pokemon, target_data, required_uses, active_region):
    """Describe the outstanding move uses or travel needed for this evolution."""
    from .pokedex_functions import safe_int

    raw_count = (
        pokemon.get("evo_condition") if isinstance(pokemon, dict)
        else getattr(pokemon, "evo_condition", None)
    )
    current_uses = max(0, safe_int(raw_count))
    remaining = required_uses - current_uses
    if remaining > 0:
        unit = "time" if remaining == 1 else "times"
        return (
            f"Need to use {target_data['evoMove']} {remaining} more {unit} "
            f"to evolve (current: {current_uses}/{required_uses})"
        )

    region = target_data.get("evoRegion")
    if region and region.casefold() != (active_region or "").casefold():
        return f"Bring {target_data['prevo']} to {region}!"
    return ""


def record_stantler_move_uses(db, individual_id, uses, *, expected_db_identity=None):
    """Increment the stored Stantler under write intent, alongside other rewards."""
    if uses <= 0:
        return None
    with db.pokemon_reward_transaction(
        individual_id, expected_db_identity=expected_db_identity
    ) as record:
        if record is None:
            return None
        try:
            stored_id = int(record.get("id"))
        except (TypeError, ValueError, OverflowError):
            stored_id = 0
        if stored_id != STANTLER_ID:
            return None

        raw_count = record.get("evo_condition")
        if raw_count is None:
            raw_count = 0
        if isinstance(raw_count, bool):
            raise ValueError("Stantler evo_condition must be a non-negative integer")
        try:
            count = int(raw_count)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(
                "Stantler evo_condition must be a non-negative integer"
            ) from exc
        if count < 0:
            raise ValueError("Stantler evo_condition must be a non-negative integer")

        count += uses
        record["evo_condition"] = count
        return count


# Owned by the review thread. A busy save needs only one worker per individual.
_queued_uses = {}


def queue_stantler_move_use(db, identity, individual_id, on_threshold):
    key = (db, identity, individual_id)
    if key in _queued_uses:
        _queued_uses[key] += 1
        return
    _queued_uses[key] = 1

    def submit():
        uses = _queued_uses[key]
        _queued_uses[key] = 0

        def persist():
            while services.db is db and db.identity_token() == identity:
                try:
                    return record_stantler_move_uses(
                        db, individual_id, uses, expected_db_identity=identity
                    )
                except sqlite3.OperationalError as error:
                    if "locked" not in str(error).lower() and "busy" not in str(error).lower():
                        raise
                    # SQLite already waited on this worker. Leave the GUI free
                    # and reacquire a lease against the original save on retry.
                    time.sleep(0.1)
            return None

        def completed(count):
            try:
                main = services.main_pokemon
                if (count is not None and services.db is db and db.identity_token() == identity
                        and main is not None and main.individual_id == individual_id
                        and main.id in (STANTLER_ID, str(STANTLER_ID))):
                    main.evo_condition = max(count, main.evo_condition or 0)
                    if count - uses < STANTLER_MOVE_USE_REQUIREMENT <= count:
                        on_threshold(identity, individual_id)
            finally:
                if _queued_uses[key] and count is not None:
                    submit()
                else:
                    del _queued_uses[key]

        def failed(error):
            _queued_uses.pop(key, None)
            services.logger.log("error", f"Could not record Stantler move use: {error}")

        try:
            services.ui.run_background(persist, completed, failed)
        except Exception as error:
            failed(error)

    submit()
