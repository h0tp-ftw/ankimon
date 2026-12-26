// Painted in the sky: a summer festival by the river. The present goes up on a rocket, and
// for a moment it looks like a dud. Then one burst fills the sky, and its sparks fly
// together and paint the gifted Pokémon over the town. In light mode it is an afternoon,
// and the fireworks are colored smoke and paper. Afterwards the festival goes on, slowly,
// for as long as the window is open.
(() => {
    'use strict';
    const {hypot, round, floor, ceil, max, min, sin, cos, sqrt, abs, atan2, exp, PI} = Math;
    const TICK = 1000 / 24;
    // When everything happens, in ms since the gift is here
    const T = {
        rocket: 40, rope: 240, lights: 460, dims: 610, flares: 770, burnt: 1040, launch: 1190, splash: 1440, zoom: 1760, glub: 1940, gone: 2130, falls: 2500, hangs: 2960, boom: 3280,
        gather: 3800, whole: 4500, reveal: 4780, cheer: 4960, jump: 5350, plop: 4170, pour: 6000, rise: 6700, words: 7110, full: 7210, out: 7260, land: 7740, lid: 8090, slow: 8380, end: 8990,
    };
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);
    const dither = (x, y) => BAYER[(y & 3) * 4 + (x & 3)];
    const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
    const lerp = (from, to, k) => from + (to - from) * k;
    const part = (t, from, to) => clamp((t - from) / (to - from));
    const smooth = k => k * k * (3 - 2 * k);
    const hump = (t, from, to) => sin(part(t, from, to) * PI);
    const chance = n => abs(sin(n * 127.1 + 3.7) * 43758.5) % 1;  // The same every time
    const pack = ([r, g, b]) => (255 << 24 | b << 16 | g << 8 | r) >>> 0;
    const blend = (one, two, k) => one.map((value, n) => round(value + (two[n] - value) * k));
    const bright = ([r, g, b]) => (r * 0.3 + g * 0.59 + b * 0.11) / 255;

    // ---------- Colors, all mixed from the page's own: 'a 30 b' is 30% of a in b, 'dark | light' ----------
    const SKY = {
        dark: ['type-water 8 black', 'type-water 17 bg-darker', 'type-dragon 26 type-water 26 bg-darker', 'gift 34 type-water 36 bg-darker', 'type-fairy 34 gift 42 bg-dark', 'type-fire 44 type-fairy 54 bg-dark'],
        light: ['type-water 46 type-ice 70 white', 'type-ice 60 type-water 56 white', 'type-ice 56 white', 'type-ice 30 white', 'type-electric 20 white', 'type-fire 24 white'],
    };
    const HUES = {  // Of sparks, from hot to cold. In light mode they are smoke.
        gold: ['white', 'reward 70 white', 'type-electric 60 type-fire', 'type-fire 50 bg-dark'],
        purple: ['white', 'gift 55 white', 'gift', 'gift 45 bg-dark'],
        pink: ['white', 'type-psychic 50 white', 'type-psychic', 'type-psychic 45 bg-dark'],
        blue: ['white', 'type-ice 60 white', 'type-water', 'type-water 45 bg-dark'],
        smoke: ['text-muted 40 bg-dark', 'text-muted 30 bg-dark', 'text-muted 22 bg-dark', 'text-muted 14 bg-dark'],
    };
    const DAY = {
        gold: ['type-electric 80 type-fire', 'type-electric', 'type-electric 60 white', 'type-electric 30 white'],
        purple: ['type-dragon 70 type-fairy', 'gift-glow', 'gift-glow 60 white', 'gift-glow 28 white'],
        pink: ['type-psychic', 'type-psychic 75 white', 'type-psychic 48 white', 'type-psychic 22 white'],
        blue: ['type-water', 'type-water 75 white', 'type-water 48 white', 'type-water 24 white'],
        smoke: ['white', 'text-muted 12 white', 'text-muted 16 white', 'text-muted 10 white'],
    };
    const HUE = Object.fromEntries(Object.keys(HUES).map((name, n) => [name, n]));
    // The town. Its lanterns come after it: a star is their paper, a plus the light in it.
    const TOWN = {
        ink: 'type-ghost 40 black', red1: 'danger 40 type-fire 80 white', red2: 'type-fighting 70 type-fire', red3: 'type-fighting 70 black',
        teal1: 'type-ice 60 type-water', teal2: 'type-water 60 type-grass 80 black', teal3: 'type-water 40 type-ghost 70 black', plum1: 'type-fairy 50 type-ghost 90 white', plum2: 'type-ghost 80 type-fairy', plum3: 'type-ghost 70 black',
        cream1: 'type-ground 24 white', cream2: 'type-ground 46 white', cream3: 'type-ground 50 type-dark 80 white', wood1: 'type-ground 30 type-dark', wood2: 'type-dark 80 black', wood3: 'type-dark 50 black',
        stone1: 'type-steel 80 white', stone2: 'type-steel 70 type-dark', stone3: 'type-steel 40 type-ghost 70 black', leaf1: 'type-grass 80 type-electric', leaf2: 'type-grass 80 black', leaf3: 'type-grass 40 type-water 60 black | type-grass 74 type-water 78 black',
        white1: 'white', white2: 'type-steel 60 white', hill1: 'type-grass 40 type-water', hill2: 'type-grass 30 type-ghost', far1: 'type-water 30 type-ghost', far2: 'type-ghost 80 type-water', gold: 'reward 60 type-fire',
    };
    const TONES = Object.fromEntries([...Object.keys(TOWN), 'red*', 'red+', 'gold*', 'gold+', 'gift*', 'gift+'].map((name, n) => [name, n + 1]));
    const WINDOWS = 48;  // From here on: windows, in eight groups that light up one after the other
    const GROUPS = 8;

    let S = null;  // Everything of the show that runs
    const mixer = stage => {
        const known = {};
        const one = name => known[name] ||= name === 'white' ? [255, 255, 255] : name === 'black' ? [6, 6, 14] : stage.rgb(name);
        return spec => {
            const sides = spec.split(' | '), [first, ...rest] = (stage.light && sides[1] || sides[0]).split(' ');
            return rest.reduce((mixed, word, n) => (n % 2 ? blend(one(word), mixed, rest[n - 1] / 100) : mixed), one(first));
        };
    };

    // ---------- Pictures as numbers ----------
    // A sprite with its colors in a list, and a mark on the cells along its upper edge, which catch the light.
    function indexed(image) {
        const {width: w, height: h} = image, cells = new Uint8Array(w * h), rim = new Uint8Array(w * h), colors = [[0, 0, 0]], known = new Map();
        const copy = S.stage.canvas(w, h), g = copy.getContext('2d', {willReadFrequently: true});
        g.drawImage(image, 0, 0);
        const {data} = g.getImageData(0, 0, w, h);
        for (let i = 0; i < w * h; i += 1) {
            if (data[i * 4 + 3] < 90) continue;
            const color = [data[i * 4], data[i * 4 + 1], data[i * 4 + 2]], key = color.join();
            if (!known.has(key)) { if (colors.length > 250) known.set(key, 1); else { known.set(key, colors.length); colors.push(color); } }
            cells[i] = known.get(key);
        }
        for (let i = 0; i < w * h; i += 1) if (cells[i] && (i < w * 2 || !cells[i - w] || !cells[i - w * 2])) rim[i] = 1;
        return {w, h, cells, rim, colors, lut: new Uint32Array(256), lit: new Uint32Array(256)};
    }
    const drawn = (rows, colors) => {  // From letters
        const w = max(...rows.map(row => row.length)), h = rows.length, keys = Object.keys(colors), cells = new Uint8Array(w * h), rim = new Uint8Array(w * h);
        rows.forEach((row, y) => [...row].forEach((key, x) => { if (key !== '.' && key !== ' ') cells[y * w + x] = keys.indexOf(key) + 1; }));
        for (let i = 0; i < w * h; i += 1) if (cells[i] && (i < w || !cells[i - w])) rim[i] = 1;
        return {w, h, cells, rim, colors: [[0, 0, 0], ...keys.map(key => colors[key])], lut: new Uint32Array(256), lit: new Uint32Array(256)};
    };

    // ---------- The town ----------
    function grid(w, h) {
        const cells = new Uint8Array(w * h);
        const it = {
            w, h, cells,
            set(x, y, tone) { [x, y] = [round(x), round(y)]; if (x >= 0 && y >= 0 && x < w && y < h) cells[y * w + x] = typeof tone === 'string' ? TONES[tone] : tone; },
            rect(x, y, wide, high, tone) { for (let dy = 0; dy < high; dy += 1) for (let dx = 0; dx < wide; dx += 1) it.set(x + dx, y + dy, tone); },
            outline() {
                const before = cells.slice();
                for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
                    if (before[y * w + x]) continue;
                    if ((x && before[y * w + x - 1]) || (x < w - 1 && before[y * w + x + 1]) || (y && before[(y - 1) * w + x]) || (y < h - 1 && before[(y + 1) * w + x])) cells[y * w + x] = TONES.ink;
                }
                return it;
            },
        };
        return it;
    }
    // A tiled roof with eaves that swing up at the ends
    function roof(g, cx, top, high, narrow, wide, hue, ribs = 4) {
        for (let y = 0; y < high; y += 1) {
            const k = y / max(1, high - 1), half = lerp(narrow, wide, k ** 1.7);
            for (let x = -ceil(half); x <= half; x += 1) {
                const across = x / half, rib = floor(abs(x + 60) + (across * k * 2)) % ribs;
                const tone = y > high - 2 ? 3 : y === 0 ? 1 : across > 0.52 ? (rib ? 3 : 2) : rib === 0 ? 1 : 2;
                g.set(cx + x, top + y, `${hue}${tone}`);
            }
        }
        [-1, 1].forEach(side => { g.set(cx + side * (wide + 1), top + high - 3, `${hue}2`); g.set(cx + side * (wide + 1), top + high - 2, `${hue}3`); g.set(cx + side * (wide + 2), top + high - 4, `${hue}1`); g.set(cx + side * (wide + 2), top + high - 3, `${hue}3`); });
        g.rect(cx - narrow, top - 1, narrow * 2 + 1, 1, `${hue}1`);
        g.set(cx - narrow - 1, top - 2, `${hue}1`); g.set(cx + narrow + 1, top - 2, `${hue}2`);
    }
    function pane(g, x, y, wide, high, group) {
        g.rect(x - 1, y - 1, wide + 2, high + 2, 'wood3');
        g.rect(x, y, wide, high, WINDOWS + group);
        for (let dx = 3; dx < wide - 1; dx += 4) g.rect(x + dx, y, 1, high, WINDOWS + GROUPS + group);
        if (high > 5) g.rect(x, y + (high >> 1), wide, 1, WINDOWS + GROUPS + group);
        g.rect(x - 1, y + high + 1, wide + 2, 1, 'wood1');
    }
    function wall(g, x, y, wide, high, hue = 'cream') {
        g.rect(x, y, wide, high, `${hue}2`);
        g.rect(x, y, round(wide * 0.3), high, `${hue}1`);
        g.rect(x + wide - 4, y, 4, high, `${hue}3`);
        g.rect(x, y, wide, 2, `${hue}3`);
        if (hue === 'cream') { g.rect(x, y, 1, high, 'wood1'); g.rect(x + wide - 1, y, 1, high, 'wood2'); g.rect(x, y + high - 2, wide, 2, 'wood2'); }
    }
    const BUILDINGS = {
        house(n, hue = 'teal') {
            const g = grid(46, 42);
            wall(g, 8, 18, 30, 23);
            roof(g, 23, 3, 16, 10, 18, hue);
            pane(g, 12, 23, 8, 7, n % GROUPS); pane(g, 25, 23, 8, 7, (n + 3) % GROUPS);
            g.rect(19, 33, 7, 8, 'wood2'); g.rect(20, 34, 5, 7, 'wood1'); g.set(24, 37, 'gold');
            return g.outline();
        },
        tall(n, hue = 'plum') {
            const g = grid(42, 60);
            wall(g, 8, 36, 26, 23);
            wall(g, 10, 15, 22, 14);
            roof(g, 21, 28, 9, 13, 16, hue);
            roof(g, 21, 3, 13, 7, 14, hue);
            pane(g, 13, 19, 5, 6, (n + 2) % GROUPS); pane(g, 23, 19, 5, 6, (n + 5) % GROUPS);
            pane(g, 11, 41, 8, 8, n % GROUPS); g.rect(23, 42, 8, 17, 'wood2'); g.rect(24, 43, 6, 16, 'red2'); g.rect(24, 43, 6, 6, 'red1'); g.rect(26, 45, 2, 3, 'white1');
            return g.outline();
        },
        long(n, hue = 'red') {
            const g = grid(66, 38);
            wall(g, 8, 16, 50, 21);
            roof(g, 33, 3, 14, 20, 28, hue);
            [12, 23, 36, 47].forEach((x, k) => pane(g, x, 21, 7, 6, (n + k * 3) % GROUPS));
            g.rect(30, 29, 8, 8, 'wood2'); g.rect(31, 30, 6, 7, 'wood1');
            return g.outline();
        },
        pagoda(n) {
            const g = grid(58, 104);
            [[72, 40, 18], [55, 34, 15], [39, 28, 13], [24, 22, 11]].forEach(([y, wide, high], k) => {
                wall(g, 29 - wide / 2, y + (k ? 0 : 0), wide, high + (k ? 2 : 14), 'cream');
                for (let x = 0; x < (k ? 2 : 3); x += 1) pane(g, 29 - wide / 2 + 4 + x * (wide - 8) / (k ? 1.7 : 2.6), y + 4, k > 2 ? 4 : 6, k ? 5 : 8, (n + k * 2 + x) % GROUPS);
            });
            g.rect(24, 92, 11, 11, 'wood3'); g.rect(26, 94, 7, 9, 'red3');
            [[65, 18, 25, 9], [48, 15, 22, 9], [32, 12, 19, 9], [15, 5, 16, 11]].forEach(([y, narrow, wide, high]) => roof(g, 29, y, high, narrow, wide, 'red', 3));
            g.rect(28, 1, 2, 13, 'gold'); g.rect(27, 4, 4, 1, 'gold'); g.rect(26, 8, 6, 1, 'gold');
            return g.outline();
        },
        center(n) {  // Where every trip begins
            const g = grid(64, 50);
            wall(g, 7, 22, 50, 27, 'white');
            g.rect(7, 22, 50, 3, 'white2'); g.rect(53, 22, 4, 27, 'white2'); g.rect(7, 45, 50, 4, 'red2');
            for (let y = 0; y < 18; y += 1) { const half = lerp(20, 30, (y / 17) ** 0.7); for (let x = -floor(half); x <= half; x += 1) g.set(32 + x, 5 + y, y < 2 ? 'red1' : y > 15 ? 'red3' : x / half > 0.6 ? 'red3' : x / half < -0.74 ? 'red1' : 'red2'); }
            for (let y = -7; y <= 7; y += 1) for (let x = -7; x <= 7; x += 1) { const far = hypot(x, y); if (far < 7.4) g.set(32 + x, 14 + y, far > 6.3 ? 'ink' : far < 2.2 ? 'white1' : far < 3.4 || abs(y) < 1 ? 'ink' : y < 0 ? 'red1' : 'white1'); }
            pane(g, 11, 29, 10, 9, n % GROUPS); pane(g, 43, 29, 9, 9, (n + 1) % GROUPS);
            g.rect(25, 31, 14, 18, 'ink'); g.rect(26, 32, 6, 17, WINDOWS + 1); g.rect(33, 32, 5, 17, WINDOWS + 1);
            return g.outline();
        },
        stall(n, hue = 'red') {  // Something to eat
            const g = grid(36, 27);
            g.rect(4, 8, 2, 18, 'wood1'); g.rect(30, 8, 2, 18, 'wood2');
            g.rect(6, 11, 24, 8, WINDOWS + n % 3); g.rect(6, 11, 24, 2, 'wood3');
            [9, 14, 19, 24].forEach((x, k) => { g.rect(x, 16 - k % 2, 3, 3, k % 2 ? 'red2' : 'gold'); g.set(x + 1, 15 - k % 2, 'cream1'); });
            g.rect(3, 19, 30, 7, 'wood1'); g.rect(3, 19, 30, 2, 'cream2'); g.rect(26, 21, 7, 5, 'wood2');
            for (let y = 0; y < 8; y += 1) for (let x = -14 - (y >> 1); x <= 14 + (y >> 1); x += 1) g.set(18 + x, 2 + y, floor((x + 70) / 5) % 2 ? `${hue}${x > 9 ? 3 : 2}` : `white${x > 9 ? 2 : 1}`);
            for (let x = -17; x <= 17; x += 1) if ((x + 70) % 5 !== 4) g.set(18 + x, 10, floor((x + 70) / 5) % 2 ? `${hue}3` : 'white2');
            return g.outline();
        },
        tree(n) {
            const g = grid(34, 40);
            g.rect(15, 26, 4, 14, 'wood2'); g.rect(15, 26, 1, 14, 'wood1');
            [[17, 11, 9], [9, 18, 8], [25, 19, 7.5], [17, 22, 9]].forEach(([cx, cy, r]) => {
                for (let y = -10; y <= 10; y += 1) for (let x = -10; x <= 10; x += 1) {
                    const far = hypot(x, y * 1.15) + (chance(atan2(y, x) * 4 | 0) - 0.5) * 1.6;
                    if (far < r) g.set(cx + x, cy + y, x + y * 1.4 < -r * 0.55 + (dither(x + 12, y + 12) - 0.5) * 3 ? 'leaf1' : x + y * 1.5 > r * 0.62 + (dither(x + 12, y + 12) - 0.5) * 3 ? 'leaf3' : 'leaf2');
                }
            });
            return g.outline();
        },
    };
    function buildTown() {
        const {W, shore} = S, list = [], row = [];
        const order = [['tree'], ['house', 'plum'], ['pagoda'], ['stall', 'red'], ['long', 'teal'], ['tree'], ['tall', 'red'], ['stall', 'teal'], ['house', 'red'], ['long', 'plum'], ['stall', 'red'], ['house', 'teal'], ['tree'], ['tall', 'plum'], ['stall', 'plum'], ['center'], ['house', 'red'], ['tree'], ['tall', 'teal'], ['pagoda']];
        let x = W < 300 ? -20 : -16;  // In a small window the high tower stands at the side, so that it hides no face.
        for (let n = W < 300 ? 2 : 0; x < W; n += 1) {
            const [kind, hue] = order[n % order.length], art = BUILDINGS[kind](n, hue);
            const back = kind !== 'stall' && kind !== 'tree' ? 0 : 3;
            row.push({art, x, foot: shore - 5 + back, kind, n});
            x += art.w - (kind === 'stall' ? 12 : kind === 'tree' ? 14 : 8);
        }
        // The houses behind them, smaller because they are far away
        for (let at = -8, n = 0; at < W; n += 1) {
            const g = grid(30, 34), hue = ['far1', 'far2'][n % 2], high = 12 + floor(chance(n) * 9);
            g.rect(5, 33 - high + 8, 20, high, 'far2');
            for (let y = 0; y < 9; y += 1) { const half = 5 + y * 0.95; g.rect(15 - half, 32 - high + y - 1, half * 2, 1, y === 0 ? 'far1' : hue); }
            [[9, 0], [17, 3]].forEach(([dx, k]) => { if (chance(n * 2 + k) > 0.35) g.rect(dx, 34 - high + 11, 4, 3, WINDOWS + (n + k) % GROUPS); });
            list.push({art: g, x: at, foot: shore - 16 - floor(chance(n + 0.4) * 7), kind: 'far', n});
            at += 17 + floor(chance(n + 0.7) * 9);
        }
        S.town = [...list, ...row.filter(one => one.kind !== 'stall' && one.kind !== 'tree'), ...row.filter(one => one.kind === 'tree'), ...row.filter(one => one.kind === 'stall')];
        S.town.forEach(one => {
            const middle = one.x + one.art.w / 2;
            one.middle = middle;
            one.up = 240 + abs(middle - W / 2) / W * 760 + (one.kind === 'far' ? 0 : 120) + chance(one.n + 0.2) * 90;  // When it pops up
        });
        S.ridge = Array.from({length: W}, (_, x) => round(shore - 40 - 9 * sin(x / 61 + 1.3) - 5 * sin(x / 23) - 2 * sin(x / 9)));
        S.ridge2 = Array.from({length: W}, (_, x) => round(shore - 28 - 7 * sin(x / 43 + 4) - 3 * sin(x / 15)));
        // Posts on the quay, with a string of little lanterns between them
        S.posts = [];
        const many = max(2, round(W / 74));
        for (let n = 0; n <= many; n += 1) S.posts.push(round(lerp(-6, W + 6, n / many)));
    }

    // ---------- Setting everything up ----------
    function setUp(stage) {
        const {W, H, light} = stage, color = mixer(stage);
        S = Object.assign(stage.state, {stage, W, H, light, color, cell: stage.cell});
        S.shore = H - round(clamp(H * 0.265, 78, 98));  // Where the river begins
        S.dip = S.shore + 20;  // Here the pop-up sinks into it.
        S.bank = H - 19;
        S.age = 0; S.clock = 0; S.n = 0;  // Since the show began; and the same for all that sways, which stops at the end
        [S.back, S.front] = [stage.back, stage.front].map(g => { const image = g.createImageData(W, H); return {image, cells: new Uint32Array(image.data.buffer)}; });
        S.heat = new Uint8Array(W * H); S.hue = new Uint8Array(W * H); S.mask = new Uint8Array(W * H); S.fade = new Uint8Array(W * H);
        S.glow = 0; S.rays = 0; S.gap = 0; S.light0 = 0;
        S.center = {x: W / 2, y: round(S.shore * 0.36)};
        S.flying = []; S.drops = []; S.puffs = []; S.papers = []; S.ups = []; S.surges = []; S.flares = [];
        S.sharp = stage.layer(true, 1);  // For the present, which has smaller pixels
        S.crowd = []; S.rows = []; S.wind = null; S.kept = null;
        S.look = null; S.thrill = 9; S.shake = 0; S.drop = 0; S.hat = false; S.wave = 0; S.over = false;

        // The sky in bands, and for every cell how far it is from the middle of the burst, and in which direction
        const anchors = SKY[light ? 'light' : 'dark'].map(color), BANDS = 14;
        S.bands = Array.from({length: BANDS}, (_, n) => { const at = n / (BANDS - 1) * (anchors.length - 1), low = min(anchors.length - 2, floor(at)); return blend(anchors[low], anchors[low + 1], at - low); });
        S.bands.push(...(light ? ['white', 'type-water 20 white'] : ['type-water 22 type-ghost 30 bg-dark', 'type-water 30 type-ghost 36 bg-dark']).map(color));
        const [warm, hot] = (light ? ['type-fairy 24 white', 'white'] : ['gift 74 type-water 88 bg-dark', 'gift 60 type-fairy']).map(color);
        S.skies = new Uint32Array(16 * 10);
        for (let level = 0; level < 10; level += 1) S.bands.forEach((band, n) => { S.skies[level * 16 + n] = pack(blend(blend(band, warm, min(1, level * (light ? 0.17 : 0.15))), hot, max(0, level - 5) * 0.1)); });
        S.band = new Uint8Array(W * H); S.far = new Uint8Array(W * H); S.turn = new Uint16Array(W * H);
        const reach = hypot(W / 2, S.shore);
        for (let y = 0; y < S.shore + 1; y += 1) for (let x = 0; x < W; x += 1) {
            const i = y * W + x, dx = x + 0.5 - S.center.x, dy = y + 0.5 - S.center.y;
            S.band[i] = clamp(floor((y / S.shore) ** 1.25 * (BANDS - 1) + dither(x, y)), 0, BANDS - 1);
            S.far[i] = min(255, hypot(dx, dy) / reach * 255);
            S.turn[i] = floor((atan2(dy, dx) / PI + 1) * 512) & 1023;
        }
        if (light) drawClouds();
        S.stars = light ? [] : Array.from({length: round(W * S.shore / 1500)}, (_, n) => ({x: floor(chance(n) * W), y: floor(chance(n + 0.37) ** 1.4 * S.shore * 0.8), big: chance(n + 0.7) > 0.86, beat: chance(n + 0.9) * 60}));

        // Colors of sparks: 16 steps from cold to hot
        S.ramps = new Uint32Array(16 * 8);
        Object.values(light ? DAY : HUES).forEach((specs, hue) => {
            const [hot0, light0, mid, cold] = specs.map(color), end = S.bands[light ? 5 : 4];
            for (let k = 0; k < 16; k += 1) S.ramps[hue * 16 + k] = pack(k > 11 ? blend(light0, hot0, (k - 11) / 4) : k > 7 ? blend(mid, light0, (k - 7) / 4) : k > 3 ? blend(cold, mid, (k - 3) / 4) : blend(end, cold, k / 3));
        });
        S.tones = Object.fromEntries(['white', 'gift', 'reward', 'gift 60 white', 'type-electric 70 white', 'type-fire', 'type-ice 50 white', 'type-water 60 white', 'type-water', 'type-ground 60 type-dark', 'type-ground 50 white', 'type-ghost 40 black', 'type-psychic'].map(name => [name, pack(color(name))]));

        S.base = [[0, 0, 0], ...Object.values(TOWN).map(color)];
        S.paint = new Uint32Array(128);
        S.water = pack(color(light ? 'type-water 40 type-ice 80 white' : 'type-water 20 bg-darker'));
        S.glint = pack(color(light ? 'white' : 'type-water 46 type-ghost 50 bg-dark'));
        S.night = color(light ? 'type-ice 40 type-water 70 white' : 'type-water 18 type-ghost 24 black');
        S.flash = color(light ? 'white' : 'gift 60 type-fairy 80 white');
        S.lamp = {'red*': 'type-fire 50 type-psychic', 'red+': 'type-fire 50 white', 'gold*': 'type-electric 56 type-fire', 'gold+': 'type-electric 50 white', 'gift*': 'gift', 'gift+': 'gift 50 white'};
        Object.keys(S.lamp).forEach(name => { S.lamp[name] = pack(color(S.lamp[name])); });
        S.lit = [pack(color(light ? 'type-water 40 type-ice 80 white' : 'type-electric 66 type-fire 78 white')), pack(color(light ? 'type-water 60 white' : 'type-fire 70 type-electric'))];
        S.unlit = [pack(color(light ? 'type-water 40 type-ice 80 white' : 'type-water 14 black')), pack(color(light ? 'type-water 60 white' : 'type-water 20 black'))];
        buildTown();
        S.strings = [0, 1].map(side => {  // Large lanterns in the upper corners
            const wide = min(W * 0.3, 170), count = max(3, round(wide / 26));
            return {side, wide, high: min(58, S.shore * 0.24), lamps: Array.from({length: count}, (_, n) => ({at: (n + 0.55) / count, hue: ['red', 'gold', 'gift'][(n + side) % 3], beat: n * 1.7 + side}))};
        });
        S.boats = Array.from({length: W < 300 ? 3 : 7}, (_, n) => ({x: (n + 0.3 + chance(n) * 0.5) / (W < 300 ? 3 : 7) * W, y: S.shore + 9 + (n * 17) % 33, hue: ['gold', 'red', 'gift'][n % 3], beat: n * 2.1}));
        S.embers = Array.from({length: light ? 0 : W < 300 ? 9 : 22}, (_, n) => ({x: floor(chance(n + 0.11) * W), y: floor((0.1 + 0.62 * chance(n + 0.53)) * S.shore), hue: n % 3 ? HUE.gold : HUE.purple, beat: n}));
        S.litter = light ? Array.from({length: round(W / 11)}, (_, n) => ({x: floor(chance(n + 0.21) * W), y: H - 3 - floor(chance(n + 0.63) * 15), tone: ['gift', 'reward', 'type-water', 'type-fire', 'type-psychic'][n % 5], wide: 1 + n % 3})) : [];
        S.fallen = 0;  // How much of the paper lies in the grass
        S.lidArt = drawn(LID, {o: color('type-fighting 30 black'), r: color('type-fighting 60 type-psychic'), l: color('type-psychic 50 type-fire 70 white'), d: color('type-fighting 80 black'), w: [248, 244, 234], g: [205, 195, 178]});
    }
    const LID = [
        '......oooo......oooo......',
        '.....owwwwo....owwwwo.....',
        '....owgoowwo..owwoogwo....',
        '....owgo.owwoowwo.ogwo....',
        '.....owwoogwwwwgoowwo.....',
        '......oowwggwwggwwoo......',
        'oooooooooooowwoooooooooooo',
        'ollllllllllowwgolllllllldo',
        'olrrrrrrrrrowwgorrrrrrrrdo',
        'orrrrrrrrrrowwgorrrrrrrrdo',
        'orrrrrrrrrrowwgorrrrrrrrdo',
        'oddddddddddoggodddddddddoo',
        'oooooooooooooooooooooooooo',
    ];
    function drawClouds() {
        const {W, shore} = S;
        S.bare = S.band.slice();  // The sky without them: they drift in the end.
        S.clouds = [[0.13, 0.2, 1.15], [0.62, 0.11, 0.8], [0.9, 0.33, 1.25], [0.36, 0.5, 0.7]].map(([cx, cy, size], n) => {
            const bumps = [[-26, -3, 9], [-14, -9, 12], [2, -14, 15], [17, -8, 11], [29, -3, 8]], w = ceil(88 * size), h = ceil(39 * size), cells = new Uint8Array(w * h);
            for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
                const [u, v] = [x / size - 44, y / size - 34];
                const inside = max(...bumps.map(([bx, by, r]) => 1 - hypot(u - bx, (v - by)) / r), v > -7 && v < 3 && abs(u) < 37 - max(0, v) * 2 ? 0.2 : -1);
                const lit = max(...bumps.map(([bx, by, r]) => 1 - hypot(u - bx + r * 0.2, (v - by) + r * 0.3) / r));
                if (inside > 0) cells[y * w + x] = lit > 0.06 && v < 0 ? 14 : 15;
            }
            return {x: round(cx * W - 44 * size), y: round(cy * shore - 34 * size), w, h, cells, pace: 1.1 + n * 0.23};
        });
        S.clouds.forEach(cloud => stampCloud(cloud, cloud.x, (i, tone) => { S.band[i] = tone; }));
    }
    function stampCloud({y, w, h, cells}, x, put) {
        const {W, shore} = S;
        for (let dy = max(0, -y); dy < h && y + dy < shore; dy += 1) for (let dx = max(0, -x); dx < w && x + dx < W; dx += 1) if (cells[dy * w + dx]) put((y + dy) * W + x + dx, cells[dy * w + dx]);
    }

    // ---------- The crowd ----------
    const CROWD = [  // In this order from left to right. The first of 'rank' come also to a small window.
        {id: 79, name: 'slow', rank: 1}, {id: 25, rank: 2}, {id: 175, rank: 7}, {id: 133, rank: 5}, {id: 194, rank: 8}, {id: 4, name: 'lighter', rank: 0},
        {id: 722, rank: 3, flip: true}, {id: 393, rank: 9, flip: true}, {id: 143, name: 'heavy', rank: 4, flip: true}, {id: 54, name: 'hat', rank: 0, flip: true}, {id: 427, rank: 6, flip: true}, {id: 446, rank: 10, flip: true},
    ];
    const KIDS = [[  // Without sprites the children of the town are there.
        '......oooooooo......',
        '....ooCCCCCCCCoo....',
        '...oCCCCCCCCCCCCo...',
        '..oLCCCCCCCCCCCDDo..',
        '..oLCCCCCCCCCCCDDo..',
        '..oLCCCCWWWWCCCDDo..',
        '..oCCCCWooooWCCDDo..',
        '..oHHHHHHHHHHHHHHo..',
        '.oSoHHHHHHHHHHHHoSo.',
        '.oSoHHHHHHHHHHHHoSo.',
        '..ooHhHHhHHhHHhHoo..',
        '....oohhohhohhoo....',
        '......osssssso......',
        '...ooooTTTTTTooooo..',
        '..oTTToBBBBBBoTTTVo.',
        '.oTTToBBBBBBBBoTTVVo',
        '.oTTToBbbbbbbBoTTVVo',
        '.oTTToBBBBBBBBoTTVVo',
        '.oTTToBBBbbBBBoTTVVo',
        '.oTTToBBBbbBBBoTTVVo',
        '.oSSoobBBBBBBboooSSo',
        '..oo.oobbbbbboo.ooo.',
        '....oPPPPPPPPPPpo...',
        '....oPPPPPooPPPpo...',
        '....oPPPPo..oPPpo...',
    ], [
        '.......oooooo.......',
        '.....ooHHHHHHoo.....',
        '....oHHHHHHHHHHo....',
        '...oHHHHHHHHHHHHo...',
        '...oHHHHHHHHHHhHo...',
        '...oHHHHoWWoHHhHo...',
        '...oHHHoWCCWoHhho...',
        '..oSoHHHoWWoHHhoSo..',
        '..oSoHHHHooHHHhoSo..',
        '...ooHHHHHHHHHhoo...',
        '....ooHHHHHHHhoo....',
        '......oHHHHhho......',
        '.....ooHHHHhhoo.....',
        '...ooToHHHHhhoToo...',
        '..oTTToHHHhhhoTTVo..',
        '..oTTTToHHhhoTTTVo..',
        '..oTTTToHHhhoTTTVo..',
        '..oTToTTohhoTToTVo..',
        '..oSSoTTTooTTVoSSo..',
        '...oooTTTTTTTVooo...',
        '....oPPPPPPPPPpo....',
        '...oPPPPPPPPPPPpo...',
        '...oPPPPPPPPPPPpo...',
        '....ooooooooooooo...',
    ]];
    // How each of them moves a part of itself, in cells of its sprite: what belongs to that part, and where it goes.
    // A part bends from its root, so that no gap opens there. `over` parts are in front of the body. From the row `neck` on, it is also still there where it was.
    const bend = (at, reach, power = 1) => a => round(a * clamp(at / reach) ** power);
    const LIMBS = {
        79: {tail: {has: (x, y) => y < 16, go: (x, y, a) => [bend(16 - y, 16, 1.2)(a), 0]}, belly: 30},
        25: {left: {has: (x, y) => x <= 17 && y <= 15, go: (x, y, a) => [0, bend(18 - x, 14)(a)]}, right: {has: (x, y) => x >= 22 && y <= 13, go: (x, y, a) => [bend(14 - y, 14)(a), 0]},
            tail: {has: (x, y) => y >= 14 && y <= 28 && x <= min(12, 6 + (y - 14) * 1.1), go: (x, y, a) => [bend(29 - y, 14)(a), 0]}, ears: 14},
        175: {ears: 9},
        133: {left: {has: (x, y) => x <= 20 && y <= 17 && x + y > 14, go: (x, y, a) => [0, bend(21 - x, 13)(a)]}, right: {has: (x, y) => x >= 23 && y <= 14, go: (x, y, a) => [bend(15 - y, 14)(a), 0]},
            tail: {has: (x, y) => x <= 16 && y >= 17 && y <= 44, go: (x, y, a) => [bend(44 - y, 27, 1.2)(a), 0]}, ears: 16},
        194: {left: {has: (x, y) => x <= 9 && y <= 20, go: (x, y, a) => [0, bend(10 - x, 9)(a)]}, right: {has: (x, y) => x >= 29 && y <= 14, go: (x, y, a) => [0, bend(x - 28, 9)(a)]},
            tail: {has: (x, y) => x <= 12 && y >= 20, go: (x, y, a) => [0, bend(13 - x, 12)(a)]}},
        4: {tail: {has: (x, y) => x <= 14 && y >= 5 && y <= 31, go: (x, y, a) => [bend(32 - y, 26, 1.3)(a), 0]},
            flame: {has: (x, y) => x <= 12 && y <= 18, go: (x, y, a) => [round(sin(a * 2.1 + y * 0.6) * 1.5 * (18 - y) / 12), y < 12 && a % 2 ? 1 : 0]}},
        722: {head: {has: (x, y) => y < 17, go: (x, y, a) => [0, round((x - 15) / 15 * a)], over: true, neck: 11}},
        393: {head: {has: (x, y) => y < 19, go: (x, y, a) => [0, a], over: true, neck: 16}, eye: [19, 7, 22, 13, 17, 12]},
        143: {left: {has: (x, y) => x <= 13 && y <= 29, go: (x, y, a) => [0, bend(14 - x, 12)(a)], neck: 24}, right: {has: (x, y) => x >= 45 && y <= 31, go: (x, y, a) => [0, bend(x - 44, 13)(a)], neck: 25},
            tail: {has: (x, y) => x >= 34 && x <= 43 && y <= 6, go: (x, y, a) => [bend(7 - y, 6)(a), 0]}, belly: 36},  // Its tail is too small to see, so this is an ear.
        54: {tail: {has: (x, y) => x <= 9 && y >= 28 && y <= 36, go: (x, y, a) => [0, bend(10 - x, 9)(a)]}, belly: 33},
        427: {left: {has: (x, y) => x <= 11 && y <= 26, go: (x, y, a) => [0, bend(12 - x, 11)(a)]}, right: {has: (x, y) => x >= 16 && y <= 25, go: (x, y, a) => [bend(26 - y, 25, 1.2)(a), 0]}, ears: 24},
        446: {left: {has: (x, y) => x <= 16 && y <= 8, go: (x, y, a) => [bend(9 - y, 9)(a), 0]}, right: {has: (x, y) => x >= 17 && y <= 8, go: (x, y, a) => [bend(9 - y, 9)(a), 0]}, head: {has: (x, y) => y < 22, go: (x, y, a) => [0, a], over: true, neck: 19}, ears: 9},
    };
    const JOINTS = ['left', 'right', 'tail', 'flame', 'head', 'fold', 'breath', 'shut'], PAD = 10;
    // One of them with its parts in these positions (whole numbers), drawn once and kept
    function posed(one, pose) {
        const {art} = one, limbs = one.image && LIMBS[one.id] || {}, key = JOINTS.map(name => pose[name] || 0).join();
        if (!/[1-9]/.test(key)) return art;
        one.looks ||= new Map();
        if (one.looks.has(key)) return one.looks.get(key);
        if (one.looks.size > 160) one.looks.clear();
        const w = art.w + PAD * 2, h = art.h + PAD, cells = new Uint8Array(w * h), rim = new Uint8Array(w * h), {fold = 0, breath = 0} = pose;
        const used = JOINTS.filter(name => limbs[name] && pose[name]), belly = limbs.belly ?? round(art.h * 0.62), ears = limbs.ears || 0;
        const put = (x, y, i) => { if (x >= -PAD && x < w - PAD && y >= -PAD && y < h - PAD) { const to = (y + PAD) * w + x + PAD; cells[to] = art.cells[i]; rim[to] = art.rim[i]; } };
        for (let pass = 0; pass < 3; pass += 1) for (let y = 0; y < art.h; y += 1) for (let x = 0; x < art.w; x += 1) {
            let i = y * art.w + x;
            if (!art.cells[i]) continue;
            if (pose.shut && limbs.eye) {  // Asleep: only a line is left of the eye.
                const [x0, y0, x1, y1, fx, fy] = limbs.eye;
                if (x >= x0 && x <= x1 && y >= y0 && y <= y1) i = y === y1 - 2 && x < x1 ? art.cells.indexOf(art.cells.reduce((dark, tone) => (tone && bright(art.colors[tone]) < bright(art.colors[dark || tone]) ? tone : dark || tone), 0)) : fy * art.w + fx;
            }
            let [dx, dy, level, stays] = [0, 0, 1, false];
            for (const name of used) if (limbs[name].has(x, y)) { const [a, b] = limbs[name].go(x, y, pose[name]); dx += a; dy += b; level = limbs[name].over ? 2 : 0; stays ||= y >= limbs[name].neck; }
            if (stays && pass === 1) put(x, y < belly ? y - breath : y, i);
            if (level !== pass) continue;
            if (y < ears) dy += round((ears - y) * fold * 0.15);  // The ears go down.
            if (y < belly) put(x + dx, y + dy - breath, i);
            else { put(x + dx, y + dy, i); for (let up = 1; up <= breath; up += 1) if (y < belly + up) put(x + dx, y + dy - up, i); }
        }
        const look = {...art, w, h, cells, rim};
        one.looks.set(key, look);
        return look;
    }
    // Arms that they raise, to their ears or to a hat: where an arm begins and where its hand goes, and a cell with its color
    const ARMS = {
        54: {skin: [15, 30], hand: [15, 30], from: [[6, 27], [29, 27]], ears: [[7, 12], [28, 12]], brim: [29, 3]},
        446: {skin: [15, 14], hand: [15, 14], from: [[8, 29], [27, 29]], ears: [[8, 13], [27, 13]]},
        cap: {skin: [9, 13], hand: [2, 8], from: [[4, 16], [15, 16]], ears: [[3, 9], [16, 9]], brim: [17, 2], thin: 0.5},
        hair: {skin: [4, 15], hand: [3, 7], from: [[4, 16], [15, 16]], ears: [[4, 8], [15, 8]], brim: [16, 1], thin: 0.5},
    };
    const armsOf = one => ARMS[one.image ? one.id : one.kid];
    const placeOn = (one, x, y) => {  // From a cell of the sprite to one of the picture
        const {w, h} = one.art, up = (h - y) * one.tall;
        return [one.x + one.dx + (one.flip ? w / 2 - x : x - w / 2) * one.wide + one.lean * (1 - y / h), one.foot - one.up - up - (one.pose?.breath || 0)];
    };
    function drawArm(target, one, side, to, k) {
        const arms = armsOf(one);
        if (!arms || k <= 0) return;
        const {art} = one, {W, H, night, light} = S, own = light ? 0.94 : 0.58 + 0.26 * S.light0, [skin, palm] = [arms.skin, arms.hand].map(([x, y]) => art.colors[art.cells[y * art.w + x]] || [200, 150, 90]);
        const ink = pack(blend(night, blend(skin, [30, 14, 40], 0.72), own)), fill = pack(blend(night, skin, own)), hand = pack(blend(night, blend(palm, [255, 255, 255], 0.12), own));
        const a = placeOn(one, ...arms.from[side]), full = placeOn(one, ...to), b = [lerp(a[0], full[0], k), lerp(a[1] + 5, full[1], k)], out = (a[0] < one.x + one.dx ? -1 : 1) * 7 * k, dots = [];
        for (let q = 0; q <= 40; q += 1) { const u = q / 40, v = 1 - u; dots.push([v * v * a[0] + 2 * v * u * ((a[0] + b[0]) / 2 + out) + u * u * b[0], v * v * a[1] + 2 * v * u * ((a[1] + b[1]) / 2) + u * u * b[1], q > 32 ? 2.7 : 2]); }
        [1.1, 0].forEach(more => dots.forEach(([x, y, r], q) => {
            const reach = r + more - (arms.thin || 0);
            for (let dy = -4; dy <= 4; dy += 1) for (let dx = -4; dx <= 4; dx += 1) {
                const [px, py] = [round(x) + dx, round(y) + dy];
                if (dx * dx + dy * dy <= reach * reach && px >= 0 && px < W && py >= 0 && py < H) target[py * W + px] = more ? ink : q > 32 ? hand : fill;
            }
        }));
    }

    async function gather(stage) {
        const {W, H, color} = S;
        let all = await Promise.all(CROWD.map(async one => ({...one, image: await stage.sprite(one.id, {back: true})})));
        if (all.filter(one => one.image).length < 5) {
            const looks = [['type-fighting 60 type-fire', 'type-dark', 'type-water', 'type-ground'], ['type-psychic', 'type-ground 60 type-fire', 'type-fairy 70 white', 'type-psychic'], ['type-water', 'type-ghost 30 black', 'type-electric 80 type-fire', 'type-fighting'], ['type-grass 80 black', 'type-ground', 'type-fire', 'type-dragon 60 white']];
            all = CROWD.map((one, n) => {
                const [cap, hair, shirt, bag] = looks[n % 4].map(color), dark = value => blend(value, [20, 14, 40], 0.34);
                return {...one, kid: ['cap', 'hair', 'cap', 'cap', 'hair'][n % 5], art: drawn(KIDS[[0, 1, 0, 0, 1][n % 5]], {o: color('type-ghost 40 black'), C: cap, L: blend(cap, [255, 255, 255], 0.35), D: dark(cap), W: [246, 244, 238], H: hair, h: dark(hair), S: color('type-ground 40 type-fire 50 white'), s: color('type-ground 50 type-fire 60 type-dark'),
                    T: shirt, V: dark(shirt), B: bag, b: dark(bag), P: color('type-water 50 type-ghost'), p: dark(color('type-water 50 type-ghost'))})};
            });
        }
        all.forEach(one => { if (one.image) one.art = indexed(one.image); });
        all = all.filter(one => one.art);
        const order = [...all].sort((a, b) => a.rank - b.rank), here = new Set();
        let wide = 0;
        for (const one of order) if (wide + one.art.w <= W * 1.04 || here.size < 3) { here.add(one); wide += one.art.w; }
        S.crowd = all.filter(one => here.has(one));
        const gap = (W - wide) / S.crowd.length;
        let x = gap / 2;
        S.crowd.forEach((one, n) => {
            const {w} = one.art;
            Object.assign(one, {n, x: round(x + w / 2), foot: H - 1 - [0, 5, 2, 6, 1, 4][n % 6] - (!one.image ? 5 : one.name === 'heavy' ? -3 : 0), lean: 0, up: 0, tall: 1, wide: 1, dx: 0, pose: null, arms: 0, turned: false, flip: Boolean(one.flip), comes: 640 + 90 * ((n * 5) % 7) + n * 14, away: x + w / 2 < W / 2 ? -1 : 1});
            x += w + gap;
        });
        S.lighter = S.crowd.find(one => one.name === 'lighter') || S.crowd[0];
        S.lighter.comes = 500;  // The answer can come at once, and then the fuse needs its fire.
        S.heavy = S.crowd.find(one => one.name === 'heavy');
        S.wearer = S.crowd.find(one => one.name === 'hat') || S.crowd[S.crowd.length - 1];
        S.rows = [...S.crowd].sort((a, b) => a.foot - b.foot);
    }

    // ---------- Fireworks ----------
    function spark(x, y, heat, hue) {
        [x, y] = [round(x), round(y)];
        if (x < 0 || y < 0 || x >= S.W || y >= S.shore) return;
        const i = y * S.W + x;
        if (S.heat[i] <= heat) { S.heat[i] = heat; S.hue[i] = hue; }
    }
    function streak(x0, y0, x1, y1, heat, hue, thick = 1) {
        const steps = min(40, ceil(max(abs(x1 - x0), abs(y1 - y0), 1)));
        for (let k = 0; k <= steps; k += 1) {
            const [x, y] = [lerp(x0, x1, k / steps), lerp(y0, y1, k / steps)];
            for (let a = 0; a < thick; a += 1) for (let b = 0; b < thick; b += 1) spark(x + a - (thick >> 1), y + b - (thick >> 1), heat, hue);
        }
    }
    // Kinds: 'ball' all around, 'ring', and 'willow', which hangs down for long
    function burst(x, y, hue, {kind = 'ball', count = 70, power = 5.2, second = hue} = {}) {
        for (let n = 0; n < count; n += 1) {
            const turn = n / count * 2 * PI + chance(n + x) * 0.12, deep = kind === 'ring' ? 1 : sqrt(1 - (chance(n * 1.7 + y) * 2 - 1) ** 2 * 0.96);
            const speed = power * deep * (kind === 'ball' && n % 3 === 0 ? 0.62 : 1);
            S.flying.push({x, y, vx: cos(turn) * speed, vy: sin(turn) * speed * (kind === 'ring' ? 0.42 : 1), hue: n % 3 === 0 ? second : hue, life: (kind === 'willow' ? 26 : 19) + floor(chance(n + 0.4) * (kind === 'willow' ? 7 : 9)), age: 0, drag: kind === 'willow' ? 0.9 : 0.86, falls: kind === 'willow' ? 0.13 : 0.07});
        }
        if (S.light) for (let n = 0; n < 16; n += 1) S.papers.push({x: x + (chance(n + x) - 0.5) * 26, y: y + (chance(n + y) - 0.5) * 16, vx: (chance(n + 0.3) - 0.5) * 4, vy: -chance(n + 0.8) * 2.4, tone: ['gift', 'reward', 'type-water', 'type-fire'][n % 4], beat: n * 2.3, age: 0});
    }
    // A small rocket from the town, and what happens at its end
    const send = (x, y, hue, options = {}) => S.ups.push({x: x + (chance(x) - 0.5) * 20, from: S.shore - 8, y, hue, options, age: 0, long: options.quick ? 7 : 15});
    function fly() {
        S.ups = S.ups.filter(one => {
            const last = one.age / one.long;
            one.age += 1;
            const k = one.age / one.long, at = q => [lerp(one.x, one.options.x ?? one.x, q) + sin(q * 9 + one.x) * 1.5 * (1 - q), lerp(one.from, one.y, 1 - (1 - q) ** 2)];
            streak(...at(last), ...at(k), 11, one.options.dud ? HUE.smoke : HUE.gold);
            if (k < 1) return true;
            const [x, y] = at(1);
            S.thrill = 0;
            if (one.options.dud) { for (let n = 0; n < 6; n += 1) S.puffs.push({x: x + (chance(n) - 0.5) * 7, y: y + (chance(n + 0.5) - 0.5) * 5, vx: 0, vy: -0.15, r: 3.5, age: 0, life: 18, back: true}); } else burst(x, y, one.hue, one.options);
            return false;
        });
        S.flying = S.flying.filter(one => {
            const {x, y} = one;
            one.x += one.vx; one.y += one.vy;
            one.vx *= one.drag; one.vy = one.vy * one.drag + one.falls;
            one.age += 1;
            const left = 1 - one.age / one.life;
            if (left <= 0) return false;
            if (left > 0.25 || (one.age + round(one.x)) % 3) streak(x, y, one.x, one.y, round((S.light ? 8 : 6) + 9 * left), one.hue, S.light ? 3 : 1);
            return true;
        });
    }
    // Smoke is one cloud and not many balls: its light side and its shade follow the edge of all of them together.
    function drawSmoke(target, list, limit = S.H, only = null) {
        if (!list.length) return;
        const {W, H, mask, fade, cloud} = S;
        let [left, top, right, bottom] = [W, H, 0, 0];
        for (const {x, y, r, age, life, hot = 0, own = 0} of list) {
            const k = age / life, radius = r * (0.45 + 0.8 * sqrt(k)) * (1 - 0.6 * max(0, k - 0.55)), solid = 255 * clamp(1.9 - k * 1.9), kind = own || (age < hot ? 7 : age < hot * 2.6 ? 4 : 1), [cx, cy] = [round(x), round(y)];
            for (let dy = -ceil(radius); dy <= radius; dy += 1) for (let dx = -ceil(radius); dx <= radius; dx += 1) {
                const [px, py] = [cx + dx, cy + dy];
                if (px < 0 || py < 0 || px >= W || py >= limit || dx * dx + dy * dy > radius * radius) continue;
                const i = py * W + px;
                if (kind > mask[i]) mask[i] = kind;
                if (solid > fade[i]) fade[i] = solid;
                left = min(left, px); right = max(right, px); top = min(top, py); bottom = max(bottom, py);
            }
        }
        for (let y = top; y <= bottom; y += 1) for (let x = left; x <= right; x += 1) {
            const i = y * W + x;
            if (!mask[i] || dither(x, y) > fade[i] / 255 || (only && !only[i])) continue;
            const high = y < 4 || !mask[i - W * 4 - 2] || !mask[i - W * 2 - 3], low = y > H - 5 || !mask[i + W * 4 + 2] || !mask[i + W * 2 + 3];
            target[i] = cloud[mask[i] - 1 + (high ? 0 : low ? 2 : 1)];
        }
        for (let y = top; y <= bottom; y += 1) { mask.fill(0, y * W + left, y * W + right + 1); fade.fill(0, y * W + left, y * W + right + 1); }
    }
    // Water that something throws up: tongues that lean outwards, the largest at both ends
    const TONGUES = [[0, 1, 1.25], [0.07, 0.62, 1], [0.17, 0.4, 0.9], [0.3, 0.22, 0.8], [0.46, 0.13, 0.9], [0.62, 0.18, 0.9], [0.74, 0.27, 0.8], [0.85, 0.48, 0.9], [0.94, 0.74, 1], [1, 0.92, 1.25]];
    function drawSurges(target) {
        const {W, H, tones, dip} = S;
        S.surges = S.surges.filter(one => {
            one.age += 1;
            const k = one.age / one.life;
            if (k >= 1) return false;
            TONGUES.forEach(([at, tall, thick], n) => {
                const late = clamp(k * 1.18 - (n % 3) * 0.05), high = one.high * tall * sin(late ** 0.55 * PI), base = one.x + at * one.wide, side = at * 2 - 1, broad = thick * min(13, one.high * 0.2 + 2) * (1 + k * 0.5);
                for (let y = -3; y < high; y += 1) {
                    const up = max(0, y / high), middle = base + side * (up ** 1.7 * one.high * 0.5 + k * 12), half = broad * (1 - up) ** 0.62 * (0.8 + 0.2 * cos(up * 9 + n));
                    for (let x = -floor(half); x <= half; x += 1) {
                        const px = round(middle + x), py = dip - y;
                        if (px < 0 || px >= W || py < 0 || py >= H || dither(px, py) < k * 2 - 1.05) continue;
                        const edge = half - abs(x) < 1.4 || y > high - 3;
                        target[py * W + px] = tones[edge && up > 0.12 ? 'white' : x * (side < 0 ? 1 : -1) > half * 0.2 ? 'type-water 60 white' : 'type-ice 50 white'];
                    }
                }
            });
            return true;
        });
    }

    // ---------- Drawing the place ----------
    function setPaint() {
        const {light, base, paint, night, flash, light0} = S, a = light ? 0.9 : 0.42 + 0.38 * light0;
        for (let n = 1; n < base.length; n += 1) {
            const away = n >= TONES.hill1 && n <= TONES.far2 ? (light ? 0.45 : 0.32) : 0, own = clamp(a - away);
            const c = blend(night, base[n], own);
            paint[n] = pack(light ? c : blend(c, flash, light0 * 0.2 * own));
        }
        Object.entries(S.lamp).forEach(([name, value]) => { paint[TONES[name]] = value; });
        for (let k = 0; k < GROUPS; k += 1) {
            const on = S.age > 780 + k * 130;
            [paint[WINDOWS + k], paint[WINDOWS + GROUPS + k]] = on ? S.lit : S.unlit;
        }
        const cloud = light ? [[255, 255, 255], [226, 222, 238], [196, 192, 218]] : [blend([176, 166, 205], flash, light0 * 0.5), [122, 112, 160], [80, 74, 118]];
        const purple = S.color(light ? 'gift-glow 60 white' : 'gift 60 type-ghost'), gold = S.color(light ? 'type-electric 60 white' : 'type-electric 60 type-fire');
        S.cloud = [...cloud, blend(purple, [255, 255, 255], 0.45), purple, blend(purple, [40, 20, 80], 0.35), blend(gold, [255, 255, 255], 0.5), gold, blend(gold, [120, 40, 60], 0.35), ...['type-psychic 50 white', 'type-water 50 white'].map(name => S.color(name)).flatMap(c => [blend(c, [255, 255, 255], 0.45), c, blend(c, [90, 60, 140], 0.25)])].map(pack);
    }
    function stampTown(art, x, foot, target, paint = S.paint) {
        const {W, shore} = S, {w, h, cells} = art;
        for (let y = 0; y < h; y += 1) {
            const py = foot - h + y;
            if (py < 0 || py >= shore) continue;
            for (let dx = 0; dx < w; dx += 1) { const px = x + dx, tone = cells[y * w + dx]; if (tone && px >= 0 && px < W) target[py * W + px] = paint[tone]; }
        }
    }
    const lantern = (target, x, y, hue, swing = 0, big = true, limit = S.H) => {  // Paper, with ribs, and a light in it
        const {W, paint} = S, wide = big ? [2, 4, 5, 5, 5, 5, 5, 5, 4, 2] : [1, 2, 2, 1];
        const put = (px, py, tone) => { px = round(px); if (px >= 0 && px < W && py >= 0 && py < limit) target[py * W + px] = paint[tone]; };
        y = round(y);
        if (big) for (let dx = -2; dx <= 2; dx += 1) { put(x + dx, y, TONES.ink); put(x + dx + swing, y + 11, TONES.ink); }
        wide.forEach((half, row) => {
            const skew = swing * row / wide.length;
            for (let dx = -half; dx <= half; dx += 1) put(x + dx + skew, y + 1 + row, TONES[`${hue}${(big ? hypot(dx + 0.8, (row - 4.5) * 0.8) < 3.4 && row % 2 : abs(dx) < 1 && row > 0 && row < 3) ? '+' : '*'}`]);
            if (big) { put(x - half - 1 + skew, y + 1 + row, TONES.ink); put(x + half + 1 + skew, y + 1 + row, TONES.ink); }
        });
        if (big) { put(x + swing, y + 12, TONES.gold); put(x + swing * 1.2, y + 13, TONES.gold); put(x + swing * 1.3, y + 14, TONES.gold); }
    };

    function drawPlace() {
        const {W, shore, light, heat, hue, ramps} = S, cells = S.back.cells;
        setPaint();
        // The sky: rings of light around the middle, and rays
        const levels = new Uint8Array(256), rays = new Uint8Array(1024);
        for (let d = 0; d < 256; d += 1) {
            const at = d / 255;
            let level = S.glow > 0 ? clamp(ceil((S.glow - at) * 5), 0, 4) : 0;
            if (S.ring && abs(at - S.ring) < 0.035) level += 2;
            levels[d] = level;
        }
        if (S.rays > 0) for (let a = 0; a < 1024; a += 1) rays[a] = (a / 1024 * 22 + S.rayTurn) % 1 < 0.5 ? 1 : 0;
        const end = W * shore, rayEnd = S.rays * 255, rayStart = S.gap * 255;
        for (let i = 0; i < end; i += 1) {
            const d = S.far[i];
            let level = levels[d];
            if (d < rayEnd && d >= rayStart && rays[S.turn[i]]) level += 2;
            cells[i] = S.skies[level * 16 + S.band[i]];
        }
        drawStars(cells, levels);
        if (!light) drawMoon(cells);
        // What burns or smokes in it, a little colder in every picture
        const slow = light && !S.cools ? 3 : 1, colder = S.cools > 1 ? 2 : 1;
        for (let i = 0; i < end; i += 1) {
            const h = heat[i];
            if (!h) continue;
            if (h > 4 || BAYER[(floor(i / W) & 3) * 4 + (i % W & 3)] < h / 5) cells[i] = ramps[hue[i] * 16 + h];
            if (!S.over && (S.n % slow === 0 || h > 13)) heat[i] = max(0, h - colder);
        }
    }
    function drawStars(cells, levels, open = null) {
        const {W, clock, ramps} = S, tones = [13, 8, 5].map(heat => ramps[HUE.blue * 16 + heat]);
        S.stars.forEach(({x, y, big, beat}) => {
            const i = y * W + x, on = (floor(clock / 90) + beat) % 60;
            if ((levels && levels[S.far[i]] > 1) || (open && !open[i])) return;
            cells[i] = tones[big || on < 5 ? 0 : 1];
            if (big && on < 16) [1, -1, W, -W].forEach(step => { if (i + step > 0 && (!open || open[i + step])) cells[i + step] = tones[2]; });
        });
    }
    function drawMoon(cells) {
        const {W} = S, [cx, cy, r] = [round(W * 0.65), W < 300 ? 22 : 40, 11];
        const [face, edge] = ['type-electric 24 white', 'type-ground 60 type-fairy'].map(name => S.moon?.[name] || ((S.moon ||= {})[name] = pack(S.color(name))));
        for (let y = -r; y <= r; y += 1) for (let x = -r; x <= r; x += 1) if (hypot(x, y) < r && hypot(x + 5, y + 3) > r * 0.86 && cx + x < W) cells[(cy + y) * W + cx + x] = hypot(x + 5, y + 3) < r * 0.98 ? edge : face;
    }
    function drawTown() {
        drawGround(S.back.cells);
        drawStrings(S.back.cells);
    }
    const postHigh = () => round(34 * S.stage.ease.back(part(S.age, 700, 1000)));
    function drawGround(cells) {
        const {W, shore, age, paint} = S;
        const rises = S.stage.ease.out3(part(age, 160, 700));
        for (let x = 0; x < W; x += 1) {
            for (let y = max(0, shore - round((shore - S.ridge[x]) * rises)), top = y; y < shore; y += 1) cells[y * W + x] = paint[y < top + 1 ? TONES.hill1 : TONES.far2];
            for (let y = max(0, shore - round((shore - S.ridge2[x]) * rises)), top = y; y < shore; y += 1) cells[y * W + x] = paint[y < top + 2 && dither(x, y) > 0.4 ? TONES.hill1 : TONES.hill2];
        }
        S.town.forEach(one => {
            const k = part(age, one.up, one.up + 330);
            if (k <= 0) return;
            const up = S.stage.ease.back(k), hop = S.hop ? S.hop(one.middle) : 0;
            stampTown(one.art, one.x + (S.shake ? round(sin(one.n * 9 + S.n * 2) * S.shake) : 0), one.foot + round((1 - up) * one.art.h) - round(hop), cells);
        });
        // The quay
        for (let x = 0; x < W; x += 1) for (let y = max(shore - 7, shore - round(rises * 7)); y < shore; y += 1) {
            const row = y - shore + 7, stone = (x + (row > 3 ? 5 : 0)) % 11;
            cells[y * W + x] = paint[row === 0 ? TONES.stone1 : row === 1 ? TONES.stone2 : stone === 0 || row === 4 ? TONES.ink : row > 5 ? TONES.stone3 : x % 11 < 5 ? TONES.stone2 : TONES.stone3];
        }
        S.posts.forEach(x => { for (let y = 0, high = postHigh(); y < high; y += 1) { if (x >= 0 && x < W) cells[(shore - 7 - y) * W + x] = paint[TONES.wood1]; if (x + 1 < W && x >= -1) cells[(shore - 7 - y) * W + x + 1] = paint[TONES.ink]; } });
    }
    function drawStrings(cells) {
        const {W, shore, age, clock, paint} = S, wind = S.wind || (() => 0), high = postHigh();
        // Lanterns between the posts
        const lit = part(age, 900, 1300);
        S.posts.forEach((x, n) => {
            const to = S.posts[n + 1];
            if (to === undefined || !lit) return;
            const air = wind(x + 30), sway = sin(clock / 700 + n) * 0.8 + S.wave * 5 * sin(S.n * 0.7 + n);
            for (let px = x + 1; px < min(W, x + (to - x) * lit); px += 1) {
                const k = (px - x) / (to - x), y = round(shore - 7 - high + 2 + 13 * 4 * k * (1 - k) - abs(sway) - 3 * air * 4 * k * (1 - k));
                if (px < 0) continue;
                cells[y * W + px] = paint[TONES.ink];
                if ((px - x) % 10 === 5) lantern(cells, px, y, ['red', 'gold', 'gift'][floor((px - x) / 10) % 3], round(sway * 0.4 + air * 1.7), false);
            }
        });
        drawSmoke(cells, S.puffs.filter(one => one.back), shore);  // It stands before the town, and the river mirrors it.
        // Those in the corners
        S.strings.forEach(({side, wide, high, lamps}) => {
            const down = S.stage.ease.back(part(age, 520 + side * 120, 980 + side * 120));
            if (down <= 0) return;
            const line = k => high * (1 - k) ** 1.5 + 9 * sin(k * PI) - (1 - down) * (high + 34) + sin(clock / 900 + side + k * 3) * 1.2 - S.wave * 9 * sin(k * PI) - 5 * wind(side ? W : 0) * sin(k * PI);
            const across = k => (side ? S.W - k * wide : k * wide);
            for (let k = 0; k <= 1; k += 0.5 / wide) { const [x, y] = [round(across(k)), round(line(k))]; if (y >= 0 && x >= 0 && x < W) cells[y * W + x] = paint[TONES.ink]; }
            lamps.forEach(({at, hue, beat}) => {
                const swing = sin(clock / 520 + beat) * 1.3 + S.wave * 9 * sin(S.n * 0.55 + beat * 0.3) * (side ? 1 : -1) + 5 * wind(across(at)) * (1 + 0.3 * sin(clock / 210 + beat));
                lantern(cells, round(across(at)), line(at) + 1, hue, round(swing), true, shore);
            });
        });
    }
    // The river mirrors all of it, close to the shore as it is, and further away more and more of the sky.
    function drawRiver() {
        const {W, H, shore, clock, light, water, glint} = S, cells = S.back.cells, floods = S.stage.ease.out(part(S.age, 60, 520));
        const half = (water >>> 1) & 0x7f7f7f, top = H - round((H - shore) * floods), size = H - 12 - shore, deep = max(0, shore - size);
        for (let y = max(shore, top); y < H; y += 1) {
            const d = y - shore, from = max(0, shore - 1 - floor(d + deep * (d / size) ** 2.1));
            const amp = 0.3 + d * 0.035 + S.wave * 3, off = sin(d * 2.3 + clock / 210) * amp + sin(d * 0.37 - clock / 410) * amp * 0.7;
            const line = (d * 7) % 5 === 0 || d < 2, gleam = 0.5 + 0.5 * sin(d * 1.9);
            for (let x = 0, i = y * W, back = from * W; x < W; x += 1, i += 1) {
                const sx = clamp(round(x + off), 0, W - 1), c = cells[back + sx];
                let out = ((c >>> 1) & 0x7f7f7f) + half;
                if (!light) out = (((out >>> 1) & 0x7f7f7f) + ((c >>> 1) & 0x7f7f7f));  // Three parts of the picture, one of the water
                cells[i] = (0xff000000 | out) >>> 0;
                if (line && sin(x * 0.11 + d * 2.3 + clock / 900) + sin(x * 0.047 - d + clock / 1300) > 1.35 + gleam * 0.3) cells[i] = d < 2 ? glint : (0xff000000 | (((out >>> 1) & 0x7f7f7f) + ((glint >>> 1) & 0x7f7f7f))) >>> 0;
            }
        }
        if (floods < 1) return;
        const here = part(S.age, 1000, 1400);
        S.boats.slice(0, ceil(here * S.boats.length)).forEach(({x, y, hue, beat}) => {  // Lights that somebody has put on the water
            const [cx, cy] = [round((x + clock / 420 + 20) % (W + 40) - 20), round(y + sin(clock / 480 + beat) * 1.2 + S.wave * 4 * sin(S.n * 0.8 + beat))];
            const put = (dx, dy, tone) => { const px = cx + dx, py = cy + dy; if (px >= 0 && px < W && py >= shore && py < H) cells[py * W + px] = S.paint[TONES[tone]]; };
            for (let dy = 0; dy < 7; dy += 1) for (let dx = -3; dx <= 3; dx += 1) put(dx, dy - 7, abs(dx) === 3 || dy === 0 ? 'ink' : abs(dx) < 2 && dy > 1 && dy < 6 ? `${hue}+` : `${hue}*`);
            for (let dx = -5; dx <= 5; dx += 1) put(dx, 0, 'wood1');
            for (let dx = -4; dx <= 4; dx += 1) put(dx, 1, 'ink');
            for (let dy = 3; dy < 11; dy += 2) for (let dx = -3 + (dy >> 2); dx <= 3 - (dy >> 2); dx += 1) put(dx + round(sin(dy + clock / 200)), dy, `${hue}*`);
        });
    }

    // ---------- The bank with the crowd, in front ----------
    function drawMember(target, one) {
        const {W, H, light, light0, night, flash} = S, art = one.pose ? posed(one, one.pose) : one.art, tall = max(2, round(art.h * one.tall)), wide = max(2, round(art.w * one.wide));
        const own = light ? 0.94 : 0.58 + 0.26 * light0, edge = light ? 0.1 : 0.16 + 0.5 * light0;
        if (art.lut.light !== light0) {
            art.lut.light = light0;
            for (let n = 1; n < art.colors.length; n += 1) {
                const c = blend(night, art.colors[n], own);
                art.lut[n] = pack(c);
                art.lit[n] = pack(blend(c, flash, edge));
            }
        }
        const left = round(one.x + one.dx - wide / 2), top = round(one.foot - one.up) - tall;
        for (let y = 0; y < tall; y += 1) {
            const py = top + y;
            if (py < 0 || py >= H) continue;
            const row = floor(y / tall * art.h) * art.w, skew = round(one.lean * (1 - y / tall));
            for (let x = 0; x < wide; x += 1) {
                const px = left + x + skew;
                if (px < 0 || px >= W) continue;
                const sx = floor((x + 0.5) / wide * art.w), i = row + (one.flip !== one.turned ? art.w - 1 - sx : sx), tone = art.cells[i];
                if (tone) target[py * W + px] = art.rim[i] ? art.lit[tone] : art.lut[tone];
            }
        }
    }
    function stamp(target, art, cx, top, limit = S.H, slant = 0) {
        const {W, night, light} = S, own = light ? 1 : 0.72 + 0.2 * S.light0, left = round(cx - art.w / 2);
        const lut = art.colors.map(color => pack(blend(night, color, own)));
        for (let y = 0; y < art.h; y += 1) for (let x = 0; x < art.w; x += 1) {
            const tone = art.cells[y * art.w + x], px = left + x, py = round(top) + y + (slant ? round((x / art.w - 0.5) * 2 * slant) : 0);
            if (tone && px >= 0 && px < W && py >= 0 && py < limit) target[py * W + px] = lut[tone];
        }
    }
    function drawBank(target) {
        const {W, H, bank, age, paint} = S, up = S.stage.ease.out(part(age, 260, 760));
        for (let x = 0; x < W; x += 1) {
            const top = round(bank + 4 * sin(x / 47 + 2) + 2 * sin(x / 13) + (1 - up) * 40), blade = chance(floor(x / 2) + 0.3) > 0.55 ? round(chance(x) * 4) : 0;
            for (let y = max(0, top - blade); y < H; y += 1) {
                const deep = y - top;
                target[y * W + x] = paint[deep < 1 ? TONES.leaf1 : deep < 4 + dither(x, y) * 4 ? TONES.leaf2 : TONES.leaf3];
            }
        }
        S.litter.slice(0, S.fallen).forEach(({x, y, tone, wide}) => { for (let a = 0; a < wide; a += 1) for (let b = 0; b < 4 - wide; b += 1) if (x + a < W && y + b < H) target[(y + b) * W + x + a] = S.tones[tone]; });
    }
    function drawBlades(target) {  // Grass in front of their feet
        const {W, H, age, paint} = S, up = S.stage.ease.out(part(age, 260, 760)), wind = S.wind || (() => 0);
        for (let x = 0; x < W; x += 1) if (chance(x + 0.77) > 0.62) {
            const air = wind(x) * 2.6;
            for (let y = H - 1 - floor(chance(x) * 6); y < H; y += 1) {
                const px = x + round(air * (H - y) / 6);
                if (y + (1 - up) * 30 < H && px >= 0 && px < W) target[y * W + px] = paint[chance(x + 0.2) > 0.5 ? TONES.leaf2 : TONES.leaf3];
            }
        }
    }
    function drawNear(target) {
        const {W, age} = S;
        drawBank(target);
        S.rows.forEach(one => {
            const here = part(age, one.comes, one.comes + 520);
            if (here <= 0) return;
            one.dx += one.away * (1 - here) * (one.away < 0 ? one.x + 40 : W - one.x + 40);
            const hop = here < 1 ? abs(sin(here * PI * 3)) * 9 : 0;
            one.up += hop;
            drawMember(target, one);
            one.up -= hop;
            if (one.arms) coverEars(target, one);
            if (S.hat && one === S.wearer) stamp(target, S.lidArt, one.x + one.lean + (one.flip ? 3 : -3), hatTop(one));
        });
        drawBlades(target);
    }
    const coverEars = (target, one) => { const arms = armsOf(one); if (arms) [0, 1].forEach(side => drawArm(target, one, side, arms.ears[side], one.arms)); };
    // Where everybody looks, and how they feel
    function act(mood) {
        S.crowd.forEach(one => {
            const slow = one.name === 'slow', look = S.look && !slow ? clamp((S.look.x - one.x) / S.W * 14, -4, 4) * (S.look.weight ?? 1) : 0;
            one.lean += (look - one.lean) * 0.22;
            if (abs(one.lean) < 0.3 && !look) one.lean = 0;
            const {up = 0, tall = 1, wide = 1, lean = 0, dx = 0, pose = null, arms = 0, turned = false} = mood ? mood(one) : {};
            Object.assign(one, {up, tall, wide, turned, dx, pose, arms});
            one.lean += lean;
        });
    }

    // ---------- Everything that moves by itself ----------
    function step() {
        const {drops, puffs, papers} = S;
        fly();
        S.drops = drops.filter(one => { one.x += one.vx; one.y += one.vy; one.vy += 0.42; one.age = (one.age || 0) + 1; return one.y < (one.end ?? S.H) && one.age < 60; });
        S.puffs = puffs.filter(one => { one.x += one.vx; one.y += one.vy; one.vx *= 0.9; one.vy *= 0.94; one.age += 1; return one.age < one.life; });
        S.papers = papers.filter(one => { one.x += one.vx + sin(one.age * 0.2 + one.beat) * 0.6; one.y += one.vy; one.vx *= 0.92; one.vy = min(1.1, one.vy + 0.09); one.age += 1; return one.y < S.shore + 20 && one.age < 110; });
    }
    function drawLoose(target) {
        const {W, H, tones, cell} = S, {x: left, y: top, w, h} = S.stage.box;
        const dot = (x, y, tone) => {  // Once there are words in the pop-up, all of this falls behind it.
            if (x < 0 || x >= W || y < 0 || y >= H) return;
            const over = S.words && x * cell >= left - cell && x * cell < left + w && y * cell >= top - cell && y * cell < top + h;
            (over ? S.back.cells : target)[y * W + x] = tones[tone];
        };
        S.drops.forEach(({x, y, vx, vy, tone, size = 1, tail}) => { if (tail) for (let k = 1; k < 4; k += 1) dot(round(x - vx * k * 0.3), round(y - vy * k * 0.3), 'type-fire'); for (let a = 0; a < size; a += 1) for (let b = 0; b < size; b += 1) dot(round(x) + a, round(y) + b, tone); });
        S.papers.forEach(({x, y, tone, age, beat}) => {
            const left = S.words ? clamp((T.words + 300 + chance(beat * 1.7) * 1300 - S.t) / 60, 0, 3) : 3, flat = abs(sin(age * 0.3 + beat)) * left;  // The last scraps are gone before the end.
            for (let a = 0; a < left; a += 1) for (let b = 0; b < flat; b += 1) dot(round(x) + a, round(y) + b, tone);
        });
    }
    function begin(pace = 1) {
        S.n += 1;
        S.age += TICK * pace;
        S.clock += TICK;
        S.hop = null;
        S.wave *= 0.9;
        if (S.wave < 0.03) S.wave = 0;
        S.front.cells.fill(0);
    }
    function show() {
        const {stage, W, shore, age} = S, cells = S.back.cells;
        if (age < 620) {  // The night comes down over the page.
            const k = age / 560 * (S.H + 60);
            for (let y = 0, i = 0; y < S.H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
                const line = k - 26 * abs(sin(x / 19 + 1)) - 12 * sin(x / 7) ** 2 - y;
                if (y < shore && line < 30 && line / 30 < dither(x, y) && cells[i] !== 0) cells[i] = 0;
            }
            if (age < 520) for (let i = shore * W; i < S.H * W; i += 1) if (floor(i / W) < S.H - (S.H - shore) * stage.ease.out(part(age, 60, 520))) cells[i] = 0;
        }
        stage.back.putImageData(S.back.image, 0, 0);
        stage.front.putImageData(S.front.image, 0, 0);
    }
    function sinkPage() {
        const {stage, age} = S;
        if (age < 900) stage.set(stage.dom.page, {transform: `translateY(${round(stage.ease.in(part(age, 0, 700)) * 60) * S.cell}px)`});
    }

    // ---------- While the server answers ----------
    const TESTS = [{x: 0.12, y: 0.3, hue: 'gold'}, {x: 0.86, y: 0.24, hue: 'purple', kind: 'ring', count: 46}, {x: 0.2, y: 0.2, dud: true}, {x: 0.9, y: 0.36, hue: 'pink'}, {x: 0.08, y: 0.22, hue: 'purple', second: 'gold'}, {x: 0.8, y: 0.2, hue: 'gold', kind: 'willow', count: 54}];
    function wait() {
        begin();
        const {W, shore, n} = S, every = 27, at = n - 18;
        if (at >= 0 && at % every === 0) {
            const one = TESTS[at / every % TESTS.length], narrow = W < 300;
            S.look = {x: one.x * W, weight: 1, until: n + 34};
            send(one.x * W, (narrow ? one.y * 0.7 : one.y) * shore + 8, HUE[one.hue], {...one, x: one.x * W, second: HUE[one.second || one.hue], power: narrow ? 3.6 : 5.6, count: one.count || 80});
        }
        if (S.look && n > S.look.until) S.look = null;
        step();
        act();
        drawPlace(); drawTown(); drawRiver();
        drawNear(S.front.cells); drawLoose(S.front.cells);
        sinkPage();
        show();
        // The present, in the place of the page's own. It hops when something goes off.
        const {stage, sharp} = S, {present, art} = stage, k = S.thrill / 9, hop = k < 1 ? 9 * hump(k, 0, 0.75) : 0, high = round(66 * (k < 1 ? 1 + 0.05 * hump(k, 0, 0.75) - 0.12 * hump(k, 0.75, 1) : 1)), top = round(present.y + 66 - high - hop);
        S.thrill += 1;
        stage.set(stage.dom.present, {opacity: 0});
        sharp.drawImage(art.inside, present.x, top, 80, high); sharp.drawImage(art.front, present.x, top, 80, high); sharp.drawImage(art.lid, present.x, top - round(hop * 0.4), 80, high);
    }

    // ---------- The gift ----------
    function prepare() {
        const {stage, W, shore, light, color, cell} = S, {mon, art, box, present} = stage;
        S.px = {cx: present.x + 40, mouth: stage.rim};
        S.mid = {x: S.px.cx / cell, mouth: stage.rim / cell};
        // The rocket fills the room between the present and the floor of the pop-up.
        const long = clamp(floor((box.y + box.h - present.y - 66) / cell) - 13, 26, 64), wide = 44, rocket = grid(wide, long + 30);
        const tone = {o: color('type-ghost 40 black'), p1: color('gift 60 white'), p2: color(light ? 'gift-glow 60 gift' : 'gift'), p3: color('gift 60 type-ghost 80 black'), g1: color('type-electric 50 white'), g2: color('type-electric 70 type-fire'), g3: color('type-fire 70 type-dark'), w1: color('type-ground 80 white'), w2: color('type-dark'), s1: color('type-steel'), s2: color('type-steel 50 type-ghost')};
        const names = Object.keys(tone), put = (x, y, name) => { if (x >= 0 && x < wide && y >= 0 && y < long + 30) rocket.cells[floor(y) * wide + floor(x)] = names.indexOf(name) + 1; };
        for (let y = 6; y < long + 28; y += 1) { put(31, y, 'w1'); put(32, y, 'w1'); put(33, y, 'w2'); }
        for (let y = 0; y < long; y += 1) for (let x = 0; x < 24; x += 1) {
            const across = x < 4 ? 1 : x > 16 ? 3 : 2, metal = y < 4 || y > long - 6, stripe = floor((x * 0.9 + y + 40) / 8) % 2;
            put(10 + x, y, `${metal || stripe ? 'g' : 'p'}${x === 5 || x === 6 ? 1 : across}`);
        }
        for (let y = 0; y < 20; y += 1) for (let x = 0; x < 2 + y * 0.42; x += 1) { put(9 - x, long - 20 + y, x < 2 ? 'p1' : 'p2'); put(34 + x, long - 20 + y, 'p3'); }
        for (let y = 0; y < 5; y += 1) for (let x = 0; x < 14 + y; x += 1) put(15 - y / 2 + x, long + y, x > 9 ? 's2' : 's1');
        const before = rocket.cells.slice();
        for (let y = 0; y < long + 30; y += 1) for (let x = 0; x < wide; x += 1) if (!before[y * wide + x] && [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => before[(y + dy) * wide + x + dx] && x + dx >= 0 && x + dx < wide)) put(x, y, 'o');
        const picture = stage.canvas(wide, long + 30), g = stage.context(picture);
        rocket.cells.forEach((value, i) => { if (value) { g.fillStyle = `rgb(${tone[names[value - 1]].join()})`; g.fillRect(i % wide, floor(i / wide), 1, 1); } });
        S.rocket = {picture, long, wide};
        // With the present on top, in one picture
        const ship = stage.canvas(100, 66 + (long + 30) * cell), s = stage.context(ship);
        s.drawImage(picture, 50 - wide / 2 * cell, 66, wide * cell, (long + 30) * cell);
        [art.inside, art.front, art.lid].forEach(image => s.drawImage(image, 10, 0));
        S.ship = ship;

        // The picture in the sky: one spark for each pixel
        const cut = indexed(mon.image), {w, h} = cut, room = shore + 14;  // Its feet stand behind the houses, and its head stays in the window.
        const size = clamp(floor(min((W + (W < 300 ? 14 : -20)) / w, room / h)), 1, 8);
        const count = cut.cells.reduce((sum, value) => sum + (value ? 1 : 0), 0), sparks = {count, size, w, h};
        ['x', 'y', 'dx', 'dy', 'leave', 'flight', 'shown', 'goes', 'pours', 'px', 'py'].forEach(name => { sparks[name] = new Float32Array(count); });
        ['low', 'mid', 'high'].forEach(name => { sparks[name] = new Uint32Array(count); });
        ['edge', 'hue', 'beat', 'deep'].forEach(name => { sparks[name] = new Uint8Array(count); });
        // How far each cell lies inside the outline
        const deep = new Uint8Array(w * h).fill(255);
        for (let level = 0, front = []; level < 40; level += 1) {
            const next = [];
            if (!level) { for (let i = 0; i < w * h; i += 1) if (cut.cells[i]) { const x = i % w, y = floor(i / w); if (!x || !y || x === w - 1 || !cut.cells[i - 1] || !cut.cells[i + 1] || !cut.cells[i - w] || (y < h - 1 && !cut.cells[i + w])) { deep[i] = 0; next.push(i); } } } else {
                front.forEach(i => [i - 1, i + 1, i - w, i + w].forEach(j => { if (j >= 0 && j < w * h && cut.cells[j] && deep[j] === 255) { deep[j] = level; next.push(j); } }));
            }
            if (!next.length) break;
            front = next;
        }
        S.foot = min(shore + 18, round(shore * 0.5 + h * size / 2 + 16));
        S.leap = clamp(S.foot - h * size - 1, 3, 26);  // As high as it can hop
        const [violet, back] = [color('gift 66 type-ghost'), color('gift 30 type-water 40 bg-dark')], arms = 170;
        const solid = (x, y) => x >= 0 && y >= 0 && x < w && y < h && cut.cells[y * w + x];
        let n = 0;
        const order = [];
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) if (solid(x, y)) order.push([x, y]);
        const top = hypot(W / 2, shore) * 1.12;
        order.forEach(([x, y]) => {
            const edge = !solid(x - 1, y) || !solid(x + 1, y) || !solid(x, y - 1) || !solid(x, y + 1);
            let own = cut.colors[cut.cells[y * w + x]];
            const lum = bright(own);
            if (!light) {  // Black can't shine. The outline becomes purple light, and dark places a deep violet.
                if (edge) own = blend(own, S.color('gift 80 white'), clamp(1.05 - lum * 1.6));
                else if (lum < 0.3) own = blend(own, violet, 0.62 * (1 - lum / 0.3) + 0.12);
            }
            sparks.x[n] = x - w / 2; sparks.y[n] = y - h;
            sparks.edge[n] = edge ? 1 : 0; sparks.deep[n] = min(15, deep[y * w + x]);
            sparks.low[n] = pack(blend(own, light ? [255, 255, 255] : back, light ? 0.2 : 0.2)); sparks.mid[n] = pack(own); sparks.high[n] = pack(blend(own, [255, 255, 255], light ? 0.4 : 0.5));
            const lots = [0.1, 0.3, 0.6, 0.8].map(shift => chance(n * 0.713 + shift)), arm = floor(lots[0] * arms), tilt = chance(arm + 0.5) * 2 - 1, turn = arm / arms * 2 * PI + (lots[1] - 0.5) * 0.02, zone = [1, 1, 0.74, 1, 0.46][arm % 5];
            const reach = top * zone * sqrt(1 - tilt * tilt * 0.8) * (0.3 + 0.7 * sqrt(lots[2]));
            sparks.dx[n] = cos(turn) * reach; sparks.dy[n] = sin(turn) * reach;
            sparks.hue[n] = [HUE.gold, HUE.gold, HUE.purple, HUE.gold, HUE.pink][arm % 5];
            const middle = hypot((x - w / 2) / w, (y - h / 2) / h);
            sparks.leave[n] = T.gather + (edge ? 0 : 150) + lots[3] * 150 + middle * 60;
            sparks.flight[n] = min(T.whole - sparks.leave[n], 400 + lots[1] * 60);
            sparks.shown[n] = T.reveal + ((1 - y / h) * 0.8 + x / w * 0.2) * 300 + lots[2] ** 2 * 130;  // It catches fire from its feet up, each spark a little earlier or later.
            sparks.beat[n] = lots[1] * 255;
            // Its feet melt first, so its face is the last of it in the sky.
            sparks.goes[n] = T.pour + (1 - y / h) * 420 + lots[0] * 160;
            sparks.pours[n] = 560 + lots[2] * 100;
            n += 1;
        });
        S.sparks = sparks;
// Its shape while it is only a glow: from its outline inwards
const dusk = light ? ['gift-glow 66 white', 'gift-glow 26 white'] : ['gift 72 bg-dark', 'gift 30 type-water 34 bg-dark'];
        S.dusk = Array.from({length: 8}, (_, n) => pack(blend(color(dusk[0]), color(dusk[1]), n / 7)));

        // The rope, from the nozzle down to the one who lights it
        const {lighter} = S, tip = lighter.image ? [lighter.x - lighter.art.w / 2 + 4, lighter.foot - lighter.art.h + 10] : [lighter.x - 11, lighter.foot - 16];
        const nozzle = [S.mid.x, (present.y + 66) / cell + long + 4];
        S.rope = Array.from({length: 61}, (_, k) => {
            const u = k / 60, v = 1 - u, side = tip[0] < nozzle[0] ? -1 : 1, points = [tip, [tip[0] - 4, tip[1] - 26], [nozzle[0] + side * 26, (box.y + box.h) / cell + 10], nozzle];
            return [0, 1].map(axis => v * v * v * points[0][axis] + 3 * v * v * u * points[1][axis] + 3 * v * u * u * points[2][axis] + u * u * u * points[3][axis]);
        });
    }

    // How far the rope has burnt: it catches fire, nearly goes out, and then it is in a hurry.
    const burnt = t => 0.3 * part(t, T.lights, T.dims) + 0.05 * part(t, T.dims, T.flares) + 0.65 * part(t, T.flares, T.burnt) ** 1.3;
    function drawFlame(t, px, py, dot) {
        const {n, light} = S, weak = t > T.dims && t < T.flares, wild = part(t, T.flares, T.flares + 60), bang = hump(t, T.flares, T.flares + 170);
        S.look = {x: px, weight: weak ? 2.6 : wild ? -1.6 : 1.6};  // First they want to see it, and then they don't.
        if (weak) {  // Only an ember, and a thread of smoke
            for (let a = -1; a <= 1; a += 1) for (let b = -1; b <= 1; b += 1) if (abs(a) + abs(b) < 2) dot(px + a, py + b, a || b ? 'type-fire' : n % 4 < 2 ? 'type-electric 70 white' : 'type-fire');
            S.puffs.push({x: px + sin(n * 0.9) * 1.5, y: py - 3, vx: 0.2, vy: -0.9, r: 2.2 + chance(n), age: 0, life: 11});
            return;
        }
        const big = round(5 + wild * 2 + n % 2 * 2 + bang * 7), glow = big + 6;
        for (let a = -glow; a <= glow; a += 1) for (let b = -glow; b <= glow; b += 1) {  // The light around it
            const far = hypot(a, b) / glow;
            if (far < 1 && dither(round(px + a), round(py + b)) < (1 - far) * 0.55) dot(px + a, py + b, light ? 'type-electric 70 white' : 'type-fire');
        }
        for (let a = -big; a <= big; a += 1) for (let b = -big; b <= big; b += 1) {  // A star that turns with every picture
            const near = n % 4 < 2 ? abs(a) + abs(b) : 1.3 * max(abs(a), abs(b)) + abs(abs(a) - abs(b)) * 0.8, arm = a === 0 || b === 0 || (big > 7 && abs(a) === abs(b));
            if (near < 4 + wild * 2 + bang * 4 || (arm && near <= big * 1.2)) dot(px + a, py + b, near < 3 + wild * 1.5 + bang * 3 || (arm && near < big * 0.6) ? 'white' : 'type-electric 70 white');
        }
        // It spits. What it spits flies in an arc and goes out on the water.
        const count = bang && !S.spat ? 34 : wild ? 5 : 2;
        if (bang) S.spat = true;
        for (let k = 0; k < count; k += 1) { const turn = -PI * (0.08 + 0.84 * chance(n * 3 + k * 1.7)), speed = (count > 9 ? 5 : 1.8) + 3.8 * chance(n + k * 2.3); S.drops.push({x: px, y: py, tail: true, vx: cos(turn) * speed, vy: sin(turn) * speed, tone: ['type-electric 70 white', 'type-fire', 'white'][k % 3], size: k % 4 ? 1 : 2, end: min(S.H - 6, py + 20 + 30 * chance(k + n))}); }
    }
    // Two eyes in the dark of the present. They follow the flame, look around when it seems to be over, and then they see it.
    function drawEyes(t, cx, rim, up, side) {
        const {sharp, n} = S, scared = t > T.flares, blink = t > T.dims + 40 && t < T.dims + 90, css = name => `rgb(${S.color(name).join()})`, high = scared ? 9 : blink ? 1 : 7, top = round(rim - 21 * up + (scared ? -2 : 3));
        const look = scared ? [clamp(side, -1, 1) * 2, 3] : t < T.dims ? [clamp(side, -1, 1) * 2, 4] : [n % 8 < 4 ? -2 : 2, 1];
        sharp.fillStyle = css('type-ghost 30 black'); sharp.fillRect(round(cx) - 31, round(rim - 22 * up), 62, round(24 * up));
        [-1, 1].forEach(which => {
            const x = round(cx) + which * 12 - 6;
            sharp.fillStyle = 'white';
            for (let row = 0; row < high; row += 1) { const inset = high > 2 && (row === 0 || row === high - 1) ? 2 : 0; sharp.fillRect(x + inset, top + row * 2 + (blink ? 7 : 0), 12 - inset * 2, 2); }
            if (blink) return;
            const wide = scared ? 4 : 6;
            sharp.fillStyle = css('type-ghost 40 black'); sharp.fillRect(x + 6 - wide / 2 + look[0], top + 4 + look[1], wide, scared ? 6 : 8);
            if (!scared) { sharp.fillStyle = 'white'; sharp.fillRect(x + 4 + look[0], top + 4 + look[1], 2, 2); }
        });
    }
    // The present on its rocket
    function drawRocket(t) {
        const {stage, sharp, rocket, cell, n} = S, {present, art, ease, box} = stage, floorY = present.y + 66, front = S.front.cells;
        if (t < T.launch) {
            // The rocket shoots up under the present, which hops.
            const up = ease.back(part(t, T.rocket, T.rocket + 230)), hop = 38 * hump(t, T.rocket + 130, T.rocket + 430) + 8 * hump(t, T.rocket + 430, T.rocket + 560);
            const nerves = part(t, T.flares, T.burnt), shakes = t > T.lights ? round(sin(n * 2.4) * (0.7 + nerves * 3)) : 0, crouch = smooth(part(t, T.burnt, T.launch - 40)) * 12, start = hump(t, T.flares, T.flares + 190);
            const squash = 1 + 0.16 * hump(t, T.rocket + 400, T.rocket + 560) + crouch / 90 - 0.1 * start, base = floorY + crouch;
            // Somebody looks out from under the lid, for what smells like this.
            const peep = ease.back(part(t, T.lights + 20, T.lights + 130)) * (1 - part(t, T.flares + 130, T.flares + 190)), lid = max(0, 16 * hump(t, T.rocket + 160, T.rocket + 520), 21 * peep + 12 * start, nerves > 0.7 && n % 4 < 2 ? 4 : 0);
            if (up > 0) {
                sharp.save();
                sharp.beginPath(); sharp.rect(0, 0, S.stage.w, box.y + box.h - 5); sharp.clip();
                sharp.drawImage(rocket.picture, round(S.px.cx - rocket.wide / 2 * cell) + shakes, round(base + (1 - up) * (rocket.long + 10) * cell), rocket.wide * cell, (rocket.long + 30) * cell);
                sharp.restore();
            }
            const [wide, high] = [80 * squash, 66 / squash], [x, y] = [round(S.px.cx - wide / 2 + shakes), round(base - hop - 13 * start - high)], from = burnt(t), [px, py] = S.rope[min(60, floor(from * 60))];
            sharp.drawImage(art.inside, x, y, wide, high);
            if (peep > 0.05) drawEyes(t, x + wide / 2, y + stage.rim - present.y, peep, (px * cell - S.px.cx) / 90);
            sharp.drawImage(art.front, x, y, wide, high); sharp.drawImage(art.lid, x, y - round(lid), wide, high);
            if (nerves > 0.1 && n % 3 === 0) S.drops.push({x: (x + (n % 2 ? wide + 4 : -4)) / cell, y: y / cell + 10, vx: n % 2 ? 1.5 : -1.5, vy: -2.2, tone: 'type-ice 50 white', size: 2, end: y / cell + 40});  // Sweat
            // The rope falls down, and then it burns from its other end.
            const down = 60 - floor(ease.out(part(t, T.rope, T.lights - 60)) * 60), whip = 2.4 * nerves;
            const dot = (px, py, tone) => { [px, py] = [round(px), round(py)]; if (px >= 0 && py >= 0 && px < S.W && py < S.H) front[py * S.W + px] = typeof tone === 'string' ? S.tones[tone] : tone; };
            for (let k = max(floor(from * 60), down); k < 60; k += 1) {
                const [[x0, y0], [x1, y1]] = [S.rope[k], S.rope[k + 1]], long = ceil(hypot(x1 - x0, y1 - y0)), off = sin(k * 0.5 - n * 1.3) * whip * (1 - k / 60);
                for (let q = 0; q < long; q += 1) { const [px, py] = [lerp(x0, x1, q / long) + off, lerp(y0, y1, q / long)]; dot(px, py, (k + q) % 3 ? 'type-ground 50 white' : 'type-ground 60 type-dark'); dot(px + 1, py, (k + q) % 3 ? 'type-ground 60 type-dark' : 'type-ground 50 white'); dot(px + 2, py, 'type-ghost 40 black'); }
            }
            if (t >= T.lights && t < T.burnt + 120) drawFlame(t, px, py, dot);
            return;
        }
        if (t < T.gone) return drawLaunch(t);
        if (t < T.falls || t >= T.boom) return;
        // Nothing. Then it comes back, upside down and out of breath, and stops in the air. That is no good sign.
        const drop = part(t, T.falls, T.hangs), waits = part(t, T.hangs, T.boom), swell = 1 + 0.32 * waits ** 2 + 0.1 * hump(t, T.hangs, T.hangs + 130), tall = S.ship.height;
        const x = S.center.x * cell + sin(drop * 7) * 16 * (1 - drop) + (waits > 0.3 ? round(sin(n * 2.6) * 5 * waits) : 0), y = lerp(-tall * 0.6, S.center.y * cell, drop ** 1.35) + 7 * hump(t, T.hangs - 20, T.hangs + 160);
        sharp.save(); sharp.translate(round(x), round(y)); sharp.rotate(PI + 0.5 * cos(drop * 8) * (1 - drop) + 0.12 * sin(waits * 9)); sharp.scale(swell, swell);
        if (waits > 0.35 && n % 8 < 4) sharp.drawImage(S.hotShip ||= stage.tinted(S.ship, `rgb(${S.color('type-electric 40 white').join()})`, 0.75), -50, round(-tall / 2)); else sharp.drawImage(S.ship, -50, round(-tall / 2));
        sharp.restore();
        S.look = {x: S.mid.x, weight: 1};
        const nozzle = {x: x / cell, y: (y - tall * 0.33 * swell) / cell};
        if (!waits) S.puffs.push({x: nozzle.x + (chance(n) - 0.5) * 3, y: nozzle.y, vx: (chance(n * 3) - 0.5) * 0.5, vy: 0.3, r: 3.4, age: 0, life: 15, back: true});
        else for (let k = 0; k < 3; k += 1) S.flying.push({x: nozzle.x, y: nozzle.y, vx: (chance(n + k) - 0.5) * 4, vy: -1 - 2 * chance(n * 2 + k), hue: HUE.gold, life: 8 + k * 2, age: 0, drag: 0.92, falls: 0.2});
    }
    // Its fire kicks the pop-up into the river, and it nearly falls in, too. Then it gets going, and is gone.
    function drawLaunch(t) {
        const {stage, sharp, rocket, cell, n} = S, {present, art} = stage, front = S.front.cells;
        const rest = (present.y + 66) / cell + rocket.long + 5, above = S.dip - 24, strain = part(t, T.splash, T.zoom), k = part(t, T.zoom, T.gone);
        const low = lerp(rest, above, part(t, T.launch, T.splash) ** 2) + 5 * sin(strain * PI) - 3 * hump(t, T.splash, T.splash + 160), q = k ** 1.55;
        const stretch = 1 + 0.26 * smooth(part(k, 0, 0.4)) - 0.12 * smooth(part(t, T.zoom - 180, T.zoom)) * (1 - part(k, 0, 0.12)), shakes = k ? 0 : sin(n * 2.3) * (1.5 + 3 * strain);
        const tail = {x: S.mid.x + sin(k * 5) * 5 * k + shakes / cell, y: lerp(low, -34, q)}, last = S.tail || tail;
        const [wide, high] = [S.ship.width / stretch, S.ship.height * stretch], foot = ((rocket.long + 5) * cell + 66) * stretch, flap = k || t < T.launch + 90 ? 0 : 5 + 3 * sin(n * 1.9);
        S.look = {x: tail.x, weight: 1};
        sharp.drawImage(S.ship, round(tail.x * cell - wide / 2), round(tail.y * cell - foot), round(wide), round(high));
        sharp.drawImage(art.lid, round(tail.x * cell - 40 / stretch), round(tail.y * cell - foot - flap), round(80 / stretch), round(66 * stretch));
        // The fire under it, longer the more it tries
        const long = (t < T.splash ? 14 : lerp(10, 26, strain)) * (k ? 1.6 : 1) + 4 * chance(n);
        for (let m = 0; m < long; m += 1) {
            const half = 9 * (1 - m / long) ** 0.7 + 1.6 * sin(m * 0.9 - n * 1.7);
            for (let a = -ceil(half); a <= half; a += 1) {
                const [px, py] = [round(tail.x + a), round(tail.y + m - 1)];
                if (px >= 0 && px < S.W && py >= 0 && (k > 0.1 ? py < S.H : py < S.dip + 2)) front[py * S.W + px] = S.tones[abs(a) < half * 0.4 && m < long * 0.6 ? 'white' : abs(a) < half * 0.72 ? 'type-electric 70 white' : 'type-fire'];
            }
        }
        if (k > 0) {
            const steps = max(1, ceil(abs(last.y - tail.y) / 6));
            for (let m = 0; m < steps; m += 1) { const y = lerp(last.y, tail.y, m / steps) + 12; S.puffs.push({x: lerp(last.x, tail.x, m / steps) + (chance(n + m) - 0.5) * 9, y, vx: (chance(n * 2 + m) - 0.5) * 0.8, vy: 0.1, r: 9 + 5 * chance(n * 7 + m), age: 0, life: 20 + 9 * chance(n + m * 3), hot: 4, back: y < S.shore - 12}); }
            for (let m = 0; m < 6; m += 1) S.flying.push({x: tail.x, y: tail.y + 14, vx: (chance(n + m * 5) - 0.5) * 5, vy: 1 + 2 * chance(n * 3 + m), hue: m % 2 ? HUE.gold : HUE.purple, life: 14 + m * 3, age: 0, drag: 0.95, falls: 0.1});
            if (k < 0.6) for (let m = 0; m < 4; m += 1) S.puffs.push({x: S.mid.x + (chance(n + m) - 0.5) * 34, y: S.dip - 4 - 10 * chance(n * 3 + m), vx: (chance(n * 5 + m) - 0.5) * 3, vy: -0.8, r: 9 + 9 * chance(n + m * 2), age: 0, life: 26 + 10 * chance(m + n * 2), hot: 3});
        } else if (t > T.splash - 80) for (let m = 0; m < 9; m += 1) {  // Steam rolls over the river to both sides.
            const side = m % 2 ? 1 : -1;
            S.puffs.push({x: tail.x + side * (6 + 8 * chance(n + m)), y: S.dip + 2 - 26 * chance(n * 3 + m) ** 2 * strain, vx: side * (4 + 17 * chance(n * 7 + m) * (0.5 + strain * 0.5)), vy: -2.2 * chance(n + m * 2), r: 7 + 17 * chance(n + m * 4) ** 1.5 * (0.4 + 0.6 * strain), age: 0, life: 24 + 16 * chance(n * 5 + m), hot: 3});
        }
        S.tail = tail;
    }
    // The pop-up is kicked into the river by the launch, sinks, and comes up again under the present.
    function dropAt(t) {
        const {stage, dip, cell, H} = S, {box, ease} = stage, top = box.y / cell, sunk = H - top + 6, floats = dip - 16 - top;
        let drop = 0;
        if (t < T.launch) drop = t > T.burnt ? round(sin(S.n * 2.4) * 1.2) : 0;
        else if (t < T.splash) drop = floats * part(t, T.launch, T.splash) ** 2 + 8 * part(t, T.splash - 80, T.splash);
        else if (t < T.glub) drop = floats + 9 * cos((t - T.splash) / 90) * exp(-(t - T.splash) / 300);
        else if (t < T.rise) drop = lerp(floats, sunk, ease.in(part(t, T.glub, T.glub + 520)));
        else { const k = part(t, T.rise, T.rise + 420); drop = lerp(dip + 4 - top, 0, ease.back(k)); }
        return round(drop);
    }
    function moveBox(t) {
        const {stage, dip, cell, H} = S, {box} = stage, top = box.y / cell;
        stage.set(stage.dom.box, {transform: S.drop ? `translateY(${S.drop * cell}px)` : 'none'});
        if (t >= T.splash - 60 && !S.splashed) { S.splashed = true; splash(box.x / cell, box.w / cell, 60, 6, 62); S.wave = 1.2; }
        if (t > T.gone + 150 && t < T.hangs && S.n % 4 === 0) S.drops.push({x: S.mid.x + (chance(S.n) - 0.5) * 34, y: dip + 3, vx: 0, vy: -2, tone: 'type-ice 50 white', size: 2, end: dip + 6});
        if (t >= T.rise && !S.risen) { S.risen = true; splash(box.x / cell, box.w / cell, 70, 6.4, 70); S.wave = 1.2; }
        if (t > T.rise + 60 && t < T.rise + 900 && S.n % 2) for (let k = 0; k < 3; k += 1) S.drops.push({x: (box.x + chance(S.n + k * 3) * box.w) / cell, y: (box.y + box.h) / cell + S.drop - 2, vx: 0, vy: 0.6, tone: k % 2 ? 'type-ice 50 white' : 'type-water 60 white', end: dip + 8});
        // Water in front of it
        const low = top + S.drop + box.h / cell;
        if (t > T.launch && low > dip) {
            const [from, to] = [max(0, floor(box.x / cell) - 2), min(S.W, ceil((box.x + box.w) / cell) + 2)], over = top + S.drop < dip;
            for (let y = dip; y < H; y += 1) S.front.cells.set(S.back.cells.subarray(y * S.W + from, y * S.W + to), y * S.W + from);
            if (over) for (let x = from; x < to; x += 1) { const y = dip + round(sin(x * 0.4 + S.n * 0.5) * 0.8); S.front.cells[y * S.W + x] = S.tones['type-ice 50 white']; if (sin(x * 0.7 - S.n * 0.4) > 0) S.front.cells[(y + 1) * S.W + x] = S.tones['type-water 60 white']; }
        }
    }
    function splash(x, wide, count, power, high) {
        S.surges.push({x, wide, high, age: 0, life: 14});
        for (let n = 0; n < count; n += 1) {
            const k = chance(n + S.n), side = k * 2 - 1;
            S.drops.push({x: x + k * wide, y: S.dip, vx: side * 1.6 + (chance(n + 0.3) - 0.5), vy: -power * (0.4 + 0.6 * chance(n + 0.6)) * (0.6 + 0.4 * abs(side)), tone: n % 3 ? 'type-ice 50 white' : n % 2 ? 'white' : 'type-water 60 white', size: n % 4 ? 2 : 1, end: S.dip + 4 + chance(n) * 20});
        }
    }

    // ---------- The picture in the sky ----------
    function drawBurst(t) {
        const {sparks: s, light, ramps, n} = S, {count} = s, cells = S.back.cells, {x: cx, y: cy} = S.center, grow = q => 1 - (1 - clamp((q - T.boom) / 1050)) ** 4;
        const [k, sag] = [grow(t), 24 * part(t, T.boom + 200, T.whole) ** 2], big = clamp(floor(s.size / 2), 2, 3), first = S.fresh;
        for (let i = 0; i < count; i += 1) {
            const hue = s.hue[i] * 16;
            if (t < s.leave[i]) {
                const [x, y] = [cx + s.dx[i] * k, cy + s.dy[i] * k + sag], [px, py] = first ? [cx, cy] : [s.px[i], s.py[i]], hot = t < T.boom + 300 ? 15 : 13 - (s.beat[i] % 4);
                if (first || abs(x - px) + abs(y - py) > 1.5) streak(px, py, x, y, hot, s.hue[i], light ? [5, 1, 3][i % 3] : 1);
                if (t > T.boom + 330) block(cells, round(x), round(y), 2, 2, ramps[hue + ((s.beat[i] + n) % 9 < 2 ? 15 : 8 + s.beat[i] % 5)]);  // Now it hangs in the sky and glitters.
                s.px[i] = x; s.py[i] = y;
                continue;
            }
            const u = part(t, s.leave[i], s.leave[i] + s.flight[i]);
            if (u >= 1) continue;
            const from = grow(s.leave[i]), [x0, y0, x1, y1] = [cx + s.dx[i] * from, cy + s.dy[i] * from + sag, cx + (s.x[i] + 0.5) * s.size, S.foot + (s.y[i] + 0.5) * s.size];
            for (let q = 5; q >= 0; q -= 1) {  // All of them turn the same way, like a galaxy, and each has a tail.
                const e = smooth(max(0, u - q * 0.022)), turn = sin(e * PI) * 0.62, wide = q > 3 ? 1 : q ? 2 : big;
                block(cells, round(lerp(x0, x1, e) - (y1 - y0) * turn), round(lerp(y0, y1, e) + (x1 - x0) * turn), wide, wide, ramps[hue + (q ? 12 - q * 2 : 9 + s.beat[i] % 7)]);
            }
        }
        S.fresh = false;
        drawImpact(t);
    }
    // The blow itself: a jagged star that is there at once, and that tears open from the inside
    function drawImpact(t) {
        const k = part(t, T.boom - 20, T.boom + 300);
        if (k >= 1) return;
        const {W, shore, turn, far, ramps} = S, cells = S.back.cells, out = 0.62 * (1 - (1 - k) ** 2.6) + 0.05, hole = 0.72 * part(k, 0.3, 1) ** 1.4, spikes = 26, edge = new Float32Array(1024);
        for (let a = 0; a < 1024; a += 1) { const at = a / 1024 * spikes, one = floor(at), up = 1 - abs((at % 1) * 2 - 1); edge[a] = 0.5 + 0.5 * up * (0.55 + 0.45 * chance(one + 0.31)); }
        const colors = S.light ? [HUE.gold * 16 + 5, HUE.gold * 16 + 12, HUE.purple * 16 + 13] : [HUE.gold * 16 + 15, HUE.gold * 16 + 10, HUE.purple * 16 + 9];
        for (let i = 0; i < W * shore; i += 1) {
            const d = far[i] / 255, e = edge[turn[i]] * out;
            if (d < e && d >= hole * (1.5 - edge[turn[i]])) cells[i] = ramps[colors[d < e * 0.6 ? 0 : d < e * 0.82 ? 1 : 2]];
        }
    }

    const block = (cells, x, y, wide, tall, tone) => {
        const {W, shore} = S;
        for (let b = max(0, -y); b < tall && y + b < shore; b += 1) for (let a = max(0, -x); a < wide && x + a < W; a += 1) cells[(y + b) * W + x + a] = tone;
    };
    // How the picture stands: it hops once, and looks to the other side from then on.
    const AIR = 430;  // How long the hop takes
    const sideOf = t => (t < T.jump + AIR / 2 ? 1 : -1);
    function pose(t) {
        const air = part(t, T.jump, T.jump + AIR), crouch = hump(t, T.jump - 150, T.jump + 40), lands = hump(t, T.jump + AIR, T.jump + AIR + 200), turn = cos(smooth(air) * PI);
        return {sx: (abs(turn) < 0.1 ? 0.1 * sideOf(t) : turn) * (1 + 0.07 * crouch + 0.07 * lands), sy: 1 - 0.1 * crouch - 0.1 * lands + 0.05 * sin(air * PI), up: S.leap * 4 * air * (1 - air)};
    }
    function drawGiant(t) {
        const {sparks: s, W, shore, n} = S, {count, size} = s, cells = S.back.cells, {sx, sy, up} = pose(t), cx = S.center.x, foot = S.foot - up;
        const tall = max(1, ceil(size * sy)), wide = max(1, ceil(size * abs(sx) - 0.01)), half = size >> 1, all = t >= T.whole, thin = abs(sx) < 0.75, hidden = [];
        for (let i = 0; i < count; i += 1) {
            if (!all && t < s.leave[i] + s.flight[i]) continue;
            if (t >= s.goes[i]) continue;
            const x = floor(cx + (sx < 0 ? s.x[i] + 1 : s.x[i]) * size * sx), y = floor(foot + s.y[i] * size * sy);
            if (y >= shore || y + tall < 0) continue;
            const flare = (s.beat[i] + n) % 64, since = t - s.shown[i];
            if (since < 120) hidden.push(i, x, y);
            if (since < 0) continue;
            const fresh = since < 110;
            if (size < 3 || thin) { block(cells, x, y, wide, tall, fresh || flare < 2 ? s.high[i] : s.mid[i]); continue; }
            block(cells, x, y, wide, tall, fresh ? s.mid[i] : s.low[i]);
            for (let b = 0; b < tall && y + b < shore; b += 1) {
                if (y + b < 0) continue;
                const reach = half - abs(min(b, size - 1) - half) + (size > 3 ? 1 : 0), row = (y + b) * W;
                for (let a = -min(reach, half); a <= min(reach, half); a += 1) { const px = x + half + a; if (px >= 0 && px < W) cells[row + px] = fresh || flare < 3 ? s.high[i] : s.mid[i]; }
            }
            if (size > 3 || flare < 2) { const px = x + half - (size > 4 ? 1 : 0), py = y + half - (size > 4 ? 1 : 0); const dot = flare < 3 || size > 5 ? 2 : 1; block(cells, px, py, dot, dot, flare < 3 ? S.tones.white : s.high[i]); }
        }
        if (hidden.length) drawGlow(t, hidden);
    }
    // The dusk between the sparks, so that one can guess a shape. It gathers together with them.
    function drawDusk(t) {
        const {sparks: s, W, shore} = S, {size} = s, cells = S.back.cells, k = part(t, T.whole - 260, T.whole + 40);
        for (let i = 0; i < s.count; i += 1) {
            if (!s.deep[i] || t > s.shown[i]) continue;
            const x = floor(S.center.x + s.x[i] * size), y = floor(S.foot + s.y[i] * size), inside = min(7, (s.deep[i] - 1) * 0.62);
            for (let b = 0; b < size && y + b < shore; b += 1) for (let a = 0; a < size; a += 1) {
                const px = x + a, py = y + b, grain = dither(px, py);
                if (px >= 0 && px < W && py >= 0 && grain < k) cells[py * W + px] = S.dusk[floor(inside + (inside < 7 ? grain * 0.99 : 0))];
            }
        }
    }
    // The sparks have found their places and glow there: like pearls along the outline, and fewer and darker inside.
    // When its moment comes, each flares up like a match, and then it has its color.
    function drawGlow(t, hidden) {
        const {sparks: s, W, shore, n, light, ramps} = S, {size} = s, half = size >> 1, cells = S.back.cells, wakes = 3 * part(t, T.whole, T.reveal);
        const put = (x, y, tone) => { if (x >= 0 && x < W && y >= 0 && y < shore) cells[y * W + x] = tone; };
        for (let k = 0; k < hidden.length; k += 3) {
            const [i, x, y] = [hidden[k], hidden[k + 1], hidden[k + 2]], beat = s.beat[i], deep = s.deep[i], since = t - s.shown[i], late = t - s.leave[i] - s.flight[i];
            if (since >= 0) {  // It flares up.
                const [cx, cy] = [x + half, y + half], arm = since < 45 ? half + 2 : half + 1;
                if (since > 85 || (beat % 3 && since > 45)) continue;
                for (let a = -arm; a <= arm; a += 1) { const tone = light ? (abs(a) < arm - 1 ? ramps[HUE.gold * 16 + 13] : ramps[HUE.gold * 16 + 15]) : abs(a) < 2 ? S.tones.white : ramps[HUE.gold * 16 + (abs(a) < arm ? 13 : 11)]; put(cx + a, cy, tone); put(cx, cy + a, tone); if (abs(a) < half) { put(cx + a, cy + 1, tone); put(cx + a, cy - 1, tone); } }
                continue;
            }
            const lands = late < 130 ? 4 * (1 - late / 130) : 0, glow = 2.4 * sin(n * 0.3 + beat * 0.7), hot = round(clamp((deep ? 9.6 - min(3.6, deep * 0.5) : 12) + glow + lands + wakes, 3, 15));
            const hue = 16 * (deep === 0 ? (light ? HUE.purple : beat % 5 ? HUE.gold : HUE.pink) : beat % 7 === 0 ? HUE.gold : beat % 3 ? HUE.purple : HUE.pink), core = ramps[hue + min(15, hot + 3)], rim = ramps[hue + max(2, hot - 3)];
            if (size < 4) {  // No room for shapes
                if (!deep) block(cells, x, y, size, size, (beat + n) % 11 < 8 ? core : rim);
                else if (deep < 3 || beat % 2 === 0) put(x + beat % size, y + (beat >> 3) % size, core);
                continue;
            }
            if (deep > 2 && beat % 100 > 88 - deep * 2.6) continue;
            const off = deep > 1 ? [(beat % 3) - 1, ((beat >> 3) % 3) - 1] : [0, 0], [cx, cy] = [x + half + off[0], y + half + off[1]];
            if (deep < 2) {  // A pearl of fire
                const r = deep ? half * 0.8 : half + 0.4 + (glow > 1.6 ? 0.7 : 0);
                for (let b = -ceil(r); b <= r; b += 1) for (let a = -ceil(r); a <= r; a += 1) { const far = hypot(a, b); if (far <= r) put(cx + a, cy + b, far < r * 0.55 ? core : rim); }
            } else {
                put(cx, cy, core);
                if (beat % 8 < 6 - min(4, deep * 0.4) || glow > 1.9) [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([a, b]) => put(cx + a, cy + b, rim));
            }
        }
    }
    // Here and there one flares up, and some fall out of the picture.
    function drawFlares(t) {
        const {sparks: s, W, shore, n} = S, cells = S.back.cells, {up} = pose(t), at = i => [S.center.x + (s.x[i] + 0.5) * s.size * sideOf(t), S.foot - up + (s.y[i] + 0.5) * s.size];
        if (t > T.cheer && t < T.pour) {
            const still = t < T.jump - 100 || t > T.jump + AIR + 40;
            if (still && n % 2) S.flares.push({i: floor(chance(n * 1.31) * s.count), age: 0});
            for (let k = 0; k < 40; k += 1) { const i = floor(chance(n * 0.77 + k * 0.193) * s.count); if (!s.edge[i] || k % 4 > 1) continue; const [x, y] = at(i); S.flying.push({x, y, vx: (chance(n + k) - 0.5) * 1.4, vy: 0.4, hue: k % 3 ? HUE.gold : HUE.purple, life: 20 + k % 9, age: 0, drag: 0.98, falls: 0.07}); }
        }
        if (t > T.whole - 160 && t < T.cheer - 60) for (let k = 0; k < 26; k += 1) {  // Little flames lick off the outline.
            const i = floor(chance(n * 0.61 + k * 0.177) * s.count);
            if (!s.edge[i] || t < s.leave[i] + s.flight[i]) continue;
            const [x, y] = at(i);
            S.flying.push({x, y, vx: (chance(n + k * 1.3) - 0.5) * 0.9, vy: -0.9 - chance(k + n * 0.7), hue: k % 4 ? (S.light ? HUE.purple : HUE.gold) : HUE.pink, life: 9 + k % 7, age: 0, drag: 0.95, falls: -0.02});
        }
        if (t > T.jump - 100 && t < T.jump + AIR + 40) S.flares = [];
        S.flares = S.flares.filter(one => {
            const arm = round((s.size + 3) * sin((one.age + 1) / 13 * PI)), [x, y] = at(one.i).map(round);
            for (let k = -arm; k <= arm; k += 1) [[k, 0], [0, k], ...(abs(k) < arm * 0.4 ? [[k, 1], [k, -1], [1, k], [-1, k]] : [])].forEach(([dx, dy]) => { if (x + dx >= 0 && x + dx < W && y + dy >= 0 && y + dy < shore) cells[(y + dy) * W + x + dx] = S.tones[S.light && abs(k) > arm * 0.5 ? 'type-electric 70 white' : 'white']; });
            one.age += 1;
            return one.age < 12;
        });
    }
    // The sparks run down in a whirl, and into the present that floats on the river.
    function drawPour(t) {
        const {sparks: s, W, H, light, shore} = S, {count, size} = s, target = S.front.cells, mirror = S.back.cells, mx = S.mid.x, mouth = mouthAt(t);
        const place = (i, u) => {
            const x0 = S.center.x + (s.x[i] + 0.5) * size * sideOf(t), y0 = S.foot + (s.y[i] + 0.5) * size, y = lerp(y0, mouth + 3, u ** 1.7), high = max(0, mouth - y);
            const funnel = 5 + high * 0.1 + (high / 150) ** 2 * 26 + s.beat[i] % 5, wide = lerp(abs(x0 - mx), funnel * min(1, high / 12 + 0.2), smooth(min(1, u * 2.1))), turn = (x0 < mx ? PI : 0) + 12 * u ** 1.3;
            return [mx + cos(turn) * wide, y + sin(turn) * wide * 0.2, sin(turn)];
        };
        for (let i = 0; i < count; i += 1) {
            const u = (t - s.goes[i]) / s.pours[i];
            if (u < 0 || u >= 1) continue;
            const [x, y, near] = place(i, u), big = u < 0.12 ? max(2, size - 1) : u < 0.3 ? max(2, size - 3) : near > 0 ? 2 : 1, own = (s.beat[i] + S.n) % 7;
            const tone = own === 0 ? S.tones[light ? 'type-electric 70 type-fire' : 'white'] : own === 1 ? S.tones[light ? 'gift' : 'type-electric 70 white'] : light && own === 2 ? S.tones['type-psychic'] : near > 0 || u < 0.2 ? s.high[i] : s.low[i];
            for (let q = u > 0.15 ? 4 : 0; q >= 0; q -= 1) {
                const [px, py] = q ? place(i, max(0, u - q * 0.012)).map(round) : [round(x), round(y)], wide = q ? 1 : big;
                if (py > mouth + 2) continue;
                for (let b = 0; b < wide; b += 1) for (let a = 0; a < wide; a += 1) {
                    const j = (py + b) * W + px + a;
                    if (px + a < 0 || px + a >= W || py + b < 0 || py + b >= H) continue;
                    target[j] = q > 2 ? s.mid[i] : tone;
                    if (py + b < shore) mirror[j] = target[j];
                }
            }
            if (i % 5 === 0) spark(x, y, 8, i % 2 ? HUE.gold : HUE.purple);
        }
    }
    const afloat = t => (S.dip - 9) * S.cell - 33 + round(sin(S.n * 0.5) * 2) * (t < T.rise ? 1 : 0);
    const presentAt = t => min(afloat(t) - round(16 * hump(t, T.jump + AIR, T.jump + AIR + 260)), S.stage.present.y + S.drop * S.cell);
    const mouthAt = t => (presentAt(t) + S.stage.rim - S.stage.present.y) / S.cell;
    // Light out of the open present
    function drawBeam(t) {
        const k = part(t, T.pour + 500, T.pour + 800) * (1 - part(t, T.out + 160, T.land - 60)), {W, n} = S, mx = S.mid.x, mouth = mouthAt(t);
        if (k <= 0) return;
        const high = 34 * k + 2 * sin(n * 0.8);
        for (let y = 0; y < high; y += 1) for (let x = -15 - y * 0.42; x <= 15 + y * 0.42; x += 1) {
            const [px, py] = [round(mx + x), round(mouth - y)], ray = floor((x / (15 + y * 0.42) + 1) * 4.5 + n * 0.06) % 2;
            if (dither(px, py) < (1 - y / high) * (ray ? 1 : 0.6)) { const i = py * W + px; if (!S.front.cells[i]) S.front.cells[i] = S.tones[ray ? 'type-electric 70 white' : 'gift 60 white']; }
        }
    }
    function drawPresent(t) {
        const {stage, sharp, cell} = S, {present, art} = stage;
        if (t < T.boom + 110 || S.landed) return;
        const x = present.x, fall = part(t, T.boom + 110, T.plop);
        if (fall < 1) {  // The burst has blown its lid off. What is left of it falls into the river, long before there is a face in the sky.
            const [cx, cy] = [lerp(S.center.x * cell, S.px.cx, fall) + 70 * sin(fall * PI), lerp(S.center.y * cell, afloat(t) + 33, fall ** 2.1) - 80 * sin(min(1, fall * 1.6) * PI) * (1 - fall)];
            sharp.save(); sharp.translate(round(cx), round(cy)); sharp.rotate((1 - fall) * 7.4);
            sharp.drawImage(art.inside, -40, -44); sharp.drawImage(art.front, -40, -44);
            return sharp.restore();
        }
        if (!S.plopped) { S.plopped = true; splash(S.mid.x - 14, 28, 26, 4.4, 26); S.wave = max(S.wave, 0.6); }
        const y = presentAt(t), wet = (S.dip + 1) * cell, bulge = hump(t, T.full, T.out + 60), high = round(66 * (1 + 0.1 * bulge - 0.16 * hump(t, T.out + 60, T.out + 220))), wide = round(80 * (1 + 0.09 * bulge));
        const [left, top] = [round(x + 40 - wide / 2), round(y + 66 - high)];
        sharp.save();
        if (y + 66 > wet) { sharp.beginPath(); sharp.rect(0, 0, stage.w, wet); sharp.clip(); }
        sharp.drawImage(art.inside, left, top, wide, high);
        if (t > T.pour) {  // What flows into it, between its back and its front
            sharp.save(); sharp.beginPath(); sharp.rect(x + 9, 0, 62, top + 33); sharp.clip();
            sharp.drawImage(stage.front.canvas, floor(x / cell), 0, ceil(82 / cell), ceil((top + 40) / cell), floor(x / cell) * cell, 0, ceil(82 / cell) * cell, ceil((top + 40) / cell) * cell);
            sharp.restore();
        }
        if (t > T.out) drawSmall(t);
        sharp.drawImage(art.front, left, top, wide, high);
        sharp.restore();
    }
    function drawSmall(t) {
        const {stage, sharp} = S, {mon, rest, rim} = stage, k = part(t, T.out, T.land - 40);
        const lands = 0.62, up = k < lands ? lerp(rest.h + 14, 0, k / lands) - 46 * hump(k, 0, lands) : 0, squash = k < lands ? 1 + 0.16 * hump(k, 0, lands) : 1 - 0.13 * hump(k, lands, lands + 0.2) + 0.05 * hump(k, lands + 0.2, 1);
        const [wide, high] = k >= 1 ? [rest.w, rest.h] : [round(rest.w / sqrt(squash)), round(rest.h * squash)];
        sharp.save();
        if (k < lands) { sharp.beginPath(); sharp.rect(0, 0, stage.w, rim); sharp.clip(); }
        const image = k < 0.24 ? (S.white ||= stage.tinted(mon.image, `rgb(${S.color('type-electric 40 white').join()})`)) : mon.image;
        sharp.drawImage(image, round(rest.x + rest.w / 2 - wide / 2), round(rest.y + rest.h - high + up), wide, high);
        sharp.restore();
    }
    // The lid comes down last, when nobody thinks of it any more. It passes behind the pop-up.
    function fallingLid(t) {
        if (t < T.lid - 560 || S.hat) return;
        const {wearer, stage} = S, k = part(t, T.lid - 560, T.lid), y = lerp(-20, hatTop(wearer), k ** 1.7), x = wearer.x + (wearer.flip ? 3 : -3) + sin(k * 11) * 26 * (1 - k);
        if (k >= 1) { S.hat = true; return; }
        stamp(y < (stage.box.y + stage.box.h) / S.cell ? S.back.cells : S.front.cells, S.lidArt, x, y);
    }
    const hatTop = one => one.foot - one.up - one.art.h * one.tall - 4;

    const VOLLEY = [[4760, 0.12, 0.3, 'purple', 'gold'], [4860, 0.89, 0.26, 'gold', 'purple'], [5080, 0.2, 0.14, 'gold', 'pink'], [5240, 0.8, 0.48, 'purple', 'pink'], [5420, 0.07, 0.5, 'pink', 'gold'], [5600, 0.92, 0.2, 'gold', 'gold'], [5800, 0.16, 0.28, 'purple', 'gold'], [6500, 0.9, 0.2, 'purple', 'gold'], [6640, 0.1, 0.24, 'gold', 'pink'], [6900, 0.13, 0.3, 'gold', 'gold', 'willow'], [7120, 0.87, 0.26, 'purple', 'gold', 'willow']];
    // The fuse spits: they jump back from it and cover their ears, until the rocket is on its way.
    function moods(t) {
        const calm = mood(t), leave = 1 - smooth(part(t, T.zoom + 40, T.zoom + 280)), flame = S.rope[30][0];
        if (t < T.lights || !leave) return calm;
        return one => {
            const it = calm(one), q = t - (one.n * 37) % 70;
            if (one.name === 'slow') return it;
            const curious = smooth(part(q, T.lights + 40, T.dims + 80)) * (1 - part(q, T.flares - 10, T.flares + 50)), afraid = smooth(part(q, T.flares, T.flares + 120)) * leave, near = 1 - min(0.75, abs(one.x - flame) / S.W * 1.7);
            const side = one.x < flame ? -1 : 1, hops = abs(sin(part(q, T.flares, T.flares + 300) * PI * 2)) * (q < T.flares + 300 ? 1 : 0);
            return {...it, dx: side * 11 * near * smooth(part(q, T.flares, T.flares + 300)) * leave - side * 2 * curious * near + (afraid ? round(sin(S.n * 2.4 + one.n * 2) * 0.7 * afraid) : 0), up: (it.up || 0) + 9 * hops,
                tall: (it.tall || 1) + 0.06 * curious - 0.13 * afraid * (one.name === 'heavy' ? 0.5 : 1), wide: (it.wide || 1) + 0.05 * afraid, pose: {fold: round(4 * afraid)}, arms: afraid};
        };
    }
    function mood(t) {
        return one => {
            const lag = (one.n * 37) % 90, q = t - lag, away = clamp((one.x - S.mid.x) / S.W * 5, -1, 1);
            if (one.name === 'slow') {  // It takes him that long to notice.
                const k = part(t, T.slow, T.slow + 400);
                return {up: 15 * hump(k, 0, 0.7), tall: 1 + 0.12 * hump(k, 0, 0.7) - 0.16 * hump(k, 0.7, 1) - 0.1 * hump(t, T.slow - 160, T.slow)};
            }
            if (one === S.lighter && t > T.lights - 200 && t < T.lights + 330) return {lean: t < T.lights ? -0.8 : 0, tall: 1 - 0.1 * hump(t, T.lights - 200, T.lights + 40), up: 8 * hump(t, T.lights + 40, T.lights + 300)};
            if (t > T.splash && t < T.zoom + 200) {  // The steam and the wind of it
                const blown = part(q, T.splash, T.splash + 120) * (1 - part(t, T.zoom, T.zoom + 200));
                return {tall: 1 - 0.13 * blown - 0.05 * hump(q, T.splash, T.splash + 200), wide: 1 + 0.05 * blown, lean: away * 0.9 * blown + sin(S.n * 2 + one.n) * 0.25 * blown};
            }
            if (t >= T.zoom && t < T.boom) {  // They stretch to see where it went, and make themselves small when they do.
                const fear = smooth(part(q, T.hangs - 160, T.hangs + 90)), jolt = 7 * hump(q, T.hangs - 160, T.hangs + 60);
                return {tall: 1 + 0.09 * smooth(part(q, T.zoom + 200, T.zoom + 420)) - 0.3 * fear, wide: 1 + 0.08 * fear, up: jolt, lean: fear * sin(S.n * 2.2 + one.n) * 0.2};
            }
            if (t >= T.boom && t < T.cheer) {
                const hit = hump(q, T.boom - 60, T.boom + 400), still = part(t, T.gather, T.whole);
                return {tall: 1 - 0.3 * hit + 0.06 * still, wide: 1 + 0.12 * hit, up: 8 * hump(q, T.boom + 220, T.boom + 540), lean: away * 1.7 * hump(t, T.boom, T.boom + 480)};
            }
            const party = t >= T.cheer - 60 && t < T.words + 260;
            if (one.name === 'heavy') {  // When he comes down, all others go up.
                const k = part(t, T.cheer + 60, T.cheer + 520);
                if (k < 1) return {up: 17 * hump(k, 0.15, 0.85), tall: 1 - 0.1 * hump(k, 0, 0.18) - 0.18 * hump(k, 0.85, 1)};
                return party ? {tall: 1 + 0.04 * sin(t / 110)} : {};
            }
            if (one === S.wearer && t > T.lid - 40 && t < T.lid + 460) return {tall: 1 - 0.3 * hump(t, T.lid - 40, T.lid + 240) + 0.05 * hump(t, T.lid + 240, T.lid + 440), wide: 1 + 0.16 * hump(t, T.lid - 40, T.lid + 240)};
            if (party) {
                const thrown = 18 * hump(t, T.cheer + 450, T.cheer + 740), pace = 300 + lag, beats = (q - T.cheer) / pace, k = (beats % 1 + 1) % 1, fade = 1 - part(t, T.words - 100, T.words + 260);
                return {up: max(thrown, 13 * hump(k, 0, 0.78) * fade), turned: beats > 0 && t < T.words && floor(beats) % 4 === 1, tall: 1 + (0.08 * hump(k, 0, 0.78) - 0.13 * hump(k, 0.78, 1)) * fade};
            }
            return t > T.out && t < T.land + 200 ? {up: 6 * hump(q, T.out + 220, T.out + 520), tall: 1 + 0.05 * hump(q, T.out + 100, T.out + 520)} : {};
        };
    }

    // A long note can still change the height of the pop-up when its font arrives, so its place is read again.
    function settle(stage) {
        const {dom, present, rest} = stage, up = S.drop * S.cell, own = dom.present.getBoundingClientRect(), {left, top, width, height} = dom.box.getBoundingClientRect(), moved = own.bottom - 71 - up - present.y;
        if (abs(moved) < 0.6) return;
        [present, rest].forEach(one => { one.y = round(one.y + moved); });
        stage.rim = round(stage.rim + moved);
        stage.box = {x: left, y: top - up, w: width, h: height};
    }

    function open(stage, t) {
        settle(stage);
        S.t = t;
        if (!S.sparks) { prepare(); stage.set(stage.dom.present, {opacity: ''}); }
        const pace = S.age < 2100 ? 2.1 : 1;
        begin(pace);
        if (t > T.end - 900) S.clock -= TICK * smooth(part(t, T.end - 900, T.end - 60));  // Everything comes to rest.
        const {W, shore, n} = S;
        S.look = null;
        S.drop = dropAt(t);
        // Light in the sky and on the town
        const boom = part(t, T.boom, T.boom + 130), gone = part(t, T.pour + 300, T.words - 40);
        S.ring = t > T.boom && t < T.boom + 620 ? stage.ease.out(part(t, T.boom, T.boom + 620)) * 1.15 : t > T.reveal && t < T.reveal + 500 ? part(t, T.reveal, T.reveal + 500) : 0;
        S.glow = t < T.boom ? 0 : lerp(1.15 * boom, 0.78, smooth(part(t, T.boom + 300, T.gather))) * (1 - gone);
        S.rays = t < T.rise ? part(t, T.gather, T.whole) * 1.1 : 0;
        S.gap = part(t, T.pour + 180, T.rise) * 1.1;  // At the end the rays leave outwards.
        S.rayTurn = t / 900;
        S.light0 = t < T.boom ? 0.34 * part(t, T.splash, T.splash + 120) * (1 - part(t, T.zoom + 100, T.falls)) : lerp(boom, 0.7, part(t, T.boom + 200, T.gather)) * (1 - smooth(gone)) + 0.12 * hump(t, T.full, T.land + 300);
        S.shake = t > T.splash && t < T.zoom + 120 ? 1.1 : t > T.boom && t < T.boom + 420 ? 2.4 * (1 - part(t, T.boom, T.boom + 420)) : 0;
        if (t >= T.boom && !S.boomed) { S.boomed = true; S.fresh = true; S.wave = 1.6; S.puffs = []; S.heat.fill(0); }
        const down = T.jump + AIR;  // It comes down behind the houses, and they jump, too.
        S.hop = t > down && t < down + 700 ? x => 12 * hump(t - abs(x - W / 2) * 0.9, down, down + 210) : t > T.boom ? x => 6 * hump(t - abs(x - W / 2) * 0.7, T.boom + 40, T.boom + 260) : null;
        if (t >= down && !S.stomped) { S.stomped = true; S.wave = 1; }
        VOLLEY.forEach(([time, x, y, hue, second, kind = 'ball']) => { if (t - TICK < time && t >= time) send(x * W, y * shore + 6, HUE[hue], {x: x * W, second: HUE[second], kind, quick: true, count: W < 300 ? 60 : 120, power: W < 300 ? 4.2 : 7.4}); });
        if (S.light && t > T.reveal && t < T.words && n % 2) for (let k = 0; k < 3; k += 1) S.papers.push({x: chance(n + k * 7) * W, y: -4, vx: 0, vy: 1, tone: ['gift', 'reward', 'type-water', 'type-fire'][(n + k) % 4], beat: k + n, age: 0});
        S.words = t >= T.words - 90;
        S.fallen = floor(part(t, T.jump, T.land) * S.litter.length);
        S.cools = t > T.end - 420 ? 2 : t > T.words + 500 ? 1 : 0;  // In the end the sky is clear again.
        step();
        if (t > T.gone && t < T.boom) S.look = {x: S.center.x, weight: 1};
        if (t > T.reveal && t < T.words) S.look = {x: S.center.x, weight: 0.8};

        drawPlace();
        if (t > T.whole - 260 && t < T.reveal + 460) drawDusk(t);
        if (t >= T.boom && t < T.whole) drawBurst(t);
        if (t >= T.gather) { drawGiant(t); drawFlares(t); }
        if (t > T.end - 1300) drawEmbers(part(t, T.end - 1300, T.end - 500));
        drawTown();
        if (t >= T.pour && t < T.full + 60) drawPour(t);  // The river mirrors this, too.
        drawRiver();
        moveBox(t);
        if (t < T.boom) drawRocket(t);
        drawBeam(t);
        act(moods(t));
        fallingLid(t);
        drawSmoke(S.front.cells, S.puffs.filter(one => !one.back)); drawSurges(S.front.cells);
        drawNear(S.front.cells); drawLoose(S.front.cells);
        sinkPage();
        show();
        drawPresent(t);
        if (t >= T.words) stage.words();
        if (t >= T.land && !S.landed) { S.landed = true; stage.land(); }
        if (t >= T.end) { S.ended = true; stage.done(); }
    }
    // The last sparks that glow in the sky
    function drawEmbers(k = 1) {
        const {W, ramps} = S;
        S.embers.forEach(({x, y, hue, beat}, n) => {
            if (n / S.embers.length > k) return;
            const i = y * W + x, cells = S.back.cells;
            cells[i] = ramps[hue * 16 + (beat % 2 ? 13 : 10)];
            if (beat % 4 === 0) [1, -1, W, -W].forEach(step => { cells[i + step] = ramps[hue * 16 + 7]; });
        });
    }

    // ---------- Afterwards the festival goes on, slowly ----------
    // Nothing here remembers the picture before: all of it follows from the time alone. So it can go on for hours
    // without a list that fills up. At time 0 it is the last picture of the show, and what stands still is drawn once.
    const soft = time => (time < 2400 ? time * time / 4800 : time - 1200);
    // What happens now and then: null, or how long it has been going on (ms), how far it is (0 to 1), and numbers of its own.
    function sometimes(s, first, every, long, seed) {
        if (s < first) return null;
        const n = floor((s - first) / every), ms = s - first - n * every - (n && chance(n * 1.7 + seed) * (every - long));
        return ms >= 0 && ms < long ? {n, ms, k: ms / long, lot: shift => chance(n * 3.1 + seed + shift)} : null;
    }
    const there = (ms, long, takes) => smooth(part(ms, 0, takes)) * (1 - smooth(part(ms, long - takes, long)));  // Comes, stays, leaves
    // A breath of wind comes over the river from the left, every now and then.
    function windAt(s) {
        const gust = sometimes(s, 4200, 14000, 6500, 0.41), calm = part(s, 0, 3000);
        return x => calm * 0.14 * (sin(s / 1900 + x * 0.011) - sin(x * 0.011)) + (gust ? (0.7 + 0.5 * gust.lot(0.2)) * hump(gust.k - x / S.W * 0.35, 0, 0.62) : 0);
    }

    const WALKERS = {  // Of the town, on their way along the quay
        her: [['.hh.', 'hhf.', '.ff.', 'rrr.', 'rrrr', 'www.', 'rrr.', 'rrr.', 'b.b.'], {h: 'wood3', f: 'cream1', r: 'red1', w: 'white1', b: 'wood1'}],
        him: [['.cc.', 'cccc', '.ff.', 'ttt.', 'tttt', 'ttt.', 'ppp.', 'p.p.', 'b.b.'], {c: 'gold', f: 'cream1', t: 'teal1', p: 'plum2', b: 'wood1'}],
        mouse: [['y..y.', 'y.yy.', 'yyyyy', '.yyr.', 'yyyy.', '.y.y.'], {y: 'gold', r: 'red1'}],
        seed: [['...g.', '..gg.', 'lllll', '.lll.', '.l.l.'], {g: 'leaf1', l: 'teal1'}],
    };
    const FLIERS = [[['#.....#', '.##.##.', '..###..'], ['.......', '..###..', '###.###']], [['a.....a', '.aa.aa.', '..www..', '...w...'], ['.......', '..www..', 'aa.w.aa', '.......']]];  // By night, and by day
    const FISH = ['....yy.....', '..oooooo..o', '.oRRRRRRooR', 'oWkRRRRRRRo', '.oWRRRRRooR', '..oooooo..o', '....yy.....'];

    // What stands still is drawn once.
    function keepStill() {
        const {W, H, shore, light, stage, cell, stars, band} = S, cells = S.back.cells, size = W * shore, {box, mon} = stage;
        S.heat.fill(0);
        Object.assign(S, {stars: [], band: light ? S.bare : band});
        drawPlace();
        const sky = cells.slice(0, size);
        Object.assign(S, {stars, band});
        cells.fill(0, 0, size);
        drawGround(cells);
        const open = new Uint8Array(size), base = cells.slice(0, size);
        for (let i = 0; i < size; i += 1) if (!base[i]) { open[i] = 1; base[i] = sky[i]; }
        // Which cells belong to which window
        const paint = S.paint, windows = [];
        S.paint = Uint32Array.from({length: 128}, (_, n) => n + 1000);
        cells.fill(0, 0, size);
        drawGround(cells);
        S.paint = paint;
        const glass = i => cells[i] >= 1000 + WINDOWS && cells[i] < 1000 + WINDOWS + GROUPS * 2;
        for (let i = 0; i < size; i += 1) {
            if (!glass(i)) continue;
            const one = {cells: [], bars: [], x: W, y: shore, right: 0, bottom: 0}, queue = [i];
            const visit = j => { if (glass(j)) { (cells[j] >= 1000 + WINDOWS + GROUPS ? one.bars : one.cells).push(j); cells[j] = 0; queue.push(j); const [x, y] = [j % W, floor(j / W)]; one.x = min(one.x, x); one.y = min(one.y, y); one.right = max(one.right, x + 1); one.bottom = max(one.bottom, y + 1); } };
            visit(i);
            while (queue.length) { const j = queue.pop(), x = j % W; if (x) visit(j - 1); if (x < W - 1) visit(j + 1); if (j >= W) visit(j - W); if (j < size - W) visit(j + W); }
            if (one.right - one.x < 14 && one.cells.length > 5) windows.push(one);
        }
        // The bank, without those who sit on it
        const near = new Uint32Array(W * H);
        drawBank(near);
        // Where a rocket far away has room: beside the pop-up, or above it in a small window
        const [left, right, top] = [box.x / cell, (box.x + box.w) / cell, box.y / cell], beside = left > 56, spots = [], reach = beside ? 27 : clamp(top / 2 - 7, 9, 20);
        if (beside) for (let n = 0; n < 3; n += 1) { const x = lerp(34, left - 34, n / 2), y = shore * (0.58 - 0.14 * (n % 2)); spots.push([x, y], [right + (left - x), y + 6]); }
        else for (let n = 0; n < 3; n += 1) spots.push([lerp(W * 0.3, W * 0.7, n / 2), max(reach + 3, top - reach - 5 - 6 * (n % 2))]);
        // The gifted Pokémon, as small as somebody far away would paint it
        const dots = [], step = max(mon.w, mon.h) / reach, data = mon.image.getContext('2d').getImageData(0, 0, mon.w, mon.h).data, faint = S.color(light ? 'type-ice 50 white' : 'type-water 30 bg-darker');
        for (let v = 0; v * step < mon.h; v += 1) for (let u = 0; u * step < mon.w; u += 1) {
            const sum = [0, 0, 0]; let [seen, all] = [0, 0];
            for (let y = floor(v * step); y < min(mon.h, (v + 1) * step); y += 1) for (let x = floor(u * step); x < min(mon.w, (u + 1) * step); x += 1) { const i = (y * mon.w + x) * 4; all += 1; if (data[i + 3] > 90) { seen += 1; for (let c = 0; c < 3; c += 1) sum[c] += data[i + c]; } }
            if (seen * 2 < all) continue;
            let own = sum.map(value => value / seen);
            if (!light && bright(own) < 0.42) own = blend(own, S.color('gift 70 white'), 0.55 - bright(own));
            dots.push({x: u - mon.w / step / 2 + 0.5, y: v - mon.h / step / 2 + 0.5, tones: [0.7, 0.42, 0.06].map(k => pack(blend(own, faint, k)))});
        }
        const half = (one, other) => pack(blend([one & 255, one >>> 8 & 255, one >>> 16 & 255], [other & 255, other >>> 8 & 255, other >>> 16 & 255], 0.5));
        const walkers = Object.fromEntries(Object.entries(WALKERS).map(([name, [rows, tones]]) => [name, [1, -1].map(way => [0, 1].map(leg => {
            const g = grid(8, rows.length + 2);
            rows.forEach((row, y) => [...row].forEach((key, x) => { if (key !== '.' && !(y === rows.length - 1 && (leg ? row.lastIndexOf(key) !== x : row.indexOf(key) !== x))) g.set(way > 0 ? x + 1 : 6 - x, y + 1, tones[key]); }));
            return g.outline();
        }))]));
        const day = {o: S.color('type-fighting 40 black'), R: S.color('type-fire 60 type-fighting'), W: S.color('type-ground 40 white'), y: S.color('type-electric'), k: S.color('type-ghost 40 black')};
        S.kept = {
            base, open, windows, near, spots, reach, dots, walkers, from: S.bank - 14, dim: S.lit.map((tone, n) => half(tone, S.unlit[n])), start: S.clock,
            ring: pack(S.color(light ? 'white' : 'type-ice 40 type-water 52 bg-dark')), lamplit: Uint32Array.from(S.base, color => pack(blend(S.night, color, light ? 0.96 : 0.8))),  // Those who carry a lantern are not in the dark.
            flier: light ? {w: pack([255, 255, 255]), a: pack(S.color('type-steel 50 type-ghost'))} : {'#': pack(S.color('type-ghost 60 type-water 60 bg-dark'))},
            fly: ['type-electric 60 white', light ? 'gift' : 'type-electric 60 type-grass', 'type-grass 60 type-electric 50 bg-dark'].map(name => pack(S.color(name))), fish: drawn(FISH, day),
        };
        S.kept.fish.colors = S.kept.fish.colors.map(color => pack(blend(S.night, color, light ? 0.95 : 0.88)));
        S.leaner = S.heavy && (S.crowd[S.heavy.n - 1] || null);
    }

    // ---- In the sky ----
    const rocketAt = s => sometimes(s, 700, 7700, S.light ? 6600 : 4700, 0.13);
    const RISES = 1500;
    function farRocket(s) {  // One small rocket after the other, over the hills
        const now = rocketAt(s);
        if (!now) return null;
        const {spots, reach} = S.kept, {n, lot} = now, [x, y] = spots[floor(lot(0.1) * spots.length)], hues = [HUE.gold, HUE.purple, HUE.pink, HUE.blue];
        const kind = n % 6 === 1 ? 'gift' : n % 6 === 4 ? 'heart' : ['ball', 'willow', 'ring', 'ball'][floor(lot(0.6) * 4)];
        return {...now, x: clamp(x + (lot(0.2) - 0.5) * 14, reach + 3, S.W - reach - 3), y: max(reach + 2, y + (lot(0.3) - 0.5) * 10), kind, hue: hues[floor(lot(0.4) * 4)], second: hues[floor(lot(0.5) * 4)], reach: reach * (kind === 'gift' || kind === 'heart' ? 0.95 : 0.72 + 0.28 * lot(0.7))};
    }
    function drawFar(cells, far) {
        if (!far) return;
        const {W, shore, light, ramps, kept: {open, dots}} = S, {x, ms, hue, second, kind, reach, lot} = far, age = ms - RISES;
        const glow = (px, py, heat, own) => {
            [px, py, heat] = [round(px), round(py), round(heat)];
            const i = py * W + px;
            if (heat > 0 && px >= 0 && px < W && py >= 0 && py < shore && open[i] && (heat > 4 || dither(px, py) < heat / 5)) cells[i] = ramps[own * 16 + min(15, heat)];
        };
        const path = k => [x + sin(k * 8 + lot(0.8) * 6) * 2 * (1 - k), lerp(shore - 14, far.y, 1 - (1 - k) ** 1.8)];
        const drift = part(ms, 0, 6000) * 9;
        if (light) {  // By day one sees its smoke.
            const puffs = [], own = [7, 4, 10, 13];
            for (let k = 0; k < 64; k += 1) { const born = k / 63 * RISES * 0.94, old = ms - born; if (old > 0) { const [px, py] = path(born / RISES); puffs.push({x: px + old * 0.0012, y: py, r: 2.1, age: old, life: 2300, own: 1}); } }
            drawSmoke(cells, puffs, shore, open);
            if (age < 0) return;
            const long = 5000, out = 1 - exp(-age / 420);
            if (kind === 'gift') return paint(out, age);
            if (kind === 'heart') return drawSmoke(cells, Array.from({length: 34}, (_, k) => { const [u, v] = heart(k / 34); return {x: x + u * reach * out + drift * age / long, y: far.y + v * reach * out, r: 3.4, age: age + 300, life: long, own: 10}; }), shore, open);
            drawSmoke(cells, Array.from({length: 15}, (_, k) => {
                const turn = k * 2.4 + lot(0.9) * 6, deep = k < 5 ? 0.3 : 0.62 + 0.3 * chance(k + far.n);
                return {x: x + cos(turn) * reach * deep * out + drift * age / long, y: far.y + sin(turn) * reach * deep * out * 0.85 + age * 0.0007, r: 4.4 + 3 * chance(k * 1.7 + far.n), age: age + 260, life: long + 260, own: own[k < 5 ? second : hue]};
            }), shore, open);
            return;
        }
        if (age < 0) {
            for (let q = 43; q >= 0; q -= 1) { const k = ms / RISES - q * 0.005; if (k > 0) glow(...path(k), 13 - q * 0.26, HUE.gold); }
            return;
        }
        // The sky around it is a little lighter.
        const halo = reach * 1.7, light0 = 1 - part(age, 200, 1700);
        if (light0 > 0) for (let dy = -ceil(halo); dy <= halo; dy += 1) for (let dx = -ceil(halo); dx <= halo; dx += 1) {
            const [px, py] = [round(x) + dx, round(far.y) + dy], i = py * W + px;
            if (px >= 0 && px < W && py >= 0 && py < shore && open[i] && dither(px, py) < (1 - hypot(dx, dy) / halo) * light0 * 1.3) cells[i] = S.skies[16 + S.band[i]];
        }
        const long = kind === 'willow' ? 3100 : 2500, cool = part(age, 0, long), falls = q => (kind === 'willow' ? 13 : 7) * (q / 2000) ** 2, out = q => 1 - exp(-q / (kind === 'willow' ? 380 : 260));
        if (kind === 'gift') return paint(out(age), age);
        if (kind === 'heart') {
            for (let k = 0; k < 46; k += 1) { const [u, v] = heart(k / 46); for (let q = 2; q >= 0; q -= 1) if (age > q * 60) glow(x + u * reach * out(age - q * 60), far.y + v * reach * out(age - q * 60) + falls(age), (13 - q * 3) * (1 - cool ** 1.7) - (k + floor(ms / 170)) % 3, HUE.pink); }
            return;
        }
        for (let k = 0; k < 60; k += 1) {
            const inner = k % 3 === 0, turn = k / 60 * 2 * PI + lot(0.9) + (inner ? 0.05 : 0), deep = inner ? 0.3 + 0.3 * chance(k + far.n) : kind === 'ring' ? 1 : 0.82 + 0.18 * chance(k * 1.7 + far.n), own = inner ? second : hue;
            for (let q = 7; q >= 0; q -= 1) {
                const past = age - q * 45;
                if (past > 0) glow(x + cos(turn) * reach * deep * out(past), far.y + sin(turn) * reach * deep * out(past) * (kind === 'ring' ? 0.45 : 1) + falls(past), (14 - q * 1.6) * (1 - cool ** 1.7) - (cool > 0.4 && (k + floor(ms / 170)) % 3 === 0 ? 3 : 0), own);
            }
        }
        function paint(grown, time) {  // The gifted Pokémon once more
            const fades = part(time, 1900, light ? 3800 : 3100);
            dots.forEach((dot, n) => {
                const lost = chance(n * 0.37), [px, py] = [round(x + dot.x * 2 * grown + (light ? drift * time / 5000 : 0)), round(far.y + dot.y * 2 * grown + 5 * fades ** 2)];
                if (lost < fades) return;
                const old = lost < fades + 0.2 ? 1 : 0, spark = (n * 7 + floor(time / 170)) % 37 === 0;
                for (let b = 0; b < 2; b += 1) for (let a = 0; a < 2; a += 1) { const i = (py + b) * W + px + a; if (px + a >= 0 && px + a < W && py + b >= 0 && py + b < shore && open[i]) cells[i] = spark && !a && !b ? S.tones.white : dot.tones[max(0, (a || b ? 1 : 2) - old)]; }
            });
        }
    }
    const heart = u => { const a = u * 2 * PI; return [sin(a) ** 3, -(13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a)) / 16]; };
    function drawSkyLife(cells, s) {
        const {W, shore, light, ramps, clouds, skies, kept: {open, flier}} = S;
        const put = (x, y, tone) => { [x, y] = [round(x), round(y)]; const i = y * W + x; if (x >= 0 && x < W && y >= 0 && y < shore && open[i]) cells[i] = tone; };
        if (light) clouds.forEach(cloud => {
            const room = W + cloud.w + 30, x = (cloud.x + cloud.w + floor(s * cloud.pace / 1000)) % room - cloud.w;
            stampCloud(cloud, x, (i, tone) => { if (open[i]) cells[i] = skies[tone]; });
        }); else {
            drawStars(cells, null, open);
            // The last sparks sink and go out.
            S.embers.forEach(({x, y, hue, beat}, n) => {
                const k = s / (7000 + 24000 * chance(n + 0.77));
                if (k >= 1) return;
                const heat = (beat % 2 ? 13 : 10) * (1 - k), [px, py] = [round(x + 4 * k * sin(s / 1700 + n)), round(y + s * 0.0009)];
                if (heat < 2 || (heat < 5 && dither(px, py) > heat / 5)) return;
                put(px, py, ramps[hue * 16 + round(heat)]);
                if (beat % 4 === 0 && k < 0.5) [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([a, b]) => put(px + a, py + b, ramps[hue * 16 + round(7 * (1 - k))]));
            });
            const star = sometimes(s, 15000, 41000, 900, 0.62);
            if (star) for (let q = 0; q < 26; q += 1) { const k = star.k * 1.5 - q * 0.02; if (k > 0 && k < 1) put(W * (0.1 + 0.6 * star.lot(0.1)) + k * 74, 12 + 30 * star.lot(0.2) + k * 32, ramps[HUE.blue * 16 + max(3, 14 - floor(q / 2))]); }
        }
        const flock = sometimes(s, 13000, 47000, 21000, 0.29);
        if (flock) for (let n = 0; n < 3; n += 1) {  // They cross the sky, and with some luck the moon.
            const way = flock.n % 2 ? -1 : 1, k = flock.k, x = way > 0 ? lerp(-30, W + 24, k) : lerp(W + 30, -24, k), y = (W < 300 ? 16 : 34) + 6 * sin(k * 9) + [0, 7, 4][n];
            const shape = FLIERS[light ? 1 : 0][light && (s / 900 + n) % 3 > 1 ? 0 : floor(s / 210 + n * 0.7) % 2];
            shape.forEach((row, dy) => [...row].forEach((key, dx) => { if (key !== '.') put(x - way * n * 12 + dx, y + dy, flier[key]); }));
        }
    }

    // ---- In the town and on the river ----
    function drawStreet(cells, s) {
        const {W, shore, light, lit, unlit, kept: {windows, dim, walkers, lamplit}} = S, fill = (one, [pane, bar]) => { one.cells.forEach(i => { cells[i] = pane; }); one.bars.forEach(i => { cells[i] = bar; }); };
        if (!light) {
            // Lights go off, and on again.
            const dark = windows.map((one, n) => { const off = sometimes(s, 3000 + 52000 * chance(n + 0.1), 50000 + 40000 * chance(n + 0.3), 9000 + 12000 * chance(n + 0.6), n * 0.61); if (off) fill(one, off.ms < 180 || off.k > 0.985 ? dim : unlit); return Boolean(off); });
            // Somebody walks past one.
            const large = windows.filter((one, n) => !dark[n] && one.bottom - one.y > 5 && one.right - one.x > 5), passer = sometimes(s, 6000, 11000, 3600, 0.51);
            if (passer && windows.length) {
                const one = windows[floor(passer.lot(0.2) * windows.length)], tall = one.bottom - one.y;
                if (large.includes(one)) { const cx = lerp(one.x - 4, one.right + 4, passer.n % 2 ? passer.k : 1 - passer.k), inside = new Set(one.cells); for (let y = -3; y < tall; y += 1) for (let x = -3; x <= 3; x += 1) { const px = round(cx + x), py = one.bottom - tall + 4 + y, i = py * W + px; if ((y < 1 ? (y < -1 ? abs(x) === 2 : abs(x) < 3) : abs(x) < 3) && inside.has(i)) cells[i] = dim[1]; } }
            }
        }
        // Two and two they stroll along the quay, and stop now and then.
        [[1800, 0.17, ['her', 'mouse'], 1], [26000, 0.83, ['him', 'seed'], -1]].forEach(([first, seed, pair, way]) => {
            const walk = sometimes(s, first, 98000, 40000 + W * 60, seed);
            if (!walk) return;
            const stops = 5, u = walk.k - sin(walk.k * 2 * PI * stops) / (2 * PI * stops), going = 1 - cos(walk.k * 2 * PI * stops) > 0.22;
            pair.forEach((name, n) => {
                const x = lerp(-16, W + 16, way > 0 ? u : 1 - u) - way * n * 9, art = walkers[name][way > 0 ? 0 : 1][going ? floor(abs(x) / 2.5) % 2 : 0], foot = shore - 6;
                stampTown(art, round(x) - 4, foot - (n && going ? floor(x / 2) % 2 : 0), cells, lamplit);
                if (!n) { const lx = round(x) + way * 5, put = (dx, dy, tone) => { const px = lx + dx; if (px >= 0 && px < W) cells[(foot - 5 + dy) * W + px] = S.paint[TONES[tone]]; }; put(0, -1, 'wood1'); for (let dy = 0; dy < 3; dy += 1) for (let dx = -1; dx <= 1; dx += 1) put(dx, dy, dx || dy !== 1 ? 'red*' : 'red+'); }
            });
        });
    }
    function drawFish(cells, s) {  // Somebody in the river is curious, too.
        const now = sometimes(s, 8200, 23000, 2600, 0.33), {W, shore, kept: {fish, ring}} = S;
        if (!now) return;
        const x0 = W * (0.12 + 0.76 * now.lot(0.1)), y0 = shore + 32, way = now.n % 2 ? 1 : -1, k = part(now.ms, 0, 950), x = x0 + way * 26 * k, y = y0 + 6 - 27 * 4 * k * (1 - k), tilt = (k - 0.5) * -2.1;
        [[x0, 0], [x0 + way * 26, 850]].forEach(([cx, from]) => {  // Rings on the water
            const age = part(now.ms, from, from + 1500);
            if (age > 0 && age < 1) for (const wide of [4 + age * 16, age * 13 - 3]) for (let a = 0; a < 40 && wide > 2; a += 1) { const [px, py] = [round(cx + cos(a / 20 * PI) * wide), round(y0 + sin(a / 20 * PI) * wide * 0.28)]; if (px >= 0 && px < W && (px + py * 3 + a) % 5 > age * 4) cells[py * W + px] = ring; }
            const drops = part(now.ms, from, from + 480);
            if (drops > 0 && drops < 1) for (let n = 0; n < 6; n += 1) { const [px, py] = [round(cx + (n - 2.5) * 3.4 * drops), round(y0 - (7 + 5 * chance(n)) * 4 * drops * (1 - drops))]; if (px >= 0 && px < W) cells[py * W + px] = n % 2 ? S.tones.white : ring; }
        });
        if (k >= 1) return;
        for (let dy = 0; dy < fish.h; dy += 1) for (let dx = 0; dx < fish.w; dx += 1) {
            const tone = fish.cells[dy * fish.w + dx], px = round(x + (way > 0 ? 5 - dx : dx - 5)), py = round(y + dy - 3 - (5 - dx) * tilt * -0.55);
            if (tone && px >= 0 && px < W && py <= y0) cells[py * W + px] = fish.colors[tone];
        }
    }

    // ---- Those who watch ----
    const breathing = s => 1 - cos(s / 780);  // Of the big one: 0 to 2, about five seconds long
    function hatLife(s) {  // It slips, bit by bit, until he can't see anything any more. Then he pushes it up again.
        const now = sometimes(s, 6000, 27000, 12000, 0.77);
        if (!now) return {dx: 0, dy: 0, slant: 0, arm: 0, sinks: 0};
        const {ms} = now, slips = [500, 2300, 4200, 5900].reduce((sum, from) => sum + smooth(part(ms, from, from + 330)), 0) / 4, up = smooth(part(ms, 8100, 8350)), left = slips * (1 - up);
        return {dx: 5 * left, dy: 8 * left - 4 * hump(ms, 8100, 8700), slant: 4.4 * left, arm: smooth(part(ms, 7300, 7900)) * (1 - smooth(part(ms, 9500, 10300))), sinks: hump(ms, 7000, 8150) - hump(ms, 8150, 8600)};
    }
    function idle(one, s, far, past) {
        const {n, name} = one, {W, heavy, leaner, wearer} = S, id = one.image ? one.id : 0, it = {lean: 0, up: 0, tall: 1, wide: 1, dx: 0, pose: {}, arms: 0};
        const warm = part(s, 700, 5500), song = warm * smooth(clamp(0.6 + sin(s / 7300 - 0.4))), beat = s / 2700 * 2 * PI - n * 0.32, slow = sin(s / 2100), air = S.wind(one.x), late = 90 * ((n * 5) % 7);
        const glance = now => (now ? clamp((now.x - one.x) / W * 13, -3.2, 3.2) * smooth(part(now.ms, 600 + late, 1500 + late)) * (1 - smooth(part(now.ms, 3100 + late, 4300))) : 0);
        const breath = s > 1000 + n * 190 && sin(s / 940 + n * 1.9) > 0.3 ? 1 : 0, wow = far && one !== leaner ? far.ms - RISES - 60 - late * 0.6 : -1;
        if (name === 'slow') {  // He looks where the last rocket was. It is long gone.
            it.lean = glance(past);
            it.pose = {tail: round(3.6 * sin(s / 1500) * warm), breath: s > 1500 && sin(s / 1300) > 0.2 ? 1 : 0};
            return it;
        }
        if (name === 'heavy') {
            const sway = round(1.6 * song * sin(beat));
            it.pose = {breath: round(breathing(s)), left: -sway, right: sway, tail: sometimes(s, 8000, 9000, 420, 0.2) ? 2 : 0};
            return it;
        }
        it.lean = (2.3 * song * sin(beat) + glance(far)) + 1.6 * air;
        it.pose.breath = breath;
        if (wow > 0 && wow < 900 && (n % 3 !== 1)) it.up = 4 * hump(wow, 0, 330) + 2.4 * hump(wow, 380, 640);
        const flick = sometimes(s, 2500 + n * 700, 6500 + n * 300, 360, n * 0.37), wag = sometimes(s, 1800 + n * 400, 9000 + n * 500, 3300, n * 0.53);
        const wags = wag ? sin(wag.ms / 265) * there(wag.ms, 3300, 500) : 0;
        if (id === 25) Object.assign(it.pose, {left: flick && flick.n % 2 ? -3 : round(-1.4 * song * sin(beat)), right: flick && flick.n % 2 === 0 ? 3 : 0, tail: round(2.4 * wags)});
        if (id === 133) Object.assign(it.pose, {tail: round(3.4 * wags), left: flick ? -2 : 0, right: flick && flick.n % 2 ? -2 : 0});
        if (id === 194) Object.assign(it.pose, {left: round(2 * song * sin(beat)), right: round(-2 * song * sin(beat)), tail: round(3 * wags)});
        if (id === 4) Object.assign(it.pose, {flame: s > 200 ? 1 + floor(s / 240) % 6 : 0, tail: round(2.2 * slow * warm)});
        if (id === 722) { const tilt = sometimes(s, 4500, 9000, 4200, 0.71); it.pose.head = tilt ? round((tilt.n % 2 ? 3 : -3) * there(tilt.ms, 4200, 320)) : 0; }
        if (id === 393) it.pose.head = wow > 0 && wow < 1300 ? 0 : song > 0.4 && sin(beat * 2) > 0.5 ? 1 : 0;
        if (id === 175) it.lean *= 1.5;
        if (id === 54) it.pose.tail = round(2.4 * wags);
        if (id === 427) Object.assign(it.pose, {right: round(2.6 * sin(beat) * song + 2 * air), left: round(1.6 * song * sin(beat + 1))});
        if (id === 446) { const eats = sometimes(s, 3300, 12500, 4000, 0.9); it.pose.head = eats && floor(eats.ms / 230) % 2 && eats.ms % 1600 < 1150 ? 1 : 0; if (flick) it.pose[flick.n % 2 ? 'left' : 'right'] = 2; }
        if (!id && n % 4 === 1) { const waves = sometimes(s, 5000 + n * 800, 16000, 3600, n * 0.3); if (waves) Object.assign(it, {wave: there(waves.ms, 3600, 450), at: waves.ms}); }
        if (one === wearer) { const {sinks} = S.hatNow; it.tall *= 1 - 0.05 * sinks; it.lean *= 1 - 0.8 * S.hatNow.arm; }
        if (one === leaner) {  // He moves up to the big one, and dozes off.
            const nap = sometimes(s, 11500, 61000, 38000, 0.3);
            if (nap) {
                const {ms} = nap, gap = heavy.x - heavy.art.w / 2 - one.x - one.art.w / 2 + 9, moves = part(ms, 0, 1500) - part(ms, 35600, 37200), close = smooth(moves), asleep = smooth(part(ms, 2300, 3700)) * (1 - smooth(part(ms, 34600, 35300)));
                Object.assign(it, {dx: gap * close, lean: lerp(it.lean, 5, asleep), up: 3 * abs(sin(moves * PI * 3)) * (moves > 0 && moves < 1 ? 1 : 0) + (asleep > 0.9 ? 0.5 * round(breathing(s - 200)) : 0)});
                it.pose = {breath: asleep ? (sin(s / 1250) > 0 ? 1 : 0) : breath, head: round(2 * asleep), shut: asleep > 0.6 ? 1 : 0};
            }
        }
        return it;
    }
    function drawCrowd(cells, s) {
        const far = farRocket(s), past = s > 6000 ? farRocket(s - 4600) : null;
        S.hatNow = hatLife(s);
        S.rows.forEach(one => {
            Object.assign(one, {wave: 0}, idle(one, s, far, past));
            drawMember(cells, one);
            if (one.wave) { const arms = armsOf(one), side = one.x < S.W / 2 ? 0 : 1; if (arms) drawArm(cells, one, side, [arms.ears[side][0] + (side ? 3 : -3) + 2 * sin(one.at / 150), arms.ears[side][1] - 9], one.wave); }
            if (one !== S.wearer) return;
            const {dx, dy, slant, arm} = S.hatNow, side = one.flip ? -1 : 1, arms = armsOf(one);
            if (arm && arms?.brim) drawArm(cells, one, 1, [arms.brim[0], arms.brim[1] + dy * 1.2], arm);
            stamp(cells, S.lidArt, one.x + one.lean + side * -3 + side * dx, hatTop(one) - (one.pose.breath || 0) + dy, S.H, side * slant);
        });
    }
    // Fireflies in the evening, scraps of paper in the afternoon. One of them likes Slowpoke.
    function drawAir(cells, s) {
        const {W, H, bank, light, tones, kept: {fly}} = S, put = (x, y, tone) => { [x, y] = [round(x), round(y)]; if (x >= 0 && x < W && y >= 0 && y < H) cells[y * W + x] = tone; };
        const glow = (x, y, bright0) => { if (bright0 > 0.35) put(x, y, fly[bright0 > 0.6 ? 0 : 1]); if (bright0 > 0.75) [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([a, b]) => put(x + a, y + b, fly[2])); };
        const scrap = (x, y, turn, tone, size = 1) => { const flat = max(1, abs(sin(turn)) * 3) * size; for (let a = 0; a < 3 * size; a += 1) for (let b = 0; b < flat; b += 1) put(x + a, y + b, tone); };
        const colors = ['gift', 'reward', 'type-water', 'type-fire', 'type-psychic'].map(name => tones[name]);
        if (light) for (let n = 0; n < max(5, W / 42); n += 1) {
            const now = sometimes(s, 1500 + n * 1300, 17000 + n * 900, 13000, n * 0.43);
            if (!now) continue;
            const k = part(now.k, 0, 0.8), x = W * (now.lot(0.1) * 1.2 - 0.25) + 70 * k + 14 * sin(k * 7 + n) + 10 * S.wind(W * 0.4), y = lerp(-6, H - 5 - 11 * now.lot(0.2), k ** 1.1);
            scrap(x, y, k < 1 ? now.ms / 330 + n : 0.2, colors[n % 5], k < 1 ? 1 : 1 - part(now.k, 0.94, 1));
        } else for (let n = 0; n < max(4, W / 80); n += 1) {
            const home = (n + 0.2 + 0.6 * chance(n + 0.13)) / max(4, W / 80) * W;
            glow(home + 17 * sin(s / 2700 + n * 2) + 6 * sin(s / 1100 + n), bank - 9 - 22 * chance(n + 0.4) + 7 * sin(s / 1900 + n * 3), part(s, 2500, 7000) * (0.5 + 0.7 * sin(s / (1300 + 90 * n) + n * 1.7)));
        }
        const slow = S.crowd.find(one => one.name === 'slow' && one.image), guest = slow && sometimes(s, 9500, 44000, 24000, 0.57);
        if (!guest) return;
        const sits = placeOn(slow, 47, 15), comes = smooth(part(guest.k, 0, 0.2)), goes = smooth(part(guest.k, 0.82, 1)), x = sits[0] + 70 * (1 - comes) * cos(guest.k * 22) + goes * 90, y = sits[1] - 60 * (1 - comes) + 9 * sin(guest.k * 60) * (1 - comes) - goes * 60 + 8 * sin(goes * 9);
        if (light) scrap(x - 1, y, comes < 1 || goes ? guest.ms / 260 : 0.4, colors[0], goes > 0.9 ? 0.5 : 1); else glow(x, y, (0.75 + 0.3 * sin(guest.ms / 700)) * (1 - goes) * min(1, comes * 5));
    }

    function paintRest(s) {
        const {W, H, stage, kept: {base, near, from, start}} = S, cells = S.back.cells;
        S.clock = start + s;
        S.wind = windAt(s);
        cells.set(base);
        drawSkyLife(cells, s);
        drawFar(cells, farRocket(s));
        drawStreet(cells, s);
        drawStrings(cells);
        drawRiver();
        drawFish(cells, s);
        for (let i = from * W; i < W * H; i += 1) if (near[i]) cells[i] = near[i];
        drawCrowd(cells, s);
        drawBlades(cells);
        drawAir(cells, s);
        stage.back.putImageData(S.back.image, 0, 0);
    }

    GiftShow.add('fireworks', {
        title: 'Painted in the sky',
        get cell() { return innerWidth > 1700 ? 3 : 2; },
        async load(stage) { setUp(stage); await gather(stage); },
        wait,
        open,
        still(stage) {
            if (S?.stage !== stage) return;  // Closed before it was even set up
            Object.assign(S, {age: 9999, glow: 0, rays: 0, ring: 0, light0: 0, shake: 0, wave: 0, hop: null, hat: true, look: null, over: true, fallen: S.litter.length, papers: [], puffs: [], drops: [], flying: [], ups: [], surges: [], sparks: null});
            keepStill();
            paintRest(0);
        },
        rest(stage, t) { if (S?.kept) paintRest(soft(t)); },
    });
})();
