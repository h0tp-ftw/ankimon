// The chains over a Pokémon that is locked: in the Ankidex (seals.js), and over a gift that
// waits for a trainer level in the Pokémon PC and on Team. The gift server has a copy.
//
// pixelChains.hold(canvas) draws them, and rattle(canvas, picture) shows that nobody gets out.
// The canvas has 96 by 96 pixels, the grid of the sprites.

window.pixelChains = (() => {
  const SEAL_SIZE = 96; // The same grid of pixels as the sprites

  // Artwork, so it looks the same on a dark and a light page.
  const STEEL = { dark: "#222b37", low: "#55637a", mid: "#8291a8", high: "#ccd7e6" };
  const clamp = (value) => Math.min(1, Math.max(0, value));
  const ease = (value) => value * value * (3 - 2 * value);

  // The same numbers for the same Pokémon every time
  function seeded(seed) {
    let n = (seed * 2654435761) >>> 0 || 1;
    return () => {
      n ^= n << 13;
      n ^= n >>> 17;
      n ^= n << 5;
      return (n >>> 0) / 4294967296;
    };
  }

  function makeLayer(draw) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = SEAL_SIZE;
    const context = canvas.getContext("2d");
    context.imageSmoothingEnabled = false;
    draw(context);
    return canvas;
  }

  const box = (c, color, x, y, w = 1, h = w) => {
    c.fillStyle = color;
    c.fillRect(Math.round(x), Math.round(y), w, h);
  };

  const drawMap = (c, rows, x, y, colors) =>
    rows.forEach((row, dy) =>
      [...row].forEach((key, dx) => colors[key] && box(c, colors[key], x + dx, y + dy)),
    );

  // Loose pixels that fly from a point and fall
  function drawChips(c, age, x, y, colors, seed, count = 14) {
    if (age < 0 || age > 0.8) return;
    const random = seeded(seed);
    for (let i = 0; i < count; i++) {
      const [vx, vy, size] = [(random() - 0.5) * 110, -30 - random() * 70, 1 + Math.round(random() * 2)];
      if (age > 0.45 + random() * 0.35) continue;
      box(c, colors[i % colors.length], x + vx * age, y + vy * age + 190 * age * age, size);
    }
  }

  const shakeAt = (t, from, length, size) =>
    t < from || t > from + length ? 0 : Math.round(size * (1 - (t - from) / length)) * (Math.floor(t * 20) % 2 ? 1 : -1);

  const PADLOCK = [
    "....ddddddddd....",
    "...dhhhhhhhhhd...",
    "..dhmmmmmmmmmld..",
    "..dhmdddddddmld..",
    "..dhmd.....dmld..",
    "..dhmd.....dmld..",
    "..dhmd.....dmld..",
  ];
  const PADLOCK_BODY = [
    "ddddddddddddddddd",
    "dhhhhhhhhhhhhhhld",
    "dhmmmmmmmmmmmmmld",
    "dhmmmmmdddmmmmmld",
    "dhmmmmdddddmmmmld",
    "dhmmmmmdddmmmmmld",
    "dhmmmmmmdmmmmmmld",
    "dhmmmmmmdmmmmmmld",
    "dhmmmmmmmmmmmmmld",
    "dllllllllllllllld",
    "ddddddddddddddddd",
  ];
  const STEEL_KEYS = { d: STEEL.dark, l: STEEL.low, m: STEEL.mid, h: STEEL.high };

  // `open` lifts the shackle.
  function drawPadlock(c, x, y, open = 0) {
    drawMap(c, PADLOCK, x - 8, y - 9 - open, STEEL_KEYS);
    drawMap(c, PADLOCK_BODY, x - 8, y - 2, STEEL_KEYS);
  }

  const LINK = [
    ".ddd.....",
    "dhhhdd...",
    "dhddmmd..",
    "dhd.ddmd.",
    ".dmd.dmmd",
    ".dmmd.dld",
    "..dmdddld",
    "...ddllld",
    ".....ddd.",
  ];
  const JOINT = ["dd...", "dhdd.", ".dhmd", "..dmd", "...dd"];
  const mirrored = (rows) => rows.map((row) => [...row].reverse().join(""));

  // From one corner to the other. `shown` goes from 0 to 1.
  function drawChain(c, isMirrored, shown, sway = 0) {
    const [link, joint] = isMirrored ? [mirrored(LINK), mirrored(JOINT)] : [LINK, JOINT];
    for (let i = 0; i < 8; i++) {
      if ((i + 1) / 8 > shown + 0.001) return;
      const at = 9 + i * 10;
      const bend = Math.round(sway * Math.sin((i / 7) * Math.PI));
      const x = isMirrored ? 87 - at : at;
      if (i) drawMap(c, joint, isMirrored ? x + 7 : x - 3, at - 3 + bend, STEEL_KEYS);
      drawMap(c, link, x, at + bend, STEEL_KEYS);
    }
  }

  // It pushes from side to side, and can't get out.
  const struggle = (t, from) =>
    t < from || t > from + 0.7 ? 0 : [0, 3, -3, 3, -2, 2, -1][Math.floor((t - from) * 10)] || 0;

  // Two chains whip across it, and a padlock snaps shut.
  const scene = {
    seconds: 2.4,
    hover: 1.5,
    draw(c, t) {
      const push = struggle(t, 1.5);
      const shake = shakeAt(t, 0.72, 0.25, 2);
      c.translate(0, shake);
      drawChain(c, false, clamp(t / 0.3), push);
      drawChain(c, true, clamp((t - 0.2) / 0.3), -push);
      if (t < 0.5) return;
      const fall = ease(clamp((t - 0.5) / 0.2));
      drawPadlock(c, 48 + Math.sign(push), -20 + 68 * fall + (push ? 1 : 0), t < 0.72 ? 5 : 0);
      drawChips(c, t - 0.72, 48, 50, [STEEL.high, STEEL.mid], 7, 12);
    },
    push: (t) => struggle(t, 1.5),
  };

  let atRest = null; // They all look the same.
  const playing = new WeakMap(); // Canvas -> its run

  function hold(canvas, picture) {
    playing.delete(canvas);
    atRest = atRest || makeLayer((c) => scene.draw(c, Infinity));
    const context = canvas.getContext("2d");
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.clearRect(0, 0, SEAL_SIZE, SEAL_SIZE);
    context.drawImage(atRest, 0, 0);
    if (picture) picture.style.translate = "";
  }

  // It pushes from side to side, and `picture` with it.
  function rattle(canvas, picture) {
    if (playing.has(canvas) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const run = {};
    playing.set(canvas, run);
    const start = performance.now() - scene.hover * 1000;
    let tick = -1;
    const frame = (now) => {
      if (playing.get(canvas) !== run) return;
      const t = (now - start) / 1000;
      if (t >= scene.seconds || !canvas.isConnected) return hold(canvas, picture);
      if (Math.floor(t * 20) !== tick) {
        tick = Math.floor(t * 20);
        const context = canvas.getContext("2d");
        context.setTransform(1, 0, 0, 1, 0, 0);
        context.imageSmoothingEnabled = false;
        context.clearRect(0, 0, SEAL_SIZE, SEAL_SIZE);
        scene.draw(context, t);
        if (picture) picture.style.translate = scene.push(t) ? `${scene.push(t)}px` : "";
      }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  return { SEAL_SIZE, STEEL, seeded, makeLayer, box, drawMap, drawChips, shakeAt, scene, hold, rattle };
})();
