"""Evolution requirements that depend on more than a level, an item or friendship.

* The individual: a Tyrogue's Attack and Defense, and the encryption constant of
  Wurmple, Dunsparce and Tandemaus (``encryption_constant.py``).
* The ability: only a Rockruff with Own Tempo becomes a Dusk Lycanroc.
* The team: Mantyke needs a Remoraid on it, and Pancham a Dark-type Pokémon.

The automatic prompt and the PC's "Evolve now" both ask here, so they agree.
"""

from typing import NamedTuple, Optional

from ..services import services
from .encryption_constant import constant_decides_evolution, evolution_by_constant
from .ivs import counted_ivs

TYROGUE, HITMONLEE, HITMONCHAN, HITMONTOP = 236, 106, 107, 237
TYROGUE_LEVEL = 20
NINCADA, NINJASK, SHEDINJA = 290, 291, 292
ROCKRUFF, LYCANROC_DUSK = 744, 10152
TEAM_SIZE = 6


def individual_decides_evolution(species_id) -> bool:
    """Whether ``individual_evolution`` picks this species' evolution."""
    return species_id in (TYROGUE, NINCADA) or constant_decides_evolution(species_id)


def individual_evolution(species_id, pokemon) -> Optional[int]:
    """The one id this individual evolves into, or None if nothing is decided.

    ``pokemon`` is a PokemonObject or a saved record.
    """
    if species_id == TYROGUE:
        return _tyrogue_evolution(pokemon)
    if species_id == NINCADA:
        # Shedinja is never the evolution itself: it appears beside Ninjask.
        return NINJASK
    return evolution_by_constant(species_id, pokemon)


def ability_allows(species_id, evolved_id, pokemon) -> bool:
    """Whether this individual's ability lets it evolve into ``evolved_id``.

    A Rockruff with Own Tempo becomes a Dusk Lycanroc and nothing else, and no
    other Rockruff does. None can be found with Own Tempo yet.
    """
    if species_id != ROCKRUFF:
        return True
    if isinstance(pokemon, dict):
        ability = pokemon.get("ability")
    else:
        ability = getattr(pokemon, "ability", None)
    key = "".join(char for char in str(ability or "").lower() if char.isalnum())
    return (key == "owntempo") == (evolved_id == LYCANROC_DUSK)


def _tyrogue_evolution(pokemon) -> int:
    """Hitmonlee with more Attack, Hitmonchan with more Defense, else Hitmontop.

    A lower level counts as the level it evolves at. The stats are often equal
    before then, so the PC would name the wrong evolution.
    """
    from ..pyobj.pokemon_obj import PokemonObject

    if isinstance(pokemon, dict):
        get = pokemon.get
    else:

        def get(key):
            return getattr(pokemon, key, None)

    def number(value, default):
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return default

    def stat(name):
        ivs, evs = counted_ivs(pokemon), get("ev")
        return PokemonObject.calc_stat(
            name,
            35,  # Tyrogue's base Attack and Defense are the same.
            max(number(get("level"), 1), TYROGUE_LEVEL),
            number(ivs.get(name), 15) if isinstance(ivs, dict) else 15,
            number(evs.get(name), 0) if isinstance(evs, dict) else 0,
            str(get("nature") or "serious").lower(),
        )

    attack, defense = stat("atk"), stat("def")
    if attack > defense:
        return HITMONLEE
    return HITMONCHAN if attack < defense else HITMONTOP


class PartyRequirement(NamedTuple):
    species_id: int  # 0 when any Pokémon of ``type_name`` will do
    type_name: str  # "" when a species is needed

    @property
    def text(self) -> str:
        if self.species_id:
            from .pokedex_functions import get_pretty_name_for_id

            return f"a {get_pretty_name_for_id(self.species_id)} on your team"
        return f"a {self.type_name.capitalize()}-type Pokémon on your team"


def party_requirement(evolved_id) -> Optional[PartyRequirement]:
    """What must be on the team for this evolution, from pokemon_evolution.csv."""
    from .friendship_evolution import _move_type_name
    from .pokedex_functions import evolution_rows_for_evolved_species, safe_int

    for row in evolution_rows_for_evolved_species(evolved_id):
        species = safe_int(row.get("party_species_id"))
        type_name = _move_type_name(row.get("party_type_id"))
        if species or type_name:
            return PartyRequirement(species, type_name or "")
    return None


def party_allows(requirement: Optional[PartyRequirement]) -> bool:
    """Whether the saved team meets ``requirement``. An unreadable team does not."""
    if requirement is None:
        return True
    from .pokedex_functions import safe_int

    try:
        db = services.db
        team = [member["individual_id"] for member in db.get_team()]
        for record in db.get_pokemons_by_individual_ids(team):
            if not isinstance(record, dict):
                continue
            if requirement.species_id:
                if safe_int(record.get("id")) == requirement.species_id:
                    return True
            elif requirement.type_name in {
                str(name).lower() for name in record.get("type") or ()
            }:
                return True
    except Exception as error:
        if services.logger is not None:
            services.logger.log("warning", f"Could not read the team: {error}")
    return False
