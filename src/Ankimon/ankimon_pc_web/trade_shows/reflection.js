// The other side of the lake: the player's Pokémon hops from the shore onto a still mountain lake at night. A leaf
// falls, rings go over the water, and the one who looks back is the other Pokémon, in the golden morning of another
// place. Their feet touch, a ring of light opens, and in it the world turns around the waterline, while around it one
// hour goes over into the other. The new one comes ashore. The own one waves, and can still be seen in the water.
(() => {
    'use strict';

    // Both sides are the same mountains at two hours. Under water, `wet` is the color that the world takes on.
    // `bank` is the near shore: its lit edge, sand, and grass from light to dark.
    const NIGHT = {
        sky: ['#070a24', '#0b1546', '#15306f', '#235495', '#3f7dba', '#83b3da'], disc: ['#dde8f4', '#b3c6df', '#f6fbff'], stars: ['#6484c4', '#e6f1ff'],
        cloud: ['#8fb8de', '#2c5390'], far: ['#34629f', '#29518b'], haze: ['#5a8cc0'],
        snow: ['#e0edfb', '#6d92cb'], rock: ['#45669f', '#203a74'], wood: ['#28508a', '#17366c'], near: ['#1b3d6e', '#0a1b42'],
        lake: ['#5a8fc4', '#c4e0f6'], bark: ['#2f5684', '#081531'], bank: ['#bfe0f4', '#4b79ac', '#2b5a8c', '#1b3f70', '#102a54', '#081a3a'],
        deep: '#091a48', wet: '#7ba0dc', glint: '#eaf6ff', spots: 1,
    };
    const DAWN = {
        sky: ['#08343f', '#10595f', '#2a8a80', '#86c096', '#f2d98c', '#ffcf72'], disc: ['#fff8d6', '#ffe796', '#ffffff'], stars: ['#8fd0b4', '#e6fbdc'],
        cloud: ['#fff3c4', '#5aa58c'], far: ['#b9c17c', '#9db27a'], haze: ['#f6d98a'],
        snow: ['#fff8da', '#7db8a0'], rock: ['#6a9c84', '#2f6e68'], wood: ['#3c8a6c', '#226658'], near: ['#1f6652', '#0a3836'],
        lake: ['#ecd488', '#fff8d2'], bark: ['#6d8558', '#082b2e'], bank: ['#fff3b8', '#e0be72', '#a3bd58', '#4a9157', '#1d604c', '#0a3836'],
        deep: '#0d545a', wet: '#e0dcb0', glint: '#fffbe0', spots: 0,
    };
    const EARLY = {
        sky: ['#8f9ee2', '#aaa9ea', '#c9b6ee', '#e6c5ea', '#f8d6e2', '#ffe9da'], disc: ['#fffaf4', '#f4e3f0', '#ffffff'], stars: ['#c4c6f4', '#ffffff'],
        cloud: ['#fff3f0', '#c9b3e2'], far: ['#c9b1de', '#bca4d6'], haze: ['#ecd0e6'],
        snow: ['#fff6f8', '#b9a8e0'], rock: ['#ab99d2', '#7f74b8'], wood: ['#a58fc8', '#8f7dbb'], near: ['#8672b4', '#564e90'],
        lake: ['#dcc3e4', '#fff4ea'], bark: ['#a07fb0', '#57457f'], bank: ['#fff4ea', '#d8bfe0', '#b7a3dc', '#9484c8', '#776bb2', '#5a5196'],
        deep: '#7d78bc', wet: '#b9b4ea', glint: '#ffffff', spots: 1,
    };
    const DAY = {
        sky: ['#2c93e2', '#4aabec', '#77c5f3', '#a5dcf7', '#d0eff8', '#f3fbea'], disc: ['#fff3b4', '#ffdf83', '#fffbe2'], stars: [],
        cloud: ['#ffffff', '#b5dcf2'], far: ['#9ccbe0', '#8abdd8'], haze: ['#cdebee'],
        snow: ['#ffffff', '#8fbfe6'], rock: ['#8fa9b8', '#547a9c'], wood: ['#6fb79a', '#4f9c88'], near: ['#4faa62', '#17604f'],
        lake: ['#a9dfe6', '#f6fff2'], bark: ['#c08a5c', '#62443c'], bank: ['#fffbe2', '#e6cf94', '#9bd66a', '#5fb858', '#36935a', '#1e6d52'],
        deep: '#1b7f9c', wet: '#7fd0d8', glint: '#ffffff', spots: 0,
    };
    // When each part begins, in milliseconds
    const [LEAF, TOUCH, TURN, TURNED, HOP, LAND, LENGTH] = [960, 1960, 2140, 4840, 5660, 6080, 6500];
    const PAUSE = 6400;  // Between two leaves at the end
    const WET = 0.2;  // How much of the color of the water the own one takes on at the end
    const GRID = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];

    const hash = (n) => { const s = Math.sin(n * 127.1 + 11.7) * 43758.5453; return s - Math.floor(s); };
    const noise = (x) => { const i = Math.floor(x), k = x - i; return hash(i) + (hash(i + 1) - hash(i)) * k * k * (3 - 2 * k); };
    const noise2 = (x, y) => { const i = Math.floor(y), k = y - i; return noise(x + i * 57.3) * (1 - k) + noise(x + (i + 1) * 57.3) * k; };
    // For whatever is large: it starts and stops softly, and keeps one slow pace in between.
    const glide = (k) => { const soft = 0.27, pace = (q) => (q < soft ? (q - (soft / Math.PI) * Math.sin((q * Math.PI) / soft)) / 2 : q - soft / 2); return (k < 0.5 ? pace(k) : 1 - soft - pace(1 - k)) / (1 - soft); };
    const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));

    // ---------------- The world above the waterline, painted once for each hour ----------------
    // Not with colors, but with two of them for each cell and the share of the second. Which one is seen is decided by
    // the dots of the window. So the dots stand still while the world turns, and never become a woven pattern.
    // R cells to each side of the middle, `tall` high. The far shore is `band` cells above the foot. `flip` paints it
    // the other way round, so that the other side lies exactly below ours.
    function paint(stage, hour, {R, tall, band, glass}, leaves, tip, flip) {
        const {W, H} = stage, width = R * 2, shore = tall - band, reach = Math.min(W / 2, H * 0.8);
        const cells = new Uint32Array(width * tall), colors = [], tone = {};
        for (const [name, value] of Object.entries({...hour, leaves})) if (Array.isArray(value)) { tone[name] = value.map((_, i) => colors.length + i); colors.push(...value.map(stage.rgb)); }
        const put = (x, y, one, two = one, share = 0) => {
            x = Math.round(x); y = Math.round(y);
            if (x < 0 || y < 0 || x >= width || y >= tall) return;
            const n = y * width + (flip ? width - 1 - x : x);
            // Laid in dots over what is there
            if (one < 0) { const old = cells[n]; one = (old >> 16) > 8 ? (old >> 8) & 255 : old & 255; }
            cells[n] = one | (two << 8) | (Math.round(clamp(share) * 16) << 16);
        };
        const over = (x, y, color, share) => { if (share > 0.03) put(x, y, -1, color, share); };

        // The moon or the sun is large and low, just where a Pokémon will stand before it. The sky is lighter around it.
        const all = glass / (Math.min(W, H) * 0.475);  // Less in a large window, so that all of it is in the ring
        const disc = Math.round(Math.min(H * 0.2, W * 0.31) * all), middle = shore - Math.round(H * 0.225 * all), air = Math.round(H * 0.74), last = tone.sky.length - 1;
        for (let y = 0; y < tall; y += 1) for (let x = 0; x < width; x += 1) {
            const near = clamp(1 - (Math.hypot(x - R, y - middle) - disc) / (disc * 1.5)), at = Math.min(last, clamp((y - shore + air) / air) * last + near * near * 1.5), i = Math.min(last - 1, Math.floor(at));
            put(x, y, tone.sky[i], tone.sky[i + 1], at - i);
        }
        if (tone.stars.length) for (let i = 0; i < width * 1.1; i += 1) {
            const [x, y] = [Math.floor(hash(i) * width), Math.floor(hash(i + 900) ** 1.4 * (shore - H * 0.2))];
            if ((cells[y * width + x] & 255) > tone.sky[3]) continue;  // None where the sky is light
            put(x, y, tone.stars[i % 6 ? 0 : 1]);
            if (i % 41 === 0) for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) put(x + dx, y + dy, tone.stars[0]);
        }

        const glow = 10;
        for (let y = -disc - glow; y <= disc + glow; y += 1) for (let x = -disc - glow; x <= disc + glow; x += 1) {
            const far = Math.hypot(x, y);
            if (far > disc + 0.4) { over(R + x, middle + y, tone.disc[1], (1 - (far - disc) / glow) * 0.45); continue; }
            const spot = hour.spots && noise2(x / 9 + 40, y / 8 + 40) + noise2(x / 4 + 90, y / 4 + 90) * 0.35 > 0.82;
            if (far > disc - 1.6 && x + y < 0) put(R + x, middle + y, tone.disc[2]);
            else put(R + x, middle + y, tone.disc[spot ? 1 : 0], tone.disc[1], clamp((y / disc + (hour.spots ? 0.1 : 0.3)) * 0.8));
        }

        // Long, thin clouds, lit from below
        for (const [u, up, long] of [[-0.62, 0.62, 0.5], [0.55, 0.52, 0.62], [-0.24, 0.29, 0.4], [-1.45, 0.43, 0.6], [1.42, 0.7, 0.5], [-0.1, 0.78, 0.36], [2.1, 0.5, 0.7], [-2.1, 0.66, 0.7]]) {
            const [x0, y0, half] = [R + u * reach, shore - up * H, (long * reach) / 2];
            for (let row = -4; row <= 1; row += 1) {
                const size = half * [0.14, 0.3, 0.52, 0.8, 1, 0.6][row + 4], shift = [0.3, 0.22, 0.05, -0.12, 0, 0.2][row + 4] * half;
                for (let x = -size; x <= size; x += 1) if (noise((x + shift) * 0.16 + u * 70 + row * 0.4) > 0.12 + Math.abs(x / size) ** 5 * 0.6) put(x0 + x + shift, y0 + row, tone.cloud[row > -1 || (row > -3 && noise(x * 0.3 + row * 3) > 0.62) ? 0 : 1]);
            }
        }

        // Far mountains, only a shape in the haze
        for (let x = 0; x < width; x += 1) {
            const u = x - R, up = H * (0.075 + 0.085 * noise(u / 27 + 60) + 0.035 * noise(u / 9 + 20) + 0.012 * noise(u / 3)) * (0.75 + 0.25 * Math.min(1, Math.abs(u) / (reach * 0.5)));
            for (let y = Math.round(shore - up); y < shore; y += 1) put(x, y, tone.far[noise(u / 7 + y / 11) > 0.5 ? 0 : 1], tone.haze[0], (y - shore + up) / up);
        }

        // The great ones: a ridge comes down from each summit, with light on the side of the moon or sun.
        // Gullies run from the summit like rays, and the snow reaches down in them.
        const peaks = [[2.75, 0.31, 0.5], [-2.7, 0.36, 0.5], [1.95, 0.24, 0.4], [-1.9, 0.26, 0.42], [1.32, 0.35, 0.46], [-1.36, 0.27, 0.44], [0.72, 0.29, 0.36], [-0.66, 0.42, 0.45]];
        peaks.forEach(([u, high, wide], salt) => {
            const [px, ph, pw, toLight] = [R + u * reach, high * H, Math.min(wide * H, reach * 1.05), u < 0 ? 1 : -1];
            for (let x = Math.floor(px - pw); x <= px + pw; x += 1) {
                const away = Math.abs(x - px) / pw;
                const rough = ((noise(x * 0.11 + salt * 9) - 0.5) * 0.13 + (noise(x * 0.42 + salt * 31) - 0.5) * 0.06) * ph * Math.min(1, away * 5);
                const top = shore - ph * (0.6 * Math.max(0, 1 - away) ** 1.9 + 0.4 * (1 - away)) - rough;
                for (let y = Math.round(top); y < shore; y += 1) {
                    const depth = y - shore + ph + 2;
                    const ridge = px + (noise(depth * 0.09 + salt * 17) - 0.4) * depth * 0.34 * toLight + (noise(depth * 0.45 + salt * 5) - 0.5) * 3;
                    const side = (x - ridge) * toLight, ray = (x - px) / (depth * 0.75 + 5);
                    const gully = noise2(ray * 9 + salt * 13, depth * 0.07);
                    const lit = side > 0 ? gully > 0.3 : gully > 0.8;
                    const snowy = depth < ph * (0.44 + 0.75 * (noise(ray * 10 + salt * 41) - 0.5)) || (gully > 0.74 && depth < ph * 0.72);
                    put(x, y, (snowy ? tone.snow : tone.rock)[lit ? 0 : 1], tone.haze[0], clamp((depth / ph - 0.42) * 1.25) * 0.95);
                }
            }
        });

        // Woods: small and pale at the far shore, tall and dark at the sides, open in the middle
        const tree = (x, foot, size, [lit, dark], toLight) => {
            for (let i = 0; i < size; i += 1) {
                const half = Math.floor(i * 0.2 + (i % 5) * 0.55 + (i > 2 ? 0.4 : 0));
                for (let dx = -half; dx <= half; dx += 1) put(x + dx, foot - size + i, i % 5 && dx * toLight > half * 0.35 ? lit : dark);
            }
        };
        const wild = Math.min(H, W * 1.05);  // Lower in a narrow window, so that they don't hide the rest during the turn
        const wood = (pair, step, rise, sizes) => {
            // From the middle outward, so that the lit side of each tree stays in sight
            for (let i = 0; i < width; i += step) {
                const u = i % (step * 2) ? i / 2 : -i / 2, x = Math.round(R + u), hill = rise(Math.abs(u) / reach) * wild * (0.8 + 0.4 * noise(u / 31 + 7));
                if (hill <= 0) continue;
                for (let y = 0; y < hill; y += 1) for (let dx = 0; dx < step; dx += 1) put(x + dx, shore - 1 - y, pair[1]);
                const size = sizes * Math.min(1, 0.3 + hill / (wild * 0.05));
                tree(x + hash(x) * step, shore - hill * 0.55, size * (0.7 + hash(x + 5) * 0.6), pair, u < 0 ? 1 : -1);
                tree(x + hash(x + 9) * step, shore, size * (0.8 + hash(x + 8) * 0.6), pair, u < 0 ? 1 : -1);
            }
        };
        wood(tone.wood, 3, (away) => 0.012 + 0.05 * clamp(away - 0.25), wild * 0.035);
        wood(tone.near, 5, (away) => 0.13 * clamp((away - 0.55) * 1.4), wild * 0.105);

        // The lake between the far shore and the line: the woods lie dark on it, and below the disc its light, in strokes
        for (let y = shore; y < tall; y += 1) for (let x = 0; x < width; x += 1) {
            const down = (y - shore + 0.5) / band, streak = noise(x / 13 + y * 31.7) * 0.7 + noise(x / 4 + y * 17.3) * 0.3, away = Math.abs(x - R) / reach;
            const shine = down * 0.5 + (streak - 0.5) * 1.5 + 0.25 - away * 1.1, dark = tone.wood[away > 0.75 || y === shore ? 1 : 0];
            if (shine > 0.42) put(x, y, tone.lake[0], tone.lake[1], (shine - 0.42) * 2.2); else put(x, y, dark, tone.lake[0], 0.25 + down * 0.45 + (streak - 0.5) * 0.9 - away * 0.25);
        }
        branch(H, reach * 0.45, put, tone, [R + tip.u, tall + tip.v], Math.max(40, W / 2 - tip.u + 26));

        // Its colors in the air and under water: darker with the depth, with streaks where the water is moved
        const [deep, bright, wet] = [stage.rgb(hour.deep), stage.rgb(hour.lake[0]), stage.rgb(hour.wet).map((part) => part / 255)];
        const look = (share) => {
            const tones = new Uint32Array(1024);
            for (let n = 0; n < 1024; n += 1) {
                const color = colors[n & 63], down = ((n >> 6) & 7) / 7, streak = (n >> 9) * 0.22 * share;
                if (!color) continue;
                // Yellow light would become green in blue water, so it keeps more of its own color.
                const own = color[0] - color[2] > 40 && deep[2] > 110 ? 0.35 : 1;
                const [r, g, b] = color.map((part, i) => Math.round(stage.lerp(stage.lerp(part * stage.lerp(1, wet[i], (0.35 + down * 0.45) * own * share), deep[i], down * 0.4 * own * share), bright[i], streak)));
                tones[n] = (255 << 24) | (b << 16) | (g << 8) | r;
            }
            return tones;
        };
        return {cells, look, air: look(0), water: look(1)};
    }

    // For each cell of a world how deep it looks in the water, from 0 to 7, and 8 more for a bright streak
    function depths(stage, {R, tall, band}) {
        const width = R * 2, depth = new Uint16Array(width * tall);
        for (let y = 0; y < tall; y += 1) for (let x = 0, down = tall - 1 - y, row = noise(down * 0.83 + 3); x < width; x += 1) {
            const level = down < band ? 0 : clamp(Math.floor(1 + ((down - band) / (stage.H * 0.5)) * 6 + noise(x / 15 + down * 3.7) * 1.3 - 0.3), 0, 7);
            depth[y * width + x] = (level | (down > band && row > 0.6 && noise(x / (9 + down * 0.16) + down * 7.7) > 0.76 ? 8 : 0)) << 6;
        }
        return depth;
    }

    // ---------------- Leaves ----------------
    // Leaning to one side, lying flat, and the small ones that still hang on the branch
    const TILTED = ['............d', '.........ddld', '.......ddlld.', '.....ddlllvd.', '....dlllvvmd.', '...dllvvlmmd.', '...dlvlmmmd..', '...dvmmmmd...', '..dvdmmdd....', '.dd..dd......', 'd............'];
    const FLYING = ['......ddddd...', '...dddllllldd.', '.ddllllvvvvvmd', 'ddvvvvmmmmmmd.', '..dddmmmmddd..', '.....dddd.....'];
    const HANGING = [
        ['...d...', '...d...', '..dld..', '.dllmd.', 'dlllmmd', 'dllvmmd', 'dllvmmd', '.dlvmd.', '..dmd..', '...d...'],
        ['....dd.', '..ddlld', '.dllvmd', 'dllvmmd', 'dlvmmd.', 'dvmmd..', '.ddd...'],
    ];
    function leaf(x, y, shape, flip, dot) {
        const [left, top] = [Math.round(x) - (shape[0].length >> 1), Math.round(y) - (shape.length >> 1)];
        shape.forEach((row, down) => [...row].forEach((mark, across) => { if (mark !== '.') dot(left + (flip ? row.length - 1 - across : across), top + down, 'lmvd'.indexOf(mark)); }));
    }
    const inColors = (pen, colors) => (x, y, k) => { pen.fillStyle = colors[k]; pen.fillRect(x, y, 1, 1); };
    // It lets go of the branch at `from` and sways down to x, y, where it lies from `at` on.
    function falling(stage, t, {at, time, colors, u}, from, x, y) {
        const left = (at - t) / time;
        if (left <= 0 || left > 1) return;
        const swing = left * Math.PI * 3, wide = Math.min(stage.W * 0.06, 20) * Math.min(1, left * 2.5, (1 - left) * 4), speed = Math.cos(swing);
        leaf(x + (Math.sin(swing) + Math.sign(u) * 0.8) * wide, stage.lerp(y, from, left ** 0.85) - Math.abs(Math.sin(swing)) * 5 * Math.min(1, left * 4), Math.abs(speed) < 0.35 ? FLYING : TILTED, speed > 0, inColors(stage.front, colors));
    }

    // A branch from the shore on our side reaches into the picture, so near that it is almost only a shape.
    // The leaves on it have the color of a Pokémon, in three shades.
    function branch(H, reach, put, {bark: [lit, dark], leaves}, [x0, y0], long) {
        const spots = [];
        const wood = (x, y, thick) => {
            for (let down = 0; down < Math.ceil(thick); down += 1) for (let across = 0; across < Math.ceil(thick); across += 1) put(x + across, y - thick / 2 + down, dark);
            if (thick > 1.9 && noise(x * 0.3) > 0.25) put(x, y + thick / 2 - 1, lit);  // Light from the low moon or sun
        };
        for (let k = 0; k <= long * 1.4; k += 1) {
            const s = k / long, x = x0 + s * long, y = y0 - H * 0.115 * s ** 0.75 + Math.sin(s * 7) * 2.2;
            wood(x, y, 1.6 + s * 5);
            if (k > 7 && hash(k * 1.7) < 0.1) {  // A twig, some hang and some stand
                const [size, way, down] = [5 + hash(k) * 13 + s * 5, -0.35 - hash(k + 3) * 0.9, hash(k + 7) < 0.7 ? 0.75 : -0.5];
                for (let i = 0; i < size; i += 1) wood(x + i * way, y + i * down * (1 - i / size / 3), i < size * 0.4 ? 2 : 1);
                for (let i = 0; i < 1 + hash(k + 5) * 2; i += 1) spots.push([x + size * way * (1 - i * 0.7) - 3, y + size * down * (0.7 - i * 0.4) + 5, hash(k + i + 50)]);
            }
        }
        // Those behind first, and darker
        for (const [x, y, near] of [...spots.sort((one, two) => one[2] - two[2]), [x0 - 3, y0 + 5, 0.93]]) {
            const shade = near < 0.3 ? 8 : near < 0.6 ? 4 : 0;
            leaf(x, y, near * 7 % 1 > 0.45 ? TILTED : HANGING[near * 11 % 1 > 0.5 ? 0 : 1], near * 5 % 1 > 0.75, (px, py, k) => put(px, py, leaves[shade + k]));
        }
    }

    // ---------------- The near shore ----------------
    // Where the player stands: a cove with sand at the water, grass, flowers in the color of a Pokémon, and stones.
    function shore(stage, hour, color, room, salt) {
        const {W, H, home, mix, ease, dither} = stage, [edge, sand, ...grass] = hour.bank;
        const low = home.y - Math.max(5, Math.round(H * 0.034)), high = Math.round(H * 0.09), top = low - high - 4;
        const picture = stage.canvas(W, H - top), pen = stage.context(picture), dot = (x, y, paint, w, h) => stage.dot(x, y - top, paint, w, h, pen);
        const line = Array.from({length: W}, (_, x) => {
            const away = clamp((Math.abs(x - home.x) - room) / Math.max(20, W / 2 - room));
            return low - Math.round(high * ease.inOut(away) + (noise(x / 13 + salt) - 0.5) * 3 + (noise(x / 4 + salt) - 0.5) * 1.6);
        });
        const at = (x) => line[clamp(Math.round(x), 0, W - 1)];
        for (let x = 0; x < W; x += 1) for (let y = line[x]; y < H; y += 1) {
            const down = y - line[x], beach = 3 + noise(x / 9 + salt * 3) * 3, deep = clamp((y - low + 6) / (H - low + 4));
            if (down < 1) dot(x, y, noise(x / 5 + salt) > 0.35 ? edge : sand, 1, 1);
            else if (down < beach) dot(x, y, hash(x * 3.1 + y * 17.7) > 0.86 ? edge : down === 1 || hash(x + y * 31) > 0.8 ? grass[1] : sand, 1, 1);
            else {
                const tone = deep * 2.4 + (noise2(x / 14 + salt, y / 5) - 0.5) * 0.9, i = clamp(Math.floor(tone), 0, 2);
                dot(x, y, grass[1 + (tone - i > dither(x, y) ? Math.min(i + 1, 2) : i)], 1, 1);
            }
        }
        // Blades in rows from the back to the front. The light comes from behind, so the tips shine.
        for (let row = 5; row < H - low + high; row += 3) for (let x = (row * 7) % 3; x < W; x += 2) {
            const foot = at(x) + row + Math.round(hash(x + row * 13)), long = 2 + hash(x * 1.3 + row) * 4 + clamp(row / 40) * 3, lean = hash(x + row * 5) > 0.5 ? 1 : -1;
            if (hash(x * 7 + row * 3 + salt) < 0.42 || foot > H + 4) continue;
            const near = clamp((foot - low) / (H - low));
            for (let i = 0; i < long; i += 1) dot(x + (i > long * 0.6 ? lean : 0), foot - i, i > long - 2 ? grass[near < 0.45 ? 0 : 1] : i > long * 0.4 ? grass[near < 0.45 ? 1 : 2] : grass[near < 0.45 ? 2 : 3], 1, 1);
        }
        const [light, dark] = [mix(color, '#ffffff', 0.45), mix(color, hour.bank[5], 0.35)];
        for (let i = 0; i < W / 11; i += 1) {
            const x = 3 + hash(i * 3 + salt) * (W - 6), y = at(x) + 8 + hash(i + salt * 7) * (H - low) * 0.8;
            if (Math.abs(x - home.x) < room * 0.7) continue;
            dot(x, y, grass[2], 1, 4);
            if (i % 3) { dot(x - 1, y - 1, light, 3, 1); dot(x, y - 2, light, 1, 3); dot(x, y - 1, edge, 1, 1); dot(x + 1, y, dark, 1, 1); } else { dot(x, y - 1, light, 1, 1); dot(x, y, dark, 1, 1); }
        }
        // Round stones, half in the water
        const [stoneLit, stoneDark] = [mix(hour.rock[0], hour.snow[1], 0.35), mix(hour.rock[1], hour.bank[5], 0.4)];
        for (const [u, wide] of [[-0.68, 14], [-0.55, 7], [0.5, 9], [0.7, 6], [0.8, 16]]) {
            const x0 = home.x + u * (W / 2) + Math.sign(u) * Math.max(0, room - Math.abs(u) * (W / 2) + wide), tall = wide * 0.62, y0 = at(x0) + 2;
            if (x0 < 2 || x0 > W - 3) continue;
            for (let y = -Math.ceil(tall); y <= 2; y += 1) for (let x = -wide; x <= wide; x += 1) {
                const far = Math.hypot(x / wide, y / tall);
                if (far > 1 || (y > 0 && Math.abs(x) > wide * 0.85)) continue;
                const rim = Math.hypot((x + Math.sign(u)) / wide, (y - 1) / tall) > 1, turn = (-y / tall) * 0.7 - (x * Math.sign(u)) / wide * 0.5 + (hash(x * 3 + y * 11 + salt) - 0.5) * 0.3;
                dot(x0 + x, y0 + y, far > 0.8 && y < -tall * 0.35 ? edge : rim ? hour.near[1] : turn > 0.5 ? hour.snow[1] : turn > 0.05 ? stoneLit : stoneDark, 1, 1);
            }
        }
        // Reeds at both sides, from the front to the back. They sway, so they are drawn in every picture.
        const reeds = [];
        for (let i = 0; i < (W < 200 ? 9 : 15); i += 1) {
            const side = i % 2 ? 1 : -1, u = 1 + hash(i + salt * 11) ** 1.3 * Math.max(7, Math.min(W * 0.1, W / 2 - room - 4)), long = H * (0.16 + hash(i + 40 + salt) * 0.17), x = side < 0 ? u : W - 1 - u;
            reeds.push({x, foot: at(x) + 6 + (i % 4) * 4, long: Math.round(long), lean: -side * (0.05 + hash(i + 60) * 0.14), head: i % 5 < 3, phase: hash(i + 80) * 6});
        }
        return {picture, top, low, reeds, hour};
    }
    // `out` is how far it is away below, in cells
    function drawShore(stage, t, {picture, top, reeds, hour}, out) {
        const {g, H} = stage;
        if (out >= H - top) return;
        g.drawImage(picture, 0, top + out);
        for (const {x, foot: y, long, lean, head, phase} of reeds) {
            // They stand so near that the picture passes between them: they leave at the sides.
            const foot = y + out, side = x < stage.W / 2 ? -1 : 1, aside = Math.round((out / (H - top)) * ((side < 0 ? x : stage.W - x) + 12 + Math.abs(lean) * long)) * side, bend = (i) => x + aside + lean * i + (Math.sin(t / 1500 + phase) * 1.7 * i * i) / (long * long) + (head ? 0 : Math.sign(lean) * 9 * (i / long) ** 3);
            for (let i = 0; i < long; i += 1) {
                const [wide, at] = [head || i > long * 0.7 ? 1 : 2, bend(i)];
                stage.dot(at, foot - i, hour.bank[5], wide, 1);
                if (i > long * 0.15) stage.dot(at + (lean > 0 ? wide : -1), foot - i, hour.bank[head ? 4 : 3], 1, 1);
            }
            if (head) for (let i = 0; i < 9; i += 1) { stage.dot(bend(long) - 1, foot - long - i, hour.bark[i % 9 ? 0 : 1], 3, 1); if (i > 0 && i < 8) stage.dot(bend(long) - (lean > 0 ? -1 : 1), foot - long - i, hour.bank[1], 1, 1); }
        }
    }
    function shade(stage, color, half, strong) {
        for (let v = -2; v <= 2; v += 1) for (let u = -Math.round(half); u <= half; u += 1) {
            const far = (u / half) ** 2 + (v / 2.6) ** 2;
            if (far < 1 && (1 - far * 0.5) * strong > stage.dither(stage.home.x + u, stage.home.y + v)) stage.dot(stage.home.x + u, stage.home.y + v, color);
        }
    }

    // ---------------- Rings ----------------
    // A ring begins at u, v: cells from the middle of the line. It grows up to `reach`.
    const grown = (ring, t) => ring.reach * (1 - (1 - clamp((t - ring.at) / ring.life)) ** 1.7);
    const halfAt = (radius, away, flat) => Math.sqrt(Math.max(0, radius ** 2 - (away / flat) ** 2));

    // How far the rings push a row of the water aside, `down` cells below the line
    function push(rings, t, down) {
        let sum = 0;
        for (const ring of rings) {
            const age = (t - ring.at) / 1000, far = Math.abs(down - ring.v) / ring.flat;
            if (age > 0 && ring.strong && far < grown(ring, t)) sum += ring.strong * Math.exp(-age * 2.6) * Math.sin(far * 0.19 - age * 12);
        }
        // Once the show is over, the water never lies quite still.
        return Math.round(sum + 0.8 * clamp((t - TURNED) / (LENGTH - TURNED)) * Math.sin(down * 0.5 - t * 0.0015) * Math.sin(down * 0.17 + 2));
    }

    // The crests of a ring, from one row to another
    function crests(stage, pen, ring, t, from, to) {
        const {home: {x}, state: {line: y}} = stage, left = 1 - clamp((t - ring.at) / ring.life), size = grown(ring, t);
        if (t < ring.at || left <= 0) return;
        for (let i = 0; i < ring.count; i += 1) {
            const radius = size - i * ring.gap, light = left * (1 - i / (ring.count + 1));
            if (radius < 2) break;
            pen.globalAlpha = light > 0.55 ? 1 : light > 0.3 ? 0.65 : light > 0.12 ? 0.35 : 0.18;
            pen.fillStyle = i ? ring.color[1] : ring.color[0];
            for (let v = Math.max(from, Math.ceil(ring.v - radius * ring.flat)); v <= Math.min(to, ring.v + radius * ring.flat); v += 1) {
                const away = v - ring.v, half = Math.round(halfAt(radius, away, ring.flat)), wide = Math.max(1, half - Math.round(halfAt(radius, Math.abs(away) + 1, ring.flat)));
                for (let dx = 0; dx < wide; dx += 5) {  // In strokes with gaps, as light lies on water
                    const long = Math.min(5, wide - dx);
                    if (wide > 5 && hash(dx + v * 3 + i * 7) < 0.3) continue;
                    pen.fillRect(x + ring.u - half + dx, y + v, long, 1);
                    pen.fillRect(x + ring.u + half - dx - long, y + v, long, 1);
                }
            }
        }
        pen.globalAlpha = 1;
    }

    // Drops that jump up where feet come down on the water
    function splash(stage, t, at, u, v, color) {
        const k = (t - at) / 420, [x, y] = [stage.home.x + u, stage.state.line + v];
        if (k <= 0 || k >= 1) return;
        for (let i = 0; i < 12; i += 1) {
            const side = i % 2 ? 1 : -1, far = side * (5 + hash(i) * 6 + (6 + hash(i + 9) * 16) * k), up = (6 + hash(i + 4) * 13) * 4 * k * (1 - k), size = k < 0.6 && i % 3 === 0 ? 2 : 1;
            stage.dot(x + far, y - up - size, color, size, size, stage.front);
        }
    }

    // ---------------- The Pokémon ----------------
    // One of them upright in a picture of its own, row by row, so that it leans, squashes and ripples in whole
    // pixels. `sway` pushes a row aside, `cut` says which parts of a row to take away, both by the height in cells.
    function body(stage, slot, mon, {size = 1, lean = 0, high = 1, wet = 0, sway = null, cut = null}) {
        const {art, unit} = mon, F = stage.cell / 2, target = stage.state.slots[slot], pen = target.getContext('2d');
        const [width, height] = [Math.round((art.width * unit * size * (1 + (1 - high) * 0.7)) / 2), Math.round((art.height * unit * size * high) / 2)];
        const [left, foot] = [Math.round((target.width - width) / 2), target.height];
        pen.clearRect(0, 0, target.width, target.height);
        for (const [image, share] of [[art, wet < 1 ? 1 : 0], [mon.wetArt, wet]]) {
            if (!share) continue;
            pen.globalAlpha = share;
            if (!lean && !sway) pen.drawImage(image, left, foot - height, width, height);
            else for (let up = 0; up < height; up += 1) {
                pen.drawImage(image, 0, Math.floor(((height - up - 0.5) / height) * art.height), art.width, 1, left + Math.round(lean * up + (sway ? sway(up / F) * F : 0)), foot - 1 - up, width, 1);
            }
        }
        pen.globalAlpha = 1;
        if (cut) for (let up = 0; up < height * 1.05; up += 1) for (const [from, to] of cut(up / F)) {
            if (to > from) pen.clearRect(Math.round(target.width / 2 + from * F), foot - 1 - up, Math.round((to - from) * F), 1);
        }
        return target;
    }
    // Draws it with its feet at u, v from the middle of the line: upright, as a mirror shows it, or turned around
    function stand(stage, picture, {u, v, lift}, way) {
        const {fine} = stage, F = stage.cell / 2;
        fine.save();
        fine.translate(Math.round(u * F), Math.round((v + (way === 'up' ? -lift : lift)) * F));
        if (way !== 'up') fine.scale(way === 'turned' ? -1 : 1, -1);
        fine.drawImage(picture, -picture.width / 2, -picture.height);
        fine.restore();
    }

    // How it stands at t. A hop is [start, end, height, where it goes], a lean [time, lean].
    function pose(stage, t, place, hops, leans, bow) {
        let [now, lift, high] = [place, 0, 1];
        for (const [from, to, top, goal] of hops) {
            const k = (t - from) / (to - from);
            if (k > 0 && k < 1) {
                lift = top * 4 * k * (1 - k);
                high = k < 0.35 ? 1.06 : 1;
                if (goal) now = {u: stage.lerp(now.u, goal.u, k), v: stage.lerp(now.v, goal.v, k), size: stage.lerp(now.size, goal.size, k)};
            } else if (t > from - 100 && k <= 0) high = 1 - 0.12 * clamp((t - from + 100) / 70);
            else if (k >= 1) { if (goal) now = goal; if (t < to + 170) high = 0.86 + 0.14 * ((t - to) / 170); }
        }
        // It bends down to the line and comes up again.
        if (bow) high *= 1 - 0.17 * stage.ease.inOut(stage.span(t, bow[0], bow[1])) * (1 - stage.ease.inOut(stage.span(t, bow[2], bow[3])));
        let lean = leans[0][1];
        for (let i = 1; i < leans.length; i += 1) if (t > leans[i - 1][0]) lean = stage.lerp(leans[i - 1][1], leans[i][1], stage.ease.inOut(stage.span(t, leans[i - 1][0], leans[i][0])));
        return {...now, lift, high, lean};
    }
    const ownPose = (stage, t) => pose(stage, t, stage.state.atHome, stage.state.ownHops, [[0, 0], [760, 0], [920, -0.12], [1140, -0.12], [1310, 0.06], [1460, 0], [TURNED + 20, 0], [TURNED + 130, 0.1], [TURNED + 310, -0.1], [TURNED + 440, 0]], [1660, 1810, 1830, 1840]);
    const newPose = (stage, t) => pose(stage, t, {u: 0, v: 0, size: stage.state.theirs.fit}, stage.state.newHops, [[1120, 0], [1220, 0.1], [1330, -0.08], [1420, 0], [TURNED + 440, 0], [TURNED + 560, 0.07], [HOP - 170, 0.07], [HOP - 90, 0]], [1660, 1810, 1830, 1840]);

    // ---------------- One picture, while the line lies level ----------------
    // `up` is the world above. The water shows `down`, and inside the ring `opening` it shows `inner`, each with 1 if left
    // is left, or -1 if it is turned around. `under` and `within` are who stands in them.
    function level(stage, t, {up, down, inner, opening, rings, upper, under, within, leaves, hours, near, out}) {
        const {g, front, fine, state, W, H, home: {x}} = stage, {R, tall, band, line, image, pixels, depth} = state, F = stage.cell / 2, width = R * 2;
        const radius = opening ? Math.max(0, grown(opening, t) - 5) : 0, inside = (v) => (radius ? halfAt(radius, v - opening.v, opening.flat) : 0);
        const row = (y, from, to, [world, way], tones, at, shift) => {
            const {cells} = world, grid = (y & 3) << 2;
            for (let i = clamp(from, 0, W), n = y * W + i, s = at * width + (way > 0 ? R + i - x - shift : R - 1 - i + x + shift); i < clamp(to, 0, W); i += 1, n += 1, s += way) {
                const cell = cells[s];
                pixels[n] = tones[((cell >> 16) > GRID[grid | (i & 3)] ? (cell >> 8) & 63 : cell & 63) | depth[s]];
            }
        };
        for (let y = 0; y < line; y += 1) row(y, 0, W, [up, 1], up.air, tall - line + y, 0);
        for (let v = 0; v < H - line; v += 1) {
            const shift = push(rings, t, v), half = Math.round(inside(v)), [from, to] = half ? [x + opening.u - half, x + opening.u + half] : [W, W];
            row(line + v, 0, from, down, down[0].water, tall - 1 - v, shift);
            if (half) { row(line + v, from, to, inner, inner[0].water, tall - 1 - v, shift); row(line + v, to, W, down, down[0].water, tall - 1 - v, shift); }
        }
        if (t > TOUCH && t < TURNED + 700) beam(stage, t, t < TURN ? 0 : Math.PI);
        g.putImageData(image, 0, 0);
        glints(stage, t, (u, v) => (radius && Math.abs(u - opening.u) < inside(v) ? hours[1] : hours[0]));
        for (const ring of rings) crests(stage, g, ring, t, 2 - band, H);
        for (const [u, v, colors] of leaves) { stage.dot(x + u - 5, line + v + 3, state.late.near[0], 10, 1); leaf(x + u, line + v, FLYING, false, inColors(g, colors)); }

        if (under?.[1].calm < 1) light(stage, t, under[1], under[0].w * under[1].size, 1 - under[1].calm);
        fine.translate(x * F, line * F);
        const sway = (v, side) => (high) => push(rings, t, v + high) * side;
        if (under) {
            // The picture of one that is turned around has its left at the right.
            const [who, how, way] = under, side = way === 'turned' ? -1 : 1, u = radius ? opening.u - how.u : 0;
            stand(stage, body(stage, 0, who, {...how, sway: sway(how.v, side), cut: radius ? (high) => { const half = inside(high + how.v + how.lift); return [[side * u - half, side * u + half]]; } : how.calm < 1 ? strokes(t, who.w * how.size, (1 - how.calm) * Math.min(1, 0.55 + (who.h * how.size) / 90)) : null}), how, way);
        }
        if (within && radius) {
            const [who, how, way] = within, side = way === 'turned' ? -1 : 1, u = side * (opening.u - how.u);
            stand(stage, body(stage, 1, who, {...how, sway: sway(how.v, side), cut: (high) => { const half = inside(high + how.v + how.lift); return [[-999, u - half], [u + half, 999]]; }}), how, way);
        }
        // In front of whoever stands on this side, a ring only shows below the feet.
        for (const ring of rings) crests(stage, front, ring, t, Math.max(1, (upper ? upper[1] : state.rests).v + 2), H);
        if (near && out < H - near.top) {
            // The shore hides what the water shows behind it.
            fine.setTransform(1, 0, 0, 1, 0, 0);
            for (const [pen, size] of [[fine, F], [front, 1]]) {
                pen.globalCompositeOperation = 'destination-out';
                pen.drawImage(near.picture, 0, Math.round((near.top + out) * size), W * size, near.picture.height * size);
                pen.globalCompositeOperation = 'source-over';
            }
            drawShore(stage, t, near, out);
            const foot = upper ? upper[1] : {...state.rests, lift: 0}, half = (upper ? upper[0] : state.theirs).w * foot.size * 0.42;
            if (line + foot.v + 2 >= near.low + out) shade(stage, stage.mix(near.hour.bank[5], '#000000', 0.35), half * (1 - foot.lift / H), 0.75 - foot.lift / (H * 0.12));
            fine.translate(x * F, line * F);
        }
        if (upper) stand(stage, body(stage, 2, ...upper), upper[1], 'up');
    }

    // The surface lies in thin strokes over an image in the water, so that nobody takes it for a swimmer.
    const strokes = (t, wide, many) => (high) => {
        const row = Math.floor(high), half = (noise(row * 1.7 + t * 0.0007) - 1 + 0.36 * many) * wide * 1.1, at = (noise(row * 3.1 + t * 0.0004) - 0.5) * wide;
        return half > 0.5 ? [[at - half, at + half]] : [];
    };

    // A little of the light of their touch stays with the own one and lies on the line where it stands.
    function light(stage, t, {u, lift}, wide, share) {
        const {g, home: {x}, state: {line, lines}, dither} = stage, on = share * (0.8 + 0.2 * Math.sin(t / 800)) * (1 - lift / stage.H), half = Math.round(wide * 0.36 + 5);
        for (let dy = -4; dy <= 7; dy += 1) for (let dx = -half; dx <= half; dx += 1) {
            const far = Math.hypot(dx / half, dy / 6), [px, py] = [Math.round(x + u) + dx, line + dy];
            if (dy === 0 && Math.abs(dx) < half * 0.62 * on) stage.dot(px, py, '#fffdf0', 1, 1, g);
            else if ((1 - far) * 0.8 * on > dither(px, py)) stage.dot(px, py, lines[0], 1, 1, g);
        }
    }

    // Light that comes and goes on the water, slowly, most of it below the moon or sun. `hourAt` says whose water it is.
    function glints(stage, t, hourAt) {
        const {W, H, home: {x}, state: {line}} = stage, calm = clamp(Math.max((TURN - t) / 400, (t - TURNED) / 400));  // None of them during the turn
        for (let i = 0; i < 46; i += 1) {
            const near = i % 3, v = 1 + Math.round(hash(i + 70) ** 1.5 * H * 0.42), shine = Math.sin(t / (900 + hash(i) * 900) + hash(i + 31) * 6.3) - (1 - calm) * 0.5;
            if (shine < 0.55) continue;
            const u = (hash(i + 13) - 0.5) * (near ? Math.min(W * 0.6, H * 0.42) : W), long = Math.round((shine > 0.8 ? 5 : 3) + v / 24), hour = hourAt(u, v);
            stage.dot(x + u - (long >> 1), line + v, stage.mix(hour.lake[0], hour.glint, shine > 0.8 ? 0.7 : 0.2), long, 1);
        }
    }

    // The ring of light around their feet. It opens at the touch, stays, and goes on over the water when all is done.
    const ringAt = (stage, t) => stage.state.glass * stage.ease.out(stage.span(t, TOUCH, TOUCH + 620)) + 26 * stage.ease.out(stage.span(t, TURNED, TURNED + 700));

    // Light runs out along the line from where their feet touch to the ring, which has the colors of both.
    function beam(stage, t, angle) {
        const {state, W, H, home: {x}, ease, span} = stage, {line, pixels, shine: [white, ours, other]} = state;
        const [cos, sin] = [Math.cos(angle), Math.sin(angle)], left = 1 - ease.inOut(span(t, TURNED, TURNED + 700)), size = ringAt(stage, t);
        const put = (px, py, color) => { if (px >= 0 && px < W && py >= 0 && py < H) pixels[py * W + px] = color; };
        const dotted = (px, py, share, color) => { if (share * 16 > GRID[((py & 3) << 2) | (px & 3)]) put(px, py, color); };
        const radius = Math.round((H * 0.1 + state.widest * 0.3) * ease.out(span(t, TOUCH, TOUCH + 450)) * left);
        for (let dy = -radius; dy <= radius; dy += 1) for (let dx = -radius; dx <= radius; dx += 1) dotted(x + dx, line + dy, (1 - Math.hypot(dx, dy) / radius) * 0.42, white);
        for (let u = 0; u < size; u += 0.7) {
            const strong = left * 1.2 - noise(u * 0.09 + 3) * 0.3, near = clamp(1 - u / 40) * left;
            if (strong <= 0.05) continue;
            const thick = near > 0.55 ? 2 : 1;
            for (const side of [1, -1]) for (let v = 0.5 - thick; v < thick; v += 0.7) put(Math.floor(x + side * u * cos + v * sin), Math.floor(line - side * u * sin + v * cos), near > 0.3 ? white : v < 0 ? ours : other);
        }
        // A bright edge, light around it, and one thin ripple that runs ahead
        const wide = 11, ends = 1 - 0.13 * Math.sin(angle);
        for (let dy = -Math.ceil(size) - wide; dy <= size + wide; dy += 1) {
            const outer = Math.sqrt(Math.max(0, (size + wide) ** 2 - dy * dy)), inner = Math.sqrt(Math.max(0, (size - wide) ** 2 - dy * dy));
            for (let dx = Math.floor(-outer); dx <= outer; dx += 1) {
                if (dx > -inner && dx < inner) dx = Math.ceil(inner);
                const px = x + dx, py = line + dy, off = Math.hypot(dx + 0.5, dy + 0.5) - size;
                if (px < 0 || px >= W || py < 0 || py >= H) continue;
                const color = (dx + 0.5) * sin + (dy + 0.5) * cos < 0 ? ours : other, along = Math.abs((dx + 0.5) * cos - (dy + 0.5) * sin) / size;
                if (off > -1 && off <= 0.4) dotted(px, py, left * 1.1, along > ends || (off <= -0.2 && hash(Math.floor(along * 24)) > 0.35) ? white : color);
                else if (off > 0.4 && off <= 1.3) dotted(px, py, left * 1.1, color);
                else if (off > 7 && off <= 8) dotted(px, py, left * 0.55, color);
                else dotted(px, py, left * 0.5 * (1 - Math.abs(off) / 7), color);
            }
        }
    }

    // ---------------- The turn ----------------
    // Two worlds around the middle of the line, foot to foot. Halfway, both sides are as real as each other. Only what
    // is in the ring turns, or the corners of the window would race. Around it, everything stays level, and the hour
    // goes around with the line, so that night always borders on night, and morning on morning.
    function turning(stage, t) {
        const {g, fine, front, state, home: {x}, W, H, ease, span} = stage, {R, tall, line, image, pixels, depth, ours, other} = state, F = stage.cell / 2;
        const share = glide(span(t, TURN, TURNED)), angle = share * Math.PI, [cos, sin] = [Math.cos(angle), Math.sin(angle)];
        const [a, b] = [ours.look(ease.inOut(span(share, 0.5, 1))), other.look(1 - ease.inOut(span(share, 0, 0.5)))], width = R * 2;
        const radius = Math.min(ringAt(stage, t), state.glass), edge = 0.75 * sin;  // How wide the dots are between the hours
        for (let y = 0, n = 0; y < H; y += 1) {
            const dy = y - line + 0.5, grid = (y & 3) << 2, half = Math.sqrt(Math.max(0, radius * radius - dy * dy)), [from, to] = [x - half, x + half];
            const flat = dy < 0 ? (tall + Math.floor(dy)) * width + R - x : (tall - 1 - Math.floor(dy)) * width + R - 1 + x, way = dy < 0 ? 1 : -1, around = ((y + 1) & 3) << 2;
            let [u, v] = [(0.5 - x) * cos - dy * sin, (0.5 - x) * sin + dy * cos];
            for (let i = 0; i < W; i += 1, n += 1, u += cos, v += sin) {
                let s, above = v < 0;
                if (i >= from && i < to) s = above ? (tall + Math.floor(v)) * width + R + Math.floor(u) : (tall - 1 - Math.floor(v)) * width + R - 1 - Math.floor(u);
                else {
                    s = flat + way * i;
                    above = v / Math.sqrt(u * u + v * v) < edge * ((GRID[around | ((i + 2) & 3)] + 0.5) / 16 - 0.5);
                }
                const cell = above ? ours.cells[s] : other.cells[s];
                pixels[n] = (above ? a : b)[((cell >> 16) > GRID[grid | (i & 3)] ? (cell >> 8) & 63 : cell & 63) | depth[s]];
            }
        }
        beam(stage, t, angle);
        g.putImageData(image, 0, 0);
        g.translate(x, line);
        g.rotate(-angle);
        g.drawImage(state.floating, state.drift(t) - 8, -2);

        fine.translate(x * F, line * F);
        fine.rotate(-angle);
        stand(stage, body(stage, 0, state.mine, ownPose(stage, t)), {u: 0, v: 0, lift: 0}, 'up');
        stand(stage, body(stage, 1, state.theirs, newPose(stage, t)), {u: 0, v: 0, lift: 0}, 'turned');

        // Sparks of both colors rise from the touch, each on its own side: up here, down there
        for (let i = 0; i < 18; i += 1) {
            const go = ease.out(span(t, TOUCH, TOUCH + 1700 + hash(i) * 700)), side = i % 2 ? 1 : -1, around = (0.08 + 0.84 * hash(i + 3)) * Math.PI, far = state.glass * (0.3 + hash(i + 8) * 0.58) * go;
            const [u, v] = [Math.cos(around) * far, side * (3 + Math.sin(around) * far + Math.sin(t / 500 + i) * 2)];
            const life = 1 - span(t, TURNED - 1300 + hash(i + 40) * 600, TURNED - 500 + hash(i + 40) * 400);
            if (life <= 0) continue;
            const [px, py] = [x + u * cos + v * sin, line - u * sin + v * cos], size = life > 0.5 && i % 3 ? 2 : 1, color = i % 5 ? state.lines[side > 0 ? 1 : 0] : '#ffffff';
            if (life > 0.6 && i % 6 < 2) { stage.dot(px - 1, py, color, 3, 1, front); stage.dot(px, py - 1, color, 1, 3, front); } else stage.dot(px, py, color, size, size, front);
        }
    }

    TradeShow.add('reflection', {
        title: 'The other side of the lake',
        cell: 3,
        rate: 60,
        length: 6500,  // The same as LENGTH

        load(stage) {
            const {W, H, home, light, mine, theirs, state, cell, mix} = stage, F = cell / 2, line = Math.round(H / 2);
            // `glass` is the ring in which the world turns: as large as the window allows, but its edge must not race.
            const R = Math.ceil(Math.hypot(W, H) / 2) + 9, band = Math.max(5, Math.round(H * 0.034)), glass = Math.round(Math.min(430 / cell, Math.min(W, H) * 0.475)), size = {R, tall: R, band, glass};
            const [early, late] = light ? [EARLY, DAY] : [NIGHT, DAWN];
            const [widest, highest] = [Math.max(mine.w, theirs.w), Math.max(mine.h, theirs.h)];
            const actor = (mon, hour, blue) => {
                let {art} = mon;
                if (mon.isBall && blue) {  // Without sprites, the own one is a blue ball, or nobody could tell them apart.
                    const copy = stage.canvas(44, 44), pen = stage.context(copy);
                    pen.drawImage(art, 0, 0);
                    const data = pen.getImageData(0, 0, 44, 44).data, part = (x, y) => data[(y * 4 * 44 + x * 4) * 4];
                    for (let y = 0; y < 5; y += 1) for (let x = 0; x < 11; x += 1) {
                        const mark = Math.abs(x - 5) === 3 && y > 0 && y < 5, red = data[(y * 4 * 44 + x * 4) * 4 + 1] < 170 && part(x, y) > 200;
                        if (red) stage.dot(x * 4, y * 4, mark ? mix(mon.color, '#ffffff', 0.25) : data[(y * 4 * 44 + x * 4) * 4 + 1] > 100 ? '#8fd0ff' : '#2f7fe0', 4, 4, pen);
                    }
                    art = copy;
                }
                // As the water shows it
                const wetArt = stage.canvas(art.width, art.height), pen = stage.context(wetArt);
                pen.drawImage(art, 0, 0);
                pen.globalCompositeOperation = 'multiply';
                pen.fillStyle = mix(hour.wet, '#ffffff', 0.3);
                pen.fillRect(0, 0, art.width, art.height);
                pen.globalCompositeOperation = 'destination-in';
                pen.drawImage(art, 0, 0);
                // In the water both have to fit between the line and the edge, also in a narrow window.
                return {art, wetArt, unit: mon.unit, w: mon.w, h: mon.h, fit: Math.min(1, (Math.min(W, H) / 2 - 7) / mon.h)};
            };
            const leafOf = (color) => [mix(color, '#ffffff', 0.5), mix(color, '#ffffff', 0.08), mix(color, '#120a24', 0.35), mix(color, '#120a24', 0.65)];
            const shades = (colors, hour) => [0, 0.36, 0.62].flatMap((share) => colors.map((color) => mix(color, hour.bark[1], share)));
            const beside = Math.min(W / 2 - 9, widest / 2 + Math.max(8, W * 0.035)), leafColors = [leafOf(theirs.color), leafOf(mine.color)];
            const tip = {u: beside, v: Math.round(H * 0.135 - H / 2)}, room = widest / 2 + 6;
            const slot = () => stage.canvas(Math.ceil(widest * F * 0.65 + highest * F * 0.2 + 24) * 2, highest * F * 1.2 + 4);
            const floating = stage.canvas(16, 8), word = (color) => { const [r, g, b] = stage.rgb(color); return (255 << 24) | (b << 16) | (g << 8) | r; };
            leaf(8, 4, FLYING, false, inColors(stage.context(floating), leafColors[0]));
            const image = stage.g.createImageData(W, H), lines = [mix(mine.color, '#ffffff', 0.62), mix(theirs.color, '#ffffff', 0.62)];
            Object.assign(state, size, {
                early, late, line, beside, widest, leafColors, tip, floating, lines, image, pixels: new Uint32Array(image.data.buffer), depth: depths(stage, size),
                ours: paint(stage, early, size, shades(leafColors[0], early), tip, false), other: paint(stage, late, size, shades(leafColors[1], late), tip, true),
                here: shore(stage, early, mine.color, room, 3), there: shore(stage, late, theirs.color, room, 8),
                mine: actor(mine, early, true), theirs: actor(theirs, late, false), slots: [slot(), slot(), slot()],
                shine: ['#fffdf0', ...lines].map(word), drift: (t) => Math.round(beside + Math.max(0, t - LEAF) * 0.006),
            });
            const v = home.y - line, half = Math.round(v * 0.52), {fit} = state.mine;
            // In the end the own one stands on its side of the lake, next to its moon and not behind the new one.
            const beyond = Math.max(theirs.w / 2 + 2, Math.min(H * 0.2, W * 0.2)), least = Math.min(1, 22 / mine.h);
            const small = mine.isBall ? 0.5 : Math.max(least, Math.min(0.6, (H * 0.155) / mine.h, (W / 2 - theirs.w / 2 - 6) / mine.w)), aside = Math.min(beyond + (mine.w * small) / 2 + W * 0.02, W / 2 - (mine.w * small) / 2 - 3);
            state.there.reeds = state.there.reeds.filter((reed) => reed.x < W / 2 || reed.x - reed.long * 0.04 > home.x + aside + (mine.w * small) / 2);
            state.atHome = {u: 0, v, size: 1};
            state.rests = {u: 0, v, size: theirs.isBall ? 0.5 : 1};  // Without sprites, the engine shows a ball of 44 px at the end.
            state.ownHops = [
                [180, 440, H * 0.07, {u: -Math.round(W * 0.03), v: half, size: (1 + fit) / 2}], [500, 760, H * 0.055, {u: 0, v: 0, size: fit}],
                [1500, 1650, H * 0.03], [1840, TOUCH, H * 0.03],
                // Goodbye, and home along its side of the lake
                [TURNED + 50, TURNED + 220, H * 0.045], [TURNED + 260, TURNED + 430, H * 0.045],
                [TURNED + 470, TURNED + 660, H * 0.05, {u: aside * 0.55, v: 1, size: (fit + small) / 2}], [TURNED + 700, TURNED + 870, H * 0.04, {u: aside, v: 2, size: small}],
            ];
            state.newHops = [[1350, 1500, H * 0.035], [1840, TOUCH, H * 0.03], [TURNED + 50, TURNED + 220, H * 0.045], [TURNED + 260, TURNED + 430, H * 0.045], [HOP, LAND, H * 0.13, state.rests]];
            // The first ring has the color of the one who comes.
            state.first = {flat: 0.5, gap: 13, count: 5, reach: Math.hypot(W / 2 + beside, (H - line) / 0.5) + 8, at: LEAF, time: 900, colors: leafColors[0], u: Math.round(beside), v: 3, life: 900, strong: 5, color: [mix(theirs.color, '#ffffff', 0.7), early.glint]};
            const step = ([, at, , {u, v: row, size: s}], hour, sign) => ({at, u: Math.round(u * sign), v: Math.round(row), flat: 0.26, reach: H * 0.2 * s, life: 900, gap: 7, count: 3, strong: 0, color: [hour.glint, hour.lake[1]]});
            state.steps = [step(state.ownHops[0], early, 1), step(state.ownHops[1], early, 1)];
            state.away = [...state.ownHops.slice(6).map((hop) => step(hop, early, 1)), step([0, HOP, 0, {u: 0, v: 1, size: 1}], early, 1)];
        },

        play(stage, t) {
            const {state, H, span} = stage, {mine, theirs, ours, other, early, late, first, here, there} = state;
            if (t >= TURN && t < TURNED) return void turning(stage, t);
            const [own, guest] = [ownPose(stage, t), newPose(stage, t)];
            if (t < TURN) {
                level(stage, t, {
                    up: ours, down: [ours, 1], inner: [other, -1], opening: t > LEAF ? first : null, rings: [...state.steps, first], hours: [early, late],
                    upper: [mine, own], under: [mine, {...own, wet: 1}, 'mirror'], within: [theirs, guest, 'turned'],
                    leaves: t > LEAF ? [[state.drift(t), 3, state.leafColors[0]]] : [], near: here, out: Math.round((H - here.top) * glide(span(t, 240, 980))),
                });
                for (const {at, u, v} of state.steps) splash(stage, t, at, u, v, early.glint);
                falling(stage, t, first, state.line + state.tip.v + 6, stage.home.x + first.u, state.line + 2);
                return;
            }
            level(stage, t, {
                up: other, down: [ours, -1], rings: state.away, hours: [early], upper: [theirs, guest], under: [mine, {...own, wet: WET * span(t, TURNED, TURNED + 400), calm: 1 - span(t, TURNED + 470, LENGTH - 100)}, 'turned'],
                leaves: [[-state.drift(t), -3, state.leafColors[0]]], near: there, out: Math.round((H - there.top) * (1 - glide(span(t, TURNED + 60, HOP - 20)))),
            });
            splash(stage, t, HOP, 0, 1, early.glint);
            splash(stage, t, LAND, 0, state.rests.v, late.bank[2]);
        },

        still(stage) {
            this.rest(stage, 0);
        },

        // The morning goes on. Now and then a leaf comes down, its rings go through the picture on the water, and the
        // own one over there sees them and hops.
        rest(stage, t) {
            const {state, home, H, W} = stage, now = LENGTH + t, rings = [], lying = [[-state.drift(now), -3, state.leafColors[0]]], own = ownPose(stage, now);
            const since = (t - 4300) % PAUSE, hop = since < 460 ? since / 460 : (since - 520) / 460;
            if (since > 0 && hop > 0 && hop < 1) own.lift = H * 0.03 * 4 * hop * (1 - hop);
            // Only the leaves that still float in the window
            for (let i = Math.max(0, Math.floor(t / PAUSE) - 12); i <= t / PAUSE + 1; i += 1) {
                const at = LENGTH + 3300 + i * PAUSE, u = -Math.round(Math.min(W / 2 - 9, state.beside + 6 + hash(i + 2) * 16)), v = Math.round(H * (0.05 + (i % 3) * 0.035));
                const one = {at, u, v, time: 2700, colors: state.leafColors[1], flat: 0.36, reach: H * 0.6, life: 3400, gap: 11, count: 3, strong: 1.7, color: [state.early.glint, state.early.lake[1]]};
                falling(stage, now, one, state.line + state.tip.v + 6, home.x + u, state.line + v - 1);
                if (now < at) continue;
                rings.push(one);
                lying.push([u - Math.round((now - at) * 0.003), v, one.colors]);
            }
            level(stage, now, {up: state.other, down: [state.ours, -1], rings, hours: [state.early], under: [state.mine, {...own, wet: WET}, 'turned'], leaves: lying, near: state.there, out: 0});
        },
    });
})();
