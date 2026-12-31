# Ankimon Friends — Social Sidebar Frontend

**First things first**
I think especiall now that anki is written with svelte, we could use svelte + tailwindcss + vite like in this PR

it makes the ui *A LOT* easier, it is generally really clean and ships small prebuild files that then get "imported" into anki. Those can be very responsive bc. of svelte. it would be greate to generally migrate to it.

> **Status: Work in Progress (not fully implemented yet)**  
> This directory holds the **dev-only** Svelte 5 + Tailwind CSS v4 source for the Ankimon Friends sidebar. The compiled static bundle is written to `src/Ankimon/social/web/` (`social.js` and `social.css`) so Anki users and CI never need Node.js or `npm`.

---

## Architecture

### High-Level Flow

```text
[Svelte 5 UI]  <── window.pycmd("social:...") ──>  [sidebar.py: SocialSidebarDock]
(AnkiWebView)  ── window.dispatchEvent(...)  ──>   ├─ _GlobalZoomSync (Ctrl+Wheel / ±)
                                                   ├─ VerticalTabButton (floating handle)
                                                   ├─ sprites.py (LRU base64 hydration)
                                                   ├─ storage.py (per-URL auth/ETag cache)
                                                   └─ client.py (stdlib HTTP + PoW solver)
                                                             │
                                                             ▼
                                                   [ankimon-api (Rust + PostgreSQL)]
```

### Key Design Decisions

* **Dev-only source vs. shipped bundle:** `social-frontend/` lives at the repository root (outside `src/Ankimon/`) so release zips never ship `node_modules/` or source files. `vite build` outputs deterministic filenames (`social.js`, `social.css`) directly into `src/Ankimon/social/web/`.
* **Tight `setWebExports` + Python sprite hydration:** Instead of exposing all of `addon_sprites/trainers/` and `items/` to Anki's local web server, `sprites.py` resolves only the unique sprites needed for the current friends list (max 50), validates paths, LRU-caches PNG data URIs in memory, and sends them in a deduplicated `sprites` map.
* **Zero Anki CSS bleed:** `src/main.ts` strips Anki's unlayered `/_anki/` stylesheets inside the sidebar WebView so Tailwind v4 `@layer utilities` always win, while preserving `window.pycmd` and `body.nightMode`.
* **Frameless overlay + synced zoom:** `SocialSidebarDock` mounts directly on `mw.centralWidget()` (no `QDockWidget`, no white gap when collapsed, no resize splitter). `_GlobalZoomSync` listens on `QApplication` so `Ctrl+Wheel` / `Ctrl+±/0` zoom Anki's main WebView and the sidebar in lockstep.
* **Per-URL storage isolation:** `SocialStorage` (`user_files/social_auth.json`, gitignored) namespaces tokens, ETags, and cached state by `base_url` so local dev, mock previews, and production never overwrite each other.
* **No mock data in production builds:** `DEV_MOCK_STATE` in `src/lib/bridge.ts` is strictly gated behind `import.meta.env.DEV` and tree-shaken out of `npm run build`.

### Project Layout

| Path | Responsibility |
| :--- | :--- |
| `social-frontend/src/App.svelte` | Main UI (friend cards, filters, claim banners, Add Friend modal, onboarding) |
| `social-frontend/src/lib/bridge.ts` | `window.pycmd` wrapper + `import.meta.env.DEV`-only mock fallback |
| `social-frontend/src/lib/types.ts` | TypeScript interfaces matching `ankimon-api` payloads |
| `social-frontend/src/app.css` | Theme variables (`:root` + `body.nightMode`) and Tailwind v4 entry |
| `social-frontend/vite.config.ts` | Fixed-filename build into `../src/Ankimon/social/web` |
| `src/Ankimon/social/` | Python client, storage, sprite resolver, and frameless Qt overlay |

---

## Known Gaps / Not Yet Implemented

* **Reward application hook:** `on_rewards_claimed` in `mount_social_sidebar(...)` is not yet wired to Ankimon's local `items.json` / Pokédollar save layer.
* **Automatic profile sync:** `PATCH /v1/profile` is not yet triggered automatically when the trainer changes their Buddy Pokémon or trainer sprite in Ankimon.
* **Production client header:** `PROD_CLIENT_HEADER` in `src/Ankimon/social/client.py` must match the production server's `ANKIMON_CLIENT_HEADER` before release. Local dev defaults to `DEV_BASE_URL` / `DEV_CLIENT_HEADER` via `resolve_social_config()`, and can be overridden with `ANKIMON_SOCIAL_ENV`, `ANKIMON_SOCIAL_URL`, and `ANKIMON_CLIENT_HEADER`.
* **Test coverage:** Automated frontend and Python integration tests still need to be written (see below).

---

## Testing — Important Requirements

> **Never run tests against the production server (`https://ankimon-backend.nozomi-home.art`) or your real database.** Always isolate tests so a real save or live Postgres instance cannot be wiped or polluted.

### What Needs to Be Written

1. **Python unit & integration tests (`tests/`):**
   * `SocialClient`: PoW solver correctness, `ETag` / `304 Not Modified` handling, error mapping (`401`, `404`, `409`, `429`, network timeout).
   * `SocialStorage`: per-`base_url` namespacing, atomic writes, `clear_auth()` only removing the active URL's entry (not wiping other environments).
   * `sprites.py`: path traversal rejection, `_SAFE_SPRITE_RE` filtering, missing sprite fallback, LRU cache deduplication.
   * Mocked HTTP responses (e.g., `unittest.mock` or ephemeral local test server on `127.0.0.1:0`) — **never** hitting the live backend.
2. **Backend test isolation (`ankimon-api`):**
   * Keep automated tests strictly on the ephemeral, RAM-only (`tmpfs`) PostgreSQL container via `./scripts/test.sh` (port `5433`), which uses isolated `#[sqlx::test]` databases and tears down automatically.
   * Ensure local dev/demo scripts cannot target `DATABASE_URL` pointing at production.
3. **Frontend checks:**
   * Component/logic tests (e.g. Vitest) for filter tabs (`All`, `Streaks`, `Gifts`), gift cap disabling, and claim-summary formatting.
   * Keep `svelte-check` and `vite build` green with 0 errors and 0 warnings.
4. **Anki & Repo CI gates:**
   * Verify `make verify` (`ruff`, Tier-1 headless harness, `pytest`) passes with lazy/safe `aqt` imports.
   * Check `.github/workflows/privacy_check.yml` and `.github/workflows/integrity_tests.yml` for outbound HTTP and `setWebExports` compliance.

---

## Development Commands

```bash
# Install dependencies (one-time)
make social-install

# Preview UI in browser with dev-only mock data
make social-dev

# Auto-rebuild into src/Ankimon/social/web/ on save
make social-watch

# Type-check and build production bundle (zero mocks)
cd social-frontend
npx svelte-check --tsconfig ./tsconfig.app.json && npm run build
```

To test inside Anki against a **local** `ankimon-api` instance:

```bash
ANKIMON_SOCIAL_URL=http://127.0.0.1:8080 \
ANKIMON_CLIENT_HEADER=dev-local \
anki
```
