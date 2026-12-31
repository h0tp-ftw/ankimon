"""Locked moves, and taking back the last automatic change (#1359).

A saved Pokémon can have two extra fields:

* ``locked_moves``: ids of the moves that Auto Move Replacement has to keep. An empty
  list means that the player unlocked everything, which a missing field doesn't say.
* ``last_auto_moves``: ``{"before": [...], "after": [...]}``, the moves around the last
  automatic change.

Most Pokémon have neither. Don't write defaults: other code compares whole records.
Whoever changes the moves of a record should do it through ``change_moves``.
"""

import ast
import json

from ..localized_text import normalize_key

LOCKS = "locked_moves"
LAST_CHANGE = "last_auto_moves"


def _move_list(value):
    """A copy of a list of moves, or None if it can't be read."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, list) or not all(isinstance(m, str) for m in value):
        return None
    return list(value)


def parse_moves(value):
    """Return string move names from a list/tuple or a JSON/Python list string.

    Malformed or non-list text (such as ``"charm"`` or ``"[broken"``) returns
    ``[]`` rather than iterating characters or inventing moves. Non-string
    entries inside a list are skipped.
    """
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped.startswith("["):
            return []
        try:
            value = json.loads(stripped)
        except ValueError:
            try:
                value = ast.literal_eval(stripped)
            except (ValueError, SyntaxError):
                return []
    if not isinstance(value, (list, tuple)):
        return []
    return [m for m in value if isinstance(m, str)]


def saved_moves(pokemon):
    """A copy of the saved moves, or None if they can't be read."""
    return _move_list(pokemon.get("attacks", []))


def known_moves(pokemon):
    """The saved moves without broken entries, for where the player looks and chooses.

    Accepts a dict or an object with an ``attacks`` attribute. Anything that
    changes moves by itself uses ``saved_moves``, and leaves a list with a
    broken entry alone.
    """
    if pokemon is None:
        return []
    moves = (
        pokemon.get("attacks")
        if isinstance(pokemon, dict)
        else getattr(pokemon, "attacks", None)
    )
    return parse_moves(moves)


def locked_move_ids(pokemon):
    """The locked moves that the Pokémon knows. Compare them with ``normalize_key``."""
    known = {normalize_key(move) for move in known_moves(pokemon)}
    return known.intersection(map(normalize_key, _move_list(pokemon.get(LOCKS)) or ()))


def set_lock(pokemon, move, locked):
    """Lock or unlock one move of a record. The caller saves it."""
    ids = locked_move_ids(pokemon)
    if locked:
        ids.add(normalize_key(move))
    else:
        ids.discard(normalize_key(move))
    pokemon[LOCKS] = sorted(ids)


def change_moves(pokemon, moves, *, automatic=False, before=None):
    """Give a record other moves, and keep its locks and its last change right.

    A forgotten move loses its lock. An automatic change can be taken back until the
    moves change in any other way. ``before`` is for a reward in several steps: the
    moves the Pokémon had before the first one.
    """
    old = saved_moves(pokemon)
    moves = list(moves)
    pokemon["attacks"] = moves
    if old == moves:
        return
    if LOCKS in pokemon:
        pokemon[LOCKS] = sorted(locked_move_ids(pokemon))
    pokemon.pop(LAST_CHANGE, None)
    before = old if before is None else list(before)
    if automatic and before and before != moves:
        pokemon[LAST_CHANGE] = {"before": before, "after": list(moves)}


def last_change(pokemon):
    """``(before, after)`` if the last automatic change can be taken back, or None."""
    change = pokemon.get(LAST_CHANGE)
    if not isinstance(change, dict):
        return None
    before, after = _move_list(change.get("before")), _move_list(change.get("after"))
    if not before or not after or before == after or after != saved_moves(pokemon):
        return None
    return before, after


def take_back(pokemon):
    """Restore the moves from before the last automatic change.

    The moves that return are locked, or the next level-up could replace them again.
    Return whether there was something to take back. The caller saves the record.
    """
    change = last_change(pokemon)
    if change is None:
        return False
    before, after = change
    returning = {normalize_key(m) for m in before} - {normalize_key(m) for m in after}
    change_moves(pokemon, before)
    if returning:
        pokemon[LOCKS] = sorted(locked_move_ids(pokemon) | returning)
    return True


def carry(stored, pokemon):
    """Keep both fields when a record without them replaces the stored one.

    A record made by ``PokemonObject.to_dict()`` never has them. Only a missing field is
    filled in, so an empty list of locks stays empty. The new record can have other
    moves: its locks have to fit those, and ``change_moves`` may just have removed the
    last change, which must not come back.
    """
    carried = dict(pokemon)
    if LOCKS in stored and LOCKS not in pokemon:
        carried[LOCKS] = stored[LOCKS]
        carried[LOCKS] = sorted(locked_move_ids(carried))
    if LAST_CHANGE in stored and LAST_CHANGE not in pokemon:
        carried[LAST_CHANGE] = stored[LAST_CHANGE]
        if last_change(carried) is None:
            del carried[LAST_CHANGE]
    return carried
