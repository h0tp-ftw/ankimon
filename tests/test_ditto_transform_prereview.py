"""Regression tests for Ditto Transform, Imposter, and Shields Down interactions."""

from types import SimpleNamespace

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine import constants, find_state_instructions
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon, StateMutator
from Ankimon.poke_engine_hooks.ability_rules import shields_down
from Ankimon.poke_engine_hooks.patches.moves import (
    _copied_transform_payload,
    _transform_instructions,
)


def _engine_pokemon(
    species_id,
    *,
    hp=120,
    maxhp=120,
    ability="shieldsdown",
    types=("rock", "flying"),
    attack=80,
    defense=120,
    special_attack=80,
    special_defense=120,
    speed=80,
    moves=None,
    volatile_status=None,
):
    return EnginePokemon(
        identifier=species_id,
        level=50,
        types=list(types),
        hp=hp,
        maxhp=maxhp,
        ability=ability,
        item=None,
        attack=attack,
        defense=defense,
        special_attack=special_attack,
        special_defense=special_defense,
        speed=speed,
        nature="hardy",
        evs=(0, 0, 0, 0, 0, 0),
        volatile_status=set(volatile_status or ()),
        moves=list(moves or [{constants.ID: "tackle", constants.CURRENT_PP: 35, constants.DISABLED: False}]),
    )


def _battler(name, speed, attacks, *, ability="imposter", individual_id=None):
    return SimpleNamespace(
        name=name,
        display_name=name.title(),
        individual_id=individual_id or f"{name}-1",
        level=50,
        hp=120,
        current_hp=120,
        max_hp=120,
        ability=ability,
        held_item=None,
        attacks=list(attacks),
        battle_status="fighting",
        stats={
            "hp": 120,
            "atk": 100,
            "def": 100,
            "spa": 100,
            "spd": 100,
            "spe": speed,
        },
        to_poke_engine_Pokemon=lambda: _engine_pokemon(
            name,
            ability=ability,
            types=("normal",),
            attack=100,
            defense=100,
            special_attack=100,
            special_defense=100,
            speed=speed,
            moves=[
                {constants.ID: m.lower().replace(" ", ""), constants.CURRENT_PP: 10, constants.DISABLED: False}
                for m in attacks
            ],
        ),
    )


def test_transformed_meteor_minior_keeps_copied_stats():
    ditto_as_meteor = _engine_pokemon(
        "miniormeteor",
        hp=120,
        maxhp=120,
        attack=80,
        defense=120,
        special_attack=80,
        special_defense=120,
        speed=80,
        volatile_status={constants.TRANSFORM},
    )
    foe = _engine_pokemon("rattata", ability="runaway", types=("normal",))
    state = bridge.State(
        bridge.reset_side(ditto_as_meteor),
        bridge.reset_side(foe),
        None,
        None,
        False,
    )

    assert shields_down._stats_shown(ditto_as_meteor) == {}
    assert find_state_instructions.get_effective_speed(state, state.user) == 80


def test_transform_copies_current_shields_down_form_stats():
    # Healthy Core-species Minior has Shields Down active (Meteor form stats).
    healthy_core_minior = _engine_pokemon(
        "minior",
        hp=120,
        maxhp=120,
        attack=120,
        defense=80,
        special_attack=120,
        special_defense=80,
        speed=140,
    )
    expected_meteor = shields_down._stats_shown(healthy_core_minior)
    assert expected_meteor["attack"] < healthy_core_minior.attack
    assert expected_meteor["defense"] > healthy_core_minior.defense
    assert expected_meteor["speed"] < healthy_core_minior.speed

    payload = _copied_transform_payload(healthy_core_minior, None)
    assert payload[2] == expected_meteor["attack"]
    assert payload[3] == expected_meteor["defense"]
    assert payload[4] == expected_meteor["special_attack"]
    assert payload[5] == expected_meteor["special_defense"]
    assert payload[6] == expected_meteor["speed"]

    # Applying Transform mutator copies Meteor stats and freezes them.
    ditto = _engine_pokemon(
        "ditto",
        ability="limber",
        types=("normal",),
        attack=68,
        defense=68,
        special_attack=68,
        special_defense=68,
        speed=68,
        moves=[{constants.ID: "transform", constants.CURRENT_PP: 10, constants.DISABLED: False}],
    )
    state = bridge.State(
        bridge.reset_side(ditto),
        bridge.reset_side(healthy_core_minior),
        None,
        None,
        False,
    )
    mutator = StateMutator(state)
    instrs = _transform_instructions(mutator, constants.USER)
    mutator.apply(instrs)

    assert state.user.active.attack == expected_meteor["attack"]
    assert state.user.active.defense == expected_meteor["defense"]
    assert state.user.active.speed == expected_meteor["speed"]
    assert shields_down._stats_shown(state.user.active) == {}


def test_opponent_untransformed_imposter_does_not_copy_on_companion_switch():
    player_ditto = _battler("ditto", speed=120, attacks=["Transform"], individual_id="user-ditto")
    wild_ditto = _battler("ditto", speed=60, attacks=["Transform"], individual_id="wild-ditto")

    state = bridge.prepare_battle_state(player_ditto, wild_ditto, None, 1)
    assert constants.TRANSFORM in state.user.active.volatile_status
    assert constants.TRANSFORM not in state.opponent.active.volatile_status

    pikachu = _battler("pikachu", speed=110, attacks=["Thunderbolt", "Quick Attack"], ability="static")
    enemy_moves = bridge.active_battle_moves(
        state, constants.OPPONENT, wild_ditto, pikachu, bridge.COMPANION_SWITCH
    )
    assert enemy_moves == ["Transform"]
