# Gameplay & System Notes

Detailed reference notes on Ankimon's catching, training, evolution, startup, and backup behavior. For getting started, see [How to Start](HowToStart.md) and [Battle Controls](reviewer-battle-actions.md).

---

## Catching & Ankidex

- **Ankidex history:** Your Ankidex remembers each form you catch or receive in a trade, even after you release, evolve, or trade it away. The reviewer Poké Ball indicator and encounter Capture Requirements use this history. Seeing a Pokémon alone does not count as catching it.
- **Catch if uncollected:** Open **Wild Pokémon → Catching → Automatic Battle** in the web settings (or **Battle → Automatic Battle** in the native settings window) and select **Catch if uncollected**. By default, **Current collection (Living Dex)** catches a form again when you no longer own a copy. To skip forms you have already caught, open **What Counts as Collected?** and choose **Ankidex history**.
- **Poké Balls:** Throw a Poké Ball from the Bag or the reviewer's Items list to catch a Pokémon before it faints. The shop stocks Poké Balls every day, with better balls appearing more often as your trainer level rises, and you can also find balls while reviewing.
- **Escape items:** Use an escape item from the Bag to leave a battle and encounter a new Pokémon. A successful escape uses one item; if the encounter cannot be replaced, Ankimon reports whether the item was returned to your Bag.

---

## Training, XP Share & Movesets

- **XP Share moveset dialog:** XP Share saves earned XP and friendship before opening a level-up moveset dialog. Cancelling or encountering a dialog error keeps those rewards. Confirming updates only the moves, preserving mobile rewards and other edits saved while the dialog was open. Evolution checks then use the latest saved Pokémon and moves.
- **Selecting four moves:** In the XP Share moveset dialog, select exactly four distinct moves to confirm. Duplicate spellings that differ only in capitalization, spaces, or hyphens count as one move and appear once. Each confirmed move is retained once, with retained moves keeping their original slots where possible. If fewer than four distinct moves are available in total, new moves are learned automatically without a dialog.
- **Stale dialogs & re-teaching moves:** If the recipient was released, its species or moves changed, or you switched saves while the dialog was open, the old move choice is skipped. To teach skipped or declined moves later, open **Ankimon → Collection → Pokémon PC**, choose the Pokémon, and click the move to replace.
- **EV training:** Use vitamins, wings, mochi, and effort candies from the Bag to train your main Pokémon's EVs (effort values). The item is consumed and the training is saved together — if validation or saving fails, your item and Pokémon remain unchanged. If mobile reviews are being resolved, wait for them to finish and try again. An item is still consumed when the EV caps (252 per stat, 510 total) prevent any gain.
- **HP training mid-battle:** HP training recalculates maximum HP without healing or reviving your Pokémon. Trained stats and the reviewer HP display update immediately. Training during an encounter preserves current HP, boosts, statuses, moves, held items, and field conditions, including copied stats from Transform and Aegislash's active stance.

---

## Evolutions & Web Bag Search

- **Level vs. item evolutions:** In Pokémon details, a ready level evolution has an **Evolve** button even when an item evolution is also available; item requirements appear as hints. Use evolution items from the Bag, not the Pokémon details screen.
- **Regional item evolutions:** If the same item can evolve a Pokémon into both a regional and a standard form, the active region's form takes priority; otherwise the standard form is chosen. Regional item evolutions with no standard alternative for that item remain available in any region.
- **Searching Pokémon in the Bag:** When choosing a Pokémon for an item in the web Bag, search by its custom nickname, localized species name, or English species name (including internal names such as `wooperpaldea`). Custom nicknames remain separate from species names; automatically assigned English names do not replace localized species names.

---

## Startup & Backups

- **Startup and automatic dialogs:** Ankimon's background startup checks run independently of Anki's collection work. Startup dialogs, automatic update notifications, and automatic monthly-challenge dialogs wait until an Anki profile is open, Anki's progress indicator has finished, and other modal dialogs have closed. These prompts may therefore appear after startup sync completes.
- **Legacy save migration:** Migrating a legacy save preserves `mypokemon.json` and `mainpokemon.json` and only archives them once the import is verified successful, so a failed or cancelled migration is safe to retry. Still, backing up your files before major updates is always recommended.
- **Backup Manager archive migration:** Legacy backups move from `ankimon_backups` beside the add-on to `Ankimon_Backups` in the current Anki profile. This archive migration runs in the background without delaying Ankimon's startup readiness; the rolling safety backup still runs before save migration. If that move is interrupted, Ankimon preserves originals whose copies cannot be verified and protects the migration's recovery copies from deletion; unrelated backups can still be deleted or rotated. Restore and Delete selections remain usable after a backup moves (if migration is running when you select one, try again shortly).
