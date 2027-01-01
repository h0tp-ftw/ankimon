"""The reviewer HUD's stylesheet.

It is the same for every battle: what changes (levels of the bars, status colors)
comes from custom properties in the markup of ``create_gui_functions``. The HUD
lives in a closed shadow root, so no selector can lean on Anki's page. Its theme
is the ``night_mode`` class on ``#ankimon-hud`` itself.
"""

from ..const import status_names
from ..pixel_theme import FONT_STACK, NOTCH, TYPES, colors, css_variables

_COLORS = (
    "bg-card",
    "text-bright",
    "text-main",
    "text-muted",
    "value",
    "accent-blue",
    "danger",
    "hp",
    "hp-half",
    "type-ink",
    "type-paper",
    "shiny",
    "shiny-glint",
    "gift",
    "gift-glint",
    "gift-gold",
    "gift-rim",
    "gift-glow",
    *(f"status-{status}" for status in status_names),
    *(f"word-{name}" for name in TYPES),
)


# The card's color around the foil, which can't have a text-shadow
_EDGES = "drop-shadow(0 0 1px var(--edge)) drop-shadow(0 0 2px var(--edge))"


def _two_lines(layout=""):
    """Rules for a narrow side: number, generation and HP under the name and level."""
    hud = f"#ankimon-hud {layout}"
    return f"""
    {hud}.name-line {{ display: contents; }}
    {hud}.info {{ justify-content: flex-start; column-gap: 5px; }}
    {hud}.info b {{ max-width: calc(100% - 105px); }}
    {hud}.info::before {{ content: ""; order: 1; flex-basis: 100%; }}
    {hud}.info :is(.fact, .value) {{ order: 2; margin: 0; }}
    {hud}.player .value {{ margin-left: auto; }}
    {hud}.wild .info {{ flex-direction: row; justify-content: flex-end; }}
    {hud}.wild .fact {{ order: 3; }}
    {hud}.wild .value {{ margin-right: auto; }}
"""


_STYLED = f"""
#ankimon-hud {{ {css_variables(False, _COLORS)} --gift-blur: 4px; }}
#ankimon-hud.night_mode {{ {css_variables(True, _COLORS)} --gift-blur: 5px; }}

/* The text stands on the card itself. Behind it and around it is the card's color
   (--card, from ankimon_hud_portal.js), so that only shows on a picture or over the
   card's own text. */
#ankimon-hud {{
    position: fixed;
    inset: 0;
    z-index: 9999;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    gap: 6px;
    padding: 4px 6px 6px;
    font: 500 14px/18px {FONT_STACK};
    -webkit-font-smoothing: antialiased;
    white-space: nowrap;
    color: var(--text-main);
    --edge: var(--card, var(--bg-card));
    text-shadow: 0 0 1px var(--edge), 0 0 2px var(--edge), 0 0 2px var(--edge),
                 0 0 3px var(--edge), 0 0 4px var(--edge);
    /* What `all: initial` doesn't reset: a right-to-left Anki would swap the two
       Pokémon, and a note type may use the same names. */
    direction: ltr;
    --fill: initial;
    --bar: initial;
    --card: initial;
}}

#ankimon-hud :is(.name-line > *, .value, .change, .types, .status, .boost, .label) {{
    background: var(--card);
    box-shadow: 0 0 0 3px var(--card);
}}

/* Bars. --level is how much is left. They are bright in both themes. */
#ankimon-hud .bar {{
    {css_variables(True, ("hp", "hp-half", "accent-blue"))}
    --step: 2px;
    position: relative;
    height: var(--bar, 6px);
    clip-path: {NOTCH};
    background: var(--card);
}}
#ankimon-hud .bar::before {{ content: ""; position: absolute; inset: 0; opacity: 0.25; background: var(--fill); }}
#ankimon-hud .bar div {{ position: relative; width: var(--level); height: 100%; background: var(--fill); }}
#ankimon-hud .wild .bar div {{ margin-left: auto; }}

/* Each Pokémon's line of text over its bar */
#ankimon-hud .stats {{ min-width: 0; }}
#ankimon-hud .info {{
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
}}
#ankimon-hud .info + .bar {{ margin-top: 4px; }}
#ankimon-hud .wild .info {{ flex-direction: row-reverse; }}
#ankimon-hud .name-line {{ display: flex; align-items: baseline; gap: 6px; max-width: 100%; }}
#ankimon-hud .name-line b {{ min-width: 0; overflow: clip; overflow-clip-margin: 8px; text-overflow: ellipsis; font-size: 16px; font-weight: 700; color: var(--text-bright); }}
#ankimon-hud .name-line :is(svg, img) {{ flex: none; align-self: center; color: var(--text-bright); }}
/* The name of a shiny Pokémon or a gift, in the foil of px-shiny and px-gift. The foil is
   on the text inside, because the name itself has the card's color behind it. */
#ankimon-hud .gift {{ --shiny: var(--gift); --shiny-glint: var(--gift-glint); }}
#ankimon-hud .name-line :is(.shiny, .gift) {{ color: var(--shiny); }}
#ankimon-hud .foil {{
    background: linear-gradient(105deg, var(--shiny) 0 44%, var(--shiny-glint) 0 50%, var(--shiny) 0 53%,
                                var(--shiny-glint) 0 55%, var(--shiny) 0) 48% 0 / 300% 100%;
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
    /* A text-shadow would lie over the foil. */
    text-shadow: none;
    filter: {_EDGES};
}}
#ankimon-hud .gift.shiny .foil {{
    background-image: linear-gradient(105deg, var(--gift) 0 11%, var(--gift-rim) 0 14%, var(--gift-gold) 0 36%, var(--gift-rim) 0 39%, var(--gift) 0 61%,
                                      var(--gift-rim) 0 64%, var(--gift-gold) 0 86%, var(--gift-rim) 0 89%, var(--gift) 0);
    background-position: 25% 0;
    background-size: 200% 100%;
}}
@media (prefers-reduced-motion: no-preference) {{
    /* The page's script turns off every other animation. */
    #ankimon-hud .foil {{ animation: ankimon-shiny-glint 5s steps(60) infinite !important; }}
    #ankimon-hud .gift .foil {{ animation: ankimon-shiny-glint 5s steps(60) infinite,
                                         ankimon-gift-pulse 2.4s steps(12) infinite alternate !important; }}
    #ankimon-hud .gift.shiny .foil {{ animation: ankimon-gift-flow 9s steps(150) infinite,
                                               ankimon-gift-glow 2.4s steps(12) infinite alternate !important; }}
}}
@keyframes ankimon-gift-pulse {{
    from {{ filter: brightness(1) drop-shadow(0 0 0 transparent) {_EDGES}; }}
    to {{ filter: brightness(1.25) drop-shadow(0 0 var(--gift-blur) var(--gift-glow)) {_EDGES}; }}
}}
@keyframes ankimon-gift-flow {{ from {{ background-position: 200% 0; }} to {{ background-position: 0 0; }} }}
@keyframes ankimon-gift-glow {{
    from {{ filter: drop-shadow(0 0 0 transparent) {_EDGES}; }}
    to {{ filter: drop-shadow(0 0 var(--gift-blur) var(--gift-glow)) {_EDGES}; }}
}}
@keyframes ankimon-shiny-glint {{
    0%, 55% {{ background-position: 100% 0; }}
    100% {{ background-position: 0 0; }}
}}
#ankimon-hud .sr-only {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }}
#ankimon-hud .gender {{ font-size: 15px; line-height: 14px; -webkit-text-stroke: 0.5px; color: var(--text-bright); }}
#ankimon-hud .value {{ font-weight: 700; font-variant-numeric: tabular-nums; color: var(--text-bright); }}
#ankimon-hud .player .value {{ margin-right: 4vw; }}
#ankimon-hud .wild .value {{ margin-left: 4vw; }}

/* The HP it just lost or gained, on the outer side of the number. It takes no space,
   so nothing moves when it comes and goes. */
#ankimon-hud .value {{ position: relative; }}
#ankimon-hud .change {{ position: absolute; top: 0; display: flex; gap: 6px; }}
#ankimon-hud .player .change {{ right: 100%; margin-right: 7px; }}
#ankimon-hud .wild .change {{ left: 100%; margin-left: 7px; }}
#ankimon-hud .change i {{ font-style: normal; color: var(--danger); }}
#ankimon-hud .change .up {{ color: var(--hp); }}

/* The wild one's types and IV+, a condition and the boosts, as one line of text beside
   the sprite. What stays for the whole battle comes first, so nothing moves it. Two long
   types wrap, or they would squeeze the sprite in a narrow window. */
#ankimon-hud .state {{ display: flex; flex: 1; flex-wrap: wrap-reverse; align-items: baseline; gap: 4px 10px; margin-bottom: 5px; }}
#ankimon-hud .types {{ display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0 7px; font-weight: 700; }}
#ankimon-hud .types span {{ color: var(--type); }}
#ankimon-hud .better-iv {{
    --step: 2px;
    margin: -1px 0;  /* As high as a line of text, so that the types stay where they are */
    padding: 1px 5px;
    font-size: 11px;
    font-weight: 700;
    line-height: 14px;
    letter-spacing: 0.03em;
    text-shadow: none;
    color: var(--type-paper);
    background: var(--hp);
    clip-path: {NOTCH};
}}
#ankimon-hud.night_mode .better-iv {{ color: var(--type-ink); }}
/* The condition in a box of its own color, with a darker line around it. The line and
   the color are two shapes, so that the line also goes around the stepped corners. */
#ankimon-hud .status.box {{
    --step: 2px;
    position: relative;
    z-index: 0;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
    line-height: 14px;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    text-shadow: none;
    color: var(--type-ink);
}}
#ankimon-hud .status.box.light {{ color: var(--type-paper); }}
#ankimon-hud .status.box::before, #ankimon-hud .status.box::after {{
    content: "";
    position: absolute;
    inset: 0;
    z-index: -1;
    clip-path: {NOTCH};
    background: linear-gradient(rgba(0, 0, 0, 0.2), rgba(0, 0, 0, 0.2)) var(--fill);
}}
#ankimon-hud .status.box::after {{ inset: 2px; background: var(--fill); }}
#ankimon-hud .boost i {{
    display: inline-block;
    width: 10px;
    height: 6px;
    margin-right: 4px;
    vertical-align: 1px;
    clip-path: polygon(40% 0, 60% 0, 60% 33.4%, 80% 33.4%, 80% 66.7%, 100% 66.7%,
                       100% 100%, 0 100%, 0 66.7%, 20% 66.7%, 20% 33.4%, 40% 33.4%);
    background: var(--hp);
}}
#ankimon-hud .boost i.down {{ transform: scaleY(-1); background: var(--danger); }}

/* Sprites */
#ankimon-hud .sprite {{ min-width: 0; }}
#ankimon-hud .sprite img {{ display: block; max-width: 100%; image-rendering: pixelated; }}
#ankimon-hud .force-flip {{ transform: scaleX(-1) !important; }}
@keyframes ankimon-shake-normal {{
    0%, 100% {{ transform: translateY(0); }}
    10%, 30%, 50%, 70%, 90% {{ transform: translateY(-2px); }}
    20%, 40%, 60%, 80% {{ transform: translateY(2px); }}
}}
@keyframes ankimon-shake-flipped {{
    0%, 100% {{ transform: scaleX(-1) translateY(0); }}
    10%, 30%, 50%, 70%, 90% {{ transform: scaleX(-1) translateY(-2px); }}
    20%, 40%, 60%, 80% {{ transform: scaleX(-1) translateY(2px); }}
}}

/* XP */
#ankimon-hud .xp {{ display: flex; align-items: center; align-self: center; gap: 8px; max-width: 100%; line-height: 14px; }}
#ankimon-hud .xp.wide {{ width: 100%; }}
/* Between Anki's star and flag, and above the card. */
#ankimon-hud .xp.top {{ order: -1; max-width: calc(100% - 76px); margin-bottom: auto; }}
#ankimon-hud .xp .bar {{ flex: 1; }}
#ankimon-hud .xp .label {{ font-size: 12px; font-weight: 700; color: var(--value); }}

/* Side by side, or the wild one alone: a sprite stands on the outer end of its bar,
   and its condition sits beside it. Only a sprite too wide for both shrinks. */
#ankimon-hud .battle {{ display: grid; grid-template-columns: 1fr 1fr; align-items: end; column-gap: 6px; }}
#ankimon-hud .side {{ min-width: 0; }}
#ankimon-hud .wild {{ grid-column: 2; }}
#ankimon-hud .field {{ display: flex; align-items: flex-end; }}
#ankimon-hud .wild :is(.field, .state) {{ flex-direction: row-reverse; }}
#ankimon-hud .player .sprite {{ margin-right: 10px; }}
#ankimon-hud .wild .sprite {{ margin-left: 10px; }}

#ankimon-hud .layout-0 .wild {{ grid-column: 1 / -1; justify-self: end; width: max(50%, min(340px, 100%)); }}

@media (max-width: 819px) {{{_two_lines()}}}
/* The two numbers would touch in the middle. */
@media (max-width: 819px) {{
    #ankimon-hud .layout-1 .player .value {{ margin-right: 8px; }}
    #ankimon-hud .layout-1 .wild .value {{ margin-left: 8px; }}
}}
@media (max-width: 959px) {{{_two_lines(".layout-2 ")}}}
@media (max-width: 479px) {{
    #ankimon-hud {{ font-size: 13px; line-height: 16px; }}
    #ankimon-hud .name-line b {{ font-size: 15px; }}
    #ankimon-hud .state {{ column-gap: 6px; }}
    /* Leaves more room for the sprite beside it. */
    #ankimon-hud .status.box {{ padding: 4px 6px; letter-spacing: 0; }}
}}

/* Battle view: the games' diagonal, with each bar beside its sprite. A window that
   is both narrow and low has no room for it and shows them side by side. */
@media (min-width: 720px), (min-height: 341px) {{
    #ankimon-hud .layout-2 .field {{ display: contents; }}
    #ankimon-hud .layout-2 .side {{ display: grid; align-items: end; }}
    #ankimon-hud .layout-2 .player {{ grid-template: "sprite ." 1fr "sprite state" "sprite stats" / fit-content(40%) minmax(0, 1fr); }}
    #ankimon-hud .layout-2 .wild {{ grid-template: ". sprite" 1fr "state sprite" "stats sprite" / minmax(0, 1fr) fit-content(40%); margin-bottom: 40px; }}
    #ankimon-hud .layout-2 .sprite {{ grid-area: sprite; }}
    #ankimon-hud .layout-2 .state {{ grid-area: state; }}
    #ankimon-hud .layout-2 .stats {{ grid-area: stats; }}
}}
/* Too narrow for two halves: the player's bar goes under the wild one. */
@media (max-width: 719px) and (min-height: 341px) {{
    #ankimon-hud .layout-2 {{
        grid-template:
            "mine . wild" 1fr
            "mine wild-state wild"
            "mine wild-stats wild"
            "mine my-state wild"
            "mine my-stats my-stats" / fit-content(30%) minmax(0, 1fr) fit-content(30%);
        column-gap: 0;
    }}
    #ankimon-hud .layout-2 .side {{ display: contents; }}
    #ankimon-hud .layout-2 .player .sprite {{ grid-area: mine; }}
    #ankimon-hud .layout-2 .player .state {{ grid-area: my-state; }}
    #ankimon-hud .layout-2 .player .stats {{ grid-area: my-stats; }}
    #ankimon-hud .layout-2 .wild .sprite {{ grid-area: wild; margin-bottom: 4px; }}
    #ankimon-hud .layout-2 .wild .state {{ grid-area: wild-state; }}
    #ankimon-hud .layout-2 .wild .stats {{ grid-area: wild-stats; margin-bottom: 6px; }}
}}
"""

# Plain text is black, which can't be read on Anki's dark card. The dark edge is for
# note types whose card stays white.
_PLAIN_DARK = f"""
#ankimon-hud.night_mode, #ankimon-hud.night_mode * {{
    color: {colors(True)["text-bright"]} !important;
    text-shadow: 0 0 1px #000, 0 0 2px #000, 0 0 3px #000;
}}
"""


def create_css_for_reviewer(styled, dark):
    if styled:
        return _STYLED
    return _PLAIN_DARK if dark else ""
