// Lantern night: the player's Pokémon waves over the rim of a paper flower, which closes, catches
// light and floats up over the river, and hundreds of lanterns follow it. High up they all go dim
// while it touches the lantern of the partner's Pokémon. As the two part, their light runs through
// the whole sky, and the new one sinks to the river stairs, where its lantern opens like a flower.
(() => {
    'use strict';

    // The lanterns are the only warm thing in a blue-green night, or in a jade evening in light mode.
    const NIGHT = {
        sky: ['#03090d', '#05141a', '#082126', '#0c3034', '#124143', '#1b5553'],
        hills: ['#0d3436', '#09272a'],
        far: {wall: '#123236', dark: '#0a2024', post: '#07181b', roof: '#174246', edge: '#3f807a', stone: '#15393c'},
        mid: {wall: '#10292c', dark: '#071a1d', post: '#051316', roof: '#113236', edge: '#357069', stone: '#122f32'},
        near: {wall: '#0c1f22', dark: '#051215', post: '#030c0e', roof: '#0c262a', edge: '#2b5f5a', stone: '#0f282b'},
        window: ['#c8742a', '#ffb347', '#ffe08a'],
        water: ['#1c5250', '#103b3d', '#0a282c', '#061b1f'], glint: '#ffc46b',
        stairs: ['#28494a', '#1d393b', '#13292c', '#437371'], star: ['#5b9691', '#e6f7ea'],
        glow: '#ff9a3d', lamp: '#ffb964', veil: ['#02080b', 0.34],
        shade: '#451a0b', paper: ['#14302f', '#34504b', '#5e796c', '#89a08a', '#b1bfa3', '#d5d8b9', '#f2ecd0'],
    };
    const EVENING = {
        sky: ['#1c6466', '#2f8179', '#569f8d', '#8abf9f', '#c5dbad', '#f7ebb9'],
        hills: ['#74b09a', '#529685'],
        far: {wall: '#548f83', dark: '#3a736c', post: '#2d625d', roof: '#42807a', edge: '#ece7ae', stone: '#649e8e'},
        mid: {wall: '#3c736b', dark: '#245551', post: '#1b4744', roof: '#2c6664', edge: '#cddb9f', stone: '#467e73'},
        near: {wall: '#2b5b56', dark: '#173f3e', post: '#103232', roof: '#1d5051', edge: '#9cc08d', stone: '#30645d'},
        window: ['#ee9440', '#ffc75c', '#fff0ae'],
        water: ['#efe8b4', '#abd2ae', '#6db29f', '#3f8b86'], glint: '#fff2bf',
        stairs: ['#a6c6b3', '#91b5a4', '#6f9b8d', '#d6e5c8'], star: ['#78bba9', '#e9f6db'],
        glow: '#ffad4a', lamp: '#ffd27a', veil: ['#0b3f45', 0.42],
        shade: '#54220f', paper: ['#3c6d66', '#6d9c8e', '#9dc1ae', '#c0d7c0', '#d8e6ce', '#eaf1dd', '#fcf9eb'],
    };
    const PAPER = ['#7a3218', '#b4501f', '#e4782c', '#fb9d45', '#ffc765', '#ffe59b', '#fff8dc'];
    const EMBER = ['#5e2413', '#93401b', '#cb5c22', '#ee8233', '#ffab50', '#ffd684', '#fff3cf'];
    const BRIGHT = [0.42, 0.6, 0.76, 0.94, 1.15, 1.5];  // How far the flame of a small lantern is turned up
    // When each part begins, in milliseconds
    const [CUP, CLOSE, LIT, RISE, TOUCH, PART, LAND, OPEN, END] = [200, 1210, 1560, 1700, 3200, 4260, 5640, 5700, 6950];
    // The outline of a closed lantern from its ring to its top: how wide and how high
    const SHAPE = [[0.6, 0], [0.76, 0.1], [0.89, 0.22], [0.97, 0.36], [1, 0.5], [0.98, 0.64], [0.89, 0.78], [0.7, 0.9], [0.4, 0.97], [0.03, 1]];

    // ---------------- The town ----------------
    // A roof with a hollow curve and corners that point up. x is its middle, y its ridge.
    function roof(pen, x, y, ridge, eave, high, tone) {
        const fill = (color, left, top, width, height = 1) => { pen.fillStyle = color; pen.fillRect(Math.round(left), Math.round(top), Math.round(width), height); };
        const step = eave > 26 ? 4 : 3;
        for (let row = 0; row < high; row += 1) {
            const half = ridge + (eave - ridge) * (row / Math.max(1, high - 1)) ** 1.8;
            fill(tone.roof, x - half, y + row, half * 2);
            for (let at = -eave + 1; at < eave; at += step) fill(tone.dark, x + (at * half) / eave, y + row, 1);
            if (high > 8 && row % 4 === 2) fill(tone.dark, x - half * 0.96, y + row, half * 1.92);
        }
        fill(tone.edge, x - ridge - 1, y - 1, ridge * 2 + 2);
        fill(tone.dark, x - eave - 1, y + high, eave * 2 + 2);
        for (let at = -eave; at < eave; at += 2) fill(tone.edge, x + at, y + high - 1, 1);
        const curl = Math.max(2, Math.round(eave / 9));
        for (const side of [-1, 1]) {
            fill(tone.edge, x + side * (ridge + 1) - (side < 0 ? 1 : 0), y - 2, 2, 2);
            for (let i = 0; i < curl; i += 1) fill(i === curl - 1 ? tone.edge : tone.roof, x + side * (eave + i) - (side < 0 ? 1 : 0), y + high - 1 - Math.round((i * i) / curl), 2, 2);
        }
    }

    // Posts, and paper windows between them, many with light behind
    function storey(pen, left, top, width, high, tone, colors, random, share) {
        const fill = (color, x, y, w, h) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };
        fill(tone.wall, left, top, width, high);
        const count = Math.max(2, Math.round(width / (high > 14 ? 13 : 7))), wide = width / count;
        for (let i = 0; i < count; i += 1) {
            const x = Math.round(left + i * wide) + 2, w = Math.round(wide) - 3, y = top + Math.max(2, Math.round(high * 0.22)), h = Math.max(2, Math.round(high * 0.52));
            const lit = random() < share;
            fill(lit ? colors.window[1] : tone.dark, x, y, w, h);
            if (lit) { fill(colors.window[0], x, y, w, 1); fill(colors.window[2], x + 1, y + h - Math.ceil(h * 0.45), w - 2, Math.ceil(h * 0.45) - 1); }
            if (w > 5) for (let at = x + 2; at < x + w - 1; at += 3) fill(lit ? colors.window[0] : tone.post, at, y, 1, h);
            if (h > 6) fill(lit ? colors.window[0] : tone.post, x, y + Math.round(h * 0.4), w, 1);
        }
        for (let i = 0; i <= count; i += 1) fill(tone.post, left + i * wide - 1, top, high > 14 ? 2 : 1, high);
        fill(tone.dark, left, top, width, high > 10 ? 2 : 1);
        fill(tone.dark, left, top + high - Math.max(1, Math.round(high * 0.14)), width, 1);
    }

    function house(pen, x, base, width, tone, colors, random, floors = 2, share = 0.7) {
        const high = Math.max(6, Math.round(width * 0.34)), skirt = Math.max(3, Math.round(width * 0.13)), top = Math.max(5, Math.round(width * 0.27));
        let y = base;
        for (let floor = 0; floor < floors; floor += 1) {
            const wide = Math.round(width * (1 - floor * 0.08));
            y -= high;
            storey(pen, Math.round(x - wide / 2), y, wide, high, tone, colors, random, share);
            const last = floor === floors - 1, tall = last ? top : skirt;
            y -= tall;
            roof(pen, x, y, wide * (last ? 0.34 : 0.5), wide * 0.6, tall, tone);
            if (width > 30) for (const side of [-1, 1]) {  // Small lanterns under the corners of the roof
                const [at, down] = [Math.round(x + side * wide * 0.55), y + tall + 1];
                pen.fillStyle = tone.post; pen.fillRect(at, down, 1, 2);
                pen.fillStyle = colors.window[0]; pen.fillRect(at - 2, down + 2, 5, 5);
                pen.fillStyle = colors.window[1]; pen.fillRect(at - 1, down + 2, 3, 5);
                pen.fillStyle = colors.window[2]; pen.fillRect(at, down + 4, 1, 2);
            }
            y += last ? 0 : Math.round(skirt * 0.2);
        }
    }

    function stones(pen, left, top, width, high, tone) {
        pen.fillStyle = tone.stone;
        pen.fillRect(left, top, width, high);
        pen.fillStyle = tone.dark;
        for (let row = 0; row < high; row += 4) {
            pen.fillRect(left, top + row + 3, width, 1);
            for (let x = left + ((row >> 2) % 2) * 4; x < left + width; x += 8) pen.fillRect(x, top + row, 1, 3);
        }
        pen.fillStyle = tone.edge;
        pen.fillRect(left, top, width, 1);
    }

    // A long stone bridge with three arches. Together with their reflection they are circles.
    function bridge(pen, x, base, half, tone, colors) {
        const arches = [[0, 0.24, 1], [-0.52, 0.16, 0.66], [0.52, 0.16, 0.66]], rise = Math.round(half * 0.2) + 3;
        for (let at = -Math.round(half); at <= half; at += 1) {
            const deck = Math.round(base - 5 - rise * (1 - (at / half) ** 2));
            let under = base;
            for (const [middle, wide, high] of arches) {
                const far = (at - middle * half) / (wide * half);
                if (Math.abs(far) < 1) under = Math.round(base - Math.sqrt(1 - far * far) * rise * high);
            }
            pen.fillStyle = tone.stone; pen.fillRect(x + at, deck, 1, Math.max(0, under - deck));
            if (under < base) { pen.fillStyle = tone.dark; pen.fillRect(x + at, under - 1, 1, 1); }
            pen.fillStyle = tone.edge; pen.fillRect(x + at, deck, 1, 1);
            pen.fillStyle = tone.post; pen.fillRect(x + at, deck - 4, 1, 1);
            if (at % 5 === 0) pen.fillRect(x + at, deck - 5, 1, 5);
            if (at % 20 === 0) { pen.fillStyle = colors.window[1]; pen.fillRect(x + at - 1, deck - 9, 3, 4); pen.fillStyle = colors.window[2]; pen.fillRect(x + at, deck - 8, 1, 2); }
        }
    }

    // ---------------- Lanterns ----------------
    // How wide the paper is, at a height from 0 (the ring) to 1 (the top)
    function widthAt(share) {
        const i = Math.max(1, SHAPE.findIndex(([, y]) => y >= share));
        const [[r1, y1], [r2, y2]] = [SHAPE[i - 1], SHAPE[i]];
        return r1 + ((r2 - r1) * (share - y1)) / (y2 - y1);
    }

    // One of the hundreds in the sky, painted once: brightest at the foot, where its flame is.
    // The dots of its glow keep their place on the screen while it moves, or they would flicker: `odd` is where they begin.
    function small(stage, wide, high, ramp, bright, glow, odd) {
        const room = wide > 4 ? Math.round(wide * 1.1) : 0, [w, h] = [wide + room * 2, high + room * 2];
        const target = stage.canvas(w, h), pen = stage.context(target);
        const put = (x, y, color, alpha = 1) => { pen.globalAlpha = alpha; pen.fillStyle = color; pen.fillRect(x, y, 1, 1); };
        if (room) for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
            const far = Math.hypot((x + 0.5 - w / 2) / (w / 2), (y + 0.5 - h * 0.54) / (h / 2));
            const reach = bright > 1.4 ? 0.62 : 0.5;
            if (far < reach || (far < reach + 0.34 && (x + y + odd) % 2)) put(x, y, glow, (bright > 1.4 ? 0.28 : 0.2 * Math.min(1, bright ** 2)) * (far > reach + 0.18 ? 0.6 : 1));
        }
        for (let y = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1) {
            const share = 1 - (y + 0.5) / high, half = Math.max(0.5, (widthAt(share) * wide) / 2), across = (x + 0.5 - wide / 2) / half;
            if (Math.abs(across) > 1) continue;
            const rim = wide > 6 && (Math.abs(across) > 1 - 1.1 / half || y === 0 || y === high - 1);
            const line = wide > 10 && (Math.abs(Math.abs(across) - 0.42) < 0.55 / half || y === Math.round(high * 0.36) || y === Math.round(high * 0.68));
            const level = bright * (6.3 - share * 3.4) * (1 - 0.28 * across * across) - (line ? 0.9 : 0);
            put(x + room, y + room, rim ? ramp[1] : ramp[Math.max(1, Math.min(6, Math.floor(level + stage.dither(x, y) - 0.4)))]);
        }
        return Object.assign(target, {room});
    }

    // The two large ones are made of eight sheets of paper on a ring, and stand in space, so that they can
    // open like a flower. `half` is 'back' or 'front': the Pokémon sits between them.
    function paper(stage, {x, y, wide, high, open = 0, cup = 0, chest = 0.3, lit = 1, degrees = 0, tilt = 0.2, tips, cold = 0, most}, half) {
        const {clamp, lerp} = stage, {pixels, scratch, pen, image, w, h, foot} = stage.state.buffer;
        pixels.fill(0);
        const middle = w >> 1;
        const [cos, sin] = [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180)];
        const place = (r, side, up, angle) => {  // From the paper to the picture
            const [c, s] = [Math.cos(angle), Math.sin(angle)];
            const [across, down] = [r * s + side * c, -up + r * c * tilt - side * s * (tilt + 0.5 * open) + high / 2];  // Open sheets turn their face to us.
            return [middle + across * cos - down * sin, foot + across * sin + down * cos - high / 2];
        };
        const put = (px, py, color) => { if (px >= 0 && py >= 0 && px < w && py < h) pixels[py * w + px] = color; };
        const line = ([x1, y1], [x2, y2], color) => {
            const steps = Math.max(1, Math.ceil(Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1))));
            for (let i = 0; i <= steps; i += 1) put(Math.floor(lerp(x1, x2, i / steps)), Math.floor(lerp(y1, y2, i / steps)), color);
        };
        const ring = SHAPE[0][0] * wide + 1;
        const last = SHAPE.length - 1, {warm, plain} = stage.state;
        const rim = SHAPE.findIndex(([, share]) => share >= chest) / last - 0.09;  // Where the cup ends
        for (const turn of half === 'back' ? [4, 3, -3, 2, -2] : [1, -1, 0]) {
            const angle = (turn * Math.PI) / 4, facing = Math.cos(angle), behind = Math.max(0, -facing), before = Math.max(0, facing);
            const mine = clamp(open * 1.7 - 0.7 * (1 - facing) / 2);  // Those in front open first.
            let [r, up] = [SHAPE[0][0] * wide, 0];
            const edges = [];
            let long = 0;
            for (let i = 1; i <= last; i += 1) long += Math.hypot((SHAPE[i][0] - SHAPE[i - 1][0]) * wide, (SHAPE[i][1] - SHAPE[i - 1][1]) * high);
            const shrink = Math.min(0.66, (most - r) / long);
            for (let i = 0; i <= last; i += 1) {
                if (i) {
                    const [dr, dy] = [(SHAPE[i][0] - SHAPE[i - 1][0]) * wide, (SHAPE[i][1] - SHAPE[i - 1][1]) * high], u = i / last;
                    // As a cup, only the upper part of the paper hangs open.
                    const k = lerp(clamp(mine * 1.4 - u * 0.4), clamp((u - rim) * 3), cup), smooth = k * k * (3 - 2 * k);
                    const flat = (lerp(lerp(8, 48, behind), lerp(52, 92, behind), u) * (1 - before) + lerp(-9, 4, u) * before) * Math.PI / 180;
                    const [way, length] = [lerp(Math.atan2(dy, dr), flat, smooth), Math.hypot(dr, dy) * lerp(1, shrink * (1 - 0.35 * before * before), smooth)];
                    r += Math.cos(way) * length;
                    up += Math.sin(way) * length;
                }
                const side = SHAPE[i][0] * wide * 0.4142 * lerp(1, 1.38, mine) * (i === last ? 0.2 : 1);
                edges.push([-1, -0.5, 0, 0.5, 1].map((v) => place(r, v * side, up, angle)));
            }
            for (let i = 0; i < last; i += 1) for (let v = 0; v < 4; v += 1) {
                const corners = [edges[i][v], edges[i][v + 1], edges[i + 1][v + 1], edges[i + 1][v]], u = (i + 0.5) / last;
                const bright = lit * (1.05 - 0.5 * u) * lerp(0.8 + 0.2 * before, 0.96, Math.max(mine, behind)) - (v === 0 || v === 3 ? 0.04 : 0);
                const [top, bottom] = [Math.min(...corners.map((c) => c[1])), Math.max(...corners.map((c) => c[1]))];
                for (let row = Math.max(0, Math.ceil(top - 0.5)); row + 0.5 < bottom && row < h; row += 1) {
                    let [from, to] = [Infinity, -Infinity];
                    for (let c = 0; c < 4; c += 1) {
                        const [[ax, ay], [bx, by]] = [corners[c], corners[(c + 1) % 4]];
                        if ((ay <= row + 0.5) === (by <= row + 0.5)) continue;
                        const at = ax + ((row + 0.5 - ay) / (by - ay)) * (bx - ax);
                        from = Math.min(from, at); to = Math.max(to, at);
                    }
                    for (let column = Math.max(0, Math.round(from)); column < to && column < w; column += 1) {
                        const dot = stage.dither(column, row);
                        const ramp = (u - 0.5) * 2.3 > dot ? tips : cold > dot ? plain : warm;
                        pixels[row * w + column] = ramp[Math.max(0, Math.min(6, Math.floor(bright * 6 + dot - 0.5)))];
                    }
                }
            }
            const seam = half === 'front' && lit > 0.8 && open < 0.2 ? 2 : 1;
            for (let i = 0; i < last; i += 1) {
                for (const v of [0, 4]) line(edges[i][v], edges[i + 1][v], (i > last * 0.6 ? tips : warm)[seam - (Math.abs(turn) === 2 ? 1 : 0)]);
                if (i === 3 || i === 6) for (let v = 0; v < 4; v += 1) line(edges[i][v], edges[i][v + 1], (i > 5 ? tips : warm)[seam + 1]);
            }
        }
        // The ring, in the color of the Pokémon, with a floor
        for (let at = -ring; at <= ring; at += 0.5) {
            const deep = Math.sqrt(1 - (at / ring) ** 2) * ring * (half === 'back' ? -1 : 1);
            const [px, py] = place(deep, at, 0, 0).map(Math.floor);
            if (half === 'back') for (let row = py; row < py - 2 * deep * tilt; row += 1) put(px, row, tips[(row + px) % 3 ? 1 : 2]);
            put(px, py - 1, tips[5]); put(px, py, tips[3]); put(px, py + 1, tips[1]);
        }
        pen.putImageData(image, 0, 0);
        return {image: scratch, left: Math.round(x) - middle, top: Math.round(y) - foot};
    }

    TradeShow.add('lanterns', {
        title: 'Lantern night',
        cell: 3,
        length: 6950,  // END
        rate: 60,

        async load(stage) {
            const {W, H, home, light, random, state, clamp} = stage;
            const colors = state.colors = light ? EVENING : NIGHT;
            const size = state.size = Math.min(H / 240, W / 250);
            const quay = state.quay = home.y - Math.round(13 * size), horizon = state.horizon = quay - Math.round(H * 0.24);
            const climb = state.climb = Math.round(H * 0.56);
            state.friend = await stage.sprite(607);  // Litwick, who lights the lantern

            // The sky, higher than the window: the camera goes up later.
            const over = Math.round(climb * 0.45);
            const pen = stage.context(state.sky = stage.canvas(W, horizon + climb));
            pen.fillStyle = colors.sky[5];
            pen.fillRect(0, 0, W, horizon + climb);
            pen.drawImage(stage.sky(colors.sky.map((color, i) => [(i / 5) ** 0.9, color]), horizon + over), 0, 0);
            for (let i = 0; i < W * 0.6; i += 1) {
                pen.fillStyle = colors.star[i % 6 ? 0 : 1];
                pen.fillRect(Math.floor(random() * W), Math.floor(random() ** 1.6 * H * 0.7), 1, 1);
            }

            // Three rows of houses, each with its own foot on the water, and all of it upside down in the river
            const tier = (paint) => { const target = stage.canvas(W, quay + 2); paint(stage.context(target)); return target; };
            const span = Math.min(W * 0.33, 140 * size);
            const far = tier((g) => {
                for (let row = 0; row < 5; row += 1) {  // The pagoda
                    const [x, wide, y] = [Math.round(W * 0.735), Math.round((22 - row * 2.6) * size), Math.round(horizon - (14 + row * 13) * size)];
                    storey(g, Math.round(x - wide * 0.36), y, Math.round(wide * 0.72), Math.round(9 * size), colors.far, colors, random, 1);
                    roof(g, x, y - Math.round(5 * size), wide * 0.36, wide * 0.72, Math.round(6 * size), colors.far);
                    if (row === 4) { g.fillStyle = colors.far.edge; g.fillRect(x, y - Math.round(13 * size), 1, Math.round(9 * size)); }
                }
                for (let x = -4; x < W + 10;) {
                    const wide = Math.round((17 + random() * 11) * size), two = random() < 0.4;
                    if (Math.abs(x + wide / 2 - W / 2) > span * 0.8) house(g, x + wide / 2, horizon, wide, colors.far, colors, random, two ? 2 : 1, 0.5);
                    x += Math.round(wide * 1.12);
                }
                bridge(g, Math.round(W / 2), horizon + 2, span, colors.far, colors);
            });
            const row = (tone, foot, wide, reach, floors, wall) => tier((g) => {
                for (const side of [-1, 1]) {
                    stones(g, side < 0 ? 0 : Math.round(W - reach), foot - wall, Math.round(reach), wall, tone);
                    for (let at = reach - wide * 0.62, i = 0; at > -wide * 0.4; at -= wide * 1.16, i += 1) house(g, Math.round((side < 0 ? 0 : W) - side * at), foot - wall, wide, tone, colors, random, floors[(i + (side > 0 ? 1 : 0)) % 2], 0.45);
                }
            });
            const midFoot = horizon + Math.round(12 * size), nearFoot = horizon + Math.round(30 * size);
            const mid = row(colors.mid, midFoot, Math.round(46 * size), W * 0.3, [2, 1], Math.round(6 * size));
            const near = row(colors.near, nearFoot, Math.round(78 * size), W * 0.155, [2, 2], Math.round(9 * size));
            // The same houses in the light of all the lanterns: warm edges, everything else only a little
            const change = {edge: 0.6, roof: 0.13, wall: 0.2, stone: 0.2, dark: 0.04, post: 0.02};
            state.tiers = [[far, 'far'], [mid, 'mid'], [near, 'near']].map(([image, name]) => {
                const warm = stage.canvas(W, quay + 2), w = stage.context(warm);
                w.drawImage(image, 0, 0);
                const all = w.getImageData(0, 0, warm.width, warm.height), {data} = all, key = (red, green, blue) => (red << 16) | (green << 8) | blue;
                const swap = new Map(Object.entries(colors[name]).map(([part, color]) => [key(...stage.rgb(color)), stage.rgb(stage.mix(color, part === 'edge' ? colors.lamp : '#c9802f', change[part]))]));
                for (let i = 0; i < data.length; i += 4) { const to = data[i + 3] && swap.get(key(data[i], data[i + 1], data[i + 2])); if (to) data.set(to, i); }
                w.putImageData(all, 0, 0);
                return {image, warm};
            });
            state.hills = tier((g) => colors.hills.forEach((color, i) => {
                g.fillStyle = color;
                for (let x = 0; x < W; x += 1) {
                    const up = (24 - i * 11) * size * (1.2 + 0.7 * Math.sin(x / (47 * size) + 4 + i * 2) + 0.3 * Math.sin(x / (17 * size) + i * 3) + 0.12 * Math.sin(x / (5 * size)));
                    g.fillRect(x, Math.round(horizon - up), 1, quay);
                }
            }));

            const deep = state.deep = quay - horizon;
            state.river = stage.canvas(W, deep);
            const r = stage.context(state.river);
            r.drawImage(stage.sky(colors.water.map((color, i) => [i / 3, color]), deep), 0, 0);
            r.globalAlpha = 0.62;
            [[far, horizon + 2], [mid, midFoot], [near, nearFoot]].forEach(([image, foot]) => { r.setTransform(1, 0, 0, -1, 0, 2 * foot - horizon); r.drawImage(image, 0, 0); });
            state.mirror = stage.canvas(W, deep);
            state.glints = Array.from({length: Math.round(W * deep / 1500)}, () => ({x: random() * W, y: Math.floor(random() ** 0.8 * deep), wide: 2 + random() * 5, beat: random() * 7}));

            state.stairs = stage.canvas(W, H - quay);
            const s = stage.context(state.stairs), [top, body, dark, edge] = colors.stairs;
            const steps = [0, 6, 14, 25, 40, 60, 86, 120].map((y) => Math.round(y * size * 1.1));
            steps.forEach((y, i) => {
                const high = (steps[i + 1] || H) - y;
                for (let down = 0; down < high && y + down < H - quay; down += 1) for (let x = 0; x < W; x += 1) {
                    const away = y + down + deep, joint = ((x - W / 2) / away) * 5 + (i % 2) * 0.5;
                    const gap = down > 0 && Math.abs(joint - Math.round(joint)) * away < 2.5;
                    s.fillStyle = down === 0 ? edge : gap || down >= high - 1 ? dark : down === 1 ? top : (down / high) * 0.8 > stage.dither(x, y + down) ? dark : body;
                    s.fillRect(x, y + down, 1, 1);
                }
            });

            // A stone lantern at the edge of the stairs
            const post = state.post = stage.canvas(15, 32), p = stage.context(post), tone = colors.near;
            const block = (x, y, wide, high) => {
                p.fillStyle = tone.post; p.fillRect(x, y, wide, high);
                p.fillStyle = tone.stone; p.fillRect(x + 1, y, wide - 2, high - 1);
                p.fillStyle = tone.edge; p.fillRect(x + 1, y, wide - 2, 1); p.fillRect(x + 1, y, 1, high - 1);
            };
            [[6, 0, 3, 3], [3, 3, 9, 2], [0, 5, 15, 3], [3, 8, 9, 9], [1, 17, 13, 3], [5, 20, 5, 8], [2, 28, 11, 4]].forEach((part) => block(...part));
            [[4, 9, 7, 7, 0], [5, 10, 5, 6, 1], [6, 12, 3, 3, 2]].forEach(([x, y, wide, high, i]) => { p.fillStyle = colors.window[i]; p.fillRect(x, y, wide, high); });
            p.fillStyle = tone.post; p.fillRect(7, 9, 1, 7);

            // The two large lanterns: as large as their Pokémon needs
            const ramp = (color) => {  // From its dark side to its light. Yellow light on blue paper would be gray, so that gets white light.
                const [red, , blue] = stage.rgb(color), warm = red > blue;
                return ['#2a1030', warm ? '#8a2f2a' : '#3a2a6a', color, ...(warm ? ['#ffb54f', '#ffc765', '#ffe59b', '#fff8dc'] : ['#dfeaff', '#eaf1ff', '#f6f8ff', '#ffffff'])]
                    .map((other, i) => stage.mix(color, other, (warm ? [0.72, 0.5, 0, 0.3, 0.6, 0.85, 0.97] : [0.72, 0.5, 0, 0.22, 0.45, 0.7, 0.92])[i]));
            };
            const packed = (list) => Uint32Array.from(list.map((color) => { const [red, green, blue] = stage.rgb(color); return ((255 << 24) | (blue << 16) | (green << 8) | red) >>> 0; }));
            state.warm = packed(PAPER);
            state.plain = packed(colors.paper);  // Before its light is on
            const cover = (mon) => {
                const parts = stage.rgb(mon.color), gray = (Math.min(...parts) + Math.max(...parts)) / 2, range = Math.max(...parts) - Math.min(...parts);
                // Pale colors look dirty on paper: stronger, or warm if there is hardly any color.
                const strong = parts.map((part) => Math.round(clamp(gray + (part - gray) * (range < 110 ? 1.45 : 1), 0, 255)));
                const tone = range < 58 ? stage.mix(mon.color, '#f7a552', 0.7) : `rgb(${strong.join()})`;
                const wide = Math.max(H * 0.11, mon.w * 0.68 + 3, mon.h * 0.4);
                const high = Math.max(mon.h * 1.2 + 7, wide * 1.9);
                return {mon, wide, high, chest: (0.38 * mon.h) / high, spread: Math.min(W * 0.48, wide * 2.5), tips: packed(ramp(tone)), ramp: ramp(tone)};
            };
            [state.mine, state.theirs] = [cover(stage.mine), cover(stage.theirs)];
            const [widest, highest] = [Math.max(state.mine.wide, state.theirs.wide), Math.max(state.mine.high, state.theirs.high)];
            // Near enough to fill a good part of the window when they meet
            state.close = Math.min(1.35 * Math.max(1, size), (W * 0.8) / (2 * (state.mine.wide + state.theirs.wide)), (H * 0.5) / highest);
            const largest = Math.max(1, state.close), foot = Math.ceil(highest * largest * 1.15) + 10;
            const [w, h] = [Math.ceil(Math.max(widest * 5.6, widest * 2 * largest * 1.3)) + 12, foot + Math.ceil(highest * 0.5) + 10];
            const scratch = stage.canvas(w, h), sketch = scratch.getContext('2d'), image = sketch.createImageData(w, h);
            state.buffer = {w, h, foot, scratch, pen: sketch, image, pixels: new Uint32Array(image.data.buffer)};
            state.halos = new Map();
            state.last = Math.min(state.close, Math.max(0.5, (21 * size) / state.mine.wide), (W * 0.17) / state.mine.wide);  // Its size in the sky at the end

            // Hundreds of others, far to near: share of all, width, height, how much the camera moves them, speed, where they start
            const ramps = [PAPER, EMBER, state.mine.ramp, state.theirs.ramp], mixed = [0, 0, 0, 0, 1, 1, 1, 2, 3];
            const kinds = [[0.36, 2, 3, 0.6, 0.85, horizon], [0.29, 4, 5, 0.66, 0.92, horizon], [0.19, 7, 9, 0.78, 1, horizon], [0.09, 11, 14, 0.9, 1.08, midFoot - 8], [0.045, 17, 22, 1.05, 1.16, nearFoot - 8], [0, 30, 39, 1.5, 1.5, H + 45 * size]];
            const many = Math.min(620, 150 + (W * H) / 400);
            state.others = kinds.map(([part, wide, high, near, speed, from], kind) => {
                const grow = kind < 2 ? 1 : Math.min(1.35, Math.max(0.72, size)), [w, h] = [Math.round(wide * grow), Math.round(high * grow)];
                const looks = ramps.map((ramp) => BRIGHT.map((bright) => (light ? Math.max(0.62, bright) : bright)).map((bright) => [0, 1].map((odd) => small(stage, w, h, ramp, bright, colors.glow, odd))));
                return {near, w, h, from, long: from + climb * near + h, speed: ((from + climb * near + h) / 1.15) * speed, list: Array.from({length: kind === 5 ? 4 : Math.round(many * part)}, (_, i) => {
                    // The near ones come from behind the houses at the sides, and the wind takes them to the middle.
                    const inward = ((i * 0.618 + random() * 0.1) % 1) * [0.5, 0.5, 0.5, 0.27, 0.15, W < 250 ? 0.03 : 0.13][kind], side = i % 2 ? inward : 1 - inward;
                    return {start: side * W, end: kind === 5 ? side * W : ((i * 0.382 + random() * 0.12) % 1) * W, wait: kind === 5 ? (i + 1.32) / 4 : (i + random()) / (many * part), beat: random() * 6.3, sway: 1 + random() * 2, look: looks[mixed[Math.floor(random() * mixed.length)]], shy: random()};
                })};
            });

            // How far they have come, for each picture: they rush, hold their breath, and calm down.
            const pace = [[RISE - 60, 0], [RISE + 500, 1], [TOUCH - 480, 1], [TOUCH - 60, 0.06], [PART - 100, 0.05], [PART + 500, 0.24], [LAND - 200, 0.2], [LAND + 1000, 0.016]];
            state.flow = [0];
            for (let t = 0; t < END; t += 10) {
                const i = pace.findIndex(([at]) => at > t), [a, b] = i < 0 ? [pace.at(-1), pace.at(-1)] : [pace[Math.max(0, i - 1)], pace[i]];
                state.flow.push(state.flow.at(-1) + stage.lerp(a[1], b[1], a === b ? 0 : stage.span(t, a[0], b[0])) / 100);
            }

            // Sparks: when the lantern catches light, when the two touch, and when the new one opens
            state.sparks = Array.from({length: 74}, (_, i) => {
                const [at, kind] = i < 16 ? [LIT - 80 + random() * 420, 'lit'] : i < 50 ? [TOUCH + random() * 260, 'touch'] : [OPEN + 80 + random() * 420, 'open'];
                const angle = random() * Math.PI * 2;
                return {at, kind, angle, far: 8 + random() * 34, life: 600 + random() * 600, spin: random() * 6, color: [state.mine.ramp[4], state.theirs.ramp[4], '#ffe59b'][i % 3]};
            });
        },

        // Where the camera, the light and the two lanterns are. Everything follows from t alone.
        moment(stage, t) {
            const {state, W, H, home, ease, span, lerp} = stage, {climb, size, mine, theirs, close} = state;
            const sway = (beat, wide) => Math.sin(t / 620 + beat) * wide;
            // Soft at both ends and even in between, so that the camera is never fast
            const glide = (k) => (k < 0.3 ? k * k / 0.42 : k > 0.7 ? 1 - (1 - k) ** 2 / 0.42 : (k - 0.15) / 0.7);
            const cam = Math.round(climb * (glide(span(t, RISE + 100, TOUCH - 20)) - glide(span(t, PART + 100, LAND - 10))));
            // `still`: the two are together, bright and in color. `hush`: all the others turn their flames down.
            const still = ease.inOut(span(t, TOUCH - 220, TOUCH + 120)) - ease.inOut(span(t, PART + 120, PART + 620));
            const hush = ease.inOut(span(t, TOUCH - 620, TOUCH)) - ease.inOut(span(t, PART - 60, PART + 420));

            // Where the two are, by the middle of their rings. `there` is where each is when they touch.
            const contact = W / 2 + (mine.wide - theirs.wide) * close;
            const there = (one, side) => ({x: contact + side * (one.wide * close - 0.5), y: H / 2 + (one.high * close) / 2});
            const [left, right] = [there(mine, -1), there(theirs, 1)];
            const bump = Math.sin(span(t, TOUCH, TOUCH + 320) * Math.PI) * 1.6 * size;
            const shine = 1 + 0.3 * still;

            // The own one waves with its body over the rim, later against the paper, and once more as they part.
            const beat = (from, to) => Math.sin(span(t, from, to) * Math.PI);
            const flap = (from, to) => (t > from && t < to ? Math.max(0, Math.sin(((t - from) * Math.PI) / 210)) ** 2 : 0);
            const turned = (turns) => {  // Like a figure of paper: narrow in the middle of a turn
                let [side, thin] = [false, 1];
                for (const [at, to] of turns) if (t > at) { side = t > at + 80 ? to : !to; thin = Math.max(0.28, Math.abs(Math.cos(span(t, at, at + 160) * Math.PI))); }
                return [side, thin];
            };
            const [up, along, away, high] = [glide(span(t, RISE, TOUCH - 20)), ease.inOut(span(t, RISE + 500, TOUCH)), ease.inOut(span(t, PART + 150, LAND + 500)), ease.inOut(span(t, PART + 100, LAND + 200))], aside = ease.inOut(span(t, PART, LAND - 260));
            const wave = beat(CUP + 330, CLOSE - 60), late = beat(PART - 120, PART + 720), answer = flap(OPEN + 620, OPEN + 1040);
            const [look, thin] = turned([[CUP + 60, true], [CLOSE - 260, false], [RISE + 620, true]]);
            const jump = span(t, CUP + 380, CLOSE - 140), fly = flap(RISE + 60, TOUCH - 200) + answer + (t > END ? Math.max(0, Math.sin((t - END) / 1900) - 0.9) * 10 * Math.max(0, Math.sin((t - END) / 130)) : 0);
            const own = {
                ...mine,
                open: 1 - ease.inOut(span(t, CUP, CUP + 380)),
                cup: ease.inOut(span(t, CUP, CUP + 300)) - ease.inOut(span(t, CLOSE, LIT - 20)),
                cold: 1 - span(t, LIT - 200, LIT + 60),
                lit: lerp(0.84, 1, span(t, LIT - 160, LIT + 60)) * shine + 0.25 * beat(LIT - 60, LIT + 300) + 0.16 * answer,
                x: lerp(home.x, left.x, along) - bump + sway(0, 16) * (along - along * along),
                y: t < PART ? lerp(home.y, left.y - climb, up) + cam : left.y,
                scale: lerp(1, close, ease.inOut(span(t, RISE + 200, TOUCH - 300))),
                degrees: 3 * still + sway(0, 3) * (1 - still) * Math.min(1, up * 6),
                flip: look, tilt: Math.sin(t / 74) * 9 * Math.max(wave, late) - 7 * beat(TOUCH + 200, TOUCH + 520),
                hop: Math.abs(Math.sin(jump * Math.PI * 3)) * 8 * (jump > 0 && jump < 1 ? 1 : 0) + fly * 2.5 + 5 * (beat(TOUCH + 560, TOUCH + 800) + beat(PART + 60, PART + 290) + beat(PART + 300, PART + 530)),
                thin: (mine.mon.isBall ? 1 : thin) * (1 - 0.1 * fly), tall: 1 + 0.05 * fly,
            };
            // Afterwards it goes on, up to the others, and stays in the sky.
            own.x = lerp(own.x, W * 0.23, aside) + sway(1, 2) * away;
            own.y = lerp(own.y, H * (0.13 + 0.12 * Math.exp(-Math.max(0, t - END) / 26000)) + own.high * state.last * 0.4, high);
            own.scale = lerp(own.scale, state.last, away);

            const [come, sink] = [glide(span(t, TOUCH - 1420, TOUCH)), ease.inOut(span(t, PART + 60, LAND))], swing = 4 * (sink - sink * sink);
            const drift = flap(TOUCH - 900, TOUCH - 200) + flap(PART + 640, LAND - 100), land = span(t, OPEN + 800, OPEN + 1060);
            const press = 0.08 * beat(OPEN + 1060, OPEN + 1200);
            const other = {
                ...theirs,
                there: come > 0, open: span(t, OPEN, OPEN + 1000), cup: 0, cold: 0,
                lit: shine + 0.2 * beat(LAND, OPEN + 500) + (t > END ? 0.05 * Math.sin((t - END) / 900) : 0),
                x: lerp(lerp(W * 0.86, right.x, come) + bump, home.x, ease.inOut(span(t, PART + 420, LAND - 60))) + sway(2, 7) * swing,
                y: t < PART ? lerp(-0.4 * theirs.high * close, right.y, come) : lerp(right.y - climb, home.y, sink) + cam,
                scale: lerp(close, 1, ease.inOut(span(t, PART + 260, LAND - 100))),
                degrees: -3 * still + sway(2, 4) * swing,
                flip: false, tilt: 7 * beat(TOUCH + 260, TOUCH + 580),
                hop: drift * 2.5 + 5 * beat(TOUCH + 700, TOUCH + 940) + Math.sin(land * Math.PI) * 7,
                thin: 1 - 0.1 * drift + press, tall: 1 + 0.05 * drift - press,
                // Without sprites, the ball that stays in the end is half as large.
                least: theirs.mon.isBall ? 1 - 0.5 * land : 1,
            };
            return {cam, still, hush, contact, own, other};
        },

        // Everything at a time. Only `play` shows the new Pokémon at the end; otherwise the engine does.
        scene(stage, t, alone) {
            const {g, front, state, W, H, home, ease, span, lerp, clamp} = stage;
            const {colors, climb, horizon, quay, deep, size, mine, theirs, close} = state, both = mine.wide + theirs.wide;
            const {cam, still, hush, contact, own, other} = this.moment(stage, t);
            const step = Math.min(t, END) / 10, i = Math.min(state.flow.length - 2, Math.floor(step));
            const flow = lerp(state.flow[i], state.flow[i + 1], step - i) + (Math.max(0, t - END) / 1000) * 0.016;
            const warmth = 0.25 * span(t, LIT - 60, LIT + 200) + 0.75 * ease.inOut(span(t, RISE + 200, TOUCH));
            const beside = Math.min(118 * size, Math.max(mine.spread, theirs.spread) + 24), friend = Math.max(11, home.x - beside);

            g.drawImage(state.sky, 0, Math.round(cam * 0.45) - Math.round(climb * 0.45));
            g.drawImage(state.hills, 0, Math.round(cam * 0.6));

            // A lantern of the hundreds. When the two part, light runs through them from there.
            const mirror = stage.context(state.mirror);
            const water = cam < H - horizon;
            if (water) { mirror.globalAlpha = 1; mirror.drawImage(state.river, 0, 0); }
            const ring = (t - PART + 60) * 0.42 * size;
            const room = ease.inOut(span(t, TOUCH - 900, TOUCH - 60)) - ease.inOut(span(t, PART + 200, PART + 1100)), [wideRoom, highRoom] = [both * close * 1.05, H * 0.34];
            const fly = (kind, to) => {
                const {near, w, h, from, long, speed, list} = state.others[kind];
                for (const one of list) {
                    const way = flow * speed - one.wait * long;
                    if (way < 0) continue;
                    const gone = way % long, k = clamp(gone / (H * 0.5));
                    let x = lerp(one.start, one.end, k * k * (3 - 2 * k)) + Math.sin(t / 1300 + one.beat) * one.sway;
                    const y = from - gone + cam * near;
                    if (room > 0) {  // They make room for the two.
                        const away = Math.hypot((x - W / 2) / wideRoom, (y - H / 2) / highRoom);
                        if (away < 2.4) x += (x < W / 2 ? -1 : 1) * (0.95 - away * 0.4) * wideRoom * room;
                    }
                    if (t > PART + 300 && kind > 2) {  // And for the one that stays in the sky.
                        const near = Math.hypot((x - own.x) / (own.wide * own.scale * 2), (y - h / 2 - own.y + (own.high * own.scale) / 2) / (own.high * own.scale));
                        if (near < 1) x += (x < own.x ? -1 : 1) * (1 - near) * own.wide * own.scale * 1.6 * span(t, PART + 300, LAND);
                    }
                    if (y < -h || y - h > H + 4) continue;
                    const flicker = Math.sin(t / 310 + one.beat * 5) + Math.sin(t / 470 + one.beat);
                    const passed = ring > 0 && t < PART + 1300 ? ring - Math.hypot(x - contact, y - H / 2) : 0;
                    const lit = passed > 0 && passed < 70 * size;
                    // Each turns its flame down at its own time, and up again when the light comes by.
                    const low = passed > 0 ? 0 : (hush > 0.15 + one.shy * 0.35 ? 1 : 0) + (hush > 0.55 + one.shy * 0.35 ? 1 : 0);
                    const usual = flicker > 1.2 ? 4 : flicker < -1.1 && kind < 5 ? 2 : 3;
                    const looks = one.look[lit ? 5 : passed > 0 && t < PART + 500 + one.wait * 700 ? 4 : low > 1 ? Number(flicker > 1.2) : usual - low];
                    const [left, top] = [Math.round(x - looks[0].width / 2), Math.round(y - h - looks[0].room - (lit ? Math.sin((passed / 70 / size) * Math.PI) * 3 : 0))];
                    to.drawImage(looks[(left + top) & 1], left, top);
                    const down = (horizon + cam - y + h / 2) * 0.5;
                    if (water && kind && down > 0 && down < deep) {
                        mirror.globalAlpha = 0.8 - 0.3 * low;
                        for (let i = 0; i < Math.min(4, h / 4); i += 1) {
                            mirror.fillStyle = PAPER[i ? 3 : 4];
                            mirror.fillRect(Math.round(x - w / 2 + i / 2), Math.round(down / 2) * 2 + i * 2, Math.max(1, w - i), 1);
                        }
                    }
                }
            };
            const town = (i) => {
                const {image, warm} = state.tiers[i];
                g.drawImage(image, 0, cam);
                g.globalAlpha = warmth;
                g.drawImage(warm, 0, cam);
                g.globalAlpha = 1;
            };
            fly(0, g); fly(1, g); fly(2, g); town(0); fly(3, g); town(1); fly(4, g); town(2);

            if (water) {
                // The large ones lie in the water as well, as long as they are above it.
                for (const one of [own, other]) {
                    const down = (horizon + cam - one.y + (one.high * one.scale) / 2) * 0.5 + deep * 0.35, tall = one.high * one.scale * 0.6;
                    if ((one === other && !other.there) || down < 0) continue;
                    for (let y = 0; y < deep; y += 1) {
                        const near = 1 - Math.abs(y - down) / tall;
                        if (near <= 0 || (y + Math.floor(t / 420)) % 3 === 0) continue;  // A path of light, broken by the waves
                        const half = one.wide * one.scale * Math.min(1, near * 5) * (0.5 + 0.16 * Math.sin(y * 2.1 + t / 200) + 0.14 * Math.sin(y * 0.9 - t / 330));
                        mirror.globalAlpha = 0.8 * clamp(one.lit - 0.35) * (1 - one.cold);
                        mirror.fillStyle = PAPER[near > 0.6 ? 4 : 3];
                        mirror.fillRect(Math.round(one.x - half), y, Math.round(half * 2), 1);
                    }
                }
                for (const {x, y, wide, beat} of state.glints) if (Math.sin(t / 420 + beat) > 0.62) {
                    mirror.globalAlpha = 0.4 + 0.4 * warmth;
                    mirror.fillStyle = colors.glint;
                    mirror.fillRect(Math.round(x), y, Math.round(wide * (0.5 + y / deep)), 1);
                }
                for (let y = 0; y < deep; y += 1) {  // Long, slow waves, wider the nearer they are
                    const wave = Math.round((Math.sin(y * 0.62 - t / 420) + Math.sin(y * 0.23 + t / 560)) * (0.2 + (y / deep) * 0.75));
                    g.drawImage(state.mirror, 0, y, W, 1, wave, horizon + cam + y, W, 1);
                    if (wave) g.drawImage(state.mirror, wave > 0 ? 0 : W + wave, y, Math.abs(wave), 1, wave > 0 ? 0 : W + wave, horizon + cam + y, Math.abs(wave), 1);
                }
                g.drawImage(state.stairs, 0, quay + cam);
                g.drawImage(state.post, Math.round(Math.min(W - 13, home.x + beside - 6)), home.y + 3 - 32 + cam);
            }
            g.globalAlpha = colors.veil[1] * hush;  // The night leans in, and leaves the two their light.
            g.fillStyle = colors.veil[0];
            g.fillRect(0, 0, W, H);
            g.globalAlpha = 1;
            fly(5, front);
            Object.assign(front, {globalCompositeOperation: 'source-atop', globalAlpha: colors.veil[1] * hush, fillStyle: colors.veil[0]});
            front.fillRect(0, 0, W, H);
            Object.assign(front, {globalCompositeOperation: 'source-over', globalAlpha: 1});

            // The light of a lantern on the stairs, on the paper around it and in the air
            const halo = (radius) => {
                const r = Math.max(8, Math.round(radius / 8) * 8);
                if (!state.halos.has(r)) {
                    const target = stage.canvas(r * 2, r * 2), pen = stage.context(target);
                    pen.fillStyle = colors.glow;
                    for (let y = 0; y < r * 2; y += 1) for (let x = 0; x < r * 2; x += 1) {
                        const near = 1 - Math.hypot(x - r + 0.5, y - r + 0.5) / r, ring = Math.floor(near * 5 + stage.dither(x, y) * 0.5);
                        if (near > 0 && ring > 0) { pen.globalAlpha = Math.min(1, ring * 0.17); pen.fillRect(x, y, 1, 1); }
                    }
                    state.halos.set(r, target);
                }
                return state.halos.get(r);
            };
            const draw = (one, arrives) => {
                const [wide, tall] = [one.wide * one.scale, one.high * one.scale], over = quay + cam < H ? clamp(1 - (home.y + cam - one.y) / (60 * size)) : 0;
                const [glow, bright] = [halo(wide * 2.3), clamp(one.lit - 0.45) * (1 - one.cold)];
                if (over > 0) {  // On the ground it is a flat pool.
                    const pool = halo(one.wide * (2.1 + one.open));
                    g.globalAlpha = 0.75 * bright * over;
                    g.drawImage(pool, 0, 0, pool.width, pool.height, Math.round(home.x - pool.width / 2), Math.round(home.y + cam - pool.height * 0.14), pool.width, Math.round(pool.height * 0.3));
                }
                g.globalAlpha = 0.42 * bright;
                g.drawImage(glow, Math.round(one.x - glow.width / 2), Math.round(one.y - tall * 0.5 - glow.height / 2));
                g.globalAlpha = 1;
                const press = arrives ? Math.sin(span(t, LAND - 60, LAND + 190) * Math.PI) * 0.1 : Math.sin(span(t, RISE - 170, RISE + 60) * Math.PI) * 0.09 - Math.sin(span(t, RISE + 60, RISE + 420) * Math.PI) * 0.06;
                const view = {...one, wide: wide * (1 + press * 0.7), high: tall * (1 - press), tilt: lerp(0.06, 0.2, over), most: Math.min(W * 0.48, 200)};
                if (over < 0.9) for (const [side, phase] of [[-0.7, 0], [0, 2], [0.7, 4]]) {  // Ribbons, which show how it moves
                    const long = tall * (side ? 0.26 : 0.36) * (1 - over);
                    for (let i = 0; i < long; i += 1) stage.dot(one.x + side * wide * 0.45 + Math.sin(i * 0.22 - t / 170 + phase) * i * 0.13, one.y + 1 + i, one.ramp[i > long * 0.7 ? 2 : (i >> 2) % 2 ? 3 : 4], i < long * 0.8 ? 2 : 1, 1);
                }
                const back = paper(stage, view, 'back');
                g.drawImage(back.image, back.left, back.top);
                const shown = clamp(Math.max(one.open * 1.6, one.cup * 2, one.cold * 2, still * 1.25)), {mon} = one;
                if (!alone || !arrives) {
                    stage.pokemon(mon, Math.round(one.x) + Math.sin((one.degrees * Math.PI) / 180) * tall * 0.4, one.y - tall * 0.07 * (1 - one.open) - one.hop * Math.max(1, size) * one.scale, {
                        scale: one.scale * (one.least || 1), flip: one.flip, degrees: Math.round(one.degrees + one.tilt), wide: one.thin, high: one.tall,
                        paint: shown < 0.97 ? colors.shade : '', amount: (mon.isBall ? 0.68 : 0.9) * (1 - shown),
                    });
                }
                const cover = paper(stage, view, 'front');
                front.globalAlpha = lerp(lerp(0.32, 0.16, still), 1, clamp(Math.max((one.open - 0.45) * 2.2, one.cup * 2, one.cold * 1.5)));
                front.drawImage(cover.image, cover.left, cover.top);
                front.globalAlpha = 1;
            };
            // Where the two touch, and where the new one lands, light goes out from it.
            const meet = halo(44 * size);
            g.globalAlpha = 0.9 * still;
            g.drawImage(meet, Math.round(contact - meet.width / 2), Math.round(H / 2 - meet.height / 2));
            const out = span(t, LAND - 30, LAND + 620);
            if (out > 0 && out < 1) for (let i = 0; i < 90; i += 1) {
                g.globalAlpha = 0.7 * (1 - out);
                const far = theirs.wide * 0.7 + ease.out(out) * 90 * size;
                stage.dot(home.x + Math.cos(i / 14.3) * far, home.y + 2 + Math.sin(i / 14.3) * far * 0.17, colors.glint, 2, 1);
            }
            g.globalAlpha = 1;
            draw(own, false);
            if (other.there) draw(other, true);
            if (state.friend && cam < H * 0.4) {
                const wave = Math.sin(span(t, LIT - 330, LIT - 30) * Math.PI) * 4 + (Math.sin(t / 700) > 0.3 ? 0.5 : 0);
                stage.pokemon(state.friend, friend, home.y + 1 + cam - wave);
            }

            const jump = span(t, LIT - 300, LIT - 40);  // The spark that lights it
            if (jump > 0 && jump < 1) for (let i = 0; i < 5; i += 1) {
                const k = Math.max(0, jump - i * 0.07);
                stage.dot(lerp(friend, home.x, k), home.y - 22 - Math.sin(k * Math.PI) * 26 * size + k * 14, PAPER[6 - i], i < 2 ? 3 : i < 4 ? 2 : 1, i < 2 ? 3 : i < 4 ? 2 : 1, front);
            }
            for (const {at, kind, angle, far, life, spin, color} of state.sparks) {
                const age = (t - at) / life;
                if (age <= 0 || age >= 1) continue;
                const out = 0.4 + 0.6 * ease.out(age), middle = kind === 'lit' ? [own.x, own.y - 4] : kind === 'touch' ? [contact, H / 2 - 4] : [home.x, home.y - 6];
                const [wide, tall] = kind === 'touch' ? [far * 0.7 * size, 5] : kind === 'open' ? [theirs.spread * (0.6 + far / 90), 3 + far * 0.2] : [far * 1.8, far * 0.3];
                stage.dot(middle[0] + Math.cos(angle) * wide * out + Math.sin(age * 7 + spin) * 2, middle[1] + Math.sin(angle) * tall * out - age * (kind === 'touch' ? 76 : 34) * size * age, age < 0.2 ? '#fff8dc' : color, age < 0.5 && far > 20 ? 2 : 1, age < 0.5 && far > 20 ? 2 : 1, front);
            }
        },

        play(stage, t) { this.scene(stage, t, false); },
        still(stage) { this.scene(stage, END, true); },
        rest(stage, t) { this.scene(stage, END + t, true); },
    });
})();
