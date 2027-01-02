// Balloon morning: before sunrise, balloons light up on a cold blue meadow like lanterns. The player's
// Pokémon climbs into its own and rises over a sea of mist. Up there the two balloons touch softly, the
// baskets swing together, and the sun comes up right between them. Then its balloon sails off into the rose
// and gold morning, the mist parts, and the other one lands. It sinks down like cloth beside the new Pokémon.
(() => {
    'use strict';

    const STEPS = 120;  // So many shades of the land lie between night and morning. With fewer, the light would come in jerks.
    // When each part begins, in milliseconds
    const [HOP, LIFT, SUN, KISS, PART, DIVE, TOUCH, OUT, END] = [740, 1300, 2340, 2720, 4180, 4440, 5530, 5760, 6850];
    const CALM = 5600;  // From here on the wind calms down.
    const [MEET, LAST] = [3.3, (CALM + (END - CALM) * 0.675) / 1000];  // So far it has blown when they meet, and at the end

    // Each color of the land at three times: before the sun, when it breaks over the ridge, and in the morning.
    const DUSK = {
        sky: [['#06122c', '#2f5c94', '#4f8fc9'], ['#0a2247', '#7299bd', '#8dbbdd'], ['#103660', '#d3b8b6', '#cddbe0'], ['#1a4c7c', '#f6bfa6', '#fbdcc6'], ['#2c6896', '#ffdf9b', '#ffeeb9']],
        ridge: ['#14305c', '#66809f', '#7c9dba'], ridgeLit: ['#1f4274', '#e2a598', '#ecc3b0'], snow: ['#335c8c', '#d9b7b4', '#d5e1e8'], snowLit: ['#4d7bab', '#ffdcab', '#fff5de'],
        mist: ['#21446d', '#f2bdab', '#f8dccd'], mistLit: ['#38638f', '#ffe3b2', '#fff7e4'], mistDark: ['#163256', '#d1958f', '#e6b9aa'],
        hill: ['#0d2445', '#4a6a80', '#5c918a'], hillLit: ['#173760', '#cf968a', '#a8c591'],
        wood: ['#081a34', '#254658', '#2d6458'], woodLit: ['#102c4e', '#7f8a78', '#72a56f'],
        grass: ['#164257', '#5f936c', '#93c767'], grassMid: ['#10334a', '#43755f', '#64ab59'], grassDark: ['#0b273c', '#2f5a51', '#428851'], grassDeep: ['#071a2d', '#1f4242', '#2a6847'], shine: ['#2d6884', '#ffd28c', '#ffec94'],
        bloom: ['#6f98c4', '#ffdccb', '#fffbe8'],
        sun: '#fff7d2', sunEdge: '#ffd36b', ray: '#ffe9ae', bird: '#3d4a66', star: '#cfe2ff', dark: '#081833',
    };
    const DAWN = {
        sky: [['#4468a8', '#569fe2', '#3f9fe8'], ['#6189c0', '#8cc1f0', '#79c2f5'], ['#8babd6', '#c6def2', '#b2e0fb'], ['#b4c8e2', '#ffe2cb', '#def3f8'], ['#dcd6da', '#fff1bd', '#fff6cf']],
        ridge: ['#6786b8', '#86a4cd', '#84aad6'], ridgeLit: ['#7d9bc8', '#c8c4d2', '#aecde8'], snow: ['#9ab3d8', '#dde2ec', '#dcecf8'], snowLit: ['#b3c8e4', '#fff0d4', '#ffffff'],
        mist: ['#a3b8d9', '#f0ecec', '#e8f3f9'], mistLit: ['#bfcfe6', '#fffaec', '#ffffff'], mistDark: ['#8aa2c9', '#c4d3e6', '#bcd8ea'],
        hill: ['#4f72a2', '#6f9cb4', '#6cb29e'], hillLit: ['#6283b2', '#c5cdb6', '#a6d89e'],
        wood: ['#345582', '#48808a', '#3c8d70'], woodLit: ['#456893', '#8fb09a', '#84c87a'],
        grass: ['#5f8fa2', '#93c587', '#a5de77'], grassMid: ['#4e7d9a', '#6eab78', '#7dc867'], grassDark: ['#416b8a', '#549270', '#59b05f'], grassDeep: ['#355a7a', '#447d6a', '#44955e'], shine: ['#7ba6b8', '#ffeaa2', '#f6f69a'],
        bloom: ['#a9c2e0', '#fff4e4', '#ffffff'],
        sun: '#fffce4', sunEdge: '#ffe27c', ray: '#fff6c4', bird: '#5a7298', star: '#eaf1ff', dark: '#1f3866',
    };
    const PARTS = ['', 'ridge', 'ridgeLit', 'snow', 'snowLit', 'mist', 'mistLit', 'mistDark', 'hill', 'hillLit', 'wood', 'woodLit', 'grass', 'grassMid', 'grassDark', 'grassDeep', 'shine', 'bloom'];
    const PART_OF = Object.fromEntries(PARTS.map((name, i) => [name, i]));
    const SKY = PARTS.length;  // The colors of the sky come after them.
    const CLOTHS = [['#e8483f', '#fff1d6'], ['#f2a531', '#fff4d8', '#d9523c'], ['#3f8fd8', '#fdf3dc'], ['#8c5fd0', '#ffd76a'], ['#2fa58c', '#fff0cf', '#f3c33c'], ['#ef7fa6', '#fff6e4', '#b9498a'], ['#f6d34a', '#e8703a'], ['#3b5bb8', '#f4c844', '#fff4dc'], ['#6fbf4e', '#fff6d6']];
    const PATTERNS = ['stripes', 'belt', 'spiral', 'zigzag', 'check', 'crown'];
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + 0.5) / 16);
    const wave = (x, salt = 0) => Math.sin(x + salt) * 0.6 + Math.sin(x * 2.3 + salt * 1.7) * 0.3 + Math.sin(x * 5.1 + salt * 3.1) * 0.1;
    const word = ([r, g, b]) => (255 << 24 | b << 16 | g << 8 | r) >>> 0;  // A color as ImageData keeps it
    const mod = (x, size) => ((x % size) + size) % size;
    const smooth = (k) => k * k * (3 - 2 * k);
    // The value at t between [time, value] pairs. It comes to rest at each of them.
    function keys(t, ...list) {
        if (t <= list[0][0]) return list[0][1];
        for (let i = 1; i < list.length; i += 1) if (t < list[i][0]) return list[i - 1][1] + (list[i][1] - list[i - 1][1]) * smooth((t - list[i - 1][0]) / (list[i][0] - list[i - 1][0]));
        return list[list.length - 1][1];
    }
    const half = (x) => Math.round(x * 2) / 2;  // The picture moves in steps of half a cell, so that it glides.

    // ---------------- The balloon ----------------
    // Half as wide as a balloon is, `up` cells above its mouth: round above, and it runs out to the mouth below
    const TALL = 2.24;
    function girth(up, R) {
        const middle = (TALL - 1) * R;
        if (up >= middle) return R * Math.sqrt(Math.max(0, 1 - ((up - middle) / R) ** 2));
        return R * (0.25 + 0.75 * Math.sin((up / middle) * (Math.PI / 2)) ** 1.12);
    }
    // Which of its three cloths a place on it has: `gore` is the strip of cloth, `inner` the place in it from -1 to 1, `up` from 0 to 1
    const CUT = {
        stripes: (gore) => gore & 1,
        belt: (gore, inner, up) => (up > 0.5 + Math.abs(inner) * 0.1 && up < 0.68 + Math.abs(inner) * 0.1 ? 2 : up > 0.91 || up < 0.12 ? 2 : gore & 1),
        spiral: (gore, inner, up) => { const at = mod(gore + inner / 2 + up * 6, 4); return at < 1.7 ? 0 : at < 2.1 || at > 3.6 ? 2 : 1; },
        zigzag: (gore, inner, up) => { const at = up * 5.4 + Math.abs(inner) * 1.1; return at > 1.7 && at < 4.4 ? Math.floor(at + 0.3) & 1 ? 1 : 2 : 0; },
        check: (gore, inner, up) => (up > 0.86 ? 2 : (gore + Math.floor(up * 6)) & 1),
        crown: (gore, inner, up) => (up > 0.7 - Math.abs(inner) * 0.16 ? 1 : up < 0.22 ? 2 : 0),
        ball: (gore, inner, up, across) => { const far = Math.hypot(across, (up - 0.55) * 2.3); return far < 0.2 ? 1 : far < 0.34 || Math.abs(up - 0.55) < 0.05 ? 2 : up > 0.55 ? 0 : 1; },
    };
    // Eight shades of a cloth, from the dark side at night to the place where light shines through
    const shades = ({mix, rgb}, color, night) => [mix(color, night, 0.84), mix(color, night, 0.68), mix(color, '#1f2f62', 0.46), mix(color, '#4a4468', 0.22), color, mix(color, '#ffcf72', 0.3), mix(color, '#ffe79c', 0.58), mix(color, '#fff9df', 0.86)].map((shade) => word(rgb(shade)));

    // Paints cloth when it is known for each pixel how far `ups` from the mouth it is, and how far across, from -1 to 1
    // (9: there is none). `turns` has the direction of the cloth at each cell from the mouth, as [sin, cos].
    // `full` is how much air it has, `glow` the fire inside, `day` the light from outside, which comes from `from` (x, y).
    function dress({canvas, clamp}, R, {width, height, ups, acrosses, turns, standing}, {paints, pattern, full = 1, glow = 0, day = 0, from = [0, 0], sway = 0, gores = 8}, lies = 0) {
        const target = canvas(width, height), pen = target.getContext('2d'), picture = pen.createImageData(width, height), data = new Uint32Array(picture.data.buffer);
        const tall = TALL * R, middle = tall - R, limp = 1 - full, strip = (R * 2 * full) / gores, cut = CUT[pattern];
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const i = y * width + x, across = acrosses[i];
            if (across > 1) continue;
            const up = ups[i], share = up / tall, [sin, cos] = turns[Math.min(turns.length - 1, Math.floor(up))];
            const place = (Math.asin(across) / Math.PI + 0.5) * gores, gore = Math.min(gores - 1, Math.floor(place)), inner = (place - gore - 0.5) * 2;
            const facing = Math.sqrt(1 - across * across), slope = up > middle ? (up - middle) / R : -(1 - up / middle) * 0.6;
            const [right, high] = [across * cos + slope * sin * (1 - lies * 0.6), slope * cos - across * sin + lies * 0.6];  // Flat on the ground, all of it looks up to the light.
            const lit = right * from[0] + high * from[1];
            let level = 0.75 + 0.7 * Math.max(0, high) + 0.4 * facing;
            level += (2.8 + 1.1 * facing + 2.5 * lit - level) * day;
            if (glow) level = Math.max(level, level + glow * (4.9 - 3.1 * share ** 0.8 - 1.5 * across * across));
            if (R > 9) level += 0.4 - inner * inner * 0.55;  // Every strip of cloth is a little round.
            if (limp) level = Math.min(level, 7 - lies * 2.6) + limp * (1.5 * Math.sin(share * 24 + across * 2.2 + sway) + 0.8 * Math.sin(share * 10 - across * 4));
            if (strip > 5 && Math.abs(inner) > 1 - 1.3 / strip) level -= 0.8;
            const none = (at, inside) => !inside || acrosses[at] > 1;
            const edge = none(i - 1, x) || none(i + 1, x < width - 1) || none(i - width, y) || (y < height - 1 ? acrosses[i + width] > 1 : !standing);
            let shade = Math.floor(level + 0.5 + (BAYER[(y & 3) * 4 + (x & 3)] - 0.5) * 0.7);
            if (edge) shade -= lit * day > 0.45 ? 1 : 2;
            else if (up < 1.7) shade = glow > 0.4 ? 7 : 0;
            data[i] = paints[cut(gore, inner, share, across)][clamp(shade, 0, 7)];
        }
        pen.putImageData(picture, 0, 0);
        return target;
    }
    // How cloth with little air wrinkles, so far from the mouth
    const creased = (up, limp, sway) => 1 + limp * (0.16 * Math.sin(up * 0.21 + sway) + 0.1 * Math.sin(up * 0.47 - sway * 1.3));

    // A balloon that stands or flies, without its basket. `tilt` turns it around its mouth, in degrees. Returns the canvas and where the mouth is on it.
    function cloth(stage, R, look) {
        const {tilt = 0, full = 1, puff = 1, sway = 0} = look, angle = (tilt * Math.PI) / 180, [sin, cos] = [Math.sin(angle), Math.cos(angle)], tall = TALL * R;
        const side = Math.ceil(R * full * puff * 1.1 + Math.abs(sin) * tall) + 1, width = side * 2 + 1, height = Math.ceil(tall) + 1;
        const [ups, acrosses] = [new Float32Array(width * height), new Float32Array(width * height).fill(9)];
        const table = Array.from({length: Math.ceil(tall) + 1}, (_, up) => Math.max(0.7, girth(Math.min(up + 0.5, tall), R) * puff * full * creased(up, 1 - full, sway)));
        for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
            const [dx, dy] = [x - side, height - 1 - y + 0.5], up = dx * sin + dy * cos;
            if (up < 0 || up >= tall) continue;
            const wide = table[Math.floor(up)], across = (dx * cos - dy * sin) / wide;
            if (Math.abs(across) <= 1 + 0.3 / Math.max(1, wide)) [ups[y * width + x], acrosses[y * width + x]] = [up, stage.clamp(across, -1, 1)];
        }
        return {art: dress(stage, R, {width, height, ups, acrosses, turns: [[sin, cos]], standing: true}, look), x: side, y: height};
    }

    const STRETCH = 0.75;  // A balloon that lies flat is so much longer.
    // The same balloon when it has no air to stand with. Its mouth hangs with ropes, `link` long, on the frame, which is
    // `frame` cells above the ground. `lean` (0 to 1) lays it over to one `side`, until it lies flat in the grass. It is
    // a net of small pieces of cloth: each follows the last, and none can go below the ground. Returns where on the
    // canvas the ground is, right under the frame, and also the two ends of its mouth, and where that looks to.
    function drape(stage, R, look) {
        const {frame, link = 0, lean, side = 1, reach = 12, stretch = STRETCH, toward = 0.85, tilt = 0, full = 1, sway = 0} = look, [ROWS, COLUMNS] = [34, 12];
        const tall = TALL * R, limp = 1 - full, step = (tall * (1 + stretch * limp * Math.min(1, lean * 1.5))) / ROWS, steep = Math.PI / 2 + Math.atan2(frame, reach), lies = Math.min(1, limp * lean * 1.5), turns = [], net = [];
        let [x, y, first] = [0, 0, 0];
        for (let i = 0; i <= ROWS; i += 1) {
            const share = i / ROWS, up = share * tall, flat = R * Math.min(1, 0.22 + share * 1.5) * (1 - share ** 10) ** 0.5;
            const half = Math.max(0.5, stage.lerp(girth(Math.min(up, tall), R) * full, flat * 0.36, lies) * creased(share * 74, limp, sway)), near = half * toward * lies;  // Flat on the meadow, it also lies a little toward us.
            let angle = side * steep * smooth(stage.clamp(lean * 1.8 - 0.8 * (1 - share))) + (tilt * Math.PI) / 180;  // The top bows first.
            if (!i) [x, y, first] = [Math.sin(angle) * link, frame + Math.cos(angle) * link, angle];
            else {
                const next = Math.max(y + Math.cos(angle) * step, half * Math.abs(Math.sin(angle)) - near), along = Math.sqrt(Math.max(0, step * step - (next - y) ** 2)) * Math.sign(Math.sin(angle));
                [x, y, angle] = [x + along, next, Math.atan2(along, next - y)];
            }
            const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
            net.push(Array.from({length: COLUMNS + 1}, (_, j) => { const across = (j / COLUMNS) * 2 - 1; return [x + cos * across * half, Math.max(y - sin * across * half, -near * (1 - 0.25 * Math.sin(share * 17)) - 0.5), up, across]; }));
            while (turns.length <= up) turns.push([sin, cos]);
        }
        const all = net.flat(), [left, top, low] = [Math.floor(Math.min(...all.map((at) => at[0]))) - 1, Math.ceil(Math.max(...all.map((at) => at[1]))) + 1, Math.floor(Math.min(...all.map((at) => at[1]))) - 1];
        const width = Math.ceil(Math.max(...all.map((at) => at[0]))) + 2 - left, height = top - low + 1, [ups, acrosses] = [new Float32Array(width * height), new Float32Array(width * height).fill(9)];
        const piece = (one, two, three) => {
            const [[ax, ay], [bx, by], [cx, cy]] = [one, two, three], area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
            if (Math.abs(area) < 0.001) return;
            for (let py = Math.ceil(Math.min(ay, by, cy) - 0.5); py <= Math.max(ay, by, cy) + 0.5; py += 1) for (let px = Math.ceil(Math.min(ax, bx, cx) - 0.5); px <= Math.max(ax, bx, cx) + 0.5; px += 1) {
                const b = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / area, c = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / area, i = (top - py) * width + px - left;
                if (b < -0.04 || c < -0.04 || b + c > 1.04 || i < 0 || i >= ups.length) continue;
                ups[i] = stage.clamp(one[2] + (two[2] - one[2]) * b + (three[2] - one[2]) * c, 0, tall - 0.01);
                acrosses[i] = stage.clamp(one[3] + (two[3] - one[3]) * b + (three[3] - one[3]) * c, -1, 1);
            }
        };
        for (let i = 0; i < ROWS; i += 1) for (let j = 0; j < COLUMNS; j += 1) {
            piece(net[i][j], net[i][j + 1], net[i + 1][j]);
            piece(net[i + 1][j + 1], net[i + 1][j], net[i][j + 1]);
        }
        return {art: dress(stage, R, {width, height, ups, acrosses, turns}, look, lies), x: -left, y: top, mouth: [net[0][0], net[0][COLUMNS]], first};
    }

    // A straight line in whole pixels
    function rope(g, x, y, toX, toY, color) {
        [x, y, toX, toY] = [x, y, toX, toY].map(Math.round);
        const steps = Math.max(Math.abs(toX - x), Math.abs(toY - y), 1);
        g.fillStyle = color;
        for (let i = 0; i <= steps; i += 1) g.fillRect(Math.round(x + ((toX - x) * i) / steps), Math.round(y + ((toY - y) * i) / steps), 1, 1);
    }
    // Fire in the shape of a drop, with its foot at x, y. It burns into the mouth of the balloon, wherever that is.
    function fire(g, x, y, size, n, angle = 0) {
        const [sin, cos] = [Math.sin(angle), Math.cos(angle)], lying = Math.abs(sin) > 0.7;
        for (const [color, share] of [['#ff8a3c', 1], ['#ffd34f', 0.68], ['#fffbe0', 0.38]]) {
            const high = Math.round(size * share + (n % 3 === 1 ? 1 : 0));
            g.fillStyle = color;
            for (let up = 0; up < high; up += 1) {
                const half = Math.round(Math.sin(Math.min(1, ((up + 0.6) / high) ** 0.6) * Math.PI) * size * 0.24 * share), [px, py] = [Math.round(x + sin * up) + (up > high * 0.6 && n % 4 < 2 ? 1 : 0), Math.round(y - cos * up)];
                if (lying) g.fillRect(px, py - half, 1, half * 2 + 1); else g.fillRect(px - half, py, half * 2 + 1, 1);
            }
        }
    }

    // The front of a basket: woven, with a rim of leather and bunting in the color of its Pokémon
    function wicker(stage, width, height, color, dim) {
        const art = stage.canvas(width + 2, height), pen = stage.context(art);
        const block = (shade, x, y, w = 1, h = 1) => { pen.fillStyle = stage.mix(shade, '#141845', dim); pen.fillRect(x, y, w, h); };
        block('#3a2118', 1, 0, width, height);
        for (let y = 3; y < height - 2; y += 1) for (let x = 2; x < width; x += 1) {
            const over = ((x >> 1) + (y >> 1)) & 1, side = Math.abs(x - width / 2 - 0.5) / (width / 2);
            block(side > 0.82 ? (over ? '#8a5530' : '#643a22') : over ? (y & 1 ? '#c98d4c' : '#e0a75e') : '#94602f', x, y);
        }
        if (height > 7) for (let x = 2; x < width; x += 1) {
            const down = (height > 9 ? 5 : 4) - Math.abs((x % 6) - 3);
            for (let y = 0; y < down; y += 1) block(y === down - 1 ? stage.mix(color, '#2a1a30', 0.35) : color, x, 3 + y);
        }
        block('#7a4526', 0, 0, width + 2, 3);
        block('#c07a44', 1, 0, width, 2);
        block('#efb878', 2, 0, width - 2, 1);
        block('#5a3220', 2, height - 2, width - 2, 1);
        pen.clearRect(0, height - 1, 2, 1); pen.clearRect(width, height - 1, 2, 1);
        return art;
    }

    // A whole balloon with its basket, for the ones that only drift by
    function small(stage, r, light) {
        const {art, x, y} = cloth(stage, r, {gores: r > 12 ? 8 : 6, ...light});
        const gap = Math.max(1, Math.round(r * 0.34)), [bw, bh] = [Math.max(2, Math.round(r * 0.5)), Math.max(2, Math.round(r * 0.34))];
        const target = stage.canvas(art.width, art.height + gap + bh), pen = stage.context(target), dim = (1 - light.day) * (light.glow ? 0.35 : 0.75);
        pen.drawImage(art, 0, 0);
        const left = x - (bw >> 1), brown = stage.mix('#6b4028', '#141845', dim);
        if (r > 5) for (const way of [0, 1]) rope(pen, x + (way ? 1 : -1) * r * 0.22, y - 1, left + way * (bw - 1), y + gap, brown);
        if (r > 9) pen.drawImage(wicker(stage, bw, bh, '#c98d4c', dim), left - 1, y + gap);
        else { stage.dot(left, y + gap, brown, bw, bh, pen); stage.dot(left, y + gap, stage.mix('#d99a58', '#141845', dim), bw, 1, pen); }
        if (light.glow > 0.7) { if (r > 9) fire(pen, x, y + gap - 2, r * 0.42, 0); else stage.dot(x, y, '#ffe27a', 1, 1, pen); }
        return {art: target, x, y: art.height + gap + bh};
    }

    // ---------------- The land ----------------
    // Every layer is painted once with the numbers of its colors, and dyed again for each step from night to morning.
    function paper(stage, width, height) {
        const [w, h] = [Math.ceil(width), Math.ceil(height)], at = new Uint8Array(w * h), target = stage.canvas(w, h), pen = target.getContext('2d');
        return {w, h, at, target, pen, picture: pen.createImageData(w, h), step: -1, put: (x, y, part) => { if (x >= 0 && x < w && y >= 0 && y < h) at[y * w + x] = PART_OF[part]; }};
    }
    function dyed(sheet, step, dyes) {
        if (sheet.step !== step) {
            const data = new Uint32Array(sheet.picture.data.buffer), {at} = sheet;
            for (let i = 0; i < data.length; i += 1) data[i] = dyes[at[i]];
            sheet.pen.putImageData(sheet.picture, 0, 0);
            sheet.step = step;
        }
        return sheet.target;
    }

    // A chain of mountains with snow on it. It has a saddle, where the sun comes up. Returns the highest place that is
    // `free` or less away from its middle.
    function ridge(stage, sheet, base, size, saddle, free) {
        const {random, dither} = stage, peaks = [];
        let low = 9999;
        for (let x = -size * 0.3; x < sheet.w + size; x += size * (0.45 + random() * 0.4)) {
            const near = Math.abs(x - saddle) / size;
            peaks.push({x, up: size * (near < 0.55 ? 0.3 : 0.62 + random() * 0.38 + (near < 1.5 ? 0.14 : 0)), slope: 0.75 + random() * 0.35});
        }
        const over = (x) => { let [up, top] = [-999, peaks[0]]; for (const peak of peaks) { const high = peak.up - Math.abs(x - peak.x) * peak.slope; if (high > up) [up, top] = [high, peak]; } return [up, top]; };
        for (let x = 0; x < sheet.w; x += 1) {
            const crest = Math.round(base - Math.max(size * 0.16, over(x)[0]) - wave(x * 0.5, 2) * 1.6);
            if (Math.abs(x - saddle) < free) low = Math.min(low, crest);
            for (let y = crest; y < sheet.h; y += 1) {
                const top = over(x + wave(y * 0.24, 3) * 3 + (y - crest) * 0.28)[1], under = y - (base - top.up);  // The valleys run aslant.
                const lit = (x > top.x + wave(under * 0.22, top.x) * (2 + under * 0.16)) === (saddle > top.x);
                const snow = under < size * 0.2 + wave(x * 0.9, top.up) * size * 0.07, mist = (y - base + size * 0.3) / (size * 0.42);
                sheet.put(x, y, mist > dither(x, y) ? 'mist' : y === crest ? 'snowLit' : snow ? (lit ? 'snowLit' : 'snow') : lit ? 'ridgeLit' : 'ridge');
            }
        }
        return low;
    }
    // The sea of mist: rows of round heads, larger to the front. `lower` says how much deeper it lies at x.
    function billows(stage, sheet, from, rows, size, lower = () => 0) {
        const {random, dither} = stage;
        let y = from;
        for (let row = 0; row < rows && y < sheet.h + size * 2; row += 1) {
            const r = size * (0.5 + row * 0.34), tops = new Float32Array(sheet.w);
            for (let x = -r; x < sheet.w + r; x += r * (0.25 + random() * 0.75)) {
                const round = r * (0.35 + random() ** 1.5 * 0.75), lift = round * (0.1 + random() * 0.4);
                for (let at = Math.max(0, Math.ceil(x - round)); at < Math.min(sheet.w, x + round); at += 1) tops[at] = Math.max(tops[at], Math.sqrt(round * round - (at - x) ** 2) * 0.72 + lift);
            }
            for (let x = 0; x < sheet.w; x += 1) {
                const top = Math.round(y - tops[x] + lower(x));
                for (let at = top; at < sheet.h; at += 1) {
                    const deep = (at - top) / r;
                    sheet.put(x, at, at === top || deep * 3.6 < dither(x, at) ? 'mistLit' : deep * 1.5 - 0.45 > dither(x, at) ? 'mistDark' : 'mist');
                }
            }
            y += r * 0.62;
        }
    }
    // Hills with firs on them, which stand in the mist
    function woods(stage, sheet, base, size, part, tree, salt, fog = 0.5) {
        const {random, dither} = stage, lit = `${part}Lit`, tops = [];
        for (let x = 0; x < sheet.w; x += 1) {
            tops[x] = Math.round(base - size * (0.55 + 0.45 * wave(x / (size * 1.15), salt)));
            for (let y = tops[x]; y < sheet.h; y += 1) sheet.put(x, y, (y - base) / (size * fog) > dither(x, y) ? 'mist' : y - tops[x] < 2 ? lit : part);
        }
        for (let x = 2; x < sheet.w - 2; x += Math.max(2, Math.round(tree * (0.24 + random() * 0.55)))) {
            const high = Math.round(tree * (0.6 + random() * 0.6)), foot = tops[x] + 2 + Math.floor(random() * size * 0.25);
            for (let i = 0; i < high; i += 1) {
                const half = Math.floor((i % 4) * 0.4 + (i / high) * tree * 0.24);
                for (let dx = -half; dx <= half; dx += 1) sheet.put(x + dx, foot - high + i, dx === -half || (dx < 0 && i % 4 === 3) ? lit : part);
            }
        }
    }
    function meadow(stage, sheet, top) {
        const {random, dither} = stage, deep = sheet.h - top, tones = ['shine', 'grass', 'grassMid', 'grassDark', 'grassDeep'];
        const edge = (x) => Math.round(top + wave(x * 0.03, 1) * 1.6);
        for (let x = 0; x < sheet.w; x += 1) {  // Blades of grass stand on its far edge, and the light catches some of them.
            const high = random() < 0.4 ? 1 : random() < 0.25 ? 2 : 0;
            for (let up = 1; up <= high; up += 1) sheet.put(x, edge(x) - up, up === high && random() < 0.45 ? 'shine' : 'grass');
        }
        for (let x = 0; x < sheet.w; x += 1) for (let y = edge(x); y < sheet.h; y += 1) {
            const down = (y - edge(x)) / deep, patch = wave(x * 0.045 + y * 0.02, y * 0.22) * 0.09;
            sheet.put(x, y, tones[y - edge(x) < 3 && random() < 0.14 ? 0 : stage.clamp(Math.floor(0.7 + (down + patch) * 3.7 + dither(x, y) * 0.8), 1, 4)]);
        }
        for (let i = 0; i < sheet.w * 0.75; i += 1) {  // Tufts and flowers, larger to the front
            const share = random() ** 0.8, y = Math.round(top + 4 + share * (deep - 5)), x = Math.floor(random() * sheet.w), tall = 1 + Math.round(share * 2.6);
            for (let up = 0; up < tall; up += 1) {
                sheet.put(x - (up > 1 ? 1 : 0) - 1, y - up, 'grassDeep');
                sheet.put(x, y - up - 1, up > tall - 2 ? 'shine' : 'grass');
                sheet.put(x + 1 + (up > 1 ? 1 : 0), y - up, 'grassDark');
            }
            if (i % 5 === 0) for (const [dx, dy] of share > 0.45 ? [[0, 0], [1, 0], [0, 1], [1, 1]] : [[0, 0]]) sheet.put(x + dx, y - tall - 1 + dy, 'bloom');
        }
    }

    // ---------------- Light and small things ----------------
    // An oval of dots that thins out to its edge
    function oval(stage, rx, ry, color, share = 1) {
        const target = stage.canvas(rx * 2 + 1, ry * 2 + 1), pen = stage.context(target);
        pen.fillStyle = color;
        for (let y = -ry; y <= ry; y += 1) for (let x = -rx; x <= rx; x += 1) if ((1 - Math.hypot(x / rx, y / ry)) * 1.7 * share > stage.dither(x + 64, y + 64)) pen.fillRect(x + rx, y + ry, 1, 1);
        return target;
    }
    // Rays in dots, all around the sun
    function rays(stage, far, color, salt, hole) {
        const target = stage.canvas(far * 2, far * 2), pen = target.getContext('2d'), picture = pen.createImageData(far * 2, far * 2), data = new Uint32Array(picture.data.buffer), paint = word(stage.rgb(color));
        for (let y = -far; y < far; y += 1) for (let x = -far; x < far; x += 1) {
            const away = Math.hypot(x, y) / far;
            if (away >= 1 || away * far < hole + 1) continue;
            const angle = Math.atan2(y, x), beam = stage.clamp((Math.sin(angle * 11 + salt) + Math.sin(angle * 7 - salt * 1.6 + 0.8)) * 2.6 - 1.1);
            if (Math.max(beam * 0.95 * (1 - away) ** 1.4, 0.75 - (away * far - hole) / (hole * 1.6)) > BAYER[(y & 3) * 4 + (x & 3)]) data[(y + far) * far * 2 + x + far] = paint;
        }
        pen.putImageData(picture, 0, 0);
        return target;
    }
    // A smaller copy of a sprite that keeps its lines: each pixel has the color that most of its place has.
    function shrunk(stage, art, scale, air = 0.5) {
        const [w, h] = [Math.max(1, Math.round(art.width * scale)), Math.max(1, Math.round(art.height * scale))], target = stage.canvas(w, h), pen = target.getContext('2d'), picture = pen.createImageData(w, h);
        const copy = stage.canvas(art.width, art.height), from = copy.getContext('2d', {willReadFrequently: true});
        from.drawImage(art, 0, 0);
        const [source, data] = [new Uint32Array(from.getImageData(0, 0, art.width, art.height).data.buffer), new Uint32Array(picture.data.buffer)];
        for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const votes = new Map();
            for (let sy = Math.floor(y / scale); sy < Math.min(art.height, (y + 1) / scale); sy += 1) for (let sx = Math.floor(x / scale); sx < Math.min(art.width, (x + 1) / scale); sx += 1) {
                const color = source[sy * art.width + sx];
                votes.set(color, (votes.get(color) || 0) + (color ? 1 : air));  // Empty places count less, so that thin lines stay.
            }
            data[y * w + x] = [...votes].sort((one, two) => two[1] - one[1])[0]?.[0] || 0;
        }
        pen.putImageData(picture, 0, 0);
        return target;
    }

    // How a Pokémon sits in its basket: it stands high in it, so that the rim only covers its feet, and wings and tails hang over the side.
    function seat(stage, mon, R, fit, paints, pattern) {
        const whole = fit < 1 ? shrunk(stage, mon.art, fit) : mon.art, per = stage.cell / mon.unit;
        const [w, h] = [whole.width / per, whole.height / per], hidden = stage.clamp(Math.round(h * 0.19), 4, 9), bh = stage.clamp(Math.round(h * 0.27), 9, 15);
        const pen = stage.canvas(whole.width, whole.height).getContext('2d', {willReadFrequently: true});
        pen.drawImage(whole, 0, 0);
        const picture = pen.getImageData(0, 0, whole.width, whole.height), solid = (x, y) => picture.data[(y * whole.width + x) * 4 + 3] > 20;
        // The widest part at the rim is the body. A small gap belongs to it, and also a wide one between two legs, with the middle of the body above it.
        const gap = per * stage.clamp((w * 0.24), 2, 6);
        let [mass, sum] = [0, 0];
        for (let y = 0; y < whole.height; y += 1) for (let x = 0; x < whole.width; x += 1) if (solid(x, y)) [mass, sum] = [mass + 1, sum + x];
        const middle = sum / Math.max(1, mass), apart = (to, x) => x - to > (to < middle && x > middle ? gap * 3 : gap);
        let [left, right, best] = [whole.width * 0.3, whole.width * 0.7, 0];
        for (let row = -1; row < 4; row += 1) for (let x = 0, from = -99, to = -99, y = stage.clamp(Math.round(whole.height - (hidden + row) * per), 0, whole.height - 1); x < whole.width; x += 1) if (solid(x, y)) {
            if (apart(to, x)) from = x;
            to = x;
            if (to - from > best) [best, left, right] = [to - from, from, to + 1];
        }
        const bw = Math.max(16, Math.round((right - left) / per) + 4);
        return {mon, whole, unit: mon.unit, per, w, h, fit, R, bw, bh, hidden, rim: [left - per * 3, right + per * 3], off: ((left + right) / 2 - whole.width / 2) / per, drop: Math.round(Math.max(h - hidden + bh + 7 + R * 0.1, R * 0.8)), paints, pattern, poses: new Map()};
    }
    // Its picture in the basket. `lean` puts its head to the side, row by row, and a `hop` shows more of its feet. What is
    // below the rim stays inside. Far away it has its own small copy.
    function posed(stage, who, lean, hop, scale) {
        const {whole, per, rim} = who, px = Math.round(lean * per), cut = Math.max(0, Math.round((who.hidden - 3 - hop) * per)), size = Math.round(scale * 48) / 48, key = `${px}/${cut}/${size}`;
        if (!who.poses.has(key)) {
            const side = Math.abs(px), art = stage.canvas(whole.width + side * 2, whole.height - cut), pen = art.getContext('2d', {willReadFrequently: true});
            for (let y = 0; y < art.height; y += 1) pen.drawImage(whole, 0, y, whole.width, 1, side + Math.round(px * (1 - y / whole.height) ** 1.3), y, whole.width, 1);
            if (cut) {  // The end of a tail beside the basket would hang in the air, and so would what is only joined to it.
                const {width, height} = art, solid = (at) => data[at * 4 + 3] > 20, beside = (x) => x - side < rim[0] || x - side > rim[1];
                let {data} = pen.getImageData(0, 0, width, height);
                for (let x = 0; x < width; x += 1) if (beside(x)) {
                    let high = 0;
                    while (high < height && solid((height - 1 - high) * width + x)) high += 1;
                    if (high < per * 6) pen.clearRect(x, height - high, 1, high);
                }
                ({data} = pen.getImageData(0, 0, width, height));
                const joined = new Uint8Array(width * height), next = [];
                for (let x = Math.max(0, Math.round(rim[0] + side)); x < Math.min(width, rim[1] + side); x += 1) next.push((height - 1) * width + x);
                while (next.length) {
                    const at = next.pop();
                    if (at < 0 || at >= joined.length || joined[at] || !solid(at)) continue;
                    joined[at] = 1;
                    next.push(at - width, at + width, at - width - 1, at - width + 1, at + width - 1, at + width + 1);
                    if (at % width) next.push(at - 1);
                    if ((at + 1) % width) next.push(at + 1);
                }
                for (let at = Math.floor(height / 2) * width; at < joined.length; at += 1) if (!joined[at] && beside(at % width)) pen.clearRect(at % width, Math.floor(at / width), 1, 1);
            }
            who.poses.set(key, {art: size < 1 ? shrunk(stage, art, size) : art, unit: who.unit});
        }
        return who.poses.get(key);
    }

    TradeShow.add('balloons', {
        title: 'Balloon morning',
        cell: 4,
        length: 6850,  // = END
        rate: 60,

        async load(stage) {
            const {W, H, home, light, random, state, clamp, mix} = stage;
            const colors = state.colors = light ? DAWN : DUSK, unit = state.unit = clamp(Math.min(W / 250, H / 180), 0.62, 1.5);
            const field = state.field = home.y - Math.round(H * 0.13);     // Where the meadow ends
            const rise = state.rise = Math.round(Math.min(H * 0.7, 126));  // How high the camera flies

            // The two of the trade. The whole of a balloon with its basket has to fit between the grass and the top of the window.
            const cream = '#fff3da', [one, two] = [stage.mine, stage.theirs], low = (mon) => Math.min(mon.h, H * 0.24);
            const R = state.R = Math.floor(clamp(Math.min(W * 0.232, (home.y - 2 - H * 0.035 - Math.max(low(one), low(two)) - 13) / (TALL + 0.1), 22 + Math.max(one.h, two.h) * 0.72), 17, 60));  // In a large window, it shouldn't dwarf a small Pokémon.
            const paintsOf = (list) => list.map((color) => shades(stage, color, colors.dark));
            // A dull type color, like that of Normal, would look like an old sack: such a cloth gets more sun in it, and a border of teal.
            const dull = (color) => { const [least, , most] = stage.rgb(color).sort((a, b) => a - b); return most - least < most * 0.35; };
            const dye = (color) => (dull(color) ? mix(color, stage.rgb(color)[0] < stage.rgb(color)[2] ? '#7aa7e6' : '#f7a83e', 0.55) : color);
            const seated = (mon, pattern) => ({color: dye(mon.color), ...seat(stage, mon, R, Math.min(1, low(mon) / mon.h, (R * 2 - 4) / mon.w), paintsOf([dye(mon.color), cream, mon.color2 !== mon.color ? dye(mon.color2) : dull(mon.color) ? '#2b8c94' : mix(mon.color, '#3b2470', 0.4)]), pattern)});
            const [mine, theirs] = [state.mine, state.theirs] = [seated(one, 'belt'), seated(two, 'spiral')];
            const most = TALL * R + Math.max(mine.drop, theirs.drop);
            state.meet = Math.round(Math.max(H * 0.06, (H * 0.92 - most) / 2) + TALL * R);  // Where the mouths of both are when they meet
            // So far each basket swings to the other
            state.swing = clamp((R * 2 - (mine.w + theirs.w) / 2 - Math.abs(mine.off) - Math.abs(theirs.off) - clamp(W * 0.04, 4, 11)) / 2, 0, R * 0.45);
            state.whole = two.isBall ? 0.5 : 1;  // At the end, the engine shows a smaller ball.
            // How the cloth lies: away from the Pokémon if there is room, or else flat behind it. Then the basket stands further back.
            const lying = (who, x, side, scale) => {
                const size = TALL * R * scale, reach = (who.bw * scale) / 2 + 7, room = (way) => ((way > 0 ? W - x : x) - reach - 3) / size, behind = room(side) < 1.08, way = behind ? -side : side;
                return {side: way, reach, behind, stretch: clamp((room(way) - 1) / 0.72, 0.1, behind ? 1.1 : STRETCH), toward: behind ? 0.3 : 0.85};
            };
            const start = state.start = {pokemon: Math.round(Math.max(W / 2 + (mine.bw + 4) / 2, Math.min(W - one.w / 2 - 1, R + 6 + (mine.bw + one.w) / 2))), basket: Math.round(Math.max(mine.bw / 2 + 2, R + 3, W / 2 - (one.w + 4) / 2))};
            start.lying = lying(mine, start.basket, -1, 1);
            start.back = start.lying.behind ? 6 : 2;
            // In a narrow window it lands a little further away, where it looks smaller, so that its basket fits beside the new one.
            const landing = (near) => Math.round(Math.min(W - Math.max(theirs.bw / 2 + 2, R * 1.06 + 2) * near, home.x + (two.w * state.whole) / 2 + (theirs.bw * near) / 2 + 5));
            const fits = Math.min(1, (W / 2 - (two.w * state.whole) / 2 - 3) / (theirs.bw + 2)), near = state.near = lying(theirs, landing(fits), 1, fits).behind ? Math.min(fits, 0.8) : fits;
            state.ground = Math.round(field + (home.y - field) * near - 2);
            state.land = landing(near);
            state.lying = lying(theirs, state.land, 1, near);
            state.far = {x: W * 0.2, y: Math.max(H * 0.25, TALL * R * 0.46 + H * 0.05)};  // Where the player's own is in the end

            // The land, and what lies in front of it
            const paperOf = (width, height) => paper(stage, width, height), bank = [Math.ceil(W * 0.64), Math.ceil(H * 0.36)];
            const sheets = state.sheets = {sky: paperOf(W, H), far: paperOf(W, H * 0.92), hills: paperOf(W, H * 0.8), wood: paperOf(W, H * 0.5), meadow: paperOf(W, H - field + 8), wisp: paperOf(W * 0.7, 9 * unit), blades: paperOf(W, H * 0.12), left: paperOf(...bank), right: paperOf(...bank)};
            for (let y = 0; y < H; y += 1) {
                const at = clamp((y / H / 0.66) * 8, 0, 7.999), i = Math.floor(at);
                for (let x = 0; x < W; x += 1) sheets.sky.at[y * W + x] = SKY + i + (at - i > stage.dither(x, y) ? 1 : 0);
            }
            const crest = Math.round(H * 0.32), sun = state.sun = Math.round(clamp(Math.min(H * 0.1, R * 0.52), 9, 27));
            state.saddle = ridge(stage, sheets.far, crest, H * 0.27, W / 2, sun);  // The sun is free of the mountains there.
            billows(stage, sheets.far, crest + 4, 9, 11 * unit);
            woods(stage, sheets.hills, Math.round(H * 0.17), H * 0.1, 'hill', 7 * unit, 5);
            billows(stage, sheets.hills, Math.round(H * 0.25), 7, 17 * unit);
            woods(stage, sheets.wood, Math.round(H * 0.15), H * 0.055, 'wood', 13 * unit, 2, 1.1);
            meadow(stage, sheets.meadow, 4);
            // The mist close to us comes from both sides and thins out to the middle, like a curtain.
            const lower = (share) => bank[1] * 0.74 * share ** 1.6;
            billows(stage, sheets.left, bank[1] * 0.35, 6, 15 * unit, (x) => lower(x / bank[0]));
            billows(stage, sheets.right, bank[1] * 0.35, 6, 15 * unit, (x) => lower(1 - x / bank[0]));
            const {wisp, blades} = sheets;
            for (let y = 0; y < wisp.h; y += 1) for (let x = 0; x < wisp.w; x += 1) {
                const [across, down] = [(x / wisp.w) * 2 - 1, (y / wisp.h) * 2 - 1];
                if ((1 - across * across) * (1 - Math.abs(down + 0.3 * wave(x * 0.09, 4))) * 0.8 > stage.dither(x, y)) wisp.put(x, y, down < -0.2 ? 'mistLit' : 'mist');
            }
            for (let x = 0; x < W; x += 1) {
                const high = blades.h * (0.3 + 0.22 * wave(x * 0.06, 9)) + (x % 3 ? random() * blades.h * 0.2 : random() * blades.h * 0.5);
                for (let y = Math.round(blades.h - high); y < blades.h; y += 1) blades.put(x, y, y < blades.h - high + 2 ? 'grassDark' : 'grassDeep');
            }
            // Between the night and the sun lies the blue hour. Without it, the way from blue to rose would be gray.
            const blend = (a, b, k) => a.map((part, i) => part + (b[i] - part) * k), blue = stage.rgb(light ? '#8fc0ee' : '#5f9fd6');
            const four = (set) => { const [a, b, c] = set.map(stage.rgb); return [a, blend(blend(a, b, 0.42), blue, 0.42), b, c]; };
            const shown = ([a, hour, b, c], k) => (k < 0.25 ? blend(a, hour, k * 4) : k < 0.5 ? blend(hour, b, k * 4 - 1) : blend(b, c, k * 2 - 1));
            const [air, land] = [colors.sky.map(four), PARTS.slice(1).map((name) => four(colors[name]))];
            state.dyes = Array.from({length: STEPS + 1}, (_, step) => {
                const k = step / STEPS, sky = air.map((set) => shown(set, k));
                return Uint32Array.from([0, ...land.map((set) => word(shown(set, k))), ...Array.from({length: 9}, (none, i) => word(i % 2 ? blend(sky[i >> 1], sky[(i >> 1) + 1], 0.5) : sky[i >> 1]))]);
            });
            state.air = [0, 0.2, 0.4, 0.5, 0.72].map((k) => `rgb(${blend(shown(air[2], k), shown(air[3], k), 0.6).map(Math.round)})`);  // The further away, the more a balloon has of it.
            state.stars = Array.from({length: Math.round(W * 0.35)}, () => ({x: Math.floor(random() * W), y: Math.floor(random() ** 1.4 * H * 0.5), beat: random() * 9}));

            // In the gap below the two balloons stands the sun, just free of the mountains. For that, these sink a little as the camera flies up.
            state.horizon = field - crest - 3 - H * 0.02;
            state.framed = state.meet + Math.round(sun * 0.25);
            state.sink = clamp((state.framed + sun + 1 - state.horizon - state.saddle) / rise, 0.03, 0.34);
            state.late = -sun - H * 0.035;  // How far above the saddle it is in the end
            const disc = state.disc = stage.canvas(sun * 2 + 1, sun * 2 + 1), pen = stage.context(disc);
            for (let y = -sun; y <= sun; y += 1) for (let x = -sun; x <= sun; x += 1) if (Math.hypot(x, y) < sun + 0.3) stage.dot(x + sun, y + sun, Math.hypot(x, y) > sun - 1.6 ? colors.sunEdge : colors.sun, 1, 1, pen);
            const far = Math.round(Math.min(W * 0.95, H * 1.25));
            state.rays = [rays(stage, far, colors.ray, 0.4, sun), rays(stage, far, colors.ray, 3.1, sun)];
            [state.pool, state.glade] = [1, 1.9].map((size) => oval(stage, Math.round(44 * unit * size), Math.round(8 * unit * size), light ? '#ffe2a8' : '#ff9d4a', 0.8));

            // The ones that wake up on the meadow: where, how large, when, and how high their baskets are when the two meet
            const looks = CLOTHS.map((set, i) => ({paints: paintsOf([set[0], set[1], set[2] || set[0]]), pattern: PATTERNS[i % PATTERNS.length]}));  // 9, and a Poké Ball
            looks.push({paints: paintsOf(['#e8443c', '#f6f8fa', '#20242e']), pattern: 'ball'});
            const free = W / 2 - R * 2 > R * 1.1, taken = [];  // Is there any room beside the two?
            const highest = rise / H;  // Below that, they would still be in the sky when we land.
            state.parade = [[0.13, 0.5, 15, 760, 0.72, 0.16], [0.77, 0.3, 11, 900, 0.36, 0.16], [0.2, 0.1, 9, 1040, Math.min(0.4, highest - 0.2), 0.16], [0.875, 0.6, 15, 1180, 0.66, 0.16], [0.68, 0, 8, 1300, 0.15, 0.6]]
                .filter((it, i) => W > 150 || i < 4).map(([x, deep, r, wake, met, apart], i) => {
                    const size = Math.round(r * unit), off = Math.abs(x - 0.5) * W, out = free ? Math.min(W / 2 - size - 2, Math.max(off * (1 + apart), R * 2 + size + 4)) / off - 1 : 1.8;  // Without room, they go off to the sides.
                    const it = {x: x * W, y: field + 4 + deep * H * 0.05, r: size, apart: out, wake, way: x < 0.5 ? -1 : 1, look: looks[[1, 2, 5, 0, 7][i]], id: `p${i}`};
                    it.high = free ? it.y + rise - Math.min(met, highest) * H : H * 0.2;
                    if (free) taken.push({x: it.x + (it.x - W / 2) * out, y: it.y + rise - it.high - it.r * 1.45, end: {x: -999, y: -999}, r: it.r * 1.55});
                    return it;
                });

            // The ones that drift by, in three depths. Each new one goes where the others leave the most room, when the two meet and at the end.
            state.flock = {far: [], mid: [], near: []};
            let cloths = 0;
            const middle = (H * 0.266) / rise;  // How much of the camera's way the middle ones go
            const crowd = Math.sqrt(W / 295), later = (spot, pace, par) => ({x: spot.x + pace * (LAST - MEET), y: spot.y + rise * par, end: spot});
            const place = (group, count, radius, par, speed, fade, high, deep) => {
                for (let i = 0; i < Math.round(count * crowd); i += 1) {
                    const all = state.flock[group], pace = speed * unit * (0.8 + random() * 0.4), r = Math.max(2, Math.round((radius[0] + random() * (radius[1] - radius[0])) * unit)), own = R * 0.46 + r * 1.2 + 4;
                    const room = (spot) => { const at = later(spot, pace, par); return Math.min(99, ...taken.map((other) => Math.min(Math.hypot(at.x - other.x, at.y - other.y), Math.hypot(spot.x - other.end.x, spot.y - other.end.y)) - other.r - r * 1.5)); };
                    const inside = (x) => x > r * 1.2 && x < W - r * 1.2, behind = (at) => Math.hypot(Math.abs(at.x - W / 2) - R, at.y + r * 0.6 - state.meet + R * 1.24) < R * 0.86 - r * 1.9;
                    const spots = Array.from({length: 60}, () => ({x: random() * W, y: (high + random() * (deep - high)) * H})).filter((spot) => {
                        const at = later(spot, pace, par);
                        // The two in the middle stay free when they meet, and so do the sun and the player's own in the end.
                        if (!inside(spot.x) || !inside(at.x) || Math.abs(at.y) < r + 3 || Math.abs(spot.y) < r + 3) return false;
                        if (!behind(at) && at.y > 0 && at.y < H * 0.93 && Math.abs(at.x - W / 2) < (free ? R * 2 + r + 4 : R)) return false;
                        return spot.y < -r * 2.6 || !((Math.abs(spot.x - state.far.x) < own && spot.y < state.far.y + mine.drop * 0.46 + r * 2) || Math.hypot(spot.x - W / 2, spot.y - state.horizon - state.saddle - state.late) < sun + r * 2.4);
                    });
                    const best = spots.sort((a, b) => room(b) - room(a))[0];
                    if (!best || room(best) < 5 * unit) continue;
                    const late = behind(later(best, pace, par));  // It comes out from behind one of the two when they part.
                    taken.push({...later(best, pace, par), r: r * 1.55});
                    all.push({...best, r, par, fade, speed: pace, beat: random() * 9, wake: best.y > 0 && !late ? 700 + random() * 700 : 0, first: late ? KISS + 300 : 0, look: looks[(cloths = (cloths + 3) % looks.length)], id: `${group}${all.length}`});
                }
            };
            const extra = (group, it) => { state.flock[group].push(it); taken.push({...later(it, it.speed, it.par), r: it.r * 1.2}); };
            extra('near', {x: W * 0.89, y: H * 0.24, r: Math.round(18 * unit), par: 0.86, speed: 1.6 * unit, fade: 0.12, beat: 3, wake: 1500, look: looks[4], id: 'large'});
            const [drifloon, drifblim] = await Promise.all([stage.sprite(425), stage.sprite(426)]);  // Balloons of their own kind
            [drifloon, drifblim].forEach((art, i) => art && free && extra('mid', {x: W * [0.7, 0.075][i], y: H * [0.07, -0.15][i], r: 11 * unit, par: middle, speed: [-4.5, 1][i] * unit, fade: 0.3, beat: i * 2, first: [KISS + 300, 0][i], art: shrunk(stage, art, (18 + i * 5) * unit / art.height, 0.2), id: `drif${i}`}));
            place('mid', 5, [7, 10], middle, 2.4, 0.34, 0.05, 0.36);
            place('mid', 2, [6, 9], middle, 2.4, 0.34, -0.24, -0.14);
            place('far', 13, [3, 5], 0.12, 1.2, 0.52, 0.08, 0.46);
            state.dew = Array.from({length: 18}, () => ({x: (random() * 2 - 1) * R * 0.7, wait: random() * 420, speed: 0.8 + random() * 0.5}));
            state.arts = new Map();
        },

        play(stage, t) { this.scene(stage, t, true); },
        still(stage) { this.scene(stage, END); },
        rest(stage, t) { this.scene(stage, END + t); },

        // All of it at one time. The new Pokémon outside its basket is only drawn while `play` runs.
        scene(stage, t, moving = false) {
            const {W, H, home, state, span, clamp, ease} = stage, {unit, field, rise, colors, sheets, sun} = state, g = stage.fine, fine = stage.cell / 2;
            g.setTransform(fine, 0, 0, fine, 0, 0);  // Everything is measured in cells, but moves in steps of 2 px.
            const camera = keys(t, [LIFT + 60, 0], [KISS - 60, rise], [DIVE, rise], [TOUCH, 0]);
            const step = Math.round(keys(t, [600, 0], [1950, 0.18], [KISS + 200, 0.5], [DIVE, 0.56], [TOUCH + 250, 1]) * STEPS), day = keys(t, [1950, 0], [KISS + 100, 0.85], [TOUCH - 300, 1]);
            // The wind calms down toward the end, and stays that way.
            const calm = clamp(t - CALM, 0, END - CALM), wind = (Math.min(t, CALM) + calm - (0.65 * calm * calm) / (2 * (END - CALM)) + 0.35 * Math.max(0, t - END)) / 1000, flicker = Math.floor(t / 85);
            const lay = (name, x, y) => { if (y < H) g.drawImage(dyed(sheets[name], step, state.dyes[step]), half(x), half(y)); };

            // ---- Sky, sun and mountains
            stage.g.drawImage(dyed(sheets.sky, step, state.dyes[step]), 0, 0);
            const night = 1 - step / STEPS;
            for (const [i, star] of state.stars.entries()) if (night > 0.72 + (i % 9) * 0.03 && Math.sin(wind * 3 + star.beat) > -0.7) stage.dot(star.x, star.y + camera * 0.02, colors.star, 1);
            const ground = state.horizon + camera * state.sink, sunX = Math.round(W / 2), high = state.horizon + state.saddle;
            const sunY = half(ground + state.saddle + keys(t, [SUN, sun + 6], [KISS + 460, state.framed - high - rise * state.sink], [DIVE, state.framed - 2 - high - rise * state.sink], [TOUCH + 250, state.late]));
            if (t > SUN) g.drawImage(state.disc, sunX - sun, sunY - sun);
            lay('far', 0, ground);

            // ---- Balloons far away, light, hills, and more balloons
            const portrait = (one, light, fade) => {
                const key = `${one.id}/${light.day}/${light.glow}/${light.from}`;
                if (!state.arts.has(key)) {
                    const whole = small(stage, one.r, {...one.look, ...light});
                    state.arts.set(key, {...whole, art: stage.tinted(whole.art, state.air[light.day * 4], fade * (0.25 + 0.75 * light.day))});
                }
                return state.arts.get(key);
            };
            const litFor = (x, beat) => {
                const burning = mod(wind * 0.8 + beat, 3.1 + (beat % 1) * 2) < 0.3, side = Math.abs(x - sunX) < W * 0.08 ? 0 : Math.sign(sunX - x);
                return {day: Math.round(day * 4) / 4, glow: day > 0.6 ? (burning ? 0.35 : 0) : burning ? 1 : 0.7, from: day > 0.2 ? [side * 0.7, side ? -0.25 : -0.6] : [0, 0]};
            };
            const hamper = (w, h, color, shade) => { const key = `basket${w}/${h}/${color}/${shade}`; if (!state.arts.has(key)) state.arts.set(key, wicker(stage, w, h, color, shade)); return state.arts.get(key); };
            const tone = (one) => {
                const at = Math.round(day * 4), key = `${one.id}/${at}`;
                if (!state.arts.has(key)) state.arts.set(key, stage.tinted(stage.tinted(one.art, colors.dark, 0.5 - at / 8), state.air[at], one.fade * (at / 4)));
                return state.arts.get(key);
            };
            const drift = (group) => {
                for (const one of state.flock[group]) {
                    const side = one.r * 1.3 + 2, x = mod(one.x + one.speed * (LAST - wind) + side, W + side * 2) - side;
                    const y = one.y + camera * one.par + Math.sin(wind * 0.9 + one.beat) * (1 + one.r * 0.06) + (one.wake ? (1 - ease.out(span(t, one.wake, one.wake + 1800))) * H * 0.62 : 0);
                    if (y < -one.r * 3 || y > H + one.r || t < one.first) continue;
                    if (one.art) { g.drawImage(tone(one), half(x - one.art.width / 2 + Math.sin(wind * 1.4) * 2), half(y - one.art.height / 2)); continue; }
                    const {art, x: ax} = portrait(one, litFor(x, one.beat), one.fade);
                    g.drawImage(art, half(x) - ax, half(y - one.r));
                }
            };
            const beams = keys(t, [SUN + 80, 0], [SUN + 700, 0.7], [DIVE, 0.62], [END, 0.42]);
            if (beams) state.rays.forEach((sheet, i) => {
                g.globalAlpha = beams * (0.62 + (i ? -0.38 : 0.38) * Math.sin(wind * 1.1));
                g.drawImage(sheet, sunX - sheet.width / 2, sunY - sheet.height / 2);
            });
            g.globalAlpha = 1;
            drift('far');
            if (t > SUN) for (let i = 0; i < 5; i += 1) {  // A few birds on their way through the light
                const x = W * 1.02 - mod((wind - 2.7) * 14 * unit, W * 5) + [0, 5, 9, 11, 17][i] * unit, y = H * 0.24 + camera * 0.05 + [0, -4, 3, -8, 6][i] * unit + Math.sin(wind * 2 + i) * 1.5, wings = Math.sin(wind * 13 + i * 1.3) > 0 ? -1 : 1;
                for (const [dx, dy] of [[0, 0], [-1, Math.min(0, wings)], [1, Math.min(0, wings)], [-2, wings], [2, wings]]) stage.dot(x + dx, y + dy, colors.bird, 1, 1, g);
            }
            lay('hills', 0, field - H * 0.19 + camera * 0.26);
            drift('mid');
            lay('wood', 0, field - H * 0.14 + camera * 0.8);
            const mistAt = (x, y, speed) => lay('wisp', mod(x * W - wind * speed * unit, W * 1.8) - W * 0.75, y);
            mistAt(0.9, field - 11 * unit + camera * 0.9, 3);
            mistAt(1.9, field - 8 * unit + camera * 0.9, 4);
            drift('near');
            lay('meadow', 0, field - 4 + camera);
            mistAt(0.2, field - 5 * unit + camera, 5);
            mistAt(1.3, field - 3 * unit + camera, 6);

            // ---- The meadow wakes up: one balloon after the other stands up and leaves.
            if (t < TOUCH) for (const one of state.parade) {
                const up = span(t, one.wake, one.wake + 700), leave = ease.inOut(span(t, one.wake + 850, KISS + 500)) * one.high;
                const [x, y] = [one.x + (one.x - W / 2) * one.apart * (leave / one.high), one.y + camera - leave - Math.max(0, t - KISS - 500) * 0.004];  // The middle stays free.
                if (y > H + one.r * 3 || y < -4 || Math.abs(x - W / 2) > W / 2 + one.r) continue;
                if (leave < 3) { g.globalAlpha = up * 0.55; g.drawImage(state.pool, half(x - state.pool.width / 2), half(one.y + camera - state.pool.height / 2)); g.globalAlpha = 1; }
                if (up === 1) { const {art, x: ax, y: ay} = portrait(one, litFor(x, one.wake / 300), 0.24); g.drawImage(art, half(x) - ax, half(y) - ay); continue; }
                const [bw, bh] = [Math.round(one.r * 0.5), Math.round(one.r * 0.34)];
                const skin = drape(stage, one.r, {...one.look, side: one.way, frame: bh + one.r * 0.34, reach: one.r * 0.5, lean: Math.max(0, 1 - ease.back(span(up, 0.15, 1))), full: 0.3 + 0.7 * smooth(up), glow: up ? 0.75 + 0.25 * Math.sin(up * 8) : 0, gores: one.r > 12 ? 8 : 6});
                g.drawImage(skin.art, half(x) - skin.x, half(y) - skin.y);
                g.drawImage(hamper(bw, bh, '#c98d4c', up ? 0.2 : 0.6), half(x - bw / 2) - 1, half(y - bh));
                if (up) fire(g, x, y - bh - 1, one.r * 0.45, flicker);
            }

            this.heroes(stage, t, {camera, day, sunX, sunY, wind, hamper, flicker, moving, g});

            // ---- Close to us: the mist, which closes below the two as they rise and opens again, and grass
            const open = keys(t, [LIFT + 240, 1], [KISS - 40, 0], [DIVE - 10, 0], [TOUCH - 70, 1]), sway = Math.sin(wind * 0.8) * 1.5;
            if (open < 1) {
                const y = H - sheets.left.h + open * H * 0.24;
                lay('left', -open * W * 0.42 + sway - 2, y);
                lay('right', W - sheets.right.w + open * W * 0.42 + sway + 2, y);
            }
            lay('blades', 0, H - sheets.blades.h + camera * 1.3 + 2);
        },

        // The two balloons of the trade
        heroes(stage, t, {camera, day, sunX, sunY, wind, hamper, flicker, moving, g}) {
            const {W, H, home, state, span, clamp, ease, lerp} = stage, {R, meet, colors, start, far, near} = state;
            const dim = Math.round((1 - day) * 4) / 4, bump = (from, long, high) => Math.sin(span(t, from, from + long) * Math.PI) * high;
            const mon = (who, x, y, look) => { g.save(); g.setTransform(1, 0, 0, 1, 0, 0); stage.pokemon(who, x, y, look); g.restore(); };
            // How far below its balloon a basket hangs. Far away it is closer, as there nobody can be seen in it.
            const hang = (who, scale) => who.drop * scale * lerp(0.45, 1, span(scale, 0.08, 0.24));
            // The mouth of the balloon is at x, and the foot of the basket at `floor`, `swing` beside it. All sizes follow `scale`.
            // `lying` says how a cloth without enough air lies. `rider` draws who is inside.
            const balloon = (who, {x, floor, scale = 1, swing = 0, tilt = 0, lean = 0, lying = null, full = 1, puff = 1, glow = 0, flame = 0, inside = true, rider = null}) => {
                const [w, h, link] = [Math.round(who.bw * scale), Math.round(who.bh * scale), 5 * scale], [ax, ay] = [half(x), half(floor)], rim = -h;
                // Only the balloon holds up the frame with the burner. Without air in it, that sinks onto the rim, and its ropes into the basket.
                const frame = lerp(hang(who, scale) - link, h + 1.5 * scale, smooth(span(lean, 0.25, 0.9))), [top, mouth] = [-Math.round(frame), -Math.round(frame + link)];
                const at = half(swing * scale), plate = Math.round(at * 0.4), shade = dim * 0.5 * (1 - glow * 0.6);
                const brown = stage.mix('#7b4c2e', '#141845', shade), towards = Math.atan2(ay + mouth - R * scale - sunY, sunX - ax);
                const look = {paints: who.paints, pattern: who.pattern, tilt, full, puff, glow, day, from: [Math.cos(towards) * 0.95, Math.sin(towards) * 0.8], sway: wind * 1.6, gores: scale < 0.35 ? 6 : 8};
                const skin = lean > 0 ? drape(stage, R * scale, {...look, ...lying, lean, frame, link}) : cloth(stage, Math.max(3, R * scale), look);
                g.save();
                g.translate(ax, ay);
                g.drawImage(skin.art, -skin.x, (lean > 0 ? 0 : mouth) - skin.y);
                if (scale < 0.18) {  // Far away, only its outline can be seen.
                    stage.dot(-1, mouth, brown, 1, -mouth, g); stage.dot(1, mouth, brown, 1, -mouth, g);
                    stage.dot(-1, -2, '#8a5a38', 3, 2, g);
                } else {
                    for (const way of [-1, 1]) {
                        const [endX, endY] = skin.mouth?.[way > 0 ? 1 : 0] || [way * R * scale * 0.22, -mouth];
                        rope(g, plate + way * 4 * scale, top, endX, -endY, brown);
                        rope(g, at + way * (w / 2 - 1), rim + 1, plate + way * 4 * scale, top, brown);
                        if (scale > 0.5) rope(g, at + way * (w / 2 - 2), rim + 1, plate + way * 4 * scale - way, top, stage.mix('#c08a58', '#141845', shade));
                    }
                    stage.dot(plate - 4 * scale, top, '#3b3f55', Math.round(8 * scale) + 1, Math.max(1, Math.round(2 * scale)), g);
                    if (scale > 0.5) stage.dot(plate - 3, top, '#9aa3c4', 7, 1, g);
                    if (flame > 0.5) fire(g, plate, top - 1, flame * scale, flicker, skin.first);
                    if (scale > 0.5) stage.dot(at - w / 2 + 1, rim - 1, stage.mix('#4a2c1e', '#141845', shade), w - 1, 3, g);  // The far side of the rim
                    const front = () => g.drawImage(hamper(Math.max(4, w), Math.max(3, h), who.color, shade), half(at - w / 2) - 1, rim);
                    if (!inside) front();
                    g.restore(); g.save();
                    rider?.(ax + at, ay + rim);
                    g.translate(ax, ay);
                    if (inside) front();
                }
                g.restore();
            };
            const shadow = (x, y, wide, alpha = 0.4) => { g.globalAlpha = alpha; for (let i = 0; i < 3; i += 1) stage.dot(x - wide + [2, 0, 3][i], y - 1 + i, colors.dark, Math.max(0, Math.round((wide - [2, 0, 3][i]) * 2)), 1, g); g.globalAlpha = 1; };
            // In its basket. The light of the sun lies on the edge that looks at it.
            const riding = (who, x, rim, {flip = false, scale = 1, lean = 0, hop = 0}) => {
                const art = posed(stage, who, flip ? -lean : lean, hop, scale), at = x + who.off * scale * (flip ? 1 : -1), y = rim + Math.min(who.hidden - hop, 3) * scale;
                if (day > 0.5 && scale > 0.6) mon(art, at + Math.sign(sunX - x) * 0.5, y - 0.5, {flip, paint: '#ffe9a8'});
                mon(art, at, y, {flip});
            };
            const hold = keys(t, [KISS + 480, 0], [KISS + 680, 1], [PART - 470, 1], [PART - 380, 0.4], [PART - 60, 0.6], [PART + 240, 0]);  // They lean over to each other.
            const touch = bump(KISS, 480, 2.5), puff = 1 - touch / R, glide = (k) => smooth(k * 0.8) / smooth(0.8);

            // ---- The player's own
            {
                const mine = state.mine, G = home.y + camera;  // The ground, which sinks away under it
                const wake = span(t, 40, 920), lean = 1 - smooth(span(t, 200, 900)), away = keys(t, [PART, 0], [TOUCH + 60, 1]), scale = lerp(1, 0.46, away);
                const swing = keys(t, [LIFT, 0], [2100, -3], [KISS, -2], [KISS + 440, state.swing], [PART - 40, state.swing], [PART + 420, -3], [PART + 900, 0]);
                const mouthX = lerp(lerp(start.basket, W / 2 - R, glide(span(t, LIFT, KISS))) + touch, far.x + Math.sin(wind * 0.4) * 2, away);
                const aloft = lerp(home.y - start.back, meet + mine.drop, glide(span(t, LIFT + 200, KISS))) - keys(t, [LIFT - 40, 0], [LIFT + 420, H * 0.03], [KISS, 0]) + Math.sin(wind * 2.2) * span(t, LIFT, LIFT + 600);
                const floor = t < LIFT - 40 ? home.y - start.back : lerp(aloft - mine.drop, far.y + Math.sin(wind * 0.7), away) + mine.drop * scale;
                const greeting = t > END && mod(t - END, 6500) > 5900 ? 1 : 0;  // From far away, it still says hello now and then.
                const flare = Math.max(greeting, keys(t, [60, 0], [180, 0.6], [500, 1], [LIFT + 500, 1], [KISS - 260, 0.35], [KISS, 0], [PART - 60, 0], [PART + 40, 1], [PART + 700, 0.7], [PART + 1050, 0])), glow = flare * lerp(1, 0.4, day);
                const jump = span(t, HOP, HOP + 360);
                if (t < LIFT + 900) {
                    g.globalAlpha = clamp(0.25 + glow * 0.5) * (1 - span(t, LIFT, LIFT + 700));
                    g.drawImage(state.glade, half(start.basket + 8 - state.glade.width / 2), half(G - state.glade.height / 2));
                    g.globalAlpha = 1;
                    shadow(start.basket, G - start.back + 1, mine.bw / 2 + 2);
                    if (!jump) shadow(start.pokemon, G, stage.mine.w * 0.36);
                }
                const cheer = [HOP + 560, LIFT + 330].reduce((sum, from) => sum + bump(from, 180, 3), 0) + bump(KISS + 260, 200, 5) + bump(PART - 420, 190, 8) + bump(PART - 220, 190, 8);
                balloon(mine, {
                    x: mouthX, floor: floor + (t < LIFT ? bump(HOP + 330, 190, 1.5) : 0), scale, swing, puff, lean, lying: start.lying, full: lerp(0.28, 1, smooth(wake)), glow, inside: jump > 0.6,
                    tilt: Math.sin(wind * 1.7) * 1.5 * span(t, LIFT, KISS) * (1 - away) + Math.sin(span(t, 780, 1280) * Math.PI * 2) * 3 * (1 - span(t, 780, 1280)), flame: flare > 0.02 ? 3 + flare * R * 0.36 : 0,
                    rider: (x, rim) => {
                        if (jump === 1) return riding(mine, x, rim, {flip: t > HOP + 500, scale, lean: hold * mine.h * 0.2, hop: cheer});
                        // First it stands on the meadow, hops once for the one who stays, and then into the basket.
                        const ready = Math.max(0, 1 - Math.abs(t - HOP + 60) / 90) * 0.14, y = lerp(G, G - start.back - 1, jump) - Math.sin(jump * Math.PI) * (mine.bh + 11) - bump(150, 190, 5);
                        return mon(stage.mine, lerp(start.pokemon, start.basket - mine.off, ease.inOut(jump)), y, {scale: lerp(1, mine.fit, jump), high: 1 - ready, wide: 1 + ready * 0.7});
                    },
                });
            }

            // ---- The one that comes: at first only a light over the mountains, far away
            const who = state.theirs, close = glide(span(t, 1200, KISS)), down = span(t, DIVE, TOUCH), sink = smooth(down * 0.86) / smooth(0.86);
            const scale = t < DIVE ? keys(t, [0, 0.07], [1200, 0.12], [KISS - 40, 1]) : lerp(1, near, sink);
            const swing = keys(t, [1400, 0], [2200, 3], [KISS, 2], [KISS + 440, -state.swing], [PART - 40, -state.swing], [PART + 420, 3], [PART + 900, 0]);
            const bounce = Math.abs(Math.sin(span(t, TOUCH, TOUCH + 380) * Math.PI * 2)) * 4 * (1 - span(t, TOUCH, TOUCH + 380));
            const mouthX = lerp(lerp(W * 0.8, W / 2 + R, close) - touch, state.land, smooth(span(t, DIVE, TOUCH - 40)));
            const floor = lerp(lerp(H * 0.24, meet, close) + hang(who, scale) + Math.sin(wind * 2 + 1) * (1 - down) * span(t, 0, 900), state.ground, sink) - bounce;
            const glow = keys(t, [0, 1], [KISS - 260, 0.9], [KISS, 0], [DIVE + 300, 0], [DIVE + 440, 0.5], [DIVE + 620, 0], [TOUCH - 420, 0], [TOUCH - 280, 0.5], [TOUCH - 60, 0]);
            const fall = span(t, TOUCH + 130, END - 60), lean = smooth(span(fall, 0.04, 0.97)), leap = span(t, OUT, OUT + 420);
            if (t > TOUCH - 500) { const k = span(t, TOUCH - 500, TOUCH); shadow(state.land, state.ground + 1, ((who.bw * near) / 2 + 3) * k, 0.4 * k); }
            if (t >= OUT + 260) shadow(home.x, home.y, stage.theirs.w * state.whole * 0.36 * span(t, OUT + 260, OUT + 420));
            balloon(who, {
                x: mouthX, floor, scale, swing, puff, lean, lying: state.lying, full: lerp(1, 0.28, smooth(span(fall, 0, 0.9))), glow, flame: glow > 0.12 ? 3 + Math.min(1, glow * 1.6) * R * 0.28 : 0, inside: t < OUT + 130,
                tilt: Math.sin(wind * 1.6 + 2) * 1.5 * span(t, 1400, KISS) * (1 - down) + bump(TOUCH, 360, 2),
                rider: (x, rim) => {
                    if (t < OUT) return riding(who, x, rim, {scale, lean: -hold * who.h * 0.2, hop: bump(KISS + 440, 200, 5) + bump(PART - 300, 180, 6) + bump(PART + 100, 180, 5)});
                    if (!moving) return undefined;
                    // It climbs out, looks around and hops once: here I am.
                    const from = {x: state.land - who.off * near, y: rim + who.hidden * near}, y = lerp(from.y, home.y, leap) - Math.sin(leap * Math.PI) * (who.bh + 10) - bump(OUT + 570, 180, 4);
                    const press = Math.max(0, 1 - Math.abs(t - OUT - 465) / 70, 0.8 - Math.abs(t - OUT - 790) / 70) * 0.13;
                    return mon(stage.theirs, lerp(from.x, home.x, ease.inOut(leap)), y, {scale: lerp(who.fit * near, state.whole, leap), high: 1 - press, wide: 1 + press * 0.8});
                },
            });

            // ---- Dew falls from the cloth where the two have touched, and grass flies up where the basket lands.
            if (t > KISS && t < KISS + 1500) for (const drop of state.dew) {
                const since = (t - KISS - drop.wait) / 1000, y = meet - R * 0.9 + Math.abs(drop.x) * 0.2 + since * since * 95 * drop.speed;
                if (since > 0 && y < H) stage.dot(W / 2 + drop.x * (1 + since * 0.2), y, since * 9 % 2 < 1 ? '#ffffff' : '#9fd4f7', 1, 2, g);
            }
            for (const [since, x, y, wide] of [[(t - TOUCH) / 1000, state.land, state.ground + 2, who.bw * near * 0.5], [(t - OUT - 420) / 1000, home.x, home.y, stage.theirs.w * state.whole * 0.3]]) if (since > 0 && since < 0.5) for (let i = 0; i < 12; i += 1) {
                const way = (i % 2 ? 1 : -1) * (0.4 + (i % 5) * 0.2), up = (0.6 + (i % 4) * 0.2) * 85 * since - 250 * since * since;
                if (up > 0) stage.dot(x + way * (wide + since * 46), y - up, i % 3 ? '#8fd06a' : '#fff0b8', 1, i % 4 ? 1 : 2, g);
            }
        },
    });
})();
