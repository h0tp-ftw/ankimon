import copy
import json
from ..poke_engine import constants
from ..pyobj.database_manager import is_shedinja
from ..pyobj.error_handler import show_warning_with_traceback
from ..move_names import format_move_name

# The two battle_status values this module reads and writes. Deliberately NOT
# poke_engine's constants.FAINTED — that one is the engine's internal "dead",
# a different string from the "fainted" persisted on Ankimon's Pokémon rows.
FAINTED = "fainted"
FIGHTING = "fighting"

# battle_info["move_outcomes"] (see poke_engine_hooks.MOVE_MISSED and
# friends) to the game's own line for it. The line names the TARGET, which is the
# wild Pokemon when the player attacked, so each has a plain and a "wild" form,
# exactly as the games word them.
_MOVE_OUTCOME_KEYS = {
    "missed": "battle_attack_avoided",
    "protected": "battle_protected_itself",
    "substitute": "battle_substitute_took_damage",
}


# A side's status condition, read where it happens in the turn. Paralysis, sleep,
# freeze and confusion come before the move, and the first three can stop it, so
# their line replaces the move only on a turn the Pokemon could not act. Burn and
# poison hurt at the end of the turn, after everything else.
_RESIDUAL_STATUSES = {
    constants.BURN: "pokemon_is_burned",
    constants.POISON: "pokemon_is_poisoned",
    constants.TOXIC: "pokemon_is_badly_poisoned",
}
_ALWAYS_SHOWN_BEFORE_THE_MOVE = {constants.CONFUSION}

# The strong weathers' engine ids read as one squashed word ("Primordialsea"), so
# they get the names the games give them.
_WEATHER_NAMES = {
    constants.DESOLATE_LAND: "Extremely Harsh Sunlight",
    constants.HEAVY_RAIN: "Heavy Rain",
    "deltastream": "Strong Winds",
}


def _weather_display_name(weather):
    return _WEATHER_NAMES.get(weather) or weather.replace("-", " ").title()


# Engine weather ids whose "still" line is keyed under a shorter name.
_WEATHER_STILL_KEYS = {"sunnyday": "sun", "sandstorm": "sand"}

# Abilities with which the engine deals no burn or poison damage at the end of the
# turn (poke_engine instruction_generator, the "poison, toxic, and burn damage"
# step): Magic Guard skips it all, Poison Heal replaces poison damage with healing.
# Then "is hurt by" would be wrong, and the neutral "still <status>" reminder shows.
_NO_RESIDUAL_DAMAGE = {
    constants.BURN: frozenset({"magicguard"}),
    constants.POISON: frozenset({"magicguard", "poisonheal"}),
    constants.TOXIC: frozenset({"magicguard", "poisonheal"}),
}


def _engine_ability(battle_info, side, pokemon):
    """``side``'s ability as the engine resolved it this turn, normalized.

    Read from the turn's resulting state when there is one (it reflects anything
    that changed the ability mid-turn), else from the Pokemon itself. Empty when
    the other side's Neutralizing Gas switched it off.
    """
    from ..poke_engine_hooks.ability_rules.suppression import switched_off

    state = battle_info.get("state") if isinstance(battle_info, dict) else None
    active = getattr(getattr(state, side, None), "active", None)
    other = constants.OPPONENT if side == constants.USER else constants.USER
    foe = getattr(getattr(state, other, None), "active", None)
    ability = getattr(active, "ability", None)
    if isinstance(ability, str) and foe is not None and switched_off(active, foe):
        return ""
    if not isinstance(ability, str):
        ability = getattr(pokemon, "ability", None)
    if not isinstance(ability, str):
        return ""
    return "".join(c for c in ability.lower() if c.isalnum())


def _side_status_lines(pokemon, status, acted, translator, ability=""):
    """``(line before the move, announce the move?, line at the end of the turn)``.

    ``acted`` is None when the turn did not say (an older engine hook); then only a
    condition that can stop a Pokemon is taken to have stopped it, as before.
    ``ability`` (normalized) decides whether burn or poison actually hurt.
    """
    if not status or status in (FIGHTING, FAINTED):
        return None, True, None
    if ability in _NO_RESIDUAL_DAMAGE.get(status, ()):
        # No damage this turn: no line here, so the "still <status>" reminder shows.
        return None, True if acted is None else acted, None
    if status in _RESIDUAL_STATUSES:
        line = translator.translate(
            _RESIDUAL_STATUSES[status], pokemon_name=pokemon.display_name
        )
        return None, True if acted is None else acted, line
    if acted is None:
        acted = False
    if acted and status not in _ALWAYS_SHOWN_BEFORE_THE_MOVE:
        return None, True, None
    return _handle_special_battle_status(pokemon, status, translator), acted, None


def _turn_acted(battle_info, side, outcome_msg):
    """Whether ``side`` acted this turn, or None when the turn did not record it."""
    if outcome_msg is not None:
        return True  # A miss or a block means the move was used.
    acted = battle_info.get("acted")
    if not isinstance(acted, dict) or side not in acted:
        return None
    return bool(acted[side])


def _status_of(pokemon):
    status = getattr(pokemon, "battle_status", None)
    return status if isinstance(status, str) else None


def _move_outcome_message(battle_info, attacker, target, translator, wild):
    """The line explaining why ``attacker``'s strike did nothing, or None."""
    outcomes = battle_info.get("move_outcomes") or {}
    key = _MOVE_OUTCOME_KEYS.get(outcomes.get(attacker))
    if key is None:
        return None
    if wild:
        key += "_wild"
    return translator.translate(key, pokemon_name=target.display_name)


def update_pokemon_battle_status(battle_info: dict, enemy_pokemon, main_pokemon):
    """
    Update Pokemon battle status and volatile status based on battle instructions.
    HP is now handled by the main battle loop to ensure a single source of truth.
    This function now only processes status changes.
    """
    if not isinstance(battle_info, dict) or "instructions" not in battle_info:
        return False, False

    instructions = battle_info.get("instructions", [])
    if not instructions:
        return False, False

    enemy_status_changed = False
    main_status_changed = False

    try:
        # Initialize volatile_status sets if they don't exist
        if not hasattr(enemy_pokemon, "volatile_status"):
            enemy_pokemon.volatile_status = set()
        if not hasattr(main_pokemon, "volatile_status"):
            main_pokemon.volatile_status = set()

        for instr in instructions:
            # Skip malformed instructions or instructions this function doesn't handle
            if not isinstance(instr, (list, tuple)) or len(instr) < 2:
                continue

            action = instr[0]
            target = instr[1]

            # This function only handles status, not damage or heal
            if action in [constants.MUTATOR_DAMAGE, constants.MUTATOR_HEAL]:
                continue

            status_value = instr[2] if len(instr) >= 3 else None

            # Handle regular status application
            if action == constants.MUTATOR_APPLY_STATUS and status_value:
                if target == "opponent":
                    if enemy_pokemon.battle_status != status_value:
                        enemy_pokemon.battle_status = status_value
                        enemy_status_changed = True
                elif target == "user":
                    if main_pokemon.battle_status != status_value:
                        main_pokemon.battle_status = status_value
                        main_status_changed = True

            # Handle regular status removal
            elif action == constants.MUTATOR_REMOVE_STATUS:
                if target == "opponent":
                    if enemy_pokemon.battle_status != FIGHTING:
                        enemy_pokemon.battle_status = FIGHTING
                        enemy_status_changed = True
                elif target == "user":
                    if main_pokemon.battle_status != FIGHTING:
                        main_pokemon.battle_status = FIGHTING
                        main_status_changed = True

            # Handle volatile status application
            elif action == constants.MUTATOR_APPLY_VOLATILE_STATUS and status_value:
                if target == "opponent":
                    if status_value not in enemy_pokemon.volatile_status:
                        enemy_pokemon.volatile_status.add(status_value)
                        enemy_status_changed = True
                elif target == "user":
                    if status_value not in main_pokemon.volatile_status:
                        main_pokemon.volatile_status.add(status_value)
                        main_status_changed = True

            # Handle volatile status removal
            elif action == constants.MUTATOR_REMOVE_VOLATILE_STATUS and status_value:
                if target == "opponent":
                    if status_value in enemy_pokemon.volatile_status:
                        enemy_pokemon.volatile_status.discard(status_value)
                        enemy_status_changed = True
                elif target == "user":
                    if status_value in main_pokemon.volatile_status:
                        main_pokemon.volatile_status.discard(status_value)
                        main_status_changed = True

        # Final check for fainted status based on the already-updated HP from the main loop
        if hasattr(enemy_pokemon, "hp") and enemy_pokemon.hp <= 0:
            if enemy_pokemon.battle_status != FAINTED:
                enemy_pokemon.battle_status = FAINTED
                enemy_pokemon.volatile_status = set()  # Clear volatiles on faint
                enemy_status_changed = True

        if hasattr(main_pokemon, "hp") and main_pokemon.hp <= 0:
            if main_pokemon.battle_status != FAINTED:
                main_pokemon.battle_status = FAINTED
                main_pokemon.volatile_status = set()  # Clear volatiles on faint
                main_status_changed = True

        return enemy_status_changed, main_status_changed

    except Exception as e:
        # Use the existing error handler if available, otherwise print
        try:
            from ..pyobj.error_handler import show_warning_with_traceback

            show_warning_with_traceback(e, "Failed to update pokemon battle status")
        except ImportError:
            print(f"ERROR in update_pokemon_battle_status: {e}")
        return False, False


def _display_item_name(engine_item: str, holder=None) -> str:
    """The item's own spelling where it is available, not the engine's id.

    ``to_engine_format`` normalises "cell-battery" to "cellbattery", and no rule
    turns that back into "Cell Battery". The holder still carries the stored
    name -- consumption happens on the engine state, which is rebuilt from the
    Pokemon object on every reset -- so read it off there when the two describe
    the same item, and fall back to the id otherwise.
    """
    engine_item = str(engine_item)
    stored = getattr(holder, "held_item", None)
    if isinstance(stored, str) and stored:
        squashed = stored.replace("-", "").replace("_", "").replace(" ", "").lower()
        if squashed == engine_item.replace("-", "").replace("_", "").lower():
            return stored.replace("-", " ").replace("_", " ").title()
    return engine_item.replace("-", " ").replace("_", " ").title()


class BattleLine(str):
    """One line of a turn's text, and how the review screen shows it.

    ``side`` is the Pokémon it stands with, or None for a line that only the Battle
    Window shows. ``short`` replaces it, if given, where the HUD already names the
    Pokémon, and "" leaves it out there. The ``headline`` is what the Pokémon did, such as its move.
    ``move`` marks the lines that name a move. Every other line is an effect.
    """

    def __new__(cls, text, side=None, *, short=None, headline=False, move=False):
        line = super().__new__(cls, text)
        line.side = side
        line.short = short
        line.headline = headline
        line.move = move
        return line


class BattleLog(str):
    """A turn as one text that keeps its ``BattleLine``s in ``lines``.

    The review screen gets them in the text because Onigiri's HUD replaces
    ``tooltipWithColour``, and its function takes no other arguments.
    """

    def __new__(cls, text, lines=()):
        log = super().__new__(cls, text)
        log.lines = tuple(lines)
        return log


def _side_display_name(target_side: str, main_pokemon, enemy_pokemon) -> str:
    if target_side == "user":
        return (
            main_pokemon.display_name
            if (main_pokemon and hasattr(main_pokemon, "display_name"))
            else "Your Pokemon"
        )
    return (
        enemy_pokemon.display_name
        if (enemy_pokemon and hasattr(enemy_pokemon, "display_name"))
        else "Enemy Pokemon"
    )


def _translate_effect_message(translator, key: str, **kwargs) -> str:
    try:
        if translator:
            result = translator.translate(key, **kwargs)
            if result and result.strip() and result != key:
                return result
    except (KeyError, AttributeError, Exception) as e:
        print(f"Translation error for key '{key}': {e}")

    if (
        key == "battle_effect_transformed"
        and "pokemon_name" in kwargs
        and "target_name" in kwargs
    ):
        return f"{kwargs['pokemon_name']} transformed into {kwargs['target_name']}!"
    if "pokemon_name" in kwargs and "item" in kwargs:
        return f"{kwargs['pokemon_name']} used up its {kwargs['item']}!"
    if "pokemon_name" in kwargs and "status_name" in kwargs:
        if "apply" in key or "still" in key:
            return f"{kwargs['pokemon_name']} is affected by {kwargs['status_name']}!"
        elif "remove" in key:
            return f"{kwargs['pokemon_name']} recovers from {kwargs['status_name']}!"
    return f"Battle effect: {key}"


def _process_battle_effects(
    instructions: list,  # Keep for compatibility but won't use
    translator,
    main_pokemon=None,
    enemy_pokemon=None,
    current_state=None,
    changes=None,
    stated_status_sides=(),
    transform_copied_boosts=None,
    entry_change_count=None,
    entry_transform_copied_boosts=None,
    turn_transform_copied_boosts=None,
    skip_entry_transform=False,
) -> list:
    """
    Process battle changes with Pokemon names and persistent effect messages.
    This version uses the changes variable instead of instructions to generate messages.
    Each one is a ``BattleLine``.
    """
    if not changes or not isinstance(changes, list):
        return []

    effect_messages = []

    def say(target_side, message, short=None):
        effect_messages.append(BattleLine(message, target_side, short=short))

    def get_pokemon_name(target_side: str) -> str:
        return _side_display_name(target_side, main_pokemon, enemy_pokemon)

    def normalize_status_name(status_name: str) -> str:
        return status_name.lower().replace("_", "").replace(" ", "").replace("-", "")

    def safe_translate(key: str, **kwargs) -> str:
        return _translate_effect_message(translator, key, **kwargs)

    # Track newly applied statuses/volatiles from changes
    newly_applied_statuses = set()
    newly_applied_volatiles = set()
    if entry_change_count is not None:
        entry_copied_remaining = {
            side: dict(stages)
            for side, stages in (entry_transform_copied_boosts or {}).items()
            if isinstance(stages, dict)
        }
        turn_copied_remaining = {
            side: dict(stages)
            for side, stages in (turn_transform_copied_boosts or {}).items()
            if isinstance(stages, dict)
        }
        copied_boosts_remaining = None
    else:
        entry_copied_remaining = None
        turn_copied_remaining = None
        copied_boosts_remaining = {
            side: dict(stages)
            for side, stages in (transform_copied_boosts or {}).items()
            if isinstance(stages, dict)
        }

    # First pass: identify newly applied effects
    for change in changes:
        key = change["key"]
        before = change["before"]
        after = change["after"]

        # Track status applications
        if (
            key.endswith(".status")
            and before in (FIGHTING, None)
            and after not in (FIGHTING, None)
        ):
            target = "user" if key.startswith("user.") else "opponent"
            newly_applied_statuses.add((target, normalize_status_name(after)))

        # Track volatile status applications
        elif (
            key.endswith(".volatile_status")
            and isinstance(after, set)
            and isinstance(before, set)
        ):
            target = "user" if key.startswith("user.") else "opponent"
            new_volatiles = after - before if before else after
            for volatile in new_volatiles:
                newly_applied_volatiles.add((target, normalize_status_name(volatile)))

    def _translate_persistent_volatile(volatile_status: str, pokemon_name: str):
        if not translator:
            return None
        norm_volatile = normalize_status_name(volatile_status)
        volatile_key = f"volatile_{norm_volatile}_still"
        try:
            result = translator.translate(
                volatile_key,
                pokemon_name=pokemon_name,
                status_name=volatile_status.replace("_", " ").title(),
            )
            if result and result.strip() and result != volatile_key:
                return result
        except (KeyError, AttributeError, Exception) as e:
            print(f"Translation error for key '{volatile_key}': {e}")
        return None

    def check_persistent_effects():
        """Check for ongoing effects, but skip fainted Pokemon and newly applied statuses."""
        persistent_messages = []

        # Weather (unaffected by fainted status)
        if (
            current_state
            and hasattr(current_state, "weather")
            and current_state.weather
        ):
            weather_id = normalize_status_name(current_state.weather)
            weather_key = (
                f"weather_{_WEATHER_STILL_KEYS.get(weather_id, weather_id)}_still"
            )
            weather_message = safe_translate(
                weather_key, weather=_weather_display_name(current_state.weather)
            )
            # It belongs to neither, so it stands with the wild one's lines.
            persistent_messages.append(BattleLine(weather_message, constants.OPPONENT))

        # Status for main Pokemon
        if main_pokemon and getattr(main_pokemon, "battle_status", None) not in (
            FIGHTING,
            FAINTED,
            None,
        ):
            norm_status = normalize_status_name(main_pokemon.battle_status)
            if (
                ("user", norm_status) not in newly_applied_statuses
                and constants.USER not in stated_status_sides
            ):
                status_key = f"status_{norm_status}_still"
                status_message = safe_translate(
                    status_key,
                    pokemon_name=main_pokemon.display_name,
                    status_name=main_pokemon.battle_status.replace("_", " ").title(),
                )
                # The HUD has a word for it.
                persistent_messages.append(
                    BattleLine(status_message, constants.USER, short="")
                )

        # Status for enemy Pokemon
        if enemy_pokemon and getattr(enemy_pokemon, "battle_status", None) not in (
            FIGHTING,
            FAINTED,
            None,
        ):
            norm_status = normalize_status_name(enemy_pokemon.battle_status)
            if (
                ("opponent", norm_status) not in newly_applied_statuses
                and constants.OPPONENT not in stated_status_sides
            ):
                status_key = f"status_{norm_status}_still"
                status_message = safe_translate(
                    status_key,
                    pokemon_name=enemy_pokemon.display_name,
                    status_name=enemy_pokemon.battle_status.replace("_", " ").title(),
                )
                # The HUD has a word for it.
                persistent_messages.append(
                    BattleLine(status_message, constants.OPPONENT, short="")
                )

        # Volatile for main Pokemon
        if (
            main_pokemon
            and getattr(main_pokemon, "battle_status", None) != FAINTED
            and hasattr(main_pokemon, "volatile_status")
            and main_pokemon.volatile_status
        ):
            for volatile_status in main_pokemon.volatile_status:
                norm_volatile = normalize_status_name(volatile_status)
                if ("user", norm_volatile) not in newly_applied_volatiles:
                    volatile_message = _translate_persistent_volatile(
                        volatile_status, main_pokemon.display_name
                    )
                    if volatile_message:
                        persistent_messages.append(
                            BattleLine(volatile_message, constants.USER)
                        )

        # Volatile for enemy Pokemon
        if (
            enemy_pokemon
            and getattr(enemy_pokemon, "battle_status", None) != FAINTED
            and hasattr(enemy_pokemon, "volatile_status")
            and enemy_pokemon.volatile_status
        ):
            for volatile_status in enemy_pokemon.volatile_status:
                norm_volatile = normalize_status_name(volatile_status)
                if ("opponent", norm_volatile) not in newly_applied_volatiles:
                    volatile_message = _translate_persistent_volatile(
                        volatile_status, enemy_pokemon.display_name
                    )
                    if volatile_message:
                        persistent_messages.append(
                            BattleLine(volatile_message, constants.OPPONENT)
                        )

        return persistent_messages

    # Add persistent effect messages first
    if current_state and (main_pokemon or enemy_pokemon):
        effect_messages.extend(check_persistent_effects())

    # Process changes to generate messages
    for idx, change in enumerate(changes):
        try:
            key = change["key"]
            before = change["before"]
            after = change["after"]

            # Skip if no actual change
            if before == after:
                continue

            # Handle status changes
            if key.endswith(".status"):
                target = "user" if key.startswith("user.") else "opponent"
                pokemon_name = get_pokemon_name(target)

                # Status applied — fainting gets its own dedicated message
                # elsewhere (enemy_pokemon_fainted / player_pokemon_fainted),
                # so skip it here: falling through to the generic
                # status_unknown_apply template produced the nonsensical
                # "X is affected by Fainted!".
                if (
                    before in (FIGHTING, None)
                    and after not in (FIGHTING, None)
                    and after != FAINTED
                ):
                    normalized_status = normalize_status_name(after)
                    translation_key = f"status_{normalized_status}_apply"

                    if after.lower() in constants.KNOWN_REGULAR_STATUSES:
                        message = safe_translate(
                            translation_key,
                            pokemon_name=pokemon_name,
                            status_name=after.replace("_", " ").title(),
                        )
                    else:
                        status_name = after.replace("_", " ").title()
                        message = safe_translate(
                            "status_unknown_apply",
                            pokemon_name=pokemon_name,
                            status_name=status_name,
                        )
                    say(target, message)

                # Status removed — same "fainted" exclusion as above (a
                # fresh encounter resetting fainted -> fighting shouldn't
                # print "X recovers from Fainted!").
                elif (
                    before not in (FIGHTING, None)
                    and after in (FIGHTING, None)
                    and before != FAINTED
                ):
                    normalized_status = normalize_status_name(before)
                    translation_key = f"status_{normalized_status}_remove"

                    if before.lower() in constants.KNOWN_REGULAR_STATUSES:
                        message = safe_translate(
                            translation_key,
                            pokemon_name=pokemon_name,
                            status_name=before.replace("_", " ").title(),
                        )
                    else:
                        status_name = before.replace("_", " ").title()
                        message = safe_translate(
                            "status_unknown_remove",
                            pokemon_name=pokemon_name,
                            status_name=status_name,
                        )
                    say(target, message)

            # Handle volatile status changes
            elif key.endswith(".volatile_status"):
                target = "user" if key.startswith("user.") else "opponent"
                pokemon_name = get_pokemon_name(target)

                if isinstance(after, set) and isinstance(before, set):
                    # New volatile statuses added
                    added_volatiles = after - before if before else after
                    for volatile_status in added_volatiles:
                        normalized_status = normalize_status_name(volatile_status)
                        if normalized_status == constants.TRANSFORM:
                            if (
                                skip_entry_transform
                                and entry_change_count is not None
                                and idx < entry_change_count
                            ):
                                continue
                            foe = "opponent" if target == "user" else "user"
                            message = safe_translate(
                                "battle_effect_transformed",
                                pokemon_name=pokemon_name,
                                target_name=get_pokemon_name(foe),
                            )
                            say(target, message)
                            continue
                        translation_key = f"volatile_{normalized_status}_apply"

                        if normalized_status in constants.KNOWN_VOLATILE_STATUSES:
                            message = safe_translate(
                                translation_key,
                                pokemon_name=pokemon_name,
                                status_name=volatile_status.replace("_", " ").title(),
                            )
                        else:
                            status_name = volatile_status.replace("_", " ").title()
                            message = safe_translate(
                                "volatile_status_unknown_apply",
                                pokemon_name=pokemon_name,
                                status_name=status_name,
                            )
                        say(target, message)

                    # Volatile statuses removed
                    removed_volatiles = before - after if before else set()
                    for volatile_status in removed_volatiles:
                        normalized_status = normalize_status_name(volatile_status)
                        translation_key = f"volatile_{normalized_status}_remove"

                        if normalized_status in constants.KNOWN_VOLATILE_STATUSES:
                            message = safe_translate(
                                translation_key,
                                pokemon_name=pokemon_name,
                                status_name=volatile_status.replace("_", " ").title(),
                            )
                        else:
                            status_name = volatile_status.replace("_", " ").title()
                            message = safe_translate(
                                "volatile_status_unknown_remove",
                                pokemon_name=pokemon_name,
                                status_name=status_name,
                            )
                        say(target, message)

            # Handle HP changes (healing detection)
            elif key.endswith(".hp"):
                target = "user" if key.startswith("user.") else "opponent"
                pokemon_name = get_pokemon_name(target)

                # Only show healing messages (HP increased)
                if (
                    isinstance(before, (int, float))
                    and isinstance(after, (int, float))
                    and after > before
                ):
                    heal_amount = int(after - before)
                    message = safe_translate(
                        "effect_health_restored",
                        pokemon_name=pokemon_name,
                        heal_amount=heal_amount,
                    )
                    # The review screen shows it beside the HP instead.
                    say(None, message)

            # Handle a held item being spent
            elif key.endswith(".item"):
                # Only consumption. An item ARRIVING (Thief, Trick, a switch-in)
                # is a different event and reads wrong in this wording.
                if before and after is None:
                    target = "user" if key.startswith("user.") else "opponent"
                    holder = main_pokemon if target == "user" else enemy_pokemon
                    message = safe_translate(
                        "effect_item_consumed",
                        pokemon_name=get_pokemon_name(target),
                        item=_display_item_name(before, holder),
                    )
                    say(target, message)

            # Handle stat boost changes
            elif any(
                key.endswith(f".{stat}_boost")
                for stat in [
                    "attack",
                    "defense",
                    "special_attack",
                    "special_defense",
                    "speed",
                    "accuracy",
                    "evasion",
                ]
            ):
                target = "user" if key.startswith("user.") else "opponent"
                pokemon_name = get_pokemon_name(target)

                # Extract stat name from key and localize it (official game name
                # per language, English-prettified fallback).
                from ..localized_text import stat_name as _stat_name

                stat_part = key.split(".")[-1].replace("_boost", "")
                stat_name = _stat_name(stat_part, stat_part.replace("_", " ").title())

                if isinstance(before, (int, float)) and isinstance(after, (int, float)):
                    if entry_change_count is not None:
                        phase_copied = (
                            entry_copied_remaining
                            if idx < entry_change_count
                            else turn_copied_remaining
                        )
                    else:
                        phase_copied = copied_boosts_remaining
                    side_copied = phase_copied.get(target) if phase_copied else None
                    if side_copied is not None and stat_part in side_copied:
                        baseline = side_copied.pop(stat_part)
                    else:
                        baseline = before
                    change_amount = after - baseline
                    if change_amount != 0:
                        direction = safe_translate(
                            "stat_increased" if change_amount > 0 else "stat_decreased"
                        )
                        message = safe_translate(
                            "effect_stat_change",
                            pokemon_name=pokemon_name,
                            stat=stat_name,
                            direction=direction,
                            amount=abs(change_amount),
                        )
                        short = safe_translate(
                            "stat_rose_short"
                            if change_amount > 0
                            else "stat_fell_short",
                            stat=stat_name,
                        )
                        say(target, message, short)

            # An ability changes only through Trace copying the foe's on entry
            # (battle_abilities.apply_trace).
            elif key.endswith(".active.ability") and before == "trace" and after:
                from ..localized_text import ability_name as _ability_name

                target = "user" if key.startswith("user.") else "opponent"
                foe = "opponent" if target == "user" else "user"
                # The copied ability is the foe's own, so its Pokemon has the
                # display name ("Sand Stream"); the engine only has the id.
                foe_pokemon = enemy_pokemon if foe == "opponent" else main_pokemon
                display = getattr(foe_pokemon, "ability", None)
                if not isinstance(display, str) or (
                    "".join(c for c in display.lower() if c.isalnum()) != after
                ):
                    display = after.title()
                message = safe_translate(
                    "battle_effect_ability_traced",
                    pokemon_name=get_pokemon_name(target),
                    foe_name=get_pokemon_name(foe),
                    ability=_ability_name(after, display),
                )
                say(target, message)

            # Handle weather changes
            elif key == "weather":
                if before != after:
                    # Weather started
                    if before is None and after is not None:
                        weather_name = _weather_display_name(after)
                        message = safe_translate(
                            "battle_effect_weather_start", weather=weather_name
                        )
                        say(constants.OPPONENT, message)
                    # Weather ended
                    elif before is not None and after is None:
                        weather_name = _weather_display_name(before)
                        message = safe_translate(
                            "battle_effect_weather_end", weather=weather_name
                        )
                        say(constants.OPPONENT, message)
                    # Weather changed
                    elif before is not None and after is not None:
                        old_weather = _weather_display_name(before)
                        new_weather = _weather_display_name(after)
                        message = safe_translate(
                            "battle_effect_weather_end", weather=old_weather
                        )
                        say(constants.OPPONENT, message)
                        message = safe_translate(
                            "battle_effect_weather_start", weather=new_weather
                        )
                        say(constants.OPPONENT, message)

            # Handle side condition changes
            elif ".side_conditions." in key:
                target = "user" if key.startswith("user.") else "opponent"
                condition_name = key.split(".")[-1]

                # Side condition started or increased
                if (
                    isinstance(before, (int, float))
                    and isinstance(after, (int, float))
                    and after > before
                ):
                    message = safe_translate(
                        "battle_effect_side_condition",
                        condition=condition_name.replace("_", " ").title(),
                        side="your team" if target == "user" else "the opposing team",
                    )
                    say(target, message)

            # Handle wish changes
            elif key.endswith(".wish"):
                target = "user" if key.startswith("user.") else "opponent"
                pokemon_name = get_pokemon_name(target)

                # Wish started (assuming tuple format: (turns, heal_amount))
                if isinstance(after, tuple) and len(after) >= 2 and after[1] > 0:
                    if not isinstance(before, tuple) or before[1] == 0:
                        heal_amount = after[1]
                        message = safe_translate(
                            "wish_started",
                            pokemon_name=pokemon_name,
                            heal_amount=heal_amount,
                        )
                        say(target, message)

            # Handle future sight changes
            elif key.endswith(".future_sight"):
                target = "user" if key.startswith("user.") else "opponent"

                # Future sight started
                if isinstance(after, tuple) and len(after) >= 2 and after[0] > 0:
                    if not isinstance(before, tuple) or before[0] == 0:
                        user_pokemon_name = get_pokemon_name(target)
                        message = safe_translate(
                            "futuresight_start",
                            pokemon_name=user_pokemon_name,
                            target_pokemon="the opposing Pokemon",
                        )
                        say(target, message)

                # Future sight decremented (still active)
                elif (
                    isinstance(before, tuple)
                    and isinstance(after, tuple)
                    and len(before) >= 1
                    and len(after) >= 1
                    and after[0] > 0
                ):
                    if before[0] > after[0] and after[0] > 0:
                        message = safe_translate(
                            "futuresight_still_active",
                            side="your team"
                            if target == "user"
                            else "the opposing team",
                        )
                        say(target, message)

                # Future sight ended (hit)
                elif (
                    isinstance(before, tuple)
                    and isinstance(after, tuple)
                    and len(before) >= 1
                    and len(after) >= 1
                    and after[0] == 0
                ):
                    if before[0] > 0 and after[0] == 0:
                        message = safe_translate(
                            "futuresight_hits",
                            side="your team"
                            if target == "user"
                            else "the opposing team",
                        )
                        say(target, message)

        except Exception as e:
            print(f"Error processing state change {change}: {e}")
            say(constants.USER, "Battle effect occurred (processing error)")
            continue

    return effect_messages


def validate_pokemon_status(pokemon):
    """
    Ensure Pokemon has valid battle_status and volatile_status.
    """

    # Valid status codes from const.py
    valid_statuses = {
        "brn",
        "frz",
        "par",
        "psn",
        "tox",
        "slp",
        "confusion",
        "flinching",
        FAINTED,
        FIGHTING,
    }

    # Mirror PokemonObject._normalize_battle_status: strip + lower, None/blank
    # means healthy. A padded "  par  " must stay "par", not fall through the
    # invalid-status branch and be silently reset to "fighting".
    current_status = (
        str(getattr(pokemon, "battle_status", None) or "").strip().lower() or "fighting"
    )

    # Ensure volatile_status exists
    if not hasattr(pokemon, "volatile_status"):
        pokemon.volatile_status = set()

    # If status is not valid, default to fighting (or fainted if HP <= 0)
    if current_status not in valid_statuses:
        if hasattr(pokemon, "hp") and pokemon.hp <= 0:
            return FAINTED
        else:
            return FIGHTING

    # If Pokemon is fainted but status isn't fainted, override
    if hasattr(pokemon, "hp") and pokemon.hp <= 0 and current_status != FAINTED:
        return FAINTED

    # If Pokemon has HP > 0 but status is fainted, revert to fighting
    if hasattr(pokemon, "hp") and pokemon.hp > 0 and current_status == "fainted":
        return "fighting"

    # If Pokemon is NOT fainted but status is fainted, override back to fighting
    if hasattr(pokemon, "hp") and pokemon.hp > 0 and current_status == "fainted":
        return "fighting"

    return current_status


def battle_lines(
    battle_info: dict,
    multiplier: float,
    main_pokemon,
    enemy_pokemon,
    user_attack: str,
    enemy_attack: str,
    dmg_from_user_move: int,
    dmg_from_enemy_move: int,
    user_hp_after: int,
    opponent_hp_after: int,
    battle_status: str,
    pokemon_encounter: int,
    translator,
    changes,
    review_based_damage: bool = True,
    explain_no_damage: bool = True,
) -> list:
    """
    Everything that happened in a turn, one ``BattleLine`` each.

    This function centralizes all battle message generation and now uses
    format_move_name to display official move names.
    """

    if not isinstance(battle_info, dict):
        return [
            BattleLine(
                translator.translate("invalid_battle_data_error"), constants.USER
            )
        ]

    # Initialize message components
    message_parts = []

    try:
        # 1. Multiplier display
        if review_based_damage:
            formatted_multiplier = f"{multiplier:.1f}"
            message_parts.append(
                BattleLine(
                    translator.translate(
                        "battle_multiplier_display", multiplier=formatted_multiplier
                    )
                )
            )

        # "Show Missed & Blocked Attacks" off: drop the outcome lines only.
        if not explain_no_damage:
            battle_info = {**battle_info, "move_outcomes": {}}

        # Status lines already said this turn, so the "still <status>" reminder
        # is not repeated for that side, and the burn and poison lines for the end.
        stated_status_sides = set()
        end_of_turn_lines = []

        def attack_section(
            side, pokemon, status, attack, announcement_key, target, wild
        ):
            outcome_msg = _move_outcome_message(
                battle_info, side, target, translator, wild=wild
            )
            before, announce, after = _side_status_lines(
                pokemon,
                status,
                _turn_acted(battle_info, side, outcome_msg),
                translator,
                _engine_ability(battle_info, side, pokemon),
            )
            if before or after:
                stated_status_sides.add(side)

            def say(text, **shown):
                if text:
                    message_parts.append(BattleLine(text, side, **shown))

            # It is the main thing if it stopped the Pokémon from moving.
            say(before, headline=not announce)
            if announce:

                def announcement(move):
                    name = format_move_name(move)
                    text = translator.translate(
                        announcement_key,
                        pokemon_name=pokemon.display_name,
                        attack_name=name,
                    )
                    say(text, short=name, headline=True, move=True)

                announcement(attack)
                if side == constants.USER and "me_first_copied" in battle_info:
                    # As in the games: "X used Me First!", then the attack it
                    # copied, or "But it failed!".
                    copied = battle_info["me_first_copied"]
                    if copied:
                        announcement(copied)
                    else:
                        say(translator.translate("move_failed"))
                if side in (battle_info.get("transform_failed") or ()):
                    say(translator.translate("move_failed"))
                say(outcome_msg)
            if after:
                end_of_turn_lines.append(BattleLine(after, side))

        entry_change_count = int(battle_info.get("entry_change_count") or 0)
        if entry_change_count > 0 and isinstance(changes, list):
            for change in changes[:entry_change_count]:
                key = change.get("key", "")
                before = change.get("before")
                after = change.get("after")
                if (
                    key.endswith(".volatile_status")
                    and isinstance(after, set)
                    and isinstance(before, set)
                    and constants.TRANSFORM in (after - before)
                ):
                    target = "user" if key.startswith("user.") else "opponent"
                    foe = "opponent" if target == "user" else "user"
                    message = _translate_effect_message(
                        translator,
                        "battle_effect_transformed",
                        pokemon_name=_side_display_name(
                            target, main_pokemon, enemy_pokemon
                        ),
                        target_name=_side_display_name(
                            foe, main_pokemon, enemy_pokemon
                        ),
                    )
                    message_parts.append(BattleLine(message, target))

        # 2. Enemy attack section
        if enemy_attack and enemy_attack != constants.DO_NOTHING_MOVE:
            attack_section(
                constants.OPPONENT,
                enemy_pokemon,
                _status_of(enemy_pokemon),
                enemy_attack,
                "enemy_attack_announcement",
                main_pokemon,
                wild=False,
            )

        # 3. User attack section
        if user_attack and user_attack != constants.DO_NOTHING_MOVE:
            # "fainted" gets no status line, for the same reason
            # _process_battle_effects excludes it: there is no status_fainted_* /
            # pokemon_is_fainted key, so it fell through to the generic
            # "pokemon_special_condition" template and printed "X is affected by
            # Fainted!" on every turn the player's Pokemon went down (battle_loop
            # sets battle_status from validate_pokemon_status(), which returns
            # "fainted" for any hp <= 0). Fainting has its own message
            # (player_pokemon_fainted, raised by handle_main_pokemon_faint), so the
            # normal "X used Y!" announcement prints instead.
            attack_section(
                constants.USER,
                main_pokemon,
                battle_status,
                user_attack,
                "player_attack_announcement",
                enemy_pokemon,
                wild=True,
            )

        # 4. Process all other battle effect instructions
        if isinstance(battle_info, dict) and "instructions" in battle_info:
            try:
                effects_messages = _process_battle_effects(
                    battle_info["instructions"],
                    translator,
                    main_pokemon=main_pokemon,
                    enemy_pokemon=enemy_pokemon,
                    current_state=battle_info.get("state"),
                    changes=changes,
                    stated_status_sides=stated_status_sides,
                    transform_copied_boosts=battle_info.get("transform_copied_boosts"),
                    entry_change_count=entry_change_count,
                    entry_transform_copied_boosts=battle_info.get(
                        "entry_transform_copied_boosts"
                    ),
                    turn_transform_copied_boosts=battle_info.get(
                        "turn_transform_copied_boosts"
                    ),
                    skip_entry_transform=True,
                )
                if effects_messages:
                    message_parts.extend(effects_messages)
            except Exception as e:
                message_parts.append(
                    BattleLine(
                        translator.translate("battle_effects_error", error=str(e)[:50]),
                        constants.USER,
                    )
                )

        # 5. Burn and poison, which hurt at the end of the turn
        message_parts.extend(end_of_turn_lines)

        return [line for line in message_parts if line] or [
            BattleLine(
                translator.translate("battle_message_empty_fallback"), constants.USER
            )
        ]

    except Exception as e:
        show_warning_with_traceback(
            exception=e, message="Critical error generating battle message"
        )
        error_msg = translator.translate("battle_processing_error", error=str(e)[:100])
        lines = [BattleLine(error_msg, constants.USER)]
        if review_based_damage:
            text = translator.translate(
                "battle_multiplier_display", multiplier=multiplier
            )
            lines.insert(0, BattleLine(text))
        return lines


def process_battle_data(*args, **kwargs) -> str:
    """The turn's ``battle_lines`` as one text."""
    return "\n".join(battle_lines(*args, **kwargs))


def _handle_special_battle_status(main_pokemon, battle_status: str, translator) -> str:
    """Handle special battle status conditions using the provided constants."""

    try:
        status_messages = {
            constants.SLEEP: "pokemon_is_sleeping",
            constants.PARALYZED: "pokemon_is_paralyzed",
            constants.FROZEN: "pokemon_is_frozen",
            constants.BURN: "pokemon_is_burned",
            constants.POISON: "pokemon_is_poisoned",
            constants.TOXIC: "pokemon_is_badly_poisoned",
            constants.CONFUSION: "pokemon_is_confused",
            constants.FLINCH: "pokemon_flinched",
            constants.TAUNT: "pokemon_is_taunted",
        }

        # Check if we have a predefined message for this status
        if battle_status in status_messages:
            return translator.translate(
                status_messages[battle_status], pokemon_name=main_pokemon.display_name
            )
        else:
            # Generic status message for unknown conditions
            return translator.translate(
                "pokemon_special_condition",
                pokemon_name=main_pokemon.display_name,
                condition=battle_status.replace("_", " ").title(),
            )

    except Exception as e:
        # Non‐fatal: return generic message
        show_warning_with_traceback(
            exception=e, message="Error handling special battle status"
        )
        return translator.translate(
            "pokemon_special_condition",
            pokemon_name=main_pokemon.display_name,
            condition=battle_status.replace("_", " ").title(),
        )


def calculate_hp(base_stat_hp, level, ev, iv, pokemon_id=None, pokemon_name=None):
    if is_shedinja(pokemon_id, pokemon_name):
        return 1
    ev_value = ev["hp"] / 4
    iv_value = iv["hp"]
    # hp = int(((iv + 2 * (base_stat_hp + ev) + 100) * level) / 100 + 10)
    hp = int(((((2 * base_stat_hp) + iv_value + ev_value) * level) / 100) + level + 10)
    return hp
