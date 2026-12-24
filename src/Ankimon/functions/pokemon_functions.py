import csv
import json
import random
import uuid
from typing import Optional
from datetime import datetime


from ..services import services

from .pokedex_functions import get_base_experience, get_growth_rate, search_pokedex, search_pokedex_by_id, safe_int
from .battle_functions import calculate_hp
from ..resources import (
    pokedex_path,
    next_lvl_file_path,
    learnset_path,
)

def pick_random_gender(pokemon_name):
    """
    Randomly pick a gender for a given Pokémon based on its gender ratios.

    Args:
        pokemon_name (str): The name of the Pokémon.
        pokedex_data (dict): Pokémon data loaded from the pokedex JSON file.

    Returns:
        str: "M" for male, "F" for female, or "Genderless" for genderless Pokémon.
    """
    from .pokedex_functions import _load_pokedex_cache
    pokedex_data = _load_pokedex_cache()
    pokemon_name = pokemon_name.lower()  # Normalize Pokémon name to lowercase
    pokemon = pokedex_data.get(pokemon_name)
    if not pokemon:
        genders = ["M", "F"]
        gender = random.choice(genders)
        return gender

    gender_ratio = pokemon.get("genderRatio")
    if gender_ratio:
        random_number = random.random()  # Generate a random number between 0 and 1
        return "M" if random_number < gender_ratio["M"] else "F"

    genders = pokemon.get("gender")
    if genders:
        return genders

    genders = ["M", "F"]
    #genders = ["M", "♀"]
    gender = random.choice(genders)
    return gender
    # Randomly choose between "M" and "F"

_next_lvl_cache = None

def _load_next_lvl_cache():
    global _next_lvl_cache
    if _next_lvl_cache is None:
        try:
            _next_lvl_cache = {}
            with open(next_lvl_file_path, 'r', encoding='utf-8') as file:
                csv_reader = csv.DictReader(file, delimiter=';')
                fieldnames = [field.strip() for field in csv_reader.fieldnames]
                first_col = fieldnames[0]
                for row in csv_reader:
                    level_str = row[first_col]
                    _next_lvl_cache[level_str] = row
        except Exception as e:
            print(f"Error loading next_lvl_cache: {e}")
            _next_lvl_cache = {}
    return _next_lvl_cache

def calculate_max_hp_wildpokemon(enemy_pokemon):
    wild_pk_max_hp = enemy_pokemon.calculate_max_hp()
    return wild_pk_max_hp

# One reward raises a Pokémon by at most this many levels.
MAX_LEVELS_PER_REWARD = 10


def add_experience(growth_rate, level, xp, gained, remove_level_cap):
    """Add ``gained`` XP and level up; return ``(level, xp, stopped)``.

    A level needs more XP than its threshold, not just as much. At the level
    cap nothing is added. ``stopped`` says that MAX_LEVELS_PER_REWARD cut the
    reward short, just before the next level.
    """
    if not remove_level_cap and level >= 100:
        return level, xp, False
    xp += gained
    last_level = level + MAX_LEVELS_PER_REWARD
    while remove_level_cap or level < 100:
        needed = int(find_experience_for_level(growth_rate, level, remove_level_cap))
        if xp <= needed:
            break
        if level >= last_level:
            return level, max(0, needed - 1), True
        level += 1
        xp -= needed
    return level, xp, False


def find_experience_for_level(group_growth_rate, level, remove_levelcap=True):
    """
    Find experience required to reach a certain level for a Pokémon with a given growth rate.
    Check for levelcap being uncaped in settings => then set diffrent experiences and if level is above 100, if so, set level to 100.
    """
    if level > 100 and remove_levelcap is False:
        level = 100
    if group_growth_rate == "medium":
        group_growth_rate = "medium-fast"
    elif group_growth_rate == "slow-then-very-fast":
        group_growth_rate = "erratic"
    elif group_growth_rate == "fast-then-very-slow":
        group_growth_rate = "fluctuating"
    # Specify the growth rate and level you're interested in
    growth_rate = f'{group_growth_rate}'
    if level < 100:
        # Default if no row matches or the growth_rate column is unknown —
        # prevents UnboundLocalError from breaking the level-up path.
        experience = 0
        cache = _load_next_lvl_cache()
        row = cache.get(str(level))
        if row:
            experience = safe_int(row.get(growth_rate, 0))

        return max(1, experience)
    elif level > 99:
        # Default to the medium(-fast) curve for unknown growth rates,
        # matching get_growth_rate's 'medium' fallback and preventing
        # UnboundLocalError from breaking the level-up path.
        experience = ((level + 1) ** 3) - (level ** 3)
        if group_growth_rate == "erratic":
            if level + 1 < 50: # +1 was added to prevent -ve amounts of xp to come up (even though it wouldn't since the loop only takes in levels above 99)
                experience = ((((level+1) ** 3) * (100 - (level+1))) // 50 - ((level ** 3) * (100 - level) // 50))
            elif 50 <= level < 68:
                experience = (((level+1) ** 3) * (150 - (level+1)) // 100) - ((level ** 3) * (150 - level) // 100)
            elif 68 <= level:
                experience = (((level+1) ** 3) * max(911, 1911 - 10 * (level+1)) // 500) - ((level ** 3) * max(911, 1911 - 10 * level) // 500)
            else:
                experience = (((level+1) ** 3) * (160 - (level+1)) // 100) - ((level ** 3) * (160 - level) // 100)
        elif group_growth_rate == "fluctuating":
            if level < 15:
                experience = (((level+1) ** 3) * ((level+1) // 3 + 24) // 50) - ((level ** 3) * (level // 3 + 24) // 50)
            elif 15 <= level < 36:
                experience = (((level+1) ** 3) * ((level+1) + 14) // 50) - ((level ** 3) * (level + 14) // 50)
            elif 36 <= level:
                experience = (((level+1) ** 3) * ((level+1) // 2 + 32) // 50) - ((level ** 3) * (level // 2 + 32) // 50)
        elif group_growth_rate == "fast":
            experience = ((4 * ((level+1) ** 3)) // 5) - ((4 * (level ** 3)) // 5)
        elif group_growth_rate == "medium-fast":
            experience = ((level+1) ** 3) - (level ** 3)
        elif group_growth_rate == "medium":
            experience = ((level+1) ** 3) - (level ** 3)
        elif group_growth_rate == "medium-slow":
            experience = ((6 * ((level+1) ** 3)) // 5 - 15 * ((level+1) ** 2) + 100 * (level+1) - 140) - ((6 * (level ** 3)) // 5 - 15 * (level ** 2) + 100 * level - 140)
        elif group_growth_rate == "slow":
            experience = ((5 * ((level+1) ** 3)) // 4) - ((5 * (level ** 3)) // 4)
        return max(1, experience)

# hmm ngl writing it cached here not so clean either?!
_shiny_charm_cache: Optional[tuple[tuple, bool]] = None

def invalidate_shiny_charm_cache() -> None:
    global _shiny_charm_cache
    _shiny_charm_cache = None


def has_shiny_charm() -> bool:
    global _shiny_charm_cache
    db = services.db
    if db is None:
        _shiny_charm_cache = None
        return False

    token = (
        db.identity_token()
        if callable(getattr(db, "identity_token", None))
        else None
    )
    if not isinstance(token, (tuple, int, str, bytes)):
        token = None
    cache_key = (id(db), token)

    if _shiny_charm_cache is not None and _shiny_charm_cache[0] == cache_key:
        return _shiny_charm_cache[1]

    try:
        item = db.get_item("shiny-charm")
    except Exception as e:
        # This runs inside the encounter generator. Before the charm existed the
        # roll could not fail and it must stay that way: fall back to the base
        # odds (uncached, so the next roll retries) instead of aborting the
        # encounter.
        logger = services.logger
        if logger is not None:
            logger.log("warning", f"Shiny Charm lookup failed, using base odds: {e}")
        return False
    owned = bool(isinstance(item, dict) and safe_int(item.get("quantity", 0)) > 0)
    _shiny_charm_cache = (cache_key, owned)
    return owned

def shiny_chance():
    hits = 3 if has_shiny_charm() else 1

    # dont use <= because every bit could be 0 as well.
    # Shiny Pokémon probability (1 in 4096 chance)
    # 4096 = 2^12, thus getrandbits is faster.
    return random.getrandbits(12) < hits

# unused, archived
# must fix missing fields if used
#def create_caught_pokemon(enemy_pokemon, nickname):
#    enemy_pokemon.stats["xp"] = 0
#    ev = {
#        "hp": 0,
#        "atk": 0,
#        "def": 0,
#        "spa": 0,
#        "spd": 0,
#        "spe": 0
#    }
#    caught_pokemon = {
#        "name": enemy_pokemon.name.capitalize(),
#        "nickname": nickname,
#        "level": enemy_pokemon.level,
#        "gender": enemy_pokemon.gender,
#        "id": enemy_pokemon.id,
#        "ability": enemy_pokemon.ability,
#        "type": enemy_pokemon.type,
#        "stats": enemy_pokemon.stats,
#        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
#        "iv": enemy_pokemon.iv,
#        "attacks": enemy_pokemon.attacks,
#        "base_experience": enemy_pokemon.base_experience,
#        "current_hp": enemy_pokemon.calculate_max_hp(),
#        "growth_rate": enemy_pokemon.growth_rate,
#        "friendship": 0,
#        "pokemon_defeated": 0,
#        "everstone": False,
#        "shiny": enemy_pokemon.shiny,
#        "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
#        "individual_id": str(uuid.uuid4()),
#        "mega": False,
#        "special_form": None,
#    }
#    return caught_pokemon

from .learnset_retrieval import get_random_moves_for_pokemon  # noqa: F401,E303 — re-export for backwards compat

def save_fossil_pokemon(pokemon_id):
    # Create a dictionary to store the Pokémon's data
    # add all new values like hp as max_hp, evolution_data, description and growth rate
    name = search_pokedex_by_id(pokemon_id)
    if not name or name == "Pokémon not found":
        raise ValueError(f"Could not find fossil Pokemon for id {pokemon_id}")
    id = pokemon_id
    stats = search_pokedex(name, "baseStats")
    if not isinstance(stats, dict):
        raise ValueError(f"Missing base stats for fossil Pokemon '{name}'")
    base_stats = dict(stats)
    abilities = search_pokedex(name, "abilities")
    if not isinstance(abilities, dict):
        abilities = {}
    gender = pick_random_gender(name.lower())
    numeric_abilities = {k: v for k, v in abilities.items() if k.isdigit()}
    # Check if there are numeric abilities
    if numeric_abilities:
        # Convert the filtered abilities dictionary values to a list
        abilities_list = list(numeric_abilities.values())
        # Select a random ability from the list
        ability = random.choice(abilities_list)
    else:
        # Set to "No Ability" if there are no numeric abilities
        ability = "No Ability"
    type = search_pokedex(name, "types")
    if not isinstance(type, list):
        type = []
    else:
        type = list(type)
    growth_rate = get_growth_rate(id)
    base_experience = get_base_experience(id)
    level = 5
    attacks = get_random_moves_for_pokemon(name, level)
    ev = {
        "hp": 0,
        "atk": 0,
        "def": 0,
        "spa": 0,
        "spd": 0,
        "spe": 0
    }
    iv = {
        "hp": random.randint(0, 31),
        "atk": random.randint(0, 31),
        "def": random.randint(0, 31),
        "spa": random.randint(0, 31),
        "spd": random.randint(0, 31),
        "spe": random.randint(0, 31)
    }
    caught_pokemon = {
        "name": name,
        "nickname": name,
        "gender": gender,
        "level": level,
        "id": id,
        "ability": ability,
        "type": type,
        # Keep legacy "stats" key AND add canonical "base_stats" so both
        # dict-shape readers (caught vs to_dict) work.
        "stats": dict(base_stats),
        "base_stats": dict(base_stats),
        "ev": ev,
        "iv": iv,
        "attacks": attacks,
        "base_experience": base_experience,
        "current_hp": calculate_hp(
            safe_int(base_stats.get("hp", 0)),
            level,
            ev,
            iv,
            pokemon_id=id,
            pokemon_name=name,
        ),
        "growth_rate": growth_rate,
        "friendship": 0,
        "pokemon_defeated": 0,
        "xp": 0,
        "everstone": False,
        "shiny": shiny_chance(),
        "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "individual_id": str(uuid.uuid4()),
        "mega": False,
        "special_form": None,
        "tier": "Fossil",
        "nature": "serious",
        "held_item": None,
        "is_favorite": False,
    }
    # Save to database
    db = services.db
    if db.save_pokemon(caught_pokemon):
        from .pokedex_functions import maybe_grant_shiny_charm
        maybe_grant_shiny_charm(db)

from .learnset_retrieval import get_levelup_move_for_pokemon  # noqa: F401,E303 — re-export for backwards compat
from .learnset_retrieval import get_evolution_moves_for_pokemon  # noqa: F401,E303 — re-export for backwards compat
