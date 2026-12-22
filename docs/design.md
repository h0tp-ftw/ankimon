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

## Update Manager

Two panels side by side in every section: what the player has, and what they are
looking at. See the [player guide](update_manager.md) for what each part does.
`update_manager.css` holds layout only.

- The arrow between the panels becomes an equals sign when both are the same.
- The dialogue box asks one question about the pair and holds the only blue
  button. Progress and the result take its place, so there is one spot to watch.
  A pop-up tells the result only on another tab, so nothing covers the animation.
  It also explains the row under the cursor on its second line.
- Browsing a tab changes the right panel and nothing else. Only **Notify me about**
  changes the notification channel.
- The channel sprites go from safest to riskiest: a green, a yellow and a red gem.
- Sprites have no version numbers, so dates stand in for them.
- In a small window the panels stack and the arrow points down.

**Animations.** Installing plays an animation, and each section has several. They
take turns: one that has never played comes first, then the one whose last turn is
the longest ago. The save keeps count in the `update_animations` table, which lists
every animation, how often it has played and when. It stays on that computer.
Two of them: [Electrode on a fuse](screenshots/update-manager/electrode.png) and
[settling a merge conflict](screenshots/update-manager/merge-conflict.png).

To add one, put `<section>-<name>.js` and `.css` in
`ankimon_manager_web/update_manager/animations/` and the name in `_ANIMATIONS` in
`update_manager_web.py`. The script sets `window.updateAnimations['<name>']`, a
function that gets the state of the page for every change: the view, the phase, the
percentage and what is on offer. When its view is gone, it puts the page back.
Nothing waits for an animation, it takes no clicks, and it is still under
`prefers-reduced-motion`. `probe_real_update_manager` plays every one of them.

**Steps before a pre-release.** Three playful steps say what a pre-release is
(`pre_release_steps.js`). Each player meets each one once, in a random order:
before the first pre-release install, after four and after eight of them.

Compare [light mode](screenshots/update-manager/light.png) and
[a small window without sprites](screenshots/update-manager/small.png). The picker
is in [this picture](screenshots/update-manager/picker.png).

## Color theme

Every screen in the web shell follows **Color theme** (`gui.web_theme`) in
Settings → General. See [light mode](design-system.md#light-mode) for the rules.
Screens still on the older styles look the same as before in dark mode. When a
rule there needs a color, write `var(--name, <dark value>)` and give `--name` a
light value in [`theme.css`](../src/Ankimon/ankimon_items_web/theme.css).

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
