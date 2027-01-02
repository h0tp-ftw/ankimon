"""Characterization tests for the profile-close cache-clear hook (F20).

Pins the two contracts of the ported scaffolding without Qt:

* ``_on_profile_close()`` drops the three in-memory performance caches
  (pokedex / learnset / encounter), and the session's benched statuses, and never lets an exception escape onto
  Anki's ``profile_will_close`` hook chain.
* The close handler is registered *idempotently*. Its registration record
  lives on the services registry, so neither a second ``register_profile_hooks``
  call nor a re-execution of the module (an add-on reload: new function objects,
  surviving registry) can stack a second copy onto
  ``gui_hooks.profile_will_close``.

House pattern (same as tests/test_reload_safe_singletons.py): stub ``aqt`` +
the heavy sibling modules in ``sys.modules``, exec the REAL profile_hooks.py
under its dotted name, and give it a FRESH real ``services`` registry per test
so the module-level record cannot leak between tests. ``gui_hooks`` hooks are
plain lists — ``.append`` / ``.remove`` behave exactly like the aqt hook API
this code uses, and an unmatched remove would fail loudly.
"""

import importlib.util
import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

_src = __import__("pathlib").Path(__file__).parent.parent / "src"


def _stub_module(name, **attrs):
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _fresh_services(monkeypatch):
    """Exec a fresh, REAL services registry (isolated from other tests)."""
    services_spec = importlib.util.spec_from_file_location(
        "Ankimon.services", _src / "Ankimon" / "services.py"
    )
    services_mod = importlib.util.module_from_spec(services_spec)
    monkeypatch.setitem(sys.modules, "Ankimon.services", services_mod)
    services_spec.loader.exec_module(services_mod)
    return services_mod.services


def _fresh_gui_hooks():
    """gui_hooks stub: plain lists, so an unmatched remove() fails loudly."""
    return SimpleNamespace(
        profile_did_open=[], profile_will_close=[], state_did_change=[]
    )


def _exec_profile_hooks(monkeypatch, gui_hooks):
    """Exec the real profile_hooks.py against stubbed siblings. Each call
    returns a FRESH module object (fresh handler functions) — exactly what an
    add-on reload produces — while ``Ankimon.services`` is left to the caller.

    The ``clear_*`` callables are separate MagicMocks so a test can assert
    each was called (and so encounter_functions' real pokedex.json import-time
    IO is never triggered).

    Every name profile_hooks imports has to appear on the stub below, or the
    exec fails with ImportError before a single assertion runs."""
    clear_pokedex = MagicMock(name="clear_pokedex_caches")
    clear_learnset = MagicMock(name="clear_learnset_cache")
    clear_encounter = MagicMock(name="clear_encounter_cache")
    clear_auto_battle = MagicMock(name="clear_auto_battle_override")
    warm_evolution = MagicMock(name="warm_evolution_caches", return_value=507)
    clear_utils = MagicMock(name="clear_utils_caches")
    clear_statuses = MagicMock(name="clear_session_statuses")

    monkeypatch.setitem(
        sys.modules,
        "anki.hooks",
        _stub_module("anki.hooks", addHook=lambda *a, **k: None),
    )
    monkeypatch.setitem(
        sys.modules,
        "aqt",
        _stub_module("aqt", gui_hooks=gui_hooks, mw=SimpleNamespace()),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.singletons",
        _stub_module(
            "Ankimon.singletons",
            settings_obj=MagicMock(name="settings_obj"),
            logger=MagicMock(name="logger"),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.utils",
        _stub_module(
            "Ankimon.utils",
            test_online_connectivity=lambda: False,
            clear_utils_caches=clear_utils,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.ankimon_sync",
        _stub_module(
            "Ankimon.pyobj.ankimon_sync",
            setup_ankimon_sync_hooks=MagicMock(),
            schedule_mobile_sync=MagicMock(),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.save_transfer",
        _stub_module(
            "Ankimon.pyobj.save_transfer",
            register_media_migration_hooks=MagicMock(),
            guard_media_saves_now=MagicMock(),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.tip_of_the_day",
        _stub_module("Ankimon.pyobj.tip_of_the_day", show_tip_of_the_day=MagicMock()),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.monthly_challenge.monthly_challenge_window.monthly_challenge",
        _stub_module(
            "Ankimon.monthly_challenge.monthly_challenge_window.monthly_challenge",
            check_and_award_monthly_pokemon=MagicMock(),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.error_handler",
        _stub_module(
            "Ankimon.pyobj.error_handler", show_warning_with_traceback=MagicMock()
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.pokedex_functions",
        _stub_module(
            "Ankimon.functions.pokedex_functions",
            clear_pokedex_caches=clear_pokedex,
            warm_evolution_caches=warm_evolution,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.learnset_retrieval",
        _stub_module(
            "Ankimon.functions.learnset_retrieval", clear_learnset_cache=clear_learnset
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.encounter_functions",
        _stub_module(
            "Ankimon.functions.encounter_functions",
            clear_encounter_cache=clear_encounter,
            clear_auto_battle_override=clear_auto_battle,
        ),
    )

    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.pokemon_obj",
        _stub_module(
            "Ankimon.pyobj.pokemon_obj", clear_session_statuses=clear_statuses
        ),
    )

    spec = importlib.util.spec_from_file_location(
        "Ankimon.profile_hooks", _src / "Ankimon" / "profile_hooks.py"
    )
    profile_hooks = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "Ankimon.profile_hooks", profile_hooks)
    spec.loader.exec_module(profile_hooks)
    profile_hooks._clears = (
        clear_pokedex,
        clear_learnset,
        clear_encounter,
        clear_auto_battle,
        clear_utils,
        clear_statuses,
    )
    profile_hooks._warm = warm_evolution
    return profile_hooks


def _register(profile_hooks):
    profile_hooks.register_profile_hooks(
        online_connectivity=False,
        backup_manager=MagicMock(on_anki_close=MagicMock()),
        CatchPokemonHook=MagicMock(),
        DefeatPokemonHook=MagicMock(),
        add_catch_pokemon_hook=MagicMock(),
        add_defeat_pokemon_hook=MagicMock(),
        collected_pokemon_ids=set(),
    )


def test_on_profile_close_clears_all_caches(monkeypatch):
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)
    # The next profile can follow another update channel.
    clear_waiting = MagicMock(name="clear_waiting")
    monkeypatch.setattr(profile_hooks, "clear_waiting", clear_waiting)

    profile_hooks._on_profile_close()

    clear_waiting.assert_called_once_with()
    profile_hooks._clears[0].assert_called_once_with(preserve_evolution=True)
    for clear in profile_hooks._clears[1:-1]:
        clear.assert_called_once_with()
    profile_hooks._clears[-1].assert_called_once_with(
        getattr(profile_hooks.services, "main_pokemon", None)
    )


def test_on_profile_close_swallows_clear_errors(monkeypatch):
    """A cache-clear failure must not propagate onto the profile-close chain."""
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)
    profile_hooks._clears[0].side_effect = RuntimeError("boom")

    # Must not raise.
    profile_hooks._on_profile_close()


def test_on_profile_close_ends_statuses_even_if_a_cache_clear_fails(monkeypatch):
    """A benched status must not survive the close because an unrelated cache
    clear raised first."""
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)
    profile_hooks._clears[0].side_effect = RuntimeError("boom")

    profile_hooks._on_profile_close()

    profile_hooks._clears[-1].assert_called_once()


def test_on_profile_close_swallows_a_status_clear_error(monkeypatch):
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)
    profile_hooks._clears[-1].side_effect = RuntimeError("boom")

    profile_hooks._on_profile_close()  # must not raise


def test_cache_clear_hook_registered_once(monkeypatch):
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)

    _register(profile_hooks)

    assert gui_hooks.profile_will_close.count(profile_hooks._on_profile_close) == 1


def test_cache_clear_hook_idempotent_on_repeat_register(monkeypatch):
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)

    _register(profile_hooks)
    _register(profile_hooks)

    assert gui_hooks.profile_will_close.count(profile_hooks._on_profile_close) == 1


def test_cache_clear_hook_idempotent_on_module_reexec(monkeypatch):
    """The F31 failure this guards: re-executing profile_hooks (an add-on
    reload) creates a NEW ``_on_profile_close`` object, so a module-level flag
    would reset and remove-by-identity would miss the old handler. The
    registry-stored record must swap the handler instead of stacking a copy."""
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()

    mod1 = _exec_profile_hooks(monkeypatch, gui_hooks)
    _register(mod1)

    # Reload: fresh module + functions, same gui_hooks, surviving registry.
    mod2 = _exec_profile_hooks(monkeypatch, gui_hooks)
    assert mod2._on_profile_close is not mod1._on_profile_close
    _register(mod2)

    assert gui_hooks.profile_will_close.count(mod2._on_profile_close) == 1
    assert mod1._on_profile_close not in gui_hooks.profile_will_close
    # The end of a review brings the shop news that waited for it, once.
    assert len(gui_hooks.state_did_change) == 1


# --- Mobile-review sync wiring (decoupling fix) ------------------------------
# The profile_did_open handler must register the post-sync hook SYNCHRONOUSLY
# and UNCONDITIONALLY, so mobile-review detection is live for every user. It was
# once gated behind the misc.ankiweb_sync file-sync toggle (default False),
# which meant a mid-session sync never turned phone reviews into battles (#586).
# That toggle, and the file-sync it gated, have since been removed entirely —
# so these tests now assert registration under the SHIPPED configuration, with
# no toggle available to mask a re-gating regression.


class _Future:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value


def _fire_profile_did_open(
    monkeypatch,
    *,
    mobile_enabled=True,
    warm_error=None,
    record=None,
    dispatch_error=None,
):
    """Register hooks, then fire the profile_did_open handler with the given
    settings. ``dispatch_error`` makes ``mw.taskman.run_in_background`` raise
    it instead of running the task.

    Returns ``(profile_hooks, stubbed ankimon_sync, stubbed save_transfer)`` —
    the third is what lets a caller assert on the media-migration registration
    without reaching into sys.modules itself."""
    _fresh_services(monkeypatch)
    gui_hooks = _fresh_gui_hooks()
    profile_hooks = _exec_profile_hooks(monkeypatch, gui_hooks)
    if warm_error is not None:
        profile_hooks._warm.side_effect = warm_error
    if record is not None:
        # side_effect rather than replacement: profile_hooks binds these names
        # at import time, so the mock objects themselves have to stay.
        for module_name, attribute in (
            ("Ankimon.pyobj.save_transfer", "guard_media_saves_now"),
            ("Ankimon.pyobj.tip_of_the_day", "show_tip_of_the_day"),
            ("Ankimon.pyobj.save_transfer", "register_media_migration_hooks"),
        ):
            mock = getattr(sys.modules[module_name], attribute)
            mock.side_effect = (lambda name: lambda *a, **k: record.append(name))(
                attribute
            )

    def _get(key, default=None):
        return {
            "mobile.enabled": mobile_enabled,
        }.get(key, default)

    profile_hooks.settings_obj.get.side_effect = _get

    # Run the backgrounded connectivity task synchronously so on_done executes.
    def _run_in_background(task, on_done=None):
        if dispatch_error is not None:
            raise dispatch_error
        value = task()
        if on_done is not None:
            on_done(_Future(value))

    profile_hooks.mw.taskman = SimpleNamespace(run_in_background=_run_in_background)

    _register(profile_hooks)
    handler = gui_hooks.profile_did_open[0]
    handler()

    sync_mod = sys.modules["Ankimon.pyobj.ankimon_sync"]
    transfer_mod = sys.modules["Ankimon.pyobj.save_transfer"]
    return profile_hooks, sync_mod, transfer_mod


def test_mobile_sync_hook_registered_with_shipped_defaults(monkeypatch):
    """Regression guard for #586, restated for the post-removal world.

    Mobile-review detection must be wired for a default user. It previously
    returned early on a False misc.ankiweb_sync, so a mid-session sync never
    turned phone reviews into battles. There is no longer any setting that could
    gate it, and this asserts that under the shipped configuration."""
    _, sync_mod, _ = _fire_profile_did_open(monkeypatch)

    sync_mod.setup_ankimon_sync_hooks.assert_called_once()


def test_media_migration_hooks_registered_on_profile_open(monkeypatch):
    """The cleanup after the file-sync removal must be wired up. Registration —
    not a bare one-shot call — because Anki fires profile_did_open one line
    before it starts its own sync (aqt/main.py:568-569), so the scan also has to
    run again once a media sync has actually delivered something."""
    _, _, transfer_mod = _fire_profile_did_open(monkeypatch)

    transfer_mod.register_media_migration_hooks.assert_called_once()
    transfer_mod.guard_media_saves_now.assert_called_once()


def test_the_media_guard_precedes_every_dialog_and_the_scan_follows_them(monkeypatch):
    """A modal spins a nested event loop, which delivers taskman callbacks.

    So the scan must be dispatched with nothing left in this handler that can
    pump the loop -- otherwise its completion runs re-entrantly inside a dialog,
    and the rescue it may offer reaches close_anki while Anki's loadProfile is
    still on the stack. The guard is the opposite case: it has to be up before
    the first of those dialogs, so it is called separately, first.
    """
    order = []
    profile_hooks, _, transfer_mod = _fire_profile_did_open(
        monkeypatch,
        record=order,
    )

    assert order, "no ordered calls were recorded"
    assert order[0] == "guard_media_saves_now"
    assert order[-1] == "register_media_migration_hooks"
    assert "show_tip_of_the_day" in order
    assert order.index("guard_media_saves_now") < order.index("show_tip_of_the_day")
    assert order.index("show_tip_of_the_day") < order.index(
        "register_media_migration_hooks"
    )


def test_a_refused_connectivity_dispatch_still_reaches_the_media_migration(monkeypatch):
    """The guard is armed at the top and only the media migration releases it.

    The connectivity check is dispatched between the two, and the task manager
    raises when its executor refuses work. Escaping there left media sync paused
    for the session with no scan and no retry hook.
    """
    profile_hooks, _, transfer_mod = _fire_profile_did_open(
        monkeypatch, dispatch_error=RuntimeError("executor unavailable")
    )

    transfer_mod.guard_media_saves_now.assert_called_once()
    transfer_mod.register_media_migration_hooks.assert_called_once()
    profile_hooks.logger.log.assert_any_call(
        "error", "Could not schedule connectivity check: executor unavailable"
    )


def test_profile_open_does_not_reparse_bundled_evolution_data(monkeypatch):
    profile_hooks, _, _ = _fire_profile_did_open(monkeypatch)

    # The profile-close hook preserves the startup-warmed evolution table.
    # Opening another profile must not parse it on the GUI thread again.
    profile_hooks._warm.assert_not_called()


def test_connectivity_completions_belong_to_the_opening_collection(monkeypatch):
    _fresh_services(monkeypatch)
    hooks = _exec_profile_hooks(monkeypatch, _fresh_gui_hooks())
    hooks.settings_obj.get.side_effect = lambda key, default=None: False
    queued = []
    hooks.mw.taskman = SimpleNamespace(
        run_in_background=lambda task, done=None: queued.append(done)
    )
    hooks.mw.col = object()
    handler = hooks._on_profile_did_open(True)
    handler()
    old_done = queued.pop()
    hooks.mw.col = object()
    handler()
    new_done = queued.pop()
    old_done(_Future(True))
    hooks.check_and_award_monthly_pokemon.assert_not_called()
    new_done(_Future(True))
    hooks.check_and_award_monthly_pokemon.assert_called_once_with(hooks.logger)
    hooks.mw.col = None
    new_done(_Future(True))
    hooks.check_and_award_monthly_pokemon.assert_called_once()
