"""Choose a moveset for future battles from the moves offered at level-up."""

import json
from itertools import combinations
from math import fsum

from ..localized_text import normalize_key
from ..move_names import normalize_move_id

MAX_MOVES = 4
# HP these moves always take, whatever the level.
FLAT_DAMAGE = {"dragonrage": 40, "sonicboom": 20}


def auto_move_replacement_enabled(settings):
    """Only a saved opt-in may replace a player's moves without asking."""
    return settings is not None and settings.get("battle.auto_move_replacement") is True


def saved_moves(pokemon):
    """A copy of the saved moves, or None if they can't be read."""
    moves = pokemon.get("attacks", [])
    if isinstance(moves, str):
        try:
            moves = json.loads(moves)
        except ValueError:
            return None
    if not isinstance(moves, list) or not all(isinstance(m, str) for m in moves):
        return None
    return list(moves)


def _species_and_requirements(pokemon):
    from .friendship_evolution import _move_type_name
    from .pokedex_functions import (
        _load_pokedex_cache,
        evolution_rows_for_evolved_species,
        search_pokedex_by_id,
    )

    dex = _load_pokedex_cache()
    species = dex.get(normalize_key(pokemon.get("name", "")))
    if not species:
        species = dex.get(search_pokedex_by_id(pokemon.get("id"))) or {}
    moves, types = set(), set()
    for name in species.get("evos") or ():
        target = dex.get(normalize_key(name)) or {}
        if target.get("evoMove"):
            moves.add(normalize_move_id(target["evoMove"]))
        for row in evolution_rows_for_evolved_species(target.get("species_id")):
            move_type = _move_type_name(row.get("known_move_type_id"))
            if move_type:
                types.add(move_type)
    return species, moves, types


def _own_stats(pokemon, species):
    """Stats with this Pokémon's level, nature, IVs and EVs.

    The saved ``stats`` of an evolved Pokémon are its species' base stats, so
    they can't say whether this one is the better physical or special attacker.
    """
    from ..pyobj.pokemon_obj import PokemonObject
    from .pokedex_functions import is_valid_base_stats

    base = pokemon.get("base_stats")
    if not is_valid_base_stats(base):
        return pokemon.get("stats") or species.get("baseStats") or {}
    ivs, evs = pokemon.get("iv") or {}, pokemon.get("ev") or {}
    return {
        key: PokemonObject.calc_stat(
            key,
            int(base[key]),
            int(pokemon.get("level") or 1),
            int(ivs.get(key, 15)),
            int(evs.get(key, 0)),
            pokemon.get("nature") or "serious",
        )
        for key in ("atk", "def", "spa", "spd", "spe")
    }


def _strength(move, types, attack, special, level):
    """Approximate usable power per turn, plus a modest value for support."""
    accuracy = move["accuracy"]
    chance = 1.0 if accuracy is True else accuracy / 100
    if move["category"] == "status":
        # Support competes for a spare slot but never counts as damage.
        if move["id"] == "splash":
            return 0
        if move.get("heal") or move.get("status") == "slp":
            return 60 * chance
        if move.get("status") or move.get("volatileStatus") == "leechseed":
            return 40 * chance
        return 20 * chance
    if move.get("ohko"):
        # It fails on a higher level and after Again or Hard.
        return 40 * chance
    power = move["basePower"]
    if not power:
        # Fixed damage, such as Night Shade or Super Fang, depends on neither
        # stats nor type. On average it lands about as hard as this. Flat damage
        # doesn't grow with level as Night Shade's does, so it fades.
        return 80 * chance * FLAT_DAMAGE.get(move["id"], level) / level
    offense = attack if move["category"] == "physical" else special
    power *= offense / max(attack, special, 1)
    if move["type"] in types:
        power *= 1.5
    # Ankimon doesn't make moves recharge yet (#1125), but the set outlasts that.
    if "charge" in move["flags"] or "recharge" in move["flags"]:
        power /= 2
    if move.get("recoil"):
        numerator, denominator = move["recoil"]
        power *= 1 - numerator / denominator
    return power * chance


def best_moves(pokemon, current, offered):
    """Compare whole sets. Return raw move names for the shared slot layout.

    A free slot takes any offer that is worth having, and otherwise stays free.
    """
    from ..poke_engine_hooks import move_learning_data
    from .smart_move_selection import SELF_KO_MOVES

    species, required, required_types = _species_and_requirements(pokemon)
    types = pokemon.get("type") or species.get("types") or ()
    if isinstance(types, str):
        types = [types]
    types = {str(t).lower() for t in types}
    stats = _own_stats(pokemon, species)
    attack = int(stats.get("atk") or 1)
    special = int(stats.get("spa") or 1)
    level = int(pokemon.get("level") or 50)
    power, hits, elements = {}, {}, {}
    unknown = set()
    evolution_moves = set()
    candidates = []
    keys = {name: normalize_move_id(name) for name in current + offered}
    learning = move_learning_data(
        keys.values(),
        str(pokemon.get("name") or ""),
        level,
        sorted(types),
        stats,
    )
    for name, key in keys.items():
        move, matchups = learning[key]
        if (
            not move
            or key in SELF_KO_MOVES
            # Belly Drum and the like pay for their effect with the user's HP.
            or (move.get("heal") or (0,))[0] < 0
            or (not matchups and move["category"] != "status")
        ):
            # Preserve unfamiliar saved moves. Don't teach a sacrifice or an
            # attack that cannot hit on a good answer, even to a free slot.
            if name not in current:
                continue
            if not move:
                unknown.add(name)
            power[name] = 0
            continue
        if move["type"] in required_types and name not in current:
            # A Fairy move decides that Eevee becomes Sylveon, never Espeon or
            # Umbreon. Keep one it has, but leave that decision to the player.
            continue
        if key in required:
            evolution_moves.add(name)
        elements[name] = move["type"]
        power[name] = _strength(move, types, attack, special, level)
        if matchups:
            hits[name] = tuple(power[name] * factor for factor in matchups)
            if not move["basePower"]:
                # Super Fang halves HP whatever its type, so another Normal
                # attack doesn't make it a mere backup.
                elements[name] = key
        if name not in current:
            candidates.append(name)

    original = set(current)

    def rank(group):
        # Value the best hit against each type and the average strength of
        # the four slots. A second attack of the same type offers less cover,
        # so give it half credit as a backup.
        attacks = [hits[m] for m in group if m in hits]
        coverage = fsum(map(max, zip(*attacks))) / len(attacks[0]) if attacks else 0
        strongest = {}
        for m in group:
            if m in hits:
                element = elements[m]
                strongest[element] = max(strongest.get(element, 0), power[m])
        support = fsum(power[m] for m in group if m not in hits)
        average = (
            fsum(power[m] for m in group) + fsum(strongest.values()) + support
        ) / (2 * MAX_MOVES)
        return (
            len(unknown.intersection(group)),
            bool(attacks),
            len(evolution_moves.intersection(group)),
            len(required_types.intersection(elements.get(m) for m in group)),
            coverage + average,
            len(original.intersection(group)),
        )

    # A ten-level reward normally offers only a handful of moves. Bound the
    # search for old mobile queues spanning many rewards. Current moves come
    # first so equally good sets keep the player's choices.
    chosen = current
    for i in range(0, len(candidates), 8):
        pool = chosen + candidates[i : i + 8]
        size = min(MAX_MOVES, len(pool))
        chosen = list(max(combinations(pool, size), key=rank))
    return chosen
