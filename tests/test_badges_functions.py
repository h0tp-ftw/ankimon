"""
Tests for badges_functions — the post-registry testing story.

Contrast this file with tests/test_encounter_functions.py and
tests/test_database_manager.py: those must stub ``aqt``, ``anki`` and a dozen
internal ``Ankimon.*`` modules in ``sys.modules`` by hand before they can even
import the code under test, and that mock list rots whenever an import changes.

Because badges_functions.py now reads its database from the aqt-free ``services``
registry instead of ``from aqt import mw``, this file needs none of that. A plain
import (the Ankimon namespace comes from conftest.py) and ``services.db = FakeDB()``
is the whole setup. No Anki runtime, no sys.modules surgery.
"""

import json
import struct
from pathlib import Path

import pytest

# Plain imports. Binding the module objects here (rather than re-importing inside
# each test) also makes the file robust to other test modules mutating
# sys.modules during collection.
from Ankimon.services import services
from Ankimon.functions import badges_functions as bf

ADDON = Path(__file__).resolve().parents[1] / "src/Ankimon"


class FakeDB:
    """Stand-in for AnkimonDB exposing only what badges_functions touches."""

    def __init__(self, migrated=True, badges=None):
        self._migrated = migrated
        self._badges = badges if badges is not None else []
        self.saved = []

    def is_migrated(self):
        return self._migrated

    def get_all_badges(self):
        return list(self._badges)

    def save_badge(self, key, value):
        self.saved.append((key, value))


class FailOnceBadgeDB(FakeDB):
    """Raise on the first badge write, then persist normally."""

    def __init__(self):
        super().__init__(migrated=True)
        self.failures_remaining = 1

    def save_badge(self, key, value):
        if self.failures_remaining:
            self.failures_remaining -= 1
            raise RuntimeError("forced badge persistence failure")
        super().save_badge(key, value)


class FakeCollection:
    def __init__(self, note_id):
        self.db = self
        self.note_id = note_id

    def scalar(self, query, card_id):
        assert "SELECT nid FROM cards" in query
        return self.note_id


@pytest.fixture(autouse=True)
def clean_registry():
    """Isolate each test: empty registry before and after."""
    services.reset()
    yield
    services.reset()


def test_get_achieved_badges_returns_only_achieved():
    services.db = FakeDB(
        migrated=True,
        badges=[
            {"badge_id": 1, "achieved": True},
            {"badge_id": 2, "achieved": 0},      # not achieved
            {"badge_id": 5, "achieved": "true"},
        ],
    )
    assert bf.get_achieved_badges() == [1, 5]


def test_get_achieved_badges_falls_back_to_json_when_not_migrated(tmp_path, monkeypatch):
    services.db = FakeDB(migrated=False)
    badge_file = tmp_path / "badges.json"
    badge_file.write_text(json.dumps([7, 9]))
    # badgebag_path was imported into the module's namespace; redirect it.
    monkeypatch.setattr(bf, "badgebag_path", str(badge_file))

    assert bf.get_achieved_badges() == [7, 9]


def test_receive_badge_marks_and_persists():
    db = FakeDB(migrated=True)
    services.db = db
    achievements = {str(i): False for i in range(1, 69)}

    result = bf.receive_badge(3, achievements)

    assert result["3"] is True
    assert ("3", {"id": 3, "achieved": True}) in db.saved


def test_handle_review_count_achievement_awards_milestone():
    services.db = FakeDB(migrated=True)
    achievements = {str(i): False for i in range(1, 69)}

    result = bf.handle_review_count_achievement(100, achievements)

    assert result["1"] is True  # 100 reviews -> badge 1


def test_handle_review_count_achievement_ignores_below_first_milestone():
    services.db = FakeDB(migrated=True)
    achievements = {str(i): False for i in range(1, 69)}

    result = bf.handle_review_count_achievement(99, achievements)

    assert all(value is False for value in result.values())


def test_handle_review_count_achievement_awards_overshot_milestone():
    """A burst of reviews can skip the exact milestone; 150 must still earn badge 1."""
    services.db = FakeDB(migrated=True)
    achievements = {str(i): False for i in range(1, 69)}

    result = bf.handle_review_count_achievement(150, achievements)

    assert {key for key, value in result.items() if value} == {"1"}


def test_handle_review_count_achievement_awards_every_passed_milestone():
    services.db = FakeDB(migrated=True)
    achievements = {str(i): False for i in range(1, 69)}

    result = bf.handle_review_count_achievement(2500, achievements)

    assert {key for key, value in result.items() if value} == {
        "1", "2", "3", "4", "12", "13",
    }


def test_handle_review_count_achievement_skips_already_held_badges():
    """Past the top milestone every further review must stay write-free."""
    db = FakeDB(migrated=True)
    services.db = db
    achievements = {str(i): False for i in range(1, 69)}
    for badge in ("1", "2", "3", "4", "12", "13"):
        achievements[badge] = True

    bf.handle_review_count_achievement(5000, achievements)

    assert db.saved == []


def test_handle_review_count_achievement_tolerates_non_numeric_count():
    """get_total_reviews() forwards col.db.scalar(), which can be None."""
    services.db = FakeDB(migrated=True)
    achievements = {str(i): False for i in range(1, 69)}

    result = bf.handle_review_count_achievement(None, achievements)

    assert all(value is False for value in result.values())


def test_check_for_badge_is_pure():
    assert bf.check_for_badge({"5": True}, 5) is True
    assert bf.check_for_badge({"5": True}, 6) is False


def test_badge_11_candidate_survives_failed_persistence_and_retries(monkeypatch):
    services.db = FailOnceBadgeDB()
    achievements = {str(i): False for i in range(1, 69)}
    pending = {"42"}
    saved_candidate_states = []

    monkeypatch.setattr(
        bf,
        "get_pending_badge_11_candidates",
        lambda db: set(pending),
    )

    def save_candidates(db, candidates):
        pending.clear()
        pending.update(candidates)
        saved_candidate_states.append(set(candidates))

    monkeypatch.setattr(bf, "save_pending_badge_11_candidates", save_candidates)
    col = FakeCollection(note_id=42)

    bf.check_and_award_badge_11_on_review(
        col, services.db, achievements, card_id=7
    )

    assert achievements["11"] is False
    assert pending == {"42"}
    assert saved_candidate_states == []

    bf.check_and_award_badge_11_on_review(
        col, services.db, achievements, card_id=7
    )

    assert achievements["11"] is True
    assert pending == set()
    assert saved_candidate_states == [set()]


# --- Badge pictures -----------------------------------------------------------


def test_every_badge_can_be_saved_and_has_a_name():
    names = json.loads((ADDON / "addon_files/badges.json").read_text(encoding="utf-8"))
    assert [int(badge) for badge in names] == list(range(1, bf.LAST_BADGE + 1))

    services.db = db = FakeDB()
    achievements = {str(badge): True for badge in names}
    bf.receive_badge(1, achievements)
    assert {key for key, _ in db.saved} == set(names)


def test_own_badges_come_with_the_add_on():
    web_page = ADDON / "ankimon_profile_web"
    for badge in bf.OWN_BADGES:
        picture = (web_page / bf.badge_sprite(badge)).resolve()
        header = picture.read_bytes()[:24]
        assert header.startswith(b"\x89PNG"), picture
        assert struct.unpack(">II", header[16:24]) == (144, 144), picture
    folder = ADDON / "addon_sprites/badges"
    assert {int(path.stem) for path in folder.glob("*.png")} == bf.OWN_BADGES


def test_gym_badges_come_from_the_downloaded_sprites():
    assert bf.badge_sprite(7) == "../user_files/sprites/badges/7.png"
    assert bf.badge_sprite(bf.VISITOR_BADGE) == "../user_files/sprites/badges/46.png"


def test_the_profile_and_the_trainer_card_find_the_picture_of_an_own_badge():
    from types import SimpleNamespace

    from Ankimon.ankimon_profile_web.card_export import picture_file
    from Ankimon.ankimon_profile_web.profile_data import ProfileData

    data = ProfileData.__new__(ProfileData)
    data.addon_dir = ADDON
    data.trainer_card = SimpleNamespace(badges=[7, bf.MEW_BADGE])
    grid = {badge["id"]: badge for badge in data._badge_grid()}

    assert grid[bf.MEW_BADGE]["unlocked"]
    assert bf.RAPIDASH_BADGE not in grid  # Still a secret
    url = grid[bf.MEW_BADGE]["sprite"]
    assert picture_file(url, ADDON, ADDON / "user_files").is_file()
