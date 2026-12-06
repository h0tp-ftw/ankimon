"""Helpers for persistence and readiness of condition-based evolutions."""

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


def _normalize_move_id(move_name):
    return "".join(
        character
        for character in str(move_name).lower()
        if character.isalnum()
    )


def record_stantler_move_uses(db, individual_id, uses):
    """Increment the stored Stantler under write intent, alongside other rewards."""
    if uses <= 0:
        return None
    with db.pokemon_reward_transaction(individual_id) as record:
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
    count = record_stantler_move_uses(db, individual_id, 1)
    if count is not None:
        pokemon.evo_condition = count
    return count
