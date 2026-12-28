# Fix a problem

What to do when Ankimon shows an error, doesn't start, loses something or gets in the way. Many problems are gone after an update, so start with the first section.

## How do I update Ankimon, and how do I see my version?

1. Open **Ankimon → Help → Check for Updates**. The left panel, **Installed**, shows your version.
2. Choose the **Stable** or **Experimental** tab.
3. If the right panel is newer than yours, press the **Install** button. Your Pokémon, items and settings stay.
4. Restart Anki. The old version runs until you do.

**Ankimon → Help → Version & Release Notes** shows your version too, in the title of its window.

In older versions the menu entry has another name: **Ankimon → Help → Update Ankimon** before 2.6.0-E, and **ankimon_update_button** in 2.03.

Anki's own **Tools → Add-ons → Check for Updates** leaves Ankimon out since 2.7.2-E. To get Stable versions there as well, turn on **AnkiWeb updates** in **Ankimon → Settings… → General**. On Windows, updating 2.9.0 or older that way can stop with "Access is denied".

## What is the difference between Stable, Experimental and Pre-release?

They are the three tabs under **Ankimon → Help → Check for Updates**, from safest to riskiest.

| Tab | What you get |
| --- | --- |
| **Stable** | Tested the longest. New features arrive later. Example: 2.9.0 |
| **Experimental** | New features and fixes first, with more bugs. The number ends in -E. Example: 2.9.1-E |
| **Pre-release** | Changes that haven't been released at all. They can break things. |

A fix usually reaches Experimental first and Stable with its next version. Compare the numbers: 2.9.1-E contains everything from 2.9.0.

**Notify me about** on the same page only decides which updates Ankimon tells you about. It never installs anything. **Pause for a week** hides those messages.

Make a backup before you install a Pre-release: **Ankimon → Saves & Backups → Backup Manager → Create new backup**.

## How do I go back to an older version, or from Experimental to Stable?

1. Make a backup first: **Ankimon → Saves & Backups → Backup Manager → Create new backup**.
2. Open **Ankimon → Help → Check for Updates** and choose the **Stable** or **Experimental** tab.
3. Click the version number in the right panel and pick another one from the list.
4. Press **Install**, then restart Anki.

The page marks a version as **Older** if it is older than yours. An older version may not understand a save that a newer one has changed, so newer features and data may not work in it.

If you only want to leave Experimental, you don't have to go back. Set **Notify me about** to **Stable**, keep your version, and update when a newer Stable comes out.

## Should I delete Ankimon and install it again?

No. Your save is inside the add-on's folder, so deleting Ankimon in **Tools → Add-ons** deletes your Pokémon too. To repair it, install the same or a newer version over it. That keeps your save.

If you already deleted it:

1. Don't empty your computer's trash. Look there for a folder named **1908235722** and copy it to a safe place.
2. Install Ankimon again and start Anki.
3. Open **Ankimon → Saves & Backups → Backup Manager**. Your backups are kept outside the add-on, so they should still be there. Pick the newest one from before the deletion and press **Restore**.
4. If no backup is listed, choose **Ankimon → Saves & Backups → Import Save File…** and pick **ankimon.db** in the **user_files** folder of the copy from the trash.

Both take effect after you restart Anki.

## Error "_wrapped_tooltip_with_colour() got an unexpected keyword argument 'lines'"

Update Ankimon to 2.7.1-E or newer, then restart Anki. Any later Stable or Experimental version has the fix too, for example 2.9.0. Use **Ankimon → Help → Check for Updates**.

The error comes up again and again during reviews in Ankimon 2.7.0-E if you also have the Onigiri add-on. It has nothing to do with your remote, keyboard or settings.

It isn't harmless: each turn stops before a Pokémon can faint, so you get no catches and no XP while it lasts. Your save isn't damaged.

You can keep Onigiri. If you can't update right away, turn Onigiri off in **Tools → Add-ons** and restart Anki.

## Ankimon doesn't start after an update, or "poke_engine" is missing

You see "Add-on Startup Failed", an error with **poke_engine**, or "Ankimon's battle engine is missing or incomplete". Some game files are missing, for example because Anki was closed while an update was still downloading. Your Pokémon are safe. **Don't delete Ankimon**, or you lose them.

1. In **Tools → Add-ons**, select Ankimon and press **View Files**. Copy the **user_files** folder to a safe place.
2. Download **Ankimon.ankiaddon** of the newest version from github.com/h0tp-ftw/ankimon/releases. Don't take "Source code (zip)": the battle engine isn't in it.
3. Close Anki and open the downloaded file. Or choose **Tools → Add-ons → Install from file** in Anki.
4. Restart Anki.

The updater in 2.8.0-E and older could cause this. Since 2.8.1-E, Ankimon checks the engine before it changes anything, and at startup it repairs a missing one from its own copy if it can.

## Windows: "WinError 5 Access is denied" when I update Ankimon

Your Pokémon are safe. Windows doesn't let Anki replace files that Ankimon has open. It happens when Anki does the installing (**Tools → Add-ons → Check for Updates** or **Install from file**) and your installed version is 2.9.0 or older, 2.03 included.

1. Close Anki.
2. Hold **Shift** while you start Anki, until its window opens. This starts Anki without add-ons.
3. Go to **Tools → Add-ons → Check for Updates** and update Ankimon.
4. Restart Anki normally.

Or download **Ankimon.ankiaddon** from github.com/h0tp-ftw/ankimon/releases, close Anki and open the file.

**Don't delete Ankimon to install it again. That deletes your Pokémon.**

Once 2.9.1-E or newer is installed, later updates through Anki work. Ankimon's own updater (**Ankimon → Help → Check for Updates**) isn't affected, because it leaves your save where it is.

## "Backup error" at startup: "backup_3" can't be deleted

Update to 2.7.0-E or newer (Stable: 2.9.0). Your save is fine, and you can keep playing.

The message says "Backup error:" and "Access is denied", with a path that ends in **user_files\backups\backup_3**. Every two weeks Ankimon replaces its oldest safety copy when Anki starts. On Windows, a virus scanner or another program can hold on to a file in it. Older versions then showed an error and made no new copy.

Since 2.7.0-E, Ankimon tries again for a moment. If Windows still refuses, it skips the copy without a message and tries at the next start.

These copies are separate from the ones in **Ankimon → Saves & Backups → Backup Manager**, which Ankimon makes each time you close Anki.

## AnkiSync says I should sign in or turn on media sync, but I already did

First check that you really are signed in and that media sync is on in Anki's preferences. If so, log out of sync in Anki's preferences, sign in again and restart Anki. If the message stays, an old save is the likely cause: "Sign in to Anki sync and enable media sync. Wait for any restore or media recovery to finish."

Versions before 2.4-E had an AnkiWeb Sync option, which left a file named **ankimon.db** in Anki's media folder. While Ankimon copies that file at startup, media sync is paused, and AnkiSync mistakes the pause for being signed out. A newer save from your other computer may then not load.

This is fixed in versions after 2.9.1-E. Until you have one:

1. Open **Ankimon → Saves & Backups → Backup Manager → View backup files**. The folder **collection.media** is next to the one that opens.
2. Quit Anki.
3. Move **ankimon.db** out of **collection.media** to a safe place. Don't delete it. It can hold old progress.
4. Start Anki and sync.

## "GitHub's hourly limit is used up" when I check for updates or sprites

Wait until the time in the message, then check again (close the window and open **Check for Updates** again if there is no **Try again** button). GitHub allows 60 requests an hour without an account, shared by everyone on your network. A VPN, a school or a phone network can use them up without you.

If it keeps happening:

- Press **Add GitHub token** in the message. A token is free and raises the limit to 5,000 an hour.
- Try another network.
- Update to 2.7.0-E or newer. It asks GitHub far less often, and can install a version even while the limit is used up.

If all your sprites are missing, use **Ankimon → Tools → Download Resources** instead. This download doesn't count toward the limit.

You can also get a version by hand: download **Ankimon.ankiaddon** from github.com/h0tp-ftw/ankimon/releases, close Anki and open the file.

## How do I add a GitHub token?

You need a free GitHub account with a confirmed email address. The token goes into the Update Manager, not into Ankimon's Settings.

1. Open **Ankimon → Help → Check for Updates** and choose **Developer** on the left.
2. Under **Access and safety**, click **GitHub token**, then **Create token**. GitHub opens in your browser with the name filled in. Sign in if it asks.
3. Choose an expiration date. For repository access, read-only access to public repositories is enough. Add no permissions.
4. Press **Generate token** and copy it. GitHub shows it only once.
5. Paste it into the box in Ankimon and press **Save**. You should see "GitHub token saved".

On a Mac, Ankimon may ask how long to keep it. Choose **Permanently** and enter your Mac password.

A token is like a password. Never post it or show it in a screenshot. Ankimon takes one since 2.6.0-E.

## Ankimon rejects my GitHub token

The message under the box says why:

| Message | What to do |
| --- | --- |
| "Paste just the token…" | There is a space or an extra word in it. Copy only the token, with the copy button on GitHub. |
| "GitHub rejected this token" | It is incomplete, deleted or expired. Make another one. Don't type it by hand, one wrong letter is enough. |
| "GitHub blocked verification" | It can't read public repositories, or GitHub is refusing requests for now. Check the access or try later. |
| "Could not reach GitHub" | Check your connection. |
| "Could not update the token" | Your system's password store didn't save it. |

If the row says **Expired**, Ankimon goes on without the token until you replace it. If it says **This session**, you have to enter it again after restarting Anki.

You find the row in **Ankimon → Help → Check for Updates → Developer → GitHub token**.

## Pokémon sprites are missing or don't download

**All or most pictures are missing:**

1. Open **Ankimon → Tools → Download Resources**.
2. Tick the box, press **Proceed**, then **Start Download**. If it fails, press **Retry Download**. Pictures you already have stay.
3. Restart Anki.

If it says "Sprites already downloaded and verified", use the next way.

**Some pictures are missing, such as those of added forms:** open **Ankimon → Help → Check for Updates → Sprites**, press **Check for updates**, then **Install update**. Pokémon you already caught get the pictures too. You don't need to catch them again. Installing a version also brings its sprites since 2.7.0-E.

**No pictures during reviews:** they may be turned off. Check **Show sprites** in **Ankimon → Settings… → Look & sound → Sprites**, and the two sprites in **HUD & reviewer → Elements**.

## The HUD, sprites or HP bars are gone during reviews. How do I bring them back?

1. Press **8** while a card is open. This key hides and shows the HUD. Before 2.8.0-E, typing an 8 into an answer did that too.
2. Open **Ankimon → Settings… → HUD & reviewer → Layout**. **Battle layout** must not be **Hide HUD**, and **Start with HUD hidden** should be off.
3. In **HUD & reviewer → Elements**, turn on what you miss. The HP and XP bars also need **Styling**.
4. In **Look & sound → Sprites**, turn on **Show sprites**. When it is off, sprites and the HP and XP bars are hidden everywhere except in the battle window.
5. Press the **Save** button at the bottom.

If only the Flee, Items and Cycle Team buttons are gone, set **Action buttons** to **On** in **Ankimon → Settings… → Shortcuts**.

## How do I hide the HUD, sprites or pop-ups while I study?

To hide the whole HUD at once, press **8** while a card is open. Press it again to bring it back. You still battle and earn rewards.

To change it for good, open **Ankimon → Settings…**, then press the **Save** button at the bottom:

| To hide | Setting |
| --- | --- |
| The HUD | **HUD & reviewer → Layout → Battle layout → Hide HUD**, or **Start with HUD hidden** |
| Single parts, such as names or bars | **HUD & reviewer → Elements** |
| All battle messages and reward pop-ups | **HUD & reviewer → Messages → Review pop-ups** |
| The window for items you receive | **HUD & reviewer → Messages → Item alert** |
| Pictures in all of Ankimon | **Look & sound → Sprites → Show sprites** |
| The buttons below the card | **Shortcuts → Action buttons → Disabled** |

With **Review pop-ups** off, you still get asked about moves and evolutions.

## Space or the answer keys stop working after I find an item

The item window has taken the keyboard. Press **Esc** to close it, or click the card, and the keys work again.

Ankimon opens this window when you find an item during reviews. To stop it, open **Ankimon → Settings… → HUD & reviewer → Messages**, turn off **Item alert** and press the **Save** button at the bottom. You still get every item. It goes into **Ankimon → Game → Item Bag**.

Items on your Item Wishlist still open a pop-up then. Turn off **Wishlist item alert** as well if you don't want that.

This is a known problem, and it isn't fixed in 2.9.1-E.

**Esc** also closes the Items list (key **6**) without using anything and takes you back to the card.

## A shortcut key does nothing, or clashes with one of Anki's keys

Keys during reviews, unless you changed them:

| Key | What it does |
| --- | --- |
| **5** | Flee, or Defeat at 0 HP |
| **6** | Items, or Catch at 0 HP |
| **8** | Hide or show the HUD |
| **9** | Cycle Team |

**5** and **6** replace Anki's keys for card audio. To move them, open **Ankimon → Settings… → Shortcuts**, drag the action to another key and press the **Save** button at the bottom. You can't use 1 to 4, 8, - or =.

Don't use T, B, D, A, S or Y. Anki uses them, and then neither may work.

**Ctrl+Shift+P** (battle window) can clash with Anki's **Switch Profile**, so that nothing opens. Use **Ankimon → Game → Battle Window**, or change **Open or close Ankimon** on the Shortcuts page and restart Anki. This isn't fixed in 2.9.1-E.

If **9** does nothing, put at least two Pokémon in **Ankimon → Collection → Pokémon Team** and set **Rotation** there to two or more.

## My cash, trainer level and settings are back to 0 after an update

Your Pokémon, items and badges aren't affected. There are two known causes.

**You updated from 1.41-E or older.** Those versions kept cash, trainer level, name and settings in another place, and later ones didn't look there. Fixed in 2.9.0, but only if you go straight from the old version to 2.9.0 or newer. If you already started a version in between, the old values aren't taken over.

**Ankimon couldn't read your settings when Anki started**, for example because a virus scanner or a sync program held the save. Before 2.9.1-E, the defaults were then saved over your values. Since 2.9.1-E, Ankimon tells you, saves nothing, and has your values again after you restart Anki.

If the values are lost, restore a backup from before: **Ankimon → Saves & Backups → Backup Manager → Restore**. It brings back the whole save of that day, so what you did since then is lost.

## My Minior or Maushold has no moves, or only uses Splash or Struggle

Update to 2.9.1-E or newer and restart Anki. When Ankimon starts, it gives moves to every saved Pokémon that has none, and to a Minior or Maushold that knows only Struggle. The moves fit its level.

You don't have to catch it again. Its level, XP and everything else stay as they are.

These two were caught without moves in versions before 2.5.2-E. Wild ones have moves since then, but the ones you already had were not repaired until 2.9.1-E. Stable 2.9.0 doesn't have this repair.

You can change the moves in **Ankimon → Collection → Pokémon PC**: select the Pokémon and click the move you want to replace.

## The tall grass reward says "That didn't work. Please try again."

Press **Not now**, restart Anki and wait for the pop-up before you start reviewing. A failed try doesn't use up the reward: it is offered again at each start of Anki, but not while you are reviewing. If the pop-up never comes back, look in **Ankimon → Collection → Pokémon PC**. The Pokémon may have arrived after all.

The pop-up is called **Your reward**, with the text "Something moves in the tall grass." You get it once per save for updating Anki itself (not Ankimon) to 26.11 or newer. It has to be on the computer where Ankimon saw the older Anki.

Why it fails for some players isn't known, and 2.9.1-E has no fix. If it fails again, open **Ankimon → Tools → View Logs** right away and report it with the last lines.

It is one random Pokémon at the level of your main Pokémon, usually a common one. The chance of a rare one is your trainer level in percent, up to 50%.

## The leaderboard doesn't load, or I can't register or show up on it

If leaderboard.ankimon.com shows an error such as "502 Bad Gateway", the website is down. Nothing is wrong with your game, and you can only wait. The website runs separately from the add-on.

If the website works but you aren't on it:

1. Register on the website and copy your API key.
2. Open **Ankimon → Settings… → Online → Leaderboard**. Turn on **Sync leaderboard** (it is off by default), and enter your **Username** and **API key**.
3. Press the **Save** button at the bottom and review some cards.

Ankimon sends your numbers when Anki starts and at most once a minute while you play. If the website can't be reached or the key is wrong, you see no message. It tries again later.

After you import a save file, you have to enter the username and key again.

## Anki freezes at the first start after I updated from 2.03

Wait, and don't force Anki to close. It happens once, and nothing is lost.

If you updated from 2.03 to a version from 2.8.0-E to 2.8.2-E, Ankimon saves almost every Pokémon again at the first start, one by one. Anki doesn't react in the meantime and shows no message. With thousands of Pokémon it took up to 47 seconds in tests, and a slow computer can need longer.

Since 2.9.0 it saves them in groups, so you shouldn't notice it. The best way is to go from 2.03 straight to 2.9.0 or newer.

On Windows, Anki's own update of 2.03 can stop with "WinError 5 Access is denied". Then hold **Shift** while you start Anki, and update in **Tools → Add-ons → Check for Updates**.

## How do I restore a backup?

1. Open **Ankimon → Saves & Backups → Backup Manager**.
2. Pick a backup by its date, lead Pokémon and trainer, and press **Restore**. Confirm with **Restore**.
3. Press **Close Anki**, then open Anki again. The backup loads at that start.

The backup replaces your whole Ankimon save: Pokémon, items, cash, level and settings. Your Anki cards and reviews aren't touched. Don't review in between, because the save you have at that moment is replaced.

If you change your mind before the restart, press **Cancel restore**.

The save you had is kept. You find it under **Ankimon → Saves & Backups → Browse Pre-import Recovery Saves…**. To go back to it, choose **Import Save File…** in the same menu and pick the file from there.

If you use AnkiSync, it asks afterwards which save to continue with.

## Where are my backups, and how often does Ankimon make one?

Open **Ankimon → Saves & Backups → Backup Manager** and press **View backup files**. The folder is **Ankimon_Backups** in your Anki profile, outside the add-on.

- Ankimon makes a backup each time you close Anki and keeps the newest five.
- **Create new backup** makes one by hand. Since 2.7.2-E, those stay until you delete them.
- **Startup backups** in **Ankimon → Settings… → General** adds one each time Anki opens, and keeps all automatic ones for 14 days. It is called **Developer mode** in 2.9.0 and older.

Copy a backup to another place if you want to keep it for sure.

There is also a safety copy every two weeks in the add-on's folder, under **user_files/backups**. It is deleted with the add-on.

Anki's own backups (**File → Create Backup**) don't contain your Ankimon save.

## How do I send logs or report a bug?

**From an error window:** press **Copy Debug Info** and paste it into your report. It holds the full error and your Ankimon, Anki and system versions.

**From the log:** open **Ankimon → Tools → View Logs** (Ctrl+Shift+L) soon after the problem. Click into the text, select it all, copy it and paste the last lines.

**Where to send it:** ask in the help forum on Discord (**Ankimon → Community → Join Discord**), or choose **Ankimon → Help → Report a Bug on GitHub…**. Look at **Browse Issues on GitHub** in the same menu first. Someone may have reported it already.

Say what you did, what you expected, what happened, and your version. A screenshot helps.

File paths can contain your name, so remove it. Don't post your save, a backup, a GitHub token or your leaderboard API key in public. If someone needs your save, use **Ankimon → Saves & Backups → Export Save File…**, which leaves your leaderboard API key out.
