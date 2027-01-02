"""A 32-bit value that is fixed for each Pokémon, like the games' encryption constant.

The games decide with it what differs between individuals but must never change
for one of them: where a Spinda's spots go (``spinda.py``), and also what a
Wurmple, Dunsparce or Tandemaus evolves into (``evolution_by_constant``).

It is calculated, not saved, so Pokémon caught before this existed have one too.
Nothing may therefore rewrite a caught Pokémon's IVs, gender or nature. Bottle Caps
do as the games do: they keep the original value and record the change beside it, only
for calculating stats (``ivs.py``). If Mints are added, they have to do the same.
"""

from .encounter_data import ALL_NATURES

_STATS = ("hp", "atk", "def", "spa", "spd", "spe")
_NATURE_NUMBERS = {name.lower(): number for number, name in enumerate(ALL_NATURES)}


def encryption_constant(pokemon):
    """This individual's 32-bit constant, or None without IVs.

    ``pokemon`` is a PokemonObject or a saved record. The value is made of the
    IVs (30 bits), the gender, and whether the nature's number is odd, because
    those stay with a Pokémon for life, also when it evolves. Its
    ``individual_id`` does not: a catch or a trade gives it a new one.

    Every step can be undone, so each of the 2**32 values belongs to some
    Pokémon. A hash would leave values out.
    """
    if isinstance(pokemon, dict):
        get = pokemon.get
    else:

        def get(key):
            return getattr(pokemon, key, None)

    ivs = get("iv")
    if not isinstance(ivs, dict) or not ivs:
        return None
    value = 0
    for index, stat in enumerate(_STATS):
        # Same defaults and bounds as PokemonObject, so that a saved record and
        # the object loaded from it agree.
        try:
            iv = max(0, min(31, int(ivs.get(stat, 15))))
        except (TypeError, ValueError, OverflowError):
            iv = 15
        value |= iv << (5 * index)
    # Wild natures are capitalized and traded ones are not. A missing one is
    # Serious everywhere.
    nature = _NATURE_NUMBERS.get(str(get("nature")).strip().lower())
    if nature is None:
        nature = _NATURE_NUMBERS["serious"]
    value |= (str(get("gender")).strip().upper() == "F") << 30
    value |= (nature & 1) << 31
    return _mix(value)


# The species whose evolution the constant decides, with the games' own rules.
# Ids are ``actual_id`` in pokedex.json, where the common Maushold is 925.
_EVOLUTIONS = {
    # Wurmple: Silcoon or Cascoon, half each.
    265: lambda constant: 266 if (constant >> 16) % 10 < 5 else 268,
    # Dunsparce: 1 in 100 becomes a Three-Segment Dudunsparce.
    206: lambda constant: 10255 if constant % 100 == 0 else 982,
    # Tandemaus: 1 in 100 becomes a Family of Three.
    924: lambda constant: 10257 if constant % 100 == 0 else 925,
}


def constant_decides_evolution(species_id):
    """Whether the constant decides what this species evolves into."""
    return species_id in _EVOLUTIONS


def evolution_by_constant(species_id, pokemon):
    """The id this individual evolves into, or None if its species has no such split."""
    if species_id not in _EVOLUTIONS:
        return None
    constant = encryption_constant(pokemon)
    if constant is None:
        # Without IVs. PokemonObject loads those as 15, so a saved record must
        # evolve like the object made from it.
        if isinstance(pokemon, dict):
            gender, nature = pokemon.get("gender"), pokemon.get("nature")
        else:
            gender = getattr(pokemon, "gender", None)
            nature = getattr(pokemon, "nature", None)
        constant = encryption_constant(
            {"iv": dict.fromkeys(_STATS, 15), "gender": gender, "nature": nature}
        )
    return _EVOLUTIONS[species_id](constant)


def _mix(value):
    """Scramble 32 bits, so that similar Pokémon do not get similar constants.

    MurmurHash3's finalizer, which gives every value a different result.
    """
    value ^= value >> 16
    value = value * 0x85EBCA6B & 0xFFFFFFFF
    value ^= value >> 13
    value = value * 0xC2B2AE35 & 0xFFFFFFFF
    return value ^ value >> 16
