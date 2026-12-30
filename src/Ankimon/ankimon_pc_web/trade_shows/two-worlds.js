// Two worlds: each Pokémon stands on a small planet of its own, one with a house and one with a tower. Mine says
// goodbye to its house, and both jump. Before a golden sun they float face to face, turn half around each other, as
// the planets do around the sun, and land where the other one came from. The old friend's new planet goes on its way
// up into the sky. Mine grows into a meadow in the evening sun, its house opens its door, and the flowers open too.
(() => {
    'use strict';

    const LENGTH = 6950;
    // When each part begins, in milliseconds. My Pokémon jumps first, and lands last. Then its new planet goes on its
    // way, and only when that is done, the old one grows.
    const [LOOK, LEAP, REPLY, MEET, TOUCH, WALTZ, SWAPPED, DOWN, LAND, AFTER, PART, PARTED, GROW, THERE] = [240, 1480, 1550, 2430, 2520, 3380, 4180, 4200, 4860, 4940, 5020, 5520, 5440, 6560];
    const WELCOME = THERE - 260;  // The light in the house goes on again, its door opens, and the flowers do too.

    const NIGHT = {
        sky: ['#04060d', '#060b15', '#091320', '#0c1c2b'], cloud: ['#0a1a26', '#0e2833', '#143a42'], stars: ['#3f5a6c', '#9fc0c4', '#fff4d8'],
        halo: ['#15171b', '#2a221e', '#4a3220', '#784a24', '#b06c2a', '#de9a3c', '#ffc55e'], sun: ['#ffd46c', '#ffe597', '#fff7d8'],
        dark: '#0b1019', warm: '#ffe7a3', shadow: '#0d1d33', wine: '#5c1330', behind: [0.74, 0.63, 0.68], wall: '#f7e3c0', orbit: '#6b5a3c', rock: ['#2b3a44', '#637a80', '#ffe0a6'], moon: ['#3d5560', '#a5bdba', '#fff3d6'], rim: '#ffdf8e',
    };
    const DAY = {
        sky: ['#6fb4c8', '#8fcad2', '#b0dcd8', '#cdeadb'], cloud: ['#9fd3d4', '#bfe3da', '#dcf1e2'], stars: ['#c4e6e4', '#f2fbf2', '#ffffff'],
        halo: ['#d6ebd6', '#e6efcd', '#f5efc0', '#ffe8ac', '#ffdc94', '#ffce7a', '#ffc265'], sun: ['#ffe08a', '#fff0b8', '#fffbe8'],
        dark: '#33464f', warm: '#fff4c4', shadow: '#2f6a80', wine: '#b03a55', behind: [0.78, 0.72, 0.82], wall: '#fff6e2', orbit: '#f6fbe9', rock: ['#6f97a0', '#b9d6d2', '#fff5da'], moon: ['#8bb9c0', '#dcefe6', '#fffdf2'], rim: '#fff3c0',
    };
    // What grows on a planet and its color, what falls or rises there and its color
    const NATURE = {
        normal: ['round', '#6fbf62', 'drift', '#f3e6b4'], fire: ['round', '#2fa392', 'rise', '#ffd45e'], water: ['round', '#ff8f88', 'fall', '#c9ecff'],
        grass: ['round', '#ff9fc4', 'drift', '#ffc9de'], electric: ['pine', '#3fa06f', 'rise', '#fff7a8'], ice: ['pine', '#3f9fb8', 'drift', '#ffffff'],
        fighting: ['round', '#f0b24a', 'drift', '#ffd98a'], poison: ['mushroom', '#ffa24a', 'rise', '#d7f58a'], ground: ['cactus', '#5fb364', 'drift', '#ffe9b0'],
        flying: ['round', '#ffb3d2', 'drift', '#ffffff'], psychic: ['mushroom', '#8d7bf2', 'rise', '#ffd3ec'], bug: ['mushroom', '#ff7a5c', 'drift', '#e8ff9a'],
        rock: ['crystal', '#79d3d8', 'drift', '#f0dfae'], ghost: ['pine', '#4fc4ae', 'rise', '#b8f0ff'], dragon: ['crystal', '#ff9a62', 'rise', '#bcd0ff'],
        dark: ['pine', '#b2557f', 'rise', '#ff9fb0'], steel: ['crystal', '#7fe0e6', 'fall', '#e6f3ff'], fairy: ['round', '#fff0f7', 'drift', '#ffd0e8'],
    };
    // Around a planet: what, its angle from the top, how far from the Pokémon in the end, its size
    const MINE = [['hill', -1.5, -92, 1.2], ['hill', 0.62, 62, 0.85], ['house', -0.86, -21, 1.1], ['plant', -1.42, -54, 1.15], ['plant', -2.02, -76, 0.75], ['plant', 0.92, 28, 0.75], ['plant', 1.32, 50, 1.2], ['plant', 1.95, 104, 0.85], ['plant', 2.5, 126, 1.15], ['plant', -2.7, -150, 0.95], ['plant', 3.05, 184, 0.9]];
    const THEIRS = [['hill', 0.7, 0, 1], ['tower', -0.8, 0, 1.05], ['plant', 1.05, 0, 0.95], ['plant', -1.6, 0, 1.15], ['plant', -2.3, 0, 0.85], ['plant', 1.75, 0, 1], ['plant', 2.5, 0, 0.9]];
    const [PATCH, RIM, WALL, FLOOR, SHORE, POND, GLINT, VERGE, PATH, GLOW] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], SHADE = 11;  // What there is on the ground

    const PETALS = [['   22', ' 2221', '2211 ', '110  '], ['  222 ', '222111', ' 100  '], ['22   ', '2221 ', ' 2111', '   10'], ['  2', '21 ', '1  '], ['221', ' 1 ']];  // 0 is dark, 2 is light
    const FLOWERS = [[' 2 2 ', '22122', ' 1o1 ', '11011', ' 1 1 '], [' 22 22 ', '2221222', '221o122', '  ooo  ', '111o111', '1110111', ' 11 11 ']];  // o is the heart
    const GAP = 5;  // So many cells are between the two when they are closest.
    // The low hills of the large planet, one before the other: how far below the horizon, and how each of them waves
    const HILLS = [[12, 5, 41, 0.4], [27, 8, 58, 2.6], [47, 9, 47, 4.4], [72, 12, 66, 1.2], [104, 14, 74, 3], [999, 0, 1, 0]];
    const sine = (k) => 0.5 - 0.5 * Math.cos(Math.PI * k);  // Starts and stops softly
    const wave = (t, from, to) => Math.sin(Math.PI * Math.min(1, Math.max(0, (t - from) / (to - from))));  // Up and down again
    const ring = (t, since, slow, fast) => (t < since ? 0 : Math.exp(-(t - since) / slow) * Math.sin((t - since) / fast));  // Swings out
    const hash = (n) => { const x = Math.sin(n * 127.1 + 3.7) * 43758.5453; return x - Math.floor(x); };  // Always the same for the same n

    // Everything but the Pokémon is worked out cell by cell in here, so that it has whole pixels at every
    // size and angle: my planet grows to six times its size, and no picture could be stretched that far.
    function makePen(stage, W, H) {
        const {dither} = stage, picture = stage.context(stage.canvas(1, 1)).createImageData(W, H), cells = new Uint32Array(picture.data.buffer);
        const grid = Float32Array.from([...Array(16).keys()], (i) => dither(i & 3, i >> 2));
        const row = (from, to, y, color) => { if (y >= 0 && y < H && to >= 0 && from < W) cells.fill(color, y * W + Math.max(0, from), y * W + Math.min(W - 1, to) + 1); };
        const pen = {
            W, H, picture, cells, grid, row,
            dot(x, y, color, size = 1) { for (let i = 0; i < size; i += 1) row(Math.round(x), Math.round(x) + size - 1, Math.round(y) + i, color); },
            // A round thing. `ramp` is dark, middle and light, and the light comes from lx, ly.
            blob(x, y, r, ramp, lx = 0, ly = 0) {
                pen.disc(x, y, r, ramp[0]);
                pen.disc(x + lx * r * 0.2, y + ly * r * 0.2, r * 0.8, ramp[1]);
                if (r > 1.2) pen.disc(x + lx * r * 0.42, y + ly * r * 0.42, r * 0.42, ramp[2]);
            },
            disc(x, y, r, color) { for (let cy = Math.ceil(y - r); cy <= y + r; cy += 1) { const half = Math.sqrt(r * r - (cy - y) ** 2); row(Math.ceil(x - half), Math.floor(x + half), cy, color); } },
            line(x, y, tox, toy, color) {
                const steps = Math.max(1, Math.round(Math.max(Math.abs(tox - x), Math.abs(toy - y))));
                for (let i = 0; i <= steps; i += 1) { const [cx, cy] = [Math.round(x + ((tox - x) * i) / steps), Math.round(y + ((toy - y) * i) / steps)]; row(cx, cx, cy, color); }
            },
            shape(points, color, line) {
                const ys = points.map(([, y]) => y);
                for (let y = Math.max(0, Math.ceil(Math.min(...ys))); y <= Math.min(H - 1, Math.max(...ys)); y += 1) {
                    const cuts = [];
                    points.forEach(([ax, ay], i) => {
                        const [bx, by] = points[(i + 1) % points.length];
                        if ((ay <= y) !== (by <= y)) cuts.push(ax + ((y - ay) * (bx - ax)) / (by - ay));
                    });
                    cuts.sort((a, b) => a - b);
                    for (let i = 0; i + 1 < cuts.length; i += 2) row(Math.round(cuts[i]), Math.round(cuts[i + 1]), y, color);
                }
                if (line) points.forEach(([x, y], i) => pen.line(x, y, ...points[(i + 1) % points.length], line));
            },
        };
        return pen;
    }

    // ---------------- The planets ----------------
    // Where something at an angle of the small planet is. When the planet grows, everything rolls out
    // over the wide horizon, to `end` cells from the top.
    function place(planet, at, end = 0, above = 0) {
        const angle = planet.grow ? (at * planet.from * (1 - planet.grow) + end * planet.grow) / planet.r : at;
        const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
        return {x: planet.x + sin * (planet.r + above) * planet.wide, y: planet.y - cos * (planet.r + above) * planet.tall, sin, cos, angle};
    }

    function drawPlanet(pen, planet, look, time) {
        const {cells, grid, W, H} = pen, round = {...planet, wide: 1, tall: 1}, {x, y, r, lx, ly, grow} = planet, thick = (r < 20 ? 1.5 : 2.4) + 2.2 * grow;
        const air = 3 + 6 * grow, far = air / r, mask = new Uint8Array(W), shaded = new Uint8Array(W), [ox, oy] = [x & 3, Math.round(y - r) & 3];  // The dots stay in place on the planet.
        // Seen from the side, a round thing on the ground is flat, the more the closer it is to the edge.
        const cast = (planet.shade || 0) * grow, spots = [...look.spots, [0, 0, 0, SHADE, cast * 0.08, 1.5, cast * 0.46], [0, 0, 0, SHADE, cast * 0.4, 4, cast * 0.4]].filter(([, , size, kind]) => (kind === GLOW ? planet.open > 0 : size || grow)).map(([at, deep, size, kind, end = at * planet.spread, below = deep * 95, full = size * 100]) => {
            const ripple = kind === GLINT ? Math.sin(time / 800 + below * 9) * grow * 2.4 : 0, wide = kind === GLOW ? full * planet.open : full, spot = place(round, at, end + ripple, -deep * r * (1 - grow) - below * grow), across = size * r * (1 - grow) + wide * grow;
            const down = across * (Math.sqrt(Math.max(0.12, 1 - (1 - deep) ** 2)) * (1 - grow) + (kind === GLINT ? 0.13 : kind === SHADE ? 0.22 : 0.3) * grow), [aa, bb] = [1 / across ** 2, 1 / down ** 2];
            return [spot.x, spot.y, spot.cos ** 2 * aa + spot.sin ** 2 * bb, spot.sin * spot.cos * (aa - bb), spot.sin ** 2 * aa + spot.cos ** 2 * bb, kind];
        });
        // On the wide horizon, one low hill lies behind the other: light on top, darker down to the next one.
        const slope = (cx, deep) => {
            const along = cx - x, blade = look.fringe[(cx + 640) & 63];
            let [i, top, next] = [0, -9, 0];
            for (; i < HILLS.length; i += 1) {
                const [low, wave, wide, start] = HILLS[i];
                next = low + wave * Math.sin(along / wide + start) + wave * 0.35 * Math.sin(along / 9 + i) - blade * (1.2 + i * 0.5);
                if (deep < next) break;
                top = next;
            }
            const down = deep - top;
            return 3.9 - i * 0.36 - 1.5 * Math.min(1, down / (15 + i * 7)) + (i && down < 1.6 ? 1.1 : 0) + (along / r) * lx * 1.7 - (next - deep < 2 ? 0.5 : 0);
        };
        const column = (at) => Math.max(0, Math.round(x + (at - x) * planet.wide));  // It is flatter for a moment when somebody lands on it.
        for (let cy = Math.max(0, Math.floor(y - (r + air) * planet.tall)); cy <= Math.min(H - 1, y + (r + air) * planet.tall); cy += 1) {
            const ny = (cy - y) / (r * planet.tall), wide = (1 + far) ** 2 - ny * ny;
            if (wide <= 0) continue;
            const half = Math.sqrt(wide) * r * planet.wide;
            mask.fill(0);
            shaded.fill(0);
            for (const [sx, sy, a, b, c, kind] of spots) {
                const dy = y + ny * r - sy, part = (b * dy) ** 2 - a * (c * dy * dy - 1);
                if (part > 0) (kind === SHADE ? shaded : mask).fill(kind, column((-b * dy - Math.sqrt(part)) / a + sx), column((-b * dy + Math.sqrt(part)) / a + sx));
            }
            for (let cx = Math.max(0, Math.ceil(x - half)), to = Math.min(W - 1, x + half); cx <= to; cx += 1) {
                const nx = (cx - x) / (r * planet.wide), all = nx * nx + ny * ny, dots = grid[((cy - oy) & 3) * 4 + ((cx - ox) & 3)], edge = nx * lx + ny * ly;
                if (all > 1) {  // The air around it
                    if ((1 - (Math.sqrt(all) - 1) / far) ** 1.4 * (0.42 + 0.34 * edge) > dots) cells[cy * W + cx] = look.air;
                    continue;
                }
                const deep = (1 - Math.sqrt(all)) * r;
                if (deep < 1.2 + 0.7 * grow) { cells[cy * W + cx] = grow > 0.4 && 1.2 - Math.abs(cx - planet.sun) / (W * 0.45) > dots ? look.dawn : edge > 0.12 - grow ? look.ground[5] : look.ground[0]; continue; }
                let tone = 2.3 + 1.7 * edge + 1.05 * Math.sqrt(1 - all), kind = mask[cx];
                if (grow) tone += (slope(cx, deep) - tone) * grow;
                if (deep < thick * 2.2) {  // The grass has a fringe that hangs over the edge.
                    const fringe = thick * look.fringe[Math.round((Math.atan2(nx, -ny) * r) / (1.6 + grow) + 6400) % 64];
                    if (kind < PATH && deep < fringe) { tone += 1.1; kind = 0; } else if (kind < PATH && deep < fringe + 1.2) tone -= 0.9;
                }
                if (planet.ringed) {  // The shadow of the ring
                    const u = (cx - x) * planet.cos + (cy - y - 5) * planet.sin, v = (cy - y - 5) * planet.cos - (cx - x) * planet.sin, at = v > 0 ? (u / 1.78) ** 2 + (v / 0.45) ** 2 : 0;
                    if (at > 0.5 * r * r && at < r * r) tone -= 1.2;
                }
                tone += [0, -0.85, 1.1, -1.7, -0.55, 0, 0, 0, -0.8, 0.5, 9][kind] - (shaded[cx] ? 1.25 * grow : 0);
                tone = Math.min(4.4, Math.max(1, tone));
                const step = Math.floor(tone), full = (tone - step - 0.5) * 2.4 + 0.5 > dots ? step + 1 : step;
                cells[cy * W + cx] = kind === SHORE || kind === PATH ? look.sand[full] : kind === POND ? look.pond[Math.min(4, full)] : kind === GLINT ? look.pond[5] : kind === GLOW ? look.glow : look.ground[full];
            }
        }
        for (const [at, size, end, near] of look.tufts) {  // Grass on the horizon, three blades each
            if (near ? grow < 0.35 : r < 30) continue;
            const foot = place(planet, at, end * planet.spread, -0.5), long = size * (1 + 0.8 * grow), lean = grow * Math.sin(time / 700 + at * 9) * 0.8, color = foot.sin * lx - foot.cos * ly > 0.1 - grow ? look.ground[5] : look.ground[2];
            for (const side of [-1, 0, 1]) pen.line(foot.x + side * foot.cos, foot.y + side * foot.sin, foot.x + side * foot.cos * 2 + (foot.sin + lean * foot.cos) * long * (side ? 0.7 : 1), foot.y + side * foot.sin * 2 - foot.cos * long * (side ? 0.7 : 1), color);
        }
        for (const [n, {at, deep, end, below, size, color, grass}] of look.flowers.entries()) {
            const sprout = Math.min(1, (grow - 0.74) / 0.22);
            if (sprout < 0.1) {  // From far away, they are only dots.
                if (n % 5 === 0 && r > 30 && grow < 0.2) { const {x: fx, y: fy} = place(planet, at, 0, -deep * r); pen.line(fx, fy, fx + (n % 2), fy, n % 2 ? look.ground[2] : look.petal[2]); }
                continue;
            }
            const {x: fx, y: fy} = place(planet, at, end, -deep * r * (1 - grow) - below * grow);
            if (grass) for (const side of [-1, 0, 1]) pen.line(fx + side, fy, fx + side * 2.2 + Math.sin(time / 800 + n) * 0.7, fy - (side ? 0.8 : 1.3) * (1.5 + size) * sprout, side < 0 ? look.blade[2] : look.blade[1]);
            else drawFlower(pen, fx, fy, size * sprout, Math.min(1, Math.max(0, (planet.awake - Math.abs(end) * 3.2) / 260)), look, color, Math.sin(time / 760 + n * 1.3) * 0.5);
        }
        if (planet.shade) {  // Under the Pokémon
            const wide = planet.shade * 0.4 * (1 - grow);
            for (let i = -Math.round(wide); i <= wide; i += 1) for (let j = 0; j < 4; j += 1) {
                const spot = place({...planet, grow: 0}, i / r, 0, -0.6 - j), [cx, cy] = [Math.round(spot.x), Math.round(spot.y)];
                if ((i / wide) ** 2 + (j / 4) ** 2 < 1 && grid[((cy - oy) & 3) * 4 + ((cx - ox) & 3)] < 0.72) pen.dot(cx, cy, look.ground[1]);
            }
        }
    }

    // A flower on its stem: a bud first, and then it opens.
    function drawFlower(pen, x, y, size, open, look, color, lean) {
        const high = 2 + size * 1.7, [tx, ty] = [x + lean * size, y - high], ramp = look.blossoms[color];
        pen.line(x, y, tx, ty, look.blade[1]);
        if (size > 1.6) { pen.line(x, y - 1, x + 2, y - 2.4, look.blade[2]); pen.line(x, y - 1, x - 2, y - 2, look.blade[1]); }
        if (open < 0.3) { pen.dot(tx, ty, ramp[1]); return; }
        if (size < 1.6 || open < 0.6) { pen.line(tx - 1, ty, tx + 1, ty, ramp[1]); pen.line(tx, ty - 1, tx, ty + 1, ramp[2]); pen.dot(tx, ty, look.heart); return; }
        const shape = FLOWERS[size < 2.7 ? 0 : 1], half = shape.length >> 1;
        shape.forEach((row, down) => [...row].forEach((part, i) => { if (part !== ' ') pen.dot(Math.round(tx) + i - half, Math.round(ty) + down - half, part === 'o' ? look.heart : ramp[Number(part)]); }));
    }

    // A fence of wood along the horizon. Its posts stand on the planet, so they are close together on a small one.
    function drawFence(pen, planet, look) {
        const s = planet.size * 0.92, posts = look.fence.map(([at, end]) => place(planet, at, end, -1));
        const spot = ({x, y, sin, cos}, a, b) => [x + (cos * a + sin * b) * s, y + (sin * a - cos * b) * s];
        for (const high of [2.6, 5.6]) posts.forEach((post, i) => {
            if (!i) return;
            const [ax, ay] = spot(posts[i - 1], 0, high), [bx, by] = spot(post, 0, high);
            for (const [off, color] of [[-1, look.line], [0, look.wall[1]], [1, look.wall[0]], [2, look.line]]) if (s > 1.15 || off === 0 || off === 1) pen.line(ax, ay + off, bx, by + off, color);
        });
        for (const post of posts) pen.shape([[-1.2, -1], [-1.2, 7.4], [0, 9], [1.2, 7.4], [1.2, -1]].map(([a, b]) => spot(post, a, b)), look.wall[1], s > 1.15 && look.line);
    }

    // The ring, half of it before the planet and half behind it
    function drawRing(pen, planet, look, front) {
        const {cells, W, H} = pen, {x, y, r, lx, ly, sin, cos} = planet, [a, b] = [r * 1.78, r * 0.45];
        const tall = Math.hypot(a * sin, b * cos), wide = Math.hypot(a * cos, b * sin);
        for (let cy = Math.max(0, Math.ceil(y - tall)); cy <= Math.min(H - 1, y + tall); cy += 1) {
            for (let cx = Math.max(0, Math.ceil(x - wide)); cx <= Math.min(W - 1, x + wide); cx += 1) {
                const u = (cx - x) * cos + (cy - y) * sin, v = (cy - y) * cos - (cx - x) * sin;
                if ((v > 0) !== front) continue;
                const far = Math.sqrt((u / a) ** 2 + (v / b) ** 2);
                if (far > 1 || far < 0.7) continue;
                const hidden = !front && (cx - x) * lx + (cy - y) * ly < 0 && Math.abs((cx - x) * ly - (cy - y) * lx) < r;  // In the shadow of the planet
                cells[cy * W + cx] = look.ring[hidden ? 0 : far > 0.86 ? 2 : far > 0.79 ? 0 : 1];
            }
        }
    }

    // A thing on a planet, drawn in its own frame: a goes to its right and b up, away from the planet.
    function drawThing(pen, planet, look, [kind, at, end, size], bend, hop, time) {
        const {lx, ly, grow} = planet, s = planet.size * size, foot = place(planet, at, end, hop - 1.5);
        if (foot.y - 40 * s > pen.H || foot.x < -40 * s || foot.x > pen.W + 40 * s) return;
        const lean = foot.angle * (kind === 'house' ? 1 - grow : 1), [sin, cos] = [Math.sin(lean), Math.cos(lean)];
        const spot = (a, b) => { const over = a + bend * (b / 12) ** 2 * 2.4; return [foot.x + (cos * over + sin * b) * s, foot.y + (sin * over - cos * b) * s]; };
        const shape = (points, color, line = s > 0.62 && look.line) => pen.shape(points.map(([a, b]) => spot(a, b)), color, line);  // Small ones would be nothing but outline.
        const blobs = (list, ramp) => {
            for (const [a, b, r] of list) pen.disc(...spot(a, b), r * s + 1, look.line);
            if (s > 0.8) for (const [a, b, r] of list) { const [x, y] = spot(a, b); pen.disc(x + lx * 1.4, y + ly * 1.4, r * s + 0.4, look.rim); }
            for (const [a, b, r] of list) pen.blob(...spot(a, b), r * s, ramp, lx, ly);
            if (s > 0.9) list.forEach(([a, b, r], n) => {  // Leaves: some catch the light, and there are gaps between them.
                const [x, y] = spot(a, b), way = Math.atan2(ly, lx) + n * 0.35;
                pen.disc(x + Math.cos(way) * r * s * 0.42, y + Math.sin(way) * r * s * 0.42, r * s * 0.42 + 1, ramp[1]);
                for (const [far, turn, wide, tone] of [[0.52, 0, 0.25, 2], [0.5, 0.85, 0.16, 2], [0.56, -0.8, 0.19, 2], [0.12, 0.4, 0.11, 2], [0.2, 2.3, 0.12, 0], [0.34, -1.9, 0.1, 0], [0.62, 2.9, 0.12, 1], [0.7, -2.4, 0.1, 1]]) {
                    pen.disc(x + Math.cos(way + turn) * r * s * far, y + Math.sin(way + turn) * r * s * far, Math.max(0.8, r * s * wide), ramp[tone]);
                }
            });
        };
        const right = cos * lx + sin * ly > 0;  // Which of its sides is in the light
        const {plant, wall, roof} = look, inner = s > 1.15 ? look.line : 0;  // From far away, there is no room for thin lines.
        if (kind === 'hill') {  // Half in the ground, behind everything else
            const ramp = [look.ground[1], look.ground[2], look.ground[3]];
            for (const [a, b, r] of [[-8, -4, 10], [7, -6, 11]]) pen.disc(...spot(a, b), r * s + 1, look.ground[0]);
            for (const [a, b, r] of [[-8, -4, 10], [7, -6, 11]]) pen.blob(...spot(a, b), r * s, ramp, lx, ly);
        } else if (kind === 'house') {
            shape([[4, 10], [4, 20], [7, 20], [7, 8]], wall[1], inner);
            shape([[-8, -1.5], [-8, 9], [0, 15], [8, 9], [8, -1.5]], wall[1]);
            shape(right ? [[3, 0], [3, 10], [7, 8], [7, 0]] : [[-7, 0], [-7, 8], [-3, 10], [-3, 0]], wall[2], 0);
            shape([[-11, 7.5], [0, 18], [11, 7.5], [8, 6.5], [0, 14], [-8, 6.5]], roof[1]);
            pen.line(...(right ? [...spot(1, 16.5), ...spot(10, 8)] : [...spot(-10, 8), ...spot(-1, 16.5)]), roof[2]);
            shape([[-5, 0], [-5, 6], [-1, 6], [-1, 0]], planet.open ? look.lamp : roof[0], inner);
            if (planet.open) shape([[-5, 0], [-5, 6], [-5 - 2.4 * planet.open, 5.4], [-5 - 2.4 * planet.open, -0.8]], roof[1], inner);
            shape([[1.6, 2.6], [1.6, 7], [6.2, 7], [6.2, 2.6]], planet.lit ? look.lamp : look.line, inner);
            if (s > 1.5) {  // Close by, it has a doorknob, tiles and bars in the window.
                pen.line(...spot(3.9, 3), ...spot(3.9, 6.6), look.line);
                pen.line(...spot(2, 4.8), ...spot(6, 4.8), look.line);
                if (!planet.open) pen.dot(...spot(-2.1, 3), look.lamp);
                for (const [a, b] of [[-7.6, 9.4], [-4.6, 12.2], [-2, 13.8], [2.4, 13.6], [5, 11.6], [7.8, 9.3]]) pen.dot(...spot(a, b), look.roof[0], 2);
            }
            for (let i = 0; i < 5; i += 1) {  // Smoke, while somebody is at home
                const up = (time / 3000 + i / 5) % 1, since = time - up * 3000;
                if (since > LEAP && since < WELCOME) continue;
                pen.blob(...spot(5.5 + Math.sin(up * 5 + 1) * 2.5 * up + up * up * 5, 21 + up * 19), (0.8 + 2.4 * wave(up, 0, 1.25)) * s, look.cloud, lx, ly);
            }
        } else if (kind === 'tower') {
            shape([[-5, -1], [-4, 17], [4, 17], [5, -1]], wall[1]);
            shape(right ? [[1.5, 1], [1.5, 16], [3.5, 16], [4.2, 1]] : [[-4.2, 1], [-3.5, 16], [-1.5, 16], [-1.5, 1]], wall[2], 0);
            shape([[-7, 16], [0, 28], [7, 16]], roof[1]);
            pen.line(...(right ? [...spot(1, 25), ...spot(5.4, 17)] : [...spot(-5.4, 17), ...spot(-1, 25)]), roof[2]);
            shape([[-1.8, 9], [-1.8, 13], [1.8, 13], [1.8, 9]], look.lamp, inner);
            pen.line(...spot(0, 28), ...spot(0, 34), wall[0]);
            shape([[0.6, 34], [6, 32.4 + Math.sin(time / 260)], [0.6, 30]], plant[1], 0);
        } else if (look.kind === 'round') {
            shape([[-2.6, -1], [-1.3, 2], [-1, 9], [1, 9], [1.3, 2], [2.6, -1]], look.trunk, inner);
            blobs([[-5.4, 8.8, 4.2], [5.4, 9.2, 4.4], [-2.6, 13.6, 4.6], [3.4, 14, 4.4], [0, 10.4, 4.6]], plant);
        } else if (look.kind === 'pine') {
            shape([[-1.6, -1], [-1.2, 5], [1.2, 5], [1.6, -1]], look.trunk);
            for (const [low, wide, tall] of [[3, 7.4, 9], [9, 5.8, 8], [14.5, 4.2, 8.5]]) {
                shape([[-wide, low], [0, low + tall], [wide, low]], plant[1]);
                shape(right ? [[1, low + 0.8], [0.6, low + tall - 2], [wide - 1.8, low + 0.8]] : [[1.8 - wide, low + 0.8], [-0.6, low + tall - 2], [-1, low + 0.8]], plant[2], 0);
            }
        } else if (look.kind === 'mushroom') {
            shape([[-2.4, -1], [-1.6, 9], [1.6, 9], [2.4, -1]], wall[1]);
            shape([[-8, 7.5], [-6.6, 12.5], [-3, 15.9], [3, 15.9], [6.6, 12.5], [8, 7.5]], plant[1]);
            shape(right ? [[2, 8.5], [2, 14.7], [5.4, 12.1], [6.4, 8.5]] : [[-6.4, 8.5], [-5.4, 12.1], [-2, 14.7], [-2, 8.5]], plant[2], 0);
            for (const [a, b] of [[-3.6, 11], [0.8, 13.3], [4, 9.9]]) pen.dot(...spot(a, b), wall[2], Math.max(1, Math.round(s * 1.5)));
        } else if (look.kind === 'cactus') {
            blobs([[0, 1, 2.4], [0, 4, 2.6], [0, 7, 2.7], [0, 10, 2.7], [0, 13, 2.6], [0, 15.5, 2.2], [-3.4, 6.4, 1.7], [-5.8, 7.4, 1.7], [-6, 10, 1.7], [3.4, 8.4, 1.6], [5.6, 9.6, 1.6], [5.7, 12, 1.6]], plant);
            pen.dot(...spot(0, 18.4), look.petal[2], Math.max(1, Math.round(s * 1.4)));
        } else {
            for (const [a, wide, tall, lean] of [[-4.6, 3, 11, -4], [4.4, 2.8, 9, 4], [0, 3.8, 19, 0.5]]) {
                shape([[a - wide, -1], [a - wide + lean, tall * 0.72], [a + lean, tall], [a + wide + lean, tall * 0.72], [a + wide, -1]], plant[1]);
                shape(right ? [[a, 1], [a + lean, tall * 0.92], [a + wide + lean - 0.8, tall * 0.7], [a + wide - 0.8, 1]] : [[a - wide + 0.8, 1], [a - wide + lean + 0.8, tall * 0.7], [a + lean, tall * 0.92], [a, 1]], plant[2], 0);
            }
        }
    }

    // Rain, snow and leaves from a cloud on its way around the planet. Sparks and bubbles rise from the ground.
    function drawWeather(pen, planet, look, time, start) {
        const s = planet.size, high = 25 * s * (1 - planet.grow) + planet.clouds * planet.grow, roll = ((((start - time / 12000 + Math.PI) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)) - Math.PI;
        for (let i = 0; i < 13; i += 1) {
            const age = (time / (look.weather === 'fall' ? 900 : 3400) + i * 0.381) % 1, swing = Math.sin(time / 420 + i * 2) * 1.6;
            const at = look.weather === 'rise' ? ((i * 2.4 + 2) % (2 * Math.PI)) - Math.PI : roll + ((i / 12 - 0.5) * 21 * s) / planet.from;
            const up = look.weather === 'rise' ? age * 26 * s + 2 : high * (1 - age);
            const flake = place(planet, at + (look.weather === 'fall' ? 0 : swing / planet.from), at * planet.spread, up);
            if (look.weather === 'fall') pen.line(flake.x, flake.y, flake.x + flake.sin * 2 * s, flake.y - flake.cos * 2 * s, look.drop);
            else pen.dot(flake.x, flake.y, look.drop, (look.weather === 'rise' ? age < 0.4 : i % 3 === 0) ? 2 : 1);
        }
        if (look.weather === 'rise') return;
        const middle = place(planet, roll, roll * planet.spread, high);
        for (const pass of [1, 0]) for (const [a, b, r] of [[-8, 0, 3.6], [-2, 2.4, 5.6], [5, 1.4, 4.6], [10, -0.4, 2.8]]) {
            const [x, y] = [middle.x + (middle.cos * a + middle.sin * b) * s, middle.y + (middle.sin * a - middle.cos * b) * s];
            if (pass) pen.disc(x, y, r * s + 0.9, look.cloud[0]); else pen.blob(x, y, r * s, look.cloud, planet.lx, planet.ly);
        }
    }

    // ---------------- The sun ----------------
    // How far every cell around it is from its middle, and what its rays and flames do there. Worked out only once.
    function sunMap(size) {
        const side = size * 2 + 1, far = new Float32Array(side * side), rays = new Float32Array(side * side), way = new Float32Array(side * side);
        for (let y = -size, n = 0; y <= size; y += 1) for (let x = -size; x <= size; x += 1, n += 1) {
            far[n] = Math.hypot(x, y);
            way[n] = Math.atan2(y, x);
            rays[n] = 1 - 0.085 * (0.6 * Math.sin(way[n] * 5 + 2.2) + 1.1 * Math.sin(way[n] * 12 - 0.6) + 0.7 * Math.sin(way[n] * 19 + 2));
        }
        return {size, side, far, rays, way};
    }

    function drawSun(pen, map, x, y, r, reach, colors, time, pulse) {
        const {cells, grid, W, H} = pen, {size, side, far, rays, way} = map, table = new Float32Array(size * 4 + 8);
        for (let i = 0; i < table.length; i += 1) {
            const at = i / 2;
            table[i] = at > r ? 7 * Math.max(0, 1 - (at - r) / reach) ** 1.9 : at > r * 0.9 ? 8 : 8 + Math.min(2, (1 - at / r) * 7);
            if (pulse && at > r) table[i] = Math.min(7, table[i] + pulse.light * Math.max(0, 1 - Math.abs(at - r - pulse.out) / pulse.wide));  // A wave of light on its way out
        }
        for (let cy = Math.max(0, y - size); cy <= Math.min(H - 1, y + size); cy += 1) {
            const half = Math.floor(Math.sqrt(size * size - (cy - y) ** 2)), start = (cy - y + size) * side + size - x;
            for (let cx = Math.max(0, x - half), to = Math.min(W - 1, x + half); cx <= to; cx += 1) {
                const n = start + cx;
                let at = far[n];
                if (at > r * 0.84 && at < r * 1.14) {  // Small flames lick around its edge.
                    at -= Math.min(0.9, r * 0.022) * (Math.sin(way[n] * 13 + time / 900) + Math.sin(way[n] * 21 - time / 640) + Math.sin(way[n] * 34 + time / 1100) * 0.7);
                }
                if (at > r) at = r + (at - r) * rays[n];
                const level = Math.floor(table[Math.floor(at * 2)] + grid[((cy - y) & 3) * 4 + ((cx - x) & 3)] * 0.98);
                if (level) cells[cy * W + cx] = colors[level - 1];
            }
        }
    }

    // A rock that floats close by, on a canvas of its own
    function boulder(stage, r, ramp, line, n) {
        const size = Math.ceil(r * 3), pen = makePen(stage, size, size), lumps = [[0, 0, 1], [-0.55, 0.3, 0.7], [0.5, -0.32, 0.72], [0.4, 0.45, 0.6]];
        const at = (a, b) => [size / 2 + (n % 2 ? -a : a) * r, size / 2 + b * r], [lx, ly] = [n % 2 ? 0.7 : -0.7, -0.6];
        for (const [a, b, wide] of lumps) pen.disc(...at(a, b), wide * r + 1, line);
        for (const [tone, shift, share] of [[0, 0, 1], [1, 0.2, 0.84], [2, 0.42, 0.5]]) for (const [a, b, wide] of lumps) { const [x, y] = at(a, b); pen.disc(x + lx * shift * r, y + ly * shift * r, wide * r * share, ramp[tone]); }
        for (const [a, b, wide, tone] of [[-0.42, -0.1, 0.24, 1], [0.62, 0.3, 0.2, 0], [0.2, 0.62, 0.11, 0]]) {  // Craters: a dark side, and light on the far edge
            const [x, y] = at(a, b);
            pen.disc(x - lx * 1.3, y - ly * 1.3, wide * r, ramp[tone + 1]);
            pen.disc(x, y, wide * r, ramp[tone]);
        }
        const copy = stage.canvas(size, size);
        stage.context(copy).putImageData(pen.picture, 0, 0);
        return copy;
    }

    // A smaller copy of a Pokémon without uneven pixels: each one is the color that is most like all that it stands for.
    function resized(stage, art, width, data) {
        if (width === art.width) return art;
        const step = art.width / width, height = Math.max(1, Math.round(art.height / step)), copy = stage.canvas(width, height), g = stage.context(copy);
        const image = g.createImageData(width, height);
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const all = [], sum = [0, 0, 0];
            let count = 0;
            for (let sy = Math.floor(y * step); sy < Math.min(art.height, Math.max((y + 1) * step, Math.floor(y * step) + 1)); sy += 1) for (let sx = Math.floor(x * step); sx < Math.min(art.width, Math.max((x + 1) * step, Math.floor(x * step) + 1)); sx += 1) {
                const i = (sy * art.width + sx) * 4;
                count += 1;
                if (data[i + 3] < 100) continue;
                all.push(i);
                for (let part = 0; part < 3; part += 1) sum[part] += data[i + part];
            }
            if (all.length * 2 < count || !all.length) continue;
            let [best, least] = [all[0], Infinity];
            for (const i of all) {
                const off = Math.abs(data[i] - sum[0] / all.length) + Math.abs(data[i + 1] - sum[1] / all.length) + Math.abs(data[i + 2] - sum[2] / all.length);
                if (off < least) [best, least] = [i, off];
            }
            image.data.set([data[best], data[best + 1], data[best + 2], 255], (y * width + x) * 4);
        }
        g.putImageData(image, 0, 0);
        return copy;
    }

    // The same Pokémon with the sun behind it: darker, and with light all around its edge, most of it on its face
    function backlit(stage, art, {rim, behind}, amount) {
        const {width, height} = art, copy = stage.canvas(width, height), g = copy.getContext('2d', {willReadFrequently: true});
        g.drawImage(art, 0, 0);
        const image = g.getImageData(0, 0, width, height), {data} = image, old = data.slice(), light = stage.rgb(rim);
        const full = (x, y) => x >= 0 && y >= 0 && x < width && y < height && old[(y * width + x) * 4 + 3] > 40;
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) if (full(x, y)) {
            const front = !full(x - 1, y) || !full(x, y - 1), edge = front || !full(x + 1, y) || !full(x, y + 1), near = !full(x - 2, y) || !full(x, y - 2);
            const share = front ? 1 : edge ? 0.7 : near ? 0.45 : 0;
            for (let part = 0; part < 3; part += 1) {
                const i = (y * width + x) * 4 + part, dim = data[i] * (behind[part] - 0.1 * (x / width));  // Its own colors, only darker
                data[i] += (dim + (light[part] - dim) * share - data[i]) * amount;
            }
        }
        g.putImageData(image, 0, 0);
        return copy;
    }

    TradeShow.add('two-worlds', {
        title: 'Two worlds',
        cell: 3,
        length: 6950,  // As LENGTH, which the engine can't see
        rate: 60,

        load(stage) {
            const {W, H, light, random, mix, state, mine, theirs, home, clamp, lerp} = stage;
            const colors = light ? DAY : NIGHT, tall = W < H, U = Math.min(H, W * 1.15, 280);
            const pack = (color) => { const [r, g, b] = stage.rgb(color); return ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0; };
            const away = (one, two) => Math.hypot(...stage.rgb(one).map((part, i) => part - stage.rgb(two)[i]));  // How different two colors are
            Object.assign(state, {away, colors, tall, U, pen: makePen(stage, W, H), sun: [...colors.halo, ...colors.sun].map(pack), stars: colors.stars.map(pack)});
            state.orbit = [0.35, 0.65, 1].map((share) => pack(mix(colors.sky[1], colors.orbit, share)));
            this.sky(stage, pack);

            // Both have the same scale from the first jump to the last, so that they fit next to each other and above each other.
            state.scale = Math.min(1, (W * (tall ? 0.66 : 0.9)) / (mine.w + theirs.w), (H * 0.78) / (mine.h + theirs.h));
            state.tiny = Math.min(0.5 * state.scale, (H * 0.17) / mine.h);  // Mine in the end, far away
            state.arts = [mine, theirs].map((mon) => ({mon, known: new Map(), art: mon.art}));
            if (mine.isBall) state.arts[0].art = this.ownBall(stage, mine);
            for (const one of state.arts) one.pixels = stage.pixels(one.art);
            this.plan(stage);
            for (let k = 0; k <= 1; k += 0.015) {  // All the sizes that they have while one goes away and the other one comes close
                this.sized(stage, 0, lerp(state.scale, state.tiny, k));
                this.sized(stage, 1, lerp(state.scale, theirs.isBall ? 0.5 : 1, k));
            }

            // Where the planets are when they are close, their size, and the way around the sun that takes them there
            const fit = (mon) => clamp(Math.max(mon.h, mon.w * 0.85) / 62, 0.72, 1);
            const sun = state.sunAt = {x: Math.round(W * (tall ? 0.29 : 0.5)), y: Math.round(H * (tall ? 0.2 : 0.35))};
            const half = (mon) => (mon.w * state.scale) / 2, world = (x, top, r, turn) => {
                const [dx, dy] = [x - sun.x, top + r - sun.y], a = Math.hypot(dx, dy / 0.5), way = Math.atan2(dy / 0.5, dx);
                while (sun.x + a * Math.cos(way - turn) > W - half(theirs) - 2 && turn > 0.01) turn *= 0.8;  // Nobody starts outside of the window.
                return {r: Math.round(r), a, b: a * 0.5, way, turn};
            };
            const [ownFit, otherFit] = [fit(mine), fit(theirs)];
            state.worlds = [
                world(Math.max(W * (tall ? 0.35 : 0.24), half(mine) + 2), Math.max(H * (tall ? 0.7 : 0.58), mine.h * state.scale + 8), U * (tall ? 0.255 : 0.29) * ownFit, tall ? 0.05 : 0.08),
                world(Math.min(W * (tall ? 0.78 : 0.77), W - half(theirs) - 4), Math.max(H * (tall ? 0.31 : 0.44), theirs.h * state.scale + 8), U * (tall ? 0.15 : 0.2) * otherFit, tall ? 0.16 : 0.24),
            ];
            state.rise = Math.round(Math.min(H * (tall ? 0.42 : 0.36), 115));  // So far the camera goes up with them.
            state.sunMap = sunMap(Math.ceil(U * 0.98));
            state.spread = Math.max(62, (W / 2 + 30) / Math.PI);  // So many cells apart are things on the wide horizon that were a radian apart.
            const beside = theirs.w / (theirs.isBall ? 4 : 2), room = W / 2;  // So far the new Pokémon reaches to both sides in the end.

            // In the end, the house and the trees stand to the left and right of the new Pokémon.
            const aside = -clamp((mine.w * state.scale * 0.42 + 13) / state.worlds[0].r, 0.62, 0.86);
            state.things = [MINE.map(([kind, at, end, size]) => [kind, kind === 'house' ? aside : at, Math.sign(end) * (kind === 'house' ? clamp(beside + 25, 20, room - 15) : beside + Math.abs(end) * (Math.abs(end) > 60 ? state.spread / 62 : 1) + (tall && end > 0 ? 14 : 0)), size]), THEIRS];
            const fence = Array.from(Array(7), (_, i) => [0.42 + i * 0.17, beside + 9 + i * 13]);
            state.full = Math.max(W * 1.2, 230);
            state.home = home;

            // How a planet looks
            const looks = (mon, other, old) => {
                const type = NATURE[mon.types[0]?.toLowerCase()] ? mon.types[0].toLowerCase() : 'normal', [kind, leaf, weather, drop] = NATURE[type];
                // Two of the same type still get two different planets.
                const near = other && away(mon.color, other.color) < 60;
                const base = near ? mix(mon.color2 === mon.color ? mix(mon.color, '#4fc0c8', 0.55) : mon.color2, colors.warm, 0.1) : light ? mix(mon.color, colors.warm, 0.28) : mon.color;
                // Light on something blue is a light blue: with yellow it would turn gray.
                const [red, , blue] = stage.rgb(base), lit = mix(colors.warm, '#dcf0ff', clamp((blue - red) / 90));
                const deep = mix(colors.shadow, colors.wine, clamp((red - blue - 40) / 110)), steps = (color) => [mix(color, deep, 0.84), mix(color, deep, 0.62), mix(color, deep, 0.33), color, mix(color, lit, 0.34), mix(color, lit, 0.72)].map(pack);
                const ramp = (color, high = colors.warm) => [mix(color, colors.shadow, 0.45), color, mix(color, high, 0.45)].map(pack), roof = old ? '#e2574c' : '#4c6fd8';
                // The petals of the two have different colors, which can be seen before the sun.
                const seen = (color) => Math.min(away(color, '#eba94e'), old ? 999 : away(color, state.flying)), flying = seen(leaf) >= seen(mon.color) ? leaf : mon.color;
                if (old) state.flying = flying;
                // A pond with a shore, craters, darker meadows and a way that begins at the door. Each has its
                // angle, depth, size and kind on the small planet, and then its place and size when the planet has grown.
                const spots = [], side = old ? 1 : -1, crater = (at, deep, size, end, below, wide) => {
                    const [far, down] = [0.13 * size, 0.24 * size];
                    spots.push([at, deep, size * 1.3, RIM, end, below, wide * 1.22], [at, deep, size, WALL, end, below, wide], [at + far, deep + down * 0.7, size * 0.76, FLOOR, end + wide * 0.08, below + wide * 0.07, wide * 0.8]);
                };
                for (let i = 0; i < 5; i += 1) {
                    const [at, deep] = [((i * 1.31 + (old ? 2.2 : 3.4)) % 6.283) - 3.1416, 0.3 + ((i * 0.37) % 0.5)];
                    for (let j = 0; j < 3; j += 1) spots.push([at + (j - 1) * 0.2, deep + (random() - 0.5) * 0.12, 0.08 + random() * 0.07, PATCH]);
                }
                crater(side * -0.75, 0.52, 0.17, -W * 0.3, 44, 24);
                crater(side * 2.1, 0.46, 0.14, Math.max(W * 0.42, 78), 36, 20);
                crater(side * -1.9, 0.34, 0.09, -Math.max(W * 0.46, 85), 25, 11);
                // The way from the door goes between the crater and the pond, and to us in the end.
                const water = Math.max(W * 0.33, 38), door = -clamp(beside + 25, 20, room - 15) - 6, far = 1.12 * state.full, bottom = H - home.y + 14;
                const bend = (share) => lerp(door, -W * 0.24, sine(share)) + 13 * Math.sin(share * 3.4) * (1 - share);
                if (old) {
                    const way = Array.from(Array(53), (_, i) => i / 52).map((share) => [1.3 * Math.sin(Math.min(1, share * 1.25) * 1.571) - 0.84, 0.03 + share * 1.94, 0.032 + 0.028 * share, bend(share), 1 + (bottom - bend(share) ** 2 / (2 * far)) * share ** 1.25, 3.4 + 12 * share ** 1.2]);
                    for (const [at, deep, size, end, below, wide] of way) spots.push([at, deep, size + 0.016, VERGE, end, below, wide + 1.8]);
                    for (const [at, deep, size, end, below, wide] of way) spots.push([at, deep, size, PATH, end, below, wide]);
                    spots.push([-0.84, 0.04, 0.001, GLOW, door + 0.5, 1.6, 6], [-0.84, 0.04, 0.001, GLOW, door + 1, 3.8, 7.5]);
                }
                for (const [dx, dy, share] of [[0, 0, 1], [0.7, 2, 0.7], [-0.75, 1.4, 0.6]]) spots.push([side * 0.62 + dx * 0.16, 0.42 + dy * 0.02, 0.23 * share, SHORE, water + dx * 30, 13 + dy, 30 * share]);
                for (const [dx, dy, share] of [[0, 0, 1], [0.7, 2, 0.66], [-0.75, 1.4, 0.55]]) spots.push([side * 0.62 + dx * 0.16, 0.42 + dy * 0.02, 0.19 * share, POND, water + dx * 30, 13.2 + dy, 26 * share]);
                spots.push([side * 0.5, 0.36, 0.045, GLINT, water - 14, 10, 7], [side * 0.72, 0.47, 0.03, GLINT, water + 9, 14, 9], [0, 0, 0, GLINT, water - 5, 17, 5]);
                // The sun is low in the end, so that what stands on the horizon has a shadow to its right.
                if (old) for (const [kind, , end, size] of state.things[0]) if (kind !== 'hill') for (let i = kind === 'house' ? 2 : 0; i < 4; i += 1) if (Math.abs(end + size * (3 + i * 7) - door) > 12) spots.push([0, 0, 0, SHADE, end + size * (3 + i * 7), 1.5 + i * 2.6, size * (9 - i)]);
                const free = (end, below) => Math.hypot(end - water, (below - 14) * 2.4) > 44 && Math.abs(end - bend(clamp(((below + end ** 2 / (2 * far)) / bottom) ** 0.8))) > 9 + below * 0.3;
                const flowers = [];
                for (let i = 0; i < clamp(W / 10, 16, 56); i += 1) {  // They stand in groups, with grass between them, and are larger closer to us.
                    const middle = (random() - 0.5) * W * 1.05, depth = 4 + random() ** 1.3 * 62, color = i % 3;
                    for (let j = 0; j < 7; j += 1) {
                        const [end, below] = [middle + (random() - 0.5) * (14 + depth * 0.5), depth + (random() - 0.5) * (4 + depth * 0.2)];
                        if (below > 3 && free(end, below)) flowers.push({at: (random() - 0.5) * 5.6, deep: 0.1 + random() * 0.85, end, below, size: 0.8 + below / 24, color, grass: j % 2 === 0});
                    }
                }
                flowers.sort((one, two) => one.below - two.below);
                const tufts = Array.from(Array(17), (_, i) => { const at = ((i + random() * 0.8) / 17) * 6.283 - 3.1416; return [at, 1.4 + random() * 1.8, at]; });
                for (let i = 0; i < 22; i += 1) tufts.push([(i / 11 - 1) * 1.6, 1.2 + random() * 1.8, (i / 11 - 1) * 2.4 + random() * 0.1, true]);
                const grassy = stage.rgb(leaf)[0] < red ? leaf : base;  // Trees may be pink, but the grass takes the cooler of the two colors.
                const blossom = (...list) => list.find((color) => away(color, base) > 80 && away(color, grassy) > 80) || '#ffffff';
                return {
                    kind, weather, spots, tufts, ground: steps(base), sand: steps(mix('#f2d79c', base, 0.25)),
                    blade: [mix(grassy, colors.shadow, 0.72), mix(grassy, colors.shadow, 0.42), grassy, mix(grassy, colors.warm, 0.5)].map(pack),
                    reeds: [mix(grassy, colors.shadow, 0.86), mix(grassy, colors.shadow, 0.74), mix(grassy, colors.shadow, 0.62), mix(grassy, colors.warm, 0.12)].map(pack),
                    blossoms: ['#fff3dc', blossom(leaf, '#ff8f7a', '#8fd0ff'), blossom('#ffd45e', '#ff9fc4', '#8fd0ff')].map((color) => ramp(color)), heart: pack('#ffcf4a'), dawn: pack(colors.sun[1]), rim: pack(colors.rim), fence,
                    pond: ['#1f4a8a', '#2a62ac', '#3f86d0', '#5caee8', '#7cc6f4', '#e2f8ff'].map((color) => pack(mix(color, base, 0.08))),
                    fringe: Array.from(Array(64), (_, i) => 0.75 + 0.3 * Math.sin(i * 1.7) + 0.55 * random()), flowers,
                    air: pack(mix(base, colors.sky[3], 0.45)), line: pack(mix(colors.dark, base, 0.12)), plant: ramp(leaf), petals: [mix(flying, colors.shadow, 0.45), mix(flying, colors.shadow, 0.05), mix(flying, 'white', 0.55)], dust: [flying, mix(flying, 'white', 0.45)].map(pack), petal: ramp('#fff3dc'), wall: ramp(colors.wall, '#ffffff'), roof: ramp(roof),
                    trunk: pack(mix('#7a4a3a', colors.shadow, 0.15)), lamp: pack('#ffd75e'), glow: pack(mix('#ffd75e', '#fff3cf', 0.45)), cloud: [mix('#ffffff', mix(base, colors.shadow, 0.4), 0.5), mix('#ffffff', base, 0.16), '#ffffff'].map(pack),
                    drop: pack(drop), ring: [mix(mon.color2, colors.shadow, 0.65), mix(mon.color2, '#ffd9a0', 0.5), mix(mon.color2, colors.warm, 0.8)].map(pack),
                };
            };
            state.looks = [looks(mine, null, true), looks(theirs, mine, false)];
            state.near = makePen(stage, W, Math.min(H, 60));
            state.sheet = stage.canvas(W, Math.min(H, 60));
            const corner = clamp((W - 190) / 2, 26, 120);  // The words are between the corners.
            state.blades = Array.from(Array(Math.round(corner * 0.7)), (_, n) => {
                const [side, off] = [n % 2 ? 1 : -1, random() ** 1.5], flower = n % 13 === 5;
                return {n, flower, x: W / 2 + side * (W / 2 - off * corner), high: (flower ? 30 : 12 + 20 * random()) * (1 - off * 0.55), lean: side * -(2 + random() * 7) + (random() - 0.5) * 6};
            }).sort((one, two) => one.flower - two.flower);
        },

        // The sky, a little larger than the window, with clouds of dust that the sun shines on, and the moon
        sky(stage, pack) {
            const {W, H, light, random, state, dither} = stage, {colors, U} = state;
            const [wide, tall] = [W + 60, H + 80], sky = stage.sky(colors.sky.map((color, i) => [i / 3, color]), tall, wide), pen = stage.context(sky);
            for (let y = 0; y < tall; y += 1) for (let x = 0; x < wide; x += 1) {
                const across = (y - tall * 0.52 + (x - wide / 2) * 0.42) / (tall * 0.34);
                const thick = 1 - across ** 2 + 0.55 * Math.sin(x / 23 + 2 * Math.sin(y / 31)) + 0.4 * Math.sin(y / 13 - x / 37) + 0.18 * Math.sin(x / 7 + 3 * Math.sin(y / 11)) - 0.5;
                const level = Math.floor(thick * 1.9 + dither(x, y));
                if (level > 0) { pen.fillStyle = colors.cloud[Math.min(3, level) - 1]; pen.fillRect(x, y, 1, 1); }
            }
            for (let i = 0; i < (wide * tall) / 240; i += 1) { pen.fillStyle = colors.stars[i % 7 ? 0 : 1]; pen.fillRect(Math.floor(random() * wide), Math.floor(random() * tall), 1, 1); }
            state.sky = new Uint32Array(pen.getImageData(0, 0, wide, tall).data.buffer);
            state.wide = wide;
            state.close = Array.from(Array(46), (_, i) => [random() * 1.1 - 0.05, random() * 1.5 - 0.45, i % 9 === 0 ? 2 : i % 3 === 0 ? 1 : 0, random() * 7]);
            state.rock = colors.rock.map(pack);
            state.moon = colors.moon.map(pack);
            state.big = [9, 12].map((size, i) => boulder(stage, size * Math.max(0.6, U / 240), state.rock, pack(colors.dark), i));
            state.dark = pack(light ? '#7fb2b8' : colors.dark);
        },

        // Without sprites, both are Poké Balls. The lid of mine has the color of its planet's plants, to tell them apart.
        ownBall(stage, mon) {
            const lid = [NATURE[mon.types[0]?.toLowerCase()]?.[1] || '#6fbf62', mon.color, mon.color2].sort((one, two) => stage.state.away(two, '#e8443c') - stage.state.away(one, '#e8443c'))[0], copy = stage.canvas(mon.art.width, mon.art.height), g = copy.getContext('2d', {willReadFrequently: true});
            g.drawImage(mon.art, 0, 0);
            const image = g.getImageData(0, 0, copy.width, copy.height), {data} = image, [main, high] = [stage.rgb(lid), stage.rgb(stage.mix(lid, 'white', 0.5))];
            for (let i = 0; i < data.length; i += 4) if (data[i] > data[i + 1] + 60) data.set(data[i + 1] > 110 ? high : main, i);
            g.putImageData(image, 0, 0);
            return copy;
        },

        // Where they meet: their fronts are measured row by row, so that a nose or a paw almost reaches the other one,
        // and nothing of the two is ever in front of the other.
        plan(stage) {
            const {state, cell} = stage, unit = 2 / cell;  // A pixel of the Pokémon, in cells
            const sized = [0, 1].map((i) => this.sized(stage, i, state.scale)), tallest = Math.max(sized[0].height, sized[1].height);
            const lines = sized.map(({height}) => Math.round(0.2 * height - 0.12 * tallest));  // Their middles, from the middle of the sun: faces at one height
            const fronts = sized.map((art) => {  // How far it reaches to the front in every row, or in one close to it
                const {width, height} = art, data = stage.pixels(art);
                const rows = Array.from(Array(height), (_, y) => { for (let x = 0; x < width; x += 1) if (data[(y * width + x) * 4 + 3] > 40) return width / 2 - x; return -Infinity; });
                return (y) => Math.max(-Infinity, ...rows.slice(Math.max(0, y - 4), Math.max(0, y + 5)));
            });
            const tops = lines.map((line, i) => line - Math.round(sized[i].height / 2)), meet = {far: -Infinity};
            for (let y = -tallest; y <= tallest; y += 1) {
                const [one, two] = fronts.map((front, i) => front(y - tops[i]));
                if (one + two > meet.far) Object.assign(meet, {far: one + two, reach: [one * unit, two * unit], y: y * unit});
            }
            // In a narrow window, a wide wing on one side moves both a little to the other side.
            const [left, right] = [0, 1].map((i) => Math.max(0, meet.reach[i] + GAP / 2 + (sized[i].width * unit) / 2 + 3 - stage.W / 2));
            meet.shift = left - right;
            // The lighter one goes over the other, and moves more.
            const [one, two] = sized.map(({width, height}) => width * height), over = one <= two ? 0 : 1, heavy = stage.clamp([one, two][over] / (one + two), 0.32, 0.5);
            const apart = ((sized[0].height + sized[1].height) / 2) * 1.1 + 5 - (lines[1 - over] - lines[over]);
            const swing = [0, 1].map((i) => (i === over ? -(1 - heavy) : heavy) * apart * unit);
            const across = Math.min(stage.W * 0.47, Math.max(state.U * 0.24, ...meet.reach.map((reach, i) => reach + (sized[i].width * unit) / 2 + 9)));  // The ring of petals, which goes past their feet
            const level = Math.max(...lines.map((line, i) => line + sized[i].height / 2)) * unit + 3 - across * 0.3;
            Object.assign(state, {meet, swing, over, across, level, lines: lines.map((line) => line * unit)});
            state.sunny = [0, 1].map((i) => [0.2, 0.4, 0.6, 0.8, 1].map((amount) => backlit(stage, sized[i], state.colors, amount)));
        },

        // The picture of a Pokémon at a scale, in whole pixels
        sized(stage, i, scale) {
            const {mon, known, art, pixels} = stage.state.arts[i], width = Math.max(4, Math.round((art.width * mon.unit * scale) / 2));
            if (!known.has(width)) known.set(width, resized(stage, art, width, pixels));
            return known.get(width);
        },

        // Where the sun and the planets are. Everything comes from t alone.
        layout(stage, t, extra = 0) {
            const {W, H, clamp, span, lerp, state} = stage, {tall, U, worlds, sunAt, home} = state;
            const near = sine(span(t, 0, LEAP - 60)), up = sine(span(t, LEAP, MEET)) - sine(span(t, DOWN, LAND + 60)), grow = sine(span(t, GROW, THERE)), off = sine(span(t, PART, PARTED));
            const sun = {
                x: Math.round(lerp(lerp(sunAt.x, W / 2, sine(span(t, LEAP, MEET))), W / 2 + (tall ? 0.3 * W : -Math.min(0.3 * W, 160)), grow)),
                y: Math.round(lerp(sunAt.y + (H * (tall ? 0.4 : 0.43) - sunAt.y) * (tall ? sine(span(t, LEAP, MEET)) : up), home.y + (tall ? -2 : H * 0.03), grow)),
                r: U * lerp(lerp(0.085, 0.19, sine(span(t, LEAP, MEET))) - 0.04 * sine(span(t, DOWN, LAND + 60)), 0.135, grow),
            };
            const planets = worlds.map(({r, a, b, way, turn}, i) => {
                const now = way - turn * (1 - near) + 0.02 * sine(span(t, DOWN, LENGTH)), [left, hit] = i ? [REPLY, AFTER] : [LEAP, LAND], pushed = 2.6 * ring(t, left, 130, 70) + 5 * ring(t, hit, 170, 80), flat = 0.045 * ring(t, left, 130, 70) + 0.1 * ring(t, hit, 170, 80);
                const planet = {r, from: r, x: sunAt.x + a * Math.cos(now), top: sunAt.y + b * Math.sin(now) - r + up * state.rise + pushed, grow: 0, open: 0, awake: -999, clouds: 0, wide: 1 + flat * 0.7, tall: 1 - flat, left, hit, spread: state.spread, size: Math.max(0.7, r / 62)};
                if (i) {  // Far away in the end, where it floats up and down
                    planet.r = lerp(r, Math.max(r * 0.5, U * 0.11), off);
                    planet.x = lerp(planet.x, W * (tall ? 0.76 : 0.8), off) + (extra ? (1 - Math.cos(extra / 5200)) * 4 : 0);
                    planet.top = lerp(planet.top, Math.max(H * 0.17, stage.mine.h * state.tiny + 9), off) + (extra ? Math.sin(extra / 2600) * 2 : 0);
                    planet.size = Math.max(0.7 - 0.2 * off, planet.r / 62);
                    const tilt = -0.3 + 0.12 * ring(t, AFTER, 300, 95);
                    Object.assign(planet, {ringed: true, sin: Math.sin(tilt), cos: Math.cos(tilt)});
                } else if (grow) {
                    planet.grow = grow;
                    planet.r = r * (state.full / r) ** grow;
                    planet.x = lerp(planet.x, W / 2, grow);
                    planet.top = lerp(planet.top, home.y - 2, grow);
                    planet.size = lerp(planet.size, 1.75, grow);
                    planet.clouds = clamp(stage.theirs.h + 17, 56, 104);  // Over the head of the new one
                }
                planet.x = Math.round(planet.x);
                planet.top = Math.round(planet.top);
                planet.y = planet.top + planet.r;
                planet.top = planet.y - planet.r * planet.tall;
                // The light comes from where the sun is while they are close, so that it doesn't flicker on the way.
                const far = Math.hypot(a * Math.cos(way), b * Math.sin(way)), [lx, ly] = [-Math.cos(way) * a / far, -Math.sin(way) * b / far], last = i ? [-0.72, 0.69] : [tall ? 0.55 : -0.55, -0.83];
                [planet.lx, planet.ly] = [lerp(lx, last[0], i ? off : grow), lerp(ly, last[1], i ? off : grow)];
                return planet;
            });
            Object.assign(planets[0], {sun: sun.x, open: stage.ease.out(span(t, WELCOME, WELCOME + 160)), awake: t - WELCOME - 60 + extra});
            planets[0].lit = t < LEAP + 60 ? !(t > 600 && t < 730) && !(t > 910 && t < 1040) : t > WELCOME;  // Its house winks at it, and is dark until the new one comes.
            return {sun, planets, up, grow, off};
        },

        // Where both Pokémon are and how they stand: x and the feet y, in cells
        pose(stage, i, t, {sun, planets, grow, off}, extra = 0) {
            const {span, lerp, state, mine, theirs} = stage, mon = i ? theirs : mine, side = i ? 1 : -1;
            const [leap, land] = i ? [REPLY, LAND] : [LEAP, AFTER], hop = (from, to, high) => wave(t, from, to) * high;
            const pose = {i, degrees: 0, wide: 1, high: 1, scale: state.scale, up: 0, rim: 0};
            const high = mon.h * state.scale, lean = 4 * -side;
            if (t < leap || t >= land) {
                const planet = pose.on = planets[(t < leap) === (i === 0) ? 0 : 1];
                if (t < leap) {
                    if (i === 0) {  // It turns to its house and nods to it. Then it turns to the other one and rocks from side to side.
                        pose.flip = t < LOOK || t > 960;  // Both times at the top of a hop
                        pose.degrees = -9 * (sine(span(t, 360, 480)) - sine(span(t, 730, 850)));
                        pose.up = hop(LOOK - 90, LOOK + 90, 4) + hop(860, 1060, 7);
                    } else pose.up = hop(1080, 1270, 7) + hop(1270, 1400, 4);
                    const low = sine(span(t, leap - 190, leap - 60)) * (1 - span(t, leap - 30, leap));
                    pose.wide *= 1 + 0.12 * low;
                    pose.high = 1 - 0.17 * low;
                } else {
                    const flat = ring(t, land, 130, 66);
                    [pose.wide, pose.high] = [1 + 0.2 * flat, 1 - 0.24 * flat];
                    if (i === 0) {  // Far away, it looks back and waves.
                        pose.scale = lerp(state.scale, state.tiny, off);
                        const again = extra % 5200, waves = extra > 1000 ? wave(again, 3000, 3190) + wave(again, 3190, 3380) : 0;
                        pose.up = (hop(THERE + 40, THERE + 210, 5) + hop(THERE + 210, THERE + 360, 4) + waves * 4) * 0.8;
                    } else {  // It looks after the other one, and turns around when the light goes on.
                        pose.scale = lerp(state.scale, mon.isBall ? 0.5 : 1, grow);
                        pose.flip = t < WELCOME + 100;
                        pose.up = hop(WELCOME, WELCOME + 200, 6);
                    }
                }
                [pose.x, pose.y] = [planet.x, planet.top - pose.up + 2];
                return pose;
            }
            // From the middle of the sun: to the side by its own front, and up or down while they turn around each other
            const u = sine(span(t, WALTZ, SWAPPED)), across = Math.cos(Math.PI * u), gap = GAP / 2 + 9 * (1 - sine(span(t, MEET - 300, TOUCH))) + 3 * Math.sin(Math.PI * u);
            const spot = {x: sun.x + across * (state.meet.shift + side * (state.meet.reach[i] + gap)), y: sun.y + state.lines[i] + state.swing[i] * Math.sin(Math.PI * u) ** 0.62};
            const half = 0.5;  // One above the other, both turn around in one picture.
            pose.flip = (u < half) === (i === 0);
            pose.rim = Math.round(5 * Math.min(span(t, MEET - 480, MEET), 1 - span(t, DOWN, DOWN + 360)));
            let [x, y, degrees] = [spot.x, spot.y, lean * across + 12 * Math.sin(2 * Math.PI * u) * (state.swing[i] < 0 ? -side : side)];
            if (t < MEET) {
                const k = span(t, leap, MEET), planet = planets[i];
                [x, y] = [lerp(planet.x, x, sine(k)), lerp(planet.top + 2 - high / 2, y, 1 - (1 - k) ** 2.6)];
                degrees = lean * sine(k) + side * -13 * Math.sin(Math.PI * k ** 0.7);
                pose.high = 1 + 0.12 * (1 - span(k, 0.02, 0.2));
                pose.wide = 1 - 0.1 * (1 - span(k, 0.02, 0.2));
            } else if (t > DOWN) {
                const k = span(t, DOWN, land), planet = planets[1 - i];
                [x, y] = [lerp(x, planet.x, sine(k)), lerp(y, planet.top + 2 - high / 2, k ** 2.2)];
                degrees = lean * across * (1 - k) + side * 8 * Math.sin(Math.PI * k);
            }
            Object.assign(pose, {x, y: y + high / 2, degrees});
            return pose;
        },

        // Everything but the new Pokémon at one moment. `extra` is how long it has lived on after the end.
        draw(stage, t, extra = 0) {
            const {W, H, ease, span, lerp, state, front} = stage, {pen, U, tall} = state, time = t + extra;
            const now = this.layout(stage, t, extra), {sun, planets, up, grow} = now, [own, other] = planets;
            const poses = state.poses = [0, 1].map((i) => this.pose(stage, i, t, now, extra));
            for (const {on, up: high, i, scale} of poses) if (on) on.shade = (i ? stage.theirs : stage.mine).w * scale * Math.max(0, 1 - high / 14);  // Its shadow, small while it hops

            // The sky, and the stars before it, which move a little more
            const [panX, panY] = [Math.round(30 - 18 * grow), Math.round(30 - 22 * up + 30 * grow)];
            for (let y = 0; y < H; y += 1) pen.cells.set(state.sky.subarray((y + panY) * state.wide + panX, (y + panY) * state.wide + panX + W), y * W);
            const [starX, starY] = [Math.round(24 * grow), Math.round(H * 0.16 * up - 26 * grow)];
            for (const [x, y, size, beat] of state.close) {
                const [cx, cy] = [Math.round(W * x) + starX, Math.round(H * y) + starY];
                pen.dot(cx, cy, state.stars[size === 0 ? 1 : 2]);
                if (size === 2 && Math.sin(time / 600 + beat) > -0.3) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) pen.dot(cx + dx, cy + dy, state.stars[1]);
            }
            if (extra) this.comet(stage, extra);
            const touch = wave(t, TOUCH - 60, TOUCH + 900), k = span(t, TOUCH, TOUCH + 1300);  // The light swells while they touch, and a wave of it goes out.
            drawSun(pen, state.sunMap, sun.x, sun.y, sun.r, U * (lerp(lerp(0.33, 0.6, sine(span(t, LEAP, MEET))), 0.5, grow) + 0.1 * touch + 0.008 * Math.sin(time / 1300)), state.sun, time, k > 0 && k < 1 && {out: ease.out(k) * U * 0.7, wide: 24 + 26 * k, light: 1.15 * (1 - k) * Math.min(1, k * 7)});
            const seen = Math.ceil(3 * (1 - span(t, LEAP, LEAP + 260)));  // The ways around the sun
            if (seen) for (const {a, b} of state.worlds) for (let i = 0, all = Math.round(a / 1.4); i < all; i += 1) {
                const way = (i / all) * 2 * Math.PI, [cx, cy] = [sun.x + a * Math.cos(way), sun.y + b * Math.sin(way)];
                if (Math.hypot(cx - sun.x, cy - sun.y) > sun.r * 2) pen.dot(cx, cy, state.orbit[seen - 1]);
            }
            this.moon(stage, sun, up, grow);

            // The planets, the smaller one first
            for (const [i, planet] of [[1, other], [0, own]]) {
                const look = state.looks[i], shaken = ring(t, planet.hit, 380, 62), hop = 3 * Math.abs(ring(t, planet.hit, 150, 62));
                if (planet.top > H + 30) continue;
                if (i) drawRing(pen, planet, look, false);
                drawWeather(pen, planet, look, time, i ? 2.2 : 1.75);
                for (const hills of [true, false]) {
                    if (!hills) drawPlanet(pen, planet, look, time);
                    if (!hills && !i) drawFence(pen, planet, look);
                    state.things[i].forEach((thing, n) => {
                        if ((thing[0] === 'hill') !== hills) return;
                        drawThing(pen, planet, look, thing, hills ? 0 : shaken * (thing[0] === 'plant' ? 1.5 : 0.4) + ring(t, planet.left, 300, 62) * 0.5 + Math.sin(time / 900 + n * 1.7) * (thing[0] === 'plant' ? 0.16 + 0.12 * planet.grow : 0), hills ? 0 : hop, time + i * 900);
                    });
                }
                if (i) drawRing(pen, planet, look, true);
                this.dust(stage, t, planet, look, i);
            }
            this.trails(stage, t, up);
            this.grass(stage, t, time);
            stage.g.putImageData(pen.picture, 0, 0);
            if (t > TOUCH && t < LAND) for (const behind of [true, false]) this.petals(stage, t, sun, behind);
            for (const [n, x, y, depth] of [[0, 0.94, tall ? 0.62 : 0.95, 1.5], [1, tall ? 0.97 : 0.9, tall ? -0.4 : -0.2, 1.3]]) {  // Close by, before everything
                const rock = state.big[n], [cx, cy] = [W * x, H * y + state.rise * depth * up + (n ? -0.3 : 0.75) * grow * H + Math.sin(time / 1100 + n * 2) * 2];
                front.drawImage(rock, Math.round(cx - rock.width / 2), Math.round(cy - rock.height / 2));
            }
        },

        moon(stage, sun, up, grow) {
            const {W, H, state} = stage, {pen, U, tall} = state, r = Math.round(U * 0.05), [x, y] = [Math.round(W * (tall ? 0.3 : 0.27) - (1 - grow) * W * 0.12), Math.round(H * (tall ? 0.07 - 0.17 * (1 - grow) : 0.13) + H * 0.2 * up)];
            const far = Math.hypot(sun.x - x, sun.y - y), [lx, ly] = [(sun.x - x) / far, (sun.y - y) / far];
            pen.disc(x, y, r + 1, state.dark);
            for (const [tone, wide] of [[0, 1], [1, 0.86], [2, 0.66]]) pen.disc(x + lx * r * (1 - wide), y + ly * r * (1 - wide), r * wide, state.moon[tone]);
            for (const [a, b, wide] of [[0.1, 0.35, 0.22], [0.45, -0.2, 0.13], [-0.35, -0.3, 0.16]]) pen.disc(x + (lx * a - ly * b) * r, y + (ly * a + lx * b) * r, wide * r, state.moon[a > 0 ? 1 : 0]);
        },

        // A comet now and then, long after the end
        comet(stage, extra) {
            const {W, H, state} = stage, beat = (extra + 4600) % 7000, round = Math.floor((extra + 4600) / 7000), k = beat / 1100;
            if (k > 1.25) return;
            const [x, y] = [W * (0.12 + 0.3 * hash(round)), H * (0.06 + 0.14 * hash(round + 5))];
            for (let i = 0; i < 22; i += 1) {
                const at = k - i * 0.011;
                if (at > 0 && at < 1) state.pen.dot(x + at * W * 0.42, y + at * H * 0.17, state.stars[i < 3 ? 2 : i < 10 ? 1 : 0], i ? 1 : 2);
            }
        },

        // Petals from home stay behind each of them on its way
        trails(stage, t, up) {
            const {state} = stage;
            for (const i of [0, 1]) for (let n = Math.floor(t / 34), left = 26; left > 0; left -= 1, n -= 1) {
                const born = n * 34, age = (t - born) / 880;
                if (born < (i ? REPLY : LEAP) + 40 || born > (i ? LAND : AFTER) - 60 || age > 1) continue;
                const then = this.layout(stage, born), {x, y, high} = this.pose(stage, i, born, then), mon = i ? stage.theirs : stage.mine, wide = mon.w * state.scale * 0.22;
                const [dx, dy] = [(hash(n * 2 + i) - 0.5) * 2, hash(n * 2 + i + 0.5)];
                if (hash(n + 0.3) < age ** 2) continue;
                state.pen.dot(x + dx * wide * (1 + age), y - mon.h * state.scale * (0.15 + 0.6 * dy) + (up - then.up) * state.rise + age * 3 * high, state.looks[i].dust[n % 3 ? 1 : 0], age < 0.45 && n % 2 ? 2 : 1);
            }
        },

        // While they are together, petals of both worlds go around them in a ring, like a planet has one.
        petals(stage, t, sun, behind) {
            const {state, span, ease, g, front, dot} = stage, {across, over, looks} = state, out = ease.out(span(t, TOUCH, TOUCH + 900)), gone = span(t, DOWN - 100, LAND - 60);
            for (let n = 0; n < 26; n += 1) {
                if (hash(n + 200) < gone || hash(n + 300) > (t - TOUCH) / 300) continue;
                const way = ((n + hash(n + 40) * 0.7) / 26) * 2 * Math.PI + (over ? -1 : 1) * ((t - TOUCH) / 900), far = across * (0.3 + 0.7 * out + 0.25 * gone) * (0.95 + 0.12 * hash(n)), depth = -Math.sin(way);
                if ((depth < 0) !== behind) continue;
                const [x, y] = [sun.x + Math.cos(way + Math.PI) * far, sun.y + state.level + depth * far * 0.3 + (hash(n + 100) - 0.5) * 5 + gone * gone * 26].map(Math.round), ramp = looks[n % 2].petals;
                const shape = PETALS[behind ? 3 + (n % 2) : (Math.floor(t / 210 + n * 1.7) % 3)];  // It flutters.
                shape.forEach((row, down) => [...row].forEach((part, i) => { if (part !== ' ') dot(x + i, y + down, ramp[Number(part)], 1, 1, behind ? g : front); }));
            }
        },

        // Dust and leaves where one has landed
        dust(stage, t, planet, look, i) {
            const {pen} = stage.state, age = (t - planet.hit) / 620;
            if (age <= 0 || age >= 1.6) return;
            const wide = (i ? stage.mine : stage.theirs).w * stage.state.scale * 0.3;
            if (age < 1) for (let n = 0; n < 8; n += 1) {
                const side = n % 2 ? 1 : -1, far = side * (wide * 0.7 + stage.ease.out(age) * (8 + (n >> 1) * 6.5)), puff = place({...planet, grow: 0}, far / planet.r, 0, 1.5 + stage.ease.out(age) * (9 - (n >> 1) * 2.2));
                pen.blob(puff.x, puff.y, (1 - age ** 2) * (4.8 - (n >> 1) * 0.8), look.cloud, planet.lx, planet.ly);
            }
            if (look.kind === 'round' || look.kind === 'pine') stage.state.things[i].forEach(([kind, at, end, size], n) => {
                if (kind === 'plant') for (let j = 0; j < 3; j += 1) {
                    const leaf = place(planet, at + (Math.sin(age * 5 + j * 2 + n) * 0.05 + (j - 1) * 0.09) * (1 + age), end, (15 - age * 10 - j) * planet.size * size);
                    pen.dot(leaf.x, leaf.y, look.plant[1 + (j % 2)], j ? 1 : 2);
                }
            });
        },

        // Tall grass close to us in both corners, when we have come down to the planet
        grass(stage, t, time) {
            const {W, H, span, state, front} = stage, up = sine(span(t, GROW + 520, THERE + 60)), {near, blades} = state, look = state.looks[0];
            if (!up) return;
            near.cells.fill(0);
            for (const {x, high, lean, n, flower} of blades) {
                const [foot, tip] = [near.H + 2 + (1 - up) * (high + 12), x + lean + Math.sin(time / 1000 + n) * 1.6], top = foot - high, wide = 1.2 + high / 13;
                for (let y = Math.max(0, Math.floor(top)); y < near.H; y += 1) {
                    const k = (foot - y) / high, middle = x + (tip - x) * k * k, half = flower ? 0.7 : wide * (1 - k) ** 0.7;
                    near.row(Math.round(middle - half), Math.round(middle + half), y, look.reeds[n % 3]);
                    if (!flower && n % 2) near.row(Math.round(middle - half), Math.round(middle - half), y, look.reeds[3]);
                }
                if (flower) {
                    const [cx, cy, ramp] = [Math.round(tip), Math.round(top), look.blossoms[n % 3]];
                    for (const [grown, tones] of [[1.2, null], [0, ramp]]) for (let i = 0; i < 5; i += 1) { const way = i * 1.2566 - 1.57; near.disc(cx + Math.cos(way) * 3.6, cy + Math.sin(way) * 3.4, 2.5 + grown, tones ? tones[i === 0 || i === 4 ? 2 : i === 3 ? 1 : 0] : look.reeds[0]); }
                    near.disc(cx, cy, 2, look.heart);
                }
            }
            stage.context(state.sheet).putImageData(near.picture, 0, 0);
            front.drawImage(state.sheet, 0, H - near.H);
        },

        // The Pokémon, in front of the picture. The engine shows the new one after the end.
        show(stage, all) {
            const {state} = stage;
            for (const {i, x, y, rim, scale, flip, wide, high, degrees} of state.over ? state.poses : [...state.poses].reverse()) if (all || i === 0) {
                const art = rim ? state.sunny[i][rim - 1] : this.sized(stage, i, scale);
                stage.pokemon({art, unit: 2}, x, y, {flip, wide, high, degrees: Math.round(degrees / 3) * 3});
            }
        },

        play(stage, t) {
            this.draw(stage, t);
            this.show(stage, true);
        },

        still(stage) {
            this.draw(stage, LENGTH);
            this.show(stage, false);
        },

        rest(stage, t) {
            this.draw(stage, LENGTH, t);
            this.show(stage, false);
        },
    });
})();
