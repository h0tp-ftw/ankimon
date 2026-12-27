// The burst of a rare Pokémon blows the page apart, and the page slowly repairs itself.
//
// A shock ring runs outward. What it reaches is hidden, and copies of its boxes, pictures
// and letters are thrown off. They have weight: they tumble, bounce off the window and
// the battle scene, and pile up. Later the pieces come home one by one. When the last
// piece of a thing is home, the real thing is shown again, with what it says by then.
const Shockwave = (() => {
    'use strict';

    const PIXEL = 4;
    const TICK = 1000 / 24;
    const GRAVITY = 3.2;   // Pixels a tick, each tick
    const RING = 620;      // Milliseconds until the ring has left the window
    const COLUMN = 8;      // The heap is measured in columns this wide.
    // Spreads light over the pixels without any blending.
    const GRAIN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];

    // The things around the scene, in the order in which they come home. In ms after the
    // burst: `from` is when the first piece leaves, `next` the wait for the next thing of
    // the same kind, `gap` the wait between pieces and `trip` how long one is under way.
    const THINGS = [
        {at: '#commands', from: 820, gap: 12, trip: 440, way: 'slam', solid: true},
        {at: '#dialogue', from: 1520, gap: 60, trip: 480, way: 'slam', solid: true},
        {at: '.replay-member-card', from: 2900, next: 330, gap: 70, trip: 700, way: 'drag', slab: true},
        {at: '#attacker-bar', from: 4700, gap: 110, trip: 520, way: 'hop'},
        {at: '.sidebar-nav .px-nav', from: 5000, next: 700, gap: 70, trip: 1000, way: 'hoist', slab: true},
        {at: '#attacker-heading', from: 5400, gap: 75, trip: 720, way: 'hop'},
        {at: '.nav-trigger', from: 6500, gap: 110, trip: 800, way: 'hop'},
        {at: '#entrances-btn', from: 6700, gap: 40, trip: 700, way: 'drop'},
        {at: '#replay-battle-counter', from: 6800, gap: 60, trip: 700, way: 'roll'},
        {at: '#page-title', from: 7000, gap: 110, trip: 900, way: 'roll', late: 8100},
    ];

    let show = null;
    let blasts = 0;
    // The same numbers in every frame of a blast, and others in the next blast
    const chance = n => {
        const s = Math.sin(n * 127.1 + blasts * 31.7) * 43758.5453;
        return s - Math.floor(s);
    };
    const either = n => chance(n) - 0.5;
    const snap = n => Math.round(n / PIXEL) * PIXEL;
    const cells = (...sizes) => sizes.map(n => Math.round(n / PIXEL));
    const rect = at => document.querySelector(at).getBoundingClientRect();
    const all = at => [...document.querySelectorAll(at)];
    const visible = el => el.getClientRects().length > 0;

    // How far the ring has to go to a point. Around Diancie it is a cut diamond.
    const reach = (x, y) => show.hit.jewels ? Math.abs(x) * 0.95 + Math.abs(y) * 0.9 : Math.hypot(x, y);
    const ring = time => show.reach * (1 - Math.max(1 - time / RING, 0) ** 1.7);

    /* Taking things apart */

    const piece = (kind, {x, y, width: w, height: h}, css = '') => {
        const node = document.createElement(kind === 'icon' ? 'img' : 'i');
        node.className = `wreck-${kind}`;
        node.style.cssText = `left: ${x}px; top: ${y}px; width: ${w}px; height: ${h}px; ${css}`;
        return {node, kind, x: x + w / 2, y: y + h / 2, w, h};
    };

    // A wide box breaks into chunks, each a window on the whole box.
    function box({x, y, width, height}, css) {
        const count = Math.round(width / 130);
        if (count < 2) return [piece('box', {x, y, width, height}, css)];
        return Array.from({length: count}, (_, i) => {
            const left = width * i / count;
            const chunk = piece('chunk', {x: x + left, y, width: width / count, height});
            chunk.node.append(piece('box', {x: -left, y: 0, width, height}, css).node);
            return chunk;
        });
    }

    function letters(text, edge, css) {
        const range = document.createRange();
        return [...text.data.matchAll(/\S/gu)].flatMap(({index, 0: letter}) => {
            range.setStart(text, index);
            range.setEnd(text, index + letter.length);
            const r = range.getBoundingClientRect();
            if (!r.width || r.right > edge) return [];  // Cut off by an ellipsis
            const mark = piece('letter', r, `line-height: ${r.height}px; ${css}`);
            mark.node.textContent = letter;
            return [mark];
        });
    }

    // The boxes, pictures and letters of an element, each in its place in the window
    const pieces = root => [root, ...root.querySelectorAll('*')].flatMap(el => {
        const look = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        if (r.width < 2 || look.visibility === 'hidden') return [];
        if (el.matches('img')) {
            const icon = piece('icon', r, `object-fit: contain; image-rendering: ${look.imageRendering}; opacity: ${look.opacity}`);
            icon.node.src = el.src;
            return [icon];
        }
        const none = 'rgba(0, 0, 0, 0)';
        const painted = look.backgroundColor !== none || look.boxShadow !== 'none' || look.borderImageSource !== 'none';
        // A button is its line, and the plate inside it is a pseudo-element.
        const inside = el.matches('.px-button') && getComputedStyle(el, '::before');
        const [fill, line] = inside && inside.content !== 'none'
            ? [inside.backgroundColor, `inset 0 0 0 2px ${look.backgroundColor}`] : [look.backgroundColor, look.boxShadow];
        const paint = `background: ${fill}; box-shadow: ${line}; clip-path: ${look.clipPath};
            border: ${look.borderTopWidth} solid transparent; border-image: ${look.borderImageSource} ${look.borderImageSlice}`;
        // Foil letters are cut out of a background, so they get its plain color.
        const color = look.color === none ? look.getPropertyValue('--shiny') : look.color;
        const font = `font-size: ${look.fontSize}; font-weight: ${look.fontWeight}; color: var(--lost, ${color})`;
        const texts = [...el.childNodes].filter(node => node.nodeType === Node.TEXT_NODE);
        return [...painted ? box(r, paint) : [], ...texts.flatMap(text => letters(text, r.right + 2, font))];
    });

    // The page itself breaks into slabs, laid like bricks around the scene. The floor is
    // there again before the dialogue and command boxes come down on it.
    function slabs() {
        const {scene, width, height} = show;
        const [side, main] = [rect('.sidebar'), rect('.main-content')];
        const floor = Math.min(rect('#dialogue').top, rect('#commands').top) - 6;
        return [
            [main.left, floor, width, height, 640, 80, 'rise'],
            [main.left, scene.bottom, width, floor, 2350, 90, 'roll'],
            [side.left, side.top, side.right, side.bottom, 2800, 105, 'drop'],
            [main.left, scene.top, scene.left, scene.bottom, 5200, 90, 'drop'],
            [scene.right, scene.top, width, scene.bottom, 5400, 90, 'drop'],
            [main.left, main.top, width, scene.top, 5900, 80, 'drop'],
        ].flatMap(([left, top, right, bottom, from, gap, way]) => {
            const [rows, count] = [(bottom - top) / 84, (right - left) / 104].map(n => Math.max(Math.round(n), 1));
            const bricks = [];
            // From the bottom up, like a wall. Every other row is shifted by half a brick.
            for (let row = rows - 1; row >= 0; row--) {
                const [y, end] = [row, row + 1].map(n => snap(top + (bottom - top) * n / rows));
                const half = count > 1 && row % 2 ? 0.5 : 0;
                const joints = Array.from({length: count - 1 + half * 2}, (_, i) => (i + 1 - half + either(row * 17 + i + left) * 0.5) / count);
                const xs = [0, ...joints, 1].map(part => snap(left + (right - left) * part));
                xs.slice(1).forEach((x, i) => bricks.push({x: xs[i], y, width: x - xs[i], height: end - y}));
            }
            if (way === 'rise') bricks.reverse();
            return bricks.filter(r => r.width && r.height).map((r, i) => ({...piece('slab', r), r, way, trip: 520, leave: from + i * gap}));
        });
    }

    /* Weight */

    // Half the width and height that a turned piece takes up
    const extent = ({turn, w, h}) => {
        const [c, s] = [Math.cos, Math.sin].map(f => Math.abs(f(turn * Math.PI / 180)));
        return [(w * c + h * s) / 2, (w * s + h * c) / 2];
    };
    const columns = (x, half) => {
        const [from, to] = [x - half, x + half].map(n => Math.min(Math.max(Math.floor(n / COLUMN), 0), show.floor.length - 1));
        return Array.from({length: to - from + 1}, (_, i) => from + i);
    };
    // Above the scene its frame is the ground. Elsewhere it is the edge of the window.
    const heap = ({x, y}, {left, right, top} = show.scene) => y < top && x > left && x < right ? show.ledge : show.floor;
    const support = (b, half) => Math.min(...columns(b.x, half * 0.6).map(c => heap(b)[c]));

    // Thrown away from the burst: the nearer and lighter, the harder
    function launch(b) {
        const {hit, max, scene} = show;
        const luck = b.n * 7;
        const near = 1 - b.far / show.reach;
        const force = (max ? 32 + near * 44 : 24 + near * 34) * (1 - b.heavy * 0.35) * (0.75 + chance(luck) * 0.5);
        const angle = Math.atan2(b.y - hit.y, b.x - hit.x) + either(luck + 1) * 1.3;
        // Under the scene there is little room, and the heap should be a wide one.
        b.vx = Math.cos(angle) * force * (b.y > scene.bottom ? 0.6 : 1);
        b.vy = Math.sin(angle) * force - 6;
        b.spin = either(luck + 2) * (b.heavy > 0.3 ? 44 : 90);
        b.vz = 0.05 + chance(luck + 3) * 0.16;  // Toward the player
        b.state = 'loose';
        b.node.classList.add('wreck-lost');
        shards(b, b.kind === 'letter' ? 1 : 6);
    }

    function move(b) {
        const {scene: s, width, height} = show;
        const {x, y} = b;
        [b.vy, b.vz] = [b.vy + GRAVITY, b.vz - 0.025];
        [b.x, b.y, b.turn, b.z] = [x + b.vx, y + b.vy, b.turn + b.spin, Math.max(b.z + b.vz, 0)];
        const [half, tall] = extent(b);
        if (b.wild) {
            if (Math.abs(b.x - width / 2) > width / 2 + half + 40 || b.y < -tall - 200 || b.y > height + tall + 40) b.state = 'gone';
            return;
        }
        if (b.x < half || b.x > width - half) {
            if (Math.abs(b.vx) > 12) knock(b, b.x < half ? 0 : width, b.y, Math.abs(b.vx) * b.heavy);
            [b.x, b.vx, b.spin] = [Math.max(Math.min(b.x, width - half), half), b.vx * -0.5, b.spin * -0.7];
        }
        if (b.y < tall && b.vy < 0) [b.y, b.vy] = [tall, b.vy * -0.3];
        // The battle scene is solid too.
        if (b.x > s.left && b.x < s.right && b.y > s.top && b.y < s.bottom) {
            if (y <= s.top) b.y = s.top - 1;
            else if (x <= s.left || x >= s.right) [b.x, b.vx] = [x <= s.left ? s.left : s.right, b.vx * -0.5];
            else [b.y, b.vy] = [s.bottom, Math.abs(b.vy) * 0.4];
        }
        const top = support(b, half);
        if (b.vy > 0 && b.y + tall > top) land(b, top, tall);
    }

    function land(b, top, tall) {
        const speed = b.vy;
        b.y = top - tall;
        if (speed > 8) {
            [b.vx, b.vy, b.spin] = [b.vx * 0.7, -speed * (0.42 - b.heavy * 0.2), b.spin * 0.6];
            if (speed > 16) knock(b, b.x, top, speed * b.heavy);
            return;
        }
        // It comes to rest on a side. Long things lie flat, and small ones may lean.
        const side = b.w > b.h * 2 ? 180 : 90;
        b.turn = Math.round(b.turn / side) * side + (b.w < 180 ? Math.round(either(b.n) * 2.4) * 15 : 0);
        // A heap that grows up to the scene is pressed together.
        const {scene} = show;
        b.y = Math.max(top - extent(b)[1], b.y > scene.top && b.x > scene.left && b.x < scene.right ? scene.bottom + 12 : 0);
        b.state = 'rest';
    }

    // A knock raises dust, and a heavy thing makes what lies around it jump.
    function knock(b, x, y, power, wide = power * 14 + 1) {
        dust(x, y, 2 + b.heavy * 8);
        for (const other of b.heavy > 0.3 ? show.bodies : []) {
            const near = 1 - Math.abs(other.x - x) / wide;
            if (other.state !== 'rest' || near <= 0 || Math.abs(other.y - y) > 150) continue;
            other.vy = -(5 + power * 0.6 * near) * (0.6 + chance(other.n + 5) * 0.8) * (1 - other.heavy * 0.5);
            other.vx = Math.sign(other.x - x) * Math.min(power, 16) * 0.15 * chance(other.n + 6);
            other.spin = either(other.n + 7) * 50;
            other.state = 'loose';
        }
    }

    // The heap is measured from the bottom up, so that it falls in when a piece leaves it.
    function fall() {
        const {scene, width, height, bodies} = show;
        show.floor = new Float32Array(Math.ceil(width / COLUMN) + 1).fill(height);
        show.ledge = show.floor.slice().fill(scene.top);
        // What fell in front of the dialogue and command boxes would hide them, so it lies on top.
        for (const {x, y, w, h} of show.shelves) for (const c of columns(x, w / 2 - 4)) show.floor[c] = y - h / 2 + 4;
        for (const b of bodies.filter(({state}) => state === 'rest').sort((one, two) => two.y - one.y)) {
            const [half, tall] = extent(b);
            const under = heap(b);
            if (b.y + tall < support(b, half) - COLUMN) [b.state, b.vx, b.vy, b.spin] = ['loose', 0, 0, 0];
            // Things settle into each other a little.
            else for (const c of columns(b.x, half * 0.8)) under[c] = Math.min(under[c], b.y - tall * 0.1);
        }
        bodies.filter(({state}) => state === 'loose').forEach(move);
    }

    /* Coming home */

    // A pull, a rest, a pull
    const tug = (k, pulls) => (Math.floor(k * pulls) + Math.min(k * pulls % 1 * 2, 1)) / pulls;
    const arc = k => 4 * k * (1 - k);

    // Where a piece is, seen from its own place, and how it is turned, when `k` of the
    // trip is done. `f` is where it lay.
    const WAYS = {
        hop: (k, {f}) => [f.x * (1 - k), f.y * (1 - k) - arc(k * 3 % 1) * (30 + Math.abs(f.y) * 0.25), f.turn * (1 - k)],
        drag(k, {f, x, y}) {
            const [left, pulling] = [1 - tug(k, 5), k * 5 % 1 < 0.5];
            if (pulling) dust(x + Math.sign(f.x) * 20, y + 16, 1);
            return [f.x * left, f.y * left, pulling ? Math.sign(f.x) * 15 : 0];
        },
        // Along the floor, then up the wall on a rope
        hoist(k, {f}) {
            if (k < 0.3) return [f.x * (1 - tug(k / 0.3, 2)), f.y, f.turn * (1 - k / 0.3)];
            const up = (k - 0.3) / 0.7;
            return [0, f.y * (1 - tug(up, 5)), Math.sin(up * 14) * 22 * (1 - up), 'rope'];
        },
        slam(k, {f}) {
            const up = k / 0.65;
            if (up > 1) return [0, -76 * (1 - ((k - 0.65) / 0.35) ** 2), 0];
            return [f.x * (1 - up), f.y * (1 - up) - 76 * up - arc(up) * 40, f.turn * (1 - up)];
        },
        drop: (k, {homeY, h, n}) => [0, -(homeY + h) * (1 - k * k), either(n) * 120 * (1 - k)],
        rise: (k, {homeY, h, n}, deep = show.height - homeY + h) => [0, deep * (1 - k) - arc(k) * (deep / 2 + 15), either(n) * 120 * (1 - k)],
        roll(k, {homeX, w, h}) {
            const left = (show.width - homeX + w) * (1 - k);
            return [left, -Math.abs(Math.sin(left / h * 4)) * h * 0.2, left / h * 114];
        },
        // The last letter was lost, and comes running.
        late: (k, {homeX, w}) => [(show.width - homeX + w) * (1 - k), -arc(k * 9 % 1) * 30, k * 9 % 2 < 1 ? 15 : -15],
    };

    function setOut(b) {
        const out = b.state === 'gone';
        const under = b.homeY > show.scene.bottom && b.homeX > show.scene.left;
        // What was blown out of the window falls back in, but never through the scene.
        if (out && !/roll|late/.test(b.way)) b.way = under ? 'rise' : 'drop';
        if (!out && /roll|late|drop|rise/.test(b.way)) b.way = 'hop';
        b.f = {x: b.x - b.homeX, y: b.y - b.homeY, turn: ((b.turn + 180) % 360 + 360) % 360 - 180};
        [b.state, b.z] = ['homing', 0];
        if (b.kind === 'letter') b.node.classList.remove('wreck-lost');
    }

    function goHome(b, time) {
        // The dialogue box says something else by now, so its old words crumble.
        if (b.burnt) {
            shards(b, 3);
            b.node.remove();
            b.state = 'burnt';
            return;
        }
        if (b.state !== 'homing') setOut(b);
        const k = Math.min((time - b.leave) / b.trip, 1);
        const [x, y, turn, rope] = WAYS[b.way](k, b);
        const {dx, dy} = b.thing || {dx: 0, dy: 0};
        [b.x, b.y, b.turn] = [b.homeX + dx + x, b.homeY + dy + y, turn];
        if (rope) show.ropes.push(b);
        if (k < 1) return;
        [b.state, b.turn, b.squash] = ['home', 0, 4];
        b.node.classList.remove('wreck-lost');
        if (b.way === 'late') shards(b, 24);
        const boxed = b.way === 'slam' && b.kind !== 'letter';
        if (boxed) show.shelves.push(b);
        // Slabs come down gently, or the heap would never lie still.
        knock(b, b.x, b.y + b.h / 2, boxed ? 40 : b.kind === 'slab' ? 0 : b.heavy * 14, boxed ? b.w : undefined);
    }

    // The window except some places
    const around = places => {
        const [w, h] = [innerWidth, innerHeight];
        const holes = places.flatMap(({left: l, top: t, right: r, bottom: b}) => [[l, t], [l, b], [r, b], [r, t], [l, t], [0, 0]]);
        return `polygon(evenodd, ${[[0, 0], [w, 0], [w, h], [0, h], [0, 0], ...holes].map(([x, y]) => `${x}px ${y}px`).join(', ')})`;
    };

    const veil = el => el.animate({opacity: [0, 0]}, {duration: 1000, iterations: Infinity});

    function takeOff(thing, time) {
        Object.assign(thing, {away: true, since: time, veil: veil(thing.el)});
        show.front.canvas.before(thing.layer);
    }

    // The last piece is home: show the real thing.
    function finish(thing) {
        [thing.away, thing.home] = [false, true];
        thing.veil.cancel();
        thing.layer.remove();
        if (thing.solid) guard();
    }

    // Once the dialogue and command boxes are home, everything flies behind them or lies on top.
    function guard() {
        const boxes = show.things.filter(({solid, home}) => solid && home).map(({el}) => el.getBoundingClientRect());
        if (!boxes.length) return;
        show.host.style.clipPath = around(boxes);
        show.shelves = boxes.map(({x, y, width: w, height: h}) => ({x: x + w / 2, y: y + h / 2, w, h}));
    }

    /* Light and dust, in big pixels */

    const bit = (x, y, vx, vy, size, color, life, weight) => {
        if (show.bits.length < 1200) show.bits.push({x, y, vx, vy, size, color, life, weight, age: 0});
    };
    // Mostly in dark colors: bright ones would flicker.
    function shards({x, y, w, h, vx = 0, vy = 0, n}, count) {
        const {hit: {light}, ink} = show;
        for (let i = 0; i < count; i++) {
            const luck = n * 13 + i * 5;
            const part = 0.5 + chance(luck);
            bit(x + either(luck + 1) * w, y + either(luck + 2) * h, vx * part + either(luck + 3) * 16, vy * part - chance(luck + 4) * 12,
                1 + Math.round(chance(luck + 5) * 2), i % 5 ? [ink.line, light[0]][i % 2] : light[1], 12 + chance(luck + 6) * 16, GRAVITY * 0.6);
        }
    }
    function dust(x, y, count) {
        for (let i = 0; i < count; i++) {
            const luck = show.bits.length * 3 + i * 7;
            const side = either(luck) * 2;
            bit(x + side * count * 5, y - chance(luck + 1) * 6, side * (2 + chance(luck + 2) * 7), -chance(luck + 3) * 5,
                chance(luck + 4) > 0.75 ? 2 : 1, i % 5 ? show.ink.line : show.hit.light[1], 7 + chance(luck + 5) * 8, -0.05);
        }
    }

    const dot = (context, color, x, y, size = 1) => {
        context.fillStyle = color;
        context.fillRect(...cells(x, y), size, size);
    };

    // What shows where the page was torn off: the night, with light burnt into it in streaks
    function burn() {
        const {hit, ink, back} = show;
        const canvas = back.canvas.cloneNode();
        const context = canvas.getContext('2d');
        context.fillStyle = ink.night;
        context.fillRect(0, 0, canvas.width, canvas.height);
        for (let i = 0; i < canvas.width * canvas.height; i++) {
            const [column, row] = [i % canvas.width, Math.floor(i / canvas.width)];
            const [x, y] = [column * PIXEL - hit.x, row * PIXEL - hit.y];
            const streak = chance(Math.floor(Math.atan2(y, x) * 26));
            const heat = (1 - Math.hypot(x, y) / show.reach) ** 1.3 * (0.15 + streak * 1.4) - GRAIN[row % 4 * 4 + column % 4] / 16;
            if (heat > 0.06) dot(context, hit.light[heat > 0.8 ? 1 : 0], x + hit.x, y + hit.y);
        }
        return canvas;
    }

    // An empty place: a hole with a broken edge that glows, then cools
    function socket({box: {x, y, w, h}, dx, dy, since}, time) {
        const {back, hit, ink} = show;
        const edge = time - since < 450 ? hit.light[1] : time - since < 1500 ? hit.light[0] : ink.line;
        const [left, top, right, bottom] = [x + dx - w / 2, y + dy - h / 2, x + dx + w / 2 - PIXEL, y + dy + h / 2 - PIXEL];
        back.fillStyle = ink.night;
        back.fillRect(...cells(left + PIXEL, top + PIXEL, w - 2 * PIXEL, h - 2 * PIXEL));
        for (let i = PIXEL; i < w + h; i += PIXEL) {
            const luck = chance(i >> 3);
            const [jag, other] = [luck > 0.7 ? PIXEL : 0, luck > 0.45 ? PIXEL : 0];
            if (luck < 0.22) continue;
            dot(back, edge, i < w ? left + i : left + jag, i < w ? top + jag : top + i - w);
            dot(back, edge, i < w ? left + i : right - other, i < w ? bottom - other : top + i - w);
        }
    }

    function shock(time) {
        const {front, hit} = show;
        const steps = ring(time) * 7 / PIXEL;
        for (let i = 0; i < steps; i++) {
            const [x, y] = [Math.cos, Math.sin].map(f => f(i / steps * 2 * Math.PI));
            const out = ring(time) / reach(x, y);
            [2, 1, 1, 0].forEach((tone, k) => {
                if (k < 2 || (i + k) % 3) dot(front, hit.light[tone], hit.x + x * (out - k * 7), hit.y + y * (out - k * 7), 2);
            });
        }
    }

    function paint(time) {
        const {back, front, ink} = show;
        for (const {canvas} of [back, front]) canvas.width = canvas.width;  // Wipes it
        for (const {r, state} of show.slabs) {
            const place = cells(r.x, r.y, r.width, r.height);
            if (!/still|home$/.test(state)) back.drawImage(show.night, ...place, ...place);
        }
        for (const thing of show.things) {
            const {box: {x, y, w, h}, dx, dy} = thing;
            if (thing.away) socket(thing, time);
            else back.clearRect(...cells(x + dx - w / 2 - 2, y + dy - h / 2 - 2, w + 4, h + 4));
        }
        if (time < RING) shock(time);
        for (const {x, y} of show.ropes) for (let up = y - 16; up > 0; up -= 8) dot(front, ink.line, x, up);
        for (const {x, y, color, size, age, life} of show.bits) dot(front, color, x, y, age > life * 0.6 ? Math.max(size - 1, 1) : size);
    }

    // Snapped to big pixels, and turned in steps of 15 degrees. A piece that lands is squashed.
    function place(b) {
        const swell = 1 + Math.round(b.z * 8) / 8;
        const [wide, high] = [[1, 1], [0.95, 1.1], [1.1, 0.85], [1.2, 0.7], [1.1, 0.8]][b.squash];
        const look = `translate(${snap(b.x - b.homeX)}px, ${snap(b.y - b.homeY)}px) rotate(${Math.round(b.turn / 15) * 15}deg) scale(${swell * wide}, ${swell * high})`;
        if (look !== b.look) b.node.style.transform = b.look = look;
    }

    /* The show */

    function step(time) {
        const {things, bodies, hit} = show;
        // The page may have moved its things since.
        for (const thing of things.filter(({el}) => visible(el))) {
            const {x, y} = thing.el.getBoundingClientRect();
            [thing.dx, thing.dy] = [x - thing.x, y - thing.y];
            // When the battle starts, nothing gets in front of it any more.
            if (time > 1500) thing.layer.style.clipPath = show.hole;
        }
        show.ropes = [];
        for (const b of bodies) {
            if (b.squash) b.squash--;
            else if (!b.thing && b.state === 'home') b.node.remove();
            if (b.state === 'still' && b.far < ring(time)) {
                if (!b.thing) show.rubble.append(b.node);
                else if (!b.thing.away) takeOff(b.thing, time);
                launch(b);
            } else if (time >= b.leave && !/still|home$|burnt/.test(b.state)) goHome(b, time);
        }
        fall();
        // Embers rise from the empty places.
        for (const {away, since, box: {x, y, w, h}} of things) {
            if (away && time - since < 4000 && chance(time + x) < 0.14) bit(x + either(time) * w, y + h / 2, either(time + 1) * 2, -2, 1, hit.light[1], 14, -0.06);
        }
        for (const b of show.bits) [b.vy, b.x, b.y, b.age] = [b.vy + b.weight, b.x + b.vx, b.y + b.vy, b.age + 1];
        show.bits = show.bits.filter(b => b.age < b.life);
        for (const thing of things) {
            if (thing.away && thing.bodies.every(({state, squash}) => state === 'burnt' || (state === 'home' && !squash))) finish(thing);
        }
        bodies.forEach(place);
        paint(time);
    }

    // 24 pictures a second, like the light in the scene
    function loop(now) {
        show.frame = requestAnimationFrame(loop);
        // A thing that the page has built anew is hidden before anybody sees it.
        for (const thing of show.things.filter(({el}) => !el.isConnected)) {
            thing.el = all(thing.at)[thing.index] || thing.el;
            if (thing.away && thing.el.isConnected) thing.veil = veil(thing.el);
        }
        const time = Math.max(now - show.start, 0);
        show.owed = Math.min(show.owed + now - show.last, TICK * 3);
        show.last = now;
        for (; show.owed >= TICK; show.owed -= TICK) (show.charge ? crack : step)(time);
        if (time > show.until) clear();
    }

    // Measures the window. The scene is the stage: no light or dust is drawn over it.
    function fit() {
        const [width, height, scene] = [innerWidth, innerHeight, rect('.battle-scene')];
        const hole = around([scene]);
        const {hit, back, front, rubble} = show;
        for (const {canvas} of [back, front]) {
            [canvas.width, canvas.height] = [width, height].map(n => Math.ceil(n / PIXEL));
            canvas.style.cssText = `width: ${canvas.width * PIXEL}px; height: ${canvas.height * PIXEL}px; clip-path: ${hole}`;
        }
        rubble.style.clipPath = hole;
        const corners = [[0, 0], [width, 0], [0, height], [width, height]];
        Object.assign(show, {width, height, scene, hole, reach: Math.max(...corners.map(([x, y]) => reach(x - hit.x, y - hit.y)))});
        // Slabs fit one size of window only. The page under them is whole.
        for (const slab of show.slabs) slab.state = 'home';
        guard();
    }

    function open(hit) {
        const color = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
        const host = document.createElement('div');
        const [back, rubble, front] = ['canvas', 'div', 'canvas'].map(tag => host.appendChild(document.createElement(tag)));
        host.className = 'wreck-shock';
        host.setAttribute('aria-hidden', 'true');
        host.inert = true;
        const now = performance.now();
        show = {
            hit, max: hit.power === 'max', host, rubble, back: back.getContext('2d'), front: front.getContext('2d'),
            start: now, last: now, owed: TICK, until: Infinity,
            things: [], bodies: [], slabs: [], shelves: [], bits: [], ropes: [], moves: [],
            ink: {night: color('--night') || color('--bg-darker'), line: color('--text-detail') || color('--line')},
        };
        fit();
        addEventListener('resize', fit);
        document.body.append(host);
        show.frame = requestAnimationFrame(loop);
    }

    // While the light gathers it pulls at everything, in four jerks. Before the worst
    // bursts the page cracks along its slabs, and light comes through.
    function charge(hit, ms) {
        clear();
        blasts++;
        open(hit);
        show.charge = ms;
        for (const el of THINGS.flatMap(({at}) => all(at)).filter(visible)) {
            const {x, y, width, height} = el.getBoundingClientRect();
            const [dx, dy] = [hit.x - x - width / 2, hit.y - y - height / 2];
            const pull = (show.max ? 14 : 5) / Math.hypot(dx, dy);
            const frames = Array.from({length: 13}, (_, i) => {
                const far = pull * Math.ceil(i / 3) / 4;
                // Only small things rattle too: a wide one would flicker.
                const rattle = n => width < 260 && i > 5 ? either(x + y + i * 3 + n) * (show.max ? 5 : 3) : 0;
                return {translate: `${dx * far + rattle(1)}px ${dy * far + rattle(2)}px`, rotate: `${rattle(3) * 0.5}deg`, easing: 'steps(1)'};
            });
            show.moves.push(el.animate(frames, {duration: ms, fill: 'forwards'}));
        }
        if (show.max) show.slabs = slabs();
    }

    function crack(time) {
        const {front, hit} = show;
        for (const {r} of show.slabs) {
            for (let i = 0; i < r.width + r.height; i += PIXEL) {
                const jag = chance(r.x + r.y * 3 + (i >> 3)) < 0.3 ? PIXEL : 0;
                const [x, y] = i < r.width ? [r.x + i, r.y + jag] : [r.x + jag, r.y + i - r.width];
                const heat = time / show.charge * 1.15 - reach(x - hit.x, y - hit.y) / show.reach;
                if (heat > chance(x * 3 + y) * 0.3) dot(front, hit.light[heat > 0.72 ? 2 : heat > 0.36 ? 1 : 0], x, y);
            }
        }
    }

    // A gentler burst leaves what is far away hanging from one corner. Later a knock puts it straight.
    function dangle({el, box: {w, y}, far}, until) {
        const start = RING * (1 - (1 - far / show.reach) ** (1 / 1.7));  // When the ring is there
        const total = until - start;
        const lean = Math.min(10, 2400 / w) * (chance(y) < 0.4 ? -1 : 1);
        // In a small window there is little time, so it swings faster.
        const pace = Math.min(1, total / 1100);
        const swing = [[0, 0], [90, 1.6], [220, 0.4], [360, 1.35], [500, 0.75], [640, 1.1], [760, 1], [total / pace - 260, 1], [total / pace - 130, -0.4], [total / pace, 0]];
        const frames = swing.map(([at, turn]) => ({
            offset: Math.min(at * pace / total, 1), rotate: `${turn * lean}deg`, translate: `0 ${at === 90 || turn < 0 ? -8 : 0}px`,
            transformOrigin: `${lean > 0 ? 0 : w}px 0`, easing: 'steps(3)',
        }));
        show.moves.push(el.animate(frames, {duration: total, delay: start}));
        show.until = Math.max(show.until, until);
    }

    function join(part, extra) {
        const {x, y, w, h} = part;
        const far = reach(x - show.hit.x, y - show.hit.y);
        Object.assign(part, {homeX: x, homeY: y, n: show.bodies.length, far, heavy: Math.min(w * h / 9000, 1), turn: 0, z: 0, squash: 0, state: 'still', ...extra});
        show.bodies.push(part);
        show.until = Math.max(show.until, part.leave + part.trip);
        return part;
    }

    function breakUp(plan, el, index) {
        const {max, hit} = show;
        const r = el.getBoundingClientRect();
        const parts = pieces(el);
        if (!parts.length) return;
        if (plan.slab && parts[0].w < r.width - 1) parts.unshift(piece('slab', r));
        // A gentle burst is repaired sooner, but the first two boxes keep their time.
        const leave = i => {
            const time = plan.from + index * (plan.next || 0) + i * plan.gap;
            return max || plan.solid ? time : 1900 + (time - 2500) * 0.42;
        };
        const edges = (axis, size) => [Math.min(...parts.map(p => p[axis] - p[size] / 2)), Math.max(...parts.map(p => p[axis] + p[size] / 2))];
        const [[left, right], [top, bottom]] = [edges('x', 'w'), edges('y', 'h')];
        const box = {x: (left + right) / 2, y: (top + bottom) / 2, w: right - left, h: bottom - top};
        const thing = {...plan, el, index, box, x: r.x, y: r.y, dx: 0, dy: 0, away: false, far: reach(box.x - hit.x, box.y - hit.y)};
        if (!max && (plan.solid || thing.far > show.reach * 0.6)) {
            if (plan.solid) show.shelves.push(box);
            dangle(thing, leave(plan.solid ? 0 : 3) + plan.trip);
            return;
        }
        thing.bodies = parts.map((part, i) => {
            const small = /letter|icon/.test(part.kind);
            const burnt = small && plan.at === '#dialogue';
            const late = max && plan.late && i === parts.length - 1;
            return join(part, {
                thing, burnt, trip: late ? 950 : plan.trip, leave: burnt ? 1000 + chance(i) * 700 : late ? plan.late : leave(i),
                way: late ? 'late' : small && /drag|hoist/.test(plan.way) ? 'hop' : plan.way,
                wild: late || (small && !plan.solid && chance(i * 3 + index) < 0.35),  // Leaves the window
            });
        });
        thing.layer = document.createElement('div');
        thing.layer.append(...parts.map(({node}) => node));
        show.things.push(thing);
    }

    function blast(hit) {
        clear();
        open(hit);
        show.until = 0;
        if (show.max) {
            const {scene} = show;
            show.slabs = slabs().map((slab, i) => join(slab, {wild: (slab.y < scene.bottom && slab.x > scene.left) || chance(i + 0.5) < 0.55}));
            show.night = burn();
        }
        for (const plan of THINGS) all(plan.at).forEach((el, index) => visible(el) && breakUp(plan, el, index));
        show.until += 500;  // The last dust settles.
    }

    function clear() {
        if (!show) return;
        cancelAnimationFrame(show.frame);
        removeEventListener('resize', fit);
        show.moves.forEach(move => move.cancel());
        for (const thing of show.things) if (thing.veil) thing.veil.cancel();
        show.host.remove();
        show = null;
    }

    return {charge, blast, clear};
})();
