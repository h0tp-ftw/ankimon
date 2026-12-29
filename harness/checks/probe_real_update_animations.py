"""Every update animation can be seen, in every window and without sprites.

Run with python -m harness.checks.probe_real_update_animations [section or name ...]. An install
is held at its start, where a download often has no percentage yet, and the page is
compared with the same page without an animation. An animation may step aside for a
text, but a player who updates always gets one.
"""

import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from harness.checks.probe_real_update_prompt import ThreadedQueryOp
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

# The panels stand side by side from 536 on, and beside the menu from 761 on. Just
# above those they are at their narrowest.
SIZES = ((420, 640), (560, 720), (600, 720), (800, 720), (1180, 720))
SIZES_WITHOUT_SPRITES = ((420, 640), (1180, 720))
FEWEST = 40  # Pixels that differ. The smallest animation has more than 250.
PROMPTS = {
    "stable": ("release", "2.9"),
    "experimental": ("release", "2.9.0-E"),
    "pre-release": ("branch", "main"),
    "developer": ("branch", "feat/hats"),
}


def with_icons(addon_dir, folder):
    """The add-on for the page, with stand-ins for the pictures of the dialogue box.

    CI has no sprites. The box looks different without these, and an animation that
    hangs in it has another place then.
    """
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QImage

    if (addon_dir / "user_files" / "sprites" / "items").is_dir():
        return addon_dir
    copy = folder / "addon-with-icons"
    icons = copy / "user_files" / "sprites" / "items"
    icons.mkdir(parents=True)
    for part in addon_dir.iterdir():
        if part.name != "user_files":
            link = copy / part.name
            try:
                link.symlink_to(part)
            except OSError:
                # Windows without developer mode: no symlinks. A copy works
                # the same for the page, it is only slower to build.
                if part.is_dir():
                    shutil.copytree(part, link)
                else:
                    shutil.copy2(part, link)
    picture = QImage(30, 30, QImage.Format.Format_RGB32)
    picture.fill(Qt.GlobalColor.gray)
    script = "ankimon_manager_web/update_manager/update_manager.js"
    source = (addon_dir / script).read_text(encoding="utf-8")
    names = source[source.index("const VIEW_ICONS = {") :].split("}")[0]
    for name in re.findall(r": '([\w-]+)'", names):
        assert picture.save(str(icons / f"{name}.png"))
    return copy


def main(names):
    session = start_real_session(webengine=True, require_webengine=True)
    from PyQt6.QtCore import QCoreApplication, QEvent, QRect, Qt
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtTest import QTest

    from Ankimon.ankimon_items_web.shop_obj import SCREEN_UPDATE
    from Ankimon.pyobj import update_manager as updater, update_manager_web as web
    from Ankimon.singletons import get_items_window

    addon = Path(session.user_path) / "test-addon"
    addon.mkdir()
    manifest = addon / "manifest.json"
    manifest.write_text(json.dumps({"version": "2.7.1-E"}), encoding="utf-8")

    def release(tag, day):
        date = f"2026-12-{day}T11:04:59Z"
        return {"tag_name": tag, "zipball_url": tag, "published_at": date}

    answers = {
        "releases?per_page=100": [
            release("2.9.0-E", 24),
            release("2.9", 24),
            release("2.7.1-E", 23),
        ],
        "branches/main": {"commit": {"sha": "b" * 40}},
        "branches/feat%2Fhats": {"commit": {"sha": "c" * 40}},
        "tags?per_page=100": [],
        "pulls?state=open&per_page=100": [],
        "branches": [{"name": "main"}, {"name": "feat/hats"}],
    }
    window = get_items_window()
    window.addon_dir = with_icons(window.addon_dir, Path(session.user_path))
    view, bridge = window.webview_update, window.update_bridge
    page = view.page()
    visible = bytes(shade > 10 for shade in range(256))
    session.services.db.set_user_data("hide_developer_warning", 1)

    def js(script):
        return _run_javascript(page, script, timeout_ms=60_000)

    def wait(condition):
        assert _wait_until(lambda: js(condition), 60), (
            condition,
            js("document.body.innerText")[:400],
        )

    def picture():
        """The page, and where its arrow and bar are, which move anyway."""
        boxes = js("""['#pair-arrow', '#update-progress'].map((name) => {
            const box = document.querySelector(name).getBoundingClientRect();
            return [box.x - 6, box.y - 6, box.width + 12, box.height + 12].map(Math.round);
        })""")
        image = view.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
        return image, [QRect(*map(int, box)) for box in boxes]

    def pictures(sizes, plain):
        found = {}
        for width, height in sizes:
            window.resize(width, height)
            wait(f"innerWidth === {width} && innerHeight === {height}")
            QTest.qWait(120)
            at = f"{width}x{height}"
            found[at] = picture()
            # In an older browser, a single picture can show the page as it was before the
            # window changed, or leave out a canvas.
            if plain:
                if differing(found[at], plain[at]) < FEWEST:
                    QTest.qWait(400)
                    found[at] = picture()
                continue
            for _ in range(10):
                QTest.qWait(150)
                before, found[at] = found[at], picture()
                if differing(found[at], before) < FEWEST:
                    break
        window.resize(1180, 720)
        return found

    def differing(one, other):
        """How many pixels anyone could tell apart, outside the arrow and the bar.

        A layer behind a text already changes its edges a little. That doesn't count.
        """
        image = one[0].copy()
        painter = QPainter(image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
        painter.drawImage(0, 0, other[0])
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        for box in one[1] + other[1]:
            painter.fillRect(box, Qt.GlobalColor.black)
        painter.end()
        image = image.convertToFormat(QImage.Format.Format_Grayscale8)
        bits = image.constBits()
        bits.setsize(image.sizeInBytes())
        values, line = bytes(bits).translate(visible), image.bytesPerLine()
        # What fills up a line in memory isn't part of the picture.
        return sum(
            sum(values[start : start + image.width()])
            for start in range(0, len(values), line)
        )

    def start_query(operation, *args, **options):
        """An install begins and stays there, as with a slow connection."""
        return operation == "install" or real_start(operation, *args, **options)

    real_start = bridge._start_query
    gone = []
    with (
        patch.object(web, "QueryOp", ThreadedQueryOp),
        patch.object(updater, "addon_dir", addon),
        patch.object(web, "manifest_path", manifest),
        patch.object(updater, "_api_get", side_effect=lambda path: answers.get(path)),
        patch.object(bridge, "_start_query", side_effect=start_query),
    ):
        window.resize(1180, 720)
        window.load_screen(SCREEN_UPDATE)
        window.show()
        assert _wait_until(lambda: SCREEN_UPDATE in window.ready_screens, 60)
        # The stand-ins are there, too: the box has the room that it has for a player.
        wait("document.querySelector('#update-dialogue img').naturalWidth > 0")
        js("""(() => {
            const receive = window.onUpdateData;
            window.onUpdateData = (data) => receive(window.updateData = data);
            // The sparkle and the arrow move on every page.
            document.head.append(Object.assign(document.createElement('style'), {
                textContent: '.px-alert { visibility: hidden !important; } #pair-arrow { animation: none !important; }',
            }));
            window.problems = [];
            const report = console.error;
            console.error = (...parts) => { problems.push(parts.join(' ')); report(...parts); };
        })()""")
        for section in web._ANIMATION_SECTIONS:
            mine = [
                name
                for name, places in web._ANIMATIONS.items()
                if places[0] == section and (not names or {name, section} & names)
            ]
            if not mine:
                continue
            source_type, source = PROMPTS.get(section, ("release", ""))
            updater.get_update_state_path().unlink(missing_ok=True)
            if source_type == "branch":
                updater.save_update_state("branch", source, "a" * 40)
            js("window.updateData = null")
            js("window.refreshUpdateManager()")
            wait("Boolean(window.updateData)")

            def click(name, value):
                js(f"document.querySelector('[data-{name}=\"{value}\"]').click()")

            def receive(**data):
                js(
                    f"window.onUpdateData({{ ...window.updateData, ...{json.dumps(data)} }})"
                )

            def seen_with(animations, sizes, plain=None):
                """The page of an install that has just begun, as for a player."""
                click("tab", "releases" if section == "sprites" else "sprites")
                receive(animations=animations)
                if section in ("sprites", "developer"):
                    click("tab", section)
                    if section == "developer":
                        click("developer-view", "current")
                else:
                    click("tab", "releases")
                    click("release-view", section)
                # As from a pop-up: the install begins before the animation is loaded.
                if section == "sprites":
                    js(
                        "window.onUpdateOperation({ kind: 'sprites-install', busy: true })"
                    )
                else:
                    bridge._animations = animations
                    bridge.install_from_prompt(source_type, source, None, None)
                    wait(
                        "document.querySelector('#update-detail').textContent === 'Downloading'"
                    )
                for name in animations.values():
                    wait(f"Boolean(window.updateAnimations[{json.dumps(name)}])")
                QTest.qWait(500)
                found = pictures(sizes, plain)
                assert not js("window.problems"), (animations, js("window.problems"))
                if section == "sprites":
                    js("window.onSpritesFinished({ success: false, message: '' })")
                    js(
                        "window.onUpdateOperation({ kind: 'sprites-install', busy: false })"
                    )
                else:
                    js(
                        "window.onUpdateFinished({ success: false, message: 'Stopped' })"
                    )
                return found

            for sprites, sizes in ((True, SIZES), (False, SIZES_WITHOUT_SPRITES)):
                window._apply_sprite_visibility(sprites)
                plain = seen_with({}, sizes)
                # Nothing else on the page changes in the meantime, or it would count.
                again = seen_with({}, sizes)
                moved = [
                    at for at in plain if differing(again[at], plain[at]) >= FEWEST
                ]
                assert not moved, (section, "the page changes by itself at", moved)
                for name in mine:
                    for at, now in seen_with({section: name}, sizes, plain).items():
                        if differing(now, plain[at]) < FEWEST:
                            gone.append(
                                f"{name} at {at}"
                                + ("" if sprites else " without sprites")
                            )
        updater.resume_sounds_after_update()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not gone, "nothing shows during an install:\n  " + "\n  ".join(gone)
    print("probe_real_update_animations: OK", *sorted(names))


if __name__ == "__main__":
    if sys.argv[1:]:
        main(set(sys.argv[1:]))
    else:
        # Two at a time: a section takes up to a minute, and more would be too much for CI.
        command = [sys.executable, "-m", "harness.checks.probe_real_update_animations"]
        with ThreadPoolExecutor(2) as pool:
            results = pool.map(
                lambda section: subprocess.run([*command, section]).returncode,
                (
                    "developer",
                    *(name for name in PROMPTS if name != "developer"),
                    "sprites",
                ),
            )
            sys.exit(any(list(results)))
