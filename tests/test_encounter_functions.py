import sqlite3
import sys
import unittest.mock as mock
from pathlib import Path
import importlib.util
import types

import pytest

from conftest import isolated_modules

# These import-time fakes belong to this module's private test copy. Leaving them
# in sys.modules changes which production helpers unrelated tests exercise.
with isolated_modules("Ankimon", "aqt"):
    _src = Path(__file__).parent.parent / "src"
    for package in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
        module = types.ModuleType(package)
        module.__path__ = [str(_src / package.replace(".", "/"))]
        sys.modules[package] = module
    sys.modules["aqt"] = mock.MagicMock()
    sys.modules["aqt.qt"] = mock.MagicMock()
    sys.modules["aqt.utils"] = mock.MagicMock()

    # Mock internal dependencies of encounter_functions
    for module in [
        "Ankimon.pyobj.ankimon_tracker",
        "Ankimon.pyobj.pokemon_obj",
        "Ankimon.pyobj.reviewer_obj",
        "Ankimon.pyobj.test_window",
        "Ankimon.pyobj.trainer_card",
        "Ankimon.pyobj.InfoLogger",
        "Ankimon.pyobj.evolution_window",
        "Ankimon.pyobj.attack_dialog",
        "Ankimon.pyobj.translator",
        "Ankimon.pyobj.error_handler",
        "Ankimon.functions.pokemon_functions",
        "Ankimon.functions.trainer_functions",
        "Ankimon.functions.badges_functions",
        "Ankimon.functions.drawing_utils",
        "Ankimon.move_names",
        "Ankimon.utils",
        "Ankimon.business",
        "Ankimon.const",
        "Ankimon.singletons",
        "Ankimon.resources",
    ]:
        sys.modules[module] = mock.MagicMock()

    def force_load_module(name, filepath):
        spec = importlib.util.spec_from_file_location(name, filepath)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    # Force load encounter_data and pokedex_functions so they are not MagicMocks
    force_load_module(
        "Ankimon.functions.encounter_data",
        _src / "Ankimon" / "functions" / "encounter_data.py",
    )
    pdx = force_load_module(
        "Ankimon.functions.pokedex_functions",
        _src / "Ankimon" / "functions" / "pokedex_functions.py",
    )
    pdx.pokedex_path = _src / "Ankimon" / "data_files" / "pokedex.json"

    spec = importlib.util.spec_from_file_location(
        "Ankimon.functions.encounter_functions",
        _src / "Ankimon" / "functions" / "encounter_functions.py",
    )
    ef = importlib.util.module_from_spec(spec)

    # Execute the module
    spec.loader.exec_module(ef)

    # exec_module runs `main_pokemon = None` / `settings_obj = None` at module top (the
    # bind_runtime_globals targets), which would overwrite any pre-patch. modify_percentages
    # / get_tier / handle_enemy_faint read those bare globals, so set the mocks AFTER exec.
    ef.main_pokemon = mock.MagicMock()
    ef.settings_obj = mock.MagicMock()
    ef.ankimon_tracker_obj = mock.MagicMock()
    ef.trainer_card = mock.MagicMock()


@pytest.fixture(autouse=True)
def _known_encounter_state():
    """The tier odds read the main Pokemon's level, then remember the answer."""
    ef.main_pokemon.level = 50
    ef.clear_encounter_cache()


def test_modify_percentages_does_not_raise_nameerror():
    # Setup mocks
    ef.main_pokemon.level = 50

    # This should NOT raise NameError if fixed
    try:
        res = ef.modify_percentages(
            total_reviews=100, daily_average=50, trainer_level=20
        )
        assert isinstance(res, dict)
        assert sum(res.values()) > 99.9  # Normalized to 100
    except NameError as e:
        import pytest

        pytest.fail(f"NameError raised: {e}")


def test_get_tier_calls_modify_percentages_correctly():
    # Setup mocks
    ef.settings_obj.get.return_value = 100  # daily_average

    # This should NOT raise NameError if fixed
    try:
        tier = ef.get_tier(total_reviews=150, trainer_level=25)
        assert isinstance(tier, str)
    except NameError as e:
        import pytest

        pytest.fail(f"NameError raised in get_tier: {e}")


def test_modify_percentages_low_reviews_keyerror():
    # Setup mocks
    ef.main_pokemon.level = 50
    ef.settings_obj.get.return_value = 100  # daily_average

    # This should NOT raise KeyError if fixed (total_reviews=10, daily_average=100 -> ratio=0.1 < 0.4, trainer_level=20 > 10)
    try:
        res = ef.modify_percentages(
            total_reviews=10, daily_average=100, trainer_level=20
        )
        assert isinstance(res, dict)
        assert sum(res.values()) > 99.9  # Normalized to 100
        # Ensure only active tiers are present/active
        assert res.get("Normal") > 99.9
        assert res.get("Legendary", 0) == 0
    except KeyError as e:
        import pytest

        pytest.fail(f"KeyError raised: {e}")


def test_handle_enemy_faint_auto_catch_regional_enabled():
    # Save original globals
    orig_settings = ef.settings_obj
    orig_data = ef.encounter_data
    orig_tracker = ef.ankimon_tracker_obj
    orig_catch = ef.catch_pokemon
    orig_new = ef.new_pokemon
    orig_kill = ef.kill_pokemon

    try:
        # Create mock objects
        mock_settings = mock.MagicMock()
        mock_data = mock.MagicMock()
        mock_tracker = mock.MagicMock()
        mock_catch = mock.MagicMock()
        mock_new = mock.MagicMock()
        mock_kill = mock.MagicMock()

        # Setup settings mock
        def mock_get(key, default=None):
            if key == "battle.automatic_battle":
                return 3
            if key == "battle.auto_catch_regional":
                return True
            if key.startswith("battle.auto_catch_"):
                return False
            return default

        mock_settings.get = mock_get

        # Setup tracker mock
        mock_tracker.faint_processed = False

        # Setup encounter_data mocks
        mock_data.MEGA = []
        mock_data.GMAX = []
        mock_data.REGIONAL_FORM_REGION = {10091: "alola"}

        # Assign mock objects to ef
        ef.settings_obj = mock_settings
        ef.encounter_data = mock_data
        ef.ankimon_tracker_obj = mock_tracker
        ef.catch_pokemon = mock_catch
        ef.new_pokemon = mock_new
        ef.kill_pokemon = mock_kill

        # Setup main / enemy mock pokemon
        main_pokemon = mock.MagicMock()
        enemy_pokemon = mock.MagicMock()
        enemy_pokemon.id = 10091
        enemy_pokemon.tier = "Normal"
        enemy_pokemon.name = "Rattata-Alola"
        enemy_pokemon.shiny = False

        collected_pokemon_ids = {10091}
        test_window = mock.MagicMock()
        evo_window = mock.MagicMock()
        reviewer_obj = mock.MagicMock()
        logger = mock.MagicMock()
        achievements = {}

        # Execute
        result = ef.handle_enemy_faint(
            main_pokemon,
            enemy_pokemon,
            collected_pokemon_ids,
            test_window,
            evo_window,
            reviewer_obj,
            logger,
            achievements,
        )

        # Verify
        mock_catch.assert_called_once()
        mock_new.assert_called_once()
        mock_kill.assert_not_called()
        assert mock_tracker.faint_processed is True
        # battle_loop.py skips its end-of-turn display_battle() based on this
        # return value — a fresh encounter was painted here via new_pokemon(),
        # so it must report True.
        assert result is True

    finally:
        # Restore original globals
        ef.settings_obj = orig_settings
        ef.encounter_data = orig_data
        ef.ankimon_tracker_obj = orig_tracker
        ef.catch_pokemon = orig_catch
        ef.new_pokemon = orig_new
        ef.kill_pokemon = orig_kill


def test_handle_enemy_faint_auto_catch_regional_disabled(monkeypatch):
    # Save original globals
    orig_settings = ef.settings_obj
    orig_data = ef.encounter_data
    orig_tracker = ef.ankimon_tracker_obj
    orig_catch = ef.catch_pokemon
    orig_new = ef.new_pokemon
    orig_kill = ef.kill_pokemon

    try:
        # Create mock objects
        mock_settings = mock.MagicMock()
        mock_data = mock.MagicMock()
        mock_tracker = mock.MagicMock()
        mock_catch = mock.MagicMock()
        mock_new = mock.MagicMock()
        mock_kill = mock.MagicMock()

        # Setup settings mock
        def mock_get(key, default=None):
            if key == "battle.automatic_battle":
                return 3
            if key == "battle.auto_catch_regional":
                return False
            if key.startswith("battle.auto_catch_"):
                return False
            return default

        mock_settings.get = mock_get

        # Setup tracker mock
        mock_tracker.faint_processed = False

        # Setup encounter_data mocks
        mock_data.MEGA = []
        mock_data.GMAX = []
        mock_data.REGIONAL_FORM_REGION = {10091: "alola"}

        # Assign mock objects to ef
        ef.settings_obj = mock_settings
        ef.encounter_data = mock_data
        ef.ankimon_tracker_obj = mock_tracker
        ef.catch_pokemon = mock_catch
        ef.new_pokemon = mock_new
        ef.kill_pokemon = mock_kill

        # Setup main / enemy mock pokemon
        main_pokemon = mock.MagicMock()
        enemy_pokemon = mock.MagicMock()
        enemy_pokemon.id = 10091
        enemy_pokemon.tier = "Normal"
        enemy_pokemon.name = "Rattata-Alola"
        enemy_pokemon.shiny = False

        collected_pokemon_ids = {10091}
        test_window = mock.MagicMock()
        evo_window = mock.MagicMock()
        reviewer_obj = mock.MagicMock()
        logger = mock.MagicMock()
        achievements = {}

        monkeypatch.setattr(ef, "load_collected_pokemon_ids", lambda: {10091})

        # Execute
        ef.handle_enemy_faint(
            main_pokemon,
            enemy_pokemon,
            collected_pokemon_ids,
            test_window,
            evo_window,
            reviewer_obj,
            logger,
            achievements,
        )

        # Verify
        mock_kill.assert_called_once()
        mock_catch.assert_not_called()
        mock_new.assert_called_once()
        assert mock_tracker.faint_processed is True

    finally:
        # Restore original globals
        ef.settings_obj = orig_settings
        ef.encounter_data = orig_data
        ef.ankimon_tracker_obj = orig_tracker
        ef.catch_pokemon = orig_catch
        ef.new_pokemon = orig_new
        ef.kill_pokemon = orig_kill


def test_auto_battle_override_toggle_returns_none_when_cleared(monkeypatch):
    """Toggling an active override off is a valid nullable state transition."""
    monkeypatch.setattr(ef, "tooltip", mock.Mock())
    original_override = ef.get_auto_battle_override()
    try:
        ef.clear_auto_battle_override()

        assert ef.toggle_auto_battle_override("catch") == "catch"
        assert ef.get_auto_battle_override() == "catch"
        assert ef.toggle_auto_battle_override("catch") is None
        assert ef.get_auto_battle_override() is None
    finally:
        ef._auto_battle_override = original_override


def test_handle_enemy_faint_manual_mode_clears_stale_override():
    """Manual mode must not execute an override selected before auto-battle was off."""
    original_settings = ef.settings_obj
    original_tracker = ef.ankimon_tracker_obj
    original_catch = ef.catch_pokemon
    original_new = ef.new_pokemon
    original_kill = ef.kill_pokemon
    original_override = ef.get_auto_battle_override()

    try:
        settings = mock.MagicMock()
        settings.get = lambda key, default=None: (
            0 if key == "battle.automatic_battle" else default
        )
        tracker = mock.MagicMock()
        tracker.faint_processed = False
        catch = mock.MagicMock()
        new = mock.MagicMock()
        kill = mock.MagicMock()
        main_pokemon = mock.MagicMock()
        enemy_pokemon = mock.MagicMock(
            id=25, name="Pikachu", shiny=False, tier="Normal"
        )
        test_window = mock.MagicMock()

        ef.settings_obj = settings
        ef.ankimon_tracker_obj = tracker
        ef.catch_pokemon = catch
        ef.new_pokemon = new
        ef.kill_pokemon = kill
        ef._auto_battle_override = "catch"

        result = ef.handle_enemy_faint(
            main_pokemon,
            enemy_pokemon,
            set(),
            test_window,
            mock.MagicMock(),
            mock.MagicMock(),
            mock.MagicMock(),
            {},
        )

        test_window.display_pokemon_death.assert_called_once()
        catch.assert_not_called()
        kill.assert_not_called()
        new.assert_not_called()
        assert ef.get_auto_battle_override() is None
        # Manual mode shows the death/catch screen, not a fresh encounter —
        # battle_loop.py's enemy_pokemon.hp > 0 check already excludes this
        # case from the end-of-turn repaint, but the return value itself must
        # still honestly report "did not replace the encounter".
        assert result is False
    finally:
        ef.settings_obj = original_settings
        ef.ankimon_tracker_obj = original_tracker
        ef.catch_pokemon = original_catch
        ef.new_pokemon = original_new
        ef.kill_pokemon = original_kill
        ef._auto_battle_override = original_override


@pytest.mark.parametrize(
    "pokemon_id,collected_ids,expected",
    [
        (150, {151}, True),
        (150, set(), False),
        # The explicit fusion rule requires Necrozma and Solgaleo, not Lunala.
        (10155, {800, 791}, True),
        (10155, {800}, False),
        (10155, {791}, False),
        (10038, set(), True),  # Mega Gengar's base has no prerequisites.
        (10245, {483}, True),
        (10245, set(), False),
        (10018, {648}, True),
        (10018, set(), False),
        # Terapagos accepts either prerequisite, not necessarily both.
        (1024, {1007}, True),
        (1024, {1008}, True),
        (1024, {1007, 1008}, True),
        (1024, set(), False),
    ],
)
def test_meets_prerequisites_uses_supplied_history(
    monkeypatch, pokemon_id, collected_ids, expected
):
    unread = mock.Mock(side_effect=AssertionError("must use the supplied snapshot"))
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", unread)
    monkeypatch.setattr(
        sys.modules["Ankimon.utils"], "load_collected_pokemon_ids", unread
    )
    assert ef._meets_prerequisites(pokemon_id, collected_ids) is expected
    unread.assert_not_called()


@pytest.mark.parametrize(
    "collected_ids,expected", [({94}, True), (set(), False), ({10038}, False)]
)
def test_base_form_uses_supplied_history(monkeypatch, collected_ids, expected):
    unread = mock.Mock(side_effect=AssertionError("must use the supplied snapshot"))
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", unread)
    monkeypatch.setattr(
        sys.modules["Ankimon.utils"], "load_collected_pokemon_ids", unread
    )
    # A Mega Gengar record alone does not satisfy its base-species gate.
    assert ef._player_owns_base_form(10038, collected_ids) is expected
    unread.assert_not_called()


@pytest.mark.parametrize(
    "collected_ids,expected",
    [({10119}, True), ({718}, True), ({10301}, False), (set(), False)],
)
def test_base_form_accepts_base_form_actual_id(monkeypatch, collected_ids, expected):
    unread = mock.Mock(side_effect=AssertionError("must use the supplied snapshot"))
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", unread)
    monkeypatch.setattr(
        sys.modules["Ankimon.utils"], "load_collected_pokemon_ids", unread
    )
    assert ef._player_owns_base_form(10301, collected_ids) is expected
    unread.assert_not_called()


@pytest.mark.parametrize(
    "collected_ids,expected",
    [({678}, True), ({10025}, True), ({10314}, False), (set(), False)],
)
def test_mega_meowstic_accepts_female_base_form(monkeypatch, collected_ids, expected):
    unread = mock.Mock(side_effect=AssertionError("must use the supplied snapshot"))
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", unread)
    monkeypatch.setattr(
        sys.modules["Ankimon.utils"], "load_collected_pokemon_ids", unread
    )
    assert ef._player_owns_base_form(10314, collected_ids) is expected
    unread.assert_not_called()


_REWARD_RULES_KEY = "__reward_rules_find_experience_for_level"


def _never_level_up_in_reward_rules(orig):
    """The shared reward rules (mobile_sync._calculate_mobile_reward) read the
    level curve from pokemon_functions; pin it so no level is ever reached."""
    module = sys.modules.get("Ankimon.functions.pokemon_functions")
    if module is None:
        import Ankimon.functions.pokemon_functions as module
    orig[_REWARD_RULES_KEY] = (module, module.find_experience_for_level)
    module.find_experience_for_level = lambda *a, **k: 10**9


def _restore_reward_rules(orig):
    saved = orig.get(_REWARD_RULES_KEY)
    if saved is not None:
        module, function = saved
        module.find_experience_for_level = function


class _FakeRewardDB:
    """The reward API save_main_pokemon_progress uses, over one stored record.

    Like AnkimonDB it reads the record by individual_id (compared as text) and
    yields None for any other individual."""

    db_path = ":fake:"

    def __init__(self, record):
        self.record = record
        self.saved = []

    def identity_token(self):
        return ("fake",)

    def _derived_max_hp(self, record):
        return None

    def pokemon_reward_transaction(self, individual_id, *, expected_db_identity=None):
        import contextlib
        import copy

        @contextlib.contextmanager
        def transaction():
            stored_id = (
                None if self.record is None else self.record.get("individual_id")
            )
            # Like SQL's "individual_id = ?", a missing id never matches.
            if (
                stored_id is None
                or individual_id is None
                or str(stored_id) != str(individual_id)
            ):
                yield None
                return
            work = copy.deepcopy(self.record)
            yield work
            self.record = work
            self.saved.append(copy.deepcopy(work))

        return transaction()


def test_save_main_pokemon_progress_persists_when_evo_window_none():
    """A friendship-evo-ready main Pokemon defeated while the evo window is
    dead/None (F31 lazy singletons) must still persist its level/xp/EV/friendship.

    check_friendship_evolution_for_pokemon calls ``evo_window.ask_pokemon_evo(...)``
    unguarded; without the call-site guard, the resulting AttributeError aborts
    save_main_pokemon_progress before its final ankimon_db.save_main_pokemon(...),
    silently discarding the defeat's progress. The guard must skip the offer (not
    invoke the checker) when the window is None so the save always runs.
    """
    import types

    names = (
        "settings_obj",
        "translator",
        "services",
        "ankimon_db",
        "find_experience_for_level",
        "limit_ev_yield",
        "check_friendship_evolution_for_pokemon",
        "check_evolution_for_pokemon",
    )
    orig = {n: getattr(ef, n) for n in names}
    try:
        main_data = {
            "individual_id": "iid",
            "name": "Pikachu",
            "attacks": ["Tackle"],
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "held_item": None,
            "pokemon_defeated": 0,
            "stats": {},
            "level": 50,
            "xp": 0,
            "friendship": 300,
        }

        settings = mock.MagicMock()
        settings.get = lambda k, d=None: {
            "misc.remove_level_cap": False,
            "gui.pop_up_dialog_message_on_defeat": False,
        }.get(k, d)
        ef.settings_obj = settings

        ef.translator = mock.MagicMock()
        ef.translator.translate = lambda *a, **k: "msg"

        ef.services = mock.MagicMock()
        ef.services.db = save = _FakeRewardDB(main_data)
        ef.ankimon_db = mock.MagicMock()

        # Never level up (keeps the friendship path the only evolution branch).
        ef.find_experience_for_level = lambda *a, **k: 10**9
        _never_level_up_in_reward_rules(orig)
        ef.limit_ev_yield = lambda have, add: {
            "hp": 0,
            "attack": 0,
            "defense": 0,
            "special-attack": 0,
            "special-defense": 0,
            "speed": 0,
        }
        # Simulate the real UNGUARDED crash: reaching this with a None window
        # raises exactly as evo_window.ask_pokemon_evo(...) would.
        ef.check_friendship_evolution_for_pokemon = mock.MagicMock(
            side_effect=AttributeError(
                "'NoneType' object has no attribute 'ask_pokemon_evo'"
            )
        )
        ef.check_evolution_for_pokemon = mock.MagicMock(return_value=None)

        main = types.SimpleNamespace(
            name="Pikachu",
            growth_rate="medium",
            level=50,
            xp=0,
            individual_id="iid",
            id=25,
            everstone=False,
            friendship=300,
            stats={},
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            hp=100,
            held_item=None,
            pokemon_defeated=0,
            tier="Normal",
            is_favorite=False,
            evolution_rejected=False,
            invalidate_cp_cache=lambda: None,
            update_stats=lambda: None,
        )
        enemy = types.SimpleNamespace(ev_yield={})

        # evo_window=None must NOT abort the save.
        result = ef.save_main_pokemon_progress(
            main, enemy, 5, {}, mock.MagicMock(), None
        )

        assert len(save.saved) == 1  # persistence intact
        ef.check_friendship_evolution_for_pokemon.assert_not_called()  # offer skipped
        assert result == 50
    finally:
        for n, v in orig.items():
            if n != _REWARD_RULES_KEY:
                setattr(ef, n, v)
        _restore_reward_rules(orig)


def test_tier_fallback_degrades_straight_to_normal(monkeypatch):
    """A rolled rare tier that empties after its guards must fall back to the
    common Normal tier, NOT cascade sideways into the next rare tiers (which would
    over-represent rare/legendary encounters). We assert the exact tier-query order:
    the rolled tier, then Normal — never Legendary/Gmax/Ultra in between."""
    queried = []

    class _Stop(Exception):
        pass

    def fake_pool(tier):
        queried.append(tier)
        if tier == "Normal":
            # Stop before the heavy Rattata-fallback tuple build; we only care
            # about which tiers were consulted, and in what order.
            raise _Stop()
        return []  # the rolled rare tier is empty -> triggers the fallback

    monkeypatch.setattr(ef, "get_all_pokemon_in_tier", fake_pool)
    monkeypatch.setattr(ef, "get_tier", lambda *a, **k: "Mega")

    try:
        ef.generate_random_pokemon(50, mock.MagicMock(), collected_ids=set())
    except _Stop:
        pass

    assert queried == ["Mega", "Normal"]
    assert "Legendary" not in queried  # no sideways cascade into other rare tiers


def test_explicit_main_level_overrides_global_for_tier_gates():
    # The bound global says level 50; an explicit main_level must win, all the
    # way from get_tier through modify_percentages to the legacy gates.
    ef.main_pokemon.level = 50
    ef.settings_obj.get.return_value = 100  # daily_average
    gated = ("Ultra", "Legendary", "Mega", "Gmax", "Mythical")

    low = ef.modify_percentages(150, 100, 25, main_level=1)
    assert all(low[t] == 0 for t in gated)
    high = ef.modify_percentages(150, 100, 25, main_level=100)
    assert all(high[t] > 0 for t in gated)
    assert all(ef.get_tier(150, 25, main_level=1) not in gated for _ in range(50))


def _run_victory_with_stored_row(stored_individual_id, main_individual_id):
    """Drive one no-level-up victory and report what the checkers were handed.

    Returns ``(attacks, save)``: the ``attacks=`` kwarg
    ``check_friendship_evolution_for_pokemon`` received (``"not called"`` if it
    never ran) and the fake save, whose ``saved`` list shows what was written.
    """
    import types

    names = (
        "settings_obj",
        "translator",
        "services",
        "ankimon_db",
        "find_experience_for_level",
        "limit_ev_yield",
        "check_friendship_evolution_for_pokemon",
        "check_evolution_for_pokemon",
    )
    orig = {n: getattr(ef, n) for n in names}
    try:
        main_data = {
            "individual_id": stored_individual_id,
            "name": "Pikachu",
            "attacks": ["Tackle", "Charm"],
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "held_item": None,
            "pokemon_defeated": 0,
            "stats": {},
            "level": 50,
            "xp": 0,
            "friendship": 300,
        }
        settings = mock.MagicMock()
        settings.get = lambda k, d=None: {
            "misc.remove_level_cap": False,
            "gui.pop_up_dialog_message_on_defeat": False,
        }.get(k, d)
        ef.settings_obj = settings
        ef.translator = mock.MagicMock()
        ef.translator.translate = lambda *a, **k: "msg"
        ef.services = mock.MagicMock()
        ef.services.db = save = _FakeRewardDB(main_data)
        ef.ankimon_db = mock.MagicMock()
        # Never level up: this is the no-level-up victory the seed exists for.
        ef.find_experience_for_level = lambda *a, **k: 10**9
        _never_level_up_in_reward_rules(orig)
        ef.limit_ev_yield = lambda have, add: {
            "hp": 0,
            "attack": 0,
            "defense": 0,
            "special-attack": 0,
            "special-defense": 0,
            "speed": 0,
        }
        ef.check_friendship_evolution_for_pokemon = mock.MagicMock(return_value=None)
        ef.check_evolution_for_pokemon = mock.MagicMock(return_value=None)

        main = types.SimpleNamespace(
            name="Pikachu",
            growth_rate="medium",
            level=50,
            xp=0,
            individual_id=main_individual_id,
            id=25,
            everstone=False,
            friendship=300,
            gender="F",
            stats={},
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            hp=100,
            held_item=None,
            pokemon_defeated=0,
            tier="Normal",
            is_favorite=False,
            evolution_rejected=False,
            invalidate_cp_cache=lambda: None,
            update_stats=lambda: None,
        )
        enemy = types.SimpleNamespace(ev_yield={})

        ef.save_main_pokemon_progress(
            main, enemy, 5, {}, mock.MagicMock(), mock.MagicMock()
        )

        checker = ef.check_friendship_evolution_for_pokemon
        if not checker.called:
            return "not called", save
        checker.assert_called_once()
        return checker.call_args.kwargs.get("attacks"), save
    finally:
        for n, v in orig.items():
            if n != _REWARD_RULES_KEY:
                setattr(ef, n, v)
        _restore_reward_rules(orig)


def test_victory_seeds_the_moveset_when_the_stored_row_is_this_pokemon():
    # The checker gets this Pokemon's own committed moveset, so it needs no
    # DB read of its own on the review path.
    attacks, save = _run_victory_with_stored_row("iid", "iid")
    assert attacks == ["Tackle", "Charm"]
    assert len(save.saved) == 1


@pytest.mark.parametrize(
    "stored_id,main_id",
    [("someone-else", "iid"), (None, "iid"), (None, None)],
    ids=["another-pokemon", "record-without-id", "neither-has-an-id"],
)
def test_victory_never_rewards_or_reads_another_pokemons_record(stored_id, main_id):
    """The reward reads and writes this Pokemon's record by individual_id.

    A record that cannot be shown to be this Pokemon's (another individual, or
    no id on either side) is never rewarded and its moveset never reaches the
    evolution checkers: a Charm there would offer Sylveon to an Eevee that
    knows no Fairy move.
    """
    attacks, save = _run_victory_with_stored_row(stored_id, main_id)
    assert attacks == "not called"
    assert save.saved == []


def test_victory_seed_tolerates_int_vs_str_id_drift():
    # individual_id is TEXT in the schema but callers have passed ints; the
    # reward must not skip a genuine match over the type alone.
    attacks, save = _run_victory_with_stored_row(7, "7")
    assert attacks == ["Tackle", "Charm"]
    assert len(save.saved) == 1


def test_soothe_bell_boosts_friendship_gain_by_half(monkeypatch):
    """Soothe Bell (real-game effect: 1.5x friendship gained per step/event)
    held by the main Pokémon must scale save_main_pokemon_progress's
    friendship roll the same way Lucky Egg already scales XP."""
    import types

    names = (
        "settings_obj",
        "translator",
        "services",
        "ankimon_db",
        "find_experience_for_level",
        "limit_ev_yield",
        "check_friendship_evolution_for_pokemon",
        "check_evolution_for_pokemon",
    )
    orig = {n: getattr(ef, n) for n in names}
    monkeypatch.setattr(ef.random, "randint", lambda a, b: 6)
    try:
        settings = mock.MagicMock()
        settings.get = lambda k, d=None: {
            "misc.remove_level_cap": False,
            "gui.pop_up_dialog_message_on_defeat": False,
        }.get(k, d)
        ef.settings_obj = settings
        ef.translator = mock.MagicMock()
        ef.translator.translate = lambda *a, **k: "msg"
        ef.services = mock.MagicMock()
        ef.ankimon_db = mock.MagicMock()
        ef.find_experience_for_level = lambda *a, **k: 10**9  # never level up
        _never_level_up_in_reward_rules(orig)
        ef.limit_ev_yield = lambda have, add: {
            "hp": 0,
            "attack": 0,
            "defense": 0,
            "special-attack": 0,
            "special-defense": 0,
            "speed": 0,
        }
        ef.check_friendship_evolution_for_pokemon = mock.MagicMock(return_value=None)
        ef.check_evolution_for_pokemon = mock.MagicMock(return_value=None)

        def _make_main(held_item):
            return types.SimpleNamespace(
                name="Pikachu",
                growth_rate="medium",
                level=50,
                xp=0,
                individual_id="iid",
                id=25,
                everstone=False,
                friendship=300,
                stats={},
                ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                hp=100,
                held_item=held_item,
                pokemon_defeated=0,
                tier="Normal",
                is_favorite=False,
                evolution_rejected=False,
                invalidate_cp_cache=lambda: None,
                update_stats=lambda: None,
            )

        enemy = types.SimpleNamespace(ev_yield={})

        def _save(held_item):
            return _FakeRewardDB(
                {
                    "individual_id": "iid",
                    "name": "Pikachu",
                    "level": 50,
                    "xp": 0,
                    "friendship": 300,
                    "held_item": held_item,
                    "attacks": ["Tackle"],
                    "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                }
            )

        main_no_item = _make_main(None)
        ef.services.db = save = _save(None)
        ef.save_main_pokemon_progress(
            main_no_item, enemy, 5, {}, mock.MagicMock(), None
        )
        assert save.saved[-1]["friendship"] == 306

        main_soothe = _make_main("soothe-bell")
        ef.services.db = save = _save("soothe-bell")
        ef.save_main_pokemon_progress(main_soothe, enemy, 5, {}, mock.MagicMock(), None)
        assert save.saved[-1]["friendship"] == 309

        assert main_no_item.friendship == 300 + 6
        assert main_soothe.friendship == 300 + int(6 * 1.5)
    finally:
        for n, v in orig.items():
            if n != _REWARD_RULES_KEY:
                setattr(ef, n, v)
        _restore_reward_rules(orig)


def test_new_pokemon_clears_the_players_volatile_status(monkeypatch):
    """A new wild encounter must clear the PLAYER's volatiles, not just the enemy's.

    ``new_pokemon`` rebuilds the enemy object from ``pokemon_data`` (which carries
    a fresh ``volatile_status``), but ``main_pokemon`` survives between encounters.
    Without this reset a confusion/leechseed from the battle that just ended is
    still on the player at the start of the next one, and gets handed to the
    engine on turn 1. The hooks-level reset cannot cover it: that runs only on the
    ``state is not None`` path, and ``new_pokemon`` sets ``_state.new_state = None``.

    ``generate_random_pokemon`` is stubbed to raise, which both keeps the test off
    the heavy encounter-generation path and pins the reset as happening BEFORE it.
    """

    class _Stop(Exception):
        pass

    class _Player:
        def __init__(self):
            self.level = 50
            self.volatile_status = {"confusion", "leechseed"}

    player = _Player()
    monkeypatch.setattr(ef, "main_pokemon", player)
    monkeypatch.setattr(ef, "clear_auto_battle_override", lambda: None)

    def _stop(*args, **kwargs):
        raise _Stop()

    monkeypatch.setattr(ef, "generate_random_pokemon", _stop)

    try:
        ef.new_pokemon(mock.MagicMock(), None, mock.MagicMock(), None)
    except _Stop:
        pass

    assert player.volatile_status == set()


def test_new_pokemon_tolerates_a_player_without_volatile_status(monkeypatch):
    """The reset must not crash on a main_pokemon that predates the attribute."""

    class _Stop(Exception):
        pass

    class _LegacyPlayer:
        def __init__(self):
            self.level = 50

    player = _LegacyPlayer()
    monkeypatch.setattr(ef, "main_pokemon", player)
    monkeypatch.setattr(ef, "clear_auto_battle_override", lambda: None)

    def _stop(*args, **kwargs):
        raise _Stop()

    monkeypatch.setattr(ef, "generate_random_pokemon", _stop)

    try:
        ef.new_pokemon(mock.MagicMock(), None, mock.MagicMock(), None)
    except _Stop:
        pass

    assert not hasattr(player, "volatile_status")


@pytest.mark.parametrize("main_level", [1, 98, 99, 100, 101, 150])
@pytest.mark.parametrize("remove_cap", [False, True])
@pytest.mark.parametrize("upper_bound", [False, True])
def test_generate_random_pokemon_level_cap(
    monkeypatch, main_level, remove_cap, upper_bound
):
    """Both ends of the level roll honor the cap and the level-100 convention.

    The level cap is applied to the *rolled result*, not to the roll range: the
    +/-3 window handed to ``randint`` stays unclamped even when it would exceed
    100 (so level-100-requiring species keep their original rarity at main
    levels 98 and 99), and any over-100 roll is clamped down to 100 afterwards.
    """
    settings = mock.Mock()
    settings.get.side_effect = lambda key, default=None: {
        "misc.remove_level_cap": remove_cap,
    }.get(key, default)
    monkeypatch.setattr(ef, "settings_obj", settings)
    randint_mock = mock.Mock(side_effect=lambda a, b: b if upper_bound else a)
    monkeypatch.setattr(ef.random, "randint", randint_mock)
    monkeypatch.setattr(ef, "get_tier", lambda *args, **kwargs: "Normal")
    monkeypatch.setattr(ef, "get_all_pokemon_in_tier", lambda tier: [1])
    monkeypatch.setattr(ef, "check_id_ok", lambda pokemon_id: True)
    monkeypatch.setattr(ef, "check_min_generate_level", lambda name: 1)
    monkeypatch.setattr(ef, "_get_regional_form_lookup", lambda: {})
    # Keep genuine species data and prerequisite checks while isolating unrelated
    # asset tables (learnsets, species CSV, etc.) from this boundary test.
    monkeypatch.setattr(ef, "get_base_experience", lambda pokemon_id: 64)
    monkeypatch.setattr(ef, "get_growth_rate", lambda pokemon_id: "medium")
    monkeypatch.setattr(ef, "get_effort_values", lambda pokemon_id: {})
    monkeypatch.setattr(ef, "get_all_pokemon_moves", lambda name, level: ["tackle"])
    unread = mock.Mock(side_effect=AssertionError("must use the supplied snapshot"))
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", unread)
    monkeypatch.setattr(
        sys.modules["Ankimon.utils"], "load_collected_pokemon_ids", unread
    )

    tracker = mock.Mock()
    tracker.get_total_reviews.return_value = 100
    result = ef.generate_random_pokemon(
        main_level, tracker, trainer_level=1, main_level=main_level, collected_ids=set()
    )

    level_low = max(1, main_level - 3)
    level_high = main_level + 3
    level_call = next(
        call for call in randint_mock.call_args_list if call.args[0] == level_low
    )
    assert level_call.args == (level_low, level_high)

    rolled_level = level_high if upper_bound else level_low
    expected = rolled_level if remove_cap else min(100, rolled_level)
    if main_level >= 100 and not remove_cap:
        expected = 100  # Preserve the established max-level encounter behavior.
    assert result[1] == 1
    assert result[2] == expected
    unread.assert_not_called()


@pytest.mark.parametrize(
    "collected_ids,history_ids,shiny,expected_catch",
    [
        (set(), set(), False, True),
        ({25}, {25}, False, False),
        ({25}, {25}, True, True),
        (set(), {25}, False, False),  # Evolved/traded/imported after startup.
        ({25}, set(), False, True),  # The supplied active cache cannot win.
    ],
)
def test_auto_catch_refreshes_history_once(
    monkeypatch, collected_ids, history_ids, shiny, expected_catch
):
    settings = mock.Mock()
    settings.get.side_effect = lambda key, default=None: (
        3 if key == "battle.automatic_battle" else False
    )
    tracker = mock.Mock(faint_processed=False)
    catch = mock.Mock()
    kill = mock.Mock()
    new = mock.Mock()
    monkeypatch.setattr(ef, "settings_obj", settings)
    monkeypatch.setattr(ef, "ankimon_tracker_obj", tracker)
    monkeypatch.setattr(ef, "catch_pokemon", catch)
    monkeypatch.setattr(ef, "kill_pokemon", kill)
    monkeypatch.setattr(ef, "new_pokemon", new)
    monkeypatch.setattr(ef, "_auto_battle_override", None)
    refresh = mock.Mock(return_value=history_ids)
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", refresh)
    enemy = types.SimpleNamespace(id=25, name="pikachu", tier="Normal", shiny=shiny)
    assert (
        ef.handle_enemy_faint(
            mock.Mock(),
            enemy,
            collected_ids,
            mock.Mock(),
            mock.Mock(),
            mock.Mock(),
            mock.Mock(),
            {},
        )
        is True
    )
    assert catch.call_count == int(expected_catch)
    assert kill.call_count == int(not expected_catch)
    new.assert_called_once()
    assert tracker.faint_processed is True
    refresh.assert_called_once_with()


def test_a_catch_that_could_not_be_saved_can_be_tried_again(monkeypatch):
    refused = sqlite3.OperationalError("attempt to write a readonly database")
    save = mock.Mock(side_effect=[refused, None])
    monkeypatch.setattr(ef, "save_caught_pokemon", save)
    monkeypatch.setattr(ef, "translator", mock.Mock())
    tracker = types.SimpleNamespace(caught=0)
    enemy = types.SimpleNamespace(id=25, name="pikachu", tier="Normal", shiny=False)
    collected_ids = set()

    def press_catch():
        ef.catch_pokemon(enemy, tracker, None, "", collected_ids, {})

    with pytest.raises(sqlite3.OperationalError):
        press_catch()
    assert tracker.caught == 0
    assert collected_ids == set()

    press_catch()
    assert save.call_count == 2
    assert collected_ids == {25}

    press_catch()
    assert save.call_count == 2, "a saved catch must not be saved again"


@pytest.mark.parametrize(
    ("totem_id", "totem_name"),
    [
        (10093, "Raticate-Alola-Totem"),
        (10149, "Marowak-Alola-Totem"),
    ],
)
def test_alolan_totems_protected_by_auto_catch_regional(
    monkeypatch, totem_id, totem_name
):
    assert ef.encounter_data.REGIONAL_FORM_REGION[totem_id] == "alola"
    assert totem_id not in ef.encounter_data.REGIONAL_FORMS["alola"]

    settings = mock.Mock()

    def _get(key, default=None):
        if key == "battle.automatic_battle":
            return 3
        if key == "battle.auto_catch_regional":
            return True
        if key == "battle.auto_catch_wishlist":
            return []
        if key.startswith("battle.auto_catch_"):
            return False
        return default

    settings.get.side_effect = _get
    tracker = mock.Mock(faint_processed=False)
    catch = mock.Mock()
    kill = mock.Mock()
    new = mock.Mock()
    monkeypatch.setattr(ef, "settings_obj", settings)
    monkeypatch.setattr(ef, "ankimon_tracker_obj", tracker)
    monkeypatch.setattr(ef, "catch_pokemon", catch)
    monkeypatch.setattr(ef, "kill_pokemon", kill)
    monkeypatch.setattr(ef, "new_pokemon", new)
    monkeypatch.setattr(ef, "_auto_battle_override", None)
    monkeypatch.setattr(ef, "load_collected_pokemon_ids", lambda: {totem_id})

    enemy = types.SimpleNamespace(
        id=totem_id, name=totem_name, tier="Normal", shiny=False
    )
    assert (
        ef.handle_enemy_faint(
            mock.Mock(),
            enemy,
            {totem_id},
            mock.Mock(),
            mock.Mock(),
            mock.Mock(),
            mock.Mock(),
            {},
        )
        is True
    )
    catch.assert_called_once()
    kill.assert_not_called()
    new.assert_called_once()
    assert tracker.faint_processed is True
