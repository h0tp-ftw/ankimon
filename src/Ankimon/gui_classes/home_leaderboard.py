"""The trainer leaderboard on Anki's home screen, under the decks.

``gui.leaderboard_deck_view`` turns it off. Anki draws the home screen again and again,
so the board comes from memory, and a new one is fetched in the background once the last
is ten minutes old. Names come from other players: they are escaped, and a click sends
the number of a row, never a name.

The board scrolls through every trainer. Only the rows near the visible ones are on the
page, between two gaps as high as the rest, and the page asks for others as it scrolls.
"""

import datetime
import html
import json
import re
import time

from aqt import gui_hooks, mw

from ..ankimon_leaderboard_web import leaderboard_data as data
from ..services import services

SETTING = "gui.leaderboard_deck_view"
MESSAGE = "ankimon_leaderboard:"
PLACE = "ankimon-leaderboard"
FRESH_SECONDS = 600
RETRY_SECONDS = 60
# The stats that Sync sends need a moment to arrive before the board is read.
SYNC_MS = 2000
# Leaving the reviewer again within this time sends nothing new.
REVIEWED_SECONDS = 60

BOARDS = {
    "all": "Global",
    "friends": "Friends",
    "week": "This week",
    "month": "This month",
}
# Sort key: the name, and the item beside each number
COLUMNS = {
    "score": ("Score", "nugget"),
    "level": ("Level", "rare-candy"),
    "amountPokemon": ("Caught", "poke-ball"),
    "shinies": ("Shinies", "shiny-stone"),
    "pokedexEntries": ("Pokédex", "scope-lens"),
}
ROWS = (5, 10, 20, 30, 50, 100)
STYLES = {"pictures": "Pictures", "plain": "Plain"}
# The checkboxes below the board: what each one changes, and its name
SWITCHES = {
    "open": ("leaderboard.home_open", "Leaderboard"),
    "auto": ("leaderboard.auto_sync", "Auto-sync"),
    "recent": ("leaderboard.recent", "Last 2 days"),
    "controls": ("leaderboard.home_controls", "Buttons"),
    "discord": ("leaderboard.show_discord", "Discord"),
}
ROW_HEIGHT = 38
# More rows than any screen has room for
VISIBLE = 60
# Rows on the page above and below the visible ones
SPARE = 40
# The part of all trainers that a relic is for, best first
RELICS = (
    (0.01, "relic-crown"),
    (0.1, "relic-gold"),
    (0.35, "relic-silver"),
    (1, "relic-copper"),
)

_STYLE = f"""<style>
#{PLACE} {{
  --lb-box: rgba(255, 255, 255, .8); --lb-menu: #fff; --lb-head: #f7f7f7; --lb-text: #020202;
  --lb-line: #e4e4e4; --lb-hover: rgba(228, 228, 228, .9);
  margin: 1.5em auto 0; color: var(--lb-text); font: 15px var(--lb-font, arial), sans-serif; text-align: center;
}}
.nightMode #{PLACE}, .night_mode #{PLACE} {{
  --lb-box: rgba(54, 54, 54, .8); --lb-menu: #646464; --lb-head: #303030; --lb-text: #fcfcfc;
  --lb-line: #252525; --lb-hover: rgba(37, 37, 37, .9);
}}
#{PLACE} .bar {{ display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 4px; margin: 4px 0; }}
#{PLACE} .box {{ display: inline-flex; align-items: center; gap: 6px; min-height: 24px; padding: 1px 6px; box-sizing: border-box; border-radius: 4px; background: var(--lb-box); box-shadow: 0 1px 2px rgba(20, 20, 20, .07); }}
#{PLACE} .bar button {{ all: unset; color: var(--lb-text); cursor: pointer; }}
#{PLACE} .bar button:hover {{ color: #60a5fa; }}
#{PLACE} .bar button:focus-visible, #{PLACE} td button:focus-visible, #{PLACE} select:focus-visible {{ outline: 2px solid #60a5fa; }}
#{PLACE} .bar svg {{ display: block; fill: currentColor; }}
#{PLACE} select {{
  height: 24px; margin: 0; padding: 0 22px 0 10px; border: 1px solid var(--lb-line); border-radius: 8px;
  color: var(--lb-text); font: inherit; cursor: pointer; appearance: none; -webkit-appearance: none;
  background: var(--lb-box) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='3'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E") no-repeat right 6px center / 12px;
}}
#{PLACE} select:hover {{ border-color: #93c5fd; }}
#{PLACE} option {{ background: var(--lb-menu); }}
#{PLACE} .scroll {{
  width: fit-content; max-width: calc(100% - 12px); max-height: calc(85vh / var(--lb-size, 1)); margin: 6px auto 8px; overflow: auto; box-sizing: border-box;
  border: 1px solid var(--lb-line); border-radius: 12px;
  background: var(--lb-box); box-shadow: 0 0 3px 1px rgba(20, 20, 20, .08), 0 2px 6px 1px rgba(20, 20, 20, .08);
}}
#{PLACE} .scroll:focus-visible {{ outline: 2px solid #60a5fa; }}
#{PLACE} table {{ margin: 0; padding: 0; border: 0; background: none; box-shadow: none; border-collapse: separate; border-spacing: 0; }}
#{PLACE} th, #{PLACE} td {{ height: {ROW_HEIGHT}px; padding: 0 5px; box-sizing: border-box; border: 0; text-align: start; white-space: nowrap; }}
#{PLACE} th {{ position: sticky; top: 0; z-index: 1; background: var(--lb-head); text-align: center; }}
#{PLACE} td {{ font-variant-numeric: tabular-nums; }}
#{PLACE} .gap td {{ height: inherit; padding: 0; }}
#{PLACE} tr.row {{ background: var(--row, var(--lb-odd)); }}
#{PLACE} tr.even {{ background: var(--row, var(--lb-even)); }}
#{PLACE} tr.row:hover {{ background: var(--lb-hover); }}
#{PLACE} .row > :first-child {{ border-radius: 30px 0 0 30px; }}
#{PLACE} .row > :last-child {{ border-radius: 0 30px 30px 0; }}
#{PLACE} .name {{ width: 140px; overflow: hidden; text-overflow: ellipsis; }}
#{PLACE} td > span, #{PLACE} td button {{ display: flex; align-items: center; gap: 4px; }}
#{PLACE} td button {{ width: 100%; margin: 0; padding: 0; border: 0; background: none; box-shadow: none; color: inherit; font: bold 15px var(--lb-font, arial), sans-serif; text-align: start; cursor: pointer; }}
#{PLACE} td img {{ width: 24px; height: 24px; object-fit: contain; image-rendering: pixelated; user-select: none; -webkit-user-drag: none; }}
#{PLACE} td img.face {{ width: 32px; height: 32px; }}
#{PLACE} .grade {{ min-width: 2ch; font-weight: bold; }}
#{PLACE} .switches {{ flex-wrap: wrap; justify-content: center; gap: 4px 14px; }}
#{PLACE} .blur .name {{ filter: blur(5px); }}
#{PLACE} label {{ display: inline-flex; align-items: center; gap: 4px; cursor: pointer; }}
#{PLACE} input {{ margin: 0; accent-color: #3b82f6; }}
#{PLACE} .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #8c8c8c; opacity: .5; }}
#{PLACE} .dot.today {{ background: #22c55e; opacity: 1; }}
</style>"""

# Runs again after each drawing, as that replaces the board.
_SCRIPT = f"""<script>
function ankimonLeaderboard() {{
  const box = document.querySelector('#{PLACE} .scroll');
  if (!box) return;
  const body = box.querySelector('tbody'), total = +box.dataset.total;
  const page = document.querySelector('#{PLACE} .page'), size = +box.dataset.rows;
  let waiting = false, stopped;
  const top = () => Math.round(box.scrollTop / {ROW_HEIGHT});
  const turned = () => {{ if (page) page.selectedIndex = top() + size >= total ? page.length - 1 : Math.floor(top() / size); }};
  box.turn = step => {{ box.scrollTop = (top() + step * size) * {ROW_HEIGHT}; }};
  box.open = number => {{ box.scrollTop = number * size * {ROW_HEIGHT}; }};
  const fill = () => {{
    if (!box.isConnected) return;
    const first = top(), last = Math.min(total, first + Math.ceil(box.clientHeight / {ROW_HEIGHT}));
    const from = +body.firstElementChild.dataset.from, to = +body.lastElementChild.dataset.to;
    if (waiting || (first >= Math.min(from + 10, from && total) && last <= (to < total ? to - 10 : to))) return;
    if (typeof pycmd !== 'function') {{  // The page is there before Anki listens to it.
      setTimeout(fill, 100);
      return;
    }}
    waiting = true;
    pycmd('{MESSAGE}show:' + first, rows => {{
      waiting = false;
      if (!rows || !box.isConnected) return;
      const click = body.contains(document.activeElement) && document.activeElement.getAttribute('onclick');
      const at = box.scrollTop;
      body.innerHTML = rows;
      box.scrollTop = at;
      if (click) [...body.querySelectorAll('button')].find(b => b.getAttribute('onclick') === click)?.focus({{ preventScroll: true }});
      if (top() !== first) fill();
    }});
  }};
  box.scrollTop = box.dataset.at * {ROW_HEIGHT};
  turned();
  box.onscroll = () => {{
    fill();
    turned();
    clearTimeout(stopped);
    stopped = setTimeout(() => {{ if (box.isConnected && typeof pycmd === 'function') pycmd('{MESSAGE}at:' + top()); }}, 150);
  }};
}}
function ankimonLeaderboardAge(button) {{
  const minutes = Math.floor((Date.now() / 1000 - button.dataset.read) / 60);
  const [count, unit] = minutes < 60 ? [minutes, 'minute'] : [Math.floor(minutes / 60), 'hour'];
  button.title = count ? `Updated ${{count}} ${{unit}}${{count === 1 ? '' : 's'}} ago` : 'Updated just now';
}}
ankimonLeaderboard();
</script>"""

_HANDLER_RECORD = "_home_leaderboard_hook_handlers"


def _empty(session):
    return {
        "answer": None,
        "note": "",
        "username": None,
        "at": None,  # The first visible row. None puts the player in the middle.
        "next": 0.0,
        "read": 0,  # When the answer came, in seconds since 1970
        "reviewed": 0.0,
        "request": 0,
        "session": session,
        "drawn": None,
    }


# Of the open profile. `session` tells an answer for the last one apart.
_state = _empty(0)


def forget():
    """Drop what belongs to the profile that closes."""
    global _state
    _state = _empty(_state["session"] + 1)


def _setting(key, choices):
    value = services.settings.get(key)
    return value if value in choices else choices[0]


def _on(key):
    """A switch that is on unless the player turned it off."""
    return services.settings.get(key) is not False


def _view():
    return {
        "style": _setting("leaderboard.home_style", tuple(STYLES)),
        "ranking": _setting("leaderboard.home_board", tuple(BOARDS)),
        "sort": _setting("leaderboard.home_sort", tuple(COLUMNS)),
        "rows": _setting("leaderboard.home_rows", (10, *ROWS)),
    }


def _wanted():
    return services.settings is not None and services.settings.get(SETTING) is True


def _shown():
    return _wanted() and _on("leaderboard.home_open")


def _pictures():
    return _on("gui.show_sprites_across_ankimon") and _view()["style"] != "plain"


def _trainers():
    """The trainers of the last answer that the player wants to see."""
    answer = _state["answer"]
    if services.settings.get("leaderboard.recent") is not True:
        return answer["trainers"]
    since, username = data.days_ago(2), _username()
    return [
        trainer
        for trainer in answer["trainers"]
        if (trainer["seen"] or "") > since or trainer["username"] == username
    ]


def _username():
    return str(services.settings.get("leaderboard.username", "") or "").strip()


# Drawing


def _send(message):
    return html.escape(f"pycmd('{MESSAGE}{message}')")


def _image(path, kind=""):
    package = mw.addonManager.addonFromModule(__name__)
    return (
        f'<img src="/_addons/{package}/{html.escape(path)}" alt=""{kind} '
        "onerror=\"this.style.visibility='hidden'\">"
    )


def _look():
    """The colors, the font and the size that the player chose, as CSS."""
    chosen = data.clean_colors(services.settings.get("leaderboard.colors"))
    css = ""
    for theme, usual in data.default_colors().items():
        rows = {**usual, **chosen.get(theme, {})}
        # Anki's background shines through.
        colors = "".join(
            f"--lb-{name}: {color}{'80' if name in ('odd', 'even') else '99'};"
            for name, color in rows.items()
        )
        where = f"#{PLACE}"
        if theme == "dark":
            where = f".nightMode {where}, .night_mode {where}"
        css += f"{where} {{{colors}}}"
    font = re.sub(r"[^\w .-]", "", str(services.settings.get("leaderboard.font") or ""))
    if font:
        css += f'#{PLACE} {{--lb-font: "{font}"}}'
    size = services.settings.get("leaderboard.size")
    if isinstance(size, (int, float)) and size != 1:
        size = min(2, max(0.8, size))
        css += f"#{PLACE} {{--lb-size: {size}; zoom: {size}}}"
    return f"<style>{css}</style>"


def _item(name):
    if not _pictures():
        return ""
    return _image(f"user_files/sprites/items/{name}.png")


def _select(name, label, choices, chosen):
    options = "".join(
        f'<option value="{value}"{" selected" if value == chosen else ""}>{text}</option>'
        for value, text in choices
    )
    change = html.escape(f"pycmd('{MESSAGE}{name}:' + this.value)")
    return f'<select aria-label="{label}" onchange="{change}">{options}</select>'


def _switch(name):
    key, text = SWITCHES[name]
    usually_on = name != "recent"
    on = _on(key) if usually_on else services.settings.get(key) is True
    change = html.escape(f"pycmd('{MESSAGE}switch:{name}:' + this.checked)")
    return (
        f'<label><input type="checkbox"{" checked" if on else ""} '
        f'onchange="{change}">{text}</label>'
    )


def _button(message, text, label=""):
    named = f' aria-label="{label}" title="{label}"' if label else ""
    return f'<button type="button"{named} onclick="{_send(message)}">{text}</button>'


def _today(seen):
    try:
        then = datetime.datetime.strptime(seen[:19], "%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return False
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    return now - then < datetime.timedelta(days=1)


def _row(number, trainer, answer, username, friends, widths):
    place = trainer["place"]
    color = ""
    if trainer["username"] == username:
        color = "me"
    elif answer["ranking"] != "friends" and trainer["username"] in friends:
        color = "friend"
    elif place <= 3:
        color = ("first", "second", "third")[place - 1]
    style = f' style="--row: var(--lb-{color})"' if color else ""
    part = place / max(1, answer["total"])
    relic = next((name for most, name in RELICS if part <= most), RELICS[-1][1])
    today = ""
    if _on("leaderboard.show_online"):
        today = (
            '<i class="dot today" title="Synced today"></i>'
            if _today(trainer["seen"])
            else '<i class="dot"></i>'
        )
    grade, share = data.grade(place, answer["total"])
    face = ""
    if _pictures() and _on("leaderboard.show_trainers"):
        face = _image(
            f"addon_sprites/trainers/{trainer['sprite'] or 'none.png'}", ' class="face"'
        )
    wins = answer["wins"].get(trainer["username"], 0)
    if not _on("leaderboard.show_medals"):
        wins = 0
    blur = (
        ' class="blur"'
        if color != "me" and services.settings.get("leaderboard.blur_names") is True
        else ""
    )
    medal = f" 🥇{f' {wins}' if wins > 1 else ''}" if wins else ""
    cells = "".join(
        f'<td><span>{_item(icon)}<span style="min-width: {widths[key]}ch">'
        f"{trainer[key]:,}</span></span></td>"
        for key, (_name, icon) in COLUMNS.items()
    )
    return (
        f'<tr class="row{" even" if number % 2 else ""}"{style}>'
        f'<td><span>{today}{_item(relic)}<span style="min-width: {widths["place"]}ch">'
        f'{place:,}</span><span class="grade" title="Top {share:.0%}">{grade}</span>'
        "</span></td>"
        f'<td{blur}><button type="button" onclick="{_send(f"trainer:{number}")}">{face}'
        f'<span class="name">{html.escape(trainer["name"])}{medal}</span></button></td>{cells}</tr>'
    )


def _first():
    """The first visible row, counted from 0."""
    trainers, rows, at = _trainers(), _view()["rows"], _state["at"]
    if at is None and not _on("leaderboard.start_at_me"):
        at = 0
    if at in (None, "me"):
        username = _username()
        mine = (
            n for n, trainer in enumerate(trainers) if trainer["username"] == username
        )
        at = next(mine, 0) - rows // 2
    return max(0, min(at, len(trainers) - rows))


def _rows(first):
    """The rows near this one, between gaps that stand for all others."""
    answer, username = _state["answer"], _username()
    trainers = _trainers()
    friends = set(services.settings.get("leaderboard.friends") or [])
    # The same width for every part of the list, so that scrolling moves no column
    widths = {
        key: len(f"{max((trainer[key] for trainer in trainers), default=0):,}")
        for key in ("place", *COLUMNS)
    }
    start = max(0, min(first, len(trainers)) - SPARE)
    end = min(len(trainers), first + VISIBLE + SPARE)
    shown = "".join(
        _row(number, trainers[number], answer, username, friends, widths)
        for number in range(start, end)
    )

    def gap(name, row, count):
        return (
            f'<tr class="gap" data-{name}="{row}" style="height: {count * ROW_HEIGHT}px">'
            f'<td colspan="{len(COLUMNS) + 2}"></td></tr>'
        )

    return f"{gap('from', start, start)}{shown}{gap('to', end, len(trainers) - end)}"


ARROWS = (
    '<path d="M16 4v16L6 12z"/>',
    '<path d="M8 4v16l10-8z"/>',
)


def _arrow(shape):
    return f'<svg width="16" height="16" viewBox="0 0 24 24">{shape}</svg>'


def _board():
    """The whole board as HTML, from the last answer."""
    if not _on("leaderboard.home_open"):
        return f'<div class="bar"><span class="box">{_switch("open")}</span></div>'
    view, answer = _view(), _state["answer"]
    note = f"<span>{_state['note']}</span>" if _state["note"] else ""
    age = f'data-read="{_state["read"]}" onpointerenter="ankimonLeaderboardAge(this)"'
    sync = _button("sync", "🌐 Sync").replace("<button", f"<button {age}", 1)
    find = ""
    if view["ranking"] == "friends":
        find = f'<span class="box">{_button("find", "🔍 Find a trainer")}</span>'
    left = answer and answer["left"]
    if left is not None and view["ranking"] in ("week", "month"):
        find = f'<span class="box">{left} {"day" if left == 1 else "days"} left</span>'
    top = (
        '<div class="bar">'
        + _select("board", "Ranking", BOARDS.items(), view["ranking"])
        + _select(
            "sort",
            "Sort by",
            [(key, name) for key, (name, _icon) in COLUMNS.items()],
            view["sort"],
        )
        + _select("style", "Style", STYLES.items(), view["style"])
        + find
        + '<span class="box">'
        + " | ".join(
            (
                _button("open", "🏆 Board"),
                sync,
                _button("settings", "⚙️ Conf"),
                _button("website", "📖 Website"),
            )
        )
        + f"{note}</span></div>"
    )
    if not _on("leaderboard.home_controls"):
        top = f'<div class="bar"><span class="box">{note}</span></div>' if note else ""
    extras = ""
    if _on("leaderboard.show_discord"):
        active = (
            f"{answer['active']:,} active trainers"
            if answer and answer["active"]
            else ""
        )
        extras = (
            '<div class="bar"><span class="box">'
            + " | ".join(filter(None, (active, _button("discord", "💬 Discord"))))
            + "</span></div>"
        )
    switches = "".join(_switch(name) for name in SWITCHES)
    below = (
        f'<div class="bar"><span class="box switches">{switches}</span></div>{extras}'
    )
    if not answer:
        return top + below
    names = "".join(f"<th>{name}</th>" for name, _icon in COLUMNS.values())
    first, total, size = _first(), len(_trainers()), view["rows"]
    table = (
        f'<div class="scroll" tabindex="0" role="region" aria-label="Leaderboard" '
        f'data-total="{total}" data-at="{first}" data-rows="{size}" '
        f'style="height: {(min(size, total) + 1) * ROW_HEIGHT + 2}px">'
        f"<table><thead><tr><th>Rank</th><th>Trainer</th>{names}</tr></thead>"
        f"<tbody>{_rows(first)}</tbody></table></div>"
    )
    if not total:
        table = '<div class="bar"><span class="box">No trainers here yet</span></div>'
    bottom = ""
    if total > size:
        turn = "document.querySelector('#" + PLACE + " .scroll')"
        pages = "".join(
            f"<option>{page + 1:,}</option>" for page in range(-(-total // size))
        )

        def arrow(step, label, path):
            return (
                f'<button type="button" aria-label="{label}" title="{label}" '
                f'onclick="{turn}.turn({step})">{_arrow(path)}</button>'
            )

        circle = _arrow('<circle cx="12" cy="12" r="7"/>')
        bottom = (
            f'<span class="box">{_button("go:top", "top")}</span>'
            f'<span class="box">{_button("go:me", circle, "My place")}</span>'
            f'<span class="box">{arrow(-1, "Back", ARROWS[0])}</span>'
            f'<select class="page" aria-label="Page" '
            f'onchange="{turn}.open(this.selectedIndex)">{pages}</select>'
            f'<span class="box">{arrow(1, "Next", ARROWS[1])}</span>'
        )
    bottom += _select("rows", "Rows", [(n, n) for n in ROWS], size)
    bottom = f'<div class="bar">{bottom}</div>'
    if not _on("leaderboard.home_controls"):
        bottom = ""
    return f"{top}{table}{bottom}{below}"


def _redraw():
    if _wanted() and mw.state == "deckBrowser":
        mw.deckBrowser.web.eval(
            f"(place => {{ if (place) {{ place.innerHTML = {json.dumps(_board())}; "
            "ankimonLeaderboard(); } })"
            f"(document.getElementById('{PLACE}'))"
        )


# Reading


def _refresh(force=False):
    username = _username()
    if _state["username"] != username:
        _state.update(answer=None, at=None, username=username)
        force = True
    if not force and time.monotonic() < _state["next"]:
        return
    _state["next"] = time.monotonic() + RETRY_SECONDS
    _state["request"] += 1
    _state["note"] = "Loading…"
    asked = (_state["session"], _state["request"])
    view = _view()

    from aqt.operations import QueryOp

    def is_old():
        return asked != (_state["session"], _state["request"])

    def show(answer):
        if is_old():
            return
        _state.update(
            answer=answer,
            note="",
            next=time.monotonic() + FRESH_SECONDS,
            read=int(time.time()),
        )
        _redraw()

    def failed(error):
        print(f"Ankimon: The leaderboard did not answer: {error}")
        if not is_old():
            _state["note"] = "Can't be reached right now"
            _redraw()

    QueryOp(
        parent=mw,
        op=lambda _col: data.home_board(view["ranking"], view["sort"], username),
        success=show,
    ).failure(failed).without_collection().run_in_background()


def settings_saved():
    """Draw the home screen again if the board on it no longer fits the settings."""
    if mw.state != "deckBrowser" or _state["drawn"] is None:
        return
    if _state["drawn"] != _settings_drawn():
        mw.deckBrowser.refresh()


def _settings_drawn():
    """Everything that the board on the home screen was drawn with."""
    if not _wanted():
        return False
    return json.dumps([services.settings.get(key) for key in _DRAWN_WITH])


_DRAWN_WITH = (
    "gui.show_sprites_across_ankimon",
    *(key for key, _name in SWITCHES.values()),
    *(
        f"leaderboard.{name}"
        for name in (
            *("username", "friends", "home_style", "start_at_me", "show_trainers"),
            *("show_medals", "show_online", "blur_names", "size", "font", "colors"),
        )
    ),
)


def deck_browser_will_render(_deck_browser, content):
    _state["drawn"] = False
    if not _wanted():
        return
    try:
        _state["drawn"] = _settings_drawn()
        if _shown():
            _refresh()
        content.stats = f"{content.stats or ''}{_STYLE}{_look()}<div id='{PLACE}'>{_board()}</div>{_SCRIPT}"
    except Exception as error:
        print(f"Ankimon: Could not show the leaderboard under the decks: {error}")


# Clicks


def _choose(key, value, choices):
    if value in choices:
        services.settings.set(key, value)
        _state["at"] = None
        _show_new()


def _show_new():
    _refresh(force=True)
    _redraw()


def after_reviews():
    """Send the player's stats and read the new board once the reviews are over."""
    now, session = time.monotonic(), _state["session"]
    if (
        services.settings is None
        or not _on("leaderboard.auto_sync")
        or now < _state["reviewed"]
    ):
        return
    _state["reviewed"] = now + REVIEWED_SECONDS

    def sync():
        # Anki can leave the reviewer because the profile closes.
        if session == _state["session"] and mw.col is not None:
            if _shown():
                _sync()
            elif services.trainer_card is not None:
                services.trainer_card.sync_leaderboard(force=True)

    mw.progress.single_shot(0, sync, False)


def sync_now():
    """Sync from the menu. The board on the home screen shows what comes back."""
    _sync()


def toggle_home():
    """Show the board on the home screen, or take it away."""
    settings = services.settings
    show = not _shown()
    settings.set(SETTING, show or settings.get(SETTING) is True)
    settings.set("leaderboard.home_open", show)
    if mw.state == "deckBrowser":
        mw.deckBrowser.refresh()


def _sync():
    card, session = services.trainer_card, _state["session"]
    if card is None or not card.sync_leaderboard(force=True):
        _show_new()
        return
    _state["note"] = "Loading…"
    _redraw()

    def read():
        if session == _state["session"]:
            _show_new()

    mw.progress.single_shot(SYNC_MS, read, False)


def _scroll(name, value, number):
    """What needs no new answer from the server. Returns the rows that are asked for."""
    if name == "go" and value in ("top", "me"):
        _state["at"] = 0 if value == "top" else "me"
        _redraw()
    elif name == "rows" and number in ROWS:
        services.settings.set("leaderboard.home_rows", number)
        _redraw()
    elif name in ("at", "show") and number >= 0 and _state["answer"]:
        _state["at"] = number
        return _rows(number) if name == "show" else None
    elif name == "style" and value in STYLES:
        services.settings.set("leaderboard.home_style", value)
        _redraw()
    elif name == "switch" and value.partition(":")[0] in SWITCHES:
        value, _, on = value.partition(":")
        on = on == "true"
        services.settings.set(SWITCHES[value][0], on)
        if value == "recent":
            _state["at"] = None
        if value == "open" and on:
            _refresh()
        _redraw()
    return None


def _act(name, value):
    from .. import menu_buttons

    number = int(value) if value.isascii() and value.isdigit() else -1
    if name in ("at", "show", "go", "rows", "style", "switch"):
        return _scroll(name, value, number)
    open_shell = menu_buttons._open_shell
    if open_shell is None:
        return None  # Ankimon is still starting.
    trainers = _trainers() if _state["answer"] else []
    if name == "board":
        _choose("leaderboard.home_board", value, BOARDS)
    elif name == "sort":
        _choose("leaderboard.home_sort", value, COLUMNS)
    elif name == "sync":
        _sync()
    elif name == "open":
        open_shell("leaderboard")
    elif name == "find":
        open_shell("leaderboard", action={"find": True})
    elif name == "trainer" and 0 <= number < len(trainers):
        trainer = {**trainers[number]}
        trainer.pop("place")
        clicked = {"ranking": _state["answer"]["ranking"], "trainer": trainer}
        open_shell("leaderboard", action=clicked)
    elif name == "settings":
        open_shell("settings").open_setting(SETTING)
    elif name == "website":
        from ..functions.url_functions import open_leaderboard_url

        open_leaderboard_url()
    elif name == "discord":
        from ..functions.url_functions import join_discord_url

        join_discord_url()
    return None


def on_js_message(handled, message, _context):
    if not message.startswith(MESSAGE):
        return handled
    name, _, value = message[len(MESSAGE) :].partition(":")
    return (True, _act(name, value))


def register_home_leaderboard():
    """Add the hooks once, also after a reload. The setting is read at each drawing."""
    for hook, handler in getattr(services, _HANDLER_RECORD, ()):
        hook.remove(handler)
    handlers = (
        (gui_hooks.deck_browser_will_render_content, deck_browser_will_render),
        (gui_hooks.webview_did_receive_js_message, on_js_message),
        (gui_hooks.reviewer_will_end, after_reviews),
    )
    for hook, handler in handlers:
        hook.append(handler)
    setattr(services, _HANDLER_RECORD, handlers)
