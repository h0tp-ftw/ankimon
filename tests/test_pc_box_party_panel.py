"""Qt characterization tests for the Pokémon PC "Current Party" column.

The party column (``PokemonPC._build_party_panel`` / ``refresh_party_panel`` /
``_populate_party_slot``) shows the six team slots left of the box grid, hides
party members from the grid query and offers "Add to team" / "Remove from team"
in the slot context menu. These pin that contract with ``pc_box.py`` loaded in
isolation (every module-level dependency stubbed, real PyQt6 widgets), the same
bootstrap as ``test_pc_box_evolution_button.py``. Run standalone::

    pytest tests/test_pc_box_party_panel.py
"""

import importlib.util
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

from conftest import isolated_modules

pytest.importorskip("PyQt6")  # Qt env only; skipped in the aqt-free Tier-1 env.


_MODULE_NAME = "Ankimon.pyobj.pc_box"
_SRC = Path(__file__).parent.parent / "src"


@pytest.fixture(autouse=True)
def _env_guard():
    """Use the real PyQt6, also after another test file has mocked it."""
    if str(_SRC) not in sys.path:
        sys.path.insert(0, str(_SRC))
    if isinstance(sys.modules.get("PyQt6"), mock.Mock) or isinstance(
        sys.modules.get("PyQt6.QtWidgets"), mock.Mock
    ):
        with isolated_modules("PyQt6"):
            yield
    else:
        yield


def _is_alive_like_utils(obj):
    """Mirror ``Ankimon.utils.is_alive``: probe objectName(), False on a dead wrapper."""
    if obj is None:
        return False
    try:
        obj.objectName()
        return True
    except (RuntimeError, AttributeError):
        return False


def _make_module(name, **attrs):
    """Build a throwaway module exposing ``attrs``."""
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    return mod


@pytest.fixture
def pc_box(qapp):
    """Force-load ``pc_box.py`` with its heavyweight imports stubbed.

    ``Ankimon.functions.team_functions`` is loaded for real (it is aqt-free) so
    the tests exercise the genuine seam between the window and the team table.
    """
    from PyQt6.QtWidgets import (
        QDialog,
        QHBoxLayout,
        QVBoxLayout,
        QLabel,
        QPushButton,
        QGridLayout,
    )
    from PyQt6.QtGui import QPixmap, QFont
    from PyQt6.QtCore import Qt

    fake_hooks = mock.MagicMock()
    aqt_mod = _make_module("aqt", mw=mock.MagicMock(), gui_hooks=fake_hooks)
    aqt_qt_mod = _make_module(
        "aqt.qt",
        Qt=Qt,
        QDialog=QDialog,
        QHBoxLayout=QHBoxLayout,
        QVBoxLayout=QVBoxLayout,
        QLabel=QLabel,
        QPushButton=QPushButton,
        QGridLayout=QGridLayout,
        QPixmap=QPixmap,
    )
    aqt_theme_mod = _make_module(
        "aqt.theme", theme_manager=types.SimpleNamespace(night_mode=False)
    )

    services_obj = types.SimpleNamespace(
        db=None, achievements={}, logger=None, trainer_card=None
    )
    services_mod = _make_module("Ankimon.services", services=services_obj)

    class _Stub:
        """Constructible placeholder for classes pc_box only references."""

        def __init__(self, *a, **k):
            """Accept anything."""

        @classmethod
        def from_dict(cls, *a, **k):
            """Return a bare instance."""
            return cls()

        @staticmethod
        def calc_stat(*a, **k):
            """Constant stat."""
            return 1

    stub_specs = {
        "Ankimon.pyobj.pokemon_obj": {"PokemonObject": _Stub},
        "Ankimon.pyobj.reviewer_obj": {"Reviewer_Manager": _Stub},
        "Ankimon.pyobj.test_window": {"TestWindow": _Stub},
        "Ankimon.pyobj.translator": {"Translator": _Stub},
        "Ankimon.pyobj.collection_dialog": {"MainPokemon": _Stub},
        "Ankimon.gui_classes.pokemon_details": {
            "PokemonCollectionDetailsSplit": lambda *a, **k: (None, None, None, {}),
            "remember_attack": mock.MagicMock(),
        },
        "Ankimon.pyobj.InfoLogger": {"ShowInfoLogger": _Stub},
        "Ankimon.pyobj.move_picker": {"MovePickerDialog": _Stub},
        "Ankimon.pyobj.evolution_window": {"EvoWindow": _Stub},
        "Ankimon.pyobj.settings": {"Settings": _Stub},
        "Ankimon.functions.friendship_evolution": {
            "current_time_label": lambda *a, **k: "Day",
            "evolution_readiness": lambda *a, **k: {"ready": False, "method": None},
        },
        "Ankimon.functions.sprite_functions": {"get_sprite_path": lambda *a, **k: ""},
        "Ankimon.utils": {
            "load_custom_font": lambda *a, **k: QFont(),
            "get_tier_by_id": lambda *a, **k: "Normal",
            "repair_pokemon_tier": lambda *a, **k: None,  # stored tier already right
            "sql_tier_membership_clause": lambda *a, **k: "1 = 1",
            "is_alive": _is_alive_like_utils,
            "format_move_name": lambda s: str(s).replace("-", " ").title(),
            "format_pokemon_name": lambda s: str(s).title(),
        },
        "Ankimon.resources": {
            "icon_path": Path("/nonexistent/icon.png"),
            "items_path": Path("/nonexistent/items"),
            "csv_file_items_cost": Path("/nonexistent/items_cost.csv"),
            "poke_evo_path": Path("/nonexistent/evo"),
            "pokemon_tm_learnset_path": Path("/nonexistent/tm.json"),
            "addon_dir": Path("/nonexistent/addon"),
        },
        "Ankimon.business": {"calculate_cp_from_dict": lambda *a, **k: 0},
        "Ankimon.functions.pokedex_functions": {
            "find_details_move": lambda m: {"type": "Normal"},
            "get_all_pokemon_moves": lambda *a, **k: [],
            "format_lore_name": lambda s: str(s).title(),
            "get_pretty_name_for_name": lambda s: str(s).title(),
            "search_pokedex_by_id": lambda i: "pikachu",
            "add_form_to_name": lambda name, pokemon_id: (
                f"Wash {name}" if pokemon_id == 10009 else name
            ),
            "get_form_ids": lambda *a, **k: [],
        },
        "Ankimon.functions.gui_functions": {
            "type_icon_path": lambda *a, **k: Path("/nonexistent"),
            "set_window_icon": lambda *a, **k: None,
            "move_category_path": lambda *a, **k: Path("/nonexistent"),
        },
        "Ankimon.functions.tm_learnset": {"get_tm_learnset": lambda *a, **k: {}},
    }

    parent_pkgs = (
        "Ankimon",
        "Ankimon.functions",
        "Ankimon.pyobj",
        "Ankimon.gui_classes",
    )
    # pc_box imports ``tooltip`` at module level; without this stub the file
    # only passes when another test has installed ``aqt.utils`` first.
    aqt_utils_mod = _make_module("aqt.utils", tooltip=mock.MagicMock())
    to_install = {
        "aqt": aqt_mod,
        "aqt.qt": aqt_qt_mod,
        "aqt.theme": aqt_theme_mod,
        "aqt.utils": aqt_utils_mod,
        "Ankimon.services": services_mod,
        _MODULE_NAME: None,
        "Ankimon.functions.team_functions": None,
        **{name: _make_module(name, **attrs) for name, attrs in stub_specs.items()},
    }
    saved = {name: sys.modules.get(name) for name in (*to_install, *parent_pkgs)}

    for pkg in parent_pkgs:
        mod = types.ModuleType(pkg)
        mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
        mod.__package__ = pkg
        sys.modules[pkg] = mod
    for name, mod in to_install.items():
        if mod is not None:
            sys.modules[name] = mod
    sys.modules.pop("Ankimon.functions.team_functions", None)

    try:
        spec = importlib.util.spec_from_file_location(
            _MODULE_NAME, _SRC / "Ankimon" / "pyobj" / "pc_box.py"
        )
        module = importlib.util.module_from_spec(spec)
        module._services_obj = services_obj  # expose for tests
        sys.modules[_MODULE_NAME] = module
        spec.loader.exec_module(module)
        yield module
    finally:
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val


class _Translator:
    """Echoes the key plus kwargs so assertions can see which key was chosen."""

    def translate(self, key, **kwargs):
        """Return ``key`` followed by any formatting arguments."""
        if key == "level_label":
            return f"Lvl {kwargs.get('level')}"
        return key if not kwargs else f"{key}:{kwargs}"


def _host(pc_box, members=None):
    """A PokemonPC-shaped namespace with the real party methods bound to it."""
    settings = mock.MagicMock()
    settings.get.return_value = 1  # misc.language -> int()
    host = types.SimpleNamespace(
        theme_vars={
            "button_border": "#6A73D9",
            "background_color": "#003A70",
            "slot_bg_color": "#002B5A",
            "favorite_color": "#998A3D",
            "favorite_hover_color": "#8A7C36",
            "hover_color": "#6A73D9",
        },
        translator=_Translator(),
        settings=settings,
        logger=mock.MagicMock(),
        show_sprites_across_ankimon=True,
        gif_in_collection=False,
        party_slot_width=180,
        party_slot_height=62,
        party_compact_width=56,
        _party_compact=False,
        _collection_layout=None,
        _party_layout_delta=0,
        layout=lambda: None,
        minimumWidth=lambda: 0,
        objectName=lambda: "host",  # is_alive() probes this
        width=lambda: 1300,
        party_slots=[],
        party_panel=None,
        _party_members=list(members or []),
        _party_ids=[],
        _bff_id=None,
        show_pokemon_details=mock.MagicMock(),
        show_actions_submenu=mock.MagicMock(),
        on_party_slot_drop=mock.MagicMock(),
        on_box_drop=mock.MagicMock(),
    )
    for name in (
        "_build_party_panel",
        "refresh_party_panel",
        "_populate_party_slot",
        "_queue_drop",
        "_apply_party_layout_mode",
        "_set_party_compact",
        "_apply_party_mode_to_slot",
        "_refresh_window_minimum",
    ):
        setattr(
            host, name, types.MethodType(getattr(pc_box.PokemonPC, name), host)
        )
    return host


def _member(ind_id, name="lickilicky", level=25, gender="F", **extra):
    """A full saved-Pokémon record as ``load_party`` returns it."""
    record = {
        "individual_id": ind_id,
        "name": name,
        "id": 463,
        "level": level,
        "gender": gender,
        "nickname": "",
        "shiny": False,
        "is_favorite": False,
    }
    record.update(extra)
    return record


def test_party_exclusion_sql_hides_members_and_is_empty_without_team(pc_box):
    """The grid query excludes every party id; no party means no clause."""
    assert pc_box.party_exclusion_sql([]) == ("", [])
    clause, params = pc_box.party_exclusion_sql(["a", "", "b", None])
    assert clause == "AND individual_id NOT IN (?,?)"
    assert params == ["a", "b"]


def test_party_display_name_matches_the_box_tiles(pc_box):
    """The form shows unless a real nickname replaces the species name."""
    rotom = {"name": "rotom", "id": 10009}
    assert pc_box.party_display_name(rotom) == "Wash Rotom"
    assert pc_box.party_display_name({**rotom, "nickname": "Rotom"}) == "Wash Rotom"
    assert pc_box.party_display_name({**rotom, "nickname": "Bubbles"}) == "Bubbles"
    assert pc_box.party_display_name({}) == "???"


def test_build_party_panel_creates_six_empty_slots(pc_box):
    """The column holds exactly MAX_TEAM_SIZE dashed, empty, drop-enabled slots."""
    host = _host(pc_box)
    panel = host._build_party_panel()
    assert panel is host.party_panel
    assert len(host.party_slots) == pc_box.MAX_TEAM_SIZE == 6
    for index, slot in enumerate(host.party_slots):
        assert isinstance(slot, pc_box.PartySlotButton)
        assert slot._slot_index == index
        assert slot._individual_id is None and slot._member is None
        assert slot.isEnabled()  # stays enabled so it can take drops
        assert slot.acceptDrops()
        assert slot._name_label.text() == "pc_party_empty_slot"
        assert "dashed" in slot.styleSheet()


def test_populate_party_slot_shows_name_level_and_gender(pc_box):
    """A filled slot is clickable and carries the record for details/menus."""
    host = _host(pc_box)
    host._build_party_panel()
    slot = host.party_slots[0]
    member = _member("lick-1", shiny=True)

    host._populate_party_slot(slot, member)

    assert slot.isEnabled()
    assert slot._individual_id == "lick-1"
    assert slot._member is member
    assert slot._name_label.text() == "Lickilicky"
    assert slot._sub_label.text() == "Lvl 25 ♀ ⭐"
    assert slot._base_bg == host.theme_vars["slot_bg_color"]
    assert "Lickilicky" in slot.toolTip()

    # Emptying the same slot again clears the record.
    host._populate_party_slot(slot, None)
    assert slot._individual_id is None and slot._member is None


def test_populate_party_slot_prefers_nickname_and_favorite_colour(pc_box):
    """Nickname wins over species; favourites use the favourite palette."""
    host = _host(pc_box)
    host._build_party_panel()
    slot = host.party_slots[2]
    host._populate_party_slot(
        slot, _member("x", nickname="Rose", gender="M", is_favorite=True)
    )
    assert slot._name_label.text() == "Rose"
    assert slot._sub_label.text() == "Lvl 25 ♂"
    assert slot._base_bg == host.theme_vars["favorite_color"]


def test_refresh_party_panel_fills_from_resolved_party_in_order(pc_box):
    """Slots mirror ``_party_members`` order; the rest stay empty."""
    host = _host(pc_box)
    host._build_party_panel()
    host._party_members = [_member("a", name="jade"), _member("b", name="diamond")]

    host.refresh_party_panel()

    assert [s._individual_id for s in host.party_slots] == ["a", "b", None, None, None, None]
    assert host.party_slots[1]._name_label.text() == "Diamond"
    assert host.party_slots[2]._member is None


def test_party_slot_click_routes_to_details_and_menu(pc_box):
    """Left click shows details for the member; right click opens the party menu."""
    host = _host(pc_box)
    host._build_party_panel()
    member = _member("m1")
    host._party_members = [member]
    host.refresh_party_panel()
    slot = host.party_slots[0]

    slot.clicked.emit(False)
    host.show_pokemon_details.assert_called_once_with(member)

    slot.rightClicked.emit()
    host.show_actions_submenu.assert_called_once_with(slot, member, in_party=True)

    # An empty slot never forwards anything.
    empty = host.party_slots[1]
    empty.clicked.emit(False)
    empty.rightClicked.emit()
    assert host.show_pokemon_details.call_count == 1
    assert host.show_actions_submenu.call_count == 1


def test_update_count_label_excludes_party_from_box_total(pc_box):
    """"Showing X / Y" counts boxed Pokémon only."""
    from PyQt6.QtWidgets import QLabel

    host = types.SimpleNamespace(
        count_label=QLabel(),
        _filtered_pokemon=[1, 2, 3],
        _total_pokemon_count=52,
        _party_ids=["p%d" % i for i in range(6)],
    )
    pc_box.PokemonPC._update_count_label(host)
    assert host.count_label.text() == "Showing 3 / 46 Pokémon"


def test_build_team_action_add_remove_and_full_party(pc_box):
    """Boxed Pokémon get "Add to team" (disabled when full); members get "Remove"."""
    from PyQt6.QtWidgets import QMenu, QWidget

    holder = QWidget()
    holder.translator = _Translator()
    holder.add_to_team = mock.MagicMock()
    holder.remove_from_team = mock.MagicMock()
    pokemon = {"individual_id": "p", "name": "eevee"}

    holder._party_members = []
    menu = QMenu(holder)
    add = pc_box.PokemonPC._build_team_action(holder, menu, pokemon, in_party=False)
    assert add.text() == "pc_add_to_team" and add.isEnabled()
    add.trigger()
    holder.add_to_team.assert_called_once_with(pokemon)

    holder._party_members = [{}] * pc_box.MAX_TEAM_SIZE
    full = pc_box.PokemonPC._build_team_action(holder, menu, pokemon, in_party=False)
    assert not full.isEnabled()
    assert full.toolTip().startswith("pc_team_full")
    assert menu.toolTipsVisible()

    remove = pc_box.PokemonPC._build_team_action(holder, menu, pokemon, in_party=True)
    assert remove.text() == "pc_remove_from_team" and remove.isEnabled()
    remove.trigger()
    holder.remove_from_team.assert_called_once_with(pokemon)


def _report_host(pc_box):
    """A mock PokemonPC for ``_report_team_change`` with the real outcome map."""
    host = mock.MagicMock()
    host.translator = _Translator()
    host._TEAM_OUTCOME_KEYS = pc_box.PokemonPC._TEAM_OUTCOME_KEYS
    return host


def test_report_team_change_success_refreshes_and_toasts(pc_box):
    """A successful add refreshes the grid and shows a non-blocking message."""
    TeamChange = sys.modules["Ankimon.functions.team_functions"].TeamChange
    host = _report_host(pc_box)
    stub = {"individual_id": "p", "name": "eevee", "nickname": "Vee"}

    pc_box.PokemonPC._report_team_change(host, TeamChange(True, "added", slot=3), stub)

    host.refresh_pokemon_grid.assert_called_once_with()
    host._toast.assert_called_once()
    message = host._toast.call_args.args[0]
    assert message.startswith("pc_added_to_team") and "'Vee'" in message and "'slot': 3" in message
    host.logger.log_and_showinfo.assert_not_called()


def test_report_team_change_full_party_warns_without_refresh(pc_box):
    """A refused add tells the user and leaves the (still correct) grid alone."""
    TeamChange = sys.modules["Ankimon.functions.team_functions"].TeamChange
    host = _report_host(pc_box)
    stub = {"individual_id": "p", "name": "eevee"}

    pc_box.PokemonPC._report_team_change(host, TeamChange(False, "team_full"), stub)

    host.refresh_pokemon_grid.assert_not_called()
    host._toast.assert_not_called()
    level, message = host.logger.log_and_showinfo.call_args.args
    assert level == "info" and message.startswith("pc_team_full")

    # Stale membership outcomes re-read the DB so the window catches up.
    pc_box.PokemonPC._report_team_change(host, TeamChange(False, "already_on_team"), stub)
    host.refresh_pokemon_grid.assert_called_once_with()


def test_add_and_remove_go_through_the_team_seam(pc_box, monkeypatch):
    """The window delegates to ``add_to_party`` / ``remove_from_party`` with services.db."""
    team_mod = sys.modules["Ankimon.functions.team_functions"]
    pc_box._services_obj.db = fake_db = object()
    added = team_mod.TeamChange(True, "added", slot=1)
    removed = team_mod.TeamChange(True, "removed")
    add_spy = mock.MagicMock(return_value=added)
    remove_spy = mock.MagicMock(return_value=removed)
    monkeypatch.setattr(pc_box, "add_to_party", add_spy)
    monkeypatch.setattr(pc_box, "remove_from_party", remove_spy)
    host = mock.MagicMock()
    stub = {"individual_id": "p", "name": "eevee"}

    pc_box.PokemonPC.add_to_team(host, stub)
    add_spy.assert_called_once_with(fake_db, "p", host.logger)
    host._report_team_change.assert_called_once_with(added, stub)

    pc_box.PokemonPC.remove_from_team(host, stub)
    remove_spy.assert_called_once_with(fake_db, "p", host.logger)
    host._report_team_change.assert_called_with(removed, stub)


def test_slot_selection_covers_party_slots(pc_box):
    """The white selection ring is applied to a selected party member too."""
    from PyQt6.QtWidgets import QGridLayout

    host = _host(pc_box)
    host._build_party_panel()
    host._party_members = [_member("sel")]
    host.refresh_party_panel()
    host.pokemon_grid = QGridLayout()
    host._selected_individual_id = "sel"
    host._slot_widgets = types.MethodType(pc_box.PokemonPC._slot_widgets, host)

    pc_box.PokemonPC._refresh_slot_selection(host)

    assert "3px solid #ffffff" in host.party_slots[0].styleSheet()
    assert "dashed" in host.party_slots[1].styleSheet()  # empty slot untouched


class _Drop:
    """A drag-enter or drop event plus the mime object it borrows.

    ``QDropEvent`` only stores a pointer to the ``QMimeData``; the Python side
    must keep that object alive while the event is dispatched, so the two are
    bundled here and the event is dispatched through :meth:`send`.
    """

    def __init__(self, pc_box, individual_id, source, kind="drop", origin="same window"):
        """Build the event for a Pokémon drag that started at ``source``.

        ``origin`` is the widget Qt reports as the drag's start, ``None`` for
        another program; by default it is a slot in the window of the target.
        """
        from PyQt6.QtCore import Qt, QPoint, QPointF
        from PyQt6.QtGui import QDragEnterEvent, QDropEvent

        self.slot_class = pc_box.PokemonSlotButton
        self.origin = origin
        self.mime = pc_box.encode_drag_payload(individual_id, source)
        if kind == "enter":
            self.event = QDragEnterEvent(
                QPoint(5, 5),
                Qt.DropAction.MoveAction,
                self.mime,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        else:
            self.event = QDropEvent(
                QPointF(5, 5),
                Qt.DropAction.MoveAction,
                self.mime,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )

    def send(self, widget):
        """Dispatch to the matching handler and return whether it was accepted."""
        from PyQt6.QtGui import QDragEnterEvent

        if self.origin == "same window":
            self.origin = self.slot_class("", widget.window())
        # Qt only knows a source while a real drag runs.
        self.event.source = lambda: self.origin
        if isinstance(self.event, QDragEnterEvent):
            widget.dragEnterEvent(self.event)
        else:
            widget.dropEvent(self.event)
        return self.event.isAccepted()


def test_drag_payload_round_trips_and_rejects_garbage(pc_box):
    """The mime payload survives encode/decode; foreign or malformed data is None."""
    from PyQt6.QtCore import QMimeData

    mime = pc_box.encode_drag_payload("abc", "party")
    assert mime.hasFormat(pc_box.POKEMON_MIME)
    assert pc_box.decode_drag_payload(mime) == ("abc", "party")

    assert pc_box.decode_drag_payload(None) is None
    text = QMimeData()
    text.setText("abc")
    assert pc_box.decode_drag_payload(text) is None
    bad = QMimeData()
    bad.setData(pc_box.POKEMON_MIME, b"{not json")
    assert pc_box.decode_drag_payload(bad) is None
    wrong_source = QMimeData()
    wrong_source.setData(pc_box.POKEMON_MIME, b'{"individual_id": "x", "source": "moon"}')
    assert pc_box.decode_drag_payload(wrong_source) is None


def test_party_slot_accepts_box_and_party_drags_and_reports_drop(pc_box, qapp):
    """A party slot highlights on enter, emits (id, source) on drop, ignores itself."""
    host = _host(pc_box)
    host._build_party_panel()
    host._party_members = [_member("m1")]
    host.refresh_party_panel()
    slot = host.party_slots[0]
    received = []
    slot.pokemonDropped.connect(lambda ind_id, source: received.append((ind_id, source)))

    assert _Drop(pc_box, "boxed", "box", "enter").send(slot)
    assert pc_box.DROP_HIGHLIGHT_BORDER in slot.styleSheet()

    assert _Drop(pc_box, "boxed", "box").send(slot)
    assert received == [("boxed", "box")]
    host.on_party_slot_drop.assert_not_called()  # queued, not run inside dropEvent
    qapp.processEvents()
    host.on_party_slot_drop.assert_called_with(0, "boxed", "box", "m1")
    assert pc_box.DROP_HIGHLIGHT_BORDER not in slot.styleSheet()  # highlight cleared

    assert _Drop(pc_box, "other", "party").send(slot)
    assert received[-1] == ("other", "party")

    # Dropping a slot onto itself is ignored.
    assert not _Drop(pc_box, "m1", "party").send(slot)
    assert len(received) == 2

    # Empty slots are drop targets too.
    assert _Drop(pc_box, "boxed", "box", "enter").send(host.party_slots[3])


def test_box_slot_and_grid_take_party_members_only(pc_box):
    """Box slots and the grid background accept party drags and refuse box drags."""
    box_slot = pc_box.PokemonSlotButton("")
    box_slot._individual_id = "boxed"
    got = []
    box_slot.pokemonDropped.connect(lambda i, s: got.append((i, s)))

    assert not _Drop(pc_box, "another", "box").send(box_slot)
    assert got == []

    assert _Drop(pc_box, "member", "party").send(box_slot)
    assert got == [("member", "party")]

    area = pc_box.BoxDropArea()
    area_got = []
    area.pokemonDropped.connect(lambda i, s: area_got.append((i, s)))
    assert not _Drop(pc_box, "x", "box").send(area)
    assert _Drop(pc_box, "member", "party").send(area)
    assert area_got == [("member", "party")]


def test_drags_from_elsewhere_are_refused(pc_box):
    """Our mime data from another program or another window never lands."""
    box_slot = pc_box.PokemonSlotButton("")
    party_slot = pc_box.PartySlotButton(0)
    area = pc_box.BoxDropArea()
    other_window = pc_box.PokemonSlotButton("")
    for origin in (None, other_window):
        for kind in ("enter", "drop"):
            for target in (box_slot, party_slot, area):
                got = []
                target.pokemonDropped.connect(lambda *drop: got.append(drop))
                assert not _Drop(pc_box, "member", "party", kind, origin).send(target)
                assert got == []


def test_keyboard_opens_the_action_menu_once(pc_box):
    """The menu key works like a right click; the mouse's own event adds nothing."""
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QContextMenuEvent

    slot = pc_box.PokemonSlotButton("")
    opened = []
    slot.rightClicked.connect(lambda: opened.append(True))
    slot.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(1, 1)))
    assert opened == []
    slot.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, QPoint(1, 1)))
    assert opened == [True]


def test_reopened_window_shows_a_level_gained_while_hidden(pc_box, monkeypatch):
    """Same ids and count, new level: the column is repainted, and only then."""
    stored = [_member("m1", level=25)]
    monkeypatch.setattr(pc_box, "get_team_ids", lambda db, strict=False: ["m1"])
    monkeypatch.setattr(pc_box, "load_party", lambda *a, **k: [dict(m) for m in stored])
    host = types.SimpleNamespace(
        _party_members=[_member("m1", level=25)],
        logger=mock.MagicMock(),
        refresh_party_panel=mock.MagicMock(),
    )
    host._load_party_state = types.MethodType(pc_box.PokemonPC._load_party_state, host)
    pc_box.PokemonPC._refresh_party_records(host)
    host.refresh_party_panel.assert_not_called()
    stored[0]["level"] = 26
    pc_box.PokemonPC._refresh_party_records(host)
    host.refresh_party_panel.assert_called_once_with()
    assert host._party_members[0]["level"] == 26


def test_drop_handlers_route_to_place_move_and_remove(pc_box, monkeypatch):
    """Party-slot drops place (box) or move (party); grid drops remove party members."""
    team_mod = sys.modules["Ankimon.functions.team_functions"]
    fake_db = mock.MagicMock()
    fake_db.get_pokemon.return_value = {"individual_id": "p", "name": "eevee"}
    pc_box._services_obj.db = fake_db
    place = mock.MagicMock(return_value=team_mod.TeamChange(True, "added", slot=2))
    move = mock.MagicMock(return_value=team_mod.TeamChange(True, "moved", slot=1))
    remove = mock.MagicMock(return_value=team_mod.TeamChange(True, "removed"))
    monkeypatch.setattr(pc_box, "place_in_party", place)
    monkeypatch.setattr(pc_box, "move_in_party", move)
    monkeypatch.setattr(pc_box, "remove_from_party", remove)
    host = mock.MagicMock()
    host._record_for_message = types.MethodType(pc_box.PokemonPC._record_for_message, host)

    pc_box.PokemonPC.on_party_slot_drop(host, 1, "p", "box")
    place.assert_called_once_with(
        fake_db, "p", 1, host.logger, expected_occupant=team_mod.ANY_OCCUPANT
    )
    pc_box.PokemonPC.on_party_slot_drop(host, 0, "p", "party")
    move.assert_called_once_with(
        fake_db, "p", 0, host.logger, expected_occupant=team_mod.ANY_OCCUPANT
    )
    pc_box.PokemonPC.on_box_drop(host, "p", "box")
    remove.assert_not_called()
    pc_box.PokemonPC.on_box_drop(host, "p", "party")
    remove.assert_called_once_with(fake_db, "p", host.logger)
    assert host._report_team_change.call_count == 3
    # Messages are built from the stored record, with a stand-in when it is gone.
    fake_db.get_pokemon.return_value = None
    assert host._record_for_message("gone") == {"individual_id": "gone", "name": "???"}


def test_failed_name_lookup_still_reports_the_party_edit(pc_box, monkeypatch):
    """A read error while naming the Pokémon for the message must not escape the
    drop callback: the edit's outcome is still reported, with a stand-in name."""
    team_mod = sys.modules["Ankimon.functions.team_functions"]
    fake_db = mock.MagicMock()
    fake_db.get_pokemon.side_effect = RuntimeError("database is locked")
    pc_box._services_obj.db = fake_db
    remove = mock.MagicMock(return_value=team_mod.TeamChange(False, "db_error"))
    monkeypatch.setattr(pc_box, "remove_from_party", remove)
    host = mock.MagicMock()
    host._record_for_message = types.MethodType(pc_box.PokemonPC._record_for_message, host)

    pc_box.PokemonPC.on_box_drop(host, "p", "party")
    remove.assert_called_once_with(fake_db, "p", host.logger)
    result, stub = host._report_team_change.call_args.args
    assert result.outcome == "db_error"
    assert stub == {"individual_id": "p", "name": "???"}
    assert "database is locked" in host.logger.log.call_args.args[1]


def test_report_team_change_swapped_names_the_replaced_pokemon(pc_box):
    """A swap message carries both the newcomer and the Pokémon sent back."""
    TeamChange = sys.modules["Ankimon.functions.team_functions"].TeamChange
    host = _report_host(pc_box)
    host._record_for_message = lambda ind_id: {"individual_id": ind_id, "name": "snorlax"}
    stub = {"individual_id": "p", "name": "eevee"}

    pc_box.PokemonPC._report_team_change(
        host, TeamChange(True, "swapped", slot=1, replaced="old"), stub
    )

    message = host._toast.call_args.args[0]
    assert message.startswith("pc_swapped_into_team")
    assert "'replaced_name': 'Snorlax'" in message and "'slot': 1" in message
    host.refresh_pokemon_grid.assert_called_once_with()


def test_drag_starts_only_after_the_threshold_and_only_with_a_pokemon(pc_box, monkeypatch):
    """A left press plus a long enough move starts a drag; small moves and empty slots do not."""
    from PyQt6.QtCore import Qt, QPointF
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtWidgets import QApplication

    slot = pc_box.PokemonSlotButton("")
    slot.resize(75, 75)
    started = []
    monkeypatch.setattr(slot, "start_drag", lambda: started.append(True))
    far = QApplication.startDragDistance() + 5

    def press():
        """Left press at the slot's origin."""
        slot.mousePressEvent(
            QMouseEvent(
                QMouseEvent.Type.MouseButtonPress,
                QPointF(0, 0),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )

    def move(dx):
        """Mouse move with the left button held, ``dx`` pixels to the right."""
        slot.mouseMoveEvent(
            QMouseEvent(
                QMouseEvent.Type.MouseMove,
                QPointF(dx, 0),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )

    # No Pokémon in the slot: never drags.
    press()
    move(far)
    assert started == []

    # A Pokémon but a tiny move: not yet.
    slot._individual_id = "p"
    press()
    move(1)
    assert started == []

    # Past the platform threshold: one drag, and the press is consumed.
    move(far)
    assert started == [True]
    move(far * 2)
    assert started == [True]


def test_party_slot_shows_bff_state(pc_box):
    """The highest-friendship Pokémon keeps its hot-pink BFF look inside the party."""
    host = _host(pc_box)
    host._build_party_panel()
    host._bff_id = "bff"
    slot = host.party_slots[0]
    host._populate_party_slot(slot, _member("bff", is_favorite=True))
    assert slot._base_bg == "#FF69B4"  # BFF wins over favourite
    assert "💖" in slot._sub_label.text()
    assert "bff_tooltip" in slot.toolTip()


def test_compact_party_mode_shows_sprite_only_tiles_with_tooltips(pc_box, tmp_path, monkeypatch):
    """Below the width threshold the column shrinks to sprite tiles; text moves to tooltips."""
    from PyQt6.QtGui import QPixmap

    picture = QPixmap(8, 8)
    picture.fill()
    assert picture.save(str(tmp_path / "sprite.png"))
    monkeypatch.setattr(pc_box, "get_sprite_path", lambda *a, **k: str(tmp_path / "sprite.png"))
    host = _host(pc_box)
    host._build_party_panel()
    host._party_members = [_member("m1", name="lickilicky", level=25)]
    host.refresh_party_panel()
    full_width = host.party_panel.width()

    host.width = lambda: 1024
    host._apply_party_layout_mode()
    assert host._party_compact is True
    assert host.party_panel.maximumWidth() <= host.party_compact_width + 4 < full_width
    filled, empty = host.party_slots[0], host.party_slots[1]
    assert filled.width() == filled.height() == host.party_compact_width
    assert not filled._name_label.isVisibleTo(filled)
    assert filled.toolTip().startswith("Lickilicky · ") and "25" in filled.toolTip()
    assert filled.toolTip().count("Lickilicky") == 1  # name not duplicated
    assert empty._sub_label.isVisibleTo(empty)  # the slot number stays readable
    assert not host.party_panel._header.isVisibleTo(host.party_panel)

    host.width = lambda: 1300
    host._apply_party_layout_mode()
    assert host._party_compact is False
    assert filled._name_label.isVisibleTo(filled)
    assert filled.width() == host.party_slot_width
    assert host.party_panel._header.isVisibleTo(host.party_panel)
    assert filled.toolTip() == "Lickilicky"  # back to the base tooltip

    host.width = lambda: 1024
    host._apply_party_layout_mode()
    assert filled.toolTip().count("Lickilicky") == 1  # repeated switches do not stack


def test_queued_drop_is_skipped_once_the_window_is_dead(pc_box, qapp):
    """A drop queued just before the window was deleted (add-on reload) is dropped."""
    host = _host(pc_box)
    host._queue_drop(host.on_box_drop, "p", "party")

    def deleted():
        """Mimic a deleted Qt wrapper."""
        raise RuntimeError("wrapped C/C++ object has been deleted")

    host.objectName = deleted
    qapp.processEvents()
    host.on_box_drop.assert_not_called()


def _fake_drag(during_exec):
    """Build a ``QDrag`` stand-in whose ``exec`` runs ``during_exec`` in place."""

    class FakeDrag:
        """Minimal drag: accepts the setup calls and "blocks" in :meth:`exec`."""

        def __init__(self, source):
            """Remember the source like ``QDrag(source)`` does."""
            self.source = source

        def setMimeData(self, mime):
            """Accept the payload."""

        def setPixmap(self, pixmap):
            """Accept the drag image."""

        def setHotSpot(self, point):
            """Accept the hot spot."""

        def exec(self, action):
            """Run the test body while the drag counts as active."""
            return during_exec()

    return FakeDrag


def test_drop_during_a_drag_waits_until_exec_returns(pc_box, qapp, monkeypatch):
    """A drop handled inside ``QDrag.exec``'s event loop runs only after the drag ends."""
    host = _host(pc_box, [_member("p")])
    host._build_party_panel()
    host.refresh_party_panel()
    slot = host.party_slots[0]
    seen = {}

    def drop_while_dragging():
        """Deliver the drop and spin the loop, as the platform drag does."""
        host._queue_drop(host.on_box_drop, "p", "party")
        qapp.processEvents()
        seen["during"] = host.on_box_drop.call_count
        seen["active"] = pc_box.PokemonSlotButton.drag_in_progress()

    monkeypatch.setattr(pc_box, "QDrag", _fake_drag(drop_while_dragging))
    slot.start_drag()

    assert seen == {"during": 0, "active": True}
    assert not pc_box.PokemonSlotButton.drag_in_progress()
    qapp.processEvents()
    host.on_box_drop.assert_called_once_with("p", "party")
    assert pc_box._AFTER_DRAG_CALLBACKS == []


def test_drag_state_is_released_when_exec_raises(pc_box, qapp, monkeypatch):
    """A failing drag still clears the active flag and releases the held drop."""
    host = _host(pc_box, [_member("p")])
    host._build_party_panel()
    host.refresh_party_panel()
    slot = host.party_slots[0]

    def drop_then_fail():
        """Queue a drop, then fail like a broken platform drag."""
        host._queue_drop(host.on_box_drop, "p", "party")
        raise RuntimeError("drag failed")

    monkeypatch.setattr(pc_box, "QDrag", _fake_drag(drop_then_fail))
    with pytest.raises(RuntimeError):
        slot.start_drag()

    assert not pc_box.PokemonSlotButton.drag_in_progress()
    qapp.processEvents()
    host.on_box_drop.assert_called_once_with("p", "party")


def test_callback_queued_before_a_drag_does_not_run_inside_it(pc_box, qapp, monkeypatch):
    """A handler already on a zero timer is held when a new drag starts first."""
    host = _host(pc_box, [_member("p")])
    host._build_party_panel()
    host.refresh_party_panel()
    slot = host.party_slots[0]
    host._queue_drop(host.on_box_drop, "p", "party")
    seen = {}

    def spin_while_dragging():
        """Let the pending zero timer fire inside the drag's loop."""
        qapp.processEvents()
        seen["during"] = host.on_box_drop.call_count

    monkeypatch.setattr(pc_box, "QDrag", _fake_drag(spin_while_dragging))
    slot.start_drag()

    assert seen == {"during": 0}
    qapp.processEvents()
    host.on_box_drop.assert_called_once_with("p", "party")


def test_grid_refresh_requested_during_a_drag_is_postponed(pc_box, qapp, monkeypatch):
    """A rebuild asked for mid-drag (search, resize, Team save) waits for the drag."""
    host = _host(pc_box, [_member("p")])
    host._build_party_panel()
    host.refresh_party_panel()
    slot = host.party_slots[0]
    host.pokemon_grid = types.SimpleNamespace(objectName=lambda: "grid")
    host.refresh_pokemon_grid = types.MethodType(
        pc_box.PokemonPC.refresh_pokemon_grid, host
    )
    cleared = []
    monkeypatch.setattr(pc_box, "clear_layout", cleared.append)
    seen = {}

    def refresh_while_dragging():
        """Ask for a rebuild and spin the loop while the drag is active."""
        host.refresh_pokemon_grid(False)
        qapp.processEvents()
        seen["during"] = len(cleared)

    monkeypatch.setattr(pc_box, "QDrag", _fake_drag(refresh_while_dragging))
    slot.start_drag()
    assert seen == {"during": 0}

    # The postponed call goes back through the method; observe it there.
    host.refresh_pokemon_grid = mock.MagicMock()
    qapp.processEvents()
    host.refresh_pokemon_grid.assert_called_once_with(False)


def test_drop_without_an_active_drag_runs_on_the_next_turn(pc_box, qapp):
    """Outside a drag the handler is still deferred by exactly one loop turn."""
    host = _host(pc_box)
    host._queue_drop(host.on_box_drop, "p", "party")
    host.on_box_drop.assert_not_called()
    qapp.processEvents()
    host.on_box_drop.assert_called_once_with("p", "party")


def test_compact_threshold_grows_with_the_measured_full_layout(pc_box):
    """On fonts where the full layout needs more than the constant threshold,
    compact mode engages before the window can get narrower than that."""
    host = _host(pc_box)
    host._build_party_panel()
    host.refresh_party_panel()
    host.minimumWidth = lambda: 1100   # measured compact minimum
    host._party_layout_delta = 164     # full layout needs 1264 > 1180
    host.width = lambda: 1200          # above the constant, below the full need
    host._apply_party_layout_mode()
    assert host._party_compact is True
    host.width = lambda: 1300
    host._apply_party_layout_mode()
    assert host._party_compact is False


def test_compact_party_mode_without_sprites_keeps_the_level_visible(pc_box):
    """With sprites off a compact tile shows the name and, centred below it, the level."""
    from PyQt6.QtCore import Qt

    host = _host(pc_box)
    host.show_sprites_across_ankimon = False
    host._build_party_panel()
    host._party_members = [_member("m1")]
    host.width = lambda: 1024
    host.refresh_party_panel()
    host._apply_party_layout_mode()
    slot = host.party_slots[0]
    assert slot._name_label.isVisibleTo(slot)  # an (elided) name on the first line
    assert slot._name_label.text().startswith("Lick")
    assert slot._sub_label.isVisibleTo(slot)  # the level on its own line below
    assert slot._sub_label.text() == slot._compact_sub_text and "25" in slot._sub_label.text()
    assert slot._name_label.alignment() & Qt.AlignmentFlag.AlignHCenter
    assert slot._sub_label.alignment() & Qt.AlignmentFlag.AlignHCenter
    assert "25" in slot.toolTip()
    assert not slot._sprite_holder.isVisibleTo(slot)

    host.width = lambda: 1300
    host._apply_party_layout_mode()
    assert slot._name_label.alignment() & Qt.AlignmentFlag.AlignLeft  # full tiles are left-aligned again


def test_unreadable_party_member_is_shown_but_not_draggable(pc_box):
    """A corrupt team record keeps its slot and name but cannot start a drag."""
    host = _host(pc_box)
    host._build_party_panel()
    host._party_members = [
        {"individual_id": "broken", "name": "???", "level": "?", "unreadable": True}
    ]
    host.refresh_party_panel()
    slot = host.party_slots[0]
    assert slot._member["individual_id"] == "broken"  # context menu can still remove it
    assert slot._individual_id is None  # start_drag refuses without an id
    assert "???" in slot._name_label.text()


def test_fetch_resolves_party_once_for_grid_and_column(pc_box, monkeypatch):
    """The grid exclusion and the column use the same resolved party.

    A placeholder for an unreadable record is still a displayed member, so it
    is hidden from the grid and keeps its slot index.
    """
    fake_cursor = mock.MagicMock()
    fake_cursor.fetchone.return_value = [3]
    fake_cursor.fetchall.return_value = []
    fake_db = mock.MagicMock()
    fake_db.execute.return_value = fake_cursor
    fake_db.db_path = Path("/nonexistent/ankimon.db")
    pc_box._services_obj.db = fake_db
    members = [
        {"individual_id": "broken", "name": "???", "level": "?", "unreadable": True},
        _member("ok"),
    ]
    monkeypatch.setattr(pc_box, "get_team_ids", lambda db, strict=False: ["broken", "ok"])
    monkeypatch.setattr(
        pc_box, "load_party", lambda db, logger=None, ids=None, strict=False: list(members)
    )
    host = types.SimpleNamespace(
        logger=None,
        search_edit=None, type_combo=None, generation_combo=None, tier_combo=None,
        filter_shiny=None, filter_favorites=None, filter_is_holding_item=None,
        sort_combo=None, desc_sort=None, selected_sort_key="date",
        _pokemon_cache=None, _last_filter_state=None, _total_pokemon_count=0,
    )
    host._load_party_state = types.MethodType(pc_box.PokemonPC._load_party_state, host)

    pc_box.PokemonPC.fetch_filtered_pokemon(host)

    assert host._party_load_failed is False
    assert host._last_filter_state["party_loaded"] is True
    assert host._party_ids == ["broken", "ok"]
    assert [m["individual_id"] for m in host._party_members] == ["broken", "ok"]
    assert host._team_ids_raw == ["broken", "ok"]
    query, params = fake_db.execute.call_args.args
    assert "individual_id NOT IN (?,?)" in query and list(params[:2]) == ["broken", "ok"]
    assert host._last_filter_state["party"] == ("broken", "ok")


def test_team_is_current_detects_edits_made_elsewhere(pc_box, monkeypatch):
    """Re-showing the PC after the web Team screen saved a new team triggers a refresh."""
    host = types.SimpleNamespace(_team_ids_raw=["a", "b"])
    monkeypatch.setattr(pc_box, "get_team_ids", lambda db, strict=False: ["a", "b"])
    assert pc_box.PokemonPC._team_is_current(host) is True
    host._party_load_failed = True  # a failed load always forces the retry
    assert pc_box.PokemonPC._team_is_current(host) is False
    host._party_load_failed = False
    monkeypatch.setattr(pc_box, "get_team_ids", lambda db, strict=False: ["b", "a"])
    assert pc_box.PokemonPC._team_is_current(host) is False

    def boom(db, strict=False):
        """Simulate an unreadable team table."""
        raise RuntimeError("db gone")

    monkeypatch.setattr(pc_box, "get_team_ids", boom)
    assert pc_box.PokemonPC._team_is_current(host) is False


def _party_state_host(pc_box, known_ids=("a", "b")):
    """A window stand-in with the real party-loading and edit-guard methods."""
    host = types.SimpleNamespace(
        logger=mock.MagicMock(),
        translator=types.SimpleNamespace(translate=lambda key, **kw: key),
        _team_ids_raw=list(known_ids),
        _party_members=[_member(i) for i in known_ids],
        _party_ids=list(known_ids),
        _party_load_failed=False,
        _toast=mock.MagicMock(),
        refresh_pokemon_grid=mock.MagicMock(),
        _report_team_change=mock.MagicMock(),
    )
    for name in ("_load_party_state", "_party_editable", "_record_for_message"):
        setattr(host, name, types.MethodType(getattr(pc_box.PokemonPC, name), host))
    return host


def test_failed_party_load_is_not_shown_as_an_empty_party(pc_box, monkeypatch):
    """A read failure sets the failed flag and keeps the known ids out of the boxes."""
    host = _party_state_host(pc_box)
    monkeypatch.setattr(pc_box, "get_team_ids", lambda db, strict=False: ["a", "b"])

    def boom(db, logger=None, ids=None, strict=False):
        """Fail like a locked database."""
        raise RuntimeError("database is locked")

    monkeypatch.setattr(pc_box, "load_party", boom)
    host._load_party_state()

    assert host._party_load_failed is True
    assert host._party_members == []
    assert host._party_ids == ["a", "b"] == host._team_ids_raw  # still excluded from the grid

    # The next successful load clears the flag again.
    monkeypatch.setattr(
        pc_box, "load_party", lambda db, logger=None, ids=None, strict=False: [_member("a")]
    )
    host._load_party_state()
    assert host._party_load_failed is False and host._party_ids == ["a"]


def test_party_edits_are_refused_while_the_party_is_unloaded(pc_box, monkeypatch):
    """Drops and menu actions retry the load once and write nothing if it still fails."""
    host = _party_state_host(pc_box)
    host._party_load_failed = True
    writers = {
        name: mock.MagicMock()
        for name in ("add_to_party", "remove_from_party", "move_in_party", "place_in_party")
    }
    for name, writer in writers.items():
        monkeypatch.setattr(pc_box, name, writer)
    pc_box._services_obj.db = mock.MagicMock()

    pc_box.PokemonPC.on_party_slot_drop(host, 0, "c", "box")
    pc_box.PokemonPC.on_party_slot_drop(host, 0, "a", "party")
    pc_box.PokemonPC.on_box_drop(host, "a", "party")
    pc_box.PokemonPC.add_to_team(host, {"individual_id": "c"})
    pc_box.PokemonPC.remove_from_team(host, {"individual_id": "a"})

    for writer in writers.values():
        writer.assert_not_called()
    assert host.refresh_pokemon_grid.call_count == 5  # one retry per attempt
    assert host._toast.call_count == 5
    host._toast.assert_called_with("pc_team_change_failed")
    host._report_team_change.assert_not_called()


def test_party_edit_goes_through_once_the_retry_loads_the_party(pc_box, monkeypatch):
    """A retry that succeeds lets the edit run."""
    TeamChange = sys.modules["Ankimon.functions.team_functions"].TeamChange
    host = _party_state_host(pc_box)
    host._party_load_failed = True

    def reload_ok():
        """Mimic a grid refresh whose party load now works."""
        host._party_load_failed = False

    host.refresh_pokemon_grid.side_effect = reload_ok
    remove = mock.MagicMock(return_value=TeamChange(True, "removed"))
    monkeypatch.setattr(pc_box, "remove_from_party", remove)
    fake_db = mock.MagicMock()
    pc_box._services_obj.db = fake_db

    pc_box.PokemonPC.on_box_drop(host, "a", "party")

    remove.assert_called_once_with(fake_db, "a", host.logger)
    host._toast.assert_not_called()
    host._report_team_change.assert_called_once()


def test_message_lookup_failure_does_not_hide_the_edit_result(pc_box, monkeypatch):
    """A failing name lookup yields the stand-in, so the outcome is still reported."""
    TeamChange = sys.modules["Ankimon.functions.team_functions"].TeamChange
    host = _party_state_host(pc_box)
    fake_db = mock.MagicMock()
    fake_db.get_pokemon.side_effect = RuntimeError("database is locked")
    pc_box._services_obj.db = fake_db
    result = TeamChange(False, "db_error")
    monkeypatch.setattr(pc_box, "remove_from_party", mock.MagicMock(return_value=result))

    assert host._record_for_message("a") == {"individual_id": "a", "name": "???"}
    pc_box.PokemonPC.on_box_drop(host, "a", "party")

    host._report_team_change.assert_called_once_with(
        result, {"individual_id": "a", "name": "???"}
    )


def test_party_slots_are_locked_while_the_party_is_unloaded(pc_box, qapp):
    """Slots of an unreadable party render empty and disabled, then unlock again."""
    host = _host(pc_box, [_member("p")])
    host._build_party_panel()
    host._party_members = []
    host._party_load_failed = True
    host.refresh_party_panel()
    assert all(not slot.isEnabled() for slot in host.party_slots)
    assert all(slot._member is None for slot in host.party_slots)

    host._party_members = [_member("p")]
    host._party_load_failed = False
    host.refresh_party_panel()
    assert all(slot.isEnabled() for slot in host.party_slots)
    assert host.party_slots[0]._individual_id == "p"


def test_an_unreadable_member_is_never_a_blank_compact_tile(pc_box, qapp):
    """Without a picture the compact tile shows the name, also with sprites on."""
    broken = {"individual_id": "x", "name": "???", "level": "?", "unreadable": True}
    host = _host(pc_box, [broken])
    host.show_sprites_across_ankimon = True
    host._build_party_panel()
    host.refresh_party_panel()
    host._set_party_compact(True)
    slot = host.party_slots[0]
    assert slot._has_sprite is False
    assert not slot._name_label.isHidden() and slot._name_label.text() == "???"
    assert slot._sprite_holder.isHidden()


def test_a_member_with_a_numeric_id_ignores_a_drop_on_itself(pc_box, qapp):
    """Migrated records can hold a number, but a drag always carries text."""
    host = _host(pc_box, [_member(42), _member("b")])
    host._build_party_panel()
    host.refresh_party_panel()
    assert not _Drop(pc_box, "42", "party", "enter").send(host.party_slots[0])
    assert _Drop(pc_box, "42", "party", "enter").send(host.party_slots[1])


def test_a_drop_names_the_pokemon_the_player_saw(pc_box, qapp):
    """The occupant is taken when the drop is made, not when it is handled."""
    host = _host(pc_box, [_member("a"), _member("b")])
    host._build_party_panel()
    host.refresh_party_panel()
    assert _Drop(pc_box, "boxed", "box").send(host.party_slots[1])
    host._party_members = [_member("b"), _member("c")]  # changed before the handler runs
    host.refresh_party_panel()
    qapp.processEvents()
    host.on_party_slot_drop.assert_called_once_with(1, "boxed", "box", "b")


def test_party_sprites_get_the_pokemons_own_record(pc_box, monkeypatch):
    """As in the box grid, so that a Spinda keeps its own spots."""
    seen = []
    monkeypatch.setattr(pc_box, "get_sprite_path", lambda *a, **k: seen.append(a) or "")
    member = _member("a", name="spinda")
    host = _host(pc_box, [member])
    host.show_sprites_across_ankimon = True
    host._build_party_panel()
    host.refresh_party_panel()
    assert seen[-1][-1] is member


def test_a_missing_animation_leaves_the_name_on_a_compact_tile(pc_box, qapp, monkeypatch):
    """An animated sprite that cannot be opened counts as no picture."""
    monkeypatch.setattr(pc_box, "get_sprite_path", lambda *a, **k: "/nonexistent/x.gif")
    host = _host(pc_box, [_member("a", name="eevee")])
    host.show_sprites_across_ankimon = host.gif_in_collection = True
    host._build_party_panel()
    host.refresh_party_panel()
    host._set_party_compact(True)
    slot = host.party_slots[0]
    assert slot._has_sprite is False and not slot._name_label.isHidden()


def test_an_unloaded_party_does_not_read_as_empty(pc_box, qapp):
    """The slots say that the party could not be loaded, in both layouts."""
    host = _host(pc_box, [])
    host._build_party_panel()
    host._party_load_failed = True
    host.refresh_party_panel()
    empty = host.translator.translate("pc_party_empty_slot")
    failed = host.translator.translate("pc_party_load_failed")
    for compact in (False, True, False):
        host._set_party_compact(compact)
        for slot in host.party_slots:
            assert slot._name_label.text() != empty
            assert failed in slot.toolTip()


def test_a_nickname_is_never_read_as_html(pc_box):
    """Neither in the message after an edit nor in the slot itself."""
    pc_box.PokemonPC._toast(mock.MagicMock(), "<b>x</b> joined")
    assert pc_box.tooltip.call_args.args[0] == "&lt;b&gt;x&lt;/b&gt; joined"
