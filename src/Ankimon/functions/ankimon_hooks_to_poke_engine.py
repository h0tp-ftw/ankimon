        return (
            battle_info,
            new_state,
            dmg_from_enemy_move,
            dmg_from_user_move,
            mutator_full_reset,
            battle_info_changes,
        )

    except Exception as e:
        show_warning_with_traceback(exception=e, message="Error simulating battle:")


def diff_states(state_before, state_after, path="", changes=None):
    """
    Recursively compare two state objects and return a list of changed attributes.
    Returns changes in format: {'key': path, 'before': value_before, 'after': value_after}
    """
    if changes is None:
        changes = []

    # Handle None cases
    if state_before is None and state_after is None:
        return changes
    if state_before is None or state_after is None:
        changes.append(
            {"key": path or "root", "before": state_before, "after": state_after}
        )
        return changes

    # Handle primitive types (int, float, str, bool)
    if isinstance(state_before, (int, float, str, bool)) or isinstance(
        state_after, (int, float, str, bool)
    ):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    # Handle sets
    if isinstance(state_before, set) or isinstance(state_after, set):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    # Handle tuples
    if isinstance(state_before, tuple) or isinstance(state_after, tuple):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    # Handle lists
    if isinstance(state_before, list) and isinstance(state_after, list):
        # Compare list lengths and elements
        if len(state_before) != len(state_after):
            changes.append(
                {
                    "key": f"{path}.length" if path else "length",
                    "before": len(state_before),
                    "after": len(state_after),
                }
            )

        # Compare elements up to the shorter length
        min_len = min(len(state_before), len(state_after))
        for i in range(min_len):
            new_path = f"{path}[{i}]" if path else f"[{i}]"
            diff_states(state_before[i], state_after[i], new_path, changes)

        # Handle extra elements in longer list
        if len(state_before) > min_len:
            for i in range(min_len, len(state_before)):
                new_path = f"{path}[{i}]" if path else f"[{i}]"
                changes.append(
                    {"key": new_path, "before": state_before[i], "after": None}
                )
        elif len(state_after) > min_len:
            for i in range(min_len, len(state_after)):
                new_path = f"{path}[{i}]" if path else f"[{i}]"
                changes.append(
                    {"key": new_path, "before": None, "after": state_after[i]}
                )
        return changes

    # Handle dictionaries
    if isinstance(state_before, dict) and isinstance(state_after, dict):
        all_keys = set(state_before.keys()) | set(state_after.keys())
        for key in all_keys:
            new_path = f"{path}.{key}" if path else str(key)
            before_val = state_before.get(key, None)
            after_val = state_after.get(key, None)
            diff_states(before_val, after_val, new_path, changes)
        return changes

    # Handle custom objects - check if they're the same type
    if type(state_before) != type(state_after):
        changes.append(
            {"key": path or "root", "before": state_before, "after": state_after}
        )
        return changes

    # Custom class: inherited slots remain part of the battle state too.
    attrs = set()
    for obj in (state_before, state_after):
        # __dict__ attributes
        if hasattr(obj, "__dict__"):
            attrs.update(vars(obj).keys())
        for cls in obj.__class__.__mro__:
            slots = cls.__dict__.get("__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            attrs.update(slots)

    if attrs:
        for attr in attrs:
            if attr in ("__dict__", "__weakref__") or attr.startswith("_ankimon_"):
                continue
            before_val = getattr(state_before, attr, None)
            after_val = getattr(state_after, attr, None)
            new_path = f"{path}.{attr}" if path else attr
            diff_states(before_val, after_val, new_path, changes)

    return changes
