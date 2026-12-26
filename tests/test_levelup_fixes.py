import sys
import types
from pathlib import Path
import unittest.mock as mock
import pytest

_src = Path(__file__).parent.parent / "src"

# Re-establish correct package stubs for all Ankimon packages to undo any path-less stubs from other tests during collection
for _pkg in (
    "Ankimon",
    "Ankimon.functions",
    "Ankimon.pyobj",
    "Ankimon.ankimon_items_web",
):
    _mod = types.ModuleType(_pkg)
    _mod.__path__ = [str(_src / _pkg.replace(".", "/"))]
    _mod.__package__ = _pkg
    sys.modules[_pkg] = _mod

# Link sub-packages to parent packages so attribute access works
if "Ankimon" in sys.modules:
    for attr in ("functions", "pyobj", "ankimon_items_web"):
        subpkg = f"Ankimon.{attr}"
        if subpkg in sys.modules:
            setattr(sys.modules["Ankimon"], attr, sys.modules[subpkg])

# Stub standard anki / aqt modules before imports if not already done
sys.modules["aqt"] = mock.MagicMock()
sys.modules["aqt.qt"] = mock.MagicMock()
sys.modules["aqt.utils"] = mock.MagicMock()


@pytest.fixture(autouse=True)
def setup_real_modules():
    # Save the old sys.modules state for only the mocked modules to prevent split-brain side effects in other tests
    keys_to_isolate = [
        "Ankimon.functions.pokemon_functions",
        "Ankimon.functions.trainer_functions",
    ]
    old_modules = {k: sys.modules.get(k) for k in keys_to_isolate}

    # Remove any MagicMock stubs during execution to force-import real modules
    for key in keys_to_isolate:
        sys.modules.pop(key, None)

    import importlib

    pkm_func = importlib.import_module("Ankimon.functions.pokemon_functions")
    find_experience_for_level = pkm_func.find_experience_for_level

    trainer_func = importlib.import_module("Ankimon.functions.trainer_functions")

    # Force override find_experience_for_level on all target modules (encounter_functions and mobile_sync are not popped)
    pkm_func.find_experience_for_level = find_experience_for_level
    trainer_func.find_experience_for_level = find_experience_for_level

    from Ankimon.functions import encounter_functions as ef

    ef.find_experience_for_level = find_experience_for_level

    from Ankimon.functions import mobile_sync as ms

    ms.find_experience_for_level = find_experience_for_level

    yield

    # Restore old sys.modules state so subsequent tests don't suffer from split-brain module references
    for key, old_val in old_modules.items():
        if old_val is not None:
            sys.modules[key] = old_val
        else:
            sys.modules.pop(key, None)


def test_erratic_curve_above_142():
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    # Erratic curve shouldn't go negative or 0 for levels > 142
    for lvl in range(140, 250):
        xp_req = find_experience_for_level("erratic", lvl)
        assert not isinstance(xp_req, mock.MagicMock)
        assert xp_req > 0
        # Check erratic is at least 1 at any level
        assert xp_req >= 1


class _FakeRewardDB:
    """The reward API save_main_pokemon_progress uses, over one stored record."""

    db_path = ":fake:"

    def __init__(self, record):
        self.record = record

    def identity_token(self):
        return ("fake",)

    def _derived_max_hp(self, record):
        return None

    def pokemon_reward_transaction(self, individual_id, *, expected_db_identity=None):
        import contextlib
        import copy

        @contextlib.contextmanager
        def transaction():
            work = copy.deepcopy(self.record)
            yield work
            self.record = work

        return transaction()


def _expected_uncapped(growth_rate, level, xp):
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    while True:
        cost = int(find_experience_for_level(growth_rate, level, True))
        if cost <= 0 or xp <= cost:
            return level, xp, cost
        xp -= cost
        level += 1


def test_save_main_pokemon_progress_gains_all_earned_levels():
    from Ankimon.functions.encounter_functions import save_main_pokemon_progress

    # Test that save_main_pokemon_progress applies all earned level ups and keeps leftover XP
    # Mock settings
    settings = mock.MagicMock()
    settings.get = lambda k, d=None: {
        "misc.remove_level_cap": True,
        "gui.pop_up_dialog_message_on_defeat": False,
        "gui.hud_styling": False,
        "gui.reviewer_text_message_box": False,
        "gui.reviewer_text_message_box_time": 4,
    }.get(k, d)

    # Mock translator, logger, db, services
    from Ankimon.functions import encounter_functions as ef

    ef.settings_obj = settings
    ef.translator = mock.MagicMock()
    ef.translator.translate = mock.MagicMock(return_value="msg")
    ef.ankimon_db = mock.MagicMock()

    from Ankimon.services import services

    services.settings = settings
    services.db = _FakeRewardDB(
        {
            "individual_id": "iid",
            "growth_rate": "erratic",
            "name": "Feebas",
            "attacks": ["Tackle"],
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "held_item": None,
            "pokemon_defeated": 0,
            "stats": {},
            "level": 52,
            "xp": 0,
            "friendship": 300,
        }
    )
    services.logger = mock.MagicMock()

    # Let's mock checks and other functions that are not related to level up math
    ef.check_evolution_for_pokemon = mock.MagicMock(return_value=None)
    ef.check_friendship_evolution_for_pokemon = mock.MagicMock(return_value=None)
    ef.get_levelup_move_for_pokemon = mock.MagicMock(return_value=[])

    main = types.SimpleNamespace(
        name="Feebas",
        growth_rate="erratic",
        level=52,
        xp=0,
        individual_id="iid",
        id=349,
        everstone=False,
        friendship=300,
        stats={},
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        hp=100,
        max_hp=100,
        held_item=None,
        pokemon_defeated=0,
        tier="Normal",
        is_favorite=False,
        evolution_rejected=False,
        invalidate_cp_cache=lambda: None,
        update_stats=lambda: None,
    )
    enemy = types.SimpleNamespace(ev_yield={})

    # Give it massive XP (e.g. 1,000,000 XP) which levels it up more than 10 times
    # without discarding excess XP when the level cap is removed.
    expected_lvl, expected_xp, next_level_cost = _expected_uncapped(
        "erratic", 52, 1000000
    )
    save_main_pokemon_progress(main, enemy, 1000000, {}, mock.MagicMock(), None)

    assert main.level == expected_lvl
    assert main.level > 62
    assert main.xp == expected_xp

    gained_xp_call = next(
        call
        for call in ef.translator.translate.call_args_list
        if call.args and call.args[0] == "mainpokemon_gained_xp"
    )
    assert gained_xp_call.kwargs["experience_till_next_level"] == next_level_cost


def test_xp_share_gain_exp_gains_all_earned_levels():
    from Ankimon.functions.trainer_functions import xp_share_gain_exp

    # Test that xp_share_gain_exp applies all earned level ups without a 10-level cap
    settings = mock.MagicMock()
    settings.get = lambda k, d=None: {
        "misc.remove_level_cap": True,
        "trainer.xp_share": "some_id",
        "evolution.friendship_time_enabled": False,
    }.get(k, d)

    pokemon_data = {
        "individual_id": "some_id",
        "id": 349,
        "name": "Feebas",
        "growth_rate": "erratic",
        "level": 52,
        "xp": 0,
        "held_item": None,
    }

    from Ankimon.services import services

    services.settings = settings
    services.db = mock.MagicMock()
    services.db.get_pokemon.return_value = pokemon_data
    services.db.pokemon_reward_transaction.return_value.__enter__.return_value = (
        pokemon_data
    )
    services.logger = mock.MagicMock()

    # We mock check_evolution_for_pokemon
    from Ankimon.functions import trainer_functions as tf

    orig_check = tf.check_evolution_for_pokemon
    tf.check_evolution_for_pokemon = mock.MagicMock(return_value=None)

    try:
        # Classic mode (the default) splits XP 50/50, so the holder receives 1,000,000 XP.
        xp_share_gain_exp(
            mock.MagicMock(), settings, None, "other_id", 2000000, "some_id"
        )

        expected_lvl, expected_xp, _ = _expected_uncapped("erratic", 52, 1000000)
        assert pokemon_data["level"] == expected_lvl
        assert pokemon_data["level"] > 62
        assert pokemon_data["xp"] == expected_xp
    finally:
        tf.check_evolution_for_pokemon = orig_check


def test_mobile_sync_gain_exp_gains_all_earned_levels():
    from Ankimon.functions.mobile_sync import _attribute_xp_and_evs_to_companion

    # Test that _attribute_xp_and_evs_to_companion in mobile_sync applies all earned level ups
    settings = mock.MagicMock()
    settings.get = lambda k, d=None: {
        "misc.remove_level_cap": True,
        "gui.pop_up_dialog_message_on_defeat": False,
    }.get(k, d)

    pkmndata = {
        "individual_id": "some_id",
        "id": 349,
        "name": "Feebas",
        "growth_rate": "erratic",
        "level": 52,
        "xp": 0,
        "attacks": ["Tackle"],
        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "iv": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "base_stats": {"hp": 20, "atk": 15, "def": 20, "spa": 10, "spd": 55, "spe": 80},
        "nature": "serious",
    }

    from Ankimon.services import services

    services.settings = settings
    services.db = mock.MagicMock()
    services.db.get_pokemon.return_value = pkmndata
    services.db.pokemon_reward_transaction.return_value.__enter__.return_value = (
        pkmndata
    )
    services.logger = mock.MagicMock()

    from Ankimon.functions import pokemon_functions as pf

    orig_move = getattr(pf, "get_levelup_move_for_pokemon", None)
    pf.get_levelup_move_for_pokemon = mock.MagicMock(return_value=[])

    try:
        _attribute_xp_and_evs_to_companion(
            "some_id", 1000000, {}, settings_obj=settings, battles_fought=0
        )
        expected_lvl, expected_xp, _ = _expected_uncapped("erratic", 52, 1000000)
        assert pkmndata["level"] == expected_lvl
        assert pkmndata["level"] > 62
        assert pkmndata["xp"] == expected_xp
    finally:
        if orig_move is not None:
            pf.get_levelup_move_for_pokemon = orig_move
        else:
            delattr(pf, "get_levelup_move_for_pokemon")


# --- Level cap: stored XP is frozen while capped ---------------------------


def _cap_settings(remove_cap):
    settings = mock.MagicMock()
    settings.get = lambda k, d=None: {
        "misc.remove_level_cap": remove_cap,
        "gui.pop_up_dialog_message_on_defeat": False,
        "gui.hud_styling": False,
        "gui.reviewer_text_message_box": False,
        "gui.reviewer_text_message_box_time": 4,
        "evolution.friendship_time_enabled": False,
    }.get(k, d)
    return settings


def _reward_record(level, xp, **extra):
    record = {
        "individual_id": "iid",
        "id": 349,
        "name": "Feebas",
        "growth_rate": "medium-fast",
        "level": level,
        "xp": xp,
        "attacks": ["Tackle"],
        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "iv": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "base_stats": {"hp": 20, "atk": 15, "def": 20, "spa": 10, "spd": 55, "spe": 80},
        "nature": "serious",
        "held_item": None,
        "friendship": 0,
        "pokemon_defeated": 0,
    }
    record.update(extra)
    return record


@pytest.fixture
def no_levelup_moves(monkeypatch):
    from Ankimon.functions import pokemon_functions as pf

    monkeypatch.setattr(
        pf, "get_levelup_move_for_pokemon", lambda *a, **k: [], raising=False
    )


@pytest.mark.parametrize("xp_share", [False, True])
def test_reward_at_cap_preserves_stored_xp(no_levelup_moves, xp_share):
    """A capped Pokémon gains no XP, but existing progress remains stored."""
    from Ankimon.functions.mobile_sync import _calculate_mobile_reward

    record = _reward_record(100, 5000)
    _calculate_mobile_reward(
        record, 1000, {}, _cap_settings(False), 1, xp_share=xp_share
    )
    assert record["level"] == 100
    assert record["xp"] == 5000
    assert record["friendship"] > 0  # friendship is not part of the cap


def test_reenabling_level_cap_resumes_from_preserved_xp(no_levelup_moves):
    from Ankimon.functions.mobile_sync import _calculate_mobile_reward

    record = _reward_record(100, 5000)
    _calculate_mobile_reward(record, 1000, {}, _cap_settings(False), 1, xp_share=False)
    assert record["xp"] == 5000

    _calculate_mobile_reward(record, 1000, {}, _cap_settings(True), 1, xp_share=False)
    assert record["xp"] == 6000


def test_reward_reaching_cap_preserves_leftover_xp(no_levelup_moves):
    from Ankimon.functions.mobile_sync import _calculate_mobile_reward
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    to_100 = int(find_experience_for_level("medium-fast", 99, False))
    record = _reward_record(99, to_100 - 10)
    _calculate_mobile_reward(record, 5000, {}, _cap_settings(False), 1, xp_share=False)
    assert record["level"] == 100
    assert record["xp"] == 4990


def test_reward_above_cap_does_not_accumulate(no_levelup_moves):
    """The cap freezes a level-105 Pokémon's XP without erasing it."""
    from Ankimon.functions.mobile_sync import _calculate_mobile_reward

    record = _reward_record(105, 10)
    _calculate_mobile_reward(record, 1000, {}, _cap_settings(False), 1, xp_share=False)
    assert record["level"] == 105
    assert record["xp"] == 10


def test_reward_without_cap_still_accumulates_past_100(no_levelup_moves):
    from Ankimon.functions.mobile_sync import _calculate_mobile_reward

    record = _reward_record(100, 0)
    _calculate_mobile_reward(record, 1000, {}, _cap_settings(True), 1, xp_share=False)
    assert record["level"] == 100
    assert record["xp"] == 1000


class _XPShareDB:
    """The reward API _grant_xp_to_pokemon uses, over one stored record."""

    def __init__(self, record):
        self.record = record

    def identity_token(self):
        return ("fake",)

    def get_pokemon(self, individual_id):
        return self.record

    def _derived_max_hp(self, record):
        return None

    def pokemon_reward_transaction(self, individual_id, *, expected_db_identity=None):
        import contextlib

        @contextlib.contextmanager
        def transaction():
            yield self.record

        return transaction()


def _grant(monkeypatch, record, exp, remove_cap=False):
    from Ankimon.functions import trainer_functions as tf
    from Ankimon.services import services

    monkeypatch.setattr(services, "db", _XPShareDB(record), raising=False)
    monkeypatch.setattr(
        tf, "check_evolution_for_pokemon", mock.MagicMock(return_value=None)
    )
    monkeypatch.setattr(tf, "_learn_levelup_moves", mock.MagicMock())
    logger = mock.MagicMock()
    assert tf._grant_xp_to_pokemon(logger, _cap_settings(remove_cap), None, "iid", exp)
    return " ".join(str(c.args[1]) for c in logger.log.call_args_list)


def test_xp_share_at_cap_preserves_stored_xp(monkeypatch):
    """A level-100 XP Share recipient keeps its saved progress unchanged."""
    record = _reward_record(100, 500, held_item="lucky-egg")
    log = _grant(monkeypatch, record, 1000)
    assert record["level"] == 100
    assert record["xp"] == 500
    assert record["friendship"] > 0
    assert "Lucky Egg" not in log


def test_xp_share_reaching_cap_preserves_leftover_xp(monkeypatch):
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    to_100 = int(find_experience_for_level("medium-fast", 99, False))
    record = _reward_record(99, to_100 - 10)
    log = _grant(monkeypatch, record, 5000)
    assert record["level"] == 100
    assert record["xp"] == 4990
    assert "XP 4990" in log


def test_xp_share_without_cap_still_accumulates_past_100(monkeypatch):
    record = _reward_record(100, 500)
    _grant(monkeypatch, record, 1000, remove_cap=True)
    assert record["level"] == 100
    assert record["xp"] == 1500


def test_xp_share_exact_threshold_keeps_stored_xp(monkeypatch):
    """Landing exactly on the next level's total runs the level-up loop zero
    times, and the write-back is then the reward alone — which threw away the
    progress the Pokémon already had (level 50 medium-fast: 20 stored + 7631
    gained must keep 7651, not 7631)."""
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    needed = int(find_experience_for_level("medium-fast", 50, False))
    record = _reward_record(50, 20)
    _grant(monkeypatch, record, needed - 20)
    assert record["level"] == 50
    assert record["xp"] == needed


# --- Saved CP: it moves with the level and EVs (#1409) ----------------------


@pytest.mark.parametrize("reward", ["level-up", "evs", "xp-share"])
def test_a_reward_updates_the_saved_cp(monkeypatch, no_levelup_moves, reward):
    """The deck list and the Team screen show the CP saved with the Pokémon."""
    from Ankimon.business import calculate_cp_from_dict
    from Ankimon.functions.mobile_sync import _calculate_mobile_reward

    record = _reward_record(50, 0)
    before = record["cp"] = calculate_cp_from_dict(record)
    if reward == "xp-share":
        _grant(monkeypatch, record, 9000)
    else:
        xp, evs = (9000, {}) if reward == "level-up" else (0, {"attack": 40})
        _calculate_mobile_reward(
            record, xp, evs, _cap_settings(False), 1, xp_share=False
        )
    assert record["level"] == (50 if reward == "evs" else 51)
    assert record["cp"] == calculate_cp_from_dict(record) > before


@pytest.mark.parametrize("field", ["iv", "ev", "base_stats"])
def test_unusable_numbers_cost_no_shared_xp(monkeypatch, field):
    """CP is only shown, so failing to work it out must not lose the reward."""
    record = _reward_record(50, 0, cp=1234, **{field: {"hp": None}})
    _grant(monkeypatch, record, 9000)
    assert record["level"] == 51
    assert record["cp"] == 1234


def _defeat(monkeypatch, level, xp, remove_cap=False, popups=False, in_bulk=False):
    """Defeat a wild Magikarp; return the live Pokémon, the messages and the pop-ups."""
    from Ankimon.functions import encounter_functions as ef
    from Ankimon.pyobj.translator import Translator
    from Ankimon.services import services

    settings = _cap_settings(remove_cap)
    get = settings.get
    settings.get = lambda k, d=None: (
        popups if k == "gui.pop_up_dialog_message_on_defeat" else get(k, d)
    )
    shown, popped = [], []
    monkeypatch.setattr(ef, "settings_obj", settings, raising=False)
    monkeypatch.setattr(ef, "translator", Translator(9), raising=False)
    monkeypatch.setattr(ef, "show_message", lambda msg, color: shown.append(msg))
    monkeypatch.setattr(ef, "show_battle_info", lambda logger, msg: popped.append(msg))
    monkeypatch.setattr(ef, "_in_bulk_resolve", lambda: in_bulk)
    monkeypatch.setattr(ef, "check_for_badge", lambda *a: True)
    monkeypatch.setattr(ef, "check_evolution_for_pokemon", lambda *a, **k: None)
    monkeypatch.setattr(
        ef, "check_friendship_evolution_for_pokemon", lambda *a, **k: None
    )
    monkeypatch.setattr(services, "settings", settings, raising=False)
    monkeypatch.setattr(services, "logger", mock.MagicMock(), raising=False)
    monkeypatch.setattr(
        services, "db", _FakeRewardDB(_reward_record(level, xp)), raising=False
    )
    main = types.SimpleNamespace(
        name="Feebas",
        display_name="Feebas",
        growth_rate="medium-fast",
        level=level,
        xp=xp,
        individual_id="iid",
        id=349,
        everstone=False,
        friendship=0,
        stats={},
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        hp=100,
        max_hp=100,
        held_item=None,
        pokemon_defeated=0,
        evolution_rejected=False,
        invalidate_cp_cache=lambda: None,
        update_stats=lambda: None,
    )
    enemy = types.SimpleNamespace(ev_yield={}, display_name="Magikarp")
    ef.save_main_pokemon_progress(main, enemy, 1000, {}, mock.MagicMock(), None)
    assert main.xp == services.db.record["xp"]
    return main, shown, popped


DEFEATED = "You defeated the wild Magikarp!"


@pytest.mark.parametrize("level", [100, 105])
def test_defeat_at_cap_tells_of_the_defeat_and_not_of_xp(
    monkeypatch, no_levelup_moves, level
):
    main, shown, popped = _defeat(monkeypatch, level, 700, popups=True)
    assert (main.level, main.xp) == (level, 700)
    assert shown == popped == [DEFEATED]  # "Pop-Up on Defeat" still works


def test_defeat_that_reaches_the_cap_tells_of_the_level_and_the_defeat(
    monkeypatch, no_levelup_moves
):
    main, shown, popped = _defeat(monkeypatch, 99, 29700)
    assert main.level == 100
    assert shown == ["Your Feebas is now level 100 !", DEFEATED]
    assert popped == []


@pytest.mark.parametrize("level,remove_cap", [(99, False), (100, True), (105, True)])
def test_defeat_with_a_next_level_still_tells_of_xp(
    monkeypatch, no_levelup_moves, level, remove_cap
):
    main, shown, _ = _defeat(monkeypatch, level, 700, remove_cap=remove_cap)
    assert (main.level, main.xp) == (level, 1700)
    assert len(shown) == 1 and "has gained 1000 XP" in shown[0]


def test_defeat_at_cap_is_silent_while_many_battles_are_resolved(
    monkeypatch, no_levelup_moves
):
    _, shown, popped = _defeat(monkeypatch, 100, 700, popups=True, in_bulk=True)
    assert shown == popped == []
