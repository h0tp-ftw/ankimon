"""Regression tests for Issue #990: raw ``volatile_*_still`` keys leaking into battle messages.

``Translator.translate()`` returns the key verbatim when a translation entry is
missing from both the active locale and ``en_text.json``. Before the fix:
  * ``safe_translate()`` only checked ``result and result.strip()``, so a raw
    key such as ``"volatile_defensecurl_still"`` bypassed every fallback.
  * ``check_persistent_effects()`` unconditionally asked for
    ``volatile_{norm}_still`` for every active volatile, including passive or
    internal flags (``defensecurl``, ``minimize``, ``typechange``) that have no
    ``_still`` message in ``en_text.json``.
"""

from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock

_src = Path(__file__).parent.parent / "src"


def _ensure_pkg(name):
    """(Re)establish ``name`` as a real package rooted at src/."""
    mod = sys.modules.get(name)
    if not isinstance(mod, types.ModuleType) or not getattr(mod, "__path__", None):
        stub = types.ModuleType(name)
        stub.__path__ = [str(_src / name.replace(".", "/"))]
        stub.__package__ = name
        sys.modules[name] = stub


for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
    _ensure_pkg(_pkg)

# Drop any non-real poke_engine stand-ins so the genuine constants load.
for _name in [n for n in list(sys.modules) if n.startswith("Ankimon.poke_engine")]:
    _m = sys.modules[_name]
    if not isinstance(_m, types.ModuleType) or getattr(_m, "__file__", None) is None:
        del sys.modules[_name]

from Ankimon.functions.battle_functions import _process_battle_effects
from Ankimon.poke_engine import constants
from Ankimon.pyobj.translator import Translator


class _FakePokemon:
    def __init__(self, name, volatile_status=None, battle_status="fighting"):
        self.display_name = name
        self.battle_status = battle_status
        self.volatile_status = set(volatile_status or ())


class _FakeState:
    def __init__(self, weather=None):
        self.weather = weather


class TestVolatileStillMessages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.translator = Translator(9)  # English (en_text.json)

    def _run_effects(
        self,
        *,
        main_pokemon,
        enemy_pokemon,
        changes,
        current_state=None,
        translator=None,
    ):
        return _process_battle_effects(
            instructions=[],
            translator=self.translator if translator is None else translator,
            main_pokemon=main_pokemon,
            enemy_pokemon=enemy_pokemon,
            current_state=current_state,
            changes=changes,
        )

    def test_defensecurl_apply_and_subsequent_turns_no_raw_key(self):
        for side, target_name in (("user", "Pikachu"), ("opponent", "Geodude")):
            with self.subTest(side=side):
                main_pokemon = _FakePokemon(
                    "Pikachu",
                    volatile_status={"defensecurl"} if side == "user" else set(),
                )
                enemy_pokemon = _FakePokemon(
                    "Geodude",
                    volatile_status={"defensecurl"} if side == "opponent" else set(),
                )

                # Turn 1: defensecurl is newly applied
                apply_messages = self._run_effects(
                    main_pokemon=main_pokemon,
                    enemy_pokemon=enemy_pokemon,
                    current_state=_FakeState(),
                    changes=[
                        {
                            "key": f"{side}.volatile_status",
                            "before": set(),
                            "after": {"defensecurl"},
                        }
                    ],
                )
                self.assertIn(f"{target_name} curled up!", apply_messages)
                self.assertFalse(
                    any("volatile_" in msg for msg in apply_messages),
                    f"Raw volatile key leaked on apply: {apply_messages}",
                )

                # Turn 2+: defensecurl remains active, unrelated change occurs
                still_messages = self._run_effects(
                    main_pokemon=main_pokemon,
                    enemy_pokemon=enemy_pokemon,
                    current_state=_FakeState(),
                    changes=[{"key": f"{side}.hp", "before": 50, "after": 40}],
                )
                self.assertNotIn("volatile_defensecurl_still", still_messages)
                self.assertFalse(
                    any("volatile_" in msg for msg in still_messages),
                    f"Raw volatile key leaked on persistent turn: {still_messages}",
                )

    def test_ongoing_volatiles_with_still_keys_keep_reminders(self):
        expected = {
            "confusion": "Pikachu is still confused!",
            "leechseed": "Pikachu is still seeded!",
            "aquaring": "Pikachu is still surrounded by a veil of water!",
        }
        for volatile, expected_msg in expected.items():
            with self.subTest(volatile=volatile):
                main_pokemon = _FakePokemon("Pikachu", volatile_status={volatile})
                enemy_pokemon = _FakePokemon("Rattata")
                messages = self._run_effects(
                    main_pokemon=main_pokemon,
                    enemy_pokemon=enemy_pokemon,
                    current_state=_FakeState(),
                    changes=[{"key": "opponent.hp", "before": 50, "after": 40}],
                )
                self.assertIn(expected_msg, messages)

    def test_all_known_and_unknown_volatiles_never_leak_raw_keys(self):
        volatiles = sorted(constants.KNOWN_VOLATILE_STATUSES) + [
            "typechange",
            "custom_internal_flag",
            "minimize",
        ]
        for volatile in volatiles:
            with self.subTest(volatile=volatile):
                main_pokemon = _FakePokemon("Pikachu", volatile_status={volatile})
                enemy_pokemon = _FakePokemon("Rattata")

                apply_msgs = self._run_effects(
                    main_pokemon=main_pokemon,
                    enemy_pokemon=enemy_pokemon,
                    current_state=_FakeState(),
                    changes=[
                        {
                            "key": "user.volatile_status",
                            "before": set(),
                            "after": {volatile},
                        }
                    ],
                )
                still_msgs = self._run_effects(
                    main_pokemon=main_pokemon,
                    enemy_pokemon=enemy_pokemon,
                    current_state=_FakeState(),
                    changes=[{"key": "user.hp", "before": 50, "after": 45}],
                )
                remove_msgs = self._run_effects(
                    main_pokemon=_FakePokemon("Pikachu"),
                    enemy_pokemon=enemy_pokemon,
                    current_state=_FakeState(),
                    changes=[
                        {
                            "key": "user.volatile_status",
                            "before": {volatile},
                            "after": set(),
                        }
                    ],
                )

                for phase, msgs in (
                    ("apply", apply_msgs),
                    ("still", still_msgs),
                    ("remove", remove_msgs),
                ):
                    leaked = [m for m in msgs if m.startswith("volatile_")]
                    self.assertEqual(
                        leaked,
                        [],
                        f"Leaked raw volatile key for {volatile!r} during {phase}: {leaked}",
                    )

    def test_missing_apply_and_remove_keys_use_human_fallback(self):
        echo_translator = MagicMock()
        echo_translator.translate.side_effect = lambda key, **kwargs: key

        main_pokemon = _FakePokemon("Pikachu")
        enemy_pokemon = _FakePokemon("Rattata")

        apply_msgs = self._run_effects(
            main_pokemon=main_pokemon,
            enemy_pokemon=enemy_pokemon,
            translator=echo_translator,
            changes=[
                {
                    "key": "user.volatile_status",
                    "before": set(),
                    "after": {"confusion"},
                }
            ],
        )
        self.assertEqual(apply_msgs, ["Pikachu is affected by Confusion!"])

        remove_msgs = self._run_effects(
            main_pokemon=main_pokemon,
            enemy_pokemon=enemy_pokemon,
            translator=echo_translator,
            changes=[
                {
                    "key": "user.volatile_status",
                    "before": {"confusion"},
                    "after": set(),
                }
            ],
        )
        self.assertEqual(remove_msgs, ["Pikachu recovers from Confusion!"])

    def test_missing_still_key_with_echo_translator_is_skipped(self):
        echo_translator = MagicMock()
        echo_translator.translate.side_effect = lambda key, **kwargs: key

        main_pokemon = _FakePokemon("Pikachu", volatile_status={"defensecurl"})
        enemy_pokemon = _FakePokemon("Rattata")

        still_msgs = self._run_effects(
            main_pokemon=main_pokemon,
            enemy_pokemon=enemy_pokemon,
            current_state=_FakeState(),
            translator=echo_translator,
            changes=[{"key": "user.hp", "before": 50, "after": 40}],
        )
        self.assertEqual(still_msgs, [])


if __name__ == "__main__":
    unittest.main()
