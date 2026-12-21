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
    [("Bonsly", "mimic"), ("Stantler", "psyshieldbash"), ("Eevee", "babydolleyes")],
)
def test_learn_and_retain_moves_needed_for_evolution(choose, species, required):
    moves = ["icebeam", "thunderbolt", "flamethrower", "surf"]
    chosen = choose(moves, [required], name=species)
    assert required in chosen
    assert required in choose(chosen, ["earthquake", "shadowball"], name=species)


def test_repeated_trade_move_is_replaced_in_place(choose):
    moves = ["Quick Attack", "growl", "quick-attack", "surf"]
    assert choose(moves, ["quickattack", "icebeam"]) == [
        "Quick Attack",
        "growl",
        "icebeam",
        "surf",
    ]


def test_automatic_choice_never_loses_the_last_attack_to_support(choose):
    chosen = choose(
        ["tackle", "sleeppowder", "leechseed", "recover"],
        ["spore", "synthesis"],
    )
    assert "tackle" in chosen


@pytest.mark.parametrize("move", ["suckerpunch", "counter", "dragonrage"])
def test_move_that_cannot_hit_on_a_normal_review_does_not_replace_a_reliable_move(
    choose, move
):
    moves = ["quickattack", "sleeppowder", "recover", "synthesis"]
    assert choose(moves, [move], name="Lucario") == moves


@pytest.mark.parametrize("move", ["seismictoss", "lowkick"])
def test_supported_fixed_and_variable_damage_can_replace_a_weaker_move(choose, move):
    moves = ["splash", "growl", "leer", "tackle"]
    assert choose(moves, [move]) == [move, *moves[1:]]


def test_unavailable_scoring_preserves_moves_without_prompting(choose, monkeypatch):
    from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge

    def unavailable(_):
        raise ValueError("Move table unavailable")

    monkeypatch.setattr(bridge, "move_learning_data", unavailable)
    moves = ["tackle", "growl", "vinewhip", "leechseed"]
    assert choose(moves, ["earthquake"]) == moves
