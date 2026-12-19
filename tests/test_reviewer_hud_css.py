"""Structural guard for the reviewer HUD's inline stylesheet.

The HUD stylesheet is a triple-quoted literal in ``reviewer_obj.py`` handed to a
``<style>`` element inside the HUD's shadow root. A malformed rule in there
raises nothing, breaks no import and trips no linter: the browser just drops
what it cannot parse. An unclosed block is worse than that — it swallows every
rule written after it. That is how a stray ``.night_mode #xp_text {`` came to sit
above ``.night_mode #ankimon-hud #xp_text {`` with only one closing brace between
them, which nothing in the suite noticed. These read the literal and check its
shape.
"""

import re
from pathlib import Path

REVIEWER_OBJ = (
    Path(__file__).parent.parent / "src" / "Ankimon" / "pyobj" / "reviewer_obj.py"
)


def _hud_css_literal():
    source = REVIEWER_OBJ.read_text(encoding="utf-8")
    match = re.search(r'hud_css \+= """(.*?)"""', source, re.S)
    assert match, "could not find the hud_css literal in reviewer_obj.py"
    return match.group(1)


def test_hud_css_braces_are_balanced():
    css = _hud_css_literal()
    assert css.count("{") == css.count("}"), (
        "unbalanced braces in the HUD stylesheet — an unclosed rule silently "
        "swallows every rule that follows it"
    )


def test_no_selector_opens_a_block_it_never_fills():
    """Two selector lines stacked back to back mean the first block is never
    closed (or, worse, parses as CSS nesting and quietly matches nothing).
    An at-rule such as ``@media`` legitimately wraps a selector, so it is the
    one opener allowed to be followed by another."""
    lines = [line.strip() for line in _hud_css_literal().splitlines() if line.strip()]
    for first, second in zip(lines, lines[1:]):
        if not first.endswith("{") or first.startswith("@"):
            continue
        assert not second.endswith("{"), (
            f"selector {first!r} opens a block whose next line {second!r} "
            "opens another — the first block is never filled or closed"
        )


def _create_css_source():
    """The other half of the HUD stylesheet, built by create_css_for_reviewer."""
    path = (
        Path(__file__).parent.parent
        / "src"
        / "Ankimon"
        / "functions"
        / "create_css_for_reviewer.py"
    )
    return path.read_text(encoding="utf-8")


# A selector that leads with any of these needs an element OUTSIDE the HUD's
# shadow root to match. The stylesheet is injected into a closed shadow root
# whose host is appended to <html>, so such a selector is doubly unreachable:
# it cannot cross the shadow boundary, and <body> is not even an ancestor of
# the host. Anki's theme reaches the HUD as a class on #ankimon-hud instead.
_ANCESTOR_THEME_PREFIXES = (
    ".night_mode ",
    ".theme-dark ",
    "html.",
    "body.",
    "html[",
    "body[",
)


def _selector_lines(css):
    for line in css.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("/*", "*", "@")):
            continue
        # selector lines either open a block or continue a comma-separated list
        if stripped.endswith("{") or stripped.endswith(","):
            yield stripped


def test_no_rule_depends_on_an_ancestor_outside_the_shadow_root():
    for source_name, css in (
        ("reviewer_obj.py", _hud_css_literal()),
        ("create_css_for_reviewer.py", _create_css_source()),
    ):
        for selector in _selector_lines(css):
            for prefix in _ANCESTOR_THEME_PREFIXES:
                assert not selector.startswith(prefix), (
                    f"{source_name}: selector {selector!r} matches on an ancestor "
                    "outside the HUD's shadow root, so it can never apply. "
                    "Anchor it on #ankimon-hud (e.g. '#ankimon-hud.night_mode')."
                )


def test_hud_markup_carries_ankis_theme_as_a_class():
    """The night-mode class must be on #ankimon-hud itself — that is the only
    theme signal that survives the shadow boundary."""
    source = REVIEWER_OBJ.read_text(encoding="utf-8")
    assert '<div id="ankimon-hud" class="night_mode">' in source, (
        "the HUD no longer emits Anki's theme as a class on #ankimon-hud"
    )
    assert "#ankimon-hud.night_mode" in _hud_css_literal(), (
        "no rule consumes the night_mode class, so dark mode styles nothing"
    )


def test_xp_text_is_not_overridden_by_the_display_pill_group():
    """#xp_text has its own cyan-on-black pill in create_css_for_reviewer.
    Listing it in reviewer_obj's later display-pill rules silently overrode
    that (equal specificity, later wins), which is what made the colour fix
    in #795 invisible."""
    for selector in _selector_lines(_hud_css_literal()):
        assert "#xp_text" not in selector, (
            f"selector {selector!r} re-styles #xp_text after "
            "create_css_for_reviewer already did; the later rule wins and the "
            "dedicated XP styling is lost"
        )


def _without_comments(css):
    """Rules only. Both files *explain* in comments why the OS media query is
    gone, and a naive substring search would read those explanations as the
    thing they warn about."""
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_no_hud_rule_keys_off_the_operating_system_theme():
    """``prefers-color-scheme`` reports the OS, never Anki. Once the HUD takes
    its theme from ``theme_manager.night_mode`` (the resolved flag, which
    already folds in the OS for Anki's "Automatic"), any surviving media query
    is a second, contradicting source of truth: it darkened the HUD for a user
    who deliberately ran Anki light on a dark desktop."""
    for source_name, css in (
        ("reviewer_obj.py", _hud_css_literal()),
        ("create_css_for_reviewer.py", _create_css_source()),
    ):
        css = _without_comments(css)
        assert "prefers-color-scheme" not in css, (
            f"{source_name}: a rule still keys off the OS colour scheme. "
            "The HUD's theme is Anki's resolved night_mode flag — see the "
            "night_mode class on #ankimon-hud."
        )


def test_the_outline_variable_follows_the_same_theme_as_everything_else():
    """--ankimon-outline feeds every pill and bar outline. When it was the one
    property still driven by the OS it disagreed with the pills it outlined:
    Anki light on a dark desktop drew a #1F1F1F ring around a white pill."""
    css = _create_css_source()
    for selector in ("#ankimon-hud {", "#ankimon-hud.night_mode {"):
        assert any(
            "--ankimon-outline" in block for block in _blocks_for(css, selector)
        ), (
            f"no {selector!r} block defines --ankimon-outline; the light and "
            "dark values must both hang off the HUD's own theme class, or the "
            "outline goes back to disagreeing with the pill it outlines"
        )


def _blocks_for(css, selector):
    """Every block opened by ``selector``, body only. A selector can legitimately
    appear more than once (``#ankimon-hud`` also carries the filter reset), so
    callers check whether ANY of its blocks declares what they are after."""
    start = css.find(selector)
    while start != -1:
        body_start = start + len(selector)
        yield css[body_start : css.find("}", body_start)]
        start = css.find(selector, body_start)


def _load_create_css_module():
    import importlib.util

    path = (
        Path(__file__).parent.parent
        / "src"
        / "Ankimon"
        / "functions"
        / "create_css_for_reviewer.py"
    )
    spec = importlib.util.spec_from_file_location(
        "test_create_css_for_reviewer_direct", path
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _eval_hud_args(main_id, enemy_id, *, settings_overrides=None, main_battle_form_id=None, enemy_battle_form_id=None):
    import importlib.util
    import json
    import sys
    import types
    from unittest.mock import MagicMock

    src_dir = Path(__file__).parent.parent / "src"
    orig_modules = sys.modules.copy()
    try:
        for name in (
            "aqt",
            "aqt.qt",
            "aqt.utils",
            "aqt.reviewer",
            "aqt.gui_hooks",
            "anki",
            "anki.hooks",
        ):
            sys.modules[name] = MagicMock()
        sys.modules["aqt"].gui_hooks = types.SimpleNamespace(
            reviewer_will_end=[],
            reviewer_did_answer_card=[],
            theme_did_change=[],
        )

        ankimon_pkg = types.ModuleType("Ankimon")
        ankimon_pkg.__path__ = [str(src_dir / "Ankimon")]
        sys.modules["Ankimon"] = ankimon_pkg

        const_mod = types.ModuleType("Ankimon.const")
        const_mod.status_colors_html = {}
        const_mod.MARIOMON_MIN_ID = 20001
        const_mod.MARIOMON_MAX_ID = 20162
        sys.modules["Ankimon.const"] = const_mod

        fake_db = types.SimpleNamespace(
            execute=lambda *a, **k: types.SimpleNamespace(fetchone=lambda: None),
            get_caught_ids=lambda: set(),
        )
        fake_services = types.SimpleNamespace(db=fake_db, settings=None, reviewer=None)
        services_mod = types.ModuleType("Ankimon.services")
        services_mod.services = fake_services
        sys.modules["Ankimon.services"] = services_mod

        events_mod = types.ModuleType("Ankimon.events")
        events_mod.events = MagicMock()
        sys.modules["Ankimon.events"] = events_mod

        css_mod = _load_create_css_module()
        sys.modules["Ankimon.functions.create_css_for_reviewer"] = css_mod

        for sub in (
            "Ankimon.pyobj.pokemon_obj",
            "Ankimon.functions.pokemon_functions",
            "Ankimon.functions.create_gui_functions",
            "Ankimon.resources",
        ):
            sys.modules[sub] = MagicMock()

        spec = importlib.util.spec_from_file_location(
            "Ankimon.pyobj.reviewer_obj",
            src_dir / "Ankimon" / "pyobj" / "reviewer_obj.py",
        )
        rev_mod = importlib.util.module_from_spec(spec)
        sys.modules["Ankimon.pyobj.reviewer_obj"] = rev_mod
        spec.loader.exec_module(rev_mod)
        rev_mod.create_status_html = lambda *a, **k: ""
        rev_mod.find_experience_for_level = lambda *a, **k: 100
        rev_mod._anki_night_mode = lambda: False

        class _FakePokemon:
            def __init__(self, pid, battle_form_id=None):
                self.id = pid
                self.battle_form_id = battle_form_id
                self.hp = 10
                self.max_hp = 20
                self.battle_status = ""
                self.shiny = False
                self.level = 5
                self.xp = 0
                self.display_name = f"Mon{pid}"
                self.pokedex_id = pid
                self.generation = 200 if 20001 <= pid <= 20162 else 1
                self.growth_rate = "medium"

            def get_sprite_path(self, side, image_format):
                return f"/tmp/user_files/sprites/{side}_default/{self.id}.{image_format}"

            def to_engine_format(self):
                return {}

        values = {
            "gui.show_mainpkmn_in_reviewer": 1,
            "gui.reviewer_image_gif": False,
            "gui.hud_player_sprite": True,
            "gui.hud_enemy_sprite": True,
            "gui.hud_styling": True,
            "gui.hud_xp_bar": False,
            "gui.hud_hp_bars": False,
            "gui.hud_hp_text": False,
            "gui.hud_pokemon_id": False,
            "gui.hud_pokemon_gen": False,
            "gui.hud_pokemon_lvl": False,
            "gui.hud_pokemon_name": True,
            "gui.hud_status_badge": False,
            "gui.hud_owned_indicator": False,
            "gui.hud_enemy_shiny_indicator": False,
            "gui.hud_player_shiny_indicator": False,
            "gui.reviewer_text_message_box": False,
            "gui.review_hp_bar_thickness": 1,
            "gui.hud_hidden_on_startup": False,
            "misc.language": 9,
            "misc.remove_level_cap": False,
        }
        special = {"view_main_front": 0}
        if settings_overrides:
            for k, v in settings_overrides.items():
                if k == "view_main_front":
                    special["view_main_front"] = v
                else:
                    values[k] = v

        class _FakeSettings:
            def get(self, key, default=None):
                return values.get(key, default)

            def compute_special_variable(self, name):
                return special.get(name, 0)

        mgr = rev_mod.Reviewer_Manager(
            _FakeSettings(),
            _FakePokemon(main_id, battle_form_id=main_battle_form_id),
            _FakePokemon(enemy_id, battle_form_id=enemy_battle_form_id),
            MagicMock(),
        )
        reviewer = MagicMock()
        mgr.update_life_bar(reviewer, 0, 0)
        eval_script = reviewer.web.eval.call_args.args[0]
        match = re.search(
            r"\)\((\".*?\"), (\".*?\"), (?:true|false)\);\s*$",
            eval_script,
            re.S,
        )
        assert match, f"unexpected reviewer.web.eval payload: {eval_script!r}"
        return json.loads(match.group(1)), json.loads(match.group(2)), rev_mod
    finally:
        for k in [k for k in sys.modules if k not in orig_modules]:
            del sys.modules[k]
        sys.modules.update(orig_modules)


def test_mariomon_sprite_css_caps_both_hud_images_at_128px():
    css_mod = _load_create_css_module()
    styled_css = css_mod.create_css_for_reviewer(
        1, 50, 4, 0, 0, 50, 0, 0, False, types_main := type("M", (), {"xp": 0})(), 100, "top", 100, 100
    )
    del types_main
    for css in (css_mod.MARIOMON_SPRITE_CSS, styled_css):
        assert "#ankimon-hud #PokeImage img.mariomon-sprite" in css
        assert "#ankimon-hud #MyPokeImage img.mariomon-sprite" in css
        assert "max-width: 128px;" in css
        assert "max-height: 128px;" in css
        assert "image-rendering: pixelated;" in css


def test_mariomon_sprite_class_and_css_across_hud_modes():
    # Both Mariomon -> both imgs carry mariomon-sprite
    hud_html, hud_css, _ = _eval_hud_args(20001, 20084)
    assert '<img src="/_addons/' in hud_html
    assert 'alt="PokeImage" class="mariomon-sprite"' in hud_html
    assert 'alt="MyPokeImage" class="mariomon-sprite"' in hud_html
    assert "img.mariomon-sprite" in hud_css

    # Front-facing GIF player Mariomon combines force-flip + mariomon-sprite
    hud_html, _, _ = _eval_hud_args(
        20084,
        25,
        settings_overrides={"gui.reviewer_image_gif": True, "view_main_front": -1},
    )
    assert 'alt="MyPokeImage" class="force-flip mariomon-sprite"' in hud_html
    assert 'alt="PokeImage" style=' in hud_html
    assert 'alt="PokeImage" class="mariomon-sprite"' not in hud_html

    # Unstyled HUD (gui.hud_styling=False) still includes the 128px cap when a Mariomon is shown
    hud_html, hud_css, _ = _eval_hud_args(
        234, 20084, settings_overrides={"gui.hud_styling": False}
    )
    assert 'alt="PokeImage" class="mariomon-sprite"' in hud_html
    assert "#ankimon-hud #PokeImage img.mariomon-sprite" in hud_css

    # Unstyled HUD emits empty CSS when neither Pokémon is Mariomon
    _, hud_css, rev_mod = _eval_hud_args(
        234, 25, settings_overrides={"gui.hud_styling": False}
    )
    assert hud_css == ""

    # Helper respects battle_form_id override
    assert rev_mod._is_mariomon_pokemon(
        type("P", (), {"id": 25, "battle_form_id": 20084})()
    )
    assert not rev_mod._is_mariomon_pokemon(
        type("P", (), {"id": 25, "battle_form_id": None})()
    )
