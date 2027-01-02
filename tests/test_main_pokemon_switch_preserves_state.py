"""Regression tests for ``pyobj/collection_dialog.py::MainPokemon`` (switch state).

Switching the main Pokemon used to rebuild the incoming Pokemon with a freshly
computed *max* HP stat and to drop ``nature`` / ``evolution_rejected`` on the
floor.  Because the rebuilt object is then written straight back with
``db.save_main_pokemon(main_pokemon.to_dict())``, the silent full-heal and the
reset nature were *persisted* -- a free full restore on every PC-box swap.
These pin the persisted round-trip, not just the in-memory object.

``collection_dialog.py`` is loaded in isolation with its module-level Qt/aqt and
sibling-window dependencies stubbed, except that the *real* ``pokemon_obj`` is
installed because ``PokemonObject``'s HP normalisation is exactly what is under
test.  Runs Qt-free in the Tier-1 env.
"""

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_SRC = Path(__file__).resolve().parent.parent / "src"
_MODULE_NAME = "Ankimon.pyobj.collection_dialog"

# A Pokemon whose max HP is comfortably above the fixtures' wounded HP, so a
# silent full-heal is unmistakable.
_BASE_STATS = {"hp": 106, "atk": 110, "def": 90, "spa": 154, "spd": 90, "spe": 130}


class _MockResources:
    """Path-returning stand-in for ``Ankimon.resources`` (any attr -> /tmp/<name>)."""

    pokedex_path = _SRC / "Ankimon" / "data_files" / "pokedex.json"

    def __getattr__(self, name):
        return Path("/tmp") / name


class _FakeDB:
    """The ``mw.ankimon_db`` seam, recording what MainPokemon persists."""

    def __init__(self, existing_main=None):
        self._main = existing_main
        self.saved_main = []
        self.saved_party = []

    def get_main_pokemon(self):
        return self._main

    def save_main_pokemon(self, data):
        self._main = data
        self.saved_main.append(data)
        return True

    def save_pokemon(self, data):
        self.saved_party.append(data)
        return True

    def update_pokemon_current_hp(self, individual_id, hp, wait_ms=0):
        assert self._main["individual_id"] == individual_id
        self._main = {**self._main, "current_hp": hp}
        self.saved_party.append(dict(self._main))
        return True


def _make_module(name, **attrs):
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _force_load(name, filepath):
    spec = importlib.util.spec_from_file_location(name, filepath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def collection_dialog():
    """Load ``collection_dialog.py`` with a stubbed runtime + the real PokemonObject."""
    parent_pkgs = ("Ankimon", "Ankimon.functions", "Ankimon.pyobj")

    class _Stub:
        def __init__(self, *a, **k):
            pass

    # to_dict() lazily computes CP via ``..business``; a functional stub keeps the
    # round-trip cheap and independent of the CP formula.
    business = MagicMock()
    business.pokemon_go_raw_stats.return_value = (100, 100, 100)
    business.calculate_pokemon_go_cp.return_value = 500

    # Only this. A switch must never build a window.
    singletons = _make_module("Ankimon.singletons", notify_stats_changed=MagicMock())

    to_install = {
        # Qt/aqt runtime: MagicMock modules satisfy `from PyQt6.QtWidgets import *`
        # and `from aqt import mw` without a real Anki or a QApplication.
        "aqt": _make_module("aqt", mw=MagicMock(name="mw")),
        "aqt.utils": MagicMock(),
        "PyQt6": MagicMock(),
        "PyQt6.QtWidgets": MagicMock(),
        "PyQt6.QtGui": MagicMock(),
        "PyQt6.QtCore": MagicMock(),
        # Sibling windows/services touched only by the type hints.
        "Ankimon.pyobj.error_handler": _make_module(
            "Ankimon.pyobj.error_handler", show_warning_with_traceback=MagicMock()
        ),
        "Ankimon.pyobj.InfoLogger": _make_module(
            "Ankimon.pyobj.InfoLogger", ShowInfoLogger=_Stub
        ),
        "Ankimon.pyobj.translator": _make_module(
            "Ankimon.pyobj.translator", Translator=_Stub
        ),
        "Ankimon.pyobj.test_window": _make_module(
            "Ankimon.pyobj.test_window", TestWindow=_Stub
        ),
        "Ankimon.pyobj.reviewer_obj": _make_module(
            "Ankimon.pyobj.reviewer_obj", Reviewer_Manager=_Stub
        ),
        "Ankimon.functions.pokedex_functions": _make_module(
            "Ankimon.functions.pokedex_functions",
            search_pokedex_by_id=lambda pkmn_id: "mewtwo",
            search_pokedex=lambda name, key: dict(_BASE_STATS),
            saved_pokemon_name=lambda record: (
                record["nickname"] or str(record["name"]).capitalize()
            ),
            add_form_to_name=lambda name, pkmn_id: name,
        ),
        # Imported (unused) at the top of MainPokemon's body.
        "Ankimon.functions.migration": _make_module(
            "Ankimon.functions.migration", migrate_starter_individual_id=MagicMock()
        ),
        "Ankimon.battle_loop": _make_module(
            "Ankimon.battle_loop",
            _main_faint_pending_for=MagicMock(return_value=False),
            _cancel_main_faint_deferral=MagicMock(),
            mark_swap_turn_lost=MagicMock(),
            outgoing_hp_for_swap=lambda pokemon: pokemon.current_hp,
            publish_active_hp=MagicMock(),
        ),
        # Imported at the very END of MainPokemon's body.
        "Ankimon.singletons": singletons,
        "Ankimon.business": business,
        "Ankimon.resources": _MockResources(),
        _MODULE_NAME: None,
        "Ankimon.pyobj.pokemon_obj": None,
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

    try:
        # The real PokemonObject -- its HP normalisation is the subject.
        pokemon_obj = _force_load(
            "Ankimon.pyobj.pokemon_obj", _SRC / "Ankimon" / "pyobj" / "pokemon_obj.py"
        )
        module = _force_load(
            _MODULE_NAME, _SRC / "Ankimon" / "pyobj" / "collection_dialog.py"
        )
        module._PokemonObject = pokemon_obj.PokemonObject
        module._singletons = singletons
        # A private registry per test, so the DB a test installs never reaches
        # the shared ``services`` other suites read.
        module.services = types.SimpleNamespace(db=None, settings=module.services.settings)
        yield module
    finally:
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val


def _stored_pokemon(**overrides):
    """A PC-box row for the *incoming* main, wounded and mid-evolution-refusal."""
    row = {
        "id": 150,
        "name": "mewtwo",
        "nickname": "",
        "level": 50,
        "ability": "Pressure",
        "type": ["Psychic"],
        "gender": "N",
        "growth_rate": "slow",
        "base_experience": 306,
        "attacks": ["psychic"],
        "ev": {k: 0 for k in _BASE_STATS},
        "iv": {k: 31 for k in _BASE_STATS},
        "nature": "adamant",
        "hp": 7,
        "current_hp": 7,
        "evolution_rejected": True,
        "everstone": False,
        "shiny": False,
        "individual_id": "incoming-uuid",
        "xp": 120,
        "friendship": 70,
        "pokemon_defeated": 3,
        "tier": "Legendary",
        "captured_date": None,
        "is_favorite": False,
        "held_item": None,
    }
    row.update(overrides)
    return row


def _call(module, stored, db=None):
    """Drive MainPokemon against stubbed collaborators; return (main, db)."""
    PokemonObject = module._PokemonObject
    outgoing = PokemonObject(
        name="pikachu", id=25, shiny=False, level=5, ability="Static",
        type=["Electric"], gender="M", growth_rate="medium", captured_date=None,
        tier="Normal", individual_id="outgoing-uuid", base_stats=dict(_BASE_STATS),
    )
    db = db or _FakeDB(existing_main=outgoing.to_dict())
    module.services.db = db

    logger = MagicMock()
    translator = MagicMock()
    translator.translate.return_value = "picked"
    reviewer_obj = MagicMock()
    test_window = MagicMock()
    test_window.isVisible.return_value = False

    result = module.MainPokemon(
        stored, outgoing, logger, translator, reviewer_obj, test_window
    )
    assert result == {"ok": True, "message": "picked"}
    logger.log_and_showinfo.assert_not_called()  # The caller shows the message.
    return outgoing, db


def test_switch_stantlers_keeps_each_individuals_saved_uses(
    collection_dialog, tmp_path, monkeypatch
):
    from Ankimon.pyobj.database_manager import AnkimonDB

    path = tmp_path / "stantlers.db"
    db = AnkimonDB(db_path=path)
    collection_dialog.services.db = db
    monkeypatch.setattr(collection_dialog, "search_pokedex_by_id", lambda _: "stantler")
    live = collection_dialog._PokemonObject(
        **_stored_pokemon(id=234, name="stantler", individual_id="first", evo_condition=19),
        base_stats=dict(_BASE_STATS),
    )
    try:
        db.save_main_pokemon(live.to_dict())
        for individual_id, extra in (("second", {"evo_condition": 7}), ("legacy", {})):
            db.save_pokemon(_stored_pokemon(
                id=234, name="stantler", individual_id=individual_id, **extra
            ))
        for individual_id, count in (("second", 7), ("legacy", None), ("first", 19)):
            collection_dialog.MainPokemon(
                db.get_pokemon(individual_id), live, MagicMock(), MagicMock(),
                MagicMock(), MagicMock(),
            )
            assert live.individual_id == individual_id
            assert getattr(live, "evo_condition", None) == count
            db.save_main_pokemon(live.to_dict())
    finally:
        db.close()

    reopened = AnkimonDB(db_path=path)
    try:
        assert reopened.get_main_pokemon()["individual_id"] == "first"
        assert reopened.get_pokemon("first")["evo_condition"] == 19
        assert reopened.get_pokemon("second")["evo_condition"] == 7
        assert "evo_condition" not in reopened.get_pokemon("legacy")
    finally:
        reopened.close()


def test_switching_and_a_restart_keep_the_move_locks(collection_dialog, tmp_path):
    from Ankimon.pyobj.database_manager import AnkimonDB

    path = tmp_path / "locks.db"
    db = AnkimonDB(db_path=path)
    collection_dialog.services.db = db
    change = {"before": ["psychic"], "after": ["psychic", "swift"]}
    fields = {
        "locked": {"locked_moves": ["psychic"], "last_auto_moves": change},
        "unlocked": {"locked_moves": []},
        "older": {},
    }
    live = collection_dialog._PokemonObject(
        **_stored_pokemon(individual_id="locked"), base_stats=dict(_BASE_STATS)
    )
    try:
        for individual_id, extra in fields.items():
            db.save_pokemon(_stored_pokemon(
                individual_id=individual_id, attacks=["psychic", "swift"], **extra
            ))
        for individual_id in (*fields, *fields):
            collection_dialog.MainPokemon(
                db.get_pokemon(individual_id), live, MagicMock(), MagicMock(),
                MagicMock(), MagicMock(),
            )
            assert db.get_main_pokemon()["individual_id"] == individual_id
    finally:
        db.close()

    reopened = AnkimonDB(db_path=path)
    try:
        for individual_id, extra in fields.items():
            saved = reopened.get_pokemon(individual_id)
            kept = {k: saved[k] for k in ("locked_moves", "last_auto_moves") if k in saved}
            assert kept == extra
    finally:
        reopened.close()


@pytest.mark.parametrize("gift", [("one", "Oura"), (None, None)])
def test_the_live_pokemon_knows_if_it_is_a_gift(collection_dialog, gift):
    """The HUD shows the name of a gift in purple."""
    record = _stored_pokemon(gift_id=gift[0], gift_from=gift[1])
    main, _db = _call(collection_dialog, record)
    assert (main.gift_id, main.gift_from) == gift


def test_switching_keeps_what_bottle_caps_trained(collection_dialog):
    main, db = _call(collection_dialog, _stored_pokemon(hyper_trained=["spe"]))
    assert main.hyper_trained == ("spe",)
    main, db = _call(collection_dialog, _stored_pokemon())
    assert main.hyper_trained == ()


def test_switch_preserves_wounded_hp(collection_dialog):
    """A wounded Pokemon is not silently full-healed by being made main."""
    main, db = _call(collection_dialog, _stored_pokemon())

    assert main.hp == 7
    assert main.hp != main.max_hp, "the incoming main was full-healed"
    assert db.saved_main, "the new main must be persisted"
    assert db.saved_main[-1]["current_hp"] == 7
    assert "hp" not in db.saved_main[-1]


def test_switch_preserves_nature_and_evolution_rejected(collection_dialog):
    """``nature`` and ``evolution_rejected`` survive the rebuild."""
    main, db = _call(collection_dialog, _stored_pokemon())

    assert main.nature == "adamant"
    assert main.evolution_rejected is True
    assert db.saved_main[-1]["nature"] == "adamant"
    assert db.saved_main[-1]["evolution_rejected"] is True


def test_hp_and_current_hp_stay_consistent(collection_dialog):
    """Both HP fields agree and stay inside the valid range."""
    main, db = _call(collection_dialog, _stored_pokemon())

    assert main.hp == main.current_hp == 7
    assert 0 <= main.hp <= main.max_hp
    saved = db.saved_main[-1]
    assert saved["current_hp"] == main.hp
    assert "hp" not in saved


def test_stale_hp_key_does_not_resurrect_a_full_heal(collection_dialog):
    """``current_hp`` wins over a stale ``hp``.

    ``encounter_functions.save_main_pokemon_progress`` refreshes only
    ``current_hp`` on the main's row after every enemy defeat, leaving ``hp`` at
    whatever it was when the row was last written whole.  Reading ``hp`` first
    would hand that stale full-HP value back, so re-picking the current main as
    main straight after a win would still be a free heal.
    """
    stored = _stored_pokemon(hp=181, current_hp=12)  # stale full HP / fresh live HP
    main, db = _call(collection_dialog, stored)

    assert main.hp == 12, "a stale ``hp`` key full-healed the incoming main"
    assert main.current_hp == 12
    assert db.saved_main[-1]["current_hp"] == 12
    assert "hp" not in db.saved_main[-1]


def test_stone_evolved_record_keeps_its_post_evolution_hp(collection_dialog):
    """``evolution_window`` writes only ``current_hp`` when a Pokemon evolves.

    Its row therefore carries the pre-evolution ``hp`` alongside the correct
    post-evolution ``current_hp``.  Preferring ``hp`` would pin the evolved
    Pokemon at its old, much smaller HP and then persist that.
    """
    stored = _stored_pokemon(hp=5, current_hp=160)
    main, db = _call(collection_dialog, stored)

    assert main.hp == 160
    assert db.saved_main[-1]["current_hp"] == 160
    assert "hp" not in db.saved_main[-1]


def test_persisted_hp_keys_never_disagree(collection_dialog):
    """Whatever the row shape, the round-trip must not write a split record.

    ``to_dict()`` persists only ``current_hp`` so a stale legacy ``hp`` cannot
    disagree with the newly selected main.
    """
    for row in (
        _stored_pokemon(hp=181, current_hp=12),
        _stored_pokemon(hp=5, current_hp=160),
        _stored_pokemon(hp=None, current_hp=9),
        _stored_pokemon(hp=9, current_hp=None),
        _stored_pokemon(hp=0, current_hp=0),
    ):
        main, db = _call(collection_dialog, row)
        saved = db.saved_main[-1]
        assert saved["current_hp"] == main.hp
        assert "hp" not in saved
        assert 0 <= main.hp <= main.max_hp


def test_fainted_pokemon_stays_fainted(collection_dialog):
    """0 HP must survive the switch rather than being read as a falsy miss."""
    main, db = _call(collection_dialog, _stored_pokemon(hp=0, current_hp=0))

    assert main.hp == 0
    assert db.saved_main[-1]["current_hp"] == 0


def test_special_form_does_not_leak_from_the_outgoing_main(collection_dialog):
    """``mega``/``special_form`` are the only fields __init__ drops.

    ``__dict__.update()`` cannot clear an attribute the new object never set, so
    assigning them only when the key is present let the outgoing Pokemon's value
    survive onto the incoming Pokemon -- and get persisted.
    """
    outgoing_kwargs = dict(
        name="pikachu", id=25, shiny=False, level=5, ability="Static",
        type=["Electric"], gender="M", growth_rate="medium", captured_date=None,
        tier="Normal", individual_id="outgoing-uuid", base_stats=dict(_BASE_STATS),
    )
    PokemonObject = collection_dialog._PokemonObject
    outgoing = PokemonObject(**outgoing_kwargs)
    outgoing.mega = True
    outgoing.special_form = "gmax"

    db = _FakeDB(existing_main=outgoing.to_dict())
    collection_dialog.services.db = db
    test_window = MagicMock()
    test_window.isVisible.return_value = False
    stored = _stored_pokemon()
    stored.pop("mega", None)
    stored.pop("special_form", None)

    collection_dialog.MainPokemon(
        stored, outgoing, MagicMock(), MagicMock(), MagicMock(), test_window
    )

    assert outgoing.mega is False, "mega leaked from the outgoing main"
    assert outgoing.special_form is None
    assert db.saved_main[-1]["mega"] is False
    assert db.saved_main[-1]["special_form"] is None


def _pikachu(module):
    return module._PokemonObject(
        name="pikachu", id=25, shiny=False, level=5, ability="Static",
        type=["Electric"], gender="M", growth_rate="medium", captured_date=None,
        tier="Normal", individual_id="outgoing-uuid", base_stats=dict(_BASE_STATS),
    )


@pytest.mark.parametrize("step", ["update_pokemon_current_hp", "save_main_pokemon"])
def test_a_failed_save_cancels_the_switch_and_says_so(collection_dialog, step):
    """Saving the outgoing Pokemon is the only thing preserving its HP.

    A line in the log file is not a report: the switch overwrites the outgoing
    Pokemon's in-memory state a few lines later, so a player who is never told
    cannot know to go and re-check their old main.
    """
    outgoing = _pikachu(collection_dialog)
    db = _FakeDB(existing_main=outgoing.to_dict())
    setattr(db, step, MagicMock(side_effect=RuntimeError("disk on fire")))
    collection_dialog.services.db = db
    logger = MagicMock()

    result = collection_dialog.MainPokemon(
        _stored_pokemon(), outgoing, logger, MagicMock(), MagicMock(), None
    )

    assert result["ok"] is False
    assert "pikachu" in result["message"].lower(), "name who stays active"
    if step == "update_pokemon_current_hp":
        assert "may be lost" in result["message"].lower()
    # The backend exception goes to the log, not into a message for the player.
    assert "disk on fire" not in result["message"].lower()
    logged = " ".join(str(call.args[1]) for call in logger.log.call_args_list)
    assert "disk on fire" in logged, "the exception must still be diagnosable"
    assert not db.saved_main, "the switch must be cancelled when saving fails"
    assert outgoing.individual_id == "outgoing-uuid"


def test_a_pending_faint_explains_why_nothing_happens(collection_dialog):
    sys.modules["Ankimon.battle_loop"]._main_faint_pending_for.return_value = True
    outgoing = _pikachu(collection_dialog)
    db = collection_dialog.services.db = _FakeDB(existing_main=outgoing.to_dict())

    result = collection_dialog.MainPokemon(
        outgoing.to_dict(), outgoing, MagicMock(), MagicMock(), MagicMock(), None
    )

    assert result["ok"] is False and "has fainted" in result["message"]
    assert not db.saved_main and not db.saved_party


def test_missing_hp_falls_back_to_current_hp(collection_dialog):
    """A partially migrated row carrying only ``current_hp`` is not healed."""
    row = _stored_pokemon()
    del row["hp"]
    row["current_hp"] = 9

    main, _db = _call(collection_dialog, row)

    assert main.hp == main.current_hp == 9


@pytest.mark.parametrize("junk", ["", "??", "12.5", {}, [], float("nan"), object()])
def test_malformed_current_hp_falls_back_to_valid_hp(collection_dialog, junk):
    """A corrupted ``current_hp`` must not discard a perfectly good ``hp``.

    Only ``None`` used to fall through to ``hp``.  Anything else -- an empty
    string, a leftover dict, a NaN -- went straight into the constructor, where
    ``PokemonObject._normalize_hp`` cannot parse it either and quietly swaps in
    max HP.  ``db.save_main_pokemon()`` then writes that free full heal over the
    valid HP the row still held, so the corruption is not merely tolerated, it
    is made permanent.  ``update_main_pokemon._normalize_loaded_hp``, which
    reads the same row at the next launch, has always preferred the parseable
    ``hp`` here.
    """
    main, db = _call(collection_dialog, _stored_pokemon(hp=7, current_hp=junk))

    assert main.hp == main.current_hp == 7
    assert main.hp != main.max_hp, "the malformed value triggered a full heal"
    saved = db.saved_main[-1]
    assert saved["current_hp"] == 7
    assert "hp" not in saved


@pytest.mark.parametrize("junk", ["", "??", {}, float("nan")])
def test_malformed_hp_falls_back_to_valid_current_hp(collection_dialog, junk):
    """The fallback runs in both directions: a usable ``current_hp`` still wins."""
    main, db = _call(collection_dialog, _stored_pokemon(hp=junk, current_hp=12))

    assert main.hp == main.current_hp == 12
    assert db.saved_main[-1]["current_hp"] == 12


def test_both_hp_fields_malformed_restores_full_hp(collection_dialog):
    """With no usable value anywhere, full HP is the correct last resort.

    Same final fallback as ``_normalize_loaded_hp``: better a healed Pokemon
    than a crash or a nonsense bar.
    """
    main, db = _call(collection_dialog, _stored_pokemon(hp="??", current_hp="??"))

    assert main.hp == main.current_hp == main.max_hp
    assert db.saved_main[-1]["current_hp"] == main.max_hp


def test_malformed_current_hp_preserves_a_fainted_hp(collection_dialog):
    """``hp`` of 0 is a real answer, not an empty one, when ``current_hp`` is junk."""
    main, db = _call(collection_dialog, _stored_pokemon(hp=0, current_hp="??"))

    assert main.hp == main.current_hp == 0
    assert db.saved_main[-1]["current_hp"] == 0


def test_string_digit_hp_is_accepted(collection_dialog):
    """A stringified number is parseable, so it is used rather than skipped."""
    main, _db = _call(collection_dialog, _stored_pokemon(hp=181, current_hp="9"))

    assert main.hp == main.current_hp == 9


def test_null_nature_falls_back_to_serious(collection_dialog):
    """An explicit null nature must not reach ``get_nature_stat_mult``."""
    main, _db = _call(collection_dialog, _stored_pokemon(nature=None))

    assert main.nature == "serious"
    assert isinstance(main.stats, dict)  # nature maths did not blow up


def test_outgoing_main_is_saved_before_replacement(collection_dialog):
    """The previous main's in-memory state is written to the party first."""
    _main, db = _call(collection_dialog, _stored_pokemon())

    assert [row["individual_id"] for row in db.saved_party] == ["outgoing-uuid"]


def test_the_hud_and_the_open_screen_are_refreshed(collection_dialog):
    """The HUD repaint goes through the guarded ``refresh_hud`` seam, and a screen
    that cannot be refreshed does not undo the switch."""
    notify = collection_dialog._singletons.notify_stats_changed
    for problem in (None, RuntimeError("deleted")):
        notify.reset_mock(side_effect=True)
        notify.side_effect = problem
        outgoing = _pikachu(collection_dialog)
        collection_dialog.services.db = _FakeDB(existing_main=outgoing.to_dict())
        reviewer_obj = MagicMock()

        result = collection_dialog.MainPokemon(
            _stored_pokemon(), outgoing, MagicMock(), MagicMock(), reviewer_obj, None
        )

        assert result["ok"] is True and outgoing.individual_id == "incoming-uuid"
        reviewer_obj.refresh_hud.assert_called_once_with()
        notify.assert_called_once_with()


def test_pc_switch_preserves_newer_stored_attacks_and_metadata(collection_dialog):
    db = _FakeDB(
        existing_main={
            "individual_id": "outgoing-uuid",
            "attacks": ["tackle", "thunderbolt"],
            "custom_metadata": {"retained": True},
        }
    )
    _call(collection_dialog, _stored_pokemon(), db=db)
    assert db.saved_party[0]["attacks"] == ["tackle", "thunderbolt"]
    assert db.saved_party[0]["custom_metadata"] == {"retained": True}


def test_reselect_main_preserves_live_hp_and_refreshes_saved_moves(collection_dialog):
    stored = _stored_pokemon(current_hp=100, hp=100, attacks=["psychic", "recover"])
    main = collection_dialog._PokemonObject(**stored, base_stats=dict(_BASE_STATS))
    main.hp = main.current_hp = 40
    main.attacks = ["psychic"]
    db = _FakeDB(existing_main=dict(stored))
    collection_dialog.services.db = db
    test_window = MagicMock()
    test_window.isVisible.return_value = False

    collection_dialog.MainPokemon(
        stored, main, MagicMock(), MagicMock(), MagicMock(), test_window
    )

    assert main.hp == main.current_hp == 40
    assert db.saved_main[-1]["current_hp"] == 40
    assert main.attacks == ["psychic", "recover"]


def test_pc_switch_costs_the_incoming_pokemon_its_next_attack(collection_dialog):
    """Making another Pokemon main mid-battle arms the lost-turn penalty (#975)."""
    _call(collection_dialog, _stored_pokemon())
    sys.modules["Ankimon.battle_loop"].mark_swap_turn_lost.assert_called_once_with()


def test_pc_switch_gives_the_battle_the_hp_the_pokemon_arrives_with(collection_dialog):
    """Picking the old main straight back returns to a battle that kept its old HP (#975)."""
    main, _ = _call(collection_dialog, _stored_pokemon())
    sys.modules["Ankimon.battle_loop"].publish_active_hp.assert_called_once_with(main)


def test_pc_switch_leaves_the_rest_clock_to_the_save(collection_dialog):
    """A clock started here would replace the stored one and drop rest owed (#975)."""
    _, db = _call(collection_dialog, _stored_pokemon(hp_regen_at=1000.0))
    assert "hp_regen_at" not in db.saved_main[-1]


def _enable_heal_on_swap(module, monkeypatch):
    settings = MagicMock()
    settings.get.side_effect = lambda key, default=None: (
        True if key == "battle.heal_on_swap" else default
    )
    monkeypatch.setattr(module, "services", types.SimpleNamespace(settings=settings))


def test_heal_on_swap_restores_the_incoming_pokemon(collection_dialog, monkeypatch):
    """Classic rule (battle.heal_on_swap): a PC switch fully heals the newcomer."""
    _enable_heal_on_swap(collection_dialog, monkeypatch)

    main, db = _call(collection_dialog, _stored_pokemon())

    assert main.hp == main.current_hp == main.max_hp
    assert db.saved_main[-1]["current_hp"] == main.max_hp


def test_heal_on_swap_does_not_heal_a_reselected_main(collection_dialog, monkeypatch):
    """Picking the Pokemon that is already active is not a swap."""
    _enable_heal_on_swap(collection_dialog, monkeypatch)
    stored = _stored_pokemon()
    main = collection_dialog._PokemonObject(**stored, base_stats=dict(_BASE_STATS))
    assert main.hp == 7
    db = _FakeDB(existing_main=dict(stored))
    collection_dialog.services.db = db
    test_window = MagicMock()
    test_window.isVisible.return_value = False

    collection_dialog.MainPokemon(
        stored, main, MagicMock(), MagicMock(), MagicMock(), test_window
    )

    assert main.hp == main.current_hp == 7
    assert db.saved_main[-1]["current_hp"] == 7


def test_reselecting_the_current_main_does_not_cost_a_turn(collection_dialog):
    stored = _stored_pokemon(current_hp=100, hp=100)
    main = collection_dialog._PokemonObject(**stored, base_stats=dict(_BASE_STATS))
    collection_dialog.services.db = _FakeDB(existing_main=dict(stored))
    test_window = MagicMock()
    test_window.isVisible.return_value = False

    collection_dialog.MainPokemon(
        stored, main, MagicMock(), MagicMock(), MagicMock(), test_window
    )

    sys.modules["Ankimon.battle_loop"].mark_swap_turn_lost.assert_not_called()
    # Its HP did not change either, so the battle has nothing new to learn.
    sys.modules["Ankimon.battle_loop"].publish_active_hp.assert_not_called()


def test_switch_missing_pokedex_species_preserves_name_and_base_stats(
    collection_dialog, monkeypatch
):
    """Switching to a custom/Mariomon Pokémon not in pokedex.json must keep its name and base_stats."""
    monkeypatch.setattr(
        collection_dialog, "search_pokedex_by_id", lambda _: "Pokémon not found"
    )
    looked_up = []

    def _fake_search_pokedex(name, key):
        looked_up.append((name, key))
        return []

    monkeypatch.setattr(collection_dialog, "search_pokedex", _fake_search_pokedex)
    custom_stats = {"hp": 90, "atk": 106, "def": 86, "spa": 55, "spd": 65, "spe": 70}
    stored = _stored_pokemon(
        id=20108,
        name="angrysun",
        base_stats=custom_stats,
        current_hp=120,
        hp=120,
    )

    main, db = _call(collection_dialog, stored)

    assert ("angrysun", "baseStats") in looked_up
    assert main.name == "angrysun"
    assert main.base_stats == custom_stats
    assert main.hp == 120
    assert db.saved_main[-1]["name"] == "angrysun"
    assert db.saved_main[-1]["base_stats"] == custom_stats


def test_switch_missing_pokedex_with_corrupt_base_stats_does_not_crash(
    collection_dialog, monkeypatch
):
    monkeypatch.setattr(
        collection_dialog, "search_pokedex_by_id", lambda _: "Pokémon not found"
    )
    monkeypatch.setattr(collection_dialog, "search_pokedex", lambda _n, _k: [])
    stored = _stored_pokemon(
        id=99999,
        name="unknownmon",
        base_stats={"hp": None},
        current_hp=10,
        hp=10,
    )

    main, db = _call(collection_dialog, stored)

    assert main.name == "unknownmon"
    assert main.base_stats == collection_dialog._PokemonObject._DEFAULT_BASE_STATS
    assert main.max_hp > 0
    assert db.saved_main[-1]["base_stats"] == main.base_stats


def test_a_switch_keeps_each_pokemons_own_status(collection_dialog):
    """The PC box builds the incoming Pokemon from scratch, so the switch has
    to bench the outgoing Pokemon's lasting status and bring back the incoming
    one's, as the reviewer's cycle does."""
    pokemon_obj = sys.modules["Ankimon.pyobj.pokemon_obj"]
    pokemon_obj._benched_statuses.clear()
    PokemonObject = collection_dialog._PokemonObject
    live = PokemonObject(
        name="pikachu", id=25, shiny=False, level=5, ability="Static",
        type=["Electric"], gender="M", growth_rate="medium", captured_date=None,
        tier="Normal", individual_id="outgoing-uuid", base_stats=dict(_BASE_STATS),
    )
    live.battle_status = "psn"
    outgoing_row = live.to_dict()
    db = _FakeDB(existing_main=outgoing_row)
    collection_dialog.services.db = db
    picks = MagicMock(), MagicMock(), MagicMock(), MagicMock()

    def pick(row):
        db._main = {**db._main, "individual_id": live.individual_id}
        collection_dialog.MainPokemon(row, live, *picks)

    pick(_stored_pokemon())
    assert live.individual_id == "incoming-uuid"
    assert live.battle_status == "fighting"  # the poison stayed with Pikachu

    live.battle_status = "par"
    pick(_stored_pokemon(individual_id="incoming-uuid"))  # re-selecting it
    assert live.battle_status == "par"

    pick({**outgoing_row, "id": 150, "name": "mewtwo"})
    assert live.individual_id == "outgoing-uuid"
    assert live.battle_status == "psn"  # and came back with it
    pick(_stored_pokemon())
    assert live.battle_status == "par"
