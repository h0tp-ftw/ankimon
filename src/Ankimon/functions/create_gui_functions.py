"""The reviewer HUD's markup, styled and plain. Everything it shows is escaped here."""

from html import escape
from typing import Any, NamedTuple
from urllib.parse import quote

from ..const import status_names
from ..pixel_theme import colors

# Their boxes are dark, so the text on them is white.
_DARK_BOXES = ("psn", "tox", "fainted")

_CAPTURED = '<span id="captured-state">{}[CAPTURED]</span>'

# Says that a Pokémon is shiny when its name, which would be gold, is hidden.
_STAR = (
    '<svg role="img" aria-label="Shiny" viewBox="0 0 13 13" width="13" '
    'height="13" shape-rendering="crispEdges" fill="currentColor">'
    '<path d="M6 0h1v2h-1zM5 2h3v2h-3zM4 4h5v1h-5zM2 5h9v1h-9zM0 6h13v1h-13z'
    'M2 7h9v1h-9zM4 8h5v1h-5zM5 9h3v2h-3zM6 11h1v2h-1z"/></svg>'
)

# A boost's name in the engine, in a chip and in plain text.
_BOOSTS = (
    ("attack_boost", "Atk", "atk"),
    ("defense_boost", "Def", "def"),
    ("special_attack_boost", "SpA", "SpA"),
    ("special_defense_boost", "SpD", "SpD"),
    ("speed_boost", "Spe", "SPE"),
    ("accuracy_boost", "Acc", "ACC"),
    ("evasion_boost", "Eva", "EVD"),
)
# From six stages down to six up.
_MULTIPLIERS = (
    *("0.25", "0.29", "0.33", "0.4", "0.5", "0.67"),
    *("1", "1.5", "2", "2.5", "3", "3.5", "4"),
)


class Battler(NamedTuple):
    """One side of the battle. ``sprite`` is the picture, or "" when it's hidden.

    ``types`` are the ones it has now, as (key, name to show). Only the wild Pokémon's
    are shown. ``stronger`` puts IV+ beside them."""

    pokemon: Any
    hp: int
    max_hp: int
    sprite: str
    wild: bool
    owned: bool = False
    types: tuple = ()
    stronger: bool = False


def sprite_html(url, attributes):
    return f'<img src="{escape(url)}" alt="" {attributes}>'


def _shown(settings, key):
    return bool(settings.get(f"gui.hud_{key}"))


def _gender_symbol(pokemon, name_shown):
    """The ♂/♀ part for a Pokémon's HUD name line, or "" for none.

    Gender is stored as "M"/"F", with "N" or "Genderless" for genderless
    species. Older saves may use "Male"/"Female", and saves can lack the field.
    Anything unrecognised shows nothing. Some species already carry the symbol
    in their name (Nidoran♀/♂), so skip it when the name is shown.
    """
    gender = str(getattr(pokemon, "gender", None) or "").strip().upper()
    if gender in ("M", "MALE"):
        symbol = "♂"
    elif gender in ("F", "FEMALE"):
        symbol = "♀"
    else:
        return ""
    if name_shown and symbol in str(getattr(pokemon, "display_name", "") or ""):
        return ""
    return symbol


def _facts(battler, settings):
    """The parts of the name line that are switched on, ready for the page."""
    pokemon = battler.pokemon
    name = _shown(settings, "pokemon_name")
    shiny = "enemy_shiny_indicator" if battler.wild else "player_shiny_indicator"
    facts = {
        "id": _shown(settings, "pokemon_id")
        and getattr(pokemon, "pokedex_id", pokemon.id),
        "name": name and pokemon.display_name,
        "gender": _shown(settings, "pokemon_gender") and _gender_symbol(pokemon, name),
        "shiny": bool(pokemon.shiny) and _shown(settings, shiny),
        "gen": _shown(settings, "pokemon_gen") and getattr(pokemon, "generation", 1),
        "level": _shown(settings, "pokemon_lvl") and pokemon.level,
        # A name in foil says it, and nothing does while names are hidden.
        "gift": name
        and _shown(settings, shiny)
        and bool(getattr(pokemon, "gift_id", None)),
    }
    return {
        key: escape(str(value))
        for key, value in facts.items()
        if value not in (False, None, "")
    }


def _types(battler, settings):
    return battler.types if battler.wild and _shown(settings, "enemy_type") else ()


def _boosts(pokemon):
    """The stats that aren't at their usual level: (chip name, plain name, stage)."""
    engine = pokemon.to_engine_format()
    return [
        (chip, plain, engine[key]) for key, chip, plain in _BOOSTS if engine.get(key)
    ]


def _status(battler):
    """Its condition, as a key of ``status_names``, or "" while it is only battling."""
    if battler.hp <= 0:
        return "fainted"
    status = str(getattr(battler.pokemon, "battle_status", "") or "").lower()
    # A faint heals the player's Pokémon at once but leaves "fainted" set until
    # the next round.
    return "" if status == "fainted" or status not in status_names else status


def _status_shown(battler, settings):
    return _shown(settings, f"{'enemy' if battler.wild else 'player'}_status_badge")


# --- Styling on ---


def _ball():
    # Its dark outline shows on a light plate and disappears into a dark one.
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='13' height='13' shape-rendering='crispEdges'>"
        f"<path fill='{colors(False)['text-bright']}' d='M4 0h5v1h2v1h1v2h1v5h-1v2h-1v1h-2v1h-5v-1h-2v-1h-1v-2h-1v-5h1v-2h1v-1h2z'/>"
        f"<path fill='{colors(True)['type-fighting']}' d='M4 1h5v1h2v2h1v2h-3v-1h-1v-1h-3v1h-1v1h-3v-2h1v-2h2z'/>"
        f"<path fill='{colors(True)['text-bright']}' d='M5 5h3v1h1v1h-1v1h-3v-1h-1v-1h1zM1 7h3v1h1v1h3v-1h1v-1h3v2h-1v2h-2v1h-5v-1h-2v-2h-1z'/></svg>"
    )
    return (
        '<img id="owned-indicator-badge" alt="Captured" width="13" height="13" '
        f'src="data:image/svg+xml,{quote(svg)}">'
    )


def _bar(element_id, level, fill):
    return (
        f'<div id="{element_id}" class="bar" style="--level: {level}; --fill: var(--{fill})">'
        "<div></div></div>"
    )


def _hp_bar(element_id, hp, max_hp):
    percent = hp * 100 / max_hp
    fill = "hp" if percent > 50 else "hp-half" if percent > 25 else "danger"
    # A Pokémon that can still fight always shows some health.
    return _bar(element_id, f"max(5px, {int(percent)}%)" if hp else "0%", fill)


def _stats(battler, settings):
    """A line with the name and HP over the HP bar, in the order of the plain text."""
    my = "" if battler.wild else "my"
    facts = _facts(battler, settings)
    formats = {
        "id": '<span class="fact">#{}</span>',
        "name": "<b>{}</b>",
        "gender": '<span class="gender">{}</span>',
        "shiny": _STAR,
        "gen": '<span class="fact">Gen {}</span>',
        "level": "<span>Lv {}</span>",
    }
    looks = [look for look in ("shiny", "gift") if look in facts]
    if looks and "name" in facts:
        for look in looks:
            del facts[look]
        looks = " ".join(looks)
        formats["name"] = (
            f'<b class="{looks}"><span class="sr-only">{looks.title()} </span>'
            '<span class="foil">{}</span></b>'
        )
    parts = [formats[key].format(text) for key, text in facts.items()]
    if battler.owned and _shown(settings, "owned_indicator"):
        parts.insert(0, _ball())
    info = ""
    if parts:
        info = f'<div id="{my}name-display" class="name-line">{" ".join(parts)}</div>'
    if _shown(settings, "hp_text"):
        # Mirrored like everything else: both numbers are next to the middle.
        hp = f"{battler.hp}/{battler.max_hp}"
        hp = f"{hp} HP" if battler.wild else f"HP {hp}"
        info += f' <span id="{my}hp-display" class="value">{hp}</span>'
    html = f'<div class="info">{info}</div>' if info else ""
    if _shown(settings, "hp_bars"):
        html += _hp_bar(f"{my}life-bar", battler.hp, battler.max_hp)
    return f'<div class="stats">{html}</div>' if html else ""


def _condition(battler, settings):
    """Its condition, in a box or as text like the boosts beside it."""
    status = _status(battler)
    if not status or not _status_shown(battler, settings):
        return ""
    look = 'class="status"'
    if settings.get("gui.hud_status_style") != "minimal":
        light = " light" if status in _DARK_BOXES else ""
        look = f'class="status box{light}" style="--fill: var(--status-{status})"'
    my = "" if battler.wild else "my"
    return f'<span id="{my}pokestatus" {look}>{status_names[status]}</span> '


def _type_names(battler, settings):
    names = " ".join(
        f'<span style="--type: var(--word-{key})">{escape(name)}</span>'
        for key, name in _types(battler, settings)
    )
    return f'<span class="types">{names}</span> ' if names else ""


def _side(battler, settings):
    """One Pokémon's corner: its sprite, its types, IV+, status and boosts, its name and HP."""
    sprite_id, side_id, side = (
        ("PokeImage", "enemy-details", "wild")
        if battler.wild
        else ("MyPokeImage", "main-details", "player")
    )
    field = ""
    if battler.sprite:
        field += f'<div id="{sprite_id}" class="sprite">{battler.sprite}</div>'
    state = _type_names(battler, settings)
    if battler.stronger:
        state += '<span class="better-iv">IV+</span> '
    state += _condition(battler, settings)
    # The boosts belong to the name line: without it there are none.
    boosts = _boosts(battler.pokemon) if _facts(battler, settings) else ()
    for name, _, stage in boosts:
        way = "up" if stage > 0 else "down"
        state += (
            f'<span class="boost"><i class="{way}"></i>'
            f"{name} ×{_MULTIPLIERS[stage + 6]}</span> "
        )
    if state:
        field += f'<div class="state">{state}</div>'
    return (
        f'<div id="{side_id}" class="side {side}"><div class="field">{field}</div>'
        f"{_stats(battler, settings)}</div>"
    )


def _xp_strip(settings, xp, needed, capped):
    bar, values = _shown(settings, "xp_bar"), _shown(settings, "xp_values")
    if not (bar or values):
        return ""
    html = '<span id="xp_text" class="label">XP</span>'
    if bar:
        # Full at the level cap, and empty when nothing is known to be needed (#101).
        percent = min(100, max(0, int(xp * 100 / needed))) if needed else 0
        if capped:
            percent = 100
        html += _bar("xp-bar", f"{percent}%", "accent-blue")
    if values:
        text = "All Maxed!" if capped else f"{xp}/{needed}"
        html += f' <span id="xp-values" class="value">{text}</span>'
    top = int(settings.get("gui.xp_bar_location", 2)) == 1
    classes = " ".join(["xp"] + ["wide"] * bar + ["top"] * top)
    return f'<div id="xp-strip" class="{classes}">{html}</div>'


def styled_hud_html(enemy, main, settings, xp, needed, capped=False):
    layout = int(settings.get("gui.show_mainpkmn_in_reviewer"))
    height = int(settings.get("gui.review_hp_bar_thickness")) * 4
    sides = "".join(_side(battler, settings) for battler in (main, enemy) if battler)
    return (
        f'<div class="battle layout-{layout}" style="--bar: {height}px">{sides}</div>'
        + _xp_strip(settings, xp, needed, capped)
    )


# --- Styling off: plain text, the wild Pokémon first ---


def _plain_state(battler, settings):
    """The line under the wild Pokémon: that it fainted, and that you caught it before."""
    text = ""
    if battler.hp <= 0 and _status_shown(battler, settings):
        name = status_names["fainted"].upper()
        text = f'<span id="pokestatus" style="color: #000000;">— {name}</span>'
    if battler.owned and _shown(settings, "owned_indicator"):
        text += _CAPTURED.format("&nbsp;" if text else "")
    return (
        f'<div id="pokestatus-container" class="Ankimon">{text}</div>' if text else ""
    )


def _plain_side(battler, settings):
    pokemon, hp = battler.pokemon, battler.hp
    facts = _facts(battler, settings)
    facts.pop("gift", None)
    formats = {"id": "[#{}]", "shiny": "⭐", "gen": "(Gen {})", "level": "Lv {}"}
    parts = [formats.get(key, "{}").format(text) for key, text in facts.items()]
    types = "/".join(escape(name) for _, name in _types(battler, settings))
    extras = [text for text in (types, battler.stronger and "[IV+]") if text]
    # Dashes set these apart from what is beside them.
    line = " - ".join(filter(None, (" ".join(parts), *extras)))

    condition = captured = ""
    show_status = _status_shown(battler, settings)
    if show_status and hp > 0 and _status(battler):
        condition = f" | *{status_names[_status(battler)].upper()}"
    automatic = int(settings.get("battle.automatic_battle", 0) or 0) in (1, 2, 3)
    if (
        (condition or automatic)
        and battler.owned
        and _shown(settings, "owned_indicator")
    ):
        captured = (" - " if extras else " ") + _CAPTURED.format("")

    if line:
        line += captured
        if show_status:
            line += " "
            # As in the styled HUD, there are no boosts without a name line.
            for _, name, stage in _boosts(pokemon) if facts else ():
                line += f" | {name} x{_MULTIPLIERS[stage + 6]} | "
        line += condition
    elif battler.wild:
        line = captured + condition

    my = "" if battler.wild else "my"
    if line:
        line = f'<div id="{my}name-display" class="Ankimon">{line}</div>'
    if battler.wild and not automatic and not condition:
        line += _plain_state(battler, settings)
    if _shown(settings, "hp_text"):
        line += (
            f'<div id="{my}hp-display" class="Ankimon">HP: {hp}/{battler.max_hp}</div>'
        )
    if not battler.sprite:
        return line
    if battler.wild:
        return f'{line}<div id="PokeImage" class="Ankimon">{battler.sprite}</div>'
    return f'<div id="MyPokeImage" class="Ankimon">{battler.sprite}</div>{line}'


def plain_hud_html(enemy, main, settings, xp, needed, capped=False):
    html = ""
    if _shown(settings, "xp_values"):
        text = "All Maxed!" if capped else f"XP: {xp}/{needed}"
        html = f'<div id="xp-values" class="Ankimon">{text}</div>'
    return html + "".join(_plain_side(side, settings) for side in (enemy, main) if side)
