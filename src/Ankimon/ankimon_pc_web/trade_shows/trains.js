// Two trains: in the window of a night train the player's Pokémon says goodbye. A light glides over the
// blind behind it, the blind springs up, and on the other side of the platform a steam train comes in.
// The two look at each other through the glass, until the first train pulls out. The new Pokémon jumps out
// of the other one, and the first train comes around the bend far away, with its Pokémon at the window.
// Dark mode is a moonlit night, light mode the last sun. The camera never moves.
(() => {
    'use strict';

    const NIGHT = {
        sky: ['#060a20', '#0a1232', '#12204e', '#223370', '#46569a'], disc: ['#fbf5d8', '#e2dcb8'], halo: '#7f8fd0', star: ['#7f8fc4', '#eef2ff'],
        cloud: ['#2a3a78', '#1b2a5e'], rock: ['#24305f', '#46588f'], snow: ['#7685bd', '#c3cff0'], hill: ['#14204a', '#2f4180'], wood: '#0e1838', mist: '#2c3f7c', haze: ['#1d2c5e', '#31477f'],
        field: ['#1c3158', '#22405e', '#2a4a68', '#1a2a50', '#111d40'], river: ['#5f7fc2', '#8fb0ea', '#e6efff'],
        wall: ['#4a5283', '#343c69'], tile: ['#5a3a56', '#463050'], stone: ['#7d87b4', '#565f8e', '#3d4570', '#23294d'], track: ['#363e66', '#2a3158', '#8c97c4'],
        floor: ['#66709f', '#515a89', '#3a426d'], ink: '#10142e', roof: ['#93a3dc', '#424c7c', '#2a3159'], cream: ['#d9cfb4', '#a79f97'],
        steam: ['#dfe6fb', '#a5b1dc', '#6b78ad'], leaf: ['#2f5a55', '#1f4148'], lamp: 0.8, off: '#1a2152',
    };
    const EVENING = {
        sky: ['#4b4f97', '#7f5fa2', '#c9708f', '#f49c78', '#ffdc9a'], disc: ['#fffbe2', '#ffe9ae'], halo: '#ffd08a', star: ['#a78fc0', '#ffe9d0'],
        cloud: ['#ffc79a', '#d9818f'], rock: ['#7d5f98', '#d98a90'], snow: ['#b98ab0', '#ffe6c4'], hill: ['#584579', '#d08478'], wood: '#453565', mist: '#e08f8c', haze: ['#96648f', '#dd9a8c'],
        field: ['#b9826f', '#a5835f', '#d8a56c', '#94696e', '#5f4568'], river: ['#f7b583', '#ffd694', '#fff6d6'],
        wall: ['#ffd9b0', '#c48f8e'], tile: ['#a8485a', '#7f3b58'], stone: ['#ffd2a6', '#cf9a88', '#9a7080', '#5a4263'], track: ['#a17a80', '#836478', '#ffe0b4'],
        floor: ['#f2c49c', '#d09c88', '#96707f'], ink: '#3a2347', roof: ['#ffe3b8', '#8b6480', '#5f4567'], cream: ['#fff0d0', '#d9ae96'],
        steam: ['#fff6e4', '#f6cdb0', '#c896a2'], leaf: ['#8a9a55', '#5f7350'], lamp: 0.45, off: '#4a3060',
    };
    // In milliseconds: the blind goes up, the partner's train stands, the two meet, the player's train goes,
    // the door opens, and the new Pokémon jumps out and lands
    const [BLIND, STOP, MEET, GO, OPEN, STEP, LAND] = [1090, 2350, 2420, 3750, 5120, 5430, 6110];
    const [BRAKE, SPEED_UP] = [1450, 800];

    const fill = (pen, color, ...boxes) => {
        pen.fillStyle = color;
        for (const [x, y, w, h] of boxes) pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
    };
    // The rows of a box with stepped corners
    const stepped = (x, y, w, h, cut) => {
        const list = [[x, y + cut, w, h - cut * 2]];
        for (let i = 0; i < cut; i += 1) {
            const inset = Math.round(cut - Math.sqrt(cut * cut - (cut - i - 0.5) ** 2));
            list.push([x + inset, y + i, w - inset * 2, 1], [x + inset, y + h - 1 - i, w - inset * 2, 1]);
        }
        return list;
    };
    const disc = (pen, x, y, r, color) => {
        for (let up = -Math.floor(r); up <= r; up += 1) {
            const half = Math.floor(Math.sqrt(r * r - up * up) + 0.3);
            fill(pen, color, [x - half, y + up, half * 2 + 1, 1]);
        }
    };

    // A soft round light in dots, or a flat one on the ground
    function halo(stage, r, color, strength, flat = 1) {
        const image = stage.canvas(r * 2 + 1, Math.ceil(r * 2 * flat) + 1), pen = stage.context(image);
        for (let y = 0; y < image.height; y += 1) {
            for (let x = 0; x < image.width; x += 1) {
                const near = 1 - Math.hypot(x - r, (y - r * flat) / flat) / r;
                if (near > 0 && near ** 1.6 * strength > stage.dither(x, y)) fill(pen, color, [x, y, 1, 1]);
            }
        }
        return image;
    }

    // A wheel with spokes in six positions, up to the next spoke
    function wheel(stage, r, spokes, [rim, inner, shine]) {
        return [0, 1, 2, 3, 4, 5].map((step) => {
            const image = stage.canvas(r * 2 + 1, r * 2 + 1), pen = stage.context(image);
            disc(pen, r, r, r, rim);
            disc(pen, r, r, r - 2, inner);
            for (let i = 0; i < spokes; i += 1) {
                const angle = ((i + step / 6) / spokes) * Math.PI * 2;
                for (let far = 0; far < r - 1; far += 0.5) fill(pen, rim, [r + Math.cos(angle) * far, r + Math.sin(angle) * far, 1, 1]);
            }
            disc(pen, r, r, Math.max(1, r * 0.25), shine);
            fill(pen, shine, [r - r * 0.4, 0, r * 0.8, 1]);
            return image;
        });
    }

    // Mountains: a side in the shade and one in the light, snow with a torn edge, and mist at the foot
    function mountains(stage, pen, foot, peaks, {rock, snow, mist}, sun) {
        for (const [x, high, wide, far] of peaks) {
            const top = Math.round(high);
            let [left, right, ridge] = [x, x, x];
            const side = x < sun ? 1 : 0, tones = [...rock, ...snow].map((color) => (far ? stage.mix(color, mist, 0.5) : color));
            const kinks = [0, 1, 2].map(() => 0.55 + stage.random() * 0.9);
            for (let y = top; y < foot; y += 1) {
                const deep = y - top, part = deep / (foot - top), kink = kinks[Math.floor(part * 2.99)];
                left -= wide * kink * (0.5 + stage.random()), right += wide * (2 - kink) * (0.5 + stage.random());
                ridge += (stage.random() - (side ? 0.68 : 0.32)) * 2.6;
                for (let at = Math.round(left); at <= right; at += 1) {
                    if (part > 0.45 && (part - 0.45) * 1.7 > stage.dither(at, y)) { fill(pen, mist, [at, y, 1, 1]); continue; }
                    const lit = (at > ridge) === Boolean(side) ? 1 : 0;
                    // Snow reaches down in the gullies, and rock looks out between them.
                    const gully = Math.abs(((at - x) * 0.9 + (lit ? deep : -deep) * 0.5 * (side ? 1 : -1)) % 13 - 6) / 6;
                    const white = part < 0.2 + Math.abs(gully) * 0.5 - (lit ? 0 : 0.08);
                    fill(pen, tones[(white ? 2 : 0) + lit], [at, y, 1, 1]);
                }
            }
        }
    }

    // What lies far below and beyond: hills, the other viaduct, a town and the river
    function paintValley(stage, it) {
        const {W, H, random, clamp, dither} = stage, {C, B, far, k} = it;
        const width = W, shore = it.shore = Math.round(B * 0.63);
        const image = stage.canvas(width, H), pen = stage.context(image);
        const fir = (x, foot, high, tone, edge) => {
            for (let y = 0; y < high; y += 1) fill(pen, tone, [x - (y >> 1), foot - high + y, 1 + (y >> 1) * 2, 1]);
            if (edge) fill(pen, edge, [x + 1, foot - high + 2, 1, 1], [x + 2, foot - high + 4, 1, 1]);
        };
        // A long wooded ridge in the mist, behind the viaduct
        const ridge = (x) => B * (0.415 + 0.03 * Math.sin(x / 41 + 1) + 0.012 * Math.sin(x / 11));
        for (let x = 0; x < width; x += 1) {
            const top = Math.round(ridge(x) + (x % 3) - random() * 2);
            fill(pen, C.haze[0], [x, top, 1, shore - top + 6]);
            for (let y = top; y < shore + 6; y += 1) if (((y - top) / (shore - top)) * 0.85 > dither(x, y)) fill(pen, C.haze[1], [x, y, 1, 1]);
        }
        const hill = (x) => B * (0.62 - 0.4 * clamp(1 - x / (W * 0.34)) ** 0.9 - 0.3 * clamp((x - W * 0.95) / (W * 0.16)) + 0.015 * Math.sin(x / 7));
        // The viaduct on which the line goes on. It comes around in a wide bend from the right, where it is closer
        // to us, so larger and lower, and goes into a tunnel in the hill on the left.
        it.deck = Math.round(B * 0.325);
        it.tunnel = 6;
        while (hill(it.tunnel) < it.deck - 9 * k) it.tunnel += 1;
        const around = (x) => clamp((x - W * 0.6) / (W * 0.4), 0, 1.5), low = shore + 4;
        it.size = (x) => 1 + 0.5 * around(x) ** 1.6;
        it.line = (x) => Math.round(it.deck + Math.min(B * 0.07, W * 0.034) * around(x) ** 2);
        for (let from = it.tunnel, span = 0; from < width; from += span) {
            const size = it.size(from), pier = Math.round(4 * size), half = (Math.round(23 * k * size) - pier) / 2, thick = Math.round(6 * size);
            span = pier + half * 2;
            for (let x = from; x < Math.min(width, from + span); x += 1) {
                const at = x - from, off = Math.abs(at - pier + 0.5 - half), deck = it.line(x);
                const arch = at < pier ? low : deck + thick + Math.round(half - Math.sqrt(Math.max(0, half * half - off * off)));
                fill(pen, C.stone[1], [x, deck, 1, arch - deck]);
                fill(pen, C.stone[0], [x, deck, 1, 1]);
                fill(pen, C.stone[2], [x, deck + thick - 3, 1, 1]);
                if (at < pier / 2) fill(pen, C.stone[2], [x, deck + thick - 1, 1, low - deck]);
                if (at >= pier) fill(pen, C.stone[2], [x, arch - 1, 1, 1]);
                const mist = deck + 22 * k;
                if (at < pier) for (let y = Math.round(mist); y < low; y += 1) if (((y - mist) / (low - deck)) * 1.1 > dither(x, y)) fill(pen, C.haze[1], [x, y, 1, 1]);
            }
        }
        // The train runs behind its low wall.
        const wall = stage.context(it.parapet = stage.canvas(width, Math.round(B * 0.5)));
        for (let x = it.tunnel - 1; x < width; x += 1) fill(wall, C.stone[0], [x, it.line(x), 1, 1]), fill(wall, C.stone[1], [x, it.line(x) + 1, 1, 2]);
        // Fields, one behind the other, down to the foot of our own viaduct
        for (let y = shore - 4; y < H; y += 1) {
            for (let x = 0; x < width; x += 1) {
                const deep = (y - shore - 3 * Math.sin(x / 23 + 2) - 1.5 * Math.sin(x / 9)) / (H - shore);
                if (deep < 0) continue;
                const line = Math.sqrt(deep) * 7.5 + 0.5 * Math.sin(x / 31 + 1), row = Math.floor(line);
                const across = (x - W * 0.8) / (16 + row * 13) + row * 0.43 + deep * 0.9, column = Math.floor(across);
                const kind = Math.abs((row * 7 + column * 5 + row * column * 3) % 4), edge = line - row < 0.1 + 0.05 * row || across - column < 0.035;
                const tone = edge ? C.field[4] : kind === 3 && (x + y) % 3 === 0 ? C.field[2] : C.field[kind];
                fill(pen, deep < 0.3 && 0.8 - deep * 3 > dither(x, y) ? C.haze[1] : tone, [x, y, 1, 1]);
                if (edge && (x * 3 + row) % 5 === 0) fill(pen, C.wood, [x, y - 1 - (row > 2 ? 1 : 0), 1 + (row >> 1), 1 + (row >> 1)]);
            }
        }
        // The river comes from the hills and gets wide, with a bank in the shade
        it.river = (y) => {
            const deep = Math.max(0, (y - shore) / (H - shore));
            return [W * 0.8 + Math.sin(deep * 7.6 - 0.4) * W * 0.09 * (0.3 + deep * 1.2), 2 + deep ** 1.2 * Math.max(30, W * 0.15)];
        };
        for (let y = shore; y < H; y += 1) {
            const [middle, half] = it.river(y);
            fill(pen, C.field[4], [middle - half - 1, y, half * 2 + 3, 1]);
            fill(pen, C.river[0], [middle - half, y, half * 2, 1]);
            for (let x = Math.round(middle - half * 0.5); x < middle + half * 0.6; x += 1) if (dither(x, y) < 0.45) fill(pen, C.river[1], [x, y, 1, 1]);
        }
        // The hills on both sides, with firs from the back to the front
        for (let row = 0; row < 4; row += 1) {
            for (let x = 0; x < width; x += 1) {
                const top = Math.round(hill(x) + row * 9 * k + (row ? Math.sin(x / (9 + row) + row * 2) * 2 : 0));
                if (top < shore + 2) fill(pen, row % 2 ? C.wood : C.hill[0], [x, top, 1, Math.min(shore + 4, top + 10 * k) - top]);
            }
            for (let x = (row * 3) % 5; x < width; x += 3 + Math.floor(random() * 3)) {
                const top = hill(x) + row * 9 * k + 2;
                if (top < shore + 1) fir(x, Math.round(top), 5 + Math.floor(random() * 5 * k), row % 2 ? C.wood : C.hill[0], C.hill[1]);
            }
        }
        // An arch of stone, with the dark behind it. The bottom of it is hidden by the track.
        const portal = (x, r, foot, color) => {
            for (let up = 0; up < r + 4; up += 1) {
                const half = up < 4 ? r : Math.sqrt(Math.max(0, r * r - (up - 3) ** 2));
                fill(pen, color, [x - half, foot - 1 - up, half * 2, 1]);
            }
        };
        const mouth = Math.round(6 * k);
        portal(it.tunnel - mouth + 2, mouth, it.deck + 5, C.stone[2]);
        portal(it.tunnel - mouth + 2, mouth - 1, it.deck + 1, C.stone[1]);
        portal(it.tunnel - mouth + 2, mouth - 2, it.deck, C.ink);
        let clear = it.tunnel;  // The track in front of the trees, as far as the hill is higher
        while (hill(clear) < it.deck + 12 * k) clear += 1;
        const ledge = it.tunnel - mouth * 2 + 2;
        fill(pen, C.stone[0], [ledge, it.deck, clear - ledge, 1]);
        fill(pen, C.stone[1], [ledge, it.deck + 1, clear - ledge, 3]);
        fill(pen, C.stone[2], [ledge, it.deck + 4, clear - ledge, 1]);
        // The town on the bank, with a church
        const house = (x, foot, w, h, lit) => {
            fill(pen, C.wall[0], [x, foot - h, w, h]);
            fill(pen, C.wall[1], [x, foot - h, Math.ceil(w * 0.45), h], [x, foot - 1, w, 1]);
            for (let row = 0; row < 4; row += 1) fill(pen, C.tile[row ? 0 : 1], [x - 1 + row, foot - h - row, w + 2 - row * 2, 1]);
            fill(pen, C.tile[1], [x - 1, foot - h, Math.ceil(w * 0.45) + 1, 1]);
            if (lit) fill(pen, '#ffd98a', [x + w - 3, foot - h + 2, 2, 2], ...(w > 7 ? [[x + 1, foot - h + 2, 1, 2]] : []));
        };
        const size = Math.round(7 * k), town = Math.round(W * 0.905 - size * 4.6), x0 = Math.round(town + size * 4.2), spire = shore + 1;
        fill(pen, C.wall[0], [x0, spire - 20 * k, 6, 20 * k]);
        fill(pen, C.wall[1], [x0, spire - 20 * k, 3, 20 * k]);
        fill(pen, '#ffd98a', [x0 + 3, spire - 16 * k, 1, 3], [x0 + 3, spire - 8 * k, 1, 2]);
        for (let i = 0; i < 11; i += 1) fill(pen, C.tile[i % 4 ? 0 : 1], [x0 + 3 - ((i + 2) >> 2), spire - 20 * k - 11 + i, 1 + ((i + 2) >> 2) * 2, 1]);
        for (let row = 0; row < 3; row += 1) {
            for (let i = 0; i < 7 - row; i += 1) {
                const x = Math.round(town + i * (size + 3) + row * 6 + random() * 3), foot = shore + 3 + row * 7;
                if (row === 0 && Math.abs(x + size / 2 - x0 - 3) < size * 0.8) continue;
                if (random() < 0.5) fir(x - 2, foot, 7, C.wood, '');
                house(x, foot, size + (i % 3 === 1 ? 1 : 0), size - 2 + Math.floor(random() * 3), random() < 0.8);
            }
        }
        // Trees in front, which hide where the river goes under the line
        for (let x = 0; x < width; x += 4) disc(pen, x, far.rail + 9 + Math.sin(x / 9) * 3, 4, C.wood);
        return image;
    }

    // The viaduct under both tracks. It repeats after `it.arch` cells.
    function paintBridge(stage, it) {
        const {H, random} = stage, {C, far, near, arch} = it;
        const top = far.rail - Math.round(9 * it.k), image = stage.canvas(arch, H - top), pen = stage.context(image);
        pen.translate(0, -top);
        const wall = near.rail + 4;
        fill(pen, C.stone[2], [0, top, arch, far.rail - top + 2]);  // The low wall on the other side
        fill(pen, C.stone[1], [0, top, arch, 3]);
        fill(pen, C.stone[0], [0, top, arch, 1]);
        for (let x = 0; x < arch; x += Math.round(arch / 6)) fill(pen, C.stone[3], [x, top + 3, 1, far.rail - top], [x, top + 1, 1, 1]);
        fill(pen, C.track[1], [0, far.rail, arch, wall - far.rail]);
        for (let i = 0; i < arch * 5; i += 1) fill(pen, C.track[i % 3 ? 0 : 1], [random() * arch, far.rail + 2 + random() * (wall - far.rail - 3), 1 + (i % 2), 1]);
        for (const {rail} of [far, near]) {
            for (let x = 0; x < arch; x += arch / Math.round(arch / 8)) fill(pen, C.stone[3], [x, rail + 1, 4, 2]);
            fill(pen, C.stone[3], [0, rail + 1, arch, 1]);
            fill(pen, C.track[2], [0, rail, arch, 1]);
        }
        fill(pen, C.stone[0], [0, wall, arch, 1]);
        fill(pen, C.stone[1], [0, wall + 1, arch, 3]);
        fill(pen, C.stone[3], [0, wall + 4, arch, 1]);
        fill(pen, C.stone[1], [0, wall + 5, arch, H]);
        for (let y = wall + 9, odd = 0; y < H; y += 5, odd += 1) {  // Courses of stone
            for (let x = (odd % 2) * 5; x < arch; x += 10) fill(pen, C.stone[random() < 0.3 ? 0 : 2], [x + 1, y, 5 + random() * 3, 1]);
        }
        for (let x = 2; x < arch; x += arch / Math.round(arch / 9)) fill(pen, C.stone[2], [x, wall + 4, 3, 3]);
        // The arch: a ring of stones, the vault in the shade, and the valley behind
        const pier = Math.round(arch * 0.14), r = (arch - pier) / 2, middle = pier + r, crown = wall + 9;
        for (let y = crown - 3; y < H; y += 1) {
            const half = (radius) => (y >= crown + r ? radius : Math.sqrt(Math.max(0, radius * radius - (crown + r - y) ** 2)));
            const [ring, open] = [half(r + 3), half(r)];
            if (ring) fill(pen, C.stone[0], [middle - ring, y, ring * 2, 1]);
            if (!open) continue;
            fill(pen, C.stone[3], [middle - open, y, open * 2, 1]);
            const inner = y > crown + 3 ? Math.sqrt(Math.max(0, r * r - Math.max(0, crown + 4 + r - y) ** 2)) : 0;
            const [from, to] = [Math.max(middle - open, middle - inner - 7), middle + inner - 7];
            if (inner && to > from) pen.clearRect(Math.round(from), y, Math.round(to - from), 1);
        }
        return {image, top};
    }

    // The platform between the two tracks, with its lamps. It ends where the viaduct begins.
    function paintStation(stage, it) {
        const {W, H, random} = stage, {C, far, near, k} = it;
        const left = Math.round(W / 2), width = left + it.end, top = far.floor + 3;
        const image = stage.canvas(width, H), pen = stage.context(image);
        const face = it.face = near.rail - Math.round(9 * k);
        fill(pen, C.floor[1], [0, top, width, face - top]);
        fill(pen, C.floor[0], [0, top, width, 2], [0, face - 3, width, 3]);
        for (let y = top + 4, row = 0; y < face - 4; y += 4 + row, row += 1) {  // Slabs, larger the closer they are
            fill(pen, C.floor[2], [0, y, width, 1]);
            for (let x = (row % 2) * 7; x < width; x += 14 + row * 2) fill(pen, C.floor[2], [x, y, 1, Math.min(4 + row, face - 3 - y)]);
        }
        fill(pen, C.stone[3], [0, face, width, 1]);
        fill(pen, C.floor[2], [0, face + 1, width, near.rail - face - 2]);
        for (let x = 4; x < width; x += 9) fill(pen, C.stone[3], [x, face + 2, 1, near.rail - face - 4]);
        for (let i = 0; i < 9; i += 1) pen.clearRect(width - 9 + i, top - 1, 1, Math.round(i * 1.4));  // The end slopes down.
        // A bench and a box of flowers
        const ground = top + Math.round(8 * k), [long, up] = [Math.round(20 * k), Math.round(7 * k)];
        if (W > 200) for (const [middle, flower] of [[(it.other.rear + it.lampAt) / 2, false], [-it.lampAt * 0.72, true]]) {
            const x = Math.round(left + middle - long / 2);
            fill(pen, C.stone[3], [x, ground, long, 1]);
            if (flower) {
                fill(pen, '#7a4a3c', [x, ground - up + 1, long, up - 1]);
                fill(pen, '#a86a4c', [x, ground - up + 1, long, 1]);
                for (let i = 0; i < long; i += 2) {
                    disc(pen, x + i, ground - up - 1 - random() * 2, 1, C.leaf[i % 4 ? 0 : 1]);
                    if (i % 4 === 0) fill(pen, i % 8 ? stage.theirs.color : '#ffe9c0', [x + i, ground - up - 3 - random() * 2, 2, 2]);
                }
            } else {
                fill(pen, C.ink, [x + 1, ground - up, 2, up], [x + long - 3, ground - up, 2, up]);
                fill(pen, '#b4714b', [x, ground - up * 2 + 1, long, 2], [x, ground - up * 2 + 4, long, 1], [x - 1, ground - up, long + 2, 2]);
                fill(pen, '#e0a068', [x, ground - up * 2 + 1, long, 1], [x - 1, ground - up, long + 2, 1]);
            }
        }
        it.posts = [];
        for (const side of [-1, 1]) {  // The lamps
            const x = left + side * it.lampAt, foot = top + Math.round(6 * k), high = Math.round(66 * k), head = foot - high;
            pen.drawImage(halo(stage, Math.round(26 * k), '#ffd98a', C.lamp, 0.3), x - Math.round(26 * k), foot - Math.round(5 * k));
            fill(pen, C.ink, [x - 1, head, 3, high], [x - 2, foot - 9, 5, 9], [x - 3, foot - 2, 7, 3], [x - 3, head + 6, 7, 1]);
            fill(pen, C.roof[0], [x + 1, head + 2, 1, high - 11], [x + 2, foot - 9, 1, 7]);
            fill(pen, C.ink, ...stepped(x - 4, head - 11, 9, 12, 2), [x - 5, head - 11, 11, 2], [x - 2, head - 13, 5, 2], [x, head - 15, 1, 2]);
            fill(pen, '#ffc861', [x - 3, head - 9, 7, 9]);
            fill(pen, '#fff6d2', [x - 1, head - 8, 3, 7]);
            fill(pen, C.ink, [x - 3, head - 1, 1, 1], [x + 3, head - 1, 1, 1]);
            it.posts.push({x, head: head - 4});
        }
        return image;
    }

    // A warm room, as a picture
    const room = (stage, w, h) => stage.sky([[0, '#fff3c6'], [0.35, '#ffd88c'], [0.8, '#f3ab62'], [1, '#d98850']], h, w);

    // A type without much color of its own would give a dull train, so it gets some of another one.
    function lively(stage, color, other) {
        const parts = stage.rgb(color), most = Math.max(...parts);
        return most - Math.min(...parts) < most * 0.4 ? stage.mix(color, other, 0.62) : color;
    }

    // The partner's train: a small engine with its water at the sides, and a coach with a window and a
    // door of glass. x = 0 is the middle of the door.
    function paintOther(stage, it) {
        const {mix} = stage, {C, far, k, door} = it, s = (value) => Math.round(value * k);
        const {rail, floor, roof} = far, half = door.w / 2;
        const view = {w: s(40), y: roof + s(20), h: s(34)};
        view.x = -half - s(10) - view.w;
        const rear = half + s(11), coach = view.x - s(8), engine = coach - s(5);
        const left = engine - s(104), top = roof - 4;
        const image = stage.canvas(rear + 10 - left, rail + 1 - top), pen = stage.context(image);
        pen.translate(-left, -top);
        const [coat, light, dark, line] = [[0.42, C.ink], [0.12, '#ffffff'], [0.7, C.ink]].map(([part, other]) => mix(it.paint.theirs, other, part)).concat(C.ink);
        const gold = '#f0c062';
        // The coach
        fill(pen, line, [coach, floor, rear - coach, s(5)], [coach - s(8), floor + 1, s(9), 2], [rear, floor, 6, 3], [rear + 5, floor - 1, 2, 5]);
        fill(pen, C.roof[2], ...stepped(coach - 3, roof, rear - coach + 6, s(13), 4));
        fill(pen, C.roof[1], ...stepped(coach - 2, roof, rear - coach + 4, s(9), 4));
        fill(pen, C.roof[0], [coach + 2, roof, rear - coach - 4, 1]);
        for (let y = 1; y < s(9); y += 1) for (let x = coach; x < rear; x += 1) if (0.6 - y / s(6) > stage.dither(x + 512, y)) fill(pen, C.roof[0], [x, roof + y, 1, 1]);
        for (let x = coach + s(8); x < rear; x += s(17)) fill(pen, C.roof[2], [x, roof + 1, 1, s(9)]);
        for (let x = coach + s(20); x < rear - 8; x += s(34)) fill(pen, C.roof[2], [x, roof - 3, s(8), 3]), fill(pen, C.roof[0], [x, roof - 3, s(8), 1]);
        const body = roof + s(11), belt = view.y + view.h + s(5);
        fill(pen, line, [coach - 1, body, rear - coach + 2, floor - body]);
        fill(pen, C.cream[0], [coach, body, rear - coach, belt - body]);
        fill(pen, C.cream[1], [coach, body, rear - coach, 2], [coach, body, 2, belt - body], [coach, belt - 2, rear - coach, 1]);
        for (let x = coach + s(6); x < rear - 2; x += s(6)) fill(pen, C.cream[1], [x, body + 4, 1, belt - body - 7]);  // Boards
        fill(pen, coat, [coach, belt, rear - coach, floor - belt]);
        fill(pen, light, [coach, belt, rear - coach, 1]);
        fill(pen, gold, [coach, belt + 3, rear - coach, 1]);
        fill(pen, dark, [coach, floor - 4, rear - coach, 4]);
        for (let x = coach + s(9); x < rear; x += s(13)) fill(pen, dark, [x, belt + 5, 1, floor - belt - 9]);
        fill(pen, line, ...stepped(view.x - 3, view.y - 3, view.w + 6, view.h + 6, 5));
        fill(pen, gold, ...stepped(view.x - 2, view.y - 2, view.w + 4, view.h + 4, 4));
        fill(pen, line, ...stepped(view.x - 1, view.y - 1, view.w + 2, view.h + 2, 3));
        const inside = room(stage, view.w, view.h), hole = stage.context(inside);
        // The backs of two seats, and curtains held at the sides
        for (const x of [0.14, 0.54]) {
            fill(hole, dark, ...stepped(view.w * x, view.h * 0.6, view.w * 0.32, view.h, 2));
            fill(hole, coat, ...stepped(view.w * x + 1, view.h * 0.6 + 1, view.w * 0.32 - 2, view.h, 2));
            fill(hole, light, [view.w * x + 2, view.h * 0.6 + 1, view.w * 0.32 - 4, 1]);
        }
        for (let y = 0; y < view.h; y += 1) {
            const wide = Math.round(view.w * 0.15 * (1 - Math.sin((y / view.h) * Math.PI * 0.75) * 0.6));
            for (let x = 0; x < wide; x += 1) fill(hole, x % 3 === 2 ? dark : coat, [x, y, 1, 1], [view.w - 1 - x, y, 1, 1]);
        }
        fill(hole, '#ffffff', [view.w * 0.3, 1, view.w * 0.4, 1]);
        [[0, 0, 2, 1], [0, 1, 1, 1], [view.w - 2, 0, 2, 1], [view.w - 1, 1, 1, 1], [0, view.h - 1, 2, 1], [view.w - 2, view.h - 1, 2, 1]].forEach((box) => hole.clearRect(...box));
        pen.drawImage(inside, view.x, view.y);
        // The doorway, with a step under it
        fill(pen, line, [-half - 2, door.y - 2, door.w + 4, floor - door.y + 2]);
        fill(pen, gold, [-half - 1, door.y - 1, door.w + 2, 1], [-half - 1, door.y - 1, 1, floor - door.y], [half, door.y - 1, 1, floor - door.y]);
        pen.drawImage(room(stage, door.w, floor - door.y), -half, door.y);
        const dado = Math.round(floor - (floor - door.y) * 0.36);
        fill(pen, '#c97a48', [-half, dado, door.w, floor - dado]);
        fill(pen, '#a85f3c', [-half, dado + 2, door.w, 1], [-half, dado + 4, 1, floor - dado]);
        fill(pen, '#ffe0a0', [-half, dado, door.w, 1]);
        for (let x = -half + s(8); x < half; x += s(9)) fill(pen, '#a85f3c', [x, dado + 4, 1, floor - dado]);
        for (const x of [-half + 1, half - 3]) fill(pen, '#a8743a', [x, door.y + s(24), 2, s(30)]), fill(pen, '#fff0b8', [x, door.y + s(24), 1, s(30)]);
        fill(pen, '#b06a40', [-half, floor - 3, door.w, 3]);
        fill(pen, '#f8cf87', [-half, floor - 3, door.w, 1]);
        fill(pen, '#ffffff', [-3, door.y + 1, 6, 2]);
        fill(pen, line, [-half - 2, floor, door.w + 4, 3]);
        fill(pen, C.roof[0], [-half - 1, floor, door.w + 2, 1]);
        fill(pen, line, [rear, belt - 1, 4, 7]);
        fill(pen, '#ff5a4a', [rear + 1, belt, 2, 5]);
        // The engine, from its buffer on the left (0) to the coal behind the cab (104)
        const at = (x) => left + s(x), up = (y) => rail - s(y);
        const part = (color, x, y, w, h) => fill(pen, color, [at(x), up(y + h), s(w), s(h)]);
        const [black, grey, blue] = [C.ink, mix(C.ink, C.roof[1], 0.45), C.roof[1]];
        part(black, 4, 9, 99, 7); part('#b8353a', 0, 9, 5, 8); part('#ff7a6a', 0, 16, 5, 1); part(grey, -2, 11, 3, 4);
        fill(pen, black, ...stepped(at(88), up(46), s(16), s(34), 2));  // The coal
        part(coat, 90, 14, 13, 30); part(light, 90, 43, 13, 1); part(gold, 92, 20, 9, 1); part(gold, 92, 38, 9, 1);
        for (let i = 0; i < 4; i += 1) disc(pen, at(90 + i * 3.6), up(46) - (i % 2), s(3), i % 2 ? '#1c1f33' : '#2b2f49'), fill(pen, C.roof[1], [at(90 + i * 3.6), up(48), 1, 1]);
        part(black, 63, 14, 28, 52); part(coat, 65, 16, 24, 48); part(light, 65, 62, 24, 1); part(dark, 65, 16, 24, 5); part(gold, 65, 34, 24, 1);
        part(black, 69, 39, 16, 18); part('#ff9d45', 70, 40, 14, 16); part('#ffd98a', 71, 46, 12, 9); part(black, 77, 40, 1, 16);
        part(C.roof[2], 59, 65, 36, 4); part(C.roof[1], 61, 68, 32, 3); part(C.roof[0], 63, 71, 28, 1);
        fill(pen, black, ...stepped(at(7), up(51), s(57), s(29), 3));
        part(coat, 22, 24, 42, 25); part(light, 22, 46, 42, 2); part(dark, 22, 24, 42, 7);
        part(grey, 9, 24, 13, 25); part(blue, 9, 45, 13, 2); part(black, 7, 28, 2, 18);
        for (const x of [23, 29]) part(gold, x, 24, 1, 25);
        part(black, 12, 48, 10, 17); part(grey, 15, 49, 3, 15); part(black, 10, 63, 14, 4); part(gold, 11, 66, 12, 1);
        fill(pen, black, ...stepped(at(30), up(59), s(13), s(10), 3)); fill(pen, gold, ...stepped(at(31), up(58), s(11), s(9), 3)); part('#fff0b8', 33, 55, 3, 2);
        part(black, 48, 49, 9, 6); part(grey, 49, 50, 6, 4);
        part(black, 33, 19, 31, 23); part(coat, 34, 20, 29, 21); part(light, 34, 40, 29, 1);  // The water
        part(gold, 36, 23, 25, 1); part(gold, 36, 37, 25, 1); part(gold, 36, 23, 1, 15); part(gold, 60, 23, 1, 15);
        part(black, 3, 45, 6, 9); part('#fff6d2', 2, 46, 4, 7);
        part(grey, 9, 21, 24, 2); part(gold, 9, 23, 24, 1);
        part(black, 10, 6, 20, 13); part(coat, 11, 8, 17, 9); part(light, 11, 16, 17, 1);
        const wheels = [[at(20), 0], ...[42, 62, 82].map((x) => [at(x), 1]), ...[12, 26].map((x) => [coach + s(x), 0]), ...[-20, -6].map((x) => [rear + s(x), 0])];
        return {image, left, rear, top, wheels, gap: engine + s(2.5), chimney: [at(17), up(68)], lamp: [at(3), up(50)], rod: [at(28), at(42), at(82)], piston: [at(20), rail - s(8)]};
    }

    // The door is almost all glass. It slides into the wall on its left.
    function paintDoor(stage, it) {
        const {door, far, C} = it, {mix} = stage, [w, h] = [door.w, far.floor - door.y];
        const image = stage.canvas(w, h), pen = stage.context(image);
        const [x, y, wide, high] = it.glass = [3, 3, w - 6, h - 6];
        fill(pen, C.ink, [0, 0, w, h]);
        fill(pen, mix(it.paint.theirs, C.ink, 0.25), [1, 0, w - 2, h - 1]);
        fill(pen, mix(it.paint.theirs, '#ffffff', 0.25), [1, 0, w - 2, 1], [1, 0, 1, h - 1]);
        fill(pen, C.ink, [x - 1, y - 1, wide + 2, high + 2]);
        pen.clearRect(x, y, wide, high);
        fill(pen, '#f0c062', [w - 3, h * 0.55, 2, 7]);
        return image;
    }

    // The player's train: the last coach, with wide windows and a balcony. Its far wall has windows too,
    // and only through those one sees what is behind it. x = 0 is the middle of the picture.
    function paintOwn(stage, it) {
        const {mix, mine, W} = stage, {C, near, q, pane} = it, s = (value) => Math.round(value * q);
        const {roof, floor, rail} = near;
        const tail = pane.x - s(13), porch = tail - s(24), right = Math.max(Math.ceil(W / 2) + 20, pane.x + pane.w + 20);
        const top = roof - 5, image = stage.canvas(right - porch + 6, rail + 1 - top), pen = stage.context(image);
        pen.translate(6 - porch, -top);
        const [coat, light, dark] = [[0.55, C.ink], [0.2, C.ink], [0.76, C.ink]].map(([part, other]) => mix(it.paint.mine, other, part));
        const gold = '#f3c563', line = C.ink, long = right - tail, cap = s(11);
        // The roof reaches over the balcony.
        for (let y = 0; y < cap; y += 1) {
            const inset = Math.round(cap - 1 - Math.sqrt(Math.max(0, (cap - 1) ** 2 - (cap - 1 - y) ** 2)));
            fill(pen, y < 1 ? C.roof[0] : C.roof[1], [porch - 4 + inset, roof + y, right - porch + 6, 1]);
            // Round: light from above, shade below
            for (let x = porch - 4 + inset; x < right; x += 1) {
                const at = stage.dither(x + 64, y);
                if (y > 0 && 0.75 - y / s(6) > at) fill(pen, C.roof[0], [x, roof + y, 1, 1]);
                else if (y / cap - 0.35 > at * 0.7 || y >= cap - 2) fill(pen, y >= cap - 2 ? C.ink : C.roof[2], [x, roof + y, 1, 1]);
            }
        }
        for (let x = tail + s(4); x < right; x += s(29)) fill(pen, C.roof[2], [x, roof + 1, 1, cap - 2]);
        for (let x = tail + s(18); x < right; x += s(58)) fill(pen, C.roof[2], [x, roof - 4, s(14), 5]), fill(pen, C.roof[0], [x, roof - 4, s(14), 1]);
        const body = roof + cap - 1;
        fill(pen, line, [tail, body, long, floor - body]);
        fill(pen, coat, [tail + 1, body + 1, long, floor - body - 2]);
        const belt = pane.y + pane.h + s(5);
        fill(pen, dark, [tail + 1, belt, long, floor - belt - 1]);
        fill(pen, it.paint.mine, [tail + 1, belt, long, 2]);
        fill(pen, gold, [tail + 1, belt + 3, long, 1], [tail + 1, floor - 4, long, 1]);
        fill(pen, light, [tail + 1, body + 1, 1, floor - body - 2]);

        // A compartment: a wall of wood in the light of a lamp, a window in it, a seat below, a carpet
        const inside = stage.sky([[0, '#e8a866'], [0.5, '#bd7549'], [1, '#8d4c38']], pane.h, pane.w), hole = stage.context(inside);
        const cloth = [mix(mine.color2, '#40203a', 0.35), mix(mine.color2, '#ffffff', 0.25), mix(mine.color2, '#2a1530', 0.62)];
        const [hx, hy, hw, hh] = [it.hole.x - pane.x, it.hole.y - pane.y, it.hole.w, it.hole.h], ground = hy + hh + 3, rest = Math.round(ground * 0.68);
        for (let x = Math.round(hx - s(4)); x > 0; x -= s(19)) {  // Panels
            fill(hole, '#7a4030', [x, 0, 1, ground], [x - s(16), s(9), 1, rest - s(12)], [x - s(16), s(9), s(13), 1], [x - s(16), rest + s(5), 1, ground - rest - s(8)], [x - s(16), rest + s(5), s(13), 1]);
            fill(hole, '#f0b878', [x + 1, 0, 1, ground], [x - s(3), s(9), 1, rest - s(12)], [x - s(16), rest - s(3), s(13) + 1, 1], [x - s(3), rest + s(5), 1, ground - rest - s(8)]);
        }
        fill(hole, '#6b3529', [0, rest, pane.w, s(3)]);
        fill(hole, gold, [0, rest, pane.w, 1]);
        fill(hole, '#ffe9b4', [0, 0, pane.w, s(3)]);
        fill(hole, '#fff9e2', [0, 0, pane.w, 1]);
        fill(hole, '#7a4030', [0, s(3), pane.w, 1]);
        fill(hole, '#4d2723', [0, ground, pane.w, pane.h]);
        fill(hole, '#6b3529', [0, ground, pane.w, 1]);
        fill(hole, cloth[2], [0, ground + 2, pane.w, pane.h]);
        fill(hole, cloth[0], [0, ground + 4, pane.w, pane.h]);
        // A bench along the wall
        const [from, seat, back] = [s(9), hx - s(15), rest - s(4)];
        fill(hole, '#4d2723', ...stepped(from - 1, back - 1, seat + 2, ground - back + 3, 3), [from + 2, ground, 3, 3], [from + seat - 5, ground, 3, 3]);
        fill(hole, cloth[0], ...stepped(from, back, seat, ground - back, 3));
        fill(hole, cloth[1], [from + 3, back, seat - 6, 1]);
        for (let x = from + s(10); x < from + seat - 4; x += s(10)) fill(hole, cloth[2], [x, back + 2, 1, s(11)]), fill(hole, cloth[1], [x, back + s(6), 1, 1]);
        fill(hole, cloth[2], [from, ground - s(8), seat, s(8)]);
        fill(hole, cloth[0], ...stepped(from, ground - s(8), seat, s(5), 1));
        fill(hole, cloth[1], [from + 1, ground - s(8), seat - 2, 1]);
        fill(hole, '#4d2723', ...stepped(hx - 4, hy - 4, hw + 8, hh + 8, 6));  // The frame of the far window
        fill(hole, gold, ...stepped(hx - 3, hy - 3, hw + 6, hh + 6, 5));
        fill(hole, '#a8743a', ...stepped(hx - 2, hy - 2, hw + 4, hh + 4, 4));
        fill(hole, '#4d2723', ...stepped(hx - 1, hy - 1, hw + 2, hh + 2, 3));
        const bulb = hx - s(12);  // A lamp on the wall
        hole.drawImage(halo(stage, s(20), '#ffe6a0', 0.75), bulb - s(20), s(18) - s(20));
        fill(hole, '#4d2723', [bulb - 2, s(22), 5, 5]);
        fill(hole, gold, [bulb - 1, s(22), 3, 4], [bulb - 4, s(22) - 1, 9, 1]);
        for (let y = 0; y < s(9); y += 1) fill(hole, y < 2 ? '#ffe6a0' : '#fff6d2', [bulb - 2 - (y >> 2), s(22) - 1 - s(9) + y, 5 + (y >> 2) * 2, 1]);
        fill(hole, '#ffd98a', [bulb - 2 - (s(9) >> 2), s(22) - 3, 5 + (s(9) >> 2) * 2, 2]);
        const shape = stage.canvas(pane.w, pane.h), solid = stage.context(shape);
        fill(solid, '#000', ...stepped(0, 0, pane.w, pane.h, 3));
        solid.globalCompositeOperation = 'destination-out';
        fill(solid, '#000', ...stepped(hx, hy, hw, hh, 2));
        solid.globalCompositeOperation = 'source-over';
        // The curtains hang at the near window, so the Pokémon is behind them.
        it.curtain = (y) => Math.round(pane.w * 0.05 * (1 + 0.55 * Math.cos((y / pane.h) * Math.PI * 1.5)));
        for (let y = 0; y < pane.h; y += 1) {
            for (let i = 0; i < it.curtain(y); i += 1) fill(hole, i % 4 === 3 ? cloth[2] : i % 4 ? cloth[0] : cloth[1], [i, y, 1, 1], [pane.w - 1 - i, y, 1, 1]);
        }
        fill(hole, gold, [0, pane.h * 0.64, it.curtain(pane.h * 0.64), 2], [pane.w - it.curtain(pane.h * 0.64), pane.h * 0.64, pane.w, 2]);
        hole.globalCompositeOperation = 'destination-in';
        hole.drawImage(shape, 0, 0);
        it.holes = [];
        it.panes = [];
        it.bench = pane.y + ground - s(5);
        for (let {x} = pane; x < right; x += pane.w + s(14)) {
            const wide = [x, pane.y, pane.w, pane.h];
            for (const [out, cut, color] of [[4, 7, line], [3, 6, gold], [2, 5, '#a8743a'], [1, 4, line]]) fill(pen, color, ...stepped(wide[0] - out, wide[1] - out, pane.w + out * 2, pane.h + out * 2, cut));
            pen.globalCompositeOperation = 'destination-out';
            fill(pen, '#000', ...stepped(...wide, 3));
            pen.globalCompositeOperation = 'source-over';
            // In the others the light is off.
            pen.drawImage(x === pane.x ? inside : stage.tinted(inside, C.off, 0.6), x, pane.y);
            it.panes.push(x);
            it.holes.push([x + hx, it.hole.y, hw, hh]);
        }
        // The balcony, with its railing and the red light
        fill(pen, line, [porch, floor - 3, tail - porch, 5], [porch, floor - s(28), 2, s(26)], [porch, floor - s(28), tail - porch, 2], [porch + 1, body, 2, floor - body]);
        fill(pen, C.roof[0], [porch, floor - s(28), tail - porch, 1], [porch, floor - 3, tail - porch, 1]);
        for (let x = porch + 5; x < tail - 1; x += 4) fill(pen, line, [x, floor - s(26), 1, s(24)]);
        fill(pen, line, ...stepped(porch - 4, floor - s(26), 7, s(9), 2));
        fill(pen, '#ff5a4a', [porch - 3, floor - s(25), 5, s(7)]);
        fill(pen, '#ffd0c0', [porch - 2, floor - s(24), 2, 2]);
        fill(pen, line, [tail - 4, floor, long + 4, s(4)], [porch - 6, floor + 1, 8, 3]);
        for (let x = tail + s(70); x < right; x += s(90)) fill(pen, dark, ...stepped(x, floor + 1, s(28), s(8), 2));
        const wheels = [];
        for (let x = tail + s(12); x < right; x += s(214)) {
            wheels.push([x, 2], [x + s(24), 2]);
            fill(pen, line, [x - s(6), rail - s(10), s(36), s(5)]);
        }
        return {image, tail: porch - 6, body: tail, top, wheels, light: [porch - 1, floor - s(21)]};
    }

    // A sprite, very small: every pixel of it is the mean of many
    function shrunk(stage, art, high) {
        const image = stage.canvas(Math.round((art.width * high) / art.height), Math.round(high)), pen = stage.context(image);
        Object.assign(pen, {imageSmoothingEnabled: true, imageSmoothingQuality: 'high'}).drawImage(art, 0, 0, image.width, image.height);
        const dots = pen.getImageData(0, 0, image.width, image.height);
        for (let i = 3; i < dots.data.length; i += 4) dots.data[i] = dots.data[i] > 110 ? 255 : 0;
        pen.putImageData(dots, 0, 0);
        return image;
    }

    // The same train far away on the viaduct, where it runs to the left: its engine, and the coach with the
    // balcony at the end and the player's Pokémon in the last window
    function paintFar(stage, it, size) {
        const {mix, mine} = stage, {C} = it, s = (value) => Math.round(value * size), high = s(26);
        const [coat, light, dark] = [[0.42, C.ink], [0.1, '#ffffff'], [0.7, C.ink]].map(([part, other]) => mix(it.paint.mine, other, part));
        const gold = '#f3c563', cloth = mix(mine.color2, '#40203a', 0.35);
        const start = (wide) => {
            const image = stage.canvas(s(wide), high), pen = stage.context(image);
            const box = (color, x, y, w, h) => fill(pen, color, [s(x), s(y), Math.max(1, s(x + w) - s(x)), Math.max(1, s(y + h) - s(y))]);
            const wheels = (r, ...list) => { for (const x of list) disc(pen, s(x), high - 1 - s(r), s(r), C.ink), disc(pen, s(x), high - 1 - s(r), s(r) - 2, C.roof[0]); };
            return {image, box, wheels, pen};
        };
        const engine = start(38), {box} = engine;
        box(C.ink, 1, 18, 36, 5); box('#d8463f', 0, 18, 2, 3);
        box(C.ink, 3, 9, 18, 10); box(coat, 8, 10, 12, 8); box(light, 8, 10, 12, 1); box(C.roof[2], 4, 10, 3, 8); box(gold, 10, 10, 1, 8); box(gold, 16, 10, 1, 8);
        box(C.ink, 4, 3, 4, 7); box(C.roof[1], 5, 4, 1, 5); box(C.ink, 3, 2, 6, 2); box(gold, 4, 2, 4, 1);
        box(C.ink, 11, 6, 5, 4); box(gold, 12, 7, 3, 2);
        box(C.ink, 18, 3, 11, 17); box(coat, 19, 5, 9, 14); box(light, 19, 12, 9, 1); box('#ffd98a', 21, 6, 5, 5); box('#fff3c6', 21, 6, 5, 1);
        box(C.ink, 16, 2, 15, 2); box(C.roof[1], 17, 1, 13, 1); box(C.roof[0], 18, 1, 10, 1);
        box(C.ink, 30, 9, 8, 11); box('#23263c', 31, 8, 6, 2); box(coat, 31, 11, 6, 8); box(gold, 31, 13, 6, 1); box(gold, 9, 18, 19, 1);
        box('#fff6d2', 1, 10, 2, 3);
        engine.wheels(2, 6, 32, 36); engine.wheels(3, 13, 20, 27);
        const coach = start(78), {pen} = coach, draw = coach.box;
        draw(C.ink, 0, 22, 77, 2); draw(C.ink, 1, 3, 68, 19); draw(coat, 2, 4, 66, 14); draw(dark, 2, 19, 66, 3); draw(it.paint.mine, 2, 18, 66, 1); draw(gold, 2, 20, 66, 1);
        draw(C.ink, 0, 2, 77, 2); draw(C.roof[1], 0, 1, 77, 1); draw(C.roof[0], 2, 0, 73, 1); draw(C.roof[2], 1, 2, 75, 1);
        for (const x of [12, 34, 56]) draw(C.roof[2], x, 0, 5, 1);
        const pane = {x: 39, y: 5, w: 26, h: 12};
        for (const [x, lit] of [[6, false], [pane.x, true]]) {
            draw(gold, x - 1, pane.y - 1, pane.w + 2, pane.h + 2);
            pen.drawImage(stage.sky(lit ? [[0, '#ffe9b0'], [0.3, '#f6bf78'], [1, '#b56a44']] : [[0, C.off], [1, mix(C.off, '#8d4c38', 0.5)]], s(pane.y + pane.h) - s(pane.y), s(x + pane.w) - s(x)), s(x), s(pane.y));
            for (const [at, w] of [[0, 2], [pane.w - 2, 2]]) draw(lit ? cloth : mix(cloth, C.off, 0.6), x + at, pane.y, w, pane.h);
        }
        draw(C.ink, 69, 3, 1, 19); draw(C.ink, 76, 3, 1, 20); draw(C.ink, 69, 14, 8, 1); draw(C.roof[0], 69, 14, 8, 1); for (const x of [71, 73]) draw(C.ink, x, 15, 1, 8);
        draw('#ff5a4a', 75, 16, 3, 3); draw('#ffd0c0', 76, 16, 1, 1);
        coach.wheels(2, 8, 14, 56, 62);
        const room = s(pane.y + pane.h) - s(pane.y), tall = stage.clamp((mine.h * it.ownScale) / it.pane.h, 0.8, 0.96) * room * stage.cell / 2;
        const own = shrunk(stage, mine.art, Math.min(tall, ((pane.w - 5) * size * stage.cell * mine.art.height) / mine.art.width / 2));
        return {engine: engine.image, coach: coach.image, own, high, pane: [s(pane.x), s(pane.y), s(pane.x + pane.w) - s(pane.x), room]};
    }

    // A clump of steam as three pictures: the light on top, the body, and the shaded underside. Its lobes
    // melt into each other, their edge is torn, and with time only shreds of it are left. `gone` goes from 0 to 8.
    function cloud(stage, it, r, gone, kind) {
        const key = (r * 9 + gone) * 6 + kind;
        if (it.clouds.has(key)) return it.clouds.get(key);
        const [wide, high] = [Math.ceil(r * 1.6), Math.ceil(r * 1.25)], old = gone / 8, need = 0.3 + old * 0.75;
        const noise = (x, y) => {  // Soft bumps, from a small field of random numbers
            const [left, top] = [Math.floor(x), Math.floor(y)], at = (a, b) => it.bumps[(((b & 15) * 16 + (a & 15)) + kind * 37) % 256];
            const [a, b] = [x - left, y - top].map((part) => part * part * (3 - 2 * part));
            return stage.lerp(stage.lerp(at(left, top), at(left + 1, top), a), stage.lerp(at(left, top + 1), at(left + 1, top + 1), a), b) - 0.5;
        };
        const thick = Array.from({length: (high * 2 + 1) * (wide * 2 + 1)}, (_, n) => {
            const [x, y] = [(n % (wide * 2 + 1) - wide) / r / 1.15, (Math.floor(n / (wide * 2 + 1)) - high) / r];
            let sum = 0;
            for (const [lx, ly, size] of it.lobes[kind]) sum += Math.max(0, 1 - ((x - lx) ** 2 + (y - ly) ** 2) / (size * size)) ** 2;
            if (sum < 0.12) return false;
            sum += noise(x * 3 + 20, y * 3.6 + 20) * 0.85 * (1 - old) + noise(x * 1.7 + 50, y * 6 + 40) * 1.7 * old - Math.hypot(x, y) * 0.3 * old;
            return sum > need;
        });
        const tones = [0, 1, 2].map(() => stage.context(stage.canvas(wide * 2 + 1, high * 2 + 1)));
        const full = (x, y) => Math.abs(x) <= wide && Math.abs(y) <= high && thick[(y + high) * (wide * 2 + 1) + x + wide];
        const [rim, side] = [Math.max(1, Math.round(r * 0.34)), Math.round(r * 0.16)];
        for (let y = -high; y <= high; y += 1) for (let x = -wide; x <= wide; x += 1) {
            if (!full(x, y)) continue;
            const tone = !full(x + side, y - rim) ? 0 : full(x - side, y + rim) ? 1 : 2;
            fill(tones[tone], it.steam[Math.min(3, tone + (gone > 2 ? 1 : 0) + (gone > 5 ? 1 : 0))], [x + wide, y + high, 1, 1]);
        }
        it.clouds.set(key, tones.map((pen) => pen.canvas));
        return it.clouds.get(key);
    }

    // How a Pokémon that hops looks at a time: down, up, and soft again when it lands. It turns around at
    // the top of a hop. `go` is how far one takes it.
    function pose(t, hops) {
        const it = {up: 0, wide: 1, high: 1, go: 0, flip: false};
        for (const {at, long = 240, up, turn, go = 0} of hops) {
            const part = (t - at) / long, squash = part < 0 ? 1 + (t - at) / 90 : 1 - (t - at - long) / 150;
            it.go += go * Math.min(1, Math.max(0, part));
            if (turn && part >= 0.5) it.flip = !it.flip;
            if (part >= 0 && part <= 1) Object.assign(it, {up: 4 * part * (1 - part) * up, wide: 0.97, high: 1.03});
            else if (squash > 0) Object.assign(it, {wide: 1 + 0.08 * squash, high: 1 - 0.08 * squash});
        }
        return it;
    }

    // Where the two trains are, in cells from their place in the station. All of it hangs on t alone.
    const comes = (it, t) => {  // At full speed, and then the brakes
        const left = Math.max(0, STOP - t);
        return left > BRAKE ? it.fast * (left - BRAKE / 2) : (it.fast * left * left) / (2 * BRAKE);
    };
    const leaves = (it, t) => {
        const gone = Math.max(0, t - GO);
        return gone < SPEED_UP ? (it.away * gone * gone) / (2 * SPEED_UP) : it.away * (gone - SPEED_UP / 2);
    };

    function draw(stage, t, shown) {
        const {W, H, g, front, fine, ease, span, lerp, clamp, mine, theirs, home, dot, state: it} = stage;
        const {C, far, near, pane, door, k, q} = it, middle = Math.round(W / 2), half = door.w / 2;
        const other = middle + Math.round(comes(it, t)) + (t > STOP && t < STOP + 90 ? 1 : 0), own = middle + Math.round(leaves(it, t));
        const unit = stage.cell / 2;  // Pixels of the layer of the Pokémon in a cell
        // Puffs of steam: [x, y, radius, how far it is gone, number]. All shades first and all lights last,
        // so that many of them become one cloud.
        const steam = (list) => {
            for (let tone = 2; tone >= 0; tone -= 1) for (const [x, y, r, gone, n] of list) {
                if (gone >= 1 || x < -40 || x > W + 40) continue;
                const image = cloud(stage, it, Math.max(2, Math.round(r)), Math.floor(clamp(gone) * 8.99), ((n % 6) + 6) % 6)[tone];
                g.drawImage(image, Math.round(x) - (image.width >> 1), Math.round(y) - (image.height >> 1));
            }
        };

        // The sky and the valley, with the light on the water
        g.drawImage(it.world, 0, 0);
        for (const [x, y, beat] of it.stars) if (Math.sin(t / 700 + beat) > 0.55) dot(x - 1, y, C.star[1], 3, 1), dot(x, y - 1, C.star[1], 1, 3);
        for (let i = 0; i < 26; i += 1) {
            const y = it.shore + 2 + Math.round((i / 26) ** 1.2 * (H - it.shore)), [at, wide] = it.river(y), beat = Math.sin(t / 620 + i * 2.4);
            if (beat > -0.3) dot(at + Math.sin(i * 5.1) * wide * 0.55 - wide * 0.2, y, C.river[2], Math.round(2 + wide * 0.25 * (beat + 0.4)), 1);
        }
        // Far away, the player's train comes around the bend. It gets slower, and in the end goes into the tunnel.
        const tour = t - it.tour, run = (at) => {
            const part = clamp(at, 0, 1000);
            return W + 3 - part * (0.048 - (0.012 * part) / 1000) - clamp(at - 1000, 0, 3000) * 0.024 - Math.max(0, at - 4000) * 0.012;
        };
        if (tour > 0) {
            const smoke = [];
            for (let born = Math.floor(tour / 260) * 260; born > tour - 2800 && born > 0; born -= 260) {
                const age = (tour - born) / 2800, x = run(born) + 6;
                if (x > it.tunnel + 2) smoke.push([x + age * 6, it.line(x) - 27 * it.size(x) - ease.out(age) * 10, 2 + age * 5, age, born / 260]);
            }
            steam(smoke);
            const front = run(tour), at = (x) => it.trains[clamp(Math.round((it.size(x) - 1) * 20), 0, it.trains.length - 1)];
            // Each car leans with the line, in steps. On a small slope it stays level, with its wheels behind the parapet.
            const lean = (left, wide) => {
                const foot = it.line(left + wide) + 1, steps = Math.max(0, foot - 3 - it.line(left));
                return (column) => foot - steps + Math.floor((column * (steps + 1)) / (wide + 1));
            };
            const ride = (image, left) => {
                const line = lean(left, image.width);
                for (let from = Math.max(0, it.tunnel - 2 - left), to = from; from < image.width && left + from < W; from = to) {
                    const y = line(from);
                    while (to < image.width && line(to) === y) to += 1;
                    g.drawImage(image, from, 0, to - from, image.height, left + from, y - image.height, to - from, image.height);
                }
            };
            const first = at(front + 18), left = Math.round(front), second = left + first.engine.width, last = at(second + 39);
            ride(first.engine, left);
            ride(last.coach, second);
            const [px, py, pw, ph] = last.pane, x = second + px + (pw >> 1), y = lean(second, last.coach.width)(x - second) - last.high + py;
            const from = Math.max(second + px + 2, it.tunnel - 2), to = Math.min(W, second + px + pw - 2);
            if (to > from) {  // It still hops now and then.
                const hop = Math.max(0, Math.sin((tour % 3000) / 90)) * (tour % 3000 < 560 ? 1 : 0);
                fine.save();
                fine.beginPath();
                fine.rect(Math.round(from * unit), Math.round(y * unit), Math.round((to - from) * unit), Math.round(ph * unit));
                fine.clip();
                stage.pokemon(last.own, x, y + ph - hop * 1.4);
                fine.restore();
            }
        }
        g.drawImage(it.parapet, 0, 0);
        g.drawImage(it.viaduct, 0, it.bridge.top);

        // The partner's train. Its steam stays where the engine let it off, one puff for each turn of the wheels.
        const train = it.other, chimney = (x) => x + train.chimney[0];
        const plume = [];
        for (const [n, puff] of it.puffs.entries()) {
            const age = (t - puff.at) / 2600;
            if (age > 0 && age < 1) plume.push([chimney(middle + puff.x) + age * 14 * k, train.chimney[1] - 4 - (1 - (1 - age) ** 2.4) * (52 + (n % 3) * 5) * k, (5 + ease.out(age) * 14) * k, (age - 0.2) / 0.8, n]);
        }
        for (let n = Math.ceil((t - 3600) / 800); n * 800 < t; n += 1) {  // Later it only breathes.
            const age = (t - n * 800) / 3600;
            if (n * 800 > STOP + 600) plume.push([chimney(middle) + age * 16 * k, train.chimney[1] - 3 - ease.out(age) * 34 * k, (3 + age * 7) * k, age, n]);
        }
        steam(plume);
        const wheels = (list, x, rail, turn) => {
            const step = ((Math.floor(turn) % 6) + 6) % 6;
            for (const [at, kind] of list) if (x + at > -30 && x + at < W + 30) g.drawImage(it.wheels[kind][step], x + at - (it.wheels[kind][step].width >> 1), rail - it.wheels[kind][step].height + 1);
        };
        const lamp = other + train.lamp[0];
        g.globalAlpha = 1 - span(t, STOP, STOP + 500);
        g.drawImage(it.beam, lamp - it.beam.width, train.lamp[1] - (it.beam.height >> 1));
        g.globalAlpha = 1;
        g.drawImage(train.image, other + train.left, train.top);
        wheels(train.wheels, other, far.rail, other / 3);
        const swing = other / (11 * k), [push, first, last] = train.rod;  // The rod that turns the wheels
        const [rx, ry] = [Math.cos(swing) * 5 * k, Math.sin(swing) * 5 * k];
        fill(g, C.roof[0], [other + first + rx, far.rail - 11 * k + ry, last - first, 2]);
        fill(g, C.stone[1], [other + push, far.rail - 12 * k + ry * 0.4, first - push + rx, 2]);
        g.drawImage(it.glare, lamp - (it.glare.width >> 1), train.lamp[1] - (it.glare.height >> 1));

        // Its door slides into the wall.
        const open = ease.inOut(span(t, OPEN, OPEN + 330)), shift = Math.round(open * (door.w - 1)), wall = other - half;
        if (shift < door.w - 1) g.drawImage(it.leaf, shift, 0, door.w - shift, it.leaf.height, wall, door.y, door.w - shift, it.leaf.height);
        // It lets off steam under the engine and at its end, behind the platform.
        const hiss = [];
        for (const [from, x, side] of [[STOP - 350, train.piston[0], -1], [OPEN - 150, train.piston[0], -1], [OPEN - 100, train.rear + 2, 1]]) for (let n = 0; n < 5; n += 1) {
            const age = (t - from - n * 80) / 950;
            if (age > 0 && age < 1) hiss.push([other + x + side * ease.out(age) * (10 + n * 3) * k, far.floor + (6 - ease.out(age) * (8 + (n % 3) * 5)) * k, (4 + age * 6) * k, age, n]);
        }
        steam(hiss);

        // The platform, and the light that falls out of the door
        g.drawImage(it.station, 0, 0);
        for (let y = 0; y < it.carpet.height; y += 1) {
            const wide = Math.round((door.w * lerp(0.7, 1, open) + y * lerp(0.6, 1.4, open)) / 2) * 2;
            if (open || y < it.carpet.height * 0.5) g.drawImage(it.carpet, (it.carpet.width - wide) >> 1, y, wide, 1, other - (wide >> 1), far.floor + 5 + y, wide, 1);
        }
        for (const post of it.posts) g.drawImage(it.shine, post.x - (it.shine.width >> 1), post.head - (it.shine.height >> 1));
        for (const [n, post] of it.posts.entries()) for (let i = 0; i < 2; i += 1) {  // Moths
            const angle = t / (640 + i * 170) + i * 2 + n;
            dot(post.x + Math.cos(angle) * (8 + i * 3), post.head + Math.sin(angle * 1.7) * 6, C.star[1], 1, 1);
        }

        // The new Pokémon looks out of the door. The wall of the train in front may hide it.
        const bounds = (list) => {
            fine.beginPath();
            for (const [x, y, w, h] of list) if (w > 0 && h > 0) fine.rect(Math.round(x * unit), Math.round(y * unit), Math.round((x + w) * unit) - Math.round(x * unit), Math.round((y + h) * unit) - Math.round(y * unit));
            fine.clip();
        };
        const coach = it.own, away = own + coach.tail > W + 8;
        if (shown && t < STEP && other - half < W) {
            const [gx, gy, gw, gh] = it.glass, hop = pose(t, it.answer), from = Math.max(wall, wall + gx - shift);
            fine.save();
            if (!away) bounds([[-99, 0, own + coach.body + 99, H], ...it.holes.map(([x, y, w, h]) => [own + x, y, w, h])]);
            bounds([[from, door.y + gy, wall + gx - shift + gw - from, gh], [wall + door.w - shift, door.y, shift, far.floor - 3 - door.y]]);
            stage.pokemon(theirs, other + hop.go, far.floor - 3 - hop.up, {scale: it.doorScale, flip: hop.flip, wide: hop.wide, high: hop.high});
            fine.restore();
        }

        // While they look at each other, the night around them gets a little darker.
        const hush = ease.inOut(span(t, MEET - 250, MEET + 300)) * (1 - ease.inOut(span(t, GO - 50, GO + 500)));
        if (hush > 0) {
            Object.assign(g, {globalAlpha: hush, globalCompositeOperation: 'multiply'});
            g.drawImage(it.cool, 0, 0);
            Object.assign(g, {globalAlpha: 1, globalCompositeOperation: 'source-over'});
        }

        // The player's train, close to us. While its blind is down, the light of the other engine glides over it.
        if (!away) {
            const up = t < BLIND ? 0 : ease.back(span(t, BLIND, BLIND + 260)), hole = [own + it.hole.x, it.hole.y, it.hole.w, it.hole.h];
            const rolled = Math.round(clamp(up, 0, 1.06) * (it.blind.height - 7 * q));
            g.save();
            g.beginPath();
            g.rect(...hole);
            g.clip();
            g.drawImage(it.blind, hole[0], hole[1] - rolled);
            if (up <= 0) g.drawImage(it.light, lamp - (it.light.width >> 1), train.lamp[1] - (it.light.height >> 1));
            g.restore();
            g.drawImage(coach.image, own + coach.tail, coach.top);
            wheels(coach.wheels, own, near.rail, own / 3);
            g.drawImage(it.red, own + coach.light[0] - (it.red.width >> 1), coach.light[1] - (it.red.height >> 1));
            g.drawImage(it.spill, own + pane.x, near.rail + 3);
            const behind = (x) => bounds(it.gap.map(([from, down, w]) => [own + from + x, down, w, 1]));
            if (it.sleeper && it.panes.length > 1 && own + it.panes[1] < W) {  // Somebody sleeps through it all.
                fine.save();
                behind(it.panes[1] - pane.x);
                stage.pokemon(it.sleeper, own + it.panes[1] + (it.hole.x - pane.x) * 0.46, it.bench, {paint: C.off, amount: 0.55, high: 1 + 0.02 * Math.round(Math.sin(t / 700))});
                fine.restore();
            }
            // Where the two are close to each other it gets brighter, with dust in the light.
            const bright = ease.inOut(span(t, MEET + 260, MEET + 700)) * (1 - ease.inOut(span(t, GO + 100, GO + 700)));
            if (bright > 0) {
                g.save();
                g.beginPath();
                g.rect(own + pane.x + it.curtain(0), pane.y + 1, pane.w - it.curtain(0) * 2, pane.h - 2);
                g.clip();
                Object.assign(g, {globalAlpha: bright, globalCompositeOperation: 'lighter'});
                g.drawImage(it.pool, own + it.between - (it.pool.width >> 1), pane.y + ((pane.h - it.pool.height) >> 1));
                g.restore();
                for (let i = 0; i < 14; i += 1) {
                    const part = (t / 4200 + i * 0.137) % 1;
                    if (Math.sin(part * Math.PI) * bright > 0.35) dot(own + it.between + ((i * 23) % 52) - 26 + Math.sin(t / 500 + i) * 3, pane.y + pane.h * (0.86 - part * 0.76), i % 3 ? '#fff6d2' : '#ffffff', i % 4 ? 1 : 2, i % 4 ? 1 : 2);
                }
            }
            if (shown) {
                const hop = pose(t, it.hops), x = own + it.goodbye + hop.go, y = pane.y + pane.h - Math.round(4 * q);
                const wide = mine.w * it.ownScale * 0.62 * (1 - hop.up * 0.03);
                fill(g, it.shade, [x - wide * 0.42, y - 2, wide * 0.84, 1], [x - wide / 2, y - 1, wide, 2], [x - wide * 0.4, y + 1, wide * 0.8, 1]);
                fine.save();
                behind(0);
                stage.pokemon(mine, x, y - hop.up, {scale: it.ownScale, flip: hop.flip, wide: hop.wide, high: hop.high});
                fine.restore();
            }
            // The glass in front of it
            front.globalAlpha = stage.light ? 0.16 : 0.1;
            for (const [from, wide] of [[0.5, 7], [0.57, 2]]) for (let y = 2; y < pane.h - 2; y += 1) dot(own + pane.x + pane.w * from - y * 0.5, pane.y + y, '#ffffff', wide, 1, front);
            front.globalAlpha = 1;
        }

        // Out it comes: down from the door, where it looks at us again, and one more hop towards us
        if (shown && t >= STEP) {
            const pause = STEP + (LAND - STEP) * 0.46, down = t < pause;
            const hop = pose(t, [{at: STEP, long: pause - STEP - 30, up: 5 * k, turn: true}, {at: pause, long: LAND - pause, up: 9 * k}]);
            const way = down ? 0.45 * span(t, STEP, pause - 30) : lerp(0.45, 1, span(t, pause, LAND)), y = lerp(far.floor - 3, home.y, way);
            if (t < LAND) { g.globalAlpha = 0.35; fill(g, C.ink, ...stepped(home.x - theirs.w * 0.25, y - 1, theirs.w * 0.5, 3, 1)); g.globalAlpha = 1; }
            stage.pokemon(theirs, home.x, y - hop.up, {scale: lerp(it.doorScale, it.atHome, way), flip: !hop.flip, wide: hop.wide, high: hop.high});
        }
        const dust = span(t, LAND, LAND + 380);
        if (dust > 0 && dust < 1) for (let i = 0; i < 8; i += 1) {
            const side = i % 2 ? 1 : -1, r = 1 + (i % 3 === 0 && dust < 0.5 ? 1 : 0);
            dot(home.x + side * (theirs.w * 0.28 + dust * (8 + i * 2)), home.y - 1 - Math.sin(dust * Math.PI) * (i % 4), C.steam[1], r, r);
        }
    }

    TradeShow.add('trains', {
        title: 'Two trains',
        cell: 3,
        length: 7000,
        rate: 60,

        async load(stage) {
            const {W, H, home, light, random, mine, theirs, mix, clamp} = stage;
            const C = light ? EVENING : NIGHT, B = home.y, it = Object.assign(stage.state, {C, B, clouds: new Map()});
            const even = (value) => Math.round(value / 2) * 2, middle = Math.round(W / 2), narrow = W < 220;
            // Two tracks: the partner's train further away, the player's closer and larger
            const [high, tall] = [Math.min(97, Math.round(B * 0.455)), Math.min(146, Math.round(B * 0.64))];
            const far = it.far = {floor: B - Math.round(B * 0.158)}, near = it.near = {floor: B + 2};
            const k = it.k = high / 84, q = it.q = tall / 122;
            Object.assign(far, {roof: far.floor - high, rail: far.floor + Math.round(9 * k)});
            Object.assign(near, {roof: near.floor - tall, rail: near.floor + Math.round(11 * q)});
            // The door fits the new Pokémon. Without a picture it is a ball, which is half as large in the end.
            const door = it.door = {y: far.roof + Math.round(11 * k)}, tallest = far.floor - door.y - 6;
            it.atHome = theirs.isBall ? 0.5 : 1;
            const fits = Math.min(it.atHome, (Math.min(tallest, far.floor - 5 - near.roof - 19 * q)) / theirs.h);
            door.w = even(clamp(theirs.w * fits + 10, 34 * k, narrow ? W * 0.36 : 76 * k));
            it.doorScale = Math.min(fits, (door.w - 7) / theirs.w);
            // The window in the far wall of the player's coach, right in front of that door, and the player's
            // Pokémon to the left of it. The near window shows both.
            const wide = Math.round(door.w / 2 + (narrow ? 6 : 14 * k)), pane = it.pane = {y: near.roof + Math.round(15 * q), h: Math.round(84 * q)};
            // To the right it goes on, so that one sees the end of the other coach.
            const more = Math.round(clamp(middle - 12 - wide - 16 * q, 0, 34 * k));
            it.hole = {x: -wide, y: pane.y + Math.round(4 * q), w: wide * 2 + more};
            it.hole.h = far.floor + 1 - it.hole.y;
            const beside = (theirs.w * it.doorScale) / 2 + 3;  // In a narrow window it stands close to the other one.
            it.ownScale = Math.min(mine.isBall ? 0.75 : 1, (pane.h - 9 * q) / mine.h, (narrow ? W / 2 - beside - 8 : 88 * q) / mine.w);
            const size = mine.w * it.ownScale;
            it.ownX = -Math.round(narrow ? beside + size / 2 : wide + 8 + Math.max(size / 2, 24 * q));
            pane.x = Math.max(4 - middle, it.ownX - Math.round(Math.max(size / 2, 24 * q) + 10 * q));
            pane.w = wide + more + Math.round(16 * q) - pane.x;
            // The goodbye in the middle of the window. Then the light behind the blind: it hops aside, and turns
            // to the other train. The two come close, hop together, and stand still until its own train starts.
            const spare = pane.h - 4 * q - mine.h * it.ownScale, top = clamp(spare - 1, 3, 12 * q), aside = pane.x + Math.round(pane.w / 2) - it.ownX;
            const free = -it.ownX - size / 2 - (theirs.w * it.doorScale) / 2, close = Math.round(clamp(free - 9 * k, 2, 22 * k));
            it.goodbye = it.ownX + aside;
            it.between = it.ownX + size / 2 + close + Math.round((free - close) / 2);
            it.hops = [{at: 170, up: top}, {at: 460, up: top * 0.75}, {at: 840, up: top * 0.6, go: -aside / 2}, {at: BLIND, up: top * 0.6, go: -aside / 2}, {at: BLIND + 400, up: top * 0.5, turn: true},
                {at: MEET + 120, up: top * 0.8, go: close}, {at: MEET + 780, up: top},
                {at: GO + 330, up: top}, {at: GO + 720, up: top * 0.6, turn: true, go: -close}, {at: GO + 1060, up: top}, {at: GO + 1340, up: top * 0.7}];
            const jump = clamp(Math.min(tallest, far.floor - 4 - it.hole.y) - theirs.h * it.doorScale, 2, 9 * k), lean = Math.round(clamp(free - close - 5, 0, (door.w - 7 - theirs.w * it.doorScale) / 2));
            it.answer = [{at: MEET + 460, up: jump, go: -lean}, {at: MEET + 780, up: jump}, {at: GO + 520, up: jump, go: lean, turn: true}];
            it.shade = mix(mix(mine.color2, '#2a1530', 0.62), '#000000', 0.35);

            it.sleeper = W > 260 ? await stage.sprite(775) : null;  // Komala never wakes up.

            it.paint = {mine: lively(stage, mine.color, '#b8405a'), theirs: lively(stage, theirs.color, '#1f8a66')};
            it.other = paintOther(stage, it);
            it.leaf = paintDoor(stage, it);
            it.lampAt = narrow ? Math.round(clamp(W / 2 - 14, door.w / 2 + 18, 60)) : -Math.round(it.other.gap);
            // Where the platform ends
            it.end = Math.max(Math.round(Math.min(W * 0.36, 150 * k)), it.lampAt + 10);
            it.arch = Math.round(118 * k);

            // The sky
            const pen = stage.context(it.world = stage.canvas(W, H));
            pen.drawImage(stage.sky(C.sky.map((color, i) => [i / 4, color]), Math.round(B * 0.66)), 0, 0);
            it.stars = [];
            const orb = [Math.round(W * 0.8), Math.round(B * (light ? 0.23 : 0.16)), Math.round(15 * k)];
            for (let i = 0; i < W * (light ? 0.1 : 0.42); i += 1) {
                const [x, y] = [Math.floor(random() * W), Math.floor(random() ** 1.4 * B * (light ? 0.14 : 0.42))];
                if (Math.hypot(x - orb[0], y - orb[1]) < orb[2] * 1.6) continue;
                fill(pen, C.star[i % 4 ? 0 : 1], [x, y, 1, 1]);
                if (i % 17 === 0) it.stars.push([x, y, i]);
            }
            pen.drawImage(halo(stage, orb[2] * 3, C.halo, 0.75), orb[0] - orb[2] * 3, orb[1] - orb[2] * 3);
            disc(pen, ...orb, C.disc[0]);
            if (!light) for (const [x, y, r] of [[-0.35, -0.2, 0.22], [0.3, 0.35, 0.28], [0.25, -0.45, 0.13], [-0.3, 0.5, 0.12]]) disc(pen, orb[0] + x * orb[2], orb[1] + y * orb[2], r * orb[2], C.disc[1]);
            for (const [x, y, long] of [[0.06, 0.1, 58], [0.42, 0.06, 46], [0.7, light ? 0.24 : 0.215, 70], [0.95, 0.12, 50]]) {  // Thin clouds
                for (const [row, from, to] of [[-2, 0.3, 0.5], [-1, 0.2, 0.66], [0, 0.06, 0.86], [1, 0, 1], [2, 0.12, 0.7]]) {
                    fill(pen, C.cloud[row < 1 ? 0 : 1], [W * x + from * long * k, B * y + row, (to - from) * long * k, 1]);
                }
            }
            const range = [[0.03, 0.24, 1, 1], [0.4, 0.2, 0.9, 1], [0.68, 0.25, 1, 1], [0.93, 0.23, 1.1, 1], [0.55, 0.27, 1.1, 0], [0.99, 0.29, 1.1, 0], [0.17, 0.15, 1.25, 0], [0.33, 0.25, 1, 0]];
            mountains(stage, pen, Math.round(B * 0.5), range.map(([x, y, broad, back]) => [W * x, B * y, broad * clamp(W / (W < 400 ? 280 : 400), 0.75, W < 400 ? 1 : 1.5), back]), C, orb[0]);
            pen.drawImage(paintValley(stage, it), 0, 0);
            const glow = C.star.map((color) => String(stage.rgb(color)));  // Only the ones that nothing stands in front of
            const {data} = pen.getImageData(0, 0, W, H);
            it.stars = it.stars.filter(([x, y]) => glow.includes(String([...data.subarray((y * W + x) * 4, (y * W + x) * 4 + 3)])));
            it.bridge = paintBridge(stage, it);
            const over = stage.context(it.viaduct = stage.canvas(W, it.bridge.image.height));
            for (let x = -Math.round(it.arch * 0.45); x < W; x += it.arch) over.drawImage(it.bridge.image, x, 0);

            it.station = paintStation(stage, it);
            it.own = paintOwn(stage, it);
            it.trains = Array.from({length: 11}, (_, i) => paintFar(stage, it, 1 + i / 20));
            const iron = [C.ink, mix(C.ink, C.roof[1], 0.5), C.roof[0]];
            it.wheels = [wheel(stage, Math.round(6 * k), 5, iron), wheel(stage, Math.round(11 * k), 8, [C.ink, mix(it.paint.theirs, C.ink, 0.35), '#f0c062']), wheel(stage, Math.round(7 * q), 6, iron)];
            it.shine = halo(stage, Math.round(24 * k), '#ffd98a', C.lamp);
            it.glare = halo(stage, Math.round(9 * k), '#fff0c0', 1);
            it.red = halo(stage, Math.round(12 * q), '#ff6a55', 0.9);
            it.light = halo(stage, Math.round(30 * k), '#fffbe6', 1.25);
            it.pool = halo(stage, Math.round(64 * q), '#3f3016', 1.7);
            // The blind of the far window: cloth on a spring, with a seam, a bar and a cord
            const roll = it.blind = stage.sky([[0, '#d79a5c'], [0.25, '#f2cb8c'], [0.8, '#ecbf80'], [1, '#cf9257']], it.hole.h, it.hole.w), cloth = stage.context(roll);
            for (let x = 9; x < roll.width; x += 18) for (let y = 0; y < roll.height; y += 1) if (y % 4 < 2) fill(cloth, '#d9a566', [x, y, 1, 1]);
            fill(cloth, it.paint.mine, [0, roll.height - 13 * q, roll.width, 2], [0, roll.height - 9 * q, roll.width, 1]);
            fill(cloth, '#8a5232', [0, roll.height - 5, roll.width, 4]);
            fill(cloth, '#ffe2a6', [0, roll.height - 5, roll.width, 1]);
            cloth.clearRect(0, roll.height - 1, roll.width, 1);
            // What one sees of the Pokémon behind the curtains of the near window: [x, y, width] of each row
            it.gap = Array.from({length: pane.h - 1}, (_, y) => [pane.x + it.curtain(y), pane.y + y, pane.w - it.curtain(y) * 2]);
            // The light in front of the engine: a short cone. And the one that falls out of the near windows
            const beam = it.beam = stage.canvas(Math.round(54 * k), Math.round(30 * k)), ray = stage.context(beam);
            for (let x = 0; x < beam.width; x += 1) for (let y = 0; y < beam.height; y += 1) {
                const [across, down] = [beam.width - x, Math.abs(y + 0.5 - beam.height / 2)], reach = Math.hypot(across, down * 1.4) / beam.width;
                if (reach < 1 && down < 2 * k + across * 0.24) fill(ray, `rgba(255, 236, 180, ${reach < 0.4 ? 0.5 : reach < 0.72 ? 0.32 : 0.16})`, [x, y, 1, 1]);
            }
            const spill = it.spill = stage.canvas(pane.w, Math.round(9 * q)), soft = stage.context(spill);
            for (let y = 0; y < spill.height; y += 1) for (let x = 0; x < spill.width; x += 1) {
                const edge = Math.min(x, spill.width - x) / (10 + y);
                if ((0.55 - (y / spill.height) * 0.5) * Math.min(1, edge) > stage.dither(x, y)) fill(soft, '#ffcf7d', [x, y, 1, 1]);
            }
            const deep = it.face - far.floor - 5, carpet = it.carpet = stage.canvas(door.w + deep * 1.6, deep), warm = stage.context(carpet);
            for (let y = 0; y < deep; y += 1) for (let x = 0; x < carpet.width; x += 1) {
                const inside = door.w / 2 + y * 0.8 - Math.abs(x + 0.5 - carpet.width / 2);
                if (inside > 0 && 0.95 - (y / deep) * 0.6 > stage.dither(x, y)) fill(warm, inside > 3 ? '#ffd98a' : '#d9a066', [x, y, 1, 1]);
            }
            // The cool light around the two windows, in steps of dots. The moon keeps its own.
            const cool = stage.context(it.cool = stage.canvas(W, H)), dusk = cool.createImageData(W, H), tone = stage.rgb(light ? '#a386b4' : '#6a74b4');
            const eye = [middle + it.ownX * 0.5, pane.y + pane.h * 0.5, pane.w * 0.6, pane.h * 0.72];
            for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) {
                const off = clamp((Math.hypot((x - eye[0]) / eye[2], (y - eye[1]) / eye[3]) - 1) / 1.1);
                const share = Math.hypot(x - orb[0], y - orb[1]) < orb[2] * 1.2 ? 0 : Math.floor(off * 4 + stage.dither(x, y)) / 4;
                dusk.data.set([...tone.map((part) => 255 - (255 - part) * share), 255], (y * W + x) * 4);
            }
            cool.putImageData(dusk, 0, 0);

            // Speeds in cells for a millisecond: never more than about 700 px of the window in a second
            it.fast = Math.min(0.233, (W - middle + 6 - it.other.left) / (STOP - BRAKE / 2));
            it.away = Math.min(0.233, (door.w / 2 + 8 - it.own.tail) / (OPEN - GO - SPEED_UP / 2));
            // It has been out of sight for a while when it comes out on the bend far away.
            it.tour = Math.max(LAND + 200, GO + SPEED_UP / 2 + (W - middle - it.own.tail) / it.away + 450);
            // [x, y, radius] of the lobes of six clumps of steam, and the bumps on them
            it.lobes = Array.from({length: 6}, () => [[0, 0.15, 0.8], [-0.66, 0.32, 0.66], [0.66, 0.28, 0.7], ...[0.2, 0.5, 0.8].map((at) => {
                const angle = Math.PI * (1 + at + (random() - 0.5) * 0.24);
                return [Math.cos(angle) * 0.6, Math.sin(angle) * (0.3 + random() * 0.25), 0.55 + random() * 0.2];
            })]);
            it.steam = [...C.steam, mix(C.steam[2], C.sky[2], 0.45)];
            it.bumps = Array.from({length: 256}, () => random());
            it.puffs = [];
            for (let left = 0; left < it.other.image.width + W * 1.4; left += 23 * k) {  // Where and when: the way that is left, turned into a time
                const slow = (it.fast * BRAKE) / 2;
                it.puffs.unshift({x: left, at: left < slow ? STOP - Math.sqrt((2 * BRAKE * left) / it.fast) : STOP - BRAKE / 2 - left / it.fast});
            }
        },

        play(stage, t) { draw(stage, t, true); },
        still(stage) { draw(stage, this.length, false); },
        rest(stage, t) { draw(stage, this.length + t, false); },
    });
})();
