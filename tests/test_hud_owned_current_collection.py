"""Regression tests for Issue #1010: gui.hud_owned_indicator tracks current collection.

Exercises the real SQLite ``AnkimonDB`` and real ``Reviewer_Manager.update_life_bar``
headless (no Qt / Anki) to verify:
- Catching a species marks it owned; releasing the only copy clears it while
  historical ``get_caught_ids()`` still retains the species.
- Duplicate copies keep the species owned until the last copy is released.
- Evolving the only copy shifts ownership from pre-evo ID to evolved ID.
- Trading away the only copy (``replace_pokemon``) shifts ownership to the incoming ID.
- Exact species/form IDs are kept distinct (e.g., 25 vs 26 vs 10034).
- ``get_all_pokemon_ids()`` caches a ``frozenset`` in memory, returns fresh mutable
  copies, and invalidates via ``_clear_reviewer_ownership_cache()`` on mutations
  (including ``consume_item_and_save_main_pokemon``).
- ``Reviewer_Manager.update_life_bar`` renders/clears ``owned-indicator-badge``
  immediately on DB mutation without a restart.
"""

import importlib.util
import json
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

_SRC = Path(__file__).parent.parent / "src"


def _ensure_pkg(name: str, path: Path) -> types.ModuleType:
    mod = sys.modules.get(name)
    if mod is None or not hasattr(mod, "__path__"):
        mod = types.ModuleType(name)
        mod.__path__ = [str(path)]
        mod.__package__ = name
        sys.modules[name] = mod
    return mod


def _load_file_module(name: str, rel_path: str) -> types.ModuleType:
    path = _SRC / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = name.rpartition(".")[0]
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_pokemon(individual_id: str, species_id: int, name: str = "Pikachu") -> dict:
    return {
        "individual_id": individual_id,
        "id": species_id,
        "name": name,
        "level": 10,
        "xp": 0,
        "current_hp": 35,
        "max_hp": 35,
        "shiny": False,
        "base_stats": {"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90},
        "iv": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "attacks": ["Tackle"],
    }


class _FakeSettings:
    def __init__(self, overrides=None):
        self.values = {
            "gui.show_mainpkmn_in_reviewer": 0,
            "gui.reviewer_image_gif": False,
            "gui.hud_player_sprite": True,
            "gui.hud_enemy_sprite": True,
            "gui.hud_xp_bar": True,
            "gui.hud_hp_bars": True,
            "gui.hud_hp_text": True,
            "gui.hud_pokemon_id": True,
            "gui.hud_pokemon_gen": True,
            "gui.hud_pokemon_lvl": True,
            "gui.hud_pokemon_name": True,
            "gui.hud_status_badge": True,
            "gui.hud_owned_indicator": True,
            "gui.hud_enemy_shiny_indicator": True,
            "gui.hud_player_shiny_indicator": True,
            "gui.hud_styling": True,
            "gui.hud_pokemon_gender": False,
            "gui.hud_hidden_on_startup": False,
            "gui.review_hp_bar_thickness": 1,
            "gui.show_sprites_across_ankimon": True,
            "battle.automatic_battle": 0,
            "misc.language": 9,
            "misc.remove_level_cap": False,
        }
        if overrides:
            self.values.update(overrides)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def compute_special_variable(self, name):
        return 0


class _FakePokemon:
    def __init__(self, pid=25, name="Pikachu"):
        self.id = pid
        self.pokedex_id = pid
        self.name = name
        self.display_name = name
        self.hp = 20
        self.current_hp = 20
        self.max_hp = 20
        self.level = 10
        self.xp = 0
        self.shiny = False
        self.gender = "N"
        self.battle_status = "fighting"
        self.generation = 1
        self.growth_rate = "medium"
        self.individual_id = f"ind-{pid}"
        self.stat_stages = {}

    def get_sprite_path(self, side, image_format):
        return f"/tmp/{self.id}.{image_format}"

    def to_engine_format(self):
        return {}


class _FakeReviewerWeb:
    def __init__(self):
        self.evals = []

    def eval(self, js: str):
        self.evals.append(js)


class HudOwnedCurrentCollectionTests(unittest.TestCase):
    def setUp(self):
        self._orig_modules = sys.modules.copy()
        self._tmpdir = tempfile.TemporaryDirectory(prefix="ankimon-hud-owned-")
        self.tmp_path = Path(self._tmpdir.name)
        self.db = None

        try:
            for name in (
                "aqt",
                "aqt.qt",
                "aqt.utils",
                "aqt.reviewer",
                "aqt.gui_hooks",
                "aqt.theme",
                "anki",
                "anki.hooks",
            ):
                sys.modules[name] = MagicMock()

            _ensure_pkg("Ankimon", _SRC / "Ankimon")
            _ensure_pkg("Ankimon.functions", _SRC / "Ankimon" / "functions")
            _ensure_pkg("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj")

            resources = types.ModuleType("Ankimon.resources")
            resources.user_path = self.tmp_path
            resources.addon_package = "ankimon_test"
            for attr in (
                "csv_file_items_cost",
                "mypokemon_path",
                "mainpokemon_path",
                "items_path",
                "badges_path",
                "badgebag_path",
                "team_pokemon_path",
            ):
                setattr(resources, attr, self.tmp_path / attr)
            sys.modules["Ankimon.resources"] = resources

            const_mod = types.ModuleType("Ankimon.const")
            const_mod.status_colors_html = {}
            const_mod.status_names = {}
            sys.modules["Ankimon.const"] = const_mod

            self.fake_services = types.SimpleNamespace(
                db=None,
                reviewer=None,
                settings=_FakeSettings(),
                logger=None,
                achievements=None,
                trainer_card=None,
                main_pokemon=None,
            )
            services_mod = types.ModuleType("Ankimon.services")
            services_mod.services = self.fake_services
            sys.modules["Ankimon.services"] = services_mod

            events_mod = types.ModuleType("Ankimon.events")
            events_mod.events = MagicMock()
            sys.modules["Ankimon.events"] = events_mod

            for sub in (
                "Ankimon.pyobj.pokemon_obj",
                "Ankimon.functions.pokemon_functions",
                "Ankimon.functions.create_css_for_reviewer",
                "Ankimon.functions.pokedex_functions",
                "Ankimon.reviewer_ui",
                "Ankimon.utils",
            ):
                sys.modules[sub] = MagicMock()

            sys.modules["Ankimon.functions.pokedex_functions"].search_pokedex.return_value = {}
            sys.modules["Ankimon.functions.pokedex_functions"].is_valid_base_stats.return_value = True
            sys.modules["Ankimon.utils"].repair_pokemon_tier.return_value = None

            _load_file_module("Ankimon.pixel_theme", "Ankimon/pixel_theme.py")
            _load_file_module(
                "Ankimon.functions.create_gui_functions",
                "Ankimon/functions/create_gui_functions.py",
            )
            self.db_mod = _load_file_module(
                "Ankimon.pyobj.database_manager", "Ankimon/pyobj/database_manager.py"
            )
            self.reviewer_mod = _load_file_module(
                "Ankimon.pyobj.reviewer_obj", "Ankimon/pyobj/reviewer_obj.py"
            )
            _load_file_module("Ankimon.study_day", "Ankimon/study_day.py")
            self.save_sync_mod = _load_file_module(
                "Ankimon.save_sync", "Ankimon/save_sync.py"
            )
            self.mobile_undo_mod = _load_file_module(
                "Ankimon.functions.mobile_undo", "Ankimon/functions/mobile_undo.py"
            )
            self.mobile_sync_mod = _load_file_module(
                "Ankimon.functions.mobile_sync", "Ankimon/functions/mobile_sync.py"
            )
            self.reviewer_mod.create_status_html = lambda *a, **k: ""
            self.reviewer_mod.create_css_for_reviewer = lambda *a, **k: ""
            self.reviewer_mod.find_experience_for_level = lambda *a, **k: 100
            self.reviewer_mod.mw.addonManager.addonFromModule.return_value = "ankimon_test"

            self.db = self.db_mod.AnkimonDB(db_path=self.tmp_path / "ankimon.db")
            self.fake_services.db = self.db
        except BaseException:
            self._cleanup()
            raise

    def _cleanup(self):
        if self.db is not None:
            try:
                self.db.close()
            except Exception:
                pass
            self.db = None
        for key in list(sys.modules):
            if key not in self._orig_modules:
                del sys.modules[key]
        sys.modules.update(self._orig_modules)
        self._tmpdir.cleanup()

    def tearDown(self):
        self._cleanup()

    def _make_manager(self, enemy_id=25, enemy_name="Pikachu"):
        mgr = self.reviewer_mod.Reviewer_Manager(
            _FakeSettings(),
            _FakePokemon(1, "Bulbasaur"),
            _FakePokemon(enemy_id, enemy_name),
            MagicMock(),
        )
        self.fake_services.reviewer = mgr
        reviewer = types.SimpleNamespace(web=_FakeReviewerWeb())
        self.reviewer_mod.mw.reviewer = reviewer
        return mgr, reviewer

    def _has_owned_badge(self, reviewer_web: _FakeReviewerWeb) -> bool:
        combined = "\n".join(reviewer_web.evals)
        return 'id=\\"owned-indicator-badge\\"' in combined or 'id="owned-indicator-badge"' in combined

    def _assert_hud_rendered(self, reviewer_web: _FakeReviewerWeb) -> None:
        self.assertTrue(reviewer_web.evals, "expected HUD repaint JS to be emitted")
        combined = "\n".join(reviewer_web.evals)
        self.assertTrue(
            'id=\\"ankimon-hud\\"' in combined or 'id="ankimon-hud"' in combined,
            f"expected rendered #ankimon-hud markup in evals, got: {combined!r}",
        )

    def _repaint(self, mgr, reviewer) -> bool:
        reviewer.web.evals.clear()
        mgr.update_life_bar(reviewer, 0, 0)
        self._assert_hud_rendered(reviewer.web)
        return self._has_owned_badge(reviewer.web)

    def test_catch_and_release_only_copy_updates_hud_and_keeps_history(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.assertFalse(self._repaint(mgr, reviewer))
        self.assertEqual(mgr._ownership_cache.get(25), False)

        # Catch Pikachu
        pika = _make_pokemon("pika-1", 25, "Pikachu")
        self.assertTrue(self.db.save_pokemon(pika))
        self.assertEqual(mgr._ownership_cache, {})
        self.assertTrue(self._repaint(mgr, reviewer))
        self.assertIn(25, self.db.get_caught_ids())

        # Release the ONLY copy: HUD must clear without restart, history stays.
        self.assertTrue(self.db.delete_pokemon("pika-1"))
        self.assertEqual(mgr._ownership_cache, {})
        self.assertIn(25, self.db.get_caught_ids())
        self.assertNotIn(25, self.db.get_all_pokemon_ids())
        self.assertFalse(self._repaint(mgr, reviewer))

    def test_duplicate_copies_keep_owned_until_last_released(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-2", 25, "Pikachu")))
        self.assertTrue(self._repaint(mgr, reviewer))

        self.assertTrue(self.db.delete_pokemon("pika-1"))
        self.assertTrue(self._repaint(mgr, reviewer))

        self.assertTrue(self.db.delete_pokemon("pika-2"))
        self.assertIn(25, self.db.get_caught_ids())
        self.assertFalse(self._repaint(mgr, reviewer))

    def test_evolving_only_copy_moves_ownership_to_evolved_id(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        pika = _make_pokemon("pika-1", 25, "Pikachu")
        self.assertTrue(self.db.save_main_pokemon(pika))
        self.assertTrue(self._repaint(mgr, reviewer))

        raichu = _make_pokemon("pika-1", 26, "Raichu")
        self.assertTrue(self.db.save_main_pokemon(raichu))
        self.assertIn(25, self.db.get_caught_ids())
        self.assertIn(26, self.db.get_caught_ids())
        self.assertFalse(self._repaint(mgr, reviewer))

        mgr.enemy_pokemon = _FakePokemon(26, "Raichu")
        self.assertTrue(self._repaint(mgr, reviewer))

    def test_trade_replaces_ownership_without_restart(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self._repaint(mgr, reviewer))

        incoming = _make_pokemon("eevee-1", 133, "Eevee")
        self.assertTrue(self.db.replace_pokemon(incoming, "pika-1"))
        self.assertIn(25, self.db.get_caught_ids())
        self.assertIn(133, self.db.get_caught_ids())
        self.assertFalse(self._repaint(mgr, reviewer))

        mgr.enemy_pokemon = _FakePokemon(133, "Eevee")
        self.assertTrue(self._repaint(mgr, reviewer))

    def test_exact_form_ids_remain_distinct(self):
        mgr, reviewer = self._make_manager(enemy_id=10034, enemy_name="Charizard-Mega-X")
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self.db.save_pokemon(_make_pokemon("char-1", 6, "Charizard")))
        self.assertFalse(self._repaint(mgr, reviewer))

        self.assertTrue(
            self.db.save_pokemon(_make_pokemon("megax-1", 10034, "Charizard-Mega-X"))
        )
        self.assertTrue(self._repaint(mgr, reviewer))

        mgr.enemy_pokemon = _FakePokemon(26, "Raichu")
        self.assertFalse(self._repaint(mgr, reviewer))

    def test_get_all_pokemon_ids_caches_and_returns_isolated_copy(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertIsNone(self.db._all_pokemon_ids_cache)

        with patch.object(self.db, "execute", wraps=self.db.execute) as spy:
            first = self.db.get_all_pokemon_ids()
            self.assertEqual(first, {25})
            self.assertEqual(spy.call_count, 1)
            self.assertIsInstance(self.db._all_pokemon_ids_cache, frozenset)

            # Mutating returned set must not corrupt cache.
            first.add(999)
            second = self.db.get_all_pokemon_ids()
            self.assertEqual(second, {25})
            self.assertEqual(spy.call_count, 1)

            # Mutation updates the incremental cache in place with 0 extra scans.
            self.assertTrue(self.db.delete_pokemon("pika-1"))
            self.assertEqual(self.db._all_pokemon_ids_cache, frozenset())
            before_third = spy.call_count
            third = self.db.get_all_pokemon_ids()
            self.assertEqual(third, set())
            self.assertEqual(spy.call_count, before_third)

    def test_consume_item_and_save_main_pokemon_invalidates_cache(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        pika = _make_pokemon("pika-1", 25, "Pikachu")
        self.assertTrue(self.db.save_main_pokemon(pika))
        self.db.add_item("thunder-stone", quantity=1)
        self.assertTrue(self._repaint(mgr, reviewer))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

        raichu = _make_pokemon("pika-1", 26, "Raichu")
        self.assertTrue(self.db.consume_item_and_save_main_pokemon("thunder-stone", raichu))
        self.assertEqual(self.db._all_pokemon_ids_cache, frozenset({26}))
        self.assertEqual(mgr._ownership_cache, {})
        self.assertEqual(self.db.get_all_pokemon_ids(), {26})
        self.assertFalse(self._repaint(mgr, reviewer))

    def test_close_clears_cached_pokemon_ids(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})
        self.assertIsInstance(self.db._all_pokemon_ids_cache, frozenset)
        self.assertTrue(self.db.close())
        self.assertIsNone(self.db._all_pokemon_ids_cache)

    def test_all_pokemon_ids_lock_is_leaf_lock(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        lock = self.db._all_pokemon_ids_lock
        held_during_execute = []
        held_during_invalidate = []

        orig_execute = self.db.execute

        def spy_execute(*args, **kwargs):
            acquired = lock.acquire(blocking=False)
            held_during_execute.append(not acquired)
            if acquired:
                lock.release()
            return orig_execute(*args, **kwargs)

        orig_invalidate = mgr.invalidate_hud_cache

        def spy_invalidate():
            acquired = lock.acquire(blocking=False)
            held_during_invalidate.append(not acquired)
            if acquired:
                lock.release()
            return orig_invalidate()

        with patch.object(self.db, "execute", side_effect=spy_execute), patch.object(
            mgr, "invalidate_hud_cache", side_effect=spy_invalidate
        ):
            self.assertEqual(self.db.get_all_pokemon_ids(), {25})
            self.assertTrue(self.db.delete_pokemon("pika-1"))

        self.assertTrue(held_during_execute)
        self.assertFalse(any(held_during_execute))
        self.assertTrue(held_during_invalidate)
        self.assertFalse(any(held_during_invalidate))

    def test_gen_guard_blocks_stale_in_flight_read_after_invalidation(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        entered_coerce = threading.Event()
        release_coerce = threading.Event()
        orig_coerce = self.db._coerce_pokedex_id_list
        results = {}

        def delayed_coerce(raw):
            res = orig_coerce(raw)
            if 25 in res and not entered_coerce.is_set():
                entered_coerce.set()
                self.assertTrue(release_coerce.wait(timeout=5))
            return res

        def reader():
            results["ids"] = self.db.get_all_pokemon_ids()

        with patch.object(
            self.db_mod,
            "_is_main_thread",
            side_effect=lambda: threading.current_thread() is threading.main_thread(),
        ), patch.object(
            self.db, "_coerce_pokedex_id_list", side_effect=delayed_coerce
        ):
            thread = threading.Thread(target=reader)
            thread.start()
            self.assertTrue(entered_coerce.wait(timeout=5))
            # Delete on the main thread while Thread 1 holds the stale SELECT result.
            self.assertTrue(self.db.delete_pokemon("pika-1"))
            release_coerce.set()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())

        # Thread 1 returned its pre-invalidation snapshot, but must NOT cache it.
        self.assertEqual(results["ids"], {25})
        self.assertIsNone(self.db._all_pokemon_ids_cache)
        self.assertEqual(self.db.get_all_pokemon_ids(), set())

    def test_switch_database_clears_cache_and_reviewer_ownership_cache(self):
        dev_db = self.db_mod.AnkimonDB(db_path=self.tmp_path / "ankimonDEV.db")
        try:
            self.assertTrue(dev_db.save_pokemon(_make_pokemon("eevee-1", 133, "Eevee")))
        finally:
            dev_db.close()

        mgr, reviewer = self._make_manager(enemy_id=25)
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})
        self.assertTrue(self._repaint(mgr, reviewer))
        self.assertEqual(mgr._ownership_cache, {25: True})

        self.assertTrue(self.db.switch_database("ankimonDEV.db"))
        self.assertIsNone(self.db._all_pokemon_ids_cache)
        self.assertEqual(mgr._ownership_cache, {})
        self.assertEqual(self.db.get_all_pokemon_ids(), {133})
        self.assertFalse(self._repaint(mgr, reviewer))

        mgr.enemy_pokemon = _FakePokemon(133, "Eevee")
        self.assertTrue(self._repaint(mgr, reviewer))

    def test_mobile_undo_invalidates_cache_only_on_commit_even_when_not_services_db(self):
        other_db = self.db_mod.AnkimonDB(db_path=self.tmp_path / "other.db")
        try:
            mgr, _ = self._make_manager(enemy_id=25)
            # services.db points to self.db, NOT other_db.
            self.assertIsNot(self.fake_services.db, other_db)
            self.assertTrue(
                other_db.save_pokemon(_make_pokemon("bulba-1", 1, "Bulbasaur"))
            )
            other_db.queue_mobile_battles(
                [{"id": 1001, "cid": 1, "ease": 3, "time": 1000, "type": 1}]
            )
            with self.mobile_sync_mod._mobile_transaction(other_db, kind="catch") as (
                conn,
                capture,
            ):
                capture()
                other_db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu"))
                conn.execute(
                    "UPDATE pending_mobile_battles SET resolved = 1 WHERE revlog_id = 1001"
                )
            row = other_db.execute(
                "SELECT value FROM metadata WHERE key = 'mobile_undo'"
            ).fetchone()
            self.assertIsNotNone(row)
            action = json.loads(row[0])
            self.assertIn("captured_pokemon", action["before"])

            # Warm caches on other_db and reviewer.
            self.assertEqual(other_db.get_all_pokemon_ids(), {1, 25})
            mgr._ownership_cache[25] = True

            # Mismatched action id rolls back/errors: must NOT invalidate caches.
            with self.assertRaises(ValueError):
                self.mobile_undo_mod.undo(other_db, "wrong-action-id")
            self.assertEqual(other_db._all_pokemon_ids_cache, frozenset({1, 25}))
            self.assertEqual(mgr._ownership_cache, {25: True})

            # Valid undo commits restoration and MUST invalidate even when services.db is not other_db.
            with patch.object(
                self.mobile_sync_mod, "_publish_mobile_queue", return_value=None
            ):
                count = self.mobile_undo_mod.undo(other_db, action["id"])
            self.assertEqual(count, 1)
            self.assertIsNone(other_db._all_pokemon_ids_cache)
            self.assertEqual(mgr._ownership_cache, {})
            self.assertEqual(other_db.get_all_pokemon_ids(), {1})
        finally:
            other_db.close()

    def test_mobile_transaction_invalidates_after_commit_and_rollback(self):
        mgr, _ = self._make_manager(enemy_id=25)
        self.assertTrue(self.db.save_pokemon(_make_pokemon("bulba-1", 1, "Bulbasaur")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})

        # Commit path: another thread caches the pre-commit snapshot while the
        # transaction is open (deferred commit). Exiting _mobile_transaction
        # commits and changes db._mobile_action; cache must still be invalidated.
        with patch.object(
            self.db_mod,
            "_is_main_thread",
            side_effect=lambda: threading.current_thread() is threading.main_thread(),
        ):
            with self.mobile_sync_mod._mobile_transaction(self.db, kind="catch") as (
                conn,
                capture,
            ):
                capture()
                self.assertTrue(
                    self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu"))
                )
                stale_snapshot = {}

                def reader():
                    stale_snapshot["ids"] = self.db.get_all_pokemon_ids()

                t = threading.Thread(target=reader)
                t.start()
                t.join(timeout=5)
                self.assertFalse(t.is_alive())
                self.assertEqual(stale_snapshot["ids"], {1})
                self.assertEqual(self.db._all_pokemon_ids_cache, frozenset({1}))
                mgr._ownership_cache[25] = False

            # Even without on_db_work_done running (simulating stale db._mobile_action),
            # _mobile_transaction cleared the cache after commit.
            self.assertIsNone(self.db._all_pokemon_ids_cache)
            self.assertEqual(mgr._ownership_cache, {})
            self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})

            # Rollback path: raising inside _mobile_transaction also clears any
            # stale/uncommitted cache state and preserves the committed collection.
            mgr._ownership_cache[133] = True
            with self.assertRaises(RuntimeError):
                with self.mobile_sync_mod._mobile_transaction(self.db, kind="catch"):
                    self.db.save_pokemon(_make_pokemon("eevee-1", 133, "Eevee"))
                    self.db._all_pokemon_ids_cache = frozenset({1, 25, 133})
                    raise RuntimeError("boom")

            self.assertIsNone(self.db._all_pokemon_ids_cache)
            self.assertEqual(mgr._ownership_cache, {})
            self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})

    def test_coerce_pokedex_id_list_skips_bool_and_overflow(self):
        self.assertEqual(
            self.db_mod.AnkimonDB._coerce_pokedex_id_list(
                [25, "26", True, False, float("inf"), float("-inf"), None, "bad"]
            ),
            [25, 26],
        )

    def test_six_auto_catches_trigger_zero_full_table_scans(self):
        # Warm cache with starter species.
        self.assertTrue(self.db.save_pokemon(_make_pokemon("starter-1", 1, "Bulbasaur")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})

        scans = []
        orig_execute = self.db.execute

        def spy_execute(query, parameters=()):
            normalized = " ".join(str(query).upper().split())
            if "FROM CAPTURED_POKEMON" in normalized and "INDIVIDUAL_ID =" not in normalized:
                scans.append(query)
            return orig_execute(query, parameters)

        with patch.object(self.db, "execute", side_effect=spy_execute):
            catches = [
                ("catch-1", 25, "Pikachu"),
                ("catch-2", 4, "Charmander"),
                ("catch-3", 7, "Squirtle"),
                ("catch-4", 25, "Pikachu"),  # duplicate species
                ("catch-5", 133, "Eevee"),
                ("catch-6", 150, "Mewtwo"),
            ]
            for ind_id, pid, name in catches:
                self.assertTrue(self.db.save_pokemon(_make_pokemon(ind_id, pid, name)))
                self.assertIn(pid, self.db.get_all_pokemon_ids())

        self.assertEqual(scans, [], f"Expected 0 full-table scans, got: {scans}")
        self.assertEqual(self.db.get_all_pokemon_ids(), {1, 4, 7, 25, 133, 150})
        # Releasing one duplicate Pikachu keeps 25 owned with 0 scans.
        with patch.object(self.db, "execute", side_effect=spy_execute):
            self.assertTrue(self.db.delete_pokemon("catch-4"))
            self.assertIn(25, self.db.get_all_pokemon_ids())
            self.assertTrue(self.db.delete_pokemon("catch-1"))
            self.assertNotIn(25, self.db.get_all_pokemon_ids())
        self.assertEqual(scans, [], f"Expected 0 full-table scans on delete, got: {scans}")

    def test_uncommitted_tx_does_not_leak_across_connections(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("bulba-1", 1, "Bulbasaur")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})

        with patch.object(
            self.db_mod,
            "_is_main_thread",
            side_effect=lambda: threading.current_thread() is threading.main_thread(),
        ):
            conn = self.db._get_connection()
            conn._disable_commit = True
            try:
                with conn:
                    self.assertTrue(
                        self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu"))
                    )
                    # Writer connection sees its own uncommitted row.
                    self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})

                    # A second thread / connection MUST NOT see uncommitted row 25.
                    other_view = {}

                    def reader():
                        other_view["ids"] = self.db.get_all_pokemon_ids()

                    t = threading.Thread(target=reader)
                    t.start()
                    t.join(timeout=5)
                    self.assertFalse(t.is_alive())
                    self.assertEqual(other_view["ids"], {1})

                    # A separate SQLite connection on the same file also must not see 25.
                    with sqlite3.connect(str(self.db.db_path)) as ext_conn:
                        ext_ids = {
                            r[0]
                            for r in ext_conn.execute(
                                "SELECT pokedex_id FROM captured_pokemon WHERE pokedex_id IS NOT NULL"
                            ).fetchall()
                        }
                    self.assertEqual(ext_ids, {1})
            finally:
                conn._disable_commit = False

            # After commit, both connections see {1, 25}.
            self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})

            # Rollback path: uncommitted row 133 never leaks to second connection
            # even when writer reads while inside the tx and cache starts cold.
            self.db._clear_reviewer_ownership_cache()
            conn._disable_commit = True
            try:
                with self.assertRaises(RuntimeError):
                    with conn:
                        self.assertTrue(
                            self.db.save_pokemon(_make_pokemon("eevee-1", 133, "Eevee"))
                        )
                        # Cold-cache read on writer sees uncommitted 133, must NOT poison shared cache.
                        self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25, 133})
                        other_view = {}

                        def reader_rollback():
                            other_view["ids"] = self.db.get_all_pokemon_ids()

                        t = threading.Thread(target=reader_rollback)
                        t.start()
                        t.join(timeout=5)
                        self.assertFalse(t.is_alive())
                        self.assertEqual(other_view["ids"], {1, 25})
                        raise RuntimeError("abort tx")
            finally:
                conn._disable_commit = False

            self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})

    def test_releasing_last_copy_repaints_active_hud_live(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-2", 25, "Pikachu")))
        self.assertTrue(self._repaint(mgr, reviewer))

        # Releasing 1 of 2 copies must NOT flip ownership or repaint active HUD.
        with patch.object(mgr, "refresh_hud", wraps=mgr.refresh_hud) as refresh_spy:
            self.assertTrue(self.db.delete_pokemon("pika-1"))
            refresh_spy.assert_not_called()

        # Releasing the LAST copy MUST repaint the active HUD immediately and clear the icon.
        reviewer.web.evals.clear()
        with patch.object(mgr, "refresh_hud", wraps=mgr.refresh_hud) as refresh_spy:
            self.assertTrue(self.db.delete_pokemon("pika-2"))
            refresh_spy.assert_called_once()
        self._assert_hud_rendered(reviewer.web)
        self.assertFalse(self._has_owned_badge(reviewer.web))

    def test_save_pokemon_species_change_and_delete_missing_keep_counts_exact(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        self.assertTrue(self.db.save_pokemon(_make_pokemon("slot-1", 25, "Pikachu")))
        # Catching the active species already repainted the HUD live.
        self.assertTrue(self._has_owned_badge(reviewer.web))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

        # Deleting a non-existent row must not mutate counts or repaint HUD.
        with patch.object(mgr, "refresh_hud", wraps=mgr.refresh_hud) as refresh_spy:
            self.assertFalse(self.db.delete_pokemon("does-not-exist"))
            refresh_spy.assert_not_called()
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

        # Overwriting existing individual_id with a new species moves counts 25->26
        # and repaints the active HUD (25 lost its last copy).
        reviewer.web.evals.clear()
        with patch.object(mgr, "refresh_hud", wraps=mgr.refresh_hud) as refresh_spy:
            self.assertTrue(self.db.save_pokemon(_make_pokemon("slot-1", 26, "Raichu")))
            refresh_spy.assert_called_once()
        self.assertEqual(self.db.get_all_pokemon_ids(), {26})
        self._assert_hud_rendered(reviewer.web)
        self.assertFalse(self._has_owned_badge(reviewer.web))

    def test_save_item_evolution_updates_counts_and_repaints_active_hud(self):
        item_evo_mod = _load_file_module(
            "Ankimon.functions.item_evolution", "Ankimon/functions/item_evolution.py"
        )
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        pika = _make_pokemon("pika-1", 25, "Pikachu")
        self.assertTrue(self.db.save_main_pokemon(pika))
        self.db.add_item("thunder-stone", quantity=1)
        stored = self.db.get_pokemon("pika-1")
        evolved = dict(stored, id=26, name="Raichu")
        # Saving main Pikachu while reviewing Pikachu already painted the HUD live.
        self.assertTrue(self._has_owned_badge(reviewer.web))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

        scans = []
        orig_execute = self.db.execute

        def spy_execute(query, parameters=()):
            normalized = " ".join(str(query).upper().split())
            if "FROM CAPTURED_POKEMON" in normalized and "INDIVIDUAL_ID =" not in normalized:
                scans.append(query)
            return orig_execute(query, parameters)

        reviewer.web.evals.clear()
        with patch.object(self.db, "execute", side_effect=spy_execute), patch.object(
            mgr, "refresh_hud", wraps=mgr.refresh_hud
        ) as refresh_spy:
            self.assertTrue(
                item_evo_mod.save_item_evolution(
                    self.db, stored, evolved, "thunder-stone"
                )
            )
            refresh_spy.assert_called_once()
            self.assertEqual(self.db.get_all_pokemon_ids(), {26})
        self.assertEqual(scans, [])
        self._assert_hud_rendered(reviewer.web)
        self.assertFalse(self._has_owned_badge(reviewer.web))

    def test_commit_then_cold_read_then_apply_does_not_drift_counts(self):
        # Double-count scenario: save commits while cache is cold; reader populates
        # post-commit {25: 1}; writer resumes _apply_owned_id_change.
        self.db._clear_reviewer_ownership_cache()
        orig_apply = self.db._apply_owned_id_change
        triggered = {"done": False}

        def intercept_apply(old_id, new_id, **kwargs):
            if not triggered["done"]:
                triggered["done"] = True
                # Simulate another thread populating cold cache AFTER commit, BEFORE apply.
                self.assertEqual(self.db.get_all_pokemon_ids(), {25})
            return orig_apply(old_id, new_id, **kwargs)

        with patch.object(self.db, "_apply_owned_id_change", side_effect=intercept_apply):
            self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))

        # Must NOT have double-counted 25 to 2: releasing the only copy removes 25.
        self.assertTrue(self.db.delete_pokemon("pika-1"))
        self.assertEqual(self.db.get_all_pokemon_ids(), set())

        # Under-count scenario: 2 copies exist; delete commits while cache is cold;
        # reader populates post-commit {25: 1}; writer resumes apply.
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-a", 25, "Pikachu")))
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-b", 25, "Pikachu")))
        self.db._clear_reviewer_ownership_cache()
        triggered["done"] = False
        with patch.object(self.db, "_apply_owned_id_change", side_effect=intercept_apply):
            self.assertTrue(self.db.delete_pokemon("pika-a"))
        # Must NOT have dropped 25 while pika-b is still in SQLite.
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

    def test_save_replace_and_save_main_lock_before_reading_old_id(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("slot-1", 25, "Pikachu")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

        for label, fn in (
            ("save_pokemon", lambda: self.db.save_pokemon(_make_pokemon("slot-1", 26, "Raichu"))),
            ("replace_pokemon", lambda: self.db.replace_pokemon(_make_pokemon("slot-2", 27, "Sandshrew"), "slot-1")),
            ("save_main_pokemon", lambda: self.db.save_main_pokemon(_make_pokemon("slot-2", 28, "Sandslash"))),
        ):
            with self.subTest(method=label):
                conn = self.db._get_connection()
                observed = []
                orig_cursor = conn.cursor

                def spy_cursor(*args, **kwargs):
                    cur = orig_cursor(*args, **kwargs)
                    orig_exec = cur.execute

                    def spy_exec(sql, *ea, **ek):
                        s = " ".join(str(sql).upper().split())
                        if "BEGIN IMMEDIATE" in s or "WHERE 0" in s:
                            observed.append("WRITE_LOCK")
                        elif "SELECT" in s and "POKEDEX_ID" in s and "INDIVIDUAL_ID =" in s:
                            observed.append("SELECT_OLD")
                        return orig_exec(sql, *ea, **ek)

                    cur.execute = spy_exec
                    return cur

                with patch.object(conn, "cursor", side_effect=spy_cursor):
                    self.assertTrue(fn())
                self.assertIn("SELECT_OLD", observed)
                self.assertTrue(
                    "WRITE_LOCK" in observed
                    and observed.index("WRITE_LOCK") < observed.index("SELECT_OLD"),
                    f"{label} read pokedex_id without acquiring write lock first: {observed}",
                )

    def test_raw_begin_without_disable_commit_bypasses_shared_cache(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("bulba-1", 1, "Bulbasaur")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})

        conn = self.db._get_connection()
        conn.execute("BEGIN")
        try:
            conn.execute(
                "INSERT INTO captured_pokemon (individual_id, is_main, data) VALUES (?, 0, ?)",
                ("pika-raw", self.db._obfuscate(_make_pokemon("pika-raw", 25, "Pikachu"))),
            )
            # Writer sees uncommitted row 25, without poisoning shared cache.
            self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})
            self.assertEqual(self.db._all_pokemon_ids_cache, frozenset({1}))
        finally:
            conn.rollback()
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})

    def test_off_thread_ownership_change_marshals_full_notification_to_main_and_rechecks_state(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self._has_owned_badge(reviewer.web))

        queued = []
        fake_taskman = types.SimpleNamespace(run_on_main=lambda fn: queued.append(fn))
        self.reviewer_mod.mw.taskman = fake_taskman
        thread_seen = {}

        def spy_invalidate():
            thread_seen["invalidate_thread"] = threading.current_thread()
            return orig_invalidate()

        def spy_refresh():
            thread_seen["refresh_thread"] = threading.current_thread()
            return orig_refresh()

        orig_invalidate = mgr.invalidate_hud_cache
        orig_refresh = mgr.refresh_hud

        with patch.object(
            self.db_mod,
            "_is_main_thread",
            side_effect=lambda: threading.current_thread() is threading.main_thread(),
        ), patch.object(mgr, "invalidate_hud_cache", side_effect=spy_invalidate), patch.object(
            mgr, "refresh_hud", side_effect=spy_refresh
        ):
            errors = []

            def worker():
                try:
                    self.db.delete_pokemon("pika-1")
                except BaseException as exc:
                    errors.append(exc)

            t = threading.Thread(target=worker)
            t.start()
            t.join(timeout=5)
            self.assertFalse(errors, errors)
            # Worker thread must NOT have touched invalidate_hud_cache or refresh_hud off-thread.
            self.assertNotIn("invalidate_thread", thread_seen)
            self.assertNotIn("refresh_thread", thread_seen)
            self.assertEqual(len(queued), 1)

            # Leaving "review" BEFORE queued callback executes must skip refresh_hud.
            self.reviewer_mod.mw.state = "deckBrowser"
            queued[0]()
            self.assertIs(thread_seen.get("invalidate_thread"), threading.main_thread())
            self.assertNotIn("refresh_thread", thread_seen)

    def test_full_clear_skips_refresh_when_enemy_ownership_unchanged_and_mobile_tx_clears_once(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self._has_owned_badge(reviewer.web))

        # Unrelated full clear while Pikachu (25) stays owned must NOT refresh HUD.
        with patch.object(mgr, "refresh_hud", wraps=mgr.refresh_hud) as refresh_spy:
            self.db._clear_reviewer_ownership_cache()
            refresh_spy.assert_not_called()

        # Dirty _mobile_transaction exit clears once (not twice or three times).
        with patch.object(
            self.db, "_clear_reviewer_ownership_cache", wraps=self.db._clear_reviewer_ownership_cache
        ) as clear_spy:
            with self.mobile_sync_mod._mobile_transaction(self.db, kind="catch") as (
                _conn,
                capture,
            ):
                capture()
                self.assertTrue(
                    self.db.save_pokemon(_make_pokemon("charmander-1", 4, "Charmander"))
                )
            self.assertEqual(clear_spy.call_count, 1)

    def test_cold_cache_delete_last_copy_repaints_active_hud(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertTrue(self._has_owned_badge(reviewer.web))
        # Drop DB cache so delete_pokemon takes the cold-cache owns_pokemon_id branch.
        self.db._reset_all_pokemon_ids_cache()
        reviewer.web.evals.clear()
        with patch.object(mgr, "refresh_hud", wraps=mgr.refresh_hud) as refresh_spy:
            self.assertTrue(self.db.delete_pokemon("pika-1"))
            refresh_spy.assert_called_once()
        self._assert_hud_rendered(reviewer.web)
        self.assertFalse(self._has_owned_badge(reviewer.web))

    def test_bool_id_does_not_drift_owned_counts(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("bool-1", True, "Weird")))
        self.assertEqual(self.db.get_all_pokemon_ids(), set())
        self.assertTrue(self.db.delete_pokemon("bool-1"))
        self.assertEqual(self.db.get_all_pokemon_ids(), set())

    def test_is_main_thread_ignores_mocked_pyqt6_modules(self):
        with patch.dict(
            sys.modules,
            {"PyQt6.QtWidgets": MagicMock(), "PyQt6.QtCore": MagicMock()},
        ):
            self.assertTrue(self.db_mod._is_main_thread())

    def test_save_main_pokemon_rolls_back_owned_tx_after_savepoint_failure(self):
        conn = self.db._get_connection()
        pika = _make_pokemon("pika-fail", 25, "Pikachu")
        with patch.object(self.db, "_obfuscate", side_effect=RuntimeError("encode boom")):
            with self.assertRaises(RuntimeError):
                self.db.save_main_pokemon(pika)
        # Owned BEGIN IMMEDIATE must have been rolled back, not left open holding write lock.
        self.assertFalse(conn._in_transaction())

        # Caller-owned outer transaction must stay open on inner failure.
        conn.execute("BEGIN IMMEDIATE")
        try:
            with patch.object(self.db, "_obfuscate", side_effect=RuntimeError("encode boom")):
                with self.assertRaises(RuntimeError):
                    self.db.save_main_pokemon(pika)
            self.assertTrue(conn._in_transaction())
        finally:
            conn.rollback()

    def test_ownership_repaint_does_not_persist_stale_live_hp_over_saved_heal(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        # Level 20 with base HP 35, 0 IV/EV computes max_hp=44 in AnkimonDB.
        wounded = _make_pokemon("main-1", 25, "Pikachu")
        wounded["current_hp"] = 10
        wounded["max_hp"] = 44
        wounded["level"] = 20
        self.assertTrue(self.db.save_main_pokemon(wounded))
        mgr.main_pokemon = _FakePokemon(25, "Pikachu")
        mgr.main_pokemon.individual_id = "main-1"
        mgr.main_pokemon.hp = 10
        mgr.main_pokemon.current_hp = 10
        mgr.main_pokemon.max_hp = 44
        mgr.main_pokemon.level = 20

        # Evolution commits full heal (44/44) and moves species 25->26 while enemy_id=25.
        reviewer.web.evals.clear()
        healed_evo = _make_pokemon("main-1", 26, "Raichu")
        healed_evo["current_hp"] = 44
        healed_evo["max_hp"] = 44
        healed_evo["level"] = 20
        self.assertTrue(self.db.save_pokemon(healed_evo))

        saved = self.db.get_pokemon("main-1")
        self.assertEqual(saved["current_hp"], 44)
        self._assert_hud_rendered(reviewer.web)
        self.assertFalse(self._has_owned_badge(reviewer.web))

    def test_refresh_hud_persist_hp_false_supports_three_arg_update_life_bar_replacement(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        self.reviewer_mod.mw.state = "review"
        healed = _make_pokemon("main-1", 25, "Pikachu")
        healed["current_hp"] = 44
        healed["max_hp"] = 44
        healed["level"] = 20
        self.assertTrue(self.db.save_main_pokemon(healed))
        mgr.main_pokemon = _FakePokemon(25, "Pikachu")
        mgr.main_pokemon.individual_id = "main-1"
        mgr.main_pokemon.hp = 10
        mgr.main_pokemon.current_hp = 10
        mgr.main_pokemon.max_hp = 44
        mgr.main_pokemon.level = 20

        orig_update = mgr.update_life_bar
        calls = []

        def onigiri_replacement(rev, card, ease):
            calls.append((rev, card, ease, mgr._suppress_hp_persist))
            return orig_update(rev, card, ease)

        mgr.update_life_bar = onigiri_replacement
        reviewer.web.evals.clear()
        mgr.refresh_hud(persist_hp=False)

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], (0, 0, 1))
        self.assertEqual(mgr._suppress_hp_persist, 0)
        self.assertEqual(self.db.get_pokemon("main-1")["current_hp"], 44)
        self._assert_hud_rendered(reviewer.web)

    def test_decrement_absent_species_invalidates_warm_cache(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("bulba-1", 1, "Bulbasaur")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})
        self.assertIsNotNone(self.db._owned_id_counts)

        # Decrementing absent species 25 signals cache desync -> must drop warm cache.
        self.db._apply_owned_id_change(25, None, committed=True)
        self.assertIsNone(self.db._owned_id_counts)
        self.assertIsNone(self.db._all_pokemon_ids_cache)
        # Subsequent insert delta takes cold path and never creates a phantom count.
        self.db._apply_owned_id_change(None, 25, committed=True)
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})

    def test_write_batch_clears_once_and_skips_nested_outer_tx(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("bulba-1", 1, "Bulbasaur")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1})
        calls = []
        orig_clear = self.db._clear_reviewer_ownership_cache

        def tracked_clear(*args, **kwargs):
            calls.append(1)
            return orig_clear(*args, **kwargs)

        self.db._clear_reviewer_ownership_cache = tracked_clear
        with self.db.write_batch():
            self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertEqual(len(calls), 1)

        calls.clear()
        conn = self.db._get_connection()
        with conn:
            with self.db.write_batch():
                self.assertTrue(
                    self.db.save_pokemon(_make_pokemon("squirtle-1", 7, "Squirtle"))
                )
            # Outer transaction has not committed yet; cache must not clear early.
            self.assertEqual(len(calls), 0)
        self.assertEqual(len(calls), 1)

    def test_save_pokemon_spend_item_failure_rolls_back_savepoint_in_write_batch(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("existing-1", 1, "Bulbasaur")))
        with self.db.write_batch():
            self.assertTrue(self.db.save_pokemon(_make_pokemon("paid-1", 4, "Charmander")))
            with self.assertRaises(RuntimeError):
                self.db.save_pokemon(
                    _make_pokemon("unpaid-1", 25, "Pikachu"),
                    spend_item="missing-stone",
                )
        self.assertIsNotNone(self.db.get_pokemon("paid-1"))
        self.assertIsNone(self.db.get_pokemon("unpaid-1"))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1, 4})

    def test_replace_pokemon_early_false_and_save_main_in_write_batch(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("src-1", 1, "Bulbasaur")))
        self.assertTrue(self.db.save_pokemon(_make_pokemon("dup-1", 25, "Pikachu")))

        self.assertFalse(
            self.db.replace_pokemon(_make_pokemon("new-1", 4, "Charmander"), "missing-1")
        )
        self.assertFalse(
            self.db.replace_pokemon(_make_pokemon("dup-1", 4, "Charmander"), "src-1")
        )
        self.assertIsNotNone(self.db.get_pokemon("src-1"))
        self.assertEqual(self.db.get_all_pokemon_ids(), {1, 25})

        with self.db.write_batch():
            self.assertTrue(
                self.db.save_main_pokemon(_make_pokemon("main-2", 7, "Squirtle"))
            )
        self.assertEqual(self.db.get_main_pokemon()["individual_id"], "main-2")
        self.assertEqual(self.db.get_all_pokemon_ids(), {1, 7, 25})


if __name__ == "__main__":
    unittest.main()
