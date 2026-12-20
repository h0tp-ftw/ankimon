"""Daily resets follow the scheduler, including mobile previews and payouts."""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.driver import Driver
from harness.fixtures import _species_data


def main():
    d = Driver(
        clock_start=datetime(2026, 6, 16, 23, 59),
        first_encounter=False,
        seed={"main": {"species": "Pikachu", "level": 25}},
        settings_overrides={
            "trainer.cash": 500,
            "trainer.cash_reward_interval": 1,
            "trainer.cash_reward_amount": 40,
            "trainer.cash_earned_today": 400,
            "trainer.last_cash_reward_date": "2026-06-16",
            "trainer.mobile_cash_earned_today": 380,
            "trainer.last_mobile_cash_reward_date": "2026-06-16",
        },
    )
    from Ankimon.functions import mobile_sync
    from Ankimon.study_day import study_day_key, study_day_start

    s = d.services
    db, settings = s.db, s.settings
    assert study_day_key() == "2026-06-16"  # No open collection.
    sched = SimpleNamespace(day_cutoff=int(datetime(2026, 6, 17, 4).timestamp()))
    s.col = SimpleNamespace(sched=sched, db=SimpleNamespace(scalar=lambda *_: 1))
    s.tracker.streak_days = [[date(2026, 6, 16), 7]]
    d.set_enemy(species="Snorlax", level=80, moves=["splash"])
    d.advance_time(minutes=2)
    assert not [e for e in d.answer() if e["type"] == "error"]
    assert settings.get("trainer.cash") == 500
    assert s.tracker.streak_days == [[date(2026, 6, 16), 7]]

    # Exercise a nonempty preview and a real bulk commit against the same save.
    player = s.main_pokemon
    wild = _species_data({"species": "Snorlax", "level": 80, "moves": ["splash"]})

    def preview_cash():
        with (
            patch.object(s.tracker, "get_total_reviews", side_effect=AssertionError),
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            estimate = pool.submit(
                mobile_sync.run_mobile_battles,
                commit=False,
                db=db,
                settings_obj=settings,
                tracker=s.tracker,
                trainer_card=None,
                main_pokemon=player,
                day_cutoff=sched.day_cutoff,
                review_count=1,
            ).result(timeout=10)
            return estimate["cash"]

    db.queue_mobile_battles([{"id": 501, "cid": 7, "ease": 3, "time": 900, "type": 1}])
    with patch.object(mobile_sync, "_generate_encounter", return_value=wild):
        assert preview_cash() == 20
        assert settings.get("trainer.mobile_cash_earned_today") == 380
        result = mobile_sync.resolve_all(
            db, settings, None, None, player, day_cutoff=sched.day_cutoff
        )
        assert result["cash_gained"] == 20
        assert settings.get("trainer.mobile_cash_earned_today") == 400

        db.queue_mobile_battles(
            [{"id": 502, "cid": 8, "ease": 3, "time": 900, "type": 1}]
        )
        replay = mobile_sync.resolve_next(
            player.individual_id,
            db,
            settings,
            None,
            None,
            player,
            day_cutoff=sched.day_cutoff,
        )["current_pending_outcome"]

        # Anki advances the cutoff between replay preview and commit. Neither a
        # fresh estimate nor a rolled-back bulk save should reset the old cap.
        d.advance_time(hours=3, minutes=59)
        sched.day_cutoff = int(datetime(2026, 6, 18, 4).timestamp())
        assert preview_cash() == 40
        assert settings.get("trainer.mobile_cash_earned_today") == 400
        with patch.object(db, "mark_mobile_battle_resolved", side_effect=OSError):
            try:
                mobile_sync.resolve_all(
                    db, settings, None, None, player, day_cutoff=sched.day_cutoff
                )
            except OSError:
                pass
            else:
                raise AssertionError("expected the injected save failure")
        assert db.get_pending_mobile_count() == 1
        assert settings.get("trainer.last_mobile_cash_reward_date") == "2026-06-16"
        assert settings.get("trainer.mobile_cash_earned_today") == 400

    result = mobile_sync.commit_replay_outcome(
        "defeat", replay, db, settings, None, player
    )
    assert result["cash_gained"] == 40
    assert settings.get("trainer.mobile_cash_earned_today") == 40
    assert settings.get("trainer.last_mobile_cash_reward_date") == "2026-06-17"
    assert not [e for e in d.answer() if e["type"] == "error"]
    assert settings.get("trainer.cash_earned_today") == 40
    assert settings.get("trainer.cash") == 600
    assert s.tracker.streak_days == [[date(2026, 6, 17), 8]]

    if hasattr(time, "tzset"):
        # This probe runs in its own process. Both days have midnight cutoffs.
        os.environ["TZ"] = "Australia/Melbourne"
        time.tzset()
        for month, day, hours in [(10, 4, 23), (4, 5, 25)]:
            cutoff = int(datetime(2026, month, day + 1).timestamp())
            start = study_day_start(cutoff)
            assert start == datetime(2026, month, day)
            assert cutoff - start.timestamp() == hours * 3600
    print("probe_study_day: OK")


if __name__ == "__main__":
    main()
