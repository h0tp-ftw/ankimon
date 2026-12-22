/**
 * Rare sightings: secret animations that a hover can set off, each with a badge.
 * Loaded after ankidex.js, whose helpers it uses.
 */

// One roll for each Pokémon that the player points at. Only one can happen.
const SIGHTINGS = [
  { kind: "hooh", odds: 1 / 8888 },
  { kind: "ditto", odds: 1 / 1000 },
  { kind: "mew", odds: 1 / 2000 },
  { kind: "rapidash", odds: 1 / 2000 },
];

// They all fly to the left, because their sprites face that way.
const RAINBOWS = {
  hooh: {
    pokemon: 250,
    before: "Something huge is flying over…",
    after: "A rainbow! That was Ho-Oh!",
  },
  mew: {
    pokemon: 151,
    before: "Something small is zooming around…",
    after: "Mew drew you a rainbow!",
  },
  rapidash: {
    pokemon: 10163,
    before: "Do you hear hooves?",
    after: "Rapidash ran right over the rainbow!",
  },
};
const RAINBOW_TYPES = ["fighting", "fire", "electric", "grass", "water", "dragon", "psychic"];

function pickSighting(roll) {
  let end = 0;
  const found = SIGHTINGS.find(({ odds }) => roll < (end += odds));
  return found ? found.kind : null;
}

function rollForSighting(element) {
  if (state.sighting || document.body.classList.contains("ankimon-sprites-hidden"))
    return;
  if (!element || !element.matches(".dex-tile, .discovery-node")) return;
  const kind = pickSighting(Math.random());
  if (kind) playSighting(kind, element);
}

async function playSighting(kind, element) {
  if (state.sighting) return;
  state.sighting = kind;
  try {
    const { pokemon, before, after } = RAINBOWS[kind] || {
      pokemon: DITTO,
      before: "Hm? Something is off about this one…",
      after: "They were all Ditto the whole time!",
    };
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
    const reveal = () => tell(after, reward, pokemon, "caught");
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) reveal();
    else if (kind === "ditto") await becomeDitto(element, sprite, reveal);
    else await drawRainbow(kind, sprite, reveal);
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

// Ho-Oh crosses the page in one great curve, Mew loops, and Rapidash runs over an
// arch. `p` goes from 0 to 1.
const FLIGHTS = {
  hooh: {
    seconds: 3.4,
    band: 4,
    at: (p, w, h) => {
      const x = w + 60 - (w + 220) * p;
      return [x, h * 0.44 + h * 0.16 * Math.sin((x / w) * 5.2 + 0.6)];
    },
    sprite: [0, -8],
  },
  mew: {
    seconds: 4.4,
    band: 2,
    at: (p, w, h) => {
      const loops = Math.max(2, Math.round(w / 150));
      const size = Math.min(48, h * 0.17);
      const turn = 2 * Math.PI * loops * p;
      return [
        w + 60 - (w + 160) * p - size * Math.sin(turn),
        h * 0.42 + size * Math.cos(turn),
      ];
    },
    sprite: [0, 0],
  },
  rapidash: {
    seconds: 4,
    band: 4,
    // The bridge builds itself in front of the hooves and stays until the end.
    ahead: 0.1,
    at: (p, w, h) => [
      w + 60 - (w + 160) * p,
      h * 0.8 - h * 0.46 * Math.sin(Math.PI * Math.min(1, Math.max(0, p))),
    ],
    sprite: [0, -50],
    gallops: true,
  },
};

// Drawn in 3px pixels, about 20 times a second
async function drawRainbow(kind, sprite, reveal) {
  const flight = FLIGHTS[kind];
  const { seconds, band, ahead = 0 } = flight;
  const scale = 3;
  const canvas = document.createElement("canvas");
  canvas.className = "sighting";
  canvas.width = Math.ceil(innerWidth / scale);
  canvas.height = Math.ceil(innerHeight / scale);
  canvas.style.width = `${canvas.width * scale}px`;
  canvas.style.height = `${canvas.height * scale}px`;
  document.body.append(canvas);
  const context = canvas.getContext("2d");
  const { width: w, height: h } = canvas;
  const css = getComputedStyle(document.documentElement);
  const colors = RAINBOW_TYPES.map((type) =>
    css.getPropertyValue(`--type-${type}`).trim(),
  );
  // White light wouldn't show on a light page.
  const isLight = document.documentElement.dataset.theme === "light";

  // Points along the way, 2 pixels apart, with the direction across it
  const points = [];
  let last = flight.at(-0.02, w, h);
  for (let p = 0; p <= 1; p += 0.0002) {
    const [x, y] = flight.at(p, w, h);
    const step = Math.hypot(x - last[0], y - last[1]);
    if (step < 2) continue;
    points.push({ p, x, y, nx: (last[1] - y) / step, ny: (x - last[0]) / step });
    last = [x, y];
  }

  const draw = (t) => {
    context.clearRect(0, 0, w, h);
    points.forEach(({ p, x, y, nx, ny }, i) => {
      const age = t - (p - ahead) * seconds; // Since the rainbow got here
      if (age < 0) return;
      const crumbling = ahead ? t - seconds - p * 0.6 : age - 1.5;
      const left = 1 - crumbling / 0.7;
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
      const [x, y] = flight.at(born / seconds, w, h);
      context.fillStyle = i % 3 || isLight ? colors[i % 7] : "white";
      context.fillRect(
        Math.round(x + ((i * 37) % 40) - 10 + 3 * Math.sin(age * 6 + i)),
        Math.round(y + 14 + age * 42 + ((i * 13) % 14)),
        2,
        2,
      );
    }
    if (t < seconds) {
      const [x, y] = flight.at(t / seconds, w, h);
      const beat = Math.floor(t * 8) % 4;
      const lift = flight.gallops ? [0, -5, -7, -3][beat] : beat % 2;
      context.drawImage(
        sprite,
        Math.round(x + flight.sprite[0] - 48),
        Math.round(y + flight.sprite[1] - 48 + lift),
      );
    }
  };

  context.imageSmoothingEnabled = false;
  const start = performance.now();
  let tick = -1;
  let isTold = false;
  await new Promise((done) => {
    const frame = (now) => {
      const t = (now - start) / 1000;
      if (!isTold && t > seconds * 0.62) {
        isTold = true;
        reveal();
      }
      if (Math.floor(t * 20) !== tick) {
        tick = Math.floor(t * 20);
        draw(t);
      }
      if (t < seconds + 2.2) requestAnimationFrame(frame);
      else done();
    };
    requestAnimationFrame(frame);
  });
  canvas.remove();
}

// It spreads from the one under the pointer to all on the screen. The others change
// at once, and so does anything the player opens, so that nothing gives it away. Then
// they all change back.
async function becomeDitto(element, sprite, reveal) {
  const real = new Map(); // What each picture showed before
  const isDitto = (picture) => picture.getAttribute("src") === sprite.src;
  const change = (picture) => {
    if (isDitto(picture)) return;
    const name = nameOf(picture);
    real.set(picture, { src: picture.getAttribute("src"), name, html: name?.innerHTML });
    picture.src = sprite.src;
    if (name) name.textContent = state.speciesMap[DITTO].name;
  };
  const restore = (picture) => {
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

function getVisiblePictures() {
  const list = state.ui.mode === "discovery" ? "map-canvas-area" : "pokemon-grid";
  return [byId(list), byId("detail-panel")].flatMap((area) => {
    const edges = area.getBoundingClientRect();
    const isIn = (el) => {
      const box = el.getBoundingClientRect();
      return box.height > 0 && box.bottom > edges.top && box.top < edges.bottom;
    };
    // Whole generations are skipped first, because measuring a thousand is slow.
    const groups = Array.from(area.querySelectorAll(".dex-group"));
    return (groups.length ? groups.filter(isIn) : [area])
      .flatMap((part) => getPictures(part))
      .filter((picture) => isIn(picture.closest("button") || picture));
  });
}

// The empty panel has a picture without a name.
function nameOf(picture) {
  return picture.id === "det-sprite"
    ? byId("det-name")
    : picture.closest(".picture").parentElement.querySelector(".name, .picture + span");
}

function middleOf(picture) {
  const box = picture.closest(".picture").getBoundingClientRect();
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
