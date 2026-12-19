"""Tier-2 WebEngine visual smoke probe for Super Mariomon content.

Exercises the genuine Qt/WebEngine stack offscreen:
1. Missing-sprite notice when enabling ``misc.mariomon`` before 20001.png exists.
2. Live Mariomon battle scene Rendering + mid-battle Schooling form sprite swap (20023 -> 20153).
3. Web Bag ``warp-pipe`` Escape action (``"Escape from Battle"`` button, not item equip).
4. AnkiDex Mariomon catalog scope (``data-scope="200"``).
5. Profile screen Mario trainer sprite + badges 201 & 202.
6. Settings screen ``misc.mariomon`` chip + ``mushroom_kingdom`` region option sync.

Saves screenshots under ``.tier2/screenshots/`` when running locally (and
gracefully works in clean CI without downloaded sprites by seeding valid PNGs).
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_driver import RealDriver


def _seed_temp_mariomon_sprites(temp_user_path: Path):
    """Populate temp user sprites from local repo sprites if present, else valid PNGs."""
    from PyQt6.QtGui import QColor, QImage

    src_sprites = REPO / "src" / "Ankimon" / "user_files" / "sprites"
    dst_sprites = temp_user_path / "sprites"
    needed_ids = [
        20001,
        20010,
        20023,
        20030,
        20037,
        20080,
        20152,
        20153,
        20158,
        20162,
    ]
    if (src_sprites / "front_default" / "20001.png").is_file():
        for folder in ("front_default", "back_default"):
            dst_dir = dst_sprites / folder
            dst_dir.mkdir(parents=True, exist_ok=True)
            for pid in range(20001, 20163):
                src_file = src_sprites / folder / f"{pid}.png"
                if src_file.is_file():
                    shutil.copy2(src_file, dst_dir / src_file.name)
            gif_dir = dst_sprites / "front_default_gif"
            gif_dir.mkdir(parents=True, exist_ok=True)
            for pid in needed_ids:
                src_gif = src_sprites / "front_default_gif" / f"{pid}.gif"
                if src_gif.is_file():
                    shutil.copy2(src_gif, gif_dir / src_gif.name)

    img = QImage(64, 64, QImage.Format.Format_ARGB32)
    img.fill(QColor(220, 70, 70))
    for folder in ("front_default", "back_default"):
        dst_dir = dst_sprites / folder
        dst_dir.mkdir(parents=True, exist_ok=True)
        for pid in needed_ids:
            target = dst_dir / f"{pid}.png"
            if not target.is_file():
                img.save(str(target), "PNG")
    from Ankimon.pyobj.sprite_updater import _mariomon_sprite_paths

    sample_png_bytes = (dst_sprites / "front_default" / "20001.png").read_bytes()
    for rel in _mariomon_sprite_paths():
        asset = dst_sprites / rel
        if not asset.is_file() or asset.stat().st_size == 0:
            asset.parent.mkdir(parents=True, exist_ok=True)
            asset.write_bytes(sample_png_bytes if asset.suffix == ".png" else b"ok")
    (dst_sprites / ".mariomon_sprites_complete").write_text("ok\n", encoding="utf-8")


def run_probe() -> int:
    with tempfile.TemporaryDirectory(prefix="ankimon-mariomon-webengine-") as tmp:
        prev_cache = os.environ.get("ANKIMON_SPRITE_CACHE")
        os.environ["ANKIMON_SPRITE_CACHE"] = str(Path(tmp) / "no-cache")
        try:
            return _run(Path(tmp))
        finally:
            if prev_cache is None:
                os.environ.pop("ANKIMON_SPRITE_CACHE", None)
            else:
                os.environ["ANKIMON_SPRITE_CACHE"] = prev_cache


def _run(tmp_path: Path) -> int:
    from PyQt6.QtCore import QCoreApplication, QEvent
    from PyQt6.QtTest import QTest

    from harness import screenshot

    driver = RealDriver(
        user_path=tmp_path,
        first_encounter=False,
        webengine=True,
        require_webengine=True,
        settings_overrides={
            "misc.language": 9,
            "misc.mariomon": False,
            "audio.sounds": False,
            "audio.sound_effects": False,
            "battle.cards_per_round": 1,
            "gui.reviewer_image_gif": False,
        },
    )

    from Ankimon.ankimon_items_web.shop_obj import (
        SCREEN_ANKIDEX,
        SCREEN_ITEMS,
        SCREEN_PROFILE,
        SCREEN_SETTINGS,
    )
    from Ankimon.functions.badges_functions import receive_badge
    from Ankimon.functions.pokedex_functions import search_pokedex
    from Ankimon.singletons import achievements, get_items_window

    shots_dir = REPO / ".tier2" / "screenshots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    from Ankimon.events import events

    js_errors = []
    startup_errors = [
        e.get("message", str(e))
        for e in driver.drain_events()
        if (e.get("type") == "log" and str(e.get("level", "")).lower() == "error")
        or e.get("type") == "error"
    ]
    orig_sink = events._sink

    def _capture_startup_event(event: dict) -> None:
        if event.get("type") == "log" and str(event.get("level", "")).lower() == "error":
            startup_errors.append(event.get("message", ""))
        elif event.get("type") == "error":
            startup_errors.append(str(event))
        if orig_sink is not None:
            orig_sink(event)

    events.enable(sink=_capture_startup_event)
    window = get_items_window()

    def _capture_js_errors():
        for view in window._views.values():
            page = view.page()
            if getattr(page, "_mariomon_err_hooked", False):
                continue
            orig_cb = page.javaScriptConsoleMessage

            def _wrapped(
                level, message, line, source, _orig=orig_cb, _screen=page.screen_name
            ):
                level_name = str(getattr(level, "name", level))
                if "Error" in level_name:
                    js_errors.append(f"[{_screen}:{line}] {message}")
                return _orig(level, message, line, source)

            page.javaScriptConsoleMessage = _wrapped
            page._mariomon_err_hooked = True

    try:
        # 1. Missing-sprite notice check while 20001.png does not exist yet
        pre_settings = window.get_settings_data()
        assert pre_settings["mariomon_sprites_present"] is False, pre_settings
        warn_res = window.handle_save_settings({"misc.mariomon": True})
        assert warn_res["ok"] is True, warn_res
        assert any("20001.png" in msg for msg in warn_res.get("adjustments", [])), (
            warn_res
        )
        window.handle_save_settings({"misc.mariomon": False})

        # 2. Seed Mariomon sprites into disposable profile and enable Mariomon + region
        _seed_temp_mariomon_sprites(tmp_path)
        post_settings = window.get_settings_data()
        assert post_settings["mariomon_sprites_present"] is True, post_settings
        enable_res = window.handle_save_settings(
            {"misc.mariomon": True, "misc.active_region": "mushroom_kingdom"}
        )
        assert enable_res["ok"] is True, enable_res
        assert not enable_res.get("adjustments"), enable_res

        # 3. Seed Fuzzy (Schooling) vs Goomba in a Mariomon battle scene and play 1 turn
        fuzzy_entry = {
            field: search_pokedex("fuzzy", field)
            for field in ("name", "actual_id", "types", "baseStats")
        }
        goomba_entry = {
            field: search_pokedex("goomba", field)
            for field in ("name", "actual_id", "types", "baseStats")
        }
        main_mon = driver.services.main_pokemon
        main_mon.update_stats(
            name=fuzzy_entry["name"],
            id=fuzzy_entry["actual_id"],
            level=50,
            ability="Schooling",
            type=fuzzy_entry["types"],
            base_stats=fuzzy_entry["baseStats"],
            attacks=["Tackle"],
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
            current_hp=200,
        )
        main_mon.hp = main_mon.max_hp
        main_mon.current_hp = main_mon.max_hp

        enemy_mon = driver.services.enemy_pokemon
        enemy_mon.update_stats(
            name=goomba_entry["name"],
            id=goomba_entry["actual_id"],
            level=10,
            ability="Run Away",
            type=goomba_entry["types"],
            base_stats=goomba_entry["baseStats"],
            attacks=["Splash"],
            ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            iv={"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
        )
        driver.services.tracker.battlescene_file = "mariomon_world1_pkmnbattlescene.png"
        turn_events = driver.answer("good")
        turn_errors = [e for e in turn_events if e.get("type") == "error"]
        assert not turn_errors, turn_errors
        assert main_mon.battle_form_id == 20153, main_mon.battle_form_id
        back_sprite = str(main_mon.get_sprite_path("back", "png"))
        assert "/back_default/" in back_sprite and back_sprite.endswith("20153.png"), (
            back_sprite
        )
        from PyQt6.QtGui import QPixmap

        assert not QPixmap(back_sprite).isNull(), (
            f"corrupt/unreadable back sprite: {back_sprite}"
        )

        ts = driver.services.test_window
        ts.open_dynamic_window()
        ts.display_battle()
        assert "mariomon_battle_ui.png" in str(ts._current_battle_ui_path())
        assert ts._is_mariomon_battlescene()
        hud_lbl = ts.pokemon_display_battle()
        assert (
            hud_lbl is not None
            and hud_lbl.pixmap() is not None
            and not hud_lbl.pixmap().isNull()
        )
        battle_shot = screenshot.grab(
            ts, shots_dir / "mariomon_battle.png", size=(720, 540)
        )
        assert battle_shot is not None
        ts.close()

        # 4. Award badges 201 & 202, set Mario trainer avatar, add Mariomon items
        receive_badge(201, achievements)
        receive_badge(202, achievements)
        driver.services.settings.set("trainer.sprite", "mario-mariomon")
        for item_name in ("warp-pipe", "plumber-cap", "mushroom", "goomba-boots"):
            assert driver.services.db.add_item(item_name, 1)

        window.resize(1120, 760)
        window.show()

        # 5. Web Bag: verify warp-pipe shows Escape button
        window.load_screen(SCREEN_ITEMS)
        _capture_js_errors()
        assert _wait_until(
            lambda: _run_javascript(
                window.webview_items.page(),
                "Boolean(document.querySelector('.nav-item[data-filter=\"owned\"]') && window.bridge)",
            )
        )
        items_page = window.webview_items.page()
        _run_javascript(
            items_page,
            """
            (() => {
                document.querySelector('.nav-item[data-filter="owned"]').click();
            })()
            """,
        )
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    items_page,
                    "Boolean(document.querySelector('[data-item-name=\"warp-pipe\"]'))",
                )
            )
        )
        _run_javascript(
            items_page,
            "document.querySelector('[data-item-name=\"warp-pipe\"]').click()",
        )
        assert _wait_until(
            lambda: (
                _run_javascript(
                    items_page,
                    "document.querySelector('.det-action-btn.use span')?.textContent || ''",
                )
                == "Escape from Battle"
            )
        )
        QTest.qWait(250)
        bag_shot = screenshot.grab(
            window, shots_dir / "mariomon_bag.png", size=(1120, 760)
        )
        assert bag_shot is not None

        prev_enemy_token = getattr(enemy_mon, "_ankimon_encounter_token", None)
        driver.drain_events()
        with patch.object(driver.services.logger, "log_and_showinfo") as escape_logged:
            _run_javascript(
                items_page,
                "document.querySelector('.det-action-btn.use').click()",
            )
            assert _wait_until(
                lambda: (
                    (driver.services.db.get_item("warp-pipe") or {}).get(
                        "quantity", 0
                    )
                    == 0
                    and getattr(enemy_mon, "_ankimon_encounter_token", None)
                    is not prev_enemy_token
                )
            )
        assert escape_logged.called
        assert "escaped" in escape_logged.call_args[0][1].lower()
        escape_events = driver.drain_events()
        assert any(e.get("type") == "encounter" for e in escape_events), escape_events
        escape_errors = [e for e in escape_events if e.get("type") == "error"]
        assert not escape_errors, escape_errors

        from Ankimon.classes.choose_move_dialog import MoveSelectionDialog
        from Ankimon.ui_port import FLEE_CHOICE
        from PyQt6.QtCore import Qt as _Qt

        move_dlg = MoveSelectionDialog(["tackle", "ember", "watergun", "growl"])
        assert move_dlg._mariomon_ui is True and len(move_dlg.move_labels) == 5
        assert move_dlg.choices[-1] == FLEE_CHOICE
        assert move_dlg.handle_navigation_key(_Qt.Key.Key_Up)
        assert move_dlg.current_selection == 4
        assert move_dlg.handle_navigation_key(_Qt.Key.Key_Down)
        assert move_dlg.current_selection == 0
        move_dlg.close()

        from PyQt6.QtGui import QPainter as _QPainter, QPixmap as _QPixmap
        _hud_pix = _QPixmap(600, 360)
        _hud_p = _QPainter(_hud_pix)
        try:
            _fit_n, _fit_s, _ = ts._fit_mariomon_hud_name(_hud_p, "Horned Ant Trooper", False, "♂", 138)
            assert _fit_s == 1 and ts._measure_mariomon_text(_fit_n, scale=_fit_s) + 2 + ts._measure_mariomon_text("♂", scale=_fit_s) <= 138
        finally:
            _hud_p.end()

        # 6. AnkiDex: verify Mariomon tab renders Mariomon entries and excludes vanilla
        window.load_screen(SCREEN_ANKIDEX)
        _capture_js_errors()
        dex_page = window.webview_ankidex.page()
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    dex_page,
                    "Boolean(document.querySelector('.nav-item[data-scope=\"200\"]'))",
                )
            )
        )
        _run_javascript(
            dex_page,
            "document.querySelector('.nav-item[data-scope=\"200\"]').click()",
        )
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    dex_page,
                    """
                    (() => {
                        const cards = Array.from(document.querySelectorAll('#pokemon-grid .pokemon-card'));
                        if (!cards.length) return false;
                        const hasPiranha = cards.some(c => Number(c.dataset.id) === 20001);
                        const allMariomon = cards.every(c => Number(c.dataset.id) >= 20001);
                        const typeImgs = Array.from(document.querySelectorAll('#type-filters .type-filter.mariomon-type-filter img.mariomon-type-badge'));
                        const typesLoaded = (
                            typeImgs.length === 18
                            && typeImgs.every(img => img.src.includes('addon_sprites/Types/mariomon/') && img.complete && img.naturalWidth > 0)
                        );
                        return hasPiranha && allMariomon && typesLoaded;
                    })()
                    """,
                )
            )
        )
        # Verify switching back to National restores vanilla pill filters, then return to Mariomon
        _run_javascript(
            dex_page,
            "document.querySelector('.nav-item[data-scope=\"national\"]').click()",
        )
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    dex_page,
                    """
                    (() => {
                        const filters = Array.from(document.querySelectorAll('#type-filters .type-filter'));
                        return filters.length === 18 && filters.every(b => !b.classList.contains('mariomon-type-filter'));
                    })()
                    """,
                )
            )
        )
        _run_javascript(
            dex_page,
            "document.querySelector('.nav-item[data-scope=\"200\"]').click()",
        )
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    dex_page,
                    """
                    (() => {
                        const emptyImg = document.querySelector('#empty-state .empty-icon');
                        const emptySrc = emptyImg ? (emptyImg.getAttribute('src') || '') : '';
                        return (
                            document.querySelectorAll('#type-filters .type-filter.mariomon-type-filter img.mariomon-type-badge').length === 18
                            && Boolean(document.querySelector('.search-container .search-icon.mariomon-cap-icon'))
                            && Boolean(
                                emptyImg
                                && emptyImg.classList.contains('mariomon-empty-icon')
                                && emptySrc.includes('20037.png')
                                && emptyImg.complete
                                && emptyImg.naturalWidth > 0
                            )
                        );
                    })()
                    """,
                )
            )
        )
        QTest.qWait(250)
        dex_shot = screenshot.grab(
            window, shots_dir / "mariomon_ankidex.png", size=(1120, 760)
        )
        assert dex_shot is not None

        # Switch to Discovery Map and verify Mariomon prerequisite chain and searchbar cap icon render
        _run_javascript(
            dex_page,
            "document.querySelector('.nav-item[data-mode=\"discovery\"]').click()",
        )
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    dex_page,
                    "Boolean(document.querySelector('.search-container .search-icon.mariomon-cap-icon')) "
                    "&& Boolean(document.querySelector('.discovery-node[data-id=\"20152\"]') "
                    "&& document.querySelector('.discovery-node[data-id=\"20149\"]') "
                    "&& document.querySelector('.discovery-line[data-src=\"20149\"][data-dst=\"20152\"]'))",
                )
            )
        )
        QTest.qWait(250)
        map_shot = screenshot.grab(
            window, shots_dir / "mariomon_discovery_map.png", size=(1120, 760)
        )
        assert map_shot is not None

        # 7. Profile: Mario trainer + badges 201 & 202 load cleanly
        window.load_screen(SCREEN_PROFILE)
        _capture_js_errors()
        prof_page = window.webview_profile.page()
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    prof_page,
                    """
                    (() => {
                        const avatar = document.querySelector('.rail-avatar img');
                        const badges = Array.from(document.querySelectorAll('#badge-grid .badge-cell.unlocked img'));
                        const marioBadges = badges.filter(
                            img => img.src.includes('201.png') || img.src.includes('202.png')
                        );
                        return Boolean(
                            avatar && avatar.src.includes('mario-mariomon.png')
                            && avatar.complete && avatar.naturalWidth > 0
                            && marioBadges.length === 2
                            && marioBadges.every(img => img.complete && img.naturalWidth > 0)
                        );
                    })()
                    """,
                )
            )
        )
        QTest.qWait(250)
        prof_shot = screenshot.grab(
            window, shots_dir / "mariomon_profile.png", size=(1120, 760)
        )
        assert prof_shot is not None

        # 8. Settings: misc.mariomon toggle active & mushroom_kingdom option enabled/visible
        window.load_screen(SCREEN_SETTINGS)
        _capture_js_errors()
        set_page = window.webview_settings.page()
        assert _wait_until(
            lambda: bool(
                _run_javascript(
                    set_page,
                    """
                    (() => {
                        const toggleOn = document.querySelector('.setting-row[data-key="misc.mariomon"] .setting-toggle-option.active:not(.off)');
                        const opt = document.querySelector('.setting-row[data-key="misc.active_region"] option[value="mushroom_kingdom"]');
                        const sel = opt && opt.closest('select');
                        return Boolean(
                            toggleOn
                            && opt && !opt.disabled && !opt.hidden
                            && sel && sel.value === 'mushroom_kingdom'
                        );
                    })()
                    """,
                )
            )
        )
        QTest.qWait(250)
        set_shot = screenshot.grab(
            window, shots_dir / "mariomon_settings.png", size=(1120, 760)
        )
        assert set_shot is not None

        errors = [e for e in driver.drain_events() if e.get("type") == "error"]
        assert not errors, errors
        assert not startup_errors, startup_errors
        assert not js_errors, js_errors

        print(
            "probe_real_mariomon_webengine: OK "
            f"(screenshots saved under {shots_dir}, Schooling swap -> 20153, "
            "warp-pipe Escape verified, AnkiDex/Profile/Settings rendered with 0 JS errors)"
        )
        return 0
    finally:
        events.enable(sink=orig_sink)
        window.close()
        for view in window._views.values():
            view.page().setWebChannel(None)
            view.setParent(None)
            view.deleteLater()
        driver.env.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    raise SystemExit(run_probe())
