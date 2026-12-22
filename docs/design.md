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

The **Elements** page outlines each switch's element on `hud-preview.png`. If
the HUD changes, replace that picture and update `HUD_GROUPS` in `settings.js`.

In **Training → XP and rewards**, compare
[Classic XP Share](screenshots/settings/classic.png) with
[ORAS in a smaller window](screenshots/settings/oras.png). The same menu works
[without sprites](screenshots/settings/no-sprites.png).

## Mobile & Web Reviews

**Waiting** is the queue. **If you auto-resolve now** is an estimate, under the
two settings that change it. **Undo** for the last action is in the title row, and
a panel appears only when rewards are paused or a shared game is ready. The
[battle menu](design-system.md#battle-menu) holds the choices, and turns into
Catch, Defeat and Pause & Save during a replay.

- Show the review counts that Python sends. One battle can use several rounds of
  reviews, so the page can't work out how many are left.
- The line under a title is a `px-bar` of its data: the grades, catches out
  of all encounters, and one part for each team member.
- Hard and Easy are hidden when none wait and Anki's log has none in 30 days.
- Everything fits at 1180 × 720 without scrolling. Likely catches open in a
  pop-up from **View**, however long the list is.
- Auto-Battle and Always catch rare on this page are saved apart from the ones in
  Settings (`mobile.automatic_battle`, `mobile.auto_catch_rare`). They follow
  Settings until the player changes them here, and never change it.
- `menu.js` moves the cursor, fills the dialogue box and opens pop-ups on both
  pages. Give an element `data-help="Sentence.|Detail."` to have it explained.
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
| Light mode | [Settings](screenshots/web-theme/settings-light.png) · [Items](screenshots/web-theme/items-light.png) · [Ankidex](screenshots/web-theme/ankidex-light.png) · [Discovery Map](screenshots/web-theme/discovery-map-light.png) |
