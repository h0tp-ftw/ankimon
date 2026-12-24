"""Evolutions counted in battle: landing a move N times, or losing HP.

pokedex.json marks them on the evolved species with ``evoMove`` and
``evoMoveUses`` (Stantler -> Wyrdeer: Psyshield Bash, 20 times). Each
individual keeps its running count in its saved record as ``evo_condition``.

The database owns that count. Desktop turns and mobile replays only ever add
to it (``AnkimonDB.add_pokemon_evo_condition`` / ``add_move_uses``), a
whole-record save never lowers it for the same species, and counting stops
once the requirement is met. ``PokemonObject.evo_condition`` is a cache of the
saved value; a use a busy database refused waits here until the next turn.

Galarian Yamask uses the same count for ``evoHpLost``: it is 1 once the Pokémon
has lost that much HP in one battle without fainting (``record_hp_lost``).

What counts as one use
----------------------
A turn counts when the player's Pokémon lands the move. A damaging move has to
hit: a miss, a Protect, or an immunity does not count. A turn on which the
Pokémon never got to move does not count either: a flinch, sleep, freeze, full
paralysis, fainting first, or a two-turn move's charging turn.

Wyrdeer exists only through Legends: Arceus ("use Agile Style Psyshield Bash
20 times"). Guides for that game count successful hits only (GameRant: the
"Can Evolve" message appears "after the 20th successful hit"), and Legends: Z-A
says outright that the move "needs to successfully land on a target in order to
be counted" (Bulbapedia, Move-based Evolution). Scarlet/Violet's Rage Fist rule
instead counts every use that spends PP, misses included. The Legends rule is
the default, since this evolution exists only there; the
``evolution.count_missed_move_uses`` setting switches to the more forgiving
Scarlet/Violet rule (``misses_count``). Every game excludes a move that was
prevented, so both rules do. Ankimon has no move styles, so "Agile Style" is
not modelled. The engine reports each turn's facts in
``battle_info["user_move_used"]`` and ``["user_move_landed"]`` (see
``poke_engine_hooks``).
"""

from typing import NamedTuple, Optional

from ..services import services


class MoveUseEvolution(NamedTuple):
    move: str  # normalized move id, e.g. "psyshieldbash"; "" for lost HP
    uses: int


def _normalize(name) -> str:
    return "".join(char for char in str(name).lower() if char.isalnum())


def _count(value) -> int:
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def move_use_evolution(species_id) -> Optional[MoveUseEvolution]:
    """The move-use evolution this species can take, if it has one."""
    from .pokedex_functions import _load_pokedex_cache, safe_int, search_pokedex_by_id

    pokedex = _load_pokedex_cache()
    species = pokedex.get(search_pokedex_by_id(species_id)) or {}
    for name in species.get("evos") or ():
        target = pokedex.get(_normalize(name)) or {}
        uses = safe_int(target.get("evoMoveUses"))
        if uses > 0 and target.get("evoMove"):
            return MoveUseEvolution(_normalize(target["evoMove"]), uses)
        if safe_int(target.get("evoHpLost")) > 0:
            return MoveUseEvolution("", 1)
    return None


def tracked_move(species_id) -> Optional[str]:
    """The move whose uses the battle engine should report for this species."""
    evolution = move_use_evolution(species_id)
    return (evolution.move or None) if evolution is not None else None


def misses_count() -> bool:
    """The forgiving rule (``evolution.count_missed_move_uses``, off by default).

    Off: the lore-accurate Legends: Arceus rule, only a landed move counts.
    On: the Scarlet/Violet rule, every use counts, misses included. Either way
    a turn on which the Pokémon never got to move does not count.
    """
    settings = services.settings
    return settings is not None and settings.get("evolution.count_missed_move_uses", False) is True


def counts_as_use(species_id, battle_info) -> Optional[MoveUseEvolution]:
    """The evolution a simulated turn counts toward, if the turn counts.

    ``battle_info`` is the first item ``simulate_battle_with_poke_engine``
    returns when it was given ``track_move`` (see the module docstring).
    """
    evolution = move_use_evolution(species_id)
    counted = "user_move_used" if misses_count() else "user_move_landed"
    if (
        evolution is None
        or not evolution.move
        or not isinstance(battle_info, dict)
        or battle_info.get("user_move") != evolution.move
        or not battle_info.get(counted)
    ):
        return None
    return evolution


# Uses a busy database refused, as {(save file, individual_id): (species, uses)}.
# Only the GUI thread's review turns add to it.
_unsaved = {}


def _unsaved_key(individual_id, db=None):
    db = services.db if db is None else db
    return (str(getattr(db, "db_path", "")), individual_id)


def recorded_move_uses(individual_id, stored) -> int:
    """A saved count plus any uses still waiting for the database."""
    entry = _unsaved.get(_unsaved_key(individual_id))
    return _count(stored) + (entry[1] if entry else 0)


def shown_count(pokemon) -> int:
    """The uses ``pokemon`` has made, including any not saved yet."""
    return recorded_move_uses(
        getattr(pokemon, "individual_id", None), getattr(pokemon, "evo_condition", None)
    )


def move_use_evolution_due(pokemon) -> bool:
    """Whether ``pokemon`` has landed its evolution move often enough."""
    evolution = move_use_evolution(pokemon.id)
    return evolution is not None and shown_count(pokemon) >= evolution.uses


def _save_uses(individual_id, species_id, uses, evolution):
    """Add ``uses`` without waiting; the saved count, None, or False if refused."""
    try:
        return services.db.add_pokemon_evo_condition(
            individual_id, species_id, uses, limit=evolution.uses
        )
    except Exception as error:
        services.logger.log("error", f"Could not save move-use progress: {error}")
        return None


def record_move_use(pokemon, battle_info) -> bool:
    """Count this turn toward ``pokemon``'s move-use evolution, if it counts.

    Never waits on a busy save: a refused use is kept and added by the next
    turn (``flush_unsaved_move_uses``). Returns True when this use completed
    the requirement.
    """
    evolution = counts_as_use(pokemon.id, battle_info)
    return evolution is not None and _record_use(pokemon, evolution)


def hp_loss_needed(species_id) -> int:
    """The HP this species must lose in one battle to evolve, or 0."""
    from .pokedex_functions import (
        _load_pokedex_cache,
        evolution_target,
        safe_int,
        search_pokedex_by_id,
    )

    pokedex = _load_pokedex_cache()
    for name in (pokedex.get(search_pokedex_by_id(species_id)) or {}).get("evos") or ():
        needed = safe_int((evolution_target(pokedex, name) or {}).get("evoHpLost"))
        if needed > 0:
            return needed
    return 0


def add_hp_lost(lost, hp_left, battle_info) -> int:
    """The HP lost in this battle after one more turn; a faint starts over."""
    if hp_left <= 0:
        return 0
    for inst in battle_info.get("instructions") or ():
        # Life Orb, Rough Skin and others take HP as negative healing, and Pain
        # Split heals with negative damage. Healing gives none back.
        if inst[0:2] == ["damage", "user"]:
            lost += max(0, int(inst[2]))
        elif inst[0:2] == ["heal", "user"]:
            lost += max(0, -int(inst[2]))
    return lost


def record_hp_lost(pokemon, lost) -> bool:
    """Save that ``pokemon`` survived losing ``lost`` HP this battle, if enough.

    Returns True when this completed the requirement.
    """
    needed = hp_loss_needed(pokemon.id)
    if not needed or lost < needed:
        return False
    return _record_use(pokemon, move_use_evolution(pokemon.id))


def _record_use(pokemon, evolution) -> bool:
    """Add one to the saved count; True when that completed the requirement."""
    before = shown_count(pokemon)
    if before >= evolution.uses:
        return False  # Counting stops once the evolution is due.
    key = _unsaved_key(pokemon.individual_id)
    uses = _unsaved.pop(key, (None, 0))[1] + 1
    saved = _save_uses(pokemon.individual_id, pokemon.id, uses, evolution)
    if saved is False:
        _unsaved[key] = (pokemon.id, uses)
    elif saved is None:
        # Nothing saved to count against (e.g. a record not written yet).
        # Keep the count on the object; its next whole-record save stores it.
        pokemon.evo_condition = min(evolution.uses, _count(pokemon.evo_condition) + uses)
    else:
        pokemon.evo_condition = saved
    return before < evolution.uses <= shown_count(pokemon)


def flush_unsaved_move_uses():
    """Retry the uses a busy database refused on earlier turns."""
    db = services.db
    if not _unsaved or db is None:
        return
    save_file = _unsaved_key(None, db)[0]
    for key, (species_id, uses) in list(_unsaved.items()):
        if key[0] != save_file:
            continue
        del _unsaved[key]
        evolution = move_use_evolution(species_id)
        if evolution is None:
            continue
        saved = _save_uses(key[1], species_id, uses, evolution)
        if saved is False:
            _unsaved[key] = (species_id, uses)
        elif saved is not None:
            try:
                refresh_live_move_uses(db, None, key[1])
            except Exception as error:
                services.logger.log("warning", f"Could not refresh move-use progress: {error}")


def add_move_uses(db, individual_id, species_id, uses) -> Optional[int]:
    """Add mobile uses inside the caller's reward transaction; the new count.

    A rollback of that transaction discards them with the battle's rewards.
    Nothing is added when the companion evolved (or was released) after the
    battle was simulated.
    """
    evolution = move_use_evolution(species_id)
    if evolution is None or uses <= 0:
        return None
    with db.pokemon_reward_transaction(individual_id) as record:
        if record is None:
            return None
        return db.add_evo_condition_to_record(
            record, species_id, uses, limit=evolution.uses
        )


def refresh_live_move_uses(db, db_identity, individual_id):
    """Show a committed count on the live main Pokémon (GUI thread only)."""
    main = services.main_pokemon
    if (
        main is None
        or services.db is not db
        or (db_identity is not None and db.identity_token() != db_identity)
        or getattr(main, "individual_id", None) != individual_id
    ):
        return
    record = db.get_pokemon(individual_id) or {}
    if _count(record.get("id")) != _count(main.id):
        return  # The live object is not this species any more.
    count = record.get("evo_condition")
    main.evo_condition = None if count is None else _count(count)


def move_use_requirement_text(pokemon, target_data, active_region) -> str:
    """Describe the move uses or active region still needed for this evolution."""
    from .pokedex_functions import format_lore_name, safe_int

    hp_lost = safe_int(target_data.get("evoHpLost"))
    required = 1 if hp_lost else safe_int(target_data.get("evoMoveUses"))
    if isinstance(pokemon, dict):
        current = recorded_move_uses(
            pokemon.get("individual_id"), pokemon.get("evo_condition")
        )
    else:
        current = shown_count(pokemon)
    remaining = required - current
    if remaining > 0 and hp_lost:
        return (
            f"Needs to lose {hp_lost} HP in one battle, without fainting, "
            f"to evolve into {format_lore_name(target_data['name'])}"
        )
    if remaining > 0:
        unit = "time" if remaining == 1 else "times"
        verb = "use" if misses_count() else "land"
        return (
            f"Need to {verb} {target_data['evoMove']} {remaining} more {unit} "
            f"to evolve (current: {current}/{required})"
        )

    region = target_data.get("evoRegion")
    if region and region.casefold() != (active_region or "").casefold():
        # Name the setting as the Settings screen does, and say where it is (#1405).
        return (
            f"To evolve, set Active region to {region} "
            "in Settings → Wild Pokémon → Encounters"
        )
    return ""
