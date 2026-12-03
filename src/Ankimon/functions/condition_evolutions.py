"""Helpers for persistence and readiness of condition-based evolutions."""

from ..services import services

STANTLER_ID = 234
STANTLER_MOVE_ID = "psyshieldbash"
STANTLER_MOVE_USE_REQUIREMENT = 20


def apply_condition_evolution_readiness(pokemon, readiness):
    """Apply data-driven move-use requirements to an evolution readiness result."""
    if not isinstance(readiness, dict) or readiness.get("evo_id") is None:
        return readiness

    from .pokedex_functions import _load_pokedex_cache, safe_int, search_pokedex_by_id

    target_name = search_pokedex_by_id(readiness["evo_id"])
    target_data = _load_pokedex_cache().get(target_name)
    if not target_data or target_data.get("evoType") != "levelMove":
        return readiness

    required_uses = safe_int(target_data.get("evoMoveUses"))
    required_move = target_data.get("evoMove")
    if required_uses <= 0 or not required_move:
        return readiness

    if isinstance(pokemon, dict):
        current_uses = safe_int(pokemon.get("evo_condition", 0))
    else:
        current_uses = safe_int(getattr(pokemon, "evo_condition", 0))
    current_uses = max(0, current_uses)
    remaining_uses = max(0, required_uses - current_uses)

    required_region = target_data.get("evoRegion")
    active_region = (
        services.settings.get("misc.active_region") if services.settings else None
    )
    region_ok = (
        not required_region
        or str(required_region).strip().casefold()
        == str(active_region or "").strip().casefold()
    )

    condition_text = ""
    current_status = str(readiness.get("status_text") or "")
    has_higher_priority_gate = (
        current_status == "Everstone prevents evolution"
        or current_status.startswith("Needs to be ")
        or "gender requirement" in current_status
    )
    if not has_higher_priority_gate and remaining_uses:
        use_label = "time" if remaining_uses == 1 else "times"
        region_text = f" in {required_region}" if required_region else ""
        condition_text = (
            f"Need to use {required_move} {remaining_uses} more {use_label}"
            f"{region_text} to evolve (current: {current_uses}/{required_uses})"
        )
    elif not has_higher_priority_gate and not region_ok:
        if isinstance(pokemon, dict):
            pokemon_name = pokemon.get("name")
            pokemon_id = pokemon.get("id")
        else:
            pokemon_name = getattr(pokemon, "name", None)
            pokemon_id = getattr(pokemon, "id", None)
        source_name = (
            target_data.get("prevo")
            or pokemon_name
            or search_pokedex_by_id(pokemon_id)
            or "Pokémon"
        )
        condition_text = f"Bring {str(source_name).title()} to {required_region}!"

    result = dict(readiness)
    move_not_known = current_status == f"Needs to learn {required_move} to evolve"
    result["ready"] = region_ok and remaining_uses == 0 and (
        bool(readiness.get("ready")) or move_not_known
    )
    result["condition_status_text"] = condition_text
    if condition_text:
        result["status_text"] = condition_text
    elif move_not_known and result["ready"]:
        result["status_text"] = (
            "Evolution rejected — tap Evolve now to override"
            if result.get("rejected")
            else f"Ready to evolve into {result.get('evo_name') or 'the next form'}!"
        )
    return result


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
