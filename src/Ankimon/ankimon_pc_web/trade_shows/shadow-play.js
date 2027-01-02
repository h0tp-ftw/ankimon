// Shadow play: a small theater. The player's Pokémon takes a bow in front of the curtain and leaps back
// through it. The curtain opens on a screen of lit paper, where it is a shadow now, on the road to a castle.
// The other one comes down from there. They meet, their colors shine through the paper, and they bow. The old
// one goes up to the castle, past the moon. The new one walks off the paper, and around the curtain into the light.
(() => {
    'use strict';

    // All colors go from dark to light. At night the theater is lit by its lamps, by day it stands on a meadow.
    const NIGHT = {
        paper: ['#1b0a1c', '#38142a', '#64262f', '#994232', '#cb6a35', '#ee9742', '#ffc163', '#ffe297', '#fff8d8'],
        cloth: ['#1c050f', '#360917', '#560f20', '#7c1829', '#a32832', '#c9423b', '#e8694a', '#ffa274'],
        gold: ['#3f2013', '#7d481d', '#c08031', '#f0bf57', '#fff0b0'],
        wood: ['#170a14', '#29131e', '#432023', '#623128', '#85482e', '#ab683a', '#d1934f', '#f3cb82'],
        stone: ['#120a1a', '#1e1126', '#2f1b35', '#472a44', '#664053', '#8f6062'],
        shadow: '#170816', head: '#0a0510', rim: ['#8a3f3a', '#3d1a2c'], mote: '#ffe9ae', dust: '#c98d5f', dim: 1,
    };
    const DAY = {
        paper: ['#2c2352', '#4b3a78', '#7a5596', '#b0749f', '#df9a93', '#f8c08a', '#ffdc9c', '#fff0c4', '#fffdf0'],
        cloth: ['#5f0f2e', '#841733', '#a82337', '#c7363d', '#e05148', '#f3775a', '#ffa07a', '#ffcba6'],
        gold: ['#7d4a1e', '#b97c2c', '#e5ae41', '#ffda74', '#fff8d2'],
        wood: ['#5d3532', '#7a4a3a', '#986043', '#b57b50', '#cf9863', '#e2b47b', '#f1cf9a', '#fdebc2'],
        stone: ['#6b4130', '#8a583c', '#ab734a', '#c8925d', '#dfb279', '#f3d3a0'],
        shadow: '#2a1f4d', head: '#2b3560', rim: ['#ffd98a', '#5f6a96'], mote: '#ffffff', dust: '#fff0cf', dim: 2.1,
    };

    // When each part begins, in milliseconds
    const LENGTH = 6500;
    const AT = {
        hop: 260, look: 480, bow: 720, part: 890, leap: 1080, in: 1310, shut: 1340, lamp: 1450,  // In front of the curtain
        open: 1600, hello: 1840, walk: 2010, other: 2230, stop: 2690, there: 2920, glow: 2950, greet: 3200, fade: 4680,  // On the paper
        cross: 4080, off: 4950, peek: 4980, out: 5200, land: 5820, up: 5560, wave: 6030,  // One goes up to the castle, the other one comes out.
        home: 7100, gate: 8060, close: 8380, lit: 9000,  // After the end: it goes in, and the lights go on.
    };

    const pack = ([r, g, b]) => ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
    const times = (count, make) => Array.from({length: count}, (_, i) => make(i));
    const soft = (k) => 0.5 - 0.5 * Math.cos(Math.PI * k);  // Slow at both ends, and never very fast
    const hump = (k) => (k <= 0 || k >= 1 ? 0 : Math.sin(Math.PI * k));
    const FOLD = times(64, (i) => { const k = i / 64; return k < 0.16 ? 0.25 - k * 1.5 : Math.sin(((k - 0.16) / 0.84) ** 0.8 * Math.PI) ** 0.8; });  // A deep crease and a round back

    const SHELL = ['....###....', '..##hdg##..', '.#gdhdgdd#.', '#hgdhdgdgd#', '#hgdhdgdgd#', '.#hgdgdgd#.', '..#######..', '.#ggggddd#.'];
    const POT = ['..m.m.m..', '.mlmgmlm.', '..mgm.g..', '.g.gg.gg.', '..gggggg.', '.#######.', '.#hggdd#.', '..#ggd#..', '..#####..'];
    const ROSE = ['..lmm...', '.lmdmm..', 'lmdlmdm.', 'mmlmdmm.', '.dmmmd..', '..ddd.g.', '...g.gg.', '...gg...', '....g...'];
    const LYING = ['..lmm......', '.lmdlm.....', 'lmdlmdm.gg.', 'mdmmdmmgg..', '.mmdmmdgggg', '..ddmd.....'];  // Once it is on the boards
    const TASSEL = ['..#..', '.#h#.', '#hhg#', '.#g#.', '#hgg#', '#hgg#', '#hgg#', '#h#g#', '.#.#.'];

    // A picture whose cells come from a function of x and y. 0 stays empty.
    function paint(stage, width, height, colorAt) {
        const target = stage.canvas(width, height), pen = target.getContext('2d'), picture = pen.createImageData(target.width, target.height), cells = new Uint32Array(picture.data.buffer);
        for (let y = 0, i = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1, i += 1) cells[i] = colorAt(x, y);
        pen.putImageData(picture, 0, 0);
        return target;
    }
    const drawMap = (pen, rows, colors, left, top, size = 1) => rows.forEach((row, y) => [...row].forEach((mark, x) => {
        if (colors[mark]) { pen.fillStyle = colors[mark]; pen.fillRect(Math.round(left) + x * size, Math.round(top) + y * size, size, size); }
    }));
    const disc = (pen, x, y, r) => { for (let dy = -Math.floor(r); dy <= r; dy += 1) { const half = Math.round(Math.sqrt(r * r - dy * dy)); pen.fillRect(Math.round(x) - half, Math.round(y) + dy, half * 2 + 1, 1); } };
    const cpuPen = (target) => target.getContext('2d', {willReadFrequently: true});  // For pictures that are read back all the time

    // ---------------- Where everything stands ----------------
    function layOut(stage) {
        const {W, H, home, light, clamp} = stage, r = Math.round;
        const side = light ? clamp(r(W * 0.1) - 6, 5, 80) : clamp(r(W * 0.075) - 4, 5, 48);
        const top = light ? clamp(r(H * 0.1), 10, 34) : clamp(r(H * 0.045), 5, 18);
        const back = home.y - clamp(r(H * 0.11), 16, 44), lip = home.y + r(H * 0.04) + 3, wide = W - 2 * side;
        const bunch = r(clamp(wide * 0.155, 15, 88)), swag = r(H * 0.145);
        const left = side + r(bunch * 0.6) + 4, up = top + r(swag * 0.72) + 4;
        const [pw, ph] = [W - 2 * left, back - 5 - up];
        const open = side + r(bunch * 1.05);  // Up to there the open curtain hides the floor on both sides.
        return {open, clear: W - 2 * open, side, top, back, lip, wide, bunch, swag, left, up, pw, ph, u: ph / 115, ground: ph - Math.max(6, r(ph * 0.075)), hang: back + r((home.y - back) * 0.35) - top};
    }

    // ---------------- What never moves ----------------
    function paintHall(stage, {ramps, at, pick}) {
        const {W, H, canvas, context, light, random, state: {colors}} = stage, {side, top, back, lip, left, up, pw, ph, swag, wide} = at;
        const base = canvas(W, H), pen = context(base), box = (color, x, y, w, h) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };
        const [deep, dark, mid, lit, bright] = colors.gold;
        if (light) {  // A summer day around the stage
            const horizon = back - Math.round(H * 0.06);
            pen.drawImage(stage.sky([[0, '#4aa5ea'], [0.5, '#8fcdf6'], [1, '#e3f5fd']], horizon), 0, 0);
            for (const [x, y, s] of [[0.02, 0.2, 1], [0.95, 0.12, 1.3], [0.98, 0.42, 0.8]]) {
                for (const [color, drop] of [['#cfe6f6', 2], ['#ffffff', 0]]) { pen.fillStyle = color; for (const [dx, dy, size] of [[-9, 2, 5], [0, 0, 8], [9, 1, 6], [16, 3, 4]]) disc(pen, x * W + dx * s, y * H + dy * s + drop, size * s); }
            }
            pen.fillStyle = '#8fc6cf';
            for (let x = 0; x < W; x += 1) pen.fillRect(x, horizon - Math.round(H * 0.05 * (1.4 + Math.sin(x / 19) + 0.5 * Math.sin(x / 7.3))), 1, H);
            for (let i = 0, x = -4; x < W + 8; i += 1, x += 9 + random() * 9) {
                const size = 8 + random() * H * 0.045, y = horizon - size * 0.5 + 4;
                for (const [color, shift, part] of [['#3a8060', 0, 1], ['#57a566', -0.18, 0.82], ['#86c96f', -0.36, 0.5]]) { pen.fillStyle = color; disc(pen, x + shift * size, y + shift * size, size * part); }
            }
            pen.drawImage(stage.sky([[0, '#a5dd77'], [0.35, '#7cc463'], [1, '#4b9a58']], H - horizon), 0, horizon);
            for (let i = 0; i < W * 0.9; i += 1) {
                const [x, y] = [Math.floor(random() * W), Math.floor(horizon + 5 + random() * (H - horizon - 5))];
                box(['#5fae58', '#c4ee8d', '#ffffff', '#ffd96b', '#f59ab0'][i % 9 > 4 ? i % 2 : i % 5], x, y, 1, i % 3 ? 1 : 2);
            }
        } else box(colors.stone[0], 0, 0, W, H);
        // Behind the curtain: darkness, and the frame of the screen
        box(light ? '#4a2436' : '#0e0613', side, top, wide, back - top);
        const [x0, y0, w, h] = [left - 4, up - 4, pw + 8, ph + 9];
        const [w0, w1, w2, w3, w4, w5, w6] = colors.wood;
        box(w1, x0, y0, w, h);
        for (const [x, y, across, down] of [[x0, y0, w, 1], [x0, y0 + h - 5, w, 1], [x0, y0, 1, h]]) box(w5, x, y, across, down);
        box(w3, x0 + 1, y0 + 1, w - 2, 2);
        box(w3, x0, y0 + h - 4, w, 2);
        box(w0, x0, y0 + h, w, 1);
        for (let x = x0 + 5; x < x0 + w - 5; x += 8) { box(lit, x, y0 + h - 4, 2, 2); box(dark, x + 1, y0 + h - 3, 1, 1); box(w4, x + 4, y0 + h - 3, 1, 1); }

        // In front of everything on the stage: the pelmet, the pillars, the edge of the stage and its lamps
        const frame = canvas(W, H), front = context(frame);
        const swags = Math.max(2, Math.round(wide / (swag * 1.7))), {cloth, gold, stone} = ramps;
        const pelmet = paint(stage, wide, swag + 8, (x, y) => {
            const place = ((x + 0.5) / wide) * swags, u = place - Math.floor(place), low = swag * (0.6 + 0.4 * Math.sin(Math.PI * u));
            const row = y - low;
            if (row > 4) return 0;
            if (row > 0) return row > 3 && x % 2 ? 0 : gold[(x % 2 ? 1 : 3) - (row > 2 ? 1 : 0)];
            if (row > -3) return gold[row > -1 ? 1 : row > -2 ? 3 : 2];
            const share = y / low, folds = 0.5 + 0.5 * Math.cos(Math.PI * 2 * (share ** 1.3 * 3.1 + 0.55));
            const crease = Math.min(1, Math.min(u, 1 - u) * 7);
            return pick(cloth, (light ? 0.8 : 0.3) + folds * 3.4 * (0.35 + 0.65 * crease) + share * 0.9, x, y);
        });
        front.drawImage(pelmet, side, top);
        const map = {'#': deep, h: bright, g: lit, d: dark};
        for (let i = 0; i <= swags; i += 1) drawMap(front, TASSEL, {...map, g: mid, h: lit}, side + (i / swags) * wide - 2.5, top + swag * 0.6 - 2);

        const post = light ? 6 : Math.max(5, side - 5), from = side - post;
        const pillar = paint(stage, post, lip - top + 4, (x, y) => {
            const across = (x + 0.5) / post, down = y / (lip - top), end = Math.min(y, lip - top + 3 - y);
            if (end < 9 && post > 8) return pick(gold, (end % 4 === 0 ? 0.2 : 1.6) + across * 2.2 - (end > 6 ? 1 : 0), x, y);
            const flute = post > 8 ? Math.abs(((x + 1) % 4) - 1.5) < 1 ? 0.6 : -0.5 : 0;
            return pick(stone, 0.4 + Math.sin(Math.PI * (0.12 + across * 0.7)) * 1.2 + across * 1.6 + flute + down * (light ? 0.6 : 1), x, y);
        });
        front.drawImage(pillar, from, top);
        front.save(); front.translate(W, 0); front.scale(-1, 1); front.drawImage(pillar, from, top); front.restore();
        const band = (color, x, y, width, height) => { front.fillStyle = color; front.fillRect(Math.round(x), Math.round(y), Math.round(width), Math.round(height)); };
        if (light) {  // The beam, with a garland and small flags in the colors of the two
            band(w1, from - 3, top - 7, W - 2 * from + 6, 8); band(w4, from - 3, top - 6, W - 2 * from + 6, 3); band(w6, from - 3, top - 7, W - 2 * from + 6, 1);
            for (let x = from - 2; x < W - from + 2; x += 1) {
                const y = top - 1 + Math.round(2 * Math.sin(((x - from) % 26) / 26 * Math.PI));
                band(['#2f7a4c', '#4da358', '#8fd06a'][(x * 7) % 3], x, y - (x % 2), 1, 3);
                if ((x - from) % 13 === 5) { band('#f7f3ff', x - 1, y - 1, 3, 3); band('#ffd257', x, y, 1, 1); }
            }
            const sag = (far) => Math.round(top - 5 + 9 * Math.sin(Math.min(1, far / Math.max(70, from)) * 2.5));
            for (const way of [-1, 1]) for (let far = 0; far < from + 2; far += 1) {
                const x = way < 0 ? from - 4 - far : W - from + 3 + far, n = far % 10, y = sag(far - n + 3);
                band(w1, x, sag(far), 1, 1);
                if (n < 7) band([stage.mine.color, '#fff6e0', stage.theirs.color, '#f2c14e'][Math.floor(far / 10) % 4], x, y + 1, 1, 8 - Math.abs(n - 3) * 2);
            }
        } else {  // A ledge with golden teeth
            band(colors.stone[1], 0, 0, W, top); band(lit, 0, top - 2, W, 1); band(dark, 0, top - 1, W, 1);
            for (let x = 1; x < W; x += 4) band(dark, x, top - 5, 2, 2);
        }
        // The edge of the stage
        const wideAt = light ? side - 9 : 0, high = Math.max(9, Math.round(H * 0.06));
        band(w5, wideAt, lip, W - 2 * wideAt, 1); band(w3, wideAt, lip + 1, W - 2 * wideAt, 2); band(w1, wideAt, lip + 3, W - 2 * wideAt, high); band(lit, wideAt, lip + 5, W - 2 * wideAt, 1); band(dark, wideAt, lip + 6, W - 2 * wideAt, 1);
        for (let x = wideAt + 3; x < W - wideAt - 8; x += 16) { band(w2, x, lip + 9, 12, high - 8); band(w0, x, lip + 9, 12, 1); band(w0, x, lip + 9, 1, high - 8); }
        if (!light) front.drawImage(stage.sky([[0, colors.stone[1]], [0.75, colors.head], [1, colors.head]], H - lip - 3 - high), 0, lip + 3 + high);  // The dark hall
        else for (let x = Math.max(0, wideAt); x < W - wideAt; x += 1) band('#3f8a52', x, lip + 2 + high - ((x * 5) % 3), 1, 4);
        // The lamps at the edge, seen from behind: shells of brass
        const lamps = [], count = Math.max(3, Math.round(wide / 34));
        for (let i = 0; i < count; i += 1) {
            const x = Math.round(side + ((i + 0.5) / count) * wide), color = i % 2 ? stage.mine.color : stage.theirs.color;
            lamps.push(x);
            if (light) drawMap(front, POT, {'#': colors.stone[0], h: colors.stone[5], g: colors.stone[3], d: colors.stone[1], m: stage.mix(color, 'white', 0.15), l: '#fff4c8'}, x - 4, lip - 6);  // By day, flowers
            if (light) drawMap(front, POT.slice(0, 5), {g: '#3f9350'}, x - 4, lip - 6);
            else drawMap(front, SHELL, map, x - 5, lip - 6);
        }
        return {base, frame, lamps};
    }

    // The boards of the stage, as how much lighter or darker than the others each cell is
    function paintBoards(stage, at, lamps) {
        const {W, random} = stage, {back, lip, side} = at, high = lip - back, tone = new Float32Array(W * high), lamp = new Float32Array(W * high), size = Math.max(11, high * 0.42);
        const boards = times(200, () => [random() - 0.5, random(), random()]);
        for (let y = 0, i = 0; y < high; y += 1) {
            const near = 0.72 + 0.28 * (y / high);
            for (let x = 0; x < W; x += 1, i += 1) {
                const place = (x - W / 2) / near / size + 100, n = Math.floor(place), into = (place - n) * size * near, [shade, joint, grain] = boards[n];
                tone[i] = shade * 0.9 + (into < 1 ? -1.7 : into < 2 ? 0.45 : 0) + (Math.sin(place * 23 + Math.sin(y * 0.22 + grain * 9) * 1.1) > 0.82 ? -0.5 : 0) + (Math.abs(y - joint * high * 1.6) < 0.6 ? -1.4 : 0) - (y < 2 ? 1 : 0);
                if (stage.light && (x < side - 9 * (y / high) - 1 || x > W - side + 9 * (y / high))) tone[i] = NaN;  // Beside the stage
                for (const at of lamps) lamp[i] += Math.exp(-(((x - at) / (6 + (high - y) * 0.45)) ** 2) - ((high - y) / high) * 2.1);
            }
        }
        return {tone, lamp, high};
    }

    // ---------------- Cut-outs for the screen ----------------
    // They only have shades of gray: how much light comes through the paper there. Only the two travelers are dark.
    function cutOut(stage, at) {
        const {canvas, random} = stage, {pw, ph, u, ground, clear} = at, scenery = {}, r = Math.round;
        const make = (w, h, gray, draw) => { const target = canvas(w, h), pen = cpuPen(target); pen.fillStyle = gray; draw(pen, target); return target; };
        const gone = (pen, draw) => { pen.globalCompositeOperation = 'destination-out'; draw(); pen.globalCompositeOperation = 'source-over'; };
        scenery.run = r(Math.min(pw * 0.3, 86));  // How far the ground goes by
        const ridge = (x, high, long, salt) => high * (1 + 0.34 * Math.sin(x / (long * u) + salt) + 0.16 * Math.sin(x / (long * 0.37 * u) + salt * 3));
        const row = (pen, width, height) => { for (let x = 0; x < width; x += 1) pen.fillRect(x, ph - r(height(x)), 1, ph); };
        const poplar = (pen, x, foot) => {
            const [high, half] = [(9 + random() * 9) * u, 2.2 * u];
            for (let y = 0; y < high; y += 1) { const w = Math.max(0, r(half * Math.sin(Math.min(1, (y + 1) / high) * Math.PI) ** 0.6)); pen.fillRect(r(x) - w, foot - r(high) - 2 + y, w * 2 + 1, 1); }
            pen.fillRect(r(x), foot - 5, 1, 6);
        };
        scenery.far = make(pw + scenery.run * 0.25 + 4, ph, '#d2d2d2', (pen, {width}) => {
            row(pen, width, (x) => ridge(x, ph * 0.33, 26, 2));
            pen.fillStyle = '#c0c0c0';
            row(pen, width, (x) => ridge(x, ph * 0.22, 17, 5));
        });
        // Everything on the middle roller: the tree at one end, and at the other one the castle on its hill
        const slip = scenery.slip = r(scenery.run * 0.5), cu = Math.min(u * 0.8, clear / 145), peak = pw / 2 + clear / 2 - 27 * cu, rise = stage.clamp(0.6 - 0.25 * (clear / ph), 0.27, 0.38);  // Higher in a narrow window, where the new one covers more of it
        scenery.hillAt = (x) => ph - r(ph * (0.14 + rise * Math.exp(-(((x - peak + 12 * cu) / Math.max(30, 62 * cu)) ** 2)) + 0.012 * Math.sin(x / (7 * u))));
        scenery.castleAt = [r(peak - 33 * cu), scenery.hillAt(r(peak)) + r(2 * cu)];  // Its left edge, and its foot
        scenery.windows = [[0, 41, 3, 6], [-5.6, 28.5, 2.2, 4.4], [0, 28.5, 2.2, 4.4], [5.6, 28.5, 2.2, 4.4], [-21, 30, 2, 4.4], [21, 33, 2, 4.4], [-21, 18, 2, 4], [21, 18, 2, 4]];  // How far from the middle, and how high
        const base = r(80 * cu);
        scenery.windowAt = ([x, y, w, h]) => { const half = r((w * cu - 1) / 2); return [scenery.middle + Math.sign(x) * r(Math.abs(x) * cu) - half, base - r(y * cu), half * 2 + 1, Math.max(1, r(h * cu))]; };
        [scenery.base, scenery.middle] = [base, r(peak) - scenery.castleAt[0]];
        const half = Math.max(3, r(7.4 * cu)), tall = Math.max(8, r(20 * cu));
        scenery.gate = {x: r(peak), y: scenery.castleAt[1], half, tall, rows: times(tall, (i) => (i >= half ? half : r(half * Math.sqrt(1 - (1 - (i + 0.6) / half) ** 2))))};  // An arch, row by row from its top
        const castle = make(66 * cu, base + 16 * cu, '#6a6a6a', (pen) => {
            const rect = (x, y, w, h) => pen.fillRect(r(x * cu), r(base - y * cu), Math.max(1, r(w * cu)), r(h * cu) + 1);
            const teeth = (x, y, w) => { for (let i = 0; i < w; i += 4) rect(x + i, y + 2.4, 2, 2.6); };
            const spire = (x, y, w, h, onion) => {
                for (let i = 0; i <= h * cu; i += 1) {
                    const k = i / (h * cu), part = onion ? w * (k < 0.35 ? 0.42 + 0.2 * Math.sin((k / 0.35) * 1.8) : 0.6 * (1 - (k - 0.35) / 0.65) ** 1.7) : w * 0.62 * (1 - k);
                    const cells = r(part * cu);
                    pen.fillRect(r(x * cu) - cells, r(base - y * cu) - i, cells * 2 + 1, 1);
                }
                rect(x, y + h + 5, 0.6, 6);
                for (let i = 0; i < 5 * cu; i += 1) pen.fillRect(r(x * cu) + 1 + i, r(base - (y + h + 5) * cu + i * 0.35), 1, Math.max(1, r(3 * cu - i * 0.6)));
            };
            const tower = (x, w, h, roof, onion) => { rect(x - w / 2, h, w, h + 40); rect(x - w / 2 - 1, h, w + 2, 2.4); spire(x, h, w, roof, onion); };
            rect(6, 22, 52, 60); teeth(6, 22, 52);
            tower(33, 13, 47, 17, true); tower(12, 9, 34, 15, false); tower(54, 9, 38, 15, false);
            pen.fillStyle = '#5c5c5c';  // The house of the gate stands in front of the rest.
            rect(22, 31, 22, 60); teeth(22, 31, 22);
            tower(21.5, 6, 30, 9, true); tower(44.5, 6, 32, 9, true);
            pen.fillStyle = '#8c8c8c';  // Cuts in the paper, where one part ends and the next one begins
            for (const [x, y, w, h] of [[24.6, 29, 0.6, 29], [40.8, 29, 0.6, 29], [25.8, 31.6, 14.4, 0.6], [17.6, 27, 0.6, 27], [47.8, 29, 0.6, 29], [7, 32, 10, 0.6], [49, 36, 10, 0.6], [28, 45, 10, 0.6]]) pen.fillRect(r(x * cu), r(base - y * cu), Math.max(1, r(w * cu)), Math.max(1, r(h * cu)));
            pen.fillStyle = '#4c4c4c';  // Dark windows, until somebody is at home
            for (const window of scenery.windows) pen.fillRect(...scenery.windowAt(window));
        });
        // A tree like lace
        const [high, size] = [ph * 0.44, 15 * u], middle = r(size * 1.8);
        const lace = make(middle * 2, ph, '#4c4c4c', (pen) => {
            for (let y = 0; y < high; y += 1) { const k = y / high; pen.fillRect(r(middle + Math.sin(k * 2.6) * 3 * u - (1.9 - k) * u), ground - y, Math.max(1, r((3.6 - k * 2.2) * u)) + (y < 3 ? 2 : 0), 1); }
            for (const [way, from] of [[-1, 0.42], [1, 0.52]]) for (let k = 0; k < 1; k += 0.03) pen.fillRect(r(middle + way * size * 0.7 * k), r(ground - high * from - (high * (1 - from) - size * 0.3) * k ** 0.8), Math.max(1, r(1.4 * u)), Math.max(1, r(1.4 * u)));
            // Every tuft of leaves covers a part of the ones behind it, and light falls through its cuts.
            for (const [dx, up, part] of [[-0.05, 1.62, 0.44], [0.52, 1.42, 0.46], [-0.6, 1.34, 0.48], [-1.06, 0.98, 0.42], [1.06, 1.02, 0.42], [0.06, 1.2, 0.56], [-0.56, 0.9, 0.46], [0.58, 0.88, 0.46], [0, 0.78, 0.4]]) {
                const [cx, cy, size1] = [middle + dx * size, ground - high + size * (0.95 - up), part * size], leaf = Math.max(1, r(u));
                disc(pen, cx, cy, size1);
                for (let a = 0; a < 6.28; a += 2.6 * u / size1) pen.fillRect(r(cx + Math.cos(a) * (size1 + 0.6 * u)), r(cy + Math.sin(a) * (size1 + 0.6 * u)), leaf, leaf);
                gone(pen, () => { for (const [ring, from, to] of [[0.74, 3.5, 5.9], [0.4, 3.7, 5.6]]) for (let a = from; a < to; a += 2.5 * u / (ring * size1)) pen.fillRect(r(cx + Math.cos(a) * ring * size1), r(cy + Math.sin(a) * ring * size1), leaf, leaf); });
            }
        });
        scenery.mid = make(pw + slip + 2, ph, '#8e8e8e', (pen, {width}) => {
            pen.translate(slip, 0);  // From here on, 0 is the left edge of the paper after the walk.
            pen.drawImage(castle, scenery.castleAt[0], scenery.castleAt[1] - base);
            for (let x = -slip; x < width - slip; x += 1) pen.fillRect(x, scenery.hillAt(x), 1, ph);
            for (let x = 4 * u - slip; x < pw / 2 - clear * 0.36; x += (8 + random() * 14) * u) poplar(pen, x, scenery.hillAt(r(x)) + 2);  // None behind the two where they meet
            pen.drawImage(lace, r((pw - clear) / 2 - 7 * u) - middle, 0);
        });
        // The ground: grass, flowers, and a border of diamonds
        const strip = r(pw + scenery.run);
        scenery.ground = make(strip, ph, '#242424', (pen) => {
            pen.fillRect(0, ground, strip, ph);
            for (let x = 0; x < strip; x += 1) { const high = (x * 13) % 7 < 3 ? r((1 + ((x * 29) % 11) / 3.4) * u) : 0; pen.fillRect(x, ground - high, 1, high); }
            for (let x = 9; x < strip; x += r((15 + random() * 26) * u)) {  // Flowers
                const high = r((4 + random() * 5) * u);
                pen.fillRect(x, ground - high, 1, high); pen.fillRect(x + 1, ground - r(high * 0.4), 2, 1);
                for (const [dx, dy] of [[0, -2], [-2, 0], [2, 0], [0, 2], [-1, -1], [1, -1], [-1, 1], [1, 1]]) pen.fillRect(x + dx, ground - high - 1 + dy, 1, 1);
            }
            gone(pen, () => { const middle = r((ground + ph) / 2) + 1, half = Math.max(1, r((ph - ground) * 0.24)); for (let x = 4; x < strip; x += half * 4 + 2) for (let dy = -half; dy <= half; dy += 1) pen.fillRect(x - half + Math.abs(dy), middle + dy, (half - Math.abs(dy)) * 2 + 1, 1); });
        });
        // The moon has craters, the sun has none.
        const wide = r(ph * 0.29);
        scenery.disc = make(wide * 2, wide * 2, '#dcdcdc', (pen) => { if (!stage.light) for (const [x, y, s] of [[0.62, 0.56, 0.2], [1.3, 0.42, 0.13], [1.42, 1.18, 0.26], [0.72, 1.36, 0.15], [1.02, 0.86, 0.09], [0.36, 0.98, 0.08]]) disc(pen, x * wide, y * wide, s * wide); });
        return scenery;
    }

    // ---------------- The shadows ----------------
    // A picture at another size, still in hard pixels: whole steps up, or smaller without holes in it
    function resized(stage, art, width, height) {
        const target = stage.canvas(Math.max(1, Math.round(width)), Math.max(1, Math.round(height))), pen = cpuPen(target), whole = target.width / art.width;
        pen.imageSmoothingEnabled = whole < 1 || whole % 1 > 0.01;
        pen.imageSmoothingQuality = 'high';
        pen.drawImage(art, 0, 0, target.width, target.height);
        const picture = pen.getImageData(0, 0, target.width, target.height);
        for (let i = 3; i < picture.data.length; i += 4) picture.data[i] = picture.data[i] > 118 ? 255 : 0;
        pen.putImageData(picture, 0, 0);
        return target;
    }

    // Nearly black, with a thin line of light in the color of its type around it. A little of the picture can
    // still be seen in the dark: a face, the folds of a wing.
    function shadowOf(stage, art, color, depth) {
        const {canvas, context, tinted} = stage, target = canvas(art.width + 2, art.height + 2), pen = context(target);
        const line = tinted(art, stage.mix(color, 'white', 0.3)), dark = tinted(art, stage.state.colors.shadow, depth);
        for (const [x, y] of [[0, 1], [2, 1], [1, 0], [1, 2]]) pen.drawImage(line, x, y);
        pen.globalCompositeOperation = 'destination-out';
        pen.drawImage(art, 1, 1);
        pen.globalCompositeOperation = 'source-over';
        pen.drawImage(dark, 1, 1);
        return target;
    }

    function prepare(stage, mon) {
        const {canvas, context, dither, cell, state: {scenery: {gate}, at}} = stage, width = mon.w * mon.fit, height = mon.h * mon.fit;
        // One and a half times as large, a pixel of the sprite is as large as a cell. Everything else fits on the fine layer.
        mon.rough = Math.abs((mon.unit * mon.fit) / cell - 1) < 0.01;
        mon.pixels = mon.rough ? 1 : cell / 2;  // How many pixels of its layer a cell has
        let plain = mon.art;
        if (mon.isBall) {  // Cut open along its line, or it is only a dark disc
            plain = canvas(44, 44);
            const pen = cpuPen(plain);
            pen.drawImage(mon.art, 0, 0);
            const {data} = pen.getImageData(0, 0, 44, 44);
            mon.cuts = [];
            for (let i = 0; i < 121; i += 1) { const [x, y] = [i % 11, Math.floor(i / 11)]; if (Math.hypot(x - 5, y - 5) <= 4.6 && data[(y * 4 * 44 + x * 4) * 4] < 40) mon.cuts.push([x * 4, y * 4]); }
        }
        const cutLine = (target, factor) => { if (mon.cuts) { const pen = context(target); pen.fillStyle = stage.mix(mon.color, 'white', 0.45); for (const [x, y] of mon.cuts) pen.fillRect(1 + Math.round(x * factor), 1 + Math.round(y * factor), Math.max(1, Math.round((x + 4) * factor) - Math.round(x * factor)), Math.max(1, Math.round((y + 4) * factor) - Math.round(y * factor))); } return target; };
        // From the shadow to its colors, in dots. `level` is how many eighths of its cells have their color.
        const inDots = (art, dark) => times(9, (level) => () => {
            const target = canvas(dark.width, dark.height), pen = context(target), dots = canvas(4, 4), colored = canvas(dark.width, dark.height), brush = context(colored);
            for (let i = 0; i < 16; i += 1) if (dither(i & 3, i >> 2) < level / 8) context(dots).fillRect(i & 3, i >> 2, 1, 1);
            if (level < 8) pen.drawImage(dark, 0, 0);
            brush.drawImage(art, 1, 1);
            brush.globalCompositeOperation = 'destination-in';
            brush.fillStyle = brush.createPattern(dots, 'repeat');
            brush.fillRect(0, 0, dark.width, dark.height);
            pen.drawImage(colored, 0, 0);
            return target;
        });
        // On the road to the castle it gets smaller and smaller: beside the castle, and in its gate, where it must fit in.
        mon.beside = Math.min(mon.fit * 0.8, (at.ph * 0.2) / mon.h, (at.clear * 0.17) / mon.w);
        mon.inside = Math.min(mon.beside * 0.8, (gate.tall * 0.76) / mon.h, (gate.half * 1.6) / mon.w);
        const drawn = new Map(), known = (key, make) => { if (!drawn.has(key)) drawn.set(key, make()); return drawn.get(key); };
        // The picture for a size, and how many of its pixels a cell has. Sizes go in steps of 5 percent.
        mon.shadowAt = (size, level) => {
            const step = size > mon.fit * 0.975 ? 0 : Math.round(Math.log(size / mon.fit) / Math.log(0.95)), pixels = step ? cell / 2 : mon.pixels;
            const makers = known(step, () => {
                const art = resized(stage, plain, width * 0.95 ** step * pixels, height * 0.95 ** step * pixels);
                return inDots(art, cutLine(shadowOf(stage, art, mon.color, step ? 0.95 : 0.87), art.width / 44));
            });
            return [known(`${step}/${level}`, makers[level]), pixels];
        };
        for (let level = 0; level < 9; level += 1) mon.shadowAt(mon.fit, level);  // All of them now, so that none is late
        for (let size = mon.fit; size > mon.inside * 0.94; size *= 0.95) { mon.shadowAt(size, 0); if (size > mon.fit * 0.4) mon.shadowAt(size, 8); }
    }

    // Draw a picture with the middle of its feet at x, y, in pixels of the layer. It leans the way it looks,
    // row by row, so that its pixels stay whole.
    function puppet(pen, image, x, y, {size = 1, right = false, lean = 0, high = 1, wide = 1} = {}) {
        const {width, height} = image, across = Math.round(width * size * wide), shift = (row) => -Math.round(lean * size * height * ((height - row) / height) ** 1.5), down = (row) => Math.round((row - height) * size * high);
        pen.save();
        pen.translate(Math.round(x), Math.round(y));
        if (right) pen.scale(-1, 1);
        for (let row = 0, end = 0; row < height; row = end) {
            end = lean ? row + 1 : height;
            while (end < height && shift(end) === shift(row)) end += 1;
            pen.drawImage(image, 0, row, width, end - row, shift(row) - Math.floor(across / 2), down(row), across, down(end) - down(row));
        }
        pen.restore();
    }

    // The heads in the first row, dark against the light of the stage
    async function seat(stage, at) {
        const {W, H, foot, canvas, random, rgb, state: {colors}} = stage, count = Math.max(4, Math.round(W / 43)), seats = [];
        const guests = (await Promise.all([25, 104, 133, 172, 52, 152, 7, 155, 300, 175].map((id) => stage.sprite(id)))).filter(Boolean);
        const plain = [0, 1, 2].map((ears) => { const target = canvas(30, 44), pen = target.getContext('2d'); disc(pen, 14, 20, 12); pen.fillRect(4, 26, 21, 18); if (ears) for (const x of [6, 22]) for (let y = 0; y < 14; y += 1) { const half = ears > 1 ? Math.round(3 * Math.sin((y + 2) / 6)) + 1 : Math.round(y / 3); pen.fillRect(x - half, y, half * 2 + 1, 1); } return target; });
        const heads = (guests.length ? guests : plain).map((art) => {
            const target = canvas(art.width, art.height), pen = cpuPen(target);
            pen.drawImage(art, 0, 0);
            const picture = pen.getImageData(0, 0, target.width, target.height), cells = new Uint32Array(picture.data.buffer), solid = Uint8Array.from(cells, (cell) => ((cell >>> 24) > 100 ? 1 : 0)), wide = target.width;
            const [head, rim, soft] = [colors.head, ...colors.rim].map((color) => pack(rgb(color)));
            const depth = new Int16Array(wide);  // How far below the light each cell is: only the top of a head has a bright line.
            solid.forEach((is, i) => { const x = i % wide; if (is) depth[x] += 1; cells[i] = is ? (i > wide * 19 ? head : depth[x] === 1 ? rim : depth[x] === 2 || !solid[i - 1] || !solid[i + 1] ? soft : head) : 0; });
            pen.putImageData(picture, 0, 0);
            return target;
        });
        for (let i = 0; i < count; i += 1) seats.push({art: heads[i % heads.length], x: Math.round(((i + 0.5) / count) * W + (random() - 0.5) * 10), y: Math.min(H - 16, foot + 2, at.lip + Math.round(H * 0.07)) + Math.round(random() * 6), flip: random() < 0.5, late: random()});
        return seats;
    }

    // ---------------- Movement ----------------
    // How bright the lamp behind the paper is. `glow`: rays come out of it, when the two meet and for the new one.
    function lampAt(stage, t) {
        const {span, ease, state: {at: {pw, ph}}} = stage, meet = soft(span(t, AT.glow - 40, AT.glow + 260)) - soft(span(t, AT.fade, AT.fade + 440)), arrive = 0.9 * soft(span(t, AT.land - 220, AT.land + 100)) * (1 - soft(span(t, AT.land + 200, LENGTH - 40)));
        const glow = Math.max(meet, arrive), swing = Math.sin(t / 1300) * pw * 0.009;
        return {x: pw * 0.5 + swing, y: ph * 0.4, r: ph * 0.285 * (1 + glow * 0.06), power: 0.13 + 0.87 * ease.out(span(t, AT.lamp, AT.lamp + 260)), glow, swing};
    }

    // Both shadows: x and y of their feet on the paper, their size, and how much of their colors can be seen (level, up to 8).
    // The old one comes first in the list, because it is the one further away.
    function shadows(stage, t) {
        const {mine, theirs, span, ease, lerp, state: {at, spots, scenery: {gate, hillAt, slip}}} = stage, {pw, u, ground, clear, bunch} = at, both = [];
        if (t < AT.shut + 180) return both;
        const step = (from, to) => (t > from && t < to ? Math.abs(Math.sin((t - from) / 95)) * 2.6 * u * Math.min(1, (t - from) / 90, (to - t) / 90) : 0), rock = (from, to) => (t > from && t < to ? Math.sin((t - from) / 95) * 0.025 : 0);
        const bow = (late) => 0.26 * soft(span(t, AT.greet + late, AT.greet + late + 150)) * (1 - soft(span(t, AT.greet + late + 220, AT.greet + late + 380)));
        const level = Math.round(8 * (span(t, AT.glow, AT.glow + 170) - span(t, AT.fade, AT.fade + 150))), rolled = soft(span(t, AT.walk, AT.stop));
        // Somebody who goes away at the same speed all the time gets smaller fast at first, and then slowly. `k`: 1 is in front, 0 far away.
        const near = (k, far) => (1 / lerp(1 / far, 1, k) - far) / (1 - far);

        const {x: wait, size: far} = stage.state.wait;
        const pose = {mon: mine, right: true, level, x: lerp(pw / 2, spots[0], rolled), y: ground + 2, size: mine.fit, lean: bow(0) + rock(AT.walk, AT.stop), up: step(AT.walk, AT.stop) + hump(span(t, AT.hello, AT.hello + 190)) * 5 * u};
        if (t >= AT.home) {  // It goes to the gate, and in. There it turns around once more.
            const go = span(t, AT.home, AT.gate), foot = hillAt(Math.round(wait)) + 2;
            Object.assign(pose, {x: lerp(wait, gate.x, ease.out(go)), y: lerp(foot, gate.y, ease.out(go)), size: lerp(far, mine.inside, soft(go)), right: go < 1, up: step(AT.home, AT.gate) * 0.5 + hump(span(t, AT.gate + 90, AT.gate + 250)) * 2 * u});
        } else if (t >= AT.cross) {
            const gone = span(t, AT.cross, AT.up), k = 1 - (gone * 0.5 + soft(gone) * 0.5), share = near(k, far / mine.fit), x = lerp(wait, spots[0], k);
            const jump = (from) => hump(span(t, from, from + 170)) * 4.5 * u;
            Object.assign(pose, {x, y: Math.max(hillAt(Math.round(x)) + 2, lerp(gate.y, ground + 2, share)), size: lerp(far, mine.fit, share), right: gone < 1, lean: rock(AT.cross, AT.up), up: step(AT.cross, AT.up) * lerp(0.6, 1, share) + jump(AT.wave) + jump(AT.wave + 190) + jump(AT.home - 420)});
        }
        if (t < AT.close + 480) both.push(pose);

        if (t > AT.other && t < AT.off) {
            const share = near(ease.out(span(t, AT.other, AT.there)), theirs.inside / theirs.fit), away = span(t, AT.cross + 110, AT.off), walk = away * away * (1.6 - 0.6 * away);
            both.push({
                mon: theirs, right: false, level, size: lerp(theirs.inside, theirs.fit, share), y: lerp(gate.y, ground + 1, share),
                x: lerp(lerp(gate.x + (1 - rolled) * slip, spots[1], share), pw / 2 - clear / 2 - bunch * 0.35 - theirs.w * theirs.fit * 0.5, walk),
                up: step(AT.other, AT.there) * lerp(0.4, 1, share) + step(AT.cross + 110, AT.off + 90) * 1.7, lean: bow(170) + rock(AT.other, AT.there) + rock(AT.cross + 110, AT.off),
            });
        }
        return both;
    }

    // The Pokémon on the stage itself, in its colors. `behind`: the curtain is in front of it.
    function onStage(stage, t) {
        const {home, mine, theirs, span, lerp, clamp, state: {at}} = stage, deep = at.back + 6;
        const leap = (pose, from, to, a, b, high) => { const k = span(t, from, to); return Object.assign(pose, {x: home.x, y: lerp(a.y, b.y, k), size: lerp(a.size, b.size, k), up: hump(k) * high, high: 1 + 0.07 * hump(k)}); };
        if (t < AT.shut + 190) {
            const front = {y: home.y, size: 1}, inside = {y: deep, size: mine.near}, pose = {mon: mine, x: home.x, up: 0, high: 1, right: false, behind: t > AT.in - 40, ...front};
            const dip = (at) => 0.1 * hump(span(t, at - 50, at + 60));
            if (t >= AT.leap) leap(pose, AT.leap, AT.in, front, inside, 11);
            else Object.assign(pose, {
                up: hump(span(t, AT.hop, AT.hop + 160)) * 7 + hump(span(t, AT.look, AT.look + 160)) * 7,
                lean: 0.26 * soft(span(t, AT.bow, AT.bow + 120)) * (1 - soft(span(t, AT.bow + 210, AT.bow + 330))),
                high: 1 - dip(AT.hop) - dip(AT.hop + 170) - dip(AT.look + 170) - 0.16 * soft(span(t, AT.leap - 70, AT.leap - 10)),
            });
            pose.right = t > AT.look + 60 && t < AT.in;  // To one side, to the other, and in the end it looks back.
            return pose;
        }
        if (t < AT.peek || t >= LENGTH) return null;
        // Around the edge of the paper: first it looks out from behind the curtain, then it comes to the front in leaps.
        const edge = at.side + at.bunch * 1.02, half = theirs.w / 2, first = edge - half + Math.min(half, 5 + half * 0.7), k = span(t, AT.out, AT.land), leaps = clamp(Math.round((home.x - first) / 62), 2, 4), last = k > 1 - 1 / leaps;
        const x = lerp(lerp(edge - half - 4, first, stage.ease.out(span(t, AT.peek, AT.peek + 130))), home.x, k), clears = (edge + half + 1 - first) / (home.x - first);  // When all of it is past the curtain
        return {
            mon: theirs, x, y: lerp(deep, home.y, span(k, Math.min(0.55, clears), 1)), behind: k < clears && k < 1, right: k < 1,
            up: Math.abs(Math.sin(Math.PI * leaps * k)) * (last ? 14 : 9), size: theirs.isBall ? 1 - 0.5 * k : 1,  // The engine shows a small ball in the end.
            lean: 0.1 * soft(span(t, AT.peek + 60, AT.peek + 160)) * (1 - span(t, AT.out - 40, AT.out + 60)),
            high: 1 - 0.13 * hump(span(t, AT.out - 80, AT.out + 20)) - 0.15 * hump(span(t, AT.land - 30, AT.land + 170)) + 0.07 * hump(span(t, AT.land + 170, AT.land + 360)),
        };
    }

    // Where the edges of both halves of the curtain are, row by row
    function moveCurtain(stage, t) {
        const {span, ease, state} = stage, {at, edges} = state, {bunch, hang, wide, side} = at, half = wide / 2, tie = 0.64;
        const drawn = (from) => soft(span(t, from + 330, from + 660)), swing = (from) => (t > from ? Math.sin((t - from) / 120) * Math.exp(-(t - from) / 330) : 0);
        const parted = ease.out(span(t, AT.part, AT.part + 220)) * (1 - ease.in(span(t, AT.shut, AT.shut + 170))) * state.parted;
        state.pinch = drawn(AT.open);  // The cord holds it.
        const shut = t < AT.open ? Math.abs(swing(AT.shut + 170)) * 3 : 0;
        for (const [n, way] of [1, -1].entries()) for (let y = 0; y < hang; y += 1) {
            const v = y / hang, k = ease.inOut3(span(t, AT.open + v * 110, AT.open + 450 + v * 110));  // Its lower part follows a little later.
            const wobble = swing(AT.open + 560) - (n ? 0 : 0.7 * swing(AT.peek));  // Somebody comes out behind the left one.
            const drape = v < tie ? 0.72 + 0.95 * (1 - v / tie) ** 1.7 : 0.72 + 0.3 * ease.out((v - tie) / (1 - tie));
            const open = bunch * (1.05 + (drape - 1.05) * state.pinch) + 5 * v * wobble + 0.9 * v * Math.sin(t / 1500 + v * 3 + way) * k;
            edges[n][y] = Math.min(half + 1, half + 1 + (open - half - 1) * k - parted * (0.08 + 0.92 * soft(Math.min(1, v / 0.4))) - shut * v);
            if (y === hang - 1) state.gap[n] = n ? wide + side - edges[n][y] + 2 : side + edges[n][y] - 2;
        }
        state.opened = Math.max(0, Math.min(1, (half + 1 - edges[0][hang >> 1]) / (half - bunch)));
    }

    // Only draw what the curtain doesn't hide
    function pastCurtain(stage, pen, draw) {
        const {cell, W, H, state: {at, edges}} = stage, s = cell / 2, {side, top, hang} = at;
        pen.save();
        pen.beginPath();
        for (let y = 0, end = 0; y < hang; y = end) {
            const [left, right] = [Math.floor(edges[0][y]), Math.floor(edges[1][y])];
            end = y + 1;
            while (end < hang && Math.floor(edges[0][end]) === left && Math.floor(edges[1][end]) === right) end += 1;
            const [x0, x1, y0, y1] = [Math.ceil((side + left) * s), Math.floor((W - side - right) * s), Math.round((top + y) * s), Math.round((top + end) * s)];
            if (x1 > x0) pen.rect(x0, y0, x1 - x0, y1 - y0);
        }
        pen.rect(Math.round(side * s), Math.round((top + hang) * s), Math.round((W - 2 * side) * s), H * s);  // Below its hem
        pen.clip();
        draw();
        pen.restore();
    }

    // ---------------- The light ----------------
    // What stands behind the screen, as shades: 170 lets all light through, and more is brighter.
    function setScene(stage, t, lamp) {
        const {span, light, state: {at, scenery, shade}} = stage, {pw, ph} = at, g = shade, r = Math.round;
        g.globalCompositeOperation = 'source-over';
        g.fillStyle = 'rgb(170,170,170)';
        g.fillRect(0, 0, pw, ph);
        const turn = t / 5200, wedge = (from, half, near, far) => { g.beginPath(); for (const [a, d] of [[from - half * 0.5, near], [from - half, far], [from + half, far], [from + half * 0.5, near]]) g.lineTo(lamp.x + Math.cos(a) * d, lamp.y + Math.sin(a) * d); g.fill(); };
        if (lamp.glow > 0.02) { g.fillStyle = `rgba(255,255,255,${(0.34 * lamp.glow).toFixed(3)})`; for (let i = 0; i < 12; i += 1) wedge((i / 12) * Math.PI * 2 + turn, 0.13, lamp.r, pw * 0.7); }
        if (light) { g.fillStyle = 'rgb(236,236,236)'; for (let i = 0; i < 16; i += 1) wedge((i / 16) * Math.PI * 2 - turn, i % 2 ? 0.05 : 0.085, lamp.r * 1.1, lamp.r * (i % 2 ? 1.26 : 1.42)); }
        g.globalCompositeOperation = 'multiply';
        g.drawImage(scenery.disc, r(lamp.x - lamp.r), r(lamp.y - lamp.r), r(lamp.r * 2), r(lamp.r * 2));
        g.fillStyle = 'rgb(90,90,90)';
        for (let y = 0; y < lamp.y - lamp.r; y += 1) g.fillRect(r(lamp.x - lamp.swing * (1 - (y + ph * 0.6) / (lamp.y - lamp.r + ph * 0.6))), y, 1, 1);  // It hangs on a string.
        const run = soft(span(t, AT.walk, AT.stop));
        g.drawImage(scenery.far, -r(run * scenery.run * 0.2), 0);
        g.drawImage(scenery.mid, -r(run * scenery.slip), 0);
        g.drawImage(scenery.ground, -r(run * scenery.run), 0);
    }

    // The two shadows. A sprite whose pixels are as large as a cell is drawn before the curtain, the other ones after it.
    function drawShadows(stage, both, rough) {
        const {g, fine, cell, state: {at}} = stage;
        for (const [i, {mon, x, y, up, right, lean, level, size}] of both.entries()) {
            const [image, pixels] = mon.shadowAt(size, level), pen = rough ? g : fine, one = rough ? 1 : cell / 2, gap = level > 3 ? 0 : Math.round(1.5 * one);
            const place = (dx = 0, dy = 0) => puppet(pen, image, Math.round((at.left + x) * one) + dx, Math.round((at.up + y - up) * one) + dy, {right: right && !mon.isBall, lean, size: one / pixels});
            if (!rough && i) {  // Light falls through between the two where one passes behind the other, so that they never become one dark shape.
                pen.globalCompositeOperation = 'destination-out';
                for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1], [0.7, 0.7], [-0.7, 0.7], [0.7, -0.7], [-0.7, -0.7]]) place(Math.round(dx * gap), Math.round(dy * gap));
                pen.globalCompositeOperation = 'source-over';
            }
            if (rough === (pixels === 1)) place();
        }
    }

    // The gate of the castle is full of light, until somebody has come home. Then its doors close.
    function drawGate(stage, t, shift) {
        const {g, span, state: {at, scenery: {gate, windows, windowAt, castleAt, base}, colors}} = stage, {x, y, half, tall, rows} = gate, doors = Math.round((half + 0.5) * soft(span(t, AT.close, AT.close + 420))), [left, top] = [at.left + x + shift, at.up + y - tall];
        g.save();
        g.beginPath();
        g.rect(at.left, at.up, at.pw, at.ph);
        g.clip();
        if (t > AT.lamp + 200) for (const [i, w] of rows.entries()) {  // The same lamp lights it.
            stage.dot(left - w - 1, top + i, colors.paper[1], w * 2 + 3, 1);
            stage.dot(left - w, top + i, colors.paper[i < 2 ? 5 : 7], w * 2 + 1, 1);
            if (w > 3) { stage.dot(left - w, top + i, colors.paper[5], 1, 1); stage.dot(left + w, top + i, colors.paper[5], 1, 1); }
            if (!doors) continue;
            for (const way of [-1, 1]) for (let from = 0; from < doors - (half - w); from += 1) stage.dot(left + way * (w - from), top + i, colors.paper[(from + half - w) % 3 === 2 || i % 7 === 5 ? 1 : 2], 1, 1);  // Boards
            if (doors > half) stage.dot(left, top + i, colors.paper[0], 1, 1);
        }
        if (doors > half) for (const way of [-1, 1]) stage.dot(left + way * 2, top + Math.round(tall * 0.55), colors.gold[3], 1, 1);
        for (const [i, window] of windows.entries()) if (t > AT.lit + i * 210) {  // One window after the other
            const [wx, wy, w, h] = windowAt(window);
            stage.dot(at.left + castleAt[0] + wx, at.up + castleAt[1] - base + wy, colors.window, w, h);
        }
        g.restore();
        return doors;
    }

    function lightScreen(stage, t, lamp, both) {
        const {g, state} = stage, {at, shade, figures, scenery, ramps, grain, screen, cells, bright, bayer, falloff} = state, {pw, ph, left, up} = at;
        setScene(stage, t, lamp);
        const gray = shade.getImageData(0, 0, pw, ph).data, paper = ramps.paper, top = paper.length - 1;
        const [r2, reach] = [lamp.r * lamp.r, 1 / (ph * ph * 1.9)], [lx, ly] = [Math.round(lamp.x), Math.round(lamp.y)], power = lamp.power * (1 + lamp.glow * 0.1);
        for (let y = 0, i = 0; y < ph; y += 1) {
            const dy = (y - ly) * (y - ly);
            for (let x = 0; x < pw; x += 1, i += 1) {
                const d2 = (x - lx) * (x - lx) + dy, value = (d2 < r2 ? 1 : falloff[Math.min(1023, (d2 * reach * 1023) | 0)]) * power * grain[i] * (gray[i * 4] / 170);
                cells[i] = paper[Math.min(top, (value * top + bayer[(y & 3) * 4 + (x & 3)]) | 0)];
                bright[i] = value;
            }
        }
        g.putImageData(screen, left, up);
        // Where they meet, light in both colors goes up.
        const since = t - AT.glow, shine = Math.min(1, since / 200) * (1 - stage.span(t, AT.fade - 100, AT.fade + 250));
        if (since > 0 && shine > 0) for (let i = 0; i < 22; i += 1) {
            const life = ((since + i * 131) % 900) / 900, x = at.left + at.pw / 2 + Math.sin(i * 2.4) * (state.space * 0.3 + (3 + life * 9) * at.u), y = at.up + at.ground - (2 + (i * 13) % 26 + life * 66) * at.u;
            if (life < 0.85 * shine) stage.dot(x, y, state.colors.sparks[i % 4], life < 0.4 ? 2 : 1);
        }
        state.doors = drawGate(stage, t, Math.round((1 - soft(stage.span(t, AT.walk, AT.stop))) * scenery.slip));
        g.save();
        g.beginPath();
        g.rect(at.side, 0, at.wide, stage.H);  // Nothing outside of the stage
        g.clip();
        drawShadows(stage, both, true);
        g.restore();
        if (!both.length) return;
        // They throw their shadows on the boards, too.
        const {width, height} = figures.canvas;
        figures.clearRect(0, 0, width, height);
        for (const {mon, x, y, up: lift, right, lean, size} of both) { const [image, pixels] = mon.shadowAt(size, 0); puppet(figures, image, x, y - lift - (ph - height), {right: right && !mon.isBall, lean, size: 1 / pixels}); }
        const shapes = figures.getImageData(0, 0, width, height).data;
        for (let i = 0, n = (ph - height) * pw; i < width * height; i += 1, n += 1) if (shapes[i * 4 + 3] > 99) bright[n] *= 0.15;
    }

    // The boards, lit by the lamps at the edge, the spotlight and the screen, which they reflect
    function lightFloor(stage, t, lamp, spot, dark) {
        const {W, g, span, state} = stage, {at, boards, floor, floorCells, ramps, bright, bayer, colors} = state, {tone, lamp: foots, high} = boards, {back, left, pw, ph} = at, wood = ramps.wood, top = wood.length - 1;
        const warm = 1.9 * span(t, 0, 260) * (1 + 0.05 * Math.sin(t / 310) + 0.03 * Math.sin(t / 97)), {gap} = state;
        for (let y = 0, i = 0; y < high; y += 1) {
            const row = (ph - 1 - Math.min(ph - 1, Math.floor(y * 1.7))) * pw, fade = (1 - y / high) * 3.1;
            for (let x = 0; x < W; x += 1, i += 1) {
                const board = tone[i];
                if (board !== board) { floorCells[i] = 0; continue; }  // NaN: beside the stage
                let value = colors.dim + board + foots[i] * warm;
                if (x >= left && x < left + pw && x > gap[0] && x < gap[1]) value += bright[row + x - left] * fade;
                if (spot) { const d = ((x - spot.x) / spot.rx) ** 2 + ((y + back - spot.y) / spot.ry) ** 2; if (d < 1) value += spot.power * (d < 0.72 ? 1 : 0.55); }
                for (const s of dark) { const d = ((x - s.x) / s.rx) ** 2 + ((y + back - s.y) / s.ry) ** 2; if (d < 1) value -= s.power * (1.15 - d * 0.6); }
                floorCells[i] = wood[value < 0 ? 0 : Math.min(top, (value + bayer[(y & 3) * 4 + (x & 3)]) | 0)];
            }
        }
        const {surface} = state;
        surface.getContext('2d').putImageData(floor, 0, 0);
        g.drawImage(surface, 0, back);
    }

    // One half of the curtain, with folds that get closer when it opens
    function drawCurtain(stage, g, t, way, lamp, spot) {
        const {W, state} = stage, {at, cloths, ramps, bayer, pinch, opened} = state, {side, top, bunch, hang} = at, {canvas, picture, cells} = cloths, {cloth, gold} = ramps;
        const across = canvas.width, tie = 0.64, folds = 6.5, left = way > 0, edge = state.edges[left ? 0 : 1];
        cells.fill(0);
        const light = stage.light ? 1.2 : 0.35, seam = 2.6 * Math.max(0, lamp.power - 0.3) * (1 - opened);  // Behind the closed curtain the lamp is on already.
        for (let y = 0; y < hang; y += 1) {
            const v = y / hang, end = Math.min(across, edge[y]), last = Math.floor(end), step = folds / end * 64, bend = Math.sin(v * 2.3 + way) * 14;
            const lit = light + v ** 3 * 2.1 - Math.max(0, 1 - v * 5.5) * 1.6 + (v > 0.97 ? -0.6 : 0), screen = lamp.power * opened * 1.7 * (1 - Math.abs(v - 0.45) * 0.8);
            const wy = y + top, sy = spot ? ((wy - spot.cy) / spot.r) ** 2 : 9;
            for (let x = 0; x < last; x += 1) {
                const shade = FOLD[((x * step + bend) | 0) & 63], from = last - 1 - x, wx = left ? side + x : W - side - 1 - x, b = bayer[(wy & 3) * 4 + (wx & 3)], i = y * across + (left ? x : across - 1 - x);
                if (hang - y <= 5 && y > 5) {  // The fringe
                    if (hang - y > 3 || (x + (hang - y > 1 ? 0 : 1)) % 2) cells[i] = gold[Math.min(4, (shade * 2 + (hang - y > 4 ? 1.6 : 0.6) + b) | 0)];
                    continue;
                }
                if (from > 0 && from < 4) { cells[i] = gold[Math.min(4, (1.2 + (y % 6 < 3 ? 1.2 : 0) + (from === 2 ? 0.7 : 0) + b * 0.6 + seam * 0.4) | 0)]; continue; }
                let value = lit + shade * 3.5 + (from < 14 ? screen * (1 - from / 14) + (from < 9 ? seam * (1 - from / 9) : 0) : 0);
                if (sy < 1) { const d = sy + ((wx - spot.x) / spot.r) ** 2; if (d < 1) value += spot.power * (d < 0.8 ? 0.68 : 0.36); }
                cells[i] = cloth[value < 0 ? 0 : Math.min(7, (value + b) | 0)];
            }
            // The cord
            if (pinch > 0) for (let row = -2; row <= 2; row += 1) {
                const x0 = Math.floor((end - 1) * pinch);
                for (let x = Math.max(0, x0 - 60); x < x0; x += 1) if (Math.round(hang * (tie - 0.045) + (x / Math.max(8, bunch * 0.72)) ** 2 * hang * 0.05) + row === y) cells[y * across + (left ? x : across - 1 - x)] = row === 2 ? cloth[0] : gold[[1, 3, 2, 0][(x + row + 40) & 3] + (row === -2 && (x & 3) === 1 ? 1 : 0)];
            }
        }
        canvas.getContext('2d').putImageData(picture, 0, 0);
        g.drawImage(canvas, left ? side : W - side - across, top);
        if (pinch >= 1) {  // The tassel at its end
            const x = bunch * 0.5 + Math.sin(t / 900 + way) * 0.8, y = top + hang * (tie - 0.02) + 1, [deep, , mid, bright, white] = state.colors.gold;
            drawMap(g, TASSEL, {'#': deep, h: white, g: bright, d: mid}, (left ? side + x : W - side - x - 5), y);
        }
    }

    // Roses from the first row. Each comes in a curve, bounces once and stays.
    function drawRoses(stage, t, landed) {
        const {front, state: {roses}} = stage;
        for (const {art, lying, from, to, high, start, flip} of roses) {
            const k = (t - start) / 560, hop = (t - start - 560) / 170;
            if (k <= 0 || k >= 1 !== landed) continue;
            const part = Math.min(1, k), x = from.x + (to.x - from.x) * (part * 0.94 + 0.06 * Math.min(1, Math.max(0, hop))), y = from.y + (to.y - from.y) * part - Math.sin(Math.PI * part) * high - hump(hop) * 3;
            const turned = part < 1 ? (Math.floor((t - start) / 80) % 2 === 0) !== flip : flip;
            front.save();
            front.translate(Math.round(x), Math.round(y));
            if (turned) front.scale(-1, 1);
            if (part < 1 && Math.floor((t - start) / 160) % 2) front.scale(1, -1);
            if (part < 1) front.drawImage(art, -4, -4); else front.drawImage(lying, -5, -5);
            front.restore();
        }
    }

    // Everything at a point in time, also after the end: the clock just goes on.
    function draw(stage, t) {
        const {g, fine, front, W, H, home, foot, theirs, light, span, ease, cell, state} = stage, {hall, at, colors} = state, s = cell / 2;
        const lamp = lampAt(stage, t), pose = onStage(stage, t), both = shadows(stage, t);
        const actor = pose || (t > AT.land ? {mon: theirs, x: home.x, y: home.y, up: 0, high: 1, size: theirs.isBall ? 0.5 : 1} : null);
        moveCurtain(stage, t);
        g.drawImage(hall.base, 0, 0);
        lightScreen(stage, t, lamp, both);

        let spot = null, dark = [];
        if (actor) {
            const {mon, size = 1} = actor, wide = Math.max(mon.w * size * 0.62, 17), own = mon === stage.mine, on = own ? span(t, 40, 220) * (1 - span(t, AT.leap + 60, AT.shut)) : span(t, AT.peek - 20, AT.peek + 140);
            spot = {x: actor.x, y: actor.y - 1, rx: wide + 8, ry: Math.max(5, wide * 0.24) + 2, cy: actor.y - mon.h * size * 0.5, r: Math.max(mon.h * size * 0.72, wide) + 9, power: (light ? 1.1 : 2.3) * on};
            const lift = 1 - Math.min(0.5, actor.up / 40);
            dark = [{x: actor.x, y: actor.y + 0.5, rx: Math.max(5, mon.w * size * 0.42) * lift, ry: Math.max(2, mon.w * size * 0.075) * lift, power: 3.2 * lift}];
            if (own && actor.behind) [spot, dark] = [null, on ? dark : []];
        }
        for (const {to, start} of state.roses) if (t > start + 560) dark.push({x: to.x, y: to.y - 0.5, rx: 4.5, ry: 1.6, power: 1.8});
        lightFloor(stage, t, lamp, spot, dark);
        for (const way of [1, -1]) drawCurtain(stage, g, t, way, lamp, spot);

        const figure = () => puppet(fine, pose.mon.art, pose.x * s, (pose.y - pose.up) * s, {size: pose.mon.unit * (pose.size || 1) / 2, right: pose.right && !pose.mon.isBall, lean: pose.lean, high: pose.high, wide: 2 - pose.high});
        if (both.length || pose?.behind) pastCurtain(stage, fine, () => {
            fine.save();
            if (state.doors) {  // Between the doors
                const {gate} = state.scenery, wide = gate.half - state.doors + 0.5;
                fine.beginPath();
                fine.rect(Math.round((at.left + gate.x - wide + 0.5) * s), 0, Math.max(0, Math.round(wide * 2 * s)), H * s);
                fine.clip();
            }
            drawShadows(stage, both, false);
            fine.restore();
            if (pose?.behind) figure();
        });
        // Dust in the light of the lamp
        for (const [i, mote] of state.motes.entries()) {
            const share = (mote.y - t * mote.speed) % 1, y = at.up + at.swag * 0.4 + ((share + 1) % 1) * at.ph * 1.05, x = at.left + mote.x * at.pw + Math.sin(t / 1100 + i) * 5;
            if (lamp.power > 0.9 && state.opened > 0.9 && x > state.gap[0] + 8 && x < state.gap[1] - 8 && y < at.back && Math.sin(t / 700 + i * 2) > -0.3) stage.dot(x, y, colors.mote, 1);
        }
        if (pose && !pose.behind) figure();
        for (const [when, x, y] of [[AT.land, home.x, home.y], [AT.look + 160, home.x, home.y]]) {  // Dust where it lands
            const part = span(t, when - 20, when + 330), mon = when === AT.land ? theirs : stage.mine;
            if (part > 0 && part < 1) for (let i = 0; i < 10; i += 1) {
                const way = i % 2 ? 1 : -1, n = i >> 1, far = mon.w * (mon.isBall ? 0.12 : 0.26) + [1, 7, 3, 11, 5][n] * ease.out(part) * 1.7, up = [0, 1, 4, 2, 7][n] * ease.out(part), left = part + n * 0.06;
                if (left < 0.45) stage.dot(x + way * far - 1, y - up, colors.dust, 3, 1, front);
                if (left < 0.95) stage.dot(x + way * far, y - up - 1, colors.dust, 1, left < 0.45 ? 3 : 1, front);
            }
        }

        drawRoses(stage, t, true);
        front.drawImage(hall.frame, 0, 0);
        if (!light) for (const [i, x] of hall.lamps.entries()) {  // The light of the lamps at the edge comes on from the middle, and flickers a little.
            const late = Math.abs(i - (hall.lamps.length - 1) / 2) * 34, size = 8.5 * ease.out(span(t, late, late + 180)) + Math.sin(t / 190 + i * 2.1) * 0.7 + Math.sin(t / 83 + i) * 0.4;
            for (let y = 0; y < size; y += 1) for (let dx = -10; dx <= 10; dx += 1) {
                const k = 1 - Math.hypot(dx * 0.9, y) / size, py = at.lip - 7 - y;
                if (k > stage.dither(x + dx, py) * 0.8) stage.dot(x + dx, py, colors.gold[k > 0.66 ? 4 : k > 0.36 ? 3 : 2], 1, 1, front);
            }
        }
        drawRoses(stage, t, false);
        for (const {art, x, y, flip, late} of state.seats) {
            const cheer = hump((((t - AT.land - late * 190) % 230) + 230) % 230 / 230) * (t > AT.land + late * 190 && t < AT.land + late * 190 + 690 ? 5 : 0), sway = Math.round(Math.sin(t / 900 + late * 9) * 0.8);
            front.save();
            front.translate(x + sway, Math.round(y - cheer) + (H - foot > 45 ? 6 : 0));
            if (flip) front.scale(-1, 1);
            front.drawImage(art, -Math.round(art.width / 2), 0);
            front.restore();
        }
    }

    TradeShow.add('shadow-play', {
        title: 'Shadow play',
        cell: 3,
        length: 6500,  // LENGTH
        rate: 60,

        async load(stage) {
            const {W, H, home, theirs, mine, light, canvas, random, rgb, mix, dither, clamp, state} = stage;
            const colors = state.colors = light ? DAY : NIGHT, at = state.at = layOut(stage), {pw, ph, u, lip, wide, hang} = at;
            const bayer = state.bayer = Float32Array.from(times(16, (i) => dither(i & 3, i >> 2)));
            const ramps = state.ramps = Object.fromEntries(['paper', 'cloth', 'gold', 'wood', 'stone'].map((name) => [name, Uint32Array.from(colors[name], (color) => pack(rgb(color)))]));
            const pick = (ramp, value, x, y) => ramp[clamp(Math.floor(value + bayer[(y & 3) * 4 + (x & 3)]), 0, ramp.length - 1)];
            state.hall = paintHall(stage, {ramps, at, pick});
            state.boards = paintBoards(stage, at, state.hall.lamps);
            // How large their shadows are: as large as the paper and the space between them allow, and in whole pixels.
            const {clear} = at, steps = (size) => [2, 1.5, 1].find((step) => size > step - 0.05) || size, tall = (mon) => (ph * 0.78) / mon.h, least = Math.max(9, clear * 0.1);
            const common = steps(Math.min((clear - least) / (mine.w + theirs.w), tall(mine), tall(theirs), mine.isBall ? 1.5 : 2));
            for (const [mon, other] of [[mine, theirs], [theirs, mine]]) {
                const more = steps(Math.min(common * 1.35, tall(mon), 2));  // A small one is a little larger next to a large one.
                mon.fit = !mon.isBall && mon.w < other.w * 0.6 && mon.w * more + other.w * common < clear - least * 1.6 ? more : common;
                mon.near = Math.min(1, (clear * 0.86) / mon.w);  // Behind the curtain, it has to fit through it.
            }
            const [mw, tw] = [mine.w * mine.fit, theirs.w * theirs.fit], space = state.space = clamp((clear - mw - tw) * 0.28, least, clear * 0.2);
            const shift = clamp(0, mw + space / 2 - clear / 2, clear / 2 - tw - space / 2);  // The moon stands between them, if there is room for that.
            state.spots = [pw / 2 + shift - (space + mw) / 2, pw / 2 + shift + (space + tw) / 2];
            state.parted = Math.min((mine.w * mine.near) / 2 + 8, wide / 2 - at.bunch * 1.02);
            [state.edges, state.gap] = [[new Float32Array(hang), new Float32Array(hang)], [0, W]];
            state.scenery = cutOut(stage, at);
            for (const mon of [mine, theirs]) prepare(stage, mon);
            // The old one waits on the hill beside the castle. Where a tall new one would cover it there, it waits in front of the gate.
            const {gate, castleAt, hillAt} = state.scenery, half = (mine.w * mine.beside) / 2, beside = Math.min(castleAt[0] - half * 0.6 - 2 * u, gate.x - gate.half - half - 2);
            const covered = !theirs.isBall && beside - half < pw / 2 + theirs.w * 0.5 && at.up + hillAt(Math.round(beside)) > home.y - theirs.h - 3;
            state.wait = covered ? {x: gate.x, size: Math.min(mine.beside, mine.inside * 1.45)} : {x: beside, size: mine.beside};
            [state.shade, state.figures] = [cpuPen(canvas(pw, ph)), cpuPen(canvas(pw, Math.min(ph, Math.ceil(state.boards.high * 1.7) + 2)))];
            state.screen = state.shade.createImageData(pw, ph);
            state.cells = new Uint32Array(state.screen.data.buffer);
            state.bright = new Float32Array(pw * ph);
            // From the lamp to the corners it gets darker. The paper has seams, fibers and old edges.
            state.falloff = Float32Array.from(times(1024, (i) => 0.33 + 0.53 * Math.exp(-(i / 1023) * 7)));
            const seam = Math.ceil(pw / Math.max(3, Math.round(pw / 90) | 1));  // An odd number of strips: no seam in the middle
            state.grain = Float32Array.from({length: pw * ph}, (_, i) => {
                const x = i % pw, y = Math.floor(i / pw), edge = Math.min(x, y, pw - 1 - x, ph - 1 - y);
                return (x % seam === 0 && x ? 0.9 : 1) * (edge < 2 ? 0.75 : edge < 6 * u ? 0.92 : 1) * (Math.sin(x * 12.9 + Math.floor(y / 3) * 78.2) > 0.985 ? 0.93 : 1);
            });
            state.floor = state.shade.createImageData(W, state.boards.high);
            state.floorCells = new Uint32Array(state.floor.data.buffer);
            state.surface = canvas(W, state.boards.high);
            const cloth = canvas(Math.ceil(wide / 2) + 1, hang), picture = state.shade.createImageData(cloth.width, cloth.height);
            state.cloths = {canvas: cloth, picture, cells: new Uint32Array(picture.data.buffer)};
            state.seats = await seat(stage, at);
            state.motes = times(Math.round(pw / 13), () => ({x: random(), y: random(), speed: 0.00002 + random() * 0.00003}));
            colors.window = mix(mine.color, '#fff3c4', 0.7);
            colors.sparks = [mix(mine.color, 'white', 0.45), colors.mote, mix(theirs.color, 'white', 0.45), '#ffffff'];
            const petal = (color) => { const [r, g, b] = rgb(color); return Math.max(r, g, b) - Math.min(r, g, b) < 50 || (g > r + 20 && g > b + 20) ? '#f3dca0' : color; };  // No gray roses, and no green ones
            const petals = [petal(theirs.color), '#e2404a', petal(mine.color), light ? '#ffffff' : '#ffd0c4'];
            const count = clamp(Math.round(W / 34), 5, 13);
            state.roses = times(count, (i) => {
                const way = i % 2 ? 1 : -1, color = petals[i % 4], art = canvas(8, 9), lying = canvas(11, 6);
                for (const [target, rows] of [[art, ROSE], [lying, LYING]]) drawMap(target.getContext('2d'), rows, {l: mix(color, 'white', 0.45), m: mix(color, 'white', 0.06), d: mix(color, 'black', 0.4), g: light ? '#3c8a4c' : '#4f9a58'}, 0, 0);
                const beside = Math.min(theirs.w * (theirs.isBall ? 0.25 : 0.5) + 9, W / 2 - at.side - 28), x = Math.round(home.x + way * (beside + ((Math.floor(i / 2) + random() * 0.8) / Math.ceil(count / 2)) * Math.max(4, Math.min(count * 6.5, W / 2 - at.side - 6 - beside))));
                return {art, lying, to: {x, y: home.y + Math.round((random() - 0.6) * 11) + 2}, from: {x: x + way * (12 + random() * 40), y: lip + 26}, high: H * (0.2 + random() * 0.12), start: 5600 + i * 24 + random() * 60, flip: random() < 0.5};
            });
        },

        play: draw,
        still(stage) { draw(stage, LENGTH); },
        rest(stage, t) { draw(stage, LENGTH + t); },
    });
})();
