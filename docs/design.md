# Ankimon UI design

Start with the [pixel UI design system](design-system.md). Every new interface
uses it. This page covers the window title and icon, and the details of single
screens.

## Window title

The main window and the battle window are always titled **Ankimon**, because
they already show which screen is open. Other windows can say what they are for,
such as **Ankimon Update Available**.

## Window icon

Use the shared Poké Ball for Ankimon dialogs and top-level windows. Qt takes
the icon from [`resources.icon_path`](../src/Ankimon/resources.py), which points
to [`addon_files/pokeball.png`](../src/Ankimon/addon_files/pokeball.png).
Set it on the window itself so Windows can display it in the title bar.
Some platforms, including macOS, may omit the title-bar icon.

```python
from PyQt6.QtGui import QIcon
from ..resources import icon_path

# In a dialog under pyobj/, after super().__init__(parent)
self.setWindowIcon(QIcon(str(icon_path)))
```

The [item bag](../src/Ankimon/pyobj/item_window.py) and
[battle item picker](../src/Ankimon/pyobj/battle_items.py) use this pattern.
Keep Qt imports in the GUI layer. Game logic can request a dialog through
`services.ui` and let the [Qt presenter](../src/Ankimon/gui_presenter.py)
manage its lifetime and focus.

## Title menu

A click on the title in the top left of every web screen opens the menu of
places. Pointing at it does not, and neither do the arrow keys. It is one shared
control: `nav-switcher.js` holds the list and builds the menu, and
`nav-switcher.css` lays it out with pixel UI parts. The places sit two across
under the title, in the same stepped frame as the dialogue box, over the dimmed
page. Left and right visit every place, and up and down stay in the column. A
page holds the title and hands over its bridge with `wireNavSwitcher(nav)`:

```html
<div id="nav-switcher" class="nav-switcher pixel-ui" data-screen="items">
    <button id="nav-trigger" class="nav-trigger px-name" type="button" aria-haspopup="menu"
            aria-controls="nav-menu" aria-expanded="false">
        <img src="../user_files/sprites/items/max-potion.png" class="app-logo icon-item-sprite" alt="">
        <h1>Items</h1>
    </button>
</div>
```

Keep the title to one short word, such as **Updates** for the Update Manager or **PC**
for the Pokémon PC. The narrowest sidebar must fit it on one line with the sparkle and
the arrow.

To add a place, add it to `SCREENS` in `nav-switcher.js` and give `NavBridge` in
`shop_obj.py` the matching `open…` slot. Battle History has no entry. It counts
as part of Mobile & Web Reviews.

![The menu open on Settings](screenshots/menu-selector/open.png)

A page can ask before the player leaves by setting `window.navBeforeLeave`, as
Settings does for unsaved edits. `python -m harness.checks.probe_real_menu_selector`
checks the menu on every screen in a real browser.

## Settings

Settings is the reference for rows, tabs and the dialogue box. Its sections and titled
blocks live in `GROUPS` in `settings_schema.py`. `pixel-shell.css` holds the layout that
Settings, Items, Mobile & Web Reviews and Battle History share.

In **Shortcuts**, the number row holds the battle actions. An action without a key, or
on a key that isn't in the row, waits below it. **Flee** and **Items** turn into Defeat
and Catch at 0 HP. **Defeat** and **Catch** also have [keys of their
own](screenshots/settings/shortcuts.png) that work at any time.

The **Elements** page outlines each switch's element on `hud-preview.png`. If
the HUD changes, replace that picture and update `HUD_GROUPS` in `settings.js`.
`hud-preview-minimal.png` is the same with **Status style** on Minimal, and
`hud-preview-plain.png` with **Styling** off. The page
[fits the default window](screenshots/settings/elements.png) without scrolling.

In **Training → XP and rewards**, compare
[Classic XP Share](screenshots/settings/classic.png) with
[ORAS in a smaller window](screenshots/settings/oras.png). The same menu works
[without sprites](screenshots/settings/no-sprites.png).

## Profile

[Profile](screenshots/profile/profile.png) keeps the trainer's sprite, name and
level together and always in sight. Stats, team, recent catches and all badges
share one page, each on its own panel like the parts of a trainer card. It fits
the default window without scrolling. When something doesn't fit, tabs appear:
[Overview and Badges](screenshots/profile/medium.png) first, then [one section at
a time](screenshots/profile/narrow.png) up to 760 px wide. `arrange()` measures
the page to decide, so long names and new badges need no new breakpoints. See also
[light mode](screenshots/profile/light.png), the [sprite
chooser](screenshots/profile/sprite-chooser.png) and the page [without
sprites](screenshots/profile/no-sprites.png).

- `profile.html` holds the structure. `profile.js` fills in the elements marked
  `data-part`, `data-stat` and `data-mon`, and only through DOM properties,
  because names can come from an imported save.
- Mark anything the arrow keys should reach with `data-stop`, and give it its
  dialogue text with `describe()`.
- A live update rebuilds a list only if it changed, so that it never takes the
  cursor away or interrupts a rename.
- **Export card** copies [a picture of the trainer card](screenshots/profile/card.png)
  to the clipboard, saves it in the Ankimon folder in Pictures, and awards a badge
  the first time. `trainer-card.js` draws it on a canvas, so it doesn't depend on
  the window. It shows sprites even if the player hides them in Ankimon, because it
  is made to be shared. `card_export.py` hands the page its pictures as data URLs, because a
  canvas that has used a local file can't be read back.
- **Use a Gift Code** in the menu opens a pop-up here (`gift.js` and `gift_bridge.py`).
  It has a box for each of the 12 characters, and typing goes from one to the next. A code
  or the whole Discord message, pasted in any of them, fills them all. A copied code is
  there from the start.
  What comes out has a `gift_id` and the name of the giver, `gift_from`, in its record for
  good (`_carry_locks_and_gift` in `database_manager.py`). Its name is in `px-gift` purple
  wherever that of a shiny one is gold. It can be traded unless the giver said no, which is
  in the row of `pokemon_history` that says that the gift was opened. Only `why_not_traded`
  in `gift_codes.py` decides it. A trade code has no place for the mark, so the other player
  gets a Pokémon like any other.
  The giver can also lock a gift until the player has a certain trainer level. The lock
  doesn't stop a trade, but until then the Pokémon can't be used: it can't be active, in the
  team, in a phone battle or the holder of XP Share. The pop-up says so. The level is in the
  record for good (`unlock_level`) and in the code of a trade, so the next owner needs it,
  too, and both need an Ankimon that knows locks. The trade window tells both players which
  level it needs. Ask `why_locked` in `gift_lock.py` each time, and never save the answer.
  The pop-up closes with the window like the sprite chooser, but not while the server
  answers. If the player may choose the Pokémon and hasn't yet, the answer brings a **Choose
  your Pokémon** button for the page in the browser.
- A show plays over the whole window when a gift opens (`gift_shows`). The first gift always
  has [the giant](screenshots/profile/gift-giant.png), then come [the
  courier](screenshots/profile/gift-moose.png), [the paper](screenshots/profile/gift-unwrap.png),
  [the claw machine](screenshots/profile/gift-claw.png) and [the
  fireworks](screenshots/profile/gift-fireworks.png), and then it starts over (`SHOWS` in
  `gift_bridge.py`).
  - `engine.js` runs a show, and says at its top how one is made. Each is one file that draws
    pixels on canvases, and only the script of the next one is loaded.
  - A click or any key skips to the end, and the buttons work as soon as the gift stands there.
    The end lives on slowly for as long as the pop-up is open, and it winds down: a party
    that just stops looked like a mistake.
  - With reduced motion only the last picture shows. A show that fails never keeps the gift.
  - `python -m harness.checks.probe_real_gift_shows` plays all of them in a real browser.
- Badge names live in `addon_files/badges.json`. Keep them short, because a badge
  has little room on the page. Leave out the final "!", which the badge pop-up adds.
- The badges in `SECRET_BADGES` are surprises. The Profile leaves them out until the
  player earns them, and neither its count nor the one on the trainer card includes them.
  Pointing at one says so.
- Badges 1 to 67 are Gym Badges from the downloaded sprites. From 68 on they are
  Ankimon's own, for things that no Gym Badge fits: a Pokémon's sprite in a round
  metal frame. Draw them as pixel art on 72×72 cells, save them at 144×144 px in
  `addon_sprites/badges`, and list them in `OWN_BADGES`. They show at 36 px, so check
  them at that size on both themes.

`python -m harness.checks.probe_real_profile` checks renaming, the sprite chooser,
exporting, live updates and the arrow keys in a real browser.

## Items

![Today's shop with an item selected](screenshots/items/shop.png)

Today's shop and the bag head the sidebar. Both use the same categories, search
and tiles.

- The panel on the right opens when the player picks an item and shows what it does and
  its actions. The X or Escape closes it, as in the Ankidex. The main action comes first:
  **Buy** in the shop, and the item's use in the bag. In a narrow window the panel opens
  under the list.
- Opening the panel moves no item, as in the Pokémon PC. It covers the last column, and the
  list glides over by one column for an item in that one. An arrow stands on the side that
  has more. `items.css` sets how many columns fit. Just above the narrow layout the title,
  the search field and the pictures are smaller, so that three do.
- The lists scroll without a bar.
- The shop has Poké Balls and a cure for each lasting condition every day, with a daily
  limit (`DAILY_LIMITS` in `ankimon_shop.py`). They come first, under **Every day**, and the
  random stock is under **Only today**. A tile says how many are left, or **Sold out**.
  A reroll doesn't refill them.
- Put a number on the button it belongs to: the price on **Buy**, how many you
  have on **Evolve a Pokémon**, and the holder on **Take back**. Don't list facts
  in fragments beside it.
- Show what an action leaves before the player takes it. When it can't be done,
  turn the button off and say what is missing: "You need 2,140¥ more." While a
  Poké Ball is picked, the panel compares the five best balls that the player owns:
  the bar is the chance now, and its outline the chance at 1 HP. All of it follows the
  battle while the window is open. In a short window the ball's picture is beside its name,
  to leave room for them. The first time only, a
  callout with an arrow points at an outline, and any click or key closes it.
- **Sell** pays half of the price, as in most Pokémon games (`item_selling.py`). One pop-up
  asks how many and shows what the player will have. Up to ten, each number has its mark to
  click. A pull of 22px is enough for the next number, because the handle would otherwise
  stay put until halfway there, which is far with two or three. For an item
  that the shop doesn't take, the button is off and says **Can't be sold**: one without a
  price, a TM and what is never used up. Sales don't count toward the 400¥ a day from reviews.
- Say what happened once, in the message at the top. No pop-up repeats it.
- The categories open under the list that you are in. The other list opens at the
  same category. While a category is open, the arrow on its list leads back to
  everything. A narrow window has one menu for all of it.
- Descriptions use the newest game's text. The oldest writes names in capitals,
  such as POKéMON. In English, a healing item says only what it restores here.
- An action never moves the selection to another item, and Enter on a tile only
  goes to the main action. Pressing it again after the last purchase you can
  afford doesn't use the item. Holding Enter acts once. When the last one of an item is
  sold or used, the arrow keys go on from its place in the list.
- Every Pokémon choice uses the same picker: who evolves, who holds the item and
  who gives it back.

See also the [bag](screenshots/items/bag.png), a [sale](screenshots/items/sell.png), the
[picker](screenshots/items/picker.png), the
[reroll](screenshots/items/reroll.png), [light mode](screenshots/items/light.png)
and a [narrow window without sprites](screenshots/items/narrow-no-sprites.png).
`python -m harness.checks.probe_real_items_screen` clicks through all of it in a
real browser and checks that each action happens once.

## Update Manager

Two panels side by side in every section: what the player has, and what they are
looking at. See the [player guide](update_manager.md) for what each part does.
`update_manager.css` holds layout only.

- The arrow between the panels becomes an equals sign when both are the same.
- The dialogue box asks one question about the pair and holds the only blue
  button. Progress and the result take its place, so there is one spot to watch.
  A pop-up tells the result only on another tab, so nothing covers the animation.
  It also explains the row under the cursor on its second line, but never over progress
  or a result: after an install it says that Anki has to restart, wherever the mouse is.
- Browsing a tab changes the right panel and nothing else. Only **Notify me about**
  changes the notification channel.
- The channel sprites go from safest to riskiest: a green, a yellow and a red gem.
- Sprites have no version numbers, so dates stand in for them.
- New sprites never open anything. They get a `px-alert` sparkle on the title, on the
  Update Manager in the menu and on **Sprites**, and a number in Ankimon's menu. A new
  version is marked the same way ([picture](screenshots/update-manager/waiting.png)).
  `update_notice.py` keeps what is waiting.
- Installing any version brings new sprites along, in the last tenth of the bar. A
  picture that the player replaced with their own stays.
- In a small window the panels stack and the arrow points down.
- Every update that starts inside Ankimon runs here. **Update Now** in the pop-ups that
  open by themselves goes straight to the install, without asking again. Their own plain
  window with a bar is only for a page that doesn't load, which the update may repair.
- When an install ends while the page is closed, Anki says that it has to restart.
- Windows that open by themselves, like the release notes, wait until the animation is
  over.

**Animations.** Installing plays an animation, and each section has several. A section
keeps the same one until Anki restarts, so it is still there after a look at another
section. From one start to the next they take turns: those that have never played come
first, the section's own before its guests, and then the one whose last turn is the
longest ago. `_ANIMATIONS` in `update_manager_web.py` names the sections that each one
may play in, and a turn counts in all of them. Code jokes stay in Developer, and Stable
shows only its own, like [the Darumaka that won't tip
over](screenshots/update-manager/tumbler.png). The save keeps count in the
`update_animations` table, which lists every animation, where it may play, how often it
has played and when. It stays on that computer. A turn counts once the player has seen an
install end well, so after a failure the same animation comes again.

A player's first install in a section shows its flagship, from `_OPENING_ANIMATIONS`. No
other section shows it before that, so it is still new:

| Section | Flagship |
| --- | --- |
| Stable | [The star that stays](screenshots/update-manager/star-bear.png), until all the others fly together into a Teddiursa, who comes down on the village |
| Experimental | [Lights out in the barn](screenshots/update-manager/barn-asleep.png) |
| Pre-release | [Electrode on a fuse](screenshots/update-manager/electrode.png) |
| Sprites | [New sprites in the wash](screenshots/update-manager/laundry.png) |
| Developer | [The bigger picture](screenshots/update-manager/bigger-picture.png), from this page out to a goldfish bowl |

An install can be over in a second, and a download often doesn't say how far it is. If the
opening is worth seeing, let it go on by itself and finish before the ending begins, like
the night sky in Stable.

The place stays at the end. After the big moment the light and the movement go down
together, and what is left is a calm, still picture behind the page, like [the barn
asleep](screenshots/update-manager/barn-asleep.png). It never drops to an empty page, no
timer runs any more, and in light mode it is a light picture. While it installs, one
thing at a time is what you look at, like [the merge conflict that the panels
settle](screenshots/update-manager/merge-conflict.png).

To add one, put `<section>-<name>.js` and `.css` in
`ankimon_manager_web/update_manager/animations/` and its name and sections in
`_ANIMATIONS`, with the one that it is made for first. The script sets
`window.updateAnimations['<name>']`, a function that gets the state of the page for
every change: the view, the phase, the percentage and what is on offer. When its view is
gone, it puts the page back and forgets what it was doing, as the player can come back
to it at any point of the install. In another section than its own, `view` still names
its own view, and `section` says where it really is. Nothing waits for an animation, it
takes no clicks, and it is still under `prefers-reduced-motion`. Only where it covers the
page it has to catch them, so that nobody presses what they can't see. A click then ends it.
`probe_real_update_manager` plays every one of them, and `probe_real_update_animations`
fails if one shows nothing: in a small window, without sprites, or before the download
has a percentage.

**Steps before a pre-release.** Three playful steps say what a pre-release is
(`pre_release_steps.js`). Each player meets each one once, in a random order:
before the first pre-release install, after four and after eight of them.

Compare [light mode](screenshots/update-manager/light.png) and
[a small window without sprites](screenshots/update-manager/small.png). The picker
is in [this picture](screenshots/update-manager/picker.png).

## Update Anki

![The window on Anki 25.09.5](screenshots/anki-update/old.png)

A window that opens by itself when Anki starts, and nowhere else. It asks players with an
Anki older than 26.11 to update. Those who did get a Pokémon, once in each save. It is the
one exception to [news that can wait](design-system.md#opening-and-closing), because
Ankimon can't do this update by itself.

- The rules are in `functions/anki_update.py` and need no Qt. The window and its page are
  in `dialog_boxes/anki_update/`.
- It opens at most once while Anki runs, never over a card, and one pop-up at a time.
  **Remind me later** means in a week, on this computer. The second time the button says
  **Don’t ask again**, and means it. After the download it says **Done**, which also waits
  a week but is no "later". The reward comes back at each start until it is opened.
- **Only an update is rewarded.** Whoever had 26.11 already, or is new and starts with it,
  gets nothing. At each start on an older Anki, Ankimon notes that in Anki's preferences
  of this computer, which an update keeps.
- A computer that certainly can't run 26.11 gets no window.
- **Claim nothing else about the new Anki.** No source calls it the fastest one, so the
  page recommends it. Anki 25.07 to 25.09 can't update to it from the Tools menu.
- Each trainer level adds 1% to the chance of a rare Pokémon, up to 50%. The others are
  common or baby Pokémon. It has the level of the active one, and as in the wild, that
  level decides which rare ones there are.
- The road is longer for an older version. The signs on it are versions in between, and
  the shapes in the grass are only Pokémon that can come out.
- The page runs on the oldest Anki that Ankimon supports, so it uses no newer CSS.

## Backup Manager

Each row shows when a backup was made, its lead Pokémon, trainer, cash and
collection. The save being played sits beside the list, so the player can compare
them. A row's name and detail come from `pair()` in `backup_manager.js`.

- Ankimon keeps the newest five automatic backups, however old they are. Developer
  mode also keeps any from the last 14 days. A backup made by hand stays until the
  player deletes it, and doesn't count towards the five.
- **Restore** shows the backup flowing into the current save, and stays open while
  Ankimon prepares it.
- **Delete** is red, shows only the backup it removes and can't be undone.
- A prepared restore installs when Anki next starts, and replaces anything played
  before that. So the restart screen covers the page. Its only ways out are
  **Close Anki** and **Cancel restore**.

## Team

Team works like the party screen in the games. A click on a Pokémon opens a menu
of commands on its tile, and an empty slot opens the picker.

- Everything in a tile sits on its middle line, and each label under the tiles is
  centered over its control. Tags say who is in battle, who is in the rotation
  and who gets XP Share. The name of a shiny Pokémon is gold.
- The title is where the screens with a sidebar have it, so it stays in place when
  you switch. The tiles run from the title picture to **Save Team**, and from
  1050px the names start under the tabs. `team.css` repeats the sidebar widths and
  title heights of `pixel-shell.css`, so change them together.
- Matchups is an arena in the color of the type you choose. A Pokémon stands one
  step higher for hitting that type hard and one for resisting it, and it sinks
  into the ground if it is weak to it. The small blocks under each type show the
  same heights. The names are in the ground and what each Pokémon does there is below
  it. While a gift is on the team, that ground has less of the color, so that a purple
  name can be read on it. With sprites hidden, the team stays in its Poké Balls.
- The types run from the team's best arena to its worst, or from A to Z. The button for
  that is beside **Discard** and **Save Team**, and in a narrow window at the end of the
  tabs' line.
- `openMenu` in `team.js` draws the commands and the lists of the dropdowns,
  because the system would draw its own list for a `<select>`.
- There is no dialogue box. `data-tip` gives a control a tip, which holds the
  rules of XP Share and the rotation. The page draws tips itself, because the
  system would draw a `title` its own way.
- Slots and the XP Share holder wait for **Save Team**. The XP Share mode, the
  rotation and the sprite style are saved at once.
- **Save Team** also sends the team that the page opened with. If another one is saved by
  now, such as after a Shedinja joined, nothing is stored and the page shows that team.

See the [party](screenshots/team/party.png), the
[commands](screenshots/team/commands.png), the
[matchups](screenshots/team/matchups.png), the
[picker](screenshots/team/picker.png), [light mode](screenshots/team/light.png)
and [small windows](screenshots/team/small.png).
`python -m harness.checks.probe_real_team_page` edits and saves a team in a real
browser.

## Pokémon PC

![A box with a Pokémon open](screenshots/pc/moves.png)

Every Pokémon that the player owns, in boxes as in the games. `pc_data.py` sorts,
filters and saves, and the page in `ankimon_pc_web/` only asks for what it shows.

- A box fills the window with whole columns and rows and never scrolls: 45 Pokémon in the
  usual window, more in a larger one. `pc.css` sets how many, and `pc.js` asks for them.
  The arrows around its number, Page Up, Page Down and the mouse wheel open the next box.
- A tile has the same size and shows the same with the details open or closed. They open
  with a click and cover the last three columns, so the other tiles stay where they are.
  For a tile that is covered, the box glides just far enough. In a narrow window they
  cover the whole box.
- Covered Pokémon must not look lost. An arrow stands on each side that has some, on the
  line of the sidebar or the details. A click on it or a swipe to the side shows them,
  and they stay in sight until the player chooses another Pokémon or box.
- The name of the Pokémon is the title of the details. It has the size of the box's title
  and is on the same line. Everything under it is smaller.
- A tile shows one number, the one that the boxes are sorted by. Without its sprite there
  is room for the level, too. It has a mark in a corner for an evolution that is ready or
  waits for a time of day. It is drawn, so it stays without sprites. It has an outline in
  the color of the tile, because a large sprite reaches it.
- A favorite is on a teal card. A small mark was easy to miss, and ground in the color of
  its type got lost between all the sprites. Teal stays apart from the blue of the open
  tile and from gold. Every 7 seconds a light crosses the cards, as on a foil card, and passes over the
  box from its upper left corner. All cards share one clock (`paintBox` in `pc.js`), so a
  new favorite joins in. Under the mouse and while it is open, a card stays as it is, or
  the click would hide what makes it special. A blue line says that it is open.
- The one Pokémon with the most friendship, the best friend, is on a pink card with small
  hearts. If it is a favorite as well, the light on the pink is teal. A card that was half
  pink and half teal split its name. Without animations the teal light stands still in the
  middle of the card. Words on the pink are white, or black in light mode, and a shiny name
  has a gold that can be read on it.
- A gift from a maintainer is on a purple card, also if it is a favorite or the best friend.
  Then a teal or a pink stripe crosses it instead of the soft light, and there are no hearts.
  If it is both, there are two stripes, the teal one 36px behind the pink. Without
  animations the stripes stand still in the middle, too. Words on the purple are white, or
  nearly black in light mode, and the foil of the name has a purple that can be read on it.
  Its tip says who gave it and shows the note, so that nobody has to guess what purple means.
- **Gifts** shows only those. A player who has none sees where they are given away, with a
  button for the Discord (`GIFT_DISCORD_URL` in `gift_codes.py`). It is gone with the first
  gift. The marks of **Favorites** and **Gifts** get the color of their cards when they are on.
- The color of every card gets deeper toward the bottom, in four steps of the sky's pixel
  pattern. One flat pink looked like a part of another program. The steps end where the words
  begin, so that these are not on the pixels. Without sprites the words are in the middle,
  and the steps end behind them. All cards are drawn the same way and differ in four colors:
  `--card` at the top, `--card-deep` at the bottom, `--card-line` and `--card-light`.
- The sprite is centered by what can be seen of it (`art` in `pc_bridge.py`), and in the
  details it stands on ground in the color of its first type, as on Team.
- The gold frame of a tile shows up with the first arrow key or Tab, or with Enter in the
  search of the item list. It goes away with a click, and when the player leaves the page.
  On a card only the line turns gold, so the gradient, the hearts and the light stay.
- While the details are open, they follow the arrow keys. A right click has the quick
  commands and works without them.
- A pop-up belongs to the Pokémon that it opened for, never to the one that is open by
  now. An evolution or a trade can open another one behind it.
- A click on a move opens every move that can take its place, from level-ups and TMs. One
  click teaches it. The PC only asks first if the Pokémon can't learn the old move again.
- A lock is a button beside its move: solid and blue when locked, hollow when not. It is
  only there while **Auto move replacement** is on, because it does nothing without it. A
  move that the player teaches here is locked from the start.
- After an automatic change, the line under the moves says what replaced what, with
  **Take back**. It is gone once the moves have changed again.
- The **Stats** tab has the same chart as the Ankidex. Its arrows change it to the IVs and
  the EVs. IVs of 31 and EVs of 252 are green, as they can't get better, and an arrow
  shows what the nature raises and lowers.
- While a Bottle Cap in the bag would make a stat better, the **Stats** tab has the cap in
  the corner of the Pokémon's picture. Beside the chart and its name it was too cramped, and
  the tabs leave no room beside **Evolution**. Only 38px are free beside the largest sprites,
  so the count is under the cap there. Without sprites it is in the corner of the chart.
- It opens the chart once more, large and with the Pokémon in the middle (`bottle-caps.js`).
  The first version was a table with seven rows, and too much to read for one small decision.
  The shape says how perfect each stat is. A number is only there for the stat under the
  cursor, as the shape and a number for how high a stat is would contradict each other.
- A click on a stat or its mark on the line, or on the gold cap for all six, asks first,
  because a cap is rare and can't be taken back. Then the cap flies there, the corner snaps
  to the edge and the number counts up. The pop-up stays open for the next one. Nothing
  crosses the Pokémon: bands of light looked like a broken picture.
- A trained stat is a green 31 on the IVs chart, and its tip has the IV it was caught with.
- The **Evolution** tab is a tree: the stages before this Pokémon, itself, and all that it
  can become (`evolution.js`). It has the tiles, the links, the silhouettes and the
  scrambled names of the Discovery Map. A link is dashed until that step can happen, and
  then solid with sparks. **Map links by type** in Settings colors these links, too.
- The tree fills its place. Tiles grow up to the size of their sprites, then the links get
  longer. In a low window, the earlier stages make room, and then the Pokémon itself, as its
  large picture is right above. Eevee has more evolutions than fit side by side, so it gets
  a list with the same links.
- Each thing that an evolution needs has its own line. What is done gets a tick and steps
  back, and what is missing is bright and bold, so that the two can't be mixed up. For a
  regional form, the line names the **Active region** setting: "in Hisui" sounded like a
  place to travel to.
- One wide **Evolve** button is with the other buttons, because a button in each row was too
  cramped. It is about the evolution that the player clicked, which has the blue fill of a
  picked tile, or about the only one that is possible. Below its name it says what will be
  used up. If it can't happen, the button is grey and says why. For a Stantler that only
  waits for its region, it is **Switch region** and opens the setting.
- If several are possible and none is picked, the button opens a pop-up with all of them.
  What can happen now comes first, there and in the tree.
- The clock at the foot of the sidebar is a disc, one part day and the other night, that
  turns behind the hills once a day (`sky.js`). What is under the arrow is now, and what
  comes next is on the left. It has the hours from Settings that decide evolutions. The
  time and the number of Pokémon stand on the ground under it. As two rows with a value at
  the other edge they looked like settings. In a very low window only the number is
  there.
- **Disable animations** is below the filters and a little apart from them, as **Clear
  filters** leaves it alone. The page has still sprites then, and the sky, the sparks, the
  light on the cards and the glint and glow of names stop, as with reduced motion. It is off
  at first, is saved with the settings (`gui.pc_disable_animations`) and changes no other
  window.
- The **About** tab ends with the entry from the Ankidex, set like a line from a book. For
  a gift it says who gave it, not when it was caught, with the gift's ID in small print
  under that. A click copies the ID, so that the giver can check it for a forgery.
- A gift that came with a note has a **Note** tab with it, in the font of the entry. It is
  only in the row of `pokemon_history` that says that the gift was opened
  (`get_gift_note`), so it needs nothing from the code that saves a Pokémon.
- What can't be done to the Pokémon in battle is turned off, and a tip says why. So is
  **Trade** for a gift that the giver wants the player to keep.
- **Trade** opens [a pop-up](screenshots/pc/trade.png) that goes through a trade one step at
  a time: swap codes, swap passwords, say yes (`trade.js`).
  - The title says what to do next. The two Pokémon face each other all the time, and each
    button stands under the Pokémon that it is about. Blue is what comes next.
  - The codes and passwords are never on the page, because nobody has to read them. The
    player copies and pastes. A whole message from a chat will do, and pasting works
    anywhere in the window. `functions/trading.py` finds the code in it.
  - The last title is the warning: **Trade Ember away for good?** An item that it holds
    stands under it, as the player keeps that. As one grey line over the buttons, both were
    easy to miss.
  - Under a Pokémon is what its new owner has to know: the trainer level of a locked gift,
    and how many stats Bottle Caps trained.
  - One line over the buttons always has its place, for the item, a problem or a note, so
    the window doesn't jump. Only a Pokémon that has grown since its code was copied can
    need a second one at the end.
  - A trade can wait for the partner. The codes stay in the save (`unfinished_trades`), and
    a Pokémon that has grown since still arrives at the partner as it was in the code. The
    button says **Trading** once the player has pasted the partner's code.
  - `trade_data.py` decides everything, and the page can't agree to a trade on its own: it
    has to send back what the question was about. A second click on the last button right
    after a new question is no answer to it.
- A show plays over the whole window at the end of a trade (`trade_shows`), and its last
  picture stays behind the words. There are 21, and they take turns: the first trade always
  ends with [the four seasons](screenshots/pc/trade-seasons.png), and none comes again before
  all of them were there (`ENDINGS` in `trade.js`, `finished_trades` in the save).
  - `engine.js` runs a show, and says at its top how one is made. Only the script of the
    show that plays is loaded.
  - It takes 7 seconds at most, and a click or any key skips to the end. Escape closes the
    pop-up. The trade is saved before the show begins, so one that fails never costs a
    Pokémon, and a message tells a player who didn't wait for the end.
  - One whose world or camera moves asks for 60 pictures a second (`rate`). With 24, that
    looked messy. Too much movement does, too, so the camera moves rarely and evenly.
  - With reduced motion or **Disable animations** there is no show, and the new Pokémon
    simply stands in the pop-up. If a show can't be loaded, it comes out of a Poké Ball there.
- A gift that waits for a trainer level is in the chains of the Ankidex (`px-chains`), on
  its tile and in the details. They shake under the mouse. It earns no XP, so in place of
  that a bar goes from Lv 1 to the level that it waits for, with the Ankidex's ball where
  the player is, and the Pokémon's own level is under it. The words always say "your trainer
  level" and where the player is, or it could be taken for the level of the Pokémon. **Make
  active** is off, and a click on it opens the tip that says why (`tipNow`). Pointing at it
  doesn't.

The rules for locks are in `functions/move_locks.py`. Anything that changes a Pokémon's
moves goes through `change_moves` there. See also the
[whole box](screenshots/pc/box.png), the [stats](screenshots/pc/stats.png), an
[evolution](screenshots/pc/evolution.png), an [entry](screenshots/pc/about.png), the
[move picker](screenshots/pc/move-picker.png), [light mode](screenshots/pc/light.png), a
[small](screenshots/pc/small.png) and a [narrow window](screenshots/pc/narrow.png), and the
PC [without sprites](screenshots/pc/no-sprites.png). `python -m harness.checks.probe_real_pc`
plays through it in a real browser.

## Mobile & Web Reviews

**Waiting** is the queue. **If you auto-resolve now** is an estimate, under the
two settings that change it. **Undo** for the last action is in the title row, and
a panel appears only when rewards are paused or a shared game is ready. The
[battle menu](design-system.md#battle-menu) holds the choices, and turns into
Catch, Defeat and Pause & Save during a replay.

- Show the review counts that Python sends. One battle can use several rounds of
  reviews, so the page can't work out how many are left.
- Catch and Defeat appear only when a Pokémon has fainted. If the reviews run out
  first, the battle isn't saved and its reviews stay in the queue. Auto-resolve
  after a sync leaves them there too, until the player finishes the replay.
- Auto-Resolve All keeps the reviews of a battle that they can't finish as well, and
  the results say how many. A wild Pokémon gets away only after 100 turns without a
  winner, and only the reviews of that battle are used.
- After a lost battle nothing is saved until Continue, so the dialogue box says that
  another attacker can still try.
- The line under a title is a `px-bar` of its data: the grades, catches out
  of all encounters, and one part for each team member.
- Hard and Easy are hidden when none wait and Anki's log has none in 30 days.
- In a replay each Pokémon has a `px-panel` with its HP as in the reviewer: the same
  bar, colors and numbers. The wild side is mirrored, so its name and its health are
  next to its sprite. The HP goes under the name beside a tier, in a narrow window or
  after a long name.
- Everything fits at 1180 × 720 without scrolling. Likely catches open in a
  pop-up from **View**, however long the list is.
- Auto-Battle and Always catch rare on this page are saved apart from the ones in
  Settings (`mobile.automatic_battle`, `mobile.auto_catch_rare`). They follow
  Settings until the player changes them here, and never change it.
- `menu.js` moves the cursor, fills the dialogue box and opens pop-ups on both
  pages. Give an element `data-help="Sentence.|Detail."` to have it explained. A
  sentence with a Pokémon's name goes in its `sentence` property instead, as a list of
  text and elements, so that the name of a shiny one is in foil there too.
- A rare wild Pokémon gets an entrance in a replay (`rare.js`). `entrance_for`
  decides who gets one. It plays once for each
  encounter. A click on the scene or Escape skips it, and reduced motion shows
  only the banner.
- Common rare tiers stop getting an entrance as the trainer levels up. The levels
  are in `ENTRANCES` in `rare_entrances.py`. After three entrances a hidden menu
  opens (`entrances.js`), where each kind can be turned off. Diancie, listed as
  `???`, has its own entrance and a secret badge.
- The burst blows the page around the scene apart, and it slowly repairs itself.
  Each entrance takes the next way (`wreck.js`): glass,
  shock wave and pixels for all, then the ways of its own kind, and around again.
  Legendary has four of its own, Shiny and Mythical five each. They share a small
  3D stage, and `wreck-3d.js` explains how to add one.
- Pause & Save is back when the battle starts, and Escape makes the page whole at
  once. The hidden menu turns the blast off, or adds more lines of light.
- Light and dark may pass any point at most three times a second, or an entrance
  could trigger a seizure. Keep this in mind when you change a speed in `rare.js`.
- Battle text is translated in `MOBILE_I18N` in `mobile.js`.

| State | Reference |
| --- | --- |
| Reviews waiting | [Dark](screenshots/mobile-reviews/pending.png) · [Light](screenshots/mobile-reviews/pending-light.png) · [Without sprites](screenshots/mobile-reviews/pending-no-sprites.png) · [840 × 590](screenshots/mobile-reviews/pending-840.png) · [420 × 640](screenshots/mobile-reviews/pending-420.png) |
| Replay | [Choosing](screenshots/mobile-reviews/replay.png) · [A Legendary appears](screenshots/mobile-reviews/rare.png) · [Diancie breaks the page](screenshots/mobile-reviews/blast.png) · [Legendary](screenshots/mobile-reviews/blast-legendary.png) · [Shiny](screenshots/mobile-reviews/blast-shiny.png) · [Mythical](screenshots/mobile-reviews/blast-mythical.png) · [420 × 640](screenshots/mobile-reviews/replay-420.png) |
| Auto-resolve | [Results](screenshots/mobile-reviews/results.png) |
| Battle History | [List](screenshots/mobile-reviews/history.png) |

## AnkiSync

![The save on its card and what can be done with it](screenshots/ankisync/receiving-mode.png)

The [AnkiSync](ankisync.md) window is one web page, `ankisync_web/`, in a small window of
its own (`pyobj/ankisync_window.py`). Python sends it one step at a time through
`services.ui.choose_sync` and waits for one answer.

- **One question in each window.** The save is on a card on the left, and what can be done
  with it on the right. The card has the same size and place in every window, so that it
  doesn't jump, and what is beside it fills its height. There is nothing else: no icons, no
  steps to follow and no dialogue box. If a step needs a picture to explain it, change the
  order of the steps first.
- The window is as large as its page, which reports its size. It is out of sight until then.
- Every step that comes from another one leads back to it, with the arrow beside its title
  or with Escape. **Cancel** on a yes or no question does the same. `_ask(..., back=...)`
  takes what opens the step before, and it shows what the player saw there.
- The window's own X closes it from anywhere and never decides anything, so there is no
  other button for that.
- [Two saves](screenshots/ankisync/offline-conflict.png) share one table with the names in
  the middle. Under the main Pokémon it has only what differs, and the side that has more
  says how much. A third save has no side to face, so the names move to the left.
- [Earlier saves](screenshots/ankisync/revision-history.png) have pages of four, which are
  as high as the card. Left and right turn the page. Each row says when that save was last
  played, because the Pokémon is often the same.
- Nothing is chosen in advance. An answer in the first third of a second is ignored, so a
  double click can't answer the next question.
- Anki syncs before the words show up. The other computer can then join at any time.
- The menu looks at the shared save before it opens, and its title says how that stands.
- Other screens ask their questions here too, such as the Rotom Catalog. Several options
  become rows.
- The red strip in the reviewer (`pyobj/sync_warning.py`) is a Qt widget, because it must
  show with the HUD turned off. It never takes the keyboard from the card. What it says
  must stay true while the player goes on, because it isn't updated on every card.
- A web page that asks a question here must do so through `_answer_later` in `shop_obj.py`.
  Qt loads no page while another one waits for an answer from Python.

`python -m harness.checks.probe_real_ankisync` answers every step in a real browser and
checks the strip. Add a folder name to save pictures.

## Color theme

Every screen in the web shell follows **Color theme** (`gui.web_theme`) in
Settings → General. See [light mode](design-system.md#light-mode) for the rules.

The window's own title bar takes the page color too. It stays native, so each
system decides how much [`title_bar.py`](../src/Ankimon/ankimon_items_web/title_bar.py)
can change:

| System | Title bar |
| --- | --- |
| macOS, Windows 11, KDE on X11 | The exact page color |
| Windows 10 | The system's own dark or light bar |
| Cinnamon, MATE, GNOME up to 43 | The dark or light variant of the desktop's theme, if it has one |
| Newer GNOME, Xfce | The desktop's bar. Apps can't choose it |
| Wayland | The desktop's bar. KDE has a protocol for this, but Qt doesn't offer it |

If you change `--bg-dark`, also change `WINDOW_BACKGROUND` in `web_theme.py` and
the two `title-bar-*.colors` files that KDE reads.

![The Settings window before and after, in dark and light](screenshots/web-theme/title-bar.png)

`python -m harness.checks.probe_real_web_theme` switches the theme on every
screen in a real browser and checks the title bar.

## Ankidex

The Ankidex uses the same frame as Settings: dexes on the left, tabs above the
list, and a dialogue box below. `ankidex.css` holds layout only.

- The dialogue box shows the entry and the sprite of the Pokémon under the
  pointer. For one the player hasn't caught, it shows a silhouette and says what
  to do next. Rotom explains the controls, because it lives in the Pokédex.
- The details open when the player chooses a Pokémon, and the X or Escape closes
  them. There is no empty panel, so the list and the map get the whole width. When
  the list is laid out again, the Pokémon that the player is on stays at the same
  height.
- The ball on a progress bar marks how far it has come. It changes in 14 even
  steps, from a Poké Ball to the Master Ball when the player has caught them all.
  `BALLS` in `ankidex.js` has the order.
- Lists have no scroll bar. A cut-off row shows that there are more.
- A caught Pokémon is in full color and the others are silhouettes, so nothing
  else marks it. When sprites are hidden, a blue Poké Ball does. A shiny shows
  its shiny sprite, and its name is in gold foil, in the dialogue box too.
- In the list, chains hold every Pokémon that the player can't catch: they have to
  catch others first, it only comes from events, or it isn't in the game yet. Without
  sprites, a gray lock says so. The map also locks a Pokémon from a generation that is
  turned off in Settings. The list doesn't, because the player can turn it on.
- A fossil is pressed into rock, or has a small shell without sprites. Its **Catch** tab shows the item that brings it back
  and how many the player has. Opening one plays a different animation every day, in the
  order of `FOSSIL_SCENES` in `seals.js`. A new day goes on from the last one that the
  player saw, so days away skip nothing.
- The details of a locked Pokémon or a fossil open on the **Catch** tab and say how to
  get it, unless the Capture Requirements already do. `getSource()` in `ankidex.js` has
  the reasons, and `seals.js` the pictures.
- Slowly shifting pixels stand in for a name or number that the player hasn't earned.
  Their length doesn't hint at the real word.
- The **Stats** tab has the chart from the games, with the stats in the same places.
- The **Catch** tab replaces the Chain Briefing. For a caught Pokémon it says whether
  another one can appear now. It opens first on the Discovery
  Map. Its rules follow `_meets_prerequisites` in `encounter_functions.py`.
- Pointing at a Pokémon can set off a rare sighting, each with a secret badge of its
  own. Mew, Rapidash and Ho-Oh also share the badge for a rare visitor. The odds and
  the animations are in `sightings.js`. They play even while sprites are hidden, and
  then only the visiting Pokémon shows. Each one has its own idea: Ho-Oh draws a
  rainbow, Ditto takes the place of the others, Mew makes the tiles float, and
  Rapidash leads a herd through the page. Every tile ends up where it was.
- On the map, a link is dashed until the player catches the Pokémon it comes
  from. Then sparks run along it in the color of that Pokémon's type. Sparks that
  meet file in one behind the other and go on as one, with a stripe for each. It
  splits where links do, and grows with every Pokémon on its way. Turning off
  **Color Map Links by Type** in Settings makes the links blue.
- Sprites are shown at full size or twice that, so their pixels stay square.

## Reviewer controls

See the [player guide](reviewer-battle-actions.md) for the default keys and
the [settings reference](../src/Ankimon/config.md#reviewer-display) for the
saved options. Keep the [Help Guide](../assets/HelpInfos/HelpInfos.html) and
[daily tips](../src/Ankimon/addon_files/tips.json) in sync with the UI.

The card stays the easiest thing to read, and everything around it looks like part of
Anki. Put plain text on Anki's own background and line it up. Don't add dark boxes,
frames or stepped outlines here: over the card they look heavy and restless. The pixel
UI shows in the font, the bars, the arrows and the cursor. The only boxes are a
condition's and the small one of **IV+**.

**HUD.** [`create_gui_functions.py`](../src/Ankimon/functions/create_gui_functions.py)
builds the markup and
[`create_css_for_reviewer.py`](../src/Ankimon/functions/create_css_for_reviewer.py)
the styles.

- The text stands on the card itself, over an HP bar for each half of the window. XP
  is one more line along the bottom or top edge.
- A condition such as Burned stands above the name, beside the sprite and before the
  stat boosts with their arrows. Both Pokémon can have one, each with its own switch.
  Nothing says that a Pokémon is battling.
- The wild Pokémon's types are off by default (**Enemy Type**). They stand beside its
  sprite, before a condition. That comes and goes, and the types stay where they are.
  Each is a word in its own color, not a `px-type`, so that the two boxes stand out.
  With **Styling** off, they come after the level. Dashes set them apart from what is
  beside them on that line: `Lv 48 - Fire/Flying - [CAPTURED]`.
- A type that changes in battle, as with Protean, changes here too (`current_wild_types`).
- **IV+** says that the wild Pokémon's IVs add up to more than those of any you own in its
  evolution line (`iv_comparison.py`). It is off by default (**Enemy IV+**). The small
  green box stands beyond the types. In the name line it would push the HP or the level
  of a long name onto another line.
- By default, a condition is in a small box of its own color, the `--status-` colors in
  `pixel-ui.css`. **Status style** can turn it into plain text like the boosts. Nothing
  else moves between the two.
- The part of a bar that is gone is the same color, only faint. Bars are bright in
  both themes.
- The layout is a grid, not fixed positions, so parts can't cover each other. A
  switch in Settings removes its part and the rest closes up. On a narrow side, the
  number, generation and HP go under the name.
- Behind each text and bar is the card's own color (`--card`). It can't be seen on a
  short card, and keeps a long one's text from running through the HUD.
- The card decides between light and dark text, not Anki's theme: a note type or
  another add-on can have white cards in dark mode.
- The name of a shiny Pokémon is in the gold foil of `px-shiny`, and that of a gift in the
  purple of `px-gift`. Both colors flow through that of a shiny gift. The HUD's styles repeat
  all of it, and its switch for the shiny name turns it off. A star only stands in for the gold while names are hidden or **Styling**
  is off.
- Clicks go through the HUD to the card.
- **Styling** off is plain text without a style sheet, apart from the text color in
  dark mode.
- If the HUD changes, also update the [Settings picture](#settings).

**Battle messages.**
[`reviewer_messages.py`](../src/Ankimon/pyobj/reviewer_messages.py) shows the turn on
two sides: what your Pokémon did over its HP, and what the wild one did over its own.

- Both parts are centered over the HP number of their Pokémon, and close to it. Long
  details wrap to stay there. Only a move whose name is too wide shifts outward, so that
  the two sides never touch. In a narrow battle view, where the numbers are at opposite
  ends, both parts stand beside the middle.
- The move is the main line. What else happened to that Pokémon is small and gray below
  it. Weather stands with the wild one. The damage multiplier is only in the Ankimon
  Window.
- In Settings, **Moves** and **Effects** each hide their part. An effect is everything but
  the name of a move, including the HP change. Other news stays until **Battle Log** is off.
- The HP a Pokémon lost or gained is beside its HP number, on the outer side, so that no
  text moves. Without room there, it is the first line of the message. The text is
  "-5 HP" in every language: the HUD of the Onigiri add-on looks for exactly that.
- Show a message with `show_message` in
  [`drawing_utils.py`](../src/Ankimon/functions/drawing_utils.py). It leaves out what the
  player turned off, also if Onigiri's HUD draws the text.
- The HUD has the names, so the messages don't repeat them. If the HUD is hidden, plain
  or without that Pokémon, they are full sentences, apart from the HP change.
- A `BattleLine` in
  [`battle_functions.py`](../src/Ankimon/functions/battle_functions.py) knows its side,
  its short text and whether it names a move.
- A new wild Pokémon clears the wild side. Other news, such as a catch or a level-up, is
  centered above.
- The text has the card's own background behind it, so that it reads over a long card.
- Messages never cover HP or the answer buttons. Over the card, `battleLogPlace` in
  [`ankimon_hud_portal.js`](../src/Ankimon/web/ankimon_hud_portal.js) finds the lowest
  place where they fit. Below the card, they take at most a quarter of the window.
- There is no scroll bar. A small arrow says that there is more.
- Messages never take the focus from the card.

**Buttons.** Ankimon's buttons are Anki's standard ones, on the same line.

- Keep the four grading buttons together. When space runs out, move Ankimon
  actions to a separate row. Keep their order stable when their labels change.
  Let the bar grow or shrink when longer shortcuts wrap or are hidden.
- By default, **Shortcut labels** hides reviewer keys and shows the item row
  and paging keys. Hiding a label leaves the shortcut active. Describe each
  mode in Settings, including button names and actions moved to **More**.
- A queued Flee has a check mark and the blue of the item box's main button. The button
  says enough, so the message about it only shows the first three times on a computer
  (`first_times`), or always if the buttons are hidden.
- A click on an Ankimon button gives the focus back to the card, because the card's
  page reads `8`.

- Other add-ons change this bar too: fewer, more or wider answer buttons, no Edit or
  More, other margins. Measure what is there instead of assuming Anki's buttons, and
  never push one out of the window.
- Onigiri holds the bar at the height of one row and undoes Anki's own resize. For it,
  the page asks for an exact height (`askForRoom` in
  [`texts.py`](../src/Ankimon/texts.py)), again each time Onigiri resets it. The buttons
  of a row share one center line there too.

**Pickers.** The Items and move pickers have Anki's window color and share
[`pixel_qt.py`](../src/Ankimon/pyobj/pixel_qt.py). Their buttons are round like Anki's
below the card (`RoundButton`), and so is the search field (`SearchField`). Don't use Qt's
own buttons there: Anki's windows give them square corners. The gold cursor
marks the current row and the text below the list explains it. Pointing at a row moves
the cursor, but only a click, a key or **Use** chooses.

- Keep picker shortcuts local to the dialog. The search field of the Items picker has
  the focus from the start. Letters filter by name, a digit moves the cursor to that
  row, and `-` and `+` turn the page. The same digit or click again uses the item. A
  sign in the footer says so after the first one. A key that is held down doesn't
  count. Return focus to the card when the picker closes.
- The Items picker is a quick menu, not another window: it opens above the Items button
  and points at it, nothing is dimmed, and it goes away after one use. It asks the bottom
  bar where the button is, and is invisible until then, but has the keys at once.
- It has only the search field, the items and a footer. What the HUD already shows, such
  as the name and HP, isn't repeated. The held item is a small note in the footer, in
  `--hp`, the green for good. Blue would look like a button.
- The held item is also a row, always the first on the second page, or found by its name.
  The same digit or click twice takes it off.
- It isn't modal, because the system swallows clicks beside a modal window. A widget
  over all of Anki takes those clicks and closes the picker. The picker has to keep `F11` and other add-ons' shortcuts away from Anki by itself.
- Rank items when the picker opens. Search preserves the relative order of
  matches. Each page assigns the digits to the rows currently visible.
  Show the HP a heal can restore. Use `↑` for a boost and `vs` for a known
  move or ability the item can counter. Leave room on the first page for a
  heal, an escape and different effects before repeating similar equipment.
  Use stable item identifiers to break ties between equally useful items
  across languages.
- Dimmed rows say why they can't be used. Color alone never conveys an action or
  a state.

Run the [reviewer battle action checks](../harness/README.md#reviewer-battle-actions)
to verify keyboard behavior, item rankings, settings and the reviewer layout.

## Visual references

These captures use a disposable Anki profile. Check light and dark themes,
narrow windows, keyboard use and the layout with sprites turned off.

| Review state | Reference |
| --- | --- |
| HUD | [Battle view with conditions and boosts](screenshots/reviewer-battle-actions/battle-view.png) · [Narrow, in light mode](screenshots/reviewer-battle-actions/narrow-light.png) |
| Battle messages | [Over the card](screenshots/reviewer-battle-actions/messages-over.png) · [Below the card](screenshots/reviewer-battle-actions/messages-below.png) |
| Move picker | [Four moves and Flee](screenshots/reviewer-battle-actions/move-picker.png) |
| Fighting | [Default with reviewer keys hidden](screenshots/reviewer-battle-actions/hidden-reviewer-keys.png) · [Show all](screenshots/reviewer-battle-actions/flee-queued.png) |
| Wild Pokémon at 0 HP | [Grading and actions on separate rows](screenshots/reviewer-battle-actions/fainted-narrow.png) · [Styling off](screenshots/reviewer-battle-actions/fainted-plain.png) |
| Automatic battle | [One-encounter override in More](screenshots/reviewer-battle-actions/more-menu.png) |
| Narrow window | [Long shortcuts wrapping below the grading buttons](screenshots/reviewer-battle-actions/wrapped-shortcuts.png) |
| Button settings | [Setting descriptions](screenshots/reviewer-battle-actions/button-settings.png) · [Three modes](screenshots/reviewer-battle-actions/button-modes.png) · [Legacy](screenshots/reviewer-battle-actions/buttons-legacy.png) · [Disabled](screenshots/reviewer-battle-actions/buttons-disabled.png) |
| Key labels | [Shortcut labels](screenshots/reviewer-battle-actions/shortcut-labels.png) · [Visibility options](screenshots/reviewer-battle-actions/shortcut-options.png) |
| Items | [Row and page keys visible](screenshots/reviewer-battle-actions/battle-items.png) · [Keys hidden](screenshots/reviewer-battle-actions/hidden-item-keys.png) · [Equipment](screenshots/reviewer-battle-actions/held-items.png) |
| Finding an item | [Search results](screenshots/reviewer-battle-actions/item-search.png) · [Last page and disabled rows](screenshots/reviewer-battle-actions/bag-items.png) |
| Battle context | [Missing 4 HP](screenshots/reviewer-battle-actions/small-heal.png) · [Full HP](screenshots/reviewer-battle-actions/full-hp.png) · [Shadow Tag](screenshots/reviewer-battle-actions/trapped.png) |
| Equipment | [Air Balloon against Earthquake, Lucky Egg near a defeat](screenshots/reviewer-battle-actions/battle-counters.png) |
| Backup Manager | [Backups](screenshots/backup-manager/backups.png) · [Restore](screenshots/backup-manager/restore.png) · [Delete](screenshots/backup-manager/delete.png) · [Restart screen](screenshots/backup-manager/restart.png) · [840 × 590](screenshots/backup-manager/medium.png) · [420 × 640](screenshots/backup-manager/small.png) · [Sprites hidden](screenshots/backup-manager/no-sprites.png) · [Light mode](screenshots/backup-manager/light.png) |
| Title menu | [Every screen](screenshots/menu-selector/all-screens.png) · [Closed](screenshots/menu-selector/closed.png) · [Narrow window](screenshots/menu-selector/narrow.png) · [Light mode](screenshots/menu-selector/light.png) · [Sprites hidden](screenshots/menu-selector/no-sprites.png) |
| Ankidex | [All Pokémon](screenshots/ankidex/all-pokemon.png) · [Stats](screenshots/ankidex/stats.png) · [Discovery Map](screenshots/ankidex/discovery-map.png) · [Locked](screenshots/ankidex/locked.png) · [A fossil](screenshots/ankidex/fossil.png) · [A rare sighting](screenshots/ankidex/rainbow.png) |
| Light mode | [Settings](screenshots/web-theme/settings-light.png) · [Items](screenshots/items/light.png) · [Ankidex](screenshots/web-theme/ankidex-light.png) · [Discovery Map](screenshots/web-theme/discovery-map-light.png) |
