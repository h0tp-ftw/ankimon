// Four more ways to blow the page apart, for the entrance of a Legendary Pokémon.
// Fire, earth, space and time: each is huge, heavy and slow to stop.
// How to write one is explained in wreck-3d.js.
(() => {
    'use strict';

    const {ink, grain, clamp, VOID, ICE, CELL} = Stage3D;
    const TURN = 2 * Math.PI;

    const mix = (a, b, k) => a + (b - a) * k;
    // From 0 to 1: at once and then ever slower, or slow at both ends.
    const settle = (age, ms) => 1 - Math.exp(-Math.max(age, 0) / ms);
    const ease = k => clamp(k) ** 2 * (3 - 2 * clamp(k));
    // The same number from 0 to 1 every time.
    const luck = (a, b = 0) => Math.abs(Math.sin(a * 127.1 + b * 311.7) * 43758.5453) % 1;
    // A color with less light in it.
    const shades = {};
    const dim = (color, k) => shades[`${color} ${k}`] ||= ink([0, 8, 16].reduce((sum, bits) => sum | Math.round((ink(color) >> bits & 255) * k) << bits, 0));

    // Safety: bright edges, or white pieces of a light page, flash when they move fast before
    // the dark. So edges only glow, and a light page is seen as if by night.
    const EMBER = 0.55;
    const edge = (x, y, depth, lit, {tones: [dark, mid]}) => (depth < 1.2 ? lit > 0 ? dim(mid, EMBER) : dark : 0);
    const NIGHT = ink(VOID[0], 172);
    function add(name, {rim = edge, setup, ...parts}) {
        const byNight = (x, y, depth, lit, body) => rim(x, y, depth, lit, body) || ((body.night ??= document.documentElement.dataset.theme === 'light') ? NIGHT : 0);
        Wreck.ways.Legendary.push(Stage3D.act(name, {
            ...parts, rim: byNight,
            setup(stage) {
                stage.tones = stage.hit.light.map(color => ink(color));
                setup(stage);
            },
        }));
    }

    // Soft lumps from 0 to 1 that repeat every 128 cells: clouds, crust, land and sea.
    function lumps() {
        const field = new Float32Array(128 * 128);
        for (const [size, part] of [[32, 0.5], [16, 0.28], [8, 0.14], [4, 0.08]]) {
            const count = 128 / size;
            const knot = (x, y) => luck((y / size % count | 0) * count + (x / size % count | 0), size);
            for (let i = 0; i < field.length; i++) {
                const [x, y] = [i % 128, i >> 7];
                const [a, b] = [ease(x % size / size), ease(y % size / size)];
                field[i] += part * mix(mix(knot(x, y), knot(x + size, y), a), mix(knot(x, y + size), knot(x + size, y + size), a), b);
            }
        }
        return field;
    }
    let field = null;   // Made when it is first needed
    const noise = (x, y) => (field ||= lumps())[(Math.floor(y) & 127) * 128 + (Math.floor(x) & 127)];

    // A round body, cell by cell. `paint` gets the direction in which the surface looks there.
    function ball(layer, x, y, radius, paint) {
        const {width: w, height: h} = layer.canvas;
        for (let row = Math.max(Math.ceil(y - radius), 0); row <= Math.min(y + radius, h - 1); row++) {
            for (let column = Math.max(Math.ceil(x - radius), 0); column <= Math.min(x + radius, w - 1); column++) {
                const [nx, ny] = [(column - x) / radius, (row - y) / radius];
                const color = nx * nx + ny * ny < 1 && paint(nx, ny, Math.sqrt(1 - nx * nx - ny * ny), column, row);
                if (color) layer.dot(column, row, color);
            }
        }
    }

    // Stars all over, the near ones faster
    function stars({w, h, sky, hit}, time) {
        for (let k = 0; k < 220; k++) {
            const near = k % 7 === 0;
            sky.gem((luck(k) * w + time / (near ? 500 : 1500)) % w, luck(k, 5) * h, k % 28 === 0 && 1, Array(3).fill(ink(hit.light[near ? 2 : 1], near ? 255 : 150)));
        }
    }

    // A place below the scene, where the page is widest: [x, y] in cells.
    const below = ({w, h, scene}, part, low = 0.5) => [Math.round(w * part), Math.round(mix(scene[3], h, low))];
    // Twelve wedges around a place, cut into rings that are not quite round
    function rings([x, y], radii) {
        const at = (ring, k) => {
            const angle = (k + luck(ring, k % 12) * 0.4) / 12 * TURN;
            const far = (radii[ring] || 400) * (0.9 + 0.22 * luck(k % 12, ring + 9));
            return [x + Math.cos(angle) * far, y + Math.sin(angle) * far];
        };
        return [...radii, 0].flatMap((_, ring) => Array.from({length: 12}, (_, k) => (
            ring ? [at(ring - 1, k + 1), at(ring - 1, k), at(ring, k), at(ring, k + 1)] : [[x, y], at(0, k), at(0, k + 1), at(0, k + 2)]
        )).filter((_, k) => ring || k % 2 === 0));
    }
    // How far each piece is from a place, and which way.
    function measure({pieces}, [x, y]) {
        for (const piece of pieces) {
            piece.gap = Math.hypot(piece.mx - x, piece.my - y) || 1;
            piece.ux = (piece.mx - x) / piece.gap;
            piece.uy = (piece.my - y) / piece.gap;
        }
    }

    // ---- Meteor. A burning rock flies over the player's head, breaks through the page and falls
    // on a planet behind it. The slabs of its crater sink back, and the rest rains down again. ----

    {
        const RINGS = [21, 42, 66, 98, 140];
        const SEEN = 760;     // How long before the burst one sees the rock come
        const LANDS = 1500;   // When it reaches the planet

        const cut = stage => stage.around(rings(stage.spot = below(stage, 0.6), RINGS));

        function setup(stage) {
            const {spot, hit} = stage;
            stage.eye = spot.map(n => n * CELL);
            measure(stage, spot);
            stage.scatter(...spot, 0, hit.power === 'max' ? 150 : 80);
        }

        // Where the rock is, in px. It comes over the left shoulder and falls down to the planet.
        function rock({spot, h}, time) {
            const [x, y] = spot.map(n => n * CELL);
            const k = -time / SEEN;
            return time < 0 ? [mix(x, 60, k * 0.3), mix(y, h * CELL, k * 0.34), 625 * k] : [x - time * 0.2, y + time * 0.15, time * -2.6];
        }

        function plan({gap, ux, uy, luck: [a]}, i, {spot, hit}) {
            const ring = RINGS.filter(radius => gap > radius).length;
            const thrown = !ring || (hit.power === 'max' && ring > 1 && a < 0.35);
            // The slabs of the crater hang on their outer edges.
            const edge = gap + (thrown ? 0 : 9);
            const hinge = [spot[0] + ux * edge, spot[1] + uy * edge];
            return {ring, thrown, hinge, still: hit.power === 'less' && gap > 80, breaks: gap * 1.2, thick: ring === 1 ? 12 : 28, trip: thrown ? 1500 : 1300, order: a * 30 - gap};
        }

        function fly({ring, thrown, ux, uy, luck: [a, b, c]}, age) {
            const k = settle(age, 170);
            const axis = [-uy, ux, 0];
            const quake = Math.sin(age / 90) * Math.exp(-age / 300);
            if (!thrown && ring === 1) return {axis, turn: (0.25 * a - 0.95) * k + quake * 0.2, z: -10 * k, deep: true};
            if (!thrown) return {axis, turn: (0.62 - ring * 0.04 + 0.2 * b) * k + quake * 0.12 + Math.sin(age / 700 + a * 6) * 0.03 * k, z: 30 * k, roll: (c - 0.5) * 0.14 * k, deep: false};
            // Thrown at the player and out of sight. There it waits, high above, to fall again.
            const go = age / (700 + 700 * c);
            if (go > 1.6) return {x: 300 * (a - 0.5), y: -480, z: 600, axis: [1, a, b], turn: 2.4};
            const out = (ring ? 160 : 230) * settle(age, 500);
            return {x: ux * out, y: uy * out + 150 * go * go - 80 * go, z: Math.min(560 * go, 690), axis: [b - 0.5, a - 0.5, 0.2], turn: 5 * go * (b - 0.5), roll: 3 * go * (c - 0.5)};
        }

        // The page is burnt around the hole, and glows where it broke.
        function rim(x, y, depth, lit, {gap, ux, uy, mx, my, ring, tones: [dark, mid, bright]}) {
            if (depth < 1.2) return ring < 3 ? lit > 0 ? bright : mid : lit > 0 ? mid : dark;
            const burnt = 1.5 - (gap + (x - mx) * ux + (y - my) * uy) / 46 + (noise(x * 2, y * 2) - 0.5) * 0.9;
            return burnt > grain(x, y) ? burnt > 0.95 && noise(x * 3, y * 3 + 40) > 0.6 ? mid : ink(VOID[0], 215) : 0;
        }

        function sky(stage, time) {
            const {w, h, spot: [x, y], sky} = stage;
            const [dark, mid] = stage.tones;
            const size = w * 0.56;
            const cold = [VOID[1], ICE[0], ICE[1]].map(color => ink(color));
            // The planet comes nearer, and so rises behind the page.
            const top = y + 4 - Math.round(20 * ease(time / 3200));
            sky.fill(cold, (column, row) => surface((column - x) / size, (row - top - size) / size, column, row - top));
            stars(stage, time);
            // More of them fall far away.
            for (let k = 0; k < 9; k++) {
                const way = (time / (2600 + 300 * k) + luck(k)) % 1;
                const [mx, my, size] = [w * (luck(k, 3) * 1.5 - way * 0.4), h * (way * 1.5 - 0.3), k % 3];
                for (let tail = 5 + size * 5; tail > 0; tail--) sky.gem(mx + tail * 0.8, my - tail * 1.4, tail < 4 * size && 1, tail < 6 ? [mid, mid, mid] : [dark, dark, dark]);
                sky.gem(mx, my, size, stage.tones);
            }
            if (time > 0 && time < LANDS) flame(stage, sky, time);
            const [px, py] = stage.project(...rock(stage, LANDS));
            const age = time - LANDS;
            if (age > 0) sky.ring(px, py, age / 60 - 2, age / 60, stage.tones[age < 900 ? 2 : 1], 0.35);
            if (age > 0) sky.ring(px, py, 0, 5 * Math.exp(-age / 900), stage.tones[2], 0.5);
        }

        // How bright the planet is there, with land and sea, and air that glows over its edge
        function surface(nx, ny, column, row) {
            const far = nx * nx + ny * ny;
            if (far > 1) return Math.max(1.7 - (Math.sqrt(far) - 1) * 24, 0);
            return 0.3 + (far > 0.97 ? 1.9 : 0.7) + (noise(column * 0.7, row * 1.8) > 0.5 ? 0.7 : 0) - (1 - far) * 0.8;
        }

        // The rock, and the fire that it draws behind it
        function flame(stage, layer, time) {
            const [dark, mid, bright] = stage.tones;
            const [x, y, scale] = stage.project(...rock(stage, time));
            const [bx, by] = stage.project(...rock(stage, time - 60));
            const far = Math.hypot(bx - x, by - y) || 1;
            const size = 18 * scale;
            for (let k = 12; k > 0; k--) {
                const way = size * k * (time < 0 ? 0.26 : 0.16) / far;
                const wild = (noise(k * 17, time / 40) - 0.5) * size * 0.16 * k;
                ball(layer, x + (bx - x) * way + wild, y + (by - y) * way - wild, size * (1.12 - k * 0.075), (nx, ny, nz, column, row) => (
                    nz * 1.7 - 0.2 > grain(column, row) + noise((column - x) / scale * 3 + time / 30, (row - y) / scale * 3 + k * 9) * 0.7 ? k < 4 ? bright : k < 8 ? mid : dark : 0));
            }
            ball(layer, x, y, size * 1.1, (nx, ny, nz, column, row) => {
                // It has lumps and craters, and it is still hot in its cracks.
                if (nz < 0.42 - 0.6 * (noise(nx * 20 + 90, ny * 20 + 30) - 0.4)) return 0;
                const [u, v] = [nx * 30 / (0.6 + nz) + time / 34, ny * 30 / (0.6 + nz) + time / 60];
                const [here, there] = [noise(u + 200, v + 200), noise(u + 198, v + 198)];
                if (Math.abs(here - 0.5) < 0.022 + 0.02 * -ny) return Math.abs(here - 0.5) < 0.012 ? bright : mid;
                const light = nz * 0.55 - nx * 0.5 - ny * 0.6 + (here - there) * 5;
                return light * 1.5 > grain(column, row) ? light * 1.5 - 1 > grain(column, row) ? dim(mid, 0.7) : dark : dim(dark, 0.45);
            });
        }

        function front(stage, time) {
            const {spot: [x, y], front, project, pieces} = stage;
            if (time < 0 && time > -SEEN) {
                // Its shadow falls on the page before it does.
                const k = 1 + time / SEEN;
                ball(front, x, y, 12 + 18 * k, (nx, ny, nz, column, row) => (nz * (0.5 + k) > grain(column, row) ? ink(VOID[0], 190) : 0));
                flame(stage, front, time);
            }
            // What rains back burns, too, and the page shakes off a ring of dust where it lands.
            for (const {thrown, where, land, still, mx, my} of pieces) {
                const age = time - land;
                if (still || !thrown || age < -1400 || age > 400) continue;
                if (age > 0) front.ring(mx, my, age / 20, age / 20 + 1.3, stage.tones[age < 160 ? 2 : 1], 0.7);
                if (age > 0 || !where) continue;
                const [px, py, scale] = project(...where);
                for (let k = 0; k < 9; k++) front.gem(px + (luck(k, land) - 0.5) * 14 * scale, py + (luck(land, k) - 0.8) * 14 * scale - time / 14 % 7, k % 3 && 1, stage.tones);
            }
        }

        add('meteor', {
            less: {crumbs: 0}, max: {crumbs: 0}, cracks: false, strain: false, cut, setup, plan, fly, rim, sky, front,
        });
    }

    // ---- Quake. The page is the crust of the earth. It breaks into thick plates that rise and
    // tilt over glowing magma, until they sink back and the magma between them hardens. ----

    {
        // Plates as they are on a map: each has all the places that are nearest to its middle.
        function cut(stage) {
            const {w, h, scene: [left, top, right, bottom], split, power} = stage;
            const inside = ([x, y]) => x > left + 8 && x < right - 8 && y > top + 6 && y < bottom - 8;
            const middles = Array.from({length: 60}, (_, k) => [(0.31 + k * 0.7549) % 1 * w, (0.13 + k * 0.5698) % 1 * h]).filter(at => !inside(at)).slice(0, power.plates);
            return stage.around(middles.map(([x, y]) => middles.reduce((plate, [ox, oy]) => (
                x === ox && y === oy ? plate : split(plate, (x + ox) / 2, (y + oy) / 2, Math.atan2(x - ox, oy - y))[0]), [[0, 0], [w, 0], [w, h], [0, h]])));
        }

        const setup = stage => (stage.eye = below(stage, 0.5).map(n => n * CELL));

        const plan = ({far, luck: [a]}, i) => ({breaks: far * 0.8, loose: far * 0.8 - 700, thick: 230, trip: 1700, order: -far, high: i % 3 === 2 ? 50 + 60 * a : -170 - 240 * a});

        // Three jolts, each stronger than the last
        const strain = ({id}, k) => {
            const jolt = Math.floor(k * 3.99);
            return {x: (luck(id, jolt) - 0.5) * 9 * jolt, y: (luck(jolt, id) - 0.5) * 9 * jolt, z: (id % 3 - 1) * 13 * jolt, roll: (luck(id, jolt + 5) - 0.5) * 0.02 * jolt, deep: false};
        };

        // It rises or sinks in jolts, and then heaves on the magma like a ship.
        function fly({high, dx, dy, luck: [a, b, c, d]}, age) {
            const k = 0.5 * settle(age, 130) + 0.28 * settle(age - 380, 130) + 0.22 * settle(age - 900, 180);
            const heave = Math.sin(age / 760 + c * 6) * settle(age, 900);
            return {
                x: dx * 10 * k, y: dy * 10 * k, z: high * k + heave * 34, size: 1 - 0.2 * k, deep: high < 0,
                axis: [Math.cos(b * TURN), Math.sin(b * TURN), 0], turn: (0.14 + 0.28 * a) * k + heave * 0.05, roll: (d - 0.5) * 0.3 * k,
            };
        }

        // The edge of the page is burnt, and bits of it still glow.
        function rim(x, y, depth, lit, {tones: [dark, mid]}) {
            if (depth < 1.2) return lit > 0 ? mid : dark;
            const burnt = 0.9 - depth / 6 + (noise(x * 3, y * 3) - 0.5) * 1.6;
            return burnt > grain(x, y) ? depth < 3 && burnt > 1.1 ? dim(mid, EMBER) : ink(dark, 200) : 0;
        }

        // Layers of rock, that glow where they come out of the magma
        function wall(x, y, depth, lit, {id, thick, tones: [dark, mid, bright]}) {
            const deep = y * CELL / thick;
            const layer = noise(x * 0.7 + id * 30, y * 3 + 7);
            if (y < 1) return lit > 0 ? bright : mid;
            const heat = (deep - 0.45) * 2 + (layer - 0.5) * 1.4;
            if (heat > grain(x, y)) return heat - 0.75 > grain(x, y) ? bright : mid;
            return (lit > 0 ? 0.75 : 0.25) + (layer - 0.5) * 3 > grain(x, y) ? dark : dim(dark, 0.42);
        }

        // Magma: dark crust drifts on it and hot veins run between.
        function sky(stage, time) {
            const [dark, mid, bright] = stage.tones;
            const flow = time / 260;
            stage.sky.fill([dim(dark, 0.55), dark, mid, bright], (x, y) => {
                const bend = noise(x * 0.6 - flow, y * 0.6 + 50) * 22;
                return 3.6 - Math.abs(noise(x * 1.3 + bend + flow, y * 1.3 - bend) - 0.5) * 23;
            });
        }

        // Magma spurts out between the plates, up to the player and down again.
        function front(stage, time) {
            const {pieces, project, front, tones} = stage;
            const loose = pieces.filter(piece => piece.away && time > piece.breaks);
            for (let k = 0; k < Math.min(loose.length * 2, 16); k++) {
                const beat = time / (1100 + 90 * (k % 7)) + luck(k);
                const [go, turn] = [beat % 1, Math.floor(beat)];
                const {shape} = loose[Math.floor(luck(k, turn) * loose.length)];
                const [x, y] = shape[turn % shape.length];
                const at = way => project(x * CELL + (luck(k, turn + 7) - 0.5) * 150 * way, y * CELL + (luck(turn, k) - 0.7) * 130 * way, -90 + 1500 * way * (1 - way));
                for (let tail = 5; tail >= 0; tail--) {
                    const [px, py, scale] = at(Math.max(go - tail * 0.028, 0));
                    ball(front, px, py, (3.4 - tail * 0.5) * scale * (go > 0.85 ? 0.6 : 1), (nx, ny, nz) => tones[tail > 2 ? 0 : nz * 1.2 - nx * 0.4 - ny * 0.5 > 0.9 ? 2 : 1]);
                }
            }
        }

        add('quake', {less: {plates: 17, crumbs: 90}, max: {plates: 19}, cut, setup, plan, strain, fly, rim, wall, sky, front});
    }

    // ---- Vortex. A black hole opens behind the page. It pulls the page into a turning funnel and
    // swallows half of it. The other half circles around it, until the hole gives all of it back. ----

    {
        const HOLE = 12;     // Its radius in cells
        const FLAT = 1.13;   // How far its disc is laid down

        const cut = stage => stage.around(rings(stage.spot = below(stage, 0.56, 0.42), [17, 32, 50, 72, 100, 140]));

        function setup(stage) {
            stage.eye = stage.spot.map(n => n * CELL);
            measure(stage, stage.spot);
        }

        // The nearest are pulled in while the light still gathers.
        function plan({gap, ux, uy, luck: [a, b]}, i, {hit}) {
            const lost = gap < 34 || a < 0.45;
            const breaks = gap * 4 - 600;
            return {lost, breaks, loose: breaks - 420, still: hit.power === 'less' && gap > 84, angle: Math.atan2(uy, ux), orbit: mix(38, hit.power === 'max' ? 128 : 88, b), trip: lost ? 0 : 1500, spin: lost ? 1 : 0, order: a * 40 - gap, thick: 10};
        }

        const strain = ({ux, uy, id}, k, time) => ({x: -ux * (5 + (time / 80 + id & 1) * 3) * k, y: -uy * (5 + (time / 80 + id & 1) * 3) * k, z: -26 * k, axis: [-uy, ux, 0], turn: -0.12 * k});

        const wall = (x, y, depth, lit, {tones: [dark, mid]}) => (lit > 0 && y < 1 ? dim(mid, EMBER) : dark);
        const back = (x, y, depth, lit, {tones: [dark]}) => dim(dark, depth < 1.2 ? 1 : 0.5);

        // The place on a disc around the hole that lies down more and more, for a piece `far` from it.
        // From when the buttons are back, and on its way home, it passes behind what is whole.
        function place({mx, my, angle, land}, {spot: [x, y]}, time, far, turn, lies) {
            const tilt = FLAT * lies;
            const [across, along] = [Math.cos(angle + turn) * far, Math.sin(angle + turn) * far];
            const deep = along < 0 || time > Math.min(1560, land - 900);
            return {x: (x + across - mx) * CELL, y: (y + along * Math.cos(tilt) - my) * CELL, z: along * Math.sin(tilt) * CELL, tilt, roll: turn, deep};
        }

        function fly(piece, age, time, stage) {
            const {lost, gap, orbit, land, luck: [, , c]} = piece;
            if (!lost) {
                // It falls into a circle around the hole, the nearer the faster.
                const k = ease(age / 1500);
                return place(piece, stage, time, mix(gap, orbit, k), (age - 900 * settle(age, 900)) / 560 * (50 / orbit) ** 1.5, k * (0.9 + 0.2 * c));
            }
            // Faster and faster it spirals into the hole, and later out of it again. What is
            // needed early is brought home by the stage, from the middle of the hole.
            const [into, out] = [1 - clamp(age / (1000 + gap * 11)) ** 1.7, land < 2400 ? 0 : ease((time - land) / 1700 + 1)];
            const left = Math.max(into, out, time > land - 800 ? 0.05 : 0);
            if (left < 0.05) return null;
            const turn = 2.3 * Math.log(1 / left) * (into > out ? 1 : -1);
            return {...place(piece, stage, time, gap * left, turn, 1 - left ** 3), size: Math.min(0.25 + left * 0.9, 1)};
        }

        function sky(stage, time) {
            const {w, spot: [x, y], sky, tones: [dark, mid, bright]} = stage;
            // Stars are drawn in on spirals.
            for (let k = 0; k < 170; k++) {
                const left = (1 + luck(k) - time / (5200 + 5000 * luck(k, 3)) % 1) % 1;
                const at = way => [x + Math.cos(luck(k, 1) * TURN - 2.4 * Math.log(way)) * way * w * 0.7, y + Math.sin(luck(k, 1) * TURN - 2.4 * Math.log(way)) * way * w * 0.7];
                if (left > 0.05) sky.line(...at(left), ...at(left + 0.012), left < 0.3 ? mid : k % 5 ? dark : bright);
            }
            // Hot dust turns around the hole. What is behind it is seen above it, as its light is bent.
            const [grown, light] = [HOLE * ease((time + 560) / 700), ease((time + 200) / 900)];
            const flat = Math.cos(FLAT);
            sky.fill(stage.tones, (column, row) => {
                const [dx, dy] = [column - x, row - y];
                const near = Math.hypot(dx, dy);
                const far = Math.hypot(dx, dy / flat);
                const ring = near < grown ? 0 : 3.4 - Math.abs(near - grown - 1.6) * 0.8;
                if (far < grown * 1.5 || (near < grown && dy < 0)) return Math.max(ring, 0) * light;
                const wave = noise((Math.atan2(dy / flat, dx) / TURN + 1) * 128 + Math.log(far) * 40 - time / 120, Math.log(far) * 95);
                const dust = 4.2 * Math.exp((grown - far) / 19) * (1 - dx / far * 0.4) + (wave * 2.4 - 0.7) * (1 - far / w);
                return Math.max(ring, dust) * light;
            });
        }

        add('vortex', {less: {crumbs: 60}, max: {crumbs: 150}, cracks: false, cut, setup, plan, strain, fly, wall, back, sky});
    }

    // ---- Clockwork. The page is the front of an old machine of stone blocks that keeps the time.
    // They slide and turn, a quarter at a time, before giant wheels, and lock one after another. ----

    {
        const BEAT = 1000;   // From one quarter turn to the next

        const setup = stage => (stage.eye = below(stage, 0.5).map(n => n * CELL));

        // Each block is as thick as it is wide or high, so it fills its place after each quarter turn.
        function plan({left, top, right, bottom, far, luck: [a, b]}, i) {
            const upright = i % 2 === 0;
            return {upright, thick: Math.min(upright ? right - left : bottom - top, 150), way: b < 0.5 ? 1 : -1, slides: a < 0.4, late: i % 3 === 1 ? 1 : 0, breaks: far * 1.5, loose: far * 1.5 - 700, trip: 1000};
        }

        const strain = ({id}, k, time) => ({z: [-34, 12, -12][id % 3] * Math.ceil(k * 4) / 4 + (time / 80 + id & 1) * 3 * k, deep: id % 3 !== 1});

        function fly({upright, thick, way, slides, late, luck: [, , c, d]}, age) {
            // It moves with a jerk, stands still and moves again, like the hand of a clock.
            const beats = age / BEAT;
            const turned = Math.floor(beats) + ease((beats % 1) * 2) + 0.12 * Math.sin(clamp(beats % 1 * 3 - 1.5) * Math.PI);
            const angle = way * Math.max(turned - late, 0) * Math.PI / 2;
            const step = clamp(age / 260);
            const drawer = slides ? -330 - 260 * c : (d < 0.5 ? 70 : -60);
            const out = drawer * (0.5 - 0.5 * Math.cos(Math.min(turned, 1) * Math.PI)) + (slides ? 120 : 30) * Math.sin(turned * Math.PI / 2) * step;
            const [sin, cos] = [Math.sin(angle), Math.cos(angle)];
            // Its hinge is in its front, and it turns around its middle.
            const back = thick / 2;
            return {...(upright ? {swing: angle, x: sin * back} : {tilt: angle, y: -sin * back}), z: out - back * (1 - cos), size: 1 - 0.1 * step, deep: out < 10};
        }

        const rim = (x, y, depth, lit, {tones: [dark, mid]}) => (depth < 1.2 ? lit > 0 ? mid : dim(mid, EMBER) : 0);

        // Old signs are cut into the stone. Some of them glow.
        const sign = (id, x, y) => {
            const [column, row] = [Math.floor(x / 3 + 2.5), Math.floor(y / 3 + 2.5)];
            if (column < 0 || column > 4 || row < 0 || row > 4) return false;
            return luck(id * 7 + Math.min(column, 4 - column), row + 3) > (column === 2 ? 0.35 : 0.5);
        };
        function stone(id, x, y, depth, lit, [dark, mid, bright]) {
            if (depth < 1) return lit > 0 ? dim(mid, EMBER) : dark;
            if (depth >= 3 && depth < 4) return dim(dark, 0.4);
            if (sign(id, x, y)) return id % 2 ? sign(id, x - 1, y - 1) ? mid : bright : dim(mid, EMBER);
            return (lit > 0 && depth < 3 ? 0.9 : 0.35) + (noise(x * 2 + id * 20, y * 2 + 64) - 0.5) * 2 > grain(x + 64, y + 64) ? dim(dark, 0.85) : dim(dark, 0.5);
        }
        const wall = (x, y, depth, lit, {id, thick, tones}) => stone(id, x - 14, y - thick / CELL / 2, depth, lit, tones);
        const back = (x, y, depth, lit, {id, mx, my, tones}) => stone(id + 50, Math.round(x - mx), Math.round(y - my), depth, lit, tones);

        // Wheels behind wheels, before a fire that has burnt since the beginning of time. The far
        // ones are blue in the haze.
        function sky(stage, time) {
            const {w, h, sky, tones: [dark, mid, bright]} = stage;
            const [x, y] = below(stage, 0.5, 0.42);
            sky.fill(stage.tones, (column, row) => 3.4 * Math.exp(-Math.hypot(column - x, (row - y) * 1.7) / 46) - 0.12);
            const beat = time / BEAT;
            const turn = Math.floor(beat) + ease((beat % 1) * 2);
            const [night, steel, black] = [ink(VOID[1]), ink(ICE[0]), dim(dark, 0.3)];
            wheel(sky, x - 92, y - 8, 52, 20, turn / 20, night, steel);
            wheel(sky, x + 84, y + 12, 56, 22, -turn / 22, night, steel);
            wheel(sky, 26, h * 0.3, 52, 20, -turn / 20, night, steel);
            wheel(sky, w * 0.62, 2, 48, 18, turn / 18, night, steel);
            wheel(sky, x - 46, y + 10, 30, 12, -turn / 12, black, mid);
            wheel(sky, x + 9, y - 6, 27, 11, turn / 11, black, bright);
            wheel(sky, x + 60, y + 6, 30, 12, -turn / 12, black, mid);
            wheel(sky, x + 116, y - 6, 28, 11, turn / 11, black, mid);
            wheel(sky, x - 104, y + 4, 30, 12, turn / 12, black, mid);
            wheel(sky, 10, h * 0.55, 34, 14, turn / 14, black, mid);
        }

        function wheel(layer, x, y, radius, teeth, turn, color, edge) {
            for (let row = Math.floor(y - radius); row <= y + radius; row++) for (let column = Math.floor(x - radius); column <= x + radius; column++) {
                const [dx, dy] = [column - x, row - y];
                const far = Math.hypot(dx, dy) / radius;
                if (far > 1 || far < 0.13) continue;
                const at = (Math.atan2(dy, dx) / TURN + 1 + turn) % 1;
                const end = at * teeth % 1 < 0.5 ? 1 : 0.86;
                const spoke = Math.abs(at * 5 % 1 - 0.5) * far;
                if (far > end || (far > 0.34 && far < 0.66 && spoke > 0.07)) continue;
                const rim = 1.6 / radius;
                layer.dot(column, row, far > end - rim || Math.abs(far - 0.66 - rim) < rim / 2 || far < 0.13 + rim ? dx + dy < 0 ? edge : dim(edge, 0.6) : color);
            }
        }

        add('clockwork', {less: {crumbs: 70}, max: {crumbs: 170}, cut: stage => stage.grid(30, 30), setup, plan, strain, fly, rim, wall, back, sky});
    }
})();
