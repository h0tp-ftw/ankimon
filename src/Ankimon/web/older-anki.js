// Only older Anki versions run this, with `styles` from older-anki.css. See older_anki.py.

// After the page's own styles
document.addEventListener('DOMContentLoaded', () => {
    const sheet = document.createElement('style');
    sheet.id = 'older-anki';
    sheet.textContent = styles;
    document.documentElement.append(sheet);
});

// Pasting is only heard while a text field has the focus. The page then asks Python for the text.
document.addEventListener('keydown', (event) => {
    const {target, key, ctrlKey, metaKey, altKey} = event;
    if (!(ctrlKey || metaKey) || altKey || key.toLowerCase() !== 'v' || target.closest('input, textarea, [contenteditable]')) return;
    target.dispatchEvent(new ClipboardEvent('paste', {bubbles: true, cancelable: true}));
});

// Up to Chromium 110, a canvas doesn't know color-mix() and keeps its last color.
if (!CSS.supports('color', 'color-mix(in srgb, red, red)')) {
    const canvas = CanvasRenderingContext2D.prototype;
    const {get, set} = Object.getOwnPropertyDescriptor(canvas, 'fillStyle');
    const mixed = /^color-mix\(in srgb, (\S+) (\S+)%, (\S+)\)$/;
    Object.defineProperty(canvas, 'fillStyle', {
        configurable: true, enumerable: true, get,
        set(color) {
            const [, one, share, two] = mixed.exec(color) || [];
            if (share) {
                const [from, to] = [two, one].map(part => {
                    set.call(this, part);  // It reads back as #rrggbb.
                    return get.call(this).match(/[\da-f]{2}/g).map(hex => parseInt(hex, 16));
                });
                color = `rgb(${from.map((part, i) => Math.round(part + (to[i] - part) * share / 100))})`;
            }
            set.call(this, color);
        },
    });
}
