"""How the web shell keeps an open Pokémon PC up to date."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_web_bag_trade_evolutions import shop_obj  # noqa: F401 - a fixture


@pytest.fixture
def shell(shop_obj):  # noqa: F811
    """The parts of the shell that fill the PC page, without a window."""
    screen = shop_obj.AnkimonItemsWeb
    scripts = []
    page = SimpleNamespace(runJavaScript=scripts.append)
    shell = SimpleNamespace(
        current_screen="pc",
        ready_screens={"pc"},
        pending_pc_pokemon=None,
        pending_pc_tab=None,
        pc_data=MagicMock(),
        webview_pc=SimpleNamespace(page=lambda: page),
        _invalidate_pokemon_cache=lambda: None,
        scripts=scripts,
    )
    shell.push_screen_data = lambda: screen.push_screen_data(shell)
    shell.refresh = lambda: screen._push_pc_live(shell)
    return shell


def _visits(scripts):
    """What each visit of the page asks for. None for a refresh of what is shown."""
    found = []
    for script in scripts:
        call = script.split(") window.", 1)[1].rstrip(";")
        name, _, argument = call.partition("(")
        assert name == ("initializePc" if argument != ")" else "liveRefreshPc")
        found.append(json.loads(argument[:-1]) if argument != ")" else None)
    return found


def test_an_evolution_opens_the_new_pokemon_once(shell):
    shell.refresh()  # A catch
    shell.pending_pc_pokemon = "riolu"
    shell.refresh()
    shell.refresh()
    # One call for the evolution: a refresh beside it would open the old box again.
    visit = {"show": "riolu", "tab": None}
    assert _visits(shell.scripts) == [None, visit, None]


def test_every_visit_reads_the_save_again(shell):
    """Settings, another save and a trade can have changed everything on the page."""
    shell.push_screen_data()
    shell.pc_data.forget.assert_called_once_with()
    assert _visits(shell.scripts) == [{"show": None, "tab": None}]


def test_a_bottle_cap_in_the_bag_opens_the_stats_tab_once(shell):
    shell.pending_pc_tab = "stats"
    shell.push_screen_data()
    shell.push_screen_data()
    visits = [visit["tab"] for visit in _visits(shell.scripts)]
    assert visits == ["stats", None]
