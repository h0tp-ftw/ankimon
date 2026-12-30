// Eclipse: one half of the world has day, the other half night, and in each lives one of the two. When the
// moon covers the sun over a gate of old stones, they meet, and the lighter one leaps over the other, past the
// black moon, as the moon passes the sun. Each has brought its own sky along. The own Pokémon says goodbye and
// goes into the gate, where its sun (in light mode, its moon) stays low behind the stones for good.
(() => {
    'use strict';

    // When each part begins, in milliseconds
    const [GO, DARK, PASS, LAND, RING, WAVE, WALK, PAN, HOME, LENGTH] = [900, 2060, 2660, 4020, 4070, 4240, 5160, 5360, 6500, 6720];

    // The world is painted in numbers, not in colors: every cell is one of these things, and what color it
    // has depends on whose sky is above it and on how much of the sun is left. So light can change everywhere
    // at once, as with the changing palettes of old games.
    const THINGS = ['none', 'cloud', 'cloudDark', 'far', 'farLight', 'hill', 'hillLight', 'g0', 'g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7',
        'tuftLight', 'tuftDark', 'path', 'pathDark', 'blade', 'bladeMid', 'bladeTip', 'bloom', 'line', 'dark', 'mid', 'left', 'right', 'top', 'moss', 'runeA', 'runeB'];
    const ID = Object.fromEntries(THINGS.map((name, i) => [name, i]));
    const SHADED = 64;  // The same thing in the shadow of something
    const DAY = {
        sky: ['#2b74cc', '#3682d6', '#4692df', '#5ba3e6', '#76b5ec', '#95c8f0', '#b4d9f1', '#cfe6ec', '#e6eed9', '#f8edc0', '#ffe3a0', '#ffd684'],
        ground: ['#f3d98a', '#e9ce74', '#d9c360', '#c4b650', '#aba745', '#90963d', '#768537', '#5f7332'],
        cloud: '#fffdf2', cloudDark: '#f2dfb8', far: '#9db6cf', farLight: '#c9d5d6', hill: '#b4b27c', hillLight: '#d3c988',
        tuftLight: '#fbe9a0', tuftDark: '#8f8f3c', path: '#f0d9a4', pathDark: '#cfae74', blade: '#47602c', bladeMid: '#6f8a35', bladeTip: '#d9c458', bloom: '#fff6dc',
        line: '#4d3d40', dark: '#8b7468', mid: '#b59d86', light: '#e9d7b4', top: '#fff6da', moss: '#8c9a4c', rune: '#7a6459',
        shade: [0.6, 0.62, 0.78],
    };
    const NIGHT = {
        sky: ['#060a22', '#09102e', '#0d173c', '#12204c', '#192b5d', '#21386e', '#2b4780', '#385891', '#496ca2', '#5e82b3', '#7a9bc4', '#9bb6d5'],
        ground: ['#7f9dc6', '#6786b3', '#516f9f', '#405c8b', '#324b77', '#263b63', '#1c2d50', '#14213f'],
        cloud: '#5f7eae', cloudDark: '#3c5688', far: '#2c4374', farLight: '#5673a3', hill: '#253a66', hillLight: '#4a679a',
        tuftLight: '#97b2d8', tuftDark: '#22365e', path: '#8fabd0', pathDark: '#587aa9', blade: '#0b1430', bladeMid: '#1d3159', bladeTip: '#87a5cf', bloom: '#e8f2ff',
        line: '#0a1130', dark: '#1e2e59', mid: '#33487b', light: '#86a4d1', top: '#e2eeff', moss: '#2c5670', rune: '#1a2850',
        shade: [0.5, 0.53, 0.66],
    };
    const TOTAL = {
        sky: ['#04040f', '#060617', '#0a0920', '#0f0d2c', '#17123a', '#241848', '#3b1f55', '#632a5c', '#9b3d57', '#d55c48', '#f58d43', '#ffc873'],
        ground: ['#a8504a', '#743a4c', '#4d2a48', '#342041', '#241937', '#19132c', '#110d21', '#0a0818'],
        cloud: '#e06a4a', cloudDark: '#4a2350', far: '#3a1e46', farLight: '#7d3752', hill: '#1f1532', hillLight: '#4a2747',
        tuftLight: '#8a4350', tuftDark: '#140f24', path: '#5b3350', pathDark: '#2c1c3a', blade: '#05040d', bladeMid: '#0f0b1e', bladeTip: '#3d2340', bloom: '#8f7aa8',
        line: '#05040d', dark: '#0f0b20', mid: '#191230', light: '#4b2a4c', top: '#e98a5e', moss: '#1a1a33', rune: '#05040d',
        shade: [0.62, 0.62, 0.7],
    };
    // In light mode, a total eclipse is an evening in violet and rose, not the middle of the night.
    const ROSE = {
        ...TOTAL,
        sky: ['#0f1238', '#141845', '#1b1f54', '#252863', '#343372', '#4a3f80', '#6a4c8a', '#935b8c', '#c07085', '#e68c7c', '#fbb07c', '#ffdb97'],
        ground: ['#d08a7c', '#a26a78', '#7a5274', '#5d426e', '#473663', '#362b55', '#282146', '#1c1837'],
        cloud: '#f79c7c', cloudDark: '#6d4c80', far: '#5a4579', farLight: '#a3688a', hill: '#3f3263', hillLight: '#785379',
        tuftLight: '#b77a80', tuftDark: '#2c244c', path: '#8a5f80', pathDark: '#4c3a68', blade: '#120f2a', bladeMid: '#221b41', bladeTip: '#6b4a74', bloom: '#d5bfe0',
        line: '#120f2a', dark: '#241d45', mid: '#33295a', light: '#73527c', top: '#ffb487', moss: '#2f3158',
    };
    const RUNES = [
        ['.#####.', '#.....#', '#.###.#', '#.#.#.#', '#.#...#', '#..####', '#......'],  // Way
        ['#..#..#', '.#.#.#.', '..###..', '###.###', '..###..', '.#.#.#.', '#..#..#'],  // Sun
        ['..###..', '.##....', '##.....', '##.....', '##....#', '.##..##', '..###..'],  // Moon
        ['.......', '..###..', '.#...#.', '#..#..#', '.#...#.', '..###..', '.......'],  // Eye
        ['#...#..', '.#.#.#.', '..#...#', '.......', '#...#..', '.#.#.#.', '..#...#'],  // Wind
    ];
    const TUFTS = [['#.#', '.#.'], ['#..#.', '.#.#.', '.###.'], ['..#...#', '#.#..#.', '.#.#.#.', '.####..'], ['...#.....', '#..#...#.', '.#..#.#..', '.##.#.#..', '..####...']];
    const PERCH = ['.#...', '###..', '.####', '..##.', '..#..'];
    const WINGS = [['#.....#', '.##.##.', '...#...'], ['.......', '###.###', '...#...'], ['...#...', '.##.##.', '#.....#']];
    const FAR_WINGS = [['#...#', '.#.#.'], ['.....', '##.##'], ['.#.#.', '#...#']];
    const numbers = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    const pack = (r, g, b) => (255 << 24) | (b << 16) | (g << 8) | r;
    const melt = (one, two, k) => pack(...[0, 8, 16].map((bits) => Math.round(((one >> bits) & 255) * (1 - k) + ((two >> bits) & 255) * k)));
    let BAYER = [];

    // ---------------- Things that are painted once ----------------
    // A map of things with a width and a height
    const sheet = (w, h) => ({w: Math.round(w), h: Math.round(h), data: new Uint8Array(Math.round(w) * Math.round(h))});
    const put = (map, x, y, id) => { if (x >= 0 && y >= 0 && x < map.w && y < map.h) map.data[Math.round(y) * map.w + Math.round(x)] = id; };
    const at = (map, x, y) => (x >= 0 && y >= 0 && x < map.w && y < map.h ? map.data[y * map.w + x] : 0);

    // One stone: a face to the left, one to the right, light on the top, chips, and grass at the foot
    function hew(map, left, top, w, h, random, {square = false} = {}) {
        const thick = Math.min(w, h), [salt, lean] = [random() * 9, (random() - 0.5) * thick * (square ? 0.12 : 0.2)];
        const inside = new Uint8Array(map.data.length);
        for (let y = 0; y < h; y += 1) {
            const down = y / h, half = (w / 2) * (square ? 0.95 : 0.66 + 0.34 * down ** 0.7);
            const middle = left + w / 2 + lean * (1 - down) + Math.sin(y * 0.21 + salt) * thick * 0.035;
            for (let x = Math.round(middle - half); x < Math.round(middle + half); x += 1) {
                const across = (x - middle + half) / (2 * half);
                // The top isn't flat: it falls to one side, and its corners are worn.
                const worn = square ? (Math.abs(across - 0.5) > 0.44 ? 1 : 0) : Math.abs(across - 0.45) ** 2.4 * h * 0.55 + (across > 0.45 ? across - 0.45 : 0) * h * 0.12;
                if (y < worn || x < 0 || x >= map.w || top + y >= map.h) continue;
                const n = BAYER[((y & 3) << 2) | (x & 3)];
                const id = y < worn + 2 ? ID.top : across + (n - 0.5) * 0.16 < 0.3 ? ID.left : across + (n - 0.5) * 0.16 > 0.72 ? ID.right : ID.mid;
                map.data[(top + y) * map.w + x] = id;
                inside[(top + y) * map.w + x] = 1;
            }
        }
        for (let i = 0; i < (w * h) / 42; i += 1) {  // Chips and cracks, with light on their lower edge
            const [x, y, long] = [left + Math.floor(random() * w), top + 4 + Math.floor(random() * (h - 6)), 1 + Math.floor(random() * 3)];
            for (let j = 0; j < long; j += 1) {
                if (inside[y * map.w + x + j]) put(map, x + j, y, ID.dark);
                if (inside[(y + 1) * map.w + x + j] && i % 2) put(map, x + j, y + 1, ID.left);
            }
        }
        for (let y = Math.floor(h * 0.62); y < h; y += 1) for (let x = left; x < left + w; x += 1) {
            if (inside[(top + y) * map.w + x] && (y / h - 0.62) * 1.5 * (0.5 + 0.5 * Math.sin(x * 0.7 + salt)) > BAYER[((y & 3) << 2) | (x & 3)]) put(map, x, top + y, ID.moss);
        }
        for (let y = top; y < Math.min(map.h, top + h); y += 1) for (let x = Math.max(0, left - 2); x < Math.min(map.w, left + w + 2); x += 1) {  // The outline
            if (inside[y * map.w + x] && (!inside[y * map.w + x - 1] || !inside[y * map.w + x + 1] || !inside[(y - 1) * map.w + x])) map.data[y * map.w + x] = ID.line;
        }
    }
    function carve(map, x, y, size, rows, id) {
        rows.forEach((row, dy) => [...row].forEach((mark, dx) => {
            if (mark === '#') for (let i = 0; i < size * size; i += 1) put(map, x + dx * size + (i % size), y + dy * size + Math.floor(i / size), id);
        }));
    }
    function sprout(map, random, high) {  // Grass in front of the foot
        for (let x = 0; x < map.w; x += 1) {
            if (![-2, 0, 2].some((dx) => at(map, x + dx, map.h - 3))) continue;
            const long = Math.round(random() * high);
            for (let y = 0; y < long; y += 1) put(map, x, map.h - 1 - y, y === long - 1 ? ID.tuftLight : ID.tuftDark);
        }
    }
    function menhir(w, h, random, rune, id) {
        const map = sheet(w + 6, h);
        hew(map, 3, 0, Math.round(w), Math.round(h), random);
        const size = Math.max(1, Math.floor(w / 11));
        if (rune) carve(map, Math.round(3 + w / 2 - size * 3.5), Math.round(h * 0.26), size, rune, id);
        sprout(map, random, Math.max(2, h * 0.09));
        return map;
    }
    // Two stones and one across them. The eclipse is drawn on it: somebody knew.
    function gateway(w, h, random) {
        const map = sheet(w, h), leg = Math.round(w * 0.21), beam = Math.round(h * 0.23);
        hew(map, Math.round(w * 0.07), beam - 1, leg, h - beam + 1, random, {square: true});
        hew(map, Math.round(w * 0.93) - leg, beam - 1, leg, h - beam + 1, random, {square: true});
        for (let y = beam; y < beam + 3; y += 1) for (let x = 0; x < w; x += 1) if (at(map, x, y) && at(map, x, y) !== ID.line) put(map, x, y, ID.dark);
        const across = sheet(w, beam);
        hew(across, 0, 0, w, beam, random, {square: true});
        for (let x = 1; x < w - 1; x += 1) if (at(across, x, beam - 1)) { put(across, x, beam - 1, ID.line); if (at(across, x, beam - 2) !== ID.line) put(across, x, beam - 2, ID.dark); }
        for (let i = 0; i < across.data.length; i += 1) if (across.data[i]) map.data[i] = across.data[i];
        const far = Math.max(2.4, beam * 0.27), [x0, y0] = [(w - 1) / 2, beam / 2];
        for (let y = 0; y < beam; y += 1) for (let x = 0; x < w; x += 1) {
            const away = Math.hypot(x - x0, y - y0);
            if (Math.abs(away - far) < 0.75) put(map, x, y, x < x0 ? ID.runeA : ID.runeB);
        }
        for (const side of [-1, 1]) for (let i = 0; i < 3; i += 1) put(map, x0 + side * (far + 3 + i * 3), y0, side < 0 ? ID.runeA : ID.runeB);
        sprout(map, random, Math.max(2, h * 0.07));
        return map;
    }

    function load(stage) {
        const {W, H, home, light, random, state, mine, theirs, rgb, lerp} = stage;
        for (let y = 0; y < 4; y += 1) for (let x = 0; x < 4; x += 1) BAYER[y * 4 + x] = stage.dither(x, y);
        // In a very large window the stones don't grow any more, or a small Pokémon would get lost below them.
        const horizon = Math.round(H * 0.605), size = Math.min(H, W * 1.6, 226);
        const share = state.share = (y) => 0.6 + 0.4 * (y - horizon) / (home.y - horizon);  // What is near moves more.
        // Without sprites, the engine shows a ball of 44 px at the end, so both have that size all the time.
        const whole = state.whole = (mon) => (mon.isBall ? 44 / stage.cell / mon.w : 1);
        // In the end the gate stands beside the new Pokémon, so that nothing hides who is in it. That gives the way of the camera.
        const gate = {w: Math.round(size * 0.34), h: Math.round(size * 0.28), y: Math.round(horizon + H * 0.045)}, open = gate.w * 0.44;
        const door = Math.round(Math.min(W - open / 2 - 4, Math.max(W * 0.7, W / 2 + (theirs.w * whole(theirs)) / 2 + open / 2 + 3)));
        const pan = Math.round((door - W / 2) / share(gate.y)), more = Math.ceil(pan * 1.7) + 4;
        // As small as it is over there, it fits between the stones with light around it.
        const tiny = Math.min((open - 4) / mine.w, Math.max(0.3, Math.min(0.6, (gate.h * 0.42) / mine.h)));
        Object.assign(state, {horizon, size, pan, more, door, cx: Math.round(W / 2), cy: Math.round(H * 0.235), R: Math.round(Math.min(size * 0.118, W * 0.15)), sizes: new Map()});
        state.far = {scale: mine.isBall ? whole(mine) / 2 : Math.max(0.1, Math.floor(tiny * 20) / 20), y: Math.round(horizon + H * 0.032)};

        // ---- The colors ----
        const ready = (palette) => {
            const land = Object.fromEntries(Object.entries(palette).filter(([, color]) => typeof color === 'string').map(([name, color]) => [name, numbers(color)]));
            palette.ground.forEach((color, i) => { land[`g${i}`] = numbers(color); });
            return {sky: palette.sky.map(numbers), land, shade: palette.shade};
        };
        // A type color that also shines when it is a dark one
        const shining = (color) => { const [r, g, b] = rgb(color), k = Math.max(0, 215 - Math.max(r, g, b)) / 215; return [r, g, b].map((part) => Math.round(part + (255 - part) * k * 0.6)); };
        Object.assign(state, {day: ready(DAY), night: ready(NIGHT), total: ready(light ? ROSE : TOTAL), colorA: shining(mine.color), colorB: shining(theirs.color)});
        [state.own, state.other] = light ? [state.night, state.day] : [state.day, state.night];
        state.glowing = (light ? ['#c3d3f0', '#b1b8e6', '#9793d6', '#7871bd', '#575aa3', '#38467f'] : ['#46588f', '#6d5f90', '#a16c84', '#d68870', '#f6b272', '#ffdf9f']).map((color) => pack(...numbers(color)));
        const css = (color) => `rgb(${color.join()})`;
        Object.assign(state, {cssA: css(state.colorA), cssB: css(state.colorB)});

        // ---- What stands in the light throws a shadow with its own shape ----
        const shape = ({art, w, h}) => {
            const pen = stage.context(stage.canvas(art.width, art.height)), map = sheet(art.width, art.height);
            pen.drawImage(art, 0, 0);
            const {data} = pen.getImageData(0, 0, map.w, map.h);
            for (let i = 0; i < map.data.length; i += 1) map.data[i] = data[i * 4 + 3] > 60 ? 1 : 0;
            return {map, w, h, weight: map.data.reduce((sum, one) => sum + one, 0) * (w / map.w) ** 2};  // How much there is of it
        };
        Object.assign(state, {shapeA: shape(mine), shapeB: shape(theirs), shadows: new Uint8Array(W * H)});

        // ---- What is far away ----
        const wide = W + more, sky = state.sky = sheet(wide, horizon), hills = state.hills = sheet(wide, horizon);
        for (let i = 0; i < 11; i += 1) {  // Long, flat clouds, that glow from below in the dark
            const [long, y, x] = [W * (0.1 + random() * 0.13), Math.round(lerp(Math.min(state.cy + state.R + 7, horizon * 0.8), horizon * 0.92, i / 11)), Math.floor((((i * 0.618) % 1) * 1.1 - 0.05) * wide)];
            for (let j = 0; j < 4; j += 1) {
                const [middle, half, up] = [x + (random() - 0.5) * long, long * (0.25 + random() * 0.3), 1 + Math.round(random() * H * 0.009)];
                for (let dy = -up; dy <= 1; dy += 1) for (let dx = -Math.round(half * (1 - Math.abs(dy) / (up + 1.5))); dx <= half * (1 - Math.abs(dy) / (up + 1.5)); dx += 1) {
                    put(sky, (Math.round(middle + dx) + wide * 2) % wide, y + dy, dy > -1 ? ID.cloudDark : ID.cloud);  // They drift around in a circle.
                }
            }
        }
        const ridge = (id, lit, high, length, salt, edge) => {
            // The mountains leave a valley behind the gate, for the light that will stand there.
            const valley = (x) => 1 - 0.75 * Math.exp(-(((x - more - (W / 2 + door - pan * 0.32) / 2) / (size * 0.24)) ** 2));
            const top = (x) => Math.round(high * valley(x) * (0.62 + 0.3 * Math.sin(x / length + salt) + 0.16 * Math.sin(x / (length * 0.37) + salt * 2.3) + 0.05 * Math.sin(x / 2.7)));
            for (let x = 0; x < wide; x += 1) {
                const up = Math.max(1, top(x)), slope = top(x + 2) - top(x - 2);
                for (let y = 0; y < up; y += 1) hills.data[(horizon - 1 - y) * wide + x] = up - y <= edge || (slope > 0 && (up - y) / up < 0.6 && BAYER[((y & 3) << 2) | (x & 3)] > 0.45) ? lit : id;
            }
        };
        ridge(ID.far, ID.farLight, H * 0.075, W * 0.075 + 8, 1.3, 1);
        ridge(ID.hill, ID.hillLight, H * 0.032, W * 0.05 + 6, 4.2, 1);
        for (let i = 0; i < W / 9; i += 1) {  // Trees on the plain, very small
            const [x, high] = [Math.floor(random() * wide), 2 + Math.floor(random() * 3)];
            if (Math.abs(x - more - (W / 2 + door - pan * 0.32) / 2) < size * 0.2) continue;
            for (let y = 0; y < high; y += 1) for (let dx = y ? -1 : 0; dx <= (y ? 1 : 0); dx += 1) put(hills, x + dx, horizon - 1 - y, ID.hill);
        }

        // ---- The plain, with a path from one end of the world to the other ----
        const ground = state.ground = sheet(wide, H - horizon), deep = ground.h;
        for (let y = 0; y < deep; y += 1) for (let x = 0; x < wide; x += 1) {
            const n = BAYER[((y & 3) << 2) | (x & 3)];
            let id = ID.g0 + Math.min(7, Math.floor((y / deep) ** 0.8 * 7.4 + Math.sin(x / 31 + y / 7) * 0.35 + n));
            const bend = home.y - 2 - horizon + Math.sin(x / (W * 0.13)) * H * 0.008, off = Math.abs(y - bend) / (H * 0.03);
            if (off + (n - 0.5) * 0.5 < 1) id = off + (n - 0.5) * 0.7 > 0.72 ? ID.pathDark : ID.path;
            ground.data[y * wide + x] = id;
        }
        for (let i = 0; i < (wide * deep) / 100; i += 1) {  // Tufts: dots far away, blades near
            const y = Math.floor(random() ** 0.75 * deep), x = Math.floor(random() * wide), size = Math.min(3, Math.floor((y / deep) * 3.4 + random() - 0.5));
            if (ground.data[y * wide + x] >= ID.path) { if (i % 3 === 0) { put(ground, x, y, ID.pathDark); put(ground, x + 1, y, ID.pathDark); } continue; }
            if (size < 0 || i % 3 === 0) { put(ground, x, y, i % 2 ? ID.tuftLight : ID.tuftDark); continue; }
            const rows = TUFTS[size];
            rows.forEach((row, dy) => [...row].forEach((mark, dx) => { if (mark === '#') put(ground, x + (i % 2 ? dx : row.length - dx), y + dy - rows.length, dy < rows.length / 2 && i % 4 ? ID.tuftLight : ID.tuftDark); }));
            if (size > 1 && i % 9 === 0) { put(ground, x + 2, y - rows.length - 1, ID.bloom); put(ground, x + 3, y - rows.length - 1, ID.bloom); }
        }

        // ---- The stones: small and far in the middle, large and near at the sides ----
        const place = (map, x, y) => ({map, x: Math.round(x), y: Math.round(y)});
        const stone = (w, h, i) => menhir(size * w, size * h, random, RUNES[i % 5], i % 2 ? ID.runeB : ID.runeA);
        state.stones = [
            place(stone(0.07, 0.15, 2), -W * 0.19, horizon + H * 0.06), place(stone(0.08, 0.17, 4), W * 0.085, horizon + H * 0.05),
            place(gateway(gate.w, gate.h, random), W / 2, gate.y),
            place(stone(0.055, 0.11, 3), Math.max(W * 0.675, W / 2 + size * 0.23), horizon + H * 0.03), place(stone(0.08, 0.18, 1), Math.max(W * 0.905, W / 2 + size * 0.32), horizon + H * 0.05),
            place(stone(0.085, 0.16, 3), W * 1.05, horizon + H * 0.07),
        ];
        // Two very near ones frame it. After the way of the camera, the left one must not cover the new Pokémon.
        const side = Math.max(theirs.w / 2 + size * 0.1, W * 0.31), low = home.y + H * 0.13;
        const beside = walkers(stage, 0).other, edge = beside.x + beside.w / 2 + size * 0.09;
        state.near = [place(stone(0.16, 0.42, 1), W / 2 - side - pan * share(low), low), place(stone(0.17, 0.46, 2), Math.max(W, edge), low + H * 0.02)];

        // ---- The sky ----
        state.stars = Array.from({length: Math.round((W * horizon) / 130)}, (_, i) => {
            const band = i % 3 === 0;  // A third of them in one long band
            const x = random() * W, y = band ? horizon * (0.75 - (x / W) * 0.7) + (random() + random() - 1) * horizon * 0.16 : random() ** 1.3 * horizon * 0.86;
            return {x: Math.floor(x), y: Math.floor(y), size: i % 29 === 0 ? 2 : i % 7 === 0 ? 1 : 0, phase: random() * 7};
        }).filter(({y}) => y >= 0 && y < horizon * 0.9);
        const {R} = state;
        // Around the sun: how far, and in which direction (0 to 719)
        const [reachX, reachY] = [W, horizon], around = state.around = {reachX, reachY, w: reachX * 2 + 1, far: new Float32Array((reachX * 2 + 1) * (reachY * 2 + 1)), angle: new Uint16Array((reachX * 2 + 1) * (reachY * 2 + 1))};
        for (let y = -reachY, i = 0; y <= reachY; y += 1) for (let x = -reachX; x <= reachX; x += 1, i += 1) {
            around.far[i] = Math.hypot(x, y);
            around.angle[i] = Math.floor(((Math.atan2(y, x) / Math.PI + 1) * 360) % 720);
        }
        // The rays of the corona: a few wide ones like petals, and very many thin ones
        const petals = Array.from(Array(13), (_, i) => {
            const middle = (i / 13) * 720 + random() * 30, flat = Math.abs(Math.cos((middle / 360) * Math.PI));
            return {at: middle, wide: 9 + random() * 13, long: 0.9 + random() * 0.9 + flat * 1.9};  // Longer to the sides, where the window has room
        });
        const thin = Array(720).fill(0);
        for (let i = 0; i < 90; i += 1) { const [from, broad, long] = [Math.floor(random() * 720), 1 + Math.floor(random() * 4), random() ** 3 * 2.6 + 0.15]; for (let j = 0; j < broad; j += 1) thin[(from + j) % 720] += long; }
        state.rays = thin.map((extra, a) => R * (a > 360 && a < 720 ? 0.72 : 1) * (0.5 + 0.5 * extra + petals.reduce((sum, {at: middle, wide: w, long}) => {
            const off = Math.abs(((a - middle + 1080) % 720) - 360);
            return sum + long * Math.exp(-off / w);
        }, 0)));
        state.motes = Array.from({length: Math.round(18 + W / 10)}, () => ({x: random(), y: random(), phase: random() * 7, speed: 0.5 + random()}));
        state.birds = Array.from(Array(6), (_, i) => ({dx: (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 9 + random() * 3, dy: Math.ceil(i / 2) * 4 + random() * 3, phase: random() * 3, late: random() * 260}));
        // Grass at the very front: lighter tussocks behind dark ones, and some long stalks with an ear
        state.blades = [];
        for (const [id, apart, high] of [[ID.bladeMid, 9, 0.95], [ID.blade, 13, 0.72]]) for (let x = 0; x < wide; x += apart * (0.6 + random() * 0.9)) {
            const [grown, phase] = [high * (0.6 + random() * 0.45), random() * 0.8];
            for (let i = -3; i <= 3; i += 1) state.blades.push({x: x + i, fan: i * 2.1 + random() * 2 - 1, high: grown * (1 - Math.abs(i) * 0.13 + random() * 0.12), phase, id, ear: false});
            if (random() < 0.3) state.blades.push({x, fan: random() * 4 - 2, high: grown * 1.55, phase, id, ear: true});
        }
        // The wind: it stops when it gets dark, and comes back with the light. This is how far it has blown.
        state.wind = (t) => (t < 1300 ? 1 : t < 2100 ? 1 - (t - 1300) / 800 : t < WAVE ? 0 : 0.7 + 1.3 * Math.max(0, 1 - (t - WAVE) / 1500));
        state.blown = [0];
        for (let i = 1; i <= LENGTH / 20; i += 1) state.blown.push(state.blown[i - 1] + state.wind(i * 20) * 20);
        const buffer = () => {
            const canvas = stage.canvas(W, H), pen = canvas.getContext('2d'), picture = pen.createImageData(W, H);
            return {canvas, pen, picture, cells: new Uint32Array(picture.data.buffer)};
        };
        Object.assign(state, {skyPaint: buffer(), landPaint: buffer(), nearPaint: buffer(), landMap: new Uint8Array(W * H), nearMap: new Uint8Array(W * H)});
        state.discs = new Map();
        // Painted now, so that no picture has to wait for it
        for (let t = 0; t < LENGTH; t += 40) for (const one of Object.values(walkers(stage, t)).slice(0, 2)) if (t > 1500) for (const from of t < WALK ? [-1, 0, 1, ...(one.air > 0 ? ['all'] : [])] : ['back']) lit(stage, sized(stage, one.mon, one.scale), from, one.mon === mine ? state.colorA : state.colorB);
        // Each part of the show once, unseen: the browser is slow with what it draws for the first time.
        for (const t of [400, DARK + 300, WAVE + 300, PAN + 300, PAN + 700]) scene(stage, t);
        for (const {target, g} of stage.layers) g.clearRect(0, 0, target.width, target.height);
    }

    // ---------------- Where everything is at a time ----------------
    const step = (k, from, to) => Math.min(1, Math.max(0, (k - from) / (to - from)));
    const glide = (k) => k * k * (3 - 2 * k);

    // Sun and moon. In dark mode the sun is that of the own Pokémon, in light mode the moon.
    function heavens(stage, t) {
        const {W, H, ease, lerp, light, state} = stage, {cx, cy, R, horizon, door} = state;
        const near = ease.inOut(step(t, 150, DARK)), apart = glide(step(t, RING + 20, WALK + 160)), low = glide(step(t, WALK + 160, HOME));
        const wide = Math.min(W / 2 - R - 2, W * (W < 200 ? 0.33 : 0.29));
        const come = (side) => ({x: cx + side * wide * (1 - near), y: cy + H * 0.075 * (1 - near) ** 1.5});
        // After the dark each is on the other side. Then that of the own one sinks behind the gate.
        const own = t < RING ? come(-1) : {x: lerp(cx + wide * apart, door, low), y: lerp(cy + H * 0.03 * apart, horizon - R * 0.42, low)};
        const other = t < RING ? come(1) : {x: lerp(cx - wide * apart, Math.max(R + 4, W * 0.235), low), y: cy + H * 0.02 * apart};
        const [sun, moon] = light ? [other, own] : [own, other];
        if (t >= DARK && t < RING + 60) sun.x += lerp(-1, 1, step(t, DARK, RING)) * (light ? -1 : 1) * 1.2;
        for (const body of [sun, moon]) { body.x = Math.round(body.x); body.y = Math.round(body.y); }
        // Most of the light goes in the last moments, as with a real one.
        const dusk = t < DARK ? 0.42 * step(t, 700, DARK - 250) + 0.58 * ease.in(step(t, DARK - 550, DARK)) : 1;
        // The light comes back like a curtain that opens. This is how far it has come from the sun.
        const front = t < WAVE ? -1 : ease.in(step(t, WAVE - 80, WAVE + 640)) * (W * 0.5 + H * 0.3 + 66);
        const reach = (x, y) => Math.hypot(x - cx, (Math.min(y, horizon) - cy) * 0.45) + Math.max(0, y - horizon) * 0.4;
        return {own, other, sun, moon, dusk, front, reach, waving: t >= DARK && t < WAVE + 640};
    }

    function walkers(stage, t) {
        const {W, H, home, mine, theirs, ease, lerp, state} = stage, {cx, cy, pan, whole, far, share} = state;
        const camera = glide(step(t, PAN, HOME)) * pan;
        const most = W * (W < 200 ? 0.35 : 0.4);  // In a narrow window, both have to fit next to each other.
        const [small, little] = [Math.min(whole(mine), most / mine.w), Math.min(whole(theirs), most / theirs.w)];
        const gap = Math.max(3, W * 0.018), [a, b] = [mine.w * small / 2 + gap, theirs.w * little / 2 + gap];
        const [startA, startB] = [Math.min(W * 0.21, cx - a - W * 0.06), Math.max(W * 0.79, cx + b + W * 0.06)];
        const [endA, endB] = [Math.min(W - a + gap - 3, Math.max(W * 0.72, cx + a * 1.1)), Math.min(cx - b * 1.1, Math.max(b - gap + 3, W / 2 - pan))];
        const hop = (from, long, high, now = t) => { const k = step(now, from, from + long); return k > 0 && k < 1 ? Math.sin(k * Math.PI) * high : 0; };
        // On foot in small hops. Bodies are low and wide when they land.
        const feet = (from, to, high = 3.6) => { const k = step(t, from, to); return k > 0 && k < 1 ? Math.abs(Math.sin(k * Math.max(1, Math.round((to - from) / 235)) * Math.PI)) * high : 0; };
        const pace = (k) => ease.inOut(k) * 0.6 + k * 0.4;

        // They come and stand face to face. Then the lighter one leaps over the other one, who walks on below it. Where
        // the leap is highest, time nearly stands still: moon, leaper and walker are in one line.
        const come = pace(step(t, GO, DARK - 40)), u = step(t, PASS, LAND), pass = u + 0.78 * Math.sin(u * 2 * Math.PI) / (2 * Math.PI), high = 4 * pass * (1 - pass);
        const own = {mon: mine, shape: state.shapeA, scale: small, flip: true, y: home.y, x: t < PASS ? lerp(startA, cx - a, come) : pass < 0.5 ? lerp(cx - a, cx, pass * 2) : lerp(cx, endA, pass * 2 - 1)};
        const other = {mon: theirs, shape: state.shapeB, scale: little, flip: false, y: home.y, x: t < PASS ? lerp(startB, cx + b, come) : pass < 0.5 ? lerp(cx + b, cx, pass * 2) : lerp(cx, endB, pass * 2 - 1)};
        own.lift = feet(GO, DARK - 40) + hop(200, 250, 4) + hop(500, 230, 6) + hop(720, 180, 3) + hop(2200, 240, 4) + hop(4640, 240, 7) + hop(4880, 200, 5);
        other.lift = feet(GO + 60, DARK - 40) + hop(340, 260, 4) + hop(2400, 240, 4) + hop(HOME - 40, 240, 5);
        const isOwnLeap = state.shapeA.weight * small ** 2 <= state.shapeB.weight * little ** 2, [leaper, walker] = isOwnLeap ? [own, other] : [other, own];
        const tall = leaper.mon.h * leaper.scale, top = Math.max(home.y - cy - tall / 2, walker.mon.h * walker.scale * 0.95);  // Its middle is that of the moon.
        leaper.lift += top * high;
        walker.lift += u > 0 && u < 1 ? Math.abs(Math.sin(pass * 6 * Math.PI)) * 3 : 0;
        walker.y -= Math.round(high * H * 0.012);
        leaper.air = u > 0 && u < 1 ? high : 0;
        Object.assign(leaper, {leaps: true, ground: home.y, from: leaper === own ? cx - a : cx + b, to: leaper === own ? endA : endB});
        leaper.squash = 0.16 * glide(step(t, PASS - 170, PASS - 40)) * (1 - step(t, PASS - 20, PASS + 50)) + 0.2 * step(t, LAND - 20, LAND + 30) * (1 - ease.out(step(t, LAND + 50, LAND + 230)));
        if ((t > 460 && t < 890) || (t > 4580 && t < WALK)) own.flip = false;  // It looks back.
        if (t >= WALK) {
            // First it goes home, and then the picture follows.
            const k = step(t, WALK, HOME - 330), way = 1 - (1 - k) ** 1.5;
            Object.assign(own, {x: lerp(endA, W / 2, Math.min(1, way * 1.12)), y: Math.round(lerp(home.y, far.y, way)), scale: lerp(small, far.scale, way), flip: k < 1});
            own.lift = feet(WALK, HOME - 330) * own.scale + hop(HOME - 170, 220, 4);
            if (t > LENGTH) own.lift += hop(2300, 240, 5, (t - LENGTH) % 6000) + hop(2560, 210, 3, (t - LENGTH) % 6000);  // Now and then it greets.
            Object.assign(other, {x: lerp(endB, W / 2 - pan, camera / pan), scale: lerp(little, whole(theirs), camera / pan)});
        }
        // They stand on the ground, which moves by whole cells.
        for (const one of [own, other]) Object.assign(one, {x: Math.round(one.x * 2) / 2 + Math.round(camera * share(one.y)), w: one.mon.w * one.scale, h: one.mon.h * one.scale});
        return {own, other, camera};
    }

    // ---------------- Light ----------------
    // The colors of everything below one sky, `k` of the way to the dark. `from`: where the light comes from, -1 is left.
    function tint(state, one, two, k, from, glow) {
        const blend = (a, b, share) => [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share, a[2] + (b[2] - a[2]) * share];
        const land = new Uint32Array(SHADED * 2), sky = new Uint32Array(13);
        one.sky.forEach((color, i) => { sky[i] = pack(...blend(color, two.sky[i], k).map(Math.round)); });
        sky[12] = sky[11];
        const shade = blend(one.shade, two.shade, k);
        const of = (name) => blend(one.land[name], two.land[name] || one.land[name], k);
        for (let i = 1; i < THINGS.length; i += 1) {
            const name = THINGS[i];
            let color;
            if (name === 'left' || name === 'right') color = blend(of('dark'), of('light'), (name === 'left' ? 1 - from : 1 + from) / 2);
            else if (name === 'runeA' || name === 'runeB') color = blend(one.land.rune, name === 'runeA' ? glow.a : glow.b, glow.k);
            else color = of(name);
            land[i] = pack(...color.map(Math.round));
            land[i + SHADED] = i >= ID.g0 && i <= ID.bloom ? pack(...color.map((part, j) => Math.round(part * shade[j]))) : land[i];
        }
        return {sky, land};
    }

    // The shadow of a shape on the plain. Light in the sky and its foot on the horizon give the way and the length,
    // so all shadows turn together when it moves. `bit`: 1 for that of the left light, 2 for that of the right one.
    // `most`: only that much of its height throws one, and `thin`: how much of it is left out in dots. While the sun sinks
    // behind the gate, the shadows of the stones would sweep over everything like large hands.
    function cast(state, W, H, {map, w, h}, x, y, light, power, bit, lift = 0, flip = false, most = h, thin = 0) {
        const {horizon, shadows} = state, base = y - horizon;
        for (let row = Math.max(y, 0); row < H; row += 1) {
            const s = (row - horizon) / base, up = power * (1 - 1 / s) - lift;
            if (up < 0) continue;
            if (up >= most) break;
            const middle = light + (x - light) * s, half = (w / 2) * s, line = Math.min(map.h - 1, Math.floor((1 - up / h) * map.h)) * map.w;
            for (let cell = Math.max(0, Math.floor(middle - half)); cell < Math.min(W, middle + half); cell += 1) {
                let u = Math.floor(((cell - middle + half) / (2 * half)) * map.w);
                if (flip) u = map.w - 1 - u;
                if (u >= 0 && u < map.w && map.data[line + u] && BAYER[((row & 3) << 2) | (cell & 3)] >= thin) shadows[row * W + cell] |= bit;
            }
        }
    }

    // A Pokémon in the size that it has there. Its pixels are mixed and not left out, so that it doesn't flicker on its way.
    function sized(stage, mon, scale) {
        const k = Math.round(scale * 20) / 20, key = `${mon === stage.mine}${k}`, {sizes} = stage.state;
        if (sizes.has(key)) return sizes.get(key);
        const [w, h] = [mon.art.width, mon.art.height].map((long) => Math.max(1, Math.round((long * mon.unit * k) / 2)));
        const made = {art: mon.art, unit: 2, key, dot: mon.isBall ? Math.max(1, Math.round(k * 4)) : 1};  // `dot`: the size of its pixels
        if (w !== mon.art.width) {
            made.art = stage.canvas(w, h);
            const pen = made.art.getContext('2d');
            Object.assign(pen, {imageSmoothingEnabled: w < mon.art.width, imageSmoothingQuality: 'high'});
            pen.drawImage(mon.art, 0, 0, w, h);
            const picture = pen.getImageData(0, 0, w, h);
            for (let i = 3; i < picture.data.length; i += 4) picture.data[i] = picture.data[i] > 110 ? 255 : 0;  // No soft edges
            pen.putImageData(picture, 0, 0);
        }
        sizes.set(key, made);
        return made;
    }

    // The same one in the light of the corona, which comes from above and one side (-1 is left), or from everywhere
    // around the moon that it leaps past ('all'), or with the light behind it ('back'). It keeps its own colors, and its edge to the light shines.
    function lit(stage, {art, key, dot}, from, color) {
        const name = `${key}/${from}`, {sizes} = stage.state;
        if (sizes.has(name)) return sizes.get(name);
        const back = from === 'back', {width: w, height: h} = art, made = stage.canvas(w, h), pen = made.getContext('2d');
        pen.drawImage(art, 0, 0);
        const picture = pen.getImageData(0, 0, w, h), {data} = picture, was = data.slice();
        const empty = (x, y) => x < 0 || y < 0 || x >= w || y >= h || was[(y * w + x) * 4 + 3] < 60;
        const ways = back ? [[-1, 0], [1, 0], [0, -1]] : from === 'all' ? [[-1, 0], [1, 0], [0, -1], [0, 1]] : from ? [[from, 0], [0, -1], [from, -1]] : [[0, -1], [-1, -1], [1, -1]];
        const around = dot > 1 ? [[-1, 0], [1, 0], [0, -1], [0, 1]] : null, whole = (at) => (Math.floor(at / dot) + 0.5) * dot;  // A ball is round: its light ends in the middle of its edge.
        const [body, warm, edge, soft] = !back ? [[0.95, 0.88, 0.89], [14, 5, 2], [255, 243, 216], 0.5] : stage.light ? [[0.8, 0.83, 0.95], [0, 0, 8], [232, 243, 255], 0] : [[0.8, 0.66, 0.66], [14, 2, 2], [255, 231, 168], 0];
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            if (empty(x, y)) continue;
            const i = (y * w + x) * 4, outside = around ? around.some(([dx, dy]) => empty(x + dx * dot, y + dy * dot)) && (from === 'all' || from * (whole(x) - w / 2) - (whole(y) - h / 2) > 0) : ways.some(([dx, dy]) => empty(x + dx, y + dy)), inside = soft && !around && ways.some(([dx, dy]) => empty(x + dx * 2, y + dy * 2));
            for (let part = 0; part < 3; part += 1) {
                const own = was[i + part] * body[part] + warm[part] * (1.6 - y / h);
                data[i + part] = outside ? edge[part] + (back ? (own - edge[part]) * 0.4 : 0) : inside ? own + (color[part] - own) * soft : own;
            }
        }
        pen.putImageData(picture, 0, 0);
        sizes.set(name, {art: made, unit: 2});
        return sizes.get(name);
    }

    // ---------------- One picture of the world ----------------
    function scene(stage, t) {
        const {W, H, g, front, state, ease, lerp, home, light} = stage, {horizon, cx, cy, R, size, around, landMap, nearMap, shadows, total, share} = state;
        const sky = heavens(stage, t), walk = walkers(stage, t), {moon, dusk, waving, reach, front: waveAt} = sky, {camera} = walk;
        const before = t < WAVE, [left, right] = before ? [state.own, state.other] : [state.other, state.own];
        const [leftBody, rightBody] = before ? [sky.own, sky.other] : [sky.other, sky.own];
        const blown = t <= LENGTH ? state.blown[Math.floor(t / 20)] : state.blown[state.blown.length - 1] + (t - LENGTH) * 0.7, wind = t <= LENGTH ? state.wind(t) : 0.7;

        // Signs on the stones shine in the dark, and like the corona, they change their colors with those who pass.
        const swap = ease.inOut(step(t, PASS + 100, LAND)), shine = ease.out(step(t, DARK - 150, DARK + 450)) * (1 - 0.35 * ease.inOut(step(t, WAVE + 200, HOME))) * (t > LENGTH ? 1 - 0.2 * Math.sin((t - LENGTH) / 1100) : 1);
        const glow = {k: shine, a: state.colorA.map((part, i) => lerp(part, state.colorB[i], swap)), b: state.colorB.map((part, i) => lerp(part, state.colorA[i], swap))};
        const from = (body) => Math.max(-1, Math.min(1, (body.x - cx) / (W * 0.27)));
        const k = before ? dusk : 0;
        const [L, Q, T] = [tint(state, left, total, k, from(leftBody), glow), tint(state, right, total, k, from(rightBody), glow), tint(state, total, total, 0, 0, glow)];

        // The border between the two skies: a soft line of dots, that trembles more the nearer sun and moon come
        const restless = before ? 1.5 + W * 0.045 * ease.in(step(t, 450, DARK - 200)) : 2 + W * 0.014;
        const soft = before ? lerp(9, 30, ease.in(step(t, 600, DARK))) : 14;
        const border = (y) => cx + restless * (0.62 * Math.sin(y / H * 5.2 + t / 480) + 0.38 * Math.sin(y / H * 12 - t / 330));
        // In the end the sky of the own one draws back to the horizon behind the gate, and stays there.
        const close = glide(step(t, PAN - 60, HOME + 60)), shrink = (large, little) => large * (little / large) ** close;
        const over = Math.max(0, t - LENGTH), breath = Math.sin(over * Math.PI / 2000);  // At the end, its light breathes once in 4 seconds.
        const spread = 28, {glowing} = state;
        const gx = W / 2 + Math.round(camera * share(state.stones[2].y)), rx = shrink(W * 1.5, Math.min(size * 0.42, W * 0.36)) * (1 + breath * 0.045), up = shrink(H * 1.7, Math.min(horizon * 0.56, size * 0.36)) * (1 + breath * 0.06), down = shrink(H * 1.5, (home.y - horizon) * 0.95) * (1 + breath * 0.05);
        const hold = (x, y) => 1 - Math.hypot((x - gx) / rx, (y - horizon) / (y < horizon ? up : down));
        const isRight = (x, y, n, edge = border(y)) => (x - edge) / soft + 0.5 > n && (!close || hold(x, y) > 0.12 + 0.46 * n);
        // On the ground, there is a color between the two, or gold beside blue would be too restless.
        const middle = close ? tint(state, right, left, 0.5, 0, glow) : null;
        // The stones get the colors of the other side, with the light that sinks behind them around their edges.
        if (close) for (const {land} of [Q, middle]) for (let i = ID.line; i < THINGS.length; i += 1) land[i] = land[i + SHADED] = melt(land[i], L.land[i], close);
        if (close && !light) for (const {land} of [Q, middle]) land[ID.line] = land[ID.line + SHADED] = melt(land[ID.line], glowing[4], close * 0.85);
        const sideOf = (x, y, n, edge, isStone) => {
            if ((x - edge) / soft + 0.5 <= n) return L;
            if (!close) return Q;
            const own = (hold(x, y) - 0.08) / 0.24, much = isStone ? 0.5 : n;  // Dots would tear the outline of a stone.
            return own > 1 + much ? Q : own > much ? middle : L;
        };

        // At the end, every 6 seconds, a breath of wind runs over the grass from left to right. This is where it is.
        const gust = (y) => ((over % 6000) / 3600 - 0.2) * W * 1.3 - (y - horizon) * 0.5;

        // ---- Sky ----
        const paint = state.skyPaint.cells, bands = 11;
        const halo = (body, isSun) => ({x: body.x, y: body.y, far: R * (isSun ? 4.4 : 3.6), power: (isSun ? 7.5 : 4.6) * (1 - k) * (t > LENGTH ? 1 + 0.04 * Math.sin((t - LENGTH) / 900) : 1)});
        const [haloL, haloQ] = [halo(leftBody, left === state.day), halo(rightBody, right === state.day)];
        const {reachX, reachY, w: aroundW, far: FAR, angle: ANGLE} = around;
        for (let y = 0; y < horizon; y += 1) {
            const base = (y / horizon) ** 1.25 * bands, edge = border(y), row = y * W, tall = ((y - cy) * 0.45) ** 2, high = ((y - horizon) / up) ** 2;
            const [upL, upQ] = [(y - haloL.y) ** 2, (y - haloQ.y) ** 2];
            for (let x = 0; x < W; x += 1) {
                const n = BAYER[((y & 3) << 2) | (x & 3)], inside = waving ? waveAt - n * spread - Math.sqrt((x - cx) ** 2 + tall) : 99;
                let v = base, colors = T.sky;
                if (inside > 0) {
                    let own = (x - edge) / soft + 0.5 > n;
                    if (own && close) {  // From the dark over evening red to the light, or the other way round
                        const e = 1 - Math.sqrt(((x - gx) / rx) ** 2 + high);
                        if (e < 0.39 + n * 0.08) {
                            const tone = (e * 14.3 + n) | 0;
                            if (e > 0 && tone > 0) { paint[row + x] = glowing[tone > 5 ? 5 : tone - 1]; continue; }
                            own = false;
                        } else if (light) v *= 1 - 0.55 * close; else v += Math.max(0, 1 - (e - 0.42) / 0.34) * 7 * step(close, 0, 0.3);  // No blue beside the red
                    }
                    const body = own ? haloQ : haloL, dd = (x - body.x) ** 2 + (own ? upQ : upL);
                    colors = own ? Q.sky : L.sky;
                    if (dd < body.far * body.far) { const near = 1 - Math.sqrt(dd) / body.far; v += near * near * body.power; }
                    if (inside < 22) v += (1 - inside / 22) * 3;  // The first light is the brightest.
                }
                paint[row + x] = colors[v + n >= bands ? 11 : (v + n) | 0];
            }
        }

        // ---- Corona ----
        const crown = ease.back(Math.max(0.0001, step(t, DARK - 40, DARK + 480))) * (1 - ease.in(step(t, RING + 60, WAVE + 420)));
        if (t > DARK - 40 && crown > 0.02) {
            const pulse = 1 + 0.16 * Math.exp(-(((t - (PASS + LAND) / 2) / 330) ** 2)), long = state.rays.map((ray, a) => 1 / Math.max(1, ray * crown * pulse * (1 + 0.07 * Math.sin(t / 260 + a * 1.7))));
            const ramp = (color) => [0, ...[[[88, 34, 104], 0.6], [[88, 34, 104], 0.2], [[255, 255, 255], 0.3], [[255, 255, 255], 0.7], [[255, 255, 255], 0.95]].map(([to, much]) => pack(...color.map((part, i) => Math.round(part + (to[i] - part) * much))))];
            const [one, two] = [ramp(state.colorA), ramp(state.colorB)], turn = 180 + swap * 360 + 720;
            for (let y = 0; y < horizon; y += 1) {
                const table = (Math.max(-reachY, Math.min(reachY, y - cy)) + reachY) * aroundW + reachX - cx, low = Math.max(0, y - cy - R) / (R * 1.1), tall = ((y - cy) * 0.45) ** 2;
                for (let x = 0; x < W; x += 1) {
                    const far = FAR[table + x] - R;
                    if (far < -2) continue;
                    const a = ANGLE[table + x], level = 1 - far * long[a] - low;
                    if (level <= 0) continue;
                    const n = BAYER[((y & 3) << 2) | (x & 3)], tone = (level * level * 5.4 + n) | 0;
                    if (!tone || (waveAt > 0 && waveAt - n * spread > Math.sqrt((x - cx) ** 2 + tall))) continue;
                    paint[y * W + x] = ((a + turn + (n - 0.5) * 60) % 720 < 360 ? one : two)[tone > 5 ? 5 : tone];
                }
            }
        }
        state.skyPaint.pen.putImageData(state.skyPaint.picture, 0, 0);
        g.drawImage(state.skyPaint.canvas, 0, 0);

        // ---- Stars ----
        for (const star of state.stars) {
            const n = BAYER[((star.y & 3) << 2) | (star.x & 3)], inDark = waving && reach(star.x, star.y) > waveAt;
            const own = !inDark && isRight(star.x, star.y, n);
            if (!own && close && star.x > cx && hold(star.x, star.y) > 0.04) continue;
            const night = inDark ? 1 : Math.max(before ? step(dusk, 0.62, 0.95) : 0, (own ? right : left) === state.night ? 1 : 0);
            const bright = night * (0.62 + 0.38 * Math.sin(t / 420 + star.phase * 3));
            if (bright < 0.32 || (inDark && Math.hypot(star.x - cx, star.y - cy) < R * 2.1)) continue;
            g.globalAlpha = 1;
            stage.dot(star.x, star.y, bright > 0.72 ? '#ffffff' : bright > 0.5 ? '#b9c8ee' : '#7284bd');
            if (star.size === 2 && bright > 0.6) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) stage.dot(star.x + dx, star.y + dy, '#8fa5dc');
        }

        if (t > LENGTH && left === state.night) {  // Now and then, one falls.
            const every = 8000, count = Math.floor((t - LENGTH) / every), part = ((t - LENGTH) % every - 7100) / 620;
            if (part > 0 && part < 1) for (let i = 0; i < 16; i += 1) {
                const far = part * W * 0.3 - i * 1.6;
                if (far > 0 && i < 22 * (1 - part)) stage.dot(W * (0.42 + ((count * 0.37) % 0.34)) + far, H * 0.07 + far * 0.36, i < 2 ? '#ffffff' : i < 7 ? '#b9c8ee' : '#5b70ab');
            }
        }

        bodies(stage, t, sky);

        // ---- Land ----
        const {landPaint, nearPaint, sky: clouds, hills, ground, more} = state;
        landMap.fill(0);
        shadows.fill(0);
        const drift = Math.round(blown / 900);
        for (let y = Math.floor(horizon * 0.5); y < horizon; y += 1) {
            const start = y * hills.w + more - Math.round(camera * 0.32);
            for (let x = 0, first = (((more - Math.round(camera * 0.2) - drift) % clouds.w) + clouds.w) % clouds.w; x < W; x += 1) landMap[y * W + x] = hills.data[start + x] || clouds.data[y * clouds.w + (first + x) % clouds.w];
        }
        for (let y = 0; y < ground.h; y += 1) {
            const start = y * ground.w + more - Math.round(camera * share(y + horizon));
            landMap.set(ground.data.subarray(start, start + W), (y + horizon) * W);
        }
        // Before and after the dark, the light is low: shadows are long and sharp. Everything has one of the left light and one
        // of the right one, and each can be seen on the ground of its own side. When the two lights meet, the shadows do, too.
        const power = (body, isOwn) => (horizon - cy) * (before ? lerp(2.5, 1.12, ease.inOut(step(t, 350, DARK - 150))) : lerp(lerp(1.02, 2.1, ease.out(step(t, WAVE, HOME))), 0.5, isOwn ? glide(step(t, PAN, HOME - 100)) : 0));
        const lights = [[leftBody, power(leftBody, false), 1], [rightBody, power(rightBody, true), 2]];
        const blit = (map, x, y, target) => {
            for (let row = Math.max(0, -(y - map.h)); row < map.h && y - map.h + row < H; row += 1) {
                const to = (y - map.h + row) * W;
                for (let cell = Math.max(0, -x); cell < map.w && x + cell < W; cell += 1) { const id = map.data[row * map.w + cell]; if (id) target[to + x + cell] = id; }
            }
        };
        const thin = 0.95 * step(close, 0.02, 0.25) * (1 - step(close, 0.72, 1));
        for (const {map, x, y} of state.stones) {
            const now = Math.round(x) + Math.round(camera * share(y));
            if (now > -W * 0.4 && now < W * 1.4) for (const [body, high, bit] of lights) cast(state, W, H, {map, w: map.w, h: map.h}, now, y, body.x, high, bit, 0, false, close && bit === 2 ? map.h * 0.76 : map.h, bit === 2 ? thin : 0);
            blit(map, now - Math.round(map.w / 2), y, landMap);
        }
        for (const one of [walk.own, walk.other]) {
            for (const [body, high, bit] of lights) cast(state, W, H, {map: one.shape.map, w: one.w, h: one.h}, one.x, one.y, body.x, high, bit, one.lift, one.flip);
            const wide = one.w * 0.36 * Math.max(0.3, 1 - one.lift / 36), middle = Math.round(one.x);
            for (let y = -2; y <= 1; y += 1) for (let x = -Math.round(wide); x <= wide; x += 1) if ((x / wide) ** 2 + (y / 2.2) ** 2 < 1 && middle + x >= 0 && middle + x < W) shadows[(one.y + y) * W + middle + x] = 3;
        }
        const cells = landPaint.cells;
        const pools = [{x: leftBody.x, k: left === state.night ? 1.8 : 0.7}, {x: rightBody.x, k: lerp(right === state.night ? 1.8 : 0.7, 3.2 + breath * 0.7, close)}];
        for (let y = Math.floor(horizon * 0.5); y < H; y += 1) {
            const edge = border(y), row = y * W, deep = Math.max(0, y - horizon), wide = W * 0.13 + deep * 0.7, windAt = over && deep ? gust(y) : -999;
            for (let x = 0; x < W; x += 1) {
                let id = landMap[row + x];
                if (!id) { cells[row + x] = 0; continue; }
                const n = BAYER[((y & 3) << 2) | (x & 3)], inside = waving ? waveAt - n * spread - reach(x, y) : 99;
                let [colors, poolX, poolK, seen] = [T.land, cx, 4.2, 3];
                if (inside > 0) {
                    const side = sideOf(x, y, n, edge, id >= ID.line);
                    colors = side.land;
                    [poolX, poolK, seen] = side !== L ? [pools[1].x, pools[1].k, 2] : [pools[0].x, pools[0].k, 1];
                }
                if (id > ID.g0 && id <= ID.g7) {  // Below the light, the plain is lighter, and so it is where the first light runs.
                    const off = Math.abs(x - poolX) / wide, first = inside > 0 && inside < 22 ? (1 - inside / 22) * 4 : 0;
                    id = Math.max(ID.g0, id - ((Math.max(0, poolK * (1 - off)) + first + n) | 0));
                }
                if (Math.abs(x - windAt) < 5 + deep * 0.16 && id === ID.tuftLight) id = ID.bloom;  // It turns the light side of the blades up.
                cells[row + x] = colors[id + (deep && shadows[row + x] & seen ? SHADED : 0)];
            }
        }
        landPaint.pen.putImageData(landPaint.picture, 0, 0);
        g.drawImage(landPaint.canvas, 0, 0);

        // ---- Near: two stones and the grass at the feet of the player ----
        nearMap.fill(0);
        for (const {map, x, y} of state.near) blit(map, Math.round(x + camera * share(y)) - Math.round(map.w / 2), y, nearMap);
        const strength = Math.min(1.6, wind), grown = H * 0.1, off = camera * share(H);
        for (const blade of state.blades) {
            const x = blade.x - more + off;
            if (x < -12 || x > W + 12) continue;
            const high = Math.round(grown * blade.high), push = waving && t > WAVE ? 8 * Math.sign(x - cx) * Math.exp(-(((reach(x, H) - waveAt + 20) / 34) ** 2)) : 0;
            const lean = blade.fan + (Math.sin(blown / 420 - x * 0.045 + blade.phase) * 2.6 + 1.6) * strength * blade.high + push + (over ? 6 * blade.high * Math.exp(-(((x - gust(H)) / (W * 0.09)) ** 2)) : 0);
            for (let j = 0; j < high; j += 1) {  // Wide at the root, one cell at the tip
                const cell = Math.round(x + lean * (j / high) ** 1.7), y = H - 1 - j, ear = blade.ear && j > high - 6;
                for (let i = 0; i <= (ear ? j < high - 1 : j < high * 0.45); i += 1) if (cell + i >= 0 && cell + i < W) nearMap[y * W + cell + i] = ear || (j > high * 0.8 && blade.id === ID.bladeMid) ? ID.bladeTip : blade.id;
            }
        }
        nearMap.fill(ID.blade, (H - 2) * W);
        const nearCells = nearPaint.cells;
        for (let y = Math.floor(H * 0.3); y < H; y += 1) {
            const edge = border(y), row = y * W;
            for (let x = 0; x < W; x += 1) {
                const id = nearMap[row + x];
                if (!id) { nearCells[row + x] = 0; continue; }
                const n = BAYER[((y & 3) << 2) | (x & 3)];
                nearCells[row + x] = (waving && reach(x, y) > waveAt - n * spread ? T : sideOf(x, y, n, edge, id >= ID.line)).land[id];
            }
        }
        nearPaint.pen.putImageData(nearPaint.picture, 0, 0);
        front.drawImage(nearPaint.canvas, 0, 0);
        return {sky, walk, isRight, left, right, before, blown, close};
    }

    // Sun and moon, and the first point of light after the dark
    function bodies(stage, t, {sun, moon}) {
        const {g, state, light, lerp, ease} = stage, {R, rays} = state;
        const disc = (radius, craters) => {  // 0: nothing, 1: edge, 2: body, 3: seas, 4: light side
            const key = `${radius}/${craters}`;
            if (state.discs.has(key)) return state.discs.get(key);
            const map = sheet(radius * 2 + 1, radius * 2 + 1);
            for (let y = -radius; y <= radius; y += 1) for (let x = -radius; x <= radius; x += 1) {
                const far = Math.hypot(x, y) / (radius + 0.3), n = BAYER[(((y + 64) & 3) << 2) | ((x + 64) & 3)];
                if (far > 1) continue;
                let part = far + (n - 0.5) * 0.12 > 0.86 ? 1 : 2;
                if (craters) {
                    for (const [cx, cy, r] of [[-0.32, -0.3, 0.3], [0.1, -0.42, 0.22], [0.34, -0.02, 0.26], [-0.12, 0.34, 0.24], [-0.55, 0.16, 0.14], [0.3, 0.52, 0.13]]) if (Math.hypot(x / radius - cx, y / radius - cy) + (n - 0.5) * 0.08 < r) part = 3;
                    if (part === 2 && (x + y) / radius < -0.75 + n * 0.3) part = 4;
                } else if (far + (n - 0.5) * 0.2 < 0.5) part = 4;
                map.data[(y + radius) * map.w + x + radius] = part;
            }
            const made = stage.canvas(map.w, map.h), pen = made.getContext('2d'), picture = pen.createImageData(map.w, map.h);
            const known = {map, made, pen, picture, cells: new Uint32Array(picture.data.buffer)};
            state.discs.set(key, known);
            return known;
        };
        const draw = ({x, y}, craters, radius, color) => {
            const {map, made, pen, picture, cells} = disc(radius, craters);
            for (let i = 0; i < cells.length; i += 1) cells[i] = map.data[i] && color(map.data[i] - 1, (i % map.w) - radius, Math.floor(i / map.w) - radius);
            pen.putImageData(picture, 0, 0);
            g.drawImage(made, x - radius, y - radius);
        };
        const packed = (colors) => colors.map((color) => pack(...(typeof color === 'string' ? numbers(color) : color)));
        const [gold, silver, night] = [['#ffc94f', '#ffe27a', '#ffe27a', '#fff8d2'], ['#a9bcdc', '#e6eefb', '#b7c7e4', '#ffffff'], [0, 1, 2, 1].map((i) => state.total.sky[i])].map(packed);
        draw(sun, false, R - 1, (part) => gold[part]);
        // Where the moon stands in front of the sun, we see its side without light. The shadow comes over it from the edge
        // that touches the sun, and it is dark as a whole only when it covers all of it.
        const [dx, dy] = [sun.x - moon.x, sun.y - moon.y], covered = Math.hypot(dx, dy) / (2 * R), dark = R * (1 + 1.3 * step(covered, 0.9, 0.22));
        draw(moon, true, R, (part, x, y) => (covered < 1.05 && Math.hypot(x - dx, y - dy) + (BAYER[((y + 64 & 3) << 2) | (x + 64 & 3)] - 0.5) * R * 0.5 < dark ? night : silver)[part]);

        // The diamond ring: the first light, one bead on the edge of the moon. It has a soft glow of dots that isn't
        // the same in all directions, and it goes over into the part of the sun that comes out there.
        const bead = ease.out(step(t, RING - 40, WAVE + 60)) * (1 - ease.inOut(step(t, WAVE + 120, WAVE + 400)));
        if (bead <= 0) return;
        const way = light ? -1 : 1, apart = Math.hypot(dx, dy), turn = lerp(-0.62, Math.atan2(dy, dx * way), glide(step(t, WAVE - 60, WAVE + 260))), [toX, toY] = [Math.cos(turn) * way, Math.sin(turn)];
        const along = apart < 2 * R - 2 ? R - 1 + apart / 2 : apart, [x0, y0] = [Math.round(moon.x + toX * along), Math.round(moon.y + toY * along)], reach = R * (0.4 + 0.75 * bead), core = R * (0.05 + 0.17 * bead);
        const rim = step(t, RING - 40, RING + 60) * (1 - step(t, WAVE, WAVE + 200));  // The thin ring of the diamond
        if (rim > 0) for (let i = 0; i < 240; i += 1) {
            const angle = (i / 120) * Math.PI, near = (1 + Math.cos(angle - Math.atan2(toY, toX))) / 2;
            if (near ** 0.7 * rim > BAYER[i & 15] * 0.8) stage.dot(moon.x + Math.cos(angle) * (R + 0.4), moon.y + Math.sin(angle) * (R + 0.4), '#fff6e0');
        }
        for (let j = -Math.ceil(reach); j <= reach; j += 1) for (let i = -Math.ceil(reach); i <= reach; i += 1) {
            const far = Math.hypot(i, j), ray = rays[Math.floor(((Math.atan2(j, i) / Math.PI + 1) * 360) % 720)] / R;
            const strong = far <= core ? 9 : (1 - far / (reach * (0.66 + 0.34 * Math.min(1, ray / 2.4)))) ** 2 * 5 * (0.35 + 0.65 * bead);
            if (far > reach * (0.66 + 0.34 * Math.min(1, ray / 2.4)) && far > core) continue;
            const onMoon = Math.hypot(x0 + i - moon.x, y0 + j - moon.y) < R, onSun = !onMoon && Math.hypot(x0 + i - sun.x, y0 + j - sun.y) < R - 0.7;
            const tone = (strong * (onMoon && far > core ? 0.42 : 1) + BAYER[((y0 + j & 3) << 2) | (x0 + i & 3)]) | 0;
            if (tone > (onSun ? 2 : 0)) stage.dot(x0 + i, y0 + j, ['#ffcb7d', '#ffe7ab', '#fff5d8', '#ffffff'][Math.min(4, tone) - 1]);
        }
    }

    // Birds belong to the day, and small lights to both. They stop with the wind.
    function life(stage, t, now) {
        const {W, H, g, state, home, light, ease, lerp} = stage, {horizon, share, size, door} = state, {walk, isRight, left, right, before, blown} = now;
        g.globalAlpha = 1;
        const rise = H * 0.13 * glide(step(t, DARK - 200, LAND - 300)) * (1 - glide(step(t, LAND, WALK)));  // In the dark, they rise to the light of the corona.
        for (const mote of state.motes) {
            const x = Math.round((((mote.x + blown * 0.000018 * mote.speed) % 1) * W * 1.2 + walk.camera) % (W * 1.2) - W * 0.1), y = Math.round(horizon * 0.86 + mote.y * (H * 0.98 - horizon * 0.86) + Math.sin(blown / 700 * mote.speed + mote.phase) * 4 - rise * mote.speed);
            const palette = isRight(x, y, 0.5) ? right : left, pulse = Math.sin(t / 330 * mote.speed + mote.phase * 4);
            if (pulse < -0.2) continue;
            const color = !before || t < DARK ? (palette === state.night ? (pulse > 0.5 ? '#f4ffc0' : '#a8d878') : (pulse > 0.5 ? '#fffbe0' : '#ffe9a0')) : mote.phase > 3.5 ? state.cssA : state.cssB;
            stage.dot(x, y, color, 1, 1, y > home.y ? stage.front : g);
        }
        // They circle, come down on the stones when it gets dark, and fly again with the light. In the end they are where the day is.
        const daySide = light ? 1 : -1, ink = t < DARK - 200 ? '#3b3550' : t < WAVE + 200 ? '#0c0820' : '#3f4562';
        // At the end, every 8 seconds, a flock crosses the light in the sky.
        const over = (t - LENGTH) % 8000 / 6000;
        if (t > LENGTH && over > 0.12 && over < 1) for (let i = 0; i < 5; i += 1) {
            const back = Math.ceil(i / 2), x = Math.round(W + 14 - ((over - 0.12) / 0.88) * (W + 60) + back * 8), y = Math.round(now.sky.other.y + (x - now.sky.other.x) * -0.05 + (i % 2 ? -1 : 1) * back * 3.4 + Math.sin(t / 800 + i) * 1.2);
            WINGS[[0, 1, 2, 1][Math.floor(t / 170 + i * 0.7) % 4]].forEach((row, dy) => [...row].forEach((mark, dx) => { if (mark === '#') stage.dot(x + dx - 3, y + dy - 2, light ? '#4a5174' : '#0b1231'); }));
        }
        state.birds.forEach((bird, i) => {
            const round = t / 900 + i * 0.35, late = t / 1500 + i * 0.5;
            const flying = {x: W * (0.5 + daySide * 0.24) + Math.cos(round) * W * 0.07 + bird.dx - daySide * t * 0.008, y: horizon * 0.52 + Math.sin(round) * H * 0.03 + bird.dy};
            const stone = state.stones[i < 4 ? 2 : i - 1], seat = {x: stone.x + walk.camera * share(stone.y) + [-0.4, -0.25, 0.2, 0.37, 0, 0][i] * stone.map.w, y: stone.y - stone.map.h};
            const land = ease.inOut(step(t, 1150 + bird.late, 1950 + bird.late)), leave = glide(step(t, WAVE + 60 + bird.late, HOME));
            const goal = light ? {x: W * 0.3 + Math.cos(late) * W * 0.06 + bird.dx, y: horizon * 0.62 + Math.sin(late) * H * 0.025 + bird.dy} : {x: door + size * 0.27 + Math.cos(late) * size * 0.05 + bird.dx * 0.5, y: horizon - size * 0.19 + Math.sin(late) * size * 0.02 + bird.dy * 0.5};
            const x = lerp(lerp(flying.x, seat.x, land), goal.x, leave), y = lerp(lerp(flying.y, seat.y, land), goal.y, leave) - Math.sin(leave * Math.PI) * H * 0.13;
            if (land >= 1 && leave <= 0) { PERCH.forEach((row, dy) => [...row].forEach((mark, dx) => { if (mark === '#') stage.dot(x + (i % 3 ? dx : 4 - dx) - 2, y + dy - 4, ink); })); return; }
            const wings = (!light && leave > 0.75 ? FAR_WINGS : WINGS)[[0, 1, 2, 1][Math.floor(t / 85 + bird.phase * 4) % 4]];
            wings.forEach((row, dy) => [...row].forEach((mark, dx) => { if (mark === '#') stage.dot(x + dx - (row.length >> 1), y + dy - 2, ink); }));
        });
    }

    // What feet throw up where the leap begins and ends
    function dust(stage, t, {walk}) {
        const {state, light, ease} = stage, leaper = walk.own.leaps ? walk.own : walk.other;
        for (const [from, x, much] of [[PASS - 10, leaper.from, 0.7], [LAND - 10, leaper.to, 1]]) {
            const k = step(t, from, from + 420), reach = (leaper.w * 0.4 + 5) * much;
            if (k > 0 && k < 1) for (let i = 0; i < 12; i += 1) {
                const side = i % 2 ? 1 : -1, wild = state.motes[i], far = side * (leaper.w * 0.18 + ease.out(k) * reach * (0.35 + wild.x)), size = k < 0.35 + wild.y * 0.3 ? 2 : 1;
                if (k < 0.55 + wild.y * 0.45) stage.dot(x + far, leaper.ground - size - Math.sin(Math.min(1, k * 1.25) * Math.PI) * (1 + wild.y * 5) * much, i % 3 ? (light ? '#c98a8c' : '#a05050') : (light ? '#f2b295' : '#dd8156'), size, size, i % 4 ? stage.g : stage.front);
            }
        }
    }

    // Both of them. In the dark, the corona gives them light: each keeps its colors, and its edge shines.
    function guests(stage, t, {walk, sky}, isOver = false) {
        const {state, ease} = stage, {cx} = state;
        for (const one of [walk.own, walk.other].sort((a, b) => a.y - b.y || (a.air || 0) - (b.air || 0))) {
            if (isOver && one === walk.other) continue;  // The engine shows it.
            const landing = one.squash ? one.squash * 7 : one.lift > 0 && one.lift < 1 ? 1 : 0, breath = Math.sin(t / 260 + (one === walk.own ? 0 : 2)) * 0.012;
            const options = {flip: one.flip, wide: 1 + landing * 0.05, high: 1 - landing * 0.07 + breath}, y = one.y - one.lift;
            const art = sized(stage, one.mon, one.scale), color = one === walk.own ? state.colorA : state.colorB;
            const back = one === walk.own ? glide(step(t, WALK + 500, HOME - 300)) : 0;
            const dark = t < DARK ? step(sky.dusk, 0.5, 1) : 1 - step(sky.front, sky.reach(one.x, one.y) + 4, sky.reach(one.x, one.y) + 34);
            stage.pokemon(art, one.x, y, options);
            const side = Math.abs(one.x - cx) < 4 ? 0 : (one.x < cx ? 1 : -1) * (one.flip ? -1 : 1);
            if (dark > 0) stage.pokemon(lit(stage, art, side, color), one.x, y, {...options, alpha: ease.inOut(dark)});
            if (one.air > 0.5) stage.pokemon(lit(stage, art, 'all', color), one.x, y, {...options, alpha: step(one.air, 0.5, 0.85)});
            if (back > 0) stage.pokemon(lit(stage, art, 'back', color), one.x, y, {...options, alpha: back});
        }
    }

    TradeShow.add('eclipse', {
        title: 'Eclipse',
        cell: 4,
        length: 6720,
        rate: 60,
        load,
        play(stage, t) {
            const now = scene(stage, t);
            life(stage, t, now);
            dust(stage, t, now);
            guests(stage, t, now);
        },
        still(stage) {
            const now = scene(stage, LENGTH);
            life(stage, LENGTH, now);
            guests(stage, LENGTH, now, true);
        },
        rest(stage, t) {
            const now = scene(stage, LENGTH + t);
            life(stage, LENGTH + t, now);
            guests(stage, LENGTH + t, now, true);
        },
    });
})();
