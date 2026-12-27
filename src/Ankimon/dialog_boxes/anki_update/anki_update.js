// The road to a newer Anki: a route from the games. The player's main Pokémon stands at a
// sign with their version, and the road leads past the versions between to the one that
// Ankimon wants, where a Pokémon hides in the tall grass. After the update the main Pokémon
// walks the last stretch, and the other one comes out.
(() => {
    'use strict';
    const $ = id => document.getElementById(id);
    const {round, floor, ceil, max, min, sin, cos, abs, hypot, PI} = Math;
    const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
    const lerp = (from, to, k) => from + (to - from) * k;
    const smooth = k => k * k * (3 - 2 * k);

    // Some of the releases that lie between, for the signs on the way
    const RELEASES = ['23.10', '24.04', '24.11', '25.02', '25.09', '26.05', '26.09'];
    // Shapes that show in the grass. Another one each time, because nobody knows who it is.
    const SHAPES = [25, 133, 43, 447, 37, 104, 183, 52, 778, 194, 113, 403];
    const REST = 100, SHOW = 1000 / 24;  // ms from one picture to the next

    const view = $('view'), box = $('dialogue'), act = $('act'), leave = $('leave');
    const pen = view.getContext('2d');
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    const bridge = new Promise(resolve => new QWebChannel(qt.webChannelTransport, ({objects}) => resolve(objects.anki)));

    // ---------- Pixels ----------

    // The same "random" numbers every time, so that nothing jumps
    const chance = (i, salt = 0) => {
        const value = sin(i * 127.1 + salt * 311.7) * 43758.5453;
        return value - floor(value);
    };
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
    const dither = (x, y) => (BAYER[(y & 3) * 4 + (x & 3)] + 0.5) / 16 - 0.5;
    // One of the colors for a value between 0 and their number. The dots only cover a part
    // of the way from one to the next, so that there are calm areas, too.
    const pick = (colors, value, x, y, part = 0.7) => colors[clamp(floor(value + dither(x, y) * part), 0, colors.length - 1)];
    // Soft noise in one or two directions
    const GRAIN = Float32Array.from({length: 4096}, (_, i) => chance(i, 5));
    const noise = (x, y = 0, salt = 0) => {
        const i = floor(x), j = floor(y), u = smooth(x - i), v = smooth(y - j);
        const at = i * 7 + j * 1931 + salt * 577;
        const top = lerp(GRAIN[at & 4095], GRAIN[at + 7 & 4095], u);
        return v ? lerp(top, lerp(GRAIN[at + 1931 & 4095], GRAIN[at + 1938 & 4095], u), v) : top;
    };

    const canvas = (width, height) => Object.assign(document.createElement('canvas'), {width: max(1, width), height: max(1, height)});
    class Picture {
        constructor(width, height) {
            Object.assign(this, {width: ceil(width), height: ceil(height)});
            this.dots = new Uint32Array(this.width * this.height);
        }
        // `twin` is the same picture in another light. It gets every dot, too, or its own `bright` one.
        dot(x, y, color, bright = color) {
            if (x < 0 || y < 0 || x >= this.width || y >= this.height || !color) return;
            this.dots[y * this.width + x] = color;
            if (this.twin) this.twin.dots[y * this.width + x] = bright;
        }
        row(x, y, wide, color) { for (let i = 0; i < wide; i += 1) this.dot(x + i, y, color); }
        block(x, y, wide, high, color) { for (let j = 0; j < high; j += 1) this.row(x, y + j, wide, color); }
        done() {
            const target = canvas(this.width, this.height), g = target.getContext('2d');
            const data = g.createImageData(this.width, this.height);
            new Uint32Array(data.data.buffer).set(this.dots);
            g.putImageData(data, 0, 0);
            return target;
        }
    }

    // The colors are in anki_update.css, as lists from dark to light.
    let tone = {};
    function readColors() {
        const style = getComputedStyle(view);
        for (const name of ['sky', 'star', 'orb', 'cloud', 'far', 'hill', 'grass', 'road', 'leaf', 'blade', 'wood', 'ink', 'shade', 'shape', 'flower', 'lamp', 'glow', 'leaves', 'ball', 'spark', 'fly']) {
            const words = style.getPropertyValue(`--${name}`).trim().split(/\s+/);
            tone[name] = words.map(word => {
                const hex = /^#([0-9a-f]{6})/i.exec(word);
                if (!hex) return 0;
                const value = parseInt(hex[1], 16);
                return (255 << 24 | (value & 255) << 16 | (value >> 8 & 255) << 8 | value >> 16) >>> 0;
            });
            tone[name].css = words;
        }
        tone.night = document.documentElement.dataset.theme !== 'light';
    }

    // ---------- What stands in the landscape ----------

    const LARGE = {  // Digits of the two signs that matter
        0: '.####.|######|##..##|##..##|##..##|##..##|##..##|######|.####.',
        1: '..##..|.###..|####..|..##..|..##..|..##..|..##..|######|######',
        2: '.####.|######|##..##|....##|..####|.####.|##....|######|######',
        3: '#####.|######|....##|.#####|.#####|....##|....##|######|#####.',
        4: '##..##|##..##|##..##|######|######|....##|....##|....##|....##',
        5: '######|######|##....|#####.|######|....##|##..##|######|.####.',
        6: '.####.|#####.|##....|#####.|######|##..##|##..##|######|.####.',
        7: '######|######|....##|...###|...##.|..###.|..##..|..##..|..##..',
        8: '.####.|######|##..##|.####.|######|##..##|##..##|######|.####.',
        9: '.####.|######|##..##|##..##|######|.#####|....##|.#####|.####.',
        '.': '..|..|..|..|..|..|..|##|##', '?': '.####.|######|##..##|....##|..####|..##..|......|..##..|..##..',
    };
    const SMALL = {
        0: '.###.|#...#|#...#|#...#|#...#|#...#|.###.', 1: '..#..|.##..|..#..|..#..|..#..|..#..|.###.',
        2: '.###.|#...#|....#|..##.|.#...|#....|#####', 3: '####.|....#|....#|.###.|....#|....#|####.',
        4: '#...#|#...#|#...#|#####|....#|....#|....#', 5: '#####|#....|####.|....#|....#|#...#|.###.',
        6: '.###.|#....|#....|####.|#...#|#...#|.###.', 7: '#####|....#|...#.|...#.|..#..|..#..|..#..',
        8: '.###.|#...#|#...#|.###.|#...#|#...#|.###.', 9: '.###.|#...#|#...#|.####|....#|....#|.###.',
        '.': '.|.|.|.|.|.|#', '?': '.###.|#...#|....#|...#.|..#..|.....|..#..',
    };
    const wordWidth = (word, font) => [...word].reduce((sum, letter) => sum + font[letter].indexOf('|') + 1, -1);
    function write(picture, word, font, x, y, color) {
        for (const letter of word) {
            const rows = font[letter].split('|');
            rows.forEach((row, j) => [...row].forEach((mark, i) => { if (mark === '#') picture.dot(x + i, y + j, color); }));
            x += rows[0].length + 1;
        }
    }

    const signSize = (word, large) => ({wide: wordWidth(word, large ? LARGE : SMALL) + (large ? 14 : 13), high: large ? 17 : 13});
    const POST = 15, LANTERN = 8;  // How long a post is, and how far a lantern sticks out
    // A wooden sign with its foot at x, y. The ones on the way are arrows.
    function sign(picture, x, y, word, large, lamp, post = large ? POST : 9) {
        const {wood, ink} = tone, {wide, high} = signSize(word, large);
        const [left, top] = [x - (wide >> 1), y - post - high];
        const thick = large ? 5 : 3;
        for (let j = -2; j < 3; j += 1) picture.row(x - thick - 3 + abs(j), y + j, 2 * (thick + 3 - abs(j)) + 2, tone.grass[0]);
        for (let j = 0; j < post + 2; j += 1) {
            for (let i = 0; i < thick; i += 1) picture.dot(x - (thick >> 1) + i, y - post + j, i === 0 || i === thick - 1 && !large ? ink[0] : i === thick - 1 ? wood[1] : wood[i === thick - 2 ? 2 : 2 + (j % 5 === 2 ? 0 : 1)]);
        }
        const end = j => (large ? 0 : high / 2 - abs(j - (high - 1) / 2) - 0.5);  // The point of an arrow
        for (let j = 0; j < high; j += 1) {
            const long = wide - (large ? 0 : 6) + round(end(j)), edge = j === 0 || j === high - 1;
            for (let i = 0; i < long; i += 1) {
                if (large && edge && (i < 1 || i >= long - 1)) continue;  // One step off each corner
                const rim = edge || i === 0 || i === long - 1;
                const grain = (large ? j < 4 || j > high - 5 || i < 6 || i > wide - 7 : j < 3 || j > high - 4) && noise((left + i) * 0.13, j * 0.9, word.length + 3) > 0.6;
                picture.dot(left + i, top + j, rim ? ink[0] : j === 1 ? wood[4] : j === high - 2 ? wood[1] : wood[grain ? 2 : 3]);
            }
        }
        if (large) for (const i of [3, wide - 4]) for (const j of [3, high - 5]) picture.dot(left + i, top + j, wood[1]);
        const font = large ? LARGE : SMALL;
        write(picture, word, font, left + (large ? 7 : 4), top + (large ? 4 : 3), ink[0]);
        if (!lamp) return;
        // A lantern hangs from the sign that the road leads to.
        const at = left + wide;
        picture.row(at, top + 2, 6, ink[0]);
        picture.dot(at + 5, top + 3, ink[0]);
        ['.###.', '#####', '#yw##', '#wyo#', '#yoo#', '#####', '.###.'].forEach((row, j) => [...row].forEach((mark, i) => {
            if (mark !== '.') picture.dot(at + 3 + i, top + 4 + j, mark === '#' ? ink[0] : mark === 'w' ? tone.ball[3] : tone.lamp[mark === 'y' ? 0 : 1]);
        }));
    }

    // Leaves of a tree: balls of light and shadow, lit from the upper right
    function crown(picture, balls, colors, salt = 0) {
        const left = floor(min(...balls.map(([x, , r]) => x - r))) - 1, right = ceil(max(...balls.map(([x, , r]) => x + r))) + 1;
        const top = floor(min(...balls.map(([, y, r]) => y - r))) - 1, bottom = ceil(max(...balls.map(([, y, r]) => y + r))) + 1;
        const depth = (x, y) => {
            let best = null;
            for (const [bx, by, r] of balls) {
                const [dx, dy] = [(x + 0.5 - bx) / r, (y + 0.5 - by) / r], left = 1 - dx * dx - dy * dy;
                const edge = 0.12 * (chance(x * 3 + y * 71, salt) - 0.5);
                if (left > edge && (!best || left * r > best[0])) best = [left * r, dx * 0.5 - dy * 0.72 + Math.sqrt(max(0, left)) * 0.3];
            }
            return best;
        };
        for (let y = top; y <= bottom; y += 1) for (let x = left; x <= right; x += 1) {
            const here = depth(x, y);
            if (here) picture.dot(x, y, pick(colors, 1.2 + here[1] * 2.5 + (chance(x + y * 31, salt) - 0.5) * 0.5 + (colors.length - 4) * 0.4, x, y, 1));
        }
    }
    function tree(picture, x, y, r, salt) {
        const {leaf, wood} = tone;
        for (let i = -r - 2; i <= r + 2; i += 1) for (let j = -2; j <= 2; j += 1) if (hypot(i / (r + 2), j / 2.4) < 1) picture.dot(x + i, y + j, tone.grass[0]);
        const wide = max(2, round(r / 3.2)), tall = round(r * 0.9);
        for (let j = 0; j < tall; j += 1) for (let i = 0; i < wide; i += 1) picture.dot(x - (wide >> 1) + i, y - j, wood[i === wide - 1 ? 2 : i ? 1 : 0]);
        const middle = y - tall - r * 0.7, balls = [[x, middle, r * 0.8]];
        for (let i = 0; i < 6; i += 1) {
            const turn = i / 6 * 2 * PI + chance(i, salt) * 0.7;
            balls.push([x + cos(turn) * r * 0.62, middle + sin(turn) * r * 0.5, r * (0.4 + chance(i, salt + 1) * 0.16)]);
        }
        crown(picture, balls, leaf, salt);
    }
    function pine(picture, x, y, tall, colors, salt) {
        for (let j = 0; j < tall; j += 1) {
            const part = tall > 14 ? 5 : 4, step = (j % part) / part;
            const half = floor((j / tall) * tall * 0.26 + step * tall * 0.12 + 0.5);
            for (let i = -half; i <= half; i += 1) picture.dot(x + i, y - tall + j, pick(colors, 0.9 + (i / (half + 1)) * 1.3 - step * 0.9 + (chance(i + j * 13, salt) - 0.5) * 0.6, x + i, j, 1));
        }
        picture.block(x, y, tall > 14 ? 2 : 1, max(1, round(tall / 9)), tone.wood[0]);
    }
    function cloud(wide, salt) {
        const high = round(wide * 0.27), picture = new Picture(wide, high + 1), {cloud: colors} = tone, balls = [];
        for (let i = 0; i < 9; i += 1) {
            const k = (i + 0.5) / 9, r = high * (0.22 + 0.36 * sin(k * PI) ** 0.8 * (0.35 + chance(i, salt)));
            balls.push([lerp(high * 0.3, wide - high * 0.3, k), high - r * 0.62, r]);
        }
        for (let y = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1) {
            let best = -1, light = 0;
            for (const [bx, by, r] of balls) {
                const [dx, dy] = [(x + 0.5 - bx) / r, (y + 0.5 - by) / r], left = 1 - dx * dx - dy * dy;
                if (left > 0 && left * r > best) [best, light] = [left * r, dx * 0.35 - dy * 0.8];
            }
            if (best > 0 && !(y > high - 3 && best < 1.5)) picture.dot(x, y, pick(colors, 1.55 + light * 1.5 - max(0, y / high - 0.7) * 3, x, y));
        }
        return picture.done();
    }

    // Tall grass: a tuft bends in the wind, or because something is in it.
    const TUFT = [
        '......4........|......3..4.....|.4....3..3...4.|.3...33..3...3.|.33..32.33..33.|..3..32.32..32.|4.33.322322.32.|33.32322322322.|.3322321322321.|.2322221222221.|..22221122221..|..12221112211..|...111111111...',
        '..4............|..3.....4....4.|..3..4..3....3.|..33.3..33..33.|4..3.33.32..32.|33.32232.3.332.|.3332232232232.|.2322232232232.|..232122222223.|..22212212222..|..12211211221..|...1111111111..|....11111111...',
        '........4......|...4....3......|...3...33...4..|...33..32...3..|.4..3..32..33..|.33.32.322.32.4|..3.32232233233|..3322232232232|..232223222222.|..122222122221.|...12212112211.|...1111111111..|....1111111....',
    ];
    const BEND = 3, WIDE = 15 + 2 * BEND, HIGH = 13;
    let tufts = [];
    function drawTufts() {
        const blade = tone.blade;
        tufts = [-1, 0, 1, 2].map(lit => TUFT.map(look => Array.from({length: 2 * BEND + 1}, (_, n) => {
            const picture = new Picture(WIDE, HIGH), rows = look.split('|');
            rows.forEach((row, j) => {
                const aside = round((n - BEND) * (1 - j / (HIGH - 1)) ** 1.4);
                [...row].forEach((mark, i) => { if (mark !== '.') picture.dot(BEND + i + aside, j, blade[clamp(Number(mark) - 1 + lit, 0, 4)]); });
            });
            return picture.done();
        })));
    }

    // ---------- Pokémon ----------

    // Sprites have empty space on every side, so only the part with the Pokémon is kept. Then
    // its feet stand on the ground. Without a picture, a Poké Ball is there instead.
    const sprites = new Map();
    function sprite(path) {
        if (!sprites.has(path)) sprites.set(path, new Promise(resolve => {
            const image = new Image();
            image.onload = () => {
                const {width, height} = image, whole = canvas(width, height), g = whole.getContext('2d', {willReadFrequently: true});
                g.drawImage(image, 0, 0);
                let [left, top, right, bottom] = [width, height, 0, 0];
                const {data} = g.getImageData(0, 0, width, height);
                for (let i = 3; i < data.length; i += 4) if (data[i] > 40) {
                    const x = (i >> 2) % width, y = floor((i >> 2) / width);
                    [left, top, right, bottom] = [min(left, x), min(top, y), max(right, x + 1), max(bottom, y + 1)];
                }
                if (right <= left) return resolve(null);
                const [wide, high] = [right - left, bottom - top], cut = canvas(wide, high);
                cut.getContext('2d').drawImage(image, left, top, wide, high, 0, 0, wide, high);
                resolve({cut, wide, high});
            };
            image.onerror = () => resolve(null);
            setTimeout(resolve, 4000, null);
            // Python reads it, because a page can't read the pixels of a file.
            bridge.then(anki => anki.picture(path, url => { if (url) image.src = url; else resolve(null); }));
        }).then(look => { if (!look) sprites.delete(path); return look; }));  // It can come later.
        return sprites.get(path);
    }
    const hidden = () => document.body.classList.contains('ankimon-sprites-hidden');

    // A Poké Ball that can roll: `turn` is 0 to 15.
    const BALL = 12, balls = [];
    function ball(turn) {
        const [ink, red, pink, white, gray] = tone.ball, picture = new Picture(2 * BALL + 1, 2 * BALL + 1), angle = turn / 16 * 2 * PI;
        for (let y = -BALL; y <= BALL; y += 1) for (let x = -BALL; x <= BALL; x += 1) {
            const away = hypot(x, y);
            if (away > BALL + 0.3) continue;
            const [u, v] = [x * cos(angle) + y * sin(angle), y * cos(angle) - x * sin(angle)], button = hypot(u, v);
            const low = x * 0.4 - y * 0.8 < -5.5;
            picture.dot(x + BALL, y + BALL, away > BALL - 1 || button < 5 && button >= 3.4 || button >= 3.4 && abs(v) < 1.6 ? ink
                : button < 3.4 ? (button < 2 ? white : gray)
                : v < 0 ? (hypot(x - 4, y + 6) < 2.4 ? pink : red) : low ? gray : white);
        }
        const cut = picture.done();
        return {cut, wide: cut.width, high: cut.height};
    }

    // ---------- The places of everything, in pixels of the picture ----------

    let data = null;       // From Python
    let partner = {};      // The main Pokémon: {id, back, front}
    let prize = null;      // The one from the grass: {data, shiny, front}
    let land = null;       // The places
    let layers = null;     // The painted landscape
    const older = (one, other) => one[0] - other[0] || one[1] - other[1];
    const parts = version => String(version).split('.').map(part => parseInt(part, 10) || 0);
    const onSign = version => (/^\d+(\.\d+)*/.exec(String(version)) || ['?'])[0];

    const CLEAR = 4;     // At least this much is between a Pokémon and a sign.
    const LARGEST = 96;  // How wide a Pokémon from the grass can be
    const BOARD = 17;    // How high a large sign is, without its post
    function place() {
        const room = view.parentElement.getBoundingClientRect(), words = box.getBoundingClientRect();
        const old = data.state === 'old', here = parts(data.installed), there = parts(data.wanted);
        const way = old ? RELEASES.filter(one => older(here, parts(one)) < 0 && older(parts(one), there) < 0) : [];
        const free = words.top - room.top - 8;
        const need = old ? 336 + 24 * way.length : 330;
        let size = 5;
        while (size > 2 && (room.width / size < need || free / size < 128)) size -= 1;
        const [wide, high, floorAt] = [ceil(room.width / size), ceil(room.height / size), floor(free / size)];
        const narrow = wide < 300;
        // In a tall window the ground comes up, so that there is meadow in front of the story
        // and not only sky over it.
        const feet = floorAt - 5 - round(max(0, floorAt - 185) * 0.5), front = feet + 5;
        const horizon = max(round(front * 0.45), front - 138);
        const board = signSize(onSign(data.wanted), true).wide, sign = {left: board >> 1, right: board - (board >> 1) + LANTERN};
        const next = {size, wide, high, floorAt, front, feet, horizon, narrow, old, sign, post: POST, way: [], pan: 0, spare: 0, room, free};
        const who = fromBehind().look || {wide: 74, high: 80};

        const deep = k => round(lerp(horizon, feet, k));  // From the hills to the front
        if (old) {
            const mine = signSize(onSign(data.installed), true).wide, patch = narrow ? 52 : 82;
            // Where there is no room side by side, the signs have long posts, and the Pokémon
            // stands under its own one.
            const tall = mine + who.wide + board + LANTERN + 4 * CLEAR + 40 > wide;
            const own = {x: (mine >> 1) + (narrow ? CLEAR : 8), y: tall ? feet - 5 : deep(0.9), post: tall ? min(who.high + CLEAR, feet - BOARD - 6) : POST};
            const left = tall ? max(CLEAR, min(own.x + 3 + CLEAR, wide - board - LANTERN - who.wide - 3 * CLEAR)) : own.x - (mine >> 1) + mine + CLEAR + 1;
            const edge = left + who.wide, least = edge + CLEAR + sign.left + (narrow ? 0 : 36);
            const most = wide - (tall ? sign.right + CLEAR : patch + (narrow ? 22 : 36));
            const goal = max(least, min(most, tall ? round(wide * 0.72) : least + way.length * 46)), slack = max(0, most - goal);
            const shift = tall ? 0 : round(slack * 0.46);
            own.x += shift;
            next.own = own;
            next.partner = {x: left + (who.wide >> 1) + shift, y: feet};
            next.goal = {x: goal + shift, y: deep(tall ? 0.62 : way.length ? 0.6 : 0.68)};
            if (tall) next.post = 50;  // Whoever looks out of the grass is under it.
            next.patch = {left: next.goal.x + (tall ? 10 : 27), right: next.goal.x + 27 + patch, y: next.goal.y + 5};
            // The more versions lie between, the longer the road is. At most four of them have a
            // sign, the newest one always.
            const from = edge + shift, till = next.goal.x - sign.left, half = 19 + CLEAR;
            const count = min(way.length, 4, floor((till - from) / 44)), swing = way.length / 7;
            next.points = [[-20, feet + 6], [own.x, feet + 2], [next.partner.x, feet - 1]];
            for (let i = 0; i < count; i += 1) {
                const x = round(lerp(from, till, (i + 0.5) / count)), far = i % 2 === 0;
                next.points.push([clamp(x + (count > 2 ? round((chance(i, 23) - 0.5) * 18) : 0), from + half, till - half), deep(count === 1 ? 0.72 : count === 2 ? (far ? 0.56 : 0.86) : (far ? 0.4 - 0.1 * swing : 0.72 + 0.12 * swing) + chance(i, 24) * 0.2)]);
            }
            next.points.push([next.goal.x + 4, next.goal.y + 9], [next.goal.x + 56, next.goal.y - 6], [next.goal.x + 112, deep(0.16)], [next.goal.x + 170, horizon - 4]);
            const roadY = path(next.points);
            for (let i = 0; i < count; i += 1) {
                const x = next.points[3 + i][0];
                next.way.push({word: way[count === 1 ? way.length - 1 : round(i * (way.length - 1) / (count - 1))], x, y: roadY(x) - 8});
            }
        } else {
            const mine = partner.front || who, broad = max(who.wide, mine.wide);
            const tall = broad + LARGEST + board + LANTERN + 4 * CLEAR > wide;
            const middle = max(round(wide * (tall ? 0.66 : narrow ? 0.6 : 0.68)), tall ? broad + 2 * CLEAR + 3 : 0);
            next.goal = {x: middle, y: feet - (tall ? 10 : 19)};
            // Under a long post, there is room for both, and for a jump.
            if (tall) next.post = min(max(who.high, mine.high, 86) + CLEAR, next.goal.y - BOARD - 6);
            next.pan = middle - (wide >> 1);
            next.spare = 34;  // The camera may move this much more, so that both are in the middle.
            next.patch = {left: middle + (tall ? 10 : 26), right: middle + max(wide * 0.5, 110), y: next.goal.y - (tall ? 8 : -5)};
            next.partner = {x: round(max(wide * 0.19, broad / 2 + 5)), y: feet};
            next.points = [[-20, feet + 4], [next.partner.x, feet - 2], [lerp(next.partner.x, middle, 0.5), feet - (tall ? 5 : 14)], [middle - 20, feet - 1], [middle + 34, feet - 6], [middle + 118, deep(0.2)], [middle + 180, horizon - 4]];
        }
        next.roadY = path(next.points);
        next.hide = {x: round((next.patch.left + min(next.patch.right, next.patch.left + 96, wide)) / 2), y: next.patch.y - 1};
        next.tufts = [];
        // Tall grass grows in patches with uneven edges.
        const {left, right, y: middleOf} = next.patch;
        for (let j = 0; j < 7; j += 1) for (let i = 0; i < (right - left) / 9 + 1; i += 1) {
            const x = round(left + i * 9 + (j % 2) * 4.5 + (chance(i, j) - 0.5) * 3), y = middleOf + (j - 3) * 6 + floor(chance(i, j + 9) * 3) - 1;
            const ends = min(1, (x - left + 7) / 26, old ? (right - x + 7) / 26 : 1), room = 21 * Math.sqrt(max(0, ends)) * (0.62 + 0.55 * noise(x * 0.045, j > 3 ? 1 : 0, 25));
            if (abs(y - middleOf) < room && (old || y < feet - 2)) next.tufts.push({x, y, look: floor(chance(i, j + 20) * 3)});
        }
        // In front of the story it grows in both corners, in the dark.
        const all = wide + next.pan + next.spare;
        if (floorAt - feet > 14) for (let y = feet + 22; y < high + 12; y += 6) for (let i = 0; i < all / 9; i += 1) {
            const x = round(i * 9 + chance(i, y) * 7), side = abs(x / all - 0.5) + (noise(x * 0.06, y * 0.09, 27) - 0.5) * 0.3;
            if (side > 0.4 - min(60, y - feet) * 0.001) next.tufts.push({x, y: y + floor(chance(i, y + 1) * 4), look: i % 3, plain: true});
        }
        return next;
    }
    // y of a line through the points, for every x. They go from left to right.
    const path = points => x => {
        const i = clamp(points.findIndex(point => point[0] > x), 1, points.length - 1) || points.length - 1;
        const last = x >= points[points.length - 1][0] ? points.length - 1 : i, [a, b] = [points[last - 1], points[last]];
        return lerp(a[1], b[1], smooth(clamp((x - a[0]) / (b[0] - a[0]))));
    };

    // ---------- The landscape ----------

    function paintLand() {
        const {wide, high, horizon, front, pan, roadY, goal} = land;
        const all = wide + pan + land.spare, {grass, road, hill, far, sky, glow} = tone;
        layers = {};

        // The sky, with the moon or the sun over the place where the road leads. Whoever jumps
        // out of the grass jumps in front of it.
        const air = new Picture(wide, horizon + 14);
        for (let y = 0; y < air.height; y += 1) for (let x = 0; x < wide; x += 1) air.dot(x, y, pick(sky, (y / horizon) ** 1.15 * (sky.length - 0.35) + 0.15, x, y));
        const orb = layers.orb = land.old ? {x: round(wide * (land.narrow ? 0.8 : 0.84)), y: round(clamp(horizon * 0.34, 16, 44)), r: land.narrow ? 8 : 12}
            : {x: goal.x - pan + 68, y: round(clamp(horizon * 0.36, 24, 44)), r: land.narrow ? 12 : 18};
        const halo = ceil(orb.r * 2.6);
        for (let y = -halo; y <= halo; y += 1) for (let x = -halo; x <= halo; x += 1) {
            const away = hypot(x, y), [px, py] = [orb.x + x, orb.y + y];
            if (py < 0) continue;
            if (away <= orb.r + 0.3) {
                const mare = tone.night && [[-0.35, -0.3, 0.24], [0.28, 0.12, 0.3], [-0.3, 0.42, 0.17], [0.3, -0.52, 0.13]].some(([cx, cy, size]) => hypot(x / orb.r - cx, y / orb.r - cy) < size);
                air.dot(px, py, tone.orb[mare || away > orb.r - 1.4 && x < 3 && y > -3 ? 1 : 0]);
            } else if (dither(px, py) + 0.5 < 0.7 - (away - orb.r) / (orb.r * 2.2)) air.dot(px, py, tone.orb[2]);
        }
        layers.sky = air.done();
        layers.stars = !tone.night ? [] : Array.from({length: round(wide * horizon / 420)}, (_, i) => ({
            x: floor(chance(i, 1) * wide), y: floor(chance(i, 2) ** 1.4 * horizon * 0.72), large: i % 11 === 0, i,
        })).filter(star => hypot(star.x - orb.x, star.y - orb.y) > orb.r * 2.2);
        // The clouds start where they don't hide it.
        layers.clouds = [[-0.04, 0.06, 0.8], [0.22, 0.3, 0.45], [land.old ? 0.46 : (orb.x + orb.r + 6) / wide, 0.1, 1], [0.98, 0.42, 0.7]].slice(0, land.narrow ? 3 : 4).map(([from, down, size], i) => ({
            picture: cloud(round(size * (land.narrow ? 62 : 90)), i + 5), from: round(from * wide), y: round(horizon * down), pace: 1 + (i % 2),
        }));

        // Mountains far away, with a lit side and a dark one
        const low = x => 0.35 + 0.65 * smooth(clamp((abs(x - orb.x) - orb.r) / (orb.r * 6)));  // They leave the moon free.
        const ridge = x => horizon - 6 - round((noise(x * 0.021, 0, 41) ** 1.3 * horizon * 0.5 + noise(x * 0.075, 0, 42) * horizon * 0.12) * low(x) + noise(x * 0.31, 0, 43) * 3);
        const peaks = new Picture(wide + ceil((pan + land.spare) * 0.12), horizon + 14);
        for (let x = 0; x < peaks.width; x += 1) {
            const top = ridge(x);
            for (let y = top; y < peaks.height; y += 1) {
                const at = x - (y - top) * 0.55, rise = ridge(floor(at) - 2) - ridge(floor(at) + 2);
                peaks.dot(x, y, pick(far, (rise < 0 ? 2 : 1.1) - (y - top) / horizon * 0.9 + (y === top ? 0.8 : 0) + noise(x * 0.2, y * 0.2, 7) * 0.5, x, y));
            }
        }
        layers.far = peaks.done();

        // Two rows of hills with woods on them
        const slopes = new Picture(wide + ceil((pan + land.spare) * 0.4), horizon + 22);
        [[0.013, 0.3, 11, 0], [0.019, 0.17, 5, 1]].forEach(([size, tall, base, row]) => {
            const crest = x => horizon - base + 6 - round(noise(x * size, 0, 51 + row) * horizon * tall + noise(x * size * 4, 0, 53) * 3);
            for (let i = 0; i < slopes.width / 5; i += 1) {
                const x = floor(i * 5 + chance(i, 60 + row) * 4);
                if (noise(x * 0.03, 0, 61 + row) < 0.46) continue;
                pine(slopes, x, crest(x) + 1, floor(5 + chance(i, 62) * 6 + row * 3), row ? tone.leaf.slice(0, 3) : [hill[0], hill[0], hill[1]], i);
            }
            for (let x = 0; x < slopes.width; x += 1) {
                const top = crest(x), lit = crest(x - 3) - crest(x + 3) < 0 ? 0.5 : 0;
                for (let y = top; y < slopes.height; y += 1) {
                    const colors = row ? [hill[0], hill[1], hill[2], grass[2]] : hill;
                    slopes.dot(x, y, pick(colors, (row ? 1.4 : 1.2) + lit + (y === top ? 0.9 : 0) - (y - top) * 0.07 + noise(x * 0.09, y * 0.18, 8) * 0.7, x, y));
                }
            }
        });
        layers.hills = slopes.done();

        // The meadow, from the horizon to under the dialogue box, and the same one in more light
        const ground = new Picture(all, high), bright = ground.twin = new Picture(all, high), lush = [...grass, glow[1], glow[2]];
        const light = (x, y) => (tone.night ? max(0, 1.2 - hypot((x - goal.x - 26) / 88, (y - goal.y - 3) / 32)) : 0);
        for (let x = 0; x < all; x += 1) {
            const top = horizon + 3 - round(noise(x * 0.02, 0, 71) * 7);
            for (let y = top; y < high; y += 1) {
                const depth = (y - horizon) / (front - horizon);
                const value = 3.3 - depth * 1.2 - max(0, y - front) * 0.03 + (noise(x * 0.028, y * 0.1, 72) - 0.5) * 2.1 + (noise(x * 0.11, y * 0.35, 73) - 0.5) * 0.5;
                const near = light(x, y), here = near ? lerp(value, max(value, 4.6), min(1, near)) + near * 1.7 : min(4.9, value);
                ground.dot(x, y, pick(lush, here, x, y, 0.6), pick(lush, min(6.9, here + 1.3), x, y, 0.6));
            }
        }
        // The road gets narrower towards the hills.
        const trail = new Float32Array(all * high).fill(9);
        for (let x = -24; x < all + 24; x += 0.5) {
            const y = roadY(x), depth = clamp((y - horizon) / (front - horizon), 0, 1.1), [rx, ry] = [lerp(4, 17, depth), lerp(1, 8, depth)];
            if (y < horizon + 1) continue;
            for (let j = floor(y - ry * 1.4); j <= y + ry * 1.4; j += 1) for (let i = floor(x - rx * 1.4); i <= x + rx * 1.4; i += 1) {
                if (i < 0 || j < 0 || i >= all || j >= high) continue;
                const away = hypot((i - x) / rx, (j - y) / ry);
                if (away < trail[j * all + i]) trail[j * all + i] = away;
            }
        }
        for (let y = 0; y < high; y += 1) for (let x = 0; x < all; x += 1) {
            const away = trail[y * all + x] + (noise(x * 0.22, y * 0.4, 81) - 0.5) * 0.34;
            if (away > 1) continue;
            const near = light(x, y);
            const value = 2.75 - away * 1.1 + (noise(x * 0.07, y * 0.3, 82) - 0.5) * 1.3 + near * 0.9;
            ground.dot(x, y, away > 0.88 ? road[0] : pick(road, value, x, y), away > 0.88 ? road[1] : pick(road, value + 0.9, x, y));
            if (away < 0.8 && chance(x + y * 311, 83) > 0.992) { ground.dot(x, y, road[0]); ground.dot(x + 1, y, road[0]); ground.dot(x, y - 1, road[3]); }
        }
        const onRoad = (x, y, room = 1.25) => x >= 0 && y >= 0 && x < all && y < high && trail[y * all + x] < room;
        // Ledges to jump down, as on every route
        for (const [from, to, k, salt] of [[-6, 0.24, 0.3, 1], [0.36, 0.56, 0.2, 2], [0.8, 1.02, 0.44, 3]]) {
            const [left, right] = [round(from * all), round(to * all)], tall = land.size > 2 ? 5 : 6;
            for (let x = left; x < right; x += 1) {
                const y = round(lerp(horizon, front, k) + noise(x * 0.03, 0, 85 + salt) * 7), end = min(x - left, right - 1 - x);
                if (onRoad(x, y, 1.9) || onRoad(x, y + tall, 1.9) || abs(x - goal.x - 50) < 86 && y > goal.y - 40) continue;
                const down = min(tall, end + 1);
                ground.dot(x, y - 1, lush[5]); ground.dot(x, y, grass[4]);
                for (let j = 1; j <= down; j += 1) ground.dot(x, y + j, j === 1 ? tone.leaf[2] : j === down ? tone.leaf[0] : tone.leaf[chance(x >> 1, 86) > 0.6 ? 0 : 1]);
                if (dither(x, y) > -0.2) ground.dot(x, y + down + 1, grass[0]);
                if (dither(x, y) > 0.1) ground.dot(x, y + down + 2, grass[0]);
            }
        }
        // Small plants beside the road
        for (let i = 0; i < all * (high - horizon) / 110; i += 1) {
            const x = floor(chance(i, 91) * all), y = floor(horizon + 8 + chance(i, 92) ** 0.9 * (high - horizon - 8));
            if (onRoad(x, y)) continue;
            const deep = clamp((y - horizon) / (front - horizon));
            if (noise(x * 0.05, y * 0.12, 94) > 0.7 && deep > 0.25) {  // Flowers stand together.
                const color = tone.flower[noise(x * 0.03, y * 0.05, 93) > 0.5 ? 1 : 0];
                ground.dot(x, y + 1, tone.blade[1]); ground.dot(x - 1, y, color); ground.dot(x + 1, y, color); ground.dot(x, y - 1, color); ground.dot(x, y, tone.lamp[1]);
            } else if (deep > 0.3) {
                const color = tone.blade[light(x, y) > 0.3 ? 3 : 2];
                [[-2, -1], [-1, 0], [0, -2], [0, -1], [0, 0], [1, 0], [2, -1]].forEach(([dx, dy]) => ground.dot(x + dx, y + dy, dy < -1 ? tone.blade[3] : color));
            } else { ground.dot(x, y, grass[1]); ground.dot(x + 1, y - 1, grass[1]); }
        }
        // Woods at the back, in groups, a few trees in the meadow, and a large one on each side
        const woods = [];
        for (let i = 0; i < all / 7; i += 1) {
            const x = floor(i * 7 + chance(i, 95) * 7), y = horizon + 3 + floor(chance(i, 96) * 8);
            if (noise(x * 0.022, 0, 97) < 0.44 || abs(x - goal.x - 150) < 30 || !land.old && abs(x - goal.x - 62) < 26 || onRoad(x, y, 2)) continue;
            woods.push({x, y, pine: chance(i, 98) > 0.5, size: chance(i, 99), i});
        }
        for (const [k, deep, size] of land.old ? [[0.3, 0.17, 0.9], [0.55, 0.12, 0.6]] : [[0.12, 0.2, 1], [0.5, 0.13, 0.5]]) {
            const [x, y] = [round(k * all), round(lerp(horizon, front, deep))];
            if (!onRoad(x, y, 2) && !land.narrow) woods.push({x, y, size, i: x});
        }
        if (!land.narrow) woods.push({x: 7, y: horizon + 21, large: 17, i: 3}, {x: all - 8, y: horizon + 17, large: 14, i: 4});
        for (const {x, y, pine: slim, size, large, i} of woods.sort((a, b) => a.y - b.y)) {
            if (slim) pine(ground, x, y, floor(12 + size * 10), tone.leaf.slice(0, 4), i);
            else tree(ground, x, y, large || floor(5 + size * 4), i);
        }

        for (const one of land.way) sign(ground, one.x, one.y, one.word, false);
        if (land.own) {  // The Pokémon can stand behind this one.
            const {x, y, post} = land.own, word = onSign(data.installed), picture = new Picture(signSize(word, true).wide + 4, post + BOARD + 8);
            sign(picture, picture.width >> 1, picture.height - 4, word, true, false, post);
            layers.own = {picture: picture.done(), x: x - (picture.width >> 1), y: y - picture.height + 4};
        }
        sign(ground, goal.x, goal.y, onSign(data.wanted), true, true, land.post);
        layers.ground = ground.done();
        layers.bright = bright.done();
        drawTufts();
        for (let i = 0; i < 16; i += 1) balls[i] = ball(i);
        for (const tuft of land.tufts) tuft.lit = tuft.plain ? (tone.night ? -1 : 0) : !tone.night || light(tuft.x, tuft.y) + (chance(tuft.x, tuft.y) - 0.5) * 0.7 > 0.3 ? 1 : 0;
    }

    // ---------- One picture ----------

    // Black in dark grass, a silhouette would look like a hole. So the moon, which is at the
    // upper right, lights its edge.
    function silhouette(look) {
        const {cut, wide, high} = look, [body, edge, dim] = tone.shape.css;
        if (look.lit === body) return look.shape;
        // Only what still has something of itself on all these sides
        const inside = (color, sides) => {
            const target = canvas(wide, high), g = target.getContext('2d');
            g.drawImage(cut, 0, 0);
            g.globalCompositeOperation = 'source-in';
            g.fillStyle = color;
            g.fillRect(0, 0, wide, high);
            g.globalCompositeOperation = 'destination-in';
            for (const [x, y] of sides) g.drawImage(cut, x, y);
            g.globalCompositeOperation = 'source-over';
            return target;
        };
        const shape = inside(edge, []), g = shape.getContext('2d');
        g.drawImage(inside(dim, [[0, 1], [-1, 0]]), 0, 0);
        g.drawImage(inside(body, [[0, 1], [-1, 0], [0, -1], [1, 0]]), 0, 0);
        return Object.assign(look, {lit: body, shape}).shape;
    }

    // A Pokémon with its feet at x, y. `lift` is how high it jumps, `low` how far it bends its
    // knees, `sink` how much of it is still in the ground, and `shade` makes it a silhouette.
    function stand({look, x, y, lift = 0, low = 0, sink = 0, flip = false, shade = false, shadow = true}, cam) {
        if (!look) return;
        let {cut, wide, high} = look;
        const left = round(x - wide / 2) - cam;
        if (shadow) {
            const half = max(5, round(wide * 0.36) - floor(lift / 5));
            pen.fillStyle = tone.shade.css[0];
            pen.globalAlpha = 0.34;
            for (let j = -2; j <= 2; j += 1) { const long = round(half * Math.sqrt(1 - (j / 2.6) ** 2)); pen.fillRect(round(x) - cam - long, y + j - 1, 2 * long, 1); }
            pen.globalAlpha = 1;
        }
        if (shade) cut = silhouette(look);
        pen.save();
        if (sink > 0) { pen.beginPath(); pen.rect(left - 2, 0, wide + 4, y); pen.clip(); }
        if (flip) { pen.translate(2 * left + wide, 0); pen.scale(-1, 1); }
        // Breathing moves the upper part down over the lower one.
        const top = y - high - lift + sink, waist = round(high * 0.62);
        if (low) {
            pen.drawImage(cut, 0, waist, wide, high - waist, left, top + waist, wide, high - waist);
            pen.drawImage(cut, 0, 0, wide, waist, left, top + low, wide, waist);
        } else pen.drawImage(cut, left, top);
        pen.restore();
    }

    const eyes = (x, y, shut) => {  // Of somebody without a picture
        const [body, edge, dim] = tone.shape.css;
        [6, 9, 11, 12, 13, 13, 14].forEach((half, i, all) => {
            const top = y - 24 + i * 2, tall = i === 6 ? 14 : 2, over = all[i - 1] || 0;
            pen.fillStyle = dim; pen.fillRect(x - half, top, 1, tall);
            pen.fillStyle = body; pen.fillRect(x - half + 1, top, 2 * half - 2, tall);
            pen.fillStyle = edge; pen.fillRect(x + half - 1, top, 1, tall);
            for (const from of [x - half, x + over]) pen.fillRect(from, top, half - over, 1);
        });
        pen.fillStyle = tone.ball.css[3];
        for (const side of [-7, 3]) pen.fillRect(x + side, y - (shut ? 15 : 17), 4, shut ? 1 : 5);
        if (shut) return;
        pen.fillStyle = tone.shade.css[0];
        for (const side of [-7, 3]) pen.fillRect(x + side, y - 15, 2, 2);  // They look at the sign.
    };

    // The wind goes through the grass, and `shake` is what moves at the hiding place.
    function bendOf(tuft, t, shake) {
        const wind = calm.matches ? 0 : sin(t / 900 - tuft.x * 0.045 + tuft.y * 0.05);
        const near = max(0, 1 - hypot((tuft.x - land.hide.x) / 32, (tuft.y - land.hide.y) / 20));
        const hit = near > 0.12 && shake ? round(shake * (0.6 + near) * (floor(t / 84 + tuft.look) % 2 ? 1 : -1)) : 0;
        return clamp(hit || (wind > 0.72 ? 1 : 0), -BEND, BEND);
    }

    // The jump wakes the whole meadow: a ring of light runs over it, and what sleeps in the
    // grass flies up behind it, fireflies at night and dandelion seeds by day.
    const RING = 1500, SLANT = 0.5;  // Seen from the side, a ring on the ground is half as high.
    const reach = age => (land.wide + 60) * (1 - (1 - clamp(age / RING)) ** 2);
    const farOff = (x, y) => hypot(x - land.hide.x, (y - land.hide.y) / SLANT);
    function ring(age, cam) {
        const outer = reach(age), inner = outer - 20 - outer * 0.12, {hide, horizon, high} = land;
        for (let y = horizon - 4; y < high; y += 1) {
            const up = abs(y - hide.y) / SLANT;
            if (up >= outer) continue;
            const to = round(Math.sqrt(outer * outer - up * up)) + (y & 1) * 2, from = up < inner ? round(Math.sqrt(inner * inner - up * up)) - (y & 1) * 2 : 0;
            for (const x of from > 0 ? [hide.x - to, hide.x + from] : [hide.x - to]) {
                const left = max(cam, x), right = min(cam + land.wide, x + (from > 0 ? to - from : 2 * to));
                if (right > left) pen.drawImage(layers.bright, left, y, right - left, 1, left - cam, y, right - left, 1);
            }
        }
    }
    function mote(x, y, faint, cam) {
        const {goal} = land;
        const board = y - goal.y + land.post;
        if (abs(x + cam - goal.x) < 26 && board < 4 && board > -22) return;  // Not over the words
        if ([...land.way, land.own].some(one => one && abs(x + (one === land.own ? 0 : cam) - one.x) < 26 && y - one.y + (one.post || 14) < 6 && y - one.y + (one.post || 14) > -20)) return;
        if (tone.night) {
            pen.fillStyle = tone.fly.css[faint ? 1 : 0];
            pen.fillRect(x, y, 1, 1);
            if (!faint) { pen.fillStyle = tone.fly.css[2]; pen.fillRect(x - 1, y, 1, 1); pen.fillRect(x + 1, y, 1, 1); pen.fillRect(x, y - 1, 1, 1); pen.fillRect(x, y + 1, 1, 1); }
            return;
        }
        pen.fillStyle = tone.fly.css[1]; pen.fillRect(x, y + 1, 1, 2);
        pen.fillStyle = tone.fly.css[0]; pen.fillRect(x - 1, y, 3, 1); pen.fillRect(x - 1, y - 1, 1, 1); pen.fillRect(x + 1, y - 1, 1, 1);
    }
    function swarm(age, cam) {
        const count = round(land.wide * 0.2);
        for (let i = 0; i < count; i += 1) {
            const x = land.pan + chance(i, 161) * land.wide, y = lerp(land.horizon + 8, land.front + 4, chance(i, 162) ** 0.8), away = farOff(x, y) / (land.wide + 60);
            if (away >= 1) continue;
            const own = age - RING * (1 - Math.sqrt(1 - away)), life = 2400 + chance(i, 163) * 3200;
            if (own < 0 || own > life) continue;
            const s = own / 1000, up = (12 + chance(i, 164) * 17) * (s - 0.35 * (1 - Math.exp(-s * 3)));
            const blink = tone.night && (floor(own / 260) + i) % 5 === 0 || own > life - 500 || own < 90;
            mote(round(x + sin(s * 1.7 + i) * 4 * min(1, s)) - cam, round(y - 3 - up), blink, cam);
        }
    }

    // The part of the picture that shows. From near by, each dot is one step larger.
    function aim(near) {
        const {room, free, feet} = land, size = land.size + (near ? 1 : 0), wide = ceil(room.width / size), high = ceil(room.height / size);
        if (view.width !== wide || view.height !== high) {
            Object.assign(view, {width: wide, height: high});
            Object.assign(view.style, {width: `${wide * size}px`, height: `${high * size}px`});
        }
        if (!near) return {left: 0, top: 0};
        const all = floor(free / size), at = all - 5 - round(max(0, all - 150) * 0.5);
        return {left: (land.wide - wide) >> 1, top: clamp(feet - at, 0, land.high - high)};
    }

    // `scene` says who is where: {cam, near, partner, prize, peek, shake, bits, sparks}
    function draw(t, scene) {
        const {left, top} = aim(scene.near);
        const {wide, horizon} = land, cam = round(scene.cam || 0), {night} = tone, still = calm.matches;
        const step = still ? 0 : floor(t / 2000);
        pen.imageSmoothingEnabled = false;
        pen.setTransform(1, 0, 0, 1, 0, 0);
        pen.clearRect(0, 0, view.width, view.height);
        // What is far away moves less when the camera comes closer. The moon stays whole over the woods.
        pen.translate(-round((wide - view.width) * layers.orb.x / wide), -max(0, min(round(top * 0.8), layers.orb.y - layers.orb.r - 4)));
        pen.drawImage(layers.sky, 0, 0);
        for (const {x, y, large, i} of layers.stars) {
            const dim = (i + step) % 7 === 0;
            pen.fillStyle = tone.star.css[dim ? 1 : 0];
            pen.globalAlpha = large ? 1 : 0.75;
            pen.fillRect(x, y, 1, 1);
            if (large && !dim) { pen.fillStyle = tone.star.css[1]; pen.fillRect(x - 1, y, 1, 1); pen.fillRect(x + 1, y, 1, 1); pen.fillRect(x, y - 1, 1, 1); pen.fillRect(x, y + 1, 1, 1); }
        }
        pen.globalAlpha = 1;
        for (const {picture, from, y, pace} of layers.clouds) {
            const room = wide + picture.width, drift = still ? 0 : floor(t / 1000 * pace / 2);
            pen.drawImage(picture, (from + picture.width + drift) % room - picture.width - round(cam * 0.05), y);
        }
        pen.setTransform(1, 0, 0, 1, -left, -top);
        pen.drawImage(layers.far, -round(cam * 0.12), round(top * 0.5));
        pen.drawImage(layers.hills, -round(cam * 0.4), round(top * 0.45));
        pen.drawImage(layers.ground, -cam, 0);
        const since = woken === null || still ? Infinity : t - woken;
        if (since < RING) ring(since, cam);

        const front = since < RING + 200 ? reach(since) : -1;
        const things = land.tufts.map(tuft => ({y: tuft.y, draw: () => {
            const behind = front < 0 ? -1 : front - farOff(tuft.x, tuft.y), lit = behind > 0 && behind < 60;
            const bend = lit ? (tuft.x < land.hide.x ? -2 : 2) : bendOf(tuft, t, scene.shake || 0);
            pen.drawImage(tufts[min(3, tuft.lit + (lit ? 2 : 1))][tuft.look][bend + BEND], tuft.x - (WIDE >> 1) - cam, tuft.y - HIGH + 1);
        }}));
        if (land.own) things.push({y: land.own.y, draw: () => pen.drawImage(layers.own.picture, layers.own.x, layers.own.y)});
        for (const who of [scene.partner, scene.prize, scene.peek]) if (who) {
            things.push({y: who.order || who.y, draw: () => (who.eyes ? eyes(who.x - cam, who.y - who.up, who.shut) : stand(who, cam))});
        }
        // What flies is behind the two, or it would look like a stain on them.
        const crumbs = bits => { for (const [x, y, long, tall, color] of bits || []) { pen.fillStyle = color; pen.fillRect(round(x) - cam, round(y), long, tall); } };
        things.push({y: land.feet - 2, draw: () => { crumbs(scene.leaves); if (since < 8000) swarm(since, cam); }});
        things.sort((a, b) => a.y - b.y).forEach(thing => thing.draw());

        crumbs(scene.bits);
        for (const [x, y, arm] of scene.sparks || []) {
            pen.fillStyle = tone.spark.css[1]; pen.fillRect(round(x) - cam - arm, round(y), 2 * arm + 1, 1); pen.fillRect(round(x) - cam, round(y) - arm, 1, 2 * arm + 1);
            pen.fillStyle = tone.spark.css[0]; pen.fillRect(round(x) - cam - (arm > 1), round(y) - (arm > 1), arm > 1 ? 3 : 1, arm > 1 ? 3 : 1);
        }
        if (still) return;
        for (let i = 0; i < (land.narrow ? 4 : 7); i += 1) {  // A few are always there.
            const all = wide + land.pan, at = t / 420 + i * 7, glow = (floor(t / 700) + i * 3) % 8, high = lerp(horizon + 16, land.feet - 1, chance(i, 112));
            if (!night) mote((round(chance(i, 111) * all + t / 170) % (all + 8)) - 4 - cam, round(high * 0.8 + sin(at * 0.4 + i) * 5), false, cam);
            else if (glow < 5) mote(round((chance(i, 111) * 0.94 + 0.03) * all + sin(at * 0.35) * 9 + sin(at * 0.13) * 6) - cam, round(high + sin(at * 0.27 + i) * 5), glow === 0 || glow === 4, cam);
        }
    }

    // ---------- Who is where ----------

    let clock = 0;         // For the wind, the clouds and the breath. It stops while nobody looks.
    let show = null;       // The walk to the grass, while it lasts: {time, steps, reveal}
    let arrived = false;   // The main Pokémon is at the sign.
    let woken = null;      // When the meadow woke
    let cheer = -1e4;      // When it last jumped for joy

    const breath = shift => (calm.matches || floor(clock / 1600 + shift) % 2 === 0 ? 0 : 1);
    const jump = (time, long, high) => (time < 0 || time > long ? 0 : round(4 * high * (time / long) * (1 - time / long)));
    const looks = who => (hidden() || !(who.back || who.front) ? balls[0] : null);

    const lookOf = who => looks(who) || who.front || who.back || {wide: 50, high: 50};
    const fromBehind = () => {
        const look = looks(partner);
        return look ? {look} : partner.back ? {look: partner.back} : {look: partner.front, flip: true};
    };
    const fromFront = () => ({look: looks(partner) || partner.front || partner.back, flip: !looks(partner) && !!partner.front});

    // Under a sign with a long post there is room, right beside the post.
    const beside = ({high}) => {
        const {sign, post, goal, feet} = land;
        return post > POST && feet - high - CLEAR >= goal.y - post ? {left: 2 + CLEAR, right: 3 + CLEAR} : {left: sign.left + CLEAR, right: sign.right + CLEAR};
    };
    // Where somebody of this size looks out of the grass: beside the sign, and in the window
    const hides = (look, cam) => clamp(land.hide.x, land.goal.x + beside(look).right + (look.wide >> 1), cam + land.wide - (look.wide >> 1) - 4);
    // Where the two stand at the end, on both sides of the sign, how far the camera goes on
    // from there, so that they are in the middle of the window, and whether it can come closer
    function ends() {
        const {goal, feet, sign, wide, pan, spare, size, room, free} = land;
        const mine = lookOf(partner), back = fromBehind().look || mine, other = prize && lookOf(prize);
        let left = goal.x - beside(mine).left - mine.wide, right = goal.x + (other ? beside(other).right + other.wide : sign.right);
        const over = max(0, right - left - wide + 4);  // Two giants in a small window
        left += over >> 1;
        right -= (over + 1) >> 1;
        const close = [room.width, free].map(length => floor(length / (size + 1)));
        const tall = max(mine.high, other ? other.high : 0, feet - goal.y + land.post + BOARD);
        return {
            partner: {x: left + (mine.wide >> 1), y: feet},
            waits: {x: goal.x - beside(back).left - ((back.wide + 1) >> 1), y: feet},
            prize: other && {x: right - ((other.wide + 1) >> 1), y: feet - 1},
            shift: round(clamp((left + right) / 2 - goal.x, -pan, spare)),
            near: right - left + 2 * CLEAR + 4 <= close[0] && tall + 28 <= close[1],
        };
    }

    // Now and then somebody looks out of the grass.
    const PEEK = 9500;
    const shapes = [];
    function peeking() {
        const turn = floor(clock / PEEK), time = clock % PEEK, {hide} = land;
        const still = calm.matches, up = still ? 1 : clamp(floor((time - 1700) / 60) / 5) * clamp(floor((4600 - time) / 60) / 5);
        const shake = still ? 0 : time > 800 && time < 1900 ? 1.6 : time > 4200 && time < 5000 ? 1 : 0;
        const id = SHAPES[(turn + shapes.start) % SHAPES.length];
        if (!shapes[id]) { shapes[id] = {}; sprite(`../user_files/sprites/front_default/${id}.png`).then(look => { shapes[id].look = look; if (calm.matches) paint(); }); }
        const look = !hidden() && shapes[id].look;
        if (!up) return {shake};
        if (!look) return {shake, peek: {eyes: true, x: hide.x, y: hide.y, up: round(lerp(-14, 0, up)), shut: !still && time % 1500 > 1360}};
        return {shake, peek: {look, x: hides(look, arrived ? land.pan : 0), y: hide.y, sink: round(look.high * lerp(1, 0.08, up)), flip: !still && time > 3100, shade: true, shadow: false}};
    }
    shapes.start = floor(Math.random() * SHAPES.length);

    const shown = () => Boolean(prize && (prize.front || prize.missing));
    function scene() {
        if (show) return playing();
        const happy = calm.matches ? 0 : jump(clock - cheer, 300, 7) + jump(clock - cheer - 320, 300, 5);
        if (data.state === 'opened') {
            const at = ends();
            return {
                cam: land.pan + at.shift, near: at.near,
                partner: {...fromFront(), ...at.partner, low: breath(0)},
                prize: prize && {look: lookOf(prize), ...at.prize, low: breath(0.5)},
                sparks: prize && prize.shiny && !calm.matches ? twinkle(clock % 9000 - 6000, at.prize, 2) : [],
            };
        }
        const at = arrived ? ends().waits : land.partner;
        return {cam: arrived ? land.pan : 0, partner: {...fromBehind(), ...at, low: happy ? 0 : breath(0), lift: happy}, ...peeking()};
    }

    // Stars on a shiny Pokémon
    function twinkle(time, {x, y}, count) {
        const {wide, high} = lookOf(prize), all = [];
        for (let i = 0; i < count; i += 1) {
            const own = time - i * 170;
            if (own < 0 || own > 480) continue;
            all.push([x + (chance(i, 121) - 0.5) * wide * 1.05, y - high * (0.2 + chance(i, 122) * 0.85), [1, 2, 4, 3, 2, 1][floor(own / 80)] || 1]);
        }
        return all;
    }

    const STEP = 290, STRIDE = 18;  // One hop of the walk, in ms and in pixels
    const BEATS = 1240, RISE = 520, LAND = 1080, OVER = LAND + 1500;  // Of the jump, in ms
    function playing() {
        const {time, steps, reveal} = show, {hide, feet} = land, at = ends(), {css} = tone.leaves;
        const walk = steps * STEP, from = show.from, rolls = looks(partner), bits = [], leaves = [];
        // Each step is a hop: the feet rest on the ground, and only in the air it gets on.
        const gone = clamp((time - 120) / STEP, 0, steps), step = floor(gone), going = gone > 0 && gone < steps;
        const air = clamp((gone - step - 0.26) / 0.74), k = !steps ? 1 : (step + (rolls ? gone - step : air)) / steps;
        const x = round(lerp(from.x, at.waits.x, k)), y = round(lerp(land.roadY(x) + 2, feet, clamp(k * 4 - 3)));
        const cam = (show.pan ? land.pan * smooth(clamp((time - 200) / (walk + 100))) : land.pan) + (reveal ? at.shift * smooth(clamp((time - reveal) / LAND)) : 0);
        const mine = {
            ...(rolls ? {look: balls[((floor((x - from.x) / 4.7) % 16) + 16) % 16]} : fromBehind()), x, y,
            lift: going && !rolls ? round(20 * air * (1 - air)) : 0, low: going && !rolls && !air && step ? 1 : 0,
        };
        for (let i = 1; i <= steps; i += 1) {  // Dust where the feet land
            const age = time - 120 - i * STEP, there = lerp(from.x, at.waits.x, i / steps);
            if (age > 0 && age < 380) for (const side of [-1, 1]) bits.push([there + side * (9 + age / 45), land.roadY(there) - age / 130, age < 200 ? 2 : 1, 1, tone.road.css[3]]);
        }

        // The grass shakes twice, and then somebody jumps out of it.
        const after = time - 120 - walk, beat = after % BEATS;
        let shake = 0;
        const leaf = (i, age, power) => {
            if (age < 0 || age > 1100) return;
            const side = (chance(i, 141) - 0.5) * 2, up = 26 + chance(i, 142) * 34 * power, s = age / 1000;
            const px = hide.x + side * (14 + 46 * s * power) + sin(age / 110 + i) * 2, py = hide.y - 8 - up * s * 2.1 + 62 * s * s;
            if (py < hide.y + 8) { const flat = (floor(age / 160) + i) % 2; leaves.push([px, py, flat ? 3 : 2, flat ? 1 : 2, css[i % 3]]); }
        };
        let duck;
        if (after > 0 && !reveal) {
            shake = beat < 400 ? 2.2 : beat > 600 && beat < 1060 ? 3 : 0;
            for (let i = 0; i < 16; i += 1) leaf(i + floor(after / BEATS) * 20, beat - (i < 5 ? 40 + i * 30 : 620 + i * 14), 0.55);
            // The second time, the top of its head shows.
            const look = shown() && lookOf(prize), up = min(floor((beat - 620) / 45), floor((1060 - beat) / 45), 4) / 4;
            if (look && up > 0) duck = {look, x: hides(look, land.pan), y: hide.y, sink: round(look.high * lerp(1, 0.22, up)), shade: true, shadow: false};
        }
        let other = null, sparks = [], near = false;
        if (reveal) {
            const since = time - reveal, look = lookOf(prize), {high} = look;
            near = since >= LAND && at.near;  // It lands, and the camera is close to the two.
            for (let i = 0; i < 22; i += 1) leaf(i + 100, since, 1.25);
            shake = since < 300 ? 3 : since < 600 ? 1 : 0;
            const over = clamp((since - 110) / (LAND - 110)), fall = clamp((since - RISE) / (LAND - RISE));
            const top = clamp(hide.y - high - 6, 40, 120);  // It jumps as high as the sky lets it.
            const height = since < RISE ? lerp(-high, top, 1 - (1 - since / RISE) ** 2) : top * (1 - fall * fall);
            const joy = jump(since - LAND - 560, 320, 9) + jump(since - LAND - 920, 320, 9);
            other = {
                look, x: round(lerp(hides(look, land.pan), at.prize.x, over)), y: round(lerp(hide.y, at.prize.y, over)), order: height > 20 || since > RISE ? at.prize.y : hide.y,
                sink: height < 0 ? round(-height) : 0, lift: height > 0 ? round(height) + joy : joy, low: since > LAND && since < LAND + 110 ? 3 : 0, shadow: since > 240,
            };
            if (looks(prize)) other.look = since < LAND ? balls[(16 - floor(since / 45) % 16) % 16] : look;
            if (since > 90) Object.assign(mine, fromFront(), {x: round(lerp(at.waits.x, at.partner.x, clamp((since - 90) / 240))), lift: jump(since - 90, 240, 5) + joy});
            for (let i = 0; i < 10; i += 1) {
                const age = since - LAND, side = i % 2 ? 1 : -1;
                if (age > 0 && age < 420) bits.push([at.prize.x + side * (look.wide * 0.3 + age / 26 + chance(i, 151) * 8), at.prize.y - age / 90 - chance(i, 152) * 3, age < 220 ? 2 : 1, 1, tone.road.css[3]]);
            }
            if (prize.shiny) sparks = twinkle(since - LAND - 60, at.prize, 9);
        }
        const {peeper} = show;
        if (peeper && time < 240) duck = peeper.eyes ? {...peeper, up: peeper.up - floor(time / 60) * 4} : {...peeper, sink: round(lerp(peeper.sink, peeper.look.high, floor(time / 48) / 5))};
        return {cam, near, partner: mine, prize: other, peek: duck, shake, leaves, bits, sparks};
    }

    // ---------- The clock ----------

    let last = 0;
    function paint() { if (land && data) draw(clock, scene()); }
    function tick(now) {
        requestAnimationFrame(tick);
        if (!land || calm.matches || document.hidden || now - last < (show ? SHOW : REST) - 4) return;
        const gone = min(120, now - last);
        last = now;
        clock += gone;
        if (show) {
            const there = 120 + show.steps * STEP;
            show.time += gone;
            if (!show.reveal && show.time > there + BEATS - 80 && shown()) { show.reveal = show.time; woken = clock; }
            if (show.reveal && show.time - show.reveal >= LAND) tellWho();
            if (show.hurry) skip();
            else if (show.reveal && show.time - show.reveal > OVER) finish();
            else if (show.refused && !prize && show.time > there) refuse();
        }
        paint();
    }

    // ---------- The dialogue box ----------

    const line = $('line'), detail = $('detail');
    let awake = 0;  // The button works from this moment on.
    function say(first, second = '', refused = false) {
        line.replaceChildren(...[first].flat());
        detail.replaceChildren(...[second].flat());
        detail.classList.toggle('refused', refused);
    }
    const element = (name, className, text) => Object.assign(document.createElement(name), {className, textContent: text});
    function tellWho() {
        if (show) { if (show.told) return; show.told = true; }
        const {name, level, shiny, types = []} = prize.data;
        const who = element('span', shiny ? 'px-shiny' : '', name);
        const kinds = types.map(type => {
            const kind = element('span', 'px-type', type);
            kind.style.setProperty('--type', `var(--type-${type.toLowerCase()})`);
            return kind;
        });
        const signs = element('span', 'types', '');
        signs.append(...kinds);
        say([...(shiny ? [element('span', 'sr-only', 'Shiny ')] : []), who, ' joined you.'], [element('span', 'level', `Lv ${level}`), signs]);
        offer('Show in PC');
        leave.textContent = 'Close';
    }
    // The button works again, but not for the press that hurried the opening.
    function offer(what) {
        awake = performance.now() + 500;
        act.textContent = what;
        act.removeAttribute('aria-disabled');
        document.body.classList.remove('busy');
        box.style.minHeight = '';
    }
    function describe() {
        const {installed, wanted, state} = data, who = data.partner.name;
        const goal = onSign(wanted);
        view.setAttribute('aria-label', state === 'opened' ? `${who} and ${prize.data.name} stand at a sign that says ${goal}.`
            : state === 'ready' ? `${who} stands on a road. It leads to a sign that says ${goal}, beside tall grass.`
            : `${who} stands at a sign that says ${installed}. The road leads to a sign that says ${goal}, beside tall grass.`);
    }
    function speak() {
        const {state, wanted, points, last} = data, old = state === 'old';
        $('title').textContent = old ? 'Update Anki' : 'Your reward';
        $('points').replaceChildren(...points.map(point => element('li', '', point)));
        if (old) say(`For the best performance, update to Anki ${wanted} or newer.`, 'A random Pokémon waits for you there.');
        else say('Something moves in the tall grass.', 'A random Pokémon waits for you here.');
        act.textContent = old ? 'Download Anki' : 'See who it is';
        leave.textContent = !old ? 'Not now' : last ? 'Don’t ask again' : 'Remind me later';
        describe();
    }

    // ---------- What the button does ----------

    const TROUBLE = 'That didn’t work. Please try again.';

    // One press is enough, however often or long the button is pressed.
    let pressed = -1e5;
    function once(work) {
        const now = performance.now();
        if (now - pressed < 3000) return;
        pressed = now;
        bridge.then(work);
    }
    const openPc = () => once(anki => anki.openPc());
    // An older Anki asks again in a week, but not after the second "later". A reward comes
    // back at the next start.
    // Whoever is on the way is saved already, so the player gets to see it first.
    let downloaded = false;
    const close = () => (show && !show.told ? skip() : bridge.then(anki => (data.state !== 'old' ? anki.close() : downloaded ? anki.done() : anki.later())));
    const download = () => once(anki => anki.openDownload(reply => {
        if (data.state !== 'old') return;
        if (reply && reply.ok) {
            cheer = clock;
            downloaded = true;
            leave.textContent = 'Done';
            return say(line.textContent, 'The download page is open in your browser.');
        }
        pressed = -1e5;  // It can be tried again at once.
        say(line.textContent, (reply && reply.message) || TROUBLE, true);
    }));

    function setPrize(found) {
        prize = {data: found, shiny: Boolean(found.shiny)};
        const mine = prize;
        return sprite(found.sprite).then(look => {
            mine.front = look || balls[0];
            mine.missing = !look;
        });
    }

    function meet() {
        const start = arrived ? ends().waits : land.partner, far = abs(ends().waits.x - start.x);
        const {peek: peeper} = calm.matches ? {} : scene();
        show = {time: 0, began: performance.now(), peeper, from: {...start}, pan: !arrived, steps: far ? max(1, round(far / STRIDE)) : 0, reveal: 0};
        act.setAttribute('aria-disabled', 'true');
        if (!calm.matches) {
            box.style.minHeight = `${box.offsetHeight}px`;
            document.body.classList.add('busy');
            say(`${data.partner.name} goes to see who it is.`);
        }
        const mine = show;
        const answer = reply => {
            if (data.state !== 'ready') return;  // It is here already.
            if (reply && reply.ok && reply.pokemon) return void setPrize(reply.pokemon).then(() => { if (calm.matches || !show) finish(); });
            if (show !== mine || prize) return;
            show.refused = (reply && reply.message) || TROUBLE;
            if (calm.matches) refuse();
        };
        setTimeout(answer, 15000);  // An answer that comes later still counts.
        bridge.then(anki => anki.openReward(answer));
    }
    function finish() {
        data = {...data, state: 'opened'};
        tellWho();
        show = null;
        describe();
        paint();
    }
    function refuse() {
        const message = show.refused;
        arrived = !calm.matches;
        show = null;
        speak();
        offer(act.textContent);
        say(line.textContent, message, true);
        paint();
    }
    // Whoever has seen enough gets to the last picture at once.
    function skip() {
        if (!show || performance.now() - show.began < 800) return;
        if (shown()) { woken = null; finish(); }
        else if (show.refused) refuse();
        else show.hurry = true;  // As soon as the answer is here
    }

    act.addEventListener('click', () => {
        if (!data || performance.now() < awake) return;
        if (show) {
            if (!show.told) return;
            finish();
        }
        if (data.state === 'old') download();
        else if (data.state === 'ready') meet();
        else openPc();
    });
    leave.addEventListener('click', close);
    document.addEventListener('click', event => { if (event.target !== leave) skip(); });

    // The first key places the cursor, and the next one works the button.
    document.addEventListener('keydown', event => {
        const {key, target} = event;
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        const confirm = key === 'Enter' || key === ' ';
        if (confirm && event.repeat) return event.preventDefault();
        if (!data) return;
        const works = show && show.told && target === act && performance.now() >= awake;
        if (show && target !== leave && (key === 'Escape' || confirm && !works)) {
            event.preventDefault();
            if (!event.repeat) skip();
            return;
        }
        if (key === 'Escape') { if (!event.repeat) close(); }
        else if (key === 'ArrowUp') leave.focus();
        else if (/^Arrow/.test(key) || confirm && target !== act && target !== leave) act.focus();
        else return;
        event.preventDefault();
    });

    // ---------- Start ----------

    let asked = 0, ready = false, painted = '';
    function build() {  // Once for each picture, however many things have changed
        cancelAnimationFrame(asked);
        asked = requestAnimationFrame(() => {
            if (!ready || !view.parentElement.clientWidth) return;
            const next = place(), {size, wide, high, floorAt, old} = next;
            const now = [size, wide, high, floorAt, old, document.documentElement.dataset.theme, hidden()].join();
            if (now === painted) return paint();
            painted = now;
            land = next;
            readColors();
            paintLand();
            if (show && !arrived) Object.assign(show.from, land.partner);
            paint();
            if (document.body.classList.contains('drawn')) return;
            document.body.classList.add('drawn');
            bridge.then(anki => anki.drawn());
        });
    }

    // {theme, sprites, installed, wanted, state, last, points, partner: {name, front, back}}
    window.showAnkiUpdate = news => {
        document.documentElement.dataset.theme = news.theme;
        document.body.classList.toggle('ankimon-sprites-hidden', !news.sprites);
        data = news;
        partner = {};
        const {partner: main} = data, waiting = [document.fonts.load('1rem "Pixel UI"').catch(() => {})];
        for (const side of ['back', 'front']) waiting.push(sprite(main[side]).then(look => { partner[side] = look; }));
        speak();
        Promise.all(waiting).then(() => { ready = true; build(); });
    };

    new ResizeObserver(build).observe(view.parentElement);
    new ResizeObserver(build).observe(box);
    new MutationObserver(build).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
    new MutationObserver(records => {
        if (records.some(record => (record.oldValue || '').includes('sprites-hidden') !== hidden())) build();
    }).observe(document.body, {attributes: true, attributeFilter: ['class'], attributeOldValue: true});
    calm.addEventListener('change', () => {
        if (show && calm.matches && shown()) finish();
        else if (show && calm.matches && show.refused) refuse();
        else paint();
    });
    requestAnimationFrame(tick);
})();
