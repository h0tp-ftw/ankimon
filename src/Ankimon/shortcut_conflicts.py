"""Detect keyboard shortcut conflicts against Anki's main window.

Kept free of top-level ``aqt`` / ``PyQt6`` imports so core and headless tests
can import callers without a Qt runtime.
"""

from __future__ import annotations

from typing import Iterable


def _normalize_key(key, QKeySequence) -> str:
    if not key:
        return ""
    seq = key if isinstance(key, QKeySequence) else QKeySequence(str(key))
    return seq.toString(QKeySequence.SequenceFormat.PortableText).casefold()


def _shortcut_owned_by_mw(shortcut, mw, QWidget) -> bool:
    """Return True when ``shortcut`` activates in ``mw`` (not a child dialog)."""
    parent = shortcut.parent()
    while parent is not None:
        if parent is mw:
            return True
        if isinstance(parent, QWidget) and parent.isWindow():
            return False
        parent = parent.parent()
    return False


def _collect_excluded_actions(exclude_owners: Iterable, QAction) -> list:
    refs: list = []
    for owner in exclude_owners:
        if owner is None:
            continue
        if isinstance(owner, QAction):
            refs.append(owner)
            continue
        if hasattr(owner, "actions"):
            try:
                refs.extend(owner.actions())
            except Exception:
                pass
        if hasattr(owner, "findChildren"):
            try:
                refs.extend(owner.findChildren(QAction))
            except Exception:
                pass
    return refs


def _iter_mw_actions(mw, excluded_owner_ids: set[int]):
    """Yield enabled QActions registered on ``mw`` or its menubar menus."""
    seen_menus: set[int] = set()
    seen_menu_refs: list = []
    stack = []

    if hasattr(mw, "actions"):
        try:
            for act in mw.actions():
                yield act
        except Exception:
            pass

    bars = []
    form = getattr(mw, "form", None)
    if form is not None and getattr(form, "menubar", None) is not None:
        bars.append(form.menubar)
    menubar_fn = getattr(mw, "menuBar", None)
    if callable(menubar_fn):
        try:
            bar = menubar_fn()
            if bar is not None and bar not in bars:
                bars.append(bar)
        except Exception:
            pass

    for bar in bars:
        if id(bar) in excluded_owner_ids:
            continue
        try:
            stack.extend(bar.actions())
        except Exception:
            continue

    while stack:
        act = stack.pop()
        yield act
        menu = act.menu() if hasattr(act, "menu") else None
        if menu is not None and id(menu) not in seen_menus:
            seen_menu_refs.append(menu)
            seen_menus.add(id(menu))
            if id(menu) in excluded_owner_ids:
                continue
            try:
                stack.extend(menu.actions())
            except Exception:
                continue


def find_shortcut_conflict(
    mw,
    key,
    *,
    exclude_owners: Iterable = (),
    exclude_shortcuts: Iterable = (),
) -> bool:
    """Return True if ``mw`` already has an enabled action or global QShortcut on ``key``.

    Pass ``exclude_shortcuts=mw.stateShortcuts`` when registering reviewer-local
    shortcuts so Anki's own reviewer state keys (e.g. audio controls on ``5``/``6``)
    are allowed to be overridden while global/menu shortcuts are never shadowed.
    """
    if mw is None or not key:
        return False
    try:
        from PyQt6.QtGui import QAction, QKeySequence, QShortcut
        from PyQt6.QtWidgets import QWidget
    except ImportError:
        return False

    target = _normalize_key(key, QKeySequence)
    if not target:
        return False

    excluded_owner_ids = {id(o) for o in exclude_owners if o is not None}
    excluded_actions = _collect_excluded_actions(exclude_owners, QAction)
    excluded_action_ids = {id(act) for act in excluded_actions}
    excluded_shortcut_ids = {id(s) for s in exclude_shortcuts if s is not None}

    for act in _iter_mw_actions(mw, excluded_owner_ids):
        if id(act) in excluded_action_ids:
            continue
        try:
            if not act.isEnabled():
                continue
            seqs = act.shortcuts() if hasattr(act, "shortcuts") else [act.shortcut()]
            if any(_normalize_key(seq, QKeySequence) == target for seq in seqs):
                return True
        except Exception:
            continue

    if hasattr(mw, "findChildren"):
        try:
            shortcuts = mw.findChildren(QShortcut)
        except Exception:
            shortcuts = ()
        for sc in shortcuts:
            if id(sc) in excluded_shortcut_ids:
                continue
            try:
                if not sc.isEnabled():
                    continue
                if not _shortcut_owned_by_mw(sc, mw, QWidget):
                    continue
                seqs = sc.keys() if hasattr(sc, "keys") else [sc.key()]
                if any(_normalize_key(seq, QKeySequence) == target for seq in seqs):
                    return True
            except Exception:
                continue

    return False
