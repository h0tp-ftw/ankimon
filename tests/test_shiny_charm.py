import importlib
import inspect
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, NonCallableMock

import pytest

for _mod_name in list(sys.modules):
    if _mod_name == "Ankimon" or _mod_name.startswith("Ankimon."):
        if isinstance(sys.modules[_mod_name], NonCallableMock):
            del sys.modules[_mod_name]

from Ankimon import utils
from Ankimon.functions import (
    encounter_functions,
    pokedex_functions,
    pokemon_functions,
)
from Ankimon.services import services


@pytest.fixture(autouse=True)
def _reset_shiny_charm_cache():
    invalidate = getattr(pokemon_functions, "invalidate_shiny_charm_cache", None)
    if callable(invalidate):
        invalidate()
    never_scanned = getattr(encounter_functions, "_SHINY_CHARM_SCAN_NEVER", None)
    if never_scanned is not None:
        encounter_functions._shiny_charm_catch_scan_save = never_scanned
    yield
    if callable(invalidate):
        invalidate()


# ---------------------------------------------------------------------------
# 1. has_shiny_charm(), caching & shiny_chance()
# ---------------------------------------------------------------------------


def test_has_shiny_charm_false_when_db_is_none(monkeypatch):
    monkeypatch.setattr(services, "db", None)
    assert pokemon_functions.has_shiny_charm() is False


@pytest.mark.parametrize(
    "item_row, expected",
    [
        (None, False),
        ({"item_name": "shiny-charm", "quantity": 0}, False),
        ({"item_name": "shiny-charm", "quantity": 1}, True),
        ({"item_name": "shiny-charm", "quantity": 2}, True),
    ],
)
def test_has_shiny_charm_reads_db_quantity(monkeypatch, item_row, expected):
    fake_db = MagicMock()
    fake_db.get_item.return_value = item_row
    monkeypatch.setattr(services, "db", fake_db)

    assert pokemon_functions.has_shiny_charm() is expected
    fake_db.get_item.assert_called_once_with("shiny-charm")


def test_has_shiny_charm_caches_db_lookup_until_invalidated(monkeypatch):
    token = ["save-v1"]
    fake_db = MagicMock()
    fake_db.identity_token.side_effect = lambda: token[0]
    fake_db.get_item.return_value = None
    monkeypatch.setattr(services, "db", fake_db)

    # Repeated encounter checks reuse the cached result (1 DB read total)
    assert pokemon_functions.has_shiny_charm() is False
    assert pokemon_functions.has_shiny_charm() is False
    assert fake_db.get_item.call_count == 1

    # Explicit invalidation forces a fresh DB read
    fake_db.get_item.return_value = {"item_name": "shiny-charm", "quantity": 1}
    pokemon_functions.invalidate_shiny_charm_cache()
    assert pokemon_functions.has_shiny_charm() is True
    assert fake_db.get_item.call_count == 2

    # Changing identity_token (e.g. save import / profile switch) also invalidates
    fake_db.get_item.return_value = None
    token[0] = "save-v2"
    assert pokemon_functions.has_shiny_charm() is False
    assert fake_db.get_item.call_count == 3


def test_has_shiny_charm_never_raises_on_db_error(monkeypatch):
    fake_db = MagicMock()
    fake_db.identity_token.return_value = "save-v1"
    fake_db.get_item.side_effect = RuntimeError("database is locked")
    monkeypatch.setattr(services, "db", fake_db)

    # The roll lives in the encounter generator: a failed read means base odds.
    assert pokemon_functions.has_shiny_charm() is False

    # Not cached, so the next roll retries the lookup.
    fake_db.get_item.side_effect = None
    fake_db.get_item.return_value = {"item_name": "shiny-charm", "quantity": 1}
    assert pokemon_functions.has_shiny_charm() is True


def test_give_item_invalidates_shiny_charm_cache_after_purchase(monkeypatch):
    # Resolve through sys.modules: other suites re-import the Ankimon package,
    # so the modules bound at collection time may no longer be the live ones.
    utils = importlib.import_module("Ankimon.utils")
    pokemon_functions = importlib.import_module("Ankimon.functions.pokemon_functions")
    registry = importlib.import_module("Ankimon.services").services

    fake_db = MagicMock()
    fake_db.identity_token.return_value = "save-v1"
    monkeypatch.setattr(registry, "db", fake_db)

    # An encounter caches "not owned" before the player buys the charm.
    fake_db.get_item.return_value = None
    assert pokemon_functions.has_shiny_charm() is False

    # The shop's purchase path is give_item().
    fake_db.get_item.return_value = {"item_name": "shiny-charm", "quantity": 1}
    utils.give_item("shiny-charm")

    assert pokemon_functions.has_shiny_charm() is True
    assert fake_db.get_item.call_count == 3


def test_maybe_grant_shiny_charm_never_raises(monkeypatch):
    fake_db = MagicMock()
    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", lambda db: True)

    # A failed reward write must not abort the catch/evolution/trade/fossil save.
    fake_db.get_item.return_value = None
    fake_db.add_item.side_effect = RuntimeError("database is locked")
    assert pokedex_functions.maybe_grant_shiny_charm(fake_db) is False

    # So must a failed ownership read.
    fake_db.get_item.side_effect = RuntimeError("database is locked")
    assert pokedex_functions.maybe_grant_shiny_charm(fake_db) is False

    # And a failed announcement: the charm is already the player's by then.
    fake_db.get_item.side_effect = None
    fake_db.add_item.side_effect = None
    monkeypatch.setattr(
        "Ankimon.functions.drawing_utils.show_message",
        MagicMock(side_effect=RuntimeError("reviewer closed")),
    )
    assert pokedex_functions.maybe_grant_shiny_charm(fake_db) is True


@pytest.mark.parametrize(
    "has_charm, rand_val, expected",
    [
        (False, 0, True),
        (False, 1, False),
        (False, 2, False),
        (True, 0, True),
        (True, 1, True),
        (True, 2, True),
        (True, 3, False),
    ],
)
def test_shiny_chance_odds_boundary(monkeypatch, has_charm, rand_val, expected):
    monkeypatch.setattr(pokemon_functions, "has_shiny_charm", lambda: has_charm)
    monkeypatch.setattr(pokemon_functions.random, "getrandbits", lambda bits: rand_val)

    assert pokemon_functions.shiny_chance() is expected


# ---------------------------------------------------------------------------
# 2. get_pokedex_completion(), is_pokedex_complete() & maybe_grant_shiny_charm()
# ---------------------------------------------------------------------------


def test_pokedex_completion_and_form_id_resolution(monkeypatch):
    fake_pokedex = {
        "bulbasaur": {"species_id": 1, "actual_id": 1},
        "charmander": {"species_id": 4, "actual_id": 4},
        "raichualola": {"species_id": 26, "actual_id": 10100},
    }
    monkeypatch.setattr(pokedex_functions, "_load_pokedex_cache", lambda: fake_pokedex)
    monkeypatch.setattr(
        pokedex_functions,
        "search_pokedex_by_id",
        lambda pid: "raichualola" if pid == 10100 else "Pokémon not found",
    )
    monkeypatch.setattr(
        pokedex_functions,
        "search_pokedex",
        lambda name, field: 26
        if (name == "raichualola" and field == "species_id")
        else [],
    )

    fake_db = MagicMock()

    # Incomplete: 2 of 3 species
    fake_db.get_caught_ids.return_value = {1, 10100}
    assert pokedex_functions.get_pokedex_completion(fake_db) == (2, 3)
    assert pokedex_functions.is_pokedex_complete(fake_db) is False

    # Complete: form ID 10100 resolves to base species 26
    fake_db.get_caught_ids.return_value = {1, 4, 10100}
    assert pokedex_functions.get_pokedex_completion(fake_db) == (3, 3)
    assert pokedex_functions.is_pokedex_complete(fake_db) is True


def test_pokedex_completion_returns_zero_when_db_is_none(monkeypatch):
    monkeypatch.setattr(services, "db", None)
    assert pokedex_functions.get_pokedex_completion(None) == (0, 0)
    assert pokedex_functions.is_pokedex_complete(None) is False


def test_maybe_grant_shiny_charm_returns_false_when_db_is_none(monkeypatch):
    monkeypatch.setattr(services, "db", None)
    assert pokedex_functions.maybe_grant_shiny_charm(None) is False


def test_maybe_grant_shiny_charm_grants_and_notifies_when_complete(monkeypatch):
    fake_db = MagicMock()
    fake_db.get_item.return_value = None
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", lambda db: True)
    tooltip_mock = MagicMock()
    monkeypatch.setattr("Ankimon.functions.drawing_utils.show_message", tooltip_mock)

    assert pokedex_functions.maybe_grant_shiny_charm(fake_db) is True
    fake_db.add_item.assert_called_once_with("shiny-charm", 1)
    tooltip_mock.assert_called_once()


def test_maybe_grant_shiny_charm_silent_skips_tooltip(monkeypatch):
    fake_db = MagicMock()
    fake_db.get_item.return_value = None
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", lambda db: True)
    tooltip_mock = MagicMock()
    monkeypatch.setattr("Ankimon.functions.drawing_utils.show_message", tooltip_mock)

    assert pokedex_functions.maybe_grant_shiny_charm(fake_db, silent=True) is True
    fake_db.add_item.assert_called_once_with("shiny-charm", 1)
    tooltip_mock.assert_not_called()


def test_maybe_grant_shiny_charm_skips_when_already_owned(monkeypatch):
    fake_db = MagicMock()
    fake_db.get_item.return_value = {"item_name": "shiny-charm", "quantity": 1}
    completion_mock = MagicMock(return_value=True)
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", completion_mock)

    assert pokedex_functions.maybe_grant_shiny_charm(fake_db) is False
    completion_mock.assert_not_called()
    fake_db.add_item.assert_not_called()


def test_maybe_grant_shiny_charm_skips_when_dex_incomplete(monkeypatch):
    fake_db = MagicMock()
    fake_db.get_item.return_value = None
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", lambda db: False)

    assert pokedex_functions.maybe_grant_shiny_charm(fake_db) is False
    fake_db.add_item.assert_not_called()


# ---------------------------------------------------------------------------
# 3. save_caught_pokemon() auto-reward on Pokédex completion
# ---------------------------------------------------------------------------


def _make_enemy(pokemon_id=25, name="pikachu"):
    enemy = MagicMock()
    enemy.id = pokemon_id
    enemy.name = name
    enemy.tier = None
    enemy.xp = 0
    enemy.calculate_max_hp.return_value = 50
    enemy.to_dict.return_value = {
        "id": pokemon_id,
        "name": name,
        "level": 5,
        "base_stats": {
            "hp": 35,
            "atk": 55,
            "def": 40,
            "spa": 50,
            "spd": 50,
            "spe": 90,
        },
        "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
    }
    return enemy


def test_save_caught_pokemon_grants_shiny_charm_on_final_new_species(monkeypatch):
    fake_db = MagicMock()
    fake_db.get_caught_ids.return_value = {1, 4}  # 25 is NOT caught yet
    fake_db.get_item.return_value = None
    fake_db.save_pokemon.return_value = True

    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", lambda db: True)
    monkeypatch.setattr(encounter_functions, "_in_bulk_resolve", lambda: False)
    tooltip_mock = MagicMock()
    monkeypatch.setattr("Ankimon.functions.drawing_utils.show_message", tooltip_mock)

    encounter_functions.save_caught_pokemon(_make_enemy(25))

    fake_db.add_item.assert_called_once_with("shiny-charm", 1)
    tooltip_mock.assert_called_once()


def test_save_caught_pokemon_does_not_grant_if_already_owned(monkeypatch):
    fake_db = MagicMock()
    fake_db.get_caught_ids.return_value = {1, 4}
    fake_db.get_item.return_value = {"item_name": "shiny-charm", "quantity": 1}
    fake_db.save_pokemon.return_value = True

    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(pokedex_functions, "is_pokedex_complete", lambda db: True)

    encounter_functions.save_caught_pokemon(_make_enemy(25))

    fake_db.add_item.assert_not_called()


def test_save_caught_pokemon_skips_completion_check_for_duplicate_catch(monkeypatch):
    fake_db = MagicMock()
    fake_db.identity_token.return_value = "save-v1"
    fake_db.get_caught_ids.return_value = {1, 4, 25}  # 25 already caught
    fake_db.save_pokemon.return_value = True
    # An earlier catch against this save already ran the dex scan.
    encounter_functions._shiny_charm_catch_scan_save = "save-v1"

    monkeypatch.setattr(services, "db", fake_db)
    grant_mock = MagicMock(return_value=True)
    monkeypatch.setattr(encounter_functions, "maybe_grant_shiny_charm", grant_mock)

    encounter_functions.save_caught_pokemon(_make_enemy(25))

    grant_mock.assert_not_called()
    fake_db.add_item.assert_not_called()


def test_save_caught_pokemon_scans_dex_on_first_catch_for_a_save(monkeypatch):
    fake_db = MagicMock()
    fake_db.identity_token.return_value = "save-v1"
    fake_db.get_caught_ids.return_value = {1, 4, 25}  # the catch adds no species
    fake_db.save_pokemon.return_value = True

    monkeypatch.setattr(services, "db", fake_db)
    grant_mock = MagicMock(return_value=False)
    monkeypatch.setattr(encounter_functions, "maybe_grant_shiny_charm", grant_mock)

    # A failed payment must leave the first-catch scan available for the retry.
    fake_db.save_pokemon.side_effect = OSError("failed ball payment")
    with pytest.raises(OSError, match="failed ball payment"):
        encounter_functions.save_caught_pokemon(_make_enemy(25), spend_item="poke-ball")
    grant_mock.assert_not_called()
    fake_db.save_pokemon.side_effect = None

    encounter_functions.save_caught_pokemon(_make_enemy(25))

    # The dex may already have been complete when the charm arrived, so the
    # first catch against a save scans even for a duplicate species.
    grant_mock.assert_called_once()

    # From then on only a catch that adds a new species can complete the dex.
    encounter_functions.save_caught_pokemon(_make_enemy(25))
    assert grant_mock.call_count == 1
    fake_db.get_caught_ids.return_value = {1, 4}
    encounter_functions.save_caught_pokemon(_make_enemy(25))
    assert grant_mock.call_count == 2


def test_save_caught_pokemon_first_catch_scan_restarts_for_a_new_save(monkeypatch):
    fake_db = MagicMock()
    fake_db.identity_token.return_value = "save-v1"
    fake_db.get_caught_ids.return_value = {1, 4, 25}
    fake_db.save_pokemon.return_value = True

    monkeypatch.setattr(services, "db", fake_db)
    grant_mock = MagicMock(return_value=False)
    monkeypatch.setattr(encounter_functions, "maybe_grant_shiny_charm", grant_mock)

    encounter_functions.save_caught_pokemon(_make_enemy(25))
    fake_db.identity_token.return_value = "save-v2"  # profile switch / save swap
    encounter_functions.save_caught_pokemon(_make_enemy(25))

    assert grant_mock.call_count == 2


def test_fossil_hint_fires_on_duplicate_desktop_catch_after_bulk_catch(monkeypatch):
    from Ankimon.functions import fossil_completion

    caught = {1}
    user_data = {}
    bulk = [True]
    notifications = []

    fake_db = MagicMock()
    fake_db.identity_token.return_value = "save-v1"
    fake_db.get_caught_ids.side_effect = lambda: set(caught)
    fake_db.get_user_data.side_effect = lambda key, default=None: user_data.get(
        key, default
    )
    fake_db.set_user_data.side_effect = lambda key, val: (
        user_data.__setitem__(key, val) or True
    )

    def _save_pokemon(pokemon, **extra):
        caught.add(pokemon["id"])
        return True

    fake_db.save_pokemon.side_effect = _save_pokemon
    fake_ui = SimpleNamespace(
        notify=lambda level, msg: notifications.append((level, msg)),
        run_on_main=lambda fn: fn(),
    )

    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(services, "ui", fake_ui)
    monkeypatch.setattr(encounter_functions, "maybe_grant_shiny_charm", lambda *a, **k: False)
    monkeypatch.setattr(encounter_functions, "_in_bulk_resolve", lambda: bulk[0])
    monkeypatch.setattr(
        fossil_completion, "get_standard_catchable_ids", lambda: frozenset({1, 25})
    )
    monkeypatch.setattr(
        fossil_completion, "get_fossil_base_ids", lambda: frozenset({138})
    )

    # Bulk/mobile replay catches the final standard species (25).
    encounter_functions.save_caught_pokemon(_make_enemy(25))
    assert encounter_functions._shiny_charm_catch_scan_save == "save-v1"
    assert notifications == []
    assert not user_data.get(fossil_completion.FOSSIL_HINT_FLAG)

    # Subsequent desktop catch is a duplicate (check_dex is False), yet the hint fires.
    bulk[0] = False
    encounter_functions.save_caught_pokemon(_make_enemy(25))
    assert notifications == [("info", fossil_completion.FOSSIL_HINT_MESSAGE)]
    assert user_data[fossil_completion.FOSSIL_HINT_FLAG] is True

    # Persisted flag prevents showing the hint again.
    encounter_functions.save_caught_pokemon(_make_enemy(25))
    assert len(notifications) == 1


# ---------------------------------------------------------------------------
# 4. items.csv, Sprite, Random-Drop Exclusion & Held-Item Protection
# ---------------------------------------------------------------------------


def test_items_csv_shiny_charm_cost():
    row = pokedex_functions.load_items_cost_index().get("shiny-charm")
    assert row is not None
    assert int(row["cost"]) == 150000


def test_shiny_charm_bundled_sprite_exists():
    sprite_path = utils.get_item_sprite_path("shiny-charm")
    assert sprite_path.is_file()


def test_random_item_never_grants_shiny_charm(monkeypatch):
    utils.clear_utils_caches()
    monkeypatch.setattr(
        utils.os, "listdir", lambda _: ["shiny-charm.png", "potion.png"]
    )
    granted = []
    monkeypatch.setattr(utils, "give_item", lambda name: granted.append(name))

    try:
        picked = utils.random_item()
        assert picked is not None
        assert picked != "shiny-charm"
        assert granted == [picked]
        assert "potion" in (utils._random_item_cache or [])
        assert "shiny-charm" not in (utils._random_item_cache or [])
    finally:
        utils.clear_utils_caches()


def test_pokemon_give_held_item_blocks_shiny_charm(monkeypatch):
    if isinstance(sys.modules.get("Ankimon.pyobj.pokemon_obj"), NonCallableMock):
        monkeypatch.delitem(sys.modules, "Ankimon.pyobj.pokemon_obj", raising=False)
    from Ankimon.pyobj.pokemon_obj import PokemonObject

    fake_db = MagicMock()
    monkeypatch.setattr(services, "db", fake_db)

    pkmn = PokemonObject(
        name="pikachu",
        id=25,
        level=5,
        type=["Electric"],
        shiny=False,
        ability="static",
        gender="M",
        growth_rate="medium-fast",
        captured_date="2026-01-01",
        tier="Normal",
        individual_id="test-pika-1",
    )
    pkmn.give_held_item("shiny-charm")

    assert pkmn.held_item is None
    fake_db.update_item_quantity.assert_not_called()


# ---------------------------------------------------------------------------
# 5. Web Shop & Bag: handle_buy, handle_use & handle_use_with_target
# ---------------------------------------------------------------------------


class _DummyQtBase:
    def __init__(self, *args, **kwargs):
        pass


_QT_BASE_CLASSES = {
    name: type(name, (_DummyQtBase,), {})
    for name in (
        "QObject",
        "QDialog",
        "QWidget",
        "QMainWindow",
        "QWebEnginePage",
        "QWebEngineView",
        "QWebChannel",
        "QWebEngineUrlSchemeHandler",
        "QFrame",
        "QLabel",
        "QPushButton",
        "QScrollArea",
        "QThread",
        "QTimer",
        "QAbstractItemModel",
        "QAbstractListModel",
        "QStyledItemDelegate",
    )
}


def _fake_pyqt_slot(*args, **kwargs):
    if (
        len(args) == 1
        and callable(args[0])
        and not isinstance(args[0], type)
        and not kwargs
    ):
        return args[0]
    return lambda fn: fn


class _StubModule(ModuleType):
    def __init__(self, name, wrapped=None, is_package=False):
        super().__init__(name)
        self._wrapped = wrapped
        if is_package:
            self.__path__ = []

    def __getattr__(self, attr):
        if attr.startswith("__") and attr.endswith("__"):
            raise AttributeError(attr)

        if self._wrapped is not None and not isinstance(self._wrapped, NonCallableMock):
            val = getattr(self._wrapped, attr, None)
            if val is not None and not isinstance(val, NonCallableMock):
                return val

        if attr == "pyqtSlot":
            return _fake_pyqt_slot
        if attr == "pyqtSignal":
            return lambda *args, **kwargs: MagicMock()
        if attr in _QT_BASE_CLASSES:
            return _QT_BASE_CLASSES[attr]
        return MagicMock()


def _install_qt_and_aqt_stubs(monkeypatch):
    packages = {
        "PyQt6": (
            "QtCore",
            "QtGui",
            "QtWidgets",
            "QtWebChannel",
            "QtWebEngineCore",
            "QtWebEngineWidgets",
            "QtNetwork",
            "QtSvg",
            "QtMultimedia",
        ),
        "aqt": (
            "qt",
            "utils",
            "gui_hooks",
            "webview",
        ),
    }
    for pkg_name, submodules in packages.items():
        pkg_stub = _StubModule(pkg_name, sys.modules.get(pkg_name), is_package=True)
        monkeypatch.setitem(sys.modules, pkg_name, pkg_stub)
        for sub in submodules:
            full_name = f"{pkg_name}.{sub}"
            sub_stub = _StubModule(full_name, sys.modules.get(full_name))
            monkeypatch.setitem(sys.modules, full_name, sub_stub)
            setattr(pkg_stub, sub, sub_stub)


@pytest.fixture
def shop_obj(monkeypatch):
    mod = sys.modules.get("Ankimon.ankimon_items_web.shop_obj")
    cls = getattr(mod, "AnkimonItemsWeb", None) if mod is not None else None
    if (
        cls is not None
        and not isinstance(cls, NonCallableMock)
        and inspect.isfunction(getattr(cls, "handle_buy", None))
        and inspect.isfunction(getattr(cls, "handle_use", None))
        and inspect.isfunction(getattr(cls, "handle_use_with_target", None))
    ):
        yield mod
        return

    _install_qt_and_aqt_stubs(monkeypatch)

    orig_shop_obj = sys.modules.get("Ankimon.ankimon_items_web.shop_obj")
    if isinstance(sys.modules.get("Ankimon.ankimon_items_web"), NonCallableMock):
        monkeypatch.delitem(sys.modules, "Ankimon.ankimon_items_web", raising=False)
    monkeypatch.delitem(
        sys.modules, "Ankimon.ankimon_items_web.shop_obj", raising=False
    )

    loaded = importlib.import_module("Ankimon.ankimon_items_web.shop_obj")
    try:
        yield loaded
    finally:
        if orig_shop_obj is None:
            sys.modules.pop("Ankimon.ankimon_items_web.shop_obj", None)


def _make_stub_shop(cash=200_000):
    state = {"trainer.cash": cash}
    return SimpleNamespace(
        shop_manager=SimpleNamespace(
            get_daily_items=lambda: [],
            get_daily_tms=lambda: [],
            todays_daily_items=[],
            todays_daily_tms=[],
            tm_price=1000,
            daily_items_reroll_cost=100,
            get_callback=lambda key: state.get(key, 0),
            set_callback=lambda key, val: state.__setitem__(key, val),
            _state=state,
        ),
        _lookup_price=lambda name: 150_000 if name == "shiny-charm" else 0,
        _serialize_item=lambda **kwargs: kwargs,
        _find_serialized=lambda name: None,
        _get_skip_reroll_today=lambda: False,
    )


def test_handle_buy_shiny_charm_succeeds_once_and_blocks_duplicate(
    shop_obj, monkeypatch
):
    w = _make_stub_shop(cash=200_000)
    give_mock = MagicMock()
    monkeypatch.setattr(shop_obj, "give_item", give_mock)

    # First purchase succeeds
    w._find_serialized = lambda name: {
        "name": "shiny-charm",
        "ui_name": "Shiny Charm",
        "in_shop": True,
        "price": 150_000,
        "owned_quantity": 0,
        "item_type": None,
    }
    res = shop_obj.AnkimonItemsWeb.handle_buy(w, "shiny-charm", False)
    assert res["ok"] is True
    assert w.shop_manager._state["trainer.cash"] == 50_000
    give_mock.assert_called_once_with("shiny-charm", None)

    # Second purchase is blocked
    give_mock.reset_mock()
    w._find_serialized = lambda name: {
        "name": "shiny-charm",
        "ui_name": "Shiny Charm",
        "in_shop": True,
        "price": 150_000,
        "owned_quantity": 1,
        "item_type": None,
    }
    res2 = shop_obj.AnkimonItemsWeb.handle_buy(w, "shiny-charm", False)
    assert res2["ok"] is False
    assert "already owned" in res2["message"].lower()
    assert w.shop_manager._state["trainer.cash"] == 50_000
    give_mock.assert_not_called()


@pytest.mark.parametrize("name", ["Black-Augurite", "Peat-Block"])
def test_mart_charges_for_items_with_capitalized_sprite_names(
    shop_obj, monkeypatch, name
):
    """The Mart stocks items by sprite filename, and these two are capitalized.

    This goes through the Mart's own stock, price and purchase code. It once
    matched items.csv by the raw name, missed, and sold both for 0.
    """
    # The window's real methods on a plain object: a QDialog needs a QApplication.
    methods = {
        key: value
        for key, value in vars(shop_obj.AnkimonItemsWeb).items()
        if not key.startswith("__")
    }
    w = type("Mart", (), methods)()
    w.item_window = None
    w.shop_manager = _make_stub_shop(cash=5000).shop_manager
    w.shop_manager.settings_obj = None
    w.shop_manager.get_daily_items = lambda day: [{"name": name}]
    w.shop_manager.get_daily_tms = lambda day: []
    w.shop_manager.stock_left = lambda day: {}
    db = MagicMock()
    db.get_all_items.return_value = []
    db.get_all_pokemon.return_value = []
    db.get_user_data.return_value = None
    monkeypatch.setattr(shop_obj.services, "db", db)
    give_mock = MagicMock()
    monkeypatch.setattr(shop_obj, "give_item", give_mock)

    (item,) = w.get_inventory_data()["items"]
    assert (item["name"], item["price"]) == (name, 3000)

    assert w.handle_buy(name, False)["ok"] is True
    assert w.shop_manager._state["trainer.cash"] == 2000
    give_mock.assert_called_once_with(name, None)

    # 2000 left is not enough for a second one.
    assert w.handle_buy(name, False)["ok"] is False
    assert w.shop_manager._state["trainer.cash"] == 2000
    give_mock.assert_called_once()


def test_handle_use_blocks_shiny_charm(shop_obj):
    w = _make_stub_shop()
    w.item_window = MagicMock()
    w._find_serialized = lambda name: {
        "name": "shiny-charm",
        "owned_quantity": 1,
        "category": "other",
    }

    res = shop_obj.AnkimonItemsWeb.handle_use(w, "shiny-charm")

    assert res["ok"] is False
    assert "automatically" in res["message"].lower()
    w.item_window.dispatch_use.assert_not_called()


def test_handle_use_with_target_blocks_shiny_charm(shop_obj):
    w = _make_stub_shop()
    w.item_window = MagicMock()
    w._invalidate_pokemon_cache = MagicMock()
    w._find_serialized = lambda name: {
        "name": "shiny-charm",
        "owned_quantity": 1,
        "category": "other",
    }

    res = shop_obj.AnkimonItemsWeb.handle_use_with_target(w, "shiny-charm", "poke-123")

    assert res["ok"] is False
    assert "automatically" in res["message"].lower()
    w._invalidate_pokemon_cache.assert_not_called()
