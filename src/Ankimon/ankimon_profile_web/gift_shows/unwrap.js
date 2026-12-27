// The whole window is the present. A roll of paper runs out under the pop-up, and its corners
// are folded over it, but won't stay there. Then the sheet is folded over everything, tied up with a gold ribbon, and
// looks quite harmless, until somebody inside wants to get out.
//
// The picture is made of codes: a color of COLORS and one of five tones of it, from shade to
// light. So paper stays paper, however it is bent, lit or torn. The codes become colors at last.
(() => {
    'use strict';
    const {abs, atan2, ceil, cos, exp, floor, hypot, max, min, PI, round, sign, sin, sqrt} = Math;
    const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
    const lerp = (from, to, k) => from + (to - from) * k;
    const span = (t, from, to) => clamp((t - from) / (to - from));
    const wave = (t, from, to) => sin(span(t, from, to) * PI);  // Up and down again
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);

    // When what happens, in ms after the sheet lies there
    const FOLDS = [0, 170, 340, 510], FOLDED = 760;  // Left, right, bottom, top
    const ACROSS = 720, DOWN = 940, TIGHT = 1200, BOW = 1330;
    const POKES = [2080, 2400], RIP = 2740, SNAP = 4080, GASP = 4260, CRACK = 4860, BURST = 5330;
    const [HANG, HOP, LEAVE, FALL, LAND] = [180, 290, 780, 1090, 1420].map(ms => BURST + ms);
    const WORDS = LAND + 60, PLOP = LAND + 580, DONE = LAND + 1220;

    // ---- Colors ----
    const TONES = 5;
    const COLORS = ['none', 'paper', 'stripe', 'star', 'pale', 'dash', 'back', 'grid', 'sheet', 'rule', 'torn', 'ink', 'gold', 'hem', 'fold', 'table', 'table2', 'dark', 'dark2', 'lid', 'eye', 'iris', 'pupil', 'glow', 'sun', 'ray', 'ray2', 'shade', 'air'];
    const C = Object.fromEntries(COLORS.map((name, n) => [name, n * TONES + 2]));
    const SHIFT = [-2, -1, 0, 1, 2].map(by => Uint8Array.from({length: 256}, (_, code) => (code < TONES ? 0 : code - code % TONES + clamp(code % TONES + by, 0, TONES - 1))));
    const shift = (code, by) => SHIFT[clamp(by, -2, 2) + 2][code];

    function mixColors({light, rgb}) {
        const mix = (one, two, k) => { const [a, b] = [one, two].map(c => (Array.isArray(c) ? c : rgb(c))); return a.map((part, n) => lerp(part, b[n], k)); };
        const page = rgb('bg-dark'), gift = rgb('gift'), gold = mix('#ffc62e', light ? '#ffb000' : 'reward', 0.3);
        const ink = light ? mix(gift, 'black', 0.62) : mix(gift, 'black', 0.84);
        const paper = light ? mix('gift-glow', '#8a4bf0', 0.35) : mix('gift-glow', '#2a0a78', 0.4);
        // [color, its shade, its light]
        const all = {
            none: [[0, 0, 0]],
            paper: [paper, light ? '#5a1fc0' : '#1b0750', light ? 'white' : '#e79bff'],
            stripe: [mix(paper, light ? 'white' : '#c070ff', light ? 0.13 : 0.11), light ? '#5a1fc0' : '#1b0750', light ? 'white' : '#e79bff'],
            star: [gold, '#8a3a10', 'white'], pale: [mix(gift, 'white', light ? 0.92 : 0.72), light ? '#8a4bf0' : '#3a1290', 'white'], dash: [mix(paper, ink, 0.45), ink, paper],
            back: [light ? mix('gift-plate', 'white', 0.45) : mix('#cbbaf0', page, 0.1), light ? '#8f6bd0' : '#3b2270', 'white'],
            grid: [light ? mix('gift-plate', gift, 0.12) : mix('#cbbaf0', page, 0.26), light ? '#8f6bd0' : '#3b2270', 'white'],
            sheet: [light ? mix('gift-plate', 'white', 0.45) : mix('#b9a4e0', page, 0.44), light ? '#8f6bd0' : '#1b0f3a', 'white'], rule: [light ? mix('gift-plate', gift, 0.12) : mix('#b9a4e0', page, 0.55), light ? '#8f6bd0' : '#1b0f3a', 'white'],
            torn: [light ? [255, 255, 255] : mix('white', gift, 0.08), light ? '#a98be0' : '#6b4fb0', 'white'], ink: [ink],
            gold: [gold, '#a04a08', '#fffbe0'], hem: [mix(gold, '#b85c08', 0.42), '#7a3206', gold], fold: [mix(gold, '#8a3208', 0.66), '#4a1408', gold],
            table: [light ? mix(page, gift, 0.1) : mix(page, gift, 0.1)], table2: [light ? mix(page, gift, 0.2) : mix(page, gift, 0.03)],
            dark: [light ? mix(gift, 'black', 0.55) : mix(gift, 'black', 0.88)], dark2: [light ? mix(gift, 'black', 0.4) : mix(gift, 'black', 0.78)], lid: [mix(gift, 'black', light ? 0.12 : 0.5), 'black', 'white'],
            eye: [[255, 255, 255], '#b9a4e8', 'white'], iris: [mix(gift, '#3a0ca0', 0.35), 'black', '#ff9bf0'], pupil: [mix(gift, 'black', 0.9)],
            glow: [[255, 252, 232], gold, 'white'], sun: [mix(gold, 'white', 0.3), '#d97a10', 'white'],
            ray: [light ? mix('#ffe58a', 'white', 0.25) : mix(gold, page, 0.38)], ray2: [light ? mix('gift-plate', 'white', 0.35) : mix(mix(gift, gold, 0.35), page, 0.68)],
            shade: [light ? mix('gift-plate', gift, 0.45) : mix(gift, 'black', 0.9)],  // Of the paper on the pop-up
            air: [light ? mix('gift-plate', 'white', 0.62) : page],  // Behind the rays in light mode, where the page is gray
        };
        const table = new Uint32Array(256);
        COLORS.forEach((name, n) => {
            const [color, shade = color, shine = color] = all[name];
            [mix(color, shade, 0.62), mix(color, shade, 0.34), mix(color, color, 0), mix(color, shine, 0.34), mix(color, shine, 0.66)].forEach(([r, g, b], tone) => {
                table[n * TONES + tone] = n ? (255 << 24 | round(b) << 16 | round(g) << 8 | round(r)) >>> 0 : 0;
            });
        });
        return {table, ink: `rgb(${ink.map(round).join()})`};
    }

    // ---- What is printed on the paper: a tile of 64 x 64 that fits to itself on all sides ----
    const PRINTS = {
        star: ['.......#.......', '.......#.......', '......#o#......', '......#o#......', '.....##o##.....', '#######oo######', '.######oooooo#.', '..#####oo####..', '...#########...', '...##o###o##...', '..##o#####o##..', '..####...####..', '.###.......###.', '.#...........#.'],
        box: ['...##....##...', '..#..#..#..#..', '..#...##...#..', '...########...', 'pppppp##pppppp', 'pppppp##pppppp', '..............', '.ppppp##ppppp.', '.ppppp##ppppp.', '.#############', '.ppppp##ppppp.', '.ppppp##ppppp.', '.ppppp##ppppp.'],
        spark: ['...p...', '...p...', '..ppp..', 'ppppppp', '..ppp..', '...p...', '...p...'],
        dot: ['.p.', 'ppp', '.p.'],
    };
    const TILE = (() => {
        const tile = Uint8Array.from({length: 4096}, (_, i) => (((i & 63) + (i >> 6) >> 3) & 1 ? C.stripe : C.paper));
        const print = (name, left, top) => PRINTS[name].forEach((row, y) => [...row].forEach((key, x) => {
            if (key !== '.') tile[((top + y) & 63) * 64 + ((left + x) & 63)] = {'#': C.star, o: C.star + 1, p: C.pale}[key];
        }));
        print('star', 8, 8); print('box', 41, 41); print('spark', 45, 12); print('spark', 12, 45);
        [[31, 30], [62, 62], [31, 62], [62, 30]].forEach(([x, y]) => print('dot', x, y));
        return tile;
    })();
    const printed = (x, y) => TILE[(y & 63) * 64 + (x & 63)];
    const plain = (x, y, code = C.back) => (x % 32 && y % 32 ? code : code + TONES);  // The other side has lines to cut along.

    // ---- Drawing with curves, in whole cells ----
    function sketch(w, h, k, draw) {
        [w, h] = [max(1, ceil(w)), max(1, ceil(h))];
        const g = Object.assign(document.createElement('canvas'), {width: w, height: h}).getContext('2d', {willReadFrequently: true});
        const data = new Uint8Array(w * h), parts = {};
        const mask = (path, width, mirror) => {
            g.setTransform(1, 0, 0, 1, 0, 0);
            g.clearRect(0, 0, w, h);
            g.setTransform(mirror ? -k : k, 0, 0, k, mirror ? mirror * k : 0, 0);
            Object.assign(g, {lineWidth: (width || 1) / k, lineCap: 'round', lineJoin: 'round'});
            if (width) g.stroke(new Path2D(path)); else g.fill(new Path2D(path));
            const {data: all} = g.getImageData(0, 0, w, h);
            return Uint8Array.from({length: w * h}, (_, i) => (all[i * 4 + 3] > 127 ? 1 : 0));
        };
        const pen = {
            w, h, data, parts,
            // `width` in cells makes a line, `inside` keeps to a part drawn before, `as` names this one.
            put(path, code, {width, mirror, inside, as} = {}) {
                const own = mask(path, width, mirror), within = parts[inside];
                for (let i = 0; i < own.length; i += 1) if (own[i] && (!within || within[i])) data[i] = typeof code === 'function' ? code(i % w, i / w | 0, data[i]) : code;
                if (as) parts[as] = own;
            },
            // The cells of a part that lie on the side where the light comes from, or goes to
            rim(name, dx, dy, by) {
                const own = parts[name];
                for (let i = 0; i < own.length; i += 1) {
                    const [x, y] = [i % w + dx, (i / w | 0) + dy];
                    if (own[i] && (x < 0 || y < 0 || x >= w || y >= h || !own[y * w + x])) data[i] = shift(data[i], by);
                }
            },
        };
        draw(pen);
        return pen;
    }

    const LOOP = 'M91 50C76 28 46 2 21 7C4 11 1 40 5 62C8 85 21 98 37 94C58 90 78 77 91 67Z';
    const MOUTH = 'M86 58C68 43 45 31 29 35C18 41 18 65 29 71C45 76 68 70 86 60Z';
    const TAIL = 'M92 64C84 84 65 103 38 115L53 120L50 135C80 125 101 100 105 70Z';
    const KNOT = 'M83 45C90 39 110 39 117 45C121 52 121 66 117 73C110 79 90 79 83 73C79 66 79 52 83 45Z';
    // A bow, 200 x 140 before it is resized by k. `pad` is the empty edge around it in cells, and `lift`
    // from -1 to 1 is how full its loops are, and how high they stand.
    const drawBow = (k, pad = 0, lift = 0) => sketch(200 * k + 2 + pad * 2, 140 * k + 2 + pad * 2, k, ({put: draw, rim}) => {
        const line = max(1.6, 2.9 * sqrt(k)), at = n => max(1, round(n * k)), edge = pad / k;
        const bent = path => path.replace(/(-?[\d.]+) (-?[\d.]+)/g, (_, x, y) => {
            const far = max(0, 90 - x) / 90;
            return `${90 + (x - 90) * (1 + 0.02 * lift) + edge} ${58 + (y - 58) * (1 + 0.07 * lift * far) - 9.5 * lift * far * far + edge}`;
        });
        const put = (path, code, {mirror, ...more} = {}) => draw(pad ? bent(path) : path, code, {...more, mirror: mirror && mirror + edge * 2});
        for (const mirror of [0, 200]) {
            const name = `tail${mirror}`;
            put(TAIL, C.gold, {mirror, as: name});
            rim(name, at(5), at(4), -1);
            put('M96 74C88 94 72 110 50 122', C.hem, {mirror, width: line * 0.6, inside: name});
            put(TAIL, C.ink, {mirror, width: line});
        }
        for (const mirror of [0, 200]) {
            const name = `loop${mirror}`, hole = `hole${mirror}`;
            put(LOOP, C.gold, {mirror, as: name});
            rim(name, at(4), at(9), -1);
            rim(name, -at(3), -at(5), 1);
            put('M88 52C74 34 58 22 44 17', C.hem, {mirror, width: line * 0.8, inside: name});
            put('M88 66C76 75 62 82 48 85', C.hem, {mirror, width: line * 0.8, inside: name});
            put(MOUTH, C.fold, {mirror, as: hole});
            rim(hole, mirror ? at(12) : -at(12), 0, 1);
            rim(hole, 0, -at(6), -1);
            put(MOUTH, C.ink, {mirror, width: line * 0.7});
            put(LOOP, C.ink, {mirror, width: line});
        }
        put(KNOT, C.gold, {as: 'knot'});
        rim('knot', at(5), at(6), -1);
        rim('knot', -at(4), -at(4), 1);
        for (const mirror of [0, 200]) put('M93 43C90 53 90 65 94 75', C.hem, {mirror, width: line * 0.8, inside: 'knot'});
        put(KNOT, C.ink, {width: line});
    });
    // One bent piece of a curl after the other: a strip of `codes` across, with its other side
    const bend = (codes, back) => ({w: codes.length, h: 5, data: Uint8Array.from({length: codes.length * 5}, (_, i) => codes[i % codes.length]), back: Uint8Array.from({length: codes.length * 5}, (_, i) => back[i % codes.length])});
    const band = wide => {
        const across = Array.from({length: wide}, (_, n) => (n < 1 || n >= wide - 1 ? C.ink : n === 1 || n === wide - 2 ? C.hem : C.gold));
        return [bend(across.map(code => (code === C.ink ? code : C.fold)), across)];  // What faces the axis lies in the shade.
    };
    // A strip of the paper, printed in front and white behind
    const strip = (wide, bends, from) => Array.from({length: bends}, (_, m) => {
        const data = Uint8Array.from({length: wide * 5}, (_, i) => (i % wide < 1 || i % wide >= wide - 1 ? C.torn : printed(i % wide + from, m * 5 + (i / wide | 0) + from * 3)));
        return {w: wide, h: 5, data: data.map((_, i) => (i % wide < 1 || i % wide >= wide - 1 ? C.torn : C.back)), back: data};
    });
    // ---- The show's own things. They don't depend on the Pokémon. ----
    const PAD = 6;  // Cells around the bow on the pop-up, so that it has room to move
    const finish = s => { while (s.jobs.length) s.jobs.shift()(); return s; };
    function prepare(stage) {
        const s = stage.state;
        if (s.ready) return s;
        const {W, H, cell, random} = stage;
        const [cx, cy] = [W / 2, H / 2];
        Object.assign(s, {ready: true, W, H, cx, cy, tie: round(H * 0.6), lens: max(W, H) * 1.25, roll: 0, corners: [0, 0, 0, 0], ...mixColors(stage)});
        s.pixels = new ImageData(W, H);
        s.words = new Uint32Array(s.pixels.data.buffer);
        [s.buf, s.work, s.low, s.high] = [0, 0, 0, 0].map(() => new Uint8Array(W * H));
        // A row of random teeth: how far a torn edge is out at `x`
        const teeth = Float32Array.from({length: 512}, () => random());
        s.tooth = x => { const n = floor(x), k = x - n; return lerp(teeth[n & 511], teeth[(n + 1) & 511], k); };
        s.sharp = stage.layer(true, 1);
        s.over = stage.layer(true);
        s.bowSize = min(W * 0.54, H * 0.74) / 200;
        s.half = max(5, round(10.5 * s.bowSize));  // Of the width of the ribbon
        const {box} = stage;
        s.seat = {k: min(box.w * 0.6, box.y * 1.25) / cell / 200, x: (box.x + box.w / 2) / cell, y: box.y / cell};
        // The large pictures. They take a while, so one is made in each of the first pictures of the wait.
        s.jobs = [() => foldSheet(s), () => breakPaper(s), () => pressFace(s), () => pressPaws(s), () => makeScraps(stage, s), () => { s.bow = drawBow(s.bowSize); s.small = drawBow(s.seat.k, PAD); }, () => loosen(s)];
        return s;
    }

    // The four flaps, and what the window looks like when 1, 2, 3 and 4 of them are folded
    function foldSheet(s) {
        const {W, H, cx, cy} = s;
        const lap = min(W, H) * 0.05;
        const shapes = [
            [[0, 0], [cx + lap, cy * 0.52], [cx + lap, H - cy * 0.52], [0, H]], [[W, 0], [cx - lap, cy * 0.52], [cx - lap, H - cy * 0.52], [W, H]],
            [[0, H], [W * 0.35, cy - lap], [W * 0.65, cy - lap], [W, H]], [[0, 0], [W * 0.33, cy + lap], [cx, cy + lap * 3.2], [W * 0.67, cy + lap], [W, 0]]];
        const looks = [(x, y) => printed(y + 9, x), (x, y) => printed(y + 41, x + 22), (x, y) => printed(x + 17, y + 30), (x, y) => printed(x, y)];
        const whole = new Uint8Array(W * H);
        s.stack = [];
        s.flaps = shapes.map((shape, n) => {
            const path = `M${shape.map(point => point.join(' ')).join('L')}Z`;
            const {data, parts} = sketch(W, H, 1, ({put, rim}) => {
                put(path, looks[n], {as: 'flap'});
                rim('flap', [4, -4, 0, 0][n], [3, 3, -4, 4][n], [-1, -1, 1, -1][n]);
                rim('flap', [1, -1, 0, 0][n], [0, 0, -1, 1][n], 2);
            });
            for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
                if (data[i]) whole[i] = data[i];
                else if (whole[i]) for (const [far, by] of [[2, -2], [6, -1]]) {  // The shadow that it casts
                    if (y >= far && parts.flap[(y - far) * W + clamp(x - (n === 1 ? -far : far), 0, W - 1)]) { if (by === -2 || BAYER[(y & 3) * 4 + (x & 3)] > 0.4) whole[i] = shift(whole[i], by === -2 ? -1 : -1); break; }
                    if (n === 2 && y + far < H && parts.flap[(y + far) * W + x]) { whole[i] = shift(whole[i], -1); break; }
                }
            }
            s.stack.push(whole.slice());
            return {w: W, h: H, data, back: Uint8Array.from(data, (code, i) => (code ? plain(i % W, i / W | 0) : 0))};
        });
        s.whole = whole;
        s.print = whole.slice();
        // A dark edge all around, for when it is seen as a thing
        for (let i = 0; i < W * H; i += 1) if (i % W < 2 || i % W >= W - 2 || i < W * 2 || i >= W * (H - 2)) whole[i] = C.ink;
    }

    // Which piece every cell belongs to when the paper bursts, and how far it is from a tear.
    // The outermost ring of it stays hanging in the window.
    const INNER = 7, OUTER = 14;
    function breakPaper(s) {
        const {W, H, cx, cy, tooth} = s;
        const [owner, far] = [new Uint8Array(W * H), new Uint8Array(W * H)];
        for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
            const [a, b] = [tooth(x * 0.16 + y * 0.07 + 40) - 0.5, tooth(y * 0.17 - x * 0.06 + 140) - 0.5];
            const [dx, dy] = [(x - cx + a * 13) / cx, (y - cy + b * 13) / cy];
            const out = hypot(dx, dy), turn = (atan2(dy, dx) / PI / 2 + 1.03 + 0.02 * sin(out * 9)) % 1;
            far[i] = min(255, out * 100);
            const ring = out < 0.5 + 0.09 * sin(turn * 31) ? 0 : out < 1.0 + 0.1 * sin(turn * 25) + 0.05 * sin(turn * 56) ? 1 : 2;
            owner[i] = ring === 2 ? 99 : ring ? INNER + floor(turn * OUTER) : floor(turn * INNER);
        }
        const [edge, rips] = [0, 0].map(() => new Uint8Array(W * H).fill(99));  // `rips` are only the 7 long ones, from the middle to the outside.
        const line = n => (owner[n] === 99 ? -1 : owner[n] < INNER ? owner[n] : (owner[n] - INNER) >> 1);
        for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
            if (x && owner[i] !== owner[i - 1]) edge[i] = edge[i - 1] = 0;
            if (y && owner[i] !== owner[i - W]) edge[i] = edge[i - W] = 0;
            const [own, left, over] = [line(i), x ? line(i - 1) : line(i), y ? line(i - W) : line(i)];
            if (own >= 0 && ((left >= 0 && left !== own) || (over >= 0 && over !== own))) rips[i] = 0;
        }
        spread(edge, W, H);
        spread(rips, W, H);
        Object.assign(s, {owner, far, edge, rips});
        // The pieces, each as a picture of its own
        const boxes = {};
        for (let i = 0; i < W * H; i += 1) {
            const box = boxes[owner[i]] ||= [W, H, 0, 0], x = i % W, y = i / W | 0;
            [box[0], box[1], box[2], box[3]] = [min(box[0], x), min(box[1], y), max(box[2], x + 1), max(box[3], y + 1)];
        }
        s.pieces = Object.entries(boxes).filter(([id]) => id !== '99').map(([id, [left, top, right, bottom]], n) => {
            const [w, h] = [right - left, bottom - top];
            const tex = {w, h, data: new Uint8Array(w * h), back: new Uint8Array(w * h)};
            for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
                const i = (top + y) * W + left + x;
                if (owner[i] !== Number(id)) continue;
                const rim = edge[i] < 0.6 + 2.2 * tooth(x * 0.4 + y * 0.31);
                tex.data[y * w + x] = rim ? C.torn : s.print[i];
                tex.back[y * w + x] = rim ? C.torn : plain(left + x, top + y);
            }
            const [x, y] = [(left + right) / 2, (top + bottom) / 2];
            return {tex, x, y, n, inner: n < INNER, turn: atan2(y - cy, x - cx)};
        });
        // What stays: rags around the window. Where it tore, the paper rolls back and shows its other side.
        s.rags = new Uint8Array(W * H);
        for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
            if (owner[i] !== 99) continue;
            const d = edge[i], lip = 3 + 11 * tooth((atan2(y - cy, x - cx) + 4) * 15) ** 1.4;
            const shade = (x < cx ? 1 : -1) + (y < cy ? 1 : -1);  // A lip that faces away from the light
            s.rags[i] = d < 1 ? C.ink : d < lip * 0.35 ? C.back - (shade > 0 ? 1 : 0) : d < lip * 0.75 ? C.back + 1 : d < lip ? C.torn : d < lip + 1.2 ? C.ink
                : d < lip + 5 && shade <= 0 ? shift(s.print[i], -1) : s.print[i];
        }
    }
    // Fills in how far every cell is from the nearest 0.
    function spread(far, W, H, step = 1, slant = 1.42) {
        const fine = Float32Array.from(far);
        for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
            let d = fine[i];
            if (x) d = min(d, fine[i - 1] + step);
            if (y) { d = min(d, fine[i - W] + step); if (x) d = min(d, fine[i - W - 1] + slant); if (x < W - 1) d = min(d, fine[i - W + 1] + slant); }
            fine[i] = d;
        }
        for (let y = H - 1, i = W * H - 1; y >= 0; y -= 1) for (let x = W - 1; x >= 0; x -= 1, i -= 1) {
            let d = fine[i];
            if (x < W - 1) d = min(d, fine[i + 1] + step);
            if (y < H - 1) { d = min(d, fine[i + W] + step); if (x) d = min(d, fine[i + W - 1] + slant); if (x < W - 1) d = min(d, fine[i + W + 1] + slant); }
            fine[i] = d;
        }
        for (let i = 0; i < far.length; i += 1) far[i] = min(255, fine[i]);
        return fine;
    }

    // Scraps of paper, paper balls and curls of ribbon, each with the place where it comes to rest
    function makeScraps(stage, s) {
        const {W, H, random, box, cell} = stage, unit = clamp(min(W, H) / 240, 0.62, 1.3);
        const papers = Array.from({length: 8}, (_, n) => {
            const size = (17 + n * 2.6) * unit, points = [4, 5, 4, 6][n % 4];
            const corners = Array.from({length: points}, (_, i) => { const r = size * (0.72 + 0.26 * random()), a = (i + 0.7 * random()) / points * PI * 2; return [size + cos(a) * r, size + sin(a) * r * 0.86]; });
            // Torn from corner to corner, with small teeth
            const path = `M${corners.flatMap(([x, y], i) => { const [toX, toY] = corners[(i + 1) % points]; return Array.from({length: 6}, (_, k) => `${(lerp(x, toX, k / 6) + (random() - 0.5) * 3.4).toFixed(1)} ${(lerp(y, toY, k / 6) + (random() - 0.5) * 3.4).toFixed(1)}`); }).join('L')}Z`;
            const [ox, oy] = [n * 23, n * 37];
            const {w, h, data, parts} = sketch(size * 2, size * 2, 1, ({put, rim}) => {
                put(path, (x, y) => printed(x + ox, y + oy), {as: 'scrap'});
                put(`M${size * 0.2} ${size * 1.5}L${size * 1.9} ${size * 0.7}`, (x, y, code) => shift(code, 1), {width: 1.4, inside: 'scrap'});
                put(path, C.torn, {width: 4.6, inside: 'scrap'});
                put(path, C.ink, {width: 1.5, inside: 'scrap'});
            });
            return {w, h, data, back: data.map((code, i) => (!parts.scrap[i] || code === C.torn || code === C.ink ? code : plain(i % w + 9, (i / w | 0) + 9)))};
        });
        const strips = [[11, 15, 9, 0.95], [9, 12, 12, 1.5]].map(([radius, wide, pitch, turns], n) => ({bands: strip(round(wide * unit), ceil(turns * 11), n * 9 + 5), radius: radius * unit, pitch: pitch * unit, turns}));
        const curls = [[8, 10, 13, 2.4], [7, 8, 11, 3.1], [9, 11, 15, 1.6]].map(([radius, wide, pitch, turns]) => ({bands: band(round(wide * unit)), radius: radius * unit, pitch: pitch * unit, turns}));
        s.flying = Array.from({length: 9}, (_, n) => ({own: n % 2 ? {...strips[1], turns: 2.2, bands: strip(round(13 * unit), 26, n * 7)} : {...curls[n % 3], turns: 3.4, radius: 10 * unit, pitch: 15 * unit}, turn: (n + 0.5 * random()) / 9 * PI * 2, speed: 0.6 + 0.7 * random(), sway: random() * 2 - 1}));
        // Three curls got caught behind the torn edge at the top, and hang down from it.
        s.streamers = [[0.165, 0, 4.4], [0.905, 1, 3.4], [0.76, 2, 3]].map(([x, n, turns]) => {
            const own = n === 1 ? {radius: 7 * unit, pitch: 16 * unit, turns, bands: strip(round(9 * unit), ceil(turns * 11), 21)} : {radius: (n ? 5.5 : 7.5) * unit, pitch: (n ? 11 : 15) * unit, turns, bands: band(round((n ? 6 : 8) * unit))};
            x = round(x * W);
            let y = 0;
            while (y < H * 0.5 && s.rags[y * W + x]) y += 1;
            return {own, x, y: y - 9 * unit, n, spin: 0};
        });
        const many = round(clamp(W / 17, 10, 34));
        const ledge = [-1, 1, -1, 1].map((side, n) => box.x / cell + box.w / cell * (0.5 + side * (0.43 - 0.09 * (n > 1))));
        s.scraps = Array.from({length: many + 4}, (_, n) => {
            const top = n >= many;  // On the edge of the pop-up
            const kind = top ? ['curl', 'strip', 'paper', 'paper'][n - many] : ['paper', 'curl', 'paper', 'strip', 'paper'][(n * 3 + (n / 5 | 0)) % 5];
            const x = top ? ledge[n - many] : ((n * 0.618 + 0.13) % 1 * 1.04 - 0.02) * W, depth = n / many;  // The last ones lie closest.
            const side = abs(x / W * 2 - 1), body = {paper: papers[top ? n % 2 : (n * 5) % 8], strip: strips[top ? 1 : n % 2], curl: curls[top ? 1 : n % 3]}[kind];
            const tall = kind === 'paper' ? 0 : body.radius;
            return {kind, body, x, y: top ? box.y / cell - tall - (kind === 'paper' ? 2 : -1) : H - tall - 1 - (1 - depth) * (H * 0.03 + H * 0.085 * side * side), late: random(), sway: random() * 6.3, wide: 8 + 16 * random(),
                turn: kind !== 'paper' ? (random() - 0.5) * 0.8 : random() * 6.3, lean: 0.8 + 0.25 * random(), over: random() < 0.42 ? PI : 0, size: top ? 0.62 : 1.05};
        });
    }

    function soften(values, W, H, r) {
        for (const [step, count, lines, next] of [[1, W, H, W], [W, H, W, 1]]) {
            const line = new Float32Array(count);
            for (let n = 0; n < lines; n += 1) {
                for (let k = 0; k < count; k += 1) line[k] = values[n * next + k * step];
                let sum = line[0] * (r + 1);
                for (let k = 0; k < r; k += 1) sum += line[k];
                for (let k = 0; k < count; k += 1) { sum += line[min(count - 1, k + r)] - line[max(0, k - r - 1)]; values[n * next + k * step] = sum / (2 * r + 1); }
            }
        }
    }

    // ---- What somebody presses into the paper from inside ----
    const oval = (x, y, a, b) => `M${x - a} ${y}A${a} ${b} 0 1 1 ${x + a} ${y}A${a} ${b} 0 1 1 ${x - a} ${y}Z`;
    const PALM = 'M-18 7C-21 -5 -11 -11 0 -11C11 -11 21 -5 18 7C17 19 8 22 0 22C-8 22 -17 19 -18 7Z';
    const TOES = [oval(-20, -12, 6.6, 9), oval(-7.4, -21, 6.8, 10), oval(7.4, -21, 6.8, 10), oval(20, -12, 6.6, 9)].join('');
    const FACE = 'M0 -44C20 -45 40 -37 46 -18C51 -5 52 10 47 21C39 38 20 43 0 43C-20 43 -39 38 -47 21C-52 10 -51 -5 -46 -18C-40 -37 -20 -45 0 -44Z';
    const SNOUT = oval(0, 12, 15, 11) + oval(-31, 17, 9, 7) + oval(31, 17, 9, 7);  // And two cheeks
    const PINCH = 'M-31 -18L-14 -9L-31 0M31 -18L14 -9L31 0', GRIT = 'M-17 30C-12 25 -8 34 -3 29C2 25 7 34 12 29L17 31';

    // `lit` is how much light falls on every cell, `dx` and `dy` are how far the print is stretched.
    // `low` parts are the large ones, `high` ones stand out from them, `lines` are grooves. Each is [path, x, y, size, turn].
    function relief(s, [mx, my], {low, high = [], lines = [], soft, pleats, reach}) {
        const {W, H, tooth} = s, many = W * H;
        const g = Object.assign(document.createElement('canvas'), {width: W, height: H}).getContext('2d', {willReadFrequently: true});
        const mask = (list, width) => {
            g.setTransform(1, 0, 0, 1, 0, 0);
            g.clearRect(0, 0, W, H);
            for (const [path, x, y, k, turn = 0] of list) {
                g.setTransform(k * cos(turn), k * sin(turn), -k * sin(turn), k * cos(turn), x, y);
                Object.assign(g, {lineWidth: width, lineCap: 'round', lineJoin: 'round'});
                if (width) g.stroke(new Path2D(path)); else g.fill(new Path2D(path));
            }
            const {data} = g.getImageData(0, 0, W, H);
            return Uint8Array.from({length: many}, (_, i) => (data[i * 4 + 3] > 127 ? 255 : 0));
        };
        const dome = (mask, soft) => { const deep = spread(mask, W, H); return deep.map(d => sqrt(1 - (1 - min(1, d / soft)) ** 2)); };
        const [base, tops, grooves] = [mask(low), mask(high), mask(lines, 5.5)];
        const inside = base.map((on, i) => (on || tops[i] ? 1 : 0));
        const away = spread(inside.map(on => (on ? 0 : 255)), W, H), [one, two] = [dome(base, soft), dome(tops, soft * 0.62)];
        const field = new Float32Array(many);
        for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
            const turn = (atan2(y - my, x - mx) / PI / 2 + 1) * pleats;
            const crease = abs((turn + 0.25 * tooth(hypot(x - mx, y - my) * 0.03 + 9)) % 1 - 0.5) * 2;
            field[i] = inside[i] ? 0.4 + 0.5 * one[i] + (tops[i] ? 0.12 + 0.42 * two[i] : 0) - (grooves[i] ? 0.4 : 0)
                : 0.4 * exp(-away[i] / soft * 1.6) + (0.08 + 0.3 * crease) * exp(-away[i] / reach) * min(1, away[i] / 7);
        }
        soften(field, W, H, 2);
        const [lit, dx, dy] = [0, 0, 0].map(() => new Int8Array(many));
        for (let y = 2; y < H - 2; y += 1) for (let x = 2; x < W - 2; x += 1) {
            const i = y * W + x, [gx, gy] = [field[i + 2] - field[i - 2], field[i + 2 * W] - field[i - 2 * W]];
            lit[i] = clamp((gx * 0.7 + gy) * 430 + (inside[i] ? 30 : -58 * exp(-away[i] / reach * 0.7)), -127, 127);
            [dx[i], dy[i]] = [clamp(gx * 160, -100, 100), clamp(gy * 160, -100, 100)];
        }
        return {lit, dx, dy};
    }

    function pressFace(s) {
        const {W, H, cx, cy} = s, short = min(W, H), tall = W < H * 1.15;
        // A face and two paws, side by side, or the paws below the face in a narrow window
        const k = tall ? min(W / 112, H / 172) : min(W / 224, H / 104);
        const paws = [-1, 1].map(side => (tall ? [cx + side * 27 * k, cy + 52 * k, k * 0.95, side * 0.2] : [cx + side * 81 * k, cy + 6 * k, k * 1.12, side * 0.16]));
        const face = [cx, tall ? cy - 30 * k : cy, k];
        s.body = relief(s, [cx, cy], {soft: 15 * k, pleats: 17, reach: short * 0.24, low: [[FACE, ...face], ...paws.map(paw => [PALM, ...paw])], high: [[SNOUT, ...face], ...paws.map(paw => [TOES, ...paw])], lines: [[PINCH, ...face], [GRIT, ...face]]});
    }
    function pressPaws(s) {  // Two pokes, low on the left and high on the right
        const {W, H} = s, short = min(W, H);
        s.pokes = [[0.18, 0.76, 0.35], [0.82, 0.27, -0.35]].map(([x, y, turn]) => {
            const paw = [x * W, y * H, short / 165, turn];
            return {x: x * W, y: y * H, r: short * 0.13, relief: relief(s, paw, {soft: short / 15, pleats: 11, reach: short * 0.13, low: [[PALM, ...paw]], high: [[TOES, ...paw]]})};
        });
    }

    // The page's own ball, for when the sprites are hidden
    const loadBall = async ({partOf, trim}) => {
        const image = await partOf('.ball', 36, 36);
        return image && trim(image);
    };

    function meet(stage, s) {  // The first picture in which the Pokémon is known
        const {mon, cell, canvas, context, tinted, w, h} = stage;
        const image = s.image = mon.ball && s.ball || mon.image;
        s.size = min(w * 0.84 / image.width, h * 0.88 / image.height);  // px for one pixel of it, at its largest
        // A dark line around it, for when it is large
        const shape = tinted(image, s.ink);
        s.inked = canvas(image.width + 2, image.height + 2);
        const g = context(s.inked);
        [[0, 1], [2, 1], [1, 0], [1, 2]].forEach(([x, y]) => g.drawImage(shape, x, y));
        g.drawImage(image, 1, 1);
        s.fine = stage.smooth(s.inked, 2);
        s.joke = Boolean(mon.ball && s.ball);
        if (s.joke) splitBall(stage, s);
    }

    // Without sprites the gift is a Poké Ball. But somebody has been knocking, so somebody sits in it.
    // Its upper half is lifted by `gap` cells of the enlarged ball, and two eyes look out.
    function splitBall({canvas, context}, s) {
        const {fine} = s, {width: w, height: h} = fine, copy = canvas(w, h), pen = copy.getContext('2d', {willReadFrequently: true});
        pen.drawImage(fine, 0, 0);
        const {data} = pen.getImageData(0, 0, w, h), red = (x, y) => { const i = (y * w + x) * 4; return data[i] > 150 && data[i + 1] < 130; };
        let seam = h >> 1;
        while (seam > h * 0.3 && !red(w >> 2, seam)) seam -= 1;
        seam += 5;  // The upper half keeps a dark line below the red.
        const button = (x, y) => hypot(x + 0.5 - w / 2, y + 0.5 - h / 2) < w * 0.2 && !red(x, y);  // It stays on the lower half, like a nose.
        const half = upper => {
            const own = canvas(w, h), g = context(own);
            g.drawImage(fine, 0, 0);
            for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) if ((y < seam && !button(x, y)) !== upper) g.clearRect(x, y, 1, 1);
            g.fillStyle = s.ink;
            if (upper) for (let y = 0; y < seam; y += 1) for (let x = 0; x < w; x += 1) if (button(x, y)) g.fillRect(x, y, 1, 1);
            return own;
        };
        Object.assign(s, {upper: half(true), lower: half(false), seam, eyes: new ImageData(w, 64), open: canvas(w, h + 40)});
    }
    function openBall({context, canvas}, s, gap, eyes) {
        const {upper, lower, seam, open: whole, table} = s, w = upper.width, g = s.openPen ||= context(whole), room = canvas(w, 64);
        g.clearRect(0, 0, w, whole.height);
        const codes = new Uint8Array(w * 64), top = 64 - 8 - gap;
        for (let y = max(0, top); y < 64; y += 1) for (let x = 0; x < w; x += 1) if (abs(x + 0.5 - w / 2) < w * 0.437 - 1) codes[y * w + x] = y < top + 5 ? C.dark : C.dark2;
        const seen = (x, y) => y >= top && y < 64 && x >= 0 && x < w && codes[y * w + x];
        for (const side of [-1, 1]) drawEye(codes, w, seen, [round(w / 2 + side * w * 0.225), 64 - 21, 15, 18], side, eyes);
        const words = new Uint32Array(s.eyes.data.buffer);
        for (let i = 0; i < codes.length; i += 1) words[i] = table[codes[i]];
        room.getContext('2d').putImageData(s.eyes, 0, 0);
        g.drawImage(upper, 0, 40 - gap);
        g.drawImage(room, 0, 40 + seam - 64 + 8);
        g.drawImage(lower, 0, 40);
        return whole;
    }

    // ---- Pictures in three dimensions ----
    // Draws a flat picture with its corner at o. u and v are where one cell to the right and one down lie.
    function plane(s, dst, tex, o, u, v, by = null) {
        const {W, H, cx, cy, lens} = s;
        const [a, b, c, d, e, f] = [u[0], v[0], o[0] - cx, u[1], v[1], o[1] - cy];
        const [g, h, k] = [-u[2] / lens, -v[2] / lens, 1 - o[2] / lens];
        const [A, B, D, E, F, G, I, J, K] = [e * k - f * h, c * h - b * k, b * f - c * e, f * g - d * k, a * k - c * g, c * d - a * f, d * h - e * g, b * g - a * h, a * e - b * d];
        const det = a * A + b * E + c * I;
        if (abs(det) < 1e-5) return;
        let [left, top, right, bottom] = [W, H, 0, 0];
        for (const [x, y] of [[0, 0], [tex.w, 0], [0, tex.h], [tex.w, tex.h]]) {
            const near = g * x + h * y + k;
            if (near < 0.1) { [left, top, right, bottom] = [0, 0, W, H]; break; }
            const [sx, sy] = [(a * x + b * y + c) / near + cx, (d * x + e * y + f) / near + cy];
            [left, top, right, bottom] = [min(left, sx), min(top, sy), max(right, sx), max(bottom, sy)];
        }
        [left, top, right, bottom] = [max(0, floor(left)), max(0, floor(top)), min(W, ceil(right)), min(H, ceil(bottom))];
        if (by === null) {  // The light comes from the upper left, and from the player.
            const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], long = hypot(...n) * sign(det);
            const lit = (n[0] * -0.42 + n[1] * -0.55 + n[2] * 0.72) / long;
            by = lit > 0.9 ? 1 : lit > 0.5 ? 0 : lit > 0.15 ? -1 : -2;
        }
        const own = det > 0 ? tex.data : tex.back || tex.data, tone = by === 'shadow' ? null : SHIFT[by + 2], dim = SHIFT[1], way = sign(det);
        for (let y = top; y < bottom; y += 1) {
            const sy = y + 0.5 - cy, sx = left + 0.5 - cx;
            let [p, q, r] = [A * sx + B * sy + D, E * sx + F * sy + G, I * sx + J * sy + K];
            for (let i = y * W + left, end = y * W + right; i < end; i += 1, p += A, q += E, r += I) {
                if (r * way <= 0) continue;
                const x0 = p / r, y0 = q / r;
                if (x0 < 0 || y0 < 0 || x0 >= tex.w || y0 >= tex.h) continue;
                const code = own[(y0 | 0) * tex.w + (x0 | 0)];
                if (code) dst[i] = tone ? tone[code] : dim[dst[i]];
            }
        }
    }
    // Turned like a wheel, then a lid, then a door
    const turner = (roll, tilt, swing) => {
        const [a, b, c, d, e, f] = [cos(roll), sin(roll), cos(tilt), sin(tilt), cos(swing), sin(swing)];
        return (x, y, z = 0) => {
            const [x1, y1] = [x * a - y * b, x * b + y * a], [y2, z2] = [y1 * c - z * d, y1 * d + z * c];
            return [x1 * e + z2 * f, y2, -x1 * f + z2 * e];
        };
    };
    // The same with its middle at x, y, z
    function body(s, dst, tex, {x, y, z = 0, roll = 0, tilt = 0, swing = 0, wide = 1, high = 1, by, mx = tex.w / 2, my = tex.h / 2}) {
        const turned = turner(roll, tilt, swing), [u, v] = [turned(wide, 0), turned(0, high)];
        plane(s, dst, tex, [0, 1, 2].map(n => [x, y, z][n] - u[n] * mx - v[n] * my), u, v, by);
    }
    // A strip wound around an axis: `bands` are its bends, `pitch` is how far one turn gets.
    // `long` stretches it like a spring, `spin` turns it, and `bent` is how far its far end hangs aside.
    function coil(s, dst, {bands, radius, pitch, turns, grow = 0}, {x, y, z = 0, roll = 0, tilt = 0, swing = 0, open: wider = 1, long = 1, spin = 0, bent = 0}) {
        const turned = turner(roll, tilt, swing), STEPS = 11, count = round(turns * STEPS), wide = bands[0].w;
        const at = n => {
            const a = n / STEPS * PI * 2 + spin, r = radius * wider * (1 + grow * n / count), spot = turned(pitch * wider * long * (n / STEPS - turns / 2) - wide / 2, r * cos(a), r * sin(a));
            spot[0] += bent * (n / count) ** 2;
            return spot;
        };
        const across = turned(1, 0), bends = [];
        for (let n = 0; n < count; n += 1) { const [from, to] = [at(n), at(n + 1.12)]; bends.push({from, along: [0, 1, 2].map(k => (to[k] - from[k]) / 5), deep: from[2] + to[2], tex: bands[n % bands.length]}); }
        bends.sort((one, two) => one.deep - two.deep);
        for (const {from, along, tex} of bends) plane(s, dst, tex, [x + from[0], y + from[1], z + from[2]], across, along);
    }

    function show(s, g, codes) {
        const {words, table, pixels} = s;
        for (let i = 0; i < codes.length; i += 1) words[i] = table[codes[i]];
        g.putImageData(pixels, 0, 0);
    }

    // ---- The sheet under the pop-up, while the server answers ----
    // `roll` is how far the roll has come, `corners` how far each corner is folded over. What is
    // folded lies on the pop-up, so it goes on the front canvas, and throws a shadow on it.
    function drawSheet(stage, s) {
        const {W, H, low, high, roll, corners} = s, {box, cell} = stage;
        low.fill(0);
        high.fill(0);
        const radius = max(12, H * 0.085) * (1.15 - 0.3 * roll), lean = W * 0.1;
        const start = lerp(-radius * 3 - lean, W + 4, roll);
        const [bl, bt, br, bb] = [box.x, box.y, box.x + box.w, box.y + box.h].map(side => side / cell);
        for (let y = 0, i = 0; y < H; y += 1) {
            const at = start + lean * (1 - y / H);
            for (let x = 0; x < W; x += 1, i += 1) {
                const u = x - at;
                if (u < 0) {
                    const near = x > bl - 1 && y > bt && x < br + 6 && y < bb + 7 && (x > br || y > bb);
                    low[i] = shift(plain(x, y, C.sheet), near || (u > -7 && BAYER[(y & 3) * 4 + (x & 3)] > -u / 7) ? -1 : 0);
                } else if (u < radius * 2) {
                    const k = u / radius - 1, way = Math.asin(clamp(k, -1, 1));
                    const tone = k < -0.86 ? -1 : k < -0.62 ? 0 : k < -0.2 ? 1 : k < 0.3 ? 0 : k < 0.7 ? -1 : -2;
                    low[i] = u < 1 || u > radius * 2 - 1.5 ? C.ink : shift(printed(round(way * radius - at * 1.02 + 640), y), tone);
                } else if (u < radius * 2 + 12 && BAYER[(y & 3) * 4 + (x & 3)] > (u - radius * 2) / 12) low[i] = C.dark;
            }
        }
        corners.forEach((k, n) => {
            if (k < 0.02) return;
            const size = min(W * 0.49, H * 0.62), turn = k * PI;  // Of the folded triangle, along the edge of the window
            const flat = -cos(turn);  // Below 0 while it still stands up on the outer side
            for (let y = 0; y < size && y < H; y += 1) for (let x = 0; x < size && x < W; x += 1) {
                const e = (x + y - size) / 1.414, f = abs(x - y) / 1.414;
                const i = (n > 1 ? H - 1 - y : y) * W + (n % 2 ? W - 1 - x : x);
                if (e < 0) {
                    // The page shows where the paper was. Before that, the corner lifts.
                    const s0 = -e / max(0.02, -flat);
                    if (flat > 0 || s0 > size / 1.414 - f) low[i] = e > -1.2 && flat > 0 ? C.ink : 0;
                    else low[i] = shift(low[i], flat > -0.5 ? -1 : 0);
                    continue;
                }
                const s0 = e / max(0.02, flat);
                if (flat <= 0) continue;
                const room = size / 1.414 - f - s0;
                if (room > 0) high[i] = e < 1 ? C.torn : room < 1.3 ? C.ink : shift(printed(round(f + 40), round(s0)), (flat < 0.55 ? -1 : 0) + (e < 4 ? 1 : 0));
                else if (room > -7) {
                    const [across, down] = [i % W, floor(i / W)], on = across > bl && across < br - 1 && down > bt && down < bb - 1;
                    if (BAYER[(y & 3) * 4 + (x & 3)] <= -room / 7) continue;
                    if (on) high[i] ||= C.shade; else low[i] = shift(low[i], -1);
                }
            }
        });
        show(s, stage.back, low);
        show(s, stage.front, high);
    }

    const AGAIN = 2130, SPRING = 1560;  // Of the corners, in ms
    function wait(stage, t) {
        const s = prepare(stage), {ease} = stage;
        if (t > 60) s.jobs.shift()?.();
        s.roll = span(t, 0, 1000) ** 1.2 * 0.999;
        // One corner after the other is folded over the pop-up. They strain, and spring open all at once.
        const u = t < 820 ? -1 : (t - 820) % AGAIN;
        s.corners = [0, 260, 780, 520].map((from, n) => {
            if (u < 0) return 0;
            if (u >= SPRING) {
                const open = span(u, SPRING, SPRING + 380);
                return (1 - ease.out(open)) * 0.93 + 0.1 * sin(open * 14) * (1 - open);
            }
            const strain = span(u, from + 240, SPRING) ** 2;
            return ease.back(span(u, from, from + 240)) * 0.97 - strain * (0.05 + 0.035 * sin(t / 24 + n * 2));
        });
        const hop = t > 820 ? wave(u, SPRING + 10, SPRING + 240) : 0;
        stage.set(stage.dom.box, {transform: hop > 0.02 ? `translateY(${-round_(hop * 12)}px) rotate(${hop * 0.8}deg)` : 'none'});
        drawSheet(stage, s);
    }
    const round_ = round;

    // ---- The present ----
    // A ribbon across (or down): `from` and `to` are its ends, and `loose` is how much it flutters.
    function ribbon(s, dst, down, from, to, loose, t) {
        const {W, H, half, tie} = s, [long, middle] = down ? [H, W / 2] : [W, tie];
        for (let a = max(0, floor(from)); a < min(long, to); a += 1) {
            const swing = loose * (sin(a * 0.045 - t * 0.021) * 26 + sin(a * 0.017 + t * 0.013) * 16) * min(1, a / 40, 1);
            const twist = cos(loose * (a * 0.05 - t * 0.017)), wide = max(1.5, abs(twist) * half);
            const mid = middle + swing;
            for (let b = floor(-wide); b <= wide + 4; b += 1) {
                const at = round(mid + b);
                if (at < 0 || at >= (down ? W : H)) continue;
                const i = down ? at * 1 + a * W : at * W + a, k = b / wide;
                if (b > wide) { dst[i] = shift(dst[i], b > wide + 2 ? -1 : -2); continue; }
                const last = to < long && to - a < 2;
                dst[i] = b < -wide + 1.6 || b > wide - 1.6 || last ? C.ink : abs(abs(k) - 0.72) < 0.7 / wide * 1.3 ? C.hem : shift(twist < 0 ? C.fold : C.gold, k < -0.76 ? 1 : k < -0.3 ? 1 : k > 0.5 ? -1 : 0);
            }
        }
    }

    // A long rip that opens like an eye, and two eyes in it
    function peep(s, dst, open, {look = [0, 0], lid = 0, cross = 0, shut = 0, up = 0}) {
        const {W, H, cx, tooth} = s;
        const [mid, wide, tall] = [H * 0.265, W * 0.4, min(H * 0.16, W * 0.2)];
        if (open < 0.08) {  // Shut again, but it was there.
            for (let x = floor(cx - wide); x <= cx + wide; x += 1) for (let n = -2, y = round(mid + 9 * (tooth(x * 0.13 + 30) - 0.5)); n < 3; n += 1) if (x >= 0 && x < W) dst[(y + n) * W + x] = n < 0 ? C.torn : n < 1 ? C.ink : shift(dst[(y + n) * W + x], -1);
            return;
        }
        const hole = new Map();  // From where to where it is open, for every column. The eyes stay in it.
        for (let x = floor(cx - wide); x <= cx + wide; x += 1) {
            const k = (x - cx) / wide, gap = open * tall * max(0, 1 - k * k) ** 0.6 * (0.9 + 0.2 * tooth(x * 0.05));
            const [top, bottom] = [mid - gap, mid + gap * 0.92 + 3 * (tooth(x * 0.03 + 70) - 0.5)];
            hole.set(x, [top, bottom]);
            const lips = [1, 2].map(n => open * (3 + 13 * tooth(x * 0.19 + n * 50)) * min(1, (1 - abs(k)) * 7));
            for (let y = floor(top - lips[0] - 1); y <= bottom + lips[1] + 5; y += 1) {
                if (y < 0 || y >= H || x < 0 || x >= W) continue;
                const i = y * W + x;
                if (y >= top && y <= bottom) { dst[i] = y - top < 4 * open ? C.dark : (y - mid) / tall + BAYER[(y & 3) * 4 + (x & 3)] * 0.5 > 0.75 ? C.dark2 : C.dark; continue; }
                const upper = y < top, p = (upper ? top - y : y - bottom) / max(1, lips[upper ? 0 : 1]);
                dst[i] = p > 1 ? (upper ? (p < 1 + 1.4 / max(1, lips[0]) ? C.ink : dst[i]) : shift(dst[i], -1)) : p * lips[upper ? 0 : 1] < 1 ? C.ink
                    : (1 - p) * lips[upper ? 0 : 1] < 2.2 ? C.torn : shift(C.back, upper ? (p < 0.4 ? -1 : 0) : p < 0.45 ? 1 : 0);
            }
        }
        if (open < 0.5) return;
        const seen = (x, y) => { const at = hole.get(x); return at && y >= at[0] && y <= at[1]; };
        // Both eyes are the same, mirrored.
        const [rx, ry] = [min(W * 0.088, H * 0.1), min(W * 0.115, H * 0.132)], apart = max(W * 0.16, s.half + rx + 6);
        for (const side of [-1, 1]) drawEye(dst, W, seen, [round(cx + side * apart), round(mid + up * ry), rx, ry], side, {look, lid, cross, shut});
    }

    // `side` is -1 for the left one. `seen` tells if a cell can be painted.
    function drawEye(dst, W, seen, [ex, ey, rx, ry], side, {look = [0, 0], lid = 0, cross = 0, shut = 0}) {
        if (shut) {  // Pinched together with all its strength
            const thick = rx > 12 ? 2 : rx > 6 ? 1 : 0;
            for (let n = 0; n <= rx * 1.5; n += 1) for (const way of [-1, 1]) for (let w = -thick; w <= max(1, thick); w += 1) for (let v = -min(1, thick); v <= min(1, thick); v += 1) {
                const [x, y] = [round(ex - side * (rx * 0.75 - n) + v), round(ey + way * n * 0.5 + w)];
                if (seen(x, y)) dst[y * W + x] = C.eye;
            }
            return;
        }
        const [px, py] = [look[0] * rx * 0.36, look[1] * ry * 0.36];
        for (let y = -ceil(ry) - 2; y <= ry + 2; y += 1) for (let x = -ceil(rx) - 2; x <= rx + 2; x += 1) {
            const i = (ey + y) * W + ex + x, within = (abs(x) / rx) ** 2.3 + (abs(y) / ry) ** 2.3;
            if (within > (rx > 12 ? 1.16 : 1.5) || !seen(ex + x, ey + y)) continue;
            const cut = -ry + lid * 2 * ry - side * x * cross * 0.55;  // Where the lid ends. Lower towards the nose in anger
            const [ix, iy] = [(x - px) / rx / 0.66, (y - py) / ry / 0.68], pupil = hypot(ix, iy);
            const shine = hypot((x - px + rx * 0.24) / rx / 0.25, (y - py + ry * 0.28) / ry / 0.22) < 1 || hypot((x - px - rx * 0.24) / rx / 0.12, (y - py - ry * 0.26) / ry / 0.1) < 1;
            dst[i] = within > 1 ? C.ink : y < cut ? C.lid : (lid || rx > 12) && y < cut + (rx > 12 ? 2 : 1) ? C.ink : shine && pupil < 1 ? C.eye : pupil < 0.62 ? C.pupil : pupil < 1 ? (iy > 0.25 ? C.iris + 1 : C.iris) : y < cut + (rx > 12 ? 5 : 2) ? C.eye - 1 : C.eye;
        }
    }

    // Puts the wrapped window into the picture: squeezed, bulging, lit from inside, about to tear.
    function present(s, src, dst, {tight = 0, margin = 0, bulges = [], shape = null, press = 0, dx = 0, dy = 0, rip = 0, front = 0, strain = 0}) {
        const {W, H, cx, cy, edge, rips, far} = s, fine = strain > 0.72;
        const [rows, columns] = [new Float32Array(H), new Float32Array(W)];
        const lift = (at, axis) => bulges.reduce((sum, bulge) => sum + bulge.by * exp(-(((at - bulge[axis]) / bulge.r / 1.2) ** 2)), 0);
        for (let y = 0; y < H; y += 1) { const v = (y - cy) / cy; rows[y] = 1 / (1 - (margin * (1 + 0.5 * v ** 8) + tight * exp(-(((y - s.tie) / cy / 0.2) ** 2))) / cx); }
        for (let x = 0; x < W; x += 1) { const v = (x - cx) / cx; columns[x] = 1 / (1 - (margin * (1 + 0.5 * v ** 8) + tight * exp(-((v / 0.14) ** 2))) / cy); }
        const push = bulges.map(({x, by}) => ({left: x < cx, by}));
        const amount = press / 60;
        for (let y = 0, i = 0; y < H; y += 1) {
            const row = rows[y], bump = bulges.length ? lift(y, 'y') : 0;
            const [leftRow, rightRow] = [push[0]?.left ? 1 / (1 / row + bump / cx) : row, push[0] && !push[0].left ? 1 / (1 / row + bump / cx) : row];
            for (let x = 0; x < W; x += 1, i += 1) {
                const u = floor(cx + (x + 0.5 - dx - cx) * (x < cx ? leftRow : rightRow)), v = floor(cy + (y + 0.5 - dy - cy) * columns[x]);
                const grain = BAYER[(y & 3) * 4 + (x & 3)];
                if (u < 0 || v < 0 || u >= W || v >= H) { dst[i] = grain < 0.25 + 0.5 * y / H ? C.table2 : C.table; continue; }
                let at = v * W + u, by = 0;
                if (shape) {
                    by = shape.lit[at] * amount;
                    const [mx, my] = [u - (shape.dx[at] * press * 0.09 | 0), v - (shape.dy[at] * press * 0.09 | 0)];
                    if (mx >= 0 && my >= 0 && mx < W && my < H) at = my * W + mx;
                }
                if (rip) {
                    const o = rip * clamp((front - far[at]) / 80), d = rips[at];
                    if (d < o) { dst[i] = far[at] < 60 * strain * (0.7 + 0.6 * grain) ? C.glow : C.sun; continue; }
                    if (o > 0.3 && d < o + 1.7) { dst[i] = C.torn; continue; }
                    if (fine && edge[at] < 1 && far[at] < 105) { dst[i] = C.sun; continue; }  // The last threads
                    if (o > 0.3 && d < o + 9) by += (1 - (d - o) / 9) * 1.4;
                    const beam = abs(atan2(y - cy, x - cx) * 2.9 % 1);  // Light that streams over the paper
                    if (beam < 0.42) by += 1.5 * strain * clamp((front - far[at]) / 60);
                }
                dst[i] = by ? SHIFT[clamp(floor(by + 0.2 + grain * 0.6), -2, 2) + 2][src[at]] : src[at];
            }
        }
    }

    function drawPresent(stage, s, t) {  // From the first fold until it bursts
        const {W, H, cx, cy, tie, work, buf, bow, bowSize} = s, {ease} = stage;
        if (t < FOLDED) {
            const done = FOLDS.filter(from => t >= from + 230).length;
            if (done) buf.set(s.stack[done - 1]); else buf.fill(0);
            FOLDS.forEach((from, n) => {
                if (t < from || t >= from + 230) return;
                const k = span(t, from, from + 190), a = (1 - k * k) * 1.72 + 0.12 * wave(t, from + 190, from + 230);
                const [c, d] = [cos(a), sin(a)];
                plane(s, buf, s.flaps[n], ...[[[0, 0, 0], [c, 0, d], [0, 1, 0]], [[W - W * c, 0, W * d], [c, 0, -d], [0, 1, 0]], [[0, H - H * c, H * d], [1, 0, 0], [0, c, -d]], [[0, 0, 0], [1, 0, 0], [0, c, d]]][n], a > 0.9 ? -2 : a > 0.45 ? -1 : a > 0.15 ? 1 : 0);
            });
            if (t < ACROSS) return show(s, s.over, buf);
        }
        work.set(s.whole);
        // Somebody looks out.
        const peeps = t >= RIP;
        if (peeps) {
            const e = t - RIP, wide = max(0.01, ease.back(span(e, 0, 220))) * (1 - ease.in(span(t, SNAP + 60, GASP + 60)));
            const looks = [[0, [0, 0.1]], [260, [-1, -0.1]], [560, [1, -0.1]], [840, [0, 0]], [1010, [0, 1]]];  // Left, right, at you, at the bow
            const [, look] = looks.filter(([from]) => e >= from).pop();
            const blink = max(wave(e, 200, 300), wave(e, 480, 590), wave(e, 800, 880), wave(e, 910, 1000));
            const cross = span(e, 1060, 1160);
            peep(s, work, wide, {look, lid: max(blink, cross * 0.34), cross, shut: e > 1230, up: 1.5 * (1 - ease.out3(span(e, 120, 300)))});
        }
        // The ribbon, until it snaps
        if (t < SNAP + 260) {
            const [across, down] = [ease.inOut(span(t, ACROSS, ACROSS + 300)), ease.inOut(span(t, DOWN, DOWN + 290))];
            const gone = ease.in(span(t, SNAP, SNAP + 260));
            const loose = from => (1 - ease.out3(span(t, from + 200, TIGHT + 130))) + gone * 0.9;
            if (gone) [[0, W, cx], [1, H, tie]].forEach(([way, long, knot]) => { ribbon(s, work, way, lerp(knot, long, gone), long, gone, t); ribbon(s, work, way, 0, knot * (1 - gone), gone, t); });
            else { if (across) ribbon(s, work, 0, 0, across * (W + 40), loose(ACROSS), t); if (down) ribbon(s, work, 1, 0, down * (H + 40), loose(DOWN), t); }
        }
        const unit = min(W, H) / 240;
        const pulled = span(t, TIGHT, TIGHT + 120) * (1 - ease.elastic(span(t, TIGHT + 150, TIGHT + 700)) * 0.62) * (1 - span(t, SNAP, SNAP + 120));
        const margin = 9 * unit * ease.back(span(t, TIGHT, TIGHT + 260));
        const poke = POKES.findIndex(from => t >= from && t < from + 300), hit = poke < 0 ? 0 : sin(sqrt(span(t, POKES[poke], POKES[poke] + 300)) * PI);
        const gasp = ease.back(span(t, GASP, GASP + 260)), strain = span(t, CRACK - 160, BURST);
        const shake = strain * 4 * unit, step = round(t / 41.7) % 2 ? 1 : -1;
        const way = poke ? 1 : -1;
        present(s, work, buf, {
            tight: pulled * 40 * unit, margin: margin * (1 + gasp * 0.9 - strain * 1.7),
            bulges: hit ? [{...s.pokes[poke], by: hit * 15 * unit}] : [], shape: hit ? s.pokes[poke].relief : gasp ? s.body : null, press: hit || gasp * (1 + strain * 0.35),
            dx: hit * way * 5 * unit + step * shake * 0.6, dy: -hit * 6 * unit - (t > RIP && t < RIP + 200 ? wave(t, RIP, RIP + 200) * 5 * unit : 0) + (round(t / 83.4) % 2 ? shake : -shake) * 0.5,
            strain, rip: t >= CRACK ? 1 + 8 * unit * span(t, CRACK, BURST) ** 1.6 : 0, front: 175 * ease.out(span(t, CRACK, BURST - 60)),
        });
        if (t >= BURST - 42) for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {  // One picture of light, with spikes
            const a = (atan2(y - cy, x - cx) / PI / 2 + 1) * 17, long = 0.42 + 0.34 * (1 - abs(a % 1 - 0.5) * 2) + 0.16 * (floor(a) % 3), d = hypot((x - cx) / cx, (y - cy) / cy);
            if (d < long) buf[i] = C.glow; else if (d < long + 0.09) buf[i] = C.sun;
        }
        // The bow pops up, is knocked about, and is shot off
        if (t >= BOW) {
            const k = ease.elastic(span(t, BOW, BOW + 560)) * (1 - 0.1 * wave(t, SNAP - 160, SNAP)), off = span(t, SNAP, SNAP + 420);
            const at = {x: cx + hit * way * 7 * unit + off * off * W * 0.1, y: tie + 9 * bowSize - hit * 11 * unit - off * H * 0.55, z: off ** 1.5 * s.lens * 0.86, my: 68 * bowSize,
                roll: hit * way * 0.12 + off * 2.6, tilt: off * 2.2, wide: k, high: k * (1 + 0.12 * hit)};
            if (off < 1) {
                if (k > 0.1 && !off) body(s, buf, bow, {...at, x: at.x + 4 * unit, y: at.y + 6 * unit, by: 'shadow'});
                body(s, buf, bow, {...at, by: off ? null : 0});
            }
            gleam(s, buf, t);
        }
        return show(s, s.over, buf);
    }

    // Sparks around the bow when it is tied, and a glint that runs over it
    function gleam(s, dst, t) {
        const {W, cx, cy, tie, bowSize} = s, k = span(t, BOW + 60, BOW + 560);
        const dot = (x, y, code) => { [x, y] = [round(x), round(y)]; if (x >= 0 && x < W && dst[y * W + x]) dst[y * W + x] = code; };
        if (k > 0 && k < 1) for (let n = 0; n < 14; n += 1) {
            const a = n / 14 * PI * 2 + 0.2, r = (70 + 75 * (1 - (1 - k) ** 2)) * bowSize * (n % 2 ? 1 : 1.25), size = (n % 2 ? 4 : 6) * (1 - k);
            for (let q = 0; q < 9; q += 1) dot(cx + cos(a) * r * 1.3 + q % 3 - 1, tie + sin(a) * r + floor(q / 3) - 1, C.sun);
            for (let q = -size; q <= size; q += 1) { dot(cx + cos(a) * r * 1.3 + q, tie + sin(a) * r, C.glow); dot(cx + cos(a) * r * 1.3, tie + sin(a) * r + q, C.glow); }
        }
        const run = span(t, BOW + 430, BOW + 720);
        if (run > 0 && run < 1) for (let y = 0; y < s.H; y += 1) for (let x = floor(cx - 110 * bowSize + run * 220 * bowSize - y * 0.4 + cy * 0.4), n = 0; n < 9 * bowSize; n += 1) {
            const i = y * W + x + n, color = floor(dst[i] / TONES) * TONES + 2;
            if (color === C.gold) dst[i] = shift(dst[i], 2);
        }
    }

    // ---- After the burst ----
    function hang(s, dst, {own, x, y}, {long, bent = 0, spin = 0}) {
        coil(s, dst, own, {x, y: y + own.pitch * own.turns * long * 0.47, roll: PI / 2, tilt: 0.35, long, bent, spin});
    }

    function drawBehind(stage, s, t) {  // On the back canvas: light, rags, scraps, and the bow at last
        const {W, H, cx, low, rags, scraps, seat, small, lens} = s, {ease} = stage, b = t - BURST;
        low.fill(0);
        const light = clamp(1.3 - b / 1520, 0, 1.3);
        if (light > 0) {
            const my = seat.y + 32;
            for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
                const turn = atan2(y - my, x - cx) * 14 / PI / 2 + b * 0.0006, k = abs(turn - floor(turn) - 0.5) * 2;
                const power = light * (k < 0.5 ? 1 : 0.35) * (1.15 - hypot(x - cx, y - my) / W), grain = BAYER[(y & 3) * 4 + (x & 3)];
                if (stage.light) {  // The page is gray there. So the light closes around the pop-up, and doesn't fade.
                    const inside = light * 1.45 - hypot((x - cx) / cx, (y - my) / H * 1.6);
                    if (inside > grain * 0.05) low[i] = inside < 0.05 ? C.pale : power > 0.98 + grain * 0.3 ? C.sun : k < 0.5 && power > 0.3 ? C.ray : C.air;
                } else if (power > grain * 1.05) low[i] = power > 0.98 + grain * 0.3 ? C.sun : power > 0.55 + grain * 0.4 ? C.ray : C.ray2;
            }
        }
        s.streamers.forEach((streamer, n) => {  // They drop out, and dangle until they hang still.
            const e = b - 330 - n * 130, calm = 1 - span(b, 1900, 2600);
            if (e > 0) hang(s, low, streamer, {long: 1 + calm * exp(-e / 420) * -0.9 * cos(e / 135), bent: 14 * calm * exp(-e / 700) * sin(e / 230 + n * 2), spin: 5 * calm * exp(-e / 500)});
        });
        const zoom = b > 1100 ? 1 : 1 / (1 + 0.16 * exp(-b / 160) * cos(b / 70));
        for (let y = 0, i = 0; y < H; y += 1) {
            const v = clamp(floor(H / 2 + (y + 0.5 - H / 2) * zoom), 0, H - 1) * W;
            for (let x = 0; x < W; x += 1, i += 1) { const code = rags[v + clamp(floor(cx + (x + 0.5 - cx) * zoom), 0, W - 1)]; if (code) low[i] = code; }
        }
        for (const {kind, body: own, x, y, late, sway, wide, turn, lean, over, size} of scraps) {
            const k = span(b, 120 + late * 700, 1350 + late * 900), up = 1 - k;
            if (!k) continue;
            const drift = sin(sway + k * 9) * up, at = {x: x + drift * wide, y: lerp(-40, y, kind === 'paper' ? k ** 1.15 : k * k)};
            if (kind !== 'paper') coil(s, low, own, {...at, roll: turn + up * (4 + sway), swing: up * sway * 2 + 0.25, tilt: up * 5});
            else body(s, low, own, {...at, roll: turn + drift * 0.8, tilt: lerp(lean + sway + 7, lean, ease.out(k)) + over, swing: drift * 0.9, wide: size, high: size, by: k === 1 ? 0 : null});
        }
        const fall = t - PLOP;
        if (fall > -420) {
            const k = span(fall, -420, 0), dent = exp(-max(0, fall) / 130) * cos(max(0, fall) / 45) * (fall >= 0 ? 0.3 * (1 - span(fall, 380, 600)) : 0), off = 1 - k;
            body(s, low, small, {x: seat.x + off * 30, y: seat.y - off * off * 0 - (1 - k * k) * (seat.y + 90 * seat.k) + 2, my: 92 * seat.k + PAD, roll: off * 2.4 + dent * 0.25, tilt: off * 5, wide: 1 + dent * 0.6, high: 1 - dent, by: fall >= 0 ? 0 : null});
        }
        show(s, stage.back, low);
    }

    function drawPieces(s, t, near) {
        const {pieces, buf, cx, cy, W, H, lens} = s, b = t - BURST;
        buf.fill(0);
        let any = 0;
        for (const {tex, x, y, n, inner, turn} of pieces) {
            const front = n % 5 < 2;
            if (front !== near) continue;
            const speed = 0.55 + (n * 37 % 11) / 22, k = b / 1000;
            const z = (inner ? 1.15 : 0.62) * lens * speed * (k * 1.6) ** 1.25 - (front ? 0 : lens * 0.18 * k);
            if (z > lens * 0.93) continue;
            const far = b * 0.19 * (W / 393) * (inner ? 0.75 : 1.2) * speed;
            const at = {x: x + cos(turn) * far, y: y + sin(turn) * far * 0.8 - 22 * k + 190 * k * k * (H / 240) + H * 1.5 * max(0, k * 2 - 1.05) ** 2, z, roll: (n % 2 ? 1 : -1) * k * (1.1 + speed), tilt: k * (n % 3 - 1 || 0.7) * 4.6 * speed, swing: k * (n % 2 ? 4.4 : -3.8) * speed};
            if (at.y - tex.h > H * 1.4) continue;
            body(s, buf, tex, at);
            any += 1;
        }
        s.flying.forEach(({own, turn, speed, sway}, n) => {  // Long strips that curl up on their way
            if (n % 3 === 0 === near) return;
            const k = b / 1000, z = lens * 0.95 * speed * k ** 1.2;
            if (z > lens * 0.9) return;
            coil(s, buf, own, {x: cx + cos(turn) * (0.28 * W + b * 0.13 * (W / 393)), y: cy + sin(turn) * (0.28 * H + b * 0.1) + 130 * k * k * (H / 240) + H * 1.5 * max(0, k * 2 - 1.05) ** 2, z, roll: turn + k * 3 * sway, tilt: k * 8, swing: sway + k * 2.5, open: 1.25 - 0.35 * min(1, k * 2)});
            any += 1;
        });
        return any;
    }

    // Where the present really is. The pop-up can get a line shorter once the font of the note is there,
    // after the stage was measured.
    function places(stage) {
        const {rest, present, dom} = stage, own = dom.present.getBoundingClientRect(), top = own.top + own.height - 71;
        const by = round(top) - round(present.y);
        return {rest: {...rest, y: round(rest.y) + by}, spot: {x: round(own.left) + 8, y: round(top)}};
    }

    function drawPokemon(stage, s, t) {
        const {sharp: g, size, inked, image: own} = s, {mon, art, ease, w, h} = stage, {rest, spot} = places(stage), b = t - BURST, hit = t - LAND;
        // The present pops up in the pop-up when somebody jumps, and its lid comes off just in time.
        const squash = hit >= 0 ? exp(-hit / 120) * cos(hit / 48) * 0.42 * (1 - span(hit, 260, 400)) : 1 - ease.back(span(t, LEAVE, LEAVE + 230)) - 0.12 * wave(t, LAND - 260, LAND);
        const [pw, ph] = [round(80 * (1 + min(0.42, squash) * 0.5) / 2) * 2, round(66 * (1 - squash))];
        const place = image => ph > 0 && g.drawImage(image, spot.x + 40 - pw / 2, spot.y + 66 - ph, pw, ph);
        const pop = span(t, LAND - 300, LAND + 230), before = t < LAND - 300;
        place(art.inside);
        // Where its middle is, and how large it is. It leaps up as large as it is, and shrinks only on its way down.
        const big = size * lerp(1, 1.16, ease.back(span(t, BURST, HANG))), goal = mon.size;
        const [x1, y1] = [rest.x + rest.w / 2, rest.y + rest.h / 2];
        const up = ease.out(span(t, LEAVE, FALL)), down = span(t, FALL, LAND), peak = big * 0.66;
        const scale = t < LEAVE ? big : t < FALL ? lerp(big, peak, up) : lerp(peak, goal, down ** 1.6);
        const x = lerp(w / 2, x1, up), high = peak * own.height * 0.3;
        const joy = wave(t, HOP, HOP + 270), bump = max(0, 1 - abs(t - HOP - 310) / 90);  // A hop, because it is out at last
        const y = t < FALL ? lerp(h / 2, high, up) - joy * h * 0.075 : lerp(high, y1, down * down);
        const large = scale > goal * 3;  // Then the present is behind it, and not around it.
        if (before || large) place(art.front);
        if (before) place(art.lid);
        if (large) flyLid();
        const crouch = span(t, LEAVE - 170, LEAVE - 50) * (1 - span(t, LEAVE, LEAVE + 60));
        const stretch = hit >= 0 ? -squash * 0.8 : 0.1 * wave(t, BURST, HANG) + 0.05 * joy - 0.09 * bump - 0.15 * crouch + 0.17 * wave(t, LEAVE + 30, FALL) - 0.05 * wave(t, FALL - 90, FALL + 90) + 0.22 * span(t, FALL + 60, LAND);
        const image = scale > goal * 2.2 ? inked : own, [iw, ih] = [image.width * scale * (1 - stretch * 0.7), image.height * scale * (1 + stretch)];
        const lean = t < LEAVE ? sin((t - HANG) / 68) * 0.07 * wave(t, HANG - 60, LEAVE - 150) : 0;
        g.save();
        const foot = y + own.height * scale / 2 + (image === inked ? scale : 0);  // It is squashed towards its feet.
        g.translate(x, foot);
        g.rotate(lean);
        g.translate(-x, -foot);
        const gap = s.joke ? 30 * min(ease.back(span(t, HANG + 60, HANG + 200)), 1 - span(t, FALL + 30, FALL + 110)) : 0;
        if (gap > 1 && image === inked) {  // Hello?
            const e = t - HANG - 200, [, look] = [[-1e4, [0, 0]], [60, [-1, 0]], [190, [1, 0]], [320, [0, 0]], [LEAVE - HANG - 200, [0, 1]]].filter(([from]) => e >= from).pop();
            const open = openBall(stage, s, round(gap), {look, lid: e < 0 ? 0.7 : e > 330 && e < 390 ? 1 : 0}), cell = iw / s.fine.width;
            g.drawImage(open, round(x - iw / 2), round(foot - ih - 40 * cell), round(iw), round(ih + 40 * cell));
        } else g.drawImage(image === inked ? s.fine : image, round(x - iw / 2), round(foot - ih), round(iw), round(ih));
        g.restore();
        if (!before && !large) { place(art.front); flyLid(); }
        function flyLid() {
            if (!pop || pop >= 1) return;
            g.save();
            g.translate(spot.x + 40 + pop * 210, spot.y + 12 - (pop * 1.6 - pop * pop * 1.1) * 330);
            g.rotate(pop * 7);
            g.drawImage(art.lid, -40, -12);
            g.restore();
        }
        return hit;
    }

    function puff(stage, dst, e) {  // What flies up when something heavy lands in a present full of confetti
        const {W, cell} = stage, {spot} = places(stage), [x0, y0, k] = [(spot.x + 40) / cell, (spot.y + 6) / cell, e / 1000];
        for (let n = 0; n < 30; n += 1) {
            const a = PI * (1.08 + 0.84 * ((n * 0.618) % 1)), fast = (70 + n * 37 % 90) * 2.4 / cell, rise = sin(a) * fast * 1.7;
            const [x, y] = [round(x0 + cos(a) * (9 + fast * 1.5 * k)), round(y0 + rise * k + 620 / cell * k * k)], turned = cos(n + e / 90), wide = max(1, round(3 * abs(turned)));
            if (y > y0 + 2 || e < 40 + n % 3 * 30) continue;
            for (let v = 0; v < 2 + n % 2; v += 1) for (let u = 0; u < wide; u += 1) if (x + u >= 0 && x + u < W && y + v >= 0) dst[(y + v) * W + x + u] = shift(JUNK[n % JUNK.length], turned > 0.3 ? 1 : turned < -0.3 ? -1 : 0);
        }
    }

    function open(stage, t, n) {
        const s = prepare(stage), {dom, art} = stage;
        if (n === 1) {
            Object.assign(s, {before: s.roll, lag: max(0, 0.8 - s.roll) * 640});
            finish(s);
            meet(stage, s);
            stage.set(dom.box, {transform: 'none'});
        }
        const T = t - s.lag;
        if (T < FOLDED) {
            s.roll = lerp(s.before, 1, span(t, 0, s.lag + 160));
            s.corners = s.corners.map(k => max(0, k - 0.22));
            drawSheet(stage, s);
            const {spot} = places(stage);
            for (const part of ['inside', 'front', 'lid']) s.sharp.drawImage(art[part], spot.x, spot.y);
        }
        if (T < 0) return;
        if (T < BURST) return void drawPresent(stage, s, T);
        const b = T - BURST;
        // Everything springs back to its size.
        const swell = b < 700 ? 1 - 0.1 * exp(-b / 130) * cos(b / 60) : 1;
        const bounce = T >= PLOP ? round(9 * exp(-(T - PLOP) / 120) * cos((T - PLOP) / 60)) : T >= LAND ? round(20 * exp(-(T - LAND) / 110) * cos((T - LAND) / 55)) : 0;
        const knock = T >= LAND && T < LAND + 400 ? round(9 * exp(-(T - LAND) / 90) * cos((T - LAND) / 45)) : 0;  // The whole page feels it.
        stage.set(dom.page, {transform: swell !== 1 ? `scale(${swell.toFixed(4)})` : knock ? `translateY(${knock}px)` : 'none', transformOrigin: '50% 50%'});
        stage.set(dom.box, {transform: bounce ? `translateY(${bounce}px)` : 'none'});
        drawBehind(stage, s, T);
        if (drawPieces(s, T, false)) show(s, stage.front, s.buf);
        const near = drawPieces(s, T, true), puffs = T >= LAND && T < LAND + 800;
        if (puffs) puff(stage, s.buf, T - LAND);
        if (near || puffs) show(s, s.over, s.buf);
        if (!s.landed) {
            const hit = drawPokemon(stage, s, T);
            if (hit > 420) { s.landed = true; stage.land(); s.sharp.clearRect(0, 0, stage.w, stage.h); }
        }
        if (T >= WORDS) stage.words();
        if (T >= DONE) stage.done();
    }

    // ---- The ending that lives on ----
    // A draft still goes through the torn window. Paper flutters, scraps sail down onto the pile, and
    // leave it again when it blows. And somebody lives under it.
    const JUNK = [C.star, C.pale, C.gold, C.stripe + 1, C.torn, C.star, C.gold + 1, C.pale];

    // Which cells move when the edge of the paper does, how loose they are, and in which direction they go
    function loosen(s) {
        const {W, H, cx, cy, rags} = s, reach = 30 * clamp(min(W, H) / 240, 0.62, 1.5);
        const inside = spread(Uint8Array.from(rags, code => (code ? 255 : 0)), W, H), outside = spread(Uint8Array.from(rags, code => (code ? 0 : 255)), W, H);
        const cells = [];
        for (let i = 0; i < rags.length; i += 1) if (rags[i] ? inside[i] < reach : outside[i] < 9) cells.push(i);
        const turn = i => atan2((i / W | 0) + 0.5 - cy, i % W + 0.5 - cx);
        s.loose = {
            cells: Uint32Array.from(cells), weight: Float32Array.from(cells, i => (rags[i] ? (1 - inside[i] / reach) ** 1.4 : 1)),
            turn: Uint16Array.from(cells, i => (turn(i) / PI / 2 + 1) * WAVES % WAVES), dx: Float32Array.from(cells, i => cos(turn(i))), dy: Float32Array.from(cells, i => sin(turn(i))),
        };
    }
    const WAVES = 1024;

    // A scrap in the pose it lies in
    const lying = ({kind, x, y, turn, lean, over}) => (kind === 'paper' ? {x, y, roll: turn, tilt: lean + over, swing: 0, by: 0} : {x, y, roll: turn, tilt: 0, swing: 0.25});
    function drawScrap(s, dst, {kind, body: own, size}, pose) {
        if (kind === 'paper') body(s, dst, own, {...pose, wide: size, high: size}); else coil(s, dst, own, pose);
    }
    // Its picture, so that it needn't be bent anew while it lies still
    function keep(s, scrap) {
        const {W, H, work} = s, far = ceil(scrap.kind === 'paper' ? scrap.body.w * 0.8 : scrap.body.radius * 2 + scrap.body.pitch * scrap.body.turns);
        const [left, top, right, bottom] = [max(0, floor(scrap.x) - far), max(0, floor(scrap.y) - far), min(W, ceil(scrap.x) + far), min(H, ceil(scrap.y) + far)];
        for (let y = top; y < bottom; y += 1) work.fill(0, y * W + left, y * W + right);
        drawScrap(s, work, scrap, lying(scrap));
        const w = max(1, right - left), h = max(1, bottom - top), data = new Uint8Array(w * h);
        let crown = h;
        for (let y = 0; y < bottom - top; y += 1) {
            data.set(work.subarray((top + y) * W + left, (top + y) * W + left + w), y * w);
            if (crown === h) for (let x = 0; x < w; x += 1) if (data[y * w + x]) { crown = y; break; }
        }
        scrap.look = {w, h, data, left, top, crown: top + crown};
    }
    function stamp(dst, W, H, {w, h, data}, left, top) {
        for (let y = max(0, -top); y < h && top + y < H; y += 1) for (let x = max(0, -left), i = y * w + x, to = (top + y) * W + left + x; x < w && left + x < W; x += 1, i += 1, to += 1) if (data[i]) dst[to] = data[i];
    }

    // Somebody small, up to the shoulders. The eyes are drawn anew every time.
    const drawHead = k => sketch(44 * k, 74 * k, k, ({put, rim}) => {
        const HEAD = 'M4 25C3 10 11 3 22 3C33 3 41 10 40 25C40 34 39 40 41 74L3 74C5 40 4 34 4 25Z', EAR = 'M4 13C-1 4 6 -1 12 3C15 5 16 8 14 11Z';
        const line = max(1.3, 1.9 * sqrt(k)), fur = C.lid - 1;
        for (const mirror of [0, 44]) { put(EAR, fur, {mirror, as: `ear${mirror}`}); put(EAR, C.ink, {mirror, width: line}); }
        put(HEAD, fur, {as: 'head'});
        rim('head', -2, -2, 1);
        rim('head', 3, 1, -1);
        put(HEAD, C.ink, {width: line});
    });

    // An eye of few cells, `wide` and `tall`, from its inner edge at x and its upper edge at y
    function smallEye(dst, W, seen, [x0, y0, wide, tall], side, {look, lid, shut}) {
        const put = (x, y, code) => { const at = side < 0 ? x0 - x : x0 + x; if (seen(at, y0 + y)) dst[(y0 + y) * W + at] = code; };
        const round2 = (x, y, w, h) => x >= 0 && y >= 0 && x < w && y < h && !((x < 1 || x >= w - 1) && (y < 1 || y >= h - 1)) && !(h > 9 && (((x < 1 || x >= w - 1) && (y < 2 || y >= h - 2)) || ((x < 2 || x >= w - 2) && (y < 1 || y >= h - 1))));
        if (shut) {
            for (let n = 0; n < wide; n += 1) for (const way of [-1, 1]) for (const thick of [0, 1]) put(n, round(tall / 2 + way * (n * 0.45 + 0.5)) - thick, C.eye);
            return;
        }
        const [iw, ih] = [round(wide * 0.62), round(tall * 0.62)], [pw, ph] = [max(2, iw - 2), max(3, ih - 3)];
        const ix = round((wide - iw) / 2 * (1 + (side < 0 ? -look[0] : look[0]) * 0.95)), iy = round((tall - ih) / 2 * (1 + look[1] * 0.95)), shut_ = round(lid * tall);
        for (let y = -1; y <= tall; y += 1) for (let x = -1; x <= wide; x += 1) {
            if (!round2(x, y, wide, tall)) { if (round2(x + 1, y + 1, wide + 2, tall + 2)) put(x, y, C.ink); continue; }
            const [u, v] = [x - ix, y - iy], glint = side < 0 ? iw - 1 - u : u;  // The light comes from the upper left for both.
            put(x, y, y < shut_ ? (y === shut_ - 1 ? C.ink : C.lid) : (glint >= 1 && glint < 1 + max(1, round(iw / 3)) && v >= 1 && v < 1 + max(1, round(ih / 3.4))) ? C.eye
                : round2(u - 1, v - 1, pw, ph) ? C.pupil : round2(u, v, iw, ih) ? (v > ih * 0.62 ? C.iris + 1 : C.iris) : y < shut_ + 1 ? C.eye - 1 : C.eye);
        }
    }

    // A plane that somebody folded of the paper: two wings and a keel, from the tail to the nose
    const foldPlane = unit => {
        const long = round(34 * unit), wing = (wide, code, crease) => sketch(long, wide, 1, ({put}) => {
            const path = `M0 0L${long} 0L0 ${wide}Z`;
            put(path, code, {as: 'wing'});
            if (crease) put(`M0 ${wide * 0.45}L${long} 0`, (x, y, own) => shift(own, -1), {width: 1, inside: 'wing'});
            put(`M0.5 ${wide - 0.5}L${long - 0.5} 0.5M0.5 0L0.5 ${wide}`, C.ink, {width: 1.3, inside: 'wing'});
        });
        return {long, wing: wing(round(16 * unit), C.back, true), keel: wing(round(9 * unit), (x, y) => printed(x + 3, y + 5)), trail: Array.from({length: 40}, () => [-9, -9])};
    };
    function drawPlane(s, dst, {long, wing, keel}, {x, y, h, way, bank}) {
        const [c, d, e, f] = [cos(h), sin(h), cos(bank), sin(bank)];
        const at = (along, down, near) => { const [y2, z2] = [down * e + near * f, near * e - down * f]; return [way * (along * c - y2 * d), along * d + y2 * c, z2]; };
        const put = (tex, down, near, by) => { const tail = at(-long / 2, 0, 0); plane(s, dst, tex, [x + tail[0], y + tail[1], tail[2]], at(1, 0, 0), at(0, down, near), by); };
        put(wing, -0.12, -1, -1);
        put(keel, 1, 0.1, 0);
        put(wing, -0.12, 1, 2);
    }

    function begin(stage, s) {
        const {W, H, box, cell, random} = stage, unit = clamp(min(W, H) / 240, 0.62, 1.3), many = s.scraps.length - 4;
        const [pile, ledge] = [s.scraps.slice(0, many), s.scraps.slice(many)].map(list => list.map((scrap, n) => ({...scrap, n, mode: 'lie', since: -1e5, spring: -1e5})));
        const more = round(clamp(W / 80, 3, 7));
        for (let n = 0; n < more; n += 1) {  // These come from above, one after the other.
            const like = pile[(n * 7 + 2) % many];
            pile.push({...like, n: many + n, depth: 0.25 + 0.7 * random(), mode: 'away', ready: 250 + n * 2100, over: random() < 0.4 ? PI : 0});
        }
        pile.forEach((scrap, n) => { scrap.depth ??= n / many; });
        pile.sort((one, two) => one.depth - two.depth);
        const bits = Array.from({length: round(clamp(sqrt(W * H) / 8.5, 15, 44))}, (_, n) => ({n, mode: 'away', ready: 300 + n * 420, x: 0, y: 0, vx: 0, vy: 0, code: JUNK[n % JUNK.length], star: n % 6 === 5}));
        [...pile, ...ledge].forEach(scrap => { if (scrap.mode === 'lie') keep(s, scrap); });
        const life = {
            random, unit, many, pile, ledge, bits, box: [box.x, box.y, box.x + box.w, box.y + box.h].map(side => round(side / cell)),
            floor: x => H * 0.03 + H * 0.085 * (x / W * 2 - 1) ** 2,  // How high the pile lies there
            gust: {at: 3400, way: 1, power: 0.65}, owed: 0, slip: 9000, spring: 1100, bows: {0: s.small}, glint: 2300, plane: {...foldPlane(unit), at: 14000}, scratch: new Uint8Array(W * H), push: new Float32Array(WAVES), tone: new Float32Array(WAVES),
            head: drawHead(unit), peek: {at: 5600}, peeks: 0, springs: 0, last: null,
        };
        return life;
    }

    // How strongly it blows at x, below 0 to the left
    const wind = ({gust: {at, way, power}}, W, x, t) => { const e = t - at - (way > 0 ? x : W - x) / W * 1500; return e > 0 && e < 2800 ? way * power * sin(e / 2800 * PI) ** 2 : 0; };

    function landing(life, scrap, W, H) {  // Where a scrap will lie next: where the least others are
        const {random, pile} = life, spots = Array.from({length: 4}, () => (random() * 1.02 - 0.01) * W);
        const room = x => pile.reduce((near, other) => (other !== scrap && other.mode === 'lie' || other.mode === 'fall' ? min(near, abs(other.x - x)) : near), W);
        scrap.x = spots.reduce((best, x) => (room(x) > room(best) ? x : best));
        rest(life, scrap, H);
        return scrap;
    }
    const rest = ({floor: high}, scrap, H) => { scrap.y = H - (scrap.kind === 'paper' ? 0 : scrap.body.radius) - 1 - (1 - scrap.depth) * high(scrap.x); };

    function alive(stage, s, t, n) {
        const {W, H, low, rags, seat} = s, {ease} = stage;
        if (n === 1 || !s.life) s.life = begin(stage, s);
        const {life} = s, {random, unit, pile, ledge, bits, peek, box, gust} = life, soft = ease.inOut(span(t, 0, 2600)), blow = x => wind(life, W, x, t);
        if (t > gust.at + 4600) life.gust = {at: t + 5200 + 6500 * random(), way: random() < 0.5 ? -1 : 1, power: 0.6 + 0.4 * random()};

        // ---- The paper around the window, and the curls that hang from it ----
        low.set(rags);
        const {push, tone, scratch} = life, {cells, weight, turn, dx, dy} = s.loose, step = PI * 2 / WAVES;
        for (let j = 0; j < WAVES; j += 1) {
            const a = j * step, g = blow(W / 2 + cos(a) * W / 2);
            push[j] = unit * (soft * (1.5 * sin(a * 7 + t / 1310) + 1.1 * sin(a * 16 - t / 890)) + abs(g) * (2.2 + 3.4 * sin(a * 23 - sign(g) * t / 210)));
        }
        for (let j = 0; j < WAVES; j += 1) tone[j] = (push[(j + 5) % WAVES] - push[(j + WAVES - 5) % WAVES]) * 0.75;
        for (let k = 0; k < cells.length; k += 1) {
            const i = cells[k], w = weight[k], d = push[turn[k]] * w, x = i % W, y = i / W | 0;
            const code = rags[clamp(round(y + dy[k] * d), 0, H - 1) * W + clamp(round(x + dx[k] * d), 0, W - 1)];
            const lit = tone[turn[k]] * w, grain = BAYER[(y & 3) * 4 + (x & 3)];
            low[i] = code && (lit > 0.45 + grain * 0.5 ? shift(code, 1) : lit < -0.45 - grain * 0.5 ? shift(code, -1) : code);
        }
        for (const streamer of s.streamers) {
            const {x, y, own, n: k} = streamer, g = blow(x), reach = ceil(own.pitch * own.turns * 1.4), wide = ceil(own.radius * 2 + 26);
            streamer.swing = (streamer.swing || 0) * 0.94 + g * 1.5;
            const [left, top, right, bottom] = [max(0, x - wide), max(0, floor(y - 6)), min(W, x + wide), min(H, ceil(y + reach))];
            for (let line = top; line < bottom; line += 1) scratch.fill(0, line * W + left, line * W + right);
            hang(s, scratch, streamer, {long: 1 + soft * 0.055 * sin(t / 1150 + k * 2) - 0.055 * soft * sin(k * 2) + abs(g) * 0.05, bent: soft * 3.4 * sin(t / 1730 + k * 2.4) + streamer.swing, spin: soft * 1.5 * sin(t / 2900 + k)});
            for (let line = top; line < bottom; line += 1) for (let i = line * W + left, end = line * W + right; i < end; i += 1) if (scratch[i] && !low[i]) low[i] = scratch[i];
        }

        // ---- Somebody small ----
        const some = peek.hat ? somebody(s, life, t) : null;
        if (!peek.hat && t > peek.at) hide(life, W, H, t);

        // ---- The pile, from the back to the front ----
        if (t > life.spring) {
            const curls = [...pile, ...ledge].filter(scrap => scrap.kind !== 'paper' && scrap.mode === 'lie' && scrap.x > 0 && scrap.x < W);
            if (curls.length) (life.springs++ ? curls[floor(random() * curls.length)] : curls.reduce((best, curl) => (abs(curl.x - W * 0.3) < abs(best.x - W * 0.3) ? curl : best))).spring = t;
            life.spring = t + 3600 + 4800 * random();
        }
        const lie = pile.filter(scrap => scrap.mode === 'lie' && scrap !== peek.hat && t - scrap.since > 5000);
        if (life.owed > 1 && t > life.slip && lie.length) {  // One slips off, down and out of the window.
            Object.assign(lie[floor(random() * lie.length)], {mode: 'slip', since: t});
            life.owed -= 1;
            life.slip = t + 4500 + 3500 * random();
        }
        for (const scrap of pile) {
            if (scrap === peek.hat && some) { stamp(low, W, H, some.head, some.left, some.top); some.look(low); drawScrap(s, low, scrap, some.hat); continue; }
            pileScrap(s, life, scrap, t, some, blow(scrap.x));
        }

        // ---- Confetti ----
        for (const bit of bits) confetti(s, life, bit, t, blow(bit.x));

        fly(s, life, t);

        // ---- What lies on the pop-up ----
        for (const scrap of ledge) pileScrap(s, life, scrap, t, null, blow(scrap.x) * 0.7);
        const g = blow(seat.x), breath = 0.75 * sin(t / 1270) + 0.25 * sin(t / 2310);
        const [left, right] = [breath - g * 0.9, breath + g * 0.9].map(lift => bowAt(s, life, soft * lift));
        const {w, h} = left, [atX, atY] = [round(seat.x - w / 2), round(seat.y + 2 - 92 * seat.k - PAD)];
        const run = (t - life.glint) / 900;
        if (run > 1) life.glint = t + 5200 + 2600 * random();
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const code = (x < w / 2 ? left : right).data[y * w + x], [toX, toY] = [atX + x, atY + y];
            if (!code || toX < 0 || toY < 0 || toX >= W || toY >= H) continue;
            const bar = x + y * 0.45 - run * (w + h * 0.45 + 8);
            low[toY * W + toX] = run > 0 && floor(code / TONES) * TONES + 2 === C.gold && ((bar > -6 && bar < 0) || (bar > 2 && bar < 4)) ? shift(code, 2) : code;
        }
        if (run > 0.55 && run <= 1) {  // It ends in a spark on the tip of the bow.
            const big = round(5 * unit * sin((run - 0.55) / 0.45 * PI)), [x0, y0] = [atX + round(w * 0.88), atY + round(h * 0.14)];
            for (let k = -big; k <= big; k += 1) for (const [x, y] of [[x0 + k, y0], [x0, y0 + k]]) if (x >= 0 && y >= 0 && x < W && y < H) low[y * W + x] = C.glow;
        }
        show(s, stage.back, low);
    }

    // Once in a while a paper plane sails by below the pop-up, and does a trick because it can.
    function fly(s, life, t) {
        const {W, H, low} = s, {plane: it, random, unit, box} = life, {trail} = it;
        if (t < it.at) return;
        if (!it.way) Object.assign(it, {way: random() < 0.5 ? -1 : 1, x: -60, turned: 0, from: t, count: 0, y: lerp(box[3], H, box[3] < H * 0.72 ? 0.4 : 0.3)});  // x is how far it has come.
        const {way} = it, tight = 30, fast = 2.5 * unit * (it.turned > 0 && it.turned < tight ? 1.15 : 1);
        if (it.turned ? it.turned < tight : it.x > W * 0.77) it.turned += 1;
        const h = 0.1 * sin((t - it.from) / 900) - 0.05 - it.turned / tight * PI * 2;
        it.x += cos(h) * fast;
        it.y += sin(h) * fast;
        const x = way > 0 ? it.x : W - it.x;
        trail[it.count % trail.length] = [x - way * cos(h) * 17 * unit, it.y - sin(h) * 17 * unit];
        it.count += 1;
        for (let n = 1; n < trail.length; n += 1) {  // The dashes that it leaves behind
            const [u, v] = trail[(it.count + trail.length - n) % trail.length].map(round);
            if (n < it.count && (it.count - n) % (n > 24 ? 4 : 2) === 0) for (let k = 0; k < 2; k += 1) if (u + k >= 0 && v >= 0 && u + k < W && v < H) low[v * W + u + k] = C.pale;
        }
        drawPlane(s, low, it, {x, y: it.y, h, way, bank: 0.42 + 0.16 * sin((t - it.from) / 700)});
        if (it.x > W + 130 * unit) Object.assign(it, {way: 0, at: t + 36000 + 22000 * random()});
    }

    function bowAt(s, life, lift) {  // One of nine pictures, made when it is needed
        const step = round(clamp(lift, -1.33, 1.33) * 3);
        return life.bows[step] ||= drawBow(s.seat.k, PAD, step / 3);
    }

    function pileScrap(s, life, scrap, t, some, g) {
        const {W, H, low} = s, {random, unit} = life, e = (t - scrap.since) / 1000, pose = lying(scrap);
        if (scrap.mode === 'away') {
            if (t < scrap.ready) return;
            Object.assign(landing(life, scrap, W, H), {mode: 'fall', since: t, sway: random() * 6.3, turn: scrap.kind === 'paper' ? random() * 6.3 : (random() - 0.5) * 0.8, takes: (H + 40) / (21 + 8 * random()) * 1000, from: (random() - 0.5) * W * 0.3, wide: (13 + 13 * random()) * unit});
            return;
        }
        if (scrap.mode === 'fall') {  // It rocks like a leaf: at the end of each swing it almost stands still.
            const k = (t - scrap.since) / scrap.takes;
            if (k >= 1) {
                Object.assign(scrap, {mode: 'lie', since: t, spring: scrap.kind === 'paper' ? -1e5 : t});
                life.owed += 1;
                keep(s, scrap);
                return stamp(low, W, H, scrap.look, scrap.look.left, scrap.look.top);
            }
            if (k < 0.85) { scrap.x = clamp(scrap.x + g * 1.5, 0, W); rest(life, scrap, H); }
            const calm = min(1, (1 - k) * 7), swing = scrap.sway + e * 2.15, aside = sin(swing) * calm;
            const at = {x: scrap.x + scrap.from * (1 - k) + aside * scrap.wide, y: lerp(-34, scrap.y, k) - 8 * unit * sin(swing) ** 2 * calm};
            if (scrap.kind === 'paper') return drawScrap(s, low, scrap, {...at, roll: scrap.turn + aside * 0.45, tilt: scrap.lean + scrap.over + (0.35 * cos(swing) - 0.15) * calm, swing: aside * 0.75, by: calm < 0.4 ? 0 : null});
            return drawScrap(s, low, scrap, {...at, roll: scrap.turn + aside * 0.7, tilt: 0, swing: 0.25 + aside * 0.4, spin: (1 - k) * 9, long: 1 + 0.12 * sin(swing * 2) * calm});
        }
        if (scrap.mode === 'go') {  // Taken along by the draft
            const at = {x: scrap.x + scrap.way * (7 * e + 17 * e * e), y: scrap.y - scrap.rise * (1 - exp(-e * 1.25)) + 5 * unit * sin(e * 3.1) * min(1, e)};
            if (at.x < -45 || at.x > W + 45) return void Object.assign(scrap, {mode: 'away', ready: t + 400 + 2200 * random()});
            return drawScrap(s, low, scrap, {...pose, ...at, roll: pose.roll + scrap.way * e * 0.85, tilt: pose.tilt + e * 1.3, swing: pose.swing + sin(e * 2.2) * 0.5, by: e < 0.2 ? pose.by : null});
        }
        if (scrap.mode === 'slip') {
            const at = {x: scrap.x + 5 * sin(e * 1.4) * min(1, e), y: scrap.y + 3 * e + 7 * e * e};
            if (at.y > H + 48) return void Object.assign(scrap, {mode: 'away', ready: t + 400 + 2200 * random()});
            return drawScrap(s, low, scrap, {...pose, ...at, roll: pose.roll + 0.16 * e * (scrap.n % 2 ? 1 : -1)});
        }
        if (!scrap.look || scrap.look.left > W) return;
        if (life.owed && abs(g) > 0.42 && scrap.n >= 0 && t - scrap.since > 5000 && scrap.depth !== undefined && scrap !== life.peek.hat && (g > 0) === (scrap.x > W / 2) && random() < 0.06) {
            life.owed -= 1;
            Object.assign(scrap, {mode: 'go', since: t, way: sign(g), rise: (18 + 34 * random()) * unit});
        }
        // Lying there, it lifts a little when it blows, wobbles when somebody passes below, and a curl can spring.
        const jolt = t - scrap.spring, near = some && some.stir ? max(0, 1 - abs(scrap.x - some.stir) / 26 / unit) : 0;
        const flap = abs(g) > 0.03 ? g * (0.75 + 0.45 * sin(t / 230 + scrap.n * 2)) : 0;
        if (!flap && !near && jolt > 5200) return stamp(low, W, H, scrap.look, scrap.look.left, scrap.look.top);
        const hop = near * 3.2 * unit * abs(sin(t / 150 + scrap.n * 1.7));
        if (scrap.kind === 'paper') drawScrap(s, low, scrap, {...pose, y: pose.y - hop - abs(flap) * 2.5, roll: pose.roll + flap * 0.12 + near * 0.12 * sin(t / 170 + scrap.n), tilt: pose.tilt - flap * 0.3});
        else drawScrap(s, low, scrap, {...pose, y: pose.y - hop, roll: pose.roll + flap * 0.16 + near * 0.1 * sin(t / 170 + scrap.n), spin: flap * 0.8, long: 1 + (jolt < 5200 ? 0.34 * exp(-jolt / 1150) * sin(jolt / 165) * (1 - span(jolt, 4000, 5200)) : 0) + abs(flap) * 0.1});
    }

    // Two or three cells of paper that turn over and over. They land on the pile and on the pop-up.
    function confetti(s, life, bit, t, g) {
        const {W, H, low} = s, {random, unit, box: [left, top, right], floor: high} = life;
        if (bit.mode === 'away') {
            if (t < bit.ready) return;
            Object.assign(bit, {mode: 'fall', x: random() * W, y: -3 - random() * 12, fall: (1.15 + 0.85 * random()) * H / 240, phase: random() * 6.3, share: random(), since: t, vy: 0, vx: 0, behind: random() < 0.3});
        }
        const on = !bit.behind && bit.x > left + 2 && bit.x < right - 3 && bit.y < top + 2, ground = on ? top - 1 : H - 1 - bit.share * high(bit.x) * 1.15;
        if (bit.mode === 'fall') {
            bit.phase += 0.21;
            bit.vx = bit.vx * 0.93 + g * 0.22;
            bit.vy = min(bit.fall, bit.vy + 0.13);
            bit.x += bit.vx + 0.55 * sin(bit.phase * 0.55 + bit.n);
            bit.y += bit.vy * (1 + 0.3 * sin(bit.phase * 1.1));
            if (bit.y >= ground && bit.vy > 0) Object.assign(bit, {mode: 'lie', y: ground, since: t, stay: 7000 + 13000 * random()});
        } else if (abs(g) > 0.45 && t - bit.since > 2500 && random() < 0.14) Object.assign(bit, {mode: 'fall', vx: sign(g) * (1.6 + random()), vy: -1.5 - 1.2 * random()});
        else if (t - bit.since > bit.stay) Object.assign(bit, {mode: 'fall', behind: true, vy: 0, share: -0.6});
        if (bit.x < -5 || bit.x > W + 5 || bit.y > H + 4) return void Object.assign(bit, {mode: 'away', ready: t + 200 + 1800 * random()});
        const turned = cos(bit.phase), wide = bit.mode === 'lie' ? 3 : max(1, round(3 * abs(turned))), tall = bit.mode === 'lie' ? 1 + bit.n % 2 : 2 + bit.n % 2, x0 = round(bit.x - wide / 2), y0 = round(bit.y) - tall + 1;
        const dot = (x, y, code) => { if (x >= 0 && y >= 0 && x < W && y < H) low[y * W + x] = code; };
        if (bit.star && unit > 0.8) for (const [y, row] of ['..#..', '#####', '.###.', '.#.#.'].entries()) for (let x = 0; x < 5; x += 1) { if (row[x] === '#') dot(round(bit.x) + x - 2, y0 + y - (bit.mode === 'lie' ? 3 : 1), y < 2 ? C.star + 1 : C.star); }
        else for (let y = 0; y < tall; y += 1) for (let x = 0; x < wide; x += 1) dot(x0 + x, y0 + y, shift(bit.code, bit.mode === 'lie' ? 0 : turned > 0.35 ? 1 : turned < -0.35 ? -1 : 0));
    }

    // Somebody small looks for a piece of paper to hide under, where not much lies in front of it.
    function hide(life, W, H, t) {
        const {random, pile, unit, peek, last} = life;
        const spots = pile.flatMap((scrap, n) => {
            if (scrap.kind !== 'paper' || scrap.mode !== 'lie' || scrap === last || scrap.x < 26 * unit || scrap.x > W - 26 * unit) return [];
            const crown = pile.reduce((top, other, k) => (k > n && other.mode === 'lie' && abs(other.x - scrap.x) < 30 * unit ? min(top, other.look.crown + (abs(other.x - scrap.x) > 20 * unit ? 6 : 0)) : top), H);
            return [{scrap, up: H - crown + 32 * unit, cost: H - crown + scrap.body.w * 0.5 + random() * 12}];
        }).sort((one, two) => one.cost - two.cost);
        if (!spots.length) { peek.at = t + 3000; return; }
        const {scrap, up} = spots[floor(random() * min(3, spots.length))], side = scrap.x > W / 2 ? -1 : 1;
        Object.assign(peek, {hat: scrap, at: t, up: min(up, 60 * unit), from: scrap.x + side * 75 * unit, sneeze: life.peeks % 2 === 1, drop: 0, hatY: scrap.y, puffed: false});
        life.peeks += 1;
    }
    const PEEK = [[1500, 0], [1950, 0.76], [2850, 0.76], [3150, 1], [5300, 1], [5480, 0]];  // How far the head is out
    const BLINKS = [2380, 2780, 3700, 4900];

    function somebody(s, life, t) {
        const {W, H} = s, {peek, unit, head, pile, bits} = life, {hat} = peek, e = t - peek.at;
        if (e > 6400) {
            life.last = hat;
            keep(s, hat);
            life.peek = {at: t + 9000 + 10000 * life.random()};
            return null;
        }
        const next = PEEK.findIndex(([at]) => at > e), [[from, low0], [to, high0]] = next < 1 ? [[0, 0], [1, 0]] : [PEEK[next - 1], PEEK[next]];
        const k = span(e, from, to), sneezing = peek.sneeze && e > 3950 && e < 4750, achoo = peek.sneeze ? wave(e, 4330, 4560) : 0;
        let out = next < 1 ? 0 : lerp(low0, high0, high0 < low0 ? k * k : k * k * (3 - 2 * k));
        if (sneezing) out += 0.1 * span(e, 3950, 4300) * (e < 4330) - 0.22 * achoo;
        const crown = H + 5 - out * (peek.up + 5), x = hat.x;
        // The paper on its head: it is lifted, thrown up, and sails after it.
        if (peek.sneeze && !peek.puffed && e > 4330) {
            peek.puffed = true;
            peek.drop = -3.4 * unit;
            bits.filter(bit => bit.mode !== 'fall').slice(0, 7).forEach((bit, n) => Object.assign(bit, {mode: 'fall', x: x + (n - 3) * 3, y: crown + (18 + n * 5 % 7) * unit, vx: (n - 3) * 0.75, vy: -2.4 - n * 3 % 5 * 0.5, fall: 1.4, phase: n, share: 0.5, behind: true, since: t}));
        }
        const seat = min(hat.y, crown + 3 * unit - max(0, hat.body.h * 0.23 - 8 * unit));  // A large one sits higher, or it would cover the eyes.
        peek.drop = peek.hatY < seat || peek.drop < 0 ? peek.drop + 0.55 : 0;
        peek.hatY = min(seat, peek.hatY + peek.drop);
        if (peek.hatY >= seat) peek.drop = max(0, peek.drop * 0.3);
        const worn = span(hat.y - peek.hatY, 0, 14 * unit), pose = lying(hat), stir = e < 1650 ? lerp(peek.from, x, span(e, 0, 1500)) : e < 2000 || (e > 5300 && e < 5900) ? x : 0;
        const left = round(x - head.w / 2), top = round(crown);
        const {plane: {way, x: come, y: height}} = life, falling = way ? {x: way > 0 ? come : W - come, y: height} : pile.find(scrap => scrap.mode === 'fall' && scrap.x !== x);
        let look = e < 2300 ? [-1, 0] : e < 2800 ? [1, 0] : e < 3300 ? [0, 0.1] : e < 4500 ? [0, -1] : [0, 0];
        if (falling && (way || !peek.sneeze) && e > 3300 && e < (way ? 5200 : 4700)) {  // It follows a scrap that sails down, or the plane.
            const [far, down] = [falling.x - x, way ? height - H + 14 * unit : -H * 0.4], long = hypot(far, down) || 1;
            look = [clamp(far / long * 1.3, -1, 1), down / long];
        }
        const blink = max(...BLINKS.map(at => (e >= at && e < at + 170 ? 1 : 0)), sneezing && e < 4330 ? 0.25 + 0.4 * span(e, 3950, 4300) : 0, e < 2050 ? 0.45 : 0);
        return {
            head, left, top, stir,
            hat: {...pose, y: peek.hatY, tilt: lerp(pose.tilt, hat.over + 1.12, worn * 0.8), roll: pose.roll + 0.1 * worn * sin(e / 330)},
            look(dst) {
                if (out < 0.2) return;
                const seen = (ex, ey) => ex >= 0 && ey >= max(0, top) && ex < W && ey < H;
                for (const side of [-1, 1]) smallEye(dst, W, seen, [round(x) + (side < 0 ? -1 : 0) + side * round(4 * unit), round(crown + 12.5 * unit), round(9 * unit), round(13 * unit)], side, {look, lid: blink, shut: peek.sneeze && e > 4330 && e < 4640});
            },
        };
    }

    GiftShow.add('unwrap', {
        title: 'The whole window is the present',
        cell: 3,
        async load(stage) { const s = prepare(stage); s.ball = await loadBall(stage); },
        wait,
        open,
        still(stage) { drawBehind(stage, finish(prepare(stage)), 1e6); },
        rest(stage, t, n) { alive(stage, finish(prepare(stage)), t, n); },
    });
})();
