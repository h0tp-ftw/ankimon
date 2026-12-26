<div align="center">

<img src="docs/screenshots/readme/ankimon-logo.png" alt="Ankimon Logo" width="156" />

# Ankimon

Pokémon battles inside Anki. Review flashcards to deal damage, catch wild Pokémon across Generations I through IX, and train your team without leaving your study deck.

<p>
  <a href="https://github.com/h0tp-ftw/ankimon/releases/latest"><img src="https://img.shields.io/github/v/release/h0tp-ftw/ankimon?label=Release&color=3b82f6" alt="Latest Release" /></a>
  <a href="https://github.com/h0tp-ftw/ankimon/releases"><img src="https://img.shields.io/github/downloads/h0tp-ftw/ankimon/total?label=Downloads&color=10b981" alt="Total Downloads" /></a>
  <img src="https://img.shields.io/badge/Anki-2.1.66%2B%20(PyQt6)-1e293b" alt="Anki 2.1.66+ PyQt6" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-6366f1" alt="GPL-3.0 License" /></a>
</p>

<p>
  <a href="#installation"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/download-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/download-light.png" /><img src="docs/screenshots/readme/buttons/download-dark.png" alt="Download" height="38" /></picture></a>&nbsp;
  <a href="docs/HowToStart.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/quick-start-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/quick-start-light.png" /><img src="docs/screenshots/readme/buttons/quick-start-dark.png" alt="Quick Start" height="38" /></picture></a>&nbsp;
  <a href="#features"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/features-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/features-light.png" /><img src="docs/screenshots/readme/buttons/features-dark.png" alt="Features" height="38" /></picture></a>&nbsp;
  <a href="#screenshots"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/screenshots-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/screenshots-light.png" /><img src="docs/screenshots/readme/buttons/screenshots-dark.png" alt="Screenshots" height="38" /></picture></a>&nbsp;
  <a href="#documentation"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/docs-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/docs-light.png" /><img src="docs/screenshots/readme/buttons/docs-dark.png" alt="Docs" height="38" /></picture></a>&nbsp;
  <a href="https://discord.gg/eY8jPHZw4z"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/discord-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/discord-light.png" /><img src="docs/screenshots/readme/buttons/discord-dark.png" alt="Discord" height="38" /></picture></a>&nbsp;
  <a href="#contributing"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/contribute-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/contribute-light.png" /><img src="docs/screenshots/readme/buttons/contribute-dark.png" alt="Contribute" height="38" /></picture></a>
</p>

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/hero-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/hero-light.png" />
  <img src="docs/screenshots/readme/hero-dark.png" alt="Ankimon running in Anki with Ankidex and Pokémon PC" width="100%" />
</picture>

</div>

---

## Features

- **Card-driven battles:** Reviewing cards runs a Pokémon battle engine underneath your flashcard. Correct answers deal damage, apply status effects, and let you throw Poké Balls with catch odds inspired by Gen IV. Automatic battle modes are available if you prefer to review hands-free.
- **Ankidex and Discovery Map:** Track all 1,025 Pokémon from Gen I to Gen IX, including shinies, regional forms, Mega Evolutions, Gigantamax forms, and legendary unlock chains with Capture Requirements.
- **Pokémon PC and 6-slot team:** Sort and filter your boxes, lock movesets, assign held items, evolve Pokémon, train EVs, and pick Classic or ORAS-style XP Share.
- **Daily shop, bag, and profile:** Spend earned Pokédollars on rotating daily stock (Poké Balls, Evolution Stones, TMs, vitamins, and held items), earn study badges, swap your trainer sprite, and export your Trainer Card.
- **AnkiSync and mobile reviews:** Sync your save across computers through Anki's built-in sync, and replay battles from reviews completed on AnkiMobile, AnkiDroid, or AnkiWeb.
- **Dark and light pixel UI:** Redesigned screens with keyboard navigation, automatic dark and light themes, and an in-app Update Manager supporting Stable and Experimental channels.
- **Pokémon Showdown export:** Copy your trained Pokémon straight to Pokémon Showdown or PokéPaste.

---

## Screenshots

Every window supports dark and light mode. Switch your GitHub appearance to compare both.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/profile-shop-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/profile-shop-light.png" />
    <img src="docs/screenshots/readme/profile-shop-dark.png" alt="Ankimon Trainer Profile and Daily Shop windows" width="100%" />
  </picture>
  <sub><b>Trainer Profile and Daily Shop.</b> Badges, shiny odds, recent catches, and rotating daily stock.</sub>
</div>

<br />

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/ankidex-dark.png" />
        <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/ankidex-light.png" />
        <img src="docs/screenshots/readme/ankidex-dark.png" alt="Ankidex" width="100%" />
      </picture>
      <sub><b>Ankidex.</b> Filter by generation, type, caught status, and shinies.</sub>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/discovery-map-dark.png" />
        <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/discovery-map-light.png" />
        <img src="docs/screenshots/readme/discovery-map-dark.png" alt="Discovery Map" width="100%" />
      </picture>
      <sub><b>Discovery Map.</b> Complete Capture Requirements to unlock rare and legendary chains.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/pc-dark.png" />
        <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/pc-light.png" />
        <img src="docs/screenshots/readme/pc-dark.png" alt="Pokémon PC" width="100%" />
      </picture>
      <sub><b>Pokémon PC.</b> Sort boxes, bookmark favorites, edit movesets, and manage held items.</sub>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/team-dark.png" />
        <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/team-light.png" />
        <img src="docs/screenshots/readme/team-dark.png" alt="Team Manager" width="100%" />
      </picture>
      <sub><b>6-Slot Team.</b> Configure party rotation, XP Share mode, and type matchups.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/readme/mobile-replay.png" alt="Mobile and Web Reviews Battle Replay" width="100%" />
      <sub><b>Mobile and Web Reviews.</b> Replay battles earned on AnkiMobile, AnkiDroid, or AnkiWeb.</sub>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/settings-dark.png" />
        <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/settings-light.png" />
        <img src="docs/screenshots/readme/settings-dark.png" alt="Ankimon Settings" width="100%" />
      </picture>
      <sub><b>Settings.</b> Adjust battle pacing, HUD layout, keyboard shortcuts, and sound.</sub>
    </td>
  </tr>
</table>

---

## Installation

If you are updating from an older version, back up your save first under **Ankimon → Saves & Backups**.

<p>
  <a href="https://github.com/h0tp-ftw/ankimon/releases/latest"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/download-release-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/download-release-light.png" /><img src="docs/screenshots/readme/buttons/download-release-dark.png" alt="Download Latest Release" height="38" /></picture></a>
</p>

1. Download `Ankimon.ankiaddon` from the [Releases](https://github.com/h0tp-ftw/ankimon/releases/latest) page.
2. Double-click `Ankimon.ankiaddon` (or open **Tools → Add-ons → Install from file…** in Anki) and restart Anki.
3. On first launch, download the sprite pack when prompted and restart Anki. Pick your starter Pokémon, close the starter window, restart Anki again, and start reviewing cards.

For a walkthrough of your first battle, read [Your First Battle in Ankimon](docs/HowToStart.md). To update Ankimon or sprites inside Anki later, open **Ankimon → Help → Check for Updates** (you can stay on Stable or switch to Experimental; see the [Update Manager guide](docs/update_manager.md)).

---

## Documentation

| Guide | What it covers |
| --- | --- |
| [Your First Battle](docs/HowToStart.md) | First-run setup, downloading sprites, picking a starter, and reviewing cards |
| [Battle Controls and Items](docs/reviewer-battle-actions.md) | Reviewer buttons, keyboard shortcuts, fleeing, catching, and item suggestions |
| [AnkiSync and Mobile Reviews](docs/ankisync.md) | Pairing multiple computers and replaying AnkiMobile, AnkiDroid, and AnkiWeb reviews |
| [Gameplay and System Notes](docs/gameplay-notes.md) | Ankidex catch rules, XP Share movesets, EV training, evolutions, and backups |
| [Update Manager](docs/update_manager.md) | Switching between Stable, Experimental, and Pre-release channels |
| [Settings Reference](src/Ankimon/config.md) | Full reference of Ankimon configuration options |

<details>
<summary><b>Desktop Menu Reference</b></summary>

<br />

Open **Ankimon** in Anki's menu bar on Windows, Linux, or macOS:

| To do this | Open |
| --- | --- |
| Watch or flee a battle, use an item, or visit the shop | **Game** |
| Manage your Pokémon, change your team, or view the Ankidex | **Collection** |
| Change your trainer sprite, see badges, or check the monthly challenge | **Profile** |
| Resolve reviews from other devices | **Mobile & Web Reviews** |
| Look up type matchups, natures, or generations | **Charts** |
| Copy Pokémon for Showdown or PokéPaste | **Share Pokémon** |
| View the leaderboard, join Discord, or rate the add-on | **Community** |
| Sync, back up, transfer, or recover a save | **Saves & Backups** |
| Download resources, check files, repair the database, or view logs | **Tools** |
| Configure the add-on | **Settings…** |
| Read the guide, report a bug, check for updates, or see your version | **Help** |

</details>

---

## Compatibility and Support

- **Anki version:** Requires Anki 2.1.66 or newer (PyQt6).
- **Linux:** Before filing a bug on Linux, test with the official build from [ankitects/anki Releases](https://github.com/ankitects/anki/releases). Distro packages and Flatpaks sometimes bundle mismatched Qt libraries.
- **Bug reports:** Open **Ankimon → Help → Report a Bug on GitHub…** inside Anki, or file a [new bug report](https://github.com/h0tp-ftw/ankimon/issues/new?template=bug_report.md).
- **Questions and help:** Ask on the [Ankimon Discord server](https://discord.gg/eY8jPHZw4z) or open a thread in [Discussions](../../discussions).

---

## Contributing

Ankimon is maintained by volunteers, and you do not need prior coding experience to help. Both original authors started as beginners. You can report bugs, test pull requests, improve docs, or submit code.

- Read [CONTRIBUTING.md](CONTRIBUTING.md) for local setup (`python setup.py`), branch rules, and running tests.
- Join the [Ankimon Discord](https://discord.gg/eY8jPHZw4z) and pick up the New Contributors role if you want a hand getting started.
- Create your own branch (`yourname/feature-name`) and open a Pull Request into `main` rather than committing to `main` directly.

---

## Contributors

<div align="center">

<p>
  <a href="https://github.com/h0tp-ftw/ankimon/graphs/contributors"><img src="https://img.shields.io/github/contributors/h0tp-ftw/ankimon?label=Contributors&color=58a6ff" alt="GitHub Contributors" /></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-Welcome-10b981" alt="PRs Welcome" /></a>
</p>

Ankimon (`h0tp-ftw/ankimon`) continues the original [Unlucky-Life/Ankimon](https://github.com/Unlucky-Life/Ankimon) project created by [@Unlucky-Life](https://github.com/Unlucky-Life).

<h3>Ankimon Contributors (<code>h0tp-ftw/ankimon</code>)</h3>

<a href="https://github.com/h0tp-ftw/ankimon/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=h0tp-ftw/ankimon&columns=11&max=100" alt="h0tp-ftw/ankimon Contributors" />
</a>

<br /><br />

<sub><b>Honorable Mentions:</b> <b>h0tp</b> (<a href="https://github.com/h0tp-ftw">@h0tp-ftw</a>) · <b>Peace</b> (<a href="https://github.com/thepeacemonk">@thepeacemonk</a>) · <b>Gill</b> (<a href="https://github.com/gykoh">@gykoh</a>) · <b>richy</b> (<a href="https://github.com/richy431">@richy431</a>)</sub>

<br /><br />

<details>
<summary>Full contributors list with commit links</summary>

<br />

<!-- ALL-CONTRIBUTORS-LIST:START - Do not remove or modify this section -->
<!-- prettier-ignore-start -->
<!-- markdownlint-disable -->
<table>
  <tbody>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/h0tp-ftw"><img src="https://github.com/h0tp-ftw.png?s=80" width="80px;" alt="h0tp-ftw"/><br /><sub><b>h0tp-ftw</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=h0tp-ftw" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/thepeacemonk"><img src="https://github.com/thepeacemonk.png?s=80" width="80px;" alt="thepeacemonk"/><br /><sub><b>thepeacemonk</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=thepeacemonk" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Axil12"><img src="https://github.com/Axil12.png?s=80" width="80px;" alt="Axil12"/><br /><sub><b>Axil12</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Axil12" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Someon1e"><img src="https://github.com/Someon1e.png?s=80" width="80px;" alt="Someon1e"/><br /><sub><b>Someon1e</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Someon1e" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/ArdentRoe"><img src="https://github.com/ArdentRoe.png?s=80" width="80px;" alt="ArdentRoe"/><br /><sub><b>ArdentRoe</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=ArdentRoe" title="Code">💻</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/abr-projects"><img src="https://github.com/abr-projects.png?s=80" width="80px;" alt="abr-Projects"/><br /><sub><b>abr-Projects</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=abr-Projects" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Zuukiny"><img src="https://github.com/Zuukiny.png?s=80" width="80px;" alt="Zuukiny"/><br /><sub><b>Zuukiny</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Zuukiny" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/gjgress"><img src="https://github.com/gjgress.png?s=80" width="80px;" alt="gjgress"/><br /><sub><b>gjgress</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=gjgress" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/richy431"><img src="https://github.com/richy431.png?s=80" width="80px;" alt="richy431"/><br /><sub><b>richy431</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=richy431" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/MrElektronz"><img src="https://github.com/MrElektronz.png?s=80" width="80px;" alt="MrElektronz"/><br /><sub><b>MrElektronz</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=MrElektronz" title="Code">💻</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Koconnor03"><img src="https://github.com/Koconnor03.png?s=80" width="80px;" alt="Koconnor03"/><br /><sub><b>Koconnor03</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Koconnor03" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/MORGANlTE"><img src="https://github.com/MORGANlTE.png?s=80" width="80px;" alt="MORGANlTE"/><br /><sub><b>MORGANlTE</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=MORGANlTE" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/OuraN2O"><img src="https://github.com/OuraN2O.png?s=80" width="80px;" alt="OuraN2O"/><br /><sub><b>OuraN2O</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=OuraN2O" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Unlucky-Life"><img src="https://github.com/Unlucky-Life.png?s=80" width="80px;" alt="Unlucky-Life"/><br /><sub><b>Unlucky-Life</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Unlucky-Life" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/hakimh2"><img src="https://github.com/hakimh2.png?s=80" width="80px;" alt="hakimh2"/><br /><sub><b>hakimh2</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=hakimh2" title="Code">💻</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/AIbrahimv2"><img src="https://github.com/AIbrahimv2.png?s=80" width="80px;" alt="AIbrahimv2"/><br /><sub><b>AIbrahimv2</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=AIbrahimv2" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/scotej"><img src="https://github.com/scotej.png?s=80" width="80px;" alt="scotej"/><br /><sub><b>scotej</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=scotej" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/maciej-baruch"><img src="https://github.com/maciej-baruch.png?s=80" width="80px;" alt="maciej-baruch"/><br /><sub><b>maciej-baruch</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=maciej-baruch" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/mathieulabs"><img src="https://github.com/mathieulabs.png?s=80" width="80px;" alt="mathieulabs"/><br /><sub><b>mathieulabs</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=mathieulabs" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/jupiterslegacy"><img src="https://github.com/jupiterslegacy.png?s=80" width="80px;" alt="jupiterslegacy"/><br /><sub><b>jupiterslegacy</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=jupiterslegacy" title="Code">💻</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Nut2026"><img src="https://github.com/Nut2026.png?s=80" width="80px;" alt="Nut2026"/><br /><sub><b>Nut2026</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Nut2026" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/slager2"><img src="https://github.com/slager2.png?s=80" width="80px;" alt="slager2"/><br /><sub><b>slager2</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=slager2" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/JadonKJones"><img src="https://github.com/JadonKJones.png?s=80" width="80px;" alt="JadonKJones"/><br /><sub><b>JadonKJones</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=JadonKJones" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/esakkas24"><img src="https://github.com/esakkas24.png?s=80" width="80px;" alt="esakkas24"/><br /><sub><b>esakkas24</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=esakkas24" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/MrQuack64"><img src="https://github.com/MrQuack64.png?s=80" width="80px;" alt="MrQuack64"/><br /><sub><b>MrQuack64</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=MrQuack64" title="Code">💻</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/liwoe"><img src="https://github.com/liwoe.png?s=80" width="80px;" alt="liwoe"/><br /><sub><b>liwoe</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=liwoe" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/Euophrys"><img src="https://github.com/Euophrys.png?s=80" width="80px;" alt="Euophrys"/><br /><sub><b>Euophrys</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=Euophrys" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/NamelessGO"><img src="https://github.com/NamelessGO.png?s=80" width="80px;" alt="NamelessGO"/><br /><sub><b>NamelessGO</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=NamelessGO" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/squirtleai"><img src="https://github.com/squirtleai.png?s=80" width="80px;" alt="squirtleai"/><br /><sub><b>squirtleai</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=squirtleai" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/limeefun"><img src="https://github.com/limeefun.png?s=80" width="80px;" alt="limeefun"/><br /><sub><b>limeefun</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=limeefun" title="Code">💻</a></td>
    </tr>
    <tr>
      <td align="center" valign="top" width="20%"><a href="https://github.com/AlbertY123"><img src="https://github.com/AlbertY123.png?s=80" width="80px;" alt="AlbertY123"/><br /><sub><b>AlbertY123</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=AlbertY123" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/loaff123"><img src="https://github.com/loaff123.png?s=80" width="80px;" alt="loaff123"/><br /><sub><b>loaff123</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=loaff123" title="Code">💻</a></td>
      <td align="center" valign="top" width="20%"><a href="https://github.com/vuloc080611"><img src="https://github.com/vuloc080611.png?s=80" width="80px;" alt="vuloc080611"/><br /><sub><b>vuloc080611</b></sub></a><br /><a href="https://github.com/h0tp-ftw/ankimon/commits?author=vuloc080611" title="Code">💻</a></td>
    </tr>
  </tbody>
</table>

<!-- markdownlint-restore -->
<!-- prettier-ignore-end -->

<!-- ALL-CONTRIBUTORS-LIST:END -->

</details>

<br />

<a href="CONTRIBUTING.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme/buttons/become-contributor-dark.png" /><source media="(prefers-color-scheme: light)" srcset="docs/screenshots/readme/buttons/become-contributor-light.png" /><img src="docs/screenshots/readme/buttons/become-contributor-dark.png" alt="Become a Contributor" height="38" /></picture></a>

<br /><br />

<h3>Original Creator and Contributors (<code>Unlucky-Life/Ankimon</code>)</h3>

<a href="https://github.com/unlucky-life/ankimon/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=unlucky-life/ankimon&columns=9" alt="Original Ankimon Contributors" />
</a>

<br />
<sub>Made with <a href="https://contrib.rocks">contrib.rocks</a></sub>

<br /><br />

Support [@Unlucky-Life](https://github.com/Unlucky-Life) on Ko-fi:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/A0A7SGLI8)

</div>

<br />

<details>
<summary><b>Star History</b></summary>

<br />

<div align="center">

[![Star History Chart](https://api.star-history.com/svg?repos=h0tp-ftw/ankimon,unlucky-life/ankimon&type=Date)](https://www.star-history.com/#h0tp-ftw/ankimon&unlucky-life/ankimon&Date)

</div>

</details>

<details>
<summary><b>Original README by Unlucky-Life (Archive)</b></summary>

<br />

> Preserved below in honor of [@Unlucky-Life](https://github.com/Unlucky-Life), the original creator of [Unlucky-Life/Ankimon](https://github.com/Unlucky-Life/Ankimon). These notes are from older legacy releases; current versions store saves in SQLite (`ankimon.db`) and should be backed up through **Ankimon → Saves & Backups**.

---

### Ankimon - Gamify Your Learning Experience with Anki

Ankimon is an Anki addon designed to gamify your learning experience by allowing you to catch, collect, train, and fight with Pokémon within the Anki environment. With Ankimon, learning becomes an adventure where you can enhance your knowledge while having fun.

Support my Caffeine Addiction (something that helps building this Addon):

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/A0A7SGLI8)

#### Features

- **Pokémon Collection:** Catch and collect Pokémon as you progress through your Anki decks.
- **Training:** Train your Pokémon to improve their abilities and strengths.
- **Battles:** Engage in battles with other users on Pokémon Showdown to test your knowledge and skills.
- **Interactive Learning:** Ankimon integrates seamlessly with Anki, enhancing your learning process by adding an element of excitement and challenge.

#### How to Use

1. **Installation:** Download and install Ankimon addon for Anki.

   **Important:** You need to download: „Data Files, Sprite Files and Badges and Item Sprites“!

2. **Catch Pokémon:** As you review your Anki cards, encounter and catch Pokémon to add to your collection.
3. **Training:** Train your Pokémon using various methods to strengthen them for battles.
4. **Battles:** Challenge other users on Pokémon Showdown to battles using your trained Pokémon.
5. **Bug Reporting:** If you encounter any issues or bugs, please report them on the [GitHub Issues Page](https://github.com/Unlucky-Life/ankimon/issues). Your feedback helps improve the addon for everyone.

#### Important Notes

- **Linux OS** Before reporting an issue on Linux, make sure you check if it works with the package downloaded directly from the [Anki github](https://github.com/ankitects/anki/releases) as it could be a problem with the package maintained by a third party (distro maintainer or flatpak)
- **Addon Status:** Ankimon is still in development. Please report any bugs you encounter to help improve the addon.
- **Backup Files (legacy JSON saves only):** In older versions, users copied `mypokemon.json` and `mainpokemon.json` before updating. Current versions store progress in SQLite (`ankimon.db`), so use **Ankimon → Saves & Backups** instead.
- **Compatibility:** Currently, Ankimon is **only compatible with PyQt6**. Updates for compatibility with other versions will be provided in the future.

#### Original Screenshots

<div style="display:flex;flex-wrap:wrap;justify-content:center;">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/d3d62c70-8473-407a-92b1-daf37817a9e6" alt="Original Ankimon screenshot 1" width="300" height="200">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/6a1a4979-10d1-4618-81f4-f8865caf7206" alt="Original Ankimon screenshot 2" width="250" height="300">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/ad3bf54f-24dd-4150-abdc-25aa23b6543a" alt="Original Ankimon screenshot 3" width="600" height="200">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/cf131fdc-1ff4-4d67-a6a3-e9d1ec2a3d42" alt="Original Ankimon screenshot 4" width="600" height="200">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/a6f2f1cf-e308-4a02-8c15-9f8a32b32cd7" alt="Original Ankimon screenshot 5" width="600" height="200">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/6bdd303d-3055-4520-b0ae-bc144c3d55b9" alt="Original Ankimon screenshot 6" width="400" height="200">
  <img src="https://github.com/Unlucky-Life/ankimon/assets/77027147/ed6330ad-db26-4894-8375-869704a78a08" alt="Original Ankimon screenshot 7" width="400" height="200">
</div>

Start your Pokémon journey with Ankimon and make learning an adventure!

![Original Ankimon banner](https://github.com/user-attachments/assets/1e5b9f0e-18c4-4115-a73e-08fc2e97f4d8)

</details>

---

## License

Ankimon's code is licensed under the [GNU General Public License v3.0](LICENSE).

Pokémon and Pokémon character names are trademarks of Nintendo, Creatures Inc., and GAME FREAK inc. Ankimon is a fan-made, non-commercial open-source project and is not affiliated with Nintendo, The Pokémon Company, or Anki.
