// The big wheel: a trade is half a turn of it. The player's Pokémon gets in at the bottom, while the one of
// the partner sits in the gondola at the very top, exactly opposite. After a quarter of a turn the wheel
// stops. Both are level, left and right of the moon, and the light of each runs around the rim to the other.
// Then it turns on: one rises to the top and stays there under its lamp, the other gets out at the bottom.
(() => {
    'use strict';

    const NIGHT = {
        sky: [[0, '#040a1a'], [0.3, '#07182d'], [0.56, '#0a2f44'], [0.78, '#115262'], [0.92, '#237a7b'], [1, '#4aa693']],
        disc: '#fff4d2', disc2: '#f5e1ae', spot: '#e0c88f', halo: '#1f6272', cloud: ['#6fb0ae', '#245a6b', '#184458'],
        hills: '#0f3c4c', hills2: '#0c3140',
        far: {wall: '#174a5b', side: '#123d4d', roof: '#246672', glow: '#ffce6b', land: '#0d303e'},
        mid: {wall: '#1f5a69', side: '#184859', roof: '#32827f', glow: '#ffd77a', land: '#0b2a37'},
        land: '#0a2431', path: '#2c5f62', tree: ['#2f7d62', '#1a5349', '#0f3538'],
        steel: ['#eef7e2', '#7dbab3', '#255261'], leg: ['#9fd0c4', '#3f7f86', '#1b4453'],
        line: '#06131f', cream: '#ffeccb', cream2: '#cdb596', shade: 0.36, bulb: '#ffdf85', off: '#33606c', core: '#fffbe6',
        wood: ['#a96d45', '#8c5538', '#6b4030', '#3d2a2a'], cloth: ['#e2473f', '#36b48e', '#f0b23a'], dusk: '#0a2d40', dim: 0.4,
        lights: ['#ffdf85', '#ff6d58', '#86f0c0'], lamp: ['#ffe7ae', '#e2a65c', '#9c5f3e'], grass: ['#2a7058', '#174b43', '#0d3132'],
    };
    const DAY = {
        sky: [[0, '#4fa3c4'], [0.26, '#86c5c6'], [0.5, '#d3dfb4'], [0.7, '#fbdd96'], [0.86, '#ffbe72'], [1, '#ff9a63']],
        disc: '#fff6cf', disc2: '#ffe59a', spot: '#ffe59a', halo: '#ffe7a0', cloud: ['#fffaf0', '#ffdcae', '#f4b08c'],
        hills: '#d79a86', hills2: '#bd8580',
        far: {wall: '#e7b48e', side: '#cf957e', roof: '#b56a5e', glow: '#fff3c0', land: '#b98f6d'},
        mid: {wall: '#fbdcae', side: '#dcab8c', roof: '#c8584c', glow: '#8a6a74', land: '#9aa262'},
        land: '#8fa85e', path: '#ecd29a', tree: ['#b3bd5c', '#6f8f47', '#4b6a3c'],
        steel: ['#fff1d8', '#d8604f', '#8d3b45'], leg: ['#f0a183', '#c05a50', '#7e3a48'],
        line: '#55293a', cream: '#fff6df', cream2: '#ecc59c', shade: 0.22, bulb: '#fff2ac', off: '#a5626a', core: '#ffffff',
        wood: ['#e9b27a', '#d2935f', '#b0714e', '#80493f'], cloth: ['#e2524d', '#2f9c8c', '#f0a23c'], dusk: '#9a5a58', dim: 0.06,
        lights: ['#ffe27a', '#ff7a5c', '#8fe8c0'], lamp: ['#fff3c8', '#f2c078', '#b8744f'], grass: ['#a9b85c', '#7d9a4c', '#5d7f42'],
    };
    // What happens when, in milliseconds. HOLD is the last picture. It stands for a moment, so that nothing jumps at the end.
    const [HOP, SIT, GO, LEVEL, RUN, MET, PART, DOWN, OUT, LAND, HOLD] = [830, 1200, 1310, 2790, 3060, 3760, 4030, 5420, 5490, 5850, 6410];
    const CABS = 6;            // Gondolas. Number 0 takes the one that leaves, and number 3, opposite, the one that comes.
    const EDGE = 7;            // The boards begin so far behind stage.home.
    const TURN = Math.PI / 180;
    const wave = (k) => (1 - Math.cos(k * Math.PI)) / 2;
    const glide = (k) => (wave(k) + k - Math.sin(k * Math.PI * 2) / Math.PI / 2) / 2;  // Softer at both ends: something heavy moves

    // ---------------- Things that are painted once ----------------
    const block = (pen, x, y, w, h, color) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), w, h); };

    // A dark line around everything on a canvas
    function outlined(stage, art, color) {
        const copy = stage.canvas(art.width, art.height), pen = stage.context(copy), shape = stage.tinted(art, color);
        for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) pen.drawImage(shape, x, y);
        pen.drawImage(art, 0, 0);
        return copy;
    }

    // A striped tent with its middle at x and its foot at y. An open one is a merry-go-round.
    function tent(stage, pen, c, x, y, w, h, color, open) {
        const art = stage.canvas(w + 8, h + 10), g = stage.context(art), mid = (w + 8) / 2, top = 9;
        const eave = top + Math.round(h * 0.56), half = w / 2, stripes = Math.max(5, Math.round(w / 6) | 1);
        const [dull, pale] = [stage.mix(color, c.dusk, c.dim), stage.mix(c.cream, c.dusk, c.dim)];
        const tone = (cloth, share) => (share > 0.62 ? stage.mix(cloth, c.dusk, c.shade) : share < 0.16 ? stage.mix(cloth, c.cream, 0.2) : cloth);
        const row = (at, reach, sway = 0) => {
            for (let i = Math.ceil(-reach); i < reach; i += 1) {
                const share = (i / reach + 1) / 2, band = Math.floor(share * stripes);
                block(g, mid + i, at + (sway && band % 2 ? sway : 0), 1, 1, tone(band % 2 ? pale : dull, share));
            }
        };
        for (let at = top; at < eave; at += 1) row(at, Math.max(1, half * ((at - top + 1) / (eave - top)) ** 1.45));
        for (let at = eave + 3; at < h + 9; at += 1) {
            if (open) for (let i = 0; i < 5; i += 1) block(g, mid - half * 0.86 + (i * half * 1.72) / 4 - 1, at, 2, 1, i % 2 ? c.cream : c.bulb);
            else row(at, half * 0.9);
        }
        if (!open) {  // The way in, with light behind it
            const [deep, height] = [Math.max(2, Math.round(w * 0.11)), Math.round((h + 9 - eave) * 0.72)];
            for (let i = 0; i < height; i += 1) {
                const reach = Math.round(deep * Math.min(1, 0.35 + i / (height * 0.6)));
                block(g, mid - reach - 1, h + 9 - height + i, reach * 2 + 2, 1, c.line);
                block(g, mid - reach, h + 9 - height + i, reach * 2, 1, i > height * 0.55 ? c.bulb : stage.mix(c.bulb, color, 0.45));
            }
        }
        for (let i = 0; i < 3; i += 1) row(eave + i, half + 1);
        row(eave + 3, half + 1, w > 30 ? 1 : 0);
        for (let i = -half + 3; i < half - 1; i += w > 30 ? 6 : 4) block(g, mid + i, eave + 1, 1, 1, c.core);
        block(g, mid - 1, 2, 1, top - 1, c.cream);
        for (let i = 0; i < 4; i += 1) block(g, mid, 2 + (i >> 1), 5 - i, 1, color);
        pen.drawImage(outlined(stage, art, c.line), Math.round(x - mid), Math.round(y - h - 9));
    }
    function house(stage, pen, c, x, y, w, h, near) {
        const roof = Math.max(2, Math.round(w * 0.42));
        block(pen, x, y - h, w, h + 3, c.wall);
        block(pen, x + Math.round(w * 0.68), y - h, w - Math.round(w * 0.68), h + 3, c.side);
        for (let i = 0; i < roof; i += 1) block(pen, x - 1 + i, y - h - i, w + 2 - i * 2, 1, i ? c.roof : c.side);
        if (near) block(pen, x + w - 4, y - h - roof, 2, 3, c.roof);
        const size = near ? 2 : 1;
        for (let up = h - size; up > 1; up -= size + 2) for (let i = 2; i < w - size; i += size + 2) {
            if (stage.random() < (near ? 0.6 : 0.7)) block(pen, x + i, y - up, near ? 1 : size, size, c.glow);
        }
    }

    function tree(stage, pen, colors, x, y, r) {
        for (let v = -r; v <= r; v += 1) for (let u = -r; u <= r; u += 1) {
            const far = Math.hypot(u, v * 0.86) + ((u * 7 + v * 13) & 3) * 0.22;
            if (far > r) continue;
            const light = (-u - v) / r;
            block(pen, x + u, y - r * 1.1 + v, 1, 1, colors[light > 0.5 ? 0 : light > -0.55 ? 1 : 2]);
        }
    }

    // A cloud with a flat foot and light on its upper edge
    function cloud(stage, colors, w) {
        const h = Math.round(w * 0.26), art = stage.canvas(w, h), pen = stage.context(art);
        const puffs = [[0.09, 0.07, 0], [0.22, 0.11, 0.02], [0.37, 0.12, 0.08], [0.55, 0.16, 0.09], [0.74, 0.12, 0.03], [0.9, 0.08, 0]].map((puff) => puff.map((part) => part * w));
        const inside = (x, y) => y < h && puffs.some(([a, r, up]) => Math.hypot(x - a, y - h + up) < r || (Math.abs(x - a) < r && y > h - up));
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) if (inside(x, y)) {
            const edge = !inside(x, y - 1) || !inside(x - 1, y - 1) || (!inside(x - 1, y - 2) && stage.dither(x, y) > 0.5);
            block(pen, x, y, 1, 1, edge ? colors[0] : (y / h - 0.45) * 1.7 > stage.dither(x, y) ? colors[2] : colors[1]);
        }
        return art;
    }

    // The moon, or the sun of a late afternoon, in a ring of dots
    function disc(stage, c, r) {
        const wide = Math.round(r * 2.1), art = stage.canvas(wide * 2, wide * 2), pen = stage.context(art);
        const spots = [[-0.35, -0.25, 0.22], [0.3, 0.2, 0.28], [-0.15, 0.48, 0.16], [0.42, -0.42, 0.13], [-0.6, 0.2, 0.1]];
        for (let v = -wide; v < wide; v += 1) for (let u = -wide; u < wide; u += 1) {
            const far = Math.hypot(u, v), dot = stage.dither(u + wide, v + wide);
            let color = '';
            if (far < r) {
                color = (u + v) / r > 0.55 + dot * 0.5 ? c.disc2 : c.disc;
                if (!stage.light && spots.some(([x, y, size]) => Math.hypot(u - x * r, v - y * r) < size * r)) color = (u + v) / r > 0.2 + dot * 0.6 ? c.spot : c.disc2;
            } else if ((1 - (far - r) / (wide - r)) * 0.46 > dot) color = c.halo;
            if (color) block(pen, u + wide, v + wide, 1, 1, color);
        }
        return art;
    }

    // The rim: two rails that belong together. What stands between them turns, so it is drawn in every picture.
    function paintRim(stage, r, c) {
        const size = r + 6, art = stage.canvas(size * 2, size * 2), pen = art.getContext('2d'), picture = pen.createImageData(size * 2, size * 2);
        const [light, mid, dark, edge] = [...c.steel, c.line].map(stage.rgb), half = r * 0.5;
        for (let y = -size; y < size; y += 1) for (let x = -size; x < size; x += 1) {
            const far = Math.hypot(x + 0.5, y + 0.5), lit = -x - y > -r * 0.3;
            const color = far > r + 4.4 ? null : far > r + 3.4 ? edge : far > r + 1.4 ? (far > r + 2.4 === lit ? light : mid) : far > r + 0.5 ? dark
                : far > r - 4.6 ? null : far > r - 5.8 ? (lit ? mid : light) : far > r - 6.8 ? dark : Math.abs(far - half) < 0.8 ? mid : null;
            if (color) picture.data.set([...color, 255], ((y + size) * size * 2 + x + size) * 4);
        }
        pen.putImageData(picture, 0, 0);
        return art;
    }

    // What the wheel stands on: two legs from the axle to the ground, behind it
    function paintLegs(stage, r, high, c) {
        const reach = Math.round(r * 0.62), wide = reach * 2 + 16, art = stage.canvas(wide, high), g = stage.context(art), mid = wide / 2;
        const bar = Math.round(high * 0.6);
        g.fillStyle = c.leg[2];
        line(g, mid - (reach * bar) / high, bar, mid + (reach * bar) / high, bar, 3);
        g.fillStyle = c.leg[1];
        line(g, mid - (reach * bar) / high, bar, mid + (reach * bar) / high, bar, 1);
        for (const side of [-1, 1]) {
            const foot = mid + side * reach;
            g.fillStyle = c.leg[2];
            line(g, mid + side * 2 - 2, 0, foot - 2, high, 4);
            g.fillStyle = c.leg[1];
            line(g, mid + side * 2 - 2, 0, foot - 2, high, 2);
            g.fillStyle = c.leg[0];
            line(g, mid + side * 2 - 2, 0, foot - 2, high, 1);
        }
        return outlined(stage, art, c.line);
    }

    // The cap of the axle
    function paintHub(stage, r, c) {
        const size = r + 1, art = stage.canvas(size * 2 + 1, size * 2 + 1), pen = stage.context(art), ball = r * 0.62;
        for (let y = -size; y <= size; y += 1) for (let x = -size; x <= size; x += 1) {
            const far = Math.hypot(x, y);
            if (far > r + 0.4) continue;
            const color = far > r - 0.7 ? c.line : far > ball + 1 ? (x + y < 0 ? c.cream : c.cream2) : far > ball ? c.line
                : far < 1.5 ? c.core : far < 2.6 || Math.abs(y) < 1 ? c.line : y < 0 ? (x < -1 && y < -2 && far < ball - 1 ? '#ff9a8f' : '#e8443c') : '#f6f8fa';
            block(pen, x + size, y + size, 1, 1, color);
        }
        return art;
    }

    // A gondola: `back` with its roof and its wall, lit and unlit, and the tub that comes in front of a Pokémon
    function paintCab(stage, c, color, {wide, lip}) {
        const mid = wide / 2 + 1, tub = wide - 6, roof = 7, deep = stage.mix(color, c.dusk, 0.42), pale = stage.mix(color, '#ffffff', 0.42);
        const paint = (draw) => {
            const art = stage.canvas(wide + 2, lip + 9);
            draw(stage.context(art));
            return outlined(stage, art, c.line);
        };
        const back = (lit) => paint((g) => {
            const [half, from] = [tub / 2 - 2, 2 + roof];
            // The lamp hangs under the roof, and its light gets weaker with the distance. Without it one looks through.
            if (lit) for (let y = from; y < lip + 2; y += 1) for (let i = -half; i < half; i += 1) {
                const far = Math.hypot(i + 0.5, (y - from - 1) * 0.8) / (half * 1.05 + (lip - from) * 0.3), dot = stage.dither(i + 64, y);
                block(g, mid + i, y, 1, 1, c.lamp[far < 0.34 + dot * 0.3 ? 0 : far < 0.72 + dot * 0.42 ? 1 : 2]);
            }
            block(g, mid - half, lip - 2, half * 2, 4, stage.mix(color, c.dusk, 0.6));  // The seat
            for (const side of [-1, 1]) {
                block(g, mid + side * (half + 1) - 1, from - 1, 2, lip - from + 2, c.cream2);
                block(g, mid + side * (half + 1) - 1, from - 1, 1, lip - from + 2, c.cream);
            }
            for (let y = 0; y < roof; y += 1) {
                const reach = Math.max(1, (wide / 2) * Math.sin(((y + 1) / roof) * 1.5));
                for (let i = -Math.round(reach); i < Math.round(reach); i += 1) {
                    const share = (i + 0.5) / reach, band = Math.floor((share + 1) * 3.5) % 2;
                    block(g, mid + i, 2 + y, 1, 1, share > 0.5 ? (band ? c.cream2 : stage.mix(color, c.dusk, c.shade)) : band ? c.cream : share < -0.5 && y < 5 ? pale : color);
                }
            }
            for (let i = 0; i < wide; i += 1) block(g, mid - wide / 2 + i, 2 + roof, 1, i % 6 === 0 || i % 6 === 5 ? 0 : 1, i > wide * 0.75 ? c.cream2 : c.cream);
            if (lit) {
                block(g, mid - 2, 2 + roof, 4, 1, c.line);
                block(g, mid - 2, 3 + roof, 4, 2, c.lights[0]);
                block(g, mid - 1, 3 + roof, 2, 3, c.lights[0]);
                block(g, mid - 1, 3 + roof, 2, 2, c.core);
            }
        });
        const front = paint((g) => {  // The tub is round at the bottom.
            for (let y = 0; y < 8; y += 1) {
                const part = y / 7.5, half = Math.round((tub / 2) * (part < 0.4 ? 1 : Math.sqrt(1 - ((part - 0.4) / 0.72) ** 2)));
                for (let i = -half; i < half; i += 1) {
                    const share = i / half;
                    let tone = share > 0.55 + stage.dither(i + 64, y) * 0.2 || part > 0.8 ? deep : share < -0.66 ? pale : color;
                    if (y === 2 || y === 3) tone = share > 0.55 ? c.cream2 : c.cream;
                    block(g, mid + i, lip + 1 + y, 1, 1, tone);
                }
            }
            block(g, mid - tub / 2 - 1, lip, tub + 2, 1, c.cream);
        });
        return {lit: back(true), unlit: back(false), front, mid};
    }

    // A Pokémon in the size it has in a gondola. Every pixel takes the color that fits its part of the
    // sprite best, so a small one keeps its face and its line, which leaving out rows would break.
    function seated(stage, mon, scale) {
        const from = mon.art, {data} = stage.context(from).getImageData(0, 0, from.width, from.height);
        const [w, h] = [mon.w, mon.h].map((size) => Math.max(1, Math.round((size * scale * stage.cell) / 2)));
        const seat = stage.canvas(w, h), pen = stage.context(seat), picture = pen.createImageData(w, h);
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const [x0, y0] = [Math.floor((x * from.width) / w), Math.floor((y * from.height) / h)];
            const [x1, y1] = [Math.max(x0 + 1, Math.round(((x + 1) * from.width) / w)), Math.max(y0 + 1, Math.round(((y + 1) * from.height) / h))];
            const parts = [];
            let all = 0;
            for (let v = y0; v < y1; v += 1) for (let u = x0; u < x1; u += 1) {
                const n = (v * from.width + u) * 4;
                all += 1;
                if (data[n + 3] > 120) parts.push([data[n], data[n + 1], data[n + 2]]);
            }
            if (parts.length < all * 0.4) continue;
            const goal = [0, 1, 2].map((k) => (parts.reduce((sum, one) => sum + one[k], 0) / parts.length) * 0.92);
            const away = (one) => one.reduce((sum, value, k) => sum + (value - goal[k]) ** 2, 0);
            picture.data.set([...parts.reduce((best, one) => (away(one) < away(best) ? one : best)), 255], (y * w + x) * 4);
        }
        pen.putImageData(picture, 0, 0);
        const turned = stage.canvas(w, h), other = stage.context(turned);
        other.scale(-1, 1);
        other.drawImage(seat, -w, 0);
        return {seat, turned};
    }

    // Everything behind the wheel. `far` is how much it moves with the camera: the town a little, the fair a lot.
    function paintWorld(stage, c) {
        const {W, H, home, random, state} = stage, skyline = state.skyline;
        const layer = (far, y, above, below, paint) => {
            const art = stage.canvas(W, above + below);
            paint(stage.context(art), above);
            state.rows.push({art, far, y: y - above});
        };
        state.rows = [];
        layer(0.05, skyline, 40, 60, (pen, y) => {
            for (let x = 0; x < W; x += 1) {
                const up = Math.round(9 + 6 * Math.sin(x / 31 + 1) + 4 * Math.sin(x / 13));
                block(pen, x, y - up, 1, 100, c.hills);
                const low = Math.round(5 + 3 * Math.sin(x / 19 + 4) + 2 * Math.sin(x / 7));
                block(pen, x, y - low, 1, 100, c.hills2);
            }
        });
        const lamps = (pen, y, height, count) => {
            for (let i = 0; i < count; i += 1) block(pen, random() * W, y + 3 + random() * height, 1, 1, random() < 0.7 ? c.bulb : c.path);
        };
        layer(0.12, skyline + 3, 40, 70, (pen, y) => {
            block(pen, 0, y, W, 90, c.far.land);
            for (let x = -2; x < W; x += 5 + Math.floor(random() * 5)) house(stage, pen, c.far, x, y + Math.floor(random() * 3), 5 + Math.floor(random() * 4), 3 + Math.floor(random() * 6), false);
            if (!stage.light) lamps(pen, y, 16, W / 3);
        });
        layer(0.24, skyline + 7, 50, 80, (pen, y) => {
            block(pen, 0, y, W, 90, c.mid.land);
            const tower = Math.round(W * 0.2);
            for (let x = -4; x < W; x += 9 + Math.floor(random() * 6)) {
                if (random() < 0.24) tree(stage, pen, c.tree, x + 4, y + 2, 4 + Math.floor(random() * 2));
                else house(stage, pen, c.mid, x, y + Math.floor(random() * 4), 9 + Math.floor(random() * 5), 6 + Math.floor(random() * 7), true);
            }
            block(pen, tower, y - 22, 7, 24, c.mid.wall);  // The church
            block(pen, tower + 5, y - 22, 2, 24, c.mid.side);
            for (let i = 0; i < 12; i += 1) block(pen, tower - 1 + i * 0.38, y - 23 - i, Math.max(1, Math.round(9 - i * 0.76)), 1, c.mid.roof);
            block(pen, tower + 2, y - 19, 3, 3, c.mid.glow);
            if (!stage.light) lamps(pen, y, 18, W / 4);
        });
        layer(0.42, skyline + 13, 60, 130, (pen, y) => {  // The far end of the fair, small tents along a path
            block(pen, 0, y, W, 140, c.land);
            for (let x = 0; x < W; x += 1) for (let v = 0; v < 5; v += 1) if (stage.dither(x, v) > 0.25) block(pen, x, y + 9 + v + Math.round(3 * Math.sin(x / 17)), 1, 1, c.path);
            for (let x = 6, i = 0; x < W; i += 1) {
                const w = 16 + Math.floor(random() * 10);
                if (i % 3 === 2) { tree(stage, pen, c.tree, x + 5, y + 5, 6); x += 15; continue; }
                tent(stage, pen, c, x + w / 2, y + 6, w, Math.round(w * 0.95), c.cloth[i % 3], i % 5 === 1);
                x += w + 5;
            }
            for (let i = 0; i < W / 7; i += 1) {
                const [x, v] = [random() * W, y + 20 + random() * 60];
                if (i % 3) tree(stage, pen, c.tree, x, v, 4); else if (!stage.light) { block(pen, x, v - 4, 1, 5, c.line); block(pen, x, v - 5, 1, 1, c.core); }
            }
        });
        layer(0.76, home.y + 4, Math.round(H * 0.5), 70, (pen, y) => {
            block(pen, 0, y - 4, W, 90, c.land);
            const size = stage.clamp(W * 0.2, 34, 64);
            for (const [x, k, color, open] of [[-0.24, 0.62, 1, true], [0.25, 0.6, 2], [-0.46, 1, 0], [0.47, 1.04, 0, true], [-0.34, 0.74, 2], [0.35, 0.78, 1]]) {
                const w = Math.round((size * k) / 2) * 2;
                tent(stage, pen, c, W / 2 + x * W, y, w, Math.round(w * 0.92), c.cloth[color], open);
            }
        });
    }

    // The boards in front, with a gap in the fence where the lowest gondola stops
    function paintDeck(stage, c) {
        const {W, H, home, state} = stage, top = 30, x0 = home.x, bay = state.cab.wide / 2 + 5;
        const deck = stage.canvas(W, H - home.y + EDGE + top), pen = stage.context(deck), board = (y) => top + y;
        const post = (x, high) => {
            block(pen, x - 2, top - high - 1, 4, high + 3, c.line);
            block(pen, x - 1, top - high, 1, high + 2, c.wood[0]);
            block(pen, x, top - high, 1, high + 2, c.wood[2]);
        };
        for (const side of [-1, 1]) {
            for (let from = bay; from < W / 2 + 22; from += 22) {  // A rope from post to post
                for (let i = 0; i < 22; i += 1) block(pen, x0 + side * (from + i), top - 10 + Math.round(4 * Math.sin((i / 22) * Math.PI)), 1, 1, i % 2 ? c.cloth[0] : c.cream);
            }
            for (let from = bay + 22; from < W / 2 + 22; from += 22) {
                post(x0 + side * from, 12);
                block(pen, x0 + side * from - 1, top - 14, 2, 2, c.bulb);
            }
            post(x0 + side * bay, 13);  // The two lamps of the gate
            const x = x0 + side * bay;
            block(pen, x - 3, top - 20, 6, 6, c.line);
            block(pen, x - 2, top - 21, 4, 8, c.line);
            block(pen, x - 2, top - 19, 4, 4, c.bulb);
            block(pen, x - 1, top - 20, 2, 6, c.bulb);
            block(pen, x - 1, top - 19, 2, 2, c.core);
        }
        block(pen, 0, board(-1), W, 1, c.line);
        for (let y = 0, i = 0; y < 17; i += 1) {
            const height = [2, 3, 3, 4, 5][i];
            for (let x = 0; x < W; x += 1) {
                const far = Math.hypot((x - x0) / 46, (y - 7) / 9);  // It is a little lighter around home.
                for (let v = 0; v < height; v += 1) block(pen, x, board(y + v), 1, 1, v === height - 1 ? c.wood[2] : far < 0.75 + stage.dither(x, y + v) * 0.7 ? c.wood[0] : c.wood[1]);
                if ((x + i * 13) % 34 === 0) block(pen, x, board(y), 1, height, c.wood[2]);
                if ((x + i * 13) % 34 === 2) block(pen, x, board(y), 1, 1, c.wood[3]);
            }
            y += height;
        }
        const red = [c.cloth[0], stage.mix(c.cloth[0], c.dusk, 0.3)];
        for (let y = -1; y < 17; y += 1) {  // A carpet leads to the gondola.
            const half = Math.round(state.cab.wide / 2 - 5 + (y + 1) * 0.55);
            for (let i = -half; i < half; i += 1) block(pen, x0 + i, board(y), 1, 1, Math.min(i + half, half - 1 - i) < 2 ? c.cloth[2] : (y > 11 ? 0.8 : 0.25) > stage.dither(x0 + i, y) ? red[1] : red[0]);
        }
        block(pen, 0, board(17), W, 1, c.line);
        block(pen, 0, board(18), W, 4, c.cream);
        block(pen, 0, board(21), W, 1, c.cream2);
        block(pen, 0, board(22), W, 60, c.wood[3]);
        for (let x = 0; x < W; x += 1) for (let v = 0; v < 8; v += 1) if (v < 7 - Math.abs((x % 14) - 6.5)) block(pen, x, board(22 + v), 1, 1, c.cloth[Math.floor(x / 14) % 3]);
        for (let x = 11; x < W; x += 14) block(pen, x, board(30), 1, 40, c.line);
        for (let from = Math.min(deck.height - 5, board(45)), i = 0; from < deck.height + 5; from += 11, i += 1) {  // Hedges at the very front, with flowers
            for (let x = 0; x < W; x += 1) {
                const bump = Math.max(Math.abs(Math.sin(x / 6.3 + i * 2)), Math.abs(Math.sin(x / 9.1 + 2 + i)) * 0.9), y = from - Math.round(bump * 5);
                for (let v = 0; v < 18; v += 1) block(pen, x, y + v, 1, 1, v < 1 + bump * 1.6 ? c.grass[0] : v / 9 > stage.dither(x, v) * 0.8 + 0.2 ? c.grass[2] : c.grass[1]);
                if (((x + i * 13) * 7) % 31 < 2) block(pen, x, y + 3 + (x % 5), 1, 1, x % 3 ? c.cream : c.lights[1]);
            }
        }
        return {art: deck, y: home.y - EDGE - top};
    }

    // ---------------- The show ----------------
    function line(g, x0, y0, x1, y1, size = 1) {
        const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
        for (let i = 0; i <= steps; i += 1) g.fillRect(Math.round(x0 + ((x1 - x0) * i) / steps), Math.round(y0 + ((y1 - y0) * i) / steps), size, size);
    }

    // A picture that hangs from a point: the further down, the further to the side, in whole cells
    // (`size` is a pixel of it, in pixels of stage.fine, and `from` how far below the point it begins).
    function hang(g, art, x, y, size, tan, from) {
        for (let row = 0; row < art.height;) {
            const at = (value) => Math.round(((from + (value * size) / 2) * tan));
            const [first, shift] = [row, at(row)];
            while (row < art.height && at(row) === shift) row += 1;
            g.drawImage(art, 0, first, art.width, row - first, (x + shift) * 2, y * 2 + first * size, art.width * size, (row - first) * size);
        }
    }

    // How far the wheel has turned at `T`: from 0 to a quarter, a stop, and on to a half
    const turned = (stage, T) => 90 * (glide(stage.span(T, GO, LEVEL)) + glide(stage.span(T, PART, DOWN)));

    // The gondolas are pendulums, and the wheel pulls them along. The way each one swings is worked out
    // once, for every moment of the show, so that a picture that is left out changes nothing.
    function swings(stage, r, long) {
        const step = 1000 / 120, count = Math.ceil((HOLD + 6000) / step);
        return Array.from({length: CABS}, (_, i) => {
            const table = new Float32Array(count), x = (n) => r * Math.sin((180 + i * (360 / CABS) + turned(stage, n * step)) * TURN);
            let [tan, speed] = [0, 0];
            for (let n = 1; n < count; n += 1) {
                const pull = (x(n + 1) - 2 * x(n) + x(n - 1)) * 120 * 120, T = n * step;
                if (!i && T >= SIT && T < SIT + step) speed += 0.9;    // It rocks when someone gets in
                if (i === CABS / 2 && T >= OUT + 80 && T < OUT + 80 + step) speed -= 0.8;  // or out.
                speed += (-34 * tan - 2.6 * speed - (pull / long) * 0.7) / 120;
                tan += speed / 120;
                table[n] = tan;
            }
            return (T) => table[Math.min(count - 1, Math.max(0, Math.round(T / step)))] * stage.clamp((HOLD + 6000 - T) / 2000);
        });
    }

    // Small hops, one from each of these times on
    const hops = (T, times, high = 5) => times.reduce((sum, from) => sum + (T > from && T < from + 230 ? Math.round(Math.sin(((T - from) / 230) * Math.PI) * high) : 0), 0);

    // Which light a bulb gives. `part` is where it is on the rim, from 0 at the gondola of the own one to 1.
    function light(stage, T, part, i) {
        const {state, span} = stage, {c, own, new: other} = state;
        const usual = c.lights[[0, 0, 1, 0, 0, 2][i % 6]];
        const run = (((part * 6 - T / 1700) % 1) + 1) % 1, calm = run < 0.7 ? usual : state.faint[usual];
        if (T < LEVEL - 450) return calm;
        // A last greeting runs down on both sides, from the one at the top to the one that has just got out.
        if (T > LAND) return Math.abs(Math.min(part, 1 - part) * 2 - stage.lerp(-0.1, 1.1, span(T, LAND + 40, HOLD - 20))) < 0.08 ? c.core : calm;
        if (T < RUN) return stage.dither(i, i >> 2) < span(T, LEVEL - 450, LEVEL - 50) ? c.off : calm;
        // The light of each of the two runs along its half of the rim, until it is with the other one.
        const half = (part % 0.5) * 2, head = wave(span(T, RUN, MET)) * 1.05;
        if (T > PART && half < span(T, PART, DOWN - 300) * 1.05) return calm;
        if (half > head) return c.off;
        return half > head - 0.12 && head < 1.05 ? c.core : part < 0.5 ? own : other;
    }

    function drawWheel(stage, T, angle, hub) {
        const {fine: g, state, home} = stage, {c, R} = state, cx = home.x, cy = hub;
        const spot = (r, degrees) => [cx + Math.sin(degrees * TURN) * r, cy - Math.cos(degrees * TURN) * r];
        g.drawImage(state.legs, cx - state.legs.width / 2, cy);
        for (let i = 0; i < CABS * 2; i += 1) {
            const at = angle + 180 + (i * 180) / CABS, [x0, y0] = spot(4, at), [x1, y1] = spot(R - 5, at);
            g.fillStyle = c.steel[2];
            line(g, x0, y0 + 1, x1, y1 + 1, i % 2 ? 1 : 2);
            g.fillStyle = i % 2 ? c.steel[1] : c.steel[0];
            line(g, x0, y0, x1, y1);
        }
        g.fillStyle = c.steel[2];
        const zigzag = state.count;
        for (let i = 0; i < zigzag; i += 1) {
            const at = angle + (i * 360) / zigzag, step = 360 / zigzag;
            line(g, ...spot(R - 5, at + (i % 2 ? step : 0)), ...spot(R + 1, at + (i % 2 ? 0 : step)));
        }
        g.drawImage(state.rim, cx - R - 6, cy - R - 6);

        const bulb = (r, degrees, color) => {
            const [x, y] = spot(r, degrees).map(Math.round);
            if (color === c.off) return void block(g, x - 1, y - 1, 2, 2, color);
            const faint = Object.values(state.faint).includes(color);
            g.globalAlpha = 0.32;
            if (!faint) for (const [wide, high] of [[6, 2], [4, 4], [2, 6]]) block(g, x - wide / 2, y - high / 2, wide, high, color);
            g.globalAlpha = 1;
            block(g, x - 2, y - 1, 4, 2, color);
            block(g, x - 1, y - 2, 2, 4, color);
            if (!faint) block(g, x - 1, y - 1, 2, 2, c.core);
        };
        for (let i = 0; i < state.count; i += 1) bulb(R - 2, angle + 180 + ((i + 0.5) * 360) / state.count, light(stage, T, (i + 0.5) / state.count, i));
        // The spokes light up from the rim to the axle once the two have found each other.
        const quiet = T > LEVEL - 450 && T < MET + 500;
        for (let i = 0; i < CABS; i += 1) for (let r = R - 11, n = 0; r > state.hubSize + 4; r -= 7, n += 1) {
            const share = (R - r) / R, on = !quiet || (T < LEVEL ? share > stage.span(T, LEVEL - 450, LEVEL - 50) : share < stage.span(T, MET, MET + 500));
            const run = (((share * 2 + T / 1700) % 1) + 1) % 1;
            bulb(r, angle + 180 + ((i + 0.5) * 360) / CABS, !on ? c.off : run < 0.6 ? c.lights[i % 3] : state.faint[c.lights[i % 3]]);
        }
        g.drawImage(state.hub, cx - state.hubSize - 1, cy - state.hubSize - 1);
    }

    // `over`: the engine shows the new Pokémon.
    function draw(stage, T, over) {
        const {W, H, g, fine, home, clamp, lerp, ease, span, state, theirs, mine} = stage;
        const {c, R, cab} = state, angle = turned(stage, T);
        const [up, down] = [glide(span(T, GO, LEVEL)), glide(span(T, PART, DOWN))], rise = state.rise * (up - down);
        // Everything that moves with the camera is drawn in cells, but it may stand between two of them.
        const place = (y) => fine.setTransform(2, 0, 0, 2, 0, Math.round(y * 2));

        g.drawImage(state.sky, 0, 0);
        for (const star of state.stars) if (Math.sin(T / star.pace + star.x) > -0.75) stage.dot(star.x, star.y, star.color);
        // The moon rises while the wheel turns. When it stops, it stands right behind the axle, and it stays there.
        const {moon} = state;
        place(lerp(state.skyline - moon.width * 0.12, state.hubY + state.rise + 1, up) - state.rise * down - moon.height / 2);
        fine.drawImage(moon, Math.round(home.x - moon.width / 2), 0);
        for (const {art, x, y, far, pace} of state.clouds) {
            place(y + rise * far);
            fine.drawImage(art, Math.round(((((x + T * pace) % (W + 90)) + W + 90) % (W + 90) - 80) * 2) / 2, 0);
        }
        state.rows.forEach(({art, far, y}, i) => {
            if (i === 1) { place(rise * 0.05); fireworks(stage, T); }
            place(y + rise * far);
            fine.drawImage(art, 0, 0);
        });

        place(rise);
        drawWheel(stage, T, angle, state.hubY);

        // The gondolas. The two with a Pokémon come last, so nothing hangs in front of them.
        const lean = T > LEVEL - 100 && T < PART + 300 ? Math.sin(((T - LEVEL) / 960) * Math.PI * 2) * 0.13 * span(T, LEVEL, LEVEL + 350) * (1 - span(T, PART - 200, PART + 300)) : 0;
        fine.setTransform(1, 0, 0, 1, 0, 0);
        for (const i of [1, 2, 4, 5, CABS / 2, 0]) {
            const at = (180 + i * (360 / CABS) + angle) * TURN, half = (value) => Math.round(value * 2) / 2;
            const [x, y] = [half(home.x + Math.sin(at) * R), half(state.hubY - Math.cos(at) * R + rise)];
            const {back, front, seat, mon} = {...state.cabs[i], back: state.cabs[i].unlit};
            const tan = clamp(state.swings[i](T), -0.22, 0.22) + (i ? i === CABS / 2 ? -lean : 0 : lean) + Math.sin(T / 1300 + i * 2) * 0.018;
            const into = span(T, HOP, SIT), out = span(T, OUT, LAND);
            const rider = mon && (i ? out < 0.2 : into > 0.8), lamp = mon && (i ? T < OUT + 200 : T >= SIT - 40);
            const sink = !i ? 2 * Math.sin(span(T, SIT - 40, SIT + 240) * Math.PI) : i === CABS / 2 ? -1.5 * Math.sin(span(T, OUT + 60, OUT + 300) * Math.PI) : 0;
            const [left, top] = [x - state.cabs[i].front.width / 2, y + half(sink)];
            hang(fine, lamp ? state.cabs[i].lit : back, left, top, 2, tan, 0);
            if (rider) {
                const jump = i ? (out ? path(out).lift : hops(T, [420, RUN - 170, MET - 60, PART + 900], 3)) : into < 1 ? path(1 - into).lift : hops(T, [LEVEL + 100, MET - 60, LAND + 30, HOLD + 3000, HOLD + 3300, HOLD + 9000], 3);
                // It looks at the other one until it has passed, and in the end back at the player.
                const art = i ? seat.seat : T < PART + 700 ? seat.turned : seat.seat;
                hang(fine, art, x - art.width / 4, top + state.feet[i ? 1 : 0] - art.height / 2 - jump, 1, tan, state.feet[i ? 1 : 0] - art.height / 2);
            }
            hang(fine, front, left, top, 2, tan, 0);
        }

        place(state.deck.y + rise);
        fine.drawImage(state.deck.art, 0, 0);
        place(rise);
        for (let x = 6, i = 0; x < W + 4; x += 14, i += 1) {  // Lamps run along the edge of the boards.
            const run = (((i / 6 - T / 2600) % 1) + 1) % 1;
            block(fine, x - 2, home.y + 11, 4, 4, c.line);
            block(fine, x - 1, home.y + 12, 2, 2, run < 0.7 ? c.lights[i % 3] : state.faint[c.lights[i % 3]]);
            block(fine, x - 1, home.y + 12, 1, 1, c.core);
        }
        const shadow = (x, w) => {
            const high = w > 16 ? 2 : 1;
            for (let v = -high; v <= high; v += 1) {
                const half = Math.round((w / 2) * Math.sqrt(1 - (v / (high + 1)) ** 2));
                block(fine, x - half, home.y + v, half * 2, 1, c.wood[3]);
            }
        };

        // Who stands on the boards, and who jumps into the gondola or out of it
        const dock = state.hubY + R;
        if (T < HOP + (SIT - HOP) * 0.8) {
            const part = span(T, HOP, SIT), {lift, scale} = path(1 - part, cab.scale[0]);
            const ready = span(T, HOP - 130, HOP) * (part ? 0 : 1), jump = hops(T, [150, 390]);
            if (part < 0.4) shadow(state.start, mine.w * 0.7 * (1 - part * 2));
            fine.setTransform(1, 0, 0, 1, 0, 0);
            // It looks at the player, then at the gondola.
            stage.pokemon(mine, lerp(state.start, home.x, part), lerp(home.y, dock + state.feet[0], part) - lift - jump, {flip: T > 640, scale, high: part ? 1.04 : 1 - 0.13 * ready, wide: part ? 0.97 : 1 + 0.08 * ready});
        }
        if (T >= OUT + (LAND - OUT) * 0.2) {
            const part = span(T, OUT, LAND), {lift, scale: size} = path(part, cab.scale[1]);
            const scale = theirs.isBall ? lerp(size, 0.5, part) : size;  // Without sprites, the page shows a small ball in the end.
            const flat = T >= LAND ? Math.sin(span(T, LAND, LAND + 230) * Math.PI) : 0;
            shadow(home.x, theirs.w * 0.7 * part * (theirs.isBall ? 0.5 : 1));
            fine.setTransform(1, 0, 0, 1, 0, 0);
            if (!over) stage.pokemon(theirs, home.x, lerp(dock + state.feet[1], home.y, part) - lift, {scale, high: 1 - flat * 0.14, wide: 1 + flat * 0.1});
            const puff = span(T, LAND, LAND + 420);
            if (puff > 0 && puff < 1) for (let i = 0; i < 12; i += 1) {
                const side = i % 2 ? 1 : -1, reach = theirs.w * 0.35 + ease.out(puff) * (6 + (i % 5) * 3), size = puff < 0.35 ? 3 : puff < 0.7 ? 2 : 1;
                block(fine, (home.x + side * reach) * 2, (home.y + 1 - ease.out(puff) * (i % 4) * 2) * 2, size * 2, size * 2, i % 3 ? c.cream : c.wood[0]);
            }
        }
        fine.setTransform(1, 0, 0, 1, 0, 0);
    }

    // The jump out of a gondola, from 0 to 1. The way in is the same one backwards. The gondola
    // hangs a little further back, so whoever gets in gets smaller.
    const path = (part, small = 1) => ({lift: Math.sin(part * Math.PI) * 17, scale: small + (1 - small) * Math.max(0, (part - 0.2) / 0.8)});

    // Far away over the town, without a sound
    function fireworks(stage, T) {
        const {state, ease, span, fine} = stage;
        for (const [n, {from, x, y, color, size}] of state.shots.entries()) {
            const t = T <= HOLD ? T - from : (T - HOLD - 1500 - n * 1900) % 11400;  // In the end one after the other
            if (t < 0 || t > 1300) continue;
            if (t < 300) {
                stage.dot(x, y + (1 - ease.out(t / 300)) * 34, state.c.bulb, 1, 2, fine);
                continue;
            }
            const part = span(t, 300, 1300), reach = ease.out3(part) * size;
            for (let i = 0; i < 18; i += 1) for (let k = 0; k < 3; k += 1) {
                if (part > 0.45 && stage.dither(i, k) < (part - 0.45) * 2) continue;
                const far = reach * (i % 2 ? 1 : 0.62) * (1 - k * 0.2 * (1 - part * 0.5)), way = (i / 18) * Math.PI * 2;
                stage.dot(x + Math.cos(way) * far, y + Math.sin(way) * far + part * part * 5, k || part > 0.6 ? color : state.c.core, 1, 1, fine);
            }
        }
    }

    TradeShow.add('big-wheel', {
        title: 'The big wheel',
        cell: 4,
        length: 6500,
        rate: 60,

        load(stage) {
            const {W, H, home, light: day, state, mine, theirs, random, clamp, lerp} = stage, c = state.c = day ? DAY : NIGHT;
            // The whole wheel has to fit between the upper edge and the boards. The larger the gondolas, the
            // smaller it gets, and the one at the top must not reach down to the axle.
            // Next to a very small Pokémon, a very large one gets a little smaller, or the gondola would look empty.
            let high = Math.round(clamp(Math.min(Math.max(mine.h, theirs.h), Math.min(mine.h, theirs.h) * 1.5), 18, 46)), wide = 0, R = 0;
            for (; high > 13; high -= 1) {
                wide = Math.round(clamp(high * 1.25, 26, 52) / 2) * 2;
                R = Math.min(Math.floor((home.y - 19 - high) / 2), Math.floor(W / 2 - wide / 2 - 2));
                if (R >= high + 20) break;
            }
            const cab = state.cab = {wide, lip: high + 4};
            cab.scale = [mine, theirs].map((mon) => Math.min(1, (wide + 2) / mon.w, high / mon.h));
            state.R = R;
            state.hubSize = Math.round(clamp(R * 0.16, 6, 11));
            state.hubY = home.y - 10 - cab.lip - R;
            state.rise = Math.max(0, Math.round(H * 0.46 - state.hubY));
            state.feet = [mine, theirs].map((mon, i) => cab.lip + Math.min(5, Math.round(mon.h * cab.scale[i] * 0.22)));  // From the pin of a gondola down
            state.start = Math.round(Math.max(mine.w / 2 + 2, home.x - wide / 2 - mine.w / 2 - 8));
            // The empty ones are lower, so that they hide less of the wheel and of the moon.
            const small = {wide: Math.round(wide * 0.37) * 2, lip: Math.round(cab.lip * 0.72)};
            const colors = [stage.mix(mine.color, c.cloth[0], 0.1), c.cloth[2], c.cloth[0], stage.mix(theirs.color, c.cloth[1], 0.1), c.cloth[1], c.cloth[2]];
            state.cabs = colors.map((color, i) => (i % 3 ? paintCab(stage, c, stage.mix(color, c.dusk, day ? 0.05 : 0.2), small) : paintCab(stage, c, color, cab)));
            Object.assign(state.cabs[0], {mon: mine, seat: seated(stage, mine, cab.scale[0])});
            Object.assign(state.cabs[CABS / 2], {mon: theirs, seat: seated(stage, theirs, cab.scale[1])});
            state.swings = swings(stage, R, 30);
            state.count = Math.round((R * Math.PI * 2) / 6.2 / 12) * 12;
            [state.own, state.new] = [mine.color, theirs.color].map((color) => stage.mix(color, '#ffffff', day ? 0.12 : 0.25));
            state.faint = Object.fromEntries(c.lights.map((color) => [color, stage.mix(color, c.off, 0.5)]));
            state.rim = paintRim(stage, R, c);
            state.hub = paintHub(stage, state.hubSize, c);
            state.legs = paintLegs(stage, R, home.y - state.hubY + 6, c);
            state.skyline = home.y - Math.round(H * 0.16);
            // Many small steps between the colors keep the dots calm.
            const steps = c.sky.slice(1).flatMap(([to, two], i) => [0, 1, 2].map((k) => [lerp(c.sky[i][0], to, k / 3) * 0.7, stage.mix(c.sky[i][1], two, k / 3)]));
            state.sky = stage.sky([...steps, [0.7, c.sky[5][1]], [1, c.sky[5][1]]]);
            state.moon = disc(stage, c, Math.round(R * 0.7));
            state.stars = day ? [] : Array.from({length: Math.round(W * 0.5)}, (_, i) => ({x: Math.floor(random() * W), y: Math.floor(random() ** 1.6 * H * 0.5), pace: 500 + random() * 900, color: i % 4 ? '#5f9fa8' : '#f2fbe9'}))
                .filter((star, i, all) => all.slice(0, i).every((other) => Math.hypot(star.x - other.x, star.y - other.y) > 6));
            state.clouds = [[0.1, 0.4, 34, 0.1], [0.83, 0.3, 46, 0.12], [0.32, 0.12, 38, 0.16], [0.94, 0.1, 30, 0.16]].map(([x, y, w, far], i) => ({art: cloud(stage, c.cloud, w), x: x * (W + 90), y: y * H, far, pace: 0.0012 + i * 0.0004}));
            // Small ones far away while it is quiet, and one for each of the two when their lights have arrived
            state.shots = [[LEVEL + 40, 0.17, 0.4, 11], [LEVEL + 420, 0.8, 0.38, 11], [MET - 280, 0.09, 0.25, 24, state.own], [MET - 280, 0.91, 0.25, 24, state.new], [PART + 420, 0.2, 0.2, 18], [PART + 760, 0.83, 0.17, 18]]
                .map(([from, x, y, size, color], i) => ({from, x: x * W, y: y * H, size, color: color || (day ? c.cloth : c.lights)[(i + 2) % 3]}));
            paintWorld(stage, c);
            state.deck = paintDeck(stage, c);
            draw(stage, 0);
        },

        play(stage, t) { draw(stage, Math.min(t, HOLD)); },
        still(stage) { draw(stage, HOLD, true); },
        rest(stage, t) { draw(stage, HOLD + t, true); },
    });
})();
