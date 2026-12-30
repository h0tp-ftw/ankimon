"""Regression and integration tests for Ditto Transform, Imposter, and review fixes (#360, #1539)."""

from types import SimpleNamespace

from Ankimon import poke_engine_hooks as bridge
from Ankimon.functions import battle_functions
from Ankimon.poke_engine import constants, find_state_instructions
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon, StateMutator
from Ankimon.poke_engine_hooks import battle as battle_module
from Ankimon.poke_engine_hooks.ability_rules import shields_down
from Ankimon.poke_engine_hooks.patches.moves import (
    _copied_transform_payload,
    _transform_instructions,
)


class _Translator:
    """Minimal translator echoing recognizable English templates."""

    _TEMPLATES = {
        "battle_multiplier_display": "x{multiplier}",
        "player_attack_announcement": "{pokemon_name} used {attack_name}!",
        "enemy_attack_announcement": "{pokemon_name} used {attack_name}!",
        "battle_effect_transformed": "{pokemon_name} transformed into {target_name}!",
        "effect_stat_change": "{pokemon_name}'s {stat} {direction} by {amount}!",
        "stat_increased": "increased",
        "stat_decreased": "decreased",
        "stat_rose_short": "{stat} rose!",
        "stat_fell_short": "{stat} fell!",
        "volatile_substitute_apply": "{pokemon_name} creates a substitute!",
        "volatile_substitute_still": "{pokemon_name} is behind a substitute!",
        "move_failed": "But it failed!",
    }

    def translate(self, key, **kwargs):
        template = self._TEMPLATES.get(key)
        if template is None:
            return key
        return template.format(**kwargs)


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
    status=None,
    item=None,
    moves=None,
    volatile_status=None,
    attack_boost=0,
    defense_boost=0,
    special_attack_boost=0,
    special_defense_boost=0,
    speed_boost=0,
):
    return EnginePokemon(
        identifier=species_id,
        level=50,
        types=list(types),
        hp=hp,
        maxhp=maxhp,
        ability=ability,
        item=item,
        attack=attack,
        defense=defense,
        special_attack=special_attack,
        special_defense=special_defense,
        speed=speed,
        status=status,
        nature="hardy",
        evs=(0, 0, 0, 0, 0, 0),
        attack_boost=attack_boost,
        defense_boost=defense_boost,
        special_attack_boost=special_attack_boost,
        special_defense_boost=special_defense_boost,
        speed_boost=speed_boost,
        volatile_status=set(volatile_status or ()),
        moves=list(
            moves
            or [
                {
                    constants.ID: "tackle",
                    constants.CURRENT_PP: 35,
                    constants.DISABLED: False,
                }
            ]
        ),
    )


def _battler(
    name,
    speed,
    attacks,
    *,
    ability="imposter",
    types=("normal",),
    hp=120,
    max_hp=120,
    attack=100,
    defense=100,
    special_attack=100,
    special_defense=100,
    status=None,
    held_item=None,
    individual_id=None,
    pokemon_id=132,
):
    return SimpleNamespace(
        id=pokemon_id,
        name=name,
        display_name=name.title(),
        individual_id=individual_id or f"{name}-1",
        level=50,
        hp=hp,
        current_hp=hp,
        max_hp=max_hp,
        type=list(types),
        ability=ability,
        held_item=held_item,
        shiny=False,
        gender="N",
        attacks=list(attacks),
        battle_status=status or "fighting",
        status=status,
        volatile_status=set(),
        stats={
            "hp": max_hp,
            "atk": attack,
            "def": defense,
            "spa": special_attack,
            "spd": special_defense,
            "spe": speed,
        },
        to_poke_engine_Pokemon=lambda: _engine_pokemon(
            name,
            hp=hp,
            maxhp=max_hp,
            ability=ability,
            types=types,
            attack=attack,
            defense=defense,
            special_attack=special_attack,
            special_defense=special_defense,
            speed=speed,
            status=status,
            item=held_item,
            moves=[
                {
                    constants.ID: m.lower().replace(" ", ""),
                    constants.CURRENT_PP: 10,
                    constants.DISABLED: False,
                }
                for m in attacks
            ],
        ),
    )


def _run_turn(
    monkeypatch,
    user,
    enemy,
    user_move,
    enemy_move,
    *,
    state=None,
    reset=None,
):
    monkeypatch.setattr(battle_module, "settings_obj", None)
    if reset is None:
        reset = 1 if state is None else 0
    return bridge.simulate_battle_with_poke_engine(
        user,
        enemy,
        user_move,
        enemy_move,
        mutator_full_reset=reset,
        state=state,
    )


def _lines_for(user, enemy, user_move, enemy_move, battle_info, changes):
    return [
        str(line)
        for line in battle_functions.battle_lines(
            battle_info,
            1.0,
            user,
            enemy,
            user_move,
            enemy_move,
            0,
            0,
            user.hp,
            enemy.hp,
            user.battle_status,
            1,
            _Translator(),
            changes,
            review_based_damage=False,
        )
    ]


def test_transform_copies_battle_state_temporarily_without_mutating_saved_fields(
    monkeypatch,
):
    ditto = _battler(
        "ditto",
        68,
        ["Transform"],
        ability="limber",
        types=("normal",),
        hp=95,
        max_hp=120,
        attack=68,
        defense=68,
        special_attack=68,
        special_defense=68,
    )
    charizard = _battler(
        "charizard",
        130,
        ["Flamethrower", "Air Slash"],
        ability="blaze",
        types=("fire", "flying"),
        hp=150,
        max_hp=150,
        attack=104,
        defense=98,
        special_attack=129,
        special_defense=105,
        pokemon_id=6,
    )

    info, state, *_ = _run_turn(monkeypatch, ditto, charizard, "Transform", "Splash")

    active = state.user.active
    assert constants.TRANSFORM in active.volatile_status
    assert active.id == "charizard"
    assert active.types == ["fire", "flying"]
    assert active.ability == "blaze"
    assert active.attack == 104
    assert active.special_attack == 129
    assert active.speed == 130
    assert active.hp == 95
    assert active.maxhp == 120
    assert [m[constants.ID] for m in active.moves] == ["flamethrower", "airslash"]
    assert all(m[constants.CURRENT_PP] == 5 for m in active.moves)

    # Saved/persisted PokemonObject fields stay untouched.
    assert ditto.name == "ditto"
    assert ditto.attacks == ["Transform"]
    assert ditto.ability == "limber"
    assert ditto.type == ["normal"]
    assert info["state"].user.active.id == "charizard"


def test_imposter_stat_messages_accurate_on_subsequent_turns(monkeypatch):
    # Pre-seed a wild foe at +2 Attack, then enter with Imposter Ditto.
    foe = _battler("machamp", 70, ["Growl", "Splash"], ability="guts")
    ditto = _battler("ditto", 90, ["Transform"], ability="imposter")

    state = bridge.prepare_battle_state(
        _battler("bulbasaur", 60, ["Splash"], ability="overgrow"), foe, None, 1
    )
    state.opponent.active.attack_boost = 2

    # Turn 1: switch in Imposter Ditto; copies +2 Attack.
    info1, state1, *_, changes1 = _run_turn(
        monkeypatch,
        ditto,
        foe,
        "Splash",
        "Splash",
        state=state,
        reset=bridge.COMPANION_SWITCH,
    )
    assert state1.user.active.attack_boost == 2
    assert not getattr(state1, "_ankimon_entry_transform_boosts", {})
    lines1 = _lines_for(ditto, foe, "Splash", "Splash", info1, changes1)
    assert not any("Attack increased" in line for line in lines1)

    # Turn 2: foe uses Growl (+2 -> +1); must say decreased, never increased.
    info2, state2, *_, changes2 = _run_turn(
        monkeypatch, ditto, foe, "Splash", "Growl", state=state1, reset=0
    )
    assert state2.user.active.attack_boost == 1
    lines2 = _lines_for(ditto, foe, "Splash", "Growl", info2, changes2)
    assert any("decreased by 1" in line for line in lines2)
    assert not any("increased" in line for line in lines2)

    # Turn 3: foe uses Growl (+1 -> 0); must still report decrease.
    info3, state3, *_, changes3 = _run_turn(
        monkeypatch, ditto, foe, "Splash", "Growl", state=state2, reset=0
    )
    assert state3.user.active.attack_boost == 0
    lines3 = _lines_for(ditto, foe, "Splash", "Growl", info3, changes3)
    assert any("decreased by 1" in line for line in lines3)
    assert not any("increased" in line for line in lines3)


def test_transform_against_intimidate_no_false_attack_increase(monkeypatch):
    # Player Ditto uses Transform against wild Intimidate Gyarados.
    ditto = _battler("ditto", 100, ["Transform"], ability="limber")
    gyarados = _battler(
        "gyarados", 90, ["Splash"], ability="intimidate", types=("water", "flying"), pokemon_id=130
    )
    info, state, *_, changes = _run_turn(monkeypatch, ditto, gyarados, "Transform", "Splash")
    assert state.user.active.attack_boost == 0
    lines = _lines_for(ditto, gyarados, "Transform", "Splash", info, changes)
    assert any("Ditto's Attack decreased by 1" in line for line in lines)
    assert not any("Ditto's Attack increased" in line for line in lines)

    # Symmetric case: wild Ditto uses Transform against player Intimidate Gyarados.
    player_gyarados = _battler(
        "gyarados",
        90,
        ["Splash"],
        ability="intimidate",
        types=("water", "flying"),
        individual_id="player-gyara",
        pokemon_id=130,
    )
    wild_ditto = _battler(
        "ditto", 100, ["Transform"], ability="limber", individual_id="wild-ditto"
    )
    info_w, state_w, *_, changes_w = _run_turn(
        monkeypatch, player_gyarados, wild_ditto, "Splash", "Transform"
    )
    assert state_w.opponent.active.attack_boost == 0
    lines_w = _lines_for(player_gyarados, wild_ditto, "Splash", "Transform", info_w, changes_w)
    assert any("Ditto's Attack decreased by 1" in line for line in lines_w)
    assert not any("Ditto's Attack increased" in line for line in lines_w)


def test_imposter_turn1_message_order_and_no_duplicate_substitute(monkeypatch):
    ditto = _battler("ditto", 120, ["Transform"], ability="imposter")
    charizard = _battler(
        "charizard", 100, ["Substitute"], ability="blaze", types=("fire", "flying"), pokemon_id=6
    )

    info, _state, *_, changes = _run_turn(
        monkeypatch, ditto, charizard, "Substitute", "Splash"
    )
    lines = _lines_for(ditto, charizard, "Substitute", "Splash", info, changes)

    transformed_idx = next(
        i for i, line in enumerate(lines) if "Ditto transformed into Charizard!" in line
    )
    used_idx = next(
        i for i, line in enumerate(lines) if "Ditto used Substitute!" in line
    )
    assert transformed_idx < used_idx

    sub_lines = [line for line in lines if "creates a substitute" in line]
    assert len(sub_lines) == 1


def test_random_battle_moves_avoids_mew_softlock_on_status_only_foes():
    assert bridge.random_battle_moves(["Transform", "Psychic"], ["Splash"]) == [
        "Psychic"
    ]
    assert bridge.random_battle_moves(["Transform", "Psychic"], ["Transform"]) == [
        "Psychic"
    ]
    assert bridge.random_battle_moves(["Transform"], ["Splash"]) == ["Transform"]
    assert bridge.random_battle_moves(["Transform", "Psychic"], ["Flamethrower"]) == [
        "Transform",
        "Psychic",
    ]


def test_fainted_wild_ditto_reverts_types_and_appearance(monkeypatch):
    player = _battler(
        "charizard",
        130,
        ["Flamethrower"],
        ability="blaze",
        types=("fire", "flying"),
        pokemon_id=6,
    )
    wild_ditto = _battler(
        "ditto", 80, ["Transform"], ability="imposter", types=("normal",), hp=120
    )

    info, state, *_ = _run_turn(monkeypatch, player, wild_ditto, "Splash", "Splash")
    assert constants.TRANSFORM in state.opponent.active.volatile_status
    assert bridge.current_wild_types(state, wild_ditto) == ["fire", "flying"]
    assert bridge.transformed_appearance(state, constants.OPPONENT, player, wild_ditto) is not None

    wild_ditto.hp = 0
    wild_ditto.current_hp = 0
    state.opponent.active.hp = 0
    assert bridge.current_wild_types(state, wild_ditto) == ["normal"]
    assert bridge.transformed_appearance(state, constants.OPPONENT, player, wild_ditto) is None
    assert info["state"] is not None


def test_paralysis_blocking_transform_under_neutralizing_gas_keeps_ability(monkeypatch):
    from Ankimon.poke_engine_hooks.ability_rules.suppression import (
        EngineView,
        SteppedMutator,
        masks,
    )

    ditto = _battler(
        "ditto", 120, ["Transform"], ability="limber", status=constants.PARALYZED
    )
    weezing = _battler(
        "weezing",
        80,
        ["Splash"],
        ability="neutralizinggas",
        types=("poison",),
        pokemon_id=110,
    )
    state = bridge.prepare_battle_state(ditto, weezing, None, 1)
    view = EngineView(
        lambda: masks(state.user.active, state.opponent.active, attacking=True)
    )
    with view:
        assert state.user.active.ability is None
        mutator = SteppedMutator(StateMutator(state), view)
        instrs = _transform_instructions(mutator, constants.USER)
        mutator.apply(instrs)
        mutator.reverse(instrs)
    assert state.user.active.ability == "limber"


def test_future_sight_uses_mew_stats_after_transform_and_switch(monkeypatch):
    mew = _battler(
        "mew",
        130,
        ["Future Sight", "Transform"],
        ability="synchronize",
        types=("psychic",),
        special_attack=140,
        pokemon_id=151,
    )
    magikarp = _battler(
        "magikarp",
        50,
        ["Splash"],
        ability="swiftswim",
        types=("water",),
        hp=200,
        max_hp=200,
        special_attack=30,
        special_defense=60,
        pokemon_id=129,
    )
    low_spa_ally = _battler(
        "rattata",
        100,
        ["Splash"],
        ability="runaway",
        types=("normal",),
        special_attack=40,
        individual_id="ally-rattata",
        pokemon_id=19,
    )

    # Turn 1: Mew sets Future Sight (counters down from 3).
    _, state, *_ = _run_turn(monkeypatch, mew, magikarp, "Future Sight", "Splash")
    assert state.user.future_sight[0] > 0
    assert state.user.future_sight[1] == "mew"

    # Turn 2: Mew Transforms into low-SpA Magikarp.
    _, state, *_ = _run_turn(
        monkeypatch, mew, magikarp, "Transform", "Splash", state=state, reset=0
    )
    assert state.user.active.id == "magikarp"
    assert state._ankimon_future_sight_user is not None
    assert state._ankimon_future_sight_user.id == "mew"
    assert state._ankimon_future_sight_user.special_attack == 140

    # Turn 3: Switch out to low-SpA Rattata; saved Future Sight user must stay Mew.
    state = bridge.prepare_battle_state(
        low_spa_ally, magikarp, state, bridge.COMPANION_SWITCH
    )
    assert state._ankimon_future_sight_user.id == "mew"
    assert state._ankimon_future_sight_user.special_attack == 140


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

    ditto = _engine_pokemon(
        "ditto",
        ability="limber",
        types=("normal",),
        attack=68,
        defense=68,
        special_attack=68,
        special_defense=68,
        speed=68,
        moves=[
            {
                constants.ID: "transform",
                constants.CURRENT_PP: 10,
                constants.DISABLED: False,
            }
        ],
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
    player_ditto = _battler(
        "ditto", 120, ["Transform"], ability="imposter", individual_id="user-ditto"
    )
    wild_ditto = _battler(
        "ditto", 60, ["Transform"], ability="imposter", individual_id="wild-ditto"
    )

    state = bridge.prepare_battle_state(player_ditto, wild_ditto, None, 1)
    assert constants.TRANSFORM in state.user.active.volatile_status
    assert constants.TRANSFORM not in state.opponent.active.volatile_status

    pikachu = _battler(
        "pikachu", 110, ["Thunderbolt", "Quick Attack"], ability="static", pokemon_id=25
    )
    enemy_moves = bridge.active_battle_moves(
        state, constants.OPPONENT, wild_ditto, pikachu, bridge.COMPANION_SWITCH
    )
    assert enemy_moves == ["Transform"]


def test_transform_reports_status_cured_by_copied_ability(monkeypatch):
    ditto = _battler(
        "ditto",
        100,
        ["Transform"],
        ability="limber",
        status=constants.POISON,
        individual_id="poisoned-ditto",
    )
    # Mirror PokemonObject.to_poke_engine_Pokemon reading the live battle_status.
    ditto.to_poke_engine_Pokemon = lambda: _engine_pokemon(
        "ditto",
        hp=ditto.hp,
        maxhp=ditto.max_hp,
        ability=ditto.ability,
        types=ditto.type,
        attack=ditto.stats["atk"],
        defense=ditto.stats["def"],
        special_attack=ditto.stats["spa"],
        special_defense=ditto.stats["spd"],
        speed=ditto.stats["spe"],
        status=None if ditto.battle_status == "fighting" else ditto.battle_status,
        moves=[
            {
                constants.ID: "transform",
                constants.CURRENT_PP: 10,
                constants.DISABLED: False,
            }
        ],
    )
    snorlax = _battler(
        "snorlax",
        50,
        ["Splash"],
        ability="immunity",
        types=("normal",),
        pokemon_id=143,
    )

    info, state, *_ = _run_turn(monkeypatch, ditto, snorlax, "Transform", "Splash")
    assert state.user.active.ability == "immunity"
    assert state.user.active.status is None
    assert [
        constants.MUTATOR_REMOVE_STATUS,
        constants.USER,
        constants.POISON,
    ] in info["instructions"]

    battle_functions.update_pokemon_battle_status(info, snorlax, ditto)
    assert ditto.battle_status == "fighting"

    next_foe = _battler(
        "rattata", 60, ["Splash"], ability="runaway", types=("normal",), pokemon_id=19
    )
    next_state = bridge.prepare_battle_state(ditto, next_foe, None, 1)
    assert next_state.user.active.status is None


def test_mobile_turn_moves_filters_transform_against_status_only_foe(monkeypatch):
    from Ankimon.functions import mobile_sync

    mew = _battler(
        "mew",
        130,
        ["Transform", "Psychic"],
        ability="synchronize",
        types=("psychic",),
        pokemon_id=151,
    )
    magikarp = _battler(
        "magikarp",
        50,
        ["Splash"],
        ability="swiftswim",
        types=("water",),
        pokemon_id=129,
    )
    monkeypatch.setattr(mobile_sync.random, "choice", lambda seq: seq[0])

    assert mobile_sync._mobile_turn_moves(mew, magikarp, None, 1, 1.0) == (
        "Psychic",
        "Splash",
    )
    assert mobile_sync._mobile_turn_moves(magikarp, mew, None, 1, 1.0) == (
        "Splash",
        "Psychic",
    )

    pikachu = _battler(
        "pikachu",
        110,
        ["Thunderbolt"],
        ability="static",
        types=("electric",),
        pokemon_id=25,
    )
    assert mobile_sync._mobile_turn_moves(mew, pikachu, None, 1, 1.0) == (
        "Transform",
        "Thunderbolt",
    )

    forced_state = SimpleNamespace(
        user=SimpleNamespace(active=SimpleNamespace(id="mew", forced_move=lambda: "Transform")),
        opponent=SimpleNamespace(active=SimpleNamespace(forced_move=lambda: None)),
    )
    assert mobile_sync._mobile_turn_moves(mew, magikarp, forced_state, 0, 1.0) == (
        "Transform",
        "Splash",
    )
