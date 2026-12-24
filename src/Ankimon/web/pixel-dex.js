// What the player hasn't discovered yet looks the same on every screen.

// Slowly shifting pixels in place of a word that the player hasn't earned yet. The
// length comes from the seed, so that it says nothing about the real word.
window.pixelUnknown = (seed, letters = 4 + (seed % 3)) => {
  const word = document.createElement("i");
  word.className = "px-unknown";
  word.setAttribute("role", "img");
  word.setAttribute("aria-label", "Unknown");
  word.style.cssText = `--letters: ${letters}; --shift: ${seed % 16}; animation-delay: -${(seed * 7) % 16}s`;
  return word;
};

// Eight frames of scrambled letters, one above the other. Each letter is 5 × 7
// pixels with a gap of 1. Half of the pixels never change and the others change
// for a few frames, so that the word shimmers and doesn't flicker. It is a mask, and
// the stylesheet has the color.
(() => {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  canvas.width = 16 * 6;
  canvas.height = 8 * 7;
  const pick = (count) => Math.floor(Math.random() * count);
  const shade = () => [0, 0.18, 0.45, 0.9][pick(4)];
  for (let y = 0; y < 7; y++)
    for (let x = 0; x < canvas.width; x++) {
      if (x % 6 === 5) continue;
      const usual = shade();
      const other = pick(2) ? shade() : usual;
      const from = pick(8);
      for (let frame = 0; frame < 8; frame++) {
        context.globalAlpha = (frame - from + 8) % 8 < 3 ? other : usual;
        context.fillRect(x, y + frame * 7, 1, 1);
      }
    }
  document.documentElement.style.setProperty("--unknown-word", `url(${canvas.toDataURL()})`);
})();
