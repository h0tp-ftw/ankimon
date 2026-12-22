"""The encryption constant: fixed for each Pokémon, and able to take any value."""

import random
from types import SimpleNamespace

from Ankimon.functions.encounter_data import ALL_NATURES
from Ankimon.functions.encryption_constant import (
    _STATS,
    encryption_constant,
    evolution_by_constant,
)

IVS = {"hp": 19, "atk": 16, "def": 21, "spa": 17, "spd": 3, "spe": 29}
MINE = {"iv": IVS, "gender": "F", "nature": "Hardy"}


def test_is_stable_and_tolerates_bad_records():
    value = encryption_constant(MINE)
    assert 0 <= value <= 0xFFFFFFFF
    text = {**MINE, "iv": {stat: str(iv) for stat, iv in IVS.items()}}
    assert value == encryption_constant(text)
    assert value == encryption_constant(SimpleNamespace(**MINE))
    # Unusable stats count as 15, as PokemonObject loads them.
    assert encryption_constant({"iv": {"hp": None, "atk": "x"}}) == encryption_constant(
        {"iv": dict.fromkeys(IVS, 15)}
    )
    for nothing in (None, {}, [], "31"):
        assert encryption_constant({**MINE, "iv": nothing}) is None


def test_gender_and_nature_count_too():
    constants = {
        encryption_constant({**MINE, "gender": gender, "nature": nature})
        for gender in "MF"
        for nature in ("Hardy", "Lonely")
    }
    assert len(constants) == 4


def test_evolving_keeps_it():
    before = {**MINE, "id": 265, "name": "Wurmple", "level": 6, "individual_id": "a"}
    after = {**MINE, "id": 266, "name": "Silcoon", "level": 7, "individual_id": "b"}
    assert encryption_constant(before) == encryption_constant(after)


def test_a_trade_keeps_it():
    """A trade code gives natures back in lower case, and unknown ones as Serious."""
    assert encryption_constant(MINE) == encryption_constant({**MINE, "nature": "hardy"})
    serious = encryption_constant({**MINE, "nature": "serious"})
    for missing in (None, "", "?"):
        assert encryption_constant({**MINE, "nature": missing}) == serious


def _pokemon_with(constant):
    """A Pokémon with this very constant: ``encryption_constant`` run backwards."""

    def undo_shift(value, shift):
        result = value
        for _ in range(32 // shift):
            result = value ^ result >> shift
        return result

    value = undo_shift(constant, 16)
    value = value * pow(0xC2B2AE35, -1, 1 << 32) & 0xFFFFFFFF
    value = undo_shift(value, 13)
    value = value * pow(0x85EBCA6B, -1, 1 << 32) & 0xFFFFFFFF
    value = undo_shift(value, 16)
    return {
        "iv": {stat: value >> 5 * i & 31 for i, stat in enumerate(_STATS)},
        "gender": "F" if value >> 30 & 1 else "M",
        "nature": ALL_NATURES[value >> 31],
    }


def test_every_value_belongs_to_some_pokemon():
    chance = random.Random(0)
    values = [0, 1, 0x88888888, 0xFFFFFFFF, *(1 << bit for bit in range(32))]
    values += [chance.getrandbits(32) for _ in range(20000)]
    for constant in values:
        assert encryption_constant(_pokemon_with(constant)) == constant


def test_the_constant_decides_some_evolutions():
    def evolves(species, constant):
        return evolution_by_constant(species, _pokemon_with(constant))

    # Wurmple looks at the upper half only, the other two at the whole number.
    assert [evolves(265, digit << 16 | 0xFFFF) for digit in range(10)] == (
        [266] * 5 + [268] * 5
    )
    for constant, dunsparce, tandemaus in (
        (0, 10255, 10257),
        (4294967200, 10255, 10257),
        (1, 982, 925),
        (99, 982, 925),
        (4294967201, 982, 925),
    ):
        assert evolves(206, constant) == dunsparce
        assert evolves(924, constant) == tandemaus
    # Other species have no such split.
    assert evolves(848, 0) is None


def test_a_record_without_ivs_evolves_like_the_object_made_from_it():
    """PokemonObject loads missing IVs as 15."""
    outcomes = set()
    for gender in "MF":
        for nature in ("Hardy", "Lonely"):
            traits = {"gender": gender, "nature": nature}
            loaded = SimpleNamespace(iv=dict.fromkeys(IVS, 15), **traits)
            wanted = evolution_by_constant(265, loaded)
            for missing in ({}, None):
                record = {"iv": missing, **traits}
                assert evolution_by_constant(265, record) == wanted
                assert evolution_by_constant(265, SimpleNamespace(**record)) == wanted
            outcomes.add(wanted)
    assert outcomes == {266, 268}
