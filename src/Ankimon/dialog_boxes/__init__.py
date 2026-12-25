"""Small web windows that stand on their own, outside the web shell.

Each folder here holds one window: a Python bridge (a ``QDialog`` with one
``QWebEngineView`` and one ``QWebChannel``) plus the page's ``.html``/``.css``
/``.js``. They never register a screen in ``ankimon_items_web`` — that shell
is for screens inside its one window.
"""
