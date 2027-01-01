"""Settings pages, choice labels and validation for the web shell.

String entries resolve via setting_name.json, just like the native window.
A group can list rows directly or divide them into pages (subgroups).
Between them, a heading starts a titled block, a chip_group is a checklist and
a key_row puts its settings on the number row.
"""

GROUPS = [
    {
        "label": "General",
        "settings": [
            {"heading": "You"},
            "Trainer Name",
            "Language",
            "Color Theme",
            "Keep Window on Top",
            {"heading": "When Anki opens"},
            "Allow Background Checks",
            "Allow AnkiWeb Updates",
            "Prevent Ankimon News on Startup",
            "Show Tip of the Day On Startup",
            {"heading": "Advanced"},
            "Startup Backups",
        ],
    },
    {
        "label": "Battle",
        "settings": [
            {"heading": "Turns"},
            "Cards per Round",
            "Allow Choosing Moves",
            "Smart Battle",
            "Team Level Gap",
            {"heading": "Damage"},
            "Review Based Damage",
            "Ignore Learning Cards",
            {"heading": "Healing"},
            "Heal on Swap",
            "HP Regeneration",
        ],
    },
    {
        "label": "Wild Pokémon",
        "subgroups": [
            {
                "label": "Catching",
                "settings": [
                    "Automatic Battle",
                    "What Counts as Collected?",
                    {
                        "chip_group": {
                            "label": "Always Catch Tiers",
                            "description": (
                                "Auto-battle always catches these groups, even if you choose Defeat.\n"
                                "Defeat can override shiny and wishlist catches for other groups."
                            ),
                            "keys": [
                                ("battle.auto_catch_legendary", "Legendary"),
                                ("battle.auto_catch_mythical", "Mythical"),
                                ("battle.auto_catch_ultra", "Ultra Beast"),
                                ("battle.auto_catch_paradox", "Paradox"),
                                ("battle.auto_catch_mega", "Mega"),
                                ("battle.auto_catch_gmax", "Gigantamax"),
                                ("battle.auto_catch_regional", "Regional Form"),
                                ("battle.auto_catch_starter", "Starter"),
                            ],
                            "note": {
                                "icon_label": "About Starter encounters",
                                "html": (
                                    "Starters only come from events. In the "
                                    '<a href="https://discord.gg/BDF9XJ2mqa" '
                                    'class="settings-note-link" '
                                    'data-url="https://discord.gg/BDF9XJ2mqa">Ankimon Discord</a>, '
                                    "watch #announcements for dates and giveaways, or join "
                                    "#count-to-xxx, which sometimes gives them out."
                                ),
                            },
                        }
                    },
                    "Always Catch Wishlist",
                ],
            },
            {
                "label": "Encounters",
                "settings": [
                    "Goal of Daily Average Cards",
                    "Active Region",
                    # One checklist is much faster to scan than nine rows.
                    {
                        "chip_group": {
                            "label": "Enabled Generations",
                            "description": (
                                "Only enabled generations appear in the wild. Keep at least one on."
                            ),
                            "keys": [
                                ("misc.gen1", "Gen 1"),
                                ("misc.gen2", "Gen 2"),
                                ("misc.gen3", "Gen 3"),
                                ("misc.gen4", "Gen 4"),
                                ("misc.gen5", "Gen 5"),
                                ("misc.gen6", "Gen 6"),
                                ("misc.gen7", "Gen 7"),
                                ("misc.gen8", "Gen 8"),
                                ("misc.gen9", "Gen 9"),
                            ],
                        }
                    },
                ],
            },
        ],
    },
    {
        "label": "Training",
        "subgroups": [
            {
                "label": "XP and rewards",
                "settings": [
                    {"heading": "XP"},
                    {
                        "key": "trainer.xp_share_mode",
                        "label": "XP Share Mode",
                        "type": "select",
                        "options": [
                            {
                                "value": "classic",
                                "label": "Classic",
                                "description": (
                                    "Your active Pokémon and the holder split XP 50/50.\n"
                                    "Choose the holder in Team."
                                ),
                            },
                            {
                                "value": "oras",
                                "label": "ORAS",
                                "description": (
                                    "Every Pokémon on your team gets full XP.\n"
                                    "No holder needed."
                                ),
                            },
                        ],
                    },
                    "Remove Level Cap",
                    {"heading": "Moves"},
                    "Auto Move Replacement",
                    {"heading": "Cash"},
                    "Cash Reward Per Interval",
                    "Cards Per Cash Reward",
                    {"heading": "Items"},
                    "Item Wishlist",
                ],
            },
            {
                "label": "Evolution",
                "settings": [
                    {"heading": "Conditions"},
                    "Friendship & Time Evolution",
                    "Count Misses for Move Evolutions",
                    {"heading": "Day and night"},
                    "Auto-detect Time Zone",
                    "Time Zone UTC Offset",
                ],
            },
        ],
    },
    {
        "label": "HUD & reviewer",
        "subgroups": [
            {
                "label": "Elements",
                "settings": [
                    {
                        "chip_group": {
                            "label": "HUD Element Toggles",
                            "description": "Choose what appears during reviews. HP and XP bars need Styling.",
                            "keys": [
                                ("gui.hud_player_sprite", "Player Sprite"),
                                ("gui.hud_enemy_sprite", "Enemy Sprite"),
                                ("gui.hud_xp_bar", "XP Progress Bar"),
                                ("gui.hud_xp_values", "XP Values"),
                                ("gui.hud_hp_bars", "HP Bars"),
                                ("gui.hud_hp_text", "HP Values"),
                                ("gui.hud_pokemon_id", "Pokémon ID"),
                                ("gui.hud_pokemon_gen", "Pokémon Gen"),
                                ("gui.hud_pokemon_gender", "Pokémon Gender"),
                                ("gui.hud_pokemon_lvl", "Pokémon Level"),
                                ("gui.hud_pokemon_name", "Pokémon Name"),
                                ("gui.hud_enemy_type", "Enemy Type"),
                                ("gui.hud_player_status_badge", "Player Status"),
                                ("gui.hud_enemy_status_badge", "Enemy Status"),
                                ("gui.hud_owned_indicator", "Pokéball Icon"),
                                ("gui.hud_enemy_shiny_indicator", "Enemy Shiny Name"),
                                ("gui.hud_player_shiny_indicator", "Player Shiny Name"),
                                ("gui.reviewer_text_message_box", "Battle Log"),
                                ("gui.battle_log_moves", "Moves"),
                                ("gui.battle_log_effects", "Effects"),
                                ("gui.hud_styling", "Styling"),
                            ],
                        }
                    },
                    "Status Style",
                ],
            },
            {
                "label": "Layout",
                "settings": [
                    {"heading": "HUD"},
                    "Show Main Pokémon in Reviewer",
                    "Hide HUD on Reviewer Startup",
                    {"heading": "Bars"},
                    "HP Bar Thickness",
                    "XP Bar Location",
                ],
            },
            {
                "label": "Messages",
                "settings": [
                    {"heading": "Battle messages"},
                    "Show Reviewer Pop-Ups",
                    "Battle Log Position",
                    "Message Box Display Time",
                    "Show Missed & Blocked Attacks",
                    {"heading": "Alerts"},
                    "Pop-Up on Defeat",
                    "Pop-Up on Special Encounter",
                    "Pop-Up on Item Receive",
                    "Pop-Up on Wishlist Item Receive",
                ],
            },
        ],
    },
    {
        "label": "Look & sound",
        "subgroups": [
            {
                "label": "Sprites",
                "settings": [
                    {"heading": "Everywhere"},
                    "Show Sprites Across Ankimon",
                    "Show GIFs Across Ankimon",
                    {"heading": "During reviews"},
                    "Reviewer Image as GIF",
                    "View Main Pokémon Front",
                    "Animate Time",
                    {"heading": "Deck screen"},
                    "Team Overview in Deck Overview",
                    {"heading": "Ankidex"},
                    "Color Map Links by Type",
                ],
            },
            {
                "label": "Sound",
                "settings": [
                    "Volume",
                    "Enable Sound Effects",
                    "Enable Sounds",
                    "Enable Battle Sounds",
                ],
            },
        ],
    },
    {
        "label": "Shortcuts",
        "settings": [
            {
                "key_row": [
                    "Key for Flee or Defeat",
                    "Key for Items or Catch",
                    "Key for Defeat",
                    "Key for Catch",
                    "Key for Team Cycling",
                ],
                "label": "Battle Keys",
                "description": (
                    "Drag an action to another key, or off the keyboard to remove its key.\n"
                    "Or click an action, then press the key you want."
                ),
            },
            {"heading": "Reviewer buttons"},
            "Show Pokémon Buttons",
            "Shortcut Labels",
            {"heading": "Battle window"},
            "Key for Opening/Closing Ankimon",
        ],
    },
    {
        "label": "Online",
        "subgroups": [
            {
                "label": "Mobile reviews",
                "settings": [
                    {
                        "key": "mobile.enabled",
                        "label": "Mobile Reviews Integration",
                        "description": "Import mobile and web reviews when Anki syncs.",
                        "type": "boolean",
                    },
                    {
                        "key": "mobile.resolution_mode",
                        "label": "Mobile Resolution Mode",
                        "type": "select",
                        "options": [
                            {
                                "value": "manual",
                                "label": "Manual",
                                "description": "Play one battle at a time and choose your Pokémon.",
                            },
                            {
                                "value": "auto",
                                "label": "Auto-resolve",
                                "description": (
                                    "Finish pending battles after sync, unless you paused a replay.\n"
                                    "With paired desktops, open Mobile & Web Reviews to finish battles."
                                ),
                            },
                        ],
                    },
                ],
            },
            {
                "label": "Leaderboard",
                "settings": [
                    "Enable Leaderboard Sync",
                    "Username",
                    "API Key",
                    "Sync After Reviews",
                    {"heading": "Home screen"},
                    "Leaderboard on Home Screen",
                    "Home Leaderboard Style",
                    {
                        "key": "leaderboard.colors",
                        "label": "Row colors",
                        "description": "Choose the row colors on the home screen for light and dark mode.",
                        "type": "colors",
                    },
                    {
                        "chip_group": {
                            "label": "Home Board Parts",
                            "description": "Choose what the board on the home screen shows.",
                            "keys": [
                                ("leaderboard.home_open", "Board"),
                                ("leaderboard.home_controls", "Buttons"),
                                ("leaderboard.show_discord", "Discord"),
                                ("leaderboard.recent", "Last 2 days only"),
                            ],
                        }
                    },
                    {"heading": "Every ranking"},
                    "Start at My Place",
                    "Blur Other Trainers",
                    {
                        "chip_group": {
                            "label": "Beside Each Trainer",
                            "description": "Choose what the rankings show beside a name.",
                            "keys": [
                                ("leaderboard.show_trainers", "Sprite"),
                                ("leaderboard.show_medals", "Medal"),
                                ("leaderboard.show_online", "Online"),
                            ],
                        }
                    },
                    "Leaderboard Size",
                    "Leaderboard Font",
                    {"heading": "Streak"},
                    "Streak Pop-Up",
                    "Trainer in Streak Pop-Up",
                ],
            },
            {
                "label": "Discord",
                "settings": [
                    "Discord Rich Presence - Ankimon",
                    "Discord Rich Presence - Quote Type",
                ],
            },
        ],
    },
]


SECRET_SETTING_PLACEHOLDER = "********"


def serialize_secret_setting(value):
    """Return a browser-safe representation of a stored secret setting."""
    configured = bool(value)
    return {
        "type": "password",
        "value": SECRET_SETTING_PLACEHOLDER if configured else "",
        "secret_configured": configured,
        "secret_placeholder": SECRET_SETTING_PLACEHOLDER,
    }


def is_unchanged_secret_placeholder(value) -> bool:
    """Whether a web-settings value means "leave the stored secret unchanged"."""
    return value == SECRET_SETTING_PLACEHOLDER


def display_setting_value(key, value):
    """Redact secrets before rendering a settings-change summary."""
    if key == "leaderboard.api_key" and value:
        return SECRET_SETTING_PLACEHOLDER
    return value


# Active region dropdown options — preserved verbatim from the legacy window.
ACTIVE_REGION_OPTIONS = [
    {"value": None, "label": "No Region"},
    {"value": "kanto", "label": "Kanto (Gen 1)"},
    {"value": "johto", "label": "Johto (Gen 2)"},
    {"value": "hoenn", "label": "Hoenn (Gen 3)"},
    {"value": "sinnoh", "label": "Sinnoh (Gen 4)"},
    {"value": "unova", "label": "Unova (Gen 5)"},
    {"value": "kalos", "label": "Kalos (Gen 6)"},
    {"value": "alola", "label": "Alola (Gen 7)"},
    {"value": "galar", "label": "Galar (Gen 8)"},
    {"value": "hisui", "label": "Hisui (Gen 4 & 8)"},
    {"value": "paldea", "label": "Paldea (Gen 9)"},
]


# The native window uses the full labels. Short menu labels fit between
# the shell's arrows, and the full ones stay searchable in both windows.
SELECT_OPTIONS = {
    "controls.pokemon_buttons": [
        {
            "value": "disabled",
            "label": "Disabled",
            "description": "Hide the buttons. Flee, Items and Cycle Team still have shortcuts.\nFind auto-battle overrides in More.",
        },
        {
            "value": "legacy",
            "label": "Legacy",
            "description": "Always show Defeat, Catch and Cycle Team.\nFind auto-battle overrides in More.",
        },
        {
            "value": "on",
            "label": "On",
            "description": (
                "Flee and Items become Defeat and Catch at 0 HP. Cycle Team stays visible.\n"
                "Find auto-battle overrides in More."
            ),
        },
    ],
    "controls.shortcut_labels": [
        {
            "value": "all",
            "label": "Show all",
            "description": "Show shortcut keys on reviewer buttons, items and page controls.",
        },
        {
            "value": "hide_reviewer",
            "label": "Hide reviewer keys (5, 6, 9)",
            "menu_label": "Hide reviewer keys",
            "description": "Show keys only on items and page controls.\nReviewer shortcuts still work.",
        },
        {
            "value": "hide_items",
            "label": "Hide item keys (1–9, 0)",
            "menu_label": "Hide item keys",
            "description": "Show keys only on reviewer buttons.\nItem and page shortcuts still work.",
        },
        {
            "value": "hide_both",
            "label": "Hide both",
            "description": "Hide all shortcut labels. All keys still work.",
        },
    ],
    "battle.automatic_battle": [
        {
            "value": 0,
            "label": "Manual",
            "description": "Choose whether to catch or defeat each wild Pokémon.",
        },
        {
            "value": 1,
            "label": "Auto-catch",
            "description": "Catch every wild Pokémon at 0 HP.",
        },
        {
            "value": 2,
            "label": "Auto-defeat (gain XP)",
            "menu_label": "Auto-defeat",
            "description": "Defeat wild Pokémon for XP unless a catch rule applies.",
        },
        {
            "value": 3,
            "label": "Catch if uncollected",
            "description": "Catch missing forms and defeat duplicates for XP.",
        },
    ],
    "battle.auto_catch_scope": [
        {
            "value": "collection",
            "label": "Current collection (Living Dex)",
            "menu_label": "Owned now",
            "description": (
                "Defeat a Pokémon only while you own one.\n"
                "If you evolve your only Shinx, the next wild Shinx is caught."
            ),
        },
        {
            "value": "history",
            "label": "Ankidex history",
            "menu_label": "Ever caught",
            "description": (
                "Defeat a Pokémon if you have ever caught one.\n"
                "If you evolve your only Shinx, the next wild Shinx is still defeated."
            ),
        },
    ],
    "gui.battle_log_position": [
        {
            "value": "below",
            "label": "Below card",
            "description": "Keep messages below the card so they never cover the text.",
        },
        {
            "value": "overlay",
            "label": "Over card (classic)",
            "menu_label": "Over card",
            "description": "Float messages above the HP bars without moving the card.",
        },
    ],
    "gui.hud_status_style": [
        {
            "value": "box",
            "label": "Box",
            "description": "Show conditions such as Burned in a box of their own color.\nNeeds Styling.",
        },
        {
            "value": "minimal",
            "label": "Minimal",
            "description": "Show conditions such as Burned as plain text.\nNeeds Styling.",
        },
    ],
    "gui.web_theme": [
        {
            "value": "dark",
            "label": "Dark",
            "description": "Show Items, Ankidex, Settings and the other menu screens in dark mode.",
        },
        {
            "value": "light",
            "label": "Light",
            "description": "Show Items, Ankidex, Settings and the other menu screens in light mode.",
        },
        {
            "value": "auto",
            "label": "Match Anki",
            "description": (
                "Use the same theme as Anki for the menu screens.\n"
                "If Anki follows your system, they do too."
            ),
        },
    ],
    "misc.active_region": ACTIVE_REGION_OPTIONS,
    "leaderboard.home_style": [
        {
            "value": "pictures",
            "label": "Pictures",
            "description": "Show sprites and items on the home screen's board.",
        },
        {
            "value": "plain",
            "label": "Plain",
            "description": "Show only names and numbers on the home screen's board.",
        },
    ],
    "leaderboard.size": [
        {"value": size, "label": f"{size:.0%}", "description": ""}
        for size in (0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)
    ],
}


# The native window still accepts numeric IDs for these settings. In the shell,
# show names and keep the underlying numbers (including zero) on the wire.
WEB_NUMBER_CHOICES = {
    "misc.language": (
        "Language for Pokémon names and descriptions.",
        {
            1: "Japanese (kana)",
            2: "Japanese (rōmaji)",
            3: "Korean",
            4: "Chinese (Traditional)",
            5: "French",
            6: "German",
            7: "Spanish",
            8: "Italian",
            9: "English",
            10: "Czech",
            11: "Japanese (kanji)",
            12: "Chinese (Simplified)",
            13: "Portuguese (Brazil)",
            14: "Spanish (Latin America)",
        },
    ),
    "misc.discord_rich_presence_text": (
        "Show an Ankimon quote or the Pokémon in your battle on Discord.",
        {1: "Quotes", 2: "Battle"},
    ),
    "gui.review_hp_bar_thickness": (
        "Set the height of both HP bars.",
        {2: "8 px", 3: "12 px", 4: "16 px", 5: "20 px"},
    ),
    "gui.show_mainpkmn_in_reviewer": (
        "Choose how the two Pokémon appear during reviews.",
        {0: "Wild Pokémon only", 1: "Side by side", 2: "Battle view", 3: "Hide HUD"},
    ),
    "gui.xp_bar_location": (
        "Place the XP bar at the top or bottom of the reviewer.",
        {1: "Top", 2: "Bottom"},
    ),
}


def validate_and_clamp(config, original=None):
    """Apply the legacy window's save-time bounds. Returns (config, adjustments)
    where adjustments is a list of human-readable strings describing what
    was changed (empty if nothing was clamped).

    ``original`` is the pre-edit config snapshot; it lets cards_per_round fall
    back to the prior stored value on non-numeric input, matching the legacy
    window (pyobj/settings_window.py::on_save) instead of silently resetting."""
    adjustments = []
    original = original or {}

    if "battle.cards_per_round" in config:
        config["battle.cards_per_round"] = _coerce_cards_per_round(
            config["battle.cards_per_round"],
            original.get("battle.cards_per_round", 2),
        )

    if "trainer.cash_reward_interval" in config:
        v = config["trainer.cash_reward_interval"]
        if isinstance(v, int):
            new_v = max(5, min(250, v))
            if new_v != v:
                config["trainer.cash_reward_interval"] = new_v
                adjustments.append(
                    f"Reward Interval adjusted to {new_v} (range 5–250)."
                )

    if "trainer.cash_reward_amount" in config:
        amt = config["trainer.cash_reward_amount"]
        if isinstance(amt, int):
            new_amt = max(10, min(2000, amt))
            interval = config.get("trainer.cash_reward_interval", 10)
            max_allowed = interval * 100
            if new_amt > max_allowed:
                new_amt = max_allowed
                adjustments.append(
                    f"Reward Amount capped at {new_amt:,}¥ (100:1 ratio limit)."
                )
            elif new_amt != amt:
                adjustments.append(
                    f"Reward Amount adjusted to {new_amt:,}¥ (range 10–2,000)."
                )
            config["trainer.cash_reward_amount"] = new_amt

    return config, adjustments


def _coerce_cards_per_round(value, original=2):
    """Accept an int or the string "a-b" range. On unparseable input, match the
    legacy window (settings_window.py::on_save): a malformed dashed range falls
    back to 2, but non-dashed garbage preserves the prior stored value
    (``original``) rather than silently resetting to 2."""
    if isinstance(value, int):
        return 1 if value <= 0 else value
    text = str(value).strip()
    try:
        n = int(text)
        return 1 if n <= 0 else n
    except ValueError:
        pass
    if "-" in text:
        try:
            a, b = (int(x) for x in text.split("-", 1))
            low, high = min(a, b), max(a, b)
            return f"{low}-{high}"
        except ValueError:
            return 2
    return original
