# AnkiSync for desktop saves

AnkiSync lets you continue one Ankimon game on several computers. It starts
off. Use the same Anki sync account and collection, with media sync enabled,
on every computer. Update Ankimon on each before pairing. Use **Export Save
File…** first if you want a separate copy of either game.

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

Sync before leaving one computer and after opening the next. Wait for media
in both places. AnkiSync prepares a revision when your game has changed.
Only Anki can upload it. A file in the local media folder cannot confirm
that another computer received it.

When another computer has continued the game, compare the saves and confirm
the one to use. Cancel to keep playing locally without deciding. Reopen
**AnkiSync… → Compare or publish saves** to decide later or manually publish
the local game. Run Sync after publishing or resolving a conflict. If a
decision used a different save, restart before that sync.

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
  [How local recovery works](save_transfer_safety.md)
- If a download is incomplete or damaged, finish media sync, check both
  installations and retry. Keep each computer’s game until you have verified
  the other copy. Manual export and import work independently of pairing.
- **Mobile & Web Reviews** still uses the collection’s review log. While paired,
  resolve new rewards manually after comparing saves. A peer’s desktop reviews
  can arrive before its game. If an unexpected backlog appears, wait for both
  computers to finish syncing and select the matching game before resolving.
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

AnkiSync v1 reads a single SQLite transaction, including committed WAL data.
It serializes explicit game columns and keys, with a snapshot of the live
wild encounter that would be saved at profile close. A private random pairing code
derives a key scoped to the account and save mode. Each flat, underscore-prefixed
media filename includes the SHA-256 of the authenticated compressed bytes.
A same-volume hard link publishes the complete file without replacing any
existing version. Filesystems without hard links need manual export/import.
An incoming file must pass the filename digest and HMAC-SHA256 checks before
decompression, with limits of 16 MiB compressed and 64 MiB expanded.

A revision records up to 512 ancestors. Only verified successors supersede
earlier revisions. Missing ancestry can trigger an extra comparison. Each
computer keeps a private position under `user_files/ankimon_sync`, outside the
game and its backups. A choice becomes current only with the matching installed
import token. Incoming data is applied to a private copy of the local schema,
read back, then staged. At restart the final recovery snapshot must still
match the local state confirmed by the player.

Run `python3 harness/check.py` for the randomized offline scenario and
`python -m pytest tests/test_save_sync.py tests/test_ankiweb_sync.py` for
restart, fault and lifecycle tests. Run `python tests/proofs/proof_ankisync_tier2.py`
in the Tier 2 environment to exercise selection and cancellation in Qt.
With Anki’s test dependencies installed,
`python -m harness.scenarios.ankiweb_roundtrip` runs real desktop clients
against a disposable [local Anki sync server](https://docs.ankiweb.net/manual/sync-server).
This exercises the reference protocol. Hosted AnkiWeb and mobile clients
are separate validation targets.
