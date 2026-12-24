"""Party (active team) membership helpers shared by the Pokémon PC.

The six-slot team lives in the ``team`` table of :class:`AnkimonDB` and is the
single source of truth read by the Deck Browser overview grid, the reviewer
team-cycling hotkey, XP Share, mobile sync and the web Team screen. This module
is the aqt-free write seam the Pokémon PC uses to add and remove members, so
the ordering and capacity rules live in one place.

Nothing here imports Qt. Feedback goes back to the caller as a
:class:`TeamChange` whose ``outcome`` the UI maps to a translated message.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from ..services import services

#: Maximum number of Pokémon in the party, mirroring the main-series games and
#: ``ankimon_profile_web.profile_data.MAX_TEAM_SIZE``.
MAX_TEAM_SIZE = 6

#: Default ``expected_occupant``: the caller does not check who is in the slot.
ANY_OCCUPANT = object()


@dataclass(frozen=True)
class TeamChange:
    """Result of an add, remove, move or swap request against the party.

    Parameters
    ----------
    ok : bool
        True when the team table was rewritten.
    outcome : str
        One of ``"added"``, ``"removed"``, ``"moved"``, ``"swapped"``,
        ``"team_full"``, ``"already_on_team"``, ``"not_on_team"``,
        ``"missing_pokemon"``, ``"party_changed"`` or ``"db_error"``.
    slot : int, optional
        1-based slot the Pokémon occupies after the change (``"added"``,
        ``"moved"``, ``"swapped"`` and ``"already_on_team"`` outcomes),
        otherwise ``None``.
    pruned : int
        Number of stale team rows (ids with no matching Pokémon) dropped while
        rewriting. Zero when nothing was rewritten.
    replaced : str, optional
        For ``"swapped"``: id of the former occupant that went back to the PC.
    """

    ok: bool
    outcome: str
    slot: Optional[int] = None
    pruned: int = 0
    replaced: Optional[str] = None


def _log(level: str, message: str, logger=None) -> None:
    """Log through ``logger`` or the shared service logger, never raising.

    Parameters
    ----------
    level : str
        Log level understood by ``ShowInfoLogger.log``.
    message : str
        Text to record.
    logger : object, optional
        Explicit logger; defaults to ``services.logger`` when ``None``.
    """
    target = logger if logger is not None else services.logger
    if target is None:
        return
    try:
        target.log(level, message)
    except Exception:
        pass


def get_team_ids(db, *, strict: bool = False) -> list[str]:
    """Return the ordered individual ids stored in the team table.

    Parameters
    ----------
    db : AnkimonDB
        Database to read from.
    strict : bool, optional
        When True a failing read raises instead of returning an empty list.
        Writers must use this: an empty list would otherwise be written back
        as the new team and wipe the saved party.

    Returns
    -------
    list of str
        Ids in slot order. Entries are not checked against the collection, so
        a released Pokémon's stale id is still returned (see
        :func:`load_party` for the resolved view).

    Raises
    ------
    Exception
        Whatever ``db.get_team`` raised, when ``strict`` is True.
    """
    try:
        rows = db.get_team() or []
    except Exception as e:
        if strict:
            raise
        _log("error", f"Could not read the team table: {e}")
        return []
    ids: list[str] = []
    for row in rows:
        ind_id = row.get("individual_id") if isinstance(row, dict) else None
        if ind_id:
            ids.append(str(ind_id))
    return ids


def existing_ids(db, ids: list[str]) -> set[str]:
    """Return the subset of ``ids`` that still has a ``captured_pokemon`` row.

    Existence is checked by id alone, so an unreadable (corrupt) record still
    counts as present and is never pruned from the team by mistake.

    Parameters
    ----------
    db : AnkimonDB
        Database to query.
    ids : list of str
        Candidate individual ids.

    Returns
    -------
    set of str
        Ids with a matching row.
    """
    if not ids:
        return set()
    placeholders = ",".join("?" for _ in ids)
    cursor = db.execute(
        f"SELECT individual_id FROM captured_pokemon WHERE individual_id IN ({placeholders})",
        tuple(ids),
    )
    return {str(row[0]) for row in cursor.fetchall()}


def load_party(db, logger=None, ids=None, *, strict: bool = False) -> list[dict[str, Any]]:
    """Resolve the team to full Pokémon records in slot order.

    Parameters
    ----------
    db : AnkimonDB
        Database to read from.
    logger : object, optional
        Logger for skipped entries; defaults to ``services.logger``.
    ids : list of str, optional
        Team ids already read with :func:`get_team_ids`; saves a second read.
    strict : bool, optional
        When True a failing read raises instead of returning an empty list,
        so the caller can tell "could not load" from "no party".

    Returns
    -------
    list of dict
        Records from ``captured_pokemon`` in slot order, at most
        :data:`MAX_TEAM_SIZE`. Ids with no row at all are skipped and logged.
        A row that exists but cannot be read is kept as a placeholder record
        (``name`` ``"???"``, ``unreadable`` True) so the slot order matches
        what :func:`add_to_party` and friends operate on. The team table
        itself is never modified here.

    Raises
    ------
    Exception
        Whatever the database raised, when ``strict`` is True.
    """
    if ids is None:
        ids = get_team_ids(db, strict=strict)
    if not ids:
        return []
    try:
        rows = db.get_pokemons_by_individual_ids(ids) or []
        existing = existing_ids(db, ids)
    except Exception as e:
        _log("error", f"Could not load party members: {e}", logger)
        if strict:
            raise
        return []
    by_id = {
        str(p.get("individual_id")): p for p in rows if isinstance(p, dict)
    }
    party: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ind_id in ids:
        if ind_id in seen:
            continue
        record = by_id.get(ind_id)
        if record is None and ind_id in existing:
            _log(
                "warning",
                f"Team slot references Pokémon {ind_id!r} whose record cannot be read;"
                " showing a placeholder.",
                logger,
            )
            record = {
                "individual_id": ind_id,
                "name": "???",
                "level": "?",
                "unreadable": True,
            }
        elif record is None:
            _log(
                "warning",
                f"Team slot references missing Pokémon {ind_id!r}; skipping it.",
                logger,
            )
            continue
        seen.add(ind_id)
        party.append(record)
    return party[:MAX_TEAM_SIZE]


def _clean_team_ids(db, logger=None) -> tuple[list[str], int]:
    """Return the current team ids minus stale or duplicate entries.

    Parameters
    ----------
    db : AnkimonDB
        Database to read from.
    logger : object, optional
        Logger for the pruning notice.

    Returns
    -------
    tuple of (list of str, int)
        Clean ordered ids and the number of entries dropped.

    Raises
    ------
    Exception
        When the team table cannot be read; callers report ``"db_error"``
        rather than treating the failure as an empty team.
    """
    ids = get_team_ids(db, strict=True)
    existing = existing_ids(db, ids)
    clean: list[str] = []
    seen: set[str] = set()
    for ind_id in ids:
        if ind_id in existing and ind_id not in seen:
            clean.append(ind_id)
            seen.add(ind_id)
    pruned = len(ids) - len(clean)
    if pruned:
        _log(
            "info",
            f"Dropping {pruned} stale team slot(s) that no longer match a Pokémon.",
            logger,
        )
    return clean, pruned


def _write_team(db, ids: list[str], logger=None) -> bool:
    """Persist ``ids`` as the whole team and refresh the trainer card.

    Parameters
    ----------
    db : AnkimonDB
        Database to write to.
    ids : list of str
        Ordered individual ids, already validated by the caller.
    logger : object, optional
        Logger for failures.

    Returns
    -------
    bool
        True when ``save_team`` succeeded.
    """
    team_data = [{"individual_id": ind_id} for ind_id in ids]
    try:
        db.save_team(team_data)
    except Exception as e:
        _log("error", f"Failed to save the party: {e}", logger)
        # save_team has already rolled its half-done rewrite back.
        return False
    trainer_card = services.trainer_card
    if trainer_card is not None:
        try:
            trainer_card.reload_team()
        except Exception as e:
            _log(
                "warning", f"Party saved but the trainer card did not refresh: {e}", logger
            )
    notify_team_screen(logger)
    return True


def notify_team_screen(logger=None) -> None:
    """Tell an open web Team screen that the stored party changed.

    Call it after any committed write to the ``team`` table made outside the
    Team screen (PC party edits, a release, a trade), so the screen never keeps
    showing, and later tries to save, the old party. Never raises.

    Parameters
    ----------
    logger : object, optional
        Logger for a failed notification.
    """
    items_web = getattr(services, "items_web", None)
    if items_web is None:
        return
    try:
        items_web.notify_team_changed()
    except Exception as e:
        _log("warning", f"Party saved but the Team screen was not notified: {e}", logger)


def add_to_party(db, individual_id, logger=None) -> TeamChange:
    """Append a Pokémon to the first free party slot.

    Parameters
    ----------
    db : AnkimonDB
        Database holding the collection and the team table.
    individual_id : str
        Id of the Pokémon to add.
    logger : object, optional
        Logger for diagnostics.

    Returns
    -------
    TeamChange
        ``"added"`` with the new 1-based ``slot`` on success; otherwise
        ``"missing_pokemon"``, ``"already_on_team"``, ``"team_full"`` or
        ``"db_error"`` and nothing is written.
    """
    ind_id = str(individual_id or "")
    if not ind_id:
        return TeamChange(False, "missing_pokemon")
    try:
        if not existing_ids(db, [ind_id]):
            return TeamChange(False, "missing_pokemon")
        ids, pruned = _clean_team_ids(db, logger)
    except Exception as e:
        _log("error", f"Could not read the party before adding {ind_id!r}: {e}", logger)
        return TeamChange(False, "db_error")
    if len(ids) > MAX_TEAM_SIZE:
        # An imported team can be larger than the column shows. Only a removal
        # is allowed, so a member the player cannot see is never moved around.
        return TeamChange(False, "team_full")
    if ind_id in ids:
        return TeamChange(False, "already_on_team", slot=ids.index(ind_id) + 1)
    if len(ids) >= MAX_TEAM_SIZE:
        return TeamChange(False, "team_full")
    ids.append(ind_id)
    if not _write_team(db, ids, logger):
        return TeamChange(False, "db_error")
    return TeamChange(True, "added", slot=len(ids), pruned=pruned)


def remove_from_party(db, individual_id, logger=None) -> TeamChange:
    """Remove a Pokémon from the party, closing the gap it leaves.

    Parameters
    ----------
    db : AnkimonDB
        Database holding the team table.
    individual_id : str
        Id of the Pokémon to remove.
    logger : object, optional
        Logger for diagnostics.

    Returns
    -------
    TeamChange
        ``"removed"`` on success; ``"not_on_team"`` when the id is not in a
        slot; ``"db_error"`` when the table could not be read or written.
    """
    ind_id = str(individual_id or "")
    if not ind_id:
        return TeamChange(False, "not_on_team")
    try:
        ids, pruned = _clean_team_ids(db, logger)
    except Exception as e:
        _log("error", f"Could not read the party before removing {ind_id!r}: {e}", logger)
        return TeamChange(False, "db_error")
    if ind_id not in ids:
        return TeamChange(False, "not_on_team")
    ids = [other for other in ids if other != ind_id]
    if not _write_team(db, ids, logger):
        return TeamChange(False, "db_error")
    return TeamChange(True, "removed", pruned=pruned)


def move_in_party(
    db, individual_id, target_index: int, logger=None, *, expected_occupant=ANY_OCCUPANT
) -> TeamChange:
    """Move a party member to another slot, shifting the others along.

    Parameters
    ----------
    db : AnkimonDB
        Database holding the team table.
    individual_id : str
        Id of the member to move.
    target_index : int
        0-based destination slot. Values past the last member clamp to the end.
    logger : object, optional
        Logger for diagnostics.
    expected_occupant : str or None, optional
        Id the player saw in the target slot (None for an empty one). When the
        slot holds something else by now, nothing is written.

    Returns
    -------
    TeamChange
        ``"moved"`` with the new 1-based ``slot``; ``"not_on_team"`` when the
        id is not in a slot; ``"team_full"`` when more than
        :data:`MAX_TEAM_SIZE` are stored; ``"party_changed"`` when the slot no
        longer holds ``expected_occupant``; ``"db_error"`` when the table could
        not be read or written. A move onto its own slot rewrites the unchanged order and
        still reports ``"moved"``.
    """
    ind_id = str(individual_id or "")
    if not ind_id:
        return TeamChange(False, "not_on_team")
    try:
        ids, pruned = _clean_team_ids(db, logger)
    except Exception as e:
        _log("error", f"Could not read the party before moving {ind_id!r}: {e}", logger)
        return TeamChange(False, "db_error")
    if ind_id not in ids:
        return TeamChange(False, "not_on_team")
    if len(ids) > MAX_TEAM_SIZE:
        # An imported team can be larger than the column shows. Only a removal
        # is allowed, so a member the player cannot see is never moved around.
        return TeamChange(False, "team_full")
    if expected_occupant is not ANY_OCCUPANT and expected_occupant != (
        ids[int(target_index)] if 0 <= int(target_index) < len(ids) else None
    ):
        return TeamChange(False, "party_changed")
    ids.remove(ind_id)
    target = max(0, min(int(target_index), len(ids)))
    ids.insert(target, ind_id)
    if not _write_team(db, ids, logger):
        return TeamChange(False, "db_error")
    return TeamChange(True, "moved", slot=target + 1, pruned=pruned)


def place_in_party(
    db, individual_id, target_index: int, logger=None, *, expected_occupant=ANY_OCCUPANT
) -> TeamChange:
    """Put a boxed Pokémon into a specific party slot (drag-and-drop semantics).

    Dropping onto an occupied slot swaps the occupant out to the PC, as in the
    main-series games; dropping past the last member appends. A Pokémon that is
    already on the team is simply moved (see :func:`move_in_party`).

    Parameters
    ----------
    db : AnkimonDB
        Database holding the collection and the team table.
    individual_id : str
        Id of the Pokémon to place.
    target_index : int
        0-based destination slot.
    logger : object, optional
        Logger for diagnostics.
    expected_occupant : str or None, optional
        Id the player saw in the target slot (None for an empty one). When the
        slot holds something else by now, nothing is written.

    Returns
    -------
    TeamChange
        ``"added"`` (appended), ``"swapped"`` (with ``replaced`` set to the
        former occupant) or ``"moved"``; otherwise ``"missing_pokemon"``,
        ``"team_full"``, ``"party_changed"`` or ``"db_error"`` and nothing is
        written.
    """
    ind_id = str(individual_id or "")
    if not ind_id:
        return TeamChange(False, "missing_pokemon")
    try:
        if not existing_ids(db, [ind_id]):
            return TeamChange(False, "missing_pokemon")
        ids, pruned = _clean_team_ids(db, logger)
    except Exception as e:
        _log("error", f"Could not read the party before placing {ind_id!r}: {e}", logger)
        return TeamChange(False, "db_error")
    if len(ids) > MAX_TEAM_SIZE:
        # An imported team can be larger than the column shows. Only a removal
        # is allowed, so a member the player cannot see is never moved around.
        return TeamChange(False, "team_full")
    if ind_id in ids:
        return move_in_party(
            db, ind_id, target_index, logger, expected_occupant=expected_occupant
        )
    if expected_occupant is not ANY_OCCUPANT and expected_occupant != (
        ids[int(target_index)] if 0 <= int(target_index) < len(ids) else None
    ):
        return TeamChange(False, "party_changed")
    target = max(0, int(target_index))
    if target < len(ids):
        replaced = ids[target]
        ids[target] = ind_id
        if not _write_team(db, ids, logger):
            return TeamChange(False, "db_error")
        return TeamChange(True, "swapped", slot=target + 1, pruned=pruned, replaced=replaced)
    if len(ids) >= MAX_TEAM_SIZE:
        return TeamChange(False, "team_full")
    ids.append(ind_id)
    if not _write_team(db, ids, logger):
        return TeamChange(False, "db_error")
    return TeamChange(True, "added", slot=len(ids), pruned=pruned)
