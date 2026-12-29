# Phone and web reviews

How reviews from your phone, tablet or AnkiWeb turn into battles, and what to do when some seem to be lost.

## How do reviews on my phone turn into battles?

Ankimon runs only in Anki on a computer. It collects the reviews you did elsewhere and lets you battle with them later.

1. Review on your phone or on AnkiWeb, then sync there.
2. Open Anki on your computer and sync.
3. Open **Ankimon → Mobile & Web Reviews**. A number in front of the menu entry, such as "(24)", is how many reviews are waiting.
4. Choose **Start Replay**, **Auto-Resolve All** or **Dismiss All**.

If Anki is already open, press **Sync & Refresh** on that page. The reviews give no rewards until you resolve them. One turn takes as many reviews as **Cards per round** in **Ankimon → Settings… → Battle** (2 unless you changed it). Your Anki answers and card schedule never change.

## What is the difference between Start Replay, Auto-Resolve All and Dismiss All?

All three are on the **Ankimon → Mobile & Web Reviews** page.

| Button | What it does |
| --- | --- |
| **Start Replay** | Shows one battle at a time. You can change the attacker, and you choose **Catch** or **Defeat** at the end. Each result is saved as you go. |
| **Auto-Resolve All** | Fights every waiting review at once. It doesn't ask you to catch or defeat. |
| **Dismiss All** | Clears the waiting reviews without any rewards. |

Catching gives no Pokémon XP. Defeating does. Wait until Auto-Resolve All has finished before you review on this computer, or you could lose progress. If you press **Stop**, everything from finished battles is saved.

The numbers under **If you auto-resolve now** are an estimate. They test only the first 100 reviews and guess the rest.

## How do I turn phone reviews off, or resolve them automatically after a sync?

Open **Ankimon → Settings… → Online → Mobile reviews**, then press the **Save** button at the bottom.

- **Mobile and web reviews** turns the whole feature on or off. It is on by default. If you turn it on again later, the reviews you did in between are collected at the next sync.
- **Synced battles** decides what happens after a sync. **Manual** (the default) leaves the reviews waiting for you. **Auto-resolve** fights them right away, without asking.

Older versions and guides call this setting **Mobile Resolution Mode**. The search box in Settings finds it under both names.

Auto-resolve does nothing in three cases, and you resolve the battles yourself on the page: you paused a replay, you share your save with AnkiSync, or the reviews were already there when Anki opened and the sync brought no others.

## Will Auto-Resolve All defeat a shiny or a rare Pokémon I want?

Shiny Pokémon and those on your catch wishlist are always caught if your Pokémon wins the battle. The rest depends on two switches on the **Ankimon → Mobile & Web Reviews** page:

| **Auto-Battle** | What happens |
| --- | --- |
| **Catch new** | Catches what you don't have yet and defeats the rest for XP |
| **Catch all** | Catches everything, so you get no Pokémon XP |
| **Defeat all** | Defeats everything else for XP |

**Always catch rare** also catches Legendary, Mythical, Ultra Beast, Paradox, Mega, Gigantamax (gmax) and regional forms. Pick which of them count under **Always catch** in **Ankimon → Settings… → Wild Pokémon → Catching**.

These two switches are only for phone and web reviews. Until you change them, they follow your normal battle settings. If you want to decide about each Pokémon yourself, use **Start Replay**.

## Does "Pause & Save" (pause and sync) mean I forfeit the battle?

No. **Pause & Save** only leaves the replay. The button is often called "pause and sync", but it doesn't sync anything.

The battle on the screen isn't saved, so its reviews stay in the queue. Press **Start Replay** to fight again. Battles you already finished keep their rewards.

Normally the same wild Pokémon is waiting. Your levels, team, settings and the day's review count play a part too, so finish a battle against a rare one on the same day, before you change anything.

A sync doesn't finish a paused replay, even with **Synced battles** set to **Auto-resolve**, as long as it was already set that way when you played. If you switch to Auto-resolve after pausing, finish the replay first. This is safe since 2.8.2-E. Older versions could use up the reviews of an unfinished battle, so update first.

Two buttons do end it: **Auto-Resolve All** fights every waiting review, and **Dismiss All** clears them without rewards, including those of a paused replay.

## What happens if I run out of reviews in the middle of a phone battle?

Since 2.8.2-E nothing is lost. The page says that the wild Pokémon is still standing but you're out of reviews. All reviews of that battle stay in the queue.

1. Press **Pause & Save**.
2. Review more on your phone or AnkiWeb and sync there.
3. Press **Sync & Refresh** on your computer, then **Start Replay**.

The battle starts again from its first review and now has more turns. Do this on the same day: later, a different wild Pokémon can appear. You can also pick another attacker, who may win with the reviews you have.

**Auto-Resolve All** works the same way: the last battle isn't saved if it can't be finished, and its reviews keep waiting. Reviews on this computer don't help here. They go into your normal battle.

## I ran out of reviews and my Pokémon is gone. Can I get it back?

That was a bug, and it is fixed in 2.8.2-E. Update through **Ankimon → Help → Check for Updates**.

| Version | A battle that ran out of reviews |
| --- | --- |
| Before 2.7.2-E | **Catch** and **Defeat** were offered anyway and used up every waiting review |
| 2.7.2-E to 2.8.1-E | Safe in a replay, but **Auto-Resolve All** or an automatic sync ended it as "Escaped" |
| 2.8.2-E and newer | The reviews stay in the queue |

If it was the last thing you did on the page, press **Undo** at the top of **Ankimon → Mobile & Web Reviews**. Otherwise that battle can't be brought back in the game. A backup from before it happened helps only if those reviews were already waiting in it, and it takes your whole game back to that day.

## My Pokémon fainted in a replay. Is the battle lost?

Not yet. Nothing is saved until you press **Continue**.

- Click another Pokémon under **Choose an attacker**. The battle starts again with that one, at full HP.
- **Continue** ends the battle as lost and uses up its reviews.
- **Pause & Save** leaves it for later.

For each battle, Ankimon picks the team member that should do the most damage. To leave someone out, click it under **Battle team** on the **Ankimon → Mobile & Web Reviews** page. In a replay it is then marked **Not in Team**, and you can still choose it as the attacker. If nobody is picked, your main Pokémon fights alone. Every phone battle starts at full HP, so a wounded Pokémon is no problem.

## Where is the Undo button for phone reviews, and why is it missing?

**Undo** is at the top of the **Ankimon → Mobile & Web Reviews** page, beside **Sync & Refresh**. It isn't on the Battle History page. It exists since 2.6.0-E.

It takes back only your last action: one replay battle, one Auto-Resolve All or one Dismiss All. The reviews return to the queue, and the rewards, catches and history entries are removed.

You don't see it when:

- a replay is open (press **Pause & Save** first)
- you haven't resolved anything yet, or you already used Undo
- the page says **Mobile rewards paused**

It refuses if something changed since then, to protect your progress. Examples: you spent the cash, trained the Pokémon, put the catch in your team or cleared the Battle History. Your Anki answers are never undone.

## What do Caught, Defeated, Lost and "Escaped" mean in Battle History?

Open **Ankimon → Mobile & Web Reviews → Battle History**. It lists the last 500 battles from phone and web reviews.

| Result | Meaning |
| --- | --- |
| **Caught** | You caught it. No Pokémon XP. |
| **Defeated** | You won and got XP. |
| **Lost** | Your Pokémon fainted first. |
| **Escaped** | Nobody fainted, and the wild Pokémon got away. |

Since 2.8.2-E, "Escaped" appears only when an automatic battle had no winner after 100 turns. In older versions it also meant that your reviews ran out before the battle was over.

All reviews of a listed battle are used up, whatever the result. **Clear History** empties the list and you keep every reward, but you can't undo those battles any more.

## Why are my phone reviews missing or not turning into battles?

Check these in order:

1. Sync on the phone first, then in Anki on the computer. Both are needed.
2. **Mobile and web reviews** must be on in **Ankimon → Settings… → Online → Mobile reviews**.
3. With **Synced battles** on **Auto-resolve**, they may be done already. Look in **Battle History**.
4. If the page says **Mobile rewards paused**, they are safe and wait for AnkiSync.

Some reviews never become battles:

- Reviews from before you started using Ankimon.
- Reviews that reach your computer late. After each sync, Ankimon only looks for reviews newer than the last one it knows. If you review on the phone without syncing, then study and sync on the computer, the older phone reviews are skipped. With AnkiSync they still count if they arrive within about a week. Sync your phone before you study on the computer.
- Without AnkiSync, if more than 10,000 arrive at once, only the newest 10,000 count.

## Why do reviews from my computer show up as phone reviews, or count twice?

Anki doesn't say which device a review came from. Ankimon queues every review that it didn't battle with itself. So these show up as phone reviews too:

- reviews from another computer
- reviews you did on this computer while Ankimon was turned off

A review that you battled with on this computer isn't queued again.

If you use Ankimon on two computers without AnkiSync, each has its own save. Each one then also gets the reviews of the other as phone reviews. That isn't double XP in one save. To play one save on both, pair them in **Ankimon → Saves & Backups → AnkiSync…**. The rewards then count once, on whichever computer you resolve them. Let the sync finish before you switch.

If you don't want the waiting reviews, press **Dismiss All**.

## Why does the page say "Mobile rewards paused"?

Your reviews are safe. Ankimon holds the rewards back until it knows which save to put them in. The text below the title gives the reason.

- **AnkiSync is still checking or syncing.** Wait until Anki has finished, media too, or run **Sync** again.
- **Your other computer has a newer save.** Restart Anki to load it, or press **Compare saves** on the page.
- **Two saves differ.** Choose which game to continue.
- **A battle action on this computer isn't finished.** Finish it, then open the page again.

Until then you can't start a replay, auto-resolve, dismiss or undo. If AnkiSync tells you to sign in although you are signed in, an old Ankimon save in Anki's media folder is the likely cause.

## Is there a limit on cash, reviews or battles from my phone?

| What | Limit |
| --- | --- |
| Cash | 400¥ a day. It is separate from the 400¥ a day (daily money limit) for reviews on the computer. |
| New reviews in one go | 10,000. If more arrive at once, only the newest ones count. With AnkiSync, no more than 10,000 wait at a time and the rest follows when there is room. |
| Battle History | the last 500 battles |
| Auto-Resolve All | a battle ends after 100 turns without a winner |

XP and catches have no daily limit. But one Pokémon gains at most 10 levels from one Auto-Resolve All, and XP above that is lost. With a big pile of reviews, use Start Replay for a Pokémon that levels fast. An Amulet Coin or Luck Incense held by your main Pokémon doubles each cash payout, but not the daily limit.

Your XP Share setting counts for phone battles too. With **Choose moves** on, you get half the Pokémon XP and Trainer XP here as well.
