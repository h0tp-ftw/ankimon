import json
import random

from ..resources import learnset_path

# === Cache learnset data ===
_learnset_cache = None


def _load_learnset_cache():
    """Load learnset JSON once and cache it in memory"""
    global _learnset_cache
    if _learnset_cache is None:
        try:
            with open(learnset_path, "r", encoding="utf-8") as file:
                _learnset_cache = json.load(file)
        except Exception as e:
            print(f"Error loading learnset cache: {e}")
            _learnset_cache = {}
    return _learnset_cache


def clear_learnset_cache():
    """Clear the learnset cache if data is updated"""
    global _learnset_cache
    _learnset_cache = None


def clean_pokeapi_name(name: str) -> str:
    name_lower = name.lower()

    # Handle female forms (PokéAPI "-female" -> Smogon "f")
    if name_lower.endswith("-female"):
        return name[:-7] + "f"

    suffixes_to_strip = [
        "-standard",
        "-normal",
        "-altered",
        "-land",
        "-red-striped",
        "-male",
        "-ordinary",
        "-aria",
        "-average",
        "-disguised",
        "-amped",
        "-ice",
        "-single-strike",
        "-zero",
        "-curly",
        "-two-segment",
        "-green-plumage",
        "-plant",
        "-mask",
    ]
    for suffix in suffixes_to_strip:
        if name_lower.endswith(suffix):
            return name[: -len(suffix)]

    return name


DEOXYS_EXCLUSIONS = {
    "deoxys": {
        "spikes",
        "superpower",
        "extremespeed",
        "zapcannon",
        "irondefense",
        "amnesia",
        "agility",
        "counter",
        "mirrorcoat",
    },
    "deoxysattack": {
        "spikes",
        "extremespeed",
        "cosmicpower",
        "irondefense",
        "amnesia",
        "agility",
        "recover",
        "counter",
        "mirrorcoat",
        "doubleteam",
    },
    "deoxysdefense": {
        "superpower",
        "extremespeed",
        "cosmicpower",
        "zapcannon",
        "agility",
        "doubleteam",
    },
    "deoxysspeed": {
        "spikes",
        "superpower",
        "cosmicpower",
        "zapcannon",
        "irondefense",
        "amnesia",
        "counter",
        "mirrorcoat",
    },
}


def _normalize_learnset_key(name: str) -> str:
    return (
        name.lower()
        .replace("-", "")
        .replace(" ", "")
        .replace("'", "")
        .replace(".", "")
    )


def _has_levelup_moves(learnset: dict) -> bool:
    return any(
        any(len(code) > 1 and code[1] == "L" for code in codes)
        for codes in learnset.values()
    )


def _resolve_pokemon_learnset(pokemon_name):
    """Resolve ``(norm_name, learnset_dict)`` for a species or form."""
    learnsets = _load_learnset_cache()

    # Try standard key normalization first
    norm_name = _normalize_learnset_key(pokemon_name)
    pokemon_learnset = learnsets.get(norm_name, {}).get("learnset", {})

    # Fallback 1: clean PokéAPI suffix mismatches (e.g. "darmanitan-galar-standard" -> "darmanitangalar")
    cleaned_norm = None
    if not pokemon_learnset:
        cleaned_name = clean_pokeapi_name(pokemon_name)
        cleaned_norm = _normalize_learnset_key(cleaned_name)
        pokemon_learnset = learnsets.get(cleaned_norm, {}).get("learnset", {})
        if pokemon_learnset:
            norm_name = cleaned_norm

    # Fallback 2: reverse lookup canonical key using pokedex ID index
    canonical_key = None
    if not pokemon_learnset:
        try:
            from .pokedex_functions import (
                search_pokedex,
                search_pokedex_by_id,
                safe_int,
            )

            actual_id = safe_int(search_pokedex(pokemon_name, "actual_id"))
            if actual_id:
                resolved_key = search_pokedex_by_id(actual_id)
                if resolved_key and resolved_key != "Pokémon not found":
                    canonical_key = resolved_key
                    pokemon_learnset = learnsets.get(canonical_key, {}).get(
                        "learnset", {}
                    )
                    if pokemon_learnset:
                        norm_name = canonical_key
        except Exception:
            pass

    # Fallback 3: parent/base form for Mega/Gigantamax/Special forms if no level-up moves found
    if not pokemon_learnset or not _has_levelup_moves(pokemon_learnset):
        try:
            from .pokedex_functions import (
                search_pokedex_by_id,
                search_pokedex,
            )

            # Check explicit parent/baseSpecies metadata before species_id: forms
            # like Maushold-Four, Polteageist-Antique, and Minior-Meteor share
            # their species_id as actual_id, so search_pokedex_by_id(species_id)
            # resolves back to the form instead of the base learnset entry.
            lookup_names = []
            for candidate in (norm_name, cleaned_norm, canonical_key):
                if candidate and candidate not in lookup_names:
                    lookup_names.append(candidate)

            candidate_bases = []
            for lookup_name in lookup_names:
                for field in ("changesFrom", "battleOnly", "baseSpecies"):
                    parent = search_pokedex(lookup_name, field)
                    if isinstance(parent, str) and parent:
                        candidate_bases.append(_normalize_learnset_key(parent))

                species_id = search_pokedex(lookup_name, "species_id")
                if species_id and not isinstance(species_id, list):
                    base_name = search_pokedex_by_id(species_id)
                    if base_name and base_name != "Pokémon not found":
                        candidate_bases.append(base_name)

            fallback_learnset = {}
            seen_candidates = {norm_name}
            for base_key in candidate_bases:
                if not base_key or base_key in seen_candidates:
                    continue
                seen_candidates.add(base_key)
                base_learnset = learnsets.get(base_key, {}).get("learnset", {})
                if _has_levelup_moves(base_learnset):
                    fallback_learnset = base_learnset
                    break
                if base_learnset and not fallback_learnset:
                    fallback_learnset = base_learnset

            if fallback_learnset:
                pokemon_learnset = {**fallback_learnset, **pokemon_learnset}
        except Exception:
            pass

    return norm_name, pokemon_learnset


def _get_learnset_moves_with_gen(pokemon_name, pokemon_level, generation=9):
    """Return ``(moves_dict, matched_gen, norm_name, pokemon_learnset)``."""
    norm_name, pokemon_learnset = _resolve_pokemon_learnset(pokemon_name)

    moves = {}
    matched_gen = generation

    for gen in range(generation, 0, -1):
        moves = {}
        target_generation = str(gen)

        for move, learn_codes in pokemon_learnset.items():
            if norm_name in DEOXYS_EXCLUSIONS and move in DEOXYS_EXCLUSIONS[norm_name]:
                continue
            best = -1
            for learn_code in learn_codes:
                if not learn_code or learn_code[0] != target_generation:
                    continue

                method = learn_code[1] if len(learn_code) > 1 else ""
                if method == "L":
                    try:
                        learn_level = int(learn_code[2:])
                    except ValueError:
                        continue
                elif method == "R":
                    learn_level = 1
                else:
                    continue

                if pokemon_level >= learn_level > best:
                    best = learn_level

            if best >= 0:
                moves[move] = best

        if moves:
            matched_gen = gen
            break

    if generation >= 9 and norm_name == "zygardemega" and "coreenforcer" in moves:
        moves["nihillight"] = moves.pop("coreenforcer")
    return moves, matched_gen, norm_name, pokemon_learnset


def _get_learnset_moves(pokemon_name, pokemon_level, generation=9):
    """
    Return all moves a Pokémon can know at *pokemon_level* in a single *generation*.
    Falls back to earlier generations if no moves are found.
    Resolves PokéAPI/Smogon name mismatches and handles Mega/Gigantamax/special
    forms by falling back to the base form learnset.
    """
    moves, _, _, _ = _get_learnset_moves_with_gen(
        pokemon_name, pokemon_level, generation
    )
    return moves


def get_all_pokemon_moves(pokemon_name, pokemon_level, generation=9):
    """Return a list of all move names learnable at or below *pokemon_level*."""
    return list(_get_learnset_moves(pokemon_name, pokemon_level, generation).keys())


def get_random_moves_for_pokemon(pokemon_name, pokemon_level, generation=9):
    """Return up to 4 shuffled move names learnable at or below *pokemon_level*."""
    moves = list(_get_learnset_moves(pokemon_name, pokemon_level, generation).keys())
    random.shuffle(moves)

    return moves[:4]


def get_levelup_move_for_pokemon(pokemon_name, pokemon_level, generation=9):
    """Return a list of moves learned at exactly *pokemon_level* (never None)."""
    all_moves = _get_learnset_moves(pokemon_name, pokemon_level, generation)

    return [
        move for move, learn_level in all_moves.items() if learn_level == pokemon_level
    ]


def get_evolution_moves_for_pokemon(pokemon_name, pokemon_level, generation=9):
    """Return the moves this species learns *on evolution* (never None).

    Showdown encodes those as level 0 ("9L0"), which is not a level any Pokemon
    ever reaches, so they can only be granted by evolving. Keep them out of
    get_levelup_move_for_pokemon: that one runs on every single level-up, and a
    move that is never "learned at this level" would be re-offered forever.
    Check the raw ``<gen>L0`` tag directly as well so moves tagged both ``9L0``
    and ``9L1`` stay eligible on evolution without losing level-1 eligibility.
    """
    all_moves, matched_gen, norm_name, pokemon_learnset = _get_learnset_moves_with_gen(
        pokemon_name, pokemon_level, generation
    )
    evo_tag = f"{matched_gen}L0"
    excluded = DEOXYS_EXCLUSIONS.get(norm_name, set())
    evo_moves = [move for move, learn_level in all_moves.items() if learn_level == 0]
    seen = set(evo_moves)
    for move, learn_codes in pokemon_learnset.items():
        if move in excluded or move in seen:
            continue
        if evo_tag in learn_codes:
            evo_moves.append(move)
            seen.add(move)
    return evo_moves
