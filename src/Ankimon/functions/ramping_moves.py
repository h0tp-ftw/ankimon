"""Moves whose power depends on the turns before: Fury Cutter, Rollout and friends.

The engine resolves each turn on its own, so the history lives on the two sides of
the battle state. A new encounter builds new sides, and any faint clears them, so
nothing built up here reaches the next fight. The bridge
(ankimon_hooks_to_poke_engine) registers the powers and reports each turn.
"""

from ..poke_engine import constants
from ..poke_engine.helpers import normalize_name
from ..poke_engine.objects import Side

ROLLING_MOVES = frozenset({"rollout", "iceball"})
ECHOED_VOICE = "echoedvoice"
DEFENSE_CURL = "defensecurl"
RAMPING_MOVES = ROLLING_MOVES | {"furycutter", ECHOED_VOICE}

_FURY_CUTTER_MAX_DOUBLINGS = 2  # 40, 80, 160
_ROLLING_HITS = 5  # then the user is released and the power starts over
_ECHO_MAX_STEPS = 4  # 40, 80, 120, 160, 200


class RampingSide(Side):
    """A battle side that remembers its successive hits."""

    __slots__ = ("hit_streak", "echo_turns", "roll_caller")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        clear_side(self)


def clear_side(side):
    side.hit_streak = (None, 0)
    side.echo_turns = 0
    side.roll_caller = None


def break_hit_streak(side):
    """The active Pokémon left. Echoed Voice belongs to the field and carries on."""
    if isinstance(side, RampingSide):
        side.hit_streak = (None, 0)
        side.roll_caller = None


def _successive_hits(side, move_id):
    move, hits = getattr(side, "hit_streak", (None, 0))
    return hits if move == move_id else 0


def _with_power(move, multiplier):
    return {**move, constants.BASE_POWER: move[constants.BASE_POWER] * multiplier}


# These take the engine's ``move_lookup`` arguments, which start with the attacking
# side, its move, the defending move and the attacking Pokémon.
def _fury_cutter(side, move, *_args):
    hits = _successive_hits(side, move[constants.ID])
    return _with_power(move, 2 ** min(hits, _FURY_CUTTER_MAX_DOUBLINGS))


def _rolling_move(side, move, _defending_move, attacker, *_args):
    multiplier = 2 ** _successive_hits(side, move[constants.ID])
    if DEFENSE_CURL in attacker.volatile_status:
        multiplier *= 2
    return _with_power(move, multiplier)


def _echoed_voice(side, move, *_args):
    return _with_power(move, 1 + min(getattr(side, "echo_turns", 0), _ECHO_MAX_STEPS))


MOVE_POWERS = {
    "furycutter": _fury_cutter,
    ECHOED_VOICE: _echoed_voice,
    **dict.fromkeys(ROLLING_MOVES, _rolling_move),
}


def record_turn(state, turn, *, user_caller=None):
    """Update both sides after a turn.

    ``turn`` maps each side's name to (move id, whether it was used, whether it hit).
    ``user_caller`` is the known move that called a different attack this turn.
    """
    sides = {constants.USER: state.user, constants.OPPONENT: state.opponent}
    if not all(isinstance(side, RampingSide) for side in sides.values()):
        return
    if any(side.active.hp <= 0 for side in sides.values()):
        for side in sides.values():
            clear_side(side)
        return

    echoed = any(move == ECHOED_VOICE and used for move, used, _hit in turn.values())
    for name, side in sides.items():
        move, _used, hit = turn[name]
        hits = _successive_hits(side, move) + 1 if hit else 0
        if move in ROLLING_MOVES and hits >= _ROLLING_HITS:
            hits = 0
        if not hits or move not in ROLLING_MOVES:
            side.roll_caller = None
        elif hits == 1:
            side.roll_caller = user_caller if name == constants.USER else None
        side.hit_streak = (move, hits) if hits else (None, 0)
        side.echo_turns = side.echo_turns + 1 if echoed else 0


def rolling_move(side, attacks):
    """The Rollout or Ice Ball this side is locked into, while it knows the initiating move."""
    move, hits = getattr(side, "hit_streak", (None, 0))
    if not hits or move not in ROLLING_MOVES:
        return None
    # A copy needs only its caller in the moveset. The forced follow-up is
    # the original rolling attack, with no new target selection or copy boost.
    caller = getattr(side, "roll_caller", None)
    for name in attacks or ():
        if normalize_name(name) == (caller or move):
            return move if caller else name
    return None
