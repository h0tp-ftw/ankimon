# Ankimon settings

Use these settings to customize battles, shortcuts, and the reviewer display. For toggle settings, `true` enables the option and `false` disables it. Some changes, such as background checks, require an Anki restart.

## Battles

- `battle.cards_per_round` [number or range]: Cards to review between battle rounds. Use a number such as `2`, or a range such as `"2-4"` for a random interval.
- `battle.automatic_battle` [0/1/2/3] (default: 0): Choose what happens when a wild Pokémon reaches 0 HP:
    - `0`: Choose whether to catch or defeat it in the Ankimon window. Pokémon on your auto-catch wishlist are still caught automatically.
    - `1`: Catch it automatically.
    - `2`: Defeat it automatically so your main Pokémon gains XP.
    - `3` (Catch if uncollected) catches missing Pokémon and defeats duplicates. Selecting this mode reveals **What Counts as Collected?** in Battle settings.
- `battle.auto_catch_scope` controls how mode `3` checks each exact species or form, including in mobile battle estimates and Resolve All.
    - **Current collection (Living Dex)** (`"collection"`, default) counts only forms you own now. For example, evolve your only Shinx into Luxio and the next Shinx will be caught. Further Shinx count as duplicates while you still own one.
    - **Ankidex history** (`"history"`) counts every form you have ever caught, including Pokémon you evolved, released or traded away. Seeing a form alone does not count.

Mobile Auto-Resolve All recalculates catches and XP when you confirm. If you release your last copy of a form after viewing the preview, Living Dex can catch it again.

In modes `2` and `3`, shiny Pokémon, Pokémon on `battle.auto_catch_wishlist`, and Pokémon covered by enabled always-auto-catch settings are caught instead.

### Generations

Enable each generation you want to encounter:

- `misc.gen1` [true/false]
- `misc.gen2` [true/false]
- `misc.gen3` [true/false]
- `misc.gen4` [true/false]
- `misc.gen5` [true/false]
- `misc.gen6` [true/false]
- `misc.gen7` [true/false]
- `misc.gen8` [true/false]
- `misc.gen9` [true/false]

### Level cap

`misc.remove_level_cap` [true/false] (default: false): Allow Pokémon to level beyond 100.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:9f5a928ef6827f2235d1492f40c979269e1cc973e45c7cdc52021170cfe83dd0 -->

When disabled, your main Pokémon, Pokémon receiving shared XP, and wild encounters are capped at level 100. The wild level roll usually uses your main Pokémon’s level as its starting point. If Smart Battle’s Team Level Gap would bench your main Pokémon, the roll uses the lowest level in the eligible team group. Below a starting level of 100, wild levels roll from three below to three above that level, then results above 100 are reduced to 100. For example, a starting level of 98 gives a roll of 95–101 before the cap. At a starting level of 100 or higher, wild encounters are level 100.

<!-- /coderabbit-ai-generated:v1 -->

When enabled, wild levels use the same ±3 range without the upper cap. Wild Pokémon are always at least level 1.

## Keyboard shortcuts

- `controls.key_for_opening_closing_ankimon` [shortcut] (default: `Ctrl+Shift+P`): Open or close the Ankimon window while reviewing.
- `controls.defeat_key` defaults to `5`. During battle it queues or cancels **Flee** for the next battle round. At 0 HP it selects **Defeat**.
- `controls.catch_key` defaults to `6`. During battle it opens **Items**. At 0 HP it selects **Catch**.
- `controls.team_cycle_key` defaults to `9` and selects **Cycle Team**.

To override automatic battle for one encounter, open **More** (`M`) and choose **Defeat at 0 HP** or **Catch at 0 HP**. Choose the checked action again to clear it.

### Battle items

Open **Items** during a battle. The order updates each time you open the picker and stays fixed while you browse.

- If Shadow Tag blocks **Flee**, escape items come first. They end the encounter immediately.
- When you're missing HP, the picker favors the smallest heal that would fill your HP bar. If none can, it picks the largest available heal. Each row shows how much HP you'd actually recover. At full HP, healing items move below usable items.
- **Equip · ↑ Psychic** means the item makes Psychic stronger than it is with your current equipment. **Equip · vs Earthquake** means the item can help if the opponent uses Earthquake. The picker checks known moves, so the opponent may still choose a different move.
- **HP/turn** marks gradual healing. **↑ Speed** appears when a Choice Scarf can change who moves first. **↑ XP** appears for a Lucky Egg when the wild Pokémon has a quarter of its HP or less and you could earn extra XP for defeating it. **↑ Cash** appears when equipping an item could increase the next review's cash reward.
- A crowded first page makes room for different effects and an escape before showing more items with the same effect. You can still search the whole bag. Equipping an item returns the previous one to the bag.

| Key | Action |
| --- | --- |
| `1`–`9`, `0` | Use or equip the item on that row. `0` selects the tenth row. |
| `-` / `=` | Go to the previous or next page. |
| `↑` / `↓`, then `Return` | Select an available item and use it. |
| `Ctrl+F` (`⌘F` on Mac) | Search by name. While typing, `Return` or `↓` moves to the results without using an item. |
| `Esc` | Close the picker and return to the card. |

Dimmed rows cannot be used here. **Bag only** items need the full bag, **Passive** items work automatically, and **Unavailable** items have no supported battle action.

## Reviewer display

The reviewer is the screen where you study cards. Its HUD shows your Pokémon and battle information.

**Show Pokémon Buttons** (`controls.pokemon_buttons`) has three modes.

| Mode | During battle | At 0 HP |
| --- | --- | --- |
| Disabled (`disabled`) | Buttons hidden, shortcuts as in On | Buttons hidden, shortcuts as in On |
| Legacy (`legacy`) | Defeat, Catch, Cycle Team | Defeat, Catch, Cycle Team |
| On (`on`, default) | Flee, Items, Cycle Team | Defeat, Catch, Cycle Team |

Legacy keeps the Defeat and Catch shortcuts throughout the encounter, including auto-battle overrides. **Ankimon → Game → Flee** remains available in every mode.

**Settings → HUD and Reviewer → Shortcut Labels** (`controls.shortcut_labels`) controls which keys appear on screen. All shortcuts keep working in every mode.

| Choice | Visible key labels |
| --- | --- |
| Show all (`all`) | Reviewer and item keys |
| Hide reviewer keys (`hide_reviewer`, default) | Item rows and paging keys only |
| Hide item keys (`hide_items`) | Reviewer keys only |
| Hide both (`hide_both`) | Neither group |

### Pokémon and animations

- `gui.show_mainpkmn_in_reviewer` [0/1/2]: Choose the Pokémon layout: `0` shows only the wild Pokémon, `1` shows both Pokémon with their HP bars at the same height, and `2` uses a battle-style layout.
- `gui.reviewer_image_gif` [true/false]: Use animated Pokémon GIFs in the reviewer. This follows `gui.gif_in_collection` unless explicitly overridden when saving settings.
- `gui.view_main_front` [true/false]: Show your main Pokémon from the front when reviewer GIFs are enabled. Disable it to show the back view.
- `gui.animate_time` [true/false]: Play a brief animation when either Pokémon takes damage.
- `gui.gif_in_collection` [true/false]: Show animated sprites (GIFs) instead of static sprites in the PC box, during reviews, and other windows.
- `gui.show_sprites_across_ankimon` [true/false] (default: true): Show sprites, GIFs, and HP/XP bars across Ankimon. Disable for a text-based presentation; the Ankimon Window (Ctrl+Shift +P) is excluded.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:7b2cf85308cc5aee9fc2abb95a322f6f058758f6a51fbdce027bf1eb5d419dce -->

When animated sprites are off and sprites are shown, the PC box Pokémon details view scales static PNG sprites to fit within 150 × 150 pixels while preserving their aspect ratio.

<!-- /coderabbit-ai-generated:v1 -->

### Messages

- `gui.show_reviewer_popups` (default `true`) controls notifications during card review. Turn it off to hide battle messages, tooltips, and reward or encounter pop-ups. Turning it back on restores your individual notification preferences.
- **Battle Log Position** (`gui.battle_log_position`) defaults to **Over card (classic)** (`overlay`), which floats messages just above the HP bars without moving the card. Choose **Below card** (`below`) in **Settings → HUD and Reviewer** to put messages in a row above the answer buttons and keep the card text uncovered. Both modes respect **Show Reviewer Pop-Ups**, **Battle Log** and **Message Box Display Time**.
- `gui.reviewer_text_message_box` [true/false]: Show colorful battle messages in the reviewer.
- `gui.reviewer_text_message_box_time` [1–5 seconds]: How long each battle message stays visible.
- `gui.show_missed_and_blocked_attacks` [true/false] (default: false): Adds a second line to the battle messages to show more detail.
- `gui.pop_up_dialog_message_on_defeat` [true/false]: Show Anki popups when a wild Pokémon is defeated or your Pokémon levels up.

### HUD styling and bars

- `gui.hud_styling` [true/false] (default: true): Style the HUD. Disable it for plain text. HP and XP bars require Styling; their controls are unavailable when Styling is off. Selecting an unavailable bar control in web settings shows a reminder to enable Styling.
- `gui.hud_hp_bars` [true/false]: Show HP bars.
- `gui.review_hp_bar_thickness` [number]: Set HP bar thickness in units of 4 pixels: `2` = 8 px, `3` = 12 px, `4` = 16 px, and `5` = 20 px.
- `gui.hud_xp_bar` [true/false]: Show your main Pokémon's XP progress bar.
- `gui.xp_bar_location` [1/2]: Place the XP bar at the top (`1`) or bottom (`2`) of the reviewer.
- `gui.hud_xp_values` [true/false] (default: false): Show `XP: current/required`, independently of the XP bar and Battle Log. With Styling on, the values appear on the XP bar, or in a separate pill if the bar is hidden. With Styling off, they appear as plain text.

### HUD elements

Enable an element to show it; disable it to hide it.

- `gui.hud_player_sprite` [true/false]: Your main Pokémon's sprite.
- `gui.hud_enemy_sprite` [true/false]: The wild Pokémon's sprite.
- `gui.hud_hp_text` [true/false]: Current and maximum HP.
- `gui.hud_pokemon_id` [true/false]: Pokédex number.
- `gui.hud_pokemon_gen` [true/false]: Generation.
- `gui.hud_pokemon_gender` [true/false]: Gender symbol (♂/♀) next to the name. Genderless Pokémon show nothing.
- `gui.hud_pokemon_lvl` [true/false]: Level.
- `gui.hud_pokemon_name` [true/false]: Pokémon names.
- `gui.hud_enemy_shiny_indicator` [true/false]: A star for shiny wild Pokémon.
- `gui.hud_player_shiny_indicator` [true/false]: A star for your shiny main Pokémon.

`gui.hud_status_badge` [true/false]: Show the opponent's status as a badge with Styling on, or plain text with Styling off. In plain text, this also shows stat multipliers and supported conditions such as `*ASLEEP` or `*BADLY POISONED` beside Pokémon details. Your Pokémon's conditions need at least one visible detail: ID, generation, level, or name. Automatic battle hides the plain BATTLING/FAINTED readout, but condition suffixes can still appear.

`gui.hud_owned_indicator` [true/false] (default: true): Mark wild Pokémon whose exact species or form you have caught before. With Styling on, this setting is called **Pokéball Icon** and shows a Pokéball. With Styling off, it is called **Captured State** and shows `[CAPTURED]` beside the opponent's name or status. The marker remains after you release, evolve, or trade away that Pokémon. New catches and incoming trades update it without a restart.

## Sound

- `audio.sounds` [true/false]: Play a Pokémon's cry when it appears.
- `audio.battle_sounds` [true/false]: Replay Pokémon cries during battle, including every 10 cards. Requires `audio.sounds`.
- `audio.sound_effects` [true/false]: Play sound effects for actions such as healing and dealing damage.

## Updates and background checks

- `misc.YouShallNotPass_Ankimon_News` [true/false]: Hide the update patch notes popup at startup when set to `true`.
- `misc.ssh` [true/false] (default: true): Allow automatic update checks and changelog downloads at startup. This setting is labelled **Allow Background Checks** (formerly **SSH Access**). Disable it if these checks cause connection errors, such as on restricted networks. Restart Anki after changing it. Sprite update checks run independently and remain enabled.

## Language

Set `misc.language` to the ID for your preferred Pokémon names and descriptions.

| ID | Language | Official |
| --- | --- | --- |
| 1 | Japanese (Hiragana and Katakana) | Yes |
| 2 | Japanese (Romaji) | Yes |
| 3 | Korean | Yes |
| 4 | Chinese (Traditional) | Yes |
| 5 | French | Yes |
| 6 | German | Yes |
| 7 | Spanish | Yes |
| 8 | Italian | Yes |
| 9 | English | Yes |
| 10 | Czech | No |
| 11 | Japanese | Yes |
| 12 | Chinese (Simplified) | Yes |
| 13 | Portuguese (Brazil) | No |
| 14 | Spanish (Latin America) | No |
