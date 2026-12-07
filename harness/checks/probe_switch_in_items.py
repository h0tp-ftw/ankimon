"""Terrain seeds and Booster Energy on the real battle and Smart Battle paths."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules["aqt"] = sys.modules["PyQt6"] = None

from harness.driver import Driver
from harness.fixtures import build_pokemon


def mon(species, ability, item=None):
    return build_pokemon({
        "species": species, "ability": ability, "held_item": item, "moves": ["splash"],
    })


def main():
    Driver(first_encounter=False)
    from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
    from Ankimon.functions.smart_move_selection import _build_state
    from Ankimon.poke_engine import constants

    def turn(player, wild, wild_move="splash", state=None):
        return bridge.simulate_battle_with_poke_engine(
            player, wild, "splash", wild_move, int(state is None), state,
        )[1]

    surge = mon("Tapukoko", "Electric Surge")
    for species, ability, expected_stage, expected_item in (
        ("Lopunny", "Klutz", 0, "electricseed"),
        ("Serperior", "Contrary", -1, None),
        ("Bibarel", "Simple", 2, None),
    ):
        player = mon(species, ability, "electric-seed")
        for start in (_build_state(player, surge, None, 1), turn(player, surge)):
            assert (start.user.active.defense_boost, start.user.active.item) == (
                expected_stage, expected_item,
            ), (species, start.user.active)

    # Test an entrant onto existing terrain at both stat-stage caps. Gas
    # suppresses the holder's ability during the same item check.
    start = turn(mon("Lopunny", "Klutz", "electric-seed"), surge)
    mutator = bridge.StateMutator(start)
    holder, foe = start.user.active, start.opponent.active
    foe.ability = "neutralizinggas"
    bridge._apply_entry_item(mutator, constants.USER, constants.OPPONENT)
    assert holder.item is None and holder.defense_boost == 1
    foe.ability = "electricsurge"
    for ability, stage, after, spent in (
        ("simple", 5, 6, True), ("simple", 6, 6, False),
        ("contrary", -6, -6, False), ("contrary", 6, 5, True),
    ):
        holder.ability, holder.defense_boost, holder.item = ability, stage, "electricseed"
        bridge._apply_entry_item(mutator, constants.USER, constants.OPPONENT)
        assert holder.defense_boost == after and (holder.item is None) == spent

    # Gas entering an already active terrain enables the stationary Klutz
    # holder's seed even though the terrain itself does not change.
    wild = mon("Lopunny", "Klutz", "electric-seed")
    state = turn(surge, wild)
    assert state.opponent.active.item == "electricseed"
    incoming = mon("Weezing", "Neutralizing Gas")
    state = bridge.simulate_battle_with_poke_engine(
        incoming, wild, "splash", "splash", bridge.COMPANION_SWITCH, state,
    )[1]
    assert state.opponent.active.item is None and state.opponent.active.defense_boost == 1

    # Both faster and slower Drought setters precede Booster Energy. Rain
    # then takes over during a real turn, so the held item must take effect.
    for setter in ("Ninetales", "Torkoal"):
        player, wild = mon("Greattusk", "Protosynthesis", "booster-energy"), mon(setter, "Drought")
        state = turn(player, wild)
        assert state.user.active.item == "boosterenergy"
        assert "protosynthesisatk" in state.user.active.volatile_status
        state = turn(player, wild, "raindance", state)
        assert state.weather == constants.RAIN and state.user.active.item is None
        assert "protosynthesisatk" in state.user.active.volatile_status

    # The field boost also applies without an item and ends on weather
    # replacement, even if an originally held Booster was removed meanwhile.
    for item in (None, "booster-energy"):
        player, wild = mon("Greattusk", "Protosynthesis", item), mon("Torkoal", "Drought")
        state = turn(player, wild)
        assert "protosynthesisatk" in state.user.active.volatile_status
        if item:
            bridge.StateMutator(state).apply_one(
                (constants.MUTATOR_CHANGE_ITEM, constants.USER, None, "boosterenergy")
            )
        state = turn(player, wild, "raindance", state)
        assert "protosynthesisatk" not in state.user.active.volatile_status

    player = mon("Ironbundle", "Quark Drive", "booster-energy")
    state = turn(player, surge)
    assert state.user.active.item == "boosterenergy"
    assert "quarkdrivespe" in state.user.active.volatile_status
    state = turn(player, surge, "defog", state)
    assert state.field is None and state.user.active.item is None
    assert "quarkdrivespe" in state.user.active.volatile_status

    player = mon("Ironbundle", "Quark Drive")
    state = turn(player, surge)
    assert "quarkdrivespe" in state.user.active.volatile_status
    state = turn(player, surge, "defog", state)
    assert state.field is None and "quarkdrivespe" not in state.user.active.volatile_status

    player = mon("Ironbundle", "Quark Drive", "booster-energy")
    state = turn(player, mon("Weezing", "Neutralizing Gas"))
    assert state.user.active.item == "boosterenergy"
    assert not state.user.active.volatile_status

    check_weather_move_order()


def check_weather_move_order():
    import copy
    from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
    from Ankimon.poke_engine import constants
    from Ankimon.poke_engine.config import ShowdownConfig
    from Ankimon.poke_engine.find_state_instructions import get_all_state_instructions

    ShowdownConfig.damage_calc_type = "average"

    def prepare(player, wild):
        return bridge.prepare_battle_state(player, wild, None, 1)

    def damage(setter, move):
        state = prepare(mon("Greattusk", "Protosynthesis"), mon("Ninetales", setter))
        mutator = bridge.StateMutator(state)
        bridge._track_paradox_field_changes(mutator)
        outcomes = get_all_state_instructions(mutator, "bodyslam", move)
        result = max(outcomes, key=lambda branch: branch.percentage)
        return next(step[2] for step in result.instructions if step[:2] == ("damage", "opponent"))

    neutral = damage("Flash Fire", "splash")
    sun = damage("Drought", "splash")
    assert sun > neutral
    assert damage("Flash Fire", "sunnyday") == sun
    assert damage("Drought", "raindance") == neutral

    # Stone Edge yields hit and miss branches. Rain ends the field boost
    # and consumes the Booster before either branch, selecting Defense
    # because the holder's Attack dropped since the original activation.
    state = prepare(mon("Greattusk", "Protosynthesis", "booster-energy"), mon("Ninetales", "Drought"))
    holder = state.user.active
    holder.attack_boost = -1
    mutator = bridge.StateMutator(state)
    bridge._track_paradox_field_changes(mutator)

    def field_snapshot():
        return (state.weather, state.field, holder.item, holder.volatile_status.copy(), state._ankimon_booster_sides.copy())

    original = field_snapshot()
    assert original[2:] == ("boosterenergy", {"protosynthesisatk"}, set())
    outcomes = get_all_state_instructions(mutator, "stoneedge", "raindance")
    assert len(outcomes) > 1
    assert {any(step[0] == "damage" for step in branch.instructions) for branch in outcomes} == {True, False}
    assert field_snapshot() == original
    before = copy.deepcopy(state)
    for branch in outcomes:
        mutator.apply(branch.instructions)
        assert field_snapshot() == (constants.RAIN, None, None, {"protosynthesisdef"}, {constants.USER})
        mutator.reverse(branch.instructions)
        assert field_snapshot() == original and not bridge.diff_states(before, state)


if __name__ == "__main__":
    main()
    print("probe_switch_in_items: OK")
