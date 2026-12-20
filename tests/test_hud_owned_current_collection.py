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
import sys
import tempfile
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
                "team_pokemon_path",
            ):
                setattr(resources, attr, self.tmp_path / attr)
            sys.modules["Ankimon.resources"] = resources

            const_mod = types.ModuleType("Ankimon.const")
            const_mod.status_colors_html = {}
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
                "Ankimon.functions.create_gui_functions",
                "Ankimon.functions.pokedex_functions",
                "Ankimon.utils",
            ):
                sys.modules[sub] = MagicMock()

            sys.modules["Ankimon.functions.pokedex_functions"].search_pokedex.return_value = {}
            sys.modules["Ankimon.functions.pokedex_functions"].is_valid_base_stats.return_value = True
            sys.modules["Ankimon.utils"].repair_pokemon_tier.return_value = None

            self.db_mod = _load_file_module(
                "Ankimon.pyobj.database_manager", "Ankimon/pyobj/database_manager.py"
            )
            self.reviewer_mod = _load_file_module(
                "Ankimon.pyobj.reviewer_obj", "Ankimon/pyobj/reviewer_obj.py"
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

    def _repaint(self, mgr, reviewer) -> bool:
        reviewer.web.evals.clear()
        mgr.update_life_bar(reviewer, 0, 0)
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

            # Mutation invalidates cache and triggers a fresh query on next read.
            self.assertTrue(self.db.delete_pokemon("pika-1"))
            self.assertIsNone(self.db._all_pokemon_ids_cache)
            before_third = spy.call_count
            third = self.db.get_all_pokemon_ids()
            self.assertEqual(third, set())
            self.assertEqual(spy.call_count, before_third + 1)

    def test_consume_item_and_save_main_pokemon_invalidates_cache(self):
        mgr, reviewer = self._make_manager(enemy_id=25)
        pika = _make_pokemon("pika-1", 25, "Pikachu")
        self.assertTrue(self.db.save_main_pokemon(pika))
        self.db.add_item("thunder-stone", quantity=1)
        self.assertTrue(self._repaint(mgr, reviewer))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})

        raichu = _make_pokemon("pika-1", 26, "Raichu")
        self.assertTrue(self.db.consume_item_and_save_main_pokemon("thunder-stone", raichu))
        self.assertIsNone(self.db._all_pokemon_ids_cache)
        self.assertEqual(mgr._ownership_cache, {})
        self.assertEqual(self.db.get_all_pokemon_ids(), {26})
        self.assertFalse(self._repaint(mgr, reviewer))

    def test_close_clears_cached_pokemon_ids(self):
        self.assertTrue(self.db.save_pokemon(_make_pokemon("pika-1", 25, "Pikachu")))
        self.assertEqual(self.db.get_all_pokemon_ids(), {25})
        self.assertIsInstance(self.db._all_pokemon_ids_cache, frozenset)
        self.assertTrue(self.db.close())
        self.assertIsNone(self.db._all_pokemon_ids_cache)


if __name__ == "__main__":
    unittest.main()
