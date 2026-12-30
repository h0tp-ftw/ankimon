// Two ferries: the player's Pokémon jumps from a pier onto the back of a Lapras, waves to the lamp on
// the pier, and sails out to sea. At the lighthouse the one of the partner comes on a second Lapras. They
// stop bow to bow while the lamp turns to them, greet, and the two Lapras touch noses. Then they pass: the
// own one sails on to the islands, and the new one comes to the pier. Sunset in dark mode, morning in light mode.
(() => {
    'use strict';

    const DUSK = {
        sky: [[0, '#17123c'], [0.22, '#33205f'], [0.45, '#6d2f7b'], [0.66, '#b9477a'], [0.83, '#ee7560'], [0.94, '#ffab5e'], [1, '#ffd07a']],
        sun: '#fff3c0', edge: '#ffd873', halo: '#ffc069', glow: '#f98a62', path: ['#fff0b4', '#ffcf73', '#ff9f63'],
        cloud: {lit: '#ffa36b', body: '#a8487c', top: '#5f2f74'}, streak: '#ffbb74',
        far: '#6b3473', town: '#43235a', window: '#ffe08a',
        sea: ['#e98a62', '#b5587a', '#713e86', '#443077', '#2a2461', '#191947'], deep: ['#c86a6c', '#8d4378', '#53317a', '#322765', '#1f1c50', '#11123a'],
        crest: ['#ffe2a0', '#ffb184', '#d684a4', '#9b74bd', '#7d72c4', '#6a68bd'], foam: '#f6e6ff',
        bright: ['#ffe9b4', '#ffdca0', '#ffcb90', '#fab988', '#efa687', '#de9489'], shade: ['#ffd595', '#fbbd88', '#e79f82', '#c98583', '#a96f88', '#8b5f8c'],
        wood: ['#c98660', '#955848', '#6a3c42', '#40243a', '#1d1027'], iron: ['#8b7ba6', '#4a3d66', '#1d1530'],
        tower: ['#fff0dc', '#dcbcc4', '#9d7da0'], band: ['#ff6a5c', '#c93a55', '#82264f'], rock: ['#a8738a', '#6e4a74', '#432f5b', '#241a3c'],
        line: '#1c1230', beam: '#ffeeb0', glare: '#ffeeb0', core: '#fffbe2', rim: '#ffe6bd', gull: ['#fff2e4', '#a98fb0', '#4a3d66', '#ffa040'], lamp: '#ffe08a',
    };
    const MORNING = {
        sky: [[0, '#4a9fe6'], [0.3, '#77bff2'], [0.56, '#aedef6'], [0.76, '#e2f1ea'], [0.9, '#ffeec4'], [1, '#ffe2a2']],
        sun: '#ffffff', edge: '#fff4bd', halo: '#fffbe0', glow: '#fff0c0', path: ['#ffffff', '#fff8d2', '#fff0b0'],
        cloud: {lit: '#ffdcb4', body: '#f4f3f4', top: '#ffffff'}, streak: '#ffffff',
        far: '#8fc3cf', town: '#5f9fae', window: '#fff6cf',
        sea: ['#a9e4de', '#6fd1d6', '#3dbacb', '#219fc0', '#1784b2', '#116b9e'], deep: ['#8ad8d8', '#50c1cd', '#2aa6c1', '#168ab2', '#0f709f', '#0b588a'],
        crest: ['#ffffff', '#eafcf6', '#c5f3ef', '#97e4e8', '#79d6e4', '#66c9de'], foam: '#ffffff',
        bright: ['#fffff4', '#fffbe0', '#fff8d2', '#fff5c6', '#fdf0ba', '#f8e9b0'], shade: ['#f4f7d8', '#e4f3cf', '#cdeccb', '#b6e4c9', '#a2dbc8', '#90d1c6'],
        wood: ['#f0c78c', '#cf9a63', '#a87247', '#744a35', '#40271f'], iron: ['#9fb2c4', '#55687e', '#26323f'],
        tower: ['#ffffff', '#e6ebee', '#afc3d0'], band: ['#ff7a62', '#e04a45', '#a93342'], rock: ['#d6c5ae', '#a3937f', '#73695f', '#3d3a3b'],
        line: '#2b3440', beam: '#fffbd6', glare: '#ffd975', core: '#ffffff', rim: '#fffdf0', gull: ['#ffffff', '#a3bccd', '#55687e', '#ff9a3c'], lamp: '#fff0b0',
    };

    // When each part begins, in milliseconds. The camera only moves from OUT to MEET and from BACK to HOME.
    const [HOP, LEAP, ABOARD, SAIL, OUT, MEET, PART, BACK, HOME, THUD, LENGTH] = [120, 470, 830, 930, 1180, 2750, 3750, 3900, 5500, 5950, 6500];
    const TOUCH = 3350;       // The lamp looks at us, and right after it the two Lapras touch noses.
    const SOFT = 460;         // The camera needs this long to start, and to stop.
    const FASTEST = 700;      // No part of the picture moves faster than this, in px of the window in a second.
    const FERRY = {wide: 68, high: 66, waterline: 55, deck: 34, seat: 46};  // The picture of a ferry, whose bow is on its left
    const APART = 66;         // From the middle of one ferry to the middle of the other when they meet, in its pixels
    const NOD = [9, 7];       // How far the necks of the two reach forward then
    const ROCK = 0.34;        // How far away the lighthouse is: 0 is the horizon, 1 is the pier.
    const BUOY = 0.72;

    const pick = (stage, list, k) => {  // The color at k, from 0 to 1, of a row of colors that go over into each other
        const at = stage.clamp(k, 0, 0.999) * (list.length - 1), i = Math.floor(at);
        return stage.mix(list[i], list[i + 1], at - i);
    };
    const swell = (k) => k * k * (3 - 2 * k);
    const arc = (k) => (k <= 0 || k >= 1 ? 0 : 4 * k * (1 - k));  // Up and down again
    // The way of something whose speed grows evenly from 0 to 1 between two times
    const ramp = (t, from, to) => (t <= from ? 0 : t < to ? (t - from) ** 2 / (2 * (to - from)) : t - (from + to) / 2);
    // From 0 to 1 at an even speed, with a soft start and a soft stop
    const glide = (t, from, to, soft) => (ramp(t, from, from + soft) - ramp(t, to - soft, to)) / (to - from - soft);

    // The pixels of a canvas as numbers, 0 where it is empty, and back again
    function pixelsOf(stage, image) {
        const {data} = stage.context(image).getImageData(0, 0, image.width, image.height), pixels = new Uint32Array(data.buffer);
        for (let i = 0; i < pixels.length; i += 1) if (pixels[i] >>> 24 < 90) pixels[i] = 0;
        return {wide: image.width, high: image.height, pixels};
    }
    function pictureOf(stage, {wide, high, pixels}) {
        const image = stage.canvas(wide, high), pen = stage.context(image), data = pen.createImageData(wide, high);
        new Uint32Array(data.data.buffer).set(pixels);
        pen.putImageData(data, 0, 0);
        return image;
    }
    const number = (stage, color, alpha = 255) => { const [r, g, b] = stage.rgb(color); return ((alpha << 24) | (b << 16) | (g << 8) | r) >>> 0; };

    // ---------------- What stays the same, painted once ----------------
    // One row of waves: pointed crests of different heights over a body that gets darker. Their sides towards the
    // sun are light. There is a second one as it looks in the beam. It is one period longer than the window,
    // so it can run on forever.
    function waveRow(stage, colors, y, share, depth) {
        const {W, random, canvas, context, dither} = stage;
        const near = Math.min(1.45, share), k = Math.min(1, near / 1.45);
        const amplitude = Math.round(1 + near * 4.4), length = Math.round(8 + near * 25), count = Math.max(5, Math.ceil((W * 0.7) / length));
        const period = length * count, peaks = Array.from({length: count}, () => 0.3 + random() * 0.7), tops = [], strokes = [];
        for (let x = 0; x < period; x += 1) {
            const i = Math.floor(x / length), u = (x % length) / length;
            const up = u < 0.62 ? peaks[i] * (1 - u / 0.62) ** 2.1 : peaks[(i + 1) % count] * ((u - 0.62) / 0.38) ** 2.1;
            tops[x] = Math.round(amplitude * (1 - up));
        }
        for (let n = 0; n < period / (6 + near * 6); n += 1) strokes.push([Math.floor(random() * period), Math.round(2 + random() * (2 + near * 9)), 3 + Math.floor(random() * Math.max(1, depth - 3))]);
        const [crest, body, deep, bright, shade] = [colors.crest, colors.sea, colors.deep, colors.bright, colors.shade].map((list) => pick(stage, list, k ** 0.75));
        const paintRow = ([top, high, middle, low, foam]) => {
            const one = canvas(period, amplitude + depth), pen = context(one), dot = (x, down, color) => stage.dot(x, down, color, 1, 1, pen);
            for (let x = 0; x < period; x += 1) {
                const u = (x % length) / length, up = 1 - tops[x] / amplitude, sunny = u > 0.62;
                for (let under = 0; tops[x] + under < one.height; under += 1) {
                    const dark = Math.min(1, under / Math.max(4, depth * 0.95));
                    let color = dark > dither(x, tops[x] + under) + 0.12 ? low : middle;
                    if (under === 0) color = up > 0.1 || u < 0.3 || sunny ? top : high;
                    else if (under <= (sunny ? 1 + up * amplitude * 0.75 : up * 1.6) && near > 0.25) color = high;
                    dot(x, tops[x] + under, color);
                }
                if (near > 0.5 && up > 0.6) for (let under = 0; under < (up > 0.8 ? 2 : 1); under += 1) dot(x, tops[x] + under, foam);
            }
            for (const [from, long, under] of strokes) for (let i = 0; i < long; i += 1) dot((from + i) % period, tops[(from + i) % period] + under, high);
            const strip = canvas(W + period, one.height), all = context(strip);
            for (let x = 0; x < strip.width; x += period) all.drawImage(one, x, 0);
            return strip;
        };
        return {
            y, share, near, amplitude, period, tops, off: 0, now: y,
            strip: paintRow([crest, stage.mix(body, crest, 0.42), body, deep, colors.foam]),
            bright: pixelsOf(stage, paintRow([colors.core, stage.mix(bright, colors.core, 0.5), bright, shade, colors.core])),
            surface(x) { return this.now - amplitude + tops[(((x + this.off) % period) + period) % period]; },
        };
    }

    // Round heaps on a flat foot, a dark one behind and a lighter one in front. At sunset the light
    // comes from below, in the morning from above.
    function cloud(stage, pen, x, y, wide, high, {lit, body, top}) {
        const {random, dither} = stage;
        for (const front of [0, 1]) {
            const heaps = [], [from, long, tall] = front ? [wide * 0.1, wide * 0.72, high * 0.6] : [wide * 0.12, wide * 0.8, high];
            for (let i = 0; i < 4 + wide / 7; i += 1) {
                const at = random();
                heaps.push([from + at * long, (0.35 + random() * 0.65) * tall * (1 - Math.abs(at - 0.45) * 1.25)]);
            }
            for (let across = -high; across < wide + high; across += 1) {
                let up = front || across < wide * 0.1 || across > wide * 0.9 ? 0 : 1 + Math.round(2 * Math.sin((across / wide) * Math.PI));
                for (const [middle, size] of heaps) if (Math.abs(across - middle) < size * 1.25) up = Math.max(up, size * Math.sqrt(1 - ((across - middle) / (size * 1.25)) ** 2));
                up = Math.round(up);
                for (let down = 0; down < up; down += 1) {
                    const share = (down + 0.5) / tall + (dither(across, down) - 0.5) * 0.34;
                    pen.fillStyle = front ? (share < 0.34 ? lit : share < 0.95 ? body : top) : share < 0.14 ? lit : share < 0.36 ? body : top;
                    pen.fillRect(Math.round(x + across), y - down, 1, 1);
                }
            }
        }
    }

    function paintSky(stage, colors, horizon, wide) {
        const {W, H, light, random, dither} = stage;
        const sky = stage.sky(colors.sky, horizon + 4, wide), pen = stage.context(sky);
        if (!light) for (let i = 0; i < W * 0.5; i += 1) stage.dot(random() * wide, random() ** 2 * horizon * 0.5, i % 4 ? '#8a75b8' : '#f3e6ff', 1, 1, pen);
        const radius = Math.round(H * 0.078), [x, y] = [Math.round(W * 0.215), horizon - Math.round(radius * 0.5)];
        for (let dy = -radius * 4; y + dy < horizon + 4; dy += 1) for (let dx = -radius * 6; dx <= radius * 6; dx += 1) {
            const share = 1 - Math.hypot(dx * 0.72, dy) / (radius * 3.4);  // Light around the sun
            if (share * 1.25 > dither(x + dx, y + dy)) stage.dot(x + dx, y + dy, share * 1.9 - 0.75 > dither(x + dx + 2, y + dy + 1) ? colors.halo : colors.glow, 1, 1, pen);
        }
        // Land, far away
        for (let across = Math.round(wide * 0.66); across < wide; across += 1) {
            const up = Math.round(horizon * 0.055 * (Math.sin((across / wide - 0.66) * 9.2) + 0.35 * Math.sin(across * 0.21) + 0.2 * Math.sin(across * 0.53)));
            if (up > 0) stage.dot(across, horizon + 1 - up, colors.far, 1, up, pen);
        }
        return sky;
    }

    // Thin clouds above the horizon, in front of the sun
    function paintStreaks(stage, colors, horizon, wide) {
        const {W, random} = stage, streaks = stage.canvas(wide, horizon), pen = stage.context(streaks);
        for (let i = 0; i < 9; i += 1) {
            const [from, long, up] = [random() * wide * 1.1 - 20, 14 + random() * W * 0.16, 3 + Math.floor((i / 9) * horizon * 0.34)], color = i % 3 ? colors.streak : colors.cloud.body;
            stage.dot(from, horizon - up, color, Math.round(long), 1, pen);
            stage.dot(from + long * 0.2, horizon - up - 1, color, Math.round(long * 0.5), 1, pen);
        }
        return streaks;
    }

    function paintSun(stage, colors) {
        const radius = Math.round(stage.H * 0.078), sun = stage.canvas(radius * 2 + 1, radius * 2 + 1), pen = stage.context(sun);
        for (let y = -radius; y <= radius; y += 1) for (let x = -radius; x <= radius; x += 1) if (Math.hypot(x, y) < radius + 0.3) stage.dot(x + radius, y + radius, Math.hypot(x + 1, y + 1) < radius - 2 ? colors.sun : colors.edge, 1, 1, pen);
        return sun;
    }

    function paintClouds(stage, colors, horizon) {
        const {W, random} = stage, wide = Math.round(W * 1.25), strip = stage.canvas(wide, horizon), pen = stage.context(strip);
        for (let i = 0; i < 6; i += 1) {
            const long = Math.round(W * (0.1 + random() * 0.13)), high = Math.round(Math.min(long * 0.42, horizon * (0.08 + (1 - i / 6) * 0.12)));
            cloud(stage, pen, high + ((i * 0.37 + 0.05) % 1) * (wide - long - high * 3), Math.round(horizon * (0.26 + (i / 6) * 0.52)), long, high, colors.cloud);
        }
        return strip;
    }

    // The harbor behind the pier: a hill with houses, whose windows have light
    function paintTown(stage, colors, horizon) {
        const wide = Math.round(stage.W * 0.17) + 4, high = Math.round(horizon * 0.24), town = stage.canvas(wide, high + 3), pen = stage.context(town);
        const hill = (x) => Math.round(high * 0.62 * Math.max(0, 1 - (x / wide) ** 1.7) + Math.sin(x * 0.4));
        for (let x = 0; x < wide; x += 1) stage.dot(x, high + 2 - hill(x), colors.far, 1, hill(x) + 2, pen);
        for (let x = 0, i = 0; x < wide - 10; x += [8, 6, 9][i % 3], i += 1) {
            const [size, tall] = [[6, 5, 7][i % 3], [5, 8, 4, 6][i % 4]], foot = high + 2 - Math.max(0, Math.round(hill(x + 3) * [0.8, 0.35, 0.6][i % 3])), top = foot - tall;
            stage.dot(x + 1, top, colors.town, size, tall + 1, pen);
            for (let row = 0; row * 2 < size + 2; row += 1) {  // Its roof, with the sun on the right side
                stage.dot(x + row, top - 1 - row, colors.town, size + 2 - row * 2, 1, pen);
                stage.dot(x + size + 1 - row, top - 1 - row, colors.cloud.lit, 1, 1, pen);
            }
            stage.dot(x + size, top, colors.cloud.body, 1, tall, pen);
            stage.dot(x + 2, top + 1, colors.window, 1, 2, pen);
            if (size > 5) stage.dot(x + 4, top + 1, colors.window, 1, 2, pen);
        }
        return town;
    }

    // The tower on its rock. The sun is on its left.
    function paintLighthouse(stage, colors, high) {
        const {dither, random} = stage;
        const half = Math.round(high * 0.52), wide = half * 2 + 1, rock = Math.round(high * 0.2), art = stage.canvas(wide, high + rock), pen = stage.context(art);
        const put = (x, y, color, w = 1, h = 1) => stage.dot(half + x, y, color, w, h, pen);
        // The rock: steps whose left sides are light and whose right sides are dark
        const corners = [[-half, 0], [-half * 0.8, 0.35], [-half * 0.62, 0.3], [-half * 0.42, 0.8], [-half * 0.2, 1], [half * 0.3, 1], [half * 0.45, 0.62], [half * 0.66, 0.55], [half * 0.82, 0.22], [half, 0]];
        for (let i = 0; i < corners.length - 1; i += 1) {
            const [[x1, y1], [x2, y2]] = [corners[i], corners[i + 1]];
            for (let x = Math.round(x1); x < Math.round(x2); x += 1) {
                const up = Math.round((y1 + ((y2 - y1) * (x - x1)) / (x2 - x1)) * rock), side = y2 > y1 + 0.05 ? 0 : y2 < y1 - 0.05 ? 2 : 1;
                for (let y = 0; y <= up; y += 1) {
                    const down = high + rock - 1 - y, deep = (up - y) / rock + (dither(x & 3, y) - 0.5) * 0.5;
                    put(x, down, y === up ? (side === 2 ? colors.rock[3] : colors.rock[0]) : y < 2 ? colors.rock[3] : colors.rock[Math.min(2, side + (deep > 0.45 ? 1 : 0))]);
                }
            }
        }
        for (let i = 0; i < 7; i += 1) {  // Cracks
            const [x, y] = [Math.round((random() - 0.5) * half * 1.1), high + Math.round(rock * (0.25 + random() * 0.4))];
            for (let n = 0; n < 3; n += 1) put(x + (n >> 1), y + n, colors.rock[3]);
        }
        const [room, foot] = [Math.round(high * 0.2), high + 1], [wideFoot, wideTop] = [high * 0.135, high * 0.082];
        for (let y = room; y <= foot; y += 1) {
            const k = (y - room) / (foot - room), side = wideTop + (wideFoot - wideTop) * k ** 1.5, band = Math.floor(k * 5) % 2 ? colors.band : colors.tower;
            for (let x = -Math.round(side); x <= Math.round(side); x += 1) {
                const at = x / side, tone = at < -0.28 + (dither(x & 3, y) - 0.5) * 0.3 ? 0 : at < 0.34 + (dither(x & 3, y) - 0.5) * 0.3 ? 1 : 2;
                put(x, y, Math.abs(x) === Math.round(side) ? colors.line : band[tone]);
            }
        }
        for (const k of [0.3, 0.68]) {
            const y = Math.round(room + (foot - room) * k);
            put(-1, y, colors.line, 3, 5); put(0, y + 1, colors.lamp, 1, 3);
        }
        // Gallery, room of the lamp, roof
        const deck = Math.round(wideTop) + 3, glass = Math.round(wideTop) - 1, roof = Math.round(room * 0.42);
        put(-deck, room - 1, colors.line, deck * 2 + 1, 3); put(-deck + 1, room - 1, colors.tower[0], deck * 2 - 1, 1);
        for (let x = -deck; x <= deck; x += 2) put(x, room - 4, colors.line, 1, 3);
        put(-deck, room - 4, colors.line, deck * 2 + 1, 1);
        put(-glass - 1, roof, colors.line, glass * 2 + 3, room - roof - 1); put(-glass, roof + 1, colors.lamp, glass * 2 + 1, room - roof - 3);
        put(-glass + 1, roof + 1, colors.core, 2, room - roof - 3);
        for (let y = 0; y <= roof; y += 1) {
            const side = Math.round((glass + 2) * Math.sqrt(Math.max(0, 1 - ((roof - y) / (roof + 0.5)) ** 2)));
            for (let x = -side; x <= side; x += 1) put(x, y, Math.abs(x) === side || y === roof ? colors.line : x < -side * 0.2 ? colors.band[0] : x < side * 0.5 ? colors.band[1] : colors.band[2]);
        }
        return {art, half, lamp: Math.round((roof + room) / 2) - 1};
    }

    // Seen from the side and a little from above: planks, a thick beam under them, piles in the water,
    // and a bollard at its end
    function paintPier(stage, colors, end, foot) {
        const {H, dither, random, home} = stage, [shine, plank, dark, under, line] = colors.wood;
        const pier = stage.canvas(end + 6, H), pen = stage.context(pier), put = (x, y, color, w = 1, h = 1) => stage.dot(x, y, color, w, h, pen);
        const [back, edge] = [home.y - 8, home.y + 6];
        for (let y = edge + 5; y < foot; y += 1) for (let x = 0; x < end - 2; x += 1) if (0.95 - (y - edge - 5) / (foot - edge) > dither(x, y)) put(x, y, under);  // Its shadow
        const pile = (x, top, wide, down) => {
            put(x - 1, top, line, wide + 2, down - top);
            put(x, top, plank, wide, down - top); put(x, top, shine, 1, down - top); put(x + wide - 2, top, dark, 2, down - top);
            for (let y = down - 14; y < down; y += 1) if (y > top) for (let i = 0; i < wide; i += 1) if ((y - down + 14) / 9 > dither(x + i, y)) put(x + i, y, under);
        };
        for (let x = end - 9; x > -8; x -= 34) pile(x, edge + 3, 6, H);
        for (let y = back; y < edge; y += 1) for (let x = 0; x < end; x += 1) {
            const lean = Math.round(x + (y - back) * 0.35), i = Math.floor(lean / 8), at = lean % 8;
            const tone = (i * 7) % 5;
            let color = tone === 0 ? stage.mix(plank, shine, 0.35) : tone === 3 ? stage.mix(plank, dark, 0.35) : plank;
            if (at === 0) color = dark; else if (at === 1) color = stage.mix(plank, shine, 0.6);
            else if ((y * 5 + i * 3) % 7 === 0 && at > 2 && at < 6) color = stage.mix(plank, dark, 0.4);
            if (at === 4 && (y === back + 2 || y === edge - 2)) color = line;
            put(x, y, color);
        }
        put(0, back - 1, line, end + 1, 1); put(0, back, shine, end, 1);
        put(end, back - 1, line, 1, edge - back + 6);
        put(0, edge, line, end + 1, 6); put(0, edge, shine, end, 1); put(0, edge + 1, plank, end, 1); put(0, edge + 2, dark, end, 2); put(0, edge + 4, under, end, 1);
        for (let x = end - 40; x > 0; x -= 34) { put(x, edge + 1, line, 1, 4); put(x - 3, edge + 2, line); put(x + 3, edge + 2, line); }
        for (let i = 0; i < end / 9; i += 1) put(Math.floor(random() * (end - 7)), edge + 2, plank, 2 + Math.floor(random() * 5));
        const bollard = (x, y) => {  // With a rope around it
            put(x - 3, y - 7, colors.iron[2], 7, 8); put(x - 2, y - 7, colors.iron[1], 5, 7); put(x - 2, y - 7, colors.iron[0], 1, 7);
            put(x - 5, y - 11, colors.iron[2], 11, 5); put(x - 4, y - 10, colors.iron[1], 9, 3); put(x - 4, y - 10, colors.iron[0], 5, 1);
            put(x - 3, y - 4, colors.wood[0], 7, 1); put(x - 3, y - 2, colors.wood[0], 7, 1); put(x + 2, y - 4, colors.wood[1], 2, 1); put(x + 2, y - 2, colors.wood[1], 2, 1);
        };
        bollard(end - 6, back + 3);
        return pier;
    }

    // The lamp on the pier stands on its own canvas: behind the Pokémon, and its flag moves.
    function paintPost(stage, colors, high) {
        const post = stage.canvas(21, high + 2), pen = stage.context(post), put = (x, y, color, w = 1, h = 1) => stage.dot(x, y, color, w, h, pen);
        const [shine, plank, dark, , line] = colors.wood;
        put(3, 2, line, 5, high); put(4, 3, plank, 3, high - 1); put(4, 3, shine, 1, high - 1); put(6, 3, dark, 1, high - 1);
        put(2, high - 2, line, 7, 4); put(3, high - 1, plank, 5, 2); put(3, high - 1, shine, 5, 1);
        put(6, 4, line, 11, 3); put(7, 5, plank, 9, 1);
        put(8, 7, line, 1, 3); put(9, 9, line, 1, 1); put(14, 7, line, 1, 2);
        put(12, 8, line, 5, 2); put(11, 10, line, 7, 7); put(12, 10, colors.lamp, 5, 6); put(13, 11, colors.core, 2, 3); put(14, 10, line, 1, 6); put(12, 17, line, 5, 1);
        return post;
    }

    function paintBuoy(stage, colors) {
        const buoy = stage.canvas(17, 30), pen = stage.context(buoy), put = (x, y, color, w = 1, h = 1) => stage.dot(x, y, color, w, h, pen);
        put(7, 0, colors.line, 3, 4); put(8, 1, colors.lamp, 1, 2);
        for (let y = 4; y < 17; y += 1) {
            const side = 2 + Math.floor((y - 4) / 4);
            put(8 - side, y, colors.line, 2, 1); put(8 + side - 1, y, colors.line, 2, 1);
            if (y === 9 || y === 14) put(8 - side, y, colors.line, side * 2, 1);
        }
        put(7, 10, colors.iron[0], 3, 3); put(6, 12, colors.iron[1], 5, 1);
        for (let y = 17; y < 30; y += 1) {
            const side = y < 19 ? 6 + (y - 17) : 8, white = y > 21 && y < 25;
            put(8 - side, y, colors.line, side * 2 + 1, 1);
            const tones = white ? colors.tower : colors.band;
            put(9 - side, y, tones[0], 4, 1); put(13 - side, y, tones[1], side * 2 - 8, 1); put(6 + side, y, tones[2], 2, 1);
        }
        put(2, 17, colors.line, 13, 1);
        return buoy;
    }

    // Without sprites: a small boat with a lantern at its bow, which is on the left as with the Lapras
    function paintBoat(stage, colors, color) {
        const boat = stage.canvas(68, 66), pen = stage.context(boat), put = (x, y, paint, w = 1, h = 1) => stage.dot(x, y, paint, w, h, pen);
        const [shine, plank, dark, under, line] = colors.wood;
        const rail = (x) => Math.round(44 - (x < 34 ? 11 : 7) * Math.abs((x - 34) / 31) ** 2.3);
        const side = (y) => [Math.round(3 + ((y - 33) / 27) ** 2 * 11), Math.round(65 - ((y - 36) / 24) ** 2 * 8)];
        for (let x = 3; x < 66; x += 1) for (let y = rail(x); y < 62; y += 1) {
            const [from, to] = side(y), row = y - rail(x);
            if (x < from || x > to) continue;
            const edge = x === from || x === to || row === 0;
            put(x, y, edge || row === 4 || row === 10 ? line : row < 4 ? (row === 1 ? stage.mix(color, 'white', 0.35) : color) : row === 5 || row === 11 ? shine : x > 44 || row > 13 ? dark : plank);
        }
        for (let x = 8; x < 60; x += 1) for (let y = 38; y < rail(x); y += 1) if (y > rail(x) - 5) put(x, y, under);
        put(9, 8, line, 3, 30); put(10, 9, shine, 1, 28); put(4, 8, line, 8, 2); put(5, 10, line, 1, 2);
        put(2, 12, line, 7, 10); put(3, 13, colors.lamp, 5, 7); put(4, 14, colors.core, 2, 4); put(5, 13, line, 1, 7); put(3, 20, line, 5, 1);
        return boat;
    }

    // ---------------- Other sizes ----------------
    // Twice as large. Slanted edges stay smooth, because a corner takes the color of its two neighbors.
    function doubled({wide, high, pixels}) {
        const out = new Uint32Array(wide * high * 4), at = (x, y) => (x < 0 || y < 0 || x >= wide || y >= high ? 0 : pixels[y * wide + x]);
        for (let y = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1) {
            const own = at(x, y), [up, right, down, left] = [at(x, y - 1), at(x + 1, y), at(x, y + 1), at(x - 1, y)], to = y * wide * 4 + x * 2;
            out[to] = left === up && left !== down && up !== right ? up : own;
            out[to + 1] = up === right && up !== left && right !== down ? right : own;
            out[to + wide * 2] = down === left && down !== right && left !== up ? left : own;
            out[to + wide * 2 + 1] = right === down && right !== up && down !== left ? down : own;
        }
        return {wide: wide * 2, high: high * 2, pixels: out};
    }

    // Smaller. Each new pixel takes the color in its place that is most like all of them, so there are no
    // new colors and no soft edges.
    function shrunk({wide, high, pixels}, toWide, toHigh) {
        const out = new Uint32Array(toWide * toHigh);
        for (let y = 0; y < toHigh; y += 1) for (let x = 0; x < toWide; x += 1) {
            const [left, top] = [Math.floor((x * wide) / toWide), Math.floor((y * high) / toHigh)];
            const [right, bottom] = [Math.max(left + 1, Math.floor(((x + 1) * wide) / toWide)), Math.max(top + 1, Math.floor(((y + 1) * high) / toHigh))];
            let [count, r, g, b] = [0, 0, 0, 0];
            for (let v = top; v < bottom; v += 1) for (let u = left; u < right; u += 1) {
                const dot = pixels[v * wide + u];
                if (dot) { count += 1; r += dot & 255; g += (dot >> 8) & 255; b += (dot >> 16) & 255; }
            }
            if (count * 2 < (right - left) * (bottom - top)) continue;
            let best = Infinity;
            for (let v = top; v < bottom; v += 1) for (let u = left; u < right; u += 1) {
                const dot = pixels[v * wide + u];
                if (!dot) continue;
                const off = Math.abs((dot & 255) - r / count) + Math.abs(((dot >> 8) & 255) - g / count) + Math.abs(((dot >> 16) & 255) - b / count);
                if (off < best) { best = off; out[y * toWide + x] = dot; }
            }
        }
        return {wide: toWide, high: toHigh, pixels: out};
    }

    const mirrored = ({wide, high, pixels}) => ({wide, high, pixels: pixels.map((_, i) => pixels[i - (i % wide) + wide - 1 - (i % wide)])});

    // What the light of the lamp puts on something: a warm veil, and bright edges at the top and on the side of the tower
    function lightOn(stage, colors, {wide, high, pixels}, side) {
        const [edge, veil] = [number(stage, colors.core), number(stage, colors.beam, 34)], last = side > 0 ? wide - 1 : 0;
        return pictureOf(stage, {wide, high, pixels: pixels.map((dot, i) => (!dot ? 0 : i < wide || !pixels[i - wide] || i % wide === last || !pixels[i + side] ? edge : veil))});
    }

    // A thin light line around a rider keeps it apart from its ferry, also a blue one on a blue Lapras.
    function rimmed(stage, image, color) {
        const copy = stage.canvas(image.width + 2, image.height + 1), pen = stage.context(copy), line = stage.tinted(image, color);
        for (const [x, y] of [[0, 1], [2, 1], [1, 0], [0, 0], [2, 0]]) pen.drawImage(line, x, y);
        pen.drawImage(image, 1, 1);
        return copy;
    }

    // ---------------- A ferry ----------------
    // A Lapras with a scarf and a cloth in the color of its rider, and a wooden deck on its shell
    function dressed(stage, colors, sprite, color) {
        const image = stage.canvas(FERRY.wide, FERRY.high), pen = stage.context(image), put = (x, y, paint, w = 1, h = 1) => stage.dot(x, y, paint, w, h, pen);
        const [light, middle, dark] = [stage.mix(color, 'white', 0.4), color, stage.mix(color, 'black', 0.35)], [shine, plank, shade] = colors.wood, {line} = colors;
        pen.drawImage(sprite, 0, 0);
        put(15, 23, line, 11, 6); put(14, 25, line, 2, 4);
        put(16, 24, light, 4, 4); put(20, 24, middle, 3, 4); put(23, 24, dark, 2, 4); put(15, 26, light, 1, 2);
        for (let x = 16; x < 25; x += 3) put(x, 26, dark, 1, 2);
        put(16, 28, line, 7, 10); put(17, 28, middle, 5, 9); put(17, 28, light, 2, 9); put(21, 29, dark, 1, 8); put(17, 33, dark, 5, 1); put(18, 37, line, 1, 1); put(20, 37, line, 1, 1);
        pen.clearRect(27, 20, 40, FERRY.deck - 20);  // The deck is flat, so the points of the shell go.
        for (let x = 29; x < 60; x += 1) {  // The cloth hangs down in points.
            const long = 7 + [0, 1, 2, 1, 0][(x + 1) % 5] - (x > 52 ? Math.round((x - 52) * 0.7) : 0), tone = (x + 1) % 5 === 2 ? light : x > 51 ? dark : middle;
            put(x, FERRY.deck + 4, line, 1, long + 1); put(x, FERRY.deck + 4, tone, 1, long);
            put(x, FERRY.deck + 6, light);
        }
        put(26, FERRY.deck - 1, line, 40, 6); put(27, FERRY.deck, shine, 38, 1); put(27, FERRY.deck + 1, plank, 38, 2); put(27, FERRY.deck + 3, shade, 38, 1);
        for (let x = 33; x < 65; x += 7) put(x, FERRY.deck + 1, shade, 1, 2);
        put(28, FERRY.deck - 1, shine, 36, 1);
        return image;
    }

    // Every picture of it that is needed: in all sizes, and with its head in many places while it is large.
    // They have pixels of 2 px, like the Pokémon. `scales` goes from the largest to the smallest.
    function buildFerry(stage, colors, sprite, mon, flip, scales) {
        const {cell, canvas, context, state} = stage, fine = (state.unit * cell) / 2;
        const inFront = sprite ? (x, y) => y >= FERRY.deck : (x, y) => (x < 13 && y < 34) || y >= 40;
        const large = doubled(doubled(pixelsOf(stage, sprite ? dressed(stage, colors, sprite, mon.color) : paintBoat(stage, colors, mon.color))));
        const own = pixelsOf(stage, mon.art), art = own.wide > 160 ? own : doubled(own);
        const scale = Math.min(1, ((sprite ? 58 : 36) * state.unit) / mon.w, ((sprite ? 54 : 38) * state.unit) / mon.h);  // Wings and tails may stand out.
        // Its feet stand on the deck, also if a tail hangs lower.
        let sole = own.high;
        const width = (y) => { let count = 0; for (let x = Math.floor(own.wide * 0.25); x < own.wide * 0.75; x += 1) if (own.pixels[(y - 1) * own.wide + x]) count += 1; return count; };
        while (sole > own.high * 0.8 && width(sole) < own.wide * 0.09) sole -= 1;
        const sunk = ((own.high - sole) * (mon.h / own.high) * scale) / state.unit + 1;
        const turn = (part) => (flip ? mirrored(part) : part);
        const sizes = scales.map((size) => {  // The light of the lamp only reaches those of full size.
            const leans = size === 1 ? [-2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9] : size > 0.7 ? [0, 1, 2, 3] : [1];
            const [wide, high] = [Math.round(FERRY.wide * fine * size), Math.round(FERRY.high * fine * size)], body = pictureOf(stage, shrunk(large, wide, high));
            const looks = leans.map((lean) => {
                const bent = canvas(wide, high), pen = context(bent), px = fine * size;
                for (let y = high - 1; y >= 0; y -= 1) {  // Only its neck bends. A long way forward, the head also comes down.
                    const up = sprite ? stage.clamp(1.12 - (y / px) / 30) : 0;
                    pen.clearRect(0, y + Math.round(Math.max(0, lean - 2) * 0.55 * px * Math.min(1, up * 2)), wide, 1);
                    pen.drawImage(body, 0, y, wide, 1, Math.round(-lean * px * Math.min(1, up) ** 1.4), y + Math.round(Math.max(0, lean - 2) * 0.55 * px * Math.min(1, up * 2)), wide, 1);
                }
                const all = pixelsOf(stage, bent), seen = turn(all);
                const front = {wide, high, pixels: all.pixels.map((dot, i) => (inFront(((i % wide) / wide) * FERRY.wide, (Math.floor(i / wide) / high) * FERRY.high) ? dot : 0))};
                const far = (picture) => (size < 0.8 ? stage.tinted(picture, colors.town, (0.8 - size) * 0.62) : picture);  // Things far away take the color of the air.
                return {body: far(pictureOf(stage, seen)), front: far(pictureOf(stage, turn(front))), lit: size === 1 && lightOn(stage, colors, seen, flip ? 1 : -1), pixels: seen.pixels};
            });
            const [w, h] = [mon.art.width, mon.art.height].map((long) => Math.max(1, Math.round(long * (mon.unit / 2) * scale * size)));
            let rider = pictureOf(stage, shrunk(art, w, h));
            rider = size > 0.5 ? rimmed(stage, rider, colors.rim) : stage.tinted(rider, colors.town, (0.8 - size) * 0.5);
            return {size, wide, high, looks, least: leans[0], rider: {art: rider, unit: 2}, lit: size === 1 && {art: lightOn(stage, colors, pixelsOf(stage, rider), flip ? 1 : -1), unit: 2}};
        });
        const seat = sprite ? FERRY.seat + stage.clamp((mon.w * scale) / state.unit - 34, 0, 24) * 0.2 : 40;  // Wide ones sit farther back, clear of the face.
        return {
            sizes, mon, scale, way: flip ? 1 : -1, trail: stage.mix(mon.color, 'white', 0.4), jumper: {art: rimmed(stage, mon.art, colors.rim), unit: mon.unit},
            seat: [(seat - FERRY.wide / 2) * (flip ? -1 : 1), (sprite ? FERRY.deck : 41) + sunk - FERRY.waterline],  // From the middle of its waterline
        };
    }

    // ---------------- Where everything is at a time ----------------
    const camera = ({pan}, t) => pan * (glide(t, OUT, MEET, SOFT) - glide(t, BACK, HOME, SOFT));
    // How far the own one has gone away from us since they met
    const away = ({far, last}, t) => last.near + (far.near - last.near) * Math.exp(-ramp(t, PART + 150, PART + 600) / 900);  // Only once its neck is straight again, whose pictures are all of one size
    const sizeAt = ({far}, near) => Math.min(1, (near / far.near) ** 0.6);

    // The own ferry sails to the lighthouse. Then it goes past the other one and the tower, to the islands.
    function ownWay(stage, t) {
        const {state, lerp} = stage, {dock, far, drift, track} = state, along = (list, at) => lerp(list[Math.floor(at)], list[Math.floor(at) + 1], at % 1);
        if (t < PART) return {x: dock.x + state.advance * glide(t, SAIL, MEET + 80, 520) - along(drift, Math.max(0, t) / 10), near: lerp(dock.near, far.near, glide(t, SAIL + 80, MEET, 600))};  // The water that the camera has left behind
        const near = away(state, t), late = Math.max(0, t - LENGTH);
        return {x: along(track, (Math.min(t, LENGTH) - PART) / 10) + state.calm * 900 * (1 - Math.exp(-late / 900)), near};
    }
    // The other one comes from the right and goes to the pier. Its rider pushes it back a little with its jump.
    function newWay(stage, t) {
        // It hurries at first, so that the two are clear of each other before the camera catches up.
        const {state, lerp} = stage, {dock, close} = state, moved = (state.pan - camera(state, t)) * Math.min(state.fastest, close.near);
        if (t < PART) return {x: close.x + moved + (90 / stage.cell) * (1 - glide(t, MEET - 700, MEET + 80, 300)), near: close.near};
        return {x: close.x + moved - state.homeward * (ramp(t, PART, PART + 340) - ramp(t, HOME - 1100, HOME)) / (HOME - PART - 720) + state.push * (1 - Math.exp(-Math.max(0, t - HOME - 40) / 380)), near: lerp(close.near, dock.near, glide(t, PART + 150, HOME, 560))};
    }

    // The sea holds its breath when they meet.
    const seaTime = (t) => 4000 + Math.min(t, LENGTH) - 0.55 * (ramp(t, MEET, MEET + 300) - ramp(t, PART, PART + 300)) + Math.max(0, t - LENGTH) * 0.62;

    function scene(stage, t) {
        const {span, clamp, lerp, state} = stage, {near, horizon} = state, cam = camera(state, t), sea = seaTime(t);
        const nod = swell(span(t, 3160, 3460)) * (1 - swell(span(t, PART - 20, PART + 230)));  // The two Lapras reach out for each other.
        const rock = t > MEET ? Math.exp(-(t - MEET) / 520) * Math.sin((t - MEET) / 125) * swell(span(t, MEET, MEET + 160)) : 0;  // Their waves reach both, and rock them.
        const dip = (from, weight) => (t > from ? Math.exp(-(t - from) / 230) * Math.sin((t - from) / 78) * weight : 0);  // Down under a weight that lands on it, and up when it leaves
        const [own, theirs] = [ownWay, newWay].map((way, i) => {
            const [now, before] = [way(stage, t), way(stage, t - 16)], share = Math.min(state.fastest, now.near), one = {...now, ferry: state.ferries[i], heave: 0, slope: 0, lean: 0, light: 0};
            one.y = horizon + one.near * (near - horizon);
            one.speed = Math.max(0, (now.x - before.x + (cam - camera(state, t - 16)) * share) * one.ferry.way) * stage.cell / 16;  // Through the water, in px in a millisecond
            one.size = i ? 1 : sizeAt(state, one.near);
            const run = clamp(one.speed / 0.3), beat = sea / 150 + i * 2;  // Under way they ride over the swell.
            one.slope = Math.sin(sea * 0.0021 + i * 2) * 0.02 + rock * 0.06 * (i ? -1 : 1) + Math.cos(beat) * 0.035 * run * one.ferry.way;
            one.heave = (Math.sin(sea * 0.0024 + i * 2.2) * 1.3 - Math.abs(rock) * 2.4 + Math.sin(beat) * 1.8 * run) * one.size;
            one.lean = lerp(Math.sin(sea * 0.0031 + i) * 0.8 + run * 1.8, NOD[i], nod);
            one.slope += nod * (state.boats ? 0.09 : 0.02) * one.ferry.way;
            return one;
        });
        own.heave += dip(ABOARD, 6); own.slope -= dip(ABOARD, 0.05);
        theirs.heave += dip(HOME + 40, 6); theirs.slope += dip(HOME + 40, 0.05);
        // The lamp turns evenly, seen from above: 180 is left, 90 is towards us, 0 is right. It is slower at rest.
        const late = Math.max(0, t - LENGTH) / 1000, turn = 90 - (Math.min(t, LENGTH) - TOUCH) * 0.08 - 26 * late - 43 * (1 - Math.exp(-late / 0.8));
        return {t, sea, cam: Math.round(cam), own, theirs, turn: (turn * Math.PI) / 180, jolt: t > THUD ? Math.round(2 * Math.exp(-(t - THUD) / 90) * Math.cos((t - THUD) / 26)) : 0};
    }

    // ---------------- One picture ----------------
    // A picture whose right side is lower by `slope`, in whole pixels, and only what is above the water
    function put(g, image, left, top, slope, surface) {
        const wide = image.width, drop = (x) => Math.round((x - wide / 2) * slope);
        for (let x = 0, next; x < wide; x = next) {
            const [down, water] = [drop(x), surface(left + x)];
            next = x + 1;
            while (next < wide && drop(next) === down && surface(left + next) === water) next += 1;
            const high = Math.min(image.height, water - top - down);
            if (high > 0) g.drawImage(image, x, 0, next - x, high, left + x, top + down, next - x, high);
        }
    }

    function drawSea(stage, now) {
        const {W, g, state, home} = stage, {colors, rows, sunX, pierEnd} = state, {sea} = now;
        rows.forEach((row, i) => {
            row.off = Math.round(now.cam * Math.min(row.share, state.fastest) + sea * 0.0055 * (0.25 + row.near));
            row.now = Math.round(row.y + Math.sin(sea * 0.0019 + i * 1.3) * row.near * 1.2);
            g.drawImage(row.strip, -(((row.off % row.period) + row.period) % row.period), row.now - row.amplitude);
            // The light of the sun on the water
            const middle = sunX - now.cam * 0.04, spread = stage.H * 0.07 + row.near * W * 0.06, count = 5 + Math.round(row.near * 9);
            for (let n = 0; n < count; n += 1) {
                const at = ((n * 0.618 + i * 0.37) % 1) * 2 - 1, wink = Math.sin(sea * 0.0021 + n * 1.9 + i * 2.3);
                const long = Math.round((3 + row.near * 11) * (0.55 + 0.45 * wink) * (1.2 - Math.abs(at)));
                const x = middle + at * spread + Math.sin(sea * 0.0009 + i + n) * 2 - long / 2, shaded = row.now > home.y && x < pierEnd - now.cam;  // Under the pier
                if (long > 0 && !shaded) stage.dot(x, row.now + (n % 4) * (0.6 + row.near * 2.4) - 1, colors.path[Math.min(2, Math.floor(Math.abs(at) * 1.6 + row.near * 0.9))], long, 1);
            }
        });
    }

    // The lamp of the lighthouse. Sideways, dots show its light in the air. When it looks at us, the light lies
    // on the sea in front of the tower, whose waves are painted a second time in its warm colors.
    function drawLight(stage, now) {
        const {g, state, W, H, clamp, lerp, dither} = stage, {house, colors, light, rows, unit} = state, [sin, cos] = [Math.sin(now.turn), Math.cos(now.turn)], {pixels} = light;
        const x0 = house.x = Math.round(state.houseX - now.cam * ROCK), foot = house.y + house.art.height - 2, y0 = house.y + house.lamp;
        pixels.fill(0);
        const way = cos < 0 ? -1 : 1, reach = Math.round(W * 0.9 * Math.abs(cos)), wide = lerp(0.05, 0.3, Math.max(0, sin) ** 3), thin = 0.74 * (1 - Math.max(0, sin) ** 5);
        for (let n = 1; n < reach; n += 1) {
            const x = x0 + way * n, half = 1.5 + n * wide, middle = y0 + n * Math.max(0, -sin) * 0.12;
            if (x < 0 || x >= W) break;
            const share = thin * (1 - n / reach) ** 1.3 - 0.05;
            for (let y = Math.max(0, Math.ceil(middle - half)); y <= Math.min(H - 1, middle + half); y += 1) {
                const side = Math.abs(y - middle) / half;  // It gets thin at its edges, and more so the wider it is.
                if (share * (1 - side * side * Math.min(1, wide * 5)) > dither(x, y)) pixels[y * W + x] = side < 0.5 ? light.core : light.beam;
            }
        }
        const power = swell(clamp((sin - 0.6) / 0.32)), pool = {y: state.close.y - 3, wide: (APART / 2 + 36) * unit, high: H * 0.09}, ashore = state.pierEnd - now.cam + 7;
        if (power > 0) for (const row of rows) for (let line = 0; line < row.bright.high; line += 1) {
            const y = row.now - row.amplitude + line, off = (y - pool.y) / pool.high, k = (y - foot) / (pool.y - foot);
            if (y >= H || k <= 0 || off > 1) continue;
            const path = k < 1 ? lerp(house.half * 0.45, pool.wide * 0.6, k) : 0, half = Math.max(path, off > -1 ? pool.wide * Math.sqrt(1 - off * off) : 0);
            const start = line * row.bright.wide + (((row.off % row.period) + row.period) % row.period);
            for (let x = Math.max(0, Math.round(x0 - half)); x <= Math.min(W - 1, x0 + half); x += 1) {
                const dot = row.bright.pixels[start + x], side = Math.abs(x - x0);
                const share = Math.min(0.86, Math.max(1.9 * (1 - Math.hypot(side / pool.wide, off)), path ? (0.35 + k * 0.5) * (1 - side / path) : 0));  // Some of the dark water always shows, or it would look like sand.
                if (dot && power * share * Math.min(1, (x - ashore) / 16) > dither(x, y)) pixels[y * W + x] = dot;
            }
        }
        light.pen.putImageData(light.picture, 0, 0);
        g.drawImage(light.pen.canvas, 0, 0);
        for (const one of [now.own, now.theirs]) one.light = clamp(1.8 - Math.hypot((one.x - x0) / pool.wide, (one.y - pool.y) / pool.high)) * power;

        g.drawImage(house.art, x0 - house.half, house.y);
        for (let n = -house.half - 2; n < house.half + 2; n += 1) {  // Foam at the foot of the rock
            const wash = Math.sin(n * 0.5 + now.sea * 0.002) + Math.sin(n * 0.23 - now.sea * 0.0013);
            if (wash > -0.6) stage.dot(x0 + n, foot + 1 - (wash > 1.1 ? 1 : 0), colors.foam, 1, wash > 0.5 ? 2 : 1);
        }
        const glare = light.glares[Math.round(Math.max(0, sin) ** 3 * (light.glares.length - 1))];  // Wide and bright when it looks at us
        g.drawImage(glare, x0 - (glare.width >> 1), y0 - (glare.height >> 1));
    }

    // Round light in dots
    function glowOf(stage, radius, inner, outer) {
        const reach = Math.ceil(radius), image = stage.canvas(reach * 2 + 1, reach * 2 + 1), pen = stage.context(image);
        for (let y = -reach; y <= reach; y += 1) for (let x = -reach; x <= reach; x += 1) {
            const far = Math.hypot(x, y) / radius;
            if ((1 - far) * 1.7 > stage.dither(x + reach, y + reach)) stage.dot(x + reach, y + reach, far < 0.4 ? inner : outer, 1, 1, pen);
        }
        return image;
    }

    // The picture of a ferry that fits its size, and where it goes. What the water shows of it comes first, below the pier.
    function place(stage, now, one) {
        const {g, state, W, cell, clamp} = stage, {rows} = state, {ferry} = one, z = cell / 2;  // z pixels of the Pokémon are one of the picture.
        const picture = ferry.sizes.reduce((best, other) => (Math.abs(other.size - one.size) < Math.abs(best.size - one.size) ? other : best)), {size, wide, high, looks} = picture;
        const left = Math.round(one.x * z - wide / 2), top = Math.round((one.y + one.heave) * z - (FERRY.waterline / FERRY.high) * high), look = looks[clamp(Math.round(one.lean) - picture.least, 0, looks.length - 1)];
        const row = rows.reduce((best, other) => (Math.abs(other.y - one.y) < Math.abs(best.y - one.y) ? other : best));
        const surface = (x) => Math.round((one.y + 1 + (row.tops[(((Math.floor(x / z) + row.off) % row.period) + row.period) % row.period] - row.amplitude) * Math.min(1, size * 1.2)) * z);
        Object.assign(one, {picture, look, left, top, surface, unit: state.unit * size, seen: left < W * z && left + wide > 0});
        if (one.seen) for (let n = 1; n < 13 * size; n += 2) {
            g.globalAlpha = 0.5 - n * 0.03;
            g.drawImage(look.body, 0, Math.max(0, Math.round(high * 0.83 - n * 2 * z)), wide, 1, Math.round(left / z + Math.sin(now.sea * 0.004 + n) * 1.4), Math.round(one.y) + 1 + n, Math.round(wide / z), 1);
        }
        g.globalAlpha = 1;
    }

    function drawFerry(stage, now, one) {
        if (!one.seen) return;
        const {fine, state, cell, clamp} = stage, {colors} = state, {ferry, look, left, top, surface, unit} = one, {size, wide, high} = one.picture, z = cell / 2;
        const draw = (picture, alpha = 1) => { if (alpha > 0.04) { fine.globalAlpha = alpha; put(fine, picture, left, top, one.slope, surface); fine.globalAlpha = 1; } };
        draw(look.body);
        drawRider(stage, now, one);
        draw(look.front);
        if (look.lit) draw(look.lit, one.light);
        // Foam where it touches the water, and the wave at its breast
        fine.fillStyle = colors.foam;
        for (let x = 0; x < wide; x += 1) {
            const y = surface(left + x), inside = y - top - Math.round((x - wide / 2) * one.slope);
            if (inside >= 0 && inside < high && look.pixels[inside * wide + x] && Math.sin((x / z) * 0.9 + now.sea * 0.004) > -0.5) fine.fillRect(left + x, y - 1, 1, Math.sin((x / z) * 0.5 - now.sea * 0.003) > 0.4 && size > 0.5 ? 3 : 1);
        }
        const push = clamp(one.speed / 0.42) * size;
        if (push > 0.1) for (let n = 0; n < 11; n += 1) {
            const x = Math.round((one.x + ferry.way * (18 + n * 1.5) * unit) * z), up = (Math.sin((n / 10) * Math.PI) * 7 * push + Math.sin(now.sea * 0.02 + n * 2) * 0.8) * unit * z;
            fine.fillStyle = n % 3 ? colors.foam : colors.crest[1];
            fine.fillRect(x, surface(x) - Math.round(up), 3, 1 + Math.round(up * 0.6));
        }
    }

    // The rider stands on the deck. Its hops and looks are what it says.
    function drawRider(stage, now, one) {
        const {t} = now, {span} = stage, isOwn = one === now.own, {ferry, unit, picture} = one;
        if (isOwn ? t < ABOARD : t >= HOME + 40) return;
        const between = (from, to) => swell(span(t, from, from + 110)) * (1 - swell(span(t, to, to + 110)));
        const hops = isOwn
            ? [[1010, 1190, 5], [1400, 1590, 5], [2880, 3080, 8], [4840, 5010, 7], [5060, 5230, 7]]
            : [[3060, 3260, 8], [4260, 4430, 6], [4470, 4640, 6]];
        const back = isOwn ? between(ABOARD + 50, 1950) + between(4640, 5420) : between(4060, 4860);  // How far it has turned around
        const hop = hops.reduce((sum, [from, to, up]) => sum + arc(span(t, from, to)) * up, 0) + (1 - Math.abs(1 - 2 * back)) * 2;
        const land = isOwn ? Math.exp(-(t - ABOARD) / 120) * Math.cos((t - ABOARD) / 62) * 0.18 : 0, bend = isOwn ? 0 : 0.16 * arc(span(t, HOME - 150, HOME + 60));
        const [x, y] = [one.x + ferry.seat[0] * unit, one.y + one.heave + ferry.seat[1] * unit + ferry.seat[0] * unit * one.slope - hop * unit];
        const how = {flip: (ferry.way > 0) === back < 0.5, high: 1 - land - bend, wide: 1 + land * 0.5 + bend * 0.5};
        stage.pokemon(picture.rider, x, y, how);
        if (picture.lit && one.light > 0.04) stage.pokemon(picture.lit, x, y, {...how, alpha: one.light * 0.8});
    }

    // The ferry at the pier is behind its planks and its bollard, but it is drawn on a layer above them.
    function behindPier(stage, now) {
        const {fine, home, state, cell} = stage, z = cell / 2, end = state.pierEnd - now.cam, clear = (x, y, wide, high) => fine.clearRect(Math.round(x * z), Math.round((y + now.jolt) * z), Math.round(wide * z), Math.round(high * z));
        clear(0, home.y - 9, end + 1, 40);
        clear(end - 11, home.y - 16, 11, 5); clear(end - 9, home.y - 12, 7, 4);
    }

    function drawPier(stage, now) {
        const {g, home, state, W} = stage, {colors, pier, post, postX, pierEnd, rows} = state, {sea, t} = now;
        if (now.cam > pierEnd + 8) return;
        const [x, high] = [postX - now.cam, home.y - 6 - post.height + now.jolt], raised = state.flagSeen ? (t - THUD) / 26 : (t - MEET) * 9;
        for (let n = 0; n < 11; n += 1) {  // The flag has the color of the one who stands here. It changes out of sight, or from the post on when the new one lands.
            const flag = n < raised ? stage.theirs : stage.mine;
            const y = high + 13 + Math.round(Math.sin(sea * 0.006 - n * 0.7) * Math.min(1.3, n * 0.25));
            stage.dot(x + 2 - n, y - 1, colors.line, 1, 9 - Math.floor(n * 0.5));
            stage.dot(x + 2 - n, y, n % 5 === 3 ? stage.mix(flag.color, 'white', 0.35) : flag.color, 1, 7 - Math.floor(n * 0.5));
        }
        // The lamp answers each hop of the one who leaves, and greets the new one.
        const flash = Math.max(...[[1130, 1400], [1520, 1800], [THUD + 60, THUD + 460]].map(([from, to]) => arc(stage.span(t, from, to))));
        const glow = state.glows[Math.round(flash * (state.glows.length - 1))];
        g.drawImage(glow, x + 14 - (glow.width >> 1), high + 13 - (glow.height >> 1));
        g.drawImage(pier, -now.cam, now.jolt);
        g.drawImage(post, x, high);
        const wide = Math.min(W, pierEnd + 7 - now.cam);
        if (wide > 0) for (const row of rows) if (row.front) g.drawImage(row.strip, ((row.off % row.period) + row.period) % row.period, 0, wide, row.strip.height, 0, row.now - row.amplitude, wide, row.strip.height);
    }

    const shadow = (stage, x, wide, k = 1) => {  // Under a Pokémon on the pier
        const half = wide * 0.38 * k, {colors, pierEnd} = stage.state;
        if (half > 1 && x + half < pierEnd - 4) for (let dy = -3; dy <= 3; dy += 1) {
            const side = Math.round(half * Math.sqrt(1 - (dy / 3.6) ** 2));
            stage.dot(x - side, stage.home.y + dy, colors.wood[3], side * 2 + 1, 1);
        }
    };

    // Drops that fly and fall, and the foam that a ferry leaves behind. Both belong to the water, so they go with it.
    function drawWater(stage, now) {
        const {state, front, g} = stage, {colors} = state, {t} = now;
        for (const {at, x, y, near, bits} of state.splashes) for (const bit of bits) {
            const age = (t - at) / 42, up = bit.up * age - 0.21 * age * age;
            if (age > 0 && up > -4) stage.dot(x - (now.cam - camera(state, at)) * near + bit.x + bit.side * age, y - up, bit.size > 1 ? colors.foam : colors.crest[1], bit.size, bit.size, front);
        }
        for (const bit of state.wake) {
            const age = (t - bit.at) / 800;
            if (age > 0 && age < 1) stage.dot(bit.x - (now.cam - bit.cam) * bit.near, bit.y, age < 0.5 ? colors.foam : age < 0.8 ? bit.color : colors.crest[3], Math.ceil((1 - age) * 6 * bit.size), 1, g);
        }
        for (const one of [now.own, now.theirs]) for (let n = 0; n < 2; n += 1) {  // Rings when they stop
            const age = (t - (MEET - 160) - n * 330) / 1150;
            if (age < 0 || age > 1) continue;
            const [wide, high] = [(26 + age * 30) * state.unit * one.size, (3 + age * 8) * one.size];
            for (let dx = -Math.round(wide); dx <= wide; dx += 1) {
                if ((((dx + n * 5) % 9) + 9) % 11 > 7 - age * 8) continue;
                const down = high * Math.sqrt(Math.max(0, 1 - (dx / wide) ** 2));
                for (const side of [-down, down]) stage.dot(one.x + dx, one.y + 1 + side, age < 0.35 ? colors.foam : colors.crest[2]);
            }
        }
    }

    // Two wings that beat, far away: up, level, down
    const WINGS = [[0, 2, 3, 2, 1], [0, 1, 1, 1, 0], [0, 0, 0, -1, -2]];
    function gull(stage, x, y, beat) {
        const {colors} = stage.state, wing = WINGS[[0, 1, 2, 1][Math.floor(beat) & 3]];
        for (let n = -4; n < 5; n += 1) stage.dot(Math.round(x) + n, Math.round(y) - wing[Math.abs(n)], Math.abs(n) > 2 ? colors.gull[1] : colors.gull[0]);
    }

    // A gull comes along to the harbor and sits down on the lamp post: wings up, level and down, and sitting
    const GULL = [
        ['...................kk...', '.......kk.........kk=...', '.......k#=.......k##=...', '........##=.....###==...', '........=##....####=....', '.........##=..####=.....', '..###....=##.####=......', '.#k###....######=.......', 'oo#######==#####=####...', '.o##################=##.', '....=###########===..===', '......==#####==.........'],
        ['', '', '', '', '...............######...', '..........#########==kk.', '..###...########===...kk', '.#k#############=.......', 'oo#########=====#####...', '.o##################=##.', '....=###########===..===', '......==#####==.........'],
        ['', '', '', '', '', '', '..###....#####..........', '.#k#############........', 'oo##################....', '.o####=##########===##..', '....==.=#########=..===.', '.......==########.......', '.........==#####=.......', '............=###=.......', '.............=kkk.......', '...............kk.......'],
        ['...###......', '..#k###.....', '.oo####.....', '..o####.....', '...#####=...', '..####====..', '..###=####=.', '..=###=###kk', '...=###==..k', '.....==.....', '.....o.o....'],
    ];
    function paintGull(stage, colors, rows) {
        const wide = Math.max(...rows.map((row) => row.length)) + 2, image = stage.canvas(wide, rows.length + 2), pen = stage.context(image), paints = {'#': 0, '=': 1, k: 2, o: 3};
        rows.forEach((row, y) => [...row].forEach((mark, x) => { if (mark !== '.') stage.dot(x + 1, y + 1, colors.gull[paints[mark]], 1, 1, pen); }));
        const copy = stage.canvas(wide, rows.length + 2), all = stage.context(copy), line = stage.tinted(image, colors.line);
        for (const [x, y] of [[0, 1], [1, 0], [0, -1], [-1, 0], [0, 0]]) all.drawImage(x || y ? line : image, x, y);
        return copy;
    }
    const [COMES, SITS] = [3980, 5960];
    function drawGull(stage, now) {
        const {W, H, state, lerp, front, home} = stage, {gulls, postX, post} = state, {t} = now;
        if (t <= COMES) return;
        const [x1, y1] = [postX + 1 - now.cam, home.y - 6 - post.height + now.jolt + 3];  // Its feet, on the top of the post
        if (t >= SITS) {  // It turns to the new one, and looks around now and then.
            const away = t < SITS + 330 || (t - SITS) % 5200 > 4300, sits = gulls[3];
            front.save();
            front.translate(x1 + (away ? -4 : 9), y1 - 12 + (t < SITS + 120 ? 1 : 0));
            if (!away) front.scale(-1, 1);
            front.drawImage(sits, 0, 0);
            return void front.restore();
        }
        const k = glide(t, COMES, SITS, 620), left = SITS - t, beats = Math.floor((t - COMES) / 85) % 9;  // It beats its wings, and then it glides.
        const look = left < 260 ? [0, 1][Math.floor(left / 65) % 2] : [0, 1, 2, 1, 0, 1, 2, 1, 1][beats];
        front.drawImage(gulls[look], Math.round(lerp(W + 4, postX - 8, k)), Math.round(lerp(H * 0.15, y1 - 12, k ** 2.6) + Math.sin(t / 135) * 1.6 * Math.min(1, left / 400)));
    }

    function paint(stage, t) {
        const {g, state, W} = stage, {horizon, clouds, sky, sun, town, rows, buoy} = state;
        const now = scene(stage, t), {own, theirs} = now, pan = Math.round(now.cam * 0.04);
        g.drawImage(sky, -pan, 0);
        const late = stage.ease.out(stage.clamp(t / 9000)) * 0.6 + stage.clamp(t / 60000) * 0.3, day = stage.light ? late : 0.62 - late, radius = sun.width >> 1;
        g.drawImage(sun, state.sunX - pan - radius, Math.round(horizon - radius * (0.4 + day)) - radius);  // It sets, or it rises.
        g.drawImage(state.streaks, -pan, 0);
        const cloudX = Math.round(now.cam * 0.07 + now.sea * 0.0007) % clouds.width;
        g.drawImage(clouds, -cloudX, 0); g.drawImage(clouds, clouds.width - cloudX, 0);
        g.drawImage(town, -Math.round(now.cam * 0.13), horizon + 3 - town.height);
        for (let n = 0; n < 3; n += 1) {  // Gulls circle the lighthouse.
            const round = now.sea * 0.0005 + n * 2.1;
            gull(stage, state.houseX - now.cam * ROCK + Math.cos(round) * W * (0.08 + n * 0.03), horizon * (0.34 + n * 0.09) + Math.sin(round * 1.4) * 5, now.sea * 0.004 + n * 1.3);
        }
        drawSea(stage, now);
        drawLight(stage, now);
        const buoyX = Math.round(state.buoyX - now.cam * BUOY);
        if (buoyX < W + 12) {
            const row = rows.reduce((best, other) => (Math.abs(other.share - BUOY) < Math.abs(best.share - BUOY) ? other : best));
            put(g, buoy, buoyX - 8, row.now - 24, Math.sin(now.sea * 0.003) * 0.12, (at) => row.surface(at) + 2);
        }
        drawWater(stage, now);
        for (const one of [own, theirs]) place(stage, now, one);
        drawPier(stage, now);
        drawFerry(stage, now, own);
        drawFerry(stage, now, theirs);
        if (now.cam < 40) behindPier(stage, now);
        drawGull(stage, now);
        return now;
    }

    TradeShow.add('ferry', {
        title: 'Two ferries',
        get cell() { return innerWidth < 1500 ? 3 : 4; },
        length: 6500,  // As LENGTH above
        rate: 60,

        async load(stage) {
            const {W, H, cell, home, state, mine, theirs, random, clamp, lerp} = stage, colors = state.colors = stage.light ? MORNING : DUSK;
            const horizon = state.horizon = Math.round(H * (W < H ? 0.38 : 0.44)), near = state.near = home.y + 10, first = home.y + 21, span = near - horizon;
            let unit = Math.min(H * 0.36, W * 0.4) / FERRY.wide;  // A pixel of a ferry, in cells. It has an even size where there is room for that.
            const even = Math.round(unit * cell) / cell;
            if (Math.abs(even - unit) < unit * 0.08) unit = even;
            state.unit = unit;
            // The pier ends right behind the larger one of the two.
            const widest = Math.max(mine.w, theirs.w) / 2, pierEnd = state.pierEnd = Math.min(W - 16, home.x + Math.round(Math.max(24, widest + 14)));
            const pan = state.pan = Math.min(pierEnd + 8, Math.floor((FASTEST * (MEET - OUT - SOFT)) / 1000 / cell));
            state.fastest = Math.min(1.12, (FASTEST * (MEET - OUT - SOFT)) / 1000 / cell / pan);  // How much the closest water moves with the camera

            // Where the ferries wait, meet and go. In a narrow window they wait behind the pier.
            const half = (FERRY.wide / 2) * unit, dockX = Math.min(pierEnd + half - 3, W - unit * 40), at = (x, y) => ({x, y, near: (y - horizon) / span});
            state.push = clamp(W - half - 1 - dockX, 0, 6);
            state.dock = at(dockX, dockX - half < pierEnd - 8 ? home.y - 9 : home.y + 1);
            // They meet in front of the lighthouse, the own one a little farther away.
            state.house = paintLighthouse(stage, colors, Math.round(horizon * 0.68));
            const middle = Math.round(clamp(W * 0.8 - pan * ROCK, W * 0.48, W * 0.6)), high = state.house.art.height;
            state.houseX = middle + Math.round(pan * ROCK);
            state.house.y = Math.round(horizon + span * ROCK) - high + 2;
            state.close = at(middle + (APART / 2) * unit, home.y + 4);
            state.far = at(middle - (APART / 2) * unit, home.y + 4 - Math.round(H * 0.025));
            const last = state.last = {near: W < H ? 0.045 : 0.1}, tail = sizeAt(state, away(state, LENGTH)) * half;
            last.x = Math.min(W - tail - 1, Math.max((state.houseX + high * 0.12 + W) / 2, state.houseX + high * 0.12 + tail + 3));
            state.homeward = state.close.x + pan * Math.min(state.fastest, state.close.near) - dockX;
            state.buoyX = W * (state.close.x + 46 * unit < W * 0.9 ? 0.93 : 1.2) + pan * BUOY;  // Not in a narrow window, where it would be behind the ferry
            const drift = state.drift = [0], step = (t) => camera(state, t + 10) - camera(state, t);
            for (let t = 0; t < PART + 20; t += 10) drift.push(drift[drift.length - 1] + step(t) * lerp(state.dock.near, state.far.near, glide(t + 5, SAIL + 80, MEET, 600)));
            state.advance = state.far.x - dockX + drift[Math.round(PART / 10)];
            // After they met, it swims at an even speed, which looks slower far away. The rest of its way is the camera.
            const [swum, shifted] = [[0], [0]];
            for (let t = PART; t <= LENGTH; t += 10) {
                shifted.push(shifted[shifted.length - 1] - step(t) * away(state, t));
                swum.push(swum[swum.length - 1] + 10 * swell(clamp((t - PART) / 420)) * sizeAt(state, away(state, t)) ** 2);
            }
            const until = (LENGTH - PART) / 10, speed = (last.x - state.far.x - shifted[until]) / swum[until];
            state.calm = speed * sizeAt(state, away(state, LENGTH)) ** 2;
            state.track = swum.map((way, i) => state.far.x + shifted[i] + way * speed);

            state.sunX = Math.round(W * 0.215);
            state.sky = paintSky(stage, colors, horizon, W + Math.ceil(pan * 0.04) + 2);
            state.sun = paintSun(stage, colors);
            state.streaks = paintStreaks(stage, colors, horizon, state.sky.width);
            state.clouds = paintClouds(stage, colors, horizon);
            state.town = paintTown(stage, colors, horizon);
            // The rows of the sea: close together at the horizon, wide apart in front
            const lines = [], count = clamp(Math.round((home.y + 2 - horizon) / 6), 7, 16);
            for (let i = 0; i < count; i += 1) lines.push(horizon + 1 + (home.y + 2 - horizon) * (i / count) ** 1.5);
            lines.push(home.y + 2, near);
            for (let y = first, gap = 9; y < H + 6; y += gap, gap += 2) lines.push(y);
            state.rows = lines.map((y, i) => Object.assign(waveRow(stage, colors, y, (y - horizon) / span, Math.ceil((lines[i + 1] ?? y + 16) - y + 9)), {front: y >= first - 1}));
            state.buoy = paintBuoy(stage, colors);
            state.pier = paintPier(stage, colors, pierEnd, H);
            state.post = paintPost(stage, colors, Math.round(H * 0.2));
            state.postX = Math.max(3, Math.round(home.x - widest - 26));
            state.flagSeen = state.postX + 3 > pan;
            state.glows = [0, 1, 2, 3, 4, 5, 6].map((n) => glowOf(stage, (stage.light ? 3 : 9) + n * 3.2, n > 2 ? colors.core : colors.lamp, colors.lamp));
            const pen = stage.context(stage.canvas(W, H)), picture = pen.createImageData(W, H);
            state.light = {pen, picture, pixels: new Uint32Array(picture.data.buffer), beam: number(stage, colors.beam), core: number(stage, colors.core)};
            state.light.glares = Array.from({length: 13}, (_, n) => glowOf(stage, 4 + (n / 12) * H * 0.055, colors.core, colors.glare));

            const lapras = await stage.sprite(131), full = FERRY.wide * unit * (cell / 2), scales = [];
            for (let wide = full; wide > full * 0.2; wide -= 2) scales.push(wide / full);
            state.boats = !lapras;
            state.gulls = GULL.map((rows) => paintGull(stage, colors, rows));
            state.ferries = [buildFerry(stage, colors, lapras, mine, true, scales), buildFerry(stage, colors, lapras, theirs, false, [1])];

            const splash = (t, x, y, share, count2, power) => ({at: t, x, y, near: share, bits: Array.from({length: count2}, (_, i) => {
                const side = (i / (count2 - 1)) * 2 - 1;
                return {x: side * 6, side: side * power * (0.5 + random() * 0.5), up: power * (0.7 + random() * 0.7) * (1.2 - Math.abs(side) * 0.5), size: random() < 0.4 ? 2 : 1};
            })});
            state.splashes = [splash(ABOARD, dockX, state.dock.y - 1, 1, 16, 2.8), splash(THUD, home.x, home.y - 1, 1, 18, 2.4)];
            state.wake = [];
            for (let t = SAIL; t < LENGTH - 200; t += 26) for (const one of [scene(stage, t).own, scene(stage, t).theirs]) if (one.speed > 0.06) state.wake.push({
                at: t, x: one.x - one.ferry.way * (14 + random() * 18) * unit * one.size, y: one.y + random() * 4 * one.size, near: Math.min(state.fastest, one.near), cam: camera(state, t), size: one.size, color: one.ferry.trail,
            });
        },

        play(stage, t) {
            const {state, home, span, ease, lerp, mine, theirs} = stage, {unit} = state, {own, theirs: coming} = paint(stage, t);
            if (t < ABOARD) {
                const part = span(t, LEAP, ABOARD), up = arc(span(t, HOP, HOP + 240)) * 8, bend = arc(span(t, LEAP - 130, LEAP + 30)) * 0.18 + arc(span(t, HOP + 230, HOP + 330)) * 0.1;
                const [x, y] = [lerp(home.x, own.x + own.ferry.seat[0] * unit, part), lerp(home.y, own.y + own.ferry.seat[1] * unit, part) - up - arc(part) * (18 + stage.H * 0.08)];
                shadow(stage, Math.round(x), mine.w, 1 - 0.6 * arc(part) - up * 0.03);
                const how = {scale: lerp(1, own.ferry.scale, part), flip: t > LEAP - 110, high: 1 - bend + 0.08 * arc(part), wide: 1 + bend * 0.7};
                stage.pokemon(mine, x, y, how);
                stage.pokemon(own.ferry.jumper, x, y, {...how, alpha: part});  // The light line around it grows.
            }
            if (t >= HOME + 40) {  // The new one, from its Lapras to the pier
                const part = span(t, HOME + 40, THUD), k = lerp(part, ease.inOut(part), 0.35), land = t > THUD ? Math.exp(-(t - THUD) / 110) * Math.cos((t - THUD) / 58) : 0, end = theirs.isBall ? 0.5 : 1;
                const [x, y] = [lerp(coming.x + coming.ferry.seat[0] * unit, home.x, k), lerp(coming.y + coming.ferry.seat[1] * unit, home.y, k) - arc(part) * (16 + stage.H * 0.1)];
                shadow(stage, Math.round(x), theirs.w * end, 1 - 0.6 * arc(part));
                const how = {scale: lerp(coming.ferry.scale, end, k), high: (1 + 0.1 * arc(part)) * (1 - 0.2 * land), wide: (1 - 0.06 * arc(part)) * (1 + 0.13 * land)};
                stage.pokemon(theirs, x, y, how);
                stage.pokemon(coming.ferry.jumper, x, y, {...how, alpha: 1 - part});
            }
        },

        still(stage) {
            paint(stage, LENGTH);
            shadow(stage, stage.home.x, stage.theirs.w * (stage.theirs.isBall ? 0.5 : 1));
        },

        rest(stage, t) {
            paint(stage, LENGTH + t);
            shadow(stage, stage.home.x, stage.theirs.w * (stage.theirs.isBall ? 0.5 : 1));
        },
    });
})();
