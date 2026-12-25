"""Rotom's forms.

A wild Rotom is always in its normal form. The Rotom Catalog lets it hop into a
device and out again, as often as the player likes. As in the games, each device
teaches Rotom one move, which it forgets when it leaves.
"""

CATALOG = "rotom-catalog"
ROTOM = 479

# Form id -> what the catalog calls it, and the move it teaches
DEVICES = {
    ROTOM: ("Light bulb", None),
    10008: ("Microwave oven", "overheat"),
    10009: ("Washing machine", "hydropump"),
    10010: ("Refrigerator", "blizzard"),
    10011: ("Electric fan", "airslash"),
    10012: ("Lawn mower", "leafstorm"),
}


def _key(move) -> str:
    return "".join(c for c in str(move).lower() if c.isalnum())


def must_forget_a_move(record: dict, form: int) -> bool:
    """Whether the new form's move has no free place on this Rotom."""
    known = [_key(move) for move in record.get("attacks") or []]
    old_move, new_move = DEVICES[int(record["id"])][1], DEVICES[form][1]
    return (
        new_move is not None
        and new_move not in known
        and old_move not in known
        and len(known) >= 4
    )


def change_form(record: dict, form: int, forget=None) -> None:
    """Put a saved Rotom in another form. ``forget`` makes room for its move."""
    from ..business import calculate_cp_from_dict
    from .pokedex_functions import (
        get_base_experience,
        search_pokedex,
        search_pokedex_by_id,
    )

    moves = list(record.get("attacks") or [])
    known = [_key(move) for move in moves]
    old_move, new_move = DEVICES[int(record["id"])][1], DEVICES[form][1]
    if new_move in known:
        new_move = None
    if old_move in known:
        moves[known.index(old_move)] = new_move
    elif new_move and forget in moves:
        moves[moves.index(forget)] = new_move
    elif new_move and len(moves) < 4:
        moves.append(new_move)
    moves = [move for move in moves if move]

    name = search_pokedex_by_id(form)
    base_stats = dict(search_pokedex(name, "baseStats"))
    record.update(
        id=form,
        name=name,
        type=list(search_pokedex(name, "types")),
        attacks=moves or ["thundershock"],
        base_stats=base_stats,
        stats=dict(base_stats),
        base_experience=get_base_experience(form),
    )
    record["cp"] = calculate_cp_from_dict(record)
