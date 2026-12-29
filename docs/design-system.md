# Ankimon pixel UI

Ankimon's own windows look like a menu in a Pokémon game: dark or light, with
stepped pixel corners, one gold cursor and a dialogue box that explains things.
This guide covers web screens, pop-ups, mock-ups and demo pages.

**Anything over a card looks like Anki instead.** The HUD, the battle messages, the
buttons under a card and the small windows that open from them borrow only the font,
the bars and the cursor. See [Over a card](#over-a-card).

![Every part of the pixel UI](screenshots/design-system.png)

- **Styles:** [`src/Ankimon/web/pixel-ui.css`](../src/Ankimon/web/pixel-ui.css)
  ships with the add-on and holds the shared colors and parts.
- **Examples:** open [`docs/design-system/index.html`](design-system/index.html)
  in a browser to try every part and copy its markup.
- **In use:** every screen in the web shell, and the Item Wishlist pop-up in
  `src/Ankimon/dialog_boxes/item_wishlist/`. Look at the one that is closest to yours:

| You need | Look at |
| --- | --- |
| Rows of settings, tabs, a dialogue box | Settings |
| A grid of things with a side panel | Items, Ankidex, Pokémon PC |
| Results and tables | Mobile & Web Reviews, Battle History |
| Several different blocks on one page | Profile |
| Two things to compare, a prompt, a step that can't be skipped | Update Manager, Backup Manager, AnkiSync |
| A page of large tiles | Team |

The update windows (new version, new commits, release notes) use the same parts
outside the shell, in `src/Ankimon/dialog_boxes/update_and_version/`.

| You need | Look at |
| --- | --- |
| Rows of settings, tabs, a dialogue box | Settings |
| A grid of things with a side panel | Items, Ankidex, Pokémon PC |
| Results and tables | Mobile & Web Reviews, Battle History |
| Several different blocks on one page | Profile |
| Two things to compare, a prompt, a step that can't be skipped | Update Manager, Backup Manager |
| A page of large tiles | Team |

[Ankimon UI design](design.md) has the details of each screen. The Help Guide, the
encounter simulator, the achievements page and most Qt windows still have an older
look. Move one when you next change how it looks, then add it to `SCREENS` in
`tests/test_design_system.py`.

## Start a screen

```html
<link rel="stylesheet" href="shop.css">         <!-- frame of the web shell -->
<link rel="stylesheet" href="theme.css">        <!-- its light mode -->
<link rel="stylesheet" href="../web/pixel-ui.css">
<link rel="stylesheet" href="pixel-shell.css">  <!-- sidebar, title, dialogue box -->
<link rel="stylesheet" href="my-screen.css">    <!-- layout only -->
<link rel="stylesheet" href="nav-switcher.css"> <!-- title menu -->
<body class="pixel-ui">
```

A page outside the web shell needs only `pixel-ui.css` and its own stylesheet. For a
mock-up outside the repo, paste `pixel-ui.css` into the page so that it looks the same.
To use one part on an older page, put `class="pixel-ui"` on the part's container
instead of `<body>`.

[`pixel-shell.css`](../src/Ankimon/ankimon_items_web/pixel-shell.css) lays out what the
screens share. It needs the two older files above it:

| Class | What it holds |
| --- | --- |
| `sidebar`, `sidebar-nav`, `sidebar-actions` | The sidebar, its sections, and the buttons under them |
| `top-bar`, `page-title`, `page-select` | The title row. The select replaces the sidebar in a narrow window |
| `search-container` | Search box with a magnifier and the `/` key |
| `page-tabs`, `content-scroll`, `page-content` | Tabs, and the list that scrolls under them |
| `page-help` | The dialogue box under the list |
| `page-panel` | The panel on the right. It moves under the list in a narrow window |
| `slide` | An arrow to the tiles that the panel covers, on the line of the sidebar (`previous`) or the panel |
| `shop-toast` | A short message at the top, green or red |

The Ankidex, Profile, Team, Backup Manager and Update Manager have copies of these
sizes. Change them together. When sprites are hidden, `<body>` has the class
`ankimon-sprites-hidden`, and the page closes the gaps itself.

## Space

Spacing is what goes wrong most often. Start from these numbers and look at the result
at all three window sizes.

| Where | How much |
| --- | --- |
| Text to the edge of a panel | 22px at the sides, 10 to 16px above and below. 16px at the sides in a narrow window |
| Text to the edge of a pop-up | 28px, with the 12px frame |
| Text to the edge of a highlight | 6px or more, with the longest name |
| Heading to its own content | 8px |
| One group to the next | 22px or more |
| Tabs to the first line of text | About 24px |
| Things that belong together, such as two pictures and an arrow | About 28px |
| Panels side by side | 10 to 12px |
| Buttons side by side | 10px |
| Icon to its text | 7 to 11px |
| Sprite to anything else | 4px or more |
| Rows in a list | 46 to 60px high |
| Rows in the sidebar | 38 to 43px high, 14px at the sides |
| Children in a sidebar | 16px further in than their parent, and 30px before the next parent |

- **Take something off a page before you shrink it.** When it feels squashed, move a
  long list behind a button. Nothing should scroll for a few pixels.
- **Fit a pop-up to its content.** A fixed width pushes things that belong together
  to the edges.
- **Line things up.** Names start under the page title and controls end at the same
  right edge. What is under a row or grid uses the same columns. In one block,
  everything shares one center line.
- **Center what the eye sees,** not the box around it. A sprite has empty space on its
  sides, and a unit such as "HP" pulls a number off center. Two sides that face each
  other are mirrored, words included.
- **Keep the shared frame still.** The sidebar has one width on every screen, so the
  title and its arrow don't move when the player switches.
- **Opening a panel moves no tile.** It covers the last columns. The list glides just far
  enough for a tile that is covered, and an arrow stands on each side that has some.
- **Keep a minor thing small.** Thick padding makes it look like the main feature.
- **Keep sprites clear** of frames, names and other sprites. Make the box taller, or
  shrink the sprite in a list.
- Leave rows without boxes, stripes or dividing lines. Hide the scroll bar. A cut-off
  row shows that there is more.

## Type

The font is Outfit, and Alegreya for a quoted passage (`px-book`). Both ship with the
add-on. Nothing is smaller than 0.75rem, except the type on a small tile and the words on
a keycap. As an easter egg, the line under a long list of changes in Updates has the
Game Boy's letters.

| What | Size and weight |
| --- | --- |
| Page title | 1.7rem, 700. 1.3rem where a panel would push it onto a second line |
| Page title on a line with the title of an open panel, as in the Pokémon PC | 1.15rem, 650, both the same |
| Pop-up title | 1.2rem, 700 |
| Title of a block of values (`px-section`, or a panel's title) | 1.1rem, 700, white |
| Heading over tiles | 1.12rem, 600, blue. The Ankidex's generations are 1.25rem, 650, white |
| Heading over a few rows of settings (`px-heading`) | 0.85rem, 600, blue |
| Dialogue box | 1.06rem, 450. Its second line 0.94rem, 400 |
| Name in a row | 1rem, 500 |
| Name on a tile, tab, table, sidebar row | 0.94rem, 500 |
| Large figure in a scoreboard | 1.25rem, 650 |
| Button | 0.88rem, 550 |
| Caption or count | 0.85rem, muted |

- **A title stands out from everything under it.** It is larger and bolder, or has a
  color that nothing under it has. A small blue heading over blue values fails.
- **In a sidebar, a parent is larger and bolder than its children** and further left.
  While a child is open, an arrow on the parent leads back.
- **One headline for each line.** The number beside a name is smaller and lighter.
- **A count beside a title** has a muted color and is never part of a tab.

## Corners and lines

A corner is cut in steps, and its line follows them without a gap. Never use
`border-radius`.

| Corner | Used for |
| --- | --- |
| One 2px step | Switches, bars, types, the `/` key |
| One 3px step | Tags and badges |
| One 4px step | Buttons, fields, dropdowns, tiles, the open section |
| Two 4px steps | Panels, keycaps, the dialogue box, pop-ups and menus |

- Lines are 2px and inside the part, and 3px on the large frame. To draw one on a part
  of your own, use `background: var(--box)`. It puts `--plate` over `--line` with the
  steps of `--step`. A `box-shadow` leaves a gap in every corner, except on a 2px step,
  where the pixels touch.
- **Use few boxes.** A frame inside a frame makes both matter less. Put a quiet
  `px-panel` behind each block only when a page shows several different things.
- **Don't divide things with a line.** Leave out dividers, dotted lines and the line
  under a pop-up's title. Use space or a change of background. A line under a title
  must show its data, such as the grades, so no two look the same.
- **An arrow of a dropdown is a solid pixel triangle,** larger in a larger box. Signs
  and logos are drawn in pixels too, those of other companies included.
- Gradients are subtle and never fade out.

## Cursor and highlights

- **Gold means "you are here",** for the mouse and the keyboard alike. Never use it for
  a price, a tick or anything else that can be selected. Only the name of a shiny
  Pokémon is gold too.
- **Purple means "from a maintainer".** Only the name of a Pokémon from a gift code is
  purple, and its card in the Pokémon PC.
- **A row gets the gold arrow, a tile gets a blue fill.** Never both. A tile has a gold
  frame only while the keyboard is on it. After a click, a browser shows that frame at any
  key, even Shift. The Pokémon PC has `data-mouse` on its root until the player presses an
  arrow key or Tab, so the frame waits for them. Its cards keep their own fill in the frame.
- **A chosen tile has a brighter blue fill** and no tick.
- **Blue text can be changed or pressed.** Prices, stats, counts and estimates are
  white. The cursor may still stop on them when the dialogue box explains them.
- **A highlight goes off the moment the mouse leaves.** The cursor in a list stays on
  its last row.
- **In a stepper only the arrows light up,** never the word between them.
- **What can't be used gets quieter.** A key loses its frame, and a button's frame and
  words fade. Don't add a word that says so.
- **A choice that isn't open still looks like something to click,** not like gray text.
- **Show a setting as a control,** above what it changes. Don't describe it in a
  sentence. A click anywhere on a row works its control.

## What to show

- **Say each thing once.** Leave out what the screen already shows: that a battle is
  on, a mark for a Pokémon that is in full color, a tab that repeats the picture.
- **Hide what the player hasn't discovered,** the same way everywhere: a `px-silhouette`,
  and a `px-unknown` for a name until they have met the Pokémon.
- **Give each fact its own place,** with a small label and a larger value. Don't join
  facts with a dot. A price stands on its button.
- **Use a table for records** that the player compares, with one heading for each
  column. A scoreboard has the number over its name.
- **Explain in one place.** Rows use the dialogue box. A grid can use a panel on the
  right that opens when something is chosen and is never empty. A page of large tiles
  can use [tips](#tips). Don't put descriptions under rows, and don't add text that
  appears and moves the page.
- **Do the same job the same way.** Before you draw a part, look at how the other
  screens do it.
- **A redesign keeps every control** that the old screen had.

## Opening and closing

- **News that can wait never opens a window.** `px-alert` marks the way to it. The
  exception is [Update Anki](design.md#update-anki).
- **A step that has to come next covers the page,** such as the restart after a
  restored backup.
- **One pop-up at a time,** and never over something the player is watching. Put the
  result where the progress was.
- **Escape or a click outside closes a pop-up,** unless it is a step that has to come
  next.
- **Menus open on a click,** never because the mouse came near.
- **Going somewhere and back changes nothing.** The same category, tab and animation
  are still there.
- **Never flash a stand-in** before the real picture. Leave the place empty.

### Pop-ups

A `px-box` over the dimmed page, with its title at the top and no line under it.

- One that offers things to choose from has a framed button at the top right: **Close**,
  or **Cancel** if leaving throws a choice away. A window with a title bar, such as
  AnkiSync, has the system's own X instead.
- One that asks a question has its buttons at the bottom right. **Cancel** comes first
  and the main action last.
- A side panel closes with the pixel X, and with Escape.

### Tips

A page without a dialogue box can explain a control with a tip. The page draws it in a
`px-box`, because the system would draw a `title` its own way. Its text is 22px from
the sides, and the box is as wide as its longest line. It opens after one second and
never takes the mouse. Only Team and the Pokémon PC
have them.

### Battle menu

When a screen asks the player to choose what happens next, put a second `px-box`
beside the dialogue box, 10px away, and list the commands in it, as Mobile & Web
Reviews does. The dialogue box asks the question. Each command is a `px-name` in an
element that gets `current`, so it takes the gold cursor. Keep a command in the same
place while it is on screen.

## Colors

Use the variables, never the hex values. Add a color to `pixel-ui.css` only if
none of these has the right meaning.

| Variable | Use it for |
| --- | --- |
| `--bg-dark`, `--bg-side`, `--bg-card`, `--bg-darker` | Page, sidebar, raised parts, inside of fields |
| `--text-bright`, `--text-main`, `--text-muted`, `--text-off` | Names, body text, captions, anything switched off |
| `--text-done` | A requirement that is met. One that is missing is `--text-bright` and bold, so that the two can't be mixed up |
| `--value` | Values the player can change, headings over a group, and links. Never a price, stat or count |
| `--accent-blue` | On, selected, and the one main button |
| `--selection`, `--selection-line` | Highlight of a tile or the current section |
| `--cursor` | The cursor and keyboard focus |
| `--badge` | A cost the player should know first |
| `--reward` | Something good is waiting |
| `--danger` | Invalid input or a refused action |
| `--shiny`, `--shiny-glint` | The name of a shiny Pokémon, only through `px-shiny` |
| `--gift`, `--gift-glint`, `--gift-gold`, `--gift-rim`, `--gift-glow` | The name of a Pokémon from a maintainer, only through `px-gift`. The gold is half of the name of a shiny one, and `--gift-rim` its edge. Its card in the Pokémon PC has its own shades, such as `--gift-top` |
| `--favorite` | A favorite Pokémon: its bookmark, and its card in the Pokémon PC |
| `--hp`, `--hp-half` | Good, then so-so, in text or a `px-bar`, such as the Easy and Hard shares |
| `--hp-bar`, `--hp-bar-half` | Health bar, then from half. From a quarter it uses `--danger`. Both themes share them, as in the reviewer |
| `--status-brn` and the other 8 | A Pokémon's condition, in its box in the reviewer. The text on them is `--type-ink`, or `--type-paper` on the dark ones |
| `--line`, `--line-hover` | Frames of fields, buttons and panels. `--line-hover` is also the large frame |
| `--tile-on` | A tile that the player has chosen, through `chosen` |
| `--type-fire` and the other 17 | The Pokémon type, in a `px-type`, on a Discovery Map link or in the scene in Matchups. A `px-type` has its own shade of some of them. In the reviewer, a type is a word in a shade that can be read on Anki's cards, which `pixel_theme.py` mixes from those |

### Light mode

Players pick Dark, Light or Match Anki under **Settings → General → Color
theme**. Match Anki is the default, so expect both. Both palettes have the same variables, so a screen
built from the variables and `px-*` parts works in both.

- The light values are in the `:root[data-theme="light"]` block of
  `pixel-ui.css`. When you add a color variable, add its light value there.
- A part that needs a one-off shade writes `var(--name, <dark value>)` and gives
  `--name` its light value in the same block.
- A `px-silhouette` is white on dark and black on light.
- Keep text at 4.5:1 or better in both themes. Accents and the gold cursor are
  deeper in light mode for this reason.
- [`theme.css`](../src/Ankimon/ankimon_items_web/theme.css) only has light values for
  older names in `shop.css`, such as `--border-main`. Don't add to it.
- The web shell sets `data-theme` for every page, so a new page needs no script.

`tests/test_web_theme.py` checks both palettes. Use the **Light mode** switch on
the example page to compare them.

![Every part of the pixel UI in light mode](screenshots/design-system-light.png)

## Parts

| Class | What it is | Notes |
| --- | --- | --- |
| `px-row` | Name on the left, control on the right | Add `current` for the cursor and `dirty` for an unsaved edit |
| `px-name` | The row's name, as a button | Shows the cursor and the pencil |
| `px-heading` | Small blue heading over a group | One to four rows in each group. Larger over tiles, see [Type](#type) |
| `px-section` | Title over a block of values | Use it when a page shows more than it lets the player change. A last child goes to the right edge |
| `px-bar` | Line under a section title, drawn from its data | One `<i>` for each part, with `--part` for its share, `--fill` for its color and `off` for hollow. Write the numbers on the page too, and set `aria-hidden` |
| `px-table` | Records to compare across columns | One heading for each column, `number` on number cells, and units in the heading |
| `px-switch` | On or off | Set `aria-checked` or `aria-pressed`. In a row, show the word On or Off too. On a tile the label takes its place |
| `px-stepper` | Up to four named choices | Put a `select` between two `px-arrow` buttons |
| `px-arrow` | An arrow in a stepper | Add `previous` to point left, and `solid` for a filled one. Never use arrows for on/off |
| `px-slider` | A range | Set `--level` to the percentage |
| `px-marks` | Numbers under a slider that asks how many, for a click | Put it right under a `px-slider` in a box, load [`pixel-slider.js`](../src/Ankimon/web/pixel-slider.js) and call `pixelSlider`. It draws up to ten numbers, with `filled` up to the chosen one and `current` on it, and makes the handle light. With more, show the number yourself |
| `px-field` | Text field or search box | `aria-invalid="true"` turns it red. The whole field gets the gold frame while it is in use |
| `px-select` | A closed dropdown | A button that is also a `px-field`. Set `aria-expanded`. A plain `select` gets the same look by itself |
| `px-menu` | Its list of choices | Put it in a `px-box`. Set `aria-selected`, and focus the choice under the mouse. For a `select`, load [`pixel-menu.js`](../src/Ankimon/web/pixel-menu.js) and it opens this menu for you, because the system would draw its own list. A list that is too long gets a scroll bar in pixels from it, too |
| `px-button` | Button | Add `primary` to the one main action and `danger` to one that can't be undone. If its tip says why it is off, use `aria-disabled` instead of `disabled`, so that the keyboard reaches it. It looks the same everywhere, also beside a page title |
| `px-link` | Link | Add `out` when it opens the browser. The arrow is drawn for you |
| `px-badge` | A cost such as **Half XP** | Two words at most |
| `px-shiny` | Name of a shiny Pokémon | Gold foil with a glint, wherever that name is. No star and no ✨. Add the word Shiny for screen readers, as in the example |
| `px-gift` | Name of a Pokémon from a maintainer, which the player got with a gift code | The foil of `px-shiny` in royal purple, with a glow that comes and goes. Use both classes for a shiny one. Purple and gold flow through its name then, and both always show, also without animations. For that its box must be as wide as the name, so give it `width: fit-content` where it is a block. Add the word Gift for screen readers, after Shiny |
| `px-book` | A quoted passage, such as a Pokédex entry | In Alegreya, slanted like a line from a book. Add `upright` to Japanese, Korean and Chinese |
| `sr-only` | Words for screen readers only | The words Shiny and Gift before a name in foil, or a status that is not on the page |
| `px-tag` | A state such as **In battle** | Add `on` for the one state that matters most |
| `px-alert` | Sparkle on something good that is waiting, such as battles to collect | Give it a label. It twinkles by itself. Never use it for an error or a cost |
| `px-type` | Pokémon type | Set `--type`. The word is white in dark mode and black in light mode, on a deeper or paler shade of the types where that would be hard to read. Write the whole word |
| `px-meter` | Progress or a stat | Set `--level` to the percentage. Put the number beside it. `framed` is larger, for a value that moves while the player watches. `hp` is health and looks as in the reviewer: no frame, and what is gone is faint. Add `half` from 50% and `low` from 25%. `reach` has a hollow part up to `--reach` for what the value can become, such as the chance to catch at 1 HP. Set `--fill` to color it |
| `px-chart` | The six stats of a Pokémon, in their places from the games | Load [`pixel-chart.js`](../src/Ankimon/web/pixel-chart.js) and call `pixelChart`. Draw it again when its place gets another size. The words keep theirs, so it needs 238px by 150px |
| `px-silhouette` | Picture of a Pokémon that the player hasn't caught | Add `seen` once the player has met it. Then its name shows, too |
| `px-chains` | Chains over the picture of a Pokémon that is locked | A `canvas` of 96 by 96 pixels, `aria-hidden`, in a place with `position: relative`. Load [`pixel-chains.js`](../src/Ankimon/web/pixel-chains.js), draw them with `pixelChains.hold(canvas)`, and shake them with `rattle`. Say in words what it waits for |
| `px-unknown` | Scrambled word in place of a name that the player hasn't earned | Load [`pixel-dex.js`](../src/Ankimon/web/pixel-dex.js) and add what `pixelUnknown(id)` makes. Screen readers hear "Unknown" |
| `px-path` | Link between two Pokémon, as a `path` with square corners in an `svg` | Dashed, until `met` makes it solid. Add `active` to the ones that belong to the open Pokémon. Set `--type` to the type of the Pokémon that it comes from, and put `type-colors` on the page unless the player turned that off |
| `px-spark` | Pixel comet along a `met` link | A second `path` over the first. Set `--width`, `--gap` and `--from`. Never on a link that is dashed |
| `px-tile` | Item in a small list or grid | Fills with blue under the mouse. Mark the one that is open with `aria-current="true"`, and what the player picked from several with `chosen` |
| `px-nav` | Section in a sidebar, or place in a menu | Mark the open one with `aria-current="true"` |
| `px-places` | Menu panel in the large stepped frame, over the dimmed page | Holds `px-nav` places. It has its own frame, so don't add `px-box`. Move `current` with the mouse and the arrow keys |
| `px-tab` | Tab over a page, or one of a few filters over a list | Same |
| `px-progress` | Progress of a download or check | A `progress` element. Leave out `value` while the length is unknown, add `failed` if it stopped, and always say the same in words |
| `px-key` | Keycap | The corners of a `px-panel`. `used` has an action. `taken` can't be changed and has no line |
| `px-box` | Large stepped frame | Dialogue boxes, pop-ups, open dropdowns and the [battle menu](#battle-menu). At most one of each per screen |
| `px-panel` | Quiet plate behind one block of a page, such as the team on Profile. Same corners as the large frame, with a thinner and darker line | For two or more different blocks side by side. Give each a title, or an `aria-label` if it explains itself. Never put one inside another or around rows of settings |
| `px-dialogue` | Layout of the dialogue box | Icon, one sentence, optional detail |
| `px-notch` | Stepped corners for a new part | Set `--step`, and `--plate` and `--line` for a [`--box`](#corners-and-lines) |

## Sprites

- **Use the item sprites** that players already have in `user_files/sprites/items`.
  When the subject is a Pokémon, show that Pokémon.
- **One sprite has one meaning.** Check that no other screen uses it. A place has the
  same one in the menu, in its title and in its dialogue box.
- **A player can tell what it is** at 21px. Dark parts disappear on the background, as
  the Amulet Coin's cord does, and the visible part should be centered.
- **Draw a Pokémon that the player owns as a shiny in its shiny colors.**
- **Without sprites** everything still makes sense. A mark that the picture made
  unnecessary comes back, and a scene gets something drawn in the sprites' place.
- Don't let the player drag a silhouette out of the page. It would show the Pokémon.

## Movement

- **Everything moves in whole pixel steps,** like a sprite, and stops under
  `prefers-reduced-motion`.
- **A loop beside text is slow and small,** about one step every 2 seconds, and rests
  in between.
- **Work in progress moves on the part that it is about** and stops with the work.
- **Nothing vanishes halfway or gets cut off.** What goes behind something comes out
  again.
- **A large animation has an idea of its own.** It uses the whole window, shows one
  thing at a time and leaves the text readable. It ends on a calm, still picture, never
  on black. When there are several, they take turns.

## Keyboard and access

- The arrow keys work like a D-pad: sections on the left, tabs above, settings
  below. Enter and Space work the current row, and Escape closes a pop-up.
- Don't place the cursor when a page opens. Place it when the player points,
  clicks or presses a key.
- A slider's handle follows the mouse. With few steps, a short pull is enough for the next
  one, as with `pixelSlider`. Whole steps would hold it until halfway there.
- Never rely on color alone. Off is hollow, and a chosen tile has `aria-pressed`.
- Give the dialogue box `role="status"`, and give every control a label.

## Words

- **One sentence.** If that isn't enough, add up to three short points. Say what
  happens to the player, not how it works.
- **A warning is one prompt with calm sentences** about what can happen and what to do.
  No "Warning:", colored bars or exclamation marks, and no second prompt that says the
  same.
- Names are one to four words in sentence case: "Heal on switch".
- Name choices by their effect: "Owned now" and "Ever caught", not "Mode 1". A section
  is named after what the player sees in it.
- Say why something can't be done and what happens instead: "4 grades cards
  Easy, so it can't be used. Flee or defeat stays on 5."
- Write names in normal case: Pokémon, Poké Ball. Take text about items and moves from
  the newest game.

| What | How |
| --- | --- |
| Money | 5,230¥ |
| Level | Lv 26 |
| Progress | 773/1025 caught. Leave out the second number if there is no real limit |
| Time | 12 hours ago. An exact time only where the player picks by it, such as a backup |

## Over a card

The card stays the easiest thing to read, and what is around it looks like part of Anki.

- Plain text on the card's own color, wide bright bars, and everything on one line.
  No dark boxes, frames or stepped outlines.
- Anki's own round buttons, on Anki's own row.
- Something quick opens beside its button, points at it, dims nothing and goes away
  after one use.

The HUD is in a closed shadow root and can't link the stylesheet. It and the Qt parts take
their colors from [`pixel_theme.py`](../src/Ankimon/pixel_theme.py), which reads them
from `pixel-ui.css`. See [Reviewer controls](design.md#reviewer-controls) for its look.

Prefer a web screen for a new interface that isn't over a card. Start a small native
window from [`pixel_qt.py`](../src/Ankimon/pyobj/pixel_qt.py):

| Part | What it is |
| --- | --- |
| `PixelDialog` | A window with the pixel UI's font and the [Poké Ball icon](design.md#window-icon) |
| `RoundButton`, `SearchField` | A button and a search field with Anki's round ends |
| `pixel_label` | One piece of text |
| `About` | What the current row is. Its height never changes |
| `draw_text`, `draw_cursor` | Text and the cursor, for a list that paints its own rows |

These windows follow Anki's theme and not **Color theme**. In a system dialog, leave the
order of the buttons to the system.

## Show it before it ships

- **A new look is shown as working options** on a local page, `http://127.0.0.1:<port>`:
  the real screen at full size on sample data, a slim list on the left and a letter for
  each option. Every option works before the link goes out.
- Put a change that players see while they review into Anki itself, with a card.
- Check it in Firefox as well as in Anki's own browser.
- After the choice, remove the other options.

## Before you open a pull request

- [ ] The page's own stylesheet has layout and drawings that only this page has. No new
      colors and no `border-radius`.
- [ ] It works with the mouse alone and with the keyboard alone.
- [ ] It works in dark and light mode.
- [ ] It works at 1180 × 720, 840 × 590 and 420 × 640, and with sprites hidden.
- [ ] Padding and alignment are checked with the longest name, not only with the sample.
- [ ] New shared parts are in `pixel-ui.css`, this guide and the example page.
      `tests/test_design_system.py` checks this.
- [ ] The pull request has pictures of before and after.
