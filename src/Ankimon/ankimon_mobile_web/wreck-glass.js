// The blast of a rare Pokémon's entrance. The page is a sheet of pixel glass: it cracks
// while the light gathers, and bursts into shards that carry the picture of the page.
// Behind it is a starry void. Then the shards rise out of the void and fit back.
//
// The real page is never touched. The void and the shards lie over it, and where a shard
// is back in its place, nothing covers the page any more.
const Glass = (() => {
    'use strict';

    const CELL = 4;       // One big pixel
    const PICTURE = 41;   // Milliseconds: 24 pictures a second, like an old console
    const CHARGE = 1000;
    const WAVE = 1.5;     // How fast the break runs outward, in cells per ms
    const NEAR = 950;     // How long a shard flies at the player before it is out of sight
    // From when to when the shards land: over the menu, over the dialogue box and elsewhere.
    // Safety: a place that breaks and is whole again within a second flashes too much.
    const POWER = {
        less: {pieces: 44, crumbs: 90, menu: [1300, 1600], talk: [1600, 2250], rest: [2700, 4700], seal: 500},
        max: {pieces: 54, crumbs: 220, menu: [1300, 1600], talk: [1650, 2300], rest: [2850, 8500], seal: 800},
    };
    const ICE = ['#1f4f73', '#86dcff', '#ecfaff'];
    const VOID = ['#04050c', '#0d1230'];
    const DITHER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(n => (n + 0.5) / 16);

    const grain = (x, y) => DITHER[(y % 4) * 4 + x % 4];
    const clamp = value => Math.min(Math.max(value, 0), 1);
    const find = selector => document.querySelector(selector);
    const newCanvas = (width, height, className = '') => Object.assign(document.createElement('canvas'), {width, height, className});
    // A color as one number, the way ImageData keeps it.
    const ink = (hex, alpha = 255) => {
        const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
        return ((alpha << 24) | (b << 16) | (g << 8) | r) >>> 0;
    };
    let glass = null;

    // ---- Where the glass breaks. Shapes are convex, run clockwise and are measured in cells. ----

    const middle = shape => [0, 1].map(axis => shape.reduce((sum, point) => sum + point[axis], 0) / shape.length);
    const sidesOf = shape => shape.map(([ax, ay], i) => {
        const [bx, by] = shape[(i + 1) % shape.length];
        return {ax, ay, bx, by, length: Math.hypot(bx - ax, by - ay) || 1};
    });
    const area = shape => sidesOf(shape).reduce((sum, {ax, ay, bx, by}) => sum + ax * by - bx * ay, 0) / 2;

    // Both sides of a straight cut through a point.
    function cut(shape, x, y, angle) {
        const side = point => (point[0] - x) * Math.sin(angle) - (point[1] - y) * Math.cos(angle);
        return [1, -1].map(sign => shape.flatMap((point, i) => {
            const next = shape[(i + 1) % shape.length];
            const [a, b] = [side(point) * sign, side(next) * sign];
            const crossing = point.map((value, axis) => value + (next[axis] - value) * a / (a - b));
            return [...(a >= 0 ? [point] : []), ...(a * b < 0 ? [crossing] : [])];
        })).filter(part => part.length > 2);
    }

    // Cracks run from the corners of the scene to those of the page. Then the largest piece
    // breaks, again and again. Near the Pokémon the pieces are smaller.
    function shatter({w, h, x, y, scene: [left, top, right, bottom], power, random}) {
        const page = [[0, 0], [w, 0], [w, h], [0, h]];
        const scene = [[left, top], [right, top], [right, bottom], [left, bottom]];
        const shapes = page.map((corner, i) => [corner, page[(i + 1) % 4], scene[(i + 1) % 4], scene[i]]);
        const weight = shape => {
            const [mx, my] = middle(shape);
            return area(shape) / (110 + Math.hypot(mx - x, my - y));
        };
        for (let i = shapes.length; i < power.pieces; i++) {
            const shape = shapes.sort((a, b) => weight(a) - weight(b)).pop();
            // Mostly across the longest line, sometimes along it for a splinter.
            const lines = shape.flatMap(([ax, ay]) => shape.map(([bx, by]) => [Math.hypot(bx - ax, by - ay), Math.atan2(by - ay, bx - ax)]));
            const [length, angle] = lines.reduce((a, b) => (b[0] > a[0] ? b : a));
            const splinter = area(shape) > length ** 2 * 0.3 && random() < 0.3;
            const slant = splinter ? (random() - 0.5) * 0.6 : Math.PI / 2 + (random() - 0.5) * 1.3;
            shapes.push(...cut(shape, ...middle(shape), angle + slant));
        }
        return shapes;
    }

    // Marks the shard's cells row by row, and cuts its rim and its back like a gem. Two
    // shards round the line between them alike, so they fit.
    function addShard(shape) {
        const {w, h, x, y, owner, shards, hit, random, rim: {data: rim}, back: {data: back}} = glass;
        const id = shards.length;
        const colors = hit.jewels && id % 3 === 0 ? ICE : hit.light;
        const [dark, mid, bright] = colors.map(color => ink(color));
        const [soft, softer, sheen, tint] = [ink(colors[2], 200), ink(colors[1], 150), ink(colors[2], 44), ink(colors[1], 20)];
        const [mx, my] = middle(shape);
        const sides = sidesOf(shape);
        const rows = [];
        const ys = shape.map(point => point[1]);
        for (let row = Math.max(Math.floor(Math.min(...ys)), 0); row < Math.min(Math.ceil(Math.max(...ys)), h); row++) {
            const ends = sides.filter(({ay, by}) => (ay > row + 0.5) !== (by > row + 0.5))
                .map(({ax, ay, bx, by}) => Math.min(Math.max(Math.round(ax + (bx - ax) * (row + 0.5 - ay) / (by - ay)), 0), w));
            const [from, to] = [Math.min(...ends), Math.max(...ends)];
            if (to > from) rows.push([row, from, to]);
            for (let column = from; column < to; column++) {
                let [depth, lit] = [Infinity, 0];
                for (const {ax, ay, bx, by, length} of sides) {
                    const away = ((row + 0.5 - ay) * (bx - ax) - (column + 0.5 - ax) * (by - ay)) / length;
                    if (away < depth) [depth, lit] = [away, (bx - ax - by + ay) / length];  // Light falls from the top left.
                }
                const i = row * w + column;
                const stripe = (column + row * 2 + id * 17) % 52;
                owner[i] = id;
                if (depth < 1.2) rim[i] = lit > 0 ? bright : mid;
                else if (depth < 2.6 && hit.jewels) rim[i] = lit > 0 ? soft : softer;
                else rim[i] = stripe < 8 || (stripe > 13 && stripe < 20) ? sheen : tint;
                if (depth < 1.2) back[i] = mid;
                else back[i] = (depth < 5 ? lit > 0 : depth / 14 + lit * 0.2 < grain(column, row)) ? mid : dark;
            }
        }
        if (!rows.length) return;
        const [left, right] = [Math.min(...rows.map(row => row[1])), Math.max(...rows.map(row => row[2]))].map(n => n * CELL);
        const [top, bottom] = [rows[0][0] * CELL, (rows[rows.length - 1][0] + 1) * CELL];
        // The stepped outline: down the left side, and up the right.
        const outline = `M${left} ${top}` + rows.map(([row, from]) => `H${from * CELL}V${(row + 1) * CELL}`).join('')
            + rows.reverse().map(([row, , to]) => `H${to * CELL}V${row * CELL}`).join('') + 'Z';
        const far = Math.hypot(mx - x, my - y);
        const way = {far, dx: (mx - x) / far, dy: (my - y) / far, luck: [random(), random(), random(), random()]};
        shards.push({id, away: false, outline, left, top, right, bottom, mx, my, ...way});
    }

    // ---- The picture of the page. It is drawn from the live elements, in about 5 ms. ----

    const frames = {};
    const frame = source => frames[source] ||= Object.assign(new Image(), {src: source.slice(5, -2)});

    function paintBox(context, style, {left, top, right, bottom, width, height}) {
        const step = style.clipPath === 'none' ? 0 : parseFloat(style.getPropertyValue('--step')) || 0;
        const fill = (color, ...box) => {
            context.fillStyle = color;
            context.fillRect(...box);
        };
        context.save();
        context.beginPath();
        context.rect(left + step, top, width - 2 * step, height);
        context.rect(left, top + step, width, height - 2 * step);
        context.clip();
        fill(style.backgroundColor, left, top, width, height);
        const [, color, line] = style.boxShadow.match(/^(rgb.*?\)) 0px 0px 0px (\d+)px inset/) || [];
        context.strokeStyle = color;
        context.lineWidth = line * 2;
        if (line) context.strokeRect(left, top, width, height);
        if (style.borderRightStyle === 'solid') fill(style.borderRightColor, right - 1, top, 1, height);
        if (style.borderBottomStyle === 'solid') fill(style.borderBottomColor, left, bottom - 1, width, 1);
        if (style.borderImageSource !== 'none') {
            const parts = (start, end) => [[0, 12, start, 12], [12, 8, start + 12, end - start - 24], [20, 12, end - 12, 12]];
            for (const [sx, sw, x, w] of parts(left, right)) {
                for (const [sy, sh, y, h] of parts(top, bottom)) context.drawImage(frame(style.borderImageSource), sx, sy, sw, sh, x, y, w, h);
            }
        }
        context.restore();
    }

    function paintText(context, style, text, x, y) {
        context.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
        context.letterSpacing = style.letterSpacing === 'normal' ? '0px' : style.letterSpacing;
        // The foil of a shiny name is its background, and the text has no color.
        context.fillStyle = style.color === 'rgba(0, 0, 0, 0)' ? style.getPropertyValue('--shiny') : style.color;
        context.fillText(text, x, y + context.measureText(text).fontBoundingBoxAscent);
    }

    function paintPage() {
        const canvas = newCanvas(innerWidth * devicePixelRatio, innerHeight * devicePixelRatio);
        const context = canvas.getContext('2d');
        context.scale(devicePixelRatio, devicePixelRatio);
        context.imageSmoothingEnabled = false;
        const range = document.createRange();
        const skipped = '.battle-scene, .sr-only, .nav-chevron';
        const shown = node => node.nodeType === 3 || (!node.matches(skipped) && getComputedStyle(node).display !== 'none');
        const walker = document.createTreeWalker(find('.app-container'), 5, node => (shown(node) ? 1 : 2));
        for (let node = walker.root; node; node = walker.nextNode()) {
            const style = getComputedStyle(node.nodeType === 3 ? node.parentElement : node);
            if (style.visibility === 'hidden') continue;
            if (node.nodeType === 3) {
                // Word by word, so that each is where the page has it, on any line.
                for (const {0: word, index} of node.data.matchAll(/\S+/g)) {
                    range.setStart(node, index);
                    range.setEnd(node, index + word.length);
                    const {left, top} = range.getBoundingClientRect();
                    paintText(context, style, word, left, top);
                }
                continue;
            }
            const box = node.getBoundingClientRect();
            if (node.tagName !== 'IMG') paintBox(context, style, box);
            else if (node.naturalWidth) {
                const scale = Math.min(box.width / node.naturalWidth, box.height / node.naturalHeight);
                const [w, h] = [node.naturalWidth * scale, node.naturalHeight * scale];
                context.globalAlpha = style.opacity;
                context.drawImage(node, box.left + (box.width - w) / 2, box.top + (box.height - h) / 2, w, h);
                context.globalAlpha = 1;
            }
            // CSS writes "In battle" on the tile of the attacker.
            const words = node.matches('.active-selected .replay-member-line') && getComputedStyle(node, '::after');
            if (words) paintText(context, words, words.content.slice(1, -1), box.left, box.top);
        }
        return canvas;
    }

    // ---- The sheet of glass, made before it cracks. ----

    // The scene and the window. When they change, the glass has to fit the page again.
    const size = () => {
        const {left, top, right, bottom} = find('.battle-scene').getBoundingClientRect();
        return [left, top, right, bottom, innerWidth, innerHeight];
    };

    function build(hit, burst) {
        const [left, top, right, bottom] = size();
        const [w, h] = [Math.ceil(innerWidth / CELL), Math.ceil(innerHeight / CELL)];
        const host = document.createElement('div');
        host.className = 'wreck-glass';
        host.inert = true;
        host.setAttribute('aria-hidden', 'true');
        // The scene is the stage: everything passes behind it.
        const stage = `M${left} ${top + 4}h4v-4H${right - 4}v4h4V${bottom - 4}h-4v4H${left + 4}v-4h-4Z`;
        host.style.clipPath = `path(evenodd, "M0 0H${innerWidth}V${innerHeight}H0Z${stage}")`;
        let seed = 4217;
        const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
        glass = {
            hit, burst, host, w, h, random, x: hit.x / CELL, y: hit.y / CELL, power: POWER[hit.power],
            scene: [Math.ceil(left / CELL), Math.ceil(top / CELL), Math.floor(right / CELL), Math.floor(bottom / CELL)],
            owner: new Int16Array(w * h).fill(-1), mist: new Float32Array(w * h), glow: new Float32Array(w * h),
            shards: [], edges: [], crumbs: [], deep: document.createElement('div'), size: `${size()}`, last: 0, open: '',
        };
        for (const name of ['sky', 'rim', 'back', 'front']) {
            const image = new ImageData(w, h);
            const canvas = newCanvas(w, h);
            canvas.style.width = `${w * CELL}px`;
            glass[name] = {canvas, data: new Uint32Array(image.data.buffer), show: () => canvas.getContext('2d').putImageData(image, 0, 0)};
        }
        shatter(glass).forEach(addShard);
        glass.rim.show();
        glass.back.show();
        plan();
        findEdges();
        host.append(glass.sky.canvas, glass.deep);
        const picture = paintPage();
        glass.flying.forEach(shard => makeShard(shard, picture));
        host.append(glass.front.canvas);
        document.body.append(host);
        glass.frame = requestAnimationFrame(loop);
    }

    // Who flies, and when each shard lands: first over the menu, then over the dialogue box,
    // then around the scene like the hand of a clock, to end beside the Pokémon.
    function plan() {
        const {shards, power, hit, scene: [left, top, right, bottom]} = glass;
        const corner = Math.atan2(bottom - top, right - left) + 0.04;
        const hand = ({mx, my}) => (Math.atan2(my - (top + bottom) / 2, mx - (left + right) / 2) + corner + 2 * Math.PI) % (2 * Math.PI);
        [...shards].sort((a, b) => a.far - b.far).forEach((shard, i) => {
            if (hit.power === 'max') shard.mode = shard.luck[0] < 0.4 ? 'near' : 'sink';
            else shard.mode = i < 13 ? ['sink', 'near'][i % 2] : i < 24 ? 'loose' : 'still';
            shard.breaks = shard.far / WAVE;
            shard.loose = Math.min(shard.far * 3.2 - 560, shard.breaks);
        });
        glass.flying = shards.filter(shard => shard.mode !== 'still').sort((a, b) => hand(a) - hand(b));
        const waves = {menu: [], talk: [], rest: []};
        const [menu, talk] = ['#commands', '#dialogue'].map(selector => find(selector).getBoundingClientRect());
        const over = (shard, box) => shard.left < box.right && shard.right > box.left && shard.top < box.bottom && shard.bottom > box.top;
        for (const shard of glass.flying) waves[over(shard, menu) ? 'menu' : over(shard, talk) ? 'talk' : 'rest'].push(shard);
        for (const [name, list] of Object.entries(waves)) list.forEach((shard, i) => {
            const [from, to] = power[name];
            shard.land = from + (to - from) * (i + 1) / list.length;
            shard.trip = {menu: 600, talk: 750, rest: 1100}[name];
            // Seams over the buttons and the battle text seal quickly, so that these can be read.
            shard.glow = name === 'rest' ? 620 : 240;
        });
    }

    // Cells between two shards are the cracks first, and the seams later. Crumbs break off them.
    function findEdges() {
        const {w, x, y, owner, shards, edges, crumbs, power, random} = glass;
        for (let i = 0; i < owner.length; i++) for (const next of [i + 1, i + w]) {
            if (next >= owner.length || (next === i + 1 && next % w === 0) || owner[i] === owner[next]) continue;
            const pair = [shards[owner[i]], shards[owner[next]]].filter(Boolean);
            const cell = pair[0].id === owner[i] ? i : next;
            const far = Math.hypot(cell % w - x, (cell / w | 0) - y);
            const [a, b = a] = pair;
            if (a.mode !== 'still' || b.mode !== 'still') edges.push({cell, a, b, stage: a === b, far, order: random()});
        }
        for (let kind = 0; kind < power.crumbs; kind++) {
            const {cell, far} = edges[Math.floor(random() * edges.length)];
            const [px, py] = [cell % w, cell / w | 0];
            const angle = Math.atan2(py - y, px - x) + (random() - 0.5) * 1.4;
            const speed = 25 + random() * 76;
            crumbs.push({kind, px, py, start: far / WAVE, dx: Math.cos(angle) * speed, dy: Math.sin(angle) * speed, life: 600 + random() * 900});
        }
    }

    // Two canvases for each shard, a little apart, so that the glass is thick.
    function makeShard(shard, picture) {
        const {left, top, right, bottom, mx, my, mode} = shard;
        const [width, height] = [right - left, bottom - top];
        shard.sheets = [0, 1].map(() => {
            const canvas = newCanvas(width * devicePixelRatio, height * devicePixelRatio, 'shard');
            (mode === 'sink' ? glass.deep : glass.host).append(canvas);
            canvas.style.cssText = `left: ${left}px; top: ${top}px; width: ${width}px; height: ${height}px; transform-origin: ${mx * CELL - left}px ${my * CELL - top}px`;
            const context = canvas.getContext('2d');
            context.imageSmoothingEnabled = false;
            context.scale(devicePixelRatio, devicePixelRatio);
            context.translate(-left, -top);
            context.clip(new Path2D(shard.outline));
            return context;
        });
        shard.sheets[0].drawImage(glass.back.canvas, 0, 0, glass.w * CELL, glass.h * CELL);
        paintFace(shard, picture);
    }

    function paintFace({sheets: [, face]}, picture) {
        face.drawImage(picture, 0, 0, innerWidth, innerHeight);
        face.drawImage(glass.rim.canvas, 0, 0, glass.w * CELL, glass.h * CELL);
    }

    // ---- Motion. Time counts from the burst, and is below zero in the charge. ----

    // Where a shard is `age` ms after the break has reached it.
    function flight({mode, dx, dy, luck: [, a, b, c]}, age) {
        const go = 1 - Math.exp(-age / 300);
        // It hangs from the page and swings.
        if (mode === 'loose') {
            const swing = 1 - Math.exp(-age / 260) * Math.cos(age / 90);
            const roll = swing * (b - 0.5) * 0.36 + Math.sin(age / 420 + c * 6) * 0.02 * go;
            return {x: dx * 14 * go, y: (10 + dy * 8) * go, z: 30 * go, turn: 0.3 * swing * (a - 0.5), roll, fade: 1};
        }
        // It flies past the player.
        const k = age / NEAR;
        if (mode === 'near' && k < 1) {
            const [x, y] = [dx * (90 + 330 * a) * go * (1 + k), 110 * (dy - 1) * go + 812 * k * k];
            return {x, y, z: 600 * k ** 1.2, turn: (0.8 + b * 1.6) * k, roll: (c - 0.5) * 2.4 * k, fade: 1};
        }
        // It sinks into the void and drifts there. Some turn over and show their cut back.
        const deep = 200 + a * 900;
        return {
            x: dx * (40 + 80 * b) * go + Math.sin(age / 2300 + c * 6) * 14 * go,
            y: (dy * 40 + 10 + c * 50) * go + Math.cos(age / 1900 + a * 6) * 12 * go,
            z: -deep * (1 - Math.exp(-age / 650)),
            turn: b < 0.35 ? age / 900 + 3 * go : (0.5 + b * 0.6 + Math.sin(age / 700 + c * 6) * 0.35) * go,
            roll: (c - 0.5) * (1.4 * go + age / 2600),
            fade: (1 - 0.45 * go * deep / 1100) * (mode === 'near' ? clamp((k - 1) * 3) : 1),
        };
    }

    function pose(shard, time) {
        const {id, dx, dy, breaks, loose, land, trip, luck: [, a, b, c]} = shard;
        if (time < breaks) {
            // Strained: some shards sink and others lift, so that light shows between them.
            const strain = clamp((time - loose) / 420);
            const shake = Math.floor(time / 120 + id) % 2 ? 1 : -1;
            const [z, turn, roll] = [c < 0.65 ? -44 : 30, a * 0.5 - 0.25, b * 0.08 - 0.04].map(n => n * strain);
            return {x: dx * 6 * strain, y: (dy * 6 + shake) * strain, z, turn, roll, fade: 1};
        }
        const now = flight(shard, Math.min(time, land - trip) - breaks + 60);  // It starts with a snap.
        const way = (time - land + trip) / trip;
        if (way <= 0) return now;
        // It rises, comes a little out of its hole and is pressed in.
        const k = clamp(way / 0.84);
        const ease = k * k * (3 - 2 * k);
        const home = {x: 0, y: 0, z: 0, turn: Math.round(now.turn / (2 * Math.PI)) * 2 * Math.PI, roll: 0, fade: 1};
        for (const key in home) now[key] += (home[key] - now[key]) * ease;
        now.z += Math.sin(clamp((way - 0.84) / 0.16) * Math.PI) * 34;
        return now;
    }

    function moveShard(shard, time) {
        const [back, face] = shard.sheets.map(context => context.canvas);
        shard.away = time >= shard.loose && time < shard.land;
        back.style.opacity = face.style.opacity = 0;
        if (!shard.away) return;
        const {x, y, z, turn, roll, fade} = pose(shard, time);
        if (shard.mode === 'near' && time > shard.breaks + NEAR && back.parentElement !== glass.deep) glass.deep.append(back, face);
        const move = `translate(${x}px, ${y}px) perspective(760px) translateZ(${z}px) rotate3d(${-shard.dy}, ${shard.dx}, 0, ${turn}rad) rotate(${roll}rad)`;
        face.style.transform = move;
        back.style.transform = `${move} translateZ(${glass.hit.jewels ? -14 : -8}px)`;
        back.style.opacity = fade;
        if (Math.cos(turn) > 0) face.style.opacity = fade;  // Else it shows its back.
    }

    // ---- The void behind the page, then the cracks, seams and crumbs in front. ----

    function drawSky(time) {
        const {w, h, x, y, owner, shards, hit, mist, glow, sky: {data, show}} = glass;
        const tones = [hit.light, hit.jewels ? ICE : hit.light].map(light => [...VOID, ...light].map(color => ink(color)));
        // Light pours through the break and dies away to a glow behind the scene.
        const flare = time < 0 ? 3.4 + time / 600 : 1.2 + 3.5 * Math.exp(-time / 380);
        for (let row = 0, i = 0; row < h; row++) for (let column = 0; column < w; column++, i++) {
            data[i] = 0;
            if (owner[i] < 0 || !shards[owner[i]].away) continue;
            // The clouds and the glow stay the same, so each cell works them out only once.
            glow[i] ||= Math.exp(-Math.hypot(column - x, row - y) / 70);
            mist[i] ||= 0.001 + 1.7 * clamp(0.12 + 0.42 * (Math.sin(column * 0.045 + Math.sin(row * 0.06) * 1.8)
                + Math.sin(row * 0.075 - column * 0.021 + 2) + Math.sin((column + row) * 0.13 + Math.sin(column * 0.09)) * 0.45));
            const level = mist[i] + glow[i] * flare;
            data[i] = tones[Math.sin(column * 0.024 - row * 0.03) > 0 ? 1 : 0][Math.min(Math.floor(level + grain(column, row)), 4)];
        }
        const dot = (px, py, color) => {
            const i = Math.round(py) * w + Math.round(px);
            if (px >= 0 && px < w - 1 && data[i]) data[i] = color;
        };
        // The stars rush past at the burst, and drift from then on.
        const [pale, white] = [ink(hit.light[1]), ink('#ffffff')];
        const rush = time < 0 ? 0 : Math.exp(-time / 420);
        for (let k = 0; k < 260; k++) {
            const near = 0.35 + (k * 29 % 31) / 48;
            const [dx, dy] = [Math.cos(k * 2.399963), Math.sin(k * 2.399963)];
            const far = ((k * 0.618034 + (time < 0 ? 0 : 0.5 - rush / 2 + time / 60000) * near) % 1) ** 0.8 * Math.hypot(w, h);
            const [px, py] = [x + dx * far, y + dy * far];
            for (let tail = Math.floor(26 * rush * near); tail > 0; tail--) dot(px - dx * tail, py - dy * tail, pale);
            if (near > 0.84) for (const side of [-1, 1]) [[side, 0], [0, side]].forEach(([sx, sy]) => dot(px + sx, py + sy, pale));
            dot(px, py, near > 0.6 ? white : pale);
        }
        show();
    }

    function drawFront(time) {
        const {w, h, edges, crumbs, hit, power, front: {data, show}} = glass;
        const [[dark, mid, bright], [, frost, ice]] = [hit.light, ICE].map(light => light.map(color => ink(color)));
        const shade = ink(VOID[0], 150);
        // The cracks jump, wait and jump again.
        const gather = clamp(time / CHARGE + 1) * 5;
        const reach = ((Math.floor(gather) + Math.min(gather % 1 * 2.6, 1)) / 5) ** 1.5 * Math.hypot(w, h) * 0.9;
        const ring = (time - power.rest[1]) * 0.5;
        data.fill(0);
        for (const {cell, a, b, stage, far, order} of edges) {
            const age = time - Math.max(a.land || 0, b.land || 0);
            const glow = Math.min(a.glow || 620, b.glow || 620);
            if (time < Math.max(a.breaks, b.breaks)) {
                // A crack is bright where it grows.
                if (time < 0 && far > reach) continue;
                data[cell] = time < 0 && reach - far < 14 ? bright : mid;
                if ((cell + 1) % w && cell + w < data.length) data[cell + w + 1] ||= shade;
            } else if (a.away !== b.away || (stage && a.away)) data[cell] = stage ? mid : dark;
            else if (!a.away && age < glow) {
                // A new seam glows, throws a few sparks and seals bit by bit.
                if (order > age / glow) data[cell] = age < glow * 0.2 && glow > 300 ? bright : age < glow * 0.6 ? mid : dark;
                if (order < 0.05 && glow > 300) data[Math.max(cell - Math.floor(age / 60) * w, 0)] = age < 300 ? bright : mid;
            }
            // When the page is whole, one last ring of light runs along all seams.
            if (ring > 0 && order < 0.7 && Math.abs(far - ring) < 10) data[cell] = bright;
        }
        for (const {kind, px, py, start, dx, dy, life} of crumbs) {
            const age = time - start;
            if (age < 0 || age > life) continue;
            const go = 1 - Math.exp(-age / 420);
            const [cx, cy] = [Math.round(px + dx * go), Math.round(py + dy * go - age * 0.012 + age * age * 0.00005)];
            const large = age > life * 0.7 ? 0 : kind % 7 === 0 ? 2 : kind % 3 === 0 ? 1 : 0;
            const [one, two] = hit.jewels && kind % 2 ? [ice, frost] : [bright, mid];
            for (let sy = -large; sy <= large; sy++) for (let sx = Math.abs(sy) - large; sx <= large - Math.abs(sy); sx++) {
                const [tx, ty] = [cx + sx, cy + sy];
                if (tx >= 0 && tx < w && ty >= 0 && ty < h) data[ty * w + tx] = sx + sy < 0 || !large ? one : sx + sy ? dark : two;
            }
        }
        show();
    }

    function loop(now) {
        glass.frame = requestAnimationFrame(loop);
        if (now - glass.last < PICTURE) return;
        glass.last = now;
        const {hit, burst, power, flying} = glass;
        const time = now - burst;
        if (time > power.rest[1] + power.seal || !find('.battle-scene').offsetWidth) return clear();
        if (`${size()}` !== glass.size) {
            clear();
            return build(hit, burst);
        }
        // A shard that comes home carries the page as it is now.
        const home = flying.filter(shard => !shard.fresh && time > shard.land - shard.trip);
        const picture = home.length && paintPage();
        for (const shard of home) {
            paintFace(shard, picture);
            shard.fresh = true;
        }
        flying.forEach(shard => moveShard(shard, time));
        // What is under the page shows only through its holes.
        const open = flying.filter(shard => shard.away).map(shard => shard.outline).join('');
        if (open !== glass.open) glass.deep.style.clipPath = `path("${open || 'M0 0'}")`;
        glass.open = open;
        drawSky(time);
        drawFront(time);
    }

    function clear() {
        if (!glass) return;
        cancelAnimationFrame(glass.frame);
        glass.host.remove();
        glass = null;
    }

    function charge(hit, ms) {
        clear();
        build(hit, performance.now() + ms);
    }

    // The glass that cracked in the charge breaks now.
    function blast(hit) {
        if (!glass || performance.now() - glass.burst > 500) charge(hit, 0);
        glass.burst = performance.now();
        glass.last = 0;
    }

    return {charge, blast, clear};
})();
