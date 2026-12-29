"""Serve the trade page in a plain browser, on sample data.

The shipped page (``src/Ankimon/dialog_boxes/trading/trading.js``) talks to
the real bridge or stays quiet and unusable — it carries no sample data. This
development tool injects a stand-in bridge, so the look and the whole flow
can be checked without Anki:

    python harness/dev/trading_preview.py [port]

then open the ``?preview`` address it prints. The same address without
``?preview`` shows the shipped page as a player without a bridge would see
it: quiet and unusable. The stand-in bridge answers with a fixed Pikachu for
Eevee exchange; the Copy buttons say they copied, but nothing reaches a real
clipboard here.
"""

import http.server
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2] / "src" / "Ankimon"
PAGE = "dialog_boxes/trading/trading.html"

# The same slots as TradingBridge, answered from sample data, so the page's
# real code runs end to end.
SHIM = """
window.qt = { webChannelTransport: {} };
// A real constructor: the page calls it with `new`.
window.QWebChannel = function (transport, ready) {
    const trade = {
        getTrade: (done) => done({
            ok: true, name: 'Pikachu', shiny: false, level: 20,
            code: '-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98',
            sprite: null, art: null, ground: 'Electric', show_sprites: true,
            locked: false,
            pending: { partner_name: 'Eevee', partner_password: '' },
        }),
        getTradeCode: (legacy, done) => done({
            ok: true,
            code: legacy
                ? '25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,33'
                : '-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98',
        }),
        previewTheirCode: (code, done) => done(code.trim() ? {
            ok: true, id: 133, gender: 'M', shiny: false, name: 'eevee',
            display_name: 'Eevee', sprite: null, art: null,
            iv: { hp: 31, atk: 31, def: 31, spa: 31, spd: 31, spe: 31 },
            nature: 'serious',
        } : { ok: false }),
        generatePasswords: (code, legacy, done) => done(code.trim() ? {
            ok: true, my_part: '4f1c9a2e7b8d6f03a5c1e9d7b2f48016a3c5e8d102',
        } : {
            ok: false,
            message: 'Please enter a valid trade code from the other user.',
        }),
        performTrade: (password, done) => done(password.trim().length >= 34 ? {
            ok: true,
            confirm: 'Are you sure you want to trade your Pikachu for Eevee?',
        } : {
            ok: false,
            message: 'Incorrect password part. Please check with the other user.',
        }),
        doTrade: (done) => done({ ok: true }),
        openWishlist: (done) => done({ ok: true }),
        saveTrade: (password, done) => done({ ok: true }),
        resumeTrade: (done) => done({
            ok: true,
            my_part: '4f1c9a2e7b8d6f03a5c1e9d7b2f48016a3c5e8d102',
            their_code: '-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98',
            partner_password: '',
        }),
        forgetTrade: (done) => done({ ok: true }),
        copyToClipboard: (text, done) => done({ ok: true }),
        closeWindow: (done) => done({ ok: true }),
        fit: (height, done) => done({ ok: true }),
    };
    ready({ objects: { trade } });
};
"""


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves ``src/Ankimon``; the trade page gets the shim when asked for."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == f"/{PAGE}" and "preview" in query:
            page = (ROOT / PAGE).read_text(encoding="utf-8")
            # The shim runs before the page's own script, so the channel is
            # there when trading.js looks for it.
            page = page.replace(
                '<script src="trading.js',
                f"<script>{SHIM}</script>\n    <script src=\"trading.js",
            )
            data = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            super().do_GET()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8742
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"trade page, as shipped:  http://127.0.0.1:{port}/{PAGE}")
    print(f"trade page, sample data: http://127.0.0.1:{port}/{PAGE}?preview")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
