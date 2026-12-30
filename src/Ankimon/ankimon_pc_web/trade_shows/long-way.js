// The long way: a land from above, like the map of an old adventure. The player's Pokémon looks back at the house,
// and hops through tall grass to a red bridge while evening comes. The other one stops there, too. They greet each
// other, which lights the lanterns, and a small light rises between them. One leaps over the other, they say goodbye,
// and the light leads the new one home while night falls. The camera moves only twice, evenly, and never zooms.
(() => {
    'use strict';

    // ---------------- The land ----------------
    // A tile has 16 units, a unit has two pixels of the picture, and those have 4 px in the window.
    // . meadow  , tall grass  _ road  * snow  # trees  P firs in the snow. shape() of the lake comes on top.
    const TILE = 16, U = 2, FIRST = [14, 18];
    const MAP = `
##.....###..##..#.****P*P***
#.....####...#....*****PP*P*
......###....#..#.****P**P**
###.....#..#.##...***P**P*P*
##..#..##.###.#...***PP**P**
..................**P***P*P*
##................***P****P*
#.................**********
.............,______********
____________,,,,____********
____________,,,...**********
#............,....******P***
#.................*******P**
###..##.####..####P*P**PP*PP`.trim().split('\n');
    const HOME = [384, 448], BRIDGE = [504, 432];  // Where the feet stand. The camera goes 120 units, which are 960 px.
    const ROAD = [[418, 448], [452, 432]];
    let bridge = {tiles: 5, half: 49, lamp: 55};  // As wide as the window allows. load() decides.

    // ---------------- Colors ----------------
    // Everything is painted in the colors of noon. HOURS turns them into those of another time of day.
    const GRASS = ['#86d164', '#79c65b', '#5cab4e', '#aee486', '#4b9647'], TALL = ['#3f8f48', '#2f7440', '#62b552', '#a3e070'];
    const DIRT = ['#eed9a4', '#e3c98e', '#c69f66', '#f9ebbf'], SNOW = ['#f3f8ff', '#e4eefb', '#b9cdea', '#ffffff'];
    const WATER = ['#4fa0e6', '#3d88d6', '#8ccdf8', '#def3ff', '#2f6fbe'];
    const BANK = ['#c08a58', '#966341', '#6d4634'];
    const LEAF = ['#1f5140', '#2b6d43', '#3f9150', '#64b858', '#9bdb6c'], FIR = ['#1b4543', '#235a4c', '#2f7657', '#4b9a62', '#7cc478'];
    const RED = ['#ff9a72', '#ea5f4e', '#c4424a', '#8c2c42', '#4a1f33'], BLUE = ['#93c4f0', '#5b8fd8', '#4169b4', '#2e4a8a', '#1d2b56'], GOLD = ['#ffd98a', '#e8a94e', '#c07f3c', '#8a5532', '#4b2d28'];
    const WALL = ['#fff6df', '#f7e6c4', '#dcc29c', '#a98a74'];
    const WOOD = ['#dba46a', '#c48a54', '#a36c42', '#74482f', '#472b24'], POLE = ['#ff8d6c', '#e2503f', '#b2343c', '#6e1f30'];
    // Not colors but places: what is in a window depends on the hour. The lanterns at the bridge light up one by one.
    const GLASS = '#0a0b0c', PANE = '#0a0b0d', LAMP = '#0a0b0e', BRIDGE_LAMPS = ['#0a0b11', '#0a0b12', '#0a0b13', '#0a0b14'];

    const hex = (color) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
    const pack = ([r, g, b]) => ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;
    const parts = (n) => [n & 255, (n >> 8) & 255, (n >> 16) & 255];
    const paint = (color) => pack(hex(color));
    // `turn` is what happens to a color. Water and snow take the colors of the sky. `glass` is for GLASS, PANE and LAMP.
    // `sun` is where shadows fall: how far to the side and how far down, for each pixel of height.
    const HOURS = {
        morning: {turn: ([r, g, b]) => [r * 1.02 + 3, g * 0.985 + 2, b * 0.9 + 5], water: WATER, glass: ['#7fc0e4', '#d8f2ff', '#c6d8dc'], sun: [-0.75, 0.14]},
        honey: {turn: ([r, g, b], l) => [r * 0.90 + l * 0.12 + 14, g * 0.80 + l * 0.04 + 10, b * 0.52 + l * 0.06 + 34], water: ['#a9b2e2', '#939cd8', '#ffdca6', '#fffae4', '#7a80be'], snow: ['#fcf0f2', '#f0e0ee', '#c4b0d8', '#fffbf6'], glass: ['#ffd27a', '#fff3c0', '#fff6c8'], sun: [0.8, 0.15], lit: 1},
        rose: {turn: ([r, g, b], l) => [r * 0.86 + l * 0.14 + 22, g * 0.79 + l * 0.04 + 11, b * 0.55 - l * 0.04 + 78], water: ['#c9a4dc', '#ae92d6', '#ffcfb4', '#fff6e2', '#8e7abe'], snow: ['#ffe6ec', '#f3d2e4', '#cba8d6', '#fff6f2'], glass: ['#ffd76e', '#fff6c0', '#fff6c8'], sun: [1.0, 0.16], lit: 0.9},
        afternoon: {turn: ([r, g, b]) => [r * 0.97 + 4, g * 0.92, b * 0.80 + 4], water: ['#479ad2', '#3a82c0', '#a5d8ec', '#fff3d0', '#2d69a8'], glass: ['#8cbcd0', '#fff0c8', '#c2cbc4'], sun: [0.55, 0.14]},
        sunset: {turn: ([r, g, b], l) => [r * 0.80 + l * 0.12 + 14, g * 0.60 + l * 0.03 + 4, b * 0.42 + l * 0.05 + 34], water: ['#3f8a9c', '#2d6f8e', '#ffb877', '#ffeeb4', '#1f5074'], snow: ['#e9dfe8', '#d2cfe4', '#97a0c8', '#fff3e6'], glass: ['#ffcf70', '#fff3b8', '#fff3b8'], sun: [1.0, 0.16], lit: 1.1},
        night: {turn: ([r, g, b], l) => [r * 0.23 + l * 0.08 + 8, g * 0.35 + l * 0.05 + 12, b * 0.42 + l * 0.11 + 44], water: ['#1d3f82', '#16316c', '#4774bd', '#9cc2f2', '#112659'], snow: ['#8ea6dc', '#7a92cf', '#566cb0', '#b6caf2'], glass: ['#ffc65c', '#fff0a8', '#fff3b8'], sun: [0.3, 0.12], lit: 1},
    };

    // ---------------- Numbers that only look random ----------------
    const hash = (x, y) => {
        let n = (Math.imul(x, 374761393) + Math.imul(y, 668265263)) | 0;
        n = Math.imul(n ^ (n >>> 13), 1274126177);
        return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
    };
    const noise = (x, y) => {
        const i = Math.floor(x), j = Math.floor(y);
        let a = x - i, b = y - j;
        a *= a * (3 - 2 * a);
        b *= b * (3 - 2 * b);
        return (hash(i, j) * (1 - a) + hash(i + 1, j) * a) * (1 - b) + (hash(i, j + 1) * (1 - a) + hash(i + 1, j + 1) * a) * b;
    };

    // ---------------- Drawing the things ----------------
    let sheet = null;  // stage.canvas, which makes an empty canvas

    // A shape from a function that gives the color at each of its pixels (or nothing), with a dark line around it
    function shape(w, h, line, at) {
        const target = sheet(w, h), pen = target.getContext('2d'), colors = [];
        for (let y = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1) colors.push(at(x, y));
        const {width} = target, beside = (i) => [i - 1, i + 1, i - width, i + width].filter((n) => colors[n]).length;
        if (line) for (let round = 0; round < 2; round += 1) colors.forEach((color, i) => { if (color && beside(i) < 2) colors[i] = ''; });  // Nothing hangs in the air.
        colors.forEach((color, i) => {
            if (!color) return;
            const x = i % width;
            const edge = line && (!x || x === width - 1 || !colors[i - 1] || !colors[i + 1] || !colors[i - width] || !colors[i + width]);
            pen.fillStyle = edge ? line : color;
            pen.fillRect(x, (i - x) / width, 1, 1);
        });
        return target;
    }
    // The same for something put together from rectangles, whose size is in map pixels
    function built(w, h, line, draw) {
        const target = sheet(w * U, h * U), pen = target.getContext('2d');
        draw((x, y, width, height, color) => {
            const [left, top] = [Math.round(x * U), Math.round(y * U)];
            pen.fillStyle = color;
            pen.fillRect(left, top, Math.max(1, Math.round((x + width) * U) - left), Math.max(1, Math.round((y + height) * U) - top));
        }, pen);
        if (!line) return target;
        const {data} = pen.getImageData(0, 0, target.width, target.height), full = (x, y) => x >= 0 && y >= 0 && x < target.width && y < target.height && data[(y * target.width + x) * 4 + 3];
        pen.fillStyle = line;
        for (let y = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1) if (!full(x, y) && (full(x - 1, y) || full(x + 1, y) || full(x, y - 1) || full(x, y + 1))) pen.fillRect(x, y, 1, 1);
        return target;
    }

    const ART = {
        tree({seed = 0, size = 1, apples = false}) {
            const crowns = [[11, 8, 7.4], [5.8, 13, 5.4], [16.4, 12.6, 5.4], [11, 15, 6.8]], k = U * size;
            return shape(22 * k, 28 * k, LEAF[0], (X, Y) => {
                const [x, y] = [(X + 0.5) / k, (Y + 0.5) / k];
                let light = -9;
                const rough = (noise(x * 0.8 + seed * 7, y * 0.8) - 0.5) * 2;
                for (const [cx, cy, r] of crowns) {
                    const [dx, dy] = [(x - cx) / (r + rough), (y - cy) / (r + rough)];
                    if (dx * dx + dy * dy < 1) light = Math.max(light, -dx * 0.36 - dy * 0.62 + (1 - dx * dx - dy * dy) * 0.2);
                }
                if (light > -9) {
                    if (apples) for (const [ax, ay] of [[6, 14], [10, 10], [15, 9], [17, 14.6], [12, 16.5], [8, 18.4]]) {
                        const far = Math.hypot(x - ax, y - ay);
                        if (far < 1.25) return x < ax - 0.2 && y < ay ? '#ffb49a' : far > 0.95 ? '#a8323c' : '#ee5144';
                    }
                    const tone = light * 0.75 + ((11 - x) * 0.2 + (11 - y) * 0.55) / 11 * 0.55 + (noise(X / 2.3 + seed, Y / 2) - 0.5) * 1.05;
                    return LEAF[tone > 0.62 ? 4 : tone > 0.2 ? 3 : tone > -0.28 ? 2 : 1];
                }
                if (y > 18 && y < 27.4 && Math.abs(x - 11) < 1.9 + Math.max(0, y - 25) * 0.7) return x < 10.2 ? WOOD[1] : x < 11.6 ? WOOD[2] : WOOD[3];
                return '';
            });
        },
        fir({seed = 0, snow = false}) {
            return shape(18 * U, 30 * U, FIR[0], (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 9, (Y + 0.5) / U];
                for (const [from, to, half] of [[0, 11, 5.4], [6, 19, 7], [13, 26.5, 8.6]]) {
                    const down = (y - from) / (to - from - Math.abs(((x + 20 + seed) % 4) - 2) * 0.8);
                    if (down < 0 || down > 1 || Math.abs(x) > half * down + 0.4) continue;
                    const tone = 0.5 - (x / half) * 0.42 - (from && down < 0.42 ? 0.3 : 0) + (noise(X / 2 + seed * 3, Y / 1.6) - 0.5) * 0.6;
                    if (snow && down > 0.1 && down < 0.5 + (noise(X / 2.4, seed + from) - 0.5) * 0.7 - (x / half) * 0.3) return tone > 0.4 ? SNOW[3] : SNOW[2];
                    return FIR[tone > 0.8 ? 4 : tone > 0.5 ? 3 : tone > 0.2 ? 2 : 1];
                }
                return y > 24 && y < 29.4 && Math.abs(x) < 1.4 ? (x < 0 ? WOOD[2] : WOOD[3]) : '';
            });
        },
        slab({seed = 0}) {
            return shape(12 * U, 7 * U, '#a08a6c', (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 6, (Y + 0.5) / U - 3.5];
                if (Math.hypot(x / 5.8, y / 3.3) + (noise(x / 3 + seed, y / 2) - 0.5) * 0.25 > 1) return '';
                return y > 1.7 ? '#b7a68e' : noise(x / 2 + seed, y) > 0.62 ? '#f3ead8' : '#ddd0ba';
            });
        },
        rock({seed = 0}) {
            return shape(13 * U, 10 * U, '#4a4158', (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 6.5, (Y + 0.5) / U - 5.4];
                if (Math.hypot(x / 6, y / 4.6) + (noise(X / 3 / U + seed, Y / 3 / U) - 0.5) * 0.3 > 1) return '';
                const tone = -x * 0.09 - y * 0.2 + (noise(X / 2 + seed, Y / 2) - 0.5) * 0.7;
                return tone > 0.45 ? '#ddd2cc' : tone > 0 ? '#b3a5a8' : tone > -0.5 ? '#8a7c8a' : '#6a5d72';
            });
        },
        bush({seed = 0, bloom = ''}) {
            return shape(16 * U, 12 * U, LEAF[0], (X, Y) => {
                const [x, y] = [(X + 0.5) / U, (Y + 0.5) / U], rough = (noise(X / 2 + seed, Y / 2) - 0.5);
                if (Math.min(Math.hypot((x - 5) / 4.6, (y - 7) / 4.6), Math.hypot((x - 10.6) / 5, (y - 6.4) / 5.4)) + rough * 0.24 > 1) return '';
                if (bloom && hash(X >> (U - 1), (Y >> (U - 1)) + seed * 9) > 0.86) return bloom;
                const tone = (6 - y) * 0.14 + (8 - x) * 0.04 + rough * 1.1;
                return LEAF[tone > 0.55 ? 4 : tone > 0.1 ? 3 : tone > -0.4 ? 2 : 1];
            });
        },
        fence({w = 16}) {
            return built(w, 11, '#6a4f4b', (box) => {
                box(1, 4, w - 2, 1.4, WALL[2]); box(1, 7.4, w - 2, 1.4, WALL[2]);
                for (let x = 1; x < w - 2; x += 4) { box(x, 2, 2, 8, WALL[0]); box(x + 1.4, 2.4, 0.6, 7.6, WALL[2]); box(x + 0.5, 1.4, 1, 0.6, WALL[0]); }
            });
        },
        mailbox() {
            return built(10, 16, '#33202c', (box) => {
                box(4.2, 7, 1.8, 8, WOOD[2]); box(1.5, 2.4, 7, 5, RED[1]); box(1.5, 1.6, 7, 1, RED[0]); box(1.5, 6.6, 7, 0.8, RED[2]); box(2.4, 4, 2.6, 0.7, RED[4]); box(8.4, 0.8, 0.9, 3.4, '#ffe08a');
            });
        },
        boat() {
            return built(26, 30, '#3a2030', (box) => {
                for (let i = 0; i < 6; i += 1) box(2 + i * 0.7, 22 + i, 21 - i * 1.4, 1, i < 1 ? WOOD[0] : i < 4 ? WOOD[1] : WOOD[3]);
                box(11.4, 3, 1.4, 19, WOOD[2]);
                for (let i = 0; i < 16; i += 1) { box(13.4, 4 + i, 1 + i * 0.52, 1, '#fff3da'); box(13.4 + i * 0.52, 4 + i, 1, 1, '#e8cfae'); if (i > 4) box(10.6 - (i - 4) * 0.5, 4 + i, (i - 4) * 0.5, 1, i % 6 < 3 ? '#e8604f' : '#fff3da'); }
            });
        },
        // Two rows of blades. Every half tile is its own thing, so that somebody can stand in the middle of them.
        blades({seed = 0}) {
            return shape(16 * U, 13 * U, '', (X, Y) => {
                const clump = 5.4, at = (X + 0.5) / U + seed * 2.7, [x, y] = [(at % clump) - clump / 2, 13 - (Y + 0.5) / U];
                const n = hash(Math.floor(at / clump), seed), tall = 8.6 + n * 3.2;
                for (const lean of [-0.32, 0.02, 0.36]) {
                    const beside = x - lean * y * (0.6 + y * 0.05), tip = tall - Math.abs(lean) * 5, wide = 1.15 * (1 - y / tip);
                    if (wide > 0 && Math.abs(beside) < wide + 0.25) return y > tip - 2.6 && beside < 0.3 ? TALL[3] : beside < 0 ? TALL[2] : TALL[0];
                }
                return y < 3 + n * 2 && y > hash(X >> 2, seed + 5) * 1.8 && Math.abs((X + 0.5) / U - 8) < 7.6 - hash(Y, seed) * 1.6 ? TALL[1] : '';
            });
        },
        lantern({glass = LAMP}) {
            return built(10, 22, '#33202c', (box) => {
                box(4, 8, 2, 12, WOOD[3]); box(4, 8, 0.8, 12, WOOD[1]); box(3, 18.4, 4, 1.6, '#8f8492');
                box(2.4, 3, 5.2, 5.4, glass); box(4.6, 3, 0.7, 5.4, '#c98a3c');
                box(1.6, 2, 6.8, 1.2, POLE[1]); box(3, 1, 4, 1, POLE[0]); box(2, 8.2, 6, 1, POLE[2]);
            });
        },
        lily({seed = 0, bloom = ''}) {
            return shape(10 * U, 7 * U, '#1f5a50', (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 5, (Y + 0.5) / U - 4];
                if (bloom && Math.hypot(x - 0.6, (y + 1.4) * 1.1) < 1.9) return Math.abs(x - 0.6) + Math.abs(y + 1.2) < 0.9 ? '#ffe071' : y < -1.8 || x < 0 ? '#ffffff' : bloom;
                if (Math.hypot(x / 4.4, y / 2.6) > 1 || (Math.abs(y - 0.4) < (x - 0.6) * 0.5 && seed % 2)) return '';
                return x + y * 2 < -1.4 ? '#8fd47c' : '#55a865';
            });
        },
        snowman({scarf, dark}) {
            return shape(16 * U, 22 * U, '#5a6ea6', (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 8, (Y + 0.5) / U], isBand = Math.abs(y - 11 - x * 0.08) < 1.1 && Math.abs(x) < 3.9;
                if (isBand || (x > 1.4 && x < 3.4 && y > 11 && y < 16)) return x > 2.4 || y > 11.6 ? dark : scarf;
                const [far, r] = y < 11 ? [Math.hypot(x, y - 6.6), 4.5] : [Math.hypot(x, (y - 15.4) * 1.05), 5.9];
                if (far > r) return '';
                if (y < 11 && (Math.hypot(x + 2, y - 5.8) < 0.72 || Math.hypot(x - 1, y - 5.8) < 0.72)) return '#2c2a48';
                if (y > 6.8 && y < 8 && x > -2.6 + (y - 6.8) && x < 0.2) return '#f08a3c';
                if (Math.abs(x + 1) < 0.6 && (Math.abs(y - 15) < 0.6 || Math.abs(y - 17.6) < 0.6)) return '#2c2a48';
                return Math.hypot(x + r * 0.28, (y < 11 ? y - 6.6 : y - 15.4) + r * 0.3) > r * 0.98 ? SNOW[2] : SNOW[3];
            });
        },
        // A small house: a roof of shingles, a gable with a window, a door and flowers
        house({w = 48, roof = RED, wall = WALL, snow = false, gable = true, seed = 1, ivy = false}) {
            const middle = w / 2;
            return built(w + 2, 53, '', (box, pen) => {
                const px = (X, Y, color) => { pen.fillStyle = color; pen.fillRect(X, Y, 1, 1); };
                const move = (x, y, width, height, color) => box(x + 1, y - 3, width, height, color);
                // The chimney stands behind the ridge.
                move(w - 15, 4.6, 7.4, 12, '#4c2a34'); move(w - 14.4, 5.2, 6.2, 11, '#b9695c'); move(w - 10.4, 5.2, 2.2, 11, '#8d4a4b');
                for (let y = 7; y < 15; y += 2) { move(w - 14.4, y, 6.2, 0.5, '#8d4a4b'); move(w - 14.4 + (y % 4), y - 1.5, 0.5, 1.5, '#d98d78'); }
                move(w - 15.4, 3.4, 8.2, 1.8, snow ? SNOW[0] : '#e2d5c6');
                // The wall, with beams, a foot of stones and the shadow of the roof
                move(4, 29, w - 8, 25, wall[1]); move(4, 29, 1, 25, roof[4]); move(w - 5, 29, 1, 25, roof[4]);
                move(5, 31, 1.6, 22, WOOD[2]); move(5, 31, 0.6, 22, WOOD[1]); move(w - 6.6, 31, 1.6, 22, WOOD[3]);
                move(w - 11, 31, 4.4, 20, wall[2]); move(5, 31, w - 10, 2.6, wall[3]); move(5, 33.6, w - 10, 0.6, wall[2]);
                move(4.4, 50, w - 8.8, 4, '#8e8494'); move(4.4, 50, w - 8.8, 0.7, '#b9afb8'); move(4.4, 53.4, w - 8.8, 0.7, '#544a60');
                for (let i = 0; i < w / 5; i += 1) { move(5 + i * 5, 50.6, 0.5, 1.6, '#6c6276'); move(7.5 + i * 5, 52.2, 0.5, 1.4, '#6c6276'); }
                // Windows with shutters, and flowers under them
                for (const x of [9.5, w - 18.5]) {
                    move(x - 2.4, 36, 2.2, 8.6, roof[2]); move(x + 9.2, 36, 2.2, 8.6, roof[3]);
                    for (let y = 37; y < 44; y += 1.5) { move(x - 2, y, 1.4, 0.5, roof[3]); move(x + 9.6, y, 1.4, 0.5, roof[4]); }
                    move(x - 0.4, 35.4, 9.8, 9.8, '#5b3b35'); move(x + 0.4, 36.2, 8.2, 8.2, '#fff8e6');
                    move(x + 1.2, 37, 6.6, 6.6, GLASS); move(x + 1.2, 37, 2.8, 2.6, PANE);
                    move(x + 4.1, 37, 0.8, 6.6, '#fff8e6'); move(x + 1.2, 40, 6.6, 0.8, '#fff8e6');
                    move(x - 1.4, 45, 11.8, 2.4, WOOD[2]); move(x - 1.4, 45, 11.8, 0.7, WOOD[0]); move(x - 1.4, 47, 11.8, 0.5, WOOD[4]);
                    for (let i = 0; i < 11 * U; i += 1) { const n = hash(i, seed + x); if (n > 0.22) move(x - 1 + i / U, 45 - n * 1.8, 1 / U, 1 + n, n > 0.82 ? '#ffd75e' : n > 0.55 ? '#ff7d8f' : LEAF[2 + (i % 2)]); }
                }
                // The door
                move(middle - 5, 36.4, 10, 15.6, '#4a2b2b'); move(middle - 4, 35.4, 8, 1.2, '#4a2b2b');
                move(middle - 4, 36.8, 8, 15.2, WOOD[1]); move(middle + 1.6, 36.8, 2.4, 15.2, WOOD[2]); move(middle - 4, 36.8, 0.7, 15.2, WOOD[0]);
                for (let x = -2; x < 4; x += 2) move(middle + x, 37, 0.5, 15, WOOD[3]);
                move(middle - 1.8, 38.4, 3.6, 3.6, '#4a2b2b'); move(middle - 1.3, 38.9, 2.6, 2.6, GLASS); move(middle + 2, 44.6, 1, 1, '#ffe08a');
                move(middle - 6, 51.8, 12, 2.2, '#d9cfc6'); move(middle - 6, 53.4, 12, 0.8, '#8e8494');
                if (ivy) for (let i = 0; i < 46; i += 1) {  // Leaves, each with a light and a dark side
                    const [a, b] = [hash(i, 3), i / 46], y = 31 + b * 21, x = 3.6 + a * (1.4 + b * 5);
                    move(x, y, 2, 1.8, LEAF[0]); move(x, y, 1.5, 1.3, LEAF[2 + (i % 2)]); move(x, y, 0.5, 0.5, i % 9 ? LEAF[4] : '#ff8f9c');
                }
                // The roof, shingle by shingle. It is lit from the left, and every row throws a shadow on the next.
                const [row, tile] = [5, 8];
                for (let Y = 12 * U; Y < 31 * U; Y += 1) {
                    const down = (Y / U - 12) / 19, half = middle - 6 + 6 * Math.min(1, down * 1.12);
                    for (let X = Math.round((middle - half) * U); X < Math.round((middle + half) * U); X += 1) {
                        const n = Math.floor((Y - 12 * U) / row), y = (Y - 12 * U) % row, along = X + (n % 2) * (tile >> 1) + 40, x = along % tile, which = hash(Math.floor(along / tile), n + seed * 31);
                        const side = X / U / w;
                        let tone = 1 + (down * 0.5 + side * 0.9 > 0.95 ? 1 : 0) + (which > 0.86 ? 1 : 0) - (which < 0.12 ? 1 : 0);
                        if (y === row - 1 || x === tile - 1 || (y === row - 2 && (x === 0 || x === tile - 2))) tone += 1;
                        if (y === 0 && side < 0.6 && x > 0 && x < tile - 2 && which > 0.3) tone = 0;
                        const edge = X <= Math.round((middle - half) * U) || X >= Math.round((middle + half) * U) - 1;
                        const white = snow && (Y / U < 15 + noise(X / U / 4, seed) * 10 || (down > 0.86 && noise(X / U / 3, seed + 5) > 0.35));
                        px(X + U, Y - 3 * U, edge ? roof[4] : white ? (side < 0.62 ? SNOW[y === 0 ? 3 : 0] : SNOW[2]) : roof[Math.min(3, Math.max(0, tone))]);
                    }
                }
                move(5, 10.6, w - 10, 2.4, roof[4]); move(6, 11, w - 12, 1.3, snow ? SNOW[3] : roof[0]); move(w * 0.6, 11, w * 0.4 - 6, 1.3, snow ? SNOW[2] : roof[1]);
                move(0, 30.4, w, 1.8, roof[4]); move(0.6, 30.6, w - 1.2, 0.8, WOOD[1]); if (snow) for (let x = 2; x < w - 2; x += 3) move(x, 31, 0.7, 1 + hash(x, seed) * 2.6, SNOW[2]);
                if (!gable) return;
                // The gable: its light is the one that shows even with somebody large in front of the house.
                for (let Y = 9 * U; Y < 30 * U; Y += 1) for (let X = Math.round((middle - 11) * U); X < Math.round((middle + 11) * U); X += 1) {
                    const [x, y] = [Math.abs((X + 0.5) / U - middle), (Y + 0.5) / U], top = 11 + x * 0.94;
                    if (x < 10 && y > top - 0.4 && y < top + 3.2) px(X + U, Y - 3 * U, y < top + 0.4 || y > top + 2.6 || x > 9.5 ? roof[4] : snow ? SNOW[y < top + 1.6 ? 3 : 2] : roof[X / U < middle ? 0 : 1]);
                    else if (x < 7 && y >= top + 3.2) px(X + U, Y - 3 * U, x > 6.4 ? roof[4] : y < top + 4.4 ? wall[3] : X / U < middle + 3.6 ? wall[1] : wall[2]);
                }
                move(middle - 4.4, 18.6, 8.8, 9, '#5b3b35'); move(middle - 3.7, 19.2, 7.4, 7.8, '#fff8e6'); move(middle - 3, 19.9, 6, 6.4, GLASS); move(middle - 3, 19.9, 2.6, 2.6, PANE);
                move(middle - 0.4, 19.9, 0.8, 6.4, '#fff8e6'); move(middle - 3, 22.8, 6, 0.8, '#fff8e6'); move(middle - 5.4, 27.2, 10.8, 1.4, WOOD[1]); move(middle - 5.4, 28.2, 10.8, 0.6, WOOD[4]);
            });
        },
        // The bridge bends up a little in the middle, like an old one of wood.
        deck({half}) {
            const long = half * 2, posts = long / Math.max(1, Math.round(long / 29));
            return shape((long + 12) * U, 74 * U, '', (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 6, (Y + 0.5) / U - 40 - arch((X + 0.5) / U - half - 6)];
                if (x < 0 || x >= long || y < -14) return '';
                if (y < 16) {
                    const n = Math.floor(x / 4), across = Math.floor((x % 4) * U), color = hash(n, 11);
                    if (y < -13.5 || y > 15.5) return WOOD[4];
                    if (y < -12 || y > 14) return y < -12.6 || y > 15 ? WOOD[2] : WOOD[3];
                    if (across === 4 * U - 1) return WOOD[3];
                    if (y < -10.4) return WOOD[2];  // The shadow of the beam
                    if (across === 3 && (Math.floor((y + 12) * U) === 3 || Math.floor((14 - y) * U) === 3)) return WOOD[4];
                    if (across === 0) return color > 0.3 ? WOOD[0] : WOOD[1];
                    return hash(X, Math.floor(Y / (5 * U)) + n * 7) > 0.92 ? WOOD[2] : color > 0.66 ? '#d09a62' : color > 0.25 ? WOOD[1] : '#b97e4a';
                }
                if (y < 20) return y < 17 ? WOOD[3] : WOOD[4];
                const beside = ((x + posts / 2) % posts) - posts / 2;
                return Math.abs(beside) < 2.2 && y < 27 ? (Math.abs(beside + 0.6) < 0.8 ? WOOD[3] : WOOD[4]) : '';
            });
        },
        rail({half}) {
            const long = half * 2, gap = long / Math.round(long / 14);
            return shape((long + 12) * U, 24 * U, '#4b1828', (X, Y) => {
                const [x, y] = [(X + 0.5) / U - 6, 17 - ((Y + 0.5) / U - arch((X + 0.5) / U - half - 6))];  // y counts up from the foot.
                const nearest = Math.round(x / gap) * gap, side = x - nearest, end = nearest < 1 || nearest > long - 1;
                if (nearest < -1 || nearest > long + 1) return '';
                if (end && Math.abs(side) < 2.6 && y > 0 && y < 15.4) return y > 12.4 ? (Math.abs(side) < 15.6 - y ? (side < -0.4 ? '#fff0b0' : '#e8a94e') : '') : y > 11.2 ? '#c07f3c' : side < -1.2 ? POLE[0] : side < 1 ? POLE[1] : POLE[2];
                if (!end && Math.abs(side) < 1.7 && y > 0 && y < 11.4) return y > 10 ? '#ffd98a' : side < -0.5 ? POLE[0] : side < 0.7 ? POLE[1] : POLE[2];
                if (x < 0 || x > long) return '';
                if (y > 6.4 && y < 9) return y > 8.1 ? POLE[0] : y > 7.2 ? POLE[1] : POLE[2];
                return y > 2.6 && y < 4.4 ? (y > 3.6 ? POLE[1] : POLE[2]) : '';
            });
        },
    };
    // How much higher the bridge is at so many units from its middle
    const arch = (x) => -5 * (bridge.half / 58) * Math.max(0, 1 - (x / bridge.half) ** 2);
    const onBridge = (x) => Math.abs(x - BRIDGE[0]) < bridge.half;

    const arts = new Map();
    function artOf({art, how = {}}) {
        const key = `${art}${JSON.stringify(how)}`;
        if (!arts.has(key)) arts.set(key, ART[art](how));
        return arts.get(key);
    }

    // ---------------- The ground ----------------
    const KIND = {'*': 2, P: 2, _: 4, ',': 5}, WET = 3;
    // The lake is narrow under the bridge, and gets wider to the north and to the south.
    const wider = (j) => [3, 2, 1, 0, 0, 0, 0, 1, 2, 3][Math.min(9, Math.max(0, j - 22))] * TILE;
    let kinds = [];
    const layLand = () => MAP.map((row, j) => [...row].map((letter, i) => {
        const x = (i + FIRST[0] + 0.5) * TILE;
        if (Math.abs(x - BRIDGE[0]) < bridge.tiles * 8 + wider(j + FIRST[1])) return WET;
        if (letter === ',' && x + (j > 9 || bridge.tiles === 3 ? 8 : 4) > BRIDGE[0] - bridge.lamp) return row[i + 4] === '_' ? KIND._ : 0;  // No tall grass at the lanterns
        return KIND[letter] || 0;
    }));
    const kindAt = (i, j) => kinds[Math.min(kinds.length - 1, Math.max(0, j - FIRST[1]))][Math.min(MAP[0].length - 1, Math.max(0, i - FIRST[0]))];
    // How much of a kind of ground is around a spot, from 0 to 1. Its edge is where that is a half, so corners get round.
    function share(kind, x, y) {
        const [gx, gy] = [x / TILE - 0.5, y / TILE - 0.5], [i, j] = [Math.floor(gx), Math.floor(gy)], [a, b] = [gx - i, gy - j];
        return ((kindAt(i, j) === kind) * (1 - a) + (kindAt(i + 1, j) === kind) * a) * (1 - b) + ((kindAt(i, j + 1) === kind) * (1 - a) + (kindAt(i + 1, j + 1) === kind) * a) * b;
    }

    const underfoot = (x, y) => (onBridge(x) ? 'planks' : share(KIND['*'], x - 5, y) > 0.95 ? 'snow' : kindAt(Math.floor(x / TILE), Math.floor(y / TILE)) === KIND[','] ? 'grass' : '');

    const TUFT = ['#...#', '.#.#.', '.#.#.'], INK = Object.fromEntries(Object.entries({GRASS, DIRT, SNOW, WATER, BANK, TALL}).map(([name, colors]) => [name, colors.map(paint)]));
    const PETALS = ['#ff8f9c', '#ffffff', '#ffe071', '#b9a2f2'].map(paint);

    // The ground in the colors of noon, from `left` and `top` on, all in pixels of the picture
    function ground(dither, left, top, w, h) {
        const pixels = new Uint32Array(w * h), {GRASS: grass, DIRT: dirt, SNOW: snow, WATER: water, BANK: bank, TALL: tall} = INK;
        for (let Y = 0; Y < h; Y += 1) for (let X = 0; X < w; X += 1) {
            const [ax, ay] = [X + left, Y + top], x = (ax + 0.5) / U, y = (ay + 0.5) / U;
            const gx = x / TILE - 0.5, gy = y / TILE - 0.5, i = Math.floor(gx), j = Math.floor(gy), a = gx - i, b = gy - j;
            const k00 = kindAt(i, j), k10 = kindAt(i + 1, j), k01 = kindAt(i, j + 1), k11 = kindAt(i + 1, j + 1);
            const same = k00 === k10 && k00 === k01 && k00 === k11;
            const near = (kind) => ((k00 === kind) * (1 - a) + (k10 === kind) * a) * (1 - b) + ((k01 === kind) * (1 - a) + (k11 === kind) * a) * b;
            const rough = same ? 0 : (noise(x / 4.5, y / 4.5) - 0.5) * 0.3, dot = dither(ax, ay);
            let kind = k00, edge = 9;  // How far the edge of this ground is, in units
            if (!same) {
                const wet = near(WET), trodden = near(4);
                if (wet > 0.5 + rough * 0.5) { kind = WET; edge = (wet - 0.5 - rough * 0.5) * 16; }
                else if (trodden + wet * 0.5 > 0.5 + rough) { kind = 4; edge = (trodden + wet * 0.5 - 0.5 - rough) * 16; }
                else {
                    const white = near(2), green = 1 - white - wet - trodden + 0.02;
                    const own = white + (trodden + wet) * (white / Math.max(0.01, white + green));
                    kind = own > 0.5 + rough ? 2 : near(5) > 0.52 + rough ? 5 : 0;
                    if (kind === 2) edge = (own - 0.5 - rough) * 16;
                    if (wet > 0.36) edge = Math.min(edge, (0.5 + rough * 0.5 - wet) * 16 - 0.2);
                }
            }
            const soft = noise(x / 34, y / 26) * 0.7 + noise(x / 9 + 50, y / 8) * 0.3;
            // Little things in the ground, in cells of 9 by 7 pixels
            const ci = Math.floor(ax / 9), cj = Math.floor(ay / 7), luck = hash(ci, cj), cx = ax - ci * 9 - Math.floor(hash(ci, cj + 900) * 4), cy = ay - cj * 7 - Math.floor(hash(ci + 900, cj) * 4);
            let color;
            if (kind === WET) {
                const over = (lift) => share(WET, x, y - lift) <= 0.5 + rough * 0.5;
                if (!same && over(5)) color = over(1.2) ? bank[0] : over(3.6) ? bank[1] : bank[2];
                else if (!same && (over(6.2) || edge < 0.9)) color = water[3];
                else if (!same && (over(7.4) || edge < 1.8) && dot > 0.4) color = water[2];
                else {
                    color = soft > 0.46 + dot * 0.1 ? water[1] : water[0];
                    if (luck < 0.2 && cy === 1 && cx >= 0 && cx < 4 + luck * 12) color = color === water[1] ? water[4] : water[1];
                }
            } else if (kind === 4) {
                color = edge < 1 ? dirt[2] : edge < 2 ? dirt[1] : soft > 0.42 + dot * 0.08 ? dirt[0] : dirt[1];
                if (edge > 3 && luck < 0.2 && cy >= 0 && cy < 2 && cx >= 0 && cx < 3 && !(cx === 2 && cy === 0)) color = cy ? dirt[2] : dirt[3];
            } else if (kind === 5) color = luck < 0.4 ? tall[0] : tall[1];
            else if (kind === 2) {
                color = edge < 1.1 ? snow[2] : soft > 0.38 + dot * 0.1 ? snow[0] : snow[1];
                if (edge > 3 && luck < 0.12 && cy === 1 && cx >= 0 && cx < 5) color = snow[2];
            } else {
                color = edge < 1.3 ? grass[4] : soft > 0.42 + dot * 0.08 ? grass[0] : grass[1];
                const row = TUFT[cy];
                if (edge > 2 && luck > 0.45 && cx >= 0 && cx < 3 && cy >= 0 && cy < 4 && noise(x / 22 + 9, y / 22 + 70) > 0.62) {  // Flowers stand together.
                    const petal = PETALS[Math.floor(hash(Math.floor(x / 26), Math.floor(y / 26) + 40) * 4)];
                    if (cx === 1 && cy === 1) color = PETALS[petal === PETALS[2] ? 1 : 2];
                    else if (Math.abs(cx - 1) + Math.abs(cy - 1) === 1) color = petal;
                    else if (cx === 1 && cy === 3) color = grass[2];
                } else if (luck < 0.34 && row && cx >= 0 && cx < 5 && row[cx] === '#') color = luck < 0.05 ? grass[3] : grass[2];
            }
            pixels[Y * w + X] = color;
        }
        return pixels;
    }

    // ---------------- The land at one hour ----------------
    const RIPPLES = new Set(WATER.map(paint)), DARK_WATER = paint(WATER[4]);

    // Everything on its place, in the colors of noon, with the shadows of an hour
    function furnish(stage, floor, {left, top, w, h}, places, [aside, below]) {
        const canvas = stage.canvas(w, h), pen = stage.context(canvas);
        // The shadows, all in one, so that they don't get darker where two of them meet
        const shade = stage.canvas(w, h), dark = stage.context(shade);
        for (const place of places) {
            if (place.art === 'deck') for (let x = -bridge.half; x < bridge.half; x += 1) for (let y = -12; y < 29; y += 1) if (share(WET, x + place.x + aside * 5, y + BRIDGE[1]) > 0.56) dark.fillRect(Math.round((x + place.x + aside * 5) * U) - left, Math.round((y + BRIDGE[1] + arch(x)) * U) - top, U, U);
            const size = place.shade || 0, foot = Math.round(place.y * U - top) - 2 * U;
            for (let i = 0; i < size * U; i += 1) {
                const half = place.wide * U * 0.5 * Math.min(1, 0.8 + 0.4 * (1 - i / (size * U))) * Math.sqrt(1 - (i / (size * U)) ** 3);
                for (const way of [1, -0.12]) dark.fillRect(Math.round(place.x * U - left - half + i * aside * way), foot + Math.round(i * below * way * 2), Math.round(half * 2), 2);
            }
        }
        const shadow = new Uint32Array(dark.getImageData(0, 0, w, h).data.buffer), data = pen.createImageData(w, h), pixels = new Uint32Array(data.data.buffer), dim = new Map();
        for (let i = 0; i < pixels.length; i += 1) {
            let color = floor[i];
            if (shadow[i]) {
                if (RIPPLES.has(color)) color = DARK_WATER;
                else {
                    if (!dim.has(color)) dim.set(color, pack(parts(color).map((part, n) => Math.round(part * [0.66, 0.72, 0.82][n]))));
                    color = dim.get(color);
                }
            }
            pixels[i] = color;
        }
        pen.putImageData(data, 0, 0);
        for (const place of places) {
            const art = artOf(place);
            pen.drawImage(art, Math.round(place.x * U) - (art.width >> 1) - left, Math.round(place.y * U) - art.height - top);
        }
        return canvas;
    }

    // From the colors of noon to those of an hour. `burning` is how many lanterns at the bridge do.
    const known = {};
    function turnOf(name, burning = 0) {
        if (known[name + burning]) return known[name + burning];
        const {turn, water, glass, snow} = HOURS[name], colors = new Map();
        const change = (rgb) => pack(turn(rgb, rgb[0] * 0.3 + rgb[1] * 0.59 + rgb[2] * 0.11).map((part) => Math.max(0, Math.min(255, Math.round(part)))));
        WATER.forEach((color, i) => colors.set(paint(color), paint(water[i])));
        if (snow) SNOW.forEach((color, i) => colors.set(paint(color), paint(snow[i])));
        [GLASS, PANE, LAMP].forEach((color, i) => colors.set(paint(color), paint(glass[i])));
        BRIDGE_LAMPS.forEach((color, i) => colors.set(paint(color), i < burning ? paint(glass[2]) : change([188, 206, 214])));
        return known[name + burning] = (color) => {
            if (!colors.has(color)) colors.set(color, change(parts(color)));
            return colors.get(color);
        };
    }

    // A part of the furnished land at an hour, with light around everything that is lit
    function illuminate(stage, noon, {left, top}, [fromX, fromY, w, h], name, lights, burning) {
        const canvas = stage.canvas(w, h), pen = stage.context(canvas), data = pen.createImageData(w, h), pixels = new Uint32Array(data.data.buffer), change = turnOf(name, burning);
        const all = new Uint32Array(stage.pixels(noon).buffer);
        for (let y = 0, from = fromY * noon.width + fromX; y < h; y += 1, from += noon.width) pixels.set(all.subarray(from, from + w), y * w);
        const before = pixels.slice(), glow = new Uint8Array(pixels.length), power = HOURS[name].lit || 0;
        for (let i = 0, last = 0, result = 0; i < pixels.length; i += 1) {
            if (pixels[i] !== last) { last = pixels[i]; result = change(last); }
            pixels[i] = result;
        }
        if (power) for (const {x, y, r, much = 1, lamp = -1} of lights) {
            if (lamp >= burning) continue;
            const [cx, cy, far] = [x * U - left - fromX, y * U - top - fromY, r * U];
            for (let Y = Math.max(0, Math.floor(cy - far * 0.8)); Y < Math.min(h, cy + far * 0.8); Y += 1) for (let X = Math.max(0, Math.floor(cx - far)); X < Math.min(w, cx + far); X += 1) {
                const away = Math.hypot(X - cx, (Y - cy) * 1.25) / far;
                if (away < 1) glow[Y * w + X] = Math.max(glow[Y * w + X], Math.floor((1 - away) ** 1.15 * much * power * 5.2 + stage.dither(X + left + fromX, Y + top + fromY)));
            }
        }
        const bright = new Set([GLASS, PANE, LAMP, ...BRIDGE_LAMPS].map(paint)), white = new Set(SNOW.map(paint)), shine = hex('#ffc27a');
        for (let i = 0; i < pixels.length; i += 1) if (glow[i] && !bright.has(before[i])) {
            // Water shines in the color of the lamp.
            const wet = RIPPLES.has(before[i]), one = parts(pixels[i]), two = wet ? shine : parts(before[i]), k = glow[i] * (wet ? 0.11 : white.has(before[i]) ? 0.1 : 0.165);  // Snow would look like sand.
            const grey = two[0] * 0.3 + two[1] * 0.59 + two[2] * 0.11;
            pixels[i] = pack([1.12, 0.84, 0.52].map((warm, n) => Math.min(255, Math.round(one[n] * (1 - k) + (wet ? two[n] : (two[n] * 0.68 + grey * 0.32) * warm) * k))));
        }
        pen.putImageData(data, 0, 0);
        return canvas;
    }

    // ---------------- What stands where ----------------
    function settle(stage) {
        const {W, home, mine, theirs} = stage, places = [], lights = [], chimneys = [], bloomOf = (mon) => stage.mix(mon.color, 'white', 0.3);
        const put = (art, x, y, how = {}, more = {}) => { places.push({art, x, y, how, wide: 8, ...more}); };
        const house = (x, y, how = {}) => {
            const w = how.w || 48;
            put('house', x, y, how, {shade: 24, wide: w - 8});
            chimneys.push([x + w / 2 - 11, y - 51]);
            for (const side of [w / 2 - 14, 14 - w / 2]) lights.push({x: x + side, y: y - 8, r: 26, much: 0.8});
            lights.push({x, y: y + 4, r: 40}, {x, y: y - 28, r: 20, much: 0.7});
        };
        const lantern = (x, y, r = 34, lamp = -1) => {
            put('lantern', x, y, lamp < 0 ? {} : {glass: BRIDGE_LAMPS[lamp]}, {shade: 8, wide: 5});
            lights.push({x, y: y - 14, r, lamp}, {x, y, r: r * 0.7, much: 0.8, lamp});
        };
        // The player's garden. The house stands where it shows behind the Pokémon: beside it, or above it in a narrow window.
        const narrow = W < 170, wall = HOME[1] - Math.round(Math.max(14, Math.min(30, (home.y - 109) / 2))), door = HOME[0] + (narrow ? -4 : -36);
        house(door, wall, {ivy: true});
        [[0, 8], [2, 15], [-1, 22]].forEach(([x, y], seed) => put('slab', door + x, wall + y, {seed}, {first: true}));  // Steps to the door
        put('tree', HOME[0] + (bridge.tiles > 3 ? 40 : 46), wall - 2, {size: 1.5, apples: true}, {shade: 20, wide: 24});
        put('mailbox', narrow ? HOME[0] - 21 : HOME[0] - 65, HOME[1] - 17, {}, {shade: 5, wide: 6});
        lantern(HOME[0] + (narrow ? 21 : 26), HOME[1] - 15, 42);
        lights.push({x: HOME[0], y: HOME[1], r: 46, much: 0.55});
        put('bush', door - 28, wall + 5, {seed: 22, bloom: bloomOf(mine)}, {shade: 4, wide: 14});
        if (!narrow) put('bush', door + 18, wall + 5, {seed: 24, bloom: bloomOf(theirs)}, {shade: 4, wide: 14});
        put('fence', HOME[0] + 21, wall - 24, {w: 68}, {shade: 4, wide: 66});
        put('rock', HOME[0] - 60, HOME[1] + 17, {seed: 1}, {shade: 4, wide: 12});
        put('tree', HOME[0] - 21, HOME[1] + 34, {seed: 3, size: 1.15}); put('fir', HOME[0] - 13, HOME[1] + 36, {seed: 1});
        put('tree', HOME[0] - 70, wall - 36, {seed: 3, size: 1.2}, {shade: 13, wide: 15});

        // The bridge, its lanterns, and the other land behind it
        const [x, y] = BRIDGE, {half, lamp} = bridge;
        put('deck', x, y + 34, {half}, {first: true});
        put('rail', x, y - 5, {half}); put('rail', x, y + 23, {half}, {isFront: true});
        [[-lamp, -17], [-lamp, 25], [lamp, -17], [lamp, 25]].forEach(([aside, down], i) => lantern(x + aside, y + down, 36, i));
        // Nothing is cut off by the edge of the window at the meeting: it fits, or it stands outside.
        const room = W / 4 - 9, edge = x + W / 4;
        put('snowman', room < lamp + 11 ? edge + 14 : x + Math.min(lamp + 20, room), y + 25, {scarf: theirs.color, dark: stage.mix(theirs.color, 'black', 0.25)}, {shade: 8, wide: 10});
        house(W >= 400 ? 601 : edge + 40, 408, {roof: BLUE, snow: true, seed: 7, w: 42});  // Somebody waits there, too. Only a large window shows it.
        house(284, 390, {roof: GOLD, seed: 5, w: 42});
        const pond = bridge.tiles * 8, north = Math.max(y - 42, HOME[1] - home.y / 2 + 9);
        put('lily', x - pond + 9, y + 32, {seed: 1, bloom: bloomOf(mine)}, {first: true}); put('lily', x - pond + 1, y + 36, {seed: 2}, {first: true});
        if (bridge.tiles > 1) {  // Where the lake is narrow, they would lie on the head of somebody who leaps.
            put('lily', x + pond - 4, north + 5, {seed: 3, bloom: bloomOf(theirs)}, {first: true}); put('lily', x + pond + 3, north, {seed: 2}, {first: true});
        }
        put('boat', x - 12, y - 62, {}, {shade: 5, wide: 18});

        // The letters of the map
        MAP.forEach((row, b) => [...row].forEach((letter, a) => {
            const [i, j] = [a + FIRST[0], b + FIRST[1]], [n, m] = [hash(i, j), hash(i + 300, j)], [left, foot] = [i * TILE + 8, (j + 1) * TILE];
            if (kindAt(i, j) === WET || ('#P'.includes(letter) && (kindAt(i + 1, j) === WET || kindAt(i - 1, j) === WET))) return;
            const [aside, down] = [Math.round((hash(i + 50, j) - 0.5) * 9), Math.round((hash(i, j + 50) - 0.5) * 7)];
            if (letter === '#') put('tree', left + aside, foot + down, {seed: Math.floor(n * 4), size: m < 0.4 ? 0.9 : m < 0.75 ? 1.05 : 1.2}, {shade: 13, wide: 15});
            else if (letter === 'P') put('fir', left + aside, foot + down, {seed: Math.floor(n * 3), snow: true}, {shade: 13, wide: 11});
            else if (kindAt(i, j) === KIND[',']) for (const back of [8, 0]) put('blades', left + Math.round((m - 0.5) * 7), foot - back + 1, {seed: Math.floor(hash(i, j * 2 + back) * 4)});
        }));
        places.sort((one, two) => Boolean(two.first) - Boolean(one.first) || one.y - two.y);
        return {places, lights, chimneys};
    }

    // ---------------- Ways and hops ----------------
    function along(points, far) {
        for (let i = 1; i < points.length; i += 1) {
            const [[x, y], [toX, toY]] = [points[i - 1], points[i]], long = Math.hypot(toX - x, toY - y);
            if (far <= long || i === points.length - 1) return [x + (toX - x) * (far / long), y + (toY - y) * (far / long)];
            far -= long;
        }
        return points[0];
    }
    // From 0 to 1 with a soft start and a soft end, and an even speed between them. The camera and those it follows do this.
    // With this share for the ends, the camera goes 10 px of the window in each picture: 600 px a second, without a jitter.
    const SOFT = 3 / 19, ramp = (k) => k ** 3 - k ** 4 / 2;
    const glide = (k) => (k < SOFT ? (ramp(k / SOFT) * SOFT) / (1 - SOFT) : k > 1 - SOFT ? 1 - (ramp((1 - k) / SOFT) * SOFT) / (1 - SOFT) : (k - SOFT / 2) / (1 - SOFT));
    function trip(points, start, end, hops, lift) {
        const long = points.slice(1).reduce((sum, [x, y], i) => sum + Math.hypot(x - points[i][0], y - points[i][1]), 0);
        return {points, start, end, hops, lift, hop: (end - start) / hops, at: (part) => along(points, glide(part / hops) * long)};
    }
    // Where somebody is on a trip. The feet stay on the ground for a moment between two hops.
    function hopping({start, hops, lift, hop, at}, t) {
        const part = Math.min(hops, Math.max(0, (t - start) / hop)), n = Math.min(hops - 1, Math.floor(part)), k = Math.min(1, Math.max(0, (part - n - 0.12) / 0.76));
        const [x, y] = at(n + k);
        return {x, y, lift: 4 * k * (1 - k) * lift, squash: part > 0 && part < hops && (k === 0 || k === 1) ? 1 : 0, n, k};
    }

    // When each part begins, in milliseconds
    const [WAVE, LEAVE, BACK, GO, MEET, GREET, ANSWER, GLOW, CROUCH, LEAP, LAND, BYE, PART, HERE, END] = [150, 440, 750, 1000, 2900, 2970, 3210, 3620, 3940, 4040, 4530, 4610, 4790, 6690, 6990];
    const TRAVEL = 1900, HOP = 190;  // How long the camera moves, and a hop on the spot takes
    // Whoever lands on the bridge lights the two lanterns on its side.
    const LAMPS = [GREET + HOP, GREET + HOP + 80, ANSWER + HOP, ANSWER + HOP + 80];

    // A smaller picture of a Pokémon that keeps its dark lines
    function smaller(stage, art, width) {
        const height = Math.max(1, Math.round((art.height * width) / art.width)), [kx, ky] = [art.width / width, art.height / height];
        const {data} = stage.context(art).getImageData(0, 0, art.width, art.height), target = stage.canvas(width, height), pen = stage.context(target);
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const found = [], all = Math.max(1, Math.round(kx) * Math.round(ky));
            for (let b = Math.floor(y * ky); b < Math.min(art.height, Math.max((y + 1) * ky, Math.floor(y * ky) + 1)); b += 1) for (let a = Math.floor(x * kx); a < Math.min(art.width, Math.max((x + 1) * kx, Math.floor(x * kx) + 1)); a += 1) {
                const n = (b * art.width + a) * 4;
                if (data[n + 3] > 120) found.push([data[n] * 0.3 + data[n + 1] * 0.59 + data[n + 2] * 0.11, n]);
            }
            if (found.length < all * 0.45) continue;
            const [, n] = found.sort(([one], [two]) => one - two)[Math.floor(found.length * 0.4)];
            pen.fillStyle = `rgb(${data[n]},${data[n + 1]},${data[n + 2]})`;
            pen.fillRect(x, y, 1, 1);
        }
        return target;
    }

    TradeShow.add('long-way', {
        title: 'The long way',
        cell: 4,
        length: 6990,  // As END
        rate: 60,

        load(stage) {
            const {W, H, home, light, mine, theirs, state, random} = stage;
            sheet = stage.canvas;
            const tiles = W >= 400 ? 5 : W >= 176 ? 3 : 1;
            bridge = {tiles, half: tiles * 8 + 9, lamp: tiles * 8 + (tiles > 1 ? 18 : 14)};
            arts.clear();
            kinds = layLand();
            const {places, lights, chimneys} = settle(stage), hours = state.hours = light ? ['morning', 'honey', 'rose'] : ['afternoon', 'sunset', 'night'];
            // The whole way is one picture. It exists once for each hour, and one fades into the next.
            const land = state.land = {left: HOME[0] * U - home.x, top: HOME[1] * U - home.y, w: W + (BRIDGE[0] - HOME[0]) * U, h: H};
            const floor = ground(stage.dither, land.left, land.top, land.w, land.h);
            const noons = hours.map((hour) => furnish(stage, floor, land, places, HOURS[hour].sun));
            state.maps = hours.map((hour, i) => illuminate(stage, noons[i], land, [0, 0, land.w, land.h], hour, lights, i > 1 ? 4 : 0));
            // Around the bridge, also with one, two, three and four lanterns
            const reach = bridge.lamp + 40, at = state.litAt = [Math.max(0, (BRIDGE[0] - reach) * U - land.left), Math.max(0, (BRIDGE[1] - 64) * U - land.top)];
            state.lit = [1, 2, 3, 4].map((burning) => illuminate(stage, noons[1], land, [...at, Math.min(land.w - at[0], reach * 2 * U), Math.min(H - at[1], 128 * U)], hours[1], lights, burning));
            Object.assign(state, {places, chimneys, scraps: new Map(), scene: stage.canvas(stage.fine.canvas.width, stage.fine.canvas.height)});

            // They stop beside each other in the middle of the bridge. In a narrow window two very wide ones are smaller for that.
            const room = W - 4, fit = Math.min(1, room / (mine.w + theirs.w + 2));
            state.fit = fit;
            if (fit < 1) for (const [name, mon] of [['mine', mine], ['theirs', theirs]]) state[`${name}Small`] = {art: smaller(stage, mon.art, Math.round((mon.w * stage.cell * fit) / 2)), unit: 2};
            const [one, two] = [(mine.w * fit) / 4, (theirs.w * fit) / 4], half = one + two + Math.min(tiles > 1 ? 13 : 7, (room - (mine.w + theirs.w) * fit) / 2) / 2;  // The light has room between them.
            const [left, right] = [BRIDGE[0] - half, BRIDGE[0] + half];
            state.spots = {mine: [left + one, right - one], theirs: [right - two, left + two]};
            const gate = [HOME[0] + Math.max(5, Math.min(26, W / 4 - mine.w / 4 - 4)), HOME[1]], lift = (mon) => 6 + mon.h * fit * 0.12;
            const spot = (name, i) => [state.spots[name][i], BRIDGE[1]], far = [BRIDGE[0] + 132, BRIDGE[1]];
            state.trips = {
                mine: [trip([HOME, gate], LEAVE, 690, 1, lift(mine)), trip([gate, ...ROAD, spot('mine', 0)], GO, MEET, 7, lift(mine)), trip([spot('mine', 1), far], PART + 130, 6900, 9, lift(mine))],
                theirs: [trip([far, spot('theirs', 0)], 170, MEET, 11, lift(theirs)), trip([spot('theirs', 1), ...[...ROAD].reverse(), HOME], PART, HERE, 7, lift(theirs))],
            };
            // The lighter one leaps over the other, as high as the window allows.
            state.leaper = mine.w * mine.h <= theirs.w * theirs.h * 1.2 ? 'mine' : 'theirs';
            const [over, under] = state.leaper === 'mine' ? [mine, theirs] : [theirs, mine];
            state.height = Math.max(8, Math.min(under.h * fit * 0.8 + 5, (BRIDGE[1] + arch(0)) * U - land.top - over.h * fit - 2));

            state.waves = [];  // Where waves come and go
            for (let i = 0; i < 90; i += 1) {
                const [x, y, phase, long] = [Math.floor(BRIDGE[0] + (random() - 0.5) * 220), Math.floor((land.top + random() * H) / U), random(), 3 + Math.floor(random() * 5)];
                if (share(WET, x, y - 7) > 0.8 && share(WET, x + long, y - 7) > 0.8 && share(WET, x + long + 4, y) > 0.8 && !(Math.abs(x - BRIDGE[0]) < bridge.half + 5 && y > BRIDGE[1] - 28 && y < BRIDGE[1] + 32)) state.waves.push({x, y, phase, long});
            }
            // Where and when a foot touches the ground, for leaves, for prints in the snow, and for the bridge, which gives way a little
            state.steps = Object.entries(state.trips).flatMap(([who, trips]) => trips.flatMap((way) => Array.from({length: way.hops}, (_, i) => {
                const [x, y] = way.at(i + 1);
                return {x, y, at: way.start + (i + 0.88) * way.hop, heavy: 0.7, wide: Math.max(1.5, stage[who].w * fit * 0.07), under: underfoot(x, y)};
            })));
            const landing = state.spots[state.leaper][1];
            state.steps.push({x: landing, y: BRIDGE[1], at: LAND, heavy: 1.7, under: 'planks'});
            for (const [who, i, start] of [['mine', 0, GREET], ['theirs', 0, ANSWER], ['mine', 1, BYE], ['theirs', 1, BYE]]) state.steps.push({x: state.spots[who][i], y: BRIDGE[1], at: start + HOP, heavy: 0.8, under: 'planks'});
            // Each of them in a shadow, and in the shine of the light between them
            state.toned = Object.fromEntries([['mine', mine], ['theirs', theirs]].map(([name, mon]) => {
                const tone = (color, amount) => ({art: stage.tinted((state[`${name}Small`] || mon).art, color, amount), unit: fit < 1 ? 2 : mon.unit});
                return [name, {dark: tone('#2a2050', 0.21), warm: tone('#ffe08c', 0.12)}];
            }));
            // Fireflies in the dark, butterflies by day. They keep away from the middle, where the Pokémon stands.
            const glow = stage.mix('#dcf26a', theirs.color, 0.3);
            state.glows = [3, 4.2, 5.6].map((r) => {
                const canvas = stage.canvas(12, 12), pen = stage.context(canvas);
                for (let y = 0; y < 12; y += 1) for (let x = 0; x < 12; x += 1) {
                    const away = Math.hypot(x - 5.5, y - 5.5);
                    pen.globalAlpha = away < 1 ? 1 : away < 1.8 ? 0.62 : 0.34;
                    pen.fillStyle = away < 1 ? (r > 4 ? '#ffffdc' : '#f2f7a4') : glow;
                    if (away < 1.8 || 1.1 - away / r > stage.dither(x, y)) pen.fillRect(x, y, 1, 1);
                }
                return canvas;
            });
            const clear = Math.min(24, W / 5);
            state.flies = Array.from({length: light ? 6 : 12}, (_, i) => ({
                x: HOME[0] + (i % 2 ? 1 : -1) * (clear + random() * Math.max(6, W / 4 - 4 - clear)), y: HOME[1] - 36 + random() * 40, phase: random() * 6.28, fast: 0.7 + random() * 0.5,
                wing: light && [['#ffe071', '#d89a5e'], ['#ffffff', '#b9a5d6'], [stage.mix(theirs.color, 'white', 0.35), theirs.color]][i % 3], from: HERE - 300, late: random() * 500,
            }));
            // The light between the two: where it waits, how far it leads the new one, and where it stays in the garden.
            const low = Math.min(mine.h, theirs.h) * fit;
            Object.assign(state, {hover: [(left + 2 * one + right - 2 * two) / 2, BRIDGE[1] + arch(0) - Math.max(6, Math.min(10, low * 0.3))], lead: (theirs.w * fit) / 4 + 9, over: state.leaper === 'theirs' ? Math.max(6, (mine.h * fit) / 2 - 4) : 0, high: Math.max(9, Math.min(22, theirs.h * fit * 0.36)), above: (theirs.h * fit) / 2 + 9, nest: [HOME[0] - Math.min(W / 4 - 6, theirs.w / 4 + 13), HOME[1] - 21]});
            state.halos = [5, 8, 12, 16, 20].map((r) => {
                const size = r * 2 + 2, canvas = stage.canvas(size, size), pen = stage.context(canvas);
                for (let y = 0; y < size; y += 1) for (let x = 0; x < size; x += 1) {
                    const away = Math.hypot(x - r - 0.5, y - r - 0.5), core = 1 + r / 11;
                    pen.globalAlpha = away < core ? 1 : away < core + 1.1 ? 0.8 : away < r * 0.55 ? 0.42 : 0.3;
                    pen.fillStyle = away < core ? '#fffef0' : away < core + 1.1 ? '#ffeb9c' : '#ffd27a';
                    if (away < core + 1.1 || 1.15 - away / r > stage.dither(x, y)) pen.fillRect(x, y, 1, 1);
                }
                return canvas;
            });
            // It calls others out of the lake, first those that are near.
            state.lights = [];
            for (let i = 0; i < 200 && state.lights.length < 18; i += 1) {
                const x = BRIDGE[0] + (random() - 0.5) * 2 * Math.min(W / 4 - 3, 78), top = land.top / U + 4, y = top + random() * (BRIDGE[1] - 24 - top);
                if (share(WET, x, y) < 0.85 || state.lights.some((other) => Math.hypot(other.x - x, other.y - y) < 9)) continue;
                const water = y + 8 < BRIDGE[1] - 30 && y + 8;  // Where it is mirrored. Not on the bridge.
                state.lights.push({x, y, phase: random() * 6.28, fast: 0.6 + random() * 0.4, from: GLOW - 150, late: Math.hypot(x - BRIDGE[0], y - BRIDGE[1]) * 6, water});
            }
        },

        // Where the camera is, in pixels of the fine layer, and which hours it is between
        look(stage, t) {
            const {state: {land}, span, ease} = stage, way = (BRIDGE[0] - HOME[0]) * U * 2;
            const [out, home] = [span(t, GO, GO + TRAVEL), span(t, PART, PART + TRAVEL)], coming = t >= PART;
            const aside = Math.round((glide(out) - glide(home)) * way);
            return {t, aside, x: land.left * 2 + aside, y: land.top * 2, hours: coming ? [1, 2] : [0, 1], k: ease.inOut(coming ? home : out)};
        },

        // A color of noon at this time of day
        tint({state}, {hours, k}, color) {
            const [one, two] = hours.map((i) => parts(turnOf(state.hours[i])(paint(color))));
            return `rgb(${one.map((part, i) => Math.round(part + (two[i] - part) * k)).join()})`;
        },

        // A part of the land at this time of day: x, y, w and h are pixels of its picture.
        land(stage, pen, cam, x, y, w, h, toX, toY) {
            const {maps, lit, litAt} = stage.state, {hours: [from, to], k, t} = cam;
            const copy = (picture, alpha, left = 0, top = 0) => {
                if (alpha <= 0) return;
                pen.globalAlpha = alpha;
                pen.drawImage(picture, x - left, y - top, w, h, toX, toY, w * 2, h * 2);
            };
            if (k < 1) copy(maps[from], 1);
            if (from === 1) copy(lit[3], k < 1 ? 1 : 0, ...litAt);
            copy(maps[to], k);
            if (to === 1 && t > LAMPS[0]) {
                const shares = LAMPS.map((start) => stage.span(t, start, start + 220)), whole = shares.lastIndexOf(1);
                lit.forEach((picture, i) => { if (i >= whole) copy(picture, shares[i], ...litAt); });
            }
            pen.globalAlpha = 1;
        },

        // How far the bridge gives way at a place, in pixels of the fine layer
        dip(stage, x, t) {
            let down = 0;
            if (onBridge(x)) for (const step of stage.state.steps) {
                const age = t - step.at;
                if (step.under === 'planks' && age >= 0 && age < 420) down += step.heavy * 4 * Math.cos(age / 62) * (1 - age / 420) * Math.exp(-(((x - step.x) / 24) ** 2));
            }
            return Math.round(down);
        },

        // A little block at a spot of the land. Its size is in pixels of the picture.
        dot(pen, cam, x, y, color, w = 1, h = w) {
            pen.fillStyle = color;
            pen.fillRect(Math.round(x * U) * 2 - cam.x, Math.round(y * U) * 2 - cam.y, w * 2, h * 2);
        },

        // This thing once more, cut out of the land as it is now, so that it stands in front of a Pokémon
        inFront(stage, cam, place, aside) {
            const {fine, state: {scraps, scene}} = stage, art = artOf(place), [w, h] = [art.width * 2, art.height * 2];
            if (!scraps.has(art)) scraps.set(art, stage.context(stage.canvas(w, h)));
            const pen = scraps.get(art), [left, top] = [(Math.round(place.x * U) - (art.width >> 1)) * 2 - cam.x, (Math.round(place.y * U) - art.height) * 2 - cam.y];
            const strip = 8 * U, isRail = place.art === 'rail';
            pen.globalCompositeOperation = 'copy';
            pen.drawImage(art, 0, 0, w, h);
            if (isRail) {  // It goes down with the planks.
                pen.clearRect(0, 0, w, h);
                pen.globalCompositeOperation = 'source-over';
                for (let x = 0; x < w; x += strip) pen.drawImage(art, x / 2, 0, strip / 2, art.height, x, this.dip(stage, (left + x + cam.x) / 4 + 2, cam.t), strip, h);
            }
            pen.globalCompositeOperation = 'source-in';
            pen.drawImage(scene, -left, -top);
            fine.drawImage(pen.canvas, left + aside * 2, top);
        },

        shadow({fine}, x, y, half) {
            fine.fillStyle = 'rgba(20, 18, 52, 0.36)';
            for (let i = -2; i <= 2; i += 1) {
                const across = Math.round((half * Math.sqrt(1 - (i / 2.6) ** 2)) / 2) * 2;
                fine.fillRect(Math.round(x) - across, Math.round(y) + (i - 2) * 2, across * 2, 2);
            }
        },

        // Where the feet of somebody are, in pixels of the fine layer. A bridge bends up, and gives way.
        feet(stage, cam, {x, y}) {
            return [x * 4 - cam.x, y * 4 - cam.y + (onBridge(x) ? arch(x - BRIDGE[0]) * 4 + Math.max(0, this.dip(stage, x, cam.t)) : 0)];
        },

        // A Pokémon, and what stands in front of it. `spots` are places on it that look different: in the shadow of
        // somebody who flies over it, or in the shine of the light. Each has a tone, a middle, half a width and half a height.
        walker(stage, cam, name, who, spots = []) {
            const {state, fine} = stage, mon = stage[name], {x, y, lift = 0, flip = false, squash = 0, size = 1, rustle = 0, degrees = 0} = who;
            const [atX, atY] = this.feet(stage, cam, who), small = size === state.fit && state[`${name}Small`];
            if (atX < -160 || atX > fine.canvas.width + 160) return;
            const how = {flip, wide: 1 + squash * 0.1, high: 1 - squash * 0.12, scale: small ? 1 : size, degrees};
            stage.pokemon(small || mon, atX / 2, atY / 2 - lift, how);
            for (const {tone, middle, half, tall, down = atY + (tall - mon.h * size * how.high * 2) * 0.9} of spots) {
                fine.save();
                fine.beginPath();
                const [left, top] = [middle, down].map((part) => Math.round(part / 4) * 4);
                for (let i = -tall; i < tall; i += 4) {
                    const share = Math.sqrt(1 - ((i + 2) / (tall + 1)) ** 2), across = Math.round((half * share) / 4) * 4, solid = tone === 'dark' ? Math.round((half * share * share * 0.7) / 4) * 4 : across;
                    fine.rect(left - solid, top + i, solid * 2, 4);
                    for (let a = solid; a < across; a += 4) for (const side of [left + a, left - a - 4]) if ((side + top + i) & 4) fine.rect(side, top + i, 4, 4);
                }
                fine.clip();
                stage.pokemon(state.toned[name][tone], atX / 2, atY / 2 - lift, how);
                fine.restore();
            }
            for (const place of state.places) {
                if (place.y <= y + 1.5 || place.y > y + 40 || Math.abs(place.x - x) > 70 || place.first || (place.art === 'rail' && !place.isFront)) continue;
                // Blades with the lantern in front of them must not move, or they would take a part of it along.
                const art = artOf(place), isLoose = place.art === 'blades' && Math.abs(place.x - x) < 14 && place.x < BRIDGE[0] - bridge.lamp - 14;
                if (place.y - art.height / U < y && Math.abs(place.x - x) < art.width / U / 2 + mon.w / 4) this.inFront(stage, cam, place, isLoose ? rustle : 0);
            }
        },

        // Where the two are, and what they do
        poses(stage, t) {
            const {state: {trips, spots, leaper, height, fit}, span, lerp, ease, theirs} = stage;
            const [own, other] = [trips.mine, trips.theirs].map((ways) => hopping(ways.findLast((way) => t >= way.start) || ways[0], t));
            for (const who of [own, other]) Object.assign(who, {size: fit, rustle: underfoot(who.x, who.y) !== 'grass' ? 0 : Math.floor(t / 70) % 2 ? 1 : -1});
            const jump = (who, from, to, high) => {
                if (t < from - 60 || t > to + 80) return;
                const k = span(t, from, to);
                Object.assign(who, {lift: 4 * k * (1 - k) * high, squash: k > 0 && k < 1 ? 0 : 0.9});
            };
            // It hops for the player, goes to the lamp, looks back at the house, waves with its whole body, and off it goes.
            own.flip = (t > LEAVE - 40 && t < BACK - 50) || t > GO - 50;
            jump(own, WAVE, WAVE + 230, 9);
            jump(own, BACK + 40, BACK + 210, 6);
            if (t >= MEET && t < trips.mine[2].start) {
                const crouch = Math.max(span(t, CROUCH, LEAP - 20), 0) * (1 - span(t, LEAP, LEAP + 50)), k = span(t, LEAP, LAND);
                for (const [who, name] of [[own, 'mine'], [other, 'theirs']]) if (name === 'mine' || t < PART) {
                    const [from, to] = spots[name], leaps = name === leaper;
                    Object.assign(who, {x: lerp(from, to, leaps ? k : ease.inOut(k)), y: BRIDGE[1], lift: leaps ? 4 * k * (1 - k) * height : 0});
                    if (leaps) who.degrees = Math.sign(to - from) * Math.round(Math.sin(k * Math.PI) * 4) * 6;  // It leans into its leap.
                    // The one below ducks, and slips through under the other.
                    who.squash = Math.max(t < MEET + 110 ? 1 - (t - MEET) / 110 : 0, leaps ? crouch * 1.5 : 2 * span(t, LEAP - 60, LEAP + 60) * (1 - span(t, LAND - 60, LAND + 70)), leaps && t >= LAND ? 1.3 * (1 - span(t, LAND, LAND + 130)) : 0);
                }
                // They look at each other, before and after. The last hop of both is the goodbye. Then the own one goes on.
                own.flip = t < LAND + 40 || t > PART + 60;
                other.flip = t >= LAND + 30;
                jump(own, GREET, GREET + HOP, 9);
                jump(other, ANSWER, ANSWER + HOP, 9);
                jump(own, BYE, BYE + HOP - 20, 9);
                if (t < PART) jump(other, BYE + 10, BYE + HOP - 10, 9);
            }
            if (t >= PART) other.flip = false;
            if (t >= PART) {  // The last hop brings it to the size that it has in the end.
                const last = theirs.isBall ? 0.5 : 1;
                other.size = t >= HERE ? last : other.n === 6 ? lerp(fit, last, other.k) : fit;
                if (t >= HERE) other.squash = (1 - span(t, HERE, HERE + 240)) * Math.cos(span(t, HERE, HERE + 240) * 4.7);
            }
            return {own, other};
        },

        play(stage, t) {
            const {fine, state} = stage, cam = this.look(stage, t), {own, other} = this.poses(stage, t);
            this.world(stage, cam, t);
            fine.drawImage(state.scene, 0, 0);
            const both = [['mine', own], ['theirs', other]], isOver = t > LEAP && t < LAND;
            if (state.leaper === 'mine') both.reverse();  // The one that leaps is in front.
            for (const [name, who] of both) this.shadow(stage, ...this.feet(stage, cam, who), stage[name].w * who.size * 0.72 * (1 - (who.lift || 0) * 0.009));
            const [[low, below], [high, above]] = both, shine = this.spark(stage, t), warm = [];
            if (t > GLOW - 200) for (const reach of [11, 17, 24]) warm.push({tone: 'warm', middle: shine.x * 4 - cam.x, down: shine.y * 4 - cam.y, half: reach * 4 * shine.shine, tall: Math.round(reach * shine.shine) * 4});
            const dark = isOver && Math.abs(above.x - below.x) * 2 < stage[high].w + 30 ? [{tone: 'dark', middle: above.x * 4 - cam.x, half: Math.max(stage[high].w * 0.8, stage[low].w * 0.55) * above.size, tall: 12}] : [];
            this.walker(stage, cam, ...both[0], [...warm, ...dark]);
            this.walker(stage, cam, ...both[1], warm);
            this.leaves(stage, cam, t);
            this.guide(stage, fine, cam, t);
            this.flies(stage, fine, cam, t, state.flies);
        },

        // Where the light is that rises between them, and how strong it shines, from 0 to 1
        spark(stage, t) {
            const {state: {land, hover, lead, high, above, nest, over, trips: {theirs: [, way]}}, span, lerp, ease, clamp} = stage;
            // The new one follows it. If it leaps, the light flies ahead over the head of the other one, or else low, under the feet.
            const leaps = over > 0, rise = ease.inOut(span(t, GREET + HOP - 20, GLOW)), home = ease.inOut(leaps ? span(t, CROUCH, LAND - 120) : span(t, LEAP + 60, LAND + 100)), stay = ease.inOut(span(t, HERE - 350, HERE + 900));
            const [atX, atY] = way.at(clamp((t - PART) / way.hop, 0, way.hops));
            // In a narrow window there is no room ahead of a large one, so there it flies above its head.
            const left = Math.max(atX - lead, this.look(stage, t).x / 4 + 7), squeezed = ease.inOut(clamp((left - atX + lead) / 9));
            const ahead = [left, Math.max(land.top / U + 5, atY - lerp(high, above, squeezed) + (onBridge(atX) ? arch(atX - BRIDGE[0]) : 0))];
            let [x, y] = [lerp(BRIDGE[0], hover[0], rise) + Math.sin(rise * 5) * 4 * (1 - rise), lerp(BRIDGE[1] + 38, hover[1], rise)];
            [x, y] = [lerp(x, ahead[0], home), Math.max(land.top / U + 5, lerp(y, ahead[1], home) - Math.sin(home * Math.PI) * over)];
            [x, y] = [lerp(x, nest[0], stay), lerp(y, nest[1], stay)];
            const calm = Math.max(home, 0.3);
            return {x: x + Math.sin(t / 620) * 2 * calm, y: y + Math.cos(t / 470) * 1.5 * calm, shine: Math.max(0.05, rise * 0.6 + 0.4 * ease.inOut(span(t, GLOW - 250, GLOW + 200)) - 0.42 * home + Math.sin(t / 260) * 0.06)};
        },
        guide(stage, pen, cam, t) {
            if (t < GREET + HOP) return;
            const {x, y, shine} = this.spark(stage, t), {halos} = stage.state, halo = halos[Math.max(0, Math.min(4, Math.round(shine * 4)))], size = halo.width;
            pen.drawImage(halo, Math.round((x * 4 - cam.x) / 2) * 2 - size, Math.round((y * 4 - cam.y) / 2) * 2 - size, size * 2, size * 2);
        },

        // The land with everything in it that moves by itself
        world(stage, cam, t) {
            const {state} = stage, {scene, waves, land} = state, pen = stage.context(scene);
            this.land(stage, pen, cam, 0, 0, land.w, land.h, -cam.aside, 0);
            // The planks give way under a step.
            const top = Math.max(0, (BRIDGE[1] - 30) * U - land.top);
            for (let x = BRIDGE[0] - bridge.half; x < BRIDGE[0] + bridge.half; x += 4) {
                const down = this.dip(stage, x + 2, t);
                if (down) this.land(stage, pen, cam, x * U - land.left, top, 4 * U, 54 * U, x * 4 - cam.x, top * 2 + down);
            }
            const [light, bright] = [WATER[2], WATER[3]].map((color) => this.tint(stage, cam, color));
            for (const {x, y, phase, long} of waves) {
                const part = (t / 2600 + phase) % 1, size = Math.round(long * U * Math.sin((part / 0.6) * Math.PI));
                if (part > 0.6 || size < 1) continue;
                this.dot(pen, cam, x + part * 5, y, light, size, 1);
                if (size > 3) this.dot(pen, cam, x + part * 5 + 1, y - 0.5, part > 0.22 && part < 0.38 ? bright : light, size - 2, 1);
            }
            this.prints(stage, pen, cam, t);
            this.smoke(stage, pen, cam, t);
            this.flies(stage, pen, cam, t, state.lights);
        },

        // Two feet in the snow for every hop: a hollow with a shadow in it, and light on its lower edge
        prints(stage, pen, cam, t) {
            const [dark, deep, edge] = [this.tint(stage, cam, SNOW[2]), stage.mix(this.tint(stage, cam, SNOW[2]), '#4a4486', 0.22), this.tint(stage, cam, SNOW[3])];
            for (const {x, y, at, under, wide} of stage.state.steps) if (under === 'snow' && t >= at) for (const side of [-1, 1]) {
                const [left, top] = [x + side * wide - 1.5, y - 1.5 + side * 0.5];
                this.dot(pen, cam, left + 0.5, top, deep, 4, 1);
                this.dot(pen, cam, left, top + 0.5, dark, 6, 2);
                this.dot(pen, cam, left + 0.5, top + 1.5, dark, 4, 1);
                this.dot(pen, cam, left + 1, top + 2, edge, 3, 1);
            }
        },

        smoke(stage, pen, cam, t) {
            const [color, dim] = [this.tint(stage, cam, '#eef1f8'), this.tint(stage, cam, '#c3cbe0')];
            stage.state.chimneys.forEach(([x, y], n) => {
                if (x * 4 < cam.x - 80 || x * 4 > cam.x + pen.canvas.width + 80) return;
                for (let i = 0; i < 6; i += 1) {
                    const part = (t / 5200 + i / 6 + n * 0.17) % 1, r = (1.4 + part * 3.4) * U, [cx, cy] = [x + Math.sin(part * 6 + n) * 1.6 + part * 13, y - part * 32];
                    for (let b = Math.ceil(-r); b <= r; b += 1) for (let a = Math.ceil(-r); a <= r; a += 1) {
                        if (a * a + b * b > r * r || (part > 0.4 && stage.dither(a + 40, b + 40) < (part - 0.4) * 1.7)) continue;
                        this.dot(pen, cam, cx + a / U, cy + b / U, a + b > r * 0.5 ? dim : color);
                    }
                }
            });
        },

        // Leaves fly up where somebody lands in the tall grass.
        leaves(stage, cam, t) {
            const [color, dark] = [this.tint(stage, cam, TALL[3]), this.tint(stage, cam, TALL[2])];
            for (const {x, y, at, under, wide} of stage.state.steps) {
                const age = (t - at) / 480;
                if (under !== 'grass' || age <= 0 || age >= 1) continue;
                for (let i = 0; i < 6; i += 1) {
                    const n = hash(i, Math.round(at)), out = (i % 2 ? 1 : -1) * (wide * 3.7 + n * 3 + age * (4 + n * 6));
                    this.dot(stage.fine, cam, x + out, y - 4 - (9 + n * 12) * 4 * age * (1 - age), i % 3 ? color : dark, age < 0.7 ? 2 : 1, 1);
                }
            }
        },

        // Small lights in the garden, and butterflies there by day. The lights over the water are behind the bridge, so they come first.
        flies(stage, pen, cam, t, flies) {
            const {state, ease, span} = stage;
            for (const {x, y, phase, fast, wing, from, late, water} of flies) {
                const out = ease.out(span(t, from + late, from + late + 500));
                if (!out) continue;
                const [atX, atY] = [x + Math.sin((t / 1900) * fast + phase) * 7 + Math.sin(t / 900 + phase * 2) * 1.5, y + (1 - out) * 12 + Math.cos((t / 1500) * fast + phase * 3) * 5];
                if (wing) {
                    const wings = [['##.##', '##o##', '.dod.'], ['.#.#.', '.#o#.', '.dod.'], ['..#..', '.##..', '.od..']][Math.floor(t / 130 + phase * 5) % 3];
                    wings.forEach((row, b) => [...row].forEach((mark, a) => { if (mark !== '.') this.dot(pen, cam, atX + a / 2, atY + b / 2, mark === 'o' ? '#3a2d52' : wing[mark === '#' ? 0 : 1]); }));
                } else {
                    const shine = (0.55 + 0.6 * Math.sin((t / 1100) * fast + phase * 4)) * out;
                    if (water && shine > 0.3) this.dot(pen, cam, atX - 0.5, water + (water - atY) * 0.25, '#ffe9a0', shine > 0.7 ? 3 : 2, 1);
                    if (shine > 0.12) pen.drawImage(state.glows[shine > 0.8 ? 2 : shine > 0.4 ? 1 : 0], Math.round(atX * U) * 2 - cam.x - 12, Math.round(atY * U) * 2 - cam.y - 12, 24, 24);
                }
            }
        },

        still(stage) { this.rest(stage, 0); },
        // Smoke, fireflies, waves if the lake is in the picture: the garden lives on for as long as the window is open.
        rest(stage, t) {
            const cam = this.look(stage, END), {home, theirs, fine} = stage;
            this.world(stage, cam, END + t);
            fine.drawImage(stage.state.scene, 0, 0);
            this.shadow(stage, home.x * 2, home.y * 2, theirs.w * (theirs.isBall ? 0.5 : 1) * 0.72);
            this.guide(stage, fine, cam, END + t);
            this.flies(stage, fine, cam, END + t, stage.state.flies);
        },
    });
})();
