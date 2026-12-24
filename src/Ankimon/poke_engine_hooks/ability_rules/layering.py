"""Layering helpers for the ability rules: wrap an engine function once per tag.

The pinned engine is a git submodule, so every rule reaches it by wrapping one
of its functions. Several rules can wrap the same function; each does so through
``layer`` with its own tag. A layer is added only when no layer with that tag
is in the chain of functions the current one stands in for, so a repeated
installation, also after Ankimon's own wrappers were reloaded on top, is a
no-op.
"""

import functools
import inspect

from ...poke_engine import constants, damage_calculator, find_state_instructions

_LAYERS = "_ankimon_ability_rules_layers"
#: Module global through which Ankimon's damage wrappers reach their original.
_ORIGINAL_DAMAGE_GENERATOR = "_original_get_instructions_from_damage"


def _stands_in_for(function):
    """The functions ``function`` may have been wrapped around."""
    found = [
        getattr(function, "__wrapped__", None),
        getattr(function, "_ankimon_wrapped_function", None),
    ]
    if isinstance(function, functools.partial):
        found += [function.func, *function.args]
    for cell in getattr(function, "__closure__", None) or ():
        try:
            found.append(cell.cell_contents)
        except ValueError:
            # An empty cell.
            pass
    code = getattr(function, "__code__", None)
    if code is not None and _ORIGINAL_DAMAGE_GENERATOR in code.co_names:
        found.append(function.__globals__.get(_ORIGINAL_DAMAGE_GENERATOR))
    return [
        inner
        for inner in found
        if inspect.isfunction(inner)
        or inspect.ismethod(inner)
        or isinstance(inner, functools.partial)
    ]


def _has_layer(function, tag, seen):
    if id(function) in seen:
        return False
    seen.add(id(function))
    if tag in getattr(function, _LAYERS, ()):
        return True
    return any(_has_layer(inner, tag, seen) for inner in _stands_in_for(function))


def _once(current, tag, wrap):
    if _has_layer(current, tag, set()):
        return current
    wrapped = functools.wraps(current)(wrap(current))
    setattr(wrapped, _LAYERS, (*getattr(current, _LAYERS, ()), tag))
    return wrapped


def layer(module, name, tag, wrap):
    """Replace ``module.name`` with ``wrap(original)``, once per ``tag``.

    ``functools.wraps`` carries the markers earlier layers left on the function
    (``_ankimon_ohko``, the damage wrapper's version, ...) up to the new
    outermost one, so their own reload guards still find themselves installed.
    """
    current = getattr(module, name)
    wrapped = _once(current, tag, wrap)
    if wrapped is not current:
        setattr(module, name, wrapped)
    return wrapped


def layer_lookup(lookup, name, tag, wrap):
    """``layer`` for one handler of an engine registry such as ``move_lookup``."""
    current = lookup[name]
    wrapped = _once(current, tag, wrap)
    if wrapped is not current:
        lookup[name] = wrapped
    return wrapped


def layer_damage(tag, wrap):
    """``layer`` on the damage formula.

    The move resolver imported it by value, so its name there is kept equal to
    the calculator's.
    """
    previous = damage_calculator._calculate_damage
    calculate = layer(damage_calculator, "_calculate_damage", tag, wrap)
    if find_state_instructions._calculate_damage is previous:
        find_state_instructions._calculate_damage = calculate
    return calculate


def do_nothing(move):
    """What ``move`` becomes when it cannot work at all: Splash, still of its type
    and category.

    Its user did choose ``move``, whether or not it works: Protean takes on its
    type, and an attack brings Aegislash into Blade form. The engine reads both
    off the resolved move. An attack without power is to the engine one that its
    target is immune to, so nothing else comes of it.
    """
    splash = find_state_instructions.lookup_move(constants.DO_NOTHING_MOVE)
    kept = (constants.TYPE, constants.CATEGORY)
    return {**splash, **{key: move[key] for key in kept}}


def strike_start(instruction):
    """Where this strike's own instructions begin in ``instruction``, or None.

    None when ``instruction`` is not the branch of a turn that is still acting:
    a copy the engine froze (a miss, an immunity), or anything that is not a
    turn branch at all. The engine appends to the branch while it resolves the
    strike, so the index is the length as found now.
    """
    instructions = getattr(instruction, "instructions", None)
    if getattr(instruction, "frozen", False) or not isinstance(instructions, list):
        return None
    return len(instructions)
