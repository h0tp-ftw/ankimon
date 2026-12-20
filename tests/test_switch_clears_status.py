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
        module._status_rest_since.clear()
        yield SimpleNamespace(PokemonObject=module.PokemonObject, module=module)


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


HOUR = 60 * 60


def test_a_benched_pokemon_keeps_resting_off_its_status(real):
    rest = real.module.rest_lasting_status
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "par"
    assert rest(main, 1000.0) is False  # A starts resting, at full HP

    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    main.update_stats(**_row("a"))  # back after a night on the bench
    assert main.battle_status == "par"
    assert rest(main, 1000.0 + 8 * HOUR) is True
    assert main.battle_status == "fighting"

    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"  # the cure went to the bench too


def test_a_status_that_ended_does_not_leave_its_clock_behind(real):
    rest = real.module.rest_lasting_status
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "par"
    rest(main, 1000.0)
    main.battle_status = "fighting"  # cured some other way (a healing swap)
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    main.update_stats(**_row("a"))
    main.battle_status = "brn"  # a new status, days later
    assert rest(main, 1000.0 + 72 * HOUR) is False
    assert main.battle_status == "brn"


def test_rest_that_heals_a_benched_pokemon_to_full_cures_its_status(real):
    from Ankimon.functions.hp_recovery import credit_rest

    main = real.PokemonObject(**_row("a"))
    main.battle_status = "psn"
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))  # A benched

    class RestDB:
        def __init__(self, healed_row):
            self.healed_row = healed_row

        def regenerate_pokemon_hp(self, individual_id, heal=True):
            return {individual_id: 5}

        def get_pokemon(self, individual_id):
            return dict(self.healed_row)

    # Rested but still wounded: its rest clock is still running.
    credit_rest(RestDB({**_row("a"), "hp_regen_at": 1.0}), _row("a"))
    candidate = copy.copy(main)
    candidate.update_stats(**_row("a"))
    assert candidate.battle_status == "psn"

    # Rested to full HP: the clock is gone, and so is the poison.
    credit_rest(RestDB(_row("a")), _row("a"))
    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"


# --- PR #1150 review ---------------------------------------------------------


class _Settings:
    def __init__(self, **values):
        self.values = values

    def get(self, key, default=None):
        return self.values.get(key, default)


def test_natural_cure_leaves_its_status_behind(real):
    main = real.PokemonObject(**{**_row("blissey"), "ability": "Natural Cure"})
    main.battle_status = "psn"
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    main.update_stats(**{**_row("blissey"), "ability": "Natural Cure"})
    assert main.battle_status == "fighting"


def _start_battle(real, monkeypatch, main, foe):
    from Ankimon import battle_loop
    from Ankimon.functions.ankimon_hooks_to_poke_engine import prepare_battle_state

    state = prepare_battle_state(main, foe, None, 1)
    monkeypatch.setattr(real.module.services, "main_pokemon", main)
    monkeypatch.setattr(real.module.services, "settings", _Settings())
    monkeypatch.setattr(battle_loop._state, "new_state", state)
    monkeypatch.setattr(battle_loop._state, "mutator_full_reset", 0)
    return state


def test_traced_natural_cure_only_applies_to_the_active_individual(real, monkeypatch):
    row = {**_row("a", "Gardevoir", 282), "ability": "Trace"}
    main = real.PokemonObject(**row)
    foe = real.PokemonObject(
        **{**_row("wild", "Blissey", 242), "ability": "Natural Cure"}
    )
    state = _start_battle(real, monkeypatch, main, foe)
    assert state.user.active.ability == "naturalcure"

    main.battle_status = "tox"
    real.module.bench_outgoing(main)
    assert real.module.benched_status("a") == "fighting"
    assert main.ability == "Trace"

    # A second Gardevoir can switch out before the next review rebuilds the battle.
    main.update_stats(**{**row, "individual_id": "b"}, bench=False)
    main.battle_status = "tox"
    real.module.bench_outgoing(main)
    assert real.module.benched_status("b") == "tox"


@pytest.mark.parametrize(
    "item, expected", [(None, "tox"), ("ability-shield", "fighting")]
)
def test_neutralizing_gas_suppresses_natural_cure_unless_shielded(
    real, monkeypatch, item, expected
):
    main = real.PokemonObject(
        **{**_row("a", "Blissey", 242), "ability": "Natural Cure"}, held_item=item
    )
    foe = real.PokemonObject(
        **{**_row("wild", "Weezing", 110), "ability": "Neutralizing Gas"}
    )
    _start_battle(real, monkeypatch, main, foe)
    main.battle_status = "tox"
    real.module.bench_outgoing(main)
    assert real.module.benched_status("a") == expected


def test_a_healing_swap_cures_the_pokemon_leaving(real, monkeypatch):
    """The classic swap rule heals both Pokemon, so the outgoing one is not
    poisoned when it comes back after the rule is turned off."""
    services = real.module.services
    monkeypatch.setattr(
        services, "settings", _Settings(**{"battle.heal_on_swap": True}), raising=False
    )
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "psn"
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))

    services.settings = _Settings(**{"battle.heal_on_swap": False})
    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"


def test_closing_the_profile_forgets_every_benched_status(real):
    rest = real.module.rest_lasting_status
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "par"
    rest(main, 1000.0)
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    assert real.module._benched_statuses and real.module._status_rest_since

    real.module.clear_session_statuses()

    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"
    assert not real.module._status_rest_since


def test_closing_the_profile_cures_the_active_pokemon_too(real, monkeypatch):
    """Reopening the profile reloads the same individual, which keeps its live
    status; a later switch would then bench it again."""
    import Ankimon.battle_loop as battle_loop

    published = []
    monkeypatch.setattr(battle_loop, "publish_active_status", published.append)
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "tox"

    real.module.clear_session_statuses(main)

    assert main.battle_status == "fighting"
    assert published == [main]  # the ongoing battle's copy is cured as well
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    assert "a" not in real.module._benched_statuses


def test_evolving_cures_the_active_pokemon_and_its_battle(real, monkeypatch):
    """Evolution's reload keeps the same individual's live status, so the
    cure must reach the live Pokémon and the ongoing battle directly."""
    import Ankimon.battle_loop as battle_loop

    published = []
    monkeypatch.setattr(battle_loop, "publish_active_status", published.append)
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "brn"
    real.module.rest_lasting_status(main, 1000.0)

    real.module.cure_status("a", main)

    assert main.battle_status == "fighting"
    assert published == [main]
    assert not real.module._status_rest_since


def test_evolving_a_benched_pokemon_leaves_the_active_one_alone(real, monkeypatch):
    import Ankimon.battle_loop as battle_loop

    published = []
    monkeypatch.setattr(battle_loop, "publish_active_status", published.append)
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "par"
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))
    main.battle_status = "slp"

    real.module.cure_status("a", main)

    assert main.battle_status == "slp" and not published
    main.update_stats(**_row("a"))
    assert main.battle_status == "fighting"


def test_restarting_rest_keeps_the_status_but_drops_its_clock(real):
    rest = real.module.rest_lasting_status
    main = real.PokemonObject(**_row("a"))
    main.battle_status = "slp"
    rest(main, 1000.0)
    # A round that woke it and put it back to sleep restarts the clock.
    real.module.restart_status_rest("a")
    assert rest(main, 1000.0 + 8 * HOUR) is False  # restarted now, not at 1000
    assert main.battle_status == "slp"
    assert rest(main, 1000.0 + 16 * HOUR) is True


def test_rest_that_heals_to_full_marks_the_record_cured(real):
    """Reloading the active Pokemon keeps its live status unless the record
    marks a cure, so the cure has to be in the record."""
    from Ankimon.functions.hp_recovery import credit_rest

    class RestDB:
        def regenerate_pokemon_hp(self, individual_id, heal=True):
            return {individual_id: 5}

        def get_pokemon(self, individual_id):
            return _row("a")

    main = real.PokemonObject(**_row("a"))
    main.battle_status = "psn"
    rested = credit_rest(RestDB(), _row("a"))
    assert rested[real.module.REST_CURED_KEY] is True
    # same individual: a live reload
    main.update_stats(**real.module.with_session_status(rested))
    assert main.battle_status == "fighting"


def test_a_preview_load_benches_nothing(real):
    """Smart Battle previews each team member on a copy of the active Pokemon.
    A preview that keeps the active Pokemon out must not touch its session
    status or its rest toward a cure (Natural Cure would wipe that clock)."""
    rest = real.module.rest_lasting_status
    main = real.PokemonObject(**{**_row("blissey"), "ability": "Natural Cure"})
    main.battle_status = "psn"
    rest(main, 1000.0)

    candidate = copy.copy(main)
    candidate.update_stats(bench=False, **_row("b", name="Eevee", pokedex_id=133))

    assert "blissey" in real.module._status_rest_since
    assert "blissey" not in real.module._benched_statuses
    assert main.battle_status == "psn"

    # Committing the switch is what benches it.
    real.module.bench_outgoing(main)
    assert "blissey" not in real.module._status_rest_since


def test_a_stale_saved_status_does_not_cure_a_benched_one(real):
    """Evolution saves battle_status="fighting" into the row. A later poison
    goes to the bench with the Pokemon and must come back with it, even though
    the row still holds that old healthy marker."""
    evolved_row = {**_row("a"), "battle_status": "fighting"}
    main = real.PokemonObject(**evolved_row)
    main.battle_status = "psn"
    main.update_stats(**_row("b", name="Eevee", pokedex_id=133))

    main.update_stats(**real.module.with_session_status(evolved_row))
    assert main.battle_status == "psn"

    # The same holds for a live reload of the active Pokemon.
    main.update_stats(**real.module.with_session_status(evolved_row))
    assert main.battle_status == "psn"


@pytest.mark.parametrize(
    "instructions, interrupts",
    [
        ([("damage", "user", 12)], True),
        ([("remove_status", "user", "slp"), ("apply_status", "user", "slp")], True),
        ([("damage", "opponent", 12), ("heal", "user", 5)], False),
        ([("damage", "user", 0)], False),
        ([], False),
    ],
)
def test_a_round_that_hits_or_wakes_the_player_restarts_status_rest(
    instructions, interrupts
):
    from Ankimon.functions.ankimon_hooks_to_poke_engine import (
        round_interrupts_status_rest,
    )

    assert round_interrupts_status_rest({"instructions": instructions}) is interrupts
