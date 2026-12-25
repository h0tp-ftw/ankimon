"""Trading a Pokémon with another player, as a web window.

``trading.py`` holds the trade's mechanism — the codes, the passwords, the
checks and the save — moved out of ``pyobj/pokemon_trade.py`` unchanged, and
free of Qt so it can be driven headless. ``trading_bridge.py`` presents it:
one ``QDialog`` with one ``QWebEngineView`` showing ``trading.html``.

The Pokémon PC's Trade button opens it (``pc_bridge.py`` → ``PokemonTrade``).
"""
