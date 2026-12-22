# Ankimon UI design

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

Sections and their titled blocks live in `GROUPS` in `settings_schema.py`. Keep
the name and current value on one row, and explain only the current choice in
the dialogue box below the list. Keep costs such as **Half XP** in a badge
beside the setting so players can see them before they make a change.

Use a switch for on/off settings and arrows for named choices such as Classic
and ORAS. A click anywhere on a row works its control. A page opens with no
cursor. The cursor then follows the mouse or the keyboard.

Frames, badges and switches have stepped pixel corners. Leave rows without
boxes or dividing lines. Names line up with the page title, and controls with
the search box.

The **Elements** page outlines each switch's element on `hud-preview.png`. If
the HUD changes, replace that picture and update `HUD_GROUPS` in `settings.js`.

In **Training → XP and rewards**, compare
[Classic XP Share](screenshots/settings/classic.png) with
[ORAS in a smaller window](screenshots/settings/oras.png). The same menu works
[without sprites](screenshots/settings/no-sprites.png).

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
