"""Regression tests for Monthly Challenge tags and PC filtering (#1206)."""

import json
from pathlib import Path
from unittest.mock import Mock

from Ankimon.ankimon_pc_web import pc_data
from Ankimon.functions.monthly_challenges import (
    KNOWN_MONTHLY_CHALLENGES,
    monthly_challenge_tag,
    normalize_monthly_challenge,
)
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.pokemon_obj import PokemonObject
from Ankimon.services import services


def test_known_monthly_challenges_match_assets_json():
    assets_path = (
        Path(__file__).resolve().parent.parent
        / "assets"
        / "challenges"
        / "monthly_challenges.json"
    )
    data = json.loads(assets_path.read_text(encoding="utf-8"))
    expected = {
        entry["pokemon"]["individual_id"]: entry["month"]
        for entry in data
        if entry.get("pokemon", {}).get("individual_id") and entry.get("month")
    }
    assert expected == KNOWN_MONTHLY_CHALLENGES


def test_normalize_and_monthly_challenge_tag():
    assert normalize_monthly_challenge("December 2026") == "December 2026"
    assert normalize_monthly_challenge("1") is True
    assert normalize_monthly_challenge("true") is True
    assert normalize_monthly_challenge(1) is True
    assert normalize_monthly_challenge(True) is True
    assert normalize_monthly_challenge("0") is None
    assert normalize_monthly_challenge("false") is None
    assert normalize_monthly_challenge(0) is None
    assert normalize_monthly_challenge(False) is None
    assert normalize_monthly_challenge("   ") is None
    assert normalize_monthly_challenge(None) is None

    known_id, known_month = next(iter(KNOWN_MONTHLY_CHALLENGES.items()))
    assert monthly_challenge_tag(known_id, True) == known_month
    assert monthly_challenge_tag("unknown-id", True, "May 2026") == "May 2026"
    assert monthly_challenge_tag("unknown-id", "Custom Month", "May 2026") == "Custom Month"
    assert monthly_challenge_tag("unknown-id", True) is True
    assert monthly_challenge_tag("unknown-id", None) is None


def test_db_backfill_carry_and_pc_filter(tmp_path, monkeypatch):
    known_id, known_month = next(iter(KNOWN_MONTHLY_CHALLENGES.items()))
    db = AnkimonDB(Mock(), db_path=tmp_path / "ankimon.db")
    try:
        assert db.save_pokemon(
            {
                "individual_id": known_id,
                "name": "pikachu",
                "id": 25,
                "level": 5,
                "type": ["Electric"],
                "stats": {"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90},
                "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
                "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                "attacks": ["tackle"],
            },
            accept_monthly_challenge=True,
        )
        # Startup backfill resolves the known UUID into its month tag.
        db._backfill_monthly_challenge_tags()
        assert db.get_pokemon(known_id)["monthly_challenge"] == known_month

        # Re-saving without monthly_challenge carries the tag forward.
        saved = db.get_pokemon(known_id)
        saved.pop("monthly_challenge", None)
        assert db.save_pokemon(saved)
        assert db.get_pokemon(known_id)["monthly_challenge"] == known_month

        # Switching individual_id on PokemonObject clears the previous month tag.
        obj = PokemonObject(
            name="pikachu",
            id=25,
            level=5,
            type=["Electric"],
            shiny=False,
            ability="Static",
            gender="M",
            growth_rate="medium-fast",
            captured_date="2025-09-01 00:00:00",
            tier="Normal",
            individual_id=known_id,
            monthly_challenge=known_month,
        )
        assert obj.to_dict()["monthly_challenge"] == known_month
        obj.update_stats(
            bench=False,
            individual_id="other-1",
            name="pidgey",
            id=16,
            level=5,
            type=["Normal"],
            stats={"hp": 40, "atk": 45, "def": 40, "spa": 35, "spd": 35, "spe": 56},
            attacks=["tackle"],
        )
        assert "monthly_challenge" not in obj.to_dict()

        # PC filter returns only Monthly Challenge Pokemon.
        assert db.save_pokemon(
            {
                "individual_id": "normal-1",
                "name": "pidgey",
                "id": 16,
                "level": 5,
                "type": ["Normal"],
                "stats": {"hp": 40, "atk": 45, "def": 40, "spa": 35, "spd": 35, "spe": 56},
                "iv": {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
                "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                "attacks": ["tackle"],
            }
        )
        monkeypatch.setattr(services, "db", db)
        pc = pc_data.PcData()
        result = pc.box(json.dumps({"monthly": True}))
        assert result["ok"] is True
        assert [p["id"] for p in result["pokemon"]] == [known_id]
    finally:
        db.close()
