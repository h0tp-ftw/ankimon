"""Tests for Active Region option labels in settings_schema."""

from Ankimon.ankimon_items_web.settings_schema import ACTIVE_REGION_OPTIONS


def test_hisui_option_label_lists_both_boosted_generations():
    hisui = next(opt for opt in ACTIVE_REGION_OPTIONS if opt["value"] == "hisui")
    assert hisui["label"] == "Hisui (Gen 4 & 8)"
