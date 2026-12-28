# What changed in Ankimon 2.9

What a returning player notices after updating from Stable 2.03 to Stable 2.9.0, and what 2.9.1-E adds.

## What is different since Ankimon 2.03?

Stable 2.9.0 (26 December 2026) is the first Stable version after 2.03. The things you notice first:

- Most windows look different, and they have a light and a dark mode.
- The **Ankimon** menu is sorted in a new way.
- During a fight you see **Flee** and **Items** instead of Defeat and Catch.
- Poké Balls really catch wild Pokémon.
- Mega and Gigantamax Pokémon can appear in the wild.
- Phone and AnkiWeb reviews count as battles.
- **AnkiSync** replaces the old AnkiWeb Sync setting.
- The shop has Poké Balls and status cures every day, and more stock as your trainer level rises.
- You can open gift codes.

Your Pokémon, items, cash, badges and settings stay when you update. 2.9.1-E (27 December 2026) is an Experimental version with a few more things on top.

## Where did the menu items go after the update?

Everything is still in the **Ankimon** menu, but many entries moved in 2.9.0.

| 2.03 | Since 2.9.0 |
| --- | --- |
| Collection → Itembag | **Game → Item Bag** |
| Collection → Open Pokedex | **Collection → Ankidex** |
| Game → Choose Pokemon Team | **Collection → Pokémon Team** |
| Game → Choose Trainer Sprite | **Profile → Choose Trainer Sprite** |
| Game → Backup Manager | **Saves & Backups → Backup Manager** |
| Game → Ankimon Leaderboard | **Community → Trainer Leaderboard** |
| Ankimon Leaderboard Credentials | **Settings… → Online → Leaderboard** |
| Game → Logger | **Tools → View Logs** |
| Help → Download Resources | **Tools → Download Resources** |
| Help → Ankimon File Checker | **Tools → Check Add-on Files** |
| Help → Check Effectiveness Chart | **Charts → Type Effectiveness** |
| Export | **Share Pokémon** |

## Why does Ankimon look so different?

2.9.0 redrew most windows in one pixel style: Items, Ankidex, Team, Pokémon PC, Profile, Settings, Mobile & Web Reviews, Update Manager and Backup Manager. The Pokémon and battle display on your cards looks different too.

- These screens share one window. Click the title in the top left corner to go to another screen.
- For light or dark mode, open **Ankimon → Settings… → General → Color theme**. **Match Anki** is the default and follows Anki.
- To choose what appears on your cards, open **Ankimon → Settings… → HUD & reviewer → Elements**. Turn off **Styling** there for plain text without bars.
- To hide sprites everywhere except in the battle window, turn off **Show sprites** in **Ankimon → Settings… → Look & sound → Sprites**.

You can't switch back to the old windows.

## Do Poké Balls work now?

Yes, since 2.9.0. In 2.03 a ball could say that it caught the Pokémon, but the Pokémon never reached your collection.

- Throw a ball before the wild Pokémon faints: press `6` for **Items**, or use **Ankimon → Game → Item Bag**. Each ball shows its chance.
- Low HP and a status condition raise the chance. Only a Master Ball always works.
- You can throw one ball in each battle round. A miss uses up the ball.
- The shop has 10 Poké Balls every day for 200¥ each.

You don't need balls. When a wild Pokémon faints, you can still catch it for free, as before. A ball helps when your own Pokémon is about to faint, or when you don't want to wait.

## Where are the Defeat and Catch buttons during a battle?

They appear when the wild Pokémon has 0 HP. Until then the same places show **Flee** and **Items**, since 2.9.0.

| Key | While it fights | At 0 HP |
| --- | --- | --- |
| `5` | Flee, or cancel it | Defeat |
| `6` | Items | Catch |
| `9` | Next teammate | Next teammate |

These are the default keys. Change them in **Ankimon → Settings… → Shortcuts**.

If you want the old buttons back, set **Action buttons** on the same page to **Legacy**. Then Defeat, Catch and Cycle Team always show, and `6` doesn't open Items. **Disabled** hides the buttons, but the keys still work.

If neither Defeat nor Catch appears, automatic battle is on and decides for you: **Ankimon → Settings… → Wild Pokémon → Catching → When a wild Pokémon faints**.

## Can I find Mega, Gigantamax and Paradox Pokémon now?

Yes. Mega and Gigantamax Pokémon appear in the wild since 2.9.0, and Paradox Pokémon are now a rare kind of their own. Paradox Pokémon are from Gen 9, which is off by default: turn it on under **Ankimon → Settings… → Wild Pokémon → Encounters → Enabled generations**. In 2.03 only Baby, Ultra, Legendary and Mythical Pokémon were rarer than normal ones.

Your main Pokémon needs a certain level for each:

| Kind | Main Pokémon's level |
| --- | --- |
| Ultra Beast | 30 |
| Legendary | 50 |
| Paradox | 55 |
| Mega | 60 |
| Gigantamax (gmax) | 65 |
| Mythical | 75 |

- You also need 40% of your **Daily review goal** that day before any rare Pokémon can appear. From 80% the chances are best.
- For a Mega or Gigantamax Pokémon you must have caught its normal form first.
- Automatic battle always catches the rare kinds that you choose under **Ankimon → Settings… → Wild Pokémon → Catching → Always catch**.

## What changed for moves?

- **Changing moves:** open **Ankimon → Collection → Pokémon PC**, click a Pokémon and choose the **Moves** tab. Click a move to replace it, with a level-up move or one of your TMs.
- **No more questions at level-up:** turn on **Ankimon → Settings… → Training → XP and rewards → Auto move replacement**. Ankimon then picks the best four moves by itself.
- **Move locks:** with that setting on, each move has a lock. A locked move is never replaced. Moves that you teach yourself are locked at once.
- **Smart Battle:** **Ankimon → Settings… → Battle → Smart Battle** picks the best move and team member for you. It halves the XP you get.

All of these are in Stable since 2.9.0. Many moves and abilities were fixed as well. Dragon Rage and Sonic Boom, for example, now do their fixed damage.

## What changed for evolution?

The **Evolution** tab in the Pokémon PC shows what your Pokémon can become and what is still missing. Open it with **Ankimon → Collection → Pokémon PC**, click a Pokémon, then **Evolution**.

- Since 2.9.0 Ankimon counts special conditions, such as using a move 20 times. That is how Stantler becomes Wyrdeer, with Psyshield Bash.
- By default only uses that hit count. To count misses too, turn on **Ankimon → Settings… → Training → Evolution → Count missed moves**.
- Since 2.9.1-E the tab has an **Evolve** button that also uses evolution items. The button says which item it uses up. In 2.9.0 you use the item from **Ankimon → Game → Item Bag**.
- For evolutions at day or night, Ankimon uses your computer's time zone unless you change it on the same settings page.

## What changed in the shop and with items?

- The daily limit of 400¥ is the same as in 2.03, but phone reviews have 400¥ of their own.
- The shop sells 10 Poké Balls and 3 of each basic status cure every day, for 200¥ each.
- The random stock is no longer always 3 items and 3 TMs. You get one more of each for every 5 trainer levels.
- Antidotes, Full Heals and berries that cure a condition work from the Bag.
- Escape items, such as Poké Toy and Smoke Ball, end a battle at once.
- Vitamins, wings, mochi and candies train the EVs of your main Pokémon.
- An item wishlist tells you when something you want is in the shop.

All of this is in Stable since 2.9.0. Selling items from the Bag comes in versions after 2.9.1-E.

## Where did the AnkiWeb Sync setting go?

It is gone. **AnkiSync** replaces it: **Ankimon → Saves & Backups → AnkiSync…**. It is in Stable since 2.9.0.

The old setting guessed which computer had the newer save, and it could pick the wrong one. AnkiSync asks you when two saves differ.

- AnkiSync starts off, even if you used AnkiWeb Sync in 2.03. You have to pair your computers once.
- Update Ankimon on all of them before you pair.
- Use the same AnkiWeb account on each, with media sync turned on in Anki.

2.9.1-E redrew the AnkiSync window, and you pair with six words instead of twelve. Computers that you paired before stay paired.

To move a save by hand, use **Export Save File…** and **Import Save File…** in the same menu.

## Where are my backups after the update?

Open **Ankimon → Saves & Backups → Backup Manager**. Your old backups are there too.

- The folder moved. It was `ankimon_backups` beside the add-on. Since 2.9.0 it is `Ankimon_Backups` in your Anki profile folder, so it stays even if you delete the add-on.
- Ankimon makes a backup when Anki closes and keeps the newest five automatic ones.
- Backups that you make yourself stay until you delete them.
- For a backup each time Anki opens too, turn on **Ankimon → Settings… → General → Startup backups**. It also keeps automatic backups for 14 days. In 2.9.0 and older this setting is called **Developer mode**.

## How do updates work since 2.9.0?

Open **Ankimon → Help → Check for Updates**. The Update Manager has three tabs:

| Tab | What it is |
| --- | --- |
| **Stable** | Tested the longest |
| **Experimental** | Gets changes first, with more bugs. Its versions end in **-E** |
| **Pre-release** | Changes that aren't released at all yet |

- **Notify me about** decides which of them Ankimon tells you about.
- Anki's own **Check for Updates** in the add-ons window leaves Ankimon out by default. To get Stable versions that way, turn on **Ankimon → Settings… → General → AnkiWeb updates**.
- Pictures update in the **Sprites** part of the Update Manager.

Make a backup before you go from Experimental back to Stable. An older version can have trouble with a newer save.

## Why does the update to 2.9.0 stop with an error on Windows?

Windows doesn't let Anki replace Ankimon while Ankimon is running. Your Pokémon are safe. Do this:

1. Close Anki.
2. Hold **Shift** while you start Anki, until its window opens. Anki then starts without add-ons.
3. Go to **Tools → Add-ons → Check for Updates** and update Ankimon.
4. Restart Anki normally.

**Don't delete Ankimon to install it again. That deletes your Pokémon too.**

On Mac and Linux the normal update works. This is fixed in 2.9.1-E, so once you have that version or a newer one, later updates work on Windows too.

## Do phone reviews count now?

Yes, since 2.9.0. In 2.03 only cards you answered on the computer counted.

1. Review on your phone or on AnkiWeb, then sync there.
2. Open Anki on your computer and sync.
3. Open **Ankimon → Mobile & Web Reviews**. A number in front of the name shows how many reviews wait.
4. Choose **Start Replay** to watch each battle and pick Catch or Defeat, or **Auto-Resolve All** to finish them all at once.

You get XP, catches and cash for them, but no item drops. Ankimon doesn't run on the phone itself, so you see no Pokémon there.

If you did something by mistake, **Undo** on the same page takes back the last action, as long as you haven't used up its rewards.

To turn this off, use **Ankimon → Settings… → Online → Mobile reviews → Mobile and web reviews**.

## Where did my old settings go?

Many settings have another name now. You can type the old idea into the search field in **Ankimon → Settings…**.

| 2.03 | Since 2.9.0 |
| --- | --- |
| Styling in Reviewer, HP Bar Configuration, XP Bar Configuration | **HUD & reviewer → Elements** |
| Show GIFs in Collection | **Look & sound → Sprites → Animated sprites** |
| Automatic Battle | **Wild Pokémon → Catching → When a wild Pokémon faints** |
| SSH Access | **General → Check for updates** |
| Ankimon Leaderboard | **Online → Leaderboard → Sync leaderboard** |
| Key for Defeat, Key for Catching | **Shortcuts → Battle keys** |
| Developer Mode | **General → Startup backups** (this name since 2.9.1-E) |
| AnkiWeb Sync | gone, use **AnkiSync…** |
| Card Max Time | gone |

## What did 2.9.1-E change?

2.9.1-E is an Experimental version from 27 December 2026. Compared with 2.9.0:

- **Evolve with an item in the Pokémon PC.** The **Evolution** tab has a button for it.
- **AnkiSync has a redrawn window.** You pair computers with six words.
- **Gifts can be locked** until you reach a certain trainer level.
- **Updates work on Windows** without the Shift trick.
- **Cash and levels no longer go back to 0** when Ankimon can't read your settings for a moment.
- **Developer Mode is now called Startup backups.** It does the same as before: a backup each time Anki opens. It doesn't turn on any developer tools.
- Minior, Maushold and Pokémon without any moves get their moves back.

To get it, open **Ankimon → Help → Check for Updates** and choose the **Experimental** tab.
