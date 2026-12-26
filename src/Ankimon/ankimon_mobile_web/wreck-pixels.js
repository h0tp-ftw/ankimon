// The burst of a rare entrance blows the page around the battle to pixels. They
// fly, bounce and pile up in drifts, then stream back and build the page again.
//
// Nothing on the page is changed. A canvas of big pixels lies over it and hides
// each spot behind the night until that spot has been built. So what comes back is
// always the page as it is by then, and taking the canvas away mends everything.
const Pixels = (() => {
    'use strict';

    const CELL = 4;          // CSS pixels in one of ours
    const PICTURE = 41;      // Milliseconds, like rare.js
    const WAVE = 1.25;       // Speed of the burst, in cells a millisecond
    const GRAVITY = 0.0007;
    const DRAG = 0.9;        // What is left of the speed after each picture
    const GLOW = 210;        // How long a new pixel shines
    const REPAIR = 1300;     // From here on, rubble flies behind what is whole
    const PIECES = 3000;     // More could not move smoothly
    const OPAQUE = 0xff000000;
    const ICE = ['#1f4f73', '#86dcff'];
    // When each part is built after the hardest burst: start, end, and delay for each next
    // one. The battle needs its boxes first. A part goes over the ones above it here.
    const PLAN = [
        ['.main-content', 4100, 7600, 0],
        ['.sidebar', 4100, 7600, 0],
        ['.sidebar-nav .px-nav', 7000, 8000, 400],
        ['.nav-trigger', 7800, 9000, 0],
        ['#page-title', 5300, 6500, 0],
        ['#replay-battle-counter', 6000, 6900, 0],
        ['#entrances-btn', 5900, 6900, 0],
        ['#attacker-heading', 2450, 3200, 0],
        ['#attacker-bar', 2700, 3700, 0],
        ['.replay-member-card', 3100, 4300, 400],
        ['#dialogue', 1050, 2300, 0],
        ['#commands', 680, 1400, 0],
    ];
    const AROUND = ':is(.sidebar, .top-bar, #attacker-heading, #attacker-bar, #replay-team-selector, .battle-menu)';
    const LOOSE = '.sidebar-header, .sidebar-nav, .top-bar > *, #attacker-heading, #attacker-bar, .replay-member-card, #dialogue, #commands';

    let show = null;
    let seed = 1;

    // The same number always gives the same luck, until the next burst.
    const noise = n => {
        let mix = Math.imul((n * 1000 | 0) + seed * 7919, 0x9e3779b1);
        mix = Math.imul(mix ^ mix >>> 15, 0x85ebca6b);
        return ((mix ^ mix >>> 13) >>> 0) / 2 ** 32;
    };
    const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
    const canvasOf = (w, h) => Object.assign(document.createElement('canvas'), {width: w, height: h});

    // Colors are single numbers, the way a canvas keeps them.
    const pen = canvasOf(1, 1).getContext('2d');
    const pack = color => {
        pen.fillStyle = color;
        const n = parseInt(pen.fillStyle.slice(1, 7), 16);
        return (OPAQUE | (n & 255) << 16 | n & 0xff00 | n >> 16) >>> 0;
    };
    const cssVar = name => getComputedStyle(document.body).getPropertyValue(name).trim();
    const shine = color => ((color & 255) * 0.3 + (color >> 8 & 255) * 0.59 + (color >> 16 & 255) * 0.11) / 255;
    const alike = (one, other) => Math.abs(shine(one) - shine(other)) < 0.12;
    const half = color => (color >>> 1 & 0x7f7f7f | OPAQUE) >>> 0;
    const shade = color => (half(color) + (color >>> 2 & 0x3f3f3f)) >>> 0;

    // ---- What the page looks like in big pixels ----

    function drawElement(element, fill, text, art) {
        const {left, top, width, height} = element.getBoundingClientRect();
        const css = getComputedStyle(element);
        if (!width || css.visibility === 'hidden') return;
        const framed = element.matches('.px-box');
        // A button is its line, and the plate inside it is a pseudo-element. The open
        // section has both in its background.
        const boxed = css.backgroundSize.startsWith('calc(100% - ');
        const inside = element.matches('.px-button') && getComputedStyle(element, '::before');
        const plate = boxed ? css.getPropertyValue('--plate').trim() : inside && inside.content !== 'none' && inside.backgroundColor;
        const line = framed ? cssVar('--line-hover') : plate ? css.backgroundColor : (css.boxShadow.match(/^rgb[^)]+\)/) || [])[0];
        fill.fillStyle = framed ? cssVar('--bg-card') : plate || css.backgroundColor;
        if (boxed || css.backgroundImage === 'none') fill.fillRect(left, top, width, height);
        fill.strokeStyle = line;
        if (line) fill.strokeRect(left + 2, top + 2, width - 4, height - 4);
        art.globalAlpha = Number(css.opacity);
        if (element.naturalWidth) art.drawImage(element, left, top, width, height);
        text.font = `${css.fontWeight} ${css.fontSize} ${css.fontFamily}`;
        text.fillStyle = css.color === 'rgba(0, 0, 0, 0)' ? css.getPropertyValue('--shiny') : css.color;
        for (const node of element.childNodes) {
            if (node.nodeType !== Node.TEXT_NODE || !node.data.trim()) continue;
            const range = document.createRange();
            range.selectNodeContents(node);
            for (const box of range.getClientRects()) text.fillText(node.data.trim(), box.left, box.top + box.height / 2, box.width);
        }
    }

    // Measures the parts and copies their colors. This is the only slow step.
    function survey(hit) {
        const stage = document.querySelector('.battle-scene').getBoundingClientRect();
        const left = Math.ceil(stage.left) % CELL - CELL;
        const top = Math.ceil(stage.top) % CELL - CELL;
        const w = Math.ceil((innerWidth - left) / CELL);
        const h = Math.ceil((innerHeight - top) / CELL);
        const cells = (box, low, high) => ({
            x0: clamp(low((box.left - left) / CELL), 0, w), x1: clamp(high((box.right - left) / CELL), 0, w),
            y0: clamp(low((box.top - top) / CELL), 0, h), y1: clamp(high((box.bottom - top) / CELL), 0, h),
        });
        const layers = [0, 1, 2].map(() => {
            const layer = canvasOf(w, h).getContext('2d', {willReadFrequently: true});
            layer.setTransform(1 / CELL, 0, 0, 1 / CELL, -left / CELL, -top / CELL);
            return Object.assign(layer, {lineWidth: 4, textBaseline: 'middle', imageSmoothingEnabled: false});
        });
        document.querySelectorAll(`${AROUND}, ${AROUND} *`).forEach(element => drawElement(element, ...layers));
        const [back, text, art] = layers.map(layer => {
            try {
                return new Uint32Array(layer.getImageData(0, 0, w, h).data.buffer);
            } catch {
                return new Uint32Array(w * h);  // The browser may keep pictures from files to itself.
            }
        });
        const words = text.map((color, i) => (color >>> 24 > 10 ? color : art[i]));
        const look = back.map((under, i) => (words[i] >>> 24 > 60 ? words[i] | OPAQUE : under >>> 24 && under | OPAQUE));
        const parts = PLAN.flatMap(([selector, start, end, delay]) => [...document.querySelectorAll(selector)].map((element, k) => ({
            ...cells(element.getBoundingClientRect(), Math.floor, Math.ceil), start: start + k * delay, end: end + k * delay,
            ground: element.matches('.main-content, .sidebar'), logo: element.matches('.nav-trigger'),
        }))).filter(part => part.x1 > part.x0);
        const px = (hit.x - left) / CELL;
        const py = (hit.y - top) / CELL;
        // Diancie's wave has the shape of a cut diamond.
        const far = new Float32Array(w * h).map((_, i) => {
            const x = Math.abs(i % w - px);
            const y = Math.abs((i / w | 0) - py);
            return hit.jewels ? (x + y) * 0.8 : Math.hypot(x, y);
        });
        return {left, top, w, h, px, py, scene: cells(stage, Math.ceil, Math.floor), parts, far, back, words, look};
    }

    function begin(hit) {
        const map = survey(hit);
        const {w, h, scene} = map;
        const canvas = Object.assign(canvasOf(w, h), {className: 'wreck-pixels', inert: true, ariaHidden: 'true'});
        Object.assign(canvas.style, {left: `${map.left}px`, top: `${map.top}px`, width: `${w * CELL}px`, height: `${h * CELL}px`});
        document.body.append(canvas);
        const image = new ImageData(w, h);
        const css = name => pack(cssVar(name));
        const page = css('--bg-dark');
        const pale = shine(page) > 0.5;
        const [dark, middle, bright] = hit.light.map(pack);
        const [ice, frost] = hit.jewels ? ICE.map(pack) : [dark, middle];
        const times = () => new Float32Array(w * h);
        show = {
            ...map, hit, canvas, image, page, pale, dark, middle, max: hit.power === 'max', plan: css('--line'),
            context: canvas.getContext('2d'), out: new Uint32Array(image.data.buffer),
            // A light page has the night of rare.js behind it too.
            night: cssVar('--night') ? css('--night') : page,
            // A new pixel shines on its way from the night to the color of the page.
            glow: pale ? [middle, bright] : [bright, middle],
            // Flying pieces are mostly dark. Bright ones would flash too much where many pass.
            dust: [...(pale ? ['--text-detail', '--text-nav', '--text-detail'] : ['--line', '--selection-line', '--line']).map(css), dark, dark, ice],
            embers: [middle, frost, pale ? css('--bg-card') : bright],
            // When each spot is torn off, filled in and whole, and when its part is done
            torn: times().fill(Infinity), fills: times(), opens: times(), seals: times(), shield: new Uint8Array(w * h),
            // Rubble at rest, and how high it lies on the floor and on top of the stage
            pile: new Uint32Array(w * h),
            heaps: [{floor: h, x0: 0, x1: w}, {floor: scene.y0, x0: scene.x0, x1: scene.x1}].map(heap => ({...heap, tall: new Uint16Array(w), waiting: 0})),
            bits: [], trips: [], next: 0, time: 0, last: 0, end: 0, start: performance.now(), moves: [],
        };
        show.frame = requestAnimationFrame(loop);
        addEventListener('resize', clear);
    }

    // The stage without its cut corners. Nothing is ever drawn on it.
    const inScene = (x, y) => {
        const {x0, x1, y0, y1} = show.scene;
        return x >= x0 && x < x1 && y >= y0 && y < y1 && !((x === x0 || x === x1 - 1) && (y === y0 || y === y1 - 1));
    };
    const heapAt = (x, y) => show.heaps[+(y < show.scene.y0 && x >= show.scene.x0 && x < show.scene.x1)];

    // Neighbors share a slab. Many slabs fly in one piece until they hit something.
    const slabOf = (x, y) => ((x + (y >> 3) * 5) / 14 | 0) + (y >> 3) * 97;

    // The color of a spot as rubble. What would not show in the night becomes colored dust.
    function rubble(i) {
        const {look, dust, embers, night, page, w} = show;
        if (!look[i]) return 0;
        const x = i % w;
        const y = i / w | 0;
        const luck = noise((x >> 1) + (y >> 1) * w + 0.3);
        if (luck < 0.11) return embers[luck * 1e4 % embers.length | 0];
        if (!alike(look[i], night) && !alike(look[i], page)) return look[i];
        return dust[(luck > 0.75 ? luck * 1e4 % 1 : noise(slabOf(x, y) + 0.7)) * dust.length | 0];
    }

    // Moves the real parts in steps. `poses` gets the way to the Pokémon, from -1 to 1.
    function sway(poses, timing) {
        for (const piece of document.querySelectorAll(LOOSE)) {
            const {left, top, width, height} = piece.getBoundingClientRect();
            const [x, y] = [show.hit.x - left - width / 2, show.hit.y - top - height / 2];
            const away = Math.hypot(x, y) || 1;
            const frames = poses(x / away, y / away).map(transform => ({transform, easing: 'steps(1)'}));
            show.moves.push(piece.animate(frames, timing(away)));
        }
    }

    // ---- The charge: the page leans to the light and loses its first pixels ----

    function charge(hit, ms) {
        clear();
        begin(hit);
        const {w, px, py, max, look, torn, opens, trips} = show;
        sway((x, y) => Array.from({length: 17}, (_, k) => {
            const pull = (k / 16) ** 2 * (max ? 1 : 0.4);
            return `translate(${x * pull * 20 + k % 2 * pull * 3}px, ${y * pull * 14}px) skewX(${Math.sign(y) * x * pull * 15}deg)
                scale(${1 + Math.abs(x) * pull * 0.05}, ${1 + Math.abs(y) * pull * 0.2})`;
        }), () => ms + 100);
        look.forEach((color, i) => {
            const from = {x: i % w, y: i / w | 0};
            if (!color || noise(i + 0.2) > (max ? 0.1 : 0.04) || inScene(from.x, from.y)) return;
            torn[i] = ms * (1 - noise(i + 0.6) ** 1.6 * 0.95);
            opens[i] = Infinity;
            trips.push({x: px, y: py, i, from, at: torn[i], end: torn[i] + 520, color: rubble(i)});
        });
        trips.sort((a, b) => a.at - b.at);
        show.end = ms + 600;  // In case no burst follows
    }

    // ---- The burst ----

    // Decides when each spot is torn off and when it is back.
    function schedule() {
        const {w, max, parts, far, torn, opens, fills, words, seals, shield} = show;
        // A small burst reaches less far and is repaired sooner, but the battle's boxes never wait.
        const reach = max ? Infinity : 128;
        const pace = time => (max || time < 2300 ? time : 2300 + (time - 2300) * 0.42);
        for (const {x0, x1, y0, y1, start, end, ground} of parts) {
            const when = (share, i) => pace(start + (end - start - 160) * share + noise(i + 0.5) * 160);
            for (let y = y0; y < y1; y++) {
                for (let x = x0; x < x1; x++) {
                    const i = y * w + x;
                    const slab = noise(slabOf(x, y));
                    shield[i] = !ground;
                    if (inScene(x, y) || far[i] + slab * 60 - 30 > reach) continue;
                    const across = (x - x0) / (x1 - x0);
                    const up = (y1 - y) / (y1 - y0);
                    // First the outline from corner to corner, then the inside from the ground up.
                    const outline = x === x0 || x === x1 - 1 || y === y0 || y === y1 - 1;
                    const built = when(outline ? (across + up) * 0.17 : 0.18 + up * (ground ? 0.8 : 0.4), i);
                    // Words and pictures come last, from left to right.
                    const word = words[i] >>> 24 > 10;
                    torn[i] = far[i] / WAVE + slab * 60;
                    fills[i] = word ? built : 0;
                    opens[i] = word ? when(0.6 + across * 0.4, i) : built;
                    seals[i] = outline && !ground ? pace(end) : 0;
                }
            }
        }
        show.end = [opens, seals].reduce((last, all) => all.reduce((a, b) => Math.max(a, b), last), 0) + GLOW;
        const logo = parts.find(part => part.logo);
        if (max && logo) show.finale = {x: (logo.x0 + logo.x1) / 2, y: (logo.y0 + logo.y1) / 2, at: logo.end - 1900, end: logo.end};
    }

    // Cuts what is torn off into pieces of 2 x 2, each with a push away from the Pokémon.
    function shatter() {
        const {w, h, max, px, py, torn, far, look, page, pale} = show;
        const bits = [];
        const push = (x, y, i, luck) => {
            const force = (max ? 1.05 : 0.7) * (0.3 + noise(luck + 0.2) * 0.9) / (1 + far[i] / 200);
            const turn = Math.atan2(y - py, x - px) + (noise(luck + 0.4) - 0.5) * 1.3;
            return {at: torn[i], vx: Math.cos(turn) * force, vy: Math.sin(turn) * force - 0.12};
        };
        const slabs = {};
        for (let y = 0; y < h - 1; y += 2) {
            for (let x = 0; x < w - 1; x += 2) {
                const spots = [0, 1, w, w + 1].map(k => y * w + x + k);
                const i = spots.find(one => torn[one] < Infinity && look[one]);
                // Not all of a plain area flies, or there would be too much of it.
                if (i === undefined || (alike(look[i], page) && noise(i) > 0.6)) continue;
                const colors = spots.map(rubble);
                const slab = slabOf(x, y);
                slabs[slab] = slabs[slab] || push(x, y, i, slab);
                const single = noise(slab + 0.1) > 0.7 || noise(i + 0.8) < 0.15;
                bits.push({
                    x, y, hops: 0, big: noise(i + 0.15) < 0.1, ...(single ? push(x, y, i, i) : slabs[slab]), colors,
                    // On a light page, much of the rubble turns out to be white.
                    rest: colors.map((color, k) => (pale && noise(i + k + 0.45) < 0.4 ? look[spots[k]] : color)),
                });
            }
        }
        show.bits = bits.filter((_, k) => noise(k + 0.6) < PIECES / bits.length);
    }

    function blast(hit) {
        clear();
        seed++;
        begin(hit);
        schedule();
        shatter();
        planTrips();
        show.burst = true;
        // What is left standing gets a knock.
        if (!show.max) sway((x, y) => [14, 9, -6, -3, 3, 0].map(push => `translate(${-x * push}px, ${-y * push}px)`), away => ({duration: 330, delay: away / CELL / WAVE}));
    }

    // ---- Rubble ----

    // Puts one pixel on a drift, where it rolls down to a lower neighbor.
    function drop(x, y, color) {
        const {w, pile} = show;
        x = clamp(Math.round(x), 0, w - 1);
        const {tall, floor, x0, x1} = heapAt(x, y);
        for (let roll = 0; roll < 60; roll++) {
            const side = noise(x + roll) < 0.5 ? -1 : 1;
            const next = [x + side, x - side].find(one => one >= x0 && one < x1 && tall[one] < tall[x] - 1);
            if (next === undefined) break;
            x = next;
        }
        if (tall[x] < floor) pile[(floor - ++tall[x]) * w + x] = color;
    }

    // Moves a piece. Gives false once it has come to rest.
    function fall(bit, passed) {
        const {w, scene} = show;
        bit.vx *= DRAG;
        bit.vy = bit.vy * DRAG + GRAVITY * passed;
        let x = bit.x + bit.vx * passed;
        let y = Math.max(bit.y + bit.vy * passed, -90);
        if (x < 0 || x > w - 2) {
            bit.vx *= -0.55;
            x = clamp(x, 0, w - 2);
        }
        // The stage is solid: rubble lands on it, and bounces off its other sides.
        if (bit.y >= scene.y1 && inScene(x, y)) {
            y = scene.y1;
            bit.vy = Math.abs(bit.vy) * 0.4;
        } else if (bit.y >= scene.y0 && inScene(x, y)) {
            x = bit.x;
            bit.vx *= -0.5;
        }
        const {tall, floor} = heapAt(x, bit.y);
        const level = floor - tall[x | 0] - 2;
        if (y >= level) {
            y = level;
            if (bit.hops++ > 2 || bit.vy < 0.09) {
                bit.rest.forEach((color, k) => color && drop(x + k % 2, y, color));
                return false;
            }
            const luck = noise(bit.at + bit.x);
            bit.vy *= -0.4 - luck * (bit.hops < 2 ? 0.7 : 0.3);
            bit.vx = bit.vx * 0.7 + (luck - 0.5) * 0.35;
        }
        return Object.assign(bit, {x, y});
    }

    // Takes pixels off a drift, from its peaks and from near x. Gives the place and a color.
    function dig(heap, x, count) {
        const {w, pile} = show;
        const {tall, floor} = heap;
        // The waves in here keep the drift hilly as it sinks.
        const worth = one => (tall[one] ? tall[one] - Math.abs(one - x) * 0.3 + Math.sin(one / 6 + seed) * 7 + Math.sin(one / 2.3) * 3 : -Infinity);
        let [peak, color] = [x, 0];
        for (let k = 0; k < count; k++) {
            for (let one = 0, best = worth(peak); one < w; one++) if (tall[one] && worth(one) > best) best = worth(peak = one);
            if (!tall[peak]) break;
            const spot = (floor - tall[peak]--) * w + peak;
            color = pile[spot];
            pile[spot] = 0;
        }
        return {x: peak, y: floor - tall[peak], color};
    }

    // ---- The repair ----

    // Not every spot gets its own pixel, or there would be too many in the air.
    function planTrips() {
        const {w, opens, torn, look, words, page, trips} = show;
        look.forEach((color, i) => {
            const share = words[i] >>> 24 > 60 ? 1 : alike(color, page) ? 0.2 : 0.6;
            if (!color || torn[i] === Infinity || noise(i + 0.9) > share) return;
            const [x, y] = [i % w, i / w | 0];
            heapAt(x, y).waiting++;
            trips.push({x, y, i, at: Math.max(opens[i] - 500 - noise(i + 0.11) * 350, 500), end: opens[i]});
        });
        trips.sort((a, b) => a.at - b.at);
    }

    function launch() {
        const {trips, bits, time, middle} = show;
        for (; show.next < trips.length && trips[show.next].at <= time; show.next++) {
            const trip = trips[show.next];
            if (!trip.from) {
                // Shares the drift out evenly, so that it is used up at the end.
                const heap = heapAt(trip.x, trip.y);
                trip.from = dig(heap, trip.x, Math.ceil(heap.tall.reduce((a, b) => a + b, 0) / heap.waiting--));
                trip.goal = rubble(trip.i);
                trip.color = noise(trip.i + 0.6) < 0.3 ? middle : trip.from.color || trip.goal;
            }
            bits.push({trip, bend: (noise(trip.i + 0.4) - 0.5) * 7});
        }
    }

    // ---- Drawing ----

    function put(x, y, color, behind = show.time > REPAIR) {
        const {w, h, out, shield, torn, opens, time} = show;
        [x, y] = [Math.round(x), Math.round(y)];
        const i = y * w + x;
        if (!color || x < 0 || y < 0 || x >= w || y >= h || inScene(x, y)) return;
        if (!(behind && shield[i] && (torn[i] > time || opens[i] < time))) out[i] = color;
    }

    // Out of the rubble, up, and over into place, with a tail. Gives false on arrival.
    function fly({trip, bend}) {
        const {x, y, from, at, end, color, goal} = trip;
        const {time} = show;
        for (const late of [90, 45, 0]) {
            const k = clamp((time - late - at) / (end - at), 0, 1);
            const go = k * k * (3 - 2 * k);
            const [a, b, c] = [(1 - go) ** 2, 2 * go * (1 - go), go * go];
            put(a * from.x + b * (from.x + (x - from.x) * 0.15 + bend) + c * x, a * from.y + b * (y - 6) + c * y, late ? half(color) : k > 0.5 && goal || color);
        }
        return time < end;
    }

    function tumble(bit, passed) {
        const {x, y, colors, big, at} = bit;
        if (show.time < at) return true;
        if (!fall(bit, passed)) return false;
        // Fast pieces leave a streak, and a few fly close to the viewer.
        const [dx, dy] = [bit.x - x, bit.y - y];
        if (Math.abs(dx) + Math.abs(dy) > 5) for (const k of [0.3, 0.6]) put(x + dx * k, y + dy * k, show.dark);
        const size = big ? 4 : 2;
        const tone = colors.find(color => color);
        for (let k = 0; k < size * size; k++) {
            const [across, down] = [k % size, k / size | 0];
            put(bit.x + across, bit.y + down, !big ? colors[k] : across === 3 || down === 3 ? half(tone) : tone);
        }
        return true;
    }

    // Pixels hop on the drift while they wait for their turn.
    function stir() {
        const {w, h, pile, heaps: [{tall}], time} = show;
        for (let k = 0; k < 40 && time > REPAIR; k++) {
            const beat = time / 420 + noise(k);
            const x = noise(k + 0.5 + Math.floor(beat)) * w | 0;
            if (tall[x] > 1) put(x, h - tall[x] - Math.sin(beat % 1 * Math.PI) * 5, pile[(h - tall[x]) * w + x]);
        }
    }

    // The very last pixel hops along the floor, leaps up to the logo and completes it.
    function finish({x: goalX, y: goalY, at, end}) {
        const {w, h, time, glow} = show;
        for (const tail of [3, 2, 1, 0]) {
            const trip = (time - tail * PICTURE - at) / (end - at);
            if (trip < 0 || trip > 1) continue;
            const run = trip / 0.6;
            const leap = (trip - 0.6) / 0.4;
            const x = leap < 0 ? w * 0.7 + (3 - w * 0.7) * run : 3 + (goalX - 3) * leap;
            const y = h - 3 - (leap < 0 ? Math.abs(Math.sin(run * Math.PI * 9)) * 4 : (h - 3 - goalY) * leap * (2 - leap));
            for (const k of [0, 1, 2, 3]) put(x + k % 2, y + (k >> 1), glow[tail ? 1 : 0], false);
        }
    }

    function draw(passed) {
        const {w, h, out, time, torn, opens, fills, seals, back, look, page, night, plan, pile, heaps: [{tall}], far, glow, dark, middle, burst, finale} = show;
        launch();
        for (let i = 0; i < out.length; i++) {
            const x = i % w;
            const y = i / w | 0;
            const since = time - opens[i];
            out[i] = 0;
            if (time >= torn[i]) {
                // The builders mark the outlines in the night first.
                const marked = seals[i] && (x + y) % 6 < 3 && time > REPAIR + noise(i) * 900;
                if (since < 0) out[i] = fills[i] && time >= fills[i] ? (back[i] || page) | OPAQUE : marked ? plan : night;
                else if (since < GLOW && look[i]) out[i] = since < 70 ? glow[0] : since < 140 ? glow[1] : look[i];
                // A finished part lights up once.
                if (seals[i] && time > seals[i] && time < seals[i] + 130) out[i] = glow[1];
            }
            if (pile[i]) {
                const deep = y - h + tall[x] + noise(i) * 5;
                put(x, y, deep < 9 || y < h / 2 ? pile[i] : deep < 24 ? shade(pile[i]) : half(pile[i]), true);
            }
            // The wave: a bright edge, and sparks that thin out behind it
            const behind = time * WAVE - far[i];
            if (burst && behind > 0 && behind < 24 && (behind < 4 || (behind < 14 ? (x + y) % 2 : x % 2 && y % 2))) put(x, y, behind < 4 ? glow[0] : behind < 8 ? middle : dark);
        }
        show.bits = show.bits.filter(bit => (bit.trip ? fly(bit) : tumble(bit, passed)));
        if (burst) stir();
        if (finale) finish(finale);
        show.context.putImageData(show.image, 0, 0);
    }

    function loop(now) {
        show.time = Math.max(now - show.start, 0);
        if (show.time > show.end) return clear();
        show.frame = requestAnimationFrame(loop);
        if (now - show.last < PICTURE) return;
        const passed = Math.min(now - (show.last || now - PICTURE), 80);
        show.last = now;
        draw(passed);
    }

    function clear() {
        if (!show) return;
        cancelAnimationFrame(show.frame);
        removeEventListener('resize', clear);
        show.moves.forEach(move => move.cancel());
        show.canvas.remove();
        show = null;
    }

    return {charge, blast, clear};
})();
