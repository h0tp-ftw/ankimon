/**
 * Rare sightings: secret animations that a hover can set off, each with a badge.
 * They play even when the player hides sprites, and show only their own Pokémon.
 * Loaded after ankidex.js, whose helpers it uses.
 */

// One roll for each Pokémon that the player points at. Only one can happen.
const SIGHTINGS = [
  { kind: "hooh", odds: 1 / 8888 },
  { kind: "ditto", odds: 1 / 1000 },
  { kind: "mew", odds: 1 / 2000 },
  { kind: "rapidash", odds: 1 / 2000 },
];

function pickSighting(roll) {
  let end = 0;
  const found = SIGHTINGS.find(({ odds }) => roll < (end += odds));
  return found ? found.kind : null;
}

function rollForSighting(element) {
  if (state.sighting) return;
  if (!element || !element.matches(".dex-tile, .discovery-node")) return;
  const kind = pickSighting(Math.random());
  if (kind) playSighting(kind, element);
}

// Each has an idea of its own: one crosses the sky, one copies, one plays with the
// tiles and one runs right through them.
const SCENES = {
  hooh: {
    pokemon: 250,
    before: "Something huge is flying over…",
    after: () => `A rainbow! That was ${foilHtml(250, "Ho-Oh")}!`,
    play: drawRainbow,
  },
  ditto: {
    pokemon: DITTO,
    before: "Hm? Something is off about this one…",
    after: () => `They were all ${foilHtml(DITTO, "Ditto")} the whole time!`,
    play: becomeDitto,
  },
  mew: {
    pokemon: MEW,
    before: "Huh? They're floating…",
    after: () => `${foilHtml(MEW, "Mew")} only wanted to play!`,
    play: floatAround,
  },
  rapidash: {
    pokemon: 10163,
    before: "Do you hear hooves?",
    after: () => `A whole herd of ${foilHtml(10163, "Rapidash")} ran through!`,
    play: stampede,
  },
};
const PONYTA = 10162; // Of the same kind as that Rapidash

async function playSighting(kind, element) {
  if (state.sighting) return;
  state.sighting = kind;
  try {
    const { pokemon, before, after, play } = SCENES[kind];
    const sprite = await loadPicture(getSpritePath(pokemon, "static"));
    if (!sprite) return; // Not downloaded, so it stays a secret for now.
    // The badge comes first, so that closing the window doesn't lose it.
    const badges = await earnBadges(kind);
    const reward =
      badges > 1
        ? `You found ${badges} secret badges! See them in your Profile.`
        : badges
          ? "You found a secret badge! See it in your Profile."
          : "";
    if (kind === "ditto") tell(before, "", element.dataset.id);
    else tell(before, "", ROTOM, "caught");
    // In full color, even if the player hasn't met it
    const reveal = () => {
      tell(after(), reward, pokemon, "caught");
      byId("dialogue-picture").classList.add("visitor");
    };
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) reveal();
    else await play(element, sprite, reveal);
    await pause(2500);
  } finally {
    state.sighting = null;
    showHelp(null);
  }
}

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

function loadPicture(src) {
  return new Promise((done) => {
    const picture = new Image();
    picture.onload = () => done(picture);
    picture.onerror = () => done(null);
    picture.src = src;
  });
}

function earnBadges(kind) {
  const bridge = window.dexBridge;
  if (!bridge) return Promise.resolve(0);
  return new Promise((done) => bridge.recordSighting(kind, done));
}

// Calls draw(seconds) about 20 times a second, and reveal() once.
function animate(seconds, revealAt, reveal, draw) {
  const start = performance.now();
  let tick = -1;
  let isTold = false;
  return new Promise((done) => {
    const frame = (now) => {
      const t = Math.max(0, (now - start) / 1000);
      if (!isTold && t > revealAt) {
        isTold = true;
        reveal();
      }
      if (Math.floor(t * 20) !== tick) {
        tick = Math.floor(t * 20);
        draw(t);
      }
      if (t < seconds) requestAnimationFrame(frame);
      else done();
    };
    requestAnimationFrame(frame);
  });
}

// A canvas over the whole page, with large pixels
function openCanvas(scale) {
  const canvas = document.createElement("canvas");
  canvas.className = "sighting";
  canvas.width = Math.ceil(innerWidth / scale);
  canvas.height = Math.ceil(innerHeight / scale);
  canvas.style.width = `${canvas.width * scale}px`;
  canvas.style.height = `${canvas.height * scale}px`;
  document.body.append(canvas);
  const context = canvas.getContext("2d");
  context.imageSmoothingEnabled = false;
  return { canvas, context, w: canvas.width, h: canvas.height };
}

const typeColors = (...types) => {
  const css = getComputedStyle(document.documentElement);
  return types.map((type) => css.getPropertyValue(`--type-${type}`).trim());
};

// White light wouldn't show on a light page.
const isLightPage = () => document.documentElement.dataset.theme === "light";

// Ho-Oh crosses the page to the left, because its sprite faces that way.
async function drawRainbow(element, sprite, reveal) {
  const seconds = 3.4;
  const band = 4;
  const { canvas, context, w, h } = openCanvas(3);
  const colors = typeColors(
    "fighting", "fire", "electric", "grass", "water", "dragon", "psychic",
  );
  const isLight = isLightPage();
  // One great curve. `p` goes from 0 to 1.
  const flight = (p) => {
    const x = w + 60 - (w + 220) * p;
    return [x, h * 0.44 + h * 0.16 * Math.sin((x / w) * 5.2 + 0.6)];
  };

  // Points along the way, 2 pixels apart, with the direction across it
  const points = [];
  let last = flight(-0.02);
  for (let p = 0; p <= 1; p += 0.0002) {
    const [x, y] = flight(p);
    const step = Math.hypot(x - last[0], y - last[1]);
    if (step < 2) continue;
    points.push({ p, x, y, nx: (last[1] - y) / step, ny: (x - last[0]) / step });
    last = [x, y];
  }

  await animate(seconds + 2.2, seconds * 0.62, reveal, (t) => {
    context.clearRect(0, 0, w, h);
    points.forEach(({ p, x, y, nx, ny }, i) => {
      const age = t - p * seconds; // Since the rainbow got here
      if (age < 0) return;
      const left = 1 - (age - 1.5) / 0.7;
      if (left <= 0) return;
      const grown = Math.min(1, age / 0.18);
      colors.forEach((color, n) => {
        // It falls apart into loose pixels.
        if (left < 1 && ((i * 7 + n * 13) % 17) / 17 > left) return;
        const off = (n - 3) * band * grown;
        context.fillStyle = color;
        context.fillRect(
          Math.round(x - nx * off - band / 2),
          Math.round(y - ny * off - band / 2),
          band + 1,
          band + 1,
        );
      });
    });
    // Light that falls from it
    for (let i = 0; i < 48; i++) {
      const born = (i / 48) * seconds;
      const age = t - born;
      if (age < 0 || age > 1.5) continue;
      const [x, y] = flight(born / seconds);
      context.fillStyle = i % 3 || isLight ? colors[i % 7] : "white";
      context.fillRect(
        Math.round(x + ((i * 37) % 40) - 10 + 3 * Math.sin(age * 6 + i)),
        Math.round(y + 14 + age * 42 + ((i * 13) % 14)),
        2,
        2,
      );
    }
    if (t >= seconds) return;
    const [x, y] = flight(t / seconds);
    const flap = Math.floor(t * 8) % 2;
    context.drawImage(sprite, Math.round(x - 48), Math.round(y - 56 + flap));
  });
  canvas.remove();
}

// What a sighting can move: the tiles on the screen. In the list, whole rows are too
// long to throw around, so only the sprite moves, or the name without sprites.
function getMovables() {
  const isList = state.ui.mode === "collection" && state.ui.viewMode === "list";
  const isHidden = document.body.classList.contains("ankimon-sprites-hidden");
  return getVisibleTiles().map((tile) => {
    const el = isList ? tile.querySelector(isHidden ? ".name" : ".picture") : tile;
    const box = el.getBoundingClientRect();
    const own = getComputedStyle(el).transform; // The map places its tiles with one.
    return {
      el,
      x: box.x + box.width / 2,
      y: box.y + box.height / 2,
      size: Math.max(box.width, box.height),
      move: (x, y, scale = 1) =>
        (el.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px) ${own === "none" ? "" : own} scale(${scale.toFixed(2)})`),
    };
  });
}

// Generations draw only inside their own box, which would cut the tiles off.
function freeTiles(movables, isFree) {
  movables.forEach(({ el }) => {
    const group = el.closest(".dex-group");
    if (group) group.style.contentVisibility = isFree ? "visible" : "";
    el.style.zIndex = isFree ? 2 : "";
    if (!isFree) el.style.transform = "";
  });
}

const clamp = (value) => Math.min(1, Math.max(0, value));
const ease = (value) => value * value * (3 - 2 * value);

// Mew lifts the tiles, lets them swirl around it and puts them all back.
async function floatAround(element, sprite, reveal) {
  const movables = getMovables();
  const area = getListArea().getBoundingClientRect();
  const [cx, cy] = [area.x + area.width / 2, area.y + area.height / 2];
  const scale = 2;
  const { canvas, context, w, h } = openCanvas(scale);
  const [pink, light] = typeColors("psychic", "fairy");
  const [mx, my] = [cx / scale, cy / scale];
  const [startX, startY] = middleOf(element.querySelector(".picture"));
  const far = Math.max(1, ...movables.map(({ x, y }) => Math.hypot(x - startX, y - startY)));
  const arrives = 1.5;
  const leaves = 5.4;
  freeTiles(movables, true);

  await animate(leaves + 1.7, 2.3, reveal, (t) => {
    movables.forEach(({ x, y, size, move }, i) => {
      // They rise around the pointer first, and land in the same order.
      const wait = Math.hypot(x - startX, y - startY) / far;
      const lifted = ease(clamp((t - 0.7 * wait) / 0.5)) * ease(clamp((leaves + 1.5 - 0.5 * (1 - wait) - t) / 0.4));
      const swirling = ease(clamp((t - 1 - 0.5 * wait) / 1.1)) * ease(clamp((leaves + 1 - 0.5 * (1 - wait) - t) / 1.1));
      // The golden angle spreads any number of them evenly.
      const angle = i * 2.4 + 2.1 * Math.max(0, t - 1);
      const reach = 0.72 + 0.28 * ((i * 0.618) % 1);
      const small = Math.min(1, 120 / size);
      const depth = 0.85 + 0.15 * Math.sin(angle);
      const half = (size * small) / 2;
      const toX = cx + (area.width / 2 - half) * reach * Math.cos(angle) - x;
      const toY = cy + (area.height / 2 - half) * reach * Math.sin(angle) - y;
      const bob = lifted * (-12 + 5 * Math.sin(t * 5 + i * 1.7));
      move(swirling * toX, swirling * toY + bob, 1 + swirling * (small * depth - 1));
    });

    context.clearRect(0, 0, w, h);
    const shown = clamp((t - arrives) / 0.3) * clamp((leaves + 1.2 - t) / 0.3);
    if (!shown) return;
    // Rings of psychic power
    for (let n = 0; n < 3; n++) {
      const size = ((t * 0.7 + n / 3) % 1) * 78;
      const dots = Math.round(size * 0.9);
      if (size < 26 || t > leaves + 0.6) continue;
      context.fillStyle = n % 2 ? light : pink;
      for (let i = 0; i < dots; i++) {
        // Fewer of them the further it gets
        if ((i * 7) % 11 > 11 * (1.25 - size / 78)) continue;
        const angle = (i / dots) * 2 * Math.PI + n;
        context.fillRect(Math.round(mx + size * Math.cos(angle)), Math.round(my + size * 0.8 * Math.sin(angle)), 2, 2);
      }
    }
    // It pops in, turns from side to side and giggles.
    const wide = Math.round(96 * shown);
    const tall = Math.round(96 * (shown < 1 ? shown * 1.15 : 1));
    const y = my - 48 + 4 * Math.sin(t * 3.4) + (96 - tall) / 2;
    const isTurned = Math.floor(t * 1.3) % 2;
    context.save();
    context.translate(Math.round(mx), Math.round(y));
    if (isTurned) context.scale(-1, 1);
    context.drawImage(sprite, -wide / 2, 0, wide, tall);
    context.restore();
  });
  freeTiles(movables, false);
  canvas.remove();
}

// The page shakes, and then a herd runs through it. Tiles jump out of the way.
async function stampede(element, sprite, reveal) {
  const ponyta = (await loadPicture(getSpritePath(PONYTA, "static"))) || sprite;
  const movables = getMovables();
  const area = getListArea().getBoundingClientRect();
  const scale = 2;
  const { canvas, context, w, h } = openCanvas(scale);
  const colors = typeColors("fairy", "psychic", "dragon", "ice");
  const rumble = 1.1;
  const speed = w / 1.5; // In pixels a second
  // Where each one runs: how far behind the first, and how far down the list. The last
  // one can't keep up.
  const herd = [
    [0, 0.5], [70, 0.16], [95, 0.86], [160, 0.38], [185, 0.68], [250, 0.08],
    [270, 0.96], [330, 0.52], [395, 0.26], [410, 0.78], [760, 0.6],
  ].map(([behind, down], i, all) => {
    const isLate = i === all.length - 1;
    return {
      behind,
      isLate,
      ground: (area.y + 30 + (area.height - 30) * down) / scale,
      picture: isLate || i % 3 === 2 ? ponyta : sprite,
      beat: i * 0.37,
    };
  });
  herd.sort((a, b) => a.ground - b.ground); // The closest one is drawn last.
  const placeOf = ({ behind }, t) => w + 50 - speed * (t - rumble) + behind;
  const end = rumble + (w + 100 + 760) / speed;
  freeTiles(movables, true);

  await animate(end, rumble + 0.9, reveal, (t) => {
    context.clearRect(0, 0, w, h);
    const shake = t < rumble + 1.6 ? 2.4 * clamp(t / rumble) : 0;
    movables.forEach(({ x, y, move }, i) => {
      // The closer they run past, the higher it jumps.
      const bump = Math.max(
        0,
        ...herd.map((runner) => {
          const aside = Math.abs(placeOf(runner, t) + 10 - x / scale) / 46;
          const above = Math.abs(runner.ground - 22 - y / scale) / 60;
          return 1 - Math.hypot(aside, above);
        }),
      );
      const jitter = Math.floor(t * 20) + i;
      move(shake * ((jitter % 3) - 1), -34 * ease(clamp(bump)) + shake * (((jitter * 7) % 3) - 1));
    });

    herd.forEach((runner) => {
      const x = placeOf(runner, t);
      // Dust from the hooves
      for (let i = 0; i < 30; i++) {
        const born = Math.floor(t * 36 - i) / 36;
        const age = (t - born) / 0.8;
        const from = placeOf(runner, born) + 22;
        if (from > w + 60 || age > 1) continue;
        const size = Math.ceil(7 * (1 - age));
        const seed = Math.abs(Math.round(born * 36)) + runner.behind;
        context.fillStyle = colors[seed % 4];
        context.fillRect(
          Math.round(from + ((seed * 13) % 26)),
          Math.round(runner.ground - 1 - age * 18 - ((seed * 5) % 11)),
          size,
          size,
        );
      }
      if (x < -60 || x > w + 60) return;
      const step = Math.floor((t + runner.beat) * (runner.isLate ? 13 : 9)) % 4;
      const lift = [0, -5, -8, -4][step];
      // The feet of a sprite are about 86 pixels down.
      context.drawImage(runner.picture, Math.round(x - 48), Math.round(runner.ground - 84 + lift));
    });
  });
  freeTiles(movables, false);
  canvas.remove();
}

// It spreads from the one under the pointer to all on the screen. The others change
// at once, and so does anything the player opens, so that nothing gives it away. Then
// they all change back.
async function becomeDitto(element, sprite, reveal) {
  const real = new Map(); // What each picture showed before
  const isDitto = (picture) => picture.getAttribute("src") === sprite.src;
  // Shows this one even while sprites are hidden
  const setVisitor = (picture, isVisitor) =>
    picture.closest(".picture").classList.toggle("visitor", isVisitor);
  const change = (picture) => {
    if (isDitto(picture)) return;
    const name = nameOf(picture);
    real.set(picture, { src: picture.getAttribute("src"), name, html: name?.innerHTML });
    picture.src = sprite.src;
    setVisitor(picture, true);
    if (name) name.innerHTML = loreNameHtml(state.speciesMap[DITTO]);
  };
  const restore = (picture) => {
    setVisitor(picture, false);
    // One that the page has drawn again is right already.
    if (!isDitto(picture)) return;
    const { src, name, html } = real.get(picture);
    picture.setAttribute("src", src);
    if (name) name.innerHTML = html;
  };
  const changeAll = () => getPictures().forEach(change);

  const [startX, startY] = middleOf(element.querySelector(".picture img"));
  // How long the wave takes to reach each one that is on the screen right now
  const spread = () =>
    new Map(
      getVisiblePictures().map((picture) => {
        const [x, y] = middleOf(picture);
        return [picture, 0.9 * Math.hypot(x - startX, y - startY)];
      }),
    );

  const out = spread();
  getPictures().forEach((picture) => out.has(picture) || change(picture));
  setTimeout(reveal, 900 + Math.max(0, ...out.values()));
  await Promise.all(
    Array.from(out, async ([picture, delay]) => {
      await pause(delay && delay + 250);
      await squash(picture, () => change(picture));
    }),
  );

  changeAll();
  const drawnAgain = new MutationObserver(changeAll);
  [byId("pokemon-grid"), byId("discovery-nodes"), byId("detail-panel")].forEach((el) =>
    drawnAgain.observe(el, { childList: true, subtree: true, attributeFilter: ["src"] }),
  );
  await pause(900);
  // Pleased with themselves
  await Promise.all(getVisiblePictures().map((picture) => squash(picture)));
  await pause(500);
  drawnAgain.disconnect();

  const back = spread();
  const longest = Math.max(0, ...back.values());
  await Promise.all(
    Array.from(back, async ([picture, delay]) => {
      await pause(longest - delay);
      await squash(picture, () => restore(picture));
    }),
  );
  getPictures().forEach(restore);
}

function getPictures(area = document) {
  return Array.from(
    area.querySelectorAll(
      ":is(#pokemon-grid, #discovery-nodes, #detail-panel) .picture img",
    ),
  );
}

const getListArea = () =>
  byId(state.ui.mode === "discovery" ? "map-canvas-area" : "pokemon-grid");

function isInView(el, area) {
  const edges = area.getBoundingClientRect();
  const box = el.getBoundingClientRect();
  return box.height > 0 && box.bottom > edges.top && box.top < edges.bottom;
}

function getVisibleTiles() {
  const area = getListArea();
  // Whole generations are skipped first, because measuring a thousand is slow.
  const groups = Array.from(area.querySelectorAll(".dex-group"));
  return (groups.length ? groups.filter((el) => isInView(el, area)) : [area])
    .flatMap((part) => Array.from(part.querySelectorAll(".dex-tile, .discovery-node")))
    .filter((el) => isInView(el, area));
}

function getVisiblePictures() {
  const panel = byId("detail-panel");
  return [
    ...getVisibleTiles().map((tile) => tile.querySelector(".picture img")),
    ...getPictures(panel).filter((el) => isInView(el.closest("button") || el, panel)),
  ];
}

function nameOf(picture) {
  return picture.id === "det-sprite"
    ? byId("det-name")
    : picture.closest(".picture").parentElement.querySelector(".name, .picture + span");
}

// A hidden picture has no place of its own, so use its tile.
function middleOf(picture) {
  let box = picture.closest(".picture").getBoundingClientRect();
  if (!box.width) box = (picture.closest("button") || picture).getBoundingClientRect();
  return [box.x + box.width / 2, box.y + box.height / 2];
}

// Flat, then tall, then itself again. It changes while it is flat.
async function squash(picture, change = () => {}) {
  picture.style.transformOrigin = "50% 75%";
  const shapes = ["1.15, 0.8", "1.3, 0.5", "1.3, 0.5", "0.85, 1.2", "1.1, 0.9"];
  for (let i = 0; i < shapes.length; i++) {
    if (i === 2) change();
    picture.style.transform = `scale(${shapes[i]})`;
    await pause(70);
  }
  picture.style.transform = "";
  picture.style.transformOrigin = "";
}
