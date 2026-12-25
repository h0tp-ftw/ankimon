// The stage on which a rare Pokémon's entrance blows the page apart, in three dimensions.
// It cuts a picture of the page into flat bodies with a front, an edge and a back, moves
// them in one space behind and before the page, and brings every piece home in time.
//
// The real page is never touched. The bodies and the world behind them lie over it, and
// where a piece is back in its place, nothing covers the page any more.
//
// How to write an act:  const Meteor = Stage3D.act('meteor', {cut, fly, ...});  Only these two
// parts are needed, and wreck-glass.js is an example. Shapes and drawings are measured in cells
// of 4 px, poses in px, turns in radians, and times in ms after the burst, below 0 in the charge.
//
//   less, max           Numbers of the act's own for stage.power. Also `crumbs`, how many bits
//                       fly, and `rest`, from when to when the last pieces land.
//   cut(stage)          Gives the pieces: convex shapes [[x, y], ...], clockwise. Ready are
//                       stage.shards(count), grid(width, height), strips(count, angle) and
//                       rings(radii, wedges). around(shapes) fits your own to the page.
//   setup(stage)        Runs once the pieces are cut, to add free bodies or to set stage.eye. The
//                       eye is over [x, y] in px. null looks at each body straight on.
//   plan(piece, i, stage)  Gives what is special about a piece, `i` from the Pokémon outward:
//       still           It stays in the page. With `less` the farther half does.
//       order, trip     Who lands first (equals land together), and how long the way home is.
//       breaks, loose   When it flies, and when it starts to strain. A wave from the Pokémon.
//       hinge, parent   The point [x, y] it turns around, and the body that it hangs on.
//       thick, spin     Its edge in px, with real sides from 16 on. Whole turns on the way home.
//       mirror          true: from behind one sees the front the wrong way round, not a back.
//       rim, back, wall, fly  Its own instead of the act's. All other names are the act's to use.
//   fly(body, age, time, stage)  Gives the pose `age` ms after it broke. null is out of sight.
//       x, y, z         Away from its place. The player's eye is at z = 760, the page at 0.
//       roll, swing, tilt  Turns like a wheel, then a door, then a lid.
//       axis, turn      Then one more turn, around any axis [x, y, z].
//       size, fade, deep   Scale, opacity, and if the page hides it, which it does below z = 0.
//       From land - trip on, the engine brings a piece home from wherever it is.
//       A body knows its middle `mx`, `my`, how `far` it is from the Pokémon and which way (`dx`,
//       `dy`), four numbers of `luck` from 0 to 1, its three `tones`, when it will `land`, and
//       `where` it was in the last picture: [x, y, z] in px, or null.
//   strain(piece, k, time)  The pose in the charge, while `k` goes from 0 to 1. false: none.
//   sky, front(stage, time)  Draw the world behind the page on stage.sky, and what is before
//                       everything on stage.front. The tools are in wreck-tools.js, makeLayer.
//   rim, back, wall     Painters (x, y, depth, lit, body) => ink or 0 of the rim over the front,
//                       the back and the sides. `depth` is how far inside a cell lies, and `lit`
//                       is above 0 on the side of the light. On a side y goes from front to back.
//   cracks, shade       false: no cracks in the charge, no shadow on what turns from the light.
//
// The stage has the size `w`, `h`, the Pokémon at `x`, `y`, the `scene` [left, top, right, bottom],
// the `hit`, `random()`, and all `pieces`. It can also do this:
//   body(shape, {front, fly, from, until, ...})  Adds a free body with a painter for its front.
//                       Draw it around [0, 0], and its pose is where it is in the window. With
//                       `page: true` it is a copy of that place of the page. A body with the shape
//                       null is a joint for others to hang on.
//   project(x, y, z)    Where a point in px is seen: [column, row, scale].
//   scatter(x, y, time, count)  Throws crumbs from a cell.
// Words stay readable by themselves: pieces over the buttons and the battle text land first,
// and then everything passes behind these two boxes, as it always does behind the scene.
const Stage3D = (() => {
    'use strict';

    const {CELL, ICE, VOID, PAINT, grain, ink, boxOf, newCanvas, middle, sidesOf, rowsOf, outlineOf, paintCells, cuts, makeLayer, paintPage} = WreckTools;
    const PICTURE = 41;   // Milliseconds: 24 pictures a second, like an old console
    const CHARGE = 1000;
    const WAVE = 1.5;     // How fast the break runs outward, in cells per ms
    const LENS = 760;     // How far the player's eye is from the page
    const DEGREES = 180 / Math.PI;
    // From when to when the pieces land: over the menu, over the dialogue box and elsewhere.
    // Safety: a place that breaks and is whole again within a second flashes too much.
    const POWER = {
        less: {crumbs: 90, menu: [1300, 1600], talk: [1600, 2250], rest: [2700, 4700], seal: 500},
        max: {crumbs: 220, menu: [1300, 1600], talk: [1650, 2300], rest: [2850, 8500], seal: 800},
    };

    const clamp = value => Math.min(Math.max(value, 0), 1);
    let stage = null;

    // ---- Bodies ----

    function addBody(shape, more) {
        const {w, h, x, y, hit, random, bodies} = stage;
        const id = bodies.length;
        const tones = (hit.jewels && id % 3 === 0 ? ICE : hit.light).map(color => ink(color));
        const body = {id, shape, tones, hinge: [0, 0], thick: 8, trip: 0, away: false, luck: []};
        if (shape) {
            const rows = rowsOf(shape, more.free ? [-999, -999, 999, 999] : [0, 0, w, h]);
            if (!rows.length) return null;
            Object.assign(body, {rows}, outlineOf(rows));
            const [mx, my] = middle(shape);
            const far = Math.hypot(mx - x, my - y) || 1;
            Object.assign(body, {mx, my, hinge: [mx, my], far, dx: (mx - x) / far, dy: (my - y) / far});
        }
        body.luck.push(random(), random(), random(), random());
        bodies.push(Object.assign(body, more));
        return body;
    }

    function freeBody(shape, {from = 0, until = stage.power.rest[1], ...more} = {}) {
        const body = addBody(shape, {free: true, breaks: from, loose: from, land: until, ...more});
        if (shape) stage.jobs.push(() => make(body));
        return body;
    }

    // A body is made of flat sheets: `at` is where one lies on it, and `seen` tells if the eye sees it.
    function make(body) {
        const {shape, rows, left, top, right, bottom, thick, page, hinge: [hx, hy]} = body;
        const {act} = stage;
        const [width, height, box] = [right - left, bottom - top, [left, top, right, bottom]];
        const painter = name => body[name] || act[name] || PAINT[name];
        const lay = (canvas, matrix, seen, w = width, h = height) => {
            canvas.style.cssText = `width: ${w}px; height: ${h}px; opacity: 0`;
            return {canvas, at: new DOMMatrix(matrix), seen};
        };
        const flat = z => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, left - hx * CELL, top - hy * CELL, z, 1];
        const [rim, back, shadow] = paintCells(shape, rows, box, body, [page ? painter('rim') : body.front || painter('back'), painter('back'), () => ink(VOID[0])]);
        // A thin body needs no sides: its back shows beside its front.
        const sides = thick < 16 ? [] : sidesOf(shape).map(({ax, ay, bx, by, length, lit}) => {
            const [ux, uy, x, y] = [(bx - ax) / length, (by - ay) / length, (ax - hx) * CELL, (ay - hy) * CELL];
            const [w, h] = [Math.ceil(length), Math.ceil(thick / CELL)];
            const [wall] = paintCells([[0, 0], [w, 0], [w, h], [0, h]], Array.from({length: h}, (_, row) => [row, 0, w]), [0, 0, w * CELL, h * CELL], body,
                [(u, v, depth) => painter('wall')(u, v, depth, lit, body)]);
            return lay(wall, [ux, uy, 0, 0, 0, 0, -1, 0, uy, -ux, 0, 0, x, y, 0, 1], eye => (eye.x - x) * uy > (eye.y - y) * ux, length * CELL, thick);
        });
        const under = lay(back, flat(-thick), eye => !sides.length || eye.z < -thick);
        const face = lay(page ? newCanvas(width * devicePixelRatio, height * devicePixelRatio) : rim, flat(0), eye => body.mirror || eye.z > 0);
        const node = document.createElement('div');
        body.made = {node, rim, face, under, sheets: [under, ...sides, face], shadow: lay(shadow, flat(0))};
        node.append(...[...body.made.sheets, ...(act.shade === false ? [] : [body.made.shadow])].map(sheet => sheet.canvas));
        if (page) dress(body, stage.picture);
    }

    // Puts the page on the front of a piece.
    function dress({made: {face, rim}, outline, left, top, right, bottom}, picture) {
        const context = face.canvas.getContext('2d');
        context.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, -left * devicePixelRatio, -top * devicePixelRatio);
        context.imageSmoothingEnabled = false;
        context.save();
        context.clip(new Path2D(outline));
        context.drawImage(picture, 0, 0, innerWidth, innerHeight);
        context.drawImage(rim, left, top, right - left, bottom - top);
        context.restore();
    }

    // ---- The stage, set up when the light starts to gather. ----

    // The scene and the window. When they change, the pieces have to fit the page again.
    const size = () => {
        const {left, top, right, bottom} = boxOf('.battle-scene');
        return [left, top, right, bottom, innerWidth, innerHeight];
    };

    function build(act, hit, burst) {
        const [left, top, right, bottom] = size();
        const host = document.createElement('div');
        host.className = 'wreck-stage';
        host.inert = true;
        host.setAttribute('aria-hidden', 'true');
        let seed = 4217;
        const {rest, ...limits} = POWER[hit.power];
        const wish = {rest, ...act[hit.power]};
        stage = {
            act, hit, burst, host, project, w: Math.ceil(innerWidth / CELL), h: Math.ceil(innerHeight / CELL), x: hit.x / CELL, y: hit.y / CELL,
            scene: [Math.ceil(left / CELL), Math.ceil(top / CELL), Math.floor(right / CELL), Math.floor(bottom / CELL)],
            power: {...limits, ...wish, menu: limits.menu, talk: limits.talk, seal: limits.seal, rest: [Math.max(wish.rest[0], limits.talk[1]), Math.min(wish.rest[1], rest[1])]},
            eye: [innerWidth / 2, innerHeight / 2], random: () => (seed = seed * 16807 % 2147483647) / 2147483647,
            bodies: [], jobs: [], crumbs: [], body: freeBody, scatter, deep: document.createElement('div'), size: `${size()}`, last: 0,
        };
        for (const [name, cut] of Object.entries(cuts)) stage[name] = (...how) => cut(stage, ...how);
        stage.sky = makeLayer(stage, 0);
        stage.front = makeLayer(stage, 1);
        stage.pieces = act.cut(stage).map(shape => addBody(shape, {page: true})).filter(Boolean);
        if (act.setup) act.setup(stage);
        plan();
        findEdges();
        // The nearest pieces break first, so they are made first.
        const flying = stage.pieces.filter(piece => !piece.still).sort((a, b) => a.loose - b.loose);
        stage.jobs.unshift(() => (stage.picture = paintPage()), ...flying.map(piece => () => make(piece)));
        host.append(stage.sky.canvas, stage.deep, stage.front.canvas);
        document.body.append(host);
        stage.frame = requestAnimationFrame(loop);
    }

    // Making the bodies takes a while, so a few are made in each frame of the charge, most of
    // them when nothing has to be drawn.
    function work(ms) {
        const end = performance.now() + ms;
        while (stage.jobs.length && performance.now() < end) stage.jobs.shift()();
    }

    // Who flies, and when each piece lands: first over the menu, then over the dialogue box,
    // then around the scene like the hand of a clock, to end beside the Pokémon.
    function plan() {
        const {act, pieces, power, hit, scene: [left, top, right, bottom]} = stage;
        const corner = Math.atan2(bottom - top, right - left) + 0.04;
        const hand = ({mx, my}) => (Math.atan2(my - (top + bottom) / 2, mx - (left + right) / 2) + corner + 2 * Math.PI) % (2 * Math.PI);
        const [menu, talk] = ['#commands', '#dialogue'].map(boxOf);
        const over = (piece, box) => piece.left < box.right && piece.right > box.left && piece.top < box.bottom && piece.bottom > box.top;
        const waves = {menu: [], talk: [], rest: []};
        [...pieces].sort((a, b) => a.far - b.far).forEach((piece, i) => {
            Object.assign(piece, {still: hit.power === 'less' && i >= pieces.length * 0.55, order: hand(piece), trip: 1100, breaks: piece.far / WAVE});
            Object.assign(piece, act.plan && act.plan(piece, i, stage));
            piece.loose ??= act.strain === false ? piece.breaks : piece.far * 3.2 - 560;
            if (!piece.still) waves[over(piece, menu) ? 'menu' : over(piece, talk) ? 'talk' : 'rest'].push(piece);
        });
        for (const [name, list] of Object.entries(waves)) {
            const [from, to] = power[name];
            const orders = [...new Set(list.map(piece => piece.order))].sort((a, b) => a - b);
            for (const piece of list) {
                piece.land = from + (to - from) * (orders.indexOf(piece.order) + 1) / orders.length;
                // Whatever the act wishes, there is time to fly and to come home.
                piece.breaks = Math.min(piece.breaks, piece.land - 500);
                piece.loose = Math.min(piece.loose, piece.breaks);
                piece.trip = Math.min({menu: 600, talk: 750, rest: piece.trip}[name], piece.land - piece.breaks - 200);
                // Seams over the buttons and the battle text seal quickly, so that these can be read.
                piece.glow = name === 'rest' ? 620 : 240;
            }
        }
    }

    // Cells between two pieces are the cracks first, and the seams later. Crumbs break off them.
    function findEdges() {
        const {w, h, x, y, pieces, power, random} = stage;
        const [owner, edges] = [new Int16Array(w * h).fill(-1), []];
        pieces.forEach(({rows}, i) => rows.forEach(([row, from, to]) => owner.fill(i, row * w + from, row * w + to)));
        for (let i = 0; i < owner.length; i++) for (const next of [i + 1, i + w]) {
            if (next >= owner.length || (next === i + 1 && next % w === 0) || owner[i] === owner[next]) continue;
            const cell = owner[i] < 0 ? next : i;
            const [a, b = a] = [pieces[owner[cell]], pieces[owner[next]]];
            if (!a.still || !b.still) edges.push({cell, a, b, far: Math.hypot(cell % w - x, (cell / w | 0) - y), order: random()});
        }
        stage.edges = edges;
        for (let i = 0; i < power.crumbs && edges.length; i++) {
            const {cell, far} = edges[Math.floor(random() * edges.length)];
            const [px, py] = [cell % w, cell / w | 0];
            scatter(px, py, far / WAVE, 1, Math.atan2(py - y, px - x));
        }
    }

    // Throws crumbs from a place, at a time, all around or with an angle to one side.
    function scatter(x, y, start, count, angle = null) {
        const {crumbs, random} = stage;
        for (let i = 0; i < count; i++) {
            const way = (angle ?? random() * 6.3) + (random() - 0.5) * 1.4;
            const speed = 25 + random() * 76;
            crumbs.push({x, y, start, dx: Math.cos(way) * speed, dy: Math.sin(way) * speed, life: 600 + random() * 900});
        }
    }

    // ---- Motion ----

    // Strained in the charge, some pieces sink and others lift, so that light shows between them.
    const strain = ({id, dx, dy, luck: [, a, b, c]}, k, time) => {
        const shake = Math.floor(time / 120 + id) % 2 ? 1 : -1;
        return {x: dx * 6 * k, y: (dy * 6 + shake) * k, z: (c < 0.65 ? -44 : 30) * k, axis: [-dy, dx, 0], turn: (a * 0.5 - 0.25) * k, roll: (b * 0.08 - 0.04) * k};
    };

    // Where the act has a body, from its own pose and those of the bodies that it hangs on.
    function flight(body, time) {
        if (body.flown && body.flown.time === time) return body.flown;
        const {act} = stage;
        const {free, breaks, loose, parent, hinge: [hx, hy]} = body;
        const strained = !free && time < breaks;
        const pose = strained ? (act.strain || strain)(body, clamp((time - loose) / 420), time) : (body.fly || act.fly)(body, time - breaks, time, stage);
        const base = parent && !strained ? flight(parent, time) : {pose, frame: new DOMMatrix()};
        body.flown = {time, pose: base.pose && pose};
        if (body.flown.pose) {
            const {x = 0, y = 0, z = 0, tilt = 0, swing = 0, roll = 0, axis = [0, 0, 1], turn = 0, size = 1} = pose;
            const [px, py] = parent && !strained ? parent.hinge : [0, 0];
            body.flown.frame = base.frame.translate((hx - px) * CELL + x, (hy - py) * CELL + y, z).rotateAxisAngleSelf(...axis, turn * DEGREES)
                .rotateAxisAngleSelf(1, 0, 0, tilt * DEGREES).rotateAxisAngleSelf(0, 1, 0, swing * DEGREES).rotateSelf(0, 0, roll * DEGREES).scaleSelf(size, size, size);
        }
        return body.flown;
    }

    // From wherever a piece is, it turns the shortest way, comes a little out of its hole and is pressed in.
    function homeward({hinge, spin = 0}, {m11, m12, m13, m21, m22, m23, m31, m32, m33, m41, m42, m43}, way) {
        const size = Math.hypot(m11, m12, m13);
        // The turn as one angle around one axis
        const part = (a, b, c, side = 0) => Math.sqrt(Math.max(1 + (a * m11 + b * m22 + c * m33) / size, 0)) * (side < 0 ? -1 : 1);
        const angle = 2 * Math.acos(clamp(part(1, 1, 1) / 2)) * DEGREES + spin * 360;
        const k = clamp(way / 0.84);
        const left = 1 - k * k * (3 - 2 * k);
        const [x, y] = hinge.map(n => n * CELL);
        return new DOMMatrix().translateSelf(x + (m41 - x) * left, y + (m42 - y) * left, m43 * left + Math.sin(clamp((way - 0.84) / 0.16) * Math.PI) * 34)
            .rotateAxisAngleSelf(part(1, -1, -1, m23 - m32), part(-1, 1, -1, m31 - m13), part(-1, -1, 1, m12 - m21) + 1e-6, angle * left)
            .scaleSelf(...Array(3).fill(1 + (size - 1) * left));
    }

    function project(x, y, z = 0) {
        const [ex, ey] = stage.eye || [stage.hit.x, stage.hit.y];
        const scale = z < LENS ? LENS / (LENS - z) : NaN;
        return [(ex + (x - ex) * scale) / CELL, (ey + (y - ey) * scale) / CELL, scale];
    }

    function moveBody(body, time) {
        const {made, rows, free, loose, land, trip, hinge: [hx, hy], thick, mx, my} = body;
        const {w, sky, deep, host, front} = stage;
        const away = time >= loose && time < land;
        if (away !== body.away && !free) for (const [row, from, to] of rows) sky.open.fill(away ? 1 : 0, row * w + from, row * w + to);
        body.away = away;
        const way = away && trip ? clamp((time - land + trip) / trip) : 0;
        let {pose, frame} = away ? flight(body, Math.min(time, land - trip)) : {};
        // A piece that went out of sight rises out of the depth.
        if (way && !pose) [pose, frame] = [{fade: 0}, new DOMMatrix().translateSelf(hx * CELL, hy * CELL, -900)];
        if (way) frame = homeward(body, frame, way);
        const at = pose && frame.transformPoint({x: (mx - hx) * CELL, y: (my - hy) * CELL, z: -thick / 2});
        body.where = at && pose.size !== 0 && at.z < LENS * 0.92 ? [at.x, at.y, at.z] : null;
        made.node.style.visibility = body.where ? 'visible' : 'hidden';
        if (time >= land) made.node.remove();
        if (!body.where) return;
        // With no common eye, the player looks straight at each body.
        const [ex, ey] = stage.eye || [frame.m41, frame.m42];
        made.distance = Math.hypot(at.x - ex, at.y - ey, at.z - LENS);
        const lens = new DOMMatrix([1, 0, 0, 0, 0, 1, 0, 0, -ex / LENS, -ey / LENS, 1, -1 / LENS, 0, 0, 0, 1]).multiplySelf(frame);
        const eye = frame.inverse().transformPoint({x: ex, y: ey, z: LENS});
        const show = ({canvas}, place, opacity) => {
            canvas.style.opacity = opacity;
            if (opacity) canvas.style.transform = lens.multiply(place);
        };
        const fade = 1 - (1 - (pose.fade ?? 1)) * (1 - way);
        for (const sheet of made.sheets) show(sheet, sheet.at, sheet.seen(eye) ? fade : 0);
        // The more a face turns from the light and the farther it is, the darker, in steps.
        const light = (0.76 * frame.m33 - 0.35 * frame.m31 - 0.55 * frame.m32) / Math.hypot(frame.m31, frame.m32, frame.m33) * (eye.z > 0 ? 1 : -1);
        const dark = clamp((0.76 - light) * 0.6) + clamp(-at.z / 4000);
        show(made.shadow, (eye.z > 0 ? made.face : made.under).at, Math.min(Math.round(dark * 8) / 8, 0.75) * fade);
        // On its way home a piece stays on its side of the page.
        if (way && made.node.isConnected) return;
        const side = pose.deep ?? at.z < 0 ? deep : host;
        if (made.node.parentElement !== side) side.insertBefore(made.node, side === host ? front.canvas : null);
    }

    // ---- What is drawn ----

    function drawSeams(time) {
        const {act, w, h, edges, hit, power, front: {data}} = stage;
        const [dark, mid, bright] = hit.light.map(color => ink(color));
        const shade = ink(VOID[0], 150);
        // The cracks jump, wait and jump again.
        const gather = clamp(time / CHARGE + 1) * 5;
        const reach = act.cracks === false ? -1 : ((Math.floor(gather) + Math.min(gather % 1 * 2.6, 1)) / 5) ** 1.5 * Math.hypot(w, h) * 0.9;
        const ring = (time - power.rest[1]) * 0.5;
        for (const {cell, a, b, far, order} of edges) {
            const age = time - Math.max(a.land || 0, b.land || 0);
            const glow = Math.min(a.glow || 620, b.glow || 620);
            if (time < Math.max(a.breaks, b.breaks)) {
                // A crack is bright where it grows.
                if (far > reach && (time < 0 || reach < 0)) continue;
                data[cell] = time < 0 && reach - far < 14 ? bright : mid;
                if ((cell + 1) % w && cell + w < data.length) data[cell + w + 1] ||= shade;
            } else if (a.away !== b.away || (a === b && a.away)) data[cell] = a === b ? mid : dark;
            else if (!a.away && age < glow) {
                // A new seam glows, throws a few sparks and seals bit by bit.
                if (order > age / glow) data[cell] = age < glow * 0.2 && glow > 300 ? bright : age < glow * 0.6 ? mid : dark;
                if (order < 0.05 && glow > 300) data[Math.max(cell - Math.floor(age / 60) * w, 0)] = age < 300 ? bright : mid;
            }
            // When the page is whole, one last ring of light runs along all seams.
            if (ring > 0 && order < 0.7 && Math.abs(far - ring) < 10) data[cell] = bright;
        }
    }

    // Everything passes behind the scene, and behind the menu and the text once they are whole.
    // Their words must read, so no spark lands on them as soon as their first piece is home.
    function keepClear(time) {
        const {w, h, power, host, front} = stage;
        const [left, top, right, bottom] = size();
        let clip = `M0 0H${innerWidth}V${innerHeight}H0ZM${left} ${top + 4}h4v-4H${right - 4}v4h4V${bottom - 4}h-4v4H${left + 4}v-4h-4Z`;
        for (const [selector, [from, to]] of [['#commands', power.menu], ['#dialogue', power.talk]]) {
            const box = boxOf(selector);
            const [a, b, c, d] = [box.left, box.right, box.top, box.bottom].map((n, i) => Math.min(Math.max(Math.round(n / CELL), 0), i < 2 ? w : h));
            if (time > from) for (let row = c; row < d; row++) front.open.fill(0, row * w + a, row * w + b);
            if (time > to + 240) clip += `M${box.left} ${box.top}H${box.right}V${box.bottom}H${box.left}Z`;
        }
        if (clip !== stage.clip) host.style.clipPath = `path(evenodd, "${clip}")`;
        stage.clip = clip;
    }

    function draw(time) {
        const {act, hit, pieces, bodies, crumbs, sky, front, deep} = stage;
        keepClear(time);
        // A piece that comes home carries the page as it is now.
        const ready = bodies.filter(body => body.made);
        const home = ready.filter(({page, made, land, trip}) => page && !made.fresh && time > land - Math.max(trip, 600));
        const picture = home.length && paintPage();
        for (const body of home) {
            dress(body, picture);
            body.made.fresh = true;
        }
        for (const body of ready) moveBody(body, time);
        // The nearest is painted last.
        ready.filter(body => body.where).map(body => body.made).sort((a, b) => b.distance - a.distance).forEach((made, i) => {
            if (made.rank !== i) made.node.style.zIndex = made.rank = i;
        });
        // What is under the page shows only through its holes.
        const holes = pieces.filter(piece => piece.away).map(piece => piece.outline).join('') || 'M0 0';
        if (holes !== stage.holes) deep.style.clipPath = `path("${holes}")`;
        stage.holes = holes;
        const ground = ink(VOID[0]);
        for (let i = 0; i < sky.data.length; i++) sky.data[i] = sky.open[i] ? ground : 0;
        if (act.sky) act.sky(stage, time);
        else sky.stars(time, ink(hit.light[1]));
        front.data.fill(0);
        drawSeams(time);
        if (act.front) act.front(stage, time);
        front.crumbs(crumbs, time, [hit.light, hit.jewels ? ICE : hit.light].map(light => light.map(color => ink(color))));
        sky.show();
        front.show();
    }

    // ---- The show ----

    function loop(now) {
        stage.frame = requestAnimationFrame(loop);
        try {
            const idle = now - stage.last < PICTURE;
            work(idle ? 8 : 3);
            if (idle) return;
            stage.last = now;
            const {act, hit, burst, power} = stage;
            if (now - burst > power.rest[1] + power.seal || !boxOf('.battle-scene').width) return clear();
            if (`${size()}` !== stage.size) {
                clear();
                build(act, hit, burst);
                work(Infinity);
            } else draw(now - burst);
        } catch (error) {
            // Whatever goes wrong, the page must not stay broken.
            console.error(error);
            clear();
        }
    }

    function clear() {
        if (!stage) return;
        cancelAnimationFrame(stage.frame);
        stage.host.remove();
        stage = null;
    }

    function act(name, parts) {
        const self = {name, ...parts};
        const charge = (hit, ms) => {
            clear();
            build(self, hit, performance.now() + ms);
        };
        // What strained in the charge breaks now.
        const blast = hit => {
            if (!stage || stage.act !== self || performance.now() - stage.burst > 500) charge(hit, 0);
            work(Infinity);
            stage.burst = performance.now();
            stage.last = 0;
        };
        return {name, charge, blast, clear};
    }

    return {act, strain, ink, grain, clamp, ICE, VOID, CELL};
})();
