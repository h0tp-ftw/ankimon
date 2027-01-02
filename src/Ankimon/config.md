# Ankimon settings

In **Settings**, point at a row to see what it does. The arrow keys work like a D-pad. In the sidebar, ↑ and ↓ change section and → enters it. On the tabs, ← and → change tab and ↓ goes to the settings. On a setting, ↑ and ↓ move between rows, and ← and → change a choice or turn a switch off and on. Press `/` to search. **Save** applies your edits across all sections.

For toggle settings, `true` enables the option and `false` disables it. Some changes, such as background checks, require an Anki restart.

## Battles

- **XP Share** (`trainer.xp_share_mode`) is under **Training → XP and rewards**. In Classic mode (`classic`, the default), choose a holder in Team to split XP 50/50 with your active Pokémon. In ORAS mode (`oras`), every teammate gets full XP.
- `battle.cards_per_round` [number or range]: Cards to review between battle rounds. Use a number such as `2`, or a range such as `"2-4"` for a random interval.
- `battle.enemy_attacks` [true/false] (default: true): Let wild Pokémon attack back during battles. Turn it off under **Settings → Battle → Damage** so wild Pokémon skip their attacks even when you press Again.
- `battle.automatic_battle` [0/1/2/3] (default: 0): Choose what happens when a wild Pokémon reaches 0 HP:
    - `0` (Manual) lets you choose **Defeat** or **Catch** on the card or in the Ankimon window. Pokémon on your auto-catch wishlist are still caught automatically.
    - `1`: Catch it automatically.
    - `2`: Defeat it automatically so your main Pokémon gains XP.
    - `3` (Catch if uncollected) catches missing Pokémon and defeats duplicates. Selecting this mode reveals **What counts as a duplicate** under **Wild Pokémon → Catching**.
- `battle.auto_catch_scope` controls how mode `3` checks each exact species or form, including in mobile battle estimates and Resolve All.
    - **Current collection (Living Dex)** (`"collection"`, default) counts only forms you own now. For example, evolve your only Shinx into Luxio and the next Shinx will be caught. Further Shinx count as duplicates while you still own one.
    - **Ankidex history** (`"history"`) counts every form you have ever caught, including Pokémon you evolved, released or traded away. Seeing a form alone does not count.

- `mobile.automatic_battle` (`1` catch all, `2` defeat all, `3` catch new) and `mobile.auto_catch_rare` hold the choices made on the **Mobile & Web Reviews** page. They only affect Auto-Resolve All there. While unset (`null`, default) they follow `battle.automatic_battle` and the `battle.auto_catch_*` tiers, and changing them never changes those.
- `mobile.entrances_seen` and `mobile.entrances_off` belong to the entrances of rare Pokémon in battle replays: how many were seen, and the kinds turned off in the menu that appears after a few of them. `mobile.entrances_destructive` lets an entrance blow the page apart before it repairs itself, and `mobile.entrances_more_lines` draws more light.

Mobile Auto-Resolve All recalculates catches and XP when you confirm. If you release your last copy of a form after viewing the preview, Living Dex can catch it again.

In modes `2` and `3`, shiny Pokémon, Pokémon on `battle.auto_catch_wishlist` and those protected by **Always Catch Tiers** are caught automatically. Turn on `battle.auto_catch_better_iv` (`false` by default) to also catch wild Pokémon whose total IVs beat every member of their evolution line you currently own. Choosing **Defeat at 0 HP** in **More** can override shiny, wishlist and better-IV catches for one encounter. Enabled tier protections still apply.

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

### Learning moves

By default, Ankimon fills empty slots and asks which moves to keep once a Pokémon knows four. Turn on **Training → XP and rewards → Auto Move Replacement** (`battle.auto_move_replacement`) to let Ankimon decide on level-up and evolution, including XP Share and mobile reviews.

Ankimon compares the current moves with newly offered moves. It weighs what each move does in an Ankimon battle, accuracy, Attack and Special Attack, same-type bonuses and coverage against different types. It favors moves needed for evolution and keeps the current set on a tie. Eevee never picks up a Fairy move this way, because that would rule out Espeon and Umbreon.

Automatic choices never replace a locked move. You lock and unlock moves in the **Pokémon PC**, and a move you teach there yourself is locked right away. If all four moves are locked, nothing changes. Otherwise a message names the forgotten move, and the Pokémon PC lets you take back the last automatic change. To teach an available move yourself, open the Pokémon PC, select the Pokémon and click the move you want to replace. Turning the setting on also settles move choices from mobile reviews that were still waiting.

### Level cap

`misc.remove_level_cap` [true/false] (default: false): Allow Pokémon to level beyond 100.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:9f5a928ef6827f2235d1492f40c979269e1cc973e45c7cdc52021170cfe83dd0 -->

When disabled, your main Pokémon, Pokémon receiving shared XP, and wild encounters are capped at level 100. The wild level roll usually uses your main Pokémon’s level as its starting point. If Smart Battle’s Team Level Gap would bench your main Pokémon, the roll uses the lowest level in the eligible team group. Below a starting level of 100, wild levels roll from three below to three above that level, then results above 100 are reduced to 100. For example, a starting level of 98 gives a roll of 95–101 before the cap. At a starting level of 100 or higher, wild encounters are level 100.

<!-- /coderabbit-ai-generated:v1 -->

When enabled, wild levels use the same ±3 range without the upper cap. Wild Pokémon are always at least level 1.

## Keyboard shortcuts

On the card, these are the default keys for **Show Pokémon Buttons → On**. The first two actions change when the **wild Pokémon** faints and a decision is pending.

- **`5` · Flee or Defeat** (`controls.defeat_key`). Queue an escape for the next battle round. Press again to cancel. At 0 HP, defeat the opponent for XP.
- **`6` · Items or Catch** (`controls.catch_key`). Open the battle item picker. At 0 HP, catch the opponent.
- **`9` · Cycle Team** (`controls.team_cycle_key`). Switch to the next Pokémon in your rotation. In **Ankimon → Collection → Pokémon Team**, set **Rotation** to include at least two team members.
- **`8` · Toggle the battle display**. Hide or show the Pokémon and their stats on the card.

Two more actions have no key until you choose one:

- **Catch** (`controls.catch_only_key`, empty by default). Catch this Pokémon at 0 HP, even if automatic battle would defeat it. In an automatic battle, press it at any time during the fight, and again to cancel.
- **Defeat** (`controls.defeat_only_key`, empty by default). The same, but defeat it for XP. **Always Catch Tiers** are still caught.

To reassign the battle actions, open **Ankimon → Settings… → Shortcuts**. Drag an action to another key, or click it and press the key you want. Actions on used keys swap. If the one you move had no key, the other loses its key until you choose a new one. To remove a key, drag its action off the keyboard, or click the action and press Backspace. Save your changes. The Flee and Items keys still defeat and catch at 0 HP, even if Defeat and Catch have their own. Anki audio commands that share those keys remain available in **More**.

The separate battle window uses `controls.key_for_opening_closing_ankimon`. New Ankimon profiles default to `Ctrl+Shift+P` (`⇧⌘P` on Mac). Restart Anki after changing this shortcut. Check **Ankimon → Game → Battle Window** for the active shortcut.

### Override automatic battle for one encounter

While the opponent still has HP, open **More** (`M`) and choose **Defeat at 0 HP** or **Catch at 0 HP**. Choose the checked action again to clear it. In Manual mode these commands stay disabled until the opponent faints. To do this with one key press, give **Catch** or **Defeat** its own key under **Settings… → Shortcuts**.

**An explicit Defeat can override shiny, wishlist and stronger auto-catches.** Enabled **Always Catch Tiers** still protect their Pokémon.

### Battle items

Open **Items** during a fight. Using an item closes the picker and returns to the same card. Equipping an item returns the previous held item to your bag. The held item is the first row of the second page, where you can also take it off.

- **`1`–`9`, `0`** pick the corresponding row. `0` is row ten. The same number again, or `Return`, uses or equips the item on that row. While the item box is open, these keys act on items, even if you normally use them to grade cards or switch Pokémon.
- **`-` and `+`** (or `=`) go to the previous and next pages.
- **Letters** search the whole bag by name. You can start typing right away.
- **`↑` and `↓`** move through the list. Press `Return` to use or equip the selected item.
- **`Esc`**, or a click outside the box, goes back to the card without using anything.

Dimmed rows cannot be used here. For **Bag only** items, open **Ankimon → Game → Item Bag**. **Passive** items work automatically. Gems, and berries that don’t cure a status condition, are **Unavailable** until Ankimon supports their effects. You can still remove one that a Pokémon already holds.

### How suggestions work

The picker applies fixed rules when it opens. Search and paging preserve the order of the matching items. Reopen the picker to refresh it after the battle changes.

- **Flee now** spends one escape item (Poké Doll, Poké Toy, Fluffy Tail or Smoke Ball) immediately. If Shadow Tag blocks normal Flee, escape items come first.
- **Healing** favors the smallest heal that fills your HP bar. If none can, it picks the largest available heal. Each row shows the HP you would recover. At full HP, healing items are disabled, except a Full Restore that would cure a status condition.
- **Cures status** marks an item that cures a condition your Pokémon has now. The most specific one is suggested first, and a cure for confusion alone last. Cures that wouldn’t help are dimmed.
- **↑ Sp. Atk** means Choice Specs boost Special Attack. A move name like **↑ Psychic** shows one move that would be stronger with the suggested item. **vs Earthquake** means the item can help against a move the opponent knows. The picker cannot predict the next attack.
- **8% catch** is the chance that a Poké Ball catches the wild Pokémon before it faints. Species that are hard to catch in the games are hard to catch here. Low HP and a status condition help, most of all sleep and freezing. Only a Master Ball is certain: a Quick Ball stops at 98%, an Ultra Ball at 95%, a Great Ball at 92% and the others at 90%. Some balls are better at the right time: Quick Ball before the first round, Timer Ball after many rounds, Dusk Ball at night, Nest Ball below level 30, Repeat Ball for a species you have caught before, Net Ball for Water and Bug types and Dive Ball for Water types. You can throw one ball each battle round. After a catch you wait for the next round too, so a Quick Ball has no bonus on the Pokémon that appears. A miss uses up the ball.
- **HP/turn** marks gradual healing. **↑ Speed** means a Choice Scarf could change who moves first.
- **↑ XP** can appear on Lucky Egg when the opponent has a quarter of its HP or less and a defeat could grant extra XP. **↑ Cash** marks equipment that could increase the next review’s cash reward under the daily cap.

When many items qualify, the first page makes room for a heal, an escape, a Poké Ball and different effects before showing similar alternatives.

## Reviewer display

Open **Ankimon → Settings… → Shortcuts** to change the buttons and key labels independently.

### Show Pokémon Buttons

`controls.pokemon_buttons` controls which actions appear on the card.

- **On** (`on`, default) shows Flee, Items and Cycle Team during battle. Defeat and Catch replace the first two actions at 0 HP.
- **Disabled** (`disabled`) hides the buttons. The shortcuts work as in On.
- **Legacy** (`legacy`) keeps Defeat, Catch and Cycle Team throughout the encounter. With automatic battle enabled, the Defeat and Catch keys toggle one-encounter overrides while the opponent is still fighting.

**Ankimon → Game → Flee from Wild Pokémon** queues or cancels an escape in all three modes.

### Shortcut Labels

`controls.shortcut_labels` controls the labels beside reviewer actions and the item row and page keys. Hiding labels leaves shortcuts active, including any keys you changed.

- **Hide reviewer keys** (`hide_reviewer`, default) hides `5`, `6` and `9` on the card. The item list still shows `1`–`9` and `0`.
- **Show all** (`all`) shows both groups.
- **Hide item keys** (`hide_items`) shows only reviewer keys.
- **Hide both** (`hide_both`) hides both groups.

### Pokémon and animations

- **Battle layout** (`gui.show_mainpkmn_in_reviewer`) shows just the wild Pokémon (`0`), both side by side (`1`), or a battle view (`2`). Choose **Hide HUD** (`3`) to hide the display.
- `gui.reviewer_image_gif` [true/false]: Use animated Pokémon GIFs in the reviewer. This follows `gui.gif_in_collection` unless explicitly overridden when saving settings.
- `gui.view_main_front` [true/false]: Show your main Pokémon from the front when reviewer GIFs are enabled. Disable it to show the back view.
- `gui.animate_time` [true/false]: Play a brief animation when either Pokémon takes damage.
- `gui.ankidex_type_colors` [true/false]: Color the links on the Ankidex's Discovery Map by Pokémon type. Turn it off to make them all blue.
- `gui.gif_in_collection` [true/false]: Show animated sprites (GIFs) instead of static sprites in the Pokémon PC, during reviews, and other windows.
- `gui.pc_disable_animations` [true/false] (default: false): **Disable animations** in the sidebar of the Pokémon PC. It has still sprites there and stops the sky, the sparks and the glint of shiny names. Other windows keep their animations.
- `gui.show_sprites_across_ankimon` defaults to `true`. Turn it off for a text-only display without sprites, GIFs or HP and XP bars. The separate Ankimon window keeps its graphics.
- **Color Theme** (`gui.web_theme`) in **Settings → General** sets the look of Items, Ankidex, Team, the Pokémon PC, Profile, Settings, Mobile & Web Reviews, Update Manager and Backup Manager. **Match Anki** (`auto`, default) uses the theme from Anki's own preferences. If Anki is set to follow your system, these screens change with Windows, macOS or Linux too. Choose **Dark** (`dark`) or **Light** (`light`) to keep one theme. Saving applies it right away.

### Messages

- `gui.show_reviewer_popups` (default `true`) controls notifications during card review. Turn it off to hide battle messages, tooltips, and reward or encounter pop-ups. Turning it back on restores your individual notification preferences.
- **Battle Log Position** (`gui.battle_log_position`) defaults to **Over card (classic)** (`overlay`), which floats messages above the HUD without moving the card. Choose **Below card** (`below`) in **Settings → HUD & reviewer → Messages** to put messages in a row above the answer buttons and keep the card text uncovered. Both modes respect **Show Reviewer Pop-Ups**, **Battle Log** and **Message Box Display Time**.
- **Battle Log** (`gui.reviewer_text_message_box`) [true/false]: Show battle messages in the reviewer, and which Pokémon lost or gained HP.
- **Moves** (`gui.battle_log_moves`) and **Effects** (`gui.battle_log_effects`) [true/false] (default: true) in **Settings → HUD & reviewer → Elements** choose which part of a turn the battle log shows. Turn off **Effects** to see only the names of the moves. Turn off **Moves** to see only what came of them, such as `-41` beside the HP. With both off, you still see other news such as a level-up. Both need **Battle Log**.
- `gui.reviewer_text_message_box_time` [1–5 seconds]: How long each battle message stays visible.
- `gui.show_missed_and_blocked_attacks` [true/false] (default: false): Adds a second line to the battle messages to show more detail.
- `gui.pop_up_dialog_message_on_defeat` [true/false]: Show Anki popups when a wild Pokémon is defeated or your Pokémon levels up.

### HUD styling and bars

- `gui.hud_styling` [true/false] (default: true): Style the HUD. Disable it for plain text. HP and XP bars require Styling; their controls are unavailable when Styling is off. Selecting an unavailable bar control in web settings shows a reminder to enable Styling.
- `gui.hud_hp_bars` [true/false]: Show HP bars.
- `gui.review_hp_bar_thickness` [number]: Set HP bar thickness in units of 4 pixels: `2` = 8 px, `3` = 12 px, `4` = 16 px, and `5` = 20 px.
- `gui.hud_xp_bar` [true/false]: Show your main Pokémon's XP progress bar.
- `gui.xp_bar_location` [1/2]: Place the XP bar at the top (`1`) or bottom (`2`) of the reviewer.
- `gui.hud_xp_values` [true/false] (default: false): Show `XP: current/required`, independently of the XP bar and Battle Log. With Styling on, the values appear beside the XP bar, or on their own if the bar is hidden. With Styling off, they appear as plain text.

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
- `gui.hud_enemy_type` [true/false] (default: false): The wild Pokémon's types, such as Fire. They change if its type changes in battle, as with Protean.
- `gui.hud_better_iv` [true/false] (default: false): **IV+** beside the wild Pokémon when its IVs add up to more than those of any you own in its evolution line.
- `gui.hud_enemy_shiny_indicator` [true/false]: The name of a shiny wild Pokémon in gold. A star if names or Styling are off.
- `gui.hud_player_shiny_indicator` [true/false]: The name of your shiny main Pokémon in gold. A star if names or Styling are off.

**Player Status** (`gui.hud_player_status_badge`) and **Enemy Status** (`gui.hud_enemy_status_badge`) [true/false] (default: true): Show conditions such as Burned, and a faint, above your Pokémon and above the wild one. With Styling on, stat boosts always show beside them. With Styling off, these settings also show that Pokémon's stat multipliers and supported conditions such as `*ASLEEP` or `*BADLY POISONED` beside its details. Your Pokémon's conditions then need at least one visible detail: ID, generation, level, or name. Automatic battle hides the plain FAINTED line, but conditions can still appear. If you had turned off the earlier **Status** setting (`gui.hud_status_badge`), both start turned off.

**Status Style** (`gui.hud_status_style`) (default: `box`): **Box** (`box`) shows each condition in a box of its own color. **Minimal** (`minimal`) shows it as plain text. Needs Styling.

`gui.hud_owned_indicator` [true/false] (default: true): Mark wild Pokémon whose exact species or form you have caught before. With Styling on, this setting is called **Pokéball Icon** and shows a Pokéball. With Styling off, it is called **Captured State** and shows `[CAPTURED]` beside the opponent's name or status. The marker remains after you release, evolve, or trade away that Pokémon. New catches and incoming trades update it without a restart.

## Sound

- `audio.sounds` [true/false]: Play a Pokémon's cry when it appears.
- `audio.battle_sounds` [true/false]: Replay Pokémon cries during battle, including every 10 cards. Requires `audio.sounds`.
- `audio.sound_effects` [true/false]: Play sound effects for actions such as healing and dealing damage.

## Updates and background checks

- `misc.YouShallNotPass_Ankimon_News` [true/false]: Hide the update patch notes popup at startup when set to `true`.
- `misc.ssh` [true/false] (default: true): Allow automatic update checks and changelog downloads at startup. This setting is labelled **Allow Background Checks** (formerly **SSH Access**). Disable it if these checks cause connection errors, such as on restricted networks. Restart Anki after changing it. Sprite update checks run independently and remain enabled.
- `misc.ankiweb_updates` [true/false] (default: false): Let Anki offer new versions of Ankimon from AnkiWeb, in its own pop-up and in **Tools → Add-ons → Check for Updates**. While it is off, Ankimon tells you about new versions itself, through its [Update Manager](https://github.com/h0tp-ftw/ankimon/blob/main/docs/update_manager.md), and Anki only offers one if Ankimon fails to start. This setting is labelled **AnkiWeb updates**.

## Language

Set `misc.language` to the ID for your preferred Pokémon names and descriptions.

<table>
  <thead>
    <tr><th>ID</th><th>Language</th><th>Official</th></tr>
  </thead>
  <tbody>
    <tr><td>1</td><td>Japanese (Hiragana and Katakana)</td><td>Yes</td></tr>
    <tr><td>2</td><td>Japanese (Romaji)</td><td>Yes</td></tr>
    <tr><td>3</td><td>Korean</td><td>Yes</td></tr>
    <tr><td>4</td><td>Chinese (Traditional)</td><td>Yes</td></tr>
    <tr><td>5</td><td>French</td><td>Yes</td></tr>
    <tr><td>6</td><td>German</td><td>Yes</td></tr>
    <tr><td>7</td><td>Spanish</td><td>Yes</td></tr>
    <tr><td>8</td><td>Italian</td><td>Yes</td></tr>
    <tr><td>9</td><td>English</td><td>Yes</td></tr>
    <tr><td>10</td><td>Czech</td><td>No</td></tr>
    <tr><td>11</td><td>Japanese</td><td>Yes</td></tr>
    <tr><td>12</td><td>Chinese (Simplified)</td><td>Yes</td></tr>
    <tr><td>13</td><td>Portuguese (Brazil)</td><td>No</td></tr>
    <tr><td>14</td><td>Spanish (Latin America)</td><td>No</td></tr>
  </tbody>
</table>
