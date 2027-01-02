# Trading Pokémon

Written by `Zuukiny`, brought up to date on `30. Dec. 2026`

## Table Of Content

- [Trading Pokémon](#trading-pokémon)
    - [Table of Content](#table-of-content)
    - [Overview](#overview)
    - [Trade Code](#trade-code)
        - [Errors](#errors)
    - [Trade Password](#trade-password)
        - [Errors](#errors-1)
    - [Value Mappings](#value-mappings)
    - [Other versions of Ankimon](#other-versions-of-ankimon)
    - [Trades that wait](#trades-that-wait)

---

Ankimon allows users to trade Pokémon with others using a **password based system**. This trade is done between two individual Pokémon trainers by sharing their password code with the respective other. Since Ankimon shouldn't rely on online connectivity, the trading could be done by a single individual. To prevent this a `Hashing Function` is used to **encrypt individual Pokémon attributes** from both the receiving and sending Pokémon.

> 💡 This approach is especially practical for developers to test any changes regarding the trading functionality, since no second account has to be mocked.

> 🚨 Note: This also implies that 🦂 mean beans (cheaters) 🦂 may trade with themselves to gain an advantage against other players.  


## Overview

Trading needs two steps from both players:

1. [Trade Code](#trade-code)
2. [Trade Password](#trade-password)

Then each of them says yes to a question that names the Pokémon they give away.

The window is in the Pokémon PC (`ankimon_pc_web/trade.js`). `ankimon_pc_web/trade_data.py` goes through a trade, and `functions/trading.py` has the rules on this page. It needs no Qt, so it can be tested on its own.

> 🚨 Note: Players with other versions of Ankimon have to work out the same passwords. So a code and its password may never change. `tests/test_trading.py` compares them with fixed ones.


## Trade Code

Every Pokémon has a different Trade Code, made of its attributes: species, level, gender, EVs, IVs, nature, moves and whether it is shiny.

A code is a list of whole numbers with a `,` between them. This is a Pikachu:

`-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33`

The first number says which kind of code it is:

| Start | What it is | Password ends in |
| ----- | ---------- | ---------------- |
| `-200,` | The usual code | `02` |
| `-201,<level>,` | The new owner needs this trainer level to use the Pokémon. It is the code of a [locked gift](../player-guide/items-money-progress.md#why-is-my-gift-pokémon-locked). | `03` |
| `-202,<training>,<level or 0>,` | [Bottle Caps](../player-guide/items-money-progress.md#what-do-bottle-caps-do) trained the Pokémon, which can also be such a gift. | `04` |
| none | A code from Ankimon 2.03 or older, or from 2.1 to 2.9.2 with **Legacy Mode** ticked. It has no nature. | `02` |

The [numbers after that](#value-mappings) are the same in all of them. If the two codes differ, the higher ending counts.

`<training>` is the sum of 1 for HP, 2 for Attack, 4 for Defense, 8 for Sp. Atk, 16 for Sp. Def and 32 for Speed. The IVs in the code are still the ones that the Pokémon was caught with.

An older version can't read a start that it doesn't know. It then refuses the password and asks for an update, and both players keep their Pokémon. So give anything new a start and an ending of its own, and never add a number at the end, which an older version would not notice.

The player pastes what the partner sent. `find_code` finds the code in a whole message, with spaces and line breaks in it, too.

> 💡 The code contains everything that the partner gets. What isn't in it starts new: the ability is picked at random, and there is no nickname, friendship or held item.

> 🚨 Note: Anyone who knows the [value mappings](#value-mappings) can write a code of their own. `read_code` only refuses a Pokémon that can't exist.

### Errors

| What is wrong | What the player reads |
| ------------- | --------------------- |
| There is no code in the text, or only a short piece of one | `That isn't a trade code.` |
| The last one or two numbers before the moves are missing | `Some of this code is missing. Copy all of it.` |
| It is the player's own code | `This is your own code. Paste the one from your partner.` |
| A number is out of range, or there are more than 4 moves | `No Pokémon can be like the one in this code.` |
| This Ankimon doesn't have the species | `Your Ankimon doesn't know this Pokémon. Update it first.` |
| It is over level 100, and this player has the level cap | `This Pokémon is Lv <level>. To get it, turn on Remove Level Cap in Settings.` |
| Both Pokémon are the same species | `Both are <name>. Trade two different Pokémon.` |
| The partner's version is too old for this Pokémon | `Your partner's code is too old for <name>. Ask them to update, or to turn off Legacy Mode.` |
| The same, and Bottle Caps trained this Pokémon | `Your partner's code is too old for a Pokémon with Bottle Cap training. Ask them to update.` |

A code is checked in full before the password is shown. One that failed later would cost a player their Pokémon, because the partner can be done by then.


## Trade Password

The password makes sure that both players mean the same two Pokémon, so nobody can change a code in between.

> 💡 `passwords` brings both codes into one form (`Offer.canonical`): without the start, with exactly four moves, where `33` (Tackle) stands for each one that is missing, and with the trainer level of a lock at the end. A trained Pokémon has its level there, or 0, and then its training. So a trade stops if someone changed one of them. It sorts the two as text, joins them with a `|` and makes a SHA-256 hash of that. The first half is the password of the player whose code comes first, and the second half is that of the other one. Each player only gets their own, and needs the other one from the partner.
>
> If one of the two codes has no start and neither has a lock or training, the text of the codes themselves is hashed, as older versions do.

At the end of a password is a version: `02`, `03` if one of the two Pokémon has a lock, or `04` if Bottle Caps trained one of them. An older Ankimon refuses one that it doesn't know and asks for an update.

The trade can only go through when the password fits and the player has copied their own one. After the trade, the partner still needs it.

### Errors

| What is wrong | What the player reads |
| ------------- | --------------------- |
| There is no password in the text | `That isn't a password.` |
| It is the player's own password | `This is your own password. Paste the one from your partner.` |
| It is the code of the partner again | `This is their code again. Now paste their password.` |
| The partner has a version that is too old | `Your partner needs a newer Ankimon for this trade.` |
| The partner has a version that is newer | `You need a newer Ankimon for this trade.` |
| It belongs to two other codes, such as one from before the partner used a Bottle Cap | `This password doesn't fit. Check that you both have the other's latest code.` |


## Value Mappings

After its start, a code has these numbers in this order:

| Numbers | Attribute | Values |
| ------- | --------- | ------ |
| 1 | Species or form | Its number in Ankimon. Forms have one from 10001 on. |
| 1 | Level | 1 or more |
| 1 | Gender | `0` male, `1` female, `2` none |
| 1 | Shiny | `0` no, `1` yes |
| 6 | EVs: HP, Attack, Defense, Sp. Atk, Sp. Def, Speed | 0 to 252 each, 510 together |
| 6 | IVs in the same order | 0 to 31 each |
| 1 | Nature, not in a code without a start | Its place in `NATURES` |
| 0 to 4 | Moves | Their numbers in `moves.json` |

`trade_code` writes a code, `read_code` checks one, and `received_pokemon` makes the Pokémon from it. Older versions of Ankimon gave out EVs up to 255 and IVs up to 32. Those codes still work, and what is too much is cut off.


## Other versions of Ankimon

- **2.03 or older** can't read a code with a start. When their code is pasted, the player gets a second one in the old format to send, and the page says so. The same goes for a partner with 2.1 to 2.9.2 who has ticked **Legacy Mode**. They can untick it, and the nature is kept.
- **2.1 to 2.7.1** don't have a few species that came later, and would only notice it after the passwords. Those are in `LATER_SPECIES` and get the start of a locked code. Its password ends in `03`, which these versions refuse, so the trade stops before anyone's Pokémon is gone. A species that is added later belongs in there, too.
- **2.1 to 2.9.2** don't know Bottle Caps, and refuse a trained Pokémon in the same way. Codes without a start have no place for training, so a trained Pokémon never gets one.


## Trades that wait

The partner can take a day to answer. So the codes that a player has copied are in the save until the trade is done (`unfinished_trades` in `user_data`), and AnkiSync leaves them alone.

A Pokémon that grows in the meantime arrives at the partner as it was in the code. Messages can cross, so a partner can have finished the trade with earlier codes of either player. Their password is still right: `_is_for_an_earlier_code` tries all of them, or this player would get nothing for their Pokémon.
