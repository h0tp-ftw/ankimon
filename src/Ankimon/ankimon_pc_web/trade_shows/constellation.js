// Constellation: a salt lake at night, so flat that the whole sky lies in it. The player's Pokémon looks
// back, hops, and turns into stars, which find their places as a constellation of its own shape. The sky
// turns as in a time-lapse and brings the one of the partner. Nose to nose, they exchange the stars of
// their hearts. Then that one falls to the lake, and the own one stays up there. In light mode it is dusk.
(() => {
    'use strict';

    // When each part begins, in milliseconds
    const [BACK, HOP, AWAY, MELT, LINES, TURN, MEET, NEAR, GIVE, GIVEN, LEAVE, FALL, LAND, LENGTH] =
        [260, 440, 800, 920, 1930, 2230, 3380, 3740, 3840, 4340, 4560, 4800, 5160, 6500];
    const TURNED = (78 * Math.PI) / 180;  // How far the sky turns
    const FLAT = 0.3;  // A circle on the lake is that much lower than it is wide.
    const BEAT = 6400;  // In the end, a wave of light goes over the lake that often.
    const NIGHT = {
        sky: [[0, '#050716'], [0.22, '#080f28'], [0.45, '#0c1d3f'], [0.66, '#123358'], [0.82, '#1d5169'], [0.93, '#3c7d7c'], [1, '#8db596']],
        water: ['#04101f', 0.3], crust: '#a9cfd2', star: ['#ffffff', '#cfe0ff', '#ffe9c4', '#ffc9a3'],
        far: ['#143049', '#1b3f59', '#285a6c'], snow: ['#d5e6e2', '#6f9aa8'], near: ['#07121f', '#102a38', '#5fa89a'],
        body: '#0a1838', glass: '#a9c8ff',
    };
    const DUSK = {
        sky: [[0, '#16357f'], [0.2, '#1f4a9c'], [0.4, '#3673bd'], [0.56, '#5ea3d1'], [0.69, '#9dd0d9'], [0.79, '#dcebd0'], [0.88, '#fff0b6'], [1, '#ffd884']],
        water: ['#1c4488', 0.22], crust: '#ffffff', star: ['#ffffff', '#fff3d6', '#ffffff', '#e3f0ff'],
        far: ['#3d6c9c', '#5b8bb0', '#9cc3c6'], snow: ['#fffdf0', '#a6cbd9'], near: ['#12294f', '#1d4270', '#ffe39a'],
        body: '#122c68', glass: '#d8e8ff',
    };

    const packed = ([r, g, b]) => ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;

    // ---------------- The picture, cell by cell ----------------
    // The lake mirrors whatever is in the sky, so all of the scene is painted into one list of colors.
    function mixIn(state, x, y, color, amount) {
        x = Math.round(x);
        y = Math.round(y);
        const {W, H, cells} = state;
        if (x < 0 || y < 0 || x >= W || y >= H || amount <= 0) return;
        const at = y * W + x, old = cells[at], k = Math.min(1, amount);
        const r = old & 255, g = (old >> 8) & 255, b = (old >> 16) & 255;
        cells[at] = ((255 << 24) | ((b + (color[2] - b) * k) << 16) | ((g + (color[1] - g) * k) << 8) | (r + (color[0] - r) * k)) >>> 0;
    }

    // A star: a bright middle, and longer arms the larger it is. A very large one has a body too.
    function star(state, x, y, color, size, amount = 1) {
        x = Math.round(x);
        y = Math.round(y);
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            if (size > 0) mixIn(state, x + dx, y + dy, size > 4 ? [255, 255, 255] : color, amount * 0.8);
            for (let far = 2; far <= size; far += 1) mixIn(state, x + dx * far, y + dy * far, color, amount * (0.8 - (far / (size + 1)) * 0.6));
            if (size > 4) mixIn(state, x + dx - dy, y + dy + dx, color, amount * 0.85);
        }
        mixIn(state, x, y, [255, 255, 255], amount);
    }

    // A star that shines on what is around it: the heart of one of them
    function shine(state, x, y, one, size, amount = 1) {
        const halo = size * 0.72;
        x = Math.round(x);
        y = Math.round(y);
        for (let dy = -Math.ceil(halo); dy <= halo; dy += 1) for (let dx = -Math.ceil(halo); dx <= halo; dx += 1) {
            const far = Math.hypot(dx, dy) / halo;
            if (far < 1) mixIn(state, x + dx, y + dy, one.tint, (far < 0.55 ? 0.6 : 0.32) * amount);
        }
        star(state, x, y, one.pale, size, amount);
    }

    // Every cell from one place to another
    function line(x1, y1, x2, y2, visit) {
        const steps = Math.max(1, Math.round(Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1))));
        for (let i = 0; i <= steps; i += 1) visit(x1 + ((x2 - x1) * i) / steps, y1 + ((y2 - y1) * i) / steps, i, steps);
    }

    // ---------------- A constellation from a sprite ----------------
    // Once around the largest part of a shape, cell by cell
    function outline(solid, w, h) {
        const part = new Int32Array(w * h);
        let [best, most] = [0, 0];
        for (let start = 0, name = 1; start < solid.length; start += 1) if (solid[start] && !part[start]) {
            const stack = [start];
            let size = 0;
            part[start] = name;
            while (stack.length) {
                const at = stack.pop(), x = at % w, y = (at - x) / w;
                size += 1;
                for (let dy = -1; dy <= 1; dy += 1) for (let dx = -1; dx <= 1; dx += 1) {
                    const [nx, ny] = [x + dx, y + dy], next = ny * w + nx;
                    if (nx >= 0 && ny >= 0 && nx < w && ny < h && solid[next] && !part[next]) { part[next] = name; stack.push(next); }
                }
            }
            if (size > most) [best, most] = [name, size];
            name += 1;
        }
        const inside = (x, y) => x >= 0 && y >= 0 && x < w && y < h && part[y * w + x] === best;
        const first = part.indexOf(best), way = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
        let [x, y, turn] = [first % w, Math.floor(first / w), 0];
        const [beginX, beginY] = [x, y], path = [];
        do {
            path.push([x, y]);
            const from = (turn + 6) % 8;
            let i = 0;
            while (i < 8 && !inside(x + way[(from + i) % 8][0], y + way[(from + i) % 8][1])) i += 1;
            if (i === 8) break;
            turn = (from + i) % 8;
            x += way[turn][0];
            y += way[turn][1];
        } while ((x !== beginX || y !== beginY) && path.length < 4000);
        return path;
    }

    // The corners that matter (Douglas-Peucker), at most `most` of them
    function corners(path, most) {
        const far = (p, a, b) => {
            const [dx, dy] = [b[0] - a[0], b[1] - a[1]], length = Math.hypot(dx, dy);
            return length < 0.01 ? Math.hypot(p[0] - a[0], p[1] - a[1]) : Math.abs(dy * (p[0] - a[0]) - dx * (p[1] - a[1])) / length;
        };
        const thin = (from, to, limit) => {
            let [at, worst] = [0, limit];
            for (let i = from + 1; i < to; i += 1) { const d = far(path[i], path[from], path[to]); if (d > worst) [at, worst] = [i, d]; }
            return at ? [...thin(from, at, limit), ...thin(at, to, limit)] : [from];
        };
        let half = 0;
        path.forEach(([x, y], i) => { if (Math.hypot(x - path[0][0], y - path[0][1]) > Math.hypot(path[half][0] - path[0][0], path[half][1] - path[0][1])) half = i; });
        let kept = [0];
        for (let limit = 1.4; limit < 40; limit *= 1.12) {
            kept = [...thin(0, half, limit), ...thin(half, path.length - 1, limit)];
            if (kept.length <= most) break;
        }
        const spots = kept.map((i) => path[i]);
        return spots.filter(([x, y], i) => { const [px, py] = spots[(i || spots.length) - 1]; return Math.hypot(x - px, y - py) >= 4; });
    }

    // The sprite in cells. A dark line in it must not get lost when it is made smaller.
    function shrunk(stage, art, w, h, flip) {
        const copy = stage.canvas(art.width, art.height), pen = copy.getContext('2d', {willReadFrequently: true});
        if (flip) pen.setTransform(-1, 0, 0, 1, art.width, 0);
        pen.drawImage(art, 0, 0);
        const {data} = pen.getImageData(0, 0, art.width, art.height), out = new Array(w * h).fill(null);
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const [left, top, right, bottom] = [Math.floor((x * art.width) / w), Math.floor((y * art.height) / h), Math.ceil(((x + 1) * art.width) / w), Math.ceil(((y + 1) * art.height) / h)];
            const seen = [];
            for (let v = top; v < bottom; v += 1) for (let u = left; u < right; u += 1) {
                const i = (v * art.width + u) * 4;
                if (data[i + 3] > 100) seen.push([data[i], data[i + 1], data[i + 2]]);
            }
            if (seen.length * 2 < (right - left) * (bottom - top)) continue;
            seen.sort((a, b) => a[0] + a[1] + a[2] - b[0] - b[1] - b[2]);
            out[y * w + x] = seen[Math.floor((seen.length - 1) * 0.3)];
        }
        return out;
    }

    function constellation(stage, mon, size, flip) {
        const w = Math.max(8, Math.round(mon.art.width * size)), h = Math.max(8, Math.round(mon.art.height * size));
        const {colors} = stage.state, picture = shrunk(stage, mon.art, w, h, flip), solid = Uint8Array.from(picture, Boolean);
        const free = (x, y) => x < 0 || y < 0 || x >= w || y >= h || !solid[y * w + x];
        const path = outline(solid, w, h), spots = corners(path, stage.clamp(Math.round(path.length / 15), 8, 18));
        // Its outline is drawn from the feet, where the first stars arrive, around both sides.
        const lowest = path.reduce((best, [, y], i) => (y > path[best][1] ? i : best), 0), order = new Map();
        path.forEach(([x, y], i) => {
            const far = Math.abs(i - lowest), share = Math.min(far, path.length - far) / (path.length / 2), at = y * w + x;
            if (!(order.get(at) <= share)) order.set(at, share);
        });
        const [night, glass, white] = [stage.rgb(colors.body), stage.rgb(colors.glass), [255, 255, 255]];
        const blend = (one, two, k) => one.map((part, i) => part + (two[i] - part) * k);
        const body = [], edge = [], tone = new Float32Array(w * h);
        let [sumX, sumY] = [0, 0];
        picture.forEach((color, i) => {
            if (!color) return;
            const [x, y] = [i % w, Math.floor(i / w)], cell = {x: x - (w >> 1), y: y - (h >> 1), u: x / w, v: y / h, late: stage.random()};
            sumX += x;
            sumY += y;
            if (free(x - 1, y) || free(x + 1, y) || free(x, y - 1) || free(x, y + 1)) return void edge.push({...cell, order: order.get(i) ?? 0.9});
            // Four steps from dark to light, in the colors of the sprite: a picture on glass, with the night behind it
            const bright = (color[0] * 0.3 + color[1] * 0.59 + color[2] * 0.11) / 255, most = Math.max(40, ...color);
            cell.tone = tone[i] = bright + 0.01;
            const step = bright < 0.17 ? 0.02 : bright < 0.42 ? 0.26 : bright < 0.7 ? 0.46 : 0.66;
            const pure = color.map((part) => (part / most) * 255);
            cell.dim = blend(night, blend(pure, glass, 0.26), step);
            cell.full = blend(blend(night, blend(color, white, 0.1), 0.94), blend(pure, glass, 0.3), step > 0.1 ? 0.2 : 0);
            cell.speck = cell.late < 0.02 ? cell.late * 300 : 0;  // A few small stars shine through it.
            body.push(cell);
        });
        // Its heart is near the middle where nothing is drawn, such as the chest, and not on an eye. That of a ball is its button.
        const [midX, midY] = [sumX / (body.length + edge.length) - (w >> 1), sumY / (body.length + edge.length) - (h >> 1) + h * 0.05];
        const near = stage.clamp(Math.round(Math.min(w, h) / 12), 2, 5);
        let [heart, best] = [{x: 0, y: 0}, -999];
        for (const cell of body) if (!((cell.x | cell.y) & 1)) {
            const deep = edge.reduce((least, {x, y}) => Math.min(least, (x - cell.x) ** 2 + (y - cell.y) ** 2), 9999) ** 0.5;
            let busy = 0;
            for (let y = -near; y <= near; y += 1) for (let x = -near; x <= near; x += 1) {
                const other = tone[(cell.y + (h >> 1) + y) * w + cell.x + (w >> 1) + x];
                if (other && Math.abs(other - cell.tone) > 0.13) busy += 1;
            }
            const aside = Math.hypot((cell.x - midX) * 1.8, (cell.y - midY) * (cell.y < midY ? 1.8 : 1)) / h;  // Heads are above.
            const score = Math.min(1, deep / 8) - aside * 3.4 - (busy / (near * 2 + 1) ** 2) * 3;
            if (score > best && !mon.isBall) [heart, best] = [cell, score];
        }
        for (const cell of body) cell.far = Math.hypot(cell.x - heart.x, cell.y - heart.y);
        const stars = spots.map(([x, y], i) => {
            const [a, b] = [spots[(i || spots.length) - 1], spots[(i + 1) % spots.length]];
            const [one, two] = [Math.atan2(a[1] - y, a[0] - x), Math.atan2(b[1] - y, b[0] - x)];
            const wide = Math.abs(Math.atan2(Math.sin(one - two), Math.cos(one - two)));
            // The tips, such as ears, wings and tails, are the bright ones.
            return {x: x - (w >> 1), y: y - (h >> 1), u: x / w, v: y / h, size: wide < 1.25 ? 3 : wide < 2.2 ? 2 : 1, order: order.get(y * w + x) || 0, beat: stage.random() * 6.3, late: stage.random()};
        });
        for (const cell of edge) cell.gap = stars.some((one) => Math.max(Math.abs(one.x - cell.x), Math.abs(one.y - cell.y)) === 2 + (one.size > 2));  // As on a map of the stars
        // How far it reaches to each side, row by row, so that the two can stand nose to nose
        const reach = (side) => Array.from({length: h}, (_, y) => { let x = 0; while (x < w && free(side > 0 ? w - 1 - x : x, y)) x += 1; return x === w ? -999 : (side > 0 ? w - 1 - x : x) * side - (w >> 1) * side; });
        return {
            w, h, stars, body, edge, heart, right: reach(1), left: reach(-1), color: stage.rgb(mon.color),
            tint: stage.rgb(stage.mix(mon.color, 'white', stage.light ? 0.7 : 0.5)), pale: stage.rgb(stage.mix(mon.color, 'white', stage.light ? 0.9 : 0.8)),
        };
    }

    // `drawn` = how much of its outline is there, `body` = how much of what is inside, `glow` = from dim (0) to its own
    // colors (1) and lighter, `wave` = how far a ring of light has come from its heart, `gone` = how far it has
    // drawn together into its heart, `run` = where a light runs along the outline.
    function drawConstellation(stage, one, x, y, t, {drawn = 1, body = 1, glow = 0, wave = -99, gone = 0, run = -9, stars = 1} = {}) {
        const {state} = stage, {heart, tint, pale} = one, U = state.unit;
        const place = (spot) => {
            if (!gone) return [x + spot.x, y + spot.y];
            const [px, py] = [spot.x - heart.x, spot.y - heart.y];
            const k = stage.ease.inOut(stage.clamp(gone * 1.8 - spot.late * 0.8)), far = 1 - k, turn = k * 2.4;  // One after the other, in a whirl
            return [x + heart.x + (px * Math.cos(turn) - py * Math.sin(turn)) * far, y + heart.y + (px * Math.sin(turn) + py * Math.cos(turn)) * far];
        };
        const own = Math.min(1, glow), over = Math.max(0, glow - 1), color = [0, 0, 0];
        if (body > 0) for (const cell of one.body) {
            if (cell.late >= body) continue;
            const lit = Math.max(over, wave > 0 ? 0.6 * (1 - Math.abs(cell.far - wave) / (9 * U)) : 0);
            for (let i = 0; i < 3; i += 1) {
                color[i] = cell.dim[i] + (cell.full[i] - cell.dim[i]) * own;
                if (lit > 0) color[i] += (255 - color[i]) * lit;
            }
            const [cx, cy] = place(cell);
            mixIn(state, cx, cy, gone > cell.late * 0.6 + 0.05 ? pale : color, 0.94);
            if (cell.speck && !gone && body >= 1) mixIn(state, cx, cy, [255, 255, 255], (0.45 + 0.35 * Math.sin(t / 700 + cell.speck * 5)) * (1 - own * 0.8));
        }
        const strong = 0.62 + 0.38 * Math.min(1, glow + (drawn < 1 ? 1 : 0));
        for (const cell of one.edge) {
            if (cell.order > drawn || (cell.gap && !gone)) continue;
            const near = Math.max(0, 1 - Math.abs(cell.order - run) * 12, drawn < 1 ? 1 - (drawn - cell.order) * 9 : 0);
            mixIn(state, ...place(cell), near > 0.4 ? [255, 255, 255] : tint, strong + near);
        }
        if (stars > 0) for (const spot of one.stars) {
            if (spot.order > drawn + 0.02) continue;
            const blink = Math.sin(t / 420 + spot.beat);
            star(state, ...place(spot), pale, Math.max(1, spot.size + (blink > 0.72 ? 1 : 0) - (blink < -0.8 ? 1 : 0) + (glow > 0.9 ? 1 : 0)), stars);
        }
    }

    // ---------------- What never changes ----------------
    function paintWorld(stage) {
        const {W, H, light, random, rgb, state, home} = stage, {colors, horizon, middle} = state;
        const whole = (canvas) => new Uint32Array(canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.buffer);
        // Many small steps from color to color, so that the dots between them stay quiet
        const fine = [];
        colors.sky.forEach(([at, color], i) => {
            if (!i) return void fine.push([at, color]);
            const [before, last] = colors.sky[i - 1], [one, two] = [rgb(last), rgb(color)];
            const steps = Math.max(1, Math.round(Math.max(...one.map((part, j) => Math.abs(part - two[j]))) / 11));
            for (let j = 1; j <= steps; j += 1) fine.push([stage.lerp(before, at, j / steps), stage.mix(last, color, j / steps)]);
        });
        state.sky = whole(stage.sky(fine, horizon));
        // Noise for the Milky Way and the land, from 0 to 1
        const table = new Float32Array(4096).map(random);
        const noise = (x, y) => {
            const [left, top] = [Math.floor(x), Math.floor(y)], soft = (k) => k * k * (3 - 2 * k), [kx, ky] = [soft(x - left), soft(y - top)];
            const at = (i, j) => table[((j & 63) << 6) + (i & 63)];
            return stage.lerp(stage.lerp(at(left, top), at(left + 1, top), kx), stage.lerp(at(left, top + 1), at(left + 1, top + 1), kx), ky);
        };
        const reach = state.reach = Math.ceil(Math.hypot(W / 2, horizon)) + 2, unit = state.unit;
        // The Milky Way turns with the sky, so its brightness lies on a disc around the middle of the horizon.
        // Every second cell is enough for it.
        state.milk = new Float32Array(reach * reach);
        const slope = (56 * Math.PI) / 180 - TURNED;
        if (!light) for (let j = 0; j < reach; j += 1) for (let i = 0; i < reach; i += 1) {
            const [u, v] = [i * 2 - reach, j * 2 - reach];
            const along = u * Math.cos(slope) + v * Math.sin(slope), across = -u * Math.sin(slope) + v * Math.cos(slope) + 16 * unit;
            const cloud = noise(u / 17 / unit + 9, v / 17 / unit) * 0.55 + noise(u / 7 / unit, v / 7 / unit + 30) * 0.3 + noise(u / 3, v / 3) * 0.15;
            const shift = (noise(along / 34 / unit + 5, 3) - 0.5) * 18 * unit;
            const band = Math.exp(-(((across + shift) / (17 * unit)) ** 2)), rift = Math.exp(-(((across + shift * 1.7) / (4.5 * unit)) ** 2));
            state.milk[j * reach + i] = Math.max(0, band * (cloud * 1.5 - 0.12) - rift * (cloud * 0.9)) * (along > 0 ? 1 : 0.6);
        }
        const count = Math.round((Math.PI * reach * reach) / ((light ? 230 : 105) * unit ** 1.5)), tints = colors.star.map(rgb);
        state.stars = Array.from({length: count}, () => {
            const bright = random() ** 2.6;
            return {far: Math.sqrt(random()) * reach, angle: random() * Math.PI * 2, bright, beat: random() * 6.3, color: tints[Math.floor(random() ** 1.6 * 4)]};
        });

        // The mountains and the island stand on a layer of their own. 0 is empty.
        const known = new Map(), land = new Uint32Array(W * horizon);
        const once = (name, make) => { if (!known.has(name)) known.set(name, make()); return known.get(name); };  // Working out a color takes long.
        const put = (x, y, color) => {
            if (x >= 0 && y >= 0 && x < W && y < horizon) land[y * W + x] = once(color, () => packed(rgb(color)));
        };
        const [shade, side, haze] = colors.far;
        // Two far ridges, the nearer one darker, and the volcano, from behind which the partner's constellation rises
        const ridges = [
            [(x) => 0.05 + 0.1 * noise(x / 52 / unit + 3, 60) ** 1.4 + 0.035 * noise(x / 11 / unit, 61) + 0.012 * noise(x / 3, 62), stage.mix(haze, side, 0.3), stage.mix(haze, colors.snow[0], 0.22)],
            [(x) => 0.012 + 0.085 * noise(x / 37 / unit + 20, 64) ** 1.8 + 0.022 * noise(x / 8 / unit, 65), stage.mix(haze, side, 0.85), stage.mix(haze, side, 0.3)],
        ];
        const hazy = (color, x, up, amount) => {  // Thicker to the foot, in dots
            const share = stage.clamp(Math.floor(amount * 4 + stage.dither(x, up)) / 4);
            return once(`${color}/${share}`, () => stage.mix(color, haze, share));
        };
        for (const [ridge, color, rim] of ridges) for (let x = 0; x < W; x += 1) {
            const top = Math.round(ridge(x) * horizon);
            for (let up = 0; up < top; up += 1) put(x, horizon - 1 - up, up === top - 1 && ridge(x + 2) >= ridge(x) - 0.001 ? rim : hazy(color, x, up, 0.8 - (up / top) * 1.1));
        }
        const [peak, high, half] = [Math.round(W * 0.79), Math.round(horizon * 0.21), Math.max(30 * unit, W * 0.17)];
        const cone = (x) => Math.min(high - (Math.abs(x - peak) < 2 * unit ? 1 : 0), high * Math.max(0, 1 - Math.abs(x - peak) / half) ** 1.5 * 1.06 + (noise(x / 4 / unit, 70) - 0.5) * 2.5 * unit * Math.min(1, Math.abs(x - peak) / 6 / unit));
        for (let x = Math.ceil(peak - half); x < peak + half; x += 1) for (let up = 0; up < Math.round(cone(x)); up += 1) {
            const share = up / high, crest = (noise(up / 4 / unit, 72) - 0.5) * 12 * unit * (1.15 - share), gully = noise((x - peak) / unit / (2 + (1 - share) * 4), up / 14 / unit + 9);
            const lit = x - peak < crest, snow = 0.56 + (noise(x / 2.2 / unit, 40) - 0.5) * 0.5;  // The last light comes from the left.
            const rock = lit === gully > 0.76 ? shade : side;
            put(x, horizon - 1 - up, share > snow && share > 0.36 ? (lit && gully < 0.72 ? colors.snow[0] : colors.snow[1]) : hazy(rock, x, up, 0.85 - share * 2.6));
        }
        // A tongue of land with cactuses reaches in from the left.
        const [dark, near, rim] = colors.near, tip = Math.max(36 * unit, W * 0.2);
        const hump = (x) => Math.ceil(Math.max(0, 1 - x / tip) ** 0.75 * (4.5 + noise(x / 9 / unit, 80) * 7 + noise(x / 2.5 / unit, 81) * 1.5) * unit);
        for (let x = 0; x < tip; x += 1) for (let up = 0; up < hump(x); up += 1) {
            const under = hump(x) - 1 - up;
            put(x, horizon - 1 - up, under === 0 && noise(x / 2, 3) > 0.35 ? rim : under < (2 + noise(x / 3, 50) * 4) * unit ? near : dark);
        }
        // `arms` = [to which side, where it leaves the trunk, how high it reaches], as shares of the height
        const cactus = (share, tall, arms) => {
            const x = Math.round(share * tip), foot = horizon - hump(x), top = Math.round(tall * unit), thick = Math.max(1, Math.round(top * 0.08)), shape = new Set();
            const stamp = (left, up, r) => { for (let dy = -r; dy <= r; dy += 1) for (let dx = -r; dx <= r; dx += 1) if (Math.hypot(dx, dy) <= r + 0.4) shape.add((Math.round(up) + dy + 50) * 1000 + Math.round(left) + dx + 100); };
            for (let up = -3; up <= top - thick; up += 1) stamp(x, up, thick);
            for (const [way, from, to] of arms) {
                const r = Math.max(1, thick - 1), out = thick + r * 2 + 2, level = from * top, bend = Math.min(out, r + 2);
                for (let i = 0; i <= out - bend; i += 1) stamp(x + way * i, level, r);
                for (let i = 0; i <= 8; i += 1) stamp(x + way * (out - bend + bend * Math.sin((i * Math.PI) / 16)), level + bend * (1 - Math.cos((i * Math.PI) / 16)), r);
                for (let up = level + bend; up <= to * top - r; up += 1) stamp(x + way * out, up, r);
            }
            for (const key of shape) {  // The horizon lights its right side and the tops. It has ribs.
                const left = (key % 1000) - 100, up = Math.floor(key / 1000) - 50, ends = !shape.has(key + 1) || !shape.has(key + 1000);
                put(left, foot - up, up > 0 && ends ? rim : shape.has(key - 1) && (left - x) % 2 === 0 ? near : dark);
            }
        };
        if (W / unit < 180) { cactus(0.3, 21, [[1, 0.4, 0.78], [-1, 0.52, 0.86]]); cactus(0.72, 10, [[1, 0.42, 0.8]]); }
        else { cactus(0.1, 12, [[1, 0.4, 0.8]]); cactus(0.36, 23, [[1, 0.42, 0.78], [-1, 0.54, 0.88]]); cactus(0.68, 13, [[-1, 0.42, 0.78]]); }
        state.landAt = Uint32Array.from(land.keys()).filter((at) => land[at]);
        state.landColor = state.landAt.map((at) => land[at]);

        // The salt under the water has broken into large plates. How strong their edges are, from 0 to 1
        const deep = H - horizon, site = (x, y) => {
            const down = ((y + 1) * 76) / deep, [wx, wz] = [((x - middle) / down) * (76 / deep) * 1.75 + 40, 310 / down];
            let [best, name] = [99, 0];
            for (let j = Math.floor(wz) - 1; j <= Math.floor(wz) + 1; j += 1) for (let i = Math.floor(wx) - 1; i <= Math.floor(wx) + 1; i += 1) {
                const at = ((j & 63) << 6) + (i & 63), far = Math.hypot(wx - i - 0.15 - table[at] * 0.7, wz - j - 0.15 - table[(at + 977) & 4095] * 0.7);
                if (far < best) [best, name] = [far, j * 1000 + i];
            }
            return name;
        };
        const crust = state.crust = new Float32Array(W * deep);
        state.far = new Float32Array(W * deep);  // How far each of them is from the one who stands there
        let above = new Float64Array(W + 1).map((_, x) => site(x, Math.floor(deep * 0.12)));
        for (let y = Math.floor(deep * 0.12); y < deep - 1; y += 1) {
            const under = new Float64Array(W + 1).map((_, x) => site(x, y + 1));
            for (let x = 0; x < W; x += 1) {
                if (above[x] === above[x + 1] && above[x] === under[x]) continue;
                const share = (y / deep - 0.2) / 0.8 + (noise(x / 14 / unit, y / 6 / unit) - 0.5) * 0.7;
                if (share > stage.dither(x, y) * 0.55) crust[y * W + x] = 0.07 + 0.17 * stage.clamp(share);
                state.far[y * W + x] = Math.hypot(x - home.x, (y + horizon - home.y) / FLAT);
            }
            above = under;
        }
    }

    // ---------------- One moment of the whole scene ----------------
    const turnedAt = (stage, t) => TURNED * stage.ease.inOut(stage.span(t, TURN, MEET));

    function paintSky(stage, t) {
        const {state, W} = stage, {cells, horizon, middle, sky, milk, reach, unit} = state;
        const angle = turnedAt(stage, t);
        if (state.angle !== angle) {  // Only while it turns
            state.angle = angle;
            state.above.set(sky);
            const [cos, sin] = [Math.cos(angle), Math.sin(angle)];
            if (!stage.light) for (let y = 0; y < horizon; y += 1) for (let x = 0; x < W; x += 1) {
                const [right, up] = [x - middle, horizon - y];
                const glow = milk[((-right * sin + up * cos + reach) >> 1) * reach + ((right * cos + up * sin + reach) >> 1)];
                if (glow < 0.04) continue;
                const level = Math.min(6, Math.floor(glow * 6.5 + stage.dither(x + 2, y + 1) - 0.1));
                if (level > 0) {
                    const at = y * W + x, old = sky[at];
                    const r = Math.min(255, (old & 255) + level * 13 + (level > 3 ? 10 : 0)), g = Math.min(255, ((old >> 8) & 255) + level * 12), b = Math.min(255, ((old >> 16) & 255) + level * 14 - (level > 3 ? 8 : 0));
                    state.above[at] = ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
                }
            }
        }
        cells.set(state.above);

        // Each star, with the way it has come in the last moments. The wave of light from the lake lets them flare up.
        const quiet = 1 - 0.5 * (stage.span(t, MEET, NEAR) - stage.span(t, LAND, LAND + 500));
        const wave = (t - LAND) * 0.2 * unit, before = turnedAt(stage, t - 420);
        for (const one of state.stars) {
            const now = one.angle + angle, trail = Math.min(0.75, angle - before), steps = Math.floor(one.far * trail);
            let [cos, sin] = [Math.cos(now) * one.far, Math.sin(now) * one.far];
            const y = horizon - sin, low = stage.clamp((sin / horizon) * 2.2);  // The air over the horizon hides them.
            const x = middle + cos;
            if (steps) {
                const [stepCos, stepSin] = [Math.cos(1 / one.far), Math.sin(1 / one.far)];
                for (let i = 1; i <= steps; i += 1) {
                    [cos, sin] = [cos * stepCos + sin * stepSin, sin * stepCos - cos * stepSin];
                    if (sin <= 0) continue;
                    const fade = Math.ceil((1 - i / (steps + 1)) * 4) / 4;
                    mixIn(state, middle + cos, horizon - sin, one.color, (0.08 + one.bright * 0.6) * fade * stage.clamp((sin / horizon) * 2.2));
                }
            }
            if (y >= horizon || y < 0) continue;
            const blink = 0.8 + 0.2 * Math.sin(t / (260 + one.beat * 60) + one.beat * 9);
            const flare = Math.max(0, 1 - Math.abs(one.far - wave) / (13 * unit));
            const bright = (0.22 + one.bright * 0.9) * blink * quiet + flare * 0.6;
            mixIn(state, x, y, one.color, bright * low);
            if (one.bright > 0.66 || flare > 0.7) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) mixIn(state, x + dx, y + dy, one.color, bright * low * 0.35);
        }
    }

    // The lake shows the sky upside down, a little darker, and moves a little. `waves` of light run over the
    // edges of the salt.
    function paintLake(stage, t, rings, waves) {
        const {state, W, H, home} = stage, {cells, horizon, crust, far, colors, unit, own} = state;
        const [tint, share] = [stage.rgb(colors.water[0]), colors.water[1]], salt = stage.rgb(colors.crust);
        for (let y = horizon; y < H; y += 1) {
            const down = y - horizon, sway = Math.round(Math.sin((down * 0.9) / unit + t / 520) * Math.min(1.3, down / 26) * (Math.sin((down * 0.31) / unit - t / 900) > 0 ? 1 : 0));
            const from = Math.max(0, horizon - 1 - down) * W, dim = share + Math.min(0.22, (down / (H - horizon)) * 0.25);
            for (let x = 0; x < W; x += 1) {
                const at = y * W + x, color = cells[from + Math.min(W - 1, Math.max(0, x + sway))];
                let [r, g, b] = [color & 255, (color >> 8) & 255, (color >> 16) & 255];
                r += (tint[0] - r) * dim; g += (tint[1] - g) * dim; b += (tint[2] - b) * dim;
                const edge = crust[down * W + x];
                if (edge) {
                    let k = 0;
                    for (const wave of waves) k = Math.max(k, wave.strong * (1 - Math.abs(far[down * W + x] - wave.far) / wave.wide));
                    const to = k > 0.25 ? own.pale : salt, amount = Math.min(1, edge + k * 0.85);
                    r += (to[0] - r) * amount; g += (to[1] - g) * amount; b += (to[2] - b) * amount;
                }
                cells[at] = ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
            }
        }
        // Rings on the water: a bright front, and a dark back
        for (const ring of rings) {
            const steps = Math.ceil(ring.far * 5);
            for (let i = 0; i < steps; i += 1) {
                const angle = (i / steps) * Math.PI * 2, [px, py] = [Math.round(home.x + Math.cos(angle) * ring.far), Math.round(home.y + Math.sin(angle) * ring.far * FLAT)];
                if (py <= horizon || stage.dither(px, py) > ring.strong * 1.4) continue;
                mixIn(state, px, py, [255, 255, 255], 0.16 + ring.strong * 0.4);
                mixIn(state, px, py - 1, tint, ring.strong * 0.35);
            }
        }
    }

    // The pool of starlight in which the new one stands. It breathes with the heart up in the sky.
    function pool(stage, t, beat) {
        const {state, home, span, ease} = stage, {own, horizon, unit} = state;
        const width = Math.max(24 * unit, stage.theirs.w * (stage.theirs.isBall ? 0.5 : 0.85) + 12 * unit), flash = 1 - ease.out(span(t, LAND + 60, LAND + 760));
        const far = width * ease.out(span(t, LAND, LAND + 200)) * (1 + flash * 0.5) + beat * 2 * unit, strong = 0.46 + flash * 0.4 + beat * 0.16 + (stage.light ? 0.2 : 0);
        for (let y = Math.ceil(-far * FLAT); y <= far * FLAT; y += 1) for (let x = Math.ceil(-far); x <= far; x += 1) {
            const share = 1 - Math.hypot(x, y / FLAT) / far;
            if (share <= 0 || home.y + y <= horizon) continue;
            const level = Math.min(1, Math.floor(share * 4.4 + stage.dither(home.x + x, home.y + y)) / 3);
            if (level > 0) mixIn(state, home.x + x, home.y + y, own.pale, level * strong);
        }
        for (let i = 0; i < 9; i += 1) {  // Dust of stars that still rises from it
            const born = t - LAND - 300 - i * 560, age = (born % 5040) / 3600;
            if (born < 0 || age >= 1) continue;
            const way = i % 2 ? 1 : -1, x = home.x + way * width * (0.5 + ((i * 7) % 9) / 18) + Math.sin(age * 5 + i) * 2 * unit, y = home.y + (((i * 5) % 7) - 3) * unit - age * (18 + (i % 3) * 8) * unit;
            mixIn(state, x, y, i % 3 ? own.pale : [255, 255, 255], Math.sin(age * Math.PI) * 0.95);
            if (i % 3 === 0 && age > 0.3 && age < 0.7) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) mixIn(state, x + dx, y + dy, own.tint, 0.5);
        }
    }

    // ---------------- The Pokémon on the lake ----------------
    // Block by block from the feet to the head. With `melt`, those whose turn has come are gone, otherwise they have
    // their colors back and the others are still light.
    const turnOf = (stage, v, x, y) => (1 - v) * 0.68 + stage.dither(x, y) * 0.32;
    function onTheLake(stage, mon, t, {flip = false, share = -1, melt = false, color = '', lift = 0, wide = 1, high = 1, size = 1, foot = stage.home.y, only = false} = {}) {
        const {fine, home, state, cell} = stage, F = cell / 2, [across, tall] = [Math.max(1, Math.round(mon.w * F)), Math.max(1, Math.round(mon.h * F))];
        const target = state.body ??= stage.canvas(150, 150), pen = stage.context(target);
        pen.setTransform(1, 0, 0, 1, 0, 0);
        pen.globalCompositeOperation = 'source-over';
        pen.clearRect(0, 0, 150, 150);
        if (flip) pen.setTransform(-1, 0, 0, 1, across, 0);
        pen.drawImage(mon.art, 0, 0, across, tall);
        pen.setTransform(1, 0, 0, 1, 0, 0);
        pen.globalCompositeOperation = 'source-atop';
        pen.fillStyle = color || '#ffffff';
        if (share >= 0) for (let y = 0; y < tall / 2; y += 1) for (let x = 0; x < across / 2; x += 1) {
            const turn = turnOf(stage, (y * 2) / tall, x, y);
            if (melt && turn < share) pen.clearRect(x * 2, y * 2, 2, 2);
            else if (melt ? turn < share + 0.16 : turn >= share) pen.fillRect(x * 2, y * 2, 2, 2);
        }
        const [w, h, up] = [Math.max(1, Math.round(across * wide * size)), Math.max(1, Math.round(tall * high * size)), Math.round(lift * F)];
        const [left, ground, rows] = [Math.round(home.x * F) - Math.round(w / 2), Math.round(foot * F), Math.ceil(h / 2)];
        for (let i = 0; i < rows; i += 1) {  // Its picture in the water, in strips that sway
            const step = tall / rows, sway = Math.round(Math.sin(i * 0.8 + t / 380) * Math.min(1.6, 0.4 + i / 16));
            fine.globalAlpha = Math.max(0.12, 0.52 - Math.floor(i / 5) * 0.045);
            fine.drawImage(target, 0, Math.max(0, tall - (i + 1) * step), across, step, left + sway, ground + i * 2 + up, w, 2);
        }
        fine.globalAlpha = 1;
        if (!only) fine.drawImage(target, 0, 0, across, tall, left, ground - h - up, w, h);
    }

    // It looks up at the star, turns around to the player, hops, and turns back to the star.
    function goodbye(stage, t) {
        const {mine, span, ease} = stage, turns = [span(t, BACK, BACK + 130), span(t, AWAY, AWAY + 130)];
        const toStar = turns[0] < 0.5 || turns[1] >= 0.5, thin = turns.reduce((k, turn) => k * Math.max(0.42, Math.abs(Math.cos(turn * Math.PI))), 1);
        const crouch = span(t, HOP - 70, HOP) - span(t, HOP, HOP + 50), landed = Math.sin(span(t, HOP + 280, HOP + 400) * Math.PI), share = span(t, MELT, MELT + 560);
        const reach = Math.sin(span(t, AWAY + 130, MELT + 260) * Math.PI) * 0.05, squash = crouch * 0.1 + landed * 0.08 - reach;
        onTheLake(stage, mine, t, {
            flip: toStar && !mine.isBall, share: share > 0 ? share * 1.02 : -1, melt: true, color: stage.mix(mine.color, 'white', 0.78),
            wide: (mine.isBall ? 1 : thin) * (1 + squash * 0.7), high: 1 - squash, lift: (Math.sin(span(t, HOP, HOP + 290) * Math.PI) * 9 + ease.in(share) * 5) * stage.state.unit,
        });
    }

    // It rises out of the light, a little too tall, and then its colors come back.
    function arrival(stage, t) {
        const {theirs, span, ease, home} = stage, up = span(t, LAND, LAND + 180), settle = span(t, LAND + 180, LAND + 640), share = span(t, LAND + 200, LAND + 580);
        const swing = Math.cos(settle * Math.PI * 2.5) * (1 - settle) * 0.16;
        const size = theirs.isBall ? 0.5 : 1;  // Without sprites, the page shows a ball of 44 px in the end.
        onTheLake(stage, theirs, t, {
            size, foot: home.y, only: t >= LENGTH, share: share < 1 ? share * 1.02 : -1, color: stage.mix(theirs.color, 'white', 0.88),
            high: 0.15 + ease.out(up) * 0.85 + (up < 1 ? up * 0.16 : swing), wide: 0.5 + up * 0.5 - (up < 1 ? up * 0.1 : swing * 0.6),
        });
    }

    // The stars that the own Pokémon turns into, on their way up
    function flight(stage, t) {
        const {state, home, mine, ease, lerp} = stage, {own, horizon, unit} = state, goal = ownAt(stage, t);
        for (const one of state.sparks) {
            const k = (t - one.leaves) / one.takes;
            if (k <= 0 || k >= 1.25) continue;
            for (let back = 2; back >= 0; back -= 1) {
                // One stream, narrow in the middle: first up, and then over to its place
                const p = ease.inOut(stage.clamp(k - back * 0.04)), narrow = 1 - Math.sin(p * Math.PI) * 0.62, over = p ** 1.9;
                const x = lerp(home.x, goal[0], over) + lerp((one.u - 0.5) * mine.w, one.x, p) * narrow + Math.sin(p * 8 + one.wild * 2) * 4 * unit * Math.sin(p * Math.PI);
                const y = lerp(home.y - mine.h / 2 - 4 * unit, goal[1], p) + lerp((one.v - 0.5) * mine.h, one.y, p) * narrow, ground = lerp(home.y, horizon, ease.out(p));
                const bright = (back ? 0.35 : 1) * (k > 1 ? 1 - (k - 1) * 4 : 1);
                const color = k < 0.25 ? own.pale : one.color;
                if (one.size && !back) star(state, x, y, own.pale, one.size - 1, bright);
                else mixIn(state, x, y, color, bright * 0.9);
                if (2 * ground - y > horizon) mixIn(state, x, 2 * ground - y, color, bright * 0.35);
            }
        }
    }

    // ---------------- The two in the sky ----------------
    // Where the middle of each is. The sky carries the own one over to the left and the other one up from behind
    // the horizon. When it stands still, they come close to each other.
    function ownAt(stage, t) {
        const {state, ease, span, lerp} = stage, turned = ease.inOut(span(t, TURN, MEET)), close = ease.inOut(span(t, MEET, NEAR));
        const nod = Math.sin(span(t, LAND + 520, LAND + 860) * Math.PI) * 6 * state.unit;  // It hops once more, as it did on the lake.
        return [Math.round(lerp(state.start, state.meet[0] - state.apart * (1 - close), turned)), Math.round(state.center - Math.sin(turned * Math.PI) * state.arc - nod)];
    }
    function theirsAt(stage, t) {
        const {state, ease, span, lerp, W} = stage, turned = ease.inOut(span(t, TURN, MEET)), close = ease.inOut(span(t, MEET, NEAR)), way = (turned * Math.PI) / 2;
        const [x, y] = [state.meet[1] + state.apart * (1 - close), state.horizon + state.second.h / 2 + 4];
        return [Math.round(lerp(Math.max(x, W * 0.86), x, 1 - Math.cos(way))), Math.round(lerp(y, state.center, Math.sin(way)))];
    }

    // The star of a heart, and the way that it has come
    function heart(stage, one, size, at, k) {
        const {state} = stage;
        if (k > 0 && k < 1) for (let back = 60; back > 0; back -= 1) {  // Dust that it leaves on its way
            const was = k - back * 0.007, fade = 1 - back / 60;
            if (was < 0 || (back > 24 && back % 3)) continue;
            const [px, py] = at(was);
            mixIn(state, px, py, back < 24 ? one.pale : one.tint, fade);
            if (back < 24) for (const side of [-1, 1]) mixIn(state, px, py + side, one.tint, fade * 0.7);
        }
        shine(state, ...at(k), one, size);
    }

    function skyPictures(stage, t, resting, beat) {
        const {state, ease, span, clamp, lerp} = stage, {own, second, unit} = state;
        const [a, b] = [ownAt(stage, t), theirsAt(stage, t)], leaving = span(t, LEAVE, FALL), close = ease.inOut(span(t, MEET - 100, NEAR));
        if (t < LINES + 300) {  // One star waits for it, up where it will go.
            const call = Math.sin(span(t, 0, BACK + 60) * Math.PI) + span(t, AWAY, MELT + 200);
            star(state, a[0] + own.heart.x, a[1] + own.heart.y, own.pale, Math.round(2 + call * 3), (0.7 + call * 0.3) * (1 - span(t, LINES, LINES + 300)));
        }
        const wave = (t - GIVEN) * 0.16 * unit, steady = stage.light ? 0.36 : 0.14;
        // Bright from the meeting on, one slow glow when the new one has landed, and then calm for good
        const glow = lerp(steady, 1, close) + 0.2 * Math.sin(span(t, LAND + 300, LAND + 900) * Math.PI) - (1 - steady) * ease.inOut(span(t, LAND + 700, LENGTH + 500));
        const breath = resting % 9600;
        if (t > LINES - 60) drawConstellation(stage, own, ...a, t, {
            drawn: ease.inOut(span(t, LINES, TURN + 60)), body: span(t, LINES + 60, TURN + 60), glow, wave, stars: span(t, LINES - 60, LINES + 200),
            run: resting && breath > 1500 && breath < 4700 ? (breath - 1500) / 2800 : -9,
        });
        if (t > TURN && t < FALL) drawConstellation(stage, second, ...b, t, {glow: lerp(steady, 1, close), wave, gone: leaving, drawn: leaving ? 1.01 - leaving * 1.2 : 1});

        // Their hearts light up, and change places: one goes over, the other one under. That is the trade.
        const [mine, theirs] = [[a[0] + own.heart.x, a[1] + own.heart.y], [b[0] + second.heart.x, b[1] + second.heart.y]];
        const k = ease.inOut(span(t, GIVE, GIVEN)), high = clamp(Math.abs(theirs[0] - mine[0]) * 0.32, 8 * unit, 20 * unit), woken = span(t, NEAR - 260, NEAR);
        const way = (from, to, side) => (p) => [lerp(from[0], to[0], p), lerp(from[1], to[1], p) + side * Math.sin(p * Math.PI) * high];
        if (!woken) return;
        const swell = Math.sin(span(t, GIVEN - 60, GIVEN + 240) * Math.PI), size = (woken * 4 + 2 + Math.sin(k * Math.PI) * 2) * Math.min(1.5, unit, own.h / 48, second.h / 48);
        if (t < FALL) heart(stage, own, Math.round(size + swell * 3 + leaving * 3 * unit), way(mine, theirs, -1), k);
        heart(stage, second, Math.round((t < GIVEN ? size : size) + swell * 3 + beat * 2), way(theirs, mine, 1), k);
    }

    // The partner's constellation as one falling star. Its light comes up to meet it from below.
    function fall(stage, t) {
        const {state, home, span, lerp, ease} = stage, {second, own, horizon, unit} = state;
        const [fromX, fromY] = [state.meet[1] + second.heart.x, state.center + second.heart.y];
        const at = (k) => {
            const p = ease.in(stage.clamp(k)), q = 1 - p, [bendX, bendY] = [lerp(fromX, home.x, 0.4) + 6 * unit, lerp(fromY, home.y, 0.32)];
            return [q * q * fromX + 2 * q * p * bendX + p * p * home.x, q * q * fromY + 2 * q * p * bendY + p * p * (home.y - 1), 2 * lerp(horizon, home.y, p ** 1.4)];
        };
        const k = span(t, FALL, LAND), over = span(t, LAND, LAND + 200), long = Math.min(0.5, k);
        for (let i = 47; i >= over * 48; i -= 1) {
            const back = i / 48;
            if (k - back * long < 0) continue;
            const [x, y, twice] = at(k - back * long), [x2, y2, twice2] = at(Math.max(0, k - ((i + 1) / 48) * long));
            const width = Math.round((back < 0.1 ? 1.4 : back < 0.34 ? 1 : 0) * unit * Math.min(1, k * 5)), faint = (1 - back) ** 0.7;
            line(x, y, x2, y2, (px, py, step, steps) => {
                for (let dy = -width; dy <= width; dy += 1) for (let dx = -width; dx <= width; dx += 1) if (Math.abs(dx) + Math.abs(dy) <= width) {
                    mixIn(state, px + dx, py + dy, back < 0.24 ? [255, 255, 255] : back < 0.55 ? own.pale : own.tint, faint * (dx || dy ? 0.6 : 0.95));
                }
                const below = lerp(twice, twice2, step / steps) - py;
                if (below > horizon) for (let dx = -Math.min(1, width); dx <= Math.min(1, width); dx += 1) mixIn(state, px + dx, below, own.pale, faint * 0.4);
            });
        }
        if (k < 1) {
            const [x, y, twice] = at(k), size = Math.round((6 + 5 * (1 - span(k, 0, 0.6))) * Math.min(1.5, unit));
            shine(state, x, y, own, size);
            if (twice - y > horizon) shine(state, x, twice - y, own, size, 0.45);
        }
        for (let i = 0; i < 26; i += 1) {  // Sparks that it leaves behind
            const when = 0.2 + (i / 26) * 0.78, age = (t - FALL - when * (LAND - FALL)) / (420 + (i % 5) * 90);
            if (age <= 0 || age >= 1) continue;
            const [x, y] = at(when);
            mixIn(state, x + Math.sin(i * 2.4) * 7 * unit * age, y - 1 + (age * age * 13 + Math.cos(i * 4.1) * 3 * age) * unit, i % 3 ? own.pale : own.tint, age < 0.6 ? 0.9 : 0.4);
        }
    }

    // Water where it hits the lake. The near drops are in front of the one who rises there.
    function splash(stage, t) {
        const {home, front, g, theirs, state} = stage, {own, unit} = state, age = (t - LAND) / 1000;
        if (age <= 0 || age > 0.9) return;
        const colors = ['#ffffff', stage.mix(theirs.color, 'white', 0.8), stage.mix(own.color, 'white', 0.7)];
        for (let i = 0; i < 56; i += 1) {
            const angle = i * 2.399, out = 24 + ((i * 5) % 7) * 7, up = 62 + ((i * 11) % 9) * 11, on = Math.sin(angle) > 0 ? front : g;
            const at = (when) => [home.x + Math.cos(angle) * (4 + out * when) * unit, home.y + Math.sin(angle) * (4 + out * when) * unit * FLAT, (up * when - 170 * when * when) * unit];
            const [x, y, high] = at(age), was = at(Math.max(0, age - 0.03)), color = colors[i % 3];
            if (high > 0) line(x, y - high, was[0], was[1] - Math.max(0, was[2]), (px, py) => stage.dot(px, py, color, 1, 1, on));
            else if (age < up / 170 + 0.09) stage.dot(x - 1, y, color, 3, 1, on);  // It falls back into the lake.
        }
    }

    // A small shooting star, far away
    function wish(stage, since, k) {
        if (since < 0 || since > 800) return;
        const {state, W} = stage, {horizon, unit, own} = state, [x, y] = [W * (0.62 + k * 0.3), horizon * (0.08 + k * 0.2)], far = stage.ease.out(since / 800) * 46 * unit;
        for (let back = 0; back < 15 * unit; back += 1) if (far > back) mixIn(state, x - (far - back) * 0.9, y + (far - back) * 0.42, back ? own.pale : [255, 255, 255], (1 - back / 15 / unit) * (1 - since / 800) * 1.4);
    }

    function scene(stage, t) {
        const {state, ease, span} = stage, {unit} = state, resting = Math.max(0, t - LENGTH);
        // Every few seconds the heart up there beats, and light runs over the lake from the feet of the new one.
        const round = Math.floor((resting + 1200) / BEAT), since = resting + 1200 - round * BEAT;
        const beat = round < 1 ? 0 : Math.sin(span(since, 0, 900) * Math.PI);
        paintSky(stage, t);
        if (resting) wish(stage, (resting % 11000) - 5200, (Math.floor(resting / 11000) * 0.37) % 1);
        skyPictures(stage, t, resting, beat);
        for (let i = 0; i < state.landAt.length; i += 1) state.cells[state.landAt[i]] = state.landColor[i];

        const rings = [];
        const ring = (from, far, lasts, strong) => {
            const k = (t - from) / lasts;
            if (k > 0 && strong * (1 - k) > 0.14) rings.push({far: 3 + ease.out(k) * far, strong: strong * (1 - k)});
        };
        for (const [i, delay] of [0, 170].entries()) ring(HOP + 290 + delay, stage.W * 0.2, 1100, 0.7 - i * 0.2);
        for (const [i, delay] of [0, 150, 360].entries()) ring(LAND + delay, stage.W * 0.5, 1500 - delay, 1 - i * 0.22);
        const waves = [];
        const wave = (from, strong) => { const far = (t - from) * 0.15 * unit; if (far > 0 && far < stage.W) waves.push({far, wide: (14 + far * 0.08) * unit, strong: strong * (1 - far / stage.W)}); };
        wave(LAND, 1.1);
        if (round > 0) {
            const from = LENGTH - 1200 + round * BEAT + 500;
            wave(from, 0.75);
            wave(from - BEAT, round > 1 ? 0.75 : 0);
            ring(from, stage.W * 0.17, 2400, 0.55);
        }
        paintLake(stage, t, rings, waves);
        if (t > LAND) pool(stage, t, beat);
        if (t > MELT && t < LINES + 500) flight(stage, t);
        if (t >= FALL && t < LAND + 700) fall(stage, t);
        state.image.data.set(state.bytes);
        stage.g.putImageData(state.image, 0, 0);

        if (t < MELT + 580) goodbye(stage, t);
        if (t >= LAND + 30) arrival(stage, t);
        splash(stage, t);
    }

    TradeShow.add('constellation', {
        title: 'Constellation',
        // As small as the pixels of the sprites in a small window, so that both fit into the sky in their true shape
        get cell() { return Math.min(4, Math.max(2, Math.floor(Math.min(innerWidth / 205, innerHeight / 235)))); },
        length: 6500,
        rate: 60,

        load(stage) {
            const {W, H, home, state, random} = stage;
            const horizon = Math.min(Math.round(H * 0.6), home.y - 12), middle = Math.round(W / 2);
            const image = stage.g.createImageData(W, H), cells = new Uint32Array(W * H);
            Object.assign(state, {W, H, horizon, middle, unit: horizon / 106, colors: stage.light ? DUSK : NIGHT, image, cells, bytes: new Uint8ClampedArray(cells.buffer), above: new Uint32Array(W * horizon)});
            paintWorld(stage);
            // In whole pixels wherever both have room next to each other
            const {mine, theirs} = stage, gap = 5, size = Math.min(1, (W * 0.96 - gap) / (mine.art.width + theirs.art.width), (horizon * 0.8) / Math.max(mine.art.height, theirs.art.height));
            const own = state.own = constellation(stage, mine, size, !mine.isBall), second = state.second = constellation(stage, theirs, size, false);
            state.center = Math.round(Math.max(horizon * 0.43, Math.max(own.h, second.h) / 2 + 5));
            // Nose to nose: as close as they get without touching, in any row
            let far = 0;
            own.right.forEach((right, y) => second.left.forEach((left, j) => { if (Math.abs(j - (second.h >> 1) - y + (own.h >> 1)) < 5) far = Math.max(far, right + left + gap); }));
            const shift = Math.round((own.w / 2 - far - second.w / 2) / 2);  // The pair stands in the middle.
            state.meet = [middle + shift, middle + shift + far];
            state.apart = Math.min(Math.round(W * 0.06), state.meet[0] - (own.w >> 1) - 3, W - state.meet[1] - (second.w >> 1) - 3);
            state.start = Math.min(Math.round(middle + W * 0.2), W - (own.w >> 1) - 4);
            state.arc = Math.min(horizon * 0.05, state.center - own.h / 2 - 3);
            const every = Math.max(1, own.body.length / 420);
            const picked = [...own.stars, ...Array.from({length: Math.floor(own.body.length / every)}, (_, i) => own.body[Math.floor((i + random() * 0.99) * every)])];
            state.sparks = picked.map((one) => ({...one, color: one.full || own.pale, size: one.size || 0, wild: random(), takes: 720 + random() * 230,
                leaves: MELT + 560 * turnOf(stage, one.v, Math.floor((one.u * mine.w * stage.cell) / 4), Math.floor((one.v * mine.h * stage.cell) / 4))}));
        },

        play: scene,
        still(stage) { scene(stage, LENGTH); },
        rest(stage, t) { scene(stage, LENGTH + t); },
    });
})();
