# Ankimon — Agent & Contributor Guide

## What is Ankimon?

A Pokemon game addon for [Anki](https://apps.ankiweb.net/) — the spaced repetition flashcard app. Every card review triggers a Pokemon battle. You catch, evolve, and collect Pokemon while studying.

The addon runs inside Anki's Python/Qt environment. `aqt` is Anki's module, `mw` is the main window singleton.

## Repository Structure

```
src/Ankimon/              # The Anki addon (symlinked to addons21/ for dev)
  __init__.py             # Entry point — imports, wiring, hook registration
  ankiweb_updates.py      # Anki's own add-on updates: leaves Ankimon out (a setting), closes its files for an install
  battle_loop.py          # Core battle loop (on_review_card), BattleState dataclass
  card_hooks.py           # Card timer + answer quality tracking hooks
  changelog.py            # GitHub changelog fetch + update notification
  discord_integration.py  # Discord Rich Presence hooks
  hook_registry.py        # Catch/defeat hook system for external integrations
  profile_hooks.py        # Profile lifecycle: tip of the day, monthly pokemon, sync
  reviewer_ui.py          # Reviewer shortcut keys + bottom bar buttons
  startup.py              # Boot sequence: backup, migration, assets, first enemy
  singletons.py           # Production composition root: build_core() + builds Qt windows + back-compat names
  core.py                 # [NEW] aqt-free composition (build_core) — builds game state with NO Qt
  services.py             # [NEW] service registry: db/logger/settings/game-state + UI/window ports
  events.py               # [NEW] structured event bus — OFF by default, zero-cost; observability seam
  ui_port.py              # [NEW] UI presenter port (HeadlessPresenter, aqt-free)
  gui_presenter.py        # [NEW] QtPresenter — production implementation of the UI port
  resources.py            # File paths (honors ANKIMON_USER_PATH override), constants, version detection
  business.py             # CP calculation, experience formulas
  functions/              # Game logic functions (encounters, battles, badges, etc.)
  pyobj/                  # Qt dialog classes (battle window, bag, evolution, trade, etc.)
  monthly_challenge/      # Standalone pixel-UI windows outside the web shell
    monthly_challenge_window/         # Monthly Challenge window: monthly_challenge.py (mechanism
                                      #   moved from pyobj/pokemon_trade.py), bridge + .html/.css/.js
    monthly_challenge_announcement/   # The "Monthly Challenge Begins!" floating announcement:
                                      #   window + bridge + .html/.css/.js page
  gui_classes/            # More UI classes (team overview, file check, etc.)
  classes/                # Additional domain classes
  web/                    # Shared web assets; pixel-ui.css is the UI design system
  webshell/               # Reusable web-shell host (WebShellHost) + live-update bridge
  ankimon_items_web/      # Items/Shop/Bag web-shell screen + backends
  ankimon_profile_web/    # Profile and Team web-shell screens
  ankimon_pc_web/         # Pokémon PC web-shell screen: pc_data.py (aqt-free) + pc_bridge.py
  ankimon_mobile_web/     # Mobile companion web view (battle replay / history)
  ankisync_web/           # AnkiSync window: pairing, comparing and choosing saves
  ankidex/                # Ankidex (Pokedex) web UI
  achievements/           # Achievement system
  encounter_simulator/    # Encounter-rate simulation web tool (dev/tuning)
  poke_engine/            # Battle simulation engine (from ArdentRoe/poke-engine)
  user_files/             # User data directory (gitignored — DB, sprites, saves)
    sprites/              # Pokemon sprites (gitignored, downloaded on first run)
    ankimon.db            # SQLite database (all user data post-migration)
tests/                    # Test suite                          (DEV-ONLY — not shipped)
harness/                  # Headless agent harness — DEV-ONLY, OUTSIDE src/, NEVER in the .ankiaddon
.tier2/                   # Tier-2 env (venv + Qt libs + sprite cache + screenshots) — gitignored
```

> **What ships:** the `.ankiaddon` is built from `src/Ankimon/` only. Everything an agent
> uses to test (`harness/`, `tests/`, `.tier2/`) lives **outside** `src/` and is never packaged.
> Keep it that way — see "Headless agent harness" below.

## Architecture

### Data Flow

1. User reviews a card in Anki
2. `card_hooks.py` tracks timing and answer quality
3. `battle_loop.py` runs the battle (calls poke-engine)
4. `encounter_functions.py` handles catch/defeat/level-up
5. `reviewer_obj.py` updates the HUD via JavaScript injection

### Key Singletons (singletons.py)

- `main_pokemon` / `enemy_pokemon` — PokemonObject instances
- `settings_obj` — Settings loaded from DB or config.obf
- `ankimon_tracker_obj` — Tracks reviews, battles, multipliers
- `ankimon_db` — AnkimonDB (SQLite database manager)
- `trainer_card` — Player profile (level, cash, badges)

These now live in the `services` registry too (see below); `singletons.py` keeps the
module-level names for back-compat.

### Core / GUI split (the headless seam)

The addon's own logic is being decoupled from Anki/Qt so it can run and be tested
headless (this is what the harness drives):

- `services.py` — a small registry holding db/logger/settings/translator, the live
  game state (tracker, pokemon, trainer card, achievements) and the UI ports. **Read
  shared objects from `services`, not by reaching into `mw`.**
- `core.py` `build_core()` — aqt-free composition of the game state, called by BOTH
  `singletons.py` (production — then it builds the Qt windows) and the harness (which
  wires recording fakes instead). One source of truth so they can't drift.
- `events.py` — a structured event bus. Off by default (a single bool check, zero
  cost in production); the harness enables it to observe outcomes. Emit a semantic
  event at notable moments (encounter/battle/catch/defeat/faint/levelup/evolution).
- `ui_port.py` / `gui_presenter.py` — the UI presenter port. Input dialogs and error
  reporting go through `services.ui` (QtPresenter in production, a headless presenter
  in the harness) instead of importing Qt dialogs inside the logic.
- Pure-output GUI helpers (tooltips, sounds, popups) are **self-adapting**: guard the
  Qt import, always emit an event, render only when Qt is present.

**When adding logic:** read shared state from `services`; route any new dialog/popup
through `services.ui`; emit an event for any notable outcome; keep `aqt`/`PyQt6` out of
core modules' top-level imports (guard or lazy-import) so they stay headless-importable.

### Web shell & feature surfaces

#### UI design system — required for every interface

**Ankimon's own windows use the pixel UI.** That covers new and restyled web screens,
pop-ups, mock-ups, prototypes and demo pages, even throwaway ones. Whatever is **over a
card** (HUD, battle messages, buttons, item and move pickers) looks like Anki instead.
Read [`docs/design-system.md`](docs/design-system.md) before you write any markup or
styles, and open `docs/design-system/index.html` to see every part.

- Link `src/Ankimon/web/pixel-ui.css` and put `class="pixel-ui"` on `<body>`. Build with
  its `px-*` parts and color variables. A page's own stylesheet does layout only.
- Use the guide's numbers for [space](docs/design-system.md#space) and
  [type](docs/design-system.md#type). Uneven padding is the most common fault, so look at
  the result at every window size before you show it.
- Corners are stepped, never rounded (`border-radius: 0`), and the line follows the steps
  without a gap: `background: var(--box)`, not a `box-shadow`.
- A row gets the gold cursor, a tile a blue fill. Gold means only "you are here". Blue
  text can be changed or pressed, so prices, stats and counts are white.
- Say each thing once, in one sentence. Leave out boxes, dividing lines and dots between
  facts.
- The name of a shiny Pokémon is in `px-shiny` gold everywhere, without a star. That of a
  gift from a maintainer is in `px-gift` purple.
- Everything works with the arrow keys, with sprites hidden, and in dark and light mode.
- Show a new look as working options on a local page before you build it. The pull request
  has pictures of before and after.
- Need a part that doesn't exist? Add it to `pixel-ui.css`, the guide and the example page
  together. `tests/test_design_system.py` fails if they drift apart.
- Don't restyle an older screen as a side effect of other work.

See [Ankimon UI design](docs/design.md) for each screen, the Poké Ball window icon, the
reviewer controls and screenshots from Anki.

Several screens render as QWebEngine web views inside one shared window:

- **Web shell** — `ankimon_items_web/shop_obj.py` `AnkimonItemsWeb` (a `QDialog`) holds
  every web screen (Items/Shop/Bag, Ankidex, Settings, Profile, Team, Pokémon PC, Mobile,
  History, Backup, Update) in a `QStackedWidget` behind one nav dropdown; the screen ids are its
  `SCREEN_*` constants. The menu opens it at a screen through `_open_shell_at(screen)`,
  a callback inside `menu_buttons.create_menu_actions`. Screens that react to gameplay are listed in its `_live_refreshers` (see
  `ankimon_items_web/LIVE_UPDATES.md`). `singletons.get_items_window()` imports it lazily,
  so QtWebEngine loads only when the shell first opens. `webshell/host.py` `WebShellHost`
  is an unused generic frame, exercised only by `tests/test_scaffolding_smoke.py`; don't
  build on it without consolidating the two first.
- **Ankidex** (`ankidex/`) — the web Pokedex (successor to the older "Pokedex V2"). Keep
  terminology consistent with the UI: **Capture Requirements** (not "Prerequisites") and
  **Total Progress** (not "Registry Progress" or "Completion Status").
- **Pokémon PC** (`ankimon_pc_web/`) — the boxes and the details of one Pokémon.
  `pc_data.py` holds the rules and needs no Qt, `pc_bridge.py` passes the calls of the page
  on to it. Everything that changes a Pokémon's moves goes through
  `functions/move_locks.py` `change_moves()`, so that locked moves and **Take back** stay
  right.
- **Mobile sync** (`ankimon_mobile_web/` + `pyobj/ankimon_sync.py`) — syncs Pokemon data
  across devices via Anki's media sync and replays mobile-recorded battles on desktop.
- **Encounter overhaul** (`functions/encounter_functions.py`) — the EP / Mastery-Index
  encounter economy: 9 tiers (incl. Paradox), regional forms, Mega/Gmax, and 7 independent
  pity trackers.
  Design reference: `docs/encounter_overhaul_spec.md`. Mega/Gmax/alternate-form IDs
  ≥ 10000 must be resolved to their base species via `check_id_ok()` before gen-toggle or
  dex checks.
- **Branch self-updater** (`changelog.py` `schedule_branch_update_check`) — polls for new
  commits on the tracked branch once the profile is open, gated on boot-time connectivity.
  Porting reference: `docs/updater_porting_guide.md`.

These surfaces still follow the seam: read shared state from `services`, route dialogs
through `services.ui`, and keep QtWebEngine imports out of the headless core.

### Data Storage

All user data is in SQLite (`user_files/ankimon.db`). The `database_manager.py` handles all DB operations. Legacy JSON files are migrated on first run via `migration_dialog.py`.

Key tables: `captured_pokemon`, `items`, `badges`, `team`, `pokemon_history`, `metadata`

## Running Tests

```bash
# Install dependencies (once)
pip install pytest pytest-qt PyQt6 markdown

# Run all tests
python -m pytest tests/ 

# Run just the integrity test (imports every module)
python -m pytest tests/test_addon_integrity.py 

# Faster: split the files between processes (needs `pip install pytest-xdist`)
python -m pytest tests/ -n auto --dist loadfile
```

Files can run in any order, in any split, or alone, and so can the tests inside them.
`tests/conftest.py` gives each file its own `sys.modules`, environment and save folder, and
undoes what each test changed. Set up what a test needs in the test or a fixture, never by
relying on an earlier one. See [`tests/README.md`](tests/README.md#keeping-tests-independent).

All tests should pass. The integrity test imports every module in `src/Ankimon` to catch ImportError/AttributeError at load time.

## Running Anki for Manual Testing

```bash
# Using the anki-vscode dev setup:
<PATH_TO_ANKI_EXECUTABLE> -b "<PATH_TO_ANKI_PROFILE>"

# Quick 20-second smoke test:
timeout 20 <PATH_TO_ANKI_EXECUTABLE> -b "<PATH_TO_ANKI_PROFILE>" 2>&1 || true
```

Clean startup should show: `AnkimonDB: Database schema initialized.` and `Ankimon Startup.` with no tracebacks.

## Headless agent harness (`harness/` — DEV-ONLY, never shipped)

Lets an agent **play and test Ankimon with no Anki and no clicking** — and observe
every outcome as a structured event stream. It lives in `harness/` (a sibling of
`src/`), so it is never part of the `.ankiaddon`. Full docs: **`harness/README.md`**.

**The one command (use this):** `python3 harness/check.py` runs the entire Tier-1 suite
(import probes + smoke play-through + regression test) — no Anki/Qt/pip — and exits non-zero
on any failure. CI runs it on **every PR** (`.github/workflows/harness.yml`), so the loop is:
write code → `python3 harness/check.py` → green → review → ship. `--doctor` diagnoses setup;
`make check` is equivalent if you have make. New `probe_*.py` files join the gate automatically.

Two tiers:

**Tier 1 — fast, zero-deps (no Anki, no Qt).** Imports the aqt-free core directly and
drives the real battle loop with recording fake windows. Runs under plain `python3`.
Best for logic/PR validation (and CI without Qt).

```bash
python3 harness/checks/probe_leaves.py        # all core modules import without aqt
python3 harness/scenarios/smoke_play.py       # answer cards, catch + defeat
python3 harness/scenarios/longrun.py 2000     # thousands of turns; aggregates events
python3 tests/test_headless_harness.py        # pytest-compatible regression test
```

**Tier 2 — the REAL add-on, headless (offscreen Qt).** Boots the genuine
`import Ankimon` (real `__init__` → `singletons` → every real Qt window) with only the
Anki host faked (`harness/fake_aqt.py`) and real PyQt6 in offscreen mode. Reproduces
real-Qt behaviour — widget memory, glitches, crashes — and runs window-internal logic
(bag, evolution, etc.). Sudo-free setup (venv + locally-extracted Qt libs under `.tier2/`):

```bash
bash harness/setup_tier2.sh                 # one-time: venv + native Qt libs (no sudo)
python3 harness/fetch_sprites.py            # optional: real sprite set (~600MB), pixel-accurate
source .tier2/env.sh                        # LD_LIBRARY_PATH + QT_QPA_PLATFORM=offscreen + venv
python -m harness.checks.probe_real_play    # boot + play the real add-on
python -m harness.scenarios.pc_moves        # catch a Pokemon, change its moves in the PC
python -m harness.scenarios.soak 5000       # memory soak — watch RSS for leaks
python -m harness.scenarios.screenshots     # PNG of the real battle window
```

**Using it to validate changes:**
- Editing core/game logic → run a Tier-1 scenario (or `tests/test_headless_harness.py`)
  and confirm: no `error` events, HP stays in `[0, max]`, caught-count/levels move as
  expected. `drain_events()` after each action is how you observe.
- Editing a real window → run the matching Tier-2 scenario + a screenshot.
- Reproducing a bug report ("X's move/ability won't work") → construct the exact
  state and drive it: `Driver(seed={"main": {...}})` for a specific team, `set_enemy(...)`
  for a specific wild Pokemon, or `Driver(db=<save>)` to boot on an existing save, then
  watch the `battle` events. See `harness/fixtures.py` + `harness/checks/probe_fixtures.py`.
  (Dev-only — `fixtures.py` only writes the same plain-JSON DB a user can already edit;
  it stays in `harness/`, never `src/`, and generated saves are throwaway, never committed.)
- Hunting bugs/leaks/regressions → fuzz actions, soak for memory, or diff the event
  stream of two branches.
- Profiling perf/leaks → wrap a workload in `harness/diagnostics.py` `profile(d, memory=True)`
  (or `scenarios/profile_battles.py N`) for DB-query counts (spots N+1s/rescans), cProfile
  hotspots, and RSS/tracemalloc growth. Query counts + cProfile shape are hardware-independent;
  wall/RSS are indicative on this box, not the user's felt latency. Swap the engine with
  `backend="pyinstrument"` (etc.) — optional tools come from `harness/requirements-dev.txt`.
- Stepping through code → it's a normal process: `python3 -m pdb <scenario>`, or attach debugpy
  (`harness/debug.py`, or `python3 -m debugpy --listen 5678 --wait-for-client <scenario>`) to set
  breakpoints in `src/Ankimon` and inspect variables mid-battle. Tooling/debug packages go in a
  venv via `harness/requirements-dev.txt` — **never** as add-on deps (the shipped addon stays dep-free).
- Long-horizon: the session is persistent — issue thousands of sequential actions
  (`longrun.py` / `soak.py` do 10k+; ~900 turns/s in Tier 1). Real-time delays are
  skipped (full speed); the **calendar** is controllable — pass `clock_start=datetime(...)`
  and call `advance_time(days=…, hours=…)` to drive day/night evolutions, daily resets,
  and streaks. Full **event + action reference** is in `harness/README.md`.

**Harness rules (important):**
- It MUST stay outside `src/`. **Never move harness/test tooling into `src/Ankimon`** —
  that directory is the shipped add-on.
- Dependency is one-way: `harness/` imports `src/Ankimon`, never the reverse.
- `.tier2/` is gitignored (large, machine-specific); recreate with `setup_tier2.sh` /
  `fetch_sprites.py`.
- Tier 2 prerequisites: PyQt6 + native Qt libs (the setup script handles both without
  sudo); poke_engine submodule initialized (`git submodule update --init`).

## Making Changes

### Rules

- Run `pytest tests/` if making changes that affect Python code. All tests must pass.
- Run the Anki smoke test for anything touching startup, imports, or singletons.
- Never modify user data files (anything gitignored).
- The `__init__.py` is a thin orchestrator — add new logic to the appropriate extracted module, not to init.
- `singletons.py` / `core.py` instantiate objects — don't add game logic there.
- Imports from `poke_engine/` should stay within `src/Ankimon/poke_engine_hooks/`, which owns the Ankimon integration. The engine itself has zero ankimon imports.
- Keep core modules aqt-free: read db/logger/settings/state from `services`, route dialogs/popups through `services.ui`, and guard or lazy-import any `aqt`/`PyQt6` so the modules stay headless-importable.
- You can validate most logic changes WITHOUT launching Anki via the headless harness (see "Headless agent harness") — much faster than the Anki smoke test.

### PR Workflow

- Every change goes through a PR, even small fixes. No direct pushes to main.
- PRs from external contributors: push adapted code to their branch if `maintainerCanModify` is true, then merge their PR so they get credit.
- Reference the original issue/PR number in commit messages: `fix: nickname bug (#361)`

### Common Pitfalls

- `aqt` and `anki` modules are only available inside Anki runtime. Tests must mock them.
- The oldest Anki that Ankimon supports is 2.1.66, with Python 3.9, Qt 6.5 and Chromium 108. Anki 25.09, which many players have, comes with Chromium 122. What only they need goes in `older_anki.py`, `web/older-anki.css` and `web/older-anki.js`, which change nothing on the newest Anki. That stylesheet repeats rules of the pages in a way that an old browser can read, so change both together. CI runs the browser probes with the browsers of 25.09, 24.11 and 2.1.66 too, and all tests on 2.1.66.
- Qt widgets can only be created/accessed on the main thread.
- `settings_obj.get()` is called live everywhere — values are not cached at startup.
- Sprites are gitignored and downloaded on first run. Source of truth: `h0tp-ftw/ankimon-sprites` repo.
- No synchronous disk I/O in the review path. Static data (pokedex/learnsets/sprites) is parsed once at startup — use the cached lookups (`search_pokedex_by_id`, `_get_learnset_moves`).
- Background `QueryOp` workers must never touch Qt widgets — return plain data and do all UI work in the main-thread success callback.
- Mega/Gmax/alternate-form IDs ≥ 10000 must be resolved to a base species via `check_id_ok()` for gen-toggle and dex checks.
- Ids from 20001 are Ankimon's own forms (Burmy's cloaks), which the games give no id. Their sprites ship in `addon_sprites/pokemon`, not in the downloaded pack.
- Forms that share a species' wild encounters (cloaks, sizes) go in `encounter_data.FORM_WEIGHTS`, not in a tier list, so the species doesn't become more common.
- The games don't name such forms (or Rotom's), so show the species' name: `_ONE_NAME_SPECIES` in `pokedex_functions.py` and `ankidex.js`. Never show a raw `name` like "rotomwash"; use `display_name` or `get_pretty_name_for_id`. Where a player looks at one or chooses one, add its form with `add_form_to_name`.
- Module-level state (a dict/set/list, a `global`, an `lru_cache`) outlives a profile: Anki switches and reopens profiles without reloading the add-on. Per-profile state must be cleared from `profile_hooks._on_profile_close` or `_on_profile_did_open`.
- Saved data is untrusted: a loader returns `None` for anything the game cannot use, rather than letting it fail later in battle.
- Lowercase name keys (and strip hyphens where applicable) before DB saves / cache lookups — capitalized-name JSON lookups fail silently.

### Checked rules

Many rules are checked by `tests/test_static_rules.py`, `tests/test_addon_integrity.py`
and the harness probes, and are not repeated here. Run `python3 harness/check.py` and
`pytest tests/`; a failing check explains its rule.

## External Repos

- `h0tp-ftw/ankimon-sprites` — Sprite assets. GitHub Action auto-builds ZIP + syncs to HuggingFace.
- `ArdentRoe/poke-engine` — Battle simulation engine used as a submodule.
- `h0tp-ftw/anki-vscode` — Dev environment setup for running Anki with debugger.
