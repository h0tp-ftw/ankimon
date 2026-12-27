// Too big for its box: the present has the hiccups, and every one makes it larger. It shoves the
// pop-up and the panels of the page out of the window, until its ribbon snaps and it blows up.
// Out of the smoke steps the Pokémon as a giant, one foot after the other, with a storm around its
// head and a village at its feet. One stomp blows the storm away. Then it sees the player, bends down, bumps into the
// glass of the window, and all its air goes out: it whizzes around, smaller with every pop, until
// it falls into the small present in the pop-up.
// The village stays behind the pop-up, with two enormous footprints and the lid of the present, and
// lives on: the sun goes down, windows light up, people with lanterns come to look, somebody peeps out
// from under the lid, and the small Pokémon on the hill move closer together.
(() => {
    'use strict';
    const {abs, atan2, ceil, cos, floor, hypot, max, min, PI, round, sign, sin, sqrt} = Math;

    // When what happens, in ms since the gift is here
    const SNAP = 1680;  // The ribbon
    const BOOM = 2280;
    const FEET = BOOM + 660;  // One foot comes down in the middle of a village,
    const SECOND = FEET + 270;  // and then the other.
    const WIDE = SECOND + 120;  // Back from them to all of it
    const COLOR = WIDE + 590;  // Lightning shows who it is.
    const STOMP = COLOR + 840;
    const NOTICE = STOMP + 380;
    const BEND = NOTICE + 180;
    const BUMP = BEND + 270;  // Its nose hits the glass of the window.
    const LEAK = BUMP + 560;
    const WHIZ = LEAK + 160;
    const PLOP = WHIZ + 1220;
    const LAND = PLOP + 380;
    const LID = PLOP + 400;  // It comes down last.
    const END = PLOP + 890;

    // Every color is mixed from the page's own: 'a 30 b' is 30% of a in b. Dark | light.
    const PAINT = {
        ink: '#3a1220', red: '#d8434e', pink: '#ef7078', maroon: '#ab2d3d', wine: '#7c1d32', dots: '#c2374a', cream: '#f8f4ea', oat: '#cdc3b2',
        gold: 'type-electric 78 white', spark: 'type-electric 24 white', amber: 'type-electric 45 type-fire',
        plum: 'gift-glow 9 #150719 | gift 12 #260d36',  // Outline of clouds, and the giant before there is light
        storm0: 'type-psychic 8 gift 16 bg-darker | type-psychic 24 gift 46 white', storm1: 'type-psychic 14 gift 22 bg-darker | type-psychic 34 gift 38 white', storm2: 'type-psychic 24 gift 34 bg-darker | type-psychic 48 gift 32 white',
        storm3: 'type-psychic 40 gift 44 bg-darker | type-psychic 62 gift 28 white', storm4: 'type-psychic 62 gift 60 bg-darker | type-psychic 74 type-fire 30 white', storm5: 'type-psychic 72 type-electric 78 bg-darker | type-electric 30 white',
        puff0: 'gift 48 type-psychic 46 bg-darker | gift 82 type-psychic 60 white', puff1: 'type-psychic 52 gift 74 bg-darker | type-psychic 62 gift 48 white', puff2: 'type-psychic 70 white 86 gift | type-psychic 20 white', puff3: 'type-psychic 42 white | white',
        haze0: 'gift 44 type-dragon 30 bg-dark | gift 52 type-steel 80 white', smoke0: 'gift 62 type-dark 44 bg-dark | gift 36 type-steel 70 white', smoke1: 'gift 34 type-fairy 72 bg-card | gift 22 type-fairy 46 white', smoke2: 'type-fairy 58 white 88 bg-card | type-fairy 20 white',
        dusk0: 'type-dragon 12 bg-dark | type-water 34 white', dusk1: 'type-dragon 22 bg-dark | type-water 27 white', dusk2: 'gift 24 bg-dark | type-water 20 white', dusk3: 'type-fairy 20 gift 38 bg-dark | type-water 13 white', dusk4: 'type-fairy 44 gift 46 bg-dark | type-fairy 10 white',
        dusk5: 'type-psychic 58 gift 58 bg-dark | type-fairy 20 white', dusk6: 'type-psychic 64 type-fire 66 bg-dark | type-fire 18 white', dusk7: 'type-fire 82 type-psychic 78 bg-dark | type-fire 14 type-electric 34 white', dusk8: 'type-electric 34 type-fire 88 bg-dark | type-electric 38 white',
        sun: 'type-electric 60 white | type-electric 52 white', core: 'type-electric 34 white | type-electric 82 white', haze1: 'type-fairy 34 gift 74 bg-dark | gift 16 white', haze2: 'type-psychic 44 white 40 bg-dark | white',
        far0: 'gift 40 type-water 34 bg-dark | gift 30 type-water 50 white', far1: 'type-psychic 40 gift 48 bg-dark | gift 24 white', mid0: 'type-water 34 gift 26 bg-dark | type-grass 40 type-water 52 white', mid1: 'type-psychic 28 gift 42 bg-dark | type-grass 54 type-electric 48 white',
        land0: 'type-ghost 30 bg-darker | type-grass 72 type-water 78 white', land1: 'type-ghost 48 bg-darker | type-grass 88 type-electric 72 white', land2: 'type-ghost 60 type-fairy 58 bg-darker | type-grass 40 type-electric 56 white', land3: 'type-fairy 62 type-fire 66 bg-darker | type-electric 40 white',
        near0: 'type-dragon 12 bg-darker | type-grass 78 #1c3a3a', near1: 'type-ghost 26 bg-darker | type-grass 84 #28504a', near2: 'type-ghost 52 type-fairy 44 bg-darker | type-grass 70 type-electric',
        pine0: 'type-dragon 10 bg-darker | type-grass 50 #17343c', pine1: 'type-ghost 40 type-water 36 bg-darker | type-grass 80 #1f4a40',
        roof0: 'type-fighting 50 bg-darker | type-fighting 78 black', roof1: 'type-fire 40 type-fighting 74 bg-dark | type-fire 60 type-fighting', skin: 'type-ground 42 white | type-ground 60 white', dim: 'type-dragon 26 bg-darker | type-water 50 #1c2c4c', wall0: 'type-ghost 44 bg-dark | type-ground 50 type-ghost', wall1: 'type-fairy 40 type-ground 50 bg-dark | type-ground 28 white', pane: 'type-electric 70 white | type-water 50 #1c2c4c',
        shadow: 'type-ghost 14 black | type-grass 34 #123038', dent0: 'type-dragon 8 bg-darker | type-grass 52 #1a3a3c', dent1: 'type-ghost 24 bg-darker | type-grass 66 #26504c', path: 'type-ground 46 type-ghost 40 bg-darker | type-ground 44 white',
        ember0: 'type-fire 34 #3a1220 | type-fire 62 #7c1d32', ember1: 'type-fire 58 #7c1d32 | type-fire 80 #ab2d3d',  // The fire in the smoke
        body: 'gift 34 type-dragon 26 #150719 | gift 66 type-dragon 52 #6a5a9a', rim0: 'type-electric 42 type-fairy 78 white | type-electric 26 white', rim1: 'type-fairy 72 gift 88 white | type-fairy 30 white',  // The giant against the light
        bolt: 'type-psychic 52 gift 74 bg-darker | type-fire 60 type-electric', fire: 'type-fire 60 type-psychic', ray: 'gift 40 type-fairy 50 white', white: 'white', black: 'type-ghost 14 black', alert: 'danger 30 type-fighting | type-fighting', sweat: 'type-ice 50 white', sweat2: 'type-water',
    };

    // ---------- Small tools ----------
    const chance = n => abs(sin(n * 127.1 + 3.7) * 43758.5) % 1;  // The same every time
    const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
    const part = (t, from, to) => clamp((t - from) / (to - from));
    const lerp = (from, to, k) => from + (to - from) * k;
    const bump = k => (k <= 0 || k >= 1 ? 0 : sin(k * PI));
    const out3 = k => 1 - (1 - k) ** 3;
    const smooth = k => k * k * (3 - 2 * k);
    const spring = (k, high = 0.35, turns = 1.5) => (k <= 0 ? 0 : k >= 1 ? 1 : 1 - (1 - k) ** 2 * cos(k * turns * 2 * PI) * (1 - high) - (1 - k) ** 3 * high);
    const back = (k, high = 1.7) => 1 + (high + 1) * (k - 1) ** 3 + high * (k - 1) ** 2;

    const paths = new Map();
    // A path of M, L, C and Z as rings of points
    function points(path) {
        if (paths.has(path)) return paths.get(path);
        const rings = [];
        for (const step of path.match(/[MLCZ][^MLCZ]*/g)) {
            const n = (step.slice(1).match(/-?[\d.]+/g) || []).map(Number), ring = rings.at(-1);
            if (step[0] === 'M') rings.push([n]);
            else if (step[0] === 'L') ring.push(n);
            else if (step[0] === 'C') {
                const [x, y] = ring.at(-1);
                for (let k = 1; k <= 10; k += 1) {
                    const t = k / 10, u = 1 - t;
                    ring.push([u * u * u * x + 3 * u * u * t * n[0] + 3 * u * t * t * n[2] + t * t * t * n[4], u * u * u * y + 3 * u * u * t * n[1] + 3 * u * t * t * n[3] + t * t * t * n[5]]);
                }
            }
        }
        paths.set(path, rings);
        return rings;
    }
    // A blob that isn't a circle: it has a few soft corners.
    function blob(x, y, wide, high = wide, seed = 0, turn = 0) {
        const ring = [];
        for (let n = 0; n < 26; n += 1) {
            const a = n / 26 * 2 * PI, r = 1 + 0.055 * sin(3 * a + seed * 9 + turn) + 0.045 * sin(5 * a + seed * 23);
            ring.push([x + cos(a) * wide * r, y + sin(a) * high * r]);
        }
        return [ring];
    }
    // A puff of smoke: its edge has soft bumps with a nick between them.
    function puffy(x, y, wide, high = wide, seed = 0, turn = 0) {
        if (wide < 6) return blob(x, y, wide, high, seed, turn);
        const count = wide < 14 ? 5 : 6 + floor(seed * 3), widths = Array.from({length: count}, (_, n) => 0.7 + 0.7 * chance(seed * 31 + n)), all = widths.reduce((sum, value) => sum + value), ring = [];
        let a = seed * 9 + turn * 0.4;
        for (const share of widths) {
            for (let k = 0; k < 7; k += 1) {
                const at = a + k / 7 * share / all * 2 * PI, r = 0.86 + 0.19 * sin(k / 7 * PI) ** 0.75 * (0.75 + share * 0.25);
                ring.push([x + cos(at) * wide * r, y + sin(at) * high * r]);
            }
            a += share / all * 2 * PI;
        }
        return [ring];
    }
    // A line that swells and thins: `width` says how wide it is at 0 to 1.
    function stroke(line, width) {
        const left = [], right = [];
        line.forEach(([x, y], n) => {
            const [ax, ay] = line[max(0, n - 1)], [bx, by] = line[min(line.length - 1, n + 1)], long = hypot(bx - ax, by - ay) || 1, half = width(n / (line.length - 1)) / 2;
            left.push([x - (by - ay) / long * half, y + (bx - ax) / long * half]);
            right.push([x + (by - ay) / long * half, y - (bx - ax) / long * half]);
        });
        return [[...left, ...right.reverse()]];
    }
    const box = (x, y, w, h) => [[[x, y], [x + w, y], [x + w, y + h], [x, y + h]]];

    // Draws shapes in whole cells: no cell is ever half covered.
    function makePen(stage, w, h) {
        const {dither} = stage, MOST = 24;
        const data = new ImageData(w, h), px = new Uint32Array(data.data.buffer), own = new Uint8Array(w * h);
        const sheet = stage.canvas(w, h), g = stage.context(sheet);
        const hits = new Float32Array(h * MOST), turns = new Int8Array(h * MOST), many = new Uint8Array(h);
        let [low, high] = [h, -1];
        const pen = {
            w, h, px, own, sheet,
            // `part` gives the shape a number, `inside` paints only on that one, and `share` fills only some cells.
            fill(rings, color, {part: name = 0, inside = 0, share = 1, dx = 0, dy = 0} = {}) {
                let [top, bottom] = [h, -1];
                for (const ring of rings) {
                    let [x0, y0] = ring[ring.length - 1];
                    for (const [x1, y1] of ring) {
                        const down = y1 > y0, [ax, ay, bx, by] = down ? [x0, y0 + dy, x1, y1 + dy] : [x1, y1 + dy, x0, y0 + dy];
                        const from = max(0, ceil(ay - 0.5)), to = min(h, ceil(by - 0.5));
                        if (from < to) {
                            const slope = (bx - ax) / (by - ay);
                            let x = ax + dx + (from + 0.5 - ay) * slope;
                            if (from < top) top = from;
                            if (to > bottom) bottom = to;
                            for (let y = from; y < to; y += 1, x += slope) {
                                if (many[y] >= MOST) continue;
                                let k = y * MOST + many[y];
                                for (const first = y * MOST; k > first && hits[k - 1] > x; k -= 1) { hits[k] = hits[k - 1]; turns[k] = turns[k - 1]; }
                                hits[k] = x; turns[k] = down ? 1 : -1; many[y] += 1;
                            }
                        }
                        [x0, y0] = [x1, y1];
                    }
                }
                for (let y = top; y < bottom; y += 1) {
                    let wind = 0;
                    const first = y * MOST, last = first + many[y] - 1;
                    many[y] = 0;
                    for (let k = first; k < last; k += 1) {
                        wind += turns[k];
                        if (!wind) continue;
                        const a = y * w + max(0, ceil(hits[k] - 0.5)), b = y * w + min(w, ceil(hits[k + 1] - 0.5));
                        if (a >= b) continue;
                        if (!inside && share >= 1) { px.fill(color, a, b); own.fill(name, a, b); }
                        else for (let i = a; i < b; i += 1) if ((!inside || own[i] === inside) && (share >= 1 || dither(i % w, y) < share)) { px[i] = color; if (!inside) own[i] = name; }
                    }
                }
                if (top < low) low = top;
                if (bottom > high) high = bottom;
            },
            // The same with an even outline around it
            outlined(rings, color, ink, wide, options) {
                const slant = wide * 0.71;
                for (const [dx, dy] of [[wide, 0], [-wide, 0], [0, wide], [0, -wide], [slant, slant], [-slant, slant], [slant, -slant], [-slant, -slant]]) pen.fill(rings, ink, {dx, dy});
                pen.fill(rings, color, options);
            },
            dot(x, y, color) { if (x >= 0 && y >= 0 && x < w && y < h) { px[y * w + x] = color; own[y * w + x] = 0; if (y < low) low = y; if (y >= high) high = y + 1; } },
            stamp(rows, x, y, colors, size = 1) {
                rows.forEach((row, j) => { for (let i = 0; i < row.length; i += 1) if (row[i] !== '.') for (let dy = 0; dy < size; dy += 1) for (let dx = 0; dx < size; dx += 1) pen.dot(x + i * size + dx, y + j * size + dy, colors[row[i]]); });
            },
            all() { [low, high] = [0, h]; },
            // Puts it on a canvas, and begins an empty sheet.
            put(target, x = 0, y = 0, wide = w, tall = h) {
                if (high <= low) return;
                g.putImageData(data, 0, 0, 0, low, w, high - low);
                target.drawImage(sheet, 0, low, w, high - low, x, y + low * tall / h, wide, (high - low) * tall / h);
                pen.clear();
            },
            clear() { if (high > low) { px.fill(0, low * w, high * w); own.fill(0, low * w, high * w); } [low, high] = [h, -1]; },
            // A canvas of its own with what is drawn
            copy() { const copy = stage.canvas(w, h); copy.getContext('2d').putImageData(data, 0, 0); return copy; },
            keep() { const copy = pen.copy(); pen.clear(); return copy; },
        };
        return pen;
    }

    function mixColors(stage) {
        const known = {}, colors = {};
        for (const [name, spec] of Object.entries(PAINT)) {
            const sides = spec.split(' | '), [first, ...rest] = (stage.light && sides[1] || sides[0]).split(' ').map(word => (word > 0 ? Number(word) : known[word] ||= stage.rgb(word)));
            const [r, g, b] = rest.reduce((mixed, other, n) => (n % 2 ? mixed.map((value, i) => (value * rest[n - 1] + other[i] * (100 - rest[n - 1])) / 100) : mixed), first).map(round);
            colors[name] = (255 << 24 | b << 16 | g << 8 | r) >>> 0;
            colors[`$${name}`] = `rgb(${r},${g},${b})`;
        }
        return colors;
    }

    // Twice as large with smooth edges instead of steps, in the colors that are there (after xBR)
    function smoother({w, h, px}) {
        const wide = w * 2, big = new Uint32Array(wide * h * 2), at = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : px[y * w + x]);
        const far = (a, b) => {
            if (a === b) return 0;
            const [seeA, seeB] = [a >>> 24 > 127, b >>> 24 > 127];
            if (seeA !== seeB) return 600;
            if (!seeA) return 0;
            const r = (a & 255) - (b & 255), g = (a >> 8 & 255) - (b >> 8 & 255), bl = (a >> 16 & 255) - (b >> 16 & 255);
            return abs(0.299 * r + 0.587 * g + 0.114 * bl) * 3 + abs(0.5 * bl - 0.169 * r - 0.331 * g) * 1.5 + abs(0.5 * r - 0.419 * g - 0.081 * bl) * 1.5;
        };
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const e = at(x, y);
            for (let corner = 0; corner < 4; corner += 1) {
                const sx = corner & 1 ? 1 : -1, sy = corner & 2 ? 1 : -1, f = at(x + sx, y), d = at(x, y + sy);
                let color = e;
                if (e !== f && e !== d) {
                    const i = at(x + sx, y + sy);
                    const along = far(e, at(x + sx, y - sy)) + far(e, at(x - sx, y + sy)) + far(i, at(x, y + 2 * sy)) + far(i, at(x + 2 * sx, y)) + 4 * far(d, f);
                    const across = far(d, at(x - sx, y)) + far(d, at(x + sx, y + 2 * sy)) + far(f, at(x + 2 * sx, y + sy)) + far(f, at(x, y - sy)) + 4 * far(e, i);
                    if (along < across) color = far(e, f) <= far(e, d) ? f : d;
                }
                big[(y * 2 + (corner >> 1)) * wide + x * 2 + (corner & 1)] = color;
            }
        }
        return {w: wide, h: h * 2, px: big};
    }

    // ---------- The present ----------
    const BOW = ['M38.5 17.5C35 12 30 6.6 25.6 7C21.8 7.4 21 12 23.4 15C26.4 18.4 33.6 19.4 38.5 17.5Z', 'M35 15.4C32 12.6 29.4 10.4 27 10.6C25.2 10.8 25 13 26.4 14.2C28.6 15.9 32 16.2 35 15.4Z', 'M37 12.6C38.4 11.4 41.6 11.4 43 12.6L43.8 18.8L36.2 18.8Z'];
    const mirror = ring => ring.map(([x, y]) => [80 - x, y]).reverse();
    // Where light breaks out of it, one after the other
    const CRACKS = [[[14, 63], [19, 58], [17, 53], [24, 49]], [[66, 62], [60, 57], [63, 51], [56, 47], [58, 43]], [[12, 38], [17, 42], [16, 47]], [[68, 37], [62, 40], [64, 45]], [[28, 62], [29, 57], [25, 54]], [[52, 34], [55, 39], [51, 43]], [[23, 35], [27, 39], [24, 43], [29, 46]]];
    const steps = (from, to, every) => { const count = max(1, round(abs(to - from) / every)); return Array.from({length: count + 1}, (_, n) => lerp(from, to, n / count)); };
    const slab = (left, top, right, bottom, every = 2.5) => [[...steps(left, right, every).map(u => [u, top]), ...steps(top, bottom, every).slice(1).map(v => [right, v]), ...steps(right, left, every).slice(1).map(u => [u, bottom]), ...steps(bottom, top, every).slice(1, -1).map(v => [left, v])]];
    const [BODY, LIDDED] = [slab(10.5, 30.5, 69.5, 65), slab(5.5, 18.5, 74.5, 31.2)];

    // x, y: the middle of its foot. s: cells for each of its 80 units. `puff`: how blown up it is, and
    // `belt` how much the ribbon holds it back.
    function drawPresent(pen, C, {x, y, s, sx = 1, sy = 1, tilt = 0, puff = 0, belt = 1, lift = 0, cracks = 0, glow = 0, ribbon = true, bow = 0, body: whole = true, wind = null}) {
        const [turn, over] = [cos(tilt), sin(tilt)], line = clamp(s * 0.95, 1, 6), rich = s > 1.6;
        const set = (u, v) => { const [dx, dy] = [(u - 40) * s * sx, (v - 65) * s * sy]; return [x + dx * turn - dy * over, y + dx * over + dy * turn]; };
        // Between the ribbon and the edge it swells, like a belly over a belt.
        const belly = d => lerp((1 - clamp(abs(d)) ** 2) ** 0.65, sin(PI * clamp((abs(d) - 0.17) / 0.83)) ** 0.8, belt);
        const body = ([u, v]) => {
            const d = (u - 40) / 30, q = clamp((v - 30.5) / 34.5);
            return set(u + d * puff * 11 * sin(PI * q) ** 0.75, v - puff * (belly(d) * 6 * (1 - q) + 4.5 * abs(d) ** 3 * q * q) + puff * belly(d) * 1.6 * q * (belt * 0.5 + 0.5));
        };
        const cap = ([u, v]) => {
            const d = (u - 40) / 35, q = (v - 18.5) / 12.7;
            return set(u + d * puff * (3 + 4 * sin(PI * clamp(q))), v - lift - puff * (belly(d * 1.1) * (9 - 2.4 * q) - 3 * abs(d) ** 4));
        };
        const by = (how, rings) => rings.map(ring => ring.map(how));
        const drawBody = () => {
            pen.outlined(by(body, BODY), C.red, C.ink, line, {part: 1});
            const inside = {inside: 1};
            if (rich) for (let row = 0; row < 5; row += 1) for (let n = 0; n < 8; n += 1) {  // Wrapping paper with a pattern
                const [u, v] = [11 + n * 8.6 + (row % 2) * 4.3, 37 + row * 6.4];
                pen.fill(by(body, [[[u, v - 1.9], [u + 1.5, v], [u, v + 1.9], [u - 1.5, v]]]), C.dots, inside);
            }
            pen.fill(by(body, slab(10.5, 30.5, 69.5, 33.5 + puff * 1.5)), C.maroon, inside);
            pen.fill(by(body, slab(66.6 - puff * 3, 30.5, 72, 66)), C.maroon, inside);
            pen.fill(by(body, slab(8, 62.6 - puff * 1.6, 70, 67)), C.maroon, inside);
            pen.fill(by(body, slab(9, 33, 12.3 + puff * 0.8, 63 - puff * 2)), C.pink, inside);
            if (rich && puff > 0.25) {
                // A gleam on each half, and folds where the ribbon is too tight
                for (const [u, k] of [[17.5, 1], [51.5, 0.8]]) pen.fill(by(body, [[[u, 37], [u + 5 * k, 35.6], [u + 7 * k, 36.6], [u + 3 * k, 39], [u + 1.6 * k, 45], [u, 47], [u - 1.2, 43]]]), C.pink, inside);
                if (ribbon) for (const side of [-1, 1]) for (const [v, long] of [[38, 5], [44, 7], [50, 7.5], [56, 6]]) pen.fill(by(body, [[[40 + side * 5, v - 0.9 * belt], [40 + side * (6 + long * puff), v + (v - 48) * 0.22], [40 + side * 5, v + 0.9 * belt]]]), C.maroon, inside);
            }
            if (ribbon) {
                const slim = 6 - puff * belt * 1.1;
                pen.fill(by(body, slab(40 - slim, 29, 40 + slim, 67)), C.maroon, inside);
                pen.fill(by(body, slab(41 - slim, 29, 39 + slim, 67)), C.cream, inside);
                pen.fill(by(body, slab(38 + slim * 0.4, 29, 39 + slim, 67)), C.oat, inside);
            }
            CRACKS.forEach((crack, n) => {
                const open = clamp(cracks - n);
                if (!open) return;
                const way = crack.slice(0, max(2, ceil(crack.length * open))).map(body);
                pen.fill(stroke(way, k => s * (1 - k * 0.8) * (1.5 + 2.6 * open)), C.gold, inside);
                pen.fill(stroke(way, k => s * (1 - k) * (0.6 + 1.6 * open)), C.spark, inside);
            });
            // Light in the gap under the lid
            if (lift > 0.4 || glow > 0) {
                const gap = [[...steps(8, 72, 4).map(u => cap([u, 30.8])), ...steps(71, 9, 4).map(u => body([u, 32 + glow * 1.5]))]];
                pen.outlined(gap, C.gold, C.ink, line * 0.6);
                pen.fill([[...steps(9, 71, 4).map(u => cap([u, 31])), ...steps(63, 17, 4).map(u => body([u, 31.2 + glow * 0.6]))]], C.spark);
            }
        };
        const drawCap = () => {
            pen.outlined(by(cap, LIDDED), C.red, C.ink, line, {part: 2});
            const top = {inside: 2};
            if (rich) for (let n = 0; n < 9; n += 1) pen.fill(by(cap, [[[9 + n * 7.8, 22.6], [10.5 + n * 7.8, 24.6], [9 + n * 7.8, 26.6], [7.5 + n * 7.8, 24.6]]]), C.dots, top);
            pen.fill(by(cap, slab(4, 28.9 - puff * 0.6, 76, 33)), C.maroon, top);
            pen.fill(by(cap, slab(71.6 - puff, 17, 77, 33)), C.maroon, top);
            pen.fill(by(cap, slab(4, 16, 74, 20.8)), C.pink, top);
            pen.fill(by(cap, slab(4, 18, 8, 29)), C.pink, top);
            if (ribbon) {
                pen.fill(by(cap, slab(34, 16, 46, 33)), C.maroon, top);
                pen.fill(by(cap, slab(35, 16, 45, 33)), C.cream, top);
                pen.fill(by(cap, slab(41.6, 16, 45, 33)), C.oat, top);
            }
            if (bow < 1) {
                const [bx, by0] = cap([40, 18.5]);
                drawBow(pen, C, bx, by0, s * sx, s * sy, tilt + bow * 0.6, line, 1, wind);
            }
        };
        if (whole) drawBody();
        drawCap();
    }
    function drawBow(pen, C, x, y, wide, high, tilt, line, spread = 1, wind = null) {
        const [turn, over] = [cos(tilt), sin(tilt)];
        const place = rings => rings.map(ring => ring.map(at => { const [u, v] = wind ? wind(at) : at, [dx, dy] = [(u - 40) * wide * spread, (v - 18.8) * high]; return [x + dx * turn - dy * over, y + dx * over + dy * turn]; }));
        const [loop, hole, knot] = BOW.map(points);
        for (const side of [ring => ring, mirror]) {
            const [outer, inner] = [place(loop.map(side)), place(hole.map(side))];
            pen.outlined(outer, C.cream, C.ink, line * 0.9, {part: 3});
            pen.fill(outer, C.oat, {inside: 3, dy: high * 6.4});
            pen.fill(outer, C.oat, {inside: 3, dy: -high * 6.8});
            pen.outlined(inner, high < 2.2 ? 0 : C.wine, C.ink, line * 0.5);
        }
        pen.outlined(place(knot), C.cream, C.ink, line * 0.9, {part: 4});
        pen.fill(place([[[41.4, 10], [45, 10], [45, 20], [41.4, 20]]]), C.oat, {inside: 4});
    }

    // ---------- Clouds and smoke ----------
    // Billows with one outline around all of them, a light edge on each, and shade below
    function drawBillows(pen, puffs, [ink, deep, mid, light], line) {
        for (const {x, y, r, high = r, seed, turn = 0} of puffs) pen.fill(puffy(x, y, r + line, high + line, seed, turn), ink);
        puffs.forEach(({x, y, r, high = r, seed, turn = 0}, n) => {
            const name = 20 + n % 200, shape = puffy(x, y, r, high, seed, turn), inside = {inside: name};
            pen.fill(shape, light, {part: name});
            pen.fill(shape, mid, {...inside, dx: max(1, r * 0.13), dy: max(1, high * 0.17)});
            pen.fill(shape, deep, {...inside, dx: r * 0.34, dy: high * 0.62});
        });
    }
    const cloudWidths = W => [0.1, 0.15, 0.21, 0.28].map((share, size) => round(max(34 + size * 16, W * share)));
    const cloudHigh = wide => ceil(wide * 0.46);
    // `boil` turns its billows, a little and slowly.
    function drawCloud(pen, C, wide, seed, boil = 0) {
        const high = cloudHigh(wide), foot = high * 0.7, count = 6;
        const puffs = Array.from({length: count}, (_, n) => {
            const d = (n + 0.5) / count * 2 - 1, r = wide * (0.05 + 0.115 * (1 - d * d) * (0.65 + 0.7 * chance(seed * 7 + n)));
            return {x: wide * (0.5 + d * 0.27), y: foot - r * 0.55, r, high: r * 0.92, seed: chance(seed + n * 3), turn: n % 2 ? boil : -boil};
        }).sort((one, two) => one.y - one.r * 0.4 - two.y + two.r * 0.4);
        // Long tails, as it is torn along
        const tail = [[wide * 0.01, foot - wide * 0.005], [wide * 0.2, foot - wide * 0.05], [wide * 0.5, foot - wide * 0.07], [wide * 0.8, foot - wide * 0.045], [wide * 0.99, foot + wide * 0.02], [wide * 0.76, foot + wide * 0.045], [wide * 0.5, foot + wide * 0.055], [wide * 0.22, foot + wide * 0.03]];
        pen.outlined([tail], C.puff0, C.plum, 1.2);
        drawBillows(pen, puffs, [C.plum, C.puff0, C.puff1, C.puff2], 1.2);
    }
    function makeCloud(stage, C, wide, seed) {
        const pen = makePen(stage, wide, cloudHigh(wide));
        drawCloud(pen, C, wide, seed);
        return pen.keep();
    }
    const cloudAt = (n, turn, count) => { const a = turn + (n + 0.35 * chance(n * 3.3)) / count * 2 * PI; return [a, sin(a)]; };
    const cloudSize = (deep, big, sizes) => clamp(floor((deep * 0.5 + 0.5) * big * sizes), 0, sizes - 1);
    // Clouds that go around in a ring, the far half behind and the near half in front of what is in it
    function drawRing(g, S, near, {x, y, wide, high, turn, count, big = 1}) {
        const {clouds} = S;
        const order = [];
        for (let n = 0; n < count; n += 1) {
            const [a, deep] = cloudAt(n, turn, count);
            if ((deep > 0.12) === near) order.push([deep, a, n]);
        }
        order.sort((one, two) => one[0] - two[0]);
        for (const [deep, a, n] of order) {
            const size = cloudSize(deep, big, clouds.length), image = clouds[size][n % clouds[size].length];
            g.drawImage(image, round(x + cos(a) * wide - image.width / 2), round(y + deep * high - image.height * 0.6 + (chance(n * 5.1) - 0.5) * high * 0.5));
        }
    }
    function drawBolt(pen, C, [x0, y0], [x1, y1], seed, wide, grown = 1) {
        const line = [];
        for (let n = 0; n <= 9; n += 1) line.push([lerp(x0, x1, n / 9) + (n % 9 ? (chance(seed + n * 1.31) - 0.5) * abs(y1 - y0 || 60) * 0.26 * (n % 2 ? 1 : -1) : 0), lerp(y0, y1, n / 9)]);
        const seen = line.slice(0, max(2, ceil(10 * grown)));
        const arms = [3, 5].map(at => [line[at], [lerp(line[at][0], line[at][0] + (at % 4 ? 1 : -1) * wide * 7, 1), line[at][1] + wide * 5], [line[at][0] + (at % 4 ? 1 : -1) * wide * 9, line[at][1] + wide * 12]]);
        const shapes = [stroke(seen, k => wide * (1.15 - k * 0.8)), ...(grown > 0.6 ? arms.map(arm => stroke(arm, k => wide * 0.6 * (1.05 - k))) : [])];
        for (const shape of shapes) for (const [dx, dy] of [[1.6, 0], [-1.6, 0], [0, 1.6], [0, -1.6]]) pen.fill(shape, C.bolt, {dx, dy});
        for (const shape of shapes) pen.fill(shape, C.spark);
    }

    // ---------- The land ----------
    const HOUSES = [
        ['......c.....', '...RRRcRR...', '..RrrrrrRR..', '.RrrrrrrrRR.', 'RrrrrrrrrrRR', '.wwwwwwwwWW.', '.wwoowwooWW.', '.wwoowwooWW.', '.wwwwwwwwWW.'],
        ['....RR....', '...RrrR...', '..RrrrrR..', '.RrrrrrrR.', 'RrrrrrrrrR', '.wwwwwwWW.', '.wwoowwWW.', '.wwoowwWW.', '.wwwwwwWW.', '.woowooWW.', '.woowooWW.', '.wwwwwwWW.'],
        ['............c...', '..RRRRRRRRRRcR..', '.RrrrrrrrrrrrRR.', 'RrrrrrrrrrrrrrRR', '.wwwwwwwwwwwwWW.', '.woowwddwwoowWW.', '.woowwddwwoowWW.', '.wwwwwddwwwwwWW.'],
        ['....g....', '....R....', '...rRR...', '...rRR...', '..rrRRR..', '..rrRRR..', '.rrrRRRR.', '..wwwWW..', '..wowWW..', '..wowWW..', '..wwwWW..', '..wwwWW..', '..wddWW..', '..wddWW..'],
    ];
    const FLAT = ['...r..........c.....', '.RrrrrrrrRRRRRRcR...', 'RrrwrrooRRrrrrRRRRrR'];

    function plan(stage) {
        const {W, H, cell} = stage, bottom = (stage.box.y + stage.box.h) / cell, rest = H - bottom;
        return {W, H, cell, x: round(W / 2), horizon: round(bottom + rest * 0.08), foot: round(bottom + rest * 0.5), near: round(bottom + rest * 0.76), ring: round(max(16, stage.box.y / cell * 0.5)), narrow: W < 300};
    }
    const waves = (x, seed) => sin(x / 41 + seed) * 0.6 + sin(x / 17 + seed * 2.3) * 0.3 + sin(x / 7.3 + seed * 5) * 0.1;

    // A footprint: the pad and the toes in front of it, from -1 to 1
    const oval = (x, y, wide, high, turn) => Array.from({length: 20}, (_, n) => { const a = n / 20 * 2 * PI, [u, v] = [cos(a) * wide, sin(a) * high * (1 + 0.12 * sin(a))]; return [x + u * cos(turn) - v * sin(turn), y + u * sin(turn) + v * cos(turn)]; });
    const PAW = [points('M-0.5 -0.62C-0.44 -0.98 -0.2 -0.98 0 -0.88C0.2 -0.98 0.44 -0.98 0.5 -0.62C0.56 -0.3 0.3 -0.2 0.2 -0.02C0.1 0.1 -0.1 0.1 -0.2 -0.02C-0.3 -0.2 -0.56 -0.3 -0.5 -0.62Z')[0],
        oval(-0.8, -0.08, 0.17, 0.3, 0.5), oval(-0.31, 0.5, 0.18, 0.34, 0.15), oval(0.31, 0.5, 0.18, 0.34, -0.15), oval(0.8, -0.08, 0.17, 0.3, -0.5)];

    // The village, once whole and once with what the giant leaves: `dents` are [middle, half width].
    // `bend` is how far the wind bends the trees. Without `corners`, the large ones in front are left out.
    function drawLand(stage, C, G, dents, bend = 0, corners = true) {
        const {W, H, horizon, foot, near, x: middle, narrow} = G, deep = H + 24;
        const [far, close] = [makePen(stage, W, deep), makePen(stage, W, deep)], {dither} = stage, trees = [], houses = [];
        // Mountains with a light and a dark side
        for (let n = 0, x = -10; x < W + 40; n += 1) {
            const wide = 34 + 46 * chance(n + 0.2), high = wide * (0.42 + 0.3 * chance(n + 0.6)), top = [x + wide * 0.5, horizon + 6 - high];
            far.fill([[[x - wide * 0.3, horizon + 8], top, [x + wide * 1.3, horizon + 8]]], C.far0);
            far.fill([[[x - wide * 0.3, horizon + 8], top, [top[0] + wide * 0.06, top[1] + high * 0.3], [top[0] - wide * 0.07, top[1] + high * 0.45], [top[0] + wide * 0.03, top[1] + high * 0.7], [top[0] - wide * 0.1, horizon + 8]]], C.far1);
            x += wide * (0.55 + 0.35 * chance(n + 0.9));
        }
        const column = (pen, x, top, tone) => { for (let y = max(0, round(top)); y < deep; y += 1) pen.dot(x, y, tone(y - round(top), y)); };
        const edge = x => horizon + 5 - 4 * waves(x, 1.3);
        const plain = x => horizon + 13 - 3.5 * waves(x * 0.8, 4);
        const ridge = x => near - 4 * waves(x * 0.7, 2.2) - 5 * exp(x);
        const exp = x => Math.exp(-(((x - middle) / (W * 0.2)) ** 2));
        for (let x = 0; x < W; x += 1) {
            column(far, x, edge(x), d => (d < 1 || dither(x, d) > 0.35 + d / 9 ? C.mid1 : C.mid0));
            const top = plain(x);
            column(far, x, top, (d, y) => {
                const k = (y - top) / (deep - top), patch = sin(x / 23 + y / 5.5) + sin(x / 11 - y / 3.7) * 0.6;
                return d < 1 ? C.land3 : patch > 0.95 ? C.land2 : k * 1.9 + dither(x, y) * 0.55 - 0.2 > 1 ? C.land0 : C.land1;
            });
            column(close, x, ridge(x), (d, y) => (d < 1 ? C.near2 : d < 3 + 2 * dither(x, y) && chance(x * 0.7 + floor(d / 2)) > 0.3 ? C.near1 : d + dither(x, y) * 14 > 26 ? C.near0 : dither(x, y) + d / 40 < 0.42 ? C.near1 : C.near0));
            if (chance(x * 2.3) > 0.72) {  // Grass
                for (let k = 1; k < 2 + 2 * chance(x); k += 1) close.dot(x + (k > 1 ? sign(bend) : 0), round(ridge(x)) - k, C.near2);
                trees.push({x, y: round(ridge(x)), tall: 3, near: true});
            }
        }
        // A road from the village to the front
        for (let y = round(plain(middle)) + 3; y < near + 8; y += 1) {
            const k = (y - horizon) / (near - horizon), at = middle - W * 0.2 + W * 0.1 * k + sin(k * 6) * 9 * (1 - k * 0.3), half = 1 + k * 4;
            for (let x = round(at - half); x < at + half; x += 1) if (dither(x, y) < 0.85) far.dot(x, y, C.path);
        }
        // What the giant leaves behind
        for (const [n0, [at, half, down = 0]] of (dents || []).entries()) {
            const all = dents.length > 1, high = clamp(half * (all ? 0.62 : 0.32), 4, (H - foot) * 0.34), [x, y] = [middle + at, foot - high * 0.3 + down], line = 1.6 + half * 0.03;
            // The pad, and four toes that point to the front
            const holes = all ? PAW.map(ring => ring.map(([u, v]) => [x + u * half * (1 + v * 0.1), y + v * high])) : [blob(x, y, half, high, 0.4)[0]];
            for (const hole of holes) for (const [dx, dy] of [[-line, 0], [line, 0], [0, -line * 0.6], [line * 0.7, line * 0.6], [-line * 0.7, line * 0.6]]) far.fill([hole], C.land2, {dx, dy});
            for (const hole of holes) far.fill([hole], C.land3, {dy: line * 1.2});  // The near edge catches the light.
            for (const hole of holes) far.fill([hole], C.dent0, {part: 9});
            for (const hole of holes) far.fill([hole], C.dent1, {inside: 9, dy: max(2, high * 0.2)});
            if (!all) for (let n = 0; n < 9; n += 1) {  // Cracks around it
                const a = n / 9 * 2 * PI + chance(n + at) * 0.5, from = [x + cos(a) * (half + line), y + sin(a) * (high + line)], long = 0.25 + 0.35 * chance(n * 3 + at);
                far.fill(stroke([from, [from[0] + cos(a + 0.4) * half * long * 0.5, from[1] + sin(a + 0.4) * high * long * 0.6], [from[0] + cos(a) * half * long, from[1] + sin(a) * high * long * 1.3]], k => 2.4 * (1.1 - k)), C.dent0);
            }
        }
        // Houses and trees from far to near
        const colors = {r: C.roof1, R: C.roof0, w: C.wall1, W: C.wall0, o: C.pane, d: C.black, c: C.wall0, g: C.gold}, things = [];
        const hidden = (at, y) => (dents || []).some(([x, half, down = 0]) => {  // Nothing stands in a footprint or right in front of it.
            const high = half * (dents.length > 1 ? 0.6 : 0.32);
            return abs(at - middle - x) < half * 1.1 + 6 && y > foot + down - high * 1.6 && y < foot + down + high * 1.1 + 14;
        });
        const count = narrow ? 11 : round(W / 21);
        for (let n = 0; n < count; n += 1) {
            const k = (n + 0.5 + 0.5 * (chance(n * 1.7) - 0.5)) / count, y = round(lerp(plain(k * W) + 7, near - 5, chance(n * 2.9 + 0.4) ** 1.3)), rows = HOUSES[floor(chance(n * 4.7) * 4)];
            things.push({x: k * W, y, wide: rows[0].length / 2, draw(pen) {
                if (hidden(k * W, y)) return;
                const left = round(k * W - rows[0].length / 2), top = y - rows.length, lit = chance(n * 6.1 + 0.2) > 0.6;
                pen.stamp(rows, left, top, lit ? colors : {...colors, o: C.dim});
                houses.push({n, left, top, rows, y, lit, near: pen === close});
            }});
        }
        for (let n = 0; n < W / 3.4; n += 1) {
            const x = chance(n * 1.3 + 0.1) * W, y = round(lerp(plain(x) + 2, near + 2, chance(n * 0.7 + 0.5) ** 1.5)), tall = round(6 + (y - horizon) * 0.09 + 5 * chance(n * 3.1));
            if (things.some(other => other.rows !== 0 && abs(other.x - x) < other.wide + 3 && abs(other.y - y) < 9) || hidden(x, y)) continue;
            things.push({x, y, wide: 1, rows: 0, draw(pen) { drawPine(pen, C, x, y, tall, bend); trees.push({x: round(x), y, tall, near: pen === close}); }});
        }
        things.sort((one, two) => one.y - two.y).forEach(thing => thing.draw(thing.y > foot + 1 ? close : far));
        if (dents) for (const [at, half, down = 0] of dents.slice(0, 1)) far.stamp(FLAT, round(middle + at - 10), round(foot + down - half * (dents.length > 1 ? 0.41 : 0.1)), colors);  // Somebody was not at home.
        // In front of the giant: the ridge again over the feet of the things that stand behind it
        for (let x = 0; x < W; x += 1) for (let y = round(ridge(x)) + 2; y < deep; y += 1) if (close.px[y * W + x] === C.pine0 && y > ridge(x) + 13) close.dot(x, y, C.near0);
        const large = (narrow ? [[6, 26], [W - 5, 22]] : [[9, 46], [26, 33], [W - 8, 42], [W - 29, 30], [W - 46, 24]]).map(([x, tall]) => ({x, y: round(ridge(x)) + 12, tall}));
        if (corners) for (const {x, y, tall} of large) drawPine(close, C, x, y, tall);
        // The windows and chimneys that can be seen, as [x, y]
        for (const house of houses) {
            const {left, top, rows, near: front} = house, seen = (sign, color) => rows.flatMap((row, j) => [...row].map((c, i) => [left + i, top + j, c])).filter(([x, y, c]) => c === sign && x >= 0 && x < W && (front ? close : far).px[y * W + x] === color && (front || !close.px[y * W + x]));
            [house.panes, house.chimney] = [seen('o', house.lit ? C.pane : C.dim), seen('c', C.wall0)[0]];
        }
        return {far: far.keep(), close: close.keep(), ridge, trees, houses, large, plain};
    }
    const leaning = (tall, y, bend) => round(bend * ((tall - y) / tall) ** 1.5 * max(1, tall / 11));
    function drawPine(pen, C, x, foot, tall, bend = 0) {
        for (let y = 0; y < tall; y += 1) {
            const over = bend && leaning(tall, y, bend);
            const bough = (y / max(3, tall / 5)) % 1, half = y > tall - 3 ? 0.8 : (y / tall * 0.62 + bough * 0.38) * tall * 0.33;
            for (let dx = -ceil(half); dx <= half; dx += 1) if (abs(dx) <= half) pen.dot(round(x + dx) + over, round(foot - tall + y), dx < -half * 0.2 && bough > 0.3 && y < tall - 3 ? C.pine1 : C.pine0);
        }
    }
    // Later the sun is somewhere else: it goes down in the evening, and up in the morning.
    const sunAt = (G, light, later) => ({x: G.W * (G.narrow ? 0.78 : 0.85), y: G.horizon - 9 + later * (light ? -min(48, G.horizon * 0.2) : 10), r: G.narrow ? 11 : 17});
    function skyLevel(x, y, {W, H, horizon}, sun, light, later) {
        const down = min(1, y / horizon), glow = Math.exp(-hypot((x - sun.x) / W * 1.5, (y - sun.y) / H * 2.1) * 2.6);
        return down ** 1.5 * 7.2 + glow * 2 - 0.4 - later * (light ? 1.5 * down : 0.4 + 1.3 * down);
    }
    // The first stars. More come later.
    const starsIn = ({W, horizon}, from, to) => Array.from({length: to - from}, (_, i) => { const n = from + i; return {n, x: round(chance(n + 0.3) * W), y: round(chance(n + 0.8) ** 1.6 * horizon * 0.62), large: chance(n) > 0.8}; });
    const firstStars = G => ceil(G.W / 7);
    // Thin clouds, lit from below
    const streaksIn = ({W, horizon, narrow}) => Array.from({length: narrow ? 4 : 9}, (_, n) => ({x: chance(n * 1.9 + 0.2) * W, y: horizon * (0.52 + 0.4 * chance(n * 2.7)), wide: W * (0.06 + 0.1 * chance(n * 3.3)) + 14, high: 1.2 + 1.6 * chance(n)}));
    function drawStreak(pen, C, {x, y, wide, high}) {
        pen.fill([[[x - wide, y], [x - wide * 0.3, y - high], [x + wide * 0.4, y - high * 0.8], [x + wide, y + 0.6], [x + wide * 0.2, y + high]]], C.haze1);
        pen.fill([[[x - wide * 0.6, y + 0.6], [x + wide * 0.4, y + 0.2], [x + wide * 0.7, y + 0.8], [x + wide * 0.1, y + high]]], C.haze2);
    }
    function drawSun(pen, C, {x, y, r}) {
        const disc = size => [Array.from({length: 36}, (_, n) => [x + cos(n / 18 * PI) * size, y + sin(n / 18 * PI) * size])];
        pen.fill(disc(r), C.sun);
        pen.fill(disc(r * 0.76), C.core);
    }
    const duskOf = C => [0, 1, 2, 3, 4, 5, 6, 7, 8].map(n => C[`dusk${n}`]);
    function drawSkies(stage, C, G) {
        const {W, H, horizon, x: middle, ring} = G, {dither, light} = stage, [calm, storm, lit] = [1, 2, 3].map(() => makePen(stage, W, H));
        const dusk = duskOf(C), dark = [0, 1, 2, 3, 4, 5].map(n => C[`storm${n}`]), sun = sunAt(G, light, 0);
        for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) {
            const i = y * W + x, down = min(1, y / horizon);
            calm.px[i] = dusk[clamp(floor(skyLevel(x, y, G, sun, light, 0) + dither(x, y)), 0, 8)];
            const dx = (x - middle) / W * 2, dy = (y - ring) / H * 3.4, far = hypot(dx, dy), arms = sin(atan2(dy, dx) * 3 + far * 7.5);
            const fire = Math.exp(-(((x - middle) / W / 0.36) ** 2));
            const level = down ** 2.2 * (2.2 + 2.8 * fire) + 0.75 + arms * 0.8 * (1 - down ** 3) + dither(x, y) - 0.5, halo = Math.exp(-(((x - middle) / W / 0.27) ** 2) - (((y - horizon * 0.62) / horizon / 0.62) ** 2));
            storm.px[i] = dark[clamp(floor(level), 0, 5)];
            lit.px[i] = dark[clamp(floor(level + halo * 3.1), 0, 5)];  // Behind the giant it is brighter.
        }
        calm.all(); storm.all(); lit.all();
        const plain = calm.copy();  // Without anything that moves in the end
        if (!light) for (const {x, y, large} of starsIn(G, 0, firstStars(G))) calm.dot(x, y, large ? C.white : C.haze2);
        drawSun(calm, C, sun);
        for (const streak of streaksIn(G)) drawStreak(calm, C, streak);
        return {plain, calm: calm.keep(), storm: storm.keep(), glow: lit.keep()};
    }

    // ---------- The giant ----------
    const pixels = image => ({w: image.width, h: image.height, px: new Uint32Array(image.getContext('2d').getImageData(0, 0, image.width, image.height).data.buffer)});
    // Its picture eight times as large, in color and as a shape before lightning
    function* paintGiant(stage, C) {
        const {mon, canvas, context, tinted} = stage, S = stage.state;
        let art = pixels(mon.image);
        [S.steps, S.head] = [findFeet(art), findHead(art)];
        art = pixels(stage.smooth(mon.image));  // First by the rule that keeps single pixels, like pupils
        yield;
        for (let n = 0; n < 2; n += 1) { art = smoother(art); yield; }
        const whole = canvas(art.w, art.h);
        whole.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(art.px.buffer), art.w, art.h), 0, 0);
        const edge = (color, dx, dy, alpha) => {  // The rim that is left when the shape moves away from itself
            const rim = tinted(whole, color), g = context(rim);
            g.globalCompositeOperation = 'destination-out';
            g.drawImage(whole, dx, dy);
            return {rim, alpha};
        };
        const layered = (base, rims) => {
            const copy = canvas(art.w, art.h), g = context(copy);
            g.drawImage(base, 0, 0);
            for (const {rim, alpha} of rims) { g.globalAlpha = alpha; g.drawImage(rim, 0, 0); }
            return copy;
        };
        const size = min(art.w, art.h);
        yield;
        S.color = layered(whole, [edge(C.$plum, -size * 0.1, -size * 0.07, 0.34)]);
        yield;
        const dark = tinted(whole, C.$body, stage.light ? 0.86 : 0.91);
        S.dark = layered(dark, [edge(C.$plum, -size * 0.09, -size * 0.06, 0.5), edge(C.$rim1, -size * 0.022, size * 0.012, 1), edge(C.$rim0, size * 0.024, size * 0.026, 1)]);
        yield;
        S.struck = layered(dark, [edge(C.$rim1, -size * 0.036, size * 0.022, 1), edge(C.$spark, size * 0.042, size * 0.04, 1)]);
        S.tops = outlineOf(pixels(mon.image));
        yield;
        leaveLand(stage);
    }
    // Its head: the middle of what is on top once everything thin is gone, like ears, horns and tails.
    // From its middle and from its foot, as parts of its width and height
    function findHead({w, h, px}) {
        const thin = max(2, round(min(w, h) * 0.075)), full = (x, y) => x >= 0 && y >= 0 && x < w && y < h && px[y * w + x] >>> 24 > 127;
        let [top, count, sumX, sumY, left, right] = [-1, 0, 0, 0, w, 0];
        for (let y = 0; y < h && (top < 0 || y < top + h * 0.3); y += 1) for (let x = 0; x < w; x += 1) {
            if (![[0, 0], [-thin, 0], [thin, 0], [0, -thin], [0, thin], [-thin * 0.7, -thin * 0.7], [thin * 0.7, -thin * 0.7], [-thin * 0.7, thin * 0.7], [thin * 0.7, thin * 0.7]].every(([dx, dy]) => full(round(x + dx), round(y + dy)))) continue;
            if (top < 0) top = y;
            [count, sumX, sumY, left, right] = [count + 1, sumX + x, sumY + y, min(left, x), max(right, x)];
        }
        return count ? {x: sumX / count / w - 0.5, up: 1 - sumY / count / h, half: (right - left + 2 * thin) / 2 / w} : {x: 0, up: 0.7, half: 0.4};
    }
    // Its upper edge, for what lies on it: [from its middle, from its foot] as parts of its width and height
    function outlineOf({w, h, px}) {
        const tops = [];
        for (let n = 0; n < 40; n += 1) {
            const x = floor((n + 0.5) / 40 * w);
            for (let y = 0; y < h * 0.7; y += 1) if (px[y * w + x] >>> 24 > 127) { tops.push([(x + 0.5) / w - 0.5, 1 - y / h]); break; }
        }
        return tops;
    }
    // Where it touches the ground: [middle, half width] in pixels of its picture, from its middle
    function findFeet({w, h, px}) {
        const feet = [];
        let from = -1;
        for (let x = 0; x <= w; x += 1) {
            let low = 0;
            if (x < w) for (let y = h - 1; y > h * 0.8 && !low; y -= 1) if (px[y * w + x] >>> 24 > 127) low = y;
            const down = x < w && low >= h - max(3, h * 0.07);
            if (down && from < 0) from = x;
            if (!down && from >= 0) { if (feet.length && from - feet.at(-1)[1] < 2) feet.at(-1)[1] = x; else feet.push([from, x]); from = -1; }
        }
        const large = feet.sort((one, two) => two[1] - two[0] - one[1] + one[0]).slice(0, 2);
        if (!large.length) return [[0, w / 2]];
        const [left, right] = [min(...large.map(foot => foot[0])), max(...large.map(foot => foot[1]))];
        // Something without legs leaves one hole, and everybody else two footprints.
        if (large.length < 2 && right - left > w * 0.45) return [[(left + right) / 2 - w / 2, (right - left) / 2]];
        return [[left, 1], [right, -1]].map(([at, side]) => { const half = max(w * 0.1, (large.length > 1 ? large.find(foot => foot[side > 0 ? 0 : 1] === at) : [left, (left + right) / 2]).reduce((a, b) => b - a) / 2); return [at + side * half - w / 2 - side * w * 0.04, half]; });
    }
    // x is its middle and y its foot, s the cells for one pixel of its picture. With `lean`, its upper part
    // comes closer to the window.
    function drawGiant(g, image, mon, {x, y, s, sx = 1, sy = 1, lean = 0, rock = 0, about = 0, swipe = 0}) {
        const [wide, tall] = [mon.w * s * sx, mon.h * s * sy];
        if (rock) {  // It stands on one foot.
            g.save();
            g.translate(about, y);
            g.rotate(rock);
            drawGiant(g, image, mon, {x: x - about, y: 0, s, sx, sy});
            g.restore();
        } else if (swipe) for (let n = 0; n < 30; n += 1) {  // The light falls on it from the left.
            const [from, to] = [round(tall * n / 30), round(tall * (n + 1) / 30)], share = clamp(swipe * 1.35 - 0.35 * n / 30);
            g.drawImage(image, 0, image.height * n / 30, image.width * share, image.height / 30, round(x - wide / 2), round(y - tall) + from, round(wide * share), to - from);
        } else if (!lean) g.drawImage(image, round(x - wide / 2), round(y - tall), round(wide), round(tall));
        else {
            const strip = 3, rise = v => tall * v * (1 - lean * 0.3 * v);
            const parts = ceil(rise(1) / strip);
            let v = 0;
            for (let n = 0; n < parts; n += 1) {
                const to = min(1, v + strip / tall / (1 - lean * 0.6 * v)), big = 1 + lean * v ** 1.6;
                g.drawImage(image, 0, floor(image.height * (1 - to)), image.width, max(1, ceil(image.height * (to - v))), round(x - wide * big / 2), round(y - (n + 1) * strip), round(wide * big), strip);
                v = to;
                if (v >= 1) break;
            }
        }
    }

    // ---------- Getting ready ----------
    const CROWD = [[54, 0.09], [25, 0.2], [133, 0.33], [7, 0.67], [39, 0.8], [1, 0.92]];  // Number, and where it stands
    async function load(stage) {
        const S = stage.state, C = S.C = mixColors(stage), G = S.G = plan(stage), {W, H} = G;
        S.pen = makePen(stage, W, H);
        S.fine = makePen(stage, 420, 330);  // For the present while it is small, in pixels of the window
        S.low = stage.layer(false, 1);
        S.sharp = stage.layer(true, 1);
        Object.assign(S, drawSkies(stage, C, G));
        S.stormPx = new Uint32Array(S.storm.getContext('2d').getImageData(0, 0, W, H).data.buffer);
        S.land = drawLand(stage, C, G);
        S.clouds = cloudWidths(W).map((wide, size) => [1, 2, 3].map(seed => makeCloud(stage, C, wide, seed + size * 3)));
        S.ball = await wholeBall(stage);
        // In a large window the small Pokémon are twice as large.
        const larger = image => { if (!image || G.cell < 3) return image; const copy = stage.canvas(image.width * 2, image.height * 2); stage.context(copy).drawImage(image, 0, 0, copy.width, copy.height); return copy; };
        S.balloon = larger(await stage.sprite(425));
        S.last = {s: 1, puff: 0, sx: 1, sy: 1, glow: 0};
        // Everybody is seen from behind. When the sprites are hidden, Poké Balls sit there.
        S.crowd = (await Promise.all((G.narrow ? CROWD.filter((_, n) => n % 3 !== 2) : CROWD).map(async ([number, at], n) => {
            const behind = larger(await stage.sprite(number, {back: true}) || S.ball);
            return behind && {number, n, behind, x: round(at * stage.w), y: seatOf(stage, at * stage.w, n)};
        }))).filter(Boolean);
    }

    // Where somebody sits on the hill at x, in px
    const seatOf = ({h, state: {G, land}}, x, n) => min(h - 6, round((land.ridge(x / G.cell) + 13 + 6 * chance(n)) * G.cell));
    // The Poké Ball of the page, for when the sprites are hidden. In stage.mon it can be squeezed.
    async function wholeBall(stage) {
        const image = await stage.partOf('.ball', 36, 36), ball = image && stage.canvas(36, 36);
        if (ball) stage.context(ball).drawImage(image, 0, 0);
        return ball;
    }
    // The gift is known. Also when the show is skipped, before anything is drawn
    function meet(stage) {
        const S = stage.state;
        for (const place of [stage.box, stage.present, stage.rest]) place.y -= S.kick || 0;  // They were measured in the middle of a hiccup.
        stage.rim -= S.kick || 0;
        S.kick = 0;
        const {mon, rest} = stage;
        if (!mon.ball || !S.ball || mon.w === 36) return;
        stage.mon = {...mon, image: S.ball, w: 36, h: 36};
        stage.rest = {x: round(rest.x + rest.w / 2 - 18), y: rest.y + rest.h - 36, w: 36, h: 36};
    }

    // ---------- While the server answers: hiccups ----------
    const HIC = 760;
    function hiccup(t) {
        const n = floor(t / HIC), q = t % HIC, strong = min(0.5, 0.14 + 0.09 * n), rest = 1 + min(0.16, 0.03 * n);
        const [ready, up, down] = [part(q, 0, 150), part(q, 150, 250), part(q, 330, 620)];
        const size = up <= 0 ? 0 : down <= 0 ? back(up, 3) : 1 - spring(down, 0.2, 1.2);
        const squash = bump(part(q, 0, 210)) * 0.12;
        return {n, q, s: rest + size * strong, puff: size * (0.35 + strong * 1.3) + 0.12 * min(1, n / 5), sx: 1 + squash * 0.7 - size * 0.03, sy: 1 - squash + size * 0.05, glow: size > 0.3 ? strong * 5 * size : 0, lift: max(0, size) * strong * 7, ready, strong, kick: size,
            tilt: down > 0 && down < 1 ? sin(down * 15) * 0.07 * (1 - down) : 0, cracks: size > 0.6 ? min(3, n * 0.5) : 0};
    }
    function wait(stage, t) {
        const {state: S, dom, set: style, present} = stage, h = S.last = hiccup(t);
        style(dom.present, {visibility: 'hidden'});
        drawFine(stage, S.sharp, present.x + 40, present.y + 65 + round(clamp(h.kick, 0, 1.4) * h.strong * 14), h);
        const kick = S.kick = round(clamp(h.kick, 0, 1.4) * h.strong * 14);
        style(dom.box, {transform: kick ? `translateY(${kick}px)` : 'none'});
        dom.codes.forEach((code, i) => {  // A wave runs through the code.
            const high = bump(part(h.q - 170 - abs(i - 5.5) * 26, 0, 190)) * (4 + h.strong * 34);
            style(code, {transform: high ? `translateY(${-round(high)}px)` : 'none'});
        });
        sparks(stage, S.sharp, t, h);
    }
    // Drops of light fly out of the lid with every hiccup.
    function sparks(stage, g, t, h) {
        const {state: {C}, present} = stage;
        if (h.q < 190 || h.q > 700) return;
        const q = (h.q - 190) / 1000, count = 5 + min(9, h.n * 2);
        for (let n = 0; n < count; n += 1) {
            const seed = n + h.n * 17, side = chance(seed) * 2 - 1, x = present.x + 40 + side * (30 + 190 * q * (0.5 + chance(seed + 0.4))), y = present.y + 26 - (170 + 190 * chance(seed + 0.2)) * q + 760 * q * q, size = q > 0.36 ? 2 : 4;
            g.fillStyle = n % 3 ? C.$gold : C.$puff2;
            g.fillRect(round(x / 2) * 2, round(y / 2) * 2, size, size);
        }
    }
    function drawFine(stage, g, x, y, how) {
        const {fine, C} = stage.state;
        drawPresent(fine, C, {...how, x: 210, y: 320});
        fine.put(g, round(x) - 210, round(y) - 320);
    }

    // ---------- It grows ----------
    const HEAVES = [[0, 120, 360], [400, 520, 770], [810, 960, 1230]];  // From, swells at, until
    function begin(stage) {
        const {state: S, h, w, dom, present} = stage;
        S.paint = paintGiant(stage, S.C);
        stage.set(dom.present, {visibility: ''});
        const most = max(min(h * 0.93 / 77, w * 1.1 / 80), 3);  // px for one of its units
        S.sizes = [S.last.s, min(3.1, most * 0.45), lerp(min(3.1, most * 0.45), most, 0.45), most];
        S.panels = [...dom.page.querySelectorAll('.sidebar, .page > h2, .tabs, #stats-section, #team-section, #recent-section, #badges-section, #profile-help')].map((element, n) => {
            const {left, top, width, height} = element.getBoundingClientRect(), [x, y] = [left + width / 2, top + height / 2];
            const [dx, dy] = [(x - present.x - 40) / (width / 2 + 120), (y - present.y - 20) / (height / 2 + 100)];
            return {element, n, x, y, wide: width / 2, high: height / 2, across: abs(dx) > abs(dy), side: [sign(dx) || 1, sign(dy) || 1]};
        }).filter(panel => panel.wide && panel.high);
        for (const element of dom.page.querySelectorAll('.content-scroll')) stage.set(element, {overflow: element.scrollTop ? 'hidden' : 'visible'});
        for (const element of dom.page.querySelectorAll('.main-content')) stage.set(element, {position: 'relative'});
    }
    function growth(stage, t) {
        const {state: S} = stage;
        let [s, squash, stretch, puff] = [S.sizes[0], 0, 0, lerp(S.last.puff, 0.3, part(t, 0, 150))];
        HEAVES.forEach(([from, at, to], n) => {
            if (t < from) return;
            squash = bump(part(t, from, at + 40)) * 0.13;
            const k = part(t, at, to);
            s = lerp(s, S.sizes[n + 1], spring(k, 0.3, 1.1));
            stretch = bump(part(t, at, at + 170)) * 0.12;
            puff = lerp([0.3, 0.42, 0.55][n], [0.42, 0.55, 0.72][n], k) + bump(k) * 0.35;
        });
        const strain = part(t, 1230, SNAP), blown = t > SNAP ? spring(part(t, SNAP, SNAP + 380), 0.1, 2) : 0;
        const breath = smooth(part(t, SNAP + 330, BOOM - 40));
        puff += strain * 0.2 + blown * 0.75 - breath * 1.1;
        const shake = t < SNAP ? strain : 0.35;
        return {s: s * (1 + 0.03 * strain + 0.06 * blown - 0.2 * breath), puff, sx: 1 + squash * 0.8 - stretch * 0.4, sy: 1 - squash + stretch, belt: 1 - blown * 0.9,
            cracks: t < BOOM - 330 ? strain * 6.4 + blown * 0.6 : (1 - breath) * 7, lift: 1.5 + strain * 3 + blown * 2 - breath * 4, glow: 1 + strain * 2.5 - breath * 3.5, ribbon: t < SNAP, strain, breath, blown, shake};
    }
    function before(stage, t, n) {
        const {state: S, dom, set: style, light, present, w, h, W, H, cell, back: under, front} = stage, {pen, C} = S;
        const how = growth(stage, t), size = how.s, settle = smooth(part(t, 180, 1150));
        const x = lerp(present.x + 40, w / 2, settle), y = lerp(present.y + 66, h * 0.985, settle), wobble = how.shake * (n % 2 ? 1 : -1);
        // Its light falls on the page.
        const shade = lerp(light ? 0.5 : 0.8, light ? 0.06 : 0.2, part(t, 60, 420));
        style(dom.popUp, {background: light ? `rgba(31,35,40,${shade.toFixed(2)})` : `rgba(8,10,12,${shade.toFixed(2)})`});
        // It shoves away what is in its way.
        const [half, tall] = [size * (33 + how.puff * 8), size * (34 + how.puff * 4)], at = y - tall;
        for (const panel of S.panels) {
            const gap = panel.across ? half + panel.wide - abs(panel.x - x) : tall + panel.high - abs(panel.y - at);
            const met = panel.across ? tall + panel.high - abs(panel.y - at) : half + panel.wide - abs(panel.x - x);
            panel.gone = max(panel.gone || 0, met > 0 ? gap * smooth(part(t, 20, 320)) : 0);
            const [sx, sy] = panel.side, far = panel.gone + 420 * part(t, 950, 1330) ** 2, slip = far * 0.16;
            const [dx, dy] = panel.across ? [sx * far, sy * slip] : [sx * slip, sy * far];
            const turn = clamp(far * 0.045, 0, 13) * (panel.across ? sx * sy : -sx * sy) * (panel.n % 3 ? 1 : 0.6);
            if (far) style(panel.element, {transform: `translate(${round(dx)}px, ${round(dy)}px) rotate(${turn.toFixed(1)}deg)`});
        }
        const jolt = HEAVES.reduce((most, [, from]) => most + bump(part(t, from, from + 180)) * 9, 0);
        style(dom.page, {transform: `translate(${round(wobble * 1.5)}px, ${round(jolt)}px)`});
        // The pop-up is kicked, tips over and falls out of the window. Later it looks over the edge.
        const kicked = part(t, 40, 200), fall = max(0, t - 200) / 1000, out = h - stage.box.y + 60, peek = peeks(t, SNAP + 260, BOOM - 20);
        style(dom.box, peek === null ? {transform: `translate(${round(-fall * 120)}px, ${round(min(out + 200, -bump(kicked) * 26 + fall * fall * 2600))}px) rotate(${(-kicked * 3 - fall * 34).toFixed(1)}deg)`}
            : {transform: `translate(${round(w * 0.24)}px, ${round(h - stage.box.y + 8 - peek * 118)}px) rotate(${(peek * 5).toFixed(1)}deg)`});
        // A storm gathers around it.
        const pour = part(t, 780, 1380);
        if (pour >= 1) under.drawImage(S.storm, 0, 0);
        else if (pour > 0) {
            for (let cx = 0; cx < W; cx += 1) {
                const edge = (H + 130) * pour * (1 + 0.24 * ((cx / W * 2 - 1) ** 2)) - 50 + 13 * waves(cx, t / 300);
                for (let cy = 0; cy < min(H, edge); cy += 1) if ((edge - cy) / 46 > stage.dither(cx, cy)) pen.px[cy * W + cx] = S.stormPx[cy * W + cx];
            }
            pen.all();
            pen.put(under);
        }
        const gather = out3(part(t, 690, 1400)), ring = {x: W / 2, y: H * 0.6, wide: W * lerp(0.95, 0.48, gather), high: H * lerp(0.5, 0.36, gather), turn: t * 0.0016, count: 14, big: 1.2};
        if (t > 690) drawRing(under, S, false, ring);
        const g = t < 640 ? front : under;
        // Rays from inside it
        const power = part(t, 120, 1380) * (1 - how.breath);
        if (power > 0.05) {
            for (let i = 0; i < 9 && power * (1 - how.breath) > 0.14; i += 1) {
                const a = i / 9 * 2 * PI + t * 0.00035, long = hypot(W, H), spread = (0.05 + 0.07 * chance(i)) * (0.1 + 0.9 * power) * (1 - how.breath), [rx, ry] = [x / cell, (y - size * 34) / cell];
                pen.fill([[[rx, ry], [rx + cos(a - spread) * long, ry + sin(a - spread) * long], [rx + cos(a + spread) * long, ry + sin(a + spread) * long]]], C.ray);
            }
            g.globalAlpha = light ? 0.34 : 0.2;
            pen.put(g);
            g.globalAlpha = 1;
        }
        if (how.strain > 0.25 && t < BOOM - 300) bolts(stage, t, S);
        const args = {...how, s: size / cell, x: x / cell + wobble * 0.8, y: y / cell, bow: t > SNAP ? 1 : 0};
        if (size < 2.1 && t < 550) drawFine(stage, S.sharp, x, y - 1, {...how, s: size});
        else drawPresent(pen, C, args);
        if (t > SNAP) whip(pen, C, args, t - SNAP);
        pen.put(g);
        if (t > 690) drawRing(g, S, true, ring);
    }
    function peeks(t, from, to) {
        if (t < from || t > to) return null;
        const up = smooth(part(t, from, from + 170)), more = smooth(part(t, from + 210, from + 290)), down = part(t, to - 80, to - 10);
        return (up * 0.62 + more * 0.38) * (1 - down * down);
    }
    function bolts(stage, t, S) {
        const {pen, C, G: {W, H}} = S, beat = floor(t / 210), q = (t % 210) / 210;
        if (q > 0.6) return;
        const side = beat % 2 ? 1 : -1, x = W * (0.5 + side * (0.36 + 0.1 * chance(beat)));
        drawBolt(pen, C, [x, H * 0.2], [x + side * W * 0.05 * (chance(beat + 0.5) - 0.3), H * (0.75 + 0.2 * chance(beat + 0.7))], beat, W / 130 + 1, part(q, 0, 0.2) || 0.2);
    }
    // The ribbon breaks in the middle, and both ends lash out.
    function whip(pen, C, {x, y, s}, q) {
        const p = q / 430;
        if (p < 1.35) for (const [from, begin, to, side] of [[14, PI / 2, -PI * 0.42, 1], [64, -PI / 2, PI * 0.2, -1]]) {
            const line = [];
            let [px, py] = [x + side * p * p * s * 26, y + (from - 65) * s - p * p * s * 34 * (side > 0 ? 1 : 0.4)];
            for (let i = 0; i <= 16; i += 1) {
                line.push([px, py]);
                const k = smooth(clamp(p * 2.3 - i / 16)), a = lerp(begin, side > 0 ? to : PI - to, k) + sin(i * 0.55 - q * 0.03) * 0.7 * bump(p / 1.35);
                [px, py] = [px + cos(a) * s * 1.95, py + sin(a) * s * 1.95];
            }
            pen.outlined(stroke(line, k => s * 9 * (1 - 0.25 * k)), C.cream, C.ink, clamp(s * 0.8, 1, 5), {part: 8});
            pen.fill(stroke(line.map(([a, b]) => [a + s * 2.6, b + s * 1.2]), k => s * 4 * (1 - 0.25 * k)), C.oat, {inside: 8});
        }
        const up = q / 300;  // The bow hops off.
        if (up < 1.6) drawBow(pen, C, x + s * 14 * up * up, y - s * (47 + 9 + 66 * up - 12 * up * up), s, s, up * 1.9, clamp(s * 0.85, 1, 5), 1 + 0.2 * sin(q / 30));
    }

    // ---------- It blows up ----------
    function drawSmoke(stage, g, q) {
        const {state: {pen, C}, W, H} = stage, reach = hypot(W, H) * 0.52, puffs = [];
        for (let n = 0; n < 34; n += 1) {
            const a = n * 2.4, far = sqrt((n + 0.5) / 34), born = 34 * far, k = out3(part(q, born - 30, born + 190)), leave = 200 + 220 * far + 80 * chance(n), gone = part(q, leave, leave + 300);
            if (!k || gone >= 1) continue;
            const r = (H * 0.1 + reach * 0.17) * (0.8 + 0.5 * chance(n * 1.9)) * (0.35 + 0.65 * k) * (1 - gone * gone);
            puffs.push({x: W / 2 + cos(a) * W * 0.56 * far * k * (1 + 0.35 * gone), y: H * 0.56 + sin(a) * H * 0.56 * far * k - gone * H * 0.12, r, high: r * 0.94, seed: n * 0.37 % 1, turn: q / 260 * (n % 2 ? 1 : -1)});
        }
        puffs.sort((one, two) => one.y - two.y);
        // Fire at first, then smoke
        drawBillows(pen, puffs, q < 90 ? [C.ink, C.ember1, C.fire, C.amber] : q < 175 ? [C.ink, C.ember0, C.ember1, C.fire] : q < 260 ? [C.plum, C.puff0, C.ember1, C.puff1] : [C.plum, C.haze0, C.puff0, C.smoke1], 3);
        pen.put(g);
    }
    function drawDebris(stage, g, q) {
        const {state: {pen, C, sizes}, W, H, cell} = stage, s = sizes[3] / cell, k = q / 1000;
        for (let n = 0; n < 46; n += 1) {  // Confetti
            const a = -PI * chance(n * 1.7), speed = (0.5 + 0.9 * chance(n + 0.4)) * H * 1.7, x = W / 2 + cos(a) * speed * k * 1.1, y = H * 0.6 + sin(a) * speed * k + H * 1.5 * k * k, flip = abs(sin(q / 90 + n));
            pen.fill(box(round(x), round(y), 3 + n % 3, max(1, round((3 + n % 2) * flip))), [C.gold, C.puff2, C.cream, C.red, C.puff1][n % 5]);
        }
        for (let n = 0; n < 11; n += 1) {  // Pieces of the box, closer and closer
            const a = n / 11 * 2 * PI + 0.3, far = (H * 0.2 + H * 1.7 * k), size = s * (7 + 5 * chance(n)) * (0.7 + 2.4 * k), [x, y] = [W / 2 + cos(a) * far * 1.25, H * 0.56 + sin(a) * far + H * 0.8 * k * k];
            const spin = q / 170 * (n % 2 ? 1 : -1) + n, flip = cos(q / 120 + n * 2), shape = [[-1, -0.7], [0.1, -0.9], [0.9, -0.5], [0.7, 0.2], [1, 0.8], [0, 0.6], [-0.6, 0.9], [-0.8, 0.1]];
            const ring = [shape.map(([u, v]) => { const [dx, dy] = [u * size, v * size * flip]; return [x + dx * cos(spin) - dy * sin(spin), y + dx * sin(spin) + dy * cos(spin)]; })];
            pen.outlined(ring, flip > 0 ? C.red : C.wine, C.ink, clamp(s, 2, 5), {part: 7});
            pen.fill(ring, flip > 0 ? C.pink : C.maroon, {inside: 7, dx: -size * 0.5, dy: -size * 0.55 * abs(flip)});
        }
        pen.put(g);
        if (q < 420) { // The lid flies up, and won't be seen for a while.
            const up = q / 420;
            drawPresent(pen, C, {body: false, x: W * (0.5 - 0.14 * up), y: H * 1.1 - H * 1.5 * up + s * 20, s: s * (1 - 0.35 * up), tilt: -up * 2.2, puff: 0.2, lift: 0});
            pen.put(g);
        }
    }

    // ---------- The land with the giant ----------
    const giantSize = ({mon}, {W, foot, ring}) => round(min((foot - ring * 0.62) / mon.h, W * 0.92 / mon.w, 9) * 4) / 4;
    const jolt = (q, high, slow) => (q > 0 && q < 620 ? high * Math.exp(-q / slow) * cos(q / 24) : 0);
    function camera(stage, t) {
        const {state: {G}, mon, W, H} = stage, s = giantSize(stage, G), away = smooth(part(t, WIDE, WIDE + 420));
        const near = clamp(min(H * 0.8 / (mon.h * s * 0.62), W * 1.35 / (mon.w * s)), 1.15, 2.2);  // From its feet to the middle of its body
        const z = lerp(near, 1, away), shown = lerp(0.8 * H, G.foot, away);
        const quake = t < STOMP ? jolt(t - FEET, 7, 80) + jolt(t - SECOND, 12, 120) : jolt(t - STOMP, 9, 190);
        return {z, x: round(G.x - G.x * z), y: round(shown - G.foot * z) + round(quake)};
    }
    const leaveLand = stage => (stage.state.after ||= drawLand(stage, stage.state.C, stage.state.G, dentsOf(stage)));
    function dentsOf(stage) {
        const {mon, state: {G}} = stage, S = stage.state, s = giantSize(stage, G);
        S.steps ||= findFeet(pixels(mon.image));
        if (S.steps.length < 2) return [[S.steps[0][0] * s, clamp(S.steps[0][1] * s * 1.12, G.W * 0.08, G.W * 0.3)]];
        const [left, right] = [...S.steps].sort((one, two) => one[0] - two[0]).map(([x]) => x * s), half = clamp(mon.w * s * 0.14, G.W * 0.06, G.W * 0.08), apart = half * 1.2;
        return [[min(left, -apart), half, -(G.H - G.foot) * 0.13], [max(right, apart), half * 1.1, (G.H - G.foot) * 0.04]];
    }
    // How far the shock lifts the ground
    function heave(G, x, q) {
        const far = abs(x - G.x), behind = q * G.W * 0.0014 - far, high = clamp(G.H * 0.045, 9, 18);
        return round((behind > 0 && behind < 70 ? high * sin(behind / 70 * PI) * Math.exp(-far / G.W * 1.2) : 0) - (behind > 70 && behind < 120 ? high * 0.35 * sin((behind - 70) / 50 * PI) : 0));
    }
    // `g` has cells, and `fine` pixels of the window. At the end both are one canvas.
    function drawScene(stage, t, g, fine, unit) {
        const {state: S, W, H, cell, mon} = stage, {pen, C, G} = S, view = camera(stage, t), q = t - STOMP, {z} = view;
        const aim = () => g.setTransform(z * unit, 0, 0, z * unit, view.x * unit, view.y * unit), flat = () => g.setTransform(unit, 0, 0, unit, 0, 0);
        const s = giantSize(stage, G), top = G.foot - mon.h * s;
        // The sky. The stomp blows the storm away.
        flat();
        const open = out3(part(q, 20, 560)) * 1.25;
        if (open < 1.24) g.drawImage(S.glow, 0, 0);
        if (open >= 1.24) g.drawImage(S.calm, 0, 0);
        else if (open > 0) for (let y = 0; y < H; y += 1) {
            const dy = (y - G.foot) / H / 1.5, half = open * open - dy * dy > 0 ? round(sqrt(open * open - dy * dy) * W * 0.9 + 5 * waves(y, 2)) : 0;
            if (half > 0) {
                const x = max(0, G.x - half), wide = min(W, G.x + half) - x, rim = round(4 + 5 * (1 - open));
                g.fillStyle = C.$puff3;
                g.fillRect(G.x - half - rim, y, half * 2 + rim * 2, 1);
                g.fillStyle = C.$puff2;
                g.fillRect(G.x - half - rim * 3, y, rim * 2, 1);
                g.fillRect(G.x + half + rim, y, rim * 2, 1);
                g.drawImage(S.calm, x, y, wide, 1, x, y, wide, 1);
            }
        }
        const ring = ringAt(stage, t, top);
        const giant = giantAt(stage, t);
        aim();
        drawRing(g, S, false, ring);
        if (giant) drawRing(g, S, true, ring);  // All of it stays behind its head.
        if (t >= COLOR - 84 && t < COLOR + 42) {  // Lightning on both sides, behind it
            const grown = part(t, COLOR - 126, COLOR - 50), wide = W / 150 + 1;
            drawBolt(pen, C, [W * 0.17, ring.y], [W * 0.1, G.horizon + 8], 3, wide, grown);
            drawBolt(pen, C, [W * 0.84, ring.y], [W * 0.9, G.horizon + 12], 8, wide * 0.8, grown);
            pen.put(g);
        }
        const {far, close} = t > FEET ? leaveLand(stage) : S.land;
        const slide = image => {
            if (q <= 0 || q > 900) return g.drawImage(image, 0, 0);
            for (let x = 0; x < W; x += 3) g.drawImage(image, x, 0, 3, image.height, x, -heave(G, x, q), 3, image.height);
        };
        slide(far);
        if (t < SECOND && t > FEET && S.steps.length > 1) g.drawImage(S.land.far, G.x, 0, W, far.height, G.x, 0, W, far.height);  // The other foot is still in the air.
        if (t >= LID - 260) drawLid(stage, g, t);
        if (giant && !giant.close) {
            const above = clamp((G.foot - giant.y) / H / 0.9);  // Its shadow is there first.
            pen.fill(blob(giant.x, G.foot, mon.w * s * 0.44 * (1 - above * 0.75), 7 * (1 - above * 0.7), 0.3), C.shadow, {share: t < FEET ? 0.95 - above * 0.5 : 0.62});
            pen.put(g);
            drawGiant(g, giant.image, mon, giant);
            if (t >= COLOR && t < COLOR + 126) drawGiant(g, S.color, mon, {...giant, swipe: part(t, COLOR - 42, COLOR + 126)});
            if (t > SECOND && t < COLOR + 42) drawCrumbs(stage, g, t, giant);
        }
        slide(close);
        if (!giant) drawRing(g, S, true, ring);
        if (q > 0 && q < 760) drawShock(stage, g, q);
        else if (t > FEET && t < SECOND + 640) {
            const [left, right] = footing(stage);
            drawShock(stage, g, t - FEET, 0.6, left, 4, 0.034);
            drawShock(stage, g, t - SECOND, 0.95, right, 6, 0.036);
        }
        fine.setTransform(1, 0, 0, 1, 0, 0);
        drawCrowd(stage, t, fine, view, cell);
    }
    function ringAt({state: {G}, W, H}, t, top) {
        const q = t - STOMP, spread = q < 0 ? 0 : spring(part(q, 40, 1100), 0.25, 0.8), slow = t < STOMP ? t * 0.0011 : STOMP * 0.0011 + 0.5 * out3(part(q, 0, 2600));
        return {x: G.x, y: lerp(max(12, top + 2), G.ring, spread), wide: W * lerp(0.36, 0.475, spread), high: H * lerp(0.075, 0.085, spread), turn: slow, count: G.narrow ? 9 : 13, big: lerp(1, 0.95, spread)};
    }
    // What lay on it falls down when it steps on the ground, and when it shakes itself.
    function drawCrumbs(stage, g, t, giant) {
        const {state: {pen, C, G, tops}, mon} = stage, dust = [];
        for (let n = 0; n < 60; n += 1) {
            const q = (t - (n < 24 ? SECOND + 6 * n : WIDE + 180 + 9 * (n - 24))) / 1000;
            if (q < 0 || !tops.length) continue;
            const [u, v] = tops[floor(chance(n * 3.7) * tops.length)], x = giant.x + u * mon.w * giant.s * (1 + q * 0.35 * chance(n)) + 2 * sin(q * 9 + n), y = giant.y - v * mon.h * giant.s - 30 * q + 330 * q * q;
            if (y > G.foot + 12 * chance(n + 0.6)) continue;
            if (n % 6 === 0) { if (q < 0.42) dust.push({x, y: y - 3, r: 2 + 5 * sin(q / 0.42 * PI), seed: n * 0.13 % 1}); continue; }
            const flat = 1 + 2 * abs(sin(q * 11 + n));
            pen.fill(box(round(x), round(y), 2 + n % 3, round(flat)), [C.cream, C.red, C.pink, C.rim1, C.gold][n % 5]);
        }
        drawBillows(pen, dust, [C.plum, C.smoke0, C.smoke1, C.smoke2], 1);
        pen.put(g);
    }
    function drawShock(stage, g, q, size = 1, at = 0, most = 7, apart = 0.08) {
        const {state: {pen, C, G}, W, H} = stage, puffs = [], front = q * W * 0.0014;
        if (q <= 0) return;
        for (const side of [-1, 1]) for (let n = 0; n < most; n += 1) {
            const old = part(q, n * 34, n * 34 + 420), far = min(front, W * apart * (n + 1.2));
            if (old <= 0 || old >= 1) continue;
            const r = size * H * 0.055 * (1.1 - n * 0.06) * (0.75 + 0.5 * chance(n * 3.1 + side)) * sin(old * PI) ** 0.7;
            puffs.push({x: G.x + at + side * (far + n * 60 * apart), y: G.foot + 5 - r * 0.6 - old * 9, r, seed: n * 0.21 + (side > 0 ? 0.4 : 0)});
        }
        drawBillows(pen, puffs, [C.plum, C.smoke0, C.smoke1, C.smoke2], 1.6);
        pen.put(g);
    }
    const lidAt = G => ({s: G.narrow ? 0.86 : clamp(G.W / 380, 1.3, 2.2), x: G.W * 0.17, foot: lerp(G.horizon, G.near, 0.52), tilt: 0.09});
    function drawLid(stage, g, t) {
        const {state: {pen, C, G}} = stage, {s, x, foot} = lidAt(G), k = part(t, LID - 260, LID), q = t - LID;
        const squash = q > 0 ? bump(part(q, 0, 140)) * 0.22 : 0, y = lerp(-60, foot, k * k) - bump(part(q, 120, 260)) * 5, tilt = k < 1 ? -0.5 + 0.35 * k : lerp(-0.02, 0.09, smooth(part(q, 120, 260)));
        if (q >= 0) pen.fill(blob(x, foot + 1, s * 38, 4, 0.7), C.dent0);
        drawPresent(pen, C, {body: false, x, y: y + s * 34 * (1 - squash), s, tilt, sx: 1 + squash * 0.6, sy: 1 - squash});
        if (q > 0 && q < 400) {
            const old = q / 400, r = 9 * sin(old * PI) ** 0.7;
            drawBillows(pen, [-1.3, -0.8, 0.8, 1.3].map((side, n) => ({x: x + side * s * (30 + 14 * old), y: foot - r * 0.4 - old * 5, r: r * (abs(side) > 1 ? 0.7 : 1), seed: n * 0.3})), [C.plum, C.smoke0, C.smoke1, C.smoke2], 1.4);
        }
        pen.put(g);
    }
    // Small Pokémon on the hill in front, who see it all. They look at the village to the end.
    function drawCrowd(stage, t, g, view, cell) {
        const {state: S, w} = stage, hop = (at, high, long) => { const k = part(t, at, at + long); return 4 * high * k * (1 - k); };
        for (const {n, behind, x, y} of S.crowd) {
            const [px, py] = [(view.x * cell + x * view.z), (view.y * cell + y * view.z)], far = abs(x - w / 2) / w;
            const struck = STOMP + far * 700;  // When the shock is there
            const up = hop(FEET + 20 + far * 160, 13, 200) + hop(SECOND + 20 + far * 160, 26, 280) + hop(COLOR + 60 + n * 25, 12, 220) + hop(struck, 74 + 26 * chance(n), 520) + hop(struck + 520, 14, 200) + hop(LID + 20 + far * 200, 26, 300) + hop(PLOP + 330 + n * 50, 12, 220) + hop(LID + 190 + n * 12, 9, 160);
            const duck = smooth(part(t, BEND + 20 + n * 16, BEND + 170 + n * 16)) * (1 - smooth(part(t, WHIZ + 60 + n * 40, WHIZ + 260 + n * 40)));
            const image = behind, shiver = t < LEAK && up === 0 && t > FEET - 200 ? (floor(t / 84 + n) % 2 ? 1 : 0) : 0;
            const tall = round(image.height * (1 - duck * 0.42)), wide = image.width;
            g.drawImage(image, round(px - wide * view.z / 2) + shiver, round(py - (tall + up) * view.z), round(wide * view.z), round(tall * view.z));
        }
    }
    // Where its left and its right foot are, from its middle
    function footing(stage) {
        const {mon, state: {steps, G}} = stage, s = giantSize(stage, G), at = steps.map(([x]) => x * s).sort((one, two) => one - two);
        return at.length > 1 ? at : [at[0] - steps[0][1] * s * 0.8, at[0] + steps[0][1] * s * 0.8];
    }
    // It comes down on its left foot, tips over to the right one, and shakes off what lies on it.
    function step({state: {G, steps}, ...stage}, t, it) {
        const [left, right] = footing({...stage, state: {G, steps}}), high = clamp(15 / (right - left), 0.1, 0.24), q = t - SECOND, shake = part(t, WIDE + 170, WIDE + 460);
        const fall = part(t, FEET - 170, FEET), tip = part(t, FEET + 70, SECOND);
        it.y -= stage.H * 1.1 * (1 - fall);
        it.rock = q < 0 ? -high * (1 - tip * tip) : 0.05 * Math.exp(-q / 130) * sin(q / 50) + 0.035 * bump(shake) * sin(shake * 5 * PI);
        it.about = G.x + (it.rock < 0 ? left : right);
        for (const [since, hard] of [[t - FEET, 0.06], [q, 0.12]]) if (since >= 0 && since < 300) { const k = (1 - since / 300) ** 2; it.sy -= hard * k; it.sx += hard * 0.55 * k; }
        const deep = smooth(part(t, COLOR - 200, COLOR - 20));  // It breathes in.
        it.sy += 0.035 * deep; it.sx += 0.015 * deep;
    }
    // What the giant does. null when it is no giant any more.
    function giantAt(stage, t) {
        const {state: S, mon, W, H} = stage, {G} = S, s = giantSize(stage, G);
        if (t >= WHIZ) return null;
        const it = {x: G.x, y: G.foot + 4, s, sx: 1, sy: 1, lean: 0, turn: 0, image: t < COLOR - 84 ? S.dark : t < COLOR + 126 ? S.struck : S.color};
        const breath = sin(t / 260) * 0.008;
        it.sy += breath;
        if (t < COLOR) step(stage, t, it);
        // It crouches, jumps and lands with all its weight.
        const crouch = smooth(part(t, STOMP - 560, STOMP - 330)) * (1 - part(t, STOMP - 330, STOMP - 270)), air = part(t, STOMP - 320, STOMP), hit = part(t, STOMP, STOMP + 420);
        const proud = bump(part(t, COLOR, COLOR + 420));  // It draws itself up when the light falls on it.
        it.sy += proud * 0.05 - crouch * 0.16 + bump(air) * 0.06;
        it.sx += -proud * 0.02 + crouch * 0.09 - bump(air) * 0.04;
        it.y -= air > 0 && air < 1 ? H * 0.13 * 4 * air ** 1.15 * (1 - air) : 0;
        if (hit > 0 && hit < 1) { const k = (1 - hit) ** 2 * cos(hit * 14); it.sy -= 0.2 * k; it.sx += 0.12 * k; }
        it.sy += 0.05 * bump(part(t, BEND - 110, BEND + 60));
        // It bends down to the window, faster and faster, and bumps into the glass.
        const bend = part(t, BEND, BUMP), q = t - BUMP;
        if (bend > 0) {
            const k = bend ** 1.7, hurt = q > 0 ? (1 - part(q, 0, 420)) ** 2 * cos(q / 38) : 0;
            const large = clamp(min(H * 0.8, W * 0.9) / (S.head.half * 2 * mon.w * s * 1.25), W < H ? 1.35 : 1.75, 2.7);  // Its head fills the window.
            it.close = true;
            it.s = s * (1 + (large - 1) * k) * (1 - 0.09 * bump(part(q, 40, 480)));
            it.lean = 0.42 * k;
            it.sx += 0.1 * hurt; it.sy -= 0.1 * hurt;
            // Its face comes to the middle of the window.
            const {x, up} = S.head, tall = mon.h * it.s * it.sy;
            it.x = lerp(it.x, W * 0.5 - x * mon.w * it.s * (1 + it.lean * up ** 1.6) * 0.85, k);
            it.y = lerp(it.y, H * 0.42 + tall * up * (1 - it.lean * 0.3 * up), k) + (q > 0 ? round(9 * Math.exp(-q / 90) * cos(q / 22)) : 0);
            it.turn = 0.12 * (smooth(part(q, 150, 270)) - 2 * smooth(part(q, 370, 500))) * (1 - part(t, LEAK - 50, LEAK));  // It looks from both sides.
        }
        if (t > LEAK) {
            const k = part(t, LEAK, WHIZ);
            it.sx += 0.09 * sin(k * 26) * (1 - k * 0.4) - 0.1 * k; it.sy += -0.09 * sin(k * 26) + 0.1 * k;
            it.x += (floor(t / 42) % 2 ? 3 : -3);
        }
        return it;
    }

    // ---------- All its air goes out ----------
    const POPS = [0, 0.13, 0.25, 0.36, 0.47, 0.58, 0.69, 0.8];  // Smaller with each of them
    function planWhiz(stage) {
        const {w, h, present, mon, state: {G}, cell} = stage, s = giantSize(stage, G) * 1.85 * cell, over = Math.min(present.y * 0.4, 90);
        const last = giantAt(stage, WHIZ - 1), stops = [[last.x * cell, (last.y - mon.h * last.s * 0.46) * cell], [w * 0.7, h * 0.24], [w * 0.92, h * 0.4], [w * 0.8, h * 0.83], [w * 0.45, h * 0.9], [w * 0.12, h * 0.7], [w * 0.09, h * 0.3], [w * 0.3, h * 0.1], [w * 0.62, over * 0.7], [w * 0.76, over * 1.5], [w * 0.66, over * 2.3], [present.x + 78, over * 1.5], [present.x + 46, over * 0.9], [present.x + 40, over * 1.6], [present.x + 40, present.y + 22]];
        const way = [];
        for (let n = 0; n < stops.length - 1; n += 1) {
            const [a, b, c, d] = [stops[max(0, n - 1)], stops[n], stops[n + 1], stops[min(stops.length - 1, n + 2)]];
            for (let k = 0; k < 12; k += 1) {
                const u = k / 12;
                way.push([0, 1].map(i => 0.5 * (2 * b[i] + (c[i] - a[i]) * u + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * u * u + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * u ** 3)));
            }
        }
        way.push(stops.at(-1));
        const gone = [0];
        for (let n = 1; n < way.length; n += 1) gone.push(gone[n - 1] + hypot(way[n][0] - way[n - 1][0], way[n][1] - way[n - 1][1]));
        return {way, gone, from: s, to: mon.size};
    }
    function whizAt(stage, t) {
        const {way, gone, from, to} = stage.state.whiz ||= planWhiz(stage), k = part(t, WHIZ, PLOP), at = gone.at(-1) * (k < 0.12 ? k * k * 4 : 0.0576 + (k - 0.12) / 0.88 * 0.9424);
        let n = gone.findIndex(far => far > at);
        if (n < 1) n = n < 0 ? gone.length - 1 : 1;
        const u = clamp((at - gone[n - 1]) / (gone[n] - gone[n - 1] || 1)), [[x0, y0], [x1, y1]] = [way[n - 1], way[n]];
        const popped = POPS.filter(pop => k >= pop).length, step = (n1 => from * (to / from) ** (n1 / POPS.length))(popped);
        const since = k - POPS[popped - 1], old = step * (from / to) ** (1 / POPS.length);
        return {k, x: lerp(x0, x1, u), y: lerp(y0, y1, u), way: atan2(y1 - y0, x1 - x0), size: since < 0.045 && floor(t / 42) % 2 ? old : step, popped, since};
    }
    function drawWhiz(stage, t) {
        const {state: {pen, C, color}, mon, cell} = stage, now = whizAt(stage, t), puffs = [];
        for (let j = 1; j < 15; j += 1) {  // The air behind it
            const then = t - j * 30;
            if (then < WHIZ) break;
            const it = whizAt(stage, then), life = 1 - j / 15, r = clamp(it.size * mon.w * 0.17, 9, 90) * life / cell;
            puffs.push({x: it.x / cell + 4 * sin(j * 2.1), y: it.y / cell + 4 * cos(j * 2.7) - j * 0.6, r, seed: j * 0.13 % 1});
        }
        drawBillows(pen, puffs.filter(({r}) => r > 1.5).reverse(), [C.plum, C.smoke0, C.smoke1, C.smoke2], 1.4);
        // Once the pop-up is back, the trail stays behind it. Where there is no room beside it, so does the Pokémon.
        pen.put(t > WHIZ + 300 ? stage.back : stage.front);
        const beside = now.k < 0.66 && (now.k > 0.42 || t > WHIZ + 460), front = beside ? stage.back : stage.front;
        if (now.since < 0.07) for (let n = 0; n < 9; n += 1) {  // Pop!
            const a = n / 9 * 2 * PI + now.popped, r = now.size * mon.w * 0.5 / cell, near = r * (1 + now.since * 9), far = near + r * 0.35 + 4;
            pen.fill([[[(now.x) / cell + cos(a - 0.05) * near, now.y / cell + sin(a - 0.05) * near], [now.x / cell + cos(a) * far, now.y / cell + sin(a) * far], [now.x / cell + cos(a + 0.05) * near, now.y / cell + sin(a + 0.05) * near]]], C.gold);
        }
        pen.put(front);
        // Stretched along its way, and turning over
        const small = now.size < 3 && !beside, g = small ? stage.state.sharp : front, unit = small ? 1 : cell, image = now.size > 1.4 ? color : mon.image;
        const [wide, tall] = [mon.w * now.size / unit, mon.h * now.size / unit], wobble = 1 + 0.12 * sin(t / 26);
        g.save();
        g.translate(round(now.x / unit), round(now.y / unit));
        const drop = smooth(part(now.k, 0.86, 0.95));
        g.rotate(lerp(now.way + PI / 2 + sin(t / 60) * 0.35, 4 * PI, drop) % (2 * PI) * smooth(part(now.k, 0, 0.12)));
        g.scale(1 / wobble, wobble);
        g.drawImage(image, round(-wide / 2), round(-tall / 2), round(wide), round(tall));
        g.restore();
    }

    // The pop-up can have another height by now, for example when the font of the note has loaded.
    function measureAgain(stage) {
        const S = stage.state, moved = round(stage.dom.box.getBoundingClientRect().top - S.away - stage.box.y);
        if (!moved) return;
        for (const place of [stage.box, stage.present, stage.rest]) place.y += moved;
        stage.rim += moved;
    }
    // The pop-up comes back with the small present, open and empty. `falls` draws what falls into it.
    function drawReturn(stage, t, falls) {
        const came = WHIZ + 90;
        if (t < came) return falls();
        measureAgain(stage);
        const {state: S, dom, set: style, art, present, rest, rim, mon, h, box: frame} = stage, {sharp} = S;
        const down = h - frame.y + 40, peek = smooth(part(t, came, came + 110)) * 84 / down, up = back(part(t, came + 130, came + 370), 1.4);
        const hit = t - PLOP, bounce = hit > 0 && t < LAND ? 9 * Math.exp(-hit / 90) * cos(hit / 38) : 0;
        const dy = round(down * (1 - max(peek, up)) + bounce);
        style(dom.box, {transform: dy ? `translateY(${dy}px)` : 'none'});
        S.away = dy;
        if (t > came + 370) stage.words();
        if (t >= LAND) return stage.land();
        const squash = hit > 0 ? round(bump(part(hit, 0, 130)) * 11 - bump(part(hit, 130, 250)) * 5) : 0, [x, y] = [present.x, present.y + dy];
        const put = image => sharp.drawImage(image, 0, 0, 80, 66, x - round(squash * 0.6), y + squash, 80 + round(squash * 1.2), 66 - squash);
        put(art.inside);
        falls();
        if (hit > 90) {  // It looks out of it.
            const out = part(hit, 90, 360), sunk = rest.h + 12, up2 = round(sunk * (1 - back(out, 1.9)));
            const from = rest.y + dy + up2, seen = min(rest.h, rim + dy - from + rest.h * part(hit, 300, 380));  // A wide one also shows beside the present in the end.
            if (seen > 0) sharp.drawImage(mon.image, 0, 0, mon.w, mon.h * seen / rest.h, rest.x, from, rest.w, seen);
        }
        put(art.front);
    }

    const SURPRISE = ['..kkkkkkkkk..', '.kwwwwwwwwwk.', 'kwwwwrrrwwwwk', 'kwwwwrrrwwwwk', 'kwwwwrrrwwwwk', 'kwwwwrrrwwwwk', 'kwwwwrrrwwwwk', 'kwwwwwwwwwwwk', 'kwwwwrrrwwwwk', 'kwwwwrrrwwwwk', '.kwwwwwwwwwk.', '..kkwwkkkkk..', '..kwwk.......', '..kwk........', '..kk.........'];
    function after(stage, t, n) {
        const {state: S, front, back: under, dom, set: style, W, H, mon} = stage, {pen, C, G} = S, q = t - BOOM;
        if (!S.gone) { S.gone = true; style(dom.page, {visibility: 'hidden'}); style(dom.popUp, {background: C.$plum}); }
        if (t < WHIZ + 90) { style(dom.box, {transform: `translateY(${stage.h}px)`}); S.away = stage.h; }
        if (q < 42) return boom(stage);
        if (q < 100) { under.fillStyle = C.$ember0; under.fillRect(0, 0, W, H); } else drawScene(stage, t, under, S.low, 1);
        if (q < 1000) { drawSmoke(stage, front, q); drawDebris(stage, front, q); }
        if (t > WIDE + 60 && t < WIDE + 200) strikes(stage, t);
        if (t >= COLOR && t < COLOR + 330) drawRush(stage, t, floor(n / 4));
        const giant = giantAt(stage, t);
        if (giant?.close) {
            const dim = round(part(t, BEND, BEND + 300) * 4) / 4;
            front.globalAlpha = dim * (stage.light ? 0.22 : 0.4);
            front.fillStyle = C.$plum;
            front.fillRect(0, 0, W, H);
            front.globalAlpha = 1;
            if (giant.turn) {  // Turned as one picture, or there would be lines between its strips
                const bent = S.bent ||= stage.context(stage.canvas(W * 1.4, H * 1.5)), [x, y] = [W * 0.7, H * 0.6];
                bent.clearRect(0, 0, W * 2, H * 2);
                drawGiant(bent, giant.image, mon, {...giant, x: giant.x + W * 0.2, y: giant.y + H * 0.1});
                front.save();
                front.translate(round(W / 2), round(H * 0.6));
                front.rotate(giant.turn);
                front.drawImage(bent.canvas, -round(x), -round(y + H * 0.1));
                front.restore();
            } else drawGiant(front, giant.image, mon, giant);
            if (t > BUMP) drawGlass(stage, t - BUMP);
            const fall = part(t, BUMP + 260, LEAK + 100);
            if (fall > 0) drawSweat(pen, C, min(W * 0.92, W * 0.5 + S.head.half * mon.w * giant.s * (1 + giant.lean * 0.6) * 0.92), H * (0.16 + 0.12 * fall * fall), H * 0.055 * min(1, fall * 6));
        }
        const seen = part(t, NOTICE, NOTICE + 110);
        if (seen > 0 && t < BEND + 90) {
            const s = giantSize(stage, G), size = max(2, round(min(H / 82, W / 60))), hop = round(bump(seen) * 8);
            pen.stamp(SURPRISE, round(clamp(G.x + (S.head.x + 0.24) * mon.w * s, 4, W - 14 * size)), round(max(5, G.foot - min(1, S.head.up + 0.18) * mon.h * s - 9 * size)) - hop, {k: C.ink, w: C.white, r: C.alert}, seen < 0.4 ? size - 1 : size);
        }
        if (t > LEAK && t < WHIZ) {
            const k = part(t, LEAK, WHIZ);
            drawBillows(pen, [0, 1, 2, 3, 4].map(i => { const old = (k * 1.6 + i / 5) % 1; return {x: G.x + W * (0.16 + 0.34 * old), y: H * (0.72 + 0.12 * old), r: H * 0.05 * sin(old * PI) + 1, seed: i * 0.2}; }), [C.plum, C.smoke0, C.smoke1, C.smoke2], 2);
        }
        pen.put(front);
        if (t >= WHIZ && !S.whiz) measureAgain(stage);
        if (t >= WHIZ && t < WHIZ + 520) drawShards(stage, t - WHIZ);
        drawReturn(stage, t, () => { if (t >= WHIZ && t < PLOP + 20) drawWhiz(stage, t); });
        if (t >= END) stage.done();
    }
    // The glass has a crack where the nose hit it, and falls out of the window with the first pop.
    function drawGlass(stage, q) {
        const {state: {pen, C}, W, H} = stage, big = min(H, W * 1.15), x = W * 0.5 + big * 0.06, y = H * 0.27, count = 11, grown = out3(part(q, 0, 100)), rays = [];
        for (let n = 0; n < count; n += 1) {
            const a = (n + 0.6 * chance(n + 0.3)) / count * 2 * PI, long = big * (0.24 + 0.34 * chance(n * 2.1)) * grown;
            rays.push([0, 0.3, 0.62, 1].map((k, i) => [x + cos(a + (i % 2 ? 0.1 : -0.06) * (i ? 1 : 0)) * long * k, y + sin(a + (i % 2 ? 0.1 : -0.06) * (i ? 1 : 0)) * long * k]));
        }
        const thick = big / 360, lines = rays.map(ray => stroke(ray, k => (3.6 * (1 - k) + 1.2) * thick));
        rays.forEach((ray, n) => {  // Threads between them, like a spider's
            const next = rays[(n + 1) % count];
            if (n % 4 !== 1) lines.push(stroke([ray[1], next[1]], () => 2 * thick));
            if (n % 3 === 0) lines.push(stroke([ray[2], next[2]], () => 1.7 * thick));
        });
        for (const line of lines) pen.fill(line, C.plum, {dx: 1.4, dy: 1.4});
        for (const line of lines) pen.fill(line, C.white);
        if (q < 170) for (let n = 0; n < 8; n += 1) {  // Ouch!
            const a = n / 8 * 2 * PI + 0.2, near = big * (0.16 + 0.25 * q / 170), far = near + big * 0.12;
            const star = [[[x + cos(a - 0.09) * near, y + sin(a - 0.09) * near], [x + cos(a) * far, y + sin(a) * far], [x + cos(a + 0.09) * near, y + sin(a + 0.09) * near]]];
            pen.outlined(star, C.gold, C.ink, 1.5);
        }
        pen.put(stage.front);
    }
    function drawShards(stage, q) {
        const {state: {pen, C}, W, H} = stage, k = q / 1000;
        for (let n = 0; n < 16; n += 1) {
            const a = n / 16 * 2 * PI, far = H * (0.08 + 0.3 * chance(n)), size = H * (0.02 + 0.035 * chance(n * 1.7)), x = W * 0.5 + cos(a) * far * (1 + 1.4 * k), y = H * 0.4 + sin(a) * far - H * 0.25 * k + H * 3.4 * k * k, spin = q / 130 * (n % 2 ? 1 : -1) + n;
            const shard = [[0, 2.1, 3.9].map((corner, i) => [x + cos(spin + corner) * size * (i ? 0.8 : 1.4), y + sin(spin + corner) * size * (i ? 0.8 : 1.4)])];
            pen.outlined(shard, n % 3 ? C.sweat : C.white, C.plum, 1);
        }
        pen.put(stage.front);
    }
    function drawSweat(pen, C, x, y, r) {
        const drop = [[0, -1.5], [0.35, -0.8], [0.8, -0.1], [0.9, 0.4], [0.6, 0.9], [0, 1.1], [-0.6, 0.9], [-0.9, 0.4], [-0.8, -0.1], [-0.35, -0.8]].map(([u, v]) => [x + u * r, y + v * r]);
        pen.outlined([drop], C.sweat, C.ink, 2, {part: 6});
        pen.fill([drop], C.sweat2, {inside: 6, dx: r * 0.5, dy: r * 0.35});
        pen.fill([[[x - r * 0.4, y - r * 0.1], [x - r * 0.15, y - r * 0.2], [x - r * 0.2, y + r * 0.35], [x - r * 0.45, y + r * 0.4]]], C.white);
    }
    function boom(stage) {
        const {state: {pen, C, G}, front, W, H} = stage;
        front.fillStyle = C.$spark;
        front.fillRect(0, 0, W, H);
        const star = [];
        for (let n = 0; n < 36; n += 1) { const a = n / 36 * 2 * PI, r = (n % 2 ? 0.2 : 0.42 + 0.4 * chance(n)) * hypot(W, H) * 0.6; star.push([W / 2 + cos(a) * r, H * 0.55 + sin(a) * r]); }
        pen.fill([star], C.red);
        pen.fill([star.map(([x, y]) => [lerp(W / 2, x, 0.62), lerp(H * 0.55, y, 0.62)])], C.gold);
        pen.put(front);
    }
    // Lines from all sides point at it. They change only twice, so that nothing flickers.
    function drawRush(stage, t, n) {
        const {state: {pen, C, G}, front, W, H} = stage, k = part(t, COLOR, COLOR + 330), x = G.x, y = H * 0.46, long = hypot(W, H);
        for (let i = 0; i < 46; i += 1) {
            const a = (i + 0.7 * chance(i + n * 3)) / 46 * 2 * PI, from = (0.62 + 0.22 * chance(i * 1.7 + n) + 0.3 * k * k), half = (0.012 + 0.03 * chance(i + n)) * (1 - k * 0.7);
            pen.fill([[[x + cos(a) * W * 0.5 * from, y + sin(a) * H * 0.62 * from], [x + cos(a - half) * long, y + sin(a - half) * long], [x + cos(a + half) * long, y + sin(a + half) * long]]], i % 3 ? C.puff2 : C.spark);
        }
        pen.put(front);
    }
    function strikes(stage, t) {
        const {state: {pen, C, G}, back: g, W} = stage;
        drawBolt(pen, C, [W * 0.93, G.ring * 0.9], [W * 0.95, G.horizon + 4], 5, W / 260 + 1, part(t, WIDE + 40, WIDE + 110));
        pen.put(g);
    }

    // ---------- It lives on ----------
    // Everything is worked out from the time alone, in seconds, so it can go on for hours. What stands
    // still is drawn once. In the evening the sun goes down and the village lights up, in the morning it rises.
    const ago = (s, first, every, spread, seed) => {  // Seconds since something that happens again and again, and its number
        const n = floor((s - first) / every), since = s - first - every * n - spread * chance(n * 2.3 + seed);
        return n < 0 ? [-1, 0] : since < 0 ? [n ? since + every + spread * (chance(n * 2.3 + seed) - chance(n * 2.3 - 2.3 + seed)) : -1, max(0, n - 1)] : [since, n];
    };
    const leap = (q, high, long) => (q > 0 && q < long ? 4 * high * (q / long) * (1 - q / long) : 0);
    // How far the wind bends things at x, from 0 to 1: a gust runs over the land every 13 seconds or so.
    function windAt(s, x) {
        let bent = 0.35 * sin(s * 0.9 + x * 9) * smooth(part(s, 0, 5));
        for (const n of [floor((s - 3) / 13) - 1, floor((s - 3) / 13)]) if (n >= 0) {
            const q = s - 3 - 13 * n - 4 * chance(n * 3.1) - x * 4.5, strong = 0.7 + 0.5 * chance(n * 1.7);
            if (q > 0 && q < 1.5) bent += 2 * strong * sin(q / 1.5 * PI);
            else if (q >= 1.5 && q < 2.4) bent -= 0.9 * strong * sin((q - 1.5) / 0.9 * PI);
        }
        return bent;
    }
    const BIRD = [['k...k', '.k.k.', '..k..'], ['.....', 'kk.kk', '..k..'], ['.....', '.kkk.', 'k...k']];
    const FOLK = [['.o.', '.h.', 'ccc', 'ccc', 'k.k'], ['.o.', '.h.', 'ccc', 'ccc', '.k.']];
    const HEART = ['.k.k.', 'krkrk', 'krrrk', '.krk.', '..k..'], FLY = [['ww.ww', 'wwkww', '.wkw.'], ['..w..', '..kw.', '..k..']];

    function settle(stage) {
        const {state: S, canvas, context, light, W, H, cell} = stage, {C, G} = S, land = leaveLand(stage), still = drawLand(stage, C, G, dentsOf(stage), 0, false);
        const picture = (wide, high, draw) => { const pen = makePen(stage, ceil(wide), ceil(high)); draw(pen); return pen.keep(); };
        const stamped = (rows, colors) => picture(rows[0].length, rows.length, pen => pen.stamp(rows, 0, 0, colors));
        const own = image => { const copy = canvas(image.width, image.height), g = context(copy); g.drawImage(image, 0, 0); return {image: copy, g}; };
        const R = {land, lands: {0: still}, far: own(still.far), close: own(still.close), trees: land.trees.map(tree => ({...tree, bent: 0, half: tree.tall > 3 ? ceil(tree.tall * 0.33) + 4 : 2}))};
        // The sky, and what is in it
        const deep = G.horizon + 12, sun = sunAt(G, light, 0), [sx, sy] = [floor(sun.x - sun.r * 1.3), floor(sun.y - sun.r * 1.3)];
        Object.assign(R, {sky: own(S.plain), deep, row: new ImageData(W, 1), dusk: duskOf(C), turn: 0, stride: deep % 37 ? 37 : 41});
        R.px = new Uint32Array(R.row.data.buffer);
        R.sun = {x: sx, y: sy, image: picture(sun.r * 2.6 + 2, sun.r * 2.6 + 2, pen => drawSun(pen, C, {...sun, x: sun.x - sx, y: sun.y - sy}))};
        R.stars = light ? [] : starsIn(G, 0, firstStars(G) + round(W / 8)).map(star => ({...star, born: star.n < firstStars(G) ? 0 : 3 + 1.4 * (star.n - firstStars(G))}));
        R.streaks = streaksIn(G).map((streak, n) => {
            const x = floor(streak.x - streak.wide) - 1, y = floor(streak.y - streak.high) - 1;
            return {x, y, speed: 0.35 + 0.5 * chance(n * 4.1), image: picture(streak.wide * 2 + 4, streak.high * 2 + 5, pen => drawStreak(pen, C, {...streak, x: streak.x - x, y: streak.y - y}))};
        });
        // Every cloud of the ring has its own picture now, and grows slowly while it comes closer.
        const ring = R.ring = ringAt(stage, END, 0), widths = R.widths = cloudWidths(W), most = ceil(widths.at(-1) * 1.08);
        R.pen = makePen(stage, most, cloudHigh(most));
        R.clouds = Array.from({length: ring.count}, (_, n) => {
            const size = cloudSize(cloudAt(n, ring.turn, ring.count)[1], ring.big, widths.length), {image, g} = own(canvas(most, cloudHigh(most)));
            g.drawImage(S.clouds[size][n % 3], 0, 0);
            return {n, image, g, seed: n % 3 + 1 + size * 3, wide: widths[size], exact: widths[size], boil: 0};
        });
        // The lid, and trees that are large enough to bend smoothly
        const lid = lidAt(G), {s} = lid;
        R.lid = {...lid, ox: floor(lid.x - s * 52), oy: floor(lid.foot - s * 36), pen: makePen(stage, ceil(s * 104), ceil(s * 44 + 8))};
        R.large = land.large.map(pine => { const half = ceil(pine.tall * 0.4) + 1; return {...pine, half, image: picture(half * 2 + 1, pine.tall, pen => drawPine(pen, C, half, pine.tall, pine.tall))}; });
        R.chimneys = land.houses.filter(({chimney: at}) => at && !(abs(at[0] - lid.x) < s * 38 && at[1] < lid.foot + 24 && at[1] > lid.foot - s * 30));
        // Smoke, thin at the end
        R.wisps = [1, 1.6, 2.2, 3, 4, 5, 6].map(r => [1, 0.5].map(share => picture(r * 3 + 4, r * 2 + 4, pen => {
            const c = r * 1.5 + 2, parts = r < 2.5 ? [[0, 0, 1]] : [[-0.6, 0.25, 0.62], [0.7, 0.3, 0.5], [0.1, -0.1, 0.85]];
            for (const [dx, dy, size] of parts) pen.fill(blob(c + dx * r, r + 2 + dy * r, size * r, size * r * 0.85, r + dx), light ? C.smoke1 : C.smoke0, {share, part: 1});
            for (const [dx, dy, size] of parts) pen.fill(blob(c + dx * r - size * r * 0.25, r + 2 + dy * r - size * r * 0.35, size * r * 0.8, size * r * 0.6, r + dx), light ? C.smoke2 : C.smoke1, {share, inside: 1});
        })));
        R.birds = BIRD.map(rows => stamped(rows, {k: light ? C.haze0 : C.plum}));
        R.heart = stamped(HEART, {k: C.ink, r: C.pink});
        R.flies = [C.gold, C.pink, C.white].map(color => FLY.map(rows => stamped(rows, {w: color, k: C.ink})));
        R.balloon = S.balloon && {w: S.balloon.width, h: S.balloon.height, image: stage.tinted(S.balloon, light ? C.$dusk3 : C.$dusk4, 0.28)};
        // Who comes out of the houses to look at the footprints and at the lid
        const dents = dentsOf(stage).map(([at, half, down = 0]) => ({x: G.x + at, half, y: G.foot + down})), free = land.houses.filter(house => house.panes.length && house.y < still.ridge(house.left) - 2), last = dents.at(-1), first = dents[0];
        const places = [[last.x + last.half * 1.3, last.y + 4], [lid.x + s * 33, lid.foot + 9], [first.x - first.half * 1.05, first.y + 7], [lid.x + s * 4, lid.foot + 7], [last.x - last.half * 1.25, last.y + 9]].slice(0, G.narrow ? 3 : 5);
        R.folk = places.flatMap(([x, y], n) => {
            y = min(y, still.ridge(x) - 3);
            const far = house => hypot(house.left - x, house.y - y), below = n % 2 && lid.foot + 6, home = free.filter(house => far(house) > 24 && house.y > below).sort((one, two) => far(one) - far(two))[0];
            if (!home) return [];
            free.splice(free.indexOf(home), 1);
            const from = {x: home.left + floor(home.rows[0].length / 2), y: home.y + 1};
            return [{n, x: round(x), y: round(y), from, long: hypot(from.x - x, from.y - y) / 5.5, lid: n % 2 === 1, images: FOLK.map(rows => stamped(rows, {o: C.wine, h: C.skin, c: [C.red, C.sweat2, C.gold, C.puff1, C.cream][n], k: light ? C.ink : C.wall0}))}];
        });
        return R;
    }

    function drawRest(stage, t) {
        const {state: S, back: g, light, dither, W, H, cell} = stage, {C, G} = S, R = S.rest, s = t / 1000, later = smooth(part(s, 2, 105));
        const cells = () => g.setTransform(cell, 0, 0, cell, 0, 0), dot = (color, x, y, w = 1, h = 1) => { g.fillStyle = color; g.fillRect(x, y, w, h); };
        cells();
        // A few lines of the sky change in every picture, in a loose order, until the sun stands still.
        if (t && R.turn < R.deep * 24) for (let n = 0; n < 5; n += 1, R.turn += 1) {
            const y = R.turn * R.stride % R.deep, sun = sunAt(G, light, later);
            for (let x = 0; x < W; x += 1) R.px[x] = R.dusk[clamp(floor(skyLevel(x, y, G, sun, light, later) + dither(x, y)), 0, 8)];
            R.sky.g.putImageData(R.row, 0, y);
        }
        g.drawImage(R.sky.image, 0, 0, W, R.deep, 0, 0, W, R.deep);
        for (const {n, x, y, large, born} of R.stars) {
            if (s < born) continue;
            const q = s - born, fresh = born && q < 0.5, dim = s > 3 && (s + n * 2.7) % (6 + 8 * chance(n * 1.3)) < 0.4;
            if (fresh) { dot(C.$white, x - 1, y, 3, 1); dot(C.$white, x, y - 1, 1, 3); } else dot(dim ? C.$haze1 : large ? C.$white : C.$haze2, x, y);
        }
        if (!light) {
            const [q, n] = ago(s, 17, 34, 12, 0.4);
            if (q >= 0 && q < 0.75) for (let i = 0; i < 14; i += 1) {  // A shooting star
                const k = q / 0.75 * 46 - i * 1.6, side = n % 2 ? -1 : 1;
                if (k > 0 && k < 40) dot(i < 3 ? C.$white : i < 8 ? C.$haze2 : C.$haze1, round(W * (n % 2 ? 0.94 : 0.06 + 0.12 * chance(n)) + side * k), round(G.horizon * (0.44 + 0.1 * chance(n * 1.9)) + k * 0.42));
            }
        }
        g.drawImage(R.sun.image, R.sun.x, R.sun.y + round(sunAt(G, light, later).y - sunAt(G, light, 0).y));
        for (const {x, y, speed, image} of R.streaks) g.drawImage(image, floor((x + image.width + max(0, s - 1.5) * speed) % (W + image.width)) - image.width, y);
        const beside = stage.box.x > 90;  // Is there sky beside the pop-up?
        if (beside) drawFlyers(stage, R, s, beside);
        cells();
        drawTurning(stage, R, s, t);
        if (!beside) drawFlyers(stage, R, s, beside);
        cells();
        // The land. Trees are drawn again only when they bend.
        for (const tree of R.trees) {
            const {x, y, tall, near, half} = tree, wind = windAt(s, x / W) + 0.4 * sin(s * (0.5 + 0.4 * chance(x)) + x) * smooth(part(s, 0, 6)), want = clamp(round(wind), -1, 2), from = R.lands[want];
            if (want === tree.bent || !from) continue;
            const {g: to} = near ? R.close : R.far, part2 = [x - half, y - tall - 1, half * 2 + 1, tall + 2];
            tree.bent = want;
            to.clearRect(...part2);
            to.drawImage(near ? from.close : from.far, ...part2, ...part2);
        }
        const slice = (image, top) => g.drawImage(image, 0, top, W, H - top, 0, top, W, H - top);
        slice(R.far.image, G.horizon - 60);
        const shine = near => { for (const house of R.land.houses) if (house.near === near) drawWindows(stage, house, s, dot); };
        shine(false);
        drawRestingLid(stage, R, s);
        slice(R.close.image, G.foot - 24);
        drawFolk(stage, R, s, dot);
        shine(true);
        for (const {x, y, tall, half, image} of R.large) {
            const bend = windAt(s, x / W) * 0.7;
            for (let from = 0; from < tall;) {
                const over = leaning(tall, from, bend);
                let to = from + 1;
                while (to < tall && leaning(tall, to, bend) === over) to += 1;
                g.drawImage(image, 0, from, image.width, to - from, round(x) - half + over, round(y) - tall + from, image.width, to - from);
                from = to;
            }
        }
        drawChimneys(stage, R, s);
        drawSitters(stage, R, s);
        cells();
        if (!light) for (let n = 0; n < 7; n += 1) {  // Fireflies
            const q = s - 6 - 4 * n, x = W * chance(n * 5.3) + 16 * sin(q * 0.23 + n) + 7 * sin(q * 0.61), y = G.near + 6 + 9 * chance(n * 2.2) + 6 * sin(q * 0.37 + n * 2);
            if (q > 0 && sin(q * (0.9 + 0.3 * chance(n)) + n * 2) > 0.25) dot(sin(q * (0.9 + 0.3 * chance(n)) + n * 2) > 0.6 ? C.$gold : C.$amber, round(x), round(y));
        } else for (let n = 0; n < 3; n += 1) {  // Butterflies
            const q = s - 5 - 7 * n, x = ((W * (0.2 + 0.3 * n) + q * (n % 2 ? -2.2 : 2.6) + 9 * sin(q * 0.8)) % (W + 20) + W + 20) % (W + 20) - 10, y = G.near + 2 + 7 * sin(q * 0.47 + n) + 2 * sin(q * 2.1);
            if (q > 0) g.drawImage(R.flies[n][floor(q * 5) % 2], round(x), round(y));
        }
    }
    // The ring of clouds. In every picture one of them is drawn anew: it boils a little.
    function drawTurning(stage, R, s, t) {
        const {state: {C}, back: g} = stage, {ring, widths, pen} = R, turn = ring.turn + 0.015 * (s - 4 * (1 - Math.exp(-s / 4)));
        const placed = R.clouds.map(cloud => [cloud, ...cloudAt(cloud.n, turn, ring.count)]);
        if (t) {
            const [cloud, , deep] = placed[R.next = ((R.next ?? -1) + 1) % placed.length], c = clamp((deep * 0.5 + 0.5) * ring.big * 4 - 0.5, 0, 2.999), size = floor(c);
            cloud.exact += clamp(lerp(widths[size], widths[size + 1], c - size) - cloud.exact, -0.01 * cloud.exact, 0.01 * cloud.exact);
            cloud.wide = round(cloud.exact);
            cloud.boil += 0.05;
            drawCloud(pen, C, cloud.wide, cloud.seed, cloud.boil);
            cloud.g.clearRect(0, 0, cloud.image.width, cloud.image.height);
            pen.put(cloud.g);
        }
        for (const [{n, wide, image}, a, deep] of placed.sort((one, two) => one[2] - two[2])) g.drawImage(image, round(ring.x + cos(a) * ring.wide - wide / 2), round(ring.y + deep * ring.high - cloudHigh(wide) * 0.6 + (chance(n * 5.1) - 0.5) * ring.high * 0.5));
    }
    // Birds, and a Drifloon that lost its way
    const flight = ({W}, s) => { const [q, n] = ago(s, 31, 88, 14, 0.7), k = q < 0 ? 2 : q / 46; return {k, n, x: W * (1.06 - 1.2 * k)}; };
    function drawFlyers(stage, R, s, beside) {
        const {state: {G}, back: g, W, h, cell, box: frame, light} = stage, [q, n] = ago(s, 7, light ? 29 : 43, 9, 0.2), side = n % 2 ? -1 : 1;
        if (q >= 0 && q < 28) for (let i = 0; i < 5 + n % 3; i += 1) {
            const row = ceil(i / 2), x = (side > 0 ? -20 : W + 20) + side * (q * (W + 90) / 27 - row * 10 - 3 * chance(i)), y = (beside ? G.horizon * (0.56 + 0.2 * chance(n * 1.7)) : frame.y / cell - 14) + (i % 2 ? row * 5 : -row * 4) + 3 * sin(q * 0.8 + i * 0.6) - q * 0.4;
            const beat = (q * 1.1 + i * 0.37) % 3 < 1.7 ? floor(q * 7 + i) % 3 : 1;  // They flap, and glide.
            g.drawImage(R.birds[beat], round(x), round(y));
        }
        const {k, x} = flight(stage, s);
        if (!R.balloon || k >= 1) return;
        g.setTransform(1, 0, 0, 1, 0, 0);
        const y = beside ? h * 0.46 - 60 * k : frame.y - R.balloon.h - 14;
        g.drawImage(R.balloon.image, round(x * cell), round(y + 9 * sin(s * 0.7) + 4 * sin(s * 1.3)));
    }
    // One window after the other lights up. Now and then somebody goes to bed, or gets up again.
    function drawWindows({state: {C}, light}, {n, panes, lit}, s, dot) {
        if (!panes.length) return;
        if (light) {  // The sun in a window
            const beat = floor(s / 1.7);
            if (s > 2 && s % 1.7 < 0.34 && floor(chance(beat * 1.9) * 24) === n) dot(C.$white, ...panes[beat % panes.length].slice(0, 2));
            return;
        }
        const q = s - (lit ? 0 : 2.5 + 52 * chance(n * 3.3)), dark = lit ? C.$dim : null, sleeps = q > 45 && chance(n * 1.9 + floor((q - 45) / 38)) > 0.8;
        if (q < 0 || (lit && !sleeps) || (!lit && sleeps)) return;
        for (const [x, y] of panes) dot(dark || (q < 0.35 ? C.$amber : C.$pane), x, y);
    }
    // Somebody is under the lid.
    const peep = s => { const [q, n] = ago(s, 11, 31, 9, 0.9), up = q < 0 ? 0 : smooth(part(q, 0, 0.6)) * (1 - smooth(part(q, 3.3, 3.5))); return {q, n, up}; };
    function drawRestingLid(stage, R, s) {
        const {state: {C}, back: g} = stage, {ox, oy, x, foot, s: big, tilt, pen} = R.lid, {q, n, up} = peep(s), more = up * 0.13, wind = windAt(s, x / stage.W), soft = smooth(part(s, 0, 3));
        const [px, py, turn, over] = [x - ox, foot - oy, cos(tilt), sin(tilt)], corner = [(74.5 - 40) * big, (31.2 - 65) * big], base = [px, py + big * 34];
        // It is lifted on the left and turns around its right end.
        const end = [base[0] + corner[0] * turn - corner[1] * over, base[1] + corner[0] * over + corner[1] * turn], [ax, ay] = [base[0] - end[0], base[1] - end[1]];
        const at = [end[0] + ax * cos(more) - ay * sin(more), end[1] + ax * sin(more) + ay * cos(more)];
        pen.fill(blob(px, py + 1, big * 38, 4, 0.7), C.dent0);
        if (up > 0) {
            const [ca, sa] = [cos(tilt + more), sin(tilt + more)], left = [at[0] - 34 * big * ca + 33.8 * big * sa, at[1] - 34 * big * sa - 33.8 * big * ca];
            pen.fill([[left, end, [end[0], end[1] + 2], [left[0] + 2, py + 3]]], C.black);
            const look = q < 1.7 ? 0 : 1, shut = (q > 1.2 && q < 1.36) || (q > 2.5 && q < 2.64), size = round(clamp(big * 2.5, 2, 5));
            if (q > 0.5 && q < 3.25) for (const side of [0, 1]) {
                const [ex, ey] = [round(left[0] + 10 * big + side * (size + 2) + look * 3), round(py - size * 0.8)];
                pen.fill(box(ex, shut ? ey + size - 1 : ey, size, shut ? 1 : size), C.spark);
                if (!shut) pen.fill(box(ex + (look ? size - ceil(size / 2) : 0), ey + 1, ceil(size / 2), ceil(size / 2)), C.ink);
            }
        }
        const flutter = soft * (0.5 + 1.1 * abs(wind));
        drawPresent(pen, C, {body: false, x: at[0], y: at[1], s: big, tilt: tilt + more, wind: !soft ? null : ([u, v]) => {
            const out = clamp((abs(u - 40) - 3) / 16), way = sign(u - 40);
            return [u + wind * soft * out * 1.6, v + flutter * out ** 1.3 * 1.7 * sin(s * 3.1 - out * 2.4 + way) - wind * soft * way * out * 1.5];
        }});
        pen.put(g, ox, oy);
    }
    // People with lanterns come to look at the footprints. They go home again, and others come.
    function drawFolk(stage, R, s, dot) {
        const {state: {C}, back: g, light} = stage;
        for (const {n, x, y, from, long, lid, images} of R.folk) {
            const every = 150 + 23 * n, q = s < 4 + 7 * n ? -1 : (s - 4 - 7 * n) % every, stay = 84 + 9 * n;
            if (q < 0 || q > stay + long) continue;
            const k = q < stay ? part(q, 0, long) : 1 - part(q, stay, stay + long), walks = k > 0 && k < 1, way = sign(x - from.x) * (q < stay ? 1 : -1);
            const {q: seen, up} = peep(s), scared = lid && !walks && up ? leap(seen - 0.45, 5, 0.42) + leap(seen - 0.9, 3, 0.33) : 0, glad = walks ? 0 : leap((q + n * 3) % 19 - 6, 2, 0.4);
            const [px, py] = [round(lerp(from.x, x, k)), round(lerp(from.y, y, k) - scared - glad)];
            g.drawImage(images[walks ? floor(s * 4 + n) % 2 : 0], px - 1, py - 5);
            if (!light) { dot(C.$gold, px + (way || 1) * 2, py - 3 - (walks ? floor(s * 2 + n) % 2 : 0)); dot(C.$amber, px + (way || 1) * 2, py - 4 - (walks ? floor(s * 2 + n) % 2 : 0)); }
        }
    }
    // Smoke from the chimneys, and at first from the footprints
    function drawChimneys(stage, R, s) {
        const {back: g, state: {G}} = stage;
        const rise = (x, y, q, life, big, seed) => {
            const k = q / life, size = clamp(floor((0.2 + k * 1.1) * big), 0, 6), image = R.wisps[size][k > 0.6 ? 1 : 0], wind = 0.9 * k * k * 14;
            if (q > 0 && k < 1) g.drawImage(image, round(x + wind + 1.6 * sin(q * 1.1 + seed * 9) * k - image.width / 2), round(y - q * 3.6 - image.height / 2));
        };
        for (const {n, chimney} of R.chimneys) {
            const every = 1.5 + 0.6 * chance(n), first = 0.6 + 9 * chance(n * 1.7), now = floor((s - first) / every);
            for (let i = max(0, now - 4); i <= now; i += 1) if (chance(n + floor(i / 14)) > 0.25) rise(chimney[0] + 0.5, chimney[1], s - first - i * every, 6.5, 3.2, n);
        }
        R.steam ||= dentsOf(stage).map(([at, half, down = 0]) => [G.x + at, half, G.foot + down]);
        for (const [n0, [x, half, y]] of R.steam.entries()) for (let i = max(0, floor(s / 0.7) - 9), last = min(40, floor(s / 0.7)); i <= last; i += 1) if (chance(i * 1.3 + n0) > i / 44) rise(x + half * (chance(i * 2.9 + n0) - 0.5) * 1.6, y - 4 + 6 * chance(i), s - i * 0.7 - 0.3 * chance(i + n0), 5, 6.5, i);
    }
    // The small Pokémon on the hill. They never turn around: they breathe, lean, hop, and move closer together.
    function drawSitters(stage, R, s) {
        const {state: {crowd}, back: g, cell} = stage, soft = smooth(part(s, 0, 3)), narrow = crowd.length < 5;
        const pairs = (narrow ? [[1, 0, 15], [2, 3, 37]] : [[2, 1, 15], [4, 5, 37]]).filter(([one, two]) => crowd[one] && crowd[two]);
        const [cheer] = ago(s, 54, 96, 12, 0.3), {k: far, x: balloon} = flight(stage, s), hearts = [];
        g.setTransform(1, 0, 0, 1, 0, 0);
        crowd.forEach(({n, behind, x: home, y: seat}, i) => {
            const {width: wide, height} = behind;
            let [x, y, lean, up] = [home, seat, soft * (1.5 * sin(s * 0.43 + n * 2) + 1.2 * sin(s * 0.19 + n * 5)), 0];
            const every = 11 + 5 * chance(n * 3.9), turn = floor((s - 5 - n) / every), q = s - 5 - n - turn * every - 4 * chance(turn + n);
            if (turn >= 0 && chance(n * 7.7 + turn * 1.3) > 0.4) up = leap(q, 11, 0.42) + leap(q - 0.45, 6, 0.33);
            if (cheer >= 0) up = max(up, leap(cheer - i * 0.17, 18, 0.45));  // A wave runs through them.
            if (far < 1) { const since = (W => (W * 1.06 - home / cell) / (W * 1.2) * 46)(stage.W); up = max(up, leap(far * 46 - since, 13, 0.42)); }  // There, look!
            for (const [one, two, first] of pairs) {
                if (i !== one && i !== two) continue;
                const p = s < first ? -1 : (s - first) % 190, other = crowd[i === one ? two : one], way = sign(other.x - home), near = p < 0 ? 0 : min(part(p, 0, 3), 1 - part(p, 132, 135)) * 5;
                if (i === one && near > 0) {
                    const k = (floor(near) + smooth(part(near % 1, 0, 0.65))) / 5;
                    if (near % 1) [up, lean] = [leap(near % 1, 8, 0.65), way * 2];
                    x = round(lerp(home, other.x - way * ((wide + other.behind.width) / 2 + 3), k));
                    y = seatOf(stage, x, n + (other.n - n) * k);
                }
                const close = smooth(part(p, i === one ? 3.6 : 5, i === one ? 4.6 : 6)) * (1 - smooth(part(p, 130, 131.5)));
                lean = lerp(lean, way * (i === one ? 5 : 3) + 0.8 * sin(s * 0.5), close);
                if (i === one && p > 6.4 && p < 8.6) hearts.push([x + way * wide / 2, y - max(height, other.behind.height) - 10 - (p - 6.4) * 9, p - 6.4]);
            }
            const tall = height - round(1.7 * soft * (0.5 - 0.5 * cos(s * 2 * PI / (2.7 + 0.9 * chance(n))))) , over = round(lean), strips = abs(over) + 1, [left, top] = [round(x - wide / 2), round(y - tall - up)];
            for (let j = 0; j < strips; j += 1) {
                const [from, to] = [round(tall * j / strips), round(tall * (j + 1) / strips)];
                g.drawImage(behind, 0, from * height / tall, wide, (to - from) * height / tall, left + (strips - 1 - j) * sign(over), top + from, wide, to - from);
            }
        });
        for (const [x, y, q] of hearts) g.drawImage(R.heart, round(x / 2 + 1.5 * sin(q * 4)) * 2 - 5, round(y / 2) * 2, 10, 10);
    }

    GiftShow.add('giant', {
        title: 'Too big for its box',
        get cell() { return innerWidth > 1700 ? 3 : 2; },
        load, wait,
        open(stage, t, n) {
            if (n === 1) { meet(stage); begin(stage); }
            stage.state.paint.next();
            if (t < BOOM) before(stage, t, n); else after(stage, t, n);
        },
        still(stage) {
            const {back: g, cell} = stage;
            meet(stage);
            // One cell is one pixel of the window now, for the Pokémon on the hill.
            [g.canvas.width, g.canvas.height] = [g.canvas.width * cell, g.canvas.height * cell];
            g.imageSmoothingEnabled = false;
            stage.state.rest = settle(stage);
            drawRest(stage, 0);
        },
        rest(stage, t, n) {
            const {state: S} = stage, bend = [0, 0, 1, 2, -1][n];
            if (bend) S.rest.lands[bend] = drawLand(stage, S.C, S.G, dentsOf(stage), bend, false);  // For when the wind comes
            drawRest(stage, t);
        },
    });
})();
