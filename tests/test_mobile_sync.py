"""Tier-1 seam tests for the Mobile & Web Reviews sync engine (F14/F25/F29).

These exercise the mobile-review backend through the service seam (``services``
+ ``events``) rather than exp's direct ``aqt.mw.*`` access:

* the deferred ``AnkimonDB`` mobile accessors (watermark / queue / history /
  cross-DB resolution sync);
* the desktop-session bookkeeping + revlog detection + post-sync queueing
  pipeline;
* the pure helpers (``_parse_cards_per_round`` / ``_normalize_ev_yield``);
* ``menu_buttons.update_mobile_badge`` as a guarded no-op before F36 builds the
  menu action.

The engine imports are stdlib-only at module load, so this runs Qt-free in the
Tier-1 venv; ``aqt`` / ``anki`` / ``PyQt6`` are stubbed so any lazy import of a
sibling module resolves without a real Anki/Qt runtime.
"""

import os
import sys
import types
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# --- Tier-1 bootstrap: real addon modules, faked Anki/Qt runtime ------------
_SRC = Path(__file__).resolve().parent.parent / "src"

for _name in (
    "aqt", "aqt.qt", "aqt.utils", "aqt.gui_hooks", "aqt.operations",
    "aqt.theme", "aqt.sound", "aqt.webview", "aqt.main",
    "anki", "anki.hooks", "anki.collection", "anki.utils",
    "PyQt6", "PyQt6.QtGui", "PyQt6.QtWidgets", "PyQt6.QtCore",
    "PyQt6.QtWebChannel", "PyQt6.QtWebEngineWidgets",
):
    sys.modules.setdefault(_name, MagicMock())

for _pkg in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj", "Ankimon.ankimon_items_web"):
    _existing = sys.modules.get(_pkg)
    if _existing is None or not hasattr(_existing, "__path__"):
        _mod = types.ModuleType(_pkg)
        _mod.__path__ = [str(_SRC / _pkg.replace(".", "/"))]
        _mod.__package__ = _pkg
        sys.modules[_pkg] = _mod

if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

# Point the DB layer's user_path at a scratch dir before it is imported.
_USER_DIR = Path(tempfile.mkdtemp(prefix="ankimon_mobile_ut_"))
os.environ.setdefault("ANKIMON_USER_PATH", str(_USER_DIR))

from Ankimon.services import services  # noqa: E402
from Ankimon.functions import mobile_sync as ms  # noqa: E402
from Ankimon.pyobj.database_manager import AnkimonDB  # noqa: E402


class _Logger:
    def log(self, *a, **k): pass
    def game_log(self, *a, **k): pass
    def log_and_showinfo(self, *a, **k): pass


class _Settings:
    def __init__(self, d=None):
        self.d = dict(d or {})

    def get(self, key, default=None):
        return self.d.get(key, default)

    def set(self, key, value):
        self.d[key] = value


@pytest.fixture
def mobile_db(tmp_path):
    """Fresh AnkimonDB wired into the service seam; state reset afterwards."""
    db = AnkimonDB(_Logger(), db_path=str(tmp_path / "ankimon.db"))
    prev_db, prev_col = services.db, services.col
    services.db = db
    services.col = None
    ms.clear_desktop_session()
    try:
        yield db, tmp_path
    finally:
        ms.clear_desktop_session()
        services.db, services.col = prev_db, prev_col
        try:
            db.close()
        except Exception:
            pass


def test_mobile_turn_moves_reuse_charges_until_battle_resets():
    companion = types.SimpleNamespace(name="Diglett", attacks=["tackle"])
    enemy = types.SimpleNamespace(attacks=["splash"])
    user = types.SimpleNamespace(id="diglett", forced_move=lambda: "dig")
    opponent = types.SimpleNamespace(forced_move=lambda: "dive")
    state = types.SimpleNamespace(
        user=types.SimpleNamespace(active=user),
        opponent=types.SimpleNamespace(active=opponent),
    )

    assert ms._mobile_turn_moves(companion, enemy, state, 0, 1.0) == ("dig", "dive")
    assert ms._mobile_turn_moves(companion, enemy, state, 1, 1.0) == ("tackle", "splash")


# --- DB mobile accessors ----------------------------------------------------

def test_watermark_get_set_defaults_to_zero(mobile_db):
    db, _ = mobile_db
    assert db.get_mobile_watermark() == 0
    db.set_mobile_watermark(123456)
    assert db.get_mobile_watermark() == 123456


def test_queue_dedup_and_pending_count(mobile_db):
    db, _ = mobile_db
    reviews = [
        {"id": 101, "cid": 1001, "ease": 3, "time": 15000, "type": 1},
        {"id": 102, "cid": 1002, "ease": 2, "time": 20000, "type": 2},
    ]
    assert db.queue_mobile_battles(reviews) == 2
    assert db.get_pending_mobile_count() == 2
    # revlog_id is UNIQUE -> a re-queue of the same ids inserts nothing.
    assert db.queue_mobile_battles(reviews) == 0
    assert db.get_pending_mobile_count() == 2


def test_next_batch_ordering_and_mark_resolved(mobile_db):
    db, _ = mobile_db
    db.queue_mobile_battles([
        {"id": 205, "cid": 1, "ease": 3, "time": 1, "type": 1},
        {"id": 101, "cid": 2, "ease": 3, "time": 1, "type": 1},
    ])
    # oldest-first == lowest revlog_id first
    batch = db.get_next_pending_mobile_batch(limit=1)
    assert len(batch) == 1
    assert batch[0]["revlog_id"] == 101

    db.mark_mobile_battle_resolved(batch[0]["queue_id"])
    assert db.get_pending_mobile_count() == 1
    remaining = db.get_next_pending_mobile_batch(limit=10)
    assert [r["revlog_id"] for r in remaining] == [205]


def test_get_next_batch_empty(mobile_db):
    db, _ = mobile_db
    assert db.get_next_pending_mobile_batch(limit=5) == []


# --- Cross-DB resolution sync ----------------------------------------------

def test_cross_db_resolution_sync(mobile_db, monkeypatch):
    db, tmp_path = mobile_db
    # Route the "other DB" lookup at this test's scratch dir. Patch the module
    # globals the method actually reads (another test may have loaded a second
    # copy of database_manager into sys.modules, so patch via the class method).
    monkeypatch.setitem(
        AnkimonDB.sync_resolutions_to_other_db.__globals__, "user_path", tmp_path
    )

    other = tmp_path / "ankimonDEV.db"
    import sqlite3
    conn = sqlite3.connect(str(other))
    conn.execute(
        """CREATE TABLE pending_mobile_battles (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               revlog_id INTEGER UNIQUE NOT NULL, card_id INTEGER NOT NULL,
               ease INTEGER NOT NULL, review_time INTEGER NOT NULL,
               review_type INTEGER NOT NULL, queued_at INTEGER NOT NULL,
               resolved INTEGER NOT NULL DEFAULT 0, resolved_at INTEGER)"""
    )
    conn.execute(
        "INSERT INTO pending_mobile_battles (revlog_id, card_id, ease, review_time, review_type, queued_at) "
        "VALUES (777, 1, 3, 1, 1, 1)"
    )
    conn.commit()
    conn.close()

    db.sync_resolutions_to_other_db([777], resolved_at=999)

    conn = sqlite3.connect(str(other))
    row = conn.execute("SELECT resolved, resolved_at FROM pending_mobile_battles WHERE revlog_id=777").fetchone()
    conn.close()
    assert row == (1, 999)


# --- History table ----------------------------------------------------------

def test_history_add_get_clear_and_none_safety(mobile_db):
    db, _ = mobile_db
    assert db.get_mobile_history() == []
    # companion_* None and a missing xp_gained must not crash the insert.
    ok = db.add_mobile_history_entry({
        "timestamp": 10, "enemy_id": 25, "enemy_name": "Pikachu",
        "enemy_level": 5, "enemy_shiny": True, "companion_name": None,
        "companion_level": None, "outcome": "caught",
    })
    assert ok is True
    hist = db.get_mobile_history()
    assert len(hist) == 1
    assert hist[0]["enemy_name"] == "Pikachu"
    assert hist[0]["companion_shiny"] is False
    assert hist[0]["enemy_shiny"] is True
    assert hist[0]["xp_gained"] == 0
    assert db.clear_mobile_history() is True
    assert db.get_mobile_history() == []


def test_history_knows_a_gift_without_a_new_column(mobile_db):
    """AnkiSync refuses a save with a column that the other computer doesn't have."""
    from Ankimon.save_sync import _TABLES

    db, _ = mobile_db
    looks = [(False, False), (True, False), (False, True), (True, True)]
    for time, (shiny, gift) in enumerate(looks):
        db.add_mobile_history_entry({
            "timestamp": -time, "outcome": "caught",
            "companion_shiny": shiny, "companion_gift": gift,
        })
    rows = db.get_mobile_history()
    assert [(r["companion_shiny"], r["companion_gift"]) for r in rows] == looks
    columns = db.execute("PRAGMA table_info(mobile_battle_history)").fetchall()
    assert [c[1] for c in columns] == _TABLES["mobile_battle_history"].split(",")


def test_legacy_mobile_history_keeps_rows_after_upgrade(tmp_path):
    import sqlite3

    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TABLE mobile_battle_history (
                id INTEGER PRIMARY KEY, timestamp INTEGER, enemy_id INTEGER,
                enemy_name TEXT, enemy_level INTEGER, enemy_shiny INTEGER,
                companion_name TEXT, companion_level INTEGER, outcome TEXT,
                xp_gained INTEGER, trainer_xp_gained INTEGER, cash_gained INTEGER
            )
        """)
        conn.execute("""
            INSERT INTO mobile_battle_history VALUES
                (1, 10, 25, 'Pikachu', 5, 1, 'Eevee', 6, 'caught', 0, 0, 0)
        """)
    for _ in range(2):
        db = AnkimonDB(_Logger(), db_path=str(path))
        try:
            row, = db.get_mobile_history()
            assert (row["companion_name"], row["companion_shiny"]) == ("Eevee", False)
            assert row["enemy_shiny"] is True
        finally:
            db.close()


def test_history_trims_to_500(mobile_db):
    db, _ = mobile_db
    entries = [
        {"timestamp": i, "enemy_id": i, "enemy_name": f"e{i}", "enemy_level": 1,
         "enemy_shiny": False, "outcome": "defeated", "xp_gained": 1}
        for i in range(520)
    ]
    assert db.add_mobile_history_entries_batch(entries) is True
    hist = db.get_mobile_history(limit=1000)
    assert len(hist) == 500
    # Newest kept, oldest trimmed.
    assert hist[0]["timestamp"] == 519
    assert min(h["timestamp"] for h in hist) == 20


# --- Desktop-session bookkeeping + watermark ------------------------------

def test_record_desktop_review_durably_records_without_advancing_watermark(mobile_db):
    db, _ = mobile_db
    prev_settings = services.settings
    services.settings = _Settings({"mobile.enabled": True})
    try:
        db.set_mobile_watermark(1000)
        ms.record_desktop_review(1200)
        ms.record_desktop_review(1500)
        # The watermark is NOT advanced: advancing it would permanently skip an
        # older, not-yet-synced mobile review whose revlog id is below a desktop
        # review's timestamp.
        assert db.get_mobile_watermark() == 1000
        # Ids are tracked via the in-memory session set + the durable store.
        assert ms.get_desktop_session_revlog_ids() == frozenset({1200, 1500})
        # Durable: they survive an in-memory session clear (a mid-session restart).
        ms.clear_desktop_session()
        assert ms.get_desktop_session_revlog_ids() == frozenset({1200, 1500})
        # Advancing the watermark past an id prunes it from the durable store (it
        # is already excluded by the `id > watermark` detection filter).
        db.set_mobile_watermark(1300)
        assert ms.get_desktop_session_revlog_ids() == frozenset({1500})
    finally:
        services.settings = prev_settings
        db.clear_desktop_processed_reviews()
        ms.clear_desktop_session()


@pytest.mark.parametrize("enabled", [True, False])
def test_record_desktop_review_is_durable_whether_mobile_is_on_or_off(mobile_db, enabled):
    db, _ = mobile_db
    prev_settings = services.settings
    # The setting can be switched on later, so it must not decide what is saved.
    services.settings = _Settings({"mobile.enabled": enabled})
    try:
        ms.record_desktop_review(2000)
        assert db.get_desktop_processed_revlog_ids() == {2000}
        # It survives an in-memory clear (a mid-session restart):
        ms.clear_desktop_session()
        assert 2000 in ms.get_desktop_session_revlog_ids()
    finally:
        services.settings = prev_settings


def test_desktop_reviews_stay_out_of_the_queue_after_mobile_is_switched_on(mobile_db):
    db, _ = mobile_db
    prev_settings = services.settings
    settings = services.settings = _Settings({"mobile.enabled": False})
    db.set_mobile_watermark(10)
    # 20 and 40 are answered on this computer, 30 on the phone.
    col = _FakeCol([(20, 1, 3, 100, 1), (30, 2, 3, 100, 1), (40, 3, 3, 100, 1)])
    try:
        ms.record_desktop_review(20, card_id=1)
        ms.record_desktop_review(40, card_id=3)
        assert ms.process_mobile_reviews_after_sync(col, db, settings, _Logger()) == 0
        ms.clear_desktop_session()  # Anki is restarted

        settings.set("mobile.enabled", True)
        ms.process_mobile_reviews_after_sync(col, db, settings, _Logger())
        batch = db.get_next_pending_mobile_batch(limit=10)
        assert [r["revlog_id"] for r in batch] == [30]
        # The list is no longer needed and is emptied.
        assert db.get_desktop_processed_revlog_ids() == set()
    finally:
        services.settings = prev_settings


def test_get_desktop_session_resolves_card_ids_via_col(mobile_db):
    db, _ = mobile_db
    ms.record_desktop_review(0, card_id=42)   # revlog_id falsy -> only card recorded

    class _Col:
        class db:
            @staticmethod
            def list(q, *cids):
                return [9001] if 42 in cids else []

    ids = ms.get_desktop_session_revlog_ids(_Col())
    assert 9001 in ids


# --- detect / process pipeline ---------------------------------------------

class _FakeCol:
    """Minimal stand-in for mw.col with just the revlog queries the engine uses."""

    def __init__(self, rows):
        self._rows = rows  # list of (id, cid, ease, time, type)
        outer = self

        class _DB:
            def all(self, _q, watermark):
                return [r for r in outer._rows if r[0] > watermark]

            def scalar(self, _q):
                return max((r[0] for r in outer._rows), default=0)

        self.db = _DB()


def test_detect_mobile_reviews_filters_watermark_and_session():
    col = _FakeCol([(10, 1, 3, 100, 1), (20, 2, 2, 200, 1), (30, 3, 4, 300, 0)])
    result = ms.detect_mobile_reviews(col, watermark_ms=5, desktop_revlog_ids=frozenset({20}))
    # > watermark AND not in the desktop session set.
    assert [r["id"] for r in result] == [10, 30]


def test_process_mobile_reviews_queues_and_advances_watermark(mobile_db):
    db, _ = mobile_db
    col = _FakeCol([(11, 1, 3, 100, 1), (22, 2, 2, 200, 1), (33, 3, 4, 300, 0)])
    queued = ms.process_mobile_reviews_after_sync(col, db, _Settings({"mobile.enabled": True}), _Logger())
    assert queued == 3
    assert db.get_pending_mobile_count() == 3
    assert db.get_mobile_watermark() == 33


def test_process_respects_mobile_disabled(mobile_db):
    db, _ = mobile_db
    col = _FakeCol([(11, 1, 3, 100, 1)])
    assert ms.process_mobile_reviews_after_sync(col, db, _Settings({"mobile.enabled": False}), _Logger()) == 0
    assert db.get_pending_mobile_count() == 0


def test_process_applies_queue_cap(mobile_db, monkeypatch):
    db, _ = mobile_db
    monkeypatch.setattr(ms, "MOBILE_QUEUE_CAP", 2)
    col = _FakeCol([(1, 1, 3, 1, 1), (2, 2, 3, 1, 1), (3, 3, 3, 1, 1)])
    queued = ms.process_mobile_reviews_after_sync(col, db, _Settings({"mobile.enabled": True}), _Logger())
    # cap keeps the most recent 2 (highest ids).
    assert queued == 2
    batch = db.get_next_pending_mobile_batch(limit=10)
    assert sorted(r["revlog_id"] for r in batch) == [2, 3]


# --- Pure helpers -----------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    (4, 4),
    ("3", 3),
    ("1-3", 2),
    # cards_per_round must never be 0 — a range whose average truncates to 0
    # (e.g. "0-0" / "0-1") or a plain 0/negative would ZeroDivide at the
    # mobile-sync entry point; every branch clamps to >= 1.
    ("0-0", 1),
    ("0-1", 1),
    (0, 1),
    (-5, 1),
    (None, 2),
])
def test_parse_cards_per_round(value, expected):
    settings = _Settings({"battle.cards_per_round": value}) if value is not None else None
    assert ms._parse_cards_per_round(settings)[0] == expected


@pytest.mark.parametrize("earned,earner,holder,expected", [
    (100, "A", "B", (50, {"B": 50})),   # even 50/50 split
    (101, "A", "B", (51, {"B": 50})),   # earner keeps the odd remainder, no XP lost
    (100, "A", "A", (100, {})),         # can't share with yourself
    (100, "A", None, (100, {})),        # XP-Share not configured
    (0, "A", "B", (0, {})),             # nothing to split
    (100, "A", "b", (50, {"b": 50})),   # distinct ids -> split applies
])
def test_xp_share_split_classic(earned, earner, holder, expected):
    settings = _Settings({"trainer.xp_share": holder, "trainer.xp_share_mode": "classic"})
    assert ms._xp_share_split(earned, earner, settings) == expected


def test_xp_share_split_classic_without_the_holder_shares_nothing():
    settings = _Settings({"trainer.xp_share": "gone", "trainer.xp_share_mode": "classic"})
    db = MagicMock()
    db.get_pokemon.side_effect = {"B": {"individual_id": "B"}}.get
    assert ms._xp_share_split(100, "A", settings, db=db) == (100, {})
    settings = _Settings({"trainer.xp_share": "B", "trainer.xp_share_mode": "classic"})
    assert ms._xp_share_split(100, "A", settings, db=db) == (50, {"B": 50})


def test_xp_share_split_oras_grants_full_xp_to_every_other_team_member():
    settings = _Settings({"trainer.xp_share_mode": "oras"})
    db = MagicMock()
    db.get_team.return_value = [
        {"individual_id": "A"}, {"individual_id": "B"}, {"individual_id": "C"}
    ]
    kept, targets = ms._xp_share_split(100, "A", settings, db=db)
    assert kept == 100                       # earner keeps its full, un-reduced XP
    assert targets == {"B": 100, "C": 100}   # every OTHER team member also earns full


def test_xp_share_split_oras_needs_db():
    settings = _Settings({"trainer.xp_share_mode": "oras"})
    assert ms._xp_share_split(100, "A", settings, db=None) == (100, {})


@pytest.fixture
def fixed_cp(monkeypatch):
    """Provide this test's CP seam without patching a shared module mock."""
    business = types.ModuleType("Ankimon.business")
    business.calculate_cp_from_dict = lambda data: 10
    monkeypatch.setitem(sys.modules, "Ankimon.business", business)
    monkeypatch.setattr(sys.modules["Ankimon"], "business", business, raising=False)


def test_commit_replay_defeat_applies_xp_share(monkeypatch, fixed_cp):
    """XP-Share parity on the MANUAL replay-resolve path: commit_replay_outcome
    ('defeat', ...) must split the battling companion's XP with the configured
    trainer.xp_share target, exactly like the bulk-resolve commit block. Without
    this the path grants the companion 100% and the XP-Share target nothing
    (finding: mobile_sync commit_replay_outcome). Default mode is classic, so
    the split is 50/50."""
    class _S:
        def __init__(self, d): self._d = dict(d)
        def get(self, k, default=None): return self._d.get(k, default)
        def set(self, k, v): self._d[k] = v

    # Spy on the attribution seam so we can see who got how much XP.
    calls = []
    monkeypatch.setattr(
        ms, "_attribute_xp_and_evs_to_companion",
        lambda cid, xp, evs, settings_obj, battles_fought=1, db=None, logger=None,
        *, xp_share=False, after_commit=None, defeated_id=None: calls.append((str(cid), xp, xp_share)),
    )

    settings = _S({"trainer.xp_share": "TARGET"})
    db = MagicMock()
    db.get_pending_mobile_count.return_value = 0
    enemy = MagicMock()
    outcome_data = {
        "enemy_pokemon": enemy,
        "battle_xp": 100,
        "total_xp": 100,
        "accumulated_evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "total_trainer_xp": 0,
        "gained_cash": 0,
        "companion_id": "COMP",
        "companion_name": "Comp",
        "companion_level": 5,
        "review_ids": [],
        "companion_fainted": False,
    }

    res = ms.commit_replay_outcome("defeat", outcome_data, db, settings, None, None)
    assert res.get("success") is True
    # Classic 50/50: the companion keeps half, the XP-Share target gets the other.
    # The share is written first (see commit_replay_outcome).
    assert calls == [("TARGET", 50, True), ("COMP", 50, False)]


def test_commit_replay_defeat_no_share_when_unset(monkeypatch, fixed_cp):
    """With XP-Share unset the manual replay-defeat path grants the companion the
    full battle XP and makes no second attribution call."""
    class _S:
        def __init__(self, d): self._d = dict(d)
        def get(self, k, default=None): return self._d.get(k, default)
        def set(self, k, v): self._d[k] = v

    calls = []
    monkeypatch.setattr(
        ms, "_attribute_xp_and_evs_to_companion",
        lambda cid, xp, evs, settings_obj, battles_fought=1, db=None, logger=None,
        *, xp_share=False, after_commit=None, defeated_id=None: calls.append((str(cid), xp, xp_share)),
    )

    settings = _S({})  # no trainer.xp_share
    db = MagicMock()
    db.get_pending_mobile_count.return_value = 0
    outcome_data = {
        "enemy_pokemon": MagicMock(),
        "battle_xp": 100, "total_xp": 100,
        "accumulated_evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "total_trainer_xp": 0, "gained_cash": 0,
        "companion_id": "COMP", "companion_name": "Comp", "companion_level": 5,
        "review_ids": [], "companion_fainted": False,
    }
    res = ms.commit_replay_outcome("defeat", outcome_data, db, settings, None, None)
    assert res.get("success") is True
    assert calls == [("COMP", 100, False)]


def test_normalize_ev_yield_renames_keys():
    assert ms._normalize_ev_yield({"attack": 4, "speed": 2, "hp": 1}) == {"atk": 4, "spe": 2, "hp": 1}
    assert ms._normalize_ev_yield({}) == {}


def test_answercard_after_records_desktop_review(monkeypatch):
    """F29 de-dupe: answerCard_after must record the just-resolved review's
    revlog id + card id into the mobile-sync exclusion set, so the next
    detect pass does not re-queue it as a mobile battle (double XP/catches)."""
    # card_hooks pulls the heavy singletons module (markdown/Qt) transitively;
    # stub it with just the two names the module binds at import.
    stub = types.ModuleType("Ankimon.singletons")
    stub.ankimon_tracker_obj = MagicMock()
    stub.reviewer_obj = MagicMock()
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", stub)
    monkeypatch.delitem(sys.modules, "Ankimon.card_hooks", raising=False)

    import Ankimon.card_hooks as ch

    ms.clear_desktop_session()

    class _Card:
        id = 42

    class _DB:
        def scalar(self, _sql, cid):
            return 9999 if cid == 42 else 0

    class _Sched:
        def answerButtons(self, _card):
            return 4

    rev = types.SimpleNamespace(
        mw=types.SimpleNamespace(col=types.SimpleNamespace(db=_DB(), sched=_Sched()))
    )

    try:
        ch.answerCard_after(rev, _Card(), ease=4)
        ids = ms.get_desktop_session_revlog_ids()
        assert 9999 in ids
    finally:
        ms.clear_desktop_session()


def test_commit_replay_mobile_cash_cap(monkeypatch, fixed_cp):
    """Verifies that commit_replay_outcome caps cash at 400 per day."""
    class _S:
        def __init__(self, d): self._d = dict(d)
        def get(self, k, default=None): return self._d.get(k, default)
        def set(self, k, v): self._d[k] = v


    from datetime import date
    today_str = str(date.today())

    # Mock the companion attribution call so it doesn't try to query the mock DB
    monkeypatch.setattr(
        ms, "_attribute_xp_and_evs_to_companion",
        lambda *args, **kwargs: None
    )

    settings = _S({
        "trainer.mobile_cash_earned_today": 380,
        "trainer.last_mobile_cash_reward_date": today_str,
        "trainer.cash_reward_interval": 5,
        "trainer.cash_reward_amount": 50,
        "trainer.mobile_reviews_resolved_since_payout": 0,
    })
    db = MagicMock()
    # All five reviews are still pending, and the commit resolves all five.
    db.execute.return_value.fetchall.return_value = [(i,) for i in range(1, 6)]
    db._get_connection.return_value.execute.return_value.rowcount = 5
    db.get_pending_mobile_count.return_value = 0
    outcome_data = {
        "enemy_pokemon": MagicMock(),
        "battle_xp": 100, "total_xp": 100,
        "accumulated_evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "total_trainer_xp": 0, "gained_cash": 0,
        "companion_id": "COMP", "companion_name": "Comp", "companion_level": 5,
        "review_ids": [1, 2, 3, 4, 5], "companion_fainted": False,
    }

    res = ms.commit_replay_outcome("defeat", outcome_data, db, settings, None, None)
    assert res.get("success") is True
    assert res.get("cash_gained") == 20


def test_run_mobile_battles_no_companions_or_main_pokemon(mobile_db, monkeypatch):
    """Verify that run_mobile_battles returns failure rather than crashing when no companion or main Pokémon is available."""
    db, _ = mobile_db

    # The empty-team path imports this UI port but must never open a window.
    # Supply it here instead of relying on integrity-test collection to stub
    # the production composition root for us.
    singletons = types.ModuleType("Ankimon.singletons")
    singletons.get_evo_window = MagicMock(side_effect=AssertionError("unexpected UI"))
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", singletons)
    
    # Mock services.db.get_all_pokemon_ids inside load_collected_pokemon_ids
    monkeypatch.setattr(db, "get_all_pokemon_ids", lambda: [])
    
    settings = _Settings({"mobile.inactive_companions": []})
    
    # Mode all
    res_all = ms.run_mobile_battles(
        reviews=[{"id": 1, "ease": 3}],
        commit=True,
        db=db,
        settings_obj=settings,
        tracker=None,
        trainer_card=None,
        main_pokemon=None
    )
    assert res_all.get("success") is False
    assert "No active companion or main Pokémon" in res_all.get("error")

    # Mode next (manual replay)
    db.execute = MagicMock()
    db.execute().fetchall.return_value = [(1, 100, 10, 3, 1000, 1, 12345)]
    res_next = ms.run_mobile_battles(
        reviews=None,
        commit=True,
        db=db,
        settings_obj=settings,
        tracker=None,
        trainer_card=None,
        main_pokemon=None,
        mode="next"
    )
    assert res_next.get("success") is False
    assert "No active companion or main Pokémon" in res_next.get("error")


def test_make_safe_clone_does_not_mask_stats_property(monkeypatch):
    """Verify load_active_team_clones clones safely without copying stats to __dict__, which would mask the dynamic stats property."""
    import sys
    import importlib
    sys.modules.pop("Ankimon.pyobj.pokemon_obj", None)
    importlib.invalidate_caches()
    import Ankimon.pyobj.pokemon_obj
    importlib.reload(Ankimon.pyobj.pokemon_obj)
    PokemonObject = Ankimon.pyobj.pokemon_obj.PokemonObject

    # Now patch calc_stat on the fresh, real class. ``stats`` passes the species
    # along (Shedinja is always 1 HP), so the stand-in takes it too.
    monkeypatch.setattr(
        PokemonObject,
        "calc_stat",
        lambda stat, val, level, iv, ev, nature, **species: 10 + ev,
    )
    
    p = PokemonObject(
        type=["Electric"], name="Pikachu", id=25, shiny=False, level=5,
        ability="Run Away", gender="M", growth_rate="Medium", captured_date=None,
        tier="Normal", individual_id="PIKA"
    )
    
    clones = ms.load_active_team_clones(None, _Settings(), p)
    p_clone = clones[0]
    assert "stats" not in p_clone.__dict__
    
    # Changing EV should change stats property dynamically
    old_hp_stat = p_clone.stats["hp"]
    p_clone.ev["hp"] = 252
    assert p_clone.stats["hp"] > old_hp_stat


def test_base_stats_validator_rejects_impossible_values():
    from Ankimon.functions.pokedex_functions import is_valid_base_stats

    valid = {"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90}
    assert is_valid_base_stats(valid)

    for invalid_value in (True, -1, float("nan"), float("inf"), "35", None):
        candidate = valid.copy()
        candidate["hp"] = invalid_value
        assert not is_valid_base_stats(candidate)

    partial = valid.copy()
    partial.pop("spe")
    assert not is_valid_base_stats(partial)


def test_diagnostics_uses_shared_base_stats_validator(mobile_db, monkeypatch):
    db, _ = mobile_db
    malformed = {
        "individual_id": "BAD-STATS",
        "name": "pikachu",
        "base_stats": {
            "hp": "35", "atk": "55", "def": "40",
            "spa": "50", "spd": "50", "spe": "90",
        },
    }
    db.save_pokemon(malformed)

    import importlib
    monkeypatch.delitem(sys.modules, "Ankimon.pyobj.db_diagnostics", raising=False)
    diagnostics = importlib.import_module("Ankimon.pyobj.db_diagnostics")
    cursor = db._get_connection().cursor()

    assert diagnostics._count_invalid_base_stats(db, cursor) == 1

    malformed["base_stats"] = {
        "hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90,
    }
    db.save_pokemon(malformed)
    assert diagnostics._count_invalid_base_stats(db, cursor) == 0


def test_load_active_team_clones_normalizes_malformed_ivs(mobile_db):
    db, _ = mobile_db
    pokemon_data = {
        "individual_id": "BAD-IV",
        "name": "pikachu",
        "id": 25,
        "shiny": False,
        "level": 5,
        "ability": "Static",
        "type": ["Electric"],
        "gender": "M",
        "growth_rate": "medium-fast",
        "captured_date": None,
        "tier": "Normal",
        "base_stats": {
            "hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90,
        },
        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "iv": {
            "hp": None,
            "atk": "unknown",
            "def": -4,
            "spa": 99,
            "spd": "12",
            "spe": 4.8,
        },
    }
    db.save_pokemon(pokemon_data)
    db.save_team([{"individual_id": "BAD-IV"}])

    clones = ms.load_active_team_clones(db, _Settings(), None)

    assert len(clones) == 1
    assert clones[0].iv == {
        "hp": 15, "atk": 15, "def": 0, "spa": 31, "spd": 12, "spe": 4,
    }


def test_attribute_xp_and_evs_defaults_missing_iv_to_15_and_ev_to_0(mobile_db, monkeypatch):
    """Verify that _attribute_xp_and_evs_to_companion defaults missing IVs to 15 and EVs to 0 instead of 0 for IVs."""
    db, _ = mobile_db
    pkmndata = {
        "individual_id": "TEST", "name": "Pikachu", "id": 25, "level": 5, "xp": 0,
        "base_stats": {"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90},
        "growth_rate": "medium-fast",
    }
    db.save_pokemon(pkmndata)
    
    import sys
    import importlib
    sys.modules.pop("Ankimon.pyobj.pokemon_obj", None)
    importlib.invalidate_caches()
    import Ankimon.pyobj.pokemon_obj
    importlib.reload(Ankimon.pyobj.pokemon_obj)
    PokemonObject = Ankimon.pyobj.pokemon_obj.PokemonObject

    monkeypatch.setattr(PokemonObject, "calc_stat", lambda *args, **kwargs: 10)
    
    ms._attribute_xp_and_evs_to_companion("TEST", 10, {}, _Settings(), db=db)
    
    updated = db.get_pokemon("TEST")
    assert updated["iv"] == {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
    assert updated["ev"] == {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}


def test_mobile_reward_keeps_legacy_hp_when_base_stats_cannot_be_resolved(monkeypatch):
    """Dropping the legacy ``hp`` key must not drop the HP it held (#975)."""
    import Ankimon.functions.pokedex_functions as pokedex

    monkeypatch.setattr(pokedex, "search_pokedex", lambda *args, **kwargs: None)
    record = {
        "individual_id": "LEGACY", "name": "notapokemon", "id": 99999,
        "level": 5, "xp": 0, "growth_rate": "medium-fast", "hp": 7,
    }

    ms._calculate_mobile_reward(record, 0, {}, _Settings(), 1, xp_share=True)

    assert "hp" not in record
    assert record["current_hp"] == 7


@pytest.fixture
def reward_stack(tmp_path, monkeypatch):
    """``_calculate_mobile_reward`` on the genuine stat and XP helpers.

    Like ``friendship_companion`` below: isolate the whole namespace so no
    stub or mock another test file left behind stands in for the real code.
    """
    import importlib
    from conftest import isolated_modules

    with isolated_modules("Ankimon", "aqt"):
        for name in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
            package = types.ModuleType(name)
            package.__path__ = [str(_SRC / name.replace(".", "/"))]
            package.__package__ = name
            sys.modules[name] = package
        sys.modules["aqt"] = None
        monkeypatch.setenv("ANKIMON_USER_PATH", str(tmp_path))
        yield types.SimpleNamespace(
            sync=importlib.import_module("Ankimon.functions.mobile_sync"),
            pokemon_functions=importlib.import_module("Ankimon.functions.pokemon_functions"),
        )


def test_mobile_reward_keeps_a_leveling_shedinja_at_one_hp(reward_stack):
    """A replayed mobile level-up recomputes max HP through ``calc_stat``.

    Levelling fully heals to the new max, so the formula's 74 was written back
    as the HP of a Pokemon whose maximum is 1 -- and revived a fainted
    Shedinja to 74 (#1109).
    """
    find_experience_for_level = reward_stack.pokemon_functions.find_experience_for_level
    level_up_xp = int(find_experience_for_level("erratic", 32, False)) + 1

    def shedinja(**state):
        return {
            "individual_id": "SHED",
            "name": "shedinja",
            "id": 292,
            "level": 32,
            "xp": 0,
            "growth_rate": "erratic",
            "base_stats": {
                "hp": 1, "atk": 90, "def": 45, "spa": 30, "spd": 30, "spe": 40,
            },
            "iv": {"hp": 31, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "ev": {"hp": 252, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "attacks": ["shadow-claw"],
            **state,
        }

    leveled = shedinja(current_hp=1)
    reward_stack.sync._calculate_mobile_reward(
        leveled, level_up_xp, {}, _Settings(), 1, xp_share=True
    )
    assert leveled["level"] == 33
    assert leveled["current_hp"] == 1
    assert leveled["stats"]["hp"] == 1

    # A level-up revives a fainted Pokemon: to its real maximum, 1.
    revived = shedinja(current_hp=0, battle_status="fainted")
    reward_stack.sync._calculate_mobile_reward(
        revived, level_up_xp, {}, _Settings(), 1, xp_share=True
    )
    assert revived["battle_status"] == "fighting"
    assert revived["current_hp"] == 1

    # Without a level-up the stored HP is kept, clamped to the real maximum.
    rested = shedinja(current_hp=1)
    reward_stack.sync._calculate_mobile_reward(
        rested, 0, {}, _Settings(), 1, xp_share=True
    )
    assert rested["level"] == 32
    assert rested["current_hp"] == 1
    assert rested["stats"]["hp"] == 1


@pytest.fixture
def friendship_companion(tmp_path, monkeypatch):
    """Real Pokemon objects and persisted records, without a running Anki UI."""
    import importlib
    from conftest import isolated_modules

    # Full-suite collection installs mocked Pokemon/business modules. Isolate
    # the complete namespace, including lazy imports used by stats and replay,
    # then restore it so this proof neither consumes nor leaks those stubs.
    with isolated_modules("Ankimon", "aqt"):
        for name in ("Ankimon", "Ankimon.functions", "Ankimon.pyobj"):
            package = types.ModuleType(name)
            package.__path__ = [str(_SRC / name.replace(".", "/"))]
            package.__package__ = name
            sys.modules[name] = package
        sys.modules["aqt"] = None
        monkeypatch.setenv("ANKIMON_USER_PATH", str(tmp_path))
        sync = importlib.import_module("Ankimon.functions.mobile_sync")
        registry = importlib.import_module("Ankimon.services").services
        database = importlib.import_module("Ankimon.pyobj.database_manager")
        PokemonObject = importlib.import_module("Ankimon.pyobj.pokemon_obj").PokemonObject
        db = database.AnkimonDB(_Logger(), db_path=str(tmp_path / "ankimon.db"))
        registry.populate(db=db, logger=_Logger(), settings=_Settings())

        def create(individual_id="COMP", friendship=255, held_item=None, active=False, shiny=False):
            pokemon = PokemonObject(
                individual_id=individual_id, name="pikachu", id=25, level=50,
                type=["Electric"], ability="static", shiny=shiny, gender="M",
                growth_rate="medium-fast", tier="Normal", captured_date=None,
                base_stats={"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90},
                attacks=["thundershock"], friendship=friendship, held_item=held_item,
                pokemon_defeated=4,
            )
            if active:
                db.save_main_pokemon(pokemon.to_dict())
                registry.main_pokemon = pokemon
            else:
                db.save_pokemon(pokemon.to_dict())
            return pokemon

        try:
            yield types.SimpleNamespace(create=create, db=db, sync=sync, services=registry)
        finally:
            db.close()


@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize("gift", [False, True])
@pytest.mark.parametrize("shiny", [False, True])
def test_replay_history_uses_selected_companion(friendship_companion, monkeypatch, shiny, gift, known):
    state = friendship_companion
    main = state.create(active=True, shiny=not shiny)
    main.gift_id = None if gift else "two"
    selected = state.create(individual_id="OTHER", shiny=shiny)
    if gift:
        state.db.save_pokemon({**selected.to_dict(), "gift_id": "one"})
    state.db.save_team([{"individual_id": p.individual_id} for p in (main, selected)])
    state.db.queue_mobile_battles([{"id": 100, "cid": 10, "ease": 3, "time": 5000, "type": 1}])
    host = types.ModuleType("aqt")
    host.mw = None
    monkeypatch.setitem(sys.modules, "aqt", host)
    encounter = main.to_dict()
    encounter.update(base_experience=7, battle_status="fighting", ev_yield={})
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *args: encounter.copy())
    _bash_turns(monkeypatch, state, lambda turn: False, win_on=1)
    settings = _Settings({"battle.cards_per_round": 1})
    replay = state.sync.resolve_next(
        selected.individual_id, state.db, settings, None, None, main, day_cutoff=1,
    )
    assert replay["result"]["companion_id"] == selected.individual_id
    assert replay["result"]["companion_shiny"] is shiny
    assert replay["result"]["companion_gift"] is gift
    if not known:  # The active Pokemon stands in for a companion without a name.
        replay["current_pending_outcome"]["companion_name"] = ""
    result = state.sync.commit_replay_outcome(
        "defeat", replay["current_pending_outcome"], state.db, settings, None, main,
    )
    assert result.get("success"), result
    row, = state.db.get_mobile_history()
    look = (shiny, gift) if known else (not shiny, not gift)
    assert (row["companion_shiny"], row["companion_gift"]) == look
    assert ("gift_id" in state.db.get_pokemon("OTHER")) is gift
    assert state.db.get_pending_mobile_count() == 0


@pytest.mark.parametrize("trainer_level", [49, 50])
@pytest.mark.parametrize("chosen", ["LOCKED", ""])
def test_a_locked_gift_fights_no_phone_battle(friendship_companion, monkeypatch, chosen, trainer_level):
    """Not from the team, and not when the page names it (#1435)."""
    state = friendship_companion
    _stub_mobile_host()
    main = state.create(individual_id="MAIN", active=True)
    locked = state.create(individual_id="LOCKED")
    state.db.save_pokemon({**locked.to_dict(), "unlock_level": 50})
    state.db.save_team([{"individual_id": "LOCKED"}])
    state.db.set_config_value("trainer.level", trainer_level)
    _queue(state.db, 1)
    _encounter(monkeypatch, state, main)
    _bash_turns(monkeypatch, state, lambda turn: False, win_on=1)
    shown = _preview(state, chosen, main, _Settings({"battle.cards_per_round": 1}))
    assert shown["companion_id"] == ("MAIN" if trainer_level < 50 else "LOCKED")


# --- Move-use evolutions (Stantler -> Wyrdeer) on mobile ----------------------
# A use counts when the move lands (functions/condition_evolutions.py), on the
# preview and the commit alike, and is saved with that battle's rewards: in one
# transaction, exactly once, and shown on the live main only after it commits.


def _stub_mobile_host():
    """A host without Anki, plus the UI modules a commit refreshes."""
    host = types.ModuleType("aqt")
    host.mw = None
    sys.modules["aqt"] = host  # The fixture's isolated namespace restores it.
    for name, callbacks in (
        ("Ankimon.menu_buttons", ("update_mobile_badge",)),
        ("Ankimon.singletons", ("get_evo_window", "notify_stats_changed")),
    ):
        stub = types.ModuleType(name)
        for callback in callbacks:
            setattr(stub, callback, lambda *args: None)
        sys.modules[name] = stub


def _stantler(state, *, count, active, individual_id="STANTLER"):
    """A Stantler that knows only Psyshield Bash, saved with ``count`` uses."""
    pokemon = state.create(individual_id=individual_id, active=active)
    pokemon.id, pokemon.name = 234, "stantler"
    pokemon.attacks, pokemon.evo_condition = ["psyshieldbash"], count
    if active:
        state.db.save_main_pokemon(pokemon.to_dict())
    else:
        state.db.save_pokemon(pokemon.to_dict())
    return pokemon


def _bash_turns(monkeypatch, state, landed, *, win_on=None):
    """Script the engine: turn N lands per ``landed``; the enemy faints on ``win_on``."""
    import importlib

    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    tracked = []

    def simulate(companion, enemy, user_move, enemy_move, reset, engine_state, grade,
                 track_move=None):
        tracked.append(track_move)
        turn = (engine_state or 0) + 1
        if win_on == turn:
            enemy.hp = 0
        info = {"user_move": "psyshieldbash", "user_move_landed": landed(turn)}
        return info, turn, 0, 1, 0, []

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", simulate)
    monkeypatch.setattr(
        state.sync, "_mobile_turn_moves", lambda *args: ("psyshieldbash", "splash")
    )
    return tracked


def _encounter(monkeypatch, state, template):
    encounter = template.to_dict()
    encounter.update(
        id=143, name="snorlax", base_experience=7, battle_status="fighting", ev_yield={},
    )
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *args: encounter.copy())


def _queue(db, count, first=500):
    db.queue_mobile_battles([
        {"id": first + n, "cid": 10 + n, "ease": 3, "time": 5000, "type": 1}
        for n in range(count)
    ])


def _preview(state, companion_id, main, settings):
    return state.sync.resolve_next(
        companion_id, state.db, settings, None, None, main, day_cutoff=1,
    )["current_pending_outcome"]


@pytest.mark.parametrize("bulk", [False, True], ids=["replay", "bulk"])
@pytest.mark.parametrize("active", [False, True], ids=["teammate", "main"])
def test_mobile_counts_landed_uses_once_with_the_battle(
    friendship_companion, monkeypatch, bulk, active,
):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = state.create(individual_id="MAIN", active=True)
    battler = _stantler(state, count=18, active=active)
    if active:
        main = battler
    db.save_team([{"individual_id": battler.individual_id}])
    _queue(db, 3)
    _encounter(monkeypatch, state, battler)
    # A miss, then two hits. The last one wins.
    tracked = _bash_turns(monkeypatch, state, lambda turn: turn != 1, win_on=3)
    settings = _Settings({"battle.cards_per_round": 1})

    pending = _preview(state, battler.individual_id, main, settings)
    # The engine is asked to report Bash on every turn, preview and commit alike.
    assert tracked == ["psyshieldbash"] * 3
    assert _preview(state, battler.individual_id, main, settings)["move_uses"] == (
        pending["move_uses"]
    ) == {battler.individual_id: [234, 2]}
    assert db.get_pokemon(battler.individual_id)["evo_condition"] == 18

    if bulk:
        result = state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
    else:
        result = state.sync.commit_replay_outcome("defeat", pending, db, settings, None, main)
    assert result.get("success"), result
    assert db.get_pending_mobile_count() == 0
    assert db.get_pokemon(battler.individual_id)["evo_condition"] == 20
    live_main = state.services.main_pokemon
    if active:
        assert live_main.evo_condition == 20
    else:
        assert live_main.individual_id == "MAIN"
        assert "evo_condition" not in db.get_pokemon("MAIN")

    # The same preview again (a second click, or one the bulk run resolved).
    history = len(db.get_mobile_history())
    again = state.sync.commit_replay_outcome("defeat", pending, db, settings, None, main)
    assert again["success"] is False and again["stale"] is True
    assert db.get_pokemon(battler.individual_id)["evo_condition"] == 20
    assert len(db.get_mobile_history()) == history


@pytest.mark.parametrize("bulk", [False, True], ids=["replay", "bulk"])
@pytest.mark.parametrize(
    ("damage", "faint_on", "win_on", "counts"),
    [
        ([30, 19], None, 2, True),
        ([30, 18], None, 2, False),
        ([30, -10, 19], None, 3, True),  # Pain Split's healing gives none back
        ([30, 30], 2, None, False),
        ([30, 30], None, 1, False),  # two battles
    ],
    ids=["enough", "too-little", "healed", "fainted", "two-battles"],
)
def test_mobile_counts_the_hp_a_galarian_yamask_loses(
    friendship_companion, monkeypatch, bulk, damage, faint_on, win_on, counts,
):
    import importlib

    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    yamask = state.create(individual_id="YAMASK", active=True)
    yamask.id, yamask.name = 10179, "yamaskgalar"
    db.save_main_pokemon(yamask.to_dict())
    db.save_team([{"individual_id": "YAMASK"}])
    _queue(db, len(damage))
    _encounter(monkeypatch, state, yamask)
    turns = iter(damage)

    def simulate(companion, enemy, user_move, enemy_move, reset, engine_state, grade,
                 track_move=None):
        turn = (engine_state or 0) + 1
        if turn == faint_on:
            companion.hp = 0
        if turn == win_on:
            enemy.hp = 0
        info = {"instructions": [["damage", "user", next(turns)], ["damage", "opponent", 99]]}
        return info, turn, 0, 1, 0, []

    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", simulate)
    monkeypatch.setattr(state.sync, "_mobile_turn_moves", lambda *args: ("tackle", "tackle"))
    settings = _Settings({"battle.cards_per_round": 1})

    if bulk:
        result = state.sync.resolve_all(db, settings, None, None, yamask, day_cutoff=1)
        assert result.get("success"), result
    else:
        while db.get_pending_mobile_count():
            pending = _preview(state, "YAMASK", yamask, settings)
            result = state.sync.commit_replay_outcome(
                "defeat", pending, db, settings, None, yamask
            )
            assert result.get("success"), result
    assert (db.get_pokemon("YAMASK").get("evo_condition") or 0) == int(counts)


@pytest.mark.parametrize("ending", ["catch", "lost"])
def test_a_caught_or_lost_replay_still_counts_its_uses(
    friendship_companion, monkeypatch, ending,
):
    import importlib

    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    battler = _stantler(state, count=5, active=True)
    _queue(db, 2)
    _encounter(monkeypatch, state, battler)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=2)
    pending = _preview(state, battler.individual_id, battler, _Settings({"battle.cards_per_round": 1}))
    assert pending["move_uses"] == {battler.individual_id: [234, 2]}
    if ending == "lost":
        pending["companion_fainted"] = True  # "Continue" commits a lost battle as a defeat

    choice = "catch" if ending == "catch" else "defeat"
    caught = []
    encounters = importlib.import_module("Ankimon.functions.encounter_functions")
    monkeypatch.setattr(
        encounters, "save_caught_pokemon", lambda pokemon, **kwargs: caught.append(pokemon),
    )
    result = state.sync.commit_replay_outcome(choice, pending, db, _Settings(), None, battler)
    assert len(caught) == (choice == "catch")
    assert result.get("success"), result
    assert db.get_pokemon(battler.individual_id)["evo_condition"] == 7
    assert state.services.main_pokemon.evo_condition == 7


def test_a_failed_replay_commit_rolls_back_rewards_and_uses(
    friendship_companion, monkeypatch,
):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=19, active=True)
    _queue(db, 1)
    review_id = db.get_next_pending_mobile_batch(limit=1)[0]["queue_id"]
    pending = {
        "enemy_pokemon": state.create(individual_id="ENEMY"), "battle_xp": 10,
        "total_xp": 10, "accumulated_evs": {}, "total_trainer_xp": 0,
        "companion_id": main.individual_id, "companion_name": "Stantler",
        "companion_level": main.level, "review_ids": [review_id],
        "move_uses": {main.individual_id: [234, 1]}, "db_identity": db.identity_token(),
    }
    commit_uses = state.sync._commit_move_uses

    def fail_after_writing(*args):
        commit_uses(*args)
        raise RuntimeError("injected failure")

    def commit():
        return state.sync.commit_replay_outcome("defeat", pending, db, _Settings(), None, main)

    with monkeypatch.context() as patched:
        patched.setattr(state.sync, "_commit_move_uses", fail_after_writing)
        failed = commit()
    assert failed["success"] is False and failed["stale"] is False
    assert db.get_pending_mobile_count() == 1
    assert db.get_main_pokemon()["xp"] == main.xp == 0
    assert db.get_main_pokemon()["evo_condition"] == main.evo_condition == 19
    assert db.get_mobile_history() == []

    assert commit()["success"]
    assert db.get_pending_mobile_count() == 0
    assert db.get_main_pokemon()["xp"] == main.xp == 10
    assert db.get_main_pokemon()["evo_condition"] == main.evo_condition == 20
    assert len(db.get_mobile_history()) == 1


def test_a_bulk_rollback_leaves_the_live_main_untouched_and_awards_once(
    friendship_companion, monkeypatch,
):
    import sqlite3

    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=19, active=True)
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 1)
    _encounter(monkeypatch, state, main)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    settings = _Settings({"battle.automatic_battle": 2, "battle.cards_per_round": 1})

    def resolve():
        return state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)

    db.execute("""
        CREATE TRIGGER fail_bash BEFORE UPDATE ON captured_pokemon
        WHEN json_extract(new.data, '$.evo_condition') > 19
        BEGIN SELECT RAISE(ABORT, 'counter write failed'); END
    """).close()
    with pytest.raises(sqlite3.IntegrityError, match="counter write failed"):
        resolve()
    assert db.get_pending_mobile_count() == 1
    assert main.xp == db.get_main_pokemon()["xp"] == 0
    assert main.pokemon_defeated == db.get_main_pokemon()["pokemon_defeated"] == 4
    assert main.evo_condition == db.get_main_pokemon()["evo_condition"] == 19

    db.execute("DROP TRIGGER fail_bash").close()
    result = resolve()
    assert result["xp_gained"] > 0
    assert main.xp == db.get_main_pokemon()["xp"] == result["xp_gained"]
    assert main.pokemon_defeated == db.get_main_pokemon()["pokemon_defeated"] == 5
    assert main.evo_condition == db.get_main_pokemon()["evo_condition"] == 20
    assert db.get_pending_mobile_count() == 0


def test_a_bulk_rollback_pays_trainer_xp_and_cash_once(friendship_companion, monkeypatch):
    """Trainer XP, cash and the payout counter live outside the save's
    transaction (config + trainer card), so they may only change after it
    commits; a rolled-back run that is retried must pay them exactly once."""
    import types
    from datetime import date

    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=3, active=True)
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 2)
    _encounter(monkeypatch, state, main)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    settings = _Settings({
        "battle.cards_per_round": 1, "battle.automatic_battle": 2,
        "trainer.xp": 0, "trainer.total_xp": 0, "trainer.cash": 0,
        "trainer.cash_reward_interval": 1, "trainer.cash_reward_amount": 10,
        # Today's payouts already started, so no start-of-day reset happens.
        "trainer.last_mobile_cash_reward_date": str(date.today()),
        "trainer.mobile_cash_earned_today": 0,
    })
    card = types.SimpleNamespace(xp=0, total_xp=0, cash=0, check_level_up=lambda: None)
    paid_keys = ("trainer.xp", "trainer.total_xp", "trainer.cash",
                 "trainer.mobile_cash_earned_today",
                 "trainer.mobile_reviews_resolved_since_payout")
    before = {key: settings.get(key) for key in paid_keys}

    def resolve():
        return state.sync.resolve_all(db, settings, None, card, main, day_cutoff=1)

    real_mark = db.mark_mobile_battle_resolved

    def fail_late(review_id):
        raise RuntimeError("late failure")

    monkeypatch.setattr(db, "mark_mobile_battle_resolved", fail_late)
    with pytest.raises(RuntimeError, match="late failure"):
        resolve()
    assert db.get_pending_mobile_count() == 2
    assert {key: settings.get(key) for key in paid_keys} == before
    assert (card.xp, card.total_xp, card.cash) == (0, 0, 0)

    monkeypatch.setattr(db, "mark_mobile_battle_resolved", real_mark)
    result = resolve()
    assert db.get_pending_mobile_count() == 0
    assert result["cash_gained"] == settings.get("trainer.cash") == card.cash > 0
    assert settings.get("trainer.xp") == card.xp > 0
    assert settings.get("trainer.total_xp") == card.total_xp == card.xp


def test_a_bulk_run_counts_each_companions_own_uses(friendship_companion, monkeypatch):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    first = _stantler(state, count=3, active=True, individual_id="FIRST")
    second = _stantler(state, count=7, active=False, individual_id="SECOND")
    db.save_team([{"individual_id": "FIRST"}, {"individual_id": "SECOND"}])
    _queue(db, 3)
    _encounter(monkeypatch, state, first)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    # Each one-turn battle picks the next companion: FIRST, SECOND, FIRST.
    picks = iter(["FIRST", "SECOND", "FIRST"])

    def pick(team, enemy):
        wanted = next(picks)
        return next(c for c in team if c.individual_id == wanted)

    monkeypatch.setattr(state.sync, "select_best_companion", pick)
    settings = _Settings({"battle.cards_per_round": 1, "battle.automatic_battle": 2})

    result = state.sync.resolve_all(db, settings, None, None, first, day_cutoff=1)
    assert result["success"] and result["resolved"] == 3, result
    assert db.get_pokemon("FIRST")["evo_condition"] == first.evo_condition == 5
    assert db.get_pokemon("SECOND")["evo_condition"] == 8
    assert second.evo_condition == 7  # not the live main: only its record changes


def test_a_preview_resolved_by_a_bulk_run_is_stale(friendship_companion, monkeypatch):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=10, active=True)
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 2)
    _encounter(monkeypatch, state, main)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=2)
    settings = _Settings({"battle.cards_per_round": 1})

    pending = _preview(state, main.individual_id, main, settings)
    assert state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)["success"]
    after_bulk = db.get_main_pokemon()
    assert after_bulk["evo_condition"] == 12

    stale = state.sync.commit_replay_outcome("defeat", pending, db, settings, None, main)
    assert stale["stale"] is True
    assert db.get_main_pokemon() == after_bulk


def test_estimates_count_nothing(friendship_companion, monkeypatch):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=10, active=True)
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 2)
    _encounter(monkeypatch, state, main)
    tracked = _bash_turns(monkeypatch, state, lambda turn: True)

    state.sync.run_mobile_battles(
        commit=False, db=db, settings_obj=_Settings({"battle.cards_per_round": 1}),
        tracker=None, trainer_card=None, main_pokemon=main, day_cutoff=1,
    )
    # Tracked like a commit, so the estimate plays the same battle...
    assert tracked == ["psyshieldbash", "psyshieldbash"]
    # ...but saves nothing.
    assert db.get_main_pokemon()["evo_condition"] == main.evo_condition == 10
    assert db.get_pending_mobile_count() == 2


def test_a_companion_that_evolved_since_the_preview_gets_xp_but_no_uses(
    friendship_companion, monkeypatch,
):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = state.create(individual_id="MAIN", active=True)
    battler = _stantler(state, count=18, active=False)
    db.save_team([{"individual_id": battler.individual_id}])
    _queue(db, 2)
    _encounter(monkeypatch, state, battler)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=2)
    pending = _preview(state, battler.individual_id, main, _Settings({"battle.cards_per_round": 1}))
    with db.pokemon_reward_transaction(battler.individual_id) as record:
        record.update(id=899, name="wyrdeer")  # evolved from the PC meanwhile
        record.pop("evo_condition")

    assert state.sync.commit_replay_outcome(
        "defeat", pending, db, _Settings(), None, main,
    )["success"]
    record = db.get_pokemon(battler.individual_id)
    assert record["xp"] > 0
    assert "evo_condition" not in record


def test_a_replay_from_another_save_is_stale(friendship_companion, monkeypatch):
    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=10, active=True)
    _queue(db, 1)
    _encounter(monkeypatch, state, main)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    pending = _preview(state, main.individual_id, main, _Settings({"battle.cards_per_round": 1}))
    pending["db_identity"] = ("another-profile.db", 0)

    result = state.sync.commit_replay_outcome("defeat", pending, db, _Settings(), None, main)
    assert result["success"] is False and result["stale"] is True
    assert db.get_pending_mobile_count() == 1
    assert db.get_main_pokemon()["evo_condition"] == 10


@pytest.mark.parametrize("stale", [False, True])
def test_a_queued_replay_commit_reports_only_after_the_worker_commits(
    friendship_companion, monkeypatch, stale,
):
    import importlib

    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=19, active=True)
    _queue(db, 1)
    _encounter(monkeypatch, state, main)
    _bash_turns(monkeypatch, state, lambda turn: True, win_on=1)
    settings = _Settings({"battle.cards_per_round": 1, "battle.automatic_battle": 2})
    pending = _preview(state, main.individual_id, main, settings)
    jobs, results = [], []
    scheduler = importlib.import_module("Ankimon.background_ops")
    monkeypatch.setattr(scheduler, "run_query", lambda *job: jobs.append(job))

    ack = state.sync.commit_replay_outcome(
        "defeat", pending, db, settings, None, main, on_complete=results.append,
    )
    assert ack == {"loading": True}
    assert not results and db.get_pending_mobile_count() == 1
    assert main.evo_condition == 19
    task, success, failure = jobs.pop()
    if stale:
        state.sync.resolve_all(db, settings, None, None, main, day_cutoff=1)
        counted = db.get_main_pokemon()["evo_condition"]
        with pytest.raises(state.sync.StaleMobileReplay) as error:
            task()
        failure(error.value)
        assert results == [{"success": False, "error": str(error.value), "stale": True}]
        assert db.get_main_pokemon()["evo_condition"] == main.evo_condition == counted
    else:
        remaining = task()
        # Committed, but the live main changes only on the GUI-thread callback.
        assert db.get_main_pokemon()["evo_condition"] == 20
        assert main.evo_condition == 19
        success(remaining)
        assert results[0]["success"] and results[0]["remaining"] == 0
        assert main.evo_condition == 20
        assert main.xp == db.get_main_pokemon()["xp"] > 0


def test_the_real_engine_reports_the_landed_uses_mobile_counts(
    friendship_companion, monkeypatch,
):
    """No scripted battles: the engine's own markers drive the mobile count."""
    import importlib

    state = friendship_companion
    db = state.db
    _stub_mobile_host()
    main = _stantler(state, count=0, active=True)
    main.level = 30
    db.save_main_pokemon(main.to_dict())
    db.save_team([{"individual_id": main.individual_id}])
    _queue(db, 60)  # more than the battle needs, so that it ends
    encounter = main.to_dict()
    encounter.update(
        id=143, name="snorlax", level=30, attacks=["splash"], base_experience=7,
        battle_status="fighting", ev_yield={}, individual_id="WILD",
        base_stats={"hp": 160, "atk": 110, "def": 65, "spa": 65, "spd": 110, "spe": 30},
        type=["Normal"], ability="thickfat",
    )
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *args: encounter.copy())
    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    simulate = bridge.simulate_battle_with_poke_engine
    landed = []

    def spy(*args, **kwargs):
        results = simulate(*args, **kwargs)
        landed.append((kwargs.get("track_move"), results[0]["user_move_landed"]))
        return results

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", spy)
    settings = _Settings({"battle.cards_per_round": 1})
    pending = _preview(state, main.individual_id, main, settings)

    assert not pending["unfinished"]
    assert landed and all(move == "psyshieldbash" for move, _ in landed)
    hits = sum(1 for _, hit in landed if hit)
    assert pending["move_uses"].get(main.individual_id, [234, 0])[1] == hits
    assert state.sync.commit_replay_outcome(
        "defeat", pending, db, settings, None, main,
    )["success"]
    assert (db.get_main_pokemon().get("evo_condition") or 0) == hits
    assert (main.evo_condition or 0) == hits > 0


@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("starting_friendship", [250, 255, 900])
@pytest.mark.parametrize("held_item,expected_gain", [(None, 7), ("soothe-bell", 10)])
@pytest.mark.parametrize("battles_fought", [0, 1])
def test_mobile_friendship_accumulates_past_255(
    friendship_companion, monkeypatch,
    active, starting_friendship, held_item, expected_gain, battles_fought,
):
    """Mobile rewards preserve high friendship through the DB and live state."""
    state = friendship_companion
    db = state.db
    pokemon = state.create(
        friendship=starting_friendship, held_item=held_item, active=active,
    )
    # An odd base gain proves Soothe Bell still truncates its 1.5x bonus.
    # Zero victories alone must not classify a battling companion as XP Share.
    def friendship_roll(low, high):
        assert (low, high) == (5, 9)
        return 7

    monkeypatch.setattr(state.sync.random, "randint", friendship_roll)

    for award in (1, 2):
        state.sync._attribute_xp_and_evs_to_companion(
            pokemon.individual_id, 10, {}, _Settings(), db=db,
            battles_fought=battles_fought,
        )
        stored = db.get_pokemon(pokemon.individual_id)
        assert stored["friendship"] == starting_friendship + award * expected_gain
        assert stored["pokemon_defeated"] == 4 + award * battles_fought
        assert stored["xp"] == 10 * award
        if active:
            assert pokemon.friendship == stored["friendship"]
            assert db.get_main_pokemon()["friendship"] == stored["friendship"]


def test_mobile_empty_award_preserves_high_friendship(
    friendship_companion, monkeypatch,
):
    state = friendship_companion
    db = state.db
    pokemon = state.create(friendship=900, active=True)
    before = db.get_pokemon(pokemon.individual_id)

    def unexpected_gain(*args):
        pytest.fail("An empty mobile award must not roll a friendship gain")

    monkeypatch.setattr(state.sync.random, "randint", unexpected_gain)
    state.sync._attribute_xp_and_evs_to_companion(
        pokemon.individual_id, 0, {}, _Settings(), battles_fought=0, db=db,
    )

    assert db.get_pokemon(pokemon.individual_id) == before
    assert pokemon.friendship == 900


@pytest.mark.parametrize("active_recipient", ["COMP", "TARGET"])
@pytest.mark.parametrize("mode", ["classic", "oras"])
@pytest.mark.parametrize("held_item", [None, "soothe-bell"])
@pytest.mark.parametrize("share_roll", [1, 2])
def test_replay_xp_share_preserves_uncapped_friendship(
    friendship_companion, monkeypatch, active_recipient, mode, held_item, share_roll,
):
    """Both share modes award 1–2 friendship; battling still awards 5–9."""
    state = friendship_companion
    db = state.db
    companion = state.create(active=active_recipient == "COMP")
    target = state.create(
        individual_id="TARGET", friendship=900, held_item=held_item,
        active=active_recipient == "TARGET",
    )
    db.save_team([
        {"individual_id": companion.individual_id}, {"individual_id": target.individual_id},
    ])
    rolls = []

    def friendship_roll(low, high):
        rolls.append((low, high))
        assert (low, high) in ((5, 9), (1, 2))
        return 7 if (low, high) == (5, 9) else share_roll

    monkeypatch.setattr(state.sync.random, "randint", friendship_roll)
    # The replay's main-thread callback only refreshes UI here; keep the real
    # attribution, XP split, Pokemon stat updates and SQLite writes under test.
    for name, callback in (
        ("Ankimon.menu_buttons", "update_mobile_badge"),
        ("Ankimon.singletons", "notify_stats_changed"),
    ):
        stub = types.ModuleType(name)
        setattr(stub, callback, lambda *args: None)
        # The fixture's isolated namespace owns and restores these modules.
        sys.modules[name] = stub

    outcome = {
        "enemy_pokemon": companion, "battle_xp": 100, "total_xp": 100,
        "accumulated_evs": {}, "total_trainer_xp": 0,
        "companion_id": companion.individual_id, "companion_name": "Pikachu",
        "companion_level": companion.level, "review_ids": [],
        "companion_fainted": False,
    }
    result = state.sync.commit_replay_outcome(
        "defeat", outcome, db, _Settings({
            "trainer.xp_share": target.individual_id, "trainer.xp_share_mode": mode,
        }),
        None, state.services.main_pokemon,
    )

    assert result.get("success") is True, result
    stored_companion = db.get_pokemon(companion.individual_id)
    stored_target = db.get_pokemon(target.individual_id)
    assert stored_companion["friendship"] == 262
    expected_gain = int(share_roll * 1.5) if held_item == "soothe-bell" else share_roll
    assert stored_target["friendship"] == 900 + expected_gain
    # The XP-Share target is rewarded first, then the battling companion.
    assert rolls == [(1, 2), (5, 9)]
    expected_xp = 50 if mode == "classic" else 100
    assert stored_companion["xp"] == stored_target["xp"] == expected_xp
    assert stored_companion["pokemon_defeated"] == 5
    assert stored_target["pokemon_defeated"] == 4
    assert state.services.main_pokemon.friendship == db.get_main_pokemon()["friendship"]


@pytest.mark.parametrize("mode", ["classic", "oras"])
def test_bulk_xp_share_uses_reduced_friendship_once_per_batch(
    friendship_companion, monkeypatch, mode,
):
    """Two simulated wins retain the existing one-award-per-recipient batching."""
    import importlib

    state = friendship_companion
    db = state.db
    companion = state.create(shiny=True)
    target = state.create(individual_id="TARGET", friendship=900, held_item="soothe-bell")
    db.save_team([
        {"individual_id": companion.individual_id}, {"individual_id": target.individual_id},
    ])
    db.queue_mobile_battles([
        {"id": 1000 + i, "cid": 100 + i, "ease": 3, "time": 5000, "type": 1}
        for i in range(2)
    ])
    settings = _Settings({
        "battle.cards_per_round": 1, "battle.automatic_battle": 2,
        "trainer.xp_share": target.individual_id, "trainer.xp_share_mode": mode,
    })
    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    # Fix only encounter selection and battle outcome; exercise the production
    # history aggregation, share routing, friendship awards and SQLite writes.
    encounter = companion.to_dict()
    encounter.update(shiny=False, base_experience=7, battle_status="fighting", ev_yield={})
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a, **k: encounter.copy())
    monkeypatch.setattr(state.sync, "select_best_companion", lambda team, enemy: team[0])

    def win_battle(companion, enemy, *args, **kwargs):
        enemy.hp = 0
        return None, None, None, None, 1

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", win_battle)
    rolls = []

    def friendship_roll(low, high):
        rolls.append((low, high))
        assert (low, high) in ((5, 9), (1, 2))
        return 7 if (low, high) == (5, 9) else 2

    monkeypatch.setattr(state.sync.random, "randint", friendship_roll)
    host = types.ModuleType("aqt")
    host.mw = None
    sys.modules["aqt"] = host
    for name, callbacks in (
        ("Ankimon.menu_buttons", ("update_mobile_badge",)),
        ("Ankimon.singletons", ("get_evo_window", "notify_stats_changed")),
    ):
        stub = types.ModuleType(name)
        for callback in callbacks:
            setattr(stub, callback, lambda *args: None)
        sys.modules[name] = stub

    result = state.sync.run_mobile_battles(
        commit=True, db=db, settings_obj=settings, tracker=None,
        trainer_card=None, main_pokemon=None, day_cutoff=1,
    )

    assert result["success"] is True, result
    assert result["resolved"] == 2
    assert [row["companion_shiny"] for row in db.get_mobile_history()] == [True, True]
    assert db.get_pending_mobile_count() == 0
    assert db.get_pokemon(companion.individual_id)["friendship"] == 262
    assert db.get_pokemon(target.individual_id)["friendship"] == 903
    assert db.get_pokemon(companion.individual_id)["pokemon_defeated"] == 6
    assert db.get_pokemon(target.individual_id)["pokemon_defeated"] == 4
    assert rolls == [(5, 9), (1, 2)]


def test_generate_encounter_passes_levels_explicitly(monkeypatch):
    """_generate_encounter forwards the trainer/main levels as kwargs and never
    swaps encounter_functions' module globals (a worker thread doing so would
    race desktop encounters on the GUI thread)."""
    import Ankimon.functions.encounter_functions as ef

    sentinel_tc, sentinel_mp = object(), object()
    monkeypatch.setattr(ef, "trainer_card", sentinel_tc)
    monkeypatch.setattr(ef, "main_pokemon", sentinel_mp)
    seen = {}

    def fake_generate(level, tracker, *args, **kwargs):
        seen.update(kwargs)
        seen["globals"] = (ef.trainer_card, ef.main_pokemon)
        raise RuntimeError("captured")  # lands in the Pikachu fallback

    monkeypatch.setattr(ef, "generate_random_pokemon", fake_generate)

    res = ms._generate_encounter(
        10, ms.TempTracker(3), set(), None, None,
        types.SimpleNamespace(level=7), types.SimpleNamespace(level=42),
    )
    assert (seen["trainer_level"], seen["main_level"]) == (7, 42)
    assert seen["globals"] == (sentinel_tc, sentinel_mp)
    assert res["name"] == "Pikachu"


def _make_serialised_evo_window():
    """Fake EvoWindow modelling single-active-offer semantics and when_idle."""

    class _SerialisedEvoWindow:
        _supports_evolution_queue = True

        def __init__(self):
            self.active_offer = None
            self.offered = []
            self._callbacks = []

        def is_offering(self):
            return self.active_offer is not None

        def when_idle(self, callback):
            if not self.is_offering():
                callback()
                return
            if callback not in self._callbacks:
                self._callbacks.append(callback)

        def ask_pokemon_evo(self, individual_id, prevo_id, evo_id):
            assert self.active_offer is None, (
                f"Overwrote active evolution offer {self.active_offer} with "
                f"{(individual_id, prevo_id, evo_id)}"
            )
            offer = (individual_id, prevo_id, evo_id)
            self.active_offer = offer
            self.offered.append(offer)

        def dismiss(self):
            self.active_offer = None
            while self.active_offer is None and self._callbacks:
                cb = self._callbacks.pop(0)
                cb()

    return _SerialisedEvoWindow()


def _setup_dual_levelup_batch(state, monkeypatch, evo_window):
    """Queue 1 win that levels both a Bulbasaur battler and Charmander XP-Share target to 16."""
    import importlib

    db = state.db
    pf = importlib.import_module("Ankimon.functions.pokemon_functions")
    need_xp = int(pf.find_experience_for_level("medium-slow", 16, False)) + 5

    battler = state.create(individual_id="COMP", active=True)
    target = state.create(individual_id="TARGET")
    for pkmn, pid, name in ((battler, 1, "bulbasaur"), (target, 4, "charmander")):
        record = pkmn.to_dict()
        record.update(id=pid, name=name, level=15, xp=0, growth_rate="medium-slow")
        if pkmn is battler:
            db.save_main_pokemon(record)
            battler.id, battler.name, battler.level, battler.xp = pid, name, 15, 0
            battler.growth_rate = "medium-slow"
        else:
            db.save_pokemon(record)
    db.save_team([{"individual_id": "COMP"}, {"individual_id": "TARGET"}])
    db.queue_mobile_battles([{"id": 1000, "cid": 100, "ease": 3, "time": 5000, "type": 1}])

    settings = _Settings({
        "battle.cards_per_round": 1,
        "battle.automatic_battle": 2,
        "trainer.xp_share": "TARGET",
        "trainer.xp_share_mode": "classic",
    })
    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    encounter = battler.to_dict()
    encounter.update(
        id=143, name="snorlax", shiny=False, base_experience=need_xp * 2,
        level=100, battle_status="fighting", ev_yield={},
    )
    monkeypatch.setattr(state.sync, "_generate_encounter", lambda *a, **k: encounter.copy())
    monkeypatch.setattr(state.sync, "select_best_companion", lambda team, enemy: team[0])
    business = importlib.import_module("Ankimon.business")
    monkeypatch.setattr(business, "calc_experience", lambda *a, **k: need_xp * 2)

    def win_battle(companion, enemy, *args, **kwargs):
        enemy.hp = 0
        return None, None, None, None, 1

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", win_battle)
    host = types.ModuleType("aqt")
    host.mw = None
    sys.modules["aqt"] = host
    for name, callbacks in (
        ("Ankimon.menu_buttons", ("update_mobile_badge",)),
        ("Ankimon.singletons", ("get_evo_window", "notify_stats_changed")),
    ):
        stub = types.ModuleType(name)
        for callback in callbacks:
            setattr(stub, callback, lambda *args: None)
        sys.modules[name] = stub
    monkeypatch.setattr(state.services.ui, "get_evolution_window", lambda: evo_window)
    return db, settings


def test_bulk_level_ups_serialise_evolution_offers(friendship_companion, monkeypatch):
    """When both battler and XP-Share recipient level up to evolve, offers open one at a time."""
    state = friendship_companion
    evo_window = _make_serialised_evo_window()
    db, settings = _setup_dual_levelup_batch(state, monkeypatch, evo_window)
    try:
        result = state.sync.run_mobile_battles(
            commit=True, db=db, settings_obj=settings, tracker=None,
            trainer_card=None, main_pokemon=state.services.main_pokemon, day_cutoff=1,
        )
        assert result["success"] is True, result
        assert db.get_pokemon("COMP")["level"] == 16
        assert db.get_pokemon("TARGET")["level"] == 16
        # Only the first eligible companion is offered immediately.
        assert evo_window.offered == [("COMP", 1, 2)]
        assert evo_window.active_offer == ("COMP", 1, 2)

        # Resolving/dismissing the first offer advances to the XP-Share recipient.
        evo_window.dismiss()
        assert evo_window.offered == [("COMP", 1, 2), ("TARGET", 4, 5)]
        assert evo_window.active_offer == ("TARGET", 4, 5)

        evo_window.dismiss()
        assert evo_window.active_offer is None
    finally:
        state.sync.clear_pending_evolution_checks()


def test_queued_evolution_offer_revalidates_committed_record(friendship_companion, monkeypatch):
    """A queued recipient is re-read from the DB before showing its offer."""
    state = friendship_companion
    evo_window = _make_serialised_evo_window()
    db, settings = _setup_dual_levelup_batch(state, monkeypatch, evo_window)
    try:
        result = state.sync.run_mobile_battles(
            commit=True, db=db, settings_obj=settings, tracker=None,
            trainer_card=None, main_pokemon=state.services.main_pokemon, day_cutoff=1,
        )
        assert result["success"] is True, result
        assert evo_window.offered == [("COMP", 1, 2)]

        # Give the XP-Share recipient an Everstone while COMP's offer is open.
        with db.pokemon_reward_transaction("TARGET") as record:
            record["everstone"] = True

        evo_window.dismiss()
        assert evo_window.offered == [("COMP", 1, 2)]
        assert evo_window.active_offer is None
    finally:
        state.sync.clear_pending_evolution_checks()


def test_queued_evolution_offer_skips_after_db_switch(friendship_companion, monkeypatch):
    """A profile/DB switch while the first offer is open must cancel queued offers."""
    state = friendship_companion
    evo_window = _make_serialised_evo_window()
    db, settings = _setup_dual_levelup_batch(state, monkeypatch, evo_window)
    try:
        result = state.sync.run_mobile_battles(
            commit=True, db=db, settings_obj=settings, tracker=None,
            trainer_card=None, main_pokemon=state.services.main_pokemon, day_cutoff=1,
        )
        assert result["success"] is True, result
        assert evo_window.offered == [("COMP", 1, 2)]

        state.services.db = None
        evo_window.dismiss()
        assert evo_window.offered == [("COMP", 1, 2)]
        assert evo_window.active_offer is None
    finally:
        state.services.db = db
        state.sync.clear_pending_evolution_checks()


def test_undo_invalidates_open_and_queued_mobile_evolution_offers(
    friendship_companion, monkeypatch
):
    """Undoing a mobile batch closes any bound offer and drops queued checks."""
    import importlib

    state = friendship_companion
    mobile_undo = importlib.import_module("Ankimon.functions.mobile_undo")
    evo_window = _make_serialised_evo_window()
    evo_window.bound = None
    evo_window.invalidated = []

    def bind_mobile_offer(db_obj, action):
        evo_window.bound = (db_obj, action)

    def invalidate_mobile_offer(db_obj, action=None):
        evo_window.invalidated.append((db_obj, action))
        if evo_window.bound == (db_obj, action):
            evo_window.bound = None
            evo_window.dismiss()

    evo_window.bind_mobile_offer = bind_mobile_offer
    evo_window.invalidate_mobile_offer = invalidate_mobile_offer

    db, settings = _setup_dual_levelup_batch(state, monkeypatch, evo_window)
    monkeypatch.setattr(state.services, "evo_window", evo_window)
    try:
        result = state.sync.run_mobile_battles(
            commit=True, db=db, settings_obj=settings, tracker=None,
            trainer_card=None, main_pokemon=state.services.main_pokemon, day_cutoff=1,
        )
        assert result["success"] is True, result
        assert evo_window.offered == [("COMP", 1, 2)]
        assert evo_window.active_offer == ("COMP", 1, 2)
        assert evo_window.bound is not None

        latest = mobile_undo.latest(db)
        assert latest is not None
        assert mobile_undo.undo(db, latest["id"]) == 1

        # Both Bulbasaur and Charmander are back to level 15, the active offer
        # was dismissed, and Charmander's queued check did not open an offer.
        assert db.get_pokemon("COMP")["level"] == 15
        assert db.get_pokemon("TARGET")["level"] == 15
        assert evo_window.active_offer is None
        assert evo_window.offered == [("COMP", 1, 2)]
        assert len(evo_window.invalidated) == 1
    finally:
        state.sync.clear_pending_evolution_checks()
