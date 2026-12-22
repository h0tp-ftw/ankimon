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
- **Frame:** [`src/Ankimon/web/pixel-shell.css`](../src/Ankimon/web/pixel-shell.css)
  lays out the sidebar, title row, scrolling page and dialogue box of every
  screen in the web shell.
- **In use:** Settings, in `src/Ankimon/ankimon_items_web/settings.html`, and
  Mobile & Web Reviews with Battle History, in `src/Ankimon/ankimon_mobile_web/`.

Move another screen to this system when you next change how that screen looks.

## Start a screen

```html
<link rel="stylesheet" href="../web/pixel-ui.css">
<link rel="stylesheet" href="../web/pixel-shell.css">  <!-- web shell screens -->
<link rel="stylesheet" href="my-screen.css">  <!-- layout only -->
<body class="pixel-ui">
```

If the page also needs `shop.css`, load that first. For a mock-up outside the
repo, paste `pixel-ui.css` into the page so that it looks the same.

In the web shell, put `page-title` on the title and `page-help` on the dialogue
box. The frame then folds for small windows by itself.

## Rules

1. **Show, don't decorate.** Leave rows without boxes, stripes or dividing
   lines. Group them with space and a heading. Only a table shades its rows, so
   that the eye can follow them across. A line under a title must show its data,
   such as the grades or the team, so no two lines look the same.
2. **Use one cursor.** Gold means "you are here", for the mouse and the
   keyboard alike. Never use gold for anything else that can be selected.
3. **Step the corners.** Never use `border-radius`. Lines are 2px and drawn
   inside the part.
4. **Line things up.** Names start under the page title. Controls end at the
   same right edge. The cursor hangs in the left margin.
5. **Explain in the dialogue box.** Don't put descriptions under each row, and
   don't add text that appears and moves the page.
6. **Make the whole row work.** A click anywhere on it flips the switch, takes
   the next choice or goes to the field.
7. **Fill only small things with blue.** Tiles, the current section and used
   keys get a filled highlight. Full-width rows get the cursor alone.
8. **Make read-only look read-only.** Blue text is something the player can
   change or press. Write results, counts and estimates in `--text-bright`. The
   gold cursor still stops on them, because the dialogue box explains them.
9. **Fit the page.** Nothing should scroll for a few pixels. Move a long list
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
| `--danger` | Invalid input or a refused action |
| `--shiny`, `--shiny-glint` | The name of a shiny Pokémon, through `px-shiny` |
| `--hp`, `--hp-half` | Health bar, then below half. Under a fifth it uses `--danger` |
| `--line`, `--line-hover` | Frames of fields and buttons |

### Light mode

Players pick Dark, Light or Match Anki under **Settings → General → Color
theme**. Match Anki is the default, so expect both. Both palettes have the same variables, so a screen
built from the variables and `px-*` parts works in both.

- The light values are in the `:root[data-theme="light"]` block of
  `pixel-ui.css`. When you add a color variable, add its light value there.
- A part that needs a one-off shade writes `var(--name, <dark value>)` and gives
  `--name` its light value in the same block.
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
| `px-shiny` | Name of a shiny Pokémon | Gold foil in place of a ✨. Add the word Shiny in an `sr-only` span |
| `px-meter` | Progress, or health with `hp` | Set `--level` to the percentage and write the number beside it |
| `px-field` | Text field, long dropdown or search box | `aria-invalid="true"` turns it red |
| `px-button` | Button | Add `primary` to the one main action |
| `px-badge` | A cost such as **Half XP** | Two words at most |
| `px-tile` | Item in a small list or grid | Fills with blue under the mouse |
| `px-nav` | Section in a sidebar | Mark the open one with `aria-current="true"` |
| `px-tab` | Tab over a page | Same |
| `px-key` | Keycap | `used` has an action, `taken` can't be changed |
| `px-box` | Large stepped frame | Dialogue boxes, pop-ups and menus |
| `px-dialogue` | Layout of the dialogue box | Icon, one sentence, optional detail |
| `px-notch` | Stepped corners for a new part | Set `--step` for larger steps |

For icons, use the item sprites that players already have in
`user_files/sprites/items`. Pick one whose visible part is centered. Dark parts
disappear on the background, as the Amulet Coin's cord does. Everything must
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

Prefer a web screen for new interfaces. For a small native window, use the same
colors, square corners, 2px lines and gold focus. Set the
[Poké Ball icon](design.md#window-icon) as well.

```css
QDialog { background: #0d1117; color: #f1f5fb; }
QLineEdit, QComboBox, QPushButton {
    background: #080a0c; color: #f1f5fb;
    border: 2px solid #3b495c; border-radius: 0; padding: 7px 11px;
}
QLineEdit:focus, QComboBox:focus, QPushButton:focus { border-color: #ffce63; }
QPushButton:default { background: #58a6ff; color: #081422; border-color: #2f6fb5; }
```

## Before you open a pull request

- [ ] The page's own stylesheet has layout only, with no new colors or
      `border-radius`.
- [ ] It works with the mouse alone and with the keyboard alone.
- [ ] It works in dark and light mode.
- [ ] It works at 1180 × 720, 840 × 590 and 420 × 640, and with sprites hidden.
- [ ] New shared parts are in `pixel-ui.css`, this guide and the example page.
      `tests/test_design_system.py` checks this.
- [ ] The pull request has a screenshot.
