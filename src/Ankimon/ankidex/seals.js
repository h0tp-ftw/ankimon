/**
 * Seals: what keeps a Pokémon from being caught, drawn over its picture. A fossil is
 * pressed into rock, and a locked one is held behind chains.
 * Loaded after ankidex.js and sightings.js, whose helpers it uses.
 */

// What happens to a fossil when the player opens it: a different one every day, in
// this order
const FOSSIL_SCENES = ["crack", "meteor", "ghost", "dig", "scan"];

const SEAL_SIZE = 96; // The same grid of pixels as the sprites
const REST = Infinity; // The time at which a scene has long ended

// Artwork, so it looks the same on a dark and a light page.
const STEEL = { dark: "#222b37", low: "#55637a", mid: "#8291a8", high: "#ccd7e6" };
const ROCK = { dark: "#3f3830", low: "#5f564a", mid: "#83786a", high: "#aea292" };
const SOIL = ["#4d3b2a", "#5a4632", "#43331f", "#64503a"];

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

// The shape of a sprite in one color. Sprites are files, so their pixels can be
// drawn but never read.
const shapeOf = (sprite, color) =>
  makeLayer((c) => {
    const { width, height } = sprite;
    c.drawImage(sprite, Math.round(48 - width / 2), Math.round(48 - height / 2));
    c.globalCompositeOperation = "source-in";
    c.fillStyle = color;
    c.fillRect(0, 0, SEAL_SIZE, SEAL_SIZE);
  });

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

// ============================================================
// LOCKED
// ============================================================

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

const SEAL_SCENES = {
  // Two chains whip across it, and a padlock snaps shut.
  chains: {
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
  },

  // ============================================================
  // FOSSIL
  // ============================================================

  // A pickaxe clears the soil from the rock.
  dig: {
    seconds: 2.3,
    hover: 1.75,
    draw(c, t, { rock }) {
      const hits = [[30, 34, 26, 0.35], [66, 58, 30, 0.75], [40, 70, 36, 1.15], [60, 26, 120, 1.55]];
      const last = hits.filter(([, , , at]) => t >= at).pop();
      c.save();
      if (last) c.translate(shakeAt(t, last[3], 0.2, 2), 0);
      c.drawImage(rock, 0, 0);
      if (t < 1.55) {
        const soil = seeded(5);
        for (let y = 8; y < 88; y += 8)
          for (let x = 4; x < 92; x += 8) {
            const color = SOIL[Math.floor(soil() * 4)];
            const isEdge = Math.hypot(x + 4 - 48, y + 4 - 48) > 47;
            const isGone = hits.some(([hx, hy, r, at]) => t >= at && Math.hypot(x + 4 - hx, y + 4 - hy) < r);
            if (isEdge || isGone) continue;
            box(c, color, x, y, 8);
            box(c, SOIL[3], x + 1, y + 1, 2, 1);
          }
      }
      c.restore();
      hits.forEach(([x, y, , at], i) => drawChips(c, t - at, x, y, [...SOIL, ROCK.high], i + 1, 18));
      const next = hits.find(([, , , at]) => t < at + 0.12);
      if (next) drawPickaxe(c, next[0], next[1], t >= next[3] - 0.05);
      drawGlint(c, t - 1.8, 30, 26);
      drawGlint(c, t - 1.95, 66, 58);
    },
  },

  // Light breaks through the cracks, and for a moment it's alive.
  crack: {
    seconds: 2.6,
    hover: 0.9,
    draw(c, t, { rock, id, sprite }) {
      const isAwake = t > 1.15 && t < 1.75;
      const open = t < 0.9 || t > 2.1 ? 0 : Math.round(3 * Math.sin(((t - 0.9) / 1.2) * Math.PI));
      const [warm, bright] = typeColors("fire", "electric");
      const shake = t < 1.1 ? shakeAt(t, 0, 1.4, 2) : 0;
      if (open || isAwake)
        for (let i = 0; i < 4; i++)
          c.drawImage(shapeOf(sprite, i % 2 ? warm : bright), [1, -1, 0, 0][i], [0, 0, 1, -1][i]);
      // Four pieces drift apart and close again.
      [[0, 0], [48, 0], [0, 48], [48, 48]].forEach(([x, y]) =>
        c.drawImage(rock, x, y, 48, 48, x + shake + (x ? open : -open), y + (y ? open : -open), 48, 48),
      );
      if (t > 0.2 && t < 2.1)
        followCracks(id, clamp((t - 0.2) / 0.7), (x, y, n) => box(c, n % 3 ? warm : bright, x, y, 2));
      if (isAwake) c.drawImage(shapeOf(sprite, "white"), 0, Math.floor(t * 10) % 2 ? -2 : 0);
      drawChips(c, t - 0.95, 48, 48, [ROCK.high, ROCK.mid, ROCK.low], 9, 26);
    },
  },

  // The machine that revives fossils scans it and shows what it was.
  scan: {
    seconds: 2.8,
    hover: 0,
    draw(c, t, { rock, sprite }) {
      c.drawImage(rock, 0, 0);
      const [beam, spark] = typeColors("ice", "psychic");
      const rising = 88 - 82 * clamp(t / 1.2);
      const falling = t > 2 ? 6 + 82 * clamp((t - 2) / 0.6) : 0;
      const flickers = t > 1.3 && t < 1.7 && Math.floor(t * 20) % 3 === 0;
      if (!flickers) {
        const ghost = shapeOf(sprite, beam);
        const top = Math.max(rising, falling);
        for (let y = Math.floor(top); y < 88; y += 2)
          c.drawImage(ghost, 0, y, 96, 1, t > 1.2 && y % 14 < 4 ? Math.round(2 * Math.sin(t * 18)) : 0, y, 96, 1);
      }
      const line = t < 1.2 ? rising : falling;
      if (line && t < 2.6) {
        box(c, beam, 0, line - 2, 96, 5);
        box(c, "white", 0, line, 96, 1);
      }
      for (let i = 0; i < 14; i++) {
        const age = (t * 1.1 + i * 0.13) % 1;
        if (t < 0.3 || t > 2.3) continue;
        box(c, i % 3 ? beam : spark, 14 + ((i * 29) % 70), 90 - age * 80, i % 2 ? 2 : 1);
      }
    },
  },

  // Its ghost lifts out of the rock, floats around and sinks back in.
  ghost: {
    seconds: 3.4,
    hover: 0.2,
    draw(c, t, { rock, sprite }) {
      c.drawImage(rock, 0, 0);
      const [cold, warm] = typeColors("ice", "psychic");
      const out = ease(clamp((t - 0.3) / 0.5)) * ease(clamp((3 - t) / 0.5));
      const spotAt = (time) => {
        const turn = Math.max(0, time - 0.6) * 2.9;
        const free = ease(clamp((time - 0.3) / 0.5)) * ease(clamp((3 - time) / 0.5));
        return [free * -9 * Math.sin(turn), free * (-7 + 5 * Math.cos(turn * 2))];
      };
      // The empty dent glows while it's away.
      if (t > 0.1 && t < 3.2) {
        c.globalAlpha = 0.12 + 0.2 * out;
        c.drawImage(shapeOf(sprite, warm), 0, 0);
        c.globalAlpha = 1;
      }
      if (out > 0) {
        const facesRight = Math.cos(Math.max(0, t - 0.6) * 2.9) < 0;
        const draw = (color, time, alpha) => {
          const [x, y] = spotAt(time);
          c.save();
          c.globalAlpha = alpha;
          c.translate(Math.round(48 + x), Math.round(y));
          if (facesRight) c.scale(-1, 1);
          c.drawImage(shapeOf(sprite, color), -48, 0);
          c.restore();
        };
        // It leaves a trail.
        draw(cold, t - 0.26, 0.18 * out);
        draw(cold, t - 0.13, 0.32 * out);
        const isBright = t < 0.55 || t > 2.75;
        draw(isBright ? "white" : cold, t, 0.35 + 0.55 * out);
      }
      for (let i = 0; i < 16; i++) {
        const age = (t * 0.8 + i * 0.137) % 1;
        if (t < 0.5 || t > 2.9 || age > 0.85) continue;
        const [x] = spotAt(t - age * 0.4);
        const size = age < 0.4 ? 2 : 1;
        box(c, i % 4 ? cold : "white", 48 + x + ((i * 37) % 76) - 38 + 3 * Math.sin(age * 9 + i), 80 - age * 66, size);
      }
      if (t > 2.95) drawChips(c, t - 2.95, 48, 52, [cold, "white", ROCK.high], 4, 14);
    },
  },

  // It stands there on an ordinary day, and then a meteor comes down.
  meteor: {
    seconds: 3,
    hover: 0.3,
    draw(c, t, { rock, sprite, id }) {
      const hit = 1.15;
      const [fire, spark] = typeColors("fire", "electric");
      const since = t - hit;
      if (since < 0) {
        for (let i = 0; i < 9; i++)
          if ((Math.floor(t * 5) + i) % 6) box(c, STEEL.low, 8 + ((i * 41) % 80), 10 + ((i * 23) % 34));
        // It hops, and then it sees something.
        const hop = t < 0.6 ? -Math.round(4 * Math.abs(Math.sin(t * 10.5))) : 0;
        box(c, SOIL[1], 6, 82, 84, 6);
        box(c, SOIL[3], 6, 82, 84, 1);
        for (let i = 0; i < 12; i++) box(c, SOIL[2], 9 + ((i * 29) % 78), 84 + (i % 3), 2, 1);
        const shape = shapeOf(sprite, STEEL.mid);
        c.drawImage(shape, 0, 4 + hop);
        if (t > 0.62) {
          box(c, spark, 47, 4, 3, 7);
          box(c, spark, 47, 13, 3, 3);
        }
        const fall = clamp((t - 0.5) / (hit - 0.5));
        if (fall) {
          const far = fall ** 1.3;
          const [x, y] = [104 - 54 * far, -16 + 64 * far];
          for (let i = 0; i < 26; i++) {
            const back = i * 2.1;
            const wide = Math.max(1, 9 - i * 0.32);
            const flicker = ((i * 7 + Math.floor(t * 20) * 3) % 5) - 2;
            box(c, i < 5 ? "white" : i % 3 ? fire : spark, x + back * 0.86 - wide / 2 + flicker * 0.6, y - back - wide / 2, Math.ceil(wide));
          }
          box(c, ROCK.dark, x - 6, y - 5, 12, 11);
          box(c, ROCK.low, x - 5, y - 6, 10, 12);
          box(c, ROCK.mid, x - 4, y - 4, 5, 4);
          box(c, fire, x - 6, y + 4, 11, 2);
        }
        return;
      }
      c.save();
      c.translate(shakeAt(t, hit, 0.6, 4), 0);
      if (since > 0.12) c.drawImage(rock, 0, 0);
      c.restore();
      // A flash, a ring of fire, and smoke that clears from the middle
      if (since < 0.3) {
        const r = Math.min(45, 20 + since * 170);
        for (let y = 0; y < 96; y += 2) {
          const half = Math.sqrt(Math.max(0, r * r - (y - 50) ** 2));
          if (half) box(c, since < 0.18 ? "white" : spark, 48 - half, y, 2 * half, 2);
        }
      }
      const random = seeded(id);
      for (let i = 0; i < 46; i++) {
        const [angle, far, born] = [random() * 6.28, random(), random() * 0.25];
        const age = (since - 0.12 - born) / (0.7 + far * 0.7);
        if (age < 0 || age > 1) continue;
        const r = 8 + far * 26 + age * 30;
        const size = Math.ceil((13 - 4 * far) * (1 - age));
        const color = age < 0.18 ? fire : [ROCK.high, ROCK.mid, ROCK.low, "#9a948c"][i % 4];
        box(c, color, 48 + r * Math.cos(angle) - size / 2, 52 + r * 0.8 * Math.sin(angle) - age * 16 - size / 2, size);
      }
      drawChips(c, since - 0.05, 48, 56, [fire, spark, ROCK.mid, ROCK.high], 21, 30);
      drawChips(c, since - 0.2, 30, 60, [ROCK.mid, ROCK.low], 8, 16);
      drawChips(c, since - 0.2, 66, 60, [ROCK.mid, ROCK.high], 6, 16);
    },
  },
};

// Its point is at the bottom left. Up in the air, it is turned the other way.
const PICKAXE = [
  ".........oooo.......",
  "........owwwwo......",
  "......oohmowwo......",
  "....oohmmo.owwo.....",
  "...ohhmmo...owwo....",
  "..ohhmmo.....owwo...",
  ".ohhmmo......oowwo..",
  ".ohmmo........oowwo.",
  "ohhmo..........oowwo",
  "ohmo............oowo",
  "ohmo.............oo.",
  "omo.................",
  "oo..................",
];
const PICKAXE_KEYS = { o: STEEL.dark, h: STEEL.high, m: STEEL.mid, w: "#c98f52" };
function drawPickaxe(c, x, y, isDown) {
  c.save();
  if (isDown) c.translate(Math.round(x) - 1, Math.round(y) - 12);
  else {
    // A quarter turn back
    c.translate(Math.round(x) + 6, Math.round(y) - 14);
    c.transform(0, -1, 1, 0, 0, 0);
  }
  drawMap(c, PICKAXE, 0, 0, PICKAXE_KEYS);
  c.restore();
}

function drawGlint(c, age, x, y) {
  if (age < 0 || age > 0.35) return;
  const size = age < 0.12 || age > 0.24 ? 2 : 5;
  box(c, "white", x - size, y, 2 * size + 1, 1);
  box(c, "white", x, y - size, 1, 2 * size + 1);
}

// The same cracks for the same Pokémon, from the middle outwards
function followCracks(id, shown, draw) {
  const random = seeded(id);
  for (let i = 0; i < 6; i++) {
    let [x, y] = [48, 48];
    const angle = (i * Math.PI) / 3 + random();
    for (let n = 0; n < 34; n++) {
      const turn = angle + (random() - 0.5) * 1.6;
      [x, y] = [x + 1.3 * Math.cos(turn), y + 1.3 * Math.sin(turn)];
      if (n < 34 * shown) draw(x, y, n);
    }
  }
}

// A rough slab with the shape of the Pokémon pressed into it
function makeRock(id, sprite) {
  return makeLayer((c) => {
    const random = seeded(id);
    const rows = [];
    let [left, right] = [0, 0];
    for (let y = 8; y < 88; y++) {
      if (y % 5 === 0) [left, right] = [random() * 4, random() * 4];
      const half = 43 * (1 - Math.abs((y - 48) / 41) ** 4) ** (1 / 4);
      rows.push([Math.round(48 - half + left), y, Math.round(2 * half - left - right)]);
    }
    rows.forEach(([x, y, width]) => box(c, ROCK.dark, x, y, width, 1));
    rows.slice(1, -1).forEach(([x, y, width]) => box(c, ROCK.mid, x + 1, y, width - 2, 1));
    c.globalCompositeOperation = "source-atop";
    rows.slice(1, 4).forEach(([x, y, width]) => box(c, ROCK.high, x + 1, y, width - 2, 1));
    rows.slice(-5, -1).forEach(([x, y, width]) => box(c, ROCK.low, x + 1, y, width - 2, 1));
    rows.slice(1, -1).forEach(([x, y, width]) => {
      box(c, ROCK.high, x + 1, y, 2, 1);
      box(c, ROCK.low, x + width - 4, y, 3, 1);
    });
    for (let i = 0; i < 70; i++)
      box(c, i % 2 ? ROCK.low : ROCK.high, random() * 96, random() * 96, 1 + Math.round(random()), 1);
    // The light comes from the top left, so the far edge of a dent is bright.
    c.drawImage(shapeOf(sprite, ROCK.high), 2, 2);
    c.drawImage(shapeOf(sprite, ROCK.dark), 0, 0);
    const floor = shapeOf(sprite, ROCK.low);
    c.drawImage(
      makeLayer((d) => {
        d.drawImage(shapeOf(sprite, ROCK.dark), 0, 0);
        d.globalCompositeOperation = "source-atop";
        d.drawImage(floor, 2, 2);
      }),
      0,
      0,
    );
    followCracks(id, 1, (x, y) => box(c, ROCK.dark, x, y));
  });
}

// ============================================================
// DRAWING AND PLAYING
// ============================================================

const sealArt = new Map(); // Fossil -> its sprite and its rock
const playing = new Map(); // Canvas -> what stops it
let chains = null; // The locked ones at rest are all the same.

function getArt(kind, id) {
  if (kind !== "fossil") return {};
  if (!sealArt.has(id))
    sealArt.set(
      id,
      loadPicture(`../user_files/sprites/front_default/${id}.png`).then(
        (sprite) => sprite && { id, sprite, rock: makeRock(Number(id), sprite) },
      ),
    );
  return sealArt.get(id);
}

// A new day goes on from the last one that the player saw. Days away skip nothing.
function getFossilScene() {
  const { fossilScene: last, fossilDay } = state.ui;
  const index = FOSSIL_SCENES.indexOf(last);
  if (index >= 0 && fossilDay === state.today) return last;
  return FOSSIL_SCENES[(index + 1) % FOSSIL_SCENES.length];
}

const getScene = (seal) => SEAL_SCENES[seal === "fossil" ? getFossilScene() : "chains"];

function drawSeal(canvas, t, art, scene) {
  const { seal } = canvas.dataset;
  const context = canvas.getContext("2d");
  context.setTransform(1, 0, 0, 1, 0, 0);
  context.imageSmoothingEnabled = false;
  context.clearRect(0, 0, SEAL_SIZE, SEAL_SIZE);
  // The rock has the Pokémon in it, so the picture itself goes away. Without its
  // sprite, a fossil has no rock.
  const isFossil = seal === "fossil" && !!art;
  canvas.parentElement.classList.toggle("in-rock", isFossil);
  const picture = canvas.parentElement.querySelector("img");
  const push = scene && scene.push ? scene.push(t) : 0;
  if (picture) picture.style.translate = push ? `${push}px` : "";
  if (scene) scene.draw(context, t, art);
  else if (isFossil) context.drawImage(art.rock, 0, 0);
  else if (seal === "locked") {
    chains = chains || makeLayer((c) => SEAL_SCENES.chains.draw(c, REST));
    context.drawImage(chains, 0, 0);
  }
}

async function restSeal(canvas) {
  const { seal, of } = canvas.dataset;
  if (!seal) return drawSeal(canvas, REST, {});
  const art = await getArt(seal, of);
  // Another Pokémon may have taken its place in the meantime.
  if (canvas.dataset.of === of && !playing.has(canvas)) drawSeal(canvas, REST, art);
}

function stopSeal(canvas) {
  playing.delete(canvas);
  restSeal(canvas);
}

// From the start, or only the short part for a tile under the pointer
async function playSeal(canvas, isShort = false) {
  const { seal, of } = canvas.dataset;
  if (!seal || matchMedia("(prefers-reduced-motion: reduce)").matches) return stopSeal(canvas);
  const run = {};
  playing.set(canvas, run);
  const art = await getArt(seal, of);
  if (!art) return stopSeal(canvas);
  const scene = getScene(seal);
  const { seconds, hover } = scene;
  if (seal === "fossil")
    Object.assign(state.ui, { fossilScene: getFossilScene(), fossilDay: state.today });
  const start = performance.now() - (isShort ? hover * 1000 : 0);
  let tick = -1;
  const frame = (now) => {
    if (playing.get(canvas) !== run) return;
    if (!canvas.isConnected) return playing.delete(canvas);
    const t = Math.max(0, (now - start) / 1000);
    if (t >= seconds) return stopSeal(canvas);
    if (Math.floor(t * 20) !== tick) {
      tick = Math.floor(t * 20);
      drawSeal(canvas, t, art, scene);
    }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

// A new player has more than a hundred, so each one waits until it is on the screen.
const sealWatcher = new IntersectionObserver(
  (entries) =>
    entries.forEach(({ target, isIntersecting }) => {
      if (!isIntersecting) return;
      sealWatcher.unobserve(target);
      restSeal(target);
    }),
  { rootMargin: "200px" },
);

function drawSeals(area = document) {
  area.querySelectorAll(".seal").forEach((canvas) => sealWatcher.observe(canvas));
}

// Click the large picture to see it again.
byId("det-picture").addEventListener("click", () => playSeal(byId("det-seal-art")));

// Only the tile that the player is on moves.
let livelySeal = null;
function playTileSeal(element) {
  const canvas = element && element.matches(".dex-tile") ? element.querySelector(".seal") : null;
  if (canvas === livelySeal) return;
  if (livelySeal && playing.has(livelySeal)) stopSeal(livelySeal);
  livelySeal = canvas;
  if (canvas) playSeal(canvas, true);
}
