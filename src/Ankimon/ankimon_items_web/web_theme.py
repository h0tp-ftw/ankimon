"""Color theme of the web shell (the ``gui.web_theme`` setting).

Dark is the base look. ``theme.css`` holds the light palette and applies when
``<html>`` carries ``data-theme="light"``.
"""

DARK = "dark"
LIGHT = "light"
MATCH_ANKI = "auto"

# Painted behind a page until it renders. Matches --bg-dark in each palette.
WINDOW_BACKGROUND = {DARK: "#0d1117", LIGHT: "#f6f8fa"}


def resolve_theme(choice, anki_night_mode):
    """The palette to show for a saved choice. Unknown choices mean dark."""
    if choice == MATCH_ANKI:
        return DARK if anki_night_mode else LIGHT
    return LIGHT if choice == LIGHT else DARK


def theme_script(theme):
    """JavaScript that puts ``theme`` on ``<html>``.

    It also runs at document creation, when ``<html>`` may not exist yet. The
    observer then sets the attribute as soon as the element is inserted, which
    is before the page's own scripts and its first paint.
    """
    return f"""
        (() => {{
            const apply = () => {{
                const root = document.documentElement;
                if (root) root.dataset.theme = "{theme}";
                return Boolean(root);
            }};
            if (apply()) return;
            new MutationObserver((_, observer) => {{
                if (apply()) observer.disconnect();
            }}).observe(document, {{ childList: true }});
        }})()
    """
