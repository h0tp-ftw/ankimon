"""Persistence helpers for evolutions gated by move usage."""

from ..services import services

STANTLER_ID = 234
STANTLER_MOVE_ID = "psyshieldbash"
STANTLER_MOVE_USE_REQUIREMENT = 20


def _normalize_move_id(move_name):
    return "".join(
        character
        for character in str(move_name).lower()
        if character.isalnum()
    )


def record_stantler_move_use(pokemon, move_name):
    """Persist one successful Psyshield Bash use for this Stantler instance."""
    try:
        pokemon_id = int(getattr(pokemon, "id", 0))
    except (TypeError, ValueError):
        return None
    if (
        pokemon_id != STANTLER_ID
        or _normalize_move_id(move_name) != STANTLER_MOVE_ID
    ):
        return None

    individual_id = getattr(pokemon, "individual_id", None)
    if not individual_id:
        raise ValueError("Stantler is missing its individual_id")

    db = services.db
    if db is None:
        raise RuntimeError("Cannot record Stantler move use without a database")
    record = db.get_pokemon(individual_id)
    if not isinstance(record, dict):
        raise LookupError(f"Stantler {individual_id} is missing from captured_pokemon")
    if str(record.get("individual_id")) != str(individual_id):
        raise ValueError(f"Pokemon record does not match individual_id {individual_id}")
    try:
        stored_id = int(record.get("id"))
    except (TypeError, ValueError):
        stored_id = 0
    if stored_id != STANTLER_ID:
        return None

    raw_count = record.get("evo_condition", 0)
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

    count += 1
    record["evo_condition"] = count
    if not db.save_pokemon(record):
        raise RuntimeError(f"Could not save Stantler {individual_id} move use")

    pokemon.evo_condition = count
    return count
