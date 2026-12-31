"""Test atomic item evolution and nickname preservation with Qt dependencies stubbed."""

import importlib.util
import sys
import types
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

_src = Path(__file__).parent.parent / "src"


class MockQWidget:
    """Minimal ``QWidget`` stand-in so ``EvoWindow(QWidget)`` can be defined."""

    def __init__(self, *args, **kwargs):
        pass

    def setStyleSheet(self, *args):
        pass

    def setMaximumWidth(self, *args):
        pass

    def setMaximumHeight(self, *args):
        pass

    def layout(self):
        return MagicMock()

    def setLayout(self, *args):
        pass

    def close(self):
        pass

    def closeEvent(self, event):
        pass

    def hideEvent(self, event):
        pass

    def show(self):
        pass


def setup_mocks():
    # Packages with __path__ so the module's relative imports resolve.
    for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
        if _pkg not in sys.modules or isinstance(sys.modules[_pkg], MagicMock):
            _mod = types.ModuleType(_pkg)
            _mod.__path__ = [str(_src / _pkg.replace(".", "/"))]
            _mod.__package__ = _pkg
            sys.modules[_pkg] = _mod

    # External + heavy submodules stubbed (NOT Ankimon.services — the real,
    # aqt-free registry is loaded so services.db can be injected).
    for name in [
        "aqt",
        "aqt.utils",
        "aqt.gui_hooks",
        "aqt.operations",
        "aqt.reviewer",
        "aqt.webview",
        "aqt.main",
        "aqt.theme",
        "PyQt6",
        "PyQt6.QtWidgets",
        "PyQt6.QtGui",
        "PyQt6.QtCore",
        "anki",
        "anki.hooks",
        "anki.collection",
        "Ankimon.singletons",
        "Ankimon.pyobj.error_handler",
        "Ankimon.pyobj.attack_dialog",
        "Ankimon.pyobj.settings",
        "Ankimon.pyobj.pokemon_obj",
        "Ankimon.pyobj.InfoLogger",
        "Ankimon.pyobj.translator",
        "Ankimon.pyobj.test_window",
        "Ankimon.pyobj.reviewer_obj",
        "Ankimon.resources",
        "Ankimon.business",
        "Ankimon.utils",
        "Ankimon.functions.pokemon_functions",
        "Ankimon.functions.battle_functions",
        "Ankimon.functions.update_main_pokemon",
        "Ankimon.functions.badges_functions",
    ]:
        sys.modules[name] = MagicMock()

    # aqt.qt needs a real QWidget/QDialog so EvoWindow(QWidget) is a valid class.
    aqt_qt = MagicMock()
    aqt_qt.QWidget = MockQWidget
    aqt_qt.QDialog = MockQWidget
    sys.modules["aqt.qt"] = aqt_qt


def _force_load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_evo_window():
    """Load the real evolution_window + a real (mockable) pokedex_functions."""
    setup_mocks()
    pokedex_funcs = _force_load(
        "Ankimon.functions.pokedex_functions",
        _src / "Ankimon" / "functions" / "pokedex_functions.py",
    )
    evo_mod = _force_load(
        "Ankimon.pyobj.evolution_window",
        _src / "Ankimon" / "pyobj" / "evolution_window.py",
    )
    return evo_mod, pokedex_funcs


def _make_evo_window(evo_mod):
    class LocalMockEvoWindow(evo_mod.EvoWindow):
        def __init__(self):
            self.logger = MagicMock()
            self.translator = MagicMock()
            self.reviewer_obj = MagicMock()
            self.test_window = MagicMock()
            self.achievements = {}

    win = LocalMockEvoWindow()
    win.display_evo_complete = MagicMock()
    return win


def test_stop_evolution_movies_releases_movie_and_buffer():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    buffer = MagicMock()
    movie = MagicMock()
    win._evolution_movies = [(buffer, movie, 10, 20)]
    win._evolution_canvas = MagicMock()
    win._evolution_base_pixmap = MagicMock()
    win._evolution_instruction = (95, 430, "Choose to evolve")

    win._stop_evolution_movies()

    movie.stop.assert_called_once_with()
    movie.setDevice.assert_called_once_with(None)
    movie.deleteLater.assert_called_once_with()
    buffer.close.assert_called_once_with()
    buffer.deleteLater.assert_called_once_with()
    assert win._evolution_movies == []
    assert win._evolution_canvas is None
    assert win._evolution_base_pixmap is None
    assert win._evolution_instruction is None


def test_evolution_refresh_paints_instruction_after_movie_frames():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    canvas = MagicMock()
    base_pixmap = MagicMock()
    pixmap = MagicMock()
    frame = MagicMock()
    frame.isNull.return_value = False
    base_pixmap.copy.return_value = pixmap
    movie = MagicMock()
    movie.currentPixmap.return_value = frame
    painter = MagicMock()
    win._evolution_canvas = canvas
    win._evolution_base_pixmap = base_pixmap
    win._evolution_movies = [(MagicMock(), movie, 255, 285)]
    win._evolution_instruction = (
        95,
        430,
        "Choose to evolve your Pokémon, or cancel to keep it as is",
    )

    with patch.object(evo_mod, "QPainter", return_value=painter):
        win._refresh_evolution_canvas()

    assert painter.method_calls.index(
        next(call for call in painter.method_calls if call[0] == "drawPixmap")
    ) < painter.method_calls.index(
        next(call for call in painter.method_calls if call[0] == "drawText")
    )
    painter.drawText.assert_called_once_with(
        95, 430, "Choose to evolve your Pokémon, or cancel to keep it as is"
    )
    canvas.setPixmap.assert_called_once_with(pixmap)


def test_static_evolution_sprite_paints_instruction_after_sprite():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    base_pixmap = MagicMock()
    sprite_pixmap = MagicMock()
    sprite_pixmap.loadFromData.return_value = True
    sprite_pixmap.width.return_value = 100
    sprite_pixmap.height.return_value = 100
    sprite_pixmap.scaled.return_value = sprite_pixmap
    painter = MagicMock()
    parent = MagicMock()
    win._evolution_base_pixmap = base_pixmap
    win._evolution_instruction = (95, 430, "Choose to evolve")

    with (
        patch.object(evo_mod, "QPixmap", return_value=sprite_pixmap),
        patch.object(evo_mod, "QPainter", return_value=painter),
    ):
        win._add_evolution_sprite(parent, (b"sprite", False), 255, 285, 200, 200)

    methods = [call[0] for call in painter.method_calls]
    assert methods.index("drawPixmap") < methods.index("drawText")
    painter.drawText.assert_called_once_with(95, 430, "Choose to evolve")
    parent.setPixmap.assert_called_once_with(base_pixmap)


def _apply_common_patches():
    """Start patches for the pure helpers evolve_pokemon calls; return handles."""
    p = "Ankimon.pyobj.evolution_window."
    handles = {
        "search": patch(p + "search_pokedex").start(),
        "moves": patch(p + "_moves_gained_on_evolution").start(),
        "hp": patch(p + "calculate_hp").start(),
        "growth": patch(p + "get_growth_rate").start(),
        "base_exp": patch(p + "get_base_experience").start(),
        "cp": patch(p + "calculate_cp_from_dict").start(),
        "update_main": patch(p + "update_main_pokemon").start(),
        "badge": patch(p + "check_for_badge").start(),
        "is_alive": patch(p + "is_alive", return_value=False).start(),
        "atomic": patch(p + "save_item_evolution", return_value=True).start(),
        # The item data is a stand-in here, so nothing can be looked up in it.
        "gives": patch(p + "check_evolution_by_item").start(),
    }
    handles["gives"].side_effect = lambda species, *_: {133: 136, 440: 113}[species]
    handles["moves"].return_value = []
    handles["hp"].return_value = 100
    handles["growth"].return_value = "medium"
    handles["base_exp"].return_value = 100
    handles["cp"].return_value = 500
    handles["update_main"].return_value = (None, None)
    handles["badge"].return_value = True
    return handles


def _install_dialog_order_probe(evo_mod):
    """Record the move prompt's event-loop ordering without importing Qt."""
    events = []
    callbacks = []

    class ProbeTimer:
        @staticmethod
        def singleShot(interval, callback):
            assert interval == 0
            events.append("scheduled")
            callbacks.append(callback)

    class ProbeDialogCode:
        Accepted = 1

    class ProbeQDialog:
        DialogCode = ProbeDialogCode

    class ProbeAttackDialog:
        def __init__(self, attacks, new_attack, parent=None):
            self.selected_attack = attacks[0]

        def show(self):
            events.append("show")

        def raise_(self):
            events.append("raise")

        def activateWindow(self):
            events.append("activate")

        def exec(self):
            events.append("exec")
            while callbacks:
                callbacks.pop(0)()
            return 0

        def deleteLater(self):
            events.append("delete")

    evo_mod.QTimer = ProbeTimer
    evo_mod.QDialog = ProbeQDialog
    evo_mod.AttackDialog = ProbeAttackDialog
    return events


def test_evolve_pokemon_consumes_stone():
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    evo_mod.services.db = mock_db  # route the DB seam at the injected mock

    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Fire"] if key == "types" else {"hp": 50} if key == "baseStats" else {}
        )
        mock_db.get_pokemon.return_value = {
            "individual_id": "some-uuid",
            "id": 133,
            "name": "Eevee",
            "level": 20,
            "attacks": [],
            "iv": {},
            "ev": {},
            "xp": 100,
        }

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=133,
            prevo_name="eevee",
            evo_id=136,
            evo_name="flareon",
            main_pokemon=None,
            item_name="fire-stone",
        )

        handles["atomic"].assert_called_once()
        db, original, evolved, item = handles["atomic"].call_args.args
        assert db is mock_db
        assert original["id"] == 133
        assert evolved["id"] == 136
        assert original["attacks"] == []
        assert item == "fire-stone"
        mock_db.save_pokemon.assert_not_called()
        mock_db.update_item_quantity.assert_not_called()
        mock_db.mark_as_caught.assert_not_called()
        # An open PC must not keep its button to evolve it once more.
        sys.modules["Ankimon.singletons"].show_in_pc.assert_called_once_with(
            "some-uuid"
        )
    finally:
        patch.stopall()


@pytest.mark.parametrize(
    "failure", ["missing_item", "database_error", "profile_change"]
)
def test_failed_item_evolution_never_reports_success(failure):
    """A rejected transaction must not award badges or update the live UI."""
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    mock_db.db_path = "original.db"
    evo_mod.services.db = mock_db
    mock_db.get_pokemon.return_value = {
        "individual_id": "some-uuid",
        "id": 133,
        "name": "Eevee",
        "level": 20,
        "attacks": [],
        "iv": {},
        "ev": {},
        "xp": 100,
    }
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Fire"] if key == "types" else {"hp": 50} if key == "baseStats" else {}
        )
        if failure == "database_error":
            handles["atomic"].side_effect = RuntimeError("failed charge")
        elif failure == "profile_change":

            def change_profile(*args):
                mock_db.db_path = "new-profile.db"
                return []

            handles["moves"].side_effect = change_profile
        else:
            handles["atomic"].return_value = False
        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            "some-uuid", 133, "eevee", 136, "flareon", None, "fire-stone"
        )
        win.display_evo_complete.assert_not_called()
        handles["badge"].assert_not_called()
        handles["update_main"].assert_not_called()
        mock_db.save_pokemon.assert_not_called()
        mock_db.update_item_quantity.assert_not_called()
        if failure == "profile_change":
            handles["atomic"].assert_not_called()
    finally:
        patch.stopall()


@pytest.mark.parametrize(
    ("offered", "offered_name", "evolved", "evolved_name"),
    [
        (413, "wormadam-plant", 10004, "Wormadam-sandy"),
        (414, "mothim", 414, "Mothim"),
    ],
)
def test_a_burmy_that_changed_its_cloak_can_still_take_the_offer(
    offered, offered_name, evolved, evolved_name
):
    """The window can stay open while Burmy defeats more Pokémon."""
    evo_mod, pokedex_funcs = _load_evo_window()
    mock_db = MagicMock()
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Bug"] if key == "types" else {"hp": 40} if key == "baseStats" else {}
        )
        names = {412: "Burmy", 20001: "Sandy Burmy", evolved: "Evolved"}
        evo_mod.return_name_for_id = {10004: "wormadam-sandy"}.get
        pokedex_funcs.get_pretty_name_for_id = lambda sid: names[int(sid)]
        burmy = {
            "id": 20001,
            "name": "burmysandy",
            "nickname": "Sandy Burmy",
            "level": 20,
            "attacks": ["tackle"],
            "iv": {},
            "ev": {},
            "xp": 0,
        }
        mock_db.get_pokemon.return_value = burmy
        _make_evo_window(evo_mod).evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=412,
            prevo_name="burmy",
            evo_id=offered,
            evo_name=offered_name,
            main_pokemon=None,
        )
        assert (burmy["id"], burmy["name"]) == (evolved, evolved_name)
        assert burmy["nickname"] == "Evolved"
    finally:
        patch.stopall()


def test_evolve_pokemon_nickname_update():
    evo_mod, pokedex_funcs = _load_evo_window()
    mock_db = MagicMock()
    evo_mod.services.db = mock_db

    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Psychic"] if key == "types" else {"hp": 40} if key == "baseStats" else {}
        )

        def get_pretty_name_mock(sid):
            if int(sid) == 439:
                return "Mime Jr."
            if int(sid) == 122:
                return "Mr. Mime"
            return "Unknown"

        pokedex_funcs.get_pretty_name_for_id = get_pretty_name_mock

        win = _make_evo_window(evo_mod)

        # Case 1: default nickname (matches pretty/CSV prevo name) -> pretty evo.
        pokemon_data = {
            "id": 439,
            "name": "Mime Jr.",
            "nickname": "Mime Jr.",
            "level": 32,
            "attacks": ["Mimic"],
            "iv": {},
            "ev": {},
            "xp": 100,
        }
        mock_db.get_pokemon.return_value = pokemon_data
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=439,
            prevo_name="mime-jr",
            evo_id=122,
            evo_name="mr-mime",
            main_pokemon=None,
        )
        assert pokemon_data["nickname"] == "Mr. Mime"

        # Case 2: custom nickname preserved.
        pokemon_data_custom = {
            "id": 439,
            "name": "Mime Jr.",
            "nickname": "Sparky",
            "level": 32,
            "attacks": ["Mimic"],
            "iv": {},
            "ev": {},
            "xp": 100,
        }
        mock_db.get_pokemon.return_value = pokemon_data_custom
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=439,
            prevo_name="mime-jr",
            evo_id=122,
            evo_name="mr-mime",
            main_pokemon=None,
        )
        assert pokemon_data_custom["nickname"] == "Sparky"
    finally:
        patch.stopall()


def test_evolve_pokemon_regional_form_growth_rate_fallback():
    """A regional-form target (10xxx id) whose growth rate can't be resolved must
    still evolve, keeping the pre-evolution's growth rate instead of aborting.

    On the integration base ``get_growth_rate`` raises ``ValueError`` for the
    10xxx form ids that this unit surfaces (Cubone -> Alolan Marowak etc.), until
    F17's graceful-fallback version merges. ``evolve_pokemon`` must swallow that
    and complete the evolution (``save_pokemon`` still called), not bubble the
    error to the outer handler and leave the Pokémon unevolved.
    """
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    evo_mod.services.db = mock_db

    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Fire", "Ghost"]
            if key == "types"
            else {"hp": 60}
            if key == "baseStats"
            else {}
        )
        # Simulate the base's get_growth_rate raising on the 10xxx form id.
        handles["growth"].side_effect = ValueError(10115)

        pokemon_data = {
            "id": 104,
            "name": "Cubone",
            "nickname": "",
            "level": 28,
            "attacks": [],
            "iv": {},
            "ev": {},
            "xp": 100,
            "growth_rate": "medium",
        }
        mock_db.get_pokemon.return_value = pokemon_data

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=104,
            prevo_name="cubone",
            evo_id=10115,
            evo_name="marowak-alola",
            main_pokemon=None,
        )

        # Evolution completed (not aborted by the raised ValueError) ...
        mock_db.save_pokemon.assert_called_once()
        # ... and the pre-evolution's growth rate was preserved as the fallback.
        assert pokemon_data["growth_rate"] == "medium"
        assert int(pokemon_data["id"]) == 10115
    finally:
        patch.stopall()


@pytest.mark.parametrize("auto", [False, True])
def test_evolve_pokemon_move_dialog_order_or_auto_replacement(monkeypatch, auto):
    evo_mod, pokedex_funcs = _load_evo_window()
    monkeypatch.setattr(
        evo_mod.services, "settings", {"battle.auto_move_replacement": auto}
    )
    mock_db = MagicMock()
    mock_db.save_pokemon.return_value = True
    mock_db.get_pokemon.return_value = {
        "id": 133,
        "name": "Eevee",
        "nickname": "Eevee",
        "level": 20,
        "attacks": ["tackle", "growl", "bite", "swift"],
        "iv": {},
        "ev": {},
        "xp": 100,
    }
    evo_mod.services.db = mock_db
    events = _install_dialog_order_probe(evo_mod)

    told = []
    monkeypatch.setattr(
        evo_mod, "show_learned_moves", lambda *texts: told.extend(filter(None, texts))
    )
    handles = _apply_common_patches()
    try:
        handles["moves"].return_value = ["watergun"]
        handles["search"].side_effect = lambda name, key: {
            "types": ["Water"],
            "baseStats": {"hp": 130, "atk": 65, "spa": 110},
            "abilities": {"0": "run-away"},
        }[key]
        pokedex_funcs.get_pretty_name_for_id = lambda pokemon_id: (
            "Eevee" if int(pokemon_id) == 133 else "Vaporeon"
        )

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=133,
            prevo_name="eevee",
            evo_id=134,
            evo_name="vaporeon",
            main_pokemon=None,
        )

        assert events == (
            [] if auto else ["scheduled", "exec", "raise", "activate", "delete"]
        )
        saved = mock_db.save_pokemon.call_args.args[0]
        assert saved["id"] == 134
        assert saved["attacks"] == [
            "watergun" if auto else "tackle",
            "growl",
            "bite",
            "swift",
        ]
        # Nobody was asked, so the player has to be told what is gone.
        assert told == (
            ["Your Vaporeon forgot Tackle and learned Water Gun!"] if auto else []
        )
    finally:
        patch.stopall()


def _evolve_eevee(evo_mod, monkeypatch, *, auto=True, offers=("watergun",), **fields):
    """Evolve an Eevee that knows four moves and return the saved Vaporeon."""
    monkeypatch.setattr(
        evo_mod.services, "settings", {"battle.auto_move_replacement": auto}
    )
    monkeypatch.setattr(evo_mod, "show_learned_moves", MagicMock())
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "id": 133,
        "name": "Eevee",
        "nickname": "Bee",
        "level": 20,
        "attacks": ["tackle", "growl", "bite", "swift"],
        "iv": {},
        "ev": {},
        **fields,
    }
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["moves"].return_value = list(offers)
        handles["search"].side_effect = lambda name, key: {
            "types": ["Water"],
            "baseStats": {"hp": 130, "atk": 65, "spa": 110},
            "abilities": {"0": "water-absorb"},
        }.get(key)
        _make_evo_window(evo_mod).evolve_pokemon(
            "some-uuid", 133, "eevee", 134, "vaporeon", None
        )
        return mock_db.save_pokemon.call_args.args[0]
    finally:
        patch.stopall()


def test_an_automatic_evolution_keeps_locked_moves_and_can_be_taken_back(monkeypatch):
    evo_mod, _ = _load_evo_window()
    events = _install_dialog_order_probe(evo_mod)
    known = ["tackle", "growl", "bite", "swift"]
    earlier = {"before": ["leer"], "after": known}

    saved = _evolve_eevee(
        evo_mod, monkeypatch, locked_moves=["tackle"], last_auto_moves=earlier
    )
    assert "tackle" in saved["attacks"] and "watergun" in saved["attacks"]
    assert saved["locked_moves"] == ["tackle"]
    assert saved["last_auto_moves"] == {"before": known, "after": saved["attacks"]}
    from Ankimon.functions.move_locks import take_back

    assert take_back(saved) and saved["attacks"] == known

    # Four locks: nobody is asked, even if the choice would have failed.
    monkeypatch.setattr(
        "Ankimon.functions.trainer_functions.best_moves",
        MagicMock(side_effect=ValueError),
    )
    saved = _evolve_eevee(evo_mod, monkeypatch, locked_moves=sorted(known))
    assert saved["attacks"] == known and saved["locked_moves"] == sorted(known)
    assert "last_auto_moves" not in saved
    assert events == []


@pytest.mark.parametrize("auto", [False, True])
def test_a_move_given_up_in_the_evolution_dialog_loses_its_lock(monkeypatch, auto):
    evo_mod, _ = _load_evo_window()
    known = ["tackle", "growl", "bite", "swift"]
    _install_dialog_order_probe(evo_mod)
    # The dialog also opens if no automatic choice could be made.
    monkeypatch.setattr(
        "Ankimon.functions.trainer_functions.best_moves",
        MagicMock(side_effect=ValueError),
    )
    monkeypatch.setattr(evo_mod.AttackDialog, "exec", lambda self: 1)
    saved = _evolve_eevee(
        evo_mod,
        monkeypatch,
        auto=auto,
        locked_moves=["bite", "tackle"],
        last_auto_moves={"before": ["leer"], "after": known},
    )
    assert saved["attacks"] == ["watergun", "growl", "bite", "swift"]
    assert saved["locked_moves"] == ["bite"]
    assert "last_auto_moves" not in saved


def test_cancelling_an_evolution_drops_the_lock_of_a_move_given_up(monkeypatch):
    evo_mod, _ = _load_evo_window()
    _install_dialog_order_probe(evo_mod)
    monkeypatch.setattr(evo_mod.AttackDialog, "exec", lambda self: 1)
    monkeypatch.setattr(evo_mod.services, "settings", {})
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "id": 133,
        "name": "Eevee",
        "level": 20,
        "attacks": ["tackle", "growl", "bite", "swift"],
        "locked_moves": ["bite", "tackle"],
    }
    evo_mod.services.db = mock_db
    monkeypatch.setattr(
        evo_mod, "get_levelup_move_for_pokemon", lambda *_: ["quick-attack"]
    )
    window = _make_evo_window(evo_mod)
    window.main_pokemon = None
    window.cancel_evolution("some-uuid", "eevee")
    saved = mock_db.save_pokemon.call_args.args[0]
    assert saved["attacks"] == ["quick-attack", "growl", "bite", "swift"]
    assert saved["locked_moves"] == ["bite"]
    # An open PC says now that the player stopped it.
    sys.modules["Ankimon.singletons"].notify_stats_changed.assert_called_once_with()


def test_an_item_is_kept_when_it_gives_another_form_by_now():
    """The active region can change while the window asks about an Alolan Raichu."""
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    # A new record each time: an evolution changes the one that it gets.
    mock_db.get_pokemon.side_effect = lambda _: {
        "individual_id": "pikachu",
        "id": 25,
        "name": "Pikachu",
        "level": 20,
        "gender": "F",
        "attacks": [],
        "iv": {},
        "ev": {},
    }
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: {
            "types": ["Electric"],
            "baseStats": {"hp": 60},
            "abilities": {},
        }.get(key)
        handles["gives"].side_effect = None
        for gives, charged in ((26, False), (None, False), (10100, True)):
            handles["gives"].return_value = gives
            win = _make_evo_window(evo_mod)
            win.evolve_pokemon(
                "pikachu", 25, "pikachu", 10100, "raichualola", None, "thunder-stone"
            )
            assert handles["atomic"].called is charged, gives
            told = [call.args[1] for call in win.logger.log_and_showinfo.mock_calls]
            assert charged or "Nothing was used" in told[0], told
        assert handles["gives"].call_args.args[0] == 25
        assert handles["gives"].call_args.args[2] == "F"
    finally:
        patch.stopall()


@pytest.mark.parametrize("item, rejected", [(None, True), ("dawn-stone", False)])
def test_a_no_to_an_item_keeps_the_other_evolutions(monkeypatch, item, rejected):
    """A Kirlia that didn't become a Gallade is still asked about Gardevoir at level 30."""
    evo_mod, _ = _load_evo_window()
    monkeypatch.setattr(evo_mod.services, "settings", {})
    monkeypatch.setattr(evo_mod, "get_levelup_move_for_pokemon", lambda *_: ["wish"])
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "id": 281,
        "name": "Kirlia",
        "level": 25,
        "attacks": ["confusion"],
    }
    evo_mod.services.db = mock_db
    window = _make_evo_window(evo_mod)
    window.main_pokemon = None
    window.close = MagicMock()
    window.cancel_evolution("some-uuid", "kirlia", item)
    # Nor does it learn a move from its level.
    assert mock_db.save_pokemon.called is rejected
    if rejected:
        assert mock_db.save_pokemon.call_args.args[0]["evolution_rejected"] is True
    window.close.assert_called_once_with()


@pytest.mark.parametrize("auto", [False, True])
def test_a_pokemon_with_unreadable_moves_can_still_evolve(monkeypatch, auto):
    evo_mod, _ = _load_evo_window()
    monkeypatch.setattr(
        evo_mod.services, "settings", {"battle.auto_move_replacement": auto}
    )
    mock_db = MagicMock()
    mock_db.save_pokemon.return_value = True
    mock_db.get_pokemon.return_value = {
        "id": 133,
        "name": "Eevee",
        "level": 20,
        "ability": "run-away",
        "nickname": "Eevee",
        "attacks": None,
        "iv": {"hp": 1},
        "ev": {"hp": 0},
        "shiny": False,
    }
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["moves"].return_value = ["watergun"]
        handles["search"].side_effect = lambda name, key: {
            "types": ["Water"],
            "baseStats": {"hp": 130},
            "abilities": {"0": "water-absorb"},
        }[key]
        win = _make_evo_window(evo_mod)
        win.evolve_pokemon("some-uuid", 133, "eevee", 134, "vaporeon", None)
        saved = mock_db.save_pokemon.call_args.args[0]
        assert (saved["id"], saved["attacks"]) == (134, None)
    finally:
        patch.stopall()


@pytest.mark.parametrize("auto", [False, True])
def test_cancel_evolution_move_dialog_order_or_auto_replacement(monkeypatch, auto):
    evo_mod, _ = _load_evo_window()
    monkeypatch.setattr(
        evo_mod.services, "settings", {"battle.auto_move_replacement": auto}
    )
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "id": 133,
        "name": "Eevee",
        "type": ["Normal"],
        "level": 20,
        "attacks": ["tackle", "growl", "bite", "swift"],
    }
    evo_mod.services.db = mock_db
    events = _install_dialog_order_probe(evo_mod)

    with patch(
        "Ankimon.pyobj.evolution_window.get_levelup_move_for_pokemon",
        return_value=["quick-attack"],
    ):
        win = _make_evo_window(evo_mod)
        win.main_pokemon = None
        win.cancel_evolution("some-uuid", "eevee")

    assert events == (
        [] if auto else ["scheduled", "exec", "raise", "activate", "delete"]
    )
    saved = mock_db.save_pokemon.call_args.args[0]
    assert saved["evolution_rejected"] is True
    # The level-up already chose. Choosing again would undo a later change by hand.
    assert saved["attacks"] == ["tackle", "growl", "bite", "swift"]


def test_moves_gained_on_evolution_unions_levelup_and_evolution_moves():
    """Evolving grants this level's level-up moves plus the species' "9L0"
    on-evolution moves, deduped and level-up first."""
    evo_mod, _ = _load_evo_window()

    p = "Ankimon.pyobj.evolution_window."
    with (
        patch(p + "get_levelup_move_for_pokemon", return_value=["tackle", "vinewhip"]),
        patch(
            p + "get_evolution_moves_for_pokemon",
            return_value=["petalblizzard", "tackle"],
        ),
    ):
        assert evo_mod._moves_gained_on_evolution("venusaur", 32) == [
            "tackle",
            "vinewhip",
            "petalblizzard",
        ]


def test_evolve_pokemon_persists_evolution_only_move():
    """A "9L0" move granted on evolution must land in the saved attack list."""
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    evo_mod.services.db = mock_db

    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Grass"] if key == "types" else {"hp": 80} if key == "baseStats" else {}
        )
        handles["moves"].return_value = ["petalblizzard"]
        mock_db.get_pokemon.return_value = {
            "id": 2,
            "name": "Ivysaur",
            "level": 32,
            "attacks": ["tackle"],
            "iv": {},
            "ev": {},
            "xp": 100,
        }

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=2,
            prevo_name="ivysaur",
            evo_id=3,
            evo_name="venusaur",
            main_pokemon=None,
        )

        handles["moves"].assert_called_once_with("venusaur", 32)
        saved = mock_db.save_pokemon.call_args[0][0]
        assert saved["attacks"] == ["tackle", "petalblizzard"]
        assert saved["battle_status"] == "fighting"
    finally:
        patch.stopall()


def test_successful_stantler_evolution_removes_move_use_condition():
    evo_mod, pokedex_funcs = _load_evo_window()
    mock_db = MagicMock()
    mock_db.save_pokemon.return_value = True
    mock_db.get_pokemon.return_value = {
        "individual_id": "stantler-uuid",
        "id": 234,
        "name": "Stantler",
        "nickname": "Stantler",
        "level": 21,
        "attacks": ["psyshieldbash"],
        "evo_condition": 20,
        "iv": {},
        "ev": {},
        "xp": 0,
    }
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Normal"]
            if key == "types"
            else {"hp": 105}
            if key == "baseStats"
            else {"0": "Intimidate"}
        )
        pokedex_funcs.get_pretty_name_for_id = lambda pokemon_id: (
            "Stantler" if int(pokemon_id) == 234 else "Wyrdeer"
        )

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="stantler-uuid",
            prevo_id=234,
            prevo_name="stantler",
            evo_id=899,
            evo_name="wyrdeer",
            main_pokemon=None,
        )

        saved = mock_db.save_pokemon.call_args.args[0]
        assert saved["id"] == 899
        assert "evo_condition" not in saved
    finally:
        patch.stopall()


def test_declining_stantler_evolution_keeps_move_use_condition():
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "individual_id": "stantler-uuid",
        "id": 234,
        "name": "Stantler",
        "level": 21,
        "attacks": ["psyshieldbash"],
        "evo_condition": 20,
    }
    evo_mod.services.db = mock_db

    with patch(
        "Ankimon.pyobj.evolution_window.get_levelup_move_for_pokemon",
        return_value=[],
    ):
        win = _make_evo_window(evo_mod)
        win.main_pokemon = None
        win.cancel_evolution("stantler-uuid", "stantler")

    saved = mock_db.save_pokemon.call_args.args[0]
    assert saved["evo_condition"] == 20
    assert saved["evolution_rejected"] is True


def test_cancel_evolution_grants_levelup_moves_but_not_evolution_moves():
    """Declining keeps the Pokemon as its pre-evolution, so it may still learn
    this level's ordinary move, but never the evolution-only "9L0" move."""
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "id": 2,
        "name": "Ivysaur",
        "level": 32,
        "attacks": ["tackle"],
    }
    evo_mod.services.db = mock_db

    p = "Ankimon.pyobj.evolution_window."
    with (
        patch(p + "get_levelup_move_for_pokemon", return_value=["sleeppowder"]),
        patch(
            p + "get_evolution_moves_for_pokemon", return_value=["petalblizzard"]
        ) as evo_moves,
    ):
        win = _make_evo_window(evo_mod)
        win.main_pokemon = None
        win.cancel_evolution("some-uuid", "ivysaur")

    evo_moves.assert_not_called()
    saved = mock_db.save_pokemon.call_args[0][0]
    assert saved["attacks"] == ["tackle", "sleeppowder"]
    assert saved["evolution_rejected"] is True


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("Item evolution requires its own transaction"),
        RuntimeError("The Pokémon changed during item evolution"),
        Exception("database is locked"),
    ],
)
def test_a_raising_commit_shows_the_retry_message_not_a_traceback(error):
    """Every raising exit of save_item_evolution has already rolled back.

    That makes it a retryable condition, so the player should get the same
    actionable warning the return-False paths produce — not the crash-report
    dialog show_warning_with_traceback builds.
    """
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    mock_db.db_path = "original.db"
    evo_mod.services.db = mock_db
    mock_db.get_pokemon.return_value = {
        "individual_id": "some-uuid",
        "id": 133,
        "name": "Eevee",
        "level": 20,
        "attacks": [],
        "iv": {},
        "ev": {},
        "xp": 100,
    }
    handles = _apply_common_patches()
    traceback_dialog = patch(
        "Ankimon.pyobj.evolution_window.show_warning_with_traceback"
    ).start()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Fire"] if key == "types" else {"hp": 50} if key == "baseStats" else {}
        )
        handles["atomic"].side_effect = error
        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            "some-uuid", 133, "eevee", 136, "flareon", None, "fire-stone"
        )

        traceback_dialog.assert_not_called()
        warnings = [
            call.args
            for call in win.logger.log_and_showinfo.call_args_list
            if call.args and call.args[0] == "warning"
        ]
        assert warnings, "the player was told nothing"
        assert "please try again" in warnings[-1][1].lower()
        # And the failure detail is still recorded for a bug report.
        assert any(
            call.args and call.args[0] == "error"
            for call in win.logger.log.call_args_list
        )
        win.display_evo_complete.assert_not_called()
        handles["badge"].assert_not_called()
        mock_db.save_pokemon.assert_not_called()
        mock_db.update_item_quantity.assert_not_called()
    finally:
        patch.stopall()


@pytest.mark.parametrize(
    "phase",
    [
        "confirmation",
        "move_dialog",
        "accepted_move_dialog",
        "same_day",
        "same_day_accepted_move",
    ],
)
def test_item_evolution_rechecks_time_after_move_dialogs(phase):
    evo_mod, pokedex_funcs = _load_evo_window()
    mock_db = MagicMock()
    mock_db.get_pokemon.return_value = {
        "individual_id": "happiny",
        "id": 440,
        "name": "Happiny",
        "level": 30,
        "attacks": ["pound", "charm", "copycat", "sweetkiss"],
        "iv": {},
        "ev": {},
    }
    handles = _apply_common_patches()
    try:
        patch.object(evo_mod.services, "db", mock_db).start()
        handles["search"].side_effect = lambda name, key: {
            "types": ["Normal"],
            "baseStats": {"hp": 250},
            "abilities": {},
            "evoCondition": "during the day",
        }.get(key)
        clock = patch.object(
            pokedex_funcs, "get_time_of_day", return_value="day"
        ).start()
        assert pokedex_funcs.evolution_time_allows({"evoCondition": "during the day"})
        if phase == "confirmation":
            clock.return_value = "night"
        elif phase in ("move_dialog", "accepted_move_dialog", "same_day_accepted_move"):
            handles["moves"].return_value = ["softboiled"]

            dialog_events = _install_dialog_order_probe(evo_mod)
            original_exec = evo_mod.AttackDialog.exec

            def finish_move_dialog(dialog):
                if phase != "same_day_accepted_move":
                    clock.return_value = "night"
                result = original_exec(dialog)
                if phase in ("accepted_move_dialog", "same_day_accepted_move"):
                    return evo_mod.QDialog.DialogCode.Accepted
                return result

            patch.object(evo_mod.AttackDialog, "exec", finish_move_dialog).start()
        win = _make_evo_window(evo_mod)
        win.translator.translate.side_effect = lambda key, **kwargs: key
        win.evolve_pokemon(
            "happiny", 440, "happiny", 113, "chansey", None, "oval-stone"
        )

        evo_mod.show_warning_with_traceback.assert_not_called()
        messages = [call.args[1] for call in win.logger.log_and_showinfo.call_args_list]
        if phase in ("same_day", "same_day_accepted_move"):
            handles["atomic"].assert_called_once()
            win.display_evo_complete.assert_called_once()
            if phase == "same_day_accepted_move":
                assert handles["atomic"].call_args.args[2]["attacks"][0] == "softboiled"
                assert "replaced_attack" in messages
        else:
            if phase in ("move_dialog", "accepted_move_dialog"):
                assert "exec" in dialog_events
            handles["atomic"].assert_not_called()
            mock_db.save_pokemon.assert_not_called()
            mock_db.mark_as_caught.assert_not_called()
            mock_db.update_item_quantity.assert_not_called()
            handles["badge"].assert_not_called()
            handles["update_main"].assert_not_called()
            win.display_evo_complete.assert_not_called()
            assert "replaced_attack" not in messages
            assert any(
                "day" in str(call.args[1]) and "Nothing was used" in str(call.args[1])
                for call in win.logger.log_and_showinfo.call_args_list
            )
    finally:
        patch.stopall()


def test_evolve_pokemon_tells_calculate_hp_the_evolved_species():
    """Nincada evolves into Shedinja here, so the HP formula must be told.

    ``calculate_hp`` only enforces Shedinja's 1 max HP when it is given the
    species; without it a fresh Shedinja was saved with the formula's HP
    (#1109).
    """
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    evo_mod.services.db = mock_db

    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Bug", "Ghost"]
            if key == "types"
            else {"hp": 1, "atk": 90, "def": 45, "spa": 30, "spd": 30, "spe": 40}
            if key == "baseStats"
            else {}
        )
        handles["hp"].return_value = 1
        mock_db.get_pokemon.return_value = {
            "individual_id": "some-uuid",
            "id": 290,
            "name": "Nincada",
            "level": 20,
            "attacks": [],
            "iv": {"hp": 31},
            "ev": {"hp": 252},
            "xp": 100,
        }

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=290,
            prevo_name="nincada",
            evo_id=292,
            evo_name="shedinja",
            main_pokemon=None,
        )

        handles["hp"].assert_called_once_with(
            1, 20, {"hp": 252}, {"hp": 31}, pokemon_id=292, pokemon_name="shedinja"
        )
        saved = mock_db.save_pokemon.call_args.args[0]
        assert saved["id"] == 292
        assert saved["current_hp"] == 1
    finally:
        patch.stopall()


@pytest.mark.parametrize("item_name", [None, "fire-stone"])
def test_evolution_fully_heals_to_the_new_max_hp(item_name):
    """Evolving restores current HP to the evolved form's max HP (#975),
    and cures its status.

    Covers both the level-up save path and the atomic item-evolution path,
    and checks the legacy duplicate ``hp`` field is not written back.
    """
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    mock_db.db_path = "original.db"
    evo_mod.services.db = mock_db

    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: (
            ["Fire"] if key == "types" else {"hp": 65} if key == "baseStats" else {}
        )
        handles["hp"].return_value = 100
        mock_db.get_pokemon.return_value = {
            "individual_id": "some-uuid",
            "id": 133,
            "name": "Eevee",
            "level": 20,
            "attacks": [],
            "iv": {},
            "ev": {},
            "xp": 100,
            "hp": 7,
            "current_hp": 7,
            "battle_status": "fainted",
        }

        win = _make_evo_window(evo_mod)
        win.evolve_pokemon(
            individual_id="some-uuid",
            prevo_id=133,
            prevo_name="eevee",
            evo_id=136,
            evo_name="flareon",
            main_pokemon=None,
            item_name=item_name,
        )

        if item_name:
            evolved = handles["atomic"].call_args.args[2]
        else:
            evolved = mock_db.save_pokemon.call_args.args[0]
        assert evolved["id"] == 136
        assert evolved["current_hp"] == 100
        assert "hp" not in evolved
        assert evolved["battle_status"] == "fighting"
        # A benched Pokémon's lasting status is cured too, or switching it
        # back in would restore it (PR #1150 review).
        sys.modules["Ankimon.pyobj.pokemon_obj"].cure_status.assert_called_with(
            "some-uuid", None
        )
    finally:
        patch.stopall()


def test_ask_pokemon_evo_layout_bounds_and_centers_both_sprites():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win.settings_obj = None
    win.main_pokemon = MagicMock()
    win._display_request = None

    bckg_pixmap = MagicMock()
    bckg_pixmap.size.return_value = MagicMock()
    merged_pixmap = MagicMock()
    merged_pixmap.copy.return_value = MagicMock()
    label = MagicMock()

    calls = []
    win._add_evolution_sprite = lambda *args, **kwargs: calls.append((args, kwargs))

    with (
        patch.object(
            evo_mod, "return_name_for_id", side_effect=["cheepcheep", "cheepchomp"]
        ),
        patch.object(evo_mod, "QPixmap", side_effect=[bckg_pixmap, merged_pixmap]),
        patch.object(evo_mod, "QPainter", return_value=MagicMock()),
        patch.object(evo_mod, "QLabel", return_value=label),
        patch.object(evo_mod, "QPushButton", return_value=MagicMock()),
        patch.object(evo_mod, "qconnect"),
    ):
        win._ask_pokemon_evo_layout(
            "ind-1",
            20014,
            20015,
            sprites=[(b"prevo", False), (b"evo", False)],
        )

    assert len(calls) == 2
    (_lbl0, _s0, x0, y0, w0, h0), kw0 = calls[0]
    (_lbl1, _s1, x1, y1, w1, h1), kw1 = calls[1]

    # Top sprite stays strictly inside the top blue band (y=66..166, above Evolution logo at 167)
    assert y0 >= 66 and y0 + h0 <= 167
    # Bottom sprite stays strictly inside the bottom blue band (y=288..391, below logo at 285..287)
    assert y1 >= 288 and y1 + h1 <= 391
    # Both boxes share the same dimensions and centered horizontal position on the 594px canvas
    assert (w0, h0) == (w1, h1) == (100, 100)
    assert x0 == x1 == 247
    assert kw0.get("upscale") is True and kw0.get("center") is True
    assert kw1.get("upscale") is True and kw1.get("center") is True


@pytest.mark.parametrize(
    "src_size,expected_draw",
    [
        ((96, 96), (247, 288, 100, 100)),  # small PNG upscales to fill box
        ((1024, 1024), (247, 288, 100, 100)),  # oversized PNG downscales to box
        ((160, 80), (247, 313, 100, 50)),  # wide sprite centers vertically
        ((60, 120), (272, 288, 50, 100)),  # tall sprite centers horizontally
    ],
)
def test_add_evolution_sprite_upscales_and_centers_static_and_animated(
    src_size, expected_draw
):
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._evolution_base_pixmap = MagicMock()
    win._evolution_instruction = None
    parent = MagicMock()
    ex_x, ex_y, ex_w, ex_h = expected_draw

    # Static path
    sprite_pixmap = MagicMock()
    sprite_pixmap.loadFromData.return_value = True
    sprite_pixmap.width.return_value = src_size[0]
    sprite_pixmap.height.return_value = src_size[1]
    scaled_pixmap = MagicMock()
    sprite_pixmap.scaled.return_value = scaled_pixmap
    painter = MagicMock()

    with (
        patch.object(evo_mod, "QPixmap", return_value=sprite_pixmap),
        patch.object(evo_mod, "QPainter", return_value=painter),
    ):
        win._add_evolution_sprite(
            parent, (b"png", False), 247, 288, 100, 100, upscale=True, center=True
        )

    sprite_pixmap.scaled.assert_called_once_with(ex_w, ex_h)
    painter.drawPixmap.assert_called_once_with(ex_x, ex_y, scaled_pixmap)

    # Animated GIF path
    win._evolution_movies = []
    frame = MagicMock()
    frame.isNull.return_value = False
    frame.width.return_value = src_size[0]
    frame.height.return_value = src_size[1]
    movie = MagicMock()
    buffer = MagicMock()
    buffer.open.return_value = True
    qsize_calls = []

    with (
        patch.object(evo_mod, "QBuffer", return_value=buffer),
        patch.object(evo_mod, "QMovie", return_value=movie),
        patch.object(evo_mod.QImage, "fromData", return_value=frame, create=True),
        patch.object(
            evo_mod,
            "QSize",
            side_effect=lambda w, h: qsize_calls.append((w, h)) or (w, h),
        ),
        patch.object(win, "_refresh_evolution_canvas"),
    ):
        win._add_evolution_sprite(
            parent, (b"gif", True), 247, 288, 100, 100, upscale=True, center=True
        )

    assert qsize_calls == [(ex_w, ex_h)]
    assert win._evolution_movies == [(buffer, movie, ex_x, ex_y)]


def test_add_evolution_sprite_ignores_zero_dimension_pixmap():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._evolution_base_pixmap = MagicMock()
    win._evolution_instruction = None
    parent = MagicMock()
    sprite_pixmap = MagicMock()
    sprite_pixmap.loadFromData.return_value = True
    sprite_pixmap.width.return_value = 0
    sprite_pixmap.height.return_value = 96

    with (
        patch.object(evo_mod, "QPixmap", return_value=sprite_pixmap),
        patch.object(evo_mod, "QPainter") as painter_cls,
    ):
        win._add_evolution_sprite(
            parent, (b"bad", False), 247, 288, 100, 100, upscale=True, center=True
        )

    painter_cls.assert_not_called()


@pytest.mark.parametrize(
    "is_null,width,height",
    [
        (True, 100, 100),
        (False, 0, 96),
    ],
)
def test_add_evolution_sprite_cleans_up_buffer_and_movie_on_invalid_animated_frame(
    is_null, width, height
):
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._evolution_base_pixmap = MagicMock()
    win._evolution_instruction = None
    win._evolution_movies = []
    parent = MagicMock()

    buffer = MagicMock()
    buffer.open.return_value = True
    movie = MagicMock()
    frame = MagicMock()
    frame.isNull.return_value = is_null
    frame.width.return_value = width
    frame.height.return_value = height

    sprite_pixmap = MagicMock()
    sprite_pixmap.loadFromData.return_value = False

    with (
        patch.object(evo_mod, "QBuffer", return_value=buffer),
        patch.object(evo_mod, "QMovie", return_value=movie),
        patch.object(evo_mod.QImage, "fromData", return_value=frame, create=True),
        patch.object(evo_mod, "QPixmap", return_value=sprite_pixmap),
    ):
        win._add_evolution_sprite(
            parent, (b"bad-gif", True), 247, 288, 100, 100, upscale=True, center=True
        )

    assert movie.setDevice.call_args_list[-1].args == (None,)
    buffer.close.assert_called_once_with()
    movie.deleteLater.assert_called_once_with()
    buffer.deleteLater.assert_called_once_with()
    assert win._evolution_movies == []


def test_fit_evolution_sprite_box_preserves_uncentered_and_downscale_only_modes():
    evo_mod, _ = _load_evo_window()
    fit = evo_mod.EvoWindow._fit_evolution_sprite_box

    # Default upscale=False, center=False keeps smaller sprites unscaled at top-left (x, y)
    assert fit(96, 96, 125, 10, 250, 250) == (125, 10, 96, 96)
    # upscale=True, center=False matches _display_evo_complete_layout's top-left fill
    assert fit(96, 96, 125, 10, 250, 250, upscale=True, center=False) == (
        125,
        10,
        250,
        250,
    )
    # Non-positive target box dimensions return None
    assert fit(96, 96, 0, 0, 0, 100) is None
    assert fit(96, 96, 0, 0, 100, -5) is None


def test_display_evo_complete_layout_keeps_upscale_without_centering():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win.settings_obj = {"misc.language": 9}

    bckg_pixmap = MagicMock()
    bckg_pixmap.size.return_value = MagicMock()
    merged_pixmap = MagicMock()
    merged_pixmap.copy.return_value = MagicMock()
    calls = []
    win._add_evolution_sprite = lambda *args, **kwargs: calls.append((args, kwargs))

    with (
        patch.object(evo_mod, "return_name_for_id", side_effect=["eevee", "flareon"]),
        patch.object(evo_mod, "load_custom_font", return_value=MagicMock()),
        patch.object(evo_mod, "QPixmap", side_effect=[bckg_pixmap, merged_pixmap]),
        patch.object(evo_mod, "QPainter", return_value=MagicMock()),
        patch.object(evo_mod, "QLabel", return_value=MagicMock()),
    ):
        win._display_evo_complete_layout(133, 136, b"evo")

    assert len(calls) == 1
    (_lbl, _spr, x, y, w, h), kw = calls[0]
    assert (x, y, w, h) == (125, 10, 250, 250)
    assert kw == {"upscale": True}


@pytest.mark.parametrize(
    "team_size, released", [(0, 0), (1, 1), (5, 0), (6, 0), (6, 1)]
)
@pytest.mark.parametrize("auto", [False, True])
def test_evolving_nincada_leaves_a_shedinja_on_a_free_team_slot(
    monkeypatch, team_size, released, auto
):
    evo_mod, _ = _load_evo_window()
    monkeypatch.setattr(
        evo_mod.services, "settings", {"battle.auto_move_replacement": auto}
    )
    monkeypatch.setattr(evo_mod, "show_learned_moves", MagicMock())
    mock_db = MagicMock()
    # The save keeps the place of a Pokémon that was released or traded away.
    saved = [{"individual_id": str(slot)} for slot in range(team_size)]
    team = saved[released:]
    gone = {member["individual_id"] for member in saved[:released]}
    mock_db.get_team.return_value = saved
    mock_db.get_main_pokemon.return_value = {"individual_id": "active"}
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: {
            "types": ["Bug", "Ghost"],
            "baseStats": {"hp": 1},
            "abilities": {"0": "Wonder Guard"},
        }.get(key)
        handles["moves"].return_value = ["screech"]
        nincada = {
            "individual_id": "nincada-uuid",
            "id": 290,
            "name": "Nincada",
            "nickname": "Buzz",
            "level": 20,
            "shiny": True,
            "attacks": ["scratch"],
            "iv": {"hp": 7},
            "ev": {},
            "friendship": 90,
            "held_item": "leftovers",
            "locked_moves": ["scratch"],
            "last_auto_moves": {"before": ["leer"], "after": ["scratch"]},
            "gift_id": "one",
            "gift_from": "Oura",
        }
        mock_db.get_pokemon.side_effect = lambda key: None if key in gone else nincada

        window = _make_evo_window(evo_mod)
        with patch.object(evo_mod, "search_pokedex_by_id", return_value="shedinja"):
            window.evolve_pokemon("nincada-uuid", 290, "nincada", 291, "ninjask", None)

        shown = [call.args[1] for call in window.logger.log_and_showinfo.call_args_list]
        assert any("no free place" in text for text in shown) == (len(team) == 6)
        if len(team) == 6:
            mock_db.save_pokemon.assert_called_once()  # only the Ninjask
            mock_db.save_team.assert_not_called()
            return
        ninjask, shedinja = (c.args[0] for c in mock_db.save_pokemon.call_args_list)
        assert (ninjask["id"], ninjask["individual_id"]) == (291, "nincada-uuid")
        assert ninjask["attacks"] == ["scratch", "screech"]
        assert ninjask["held_item"] == "leftovers"
        assert shedinja["id"] == 292
        assert shedinja["individual_id"] not in ("", "nincada-uuid")
        assert (ninjask["gift_id"], ninjask["gift_from"]) == ("one", "Oura")
        assert not {"gift_id", "gift_from"} & shedinja.keys()
        assert shedinja["attacks"] == ["scratch"]
        # Only Ninjask changed its moves, so only it can take them back.
        assert "last_auto_moves" not in shedinja
        assert ("last_auto_moves" in ninjask) == auto
        assert ninjask["locked_moves"] == shedinja["locked_moves"] == ["scratch"]
        assert (shedinja["shiny"], shedinja["iv"]) == (True, {"hp": 7})
        assert (shedinja["ability"], shedinja["current_hp"]) == ("Wonder Guard", 1)
        assert (shedinja["held_item"], shedinja["friendship"]) == (None, 0)
        # Shedinja alone would fight every mobile battle in place of the active one.
        mock_db.save_team.assert_called_once_with(
            [
                *(team or [{"individual_id": "active"}]),
                {"individual_id": shedinja["individual_id"]},
            ]
        )
    finally:
        patch.stopall()


def test_shedinja_cannot_take_back_what_nincada_learned_earlier(monkeypatch):
    evo_mod, _ = _load_evo_window()
    monkeypatch.setattr(evo_mod.services, "trainer_card", None)
    monkeypatch.setattr(evo_mod, "search_pokedex_by_id", lambda _: "shedinja")
    db = MagicMock()
    db.get_team.return_value = []
    ninjask = {
        "id": 291,
        "attacks": ["scratch", "dig"],
        "locked_moves": ["dig"],
        "last_auto_moves": {"before": ["scratch"], "after": ["scratch", "dig"]},
    }
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: {"abilities": {"0": "x"}}.get(
            key
        )
        _make_evo_window(evo_mod)._leave_shedinja(db, ninjask, ["scratch", "dig"])
    finally:
        patch.stopall()
    shedinja = db.save_pokemon.call_args.args[0]
    assert (shedinja["attacks"], shedinja["locked_moves"]) == (
        ["scratch", "dig"],
        ["dig"],
    )
    assert "last_auto_moves" not in shedinja and "last_auto_moves" in ninjask


@pytest.mark.parametrize("trainer_level", [49, 50])
def test_the_shedinja_of_a_locked_gift_is_locked_too(monkeypatch, trainer_level):
    """It is as strong as the Nincada, so it would be a way around the lock (#1435)."""
    evo_mod, _ = _load_evo_window()
    monkeypatch.setattr(evo_mod.services, "trainer_card", None)
    monkeypatch.setattr(evo_mod, "search_pokedex_by_id", lambda _: "shedinja")
    db = MagicMock()
    db.get_team.return_value = []
    db.get_config_value.return_value = trainer_level
    window = _make_evo_window(evo_mod)
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: {"abilities": {"0": "x"}}.get(key)
        window._leave_shedinja(db, {"id": 291, "gift_id": "one", "unlock_level": 50}, [])
    finally:
        patch.stopall()
    shedinja = db.save_pokemon.call_args.args[0]
    assert shedinja["unlock_level"] == 50 and "gift_id" not in shedinja
    said = window.logger.log_and_showinfo.call_args.args[1]
    if trainer_level < 50:
        db.save_team.assert_not_called()
        why = "Locked until your trainer level is 50. You are at 49."
        assert said == f"A Shedinja appeared in your PC too! {why}"
    else:
        db.save_team.assert_called_once()
        assert said == "A Shedinja appeared on your team too!"


@pytest.mark.parametrize(
    "refused, message", [("team", "from your PC"), ("pokemon", "could not be saved")]
)
def test_the_player_is_told_when_shedinja_cannot_be_added(refused, message):
    evo_mod, _ = _load_evo_window()
    mock_db = MagicMock()
    mock_db.get_team.return_value = []
    busy = Exception("database is locked")
    if refused == "team":
        mock_db.save_team.side_effect = busy
    else:
        mock_db.save_pokemon.side_effect = [True, busy]  # Ninjask is saved
    evo_mod.services.db = mock_db
    handles = _apply_common_patches()
    try:
        handles["search"].side_effect = lambda name, key: {
            "types": ["Bug", "Ghost"],
            "baseStats": {"hp": 1},
            "abilities": {"0": "Wonder Guard"},
        }.get(key)
        mock_db.get_pokemon.return_value = {
            "individual_id": "nincada-uuid",
            "id": 290,
            "name": "Nincada",
            "level": 20,
            "attacks": ["scratch"],
            "iv": {},
            "ev": {},
        }
        window = _make_evo_window(evo_mod)
        with patch.object(evo_mod, "search_pokedex_by_id", return_value="shedinja"):
            window.evolve_pokemon("nincada-uuid", 290, "nincada", 291, "ninjask", None)
        shown = [call.args[1] for call in window.logger.log_and_showinfo.call_args_list]
        assert any(message in text for text in shown), shown
        assert not any("on your team too" in text for text in shown)
        assert mock_db.save_pokemon.call_args_list[0].args[0]["id"] == 291
    finally:
        patch.stopall()


class _SyncQueryOp:
    """Minimal QueryOp stand-in running op off-thread contract synchronously."""

    def __init__(self, parent=None, op=None, success=None):
        self.parent = parent
        self._op = op
        self._success = success
        self._failure = None
        self.without_collection_called = False

    def failure(self, fn):
        self._failure = fn
        return self

    def without_collection(self):
        self.without_collection_called = True
        return self

    def run_in_background(self):
        try:
            result = self._op(None)
        except Exception as exc:
            if self._failure is not None:
                self._failure(exc)
            return
        if self._success is not None:
            self._success(result)


class _HeldQueryOp(_SyncQueryOp):
    """QueryOp stand-in that defers execution until finish() is called."""

    started = []

    def run_in_background(self):
        type(self).started.append(self)

    def finish(self):
        super().run_in_background()


def test_ask_pokemon_evo_serializes_offers_until_dismissed():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    mock_db = MagicMock()
    mock_db.db_path = "save.db"
    records = {
        "active": {
            "individual_id": "active",
            "id": 1,
            "everstone": False,
            "evolution_rejected": False,
        },
        "recipient": {
            "individual_id": "recipient",
            "id": 4,
            "everstone": False,
            "evolution_rejected": False,
        },
    }
    mock_db.get_pokemon.side_effect = lambda iid: records.get(iid)
    evo_mod.services.db = mock_db
    evo_mod.mw.col = object()

    opened = []

    def fake_start_display(load, render, width, height):
        win._display_request = (mock_db, mock_db.db_path, evo_mod.mw.col)
        opened.append(win._current_offer)

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _SyncQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        win.queue_pokemon_evo("active", 1, 2)
        win.queue_pokemon_evo("recipient", 4, 5)
        win.queue_pokemon_evo("recipient", 4, 5)

        assert opened == [("active", "1", "2", None)]
        assert len(win._pending_evolutions) == 1

        win.closeEvent(MagicMock())
        assert win._display_request is None
        single_shot.assert_called_once_with(0, win._show_next_evolution)

        single_shot.call_args.args[1]()
        assert opened == [
            ("active", "1", "2", None),
            ("recipient", "4", "5", None),
        ]
        assert win._pending_evolutions == []


def test_queued_evolution_skips_stale_offers_and_survives_celebration():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    mock_db = MagicMock()
    mock_db.db_path = "save.db"
    other_db = MagicMock()
    other_db.db_path = "other.db"
    records = {
        "active": {
            "individual_id": "active",
            "id": 1,
            "everstone": False,
            "evolution_rejected": False,
        },
        "stale-everstone": {
            "individual_id": "stale-everstone",
            "id": 10,
            "everstone": True,
            "evolution_rejected": False,
        },
        "stale-evolved": {
            "individual_id": "stale-evolved",
            "id": 14,
            "everstone": False,
            "evolution_rejected": False,
        },
        "valid-recipient": {
            "individual_id": "valid-recipient",
            "id": 25,
            "everstone": False,
            "evolution_rejected": False,
        },
    }
    mock_db.get_pokemon.side_effect = lambda iid: records.get(iid)
    evo_mod.services.db = mock_db
    col = object()
    evo_mod.mw.col = col

    opened = []

    def fake_start_display(load, render, width, height):
        win._display_request = (mock_db, mock_db.db_path, col)
        opened.append(win._current_offer)

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()
    # Real display_evo_complete clears _current_offer while keeping _pending_evolutions.
    win.display_evo_complete = evo_mod.EvoWindow.display_evo_complete.__get__(
        win, type(win)
    )

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _SyncQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        win.queue_pokemon_evo("active", 1, 2)
        win._pending_evolutions.append(
            (other_db, "other.db", col, "wrong-db", 1, 2, None)
        )
        win.queue_pokemon_evo("deleted", 7, 8)
        win.queue_pokemon_evo("stale-everstone", 10, 11)
        win.queue_pokemon_evo("stale-evolved", 13, 14)
        win.queue_pokemon_evo("valid-recipient", 25, 26)

        # Celebration screen replaces the offer UI without dropping queued offers.
        win.display_evo_complete(1, 2)
        assert win._current_offer is None
        assert len(win._pending_evolutions) == 5

        win.closeEvent(MagicMock())
        single_shot.call_args.args[1]()

        assert opened == [
            ("active", "1", "2", None),
            None,
            ("valid-recipient", "25", "26", None),
        ]
        assert win._pending_evolutions == []


def test_queued_evolution_retains_offer_and_retries_on_transient_db_error():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    mock_db = MagicMock()
    mock_db.db_path = "save.db"
    calls = {"first": 0}

    def get_pokemon(iid):
        if iid == "first":
            calls["first"] += 1
            if calls["first"] == 1:
                raise RuntimeError("database is locked")
            return {
                "individual_id": "first",
                "id": 7,
                "everstone": False,
                "evolution_rejected": False,
            }
        if iid == "second":
            return {
                "individual_id": "second",
                "id": 4,
                "everstone": False,
                "evolution_rejected": False,
            }
        return None

    mock_db.get_pokemon.side_effect = get_pokemon
    evo_mod.services.db = mock_db
    col = object()
    evo_mod.mw.col = col

    opened = []

    def fake_start_display(load, render, width, height):
        win._display_request = (mock_db, mock_db.db_path, col)
        opened.append(win._current_offer)

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _SyncQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        win.queue_pokemon_evo("active", 1, 2)
        win.queue_pokemon_evo("first", 7, 8)
        win.queue_pokemon_evo("second", 4, 5)

        win.closeEvent(MagicMock())
        assert single_shot.call_count == 1
        single_shot.call_args.args[1]()

        # First lookup raised: offer stays queued and a bounded retry is scheduled.
        assert opened == [("active", "1", "2", None)]
        assert len(win._pending_evolutions) == 2
        assert win._next_offer_scheduled is True
        assert single_shot.call_count == 2

        single_shot.call_args.args[1]()
        assert opened == [
            ("active", "1", "2", None),
            ("first", "7", "8", None),
        ]
        assert len(win._pending_evolutions) == 1

        win.closeEvent(MagicMock())
        single_shot.call_args.args[1]()
        assert opened == [
            ("active", "1", "2", None),
            ("first", "7", "8", None),
            ("second", "4", "5", None),
        ]
        assert win._pending_evolutions == []


def test_queued_evolution_drops_offer_after_bounded_retries_and_resumes():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    mock_db = MagicMock()
    mock_db.db_path = "save.db"

    def get_pokemon(iid):
        if iid == "broken":
            raise RuntimeError("database is locked")
        if iid == "healthy":
            return {
                "individual_id": "healthy",
                "id": 25,
                "everstone": False,
                "evolution_rejected": False,
            }
        return None

    mock_db.get_pokemon.side_effect = get_pokemon
    evo_mod.services.db = mock_db
    col = object()
    evo_mod.mw.col = col

    opened = []

    def fake_start_display(load, render, width, height):
        win._display_request = (mock_db, mock_db.db_path, col)
        opened.append(win._current_offer)

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _SyncQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        win._pending_evolutions = [
            (mock_db, mock_db.db_path, col, "broken", 1, 2, None),
            (mock_db, mock_db.db_path, col, "healthy", 25, 26, None),
        ]

        win._schedule_next_evolution()
        # Initial attempt + _MAX_OFFER_READ_RETRIES keep retrying "broken".
        for _ in range(win._MAX_OFFER_READ_RETRIES):
            single_shot.call_args.args[1]()
            assert opened == []
            assert len(win._pending_evolutions) == 2

        # Next attempt exceeds the retry cap, drops "broken", and opens "healthy".
        single_shot.call_args.args[1]()
        assert opened == [("healthy", "25", "26", None)]
        assert win._pending_evolutions == []


def test_queue_pokemon_evo_deduplicates_queued_offer_during_retry_backoff():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    mock_db = MagicMock()
    mock_db.db_path = "save.db"
    calls = {"recipient": 0}

    def get_pokemon(iid):
        if iid == "active":
            return {
                "individual_id": "active",
                "id": 1,
                "everstone": False,
                "evolution_rejected": False,
            }
        if iid == "recipient":
            calls["recipient"] += 1
            if calls["recipient"] == 1:
                raise RuntimeError("database is locked")
            return {
                "individual_id": "recipient",
                "id": 4,
                "everstone": False,
                "evolution_rejected": False,
            }
        return None

    mock_db.get_pokemon.side_effect = get_pokemon
    evo_mod.services.db = mock_db
    col = object()
    evo_mod.mw.col = col

    opened = []

    def fake_start_display(load, render, width, height):
        win._display_request = (mock_db, mock_db.db_path, col)
        opened.append(win._current_offer)

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _SyncQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        win.queue_pokemon_evo("active", 1, 2)
        win.queue_pokemon_evo("recipient", 4, 5)

        # Closing "active" triggers _show_next_evolution, which hits a transient
        # DB error on "recipient" and schedules a delayed retry with _display_request=None.
        win.closeEvent(MagicMock())
        retry_cb = single_shot.call_args.args[1]
        retry_cb()
        assert win._display_request is None
        assert len(win._pending_evolutions) == 1
        assert ("recipient", "4", "5", None) in win._pending_offer_retries

        # A repeated offer arrives during retry backoff: it opens immediately
        # and drops the queued duplicate + retry counter.
        win.queue_pokemon_evo("recipient", 4, 5)
        assert opened == [
            ("active", "1", "2", None),
            ("recipient", "4", "5", None),
        ]
        assert win._pending_evolutions == []
        assert ("recipient", "4", "5", None) not in win._pending_offer_retries

        # Firing the already-scheduled retry while open, then closing, must not reopen it.
        single_shot.call_args.args[1]()
        win.closeEvent(MagicMock())
        assert opened == [
            ("active", "1", "2", None),
            ("recipient", "4", "5", None),
        ]


@pytest.mark.parametrize("interruption", ["busy_display", "save_switch"])
def test_queued_evolution_reads_off_gui_thread_and_rechecks_context(interruption):
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    mock_db = MagicMock()
    mock_db.db_path = "save.db"
    other_db = MagicMock()
    other_db.db_path = "other.db"
    mock_db.get_pokemon.return_value = {
        "individual_id": "recipient",
        "id": 4,
        "everstone": False,
        "evolution_rejected": False,
    }
    evo_mod.services.db = mock_db
    col = object()
    evo_mod.mw.col = col

    opened = []

    def fake_start_display(load, render, width, height):
        win._pending_offer_request = None
        win._display_request = (
            evo_mod.services.db,
            getattr(evo_mod.services.db, "db_path", None),
            evo_mod.mw.col,
        )
        opened.append(win._current_offer)

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()
    _HeldQueryOp.started = []

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _HeldQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        win.queue_pokemon_evo("active", 1, 2)
        win.queue_pokemon_evo("recipient", 4, 5)
        win.closeEvent(MagicMock())

        # Firing the timer dispatches a background QueryOp instead of calling
        # db.get_pokemon synchronously on the GUI thread.
        single_shot.call_args.args[1]()
        mock_db.get_pokemon.assert_not_called()
        assert len(_HeldQueryOp.started) == 1
        assert _HeldQueryOp.started[0].without_collection_called is True

        if interruption == "busy_display":
            win.queue_pokemon_evo("interrupting", 7, 8)
            _HeldQueryOp.started[0].finish()
            mock_db.get_pokemon.assert_called_once_with("recipient")
            assert opened == [
                ("active", "1", "2", None),
                ("interrupting", "7", "8", None),
            ]
            assert len(win._pending_evolutions) == 1

            # Once the interrupting display closes, the queued offer can load again.
            win.closeEvent(MagicMock())
            single_shot.call_args.args[1]()
            assert len(_HeldQueryOp.started) == 2
            _HeldQueryOp.started[1].finish()
            assert opened == [
                ("active", "1", "2", None),
                ("interrupting", "7", "8", None),
                ("recipient", "4", "5", None),
            ]
            assert win._pending_evolutions == []
        else:
            evo_mod.services.db = other_db
            _HeldQueryOp.started[0].finish()
            assert opened == [("active", "1", "2", None)]
            assert win._pending_evolutions == []


def test_queue_pokemon_evo_scopes_deduplication_to_save_context():
    evo_mod, _ = _load_evo_window()
    win = _make_evo_window(evo_mod)
    win._display_request = None
    win._pending_evolutions = []
    win._current_offer = None
    win._next_offer_scheduled = False
    win._should_show_sprites = lambda: False

    db_a = MagicMock()
    db_a.db_path = "save_a.db"
    db_b = MagicMock()
    db_b.db_path = "save_b.db"
    col_a = object()
    col_b = object()
    db_b.get_pokemon.side_effect = lambda iid: {
        "individual_id": iid,
        "id": 10 if iid == "active" else 1,
        "everstone": False,
        "evolution_rejected": False,
    }

    opened = []

    def fake_start_display(load, render, width, height):
        win._pending_offer_request = None
        win._display_request = (
            evo_mod.services.db,
            getattr(evo_mod.services.db, "db_path", None),
            evo_mod.mw.col,
        )
        opened.append((evo_mod.services.db, win._current_offer))

    win._start_display = fake_start_display
    win._stop_evolution_movies = MagicMock()

    with (
        patch.object(evo_mod, "is_alive", return_value=True),
        patch.object(evo_mod, "QueryOp", _SyncQueryOp),
        patch.object(evo_mod.QTimer, "singleShot") as single_shot,
    ):
        evo_mod.services.db = db_a
        evo_mod.mw.col = col_a
        win.queue_pokemon_evo("active", 10, 11)
        win.queue_pokemon_evo("shared-uuid", 1, 2)

        # Switch saves before draining; matching offers in the new save must not
        # be suppressed by either save A's active offer or save A's queued entry.
        evo_mod.services.db = db_b
        evo_mod.mw.col = col_b
        win.queue_pokemon_evo("active", 10, 11)
        win.queue_pokemon_evo("shared-uuid", 1, 2)
        assert len(win._pending_evolutions) == 3

        win.closeEvent(MagicMock())
        single_shot.call_args.args[1]()
        win.closeEvent(MagicMock())
        single_shot.call_args.args[1]()
        assert opened == [
            (db_a, ("active", "10", "11", None)),
            (db_b, ("active", "10", "11", None)),
            (db_b, ("shared-uuid", "1", "2", None)),
        ]
        assert win._pending_evolutions == []
