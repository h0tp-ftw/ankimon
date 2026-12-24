import json
import uuid
from typing import Optional

from ..functions.pokedex_functions import search_pokedex, search_pokedex_by_id
from ..resources import mainpokemon_path
from ..pyobj.pokemon_obj import PokemonObject, with_session_status
from ..pyobj.database_manager import canonicalize_pokemon_record
from .hp_recovery import credit_rest
from ..services import services

# default values to fall back in case of load error
MAIN_POKEMON_DEFAULT = {
    "name": "Please Restart Anki",
    "gender": "N",  # Ditto is genderless
    "level": 5,
    "id": 132,
    "ability": "Limber",
    "type": ["Normal"],
    "base_stats": {"hp": 48, "atk": 48, "def": 48, "spa": 48, "spd": 48, "spe": 48},
    "xp": 0,
    "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
    "iv": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
    "attacks": ["Transform", "Tackle"],
    "base_experience": 101,
    "growth_rate": "medium-fast",
    "individual_id": "00000000-0000-0000-0000-000000000"
    + str(uuid.uuid4())[-3:],  # Last 3 digits random
    "tier": "Normal",
    "shiny": False,
    "captured_date": "2000-01-01 00:00:00",
}


def _apply_looked_up_base_stats(pokemon_name, pokemon_data) -> bool:
    """Resolve valid base_stats from Pokedex, stored base_stats, or legacy stats.

    Returns ``True`` when real base stats were resolved, or ``False`` when falling
    back to ``MAIN_POKEMON_DEFAULT["base_stats"]`` so callers avoid persisting
    synthetic defaults over an unresolved record.
    """
    base_stats = PokemonObject.sanitize_base_stats(
        search_pokedex(pokemon_name, "baseStats")
    )
    if base_stats is None:
        base_stats = PokemonObject.sanitize_base_stats(pokemon_data.get("base_stats"))
    if base_stats is None:
        base_stats = PokemonObject.sanitize_base_stats(pokemon_data.get("stats"))
    if base_stats is not None:
        pokemon_data["base_stats"] = base_stats
        return True
    pokemon_data["base_stats"] = dict(MAIN_POKEMON_DEFAULT["base_stats"])
    return False


def _normalize_loaded_hp(pokemon_data, max_hp):
    """Resolve current HP, fall back to legacy HP, and clamp it to max HP."""
    normalized = canonicalize_pokemon_record(pokemon_data, allow_legacy_hp=True).get(
        "current_hp"
    )
    if normalized is None:
        return max_hp
    return max(0, min(normalized, max_hp))


def _apply_loaded_hp(main_pokemon, pokemon_data):
    """Normalize persisted HP fields and apply one authoritative value."""
    max_hp = main_pokemon.calculate_max_hp()
    current_hp = _normalize_loaded_hp(pokemon_data, max_hp)

    main_pokemon.max_hp = max_hp
    main_pokemon.hp = current_hp
    main_pokemon.current_hp = current_hp
    pokemon_data.pop("hp", None)
    pokemon_data["current_hp"] = current_hp
    return current_hp


def _apply_main_stats(main_pokemon, record):
    # update_stats replaces whole stat blocks. A partial IV or EV block
    # needs the usual defaults for battle stats, even on the first load
    # after migration. Keep the original fields intact for identity matching.
    fields = dict(record)
    for field, default in (("iv", 15), ("ev", 0)):
        values = fields.get(field)
        if isinstance(values, dict):
            fields[field] = {
                **dict.fromkeys(PokemonObject._STAT_KEYS, default),
                **values,
            }
    main_pokemon.update_stats(**fields)


def update_main_pokemon(main_pokemon: Optional[PokemonObject] = None):
    """
    Updates or initializes the main Pokémon object using data from the database.
    Falls back to JSON file for backwards compatibility.
    """
    db = services.db

    if main_pokemon is None:
        main_pokemon = PokemonObject(**MAIN_POKEMON_DEFAULT)

    # Normalize xp to 0 if it's None
    if main_pokemon.xp is None:
        main_pokemon.xp = 0

    mainpokemon_empty = True

    # Try database first
    if db.is_migrated():
        main_pokemon_data = db.get_main_pokemon()
        if main_pokemon_data:
            mainpokemon_empty = False
            main_pokemon_data = with_session_status(
                credit_rest(db, main_pokemon_data, services.logger, services.settings)
            )
            # Prefer the stored species name; only fall back to a pokedex-id
            # lookup (and backfill it) when the record predates name storage.
            pokemon_name = main_pokemon_data.get("name")
            if not pokemon_name:
                pokemon_name = search_pokedex_by_id(main_pokemon_data["id"])
                main_pokemon_data["name"] = pokemon_name

            saved_base_stats = PokemonObject.sanitize_base_stats(
                main_pokemon_data.get("base_stats")
            )
            resolved_base_stats = _apply_looked_up_base_stats(
                pokemon_name, main_pokemon_data
            )
            # Save corrected stats, or the HUD would take its max HP from the old
            # ones: some Oinkologne-F were saved with those of the male.
            corrected = (
                saved_base_stats is not None
                and saved_base_stats != main_pokemon_data["base_stats"]
            )
            if "stats" in main_pokemon_data:
                del main_pokemon_data["stats"]
            original_current_hp = main_pokemon_data.get("current_hp")
            status_before = main_pokemon.battle_status
            _apply_main_stats(main_pokemon, main_pokemon_data)
            if main_pokemon.battle_status != status_before:
                # Rest cured the active Pokémon's status (credit_rest): an
                # ongoing battle with it must not keep the old one.
                from ..battle_loop import publish_active_status

                publish_active_status(main_pokemon)

            current_hp = _apply_loaded_hp(main_pokemon, main_pokemon_data)
            if (original_current_hp != current_hp or corrected) and resolved_base_stats:
                save_main_pokemon(main_pokemon)
            return main_pokemon, mainpokemon_empty
        else:
            return PokemonObject(**MAIN_POKEMON_DEFAULT), mainpokemon_empty

    # Preview the legacy starter in memory only. Migration owns all writes:
    # a fresh placeholder ID would duplicate an ID-less starter on every
    # restart, and a matching ID would overwrite checkpointed progress.
    if mainpokemon_path.is_file():
        with open(mainpokemon_path, "r", encoding="utf-8") as mainpokemon_json:
            try:
                main_pokemon_data = json.load(mainpokemon_json)
                if main_pokemon_data:
                    mainpokemon_empty = False
                    pokemon_name = search_pokedex_by_id(main_pokemon_data[0]["id"])
                    if not pokemon_name or pokemon_name == "Pokémon not found":
                        pokemon_name = main_pokemon_data[0].get("name") or pokemon_name
                    _apply_looked_up_base_stats(
                        pokemon_name,
                        main_pokemon_data[0],
                    )
                    main_pokemon_data[0].pop(
                        "stats", None
                    )  # For legacy code, i.e. for when "stats" in the JSON actually meant "base_stat"
                    _apply_main_stats(main_pokemon, main_pokemon_data[0])
                    _apply_loaded_hp(main_pokemon, main_pokemon_data[0])
                # if file does load or is empty use default value
                else:
                    main_pokemon = PokemonObject(**MAIN_POKEMON_DEFAULT)
                return main_pokemon, mainpokemon_empty
            except Exception:
                main_pokemon = PokemonObject(**MAIN_POKEMON_DEFAULT)
                return main_pokemon, mainpokemon_empty
    else:
        main_pokemon = PokemonObject(**MAIN_POKEMON_DEFAULT)
        return main_pokemon, mainpokemon_empty


def save_main_pokemon(main_pokemon: PokemonObject):
    """Saves the main Pokémon object to the database."""
    db = services.db

    if hasattr(main_pokemon, "to_dict"):
        data = main_pokemon.to_dict()
    else:
        data = main_pokemon.__dict__

    db.save_main_pokemon(data)
