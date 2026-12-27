# Battle controls while reviewing

The first two buttons change when the **wild Pokémon** faints. Their keys work even when the [shortcut labels](#change-the-buttons-and-shortcuts) are hidden, as they are by default.

| Default key | While fighting | At 0 HP, if a choice is pending |
| --- | --- | --- |
| `5` | **Flee** on the next battle round. Press again to cancel. | **Defeat** for XP |
| `6` | Open **Items** | **Catch** for your collection |
| `9` | **Cycle Team** | **Cycle Team** |

![Flee is checked while an escape is queued. Items and Cycle Team are beside it.](screenshots/reviewer-battle-actions/hidden-reviewer-keys.png)

A blue **Flee** button with a checkmark means your escape is queued. A message says so too, but only the first three times on each computer. A round can take several cards. To leave immediately, spend a **Flee now** item: a Poké Doll, Poké Toy, Fluffy Tail or Smoke Ball. If [Shadow Tag blocks Flee](screenshots/reviewer-battle-actions/trapped.png), escape items move to the top of the list.

## Use an item without grading the card

Open **Items** and start typing a name, or press a number to pick that row. The same number again uses the item and closes the box, so `6` `1` `1` uses the first one. The reviewer shortcuts resume when the box closes.

| To do this | Use these keys |
| --- | --- |
| Find an item on any page | Type its name |
| Pick a row | `1`–`9`, `0` for row ten, `↑` and `↓`, or a click |
| Use or equip the item on that row | The same number or click again, or `Return` |
| Move to the previous or next page | `-` or `+` (`=` works too) |
| Go back to the card without using anything | `Esc`, or click outside the box |

For example, type `plate` to see the [matching rows](screenshots/reviewer-battle-actions/item-search.png), press `2` for the second one and `2` again to equip it. Equipping it returns the previous held item to your bag.

The text under the list explains the row you are on. The small green note beside the button says [what your Pokémon is holding](screenshots/reviewer-battle-actions/held-items.png). To see what that item does or to take it off, search for it or press `+`: it is the first item on the second page. [Dimmed rows](screenshots/reviewer-battle-actions/bag-items.png) cannot be used here. For **Bag only** items, open **Ankimon → Game → Item Bag**. Passive items work automatically. Gems, and berries other than status-curing berries and the six EV-reducing berries (Pomeg, Kelpsy, Qualot, Hondew, Grepa and Tamato), show [**Unavailable**](screenshots/reviewer-battle-actions/unavailable-items.png) until Ankimon supports their effects. You can still return one to the Bag if a Pokémon already holds it.

## Why the first page changes

The picker applies fixed rules each time it opens. Search keeps matches in the same order and renumbers the visible rows. Reopen **Items** after a change in HP, equipment or opponent to refresh the suggestions.

| Espeon needs 89 HP | Pikachu faces a Garchomp with 1 HP |
| --- | --- |
| ![Moomoo Milk restores the missing 89 HP.](screenshots/reviewer-battle-actions/battle-items.png) | ![Super Potion restores 58 HP. Lucky Egg, Light Ball and Air Balloon are also near the top.](screenshots/reviewer-battle-actions/battle-counters.png) |

- **Healing** favors the smallest heal that fills the bar, or the largest available heal if none can. Each row shows the HP you would recover. When you’re [missing just 4 HP](screenshots/reviewer-battle-actions/small-heal.png), a Potion can come first. At [full HP](screenshots/reviewer-battle-actions/full-hp.png), healing is disabled, except a Full Restore that would cure a status condition.
- **Cures status** marks an item that cures a condition your Pokémon has now. The most specific one is suggested first, and a cure for confusion alone last. Cures that wouldn’t help are dimmed.
- **↑ Sp. Atk** means Choice Specs boost Special Attack. **↑ Iron Tail** gives an example of a move that would be stronger than it is with your current gear. Air Balloon shows **vs Earthquake** because Garchomp knows Earthquake. The picker doesn’t predict the next attack.
- **8% catch** is the chance that a Poké Ball catches the wild Pokémon before it faints. Species that are hard to catch in the games are hard to catch here. Low HP and a status condition help, most of all sleep and freezing. Only a Master Ball is certain: a Quick Ball stops at 98%, an Ultra Ball at 95%, a Great Ball at 92% and the others at 90%. Some balls are better at the right time: Quick Ball before the first round, Timer Ball after many rounds, Dusk Ball at night, Nest Ball below level 30, Repeat Ball for a species you have caught before, Net Ball for Water and Bug types and Dive Ball for Water types. You can throw one ball each battle round. After a catch you wait for the next round too, so a Quick Ball has no bonus on the Pokémon that appears. Until then the row says **Next turn**. A catch adds it to your collection without XP, and a new wild Pokémon appears. A miss uses up the ball. The ball with the best chance comes first, but a Master Ball comes last.
- **HP/turn** marks gradual healing from items like Leftovers. **↑ Speed** means a Choice Scarf could change who moves first.
- **↑ XP** can appear on Lucky Egg when the opponent has a quarter of its HP or less and defeating it could earn extra XP. **↑ Cash** marks gear that could increase the next review’s payout under the daily limit.

A crowded first page makes room for different effects and an escape before repeating similar equipment.

## Change one automatic battle

With **Automatic Battle** enabled, open [**More**](screenshots/reviewer-battle-actions/more-menu.png) with `M` before the wild Pokémon faints. Choose **Catch at 0 HP** or **Defeat at 0 HP** for this encounter. Choose the checked action again to clear it. In Manual mode these choices are disabled until the wild Pokémon faints.

For one key press instead, open **Ankimon → Settings… → Shortcuts** and give **Catch** or **Defeat** its own key. With **Catch if uncollected**, for example, a Catch key saves a Pokémon you already own from being defeated. Press it at any time during the fight, and again to cancel. It works for this Pokémon only.

![Catch is on 7. Defeat has no key yet and waits below the number row.](screenshots/settings/shortcuts.png)

**Defeat at 0 HP can override shiny and wishlist auto-catches.** Pokémon protected by enabled **Always Catch Tiers** are still caught.

## Change the buttons and shortcuts

Open **Ankimon → Settings… → Shortcuts**. [**Shortcut Labels**](screenshots/reviewer-battle-actions/shortcut-labels.png) controls what you see. All keys stay active.

| [Label setting](screenshots/reviewer-battle-actions/shortcut-options.png) | Card (`5`, `6`, `9`) | Items (`1`–`9`, `0`) |
| --- | --- | --- |
| **Hide reviewer keys** (default) | Hidden | Shown |
| Show all | Shown | Shown |
| Hide item keys | Shown | Hidden |
| Hide both | Hidden | Hidden |

[**Show Pokémon Buttons**](screenshots/reviewer-battle-actions/button-settings.png) defaults to **On**. **Disabled** hides the buttons and keeps the shortcuts above. **Legacy** keeps Defeat and Catch throughout battle, so `6` no longer opens Items. In any mode, **Ankimon → Game → Flee from Wild Pokémon** queues or cancels an escape.

To reassign `5`, `6` or `9`, open **Ankimon → Settings… → Shortcuts**, drag an action to another key and save your changes. Actions on used keys swap. To put **Catch** back on `6`, drag it there and then give **Items** another key. To remove a key, drag its action off the keyboard, or click the action and press Backspace. The label setting applies to your new keys too.

If **Cycle Team** does nothing, open **Ankimon → Collection → Pokémon Team**. Set **Rotation** to include at least two team members.

See the [settings reference](../src/Ankimon/config.md#keyboard-shortcuts) for the configuration keys and [automatic battle rules](../src/Ankimon/config.md#battles).
