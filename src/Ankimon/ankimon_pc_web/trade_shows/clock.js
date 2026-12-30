// At the stroke of twelve: the hand of an old tower clock jumps to twelve, and the two doors beside the dial
// spring open. Like the figures of a clock, both Pokémon ride out on a rail. Where they meet, time stops: they
// bow, and each gives the other a light. With the next tick a turntable lets them change sides. One rides away
// through the other door, the new one comes to the front. It is midnight in dark mode, noon in light mode.
(() => {
    'use strict';

    // Six colors each: the line, dark, shade, middle, light, shine
    const GOLD = ['#4a2412', '#8f4f1c', '#c07d28', '#e8b03e', '#ffd768', '#fff6c4'];
    const NIGHT = {
        sky: ['#071119', '#0a1d28', '#10333d', '#1d5157', '#3f7f76', '#8fb78c'], star: ['#5f9b98', '#e8f4d8'],
        disc: ['#d9c48c', '#f3e2ab', '#fff8d6'], halo: '#3a7a70', cloud: ['#0d2a34', '#164049', '#2b6466'], hill: '#123840',
        town: ['#0a1c24', '#12303a', '#1d4850'], pane: '#ffc65c',
        stone: ['#1d1420', '#33243a', '#443150', '#574164', '#70567a', '#9a7b96'],
        roof: ['#0c2224', '#174341', '#23655c', '#338776', '#59b094', '#a9e0b8'],
        floor: ['#2b1d31', '#4a3450', '#5b4260', '#6f5272'],
        glow: ['#5a2413', '#8a3d16', '#bf641c', '#e8932e', '#ffc052', '#ffe58e'],
        enamel: ['#a5642a', '#d99a45', '#f2c46a', '#ffe19a', '#fff0bf', '#fffbe2'],
        mark: ['#3a1c14', '#5b2c1a', '#5b2c1a', '#6d3820', '#6d3820', '#8a4a2a'], lit: ['#a02a18', '#d8431f', '#d8431f', '#f0602c', '#f0602c', '#ffa060'],
        hand: ['#0b1026', '#15224a', '#1d3168', '#2b4a92', '#4f7ccc', '#a9ccff'],
        back: ['#2c120d', '#4c2012', '#6a3015', '#8a451b', '#ae6224', '#d88a35'],
        copper: ['#3d1410', '#7a2f1f', '#a84c2c', '#cf7142', '#f09b62', '#ffd2a0'],
        gold: GOLD, niche: ['#3a1512', '#7d3415', '#c96b22', '#f5a83c', '#ffd977'],
        hush: '#050c13', ring: '#ffe9a0', warm: '#ffb347', dust: ['#ffd768', '#fff6c4'],
    };
    const DAY = {
        sky: ['#2f93b8', '#49abc6', '#74c6d2', '#a6dfdc', '#d6f0e2', '#fdf3d8'], star: ['#fff', '#fff'],
        disc: ['#ffe9a0', '#fff0b4', '#fffce8'], halo: '#fdf6d2', cloud: ['#b9dfe2', '#e6f6f0', '#ffffff'], hill: '#7fc0b4',
        town: ['#a8694e', '#c98767', '#e8b48a'], pane: '#5b7f94',
        stone: ['#7a5a48', '#b8977a', '#d3b795', '#ead4b0', '#f8e9c9', '#fffaea'],
        roof: ['#123f45', '#1c6663', '#2d8a7e', '#47ab97', '#83d0b0', '#d3f3d4'],
        floor: ['#b38f74', '#d8bd99', '#e8d2ae', '#f6e6c6'],
        glow: ['#0b2a33', '#0f3740', '#15474f', '#1f5b61', '#2f7475', '#4b918b'],
        enamel: ['#b79a72', '#dcc79f', '#f1e4c4', '#fdf6e0', '#fffdf4', '#ffffff'],
        mark: ['#12344a', '#1b4a66', '#1b4a66', '#225a7a', '#225a7a', '#3b7ea0'], lit: ['#9c2a20', '#d8432c', '#d8432c', '#f0643c', '#f0643c', '#ffa27a'],
        hand: ['#4a0f1c', '#8f1f30', '#b52d3c', '#d8454c', '#f27a72', '#ffc9b4'],
        back: ['#0c262c', '#3c4632', '#5f6236', '#877f3e', '#b09d4b', '#d8c468'],
        copper: ['#4a1c14', '#8f3f28', '#bd5f3a', '#e08852', '#f8b27a', '#ffe0b8'],
        gold: GOLD, niche: ['#3f2a2c', '#6d4437', '#a56e48', '#d9a35c', '#ffdc96'],
        hush: '#2c5f72', ring: '#fffbe0', warm: '#ffd27a', dust: ['#ffffff', '#ffe9a0'],
    };
    // When each part begins, in milliseconds. A tick is every half a second. Twelve is on the third one, and a
    // door opens with the first two strokes of the bell. Time stops where the bell hangs highest, just before a tick.
    const [TWELVE, STRIKE, OUT, NEXT, RIDE, STOP, GO, TURN, LEAVE, LOOK, SHUT, COME, HOME] =
        [350, 1100, 1350, 1850, 2080, 2840, 4040, 4100, 4900, 5320, 5660, 5720, 6320];
    const LENGTH = 6850, PULL = 420, HELD = GO - STOP;
    const TAU = Math.PI * 2;
    // Numbers that come out the same each time, so that the tower can be painted twice, once with twice the detail
    const lots = (seed) => () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    // Birds as they fly to the right (wings up, level, down), and one that sits. w white, s its shade, b beak, k eye, l line
    const DOVE = {
        fly: [
            ['....ww......', '....wws.....', '.....wws....', 'w...wwwwww..', 'wwwwwwwwwkb.', '.sswwwwws...', '....ss......'],
            ['............', 'w......www..', 'wwwwwwwwwkb.', '.swwwwwws...', '..swwwws....', '...sss......', '............'],
            ['............', 'w......www..', 'wwwwwwwwwkb.', '.sswwwwss...', '...wwws.....', '...wws......', '...ws.......'],
        ],
        sit: ['....ww..', '...wwkb.', '..wwww..', '.wwwww..', 'wwswws..', 's.sss...', '...b....'],
    };
    const OWL = ['.b......b.', '.bbbbbbbb.', '.bwwbbwwb.', 'bbwkbbkwbb', 'bbwwoowwbb', 'bbbboobbbb', 'bdlllllldb', 'bdlldlldlb', '.dllllllb.', '..o.oo.o..'];
    const OWLS = {b: '#9a5f3c', w: '#fff3d0', k: '#2a1518', o: '#f2a73c', d: '#6d3f2c', l: '#d9a878'};

    const angleOf = (y, x) => {  // Much faster than Math.atan2, and close enough for a tooth
        const [a, b] = [Math.abs(x), Math.abs(y)], q = a > b ? b / a : a / (b || 1e-9), s = q * q;
        let angle = ((-0.0464964749 * s + 0.15931422) * s - 0.327622764) * s * q + q;
        if (b > a) angle = 1.57079637 - angle;
        if (x < 0) angle = Math.PI - angle;
        return y < 0 ? -angle : angle;
    };

    // ---------------- The works ----------------
    // The dial is a ring with its middle open. All of it is measured in parts of which the dial has 50 from
    // its middle to its edge, and drawn cell by cell, so that lines stay one cell wide at any distance.
    const PITCH = 1.6;  // The size of a tooth. Wheels only fit into each other if it is the same for all.
    // Each wheel: teeth, spokes, colors, and what turns it: a wheel it reaches into at an angle, or one on the same axle
    const WHEELS = [
        {teeth: 24, spokes: 5, metal: 'gold', x: 0, y: 0},
        {teeth: 12, spokes: 4, metal: 'copper', by: 0, at: -38},
        {teeth: 16, spokes: 4, metal: 'copper', by: 0, at: 157},
        {teeth: 32, spokes: 6, metal: 'back', axle: 1},
        {teeth: 14, spokes: 4, metal: 'back', by: 3, at: 109},
        {teeth: 28, spokes: 6, metal: 'back', axle: 2},
        {teeth: 12, spokes: 3, metal: 'back', by: 5, at: -69},
    ];
    for (const wheel of WHEELS) {
        wheel.r = (wheel.teeth * PITCH) / 2;
        const from = WHEELS[wheel.by ?? wheel.axle];
        [wheel.rate, wheel.phase] = [1, 0];
        if (!from) continue;
        if (wheel.axle !== undefined) { Object.assign(wheel, {x: from.x, y: from.y, rate: from.rate, phase: 0.2}); continue; }
        const at = (wheel.at / 180) * Math.PI;
        Object.assign(wheel, {x: from.x + Math.cos(at) * (from.r + wheel.r), y: from.y + Math.sin(at) * (from.r + wheel.r), rate: (-from.rate * from.teeth) / wheel.teeth});
        // Where the two touch, a tooth of one has to stand in a gap of the other.
        const tooth = ((at - from.phase) * from.teeth) / TAU;
        wheel.phase = at + Math.PI - ((0.5 - tooth) * TAU) / wheel.teeth;
    }
    // The order from the back to the front. A thing is in front of all with a smaller number, and throws a shadow on them.
    const [LIGHT, ROD, RING, MARKS, LITS, RIM, HOUR, MINUTE, SECOND, HUB, GEM] = [1, 10, 20, 21, 22, 23, 24, 25, 26, 27, 28];

    function makeWorks(stage, colors) {
        const {W, H, rgb, mix, clamp} = stage;
        const id = new Uint8Array(W * H), tone = new Float32Array(W * H);
        const sheet = stage.canvas(W, H), pen = stage.context(sheet), picture = pen.createImageData(W, H), out = new Uint32Array(picture.data.buffer);
        const pack = (color) => { const [r, g, b] = rgb(color); return ((255 << 24) | (b << 16) | (g << 8) | r) >>> 0; };
        const ramps = [];
        const ramp = (number, list) => { ramps[number] = list.map(pack); };
        const own = (color) => ['#10060a', mix(color, 'black', 0.55), mix(color, 'black', 0.25), color, mix(color, 'white', 0.35), '#ffffff'];
        ramp(LIGHT, colors.glow);
        WHEELS.forEach((wheel, i) => { wheel.id = wheel.metal === 'back' ? 2 + i : 12 + i; ramp(wheel.id, colors[wheel.metal]); });
        for (const [number, name] of [[ROD, 'gold'], [ROD + 1, 'gold'], [RING, 'enamel'], [MARKS, 'mark'], [LITS, 'lit'], [RIM, 'gold'], [HOUR, 'hand'], [MINUTE, 'hand'], [SECOND, 'lit'], [HUB, 'gold']]) ramp(number, colors[name]);
        ramp(GEM, own(stage.mine.color));
        ramp(GEM + 1, own(stage.theirs.color));
        const BAYER = new Float32Array(16).map((_, i) => stage.dither(i & 3, i >> 2));
        let [mx, my, size, x0, y0, x1, y1] = [0, 0, 1, 0, 0, 0, 0];

        // Go through every cell near a thing. `test` gives its brightness from 0 to 1 there, or -1 where it isn't.
        // What is in front comes first and keeps its cells, so that nothing is worked out twice.
        function shape(number, x, y, reach, test) {
            const [left, right] = [Math.max(x0, Math.floor(mx + (x - reach) * size)), Math.min(x1, Math.ceil(mx + (x + reach) * size))];
            const [top, bottom] = [Math.max(y0, Math.floor(my + (y - reach) * size)), Math.min(y1, Math.ceil(my + (y + reach) * size))];
            for (let row = top; row < bottom; row += 1) {
                const dy = (row + 0.5 - my) / size - y;
                for (let column = left; column < right; column += 1) {
                    const i = row * W + column, across = (column + 0.5 - mx) / size;
                    if (id[i] || across * across + (dy + y) * (dy + y) > 2500) continue;
                    const value = test(across - x, dy);
                    if (value >= 0) { id[i] = number; tone[i] = value; }
                }
            }
        }
        // Brushed metal: two bright beams across it, which stay where the light is while the wheel turns
        const sheen = (angle) => 0.46 + 0.4 * Math.cos(2 * (angle + 0.95));

        function gear({id: number, x, y, r, teeth, spokes, rate, phase}, turn) {
            const [tip, root] = [r + PITCH * 0.95, r - PITCH * 1.1], rim = root - PITCH * 1.5, hub = Math.max(2.6, r * 0.24);
            const turned = phase + turn * rate, [tip2, hub2] = [tip * tip, hub * hub], fine = size > 2;
            const [perTooth, perSpoke] = [teeth / TAU, spokes / TAU];
            shape(number, x, y, tip, (dx, dy) => {
                const far = dx * dx + dy * dy;
                if (far > tip2) return -1;
                const angle = angleOf(dy, dx);
                if (far < hub2) return clamp(sheen(angle) + 0.1);
                const at = Math.sqrt(far);
                if (at > root) {
                    let part = (angle - turned) * perTooth;
                    part -= Math.round(part);
                    return Math.abs(part) < 0.33 - 0.17 * ((at - root) / (tip - root)) ? sheen(angle) : -1;
                }
                if (at > rim) return fine && Math.abs(at - rim - PITCH * 0.75) < 0.16 ? 0 : sheen(angle);
                let part = (angle - turned) * perSpoke;
                part = (part - Math.round(part)) / perSpoke;
                const bend = (at - hub) / (rim - hub) - 0.5;
                return Math.abs(at * Math.sin(part)) < 0.85 + r * 0.012 + bend * bend * 3.4 ? Math.max(0, sheen(angle) - 0.12) : -1;
            });
        }

        // A hand with its ring and its tip. `up` is how far along it, `side` how far beside it.
        function hand(number, degrees, long, wide, eye, hole) {
            const [sin, cos] = [Math.sin((degrees * Math.PI) / 180), Math.cos((degrees * Math.PI) / 180)];
            const heavy = number === MINUTE;
            shape(number, 0, 0, long + 1, (dx, dy) => {
                const up = dx * sin - dy * cos, off = dx * cos + dy * sin, side = Math.abs(off), face = off < 0 ? 0.667 : 0.334;
                if (up > long || up < -11 || side > 6) return -1;
                const round = Math.sqrt((up - eye) ** 2 + side * side);
                if (round < hole) return -1;
                if (round < hole + wide * 1.25) return face;
                if (up > long - 9) return side < (long - up) * 0.36 && side < wide * 1.6 ? face : -1;
                if (up < -4) return heavy && (up + 8) ** 2 + side * side < 6.5 ? face : side < wide * 0.7 && up > -8 ? face : -1;
                return side < wide * (0.62 + 0.4 * clamp(1 - up / long)) ? face : -1;
            });
        }

        return {
            // `x`, `y`: its middle in the window. `scale`: cells for each part. `beat`: the time in ticks.
            // `dim`: how much the light behind the wheels has gone out.
            draw(g, x, y, scale, {beat, minute, second, lit, glow = 0, bright = 1, dim = 0}) {
                [mx, my, size] = [x, y, scale];
                [x0, x1] = [Math.max(0, Math.floor(x - 51 * scale)), Math.min(W, Math.ceil(x + 51 * scale))];
                [y0, y1] = [Math.max(0, Math.floor(y - 51 * scale)), Math.min(H, Math.ceil(y + 51 * scale))];
                for (let row = y0; row < y1; row += 1) id.fill(0, row * W + x0, row * W + x1);
                // The wheels jump on with every tick, a bit too far, and rest until the next one.
                const step = Math.min(1, (beat - Math.floor(beat)) / 0.42);
                const turn = (Math.floor(beat) + stage.ease.back(step)) * (TAU / 24) * 1.5;

                shape(GEM, 0, 0, 2, (dx, dy) => (dx * dx + dy * dy < 2.4 ? 0.8 - (dx + dy) * 0.3 : -1));
                shape(HUB, 0, 0, 4, (dx, dy) => (dx * dx + dy * dy < 12 ? 0.6 - (dx + dy) * 0.12 : -1));
                const [sin, cos] = [Math.sin((second * Math.PI) / 180), Math.cos((second * Math.PI) / 180)];
                shape(SECOND, 0, 0, 45, (dx, dy) => {
                    const up = dx * sin - dy * cos, side = Math.abs(dx * cos + dy * sin);
                    return up < 45 && up > -13 && side < (up < -7 ? 1.25 : up > 34 && up < 38 ? 1.1 : 0.42) ? 0.667 : -1;
                });
                hand(MINUTE, minute, 42, 1.35, 29, 1.3);
                hand(HOUR, minute / 12, 27, 1.9, 17, 2);
                shape(RIM, 0, 0, 50, (dx, dy) => {
                    const far = dx * dx + dy * dy;
                    if (far > 2500 || far < 1130) return -1;
                    return far > 2100 || far < 1240 ? sheen(angleOf(dy, dx)) + 0.1 : -1;
                });
                for (let i = 0; i < 12; i += 1) {
                    const [sin, cos] = [Math.sin((i / 12) * TAU), Math.cos((i / 12) * TAU)], main = i % 3 === 0;
                    shape(i < lit || (lit > 11 && i === 0) ? LITS : MARKS, sin * 40, -cos * 40, 5, (dx, dy) => {
                        const up = Math.abs(dx * sin - dy * cos), side = Math.abs(dx * cos + dy * sin);
                        return (main ? up + side * 1.7 < 4.8 : up < 2.9 && side < 0.95) ? 0.5 : -1;
                    });
                }
                shape(RING, 0, 0, 50, (dx, dy) => {
                    const far = dx * dx + dy * dy;
                    return far < 1156 || far > 2116 ? -1 : 0.62 + glow - (dx + dy) * 0.006 - Math.abs(Math.sqrt(far) - 40) * 0.05;
                });

                WHEELS.slice(1, 3).forEach((wheel, i) => shape(GEM + i, wheel.x, wheel.y, 1.7, (dx, dy) => (dx * dx + dy * dy < 2.6 ? 0.75 - (dx + dy) * 0.3 : -1)));
                for (const wheel of [WHEELS[0], WHEELS[1], WHEELS[2]]) gear(wheel, turn);
                const swing = 0.17 * Math.sin(Math.PI * beat), [sx, sy] = [Math.sin(swing), Math.cos(swing)];
                shape(ROD + 1, 70 * sx, 70 * sy - 44, 7, (dx, dy) => {
                    const far = Math.sqrt(dx * dx + dy * dy);
                    if (far > 6.6) return -1;
                    return far < 1.9 ? 1 : far < 2.9 || Math.abs(dy) < 0.75 ? 0 : dy < 0 ? 0.85 - (dx + dy) * 0.05 : 0.4 - dx * 0.05;
                });
                shape(ROD, 0, 0, 36, (dx, dy) => (Math.abs(dx * sy - (dy + 44) * sx) < 0.75 ? 0.5 : -1));
                for (const wheel of [WHEELS[3], WHEELS[5], WHEELS[4], WHEELS[6]]) gear(wheel, turn);
                shape(LIGHT, 0, 0, 40, (dx, dy) => {
                    if (dx * dx + dy * dy > 1600) return -1;
                    const beam = Math.abs(((dx * 0.8 - dy * 0.6 + 60) % 17) - 8.5) < 3.2 && dx + dy < 24 ? 0.1 : 0;
                    return clamp(1 - Math.sqrt((dx + 9) ** 2 + (dy + 13) ** 2) / 46 + beam + glow) * bright;
                });

                // Light, lines and shadows come from what is next to what.
                const [near, wide] = [Math.max(1, Math.round(size * 0.9)), size > 2.4], under = near * W + near;
                for (let row = y0; row < y1; row += 1) {
                    for (let column = x0; column < x1; column += 1) {
                        const i = row * W + column, one = id[i];
                        if (!one) { out[i] = 0; continue; }
                        let value = (one === LIGHT ? 0 : 1) + tone[i] * (one === LIGHT ? 5 : 3) + BAYER[(row & 3) * 4 + (column & 3)];
                        if (!wide && one > LIGHT && one < ROD) value = id[i + W] < one || id[i + 1] < one ? 0 : 1;
                        else if (row >= y0 + 2 && row < y1 - 2 && column >= x0 + 2 && column < x1 - 2) {
                            if (row - near >= y0 && column - near >= x0 && id[i - under] > one && (wide || one !== LIGHT)) value -= wide ? 1.7 : 1;
                            if (one > LIGHT) {
                                const lit = id[i - W] < one || id[i - 1] < one;
                                if ((id[i + W] < one || id[i + 1] < one) && !(lit && one >= RING && one <= RIM)) value = 0;  // No dotted line where a ring goes over from light to dark
                                else if (lit) value = Math.max(value, wide ? 5 : 4);
                                else if (wide && (id[i + 2 * W] < one || id[i + 2] < one)) value = 1;
                                else if (wide && (id[i - 2 * W] < one || id[i - 2] < one)) value = 4;
                            }
                        }
                        if (dim && (one < RING || one >= GEM)) value *= 1 - dim * (one === LIGHT ? 0.62 : 1);  // Only their shapes are left.
                        out[i] = ramps[one][value < 0 ? 0 : value > 5 ? 5 : value | 0];
                    }
                }
                pen.putImageData(picture, 0, 0, x0, y0, x1 - x0, y1 - y0);
                g.drawImage(sheet, x0, y0, x1 - x0, y1 - y0, x0, y0, x1 - x0, y1 - y0);
            },
        };
    }

    // ---------------- The tower ----------------
    // Where everything is. The doors fit the larger of the two, so nothing is ever cut off.
    function measure({W, H, home, mine, theirs, clamp}) {
        const k = clamp(Math.min(H / 240, W / 240), 0.62, 1.25), x = home.x;
        const [wide, high] = [Math.max(mine.w, theirs.w), Math.max(mine.h, theirs.h)];
        const depth = Math.round(26 * k), sill = home.y - depth;
        const doorW = 2 * Math.round(clamp(wide * 0.9 + 8, 48 * k, Math.min(W * 0.3, H * 0.37)) / 2);
        let small = Math.min(0.86, (doorW - 6) / wide);
        const doorH = Math.round(clamp(high * small + 9, doorW * 1.08, sill * 0.56));
        small = Math.min(small, (doorH - 6) / high);
        const room = W / 2 - doorW / 2 - 4;
        const side = Math.min(H * 0.2, W * 0.27) + 14 + doorW / 2 < room;  // Is there room for the dial between the doors?
        const R = Math.round(Math.min(H * 0.2, 50 * k, W * (side ? 0.27 : 0.245)));
        const dx = Math.round(side ? R + 14 + doorW / 2 : room), doorTop = sill - doorH;
        const inner = dx - doorW / 2 - 5;
        const dialY = side ? Math.round(sill - 16 * k - R) : Math.round(doorTop - 9 - Math.sqrt(Math.max(0, R * R - inner * inner)));
        // How large they are where they meet, and how far from the middle
        const both = (mine.w + theirs.w) / 4, scale = Math.min(1, (W / 2 - 5 - 8 * k) / (both + wide / 2)), ex = Math.round(both * scale + 8 * k);
        const ey = Math.round(11 * k);
        const [across, down] = [dx + doorW / 2 + Math.round(12 * k), Math.round(6 * k) + depth];
        const low = (column) => sill + Math.round(down * Math.sqrt(Math.max(0, 1 - Math.abs((column - x) / across) ** 2.6)));  // The front edge of the floor
        // Which of the two passes in front on the turntable: the one that hides less of the other
        const hides = (one, other) => Math.min(1, one.w / other.w) * clamp((one.h - 2 * ey) / other.h);
        return {
            W, H, low, k, x, wide, high, depth, sill, doorW, doorH, doorTop, small, side, R, dx, dialY, scale, ex, ey, yc: home.y - ey, front: home.y + Math.round(6 * k),
            mineInFront: hides(mine, theirs) < hides(theirs, mine), times: 1, n: (value) => Math.max(1, Math.round(value * k)),
        };
    }

    // The same with every length twice as long, for the beginning, where we are twice as close
    function twice(at) {
        const near = {...at, times: 2, n: (value) => 2 * at.n(value), low: (column) => 2 * at.low(column / 2)};
        for (const key of ['W', 'H', 'k', 'x', 'depth', 'sill', 'doorW', 'doorH', 'doorTop', 'R', 'dx', 'dialY', 'ex', 'ey', 'yc', 'front']) near[key] *= 2;
        return near;
    }

    function paintSky(stage, at, colors) {
        const {W, H, light, random, dither} = stage;
        const sheet = stage.sky(colors.sky.map((color, i) => [i / (colors.sky.length - 1), color]), Math.round(H * 0.86));
        const far = stage.canvas(W, H), pen = stage.context(far);
        pen.fillStyle = colors.sky[5];
        pen.fillRect(0, 0, W, H);
        pen.drawImage(sheet, 0, 0);
        const dot = (x, y, color, w = 1, h = 1) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), w, h); };
        if (!light) for (let i = 0; i < W * 0.5; i += 1) {
            const [x, y] = [Math.floor(random() * W), Math.floor(random() ** 1.4 * H * 0.6)];
            dot(x, y, colors.star[i % 4 ? 0 : 1]);
            if (i % 19 === 0) for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) dot(x + a, y + b, colors.star[0]);
        }
        // The moon or the sun, at its highest point: right behind the bell
        const [mx, my, mr] = [at.x, at.dialY - at.R - 25 * at.k, Math.min(46 * at.k, W * 0.32)];
        for (let y = -mr * 2.4; y <= mr * 2.4; y += 1) for (let x = -mr * 2.4; x <= mr * 2.4; x += 1) {
            const away = Math.hypot(x, y), [px, py] = [Math.round(mx + x), Math.round(my + y)];
            if (away < mr) {
                const crater = !light && [[-0.62, 0.1, 0.17], [-0.5, -0.32, 0.1], [0.66, -0.12, 0.14], [0.72, 0.28, 0.1], [-0.78, 0.36, 0.08]].some(([a, b, r]) => Math.hypot(x - a * mr, y - b * mr) < mr * r);
                dot(px, py, colors.disc[crater ? 0 : (away / mr - 0.74) * 3.4 > dither(px, py) ? 1 : 2]);
            } else {
                const share = (away - mr) / (mr * 1.4), glow = share < 0.16 ? 0.72 : share < 0.42 ? 0.42 : 0.2 * (1 - share);
                if (glow > dither(px, py)) dot(px, py, colors.halo);
            }
        }
        // Hills, and the roofs of the town far below
        for (let x = 0; x < W; x += 1) {
            const up = Math.round(H * 0.05 * (1.5 + Math.sin(x / 33 + 1) + 0.5 * Math.sin(x / 13)));
            dot(x, H * 0.8 - up, colors.hill, 1, H);
        }
        for (const [row, y, size] of [[0, 0.79, 0.8], [1, 0.88, 1.2]]) {
            let x = -6;
            while (x < W) {
                const wide = Math.round((13 + random() * 12) * at.k * size), high = Math.round((9 + random() * 14) * at.k * size), top = Math.round(H * y) - high, peak = Math.round(wide * 0.4);
                dot(x, top, colors.town[row], wide, H); dot(x, top, colors.town[row + 1], 1, H);
                for (let i = 0; i < peak; i += 1) { const w = Math.round((wide + 4) * (i + 1) / peak); dot(x + wide / 2 - w / 2, top - peak + i, colors.town[row + 1], w, 1); dot(x + wide / 2 - w / 2, top - peak + i, colors.town[row], 2, 1); }
                for (let wy = top + 4; wy < H; wy += 8) for (let wx = x + 3; wx < x + wide - 3; wx += 6) if (random() < 0.4) dot(wx, wy, colors.pane, 2, 3);
                x += wide + 1;
            }
        }
        return far;
    }

    // Three clouds as one picture that drifts by. It is twice as wide as the window and comes round again.
    function paintClouds(stage, at, colors) {
        const {W, H, random} = stage, sheet = stage.canvas(W + 90, Math.round(H * 0.7)), pen = stage.context(sheet);
        const puffs = (left, top, size) => {
            const balls = [[0, 0, 7], [9, -5, 9], [20, -3, 8], [29, 1, 6], [-9, 2, 5], [38, 3, 4]].map(([x, y, r]) => [left + x * size, top + y * size, r * size]);
            colors.cloud.forEach((color, i) => {
                pen.fillStyle = color;
                for (const [x, y, r] of balls) for (let dy = -Math.ceil(r); dy <= 0 || dy < r * 0.45; dy += 1) {
                    if (dy > r * 0.45 - i * 2 * size || y + dy > top + 4 * size - i * 2.4 * size) continue;
                    const half = Math.sqrt(Math.max(0, (r - i * 0.9) ** 2 - dy * dy));
                    pen.fillRect(Math.round(x - half - i * 0.8), Math.round(y + dy - i * 0.6), Math.round(half * 2), 1);
                }
            });
        };
        [[0.06, 0.3, 0.9], [0.9, 0.42, 1.1], [0.32, 0.12, 0.6], [0.72, 0.08, 0.5]].forEach(([x, y, size]) => puffs(sheet.width * x + random() * 8, H * y, size * at.k));
        return sheet;
    }

    // Is a cell inside a doorway? The top is an arch.
    const inArch = (x, y, half, high) => Math.abs(x) <= half && (y >= half * 0.8 ? y <= high : (x / half) ** 2 + ((half * 0.8 - y) / (half * 0.8)) ** 2 <= 1);

    function paintTower(stage, at, colors) {
        const {dither, mix} = stage, random = lots(11), {W, H, n, k, x: cx, R, dialY, dx, doorW, doorH, doorTop, side} = at;
        const sheet = stage.canvas(W, H), pen = stage.context(sheet), [stone, roof, gold] = [colors.stone, colors.roof, colors.gold];
        const dot = (x, y, color, w = 1, h = 1) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); };

        // Blocks of stone, no two rows alike, darker to the right
        const wall = (left, top, right, bottom, dark = 0) => {
            [left, top, right, bottom] = [left, top, right, bottom].map(Math.round);
            dot(left, top, stone[3 - dark], right - left, bottom - top);
            const course = n(8);
            for (let y = top, row = 0; y < bottom; y += course, row += 1) {
                const high = Math.min(course, bottom - y);
                for (let x = left - (row % 2) * n(9); x < right;) {
                    const long = n(13 + random() * 9), from = Math.max(left, x), to = Math.min(right, x + long), luck = random();
                    if (to > from) {
                        if (luck < 0.2) dot(from, y, mix(stone[3 - dark], stone[4 - dark], 0.45), to - from, high);
                        else if (luck > 0.84) dot(from, y, mix(stone[3 - dark], stone[2 - dark], 0.6), to - from, high);
                        dot(from, y + high - 1, stone[2 - dark], to - from, 1);
                        dot(to - 1, y, stone[2 - dark], 1, high);
                        if (luck < 0.5) dot(from, y, mix(stone[3 - dark], stone[4 - dark], 0.8), Math.max(1, (to - from) * 0.6), 1);
                    }
                    x += long;
                }
            }
            for (let y = top; y < bottom; y += 1) for (let x = Math.round(right - (right - left) * 0.24); x < right; x += 1) {
                if (0.75 * (1 - (right - x) / ((right - left) * 0.24)) > dither(x, y)) dot(x, y, stone[2 - dark]);
            }
        };
        // A ledge that stands out, with little teeth and its shadow on the wall
        const ledge = (left, right, y, high = 5) => {
            const h = n(high);
            dot(left, y, stone[0], right - left, h + 1);
            dot(left, y, stone[5], right - left, 1);
            dot(left, y + 1, stone[4], right - left, h - 2);
            dot(left, y + h - 1, stone[2], right - left, 1);
            for (let x = left + n(3); x < right - n(3); x += n(5)) { dot(x, y + h + 1, stone[4], n(3), n(2)); dot(x + n(3) - 1, y + h + 1, stone[1], 1, n(2)); }
            for (let x = Math.round(left) + 1; x < right - 1; x += 1) for (let i = 0; i < n(3); i += 1) if (0.55 > dither(x, i)) dot(x, y + h + 1 + n(2) + i, stone[1]);
        };
        // A roof of round tiles, wider at its foot, with a golden ridge
        const tiles = (middle, y, top, foot, high) => {
            for (let i = 0; i <= high; i += 1) {
                const share = i / high, half = Math.round(top + (foot - top) * share ** 1.7), py = Math.round(y - high + i), row = Math.floor(i / n(4)), into = i % n(4);
                for (let x = -half; x <= half; x += 1) {
                    const tile = ((x + n(6) * 60 + (row % 2) * n(3)) % n(6)) / n(6), lit = x / half;
                    let tone = 3 - (lit > 0.35 ? 1 : 0) + (lit < -0.45 ? 1 : 0) - (0.4 * lit + 0.4 > dither(x, py) ? 1 : 0);
                    if (into === n(4) - 1) tone -= Math.abs(tile - 0.5) < 0.34 ? 2 : 1; else if (tile < 0.16) tone -= 1; else if (into === 0 && tile < 0.6) tone += 1;
                    if (Math.abs(x) === half) tone = lit < 0 ? 5 : 0;
                    dot(middle + x, py, roof[Math.max(0, Math.min(5, tone))]);
                }
            }
            dot(middle - top - 2, y - high - n(2), gold[0], top * 2 + 5, n(2) + 1);
            dot(middle - top - 1, y - high - n(2), gold[4], top * 2 + 3, 1);
            dot(middle - top - 1, y - high - n(2) + 1, gold[2], top * 2 + 3, Math.max(1, n(2) - 1));
        };
        const knob = (x, y, r) => {  // A golden ball
            for (let b = -r; b <= r; b += 1) for (let a = -r; a <= r; a += 1) if (Math.hypot(a, b) < r + 0.4) dot(x + a, y + b, gold[Math.hypot(a, b) > r - 0.6 && a + b > 0 ? 0 : a + b < -r * 0.5 ? 5 : a + b > r * 0.5 ? 2 : 3]);
        };

        // The wings with the doors
        const wing = doorW / 2 + n(9), wingTop = doorTop - n(9), roofHigh = n(17);
        at.ridge = Math.round(wingTop - roofHigh - n(2));
        at.ridgeHalf = Math.round(wing * 0.62);
        for (const way of [-1, 1]) {
            const middle = cx + way * dx;
            wall(middle - wing, wingTop, middle + wing, H, 0);
            tiles(middle, wingTop, at.ridgeHalf, wing + n(3) - 1, roofHigh);
            ledge(middle - wing - n(3), middle + wing + n(3), wingTop, 4);
            knob(middle + way * at.ridgeHalf, at.ridge - n(3), n(3));
        }
        // The belfry: two pillars, a round arch with the sky in it, and a green dome
        const [bell, bay] = [n(25), R + n(9)], crown = dialY - R - n(8), arch = Math.min(n(34), crown - n(4));
        at.bellTop = Math.round(crown - arch + n(3));
        at.bellHigh = Math.max(9, Math.round(Math.min(arch * 0.62, 24 * k)));
        const archHalf = n(16);
        for (let y = crown - arch - n(7); y < crown; y += 1) for (let x = -bell; x <= bell; x += 1) {
            if (inArch(x, y - (crown - arch), archHalf, arch)) continue;
            const edge = inArch(x - 1, y - (crown - arch), archHalf, arch) || inArch(x + 1, y - (crown - arch), archHalf, arch) || inArch(x, y + 1 - (crown - arch), archHalf, arch);
            const tone = x === -bell || (Math.abs(x) > archHalf && Math.abs(Math.abs(x) - archHalf - n(4)) < 0.6 && x < 0) ? 5 : x === bell || edge ? 1 : x > bell - n(4) ? 2 : (y + n(7) * 50) % n(7) === 0 ? 2 : 4;
            dot(cx + x, y, stone[tone]);
        }
        dot(cx - archHalf, crown - arch + 1, gold[1], archHalf * 2, n(2));  // The beam that carries the bell
        dot(cx - archHalf, crown - arch + 1, gold[3], archHalf * 2, 1);
        tiles(cx, crown - arch - n(7), n(9), bell + n(4) - 1, n(26));
        ledge(cx - bell - n(4), cx + bell + n(4), crown - arch - n(8), 4);

        // The middle with the dial. With little room it stands on top of the storey with the doors.
        const base = side ? H : doorTop - n(9);
        if (!side) wall(cx - dx, base, cx + dx, H);
        wall(cx - bay, crown, cx + bay, base);
        for (const way of [-1, 1]) for (let y = crown + n(6), row = 0; y < base; y += n(9), row += 1) {  // The corners
            const wide = row % 2 ? n(5) : n(8), left = way < 0 ? cx - bay : cx + bay - wide;
            dot(left, y, stone[1], wide, n(9)); dot(left, y, stone[5], wide - 1, 1); dot(left, y + 1, stone[4], wide - 1, n(9) - 2);
            if (way > 0) dot(left + wide * 0.5, y + 1, stone[3], wide * 0.5 - 1, n(9) - 2);
        }
        ledge(cx - bay - n(4), cx + bay + n(4), crown - n(1), 6);
        if (!side) ledge(cx - dx - wing + 1, cx + dx + wing - 1, base, 4);
        // A sunk ring around the dial, and golden rays in the corners
        for (let y = -R - n(6); y <= R + n(6); y += 1) for (let x = -R - n(6); x <= R + n(6); x += 1) {
            const away = Math.hypot(x, y);
            if (away < R + n(4)) dot(cx + x, dialY + y, away > R + n(4) - 1.2 ? (x + y > 0 ? stone[5] : stone[0]) : away > R + n(1) ? stone[x + y > 0 ? 4 : 2] : stone[0]);
        }
        for (const [a, b] of side ? [[-1, -1], [1, -1], [-1, 1], [1, 1]] : [[-1, -1], [1, -1]]) {
            const [px, py] = [cx + a * (R * 0.94), dialY + b * (R * 0.9)];
            if (Math.hypot(px - cx, py - dialY) > R + n(8)) {
                for (let i = 0; i < 9; i += 1) { const angle = (i / 9) * TAU, long = i % 2 ? n(4) : n(6); for (let j = n(2); j < long; j += 1) dot(px + Math.cos(angle) * j, py + Math.sin(angle) * j, gold[j > n(4) ? 2 : 3]); }
                knob(px, py, n(2));
            }
        }
        // The frames of the doors, each with a stone in the color of the one who comes out there
        const half = doorW / 2;
        for (const [way, mon] of [[-1, stage.mine], [1, stage.theirs]]) {
            const middle = cx + way * dx, f = n(4);
            for (let y = -f; y <= doorH; y += 1) for (let x = -half - f; x <= half + f; x += 1) {
                if (inArch(x, y, half, doorH) || !inArch(x, y + f, half + f, doorH + f + 1)) continue;
                const rim = !inArch(x - 1, y + f, half + f, doorH + f + 1) || !inArch(x, y + f - 1, half + f, doorH + f + 1), end = !inArch(x + 1, y + f, half + f, doorH + f + 1);
                const inside = inArch(x + 1, y, half, doorH) || inArch(x - 1, y, half, doorH) || inArch(x, y + 1, half, doorH);
                dot(middle + x, doorTop + y, inside ? gold[x < 0 ? 4 : 2] : end ? stone[0] : rim ? stone[5] : y > half * 0.8 && Math.round(y) % n(9) === 0 ? stone[2] : stone[4]);
            }
            const gem = n(4), color = mon.color;
            for (let y = -gem - 1; y <= gem + 1; y += 1) for (let x = -gem - 1; x <= gem + 1; x += 1) {
                const away = Math.abs(x) + Math.abs(y);
                if (away <= gem + 1) dot(middle + x, doorTop - f + n(1) + y, away > gem ? gold[x + y > 0 ? 1 : 4] : x + y < -gem * 0.4 ? mix(color, 'white', 0.55) : x + y > gem * 0.4 ? mix(color, 'black', 0.35) : mix(color, 'black', 0));
            }
        }
        return sheet;
    }

    // The floor in front of the doors: half an ellipse with tiles, its edge, and the wall below it
    function paintFloor(stage, at, colors) {
        const {dither} = stage, {W, H, n, x: cx, sill, dx, doorW, front} = at;
        const sheet = stage.canvas(W, H), pen = stage.context(sheet), {floor, stone, gold} = colors;
        const dot = (x, y, color, w = 1, h = 1) => { pen.fillStyle = color; pen.fillRect(Math.round(x), Math.round(y), w, h); };
        const [rx, ry] = [dx + doorW / 2 + n(12), front - sill];
        const edge = n(9);
        for (let x = Math.max(0, Math.round(cx - rx)); x <= Math.min(W, cx + rx); x += 1) {
            const across = (x - cx) / rx, low = at.low(x);
            for (let y = low + edge; y < H; y += 1) {  // Below: in the shadow, with arches that carry the floor
                const deep = y - low - edge, column = ((x - cx + n(17) + n(34) * 40) % n(34)) - n(17), pillar = Math.abs(column) > n(13);
                const hollow = !pillar && deep > (column / n(13)) ** 2 * n(12) + n(1);
                dot(x, y, stone[hollow ? 0 : pillar && Math.abs(column) < n(14.5) ? 1 : deep < n(4) || (deep < n(9) && 0.5 > dither(x, y)) ? 1 : 2]);
            }
            for (let y = sill; y < low; y += 1) {
                const down = (y - sill) / ry, away = Math.hypot(across, down), turn = Math.atan2(down, across);
                // Tiles in rings, with a joint after each
                const ring = away * 4.2, slab = (turn / Math.PI) * 30 + (Math.floor(ring) % 2) / 2;
                let tone = ring % 1 < 0.13 || Math.abs((slab % 1) - 0.5) < 0.035 / Math.max(0.2, away) ? 1 : 2;
                if (tone === 2 && Math.floor(slab * 7 + Math.floor(ring) * 5) % 9 === 0) tone = 3;
                if (y < sill + 2) tone = 0;
                dot(x, y, floor[tone]);
            }
            const lamp = Math.abs(((x - cx + n(12) * 60 + n(6)) % n(12)) - n(6)) < n(2);
            for (let i = 0; i < edge; i += 1) {
                const share = i / edge;
                dot(x, low + i, i === 0 ? stone[5] : i === 1 ? stone[4] : share < 0.35 ? gold[share < 0.24 ? 4 : 2] : i === edge - 1 ? stone[0] : share > 0.45 && share < 0.86 && lamp ? stone[2] : stone[across > 0.6 ? 2 : 3]);
            }
        }
        return sheet;
    }

    // One leaf of a door: painted wood in the color of the Pokémon, iron bands, and half of a golden wheel
    function paintLeaf(stage, at, colors, mon) {
        const {mix, light} = stage, random = lots(5), half = at.doorW / 2, {doorH, n} = at, {gold} = colors;
        const sheet = stage.canvas(half, doorH), pen = stage.context(sheet);
        const base = mix(mon.color, light ? '#8a4f3c' : '#3a1b2c', light ? 0.25 : 0.35);
        const wood = [mix(base, 'black', 0.62), mix(base, 'black', 0.34), mix(base, 'black', 0.14), base, mix(base, 'white', 0.18)];
        const [board, wheel] = [n(8), n(11)], tones = Array.from({length: Math.ceil(half / board)}, () => 2 + Math.round(random()));
        for (let y = 0; y < doorH; y += 1) for (let x = 0; x < half; x += 1) {
            if (!inArch(half - x - 0.5, y, half, doorH)) continue;
            const rim = !inArch(half - x + 0.5, y, half, doorH) || !inArch(half - x - 0.5, y - 1, half, doorH), into = x % board;
            let tone = tones[Math.floor(x / board)] - (y > doorH * (0.66 + stage.dither(x, y) * 0.12) ? 1 : 0);
            if (into === 0) tone += 1; else if (into === board - 1) tone = 0;
            let color = wood[Math.max(0, tone)];
            const band = Math.min(Math.abs(y - Math.round(doorH * 0.3)), Math.abs(y - Math.round(doorH * 0.86)));
            if (band < n(2)) color = gold[y % 2 && band ? 2 : 3]; else if (band < n(2) + 1) color = wood[0];
            if (band === 0) color = into === n(4) ? gold[0] : gold[4];
            // The wheel stands in the middle of both leaves, and breaks in two when they open.
            const [wx, wy] = [half - x - 0.5, y - Math.round(doorH * 0.58)], away = Math.hypot(wx, wy), tooth = Math.cos(Math.atan2(wy, wx) * 10) > 0;
            if (away < wheel + (tooth ? n(2) : 0) + 1) {
                const metal = (away > wheel * 0.62 && away < wheel + (tooth ? n(2) : 0)) || away < wheel * 0.3 || (Math.abs(Math.sin(Math.atan2(wy, wx) * 2)) * away < n(2) && away < wheel);
                color = metal ? gold[wy - wx > wheel * 0.5 ? 2 : wy - wx < -wheel * 0.3 ? 4 : 3] : away < wheel * 0.62 ? wood[1] : wood[0];
            }
            if (rim || x === 0 || y === doorH - 1 || x >= half - 1) color = wood[0];
            pen.fillStyle = color;
            pen.fillRect(x, y, 1, 1);
        }
        for (let i = 0; i < half * 1.4; i += 1) {  // The grain
            const [x, y, long] = [Math.floor(random() * half), Math.floor(random() * doorH), 3 + Math.floor(random() * 7)];
            if (x % board > 1 && x % board < board - 1 && inArch(half - x, y - 1, half, doorH) && y + long < doorH - 1 && Math.hypot(half - x, y + long / 2 - doorH * 0.58) > wheel + long) { pen.fillStyle = 'rgba(0, 0, 0, 0.18)'; pen.fillRect(x, y, 1, long); }
        }
        return sheet;
    }

    // Behind a door: warm light from deep inside, and wheels before it. One picture for each part of a tooth.
    function paintNiche(stage, at, colors, turned) {
        const half = at.doorW / 2, {doorH} = at, sheet = stage.canvas(at.doorW, doorH), pen = stage.context(sheet);
        const wheels = [[0.42, 0.3, 0.44, 14, 1], [-0.52, 0.52, 0.34, 11, -1], [-0.3, 0.12, 0.2, 7, 1]];
        for (let y = 0; y < doorH; y += 1) for (let x = 0; x < at.doorW; x += 1) {
            if (!inArch(x - half + 0.5, y, half, doorH)) continue;
            const across = x - half + 0.5, ground = y > doorH * 0.9;
            let shade = 1.08 - Math.hypot(across / half, (y - doorH * 0.7) / (doorH * 0.7)) * 0.95;
            if (ground) shade = 0.62 - Math.abs(across / half) * 0.6;
            else for (const [wx, wy, r, teeth, way] of wheels) {
                const [a, b] = [across / half - wx, (y - wy * doorH) / half], away = Math.hypot(a, b) / r;
                const tooth = Math.cos(Math.atan2(b, a) * teeth + way * turned * TAU) > 0;
                if (away < (tooth ? 1.12 : 0.92) && (away > 0.62 || away < 0.24 || Math.abs(Math.sin(Math.atan2(b, a) * 2 + way)) * away < 0.13)) shade = Math.min(shade, 0.2);
            }
            pen.fillStyle = colors.niche[Math.max(0, Math.min(4, Math.floor(shade * 4 + stage.dither(x, y) * 0.8)))];
            pen.fillRect(x, y, 1, 1);
        }
        return sheet;
    }

    // ---------------- What moves ----------------
    const birdColors = (light) => (light ? {w: '#ffffff', s: '#a9c6cf', b: '#f0894a', k: '#3a3040'} : {w: '#fdf6e0', s: '#8fa9b0', b: '#f0894a', k: '#241a2c'});
    function drawMap(g, map, x, y, palette, flip = false, size = 1) {
        const wide = map[0].length;
        map.forEach((row, j) => { for (let i = 0; i < wide; i += 1) if (palette[row[i]]) { g.fillStyle = palette[row[i]]; g.fillRect(Math.round(x) + (flip ? wide - 1 - i : i) * size - Math.round((wide * size) / 2), Math.round(y) + (j - map.length) * size, size, size); } });
    }

    function drawBell(g, x, y, high, angle, clapper, gold) {
        const [sin, cos] = [Math.sin(angle), Math.cos(angle)], reach = Math.ceil(high * 1.35);
        const half = (v) => high * (v < 0.12 ? 0.2 : v < 0.3 ? 0.2 + (v - 0.12) * 1.1 : v < 0.8 ? 0.4 + (v - 0.3) * 0.18 : 0.49 + (v - 0.8) * 0.9);
        const [cx, cy] = [x - Math.sin(clapper) * high * 1.02, y + Math.cos(clapper) * high * 1.02], r = Math.max(1, high * 0.1);
        for (let b = -r; b <= r; b += 1) for (let a = -r; a <= r; a += 1) if (Math.hypot(a, b) <= r + 0.3) { g.fillStyle = gold[a + b < 0 ? 3 : 0]; g.fillRect(Math.round(cx + a), Math.round(cy + b), 1, 1); }
        for (let b = -2; b <= reach; b += 1) for (let a = -reach; a <= reach; a += 1) {
            const [u, v] = [a * cos + b * sin, (b * cos - a * sin) / high];
            if (v < 0 || v > 1) continue;
            const wide = half(v), at = u / wide;
            if (Math.abs(at) > 1) continue;
            const edge = wide - Math.abs(u) < 1 || v > 1 - 1.1 / high;
            g.fillStyle = gold[edge ? (at < -0.5 ? 1 : 0) : Math.abs(v - 0.78) < 0.045 || Math.abs(v - 0.34) < 0.04 ? 1 : at < -0.62 ? 3 : at < -0.3 ? 5 : at < 0.1 ? 4 : at < 0.55 ? 3 : 2];
            g.fillRect(Math.round(x + a), Math.round(y + b), 1, 1);
        }
    }

    // How far a Pokémon is in a jump: it ducks, stretches in the air, and lands with its weight.
    function jump(part, height) {
        if (part <= 0 || part >= 1) return {hop: 0, high: 1};
        const air = Math.min(1, Math.max(0, (part - 0.2) / 0.6)), low = part < 0.2 ? part / 0.2 : part > 0.8 ? (part - 0.8) / 0.2 : 0;
        return {hop: 4 * air * (1 - air) * height, high: 1 + 0.06 * Math.sin(air * Math.PI) - 0.12 * Math.sin(low * Math.PI)};
    }

    TradeShow.add('clock', {
        title: 'At the stroke of twelve',
        cell: 3,
        length: 6850,  // The same as LENGTH
        rate: 60,

        async load(stage) {
            const {W, H, w, state, light, random, clamp, mix} = stage, colors = light ? DAY : NIGHT, at = measure(stage), near = twice(at);
            Object.assign(state, {colors, at, works: makeWorks(stage, colors), far: paintSky(stage, at, colors), clouds: paintClouds(stage, at, colors)});
            // How close we are at first. In a wide window it is less, or its edges would race by when we move away.
            state.most = Math.min(2, Math.exp((700 * (OUT - PULL)) / 1000 / 1.334 / (w / 2)));
            const pair = [stage.mine, stage.theirs];
            state.niches = [0, 0.25, 0.5, 0.75].map((turned) => paintNiche(stage, at, colors, turned));
            state.leaves = pair.map((mon) => paintLeaf(stage, at, colors, mon));
            state.owl = await stage.sprite(163);
            [state.tower, state.close] = [at, near].map((it) => {
                const sheet = paintTower(stage, it, colors);
                stage.context(sheet).drawImage(paintFloor(stage, it, colors), 0, 0);
                return sheet;
            });
            state.rails = stage.canvas(W, H);
            this.rails(stage, at, stage.context(state.rails));

            // Birds sit on the roofs, fly up at the first stroke and hang around the two while time stands still.
            const [ridge, ledge] = [at.ridgeHalf, at.R + 9 * at.k], crown = Math.round(at.dialY - at.R - 9 * at.k);
            const [from, end] = [Math.max(at.dx - ridge, at.R + 13 * at.k), at.dx + ridge], along = (share) => from + (end - from) * share;
            const seats = [[-along(0.32), at.ridge, 0], [-along(0.12), at.ridge, 1], [along(0.15), at.ridge, 1], [along(0.36), at.ridge, 1], [along(0.68), at.ridge, 0], [-ledge * 0.72, crown, 1], [ledge * 0.7, crown, 0]].filter((_, i) => at.side || (i !== 0 && i !== 1 && i !== 3));
            // Where each of them is while time stands still: how far beside the middle, and how high, in parts of the window
            const held = [[-0.42, 0.05], [-0.3, 0.02], [0.29, 0.05], [0.37, 0.15], [0.45, 0.24], [-0.21, 0.13], [0.2, 0.1]];
            state.birds = seats.map(([x, y, stays], i) => {
                const slot = at.side ? i : [4, 3, 5, 1][i];
                const way = x < 0 ? -1 : 1, mid = {x: clamp(at.x + held[slot][0] * W, 9, W - 9), y: held[slot][1] * H + 6};
                const away = {x: at.x + way * W * (0.3 + random() * 0.5), y: -H * (0.2 + random() * 0.2)};
                return {seat: {x: Math.round(at.x + x), y}, mid, end: away, way, wait: i * 34 + random() * 40, beat: random() * 3, stays};
            });
            // In the quiet they grow dark with the rest.
            const bird = birdColors(light);
            state.plumes = [0, 0.2, 0.4, 0.6].map((dark) => Object.fromEntries(Object.entries(bird).map(([part, color]) => [part, mix(color, colors.hush, dark)])));

            // The tower with all that stands on it, for the time until the doors open: as it is, and twice as close
            for (const [sheet, it] of [[state.tower, at], [state.close, near]]) {
                const all = stage.canvas(it.W, it.H), pen = stage.context(all), size = it.times;
                pen.drawImage(sheet, 0, 0);
                pair.forEach((mon, i) => {
                    const leaf = size > 1 ? paintLeaf(stage, it, colors, mon) : state.leaves[i], middle = it.x + (i ? 1 : -1) * it.dx;
                    pen.drawImage(leaf, middle - it.doorW / 2, it.doorTop);
                    pen.save();
                    pen.translate(middle + it.doorW / 2, it.doorTop);
                    pen.scale(-1, 1);
                    pen.drawImage(leaf, 0, 0);
                    pen.restore();
                });
                this.rails(stage, it, pen);
                pen.drawImage(this.table(stage, it, 0), 0, 0);
                const [owl, large] = [state.owl, (at.k < 0.8 ? 0.8 : 1) * size], [ox, oy] = [it.x - it.dx - it.ridgeHalf * 0.42, it.ridge];
                if (owl) pen.drawImage(owl, Math.round(ox - owl.width * large / 3), Math.round(oy + size - owl.height * large / 1.5), Math.round(owl.width * large / 1.5), Math.round(owl.height * large / 1.5));
                else drawMap(pen, OWL, ox, oy, OWLS, false, 2 * size);
                for (const {seat, way} of state.birds) drawMap(pen, DOVE.sit, seat.x * size, seat.y * size, bird, way > 0, size);
                if (size > 1) state.close = all; else state.first = all;
            }

            const paint = (color, alpha, test) => {  // A sheet of dots, where `test` is above the pattern
                const sheet = stage.canvas(W, H), pen = stage.context(sheet);
                pen.fillStyle = color;
                pen.globalAlpha = alpha;
                for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) if (test(x, y) > stage.dither(x, y)) pen.fillRect(x, y, 1, 1);
                return sheet;
            };
            // The quiet around the two while time stands still: the world grows dark, but not where they are.
            const [low, up] = [at.front + 4 * at.k, at.dialY - at.R - 5 * at.k], reach = [Math.max(at.R * 1.32, at.ex + at.wide * at.scale * 0.62), (low - up) / 2 / 0.93];
            const outside = (x, y) => (Math.abs((x - at.x) / reach[0]) ** 2.6 + Math.abs((y - (low + up) / 2) / reach[1]) ** 2.6) ** (1 / 2.6);
            state.hush = paint(colors.hush, 0.5, (x, y) => (outside(x, y) - 0.82) * 7);
            stage.context(state.hush).drawImage(paint(colors.hush, 0.55, (x, y) => (outside(x, y) - 0.96) * 7), 0, 0);
            // And between them it grows light.
            const [wide, high] = [at.ex + at.wide * at.scale * 0.45, at.high * at.scale * 0.8 + 6];
            state.halo = paint(colors.warm, light ? 0.4 : 0.26, (x, y) => (y > at.low(x) - 1 || Math.hypot(x - at.x, y - at.dialY) < at.R ? 0 : 1.5 - 1.5 * Math.hypot((x - at.x) / wide, (y - at.yc + at.high * at.scale * 0.45) / high)));
            // Golden light behind the dial, one ray for each hour, short and long. It comes with the new one.
            state.rays = [0.95, 1.2].map((size) => paint(colors.warm, light ? 0.55 : 0.4, (x, y) => {
                const [a, b] = [x - at.x, y - at.dialY], away = (Math.hypot(a, b) - at.R) / (at.R * 1.25 * size);
                if (y >= at.sill) return y < at.low(x) ? 1.7 - 1.35 * Math.hypot((x - at.x) / (at.ex * 1.9 * size), (y - at.yc) / at.depth) : 0;
                return away > 0 && away < 1 && Math.cos(Math.atan2(b, a) * 12) > 0.3 ? 1.6 * (1 - away) : 0;
            }));
        },

        // Everything but the Pokémon at a time. In `rest`, `after` is how long it has been going on.
        scene(stage, t, after = 0) {
            const {W, g, ease, span, lerp, state, clamp, light} = stage, {at, colors, most} = state, {gold} = colors;
            // The camera starts and stops softly, and glides evenly in between.
            const k = span(t, PULL, OUT), soft = k < 0.25 ? k * k / 0.375 : k > 0.75 ? 1 - (1 - k) ** 2 / 0.375 : (k - 0.125) / 0.75;
            const zoom = k < 1 ? most ** (1 - soft) : 1;
            // The time of the world. It stops while the two meet. At the end the clock ticks more slowly.
            const world = t < STOP ? t : t < GO ? STOP : t - HELD, slow = LENGTH - 700;
            const beat = (Math.min(world, slow - HELD) + 1150) / 500 + Math.max(0, t - slow) / 1000 + after / 1000;
            const still = ease.inOut(span(t, STOP, STOP + 260)) - ease.inOut(span(t, GO - 200, GO + 40));
            const golden = ease.inOut(span(t, COME + 150, HOME + 150));  // The light that comes with the new one
            const now = {zoom, world, beat, still};
            const y0 = zoom > 1 ? lerp(at.dialY, Math.round(stage.H / 2), (zoom - 1) / (most - 1)) : at.dialY;

            g.drawImage(state.far, 0, 0);
            const drift = Math.floor((world + after * 0.6) / 420) % state.clouds.width;
            for (const x of [drift - 45, drift - 45 - state.clouds.width]) g.drawImage(state.clouds, x, 0);
            this.rings(stage, world);
            if (zoom > 1) {
                // Close up it is a picture with twice the detail. On the way it goes over into the one that stays.
                g.imageSmoothingEnabled = zoom < 2 && zoom > 1.02;
                for (const [sheet, alpha] of [[state.close, 1], [state.first, clamp((1.3 - zoom) / 0.27)]]) {
                    g.globalAlpha = alpha;
                    if (alpha > 0) g.drawImage(sheet, at.x - at.x * zoom, y0 - at.dialY * zoom, W * zoom, stage.H * zoom);
                }
                [g.globalAlpha, g.imageSmoothingEnabled] = [1, false];
            } else {
                g.drawImage(state.tower, 0, 0);
                const breath = 0.5 - 0.5 * Math.cos(after / 1500);
                [state.rays[0], state.rays[1]].forEach((sheet, i) => { g.globalAlpha = golden * (i ? 0.75 * breath : 1); if (g.globalAlpha > 0) g.drawImage(sheet, 0, 0); });
                g.globalAlpha = 1;
                this.doors(stage, t, beat);
            }
            // The bell, and the rings it sends out with every stroke
            const calm = 1 - ease.inOut(span(t, COME - 200, LENGTH - 300)), strokes = (world - STRIKE) / 500;
            const swing = strokes > 0 ? Math.sin(Math.min(1, strokes) * Math.PI / 2) * Math.sin(strokes * Math.PI) * 0.62 * calm : 0;
            const lag = strokes > 0 ? clamp(Math.sin((strokes - 0.22) * Math.PI) * 0.8 * calm * Math.min(1, strokes), swing - 0.3, swing + 0.3) : 0;  // The clapper comes a bit later.
            const bellY = y0 + (at.bellTop - at.dialY) * zoom;
            if (bellY + at.bellHigh * zoom * 1.4 > 0) drawBell(g, at.x, bellY, at.bellHigh * zoom, swing, lag, gold);
            // All three hands stand at twelve until time goes on.
            const tick = ease.back(clamp((beat - Math.floor(beat)) / 0.3)), gone = Math.max(0, Math.floor(beat) - 8);
            const minute = beat < 3 ? -8 : beat < 4 ? -8 + 8 * tick : gone * 0.1, second = beat < 3 ? -12 + 6 * tick : beat < 4 ? -6 + 6 * tick : gone ? (gone - 1 + tick) * 6 : 0;
            const lit = t < TWELVE ? 0 : Math.min(12, Math.floor((world - TWELVE) / 85));
            state.works.draw(g, at.x, y0, (at.R / 50) * zoom, {beat, minute, second, lit, bright: light ? 1 : lerp(0.42, 1, Math.max(golden, clamp((zoom - 1) / 0.8))), glow: 0.12 * golden + 0.25 * (1 - span(t, TWELVE, TWELVE + 500)) * (t >= TWELVE ? 1 : 0), dim: still});
            if (zoom > 1) return now;

            g.drawImage(state.rails, 0, 0);
            const [half, quarter] = this.turns(stage, t);
            g.drawImage(this.table(stage, at, half * (at.mineInFront ? Math.PI : -Math.PI) + quarter * Math.PI / 2), 0, 0);
            if (still > 0) {
                g.globalAlpha = still;
                g.drawImage(state.hush, 0, 0);
                g.drawImage(state.halo, 0, 0);
                g.globalAlpha = 1;
            }
            return now;
        },

        // How far the turntable is: half a turn for both, then a quarter for the new one
        turns: ({ease, span}, t) => [ease.inOut(span(t, TURN, LEAVE)), ease.inOut(span(t, COME, HOME))],

        // Closed, open or on the way. A leaf that moves is in front of the Pokémon.
        doors({g, front, state, ease, span}, t, beat) {
            const {at} = state, half = at.doorW / 2;
            [OUT, NEXT].forEach((from, i) => {
                const part = t < SHUT ? ease.back(span(t, from, from + 260)) * (t > from ? 1 : 0) : 1 - ease.in(span(t, SHUT, SHUT + 200));
                const middle = at.x + (i ? 1 : -1) * at.dx, leaf = state.leaves[i], pen = part > 0.02 && part < 0.98 ? front : g, turn = Math.cos(part * 1.86);
                if (part > 0.02) g.drawImage(state.niches[Math.floor((Math.floor(beat) + Math.min(1, (beat % 1) / 0.4)) * 3) % 4], middle - half, at.doorTop);
                const wide = Math.max(1, Math.round(half * Math.abs(turn))), more = Math.round((1 - Math.abs(turn)) * 4 * at.k * (part > 0.5 ? 1 : part * 2));
                for (const way of [-1, 1]) {
                    pen.save();
                    pen.translate(middle + way * half, at.doorTop - Math.round(more / 2));
                    pen.scale((way < 0 ? 1 : -1) * (turn < 0 ? -1 : 1), 1);
                    pen.drawImage(leaf, 0, 0, wide, at.doorH + more);
                    pen.restore();
                }
            });
        },

        // The bell sends out a ring with every stroke. They grow in the sky behind the tower.
        rings(stage, world) {
            const {g, state} = stage, {at, colors} = state, y = at.bellTop + at.bellHigh * 0.6;
            g.fillStyle = colors.ring;
            for (let i = 0; i < 6; i += 1) {
                const age = world - STRIKE - 250 - i * 500, fade = 1.15 - age / 780;
                if (age < 0 || fade <= 0) continue;
                const radius = (12 + age * 0.13) * at.k, thick = age < 450 ? 1.6 : 0.6;
                g.globalAlpha = Math.min(1, Math.ceil(fade * 5) / 5);
                for (let b = -Math.ceil(radius + 2); b <= radius + 2; b += 1) {
                    const py = Math.round(y + b);
                    if (py < 0 || py >= stage.H) continue;
                    const [out, inner] = [Math.sqrt(Math.max(0, (radius + thick) ** 2 - b * b)), Math.sqrt(Math.max(0, radius * radius - b * b))];
                    for (let a = Math.round(inner); a <= out; a += 1) for (const px of [Math.round(at.x + a), Math.round(at.x - a)]) g.fillRect(px, py, 1, 1);
                }
            }
            g.globalAlpha = 1;
        },

        // The turntable in the floor. `turn` is how far it is round. It is only painted again when it moves.
        table(stage, at, turn) {
            const {state, dot} = stage, {gold, floor} = state.colors, known = state.tables ??= {};
            if (known[at.times]?.turn === turn) return known[at.times].sheet;
            const sheet = known[at.times]?.sheet || stage.canvas(at.W, at.H), g = stage.context(sheet), {n} = at;
            known[at.times] = {turn, sheet};
            const [rx, ry] = [at.ex + n(11), at.ey + n(3)], edge = 2 * at.times;
            for (let y = -ry; y <= ry + edge; y += 1) for (let x = -rx; x <= rx; x += 1) {
                const away = Math.hypot(x / rx, y / ry);
                if (away > 1) { if (y > 0 && Math.hypot(x / rx, (y - edge) / ry) <= 1) dot(at.x + x, at.yc + y, gold[Math.hypot(x / rx, (y - 1) / ry) <= 1 ? 1 : 0], 1, 1, g); continue; }
                const angle = Math.atan2(y / ry, x / rx) + turn, part = ((angle / TAU) * 12 + 48) % 1, tooth = ((angle / TAU) * 40 + 80) % 1;
                let color;
                if (away > 0.88) color = gold[tooth < 0.5 ? (x < 0 ? 4 : 3) : 1];
                else if (away > 0.83) color = gold[0];
                else if (away > 0.3) color = part < 0.5 ? floor[3] : floor[0];
                else color = gold[away > 0.24 ? 1 : x + y < 0 ? 4 : 3];
                dot(at.x + x, at.yc + y, color, 1, 1, g);
            }
            return sheet;
        },

        // The rails from the doors to the turntable
        rails(stage, at, g) {
            const {gold} = stage.state.colors, size = at.times;
            for (const [high, down, color] of [[4, -2, 0], [1, 1, 1]]) for (const way of [-1, 1]) for (let i = 0; i <= 200 * size; i += 1) {
                const [x, y] = this.way(at, i / (200 * size), way);
                g.fillStyle = color ? gold[Math.round(x + 400) % (7 * size) < size ? 2 : 4] : gold[0];
                g.fillRect(Math.round(x), Math.round(y) + down * size, 1, high * size);
            }
        },

        // From inside the door (0) to the edge of the turntable (1): x, y and how large a Pokémon is there
        way(at, part, way) {
            const down = 1 - (1 - part) ** 1.7;
            return [at.x + way * (at.dx + (at.ex - at.dx) * part), at.sill - 2 + (at.yc - at.sill + 2) * down, at.small + (at.scale - at.small) * down];
        },

        // The small brass disc that each of them rides on. Notches at its edge show how it turns.
        disc(stage, x, y, wide, roll) {
            const {clamp, state} = stage, {gold} = state.colors, rx = Math.round(clamp(wide * 0.36, 9, 27)), ry = Math.max(2, Math.round(rx * 0.2));
            for (let b = -ry; b <= ry + 3; b += 1) for (let a = -rx; a <= rx; a += 1) {
                const away = Math.hypot(a / rx, b / ry);
                if (away > 1 && !(b > 0 && Math.hypot(a / rx, (b - 3) / ry) <= 1)) continue;
                const notch = ((Math.asin(clamp(a / rx, -1, 1)) + roll) * 5 + 100) % 1 < 0.5, last = b > 0 && Math.hypot(a / rx, (b - 2) / ry) > 1;
                stage.dot(x + a, y + b, gold[away > 1 ? (last ? 0 : notch ? 3 : 1) : away > 0.82 ? (a < 0 && b < 0 ? 5 : 4) : away > 0.66 ? 1 : 2]);
            }
        },

        // One of the two on its small disc. `lean` tips it over its feet, `inside` is how dark it is there.
        figure(stage, mon, [x, y, scale], {flip = false, lean = 0, hop = 0, high = 1, turn = 1, inside = 0, roll = 0}) {
            const tall = mon.h * scale * high, angle = (lean * Math.PI) / 180;
            this.disc(stage, x, y, mon.w * scale, roll);
            stage.pokemon(mon, x + Math.sin(angle) * tall / 2, y - hop + (1 - Math.cos(angle)) * tall / 2, {
                scale, flip: turn < 0 ? !flip : flip, wide: Math.max(0.12, Math.abs(turn)) * (1.6 - 0.6 * high), high, degrees: lean, ...(inside > 0.05 ? {paint: '#2a0f14', amount: inside} : {}),
            });
        },

        // Birds and the owl
        life(stage, t, {world, beat, still = 0}) {
            const {W, state, front, span, ease, clamp} = stage, {at, colors} = state, palette = state.plumes[Math.round(still * 3)];
            const nod = Math.round(Math.sin(Math.PI * beat) * 1.4) * 8;
            const [ox, oy] = [at.x - at.dx - at.ridgeHalf * 0.42, at.ridge];
            if (state.owl) {
                const scale = at.k < 0.8 ? 0.8 : 1, tall = (state.owl.height * 2 * scale) / stage.cell, lean = (nod * Math.PI) / 180;
                stage.pokemon(state.owl, ox + Math.sin(lean) * tall / 2, oy + 1, {scale, degrees: nod, ...(still ? {paint: colors.hush, amount: still * 0.6} : {})});
            }
            else drawMap(front, OWL, ox + Math.sign(nod), oy, OWLS, false, 2);
            for (const bird of state.birds) {
                const age = world - STRIKE - 250 - bird.wait;
                if (bird.stays && t > COME) {  // Some come back.
                    const part = span(t, COME + 100 + bird.wait * 3, HOME + 80 + bird.wait), k = ease.out(part);
                    if (part <= 0) continue;
                    if (part >= 1) { const look = Math.floor(beat * 0.5 + bird.beat) % 3 === 0; drawMap(front, DOVE.sit, bird.seat.x, bird.seat.y, palette, look !== bird.way < 0); continue; }
                    const from = {x: at.x + bird.way * W * 0.62, y: bird.seat.y - 60 * at.k};
                    drawMap(front, DOVE.fly[Math.floor(t / 84 + bird.beat) % 3], from.x + (bird.seat.x - from.x) * k, from.y + (bird.seat.y - from.y) * k - Math.sin(k * Math.PI) * 8, palette, bird.way > 0);
                    continue;
                }
                if (age < 0) { drawMap(front, DOVE.sit, bird.seat.x, bird.seat.y, palette, bird.way > 0); continue; }
                // Up from its seat to its place around the two, where it hovers, and later out at the top
                const [up, along, off] = [ease.out(clamp(age / 1000)), ease.inOut(clamp(age / 1450)), ease.in(clamp((age - 1300) / 1400))];
                if (off >= 1) continue;
                const x = bird.seat.x + (bird.mid.x - bird.seat.x) * along + (bird.end.x - bird.mid.x) * off;
                const y = bird.seat.y + (bird.mid.y - bird.seat.y) * up + (bird.end.y - bird.mid.y) * off + Math.sin(age / 170 + bird.beat * 2) * 1.5;
                drawMap(front, DOVE.fly[Math.floor(age / 84 + bird.beat) % 3], x, y, palette, bird.way < 0);
            }
        },

        play(stage, t) {
            const {state, span, ease, lerp, mine, theirs, home} = stage, {at} = state, {k} = at;
            const now = this.scene(stage, t);
            if (now.zoom > 1) return;
            const [half, quarter] = this.turns(stage, t), middle = (TURN + LEAVE) / 2;
            const onTable = (angle, mon) => {
                const [sin, cos] = [Math.sin(angle), Math.cos(angle)], large = Math.min(1, (stage.W - 6) / mon.w);
                return [at.x + at.ex * cos, at.yc + at.ey * sin, sin > 0 ? lerp(at.scale, large, sin) : at.scale * (1 + 0.1 * sin)];
            };
            const rock = (from) => (t > from ? Math.sin((t - from) / 55) * 6 * Math.max(0, 1 - (t - from) / 420) : 0);
            const bow = ease.inOut(span(t, STOP + 180, STOP + 420)) - ease.inOut(span(t, STOP + 600, STOP + 840));
            // From deep inside the door to its sill, and then along the rail
            const leaves = (from, ride, stop, way) => {
                const come = ease.out(span(t, from + 20, from + 230)), part = ease.inOut(span(t, ride, stop)), spot = this.way(at, part, way);
                spot[1] -= (1 - come) * 6 * k;
                spot[2] *= 0.9 + 0.1 * come;
                return [spot, {inside: 0.75 * (1 - come), roll: -way * part * 9}];
            };
            // On the turntable they face each other. The one behind jumps, so that both can be seen where they pass.
            const table = (mon, way, stop) => {
                const front = (mon === mine) === at.mineInFront, turned = Math.cos(span(half, 0.7, 1) * Math.PI);
                const pass = jump(front ? 0 : span(t, middle - 260, middle + 260), 13 * k), glad = 0.07 * Math.sin(span(t, STOP + 1060, GO + 60) * Math.PI);
                const spot = onTable((way < 0 ? Math.PI : 0) + (at.mineInFront ? -Math.PI : Math.PI) * half, mon);
                return [spot, {turn: turned, lean: way * (rock(stop) * 0.5 - bow * 11), hop: pass.hop, high: pass.high - bow * 0.1 + glad, roll: -way * (9 + half * 3)}];
            };

            const figures = [], arrive = STOP - 70;
            if (t < SHUT + 200) {  // The own one: out of the left door, over to the right one, and through it
                let [spot, how] = t < arrive ? leaves(OUT, RIDE, arrive, -1) : table(mine, -1, arrive);
                if (t < arrive) {  // It hops to say goodbye, and turns to go.
                    const hop = t < 1800 ? jump(span(t, 1580, 1800), 6 * k) : jump(span(t, 1800, 2020), 8 * k);
                    Object.assign(how, hop, {turn: Math.cos(span(t, RIDE - 50, RIDE + 90) * Math.PI)});
                } else how.flip = true;
                if (t >= LEAVE) {  // The rail takes it away backwards, so it looks back all the way.
                    const off = ease.inOut(span(t, LEAVE + 40, LOOK)), back = ease.in(span(t, SHUT - 30, SHUT + 170));
                    spot = this.way(at, 1 - off, 1);
                    spot[1] -= back * 6 * k;
                    spot[2] *= 1 - back * 0.1;
                    how = {...jump(span(t, LOOK + 50, LOOK + 300), 8 * k), inside: back * 0.75, roll: 12 + off * 8};
                }
                figures.push([spot, mine, how]);
            }
            if (t > NEXT) {  // The new one: out of the right door, over to the left, and then to the front
                let [spot, how] = t < STOP - 40 ? leaves(NEXT, RIDE + 40, STOP - 40, 1) : table(theirs, 1, STOP - 40);
                if (t >= LEAVE) {
                    const wave = jump(span(t, LOOK + 170, LOOK + 400), 6 * k), land = jump(0.8 + 0.2 * span(t, HOME, HOME + 220), 0);
                    how = {turn: -Math.cos(span(t, COME, COME + 170) * Math.PI), hop: wave.hop, high: t > HOME ? land.high : wave.high, roll: -12 - quarter * 3};
                    spot = t < HOME ? onTable(Math.PI * (1 - quarter / 2), theirs) : [home.x, home.y, 1];
                    if (theirs.isBall) spot[2] = lerp(spot[2], 0.5, quarter);  // Without sprites, the page shows a small ball in the end.
                }
                figures.push([spot, theirs, how]);
            }
            figures.sort(([one], [two]) => one[1] - two[1]).forEach(([spot, mon, how]) => this.figure(stage, mon, spot, how));
            if (t > STOP && t < GO + 300) this.lights(stage, t - STOP - 340);
            if (t > HOME - 250) this.motes(stage, t - HOME + 250);
            this.life(stage, t, now);
        },

        // While time stands still, each gives the other a light. It rises over its head and up to the dial, where
        // the two are slowest and pass, and sinks down above the other one. It never touches them.
        lights(stage, t) {
            const {state, span, ease, mine, theirs, mix, front, dither} = stage, {at} = state, {k} = at, long = 860;
            const top = (mon) => at.yc - mon.h * at.scale - 8 * k, high = Math.min(top(mine), top(theirs));
            const meet = Math.min(high, Math.max(at.dialY, high - 45 * k));
            for (const [way, mon, other, up] of [[-1, mine, theirs, -9], [1, theirs, mine, 9]]) {
                const [from, to] = [top(mon), top(other)];
                const place = (time) => {
                    const share = span(time, 0, long), late = 2 * share - 1;
                    const part = (ease.inOut(share) + 0.5 + 0.5 * Math.sign(late) * Math.abs(late) ** 1.6) / 2;
                    return [at.x + way * at.ex * (1 - 2 * part), from + (to - from) * part + (meet + up * k - (from + to) / 2) * Math.sin(part * Math.PI) ** 0.8];
                };
                const [core, soft, deep] = [mix(mon.color, 'white', 0.7), mix(mon.color, 'white', 0.25), mix(mon.color, 'black', 0)];
                const size = Math.min(1, ease.out(span(t, -80, 160))) * (1 - ease.in(span(t, long - 40, long + 200)));
                if (size > 0) {
                    const [x, y] = place(t).map(Math.round), r = 3.3 * k * size, far = 11 * k * size;
                    for (let b = -Math.ceil(far); b <= far; b += 1) for (let a = -Math.ceil(far); a <= far; a += 1) {
                        const away = Math.hypot(a, b);
                        if (away <= r) stage.dot(x + a, y + b, away < r * 0.65 ? core : soft, 1, 1, front);
                        else if (0.95 * (1 - away / far) > dither(x + a, y + b)) stage.dot(x + a, y + b, away < far * 0.55 ? soft : deep, 1, 1, front);
                    }
                }
                for (let i = 0; i < 7; i += 1) {  // Dust that it leaves behind
                    const age = t - 90 - i * 110;
                    if (age < 60 || age > 480) continue;
                    const [x, y] = place(t - age);
                    stage.dot(x + ((i * 5) % 7) - 3, y + age * 0.02 * k + ((i * 3) % 5) - 2, age < 260 ? soft : deep, 1, 1, front);
                }
            }
        },

        // Golden dust that rises around the new one, and goes on doing so
        motes(stage, t) {
            const {state, front, home, theirs, span} = stage, {at, colors} = state;
            for (let i = 0; i < 12; i += 1) {
                const long = 2600 + (i % 5) * 380, age = t - i * 90;
                if (age < 0) continue;
                const part = (age % long) / long, side = i % 2 ? 1 : -1, reach = theirs.w * 0.5 + 6 + ((i * 7) % 5) * 5 * at.k;
                const x = home.x + side * reach + Math.sin(part * 7 + i) * 3, y = home.y - 4 - part * (theirs.h * 0.7 + 34 * at.k) - ((i * 11) % 13);
                if (span(part, 1, 0.7) < stage.dither(i, i * 3)) continue;
                stage.dot(x, y, colors.dust[(i + Math.floor(age / 500)) % 2], part > 0.12 && part < 0.5 && i % 3 === 0 ? 2 : 1, undefined, front);
            }
        },

        still(stage) { this.after(stage, 0); },
        rest(stage, t) { this.after(stage, t); },
        after(stage, t) {
            const now = this.scene(stage, LENGTH, t), {home, theirs} = stage;
            this.disc(stage, home.x, home.y, theirs.w * (theirs.isBall ? 0.5 : 1), -15);
            this.motes(stage, LENGTH - HOME + 250 + t);
            this.life(stage, LENGTH, now);
        },
    });
})();
