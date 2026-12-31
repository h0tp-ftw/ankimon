"""Smart Battle: pick the strongest move out of a Pokémon's moveset.

Used by battle_loop.on_review_card for both the active Pokémon and the wild
Pokémon when ``battle.smart_battle`` is on.
Every move the acting Pokémon knows is scored by its expected damage against the
defender, using poke_engine's own damage calculator. That covers type
effectiveness, STAB, power, physical/special vs the right stats, abilities,
items, stat boosts and weather. The score is multiplied by accuracy, so a
reliable move can beat a slightly stronger one that often misses.

This only chooses the move. Catching/defeating is untouched.
"""

import copy

from ..poke_engine import constants, find_state_instructions
from ..poke_engine.helpers import normalize_name
from ..poke_engine.damage_calculator import (
    calculate_damage,
    get_move,
    type_effectiveness_modifier,
)


# Moves that make the user faint (or are pure sacrifices). Never auto-picked:
# the engine scores Final Gambit as "damage = your HP", which looks huge.
# Mind Blown, Chloroblast and Steel Beam cost half the user's max HP per use,
# so picking them every turn faints the user on the second turn.
SELF_KO_MOVES = {
    "finalgambit",
    "explosion",
    "selfdestruct",
    "mistyexplosion",
    "memento",
    "healingwish",
    "lunardance",
    "mindblown",
    "chloroblast",
    "steelbeam",
}


def has_damaging_move(attacks):
    """Whether any of these moves can deal damage at all (enemy-independent).

    Status moves, self-KO moves and moves the engine does not know never
    count, matching what score_moves treats as damaging.
    """
    for move_name in attacks or ():
        move_id = normalize_name(move_name)
        if move_id in SELF_KO_MOVES:
            continue
        move_dict = get_move(move_id)
        if move_dict and move_dict.get(constants.CATEGORY) in (
            constants.PHYSICAL,
            constants.SPECIAL,
        ):
            return True
    return False


def expected_attack(attacks, fallback="splash"):
    """Likely move category/priority for a side that has not chosen yet.

    Prefers a priority-0 damaging move (skipping self-KO moves), then any
    other damaging move, then ``fallback``.
    """
    first_damaging = None
    for move_name in attacks or ():
        move_id = normalize_name(move_name)
        if move_id in SELF_KO_MOVES:
            continue
        move_dict = get_move(move_id)
        if not move_dict or move_dict.get(constants.CATEGORY) not in (
            constants.PHYSICAL,
            constants.SPECIAL,
        ):
            continue
        if (move_dict.get(constants.PRIORITY) or 0) == 0:
            return move_name
        if first_damaging is None:
            first_damaging = move_name
    if first_damaging is not None:
        return first_damaging
    return fallback


def _hit_count(move_dict):
    # Multi-hit moves: poke_engine stores e.g. [2, 5] or 2 under "multihit".
    hits = move_dict.get("multihit")
    if isinstance(hits, (list, tuple)) and hits:
        if len(hits) == 2 and hits[0] == 2 and hits[1] == 5:
            return 3.1  # mainline expected value for 2-5 hit moves
        return float(sum(hits)) / len(hits)
    if isinstance(hits, (int, float)) and hits > 0:
        return float(hits)
    return 1.0


def _build_state(main_pokemon, enemy_pokemon, live_state, mutator_full_reset):
    """Reuse the ongoing battle state when it belongs to this exact matchup
    (so stat boosts etc. count), otherwise build a fresh one."""
    from ..poke_engine_hooks import prepare_battle_state

    # Scoring candidates must never spend an item or apply an entry effect
    # on the live battle. An unbound preview cannot identify the current team.
    state = None
    if getattr(live_state, "_ankimon_main_individual_id", None) is not None:
        state = copy.deepcopy(live_state)
    return prepare_battle_state(main_pokemon, enemy_pokemon, state, mutator_full_reset)


def _resolved_move(state, move_id, enemy_move_id):
    """The move as the engine will use it this turn.

    calculate_damage() applies the engine's move, ability and item effects,
    but returns only the damage, and some of those effects make the move fail
    by rewriting its accuracy instead: Sucker Punch into a target that is not
    attacking (the wild Pokémon uses Splash on every correct answer), sound
    moves into Soundproof, priority moves into Armor Tail. Same steps as
    calculate_damage(), so the two agree.
    """
    attacking = get_move(move_id)
    defending = get_move(enemy_move_id)
    first = find_state_instructions.user_moves_first(state, attacking, defending)
    flags = attacking.get(constants.FLAGS) or {}
    if constants.CHARGE in flags:
        attacking = dict(attacking)
        attacking[constants.FLAGS] = {
            k: v for k, v in flags.items() if k != constants.CHARGE
        }
    return find_state_instructions.update_attacking_move(
        state.user,
        state.user.active,
        state.opponent.active,
        attacking,
        defending,
        first,
        state.weather,
        state.field,
    )


def _fallback_score(move_dict, attacker, defender):
    """Simple power x effectiveness x STAB score when the engine calc fails."""
    power = move_dict.get(constants.BASE_POWER, 0) or 0
    move_type = move_dict.get(constants.TYPE)
    eff = type_effectiveness_modifier(move_type, defender.types) if move_type else 1
    stab = 1.5 if move_type in attacker.types else 1.0
    return power * eff * stab


def score_moves(
    main_pokemon,
    enemy_pokemon,
    enemy_move="splash",
    live_state=None,
    mutator_full_reset=1,
    review_grade=None,
    review_multiplier=None,
    *,
    tiebreaks=None,
    attacker=constants.USER,
):
    """Score direct HP damage. Optionally record shield breaks and raw damage for ties.

    ``attacker`` selects which side of the battle is being scored:
    ``constants.USER`` (default, the player's ``main_pokemon``) or
    ``constants.OPPONENT`` (the wild ``enemy_pokemon``). ``enemy_move`` is the
    defending side's move.
    """
    from ..poke_engine_hooks import (
        move_hit_probability,
        review_blocks_ohko,
        substitute_absorbs_hit,
    )
    from ..poke_engine_hooks.patches.moves import _scale_review_damage

    if attacker not in (constants.USER, constants.OPPONENT):
        raise ValueError(f"Unsupported attacker side: {attacker!r}")
    is_opponent = attacker == constants.OPPONENT
    acting_pokemon = enemy_pokemon if is_opponent else main_pokemon
    attacks = list(getattr(acting_pokemon, "attacks", None) or [])
    if not attacks:
        return []

    state = _build_state(main_pokemon, enemy_pokemon, live_state, mutator_full_reset)
    if is_opponent:
        state.user, state.opponent = state.opponent, state.user
    enemy_move_id = normalize_name(enemy_move or "splash")
    if get_move(enemy_move_id) is None:
        enemy_move_id = "splash"

    results = []
    for move_name in attacks:
        move_id = normalize_name(move_name)
        move_dict = get_move(move_id)
        if move_id in SELF_KO_MOVES:
            results.append((move_name, 0.0, True))  # treated like a status move
            continue
        if move_dict is None:
            results.append((move_name, -1.0, True))
            continue

        is_status = move_dict.get(constants.CATEGORY) not in (
            constants.PHYSICAL,
            constants.SPECIAL,
        )
        if is_status:
            results.append((move_name, 0.0, True))
            continue
        if not is_opponent and move_dict.get("ohko") and review_blocks_ohko(review_grade):
            results.append((move_name, 0.0, False))
            continue

        turn_state = copy.deepcopy(state)
        try:
            dmg = calculate_damage(turn_state, constants.USER, move_id, enemy_move_id)
            damage = float(dmg[0]) if dmg else 0.0
        except Exception:
            damage = _fallback_score(
                move_dict, state.user.active, state.opponent.active
            )
        try:
            # turn_state is a throwaway copy, so no second deepcopy is needed.
            resolved = _resolved_move(turn_state, move_id, enemy_move_id)
        except Exception:
            resolved = move_dict
        accuracy = move_hit_probability(
            resolved, turn_state.user.active, turn_state.opponent.active
        )
        # The engine's type chart gives immunities 1/8, and the damage
        # calculator returns that, but the battle engine deals nothing for an
        # Electric move into a Ground type (instruction_generator freezes it).
        if resolved.get(constants.TYPE) == "electric" and "ground" in (
            getattr(turn_state.opponent.active, "types", None) or ()
        ):
            damage = 0.0

        # No multi-hit multiplier: Ankimon's engine resolves Rock Blast,
        # Bullet Seed, Population Bomb etc. as a single hit, so the damage
        # calculator's one-hit number is what actually lands.
        attacker_pkmn, defender_pkmn = turn_state.user.active, turn_state.opponent.active
        scaled_damage = (
            damage
            if is_opponent
            else _scale_review_damage(damage, resolved, review_multiplier)
        )
        hp_damage = min(scaled_damage, defender_pkmn.hp)
        break_chance = 0.0
        if substitute_absorbs_hit(attacker_pkmn, defender_pkmn, resolved):
            hp_damage = 0
            # The engine removes a Substitute on a single quarter-max-HP hit.
            # An OHKO always breaks it, even when the owner's HP is lower.
            if scaled_damage > 0 and (
                resolved.get("ohko") or scaled_damage >= defender_pkmn.maxhp / 4
            ):
                break_chance = accuracy
        elif hp_damage > 0:
            # Sturdy at full health caps the hit like Endure does, where the move
            # resolves (ability_rules.sturdy). OHKOs get their own Sturdy
            # immunity/bypass there as well.
            hp_damage = min(
                hp_damage, resolved.get("_ankimon_endure_damage", hp_damage)
            )
        if tiebreaks is not None:
            tiebreaks[move_name] = (break_chance, damage * accuracy)
        results.append((move_name, hp_damage * accuracy, False))
    return results


def choose_best_move(
    main_pokemon,
    enemy_pokemon,
    enemy_move="splash",
    live_state=None,
    mutator_full_reset=1,
    fallback=None,
    review_grade=None,
    review_multiplier=None,
    *,
    attacker=constants.USER,
):
    """Name of the strongest move in the acting Pokémon's moveset.

    Damaging moves always win over status moves; a status move is only used if
    no move can deal damage at all (e.g. every move hits an immunity). Returns
    ``fallback`` if nothing usable is found or anything goes wrong.
    """
    is_opponent = attacker == constants.OPPONENT
    tiebreaks = {}
    try:
        scored = score_moves(
            main_pokemon,
            enemy_pokemon,
            enemy_move,
            live_state,
            mutator_full_reset,
            review_grade,
            review_multiplier,
            tiebreaks=tiebreaks,
            attacker=attacker,
        )
    except Exception:
        return fallback
    if not scored:
        return fallback

    # First damage the defender, then break a Substitute if it blocks every
    # attack. For equally reliable knockouts keep the stronger strike.
    ranked = [
        (name, (score, *tiebreaks.get(name, (0.0, 0.0))))
        for name, score, is_status in scored
        if not is_status
    ]
    if ranked:
        best, (hp_damage, break_chance, _) = max(ranked, key=lambda entry: entry[1])
        if hp_damage > 0 or break_chance > 0:
            return best
    from ..poke_engine_hooks import review_blocks_ohko

    if (
        not is_opponent
        and review_blocks_ohko(review_grade)
        and any(
            (get_move(normalize_name(name)) or {}).get("ohko")
            for name, _, is_status in scored
            if not is_status
        )
    ):
        status_moves = [
            name
            for name, score, is_status in scored
            if is_status and score >= 0 and normalize_name(name) not in SELF_KO_MOVES
        ]
        if status_moves:
            return fallback if fallback in status_moves else status_moves[0]
    # Nothing does damage: keep the original (random) pick, unless that pick
    # is a self-KO move and something safer is available.
    if fallback is not None and normalize_name(fallback) in SELF_KO_MOVES:
        for move_name, _score, _status in scored:
            if normalize_name(move_name) not in SELF_KO_MOVES:
                return move_name
    return fallback
