# AnkiSync for desktop saves

AnkiSync lets you continue one Ankimon game on several computers. It starts
off. Use the same Anki sync account and collection, with media sync enabled,
on every computer. Update Ankimon on each before pairing. Use **Export Save
File…** first if you want a separate copy of either game.

For hands-free transfers, enable Anki’s automatic sync on open and close
on both computers. Ankimon leaves your Anki sync preferences alone.

## Pair computers

1. On the computer with the game you want to share, open **Ankimon → Game →
   AnkiSync…** and select **Start with this computer’s save**. Save the
   private pairing code. You can show it again from the same menu.
2. Run Anki’s **Sync** and wait for media to finish. Repeat that sync on
   the second computer.
3. On the second computer, open **AnkiSync… → Join using a pairing code**.
   Enter the first computer’s code. Joining never publishes the second
   computer’s starter.
4. Review the trainer, balance, Pokémon and badges. Choose the incoming game,
   confirm and fully quit and reopen Anki. Switching profiles or reloading
   the add-on will leave the change pending.

Use **Join** for each additional computer. Starting a new game link on each
computer creates separate groups. Normal and developer saves pair separately.

![Set up a new AnkiSync pairing or join an existing game](screenshots/ankisync/pair-computers.png)

## Switch computers

**Quit Anki on the first computer, let sync finish, then open Anki on the
other one.** New pairings enable automatic receiving. Ankimon loads incoming
progress before play begins if this game is unchanged and the other computer
continued the same save. It keeps a local recovery copy first. A brief notice
identifies the revision.

![Automatic receiving identifies the save and its recovery location](screenshots/ankisync/received.png)

If Anki’s automatic sync is off, run **Sync** on both computers and let media
finish. Only Anki can upload a revision. Seeing a file in the local media
folder cannot confirm delivery.

On Anki 2.1.66, media starts before collection sync. Ankimon gives the
outgoing save up to half a second to finish before media starts. If a slow
save misses that window, run **Sync** on the sending computer again. For
large saves on this version, use **Compare or publish saves** before syncing.

**If the download finishes while the game is open**, restart Anki to load
it. The game you’re playing stays live. Playing further on this computer can
create a conflict. AnkiSync checks again on startup before applying anything.

![An update downloaded after the game opened](screenshots/ankisync/downloaded.png)

## Manual receiving and conflicts

Use **AnkiSync… → Switch to manual receiving** to review every incoming save
on this computer. Sending still follows Anki’s sync. Choose **Turn on automatic
receiving** to switch back. You can open **Compare or publish saves** in
either mode to inspect the games or publish your local progress.

![The paired menu includes manual comparison and a receiving preference](screenshots/ankisync/receiving-mode.png)

Confirm the game to use or cancel to leave both copies alone. Run Sync after
publishing or resolving a conflict. If you chose another save, quit and restart
Anki before that sync.

![Compare the local game with a continuation from another desktop](screenshots/ankisync/continue-game.png)

**If you played offline on both computers**, you choose one complete game.
The choices may have identical stats. Use the short revision IDs and inspect
each game on its original computer if unsure. Choosing one preserves earlier
shared versions under **Browse earlier revisions**. Combining XP, purchases,
trades or rewards could spend the same item or credit the same review twice.

![The two offline games have different levels, balances and badges](screenshots/ankisync/offline-conflict.png)

## Recovery and privacy

![Confirmation explains when the save changes and where to recover the original](screenshots/ankisync/confirm-recovery.png)

- **Cancel Pending Save Import** discards a staged change before restart.
  If you kept editing after confirmation, installation stops. Cancel and
  compare again. The active game stays available.
- **Browse Pre-import Recovery Saves…** opens the recovery folder. To undo
  an installed change, import the previous database with **Import Save File…**.
  Manual imports and Backup Manager restores require a new sync decision.
  Recovery copies are full local databases and can contain credentials. Keep
  them private and check disk usage if you switch computers often.
  [How local recovery works](save_transfer_safety.md)
- If a download is incomplete or damaged, finish media sync, check both
  installations and retry. Keep each computer’s game until you have verified
  the other copy. Manual export and import work independently of pairing.
- **Mobile & Web Reviews** still uses the collection’s review log. While paired,
  resolve new rewards manually after comparing saves. A peer’s desktop reviews
  can arrive before its game. If an unexpected backlog appears, wait for both
  computers to finish syncing and select the matching game before resolving.
  Paired computers record which cards they processed even when mobile
  rewards are disabled locally, so another computer can skip those cards.
  A phone can carry the media files but does not run the desktop add-on.
- Each revision is a compressed snapshot. Every device syncing media receives
  it. To reduce storage, use **Browse earlier revisions → Move older versions
  out of synced media…** on the computer where you want to keep the archive.
  This removes older shared copies from other devices as they sync. The current
  version and two recent predecessors stay in media. Keep your pairing code
  to read the local archive in the profile’s `ankimon-sync-history` folder.
- **Disconnect this save** stops future participation on this computer.
  Keep your code first. Existing files remain in media and can continue
  syncing. Anki can send those files to another account if you change accounts
  in the same profile. Use separate Anki profiles for separate accounts.
  Ankimon still has one local game per save mode shared across profiles.
  Opening another profile pauses automatic publication until you compare again.
- Anyone with access to the media can read the game. The pairing code
  authenticates revisions and provides no encryption. Treat it as private.
  Media includes trainer and Pokémon names, team, inventory, badges, history,
  current encounter, progression, mobile battle data, review/card identifiers
  and pending move choices. Leaderboard credentials, the code, local controls,
  update preferences and other device settings stay on the computer.

![Choose an earlier revision using the same summary and revision ID](screenshots/ankisync/revision-history.png)

## Implementation and verification

The old fixed-name file sync was removed in [#797](https://github.com/h0tp-ftw/ankimon/pull/797).
The [failure analysis](https://github.com/h0tp-ftw/ankimon/issues/798) explains
why the download clock, file size, XP and capture totals cannot order saves.

AnkiSync reads a single SQLite transaction, including committed WAL data.
It serializes explicit game columns and keys, with the live encounter that
would be saved at profile close. If a card answer, catch, defeat or escape
overlaps that snapshot, AnkiSync skips it and asks for a fresh sync.
A private random pairing code
derives a key scoped to the account and save mode. Each flat, underscore-prefixed
media filename includes the SHA-256 of the authenticated compressed bytes.
A same-volume hard link publishes the complete file without replacing any
existing version. A local record written first lets the next sync recover
the published revision even if Anki quit just after creating the file.
Filesystems without hard links need manual export/import.
An incoming file must pass the filename digest and HMAC-SHA256 checks before
decompression, with limits of 16 MiB compressed and 64 MiB expanded.

A revision records up to 512 ancestors. The authenticated v2 format marks
how many ancestors trace uninterrupted play. Choosing between diverged
games or restoring history resets this count. Missing proof, including v1
files, requires comparison. Each computer keeps a private position under
`user_files/ankimon_sync`, outside the game and its backups. A matching
install token identifies the accepted revision. An exact match after pruning
the published desktop review IDs up to their final watermark also counts as
unchanged. Any other review, reward or game edit breaks that match.

On a paired automatic start, Ankimon waits for Anki to become idle and allows
two more seconds for media. A long queue falls back to the live notification
path. An interrupted automatic transfer must pass a fresh comparison before
it can retry. Manual receiving records the selected revision before staging
a private copy for restart. Canceling that request also blocks automatic
installation of the canceled choice. Compare again to choose a game.

Both paths reserve the SQLite writer before the final check and keep it
until commit. Automatic receiving rechecks the single continuation. Manual
receiving checks the confirmed state of both games. Ankimon saves a verified
recovery copy, writes only the shared rows, reads them back to check for
changes and commits them together with the install token. Older versions
that cannot check a pending AnkiSync request will refuse it.

Run `python3 harness/check.py` for the randomized offline scenario and
`python -m pytest tests/test_save_sync.py tests/test_ankiweb_sync.py` for
restart, fault and lifecycle tests. Run `python tests/proofs/proof_ankisync_tier2.py`
in the Tier 2 environment to exercise selection and cancellation in Qt.
With Anki’s test dependencies installed,
`python -m harness.scenarios.ankiweb_roundtrip` runs real desktop clients
against a disposable [local Anki sync server](https://docs.ankiweb.net/manual/sync-server).
This exercises the reference protocol. Hosted AnkiWeb and mobile clients
are separate validation targets.
