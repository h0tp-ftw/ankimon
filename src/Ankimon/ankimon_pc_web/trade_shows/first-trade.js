// The first trade: the window has only the four greens of the first handheld games. Two handhelds hang together
// by a cable. The own Pokémon looks back, jumps into its screen and runs through the cable as a lump. In the
// middle the cable opens, into a round hole with a rim of twisted threads: inside, each of the two has a wire of its own, and they stand
// face to face. The new one jumps out onto the desk, and from its feet the first real color floods the green world.
(() => {
    'use strict';

    const GREENS = ['#0f2f1c', '#2f6338', '#8bad3a', '#d3e076'];  // From dark to light
    // Everything is painted twice with the same strokes: in greens and in color. So each paint has
    // its color at night, its color by day, and its green at night and by day.
    const PAINTS = {
        line: ['#1f1b45', '#3a3763', 0, 0],
        wall: ['#25aaa6', '#9ce9de', 1, 3], paper: ['#45c4ba', '#7edccf', 0, 2],
        frame: ['#fff0dc', '#ffffff', 2, 3], frameLight: ['#ffffff', '#ffffff', 3, 3], frameDark: ['#e0ab9c', '#e6c6bd', 1, 2],
        cloth: ['#ff6f61', '#ff8a78', 2, 2], clothLight: ['#ff9d8a', '#ffb3a0', 3, 3], clothDark: ['#c93f5e', '#e0606a', 1, 1],
        wood: ['#ffb87c', '#ffc791', 2, 2], woodLight: ['#ffd9a3', '#ffe0b3', 3, 3], woodDark: ['#e68a5c', '#eda06c', 1, 1],
        drawer: ['#f2645a', '#ff8574', 1, 1], drawerLight: ['#ff9080', '#ffad9c', 2, 2], drawerDark: ['#b53a55', '#d25b62', 0, 0],
        bezel: ['#3a3666', '#57538a', 0, 1], bezelLight: ['#5c5896', '#7b77b0', 1, 2],
        shellA: ['#fff3df', '#fffaf0', 2, 2], shellALight: ['#ffffff', '#ffffff', 3, 3], shellADark: ['#d9b9ac', '#dfc8bd', 1, 1],
        shellB: ['#8a78f2', '#9a8bf5', 2, 2], shellBLight: ['#beb0ff', '#cbc1ff', 3, 3], shellBDark: ['#5945b8', '#6b5ac8', 1, 1],
        key: ['#46427a', '#5f5b94', 0, 0], keyLight: ['#726dab', '#8b87bf', 1, 1],
        cable: ['#ffc93c', '#ffc53a', 2, 1], cableLight: ['#fff0a8', '#fff2b8', 3, 2], cableDark: ['#d98a2b', '#d9902f', 1, 0], pulse: ['#ffffff', '#ffffff', 3, 3],
        leaf: ['#4ccf7c', '#6ad486', 2, 1], leafDark: ['#1f8f6d', '#38a873', 0, 0],
        far: ['#26509a', '#b4e8d2', 0, 2], near: ['#1a3678', '#7ed28c', 0, 1], glow: ['#ffd861', '#ffffff', 3, 3], bead: ['#d4f0ff', '#ffffff', 2, 2], rain: ['#7fb6ff', '#e4f8ff', 1, 2],
        red: ['#ff5f5a', '#ff6f66', 2, 2], blue: ['#4aa4ff', '#54aaff', 1, 1], yellow: ['#ffd34d', '#ffd34d', 3, 3], steel: ['#a9b4dc', '#b9c2e4', 2, 1],
        air: ['#6fd0ff', '#6fd0ff', 3, 3], haze: ['#d2f5ff', '#d2f5ff', 3, 3], hill: ['#8fe39a', '#8fe39a', 2, 2], grass: ['#57c765', '#57c765', 2, 2], grassLight: ['#a8ee7a', '#a8ee7a', 3, 3], grassDark: ['#2f9a5b', '#2f9a5b', 1, 1],
    };
    // When each part begins, in milliseconds
    const [STEP, FAREWELL, JUMP, INSIDE, LEAVE, RUN, OPEN, ENTER, MEET, PASS, CLOSE, RISE, BACK, LEAP, LAND, WAVE, FULL, END] =
        [600, 820, 1360, 1710, 1870, 2060, 2330, 2780, 2960, 3680, 3950, 4210, 4320, 4730, 5090, 5200, 6200, 6900];

    const PLUG = 6;  // How far the plugs of the cable stand out
    const TILE = 112;  // The threads and the woven shield of the cable repeat after so many cells.
    const RING = 6, BAND = 36;  // The dots of the flood of color, and how wide its edge is
    // Threads that go over and under each other, 16 by 16 cells, as levels of green
    const WEAVE = [...Array(256).keys()].map((i) => {
        const [x, y] = [i % 16, Math.floor(i / 16)], [a, b] = [(x + y) % 16, (x - y + 16) % 16], over = (Math.floor(a / 8) + Math.floor(b / 8)) % 2;
        const [across, along] = over ? [a % 8, b % 8] : [b % 8, a % 8];
        return across === 0 || across === 7 ? 0 : across < 4 && along > 1 && along < 6 ? 2 : 1;
    });
    const DOTS = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];  // As stage.dither, in whole numbers
    const seeded = (seed) => () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };

    // Shapes in whole cells
    function brush(pen, ink) {
        const box = (x, y, w, h, color) => { pen.fillStyle = ink(color); pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };
        const disc = (x, y, r, color) => {
            pen.fillStyle = ink(color);
            for (let row = -Math.floor(r); row <= r; row += 1) {
                const half = Math.floor(Math.sqrt(r * r - row * row) + 0.35);
                pen.fillRect(Math.round(x) - half, Math.round(y) + row, half * 2 + 1, 1);
            }
        };
        // A box with stepped corners
        const slab = (x, y, w, h, r, color) => {
            pen.fillStyle = ink(color);
            for (let row = 0; row < h; row += 1) {
                const deep = Math.max(r - row, r - (h - 1 - row), 0);
                const inset = deep ? Math.round(r - Math.sqrt(Math.max(0, r * r - (deep - 0.5) ** 2))) : 0;
                pen.fillRect(Math.round(x) + inset, Math.round(y) + row, Math.round(w) - inset * 2, 1);
            }
        };
        const shape = (points, color) => {  // Any outline, filled row by row
            pen.fillStyle = ink(color);
            const [top, bottom] = [Math.floor(Math.min(...points.map(([, y]) => y))), Math.ceil(Math.max(...points.map(([, y]) => y)))];
            for (let y = top; y <= bottom; y += 1) {
                const cuts = [];
                points.forEach(([x1, y1], i) => {
                    const [x2, y2] = points[(i + 1) % points.length], at = y + 0.5;
                    if ((y1 <= at) !== (y2 <= at)) cuts.push(x1 + ((at - y1) / (y2 - y1)) * (x2 - x1));
                });
                cuts.sort((a, b) => a - b);
                for (let i = 0; i + 1 < cuts.length; i += 2) pen.fillRect(Math.round(cuts[i]), y, Math.max(1, Math.round(cuts[i + 1]) - Math.round(cuts[i])), 1);
            }
        };
        const rod = (x1, y1, x2, y2, r, color) => {
            const steps = Math.ceil(Math.hypot(x2 - x1, y2 - y1));
            for (let i = 0; i <= steps; i += 1) disc(x1 + ((x2 - x1) * i) / steps, y1 + ((y2 - y1) * i) / steps, r, color);
        };
        return {box, disc, slab, shape, rod, ink, pen};
    }

    // ---------------- The still world ----------------
    // Sizes and places, in cells. In a tall window the two stand on the sill, as there is no room beside the new one.
    function measure({W, H, home, foot, clamp}) {
        const tall = W < H, wide = tall ? clamp(Math.floor((W - 19) / 2), 38, 74) : clamp(Math.round(Math.min(W * 0.255, H * 0.42)), 44, 100);
        const gap = tall ? clamp(W - 2 * wide - 6, 12, 40) : clamp(Math.round(W * 0.36), 70, 165), middle = home.x;
        const base = tall ? home.y - Math.round(H * 0.26) : home.y - 6, high = Math.min(Math.round(wide * 1.37), base - (tall ? 15 : 27)), k = wide / 78, top = base - high;
        const screen = {x: tall ? 4 : Math.round(7 * k) + 1, y: tall ? 7 : Math.round(11 * k)};
        screen.w = wide - 2 * screen.x; screen.h = tall ? Math.min(Math.round(screen.w * 0.94), high - 25) : Math.round(screen.w * 0.88);
        const desk = tall ? home.y - 16 : base - Math.round(H * 0.07), edge = Math.min(H - 10, Math.max(foot + 3, home.y + 15));
        const left = Math.round(middle - gap / 2 - wide), right = Math.round(middle + gap / 2), port = Math.round(wide * 0.7);
        const pane = tall ? {w: W - 24, top: 8, h: base - 13} : {w: Math.round(gap * 0.84), top: Math.round(H * 0.1)};
        if (!tall) pane.h = desk - pane.top - Math.round(H * 0.09);
        pane.left = middle - Math.round(pane.w / 2);
        // The cable hangs over the head of the largest Pokémon.
        return {tall, wide, high, gap, middle, base, k, screen, desk, edge, left, right, top, pane, ports: [left + port, right + wide - port], sag: tall ? top + 3 : Math.min(top + Math.round(high * 0.24), home.y - 73)};
    }

    function paintWall(stage, at, b) {
        const {H, W} = stage, {pane, middle, desk, tall} = at, {box, slab, disc, pen} = b, {left, top, w, h} = pane;
        box(0, 0, W, desk, 'wall');
        for (let y = 5, row = 0; y < desk; y += 9, row += 1) for (let x = (row % 2) * 9 + (middle % 18) - 18; x < W; x += 18) {
            for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) box(x + dx, y + dy, 1, 1, 'paper');
        }
        // The window: a frame, a row of small panes over a large one, all of them holes, and the sill
        slab(left - 6, top - 6, w + 12, h + 12, 2, 'line');
        slab(left - 5, top - 5, w + 10, h + 10, 1, 'frame');
        box(left - 5, top - 5, w + 10, 1, 'frameLight'); box(left - 5, top - 5, 1, h + 10, 'frameLight');
        box(left - 1, top - 1, w + 2, h + 2, 'frameDark');
        pen.clearRect(left, top, w, h);
        const bar = Math.round(h * 0.24);
        for (const share of [1 / 3, 2 / 3]) { const x = left + Math.round(w * share) - 1; box(x, top, 3, bar, 'frame'); box(x + 2, top, 1, bar, 'frameDark'); }
        box(left, top + bar, w, 4, 'frame'); box(left, top + bar, w, 1, 'frameLight'); box(left, top + bar + 3, w, 1, 'frameDark');
        const ledge = tall ? W : w + 24, from = middle - Math.round(ledge / 2);
        slab(from - 1, top + h + 3, ledge + 2, tall ? 10 : 7, 1, 'line');
        box(from, top + h + 4, ledge, tall ? 7 : 4, 'frame'); box(from, top + h + 4, ledge, 1, 'frameLight'); box(from, top + h + (tall ? 9 : 7), ledge, tall ? 3 : 1, 'frameDark');
        if (!tall) for (let x = from + 2; x < from + ledge; x += 2) box(x, top + h + 10, 1, 1, 'paper');
        // Curtains, held by a ribbon. The folds run together there.
        const long = h + (tall ? 8 : 14), full = Math.round(stage.clamp(w * 0.26, 12, 34));
        for (const side of [-1, 1]) {
            const outer = side < 0 ? left - 9 : left + w + 8;
            for (let y = 0; y < long; y += 1) {
                const part = y / long, tie = 0.62;
                const span = Math.round(part < tie ? full - (full - 7) * (part / tie) ** 2.2 : 7 + (full * 0.62 - 7) * Math.sin(((part - tie) / (1 - tie)) * 1.5));
                for (let i = 0; i <= span; i += 1) {
                    const fold = ((i / (span + 1)) * 4) % 1;
                    box(outer - side * i, top - 7 + y, 1, 1, i === span || i === 0 || y === long - 1 ? 'line' : fold < 0.28 ? 'clothLight' : fold < 0.68 ? 'cloth' : 'clothDark');
                }
            }
            const knot = top - 7 + Math.round(long * 0.62);
            for (let i = 0; i <= 8; i += 1) box(outer - side * i, knot - 1, 1, 4, i % 8 ? 'yellow' : 'line');
        }
        box(left - 15, top - 10, w + 30, 3, 'line'); box(left - 14, top - 10, w + 28, 2, 'frame'); box(left - 14, top - 9, w + 28, 1, 'frameDark');
        for (const x of [left - 16, left + w + 15]) { disc(x, top - 9, 2.4, 'line'); disc(x, top - 9, 1.4, 'yellow'); }
        // Pictures on the wall, where there is room for them
        const poster = (x, y, draw) => {
            box(x - 1, y - 1, 32, 42, 'line'); box(x, y, 30, 40, 'frameLight'); draw(x + 2, y + 2);
            for (const dx of [-2, 27]) box(x + dx, y - 2, 5, 3, 'yellow');
        };
        if (at.left > 44) {
            poster(at.left - 42, Math.round(H * 0.2), (x, y) => {
                box(x, y, 26, 36, 'blue'); disc(x + 17, y + 11, 5.4, 'yellow');
                b.shape([[x, y + 36], [x, y + 25], [x + 9, y + 14], [x + 18, y + 27], [x + 21, y + 23], [x + 26, y + 29], [x + 26, y + 36]], 'leafDark');
                b.shape([[x + 5, y + 19], [x + 9, y + 14], [x + 13, y + 20], [x + 10, y + 19], [x + 8, y + 21]], 'frameLight');
                box(x, y + 31, 26, 5, 'leaf');
            });
            poster(at.right + at.wide + 12, Math.round(H * 0.32), (x, y) => {  // A planet with a ring
                box(x, y, 26, 36, 'key'); disc(x + 13, y + 17, 7.4, 'cloth'); disc(x + 11, y + 15, 4.4, 'clothLight');
                b.rod(x + 3, y + 22, x + 23, y + 12, 1, 'yellow'); disc(x + 14, y + 13, 3.4, 'cloth');
                for (const [dx, dy] of [[4, 5], [21, 6], [6, 30], [20, 28], [13, 4]]) box(x + dx, y + dy, 1, 1, 'frameLight');
            });
        }
    }

    function paintDesk(stage, at, b) {
        const {H, W} = stage, {desk, edge, base, wide} = at, {box, disc} = b, random = seeded(11);
        box(0, desk, W, edge - desk, 'wood');
        box(0, desk, W, 1, 'line'); box(0, desk + 1, W, 1, 'woodLight');
        for (let y = desk + 5, i = 0; y < edge - 2; y += 6 + i * 3, i += 1) {  // Boards that become wider toward us, with their grain
            box(0, y, W, 1, 'woodDark');
            for (let n = 0; n < W / 34; n += 1) box(random() * W, y + 2 + random() * (4 + i * 2), 6 + random() * 16, 1, random() < 0.5 ? 'woodDark' : 'woodLight');
        }
        if (!at.tall) for (const x of [at.left, at.right]) {  // Both stand firmly on it.
            box(x + 3, base - 2, wide - 2, 4, 'woodDark'); box(x + 6, base + 2, wide - 4, 1, 'woodDark'); box(x + 4, base, wide - 8, 1, 'line');
        }
        box(0, edge - 2, W, 2, 'woodLight'); box(0, edge, W, H - edge, 'drawer'); box(0, edge, W, 1, 'line'); box(0, edge + 1, W, 2, 'drawerDark');
        for (let x = at.middle - 48; x > -96; x -= 96) for (const from of [x, at.middle * 2 - x - 96]) {
            box(from + 3, edge + 6, 90, 1, 'line'); box(from + 3, edge + 6, 1, 40, 'line'); box(from + 92, edge + 6, 1, 40, 'line'); box(from + 4, edge + 7, 88, 1, 'drawerLight');
            disc(from + 48, edge + 14, 3, 'line'); disc(from + 48, edge + 14, 2, 'yellow');
        }
    }

    // A handheld of our own: a round dial, two keys side by side, holes to hear it, and a socket on top
    function paintHandheld(at, b, side, colors) {
        const {wide, high, k, screen} = at, {box, disc, slab} = b, shell = side < 0 ? 'shellA' : 'shellB';
        const [x, y] = [2, 5], port = x + at.ports[side < 0 ? 0 : 1] - (side < 0 ? at.left : at.right);  // Room for the socket on top
        slab(port - 8, y - 4, 17, 9, 3, 'line'); slab(port - 7, y - 3, 15, 9, 2, 'key'); box(port - 5, y - 3, 11, 1, 'keyLight');
        slab(x, y, wide, high, 8, 'line');
        slab(x + 1, y + 1, wide - 2, high - 2, 7, `${shell}Dark`);
        slab(x + 1, y + 1, wide - 4, high - 5, 7, `${shell}Light`);
        slab(x + 2, y + 2, wide - 5, high - 6, 7, shell);
        const bottom = screen.y + screen.h, rim = at.tall ? 2 : 4;
        slab(x + screen.x - rim - 1, y + screen.y - rim - 1, screen.w + rim * 2 + 2, screen.h + rim * 2 + 3, 4, `${shell}Dark`);
        slab(x + screen.x - rim, y + screen.y - rim, screen.w + rim * 2, screen.h + rim * 2 + 1, 3, 'line');
        slab(x + screen.x - rim + 1, y + screen.y - rim + 1, screen.w + rim * 2 - 2, screen.h + rim * 2 - 1, 2, 'bezel');
        box(x + screen.x - 2, y + screen.y - rim + 1, screen.w + 4, 1, 'bezelLight');
        if (rim > 2) for (let i = 0; i < 3; i += 1) box(x + screen.x + screen.w - 3 - i * 4, y + bottom + 1, 3, 1, ['red', 'yellow', 'blue'][i]);
        // The dial, the keys and the holes share what is left below the screen.
        const room = high - bottom - rim * 2, line = y + bottom + rim + 2 + Math.round(room * 0.42), r = Math.min(11 * k, room * 0.38);
        const [dial, keys] = [x + Math.round(wide * 0.27), x + Math.round(wide * 0.73)];
        disc(dial, line, r + 1, `${shell}Dark`);
        const [arm, thick] = [Math.round(r - 0.5), Math.max(1, Math.round(r * 0.3))];
        box(dial - arm - 1, line - thick - 1, arm * 2 + 3, thick * 2 + 3, 'line'); box(dial - thick - 1, line - arm - 1, thick * 2 + 3, arm * 2 + 3, 'line');
        box(dial - arm, line - thick, arm * 2 + 1, thick * 2 + 1, 'key'); box(dial - thick, line - arm, thick * 2 + 1, arm * 2 + 1, 'key');
        box(dial - arm, line - thick, arm * 2 + 1, 1, 'keyLight'); box(dial - thick, line - arm, thick * 2 + 1, 1, 'keyLight');
        const q = Math.max(3, r * 0.48);
        for (const [dx, dy, name] of [[-q - 1.5, 2, 'one'], [q + 1.5, -2, 'two']]) {
            disc(keys + dx, line + dy + 1, q + 1.2, 'line'); disc(keys + dx, line + dy, q + 0.4, colors[name]); box(keys + dx - q * 0.5, line + dy - q * 0.6, 2, 1, 'frameLight');
        }
        if (at.tall) return;
        for (let i = 0; i < 4; i += 1) for (let n = 0; n < 2; n += 1) box(x + wide - 11 - i * 4, y + high - 11 + n * 3, 2, 1, `${shell}Dark`);
        for (const n of [0, 1]) box(x + wide * 0.36 + n * 9 * k, y + high - 9, 6 * k, 2, 'key');
    }

    // What an empty screen shows: a meadow, and the place where one of them stands
    function paintMeadow(stage, at, b) {
        const {w, h} = at.screen, {box, disc} = b, ground = Math.round(h * 0.8);
        box(0, 0, w, h, 'air');
        for (let y = Math.round(h * 0.25); y < ground; y += 1) for (let x = 0; x < w; x += 1) if ((y / h - 0.25) * 1.6 > stage.dither(x, y)) box(x, y, 1, 1, 'haze');
        for (let x = 0; x < w; x += 1) box(x, ground - 4 - 3 * Math.sin(x / 7 + 1) - 2 * Math.sin(x / 3.1), 1, 12, 'hill');
        for (const [x, y, r] of [[0.16, 0.2, 2.6], [0.24, 0.17, 3.6], [0.33, 0.21, 2.4]]) disc(w * x, h * y, r, 'frameLight');
        box(0, ground, w, h - ground, 'grass'); box(0, ground, w, 1, 'grassLight');
        const [cx, cy, half] = [w / 2 - 0.5, h - 5, w * 0.42];
        for (let row = -3; row <= 3; row += 1) for (let i = Math.floor(-half); i <= half; i += 1) {
            const far = Math.hypot(i / half, row / 3.6);
            if (far <= 1) box(cx + i, cy + row, 1, 1, far > 0.85 && row > 0 ? 'grassDark' : 'grassLight');
        }
    }

    // What is behind the panes: houses in the rain, or hills on a bright day
    function paintOutside(stage, at, b, look) {
        const {light, W} = stage, {pane, middle, desk} = at, {box, shape} = b, random = seeded(5), [left, bottom] = [pane.left, pane.top + pane.h + 1];
        const stops = look === 'green' ? [[0, light ? GREENS[3] : GREENS[0]], [0.75, light ? GREENS[3] : GREENS[0]], [1, light ? GREENS[2] : GREENS[1]]]
            : light ? [[0, '#4fb8f2'], [0.5, '#96dcfb'], [1, '#e6fbff']] : [[0, '#152a72'], [0.55, '#2a57ad'], [1, '#5f9fe0']];
        b.pen.drawImage(stage.sky(stops, bottom, W), 0, 0);
        if (light) (look === 'green' ? [GREENS[2], GREENS[3], GREENS[2]] : ['#ff9c9c', '#ffd08a', '#fff3a0', '#a8e8b0', '#9cc8ff']).forEach((color, i) => {
            for (let angle = 0; angle < Math.PI; angle += 0.008) for (const n of [0, 1]) box(middle + 8 + Math.cos(angle) * (pane.w * 0.62 - i * 2 - n), bottom + 6 - Math.sin(angle) * (pane.h * 0.86 - i * 2 - n), 1, 1, color);
        });
        for (let x = left; x < left + pane.w; x += 1) {
            const up = pane.h * (0.2 + 0.08 * Math.sin(x / 13) + 0.05 * Math.sin(x / 5.3));
            box(x, bottom - up, 1, up, light ? 'near' : 'far');
        }
        for (let x = left - 4, i = 0; x < left + pane.w; i += 1) {  // Houses, some with a light on
            const [w, h] = [13 + Math.floor(random() * 7), Math.round(pane.h * (0.14 + random() * 0.16))];
            if (!light || i % 3 === 1) {
                shape([[x - 2, bottom - h], [x + w / 2, bottom - h - 7], [x + w + 2, bottom - h]], light ? 'red' : 'near');
                box(x, bottom - h, w, h, light ? 'frameLight' : 'near');
                for (let n = 0; n < 2; n += 1) if (light || random() < 0.7) box(x + 3 + n * (w - 9), bottom - h + 3, 3, 4, light ? 'blue' : 'glow');
            }
            x += w + 3;
        }
        b.pen.clearRect(0, desk, W, 1);
    }

    function paintCloud(b) {
        for (const [x, y, r] of [[6, 11, 5], [13, 8, 7], [21, 10, 6], [27, 12, 4]]) b.disc(x, y, r, 'glow');
        b.box(4, 13, 26, 3, 'glow'); b.box(6, 16, 22, 1, 'bead');
    }

    // Batteries and a pencil, as on every desk of that time
    function paintProps(stage, at, b) {
        const {box, rod, shape} = b, y = stage.home.y + 2, aside = Math.round(at.gap / 2 + 12);
        [[-aside - 8, 0, 'red'], [-aside - 2, 5, 'blue']].forEach(([dx, dy, color]) => {
            const x = at.middle + dx;
            box(x - 1, y + dy - 1, 18, 7, 'line'); box(x + 16, y + dy + 1, 3, 3, 'line');
            box(x, y + dy, 11, 5, color); box(x + 11, y + dy, 5, 5, 'yellow'); box(x + 16, y + dy + 1, 2, 3, 'steel');
            box(x, y + dy + 1, 16, 1, 'frameLight'); box(x, y + dy + 4, 16, 1, 'line');
        });
        const [x1, y1] = [at.middle + aside - 8, y + 8];
        rod(x1, y1, x1 + 26, y1 - 7, 2, 'line'); rod(x1 + 4, y1 - 1, x1 + 22, y1 - 6, 1, 'yellow'); rod(x1 + 23, y1 - 6, x1 + 26, y1 - 7, 1, 'red');
        shape([[x1 - 3, y1 - 1], [x1 + 3, y1 - 2], [x1 + 3, y1 + 2], [x1 - 3, y1 + 2]], 'line'); box(x1, y1 - 1, 3, 2, 'frameLight');
    }

    // ---------------- Light ----------------
    // Shifts the colors of a picture in five steps, from the corners to the middle of the room, with dots between them
    const STEPS = {
        night: [[0.4, 0.46, 0.72], [0.58, 0.62, 0.82], [0.78, 0.8, 0.9], [0.96, 0.95, 0.96], [1.08, 1.04, 0.98]],
        day: [[0.86, 0.88, 0.97], [0.92, 0.93, 0.98], [0.97, 0.97, 0.99], [1, 1, 1], [1.12, 1.08, 1]],
    };
    function shine(stage, target, left, top, brightness, upright) {
        const pen = target.getContext('2d'), picture = pen.getImageData(0, 0, target.width, target.height), {data} = picture;
        const steps = STEPS[stage.light ? 'day' : 'night'];
        for (let y = 0, i = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1, i += 4) {
            if (!data[i + 3]) continue;
            // The dots are between shades that are close to each other, so that they stay quiet.
            const level = Math.floor(stage.clamp(brightness(x + left, y + top, upright), 0, 0.99) * 14 + stage.dither(x + left, y + top)) / 14.01 * 4, low = Math.floor(level);
            for (let n = 0; n < 3; n += 1) data[i + n] = Math.min(255, data[i + n] * stage.lerp(steps[low][n], steps[low + 1][n], level - low));
        }
        pen.putImageData(picture, 0, 0);
        return target;
    }

    // ---------------- The two Pokémon ----------------
    // A smaller picture of a Pokémon, whose pixels are as large as those of the others. Dark lines weigh more, so that they stay.
    function resized(stage, art, width, height) {
        if (art.width === width && art.height === height) return art;
        const source = stage.canvas(art.width, art.height);
        stage.context(source).drawImage(art, 0, 0);
        const {data} = source.getContext('2d').getImageData(0, 0, art.width, art.height);
        const target = stage.canvas(width, height), pen = target.getContext('2d'), picture = pen.createImageData(width, height);
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const sum = [0, 0, 0]; let [weight, solid, count] = [0, 0, 0];
            const [x1, y1, x2, y2] = [Math.floor((x / width) * art.width), Math.floor((y / height) * art.height), Math.ceil(((x + 1) / width) * art.width), Math.ceil(((y + 1) / height) * art.height)];
            for (let sy = y1; sy < y2; sy += 1) for (let sx = x1; sx < x2; sx += 1) {
                const i = (sy * art.width + sx) * 4; count += 1;
                if (data[i + 3] < 100) continue;
                const share = 1.7 - (data[i] + data[i + 1] + data[i + 2]) / 765;
                solid += 1; weight += share;
                for (let n = 0; n < 3; n += 1) sum[n] += data[i + n] * share;
            }
            if (solid * 2 >= count) picture.data.set([sum[0] / weight, sum[1] / weight, sum[2] / weight, 255], (y * width + x) * 4);
        }
        pen.putImageData(picture, 0, 0);
        return target;
    }

    // The same picture in the four greens, from its darkest to its lightest parts
    function greened(stage, art, shades = GREENS) {
        const copy = stage.canvas(art.width, art.height), pen = stage.context(copy);
        pen.drawImage(art, 0, 0);
        const picture = pen.getImageData(0, 0, art.width, art.height), {data} = picture, lights = [];
        const lightness = (i) => data[i] * 0.3 + data[i + 1] * 0.55 + data[i + 2] * 0.15;
        for (let i = 0; i < data.length; i += 4) if (data[i + 3] > 100) lights.push(lightness(i));
        lights.sort((a, b) => a - b);
        const [low, high] = [lights[Math.floor(lights.length * 0.08)] || 0, lights[Math.floor(lights.length * 0.93)] || 255];
        const greens = shades.map((color) => stage.rgb(color));
        for (let i = 0; i < data.length; i += 4) if (data[i + 3] > 100) {
            const share = (lightness(i) - low) / Math.max(30, high - low);
            data.set([...greens[share < 0.2 ? 0 : share < 0.52 ? 1 : share < 0.82 ? 2 : 3], 255], i);
        } else data[i + 3] = 0;
        pen.putImageData(picture, 0, 0);
        return copy;
    }

    // With a light line around it, so that a green Pokémon stands out from a green world
    function outlined(stage, art, color = GREENS[3]) {
        const copy = stage.canvas(art.width + 6, art.height + 3), pen = stage.context(copy);  // One pixel stays free, so that its edge stays sharp when it tilts.
        if (color) for (const [x, y] of [[1, 3], [5, 3], [3, 1], [3, 5], [2, 2], [4, 2], [2, 4], [4, 4]]) pen.drawImage(stage.tinted(art, color), x, y);
        pen.drawImage(art, 3, 3);
        return copy;
    }

    // Only some dots of its shape, for what an old screen still shows of a moment ago
    function dotted(stage, art, share) {
        const copy = stage.tinted(art, GREENS[3]), pen = stage.context(copy);
        for (let y = 0; y < copy.height; y += 1) for (let x = 0; x < copy.width; x += 1) if (stage.dither(x >> 1, y >> 1) > share) pen.clearRect(x, y, 1, 1);
        return copy;
    }

    // From green to its own colors in eight steps, dot by dot, up from the feet
    function blooming(stage, green, art) {
        return [...Array(9).keys()].map((step) => {
            const copy = stage.canvas(art.width, art.height), pen = stage.context(copy), {width, height} = copy;
            pen.drawImage(art, 0, 0);
            const hide = stage.canvas(width, height), dots = stage.context(hide);
            for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
                if ((1 - y / height) * 0.7 + stage.dither(x, y) * 0.3 >= step / 8) dots.fillRect(x, y, 1, 1);
            }
            dots.globalCompositeOperation = 'source-in';
            dots.drawImage(green, 0, 0);
            pen.drawImage(hide, 0, 0);
            return {art: copy, unit: 2};
        });
    }

    // All pictures of one of the two: on a screen, and as large as it is
    function prepare(stage, mon, at) {
        const framed = (art) => outlined(stage, outlined(stage, art), GREENS[0]);  // Dark around the light line, so that pale ones stand out from light things too
        const pixels = (scale) => [Math.max(1, Math.round((mon.w * scale * stage.cell) / 2)), Math.max(1, Math.round((mon.h * scale * stage.cell) / 2))];
        const fit = Math.min(1, (at.screen.w - 4) / mon.w, (at.screen.h - 7) / mon.h), scale = fit > 0.94 ? 1 : fit;
        const art = resized(stage, mon.art, ...pixels(scale)), green = greened(stage, art), full = resized(stage, mon.art, ...pixels(1)), fullGreen = greened(stage, full);
        return {
            scale, w: mon.w * scale, h: mon.h * scale, isBall: mon.isBall, wide: mon.w, high: mon.h, green: {art: green, unit: 2}, bloom: blooming(stage, green, art),
            large: {art: framed(fullGreen), unit: 2}, burst: blooming(stage, framed(fullGreen), outlined(stage, outlined(stage, full, ''), '')),
            ghosts: [0.22, 0.45].map((share) => ({art: dotted(stage, fullGreen, share), unit: 2})),
        };
    }

    // ---------------- Inside the cable ----------------
    // Cut open along its length: the woven shield above and below, its lining, thin wires far behind, and two strong
    // ones, a lane for each. Every cell of it is known as a level of green in sixteenths, so that it can be shown at
    // any size with dots that stay as large as they are.
    function makeTube(stage, at) {
        const {W, H, light, clamp} = stage, deep = clamp(Math.round(H * (at.tall ? 0.64 : 0.77)), 88, 212), curve = Math.round(H * 0.075), dark = light ? 1 : 0;
        const middle = Math.round(H * 0.47), top = middle - Math.round(deep / 2), pad = H * 2, greens = GREENS.map((color) => { const [r, g, b] = stage.rgb(color); return (255 << 24 | b << 16 | g << 8 | r) >>> 0; });
        const bend = [...Array(W).keys()].map((x) => -Math.round(curve * ((x - at.middle) / (W / 2)) ** 2));  // It hangs, so it is lowest in the middle.
        const lanes = [Math.round(deep * 0.88), Math.round(deep * 0.88) - 9];  // Where the feet are: on the front wire and on the back one
        const levels = new Uint8Array(TILE * (deep + pad * 2)), kinds = new Uint8Array(deep + pad * 2);  // Kinds: 0 is far behind, 1 a strong wire, 2 the lining and what is around it
        const row = (y, level, kind = 0) => { kinds[y + pad] = kind; for (let x = 0; x < TILE; x += 1) levels[(y + pad) * TILE + x] = Math.round((typeof level === 'number' ? level : level(x)) * 16); };
        for (let y = -pad; y < deep + pad; y += 1) {
            const out = Math.abs(y - deep * 0.46) / (deep * 0.5), beyond = y < 0 ? -1 - y : y - deep;  // The round wall gets the light at its sides.
            if (y >= 0 && y < deep) row(y, clamp((light ? 1.25 - out : out - 0.42) * 0.9));
            else row(y, beyond < 8 ? (y < 0 ? [0, 1, 2, 2, 2, 2, 3, 0] : [0, 3, 2, 2, 2, 1, 1, 0])[beyond] : (x) => WEAVE[((y + pad * 16) % 16) * 16 + (x % 16)], 2);
        }
        for (const y of [0.12, 0.2, 0.56, 0.66]) { const line = Math.round(deep * y); for (const n of [-1, 2]) row(line + n, 0); row(line, dark ? 2 : 1); row(line + 1, 1); }
        for (const line of [lanes[1], lanes[0]]) {  // Twisted from strands, so its light side has notches
            for (const n of [-1, 7]) row(line + n, 0, 1);
            [2, 3, 2, 2, 2, 1, 1].forEach((level, n) => row(line + n, (x) => ((x + n) % 7 === 0 ? Math.max(0, level - 1) : level), 1));
        }
        const paint = (kind) => {
            const target = stage.canvas(W, H), pen = stage.context(target), picture = pen.createImageData(W, H), dots = new Uint32Array(picture.data.buffer);
            for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) {
                const line = y - bend[x] - top + pad, level = levels[line * TILE + ((x - at.middle + TILE * 20) % TILE)];
                if (!kind || kinds[line] === kind) dots[y * W + x] = greens[(level >> 4) + ((level & 15) > DOTS[(y & 3) * 4 + (x & 3)] ? 1 : 0)];
            }
            pen.putImageData(picture, 0, 0);
            return target;
        };
        // The light where the two meet, in ten sizes. Only its core is of the lightest green, so that pale ones stand out too.
        const most = Math.min(deep * 0.48, W * 0.44), suns = [...Array(10).keys()].map((i) => {
            const r = (most * (i + 1)) / 10, size = Math.ceil(r) * 2 + 1, target = stage.canvas(size, size), to = stage.context(target);
            for (let y = 0; y < size; y += 1) for (let x = 0; x < size; x += 1) {
                const share = 1 - Math.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / r, level = share * 5.2 - stage.dither(x, y);
                if (level > 0) { to.fillStyle = GREENS[level > 3 ? 3 : level > 0.55 ? 2 : 1]; to.fillRect(x, y, 1, 1); }
            }
            return target;
        });
        return {deep, bend, lanes, levels, greens, pad, back: paint(0), wires: paint(1), skin: paint(2), suns, middle, top, floor: (lane, x) => top + lanes[lane] + bend[clamp(Math.round(x), 0, W - 1)]};
    }

    // For every cell, how far the light has to reach until it gets its color: dots that grow, ring by ring
    function rings(stage, x, y) {
        const {W, H} = stage, [far, middle] = [new Float32Array(W * H), new Float32Array(W * H)];
        for (let row = 0, i = 0; row < H; row += 1) for (let column = 0; column < W; column += 1, i += 1) {
            const line = Math.floor(row / RING), shift = (line % 2) * (RING / 2);
            const [dx, dy] = [Math.floor((column + shift) / RING) * RING - shift + 2.5, line * RING + 2.5];
            middle[i] = Math.hypot(dx - x, dy - y);
            far[i] = middle[i] + (Math.hypot(column - dx, row - dy) / 4.3) * BAND;
        }
        return {far, middle};
    }

    // ---------------- The show ----------------
    TradeShow.add('first-trade', {
        title: 'The first trade',
        cell: 4,
        length: 6900,  // END
        rate: 60,

        load(stage) {
            const {W, H, home, light, state, lerp} = stage, at = state.at = measure(stage);
            state.mine = prepare(stage, stage.mine, at);
            state.theirs = prepare(stage, stage.theirs, at);
            state.tube = makeTube(stage, at);
            const brightness = light ? (x, y, upright) => {
                const inBeam = !upright && Math.abs(x - (at.middle - (y - home.y) * 0.5)) < at.pane.w * 0.52 && y > at.desk;
                return inBeam ? 1 : 0.8 - Math.hypot((x - at.middle) / W, (y - H * 0.5) / H) * 0.6;
            } : (x, y) => 1.24 - Math.hypot((x - at.middle) / (W * 0.56), (y - H * 0.6) / (H * 0.72));
            state.worlds = {};
            for (const look of ['green', 'color']) {
                const n = look === 'green' ? 2 : 0;
                const ink = (name) => { const paint = PAINTS[name]; if (!paint) return name; const color = paint[n + (light ? 1 : 0)]; return look === 'green' ? GREENS[color] : color; };
                const layer = (width, height, left, top, paint, {lit = true, upright = false} = {}) => {
                    const target = stage.canvas(width, height);
                    paint(brush(stage.context(target), ink));
                    if (look === 'color' && lit) shine(stage, target, left, top, brightness, upright);
                    return target;
                };
                const keys = (mon) => (look === 'green' ? {one: GREENS[1], two: GREENS[1]} : {one: mon.color, two: mon.color2});
                const meadow = layer(at.screen.w, at.screen.h, 0, 0, (b) => paintMeadow(stage, at, b), {lit: false});
                const handheld = (side) => {
                    const target = layer(at.wide + 4, at.high + 6, side < 0 ? at.left - 2 : at.right - 2, at.top - 5, (b) => paintHandheld(at, b, side, keys(side < 0 ? stage.mine : stage.theirs)), {upright: true});
                    stage.context(target).drawImage(meadow, at.screen.x + 2, at.screen.y + 5);
                    return target;
                };
                state.worlds[look] = {
                    ink, left: handheld(-1), right: handheld(1),
                    cloud: layer(32, 18, 0, 0, paintCloud, {lit: false}),
                    outside: layer(W, at.desk, 0, 0, (b) => paintOutside(stage, at, b, look), {lit: false}),
                    wall: layer(W, at.desk, 0, 0, (b) => paintWall(stage, at, b)),
                    desk: layer(W, H - at.desk, 0, at.desk, (b) => { b.pen.translate(0, -at.desk); paintDesk(stage, at, b); }),
                    props: layer(W, H - at.desk, 0, at.desk, (b) => { b.pen.translate(0, -at.desk); if (!at.tall) paintProps(stage, at, b); }),
                };
            }
            // Rain behind the panes, and drops that run down on them
            const random = seeded(23), {pane} = at;
            state.rain = Array.from({length: light ? 0 : Math.round((pane.w * pane.h) / 80)}, () => ({x: random() * pane.w, y: random() * pane.h, fast: 0.075 + random() * 0.05, long: 2 + Math.floor(random() * 3)}));
            state.drops = Array.from({length: light ? 0 : 12}, () => ({x: Math.floor(random() * (pane.w - 4)) + 2, start: random(), slow: 5200 + random() * 9000}));
            // Where they stand face to face, as large as there is room for
            const [mine, theirs] = [state.mine, state.theirs], {lanes} = state.tube, fits = Math.min((W - 14) / (mine.wide + theirs.wide), (lanes[1] - 4) / Math.max(mine.high, theirs.high));
            const size = fits < 1 ? fits : Math.min(3, Math.floor(fits));  // Two or three times as large, if that is possible: only whole pixels look right.
            const both = size * (mine.wide + theirs.wide), air = Math.min(6 + 4 * size, W - 8 - both), from = home.x - (both + air) / 2;
            state.meet = {size, mine: from + (mine.wide * size) / 2, theirs: from + air + size * (mine.wide + theirs.wide / 2), x: from + mine.wide * size + air / 2, y: state.tube.floor(0, home.x) - 4 - Math.min(state.tube.suns[9].height * 0.5, lerp(mine.high, theirs.high, 0.5) * size * 0.56)};
            state.most = {lens: Math.hypot(Math.max(home.x, W - home.x), Math.max(state.tube.middle, H - state.tube.middle)) + 2, flood: Math.hypot(home.x, home.y) + BAND + RING * 2};
            state.off = [0, 0.4, 0.75].map((least) => {  // The screen of the window before it is on
                const target = stage.canvas(W, H), pen = stage.context(target);
                pen.fillStyle = GREENS[light ? 3 : 0];
                for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) if (stage.dither(x, y) > least) pen.fillRect(x, y, 1, 1);
                return target;
            });
            // The flood of color comes from the feet of the new one.
            state.flood = rings(stage, home.x, home.y - 2);
            state.greet = WAVE;  // When the flood is through the right handheld
            while (state.greet < FULL && reach(stage, state.greet) < Math.hypot((at.gap + at.wide) / 2, at.screen.h) + 30) state.greet += 10;
            state.over = stage.context(stage.canvas(W, H));
            state.mask = stage.context(stage.canvas(W, H));
            state.edge = stage.context(stage.canvas(W, H));
            state.maskDots = state.mask.createImageData(W, H);
            state.edgeDots = state.edge.createImageData(W, H);
        },

        play(stage, t) { picture(stage, t); },
        still(stage) { picture(stage, END, true); },
        rest(stage, t) { picture(stage, END + t, true); },
    });

    // How far the flood has come. It starts slowly and gets faster.
    const reach = (stage, t) => { const part = stage.span(t, WAVE, FULL); return stage.state.most.flood * (0.45 * part + 0.55 * part * part); };
    const hop = (t, start, high, long = 220) => (t > start && t < start + long ? Math.round(Math.sin(((t - start) / long) * Math.PI) * high) : 0);
    const bump = (t, start, long) => (t > start && t < start + long ? Math.sin(((t - start) / long) * Math.PI) : 0);

    // Where everything is at a time: what hops, the cable, and the two lights that run through it
    function moment(stage, t) {
        const {state, ease, span, lerp} = stage, {at} = state;
        // Things hop as the edge of the flood goes through them.
        const passed = (far, high) => { const part = (reach(stage, t) - far) / 46; return part > 0 && part < 1 ? Math.round(Math.abs(Math.sin(part * Math.PI * 1.5)) * high * (1 - part * 0.6)) : 0; };
        const aside = (at.gap + at.wide) / 2, both = hop(t, RUN - 70, 2, 150) + hop(t, BACK - 40, 2, 150) + passed(aside, 3);
        const now = {t, left: hop(t, INSIDE - 40, 2, 160) + hop(t, LEAP, 1, 130) + both, right: both, props: hop(t, LAND, 2, 160) + passed(at.gap * 0.6, 3)};
        // The cable hangs lower with the two in its middle, and springs up when they are through.
        const swing = t > RISE ? Math.exp((RISE - t) / 520) : 0, beat = (t - RISE) / 88, heavy = ease.inOut(span(t, RUN, OPEN)) - ease.out(span(t, RISE, RISE + 120));
        const wild = at.tall ? 0.35 : 1;
        const low = now.low = {x: at.middle + swing * 5 * wild * Math.sin(beat * 0.7), y: at.sag + heavy * 4 * wild - swing * 7 * wild * Math.sin(beat)};
        const curve = (a, b, c, d, k) => (1 - k) ** 3 * a + 3 * (1 - k) ** 2 * k * b + 3 * (1 - k) * k * k * c + k ** 3 * d;
        const points = [], ends = [now.left, now.right].map((up, i) => ({x: at.ports[i], y: at.top - PLUG - 1 - up}));
        const rise = Math.min(at.top - PLUG - 2, 30), far = Math.abs(at.middle - at.ports[0]) * 0.55;
        // Up out of the socket, over in an arc, and down to the middle. The second half is its mirror.
        for (let i = 0; i <= 60; i += 1) points.push({x: curve(ends[0].x, ends[0].x, low.x - far, low.x, i / 60), y: curve(ends[0].y, ends[0].y - rise, low.y, low.y, i / 60)});
        for (let i = 59; i >= 0; i -= 1) points.push({x: curve(ends[1].x, ends[1].x, low.x + far, low.x, i / 60), y: curve(ends[1].y, ends[1].y - rise, low.y, low.y, i / 60)});
        points[0].far = 0;
        for (let i = 1; i < points.length; i += 1) points[i].far = points[i - 1].far + Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y);
        const long = points[points.length - 1].far;
        const spot = (way) => {
            let i = 1;
            while (i < points.length - 1 && points[i].far < way) i += 1;
            const [a, b] = [points[i - 1], points[i]], k = stage.clamp((way - a.far) / Math.max(0.01, b.far - a.far));
            return {x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k)};
        };
        const lights = [];
        // Two lumps come to the middle and stop side by side, where the cable opens. Then each goes on to the other end.
        const beside = 0.5 - (stage.clamp(at.wide * 0.075, 4, 7) + 1.5) / long;
        const half = t >= RUN && t < OPEN + 200 ? ease.inOut(span(t, RUN, OPEN)) * beside : t >= RISE - 70 && t < BACK ? 1 - beside + ease.in(span(t, RISE - 70, BACK)) * beside : -1;
        if (half >= 0) lights.push(half * long, (1 - half) * long);
        else if (t > END + 900) lights.push((((t - END - 900) % 5200) / 1500) * long);  // Later, now and then a small light still goes through it.
        return Object.assign(now, {long, spot, lights, small: t > END});
    }

    // All that is painted in the colors of the world, in greens or in real ones
    function paintWorld(stage, pen, look, now) {
        const {state, light} = stage, {at, rain, drops} = state, {t} = now, {pane} = at, world = state.worlds[look], {ink} = world;
        pen.drawImage(world.outside, 0, 0);
        if (light) for (const [start, y, slow] of [[0.1, 0.07, 1], [0.62, 0.34, 1.5]]) {
            const way = pane.w + 40;
            pen.drawImage(world.cloud, Math.round(pane.left - 36 + ((start * way + t / (420 * slow)) % way)), Math.round(pane.top + pane.h * y));
        }
        pen.fillStyle = ink('rain');
        for (const drop of rain) {
            const down = (drop.y + t * drop.fast) % pane.h;
            pen.fillRect(Math.round(pane.left + ((drop.x + pane.w - down * 0.22) % pane.w)), Math.round(pane.top + down), 1, drop.long);
        }
        for (const drop of drops) {  // They stick, and slip on.
            const part = (drop.start + t / drop.slow) % 1, y = Math.round(pane.top + (part + 0.035 * Math.sin(part * 44)) * (pane.h + 8)) - 4;
            pen.fillStyle = ink('rain'); pen.fillRect(pane.left + drop.x, y - 5, 1, 5);
            pen.fillStyle = ink('bead'); pen.fillRect(pane.left + drop.x, y, 2, 2);
        }
        pen.drawImage(world.wall, 0, 0);
        pen.drawImage(world.desk, 0, at.desk);
        pen.drawImage(world.left, at.left - 2, at.top - 5 - now.left);
        pen.drawImage(world.right, at.right - 2, at.top - 5 - now.right);
        // The cable: its line, its skin and its light side. It swells around the lights.
        const {disc} = brush(pen, ink), thin = at.k > 1.1 ? 1.95 : 1.7, swell = now.small ? thin + 0.7 : stage.clamp(at.wide * 0.075, 4, 7), stamps = [];
        for (let far = 0; far <= now.long; far += 1.5) {
            let [r, color] = [thin, 'cable'];
            for (const middle of now.lights) {
                const away = Math.abs(far - middle), wide = swell * 1.9;
                if (away < wide) { r = Math.max(r, thin + (swell - thin) * Math.cos((away / wide) * (Math.PI / 2)) ** 2); if (away < wide * 0.62) color = 'pulse'; }
            }
            stamps.push({...now.spot(far), r, color});
        }
        for (const {x, y, r} of stamps) disc(x, y, r + 1.2, 'line');
        for (const {x, y, r, color} of stamps) disc(x, y, r, color === 'pulse' ? 'cable' : 'cableDark');
        for (const {x, y, r, color} of stamps) disc(x, y - 0.5, r * 0.75, color);
        for (const {x, y, r, color} of stamps) if (color === 'cable') disc(x - r * 0.2, y - r * 0.6, 0.4, 'cableLight');
        for (const [up, port] of [[now.left, at.ports[0]], [now.right, at.ports[1]]]) {
            const y = at.top - PLUG - up;
            pen.fillStyle = ink('line'); pen.fillRect(port - 5, y - 1, 11, PLUG + 2);
            pen.fillStyle = ink('cableDark'); pen.fillRect(port - 4, y, 9, PLUG);
            pen.fillStyle = ink('cable'); pen.fillRect(port - 4, y, 7, PLUG);
            pen.fillStyle = ink('cableLight'); pen.fillRect(port - 4, y, 2, PLUG);
            pen.fillStyle = ink('line'); for (const n of [1, 3]) pen.fillRect(port - 1, y + n, 4, 1);
        }
        pen.drawImage(world.props, 0, at.desk - now.props);
    }

    // Lets the real colors through, as far as `far`. The first dots of its edge are of pure light.
    function reveal(stage, now, map, far, colors) {
        const {g, state} = stage, {over, mask, edge, maskDots, edgeDots} = state;
        const lights = colors.map((color) => { const [r, green, b] = stage.rgb(color); return (255 << 24 | b << 16 | green << 8 | r) >>> 0; });
        const [inside, around] = [new Uint32Array(maskDots.data.buffer), new Uint32Array(edgeDots.data.buffer)];
        for (let i = 0; i < map.far.length; i += 1) {
            const lit = map.far[i] < far, young = far - map.middle[i] < 19;
            inside[i] = lit && !young ? 0xffffffff : 0;
            around[i] = lit && young ? lights[Math.floor(map.middle[i] / RING) % lights.length] : 0;
        }
        mask.putImageData(maskDots, 0, 0);
        edge.putImageData(edgeDots, 0, 0);
        over.globalCompositeOperation = 'source-over';
        paintWorld(stage, over, 'color', now);
        over.globalCompositeOperation = 'destination-in';
        over.drawImage(mask.canvas, 0, 0);
        g.drawImage(over.canvas, 0, 0);
        g.drawImage(edge.canvas, 0, 0);
    }

    // How far the cable is open, in its middle: a round hole of the size `r`, through which we see the inside at the
    // size `scale`, around the cell x, y. It grows ever faster, as things do that come nearer.
    function opening(stage, now) {
        const {state, span, lerp, home} = stage, {tube, most} = state, {t, low} = now, part = Math.min(span(t, OPEN, ENTER), 1 - span(t, CLOSE, RISE));
        if (t < OPEN || t >= RISE) return null;
        if (part >= 1) return {whole: true, scale: 1, x: home.x, y: tube.middle};
        const r = 3 * (most.lens / 3) ** part, scale = 1 - (1 - Math.min(1, r / (most.lens * 0.7))) ** 1.25;
        return {r, scale, x: lerp(low.x, home.x, scale), y: lerp(low.y, tube.middle, scale)};
    }

    function lookInside(stage, now, hole) {
        const {g, W, H, state, ease, span, clamp, home} = stage, {tube, meet, mask, maskDots, edge} = state, {t} = now;
        if (!hole.whole) {
            const {r, scale, x: cx, y: cy} = hole, dots = new Uint32Array(maskDots.data.buffer).fill(0), thick = clamp(3 + r * 0.17, 4, 19), {levels, bend, greens, top, pad, middle} = tube;
            edge.clearRect(0, 0, W, H); edge.fillStyle = '#000';
            for (let y = Math.max(0, Math.floor(cy - r - thick)); y < Math.min(H, cy + r + thick + 1); y += 1) {
                const dy = y + 0.5 - cy, outer = Math.sqrt(Math.max(0, (r + thick) ** 2 - dy * dy)), inner = Math.sqrt(Math.max(0, r * r - dy * dy)), line = Math.floor(middle + dy / scale) - top + pad;
                const [from, to] = [Math.max(0, Math.round(cx - inner)), Math.min(W, Math.round(cx + inner))];
                if (inner && to > from) edge.fillRect(from, y, to - from, 1);
                for (let x = Math.max(0, Math.round(cx - outer)); x < Math.min(W, cx + outer); x += 1) {
                    let level = 0;
                    if (x >= from && x < to && inner) {
                        const there = Math.floor((x + 0.5 - cx) / scale), column = clamp(there + home.x, 0, W - 1);
                        level = levels[(line - bend[column]) * TILE + ((there + TILE * 20) % TILE)];
                        level = (level >> 4) + ((level & 15) > DOTS[(y & 3) * 4 + (x & 3)] ? 1 : 0);
                    } else {  // From the hole outward: a dark line, the lining, a layer of twisted threads, the skin with its light from above, and its outline
                        const dx = x + 0.5 - cx, far = Math.hypot(dx, dy), deep = far - r, left = thick - deep, lit = (-dx - dy * 1.4) / far + (DOTS[(y & 3) * 4 + (x & 3)] - 8) / 60;
                        if (left < 1.1 || deep < 0.9) level = 0;
                        else if (left < 4.2) level = lit > 0.5 ? 3 : lit > -0.6 ? 2 : 1;
                        else if (left < 5.2) level = 0;
                        else if (deep < 2) level = lit < -0.3 ? 3 : 2;
                        else {  // 40 threads, twisted around the hole
                            const part = ((Math.atan2(dy, dx) / (Math.PI * 2) + 1) * 40 + (deep - 2) / Math.max(1, thick - 7)) % 1;
                            level = part < 0.2 ? 0 : part < 0.5 && lit > -0.4 ? 3 : part < 0.75 ? 2 : 1;
                        }
                    }
                    dots[y * W + x] = greens[level];
                }
            }
            mask.putImageData(maskDots, 0, 0);
            g.drawImage(mask.canvas, 0, 0);
            return;
        }
        g.drawImage(tube.back, 0, 0);
        // What else runs through the wires. All of it stands still while the two do.
        const flow = t < MEET - 300 ? t : t < MEET ? MEET - 300 + 150 * ease.out(span(t, MEET - 300, MEET)) : t < PASS ? MEET - 150 : t < PASS + 300 ? MEET - 150 + 150 * ease.in(span(t, PASS, PASS + 300)) : t - PASS - 300 + MEET;
        const pulse = (y, start, way, fast, long, high, level) => {
            const all = W + 80, x = Math.round((((start * all + way * flow * fast) % all) + all) % all) - 40;
            for (let i = 0; i < long; i += 1) if (x + i >= 0 && x + i < W) stage.dot(x + i, tube.top + y + tube.bend[x + i], GREENS[(way > 0 ? i : long - i) > long * 0.4 ? level : level - 1], 1, high);
        };
        [0.12, 0.2, 0.56, 0.66].forEach((y, n) => { for (let i = 0; i < 4; i += 1) pulse(Math.round(tube.deep * y), i / 4 + n * 0.09, n % 2 ? 1 : -1, 0.12 + n * 0.025, 12, 2, 3); });
        const size = Math.round((ease.out(span(t, MEET - 160, MEET + 200)) - ease.in(span(t, PASS - 60, CLOSE - 10))) * 10);
        if (size > 0) {  // It ends behind the wires.
            const sun = tube.suns[size - 1], y = Math.round(meet.y - sun.height / 2), high = Math.min(sun.height, tube.floor(0, meet.x) + 4 - y);
            g.drawImage(sun, 0, 0, sun.width, high, Math.round(meet.x - sun.width / 2), y, sun.width, high);
        }
        g.drawImage(tube.wires, 0, 0);
        for (const lane of [1, 0]) for (let i = 0; i < 3; i += 1) pulse(tube.lanes[lane] + 2, i / 3 + lane * 0.17, lane ? -1 : 1, 0.34, 22, 2, 3);
        g.drawImage(tube.skin, 0, 0);
    }

    function picture(stage, t, over = false) {
        const {g, fine, front, state, home, ease, span, lerp, W, H, light} = stage, {at, tube, meet, mine, theirs} = state, now = moment(stage, t), hole = opening(stage, now), {ink} = state.worlds.green;
        if (!hole?.whole) paintWorld(stage, g, t < FULL ? 'green' : 'color', now);
        const bright = (color, share) => stage.mix(color, 'white', share), reached = reach(stage, t);
        if (t >= WAVE && t < FULL) reveal(stage, now, state.flood, reached, [bright(stage.theirs.color, 0.25), '#ffe14f', bright(stage.theirs.color2, 0.5), '#5ff0d0', '#ffffff', '#ff8f80']);
        // A ball has no face, so it tilts where others turn around.
        const draw = (who, art, x, y, {right = false, ...how} = {}) => stage.pokemon(art, x, y, {...how, flip: right && !who.isBall, degrees: who.isBall ? (right ? 15 : 0) : 0});

        // A shadow on the desk, made of dots
        const shadow = (cx, half, share) => {
            g.fillStyle = state.worlds[t < WAVE + 60 ? 'green' : 'color'].ink(t < WAVE + 60 ? 'line' : 'woodDark');
            for (let row = -3; row <= 3; row += 1) for (let i = Math.floor(-half); i <= half; i += 1) {
                const far = Math.hypot(i / half, row / 3.4);
                if (far <= 1 && share * (1.5 - far) > stage.dither(Math.round(cx) + i, row)) g.fillRect(Math.round(cx) + i, home.y + row, 1, 1);
            }
        };
        const dust = (x, y, start, half, color) => {
            for (const way of [-1, 1]) for (let i = 0; i < 5; i += 1) {
                const part = span(t, start, start + 300 + i * 30);
                if (part > 0 && part < 1) stage.dot(x + way * (half + ease.out(part) * (6 + i * 4)), y - 1 - Math.sin(part * Math.PI) * (i % 3) * 2, color, part < 0.5 ? 2 : 1, part < 0.5 ? 2 : 1, front);
            }
        };
        const {screen} = at, corner = (side) => ({x: (side < 0 ? at.left : at.right) + screen.x, y: at.top + screen.y - (side < 0 ? now.left : now.right)});
        const feet = (side) => { const {x, y} = corner(side); return {x: x + screen.w / 2, y: y + screen.h - 4}; };
        // Nothing on a screen can be seen outside of it.
        const within = (side, paint) => {
            const {x, y} = corner(side), k = stage.cell / 2;
            for (const [pen, n] of [[g, 1], [fine, k]]) { pen.save(); pen.beginPath(); pen.rect(x * n, y * n, screen.w * n, screen.h * n); pen.clip(); }
            paint(feet(side));
            for (const pen of [g, fine]) pen.restore();
        };
        const ripples = (side, start) => within(side, ({x, y}) => {  // The glass is like water where one goes through it.
            for (const late of [0, 110]) {
                const part = span(t, start + late, start + late + 330), r = 4 + part * screen.w * 0.62;
                if (part > 0 && part < 1) for (let a = 0; a < 6.28; a += 1.2 / r) if (part < stage.dither(Math.round(a * r), 1) + 0.35) stage.dot(x + Math.cos(a) * r, y - screen.h * 0.36 + Math.sin(a) * r * 0.8, GREENS[part < 0.4 ? 1 : 2]);
            }
        });
        const room = (who) => stage.clamp((screen.h - 5 - who.h) / 6, 0.4, 1);  // Hops stay on the screen.
        // Up out of the screen into the socket above it, or down from there
        const leaves = (who, side) => within(side, ({x, y}) => {
            const crouch = ease.out(span(t, LEAVE, LEAVE + 70)) - span(t, LEAVE + 70, LEAVE + 100), up = ease.in(span(t, LEAVE + 80, RUN)) * (screen.h + 6);
            draw(who, who.green, x, y - up, {right: side < 0, high: 1 - crouch * 0.18 + (up > 0 ? 0.14 : 0), wide: 1 + crouch * 0.1 - (up > 0 ? 0.1 : 0)});
        });
        const comes = (who, side, art, extra = {}) => within(side, ({x, y}) => {
            const fall = span(t, BACK - 20, BACK + 140), down = 1 - (0.4 * fall + 0.6 * fall * fall), flat = bump(t, BACK + 130, 150) * 0.16 + (extra.crouch || 0);
            draw(who, art, x, y - down * (screen.h + 4) - (extra.up || 0) * room(who), {right: extra.right, high: 1 - flat + (down > 0 ? 0.1 : 0), wide: 1 + flat * 0.6});
        });

        // ---- The goodbye: it stands before its handheld, looks around, looks back at us once, and jumps in. ----
        const [near, away] = [home.x + (at.tall ? 2 : -Math.round(at.gap * 0.02)), home.x - (at.tall ? 6 : Math.round(at.gap * 0.25))], gate = feet(-1);
        const fly = (k, from, to, high) => ({x: lerp(from.x, to.x, k), y: lerp(from.y, to.y, k) - Math.sin(k * Math.PI) * high});
        if (t < JUMP) {
            const walk = span(t, STEP, STEP + 220), up = hop(t, STEP, 3, 110) + hop(t, STEP + 110, 3, 110) + hop(t, FAREWELL + 100, 7, 190) + hop(t, FAREWELL + 290, 3, 110);
            const flat = bump(t, FAREWELL + 20, 80) * 0.1 + ease.out(span(t, JUMP - 110, JUMP - 20)) * 0.18, right = (t > 330 && t < STEP - 40) || (t > FAREWELL && t < JUMP - 130);
            shadow(lerp(near, away, walk), mine.wide * 0.42, 0.85 - up * 0.05);
            draw(mine, mine.large, lerp(near, away, walk), home.y - up, {right, high: 1 - flat, wide: 1 + flat * 0.6});
        } else if (t < INSIDE) {
            const part = ease.inOut(span(t, JUMP, INSIDE)) * 0.6 + span(t, JUMP, INSIDE) * 0.4, spot = (k) => fly(k, {x: away, y: home.y}, gate, H * (at.tall ? 0.08 : 0.12));
            shadow(lerp(away, spot(part).x, 0.5), mine.wide * 0.4 * (1 - part), 0.8 * (1 - part));
            [0.16, 0.08].forEach((late, i) => { if (part > late) draw(mine, mine.ghosts[i], spot(part - late).x, spot(part - late).y, {scale: lerp(1, mine.scale, part - late)}); });
            draw(mine, mine.large, spot(part).x, spot(part).y, {scale: lerp(1, mine.scale, part), high: 1.05, wide: 0.96});
        } else if (t < LEAVE) within(-1, ({x, y}) => { const flat = bump(t, INSIDE - 40, 150) * 0.16; draw(mine, mine.green, x, y, {right: t > INSIDE + 70, high: 1 - flat, wide: 1 + flat * 0.6}); });
        if (t > JUMP && t < JUMP + 420) dust(away, home.y, JUMP, mine.wide * 0.3, ink('woodLight'));
        if (t > INSIDE - 60 && t < INSIDE + 420) ripples(-1, INSIDE - 50);
        if (t < LEAVE) within(1, ({x, y}) => draw(theirs, theirs.green, x, y - (hop(t, 420, 4, 200) + hop(t, FAREWELL + 330, 5, 200)) * room(theirs)));
        else if (t < RUN) { leaves(mine, -1); leaves(theirs, 1); }

        // ---- In the cable: each has a wire of its own. Where it hangs lowest they stand and look at each other. ----
        if (hole) {
            lookInside(stage, now, hole);
            const place = (x, y) => [hole.x + (x - home.x) * hole.scale, hole.y + (y - tube.middle) * hole.scale], beyond = state.most.lens * 0.4;
            for (const [who, way, lane, stand, late] of [[theirs, -1, 1, meet.theirs, 220], [mine, 1, 0, meet.mine, 0]]) {
                const spot = (time) => {
                    const come = 1 - ease.out(span(time, OPEN, MEET)), go = ease.inOut(span(time, PASS, RISE)) * 0.7 + span(time, PASS, RISE) * 0.3;
                    return {x: lerp(stand - way * come * beyond * 0.15, home.x + way * beyond, go) + way * 2 * bump(time, MEET + 560, 200), up: (time < MEET ? Math.abs(Math.sin(come * Math.PI * 3)) : Math.abs(Math.sin(go * Math.PI * 3))) * 5};
                };
                const {x, up} = spot(t), leap = hop(t, MEET + 170 + late, 6, 190), flat = bump(t, MEET - 30, 150) * 0.12 + bump(t, MEET + 580, 170) * 0.1 + bump(t, PASS - 80, 110) * 0.14;
                if (hole.whole && (t < MEET || t > PASS)) for (let i = 0; i < 5; i += 1) {  // Streaks of its light behind it, as long as it is fast
                    const fast = Math.abs(spot(t).x - spot(t - 40).x), long = Math.min(26, fast * (0.6 + ((i * 0.618) % 1))), behind = x - way * (who.wide * meet.size * (0.42 + ((i * 0.38) % 0.2)) + 2);
                    if (long > 3) stage.dot(way > 0 ? behind - long : behind, tube.floor(lane, x) - who.high * meet.size * (0.12 + i * 0.17), GREENS[i % 2 ? 2 : 3], Math.round(long), i % 2 ? 1 : 2);
                }
                // Small as the lump that it was, it is still nothing but light.
                draw(who, who.large, ...place(x, tube.floor(lane, x) + 2 - up - leap), {scale: meet.size * hole.scale, right: way > 0, high: 1 - flat, wide: 1 + flat * 0.6, paint: hole.scale < 0.24 ? GREENS[3] : ''});
            }
            if (!hole.whole) {  // Nothing of them is seen beyond the rim.
                fine.globalCompositeOperation = 'destination-in';
                fine.drawImage(state.edge.canvas, 0, 0, (W * stage.cell) / 2, (H * stage.cell) / 2);
                fine.globalCompositeOperation = 'source-over';
            }
        }
        if (t > MEET + 100 && t < PASS + 200) for (let i = 0; i < 9; i += 1) {  // Small lights rise behind them.
            const part = (span(t, MEET + 100, PASS + 200) * 1.4 + i * 0.37) % 1, x = meet.x + (((i * 0.618) % 1) - 0.5) * tube.suns[9].width * 1.15, y = tube.floor(1, x) - part * tube.deep * 0.8;
            const size = part < 0.2 || part > 0.8 ? 0 : 1;
            stage.dot(x, Math.round(y) - size, GREENS[3], 1, 1 + size * 2); stage.dot(Math.round(x) - size, y, GREENS[3], 1 + size * 2, 1);
        }

        // ---- The arrival: out of the screen onto the desk, and from its feet everything gets its color. ----
        if (t >= BACK) {
            const away2 = Math.hypot((at.gap + at.wide) / 2, home.y - feet(1).y + screen.h / 2), later = over ? (t - END) % 4600 : 0;
            // As soon as it has its colors, it hops twice, and then it turns this way and that way: goodbye.
            const up = hop(t, state.greet, 6, 210) + hop(t, state.greet + 220, 4, 170) + (over ? hop(later, 2300, 4, 200) + hop(later, 2500, 2, 140) : 0), turn = t - state.greet;
            comes(mine, 1, mine.bloom[Math.round(span(reached, away2 - 12, away2 + 34) * 8)], {up, right: (turn > 420 && turn < 560) || (turn > 680 && turn < 800) || (over && later > 3100 && later < 4100)});
            if (t < LEAP) comes(theirs, -1, theirs.green, {right: t > BACK + 200, crouch: ease.out(span(t, LEAP - 110, LEAP - 20)) * 0.16});
        }
        if (t > LEAP && t < LEAP + 420) ripples(-1, LEAP);
        const small = theirs.isBall ? 0.5 : 1;  // The engine shows a small ball in the end.
        if (t >= LEAP && t < LAND) {
            const part = span(t, LEAP, LAND), spot = (k) => fly(k ** 1.12, gate, home, H * (at.tall ? 0.09 : 0.16));
            shadow(lerp(gate.x, home.x, part), theirs.wide * 0.42 * small * part, part * 0.8);
            [0.24, 0.12].forEach((late, i) => { if (part > late) draw(theirs, theirs.ghosts[i], spot(part - late).x, spot(part - late).y, {right: true, scale: lerp(theirs.scale, small, part - late)}); });
            draw(theirs, theirs.large, spot(part).x, spot(part).y, {right: true, scale: lerp(theirs.scale, small, part), high: 1.06, wide: 0.96});
        } else if (t >= LAND) {
            const up = hop(t, WAVE + 330, 8, 270), step = Math.round(span(t, WAVE - 40, WAVE + 200) * 8);
            const flat = t < LAND + 150 ? 0.2 * Math.cos(span(t, LAND, LAND + 150) * Math.PI * 0.5) : -0.07 * bump(t, WAVE - 20, 200) + 0.09 * bump(t, WAVE + 600, 130);
            shadow(home.x, theirs.wide * 0.44 * small, 0.9 - up * 0.04);
            dust(home.x, home.y, LAND, theirs.wide * 0.35 * small, ink('woodLight'));
            if (!over) draw(theirs, step > 7 ? stage.theirs : theirs.burst[step], home.x, home.y - up, {scale: small, high: 1 - flat, wide: 1 + flat * 0.6});
        }
        if (t < 170) {  // The screen of the window comes on in three steps.
            g.drawImage(state.off[t < 60 ? 0 : t < 115 ? 1 : 2], 0, 0);
            if (t < 115) fine.clearRect(0, 0, fine.canvas.width, fine.canvas.height);
        }
    }
})();
