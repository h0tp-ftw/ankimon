import json
from typing import List, Set

from ..resources import badgebag_path
from ..services import services


# Earned by using a healing item.
HEALING_BADGE = 20
# Earned by opening every Settings section with the arrow keys.
SETTINGS_TOUR_BADGE = 21
# Earned by exporting the trainer card.
SHOW_OFF_BADGE = 32
# Earned by the rare sightings in the Ankidex.
VISITOR_BADGE = 46
HO_OH_BADGE = 48
DITTO_BADGE = 64
MEW_BADGE = 68
RAPIDASH_BADGE = 69
# Earned by finding Diancie in the hidden menu of battle replays, or meeting it.
DIANCIE_BADGE = 60
# The Profile leaves these out until the player earns them, and never counts them.
SECRET_BADGES = frozenset(
    {
        HEALING_BADGE,
        SETTINGS_TOUR_BADGE,
        SHOW_OFF_BADGE,
        VISITOR_BADGE,
        HO_OH_BADGE,
        DITTO_BADGE,
        DIANCIE_BADGE,
        MEW_BADGE,
        RAPIDASH_BADGE,
    }
)
# Ankimon's own badges. Their pictures ship with the add-on (``addon_sprites/badges``).
# The others are Gym Badges from the downloaded sprites.
OWN_BADGES = frozenset({MEW_BADGE, RAPIDASH_BADGE})
LAST_BADGE = 69
# The badges for each sighting in ankidex/sightings.js
SIGHTING_BADGES = {
    "mew": (VISITOR_BADGE, MEW_BADGE),
    "rapidash": (VISITOR_BADGE, RAPIDASH_BADGE),
    "hooh": (VISITOR_BADGE, HO_OH_BADGE),
    "ditto": (DITTO_BADGE,),
}


def _warned_badge_write_failures():
    """Per-session set on ``services`` keyed by save identity token."""
    warned = getattr(services, "_warned_badge_write_failures", None)
    if warned is None:
        warned = set()
        services._warned_badge_write_failures = warned
    return warned


def _is_readonly_or_unwritable_error(error) -> bool:
    if isinstance(error, PermissionError):
        return True
    code = getattr(error, "sqlite_errorcode", None)
    if code is not None and (code & 0xFF) in (
        3,  # SQLITE_PERM
        8,  # SQLITE_READONLY
        10,  # SQLITE_IOERR
        13,  # SQLITE_FULL
        14,  # SQLITE_CANTOPEN
    ):
        return True
    text = str(error).lower()
    return any(
        marker in text
        for marker in (
            "readonly",
            "read-only",
            "permission denied",
            "unable to open database",
        )
    )


def _save_identity(db):
    identity_fn = getattr(db, "identity_token", None)
    if callable(identity_fn):
        try:
            return identity_fn()
        except Exception:
            pass
    return (str(getattr(db, "db_path", "")), id(db))


def _report_badge_write_failure(db, target, error):
    """Log badge write errors and warn once per save identity if unwritable."""
    import logging

    detail = f"Failed to save badge {target}: {error}"
    logging.error(detail)
    logger = getattr(services, "logger", None)
    if logger is not None and callable(getattr(logger, "log", None)):
        logger.log("error", detail)

    if db is None or not _is_readonly_or_unwritable_error(error):
        return
    identity = _save_identity(db)
    warned = _warned_badge_write_failures()
    if identity in warned:
        return
    warned.add(identity)

    message = (
        "Ankimon could not save your badge progress because the save file could "
        "not be written. Check that your Ankimon save file and folder are writable."
    )
    ui = getattr(services, "ui", None)
    if ui is None or not callable(getattr(ui, "warn", None)):
        return
    try:
        run_on_main = getattr(ui, "run_on_main", None)
        if callable(run_on_main):
            run_on_main(lambda msg=message: ui.warn(msg))
        else:
            ui.warn(message)
    except Exception:
        pass


def badge_sprite(badge_num) -> str:
    """The picture of a badge, as a path from the folder of a web page."""
    folder = "addon_sprites" if badge_num in OWN_BADGES else "user_files/sprites"
    return f"../{folder}/badges/{badge_num}.png"


def get_achieved_badges() -> List[int]:
    """Gets list of achieved badge IDs from the database."""
    db = services.db

    if db.is_migrated():
        badges = db.get_all_badges()
        # Filter for only achieved badges
        return [
            int(b["badge_id"])
            for b in badges
            if b.get("achieved") in [True, 1, "true", "True"]
        ]

    # Fallback to JSON for backwards compatibility
    try:
        with open(badgebag_path, "r", encoding="utf-8") as json_file:
            return json.load(json_file)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def populate_achievements_from_badges(achievements):
    """Populates achievements dict from stored badges."""
    try:
        for badge_num in get_achieved_badges():
            achievements[str(badge_num)] = True
    except Exception:
        pass
    return achievements


def check_for_badge(achievements, rec_badge_num):
    return achievements.get(str(rec_badge_num), False)


def save_badges(badges_collection: List[int]):
    """Saves badges collection to the database."""
    db = services.db

    # Clear existing badges and save new ones
    # Each badge is saved with its ID as the key
    for badge_num in badges_collection:
        db.save_badge(str(badge_num), {"id": badge_num, "achieved": True})


def receive_badge(badge_num, achievements):
    """Awards a badge and saves to database atomically."""
    # Build the collection
    badges_collection = []
    for num in range(1, LAST_BADGE + 1):
        if achievements.get(str(num)) is True:
            badges_collection.append(int(num))
    badges_collection.append(badge_num)

    db = services.db
    if db is None:
        # No database - just update memory (fallback)
        achievements[str(badge_num)] = True
        return achievements

    # Use existing db methods if available
    try:
        # First clear existing badges
        # This assumes db has a clear_badges() or similar method
        # If not, you'll need to add it or use raw SQL
        current_badges = db.get_all_badges()
        for badge in current_badges:
            # Delete each badge (or implement a clear method)
            pass

        # Then save all badges
        for badge_num_to_save in badges_collection:
            db.save_badge(
                str(badge_num_to_save), {"id": badge_num_to_save, "achieved": True}
            )
        _warned_badge_write_failures().discard(_save_identity(db))
    except Exception as e:
        _report_badge_write_failure(db, badge_num, e)
        return achievements

    achievements[str(badge_num)] = True
    return achievements


def earn_badge(badge_num) -> bool:
    """Award a badge for something done on a screen. True only when it is new."""
    from ..events import events

    achievements = services.achievements
    if services.db is None or achievements is None:
        return False
    if check_for_badge(achievements, badge_num):
        return False
    receive_badge(badge_num, achievements)
    earned = bool(check_for_badge(achievements, badge_num))
    if earned:
        events.emit("badge", badge=badge_num)
    return earned


# Badge awarded once the day's review count reaches each threshold ("100 Cards
# in one Session" ... see addon_files/badges.json). Module-level so the table is
# not rebuilt on every answered card.
_REVIEW_COUNT_MILESTONES = {
    100: 1,
    200: 2,
    300: 3,
    500: 4,
    1000: 12,
    2000: 13,
}


def handle_review_count_achievement(review_count, achievements):
    """Award every review-count milestone badge the count has reached.

    Uses ``>=`` rather than an exact-match lookup because a burst of reviews can
    skip the exact milestone integer (101 reviews must still earn the 100 badge).
    """
    try:
        review_count = int(review_count)
    except (TypeError, ValueError):
        return achievements

    for count_required, badge_to_award in _REVIEW_COUNT_MILESTONES.items():
        if review_count >= count_required and not check_for_badge(
            achievements, badge_to_award
        ):
            achievements = receive_badge(badge_to_award, achievements)

    return achievements


def get_pending_badge_11_candidates(db) -> Set[str]:
    """
    Retrieves stored note IDs that are candidates for Badge 11.
    These are cards that have been either:
    - Unsuspended (was suspended before)
    - Untagged (had 'leech' tag removed)
    But haven't been reviewed yet.
    """
    try:
        row = db.execute(
            "SELECT value FROM metadata WHERE key = 'badge_11_candidates'"
        ).fetchone()
        if row and row[0]:
            return set(json.loads(row[0]))
    except Exception:
        pass
    return set()


def save_pending_badge_11_candidates(db, candidates: Set[str]):
    """Saves pending Badge 11 candidates to metadata."""
    _save_metadata(db, "badge_11_candidates", list(candidates))


def _save_metadata(db, key: str, value):
    """Helper to upsert a key-value pair into the metadata table."""
    conn = None
    was_in_transaction = False
    try:
        value_str = json.dumps(value) if not isinstance(value, str) else value
        conn = db._get_connection()
        was_in_transaction = bool(getattr(conn, "in_transaction", False))
        conn.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
            (key, value_str),
        )
        conn.commit()
        _warned_badge_write_failures().discard(_save_identity(db))
    except Exception as e:
        try:
            if (
                conn is not None
                and not was_in_transaction
                and getattr(conn, "in_transaction", False)
            ):
                conn.rollback()
        except Exception:
            pass
        _report_badge_write_failure(db, f"metadata:{key}", e)


def _get_metadata(db, key: str, default=None):
    """Helper to retrieve a value from the metadata table."""
    try:
        row = db.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        if row and row[0]:
            return json.loads(row[0])
    except Exception:
        pass
    return default


def check_unleeched_cards(col, db, achievements):
    """
    Tracks cards that were previously leeches.

    Badge 11 is awarded when EITHER condition is met:
    1. A leech card that was suspended is unsuspended
    OR
    2. A card with the 'leech' tag has the tag removed

    AND the card is reviewed at least once after the change.

    Cards that meet condition 1 or 2 are stored as "candidates"
    until they are reviewed.
    """
    # Use explicit None checks so empty achievements dict ({}) doesn't cause early return
    if col is None or db is None or achievements is None:
        return

    # Skip if badge already awarded
    if check_for_badge(achievements, 11):
        return

    try:
        # Get suspended card IDs with their note IDs in a single query
        # This replaces the N+1 pattern of listing all cids then querying each nid
        suspended_rows = col.db.all("SELECT id, nid FROM cards WHERE queue = -1")
        suspended_nids = {str(row[1]) for row in suspended_rows if row[1] is not None}

        # Get current cards with leech tag
        current_leech_nids = {str(nid) for nid in col.find_notes("tag:leech")}

        # Load stored tracking data
        stored_candidates = get_pending_badge_11_candidates(db)

        # --- Check for newly unsuspended leech cards (Condition 1) ---
        # Only a note that was both tagged as a leech and suspended at the
        # previous snapshot qualifies. Tracking every suspended card would let
        # an unrelated manual suspension earn the leech achievement.
        prev_suspended = _get_metadata(db, "prev_suspended_leech_nids", set())
        prev_suspended_leech_nids = (
            set(prev_suspended) if isinstance(prev_suspended, (list, set)) else set()
        )

        newly_unsuspended = prev_suspended_leech_nids - suspended_nids

        # Add these as candidates (unless they already are)
        if newly_unsuspended:
            # Verify notes still exist with a single query
            nid_list = [int(nid) for nid in newly_unsuspended]
            placeholders = ",".join("?" * len(nid_list))
            existing_rows = (
                col.db.all(
                    f"SELECT id FROM notes WHERE id IN ({placeholders})", *nid_list
                )
                if nid_list
                else []
            )
            existing_nids = {str(row[0]) for row in existing_rows}

            for nid in newly_unsuspended:
                if nid in existing_nids:
                    stored_candidates.add(str(nid))

        # Save only currently suspended leech notes for the next comparison.
        _save_metadata(
            db,
            "prev_suspended_leech_nids",
            list(suspended_nids & current_leech_nids),
        )

        # --- Check for newly untagged cards (Condition 2) ---
        # Load previously leeched cards from metadata
        # Ensure we always work with sets by coercing the result
        prev_leech = _get_metadata(db, "prev_leech_nids", set())
        prev_leech_nids = (
            set(prev_leech) if isinstance(prev_leech, (list, set)) else set()
        )

        # Find cards that WERE leeched but ARE NOT leeched anymore
        newly_untagged = prev_leech_nids - current_leech_nids

        # Add these as candidates (unless they already are)
        if newly_untagged:
            # Verify notes still exist with a single query
            nid_list = [int(nid) for nid in newly_untagged]
            placeholders = ",".join("?" * len(nid_list))
            existing_rows = (
                col.db.all(
                    f"SELECT id FROM notes WHERE id IN ({placeholders})", *nid_list
                )
                if nid_list
                else []
            )
            existing_nids = {str(row[0]) for row in existing_rows}

            for nid in newly_untagged:
                if nid in existing_nids:
                    stored_candidates.add(str(nid))

        # Save current leech IDs for next comparison
        _save_metadata(db, "prev_leech_nids", list(current_leech_nids))

        # Save updated candidates
        save_pending_badge_11_candidates(db, stored_candidates)

        # Note: Badge 11 is NOT awarded here.
        # It will be awarded when the card is reviewed
        # (see check_and_award_badge_11_on_review below)

    except Exception:
        # Silent fail - don't break Anki functionality
        pass


def check_and_award_badge_11_on_review(col, db, achievements, card_id):
    """
    Called when a card is reviewed.
    If the card is in the candidates list, award Badge 11.
    """
    # Use explicit None checks so empty achievements dict ({}) doesn't cause early return
    if col is None or db is None or achievements is None:
        return

    if check_for_badge(achievements, 11):
        return

    try:
        # Get the note ID for this card
        note_id = col.db.scalar("SELECT nid FROM cards WHERE id = ?", card_id)
        if not note_id:
            return

        note_id_str = str(note_id)

        # Get pending candidates
        candidates = get_pending_badge_11_candidates(db)

        # If this card is a candidate, award the badge first. Persistence can
        # fail without marking the achievement, so only remove the candidate
        # after success; otherwise a later review must be able to retry.
        if note_id_str in candidates:
            receive_badge(11, achievements)
            if check_for_badge(achievements, 11):
                candidates.remove(note_id_str)
                save_pending_badge_11_candidates(db, candidates)

    except Exception:
        pass


def update_leech_tracking_on_review(col, db, achievements, card_id):
    """
    Called after a card is reviewed to check if it qualifies for Badge 11.
    This should be called from answerCard_after in card_hooks.py.
    """
    check_and_award_badge_11_on_review(col, db, achievements, card_id)
