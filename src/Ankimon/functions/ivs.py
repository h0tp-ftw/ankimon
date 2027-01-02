"""Individual values (IVs): how a new Pokémon gets them, and Bottle Caps (#1583).

The saved IVs of a Pokémon never change, see ``encryption_constant.py``. A Bottle Cap
makes a stat count as 31 instead, like Hyper Training in the games: the record then lists
that stat in ``hyper_trained``. Whatever calculates a stat, HP or CP has to ask
``counted_ivs`` and not read ``iv``.

Most Pokémon have no such list. Don't write an empty one: other code compares whole
records.
"""

import random

from .encounter_data import LEGENDARY, MYTHICAL, ULTRA

STATS = ("hp", "atk", "def", "spa", "spd", "spe")
BEST_IV = 31
TRAINED = "hyper_trained"
ALL_TRAINED = 2 ** len(STATS) - 1  # As a training_number

# In items.csv. The first one trains one stat, and the other all six.
BOTTLE_CAP = "bottle-cap"
GOLD_BOTTLE_CAP = "gold-bottle-cap"
BOTTLE_CAPS = (BOTTLE_CAP, GOLD_BOTTLE_CAP)

# Species, and forms with an id of their own. Of Zygarde only the forms are in the list.
_SPECIAL = frozenset((*LEGENDARY, *MYTHICAL, *ULTRA, 718))


def has_three_best_ivs(species_id):
    """Whether a new one is sure to have three IVs of 31, as in the games.

    Those are Legendary and Mythical Pokémon and Ultra Beasts. A form counts as its
    species, so Mega Mewtwo is one of them.
    """
    if isinstance(species_id, int) and species_id >= 10000:
        from .pokedex_functions import _load_pokedex_cache, search_pokedex_by_id

        form = _load_pokedex_cache().get(search_pokedex_by_id(species_id)) or {}
        species_id = form.get("species_id")
    return species_id in _SPECIAL


def roll_ivs(species_id):
    """The IVs of a new Pokémon, wild or given out."""
    ivs = {stat: random.randint(0, BEST_IV) for stat in STATS}
    if has_three_best_ivs(species_id):
        ivs.update(dict.fromkeys(random.sample(STATS, 3), BEST_IV))
    return ivs


def _field(pokemon, name):
    if isinstance(pokemon, dict):
        return pokemon.get(name)
    return getattr(pokemon, name, None)


def trained_stats(pokemon):
    """The stats that Bottle Caps trained, of a saved record or a PokemonObject."""
    saved = _field(pokemon, TRAINED)
    if not isinstance(saved, (list, tuple)):
        return ()
    return tuple(stat for stat in STATS if stat in saved)


def counted_ivs(pokemon):
    """The IVs to calculate with, of a saved record or a PokemonObject.

    Without training these are the saved ones as they are, so the caller deals with
    missing or broken values as before.
    """
    ivs = _field(pokemon, "iv")
    trained = trained_stats(pokemon)
    if not trained:
        return ivs
    return {**(ivs if isinstance(ivs, dict) else {}), **dict.fromkeys(trained, BEST_IV)}


def _counts_as_best(ivs, stat):
    try:
        return int(ivs[stat]) >= BEST_IV
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def train(pokemon, stats):
    """Make these stats of a saved record count as an IV of 31.

    Return the ones that didn't before. The caller saves the record, and pays the cap.
    """
    counted = counted_ivs(pokemon)
    new = [stat for stat in STATS if stat in stats and not _counts_as_best(counted, stat)]
    if new:
        add_training(pokemon, new)
    return new


def add_training(pokemon, stats):
    """Add trained stats to a record. Training is never lost, so none are taken away."""
    trained = {*trained_stats(pokemon), *stats}
    if trained:
        pokemon[TRAINED] = [stat for stat in STATS if stat in trained]


def training_number(pokemon):
    """The trained stats as one number for a trade code, or 0. Each stat is one bit of it."""
    return sum(1 << STATS.index(stat) for stat in trained_stats(pokemon))


def stats_in(number):
    """The stats in a ``training_number``."""
    return [stat for i, stat in enumerate(STATS) if number >> i & 1]
