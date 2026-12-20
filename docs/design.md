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

## Reviewer controls

- Keep the four grading buttons together. When space runs out, move Ankimon
  actions to a separate row. Keep their order stable when their labels change.
  Let the bar grow or shrink when longer shortcuts wrap or are hidden.
- By default, **Shortcut Labels** hides reviewer keys and shows the item row
  and paging keys. Hiding a label leaves the shortcut active. Describe each
  mode in Settings, including button names and actions moved to **More**.
- Keep picker shortcuts local to the dialog. While the user types in the
  search field, digits and punctuation belong to the query. Return focus to
  the card when the picker closes.
- Rank items when the picker opens. Keep their relative order as the user
  searches and pages through the bag so a shortcut never changes under them.
  Show the HP a heal can restore. Use `↑` for a boost and `vs` for a known
  move or ability the item can counter. Leave room on the first page for a
  heal, an escape and different effects before repeating similar equipment.
  Use stable item identifiers to break ties between equally useful items
  across languages.
- Use native palette colors for selection, disabled rows and progress. Include
  a text label or value so color alone never conveys the action or state.

## Visual references

These captures use a disposable Anki profile. Check light and dark themes,
narrow windows, keyboard use and the layout with sprites turned off.

| Review state | Reference |
| --- | --- |
| Fighting | [Default with reviewer keys hidden](screenshots/reviewer-battle-actions/hidden-reviewer-keys.png) · [Show all](screenshots/reviewer-battle-actions/flee-queued.png) |
| Wild Pokémon at 0 HP | [Grading and actions on separate rows](screenshots/reviewer-battle-actions/fainted-narrow.png) |
| Narrow window | [Long shortcuts wrapping below the grading buttons](screenshots/reviewer-battle-actions/wrapped-shortcuts.png) |
| Settings | [Shortcut Labels](screenshots/reviewer-battle-actions/shortcut-labels.png) · [Visibility options](screenshots/reviewer-battle-actions/shortcut-options.png) |
| Items | [Row and page keys visible](screenshots/reviewer-battle-actions/battle-items.png) · [Keys hidden](screenshots/reviewer-battle-actions/hidden-item-keys.png) · [Equipment](screenshots/reviewer-battle-actions/held-items.png) |
| Battle context | [Missing 4 HP](screenshots/reviewer-battle-actions/small-heal.png) · [Full HP](screenshots/reviewer-battle-actions/full-hp.png) · [Shadow Tag](screenshots/reviewer-battle-actions/trapped.png) |
| Equipment | [Air Balloon against Earthquake, Lucky Egg near a defeat](screenshots/reviewer-battle-actions/battle-counters.png) |
