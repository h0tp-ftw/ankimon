# AnkiSync for desktop saves

AnkiSync lets you continue one Ankimon game on several computers. It starts
off. Use the same Anki sync account and collection, with media sync enabled,
on every computer. **Update Ankimon on both computers before pairing.**
Older versions can’t read six-word codes. Use **Export Save File…** first
if you want a separate copy of either game.

For hands-free transfers, enable Anki’s automatic sync on open and close
on both computers. Ankimon leaves your Anki sync preferences alone.

## Pair computers

Open **Ankimon → Saves & Backups → AnkiSync…** on both computers.

1. **Share.** On the computer that has the save you want to share, choose **Share
   this save**. Anki syncs it, and then six words show up. If the sync fails, choose
   **Try again**, or **Sync now** in this window later.
2. **Join.** On the other computer, choose **Join a shared save** and type the words,
   one in each box. **Space** or **Tab** moves to the next box. You can also use **Copy
   words** and paste all six into any box. Anki syncs this computer by itself.
3. **Choose.** The window shows what differs between the two saves. Choose **Use this
   save** under the other computer, then **Quit Anki now**. The shared save loads when
   you open Anki again.

If the download fails or you cancel it, the second computer stays unpaired. Choose
**Try again**, or join later with the same words. **Pairing words** shows them again
for another computer. Sharing on each computer creates separate groups. Normal and
developer saves pair separately.

![Share a save or join a shared one](screenshots/ankisync/pair-computers.png)

![Six example words for the other computer](screenshots/ankisync/pairing-example.png)

![The second computer with all six words typed](screenshots/ankisync/join-pairing-code.png)

![Both saves in one table with what differs](screenshots/ankisync/first-comparison.png)

Use the words from your own computer. The example above uses a public test
code. Keep your own words out of screenshots and support requests.

Pairings from before the six words keep working. Their **Pairing words** are 12, and so
are those of a restored Anki collection. Type all of them, or paste them into any box.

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
large saves on this version, use **Compare saves → Share this save** instead.

**If the download finishes while the game is open**, restart Anki to load
it. The game you’re playing stays live. Playing further on this computer can
create a conflict. AnkiSync checks again on startup before applying anything.

![An update downloaded after the game opened](screenshots/ankisync/downloaded.png)

**An old `ankimon.db` in the media folder** comes from the AnkiWeb Sync option that
Ankimon had before 2.4-E. The first time Ankimon sees it, media sync waits until
there is a copy of it. AnkiSync and phone reviews go on by themselves after that, but
a newer save that arrives then loads at the next start. If AnkiSync stays paused,
Ankimon can’t copy the file, and a warning names it. Close what uses the file, or
quit Anki and move it out of `collection.media`.

A red **Out of sync** strip stays above the grading buttons while another save needs
attention, and says what to do. Click it to compare the saves. What you do on this
computer from then on is lost if you pick the other save. Closing the comparison leaves
the strip in place.

![The red strip between the battle and the grading buttons](screenshots/ankisync/out-of-sync.png)

## Mobile reviews on either computer

1. Sync after studying on your phone or AnkiWeb. Open Anki on **either**
   paired computer and let collection and media sync finish. If Anki is
   already open, **Sync & Refresh** starts a normal Anki sync.
2. Open **Mobile & Web Reviews**. With **Shared game ready**, choose
   **Start Replay**, **Auto-Resolve All** or **Dismiss All**. There is no
   extra save comparison on a clean handoff. Both computers can see the
   same reviews without creating a conflict.
3. Sync the result before switching computers. The other computer picks up
   the rewards and the remaining reviews with the game.

![The shared game is ready to resolve 24 reviews](screenshots/ankisync/mobile-ready.png)

If a newer game arrives during play, **Mobile rewards paused** protects the
queue. Restart Anki to load that game, or use **Compare saves** to choose
between versions. A replay left open during sync needs a fresh preview.

![An incoming game pauses the old queue and offers comparison](screenshots/ankisync/mobile-paused.png)

### Undo a mobile action

Use **Undo** at the top of **Mobile & Web Reviews**, even when the queue
is empty. It reverses the last replay decision, bulk run or dismissal.
The option travels with the game. You can resolve on one computer and undo
on the other after sync. Confirm to return those reviews to the queue, then
sync again. Anki keeps your answers and card schedule.

![Undo remains available after the 24 reviews are resolved](screenshots/ankisync/mobile-undo.png)

![Undo asks before it returns the reviews to the queue](screenshots/ankisync/confirm-undo.png)

Each new mobile action replaces the previous Undo. Undo checks the affected
Pokémon, XP, cash, items, badges, moves and history before restoring anything.
If you used a catch on your team, spent the cash or changed an affected
Pokémon, it can refuse to protect later progress. Unrelated edits stay in
place. Stopping a bulk run saves completed turns and leaves any unplayed
turn pending.

### Timing and limits

- Detection is automatic when mobile reviews are enabled. While paired,
  select a resolution yourself, even if automatic resolution is enabled
  locally. Anki can deliver another computer’s answers before its game.
  The review log alone cannot identify the device. If the other computer
  hasn’t finished syncing, wait for it before claiming rewards. Resolving
  independently while offline can create two games that need a choice.
- Paired computers retain recent review IDs for a week of review activity
  to catch late phone uploads. Older answers at or below the last confirmed
  cutoff, including answers before the initial baseline, can be missed.
  Ankimon asks which game to keep if a local pending answer overlaps an
  already retired period and its origin is unclear.
- If the queue fills, resolve or dismiss a batch and sync again. Additional
  answers wait in Anki. A phone can carry the shared media files. Running
  Ankimon and resolving battles require Anki Desktop.

## Manual receiving and conflicts

**AnkiSync…** says how your shared save stands. Turn off **Load newer saves at start**
to review every incoming save on this computer. Sending still follows Anki’s sync.
**Compare saves** is there whenever the two differ.

![The menu of a paired computer](screenshots/ankisync/receiving-mode.png)

Choose the save to use, or close the window to leave both alone. If you choose the other
one, Anki quits and loads it at the next start. If you keep this one, Anki syncs it. The
other computer then asks which one to use, because it never replaces its own save without
asking. Pick the same one there. If it has that save already, it doesn’t ask.

![Compare the local save with a newer one](screenshots/ankisync/continue-game.png)

**If you played offline on both computers**, you choose one complete save. If the table
shows no difference, look at each game on its own computer. Choosing one keeps earlier
shared versions under **Earlier saves**. Combining XP, purchases, trades or rewards could
spend the same item or credit the same review twice.

![Merge Conflict with both saves side by side](screenshots/ankisync/offline-conflict.png)

## Recovery and privacy

![The question before Anki quits says where the current save is kept](screenshots/ankisync/confirm-recovery.png)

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
- Each revision is a compressed snapshot. Every device syncing media receives
  it. **Earlier saves → Clear old saves** keeps the newest four and deletes the
  others for good, on your other computers as they sync. Ankimon does the same
  by itself with the oldest ones once there are more than 50. Neither happens
  while a save waits for your choice. Saves that an older version moved to the
  profile’s `ankimon-sync-history` folder are in the same list.
- **Disconnect** stops future participation on this computer.
  Keep your code first. Existing files remain in media and can continue
  syncing. Anki can send those files to another account if you change accounts
  in the same profile. Use separate Anki profiles for separate accounts.
  Ankimon still has one local game per save mode shared across profiles.
  Opening another profile pauses automatic publication until you compare again.
- Anyone with access to the media can read the game. AnkiSync authenticates
  revisions without encrypting them. New pairings also use a random value
  synced in Anki’s collection settings. Keep the pairing words and collection
  backups private. Pairing leaves cards and scheduling alone.
  Media includes trainer and Pokémon names, team, inventory, badges, history,
  current encounter, progression, mobile battle data, review/card identifiers
  and pending move choices. The last mobile action includes the previous
  values of affected game records for Undo. Leaderboard credentials, the code,
  local controls, update preferences and other device settings stay on the
  computer.

![Choose an earlier save, with the one under the cursor on the card](screenshots/ankisync/revision-history.png)

## Implementation and verification

The old fixed-name file sync was removed in [#797](https://github.com/h0tp-ftw/ankimon/pull/797).
The [failure analysis](https://github.com/h0tp-ftw/ankimon/issues/798) explains
why the download clock, file size, XP and capture totals cannot order saves.

AnkiSync reads a single SQLite transaction, including committed WAL data.
It serializes explicit game columns and keys, with the live encounter that
would be saved at profile close. If a card answer, catch, defeat or escape
overlaps that snapshot, AnkiSync skips it and asks for a fresh sync.
A new invitation uses six words from the
[BIP-39 English word list](https://github.com/trezor/python-mnemonic/blob/master/src/mnemonic/wordlist/english.txt).
This six-word format is specific to Ankimon. It carries a random invitation
ID and a short typo check. **Share this save** creates a separate 32-byte
random value in the synced collection setting `ankimon.pairing.v1` if it is
absent. **Join** waits for collection and media sync before reading
that setting and checking the incoming save. Both computers use HMAC-SHA256 to
derive the 128-bit pairing key from these two inputs. A paired computer keeps
its key locally, so subsequent transfers need no collection setting lookup.
The original 12-word and hexadecimal codes still represent standalone keys.
The media authentication key remains scoped to the account and save mode.

Each flat, underscore-prefixed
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
install token identifies the accepted revision. Two changes can leave a
game eligible to receive automatically. It may retire the exact confirmed
desktop IDs through the shared cutoff, or append new unresolved answers
above it. Both leave all published rewards intact. Incoming reviews match
by Anki review ID. Any extra unclaimed local answers get new queue IDs
inside the same verified installation.

Each resolution writes its rewards, queue state and one Undo record in the
same SQLite transaction. Only affected rows are retained. Undo compares
their current values with the committed result and verifies the restored
rows before committing. Both operations recheck the save and the approved
sync session. These paths only read the Anki collection.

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

### Reproduce the checks

Run the offline scenario, restart tests and forced process exits from the
repository root.

```sh
python3 harness/check.py
python -m pytest tests/test_save_sync.py tests/test_ankiweb_sync.py \
  tests/test_mobile_handoff.py tests/test_mobile_auto_resolve.py
```

In the [Tier 2 environment](../harness/README.md) with WebEngine, check the
window and the out-of-sync strip, replay, bulk resolution, Undo and concurrent
move choices.

```sh
python -m harness.checks.probe_real_ankisync
python -m harness.checks.probe_real_mobile_replay
python tests/proofs/proof_pr_961_tier2.py
```

With Anki’s test dependencies installed, run
`python -m harness.scenarios.ankiweb_roundtrip`. Three real Anki clients
pair using incremental and full collection sync, then exchange games through
a disposable [local sync server](https://docs.ankiweb.net/manual/sync-server).
The scenario includes two computers discovering the same sample reviews,
dismissing them on one, undoing on the other and syncing back. Hosted
AnkiWeb and mobile clients are separate validation targets.
