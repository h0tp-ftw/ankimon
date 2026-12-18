"""Switching the active Pokemon: each Pokemon keeps its own status.

The live main Pokemon is one shared object: a switch loads the incoming
individual into it (or into a copy of it) through ``update_stats``. A team row
stores no status condition or stat stages, so the copy kept the outgoing
Pokemon's, and a Pokemon that had just come in took poison damage it never
received. As in the games, a lasting status (poison, burn...) goes to the bench
with its Pokemon and comes back with it; confusion and stat stages end.
"""

import copy
import importlib
from types import SimpleNamespace

import pytest

from conftest import isolated_modules

_ISOLATED = (
    "Ankimon.pyobj.database_manager",
    "Ankimon.pyobj.pokemon_obj",
    "Ankimon.functions.battle_functions",
    "Ankimon.business",
)

STATS = {"hp": 50, "atk": 50, "def": 50, "spa": 50, "spd": 50, "spe": 50}
ZERO = {k: 0 for k in STATS}


@pytest.fixture
def real():
    with isolated_modules(extra=_ISOLATED):
        module = importlib.import_module("Ankimon.pyobj.pokemon_obj")
        module._benched_statuses.clear()
        yield SimpleNamespace(PokemonObject=module.PokemonObject)


def _row(individual_id, name="Pikachu", pokedex_id=25):
    return dict(
        name=name,
        id=pokedex_id,
        level=20,
        ability="Static",
        type=["Electric"],
        gender="M",
        growth_rate="medium",
        captured_date="2026-12-01 00:00:00",
        tier="Normal",
        individual_id=individual_id,
        shiny=False,
        base_stats=dict(STATS),
        ev=dict(ZERO),
        iv=dict(ZERO),
        attacks=["Tackle"],
    )


def test_switching_to_another_individual_clears_status(real):
    main = real.PokemonObject(**_row("outgoing"))
    main.battle_status = "psn"
    main.volatile_status = {"confusion"}
    main.stat_stages = {**main.stat_stages, "atk": 2, "spe": -1}

    # The reviewer's switch: copy the live object, load the team row into it.
    incoming = copy.copy(main)
    incoming.update_stats(**_row("incoming", name="Eevee", pokedex_id=133))

    assert incoming.battle_status == "fighting"
    assert incoming.volatile_status == set()
    assert set(incoming.stat_stages.values()) == {0}
    engine = incoming.to_poke_engine_Pokemon()
    assert engine.status is None
    assert engine.attack_boost == 0 and engine.speed_boost == 0


def test_switching_back_restores_the_lasting_status_only(real):
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "psn"
    main.volatile_status = {"confusion"}
    main.stat_stages = {**main.stat_stages, "atk": 2}

    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    assert main.battle_status == "fighting"
    main.battle_status = "par"  # B gets paralysed while it is out

    main.update_stats(**_row("a"))
    assert main.battle_status == "psn"  # A's poison came back with it
    assert main.volatile_status == set()  # its confusion did not
    assert set(main.stat_stages.values()) == {0}  # nor its boosts

    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    assert main.battle_status == "par"


def test_a_cured_or_fainted_pokemon_comes_back_healthy(real):
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "psn"
    main.update_stats(**_row("b"))
    main.update_stats(**_row("a"))
    main.battle_status = "fighting"  # cured while active
    main.update_stats(**_row("b"))
    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"

    main.battle_status = "fainted"
    main.update_stats(**_row("b"))
    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"


def test_loading_a_candidate_does_not_use_up_its_status(real):
    """The auto-switch loads candidates into copies it may throw away."""
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "brn"
    main.update_stats(**_row("b"))  # A benched, burned

    for _ in range(2):
        candidate = copy.copy(main)
        candidate.update_stats(**_row("a"))
        assert candidate.battle_status == "brn"


def test_reloading_the_same_individual_keeps_status(real):
    main = real.PokemonObject(**_row("same"))
    main.battle_status = "psn"

    main.update_stats(**_row("same"))
    assert main.battle_status == "psn"
    main.update_stats(ev={**ZERO, "hp": 4})  # EV training, no individual_id
    assert main.battle_status == "psn"


def test_an_explicit_status_in_the_row_is_kept(real):
    main = real.PokemonObject(**_row("outgoing"))
    main.battle_status = "psn"

    main.update_stats(**_row("incoming"), battle_status="par")
    assert main.battle_status == "par"
