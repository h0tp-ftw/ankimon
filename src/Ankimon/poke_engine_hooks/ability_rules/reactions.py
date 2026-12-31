"""What else a hit sets off, by the ability of the Pokémon that took or dealt it.

``on_hit`` holds the abilities whose holder's stages a hit changes, and those that turn
a move away. These poison, burn, charm or curse whoever made contact, change an
ability, an item, a type or the weather, or take the hit in the holder's stead, as
Disguise does.

Each reaction is a function of a ``_Hit`` that returns ``(chance, gains)``, the gains
as ``on_hit`` has them, or None. A reaction that only happens at times splits the turn.
"""

from contextvars import ContextVar
from copy import copy
from typing import NamedTuple

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.objects import Pokemon, State
from ..move_tracking import _defender_guard
from .forms import form_values
from .layering import layer, strike_start
from .modifiers import CHARGE, lands_crit
from .on_hit import _hits_landed, _in_state, _touches, _with_gains
from .residual import guards_indirect
from .suppression import (
    _CARRIED_VOLATILES,
    _GAS_PROOF,
    ABILITY_SHIELD,
    effective_ability,
    effective_item,
    real_ability,
    stays_clear_of,
)
from .traits import SET, becomes, trait

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_INFATUATED = "attract"
_CONFUSED = "confusion"
_DISABLED = "disable"
_PERISHING = "perishsong"
_DISGUISE = "disguise"
_ICE_FACE = "iceface"
_POISONS = (constants.POISON, constants.TOXIC)
#: Statuses Synchronize gives back.
_SHARED = (constants.BURN, constants.PARALYZED, *_POISONS)
_CHANCE = 0.3
#: Turns a disabled move is out, the one in which it is disabled included.
_DISABLED_FOR = 5
_PERISHES_IN = 4
#: Abilities Wandering Spirit cannot trade: Showdown's ``failskillswap`` flag.
_NOT_TRADED = _GAS_PROOF | {
    "commander",
    "embodyaspectcornerstone",
    "embodyaspecthearthflame",
    "embodyaspectteal",
    "embodyaspectwellspring",
    "hungerswitch",
    "illusion",
    "neutralizinggas",
    "protosynthesis",
    "quarkdrive",
    "terashell",
    "teraformzero",
    "wonderguard",
}


class _Hit(NamedTuple):
    """One strike that landed, and the battle it left."""

    state: State
    #: The side that was hit, and the one that hit it.
    side: str
    other: str
    holder: Pokemon
    striker: Pokemon
    move: dict
    hits: int
    #: How much HP the strike took.
    lost: int
    #: Whether the holder has yet to move this turn.
    holder_waits: bool

    @property
    def touched(self):
        return _touches(self.move, self.striker, self.holder)


#: Whether the move being resolved is the first of the turn.
_goes_first = ContextVar("ankimon_goes_first", default=False)


# --- Status conditions -----------------------------------------------------------


def follow_ups(state, side, status):
    """What ``status`` landing on ``side`` by its opponent's doing leads to."""
    other = _OPPOSITE[side]
    target, causer = _ACTIVE(state, side).active, _ACTIVE(state, other).active
    steps = []
    if (
        status in _SHARED
        and effective_ability(target, causer) == "synchronize"
        and not instruction_generator.immune_to_status(state, causer, target, status)
    ):
        steps.append((constants.MUTATOR_APPLY_STATUS, other, status))
    if (
        status in _POISONS
        and effective_ability(causer, target) == "poisonpuppeteer"
        and _CONFUSED not in target.volatile_status
        and not stays_clear_of(target, _CONFUSED)
    ):
        steps.append((constants.MUTATOR_APPLY_VOLATILE_STATUS, side, _CONFUSED))
    return steps


def _inflicts(hit, side, status, chance=_CHANCE):
    """A ``chance`` to give the Pokémon on ``side`` ``status``."""
    target, causer = (
        (hit.holder, hit.striker) if side == hit.side else (hit.striker, hit.holder)
    )
    if instruction_generator.immune_to_status(hit.state, target, causer, status):
        return None
    steps = [
        (constants.MUTATOR_APPLY_STATUS, side, status),
        *follow_ups(hit.state, side, status),
    ]
    return chance, [(side, _OPPOSITE[side], step) for step in steps]


def _poison_point(hit):
    return _inflicts(hit, hit.other, constants.POISON) if hit.touched else None


def _spores(status, chance):
    def effect_spore(hit):
        """Effect Spore. Each of its effects is a part of what the ones before left."""
        if (
            not hit.touched
            or "grass" in hit.striker.types
            or effective_ability(hit.striker, hit.holder) == "overcoat"
            or effective_item(hit.striker, hit.holder) == "safetygoggles"
        ):
            return None
        return _inflicts(hit, hit.other, status, chance)

    return effect_spore


def _shielded(hit):
    return (
        effective_ability(hit.holder, hit.striker, move_user=hit.striker) == "shielddust"
        or effective_item(hit.holder, hit.striker) == "covertcloak"
    )


def _poison_touch(hit):
    if not hit.touched or _shielded(hit):
        return None
    return _inflicts(hit, hit.side, constants.POISON)


def _toxic_chain(hit):
    return None if _shielded(hit) else _inflicts(hit, hit.side, constants.TOXIC)


def _stench(hit):
    """A tenth of the holder's hits have the target flinch, unless the move can itself."""
    own = hit.move.get(constants.SECONDARY) or {}
    if (
        not hit.holder_waits
        or hit.holder.hp <= 0
        or own.get(constants.VOLATILE_STATUS) == constants.FLINCH
        or constants.FLINCH in hit.holder.volatile_status
        or _shielded(hit)
        or effective_ability(hit.holder, hit.striker, move_user=hit.striker)
        == "innerfocus"
    ):
        return None
    flinch = (constants.MUTATOR_APPLY_VOLATILE_STATUS, hit.side, constants.FLINCH)
    return 0.1, [(hit.side, hit.other, flinch)]


# --- Volatile statuses -----------------------------------------------------------


def genders(first, second):
    return {trait(pokemon, "_ankimon_gender") for pokemon in (first, second)}


def _cute_charm(hit):
    if (
        not hit.touched
        or hit.striker.hp <= 0
        or genders(hit.holder, hit.striker) != {"M", "F"}
        or _INFATUATED in hit.striker.volatile_status
        or not instruction_generator.can_be_volatile_statused(
            _ACTIVE(hit.state, hit.other), _INFATUATED, False
        )
    ):
        return None
    step = (constants.MUTATOR_APPLY_VOLATILE_STATUS, hit.other, _INFATUATED)
    return _CHANCE, [(hit.other, hit.side, step)]


def _cursed_body(hit):
    move = hit.move[constants.ID]
    if (
        hit.striker.hp <= 0
        or not hasattr(hit.striker, "_ankimon_disabled")
        or _DISABLED in hit.striker.volatile_status
        or not instruction_generator.can_be_volatile_statused(
            _ACTIVE(hit.state, hit.other), _DISABLED, False
        )
    ):
        return None
    steps = (
        (constants.MUTATOR_APPLY_VOLATILE_STATUS, hit.other, _DISABLED),
        becomes(hit.other, hit.striker, _ankimon_disabled=(move, _DISABLED_FOR)),
    )
    return _CHANCE, [(hit.other, hit.side, step) for step in steps]


def _perish_body(hit):
    if not hit.touched or hit.holder.hp <= 0 or hit.striker.hp <= 0:
        return None
    gains = []
    for side, pokemon in ((hit.side, hit.holder), (hit.other, hit.striker)):
        if _PERISHING in pokemon.volatile_status:
            continue
        counter = becomes(side, pokemon, _ankimon_perish=_PERISHES_IN)
        if counter is None:
            continue
        song = (constants.MUTATOR_APPLY_VOLATILE_STATUS, side, _PERISHING)
        gains += [(side, hit.side, song), (side, hit.side, counter)]
    return 1, gains


def charges(side, pokemon):
    """The steps that charge ``pokemon``'s next Electric move."""
    if pokemon.hp <= 0 or CHARGE in pokemon.volatile_status:
        return []
    return [(side, side, (constants.MUTATOR_APPLY_VOLATILE_STATUS, side, CHARGE))]


def _electromorphosis(hit):
    return 1, charges(hit.side, hit.holder)


def _wind_power(hit):
    return _electromorphosis(hit) if "wind" in hit.move[constants.FLAGS] else None


# --- HP and stages ---------------------------------------------------------------


def _aftermath(hit):
    if (
        hit.holder.hp > 0
        or hit.striker.hp <= 0
        or not hit.touched
        or guards_indirect(hit.striker, hit.holder)
        or effective_ability(hit.striker, hit.holder) == "damp"
    ):
        return None
    lost = min(hit.striker.hp, max(1, int(hit.striker.maxhp / 4)))
    return 1, [(hit.other, hit.side, (constants.MUTATOR_DAMAGE, hit.other, lost))]


def _anger_point(hit):
    """Anger Point: a critical hit takes Attack all the way up."""
    if not lands_crit(hit.move) or hit.holder.hp <= 0:
        return None
    return 1, [(hit.side, hit.side, {constants.ATTACK: 2 * constants.MAX_BOOSTS})]


def _anger_shell(hit):
    half = hit.holder.maxhp / 2
    if not 0 < hit.holder.hp <= half < hit.holder.hp + hit.lost:
        return None
    raised = (constants.ATTACK, constants.SPECIAL_ATTACK, constants.SPEED)
    lowered = (constants.DEFENSE, constants.SPECIAL_DEFENSE)
    stages = {**dict.fromkeys(raised, 1), **dict.fromkeys(lowered, -1)}
    return 1, [(hit.side, hit.side, stages)]


# --- Types, field, items and abilities -------------------------------------------


def _color_change(hit):
    element = hit.move[constants.TYPE]
    if hit.holder.hp <= 0 or element == "typeless" or hit.holder.types == [element]:
        return None
    step = (constants.MUTATOR_CHANGE_TYPE, hit.side, [element], hit.holder.types)
    return 1, [(hit.side, hit.side, step)]


def _sand_spit(hit):
    weather = hit.state.weather
    if weather == constants.SAND or weather in constants.IRREVERSIBLE_WEATHER:
        return None
    step = (constants.MUTATOR_WEATHER_START, constants.SAND, weather)
    return 1, [(hit.side, hit.side, step)]


def _seed_sower(hit):
    field = hit.state.field
    if field == constants.GRASSY_TERRAIN:
        return None
    step = (constants.MUTATOR_FIELD_START, constants.GRASSY_TERRAIN, field)
    return 1, [(hit.side, hit.side, step)]


def _toxic_debris(hit):
    laid = _ACTIVE(hit.state, hit.other).side_conditions[constants.TOXIC_SPIKES]
    if hit.move[constants.CATEGORY] != constants.PHYSICAL or laid >= 2:
        return None
    step = (constants.MUTATOR_SIDE_START, hit.other, constants.TOXIC_SPIKES, 1)
    return 1, [(hit.other, hit.side, step)]


def _steals(thief_side, thief, owner_side, owner):
    """The thief, who holds nothing, takes what the owner holds."""
    if thief.item is not None or thief.hp <= 0 or not owner.item_can_be_removed():
        return None
    taken = (constants.MUTATOR_CHANGE_ITEM, owner_side, None, owner.item)
    got = (constants.MUTATOR_CHANGE_ITEM, thief_side, owner.item, None)
    return 1, [(thief_side, thief_side, taken), (thief_side, thief_side, got)]


def _pickpocket(hit):
    if not hit.touched:
        return None
    return _steals(hit.side, hit.holder, hit.other, hit.striker)


def _magician(hit):
    return _steals(hit.other, hit.striker, hit.side, hit.holder)


def ability_steps(side, pokemon, ability):
    """The steps that give ``pokemon`` another ability, and end what its own gave it."""
    own = real_ability(pokemon)
    # Whatever is shown in its place while a move is resolved, this puts back its own.
    _, _, new, old = becomes(side, pokemon, ability=ability) or (0, 0, (), ())
    if not new or own == ability:
        return []
    carried = pokemon.volatile_status.intersection(_CARRIED_VOLATILES.get(own, ()))
    return [
        (SET, side, new, (("ability", own),)),
        *(
            (constants.MUTATOR_REMOVE_VOLATILE_STATUS, side, volatile)
            for volatile in sorted(carried)
        ),
    ]


def _spreads(ability):
    """Mummy, Lingering Aroma: whoever touches the holder gets its ability."""

    def spread(hit):
        if (
            not hit.touched
            or hit.striker.hp <= 0
            or hit.striker.item == ABILITY_SHIELD
            or real_ability(hit.striker) in _GAS_PROOF
        ):
            return None
        steps = ability_steps(hit.other, hit.striker, ability)
        return 1, [(hit.other, hit.side, step) for step in steps]

    return spread


def _wandering_spirit(hit):
    """Wandering Spirit: whoever touches the holder trades abilities with it."""
    theirs = real_ability(hit.striker)
    if (
        not hit.touched
        or not theirs
        or theirs in _NOT_TRADED
        or ABILITY_SHIELD in (hit.striker.item, hit.holder.item)
    ):
        return None
    steps = [
        *ability_steps(hit.other, hit.striker, "wanderingspirit"),
        *ability_steps(hit.side, hit.holder, theirs),
    ]
    return 1, [(hit.other, hit.side, step) for step in steps]


# --- Gulp Missile ----------------------------------------------------------------

_GULPING, _GORGING = "cramorantgulping", "cramorantgorging"


def _catches_prey(hit):
    """Gulp Missile: Cramorant comes back from Surf or Dive with something in its beak."""
    user = hit.striker
    if (
        hit.move[constants.ID] not in ("surf", "dive")
        or user.hp <= 0
        or not user.id.startswith("cramorant")
        or trait(user, "_ankimon_form") in (_GULPING, _GORGING)
    ):
        return None
    form = _GULPING if user.hp * 2 > user.maxhp else _GORGING
    step = becomes(hit.other, user, _ankimon_form=form)
    return 1, [(hit.other, hit.other, step)] if step else []


def _spits_prey(hit):
    """Gulp Missile: a hit has it spit that at the attacker."""
    form = trait(hit.holder, "_ankimon_form")
    if form not in (_GULPING, _GORGING):
        return None
    gains = [(hit.side, hit.side, becomes(hit.side, hit.holder, _ankimon_form=None))]
    if hit.striker.hp <= 0:
        return 1, gains
    if not guards_indirect(hit.striker, hit.holder):
        lost = min(hit.striker.hp, int(hit.striker.maxhp / 4))
        gains.append(
            (hit.other, hit.side, (constants.MUTATOR_DAMAGE, hit.other, lost))
        )
        if lost == hit.striker.hp:
            return 1, gains
    if form == _GULPING:
        gains.append((hit.other, hit.side, {constants.DEFENSE: -1}))
    else:
        _, paralysed = _inflicts(hit, hit.other, constants.PARALYZED) or (1, [])
        gains += paralysed
    return 1, gains


#: What a hit sets off for its target's ability, and for its user's.
_WHEN_HIT = {
    "aftermath": (_aftermath,),
    "angerpoint": (_anger_point,),
    "angershell": (_anger_shell,),
    "colorchange": (_color_change,),
    "cursedbody": (_cursed_body,),
    "cutecharm": (_cute_charm,),
    # 11% sleep, 10% paralysis and 9% poison.
    "effectspore": (
        _spores(constants.SLEEP, 0.11),
        _spores(constants.PARALYZED, 0.10 / 0.89),
        _spores(constants.POISON, 0.09 / 0.79),
    ),
    "electromorphosis": (_electromorphosis,),
    "gulpmissile": (_spits_prey,),
    "lingeringaroma": (_spreads("lingeringaroma"),),
    "mummy": (_spreads("mummy"),),
    "perishbody": (_perish_body,),
    "pickpocket": (_pickpocket,),
    "poisonpoint": (_poison_point,),
    "sandspit": (_sand_spit,),
    "seedsower": (_seed_sower,),
    "toxicdebris": (_toxic_debris,),
    "wanderingspirit": (_wandering_spirit,),
    "windpower": (_wind_power,),
}
_WHEN_HITTING = {
    "gulpmissile": (_catches_prey,),
    "magician": (_magician,),
    "poisontouch": (_poison_touch,),
    "stench": (_stench,),
    "toxicchain": (_toxic_chain,),
}


# --- Taking the hit in the holder's stead ------------------------------------------


def _stand_in(state, defender, move):
    """The ability that takes a hit of ``move`` for its holder: Disguise, Ice Face, or None."""
    holder = _ACTIVE(state, defender).active
    striker = _ACTIVE(state, _OPPOSITE[defender]).active
    ability = effective_ability(holder, striker, move_user=striker)
    if move.get("ignoreAbility") or not hasattr(holder, "_ankimon_spent"):
        return None
    if ability == _DISGUISE:
        whole = _DISGUISE not in holder._ankimon_spent and holder.id != "mimikyubusted"
        return _DISGUISE if whole and holder.id.startswith("mimikyu") else None
    if ability == _ICE_FACE and move[constants.CATEGORY] == constants.PHYSICAL:
        form = trait(holder, "_ankimon_form") or holder.id
        return _ICE_FACE if form == "eiscue" else None
    return None


def _take_hit(mutator, outcome, start, defender, ability, hits):
    """Have ``ability`` take the first of the ``hits`` that ``outcome`` has from ``start``."""
    attacker = _OPPOSITE[defender]
    struck = (constants.MUTATOR_DAMAGE, defender)
    dealt = sum(s[2] for s in outcome.instructions[start:] if s[:2] == struck)
    # Neither recoil nor a drain comes of a hit that dealt nothing.
    through = (hits - 1) / hits
    kept = []
    for step in outcome.instructions[start:]:
        if step[:2] == struck:
            continue
        if step[:2] == (constants.MUTATOR_BOOST, attacker):
            # Beast Boost, for a knockout that the hit it took away prevents.
            continue
        # A loss written as a heal is what contact cost, as with a Rocky Helmet.
        if step[:2] == (constants.MUTATOR_DAMAGE, attacker) or (
            step[:2] == (constants.MUTATOR_HEAL, attacker) and step[2] > 0
        ):
            amount = int(step[2] * through)
            if amount:
                kept.append((*step[:2], amount))
            continue
        kept.append(step)
    outcome.instructions[start:] = kept

    def broken(state):
        holder = _ACTIVE(state, defender).active
        lost = int(dealt * through)
        if ability == _ICE_FACE:
            values = form_values(holder, "eiscuenoice")
        else:
            values = {"_ankimon_spent": holder._ankimon_spent | {ability}}
            lost += max(1, int(holder.maxhp / 8))
        return becomes(defender, holder, **values), min(lost, holder.hp)

    change, lost = _in_state(mutator, outcome, broken)
    if lost:
        outcome.add_instruction((*struck, lost))
    outcome.add_instruction(change)


# --- Engine wrappers ---------------------------------------------------------------


def _split(outcome, chance):
    """``outcome`` as it goes on with ``chance``, and a copy for when it does not."""
    if chance >= 1:
        return outcome, []
    without = copy(outcome)
    without.update_percentage(1 - chance)
    outcome.update_percentage(chance)
    return outcome, [without]


def _react(mutator, outcome, reaction, look):
    found = _in_state(mutator, outcome, lambda state: reaction(look(state)))
    if not found or not found[1]:
        return [outcome]
    chance, gains = found
    happens, rest = _split(outcome, chance)
    return [*_with_gains(mutator, happens, gains), *rest]


def _damage(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        start = strike_start(instruction)
        attacker = _OPPOSITE[defender]
        if not damage or start is None or attacking_move[constants.ID] == "painsplit":
            return original(
                mutator, defender, damage, accuracy, attacking_move, instruction
            )

        def before(state):
            holder = _ACTIVE(state, defender).active
            striker = _ACTIVE(state, attacker).active
            own = effective_ability(striker, holder)
            return (
                _WHEN_HIT.get(effective_ability(holder, striker), ()),
                _WHEN_HITTING.get(own, ()),
                _stand_in(state, defender, attacking_move),
                _hits_landed(attacking_move, own, damage, max(1, holder.hp)),
            )

        when_hit, when_hitting, stand_in, hits = _in_state(mutator, instruction, before)
        if not (when_hit or when_hitting or stand_in):
            return original(
                mutator, defender, damage, accuracy, attacking_move, instruction
            )
        guard = _defender_guard(mutator, defender, attacking_move, instruction)
        waits = _goes_first.get()
        out = []
        for outcome in original(
            mutator, defender, damage, accuracy, attacking_move, instruction
        ):
            # As in ``on_hit``: the others are the ones on which the move missed.
            if outcome.frozen or guard:
                out.append(outcome)
                continue
            if stand_in:
                _take_hit(mutator, outcome, start, defender, stand_in, max(1, hits))
            lost = sum(
                step[2]
                for step in outcome.instructions[start:]
                if step[:2] == (constants.MUTATOR_DAMAGE, defender)
            )

            def look(state, lost=lost):
                return _Hit(
                    state,
                    defender,
                    attacker,
                    _ACTIVE(state, defender).active,
                    _ACTIVE(state, attacker).active,
                    attacking_move,
                    hits,
                    lost,
                    waits,
                )

            branches = [outcome]
            for reaction in (*when_hit, *when_hitting):
                branches = [
                    new
                    for branch in branches
                    for new in _react(mutator, branch, reaction, look)
                ]
            out.extend(branches)
        return out

    return get_instructions_from_damage


def _status(original):
    def get_instructions_from_status_effects(
        mutator, defender, status, accuracy, instruction
    ):
        start = strike_start(instruction)
        outcomes = original(mutator, defender, status, accuracy, instruction)
        if start is None or status not in _SHARED:
            return outcomes
        landed = (constants.MUTATOR_APPLY_STATUS, defender, status)
        for outcome in outcomes:
            if landed in outcome.instructions[start:]:
                for step in _in_state(
                    mutator, outcome, lambda state: follow_ups(state, defender, status)
                ):
                    outcome.add_instruction(step)
        return outcomes

    return get_instructions_from_status_effects


def _tailwind(original):
    def get_instructions_from_side_conditions(
        mutator, attacker_string, side_string, condition, instruction
    ):
        start = len(instruction.instructions)
        outcomes = original(
            mutator, attacker_string, side_string, condition, instruction
        )
        if condition != constants.TAILWIND:
            return outcomes
        for outcome in outcomes:
            for step in outcome.instructions[start:]:
                if step[0] != constants.MUTATOR_SIDE_START:
                    continue
                side = step[1]
                holder = _ACTIVE(mutator.state, side).active
                foe = _ACTIVE(mutator.state, _OPPOSITE[side]).active
                if effective_ability(holder, foe) == "windpower":
                    for _, _, charge in charges(side, holder):
                        outcome.add_instruction(charge)
        return outcomes

    return get_instructions_from_side_conditions


def _action(original):
    def resolve(mutator, move, other_move, attacker, defender, first_move, instructions):
        token = _goes_first.set(first_move)
        try:
            return original(
                mutator, move, other_move, attacker, defender, first_move, instructions
            )
        finally:
            _goes_first.reset(token)

    return resolve


def install():
    layer(instruction_generator, "get_instructions_from_damage", "reactions", _damage)
    layer(
        instruction_generator, "get_instructions_from_status_effects", "reactions", _status
    )
    layer(
        instruction_generator,
        "get_instructions_from_side_conditions",
        "reactions.tailwind",
        _tailwind,
    )
    layer(
        find_state_instructions, "get_state_instructions_from_move", "reactions", _action
    )
