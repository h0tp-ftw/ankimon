"""Automatic level-up choices using real move and species data (#1191)."""

import pytest

from test_xp_share_moves import xp_share  # noqa: F401


@pytest.fixture
def choose(xp_share):
    """Use the isolated headless services, with dialogs forbidden."""
    s = xp_share
    s.settings["battle.auto_move_replacement"] = True

    def select(moves, offered, **pokemon):
        original = moves.copy()
        result = s.trainer.fit_new_moves(
            s.logger, "Test", moves, offered, pokemon=pokemon
        )
        assert moves == original
        s.ui.choose_moveset.assert_not_called()
        return result

    return select


def test_physical_and_special_attackers_choose_different_moves(choose):
    moves = ["firepunch", "icebeam", "surf", "earthquake"]
    for attack, special, expected in [
        (160, 60, "firepunch"),
        (60, 160, "flamethrower"),
    ]:
        chosen = choose(
            moves,
            ["flamethrower"],
            type=["Fire"],
            stats={"atk": attack, "spa": special},
        )
        assert chosen == [expected, *moves[1:]]


def test_same_type_bonus_and_accuracy_can_change_the_decision(choose):
    moves = ["flamethrower", "surf", "icebeam", "earthquake"]
    assert choose(moves, ["thunder"], type=["Water"]) == moves
    chosen = choose(moves, ["thunder"], type=["Electric"])
    assert chosen == ["flamethrower", "thunder", "icebeam", "earthquake"]
    # Thunder has more raw power, but Thunderbolt hits more reliably.
    upgraded = choose(chosen, ["thunderbolt"], type=["Electric"])
    assert upgraded == ["flamethrower", "thunderbolt", "icebeam", "earthquake"]
    assert choose(upgraded, ["thunder"], type=["Electric"]) == upgraded


def test_coverage_beats_redundant_power_and_two_turn_moves(choose):
    moves = ["flamethrower", "fireblast", "blastburn", "heatwave"]
    assert choose(moves, ["icebeam"], type=["Fire"]) == [
        "flamethrower",
        "fireblast",
        "icebeam",
        "heatwave",
    ]


def test_ties_unknown_and_self_ko_offers_keep_existing_slots(choose):
    moves = ["tackle", "icebeam", "shadowball", "earthquake"]
    assert choose(moves, ["scratch", "missing", "explosion", "steelbeam"]) == moves
    legacy = ["Old Custom Move", "growl", "Quick Attack", "icebeam"]
    assert choose(legacy, ["quick-attack", "surf", "Surf"]) == [
        "Old Custom Move",
        "surf",
        "Quick Attack",
        "icebeam",
    ]


@pytest.mark.parametrize(
    "species,required",
    [("Bonsly", "mimic"), ("Stantler", "psyshieldbash")],
)
def test_learn_and_retain_moves_needed_for_evolution(choose, species, required):
    moves = ["icebeam", "thunderbolt", "flamethrower", "surf"]
    chosen = choose(moves, [required], name=species)
    assert required in chosen
    assert required in choose(chosen, ["earthquake", "shadowball"], name=species)


def test_eevee_keeps_a_fairy_move_but_never_picks_one_up(choose):
    # Knowing one makes Eevee a Sylveon, by day and by night.
    moves = ["icebeam", "thunderbolt", "growl", "surf"]
    assert choose(moves, ["babydolleyes", "charm"], name="Eevee") == moves
    assert choose(moves[:3], ["babydolleyes"], name="Eevee") == moves[:3]
    chosen = choose(
        ["icebeam", "babydolleyes", "growl", "surf"],
        ["earthquake", "shadowball", "flamethrower"],
        name="Eevee",
    )
    assert chosen[1] == "babydolleyes" and "growl" not in chosen


def test_repeated_trade_move_is_replaced_in_place(choose):
    moves = ["Quick Attack", "growl", "quick-attack", "surf"]
    assert choose(moves, ["quickattack", "icebeam"]) == [
        "Quick Attack",
        "growl",
        "icebeam",
        "surf",
    ]


def test_automatic_choice_never_loses_the_last_attack_to_support(choose):
    # Constrict is so weak here that four support moves would score higher.
    chosen = choose(
        ["constrict", "sleeppowder", "leechseed", "recover"],
        ["spore", "synthesis"],
        name="Kadabra",
    )
    assert "constrict" in chosen


@pytest.mark.parametrize(
    "move",
    [
        "suckerpunch",
        "counter",
        "futuresight",  # Does nothing until two turns later.
        "steelroller",  # Needs terrain.
        "poltergeist",  # Needs a foe with an item.
        "endeavor",
        "painsplit",
    ],
)
def test_move_that_cannot_hit_on_a_normal_review_does_not_replace_a_reliable_move(
    choose, move
):
    moves = ["quickattack", "sleeppowder", "recover", "synthesis"]
    assert choose(moves, [move], name="Lucario") == moves


@pytest.mark.parametrize("move", ["bellydrum", "clangoroussoul", "filletaway"])
def test_move_that_costs_hp_is_never_taught(choose, move):
    # A second use in one battle would knock the Pokémon out.
    moves = ["tackle", "growl", "leer", "splash"]
    assert choose(moves, [move]) == moves
    # A free slot is better left free.
    assert choose(moves[:3], [move]) == moves[:3]
    assert choose(moves[:3], [move, "surf"]) == [*moves[:3], "surf"]


@pytest.mark.parametrize("move", ["seismictoss", "lowkick", "nightshade", "superfang"])
def test_supported_fixed_and_variable_damage_can_replace_a_weaker_move(choose, move):
    moves = ["splash", "growl", "leer", "tackle"]
    assert choose(moves, [move]) == [move, *moves[1:]]


def test_flat_damage_is_worth_less_at_a_high_level(choose):
    moves = ["thunderbolt", "flashcannon", "triattack", "thunderwave"]
    assert choose(moves, ["sonicboom"], name="Magneton", level=100) == moves
    moves = ["ember", "growl", "leer", "tackle"]
    assert "dragonrage" in choose(moves, ["dragonrage"], name="Charmander", level=10)


def test_power_is_what_the_engine_deals(choose):
    from Ankimon.poke_engine_hooks import move_learning_data

    expected = {
        "tackle": 40,
        "bulletseed": 80,  # Several hits land as one.
        "dragondarts": 100,
        "surgingstrikes": 112.5,
        "lowkick": 60,  # From the foe's weight.
        "gyroball": 26,  # From both speeds.
        "hyperbeam": 150,
    }
    data = move_learning_data(expected, "Bulbasaur", 50, ["grass"], {})
    assert {name: move["basePower"] for name, (move, _) in data.items()} == expected
    assert all(len(factors) == 18 and any(factors) for _, factors in data.values())


def test_multi_hit_moves_are_not_mistaken_for_weak_ones(choose):
    moves = ["dragondarts", "dragonbreath", "assurance", "quickattack"]
    assert "dragondarts" in choose(moves, ["hex"], name="Dragapult", level=18)
    chosen = choose(
        ["swift", "sing", "pound", "leer"], ["tailslap"], name="Minccino", level=32
    )
    assert "tailslap" in chosen


@pytest.mark.parametrize(
    "known,offered", [("bodyslam", "doubleedge"), ("bulldoze", "dig")]
)
def test_recoil_and_two_turn_moves_are_worth_less_than_their_power(
    choose, known, offered
):
    moves = [known, "icebeam", "thunderbolt", "flamethrower"]
    assert choose(moves, [offered]) == moves


@pytest.mark.parametrize(
    "nature,trained,expected",
    [("adamant", "atk", "firepunch"), ("modest", "spa", "flamethrower")],
)
def test_nature_and_training_decide_which_attack_fits(
    choose, nature, trained, expected
):
    # An evolved Pokémon is saved with its species' base stats as its stats.
    base = {"hp": 78, "atk": 84, "def": 78, "spa": 109, "spd": 85, "spe": 100}
    moves = ["firepunch", "airslash", "earthquake", "icebeam"]
    chosen = choose(
        moves,
        ["flamethrower"],
        name="Charizard",
        type=["Fire", "Flying"],
        level=36,
        stats=base,
        base_stats=base,
        iv=dict.fromkeys(base, 31),
        ev={trained: 252},
        nature=nature,
    )
    assert chosen == [expected, *moves[1:]]


def test_a_long_queue_is_considered_from_the_first_move_to_the_last(choose):
    filler = ["scratch", "pound", "tailwhip", "harden", "withdraw", "defensecurl"]
    chosen = choose(
        ["tackle", "growl", "leer", "splash"],
        ["icebeam", *filler, "sandattack", "smokescreen", "earthquake"],
    )
    assert {"icebeam", "earthquake"} <= set(chosen)


def test_a_legacy_set_of_more_than_four_moves_is_left_alone(choose):
    moves = ["tackle", "growl", "vinewhip", "leechseed", "leer"]
    assert choose(moves, ["earthquake"]) == moves


def test_unavailable_scoring_preserves_moves_without_prompting(choose, monkeypatch):
    from Ankimon import poke_engine_hooks as bridge

    def unavailable(*_):
        raise ValueError("Move table unavailable")

    monkeypatch.setattr(bridge, "move_learning_data", unavailable)
    moves = ["tackle", "growl", "vinewhip", "leechseed"]
    assert choose(moves, ["earthquake"]) == moves
    assert choose(moves[:3], ["earthquake"]) == [*moves[:3], "earthquake"]
