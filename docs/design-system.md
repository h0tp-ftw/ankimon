# Ankimon pixel UI

Every Ankimon interface should feel like the Settings page: a dark or light game menu with stepped pixel corners, one gold cursor, and a dialogue box that explains the current choice. These rules apply to web screens, pop-ups, Qt windows, mock-ups, and demo pages.

![Every part of the pixel UI](screenshots/design-system.png)

- **Shared styles:** [`src/Ankimon/web/pixel-ui.css`](../src/Ankimon/web/pixel-ui.css) is the single source for shared colors and components.
- **Examples:** Open [`docs/design-system/index.html`](design-system/index.html) to try the components and copy their markup.
- **Screens in use:** Settings and Items (`src/Ankimon/ankimon_items_web/`), Profile and Team (`src/Ankimon/ankimon_profile_web/`), Ankidex (`src/Ankimon/ankidex/ankidex.html`), Backup Manager and Update Manager (`src/Ankimon/ankimon_manager_web/`), Mobile & Web Reviews with Battle History (`src/Ankimon/ankimon_mobile_web/`), and the Item Wishlist pop-up (`src/Ankimon/dialog_boxes/item_wishlist/wishlist_popup.html`).

Move another screen to the pixel UI when you next change its appearance, then add it to `SCREENS` in `tests/test_design_system.py`.

## Start a screen

```html
<link rel="stylesheet" href="../web/pixel-ui.css">
<link rel="stylesheet" href="my-screen.css">  <!-- layout only -->
<body class="pixel-ui">
```

If the page also needs `shop.css`, load it first. A screen in the web shell can load `pixel-shell.css` between the shared pixel stylesheet and its own stylesheet, as Settings, Items, and Mobile & Web Reviews do. It provides their shared layout:

| Class | Purpose |
| --- | --- |
| `sidebar-nav`, `sidebar-actions` | Sidebar sections and their buttons |
| `page-title`, `page-select` | Current section; the select replaces the sidebar in narrow windows |
| `page-tabs`, `page-content` | Page tabs and scrollable content |
| `page-help` | Dialogue box below the content |
| `page-panel` | Right-side panel; moves below the content in narrow windows |

For mock-ups outside the repository, paste `pixel-ui.css` into the page. Older screens can use individual components without changing their layout: load `pixel-ui.css` before the page stylesheet and add `class="pixel-ui"` to the component's container instead of `<body>`. The [title menu](design.md#title-menu) uses this approach.

## Rules

1. **Show, don't decorate.** Keep rows free of boxes, stripes, and divider lines. Group them with spacing and small headings. Tables may shade rows so the eye can follow each record across. A line beneath a title must show meaningful data, such as grades or a team, so its segments are distinguishable.
2. **Use one cursor.** Gold means “you are here” for mouse and keyboard navigation. Do not use it for other selectable elements; the name of a shiny Pokémon is the exception. A cursor beside a blue value makes a row look editable. For read-only numbers, place the number above its name, as in Profile, or show it in white using `--text-bright`.
3. **Step the corners.** Never use `border-radius`. Use 2px lines, drawn inside the component.
4. **Line things up.** Start names beneath the page title, align controls to the same right edge, and let the cursor hang in the left margin.
5. **Explain in one place.** Use the dialogue box for row explanations. A grid, such as Items, may use a right-side panel for a large picture and actions. Open the panel when something is chosen, and let an X close it. Never leave it empty. Avoid descriptions beneath every row or text that appears and shifts the page.
6. **Make the whole row work.** Clicking anywhere on a row should activate its switch, advance its choice, or focus its field.
7. **Use few boxes.** Avoid frames inside frames. Align content or dim the page before adding another frame. When a page shows several distinct groups, such as stats, a team, and badges, give each a quiet `px-panel`; do not frame anything else.
8. **Fill only small things with blue.** Use filled highlights for tiles, the current section, and used keys. Full-width rows use the cursor alone.
9. **Keep gradients subtle.** Gradients may add depth between nearby shades, but must not fade out. Keep other components flat.
10. **Make read-only content look read-only.** Blue text indicates something the player can change or press. Show results, counts, and estimates in `--text-bright`. The gold cursor may still stop on them when the dialogue box explains them.
11. **Fit the page.** Avoid tiny overflow that causes scrolling by only a few pixels. Put long lists behind a button rather than squeezing rows, and hide the scrollbar.

## Colors

Use variables rather than hard-coded hex values. Add a color to `pixel-ui.css` only when none of the existing variables has the right meaning.

| Variable | Use |
| --- | --- |
| `--bg-dark`, `--bg-side`, `--bg-card`, `--bg-darker` | Page, sidebar, raised areas, and field interiors |
| `--text-bright`, `--text-main`, `--text-muted`, `--text-off` | Names, body text, captions, and disabled text |
| `--value` | Editable values, small headings, and links |
| `--accent-blue` | Active, selected, and primary-action states |
| `--selection`, `--selection-line` | Tile and current-section highlights |
| `--cursor` | Cursor and keyboard focus |
| `--badge` | Important costs |
| `--reward` | Positive rewards |
| `--danger` | Invalid input and refused actions |
| `--shiny`, `--shiny-glint` | Shiny Pokémon names, through `px-shiny` |
| `--hp`, `--hp-half` | Health states in text or `px-bar` |
| `--hp-bar`, `--hp-bar-half` | Health-bar colors; both themes share these values |
| `--status-brn` and the other 8 | A Pokémon's condition, in its box in the reviewer. The text on them is `--type-ink`, or `--type-paper` on the dark ones |
| `--line`, `--line-hover` | Field and button borders |
| `--type-fire` and the other 17 type variables | Pokémon types in `px-type` or Discovery Map links |

## Light mode

Players choose Dark, Light, or Match Anki under **Settings → General → Color theme**. Match Anki is the default, so every screen must support both themes. Build screens from the shared variables and `px-*` components.

- Define light values in the `:root[data-theme="light"]` block of `pixel-ui.css` whenever you add a shared color.
- For a one-off shade, use `var(--name, <dark value>)` and define `--name` in the light-theme block.
- For silhouettes, use `filter: brightness(0) invert(var(--silhouette, 1))`; this produces white on dark and black on light.
- Keep text contrast at 4.5:1 or higher in both themes. Light-theme accents and the gold cursor are darker to maintain contrast.
- Screens not yet using the pixel UI get light values from [`theme.css`](../src/Ankimon/ankimon_items_web/theme.css). The web shell sets `data-theme` for every page, so new pages need no theme script.

`tests/test_web_theme.py` checks both palettes. Use the **Light mode** switch on the example page to compare them.

![Every part of the pixel UI in light mode](screenshots/design-system-light.png)

## Components

| Class | Purpose | Notes |
| --- | --- | --- |
| `px-row` | Name and control row | Add `current` for the cursor and `dirty` for an unsaved edit |
| `px-name` | Clickable row name | Shows the cursor and pencil |
| `px-heading` | Small group heading | Use above groups of two to four rows |
| `px-section` | Heading above values | Use when a page shows more than it lets the player change; a final child aligns right |
| `px-bar` | Data bar beneath a section title | Add one `<i>` per part with `--part`, `--fill`, and `off` for hollow parts. Also show the numbers and set `aria-hidden` |
| `px-table` | Comparable records | Use one heading per column, `number` on numeric cells, and units in headings |
| `px-switch` | On/off control | Set `aria-checked` or `aria-pressed`, and show the state as text |
| `px-stepper` | Up to four named choices | Place a `select` between two `px-arrow` buttons |
| `px-arrow` | Stepper arrow | Add `previous` for a left-pointing arrow; never use arrows for on/off controls |
| `px-slider` | Range control | Set `--level` to the percentage |
| `px-field` | Text field or search box | Set `aria-invalid="true"` to show an error |
| `px-select` | Closed dropdown | A button styled as a `px-field`; set `aria-expanded`. A plain `select` receives the same styling |
| `px-menu` | List of choices | Place inside `px-box`, set `aria-selected`, and focus the hovered choice. Load `pixel-menu.js` for native `select` elements so the system menu is replaced |
| `px-button` | Button | Use `primary` for the main action and `danger` for an irreversible action. Use `jagged` for a lone button beside a page title |
| `px-link` | Link | Add `out` when it opens the browser. The arrow is drawn for you |
| `px-badge` | Cost, such as **Half XP** | Use no more than two words |
| `px-shiny` | Shiny Pokémon name | Use gold foil instead of a star or ✨; include “Shiny” in screen-reader-only text |
| `px-tag` | State, such as **In battle** | Add `on` to the most important state |
| `px-alert` | Waiting positive event, such as battles to collect | Give it a label; never use it for errors or costs |
| `px-type` | Pokémon type | Set `--type`; add `light` for Fighting, Poison, Ghost, Dragon, and Dark. Show the full type name |
| `px-meter` | Progress or stat | Set `--level` and show the number beside it. `framed` is for changing values; `hp` uses the health-bar style. Add `half` from 50% and `low` from 25% |
| `px-tile` | Item in a list or grid | Highlight on hover; mark the selected tile with `aria-current="true"` |
| `px-nav` | Sidebar section or menu place | Mark the open item with `aria-current="true"` |
| `px-places` | Menu panel in the large stepped frame | Holds `px-nav` items; do not add `px-box`. Move `current` with mouse and arrow keys |
| `px-tab` | Page tab, or one of a few filters over a list | Mark the open one with `aria-current="true"` |
| `px-progress` | Progress of a download or check | A `progress` element. Leave out `value` while the length is unknown, add `failed` if it stopped, and always say the same in words |
| `px-key` | Keycap | The corners of a `px-panel`; `used` means it has an action, `taken` cannot be changed and has no line |
| `px-box` | Large stepped frame | Use for dialogue boxes, pop-ups, open dropdowns, and the [battle menu](#battle-menu). Use at most one of each per screen |
| `px-panel` | Quiet panel behind a page group | Use for two or more distinct side-by-side groups. Give each a title or descriptive `aria-label`. Never nest panels or frame settings rows |
| `px-dialogue` | Dialogue-box layout | Icon, one sentence, and optional detail |
| `px-notch` | Stepped corners | Set `--step` to control step size |

Use existing item sprites from `user_files/sprites/items` for icons, choosing sprites whose visible subject is centered. Dark details may disappear against the background, as with the Amulet Coin's cord. Show the Pokémon when the subject is a Pokémon. Do not reuse the same image for different things. The interface must remain understandable when sprites are hidden.

## Battle menu

When the player must choose what happens next, place a second `px-box` beside the dialogue box and list the commands inside it, as Mobile & Web Reviews does. The dialogue box asks the question. Each command is a `px-name` inside an element with `current`, which displays the gold cursor. Keep commands in the same position while they remain visible.

## Keyboard and accessibility

- Arrow keys should work like a D-pad: sections on the left, tabs above, and settings below. Enter and Space activate the current row; Escape closes a pop-up.
- Do not show the cursor when a page first opens. Show it after the player points, clicks, or presses a key.
- Never rely on color alone. A switch must also say On or Off, and the off state must be hollow.
- Give the dialogue box `role="status"` and label every control.
- Respect `prefers-reduced-motion`.

## Wording

- Use sentence case and names of two to four words, such as “Heal on switch”.
- Describe what happens to the player in one sentence. Add a second line only when a necessary detail needs explaining.
- Name choices by their effect, such as “Owned now” and “Ever caught”, not “Mode 1”.
- Write relative times as “12 hours ago”. Avoid exact times unless the player needs them.
- Explain why an action is unavailable and what happens instead. For example: “4 grades cards Easy, so it can't be used. Flee or defeat stays on 5.”

## Qt windows

Prefer a web screen for new interfaces. Small native windows that open over a card should follow Anki's own appearance: use its window colors, buttons, and search field, without dark boxes or extra frames.

Start from [`pixel_qt.py`](../src/Ankimon/pyobj/pixel_qt.py):

| Part | Purpose |
| --- | --- |
| `PixelDialog` | Window with the pixel font and [Poké Ball icon](design.md#window-icon) |
| `pixel_label` | Displays a piece of text |
| `About` | Explains the current row; its height stays fixed |
| `PixelBar` | Displays an HP bar |
| `draw_text`, `draw_cursor` | Draw text and the cursor in custom-painted lists |

These windows follow Anki's theme, not **Color theme**.

## The reviewer

The reviewer HUD lives in a closed shadow root and cannot link the stylesheet. It and the Qt components get their colors from [`pixel_theme.py`](../src/Ankimon/pixel_theme.py), which reads them from `pixel-ui.css`. See [Reviewer controls](design.md#reviewer-controls) for the appearance.

## Before opening a pull request

- [ ] The page stylesheet contains layout only: no new colors or `border-radius`.
- [ ] The screen works with mouse-only and keyboard-only navigation.
- [ ] Both dark and light themes work.
- [ ] The screen works at 1180 × 720, 840 × 590, and 420 × 640, including with sprites hidden.
- [ ] New shared components are added to `pixel-ui.css`, this guide, and the example page; `tests/test_design_system.py` checks them.
- [ ] The pull request includes a screenshot.
