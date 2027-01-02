// The storybook: an old book opens on a table, and a landscape of cut paper stands up on its pages. The
// player's Pokémon jumps in and turns to paper. A page turns like a wave and carries it to a tree in
// the moonlight, where the other one looks over a hill. They meet. Then the new one jumps out of the book
// on to the table, and the next page carries the own one over its head, to a town by the sea, where it stays.
(() => {
    'use strict';

    // The room: a library in green and burgundy, at night by a candle on the right, by day by a window on the left
    const NIGHT = {
        paper: '#f8ecd2', lit: 1, shade: '#140f14', wall: ['#2c6b50', '#265e47'], flower: '#3a7d5f', panel: '#7a2f3a', table: ['#8c4e38', '#7e442f', '#552a1e', '#b67850'],
        frame: ['#c8963e', '#7a5424', '#ffe09a'], wood: ['#7d4632', '#4a261f', '#a8664a'], drape: ['#8f2f3e', '#5d1d2c', '#b84a52'], veil: '#02100e', glow: '#ffc650',
    };
    const DAY = {
        paper: '#fffdf6', lit: -1, shade: '#4a3420', wall: ['#cfe0c0', '#c5d8b6'], flower: '#b4cba4', panel: '#a8505a', table: ['#d9a268', '#cd9358', '#b27a44', '#f0c48c'],
        frame: ['#fdf6e6', '#c9b48e', '#ffffff'], wood: ['#fdf6e6', '#c9b48e', '#ffffff'], drape: ['#c2525e', '#97384a', '#e07f80'], veil: '#7a3c2a', glow: '#fff3bd',
        glass: [[0, '#6cb8f0'], [0.6, '#a8dbfa'], [1, '#e2f5ff']],
    };
    // The three places in the book: mountains in the morning, a tree in the moonlight (by day, before the sun), and
    // a town by the sea in the evening
    const MORNING = {
        ground: ['#a9d86c', '#7fc05a'], path: '#ecd9a0', sun: ['#ffd95a', '#ffb93c'], peak: ['#a9c8e8', '#7898cb', '#ffffff', '#cfe2f0'],
        hill: ['#9fd36c', '#68ab58'], fir: ['#4f9f72', '#2f7360'], crown: ['#8fcf5a', '#5fa24c', '#3f7f45'], cloud: ['#ffffff', '#cfe0f2'], glass: '#8fc4e8', grass: ['#7cc455', '#4b9447'],
    };
    const MOONLIT = {ground: ['#7482d6', '#46549f'], disc: ['#fff4cf', '#f0dcac', '#ffe6a8'], hill: ['#5f70c0', '#3d488c'], low: ['#414e9b', '#2a3270'], fir: ['#3f7f92', '#274f74'], grass: ['#5d74c4', '#35427f'], glass: '#ffe27a'};
    const SUNLIT = {ground: ['#b4e6c4', '#7cc6ac'], disc: ['#ffb894', '#f99c7c', '#ffd3a4'], hill: ['#8fc6e6', '#6a9fd0'], low: ['#74bfa8', '#4f9a90'], fir: ['#4f9f86', '#2f7372'], grass: ['#7fcfa0', '#4a9f80'], glass: '#fff3b0'};
    const EVENING = {
        sand: ['#fbe6b4', '#f0c988'], sun: ['#ffd06a', '#ff9f50', '#ffeab0'], cape: ['#8fc4b4', '#5f9f98'], cloud: ['#ffe9c4', '#f7b48c'], grass: ['#d8c05a', '#a58a3c'],
        sea: [['#7fd0c4', '#4fa9ac'], ['#58b8b8', '#358c9c'], ['#3fa0aa', '#26718a']], foam: '#fff8e4',
    };

    // When each part begins, in milliseconds
    const LENGTH = 6500, TURN = 1040;
    const AT = {
        tap: 100, cover: 230, rise: 590, bow: 830, jump: 1070, land: 1460, ride: 1790, peek: 2630, over: 2970, meet: 3330, greet: 3460, answer: 3640,
        part: 4050, out: 4210, down: 4640, last: 4760, wave: 5930, nod: 6080,
    };
    const TURNS = [AT.ride, AT.last], COVER = 540;

    const box = (pen, x, y, width, height, color) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), Math.max(1, Math.round(width)), Math.max(1, Math.round(height))); };
    const disc = (pen, x, y, r, color) => {
        for (let dy = -Math.floor(r); dy <= r; dy += 1) { const half = Math.round(Math.sqrt(r * r - dy * dy)); box(pen, Math.round(x) - half, Math.round(y) + dy, half * 2 + 1, 1, color); }
    };

    // ---------------- The room ----------------
    // Painted in plain colors first, then lit cell by cell. At night there are three, for a candle that flickers.
    function paintRooms(stage) {
        const {W, H, light, canvas, context, random, dither, mix, clamp, state: {colors, book}} = stage, {edge, near, flame, candle, margin} = book;
        const base = canvas(W, H), pen = context(base), {frame, wood, drape} = colors;
        box(pen, 0, 0, W, edge, colors.wall[0]);
        for (let x = 0; x < W; x += 24) box(pen, x, 0, 12, edge, colors.wall[1]);
        for (let y = 7, n = 0; y < edge; y += 13, n += 1) for (let x = 6 + (n % 2) * 12; x < W; x += 24) {  // Lilies on the wallpaper
            for (const [dx, dy, w, h] of [[0, -3, 1, 6], [-2, -1, 1, 2], [2, -1, 1, 2], [-1, 1, 3, 1], [-1, -2, 3, 1]]) box(pen, x + dx, y + dy, w, h, colors.flower);
        }
        box(pen, 0, edge - 10, W, 10, colors.panel);
        box(pen, 0, edge - 12, W, 1, frame[2]);
        box(pen, 0, edge - 11, W, 1, frame[0]);
        box(pen, 0, edge - 1, W, 1, mix(colors.panel, 'black', 0.4));
        for (let x = 4; x < W; x += 28) { box(pen, x, edge - 8, 22, 6, mix(colors.panel, 'black', 0.18)); box(pen, x, edge - 8, 22, 1, mix(colors.panel, 'black', 0.4)); box(pen, x, edge - 3, 22, 1, mix(colors.panel, 'white', 0.2)); }

        // By day a window, at night a pressed fern in a frame of brass
        const folds = Math.round(clamp(W * 0.075, 11, 42)), wide = Math.round(Math.min(W * 0.19, H * (light ? 0.34 : 0.25))), high = Math.round(edge * (light ? 0.64 : 0.5)), [left, top] = [folds + Math.round(Math.max(5, W * 0.022)), Math.round(edge * (light ? 0.1 : 0.17))];
        if (!light) box(pen, left - 2, top + 1, wide + 8, high + 7, mix(colors.wall[1], 'black', 0.4));
        box(pen, left - 4, top - 4, wide + 8, high + 8, frame[1]);
        box(pen, left - 4, top - 4, wide + 7, high + 7, frame[0]);
        box(pen, left - 4, top - 4, wide + 8, 1, frame[2]);
        box(pen, left - 1, top - 1, wide + 2, high + 2, frame[1]);
        if (light) {
            pen.drawImage(stage.sky(colors.glass, high, wide), left, top);
            pen.save();
            pen.beginPath(); pen.rect(left, top, wide, high); pen.clip();
            for (const [x, y, r] of [[0.3, 0.45, 0.1], [0.42, 0.4, 0.14], [0.55, 0.46, 0.1], [0.75, 0.75, 0.07], [0.84, 0.73, 0.1]]) disc(pen, left + x * wide, top + y * high, r * wide, '#ffffff');
            pen.restore();
            for (const [x, y, w, h] of [[Math.round(wide / 2) - 1, 0, 3, high], [0, Math.round(high * 0.45), wide, 3]]) {
                box(pen, left + x, top + y, w, h, frame[0]);
                box(pen, left + x + (w === 3 ? 2 : 0), top + y + (w === 3 ? 0 : 2), w === 3 ? 1 : w, w === 3 ? h : 1, frame[1]);
            }
            box(pen, left - 7, top + high + 3, wide + 14, 3, frame[2]);
            box(pen, left - 7, top + high + 6, wide + 14, 1, frame[1]);
        } else {
            box(pen, left, top, wide, high, '#efe0bc');
            box(pen, left, top, wide, 1, '#b89c6c');
            box(pen, left, top, 1, high, '#cdb488');
            for (let i = 0; i < high * 0.8; i += 1) {  // From its stem to its tip, with leaves on both sides
                const part = i / (high * 0.8), x = left + wide * (0.42 + 0.16 * part ** 2), y = top + high * 0.9 - i, long = Math.round(wide * 0.36 * Math.sin(Math.PI * Math.min(1, part * 0.86 + 0.14)) ** 0.7);
                box(pen, x, y, 1, 1, '#4a5a30');
                if (part > 0.12 && i % 3 === 0) for (const way of [-1, 1]) for (let j = 1; j <= long; j += 1) box(pen, x + way * j, y - j * 0.45, 1, j < long * 0.7 ? 2 : 1, way > 0 ? '#4f7f48' : '#6f9c58');
            }
        }
        // A curtain beside it, tied back with a cord
        const tie = Math.round(edge * 0.62);
        for (let y = 0; y < edge; y += 1) {
            const pull = y < tie ? (y / tie) ** 3 : Math.max(0, 1 - (y - tie) / (edge * 0.3)) ** 0.5, size = folds * (1 - 0.42 * pull);
            for (let x = 0; x < size; x += 1) { const wave = Math.sin((x / size) * folds * 0.72 + 0.6); box(pen, x, y, 1, 1, drape[wave > 0.55 ? 2 : wave < -0.35 ? 1 : 0]); }
            box(pen, size, y, 1, 1, mix(drape[1], 'black', 0.4));
        }
        for (const [dy, color] of [[-1, frame[2]], [0, frame[0]], [1, frame[0]], [2, frame[1]]]) box(pen, 0, tie + dy, folds * 0.58 + 2, 1, color);
        for (let i = 0; i < 9; i += 1) box(pen, folds * 0.58 - 1 - (i > 2 ? 1 : 0), tie + 3 + i, i > 2 ? 5 : 3, 1, i === 2 ? frame[1] : frame[i % 2 ? 0 : 2]);

        // Shelves of books
        const from = Math.round(Math.max(left + wide + 20, W - Math.min(W * 0.27, H * 0.45))), spines = ['#a8433c', '#2f6a5a', '#c99a3f', '#4f7f56', '#7a3048', '#d8c79a', '#8c3f35', '#35557a'];
        for (const y of [edge * 0.36, edge * 0.74].map(Math.round)) {
            for (let x = from + 3; x < W;) {
                const [w, h, color] = [4 + Math.floor(random() * 5), Math.round(edge * (0.18 + random() * 0.09)), spines[Math.floor(random() * spines.length)]];
                if (random() < 0.12) { x += 7; continue; }
                box(pen, x, y - h, w, h, color);
                box(pen, x, y - h, 1, h, mix(color, 'white', 0.25));
                box(pen, x + w - 1, y - h, 1, h, mix(color, 'black', 0.45));
                for (const at of [3, 5, h - 5]) box(pen, x + 1, y - h + at, w - 2, 1, mix(color, '#ffd98a', 0.45));
                x += w;
            }
            for (const [down, size, color] of [[0, 1, wood[2]], [1, 2, wood[0]], [3, 1, wood[1]]]) box(pen, from, y + down, W, size, color);
            for (let i = 0; i < 6; i += 1) box(pen, from + 5, y + 4 + i, 6 - i, 1, i < 5 ? wood[0] : wood[1]);
        }
        // The table: boards that get wider toward the player
        for (let y = edge, depth = 4, n = 0; y < H; y += depth, depth = Math.round(depth * 1.35 + 1), n += 1) {
            box(pen, 0, y, W, depth, colors.table[n % 2]);
            for (let i = 0; i < W / 9; i += 1) box(pen, random() * W, y + 1 + random() * (depth - 1), 4 + random() * 22, 1, colors.table[(n + 1) % 2]);
            box(pen, 0, y, W, 1, colors.table[2]);
            box(pen, 0, y + 1, W, 1, n ? colors.table[0] : colors.table[3]);
            for (let x = random() * W; x < W; x += W * 0.6) box(pen, x, y, 1, depth, colors.table[2]);
        }
        box(pen, 0, edge, W, 2, colors.table[3]);
        // Ink and a feather to write with, if there is room for them
        if (margin >= 34) {
            const [x, y] = [Math.round(margin * 0.36), near + 1];
            for (let i = 0; i < 4; i += 1) box(pen, x - 9 + i, y - 1 + i, 21 - i * 3, 1, mix(colors.table[2], 'black', 0.45));
            for (let i = 0; i < 40; i += 1) {  // The feather, from its tip in the ink to its end
                const [px, py, half] = [x + i * 0.3 + (i / 40) ** 2 * 9, y - 9 - i, i < 9 ? 0 : Math.min(5, (i - 8) * 0.6, (40 - i) * 0.7)];
                box(pen, px - half, py + 1, half, 1, i % 4 ? '#e9dcc0' : '#cbb894');
                box(pen, px, py, half, 1, i % 5 ? '#ffffff' : '#ddcfb0');
                box(pen, px, py, 1, 1, '#a88f66');
            }
            for (let i = 0; i < 9; i += 1) box(pen, x - 5 - Math.min(2, i / 2), y - 8 + i, 11 + Math.min(2, i / 2) * 2, 1, i ? '#2a5a4e' : '#6fae94');
            box(pen, x - 3, y - 11, 7, 3, '#c8963e');
            box(pen, x - 4, y - 6, 2, 4, '#8fd0b8');
        }

        const plain = pen.getImageData(0, 0, W, H);
        const lit = (reach) => {
            const target = canvas(W, H), image = pen.createImageData(W, H), {data} = image;
            data.set(plain.data);
            for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 4) {
                if (light && x >= left && x < left + wide && y >= top && y < top + high && data[i + 2] > data[i]) continue;  // The sky has a light of its own.
                let tone;
                if (light) {  // The sun falls through the window on to the table, with the shadow of its bars.
                    const [across, down] = [x - left - (y - edge) * 0.95 - wide * 0.5, (y - edge) / (H - edge)];
                    const sun = y > edge + 2 && across > 0 && across < wide * 1.5 && down < 0.94 && Math.abs(across - wide * 0.75) > 3 && Math.abs(down - 0.4) > 0.025;
                    tone = sun ? 1.17 : y > edge ? 0.9 : 0.98 - Math.max(0, (x / W - 0.4) * 0.16);
                } else {
                    const far = Math.hypot((x - flame.x) / (W * 0.4 + H * 0.12), (y - flame.y) / (H * 0.6)) / reach;
                    tone = 0.38 + 0.86 / (1 + far * far * 1.6);
                }
                const step = Math.floor(tone / 0.12 + dither(x, y)) * 0.12, warm = light ? 0 : (step - 0.7) * 0.22;
                data[i] *= step * (1 + warm); data[i + 1] *= step; data[i + 2] *= step * (1 - warm * 1.2);
            }
            context(target).putImageData(image, 0, 0);
            return target;
        };
        stage.state.lamp = canvas(W, H);  // The cup or the candle
        (light ? cup : candlestick)(stage, context(stage.state.lamp), candle);
        return light ? [lit(1)] : [lit(1), lit(1.04), lit(0.97)];
    }

    function candlestick(stage, pen, {x, y, size}) {
        const [w, h, dish] = [Math.round(9 * size), Math.round(31 * size), Math.round(13 * size)];
        for (let i = 0; i < 4; i += 1) box(pen, x - dish - 2 + i * 2, y + 2 + i, dish * 2 - i * 2, 1, '#4a2a1c');
        for (let i = 0; i < 7 * size; i += 1) {  // A dish of brass, with a ring to hold it
            const half = dish - Math.round(Math.abs(i - 2) * 1.3);
            box(pen, x - half, y - 2 + i, half * 2 + 1, 1, i < 1 ? '#ffe29a' : i < 3 ? '#e0a846' : '#9a6428');
        }
        const ring = dish + 4 * size;
        for (let a = 0; a < 24; a += 1) box(pen, x - ring * 0.96 + Math.cos((a / 12) * Math.PI) * 4 * size, y + Math.sin((a / 12) * Math.PI) * 3 * size, 1.6 * size, 1.6 * size, a > 12 ? '#ffd98a' : '#b07a30');
        const left = x - (w >> 1);
        box(pen, left - 2, y - 3, w + 4, 3, '#f3dcae');
        box(pen, left, y - h, w, h, '#fbeccb');
        box(pen, left, y - h, Math.max(2, w * 0.28), h, '#d9b98a');
        box(pen, left + w - 1, y - h, 1, h, '#ffffff');
        for (const [at, long] of [[0, 0.5], [0.42, 0.24], [0.78, 0.62]]) { box(pen, left + at * w - 1, y - h, 2, h * long, '#fffaf0'); box(pen, left + at * w - 1, y - h + h * long, 2, 2, '#ffe6b8'); }
        box(pen, left - 1, y - h, w + 2, 2, '#ffe9bd');
        box(pen, x, y - h - 3, 1, 3, '#4a2f28');
    }

    function cup(stage, pen, {x, y, size}) {
        const S = (n) => Math.round(n * size), paint = stage.mix(stage.mine.color, 'white', 0.25);
        for (let i = 0; i < 4; i += 1) box(pen, x - S(11) + i * 2, y + 2 + i, S(28), 1, '#9a6a3c');
        for (let i = 0; i < S(5); i += 1) box(pen, x - S(16) + i * 2, y - 1 + i, S(32) - i * 4 + 1, 1, i ? (i < 3 ? '#f2ebdc' : '#cbbfa6') : '#ffffff');
        for (let a = 0; a < 30; a += 1) box(pen, x + S(10) + Math.cos((a / 15) * Math.PI) * S(5), y - S(9) + Math.sin((a / 15) * Math.PI) * S(4), S(2), S(2), '#e2d8c4');
        for (let i = 0; i < S(16); i += 1) {
            const half = S(11) - Math.round((i / S(16)) ** 3 * S(5)), from = y - S(15) + i;
            box(pen, x - half, from, half * 2 + 1, 1, i > S(4) && i < S(8) ? paint : '#fffdf6');
            box(pen, x + half * 0.45, from, half * 0.55 + 1, 1, i > S(4) && i < S(8) ? stage.mix(paint, 'black', 0.2) : '#ddd2bc');
        }
        box(pen, x - S(11), y - S(15), S(22) + 1, 1, '#ffffff');
        box(pen, x - S(9), y - S(15) + 1, S(18) + 1, S(2), '#a8622c');
    }

    // What moves about them: the flame, or the steam of the cup
    function alight(stage, now) {
        const {g, light, state: {book: {flame, candle: {size}}}} = stage, n = Math.floor(now / 125);
        if (light) {
            g.globalAlpha = 0.62;
            for (const [at, late, high] of [[-3, 0, 26], [4, 0.5, 18]]) for (let i = 0; i < high * size; i += 1) {  // Two wisps that wind upward and get thin
                const part = i / (high * size), wave = Math.sin(part * 6 - now / 520 + late) * (0.8 + part * 2.6);
                box(g, flame.x + at * size + wave, flame.y - i, part < 0.55 ? 2 : 1, 1, '#ffffff');
            }
            g.globalAlpha = 1;
            return;
        }
        const high = Math.round(13 * size * [1, 1.12, 0.94, 1.06, 0.9, 1.08, 1][n % 7]), lean = [0, 1, 0, -1, 1, 0, -1][n % 7];
        for (const [color, share, wide] of [['#ff9a3c', 1, 3.6], ['#ffd35a', 0.76, 2.6], ['#fff8d8', 0.48, 1.6]]) for (let i = 0; i < high * share; i += 1) {
            const part = i / (high * share), half = Math.round(wide * size * Math.sin(Math.PI * (0.2 + 0.8 * part) ** 0.8));
            box(g, flame.x - half + lean * part * part * 2, flame.y - i, half * 2 + 1, 1, color);
        }
    }

    // ---------------- The book ----------------
    // It is seen from the front and a little from above. Its leaves are `pw` cells wide and `deep` rows from the
    // far to the near edge.
    function makeBook(stage) {
        const {W, H, home, canvas, lerp, light} = stage;
        const cx = home.x, pw = Math.round(Math.min(W * 0.455, H * 0.575, 240)), u = pw / 149, margin = W / 2 - pw;
        const deep = Math.round(Math.min(H * 0.17, pw * 0.36)), near = home.y - Math.max(15, Math.round(H * 0.105)), far = near - deep;
        const edge = far - Math.round(H * 0.05), tall = Math.round(Math.min(H * 0.5, pw * 1.2, far - 7, 200));
        const narrow = (row) => lerp(0.9, 1, row / deep);
        const bulge = (s) => 3.4 * Math.sqrt(u) * (1 - Math.exp(-s / (pw * 0.07))) * (1 - (0.55 * s) / pw);
        const beside = margin >= 32, size = Math.min(1.5, Math.max(0.8, H / 240));  // Of the candle, which stands behind the book if there is no room beside it
        const candle = {x: Math.round(beside ? W - margin * 0.46 : W - 15), y: beside ? near + 2 : edge + 5, size};
        const book = {cx, pw, u, deep, near, far, edge, tall, narrow, margin, candle, flame: {x: candle.x, y: candle.y - Math.round((light ? 18 : 33) * size)}};
        // A picture whose cells are set one by one
        const sheet = () => {
            const target = canvas(W, H), pen = target.getContext('2d'), image = pen.createImageData(W, H), cells = new Uint32Array(image.data.buffer);
            return {cells, clear: () => cells.fill(0), show: () => { pen.putImageData(image, 0, 0); return target; }};
        };
        const leaf = sheet(), heights = new Float32Array(W * H);
        book.pop = sheet();
        // One half of a flat picture of the open book, as columns of colors from the spine to the edge
        book.skin = (picture, right, over = 0) => {
            const all = new Uint32Array(stage.pixels(picture).buffer), [width, rows] = [pw + over, deep + over];
            const colors = new Uint32Array(width * rows);
            for (let s = 0; s < width; s += 1) for (let row = 0; row < rows; row += 1) {
                const x = Math.floor(cx + (right ? 1 : -1) * (s + 0.5) * narrow(row - over / 2));
                colors[s * rows + row] = x >= 0 && x < W ? all[(far + row - over / 2) * W + x] : 0;
            }
            return {colors, width, rows, over};
        };
        // How a leaf is bent: `slope` gives its angle at a share of the way from the spine. 0 lies on the right, and
        // pi on the left. Then x and z tell where each of its columns is, and how high.
        const [xs, zs, slopes] = [0, 0, 0].map(() => new Float32Array(pw + 8));
        Object.assign(book, {xs, zs, slopes});
        book.bend = (slope) => { for (let s = 0, x = 0, z = 0; s < pw + 8; s += 1) { const angle = slope(s / pw); slopes[s] = angle; xs[s] = x + Math.cos(angle) / 2; zs[s] = z; x += Math.cos(angle); z += Math.sin(angle); } };
        // Draw it, column by column. What is higher covers the rest. `pick` gives the picture on a side of a column.
        book.leaf = (pick, {lift = 0, shift = 0} = {}) => {
            leaf.clear();
            heights.fill(-9);
            const {width, rows, over} = pick(0, true);
            for (let s = 0; s < width; s += 1) {
                const [cos, sin] = [Math.cos(slopes[s]), Math.sin(slopes[s])], z = zs[s] + lift;
                // The side that looks at the window or the candle is bright, the other one is in the shade.
                const {colors} = pick(s, cos >= 0), shine = sin < 0.02 ? 1 : (cos >= 0) === light ? 1 - sin * 0.06 : 1 - sin * 0.36, up = z * 0.8 + bulge(s);
                for (let row = 0; row < rows; row += 1) {
                    const color = colors[s * rows + row], v = row - over / 2, px = Math.floor(cx + shift + xs[s] * narrow(v)), py = Math.round(far + v - up), i = py * W + px;
                    if (!color || px < 0 || px >= W || py < 0 || py >= H || heights[i] > z) continue;
                    heights[i] = z;
                    leaf.cells[i] = shine === 1 ? color : 0xff000000 | (((color >> 16) & 255) * shine) << 16 | (((color >> 8) & 255) * shine) << 8 | ((color & 255) * shine);
                    const beside = cos < 0 ? i - 1 : i + 1;
                    if (heights[beside] < -8) { heights[beside] = -8; leaf.cells[beside] = leaf.cells[i]; }  // No holes between two columns
                }
            }
            return leaf.show();
        };
        return book;
    }
    // A page turns like a wave: it is pushed up from its outer edge, rolls over the fold, and lies down on the
    // left. The part at the spine is ahead, so the outer part is flat on top, and somebody can stand there.
    const smooth = (k) => k * k * (3 - 2 * k), LAG = 1;
    const wave = (k) => (share) => Math.PI * smooth(Math.min(1, Math.max(0, k * (1 + LAG) - share * LAG))) + 0.09 * Math.sin(share * 6 - k * 9) * Math.sin(Math.PI * k) * share;

    // ---------------- Cut paper ----------------
    // One piece of a landscape: what `draw` paints, with light on one side, and the white edge of cut paper. It
    // stands at x (in cells from the fold) and row (a share of the depth). `hang`: on a strip that many cells above it.
    // `slides`, as all that hangs does: it comes up through the page, so that a moon stays round. `wide`: it goes over
    // most of both pages, and stands up column by column.
    function cut(stage, width, height, draw, options = {}) {
        const {canvas, state: {colors}} = stage, white = stage.rgb(colors.paper), {lit} = colors;
        const [w, h] = [Math.ceil(width) + 2, Math.ceil(height) + (options.hang ? 2 : 1)], art = canvas(w, h), pen = art.getContext('2d', {willReadFrequently: true});
        pen.translate(1, 1);
        draw(pen, w - 2, Math.ceil(height));
        const image = pen.getImageData(0, 0, w, h), {data} = image, full = new Uint8Array(w * h);
        for (let i = 0; i < full.length; i += 1) full[i] = data[i * 4 + 3] > 100 ? 1 : 0;
        const at = (x, y) => x >= 0 && y >= 0 && x < w && y < h && full[y * w + x];
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const i = (y * w + x) * 4;
            if (at(x, y)) {
                const tone = !at(x + lit, y) || !at(x, y - 1) ? 1.16 : !at(x - lit, y) || !at(x - lit * 2, y) ? 0.8 : (x * 7 + y * 13 + x * y) % 41 ? 1 : 1.05;
                data[i] *= tone; data[i + 1] *= tone; data[i + 2] *= tone; data[i + 3] = 255;
            } else if (at(x + 1, y) || at(x - 1, y) || at(x, y + 1) || at(x, y - 1)) data.set([...white, 255], i);
        }
        pen.putImageData(image, 0, 0);
        return piece(stage, art, options);
    }
    function piece(stage, art, options = {}) {
        const {pw} = stage.state.book, one = {art, w: art.width, h: art.height, x: 0, row: 0, hang: 0, ...options};
        one.cells = new Uint32Array(art.getContext('2d').getImageData(0, 0, one.w, one.h).data.buffer);
        // Where the page has to lie flat before it can stand up: at its middle, or at its left edge
        one.at ??= stage.clamp(one.x - one.w * 0.3 > 0 ? one.x / pw : (one.x - one.w / 2) / pw, -1, 1);
        return one;
    }

    // Stand the pieces up on a page, or on the leaf that turns (`bent`), from lying (0) to standing (1). `side`: only
    // what is left (-1) or right (1) of the fold. The shadow of each one falls on the paper behind it.
    function raise(stage, pieces, side, share, bent, now) {
        const {W, H, state: {book: {cx, pw, far, deep, narrow, u, xs, zs, pop: {cells}}, colors, shade}} = stage, {lit} = colors, paper = stage.state.white;
        const blend = (color, k) => 0xff000000 | ((((color >> 16) & 255) * (1 - k) + shade[2] * k) << 16) | ((((color >> 8) & 255) * (1 - k) + shade[1] * k) << 8) | ((color & 255) * (1 - k) + shade[0] * k);
        for (const one of pieces) {
            const {cells: art, w, h} = one.frames ? one.frames[Math.floor(now / one.pace) % one.frames.length] : one;
            const row = one.row * deep, size = narrow(row), move = (swing) => (swing ? Math.round(Math.sin(now / swing[1] + (swing[2] || 0)) * swing[0]) : 0);
            const left = Math.round(cx + one.x * size + move(one.sway) - w / 2), foot = Math.round(far + row - 2 * u) - move(one.bob), lying = one.lying ?? Math.min(0.26, row / (h + one.hang));
            const slides = one.slides ?? (one.hang && !one.loose), whole = one.wide ? 0 : share(one.at, slides ? 520 : 330), columns = [];
            if (slides && whole <= 0) continue;
            for (let c = 0; c < w; c += 1) {
                const place = (left + c + 0.5 - cx) / size, way = place < 0 ? -1 : 1, s = Math.min(pw - 1, Math.floor(Math.abs(place)));
                if (side && way !== side) continue;
                const here = one.wide || bent ? share(place / pw) : 1, k = one.wide ? here : whole;
                if (bent && here <= 0 && !slides) continue;  // There it is a part of the picture on the leaf.
                const tall = slides ? 1 : lying + (1 - lying) * k, high = Math.max(1, Math.round(h * tall)), ground = foot - (bent ? Math.round(zs[s] * 0.8) : 0);
                const x = left + c + (bent ? Math.round((xs[s] - way * (s + 0.5)) * size) : 0);
                if (x > 2 && x < W - 3) columns.push([c, x, ground - high - Math.round(slides ? one.hang - (1 - k) * (h + one.hang + 2) : one.hang * tall), high, tall, k < 0.6 && !slides ? (0.6 - Math.max(0, k)) * 0.5 : 0, ground]);
            }
            for (const [c, x, top, high, tall, , ground] of columns) for (let y = 0; y < Math.min(high, ground - top); y += 1) {
                const i = (top + y + 1) * W + x - lit * 2;
                if (cells[i] && top + y >= 0 && top + y < H - 1 && art[Math.min(h - 1, Math.floor((y + 0.5) / tall)) * w + c]) cells[i] = blend(cells[i], 0.34);
            }
            for (const [c, x, top, high, tall, dark, ground] of columns) {
                if (slides && one.hang && (c === w >> 1 || c === (w >> 1) - 1)) for (let y = Math.max(0, top + high - 1); y <= ground; y += 1) cells[y * W + x] = paper;
                for (let y = Math.max(0, -top); y < Math.min(high, ground - top); y += 1) {
                    const color = art[Math.min(h - 1, Math.floor((y + 0.5) / tall)) * w + c];
                    if (color) cells[(top + y) * W + x] = dark ? blend(color, dark) : color;
                }
            }
        }
    }

    // ---------------- Paper figures ----------------
    // Both Pokémon, as large as the pages allow, with a white edge that is 0, 1 or 2 pixels wide
    function figure(stage, mon) {
        const {canvas, context, state: {colors, book: {pw, tall}}} = stage;
        let art = mon.art;
        if (mon.isBall) {  // Without sprites, the lid of a paper ball has the color of its type.
            art = canvas(mon.art.width, mon.art.height);
            const pen = context(art), lid = stage.mix(mon.color, 'black', 0.06), shine = stage.mix(mon.color, 'white', 0.55);
            pen.drawImage(mon.art, 0, 0);
            const image = pen.getImageData(0, 0, art.width, art.height), {data} = image;
            for (let i = 0; i < data.length; i += 4) if (data[i] - data[i + 1] > 60) data.set([...stage.rgb(data[i + 1] > 120 ? shine : lid), 255], i);
            pen.putImageData(image, 0, 0);
        }
        const fit = Math.min((pw * 0.64) / mon.w, (tall * 0.5) / mon.h, mon.isBall ? 0.75 : 1), scale = (mon.unit * fit) / 2, size = {w: Math.max(1, Math.round(art.width * scale)), h: Math.max(1, Math.round(art.height * scale))};
        if (scale !== 1) {  // Made smaller once, so that its pixels stay the same while it moves
            const small = canvas(size.w, size.h), pen = small.getContext('2d');
            pen.imageSmoothingEnabled = !mon.isBall;
            pen.imageSmoothingQuality = 'high';
            pen.drawImage(art, 0, 0, size.w, size.h);
            const image = pen.getImageData(0, 0, size.w, size.h), {data} = image;
            for (let i = 3; i < data.length; i += 4) data[i] = data[i] > 110 ? 255 : 0;
            pen.putImageData(image, 0, 0);
            art = small;
        }
        const white = stage.tinted(art, colors.paper), cellsOf = (pixels) => (pixels * 2) / stage.cell;
        const looks = [0, 1, 2].map((rim) => {
            const look = canvas(size.w + 4, size.h + 4), pen = context(look);
            for (let dy = -rim; dy <= rim && rim; dy += 1) for (let dx = -rim; dx <= rim; dx += 1) if (Math.hypot(dx, dy) < rim + 0.5) pen.drawImage(white, 2 + dx, 2 + dy);
            pen.drawImage(art, 2, 2);
            const back = canvas(look.width, look.height), mirror = context(back);
            mirror.translate(look.width, 0);
            mirror.scale(-1, 1);
            mirror.drawImage(look, 0, 0);
            return [look, back].map((picture) => ({picture, shade: stage.tinted(picture, colors.shade)}));
        });
        return {mon, looks, fit, w: cellsOf(size.w), h: cellsOf(size.h)};
    }
    // Draw one with its feet at x, y (in cells). `lean` moves its head by so many pixels, row by row: paper doesn't
    // squash, it sways. `grow` makes it larger, on its way from or to the table.
    function put(stage, {looks}, x, y, {flip = false, rim = 2, lean = 0, grow = 1, far = 1} = {}) {
        const {fine, cell, state: {colors: {lit}}} = stage, {picture, shade} = looks[rim][flip ? 1 : 0], [w, h] = [Math.round(picture.width * grow), Math.round(picture.height * grow)];
        const left = Math.round((x * cell) / 2 - w / 2), top = Math.round((y * cell) / 2) - h + Math.round(2 * grow), steps = Math.min(h, Math.abs(Math.round(lean)) + 1);
        const paint = (image, dx, dy) => {
            for (let i = 0; i < steps; i += 1) {
                const [from, to] = [Math.round((h * i) / steps), Math.round((h * (i + 1)) / steps)], off = Math.sign(lean) * (steps - 1 - i);
                fine.drawImage(image, 0, from / grow, picture.width, (to - from) / grow, left + dx + off, top + dy + from, w, to - from);
            }
        };
        if (far) { fine.globalAlpha = 0.3; paint(shade, -lit * Math.round(3 * far), Math.round(2 * far)); fine.globalAlpha = 1; }
        paint(picture, 0, 0);
    }

    // ---------------- What is drawn on it ----------------
    function mountains(stage, pen, w, h, peaks, [bright, dark, snow, mist], lit) {
        for (let x = 0; x < w; x += 1) for (let y = 0; y < h; y += 1) {
            const down = h - y, ridge = Math.round(Math.sin(y * 0.9) * 1.6 + Math.sin(y * 0.37) * 2.2);
            let [best, side, high] = [0, 0, 0];
            for (const [at, share, slope] of peaks) {
                const top = h * share - Math.abs(x - at * w) * slope + (((x * 5) % 7) > 4 ? 1 : 0), here = top + (top > down ? ridge * 0.8 * (x > at * w ? 1 : -1) : 0);
                if (top > 0 && here > best) [best, side, high] = [here, x - at * w, h * share];
                if (top > best) best = top;
            }
            if (best < down) continue;
            const sunny = (side + ridge) * lit > 0, fall = high * 0.72 + ((x * 3) % 7) * 0.9 + Math.abs(side) * 0.35;
            let color = sunny ? bright : dark;
            if (down > fall) color = sunny ? snow : stage.state.snowy;
            else if (down / h < 0.42 && stage.dither(x, y) > down / h / 0.42) color = mist;
            pen.fillStyle = color;
            pen.fillRect(x, y, 1, 1);
        }
    }
    function hills(stage, pen, w, h, shape, [bright, dark]) {
        for (let x = 0; x < w; x += 1) {
            const round = Math.min(1, Math.sin(Math.PI * Math.min(0.5, Math.min(x, w - x) / (w * 0.16) / 2 + 0.12))), top = Math.round(h * (1 - shape(x / w) * round));
            for (let y = Math.max(0, top); y < h; y += 1) { pen.fillStyle = stage.dither(x, y) < (y - top) / (h * 0.8) ? dark : bright; pen.fillRect(x, y, 1, 1); }
        }
    }
    function fir(pen, x, foot, high, [bright, dark], lit) {
        box(pen, x - high * 0.04, foot - high * 0.16, high * 0.09 + 1, high * 0.16, '#6b4530');
        for (let tier = 0; tier < 3; tier += 1) {
            const [low, size, wide] = [foot - high * (0.13 + tier * 0.25), high * 0.38, high * (0.24 - tier * 0.05)];
            for (let i = 0; i < size; i += 1) {
                const half = Math.round(wide * (1 - i / size)), y = Math.round(low - i);
                box(pen, x - half, y, half * 2 + 1, 1, dark);
                if (i > 1) box(pen, lit > 0 ? x : x - half, y, half + 1, 1, bright);
            }
        }
    }
    function crownTree(pen, x, foot, r, [bright, middle, dark], lit) {
        box(pen, x - r * 0.16, foot - r * 1.1, r * 0.34, r * 1.1, '#7d5236');
        for (const [dx, dy, size] of [[-0.55, 1.3, 0.6], [0.55, 1.3, 0.6], [0, 1.75, 0.82]]) disc(pen, x + dx * r, foot - dy * r, size * r, dark);
        for (const [dx, dy, size] of [[-0.5, 1.4, 0.52], [0.5, 1.4, 0.52], [0, 1.85, 0.72]]) disc(pen, x + dx * r, foot - dy * r, size * r, middle);
        for (const [dx, dy, size] of [[0.24, 2.1, 0.36], [0.62, 1.55, 0.14], [0.4, 1.2, 0.14], [-0.3, 1.6, 0.14]]) disc(pen, x + dx * r * lit, foot - dy * r, r * size, bright);
    }
    function cottage(pen, w, h, glass, roof, lit) {
        const [wall, top] = [Math.round(h * 0.42), Math.round(h * 0.2)], from = Math.round(w * 0.1), wide = w - from * 2, wood = '#9a6a45';
        box(pen, w * 0.68, h * 0.04, w * 0.11, h * 0.4, '#a8705a');
        box(pen, w * 0.66, h * 0.04, w * 0.15, h * 0.05, '#d49a7c');
        box(pen, from, h - wall, wide, wall, '#f6e6c0');
        box(pen, lit > 0 ? from : w - from - wide * 0.14, h - wall, wide * 0.14, wall, '#dcc294');
        for (const share of [0, 0.36, 0.97]) box(pen, from + share * wide, h - wall, w * 0.035, wall, wood);
        const [door, pane] = [Math.round(w * 0.17), Math.round(w * 0.17)], [dx, dy] = [Math.round(w * 0.48), Math.round(h - wall * 0.72)];
        box(pen, dx - 1, dy - 1, door + 2, h - dy + 1, '#6d452e');
        box(pen, dx, dy, door, h - dy, roof[1]);
        box(pen, dx + door - 2, h - wall * 0.36, 1, 1, '#ffe27a');
        for (const share of [0.2, 0.73]) {
            const [x, y] = [Math.round(w * share), Math.round(h - wall * 0.78)];
            box(pen, x - 1, y - 1, pane + 2, pane + 2, wood);
            box(pen, x, y, pane, pane, glass);
            if (pane > 3) { box(pen, x + (pane >> 1), y, 1, pane, wood); box(pen, x, y + (pane >> 1), pane, 1, wood); }
        }
        for (let y = top; y <= h - wall; y += 1) {  // The roof, in rows of tiles
            const half = Math.round((w / 2) * (0.62 + (0.38 * (y - top)) / (h - wall - top))), row = Math.floor((y - top) / 3);
            box(pen, w / 2 - half, y, half * 2, 1, (y - top) % 3 === 2 ? roof[1] : roof[0]);
            for (let x = Math.round(w / 2 - half) + (row % 2) * 2; x < w / 2 + half; x += 4) if ((y - top) % 3) box(pen, x, y, 1, 1, roof[1]);
        }
        box(pen, 0, h - wall, w, 1, roof[2]);
    }
    function mill(pen, w, h, lit) {
        for (let y = Math.round(h * 0.2); y < h; y += 1) {
            const half = Math.round(w * (0.24 + 0.2 * (y / h)));
            box(pen, w / 2 - half, y, half * 2, 1, y % 5 ? '#f3e4c4' : '#e0c99c');
            box(pen, lit > 0 ? w / 2 - half : w / 2 + half * 0.4, y, half * 0.6, 1, '#cfb487');
        }
        for (let i = 0; i < h * 0.16; i += 1) box(pen, w / 2 - w * 0.32 + i * 0.7, h * 0.22 - i, w * 0.64 - i * 1.4, 1, i < 2 ? '#8d3b34' : '#c8574a');
        box(pen, w / 2 - w * 0.12, h - h * 0.2, w * 0.24, h * 0.2, '#7d5236');
        box(pen, w / 2 - w * 0.08, h * 0.5, w * 0.16, h * 0.09, '#5a4a6a');
    }
    function sails(pen, w, degrees) {
        const r = w / 2;
        for (let y = -r; y < r; y += 1) for (let x = -r; x < r; x += 1) {
            const far = Math.hypot(x, y), turn = Math.atan2(y, x) * (180 / Math.PI) - degrees, near = (((turn % 90) + 90) % 90) * (Math.PI / 180);
            const [along, across] = [far * Math.cos(near), far * Math.sin(near)];
            if (far > r - 0.5) continue;
            if (across < 1 || far < 1.8) box(pen, x + r, y + r, 1, 1, '#7d4a34');
            else if (along > r * 0.25 && across < r * 0.32) box(pen, x + r, y + r, 1, 1, Math.floor(along) % 4 === 0 ? '#d8b98c' : '#fff3dc');
        }
    }
    function cloud(pen, w, h, [bright, dark]) {
        for (const [x, y, r] of [[0.2, 0.7, 0.3], [0.45, 0.44, 0.42], [0.72, 0.6, 0.38]]) disc(pen, x * w, y * h, Math.min(r * h, x * w - 1, (1 - x) * w - 1), bright);
        box(pen, w * 0.14, h * 0.72, w * 0.76, h * 0.28, bright);
        for (let x = Math.round(w * 0.14); x < w * 0.9; x += 1) box(pen, x, h * 0.88 - (x % 5 > 2 ? 1 : 0), 1, h * 0.12, dark);
    }
    function tufts(pen, w, h, [bright, dark], flowers) {
        for (let x = 0; x < w; x += 1) {
            const side = Math.abs(x / w - 0.5) * 2, up = Math.round(h * (0.22 + 0.4 * side ** 2) + ((x * 7) % 5) * h * 0.05 + (((x * 5) % 11) < 3 ? h * 0.12 : 0));
            box(pen, x, h - up, 1, up, dark);
            box(pen, x, h - up, 1, up * (x % 3 ? 0.45 : 0.7), bright);
        }
        flowers.forEach((color, i) => {
            const x = Math.round(w * (0.04 + ((i * 0.618) % 1) * 0.92)), side = Math.abs(x / w - 0.5) * 2, y = Math.round(h * (0.52 - 0.4 * side ** 2));
            for (const [dx, dy, wide, high] of [[-1, 0, 3, 1], [0, -1, 1, 3]]) box(pen, x + dx, y + dy, wide, high, color);
            box(pen, x, y, 1, 1, '#fff3b0');
        });
    }

    // A row of houses with a light in each window
    function town(stage, pen, w, h, lit) {
        for (const [at, wide, high, wall, roof, steep] of [[0.02, 0.24, 0.62, '#f3d9a4', '#4f8f8a', 1.1], [0.72, 0.26, 0.7, '#f7e6c4', '#3f7f86', 1], [0.24, 0.27, 0.92, '#fbeed2', '#b8453f', 1.2], [0.5, 0.24, 0.72, '#eec38e', '#8f3040', 1.1]]) {
            const [x, size, tall] = [Math.round(at * w), Math.round(wide * w), Math.round(high * h)], half = size / 2, gable = Math.round(half * steep), body = tall - gable, dark = stage.mix(roof, 'black', 0.3);
            box(pen, x, h - body, size, body, wall);
            box(pen, lit > 0 ? x : x + size * 0.8, h - body, size * 0.2, body, stage.mix(wall, '#a8603c', 0.32));
            for (let i = 0; i < gable; i += 1) {
                const reach = Math.round((half + 1) * ((i + 1) / gable));
                box(pen, x + half - reach, h - tall + i, reach * 2, 1, i % 3 === 2 ? dark : roof);
                if (i % 3 !== 2) box(pen, lit > 0 ? x + half : x + half - reach, h - tall + i, reach, 1, stage.mix(roof, 'white', 0.14));
            }
            box(pen, x - 1, h - body, size + 2, 1, dark);
            const pane = Math.max(2, Math.round(size * 0.2)), gap = Math.max(2, Math.round(size * 0.16));
            for (let y = h - body + gap; y < h - pane * 1.4; y += pane + gap) for (const side of [0.18, 0.62]) {
                const door = y + pane * 2 + gap > h - 2 && side > 0.5;
                box(pen, x + side * size - 1, y - 1, pane + 2, door ? h - y + 1 : pane + 2, '#7d4a34');
                box(pen, x + side * size, y, pane, door ? h - y : pane, door ? roof : '#ffe27a');
                if (!door && pane > 3) box(pen, x + side * size + (pane >> 1), y, 1, pane, '#c98a3e');
            }
        }
    }
    function surf(stage, pen, w, h, [bright, dark], foam, long, late) {
        for (let x = 0; x < w; x += 1) {
            const crest = Math.abs(Math.sin(((x + late) * Math.PI) / long)), end = 1 - Math.min(1, Math.min(x, w - 1 - x) / long), top = Math.round(h * Math.max(0.4 - 0.4 * crest ** 1.5, end ** 2 * 0.85));
            for (let y = top; y < h; y += 1) { pen.fillStyle = y < top + 2 ? foam : stage.dither(x, y) < (y - top) / (h * 0.9) ? dark : bright; pen.fillRect(x, y, 1, 1); }
            if (Math.floor(x + late + long * 0.25) % long < long * 0.3) box(pen, x, h * 0.66, 1, 1, foam);
        }
    }
    function sailboat(stage, pen, w, h, color) {
        for (let i = 0; i < h * 0.26; i += 1) box(pen, w * 0.06 + i * 0.8, h * 0.74 + i, w * 0.88 - i * 1.6, 1, i < 1 ? '#ffe9c0' : i % 3 === 2 ? '#7a3030' : '#a8453f');
        box(pen, w * 0.48, 0, Math.max(1, w * 0.05), h * 0.75, '#7d4a34');
        for (let i = 0; i < h * 0.6; i += 1) {
            box(pen, w * 0.55, h * 0.08 + i, (w * 0.4 * i) / (h * 0.6) + 1, 1, stage.mix(color, 'white', Math.floor(i / (h * 0.15)) % 2 ? 0.75 : 0.1));
            if (i > h * 0.14) box(pen, w * 0.45 - (w * 0.32 * i) / (h * 0.6), h * 0.08 + i, (w * 0.32 * i) / (h * 0.6) + 1, 1, i % 5 ? '#d96a50' : '#b8453f');
        }
    }

    TradeShow.add('storybook', {
        title: 'Storybook',
        cell: 3,
        length: 6500,  // LENGTH
        rate: 60,  // The pages and what they carry move over the whole window. Everything depends on t alone.

        load(stage) {
            const {W, H, home, state, light, canvas, context, random, mix, mine, theirs, clamp} = stage, colors = state.colors = light ? DAY : NIGHT, {lit} = colors;
            state.shade = stage.rgb(colors.shade);
            const [red, green, blue] = stage.rgb(colors.paper);
            state.white = (0xff000000 | (blue << 16) | (green << 8) | red) >>> 0;
            const book = state.book = makeBook(stage), {cx, pw, u, deep, near, far, tall, narrow} = book, S = (n) => Math.max(1, Math.round(n * u));
            state.rooms = paintRooms(stage);
            const [own, other] = [state.mine, state.theirs] = [mine, theirs].map((mon) => figure(stage, mon));
            const span = Math.round(pw * 1.8);

            // ---- The mountains ----
            state.snowy = mix(MORNING.peak[2], MORNING.peak[1], 0.42);
            const petals = [mine.color, '#ffffff', '#ffd95a', theirs.color, '#ffffff', mine.color, '#ffd95a', '#ffffff', theirs.color, '#ff9db0', '#ffffff', mine.color];
            const sunny = (r, [middle, ray, bright]) => (pen, w, h) => {
                for (let i = 0; i < 16; i += 1) { const a = (i / 16) * Math.PI * 2; for (let reach = r; reach < w * 0.5; reach += 1) disc(pen, w / 2 + Math.cos(a) * reach, w / 2 + Math.sin(a) * reach, (w * 0.5 - reach) * 0.36, ray); }
                disc(pen, w / 2, w / 2, r, middle);
                disc(pen, w / 2 + lit, w / 2 - 1, r * 0.66, bright);
                pen.clearRect(0, h, w, w);
            };
            const mountain = [
                cut(stage, S(46), S(46), sunny(S(17), [...MORNING.sun, '#ffe58f']), {x: -pw * 0.22, row: 0.08, hang: tall * 0.88 - S(46)}),
                cut(stage, span, tall * 0.72, (pen, w, h) => mountains(stage, pen, w, h, [[0.09, 0.42, 1.2], [0.25, 0.86, 1.25], [0.45, 0.66, 1.05], [0.62, 1, 1.2], [0.79, 0.68, 1.1], [0.92, 0.4, 1.2]], MORNING.peak, lit), {row: 0.16, wide: true}),
                cut(stage, S(58), S(27), (pen, w, h) => cloud(pen, w, h, MORNING.cloud), {x: pw * 0.56, row: 0.18, hang: tall * 0.68, sway: [1.6, 1100, 1]}),
                cut(stage, S(42), S(19), (pen, w, h) => cloud(pen, w, h, MORNING.cloud), {x: -pw * 0.72, row: 0.2, hang: tall * 0.62, sway: [1.6, 1300, 3]}),
                cut(stage, span * 0.99, tall * 0.34, (pen, w, h) => hills(stage, pen, w, h, (x) => 0.55 + 0.2 * Math.sin(x * 9 + 1) + 0.1 * Math.sin(x * 21), MORNING.hill), {row: 0.36, wide: true}),
                cut(stage, S(74), S(48), (pen, w, h) => [[0.12, 0.7], [0.32, 1], [0.52, 0.8], [0.72, 0.95], [0.9, 0.62]].forEach(([x, k]) => fir(pen, Math.round(x * w), h, h * k, MORNING.fir, lit)), {x: pw * 0.16, row: 0.42}),
                cut(stage, S(48), S(44), (pen, w, h) => { crownTree(pen, w * 0.32, h, h * 0.36, MORNING.crown, lit); crownTree(pen, w * 0.74, h, h * 0.25, MORNING.crown, lit); }, {x: pw * 0.82, row: 0.46}),
                cut(stage, S(70), S(56), (pen, w, h) => cottage(pen, w, h, MORNING.glass, ['#d4604a', '#a33f3a', '#f29a78'], lit), {x: -pw * 0.42, row: 0.6, smoke: 18 * u}),
                cut(stage, S(38), S(40), (pen, w, h) => crownTree(pen, w * 0.5, h, h * 0.36, MORNING.crown, lit), {x: -pw * 0.82, row: 0.7}),
                cut(stage, pw * 1.97, S(18), (pen, w, h) => tufts(pen, w, h, MORNING.grass, petals), {row: 0.97, wide: true, front: true}),
            ];

            // ---- The tree in the moonlight: its crown has the colors of both ----
            const look = light ? SUNLIT : MOONLIT, r = Math.round(Math.min(tall * 0.43, pw * 0.5));
            // Gray and brown types get a little pink, as nobody wants a gray tree.
            const blossom = (color, k) => {
                const parts = stage.rgb(color), dull = Math.max(...parts) - Math.min(...parts) < 80;
                return mix(mix(color, dull ? '#ffa6ba' : '#ffd0d4', dull ? 0.7 : 0.36), k > 0 ? 'white' : '#5a2a60', Math.abs(k));
            };
            const moon = {r, y: far - Math.round(tall * 0.48)}, broad = Math.min(pw, tall * 1.1), crown = canvas(broad * 1.44, tall * 0.98), middle = crown.width / 2;
            const trunk = cut(stage, S(74), tall * 0.66, (pen, w, h) => {  // With its roots and three branches
                for (let y = 0; y < h; y += 1) {
                    const part = y / h, half = w * (0.045 + 0.05 * part + 0.16 * part ** 9), mid = w / 2 + Math.sin(part * 5) * w * 0.025;
                    if (part > 0.22) { box(pen, mid - half, y, half * 2, 1, '#8a5a4a'); box(pen, lit > 0 ? mid - half : mid + half * 0.2, y, half * 0.8, 1, '#63405a'); if (y % 6 < 2) box(pen, mid - half * 0.1 + (y % 4), y, half * 0.5, 1, '#a87560'); }
                    for (const [from, way, long] of [[0.42, -1, 0.42], [0.36, 1, 0.4], [0.3, -0.3, 0.3]]) if (part < from) { const k = (from - part) / from; box(pen, w / 2 + way * long * w * k ** 0.8 - w * 0.03, y, w * 0.065 * (1.2 - k * 0.5), 1, way > 0 ? '#8a5a4a' : '#6f4858'); }
                }
            });
            const branch = context(crown);
            branch.drawImage(trunk.art, Math.round(middle - trunk.w / 2), crown.height - trunk.h);
            [[-0.44, 0.58, 0.2, -0.2], [0.45, 0.6, 0.2, -0.2], [-0.2, 0.76, 0.2, -0.12], [0.22, 0.77, 0.2, -0.12], [-0.3, 0.62, 0.2, 0], [0.31, 0.64, 0.2, 0], [0, 0.72, 0.22, 0.14]].forEach(([x, up, size, tone], i) => {
                const big = Math.round(Math.min(size * tall, size * pw * 1.05));
                const {art} = cut(stage, big * 2, big * 2, (pen, w) => {  // One ball of blossoms
                    const color = x < 0 ? mine.color : x > 0 ? theirs.color : mix(mix(mine.color, theirs.color, 0.5), '#ffe9e2', 0.7), c = w / 2;
                    for (const [shrink, down, k] of [[1, 0, tone - 0.24], [0.84, -0.07, tone], [0.5, -0.24, tone + 0.24]]) for (let a = 0; a < 11; a += 1) disc(pen, c + Math.cos(a * 0.571 + i) * big * 0.7 * shrink + (shrink < 0.6 ? lit * big * 0.16 : 0), c + down * big + Math.sin(a * 0.571 + i) * big * 0.7 * shrink, big * 0.27 * shrink + 1, blossom(color, k));
                    disc(pen, c, c, big * 0.66, blossom(color, tone));
                    for (let a = 0; a < big * 1.6; a += 1) { const [reach, turn] = [Math.sqrt(random()) * big * 0.8, random() * 6.3]; box(pen, c + Math.cos(turn) * reach, c + Math.sin(turn) * reach, 2, 1, blossom(color, tone + (a % 3 ? 0.4 : -0.22))); }
                });
                const [left, top] = [Math.round(middle + x * broad - art.width / 2), Math.round(crown.height - up * tall - art.height / 2)];
                branch.globalCompositeOperation = 'source-atop';
                branch.globalAlpha = 0.34;
                branch.drawImage(stage.tinted(art, colors.shade), left - lit * 2, top + 1);
                branch.globalCompositeOperation = 'source-over';
                branch.globalAlpha = 1;
                branch.drawImage(art, left, top);
            });
            const ridge = (x) => 0.3 + 0.5 * Math.abs(x - 0.5) * 2 + 0.12 * Math.sin(x * 23 + 2);
            const moonlight = [
                cut(stage, r * 2 + 1, r * 2 + 1, (pen) => {
                    disc(pen, r, r, r - 0.5, look.disc[2]);
                    disc(pen, r, r, r * 0.9, look.disc[0]);
                    if (!light) for (const [x, y, size] of [[-0.5, 0.1, 0.16], [0.42, 0.34, 0.2], [-0.2, 0.52, 0.12], [0.6, -0.1, 0.1], [-0.62, -0.3, 0.08], [0.1, 0.1, 0.07]]) { disc(pen, r + x * r, r + y * r, size * r, look.disc[1]); disc(pen, r + x * r + 1, r + y * r + 1, size * r * 0.8, mix(look.disc[1], look.disc[0], 0.5)); }
                    else for (const [x, y, wide] of [[-0.7, 0.2, 0.8], [0.1, 0.36, 0.7], [-0.4, 0.52, 0.9], [-0.1, -0.05, 0.6]]) box(pen, r + x * r, r + y * r, wide * r, Math.max(2, r * 0.05), look.disc[1]);
                }, {row: 0.06, hang: Math.max(1, Math.round(tall * 0.48) - r), at: -0.42}),
                cut(stage, pw * 1.78, tall * 0.36, (pen, w, h) => hills(stage, pen, w, h, (x) => 0.42 + 0.34 * Math.abs(x - 0.5) * 2 + 0.16 * Math.sin(x * 17), look.hill), {row: 0.2, wide: true}),
                cut(stage, pw * 1.8, tall * 0.27, (pen, w, h) => {
                    hills(stage, pen, w, h, ridge, look.low);
                    for (const [x, y] of [[0.1, 0.42], [0.13, 0.52], [0.17, 0.46], [0.8, 0.55], [0.85, 0.45], [0.89, 0.52], [0.25, 0.68]]) { box(pen, w * x - 2, h * y - 1, S(5), S(2), look.low[1]); box(pen, w * x - 1, h * y + S(1), S(3), S(3), look.glass); }
                }, {row: 0.34, wide: true}),
                piece(stage, crown, {row: 0.44, slides: true, at: -0.42}),
                ...[-0.82, 0.82].map((x) => cut(stage, S(46), S(60), (pen, w, h) => [[0.24, 0.72], [0.55, 1], [0.82, 0.6]].forEach(([at, k]) => fir(pen, Math.round((x < 0 ? 1 - at : at) * w), h, h * k, look.fir, lit)), {x: x * pw, row: 0.5})),
                cut(stage, pw * 1.97, S(15), (pen, w, h) => tufts(pen, w, h, look.grass, [mine.color, '#ffffff', theirs.color, '#ffffff', mine.color, theirs.color, '#ffffff', mine.color, theirs.color]), {row: 0.97, wide: true, front: true}),
            ];

            // ---- The town by the sea ----
            const {sea, foam} = EVENING, low = Math.round(Math.min(tall * 0.5, pw * 0.46)), sail = [0, 15, 30, 45, 60, 75].map((degrees) => cut(stage, S(54), S(54), (pen, w) => sails(pen, w, degrees)));
            const mast = Math.round(Math.min(tall * 0.62, S(84))), hub = Math.round(mast * 0.78 - sail[0].h / 2), rowOf = 0.5;
            const surfs = [[0.16, 0.13, 26], [0.27, 0.12, 32], [0.4, 0.11, 38]].map(([row, high, long], i) => cut(stage, pw * 1.84, Math.max(6, tall * high), (pen, w, h) => surf(stage, pen, w, h, sea[i], foam, S(long), i * 9), {row, wide: true, sway: [2.6 * Math.sqrt(u) + 0.6, 900 + i * 260, i * 2.1]}));
            const seaside = [
                cut(stage, low * 2, low + S(8), sunny(low * 0.72, EVENING.sun), {row: 0.05, hang: S(4)}),
                cut(stage, S(56), S(26), (pen, w, h) => cloud(pen, w, h, EVENING.cloud), {x: -pw * 0.46, row: 0.07, hang: tall * 0.72, sway: [1.6, 1700, 1]}),
                cut(stage, S(40), S(18), (pen, w, h) => cloud(pen, w, h, EVENING.cloud), {x: pw * 0.52, row: 0.07, hang: tall * 0.8, sway: [1.6, 1500, 4]}),
                cut(stage, span, tall * 0.36, (pen, w, h) => hills(stage, pen, w, h, (x) => Math.max(0.02, 1.5 * Math.abs(x - 0.5) ** 0.8 - 0.16 + 0.08 * Math.sin(x * 27)), EVENING.cape), {row: 0.1, wide: true}),
                surfs[0],
                cut(stage, S(34), S(38), (pen, w, h) => sailboat(stage, pen, w, h, mine.color), {x: pw * 0.17, row: 0.2, sway: [4, 5200, 2], bob: [1.4, 700]}),
                surfs[1], surfs[2],
                cut(stage, S(42), mast, (pen, w, h) => mill(pen, w, h, lit), {x: -pw * 0.78, row: rowOf}),
                {...piece(stage, sail[0].art, {x: -pw * 0.78, row: rowOf, hang: hub}), frames: sail, pace: 190, loose: true, lying: Math.min(0.26, (rowOf * deep) / mast)},
                cut(stage, S(96), Math.min(tall * 0.6, S(80)), (pen, w, h) => town(stage, pen, w, h, lit), {x: pw * 0.62, row: 0.56, smoke: S(2)}),
                cut(stage, pw * 1.97, S(15), (pen, w, h) => tufts(pen, w, h, EVENING.grass, [mine.color, '#ffffff', theirs.color, '#ffffff', mine.color, '#ffffff', theirs.color]), {row: 0.97, wide: true, front: true}),
            ];
            const spreads = state.spreads = [mountain, moonlight, seaside];
            state.ridge = {pieces: [moonlight[2]], x: 0.42};  // The hill that the other one looks over
            state.ridge.y = far + Math.round(0.34 * deep - 2 * u) - tall * 0.27 * Math.min(1, ridge(0.5 + state.ridge.x / 1.8));

            // ---- The pages, flat ----
            const page = (paint) => {
                const [flat, inner, mask] = [canvas(W, H), canvas(W, H), canvas(W, H)], [pen, ink, hole] = [flat, inner, mask].map(context), rim = Math.max(2, S(5));
                for (let row = 0; row < deep; row += 1) {
                    const half = Math.round(pw * narrow(row));
                    box(pen, cx - half, far + row, half * 2, 1, row === deep - 1 ? mix(colors.paper, colors.shade, 0.25) : colors.paper);
                    if (row >= rim / 2 && row < deep - rim / 2) box(hole, cx - half + rim, far + row, half * 2 - rim * 2, 1, '#000');
                }
                paint(ink);
                ink.globalCompositeOperation = 'destination-in';
                ink.drawImage(mask, 0, 0);
                pen.drawImage(inner, 0, 0);
                pen.globalAlpha = 0.22;  // It gets darker into the fold.
                for (let row = 0; row < deep; row += 1) for (let s = 0; s < S(7); s += 1) for (const x of [cx + s, cx - 1 - s]) if (stage.dither(x, row) > s / S(7)) box(pen, x, far + row, 1, 1, colors.shade);
                return flat;
            };
            const ground = (pen, [bright, dark]) => pen.drawImage(stage.sky([[0, dark], [1, bright]], deep), 0, far);
            const plain = [
                page((pen) => {
                    ground(pen, MORNING.ground);
                    for (let i = 0; i < 90; i += 1) box(pen, cx + (random() * 2 - 1) * pw, far + random() * deep, 2, 1, i % 3 ? MORNING.grass[0] : MORNING.ground[0]);
                    for (let row = 0; row < deep; row += 1) box(pen, cx - pw * 0.32 + pw * 0.4 * (row / deep) ** 1.5 - row * 0.4 - S(5), far + row, S(9) + row * 0.45, 1, MORNING.path);
                }),
                page((pen) => {
                    ground(pen, look.ground);
                    for (let row = 0; row < deep; row += 1) for (let i = 0; i < 9; i += 1) if ((row + i) % 3 === 0) box(pen, cx + Math.sin(i * 7 + row) * r * 0.8 - 4, far + row, 9, 1, mix(look.ground[0], look.disc[0], 0.6));
                    for (const row of [0.62, 0.8]) { box(pen, cx - pw, far + row * deep, pw * 2, 1, mix(look.ground[1], 'black', 0.35)); box(pen, cx - pw, far + row * deep + 1, pw * 2, 1, colors.paper); }  // The slits they move in
                }),
                page((pen) => {  // Sand, and the sea up to it
                    ground(pen, EVENING.sand);
                    for (let i = 0; i < 80; i += 1) box(pen, cx + (random() * 2 - 1) * pw, far + random() * deep, 2, 1, i % 3 ? EVENING.sand[1] : '#fff3d0');
                    for (let x = -pw; x < pw; x += 1) { const shore = deep * (0.5 + 0.05 * Math.sin(x / S(11)) + 0.03 * Math.sin(x / S(5) + 1)); box(pen, cx + x, far, 1, shore, sea[2][0]); box(pen, cx + x, far + shore, 1, S(2), foam); box(pen, cx + x, far + shore + S(2), 1, S(2), '#d8b478'); }
                }),
            ];

            // Both halves of each page in the book, and as they are on a leaf: plain, and with the landscape lying on it
            const board = mix('#8c2f3c', mine.color2, 0.18), ribbon = mix(theirs.color, 'white', 0.12), [bright, dark] = [mix(board, 'white', 0.25), mix(board, 'black', 0.45)];
            const flat = (i) => {
                const target = canvas(W, H), pen = context(target);
                pen.drawImage(plain[i], 0, 0);
                book.pop.clear();
                raise(stage, spreads[i], 0, () => 0, false, 0);
                pen.drawImage(book.pop.show(), 0, 0);
                return target;
            };
            state.pages = plain.map((picture, i) => {
                const lying = flat(i), halves = [false, true].map((right) => {
                    const skin = book.skin(picture, right), half = canvas(W, H), pen = context(half), row = (y, wide, color) => box(pen, right ? cx : cx - wide, y, wide, 1, color);
                    for (let y = -2; y < deep + 8; y += 1) row(far + y, Math.round((pw + 4) * narrow(Math.min(y, deep + 3))), y > deep + 5 ? dark : y === deep + 5 ? bright : board);
                    for (let y = -4; y < 5; y += 1) row(near + y - 1, pw - Math.abs(y % 2), y % 2 ? mix(colors.paper, colors.shade, 0.3) : colors.paper);
                    box(pen, cx + (right ? 0 : -S(4)), near - 2, S(4), 6, dark);
                    book.bend(() => (right ? 0 : Math.PI));
                    pen.drawImage(book.leaf(() => skin), 0, 0);
                    if (right) for (const [x, size, color] of [[0, S(5), ribbon], [S(5) - 1, 1, mix(ribbon, 'black', 0.3)]]) box(pen, cx + pw * 0.4 + x, near + 1, size, 5 + S(8), color);
                    return {half, plain: skin, lying: book.skin(lying, right)};
                });
                return {left: halves[0], right: halves[1]};
            });
            // The cover: leather with a frame and a ball of gold. On its inside lies the left half of the first page.
            const [outside, inside] = [canvas(W, H), canvas(W, H)], gold = ['#ffd77a', '#c08a3a'];
            for (const [target, first] of [[outside, false], [inside, true]]) {
                const pen = context(target);
                for (let y = -2; y < deep + 2; y += 1) box(pen, cx - (pw + 4) * narrow(y), far + y, (pw + 4) * 2 * narrow(y), 1, first ? board : y === deep + 1 ? dark : board);
                if (first) { pen.drawImage(flat(0), 0, 0); continue; }
                for (let i = 0; i < 120; i += 1) box(pen, cx + random() * pw, far + random() * deep, 3, 1, mix(board, i % 2 ? 'white' : 'black', 0.12));
                for (let y = 0; y < deep; y += 1) for (let s = 0; s < pw; s += 1) {
                    const [side, end] = [Math.min(s, pw - 1 - s), Math.min(y, deep - 1 - y)], round = Math.hypot((s - pw / 2) / (deep * 0.72), (y - deep / 2) / (deep * 0.36)), bar = Math.abs(y - deep / 2);
                    const frame = (side === S(7) && end >= S(3)) || (end === S(3) && side >= S(7)), corner = side + end * 2 < S(16) && side > 1 && end > 0;
                    if (frame || corner || (round < 1 && (round > 0.84 || (bar < 1 && round > 0.3) || (round < 0.3 && round > 0.14)))) box(pen, cx + s * narrow(y), far + y, 1, 1, corner && !frame && (s + y) % 5 === 0 ? gold[1] : y > deep / 2 ? gold[1] : gold[0]);
                }
            }
            state.cover = [book.skin(outside, true, 4), book.skin(inside, false, 4)];

            // ---- Light that comes out of the book, and the one around the moon: three steps, with dots in between ----
            const shine = (strength, color, share) => {
                const target = canvas(W, H), pen = context(target);
                for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) {
                    const step = Math.min(3, Math.floor(strength(x, y) * 3 + stage.dither(x, y) * 0.8));
                    if (step > 0) { pen.globalAlpha = step * share; box(pen, x, y, 1, 1, color); }
                }
                return target;
            };
            const spine = far + deep * 0.7;
            state.shine = [0.6, 0.85, 1.1].map((share) => shine((x, y) => {  // It fans out from the fold, in rays.
                const [across, up] = [x - cx, spine - y], angle = Math.atan2(up, across), ray = 0.7 + 0.3 * Math.sin(angle * 15);
                return up < 0 ? 0 : Math.max(0, share - Math.hypot(across / 1.15, up) / (tall * 0.95)) * ray * Math.min(1, up / (deep * 0.6)) * 1.5;
            }, colors.glow, light ? 0.26 : 0.23));
            state.pool = shine((x, y) => {  // The evening of the last page lies on the table before it.
                const reach = Math.hypot((x - cx) / (pw * 0.8), (y - home.y - 2) / (deep * 0.8));
                return y > near + 7 ? Math.max(0, 1 - reach) : 0;
            }, '#ffb765', light ? 0.14 : 0.12);
            state.halo = shine((x, y) => Math.max(0, 1.15 - Math.max(0, Math.hypot(x - cx, y - moon.y) - r) / (r * 0.6)) * (y < far), look.disc[2], 0.15);

            // ---- Where they stand ----
            const beside = (one) => clamp((one.w / 2 + 1.5) / pw, 0.12, 0.5);
            state.spots = {
                table: Math.round(Math.min(cx + pw * 0.62, W - mine.w / 2 - 2)), first: 0.62, landed: -0.56, near: [-beside(own), beside(other)], edge: Math.min(0.66, 1.02 - own.w / 2 / pw),
                last: -clamp((theirs.w * (theirs.isBall ? 0.25 : 0.5) + own.w / 2 + 4) / pw, 0.42, Math.max(0.42, 1 - own.w / 2.4 / pw)),
            };
            const crest = 0.5;  // Of a turn: then the leaf throws it off to the other side.
            book.bend(wave(crest));
            state.crest = {k: crest, x: book.xs[Math.round(pw * 0.92)], z: book.zs[Math.round(pw * 0.92)]};

            // Petals fall from the tree. The wind of the next page carries them on to the table, where they stay.
            state.petals = Array.from({length: Math.round(12 + W / 34)}, (_, i) => ({
                x: cx + (random() * 2 - 1) * Math.min(pw * 0.62, tall * 0.7), y: far - tall * (0.4 + random() * 0.4), begin: AT.meet - 300 + random() * 1300, wave: random() * 6,
                to: {x: random() * W, y: near + 12 + random() * (H - near - 14)}, color: blossom(i % 2 ? mine.color : theirs.color, 0), pale: blossom(i % 2 ? mine.color : theirs.color, 0.45),
            }));
            // The white edge that the new one no longer needs
            state.bits = Array.from({length: 14}, (_, i) => ({x: (i % 2 ? 1 : -1) * (theirs.w * (0.3 + random() * 0.4) + random() * 14), up: 6 + random() * 16, y: home.y + random() * 7, late: random() * 60, wide: 2 + (i % 2)}));
            state.motes = Array.from({length: 16}, () => ({x: random(), y: random(), wave: random() * 6, pace: 0.6 + random() * 0.8}));
        },

        // How far a spread stands up at a share of the page, from -1 at the left edge to 1 at the right one. It folds
        // while its page rises, and the next one stands up behind the wave, from the right to the left.
        standing(stage, i, t) {
            const {span, ease} = stage, pop = (k) => 1 + 1.9 * (k - 1) ** 3 + 0.9 * (k - 1) ** 2, turn = TURNS[i - 1];
            const fold = TURNS[i] ? 1 - ease.inOut(span(t, TURNS[i] - 190, TURNS[i] + TURN * 0.18)) : 1;
            if (fold <= 0) return () => 0;
            return (at, long = 330) => {
                const from = !turn ? AT.rise + (1 - at) * 170 : turn + TURN * (at > 0 ? 0.5 - 0.16 * at : 0.5 - 0.44 * at);
                return t <= from ? 0 : pop(span(t, from, from + long)) * fold;
            };
        },

        // All of the picture at a time, but for the Pokémon. `now` runs on in `rest`.
        paint(stage, t, now = t) {
            const {g, front, state, light, ease, span, clamp, W, H, home} = stage, {book, colors, pages, spreads} = state, {cx, pw, deep, far, near, narrow, u, pop} = book;
            const calm = ease.inOut(span(t, AT.meet - 350, AT.meet + 150)) - ease.inOut(span(t, AT.part, AT.part + 500));
            g.drawImage(state.rooms[light ? 0 : [0, 1, 0, 2][Math.floor(now / 330) % 4]], 0, 0);
            if (calm > 0) { g.globalAlpha = calm * (light ? 0.13 : 0.4); box(g, 0, 0, W, H, colors.veil); g.globalAlpha = 1; }  // The room holds its breath.
            g.drawImage(state.lamp, 0, 0);
            alight(stage, now);

            // The book moves to the right while it opens, so that it is always in the middle.
            const open = ease.inOut(span(t, AT.cover, AT.cover + COVER)), shift = Math.round((-pw / 2) * (1 - ease.inOut(span(t, AT.cover, AT.cover + COVER - 60))));
            const turned = TURNS.filter((from) => t >= from + TURN).length, started = TURNS.filter((from) => t >= from).length, turning = started > turned, opening = open < 1;
            g.globalAlpha = 0.42;
            for (let row = 0; row < deep + 12; row += 1) {  // Its shadow on the table
                const [half, off] = [(pw + 4) * narrow(Math.min(row, deep + 4)), -colors.lit * (4 + row * 0.12)];
                box(g, cx + shift + off - (opening ? 0 : half), far + row, opening ? half : half * 2, 1, colors.shade);
            }
            g.globalAlpha = 1;
            if (!opening) g.drawImage(pages[turned].left.half, 0, 0);
            g.drawImage(pages[started].right.half, shift, 0);
            const [old, next] = [this.standing(stage, turned, t), this.standing(stage, started, t)];
            for (const [from, to] of [[AT.cover + COVER * 0.4, AT.rise + 560], [AT.last + TURN * 0.6, AT.last + TURN + 700]]) {  // Light comes out of it.
                const k = t > from && t < to ? Math.sin(Math.PI * span(t, from, to)) : 0;
                if (k > 0.12) g.drawImage(state.shine[k > 0.75 ? 2 : k > 0.42 ? 1 : 0], shift, 0);
            }
            const glow = Math.min(span(t, AT.meet - 260, AT.meet + 150), 1 - span(t, AT.last - 260, AT.last - 60));
            if (glow > 0) { g.globalAlpha = glow; g.drawImage(state.halo, 0, 0); g.globalAlpha = 1; }

            const evening = span(t, AT.last + TURN * 0.6, AT.last + TURN + 300);
            if (evening > 0) { g.globalAlpha = evening; g.drawImage(state.pool, 0, 0); g.globalAlpha = 1; }

            // What stands on the pages that lie on the table, and then the leaf over them with all that stands on it
            pop.clear();
            if (turning || opening) {
                if (!opening) raise(stage, spreads[turned], -1, old, false, now);
                raise(stage, spreads[started], 1, next, false, now);
            } else raise(stage, spreads[started], 0, next, false, now);
            g.drawImage(pop.show(), shift, 0);
            if (turning || opening) {
                const k = turning ? span(t, TURNS[turned], TURNS[turned] + TURN) : 0, lift = opening ? 4 - open * 8 : 0;
                book.bend(opening ? () => Math.PI * open : wave(k));
                let [low, high] = [0, 0];
                for (let s = 0; s < pw; s += 1) if (book.zs[s] > 2) { const x = book.xs[s]; low = Math.min(low, x, x - colors.lit * book.zs[s] * 0.5); high = Math.max(high, x, x - colors.lit * book.zs[s] * 0.5); }
                g.globalAlpha = 0.24;
                [low, high] = [low, high].map((at) => clamp(at, opening ? 0 : -pw, pw));  // The shadow of a leaf falls away from the light.
                if (high - low > 1) for (let row = 0; row < deep; row += 1) box(g, cx + shift + low * narrow(row), far + row, (high - low) * narrow(row), 1, colors.shade);
                g.globalAlpha = 1;
                const folding = turning && old(0) > 0, {right} = pages[turned], {left} = pages[started];
                g.drawImage(book.leaf(opening ? (s, seen) => state.cover[seen ? 0 : 1] : (s, seen) => (seen ? (folding ? right.plain : right.lying) : next(-s / pw) > 0 ? left.plain : left.lying), {lift, shift}), 0, 0);
                if (turning) {
                    pop.clear();
                    if (folding) raise(stage, spreads[turned], 1, old, true, now);
                    raise(stage, spreads[started], -1, next, true, now);
                    g.drawImage(pop.show(), 0, 0);
                }
            }
            if (!turning) for (const one of spreads[started]) if (one.smoke && next(one.at) > 0.98) for (let i = 0; i < 3; i += 1) {  // Smoke of paper
                const part = (now / 2600 + i / 3) % 1, size = Math.sin(part * Math.PI) * 3.4 * u;
                if (size > 0.8) disc(g, cx + (one.x + one.smoke) * narrow(one.row * deep) + Math.sin(part * 5 + i) * 3 * u + part * 6 * u, far + one.row * deep - one.h - part * 26 * u, size, colors.paper);
            }

            // Petals, and bits of paper
            for (const one of state.petals) {
                const wind = AT.last + 60, falling = Math.min(t, wind) - one.begin;
                if (falling < 0) continue;
                const down = Math.min(1, falling / 1700), [x, y] = [one.x + Math.sin(falling / 260 + one.wave) * 4, stage.lerp(one.y, far + deep * (0.5 + (one.wave % 1) * 0.4), down)];
                const k = span(t, wind, wind + 900), away = ease.out(k), on = k < 1 ? front : g;
                const [px, py] = [stage.lerp(x, one.to.x, away), stage.lerp(y, one.to.y, ease.in(k)) - Math.sin(k * Math.PI) * H * 0.16];
                const wide = k >= 1 || Math.floor(t / 90 + one.wave) % 2;  // Two shapes, as it turns in the air
                if (k >= 1) box(on, px, py + 1, 5, 2, colors.table[2]);
                box(on, px, py, wide ? 4 : 2, 2, one.color);
                box(on, wide ? px + 1 : px - 1, wide ? py - 1 : py + 1, 2, wide ? 1 : 2, one.pale);
            }
            const burst = AT.down - 60;
            if (t > burst) for (const one of state.bits) {
                const k = span(t, burst + one.late, burst + one.late + 430), from = home.y - stage.theirs.h * 0.5;
                const [on, x, y] = [k < 1 ? front : g, home.x + one.x * (0.35 + 0.65 * ease.out(k)), stage.lerp(from, one.y, ease.in(k)) - Math.sin(k * Math.PI) * one.up];
                if (k >= 1) box(on, x, y + 1, one.wide + 1, 2, colors.table[2]);
                box(on, x, y, one.wide, 2, colors.paper);
            }
            this.motes(stage, t, now);
        },

        // Golden dust that rises with the light out of the book, and a little of it that floats about in the room
        motes(stage, t, now) {
            const {g, front, W, state, light, span} = stage, {motes, book: {cx, pw, far, deep, tall, edge, near}, colors} = state;
            for (const from of [AT.cover + COVER * 0.5, AT.last + TURN * 0.7]) if (t > from && t < from + 1500) for (const one of motes) {
                const k = span(t, from + one.x * 420, from + one.x * 420 + 700 * one.pace);
                if (k > 0 && k < 1) box(front, cx + (one.y * 2 - 1) * pw * (0.25 + k * 0.5) + Math.sin(k * 6 + one.wave) * 3, far + deep * 0.5 - stage.ease.out(k) * tall * (0.4 + one.x * 0.5), k < 0.65 ? 2 : 1, k < 0.65 ? 2 : 1, k < 0.5 ? '#ffffff' : colors.glow);
            }
            for (const one of motes.slice(0, 9)) {
                const k = (now / (9000 / one.pace) + one.y) % 1, shown = Math.sin(k * Math.PI) > 0.25 + 0.3 * Math.abs(Math.sin(now / 1300 + one.wave));
                const x = light ? W * 0.1 + one.x * W * 0.55 + k * 14 : state.book.flame.x - 60 + one.x * 78, y = light ? edge * 0.4 + k * (near - edge * 0.4) : near - k * (near - edge * 0.45);
                if (shown) { g.globalAlpha = 0.7; box(g, x + Math.sin(k * 9 + one.wave) * 5, y, 1, 1, light ? '#ffffff' : colors.glow); g.globalAlpha = 1; }
            }
        },

        // Where the feet are at x (a share of the page) and row, in cells
        place(stage, x, row) {
            const {cx, pw, far, deep, narrow, u} = stage.state.book;
            return {x: cx + x * pw * narrow(row * deep), y: far + row * deep - 2 * u + 1};
        },
        shadow(stage, mon, x, k = 1) {
            const {g, home, state: {colors}} = stage, half = mon.w * (mon.isBall ? 0.25 : 0.42) * k;
            g.globalAlpha = 0.55;
            for (let row = -2; row <= 2; row += 1) { const size = half * Math.sqrt(1 - (row / 3) ** 2); for (let at = -Math.round(size); at < size; at += 1) if (stage.dither(at + 200, row + 4) < 0.7) box(g, x + at - colors.lit * 2, home.y + row, 1, 1, colors.shade); }
            g.globalAlpha = 1;
        },
        // On the way between the table (k = 0) and the page (1), where it gets its white edge
        leap(stage, one, from, to, k, arc, flip, whole = 1) {
            const {lerp, H} = stage, x = lerp(from.x, to.x, k), y = lerp(from.y, to.y, k) - Math.sin(k * Math.PI) * H * arc, size = lerp(whole, one.fit, k);
            if (k < 0.5 && (one.fit < 1 || one.mon.isBall)) stage.pokemon(one.mon, x, y, {scale: size, flip});
            else put(stage, one, x, y, {flip, rim: k < 0.36 ? 0 : k < 0.62 ? 1 : 2, grow: size / one.fit, far: 0});
        },
        // What stands before a row of a spread hides the Pokémon that are painted so far.
        behind(stage, pieces) {
            const {fine, cell, state: {book: {cx, far, deep, narrow, u}}} = stage, z = cell / 2;
            fine.globalCompositeOperation = 'destination-out';
            for (const one of pieces) if (!one.hang) fine.drawImage(one.art, Math.round((Math.round(cx + one.x * narrow(one.row * deep) - one.w / 2)) * z), Math.round((Math.round(far + one.row * deep - 2 * u) - one.h) * z), Math.round(one.w * z), Math.round(one.h * z));
            fine.globalCompositeOperation = 'source-over';
        },

        // The Pokémon. `alone`: at the end, the engine shows the new one.
        actors(stage, t, now = t, alone = false) {
            const {state, ease, span, home, mine, theirs, lerp, fine, H} = stage, {spots, mine: own, theirs: other, spreads, crest, ridge, book} = state, whole = theirs.isBall ? 0.5 : 1;
            const hop = (from, long, high) => { const k = span(t, from, from + long); return k > 0 && k < 1 ? Math.sin(k * Math.PI) * high : 0; };
            const settle = (from, size, speed = 95) => (t < from ? 0 : size * Math.exp(-(t - from) / 170) * Math.cos((t - from) / speed));
            const started = TURNS.filter((from) => t >= from).length, turning = started && t < TURNS[started - 1] + TURN;

            // The other one looks over the hill, jumps over it, and later out of the book.
            if (t >= AT.peek && t < AT.meet) {
                const {x, y} = this.place(stage, ridge.x, 0.3), up = ease.back(span(t, AT.peek, AT.peek + 230)), k = span(t, AT.over, AT.meet - 20), to = this.place(stage, spots.near[1], 0.8);
                const hidden = lerp(ridge.y + other.h + 3, ridge.y + other.h * 0.5, up) + 3 * ease.out(span(t, AT.over - 90, AT.over)) - hop(AT.peek + 260, 130, 3), arc = Math.max(8, (lerp(hidden, to.y, 0.42) - ridge.y) / 0.97 + 4);
                put(stage, other, lerp(x, to.x, k), lerp(hidden, to.y, k) - Math.sin(k * Math.PI) * arc, {lean: Math.sin(k * Math.PI) * -3, far: k > 0.42 ? 1 : 0});
                if (k < 0.42) {
                    this.behind(stage, ridge.pieces);
                    const foot = Math.round((book.far + 0.34 * book.deep - 2 * book.u) * stage.cell / 2);
                    fine.clearRect(0, foot, fine.canvas.width, fine.canvas.height);
                }
            }
            // The own one, on the table, in the air, and on the pages
            const riding = (from, x, to, row, last) => {  // On the leaf until it throws it off, and then down on the next page
                const k = span(t, from, from + TURN), down = span(k, crest.k, 0.94), {pw, xs, zs} = book, s = Math.round(pw * lerp(x, 0.92, ease.inOut(span(k, 0.12, crest.k))));
                const at = this.place(stage, 0, lerp(row, last, ease.inOut(k))), size = book.narrow(row * book.deep);
                if (k < crest.k) return {x: at.x + xs[s] * size, y: at.y - zs[s] * 0.8, lean: -4 * Math.sin(Math.PI * span(k, 0, crest.k))};
                return {x: at.x + lerp(crest.x, to * pw, ease.out(down)) * size, y: at.y - (lerp(crest.z, 0, ease.in(down)) * 0.8 + Math.sin(down * Math.PI) * H * 0.045), lean: -5 * Math.sin(Math.PI * down)};
            };
            const step = (k, n, high) => Math.abs(Math.sin(k * Math.PI * n)) * high * (k > 0 && k < 1);
            if (t < AT.jump) {  // It opens the book with a hop, looks back to the player, and hops for a goodbye.
                const crouch = ease.out(span(t, AT.jump - 110, AT.jump - 20)) + Math.sin(Math.PI * span(t, 0, AT.tap)) * 0.6, up = hop(AT.tap, 230, 9) + hop(AT.bow, 170, 6);
                this.shadow(stage, mine, spots.table, 1 - up * 0.03);
                stage.pokemon(mine, spots.table, home.y - up, {flip: t > AT.bow - 60 && t < AT.jump - 90, high: 1 - crouch * 0.14, wide: 1 + crouch * 0.09});
            } else if (t < AT.land) {
                const k = span(t, AT.jump, AT.land);
                this.shadow(stage, mine, spots.table, Math.max(0, 1 - k * 3));
                this.leap(stage, own, {x: spots.table, y: home.y}, this.place(stage, spots.first, 0.76), k, 0.13, false);
            } else {
                let [at, lean, flip] = [null, 0, false];
                if (t < AT.ride) [at, lean] = [this.place(stage, spots.first, 0.76), settle(AT.land, 4)];
                else if (t < AT.ride + TURN) { at = riding(AT.ride, spots.first, spots.landed, 0.76, 0.62); ({lean} = at); flip = t > AT.ride + TURN * 0.8; }
                else if (t < AT.last) {
                    const nearer = ease.inOut(span(t, AT.over - 90, AT.meet + 60)), walk = ease.inOut(span(t, AT.part, AT.last - 130));
                    at = this.place(stage, lerp(lerp(spots.landed, spots.near[0], nearer), spots.edge, walk), 0.62);
                    at.y -= hop(AT.greet, 180, 5) + step(walk, 4, 5);
                    lean = settle(AT.ride + TURN, 3) + Math.sin(nearer * Math.PI) * 3 + Math.sin(walk * Math.PI * 4) * 3;
                    flip = t < AT.last - 90;
                } else if (t < AT.last + TURN) { at = riding(AT.last, spots.edge, spots.last, 0.62, 0.74); lean = at.lean + Math.sin(span(t, AT.last + 160, AT.last + TURN) * Math.PI * 5) * 3; flip = t > AT.last + TURN * 0.8; }
                else {
                    at = this.place(stage, spots.last, 0.74);
                    at.y -= hop(AT.wave, 200, 6);
                    lean = settle(AT.last + TURN, 4) + (t < LENGTH ? 0 : Math.sin((now - LENGTH) / 1400) * 2.2);
                    flip = true;
                }
                if (t >= AT.meet && t < AT.out) {
                    const to = this.place(stage, spots.near[1], 0.8), crouch = span(t, AT.out - 100, AT.out);
                    put(stage, own, at.x, at.y, {flip, lean});
                    put(stage, other, to.x, to.y - hop(AT.answer, 180, 5) + crouch * 2, {lean: settle(AT.meet, -4)});
                } else put(stage, own, at.x, at.y, {flip, lean});
                if (!turning) this.behind(stage, spreads[started].filter((one) => one.front));
            }
            if (alone || t < AT.out) return;
            if (t < AT.down) this.leap(stage, other, home, this.place(stage, spots.near[1], 0.8), 1 - span(t, AT.out, AT.down), 0.15, false, whole);
            if (t < AT.down) this.shadow(stage, theirs, home.x, span(t, AT.out + 180, AT.down));
            else {
                const k = span(t, AT.down, AT.down + 190), squash = Math.sin(k * Math.PI) * 0.13 * (k < 1) - Math.sin(span(t, AT.down + 170, AT.down + 420) * Math.PI) * 0.04, puff = span(t, AT.down, AT.down + 260);
                this.shadow(stage, theirs, home.x);
                if (puff > 0 && puff < 1) for (const side of [-1, 1]) for (let i = 0; i < 3; i += 1) disc(stage.g, home.x + side * (theirs.w * 0.36 * whole + (4 + i * 5) * ease.out(puff)), home.y - i * puff * 3, Math.max(1, 3.4 - i - puff * 1.6), stage.mix(state.colors.table[3], 'white', 0.3));
                // It looks after the own one, on its way over its head.
                stage.pokemon(theirs, home.x, home.y - hop(AT.nod, 190, 4), {scale: whole, high: 1 - squash, wide: 1 + squash * 0.7, flip: !theirs.isBall && t > AT.down + 170 && t < AT.last + TURN * 0.5});
            }
        },

        play(stage, t) { this.paint(stage, t); this.actors(stage, t); },
        still(stage) { this.paint(stage, LENGTH); this.actors(stage, LENGTH, LENGTH, true); this.shadow(stage, stage.theirs, stage.home.x); },
        rest(stage, t) { this.paint(stage, LENGTH, LENGTH + t); this.actors(stage, LENGTH, LENGTH + t, true); this.shadow(stage, stage.theirs, stage.home.x); },
    });
})();
