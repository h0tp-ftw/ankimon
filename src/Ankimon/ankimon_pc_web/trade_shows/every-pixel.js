// Every pixel: a great hall that is all mosaic, lapis and gold at night, turquoise and coral by day. The player's
// Pokémon stands in front, the other one far away before the gold of the apse. Pixel by pixel, each comes apart
// into a ribbon and is whole again halfway, where they stand face to face. Then the two ribbons go through each
// other and trade places, and the last pixel falls. The little tiles light up wherever one of them is.
(() => {
    'use strict';

    // Tiles of one kind have a few colors, or it wouldn't look laid by hand.
    const NIGHT = {
        lapis: ['#1b2f8f', '#21399f', '#182a80', '#2743ae'], deep: ['#121f66', '#162572', '#0f1a59'], gold: ['#d59d35', '#e8b74c', '#f3cd6d', '#bd8429'],
        ivory: ['#b9b8cf', '#c9c7da', '#a9a9c6'], sea: ['#1f8ea0', '#27a3ae', '#197c93'], stone: ['#3a4a9c', '#4354a8', '#33428f'], shade: ['#0c1444', '#0f184d'],
        window: ['#6fc3dd', '#8ad6e6', '#59aed0'], star: ['#f3cd6d', '#ffe39a'], glow: ['#eab347', '#f7c95f', '#ffdc84', '#dda03a'], halo: ['#a9dcea', '#bde6ef', '#97d0e2'], grout: '#070b2b', shadow: '#050823', white: '#fff6da', low: 0.78, end: 1.35,
    };
    const DAY = {
        lapis: ['#3fa9b8', '#4db6c2', '#369cae', '#5cc2ca'], deep: ['#2f8ea6', '#3799af', '#28829b'], gold: ['#e3a83a', '#f0bd55', '#f8d27c', '#d3942c'],
        ivory: ['#f6ead0', '#fbf2df', '#eedfc0'], sea: ['#d9714d', '#e58560', '#cc6241'], stone: ['#e9d3a9', '#f0dcb6', '#e1c898'], shade: ['#227088', '#1d667f'],
        window: ['#fffbe9', '#fff3cf', '#ffffff'], star: ['#fff3cf', '#ffffff'], glow: ['#f0b544', '#fbca62', '#ffdb88', '#e6a63a'], halo: ['#fff8e2', '#fffdf2', '#fdf0cc'], grout: '#5d6a6b', shadow: '#2a4650', white: '#ffffff', low: 1, end: 1.05,
    };
    // When each part begins, in milliseconds
    const [LOOK, HOP, LEAVE, COME, MEET, PART, CLICK, END] = [360, 690, 1130, 980, 2440, 3420, 5400, 6500];
    const FAR = 1e9, TURN = Math.PI * 2;
    // What a tile does besides taking light: gold glints, lamps shine, and others belong to one of the two.
    const [PLAIN, GOLD, STAR, MINE, THEIRS, HALF, APSE, LAMP, RING] = [0, 1, 2, 3, 4, 5, 6, 7, 8];
    // Around the round picture in the floor, one band of each of the two winds around the other.
    const BRAID = ['.bb..aa.', 'boobaooa', 'aooaboob', '.aa..bb.'];

    const clamp = (k, low = 0, high = 1) => Math.min(high, Math.max(low, k));
    const smooth = (k) => k * k * (3 - 2 * k);
    const part = (t, from, to) => clamp((t - from) / (to - from));
    const pack = (r, g, b) => (0xff000000 | (Math.min(255, b) << 16) | (Math.min(255, g) << 8) | Math.min(255, r)) >>> 0;
    const half = (one, two) => ((((one >>> 1) & 0x7f7f7f) + ((two >>> 1) & 0x7f7f7f)) | 0xff000000) >>> 0;

    // ---------------- The hall ----------------
    // Lengths are cells of 2 px. X goes to the right from the middle, Y up from the floor, z away from us. At z = 0,
    // where a Pokémon stands in front, 1 is one cell.
    function measure({W, H, home, mine, theirs}) {
        const [wide, high, floor] = [W * 2, H * 2, home.y * 2];
        // The one far away stands above the head of the one in front, so they never cover each other.
        const feet = clamp(floor - Math.max(mine.h, theirs.h) * 2 - 6, high * 0.25, high * 0.41);
        const away = 0.25, eye = Math.round(Math.max(high * 0.09, (feet - away * floor) / (1 - away)));
        const [up, F, side] = [floor - eye, high * 1.15, Math.max(wide * 0.6, high * 0.56)], small = (feet - eye) / up;
        const last = small * 0.86, end = F / last - F, medal = Math.min(wide * 0.4, F * 0.99 * (1 - up / (high - eye)));
        const rise = clamp((eye - high * 0.045) / last, high * 0.35, high * 1.3);
        const bay = end / 4, spring = up + rise * 0.28;
        return {
            wide, high, middle: home.x * 2, floor, eye, up, F, side, end, last, bay, spring, vault: rise * 0.72, small, apse: F / small - F,
            open: bay * 0.35, arch: spring * 0.42, bend: Math.min(bay * 0.35, spring * 0.38), medal, path: medal * 0.4, grain: clamp(high / 360, 0.95, 1.5),  // Larger tiles in a larger window
            // Behind the head of the one far away there is a round light: its middle and how far it goes
            halo: up - (feet - high * 0.08 - eye) / last, bright: Math.min((high * 0.085) / last, side * 0.7 * 0.6),
        };
    }

    // Finds the tile behind every cell of the window, once. After that, a picture only has to color the tiles.
    function layTiles(stage, hall, colors) {
        const {random, rgb} = stage, {wide, high, middle, eye, up, F, side, end, last, bay, spring, vault, apse, open, arch, bend, medal, path, halo, bright, grain} = hall;
        const known = new Map(), tiles = [], map = new Uint32Array(wide * high);
        const tile = (key, make) => {
            let id = known.get(key);
            if (id === undefined) {
                const [name, kind = PLAIN, shade = 1] = make(), list = colors[name];
                known.set(key, id = tiles.length);
                tiles.push({color: rgb(list[Math.floor(random() * list.length)]).map((c) => c * shade * (0.95 + random() * 0.1)), kind, x: 0, y: 0, z: 0, n: 0});
            }
            return id;
        };
        const key = (surface, bayAt, a, b) => ((surface * 64 + bayAt + 8) * 4096 + a + 2048) * 4096 + b + 2048;
        const scaleAt = (z) => F / (F + z);
        // The rows of the floor: a golden one at every pier, and between them as many as can be seen
        const row = new Int32Array(high + 1), golden = new Uint8Array(high + 1);
        for (let i = 4, n = 0; i >= -1; i -= 1) {
            const [top, bottom] = [eye + up * scaleAt(end - i * bay), i < 0 ? high : Math.min(high, eye + up * Math.min(9, 1 / Math.max(0.05, 1 + (end - (i + 1) * bay) / F)))].map(Math.round);
            const count = Math.max(1, Math.round((bottom - top - 2) / grain / [3, 3, 4, 5, 6][Math.max(0, i)] || 1));
            for (let y = top; y < bottom; y += 1) {
                const at = y < top + 3 ? 0 : 1 + Math.floor(((y - top - 3) / Math.max(1, bottom - top - 3)) * count);
                row[y] = n + at; golden[y] = at ? 0 : 1;
            }
            n += count + 1;
        }
        const wave = medal / 12;
        for (let py = 0; py < high; py += 1) for (let px = 0; px < wide; px += 1) {
            const [dx, dy] = [px + 0.5 - middle, py + 0.5 - eye], left = dx < 0 ? 1 : 0;
            const toFloor = dy > 0 ? up / dy : FAR, toEnd = 1 / last;
            const at = (m) => [dx * m, up - dy * m, F * m - F];
            let toSide = side / Math.max(0.01, Math.abs(dx)), vaulted = false;
            if (up - dy * toSide > spring) {
                const [a, b, c] = [(dx / side) ** 2 + (dy / vault) ** 2, (2 * (spring - up) * dy) / vault ** 2, ((spring - up) / vault) ** 2 - 1];
                [toSide, vaulted] = [(-b + Math.sqrt(b * b - 4 * a * c)) / (2 * a), true];
            }
            const m = Math.min(toFloor, toEnd, toSide);
            let [X, Y, z] = at(m), id;
            const k = Math.floor((end - z) / bay), deep = (end - z) / bay - k - 0.5;  // The bay, counted from the end
            const [near, distant] = [scaleAt(Math.max(-F * 0.4, end - (k + 1) * bay)), scaleAt(end - k * bay)];
            if (m === toFloor) {
                const far = Math.hypot(X, z);
                if (far < medal) {  // The great round picture: a Poké Ball in a braid of two bands
                    const ring = Math.min(11, Math.floor(far / wave)), braid = ring > 6 && ring < 11, n = braid ? 56 : [3, 9, 16, 20, 26, 32, 38][ring] || 64;
                    const i = Math.floor((Math.atan2(z, X) / TURN + 1) * n) % n;
                    id = tile(key(1, 0, ring, i), () => {
                        const deepAt = Math.sin(((i + 0.5) / n) * TURN) * (ring + 0.5);
                        if (ring === 11 || ring === 6) return ['gold', GOLD];
                        if (braid) return {a: ['ivory', MINE], b: ['ivory', THEIRS], o: ['ivory', RING], '.': ['shade']}[BRAID[ring - 7][i % 8]];
                        if (ring < 2) return ['ivory', RING];
                        if (ring < 3 || Math.abs(deepAt) < 0.7) return ['shade'];
                        return deepAt > 0 ? ['stone', HALF] : ['ivory', RING];
                    });
                } else {
                    const width = (5.4 * grain) / Math.max(0.2, distant), i = Math.floor(X / width + 0.5), r = row[py];
                    id = tile(key(2, Math.max(0, k), i, r), () => {
                        const [x, edge] = [Math.abs(i * width), Math.abs(Math.abs(i * width) - path) < width * 0.5];
                        if (golden[py]) return ['gold', GOLD];
                        if (z > apse - bay && Math.hypot(X, (z - apse) * 0.5) < path * 1.5) return ['ivory', APSE];
                        if (edge) return ['gold', GOLD];
                        if (x < path) return (r + Math.abs(i)) % 4 < 2 ? ['sea'] : ['stone'];
                        return (r + i) % 6 === 0 || (r - i + 600) % 6 === 0 ? ['stone'] : ['deep'];
                    });
                }
            } else if (m === toEnd) {  // The apse: rays of gold
                const [cy, wall, size] = [spring * 0.62, side * 0.7, (4.4 * grain) / last], far = Y > cy ? Math.hypot(X / wall, (Y - cy) / (wall * 0.95)) : Math.abs(X) / wall;
                if (far < 1.13 && far > 1) {
                    const i = Y > cy ? Math.floor((Math.atan2(Y - cy, X) / Math.PI) * 22) : -1 - Math.floor((cy - Y) / size);
                    id = tile(key(3, left, 0, i), () => (i & 1 ? ['ivory', APSE] : ['gold', GOLD]));
                } else if (far <= 1) {
                    const ring = Math.floor((Math.hypot(X, Y - halo) - bright) / size), n = ring < -2 ? 12 : ring < 3 ? 24 : 48, i = Math.floor((Math.atan2(Y - halo, X) / TURN + 1) * n);
                    id = tile(key(4, 0, ring, i), () => (ring < 0 ? ['halo', LAMP] : ring < 1 ? ['ivory', APSE] : ['glow', LAMP, Math.floor((i * 24) / n) & 1 ? 1 : 0.86]));
                } else {
                    const [i, j] = [Math.floor(X / size + 0.5), Math.floor(Y / size)];
                    id = tile(key(5, 0, i, j), () => ((i + j) % 5 === 0 || (i - j + 100) % 5 === 0 ? ['gold', GOLD, colors.end] : ['lapis', PLAIN, colors.end]));
                }
            } else if (vaulted) {
                const n = Math.max(8, Math.round((side * 2.9 * (near + distant)) / 2 / 6 / grain)), long = Math.max(3, Math.round((side * 0.8 * (near - distant)) / 6 / grain));
                const angle = Math.atan2((Y - spring) / vault, X / side) / Math.PI, i = Math.floor(angle * n), j = Math.floor((deep + 0.5) * long);
                if (Math.abs(deep) > 0.44) id = tile(key(6, k, i, deep > 0 ? 1 : 0), () => (i % 3 ? ['gold', GOLD] : ['ivory']));
                else id = tile(key(7, k, i, j), () => {  // Stars in rows, and every other row between those of the last
                    const [a, b] = [(i + (Math.floor(j / 3) & 1) * 3) % 6, j % 3];
                    return a === 2 && b === 1 ? ['star', STAR] : ['lapis'];
                });
            } else {
                const [across, size] = [deep * bay, (6.2 * grain) / ((near + distant) / 2)];
                const bow = Y > arch ? Math.hypot(across / open, (Y - arch) / bend) : Math.abs(across) / open;
                if (bow < 1) {  // Through the arch: how thick it is, and the aisle behind it
                    const thick = (side * 1.13) / Math.abs(dx), wall = (side * 1.7) / Math.abs(dx);
                    [X, Y, z] = at(Math.min(thick, toFloor));
                    const behind = z - (end - (k + 0.5) * bay), inside = Y > arch ? Math.hypot(behind / open, (Y - arch) / bend) : Math.abs(behind) / open;
                    if (inside >= 1) id = tile(key(8, k * 2 + left, 0, Math.floor(Y > arch ? (Math.atan2(Y - arch, behind) / Math.PI) * 14 : -1 - Y / size)), () => ['stone', PLAIN, 0.72]);
                    else {
                        [X, Y, z] = at(Math.min(wall, toFloor));
                        const [i, j] = [Math.floor(z / (size * 1.6)), Math.floor((toFloor < wall ? Math.abs(X) : Y) / (size * 1.2))];
                        const c = (end - z) / bay, off = Math.abs(c - Math.floor(c) - 0.5) * bay, top = arch * 1.15;
                        const pane = toFloor >= wall && Y > arch * 0.45 && (Y > top ? Math.hypot(off, Y - top) : off) < bay * 0.17;
                        id = tile(key(pane ? 9 : toFloor < wall ? 10 : 11, k * 2 + left, i, j), () => (pane ? ['window', LAMP] : ['shade', PLAIN, toFloor < wall ? 1.25 : 1]));
                    }
                } else {
                    const [i, j] = [Math.floor((deep + 0.5) * Math.max(6, Math.round((side * (near - distant)) / 6 / grain))), Math.floor(Y / size)], pier = Math.abs(across) - open;
                    if (Y > spring * 0.87) {  // The frieze below the vault
                        const strip = Math.min(3, Math.floor(((Y - spring * 0.87) / (spring * 0.13)) * 4));
                        id = tile(key(12, k * 2 + left, i, strip), () => (strip % 3 === 0 ? ['gold', GOLD] : (i + strip) % 3 ? ['sea'] : ['ivory']));
                    } else if (Y > arch && bow < 1.2) {
                        const angle = Math.floor((Math.atan2(Y - arch, across) / Math.PI) * 15);
                        id = tile(key(13, k * 2 + left, angle, 0), () => (angle & 1 ? ['ivory', PLAIN, 0.95] : ['sea']));
                    } else if (Y < arch) {  // A round column, with its light side toward the apse
                        const turn = clamp((deep > 0 ? -pier : pier) / (bay * 0.15), -1, 1), edge = Y > arch - spring * 0.05 || Y < spring * 0.04;
                        const strip = Math.floor((turn + 1) * Math.max(2, Math.round((side * 0.3 * (near - distant)) / 9 / grain)));
                        id = tile(key(14, Math.floor((end - z) / bay + 0.5) * 2 + left, strip, edge ? 2000 : j), () => (edge ? ['gold', GOLD] : ['ivory', PLAIN, 0.62 + 0.34 * clamp(1 - Math.abs(turn - 0.35))]));
                    } else id = tile(key(15, k * 2 + left, i, j), () => ((i + j) % 5 === 0 ? ['stone'] : ['lapis']));
                }
            }
            const it = tiles[id];
            it.x += X; it.y += Y; it.z += z; it.n += 1;
            map[py * wide + px] = id;
        }
        // Where two tiles meet there is grout, and the light catches the edge after it.
        const edged = new Uint32Array(map.length);
        for (let n = 0; n < map.length; n += 1) {
            const [id, x] = [map[n], n % wide], small = tiles[id].n < 7;
            const next = (x < wide - 1 && map[n + 1] !== id) || (n + wide < map.length && map[n + wide] !== id);
            edged[n] = id * 3 + (small ? 0 : next ? 2 : x && n >= wide && (map[n - 1] !== id || map[n - wide] !== id) ? 1 : 0);
        }
        return {map: edged, tiles: tiles.map((it) => ({...it, x: it.x / it.n, y: it.y / it.n, z: it.z / it.n, angle: Math.atan2(it.z, it.x), noise: random(), phase: random()}))};
    }

    // The colors of all tiles for one picture. `lights` are [X, Y, z, how far, r, g, b, how strong], and `rings` are
    // waves of light over the floor and up the walls: [X, z, how far it is, how wide, r, g, b, how strong].
    function colorTiles({state, light}, t, lights, rings = []) {
        const {tiles, table, tones, hall, colors, grout} = state, dusk = light ? 0.5 : 0.22;
        const come = smooth(part(t, 0, 750)) * (hall.end * 1.3 + 300), stars = (hall.end + 400) * (1 - part(t, MEET, PART - 200));
        const toMine = part(t, state.back.arrive - 100, state.back.arrive + 500), click = part(t, CLICK, CLICK + 1000) * (hall.end * 1.3 + 100), meet = part(t, MEET - 60, MEET + 420) * hall.medal * 1.1;
        const quiet = (light ? 0.26 : 0.5) * smooth(part(t, LEAVE, LEAVE + 600));  // While they are on their way, the hall is dim, and the last pixel lights it again.
        const pass = 0.42 * (smooth(part(t, PART - 100, PART + 400)) - smooth(part(t, state.in.arrive - 350, state.in.arrive)));  // So that the two ribbons are brighter than the gold behind them
        for (let i = 0; i < tiles.length; i += 1) {
            const it = tiles[i], {kind, noise, phase, color} = it, from = Math.hypot(it.x, it.z), dark = clamp((come - from) / 220 + noise * 0.6);
            let [r, g, b] = color, k = (dusk + (1 - dusk) * dark) * (colors.low + (1 - colors.low) * clamp(1 - from / (hall.end * 1.2))), tone = null, own = 0.86;
            if (kind === MINE) tone = tones.mine;
            else if (kind === THEIRS) tone = tones.theirs;
            else if (kind === HALF) tone = (it.x > 0 ? meet > it.x : click > from) ? tones.theirs : tones.mine;  // The color of the own one at first, then half of each, and that of the new one in the end
            else if (kind === APSE) tone = toMine > noise ? tones.mine : tones.theirs;
            else if (kind === STAR) {
                const lit = clamp((it.z - stars) / 160);
                k = (0.5 + 0.5 * lit) * k + lit * (0.16 + 0.16 * Math.sin(t * 0.0016 + phase * TURN));
            } else if (kind === LAMP) k = (0.55 + 0.67 * dark) * (1 - pass);
            else if (kind === GOLD && Math.sin(t * 0.0013 + phase * 40) > 0.965) k *= 1.35;  // Now and then one of them catches the light.
            if (click < from + noise * 60) k *= 1 - quiet * (kind === STAR || kind === LAMP ? 0.3 : clamp(from / hall.medal - 0.4));
            if (kind === MINE || kind === THEIRS) k *= 1 + 0.28 * Math.max(0, Math.sin(it.angle * 2 - t * 0.0015));  // Light runs around the braid.
            if (tone) { r += (tone[0] - r) * own; g += (tone[1] - g) * own; b += (tone[2] - b) * own; }
            const soak = kind === LAMP ? 0 : kind === GOLD || kind === STAR ? 0.95 : tone || kind === RING ? 0.3 : 0.75;  // What shines itself takes none.
            r *= k; g *= k; b *= k;
            for (let j = 0; j < lights.length; j += 1) {
                const at = lights[j], [dx, dy, dz] = [it.x - at[0], it.y - at[1], it.z - at[2]], close = 1 - (dx * dx + dy * dy + dz * dz) / (at[3] * at[3]);
                if (close <= 0) continue;
                const step = Math.min(0.85, Math.floor(close * at[7] * 5 + noise * 0.9) * 0.2 * soak);  // In steps, tile by tile
                if (step <= 0) continue;
                r += (at[4] * 0.74 + color[0] * 0.5 - r) * step; g += (at[5] * 0.74 + color[1] * 0.5 - g) * step; b += (at[6] * 0.74 + color[2] * 0.5 - b) * step;
            }
            for (const ring of rings) {
                const behind = ring[2] - Math.hypot(it.x - ring[0], it.y, it.z - ring[1]);
                if (behind < 0 || behind > ring[3]) continue;
                const step = Math.floor((1 - behind / ring[3]) * 4 + noise) * 0.25 * ring[7];
                r += (ring[4] * 0.8 + 60 - r) * step; g += (ring[5] * 0.8 + 60 - g) * step; b += (ring[6] * 0.8 + 60 - b) * step;
            }
            table[i * 3] = pack(r, g, b);
            table[i * 3 + 1] = pack(r * 1.14 + 10, g * 1.14 + 10, b * 1.14 + 10);
            table[i * 3 + 2] = pack(grout[0] * 0.6 + r * 0.34, grout[1] * 0.6 + g * 0.34, grout[2] * 0.6 + b * 0.34);
        }
    }

    // ---------------- The Pokémon and their pixels ----------------
    // A Pokémon at a size, on cells of 2 px. Made smaller, each cell is the mean of what it covers, so it stays clear.
    function pictureOf(stage, mon, zoom, flip) {
        const [w, h] = [Math.round(mon.art.width * mon.unit * 0.5), Math.round(mon.art.height * mon.unit * 0.5)];
        const full = stage.canvas(w, h), pen = stage.context(full);
        if (flip) { pen.translate(w, 0); pen.scale(-1, 1); }
        pen.drawImage(mon.art, 0, 0, w, h);
        const from = new Uint32Array(pen.getImageData(0, 0, w, h).data.buffer);
        const [width, height] = [Math.max(1, Math.round(w * zoom)), Math.max(1, Math.round(h * zoom))];
        const target = stage.canvas(width, height), g = stage.context(target), image = g.createImageData(width, height), data = new Uint32Array(image.data.buffer);
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const sum = [0, 0, 0];
            let [n, all] = [0, 0];
            for (let py = Math.floor((y * h) / height); py < Math.max(Math.floor((y * h) / height) + 1, Math.floor(((y + 1) * h) / height)); py += 1) {
                for (let px = Math.floor((x * w) / width); px < Math.max(Math.floor((x * w) / width) + 1, Math.floor(((x + 1) * w) / width)); px += 1) {
                    const color = from[py * w + px];
                    all += 1;
                    if (color >>> 24 < 100) continue;
                    n += 1; sum[0] += color & 255; sum[1] += (color >> 8) & 255; sum[2] += (color >> 16) & 255;
                }
            }
            if (n * 2 >= all) data[y * width + x] = pack(sum[0] / n, sum[1] / n, sum[2] / n);
        }
        g.putImageData(image, 0, 0);
        return {canvas: target, data, w: width, h: height};
    }

    // A place to stand: X and z of its feet, and how large it is there
    function placeAt(stage, hall, mon, X, z, zoom, flip) {
        const s = hall.F / (hall.F + z), look = pictureOf(stage, mon, zoom, flip), [x, y] = [Math.round(hall.middle + X * s), Math.round(hall.eye + hall.up * s)];
        const offset = Math.round(-look.w / 2);
        return {...look, X, z, zoom, x, y, s, left: flip ? x - offset - look.w : x + offset, top: y - look.h};
    }

    // Its pixels in little blocks: fewer and larger ones can be followed by eye.
    function takeApart(stage, mon, flip) {
        const {data, w, h} = pictureOf(stage, mon, 1, flip), {rgb, mix, light, random} = stage;
        const size = w * h > 9000 ? 3 : 2, list = [];
        const [glow, ink] = [rgb(mix(mon.color, 'white', light ? 0.1 : 0.45)), rgb(mix(mon.color, '#1a2a5a', 0.5))];
        for (let y = 0; y < h; y += size) for (let x = 0; x < w; x += size) {
            const sum = [0, 0, 0];
            let n = 0;
            for (let py = y; py < Math.min(h, y + size); py += 1) for (let px = x; px < Math.min(w, x + size); px += 1) {
                const color = data[py * w + px];
                if (color >>> 24 > 100) { n += 1; sum[0] += color & 255; sum[1] += (color >> 8) & 255; sum[2] += (color >> 16) & 255; }
            }
            if (!n) continue;
            // In the air each is a tile that shines, so its outlines take some of the color of its type.
            const mean = sum.map((c) => c / n), lum = mean[0] * 0.3 + mean[1] * 0.59 + mean[2] * 0.11, share = clamp((135 - lum) / 120) * 0.7, to = light ? ink : glow;
            const [r, g, b] = mean.map((c, i) => c + (to[i] - c) * share);
            list.push({
                x, y, side: flip ? (x + size / 2) / w : 1 - (x + size / 2) / w, over: 1 - (y + size / 2) / h, noise: random(), roll: random(), dx: random() + random() - 1, dy: random() + random() - 1,
                shine: pack(r * 1.2 + 34, g * 1.2 + 34, b * 1.2 + 34), body: pack(r, g, b), dim: pack(r * 0.72, g * 0.72, b * 0.76),
            });
        }
        const crown = list.reduce((best, dot) => (dot.y < best.y || (dot.y === best.y && Math.abs(dot.x - w / 2) < Math.abs(best.x - w / 2)) ? dot : best));
        return {list, size, w, h, crown, color: rgb(mon.color)};
    }

    // A way through the hall as a smooth line, and where each point of it is in the window
    function wayOf({middle, eye, up, F}, from, points, to, swell) {
        const middleOf = (place) => [place.X, (place.h * 0.5) / place.s, place.z], all = [middleOf(from), ...points, middleOf(to)];
        const line = [...Array(121)].map((_, i) => {
            const place = Math.min(all.length - 1.0001, (i / 120) * (all.length - 1)), j = Math.floor(place), f = place - j;
            const [p, q, r, s] = [all[Math.max(0, j - 1)], all[j], all[j + 1], all[Math.min(all.length - 1, j + 2)]];
            const [X, Y, z] = [0, 1, 2].map((c) => 0.5 * (2 * q[c] + (r[c] - p[c]) * f + (2 * p[c] - 5 * q[c] + 4 * r[c] - s[c]) * f * f + (3 * q[c] - p[c] - 3 * r[c] + s[c]) * f ** 3));
            // It never leaves the window, however large it is.
            const scale = F / (F + z), e = i / 120, [w, h] = [from.w + (to.w - from.w) * e, from.h + (to.h - from.h) * e].map((size) => size * 0.55 * swell + 4);
            return {X, Y, z, s: scale, x: X * scale, room: Math.max(1, middle - w), y: Math.max(h, eye + (up - Y) * scale)};
        });
        const most = Math.max(1, ...line.map(({x, room}) => Math.abs(x) / room));
        line.forEach((dot, i) => { dot.x = middle + dot.x * (1 - (1 - 1 / most) * Math.min(1, i / 15, (120 - i) / 15) * Math.min(1, Math.abs(dot.x) / dot.room)); });
        return line;
    }

    const spot = {x: 0, y: 0, z: 0, k: 0, zoom: 1, face: 1};
    // Where one block is at a time. k is 0 before it goes and 1 when it is there.
    function follow(leg, dots, dot, t) {
        const begin = leg.begin + ((leg.rows ? dot.over : dot.side) * 0.82 + dot.noise * 0.18) * leg.spread, {from, to, line} = leg;
        const k = spot.k = part(t, begin, begin + leg.time);
        if (k <= 0 || k >= 1) return;
        const e = smooth(k), i = Math.min(119, Math.floor(e * 120)), f = e * 120 - i, [a, b] = [line[i], line[i + 1]];
        const away = smooth(Math.min(1, k / 0.35)) * smooth(Math.min(1, (1 - k) / 0.35)), zoom = (from.zoom + (to.zoom - from.zoom) * e) * (1 + 0.12 * away);
        // They stay about where they were next to each other, so the shape of the Pokémon can still be seen. As a
        // ribbon it turns around its way. The two are half a turn apart, so where they meet, they braid.
        const turn = e * leg.twist * TURN + leg.phase, reach = leg.reach * away * a.s, tight = 1 + (leg.swell - 0.9) * away, loose = away * 15 * zoom * leg.swell;
        const [ox, oy] = [(dot.x + dots.size / 2 - dots.w / 2) * zoom * (1 - 0.3 * away), (dot.y + dots.size / 2 - dots.h / 2) * zoom * tight];
        spot.x = a.x + (b.x - a.x) * f + ox + Math.cos(turn) * reach * 0.4 + dot.dx * loose;
        spot.y = a.y + (b.y - a.y) * f + oy + Math.sin(turn) * reach + dot.dy * loose;
        spot.z = a.z + (b.z - a.z) * f + Math.cos(turn) * leg.reach * 2 * away + oy * 0.5 * away;
        spot.zoom = zoom * (1 + (leg.swell * 1.5 - 1 + 0.5 * dot.roll) * away);
        spot.face = Math.sin(turn * 2 + dot.side * 5 + dot.roll);
    }

    function drawBlock({hall: {wide, high}, screen, depth}, x, y, size, z, body, top, low) {
        const [left, up] = [Math.round(x - size / 2), Math.round(y - size / 2)];
        for (let py = Math.max(0, up); py < Math.min(high, up + size); py += 1) for (let px = Math.max(0, left); px < Math.min(wide, left + size); px += 1) {
            const n = py * wide + px;
            if (z > depth[n]) continue;
            depth[n] = z;
            screen[n] = size > 2 && py === up + size - 1 ? low : size > 1 && py === up ? top : body;
        }
    }

    // All of its blocks on one leg of the way: those that wait, those in the air, and those that are there
    function drawLeg(state, dots, leg, t, skip) {
        const {hall: {wide, high}, screen, depth} = state;
        for (const dot of dots.list) {
            if (dot === skip) continue;
            follow(leg, dots, dot, t);
            const {k} = spot;
            if (k <= 0 || k >= 1) {
                const place = k <= 0 ? leg.from : leg.to, {zoom, left, top, w, h, data} = place;
                const [x0, x1, y0, y1] = [dot.x, dot.x + dots.size, dot.y, dot.y + dots.size].map((v) => Math.round(v * zoom));
                for (let y = y0; y < Math.min(h, y1); y += 1) for (let x = x0; x < Math.min(w, x1); x += 1) {
                    const color = data[y * w + x], [px, py] = [left + x, top + y], n = py * wide + px;
                    if (color >>> 24 && px >= 0 && px < wide && py >= 0 && py < high && depth[n] >= place.z) { screen[n] = color; depth[n] = place.z; }
                }
                continue;
            }
            const {x, y, z, zoom, face} = spot, size = Math.max(1, Math.round(dots.size * zoom));
            const glint = face > 0.9 && dot.noise > 0.5;
            drawBlock(state, x, y, size, z, glint ? dot.shine : face > -0.75 ? dot.body : dot.dim, dot.shine, dot.dim);
            // A few leave a trail, so that the way they took can be seen.
            if (dot.noise < 0.09) for (let i = 1; i < 9; i += 1) {
                follow(leg, dots, dot, t - i * 14);
                if (spot.k <= 0) break;
                for (let j = 0; j < 4; j += 1) {
                    const [px, py] = [Math.round(spot.x) + (j & 1), Math.round(spot.y) + (j >> 1)], n = py * wide + px;
                    if (px >= 0 && py >= 0 && px < wide && py < high && depth[n] === FAR) screen[n] = half(screen[n], dot.body);
                }
            }
        }
    }

    // A shadow in dots under its feet
    function drawShadow({state, dither}, place, share = 1, lift = 0) {
        if (share < 0.15) return;
        const {hall: {wide, high}, screen, dark} = state, reach = place.w * 0.46 * share * (1 - Math.min(0.5, lift * 0.02)), flat = Math.max(1.6, reach * 0.17);
        for (let y = Math.round(-flat); y <= flat; y += 1) for (let x = Math.round(-reach); x <= reach; x += 1) {
            const [px, py] = [place.x + x, place.y + y], k = 1.25 - Math.hypot(x / reach, y / flat);
            if (px >= 0 && px < wide && py >= 0 && py < high && k * 1.6 > dither(px, py)) screen[py * wide + px] = half(screen[py * wide + px], dark);
        }
    }

    // It stands at a place, and can be squashed or in the air.
    function stand({fine}, place, lift = 0, press = 0, flip = false) {
        const [w, h] = [Math.round(place.w * (1 + press * 0.7)), Math.round(place.h * (1 - press))];
        fine.save();
        fine.translate(place.left + place.w / 2, place.y - Math.round(lift));
        if (flip) fine.scale(-1, 1);
        fine.drawImage(place.canvas, Math.round(-w / 2), -h, w, h);
        fine.restore();
    }
    // A hop: how high, and how much it is squashed before and after
    function hop(t, from, long, high) {
        const k = part(t, from, from + long), land = part(t, from + long, from + long + 170), ready = part(t, from - 90, from);
        return [Math.sin(Math.PI * k) * high, k > 0 && k < 1 ? -0.06 * Math.sin(Math.PI * k) : Math.max(0.1 * smooth(ready) * (k > 0 ? 0 : 1), 0.12 * Math.sin(Math.PI * land))];
    }

    TradeShow.add('every-pixel', {
        title: 'Every pixel',
        cell: 4,
        length: 6500,  // END
        rate: 60,

        load(stage) {
            const {state, light, mine, theirs, mix, rgb, fine} = stage;
            const [colors, hall] = [light ? DAY : NIGHT, measure(stage)], {wide, high, F, up, side, end, apse} = hall;
            const {map, tiles} = layTiles(stage, hall, colors);
            Object.assign(state, {hall, colors, map, tiles, grout: rgb(colors.grout), dark: pack(...rgb(colors.shadow)), table: new Uint32Array(tiles.length * 3)});
            // Two of the same type still need two colors.
            const apart = Math.hypot(...rgb(mine.color).map((c, i) => c - rgb(theirs.color)[i]));
            const [one, two] = [mix(mine.color, 'white', light ? 0 : 0.12), apart > 60 ? mix(theirs.color, 'white', light ? 0 : 0.12) : mix(theirs.color2 === theirs.color ? theirs.color : theirs.color2, 'white', 0.5)];
            state.tones = {mine: rgb(one), theirs: rgb(two)};
            state.image = fine.createImageData(wide, high);
            state.screen = new Uint32Array(state.image.data.buffer);
            state.depth = new Float32Array(wide * high);

            // Halfway they stand as large as there is room for both. Without sprites, the engine shows a small ball in the end.
            const [w1, h1, w2, h2] = [mine.w * 2, mine.h * 2, theirs.w * 2, theirs.h * 2], close = Math.min(1, (wide * 0.425) / Math.max(w1, w2));
            const [z, gap, mini] = [F * (1 / Math.min(0.94, close) - 1), wide * 0.055, (w, h) => Math.min(mine.isBall ? 0.3 : 0.7, (side * hall.last * 1.25) / w, (hall.eye * 0.9) / h, (high * 0.15) / h)];
            const s = F / (F + z), place = (mon, x, depth, zoom, flip) => placeAt(stage, hall, mon, x, depth, zoom, flip);
            const [near, far] = [place(mine, 0, 0, 1, true), place(theirs, 0, apse, mini(w2, h2), false)];
            const [left, right] = [place(mine, -((w1 * close) / 2 + gap) / s, z, close, true), place(theirs, ((w2 * close) / 2 + gap) / s, z, close, false)];
            const [gone, home] = [place(mine, 0, apse, mini(w1, h1), true), place(theirs, 0, 0, theirs.isBall ? 0.5 : 1, false)];
            Object.assign(state, {near, far, left, right, gone, home, flash: {...home, canvas: stage.tinted(home.canvas, colors.white)}, mine: takeApart(stage, mine, true), theirs: takeApart(stage, theirs, false)});
            const swell = clamp(high / 360, 1, 1.4);  // In a larger window, they spread out more.
            const leg = (from, points, to, how) => ({from, to, swell, line: wayOf(hall, from, points, to, swell), arrive: how.begin + how.spread + how.time, ...how});
            state.out = leg(near, [[-wide * 0.06, up * 1.05, F * 0.1], [-wide * 0.25, up * 1.2, F * 0.3], [-wide * 0.4, up * 0.85, F * 0.2]], left, {begin: LEAVE, spread: 460, time: 850, twist: 1, phase: 0, reach: high * 0.03});
            state.come = leg(far, [[side * 0.2, up * 0.95, end * 0.6], [side * 0.62, up * 1.3, end * 0.3], [wide * 0.42, up * 1.05, F * 0.22]], right, {begin: COME, spread: 420, time: 1040, twist: 1, phase: Math.PI, reach: high * 0.03});
            state.back = leg(left, [[-wide * 0.36, up * 1.1, F * 0.15], [0, up * 1.0, F * 0.32], [side * 0.55, up * 1.15, end * 0.28], [side * 0.36, up * 0.95, end * 0.58]], gone, {begin: PART, spread: 420, time: 1380, twist: 1.5, phase: 0, reach: high * 0.07});
            state.in = leg(right, [[wide * 0.38, up * 1.1, F * 0.15], [0, up * 1.0, F * 0.32], [-wide * 0.36, up * 0.85, F * 0.15], [-wide * 0.2, up * 0.4, -F * 0.05]], home, {begin: PART, spread: 460, time: 1250, twist: 1.5, phase: Math.PI, rows: true, reach: high * 0.07});
        },

        play(stage, t) {
            const {state} = stage, {mine, theirs, near, far, left, right, gone, home, out, come, back} = state, {up, high, medal} = state.hall;
            const [lights, acts, own, hers] = [[], [], mine.color, theirs.color];
            // Light goes with each of them: around its feet, and along the ribbon.
            const leaving = (leg) => 1 - part(t, leg.begin + 200, leg.begin + leg.spread + 260), there = (leg) => part(t, leg.arrive - leg.spread, leg.arrive);
            const pool = (place, color, power) => { if (power > 0.02) lights.push(this.pool(stage, place, color, power)); };
            pool(near, own, smooth(part(t, 0, 400)) * leaving(out));
            pool(far, hers, smooth(part(t, 200, 700)) * leaving(come));
            pool(left, own, 1.6 * there(out) * leaving(back));
            pool(right, hers, 1.6 * there(come) * leaving(state.in));
            pool(gone, own, there(back));
            pool(home, hers, there(state.in));
            for (const [leg, color] of [[out, own], [come, hers], [back, own], [state.in, hers]]) for (const at of [0.1, 0.5, 0.9]) {
                const k = part(t, leg.begin + at * leg.spread, leg.begin + at * leg.spread + leg.time), dot = leg.line[Math.round(smooth(k) * 120)];
                if (k > 0 && k < 1) lights.push([dot.X, dot.Y, dot.z, up * 1.4, ...color, 1.1 * Math.min(1, k * 5, (1 - k) * 5)]);
            }
            const rings = [], ring = (place, begin, color, reach, long, power) => {
                const k = part(t, begin, begin + long);
                if (k > 0 && k < 1) rings.push([place.X, place.z, stage.ease.out(k) * reach, medal * 0.4 + stage.ease.out(k) * reach * 0.3, ...color, power * (1 - k * k)]);
            };
            ring(near, LOOK + 220, own, medal * 1.6, 520, 0.7);
            ring(near, HOP + 280, own, medal * 2.4, 700, 0.9);
            ring(left, MEET + 480, own, medal * 1.5, 700, 0.7);
            ring(right, MEET + 640, hers, medal * 1.5, 700, 0.7);
            ring(home, CLICK, hers, state.hall.end * 0.9, 1050, 1);

            // Who stands where, and which pixels are on their way
            const legs = [], shadows = [];
            if (t < COME) { shadows.push([far, 1]); acts.push([far, ...hop(t, LOOK + 160, 240, high * 0.012)]); } else if (t < come.arrive) { shadows.push([far, leaving(come)], [right, there(come)]); legs.push([theirs, come]); }
            if (t < LEAVE) {  // It looks back, and hops twice.
                const [lift, press] = t < HOP - 90 ? hop(t, LOOK, 220, high * 0.03) : hop(t, HOP, 280, high * 0.06);
                shadows.push([near, 1, lift]);
                acts.push([near, lift, press, t < LOOK + 110]);
            } else if (t < out.arrive) { shadows.push([near, leaving(out)], [left, there(out)]); legs.push([mine, out]); }
            if (t >= out.arrive && t < PART) { shadows.push([left, 1]); acts.push([left, ...hop(t, MEET + 220, 260, high * 0.03)]); }
            if (t >= come.arrive && t < PART) { shadows.push([right, 1]); acts.push([right, ...hop(t, MEET + 380, 260, high * 0.03)]); }
            if (t >= PART) {
                if (t < back.arrive) { shadows.push([left, leaving(back)], [gone, there(back)]); legs.push([mine, back]); }
                else { shadows.push([gone, 1]); acts.push([gone, ...this.wave(stage, t)]); }
                if (t < CLICK) { shadows.push([right, leaving(state.in)], [home, there(state.in)]); legs.push([theirs, state.in]); }
                else { shadows.push([home, 1]); acts.push([home, 0, 0.13 * Math.sin(part(t, CLICK, CLICK + 420) * TURN) * (1 - part(t, CLICK, CLICK + 420))]); }
            }
            if (t > state.in.arrive - 200 && t < CLICK) lights.push([0, home.h + high * 0.1, 0, medal * 0.8, ...stage.rgb(state.colors.star[0]), 0.7]);  // The last pixel shines.
            this.paint(stage, t, lights, rings, shadows, acts, legs);
        },

        still(stage) { this.after(stage, END); },
        rest(stage, t) { this.after(stage, END + t); },

        // The engine shows the new one. The other hops now and then, far away, where the new one came from.
        after(stage, t) {
            const {gone, home, mine, theirs} = stage.state;
            const breath = 1 + 0.14 * Math.sin((t - END) * 0.0014);
            this.paint(stage, t, [this.pool(stage, gone, mine.color, 1), this.pool(stage, home, theirs.color, breath)], this.greeting(stage, t), [[gone, 1], [home, 1]], [[gone, ...this.wave(stage, t)]], []);
        },
        wave: ({state}, t) => hop((t - state.back.arrive) % 4200, 700, 260, state.hall.high * 0.016),
        greeting({state, ease}, t) {  // And where it lands, light goes out over the floor.
            const k = part((t - state.back.arrive) % 4200, 960, 2300);
            return t > END + 1000 && k > 0 && k < 1 ? [[0, state.gone.z, ease.out(k) * state.hall.end * 0.8, state.hall.medal * (0.5 + k), ...state.mine.color, 0.55 * (1 - k)]] : [];
        },
        pool: ({state, light}, place, color, power) => [place.X, 0, place.z, state.hall.medal * (0.75 + 0.7 * place.zoom), ...color, power * (light ? 0.6 : 0.7)],

        paint(stage, t, lights, rings, shadows, acts, legs) {
            const {state, fine} = stage, {screen, map, table} = state;
            colorTiles(stage, t, lights, rings);
            for (let n = 0; n < screen.length; n += 1) screen[n] = table[map[n]];
            for (const shadow of shadows) drawShadow(stage, ...shadow);
            if (legs.length) state.depth.fill(FAR);
            for (const [dots, leg] of legs) drawLeg(state, dots, leg, t, leg.rows ? dots.crown : null);
            fine.putImageData(state.image, 0, 0);
            for (const act of acts) stand(stage, ...act);
            if (t >= CLICK && t < CLICK + 260) {
                fine.globalAlpha = Math.ceil((1 - part(t, CLICK, CLICK + 260)) * 4) / 4.5;
                stand(stage, state.flash, ...acts.at(-1).slice(1));
                fine.globalAlpha = 1;
            }
            if (legs.some(([, leg]) => leg.rows) || (t >= CLICK && t < CLICK + 500)) this.last(stage, t);
        },

        // The last pixel comes after all the others, waits above the head, and falls into its place.
        last({state, fine, ease, dot: draw}, t) {
            const {home, gone, theirs: {crown, size}, colors, hall: {high}, in: leg} = state, begin = leg.arrive - 260;
            if (t < begin) return;
            const [x, y] = [home.left + Math.round((crown.x + size / 2) * home.zoom), home.top + Math.round((crown.y + size / 2) * home.zoom)];
            if (t < CLICK) {
                const above = clamp((home.top - gone.y) * 0.6, 12, high * 0.1);  // Below the feet of the one far away
                const at = (time) => {
                    const come = ease.out(part(time, begin, begin + 340)), fall = ease.in(part(time, CLICK - 150, CLICK));
                    return [x - (1 - come) * high * 0.26, y - above * (1 - fall) * (0.2 + 0.8 * come) + Math.sin(time * 0.012) * 1.5 * (1 - fall)].map(Math.round);
                };
                for (let i = 5; i > 0; i -= 1) draw(...at(t - i * 26).map((c) => c - 1), i > 2 ? colors.gold[1] : colors.white, i > 3 ? 1 : 3, i > 3 ? 1 : 3, fine);
                const [px, py] = at(t);
                draw(px - 3, py - 3, colors.shadow, 7, 7, fine);
                draw(px - 2, py - 2, colors.gold[1], 5, 5, fine);
                draw(px - 2, py - 2, colors.white, 5, 2, fine);
            } else {
                const k = part(t, CLICK, CLICK + 460), far = 4 + ease.out(k) * high * 0.11, large = k < 0.4 ? 3 : k < 0.75 ? 2 : 1;
                for (let i = 0; i < 12 && k < 1; i += 1) draw(x + Math.cos((i / 12) * TURN) * far * (i % 2 ? 1 : 0.65), y + Math.sin((i / 12) * TURN) * far * (i % 2 ? 1 : 0.65), i % 2 ? colors.white : colors.gold[1], large, large, fine);
            }
        },
    });
})();
