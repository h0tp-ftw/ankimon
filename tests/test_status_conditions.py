import sys
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.functions import battle_functions
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon


class _DummyTranslator:
    def translate(self, key, **kwargs):
        templates = {
            "battle_multiplier_display": "Multiplier: {multiplier}",
            "enemy_attack_announcement": "{pokemon_name} used {attack_name}!",
            "player_attack_announcement": "{pokemon_name} used {attack_name}!",
            "pokemon_is_paralyzed": "{pokemon_name} is paralyzed! It can't move!",
            "pokemon_is_burned": "{pokemon_name} is burned!",
        }
        tpl = templates.get(key, f"{key}:{kwargs}")
        return tpl.format(**kwargs)


def _make_pokemon(name, level=50, speed=100, status=None, moves=None):
    eng = EnginePokemon(
        identifier=name,
        level=level,
        types=("normal",),
        hp=150,
        maxhp=150,
        ability="static",
        item=None,
        attack=100,
        defense=100,
        special_attack=100,
        special_defense=100,
        speed=speed,
        status=status,
    )

    return SimpleNamespace(
        name=name,
        display_name=name.title(),
        level=level,
        hp=eng.hp,
        current_hp=eng.hp,
        max_hp=eng.maxhp,
        attacks=moves or ["Tackle"],
        ability="static",
        type=["Normal"],
        gender="M",
        shiny=False,
        individual_id=f"id-{name}",
        battle_status=status or "fighting",
        volatile_status=set(),
        stat_stages={
            "atk": 0,
            "def": 0,
            "spa": 0,
            "spd": 0,
            "spe": 0,
            "accuracy": 0,
            "evasion": 0,
        },
        stats={
            "hp": eng.maxhp,
            "atk": eng.attack,
            "def": eng.defense,
            "spa": eng.special_attack,
            "spd": eng.special_defense,
            "spe": speed,
        },
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        to_poke_engine_Pokemon=lambda: copy_engine_pokemon(eng),
    )


def copy_engine_pokemon(eng):
    return EnginePokemon(
        identifier=eng.id,
        level=eng.level,
        types=eng.types,
        hp=eng.hp,
        maxhp=eng.maxhp,
        ability=eng.ability,
        item=eng.item,
        attack=eng.attack,
        defense=eng.defense,
        special_attack=eng.special_attack,
        special_defense=eng.special_defense,
        speed=eng.speed,
        status=eng.status,
    )


def test_paralysis_message_only_when_immobilized(monkeypatch):
    # Move-name display is locale-dependent global state; this test is about the
    # message gating, so pin the names instead of inheriting a language.
    monkeypatch.setattr(battle_functions, "format_move_name", lambda name: name.title())
    main_pkmn = _make_pokemon("pikachu", status="par")
    enemy_pkmn = _make_pokemon("rattata")
    translator = _DummyTranslator()

    msg_acted = battle_functions.process_battle_data(
        battle_info={"instructions": [], "user_immobilized": False},
        multiplier=1.0,
        main_pokemon=main_pkmn,
        enemy_pokemon=enemy_pkmn,
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=10,
        dmg_from_enemy_move=0,
        user_hp_after=main_pkmn.hp,
        opponent_hp_after=enemy_pkmn.hp - 10,
        battle_status="par",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Pikachu used Tackle!" in msg_acted
    assert "paralyzed! It can't move!" not in msg_acted

    msg_blocked = battle_functions.process_battle_data(
        battle_info={"instructions": [], "user_immobilized": True},
        multiplier=1.0,
        main_pokemon=main_pkmn,
        enemy_pokemon=enemy_pkmn,
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=0,
        dmg_from_enemy_move=0,
        user_hp_after=main_pkmn.hp,
        opponent_hp_after=enemy_pkmn.hp,
        battle_status="par",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Pikachu is paralyzed! It can't move!" in msg_blocked
    assert "Pikachu used Tackle!" not in msg_blocked


def test_non_immobilizing_status_still_announces_move(monkeypatch):
    monkeypatch.setattr(battle_functions, "format_move_name", lambda name: name.title())
    main_pkmn = _make_pokemon("pikachu", status="brn")
    enemy_pkmn = _make_pokemon("rattata")
    translator = _DummyTranslator()

    msg = battle_functions.process_battle_data(
        battle_info={"instructions": []},
        multiplier=1.0,
        main_pokemon=main_pkmn,
        enemy_pokemon=enemy_pkmn,
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=10,
        dmg_from_enemy_move=0,
        user_hp_after=main_pkmn.hp,
        opponent_hp_after=enemy_pkmn.hp - 10,
        battle_status="brn",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Pikachu used Tackle!" in msg


def _pick_by_prevention(monkeypatch, prevented):
    def _fake_choices(population, weights=None, k=1):
        for outcome in population:
            if bool(outcome.frozen) is prevented:
                return [outcome]
        return [population[0]]

    monkeypatch.setattr(bridge.random, "choices", _fake_choices)


def test_simulate_paralysis_tracks_user_immobilized(monkeypatch):
    monkeypatch.setattr(bridge, "settings_obj", None)
    main_pkmn = _make_pokemon("pikachu", speed=120, status=constants.PARALYZED, moves=["Tackle"])
    enemy_pkmn = _make_pokemon("rattata", speed=80, moves=["Splash"])

    # Deterministic random.choices: first the 75% move branch, then the 25%
    # fully-paralyzed branch.
    picks = []
    for prevented in (False, True):
        _pick_by_prevention(monkeypatch, prevented)
        battle_info, _, _, dmg_user, _, _ = bridge.simulate_battle_with_poke_engine(
            main_pkmn,
            enemy_pkmn,
            "Tackle",
            "Splash",
            mutator_full_reset=1,
            state=None,
        )
        picks.append((battle_info["user_immobilized"], dmg_user))

    assert picks[0][0] is False and picks[0][1] > 0
    assert picks[1][0] is True and picks[1][1] == 0


def _tagged_for(monkeypatch, main_pkmn, enemy_pkmn, user_move, enemy_move, enemy_types=None):
    monkeypatch.setattr(bridge, "settings_obj", None)
    state = bridge.prepare_battle_state(main_pkmn, enemy_pkmn, None, 1, None)
    if enemy_types is not None:
        state.opponent.active.types = tuple(enemy_types)
    return bridge._tagged_state_instructions(
        bridge.StateMutator(state), user_move, enemy_move
    )


def _damages_opponent(outcome):
    return any(
        instr[0] == constants.DAMAGE and instr[1] == constants.OPPONENT
        for instr in outcome.instructions
    )


def test_paralysed_miss_is_not_reported_as_prevented(monkeypatch):
    # A paralysed user can pass its paralysis check and then miss. The miss sets
    # the engine's frozen flag, but the move was used and must be announced.
    main_pkmn = _make_pokemon("pikachu", speed=120, status=constants.PARALYZED, moves=["Stone Edge"])
    enemy_pkmn = _make_pokemon("rattata", speed=80, moves=["Splash"])

    tagged = _tagged_for(monkeypatch, main_pkmn, enemy_pkmn, "stoneedge", "splash")
    misses = [
        outcome
        for outcome, prevented in tagged
        if not prevented and not _damages_opponent(outcome)
    ]
    assert misses, "a paralysed user that passes its check can still miss"


def test_paralysis_is_reported_even_against_an_immune_target(monkeypatch):
    # The Electric/Ground immunity also freezes the state. A fully paralysed user
    # must still be reported as prevented, while a user that passed its check and
    # attacked the immune target is reported as attacking.
    main_pkmn = _make_pokemon("pikachu", speed=120, status=constants.PARALYZED, moves=["Thunderbolt"])
    enemy_pkmn = _make_pokemon("sandshrew", speed=80, moves=["Splash"])

    tagged = _tagged_for(
        monkeypatch,
        main_pkmn,
        enemy_pkmn,
        "thunderbolt",
        "splash",
        enemy_types=["ground"],
    )
    prevented_flags = [prevented for _, prevented in tagged]
    assert True in prevented_flags
    assert False in prevented_flags
    # The internal marker the status check tags its outcomes with must never
    # reach a caller (battle_info instructions are built from these).
    assert not any(
        instruction[0] == bridge._STATUS_BLOCK_OPCODE
        for outcome, _ in tagged
        for instruction in outcome.instructions
    )


def test_status_tagging_survives_an_untagged_live_status_check(monkeypatch):
    # The tagging wrapper is installed at import, on the engine module object it
    # patched. A reload / re-import of that module (as can happen from suite-wide
    # sys.modules churn) leaves the live module with its own untagged check; the
    # turn resolver must re-install tagging on the module it is about to call,
    # otherwise a fully paralysed action is reported as an attack again.
    from Ankimon.poke_engine import instruction_generator

    tagged_check = instruction_generator.get_instructions_from_statuses_that_freeze_the_state

    def untagged_check(*args, **kwargs):
        results = tagged_check(*args, **kwargs)
        for outcome in results:
            outcome.instructions = [
                instruction
                for instruction in outcome.instructions
                if instruction[0] != bridge._STATUS_BLOCK_OPCODE
            ]
        return results

    monkeypatch.setattr(
        instruction_generator,
        "get_instructions_from_statuses_that_freeze_the_state",
        untagged_check,
    )
    main_pkmn = _make_pokemon("pikachu", speed=120, status=constants.PARALYZED, moves=["Thunderbolt"])
    enemy_pkmn = _make_pokemon("sandshrew", speed=80, moves=["Splash"])

    tagged = _tagged_for(
        monkeypatch,
        main_pkmn,
        enemy_pkmn,
        "thunderbolt",
        "splash",
        enemy_types=["ground"],
    )
    assert True in [prevented for _, prevented in tagged]


def test_full_paralysis_is_reported_even_for_splash(monkeypatch):
    # Splash produces no instructions, so "did the user act?" cannot be read from
    # the instruction list. The engine's own freeze flag is used instead, which
    # keeps a fully paralyzed Splash distinguishable from a used one.
    monkeypatch.setattr(bridge, "settings_obj", None)
    main_pkmn = _make_pokemon("pikachu", speed=120, status=constants.PARALYZED, moves=["Splash"])
    enemy_pkmn = _make_pokemon("rattata", speed=80, moves=["Splash"])

    _pick_by_prevention(monkeypatch, True)
    blocked, _, _, _, _, _ = bridge.simulate_battle_with_poke_engine(
        main_pkmn, enemy_pkmn, "Splash", "Splash", mutator_full_reset=1, state=None
    )
    assert blocked["user_immobilized"] is True

    _pick_by_prevention(monkeypatch, False)
    acted, _, _, _, _, _ = bridge.simulate_battle_with_poke_engine(
        main_pkmn, enemy_pkmn, "Splash", "Splash", mutator_full_reset=1, state=None
    )
    assert acted["user_immobilized"] is False
