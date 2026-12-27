// Claw machine: the window is a claw machine, and the present is somewhere under the soft
// toys. The claw has one eye, means well and is clumsy. It drops the present, gets a
// Bidoof out instead, digs so hard that the whole pile flies, and Bidoof with it, against
// the glass. He slides down it into the toys, comes up there for the jackpot, which he takes
// for his own, and all go to sleep.
(() => {
    'use strict';
    const {hypot, round, floor, ceil, max, min, sin, cos, abs, sqrt, atan2, exp, sign, PI} = Math;

    // ---------- Colors ----------
    // All are mixed from the page's own: 'a 30 b' is 30% of a in b, and after the bar is light mode.
    const TONES = {
        ink: 'gift 24 black | gift 52 black', white: 'white',
        // The claw
        shine: 'white', chrome1: 'type-steel 26 white', chrome2: 'type-steel 82 white', chrome3: 'type-steel 60 type-ghost', chrome4: 'type-steel 24 type-ghost 84 black', chrome5: 'type-ghost 52 black',
        foil: 'gift 88 gift-glow | gift 45 gift-glow', foil1: 'gift 56 white | gift-glow 66 white', foil2: 'gift 56 type-ghost 88 black | gift 72 type-ghost', gold: 'type-electric 78 type-fire', gold1: 'type-electric 42 white', gold2: 'type-electric 34 type-fire 84 black',
        eye: 'white', eye2: 'gift 16 type-steel 34 white', iris: 'type-dragon 70 gift-glow', iris2: 'type-dragon 70 black', pupil: 'type-dragon 18 black',
        // Bidoof
        fur: 'type-fire 40 type-ground 80 type-dark', fur1: 'type-fire 26 type-ground 92 white', fur2: 'type-fire 46 type-dark 94 white', fur3: 'type-fire 34 type-dark 84 black', cream: 'type-ground 34 white', cream2: 'type-ground 70 white 88 type-fire',
        snout: 'type-fire 14 type-dark 74 black', snout1: 'type-fire 22 type-dark 94 black', nose: 'type-fire 34 type-psychic', nose1: 'type-psychic 34 white', tooth: 'white', tooth2: 'type-steel 62 white', blush: 'type-psychic 46 type-ground', pad: 'type-psychic 40 type-ground 78 white', thread: 'type-ground 24 white',
        // Toys for a window without sprites
        red: 'type-fire 22 type-psychic', red2: 'type-fighting 70 type-psychic', cream3: 'type-steel 50 white', star: 'type-electric', star2: 'type-electric 60 type-fire', heart: 'type-fairy', heart2: 'type-fairy 72 type-ghost', moon: 'type-ice', moon2: 'type-ice 60 type-water',
    };
    let known = {};
    function rgb(stage, spec) {
        const sides = spec.split(' | '), [first, ...rest] = (stage.light && sides[1] || sides[0]).split(' ').map(part => (part > 0 ? Number(part) : (known[part] ||= stage.rgb(part))));
        return rest.reduce((mixed, other, n) => (n % 2 ? mixed.map((part, i) => (part * rest[n - 1] + other[i] * (100 - rest[n - 1])) / 100) : mixed), first).map(round);
    }
    const css = (stage, spec, alpha = 1) => `rgba(${rgb(stage, spec).join()},${alpha})`;
    const tone = {};
    const packed = ([r, g, b]) => (255 << 24 | b << 16 | g << 8 | r) >>> 0;

    // ---------- Crisp pixels from curves ----------
    const paths = new Map();
    // A path of M, L, C and Z as lists of points
    function points(path) {
        if (paths.has(path)) return paths.get(path);
        const lines = [];
        for (const step of path.match(/[MLCZ][^MLCZ]*/g)) {
            const line = lines.at(-1), n = (step.slice(1).match(/-?[\d.]+/g) || []).map(Number);
            if (step[0] === 'M') lines.push([n]);
            else if (step[0] === 'L') for (let i = 0; i < n.length; i += 2) line.push([n[i], n[i + 1]]);
            else if (step[0] === 'Z') line.closed = true;
            else for (let i = 0; i < n.length; i += 6) {
                const [x, y] = line.at(-1);
                for (let k = 1; k <= 12; k += 1) {
                    const t = k / 12, u = 1 - t;
                    line.push([0, 1].map(side => u * u * u * (side ? y : x) + 3 * u * u * t * n[i + side] + 3 * u * t * t * n[i + 2 + side] + t * t * t * n[i + 4 + side]));
                }
            }
        }
        paths.set(path, lines);
        return lines;
    }
    const oval = (x, y, wide, high = wide) => { const [a, b] = [wide * 0.5523, high * 0.5523]; return `M${x - wide} ${y}C${x - wide} ${y - b} ${x - a} ${y - high} ${x} ${y - high}C${x + a} ${y - high} ${x + wide} ${y - b} ${x + wide} ${y}C${x + wide} ${y + b} ${x + a} ${y + high} ${x} ${y + high}C${x - a} ${y + high} ${x - wide} ${y + b} ${x - wide} ${y}Z`; };
    // A line that swells and thins, as a shape of its own
    const strokes = new Map();
    function stroke(path, widths) {
        const key = `${path}/${widths}`;
        if (strokes.has(key)) return strokes.get(key);
        const shape = points(path).map(line => {
            const {closed} = line, at = line.filter(([x, y], n) => !n || hypot(x - line[n - 1][0], y - line[n - 1][1]) > 0.05);
            if (closed && hypot(at[0][0] - at.at(-1)[0], at[0][1] - at.at(-1)[1]) < 0.05) at.pop();
            const count = at.length, gone = [0];
            for (let n = 1; n <= count; n += 1) gone.push(gone[n - 1] + hypot(at[n % count][0] - at[n - 1][0], at[n % count][1] - at[n - 1][1]));
            const all = gone[closed ? count : count - 1];
            const way = n => {
                const [[x, y], [toX, toY]] = [at[(n + count) % count], at[(n + 1) % count]], long = hypot(toX - x, toY - y) || 1;
                return [(toX - x) / long, (toY - y) / long];
            };
            const sides = [[], []];
            at.forEach(([x, y], n) => {
                const [from, to] = closed ? [way(n - 1), way(n)] : [way(max(0, n - 1)), way(min(count - 2, n))];
                const [dx, dy] = [from[0] + to[0], from[1] + to[1]], long = hypot(dx, dy) || 1;
                const place = gone[n] / all * (widths.length - 1), low = min(widths.length - 2, floor(place));
                const half = (widths[low] + (widths[low + 1] - widths[low]) * (place - low)) / 2 * min(1.7, 2 / max(0.2, long));
                sides.forEach((side, i) => { const off = (i ? -half : half) / long; side.push([x - dy * off, y + dx * off]); });
            });
            const ring = corners => `M${corners.map(([x, y]) => `${x.toFixed(2)} ${y.toFixed(2)}`).join('L')}Z`;
            return closed ? ring(sides[0]) + ring(sides[1].reverse()) : ring([...sides[0], ...sides[1].reverse()]);
        }).join('');
        strokes.set(key, shape);
        return shape;
    }

    let pen = null;  // The picture being drawn, and which part of it each cell belongs to
    const within = name => (pen.names[name] ||= Object.keys(pen.names).length + 1);
    // Draws turned, resized and moved around a point.
    function group([x, y], {turn = 0, size: [sx, sy] = [1, 1], move: [dx, dy] = [0, 0]}, run) {
        const before = pen.matrix, [a, b, c, d] = [cos(turn) * sx, sin(turn) * sx, -sin(turn) * sy, cos(turn) * sy];
        const [e, f] = [x + dx - a * x - c * y, y + dy - b * x - d * y], [A, B, D, E, X, Y] = before;
        pen.matrix = [A * a + D * b, B * a + E * b, A * c + D * d, B * c + E * d, A * e + D * f + X, B * e + E * f + Y];
        run();
        pen.matrix = before;
    }
    const mirrored = (x, run) => group([x, 0], {size: [-1, 1]}, run);
    // Fills a path. A `part` can be painted on later by its name, with `inside`.
    function fill(path, color, {part, inside} = {}) {
        const {wide, high, cells, parts, matrix: [a, b, c, d, e, f]} = pen, own = inside ? within(inside) : part ? within(part) : 255, paint = tone[color];
        const edges = [];
        let [top, bottom] = [Infinity, -Infinity];
        for (const line of points(path)) {
            const at = line.map(([x, y]) => [a * x + c * y + e, b * x + d * y + f]);
            at.forEach(([x, y], n) => {
                const [toX, toY] = at[(n + 1) % at.length];
                [top, bottom] = [min(top, y), max(bottom, y)];
                if (y !== toY) edges.push([x, y, toX, toY]);
            });
        }
        for (let y = max(0, floor(top)); y <= min(high - 1, ceil(bottom)); y += 1) {
            const hits = [];
            for (const [x0, y0, x1, y1] of edges) if ((y0 <= y + 0.5) !== (y1 <= y + 0.5)) hits.push([x0 + (y + 0.5 - y0) / (y1 - y0) * (x1 - x0), y1 > y0 ? 1 : -1]);
            hits.sort((one, two) => one[0] - two[0]);
            for (let n = 0, wind = 0; n < hits.length - 1; n += 1) {
                wind += hits[n][1];
                if (!wind) continue;
                const end = y * wide + min(wide, ceil(hits[n + 1][0] - 0.5));
                for (let i = y * wide + max(0, ceil(hits[n][0] - 0.5)); i < end; i += 1) {
                    if (inside && parts[i] !== own) continue;
                    cells[i] = paint;
                    if (!inside) parts[i] = own;
                }
            }
        }
    }
    // Paints the side of a part that lies to the right and below (or to the left and above, if they are negative), as wide as that.
    function shade(name, right, down, color, only = null) {
        const {wide, high, scale, cells, parts} = pen, own = within(name), [dx, dy] = [round(right * scale), round(down * scale)];
        for (let y = 0, i = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1, i += 1) {
            if (parts[i] !== own || (only && cells[i] !== tone[only])) continue;
            const [toX, toY] = [x + dx, y + dy];
            if (toX < 0 || toY < 0 || toX >= wide || toY >= high || parts[toY * wide + toX] !== own) cells[i] = tone[color];
        }
    }
    const ink = (path, widths = [1.6, 2.6, 1.8, 2.8, 2, 2.8, 1.6]) => fill(stroke(path, widths), 'ink');
    // A picture of `wide` x `high` units, `scale` cells each. Its corner is at [left, top].
    function draw(wide, high, scale, [left, top], run) {
        const [w, h] = [ceil(wide * scale), ceil(high * scale)];
        const canvas = Object.assign(document.createElement('canvas'), {width: w, height: h}), g = canvas.getContext('2d'), image = g.createImageData(w, h);
        pen = {wide: w, high: h, scale, cells: new Uint32Array(image.data.buffer), parts: new Uint8Array(w * h), names: {}, matrix: [scale, 0, 0, scale, -left * scale, -top * scale]};
        run();
        g.putImageData(image, 0, 0);
        return canvas;
    }

    // ---------- The claw ----------
    // Its middle is x = 0, and y = 0 is where the cable ends. It is 200 units long.
    const [CAP, HEAD, COLLAR] = [
        'M-17 -1C-26 0 -34 7 -37 18L37 18C34 7 26 0 17 -1Z',
        'M-38 15C-56 21 -65 36 -64 54C-63 74 -48 88 -30 91L30 91C48 88 63 74 64 54C65 36 56 21 38 15C20 11 -20 11 -38 15Z',
        'M-38 87C-43 91 -43 100 -37 104L37 104C43 100 43 91 38 87Z',
    ];
    const EYE = [0, 52];
    // One finger, from its joint at 0, 0: it bends out, and the lower half comes back in to the tip.
    const [UPPER, LOWER, RUBBER, GLEAM] = ['M0 0C16 -9 40 -6 52 14', 'M52 14C66 38 62 66 42 84', 'M54 66C50 76 42 84 31 90', 'M60 32C62 44 61 52 58 60'];
    const TIP = [27, 92];
    const [CHROME, BAND] = [[19, 20, 19], [19, 20, 18, 16]];
    const plus = (widths, more) => widths.map(wide => wide + more);

    // lid: how far the upper one is down (0 to 1), slant: how angry
    function drawHead({mood = 'open', lid = 0, slant = 0, look: [lookX, lookY] = [0, 0], pupil = 1}) {
        fill('M-9 -16L9 -16L12 2L-12 2Z', 'chrome3', {part: 'socket'});
        shade('socket', -4, 0, 'chrome1');
        shade('socket', 4, 0, 'chrome4');
        ink('M-9 -16L9 -16L12 2L-12 2Z', [2.4, 2.4]);
        fill(HEAD, 'chrome1', {part: 'head'});
        fill('M-80 34C-40 40 40 40 80 34L80 100L-80 100Z', 'chrome2', {inside: 'head'});
        fill('M-80 60C-30 69 30 69 80 60L80 100L-80 100Z', 'chrome3', {inside: 'head'});  // What the chrome mirrors: light above, then the edge of the world, and purple below
        fill('M-80 59C-30 68 30 68 80 59L80 68C30 77 -30 77 -80 68Z', 'chrome5', {inside: 'head'});
        fill('M-80 82C-30 88 30 88 80 82L80 100L-80 100Z', 'foil', {inside: 'head'});
        shade('head', 5, 2, 'chrome4');
        fill('M-54 50C-55 36 -49 27 -39 23C-35 22 -33 26 -36 28C-43 33 -46 40 -46 50C-46 55 -54 55 -54 50Z', 'shine', {inside: 'head'});
        fill('M-31 20.5C-28 18.5 -23 18.5 -22 20.5C-22 23 -30 24 -31 20.5Z', 'shine', {inside: 'head'});
        ink(HEAD, [2.8, 3, 3.4, 3.4, 3, 3.2, 2.8]);
        fill(CAP, 'foil', {part: 'cap'});
        shade('cap', 6, 2, 'foil2');
        fill('M-26 13C-23 7 -17 4 -10 3.4C-7 3.4 -7 6 -9 6.6C-15 8 -18 10 -20 13.6Z', 'foil1', {inside: 'cap'});
        ink(CAP, [2.8, 2.8, 3]);
        const [x, y] = EYE;
        fill(oval(x, y, 34.5), 'ink');
        fill(oval(x, y, 32), 'gold', {part: 'ring'});
        shade('ring', 3, 3, 'gold2');
        shade('ring', -2.4, -2.4, 'gold1');
        fill(oval(x, y, 27.6), 'ink');
        fill(oval(x, y, 25.4), 'eye', {part: 'eye'});
        shade('eye', -2.5, -3.5, 'eye2');
        if (mood === 'open') {
            const [ex, ey, size] = [x + lookX * 9, y + lookY * 9, 0.5 + pupil * 0.5];
            fill(oval(ex, ey, 15.6 * size), 'iris2', {inside: 'eye'});
            fill(oval(ex, ey, 13.8 * size), 'iris', {inside: 'eye'});
            fill(oval(ex, ey, 9.8 * size), 'pupil', {inside: 'eye'});
            fill(oval(ex - 5 * size, ey - 6 * size, 4.8 * size, 5.2 * size), 'white', {inside: 'eye'});
            fill(oval(ex + 5 * size, ey + 6 * size, 2.3 * size), 'white', {inside: 'eye'});
            if (!lid) return;
            const at = y - 26 + lid * 52, tilt = slant * 14, edge = `M-29 ${at - tilt * 0.5}C-12 ${at + 5 + tilt} 12 ${at + 5 + tilt} 29 ${at - tilt * 0.5}`;
            fill(`${edge}L29 ${y - 36}L-29 ${y - 36}Z`, 'foil', {inside: 'eye'});
            fill(`M-29 ${y - 36}L29 ${y - 36}L29 ${y - 14}C10 ${y - 20} -10 ${y - 20} -29 ${y - 14}Z`, 'foil2', {inside: 'eye'});
            fill(stroke(edge, [3.6, 3.6]), 'ink', {inside: 'eye'});
            return;
        }
        if (mood === 'stars') {  // It has never seen anything as beautiful.
            fill(oval(x + lookX * 4, y + lookY * 4, 20.5), 'iris2', {inside: 'eye'});
            fill(oval(x + lookX * 4, y + lookY * 4, 18.6), 'iris', {inside: 'eye'});
            group([12, 12.4], {size: [1.32, 1.32], move: [x - 12 + lookX * 4, y - 12.4 + lookY * 4]}, () => fill(STAR, 'gold1', {inside: 'eye'}));
            return;
        }
        // Its lids are shut.
        fill(oval(x, y, 26), 'foil', {inside: 'eye'});
        fill(`M-29 ${y - 36}L29 ${y - 36}L29 ${y - 13}C10 ${y - 20} -10 ${y - 20} -29 ${y - 13}Z`, 'foil2', {inside: 'eye'});
        if (mood === 'strain') {
            fill(stroke(`M-17 ${y - 12}L11 ${y + 1}L-17 ${y + 14}`, [4, 5, 5, 4]), 'ink');
            for (const [from, to] of [[-9, -15], [11, 17]]) fill(stroke(`M15 ${y + from}L22 ${y + to}`, [3, 2]), 'foil2');
        } else if (mood === 'happy') fill(stroke(`M-18 ${y + 9}C-12 ${y - 13} 12 ${y - 13} 18 ${y + 9}`, [2.6, 6, 2.6]), 'ink');
        else {
            fill(stroke(`M-19 ${y + 2}C-12 ${y + 14} 12 ${y + 14} 19 ${y + 2}`, [2.6, 5, 2.6]), 'ink');
            for (const [from, up, to, down] of [[-15, 8, -20, 13], [-5, 11, -7, 17], [5, 11, 7, 17], [15, 8, 20, 13]]) fill(stroke(`M${from} ${y + up}L${to} ${y + down}`, [2.8, 2]), 'ink');
        }
    }

    // The outline is a wider shape under each part, so that it stays even where two of them meet.
    function drawFinger(turn, side) {
        const own = () => group([0, 0], {turn}, () => {
            const [ex, ey] = [52, 14], [tx, ty] = TIP, lit = side < 0;
            fill(stroke(LOWER, plus(BAND, 5.6)), 'ink');
            fill(stroke(LOWER, BAND), 'chrome2', {part: 'lower'});
            shade('lower', side * 5, 1, 'chrome4');
            shade('lower', side * -4, -1, 'chrome1');
            fill(stroke(GLEAM, [1, 3.4, 3.4, 1]), lit ? 'shine' : 'chrome5', {inside: 'lower'});
            for (const path of [stroke(RUBBER, [21.6, 23, 21]), oval(tx, ty, 12.6)]) fill(path, 'ink');
            for (const path of [stroke(RUBBER, [16.4, 18, 16]), oval(tx, ty, 9.8)]) fill(path, 'foil', {part: 'tip'});
            shade('tip', side * 4, 3.4, 'foil2');
            shade('tip', side * -2.6, -2.6, 'foil1');
            fill(stroke('M47 64L62 71', [5, 5]), 'ink');
            fill(stroke(UPPER, plus(CHROME, 5.6)), 'ink');
            fill(stroke(UPPER, CHROME), 'chrome2', {part: 'upper'});
            shade('upper', side * 2, 6, 'chrome4');
            shade('upper', 0, -3, 'chrome1');
            fill(stroke('M10 -5C22 -9 36 -5 44 3', [1, 3.4, 3.4, 1]), 'shine', {inside: 'upper'});
            fill(oval(ex, ey, 14), 'ink');
            fill(oval(ex, ey, 11.2), 'gold', {part: 'elbow'});
            shade('elbow', side * 3, 3, 'gold2');
            shade('elbow', side * -2, -2.6, 'gold1');
            fill(oval(ex, ey, 4.4), 'gold2');
        });
        if (side > 0) own(); else mirrored(0, own);
    }
    // The third one, behind the others
    function drawBack(open) {
        const long = 86 - open * 16, path = `M0 0L0 ${long - 10}`, tip = `M0 ${long - 20}L0 ${long}`;
        fill(stroke(path, [25, 25]), 'ink');
        fill(stroke(path, [19, 19]), 'chrome4', {part: 'back'});
        shade('back', -7, 0, 'chrome3');
        for (const path of [stroke(tip, [27, 25]), oval(0, long, 12.6)]) fill(path, 'ink');
        for (const path of [stroke(tip, [21, 19.4]), oval(0, long, 9.7)]) fill(path, 'foil2', {part: 'back tip'});
        shade('back tip', -6, 0, 'foil');
    }
    function drawCollar() {
        fill(COLLAR, 'chrome3', {part: 'collar'});
        shade('collar', 7, 2, 'chrome4');
        shade('collar', 0, -4, 'chrome1');
        ink(COLLAR, [2.8, 2.8]);
        both0(() => {
            fill(oval(33, 97, 13.5), 'ink');
            fill(oval(33, 97, 10.8), 'gold', {part: 'joint'});
        });
        shade('joint', 3, 3, 'gold2');
        shade('joint', -2, -2.6, 'gold1');
        both0(() => fill(oval(33, 97, 4.2), 'gold2'));
    }
    const both0 = run => { run(); mirrored(0, run); };

    // ---------- Bidoof, as a soft toy ----------
    // 120 units wide and high, and x = 60 is his middle.
    const [FACE, MASK, SNOUT, NOSE, EAR, BELLY] = [
        'M60 9C71 7 83 11 90 19C97 17 105 23 104 32C112 36 114 46 108 52C113 59 111 69 102 72C98 80 88 83 80 81C74 85 66 86 60 86C54 86 46 85 40 81C32 83 22 80 18 72C9 69 7 59 12 52C6 46 8 36 16 32C15 23 23 17 30 19C37 11 49 7 60 9Z',
        'M60 18C64 18 67 24 73 24C88 23 97 34 95 47C94 58 87 64 79 66L41 66C33 64 26 58 25 47C23 34 32 23 47 24C53 24 56 18 60 18Z',
        'M60 46C75 45 87 53 87 65C87 76 76 82 60 82C44 82 33 76 33 65C33 53 45 45 60 46Z',
        'M52 50C52 45 56 43 60 43C64 43 68 45 68 50C68 55 63 59 60 59C57 59 52 55 52 50Z',
        'M22 27C13 25 9 15 15 9C22 3 34 7 37 16Z',
        'M38 74C26 84 19 98 23 110C27 118 42 120 60 120C78 120 93 118 97 110C101 98 94 84 82 74Z',
    ];
    const both = run => { run('left '); mirrored(60, () => run('right ')); };
    const tooth = (top, long) => `M49 ${top}L60 ${top}L60 ${top + long - 1}C57 ${top + long + 1} 52 ${top + long + 1} 50 ${top + long - 2}Z`;

    function drawFace({eyes = 'open', look: [lookX, lookY] = [0, 0], grin = 0, chew = 0}) {
        both(() => {
            fill(EAR, 'fur', {part: 'ear'});
            fill('M22 22C17 20 16 14 20 12C25 10 31 13 32 18Z', 'fur3', {inside: 'ear'});
            ink(EAR, [2, 2.8, 2.6, 2.4]);
        });
        fill(FACE, 'fur', {part: 'face'});
        shade('face', 5, 4, 'fur2');
        shade('face', -3.4, -3.4, 'fur1');
        fill(MASK, 'cream', {part: 'mask'});
        shade('mask', 4, 3, 'cream2');
        ink(FACE, [2.2, 2.4, 2.8, 2, 2.8, 2, 2.8, 2.4, 2.8, 2, 2.8, 2, 2.8, 2.4, 2.2]);
        for (const x of [42, 78]) {  // Both at the same height, and as far from his nose
            if (eyes === 'proud') ink(`M${x - 8} 42C${x - 5} 33 ${x + 5} 33 ${x + 8} 42`, [1.6, 3.8, 1.6]);
            else if (eyes === 'shut') ink(`M${x - 8} 39C${x - 5} 46 ${x + 5} 46 ${x + 8} 39`, [1.6, 3.6, 1.6]);
            else if (eyes === 'wide') {
                fill(oval(x, 38, 11, 12), 'ink');
                fill(oval(x, 38, 9, 10), 'white');
                fill(oval(x + lookX * 3, 38 + lookY * 3, 3.2), 'pupil');
            } else {
                fill(oval(x + lookX, 40 + lookY, 6.4, 8), 'pupil');
                fill(oval(x - 2 + lookX, 36.6 + lookY, 2.6, 3), 'white');
                fill(oval(x + 2.4 + lookX, 43.6 + lookY, 1.4), 'white');
            }
        }
        if (eyes === 'proud') both(() => fill('M34 29C37 25 43 24 48 27C44 27 39 28 34 29Z', 'fur3'));
        both(() => fill(oval(25, 60, 6, 4), 'blush', {inside: 'face'}));
        group([60, 62], {size: [1 + chew * 0.07, 1 - chew * 0.09], move: [0, chew * -1.5]}, () => fill(SNOUT, 'snout', {part: 'snout'}));
        shade('snout', -3, -3, 'snout1');
        // The two teeth he is known for
        const long = 17 + grin * 2 - chew * 7;
        both(() => {
            fill(tooth(73, long), 'tooth', {part: 'tooth'});
            fill('M46 72L62 72L62 77L46 77Z', 'tooth2', {inside: 'tooth'});
            ink(tooth(73, long), [2, 2.4, 2.4, 2]);
        });
        fill('M59 73L61 73L61 90L59 90Z', 'ink');
        ink('M38 68C42 77 54 77 60 71C66 77 78 77 82 68', [1.4, 3, 2.4, 3, 1.4]);
        ink('M60 58L60 72', [2.4, 2.4]);
        fill(NOSE, 'ink');
        group([60, 51], {size: [0.8, 0.78]}, () => fill(NOSE, 'nose'));
        fill(oval(57, 47.6, 2.6, 1.6), 'nose1');
    }
    const FOOT = 'M28 122C25 114 31 107 40 107C50 107 56 113 55 122Z';
    function drawBidoof({pose = 'proud', eyes = 'proud', look, grin = 0, tilt = 0, chew = 0}) {
        // Tail
        fill('M88 104C96 92 112 90 114 100C120 104 116 116 106 116C98 118 90 114 88 104Z', 'fur', {part: 'tail'});
        shade('tail', 4, 4, 'fur2');
        ink('M88 104C96 92 112 90 114 100C120 104 116 116 106 116C98 118 90 114 88 104Z', [1.6, 2.8, 2, 2.8, 1.6]);
        fill(BELLY, 'fur', {part: 'body'});
        fill('M10 104C18 100 24 106 31 101C38 106 45 100 52 105C58 100 64 105 70 101C77 106 84 100 91 105C97 101 104 103 110 100L110 124L10 124Z', 'fur2', {inside: 'body'});
        shade('body', 5, 2, 'fur2', 'fur');
        fill(stroke('M60 88L60 118', [1.4, 1.4]), 'fur3', {inside: 'body'});
        for (let y = 90; y < 118; y += 5) fill(`M56 ${y}L64 ${y}L64 ${y + 1.6}L56 ${y + 1.6}Z`, 'thread', {inside: 'body'});
        ink(BELLY, [2, 2.8, 2.8, 2.8, 2]);
        both(() => {
            fill(FOOT, 'snout1', {part: 'foot'});
            ink(FOOT, [2, 2.8, 2.8, 2]);
            for (const x of [36, 45]) ink(`M${x} 122L${x} 116`, [2, 1.6]);
        });
        if (pose === 'proud') both(side => {  // His hands on his hips
            const arm = 'M36 82C25 82 14 88 13 95C13 102 23 106 31 105L33 98C28 98 25 96 26 94C28 92 34 93 38 92Z';
            fill(arm, 'fur', {part: `${side}arm`});
            shade(`${side}arm`, 3, 3, 'fur2');
            ink(arm, [1.4, 2.8, 2.8, 2, 1.6]);
            fill(oval(34, 102, 6.5, 5), 'snout1');
            ink(oval(34, 102, 6.5, 5), [2.2, 2.2]);
        });
        const label = 'M96 92L108 88L111 97L99 101Z';
        fill(label, 'white');
        fill('M99 95L107 92L108 95L100 98Z', 'red');
        ink(label, [2, 2]);
        group([60, 84], {turn: tilt}, () => drawFace({eyes, look, grin, chew}));
    }

    // Flat against the glass. 176 units wide and 150 high, x = 88 is his middle. `slide` (0 to 1): the glass pulls his face up.
    function drawSplat({slide = 0, blink = false}) {
        const sides = run => { run('left '); mirrored(88, () => run('right ')); };
        const [BLOB, ARM, SOLE] = [
            'M88 82C118 80 142 92 146 112C150 132 134 146 112 147C104 149 72 149 64 147C42 146 26 132 30 112C34 92 58 80 88 82Z',
            'M52 104C36 108 18 98 12 78C4 80 -2 70 3 62C1 52 9 45 16 48C21 42 32 44 34 52C41 55 42 66 36 72C38 78 46 82 56 82Z',
            'M30 122C40 116 58 118 63 129C68 141 60 150 46 150C32 151 20 144 20 135C20 129 24 125 30 122Z',
        ];
        fill(BLOB, 'fur', {part: 'body'});
        fill('M10 124C20 119 28 126 38 120C48 126 58 119 68 124C76 119 82 125 88 120C94 125 100 119 108 124C118 119 128 126 138 120C148 126 156 119 166 124L166 152L10 152Z', 'fur2', {inside: 'body'});
        fill(stroke('M88 100L88 146', [1.6, 1.6]), 'fur3', {inside: 'body'});
        for (let y = 104; y < 146; y += 5.6) fill(`M83 ${y}L93 ${y}L93 ${y + 1.8}L83 ${y + 1.8}Z`, 'thread', {inside: 'body'});
        ink(BLOB, [2.4, 3, 2.6, 3, 2.4]);
        sides(() => {
            fill(SOLE, 'snout1', {part: 'sole'});
            shade('sole', 3, 3, 'snout');
            fill('M34 136C36 130 50 130 53 137C55 144 47 147 42 146C36 146 32 142 34 136Z', 'pad', {inside: 'sole'});
            for (const [x, y] of [[31, 127], [41, 123], [52, 125]]) fill(oval(x, y, 3.7, 3.2), 'pad', {inside: 'sole'});
            ink(SOLE, [2.4, 3, 2.6, 3, 2.4]);
        });
        const [turn, up] = [slide * -0.16, slide * -14];
        sides(side => group([54, 94], {turn: -turn - 0.1, size: [1.12, 1.12], move: [-6 + slide * 3, up * 0.6]}, () => {
            fill(ARM, 'fur', {part: `${side}arm`});
            shade(`${side}arm`, 3, 3, 'fur2');
            shade(`${side}arm`, -3, -3, 'fur1');
            fill('M44 78L62 78L62 101L44 101Z', 'fur', {inside: `${side}arm`});  // No seam where it leaves the body
            fill('M12 62C15 56 26 56 29 63C31 70 24 73 20 72C14 72 10 68 12 62Z', 'pad', {inside: `${side}arm`});
            for (const [x, y] of [[8.6, 57], [16, 51.6], [25.6, 52.6]]) fill(oval(x, y, 3.3, 3.1), 'pad', {inside: `${side}arm`});
            ink(ARM.replace('Z', ''), [1.6, 2.6, 3, 2, 3, 2, 3, 2, 2.6, 2.6, 1.6]);
        }));
        group([88, 80], {size: [1.18 - slide * 0.06, 0.98 + slide * 0.1], move: [28 - 28, up * 0.3]}, () => group([0, 0], {move: [28, 4]}, () => {
            both(() => {
                fill(EAR, 'fur', {part: 'ear'});
                fill('M22 22C17 20 16 14 20 12C25 10 31 13 32 18Z', 'fur3', {inside: 'ear'});
                ink(EAR, [2, 2.8, 2.6, 2.4]);
            });
            fill(FACE, 'fur', {part: 'face'});
            shade('face', 4, 4, 'fur2');
            shade('face', -3.4, -3.4, 'fur1');
            fill(MASK, 'cream', {part: 'mask'});
            shade('mask', 3, 3, 'cream2');
            both(() => {  // His cheeks lie flat on the glass, and light up there.
                fill('M9 58C9 52 15 48 21 51C27 53 30 60 28 67C26 74 19 76 14 73C9 70 8 64 9 58Z', 'fur1', {inside: 'face'});
                fill(oval(19, 63, 5.4, 4.4), 'blush', {inside: 'face'});
                fill(stroke('M13 55C15 53 17 53 19 54', [1, 2.6, 1]), 'white', {inside: 'face'});
            });
            ink(FACE, [2.2, 2.4, 2.8, 2, 2.8, 2, 2.8, 2.4, 2.8, 2, 2.8, 2, 2.8, 2.4, 2.2]);
            for (const x of [41, 79]) {
                fill(oval(x, 37, 12, 12.6), 'ink');
                fill(oval(x, 37, 9.8, 10.4), 'white', {part: 'eye'});
                if (blink) { fill(oval(x, 37, 10.4, 11), 'cream2', {inside: 'eye'}); ink(`M${x - 9} 37C${x - 5} 41 ${x + 5} 41 ${x + 9} 37`, [2, 3.4, 2]); continue; }
                const inward = (x < 60 ? 1 : -1) * (slide > 0.4 ? 0 : 3.6);  // Both look at his nose, then at the player.
                fill(oval(x + inward, 38, slide > 0.4 ? 5 : 3.6), 'pupil');
                fill(oval(x + inward - 1.4, 36.4, slide > 0.4 ? 1.8 : 1.1), 'white');
            }
            const wide = 'M60 47C80 45 97 54 97 67C97 79 82 85 60 85C38 85 23 79 23 67C23 54 40 45 60 47Z';
            fill(wide, 'snout', {part: 'snout'});
            shade('snout', -3, -3, 'snout1');
            fill('M31 66C31 58 43 54 50 57C55 60 55 72 49 76C41 79 31 74 31 66Z', 'snout1', {inside: 'snout'});
            fill('M89 66C89 58 77 54 70 57C65 60 65 72 71 76C79 79 89 74 89 66Z', 'snout1', {inside: 'snout'});
            both(() => {
                fill('M43 77L60 77L60 95C54 97 46 97 43.5 94Z', 'tooth', {part: 'tooth'});
                fill('M40 76L62 76L62 81L40 81Z', 'tooth2', {inside: 'tooth'});
                fill('M46.6 85L50.6 84L50.6 92L46.6 92Z', 'white', {inside: 'tooth'});
                ink('M43 77L60 77L60 95C54 97 46 97 43.5 94Z', [2.2, 2.8, 2.8, 2.2]);
            });
            fill('M58.9 77L61.1 77L61.1 95L58.9 95Z', 'ink');
            ink('M32 70C37 80 52 81 60 75C68 81 83 80 88 70', [1.6, 3.2, 2.6, 3.2, 1.6]);
            fill('M43 52C43 45 52 43 60 43C68 43 77 45 77 52C77 58 68 61 60 61C52 61 43 58 43 52Z', 'ink');
            fill('M45.6 52C45.6 47 53 45.4 60 45.4C67 45.4 74.4 47 74.4 52C74.4 56.4 67 58.6 60 58.6C53 58.6 45.6 56.4 45.6 52Z', 'nose', {part: 'nose'});
            fill(oval(60, 52, 9.6, 4), 'nose1', {inside: 'nose'});
            ink('M60 60L60 76', [2.6, 2.6]);
        }));
    }

    // ---------- The soft toys ----------
    // The number of each, and its eyes: [x, y, wide, high] in its picture
    const CAST = [
        [25, [[12, 13, 4, 4], [3, 14, 2, 4]]], [133, [[3, 21, 3, 4], [12, 23, 3, 4]]], [39, [[7, 13, 4, 8], [19, 11, 7, 7]]], [183, [[7, 11, 3, 3], [16, 11, 3, 3]]], [393, [[11, 11, 3, 5]]],
        [1, [[14, 13, 5, 6], [1, 13, 3, 5]]], [7, [[14, 7, 4, 5]]], [4, [[13, 7, 3, 5]]], [54, [[5, 11, 5, 4], [16, 12, 6, 4]]], [132, [[12, 7, 1, 1], [19, 8, 1, 1]]],
        [194, [[10, 7, 3, 3], [21, 5, 3, 3]]], [501, [[4, 7, 3, 5], [16, 8, 3, 5]]], [258, [[8, 22, 3, 4], [15, 23, 3, 4]]], [173, [[7, 11, 1, 3], [12, 11, 1, 3]]], [722, [[6, 7, 3, 6], [16, 7, 4, 6]]],
        [363, [[13, 8, 4, 4], [4, 7, 3, 3]]], [216, [[11, 10, 4, 4], [19, 9, 3, 3]]], [35, [[13, 14, 2, 4], [20, 14, 1, 4]]], [255, [[11, 19, 4, 4], [0, 19, 3, 4]]], [926, [[6, 7, 4, 4], [18, 8, 4, 4]]],
    ];
    // For a window without sprites: a ball, a star, a heart and a flower, 44 units wide
    const CUSHIONS = {
        ball: [oval(22, 22, 20), 'red', 'red2', 'M0 23L44 23L44 44L0 44Z', 'cream3'],
        star: ['M22 2C26 2 28 13 31 15C34 17 43 15 43 20C43 24 34 28 33 31C32 35 37 42 33 43C29 44 25 37 22 37C19 37 15 44 11 43C7 42 12 35 11 31C10 28 1 24 1 20C1 15 10 17 13 15C16 13 18 2 22 2Z', 'star', 'star2'],
        heart: ['M22 12C24 4 36 1 41 9C46 19 33 33 22 41C11 33 -2 19 3 9C8 1 20 4 22 12Z', 'heart', 'heart2'],
        flower: ['M22 3C28 0 34 4 33 10C40 9 44 16 40 22C44 28 40 35 33 34C34 40 28 44 22 41C16 44 10 40 11 34C4 35 0 28 4 22C0 16 4 9 11 10C10 4 16 0 22 3Z', 'moon', 'moon2'],
    };
    function drawCushion(kind, shut) {
        const [shape, light, dark, low, other] = CUSHIONS[kind];
        fill(shape, light, {part: 'toy'});
        if (low) fill(low, other, {inside: 'toy'});
        shade('toy', 3, 3, dark, low ? light : null);
        if (low) { shade('toy', 3, 3, 'tooth2', other); fill('M0 21L44 21L44 24L0 24Z', 'ink', {inside: 'toy'}); fill(oval(22, 22.5, 5.5), 'ink'); fill(oval(22, 22.5, 3.4), 'white'); }
        ink(shape, [2.4, 2.4]);
        const y = low ? 14 : 21;
        for (const x of [15, 29]) if (shut) ink(`M${x - 3.6} ${y}C${x - 2} ${y + 3} ${x + 2} ${y + 3} ${x + 3.6} ${y}`, [1.4, 2.2, 1.4]); else { fill(oval(x, y, 2.6, 3.4), 'pupil'); fill(oval(x - 0.8, y - 1.4, 1.1), 'white'); }
        if (!low) ink('M19 27C20 30 24 30 25 27', [1.2, 2, 1.2]);
    }
    // Its picture with the eyes shut
    function asleep(stage, image, eyes) {
        const shut = stage.canvas(image.width, image.height), g = stage.context(shut);
        g.drawImage(image, 0, 0);
        const {data} = g.getImageData(0, 0, image.width, image.height);
        const at = (x, y) => { const i = (y * image.width + x) * 4; return x >= 0 && y >= 0 && x < image.width && data[i + 3] > 200 ? [data[i], data[i + 1], data[i + 2]] : null; };
        for (const [x, y, wide, high] of eyes) {
            const around = {};
            for (let dx = -1; dx <= wide; dx += 1) for (let dy = -1; dy <= high; dy += 1) if (dx < 0 || dy < 0 || dx === wide || dy === high) {
                const color = at(x + dx, y + dy);
                if (color && color[0] + color[1] + color[2] > 200) around[color] = (around[color] || 0) + 1;
            }
            const skin = Object.keys(around).sort((one, two) => around[two] - around[one])[0];
            if (!skin) continue;
            g.fillStyle = `rgb(${skin})`;
            g.fillRect(x, y, wide, high);
            g.fillStyle = css(stage, TONES.ink);
            const line = y + ceil(high / 2), [from, long] = wide < 3 ? [x - 1, wide + 2] : [x, wide];
            g.fillRect(from + 1, line, long - 2, 1);
            g.fillRect(from, line - 1, 1, 1);
            g.fillRect(from + long - 1, line - 1, 1, 1);
        }
        return shut;
    }
    // The label at its side makes it a toy.
    function labelled(stage, image) {
        const {data} = stage.context(image).getImageData(0, 0, image.width, image.height), row = floor(image.height * 0.7);
        let edge = image.width - 1;
        while (edge > 0 && data[(row * image.width + edge) * 4 + 3] < 200) edge -= 1;
        return other => {
            const whole = stage.canvas(max(image.width, edge + 5), image.height), g = stage.context(whole);
            g.drawImage(other, 0, 0);
            for (const [color, x, y, wide, high] of [[TONES.ink, -2, -1, 7, 6], ['type-ground 24 white', -1, 0, 5, 4], ['type-fighting 50 type-psychic', 1, 0, 2, 4]]) { g.fillStyle = css(stage, color); g.fillRect(edge + x, row + y, wide, high); }
            return whole;
        };
    }
    async function loadToys(stage) {
        const sprites = await Promise.all(CAST.map(([number]) => stage.sprite(number)));
        const toys = sprites.flatMap((image, n) => {
            if (!image) return [];
            const label = labelled(stage, image);
            return [{name: CAST[n][0], image: label(image), shut: label(asleep(stage, image, CAST[n][1]))}];
        });
        if (toys.length > 5) return toys;
        return Object.keys(CUSHIONS).map(name => ({name, image: draw(44, 45, 1, [0, 0], () => drawCushion(name)), shut: draw(44, 45, 1, [0, 0], () => drawCushion(name, true))}));
    }

    // Turned without losing a pixel, by three slants
    function turned(stage, image, angle) {
        const quarter = round(angle / (PI / 2)), rest = angle - quarter * PI / 2, size = 2 * ceil(hypot(image.width, image.height) / 2) + 4;
        let from = stage.canvas(size, size), g = stage.context(from);
        g.translate(size / 2, size / 2);
        g.rotate(quarter * PI / 2);
        g.drawImage(image, -floor(image.width / 2), -floor(image.height / 2));
        if (abs(rest) < 0.02) return from;
        const [across, down] = [-Math.tan(rest / 2), sin(rest)];
        for (const [slant, flat] of [[across, true], [down, false], [across, true]]) {
            const to = stage.canvas(size, size);
            g = stage.context(to);
            for (let n = 0; n < size; n += 1) {
                const off = round(slant * (n - size / 2 + 0.5));
                if (flat) g.drawImage(from, 0, n, size, 1, off, n, size, 1); else g.drawImage(from, n, 0, 1, size, n, off, 1, size);
            }
            from = to;
        }
        return from;
    }
    // With a line all around, so that one stands out from the next
    function outlined(stage, image, color) {
        const line = stage.tinted(image, color), whole = stage.canvas(image.width + 2, image.height + 2), g = stage.context(whole);
        for (const [x, y] of [[0, 1], [2, 1], [1, 0], [1, 2]]) g.drawImage(line, x, y);
        g.drawImage(image, 1, 1);
        return whole;
    }
    const kept = new Map();  // Pictures that were drawn before
    const keep = (key, make) => {
        if (!kept.has(key)) { if (kept.size > 1600) kept.clear(); kept.set(key, make()); }
        return kept.get(key);
    };
    const STEPS = 36;
    function posed(stage, toy, {a = 0, flip = false, shut = false}) {
        const step = ((round(a / (2 * PI) * STEPS) % STEPS) + STEPS) % STEPS;
        return keep(`${toy.name}/${step}/${flip}/${Boolean(shut)}`, () => {
            let image = shut ? toy.shut : toy.image;
            if (flip) {
                const other = stage.canvas(image.width, image.height), g = stage.context(other);
                g.scale(-1, 1);
                g.drawImage(image, -image.width, 0);
                image = other;
            }
            return outlined(stage, turned(stage, image, step / STEPS * 2 * PI), css(stage, TONES.ink));
        });
    }

    // ---------- The pile ----------
    const PULL = 0.6;  // Gravity, for each third of a picture
    function newBody(stage, S, toy, x, y) {
        const {width, height} = toy.image;
        return {toy, x, y, vx: 0, vy: 6, a: (stage.random() - 0.5) * 2, va: (stage.random() - 0.5) * 0.3, r: (width + height) / 4 * 0.84, flip: stage.random() < 0.5, deep: stage.random() < 0.45, lean: (stage.random() - 0.5) * 0.6, squash: 0, quiet: 0, blink: 0};
    }
    const floorAt = (S, x) => S.floor - S.rise * min(1, abs(x / S.W * 2 - 1)) ** 2.2;
    // The side where the pile is lower: -1 or 1
    function lower(S, b) {
        const tops = [S.floor, S.floor];
        for (const {x, y} of S.bodies) { const far = abs(x - b.x), side = x > b.x ? 1 : 0; if (far > 16 && far < 80) tops[side] = min(tops[side], y); }
        if (b.x < S.rim + 50) return 1;
        if (b.x > S.W - S.rim - 50) return -1;
        return abs(tops[0] - tops[1]) < 8 ? 0 : tops[1] > tops[0] ? 1 : -1;
    }
    function settle(S, pushers = []) {
        const {bodies, W, rim} = S;
        for (let part = 0; part < 3; part += 1) {
            for (const b of bodies) {
                [b.fromX, b.fromY, b.fell, b.touch] = [b.x, b.y, b.vy, false];
                if (b.quiet > 20) continue;
                b.vy += PULL;
                b.x += b.vx / 3;
                b.y += b.vy / 3;
                if (b.y < -90) [b.y, b.vy] = [-90, max(0, b.vy)];  // Or it takes too long to come down.
            }
            for (let again = 0; again < 3; again += 1) {
                for (let i = 0; i < bodies.length; i += 1) {
                    const one = bodies[i];
                    for (let k = i + 1; k < bodies.length; k += 1) {
                        const two = bodies[k], dx = two.x - one.x, dy = two.y - one.y, apart = (one.r + two.r) * 0.88;
                        if (dx > apart || dx < -apart || dy > apart || dy < -apart) continue;
                        const far = hypot(dx, dy) || 1, deep = apart - far;
                        if (deep <= 0.2) continue;
                        const push = min(deep, 6) * 0.84 / far, heavy = two.r / (one.r + two.r);
                        one.x -= dx * push * heavy; one.y -= dy * push * heavy;
                        two.x += dx * push * (1 - heavy); two.y += dy * push * (1 - heavy);
                        one.touch = two.touch = true;
                        if (deep > 1.5) one.quiet = two.quiet = 0;
                    }
                }
                for (const b of bodies) {
                    if (!b.home) for (const {x, y, r, all} of pushers) {
                        const dx = b.x - x, dy = b.y - y, far = hypot(dx, dy) || 1, deep = r * (b.deep || all ? 1 : 0.3) + b.r * 0.8 - far;
                        if (deep <= 0) continue;
                        b.x += dx / far * min(deep, 9) * 0.6; b.y += dy / far * min(deep, 9) * 0.6;
                        b.quiet = 0;
                        b.touch = true;
                    }
                    const low = floorAt(S, b.x) - b.r;
                    if (b.y > low) { b.y = low; b.touch = true; }
                    b.x = min(W - rim - b.r * 0.7, max(rim + b.r * 0.7, b.x));
                    if (S.calmer ? b.touch && b.y < S.top + 4 : b.touch && b.y < S.top - 16 && abs(b.x - W / 2) > W * 0.4 && !b.home) { b.x += (S.calmer ? lower(S, b) : sign(W / 2 - b.x)) * 0.8; b.quiet = 0; }  // No towers
                    if (b.home) b.x = min(b.home[1], max(b.home[0], b.x));
                }
            }
            for (const b of bodies) {
                if (b.quiet > 20) continue;
                [b.vx, b.vy] = [(b.x - b.fromX) * 3 * (b.touch ? 0.88 : 0.995), (b.y - b.fromY) * 3];
                if (b.touch && b.fell > 5 && b.vy < b.fell * 0.5) { b.squash = min(1, b.fell / 14); b.vy = -b.fell * 0.3; }
                if (hypot(b.vx, b.vy) < 1.2 && b.touch) b.quiet += 1; else b.quiet = 0;
            }
        }
        for (const b of bodies) {
            b.squash *= 0.7;
            if (b.blink) b.blink -= 1;
            if (b.touch || b.quiet > 20) b.va = (b.va + (b.quiet > 20 ? 0 : b.vx / b.r * 0.4) - (b.a - b.lean) * 0.14) * 0.72;
            b.a += b.va;
            if (abs(b.a) > PI) b.a -= sign(b.a) * 2 * PI;
        }
    }
    const drawAt = (g, image, x, y, w = image.width, h = image.height) => g.drawImage(image, round(x - w / 2), round(y - h / 2), round(w), round(h));
    function drawBody(stage, S, g, b) {
        const image = b.toy.draw ? b.toy.draw(b) : posed(stage, b.toy, {a: b.a, flip: b.flip, shut: b.shut || b.blink}), {width, height} = image, soft = b.squash > 0.12 ? b.squash : 0;
        const [w, h] = [round(width * (1 + soft * 0.28)), round(height * (1 - soft * 0.24))];
        g.drawImage(image, round(b.x - w / 2), round(b.y + height / 2 - h) - (b.up || 0) - (b.tall || 0), w, h + (b.tall || 0));
    }
    const drawPile = (stage, S, g, deep) => { for (const b of S.bodies) if (b.deep === deep) drawBody(stage, S, g, b); };
    const TOY = 0.74;  // Bidoof is the largest toy in there.
    function posedBidoof(stage, S, {a = 0, eyes = 'proud', pose = 'proud', chew = 0}) {
        const step = round(a / 0.09);
        return keep(`bidoof/${step}/${eyes}/${pose}/${chew}`, () => turned(stage, draw(124, 126, TOY * S.s, [-2, 0], () => drawBidoof({eyes: eyes === 'up' ? 'open' : eyes, look: eyes === 'up' ? [1.6, -3] : undefined, pose, chew})), step * 0.09));
    }

    // ---------- The claw as a whole ----------
    // Its parts at a place. `behind` draws the finger at the back, `before` all the rest, so that what it holds goes between.
    function clawParts(stage, S, {x, y, tilt = 0, left = 0, right = left, lift = 0, fine = 0.03, eye = {}}) {
        const {s} = S, lean = round(tilt / fine) * fine, look = (eye.look || [0, 0]).map(side => round(side * 4) / 4), back = left > 0.2 ? 1 : 0;
        const face = {...eye, look, lid: round((eye.lid || 0) * 10) / 10};
        const place = (dx, dy) => [x + (dx * cos(lean) - dy * sin(lean)) * s, y + (dx * sin(lean) + dy * cos(lean)) * s];
        const put = (g, key, at, [wide, high, left0, top0], run) => {
            const image = keep(`${key}/${round(lean * 100)}`, () => draw(wide, high, s, [left0, top0], () => group([0, 0], {turn: lean}, run)));
            g.drawImage(image, round(at[0] + left0 * s), round(at[1] + top0 * s));
        };
        const finger = (g, open, side) => { const turn = round(-open / 0.05) * 0.05; put(g, `finger${side}/${turn.toFixed(2)}`, place(side * 33, 97), [250, 250, -125, -125], () => drawFinger(turn, side)); };
        return {
            place,
            tip: (side, open) => place(side * (33 + 25 * cos(open) + 94 * sin(open)), 97 - 25 * sin(open) + 94 * cos(open)),
            behind: g => put(g, `back/${back}`, place(0, 100 - lift), [120, 150, -60, -30], () => drawBack(back)),
            before: g => { finger(g, left, -1); finger(g, right, 1); put(g, `head/${JSON.stringify(face)}`, place(0, 0), [190, 170, -95, -40], () => { drawCollar(); drawHead(face); }); },
        };
    }
    function drawCable(stage, S, g, fromX, fromY, toX, toY) {
        const thick = max(4, round(8 * S.s)), [dark, light, middle, line] = ['chrome5', 'chrome1', 'chrome3', 'ink'].map(name => css(stage, TONES[name]));
        for (let y = floor(fromY); y < toY; y += 1) {
            const x = round(fromX + (toX - fromX) * (y - fromY) / max(1, toY - fromY) - thick / 2), twist = ((floor(toY) - y) % 7 + 7) % 7;
            g.fillStyle = line; g.fillRect(x - 2, y, thick + 4, 1);
            g.fillStyle = middle; g.fillRect(x, y, thick, 1);
            g.fillStyle = light; g.fillRect(x + max(0, round(twist / 7 * thick) - 1), y, max(2, thick >> 2), 1);
            g.fillStyle = dark; g.fillRect(x + round(twist / 7 * thick), y, 1, 1);
        }
    }
    // The carriage on the upper tube that the cable hangs from
    function drawCarriage() {
        const body = 'M-26 4C-26 0 -23 -2 -20 -2L20 -2C23 -2 26 0 26 4L21 17C20 20 17 21 14 21L-14 21C-17 21 -20 20 -21 17Z';
        fill(body, 'foil', {part: 'body'});
        shade('body', 4, 4, 'foil2');
        fill('M-20 4L6 4L6 7L-18.6 7Z', 'foil1', {inside: 'body'});
        ink(body, [2.8, 2.8]);
        mirrored(0, () => { fill(oval(15, 0, 9), 'ink'); fill(oval(15, 0, 6.4), 'gold'); fill(oval(15, 0, 2.4), 'gold2'); });
        fill(oval(15, 0, 9), 'ink'); fill(oval(15, 0, 6.4), 'gold'); fill(oval(15, 0, 2.4), 'gold2');
    }

    // ---------- The machine ----------
    const WALLS = ['gift 9 bg-darker | gift 34 white', 'gift 19 bg-darker | gift 24 white', 'gift 26 bg-darker | gift 30 white', 'gift 14 bg-darker | gift 40 white', 'gift 46 bg-darker | gift 60 white', 'gift 13 bg-darker | gift 17 white'];
    // The page is the back wall. The further back it is (S.deep), the more of the sides shows.
    function drawRoom(stage, S, g) {
        const {W, H, deep: k} = S;
        const [show, stays] = stage.light ? [0.5, 0.72] : [0.3, 0.3];  // How thick the air is, in the show and in the end
        g.fillStyle = css(stage, 'gift 26 bg-darker | gift-glow 16 white', S.ends ? stays + (show - stays) * k : show * min(1, k * 2));
        g.fillRect(-20, -20, W + 40, H + 40);
        const scale = 1 - 0.17 * k, dark = [[8, 10, 12, 0.8], [18, 8, 40, 0.5]], light = [[31, 35, 40, 0.5], [214, 196, 246, 0.5]], [from, to] = stage.light ? light : dark;
        if (k || S.moved) {
            S.moved = true;
            stage.set(stage.dom.page, {transformOrigin: '50% 41.2%', transform: `translate(${S.bendX || 0}px, ${S.bendY || 0}px) rotate(${S.bendTurn || 0}deg) scale(${scale}, ${scale * (1 + (S.bendTall || 0))})`});
            stage.set(stage.dom.popUp, {background: `rgba(${from.map((part, i) => (i < 3 ? round(part + (to[i] - part) * k) : (part + (to[i] - part) * k).toFixed(3))).join()})`});
        }
        if (!k) return;
        const [l, t] = [round(W * 0.085 * k), round(H * 0.07 * k)], b = H - round(H * 0.1 * k), c = WALLS.map(spec => css(stage, spec));
        for (let y = 0; y < H; y += 1) {
            const part = y < t ? y / t : y > b ? (H - y) / (H - b) : 1, x = round(l * part), board = round(x * 0.46);
            g.fillStyle = c[1]; g.fillRect(0, y, x, 1); g.fillStyle = c[5]; g.fillRect(0, y, board, 1);
            g.fillStyle = c[2]; g.fillRect(W - x, y, x, 1); g.fillStyle = c[1]; g.fillRect(W - board, y, board, 1);
            g.fillStyle = c[4]; g.fillRect(x - 1, y, 2, 1); g.fillRect(W - x - 1, y, 2, 1);
            if (part < 1) { g.fillStyle = c[y < t ? 0 : 3]; g.fillRect(x + 1, y, W - 2 * x - 2, 1); }
        }
        g.fillStyle = c[4];
        g.fillRect(l, t - 1, W - 2 * l, 2);
        g.fillRect(l, b - 1, W - 2 * l, 2);
        g.drawImage(keep('glow', () => {  // The tubes shine on the walls.
            const glow = stage.canvas(W, H), q = stage.context(glow), reach = min(40, W * 0.08);
            q.fillStyle = css(stage, 'gift 80 type-fairy | gift-glow 60 white', stage.light ? 0.5 : 0.3);
            for (let y = 0; y < H; y += 1) for (let x = 0; x < W; x += 1) {
                const far = min(x, y, W - 1 - x, H - 1 - y) - S.rim;
                if (far > reach) { x = W - 1 - round(reach) - S.rim; continue; }
                if ((1 - far / reach) ** 1.6 * 0.9 > stage.dither(x, y)) q.fillRect(x, y, 1, 1);
            }
            return glow;
        }), 0, 0);
    }
    // Light behind somebody, in three flat rings
    function rings(stage, color, alpha) {
        const R = 190, disc = stage.canvas(2 * R, 2 * R), q = stage.context(disc);
        q.fillStyle = css(stage, color, alpha);
        for (const r of [R, R * 0.74, R * 0.5]) for (let row = -floor(r); row <= r; row += 1) { const half = round(sqrt(max(0, r * r - row * row))); q.fillRect(R - half, R + row, 2 * half, 1); }
        return disc;
    }
    function drawHalo(stage, S, g, x, y, size) {
        if (size <= 0.02) return;
        const image = keep('halo', () => rings(stage, 'gift 70 type-water | white', stage.light ? 0.5 : 0.17));
        drawAt(g, image, x, y, image.width * size * S.s, image.height * size * S.s);
    }
    // Rays that turn around a point, over the whole window. `gold` from 0 to 1.
    function prepareRays(stage, S, n, bright = false) {
        const many = 14, frames = 6, wide = ceil(S.W * 1.5), high = ceil(S.H * 1.7);
        return keep(`rays/${n % frames}/${bright}`, () => {
            const canvas = stage.canvas(wide, high), q = stage.context(canvas), image = q.createImageData(wide, high), out = new Uint32Array(image.data.buffer);
            const colors = (bright ? ['gift 76 gift-glow | gift-glow 62 white', 'type-electric 66 type-fire | type-electric 78 white', 'gift-glow 74 white | gift-glow 34 white', 'type-electric 74 white | type-electric 48 white']
                : ['gift 58 bg-darker | gift-glow 40 white', 'type-electric 50 type-fire 82 bg-darker | type-electric 42 white', 'gift 76 bg-darker | gift-glow 22 white', 'type-electric 74 type-fire 94 white | type-electric 70 white']).map(spec => packed(rgb(stage, spec)));
            const edge = min(S.W, S.H) * (bright ? 0.74 : 0.5);
            for (let y = 0, i = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1, i += 1) {
                const [dx, dy] = [x - wide / 2, y - high / 2], part = ((atan2(dy, dx) / (2 * PI) + 1) * many + n % frames / frames) % 1;
                const close = hypot(dx, dy) < edge * (0.86 + (part < 0.5 ? 0.14 : 0));
                out[i] = colors[(part < 0.5 ? 1 : 0) + (close ? 2 : 0)];
            }
            q.putImageData(image, 0, 0);
            return canvas;
        });
    }

    const HUES = ['type-electric', 'type-fairy', 'gift', 'type-water'];
    // `lit`: true, false or 'half'
    function drawBulb(stage, S, g, x, y, hue, lit) {
        const big = S.rim > 6;
        g.drawImage(keep(`bulb/${hue}/${lit}`, () => {
            const size = big ? 7 : 5, c = stage.canvas(size, size), q = stage.context(c);
            q.fillStyle = css(stage, 'gift 14 black | gift 70 black');
            q.fillRect(1, 0, size - 2, size); q.fillRect(0, 1, size, size - 2);
            q.fillStyle = css(stage, lit === 'half' ? `${hue} 70 black | ${hue} 70 type-ghost` : lit ? `${hue} 82 white` : `${hue} 30 black | ${hue} 44 type-ghost`);
            q.fillRect(1, 1, size - 2, size - 2);
            if (lit === true) { q.fillStyle = css(stage, 'white'); q.fillRect(2, 2, big ? 2 : 1, big ? 2 : 1); }
            return c;
        }), x - (big ? 3 : 2), y - (big ? 3 : 2));
    }
    // The same at night, when only a few of the bulbs are lit. They go around by one place at each `beat`, and `half` is on the way there.
    function drawQuietFrame(stage, S, g, {beat, half, piece, glow}) {
        g.drawImage(keep('quiet', () => { const c = stage.canvas(S.W, S.H); drawFrame(stage, S, stage.context(c), {mode: 'night', unlit: true}); return c; }), 0, 0);
        for (let n = 0; n < S.bulbs.length; n += 1) {
            const on = (n + 4 - beat % 4) % 4;
            if (!on || (half && on === 1)) drawBulb(stage, S, g, ...S.bulbs[n], HUES[n % 2], half ? 'half' : true);
        }
        if (!glow) return;
        const [x, y, w, h] = S.pieces[piece];  // One of the tubes has a loose contact.
        g.globalAlpha = glow;
        g.drawImage(keep('glow tube', () => { const c = stage.canvas(S.W, S.H); drawFrame(stage, S, stage.context(c), {unlit: true}); return c; }), x + 1, y + 1, w - 2, h - 2, x + 1, y + 1, w - 2, h - 2);
        g.globalAlpha = 1;
    }
    // The cabinet around the window: bulbs on its edge, and a neon tube inside
    function drawFrame(stage, S, target, {beat = 0, mode = '', bend = 0, bendAt = 0, unlit = false}) {
        const {W, H, rim} = S, big = rim > 6;
        const loop = (q, d, color, cut = big ? 7 : 4) => {
            q.fillStyle = css(stage, color);
            q.fillRect(d + cut, d, W - 2 * (d + cut), 1); q.fillRect(d + cut, H - d - 1, W - 2 * (d + cut), 1);
            q.fillRect(d, d + cut, 1, H - 2 * (d + cut)); q.fillRect(W - d - 1, d + cut, 1, H - 2 * (d + cut));
            for (let n = 0; n < cut; n += 1) for (const [x, y] of [[d + n, d + cut - n - 1], [W - d - n - 1, d + cut - n - 1], [d + n, H - d - cut + n], [W - d - n - 1, H - d - cut + n]]) q.fillRect(x, y, 1, 1), q.fillRect(x, y + (y < H / 2 ? 1 : -1), 1, 1);
        };
        const tube = lit => keep(`tube/${lit}`, () => {
            const c = stage.canvas(W, H), q = stage.context(c), hue = lit || 'type-ghost 40 bg-darker | gift 60 white';
            loop(q, rim + 1, lit ? `${hue} 70 black | ${hue} 86 black` : 'gift 16 black | gift 50 white');
            loop(q, rim + 2, hue);
            loop(q, rim + 3, lit ? `${hue} 26 white` : 'type-ghost 62 bg-darker | gift 44 white');
            loop(q, rim + 4, hue);
            loop(q, rim + 5, lit ? `${hue} 60 black | ${hue} 86 black` : 'gift 16 black | gift 50 white');
            return c;
        });
        const plain = keep('frame', () => {
            const c = stage.canvas(W, H), q = stage.context(c);
            const ring = (d, wide, color) => { q.fillStyle = css(stage, color); q.fillRect(d, d, W - 2 * d, wide); q.fillRect(d, H - d - wide, W - 2 * d, wide); q.fillRect(d, d, wide, H - 2 * d); q.fillRect(W - d - wide, d, wide, H - 2 * d); };
            ring(0, rim, 'gift 40 bg-darker | gift 74 white');
            ring(0, 1, 'gift 66 bg-darker | gift 46 white');
            ring(rim - 1, 1, 'gift 20 bg-darker | gift 88 black');
            return c;
        });
        const bent = bend > 1;
        S.frame ||= stage.canvas(W, H);
        const g = bent ? stage.context(S.frame) : target;
        if (bent) g.clearRect(0, 0, W, H);
        g.drawImage(plain, 0, 0);
        S.pieces ||= (() => {
            const list = [], long = big ? 44 : 26, d = rim + 7;
            const across = max(4, 2 * round(W / long / 2)), up = max(3, round(H / long));
            for (let n = 0; n < across / 2; n += 1) list.push([W / 2 - (n + 1) * W / across, H - d, W / across, d]);
            for (let n = 0; n < up; n += 1) list.push([0, d + (up - n - 1) * (H - 2 * d) / up, d, (H - 2 * d) / up]);
            for (let n = 0; n < across; n += 1) list.push([n * W / across, 0, W / across, d]);
            for (let n = 0; n < up; n += 1) list.push([W - d, d + n * (H - 2 * d) / up, d, (H - 2 * d) / up]);
            for (let n = 0; n < across / 2; n += 1) list.push([W - (n + 1) * W / across, H - d, W / across, d]);
            return list.map(([x, y, w, h]) => { const [l, t] = [round(x), round(y)]; return [l, t, round(x + w) - l, round(y + h) - t]; });
        })();
        S.pieces.forEach(([x, y, w, h], n) => {
            const on = mode === 'night' ? '' : n < S.lit * S.pieces.length ? (mode === 'jackpot' ? HUES[(n + 400 - floor(beat / 2)) % 4] : 'gift') : '';
            g.drawImage(tube(on), x, y, w, h, x, y, w, h);
        });
        S.bulbs ||= (() => {
            const list = [], d = rim / 2 | 0, gap = big ? 14 : 11;
            const line = (x0, y0, x1, y1) => { const many = round(hypot(x1 - x0, y1 - y0) / gap); for (let n = 0; n < many; n += 1) list.push([round(x0 + (x1 - x0) * n / many), round(y0 + (y1 - y0) * n / many)]); };
            line(W / 2, H - 1 - d, d, H - 1 - d); line(d, H - 1 - d, d, d); line(d, d, W - 1 - d, d); line(W - 1 - d, d, W - 1 - d, H - 1 - d); line(W - 1 - d, H - 1 - d, W / 2, H - 1 - d);
            return list;
        })();
        S.bulbs.forEach(([x, y], n) => {
            const lit = !unlit && n < S.lit * S.bulbs.length && (mode === 'night' ? n % 4 === 0 : (n + 400 - beat) % 4 < 2), hue = mode === 'jackpot' ? HUES[(n + 400 - beat >> 2) % 4] : HUES[n % 2];
            drawBulb(stage, S, g, x, y, hue, lit);
        });
        if (!bent) return;
        const high = rim + 14, wide = 4;
        target.drawImage(S.frame, 0, high, W, H - high, 0, high, W, H - high);
        target.fillStyle = css(stage, 'gift 40 bg-darker | gift 74 white');
        for (let x = 0; x < W; x += wide) {
            const down = round(bend * exp(-(((x - bendAt) / (W * 0.17)) ** 2)));
            target.fillRect(x, 0, wide, down + 1);
            target.drawImage(S.frame, x, 0, wide, high, x, down, wide, high);
        }
    }

    // ---------- Tokens, stars and other things that fly ----------
    const STAR = 'M12 0C13 4 15 8 17 8.4C20 9 24 9 24 10.4C24 12 19 14 18.4 16C18 18 20 23 18.6 24C17 25 14 20.6 12 20.6C10 20.6 7 25 5.4 24C4 23 6 18 5.6 16C5 14 0 12 0 10.4C0 9 4 9 7 8.4C9 8 11 4 12 0Z';
    function token(r, spin) {
        const n = ((spin % 8) + 8) % 8, thin = [1, 0.84, 0.5, 0.16, 0.16, 0.5, 0.84, 1][n];
        return keep(`token/${r}/${n}`, () => draw(28, 28, r / 13, [0, 0], () => group([14, 14], {size: [thin, 1]}, () => {
            fill(oval(14, 14, 14), 'gold2');
            fill(oval(14, 14, 11.4), 'gold', {part: 'face'});
            if (n < 4) shade('face', -2, -2, 'gold1');
            group([14, 14], {size: [0.5, 0.5], move: [0, 0]}, () => group([0, 0], {move: [2, 2]}, () => fill(STAR, 'gold2')));
        })));
    }
    const starry = (r, hue) => keep(`star/${r}/${hue}`, () => draw(28, 28, r / 13, [-2, -2], () => { fill(STAR, 'ink'); group([12, 12], {size: [0.78, 0.78], move: [0, 0.4]}, () => fill(STAR, hue)); }));
    // A glint of four points
    function glint(stage, g, x, y, arm, color) {
        g.fillStyle = color;
        [x, y] = [round(x), round(y)];
        for (let n = 0; n <= arm; n += 1) { const thick = n < arm * 0.34 ? 1 : 0; for (const [dx, dy, w, h] of [[n, -thick, 1, 1 + 2 * thick], [-n, -thick, 1, 1 + 2 * thick], [-thick, n, 1 + 2 * thick, 1], [-thick, -n, 1 + 2 * thick, 1]]) g.fillRect(x + dx, y + dy, w, h); }
    }
    // Light that shines up through a gap, in seven beams of whole cells
    function drawBeams(stage, S, g, x, y, k, n) {
        if (k <= 0) return;
        for (let beam = 0; beam < 7; beam += 1) {
            const turn = (beam - 3) * 0.3 + sin(n * 0.5 + beam * 2.1) * 0.05, long = S.H * (0.08 + 0.34 * k * k) * (0.7 + 0.3 * sin(beam * 2.4 + n * 0.3)) * cos(turn);
            const paint = part => css(stage, beam % 2 ? 'white | type-electric 46 white' : 'type-electric 60 white | type-electric 84 type-fire', (beam % 2 ? 0.75 : 0.6) * part);
            g.fillStyle = paint(1);
            for (let row = 0; row < long; row += 1) {
                if (row === floor(long * 0.62)) g.fillStyle = paint(0.55); else if (row === floor(long * 0.84)) g.fillStyle = paint(0.25);
                const half = 0.6 + row * (0.03 + 0.05 * k);
                g.fillRect(round(x + row * Math.tan(turn) - half), round(y) - row, max(1, round(2 * half)), 1);
            }
        }
    }
    // A jagged star behind a hard knock
    function knock(stage, S, big, bright = false) {
        return keep(`knock/${big}/${bright}`, () => {
            const R = 100, many = 15, corners = Array.from({length: many * 2}, (_, n) => { const turn = n / many * PI, far = n % 2 ? 62 : 84 + 16 * abs(sin(n * 5.1)); return `${(R + cos(turn) * far * 1.16).toFixed(1)} ${(R + sin(turn) * far).toFixed(1)}`; });
            const path = `M${corners.join('L')}Z`;
            return draw(240, 210, big * min(S.H, S.W * 0.95) / 200, [-20, 0], () => { fill(path, 'ink'); group([R, R], {size: [0.955, 0.95]}, () => fill(path, bright ? 'gold1' : 'gold')); group([R, R], {size: [0.8, 0.8]}, () => fill(path, bright ? 'white' : 'gold1')); });
        });
    }

    // ---------- The course of it ----------
    // `keys`: [time, value, how it gets there]
    function track(stage, t, keys) {
        const at = keys.findIndex(([time]) => time > t);
        if (at < 0) return keys.at(-1)[1];
        if (!at) return keys[0][1];
        const [[t0, from], [t1, to, how = 'inOut']] = [keys[at - 1], keys[at]];
        return from + (to - from) * stage.ease[how]((t - t0) / (t1 - t0));
    }
    // The first of them whose time has not passed
    const during = (t, list) => (list.find(([until]) => t < until) || list.at(-1))[1];
    const [HIT, SINK, AIM, GRAB, HOLD, DROP, GONE, DIVE, FOUND, POP, SPLAT, SLIDE, SLIP, FALL, CATCH, RISE, BURST, SLAM, WORDS, BACK, LAND, DUSK, END] = [170, 920, 1570, 2000, 2330, 3070, 3510, 3800, 4290, 4770, 4970, 5350, 5800, 6180, 6490, 6610, 6880, 7100, 7190, 8030, 8340, 9350, 12300];

    function build(stage) {
        const {W, H, state: S, cell} = stage, box = {x: stage.box.x / cell, y: stage.box.y / cell, w: stage.box.w / cell, h: stage.box.h / cell};
        const s = max(0.5, min(1.1, H / 330, W / 340, box.y / 90)), rim = W < 260 ? 5 : 9;
        Object.assign(S, {W, H, s, rim, box, bodies: [], deep: 0, lit: 0, n: 0, poured: 0, bed: 0, near: [], tokens: [], sparks: [], claw: {tilt: 0, spin: 0, speed: 0}, peek: -215 * s});
        S.floor = H - rim + 2;
        S.rise = min(46, W * 0.08);
        const usual = S.toys.reduce((sum, {image}) => sum + (image.width + image.height) / 4 * 0.84, 0) / S.toys.length;
        S.many = round(min(66, max(17, W * H / 3500)) * min(1, (15.5 / usual) ** 2));
        S.top = H - rim - min(104, H * 0.3);  // About where the pile ends
        const toy = {name: 'bidoof', image: {width: 74 * s, height: 78 * s}, draw: b => posedBidoof(stage, S, b)};
        S.bidoof = {...newBody(stage, S, toy, W * 0.32, -70), r: 35 * s, deep: false, flip: false, lean: 0.08, home: [W * 0.3, W * 0.36]};
        S.gift = stage.canvas(80, 66);
        const g = stage.context(S.gift);
        g.drawImage(stage.art.front, 0, 0);
        g.drawImage(stage.art.lid, 0, 0);
        // Toys that nobody will ever get, in the dark at the bottom
        S.under = stage.canvas(W, 130);
        const u = stage.context(S.under);
        for (let row = 0; row < 3; row += 1) for (let x = (row % 2) * 16; x < W + 20; x += 31) {
            const image = posed(stage, S.toys[floor(stage.random() * S.toys.length)], {a: (stage.random() - 0.5) * 2.4, flip: stage.random() < 0.5});
            drawAt(u, stage.tinted(image, css(stage, 'gift 26 bg-darker | gift 62 type-ghost'), 0.72 - row * 0.08), x, 74 + row * 20 + (floorAt(S, x) - S.floor) * 0.7);
        }
    }

    // The pop-up is the stage of the gifted Pokémon, which is as large as the window allows: its weight presses
    // the pop-up down to the edge, so that the words stay free below it.
    function plan(stage, S) {
        const {rest, rim, box, mon, h, w, cell} = stage, {s} = S;
        const press = max(0, floor(h - box.y - box.h - S.rim * cell - 6)), widest = (w - 2 * S.rim * cell) * 0.95;
        const most = above => { const z = min((rim + press - above) / rest.h, widest / rest.w); return z > 5 ? floor(z * 2) / 2 : floor(z * 4) / 4; };
        let z = most(S.rim * cell + 8);
        const room = (w - rest.w * z) / 2 / cell, aside = room > 58 * s;  // The claw gets out of its way, or looks from above.
        if (!aside) z = max(2, most(62 * s * cell));
        const line = max(2, round(40 / z)), own = stage.smooth(mon.image, 2), edge = 2 * line, giant = stage.canvas(own.width + 2 * edge, own.height + 2 * edge), g = stage.context(giant);
        for (const [color, r] of [[TONES.ink, edge], ['white', line]]) { const flat = stage.tinted(own, css(stage, color)); for (let n = 0; n < 24; n += 1) g.drawImage(flat, edge + round(cos(n / 12 * PI) * r), edge + round(sin(n / 12 * PI) * r)); }
        g.drawImage(own, edge, edge);
        Object.assign(S, {press, great: {z, edge: edge / 4, giant, shape: stage.tinted(giant, css(stage, 'gift 62 type-ghost 80 black | gift 74 type-ghost')), aside, x: aside ? max(room * 0.5, 46 * s) : S.W / 2, y: aside ? 6 * s : -20 * s}});
    }

    function advance(stage, S, pushers) {
        S.n += 1;
        S.lit = min(1, S.lit + 0.045);
        if (S.n > 5 && S.poured < S.many) for (let n = 0; n < (S.opened ? 4 : 1 + S.n % 2) && S.poured < S.many; n += 1) {
            if (S.poured === round(S.many * 0.75)) S.bodies.push(S.bidoof);
            S.bodies.push(newBody(stage, S, S.toys[S.poured % S.toys.length], S.W * (0.1 + 0.8 * stage.random()), -30 - 40 * stage.random()));
            S.poured += 1;
        }
        if (S.n > 14) S.bed = min(1, S.bed + 0.05);
        if (!S.frozen) settle(S, pushers);
    }
    const drawUnder = (stage, S, g) => g.drawImage(S.under, 0, round(S.H + 20 - 130 * stage.ease.out(S.bed)));

    function drawBubble(stage, S, g, at, size) {
        const r = max(2, round(8 * S.s * size));
        drawAt(g, keep(`bubble/${r}`, () => draw(24, 24, r / 8, [0, 0], () => { fill(oval(12, 12, 11.4), 'ink'); fill(oval(12, 12, 9.4), 'moon', {part: 'bubble'}); shade('bubble', 3, 3, 'moon2'); fill(oval(8.6, 8.4, 2.4, 2), 'white'); })), at.x - 8 * S.s - r, at.y - 8 * S.s + r * 0.2);
    }
    const drawNight = (stage, S, g, night) => { g.fillStyle = css(stage, 'gift 16 bg-darker | gift-glow 30 white', night * (stage.light ? 0.4 : 0.42)); g.fillRect(-20, -20, S.W + 40, S.H + 40); };
    // The place at the end. `dim`: only the claw is in the light. `night` goes from 0 to 1: then everybody sleeps.
    function drawEnd(stage, S, g, {night = 0, dim = 0, halo = 1, ahead = false, eye, x = S.W / 2, y = restY(S), tilt = 0, open = 0.5, bidoof}) {
        const parts = clawParts(stage, S, {x, y, tilt, left: open, eye});
        const claw = () => { drawCable(stage, S, g, x + sin(tilt) * (max(30, y) + 40), 0, x, y - 12 * S.s); parts.behind(g); parts.before(g); };
        drawHalo(stage, S, g, S.W / 2, y + 60 * S.s, halo);
        drawUnder(stage, S, g);
        if (!dim && !ahead) claw();
        drawPile(stage, S, g, true);
        if (bidoof) drawAt(g, posedBidoof(stage, S, bidoof), bidoof.x, bidoof.y);
        if (bidoof?.bubble) drawBubble(stage, S, g, bidoof, bidoof.bubble);  // Fast asleep
        drawPile(stage, S, g, false);
        if (bidoof?.coin) drawCoin(stage, S, g, bidoof, bidoof.coin);
        if (dim) { g.fillStyle = css(stage, DARK, (stage.light ? 0.6 : 0.62) * dim); g.fillRect(-20, -20, S.W + 40, S.H + 40); claw(); }
        if (ahead) claw();
        if (night) drawNight(stage, S, g, night);
    }
    const DARK = 'gift 10 bg-darker | gift 62 white';
    // One token of the jackpot stays with him, on his head. `up`: how far above it is.
    const drawCoin = (stage, S, g, {x, y}, {up = 0, spin = 0}) => drawAt(g, token(max(5, round(8 * S.s)), spin), x + 7 * S.s, y - 47 * S.s - up);
    const tight = S => S.box.x < S.rim + 8;  // The tube would be in front of the pop-up.
    const restY = S => S.box.y - 100 * S.s;
    // Bidoof sits among the toys where he slid down, and they make room for him.
    const napping = S => ({x: S.W * 0.47, y: S.floor - 32 * S.s, a: 0.12, eyes: 'shut', bubble: 1, coin: {}});
    const makeRoom = S => { const {x, y} = napping(S); return [{x, y: y + 12 * S.s, r: 22 * S.s, all: true}, {x, y: y - 12 * S.s, r: 31 * S.s, all: true}]; };

    // ---------- They sleep on ----------
    // Everything here has its own pace, and starts from the still picture. `S.sleep` holds who does what until when.
    const BREATH = 3900;  // Bidoof's, in ms. His bubble shrinks when he breathes in.
    const wave = (t, long, from = 0) => sin((t / long + from) * 2 * PI);
    function goToSleep(S) {
        for (const b of S.bodies) Object.assign(b, {up: 0, tall: 0, blink: 0, squash: 0});
        S.sleep = {bubble: 0, pop: 6, popped: -1e9, nod: 6200, wake: -1e9, twitch: 9000, side: 1, stir: 4500, who: null, last: [], tube: 12000, piece: 11, glint: 7600};
    }

    // How far its eye opens when something wakes the claw, and where it looks: at Bidoof, and then its lid gets heavy.
    const sleepy = since => (since < 0 || since > 4400 ? {mood: 'asleep'} : during(since, [
        [170, {lid: 0.8, look: [0, 0.8]}], [420, {lid: 0.7, look: [0, 0.6]}], [1100, {lid: 0.5, look: [0, 0.4]}], [1350, {lid: 0.5, look: [-0.25, 0.7]}], [2500, {lid: 0.5, look: [-0.25, 1]}],
        [2670, {mood: 'asleep'}], [3500, {lid: 0.6, look: [-0.25, 1]}], [4230, {lid: 0.7, look: [0, 0.8]}], [4400, {lid: 0.8, look: [0, 0.8]}],
    ]));

    // Now and then one of the toys stirs. The others stay where they are, so the pile never moves away.
    function stir(stage, S, t) {
        const {sleep: z, bodies, box} = S, {random, span, ease} = stage, home = napping(S);
        if (!z.who) {
            if (t < z.stir) return;
            const seen = b => (b.y - b.r * 0.4 > box.y + box.h || abs(b.x - box.x - box.w / 2) > box.w / 2 + b.r) && b.y < S.floor - 24 && b.x > S.rim + 26 && b.x < S.W - S.rim - 26 && abs(b.x - home.x) > 62 * S.s && !z.last.includes(b);
            const free = b => !bodies.some(other => other !== b && other.y < b.y - b.r * 0.5 && abs(other.x - b.x) < b.r + other.r * 0.4 && b.y - other.y < b.r + other.r);
            const kind = ['turn', 'look', 'slip', 'turn', 'slip', 'look'][floor(random() * 6)], able = bodies.filter(b => seen(b) && (kind === 'look' ? !b.deep : free(b)));
            z.stir = t + 7000 + random() * 5000;
            if (!able.length) return;
            const b = able[floor(random() * able.length)], way = sign(S.W / 2 - b.x) * (random() < 0.7 ? 1 : -1);
            z.who = {b, kind, from: t, a: b.a, to: (b.a > 0 ? -1 : 1) * (0.25 + random() * 0.45), x: b.x, y: b.y, way, bumped: null};
            z.last = [...z.last, b].slice(-5);
            return;
        }
        const {b, kind, from, a, to, x, way} = z.who, since = t - from;
        if (kind === 'turn') {  // Rolls over to its other side
            b.squash = since < 420 ? 0.5 * sin(span(since, 0, 420) * PI) : since > 1500 ? 0.55 * sin(span(since, 1500, 2000) * PI) : 0;
            const k = ease.inOut(span(since, 420, 1500));
            Object.assign(b, {a: a + (to - a) * k, hop: round(sin(k * PI) * 5)});
            if (since > 2100) z.who = null;
        } else if (kind === 'look') {  // Wakes up, looks around, and is gone again
            b.shut = since < 160 || (since > 1500 && since < 1680) || since > 3300;
            b.a = a + 0.22 * way * (ease.inOut(span(since, 500, 1000)) - 2 * ease.inOut(span(since, 1700, 2300)) + ease.inOut(span(since, 3300, 4100)));
            if (since > 4200) { Object.assign(b, {a, shut: true}); z.who = null; }
        } else {  // Slips down a little
            if (since < 200) { [b.vx, b.vy, b.va] = [way * 1.7, -2.1, way * 0.03]; return; }
            b.vy = min(4, b.vy + 0.42);
            b.x += b.vx; b.y += b.vy;
            let touch = false;
            for (const other of [...bodies, ...makeRoom(S)]) {
                if (other === b) continue;
                const dx = b.x - other.x, dy = b.y - other.y, far = hypot(dx, dy) || 1, deep = (b.r + other.r) * 0.84 - far;
                if (deep <= 0) continue;
                b.x += dx / far * min(deep, 2); b.y += dy / far * min(deep, 2);
                const into = b.vx * dx / far + b.vy * dy / far;
                if (into < 0) { b.vx -= dx / far * into; b.vy -= dy / far * into; if (into < -1.4 && other.toy && !z.who.bumped) z.who.bumped = {other, at: since}; }
                touch = true;
            }
            b.y = min(b.y, floorAt(S, b.x) - b.r);
            b.x = min(S.W - S.rim - b.r, max(S.rim + b.r, b.x));
            if (touch) { b.vx *= 0.8; b.vy *= 0.8; }
            b.va = (b.va + b.vx / b.r * 0.12 - (b.a - to * 0.6) * 0.03) * 0.84;
            b.a += b.va;
            const bump = z.who.bumped;  // Whoever it falls on opens the eyes for a moment.
            if (bump) { const gone = since - bump.at; bump.other.shut = !(gone > 80 && gone < 1500); bump.other.squash = gone < 330 ? 0.5 * sin(span(gone, 0, 330) * PI) : 0; }
            if (since > 3400 || (since > 2400 && abs(b.x - x) > 30)) { Object.assign(b, {vx: 0, vy: 0, va: 0}); if (!bump || since > bump.at + 1600) { if (bump) Object.assign(bump.other, {shut: true, squash: 0}); z.who = null; } }
        }
    }

    // One picture of the place at the end, `t` ms after the show. At 0 it is the still picture.
    function drawSleep(stage, S, g, t) {
        const {W, H, s, sleep: z} = S, {span, ease, random} = stage, soft = ease.inOut(span(t, 0, 4500)), home = napping(S);
        g.drawImage(keep('place', () => {  // What never moves
            const place = stage.canvas(W, H), q = stage.context(place);
            drawRoom(stage, S, q);
            drawHalo(stage, S, q, W / 2, restY(S) + 60 * s, 1);
            drawUnder(stage, S, q);
            return place;
        }), 0, 0);

        // The claw nods off to one side, starts, and opens its eye a crack. Its fingers twitch in a dream.
        if (t > z.nod + 9000) z.nod = t + 7000 + random() * 8000;
        const nods = t - z.nod, droop = nods < 0 ? 0 : nods < 5200 ? ease.inOut(span(nods, 0, 5200)) : 1 - 1.25 * ease.out(span(nods, 5200, 5450)) + 0.25 * ease.inOut(span(nods, 5450, 6200));
        if (nods >= 5250 && nods < 5340) z.wake = t;
        if (t > z.twitch + 1200) { z.twitch = t + 6000 + random() * 7000; z.side = random() < 0.5 ? -1 : 1; }
        const dream = [0, 0.1, 0.05, 0, 0.15, 0.05, 0.1, 0, 0][max(0, floor((t - z.twitch) / 130))] || 0;
        const claw = clawParts(stage, S, {x: W / 2, y: restY(S) + round(soft * 1.6 * s * wave(t, 5700)) + round(droop * 5 * s), tilt: droop * 0.05, fine: 0.01, left: 0.5 - (z.side < 0 ? dream : 0), right: 0.5 - (z.side > 0 ? dream : 0), eye: sleepy(t - z.wake)});
        const [, top] = claw.place(0, -12);
        if (top > 0) { const long = ceil(top) + 20; g.drawImage(keep(`cable/${long >> 4}`, () => { const c = stage.canvas(24, ((long >> 4) + 1) * 16); drawCable(stage, S, stage.context(c), 12, 0, 12, c.height); return c; }), round(W / 2) - 12, round(top) - ((long >> 4) + 1) * 16); }
        claw.behind(g);
        claw.before(g);

        // A wave goes through the pile. The higher they lie, the more it lifts them.
        stir(stage, S, t);
        S.bodies.forEach((b, n) => {
            const high = max(0, S.floor - b.y) / (S.floor - S.top);
            b.up = round(soft * 3.4 * high * (0.5 + 0.35 * wave(t, 6100, -b.x / W * 1.3) + 0.15 * wave(t, 9700, b.x / W))) + (b.hop || 0);
            b.tall = round(soft * (0.9 + 0.9 * wave(t, 3700 + n * 617 % 1500, n * 0.37)));
        });
        drawPile(stage, S, g, true);

        // Bidoof and his bubble: it grows with every breath, until it bursts. He smacks his lips, and starts a new one.
        const breaths = t / BREATH, age = breaths - z.bubble, popped = t - z.popped;
        if (age >= z.pop) Object.assign(z, {popped: t, wake: t + 700 > z.wake + 9000 ? t + 700 : z.wake, bubble: floor(breaths) + 0.5, pop: floor(random() * 3) + 4.5});
        const high = 1 + 0.24 * max(0, age), size = age < 0 ? 0 : high * (0.75 + 0.25 * cos(breaths * 2 * PI)) * (z.popped > 0 ? ease.out(span(age, 0, 1.5)) : 1);
        const chew = popped > 750 && popped < 2400 && floor((popped - 750) / 240) % 2 === 0 ? 1 : 0, breath = round(3 * s * (0.5 - 0.5 * cos(breaths * 2 * PI))), start = popped < 420 ? round(4 * s * sin(span(popped, 0, 420) * PI)) : 0;
        const bidoof = posedBidoof(stage, S, {...home, chew});
        g.drawImage(bidoof, round(home.x - bidoof.width / 2), round(home.y - bidoof.height / 2) - breath - start, bidoof.width, bidoof.height + breath);
        const head = {x: home.x, y: home.y - breath - start};
        if (size > 0.12) drawBubble(stage, S, g, head, size + (age > z.pop - 0.35 && floor(t / 170) % 2 ? 0.12 : 0));
        drawPile(stage, S, g, false);
        drawCoin(stage, S, g, head, {});
        drawNight(stage, S, g, 1);
        if (popped > 0 && popped < 420) {  // It is gone, and its drops fly.
            const k = popped / 420, r = (15 + 16 * ease.out(k)) * s;
            g.fillStyle = css(stage, stage.light ? 'type-ice 80 type-water' : 'type-ice 60 white');
            for (let drop = 0; drop < 12; drop += 1) { const turn = drop / 12 * 2 * PI + 0.2, wide = k < 0.3 ? 4 : k < 0.65 ? 3 : 2; g.fillRect(round(head.x - 24 * s + cos(turn) * r * (1 + drop % 2 * 0.25)), round(head.y - 5 * s + sin(turn) * r + k * k * 14), wide, wide); }
        }

        // Dust in the light, and a glint on his coin
        const [cx, cy, R] = [W / 2, restY(S) + 60 * s, 186 * s];
        for (let n = 0; n < 22; n += 1) {
            const own = n * 0.618 % 1, x = cx + (own * 2 - 1) * R + 9 * wave(t, 7000 + n * 531, own), y = cy + R - ((n * 0.377 % 1) * 2 * R + t / 1000 * (2.2 + n % 5 * 0.7)) % (2 * R), far = hypot(x - cx, y - cy) / R;
            const light = soft * min(1, (1 - far) * 4) * (0.65 + 0.35 * wave(t, 4100 + n * 377, own));
            if (light < 0.1 || y < S.rim + 8) continue;
            g.fillStyle = css(stage, 'type-electric 34 white | type-electric 70 type-fire', round(light * 4) / 4 * 0.7);
            g.fillRect(round(x), round(y), n % 3 ? 2 : 1, n % 3 ? 2 : 1);
        }
        if (t > z.glint + 700) z.glint = t + 6000 + random() * 6000;
        if (t > z.glint) glint(stage, g, head.x + 4 * s, head.y - 51 * s, round(sin(span(t, z.glint, z.glint + 700) * PI) * 8 * s), css(stage, 'white'));

        // The bulbs go around, and a tube glimmers.
        if (t > z.tube + 3000) Object.assign(z, {tube: t + 9000 + random() * 9000, piece: floor(random() * 1e4)});
        drawQuietFrame(stage, S, g, {beat: floor(t / 1300), half: t % 1300 > 1140, piece: z.piece % (S.pieces?.length || 1), glow: [0.2, 0.3, 0.5, 0.3, 0.2, 0.5, 0.8, 0.8, 0.55, 0.8, 0.8, 0.8, 0.55, 0.3, 0.3, 0.15][floor((t - z.tube) / 185)]});
    }

    GiftShow.add('claw', {
        title: 'Claw machine',
        get cell() { return innerWidth > 1700 ? 3 : 2; },
        async load(stage) {
            known = {};
            kept.clear();
            for (const [name, spec] of Object.entries(TONES)) tone[name] = packed(rgb(stage, spec));
            stage.state.toys = await loadToys(stage);
            build(stage);
            stage.set(stage.dom.popUp, {overflow: 'hidden'});
        },
        // The machine is switched on and filled. Then the claw cannot wait: it drums on the pop-up with
        // three fingers, looks over its edge, at the present, along the code and at the player, and drums again.
        wait(stage, t) {
            const {state: S, back, front, W} = stage, {s} = S;
            S.deep = min(1, S.deep + (S.deep < 0.7 ? 0.09 : 0.04));
            for (const b of S.bodies) if (b.quiet > 20) {
                const lot = stage.random();
                if (lot < 0.012) b.blink = 4; else if (lot < 0.016) b.flip = !b.flip; else if (lot < 0.02) Object.assign(b, {vy: -9, quiet: 0});
            }
            advance(stage, S);
            drawRoom(stage, S, back);
            const since = t - 1400, u = since % 7600, first = since < 7600, [above, edge, low] = [-215 * s, S.box.y - 196 * s, restY(S) + 3 * s];
            if (since > 0) {
                S.peek = track(stage, u, [[0, first ? above : low], [300, edge, 'back'], [2560, edge], [2700, edge - 12 * s, 'out'], [3040, low, 'back'], [7400, low], [7600, low + 5 * s]]);
                S.low = S.peek > S.box.y - 160 * s;
                const beat = S.n % 14, drums = u > 340 && u < 2560, up = finger => drums && beat >= finger * 3 && beat < finger * 3 + 2;
                const tap = u > 3700 && S.n % 22 < 2 ? 0.12 : 0;
                S.grip = S.low ? track(stage, u, [[2700, 0.2], [3000, 0.6, 'out'], [3200, 0.5]]) : -0.1;
                const eye = during(u, [[2900, {pupil: 0.8, look: [0, 1]}], [3900, {pupil: 0.8, look: [0, 1]}], [4900, {pupil: 0.8, look: [-0.8 + 1.6 * stage.span(u, 3900, 4800), 0.9]}], [5080, {mood: 'asleep'}], [5900, {look: [0, 0]}], [6020, {mood: 'asleep'}], [6700, {lid: 0.3, look: [-0.9, 0.7]}], [7600, {lid: 0.3, look: [0, 1]}]]);
                const parts = clawParts(stage, S, {x: W / 2, y: S.peek, left: S.grip + (up(0) ? 0.35 : 0), right: S.grip + (up(2) ? 0.35 : 0) + tap, lift: up(1) ? 14 : 0, eye});
                if (S.low) drawHalo(stage, S, back, W / 2, S.peek + 60 * s, 0.9 * stage.ease.out(stage.span(u, 2800, 3200)));
                drawUnder(stage, S, back);
                drawCable(stage, S, back, W / 2, 0, W / 2, S.peek - 12 * s);
                parts.behind(back);
                parts.before(back);
            } else drawUnder(stage, S, back);
            drawPile(stage, S, back, true);
            drawPile(stage, S, back, false);
            drawFrame(stage, S, tight(S) ? back : front, {beat: floor(S.n / 4)});
            prepareRays(stage, S, min(5, S.n));
        },
        open(stage, t, n) {
            const {state: S, back, front, W, H, cell, ease, span, lerp, present, rest, mon, art, box, random} = stage, {s, claw, bidoof} = S;
            S.sharp ||= stage.layer(true, 1);
            S.opened = true;
            const sharp = S.sharp, hover = max(4, S.top - 190 * s), high = max(4, hover - 22 * s), giftX = W * 0.62, near = t0 => t >= t0 && t - 1000 / 24 < t0;
            if (n < 7) prepareRays(stage, S, n); else if (n < 13) prepareRays(stage, S, n, true);
            if (n === 14) plan(stage, S);
            const {great, press} = S, cheer = t - BURST;
            S.ends = t >= DUSK + 700;
            S.deep = !S.ends ? min(1, S.deep + (S.deep < 0.7 ? 0.09 : 0.04)) : 1 - ease.inOut(span(t, DUSK + 700, END - 200));

            // ---- The claw ----
            const goesX = track(stage, t, [[0, W / 2], [1040, W / 2], [1340, W * 0.66], [AIM, bidoof.x], [DROP + 80, W * 0.33], [GONE, giftX], [POP, giftX], [SPLAT + 100, W / 2], ...(great ? [[BURST + 40, W / 2], [BURST + 280, great.x, 'back'], [BACK + 60, great.x], [LAND + 40, W / 2]] : [])]);
            if (t < AIM + 180) S.grabs = bidoof.y - 142 * s;
            const digs = t > DIVE + 60 && t < FOUND ? sin(t / 32) : 0;
            const heave = track(stage, t, [[FOUND + 60, 0], [FOUND + 160, 15, 'out'], [FOUND + 220, 7], [FOUND + 320, 24, 'out'], [FOUND + 370, 15], [POP - 20, 40, 'in'], [POP + 50, -14, 'out'], [POP + 160, 10], [POP + 280, -5], [POP + 420, 0]]);
            const y = track(stage, t, [[0, S.peek], [85, min(S.peek, S.box.y - 236 * s), 'out'], [HIT, S.box.y - 188 * s, 'in'], [HIT + 90, S.box.y - 208 * s, 'out'], [780, hover, 'back'], [AIM - 40, hover], [AIM + 180, hover - 18 * s, 'out'], [GRAB - 60, S.grabs, 'in3'], [GRAB + 60, S.grabs + 4 * s], [HOLD, high, 'back'],
                [DROP + 130, high], [GONE, -230 * s, 'in'], [DIVE - 80, -230 * s], [DIVE + 40, S.top - 70 * s, 'in'], [FOUND, S.top - 58 * s], [POP, S.top - 60 * s], [POP + 125, -70 * s, 'out'], [SPLAT + 330, high, 'back'], [CATCH + 60, high], [CATCH + 330, restY(S), 'back'],
                ...(great ? [[BURST + 40, restY(S)], [BURST + 280, great.y, 'back'], [BACK + 60, great.y], [LAND + 40, restY(S)]] : [])]) - max(0, heave) * 0.7;
            const grip = track(stage, t, [[0, S.grip ?? -0.32], [85, 0.1], [HIT, -0.32], [HIT + 200, -0.32], [840, 0.05], [AIM, 0.08], [AIM + 180, 0.62, 'out'], [GRAB - 50, 0.62], [GRAB + 60, -0.34, 'out'], [DROP, -0.34], [DROP + 80, 0.6, 'out'], [GONE, 0.3], [DIVE, 0.5], [FOUND, 0], [POP, -0.1], [SPLAT, 0.04], [CATCH, 0.04], [CATCH + 260, 0.5, 'back'], [BURST, 0.5], [BURST + 200, 1.2, 'out'], [BURST + 480, 1], [BACK, 1], [LAND + 40, 0.5]]) + (t > BURST + 560 && t < BACK ? sin((t - BURST - 560) / 66) * 0.2 : 0);  // It waves with both.
            const droop = t > SPLAT && t < CATCH ? track(stage, t, [[SPLAT, 0], [SLIP - 60, 0], [SLIP + 60, 0.12, 'out'], [FALL - 40, 0.2], [FALL + 60, 0.42, 'out'], [CATCH, 0.4]]) : 0;
            const speed = goesX - (claw.x ?? goesX);
            claw.spin = (claw.spin - claw.tilt * 0.14 + (speed - claw.speed) / 190) * 0.86;
            Object.assign(claw, {x: goesX, speed, tilt: stage.clamp(claw.tilt + claw.spin, -0.24, 0.24)});
            const tilt = t > DIVE && t < POP ? digs * 0.12 : t > BURST ? claw.tilt * (1 - span(t, LAND - 200, LAND + 40)) : t > CATCH ? 0 : claw.tilt;
            const x = goesX - sin(tilt) * (max(30, y) + 40) + digs * 9 * s;
            const giftUp = t < SINK ? -1 + 2 * span(t, 500, SINK) : 1;
            const eye = during(t, [
                [HIT + 380, {pupil: 0, look: [0.2, 0.6]}], [SINK, {pupil: 0.5, look: [0.6, giftUp]}], [SINK + 90, {pupil: 0, look: [0.6, 1]}], [SINK + 170, {mood: 'asleep'}], [SINK + 330, {look: [0, 0]}], [AIM - 330, {lid: 0.2, look: [0.9, 0.8]}], [AIM - 60, {lid: 0.2, look: [-0.9, 0.8]}], [AIM + 160, {pupil: 1.1, look: [0, 0.9]}], [GRAB + 60, {lid: 0.36, slant: 1, look: [0, 0.9]}],
                [HOLD + 260, {mood: 'happy'}], [HOLD + 380, {pupil: 1, look: [0, 1]}], [HOLD + 500, {pupil: 0, look: [0, 1]}], [DROP + 60, {lid: 0.5, look: [0, 1], pupil: 0.6}], [GONE, {lid: 0.4, slant: 1, look: [0.6, 0.6]}], [FOUND, {lid: 0.36, slant: 1, look: [digs * 0.7, 0.8]}], [FOUND + 90, {pupil: 0, look: [0, 0.4]}], [POP, {mood: 'strain'}],
                [SPLAT + 420, {mood: 'happy'}], [SLIP, {pupil: 1, look: [0.5, 0.8]}], [FALL, {pupil: 0.4, look: [0.5, 0.9]}], [CATCH + 90, {pupil: 0, look: [0.2, 1]}], [BURST + 40, {pupil: 0.9, look: [0, 1]}], [BURST + 440, {pupil: 0, look: great?.aside ? [1, 0.2] : [0, 1]}], [BACK - 330, {mood: 'stars', look: great?.aside ? [1, 0.2] : [0, 1]}], [DUSK - 80, {mood: 'happy'}], [DUSK + 420, {pupil: 0.9, look: [-0.1, 1]}], [DUSK + 520, {lid: 0.5, look: [-0.1, 1], pupil: 0.8}], [DUSK + 950, {lid: 0.12, look: [-0.1, 1], pupil: 0.8}],
                // It fights its sleep, starts up once, and gives in.
                [DUSK + 1350, {lid: 0.45, look: [0, 0.5], pupil: 0.7}], [DUSK + 1800, {lid: 0.74, look: [0, 0.8], pupil: 0.7}], [DUSK + 1980, {pupil: 0.1, look: [0, 0]}], [DUSK + 2150, {lid: 0.35, look: [0, 0.4], pupil: 0.6}], [DUSK + 2400, {lid: 0.7, look: [0, 0.8], pupil: 0.7}], [END + 100, {mood: 'asleep'}],
            ]);
            const parts = clawParts(stage, S, {x, y, tilt, left: grip, right: grip + droop, eye});

            // ---- The pile ----
            const pushers = [];
            if (t > AIM + 180 && t < HOLD) pushers.push({x, y: y + 150 * s, r: 30 * s});
            if (t > DIVE && t < FOUND + 100) for (const [side, down, r] of [[0, 60, 46], [-62, 120, 26], [62, 120, 26]]) pushers.push({x: x + side * s, y: y + down * s, r: r * s});
            const throwUp = (center, reach, strong) => { for (const b of S.bodies) { const close = b === bidoof ? 0 : 1 - abs(b.x - center) / reach; if (close > 0) Object.assign(b, {vy: b.vy - strong * close * (0.7 + 0.6 * random()), vx: b.vx + sign(b.x - center) * strong * 0.25 * close, va: b.va + (random() - 0.5) * 0.5 * close, quiet: 0}); } };
            if (near(SINK)) throwUp(giftX, 110, 13);
            if (near(GRAB)) { bidoof.held = true; S.bodies = S.bodies.filter(b => b !== bidoof); throwUp(bidoof.x, 80, 7); }
            if (near(DROP + 60)) { bidoof.held = false; const [bx, by] = parts.place(0, 142); Object.assign(bidoof, {x: bx, y: by, vx: 0, vy: 5, a: 0, va: 0, quiet: 0, home: null}); S.bodies.push(bidoof); }
            if (bidoof.squash > 0.5 && !S.squashed && t > DROP) { S.squashed = true; throwUp(bidoof.x, 190, 14); }
            if (t > GONE) bidoof.eyes = t < DIVE + 30 ? 'up' : 'wide';
            if (near(DIVE + 40)) throwUp(giftX, 220, 17);
            if (t > DIVE + 80 && t < FOUND && n % 2) for (const b of S.bodies.filter(b => abs(b.x - x) < 90 * s && b !== bidoof).slice(n % 5, n % 5 + 2)) Object.assign(b, {vy: -15 - 11 * random(), vx: (random() - 0.5) * 16, va: (random() - 0.5) * 0.9, quiet: 0});
            if (t > DIVE + 160 && t < POP) for (const b of S.bodies) if (!b.deep && b !== bidoof && b.y > y + 100 * s && abs(b.x - x) < 210 * s && abs(b.x - x) > 20) Object.assign(b, {vx: b.vx + sign(x - b.x) * 2.6, quiet: 0});  // They close over it.
            if (near(POP)) {
                S.launch = {x: bidoof.x, y: bidoof.y};
                S.bodies = S.bodies.filter(b => b !== bidoof);
                for (const b of S.bodies) Object.assign(b, {vx: (b.x - giftX) * 0.03 + (random() - 0.5) * 12, vy: -12 - 17 * random(), va: (random() - 0.5) * 0.9, quiet: 0});
                for (let k = 0; k < 6; k += 1) S.near.push({toy: S.toys[(k * 3 + 1) % S.toys.length], x: giftX, y: S.top, turn: random() * 6, side: [-1.2, 1.1, -0.7, 0.8, -1.5, 1.6][k], up: [-0.5, -0.9, -1.2, -0.3, 0.1, 0.2][k], born: t + k * 25});
            }
            if (t > FOUND && t < POP) for (const b of S.bodies) if (!b.deep && b.y < y + 100 * s && abs(b.x - x) < 70 * s) Object.assign(b, {vx: b.vx + sign(b.x - x) * 2.4, quiet: 0});  // Nothing in front of its eye
            if (bidoof.held) for (const b of S.bodies) if (b.y < y + 170 * s && abs(b.x - x) < 100 * s) Object.assign(b, {vx: b.vx + sign(b.x - x) * 2, quiet: 0});
            for (const pull of [FOUND + 90, FOUND + 250, POP - 90]) if (near(pull)) throwUp(x, 150 * s, 8);
            if (near(FALL + 60)) throwUp(W / 2, W * 0.8, 17);
            if (near(BURST + 220)) { throwUp(W / 2, W * 0.8, 15); for (const b of S.bodies) b.vx += sign(b.x - W / 2) * max(0, 1 - abs(b.x - W / 2) / (W * 0.3)) * 9; }  // The pop-up comes down among them.
            if (t > BURST + 420 && t < BACK - 100) for (const b of S.bodies) { const beat = (t - BURST - 420 - b.x / W * 380) % 430; if (beat >= 0 && beat < 1000 / 24 && b.touch | b.quiet > 3) Object.assign(b, {vy: -11, quiet: 0}); }
            // They cheer on for a while, lower and lower, and nod off from the left to the right.
            if (t > LAND + 80 && t < DUSK + 350) for (const b of S.bodies) { const beat = (t - LAND - 80 - b.x / W * 420) % 480; if (beat >= 0 && beat < 1000 / 24 && b.touch | b.quiet > 3) Object.assign(b, {vy: lerp(-7, -3, span(t, LAND, DUSK + 350)), quiet: 0}); }
            for (const b of S.bodies) if (!b.shut && t > DUSK + 850 + b.x / W * 1250 + (b.r * 97 % 1) * 180) Object.assign(b, {shut: true, lean: b.lean * 2.2});
            if (t > BACK) for (const b of S.bodies) { b.vy = max(b.vy, -7); b.quiet = min(b.quiet, 8); if (!b.touch) b.vy += t < LAND ? 1.1 : 2.2; if (t > END - 360) b.vx *= 0.75; }  // Everybody comes down now.
            if (t > END - 150 && !S.frozen) { S.frozen = true; for (const b of S.bodies) Object.assign(b, {squash: 0, blink: 0, vx: 0, vy: 0}); }  // Nobody moves any more.
            if (near(RISE)) throwUp(napping(S).x, 95 * s, 12);
            if (t >= RISE) pushers.push(...makeRoom(S));
            S.calmer = t > BURST + 420 && t < END - 400;
            advance(stage, S, pushers);
            if (t > DUSK + 600) S.lit = t > END - 900 ? span(t, END - 900, END - 250) : 1 - span(t, DUSK + 600, END - 950);  // The lights go out one after the other.

            // ---- The page hangs on the cable, and everything shakes ----
            const shake = track(stage, t, [[HIT, 0], [HIT + 30, 6], [430, 0], [GRAB - 80, 0], [GRAB - 40, 3], [GRAB + 100, 0], [DIVE + 20, 0], [DIVE + 50, 8], [DIVE + 280, 1], [FOUND, 1], [POP, 5], [POP + 40, 9], [POP + 180, 2], [SPLAT, 2], [SPLAT + 40, 9], [SPLAT + 260, 0], [CATCH, 0], [CATCH + 40, 5], [CATCH + 260, 0], [CATCH + 280, 1], [BURST, 3], [BURST + 40, 5], [SLAM - 40, 3], [SLAM, 10], [SLAM + 230, 0], [SLAM + 710, 0], [SLAM + 750, 4], [SLAM + 850, 0]]);
            const [sx, sy] = [round(sin(n * 2.4) * shake), round(cos(n * 3.1) * shake)];
            Object.assign(S, {bendX: sx * cell, bendY: (heave * 1.5 + sy) * cell, bendTurn: (heave * 0.06).toFixed(2), bendTall: heave * -0.0025});
            const gone = t < FALL ? track(stage, t, [[HIT, 0], [560, 1, 'in']]) : 1 - track(stage, t, [[FALL + 40, 0], [CATCH - 60, 1, 'back']]);
            const knocked = track(stage, t, [[CATCH, 0], [CATCH + 50, 12], [CATCH + 160, -5], [CATCH + 260, 0]]);
            // The gifted Pokémon's weight presses the pop-up down. It springs back when the Pokémon jumps off.
            const pressed = great ? track(stage, t, [[SLAM - 90, 0], [SLAM, 1.025, 'in'], [SLAM + 70, 0.975], [SLAM + 150, 1], [SLAM + 710, 1], [SLAM + 750, 1.02], [SLAM + 850, 1], [BACK + 60, 1], [BACK + 220, -0.07], [LAND - 40, 0]]) : 0, shift = round(pressed * press);
            const still = t > WORDS ? 0 : 1;  // Nobody can read words that shake.
            stage.set(stage.dom.box, {transform: `translate(${sx * cell * still}px, ${round(gone * (stage.h - box.y + 20) + sy * cell * still + knocked + shift)}px) rotate(${(gone * (t < 1000 ? 24 : -8)).toFixed(2)}deg)`});

            back.translate(sx, sy); front.translate(sx, sy);
            drawRoom(stage, S, back);
            const world = t >= HIT && t < CATCH ? front : back, shine = 1 - ease.inOut(span(t, DUSK, DUSK + 1700)), jackpot = t >= BURST && shine > 0, joke = t >= HOLD - 60 && t < HOLD + 500;
            const middle = great ? lerp((stage.rim + shift - rest.h * great.z / 2) / cell, stage.rim / cell, span(t, BACK, LAND)) : 0;  // Of the giant
            if (jackpot) {
                back.globalAlpha = shine;
                drawAt(back, prepareRays(stage, S, floor(n / 2), true), W / 2, middle);
                drawAt(back, keep('light', () => rings(stage, 'type-electric 24 white', stage.light ? 0.5 : 0.24)), W / 2, middle, ...[0, 0].map(() => rest.h * great.z / cell * 1.75 * ease.out(span(t, BURST, BURST + 200)) * (1 - 0.7 * span(t, BACK, LAND)) + 6 * sin(t / 90)));
                back.globalAlpha = 1;
            }
            if (joke) { const rays = prepareRays(stage, S, floor(n / 2)), [bx, by] = parts.place(0, 142); drawAt(back, rays, bx, by); }

            if (t >= CATCH) {
                // Bidoof comes up where he slid down, looks up at the present, goes under with the pop-up, and comes up with it for his applause.
                const up = span(t, RISE, RISE + 260), at = napping(S), awake = t < DUSK + 2150, proud = t > BACK;
                const hops = proud ? abs(sin(span(t, BACK + 230, BACK + 530) * PI)) * 10 * s : 0, coin = t > LAND + 10 ? {up: (1 - ease.in(span(t, LAND + 10, LAND + 170))) * 60 * s + sin(span(t, LAND + 170, LAND + 270) * PI) * 6 * s, spin: t < LAND + 270 ? n : 0} : null;
                const sits = up > 0 ? {...at, y: round(lerp(at.y + 74 * s, at.y, ease.back(up)) - hops + max(-0.2, pressed) * 76 * s), a: !awake ? at.a : proud ? sin((t - BACK) / 150) * 0.12 * (1 - span(t, DUSK, DUSK + 500)) : 0,
                    // His applause is over: he looks up where the light went.
                    eyes: !awake ? 'shut' : proud ? (t > DUSK + 750 && t < DUSK + 1700 ? 'up' : 'proud') : t < BURST ? 'up' : 'wide', bubble: ease.out(span(t, END - 700, END - 60)), coin} : null;
                drawEnd(stage, S, back, {night: ease.inOut(span(t, DUSK + 300, END - 300)), dim: t < BURST ? 1 : 0, ahead: jackpot && t < LAND, halo: t < BURST ? 1 : ease.inOut(span(t, DUSK + 500, DUSK + 1900)), eye, x, y, tilt, open: grip, bidoof: sits});
            } else {
                if (t > HIT && !joke) drawHalo(stage, S, back, x, y + 90 * s, ease.out(span(t, HIT, 700)));
                drawUnder(stage, S, world);
                drawPile(stage, S, world, true);
                drawCable(stage, S, world, goesX, 0, x, y - 12 * s);
                parts.behind(t < HIT ? (S.low && t < 85 ? back : front) : world);
                if (bidoof.held) { const k = span(t, GRAB, GRAB + 130), at = parts.place(0, 142), [bx, by] = [lerp(bidoof.x, at[0], k), lerp(bidoof.y, at[1], k)]; drawAt(world, posedBidoof(stage, S, {a: tilt}), bx, by); }
            }

            // ---- The present, twice as large as in the pop-up ----
            const centre = [present.x + 40, present.y + 33];
            let hangs = null;
            if (t < SINK) {
                const k = span(t, HIT, SINK), size = lerp(1 / cell, 1, span(t, HIT, 430)), gx = lerp(centre[0] / cell, giftX, k), gy = lerp(centre[1] / cell, S.top + 46, k * k) - 4 * k * (1 - k) * (centre[1] / cell - 40) * 0.9, step = round(k * 26);
                const image = keep(`gift/${step % 24}`, () => turned(stage, S.gift, step / 24 * PI * 2));
                (k < 0.7 ? sharp : null)?.drawImage(image, round((gx + sx - image.width / 2 * size) * cell), round((gy + sy - image.height / 2 * size) * cell), round(image.width * size * cell), round(image.height * size * cell));
                if (k >= 0.7) drawAt(world, image, gx, gy);
            } else if (t > POP && t < CATCH) {
                const at = min(t, FALL), swing = round(((sin((at - SPLAT) / 125) * lerp(0.42, 0.16, span(at, SPLAT, SLIP)) + 0.12) + span(at, SLIP, SLIP + 80) * 0.24 * cos((at - SLIP) / 50)) / 0.06) * 0.06, [tx, ty] = parts.tip(1, grip + droop), down = span(t, SLIP, SLIP + 60) * 6;
                hangs = {swing, x: tx + (-10 * cos(swing) - 24 * sin(swing)), y: ty - 4 + (-10 * sin(swing) + 24 * cos(swing)) + down};
                if (t < FALL) drawAt(world, keep(`hangs/${round(swing / 0.06)}`, () => turned(stage, S.gift, swing)), hangs.x, hangs.y); else S.from ||= hangs;
            }
            if (t < CATCH) {
                parts.before(S.low && t < 85 ? back : front);  // Up from behind the pop-up, then down on it
                drawPile(stage, S, world, false);
            }
            // Everybody holds their breath: only the present is in the light.
            if (hangs && t > SLIP - 40) {
                front.fillStyle = css(stage, DARK, (stage.light ? 0.6 : 0.62) * (t < SLIP + 40 ? 0.5 : 1));
                front.fillRect(-20, -20, W + 40, H + 40);
                const k = span(t, FALL, CATCH);
                drawHalo(stage, S, front, lerp(hangs.x, centre[0] / cell, k), lerp(hangs.y, centre[1] / cell, ease.in(k)), 0.5);
                parts.behind(front);
                parts.before(front);
                if (t < FALL) drawAt(front, keep(`hangs/${round(hangs.swing / 0.06)}`, () => turned(stage, S.gift, hangs.swing)), hangs.x, hangs.y);
            }
            // The light of its eye goes over the toys.
            if (t > SINK + 330 && t < AIM - 60) {
                const [ex, ey] = parts.place(0, 52), aim = t < AIM - 330 ? lerp(W * 0.52, W * 0.84, span(t, SINK + 330, AIM - 330)) : lerp(W * 0.84, bidoof.x, ease.inOut(span(t, AIM - 330, AIM - 60)));
                front.fillStyle = css(stage, 'type-electric 60 white', stage.light ? 0.5 : 0.24);
                const low = S.top + 30;
                for (let row = floor(ey + 34 * s); row < low + 22; row += 1) {
                    const k = (row - ey) / (low - ey), half = lerp(16 * s, 46, min(1, k)) * (row > low ? sqrt(max(0, 1 - ((row - low) / 22) ** 2)) : 1), middle = lerp(ex, aim + sin(t / 70) * 5, min(1.06, k));
                    front.fillRect(round(middle - half), row, round(2 * half), 1);
                }
            }
            if (t >= HIT && t < HIT + 110) drawAt(front, knock(stage, S, t < HIT + 45 ? 0.45 : 0.62), W / 2, S.box.y + 4);
            if (joke) for (const [dx, dy, late] of [[-52, 100, 0], [54, 118, 90], [-44, 170, 190], [48, 84, 260]]) {
                const k = (t - HOLD - late) / 240, [gx, gy] = parts.place(dx, dy);
                if (k > 0 && k < 1) glint(stage, front, gx, gy, round(sin(k * PI) * 13 * s), css(stage, 'white'));
            }

            // ---- What comes flying at the glass ----
            for (const it of S.near) {
                const k = (t - it.born) / 330;
                if (k <= 0 || k >= 1) continue;
                const image = posed(stage, it.toy, {a: it.turn + k * it.side * 4}), z = 1 + ease.in(k) * 3;
                drawAt(front, image, it.x + it.side * W * 0.55 * k * (0.6 + k), it.y + it.up * H * 0.9 * k + H * 0.5 * k * k, image.width * z, image.height * z);
            }
            if (t >= POP && t < SLIP + 60) {
                const k = span(t, POP, SPLAT), middle = [W * 0.47, H * 0.5], size = round(H / 172 * 8) / 8;
                if (k < 1) {
                    const step = floor(k * 5), image = keep(`flies/${step}`, () => turned(stage, draw(124, 126, TOY * s * (1 + step * 0.42), [-2, 0], () => drawBidoof({eyes: 'wide', pose: ''})), (step - 5) * 0.5));
                    drawAt(front, image, lerp(S.launch.x, middle[0], k), lerp(S.launch.y, middle[1], k) - sin(k * PI) * 50);
                } else {
                    const slid = track(stage, t, [[SLIDE, 0], [SLIDE + 130, 0.1], [SLIDE + 200, 0.13], [SLIDE + 330, 0.42, 'in'], [SLIDE + 370, 0.46], [SLIP + 60, 1.25, 'in']]), down = slid * H, hit = t - SPLAT, soft = hit < 50 ? 0.16 : hit < 100 ? -0.06 : hit < 150 ? 0.03 : 0;
                    const wide = min(1, W * 0.98 / (208 * size)), pose = slid > 0.05 ? 1 : 0, blink = hit > 250 && hit < 330;
                    if (hit < 130) drawAt(front, knock(stage, S, hit < 45 ? 1.3 : 1.75), middle[0], middle[1]);
                    if (slid) {  // His paws leave two wiped stripes.
                        front.fillStyle = css(stage, 'white', stage.light ? 0.5 : 0.2);
                        for (const side of [-1, 1]) for (const [off, w] of [[0, 11], [15, 3]]) front.fillRect(round(middle[0] + side * (81 + off) * size * wide - w / 2), round(middle[1] - 22 * size), w, round(down + 4 * size));
                    }
                    const image = keep(`splat/${pose}/${blink}`, () => draw(216, 172, size * wide, [-20, -18], () => drawSplat({slide: pose, blink})));
                    drawAt(front, image, middle[0], middle[1] + down, image.width * (1 + soft), image.height * (1 - soft));
                }
            }
            front.setTransform(1, 0, 0, 1, 0, 0);
            const edge = tight(S) && (t < HIT || t >= CATCH) ? back : front;
            edge.setTransform(1, 0, 0, 1, 0, 0);
            drawFrame(stage, S, edge, {beat: floor(S.n / 4), mode: t >= BURST && t < DUSK + 600 || joke ? 'jackpot' : t > END - 900 ? 'night' : '', bend: heave, bendAt: goesX});
            if (t < CATCH + 330) {
                const bend = max(0, heave), top = (t < HIT ? lerp(-34, 0, span(t, 0, HIT)) : 0) + S.rim + 3 + bend - 36 * span(t, CATCH, CATCH + 330);
                front.drawImage(keep('carriage', () => draw(60, 40, s, [-30, -14], drawCarriage)), round(goesX + sx - 30 * s), round(top - 14 * s));
            }

            // ---- Jackpot ----
            const rain = t < BURST ? 0 : t < BACK - 60 ? 4 : t < LAND + 500 ? 2 : t < DUSK + 700 ? (n % 3 ? 0 : 1) : 0;  // It lets up slowly.
            for (let k = 0; k < rain; k += 1) {
                const r = [4, 6, 9][floor(random() * 3)];
                S.tokens.push({x: random() * W, y: -20, vx: (random() - 0.5) * 2, vy: 5 + random() * 6, r, spin: random() * 8, star: random() < 0.25, hue: ['gold', 'foil1', 'heart', 'moon'][floor(random() * 4)], ahead: r > 6});
            }
            S.tokens = S.tokens.filter(it => it.y < H + 20);
            for (const it of S.tokens) {
                it.vy += 0.9; it.x += it.vx; it.y += it.vy; it.spin += 0.6;
                const over = it.x > S.box.x - it.r - 2 && it.x < S.box.x + S.box.w + it.r + 2, image = it.star ? starry(it.r, it.hue) : token(it.r, floor(it.spin)), [ex, ey] = parts.place(0, 52);
                if (hypot(it.x - ex, it.y - ey) < 36 * s) continue;  // Not in its eye
                drawAt(it.ahead && !over ? front : back, image, it.x, it.y);
            }
            if (t >= FALL && t < LAND) {
                const k = span(t, FALL, CATCH), size = lerp(2, 1, k), gx = lerp((S.from?.x ?? W / 2) * cell, centre[0], k), gy = lerp((S.from?.y ?? 0) * cell, centre[1], ease.in(k)) + (t < CATCH ? 0 : knocked);
                const swells = span(t, CATCH + 60, BURST), bulge = t > CATCH && t < BURST ? sin(n * 2.2) * lerp(1, 4, swells) : 0, [px, py] = [round(gx - 40 * size + bulge), round(gy - 33 * size) + shift];
                if (t < CATCH) { const turn = round((S.from?.swing || 0) * (1 - k) / 0.06), image = keep(`hangs/${turn}`, () => turned(stage, S.gift, turn * 0.06)); drawAt(sharp, image, gx, gy, image.width * size, image.height * size); } else {
                    if (t < BURST) {  // Light comes out from under the lid, more and more.
                        drawHalo(stage, S, front, centre[0] / cell, centre[1] / cell, (stage.light ? 0.4 : 0.5) + 0.35 * ease.in(swells) + 0.03 * sin(n * 1.6));
                        drawBeams(stage, S, front, centre[0] / cell, (py + 16) / cell, swells, n);
                    }
                    sharp.drawImage(art.inside, px, py);
                    if (t >= BURST) {
                        const z = track(stage, t, [[BURST, 1], [BURST + 140, great.z * 1.05, 'out'], [SLAM, great.z], [BACK + 60, great.z], [LAND - 70, 1]]);
                        const tall = track(stage, t, [[BURST, 1.5], [BURST + 140, 1.12], [SLAM - 20, 1.08], [SLAM + 40, 0.8, 'out'], [SLAM + 140, 1.07], [SLAM + 230, 0.98], [SLAM + 310, 1], [SLAM + 470, 1], [SLAM + 540, 0.9], [SLAM + 620, 1.08], [SLAM + 710, 1.05], [SLAM + 760, 0.87], [SLAM + 840, 1.03], [SLAM + 900, 1], [BACK, 0.96], [BACK + 60, 0.84], [BACK + 140, 1.14], [LAND - 70, 1], [LAND - 45, 0.8], [LAND - 5, 1]]);
                        const [w, h] = [rest.w * z / sqrt(tall), rest.h * z * tall], foot = lerp(rest.y + rest.h, stage.rim + 5, span(z, 1, 1.6)) + shift, jump = (sin(span(t, BURST, SLAM) * PI) * 0.06 + sin(span(t, SLAM + 560, SLAM + 730) * PI) * 0.05) * rest.h * great.z + sin(span(t, BACK + 60, LAND - 70) * PI) * 46;
                        const large = z > 1.3, image = !large ? mon.image : t < BURST + 90 ? great.shape : great.giant, [ex, ey] = large ? [great.edge * w / mon.w, great.edge * h / mon.h] : [0, 0];
                        if (t < BURST + 90) drawAt(front, knock(stage, S, t < BURST + 45 ? 0.8 : 1.5, true), W / 2, (foot - h / 2) / cell);
                        sharp.save();
                        sharp.beginPath(); sharp.rect(0, 0, stage.w, stage.rim + shift + span(z, 1.3, 3) * 34); sharp.clip();  // Small, it stands in the present. Large, on it.
                        sharp.drawImage(image, round(rest.x + rest.w / 2 - w / 2 - ex), round(foot - h - jump - ey), round(w + 2 * ex), round(h + 2 * ey));
                        sharp.restore();
                        if (t > SLAM + 40 && t < BACK) for (const [side, high, late] of [[-0.52, 0.86, 0], [0.55, 0.6, 130], [-0.56, 0.4, 270], [0.45, 0.94, 390], [-0.4, 0.98, 540], [0.58, 0.3, 640]]) {
                            const k = (t - SLAM - 40 - late) / 260;
                            if (k > 0 && k < 1) glint(stage, front, (rest.x + rest.w / 2 + side * w) / cell, (foot - h * high) / cell, round(sin(k * PI) * 15 * s), css(stage, 'white'));
                        }
                    }
                    sharp.drawImage(art.front, px, py);
                    if (t < BURST) sharp.drawImage(art.lid, px, py - round(abs(bulge) * 1.5));
                }
            }
            if (t >= BURST && t < BURST + 460) {
                const k = (t - BURST) / 460, step = floor(k * 9), image = keep(`lid/${step}`, () => turned(stage, art.lid, step * 0.55)), z = 1 + k * 5;
                drawAt(sharp, image, centre[0] + k * stage.w * 0.42, centre[1] - 20 - sin(k * 2.2) * stage.h * 0.5, image.width * z, image.height * z);
            }
            if (t >= WORDS) stage.words();
            if (t >= LAND) stage.land();
            if (t >= END) { S.over = true; stage.done(); }
        },
        still(stage) {
            const {state: S, back} = stage;
            if (!S.over) {  // Skipped: everybody goes to bed at once.
                S.opened = S.calmer = true;
                while (S.poured < S.many) advance(stage, S);
                S.bodies = S.bodies.filter(b => b !== S.bidoof);
                // Whoever is in the air gets down first.
                for (const b of S.bodies) Object.assign(b, {shut: true, x: stage.clamp(b.x, 20, S.W - 20), y: stage.clamp(b.y, S.top - 24, S.floor - 20), vx: 0, vy: 0, quiet: 0, squash: 0, lean: b.shut ? b.lean : b.lean * 2.2});
                for (let n = 0; n < 160; n += 1) { if (n === 110) S.calmer = false; for (const b of S.bodies) b.quiet = 0; settle(S, makeRoom(S)); }
            }
            Object.assign(S, {lit: 1, bed: 1, ends: true, deep: 0, moved: false});
            kept.clear();
            goToSleep(S);
            drawSleep(stage, S, back, 0);
        },
        rest(stage, t) {
            drawSleep(stage, stage.state, stage.back, t);
        },
    });
})();
