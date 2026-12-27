// Special delivery. A snowstorm takes the page, and the wind takes the present. Then the
// courier is here: Bramblepost, a moose as big as the window, with wings the size of a
// sparrow's. He lands on the pop-up, looks for the present in his bag, throws out what is
// wrong, and finds it on his own antler. Then a snowflake lands on his nose. After the show
// the evening goes on: the snow falls, the three from his bag make themselves at home, and he
// himself, tiny before the moon, is still at work.
//
// He is drawn from curves into whole cells, one picture for each part and pose. The evening
// behind it all is painted once.
(() => {
    'use strict';
    const {abs, ceil, cos, floor, hypot, max, min, PI, round, sin, sqrt} = Math;

    // ---- Colors: 'a 30 b 50 c' is 30% of a in b, and 50% of that in c. After the bar: light mode. ----
    const TONES = {
        ink: 'type-ghost 34 type-fire 16 black | type-ghost 46 type-fire 20 black',
        fur: 'type-fire 46 type-dark 88 type-ground', furLight: 'type-fire 44 type-ground 80 type-dark', furDark: 'type-fire 34 type-dark 78 type-ghost 82 black',
        back: 'type-fire 34 type-dark 86 type-ghost 88 black', backDark: 'type-fire 26 type-dark 74 type-ghost 72 black',
        snout: 'type-ground 46 type-fire 62 white', snoutDark: 'type-ground 50 type-fire 78 type-dark', snoutLight: 'type-ground 48 type-fire 40 white',
        horn: 'type-ground 58 white', hornDark: 'type-ground 66 type-dark', hornLight: 'type-ground 22 white',
        mane: 'type-ground 52 type-fire 74 white', maneDark: 'type-ground 50 type-fire 80 type-dark',
        hoof: 'type-ghost 40 type-dark 62 black', hoofLight: 'type-ghost 40 type-dark 86 white',
        bag: '#9a55e8 | #8a45dd', bagDark: '#6d35b4 | #6428b0', bagLight: '#c08bff | #b27af5', bagIn: '#2c1450',
        gold: '#ffd75a', goldDark: '#c98a24', white: 'white', eyeDark: 'type-ghost 18 black', iris: 'type-ghost 18 black',
        deep: 'type-fighting 46 black', tongue: 'type-psychic 62 white', blush: 'type-psychic 46 type-fire 60 type-ground', tooth: 'type-ground 14 white', toothDark: 'type-ground 40 type-steel 60 white',
        down: 'type-ice 16 white', downDark: 'type-water 34 type-steel 60 white', snow: 'white', snowDark: 'type-water 30 white', snowEdge: 'type-water 62 type-ghost 62 white | type-water 66 type-ghost 84 white', tear: 'type-water 30 type-ice 40 white',
    };
    const NAMES = Object.keys(TONES);
    const TONE = Object.fromEntries(NAMES.map((name, i) => [name, i + 1]));
    const mixer = stage => {
        const known = {};
        const named = name => known[name] ||= stage.rgb(name);
        return spec => {
            const sides = spec.split(' | '), [first, ...rest] = (stage.light && sides[1] || sides[0]).split(' ');
            let mixed = named(first);
            for (let i = 0; i < rest.length; i += 2) { const k = rest[i] / 100, other = named(rest[i + 1]); mixed = mixed.map((part, n) => part * k + other[n] * (1 - k)); }
            return mixed.map(round);
        };
    };
    const css = ([r, g, b]) => `rgb(${round(r)},${round(g)},${round(b)})`;
    const packed = ([r, g, b]) => (255 << 24 | round(b) << 16 | round(g) << 8 | round(r)) >>> 0;
    const blend = (a, b, k) => a.map((part, i) => part + (b[i] - part) * k);

    // ---- A pen that turns curves into cells ----
    // A smooth line through points. A third value of 1 makes one a corner.
    function curve(points, closed = true) {
        const line = [], n = points.length, steps = 6;
        for (let i = 0; i < (closed ? n : n - 1); i += 1) {
            const one = points[i], two = points[(i + 1) % n];
            const before = one[2] ? one : points[closed ? (i - 1 + n) % n : max(0, i - 1)], after = two[2] ? two : points[closed ? (i + 2) % n : min(n - 1, i + 2)];
            for (let k = 0; k < steps; k += 1) {
                const t = k / steps;
                line.push([0, 1].map(s => 0.5 * (2 * one[s] + (two[s] - before[s]) * t + (2 * before[s] - 5 * one[s] + 4 * two[s] - after[s]) * t * t + (3 * one[s] - before[s] - 3 * two[s] + after[s]) * t ** 3)));
            }
        }
        if (!closed) line.push(points[n - 1].slice(0, 2));
        return line;
    }
    const flip = points => points.map(([x, y, corner]) => [-x, y, corner]);
    // The right half, from the top to the bottom, and its mirror image
    const both = half => [...half, ...flip(half).reverse().filter(([x]) => x)];
    const oval = (x, y, wide, high) => curve([[x, y - high], [x + wide * 0.71, y - high * 0.71], [x + wide, y], [x + wide * 0.71, y + high * 0.71], [x, y + high], [x - wide * 0.71, y + high * 0.71], [x - wide, y], [x - wide * 0.71, y - high * 0.71]]);
    // The same outline, but larger all around. Its outside is where the ink goes.
    function grow(line, by) {
        const at = line.filter(([x, y], i) => { const [a, b] = line[(i || line.length) - 1]; return hypot(x - a, y - b) > 0.02; }), n = at.length;
        let area = 0;
        at.forEach(([x, y], i) => { const [a, b] = at[(i + 1) % n]; area += x * b - a * y; });
        const side = area > 0 ? by : -by;
        return at.map(([x, y], i) => {
            const [a, b] = at[(i - 1 + n) % n], [c, d] = at[(i + 1) % n];
            const one = hypot(x - a, y - b), two = hypot(c - x, d - y);
            const nx = (y - b) / one + (d - y) / two, ny = -(x - a) / one - (c - x) / two, long = hypot(nx, ny) || 1;
            const far = side * min(1.5, 2 / long);
            return [x + nx / long * far, y + ny / long * far];
        });
    }
    let pen = null;  // {wide, high, cells, parts, names, matrix}
    const turned = (x, y, {turn = 0, sx = 1, sy = 1, dx = 0, dy = 0}, run) => {
        const before = pen.matrix, [A, B, C, D, X, Y] = before;
        const [a, b, c, d] = [cos(turn) * sx, sin(turn) * sx, -sin(turn) * sy, cos(turn) * sy];
        const [e, f] = [x + dx - a * x - c * y, y + dy - b * x - d * y];
        pen.matrix = [A * a + C * b, B * a + D * b, A * c + C * d, B * c + D * d, A * e + C * f + X, B * e + D * f + Y];
        run();
        pen.matrix = before;
    };
    const mirrored = run => turned(0, 0, {sx: -1}, run);
    const partOf = name => pen.names[name] ||= Object.keys(pen.names).length + 1;
    function fill(line, color, {part, inside} = {}) {
        const {wide, high, cells, parts, matrix: [a, b, c, d, e, f]} = pen;
        const tone = TONE[color], own = partOf(inside || part || 'rest');
        const at = line.map(([x, y]) => [a * x + c * y + e, b * x + d * y + f]);
        let [top, bottom] = [Infinity, -Infinity];
        const edges = at.map(([x, y], i) => { const [toX, toY] = at[(i + 1) % at.length]; top = min(top, y); bottom = max(bottom, y); return [x, y, toX, toY]; }).filter(([, y, , toY]) => y !== toY);
        for (let y = max(0, floor(top)); y <= min(high - 1, ceil(bottom)); y += 1) {
            const hits = [];
            for (const [x0, y0, x1, y1] of edges) if ((y0 <= y + 0.5) !== (y1 <= y + 0.5)) hits.push([x0 + (y + 0.5 - y0) / (y1 - y0) * (x1 - x0), y1 > y0 ? 1 : -1]);
            hits.sort((one, two) => one[0] - two[0]);
            for (let i = 0, wind = 0; i < hits.length - 1; i += 1) {
                wind += hits[i][1];
                if (!wind) continue;
                const end = y * wide + min(wide, ceil(hits[i + 1][0] - 0.5));
                for (let k = y * wide + max(0, ceil(hits[i][0] - 0.5)); k < end; k += 1) {
                    if (inside && parts[k] !== own) continue;
                    cells[k] = tone;
                    if (!inside) parts[k] = own;
                }
            }
        }
    }
    // The cells of a part whose neighbour, that far away, isn't in it any more: its light or its dark side
    function side(name, right, down, color) {
        const {wide, high, cells, parts, scale} = pen, own = partOf(name), dx = round(right * scale), dy = round(down * scale);
        for (let y = 0; y < high; y += 1) for (let x = 0; x < wide; x += 1) {
            if (parts[y * wide + x] !== own) continue;
            const toX = x + dx, toY = y + dy;
            if (toX < 0 || toY < 0 || toX >= wide || toY >= high || parts[toY * wide + toX] !== own) cells[y * wide + x] = TONE[color];
        }
    }
    const shape = (line, color, part, ink = 1.5) => { fill(grow(line, ink), 'ink', {part: 'ink'}); fill(line, color, {part}); };
    // A brush stroke, thin at both ends unless `blunt`
    function stroke(points, width, color = 'ink', {inside, blunt} = {}) {
        const line = curve(points, false), n = line.length - 1, left = [], right = [];
        line.forEach(([x, y], i) => {
            const [a, b] = line[max(0, i - 1)], [c, d] = line[min(n, i + 1)], long = hypot(c - a, d - b) || 1;
            const half = width / 2 * (blunt ? 1 : 0.45 + 0.55 * sin(i / n * PI));
            left.push([x - (d - b) / long * half, y + (c - a) / long * half]);
            right.unshift([x + (d - b) / long * half, y - (c - a) / long * half]);
        });
        fill([...left, ...right], color, {inside, part: inside ? undefined : 'ink'});
    }

    // ---- Bramblepost. (0, 0) is where he sits, in the middle of the edge of the box. ----
    const ANTLER = curve([[10, -57], [18, -54], [30, -51], [44, -50], [56, -51], [66, -52], [75, -50], [77, -54], [73, -60], [76, -64], [84, -64], [85, -69], [79, -72], [79, -76], [86, -80], [84, -85], [77, -84], [74, -87], [78, -95], [73, -98], [67, -92], [63, -92], [62, -102], [57, -103], [54, -93], [49, -91], [46, -98], [41, -97], [40, -87], [38, -79], [31, -70], [21, -66], [10, -64]]);
    const EAR = curve([[13, -56], [22, -55], [31, -50], [38, -40, 1], [29, -38], [20, -41], [13, -47]]), EAR_IN = curve([[17, -52], [25, -50], [33, -43, 1], [27, -42], [20, -45]]);
    const SKULL = curve(both([[0, -68], [9, -67], [15, -61], [16.5, -52], [16, -42], [17, -34], [22, -28], [26, -20], [26, -9], [21, -1], [11, 3], [0, 4]]));
    const SNOUT = curve(both([[0, -33], [9, -33], [18, -29], [26, -22], [29, -13], [27, -4], [20, 2], [10, 5], [0, 5.5]]));
    const NOSTRIL = curve([[8, -22], [13, -22], [17, -17], [17, -12], [13, -11], [10, -15]]);
    const JAW = curve(both([[0, -8], [17, -8], [20, 2], [17, 13], [9, 19], [0, 20]])), MOUTH = curve(both([[0, -8], [14, -8], [16, 2], [13, 11], [7, 15], [0, 16]]));
    const BODY = curve(both([[0, -56], [16, -57], [33, -50], [46, -36], [54, -18], [57, -4], [51, 5, 1], [47, 0], [41, 6, 1], [36, 1], [28, 6, 1], [21, 1], [11, 5, 1], [0, 1]]));
    const MANE = curve(both([[0, -40], [24, -38], [37, -28], [40, -14, 1], [34, -15], [31, -2, 1], [25, -7], [17, 6, 1], [11, -1], [0, 8, 1]]));
    const LEG = curve([[29, -13], [36, -17], [44, -14], [49, -4], [48, 6], [47, 13, 1], [30, 13, 1], [28, 4], [27, -5]]);
    const HOOF = curve([[29, 11, 1], [48, 11, 1], [52, 21], [47, 25], [41, 25], [39, 19, 1], [36, 25], [30, 25], [25, 21]]);
    const WING = curve([[-4, 5], [0, -5], [8, -13], [18, -19], [27, -20], [28, -15], [25, -12], [30, -9], [29, -4], [24, -3], [25, 2], [20, 5], [12, 6], [4, 9]]);
    const BAG = curve(both([[0, 4], [20, 3], [31, -1, 1], [35, 12], [33, 26], [22, 33], [0, 34]])), HOLE = curve(both([[0, -5], [20, -4], [31, -1], [22, 6], [0, 7]]));
    const FLAP = curve(both([[0, -5], [20, -5], [32, -1], [36, 10], [26, 18], [10, 22], [0, 24, 1]]));
    const CAP = curve(both([[0, -83], [8, -83], [14, -78], [14.5, -70], [0, -67]])), VISOR = curve(both([[0, -73], [13, -74, 1], [18, -68], [12, -64.5], [0, -63.5]]));

    function drawWing({flap}) {
        turned(48, -26, {turn: flap}, () => {
            const wing = WING.map(([x, y]) => [x * 1.25 + 48, y * 1.25 - 26]);
            shape(wing, 'down', 'wing');
            side('wing', 1.5, 3, 'downDark');
            [[[60, -31], [70, -37], [79, -39]], [[60, -26], [71, -30], [81, -32]]].forEach(points => stroke(points, 1.4, 'ink', {inside: 'wing'}));
        });
    }
    function drawBody({strap}) {
        shape(BODY, 'back', 'body');
        side('body', 5, 3, 'backDark');
        side('body', -2.5, -2.5, 'fur');
        shape(MANE, 'mane', 'mane', 0);
        side('mane', 2, 2.5, 'maneDark');
        if (strap === 'side') { stroke([[-33, -52], [-8, -30], [28, -14], [58, -8]], 9, 'ink', {inside: undefined, blunt: true}); stroke([[-33, -52], [-8, -30], [28, -14], [58, -8]], 6, 'bagDark', {blunt: true}); }
        else for (const by of [1, -1]) { const line = [[34 * by, -53], [40 * by, -34], [33 * by, -10]]; stroke(line, 9, 'ink', {blunt: true}); stroke(line, 6, 'bagDark', {blunt: true}); }
    }
    function drawLegs({lift = 0}) {
        const leg = () => {
            shape(LEG, 'fur', 'leg');
            shape(HOOF, 'hoof', 'hoof');
            side('hoof', -1.6, -1.6, 'hoofLight');
        };
        turned(0, 0, {dy: -lift}, () => { leg(); side('leg', 3.5, 0, 'furDark'); });
        mirrored(() => { pen.names.leg = pen.names.hoof = 0; leg(); });
        side('leg', 3, 0, 'furDark');
    }
    const drawHole = () => { shape(HOLE, 'bagIn', 'hole'); };
    function letter() {
        fill(curve([[-9, 11, 1], [9, 11, 1], [9, 24, 1], [-9, 24, 1]]), 'gold', {part: 'letter'});
        side('letter', 1.5, 1.5, 'goldDark');
        stroke([[-9, 11, 1], [0, 18, 1], [9, 11, 1]], 1.8, 'ink', {inside: 'letter', blunt: true});
    }
    function drawBag({closed}) {
        shape(BAG, 'bag', 'bag');
        side('bag', 4, 4, 'bagDark');
        if (closed) {
            shape(FLAP, 'bag', 'flap', 1.3);
            side('flap', -2, -2.4, 'bagLight');
            side('flap', 3, 2, 'bagDark');
            turned(0, 0, {dy: -8}, letter);
        } else {
            side('bag', 0, -3, 'bagLight');
            letter();
        }
    }
    function drawHead({eyes = 'open', lookX = 0, lookY = 0, mouth = 'smile', puff = 0, tilt = 0, brow = 0, ears = 0, snowy = 0, lids = 0, flare = 0, stretch = 0}) {
        turned(0, -24, {turn: tilt}, () => {
            const antler = name => { shape(ANTLER, 'horn', name, 1.6); side(name, 2.2, 3, 'hornDark'); side(name, -1.4, -1.8, 'hornLight'); if (snowy) { side(name, 0, -3.4, 'snowDark'); side(name, 0, -2.4, 'snow'); } };
            antler('right antler');
            mirrored(() => antler('left antler'));
            const ear = name => turned(14, -52, {turn: ears}, () => { shape(EAR, 'fur', name); fill(EAR_IN, 'blush', {inside: name}); side(name, 1, 2, 'furDark'); });
            ear('right ear');
            mirrored(() => ear('left ear'));
            const open = mouth === 'open' ? 1 : mouth === 'roar' ? 1.35 : 0, up = open ? -5 * open : 0;
            if (open) turned(0, -8, {sy: open, sx: 0.8 + open * 0.2, dy: -1}, () => {
                shape(JAW, 'fur', 'jaw');
                side('jaw', 3, 2, 'furDark');
                shape(MOUTH, 'deep', 'mouth', 0.8);
                fill(oval(0, 15, 10, 7), 'tongue', {inside: 'mouth'});
            });
            shape(SKULL, 'fur', 'skull');
            side('skull', 3.5, 0, 'furDark');
            side('skull', -2, -2, 'furLight');
            turned(0, -12, {sx: 1 + puff * 0.2, sy: 1 + puff * 0.13 + stretch * 0.1, dy: up - puff * 2}, () => {
                if (mouth === 'grin' || mouth === 'smile') {  // Two teeth below his lip
                    shape(curve([[-5.5, 2, 1], [5.5, 2, 1], [5, 11, 1], [-5, 11, 1]]), 'tooth', 'teeth', 1.2);
                    side('teeth', 0, 1.8, 'toothDark');
                    stroke([[0, 2], [0, 12]], 1.2, 'ink', {inside: 'teeth', blunt: true});
                }
                shape(SNOUT, 'snout', 'snout');
                side('snout', 3.5, 3.5, 'snoutDark');
                side('snout', -2.4, -2.4, 'snoutLight');
                for (const by of [1, -1]) {
                    fill(oval(by * 22, -4, 4.2, 2.8), 'blush', {inside: 'snout'});
                    turned(by * 13, -16, {sx: by * (1 + flare * 0.5), sy: 1 + flare * 0.5}, () => { fill(NOSTRIL.map(([x, y]) => [x - 13 + by * 13, y]), 'ink'); });
                }
                if (mouth === 'grin') stroke([[-20, -5], [-12, 0], [0, 1.6], [12, 0], [20, -5]], 2, 'ink', {inside: 'snout'});
                if (mouth === 'smile') stroke([[-14, -2], [-7, 1], [0, 1.6], [7, 1], [14, -2]], 1.8, 'ink', {inside: 'snout'});
                if (mouth === 'flat') stroke([[-14, 1], [-5, -1.6], [5, -1.6], [14, 1]], 1.9, 'ink', {inside: 'snout'});
                if (mouth === 'oh') { fill(oval(0, 0.6, 5, 3.6), 'deep', {part: 'oh'}); }
                if (mouth === 'tight') stroke([[-12, 0], [-8, -2], [-4, 0], [0, -2], [4, 0], [8, -2], [12, 0]], 1.8, 'ink', {inside: 'snout'});
            });
            for (const by of [-1, 1]) {
                const big = eyes === 'wide' ? 1.14 : 1, [x, y] = [by * 9.8, -49], name = `eye ${by}`, closed = eyes === 'shut' || eyes === 'happy';
                shape(oval(x, y, 9 * big, 10.4 * big), closed ? 'fur' : 'white', name);
                if (closed) {
                    side(name, 2.5, 2.5, 'furDark'); side(name, -1.6, -1.6, 'furLight');
                    if (eyes === 'happy') stroke([[x - 6, y + 2], [x - 3.4, y - 3.4], [x, y - 5], [x + 3.4, y - 3.4], [x + 6, y + 2]], 2.8, 'ink');
                    else stroke([[x - by * 5.5, y - 5, 1], [x + by * 0 - by * -4.5, y, 1], [x - by * 5.5, y + 5, 1]].map(([a, b]) => [2 * x - a, b, 1]), 2.6, 'ink', {blunt: true});
                    continue;
                }
                side(name, 1.8, 2, 'downDark');
                const cross = eyes === 'cross', small = eyes === 'wide' ? 0.72 : 1;
                const [px, py] = cross ? [x - by * 4.6, y + 5] : [x + lookX * 4.4 - by * 1.4, y + lookY * 5];
                fill(oval(px, py, 4.3 * small, 5.4 * small), 'iris', {inside: name});
                fill(oval(px - 1.4 * small, py - 2 * small, 1.7 * small, 2 * small), 'white', {inside: name});
                if (lids) { const cut = y - 11 + lids * 20; fill([[x - 12, y - 14], [x + 12, y - 14], [x + 12, cut + by * 1.4], [x - 12, cut - by * 1.4]], 'fur', {inside: name}); stroke([[x - 9, cut - by * 1.2], [x + 9, cut + by * 1.2]], 2, 'ink', {inside: name, blunt: true}); }
            }
            // His brows are thick, and in front of the cap.
            turned(1, -70, {turn: 0.09, dy: 1}, () => {
                shape(CAP, 'bag', 'cap');
                side('cap', 3, 1, 'bagDark'); side('cap', -1.8, -1.8, 'bagLight');
                shape(VISOR, 'bagDark', 'visor', 1.3);
                side('visor', 0, -1.6, 'bag');
                shape(curve([[-4, -80, 1], [4, -80, 1], [4, -75], [0, -72, 1], [-4, -75]]), 'gold', 'badge', 0.9);
                if (snowy) { side('cap', 0, -3.4, 'snowDark'); side('cap', 0, -2.4, 'snow'); }
            });
            for (const by of [-1, 1]) if (brow) stroke([[by * 3.5, -61 - brow * 1 + (brow < 0 ? 2 : 0)], [by * 10, -63 - brow * 3], [by * 17, -60 - brow * 2.4 - (brow < 0 ? 2 : 0)]], 4, 'ink');
        });
    }
    const PUFF = curve([[-15, 6], [-19, 0], [-16, -7], [-9, -8], [-5, -14], [4, -15], [9, -9], [16, -8], [19, -1], [15, 7], [8, 9], [3, 13], [-5, 11], [-9, 7]]);
    function drawPuff() {
        fill(grow(PUFF, 1.6), 'snowEdge', {part: 'edge'});
        fill(PUFF, 'snow', {part: 'puff'});
        side('puff', 4, 4, 'snowDark');
    }
    // Two of the wrong things, in case there are no sprites. (0, 0) is the middle.
    function drawFish() {
        shape(curve([[14, -2], [25, -13, 1], [28, -4], [25, 0], [28, 5], [25, 13, 1], [14, 4]]), 'hoofLight', 'tail');
        shape(curve([[-25, 1], [-18, -9], [-4, -14], [10, -9], [18, 0], [10, 9], [-4, 13], [-18, 9]]), 'downDark', 'fish');
        side('fish', 0, 5, 'down'); side('fish', 1, -3, 'hoofLight');
        shape(curve([[-6, -13], [2, -20, 1], [9, -10]]), 'hoofLight', 'fin', 1.2);
        fill(oval(-14, -3, 4, 4.4), 'white', {inside: 'fish'}); fill(oval(-13.4, -2.4, 2, 2.6), 'iris', {inside: 'fish'});
        stroke([[-9, -9], [-5, -1], [-9, 8]], 1.6, 'ink', {inside: 'fish'}); stroke([[-23, 4], [-19, 6], [-16, 4]], 1.4, 'ink', {inside: 'fish'});
        [[1, -4], [8, -1], [2, 4]].forEach(([x, y]) => stroke([[x, y - 3], [x + 2.6, y], [x, y + 3]], 1.2, 'ink', {inside: 'fish'}));
    }
    function drawClock() {
        for (const by of [-1, 1]) { stroke([[by * 8, 12], [by * 13, 19]], 5, 'ink', {blunt: true}); shape(oval(by * 10, -15, 6, 5), 'gold', `bell ${by}`); side(`bell ${by}`, 2, 1.6, 'goldDark'); }
        stroke([[0, -15], [0, -21]], 3, 'ink', {blunt: true});
        shape(oval(0, 1, 16, 15.6), 'snoutDark', 'rim'); side('rim', -2, -2, 'gold');
        fill(oval(0, 1, 11.6, 11.4), 'white', {part: 'face'}); side('face', -1.6, -1.6, 'downDark');
        for (const [x, y] of [[0, -8], [0, 10], [-9, 1], [9, 1]]) fill(oval(x, y, 1, 1), 'ink');
        stroke([[0, 1], [0, -6]], 2, 'ink', {blunt: true}); stroke([[0, 1], [5, 4]], 2, 'ink', {blunt: true});
    }
    // Each part, the room it needs around (0, 0), and how to draw it
    const PARTS = {wing: [-10, -84, 98, 30, drawWing], body: [-62, -64, 66, 12, drawBody], legs: [-58, -24, 58, 30, drawLegs], hole: [-40, -12, 40, 14, drawHole], bag: [-42, -12, 42, 40, drawBag], puff: [-24, -20, 24, 18, drawPuff], fish: [-28, -23, 31, 17, drawFish], clock: [-20, -24, 20, 22, drawClock], head: [-98, -120, 98, 34, drawHead]};

    // Keeps the pictures of his parts. u = cells for each unit of the drawing
    function makeMoose(stage) {
        const color = mixer(stage), lut = new Uint32Array([0, ...NAMES.map(name => packed(color(TONES[name])))]);
        const kept = new Map();
        const part = (name, u, sx, sy, pose) => {
            const key = `${name} ${u} ${sx} ${sy} ${JSON.stringify(pose)}`;
            if (kept.has(key)) return kept.get(key);
            const [left, top, right, bottom, draw] = PARTS[name], ox = ceil(-left * u * sx) + 2, oy = ceil(-top * u * sy) + 2;
            const wide = ox + ceil(right * u * sx) + 2, high = oy + ceil(bottom * u * sy) + 2;
            pen = {wide, high, scale: u, cells: new Uint8Array(wide * high), parts: new Uint8Array(wide * high), names: {}, matrix: [u * sx, 0, 0, u * sy, ox, oy]};
            draw(pose);
            const picture = stage.canvas(wide, high), g = stage.context(picture), data = g.createImageData(wide, high), pixels = new Uint32Array(data.data.buffer);
            pen.cells.forEach((tone, i) => { pixels[i] = lut[tone]; });
            g.putImageData(data, 0, 0);
            const made = {picture, ox, oy};
            if (kept.size > 150) kept.delete(kept.keys().next().value);
            kept.set(key, made);
            return made;
        };
        const near = (value, step) => round(value / step) * step || 0;
        // Draws him with his seat at (x, y).
        const draw = (g, x, y, u, {flap = 0.3, sx = 1, sy = 1, lift = 0, bag = null, head = {}, headX = 0, headY = 0, chest = 0} = {}) => {
            [sx, sy, flap] = [near(sx, 0.04), near(sy, 0.04), near(flap, 0.15)];
            const put = (name, pose, dx = 0, dy = 0, own = u, mirror = false, wx = sx, wy = sy) => {
                const {picture, ox, oy} = part(name, own, wx, wy, pose), toX = round(x + dx * u * sx), toY = round(y + dy * u * sy);
                if (!mirror) return g.drawImage(picture, toX - ox, toY - oy);
                g.save(); g.translate(toX, 0); g.scale(-1, 1); g.drawImage(picture, -ox, toY - oy); g.restore();
            };
            put('wing', {flap}); put('wing', {flap}, 0, 0, u, true);
            put('body', {strap: bag?.open ? 'front' : 'side'}, 0, 0, u, false, near(sx * (1 + chest * 0.12), 0.04), near(sy * (1 + chest * 0.08), 0.04));
            if (bag && !bag.open) put('bag', {closed: 1}, bag.x, bag.y, u * bag.size);
            put('legs', {lift: near(lift, 1)});
            if (bag?.open) put('hole', {}, bag.x, bag.y, u * bag.size);
            const {tilt = 0, puff = 0, flare = 0, lids = 0, lookX = 0, lookY = 0, ears = 0, stretch = 0, ...rest} = head;
            put('head', {...rest, tilt: near(tilt, 0.05), puff: near(puff, 0.2), flare: near(flare, 0.25), lids: near(lids, 0.1), lookX: near(lookX, 0.25), lookY: near(lookY, 0.25), ears: near(ears, 0.12), stretch: near(stretch, 0.5)}, headX, headY);
            if (bag?.open) put('bag', {}, bag.x, bag.y, u * bag.size);
        };
        return {draw, part, color};
    }

    // ---- The evening behind it all: painted once ----
    const PLACE = {
        top: 'type-dragon 12 type-water 16 bg-darker | type-water 62 white', middle: 'type-ghost 42 type-water 40 bg-dark | type-water 34 type-ice 62 white', low: 'type-fairy 50 type-ghost 74 bg-dark | type-fairy 34 type-fire 74 white',
        moon: 'type-electric 22 white | type-electric 30 white', moonDark: 'type-ground 44 white | type-electric 58 white',
        aurora: 'gift | type-fairy', aurora2: 'type-ice | white',
        rock: 'type-ghost 46 type-water 44 bg-dark | type-water 52 type-ghost 52 white', rockDark: 'type-ghost 34 type-water 28 bg-dark | type-water 60 type-ghost 72 white',
        peak: 'type-water 34 white 64 type-ghost | white', peakDark: 'type-water 62 type-ghost 74 bg-dark | type-water 34 white',
        wood: 'type-water 30 type-grass 34 bg-dark | type-water 46 type-grass 52 white', woodDark: 'type-water 24 type-grass 20 bg-dark | type-water 60 type-grass 68 white',
        pine: 'type-grass 34 type-water 36 bg-darker | type-grass 40 type-water 72 type-ghost', pineDark: 'type-grass 26 type-water 20 bg-darker | type-grass 24 type-water 74 type-ghost',
        lit: 'type-water 22 white | white', snow: 'type-water 46 white 88 bg-dark | type-water 13 white', shade: 'type-water 74 white 72 bg-dark | type-water 28 white', deep: 'type-water 88 type-ghost 52 bg-dark | type-water 44 type-ghost 94 white',
        wall: 'type-fire 24 type-dark 58 bg-dark | type-fire 40 type-dark 78 white', wallDark: 'type-dark 40 bg-darker | type-dark 80 white', window: '#ffd75a', dark: 'type-water 26 type-dark 46 bg-darker | type-water 40 type-dark 62 white', star: 'white',
        storm: 'type-water 36 type-ghost 42 bg-darker | type-water 74 type-ghost 58 white', storm2: 'type-water 50 type-ghost 50 bg-dark | type-water 66 type-ice 44 white', flake: 'white', flakeFar: 'type-water 40 white 66 bg-dark | white',
        shadow: 'type-ghost 14 black | type-ghost 62 type-water 40 black', cord: '#f8f4ea', cord2: '#3a1220', cord3: '#cdc3b2', bubble: 'type-ice 34 white', bubble2: 'type-water 62 type-ghost 74 bg-dark | type-water 74 type-ghost', seal: 'gift', ray: 'reward | #ffc928', ray2: 'gift | gift-glow',
    };
    const wild = (a, b = 0) => abs(sin(a * 127.1 + b * 311.7 + 3.7) * 43758.5) % 1;  // The same every time

    function paintPlace(stage, color, cx) {
        const {W, H, light, dither, clamp, box, cell} = stage, tone = Object.fromEntries(Object.entries(PLACE).map(([name, spec]) => [name, color(spec)])), ink = Object.fromEntries(Object.entries(tone).map(([name, rgb]) => [name, packed(rgb)]));
        const sheet = () => { const picture = stage.canvas(W, H), g = stage.context(picture), data = g.createImageData(W, H); return {picture, g, data, cells: new Uint32Array(data.data.buffer)}; };
        const far = sheet(), near = sheet(), hill = sheet(), stars = [], lamps = [], chimneys = [], trees = [];
        const set = (to, x, y, value) => { x = round(x); y = round(y); if (x >= 0 && y >= 0 && x < W && y < H) to.cells[y * W + x] = value; };
        const line = H * 0.72, narrow = box.x < 130;
        const moon = {x: round(W * (narrow ? 0.77 : 0.865)), y: round(H * (narrow ? 0.135 : 0.225)), r: round(min(24, (narrow ? 0.09 : 0.1) * H))};
        // The sky, in bands that are mixed by dots, with two flat rings of light around the moon
        const bands = Array.from({length: 13}, (_, i) => (i < 7 ? blend(tone.top, tone.middle, i / 6) : blend(tone.middle, tone.low, (i - 6) / 6)));
        const lights = [0, light ? 0.24 : 0.07, light ? 0.46 : 0.15].map(k => bands.map(band => packed(blend(band, tone.moon, k))));
        const glow = [tone.aurora, tone.aurora2].map(other => [0.2, light ? 0.3 : 0.4].map(k => bands.map(band => packed(blend(band, other, k)))));
        const zones = new Uint8Array(W * H);  // The band of each cell, or 255 where the moon is too bright for the curtains
        for (let y = 0; y < H; y += 1) {
            const level = clamp(y / line) * 11.6;
            for (let x = 0; x < W; x += 1) {
                const band = min(12, floor(level) + (level % 1 > dither(x, y) ? 1 : 0)), off = hypot(x - moon.x, y - moon.y) / moon.r;
                far.cells[y * W + x] = lights[off < 1.75 ? 2 : off < 2.9 ? 1 : 0][band];
                zones[y * W + x] = off > 2.9 ? band : 255;
            }
        }
        far.g.putImageData(far.data, 0, 0);
        // Curtains of light, or thin clouds by day. They wander: each wave of theirs has a pace of its own.
        const reach = ceil(H * 0.5), plain = far.cells.slice(0, reach * W);
        const curtains = t => {
            far.cells.set(plain);
            for (let n = 0; n < 2; n += 1) for (let x = 0; x < W; x += 1) {
                const foot = H * (n ? 0.3 : 0.4) + H * 0.07 * sin(x / W * 7 + n * 2.4 + t / 23000) + 4 * sin(x / 13 + n - t / 11000), tall = H * (0.2 + 0.08 * sin(x / 9 + n * 4 + t / (n ? 9100 : 12300)) + 0.05 * sin(x / 4.3 - t / 7300));
                const strong = 0.5 + 0.45 * sin(x / W * 9 + n * 3 - t / 17000), end = min(reach - 1, floor(foot));
                for (let y = max(0, ceil(foot - tall)); y <= end; y += 1) {
                    const i = y * W + x, share = (1 - (foot - y) / tall) * strong, dots = dither(x, y);
                    if (share > dots + 0.12 && zones[i] !== 255) far.cells[i] = glow[n][share > 0.55 + dots * 0.4 ? 1 : 0][zones[i]];
                }
            }
            far.g.putImageData(far.data, 0, 0, 0, 0, W, reach);
        };
        if (!light) for (let i = 0; i < W * H / 520; i += 1) {
            const x = floor(wild(i, 1) * W), y = floor(wild(i, 2) ** 1.4 * H * 0.6), big = wild(i, 3) > 0.9;
            if (hypot(x - moon.x, y - moon.y) < moon.r * 2) continue;
            const share = big ? 0.9 : 0.35 + 0.4 * wild(i, 4);
            if (big || i % 4 === 0) stars.push({x, y, big, color: css(blend(tone.middle, tone.star, share)), pace: 5200 + 9000 * wild(i, 5), at: wild(i, 6)});  // These twinkle.
            else set(near, x, y, packed(blend(tone.middle, tone.star, share)));
        }
        for (let y = -moon.r; y <= moon.r; y += 1) for (let x = -moon.r; x <= moon.r; x += 1) {
            if (hypot(x, y) > moon.r + 0.3) continue;
            const spot = !light && [[-0.4, -0.25, 0.22], [0.3, 0.3, 0.27], [0.1, -0.55, 0.13], [-0.3, 0.5, 0.13]].some(([a, b, c]) => hypot(x / moon.r - a, y / moon.r - b) < c);
            set(near, moon.x + x, moon.y + y, spot || hypot(x + moon.r * 0.2, y + moon.r * 0.2) > moon.r ? ink.moonDark : ink.moon);
        }
        // Mountains: one side in the light of the moon
        const ridge = (peaks, base) => x => peaks.reduce((best, [at, high, slope], i) => { const y = base - high * H + abs(x - at * W) * slope + (wild(floor(x / 3), i) - 0.5) * 2.4; return y < best[0] ? [y, x < at * W + (wild(floor(x), 5) - 0.5) * 3, i] : best; }, [base, true, 0]);
        const range = (peaks, base, deep) => {
            const at = ridge(peaks, base);
            for (let x = 0; x < W; x += 1) {
                const [top, left, i] = at(x), high = peaks[i][1] * H, right = !left;
                for (let y = round(top); y < base + 6; y += 1) {
                    const down = (y - (base - high)) / high, cover = down < 0.42 + 0.14 * sin(x / 2.6 + i) + 0.08 * sin(x / 1.1);
                    const [bright, dark] = cover ? [tone.peak, tone.peakDark] : [tone.rock, tone.rockDark];
                    set(near, x, y, packed(blend(right ? bright : dark, tone.low, deep + (down > 0.7 && (down - 0.7) * 2.4 > dither(x, y) ? 0.25 : 0))));
                }
            }
        };
        range([[0.06, 0.34, 1.15], [0.3, 0.26, 0.9], [0.52, 0.3, 1], [0.74, 0.25, 0.95], [0.97, 0.37, 1.2]], line, 0.45);
        range([[0.16, 0.24, 0.95], [0.41, 0.15, 0.8], [0.64, 0.16, 0.8], [0.87, 0.25, 1]], line + 3, 0.12);
        const pine = (to, x, foot, tall, tones = [ink.lit, ink.pine, ink.pineDark, ink.snow]) => {
            const tiers = tall < 14 ? 2 : tall < 30 ? 3 : 5;
            for (let y = 0; y < tall; y += 1) {
                const k = y / tall, tier = (k * tiers) % 1, wide = tall * 0.3 * (0.18 + 0.82 * k) * (0.45 + 0.55 * tier) + 0.4;
                for (let dx = -ceil(wide); dx <= wide; dx += 1) {
                    if (abs(dx) > wide) continue;
                    const cover = tier < 0.5 - abs(dx) / wide * 0.22 + (wild(dx + x, y) - 0.5) * 0.2;
                    set(to, x + dx, foot - tall + y, cover ? tones[dx > wide * 0.35 ? 3 : 0] : tones[dx > wide * 0.15 ? 2 : 1]);
                }
            }
            for (let y = 0; y < max(1, tall * 0.08); y += 1) for (let dx = -tall / 40; dx <= tall / 40; dx += 1) set(to, x + dx, foot + y, tones[2]);
        };
        // The hills between, with a wood on them, and two houses that are still awake
        const mid = x => H * 0.765 - 5 * sin(x / W * 8 + 0.6) - 2.5 * sin(x / 17);
        for (let x = 0; x < W; x += 2) { const tall = 6 + 8 * wild(x, 7); pine(near, x + wild(x, 8) * 3, mid(x) + 1, tall, [packed(blend(tone.peak, tone.wood, 0.45)), ink.wood, ink.woodDark, ink.wood]); }
        for (let x = 0; x < W; x += 1) for (let y = round(mid(x)); y < H; y += 1) { const k = (y - mid(x)) / (H * 0.09); set(near, x, y, y - mid(x) < 1.4 ? ink.lit : k * 1.1 > dither(x, y) ? ink.shade : ink.snow); }
        const house = (x, big) => {
            const s = max(1, round(big)), foot = round(mid(x)) + 5 * s, put = (a, b, w, h, value) => { for (let i = 0; i < w * s; i += 1) for (let j = 0; j < h * s; j += 1) set(near, x + a * s + i, foot + b * s + j, value); };
            put(7, -19, 3, 6, ink.wallDark); put(6, -20, 5, 1, ink.lit);
            for (let i = 0; i < 7; i += 1) { put(-3 - i * 1.4, -17 + i, 8 + i * 2.8, 1, i < 5 ? ink.lit : ink.shade); }
            put(-9, -10, 20, 10, ink.wall); put(6, -10, 5, 10, ink.wallDark); put(-9, -10, 20, 1, ink.shade);
            put(-6, -7, 4, 4, ink.window); put(1, -7, 4, 7, ink.window); put(-4, -7, 0.5, 4, ink.wall); put(-6, -5, 4, 0.5, ink.wall); put(1, -7, 1, 7, ink.wallDark);
            chimneys.push({x: x + 8 * s, y: foot - 21 * s, s});
            lamps.push({x: x - 6 * s, y: foot - 7 * s, w: 4 * s, h: 4 * s, bars: s}, {x: x + 2 * s, y: foot - 7 * s, w: 3 * s, h: 7 * s, bars: 0});
        };
        // Two cabins in the wood, far away, below the pop-up
        const cabin = x => {
            const foot = round(mid(x)) + 5, put = (a, b, w, h, value) => { for (let i = 0; i < w; i += 1) for (let j = 0; j < h; j += 1) set(near, x + a + i, foot + b + j, value); };
            put(3, -11, 2, 4, ink.wallDark); put(3, -11, 2, 1, ink.lit);
            for (let i = 0; i < 4; i += 1) put(-2 - i, -9 + i, 5 + i * 2, 1, i < 3 ? ink.lit : ink.shade);
            put(-4, -5, 9, 5, ink.wall); put(3, -5, 2, 5, ink.wallDark); put(-4, -5, 9, 1, ink.shade);
            chimneys.push({x: x + 4, y: foot - 12, s: 0.6});
            lamps.push({x: x - 2, y: foot - 4, w: 3, h: 3, bars: 0});
        };
        const sides = narrow ? [[0.13, 1], [0.86, 1]] : [[0.115, max(1, W / 390)], [0.79, max(1, W / 390)]];
        sides.forEach(([at, big]) => house(round(W * at), big));
        (narrow ? [0.4, 0.62] : [0.405, 0.612]).forEach(at => cabin(round(W * at)));
        const [woods, unit] = [narrow ? [[0.02, 0.13], [0.27, 0.08], [0.98, 0.15], [0.73, 0.09]] : [[0.015, 0.3], [0.06, 0.2], [0.185, 0.17], [0.225, 0.11], [0.3, 0.09], [0.7, 0.1], [0.86, 0.15], [0.925, 0.21], [0.985, 0.33]], H];
        woods.forEach(([at, tall]) => { pine(near, round(W * at), H * 0.83, round(tall * unit)); if (tall > 0.12) trees.push({x: round(W * at), y: round(H * 0.83 - tall * unit), tall: tall * unit}); });
        // The snow in front, on a sheet of its own: it grows during the storm.
        const ground = Float32Array.from({length: W}, (_, x) => H * 0.825 - H * 0.045 * cos((x / W - 0.5) * 2 * PI) * -1 - H * 0.012 * sin(x / 23 + 1) - 1.2 * sin(x / 7));
        for (let x = 0; x < W; x += 1) for (let y = round(ground[x]); y < H; y += 1) {
            const down = y - ground[x], wave = down / (H * 0.17) + 0.22 * sin(x / 31 + down / 9);
            set(hill, x, y, down < 1.6 ? ink.lit : wave > 0.75 + dither(x, y) * 0.5 ? ink.deep : wave > 0.25 + dither(x, y) * 0.45 ? ink.shade : ink.snow);
        }
        for (const {g, data} of [near, hill]) g.putImageData(data, 0, 0);
        const place = {hill: hill.picture, ground, moon, narrow, tone, trees, chimneys, lamps, ink: Object.fromEntries(Object.entries(tone).map(([name, rgb]) => [name, css(rgb)]))};
        const pale = css(blend(tone.middle, tone.star, 0.4)), smoke = (light ? [0.95, 0.85, 0.7, 0.5] : [0.85, 0.66, 0.46, 0.26]).map(k => css(blend(light ? tone.rock : tone.middle, tone.peak, k)));
        const lived = {drawn: -1};
        // All of it as it is at a time: `t` is 0 until the show is over. `lit` tells which lamps are on.
        place.paint = (g, t, lit = () => true, extra = null) => {
            const step = floor(t / 250);
            if (step !== lived.drawn) { lived.drawn = step; curtains(step * 250); }
            g.drawImage(far.picture, 0, 0);
            for (const star of stars) {
                const k = (t / star.pace + star.at) % 1, arm = !star.big ? (k < 0.05 ? 1 : 0) : k < 0.03 || k > 0.06 && k < 0.09 ? 2 : k < 0.06 ? 3 : k > 0.5 && k < 0.56 ? 0 : 1;
                if (arm) { g.fillStyle = pale; g.fillRect(star.x - arm, star.y, arm * 2 + 1, 1); g.fillRect(star.x, star.y - arm, 1, arm * 2 + 1); }
                g.fillStyle = star.color;
                if (arm > 1) { g.fillRect(star.x - 1, star.y, 3, 1); g.fillRect(star.x, star.y - 1, 1, 3); } else g.fillRect(star.x, star.y, 1, 1);
            }
            extra?.(g);
            g.drawImage(near.picture, 0, 0);
            for (const {x, y, s} of chimneys) for (let i = 7; i >= 0; i -= 1) {  // Smoke, the oldest first
                const k = (t / 13000 + i / 8 + wild(x)) % 1, size = max(1, round((k < 0.5 ? 2 + 6 * k : 5 * (1 - k) / 0.5) * min(1.6, s))), high = k * 34 * s, lean = (3.4 * sin(k * 5 + t / 5200 + x) * k - 5 * k * k * (1 + 0.6 * sin(t / 19000 + x))) * s;
                g.fillStyle = smoke[min(3, floor(k * 4))];
                const [left, top] = [round(x + lean - size / 2), round(y - high - size / 2)];
                if (size < 3) g.fillRect(left, top, size, size); else { g.fillRect(left + 1, top, size - 2, size); g.fillRect(left, top + 1, size, size - 2); }
            }
            lamps.forEach((lamp, i) => {
                g.fillStyle = lit(i) ? place.ink.window : place.ink.dark; g.fillRect(lamp.x, lamp.y, lamp.w, lamp.h);
                if (lamp.bars) { g.fillStyle = place.ink.wall; g.fillRect(lamp.x + 2 * lamp.bars, lamp.y, 1, lamp.h); g.fillRect(lamp.x, lamp.y + 2 * lamp.bars, lamp.w, 1); }
            });
        };
        place.sky = stage.canvas(W, H);
        place.paint(stage.context(place.sky), 0);
        return place;
    }

    // Dots of one color, from none (0) to all (16), to fill rows with
    const dots = (stage, color) => Array.from({length: 17}, (_, share) => {
        const tile = stage.canvas(4, 4), g = stage.context(tile);
        g.fillStyle = color;
        for (let y = 0; y < 4; y += 1) for (let x = 0; x < 4; x += 1) if (stage.dither(x, y) * 16 < share) g.fillRect(x, y, 1, 1);
        return g.createPattern(tile, 'repeat');
    });

    // ---- What he has in his bag, and he himself, very far away ----
    const STAMPS = {
        boot: ['..kkkkkkk....', '.krrrrrrrk...', '.kwwwwwwwk...', '..krrrrrk....', '..krrrrrk....', '..krrrrRk....', '..krrrrRk....', '..krrrrrkkk..', '..krrrrrrrrk.', '.krrrrrrrrrRk', '.krrrrrrrrRRk', '.kddddddddddk', '.kdkkkkkddddk', '..kk....kkkk.'],
        letter: ['kkkkkkkkkkkkkkkk', 'kwwwwwwwwwwwwwwk', 'kwkwwwwwwwwwwkwk', 'kwwkwwwwwwwwkwwk', 'kwwwkwwwwwwkwwwk', 'kwwwwkwppwkwwwwk', 'kwwwkwkppkwkwwwk', 'kwwkwwwwwwwwkwwk', 'kwkwwwwwwwwwwkwk', 'kvvvvvvvvvvvvvvk', 'kkkkkkkkkkkkkkkk'],
        homeUp: ['.....................m..m.m', '...........ww........mm.mmm', '..........www....m...mmmmm.', '..........wwww...mmmmmmmm..', '...........wwww...mmmmmm...', '...mmmmmmmmmwwwmm...mmm....', '..mmmmmmmmmmmwwmmmmmmmmm...', '.mmmmmmmmmmmmmmmmmmmmmmmmmm', 'm.mmmmmpppppmmmmmmm.mmmmmmm', '..mmmmmpppppmmmmmm....mmmm.', '..mmmmmpppppmmmmm..........', '..mmm.mmm...mmm.mm.........', '..mm...mm...mm...mm........', '.mm...mm...mm...mm.........'],
        homeDown: ['.....................m..m.m', '.....................mm.mmm', '.................m...mmmmm.', '.................mmmmmmmm..', '..................mmmmmm...', '...mmmmmmmmmmmmmm...mmm....', '..mmmmmmmmmmwwmmmmmmmmmm...', '.mmmmmmmmmmwwwwmmmmmmmmmmmm', 'm.mmmmmpppwwwwmmmmm.mmmmmmm', '..mmmmmppwwwwmmmmm....mmmm.', '..mmmmmpppwwmmmmm..........', '..mmm.mmm...mmm.mm.........', '...mm..mm....mm..mm........', '....mm..mm....mm..mm.......'],
    };
    function stamp(stage, rows, colors) {
        const picture = stage.canvas(max(...rows.map(row => row.length)), rows.length), g = stage.context(picture);
        rows.forEach((row, y) => [...row].forEach((key, x) => { if (key !== '.') { g.fillStyle = colors[key]; g.fillRect(x, y, 1, 1); } }));
        return picture;
    }
    // The snowflake that he will remember: six arms with twigs, and a dark edge
    function sixArms(stage, colors) {
        const size = 23, picture = stage.canvas(size, size), g = stage.context(picture), cells = new Set(), put = (x, y) => cells.add(round(11 + x) + round(11 + y) * size);
        for (let i = 0; i < 6; i += 1) {
            const turn = i * PI / 3 + PI / 2, [dx, dy] = [cos(turn), sin(turn)];
            for (let far = 0; far <= 9; far += 0.5) put(dx * far, dy * far);
            for (const lean of [-1, 1]) for (let far = 0; far <= 3; far += 0.5) put(dx * 5 + cos(turn + lean * 0.95) * far, dy * 5 + sin(turn + lean * 0.95) * far);
        }
        const draw = (color, by) => { g.fillStyle = color; for (const i of cells) g.fillRect(i % size - by, floor(i / size) - by, 1 + by * 2, 1 + by * 2); };
        draw(colors.f, 1); draw(colors.w, 0);
        g.fillStyle = colors.w; g.fillRect(10, 10, 3, 3);
        return picture;
    }
    function crate(stage, colors) {  // A parcel that never fitted in there
        const picture = stage.canvas(58, 46), g = stage.context(picture), put = (color, ...at) => { g.fillStyle = colors[color]; g.fillRect(...at); };
        put('k', 1, 0, 56, 46); put('k', 0, 1, 58, 44); put('o', 2, 2, 54, 42); put('O', 46, 2, 10, 42); put('O', 2, 36, 54, 8); put('y', 2, 2, 44, 2);
        put('v', 24, 2, 10, 42); put('G', 24, 2, 2, 42); put('w', 7, 14, 13, 10); put('k', 9, 17, 9, 1); put('k', 9, 20, 6, 1);
        return picture;
    }
    const quarter = (stage, picture, turns) => {
        if (!turns) return picture;
        const flat = turns % 2, made = stage.canvas(flat ? picture.height : picture.width, flat ? picture.width : picture.height), g = stage.context(made);
        g.translate(made.width / 2, made.height / 2); g.rotate(turns * PI / 2); g.drawImage(picture, -picture.width / 2, -picture.height / 2);
        return made;
    };
    // Where snow can lie on a picture: the uppermost cell of each column, and how much room it has to the sides
    function bodyOf(stage, picture, flip = false) {
        const {width, height} = picture, made = stage.canvas(width, height), g = made.getContext('2d', {willReadFrequently: true});
        if (flip) { g.translate(width, 0); g.scale(-1, 1); }
        g.drawImage(picture, 0, 0);
        const {data} = g.getImageData(0, 0, width, height);
        const tops = Array.from({length: width}, (_, x) => { let y = 0; while (y < height && data[(y * width + x) * 4 + 3] <= 100) y += 1; return y + 3 > (height + 3) * 0.62 ? -1 : y; });
        const room = tops.map((top, x) => { let far = 1; while (far < 7 && [x - far, x + far].every(at => tops[at] >= 0 && abs(tops[at] - top) < 3 + far)) far += 1; return far; });
        let foot = height;
        while (foot > 1 && !data.subarray((foot - 1) * width * 4, foot * width * 4).some((part, i) => i % 4 === 3 && part > 100)) foot -= 1;
        return {picture: made, tops, room, foot, own: x => (flip ? width - 1 - x : x)};
    }
    // A picture with snow on it. `much` is 1 at the end of the show, 0 is none, and later there may be more.
    function dress(g, {picture, tops, room, own}, much, bright, dark, left, top) {
        g.drawImage(picture, left, top);
        tops.forEach((y, x) => {
            const i = own(x), high = y < 0 ? 0 : min(round(2 * much + (wild(i, 81) - 0.5) * 0.9), 1 + room[x]);
            if (high < 1) return;
            const thick = high + (sin(i / 2.3) > 0.1 ? 1 : 0);
            g.fillStyle = bright; g.fillRect(left + x, top + y - high, 1, thick);
            g.fillStyle = dark; g.fillRect(left + x, top + y - high + thick, 1, 1);
        });
    }
    function snowed(stage, picture, bright, dark) {
        const made = stage.canvas(picture.width, picture.height + 3);
        dress(stage.context(made), bodyOf(stage, picture), 1, bright, dark, 0, 3);
        return made;
    }

    // ---- The course of it, in ms since the gift is here ----
    //    0 the wind tears the present out of the pop-up     350 a shadow         900 he lands, and the box goes down into the snow
    // 1800 his nose is in the bag, and wrong things fly out 3180 the big one    3800 it comes down: now he sees the present
    // 4450 he shakes it off his antler                     4900 a snowflake on his nose
    // 5200 he breathes in, 5600 and in, 5950 and holds it  6250 the sneeze      6460 the Pokémon bursts out, as large as the window
    // 7300 it leaps into its present                        7470 the words       7740 it stands there    8880 a tiny moose is before the moon
    const [SHADE, LAND, RUMMAGE, POP, OUT, THUD, SEE, TOSS, CAUGHT, TICKLE, IN, HOLD, CHOO, BURST, LEAP, WORDS, REST, DONE] = [350, 900, 1800, 3180, 3260, 3800, 3950, 4450, 4800, 4900, 5200, 5950, 6250, 6460, 7300, 7470, 7740, 8880];
    const THROWS = [[2030, 'boot', -1], [2260, 'fish', 1], [2490, 'duck', -1], [2700, 'letter', 1], [2760, 'letter', -1], [2820, 'letter', 0.4], [POP, 'big', 1]];

    // His shadow before he is here: he himself in one color, with a paler edge
    function fallingShade(stage, moose, u, flap, color) {
        const shape = stage.canvas(212 * u, 196 * u), made = stage.canvas(shape.width, shape.height), g = stage.context(made), [x, y] = [round(106 * u), round(134 * u)], soft = max(2, round(2.4 * u));
        moose.draw(stage.context(shape), x, y, u, {flap, sx: 0.96, sy: 1.04, bag: {x: 61, y: -6, size: 0.72}, head: {mouth: 'none'}, headY: -4});
        const flat = stage.tinted(shape, color);
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1], [0.7, 0.7], [-0.7, 0.7], [0.7, -0.7], [-0.7, -0.7]]) g.drawImage(flat, round(dx * soft), round(dy * soft));
        const edge = stage.canvas(made.width, made.height), to = stage.context(edge);
        to.globalAlpha = 0.5; to.drawImage(made, 0, 0); to.globalAlpha = 1; to.drawImage(flat, 0, 0);
        return {picture: edge, x, y};
    }
    // A box of the code with its letter, just as the page shows it
    function tileOf(stage, code, {x, y, w, h}) {
        const picture = stage.canvas(w, h), g = stage.context(picture), {width, height} = picture, style = getComputedStyle(code), put = (color, ...at) => { g.fillStyle = color; g.fillRect(...at); };
        const line = style.backgroundColor, paper = /rgba?\([^)]*\)/.exec(style.backgroundImage)?.[0] || css(stage.rgb('bg-darker'));
        put(line, 4, 0, width - 8, height); put(line, 0, 4, width, height - 8);
        put(paper, 6, 2, width - 12, height - 4); put(paper, 2, 6, width - 4, height - 12);
        g.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = style.color;
        g.fillText(code.value, width / 2, height / 2 + 2);
        return {picture, x, y};
    }
    async function load(stage) {
        const S = stage.state, {W, H, cell, box, h, w, clamp, light} = stage;
        // The note has a font of its own. If it comes late, the note wraps differently, and the pop-up changes its size under the show.
        await Promise.all([...document.fonts].map(font => font.load().catch(() => null)));
        const moose = makeMoose(stage), color = moose.color;
        S.moose = moose;
        S.cx = round((box.x + box.w / 2) / cell);
        S.push = round(clamp(h - (box.y + box.h) - 8, 40, h * 0.28));  // How far the box goes down under him
        S.scale = min((box.y + S.push) / 112, w * 0.98 / 176);  // px for each unit of the drawing
        S.u = S.scale / cell;
        const place = S.place = paintPlace(stage, color, S.cx);
        S.veil = dots(stage, place.ink.storm); S.veil2 = dots(stage, place.ink.storm2);
        S.gold = dots(stage, place.ink.ray); S.purple = dots(stage, place.ink.ray2);
        S.fine = stage.layer(true, 1);
        const closed = size => { const picture = stage.canvas(80 * size, 66 * size); for (const part of ['inside', 'front', 'lid']) stage.context(picture).drawImage(stage.art[part], 0, 0, 80 * size, 66 * size); return picture; };
        S.present = closed(1);
        S.large = max(1.5, round(S.scale * 0.96) / 2);  // He is close to us, and so is the present on his antler.
        S.hung = closed(S.large);
        S.fall = [0.75, -0.9].map(flap => fallingShade(stage, moose, S.u, flap, place.ink.shadow));
        const c = Object.fromEntries(Object.entries({k: 'ink', r: 'type-fighting 74 type-fire', R: 'type-fighting 74 black', w: 'white', d: 'type-dark 50 black', p: 'bag', v: 'snowDark', g: 'gold', G: 'goldDark', b: 'type-water 60 type-ice', B: 'type-water 88 black', e: 'type-water 70 type-ghost', m: 'type-ghost 40 type-dark 66 black', f: 'type-water 74 type-ghost 88 black', o: 'type-ground 62 type-dark', O: 'type-ground 30 type-dark', y: 'type-ground 80 white'}).map(([key, name]) => [key, css(color(TONES[name] || name))]));
        const own = Object.fromEntries(Object.entries(STAMPS).map(([name, rows]) => [name, stamp(stage, rows, c)]));
        own.big = crate(stage, c);
        S.flake = sixArms(stage, c);
        const rectOf = element => { const {left: x, top: y, width, height} = element.getBoundingClientRect(); return {x, y, w: width, h: height}; };
        // The sprites of three Pokémon that aren't the gift, or things of ours
        const [fish, duck, big] = await Promise.all([129, 54, 143].map(number => stage.sprite(number)));
        const things = {boot: own.boot, letter: own.letter, fish: fish || stage.trim(moose.part('fish', 1, 1, 1, 0).picture), duck: duck || stage.trim(moose.part('clock', 1, 1, 1, 0).picture), big: big || own.big};
        S.art = Object.fromEntries(Object.entries(things).map(([name, picture]) => [name, [0, 1, 2, 3].map(turns => quarter(stage, picture, turns))]));
        S.alive = {fish: Boolean(fish), duck: Boolean(duck), big: Boolean(big)};
        S.capped = [c.w, c.v];
        S.snowy = Object.fromEntries(['fish', 'duck', 'big'].map(name => [name, snowed(stage, things[name], c.w, c.v)]));
        // Where they come down: beside the box, or below it in a narrow window
        const left = box.x / cell, right = (box.x + box.w) / cell, room = left > 60;
        const seat = (x, deep) => ({x: round(x), y: round(place.ground[clamp(round(x), 0, W - 1)] + deep)});
        S.seats = room ? {duck: seat(left * 0.66, H * 0.045), fish: seat(right + (W - right) * 0.24, H * 0.12), big: seat(right + (W - right) * 0.64, H * 0.055)}
            : {duck: seat(W * 0.17, H * 0.1), fish: seat(W * 0.47, H * 0.13), big: seat(W * 0.79, H * 0.11)};
        S.seats.big.x = min(S.seats.big.x, W - ceil(things.big.width / 2) - 1);
        S.room = room;
        S.tiles = stage.dom.codes.map(code => tileOf(stage, code, rectOf(code)));
        // Edges that snow lies on: the pop-up, the parts of the page, and the boxes of the code
        const edge = (rect, thick, code) => ({x: ceil(rect.x / cell) + 1, y: round(rect.y / cell), wide: floor(rect.w / cell) - 2, thick, code});
        const seen = ({x, y, w: wide}) => wide > 10 && y > 4 && y < h && x > -wide && x < w;
        S.lid = edge(box, 5);
        S.edges = [...stage.dom.page.querySelectorAll('.px-panel, .px-button, .portrait')].map(rectOf).filter(seen).map(rect => edge(rect, rect.w > 200 ? 3.4 : 2));
        S.codes = stage.dom.codes.map(rectOf).filter(seen).map(rect => edge(rect, 1.6, true));
        S.flakes = Array.from({length: round(min(620, W * H / 190))}, (_, i) => { const near = i % 9 === 0 ? 2 : i % 3 === 0 ? 1 : 0; return {x: stage.random() * W, y: stage.random() * H, near, fall: [0.9, 1.6, 2.7][near] * (0.8 + stage.random() * 0.5), at: stage.random() * 9, ux: 0, uy: 0}; });
        // Him, far away, with both beats of his wings
        S.far = [0.22, 0.36].map(size => [-0.75, 0.6].map(flap => {
            const u = S.u * size, picture = stage.canvas(200 * u, 190 * u);
            moose.draw(stage.context(picture), round(100 * u), round(130 * u), u, {flap, bag: {x: 60, y: -6, size: 0.72}, head: {mouth: 'none'}, lift: flap > 0 ? 3 : 0});
            return picture;
        }));
        const mist = color(PLACE.storm);
        S.mist = S.far.map(pair => pair.map(picture => [0.95, 0.9, 0.82].map(k => stage.tinted(picture, css(mist), k))));
        S.tiny = [own.homeUp, own.homeDown];
        S.tinyPale = S.tiny.map(picture => (light ? picture : stage.tinted(picture, css(color('type-ground 30 type-ghost 62 white')), 0.72)));
        // The star of the sneeze: white for one picture, and then in the colors of the gift
        const star = tints => {
            const picture = stage.canvas(W, H), g = stage.context(picture), reach = hypot(W, H) * 0.62, oy = S.nose = round((box.y + S.push) / cell - 12 * S.u);
            tints.forEach(([size, tint], ring) => {
                pen = {wide: W, high: H, scale: 1, cells: new Uint8Array(W * H), parts: new Uint8Array(W * H), names: {}, matrix: [1, 0, 0, 1, S.cx, oy]};
                fill(Array.from({length: 44}, (_, i) => { const far = reach * size * (i % 2 ? 0.34 + 0.12 * wild(i, 0) : 0.75 + 0.5 * wild(i, 4)), turn = (i + wild(i, ring) * 0.5) / 44 * 2 * PI; return [cos(turn) * far, sin(turn) * far]; }), 'white');
                const data = g.getImageData(0, 0, W, H), pixels = new Uint32Array(data.data.buffer), value = packed(color(tint));
                pen.cells.forEach((tone, i) => { if (tone) pixels[i] = value; });
                g.putImageData(data, 0, 0);
            });
            return picture;
        };
        S.burst = star([[1, 'white'], [0.74, 'type-electric 26 white'], [0.42, 'type-electric 62 white']]);
        S.burst2 = star([[1.12, light ? 'gift-glow 80 white' : 'gift'], [0.86, light ? '#ffc928' : 'reward'], [0.6, 'type-electric 40 white']]);
        S.life = beginLife(stage, things);
        Object.assign(S, {storm: 0, wind: 0, bits: [], puffs: [], thrown: [], shake: 0, lidSnow: 0, pageSnow: 0, codeSnow: 0, thick: 0, swing: 0.2, swung: 0, hook: null, air: 0, blow: 0, wave: 0, d: 0, n: 0, settled: {}});
    }

    // ---- Snow ----
    const profile = (x, wide) => min(1, 0.35 + min(x, wide - 1 - x) / 5) * (0.78 + 0.22 * sin(x / 5.3 + wide) + 0.12 * sin(x / 1.9));
    function drawEdge(g, S, {x, y, wide, thick}, share, drop = 0) {
        if (share < 0.06) return;
        drawTops(g, S, {x, y}, Array.from({length: wide}, (_, i) => round(profile(i, wide) * thick * share)), drop);
    }
    function drawTops(g, S, {x, y}, tops, drop) {  // Snow, as high as each column says
        const {snow, shade, lit} = S.place.ink;
        g.fillStyle = shade;  // A line around it, so that it shows on white too
        tops.forEach((top, i) => { if (top) g.fillRect(x + i, y + drop - top - 1, 1, top + 1); });
        g.fillStyle = lit;
        tops.forEach((top, i) => { if (top) g.fillRect(x + i, y + drop - top, 1, top); });
        g.fillStyle = snow;
        tops.forEach((top, i) => { if (top > 1) g.fillRect(x + i, y + drop - 1, 1, 1); });
    }
    function loosen(stage, {x, y, wide, thick}, share, power, drop = 0) {  // The snow of an edge jumps up.
        const {bits} = stage.state, count = share * wide * thick * 0.34;
        for (let i = 0; i < count && bits.length < 520; i += 1) bits.push({x: x + stage.random() * wide, y: y + drop - 1, vx: (stage.random() - 0.5) * 3.4, vy: -power * (0.35 + stage.random() * 0.85), size: stage.random() > 0.72 ? 2 : 1});
    }
    function puff(stage, x, y, vx, vy, size, life, behind = false) { stage.state.puffs.push({x, y, vx, vy, size, life, left: life, behind}); }
    function drawPuffs(stage, g, behind) {
        const S = stage.state;
        for (const one of S.puffs) {
            if (one.behind !== behind) continue;
            const k = one.left / one.life, u = max(1, round(one.size * min(1, k * 1.7) * 6)) / 6, {picture, ox, oy} = S.moose.part('puff', u, 1, 1, 0);
            g.drawImage(picture, round(one.x) - ox, round(one.y) - oy);
        }
    }
    function drawLoose(stage, g) {
        const S = stage.state;
        g.fillStyle = S.place.ink.lit;
        S.bits = S.bits.filter(bit => { bit.vy += 0.62; bit.x += bit.vx; bit.y += bit.vy; g.fillRect(round(bit.x), round(bit.y), bit.size, bit.size); return bit.y < stage.H; });
        S.puffs = S.puffs.filter(one => {
            one.x += one.vx; one.y += one.vy; one.vx *= 0.88; one.vy *= 0.88; one.left -= 1;
            return one.left > 0;
        });
    }
    function moveFlakes(stage) {
        const S = stage.state, {W, H} = stage, nose = [S.cx, S.nose];
        for (const flake of S.flakes) {
            const deep = [0.5, 1, 1.7][flake.near];
            let [vx, vy] = [S.wind * deep + sin(S.n / 9 + flake.at) * 0.35, flake.fall * (S.wave ? 0.45 : 0.8 + S.storm * 0.5) * (1 - S.hush)];
            if (S.held) { [flake.lx, flake.ly] = [0, 0]; if (S.held < 3) flake.x += vx * 0.3; continue; }
            if (S.air > 0) {
                const [dx, dy] = [nose[0] - flake.x, nose[1] - flake.y], far = hypot(dx, dy) || 1, pull = S.air * (2 + 520 / (far + 26)) * deep ** 0.4;
                [vx, vy] = [vx * (1 - S.air) + dx / far * pull, vy * (1 - S.air) + dy / far * pull];
                if (far < 9 + pull) { const turn = stage.random() * 2 * PI; [flake.x, flake.y] = [nose[0] + cos(turn) * W * 0.62, nose[1] + sin(turn) * H * 0.7]; continue; }
            }
            if (S.blow > 0.02) { const [dx, dy] = [flake.x - nose[0], flake.y - nose[1]], far = hypot(dx, dy) || 1; vx += dx / far * S.blow * 22; vy += dy / far * S.blow * 22; }
            [flake.lx, flake.ly] = [vx, vy];
            flake.x = ((flake.x + vx) % W + W) % W;
            flake.y += vy;
            if (flake.y > H) { flake.y -= H; flake.x = stage.random() * W; } else if (flake.y < -4) flake.y += H;
        }
    }
    function drawFlakes(stage, g, from, to) {
        const S = stage.state, count = S.flakes.length * (S.wave >= 1 ? 0.42 : 0.35 + 0.65 * S.storm);
        const fast = !S.held && (S.air > 0.3 || S.blow > 0.2);
        g.fillStyle = S.place.ink.lit;
        for (let i = 0; i < count; i += 1) {
            const flake = S.flakes[i];
            if (flake.near < from || flake.near > to) continue;
            const x = floor(flake.x), y = floor(flake.y);
            if (fast) { for (let k = 0; k < 2 + flake.near * 2; k += 1) g.fillRect(round(x - flake.lx * k * 0.22), round(y - flake.ly * k * 0.22), flake.near ? 2 : 1, flake.near ? 2 : 1); continue; }
            if (flake.near === 2) { g.fillRect(x - 1, y, 3, 1); g.fillRect(x, y - 1, 1, 3); if (i % 2) g.fillRect(x, y, 2, 2); } else g.fillRect(x, y, 1 + (flake.near && i % 2), 1 + (flake.near && i % 2));
        }
    }

    // ---- The window: storm, or the evening after it ----
    function rows(g, patterns, share, W, H, step = 4) {  // share(y) from 0 to 1
        for (let y = 0; y < H; y += step) { const level = min(16, max(0, round(share(y) * 16))); if (level) { g.fillStyle = patterns[level]; g.fillRect(0, y, W, step); } }
    }
    function drawPlace(stage) {
        const S = stage.state, {back, W, H} = stage, {place} = S;
        if (S.wave < 1) {
            rows(back, S.veil, y => min(0.5 + S.thick, S.storm * 1.1 - y / H * 0.45 - 0.08 + S.thick * 0.6), W, H);
            rows(back, S.veil2, y => (S.storm - 0.35) * (0.25 + 0.3 * S.thick) * (0.5 + 0.5 * sin(y / 17 + S.n / 30)), W, H);
            for (const edge of S.edges) drawEdge(back, S, edge, S.pageSnow);
        }
        if (S.wave > 0) {
            if (S.wave >= 1) back.drawImage(place.sky, 0, 0);
            else {  // The sneeze rolls over the window, and leaves the evening behind it.
                const reach = S.wave * hypot(max(S.cx, W - S.cx), max(S.nose, H - S.nose)) * 1.06;
                for (let y = 0; y < H; y += 2) {
                    const dy = y - S.nose, half = reach > abs(dy) ? sqrt(reach * reach - dy * dy) + 5 * sin(y / 5 + S.n) + 3 * sin(y / 2.1) : 0;
                    if (half < 1) continue;
                    const from = max(0, round(S.cx - half)), wide = min(W, round(S.cx + half)) - from;
                    if (wide > 0) back.drawImage(place.sky, from, y, wide, 2, from, y, wide, 2);
                }
            }
        }
        if (S.tinyAt) drawTiny(S, back, ...S.tinyAt);
        const up = S.wave ? 0 : round((1 - S.storm) * H * 0.26);  // The snow on the ground grows.
        if (up < H * 0.22) back.drawImage(place.hill, 0, up + S.jolt);
    }

    // ---- Things that fly out of the bag ----
    function drawThing(stage, one, front, t) {
        const S = stage.state, q = (t - one.at) / one.long, g = q < 1 || (!S.room && t < CHOO + 350) ? front : stage.back;
        if (q < 0) return;
        const [name, seat] = [one.name, one.to];
        if (q < 1) {
            const x = stage.lerp(one.from[0], seat.x, q), y = stage.lerp(one.from[1], seat.y, q) - 4 * one.high * q * (1 - q);
            const picture = S.art[name][floor(q * one.spins * 4) % 4];
            return g.drawImage(picture, round(x - picture.width / 2), round(y - picture.height));
        }
        if (one.gone) return;
        if (!one.down) {
            one.down = true;
            const heavy = name === 'big';
            for (let i = 0; i < (heavy ? 18 : 6); i += 1) {
                const dir = i % 2 ? 1 : -1, wide = S.art[name][0].width * 0.4;
                puff(stage, seat.x + dir * wide * (0.6 + stage.random() * 0.5), seat.y - stage.random() * 4, dir * stage.random() * (heavy ? 7 : 2.5), -stage.random() * (heavy ? 7 : 2.4), (heavy ? 0.45 : 0.25) + stage.random() * (heavy ? 0.6 : 0.2), (heavy ? 10 : 7) + i % 5, heavy && i % 3 === 0);
            }
            if (heavy) thud(stage, 1);
        }
        drawSeated(stage, g, name, t, one.at + one.long);
    }
    // How they take it: one flops, one looks around, and the big one sleeps through everything.
    function drawSeated(stage, g, name, t, since) {
        const S = stage.state, seat = S.seats[name], out = t - since, side = seat.x < S.cx ? -1 : 1;
        const calm = t >= DONE - 1, snowy = t > CHOO + 260;
        let [x, y, turned, flip] = [seat.x, seat.y, false, side > 0];
        const land = max(0, 1 - out / 260);
        let [sx, sy] = [1 + 0.22 * land, 1 - 0.28 * land];
        if (name === 'duck') { if (t < IN && out > 300) flip = floor((out - 300) / 330) % 2 === 1; else flip = false; }
        if (name === 'fish' && S.alive.fish && !calm && t < CHOO + 900) { const hop = (out % 520) / 520; if (hop < 0.6) y -= round(4 * 7 * (hop / 0.6) * (1 - hop / 0.6)); turned = floor(out / 260) % 2 === 1; }
        if (name === 'big' && !calm && t < CHOO) sy *= 1 + 0.02 * sin(t / 260);
        if (S.air > 0.05) {  // His breath pulls at everybody.
            const pull = S.air * (name === 'big' ? 2 : name === 'fish' ? 15 : 8);
            x -= side * pull; x += S.n % 2 ? 1 : 0;
            if (name === 'fish') { y -= S.air * 15; turned = beat(S); }
        }
        if (S.blow > 0.02) { x += side * S.blow * (name === 'big' ? 4 : 16); y -= name === 'big' ? 0 : 9 * sin(min(1, (t - CHOO) / 420) * PI); }
        const picture = snowy ? S.snowy[name] : S.art[name][turned ? 1 : 0], [wide, high] = [round(picture.width * sx), round(picture.height * sy)];
        if (!turned && S.air < 0.1) { g.fillStyle = S.place.ink.deep; g.fillRect(round(seat.x - wide * 0.42), seat.y - 1, round(wide * 0.84), 2); g.fillRect(round(seat.x - wide * 0.34), seat.y + 1, round(wide * 0.68), 1); }
        const left = round(x - wide / 2), top = round(y - high);
        if (!flip) return g.drawImage(picture, left, top, wide, high);
        g.save(); g.translate(left + wide, 0); g.scale(-1, 1); g.drawImage(picture, 0, top, wide, high); g.restore();
    }
    function thud(stage, power) {  // Everything jumps.
        const S = stage.state;
        S.shake = max(S.shake, power); S.shakeAt = S.n;
        S.edges.forEach(edge => loosen(stage, edge, S.pageSnow, 7 * power));
        S.pageSnow = 0;
        S.swung += 0.2 * power;
    }

    // ---- The storm: the same while the server answers, and until he lands ----
    function weather(stage) {
        const S = stage.state;
        S.n += 1;
        S.hush = S.hush || 0;
        S.jolt = 0;
        moveFlakes(stage);
    }
    function wait(stage, t, n) {
        const S = stage.state, {back, front, W, H, span, ease, lerp, dom} = stage;
        S.storm = min(0.86, 1 - Math.exp(-t / 2300));
        const gust = max(0, sin(t / 820 - 0.9)) ** 3;
        S.wind = -0.7 - S.storm * 1.2 - gust * 4;
        S.lidSnow = min(1, t / 3400); S.pageSnow = min(1, t / 4200); S.codeSnow = min(1, t / 2800);
        weather(stage);
        drawPlace(stage);
        // Something is out there. It has a hard time.
        const time = t % 5600, pass = time < 2700 ? 0 : 1, q = span(time, pass ? 3000 : 650, pass ? 5300 : 2500);
        S.flyer = null;
        if (q > 0 && q < 1) {
            const blown = q > 0.72 ? ease.in((q - 0.72) / 0.28) : 0, narrow = S.place.narrow;
            const [from, to, high] = pass ? [-0.08, narrow ? 0.4 : 0.2, narrow ? 0.17 : 0.4] : [1.06, narrow ? 0.55 : 0.72, 0.15];
            const x = lerp(from * W, to * W, ease.out(min(1, q / 0.72))) + (pass ? -1 : 1) * blown * W * 0.5, y = high * H + 6 * sin(t / 170) + blown * -H * 0.12 + 3 * sin(t / 90);
            const mist = q < 0.16 || blown > 0.35 ? 0 : q < 0.34 || blown ? 1 : 2, picture = S.mist[pass][n % 4 < 2 ? 0 : 1][mist];
            S.flyer = {x, y, pass};
            back.save(); back.translate(round(x), round(y));
            if (blown) back.rotate(floor(blown * 6) * PI / 2 * (pass ? -1 : 1));
            back.drawImage(picture, -round(picture.width / 2), -round(picture.height / 2)); back.restore();
        }
        drawEdge(back, S, S.lid, S.lidSnow);
        drawFlakes(stage, back, 0, 1);
        for (const edge of S.codes) drawEdge(front, S, edge, S.codeSnow);
        drawFlakes(stage, front, 2, 2);
        const [jx, jy] = gust > 0.25 ? [n % 2 ? -2 : 1, n % 4 === 1 ? -2 : 0] : [0, 0];
        stage.set(dom.present, {transform: `translate(${jx}px, ${jy}px)`});
        // Copies lie over the present and the code of the page, which are gone at once when the answer comes.
        S.fine.drawImage(S.present, stage.present.x + jx, stage.present.y + jy);
        for (const {picture, x, y} of S.tiles) S.fine.drawImage(picture, x, y);
    }

    // ---- The box and the page ----
    const spring = (q, speed, soft) => 1 - Math.exp(-soft * q) * cos(speed * q);
    function boxDown(S, t, stage) {  // How far it has gone down, in px
        const {span, ease} = stage;
        if (t < LAND) return 0;
        const deep = S.push * spring((t - LAND) / 1000, 21, 7.5);
        if (t >= REST - 45) { const q = t - REST + 45; return t < DONE - 200 ? 13 * sin(min(1, q / 420) * PI * 2) * Math.exp(-q / 150) : 0; }
        if (t < CHOO + 170) return deep - 15 * S.air + (t > THUD ? 13 * Math.exp(-(t - THUD) / 110) * -cos((t - THUD) / 38) : 0) + (t > CAUGHT ? 9 * Math.exp(-(t - CAUGHT) / 90) * cos((t - CAUGHT) / 40) : 0) + (t > CHOO ? 26 : 0);
        const q = (t - CHOO - 170) / 1000;
        return (S.push + 26) * Math.exp(-7 * q) * cos(12.5 * q) * (1 - ease.in(span(t, CHOO + 400, REST - 40)));
    }
    function moveWindow(stage, t) {
        const S = stage.state, {box, page} = stage.dom, since = (S.n - (S.shakeAt || 0)) / 24;
        const force = S.shake * Math.exp(-since * 5), swing = cos(since * 26), turn = force * swing * 1.5;
        S.jolt = round(force * -6 * abs(sin(since * 13)));
        const choo = t > CHOO ? Math.exp(-(t - CHOO) / 190) : 0;
        stage.set(page, {transformOrigin: '50% 100%', transform: `translate(${round(force * swing * 5)}px, ${round(-force * 26 * abs(sin(since * 13)) - S.air * 14 + choo * 50)}px) rotate(${(turn + choo * 2.4).toFixed(2)}deg) scale(${(1 + force * 0.02 + S.air * 0.03 + choo * 0.1).toFixed(3)})`});
        const tremble = t > HOLD && t < CHOO ? (S.n % 2 ? 2 : -2) : 0;
        stage.set(box, {transform: abs(S.d) > 0.3 || t < REST - 60 ? `translate(${tremble}px, ${S.d.toFixed(1)}px) rotate(${(t < CHOO ? turn * 0.9 : 0).toFixed(2)}deg)` : 'none'});
    }

    // ---- What he does ----
    const beat = S => floor(S.n / 4) % 2 === 1;  // Slow enough that nothing flickers
    function poseAt(stage, t, S) {
        const {span, lerp, ease} = stage, side = {x: 61, y: -6, size: 0.72};
        const pose = {bag: side, flap: 0.3 + 0.15 * sin(t / 300), sx: 1, sy: 1, head: {mouth: 'smile', snowy: 1}, headX: 0, headY: 0, y: 0, lift: 0}, {head} = pose;
        const land = (t - LAND) / 1000;
        if (t < LAND) return Object.assign(pose, {y: -(LAND - t) / 130 * (stage.box.y / S.scale + 34), sx: 0.88, sy: 1.2, flap: beat(S) ? -0.9 : 0.75, head: {mouth: 'open', eyes: 'wide', brow: 1, lookY: 1, ears: -0.6, snowy: 1}, headY: -5});
        const squash = Math.exp(-land * 7) * cos(land * 21);
        pose.sy = 1 - 0.3 * squash; pose.sx = 1 + 0.2 * squash; pose.headY = 9 * Math.exp(-land * 5.5) * cos(land * 21 - 0.8);
        const thudded = t > THUD ? Math.exp(-(t - THUD) / 120) * cos((t - THUD) / 42) : 0;
        pose.headY -= 7 * thudded; pose.sy += 0.07 * thudded;
        if (t < LAND + 330) { Object.assign(head, {eyes: 'shut', mouth: 'tight', brow: -1}); pose.flap = beat(S) ? -0.6 : 0.6; }
        else if (t < RUMMAGE) {  // Is this the right window?
            const look = t < 1420 ? -1 : t < 1580 ? 1 : 0;
            Object.assign(head, {lookX: look, tilt: look * 0.08});
            if (!look) { Object.assign(head, {eyes: 'happy', mouth: 'grin', brow: 1}); pose.headY -= 3 * sin(span(t, 1580, RUMMAGE) * PI); }
        } else if (t < OUT) {
            const slide = ease.inOut(span(t, RUMMAGE, RUMMAGE + 150)), into = ease.out(span(t, RUMMAGE + 90, RUMMAGE + 230));
            pose.bag = {x: lerp(61, 0, slide), y: lerp(-6, 0, slide), size: lerp(0.72, 1.06, slide), open: slide > 0.6};
            const last = [...THROWS].reverse().find(([at]) => t >= at), kick = last ? Math.exp(-(t - last[0]) / 85) : 0, dig = sin(t / 85);
            const hard = span(t, 2880, 2960) * (t < POP ? 1 : 0);  // There is something big in there.
            Object.assign(head, {mouth: 'none', lookX: last && t - last[0] < 130 ? last[2] : -0.6 * sin(t / 90), lookY: kick > 0.4 ? -1 : 0.7, tilt: 0.09 * dig * (1 - hard) + (last?.[2] || 0) * 0.16 * kick, ears: 0.3 * dig});
            pose.headY += into * 15 + 2.5 * dig - 9 * kick;
            if (hard) { const tug = abs(sin((t - 2880) / 96)); Object.assign(head, {eyes: 'shut', brow: -1, tilt: beat(S) ? 0.05 : -0.05}); pose.headX += S.n % 2 ? 0.7 : -0.7; pose.headY += 2 - 9 * tug; pose.bag.y -= 3 * tug; pose.flap = beat(S) ? -0.9 : 0.75; pose.sy = 1 + 0.06 * tug; }
        } else if (t < SEE) {  // Nothing left in there. The big one comes down.
            const slide = ease.inOut(span(t, 3420, 3560));
            pose.bag = {x: lerp(0, 61, slide), y: lerp(0, -6, slide), size: lerp(1.06, 0.72, slide), open: slide < 0.4};
            if (t < 3420) { Object.assign(head, {mouth: 'none', eyes: 'wide', lookX: 1, lookY: -1, ears: -0.5, brow: 1}); pose.headY += 4; }
            else if (t < THUD) { Object.assign(head, {mouth: 'flat', lookX: 0.5, lookY: 0.8, brow: -1, ears: 0.5, tilt: 0.09}); pose.headY += 2; } else { Object.assign(head, {mouth: 'oh', eyes: 'wide', ears: -0.6, brow: 1}); pose.flap = beat(S) ? -0.75 : 0.6; }
        } else if (t < TOSS) {
            if (t < 4200) Object.assign(head, {mouth: 'oh', eyes: 'wide', lookX: -1, lookY: -0.75, ears: -0.4, brow: 1, tilt: 0.05});
            else { Object.assign(head, {mouth: 'grin', eyes: 'happy', brow: 1}); pose.headY -= 4 * abs(sin((t - 4200) / 80)); pose.flap = beat(S) ? -0.75 : 0.45; }
        } else if (t < IN) {
            const swing = span(t, TOSS, TOSS + 330);
            if (swing < 1) { Object.assign(head, {mouth: 'grin', eyes: 'open', lookX: lerp(-1, 0.2, swing), lookY: 0.5, tilt: swing < 0.3 ? 0.2 * swing / 0.3 : lerp(0.2, -0.3, ease.out((swing - 0.3) / 0.5 > 1 ? 1 : (swing - 0.3) / 0.5)) * (swing > 0.85 ? 0.4 : 1)}); }
            else if (t < TICKLE - 40) Object.assign(head, {mouth: 'smile', eyes: 'open', lookY: -0.9, lookX: 0});
            else { Object.assign(head, {mouth: t < IN - 140 ? 'smile' : 'tight', eyes: 'cross', brow: t > IN - 140 ? 1 : 0, flare: (S.n % 4 < 2 ? 0.25 : 0)}); pose.headX = t > IN - 180 ? (S.n % 2 ? 0.8 : -0.8) : 0; }
        } else if (t < HOLD) {
            Object.assign(head, {mouth: 'open', eyes: 'open', lids: 0.35 + 0.35 * S.air, lookY: -0.6, puff: S.air * 0.7, flare: 0.5 + 0.5 * S.air, brow: 1, tilt: 0, ears: -0.3 * S.air});
            pose.headY -= 13 * S.air; pose.chest = S.air; pose.sy = 1 + 0.07 * S.air; pose.flap = 0.3 - 0.9 * S.air;
        } else if (t < CHOO) {
            Object.assign(head, {mouth: 'tight', eyes: t < HOLD + 110 ? 'wide' : 'shut', lookY: 0, puff: 1.2, flare: 0, brow: t < HOLD + 110 ? 1 : -1, ears: -0.5});
            pose.headY -= 12; pose.headX = S.n % 2 ? 0.9 : -0.9; pose.chest = 1.2; pose.sy = 1.08; pose.flap = -0.6;
        } else {
            const up = t - CHOO - 170;
            Object.assign(head, {mouth: 'roar', eyes: 'shut', flare: 1, stretch: 1, brow: -1, ears: 0.7, snowy: 0});
            pose.flap = beat(S) ? -0.9 : 0.75;
            if (up < 0) { pose.headY = t < CHOO + 50 ? 12 : 8 + (S.n % 2 ? 2 : 0); pose.sy = t < CHOO + 50 ? 0.8 : 0.88; pose.sx = 1.12; } else { pose.y = -(up * 0.1 + up * up * 0.0024); pose.sy = 1.2; pose.sx = 0.92; pose.headY = 6; }
        }
        return pose;
    }
    // Where the present hangs on his antler, in cells: on a tine, or in the notch above its middle if the window is narrow
    function hookAt(S, pose, x, y) {
        const at = S.place.narrow ? [-63, -93] : [-80.5, -71.5], turn = pose.head.tilt || 0, [dx, dy] = [at[0], at[1] + 24];
        return [x + (cos(turn) * dx - sin(turn) * dy + pose.headX) * S.u * pose.sx, y + (sin(turn) * dx + cos(turn) * dy - 24 + pose.headY) * S.u * pose.sy];
    }
    // The bow has a long loop, and that is over the antler. The present swings on it.
    function swingPresent(stage, S, pose, x, y) {
        const [hx, hy] = hookAt(S, pose, x, y), long = (S.place.narrow ? 47 : 19) * S.u, [dx, dy] = S.hook ? [hx - S.hook[0], hy - S.hook[1]] : [0, 0];
        S.hook = [hx, hy];
        S.swung = (S.swung - S.swing * 0.16 + max(-9, min(9, dx)) * 0.045 + max(-9, min(9, dy)) * 0.012 * (S.swing < 0 ? -1 : 1)) * 0.94;
        S.swing = max(-0.9, min(0.9, S.swing + S.swung));
        return {from: [hx, hy], to: [hx - sin(S.swing) * long, hy + cos(S.swing) * long]};
    }
    function drawStrand(g, S, {from, to}, side) {  // One half of the loop: -1 is behind the antler, 1 in front of it
        const [dx, dy] = [to[0] - from[0], to[1] - from[1]], n = ceil(hypot(dx, dy)), wide = max(2, round(1.7 * S.u)), belly = side * 2.6 * S.u;
        const at = Array.from({length: n + 1}, (_, i) => { const k = i / n, out = belly * sin(min(1, k * 1.15) * PI) + side * wide * 0.3; return [round(from[0] + dx * k + out * dy / n - wide / 2), round(from[1] + dy * k - out * dx / n - wide / 2)]; });
        g.fillStyle = S.place.ink.cord2; at.forEach(([x, y]) => g.fillRect(x - 1, y - 1, wide + 2, wide + 2));
        g.fillStyle = side > 0 ? S.place.ink.cord : S.place.ink.cord3; at.forEach(([x, y]) => g.fillRect(x, y, wide, wide));
    }
    function drawTurned(g, picture, x, y, turn, px, py, step = 12) {  // Around (px, py) of the picture, in px of the window
        g.save(); g.translate(round(x), round(y)); g.rotate(round(turn / PI * 180 / step) * step / 180 * PI); g.drawImage(picture, -px, -py); g.restore();
    }

    // The light out of the present, in beams that thin out
    function drawBeams(stage, g, t) {
        const S = stage.state, {present, cell, W, span} = stage, on = span(t, BURST, BURST + 170), off = span(t, LEAP + 60, REST + 40);
        if (!on || off >= 1) return;
        const x = (present.x + 40) / cell, y = floor((present.y + S.d + 26) / cell), reach = y * on, share = round((1 - off) * 8 * on);
        for (let i = 0; i < 9; i += 1) {
            const lean = (i - 4) * 0.33 + 0.05 * sin(S.n / 9 + i), wide = 0.075 + 0.03 * (i % 2);
            g.fillStyle = (i % 2 ? S.purple : S.gold)[max(1, i % 2 ? share - 2 : share)];
            for (let up = 2; up < reach; up += 2) {
                const middle = x + Math.tan(lean) * up, half = max(0.6, up * wide / cos(lean) ** 2);
                if (middle + half > 0 && middle - half < W) g.fillRect(round(middle - half), y - up, round(half * 2), 2);
            }
            g.fillStyle = (i % 2 ? S.purple : S.gold)[max(1, min(16, i % 2 ? share + 1 : share + 6))];  // Brighter in the middle
            for (let up = 2; up < reach; up += 2) { const middle = x + Math.tan(lean) * up, half = max(0.5, up * wide / cos(lean) ** 2 * 0.45); if (middle + half > 0 && middle - half < W) g.fillRect(round(middle - half), y - up, round(half * 2), 2); }
        }
    }
    function drawGift(stage, g, y, lid, x = stage.present.x) {
        const {art} = stage;
        g.drawImage(art.inside, x, y, 80, 66);
        return () => { g.drawImage(art.front, x, y, 80, 66); if (lid) g.drawImage(art.lid, x, y, 80, 66); };
    }
    // The Pokémon, as large as the window allows, with a bright edge all around: as a shape in the color of the gift, half of it, and as it is
    function makeHero(stage) {
        const {mon, w, h, canvas, context, tinted, light} = stage, color = stage.state.moose.color;
        const most = min(h * 0.8 / mon.h, w * 0.86 / mon.w, 14), size = most < 2 ? 1 : most < 4 ? 2 : floor(most / 2) * 2, fine = size < 2 ? 1 : size % 4 ? 2 : 4, grain = size / fine;
        const large = fine > 1 ? stage.smooth(mon.image, fine / 2) : mon.image, edge = grain < 2 ? 4 : 3, wide = large.width + edge * 2, high = large.height + edge * 2;
        const cut = canvas(wide, high), rim = [tinted(large, css(color(light ? 'gift' : 'gift 60 black'))), tinted(large, 'white')], g = context(cut);
        const around = (flat, by) => { for (let dy = -by; dy <= by; dy += 1) for (let dx = -by; dx <= by; dx += 1) if (hypot(dx, dy) <= by + 0.35) g.drawImage(flat, edge + dx, edge + dy); };
        around(rim[0], edge); around(rim[1], max(1, edge - 1));
        g.drawImage(large, edge, edge);
        const bottom = min(h * 0.95, (h + mon.h * size) / 2 + h * 0.03);
        return {size, fine, edge, bottom, looks: [tinted(cut, css(color(light ? 'gift-glow 60 white' : 'gift 40 white'))), tinted(cut, css(color(light ? 'gift-glow 60 white' : 'gift 40 white')), 0.8), cut]};
    }
    // It bursts out of the present towards us, shows itself, is glad, and leaps back into its present, small.
    function drawMon(stage, g, t) {
        const S = stage.state, {mon, rest, rim, h, span, ease, lerp} = stage, hero = S.hero, out = t - BURST;
        const middle = rest.x + rest.w / 2, home = rest.y + rest.h, back = span(t, LEAP, REST - 45);
        let [size, bottom, wide, high] = [hero.size, hero.bottom, 1, 1];
        if (t < LEAP) {
            const k = span(out, 0, 210), glad = span(out, 400, 700), crouch = ease.out(span(t, LEAP - 100, LEAP));
            size = lerp(0.9, hero.size, out < 210 ? 1.12 * ease.out(k) : 1 + 0.12 * Math.exp(-(out - 210) / 60));
            bottom = lerp(rim + 20 + S.d, hero.bottom, ease.out(k)) - h * 0.055 * 4 * glad * (1 - glad);
            const press = 0.07 * Math.exp(-max(0, out - 700) / 60) * (out > 700 ? 1 : 0) - 0.05 * sin(glad * PI) + 0.17 * crouch + 0.06 * sin(span(out, 330, 400) * PI);
            high = 1 - press; wide = 1 + press * 0.8;
        } else if (back < 1) {  // Up, over the pop-up, and down into its present
            const top = max(rim - 96, mon.h * 2.4 + 8), up = span(back, 0, 0.5), fall = span(back, 0.5, 1), half = min(2.4, hero.size);
            size = fall ? lerp(half, 1, ease.in(min(1, fall / 0.8))) : lerp(hero.size, half, ease.out(up));
            bottom = fall ? lerp(top, home, ease.in(fall)) : lerp(hero.bottom, top, ease.out(up));
            high = up < 0.8 || fall > 0.4 ? 1.12 : 0.95; wide = 2 - high;
        } else { size = 1; bottom = home; high = 0.9; wide = 1.1; }
        if (t >= REST) { size = high = wide = 1; bottom = home; }
        if (size < 1.2 && back > 0) {  // Its legs may hang over the sides.
            const [w1, h1] = [round(rest.w * wide), round(rest.h * high)];
            return g.drawImage(mon.image, round(middle - w1 / 2), round(bottom + S.d - h1), w1, h1);
        }
        const look = hero.looks[out < 45 ? 0 : out < 165 ? 1 : 2], k = size / hero.fine, [w1, h1] = [look.width * k * wide, look.height * k * high], left = round(middle - w1 / 2), top = round(bottom + hero.edge * k - h1);
        g.drawImage(look, left, top, round(w1), round(h1));
    }
    const isLarge = t => t >= BURST + 40 && t < LEAP + 0.82 * (REST - 45 - LEAP);  // Then it is in front of its present.
    function drawSparks(stage, g, t) {
        const S = stage.state, {present, cell, span} = stage, x = (present.x + 40) / cell, y = (present.y + S.d) / cell;
        for (let i = 0; i < 26; i += 1) {
            const q = span(t, BURST + i * 9, BURST + 620 + i * 20);
            if (q <= 0 || q >= 1) continue;
            const lean = (wild(i, 40) - 0.5) * 2.6, far = (26 + 60 * wild(i, 41)) * (1 - (1 - q) ** 2), sx = round(x + sin(lean) * far), sy = round(y - cos(lean) * far + 16 * q * q), arm = q < 0.35 ? 2 : q < 0.7 ? 1 : 0;
            g.fillStyle = i % 3 ? S.place.ink.ray : S.place.ink.ray2;
            g.fillRect(sx - arm, sy, arm * 2 + 1, 1); g.fillRect(sx, sy - arm, 1, arm * 2 + 1);
        }
    }
    // Where he is after that: a star in the sky, and then a very small moose before the moon
    function farAway(stage, t) {
        const S = stage.state, {moon} = S.place, {span, ease, lerp} = stage, q = span(t, REST + 260, DONE - 150);
        if (!q) return null;
        const k = ease.out(q);
        return [lerp(S.star[0], moon.x, k), lerp(S.star[1], moon.y + 2, k) - 5 * sin(k * PI) + (q < 1 ? 1.6 * sin(t / 95) : 0), floor(S.n / 3) % 2];
    }

    function open(stage, t, n) {
        const S = stage.state, {back, front, W, H, cell, box, present, span, ease, lerp, light, mon} = stage, fine = S.fine;
        if (n === 1) {
            S.hero = makeHero(stage);
            S.star = [S.place.narrow ? W * 0.3 : W * 0.7, S.place.narrow ? H * 0.12 : H * 0.12];
            stage.set(stage.dom.present, {transform: 'none'});
            S.codes.forEach(edge => loosen(stage, edge, S.codeSnow * 1.6, 4));
        }
        S.storm += (1 - S.storm) * 0.1;
        S.wind = t < SHADE + 200 ? lerp(-4, -9, sin(span(t, 0, 550) * PI)) : t < LAND ? S.wind * 0.8 : lerp(S.wind, -0.7, 0.1);
        S.hush = t < LAND ? 0.75 * span(t, 650, 880) : 0;  // The storm holds its breath, too.
        S.air = t < IN || t >= CHOO ? 0 : t < 5500 ? 0.55 * ease.out(span(t, IN, 5450)) : t < 5600 ? 0.42 : lerp(0.42, 1, ease.out(span(t, 5600, 5900)));
        S.held = t > HOLD + 60 && t < CHOO ? (S.held || 0) + 1 : 0;
        S.blow = t < CHOO ? 0 : Math.exp(-(t - CHOO) / 170);
        S.wave = t < CHOO + 60 ? 0 : min(1, ease.out(span(t, CHOO + 60, CHOO + 460)) + 0.02);
        if (S.wave > 0.98) S.wave = 1;
        S.lidSnow = t < LAND ? min(1, S.lidSnow + 0.03) : t < CHOO + 700 ? 0 : 0.9 * ease.out(span(t, CHOO + 700, DONE - 250));
        if (t < LAND) S.pageSnow = min(1, S.pageSnow + 0.02);
        weather(stage);

        // What happens once
        if (!S.landed && t >= LAND) {
            S.landed = true;
            thud(stage, 1.5);
            loosen(stage, S.lid, 1.6, 9);
            const ground = x => S.place.ground[max(0, min(W - 1, round(x)))], half = box.w / 2 / cell;
            for (let i = 0; i < 26; i += 1) {  // Where the box goes into the snow
                const dir = i % 2 ? 1 : -1, x = S.cx + dir * (half + stage.random() * 10);
                puff(stage, x, ground(x) + 6, dir * (1 + stage.random() * 9), -1.5 - stage.random() * 9, 0.6 + stage.random() * 0.9, 11 + i % 7);
            }
        }
        if (!S.caught && t >= CAUGHT) { S.caught = true; for (const dir of [-1, 1, -1, 1]) puff(stage, S.cx + dir * 9, (present.y + S.push + 60) / cell, dir * (1.4 + stage.random()), -0.4, 0.3, 8); }
        if (!S.sneezed && t >= CHOO) {
            S.sneezed = true;
            S.shake = 1.4; S.shakeAt = S.n;
            S.edges.forEach(edge => loosen(stage, edge, S.pageSnow, 9));
            S.pageSnow = 0;
            for (let i = 0; i < 30; i += 1) { const turn = i / 30 * 2 * PI + stage.random() * 0.2, fast = 12 + stage.random() * 9; puff(stage, S.cx + cos(turn) * 30 * S.u, S.nose + sin(turn) * 22 * S.u, cos(turn) * fast * 1.25, sin(turn) * fast, 1.2 + stage.random() * 0.9, 12 + floor(stage.random() * 7), true); }
            for (const dir of [-1, 1, -1, 1, -1, 1]) puff(stage, S.cx + dir * 13 * S.u, S.nose + 16 * S.u, dir * (5 + stage.random() * 7), 3 + stage.random() * 7, 0.5 + stage.random() * 0.5, 10);
        }
        for (const [at, name, dir] of THROWS) {
            const key = `${at} ${dir}`;
            if (t < at || S.settled[key]) continue;
            S.settled[key] = true;
            const mouth = [S.cx + dir * 9 * S.u, (box.y + S.push) / cell - 10 * S.u], seat = S.seats[name];
            const out = name === 'boot' ? {x: -20, y: H * 0.1} : {x: S.cx + dir * W * 0.62, y: H * (0.16 + 0.3 * abs(dir))};
            S.thrown.push({name, at, from: mouth, to: seat || out, gone: !seat, long: name === 'big' ? THUD - POP : 620, high: name === 'big' ? H * 0.62 : H * (seat ? 0.36 : 0.22), spins: name === 'big' ? 1 : 1.5 + (at % 3) / 2});
        }

        // The moose, the box and the page
        S.d = boxDown(S, t, stage);
        moveWindow(stage, t);
        const pose = poseAt(stage, t, S), x = S.cx + (t > HOLD && t < CHOO ? (S.n % 2 ? 0.7 : -0.7) : 0), seat = (box.y + (t < CHOO + 170 ? S.d : S.push)) / cell, y = seat + pose.y * S.u;
        const here = t > LAND - 140 && y > -30 * S.u;

        S.tinyAt = farAway(stage, t);
        S.thick = 0.5 * span(t, LAND, LAND + 700);
        drawPlace(stage);
        if (S.flyer && t < 700) {  // He was out there while we waited: now he has seen the present.
            const picture = S.mist[S.flyer.pass][n % 4 < 2 ? 0 : 1][t < 200 ? 2 : t < 420 ? 1 : 0], q = t / 700;
            back.drawImage(picture, round(lerp(S.flyer.x, S.cx, q) - picture.width / 2), round(S.flyer.y - q * q * (S.flyer.y + picture.height) - picture.height / 2));
        }
        for (const name of ['big', 'boot', 'letter', 'duck', 'fish']) for (const one of S.thrown) if (one.name === name && t - one.at >= one.long) drawThing(stage, one, front, t);
        if (t < LAND || t > CHOO + 700) drawEdge(back, S, S.lid, S.lidSnow, t > REST - 45 ? round(S.d / cell) : 0);
        drawFlakes(stage, back, 0, t < CHOO ? 1 : 2);

        // The shadow of something large, with antlers. It looks for the right place.
        if (t > SHADE && t < LAND + 30) {
            const k = ease.in(span(t, SHADE, LAND)), {picture, x: ox, y: oy} = S.fall[floor(S.n / 3) % 2], size = lerp(0.3, 1, k), sway = (1 - k) * 26 * sin((t - SHADE) / 95);
            front.globalAlpha = light ? lerp(0.2, 0.42, k) : lerp(0.5, 0.88, k);
            front.drawImage(picture, round(S.cx + sway - ox * size), round(box.y / cell + 6 * (1 - k) - oy * size), round(picture.width * size), round(picture.height * size));
            front.globalAlpha = 1;
        }
        if (t >= CHOO && t < CHOO + 40) front.drawImage(S.burst, 0, 0);
        else if (t >= CHOO && t < CHOO + 260) {  // It flies apart, from the middle to the edges.
            const hole = hypot(W, H) * lerp(0.1, 0.6, ease.out(span(t, CHOO + 40, CHOO + 270)));
            for (let row = 0; row < H; row += 2) {
                const dy = row - S.nose, half = hole > abs(dy) ? round(sqrt(hole * hole - dy * dy) + 7 * sin(row / 4 + S.n)) : 0, [left, right] = [S.cx - half, S.cx + half];
                if (left > 0) front.drawImage(S.burst2, 0, row, left, 2, 0, row, left, 2);
                if (right < W) front.drawImage(S.burst2, right, row, W - right, 2, right, row, W - right, 2);
            }
        }
        drawBeams(stage, front, t);
        drawPuffs(stage, front, true);
        const hangs = here && t < TOSS + 110 ? swingPresent(stage, S, pose, round(x), round(y)) : null;
        if (hangs) drawStrand(front, S, hangs, -1);
        if (here) S.moose.draw(front, round(x), round(y), S.u, pose);
        if (hangs) drawStrand(front, S, hangs, 1);
        for (const one of S.thrown) if (t - one.at < one.long) drawThing(stage, one, front, t);
        if (t < WORDS - 60) drawPuffs(stage, front, false);
        drawLoose(stage, t < WORDS - 60 ? front : back);
        if (t < CHOO) drawFlakes(stage, front, 2, 2);

        // The snowflake that starts it all
        if (t > TOSS - 100 && t < CHOO) {
            const q = span(t, TOSS - 100, TICKLE), fall = [S.cx + 16 * S.u * sin(q * 7) * (1 - q), lerp(-6, seat - 27 * S.u, ease.inOut(q))];
            if (q === 1) { fall[0] += pose.headX * S.u; fall[1] = seat + (pose.headY - 27 - 4 * S.air) * S.u * pose.sy; }
            front.drawImage(S.flake, round(fall[0] - 11), round(fall[1] - 11));
        }

        for (const [i, tile] of S.tiles.entries()) {
            const q = span(t, 40 + (11 - i) * 22, 420 + (11 - i) * 30 + 90 * wild(i, 60));
            if (t > 900 || q >= 1) continue;
            const far = q * q, tx = tile.x + tile.picture.width / 2 + far * (stage.w * 0.62) + 26 * q * sin(q * 6 + i), ty = tile.y + tile.picture.height / 2 + 24 * sin(q * PI) - far * stage.h * (0.5 + 0.5 * wild(i, 61));
            drawTurned(fine, tile.picture, tx, ty, far * (5 + 5 * wild(i, 62)), tile.picture.width / 2, tile.picture.height / 2, 15);
        }
        // The present: torn away, on his antler, in the pop-up, open
        if (t < 760) {
            const q = span(t, 90, 700), px = present.x + 40 + (q ? 90 * sin(q * 5) + stage.w * 0.34 * q * q : S.n % 2 ? 3 : -3), py = present.y + 33 - (stage.h * 0.75 + 120) * ease.in(q);
            drawTurned(fine, S.present, px, py, q * q * 11, 40, 33, 15);
        } else if (here && t < TOSS + 110) {
            const [hx, hy] = hangs.to;
            drawTurned(fine, S.hung, hx * cell, hy * cell, S.swing, 40 * S.large, 12 * S.large, 5);
            S.left = [(hx - sin(S.swing) * 21 * S.large / cell) * cell, (hy + cos(S.swing) * 21 * S.large / cell) * cell];
        } else if (t >= TOSS + 110 && t < CAUGHT) {
            const q = span(t, TOSS + 110, CAUGHT), px = lerp(S.left[0], present.x + 40, q), py = lerp(S.left[1], present.y + 33 + S.d, q) - stage.h * 0.2 * 4 * q * (1 - q) * 0.6;
            const size = lerp(S.large, 1, ease.out(q));  // It gets further away from us.
            fine.save(); fine.translate(round(px), round(py)); fine.rotate(round((S.swing * (1 - q) + q * 2 * PI) * 12 / PI) / 12 * PI); fine.scale(size / S.large, size / S.large); fine.drawImage(S.hung, -40 * S.large, -33 * S.large); fine.restore();
        } else if (t >= CAUGHT && !S.done) {
            const closed = t < CHOO + 30, py = closed ? round(present.y + S.d - 5 * S.air) : present.y + round(S.d), px = present.x + (S.air > 0.9 ? (S.n % 2 ? 2 : -2) : 0);
            const cover = drawGift(stage, fine, py, closed, px);
            if (t >= BURST && !isLarge(t)) drawMon(stage, fine, t);
            cover();
            if (isLarge(t)) drawMon(stage, fine, t);
            if (!closed && t < CHOO + 620) { const q = (t - CHOO) / 600; drawTurned(fine, stage.art.lid, present.x + 40 - q * stage.w * 0.42, present.y + S.d + 14 - stage.h * (1.3 * q - 0.7 * q * q), -q * 13, 40, 14, 15); }
        }
        drawSparks(stage, front, t);
        if (t > REST + 60 && t < REST + 310) {  // Ting!
            const arm = [3, 6, 9, 6, 3, 2][min(5, floor((t - REST - 60) / 42))], [sx, sy] = S.star.map(round);
            back.fillStyle = light ? S.place.ink.ray : 'white';
            back.fillRect(sx - arm, sy, arm * 2 + 1, 1); back.fillRect(sx, sy - arm, 1, arm * 2 + 1); back.fillRect(sx - floor(arm / 3), sy - floor(arm / 3), floor(arm / 3) * 2 + 1, floor(arm / 3) * 2 + 1);
        }
        if (t >= WORDS) stage.words();
        if (t >= REST && !S.done) { S.done = true; stage.land(); }
        if (t >= DONE) stage.done();
    }

    // The evening that stays, as in the last picture. After skipping, the show may have stopped anywhere.
    function still(stage) {
        const S = stage.state, {back} = stage;
        if (!S.place) return;
        Object.assign(S, {wave: 1, storm: 1, air: 0, blow: 0, hush: 0, held: 0, jolt: 0, lidSnow: 0.9});
        S.star = S.star || [0, 0];
        S.tinyAt = farAway(stage, DONE);
        drawPlace(stage);
        for (const name of ['big', 'duck', 'fish']) drawSeated(stage, back, name, DONE, 0);
        drawEdge(back, S, S.lid, S.lidSnow);
        drawFlakes(stage, back, 0, 2);
    }

    // ---- And then it lives on, slowly, for as long as the pop-up is open: 12 pictures a second ----
    // Everything here is a loop of its own length, so the whole never repeats. Nothing in here grows:
    // `motes` are 120 bits of snow in a ring, and the snow on the pop-up is one number for each column.
    const STEP = 1000 / 12, HEAD = 9;  // Room for the snow above a picture
    const since = (t, first, every) => (t < first ? -1 : (t - first) % every);          // ms since it happened, or -1
    const due = (t, first, every) => t >= first && (t - first) % every < STEP - 0.001;  // In this picture it happens.
    const ROUND = 61000, GO = 15000, ACHOO = [10500, 43000], HEADACHE = [38000, 71000];

    // Psyduck with its eyes shut, if this is the picture that we know
    function eyesShut(stage, picture) {
        const {width, height} = picture, made = stage.canvas(width, height), g = made.getContext('2d', {willReadFrequently: true});
        g.drawImage(picture, 0, 0);
        const {data} = g.getImageData(0, 0, width, height), at = (x, y) => [...data.slice((y * width + x) * 4, (y * width + x) * 4 + 3)], white = part => min(...part) > 225;
        if (width !== 34 || height !== 45 || !white(at(6, 13)) || !white(at(20, 14))) return picture;
        const skin = css(at(13, 11)), line = css(at(9, 26).map(part => min(part, 60)));
        for (const [left, top] of [[4, 10], [15, 11]]) {
            g.fillStyle = skin;
            for (let y = top; y < top + 6; y += 1) for (let x = left; x < left + 8; x += 1) if (white(at(x, y)) || y > top && y < top + 4 && x > left && x < left + 7 && max(...at(x, y)) < 40) g.fillRect(x, y, 1, 1);
            g.fillStyle = line;
            g.fillRect(left + 1, top + 3, 1, 1); g.fillRect(left + 2, top + 4, 3, 1); g.fillRect(left + 5, top + 3, 1, 1);
        }
        return made;
    }
    // A fuller belly: columns are added in the middle, and rows below the head. So no outline is ever blurred.
    function swell(stage, picture, wider, higher) {
        const {width, height} = picture, made = stage.canvas(width + 8, height + 4), g = stage.context(made), middle = round(width * 0.53), line = floor(height * 0.6);
        const slice = (y, to, by) => {
            g.clearRect(0, to, width + 8, 1);
            g.drawImage(picture, 0, y, middle, 1, 4 - by, to, middle, 1);
            g.drawImage(picture, middle, y, width - middle, 1, 4 + middle + by, to, width - middle, 1);
            if (by) g.drawImage(picture, middle, y, 1, 1, 4 + middle - by, to, by * 2, 1);
        };
        for (let y = 0; y < height; y += 1) {
            const k = y / height, much = k < 0.4 || k > 0.84 ? 0 : k < 0.54 ? (k - 0.4) / 0.14 : k < 0.7 ? 1 : (0.84 - k) / 0.14;
            slice(y, y + 4 - (y < line ? higher : 0), round(wider * much));
        }
        for (let i = 1; i <= higher; i += 1) slice(line, line + 4 - i, wider);
        return made;
    }
    // In 24 directions. It is turned while it is four times as large, and so its lines stay clean.
    function spun(stage, picture) {
        const {width, height} = picture, size = ceil(hypot(width, height)) + 4, room = stage.canvas(width + 4, height + 4), [ox, oy] = [floor((size - width) / 2), floor((size - height) / 2)];
        stage.context(room).drawImage(picture, 2, 2);
        const large = stage.smooth(room, 2);
        return Array.from({length: 24}, (_, i) => {
            const made = stage.canvas(size, size), g = stage.context(made);
            if (!i) { g.drawImage(picture, ox, oy); return made; }
            g.translate(size / 2, size / 2); g.rotate(i * PI / 12); g.scale(0.25, 0.25); g.drawImage(large, -large.width / 2, -large.height / 2);
            return made;
        });
    }
    function beginLife(stage, things) {
        const S = stage.state, {lid} = S, aura = css(S.moose.color('type-psychic 62 white | type-psychic 80 white'));
        const being = (name, pictures) => {
            const seat = S.seats[name], frames = pictures.map(picture => bodyOf(stage, picture)), {width, height} = frames[0].picture;
            const look = stage.canvas(width, height + HEAD);
            return {seat, alive: S.alive[name], frames, frame: 0, snow: 1, look, g: stage.context(look), key: '', wide: things[name].width, side: floor((width - things[name].width) / 2), x: seat.x, z: 0, shake: 0};
        };
        const facing = name => (S.seats[name].x < S.cx ? things[name] : bodyOf(stage, things[name], true).picture);
        const [duck, fish, big] = [things.duck, facing('fish'), facing('big')];
        const beings = {
            duck: being('duck', [duck, S.alive.duck ? eyesShut(stage, duck) : duck]),
            fish: being('fish', spun(stage, fish)),
            // Breathing in, in five steps. The last two are for when something falls on it.
            big: being('big', (S.alive.big ? [[0, 0], [1, 0], [1, 1], [2, 1], [2, 2], [3, -2], [1, -1]] : [[0, 0]]).map(([wider, higher]) => swell(stage, big, wider, higher))),
        };
        beings.duck.glow = beings.duck.frames.map(({picture}) => stage.tinted(picture, aura));
        Object.assign(beings.fish, {turn: 0, next: 1300, hops: 0, leap: 16500, hop: null, press: 0, dir: S.seats.fish.x < S.cx ? -1 : 1, lies: false});
        // The other half of a picture is mirrored, and so is the snow on it.
        for (const name of ['fish', 'big']) if (S.seats[name].x >= S.cx) { const {wide, side, frames} = beings[name]; frames.forEach(body => { body.own = x => wide - 1 - (x - side); }); }
        for (const name of ['fish', 'big', 'duck']) if (beings[name].side && S.seats[name].x < S.cx) { const {side, frames} = beings[name]; frames.forEach(body => { body.own = x => x - side; }); }
        return {...beings, aura, motes: Array.from({length: 120}, () => ({life: 0})), mote: 0, heap: Float32Array.from({length: lid.wide}, (_, i) => profile(i, lid.wide) * lid.thick * 0.9), quake: -1, bubble: 0, jolt: 9999, loud: false};
    }
    const mod = (a, b) => ((a % b) + b) % b;
    function fling(stage, x, y, vx, vy, size, floorY) {  // A bit of snow flies off.
        const {life} = stage.state;
        life.mote = (life.mote + 1) % life.motes.length;
        Object.assign(life.motes[life.mote], {x, y, vx, vy, size, floorY, life: 90});
    }
    function shed(stage, one, count, power) {  // The snow on somebody falls off.
        const body = one.frames[one.frame], {random} = stage;
        if (one.snow < 0.3) return;
        for (let i = 0; i < count; i += 1) {
            const x = floor(random() * body.tops.length), y = body.tops[x];
            if (y >= 0) fling(stage, one.x - one.wide / 2 - one.side + x, one.seat.y - one.z - (body.foot - y) - 1, (random() - 0.5) * 2.4 * power, -(0.6 + random() * 1.5) * power, random() > 0.6 ? 2 : 1, one.seat.y + random() * 5);
        }
        one.snow = 0;
    }
    // Somebody with the snow on them, painted anew only when something has changed
    function lookOf(S, one) {
        const key = `${one.frame} ${round(one.snow * 14)}`;
        if (key !== one.key) {
            one.key = key;
            one.g.clearRect(0, 0, one.look.width, one.look.height);
            dress(one.g, one.frames[one.frame], round(one.snow * 14) / 14, S.capped[0], S.capped[1], 0, HEAD);
        }
        return one.look;
    }
    // Rows that go the same way are drawn together. So somebody bends in whole cells, and the feet stay.
    function drawBent(g, picture, left, top, bend) {
        const {width, height} = picture;
        for (let y = 0, end; y < height; y = end) {
            const by = bend(y);
            for (end = y + 1; end < height && bend(end) === by;) end += 1;
            g.drawImage(picture, 0, y, width, end - y, left + by, top + y, width, end - y);
        }
    }
    function drawShade(g, S, {x, seat, wide}, share = 1) {
        g.fillStyle = S.place.ink.deep;
        g.fillRect(round(x - wide * 0.42 * share), seat.y - 1, round(wide * 0.84 * share), 2);
        if (share > 0.4) g.fillRect(round(x - wide * 0.34 * share), seat.y + 1, round(wide * 0.68 * share), 1);
    }

    // Psyduck holds its head, and sways. Every now and then the headache is so bad that the snow around it stops falling.
    function duckLives(stage, g, t, soft) {
        const S = stage.state, L = S.life, {duck} = L, {ease, span} = stage, {seat} = duck, tall = duck.frames[0].picture.height;
        const tilt = since(t, 8200, 17300), lean = tilt < 0 || tilt > 3000 ? 0 : ease.inOut(span(tilt, 0, 500)) * (1 - ease.inOut(span(tilt, 2400, 3000))) * (floor((t - 8200) / 17300) % 2 ? 3.2 : -3.2);
        const sway = soft * (2.5 * sin(t / 1270) + 1.5 * sin(t / 2230)) * (1 - 0.6 * L.ache) + lean + (duck.shake > 0 ? (S.n % 2 ? 1.6 : -1.6) : 0);
        const blink = t % 4300, asleep = t > 1500 && L.ache < 0.2 && (blink > 3300 && blink < 3470 || blink > 3700 && blink < 3870 && t % 8600 > 4300 || tilt > 700 && tilt < 2200);
        duck.frame = asleep || duck.shake > 0 ? 1 : 0;
        if (duck.shake > 0) duck.shake -= STEP;
        if (duck.snow > 2.2 || due(t, 24000, 67000)) { shed(stage, duck, 16, 1); duck.shake = 580; }
        if (!duck.alive && due(t, 6000, 14700)) { shed(stage, duck, 12, 1); duck.shake = 900; }  // Without sprites it is an alarm clock.
        duck.snow += duck.snow < 1 ? STEP / 13000 : STEP / 34000;
        const hop = L.quake >= 0 && L.quake < 170 ? 2 : 0, left = round(seat.x - duck.wide / 2), top = seat.y - tall - HEAD - hop;
        const bend = y => round(sway * max(0, 1 - max(0, y - HEAD) / tall / 0.86) ** 1.25);
        drawShade(g, S, duck);
        if (L.ache > 0.35) for (const [dx, dy] of [[1, 0], [-1, 0], [0, -1]]) drawBent(g, duck.glow[duck.frame], left + dx, top + HEAD + dy, y => bend(y + HEAD));
        if (L.ache > 0.05) {  // The snow on its head goes up, too.
            const {snow} = duck, up = round(L.ache * 5 + sin(t / 260));
            duck.snow = 0; drawBent(g, lookOf(S, duck), left, top, bend); duck.snow = snow;
            if (!L.cap) { L.cap = stage.canvas(duck.look.width, duck.look.height); dress(stage.context(L.cap), {...duck.frames[0], picture: stage.canvas(1, 1)}, snow, S.capped[0], S.capped[1], 0, HEAD); }
            g.drawImage(L.cap, left + bend(HEAD), top - up);
        } else {
            if (L.cap) { L.cap = null; shed(stage, duck, 14, 0.7); }
            drawBent(g, lookOf(S, duck), left, top, bend);
        }
    }

    // Snorlax breathes, and sleeps through everything.
    function bigLives(stage, g, t, soft) {
        const S = stage.state, L = S.life, {big} = L, {ease, span, clamp} = stage, {seat} = big, breath = t % 5400;
        const full = breath < 2300 ? ease.inOut(breath / 2300) : 1 - ease.inOut(span(breath, 2700, 5000));
        L.jolt += STEP;
        big.frame = L.jolt < 170 ? 5 : L.jolt < 330 ? 3 : L.jolt < 500 ? 6 : L.jolt < 700 ? 2 : round(full * 4);
        if (!big.alive) big.frame = 0;
        big.snow += big.snow < 1 ? STEP / 15000 : big.snow < 2.4 ? STEP / 38000 : 0;
        const {foot} = big.frames[0], top = seat.y - foot - HEAD, left = round(seat.x - big.wide / 2) - big.side;
        drawShade(g, S, big);
        const rock = !big.alive && since(t, 5000, 9100) >= 0 && since(t, 5000, 9100) < 500 ? (S.n % 2 ? 1 : -1) : 0;  // Without sprites it is a parcel with somebody in it.
        g.drawImage(lookOf(S, big), left + rock, top);
        // The bubble at its nose
        L.bubble = L.jolt < 3800 || !big.alive ? 0 : min(L.bubble + 0.12, clamp(span(t, 2300, 4200)) * (1.4 + 4.4 * (1 - full)));
        const r = round(L.bubble);
        if (r < 2) return;
        const x = left + 4 + round(big.wide * (S.seats.big.x < S.cx ? 0.46 : 0.54) + r * (S.seats.big.x < S.cx ? -0.9 : 0.9)), y = top + HEAD + 4 + 19 - (big.frame > 1 ? 1 : 0) - (big.frame === 4 ? 1 : 0) + round(r * 0.55);
        for (let dy = -r - 1; dy <= r + 1; dy += 1) for (const [size, color] of [[r + 1, S.place.ink.bubble2], [r, S.place.ink.bubble]]) { const half = floor(sqrt(max(0, (size + 0.3) ** 2 - dy * dy))); if (abs(dy) <= size) { g.fillStyle = color; g.fillRect(x - half, y + dy, half * 2 + 1, 1); } }
        if (r > 1) { g.fillStyle = 'white'; g.fillRect(x - ceil(r / 2), y - ceil(r / 2), r > 3 ? 2 : 1, r > 3 ? 2 : 1); }
    }

    // Magikarp flops, lies still, gasps, and flops again. Once in a while onto the belly of Snorlax.
    function fishLives(stage, g, t) {
        const S = stage.state, L = S.life, {fish, big} = L, {lerp, random} = stage, {seat} = fish, body = i => fish.frames[mod(i, 24)];
        const splash = (x, y, count, power) => { for (let i = 0; i < count; i += 1) fling(stage, x + (random() - 0.5) * 30, y - 1, (random() - 0.5) * 3.4 * power, -(0.9 + random() * 2.2) * power, random() > 0.55 ? 2 : 1, seat.y + random() * 6); };
        if (!fish.hop && t >= fish.next) {
            fish.hops += 1;
            const turn = fish.turn, onto = big.alive && fish.alive && t > fish.leap, small = !onto && fish.hops > 1 && random() > 0.65;
            if (onto) fish.leap = t + 44000;
            shed(stage, fish, 10, 0.8);
            // How it will lie: flat, or on its tail with its mouth up, or as it was at first. It takes the shorter way there.
            const now = mod(turn * fish.dir, 24), ways = (fish.alive ? [21, 17, 20, 24, 18] : [24, 12, 22, 2]).filter(way => mod(way - now, 24) > 1 && mod(way - now, 24) < 23), way = ways[floor(random() * ways.length)];
            const to = small ? turn : turn + fish.dir * (mod(way - now + 12, 24) - 12);
            const x = seat.x + (random() - 0.5) * 7;
            fish.hop = onto ? {at: t + 170, long: 1000, high: 26, from: turn, to: turn + fish.dir * mod(12 - now, 24), x0: fish.x, x1: big.seat.x - 2 * fish.dir, z0: 0, z1: seat.y - big.seat.y + 27, home: to + 24 * fish.dir}
                : {at: t + 170, long: small ? 580 : 960, high: small ? 5 : 14 + random() * 8, from: turn, to, x0: fish.x, x1: small ? fish.x : x, z0: 0, z1: 0};
        }
        const {hop} = fish;
        let [z, drop, press] = [0, body(round(fish.turn)).foot, 0];
        if (hop) {
            const q = min(1, (t - hop.at) / hop.long);
            if (q < 0) { press = hop.z0 ? 5 : 3; z = hop.z0; drop = body(round(hop.from)).foot; }
            else {
                if (q - STEP / hop.long < 0) splash(fish.x, seat.y - hop.z0, hop.z0 ? 3 : 7, 0.8);
                z = lerp(hop.z0, hop.z1, q) + 4 * hop.high * q * (1 - q);
                fish.x = lerp(hop.x0, hop.x1, q);
                fish.turn = lerp(hop.from, hop.to, q);
                drop = lerp(body(round(hop.from)).foot, body(round(hop.to)).foot, q);
                if (q >= 1) {
                    fish.turn = hop.to;
                    if (hop.home !== undefined) {  // Right on the belly, and that is a trampoline.
                        L.jolt = 0; shed(stage, big, 22, 1);
                        fish.hop = {at: t + 90, long: 1500, high: 66, from: hop.to, to: hop.home, x0: hop.x1, x1: seat.x, z0: hop.z1, z1: 0};
                        press = 6;
                    } else { fish.hop = null; fish.lies = true; press = 3; splash(fish.x, seat.y, hop.high > 40 ? 22 : hop.high > 8 ? 12 : 5, hop.high > 40 ? 1.35 : 0.9); fish.next = t + (hop.high > 8 && random() > 0.45 ? 240 : 3300 + random() * 4600); }
                }
            }
        } else {
            fish.snow += fish.snow < 1 ? STEP / 9000 : 0;
            const rest = fish.next - t, twitch = (t + 700) % 2900;
            press = (t % 1500) < 420 && t > 1000 ? 1 : 0;  // It gasps,
            if (fish.lies && twitch < 330 && rest > 700) { fish.wag = twitch < 170 ? 1 : -1; if (twitch < STEP) splash(fish.x - 12 * fish.dir, seat.y, 2, 0.6); } else fish.wag = 0;  // and beats its tail.
        }
        fish.z = z;
        fish.frame = mod(round(fish.turn) + (hop ? 0 : fish.wag || 0), 24);
        if (!hop) drop = body(fish.frame).foot;
        const flat = !hop && fish.lies && fish.frame > 1 && fish.frame < 23, sink = flat ? 2 : 0;
        drawShade(g, S, fish, max(0.3, 1 - z / 75));
        const look = lookOf(S, fish), {width, height} = look, left = round(fish.x - fish.wide / 2) - fish.side, top = round(seat.y - z - drop - HEAD) + sink;
        if (!press) g.drawImage(look, left, top); else g.drawImage(look, 0, 0, width, height, left - (press > 2 ? 1 : 0), top + press, width + (press > 2 ? 2 : 0), height - press - round(press * (height - HEAD - drop) / height));
        if (flat) {  // It lies in a hollow of its own.
            const from = round(fish.x - 17);
            g.fillStyle = S.place.ink.lit; for (let i = 0; i < 34; i += 1) { const up = round(1.6 + 1.2 * sin(i / 3.1 + 1) + (i < 4 || i > 29 ? -1 : 0)); if (up > 0) g.fillRect(from + i, seat.y + 2 - up, 1, up); }
            g.fillStyle = S.place.ink.shade; g.fillRect(from + 2, seat.y + 2, 30, 1);
        }
    }

    // The tiny moose hovers before the moon, sneezes, or flies a round. Then he has a letter for the house with the dark window.
    function courierNow(stage, t, soft) {
        const S = stage.state, {moon, lamps} = S.place, {W, H, cell, box, lerp, ease, span} = stage, c = t % ROUND, high = min(H * 0.16, box.y / cell - 17);
        const back = GO + 6400, long = 15500, home = [moon.x, moon.y + 2], bob = 1.7 * sin(t / 640) * soft;
        let [x, y] = [home[0], home[1] + bob];
        if (c > GO && c < GO + 3600) { const q = (c - GO) / 3600; x = lerp(home[0], W + 22, ease.in(q)); y += 5 * sin(q * PI * 1.4) - 9 * q * q; }
        else if (c >= GO + 3600 && c < back) x = W + 40;
        else if (c >= back && c < back + long) { const q = (c - back) / long; x = lerp(-22, home[0], 1 - (1 - q) ** 1.5); y = lerp(high, home[1], ease.inOut(q)) + 3.4 * sin(q * 11) * (1 - q) + bob * q; }
        const door = lamps[1], share = (door.x + 22) / (home[0] + 22), drop = back + long * (1 - (1 - share) ** (2 / 3)), fall = 8200, post = c - drop;
        const achoo = since(t, ...ACHOO), out = achoo - 800;
        if (achoo >= 0 && achoo < 800) { y -= 3 * ease.out(span(achoo, 0, 600)); if (achoo > 550) x += S.n % 2 ? 1 : 0; }
        if (achoo >= 800) x -= 17 * (1 - Math.exp(-out / 60)) * Math.exp(-out / 620);
        return {x, y, c, dark: c > 7000 && post < fall, seen: x > 4 && x < W - 4, out: achoo >= 800 ? out : -1, post: post >= 0 && post < fall ? post / fall : -1, door, high};
    }
    // Dark before the moon, and in its light everywhere else
    function drawTiny(S, g, x, y, flap) {
        const {moon} = S.place, [dark, pale] = [S.tiny[flap], S.tinyPale[flap]], left = round(x - dark.width / 2), top = round(y - dark.height * 0.56);
        g.drawImage(pale, left, top);
        for (let row = 0; row < dark.height; row += 1) {
            const dy = top + row - moon.y, half = abs(dy) <= moon.r ? floor(sqrt((moon.r + 0.3) ** 2 - dy * dy)) : -1, from = max(left, moon.x - half), to = min(left + dark.width, moon.x + half + 1);
            if (half >= 0 && to > from) g.drawImage(dark, from - left, row, to - from, 1, from, top + row, to - from, 1);
        }
    }
    function drawCourier(stage, g, t, one) {
        const S = stage.state, {lerp} = stage;
        if (one.x > -30 && one.x < stage.W + 30) drawTiny(S, g, one.x, one.y, mod(S.tinyFlap + floor(S.n / (one.out >= 0 && one.out < 900 ? 1 : 3)), 2));
        if (one.seen && one.out >= 0 && one.out < 1300) {  // Achoo, very far away
            const [x, y] = [round(one.x + 15 + 17 * (1 - Math.exp(-one.out / 60)) * Math.exp(-one.out / 620)), round(one.y - 2)];
            g.fillStyle = stage.light ? S.place.ink.ray : 'white';
            if (one.out < 170) { g.fillRect(x - 4, y, 9, 1); g.fillRect(x, y - 4, 1, 9); g.fillRect(x - 1, y - 1, 3, 3); }
            for (let i = 0; i < 6; i += 1) { const q = min(1, one.out / (700 + 90 * i)), size = q < 0.4 ? 3 : q < 0.75 ? 2 : 1, turn = (i - 2.5) * 0.42; if (q < 1) { g.fillStyle = i % 2 ? S.place.ink.shade : S.place.ink.lit; g.fillRect(round(x + cos(turn) * 22 * (1 - (1 - q) ** 2)), round(y + sin(turn) * 16 * (1 - (1 - q) ** 2)), size, size); } }
        }
        if (one.post >= 0) {
            const q = one.post, x = round(lerp(one.door.x + 1, one.door.x, q) + 9 * sin(q * 15) * (1 - q)), y = round(lerp(one.high + 6, one.door.y + 3, q)), flat = mod(floor(q * 46), 4), [wide, tall] = q > 0.93 ? [3, 2] : flat === 3 ? [3, 3] : flat === 1 ? [5, 2] : [5, 3];
            g.fillStyle = S.place.ink.rockDark; g.fillRect(x - 1, y - 1, wide + 2, tall + 2);
            g.fillStyle = 'white'; g.fillRect(x, y, wide, tall);
            g.fillStyle = S.place.ink.seal; g.fillRect(x + (wide >> 1), y + (tall > 2 ? 1 : 0), 1, 1);
        }
    }

    // A star falls, or by day some birds go home.
    function drawRare(stage, g, t) {
        const {W, H, light} = stage, ink = stage.state.place.ink;
        if (light) {
            const c = since(t, 5000, 47000), q = c / 21000;
            if (c < 0 || q > 1) return;
            g.fillStyle = ink.rockDark;
            for (let i = 0; i < 5; i += 1) {
                const x = round(W + 14 - q * (W + 70) + abs(i - 2) * 8 + 2 * sin(t / 900 + i)), y = round(H * 0.13 + (i - 2) * 4 + 5 * sin(q * 7) + abs(i - 2)), up = mod(floor(t / 260) + i, 4);
                if (up === 0) { g.fillRect(x - 2, y - 1, 1, 1); g.fillRect(x + 2, y - 1, 1, 1); g.fillRect(x - 1, y, 3, 1); } else if (up === 2) { g.fillRect(x - 2, y + 1, 1, 1); g.fillRect(x + 2, y + 1, 1, 1); g.fillRect(x - 1, y, 3, 1); } else g.fillRect(x - 2, y, 5, 1);
            }
            return;
        }
        const c = since(t, 17500, 37000), k = floor((t - 17500) / 37000);
        if (c < 0 || c > 900) return;
        const q = c / 900, x = W * (0.2 + 0.5 * wild(k, 91)) - q * 74, y = H * (0.05 + 0.1 * wild(k, 92)) + q * 26;
        for (let i = 0; i < 13; i += 1) if (i / 13 < 1.2 - q) { g.fillStyle = i < 3 ? 'white' : i < 8 ? ink.lit : ink.shade; g.fillRect(round(x + i * 2), round(y - i * 0.7), 2, 1); }
    }

    // The snow. Some of it stays on the pop-up.
    function driftOn(stage, t, soft) {
        const S = stage.state, L = S.life, {W, H, lerp, random} = stage, {lid} = S, {heap, duck} = L, count = S.flakes.length * 0.42, pace = lerp(2, 1.45, soft) * 0.45;
        const wind = lerp(-1.4, -0.5 + 0.42 * sin(t / 9700) + 0.3 * sin(t / 4300), soft), [hx, hy] = [duck.seat.x, duck.seat.y - 30];
        for (let i = 0; i < count; i += 1) {
            const flake = S.flakes[i], deep = [0.5, 1, 1.7][flake.near], before = flake.y;
            let [vx, vy] = [wind * deep + sin(t / 780 + flake.at) * 0.4, flake.fall * pace];
            if (L.ache > 0) {  // They go around the head of Psyduck.
                const [dx, dy] = [flake.x - hx, flake.y - hy], far = hypot(dx, dy) || 1;
                flake.held = far < 64 ? L.ache : 0;
                if (flake.held) { const pull = (31 - far) * 0.1; vx = lerp(vx, (-dy / far * 1.7 + dx / far * pull), L.ache); vy = lerp(vy, (dx / far * 1.7 + dy / far * pull) * 0.7, L.ache); }
            } else flake.held = 0;
            flake.x = mod(flake.x + vx, W);
            flake.y += vy;
            const at = floor(flake.x) - lid.x;
            if (flake.near && (flake.near === 2 || i % 2) && at > 0 && at < lid.wide - 1 && before < lid.y && flake.y >= lid.y - heap[at]) {
                for (let by = -4; by <= 4; by += 1) if (heap[at + by] !== undefined) heap[at + by] = min(8, heap[at + by] + (0.3 - 0.055 * abs(by)) * flake.near, 1 + min(at + by, lid.wide - 1 - at - by) * 0.8);
                flake.y = -3; flake.x = random() * W;
            } else if (flake.y > H) { flake.y -= H + 4; flake.x = random() * W; } else if (flake.y < -4) flake.y = -4;
        }
        for (let i = 1; i < heap.length; i += 1) { const more = heap[i] - heap[i - 1]; if (abs(more) > 0.45) { heap[i] -= more * 0.15; heap[i - 1] += more * 0.15; } }  // It slides, until it is even.
    }
    function shakeAll(stage) {  // Even a sneeze that far away is one.
        const S = stage.state, L = S.life, {lid, place} = S, {heap} = L, {random, H} = stage;
        L.quake = 0; L.jolt = 170;
        shed(stage, L.big, 18, 0.9); shed(stage, L.duck, 12, 0.9);
        L.duck.shake = 670;
        if (!L.fish.hop) L.fish.next = 0;
        let more = 0;
        for (let i = 0; i < heap.length; i += 1) { const left = 0.7 + 1.3 * wild(i >> 2, S.n), over = heap[i] - left; if (over > 0) { heap[i] = left; more += over; } }
        for (let i = 0; i < min(44, 8 + more * 0.12); i += 1) { const k = random(), out = i % 3 ? (i % 2 ? 0.02 : 0.98) : k; fling(stage, lid.x + out * lid.wide, lid.y - 3, (out - 0.5) * (2 + 3 * random()), -(0.8 + random() * 2.2), random() > 0.4 ? 2 : 1, H); }
        for (const {x, y, tall} of place.trees) for (let i = 0; i < 4; i += 1) fling(stage, x + (random() - 0.5) * tall * 0.4, y + tall * (0.35 + 0.5 * random()), (random() - 0.5) * 0.8, 0.2, random() > 0.5 ? 2 : 1, y + tall);
    }
    function rest(stage, t, n) {
        const S = stage.state, {back, W, H, ease, span} = stage, L = S.life;
        if (!L) return;
        const {place} = S, soft = ease.inOut(span(t, 0, 3200)), pain = since(t, ...HEADACHE);
        if (n === 1) S.tinyFlap = S.tinyAt[2] - floor(S.n / 3);
        S.n += 1;
        L.ache = pain < 0 || pain > 5000 || !L.duck.alive ? 0 : ease.inOut(span(pain, 0, 1300)) * (1 - span(pain, 4700, 4950));
        const courier = courierNow(stage, t, soft);
        if (due(t, ACHOO[0] + 800, ACHOO[1])) L.loud = courier.seen;
        if (L.quake >= 0) { L.quake += STEP; if (L.quake > 2000) L.quake = -1; }
        if (L.loud && due(t, ACHOO[0] + 1300, ACHOO[1])) shakeAll(stage);
        driftOn(stage, t, soft);

        // The lamps: somebody goes to bed, and somebody can't sleep.
        const dark = [courier.dark, since(t, 52000, 83000) >= 0 && since(t, 52000, 83000) < 17000, since(t, 21000, 47000) >= 0 && since(t, 21000, 47000) < 12000, false, since(t, 19300, 59000) >= 0 && since(t, 19300, 59000) < 21000, since(t, 3600, 52000) >= 0 && since(t, 3600, 52000) < 15400];
        place.paint(back, t, i => !dark[i], g => drawRare(stage, g, t));
        drawCourier(stage, back, t, courier);
        back.drawImage(place.hill, 0, 0);
        bigLives(stage, back, t, soft);
        duckLives(stage, back, t, soft);
        fishLives(stage, back, t);
        for (const mote of L.motes) {
            if (mote.life <= 0) continue;
            mote.life -= 1; mote.vy += 0.34; mote.x += mote.vx; mote.y += mote.vy;
            if (mote.y > mote.floorY && mote.vy > 0) mote.life = 0;
            else { back.fillStyle = mote.size > 1 ? place.ink.lit : place.ink.snow; back.fillRect(round(mote.x), round(mote.y), mote.size, mote.size); }
        }
        drawTops(back, S, S.lid, Array.from(L.heap, round), 0);
        drawFlakes(stage, back, 0, 2);
        if (L.ache > 0.3) { back.fillStyle = L.aura; for (const flake of S.flakes) if (flake.held > 0.3) back.fillRect(floor(flake.x), floor(flake.y), 2, 2); }
    }

    GiftShow.add('moose', {
        title: 'Special delivery',
        get cell() { return innerWidth < 600 ? 2 : innerWidth > 1500 ? 4 : 3; },
        load, wait, open, still, rest,
    });
})();
