"""Tier-2 WebEngine probe: replay mobile battles through the real mobile page.

Drives the genuine Mobile Reviews screen (mobile.html/mobile.js over a real
QWebChannel) the way a player does: Replay, watch the battle, click Defeat or
Catch. It checks the replay-commit protocol end to end:

* the click commits the battle once (a second click while saving does not),
  with its XP and its Psyshield Bash uses (Stantler -> Wyrdeer), and the page
  shows the result and the Next button;
* the reviews left on the page match the queue after every battle, and after
  pausing and resuming, although one battle can use several rounds of reviews;
* a battle that runs out of reviews offers no Catch or Defeat, and its reviews
  survive Pause & Save and Sync & Refresh until there are enough to finish it, also
  when Auto-resolve is on and the sync brings new reviews;
* a lost battle says that another attacker can try, if there is one, and saves nothing
  before Continue;
* the gender symbol of each Pokémon follows its name;
* the HP bars and numbers end on the HP of the simulated battle;
* the result may reach the page before the slot's ``{loading: true}`` reply
  (the harness runs queries synchronously) or after it (a real worker thread);
* a battle resolved behind the page's back is refused as stale: nothing is
  awarded twice and the page leaves the replay, then replays the queue again;
* Catch saves the catch and the uses; a failed commit saves nothing and lets
  the player click again;
* a rare wild Pokémon gets its entrance once, then the battle starts as usual;
* Auto-Battle and Always catch rare on the page are saved apart from the battle
  settings;
* Resolve All on its worker thread publishes to the live main Pokémon only
  after the commit, on the GUI thread, level-up stats included;
* Auto-Resolve All keeps the reviews of a battle that they can't finish, says so, and
  finishes the battle once there are more.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_mobile_replay
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: E402,F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

STANTLER = "STANTLER"
REPLAY_TIMEOUT = 60.0


def main() -> int:
    from PyQt6.QtCore import QTimer

    from harness.checks.probe_real_webengine import _run_javascript, _wait_until
    from harness.real_driver import RealDriver

    with tempfile.TemporaryDirectory(prefix="ankimon-mobile-replay-") as directory:
        driver = RealDriver(
            user_path=directory,
            first_encounter=False,
            webengine=True,
            require_webengine=True,
            settings_overrides={
                "audio.sounds": False,
                "audio.sound_effects": False,
                "battle.cards_per_round": 1,
                "battle.automatic_battle": 2,
                "gui.gif_in_collection": False,
            },
        )
        from Ankimon import background_ops
        from Ankimon.ankimon_items_web.shop_obj import SCREEN_MOBILE
        from Ankimon.functions import mobile_sync
        from Ankimon.functions.update_main_pokemon import update_main_pokemon
        from Ankimon.pyobj.ankimon_sync import setup_ankimon_sync_hooks
        from Ankimon.singletons import get_items_window
        from harness.fixtures import _species_data, seed_db

        services = driver.services
        db = services.db
        seed_db(
            {
                "main": {
                    "species": "Stantler",
                    "level": 30,
                    "individual_id": STANTLER,
                    "moves": ["Psyshield Bash"],
                },
            },
            db,
        )
        with db.pokemon_reward_transaction(STANTLER) as record:
            record.update(evo_condition=2, gift_id="probe")
        update_main_pokemon(services.main_pokemon)
        main = services.main_pokemon
        assert main.individual_id == STANTLER and main.evo_condition == 2, (
            main.evo_condition
        )

        # Every replay meets the same wild Snorlax that only Splashes back; the
        # real engine (seeded per battle) decides each Bash.
        wild = _species_data({"species": "Snorlax", "level": 12, "moves": ["splash"]})
        mobile_sync._generate_encounter = lambda *args, **kwargs: dict(wild)

        commits = []
        commit_replay_outcome = mobile_sync.commit_replay_outcome

        def counted_commit(*args, **kwargs):
            commits.append(kwargs.get("choice", args[0] if args else None))
            result = commit_replay_outcome(*args, **kwargs)
            order.append("replied")
            return result

        mobile_sync.commit_replay_outcome = counted_commit
        order = []

        next_review = [1760000000000]

        def queue(count):
            reviews = []
            for _ in range(count):
                next_review[0] += 1
                reviews.append(
                    {"id": next_review[0], "cid": 7, "ease": 3, "time": 900, "type": 1}
                )
            assert db.queue_mobile_battles(reviews) == count

        def queue_enough():
            """With fewer reviews a battle can stop before anyone faints."""
            waiting = db.get_pending_mobile_count()
            if waiting < 12:
                queue(12 - waiting)

        def saved():
            record = db.get_pokemon(STANTLER)
            return {
                "uses": record.get("evo_condition"),
                "xp": record["xp"],
                "pending": db.get_pending_mobile_count(),
                "history": len(db.get_mobile_history()),
            }

        window = get_items_window()
        window.load_screen(SCREEN_MOBILE)
        window.show()
        assert _wait_until(lambda: SCREEN_MOBILE in window.ready_screens), (
            "mobile page never loaded"
        )
        page = window.webview_mobile.page()
        bridge = window._mobile_bridge
        js = lambda script: _run_javascript(page, script)  # noqa: E731
        assert _wait_until(
            lambda: js("Boolean(typeof mobileBridge !== 'undefined' && mobileBridge)")
        ), "the page never connected to its QWebChannel bridge"

        def start_replay():
            js("startReplay(); true")
            wait_for_choices()

        def wait_for_choices():
            assert _wait_until(
                lambda: js(
                    """(() => {
                        const box = document.getElementById('replay-choice-controls');
                        const defeat = document.getElementById('replay-defeat-btn');
                        return Boolean(_replayRunning && box && !box.classList.contains('hidden')
                            && defeat && !defeat.disabled);
                    })()"""
                ),
                REPLAY_TIMEOUT,
            ), js("document.getElementById('narration-text')?.textContent")

        def click_defeat_twice():
            # A real click, then a second request in the same task: one commit.
            return js(
                """(() => {
                    document.getElementById('replay-defeat-btn').click();
                    chooseOutcome('defeat');
                    return true;
                })()"""
            )

        def wait_for_result():
            assert _wait_until(
                lambda: js(
                    """(() => {
                        const next = document.getElementById('replay-next-btn');
                        return Boolean(next && !next.classList.contains('hidden') && !next.disabled);
                    })()"""
                ),
                REPLAY_TIMEOUT,
            ), js("document.getElementById('narration-text')?.textContent")

        def dismiss_alerts():
            """Click OK on every notification the page raised; their text."""
            return js(
                """(() => {
                    const alerts = Array.from(document.querySelectorAll('dialog[data-kind="alert"]'));
                    const text = alerts.map(overlay => overlay.textContent).join(' | ');
                    alerts.forEach(overlay => overlay.querySelector('.modal-foot button').click());
                    return text;
                })()"""
            )

        def reviews_left():
            label = js("document.getElementById('replay-battle-counter').textContent")
            return int("".join(filter(str.isdigit, label)))

        def next_battle():
            queue_enough()
            if js("_replayRunning"):
                js("nextReplayBattle(); true")
                wait_for_choices()
            else:
                start_replay()

        def captured():
            return db.execute("SELECT COUNT(*) FROM captured_pokemon").fetchone()[0]

        def check_health():
            """The plates end on the HP of the real battle, down to the last point."""
            wild_mon = bridge._current_pending_outcome["enemy_pokemon"]
            wild_hp = [max(0, wild_mon.hp), wild_mon.max_hp]

            def plates():
                return js(
                    """(() => ['enemy', 'player'].map(side => {
                        const bar = document.getElementById(`replay-${side}-hp`);
                        const fill = parseFloat(getComputedStyle(bar, '::before').width);
                        return [document.getElementById(`replay-${side}-hp-text`).textContent,
                            [Number(bar.ariaValueNow), Number(bar.ariaValueMax)],
                            fill / bar.getBoundingClientRect().width];
                    }))()"""
                )

            def settled():
                return all(
                    (fill > 0) == (hp > 0) and (not hp or abs(fill - hp / most) < 0.03)
                    for _text, (hp, most), fill in plates()
                )

            name = js("document.querySelector('#replay-player-name .px-gift').textContent")
            assert name == "Gift Stantler", name  # In purple, for a gift
            assert _wait_until(settled), plates()
            (wild_text, wild, _), (text, mine, _) = plates()
            left = js("_currentReplayResult.turns.at(-1).comp_hp")
            assert wild == wild_hp and mine == [left, main.max_hp], (plates(), left)
            assert wild_text == "{}/{} HP".format(*wild), wild_text
            assert text == "HP {}/{}".format(*mine), text
            print(f"PASS: the replay ends on the real HP: {wild_text}, {text}")

            # A wild Pokémon that hits first and then faints still did its damage.
            js(
                """renderReplayBattle({..._currentReplayResult, turns: [
                    {..._currentReplayResult.turns.at(-1), comp_hp: 1, enemy_hp: 0}]}); true"""
            )
            wait_for_choices()
            assert _wait_until(settled), plates()
            assert [hp for _text, (hp, _most), _fill in plates()] == [0, 1], plates()
            print("PASS: damage taken in the last turn shows, down to 1 HP")

            # A shorter number must not move up beside a long name during a battle.
            jumps = js(
                """(() => {
                    const plate = document.querySelector('.player-side .battle-plate');
                    const height = hp => { setHp('player', hp, 1714); return plate.offsetHeight; };
                    return Array.from({length: 24}, (_, i) => 'm'.repeat(i + 1)).filter(name => {
                        document.getElementById('replay-player-name').textContent = name;
                        const full = height(1714);
                        return [857, 99, 1, 0].some(hp => height(hp) !== full);
                    });
                })()"""
            )
            assert jumps == [], jumps
            print("PASS: the plates keep their size during a battle")

        def check_genders():
            """♂ or ♀ is drawn right after the name, and nothing without a gender."""

            def drawn(gender):
                return js(
                    f"""(() => ['enemy', 'player'].map(side => {{
                        setGender(side, {gender!r});
                        const label = document.getElementById(`replay-${{side}}-gender`);
                        const icon = label.querySelector('svg');
                        const name = document.getElementById(`replay-${{side}}-name`);
                        return [icon?.getAttribute('aria-label') || '', label.offsetWidth,
                            icon ? icon.querySelector('use').getBBox().width : 0,
                            label.offsetLeft >= name.offsetLeft + name.offsetWidth];
                    }}))()"""
                )

            assert drawn("♂") == [["Male", 11, 11, True]] * 2, drawn("♂")
            assert drawn("♀") == [["Female", 11, 7, True]] * 2, drawn("♀")
            assert [side[:2] for side in drawn("")] == [["", 0]] * 2, drawn("")

            # Each side of a replay shows its own gender.
            shown = js(
                """(() => {
                    const result = _currentReplayResult;
                    renderReplayBattle({...result, enemy_gender: '♂', companion_gender: '♀'});
                    const labels = ['enemy', 'player'].map(side => document.querySelector(
                        `#replay-${side}-gender svg`)?.getAttribute('aria-label') || '');
                    renderReplayBattle(result);
                    return labels;
                })()"""
            )
            wait_for_choices()
            assert shown == ["Male", "Female"], shown
            print("PASS: the gender symbol follows each name")

        def check_committed(before, outcome):
            uses = sum(n for _, n in outcome["move_uses"].values())
            after = saved()
            assert after["uses"] == min(20, before["uses"] + uses), (
                before,
                after,
                outcome["move_uses"],
            )
            assert after["pending"] == before["pending"] - len(outcome["review_ids"]), (
                before,
                after,
            )
            assert after["xp"] > before["xp"] or outcome["battle_xp"] == 0, (
                before,
                after,
            )
            assert after["history"] == before["history"] + 1
            # A gift from a maintainer stays one, and Battle History knows it.
            assert db.get_pokemon(STANTLER)["gift_id"] == "probe"
            assert db.get_mobile_history(1)[0]["companion_gift"] is True
            assert reviews_left() == after["pending"], (reviews_left(), after)
            # The live main shows the committed count once the commit lands.
            assert services.main_pokemon.evo_condition == after["uses"], (
                services.main_pokemon.evo_condition
            )
            assert bridge._current_pending_outcome is None
            assert bridge._committing_replay is None
            narration = js("document.getElementById('narration-text').textContent")
            assert "defeated" in narration, narration
            return uses

        # 1. Harness QueryOps run synchronously: the result reaches the page
        #    before the slot's own {loading: true} reply.
        queue_enough()
        start_replay()
        outcome = bridge._current_pending_outcome
        before = saved()
        assert outcome["move_uses"], outcome  # the seeded battle lands Bash
        check_health()
        check_genders()
        order.clear()
        click_defeat_twice()
        wait_for_result()
        assert commits == ["defeat"], commits
        counted = check_committed(before, outcome)
        print(
            f"PASS: synchronous commit saved once: {counted} Bash uses, XP and history"
        )

        # A pause saves nothing more, and the next replay starts from the queue.
        queue_enough()
        paused = saved()
        js("pauseReplay(); true")
        start_replay()
        assert saved() == paused, (paused, saved())
        assert reviews_left() == paused["pending"], (reviews_left(), paused)
        print(
            f"PASS: a resumed replay starts from the {paused['pending']} reviews left"
        )

        # A lost battle is over only after Continue.
        page_text = "document.getElementById('narration-text').textContent"
        page_detail = "document.getElementById('narration-detail').textContent"
        lose = """renderReplayBattle({..._currentReplayResult, turns: [
            {..._currentReplayResult.turns.at(-1), comp_hp: 0, enemy_hp: 1}]}); true"""
        js(lose)
        wait_for_choices()
        assert "fainted" in js(page_text)
        assert js(page_detail) == "Continue ends the battle and uses up its reviews."
        js(
            """(() => {
                const card = document.querySelector('.replay-member-card');
                card.after(card.cloneNode(true));
                return true;
            })()"""
        )
        js(lose)
        wait_for_choices()
        assert js(page_detail).startswith("Another attacker can still try.")
        js("document.querySelectorAll('.replay-member-card')[1].remove(); true")
        assert saved() == paused, (paused, saved())
        print(
            "PASS: a lost battle says what Continue does, and saves nothing before it"
        )

        # The reviews run out before anyone faints. Nothing is saved, so the player
        # can pause and sync, and finish the same battle later (#1306).
        js("pauseReplay(); true")
        services.settings.set("mobile.resolution_mode", "auto")
        mobile_sync.dismiss_mobile_reviews(db)
        queue(1)
        waiting = saved()
        js("startReplay(); true")
        assert _wait_until(
            lambda: "still standing" in (js(page_text) or ""), REPLAY_TIMEOUT
        ), js(page_text)
        assert js(
            "document.getElementById('replay-choice-controls').classList.contains('hidden')"
        ), "an unfinished battle can be caught or defeated"
        # The team has nobody else, so the page doesn't suggest another attacker.
        advice = js(page_detail)
        assert "AnkiWeb" in advice and "attacker" not in advice, advice
        unfinished = bridge._current_pending_outcome["enemy_pokemon"]
        assert unfinished.hp > 0 and reviews_left() == 1
        js("chooseOutcome('defeat'); true")
        assert _wait_until(lambda: js("_replayCommit === null"))
        assert "still waiting" in dismiss_alerts()
        js("document.querySelector('.command.pause .px-name').click(); true")
        shows_queue = (
            "document.getElementById('state-pending').classList.contains('active')"
        )
        assert _wait_until(lambda: js(shows_queue)), js("document.body.innerText")
        js("document.getElementById('sync-btn').click(); true")
        assert _wait_until(lambda: js("_syncing === false"))
        dismiss_alerts()
        assert js(shows_queue) and saved() == waiting, (waiting, saved())

        # The next sync brings more reviews. Auto-resolve must not finish the battle
        # with them (#1443).
        phone = [
            (next_review[0] + n, 7, 3, 900, 1)
            for n in range(1, 13 - waiting["pending"])
        ]
        next_review[0] = phone[-1][0]
        col = services.col
        services.col = SimpleNamespace(
            db=SimpleNamespace(
                all=lambda *args: phone,
                scalar=lambda *args: next_review[0],
                list=lambda *args: [],
            )
        )
        try:
            setup_ankimon_sync_hooks(services.settings, services.logger)()
            assert _wait_until(
                lambda: db.get_pending_mobile_count() != waiting["pending"]
            )
        finally:
            services.col = col
        synced = {**waiting, "pending": waiting["pending"] + len(phone)}
        assert saved() == synced, (synced, saved())
        services.settings.set("mobile.resolution_mode", "manual")
        start_replay()
        outcome = bridge._current_pending_outcome
        assert outcome["enemy_pokemon"].name == unfinished.name
        assert outcome["enemy_pokemon"].level == unfinished.level
        before = saved()
        click_defeat_twice()
        wait_for_result()
        check_committed(before, outcome)
        print("PASS: an unfinished battle keeps its reviews through a pause and syncs")

        # 2. A real worker thread: the reply arrives first, the result later.
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mobile-commit")
        run_query = background_ops.run_query

        def threaded_run_query(task, success, failure):
            future = pool.submit(task)
            order.append("queued")
            poll = QTimer()

            def deliver():
                if not future.done():
                    return
                poll.stop()
                order.append("delivered")
                try:
                    result = future.result()
                except Exception as error:
                    failure(error)
                else:
                    success(result)

            poll.timeout.connect(deliver)
            poll.start(10)
            pending_polls.append(poll)

        pending_polls = []
        background_ops.run_query = threaded_run_query
        try:
            next_battle()
            outcome = bridge._current_pending_outcome
            before = saved()
            order.clear()
            commits.clear()
            click_defeat_twice()
            wait_for_result()
            assert commits == ["defeat"], commits
            assert order == ["queued", "replied", "delivered"], order
            counted = check_committed(before, outcome)
            print(
                f"PASS: worker-thread commit reported after commit: {counted} Bash uses"
            )
        finally:
            background_ops.run_query = run_query
            pool.shutdown(wait=True)

        # 3. The battle on screen is resolved behind the page's back (another
        #    replay, a bulk run): the click is refused and nothing is awarded.
        next_battle()
        outcome = bridge._current_pending_outcome
        placeholders = ",".join("?" for _ in outcome["review_ids"])
        db.execute(
            f"UPDATE pending_mobile_battles SET resolved = 1 WHERE id IN ({placeholders})",
            list(outcome["review_ids"]),
        ).close()
        db._get_connection().commit()
        before = saved()
        click_defeat_twice()
        assert _wait_until(
            lambda: js("_replayRunning === false && _replayCommit === null")
        ), "the page stayed in the stale replay"
        assert saved() == before, (before, saved())
        assert services.main_pokemon.evo_condition == before["uses"]
        assert (
            bridge._current_pending_outcome is None
            and bridge._committing_replay is None
        )
        assert "no longer pending" in dismiss_alerts()
        print("PASS: a stale replay is refused, awards nothing and leaves the replay")

        # 4. The page recovers: a fresh replay of what is left, caught this time.
        assert _wait_until(
            lambda: (
                js(
                    "document.getElementById('state-replay').classList.contains('active')"
                )
                is False
            )
        ), "the page never returned from the replay"
        next_battle()
        outcome = bridge._current_pending_outcome
        before = saved()
        caught_before = captured()
        commits.clear()
        js(
            """(() => {
                document.getElementById('replay-catch-btn').click();
                chooseOutcome('catch');
                return true;
            })()"""
        )
        wait_for_result()
        assert commits == ["catch"], commits
        uses = sum(n for _, n in outcome["move_uses"].values())
        after = saved()
        assert captured() == caught_before + 1
        assert after["uses"] == min(20, before["uses"] + uses), (before, after)
        assert after["xp"] == before["xp"], (before, after)
        assert after["pending"] == before["pending"] - len(outcome["review_ids"])
        assert after["history"] == before["history"] + 1
        assert services.main_pokemon.evo_condition == after["uses"]
        narration = js("document.getElementById('narration-text').textContent")
        assert "caught" in narration, narration
        print(
            f"PASS: the page recovers; a caught replay saves the catch and {uses} Bash uses"
        )

        # 5. A commit that fails (nothing saved) lets the player try again.
        next_battle()
        outcome = bridge._current_pending_outcome
        before = saved()
        commit_uses = mobile_sync._commit_move_uses
        failures = []

        def fail_once(*args, **kwargs):
            if not failures:
                failures.append(True)
                raise RuntimeError("injected commit failure")
            return commit_uses(*args, **kwargs)

        mobile_sync._commit_move_uses = fail_once
        try:
            commits.clear()
            js("document.getElementById('replay-defeat-btn').click(); true")
            assert _wait_until(lambda: js("_replayCommit === null")), (
                "the failed commit never reported"
            )
            assert "injected commit failure" in dismiss_alerts()
            assert saved() == before, (before, saved())
            assert bridge._current_pending_outcome is outcome
            assert bridge._committing_replay is None
            state = js(
                """(() => ({
                    running: _replayRunning,
                    defeat: document.getElementById('replay-defeat-btn').disabled,
                    catch: document.getElementById('replay-catch-btn').disabled,
                    choices: !document.getElementById('replay-choice-controls').classList.contains('hidden'),
                }))()"""
            )
            assert state == {
                "running": True,
                "defeat": False,
                "catch": False,
                "choices": True,
            }, state
            click_defeat_twice()
            wait_for_result()
        finally:
            mobile_sync._commit_move_uses = commit_uses
        assert commits == ["defeat", "defeat"], commits
        counted = check_committed(before, outcome)
        print(
            f"PASS: a failed commit saves nothing, re-enables the choice and retries once ({counted} uses)"
        )

        # A Legendary makes an entrance, once, before the battle starts by itself.
        queue_enough()
        rare_wild = _species_data(
            {"species": "Mewtwo", "level": 5, "moves": ["splash"]}
        )
        rare_wild["tier"] = "Legendary"
        generate = mobile_sync._generate_encounter
        mobile_sync._generate_encounter = lambda *args, **kwargs: dict(rare_wild)
        try:
            js("pauseReplay(); true")
            js("startReplay(); true")
            scene = "document.querySelector('.battle-scene').classList"
            assert _wait_until(lambda: js(f"{scene}.contains('rare-charge')")), (
                "a Legendary appeared without its entrance"
            )
            assert _wait_until(lambda: js(f"{scene}.contains('rare-burst')"))
            assert js("document.getElementById('rare-banner').textContent") == (
                "Legendary"
            )
            wait_for_choices()
            assert js("document.getElementById('rare-banner').hidden") is True

            # The third entrance uncovers the hidden menu once its battle is over.
            settings = services.settings
            assert settings.get("mobile.entrances_seen") == 1
            settings.set("mobile.entrances_seen", 2)
            js("pauseReplay(); true")
            js("startReplay(); true")
            wait_for_choices()
            click_defeat_twice()
            opened = "document.getElementById('{}-modal').open"
            assert _wait_until(lambda: js(opened.format("entrances"))), "no menu"
            row = "[...document.querySelectorAll('#entrance-list .px-name')]"
            js(f"{row}.find(r => r.textContent === 'Legendary').click(); true")
            assert _wait_until(
                lambda: settings.get("mobile.entrances_off") == ["Legendary"]
            )

            # Diancie hides at the end of the list and comes with a badge.
            from Ankimon.functions.badges_functions import (
                DIANCIE_BADGE,
                get_achieved_badges,
            )

            assert DIANCIE_BADGE not in get_achieved_badges()
            assert js(f"{row}.at(-1).textContent") == "???"
            js(f"{row}.at(-1).click(); true")
            assert _wait_until(lambda: DIANCIE_BADGE in get_achieved_badges())
            assert js(opened.format("secret"))
            assert "You have found the Diancie" in js(
                "document.getElementById('secret-text').textContent"
            )
            assert settings.get("mobile.entrances_off") == ["Legendary"]
            js(
                "document.querySelectorAll('dialog[open]').forEach(d => d.close()); true"
            )

            # A Diancie as the third entrance finds both at once. The message is the
            # pop-up in sight, so it has to be the one that takes the click.
            js("noteDiscovery({menu: true, diancie: true}); showDiscovery(); true")
            assert _wait_until(lambda: js(opened.format("secret")))
            assert js(opened.format("entrances"))
            assert js(
                "(() => { const b = document.querySelector('#secret-modal .px-button'),"
                " r = b.getBoundingClientRect(); return b.contains(document"
                ".elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })()"
            ), "the Diancie message cannot be clicked"
            js(
                "document.querySelectorAll('dialog[open]').forEach(d => d.close()); true"
            )

            # Turned off, the next Legendary simply appears.
            queue_enough()
            js("pauseReplay(); true")
            js("startReplay(); true")
            wait_for_choices()
            assert bridge._current_pending_outcome is not None
            assert not js(f"{scene}.contains('rare-charge')")
            assert settings.get("mobile.entrances_seen") == 3
            js("pauseReplay(); true")
        finally:
            mobile_sync._generate_encounter = generate
        print("PASS: a Legendary makes its entrance, then battles as usual")
        print("PASS: the third entrance uncovers the menu, and Diancie gives a badge")

        # The page's two Auto-Resolve settings never touch the battle settings.
        settings = services.settings
        battle = {
            key: settings.get(key)
            for key in ("battle.automatic_battle", "battle.auto_catch_legendary")
        }
        assert battle["battle.automatic_battle"] == 2, battle
        assert settings.get("mobile.automatic_battle") is None
        js("pauseReplay(); true")
        if db.get_pending_mobile_count() == 0:
            queue(4)
            js("loadStatus(); true")
        assert _wait_until(
            lambda: js("document.getElementById('auto-battle').value === '2'")
        ), "the page does not follow the battle setting until it has its own"
        js("document.querySelector('#auto-battle-row .next').click(); true")
        assert _wait_until(lambda: settings.get("mobile.automatic_battle") == 3)
        js("document.getElementById('catch-rare').click(); true")
        assert _wait_until(lambda: settings.get("mobile.auto_catch_rare") is False)
        assert {key: settings.get(key) for key in battle} == battle
        assert _wait_until(
            lambda: js(
                "document.getElementById('auto-battle').value === '3' && "
                "document.getElementById('catch-rare').getAttribute('aria-checked') === 'false'"
            )
        ), "the page forgot its own settings"
        settings.set("mobile.automatic_battle", None)
        settings.set("mobile.auto_catch_rare", None)
        print("PASS: the page keeps its own Auto-Battle and rare-catch settings")

        # 6. Resolve All on its worker thread: rewards and uses reach the live
        #    main Pokémon only after the commit, on the GUI thread, and its
        #    level-up stats reach the battle in progress.
        from Ankimon import battle_loop
        from Ankimon.functions import condition_evolutions
        from Ankimon.poke_engine_hooks import prepare_battle_state
        from Ankimon.functions.pokemon_functions import find_experience_for_level

        js("pauseReplay(); true")
        queue(6)
        main = services.main_pokemon
        threshold = int(find_experience_for_level(main.growth_rate, main.level, False))
        with db.pokemon_reward_transaction(STANTLER) as record:
            record["xp"] = threshold
        main.xp = threshold
        battle_loop._state.new_state = prepare_battle_state(
            main, services.enemy_pokemon, None, 1
        )
        before = saved()
        level_before = main.level
        refreshes = []
        refresh_live_move_uses = condition_evolutions.refresh_live_move_uses

        def observed_refresh(*args, **kwargs):
            refreshes.append(threading.current_thread() is threading.main_thread())
            return refresh_live_move_uses(*args, **kwargs)

        condition_evolutions.refresh_live_move_uses = observed_refresh
        try:
            bridge.startBulkResolve()
            assert _wait_until(lambda: bool(refreshes), REPLAY_TIMEOUT), (
                "the bulk run never published"
            )
        finally:
            condition_evolutions.refresh_live_move_uses = refresh_live_move_uses
        assert refreshes == [True], refreshes
        after = saved()
        # A last battle that ran out of reviews keeps them.
        assert after["history"] > before["history"], (before, after)
        assert after["pending"] < before["pending"], (before, after)
        assert after["uses"] > before["uses"], (before, after)
        # Published from the committed record before anything reloads it.
        assert main.evo_condition == after["uses"], (main.evo_condition, after)
        assert main.level == db.get_pokemon(STANTLER)["level"] > level_before
        engine = battle_loop._state.new_state
        assert engine._ankimon_main_stats == dict(main.stats), (
            engine._ankimon_main_stats,
            main.stats,
        )
        assert engine.user.active.maxhp == main.max_hp, (
            engine.user.active.maxhp,
            main.max_hp,
        )
        assert _wait_until(
            lambda: bridge.getBulkResolveProgress()["done"], REPLAY_TIMEOUT
        )
        progress = bridge.getBulkResolveProgress()
        assert progress["error"] is None
        assert progress["unfinished_reviews"] == after["pending"], (progress, after)
        print(
            f"PASS: Resolve All on a worker published {after['uses'] - before['uses']} uses "
            f"and level {main.level} on the GUI thread after commit"
        )

        # 7. Undo is available even with an empty queue. The same control must
        # leave the game alone on cancel and refresh live state on confirmation.
        confirmations = []
        choose = services.ui.choose_sync

        def confirm(title, message, options):
            confirmations.append((title, message, options))
            return None if len(confirmations) == 1 else 0

        services.ui.choose_sync = confirm
        try:
            js("loadStatus(); true")
            available = "!!document.getElementById('undo-mobile').offsetWidth"
            assert _wait_until(lambda: js(available)), js("document.body.innerText")
            click = "document.getElementById('undo-mobile').click(); true"
            js(click)
            assert _wait_until(
                lambda: (
                    confirmations
                    and js("!document.getElementById('undo-mobile').disabled")
                )
            )
            assert saved() == after and main.level == level_before + 1
            js(click)
            assert _wait_until(lambda: len(confirmations) == 2 and not js(available)), (
                dismiss_alerts()
            )
            assert (
                "scheduling" in confirmations[0][1]
                and confirmations[0] == confirmations[1]
            )
            assert saved() == before, (saved(), before)
            assert main.level == level_before and main.evo_condition == before["uses"]
            assert engine._ankimon_main_stats == dict(main.stats)
            assert engine.user.active.maxhp == main.max_hp
        finally:
            services.ui.choose_sync = choose
        print(
            "PASS: cancelling preserves the reward and Undo restores the queue, history and battle"
        )

        # 8. The player's own Auto-Resolve All on Manual: a battle that its reviews
        #    can't finish stays in the queue. It used to escape with all of them (#1443).
        def auto_resolve_all():
            js("loadStatus(); true")
            pending = db.get_pending_mobile_count()
            assert _wait_until(
                lambda: js("_currentMobileStatus.pending_count") == pending
            )
            js("resolveAll(); true")
            assert _wait_until(lambda: js("!!document.querySelector('dialog[open]')"))
            js(
                "[...document.querySelectorAll('dialog[open] button')]"
                ".find(b => b.textContent === 'Auto-Resolve All').click(); true"
            )
            assert _wait_until(lambda: js("byId('summary-modal').open"), REPLAY_TIMEOUT)
            text = js("byId('summary-text').textContent")
            js("closeSummaryModal(); true")
            return text

        assert services.settings.get("mobile.resolution_mode") == "manual"
        mobile_sync.dismiss_mobile_reviews(db)
        queue(1)
        waiting = saved()
        text = auto_resolve_all()
        assert text == (
            "The first battle isn’t over, so its 1 review stays in the queue."
        ), text
        assert saved() == waiting, (waiting, saved())
        queue_enough()
        text = auto_resolve_all()
        assert text.startswith("These rewards are now in your game."), text
        after = saved()
        assert after["history"] > waiting["history"] and after["pending"] < 12, after
        assert "escaped" not in {row["outcome"] for row in db.get_mobile_history()}
        print("PASS: Auto-Resolve All keeps the reviews of a battle it can't finish")

        mobile_sync.commit_replay_outcome = commit_replay_outcome
        window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
