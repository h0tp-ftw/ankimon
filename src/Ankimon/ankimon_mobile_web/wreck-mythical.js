// Five more ways to blow the page apart, for the entrance of a Mythical Pokémon:
// origami, book, bubbles, orrery and ripple. How to write one is explained in wreck-3d.js.
(() => {
    'use strict';

    const {act, ink, grain, clamp, ICE, VOID, CELL} = Stage3D;
    const LENS = 760;   // How far the player's eye is from the page, as in wreck-3d.js

    const ease = k => clamp(k) ** 2 * (3 - 2 * clamp(k));
    const mix = (a, b, k) => a + (b - a) * k;
    const turned = angle => [Math.cos(angle), Math.sin(angle)];
    const box = (left, top, right, bottom) => [[left, top], [right, top], [right, bottom], [left, bottom]];
    const boundsOf = shape => [0, 1].flatMap(axis => [Math.min, Math.max].map(pick => pick(...shape.map(point => point[axis]))));

    // ---- What the five acts share ----

    // A color between two others
    function blend(...colors) {
        const k = colors.pop();
        const parts = [1, 3, 5].map(i => mix(...colors.map(color => parseInt(color.slice(i, i + 2), 16)), k));
        return `#${parts.map(part => Math.round(part).toString(16).padStart(2, '0')).join('')}`;
    }
    // All colors lie on one scale: night, dusk, and the three of the light, with ice for a jewel.
    const huesOf = ({hit: {light, jewels}}) => [VOID[0], jewels ? blend(VOID[1], ICE[0], 0.5) : VOID[1], ...light];
    // Inks from places on the scale, from 0 to 4: 2.5 lies between the dark and the middle one.
    function tonesOf(stage, ...places) {
        const hues = huesOf(stage);
        return places.map(place => {
            const from = Math.min(Math.floor(place), 3);
            return ink(blend(hues[from], hues[from + 1], place - from));
        });
    }
    // How the pieces of the page look. Bright lines that cross each other fast would flicker, so
    // their tones are soft. White pieces in the dark would, too: in the light theme they lose
    // their light while they are away, and it comes back when they are home.
    const paper = stage => ({tones: tonesOf(stage, 2.08, 2.28, 2.7), veil: document.documentElement.dataset.theme === 'light' ? 170 : 0});
    const rim = (x, y, depth, lit, {tones, veil}) => (depth < 1.2 ? tones[lit > 0 ? 2 : 1] : veil && ink(tones[0], veil));
    // The three tones of a thing in the distance
    const distant = (stage, dim) => huesOf(stage).slice(2).map(hue => ink(blend(hue, huesOf(stage)[1], dim)));
    // Where a thing at depth `z` has to be so that the player sees it at a point of the window.
    const seenAt = ({eye: [ex, ey]}, x, y, z) => [ex + (x - ex) * (LENS - z) / LENS, ey + (y - ey) * (LENS - z) / LENS, z];

    // The world of an act stands still, so it is painted once, row by row, while the light gathers.
    function backdrop({w, h, jobs, sky}, paint) {
        const view = new Uint32Array(w * h);
        for (let y = 0; y < h; y++) jobs.push(() => {
            for (let x = 0; x < w; x++) view[y * w + x] = paint(x, y);
        });
        return () => sky.open.forEach((open, i) => {
            if (open) sky.data[i] = view[i];
        });
    }
    // Small stars that stand still: 0 for none, 2 for a white one
    const starAt = (x, y) => {
        const n = Math.abs(Math.sin(x * 12.9898 + y * 78.233) * 43758.5453) % 1;
        return n > 0.997 ? 2 : n > 0.991 ? 1 : 0;
    };
    // The row of cells between the attackers and the battle text, which has to come back first
    const textLine = stage => (stage.text ??= Math.floor(document.querySelector('#dialogue').getBoundingClientRect().top / CELL) - 1);
    const cutAtText = (stage, shapes) => shapes.flatMap(shape => stage.split(shape, 0, textLine(stage), 0)).filter(part => part.length > 2);
    // How far below the player's eye a floor or a sea lies, in cells: its far side shows between
    // the scene and the battle text.
    const groundOf = stage => (textLine(stage) - stage.h / 2) / 0.66;
    // The gap beside the scene and the one below it, where the most of the world is seen:
    // the middle of each, and how much room there is, in cells.
    function gaps({w, h, scene: [left, , , bottom]}) {
        return left > 20 ? {side: [left / 2, h * 0.27, left / 2], below: [(left + w) / 2, bottom + 16, 16]}
            : {side: [w * 0.24, h * 0.86, 20], below: [w / 2, bottom + 20, 20]};
    }

    // The engine takes pieces over the two text boxes home by itself, unless it is told once
    // more, after its plan is made, that the act flies them.
    const flyHome = ({jobs, pieces}, flies = () => true) => jobs.push(() => pieces.filter(flies).forEach(piece => (piece.trip = 0)));
    // A free body with holes in it. The engine would throw a shadow on the holes, too.
    function cutout(stage, shape, more) {
        const body = stage.body(shape, more);
        stage.jobs.push(() => body.made.shadow.canvas.remove());
        return body;
    }

    // ---- Origami: every sheet of the page folds itself into a crane. The cranes flap at the
    // player and away over mountains of paper. Then one after the other lands and unfolds. ----

    function cutSheets(stage) {
        stage.sheets = new Map();
        return stage.grid(stage.w < 150 ? 24 : 30).flatMap(shape => {
            const [left, right, top, bottom] = boundsOf(shape);
            const [width, height, mx, my] = [right - left, bottom - top, (left + right) / 2, (top + bottom) / 2];
            const lean = Math.round(mx / width) + Math.round(my / height) & 1 ? 1 : -1;
            const nose = Math.atan2(-height, width * lean);
            const crane = Math.min(width, height) > Math.max(width, height) * 0.55;
            const halves = crane ? stage.split(shape, mx, my, nose) : [shape];
            const sheet = {crane, nose, hinge: [mx, my], far: Math.hypot(mx - stage.x, my - stage.y), halves};
            for (const half of halves) stage.sheets.set(half, sheet);
            return halves;
        });
    }

    // A crane seen from the side: a neck with a bent head, a tail and the fold between them.
    const CRANE = [
        [[4, 1], [14, -14], [18, -13], 2], [[14, -14], [18, -14], [23, -8], 1],
        [[-3, 1], [-21, -13], [-8, 1], 2], [[-9, 1], [10, 1], [0, 6], 1],
    ];
    const inside = (x, y, points) => points.every(([ax, ay], i) => {
        const [bx, by] = points[(i + 1) % points.length];
        return (bx - ax) * (y - ay) >= (by - ay) * (x - ax);
    });
    const profile = (x, y, depth, lit, {tones}) => {
        const part = CRANE.find(([a, b, c]) => inside(x + 0.5, y + 0.5, [a, b, c]) || inside(x + 0.5, y + 0.5, [c, b, a]));
        return part ? tones[part[3]] : 0;
    };

    function foldSheets(stage) {
        const {hit, sheets, pieces, w, h, scene} = stage;
        const all = [...new Set(sheets.values())].sort((a, b) => a.far - b.far);
        all.forEach((sheet, i) => {
            sheet.still = hit.power === 'less' && i > all.length * 0.55;
            sheet.halves = pieces.filter(({shape}) => sheets.get(shape) === sheet);
            if (!sheet.crane || sheet.still) return;
            sheet.joint = stage.body(null, {hinge: sheet.hinge, sheet, fly: glide});
            cutout(stage, box(-24, -16, 24, 7), {
                parent: sheet.joint, hinge: [0, 0], thick: 4, front: profile, back: profile,
                fly(body, age, time) {
                    const {nose, hinge: [x, y], halves: [{breaks, land}]} = sheet;
                    const size = ease((time - breaks - 160) / 300) * ease((land - time - 180) / 300);
                    return {x: x * CELL, y: y * CELL, axis: [0, 0, 1], turn: nose, tilt: -Math.PI / 2, size};
                },
            }).tones = tonesOf(stage, 2.1, 2.35, 2.8);
        });
        flyHome(stage, ({sheet}) => sheet.crane);
        // Mountains of folded paper, one side in the light and one in the shade, and a moon.
        const [mid, bright] = tonesOf(stage, 3, 4);
        const {side, below} = gaps(stage);
        const [mx, my, room] = hit.power === 'less' ? [below[0] + w * 0.16, below[1] + 2, 26] : side;
        const night = tonesOf(stage, 0, 1, 1.45);
        const layers = [0, 1, 2, 3].map(near => tonesOf(stage, 1.62 + near * 0.15, 1.22 + near * 0.12, 2 + near * 0.1));
        const [low, deep] = [scene[3], h - scene[3]];
        stage.view = backdrop(stage, (x, y) => {
            for (let near = 3; near >= 0; near--) {
                const at = x / (24 + near * 13) + near * 0.37;
                const [k, part] = [Math.floor(at), at % 1];
                const peak = 0.4 + (k * 7 + near * 3) % 5 / 8;
                const up = part < peak ? part / peak : (1 - part) / (1 - peak);
                const under = y - low - deep * (0.42 + near * 0.21) + up * (14 + near * 3 + (k * 5 + near) % 4 * 3);
                if (under < 0) continue;
                return layers[near][under < 1.2 && part < peak ? 2 : (part < peak ? 0.95 : 0.12) - under / 60 > grain(x, y) ? 0 : 1];
            }
            const far = Math.hypot(x - mx, y - my) / (room * 0.72);
            const facet = Math.floor(Math.atan2(y - my, x - mx) / Math.PI * 4) & 1;
            if (far < 1) return 0.75 - far * 0.35 + facet * 0.25 > grain(x, y) ? bright : mid;
            if (starAt(x, y)) return starAt(x, y) > 1 ? bright : mid;
            return night[Math.floor(clamp((y / h - 0.1) * 1.4) * 1.9 + clamp(1.6 - far) * 0.8 + grain(x, y))];
        });
    }

    // From its place at the player, into the distance, in a circle over the mountains and home.
    function pathOf({hinge: [mx, my], halves: [{breaks, land, luck: [a, b, c, d]}]}, time, stage) {
        const {w} = stage;
        const {side, below} = gaps(stage);
        const [age, left] = [time - breaks, land - time];
        const away = ease((age - 350) / 1100) * ease((left - 250) / 1300);
        const up = ease(age / 600) * ease(left / 700);
        const beside = mx < stage.scene[0];
        const [cx, cy, room] = beside ? side : below;
        const [cos, sin] = turned(time / (1700 + d * 900) + a * 6.3);
        const [x, y] = [cx + cos * (beside ? room * 0.8 : w * 0.3), cy + (b - 0.5) * room * 1.4];
        const near = [mx * CELL + (a - 0.5) * 60 * up, my * CELL - (20 + b * 60) * up, (90 + c * 190) * up];
        const far = seenAt(stage, x * CELL, y * CELL, -700 - c * 500 + sin * 380);
        return near.map((from, axis) => mix(from, far[axis], away));
    }

    function glide({sheet}, _, time, stage) {
        const {hinge: [mx, my], nose, halves: [{breaks, land}]} = sheet;
        const [x, y, z] = pathOf(sheet, time, stage);
        const [nx, , nz] = pathOf(sheet, time + 60, stage);
        const free = ease((time - breaks - 120) / 500) * ease((land - time) / 600);
        const [vx, vz] = [nx - x, nz - z];
        return {x: x - mx * CELL, y: y - my * CELL, z, roll: (-Math.PI / 2 - nose) * free, tilt: 1.05 * free, axis: [0, 1, 0], turn: Math.atan2(-vx, -vz) * free};
    }

    // Both halves fold up until they meet, and then they are wings.
    function flap({sheet, wing}, age, time) {
        // A narrow strip only flutters into the distance.
        const loose = ease(age / 600);
        const [slow, fast] = [Math.sin(age / 700) * loose, Math.sin(age / 460) * loose];
        if (!sheet.crane) return {x: fast * 60, y: age * 0.05, z: -ease(age / 1800) * 900, tilt: fast * 0.9, roll: slow * 0.4};
        const left = sheet.halves[0].land - time;
        const fold = Math.min(age, left * 0.8);
        // The wings beat slowly, and harder when the crane is far away: near ones would flicker.
        const beat = 0.25 + Math.sin(age / 150) * mix(0.15, 0.65, ease((fold - 700) / 900));
        const lift = mix(1.35 * ease(fold / 300), beat, ease((fold - 330) / 330));
        return {axis: [...turned(sheet.nose), 0], turn: wing * lift};
    }

    Wreck.ways.Mythical.push(act('origami', {
        less: {crumbs: 40}, max: {crumbs: 90},
        cut: cutSheets, setup: foldSheets, fly: flap,
        plan(piece, i, stage) {
            const sheet = stage.sheets.get(piece.shape);
            const {crane, nose, still, hinge: [x, y], far, joint} = sheet;
            const wing = Math.sign(Math.cos(nose) * (piece.my - y) - Math.sin(nose) * (piece.mx - x));
            const strip = {sheet, wing, still, ...paper(stage), tones: tonesOf(stage, 2.08, 2.22, 2.5), trip: 1500};
            return crane ? {...strip, hinge: [x, y], parent: joint, trip: 0, breaks: far * 1.5, loose: far * 3 - 600} : strip;
        },
        strain: ({sheet: {nose}, wing}, k) => ({axis: [...turned(nose), 0], turn: wing * 0.32 * k, z: 14 * k}),
        // No light line runs along the fold.
        rim(x, y, depth, lit, piece) {
            const {sheet: {crane, nose, hinge: [cx, cy]}} = piece;
            const beside = crane && Math.abs((x + 0.5 - cx) * Math.sin(nose) - (y + 0.5 - cy) * Math.cos(nose)) < 2.5;
            return rim(x, y, beside ? 9 : depth, lit, piece);
        },
        back: (x, y, depth, lit, {tones}) => tones[depth < 1.2 ? 2 : (x + y) % 8 && (x - y) % 8 ? 0 : 1],
        sky: ({view}) => view(),
    }));

    // ---- Book: the page is a leaf of a picture book. It rolls over to the other side, another
    // leaf follows, and a town of paper stands up. It folds down again under the leaf that returns. ----

    const TURNING = 0.44;   // How fast a leaf turns, in cells per ms
    const turnedBy = time => (time < 0 ? 24 * ease(time / 900 + 1) : 24 + time * TURNING);

    // Where a leaf is that rolls over a cylinder, `s` cells behind the line where it lifts off.
    function curl(s, wide, time) {
        const roll = mix(100, 165, ease(time / 1400));
        const at = px => {
            const angle = Math.min(Math.max(px, 0) / roll, Math.PI);
            return [angle < Math.PI ? -roll * Math.sin(angle) - Math.min(px, 0) : px - roll * Math.PI, roll * (1 - Math.cos(angle))];
        };
        const [[x, z], [bx, bz]] = [at(s * CELL), at((s - wide) * CELL)];
        return x > innerWidth ? null : {x: s * CELL + x, z, swing: Math.atan2(z - bz, bx - x)};
    }

    // Standing strips, cut above the battle text, whose row comes back first. With less force
    // only the leaf below the scene turns.
    function cutLeaf(stage) {
        const {w, h, hit, scene: [left, , right]} = stage;
        const spans = (from, to) => {
            const count = Math.max(Math.round((to - from) / 14), 1);
            return Array.from({length: count}, (_, i) => [i, i + 1].map(n => Math.round(mix(from, to, n / count))));
        };
        const columns = (from, to) => spans(from, to).map(([a, b]) => box(a, 0, b, h));
        stage.edge = hit.power === 'less' ? left : 0;
        return cutAtText(stage, [...columns(0, left), ...stage.around([...columns(left, right), ...columns(right, w)])]);
    }

    // On its way back the leaf lies down where the strips that land together have to be flat.
    function foldAt(piece, time, {pieces, power}) {
        const isEarly = ({land}) => land <= power.talk[1];
        const early = isEarly(piece);
        const line = piece.line ||= pieces.filter(other => !other.still && isEarly(other) === early).sort((a, b) => a.land - b.land);
        const next = line.find(({land}) => land > time) || piece;
        const last = line.filter(({land}) => land <= time).pop() || {land: next.land - (early ? 60 : 130), from: next.from + next.wide};
        return mix(last.from, next.from, (time - last.land) / (next.land - last.land));
    }

    // The cards of the town. Up is above 0, and a card tells the tone of each cell that it has.
    const TOWERS = [[-15, 6, 50], [15, 6, 62], [0, 9, 84]];
    const CARDS = {
        castle(x, y) {
            for (const [middle, half, high] of TOWERS) {
                const [across, over] = [Math.abs(x - middle), y - high];
                if (across < half && over < 0) return across < 2 && y % 22 > 13 ? 2 : x > middle + half / 3 ? 0 : 1;
                if (over >= 0 && across < half + 3 - over * 0.42) return x > middle ? 0 : 2;
            }
            if (Math.abs(x) > 23 || y > 29 + (x & 2)) return -1;
            return Math.hypot(x, Math.max(y - 9, 0)) < 5 || !(y & 3) || !((x + (y >> 2 & 1) * 3) % 7) ? 0 : 1;
        },
        house(x, y) {
            const across = Math.abs(x);
            if (y > 10) return across < 22 - y ? Math.min(y & 3, 1) : -1;
            return across > 7 ? -1 : Math.abs(across - 4) < 2 && y > 4 && y < 9 ? 2 : x > 0 ? 0 : 1;
        },
        tree: (x, y) => (y < 5 ? (Math.abs(x) < 2 ? 0 : -1) : Math.abs(x) < (32 - y) * 0.24 + (32 - y) % 9 * 0.5 ? (x > 1 ? 0 : 1) : -1),
        hill: (x, y) => (y < 20 - x * x / 60 ? ((x + y * 2) % 9 < 2 ? 1 : 0) : -1),
        // These two hang on threads.
        moon: (x, y) => (Math.hypot(x, y - 18) < 17 && Math.hypot(x - 8, y - 23) > 13 ? 2 : x === -8 && y > 30 ? 0 : -1),
        cloud(x, y) {
            const inside = Math.hypot(x, y - 9) < 9 || Math.hypot(x + 9, y - 6) < 6 || Math.hypot(x - 10, y - 6) < 6;
            return inside ? (y < 5 ? 0 : 1) : x === 0 && y > 16 ? 0 : -1;
        },
    };
    const SIZES = {castle: [26, 108], house: [12, 22], tree: [9, 32], hill: [35, 20], moon: [18, 120], cloud: [16, 110]};
    const paintCard = card => (x, y, depth, lit, {tones}) => {
        const at = (dx, dy) => CARDS[card](x + dx, -1 - y + dy);
        return at(0, 0) < 0 ? 0 : tones[at(1, 0) < 0 || at(-1, 0) < 0 || at(0, 1) < 0 ? 2 : at(0, 0)];
    };

    // Lines of print, on the back of the page and on the leaf that follows
    const print = (x, y, depth, lit, {tones: [dark, mid], left, first}) => (
        first && x < left / CELL + 2 || (y % 56 > 9 && y % 7 < 2 && (x * 5 + (y / 7 | 0) * 11) % 23 > 3) ? mid : dark);

    // The leaf that follows is the dark paper at the front of a book, with a print of small stars.
    const endpaper = (x, y, depth, lit, {tones: [dark, mid, , dusk], left, first}) => {
        const [u, v] = [(x + (y / 12 & 1) * 8) % 16 - 8, y % 12 - 6];
        return (first && x < left / CELL + 2) || Math.abs(u) * Math.abs(v) + Math.abs(u) + Math.abs(v) < 4 ? mid : (x + y) % 2 ? dark : dusk;
    };

    function setTown(stage) {
        const {w, h, hit, edge, scene: [left, , right, bottom], pieces, eye} = stage;
        const less = hit.power === 'less';
        // The leaf that follows the page
        for (let a = edge; a < w; a += 16) {
            const wide = Math.min(16, w - a);
            const high = less ? bottom : 0;
            stage.body(box(a, high, a + wide, h), {
                from: -1000, until: 1600, thick: 2, first: a === edge, hinge: [a, h / 2], front: endpaper, back: endpaper,
                fly(body, age, time) {
                    const s = Math.max(time - 260, 0) * TURNING - (a - edge);
                    if (s > 0) return curl(s, wide, time);
                    // It lies well below the page, but looks as if it lay close to it.
                    const [x, y, z] = seenAt(stage, a * CELL, h / 2 * CELL, -90);
                    return {x: x - a * CELL, y: y - h / 2 * CELL, z, size: 1 - z / LENS, deep: true};
                },
            }).tones = tonesOf(stage, 2, 3, 4, 1);
        }
        // The town stands on the open book: a card, its place and its depth. What hangs has a
        // height in the air, too, and the last number is a size.
        const floor = groundOf(stage);
        const across = k => mix(left, w, k);
        const street = Array.from({length: 12}, (_, i) => {
            const hill = i % 4 === 3;
            return [hill ? 'hill' : i % 4 === 1 ? 'house' : 'tree', across((i + 0.5) / 12), hill ? -640 : -190 - i * 97 % 260];
        });
        const beside = [
            ['castle', left / 2, -300], ['tree', 7, -160], ['tree', left - 9, -120], ['house', left - 21, -90],
            ['moon', left * 0.3, -420, 40], ['cloud', left * 0.75, -250, 58], ['cloud', left * 0.2, -120, 84],
        ];
        const below = [['castle', across(0.62), -90, 0, 0.5], ['house', across(0.72), -60], ['tree', across(0.5), -70]];
        const hanging = [['moon', across(0.24), -420, bottom + 24], ['cloud', across(0.45), -300, bottom + 13], ['cloud', across(0.88), -160, bottom + 19]];
        const more = left < 20 ? [...below, ...hanging] : less ? below : beside;
        for (const [card, x, z, air, size = 1] of [...street, ...more]) {
            const [half, high] = SIZES[card];
            const above = pieces.find(piece => piece.left / CELL <= x && piece.right / CELL > x && piece.bottom / CELL > bottom + 1);
            const [px, py] = seenAt(stage, x * CELL, (air || 0) * CELL, z);
            cutout(stage, box(-half, -high, half, 0), {
                hinge: [0, 0], thick: 6, front: paintCard(card), back: paintCard(card),
                fly({luck: [a]}, age, time) {
                    const up = time - 330 - (x - edge) / TURNING - a * 260;
                    if (up < 0) return null;
                    const stand = (1 - Math.exp(-up / 190) * Math.cos(up / 105)) * ease((above.land - time - 60) / 700);
                    const sway = Math.sin(time / 900 + x) * 0.03;
                    if (air) return {x: px, y: py - (1 - stand) * 900, z, roll: sway * 2, deep: true};
                    return {x: px, y: eye[1] + floor * CELL, z, tilt: (1 - stand) * 1.5 + sway, size, deep: true};
                },
            }).tones = distant(stage, clamp(-z / 1300));
        }
        flyHome(stage);
        const [night, dusk, paper, page, lines, mid, bright] = tonesOf(stage, 0, 1, 1.5, 2.12, 2.5, 3, 4);
        stage.view = backdrop(stage, (x, y) => {
            const down = y + 0.5 - h / 2;
            const depth = down > 0 ? floor / down * LENS - LENS : 9999;
            if (depth > 1100) return starAt(x, y) ? (starAt(x, y) > 1 ? bright : mid) : y / h > grain(x, y) ? dusk : night;
            // Lines of print run over it into the distance.
            const wide = (x - w / 2) * (LENS + depth) / LENS;
            const word = (Math.floor(wide / 3) * 5 + Math.floor(depth / 70) * 11) % 23 > 3;
            if (depth > 1060 || Math.abs(wide) < 1.5 || ((depth + 700) % 70 < 22 && word)) return lines;
            return grain(x, y) > depth / 1100 ? page : paper;
        });
    }

    Wreck.ways.Mythical.push(act('book', {
        less: {crumbs: 0}, max: {crumbs: 0}, cracks: false,
        cut: cutLeaf, setup: setTown, back: print,
        plan(piece, i, stage) {
            const {hit, edge, scene} = stage;
            const from = piece.left / CELL - edge;
            const loose = from < 24 ? -900 + from * 30 : (from - 24) / TURNING;
            return {
                from, first: from === 0, wide: (piece.right - piece.left) / CELL, hinge: [piece.left / CELL, piece.my], thick: 3, tones: tonesOf(stage, 2, 3, 4),
                order: -piece.left, trip: 0, loose, breaks: Math.max(loose, 0), still: hit.power === 'less' && (from < 0 || piece.bottom / CELL < scene[3]),
            };
        },
        strain: ({from, wide}, k, time) => curl(turnedBy(time) - from, wide, time),
        fly: (piece, age, time, stage) => curl(Math.min(turnedBy(time), foldAt(piece, time, stage)) - piece.from, piece.wide, time),
        // A line runs only around the whole leaf.
        rim: (x, y, depth, lit, {first, left, top, bottom, tones}) => (
            (first && x < left / CELL + 1) || y === top / CELL || y === bottom / CELL - 1 ? tones[1] : 0),
        sky: ({view}) => view(),
    }));

    // ---- Bubbles: the page is a honeycomb under water. Each cell of it is thrown off, caught in
    // a bubble and carried through the deep. One by one the bubbles drift home and pop. ----

    const POP = 230;   // How long before a piece lands its bubble pops

    function cutHoney(stage) {
        const {w, h} = stage;
        const size = w < 150 ? 17 : 25;
        const [wide, high] = [size * 1.5, size * 3 ** 0.5];
        const cells = [];
        for (let column = 0; column <= Math.ceil(w / wide); column++) for (let row = 0; row <= Math.ceil(h / high) + 1; row++) {
            const [x, y] = [column * wide, (row - (column & 1) / 2) * high];
            cells.push(Array.from({length: 6}, (_, k) => turned(k * Math.PI / 3).map((n, axis) => [x, y][axis] + n * size)));
        }
        return stage.around(cells);
    }

    // Where a piece is in the water: out with a jolt, then adrift around a place of its own,
    // near the player or far down. It comes to rest before the page, and falls in when it is free.
    function drift({mx, my, dx, dy, breaks, land, near, luck: [, b, c, d]}, time, stage) {
        const [age, left] = [time - breaks, land - time - POP];
        const out = (1 - Math.exp(-Math.max(age, 0) / 420)) * ease(left / 1700);
        const [x, y] = [mx + dx * 10 + Math.sin(time / 1500 + c * 6) * 9, my + dy * 6 + Math.cos(time / 1150 + d * 6) * 8];
        const there = seenAt(stage, x * CELL, y * CELL, near ? 60 + b * 240 : -160 - b * 1100);
        const jolt = Math.sin(clamp(age / 750) * Math.PI) * (near ? 90 : 230);
        const rest = 46 * clamp(left / POP + 1) ** 2;
        return [mix(mx * CELL, there[0], out), mix(my * CELL, there[1], out), mix(rest * ease(age / 300), there[2] + jolt, out)];
    }

    // A bubble is a thin skin with two spots of light on it.
    const skin = (x, y, depth, lit, {size, tones: [dark, mid, bright]}) => {
        const [far, angle] = [Math.hypot(x + 0.5, y + 0.5) / size, Math.atan2(y, x)];
        if (far > 1) return 0;
        if (far > 1 - 1.3 / size) return ink(mid, angle < -0.6 && angle > -2.7 ? 230 : 120);
        if (far > 0.76 && far < 0.87 && ((angle < -1.9 && angle > -2.8) || (angle > 0.6 && angle < 1))) return bright;
        return far ** 9 > grain(x, y) ? ink(mid, 70) : far > 0.6 ? ink(mid, 26) : ink(dark, 26);
    };

    function fillSea(stage) {
        const {h, x, pieces, jobs} = stage;
        flyHome(stage);
        // A bubble grows around each piece when it has left the page.
        jobs.push(() => pieces.filter(piece => !piece.still).forEach(piece => {
            const size = Math.ceil(Math.hypot(piece.right - piece.left, piece.bottom - piece.top) / CELL / 2) + 2;
            cutout(stage, box(-size, -size, size, size), {
                hinge: [0, 0], thick: 0, size, front: skin, back: skin, until: piece.land - POP,
                fly(body, age, time) {
                    const [x, y, z] = drift(piece, time, stage);
                    const wobble = Math.sin(time / 170 + piece.id) * 0.03;
                    return {x, y, z: z + 12, roll: wobble, size: ease((time - piece.breaks - 170) / 260) * (1 + wobble)};
                },
            }).tones = tonesOf(stage, 2, 3, 4);
        }));
        // The deep: light falls into it from the Pokémon, and corals grow at its bottom.
        const [tones, coral] = [tonesOf(stage, 0, 1, 1.3, 1.62, 2), tonesOf(stage, 1.5, 1.8, 2.2)];
        stage.view = backdrop(stage, (column, row) => {
            for (const [k, tall] of [[2, 15], [1, 27], [0, 36]]) {
                const at = column / (7 + k * 3) + k * 0.4;
                const [n, part] = [Math.floor(at), Math.abs(at % 1 - 0.5 + Math.sin(row / 6 + Math.floor(at) * 2) * 0.14)];
                const high = tall * (0.45 + (n * 7 + k) % 6 / 9);
                const up = (h - row) / high;
                const bump = (row + n * 3) % 6 / 40;
                if (up < 1 && part < 0.36 * (1 - up * up) + bump) return coral[part < 0.1 || grain(column, row) > 0.5 ? k : Math.max(k - 1, 0)];
            }
            const [slant, down] = [(column - x) / (row + 60), row / h];
            const ray = clamp(Math.sin(slant * 17) + Math.sin(slant * 41 + 1) * 0.6) * (1 - down * 0.7);
            return tones[Math.floor(clamp(0.62 - down * 0.45 + ray * 0.38) * 3.6 + grain(column, row))];
        });
    }

    // Jellyfish of light rise through the deep, and small bubbles between them.
    function swim(stage, time) {
        const {sky, w, h, scene: [left, , , bottom]} = stage;
        const [dark, mid, bright] = tonesOf(stage, 2, 2.25, 2.6);
        const rising = [[0.42, 0.2, 13], [0.7, 0.62, 8], [0.18, 0.86, 9]].map(([a, b, size]) => [left * a, h * (1.15 - (b + time / 26000) % 1.3), size]);
        const floating = [0, 1, 2].map(k => [mix(left, w, 0.2 + k * 0.32), bottom + 14 + Math.sin(time / 1400 + k * 2) * 6, 7 + k % 2 * 3]);
        [...floating, ...(left > 20 ? rising : [])].forEach(([cx, cy, size], k) => {
            const pulse = Math.sin(time / 330 + k * 2);
            const [wide, high] = [size * (1 + pulse * 0.12), size * (0.8 - pulse * 0.1)];
            for (let row = -Math.ceil(high); row <= 0; row++) for (let column = -Math.ceil(wide); column <= wide; column++) {
                const far = Math.hypot(column / wide, row / high);
                const lit = 0.9 - far * 0.7 - column / wide * 0.3 > grain(column + 99, row + 99);
                if (far < 1) sky.dot(cx + column, cy + row, far > 0.84 ? bright : lit ? mid : dark);
            }
            for (let arm = -2; arm <= 2; arm++) for (let down = 0; down < size * 1.7; down++) {
                const wave = Math.sin(down / 3.2 - time / 260 + arm) * (0.5 + down / 12);
                sky.dot(cx + arm * wide * 0.36 + wave, cy + down + 1, down % 3 && (arm + down) % 2 ? mid : dark);
            }
        });
        for (let k = 0; k < 44; k++) {
            const speed = 0.5 + k % 7 / 6;
            const rise = (k * 0.618 + time / 9000 * speed) % 1;
            sky.ring(k * 47.7 % w + Math.sin(time / 500 + k) * 2, h * (1.05 - rise * 1.1), k % 3 ? speed * 2 - 1 : 0, speed * 2, k % 4 ? mid : bright);
        }
    }

    Wreck.ways.Mythical.push(act('bubbles', {
        less: {crumbs: 30}, max: {crumbs: 80},
        cut: cutHoney, setup: fillSea, rim,
        plan: ({luck: [a]}, i, stage) => ({near: a < 0.24, thick: a < 0.5 ? 20 : 10, ...paper(stage)}),
        fly(piece, age, time, stage) {
            const [x, y, z] = drift(piece, time, stage);
            const {mx, my, breaks, land, luck: [, b, c]} = piece;
            // It turns over a whole number of times, so that it is upright when it is back.
            const turns = Math.round((land - breaks) / 2200 - 0.5) * (b > 0.5 ? 1 : -1);
            const over = turns * 2 * Math.PI * ease(age / (land - breaks - POP));
            const sway = Math.sin(age / 560) * 0.45 * ease(age / 400) * ease((land - time - POP) / 900);
            return {x: x - mx * CELL, y: y - my * CELL, z, axis: [...turned(c * 6), 0], turn: over + sway};
        },
        // Scales of a fish
        back: (x, y, depth, lit, {tones}) => tones[depth < 1.2 ? 2 : Math.hypot(x % 12 - 6, y % 6 - 6) % 3 < 1 ? 1 : 0],
        sky(stage, time) {
            stage.view();
            swim(stage, time);
        },
        // A bubble pops into drops.
        front({pieces, front, project}, time) {
            for (const {still, land, mx, my, tones, right, left} of pieces) {
                const age = time - land + POP;
                if (still || age < 0 || age > 300) continue;
                const [x, y] = project(mx * CELL, my * CELL, 46);
                const far = (right - left) / CELL * (0.9 - 0.35 * Math.exp(-age / 90));
                for (let k = 0; k < 14; k++) {
                    const [cos, sin] = turned(k / 7 * Math.PI);
                    front.gem(x + cos * far, y + sin * far + age * age / 9000, age < 130 && k % 2 ? 1 : 0, tones);
                }
            }
        },
    }));

    // ---- Orrery: the page is a map of the sky around the Pokémon. Its rings swing out of each
    // other and turn against each other, like orbits, among planets. One by one they fall in line. ----

    // Where the rings end, as parts of the way down to the edge of the scene. Each has the same
    // number of plates, so that their straight edges meet without a gap.
    const RINGS = [0.92, 1.4, 1.95, 2.6, 9];
    const PLATES = 18;

    function cutRings(stage) {
        const {x, y, scene} = stage;
        stage.plates = new Map();
        stage.dials = [];
        let inner = 0;
        return RINGS.flatMap((part, ring) => {
            const [low, outer] = [inner, part * (scene[3] - y)];
            inner = outer;
            return [...Array(PLATES).keys()].flatMap(k => {
                const at = (radius, n) => turned(n / PLATES * 2 * Math.PI).map((way, axis) => [x, y][axis] + way * radius);
                const plate = [...(low ? [at(low, k + 1)] : []), at(low, k), at(outer, k), at(outer, k + 1)];
                const parts = cutAtText(stage, stage.around([plate]));
                for (const part of parts) stage.plates.set(part, ring);
                // Where the page has no plate for a ring, it gets one of metal.
                if (ring && ring < 4 && (parts.length !== 1 || parts[0].length !== 4)) stage.dials.push({ring, plate, low, outer});
                return parts;
            });
        });
    }

    // Plates over the battle text come home early, and the others together with their ring.
    const lastOf = plates => Math.max(...plates.map(({land = 0}) => land));

    // How a ring stands: it turns around the Pokémon and swings around an axis that goes round,
    // and comes to rest when its part of the page has to be whole.
    function swingRing({ring, plates}, _, time) {
        const land = lastOf(plates);
        const free = 1 - Math.exp(-Math.max(time - ring * 60, 0) / 450);
        const away = free * ease((land - 160 - time) / 1700);
        const roll = (ring & 1 ? 1 : -1) * (ring === 4 ? 0.3 : 1.4) * free * ease((land - 160 - time) / (land * 0.75));
        // At the end it hangs before the page for a moment, and is pressed in.
        const z = 36 * free * clamp((land - time) / 160) + (ring & 1 ? 40 : -90) * away;
        return {roll, axis: [...turned(ring * 2.3 + time / 1700), 0], turn: (0.88 - ring * 0.15) * away, z};
    }

    // A dial has marks along its outer edge and a sign now and then.
    const dial = (x, y, depth, lit, {low, outer, centre: [cx, cy], tones: [dusk, dark, mid, bright]}) => {
        const [far, angle] = [Math.hypot(x + 0.5 - cx, y + 0.5 - cy), Math.atan2(y + 0.5 - cy, x + 0.5 - cx) / Math.PI * 180 + 180];
        if (depth < 1) return mid;
        // On a narrow ring all marks are smaller.
        const small = Math.min((outer - low) / 38, 1);
        const [edge, mark] = [(outer - far) / small, angle % 3 * far / 57];
        if (edge < 9 && edge > 3 && mark < 1 && (small > 0.6 || angle % 6 < 3)) return angle % 15 < 3 ? bright : mid;
        if (Math.abs(edge - 11) * small < 0.6 || Math.abs(far - low - 4 * small) < 0.6) return mid;
        const sign = Math.hypot((angle % 15 - 7.5) * far / 57, far - mix(low, outer, 0.42)) / small;
        if (sign < 6 && (sign > 4.6 || sign < 1.6)) return sign < 1.6 ? bright : mid;
        return grain(x, y) < 0.35 ? dark : dusk;
    };
    // A planet, lit from the side of the Pokémon, and the ring around one
    const planet = (x, y, depth, lit, {size, bands, tones}) => {
        const [u, v] = [(x + 0.5) / size, (y + 0.5) / size];
        const out = 1 - u * u - v * v;
        if (out < 0) return 0;
        const crater = Math.hypot(u + 0.3, v - 0.2) < 0.25 || Math.hypot(u - 0.3, v + 0.35) < 0.18;
        const ground = bands ? Math.sin((v + u * 0.35) * bands + Math.sin(u * 4)) * 0.45 : crater ? -0.8 : 0;
        const level = 0.4 + (u * 0.55 - v * 0.6 + Math.sqrt(out) * 0.7) * 2.1 + ground;
        return tones[Math.floor(clamp(level / 3.4) * 2.99 + grain(x, y))];
    };
    const halo = (x, y, depth, lit, {size, tones: [dark, mid, bright]}) => {
        const far = Math.hypot(x + 0.5, y + 0.5) / size;
        return far > 1 || far < 0.6 || Math.abs(far - 0.82) < 0.025 ? 0 : far > 0.94 ? bright : far > 0.82 || grain(x, y) > 0.5 ? mid : dark;
    };

    function openSky(stage) {
        const {w, h, x, y, hit, plates, pieces, dials, scene: [left, , , bottom]} = stage;
        const orbits = stage.orbits = RINGS.map((_, ring) => stage.body(null, {
            ring, hinge: [x, y], fly: swingRing, plates: pieces.filter(({shape}) => plates.get(shape) === ring),
        }));
        const less = hit.power === 'less';
        for (const {ring, plate, low, outer} of dials) {
            if (less && ring > 2) continue;
            stage.body(plate, {
                parent: orbits[ring], hinge: [x, y], thick: 12, low, outer, centre: [x, y], front: dial, back: dial,
                fly: (body, age, time) => (time < lastOf(orbits[ring].plates) ? {z: -8, deep: true} : null),
            }).tones = tonesOf(stage, 1, 2, 2.4, 3.2);
        }
        // Planets: some drift far behind the page, and others fly around the Pokémon, close by.
        const {side: [sx], below: [, by]} = gaps(stage);
        const across = k => mix(left, w, k);
        function globe(size, bands, dim, fly, turn) {
            const look = {hinge: [0, 0], thick: 0, from: -1000};
            const tones = [...tonesOf(stage, 0), ...distant(stage, dim)];
            cutout(stage, box(-size, -size, size, size), {...look, size, bands, front: planet, back: planet, fly}).tones = tones;
            if (!turn) return;
            // The far half of its ring is painted before it, and the near half after it.
            const joint = stage.body(null, {hinge: [0, 0], fly: (body, age, time) => ({...fly(body, age, time), ...turn})});
            const wide = size * 1.85;
            for (const half of [[-wide, 0], [0, wide]]) {
                cutout(stage, box(-wide, half[0], wide, half[1]), {...look, parent: joint, size: wide, front: halo, back: halo, fly: () => ({})}).tones = tones.slice(1);
            }
        }
        const still = (column, row, z) => (body, age, time) => {
            const [x, y] = seenAt(stage, column * CELL, (row + Math.sin(time / 1300 + column) * 2) * CELL, z);
            return {x, y, z, roll: 0.02 * Math.sin(time / 900), deep: true};
        };
        const orbit = (far, speed, start, lean) => (body, age, time) => {
            const [cos, sin] = turned(start + time * speed).map(part => part * far * (bottom - y) * CELL);
            return {x: hit.x + cos, y: hit.y + sin * Math.cos(lean), z: sin * Math.sin(lean) - 60, deep: time > 2400 || undefined};
        };
        if (left > 20 && !less) {
            globe(30, 13, 0.2, still(sx, h * 0.3, -420), {tilt: 1.15, swing: 0.35});
            globe(13, 0, 0.35, still(sx + 14, h * 0.62, -640));
        }
        globe(34, 9, 0.25, still(across(less ? 0.7 : 0.3), by + 12, -520), {tilt: -1.2, swing: 0.3});
        globe(16, 0, 0.3, still(across(less ? 0.88 : 0.72), by - 2, -760));
        globe(10, 5, 0, orbit(1.3, 0.0011, 0.2, 0.5));
        globe(14, 0, 0.1, orbit(1.9, -0.0008, 3.2, -0.45));
        // A map of the stars
        const [night, faint, line, mid] = tonesOf(stage, 1, 1.45, 1.9, 3);
        stage.signs = Array.from({length: 40}, (_, k) => {
            const [far, angle] = [60 + k * 37 % 220, Math.floor(k / 4) * 1.1 + (k * 7 % 5) * 0.09];
            return [x + Math.cos(angle) * far, y + Math.sin(angle) * far];
        });
        stage.view = backdrop(stage, (column, row) => {
            const [far, angle] = [Math.hypot(column - x, row - y), Math.atan2(row - y, column - x) / Math.PI * 180 + 180];
            if (far % 44 < 1 || (far % 44 < 5 && angle % 5 * far / 57 < 1) || angle % 30 * far / 57 < 1) return line;
            if (starAt(column, row)) return mid;
            return clamp(1.1 - far / 330) * 0.7 > grain(column, row) ? faint : night;
        });
    }

    Wreck.ways.Mythical.push(act('orrery', {
        less: {crumbs: 60}, max: {crumbs: 150},
        cut: cutRings, setup: openSky, rim,
        plan({shape}, i, stage) {
            const {hit, plates, orbits, x, y} = stage;
            const ring = plates.get(shape);
            return {
                ...paper(stage), ring, hinge: [x, y], parent: orbits[ring], thick: ring < 4 ? 24 : 12,
                breaks: ring * 60, loose: ring * 90 - 500, order: ring, trip: 0, still: hit.power === 'less' && ring > 2,
            };
        },
        strain: ({ring}, k, time) => ({roll: (ring & 1 ? 1 : -1) * 0.02 * k * (Math.floor(time / 120) & 1 ? 1 : 0.4), z: (ring & 1 ? 16 : -30) * k}),
        // When the battle text comes back, no ring may pass before it any more.
        fly: (plate, age, time) => ({deep: time > 1200 || undefined}),
        sky(stage) {
            const {view, signs, sky} = stage;
            view();
            const tones = tonesOf(stage, 2, 3, 4);
            signs.forEach((from, k) => k % 4 < 3 && sky.line(...from, ...signs[k + 1], tones[0]));
            signs.forEach(([x, y], k) => sky.gem(x, y, k % 3 ? 1 : 2, tones));
        },
    }));

    // ---- Ripple: the page is still water. A wave runs through its tiles, then they tip over and
    // float away on a sea under northern lights. One after the other they rise out of it again. ----

    const SPEED = 0.55;   // How fast the wave runs outward, in cells per ms
    const seaAt = stage => stage.eye[1] + groundOf(stage) * CELL;   // How deep the sea lies, in px

    // Where a tile floats, in px
    function berth({mx, luck: [a, b, c]}, stage, time) {
        const {w, h, eye, scene: [, , , bottom]} = stage;
        const row = Math.max(bottom + 3, h / 2 + 8) + (textLine(stage) - bottom) * 0.9 * b;
        const deep = LENS - (seaAt(stage) - eye[1]) * LENS / (row * CELL - eye[1]);
        const [x] = seenAt(stage, (mix(mx, w * a, 0.35) + Math.sin(time / 1700 + c * 6) * 4) * CELL, 0, deep);
        return [x, seaAt(stage), deep];
    }

    function wade(tile, age, time, stage) {
        const {mx, my, land, luck: [, , c]} = tile;
        const left = land - time;
        // The wave: a tile rises, dips, and leans with the slope.
        const beat = age / 85 - 0.6;
        const swell = Math.exp(-(((age - 170) / 190) ** 2));
        const [high, slope] = [Math.sin(beat) * 180 * swell, Math.cos(beat) * 0.75 * swell];
        const over = ease((age - 240) / 620) * ease(left / 1250);
        const [sx, sy, sz] = berth(tile, stage, time);
        const [nod, bob] = turned(time / 330 + mx / 14).map(part => part * over);
        const lean = slope * (1 - over);
        return {
            x: (sx - mx * CELL) * over, y: (sy - my * CELL) * over - Math.sin(over * Math.PI) * 90 - bob * 13, z: mix(high, sz, over),
            roll: (c - 0.5) * 1.6 * over, swing: tile.dx * lean + bob * 0.1, tilt: 1.5 * over - tile.dy * lean + nod * 0.09,
        };
    }

    // A lamp of paper with a flame inside. Its four sides look alike.
    const lamp = (x, y, depth, lit, {tones: [dark, mid, bright]}) => (
        depth < 1 ? dark : Math.abs(x) % 5 !== 2 && 1.15 - Math.hypot(x, y - 3) / 11 > grain(x, y) ? bright : mid);
    const lampSide = (x, ...more) => lamp(x - 7, ...more);

    function openSea(stage) {
        const {w, h, hit, jobs, pieces, eye, scene: [left, , , bottom]} = stage;
        jobs.push(() => pieces.filter(({still}) => !still).forEach(tile => {
            // Drops fall where a tile dives in, and where it rises.
            const [x, y] = stage.project(...berth(tile, stage, tile.land));
            for (const time of [tile.breaks + 700, tile.land - 950]) stage.scatter(x, y, time, 4, -Math.PI / 2);
        }));
        // Some lamps float, and others rise into the sky.
        const shore = seaAt(stage);
        const lamps = Array.from({length: 7}, (_, k) => [mix(left, w, (k + 0.5) / 7), -330 - k * 383 % 620, 0]);
        if (hit.power === 'max' && left > 20) lamps.push(...[0.25, 0.7, 0.45, 0.85, 0.15].map((k, i) => [left * k, -260 - i * 170, i * 0.2 + 0.1]));
        stage.lamps = lamps.map(([column, z, rise], k) => stage.body(box(-7, -9, 7, 9), {
            hinge: [0, 0], thick: 56, from: -1000, front: lamp, back: lamp, wall: lampSide, tones: tonesOf(stage, 2, 3, 4),
            fly(body, age, time) {
                const up = rise && (rise + time / 15000) % 1;
                const [x] = seenAt(stage, column * CELL, 0, z);
                const y = shore - 34 + Math.sin(time / 330 + k * 2) * 7 - up * 900;
                return {x: x + Math.sin(time / 1100 + k) * 14, y, z, swing: 0.6 + time / 2400 + k, roll: Math.sin(time / 700 + k) * 0.08, deep: true};
            },
        }));
        flyHome(stage);
        // How far the rings on the water have come at each cell. The middle is below the Pokémon.
        stage.rings = new Float32Array(w * h);
        for (let y = Math.ceil(h / 2); y < h; y++) jobs.push(() => {
            const scale = (shore - eye[1]) / (y * CELL + 2 - eye[1]);
            for (let x = 0; x < w; x++) stage.rings[y * w + x] = Math.hypot((x * CELL - eye[0]) * scale + eye[0] - hit.x, (scale - 1) * LENS - 420);
        });
    }

    // Curtains of light stand in the sky, and the water shows them once more, shaken by its rings.
    function shine(stage, time) {
        const {w, h, rings, hit, sky, lamps, project} = stage;
        const {data, open} = sky;
        const tones = tonesOf(stage, 0, 1, 1.55, 2, 2.3, 2.65, 3);
        const shore = h / 2;
        const curtains = Array.from({length: w + 20}, (_, x) => [
            (0.5 + 0.5 * Math.sin(x * 0.075 + 1.9 * Math.sin(x * 0.023 + time / 2300))) * (0.75 + 0.25 * Math.sin(x * 0.9 + time / 400)),
            shore * (0.6 + 0.2 * Math.sin(x * 0.034 + time / 2900))]);
        const light = (x, y) => {
            const [strong, low] = curtains[x];
            return strong * Math.max(y > low ? 1 - (y - low) / 9 : 1 - (low - y) / 58, 0);
        };
        for (let i = 0; i < data.length; i++) {
            if (!open[i]) continue;
            const [x, y] = [i % w, i / w | 0];
            if (y < shore) {
                data[i] = starAt(x, y) ? tones[5] : tones[Math.floor(light(x, y) * 4.4 + y / shore + grain(x, y))];
                continue;
            }
            const wave = Math.sin(rings[i] / 34 - time / 210);
            const mirrored = light(clamp((x + wave * 5) / w) * w | 0, Math.max(2 * shore - y, 0));
            const crest = wave > 0.72 ? clamp(1.5 - rings[i] / 1300) : 0;
            data[i] = tones[Math.floor(0.7 + (y - shore) / shore * 1.1 + mirrored * 2.6 + crest * 1.3 + grain(x, y))];
        }
        // The lamps shine on the water below them.
        for (const {where} of lamps) {
            if (!where) continue;
            const [x, y, scale] = project(where[0], seaAt(stage) + 4, where[2]);
            for (let k = 1; k < 26 * scale; k++) {
                const wide = Math.max(5 * scale - k / 6 + Math.sin(k * 1.7 + time / 340) * 1.4, 0);
                if (k % 3) sky.line(x - wide, y + k, x + wide, y + k, tones[k % 2 ? 5 : 6]);
            }
        }
    }

    Wreck.ways.Mythical.push(act('ripple', {
        less: {crumbs: 0}, max: {crumbs: 0}, cracks: false,
        cut: stage => stage.grid(stage.w < 150 ? 25 : 30, 28), setup: openSea, fly: wade, rim,
        // With less force only the tiles below the scene go.
        plan: ({far, top}, i, stage) => ({
            ...paper(stage), thick: 20, trip: 0, breaks: far / SPEED - 60, loose: -900 + far * 2,
            still: stage.hit.power === 'less' && top / CELL < stage.scene[3] - 1,
        }),
        strain: ({far, dx, dy}, k, time) => {
            const beat = time / 160 - far / 11;
            return {z: Math.sin(beat) * 14 * k - 8 * k, swing: dx * Math.cos(beat) * 0.1 * k, tilt: -dy * Math.cos(beat) * 0.1 * k};
        },
        sky: shine,
    }));
})();
