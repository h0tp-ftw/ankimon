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
import time

from aqt import gui_hooks, mw

from ..services import services

SETTING = "gui.leaderboard_deck_view"
MESSAGE = "ankimon_leaderboard:"
PLACE = "ankimon-leaderboard"
FRESH_SECONDS = 600
RETRY_SECONDS = 60
# The stats that Sync sends need a moment to arrive before the board is read.
SYNC_MS = 2000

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
ROWS = (5, 10, 20, 30, 50)
ROW_HEIGHT = 38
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
  --lb-even: rgba(245, 245, 245, .5); --lb-odd: rgba(255, 255, 255, .5);
  --lb-me: rgba(81, 245, 100, .6); --lb-friend: rgba(33, 118, 255, .6);
  --lb-1: rgba(255, 215, 0, .6); --lb-2: rgba(192, 192, 192, .6); --lb-3: rgba(191, 137, 112, .6);
  margin: 1.5em auto 0; color: var(--lb-text); font: 15px arial, sans-serif; text-align: center;
}}
.nightMode #{PLACE}, .night_mode #{PLACE} {{
  --lb-box: rgba(54, 54, 54, .8); --lb-menu: #646464; --lb-head: #303030; --lb-text: #fcfcfc;
  --lb-line: #252525; --lb-hover: rgba(37, 37, 37, .9);
  --lb-even: rgba(60, 60, 60, .5); --lb-odd: rgba(48, 48, 48, .5);
  --lb-me: rgba(10, 173, 29, .6); --lb-friend: rgba(0, 88, 230, .6);
  --lb-1: rgba(204, 172, 0, .6); --lb-2: rgba(153, 153, 153, .6); --lb-3: rgba(167, 104, 74, .6);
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
  width: fit-content; max-width: calc(100% - 12px); max-height: 85vh; margin: 6px auto 8px; overflow: auto; box-sizing: border-box;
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
#{PLACE} td button {{ width: 100%; margin: 0; padding: 0; border: 0; background: none; box-shadow: none; color: inherit; font: bold 15px arial, sans-serif; text-align: start; cursor: pointer; }}
#{PLACE} td img {{ width: 24px; height: 24px; object-fit: contain; image-rendering: pixelated; user-select: none; -webkit-user-drag: none; }}
#{PLACE} td img.face {{ width: 32px; height: 32px; }}
#{PLACE} .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #8c8c8c; opacity: .5; }}
#{PLACE} .dot.today {{ background: #22c55e; opacity: 1; }}
</style>"""

# Runs again after each drawing, as that replaces the board.
_SCRIPT = f"""<script>
function ankimonLeaderboard() {{
  const box = document.querySelector('#{PLACE} .scroll');
  if (!box) return;
  const body = box.querySelector('tbody'), total = +box.dataset.total;
  let waiting = false, stopped;
  const top = () => Math.round(box.scrollTop / {ROW_HEIGHT});
  const fill = () => {{
    const first = top(), last = Math.min(total, first + Math.ceil(box.clientHeight / {ROW_HEIGHT}));
    const from = +body.firstElementChild.dataset.from, to = +body.lastElementChild.dataset.to;
    if (waiting || (first >= Math.min(from + 10, from && total) && last <= (to < total ? to - 10 : to))) return;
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
  box.onscroll = () => {{
    fill();
    clearTimeout(stopped);
    stopped = setTimeout(() => {{ if (box.isConnected) pycmd('{MESSAGE}at:' + top()); }}, 150);
  }};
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


def _view():
    return {
        "ranking": _setting("leaderboard.home_board", tuple(BOARDS)),
        "sort": _setting("leaderboard.home_sort", tuple(COLUMNS)),
        "rows": _setting("leaderboard.home_rows", (10, *ROWS)),
    }


def _wanted():
    return services.settings is not None and services.settings.get(SETTING) is True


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


def _item(name):
    if services.settings.get("gui.show_sprites_across_ankimon") is False:
        return ""
    return _image(f"user_files/sprites/items/{name}.png")


def _select(name, label, choices, chosen):
    options = "".join(
        f'<option value="{value}"{" selected" if value == chosen else ""}>{text}</option>'
        for value, text in choices
    )
    change = html.escape(f"pycmd('{MESSAGE}{name}:' + this.value)")
    return f'<select aria-label="{label}" onchange="{change}">{options}</select>'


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
        color = str(place)
    style = f' style="--row: var(--lb-{color})"' if color else ""
    part = place / max(1, answer["total"])
    relic = next((name for most, name in RELICS if part <= most), RELICS[-1][1])
    today = (
        '<i class="dot today" title="Synced today"></i>'
        if _today(trainer["seen"])
        else '<i class="dot"></i>'
    )
    face = ""
    if services.settings.get("gui.show_sprites_across_ankimon") is not False:
        face = _image(
            f"addon_sprites/trainers/{trainer['sprite'] or 'none.png'}", ' class="face"'
        )
    wins = answer["wins"].get(trainer["username"], 0)
    medal = f" 🥇{f' {wins}' if wins > 1 else ''}" if wins else ""
    cells = "".join(
        f'<td><span>{_item(icon)}<span style="min-width: {widths[key]}ch">'
        f"{trainer[key]:,}</span></span></td>"
        for key, (_name, icon) in COLUMNS.items()
    )
    return (
        f'<tr class="row{" even" if number % 2 else ""}"{style}>'
        f'<td><span>{today}{_item(relic)}<span style="min-width: {widths["place"]}ch">'
        f"{place:,}</span></span></td>"
        f'<td><button type="button" onclick="{_send(f"trainer:{number}")}">{face}'
        f'<span class="name">{html.escape(trainer["name"])}{medal}</span></button></td>{cells}</tr>'
    )


def _first():
    """The first visible row, counted from 0."""
    trainers, rows, at = _state["answer"]["trainers"], _view()["rows"], _state["at"]
    if at is None:
        username = _username()
        mine = (
            n for n, trainer in enumerate(trainers) if trainer["username"] == username
        )
        at = next(mine, 0) - rows // 2
    return max(0, min(at, len(trainers) - rows))


def _rows(first):
    """The rows near this one, between gaps that stand for all others."""
    answer, username = _state["answer"], _username()
    trainers = answer["trainers"]
    friends = set(services.settings.get("leaderboard.friends") or [])
    # The same width for every part of the list, so that scrolling moves no column
    widths = {
        key: len(f"{max((trainer[key] for trainer in trainers), default=0):,}")
        for key in ("place", *COLUMNS)
    }
    start = max(0, min(first, len(trainers)) - SPARE)
    end = min(len(trainers), first + max(ROWS) + SPARE)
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


def _arrow(shape):
    return f'<svg width="16" height="16" viewBox="0 0 24 24">{shape}</svg>'


def _board():
    """The whole board as HTML, from the last answer."""
    view, answer = _view(), _state["answer"]
    note = f"<span>{_state['note']}</span>" if _state["note"] else ""
    top = (
        '<div class="bar">'
        + _select("board", "Ranking", BOARDS.items(), view["ranking"])
        + _select(
            "sort",
            "Sort by",
            [(key, name) for key, (name, _icon) in COLUMNS.items()],
            view["sort"],
        )
        + '<span class="box">'
        + " | ".join(
            (
                _button("open", "🏆 Board"),
                _button("sync", "🌐 Sync"),
                _button("settings", "⚙️ Conf"),
                _button("website", "📖 Website"),
            )
        )
        + f"{note}</span></div>"
    )
    if not answer:
        return top
    names = "".join(f"<th>{name}</th>" for name, _icon in COLUMNS.values())
    first, total = _first(), len(answer["trainers"])
    table = (
        f'<div class="scroll" tabindex="0" role="region" aria-label="Leaderboard" '
        f'data-total="{total}" data-at="{first}" '
        f'style="height: {(min(view["rows"], total) + 1) * ROW_HEIGHT + 2}px">'
        f"<table><thead><tr><th>Rank</th><th>Trainer</th>{names}</tr></thead>"
        f"<tbody>{_rows(first)}</tbody></table></div>"
    )
    bottom = ""
    if total > view["rows"]:
        circle = _arrow('<circle cx="12" cy="12" r="7"/>')
        bottom = (
            f'<span class="box">{_button("go:top", "top")}</span>'
            f'<span class="box">{_button("go:me", circle, "My place")}</span>'
        )
    bottom += _select("rows", "Rows", [(n, n) for n in ROWS], view["rows"])
    return f'{top}{table}<div class="bar">{bottom}</div>'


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

    from ..ankimon_leaderboard_web.leaderboard_data import home_board

    def is_old():
        return asked != (_state["session"], _state["request"])

    def show(answer):
        if is_old():
            return
        _state.update(answer=answer, note="", next=time.monotonic() + FRESH_SECONDS)
        _redraw()

    def failed(error):
        print(f"Ankimon: The leaderboard did not answer: {error}")
        if not is_old():
            _state["note"] = "Can't be reached right now"
            _redraw()

    QueryOp(
        parent=mw,
        op=lambda _col: home_board(view["ranking"], view["sort"], username),
        success=show,
    ).failure(failed).without_collection().run_in_background()


def settings_saved():
    """Draw the home screen again if the board on it no longer fits the settings."""
    if mw.state != "deckBrowser" or _state["drawn"] is None:
        return
    if _state["drawn"] != (_username() if _wanted() else False):
        mw.deckBrowser.refresh()


def deck_browser_will_render(_deck_browser, content):
    _state["drawn"] = False
    if not _wanted():
        return
    try:
        _state["drawn"] = _username()
        _refresh()
        content.stats = (
            f"{content.stats or ''}{_STYLE}<div id='{PLACE}'>{_board()}</div>{_SCRIPT}"
        )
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
        _state["at"] = 0 if value == "top" else None
        _redraw()
    elif name == "rows" and number in ROWS:
        services.settings.set("leaderboard.home_rows", number)
        _redraw()
    elif name in ("at", "show") and number >= 0 and _state["answer"]:
        _state["at"] = number
        return _rows(number) if name == "show" else None
    return None


def _act(name, value):
    from .. import menu_buttons

    number = int(value) if value.isascii() and value.isdigit() else -1
    if name in ("at", "show", "go", "rows"):
        return _scroll(name, value, number)
    open_shell = menu_buttons._open_shell
    if open_shell is None:
        return None  # Ankimon is still starting.
    answer = _state["answer"]
    if name == "board":
        _choose("leaderboard.home_board", value, BOARDS)
    elif name == "sort":
        _choose("leaderboard.home_sort", value, COLUMNS)
    elif name == "sync":
        _sync()
    elif name == "open":
        open_shell("leaderboard")
    elif name == "trainer" and answer and 0 <= number < len(answer["trainers"]):
        trainer = {**answer["trainers"][number]}
        trainer.pop("place")
        clicked = {"ranking": answer["ranking"], "trainer": trainer}
        open_shell("leaderboard", action=clicked)
    elif name == "settings":
        open_shell("settings").open_setting(SETTING)
    elif name == "website":
        from ..functions.url_functions import open_leaderboard_url

        open_leaderboard_url()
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
    )
    for hook, handler in handlers:
        hook.append(handler)
    setattr(services, _HANDLER_RECORD, handlers)
