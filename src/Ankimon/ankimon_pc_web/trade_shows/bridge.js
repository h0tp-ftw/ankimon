// The bridge: islands above a sea of clouds, before dawn. The player's Pokémon steps off its cliff into
// nothing, and a tile of light catches it. From an island far away comes the partner's. Where they meet,
// a light grows between them, flies to the horizon, and the sun rises. The new one comes home, larger with
// every step, while the bridge falls into sparks. The old one waves from the island on the other side.
(() => {
    'use strict';

    // When each part begins, in milliseconds
    const T = {wave: 150, answer: 500, turn: 740, edge: 800, step: 1020, there: 2480, close: 2660, hop: 3300, land: 3640, dawn: 3800, day: 4560, pass: 4680, pan: 4760, over: 5560, home: 6060, still: 6100, end: 6500};
    const TILES = 13, MASKS = 32;

    // Every material has five colors from dark to light, before the sunrise and after it.
    const DARK = [{
        sky: ['#070a22', '#0d1336', '#1a1d50', '#332d6d', '#5b3d80', '#8d4e82', '#cf6f6c'], sun: ['#d9574f', '#ff8d5c', '#ffb070'],
        near: ['#191a42', '#252658', '#383572', '#53488c', '#8b6ea9'], far: ['#4a3b7a', '#5b4585', '#734f8e', '#935e95', '#c67b93'],
        rock: ['#0b0d24', '#15183a', '#222450', '#363467', '#6b5690'], grass: ['#0d1c33', '#12303f', '#1b4750', '#2c6660', '#6b9a86'],
        leaf: ['#0b1a30', '#10293b', '#184048', '#286058', '#6d9a80'], blossom: ['#2f1d4a', '#4d2b63', '#773f80', '#a85d98', '#d99ab8'], wood: ['#0d0c20', '#1f1a35', '#392c4a', '#6c4f66', '#a5788a'],
        stone: ['#1b1b40', '#2f2d5c', '#4c4780', '#736aa4', '#a797c4'], roof: ['#2a1638', '#4b244e', '#743861', '#9c5174', '#c98092'], water: ['#46508f', '#5a6cab', '#7a8dc6', '#a0b4e2', '#d6e3fb'],
        mount: ['#1e1b4a', '#2c2660', '#433673', '#664b89', '#b183a6'], glow: ['#e88a4a', '#ffb457', '#ffcf6e', '#ffe08a', '#fff2bd'],
    }, {
        sky: ['#1a2560', '#323a86', '#69498f', '#b75a87', '#ee7f6d', '#ffb468', '#ffe09a'], sun: ['#ffc65c', '#ffe58c', '#fff8d8'], halo: '#ffdc94',
        near: ['#573c7a', '#83508f', '#c06c8f', '#f6a585', '#ffe6b4'], far: ['#db8283', '#ee9a80', '#f9b387', '#ffcb93', '#ffecc0'],
        rock: ['#1f1738', '#3a2850', '#643f63', '#a5626a', '#f7ae7c'], grass: ['#1c3a44', '#2a5f52', '#4d8a57', '#90b45c', '#f4dc86'],
        leaf: ['#17323f', '#22534c', '#3d7c52', '#85a856', '#f6d97c'], blossom: ['#6b3160', '#a2477a', '#dc6d92', '#f99fae', '#ffe0d0'], wood: ['#23162e', '#4a2c40', '#865050', '#e59a70', '#ffd0a0'],
        stone: ['#4b3350', '#7b5468', '#b0808a', '#e3b39c', '#fff0cc'], roof: ['#5a1f3c', '#8f3345', '#cc5549', '#f0835a', '#ffc98a'], water: ['#a48bc6', '#c9abd2', '#ecc9d6', '#ffe6dc', '#fffaf0'],
        mount: ['#4d3570', '#75477e', '#ad6285', '#ee9c82', '#ffe0ac'], glow: ['#ffb457', '#ffc968', '#ffdc86', '#ffeaa8', '#fff8d8'],
    }];
    const LIGHT = [{
        sky: ['#7f9fd6', '#97b0e0', '#b2c2ea', '#cccdef', '#e2d6ee', '#f3dbe6', '#fbdcd2'], sun: ['#f7a58c', '#ffc09a', '#ffd8b0'],
        near: ['#8794c4', '#9fabd4', '#bac3e3', '#d5d9f0', '#f2e8f3'], far: ['#bcc0e0', '#c9cbe6', '#d8d5ea', '#e9ddea', '#fae8e6'],
        rock: ['#4c5482', '#6a719c', '#8a90b6', '#abaecb', '#dccfdc'], grass: ['#4b7a86', '#5f9793', '#7cb09f', '#9cc6ac', '#d3e4c8'],
        leaf: ['#3f6c7e', '#53898c', '#6fa598', '#92bfa6', '#cfe2c4'], blossom: ['#9a6fa6', '#b985b8', '#d3a0c8', '#e8bed8', '#f8dfe6'], wood: ['#4d4a70', '#6d6488', '#94849e', '#c9b3ba', '#e6d6d6'],
        stone: ['#6a6f9c', '#8a8fb6', '#abaecc', '#cbcbe0', '#ebe4ee'], roof: ['#7d5a86', '#a07096', '#c08aa6', '#d9adbb', '#efd0d2'], water: ['#8fb0e0', '#abc7ec', '#c8dcf5', '#e2eefb', '#ffffff'],
        mount: ['#8492c4', '#9aa7d2', '#b4bde0', '#d0d2ec', '#f6e8ee'], glow: ['#ffc070', '#ffd088', '#ffdf9c', '#ffebb8', '#fff8dc'],
    }, {
        sky: ['#3a97e4', '#5fb1ef', '#8ecbf7', '#bfe4fb', '#e4f4f7', '#fff4d2', '#ffe7a4'], sun: ['#ffd85e', '#fff0a0', '#fffdf0'], halo: '#fff3bd',
        near: ['#93b4de', '#b3d0ee', '#d6e8f8', '#f5fafe', '#ffffff'], far: ['#cfe2f3', '#deecf7', '#edf4f6', '#fbf6e6', '#fffdf0'],
        rock: ['#5d5a7e', '#8a7f98', '#b7a5ac', '#e0cdbd', '#fff3d4'], grass: ['#2f8a5f', '#4faa5f', '#7cc664', '#aedd72', '#f2f6a6'],
        leaf: ['#1f7560', '#36965f', '#62b562', '#9fd36c', '#edf5a0'], blossom: ['#c2608f', '#e383aa', '#f7a9c4', '#ffcbdb', '#fff0f0'], wood: ['#5b3d4c', '#86594f', '#b98363', '#f0c491', '#ffe3b8'],
        stone: ['#7c7a98', '#a8a3b4', '#d3cac8', '#f2e8d8', '#fffdf0'], roof: ['#9c3f4a', '#cc5a50', '#ee7f5e', '#ffa97a', '#ffd9a8'], water: ['#74b6ea', '#9ccff4', '#c6e6fb', '#e8f7fe', '#ffffff'],
        mount: ['#7a9fd0', '#98b8de', '#bcd4ec', '#e2eef8', '#ffffff'], glow: ['#ffc65c', '#ffd878', '#ffe796', '#fff2b8', '#fffbe0'],
    }];
    const KINDS = ['near', 'rock', 'grass', 'leaf', 'blossom', 'wood', 'stone', 'roof', 'water', 'mount', 'glow'];

    const hash = (x, y = 0) => { const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return n - Math.floor(n); };
    const smooth = (x, y = 0) => { const i = Math.floor(x), k = x - i; return hash(i, y) + (hash(i + 1, y) - hash(i, y)) * k * k * (3 - 2 * k); };
    const patches = (x, y) => { const i = Math.floor(y), k = y - i; return smooth(x, i) + (smooth(x, i + 1) - smooth(x, i)) * k * k * (3 - 2 * k); };
    // For the camera: soft at both ends, and never fast in between
    const glide = (k) => (k < 0.3 ? k * k / 0.42 : k > 0.7 ? 1 - (1 - k) ** 2 / 0.42 : (k - 0.15) / 0.7);
    const packed = ([r, g, b]) => ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0;

    // ---------------- Drawing: a sheet has the material of each cell and how much light falls on it, and is painted twice ----------------
    const sheet = (width, height) => {
        const [w, h] = [Math.max(1, Math.ceil(width)), Math.max(1, Math.ceil(height))];
        return {width: w, height: h, light: new Float32Array(w * h).fill(-1), kind: new Uint8Array(w * h)};
    };
    const put = (s, x, y, value, kind = 'near') => {
        const [column, row] = [Math.round(x), Math.round(y)], i = row * s.width + column;
        if (column < 0 || row < 0 || column >= s.width || row >= s.height) return;
        s.light[i] = Math.min(0.99, Math.max(0, value));
        s.kind[i] = KINDS.indexOf(kind);
    };

    function paint(stage, s, colors, soft = 0.7) {
        const target = stage.canvas(s.width, s.height), pen = stage.context(target), image = pen.createImageData(s.width, s.height);
        const out = new Uint32Array(image.data.buffer), shades = [];
        for (let i = 0; i < s.light.length; i += 1) {
            if (s.light[i] < 0) continue;
            const list = shades[s.kind[i]] ??= colors(KINDS[s.kind[i]]).map((color) => packed(stage.rgb(color)));
            const step = Math.floor(s.light[i] * list.length + (stage.dither(i % s.width, Math.floor(i / s.width)) - 0.5) * soft);
            out[i] = list[stage.clamp(step, 0, list.length - 1)];
        }
        pen.putImageData(image, 0, 0);
        return target;
    }

    // Round shapes with light from above, one in front of the other: clouds and leaves
    function puffs(s, list, {wrap = false, ragged = 0, side = 0, kind = 'near'} = {}) {
        for (const {x, y, r, flat = 0.8, dim = 0} of list) {
            for (let row = Math.ceil(y - r * flat); row <= y + r * flat; row += 1) for (let column = Math.ceil(x - r); column <= x + r; column += 1) {
                const [dx, dy] = [(column - x) / r, (row - y) / (r * flat)], far = dx * dx + dy * dy;
                if (far > 1 || (ragged && far > 0.55 && hash(column, row) < ragged)) continue;
                put(s, wrap ? ((column % s.width) + s.width) % s.width : column, row, 0.5 - dy * 0.46 + dx * side * 0.22 - dim + (ragged ? (hash(column * 3, row) - 0.5) * 0.24 : 0), kind);
            }
        }
    }

    // A long bank of clouds without a beginning or an end
    function bank(stage, r, swell, height) {
        const s = sheet(stage.W * 1.3, height), list = [], phase = stage.random() * 9;
        const crest = (x) => { const a = (x / s.width) * Math.PI * 2; return r * 1.4 + swell * (1 + 0.62 * Math.sin(a * 2 + phase) + 0.38 * Math.sin(a * 5 + phase * 3)); };
        for (let x = 0; x < s.width; x += 1) for (let y = Math.floor(crest(x) + r * 0.5); y < s.height; y += 1) put(s, x, y, 0.3 - ((y - crest(x)) / s.height) * 0.4);
        for (let x = 0; x < s.width; x += r * 0.62) for (let deep = 0; deep < 3; deep += 1) {
            const size = r * (0.55 + stage.random() * 0.75) * (1 - deep * 0.08);
            list.push({x: x + stage.random() * r * 0.6, y: crest(x) + deep * r * 0.95 + (stage.random() - 0.4) * r * 0.5, r: size, flat: 0.72, dim: deep * 0.13});
        }
        puffs(s, list.sort((a, b) => a.y - b.y), {wrap: true});
        return s;
    }

    // A cliff on the left, with its edge at the right side of the sheet, `top` cells above the feet. `z` is its size.
    function cliff(width, height, top, salt, z) {
        const s = sheet(width + 4, height), edge = [];
        for (let y = 0; y < s.height; y += 1) {
            const down = (y - top) / z, block = Math.floor((down + smooth(salt + y / z / 9) * 5) / 7);
            edge.push(width - (down < 5 ? 0 : 3 + down * 0.1 + hash(block, salt) * 7 + (hash(y, salt) > 0.7 ? 1 : 0)) * z);
        }
        // Rock: tall blocks with a light upper edge and dark gaps
        const [wide, high] = [11 * z, 17 * z];
        for (let y = top + Math.round(3 * z); y < s.height; y += 1) for (let x = 0; x <= edge[y]; x += 1) {
            let [first, second, mine, ahead] = [9, 9, 0, 0];
            const [cx, cy] = [Math.floor(x / wide), Math.floor(y / high)];
            for (let i = -1; i <= 1; i += 1) for (let j = -1; j <= 1; j += 1) {
                const [px, py] = [(cx + i + hash(cx + i + salt, cy + j)), (cy + j + hash(cy + j, cx + i + salt))];
                const [dx, dy] = [x / wide - px, y / high - py], far = Math.max(Math.abs(dx) + Math.abs(dy) * 0.3, Math.abs(dy) + Math.abs(dx) * 0.35);
                if (far < first) { [second, first] = [first, far]; mine = hash(px * 7, py * 3); ahead = dx * 0.5 - dy; } else second = Math.min(second, far);
            }
            const near = Math.max(0, 1 - (edge[y] - x) / (26 * z));
            put(s, x, y, second - first < 0.09 / z ** 0.5 ? 0.06 + near * 0.2 : 0.2 + mine * 0.2 + ahead * 0.22 + near * near * 0.5 - ((y - top) / s.height) * 0.16 + (edge[y] - x < 1.5 ? 0.25 : 0), 'rock');
        }
        // What grows on it: light at the far edge and on the lip, which hangs over the rock
        for (let x = 0; x < width + 2; x += 1) {
            const left = (width - x) / z, back = top - Math.min(6, Math.max(0, left * 0.7)) * z - Math.round(smooth(x / 7 + salt) * 1.6 * z);
            const front = top + Math.round(3 * z), lip = front + 1 - (left < 2 ? 1 : 0) + Math.round(smooth(x / 2.3 + salt) * 4 * z * smooth(x / 9 + salt));
            const blade = hash(x, salt) > 0.72 ? Math.round(hash(x, salt + 1) * 3 * z) : 0;
            for (let y = Math.round(back) - blade; y <= lip; y += 1) {
                const deep = (y - back) / (lip - back);
                put(s, x, y, y < back + 1 ? 0.9 : y > front ? 0.12 + (y === front + 1 ? 0.3 : 0) : y === front ? 0.75 : 0.62 - deep * 0.28 + (smooth(x / 5 + y * 3.7) - 0.5) * 0.4 + Math.max(0, 1 - left / 30) * 0.15, 'grass');
            }
        }
        return s;
    }

    // A tree that leans to the light on its right. The leaves are apart, so that the wind can move them.
    function tree(stage, size, pads, kind) {
        const s = sheet(size * 1.1, size * 1.1), foot = {x: size * 0.22, y: size * 1.08};
        const bend = (k) => ({x: foot.x + size * (0.42 * k ** 1.9 - 0.1 * Math.sin(k * Math.PI)), y: foot.y - size * 0.8 * k});
        const limb = (from, to, thick, thin) => {
            const steps = Math.ceil(Math.hypot(to.x - from.x, to.y - from.y));
            for (let i = 0; i <= steps; i += 1) {
                const k = i / steps, r = thick + (thin - thick) * k, [x, y] = [from.x + (to.x - from.x) * k, from.y + (to.y - from.y) * k];
                for (let dx = -Math.ceil(r); dx <= r; dx += 1) for (let dy = -1; dy <= 1; dy += 1) if (Math.abs(dx) <= r) put(s, x + dx, y + dy, 0.36 + (dx / (r + 0.5)) * 0.36 + (hash(Math.round(x + dx), Math.floor(y / 3)) - 0.5) * 0.28, 'wood');
            }
        };
        const thick = size * 0.05;
        for (const [x, y] of pads) limb(bend(stage.clamp((1.05 - y) * 0.72, 0.3, 0.85)), {x: x * size, y: (y + 0.03) * size}, thick * 0.45, 0.6);
        for (let i = 0; i < 20; i += 1) limb(bend(i / 20), bend((i + 1) / 20), thick * (1.15 - i / 26) + (i < 2 ? (1.6 - i * 0.8) * size / 94 : 0), thick * (1.15 - (i + 1) / 26));
        const leaves = pads.map(([x, y, w, h]) => {
            const pad = sheet(w * size * 2 + 6, h * size * 2.6 + 6), list = [];
            for (let i = 0; i < 26; i += 1) {
                const angle = stage.random() * Math.PI * 2, out = Math.sqrt(stage.random()) * 0.72;
                list.push({x: pad.width / 2 + Math.cos(angle) * out * w * size, y: pad.height / 2 + Math.sin(angle) * out * h * size, r: h * size * (0.42 + stage.random() * 0.28), flat: 0.8, dim: Math.sin(angle) * out * 0.22});
            }
            puffs(pad, list.sort((a, b) => a.y - b.y), {ragged: 0.45, side: 1, kind});
            return {pad, x: Math.round(x * size - pad.width / 2), y: Math.round(y * size - pad.height / 2)};
        });
        return {wood: s, foot, leaves};
    }

    // ---------------- What stands on the islands. `side` is 1 if the sun is on the right of it, and -1 if it is on the left. ----------------

    // An island that hangs in the air: a round meadow, and rock below that runs out into points. `y` is where one stands.
    function island(s, x, y, w, h, salt, side) {
        for (let dx = -Math.floor(w / 2); dx <= w / 2; dx += 1) {
            const k = (dx * 2) / w, bow = Math.sqrt(Math.max(0, 1 - k * k)), [back, front] = [y - Math.round(2.4 * bow), y + Math.round(1.7 * bow)];
            const lip = front + 1 + Math.round(smooth(dx / 2.1 + salt) * 2.6 * bow), tip = front + 2 + h * (1 - Math.abs(k) ** 1.7) * (0.35 + 0.85 * smooth(dx / (w * 0.1) + salt * 7));
            for (let row = front; row <= tip; row += 1) {
                const column = Math.floor((dx + 40 + Math.floor(row / 6) * 2) / 5), block = hash(column + salt, Math.floor((row + column * 3) / 6)), gap = (dx + 40 + Math.floor(row / 6) * 2) % 5 === 0 || (row + column * 3) % 6 === 0;
                put(s, x + dx, row, gap ? 0.12 + side * k * 0.12 : 0.36 + side * k * 0.36 + (block - 0.5) * 0.3 - ((row - front) / h) * 0.12, 'rock');
            }
            for (let row = back; row <= lip; row += 1) put(s, x + dx, row, row === back ? 0.92 : row <= front ? 0.6 + side * k * 0.16 + (hash(x + dx, row) - 0.5) * 0.16 : row === lip ? 0.08 : 0.32, 'grass');
        }
        for (let i = 0; i < 4; i += 1) {  // Pieces that broke off, and hang there too
            const [px, py] = [x + (hash(i, salt) - 0.5) * w * 0.8, y + h * (0.75 + hash(salt, i) * 0.45)], r = i ? 1 : 2;
            for (let dx = -r; dx <= r; dx += 1) for (let dy = 0; dy <= r - Math.abs(dx); dy += 1) put(s, px + dx, py + dy, dy ? 0.2 : 0.55 + side * dx * 0.12, dy || r === 1 ? 'rock' : 'grass');
        }
    }

    function pine(s, x, y, h, side) {
        put(s, x, y, 0.2, 'wood'); put(s, x, y - 1, 0.3, 'wood');
        for (let row = 0; row < h; row += 1) {
            const wide = row < 2 ? 0 : row < 4 ? 1 : Math.floor((row - 1) / 3) + ((row - 1) % 3 ? 1 : 0);
            for (let dx = -wide; dx <= wide; dx += 1) put(s, x + dx, y - 1 - h + row, 0.42 + side * (dx / (wide + 1)) * 0.36 - (row % 3 === 2 ? 0.12 : 0), 'leaf');
        }
    }

    function bush(s, x, y, h, r, side, kind = 'leaf') {
        for (let up = 0; up <= h; up += 1) put(s, x, y - up, 0.3 + side * 0.1, 'wood');
        puffs(s, [[0, -0.5, 0.75], [-0.75, 0.05, 0.62], [0.75, 0, 0.66], [0, 0.25, 0.7]].map(([dx, dy, k]) => ({x: x + dx * r, y: y - h - r * 0.5 + dy * r, r: r * k, flat: 0.86, dim: dy * 0.1})), {side, kind});
    }

    function house(s, x, y, side) {
        for (let row = 0; row < 6; row += 1) for (let dx = 0; dx < 12; dx += 1) put(s, x + dx, y - row, 0.56 + side * (dx / 11 - 0.5) * 0.4 - (row === 5 ? 0.25 : 0) - (dx % 11 === 0 ? 0.14 : 0), 'stone');
        for (let row = 0; row < 3; row += 1) for (const dx of [8, 9]) put(s, x + dx, y - row, 0.12 + (dx - 8) * 0.15, 'wood');
        for (let up = 0; up < 5; up += 1) for (const dx of [9, 10]) put(s, x + dx, y - 9 - up, up === 4 ? 0.3 : 0.5 + side * (dx - 9.5) * 0.3, 'stone');
        for (let row = 0; row < 5; row += 1) for (let dx = -1 + row; dx <= 12 - row; dx += 1) put(s, x + dx, y - 6 - row, row === 4 ? 0.82 : 0.5 + side * (dx / 12 - 0.5) * 0.34 + ((dx + row * 2) % 4 === 0 ? -0.14 : 0) - (row ? 0 : 0.24), 'roof');
        for (const [dx, row] of [[3, 2], [4, 2], [3, 3], [4, 3]]) put(s, x + dx, y - row, dx === 3 ? 0.9 : 0.7, 'glow');
        put(s, x + 6, y - 8, 0.8, 'glow');
    }

    // Gives back the middle of its sails.
    function mill(s, x, y, side) {
        for (let row = 0; row < 16; row += 1) {
            const half = 4.4 - row * 0.13;
            for (let dx = -Math.floor(half); dx <= half; dx += 1) put(s, x + dx, y - row, 0.54 + side * (dx / half) * 0.36 - (row % 5 === 4 ? 0.12 : 0) - (row > 14 ? 0.2 : 0), 'stone');
        }
        for (let row = 0; row < 5; row += 1) for (let dx = -3 + Math.floor(row * 0.8); dx <= 3 - Math.floor(row * 0.8); dx += 1) put(s, x + dx, y - 16 - row, 0.5 + side * dx * 0.1 - (row ? 0 : 0.2), 'roof');
        for (const [dx, row, light] of [[0, 0, 0.1], [0, 1, 0.1], [0, 2, 0.15], [1, 0, 0.2], [1, 1, 0.2]]) put(s, x + dx, y - row, light, 'wood');
        for (const [dx, row] of [[0, 7], [0, 8]]) put(s, x + dx, y - row, 0.8, 'glow');
        return {x, y: y - 15};
    }

    // The four sails after a part of a quarter turn
    function sails(long, share) {
        const s = sheet(long * 2 + 1, long * 2 + 1), [cos, sin] = [Math.cos(share * Math.PI / 2), Math.sin(share * Math.PI / 2)];
        for (let y = -long; y <= long; y += 1) for (let x = -long; x <= long; x += 1) {
            for (const [ax, ay] of [[cos, sin], [-sin, cos], [-cos, -sin], [sin, -cos]]) {
                const [out, across] = [x * ax + y * ay, y * ax - x * ay];
                if (out > long || out < 0) continue;
                if (Math.abs(across) <= 0.55) put(s, x + long, y + long, 0.25, 'wood');
                else if (out > 3 && across > 0 && across < 3.4) put(s, x + long, y + long, (Math.floor(out) % 3 ? 0.86 : 0.62) - (across > 2.5 ? 0.12 : 0), 'stone');
            }
        }
        put(s, long, long, 0.7, 'wood');
        return s;
    }

    // A row of arches. The last one has fallen in.
    function ruin(s, x, y, count, side) {
        const [step, thick, tall] = [17, 5, 21], all = count * step + thick, fallen = all - step - 1;
        for (let dx = 0; dx < all; dx += 1) {
            const inside = dx % step, whole = dx < fallen, wall = inside < thick;
            const top = whole ? tall - (hash(Math.floor(dx / 4), 3) > 0.72 ? 1 : 0) : wall ? 9 + Math.floor(hash(dx, 7) * 2) : 0;
            for (let row = 0; row < top; row += 1) {
                const off = Math.hypot(inside - thick - 5.5, Math.max(0, row - 8));
                if (!wall && off < 6.4) continue;
                const light = row >= tall - 3 ? (row === tall - 3 ? 0.1 : row === top - 1 ? 0.82 : 0.5) : wall && row < 14 ? 0.36 + side * (inside - 2) * 0.13 - (row % 4 === 3 ? 0.14 : 0) + (row < 2 ? 0.12 : 0) : off < 7.8 ? 0.5 : 0.3 - (hash(dx, row) > 0.8 ? 0.12 : 0);
                put(s, x + dx, y - row, light, 'stone');
            }
        }
        for (let i = 0; i < count - 1; i += 1) for (let dx = 0; dx < 5; dx += 1) for (let row = 0, long = 2 + hash(i, dx) * 8; row < long; row += 1) put(s, x + i * step + dx + (i % 2 ? 7 : -1), y - tall + 1 + row, 0.75 - (row / long) * 0.5, 'leaf');  // Ivy
        for (const [dx, wide, high] of [[all + 2, 5, 3], [all - 11, 3, 2]]) for (let i = 0; i < wide; i += 1) for (let row = 0; row < high; row += 1) put(s, x + dx + i, y - row + 1, row === high - 1 ? 0.8 : 0.32, 'stone');
    }

    // A bridge of planks on two ropes
    function ropes(s, x0, y0, x1, y1, sag) {
        for (let x = x0; x <= x1; x += 1) {
            const k = (x - x0) / (x1 - x0), y = Math.round(y0 + (y1 - y0) * k + sag * 4 * k * (1 - k));
            put(s, x, y, x % 3 ? 0.78 : 0.3, 'wood');
            put(s, x, y + 1, x % 3 ? 0.36 : 0.1, 'wood');
            if (x % 5 === 0 || x === x0 || x === x1) for (let up = 1; up < 5; up += 1) put(s, x, y - up, 0.5, 'wood');
            put(s, x, y - 5 + (x % 5 === 2 || x % 5 === 3 ? 1 : 0), 0.62, 'wood');
        }
    }

    // Falling water. The pictures follow each other without a jump. Further down there is less of it.
    function water(stage, wide, long, share) {
        const s = sheet(wide + 6, long), middle = s.width / 2 - 0.5;
        for (let y = 0; y < long; y += 1) for (let x = 0; x < s.width; x += 1) {
            const deep = y / long, off = Math.abs(x - middle), u = (y / 3.2 - share * 8 + hash(x, 1) * 8 + 64) % 8, i = Math.floor(u);
            if (off > wide / 2 + deep * 2.2) continue;
            const streak = hash(x, i) + (hash(x, (i + 1) % 8) - hash(x, i)) * (u - i);
            if (deep > 0.35 && streak + 0.35 < (deep - 0.35) * 1.5 + stage.dither(x, y) * 0.3) continue;
            put(s, x, y, 0.36 + streak * 0.62 - (off > wide / 2 - 1 ? 0.14 : 0), 'water');
        }
        return s;
    }

    // Mountains that rise out of the clouds. `peaks` are [x, height, how steep].
    function range(width, height, peaks, salt, sunAt) {
        const s = sheet(width, height);
        for (let x = 0; x < s.width; x += 1) {
            const at = (steep) => peaks.map(([px, high, slope]) => high - Math.abs(x - px) * slope * steep), rough = (smooth(x / 4 + salt) - 0.5) * 4 + (smooth(x / 1.7 + salt) - 0.5) * 1.6;
            const tops = at(1), best = tops.indexOf(Math.max(...tops)), [px, high] = peaks[best], crest = tops[best] + rough;
            const side = Math.sign(sunAt - px) || 1;
            for (let up = Math.max(0, Math.floor(crest)); up >= 0; up -= 1) {
                // The ridge winds down from the peak, and smaller ones leave it.
                const ridge = px + (smooth(up / 5 + px) - 0.5) * 9 + (high - up) * 0.16 * -side, lit = (x - ridge) * side > 0;
                const fold = patches((x - ridge) * 0.22 + up * 0.13 * side + salt, up / 9);
                const snow = up > high * 0.62 + (smooth(x / 2.2 + salt * 3) - 0.5) * 7;
                put(s, x, s.height - 1 - up, (lit ? 0.5 : 0.2) + (fold - 0.5) * 0.36 + (snow ? 0.26 : 0) + (up > crest - 1.2 ? 0.24 : 0) + (up / high) * 0.06, 'mount');
            }
        }
        return s;
    }

    // Near the sun and in its rays the sky has the colors from further down, so the light is made of the sky's own dots.
    function heaven(stage, mood, height, middle, r, rays) {
        const target = stage.canvas(stage.W, height), pen = stage.context(target), image = pen.createImageData(target.width, target.height), out = new Uint32Array(image.data.buffer), colors = mood.sky.map((color) => packed(stage.rgb(color)));
        for (let y = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1) {
            const [dx, dy] = [x - middle, y - (height - 8) + (rays ? r * 0.42 : -r * 0.3)], far = Math.hypot(dx, dy) / r, turn = Math.atan2(dy, dx);
            const beam = rays ? stage.clamp((Math.cos(turn * 13 + Math.sin(turn * 3) * 1.6) - 0.1) * 3) * Math.max(0, 0.15 - far * 0.012) : 0;
            const at = Math.min(0.999, y / height + beam + (rays ? 0.75 : 0.5) * Math.max(0, 1 - far / (rays ? 3 : 2.4)) ** 1.7) * (colors.length - 1);
            out[y * target.width + x] = colors[Math.floor(at) + (at % 1 > stage.dither(x, y) ? 1 : 0)];
        }
        pen.putImageData(image, 0, 0);
        return target;
    }

    // The day comes over the world from the sun: along its rays through the sky, and over the clouds towards us.
    // Every mask has the cells where it has arrived by then. All of them are on one canvas, eight in a row, which is quicker to use than many.
    function daybreak(stage, horizon, middle) {
        const {W, H, clamp} = stage, when = new Float32Array(W * H), wide = Math.hypot(Math.max(middle, W - middle), horizon);
        for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) {
            const dx = x - middle, above = horizon - y, turn = Math.atan2(-above, dx);
            const base = above >= 0 ? 0.74 * (Math.hypot(dx, above) / wide) ** 0.8 - clamp((Math.cos(turn * 13 + Math.sin(turn * 3) * 1.6) - 0.1) * 3) * 0.08
                : 0.16 + 0.4 * (-above / (H - horizon)) ** 0.75 + 0.3 * (Math.abs(dx) / wide);
            when[y * W + x] = clamp(0.06 + base + (patches(x / 11, y / (above >= 0 ? 7 : 3.5)) - 0.5) * 0.16 + (stage.dither(x, y) - 0.5) * 0.2, 0.01, 0.99);
        }
        const target = stage.canvas(W * 8, H * Math.ceil(MASKS / 8)), pen = stage.context(target), image = pen.createImageData(target.width, target.height), out = new Uint32Array(image.data.buffer);
        for (let step = 0; step < MASKS; step += 1) for (let y = 0, i = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, i += 1) {
            if (when[i] < (step + 0.5) / MASKS) out[(Math.floor(step / 8) * H + y) * target.width + (step % 8) * W + x] = 0xffffffff;
        }
        pen.putImageData(image, 0, 0);
        return target;
    }

    // A tile of light, a plate of thick glass seen a little from above. It follows the way of the bridge by `slope`.
    // `color` gives the one of a cell, as they mix in the middle.
    function slab(stage, width, z, slope, color, light) {
        const [top, body] = [Math.max(3, Math.round(4.4 * z)), Math.max(2, Math.round(3.6 * z))], lean = (x) => Math.round((width / 2 - x) * slope), most = Math.max(0, lean(0));
        const target = stage.canvas(width, top + body + most * 2 + 1), pen = stage.context(target);
        for (let y = 0; y < top + body; y += 1) {
            const [first, last] = y < top ? [Math.round((top - 1 - y) * 0.5), width] : [y === top + body - 1 ? 2 : 0, width - (y === top + body - 1 ? 2 : 0)];
            for (let x = first; x < last; x += 1) {
                const shine = x - first === Math.round(width * 0.45) - y || x - first === Math.round(width * 0.45) - y + 1;
                const [shade, k] = y === top - 1 ? ['white', 0.95] : y >= top ? ['black', (y === top + body - 1 ? 0.5 : light ? 0.08 : 0.2) + (x > width * 0.62 ? 0.14 : 0)] : ['white', y === 0 ? (light ? 0.5 : 0.62) : shine ? (light ? 0.7 : 0.76) : light ? 0.24 : 0.3];
                pen.fillStyle = stage.mix(color(x, y), shade, k);
                pen.fillRect(x, y + most + lean(x), 1, 1);
            }
        }
        return {image: target, up: top - 1 + most};
    }

    // A Pokémon at another size. Every new pixel is close to the one of the colors below it that is nearest to their average, so it stays a sprite.
    function resized(stage, mon, scale) {
        const {art} = mon, unit = (mon.unit * scale) / 2, [w, h] = [Math.max(1, Math.round(art.width * unit)), Math.max(1, Math.round(art.height * unit))];
        if (w === art.width && h === art.height) return {art, unit: 2};
        const data = stage.pixels(art), target = stage.canvas(w, h), pen = stage.context(target), image = pen.createImageData(w, h), [sx, sy] = [art.width / w, art.height / h];
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const below = [], mean = [0, 0, 0];
            let [solid, all] = [0, 0];
            for (let v = Math.floor(y * sy); v < Math.min(art.height, (y + 1) * sy); v += 1) for (let u = Math.floor(x * sx); u < Math.min(art.width, (x + 1) * sx); u += 1) {
                const share = (Math.min(u + 1, (x + 1) * sx) - Math.max(u, x * sx)) * (Math.min(v + 1, (y + 1) * sy) - Math.max(v, y * sy)), i = (v * art.width + u) * 4;
                all += share;
                if (data[i + 3] <= 100) continue;
                solid += share;
                below.push(i);
                for (let part = 0; part < 3; part += 1) mean[part] += data[i + part] * share;
            }
            if (solid <= all * 0.45) continue;
            const off = (i) => mean.reduce((sum, part, n) => sum + (part / solid - data[i + n]) ** 2, 0), best = below.reduce((one, two) => (off(two) < off(one) ? two : one));
            image.data.set([0, 1, 2].map((part) => (data[best + part] * 2 + mean[part] / solid) / 3).concat(255), (y * w + x) * 4);
        }
        pen.putImageData(image, 0, 0);
        return {art: target, unit: 2};
    }

    // ---------------- The way from one cliff to the other ----------------
    // The bridge leads away from us, from the player's cliff to a smaller, distant one. A place on it is a number of tiles:
    // 0 is the edge of the near cliff, TILES that of the far one. `s` is the size of everything there, and how far it moves with the camera.
    function place({from, reach, far, pitch, horizon, deep}, n, cam) {
        const s = n <= 0 ? 1 : n >= TILES ? far : far ** (n / TILES);
        return {x: from + reach * (1 - s) / (1 - far) + cam * s + (n < 0 ? n * pitch : n > TILES ? (n - TILES) * pitch * far : 0), y: horizon + deep * s, s};
    }

    // Where both cliffs have to be, so that the two fit in the picture where they meet, and in the end the old one is still
    // seen on the far cliff while the new one stands at home. The narrower the window, the further away is the far cliff.
    function plan({W, home, mine, theirs, clamp}) {
        const horizon = Math.round(home.y * 0.6), inland = Math.round(Math.max(theirs.w * 0.4 + 5, W * 0.1)), shore = home.x + inland, gap = clamp(W * 0.05, 8, 16);
        let found = null;
        for (let small = 1; small > 0.5; small -= 0.05) for (let far = W > 400 ? 0.68 : 0.62; far > 0.33; far -= 0.02) for (let from = Math.round(W * 0.33); from > -W * 0.2; from -= 1) {
            const half = (mine.w * small) / 2, stand = Math.min(half, 13) + 4;
            const end = Math.min(W * 0.89, W - 3 - (stand + half) * far), reach = Math.round(end - shore * far - from * (1 - far));
            if (reach < 8) continue;
            let [a, b, lead, tail] = [0.75, 0.75, 0, 0];
            for (let i = 0; i < 5; i += 1) {
                const apart = gap + half * a + (theirs.w * small * b) / 2;
                [lead, tail] = [(reach - apart) * 0.54, (reach - apart) * 0.46];
                [a, b] = [1 - (1 - far) * lead / reach, far + (1 - far) * tail / reach];
            }
            const pitch = reach * Math.log(1 / far) / ((1 - far) * TILES);
            found = {horizon, deep: home.y - horizon, inland, far, small, from, reach, pitch, pan: shore - from, stops: [a, b].map((s) => TILES * Math.log(s) / Math.log(far)), stand: stand / pitch};
            if (lead > pitch * 1.6 && tail > pitch && from + lead - half * a > 1 && from + reach - tail + (theirs.w * small * b) / 2 < W - 1 && end + (stand - half) * far > home.x + theirs.w * 0.44) return found;
        }
        return found;
    }

    TradeShow.add('bridge', {
        title: 'The bridge',
        cell: 4,
        length: 6500,  // T.end
        rate: 60,

        load(stage) {
            const {W, H, home, mine, theirs, clamp, mix, light} = stage;
            const moods = light ? LIGHT : DARK, big = clamp(H / 180, 0.88, 1.4), wide = W >= 150;
            const state = Object.assign(stage.state, plan(stage), {moods});
            const {far, from, reach, pitch, small, inland, horizon, pan, stops} = state;
            // In a narrow window the camera begins a little further left, where the own one stands.
            state.first = Math.max(0, Math.ceil(2 - from + state.stand * pitch + (mine.w * small) / 2));
            state.slide = (p, cam) => Math.round(2 * cam * Math.round(p * pan) / pan);  // In half cells. In the end every layer stands on a whole one.
            state.meet = (place(state, stops[0], 0).x + (mine.w * small * place(state, stops[0], 0).s) / 2 + place(state, stops[1], 0).x - (theirs.w * small * place(state, stops[1], 0).s) / 2) / 2;  // The middle between them, on the screen
            state.middle = clamp(TILES * Math.log(1 - (1 - far) * (state.meet - from) / reach) / Math.log(far), 2, TILES - 2);  // and in tiles

            // ---- The sky and the sun, which are too far away to move, and the masks of the day
            state.sun = Math.round(19 * big);
            state.sky = moods.map((mood, i) => heaven(stage, mood, horizon + 8, state.meet, state.sun, i));
            state.discs = moods.map((mood) => {
                const [r, disc] = [state.sun, sheet(state.sun * 2 + 1, state.sun * 2 + 1)];
                for (let y = 0; y < disc.height; y += 1) for (let x = 0; x < disc.width; x += 1) if (Math.hypot(x - r, y - r) <= r) put(disc, x, y, 1.12 - (Math.hypot(x - r, y - r) / r) ** 2.2 * 0.85);
                return paint(stage, disc, () => mood.sun, 0.8);
            });
            if (!light) for (let i = 0, pen = stage.context(state.sky[0]); i < W * 0.6; i += 1) stage.dot(stage.random() * W, stage.random() ** 1.6 * horizon * 0.8, i % 4 ? '#5a639c' : '#cfd6ff', 1, 1, pen);
            state.masks = daybreak(stage, horizon, state.meet);

            // ---- The world: layers from far to near, each with one thing. `p` is how far one moves with the camera, `haze` how much of its own color it has.
            const colors = (mood, haze, air) => (name) => (name === 'glow' ? mood.glow : mood[name].map((color, i) => mix(air ? mood.sky[i + 1] : mood.far[i], color, haze)));  // In the air it fades into the sky, below into the clouds.
            const twice = (image) => { const copy = stage.canvas(image.width * 2, image.height * 2); stage.context(copy).drawImage(image, 0, 0, copy.width, copy.height); return copy; };
            const both = (s, haze = 1, soft = 0.7, air = false) => moods.map((mood) => twice(paint(stage, s, colors(mood, haze, air), soft)));
            const scene = state.scene = [];
            const add = (p, x, y, images) => scene.push((pen, mood, cam, t) => {  // `images` for both moods, or what gives them for a time
                const image = (images.call ? images(t) : images)[mood], left = Math.round(x) * 2 + state.slide(p, cam);
                if (left < W * 2 && left + image.width > 0) pen.drawImage(image, left, Math.round(y * 2));
            });
            const clouds = (y, r, swell, p, haze, pace) => {
                const images = both(bank(stage, r * big, swell * big, H * 0.45), haze, 0.5), top = (Math.round(home.y * y) - Math.round((r * 1.4 + swell) * big)) * 2, {width} = images[0];
                scene.push((pen, mood, cam, t) => {
                    const left = (((state.slide(p, cam) - Math.round((t / 500) * pace)) % width) + width) % width;
                    if (left < W * 2) pen.drawImage(images[mood], left, top);
                    pen.drawImage(images[mood], left - width, top);
                });
                return Math.round(home.y * y);
            };
            const sunward = (x) => (state.meet > x ? 1 : -1);

            const hills = (list, tall, salt) => range(W * 1.1 + 16, tall * big + 6, list.filter(([x, high, slope]) => Math.abs(x * W - state.meet) > state.sun + (high * big * 0.5) / slope).map(([x, high, slope]) => [x * W + 8, high * big, slope]), salt, state.meet + 8);  // None in front of the sun
            const distant = hills([[-0.02, 27, 0.7], [0.13, 20, 0.62], [0.3, 28, 0.74], [0.42, 13, 0.5], [0.72, 17, 0.55], [0.86, 30, 0.72], [1.02, 22, 0.6]], 32, 4);
            add(0.05, -8 - pan * 0.05, horizon + 5 - distant.height, both(distant, 0.45, 0.5));
            clouds(0.6, 2.2, 0.6, 0.09, 0, 0.5);
            const nearer = hills([[0.05, 21, 0.5], [0.2, 13, 0.42], [0.95, 23, 0.52], [0.79, 11, 0.4]], 26, 11);
            add(0.13, -8 - pan * 0.1, horizon + 13 * big - nearer.height, both(nearer, 0.62, 0.5));
            clouds(0.655, 3.4, 1.4, 0.15, 0.2, 0.8);

            const tall = clamp(H * 0.52, 74, 128), blossom = {inward: (state.stand * pitch + 28) * far + 5, size: tall * far};  // The trees of the two cliffs

            // Small islands far away
            if (wide) for (const [x, y, w, salt, trees] of [[0.07, 0.21, 20, 2, 3], [0.53, 0.09, 13, 5, 2], [0.93, 0.1, 13, 9, 2], [0.21, 0.1, 11, 12, 1]]) {
                const s = sheet(w * big + 8, w * big * 0.8 + 30), [cx, side] = [Math.round(s.width / 2), sunward(x * W)];
                island(s, cx, 18, w * big, w * big * 0.62, salt, side);
                [[-0.22, 11, 0], [0.2, 8, 1], [0, 6, 1]].slice(0, trees).forEach(([dx, high, down]) => pine(s, cx + Math.round(dx * w * big), 17 + down, high, side));
                add(0.2, x * W - cx, y * H - 18, both(s, 0.55, 0.45, true));
            }
            clouds(0.745, 5.5, 3, 0.25, 0.45, 1.2);

            // The windmill
            {
                const [x, y] = wide ? [W * 0.37, H * 0.205] : [W * 0.15, H * 0.18], s = sheet(38 * big + 10, 18 * big + 40), [cx, side] = [Math.round(s.width / 2), sunward(x)];
                island(s, cx, 26, 36 * big, 15 * big, 21, side);
                const hub = mill(s, cx - 2, 26, side), long = 12;
                pine(s, cx + 9, 26, 9, side); pine(s, cx + 13, 27, 6, side); bush(s, cx - 11, 27, 2, 3, side);
                const turning = Array.from({length: 14}, (_, i) => both(sails(long, i / 14), 0.8, 0.35, true));
                add(0.3, x - cx, y - 26, both(s, 0.68, 0.45, true));
                add(0.3, Math.round(x - cx) + hub.x - long, Math.round(y) - 26 + hub.y - long, (t) => turning[Math.floor(t / 170) % 14]);
            }
            const sea = clouds(0.89, 9, 5, 0.42, 0.72, 1.8);

            // The house by the waterfall, and the way over to its wood
            {
                const p = Math.min(0.45, far - 0.02), [w, h] = [Math.round((wide ? 50 : 38) * big), Math.round(17 * big)], side = -1;
                // The water falls just left of the crown of the far tree.
                const x = Math.min(from + reach - 11 * big, from + reach + blossom.inward - blossom.size * 0.68 - 6) + Math.round(w * 0.2), y = H * (wide ? 0.25 : 0.235);
                const s = sheet(w + 54 * big + 8, h * 1.6 + 34), cx = Math.round(w / 2) + 3, foot = 24, other = cx + w / 2 + 15 * big + 14 * big;
                island(s, cx, foot, w, h, 33, side);
                island(s, Math.round(other), foot - 4, 27 * big, 12 * big, 44, side);
                const [one, two] = [cx + Math.floor(w / 2) - 3, Math.round(other - 13.5 * big) + 3];
                bush(s, cx - Math.round(w * 0.4), foot, 5, 4, side); bush(s, cx + Math.round(w * 0.34), foot - 1, 6, 4.4, side, 'blossom');
                house(s, cx - 2, foot - 1, side);
                ropes(s, one, foot - 1, two, foot - 5, 3);
                [[-8, 9], [6, 11], [-1, 13], [10, 7], [3, 7]].forEach(([dx, high], i) => pine(s, Math.round(other + dx * big * 0.9), foot - 4 + (i > 2 ? 1 : 0), high, side));
                const well = cx - Math.round(w * 0.2), long = sea + 6 - Math.round(y) - 2, frames = Array.from({length: 12}, (_, i) => both(water(stage, 5, long, i / 12), 0.85, 0.4));
                for (let dx = -3; dx <= 3; dx += 1) for (let row = -2; row <= 1; row += 1) if (Math.abs(dx) + (row < 0 ? -row : 0) < 5) put(s, well + dx, foot + row, row === -2 ? 0.6 : 0.86 - hash(dx, row) * 0.3, 'water');
                const mist = sheet(34, 16);
                puffs(mist, [[8, 9, 5], [26, 9, 5], [13, 7, 5], [21, 7, 5], [17, 6, 5.5], [10, 12, 6], [24, 12, 6], [17, 11, 7]].map(([mx, my, r]) => ({x: mx, y: my, r, flat: 0.7})));
                const [left, top] = [Math.round(x - cx), Math.round(y - foot)];
                add(p, left, top, both(s, 0.82, 0.4, true));
                add(p, left + well - 5, top + foot + 2, (t) => frames[Math.floor(t / 85) % 12]);
                const foam = both(mist, 0.75, 0.6), puff = [1, 2, 3].map((r) => {
                    const cloud = sheet(r * 2 + 1, r * 2 + 1);
                    puffs(cloud, [{x: r, y: r, r: r + 0.3, flat: 1}]);
                    return moods.map((mood) => paint(stage, cloud, colors(mood, 0.7), 0));  // In half cells, as they are so small
                });
                add(p, left + well - 17, sea - 6, foam);
                scene.push((pen, mood, cam, t) => {  // Smoke from the chimney, on the same wind as the clouds
                    for (let i = 0; i < 4; i += 1) {
                        const life = (t / 6400 + i / 4) % 1, r = life < 0.12 || life > 0.86 ? 1 : life < 0.4 || life > 0.7 ? 2 : 3;
                        const [px, py] = [(left + cx + 8 - life * life * 16 + Math.sin(life * 9) * 0.8) * 2 + state.slide(p, cam), (top + foot - 17 - life * 14) * 2];
                        pen.drawImage(puff[r - 1][mood], Math.round(px) - r, Math.round(py) - r);
                    }
                });
            }

            // ---- The two cliffs, each with a tree
            const shores = (z, x, width, salt, haze, pads, kind, inward, mirror) => {
                const high = Math.ceil((H * 0.42 + 14) * z), top = Math.ceil(14 * z), size = tall * z, plant = tree(stage, size, pads, kind);
                const [ground, wood, leaves] = [both(cliff(width, high, top, salt, z), haze, 0.58), both(plant.wood, haze), plant.leaves.map((leaf) => ({...leaf, images: both(leaf.pad, haze, 0.5)}))];
                const [left, up] = [-Math.round(inward + plant.foot.x), -Math.round(plant.foot.y)], y = Math.round(horizon + state.deep * z);
                const layer = (images, dx, dy, sway) => scene.push((pen, mood, cam, t) => {
                    pen.save();
                    pen.translate(x * 2 + state.slide(z, cam), y * 2);
                    if (mirror) pen.scale(-1, 1);
                    pen.drawImage(images[mood], dx * 2 + (sway === undefined ? 0 : Math.round(Math.sin(t / 950 + sway * 1.3 + (mirror ? 1 : 0)) * 1.8 * z)), dy * 2 + (sway === undefined ? 0 : Math.round(Math.sin(t / 1300 + sway * 2) * 1.2 * z)));
                    pen.restore();
                });
                layer(ground, -width, -top);
                layer(wood, left, up);
                leaves.forEach((leaf, i) => layer(leaf.images, left + leaf.x, up + leaf.y, i));
            };
            shores(far, from + reach, W - from - reach + 12, 41, 0.86, [[0.22, 0.5, 0.17, 0.075], [0.7, 0.42, 0.2, 0.08], [0.36, 0.24, 0.24, 0.1], [0.66, 0.2, 0.22, 0.09]], 'blossom', blossom.inward, true);
            clouds(1.04, 12, 6, 0.62, 0.95, 2.6);
            if (wide) {  // An old gate on an island close to us. It only comes into view on the way home.
                const w = 86, s = sheet(w + 8, 52), [cx, y] = [w / 2 + 4, home.y - 32 * big];
                island(s, cx, 26, w, 18, 57, 1);
                ruin(s, cx - 31, 26, 3, 1);
                bush(s, cx + 36, 26, 3, 3.4, 1); pine(s, cx - 37, 26, 12, 1);
                add(0.75, W * 0.1 - pan * 0.75 - cx, y - 26, both(s, 0.9, 0.42));
            }
            shores(1, from, home.x + inland + 12, 3, 1, [[0.1, 0.47, 0.17, 0.07], [0.5, 0.44, 0.14, 0.055], [0.3, 0.27, 0.27, 0.1], [0.74, 0.17, 0.3, 0.105]], 'leaf', inland + Math.max(theirs.w / 2 + 8, W * 0.17), false);
            clouds(1.24, 16, 7, 1.25, 1, 4.5);

            // ---- The two walks, as hops from one time and place to another
            const weight = (mon) => clamp((mon.w * mon.h) / 1600, 0.5, 1.6);  // Heavy ones hop low, and the tiles feel it.
            const approach = (mon, start, stop, first) => {  // From tile to tile, and the last step to where it stops
                const side = start > stop ? -1 : 1, list = [];
                for (let n = side > 0 ? 0.5 : TILES - 0.5; (stop - n) * side > 0.45; n += side) list.push(n);
                list.push(stop);
                const walk = [{a: first, b: first + 210, n0: start, n1: list[0], h: 3, tile: Math.floor(list[0])}], begin = first + 540, slot = (T.there - begin) / Math.max(1, list.length - 1);
                for (let i = 1; i < list.length; i += 1) walk.push({a: begin + slot * i - Math.min(slot * 0.8, 290), b: begin + slot * i, n0: list[i - 1], n1: list[i], h: 5 / weight(mon) ** 0.5, tile: Math.floor(list[i])});
                walk.push({a: T.hop, b: T.land, n0: stop, n1: stop, h: 10 / weight(mon) ** 0.4, high: true});
                return walk;
            };
            const go = (walk, target, start, end, h, long) => {
                const begin = walk[walk.length - 1].n1, count = Math.max(2, Math.round(Math.abs(target - begin) / long)), pace = [];
                for (let i = 0; i < count; i += 1) pace.push(1 + 0.5 * Math.abs((i + 0.5) / count * 2 - 1) ** 2);  // Slow at first, and slow again before it arrives
                const all = pace.reduce((sum, part) => sum + part, 0);
                let clock = start;
                pace.forEach((part, i) => {
                    const slot = (part / all) * (end - start);
                    walk.push({a: clock + slot * 0.14, b: clock + slot, n0: stage.lerp(begin, target, i / count), n1: stage.lerp(begin, target, (i + 1) / count), h: i === count - 1 ? h * 1.8 : h});
                    clock += slot;
                });
            };
            const [left, right] = [-state.stand, TILES + (Math.min(theirs.w * small * 0.5, 13) + 4) / pitch], hop = (n, a, long, h) => ({a, b: a + long, n0: n, n1: n, h});
            const own = state.own = [hop(left, T.wave, 290, 6), {a: T.edge, b: T.edge + 130, n0: left, n1: -4 / pitch, h: 1.5}, ...approach(mine, -4 / pitch, stops[0], T.step)];
            const other = state.other = [hop(right, T.answer, 290, 6), ...approach(theirs, right, stops[1], T.step + 380)];
            const there = TILES + state.stand;
            go(own, there, T.pass, T.over, 5, 1.7);
            own.push(hop(there, 5920, 230, 8), hop(there, 6190, 230, 8));  // It has turned around, and waves.
            own.push(hop(there, T.end + 4200, 230, 7), hop(there, T.end + 4480, 230, 7));  // and does it again every seven seconds
            go(other, -inland / pitch, T.pass, T.home, 5.5 / weight(theirs) ** 0.4, 1.7);

            // Its sizes on the way
            state.sizes = [mine, theirs].map((mon) => { const known = {}; return (scale) => { const step = Math.max(8, Math.round(scale * 40)); return known[step] ??= resized(stage, mon, step / 40); }; });
            state.sizes.forEach((size) => { for (let s = far * small; s < 1.02; s += 0.025) size(s); });

            // ---- The tiles: when each appears, is stepped on, and falls
            const [one, two] = [mine.color, theirs.color], mid = Math.floor(state.middle);
            state.tiles = Array.from({length: TILES}, (_, i) => {
                const [edge, next, at] = [place(state, i, 0), place(state, i + 1, 0), place(state, i + 0.5, 0)], width = Math.max(4, Math.round(next.x - edge.x) - (W > 200 ? 1 : 0));
                const color = (column, row) => (stage.span(i + column / width, state.middle - 2.2, state.middle + 2.2) > stage.dither(column, row) ? two : one);
                const {image, up} = slab(stage, width, at.s, (edge.y - next.y) / (next.x - edge.x), color, light);
                const lands = [...own.map((step) => ({step, mon: mine})), ...other.map((step) => ({step, mon: theirs}))].filter(({step}) => Math.abs(step.n1 - i - 0.5) < 0.8).map(({step, mon}) => ({t: step.b, dip: step.high ? 3.2 : 1.2 + weight(mon) * 1.3}));
                const born = [...own, ...other].find((step) => step.tile === i)?.b;
                // The clouds below shine in its colors.
                const [rx, ry] = [width * 1.4, 4 + 6 * at.s], glow = [0.4, 0.7, 1].map((k) => {
                    const target = stage.canvas(rx * 2, ry * 2), pen = stage.context(target);
                    for (let y = 0; y < target.height; y += 1) for (let x = 0; x < target.width; x += 1) if (k * 0.56 * (1 - Math.hypot((x - rx) / rx, (y - ry) / ry)) > stage.dither(x, y)) stage.dot(x, y, mix(color((x / target.width) * width, y), 'white', light ? 0.3 : 0.25), 1, 1, pen);
                    return target;
                });
                return {n: i + 0.5, width, image, up, white: stage.tinted(image, '#fffbe6', 0.75), glow, lands, born, sparks: [0.35, 0.5, 0.85].map((k) => mix(i < mid ? one : i > mid ? two : 'white', 'white', k))};
            });
            // What is left between the two lights up by itself, from both sides to the middle.
            const open = state.tiles.filter((tile) => tile.born === undefined), most = Math.max(1, ...open.map((tile) => Math.abs(tile.n - state.middle)));
            for (const tile of open) tile.born = T.close + 60 - (Math.abs(tile.n - state.middle) / most) * (T.close - T.there - 40);
            state.tiles.forEach((tile, i) => {
                if (i === 0 || i === TILES - 1) tile.born += i ? 60 : 110;  // The first one comes a moment late.
                tile.lands.push({t: T.land + 40 + Math.abs(tile.n - state.middle) * 45, dip: 2, wave: true});  // Their landing runs along the whole bridge.
                let last = T.pass;
                for (let t = T.pass; t < T.home + 200; t += 15) for (const [walk, mon] of [[own, mine], [other, theirs]]) if (Math.abs(where(walk, t).n - tile.n) < Math.max(0.9, (mon.w * 0.22) / pitch)) last = t;
                tile.dead = last + 70;
            });
            state.pure = [one, two].map((color) => mix(color, 'white', light ? 0.15 : 0.35));
            state.heart = clamp(Math.min(mine.h, theirs.h) * small * 0.45, 9, 24);  // How high the light stands between them
        },

        play: draw,
        still: (stage) => draw(stage, T.end),
        rest: (stage, t) => draw(stage, T.end + t),
    });

    // Where a Pokémon is on its walk: `up` in the air, and pressed together by `press` when it lands or before it jumps
    function where(walk, t) {
        let [n, press] = [walk[0].n0, 0];
        for (const hop of walk) {
            if (t < hop.a) { press = Math.max(press, hop.a - t < 110 && hop.h > 5.5 ? 1 : 0); break; }
            if (t < hop.b) {
                const k = (t - hop.a) / (hop.b - hop.a);
                return {n: hop.n0 + (hop.n1 - hop.n0) * k, up: hop.h * 4 * k * (1 - k), press: k < 0.35 ? -0.6 : 0};
            }
            n = hop.n1;
            press = Math.max(0, 1 - (t - hop.b) / 130);
        }
        return {n, up: 0, press};
    }

    // How far something is pressed down after it was hit, until it is quiet again
    const spring = (after, size) => (after < 0 || after > 900 ? 0 : size * Math.exp(-after / 170) * Math.sin(after / 75) * 1.5);

    // Everything is a function of the time, so the last picture and what goes on after it fit together.
    function draw(stage, t) {
        const {g, fine, state, W, H, ease, span, lerp, clamp, mine, theirs, light} = stage;
        const {moods, tiles, horizon, small, far} = state;
        const cam = lerp(lerp(state.first, 0, glide(span(t, 1300, T.there))), state.pan, glide(span(t, T.pan, T.still)));
        const at = (n) => place(state, n, cam);
        const cell = (x, y, color, width = 1, height = width) => { fine.fillStyle = color; fine.fillRect(Math.round(x * 2), Math.round(y * 2), width * 2, height * 2); };

        // Night, day, or while the sun rises both: the day where it has arrived, over the night
        const step = Math.floor(span(t, T.dawn, T.day) * MASKS), mood = t < (T.dawn + T.day) / 2 ? 0 : 1;
        const world = (pen, size, layers) => {
            if (step < MASKS) for (const show of layers) show(pen, 0, cam, t);
            if (step < 1) return;
            // Where the day has arrived the night is cut out, and the day is laid behind it, from the nearest layer to the farthest.
            // As both have the same shapes, nothing of it shows anywhere else.
            pen.globalCompositeOperation = 'destination-out';
            if (step < MASKS) pen.drawImage(state.masks, (step % 8) * W, Math.floor(step / 8) * H, W, H, 0, 0, W * size, H * size);
            pen.globalCompositeOperation = 'destination-over';
            for (let i = layers.length - 1; i >= 0; i -= 1) layers[i](pen, 1, cam, t);
            pen.globalCompositeOperation = 'source-over';
        };
        const sunY = horizon + Math.round(state.sun * lerp(1.15, -0.42, ease.inOut(span(t, T.dawn - 160, 5200))));
        world(g, 1, [(pen, day) => pen.drawImage(state.sky[day], 0, 0), (pen, day) => pen.drawImage(state.discs[day], Math.round(state.meet) - state.sun, sunY - state.sun)]);
        world(fine, 2, state.scene);
        birds(stage, fine, t);

        // ---- The bridge. In the camera's last move one looks along it a little more, so its tiles get narrower.
        const narrow = 1 - (cam * (1 - far)) / state.reach, clouds = (s) => horizon + (state.deep + 24) * s;
        const dip = (tile) => tile.lands.reduce((sum, hit) => sum + spring(t - hit.t, hit.dip), 0);
        for (let i = TILES - 1; i >= 0; i -= 1) {
            const tile = tiles[i], [age, gone, spot] = [t - tile.born, t - tile.dead, at(tile.n)];
            if (age < 0 || gone > 300) continue;
            const image = tile.glow[clamp(Math.floor(gone > 0 ? 2 - gone / 100 : age / 110), 0, 2)], width = Math.round(image.width * narrow * 2);
            fine.drawImage(image, Math.round(spot.x * 2 - width / 2), Math.round((clouds(spot.s) - image.height / 2) * 2), width, image.height * 2);
        }
        for (let i = TILES - 1; i >= 0; i -= 1) {
            const tile = tiles[i], [age, gone, {x, y, s}] = [t - tile.born, t - tile.dead, at(tile.n)];
            if (age < 0 || x < -40 || x > W + 40) continue;
            if (gone < 90) {
                const flash = age < 110 || gone > 0 || tile.lands.some((hit) => hit.wave && t >= hit.t && t < hit.t + 90);
                const {image, up} = tile, part = Math.max(1, Math.round(tile.width * ease.out(clamp(age / 170)))), width = Math.max(2, Math.round(part * narrow * 2));  // It grows from its middle.
                fine.drawImage(flash ? tile.white : image, (tile.width - part) >> 1, 0, part, image.height, Math.round(x * 2 - width / 2), Math.round((y - up + dip(tile) * s) * 2) + 4, width, image.height * 2);
                const many = i ? 8 : 15;
                if (age < 380) for (let j = 0; j < many; j += 1) {  // Sparks where it appears
                    const way = (j / (many - 1) - 0.5) * 2, k = age / 1000;
                    cell(x + way * (tile.width * 0.4 + k * 34 * s), y - k * 60 * (1.2 - way * way * 0.6) * s + 130 * k * k * s, age < 200 ? '#ffffff' : tile.sparks[0], age < 240 && j % 2 ? 2 : 1);
                }
            } else if (gone < 800) {
                // It went white and broke, and its pieces fall into the clouds, which glow for a moment.
                const k = (gone - 90) / 1000, ground = clouds(s) + 4 * s;
                for (let j = 0; j < 14; j += 1) {
                    const [a, b] = [hash(j, tile.n), hash(tile.n, j)], down = y + ((j % 3) * 2 + (b * 34 - 26) * k + 150 * k * k) * s;
                    const px = x + ((j + 0.5) / 14 - 0.5) * tile.width * narrow + (a - 0.5) * 46 * k * s;
                    if (down < ground) cell(px, down, tile.sparks[a > 0.6 ? 2 : 0], k < 0.16 ? 3 : k < 0.34 ? 2 : 1);
                    else if (down < ground + 22) cell(px - 1, ground + (j % 3), tile.sparks[1], 3, 1);
                }
            }
        }

        // ---- The light between them. It jumps with them, flies out to the horizon, and there the sun rises.
        const heart = place(state, state.middle, cam).y;
        if (t > T.close && t < T.dawn + 60) {
            const flight = span(t, T.hop + 170, T.dawn), high = heart - state.heart * ease.out(span(t, T.close, T.close + 420));
            const path = (k) => ({x: state.meet, y: lerp(high - Math.sin(Math.min(1, k * 1.6) * Math.PI) * 9, horizon - 1, ease.in(k)) - Math.sin(k * Math.PI) * H * 0.13, r: lerp(2.4 + Math.sin(t / 90) * 0.4, 0.4, k)});
            for (let j = 9; j > 0 && flight > 0; j -= 1) {  // What it leaves behind on its way
                const spot = path(Math.max(0, flight - j * 0.045));
                if (j % 2 || flight < 0.6) cell(spot.x + (hash(j, Math.floor(t / 60)) - 0.5) * 3 * spot.r, spot.y, state.pure[j % 2], 1);
            }
            const {x, y, r} = path(flight), long = Math.round((4 + Math.sin(t / 70) * 1.6) * (1 - flight * 0.6)), wide = 6.4 * (1 - flight * 0.55);
            for (let dy = -6; dy <= 6; dy += 1) for (let dx = -6; dx <= 6; dx += 1) {
                const off = Math.hypot(dx, dy), drift = Math.sin(t / 150) * 0.8 * (1 - flight);
                if (off <= r || ((!dx || !dy) && off <= long)) cell(x + dx, y + dy + drift, off <= r ? '#ffffff' : '#fffbe6');
                else if (off < wide && 1.25 - (off - r) * 0.26 > stage.dither(Math.round(x) + dx, Math.round(y) + dy)) cell(x + dx, y + dy + drift, state.pure[dx < 0 ? 0 : 1]);
            }
        }

        // ---- Petals on the wind, from the tree of the far cliff to the near one
        for (let i = 0; i < 9; i += 1) {
            const p = 0.6 + hash(i, 5) * 0.8, x = (((hash(i) * 900 - (t / 1000) * 13 * p + cam * p) % (W + 16)) + W + 16) % (W + 16) - 8;
            const y = H * (0.2 + hash(i, 2) * 0.6) + Math.sin(t / 700 + i * 2) * 5 + Math.sin(t / 2300 + i) * 8, turn = Math.floor(t / 210 + i) % 3;
            cell(x, y, moods[mood].blossom[3], turn === 2 ? 1 : 2, turn === 1 ? 2 : 1);
        }

        // ---- The two
        const passing = ease.inOut(span(t, T.pass, T.pass + 200)) * (1 - span(t, 5200, 5500));
        const actor = (mon, me, scale, flip, lane, first) => {
            const {x, y, s} = at(me.n), tile = tiles[Math.floor(me.n)];
            const fall = !me.up && tile && t >= tile.born && t < tile.dead ? dip(tile) * s : 0;
            const trust = me.up ? 0 : spring(t - first.b, 5) * s;  // The first step goes through, until the light catches it.
            const feet = y + lane * s + fall + trust, onGrass = me.n < 0 || me.n > TILES;
            if (onGrass) [0.8, 1, 0.72].forEach((share, row) => {  // Its shadow, on the grass only
                const wide = mon.w * scale * (0.36 - Math.min(0.12, me.up * 0.012)) * share, [near, across] = [at(0).x - 1, at(TILES).x + 1];
                const [from, to] = me.n < 0 ? [x - wide, Math.min(x + wide, near)] : [Math.max(x - wide, across), x + wide];
                cell(from, feet + (row - 0.5) * (s < 0.8 ? 0.5 : 1), moods[mood].grass[row === 1 ? 0 : 1], Math.max(0, Math.round(to - from)), s < 0.8 ? 0.5 : 1);
            });
            if (mon === theirs && t >= T.end) return;
            const image = state.sizes[mon === mine ? 0 : 1](scale), how = {flip, wide: 1 + me.press * 0.06, high: 1 - me.press * 0.08}, top = feet - me.up * s;
            const rim = t < T.dawn + 200 ? 0 : 1 - span(t, 5200, 5900);
            if (rim > 0) for (const [dx, dy] of [[0, -0.5], [flip ? 0.5 : -0.5, 0], [flip ? 0.5 : -0.5, -0.5]]) stage.pokemon(image, x + dx, top + dy, {...how, paint: moods[1].halo, alpha: Math.ceil(rim * 4) / 4});
            const dark = Math.round((1 - span(t, T.dawn, T.dawn + 500)) * 3) * 0.05;
            stage.pokemon(image, x, top, dark ? {...how, paint: moods[0].near[1], amount: dark} : how);
        };
        const [own, other] = [where(state.own, t < T.end ? t : T.end + ((t - T.end) % 7000)), where(state.other, t)];
        const turned = t > T.turn && t < T.over + 90, front = mine.w * mine.h < theirs.w * theirs.h ? 1 : -1;  // The smaller one passes in front, so that it is never hidden.
        const both = [
            () => actor(mine, own, at(own.n).s * lerp(small, mine.isBall ? 0.65 : small, span(t, T.pass, T.over)), turned, Math.round(passing * 2) * front, state.own[2]),
            () => actor(theirs, other, at(other.n).s * lerp(small, theirs.isBall ? 0.5 : 1, ease.inOut(span(t, 4900, T.home))), false, -Math.round(passing * 2) * front, state.other[1]),
        ];
        (front > 0 ? both.reverse() : both).forEach((show) => show());

        // Pebbles break off the edge under the first step, so that one sees how deep it is.
        const edge = at(0);
        for (let i = 0; i < 5; i += 1) {
            const s = (t - T.edge - 110 - i * 70) / 1000, y = edge.y + 5 + 150 * s * s;
            if (s > 0 && y < clouds(1)) cell(edge.x + 1 + (hash(i, 8) - 0.6) * 5 + s * 9 * hash(i, 2), y, moods[0].rock[light ? 0 : 4], i % 2 ? 1 : 2);
        }

        // Sparks stay where the bridge was.
        if (t > T.pass) for (let i = 0; i < 16; i += 1) {
            const life = ((t / 1000) * (0.16 + hash(i, 9) * 0.1) + hash(i, 3)) % 1, spot = at(hash(i, 4) * TILES);
            if (t - T.pass > hash(i, 6) * 2200 && life > 0.06 && life < 0.94) cell(spot.x + Math.sin(t / 900 + i) * 3, clouds(spot.s) - life * H * 0.4 * spot.s, stage.mix(i % 2 ? mine.color : theirs.color, 'white', light ? 0.35 : life < 0.2 || life > 0.75 ? 0.25 : 0.75), life > 0.25 && life < 0.7 && (light || i % 3 === 0) ? 2 : 1);
        }
    }

    // Two flocks come with the sun: one from the right, which then circles near it, and a smaller one far away from the left, which crosses the sky.
    function birds(stage, pen, t) {
        const {W, H, state, ease, span} = stage, narrow = W < 150, up = ease.out(span(t, T.dawn + 350, T.dawn + 2500));
        if (up <= 0) return;
        const flock = (x, y, list, small, color) => list.forEach(([dx, dy], i) => {
            const [bx, by, wing] = [Math.round((x + dx) * 2), Math.round((y + dy) * 2), Math.sin(t / 150 + i * 1.7) > -0.1 ? -1 : 1], z = small ? 1 : 2;
            pen.fillStyle = color;
            pen.fillRect(bx, by, z, z);
            for (const [ox, oy, wide] of [[-2, wing < 0 ? -1 : 0, 2], [1, wing < 0 ? -1 : 0, 2], [-3, wing < 0 ? -2 : 1, 1], [3, wing < 0 ? -2 : 1, 1]]) pen.fillRect(bx + ox * z, by + oy * z, wide * z, z);
        });
        const turn = (t - T.dawn) / 5200 + 0.6, dark = state.moods[1].rock;
        flock(W * (0.56 + (1 - up) * 0.58) + Math.cos(turn) * W * 0.12, state.horizon * (narrow ? 0.24 : 0.3) + Math.sin(turn * 2) * state.horizon * 0.07, [[0, 0], [-8, 4], [8, 5], [-15, 8], [16, 10]].slice(0, narrow ? 3 : 5), false, dark[stage.light ? 0 : 1]);
        const across = up * W * 0.28 + ((t - T.dawn) / 1000) * 2.6;
        flock((across % (W + 40)) - 20, H * 0.27, [[0, 0], [5, 2], [4, -3], [10, 4], [9, -4], [14, 0]], true, dark[2]);
    }
})();
