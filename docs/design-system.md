# Ankimon pixel UI

Every Ankimon interface should look like the Settings page: a game menu, dark
or light, with stepped pixel corners, one gold cursor and a dialogue box that explains
things. This guide covers web screens, pop-ups, Qt windows, mock-ups and demo
pages.

![Every part of the pixel UI](screenshots/design-system.png)

- **Styles:** [`src/Ankimon/web/pixel-ui.css`](../src/Ankimon/web/pixel-ui.css)
  ships with the add-on and is the only place for shared colors and parts.
- **Examples:** open [`docs/design-system/index.html`](design-system/index.html)
  in a browser to try every part and copy its markup.
- **In use:** Settings and Items, in `src/Ankimon/ankimon_items_web/`
  (`settings.html` and `shop.html`), Profile and Team, in
  `src/Ankimon/ankimon_profile_web/` (`profile.html` and `team.html`), the
  Ankidex, in `src/Ankimon/ankidex/ankidex.html`, Backup Manager and Update
  Manager, in `src/Ankimon/ankimon_manager_web/`, and Mobile & Web Reviews with
  Battle History, in `src/Ankimon/ankimon_mobile_web/`.

Move another screen to it when you next change how that screen looks. Then add
the screen to `SCREENS` in `tests/test_design_system.py`.

## Start a screen

```html
<link rel="stylesheet" href="../web/pixel-ui.css">
<link rel="stylesheet" href="my-screen.css">  <!-- layout only -->
<body class="pixel-ui">
```

If the page also needs `shop.css`, load that first. For a mock-up outside the
repo, paste `pixel-ui.css` into the page so that it looks the same.

A screen in the web shell can also link
[`pixel-shell.css`](../src/Ankimon/ankimon_items_web/pixel-shell.css) between the
two, as Settings, Items and Mobile & Web Reviews do. It lays out what they share:

| Class | What it holds |
| --- | --- |
| `sidebar-nav`, `sidebar-actions` | Sections in the sidebar, and the buttons under them |
| `page-title`, `page-select` | The open section. The select replaces the sidebar in a narrow window |
| `page-tabs`, `page-content` | Tabs, and the list that scrolls under them |
| `page-help` | The dialogue box under the list |
| `page-panel` | The panel on the right. It moves under the list in a narrow window |

An older screen can use one part without changing the rest of the page. Link
`pixel-ui.css` before the page's own stylesheet and put `class="pixel-ui"` on
the part's container instead of `<body>`. The [title menu](design.md#title-menu)
works this way.

## Rules

1. **Show, don't decorate.** Leave rows without boxes, stripes or dividing
   lines. Group them with space and a small heading. Only a table shades its
   rows, so that the eye can follow them across. A line under a title must show
   its data, such as the grades or the team, so no two lines look the same.
2. **Use one cursor.** Gold means "you are here", for the mouse and the
   keyboard alike. Never use gold for anything else that can be selected. Only the
   name of a shiny Pokémon is gold too.
   A row with the cursor and a blue value looks like a setting, so don't use one
   for a number that can't be changed. Put the number over its name, like the
   stats in Profile, or write it in white (rule 10).
3. **Step the corners.** Never use `border-radius`. Lines are 2px and drawn
   inside the part.
4. **Line things up.** Names start under the page title. Controls end at the
   same right edge. The cursor hangs in the left margin.
5. **Explain in one place.** Rows use the dialogue box. A grid of things, such as
   Items, can use a panel on the right with a large picture and the actions. Open
   the panel when something is chosen, and let an X close it. Never leave it empty.
   Don't put descriptions under each row, and don't add text that appears and
   moves the page.
6. **Make the whole row work.** A click anywhere on it flips the switch, takes
   the next choice or goes to the field.
7. **Use few boxes.** A frame inside a frame makes both matter less. Line things
   up or dim the page before you draw another box. When a page shows several
   different things at once, such as stats, a team and badges, give each a quiet
   `px-panel`, and nothing else a frame.
8. **Fill only small things with blue.** Tiles, the current section and used
   keys get a filled highlight. Full-width rows get the cursor alone.
9. **Keep gradients subtle.** They may give a menu some depth, from one shade to
   the next. They never fade out, and other parts stay flat.
10. **Make read-only look read-only.** Blue text is something the player can
    change or press. Write results, counts and estimates in `--text-bright`. The
    gold cursor may still stop on them when the dialogue box explains them.
11. **Fit the page.** Nothing should scroll for a few pixels. Move a long list
    behind a button before you squeeze the rows, and hide the scroll bar.

## Colors

Use the variables, never the hex values. Add a color to `pixel-ui.css` only if
none of these has the right meaning.

| Variable | Use it for |
| --- | --- |
| `--bg-dark`, `--bg-side`, `--bg-card`, `--bg-darker` | Page, sidebar, raised parts, inside of fields |
| `--text-bright`, `--text-main`, `--text-muted`, `--text-off` | Names, body text, captions, anything switched off |
| `--value` | Values the player can change, small headings and links |
| `--accent-blue` | On, selected, and the one main button |
| `--selection`, `--selection-line` | Highlight of a tile or the current section |
| `--cursor` | The cursor and keyboard focus |
| `--badge` | A cost the player should know first |
| `--reward` | Something good is waiting |
| `--danger` | Invalid input or a refused action |
| `--shiny`, `--shiny-glint` | The name of a shiny Pokémon, through `px-shiny` |
| `--hp`, `--hp-half` | Good, then so-so, in text or a `px-bar`, such as the Easy and Hard shares |
| `--hp-bar`, `--hp-bar-half` | Health bar, then from half. From a quarter it uses `--danger`. Both themes share them, as in the reviewer |
| `--status-brn` and the other 8 | A Pokémon's condition, in its box in the reviewer. The text on them is `--type-ink`, or `--type-paper` on the dark ones |
| `--line`, `--line-hover` | Frames of fields and buttons |
| `--type-fire` and the other 17 | The Pokémon type, in a `px-type` or on a Discovery Map link |

### Light mode

Players pick Dark, Light or Match Anki under **Settings → General → Color
theme**. Match Anki is the default, so expect both. Both palettes have the same variables, so a screen
built from the variables and `px-*` parts works in both.

- The light values are in the `:root[data-theme="light"]` block of
  `pixel-ui.css`. When you add a color variable, add its light value there.
- A part that needs a one-off shade writes `var(--name, <dark value>)` and gives
  `--name` its light value in the same block.
- For a silhouette, use `filter: brightness(0) invert(var(--silhouette, 1))`. It is
  white on dark and black on light.
- Keep text at 4.5:1 or better in both themes. Accents and the gold cursor are
  deeper in light mode for this reason.
- Screens that are not on the pixel UI yet get their light values from
  [`theme.css`](../src/Ankimon/ankimon_items_web/theme.css). The web shell sets
  `data-theme` for every page, so a new page needs no script.

`tests/test_web_theme.py` checks both palettes. Use the **Light mode** switch on
the example page to compare them.

![Every part of the pixel UI in light mode](screenshots/design-system-light.png)

## Parts

| Class | What it is | Notes |
| --- | --- | --- |
| `px-row` | Name on the left, control on the right | Add `current` for the cursor and `dirty` for an unsaved edit |
| `px-name` | The row's name, as a button | Shows the cursor and the pencil |
| `px-heading` | Small blue heading over a group | Two to four rows in each group |
| `px-section` | Title over a block of values | Use it when a page shows more than it lets the player change. A last child goes to the right edge |
| `px-bar` | Line under a section title, drawn from its data | One `<i>` for each part, with `--part` for its share, `--fill` for its color and `off` for hollow. Write the numbers on the page too, and set `aria-hidden` |
| `px-table` | Records to compare across columns | One heading for each column, `number` on number cells, and units in the heading |
| `px-switch` | On or off | Set `aria-checked` or `aria-pressed`. Show the word too |
| `px-stepper` | Up to four named choices | Put a `select` between two `px-arrow` buttons |
| `px-arrow` | An arrow in a stepper | Add `previous` to point left. Never use arrows for on/off |
| `px-slider` | A range | Set `--level` to the percentage |
| `px-field` | Text field or search box | `aria-invalid="true"` turns it red |
| `px-select` | A closed dropdown | A button that is also a `px-field`. Set `aria-expanded`. A plain `select` gets the same look by itself |
| `px-menu` | Its list of choices | Put it in a `px-box`. Set `aria-selected`, and focus the choice under the mouse. For a `select`, load [`pixel-menu.js`](../src/Ankimon/web/pixel-menu.js) and it opens this menu for you, because the system would draw its own list |
| `px-button` | Button | Add `primary` to the one main action and `danger` to one that can't be undone. `jagged` gives a lone button beside a page title the deeper steps of the large frame |
| `px-link` | Link | Add `out` when it opens the browser. The arrow is drawn for you |
| `px-badge` | A cost such as **Half XP** | Two words at most |
| `px-shiny` | Name of a shiny Pokémon | Gold foil in place of a star or ✨. Add the word Shiny in a span that only screen readers get, as in the example |
| `px-tag` | A state such as **In battle** | Add `on` for the one state that matters most |
| `px-alert` | Sparkle on something good that is waiting, such as battles to collect | Give it a label. It twinkles by itself. Never use it for an error or a cost |
| `px-type` | Pokémon type | Set `--type`. Add `light` to Fighting, Poison, Ghost, Dragon and Dark. Write the whole word |
| `px-meter` | Progress or a stat | Set `--level` to the percentage. Put the number beside it. `framed` is larger, for a value that moves while the player watches. `hp` is health and looks as in the reviewer: no frame, and what is gone is faint. Add `half` from 50% and `low` from 25% |
| `px-tile` | Item in a small list or grid | Fills with blue under the mouse. Mark the selected one with `aria-current="true"` |
| `px-nav` | Section in a sidebar, or place in a menu | Mark the open one with `aria-current="true"` |
| `px-places` | Menu panel in the large stepped frame, over the dimmed page | Holds `px-nav` places. It has its own frame, so don't add `px-box`. Move `current` with the mouse and the arrow keys |
| `px-tab` | Tab over a page, or one of a few filters over a list | Same |
| `px-progress` | Progress of a download or check | A `progress` element. Leave out `value` while the length is unknown, add `failed` if it stopped, and always say the same in words |
| `px-key` | Keycap | The corners of a `px-panel`. `used` has an action. `taken` can't be changed and has no line |
| `px-box` | Large stepped frame | Dialogue boxes, pop-ups, open dropdowns and the [battle menu](#battle-menu). At most one of each per screen |
| `px-panel` | Quiet plate behind one block of a page, such as the team on Profile. Same corners as the large frame, with a thinner and darker line | For two or more different blocks side by side. Give each a title, or an `aria-label` if it explains itself. Never put one inside another or around rows of settings |
| `px-dialogue` | Layout of the dialogue box | Icon, one sentence, optional detail |
| `px-notch` | Stepped corners for a new part | Set `--step` for larger steps |

For icons, use the item sprites that players already have in
`user_files/sprites/items`. Pick one whose visible part is centered. Dark parts
disappear on the background, as the Amulet Coin's cord does. When the subject is a
Pokémon, show that Pokémon instead. Don't show the same picture twice for two
different things. Everything must
still make sense when the player hides sprites.

## Battle menu

When a screen asks the player to choose what happens next, put a second
`px-box` beside the dialogue box and list the commands in it, as Mobile & Web
Reviews does. The dialogue box asks the question. Each command is a `px-name` in
an element that gets `current`, so it takes the gold cursor. Keep a command in
the same place while it is on screen.

## Keyboard and access

- The arrow keys work like a D-pad: sections on the left, tabs above, settings
  below. Enter and Space work the current row, and Escape closes a pop-up.
- Don't place the cursor when a page opens. Place it when the player points,
  clicks or presses a key.
- Never rely on color alone. A switch also says On or Off, and off is hollow.
- Give the dialogue box `role="status"`, and give every control a label.
- Turn off movement under `prefers-reduced-motion`.

## Words

- Names are two to four words in sentence case: "Heal on switch".
- Descriptions say what happens to the player, in one sentence. Put a detail on
  a second line only if they need it.
- Name choices by their effect: "Owned now" and "Ever caught", not "Mode 1".
- Write times as "12 hours ago". Leave exact times out unless the player needs
  them.
- Say why something can't be done and what happens instead: "4 grades cards
  Easy, so it can't be used. Flee or defeat stays on 5."

## Qt windows

Prefer a web screen for new interfaces. A small native window that opens over a card
should look like Anki: its window color, buttons and search field, without dark boxes or
frames. Start from [`pixel_qt.py`](../src/Ankimon/pyobj/pixel_qt.py):

| Part | What it is |
| --- | --- |
| `PixelDialog` | A window with the pixel font and the [Poké Ball icon](design.md#window-icon) |
| `pixel_label` | One piece of text |
| `About` | What the current row is. Its height never changes |
| `PixelBar` | HP bar |
| `draw_text`, `draw_cursor` | Text and the cursor, for a list that paints its own rows |

These windows follow Anki's theme and not **Color theme**.

## The reviewer

The HUD is in a closed shadow root and can't link the stylesheet. It and the Qt parts take
their colors from [`pixel_theme.py`](../src/Ankimon/pixel_theme.py), which reads them
from `pixel-ui.css`. See [Reviewer controls](design.md#reviewer-controls) for its look.

## Before you open a pull request

- [ ] The page's own stylesheet has layout only, with no new colors or
      `border-radius`.
- [ ] It works with the mouse alone and with the keyboard alone.
- [ ] It works in dark and light mode.
- [ ] It works at 1180 × 720, 840 × 590 and 420 × 640, and with sprites hidden.
- [ ] New shared parts are in `pixel-ui.css`, this guide and the example page.
      `tests/test_design_system.py` checks this.
- [ ] The pull request has a screenshot.
