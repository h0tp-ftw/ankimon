"""Anki's theme has to reach the HUD, and has to reach it when it *changes*.

The HUD is rendered inside a closed shadow root whose host is appended to
``<html>`` (``web/ankimon_hud_portal.js``), so none of Anki's theme signals can
reach it on their own. Anki announces a theme flip by evaluating a snippet that
toggles classes on ``<html>``/``<body>`` (``aqt.webview.AnkiWebView
.on_theme_did_change``) and never reloads the page — that snippet cannot cross
the shadow boundary, and ``<body>`` is not even an ancestor of the host.

So two things have to hold, and neither is visible from the stylesheet alone:
the emitted markup must carry the resolved theme as a class on ``#ankimon-hud``
itself, and ``Reviewer_Manager`` must subscribe to ``theme_did_change`` and
repaint. Without the subscription the HUD keeps the old palette until the next
answered card happens to repaint it — and for anyone running Anki's
"Automatic", that is a regression against the ``@media (prefers-color-scheme:
dark)`` rule this replaced, which repainted live.
"""

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_src = Path(__file__).parent.parent / "src"
_orig_modules = {}


# Module (un)loading — snapshot/restore so this file cannot leak its mocks into
# the rest of the suite (same guard as test_reviewer_ownership_cache.py).
def setup_module():
    global _orig_modules
    _orig_modules = sys.modules.copy()


def teardown_module():
    for k in [k for k in sys.modules if k not in _orig_modules]:
        del sys.modules[k]
    sys.modules.update(_orig_modules)


class FakeHooks:
    """gui_hooks stub whose hooks are plain lists, so an unmatched remove()
    fails loudly instead of being absorbed by a MagicMock."""

    def __init__(self):
        self.reviewer_will_end = []
        self.reviewer_did_answer_card = []
        self.theme_did_change = []


class FakeCursor:
    def fetchone(self):
        return None


class FakeDB:
    def execute(self, sql, params=()):
        return FakeCursor()


class FakeSettings:
    def __init__(self):
        self.values = {
            "gui.show_mainpkmn_in_reviewer": 0,
            "gui.reviewer_image_gif": False,
            "gui.hud_player_sprite": True,
            "gui.hud_enemy_sprite": True,
            "gui.hud_xp_bar": True,
            "gui.hud_hp_bars": True,
            "gui.hud_hp_text": True,
            "gui.hud_pokemon_id": True,
            "gui.hud_pokemon_gen": True,
            "gui.hud_pokemon_lvl": True,
            "gui.hud_pokemon_name": True,
            "gui.hud_player_status_badge": True,
            "gui.hud_enemy_status_badge": True,
            "gui.hud_status_style": "box",
            "gui.hud_owned_indicator": True,
            "gui.hud_enemy_shiny_indicator": True,
            "gui.hud_player_shiny_indicator": True,
            "gui.reviewer_text_message_box": False,
            "gui.review_hp_bar_thickness": 1,
            "gui.hud_hidden_on_startup": False,
            "misc.language": 9,
            "misc.remove_level_cap": False,
        }

    def get(self, key, default=None):
        from Ankimon.pyobj.settings import DEFAULT_CONFIG

        if key in self.values:
            return self.values[key]
        return DEFAULT_CONFIG.get(key, default)

    def compute_special_variable(self, name):
        return 0


class FakePokemon:
    def __init__(self, pid=25):
        self.id = pid
        self.hp = 10
        self.max_hp = 20
        self.battle_status = ""
        self.shiny = False
        self.level = 5
        self.xp = 0
        self.display_name = "Pikachu"
        self.pokedex_id = pid
        self.generation = 1
        self.growth_rate = "medium"

    def get_sprite_path(self, side, image_format):
        return "/tmp/sprite." + image_format

    def to_engine_format(self):
        return {}


def _load_reviewer_obj(hooks, fake_services):
    for name in [
        "aqt",
        "aqt.qt",
        "aqt.utils",
        "aqt.reviewer",
        "aqt.gui_hooks",
        "anki",
        "anki.hooks",
    ]:
        sys.modules[name] = MagicMock()
    sys.modules["aqt"].gui_hooks = hooks

    services_mod = types.ModuleType("Ankimon.services")
    services_mod.services = fake_services
    sys.modules["Ankimon.services"] = services_mod
    events_mod = types.ModuleType("Ankimon.events")
    events_mod.events = MagicMock()
    sys.modules["Ankimon.events"] = events_mod

    for sub in ["Ankimon.functions.pokemon_functions", "Ankimon.resources"]:
        sys.modules[sub] = MagicMock()
    # The HUD's markup and styles don't need Anki, so load the real ones.
    for real in [
        "Ankimon.const",
        "Ankimon.functions.create_css_for_reviewer",
        "Ankimon.functions.create_gui_functions",
    ]:
        sys.modules.pop(real, None)

    spec = importlib.util.spec_from_file_location(
        "Ankimon.pyobj.reviewer_obj", _src / "Ankimon" / "pyobj" / "reviewer_obj.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["Ankimon.pyobj.reviewer_obj"] = mod
    spec.loader.exec_module(mod)

    mod.find_experience_for_level = lambda *a, **k: 100
    return mod


def _manager(night_mode=False):
    hooks = FakeHooks()
    fake_services = types.SimpleNamespace(db=FakeDB(), settings=None, reviewer=None)
    mod = _load_reviewer_obj(hooks, fake_services)
    mod._anki_night_mode = lambda: night_mode
    mgr = mod.Reviewer_Manager(
        FakeSettings(), FakePokemon(1), FakePokemon(25), MagicMock()
    )
    return mod, mgr, hooks, fake_services


def _painted_markup(reviewer):
    """Everything the manager pushed into the webview this far."""
    return "".join(str(call.args[0]) for call in reviewer.web.eval.call_args_list)


def test_theme_did_change_repaints_the_hud():
    _, mgr, hooks, _ = _manager()
    assert mgr.refresh_hud in hooks.theme_did_change, (
        "Reviewer_Manager does not subscribe to theme_did_change, so flipping "
        "Anki's theme leaves the already-rendered HUD on the old palette — "
        "Anki's own class toggle cannot reach into the closed shadow root"
    )


def test_a_rebuilt_manager_does_not_double_subscribe():
    """Reload safety: the registry-anchored handler records must unregister the
    previous instance's theme handler, or an add-on reload repaints N times."""
    mod, _, hooks, fake_services = _manager()
    second = mod.Reviewer_Manager(
        FakeSettings(), FakePokemon(1), FakePokemon(25), MagicMock()
    )
    assert hooks.theme_did_change == [second.refresh_hud], (
        "a rebuilt Reviewer_Manager left the old instance subscribed to "
        "theme_did_change"
    )


def test_dark_mode_reaches_the_hud_as_a_class_on_the_hud_itself():
    _, mgr, _, _ = _manager(night_mode=True)
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    assert '<div id=\\"ankimon-hud\\" class=\\"night_mode\\">' in _painted_markup(
        reviewer
    ), "Anki's dark theme did not reach the emitted HUD markup"


def test_light_mode_emits_no_theme_class():
    _, mgr, _, _ = _manager(night_mode=False)
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    painted = _painted_markup(reviewer)
    # The stylesheet always ships BOTH palettes — the dark one is inert until
    # the class appears — so this asserts on the markup, not on the CSS.
    assert '<div id=\\"ankimon-hud\\">' in painted, (
        "the HUD did not emit its container in light mode"
    )
    assert 'class=\\"night_mode\\"' not in painted, (
        "the HUD claimed Anki's dark theme while Anki was in light mode"
    )


def test_flipping_the_theme_repaints_rather_than_being_cached_away():
    """The repaint cache short-circuits when nothing else about the encounter
    changed. A theme flip changes nothing *but* the theme, so the theme has to
    be part of the cache key or the repaint that theme_did_change triggers is
    silently dropped."""
    mod, mgr, _, _ = _manager(night_mode=False)
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    light_calls = len(reviewer.web.eval.call_args_list)

    mod._anki_night_mode = lambda: True
    mgr.update_life_bar(reviewer, 0, 0)

    assert len(reviewer.web.eval.call_args_list) > light_calls, (
        "the second repaint was skipped: the theme is missing from the HUD "
        "repaint cache key, so a theme flip alone never reaches the webview"
    )
    assert 'class=\\"night_mode\\"' in _painted_markup(reviewer), (
        "the repaint after the theme flip still carried the light palette"
    )


def test_hud_escapes_pokemon_display_data_but_preserves_generated_markup():
    """Imported nicknames/data are text, not markup, in the reviewer HUD."""
    _, mgr, _, _ = _manager()
    mgr.settings.values["gui.show_mainpkmn_in_reviewer"] = 1

    enemy_payload = "<img src=x onerror=pycmd(1)>&"
    main_payload = "<svg/onload=pycmd(2)>"
    mgr.enemy_pokemon.display_name = enemy_payload
    mgr.main_pokemon.display_name = main_payload
    # The parts around the name are deliberate markup and must survive.
    mgr.enemy_pokemon.battle_status = "psn"
    mgr.enemy_pokemon.to_engine_format = lambda: {"attack_boost": 2}

    for styled in (True, False):
        mgr.settings.values["gui.hud_styling"] = styled
        reviewer = MagicMock()
        mgr.update_life_bar(reviewer, 0, 0)
        html = _last_hud_html(reviewer)

        assert enemy_payload not in html
        assert main_payload not in html
        assert "&lt;img src=x onerror=pycmd(1)&gt;&amp;" in html
        assert "&lt;svg/onload=pycmd(2)&gt;" in html
        if styled:
            assert ">Poisoned</span>" in html
            assert "--fill: var(--status-psn)" in html
            assert '<i class="up"></i>Atk ×2</span>' in html
        else:
            assert " | atk x2 |  | *POISONED</div>" in html


# ---------------------------------------------------------------------------
# Gender symbol (gui.hud_pokemon_gender, #1113)
# ---------------------------------------------------------------------------

import json  # noqa: E402
import re  # noqa: E402



def _last_hud_html(reviewer):
    """The HUD markup of the most recent repaint, decoded from the portal call.

    The markup reaches the webview as a ``json.dumps`` literal, so non-ASCII
    glyphs like ♂/♀ only appear as ``\\u2642``/``\\u2640`` in the raw eval
    string. Decode the first argument instead of matching on escapes."""
    for call in reversed(reviewer.web.eval.call_args_list):
        js = str(call.args[0])
        start = js.find("})(")
        if start == -1:
            continue
        try:
            html, _ = json.JSONDecoder().raw_decode(js, start + len("})("))
        except json.JSONDecodeError:
            # Every repaint is preceded by a shortcut-key listener — an IIFE
            # closed by ``})();`` with no payload. When the cache skips the
            # repaint, that listener is the only call left behind.
            continue
        return html
    raise AssertionError("no HUD repaint reached the webview")


def _name_line(html, element_id):
    """The text of a name line, as the player reads it."""
    match = re.search(
        rf'<div id="{element_id}" class="name-line">(.*?</span>)</div>', html
    )
    assert match, f"#{element_id} missing from the HUD markup"
    return " ".join(re.sub(r"<[^>]*>", "", match.group(1)).split())


def _gender_manager(enemy_gender, main_gender="M"):
    _, mgr, _, _ = _manager()
    mgr.settings.values["gui.show_mainpkmn_in_reviewer"] = 1
    mgr.enemy_pokemon.display_name = "Snorunt"
    mgr.main_pokemon.display_name = "Bulbasaur"
    if enemy_gender is not None:
        mgr.enemy_pokemon.gender = enemy_gender
    if main_gender is not None:
        mgr.main_pokemon.gender = main_gender
    return mgr


def test_gender_symbol_follows_each_pokemon_name():
    mgr = _gender_manager("F", "M")
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    html = _last_hud_html(reviewer)

    assert _name_line(html, "name-display") == "#25 Snorunt ♀ Gen 1 Lv 5"
    assert _name_line(html, "myname-display") == "#1 Bulbasaur ♂ Gen 1 Lv 5"


def _shiny_html(**settings):
    mgr = _gender_manager("F")
    mgr.enemy_pokemon.display_name = "<b>Snorunt</b>"
    mgr.main_pokemon.shiny = mgr.enemy_pokemon.shiny = True
    mgr.settings.values.update({f"gui.hud_{k}": v for k, v in settings.items()})
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    return _last_hud_html(reviewer)


def test_a_shiny_name_is_gold_without_a_star():
    html = _shiny_html()
    assert html.count('<b class="shiny">') == 2
    assert '<span class="foil">&lt;b&gt;Snorunt&lt;/b&gt;</span>' in html
    assert "<svg" not in html and "⭐" not in html
    # The word is only there for screen readers.
    assert html.count('<span class="sr-only">Shiny </span>') == 2


@pytest.mark.parametrize("shiny", [False, True])
def test_the_name_of_a_gift_is_purple(shiny):
    mgr = _gender_manager("F")
    mgr.main_pokemon.shiny, mgr.main_pokemon.gift_id = shiny, "one"

    def painted(**settings):
        mgr.settings.values.update({f"gui.hud_{k}": v for k, v in settings.items()})
        reviewer = MagicMock()
        mgr.update_life_bar(reviewer, 0, 0)
        return _last_hud_html(reviewer)

    look, words = ("shiny gift", "Shiny Gift") if shiny else ("gift", "Gift")
    assert (
        f'<b class="{look}"><span class="sr-only">{words} </span>'
        '<span class="foil">Bulbasaur</span></b>'
    ) in painted()
    # The switch for the gold name turns this one off, too.
    assert "<b>Bulbasaur</b>" in painted(player_shiny_indicator=False)
    # Without a name, or as plain text, nothing stands in for it.
    hidden = painted(player_shiny_indicator=True, pokemon_name=False)
    plain = painted(pokemon_name=True, styling=False)
    assert not {"foil", "True"} & set(re.findall(r"\w+", hidden + plain))


def test_each_shiny_switch_turns_off_the_gold_of_its_side():
    html = _shiny_html(enemy_shiny_indicator=False)
    assert "<b>&lt;b&gt;Snorunt&lt;/b&gt;</b>" in html
    assert '<span class="foil">Bulbasaur</span>' in html
    html = _shiny_html(player_shiny_indicator=False)
    assert "<b>Bulbasaur</b>" in html
    assert html.count('class="foil"') == 1


def test_a_star_says_shiny_when_no_gold_name_can():
    html = _shiny_html(pokemon_name=False)
    assert html.count('aria-label="Shiny"') == 2
    assert "foil" not in html
    plain = _shiny_html(styling=False)
    assert plain.count("⭐") == 2
    assert "foil" not in plain and "Lv 5" in plain


def _xp_readout(mgr):
    """The XP value and the bar's level (None without a bar), as painted."""
    html = _painted(mgr)
    value = re.search(r'id="xp-values"[^>]*>([^<]*)<', html).group(1)
    bar = re.search(r'id="xp-bar" class="bar" style="--level: (\d+)%', html)
    return value, bar and int(bar.group(1))


def _level_100_manager(remove_level_cap=False):
    _, mgr, _, _ = _manager()
    mgr.main_pokemon.level = 100
    mgr.main_pokemon.xp = 25
    mgr.settings.values["misc.remove_level_cap"] = remove_level_cap
    mgr.settings.values["gui.hud_xp_values"] = True
    return mgr


@pytest.mark.parametrize("styled", [True, False])
@pytest.mark.parametrize("bar", [True, False])
@pytest.mark.parametrize(
    "level,remove_level_cap,capped",
    [(100, False, True), (105, False, True), (99, False, False), (100, True, False)],
)
def test_xp_hud_shows_maxed_only_at_the_level_cap(
    level, remove_level_cap, capped, bar, styled
):
    mgr = _level_100_manager(remove_level_cap)
    mgr.main_pokemon.level = level
    mgr.settings.values["gui.hud_xp_bar"] = bar
    mgr.settings.values["gui.hud_styling"] = styled

    usual = "25/100" if styled else "XP: 25/100"
    percent = (100 if capped else 25) if bar and styled else None
    assert _xp_readout(mgr) == ("All Maxed!" if capped else usual, percent)


def test_toggling_remove_level_cap_repaints_a_level_100_hud():
    """Nothing but the cap setting decides a level-100 Pokémon's XP readout,
    so it has to reach the repaint cache key; otherwise the old readout and
    bar stay on screen until HP or XP next happens to change."""
    mgr = _level_100_manager()
    for remove_level_cap, readout in (
        (False, ("All Maxed!", 100)),
        (True, ("25/100", 25)),
        (False, ("All Maxed!", 100)),
    ):
        mgr.settings.values["misc.remove_level_cap"] = remove_level_cap
        assert _xp_readout(mgr) == readout


def test_gender_symbol_defaults_on_for_saves_without_the_key():
    """Existing saves have no gui.hud_pokemon_gender row; Settings.get falls
    back to DEFAULT_CONFIG, which must show the symbol."""
    mgr = _gender_manager("F")
    assert "gui.hud_pokemon_gender" not in mgr.settings.values
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    assert "♀" in _name_line(_last_hud_html(reviewer), "name-display")


@pytest.mark.parametrize("gender", ["N", "Genderless", "", None])
def test_genderless_or_missing_gender_shows_no_symbol(gender):
    mgr = _gender_manager(gender, main_gender=None)
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    html = _last_hud_html(reviewer)

    for line in (_name_line(html, "name-display"), _name_line(html, "myname-display")):
        assert "♂" not in line and "♀" not in line
    assert 'class="gender"' not in html, "an empty gender part left a gap"


@pytest.mark.parametrize("gender,symbol", [("Male", "♂"), ("female", "♀")])
def test_long_form_gender_values_still_render(gender, symbol):
    mgr = _gender_manager(gender)
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    assert f"Snorunt {symbol}" in _name_line(_last_hud_html(reviewer), "name-display")


def test_gender_toggle_off_hides_the_symbol():
    mgr = _gender_manager("F", "M")
    mgr.settings.values["gui.hud_pokemon_gender"] = False
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    html = _last_hud_html(reviewer)

    assert "♀" not in _name_line(html, "name-display")
    assert "♂" not in _name_line(html, "myname-display")


def test_name_that_already_carries_the_symbol_is_not_doubled():
    mgr = _gender_manager("F")
    mgr.enemy_pokemon.display_name = "Nidoran♀"
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    line = _name_line(_last_hud_html(reviewer), "name-display")
    assert line.count("♀") == 1, line

    # With the name hidden, the symbol is the only place the gender shows.
    mgr.settings.values["gui.hud_pokemon_name"] = False
    mgr.update_life_bar(reviewer, 0, 0)
    assert "♀" in _name_line(_last_hud_html(reviewer), "name-display")


def test_flipping_the_gender_toggle_repaints_the_hud():
    mgr = _gender_manager("F")
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    assert "♀" in _name_line(_last_hud_html(reviewer), "name-display")

    mgr.settings.values["gui.hud_pokemon_gender"] = False
    mgr.update_life_bar(reviewer, 0, 0)
    assert "♀" not in _name_line(_last_hud_html(reviewer), "name-display"), (
        "the toggle is missing from the HUD repaint cache key, so switching "
        "it off left the old symbol on screen"
    )


def test_same_species_with_another_gender_repaints_the_hud():
    """Two encounters of one species can match on id, HP and status; the
    gender has to be in the repaint key or the old symbol stays."""
    mgr = _gender_manager("F")
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)

    mgr.enemy_pokemon.gender = "M"
    mgr.update_life_bar(reviewer, 0, 0)
    assert "Snorunt ♂" in _name_line(_last_hud_html(reviewer), "name-display")


# ---------------------------------------------------------------------------
# Conditions (styled HUD)
# ---------------------------------------------------------------------------


def _painted(mgr):
    reviewer = MagicMock()
    mgr.update_life_bar(reviewer, 0, 0)
    return _last_hud_html(reviewer)


def _status_manager(main_status):
    _, mgr, _, _ = _manager()
    mgr.settings.values["gui.show_mainpkmn_in_reviewer"] = 1
    mgr.settings.values["gui.hud_player_sprite"] = False
    mgr.main_pokemon.battle_status = main_status
    return mgr


@pytest.mark.parametrize(
    "style,look",
    [
        ("box", 'class="status box light" style="--fill: var(--status-psn)"'),
        ("minimal", 'class="status"'),
        # A value from a newer version, or none, is the default.
        ("neon", 'class="status box light" style="--fill: var(--status-psn)"'),
        (None, 'class="status box light" style="--fill: var(--status-psn)"'),
    ],
)
def test_player_status_is_above_its_name(style, look):
    mgr = _status_manager("psn")
    mgr.settings.values["gui.hud_status_style"] = style
    mgr.main_pokemon.to_engine_format = lambda: {"attack_boost": 2}
    assert (
        '<div id="main-details" class="side player"><div class="field">'
        f'<div class="state"><span id="mypokestatus" {look}>Poisoned</span> '
        '<span class="boost"><i class="up"></i>Atk ×2</span> </div></div>'
        '<div class="stats"><div class="info"><div id="myname-display"'
    ) in _painted(mgr)


def test_player_status_shows_fainted_at_zero_hp():
    mgr = _status_manager("psn")
    mgr.main_pokemon.hp = 0
    html = _painted(mgr)
    assert re.search(r'id="mypokestatus"[^>]*>Fainted<', html)
    assert "Poisoned" not in html


# "fainted" outlives the faint: the Pokémon is healed at once, but its status is
# only reset by the next round. FakePokemon has 10 HP, so it must not show.
@pytest.mark.parametrize("status", ["fighting", "", "not-a-status", "fainted"])
def test_player_status_hidden_without_a_condition(status):
    html = _painted(_status_manager(status))

    assert "mypokestatus" not in html
    assert 'class="state"' not in html
    assert '<div id="myname-display"' in html


@pytest.mark.parametrize("styled", [True, False])
@pytest.mark.parametrize("mine", [True, False])
@pytest.mark.parametrize("wild", [True, False])
def test_each_side_has_its_own_status_switch(styled, mine, wild):
    mgr = _status_manager("psn")
    mgr.enemy_pokemon.battle_status = "brn"
    mgr.settings.values["gui.hud_styling"] = styled
    mgr.settings.values["gui.hud_player_status_badge"] = mine
    mgr.settings.values["gui.hud_enemy_status_badge"] = wild
    html = _painted(mgr).lower()
    assert ("poisoned" in html) is mine
    assert ("burned" in html) is wild


def test_plain_boosts_go_with_the_status_of_their_side():
    """With Styling off, the switch also stands for the stat multipliers."""
    mgr = _status_manager("")
    mgr.main_pokemon.to_engine_format = lambda: {"attack_boost": 2}
    mgr.enemy_pokemon.to_engine_format = lambda: {"defense_boost": 2}
    mgr.settings.values["gui.hud_styling"] = False
    mgr.settings.values["gui.hud_enemy_status_badge"] = False
    html = _painted(mgr)
    assert "atk x2" in html and "def x2" not in html


def test_nothing_says_that_the_wild_pokemon_is_battling():
    mgr = _status_manager("fighting")
    mgr.enemy_pokemon.battle_status = "Fighting"
    for styled in (True, False):
        mgr.settings.values["gui.hud_styling"] = styled
        html = _painted(mgr)
        assert "battling" not in html.lower() and "pokestatus" not in html


# ---------------------------------------------------------------------------
# The wild Pokémon's types (gui.hud_enemy_type)
# ---------------------------------------------------------------------------


def _type_manager(*types):
    _, mgr, _, _ = _manager()
    mgr.settings.values["gui.show_mainpkmn_in_reviewer"] = 1
    mgr.settings.values["gui.hud_enemy_type"] = True
    mgr.enemy_pokemon.type = list(types)
    mgr.main_pokemon.type = ["Electric"]
    return mgr


def test_wild_types_stand_before_its_condition():
    mgr = _type_manager("Fire", "Flying")
    mgr.enemy_pokemon.battle_status = "psn"
    assert (
        '<div class="state"><span class="types">'
        '<span style="--type: var(--word-fire)">Fire</span> '
        '<span style="--type: var(--word-flying)">Flying</span></span> '
        '<span id="pokestatus"'
    ) in _painted(mgr)


def _plain_line(mgr):
    html = _painted(mgr)
    assert "Electric" not in html, "only the wild one's types are shown"
    line = re.search(r'<div id="name-display".*?</div>', html).group()
    return " ".join(re.sub(r"<[^>]*>", "", line).split())


def test_plain_types_have_dashes_around_them():
    mgr = _type_manager("Fire", "Flying")
    mgr.settings.values["gui.hud_styling"] = False
    assert _plain_line(mgr).endswith("Lv 5 - Fire/Flying")
    mgr._ownership_cache[mgr.enemy_pokemon.id] = True
    mgr.enemy_pokemon.battle_status = "brn"
    assert _plain_line(mgr).endswith("Lv 5 - Fire/Flying - [CAPTURED] | *BURNED")
    mgr.settings.values["gui.hud_enemy_type"] = False
    assert _plain_line(mgr).endswith("Lv 5 [CAPTURED] | *BURNED")


def test_plain_types_alone_start_without_a_dash():
    mgr = _type_manager("Fire")
    mgr.settings.values["gui.hud_styling"] = False
    for part in ("id", "gen", "lvl", "name", "gender"):
        mgr.settings.values[f"gui.hud_pokemon_{part}"] = False
    assert _plain_line(mgr) == "Fire"


@pytest.mark.parametrize("styled", [True, False])
def test_the_types_show_only_when_switched_on(styled):
    mgr = _type_manager("Fire")
    mgr.settings.values["gui.hud_styling"] = styled
    html = _painted(mgr)
    assert "Fire" in html and "Electric" not in html
    del mgr.settings.values["gui.hud_enemy_type"]  # Off by default.
    assert "Fire" not in _painted(mgr)


# A save or an engine can hold types that the game doesn't have.
@pytest.mark.parametrize("types", [None, "Fire", 7, [], [None], ["typeless"], ["<b>"]])
def test_an_unknown_type_leaves_no_gap(types):
    mgr = _type_manager()
    mgr.enemy_pokemon.type = types
    html = _painted(mgr)
    assert 'class="types"' not in html and 'class="state"' not in html


# ---------------------------------------------------------------------------
# IV+ on a wild Pokémon that is stronger than what you have (gui.hud_better_iv)
# ---------------------------------------------------------------------------


def _iv_manager(stronger=True):
    """Counts how often the save is asked, in ``mgr.asked``."""
    mgr = _type_manager("Fire", "Flying")
    mgr.settings.values["gui.hud_better_iv"] = True
    mgr.enemy_pokemon.iv = {"hp": 31}
    mgr.asked = []

    def is_stronger(wild):
        mgr.asked.append(wild.iv["hp"])
        return stronger and wild.iv["hp"] > 10

    sys.modules["Ankimon.pyobj.reviewer_obj"].is_stronger = is_stronger
    return mgr


def test_iv_plus_stands_between_the_types_and_a_condition():
    mgr = _iv_manager()
    mgr.enemy_pokemon.battle_status = "psn"
    html = _painted(mgr)
    assert '</span></span> <span class="better-iv">IV+</span> <span id="pokestatus"' in html
    assert html.count("IV+") == 1, "only the wild one has it"


def test_plain_iv_plus_has_dashes_around_it():
    mgr = _iv_manager()
    mgr.settings.values["gui.hud_styling"] = False
    mgr._ownership_cache[mgr.enemy_pokemon.id] = True
    mgr.settings.values["battle.automatic_battle"] = 2
    assert _plain_line(mgr).endswith("Lv 5 - Fire/Flying - [IV+] - [CAPTURED]")
    mgr.settings.values["gui.hud_enemy_type"] = False
    assert _plain_line(mgr).endswith("Lv 5 - [IV+] - [CAPTURED]")


@pytest.mark.parametrize("styled", [True, False])
def test_iv_plus_shows_only_when_switched_on(styled):
    mgr = _iv_manager()
    mgr.settings.values["gui.hud_styling"] = styled
    assert "IV+" in _painted(mgr)
    del mgr.settings.values["gui.hud_better_iv"]  # Off by default.
    mgr.asked.clear()
    assert "IV+" not in _painted(mgr)
    assert not mgr.asked, "switched off, it has no cost"


def test_iv_plus_asks_the_save_once_for_each_encounter():
    mgr = _iv_manager()
    assert "IV+" in _painted(mgr)
    mgr.enemy_pokemon.hp -= 1
    assert "IV+" in _painted(mgr)
    assert mgr.asked == [31]
    # The next one of the same species
    mgr.enemy_pokemon.iv = {"hp": 5}
    assert "IV+" not in _painted(mgr)
    assert mgr.asked == [31, 5]
    # A catch, a release or a trade
    mgr.invalidate_hud_cache()
    _painted(mgr)
    assert mgr.asked == [31, 5, 5]


def test_a_save_that_cant_be_read_leaves_the_hud_without_iv_plus():
    mgr = _iv_manager()

    def locked(wild):
        raise OSError("database is locked")

    sys.modules["Ankimon.pyobj.reviewer_obj"].is_stronger = locked
    html = _painted(mgr)
    assert "Fire" in html and "IV+" not in html


def test_a_type_that_changes_in_battle_repaints_the_hud(monkeypatch):
    """The engine knows the types of now. The Pokémon keeps its own for the collection."""
    mgr = _type_manager("Water", "Dark")
    now = types.SimpleNamespace(new_state=None)
    loop = types.SimpleNamespace(_state=now)
    hooks = types.SimpleNamespace(
        current_wild_types=lambda state, wild: state or wild.type
    )
    monkeypatch.setitem(sys.modules, "Ankimon.battle_loop", loop)
    monkeypatch.setitem(sys.modules, "Ankimon.poke_engine_hooks", hooks)
    assert "Water" in _painted(mgr)
    now.new_state = ["ice"]
    html = _painted(mgr)
    assert "Ice" in html and "Water" not in html
    assert mgr.enemy_pokemon.type == ["Water", "Dark"]


def test_plain_types_alone_bring_no_boosts():
    """Without a name line there are none, as in the styled HUD."""
    mgr = _type_manager("Fire")
    mgr.enemy_pokemon.to_engine_format = lambda: {"attack_boost": -1}
    mgr.settings.values["gui.hud_styling"] = False
    assert "atk" in _painted(mgr)
    for part in ("id", "gen", "lvl", "name", "gender"):
        mgr.settings.values[f"gui.hud_pokemon_{part}"] = False
    html = _painted(mgr)
    assert "Fire" in html and "atk" not in html


# ---------------------------------------------------------------------------
# HP and XP (styled HUD)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "hp,level,color",
    [
        (100, "max(5px, 100%)", "hp"),
        (51, "max(5px, 51%)", "hp"),
        (50, "max(5px, 50%)", "hp-half"),
        (26, "max(5px, 26%)", "hp-half"),
        (25, "max(5px, 25%)", "danger"),
        (1, "max(5px, 1%)", "danger"),
        (0, "0%", "danger"),
    ],
)
def test_hp_bar_level_and_color(hp, level, color):
    _, mgr, _, _ = _manager()
    mgr.enemy_pokemon.hp, mgr.enemy_pokemon.max_hp = hp, 100
    html = _painted(mgr)
    assert (
        f'id="life-bar" class="bar" style="--level: {level}; --fill: var(--{color})"'
        in html
    )
    assert f'<span id="hp-display" class="value">{hp}/100 HP</span>' in html


def test_xp_strip_has_an_empty_bar_when_there_is_no_xp_to_gain():
    """At the level cap the XP table can answer 0, which is no divisor (#101)."""
    mod, mgr, _, _ = _manager()
    mod.find_experience_for_level = lambda *a, **k: 0
    mgr.main_pokemon.xp = 50
    assert 'id="xp-bar" class="bar" style="--level: 0%;' in _painted(mgr)


@pytest.mark.parametrize(
    "key,value",
    [
        ("gui.xp_bar_location", 1),
        ("gui.review_hp_bar_thickness", 5),
        ("gui.hud_status_style", "minimal"),
        ("gui.hud_player_status_badge", False),
        ("gui.hud_enemy_status_badge", False),
    ],
)
def test_a_new_look_from_settings_repaints_the_hud(key, value):
    mgr = _status_manager("psn")
    mgr.enemy_pokemon.battle_status = "brn"
    before = _painted(mgr)
    mgr.settings.values[key] = value
    assert _painted(mgr) != before


def test_flipping_view_main_front_repaints_gif_player_sprite():
    _, mgr, _, _ = _manager()
    mgr.settings.values.update(
        {
            "gui.show_mainpkmn_in_reviewer": 1,
            "gui.hud_player_sprite": True,
            "gui.reviewer_image_gif": True,
            "gui.view_main_front": True,
        }
    )
    mgr.settings.compute_special_variable = lambda key: (
        -1
        if key == "view_main_front"
        and mgr.settings.get("gui.view_main_front", True)
        and mgr.settings.get("gui.reviewer_image_gif", False)
        else 1
    )
    mgr.main_pokemon.get_sprite_path = (
        lambda side, fmt: f"/tmp/user_files/sprites/{side}.{fmt}"
    )

    front_html = _painted(mgr)
    assert "user_files/sprites/front.gif" in front_html
    assert 'class="force-flip"' in front_html

    mgr.settings.values["gui.view_main_front"] = False
    back_html = _painted(mgr)
    assert "user_files/sprites/back.gif" in back_html
    assert "ankimon-shake-flipped" in back_html
    assert 'class="force-flip"' not in back_html
