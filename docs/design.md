# Ankimon UI design

Start with the [pixel UI design system](design-system.md). Every new interface
uses it. This page covers the window icon and the details of single screens.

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

## Settings

Settings is the reference for the pixel UI. Its sections and titled blocks live
in `GROUPS` in `settings_schema.py`. `settings.css` holds layout only.
`pixel-shell.css` holds the layout that Settings and Items share.

The **Elements** page outlines each switch's element on `hud-preview.png`. If
the HUD changes, replace that picture and update `HUD_GROUPS` in `settings.js`.

In **Training → XP and rewards**, compare
[Classic XP Share](screenshots/settings/classic.png) with
[ORAS in a smaller window](screenshots/settings/oras.png). The same menu works
[without sprites](screenshots/settings/no-sprites.png).

## Items

![Today's shop with an item selected](screenshots/items/shop.png)

Today's shop and the bag head the sidebar. Both use the same categories, search
and tiles.

- The panel on the right shows the selected item and its actions, as in the
  Ankidex. The main action comes first: **Buy** in the shop, and the item's use in
  the bag. In a narrow window the panel moves under the list.
- With nothing selected, the panel shows a random item from the open list, faint and
  grey.
- The lists scroll without a bar.
- Put a number on the button it belongs to: the price on **Buy**, how many you
  have on **Evolve a Pokémon**, and the holder on **Take back**. Don't list facts
  in fragments beside it.
- Show what an action leaves before the player takes it. When it can't be done,
  turn the button off and say what is missing: "You need 2,140¥ more."
- The categories open under the list that you are in. The other list opens at the
  same category. While a category is open, the arrow on its list leads back to
  everything. A narrow window has one menu for all of it.
- Descriptions use the newest game's text. The oldest writes names in capitals,
  such as POKéMON. In English, a healing item says only what it restores here.
- An action never moves the selection to another item, and Enter on a tile only
  goes to the main action. Pressing it again after the last purchase you can
  afford doesn't use the item. Holding Enter acts once.
- Every Pokémon choice uses the same picker: who evolves, who holds the item and
  who gives it back.

See also the [bag](screenshots/items/bag.png), the
[picker](screenshots/items/picker.png), the
[reroll](screenshots/items/reroll.png), [light mode](screenshots/items/light.png)
and a [narrow window without sprites](screenshots/items/narrow-no-sprites.png).
`python -m harness.checks.probe_real_items_screen` clicks through all of it in a
real browser and checks that each action happens once.

## Color theme

Every screen in the web shell follows **Color theme** (`gui.web_theme`) in
Settings → General. See [light mode](design-system.md#light-mode) for the rules.
Screens still on the older styles look the same as before in dark mode. When a
rule there needs a color, write `var(--name, <dark value>)` and give `--name` a
light value in [`theme.css`](../src/Ankimon/ankimon_items_web/theme.css).

`python -m harness.checks.probe_real_web_theme` switches the theme on every
screen in a real browser.

## Reviewer controls

See the [player guide](reviewer-battle-actions.md) for the default keys and
the [settings reference](../src/Ankimon/config.md#reviewer-display) for the
saved options. Keep the [Help Guide](../assets/HelpInfos/HelpInfos.html) and
[daily tips](../src/Ankimon/addon_files/tips.json) in sync with the UI.

- Keep the four grading buttons together. When space runs out, move Ankimon
  actions to a separate row. Keep their order stable when their labels change.
  Let the bar grow or shrink when longer shortcuts wrap or are hidden.
- By default, **Shortcut Labels** hides reviewer keys and shows the item row
  and paging keys. Hiding a label leaves the shortcut active. Describe each
  mode in Settings, including button names and actions moved to **More**.
- Keep picker shortcuts local to the dialog. While the user types in the
  search field, digits and punctuation belong to the query. Return focus to
  the card when the picker closes.
- Rank items when the picker opens. Search preserves the relative order of
  matches. Each page assigns the digits to the rows currently visible.
  Show the HP a heal can restore. Use `↑` for a boost and `vs` for a known
  move or ability the item can counter. Leave room on the first page for a
  heal, an escape and different effects before repeating similar equipment.
  Use stable item identifiers to break ties between equally useful items
  across languages.
- Use native palette colors for selection, disabled rows and progress. Include
  a text label or value so color alone never conveys the action or state.

Run the [reviewer battle action checks](../harness/README.md#reviewer-battle-actions)
to verify keyboard behavior, item rankings, settings and the reviewer layout.

## Visual references

These captures use a disposable Anki profile. Check light and dark themes,
narrow windows, keyboard use and the layout with sprites turned off.

| Review state | Reference |
| --- | --- |
| Fighting | [Default with reviewer keys hidden](screenshots/reviewer-battle-actions/hidden-reviewer-keys.png) · [Show all](screenshots/reviewer-battle-actions/flee-queued.png) |
| Wild Pokémon at 0 HP | [Grading and actions on separate rows](screenshots/reviewer-battle-actions/fainted-narrow.png) · [Styling off](screenshots/reviewer-battle-actions/fainted-plain.png) |
| Automatic battle | [One-encounter override in More](screenshots/reviewer-battle-actions/more-menu.png) |
| Narrow window | [Long shortcuts wrapping below the grading buttons](screenshots/reviewer-battle-actions/wrapped-shortcuts.png) |
| Button settings | [Setting descriptions](screenshots/reviewer-battle-actions/button-settings.png) · [Three modes](screenshots/reviewer-battle-actions/button-modes.png) · [Legacy](screenshots/reviewer-battle-actions/buttons-legacy.png) · [Disabled](screenshots/reviewer-battle-actions/buttons-disabled.png) |
| Key labels | [Shortcut Labels](screenshots/reviewer-battle-actions/shortcut-labels.png) · [Visibility options](screenshots/reviewer-battle-actions/shortcut-options.png) |
| Items | [Row and page keys visible](screenshots/reviewer-battle-actions/battle-items.png) · [Keys hidden](screenshots/reviewer-battle-actions/hidden-item-keys.png) · [Equipment](screenshots/reviewer-battle-actions/held-items.png) |
| Finding an item | [Search results](screenshots/reviewer-battle-actions/item-search.png) · [Last page and disabled rows](screenshots/reviewer-battle-actions/bag-items.png) |
| Battle context | [Missing 4 HP](screenshots/reviewer-battle-actions/small-heal.png) · [Full HP](screenshots/reviewer-battle-actions/full-hp.png) · [Shadow Tag](screenshots/reviewer-battle-actions/trapped.png) |
| Equipment | [Air Balloon against Earthquake, Lucky Egg near a defeat](screenshots/reviewer-battle-actions/battle-counters.png) |
| Light mode | [Settings](screenshots/web-theme/settings-light.png) · [Items](screenshots/items/light.png) · [Ankidex](screenshots/web-theme/ankidex-light.png) · [Discovery Map](screenshots/web-theme/discovery-map-light.png) |
