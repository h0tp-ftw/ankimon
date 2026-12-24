// Stable: the right panel is a swimming pool, seen from above. Seven Luvdisc swim into each other and into
// Magikarp, until one after another they find the beat. How many of them are in step is how far the install
// has come. Magikarp has done the right steps from the start. After the show the lights of the pool go
// down, and one after another falls asleep around it.
(() => {
	'use strict';
	const { abs, atan2, cos, sin, min, max, round, floor, hypot, PI } = Math;
	const TAU = PI * 2;
	const calm = matchMedia('(prefers-reduced-motion: reduce)');
	const [version, from, title, badge, value, date, link, arrow] = ['installed-version', 'installed-from', 'latest-release-title', 'release-badge', 'release-value', 'release-date', 'release-notes', 'pair-arrow']
		.map((id) => document.getElementById(id));
	const [installed, releases] = [version, link].map((element) => element.closest('.side'));
	// A pre-release has another panel, without a picker.
	const branch = ['branch-target', 'branch-badge', 'branch-commit', 'branch-changes'].map((id) => document.getElementById(id));
	let [offer, words] = [];
	const part = (begin, end, now) => max(0, min(1, (now - begin) / (end - begin)));
	const ease = (n) => n * n * (3 - 2 * n);
	const mix = (a, b, n) => a + (b - a) * n;
	const list = (count, make) => Array.from({ length: count }, (_, n) => make(n));
	const GRAIN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];  // For edges that go over into something else, pixel by pixel
	const grain = (x, y) => (GRAIN[(y & 3) * 4 + (x & 3)] + 0.5) / 16;

	// ---------- Paper ----------
	// Shapes are filled pixel by pixel, so they have hard edges at every turn and size. A pixel is 2 screen pixels wide.
	let paper = null;
	let C = {};  // Colors, and sets of [outline, lit, base, shade]
	let depth = 0;  // 0 at the surface to 3 near the floor

	function add(name, parent) {
		const canvas = Object.assign(document.createElement('canvas'), { className: `ballet ballet-${name}`, ariaHidden: 'true' });
		parent.append(canvas);
		return { canvas, pen: canvas.getContext('2d') };
	}
	function open(page, w, h) {
		paper = page;
		if (page.w !== w || page.h !== h) {
			const picture = page.pen.createImageData(w, h);
			Object.assign(page, { w, h, picture, pixels: new Uint32Array(picture.data.buffer), owner: new Uint32Array(w * h), shapes: 0 });
			Object.assign(page.canvas, { width: w, height: h });
			Object.assign(page.canvas.style, { width: `${2 * w}px`, height: `${2 * h}px` });
		}
		page.pixels.fill(0);
	}
	// `dim` is how far every color has gone over to that of the panel, with the lights down.
	function close(dim = 0) {
		const { pixels, pen, picture } = paper;
		const seen = {};
		if (dim) pixels.forEach((color, at) => { if (color) pixels[at] = seen[color] ??= pack(blend(split(color), C.card, dim), (color >>> 24) / 255); });
		pen.putImageData(picture, 0, 0);
	}

	const pack = ([r, g, b], alpha = 1) => ((round(alpha * 255) << 24) | (round(b) << 16) | (round(g) << 8) | round(r)) >>> 0;
	const split = (color) => [0, 8, 16].map((at) => (color >>> at) & 255);
	const blend = (a, b, n) => a.map((value, at) => mix(value, b[at], n));
	function mixColors() {
		const root = document.documentElement;
		const bleach = root.dataset.theme === 'light' ? 0.42 : 0;
		const read = (name) => getComputedStyle(root).getPropertyValue(`--${name}`).match(/\w\w/g).map((pair) => parseInt(pair, 16));
		const [psychic, fire, fighting, ground, electric, steel, water, ice] = 'psychic fire fighting ground electric steel water ice'.split(' ').map((name) => read(`type-${name}`));
		// From -1, black, to 1, white
		const tone = (color, n) => pack(color.map((value) => mix(value, n < 0 ? 0 : 255, abs(n))));
		const tones = (edge, color, ...steps) => [edge, ...steps.map((n) => tone(color, n))];
		const [dark, wine] = [tone(fighting, -0.68), tone(psychic, -0.62)];
		const pool = (n, shade = 1) => pack(blend(ice, water, n).map((value) => mix(value * shade, 255, bleach)));
		C = {
			theme: root.dataset.theme, bleach,
			pink: tones(wine, psychic, 0.78, 0.42, 0.1), belly: tones(wine, psychic, 0.95, 0.75, 0.5), cap: tones(wine, psychic, 0.7, 0.15, -0.25),
			lips: tones(dark, psychic, 0.8, 0.55, 0.3), kiss: tone(psychic, 0.82), tongue: tone(psychic, -0.25), mouth: tones(tone(psychic, 0.3), fighting, -0.5, -0.72, -0.72),
			red: [dark, tone(fire, 0.28), pack(blend(fire, fighting, 0.55)), tone(fighting, -0.18)], cream: tones(dark, ground, 0.85, 0.62, 0.15),
			gold: [dark, tone(electric, 0.55), pack(electric), pack(blend(electric, fire, 0.55))], steel: tones(tone(steel, -0.65), steel, 1, 0.1, -0.3),
			white: tone(steel, 1), ink: tone(fighting, -0.85), eye: tones(dark, steel, 1, 1, 0.3), spray: [tone(water, -0.1), tone(steel, 1), tone(ice, 0.6), pool(0.5)],
			grate: tones(tone(steel, -0.55), steel, 0.1, -0.12, -0.3),
			dry: [0.72, 0.62, 0.35].map((n) => tone(ice, n)), damp: [0.42, 0.32, 0.05].map((n) => tone(ice, n)), thin: [0.05, 0.14, 0.3].map((n) => pool(n)),
			wet: [0.36, 0.45, 0.62].map((n) => pool(n)), wall: pool(0.6, 0.84), sea: blend(ice, water, 0.6), hole: [0.75, 0.48, 0.3].map((shade) => pack(blend(ice, water, 0.8).map((value) => value * shade))),
			net: tone(ice, bleach ? 0.85 : 0.3), ripple: [tone(ice, 0.8), pool(0.85)], box: ['line', 'bg-darker'].map((name) => pack(read(name))), card: read('bg-card'), fade: pack(blend(read('bg-card'), ice, 0.55)),
			soft: [0.14, 0.24, 0.34].map((alpha) => pack(water.map((value) => value * 0.4), alpha)),
		};
	}
	// What is under water takes on its color.
	const under = (color) => (depth ? pack(blend(split(color), C.sea, [0, 0.16, 0.5, 0.75][depth])) : color);
	const dot = (x, y, color, size = 1) => list(size * size, (n) => {
		const [left, top] = [round(x) + n % size, round(y) + floor(n / size)];
		if (left >= 0 && top >= 0 && left < paper.w && top < paper.h) paper.pixels[top * paper.w + left] = under(color);
	});
	// The light comes from the top left: `glow` and `dusk` are the widths of the lit and the shaded edge.
	function fill(shape, set, glow = 1, dusk = 1) {
		const { w, h, pixels, owner } = paper;
		const me = paper.shapes += 1;
		const [edge, lit, base, shade] = (Array.isArray(set) ? set : [0, set, set, set]).map((color) => color && under(color));
		const filled = [];
		const rows = shape.map(([, y]) => y);
		for (let y = max(1, floor(min(...rows))); y <= min(h - 2, max(...rows)); y += 1) {
			const cuts = shape.flatMap(([x0, y0], at) => {
				const [x1, y1] = shape[(at + 1) % shape.length];
				return (y0 <= y + 0.5) === (y1 <= y + 0.5) ? [] : x0 + (y + 0.5 - y0) / (y1 - y0) * (x1 - x0);
			}).sort((a, b) => a - b);
			for (let n = 0; n + 1 < cuts.length; n += 2) for (let x = max(1, round(cuts[n])); x < min(w - 1, round(cuts[n + 1])); x += 1) filled.push(y * w + x);
		}
		filled.forEach((at) => { owner[at] = me; });
		if (edge) filled.forEach((at) => [1, -1, w, -w].forEach((step) => { if (owner[at + step] !== me) pixels[at + step] = edge; }));
		const out = (at) => owner[at] !== me;
		filled.forEach((at) => { pixels[at] = glow && out(at - glow * (w + 1)) && out(at - glow * w) ? lit : dusk && out(at + dusk * (w + 1)) ? shade : base; });
	}

	// ---------- Shapes ----------
	const curve = (points, count = 4) => points.flatMap((b, at) => {
		const [a, c, d] = [-1, 1, 2].map((step) => points[(at + step + points.length) % points.length]);
		return list(count, (k) => k / count).map((n) => b.map((p, q) => p + 0.5 * n * (c[q] - a[q] + n * (2 * a[q] - 5 * p + 4 * c[q] - d[q] + n * (3 * p - a[q] - 3 * c[q] + d[q])))));
	});
	const flip = (shape) => shape.map(([u, v]) => [u, -v]);
	const both = (half) => curve([...half, ...flip(half.filter(([, v]) => v)).reverse()]);
	const oval = (u, v, a, b = a, count = 20) => list(count, (at) => [u + a * cos(at / count * TAU), v + b * sin(at / count * TAU)]);
	// A line that gets thinner, such as a whisker
	const stroke = (points, thick, thin) => [1, -1].flatMap((sign) => {
		const side = points.map(([x, y], at) => {
			const [a, b] = [points[max(0, at - 1)], points[min(points.length - 1, at + 1)]];
			const wide = mix(thick, thin, at / (points.length - 1)) * sign / (hypot(b[0] - a[0], b[1] - a[1]) || 1);
			return [x - (b[1] - a[1]) * wide, y + (b[0] - a[0]) * wide];
		});
		return sign > 0 ? side : side.reverse();
	});

	// From above, swimming to the right
	const HEART = list(36, (at) => at / 36 * TAU).map((n) => [(13 * cos(n) - 5 * cos(2 * n) - 2 * cos(3 * n) - cos(4 * n)) * 0.56, 8 * sin(n) ** 3]);
	const TAIL = both([[-5, 0], [-8, 2.5], [-13, 5.5], [-11.5, 1.6], [-10.5, 0]]);
	const FIN = curve([[4, 4], [2, 8], [-1.5, 10], [-2, 7], [-0.5, 4]]);
	const BODY = both([[10, 0], [9.4, 3], [6, 5.2], [1, 5.4], [-4, 3], [-7.5, 1.2], [-8, 0]]);
	const CREST = both([[3, 0], [1.6, 1.5], [0.4, 0.9], [-1.2, 1.7], [-2.6, 0.8], [-4.4, 1.2], [-6, 0]]);

	// `long` and `wide` stretch a swimmer, a roll shows its other side, `bend` swings its tail.
	function swimmer(s, isKarp, shadow) {
		const [c, d] = [cos, sin].map((f) => f(round(s.turn / TAU * 40) / 40 * TAU));
		const [size, side, shut] = [s.size * (1 + s.high * 0.5), cos(s.roll), s.shut > 0];
		const fall = shadow ? 1 + s.high * 3 - s.deep * 0.8 : 0;
		const [x, y] = [round(s.x + pool.x + 4 * fall), round(s.y + pool.y + 6 * fall)];
		const at = ([u, v]) => {
			const [a, b] = [u * s.long * size, v * s.wide * max(0.3, abs(side)) * size + (u < 0 ? s.bend * u * u / 60 : 0)];
			return [x + a * c - b * d, y + a * d + b * c];
		};
		const paint = (shape, set, glow, dusk) => fill(shape.map(at), set, glow, dusk);
		const eyes = (...where) => where.map(at).forEach(([left, top]) => {
			dot(left, top, C.ink);
			dot(left + shut, top - !shut, C.ink);
			if (s.rest === 1) [-1, 2].forEach((aside) => dot(left + aside, top - 1, C.ink));  // Fast asleep
		});
		if (shadow) {
			const [rim, core] = C.soft.slice(s.deep > 0.7 ? 1 : 0);
			(isKarp ? [TAIL, FIN, flip(FIN), BODY] : [HEART]).forEach((shape) => paint(shape, [rim, core, core, core]));
		} else if (isKarp) {
			[TAIL, FIN, flip(FIN)].forEach((shape) => paint(shape, C.cream));
			if (side < 0) paint(oval(5, 0, 4.4, 8.2), C.cap);  // From below, its edge looks out on both sides of the head.
			paint(oval(10, 0, 1.8, 2.8), C.lips);
			paint(BODY, side < 0 ? C.cream : C.red, 1, 2);
			if (side < 0) return eyes([6, 3], [6, -3]);
			paint(CREST, [0, ...C.gold.slice(1)]);
			[-1, 1].forEach((v) => {
				paint(oval(6.6, v * 4.8, 1.8), shut ? C.red : C.eye, 1, 0);
				dot(...at([7, v * 5.4]), C.ink);
			});
			if (!s.cap) return;
			const brow = s.blind ? 7.6 : 5;
			paint(oval(brow, 0, 3.6, s.blind ? 5.6 : 4.4), C.cap);
			dot(...at([brow, 0]), C.white);
		} else {
			paint(HEART, side < 0 ? C.belly : C.pink, 1, 2);
			if (side < 0) return;
			paint(oval(4.6, 0, 1.3, 1.6, 8), C.kiss);
			eyes([1.6, 3.4], [1.6, -3.4]);
		}
	}

	// Magikarp from the front, for the one moment when it looks at you
	const CROWN = curve([[-18, -30], [-23, -57], [-10, -46], [0, -66], [10, -46], [23, -57], [18, -30]], 3);
	const HEAD = curve([[0, -42], [20, -38], [34, -20], [38, 2], [33, 24], [18, 39], [0, 43], [-18, 39], [-33, 24], [-38, 2], [-34, -20], [-20, -38]]);
	const SCALES = [[-8, -34], [8, -34], [-17, -26], [0, -27], [17, -26], [29, 14], [-29, 14], [24, 25], [-24, 25], [12, 35], [-12, 35], [33, 4], [-33, 4]]
		.map(([u, v]) => stroke(oval(u, v, 5.5, 5, 12).slice(0, 7), 0.7, 0.7));
	const DOME = curve([[-31, -24], [-30, -40], [-18, -53], [0, -58], [18, -53], [30, -40], [31, -24], [16, -30], [0, -32], [-16, -30]]);
	const HEM = stroke(curve([[-32, -23], [-17, -30], [0, -32], [17, -30], [32, -23], [32, -23]]).slice(0, 20), 2.4, 2.4);
	const SMALL = curve([[-7, 2], [-6.5, -3], [-3.5, -6], [0, -7], [3.5, -6], [6.5, -3], [7, 2]]);
	const brush = (x, y, size, turn) => (shape, set, glow = 0, dusk = 0) => {
		const [c, d, wide] = [cos(turn) * size, sin(turn) * size, max(1, size * 4)];
		fill(shape.map(([u, v]) => [x + u * c - v * d, y + u * d + v * c]), set, glow && max(1, round(glow * wide)), dusk && max(1, round(dusk * wide)));
	};
	function face(x, y, size, turn, sway, shut) {
		const paint = brush(x, y, size, turn);
		const pair = (shape, ...rest) => [shape, shape.map(([u, v]) => [-u, v])].forEach((one) => paint(one, ...rest));
		const fine = size > 0.4;
		paint(CROWN, C.gold, 0.6, 1);
		pair(curve([[30, 8], [50, sway - 8], [66, sway - 10], [63, sway + 2], [67, sway + 12], [58, sway + 19], [54, sway + 29], [32, 26]]), C.cream, 0.6, 0.7);
		if (fine) [-3, 9, 19].forEach((v) => pair(stroke([[38, 13 + v * 0.3], [50, 6 + v * 0.8 + sway * 0.8], [59, v + sway]], 0.8, 0.3), C.cream[3]));
		paint(HEAD, C.red, 0.8, 1.6);
		if (fine) SCALES.forEach((shape) => paint(shape, C.red[3]));
		if (fine) paint(stroke([[-24, -27], [-18, -33], [-11, -36]], 1.4, 1), C.white);  // Still wet
		pair(stroke(curve([[15, 9], [27, 14 + sway * 0.3], [38, 27 + sway], [44, 45 + sway * 2], [44, 45 + sway * 2]], 5).slice(0, 20), 2.8, 0.6), C.gold, 0.2, 0.2);
		paint(oval(0, 15, 21, 18, 28), C.lips, 0.8, 1.2);
		paint(oval(0, 15, 13, 10.5), C.mouth);
		paint(oval(0, 21, 8, 4), C.tongue);
		pair(oval(29, -13, 14.5, 15, 28), shut ? C.red : C.eye, 0, 1);
		if (shut) return pair(stroke([[17, -10], [29, -6], [41, -10]], 1.2, 1.2), C.red[0]);
		[-28, 28].forEach((u) => {
			paint(oval(u, -11, 5.4, 6), C.ink);
			if (size > 0.3) paint(oval(u - 2, -13.6, 1.8), C.white);
		});
	}
	function bathingCap(x, y, size, turn) {
		if (size < 0.3) {
			// Small enough to hang on the arrow
			const [left, top] = [round(x), round(y)];
			fill(SMALL.map(([u, v]) => [left + u, top + v]), C.cap, 1, 2);
			fill([[left - 7, top + 1], [left + 7, top + 1], [left + 7, top + 3], [left - 7, top + 3]], C.cap);
			[[0, -4], [-1, -3], [1, -3], [0, -2], [-5, -2], [4, -2]].forEach(([u, v]) => dot(left + u, top + v, C.white));
			return dot(left, top - 3, C.gold[2]);
		}
		const paint = brush(x, y, size, turn);
		paint(DOME, C.cap, 1, 1.5);
		paint(HEM, C.cap, 0.3, 0.3);
		[[-17, -41], [0, -47], [17, -41]].forEach(([u, v]) => {
			list(5, (n) => paint(oval(u + 3 * sin(n / 5 * TAU), v - 3 * cos(n / 5 * TAU), 2.3), C.white));
			paint(oval(u, v, 1.6), C.gold[2]);
		});
	}

	// ---------- The dance ----------
	const BEAT = 0.6;  // Seconds. Every round has four: flop, turn, flop, glide.
	const FIGURES = [0, 13, 28, 43, 58, 73, 87];  // The percentage at which each begins. After them, 7 is the ending and 8 a failure.
	const FINDS_IT = [0, 13, 13, 28, 28, 43, 43, 43];  // The percentage at which each swimmer finds the beat. Magikarp is the first.
	const LATE = [0, 2.6, 0.9, 1.7, 3.2, 0.5, 2.1, 3.6];  // How many beats behind they are until then
	const HEAP = [[0, -1, 0], [-9, 3, 2.2], [8, 4, -0.7], [-2, 8, 1.4], [4, -7, -2.5], [-7, -6, 0.5], [11, -3, 3], [1, 2, -1.6]];
	const [SNAP, HANG, DROP, HIT, BOW, CALM, DRY, END] = [0.38, 0.86, 1.41, 1.79, 2.22, 3, 3.4, 6.2];  // Seconds after the install
		const CROWN_SIZES = [[3, 6, 3], [6, 8, 7], [8, 10, 11], [9, 12, 15], [9, 12, 17], [7, 11, 16], [4, 9, 11], [2, 7, 5]];  // The hole, its rim and the tongues of water, every 0.06 s
	let scene = null;
	let pool = {};  // Its size, and the middle of the dance

	const around = (angle, radius, x = 0, more = {}) => ({ x: x + cos(angle) * radius, y: sin(angle) * radius, turn: angle, ...more });
	const turnTo = (s, angle, pull) => { s.turn += atan2(sin(angle - s.turn), cos(angle - s.turn)) * min(1, pull); };
	function roundOf(beats) {
		const [at, count] = [beats % 4, floor(beats / 4)];
		const [flop, turn, again, glide] = [ease(part(0, 1, at)), part(1, 2, at), ease(part(2, 3, at)), part(3, 4, at)];
		const way = count + 0.36 * (flop + again) + 0.08 * turn + 0.2 * glide;
		return { at, count, flop, again, glide, way, step: floor(at), kick: sin(part(0, 1, at % 2) * PI), turned: count + ease(turn) };
	}
	// A figure eight of two circles, and the place after `n` of its length
	function eight(n) {
		const [side, tall, angle] = [(n % 1 + 1) % 1 < 0.5 ? 19 : -19, 11 - pool.y, n * 2 * TAU];
		return { x: side * (1 - cos(angle)), y: tall * sin(angle), turn: atan2(tall * cos(angle), side * sin(angle)) };
	}

	// When it has had enough. After a failure there is only Magikarp.
	const tired = (i, act) => (act === 8 ? 3.4 : i === 5 ? 5.1 : CALM + 0.2 + i * 0.2);
	// Where everybody floats in the end. From the flower they drift apart until nobody touches the words,
	// the walls or the others. Alone, Magikarp looks at the ladder by which they have left.
	function moor() {
		const { fish, left, top, act } = scene;
		const reefs = [...words, scene.ladder.canvas].map((element) => {
			if (element === value) return value.parentElement.getBoundingClientRect();
			if (element.matches('canvas, button, .px-badge')) return element.getBoundingClientRect();
			const text = document.createRange();  // A line is as wide as the panel, but its words are not.
			text.selectNodeContents(element);
			return text.getBoundingClientRect();
		}).filter((box) => box.width).map((box) => [(box.left - left) / 2 - pool.x, (box.top - top) / 2 - pool.y, (box.right - left) / 2 - pool.x, (box.bottom - top) / 2 - pool.y]);
		const size = pool.w < 170 ? 0.85 : 1;
		const [near, far, tall] = [10 - pool.x, pool.w - pool.x - 11, pool.y - 10];
		const spots = (act === 8 ? [0] : fish).map((_, i) => (i ? around(i / 7 * TAU - TAU / 4, pool.y - 9) : around(0, 0, 0, { turn: act === 8 ? -2.04 : -0.4 })));
		const drift = (s, x, y) => Object.assign(s, { x: max(near, min(far, s.x + x)), y: max(-tall, min(tall, s.y + y)) });
		const press = (x, y, room) => max(0, room * size - hypot(x, y)) / (hypot(x, y) || 1);
		list(300, () => spots.forEach((a, i) => {
			spots.slice(i + 1).forEach((b) => {
				const [x, y] = [b.x - a.x, b.y - a.y];
				const push = press(x, y * 1.25, i ? 19 : 25) * 0.2;
				drift(a, -x * push, -y * push);
				drift(b, x * push, y * push);
			});
			reefs.forEach(([x0, y0, x1, y1]) => {
				const [x, y] = [a.x - max(x0, min(x1, a.x)), a.y - max(y0, min(y1, a.y))];
				const push = press(x, y, i ? 12.5 : 19) * 0.6;
				if (x || y) drift(a, x * push, y * push);
				else drift(a, x1 < far - 10, x1 >= far - 10);  // Out of it to the right, or down from the badge in the corner
			});
		}));
		return spots.map((s, i) => ({ ...s, turn: s.turn + (i && 0.9 * sin(i * 5.3)), size, slow: true }));
	}

	// Where swimmer `i` belongs, or nothing while it doesn't know the steps
	function place(i, act, beats, since) {
		const { at, count, flop, again, glide, kick, turned, way } = roundOf(beats);
		const [rim, share] = [pool.y - 9, i / 8 * TAU];
		const berth = scene.berths?.[i];
		if (act === 8) {
			// One turns too early, all of them end in a heap, and then they leave by the ladder. Only
			// Magikarp goes through its steps once more.
			const [x, y, turn] = HEAP[i];
			const leave = 1.15 + (i + 7) % 8 * 0.15;
			const out = since > leave + 0.22;
			if (since < 0.35) return around(share + (i === 3) * ease(since / 0.35) * 4, i === 3 ? 6 : 13);
			if (berth) return { ...berth, turn: berth.turn + ease(part(2.2, 3, since)) * TAU };
			if (since < leave) return { x, y, turn, size: 1 + 0.05 * sin(since * 9 + i) };
			return { x: pool.w - 79 - pool.x, y: (out ? -16 : 6) - pool.y, turn: out * 0.35 * sin(since * 38) - TAU / 4, size: 1 + out * 0.15 };
		}
		if (act === 7) {
			// The dive pushes them away, and they bob back. One of them turns round twice before it can sleep.
			if (berth) return i === 5 ? { ...berth, turn: berth.turn + (ease(part(3.3, 3.9, since)) + ease(part(4.1, 4.8, since))) * TAU } : berth;
			const hit = since - HIT;
			const push = hit < 0 ? (since < SNAP + 0.12) * 2 : 6 * min(1, hit * 12) * Math.exp(-hit * 5) * cos(max(0, hit - 0.08) * 17);
			return !i ? { x: 0, y: 0, turn: -TAU / 4 } : around(i / 7 * TAU - TAU / 4, since < SNAP ? 10.5 : rim + push);
		}
		if (act === 6) return around(share + turned / 16 * TAU, mix(12, rim - !i * 2, 0.5 - 0.5 * cos(beats * PI / 1.5)));
		if (act === 5) return around(share + turned / 8 * TAU, pool.y * 0.64, 0, { deep: 1 });
		if (act === 4) {
			// Two rings turn against each other, and stand still while Magikarp is stuck between them.
			const [now, times] = [since % 4.4, floor(since / 4.4)];
			const stuck = now > 0.6 && now < 1.9;
			const angle = times * 2.6 + (now < 0.6 ? now * 0.6 : stuck ? 0.36 + 0.05 * sin(now * 30) : mix(0.36, 2.6, 1 - (1 - part(1.9, 4.4, now)) ** 2));
			if (i) return i < 5 ? around(angle + i / 4 * TAU, 12, stuck ? -25 : -23) : around(i / 3 * TAU + 0.5 - angle, 12, stuck ? 25 : 23);
			const down = times % 2 ? -1 : 1;
			const y = now < 0.6 ? mix(-19, -5, ease(now / 0.6)) : stuck ? sin(now * 21) - 4.5 : mix(-4, 19, ease(part(1.9, 2.15, now)));
			return { x: stuck * sin(now * 34) * 0.8, y: y * down, turn: (1 + 2 * ease(part(3, 3.8, now))) * down * TAU / 4, blind: since > 1.9 };
		}
		if (act === 3) {
			// Single file. With a ninth place left free, they pass between each other in the middle.
			const { x, y, turn } = eight(way * 0.4 - i / 9);
			const roll = ease(part(0, 1.1, at - 0.3 * i)) * TAU;
			return i < 7 ? { x, y, turn, roll } : { x, y, turn: turn - roll };  // The last one has an idea of its own.
		}
		if (!i) {
			// Magikarp's flop, quarter turn, flop and glide make a neat square.
			const [a, b, c, d] = [cos, sin].flatMap((f) => [count, count + 1].map((n) => f(n * TAU / 4)));
			const [back, on] = [10 * flop + 1, 9 * again + 3 * glide - 11];
			return { x: a * back + b * on - (act && 27), y: c * back + d * on, turn: turned * TAU / 4 };
		}
		if (act === 1 && i < 3) return around((turned + i * 2) * TAU / 4, 9 + 2 * kick, 16);
		return act === 2 && i < 5 ? around((turned / 2 + i) * TAU / 4, 8.5 + 6 * kick, 20) : null;
	}

	function splash(x, y, count, power) {
		const born = scene.time;
		scene.ripples = [...scene.ripples.slice(-26), { x: x + pool.x, y: y + pool.y, born, power }];
		list(count, (n) => {
			const [{ x: c, y: d }, speed] = [around((n + n * 7 % 5 * 0.15) / count * TAU, 1), (20 + n * 7 % 23) * power];
			scene.drops.push({ x: x + pool.x + c * 8, y: y + pool.y + d * 8, u: c * speed, v: d * speed, born, up: 30 + n * 5 % 14 * power });
		});
	}

	function swim(dt, act, since) {
		const { fish, time, done } = scene;
		const [wide, tall] = [46, pool.y - 7];
		fish.forEach((s, i) => {
			s.knows = act > 2 || done >= FINDS_IT[i];
			const beats = time / BEAT + (s.knows ? 0 : LATE[i]);
			const { step, kick } = roundOf(beats);
			const rest = scene.berths ? part(tired(i, act), tired(i, act) + 0.4, since) : 0;
			const awake = 1 - rest;
			if (rest && !s.rest && act === 7) splash(s.x, s.y, 0, 0.45);  // Its last kick
			Object.assign(s, { hurt: max(0, s.hurt - dt * 4), shut: max(0, s.shut - dt), wait: s.wait - dt, rest });
			Object.assign(s, { long: 1 + 0.14 * kick * awake - 0.22 * s.hurt, wide: 1 - 0.12 * kick * awake + 0.24 * s.hurt, bend: (step % 2 ? 0.4 : 2) * sin(beats * TAU) * awake });
			if (s.wait > 0) return;
			const goal = !s.air && s.knows && place(i, act, beats, since);
			if (s.air) {
				// The jump: from the edge, up toward us, and in
				s.air = max(0, s.air - dt * 2);
				s.high = 1.6 * sin(s.air * PI * 0.86);
				[s.x, s.y] = [0, 1].map((k) => mix(s.home[k], s.edge[k], s.air));
				if (!s.air) splash(s.x, s.y, 6, 1);
			} else if (goal) {
				const pull = 1 - Math.exp(-dt / (goal.slow ? 0.5 : act > 6 ? 0.07 : 0.13));
				const [dx, dy] = [goal.x - s.x, goal.y - s.y];
				const go = min(pull, (act > 6 ? 260 : 120) * dt / (hypot(dx, dy) || 1));
				turnTo(s, goal.turn, pull * 1.4);
				if (goal.blind && !s.blind) splash(s.x, s.y, 12, 1.4);  // Pop
				Object.assign(s, { x: s.x + dx * go, y: s.y + dy * go, roll: goal.roll || 0, size: goal.size || 1, blind: goal.blind, deep: mix(s.deep, goal.deep || 0, 1 - Math.exp(-dt / 0.16)) });
			} else {
				// It heads for some other place at every turn, a little deeper than those who know what they do.
				if (step === 1 && s.step === 0) s.aim = atan2(tall * cos(beats * 2.3 + i) - s.y, wide * sin(beats * 1.7 + i * 2.4) - (act && i % 3 ? 26 : 0) - s.x);
				turnTo(s, s.aim, dt * (step === 1 ? 7 : 1));
				s.deep = mix(s.deep, act ? 0.3 : 0, dt * 4);
				const speed = (10 + 44 * (step % 2 ? 0 : kick)) * dt;
				const [x, y] = [s.x + cos(s.turn) * speed, s.y + sin(s.turn) * speed];
				if (abs(x) > wide || abs(y) > tall) s.aim = atan2(-y, -x);
				[s.x, s.y] = [max(-wide, min(wide, x)), max(-tall, min(tall, y))];
			}
			if (step !== s.step && !(step % 2) && !s.air && s.deep < 0.2 && act < 7 && act !== 3) splash(s.x, s.y, 0, s.knows ? 0.9 : 0.6);
			s.step = step;
		});
		// They bump into each other as long as one of the two doesn't know the steps.
		if (act < 3) fish.forEach((a, i) => fish.slice(i + 1).forEach((b) => {
			const [dx, dy] = [b.x - a.x, b.y - a.y];
			const far = hypot(dx, dy) || 1;
			if (far > 13 || (a.knows && b.knows) || a.air || b.air) return;
			[[a, -1], [b, 1]].forEach(([s, sign]) => {
				const push = (13 - far) * (s.knows ? 0.25 : 0.6) * sign / far;
				if (!s.shut) splash(s.x, s.y, 0, 0.5);
				Object.assign(s, { x: s.x + dx * push, y: s.y + dy * push }, s.shut ? {} : { hurt: 1, shut: 0.5 });
			});
		}));
	}

	// ---------- The pool ----------
	// The water wells up out of the drain. These are the distances the tiles and the water have got to.
	function shores() {
		const { time } = scene;
		const all = pool.reach;
		const rise = all * part(0.1, 1.25, time) ** 1.3;
		const [tiles, sea] = [(all + 26) * part(0, 0.9, time), rise - all / 15 * sin(rise / all * 3 * TAU)];  // Three swells, and each runs a little back again
		scene.tide = max(scene.tide, sea);  // As far as it was wet a moment ago
		return Object.assign(scene, { tiles, sea });
	}
	// The net of light on the floor is where this field changes its sign.
	const field = (u, v, sway) => sin(u * 0.2 + 1.6 * sin(v * 0.17 + sway)) + sin(v * 0.25 + 1.6 * sin(u * 0.13 - sway * 0.8));
	function isLit(u, v, sway) {
		const here = field(u, v, sway);
		return abs(here) < 0.035 || here * field(u + 1, v, sway) < 0 || here * field(u, v + 1, sway) < 0;
	}

	function drawFloor(since) {
		const { time, act, dim } = scene;
		const { w, h, pixels } = paper;
		if (act !== 7 || since > SNAP) scene.sway += 0.12 * (1 - dim);  // While the flower is quite still, so is the light.
		const { sway, tiles, sea, tide } = shores();
		const swell = act === 6 || act === 7 ? 1.25 - 0.3 * cos(time / BEAT * PI / 1.5) : 1;
		const [left, top, right, bottom] = pool.box;
		for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
			const [u, v, fine] = [x - pool.x, y - pool.y, grain(x, y)];
			const far = hypot(u, v);
			const laid = (tiles - far) / 22;
			if (laid <= fine) {
				// The real picker is see-through as long as there are tiles. This is its picture.
				const [side, end] = [x === left || x === right, y === top || y === bottom];
				if (x >= left && x <= right && y >= top && y <= bottom && !(side && end)) pixels[y * w + x] = C.box[side || end ? 0 : 1];
				continue;
			}
			const lap = min(1, far / 34) * (3.6 * sin(v * 0.17 + u * 0.03 + time * 2.4) + 1.8 * sin(v * 0.41 - u * 0.05 - time * 3.1));
			const deep = sea + lap - far;
			const soaked = deep > 0;
			const wet = soaked || tide + lap - far > 0;
			const seen = x + soaked * round(sin(y * 0.33 + sway * 1.6) * 0.8);  // Water bends what is under it.
			const tile = (seen & 7) === 0 || (y & 7) === 0 ? 2 : ((seen >> 3) * 7 + (y >> 3) * 5) % 4 ? 0 : 1;
			let color = laid < 0.5 ? C.fade : (soaked ? deep / 20 < fine ? C.thin : C.wet : wet ? C.damp : C.dry)[tile];
			if (soaked && (x < 2 || y < 3)) color = C.wall;
			else if (deep > 5 && dim < fine && isLit(u / swell, v / swell, sway)) color = C.net;
			if (abs(deep - 0.8) < 0.9 || (deep > 5 && deep < 6.4 && sin(v * 0.5 + u * 0.3 + time * 5) > 0.1)) color = C.white;  // The foam, and what the wave before left of it
			else if (deep <= 0 && deep > -1.2) color = C.damp[2];
			pixels[y * w + x] = color;
		}
		// The drain, and the steps of the ladder
		if (tiles > 12) {
			depth = min(2, sea >> 3);
			fill(oval(pool.x, pool.y, 3.4, 3.4, 12), C.grate);
			list(6, (n) => dot(pool.x - 1 + n % 2, pool.y - 3 + (n >> 1) * 2, C.grate[0]));
		}
		if (tiles > 50) [9, 14].forEach((y, at) => {
			depth = sea > 40 ? at + 1 : 0;
			fill([[w - 83, y], [w - 75, y], [w - 75, y + 2], [w - 83, y + 2]], C.steel);
		});
	}

	function ring(x, y, radius, broken) {
		const count = floor(radius * 6.3) + 1;
		list(count, (n) => {
			const { x: c, y: d } = around(n / count * TAU, 1);
			if (!broken || (n >> 2) % 3) dot(x + c * radius, y + d * radius, C.ripple[c + d < 0.3 ? 0 : 1]);
		});
	}

	// A shadow with a soft edge, only where nothing is drawn yet
	function shade(x, y, a, b) {
		for (let row = max(0, round(y - b)); row <= min(paper.h - 1, y + b); row += 1) for (let column = max(0, round(x - a)); column <= min(paper.w - 1, x + a); column += 1) {
			if (2.7 - 2.4 * hypot((column - x) / a, (row - y) / b) > grain(column, row)) paper.pixels[row * paper.w + column] ||= C.soft[1];
		}
	}
	const bead = (x, y, size) => (size < 1.2 ? dot(x, y, C.white, size < 0.8 ? 1 : 2) : fill(oval(x, y, size, size, 12), C.spray));
	// A drop gets bigger while it flies up to you, and leaves its shadow behind.
	function drawDrops(left, top) {
		scene.drops = scene.drops.filter((one) => {
			const age = scene.time - one.born;
			const high = age * (one.up - 90 * age);
			if (high < 0) return false;
			const [x, y, size] = [left + one.x + one.u * age, top + one.y + one.v * age, 0.6 + high * 0.17];
			shade(x + 1 + high * 0.3, y + 1 + high * 0.5, size, size * 0.8);
			bead(x, y, size);
			return true;
		});
	}

	function drawPool(since) {
		const { time, act } = scene;
		const { x, y } = pool;
		const fish = scene.fish.map((s, i) => [s, !i]).filter(([s]) => !s.gone && s.wait <= 0);
		depth = 0;
		fish.forEach(([s, isKarp]) => swimmer(s, isKarp, true));
		if (act === 7 && since > SNAP && since < HIT) shade(x + 1, y + 2, 14 - 6 * flight(since).high, 10 - 4 * flight(since).high);
		scene.ripples = scene.ripples.filter((one) => time - one.born < 0.9);
		scene.ripples.forEach((one) => ring(one.x, one.y, 4 + (time - one.born) * 26 * one.power, time - one.born > 0.45));
		// Single file: their wakes draw the figure.
		if (act === 3) list(84, (n) => [n, eight(n / 84)]).forEach(([n, one]) => { if ((n * 3 + time * 14) % 12 > 5) dot(one.x + x, one.y + y, C.ripple[0]); });
		if (act === 5 && fish[0][0].deep > 0.6) {
			// Eight strings of bubbles, which reach the surface as one circle
			const up = (time / BEAT / 2.5) % 1 * 1.7;
			fish.forEach(([s], i) => list(4, (n) => up - n * 0.2).filter((risen) => risen > 0 && risen < 1).forEach((risen) => {
				const one = around(atan2(s.y, s.x), hypot(s.x, s.y) - 6 + risen * 16, x + sin(risen * 9 + i) * 0.7);
				fill(oval(one.x, one.y + y, 0.6 + risen * 1.7), [C.white, C.white, C.net, C.wet[0]]);
			}));
			if (up > 1) ring(x, y, y * 0.64 + 8 + (up - 1) * 16, up > 1.3);
		}
		(act === 7 ? fish : fish.reverse()).forEach(([s, isKarp]) => {
			depth = min(3, floor(s.deep * 3.9));
			if (depth < 3) swimmer(s, isKarp);
		});
		depth = 0;
		if (act === 7 && fish[0][0].rest === 1) snore(fish[0][0], END - since);
		if (!scene.show) drawDrops(0, 0);
	}

	// The bubble at its mouth grows and shrinks with its breath, and stays big in the end.
	function snore({ x, y, turn, size }, left) {
		const breath = 2.7 + 1.3 * cos(left * 3.2);
		const one = around(turn, 10.5 * size + breath, x + pool.x);
		fill(oval(one.x, one.y + y + pool.y, breath, breath, 14), C.spray);
	}

	// ---------- The leap ----------
	function flight(since) {
		const [up, down] = [1 - (1 - part(SNAP, HANG, since)) ** 1.9, part(DROP, HIT, since) ** 1.9];
		return { up, down, high: up * (1 - down) };
	}
	// Over both panels: Magikarp, its cap and the splash
	function drawShow(since) {
		const [here, there, tip] = [offer, installed, arrow].map((element) => element.getBoundingClientRect());
		const [left, top] = [min(here.left, there.left) - 6, max(0, min(here.top, there.top) - 116)].map(floor);
		open(scene.show, floor((here.right + 6 - left) / 2), floor((min(innerHeight, here.bottom + 116) - top) / 2));
		Object.assign(scene.show.canvas.style, { left: `${left}px`, top: `${top}px` });
		const spot = (x, y) => [(x - left) / 2, (y - top) / 2];
		const start = spot(scene.left + pool.x * 2, scene.top + pool.y * 2);
		const goal = spot((tip.left + tip.right) / 2, (tip.top + tip.bottom) / 2 + 8);
		const { up, down, high } = flight(since);
		// It grows in the flower first, and drifts to the middle later.
		const [x, y] = [0, 1].map((k) => round(mix(start[k], goal[k], down ? high : ease(part(SNAP + 0.05, HANG, since)))));
		const size = mix(0.14, 0.92, high);
		if (since < HIT) {
			const sway = since < HANG ? 14 * (1 - up) + 3 : down ? -14 * down - 3 : 3 - 7 * ease(part(HANG, HANG + 0.25, since));
			const bob = since > HANG && !down ? round(2 * sin((since - HANG) * 7)) : 0;
			face(x, y + bob, size, round(ease(part(DROP - 0.04, HIT, since)) * 24) / 24 * TAU, sway, since > 1.12 && since < 1.2);
			const fallen = part(HANG - 0.2, DROP, since);
			if (high > 0.5 && !down) list(9, (n) => bead(x + (n - 4) * 13 * (0.6 + fallen * 0.7), y + (32 + n * 17 % 23) * size + fallen * 34, (0.7 + n * 5 % 4 * 0.6) * (1.1 - fallen * 0.7)));
		}
		// The cap sails off, and comes down on the arrow just as that is lifted.
		const off = part(HANG - 0.06, HIT + 0.28, since);
		const swing = sin(off * 11) * (1 - off);
		const peg = (tip.top + (arrow.classList.contains('same') ? tip.height * 0.22 : 0) - top) / 2 - 2;
		if (!off) bathingCap(x, size < 0.3 ? y - 30 * size : y, size, 0);
		else if (off < 1) bathingCap(goal[0] + swing * 34 * min(1, off * 5), mix(goal[1], peg, ease(off)) - sin(min(1, off * 1.6) * PI) * 26, mix(size, 0.24, ease(off)), 0.5 * swing);
		if (since > HIT) drawCrown(...start, since - HIT);
		drawDrops(round((scene.left - left) / 2), round((scene.top - top) / 2));
		// Two drops stay on the new number, until they get too heavy.
		if (scene.arrived && since > scene.arrived + 0.24) [[0, 0.62, 0.82], [-1, 1.04, 0.42]].forEach(([at, across, down], n) => {
			const box = [...scene.copies[0].children].at(at).getBoundingClientRect();
			const [slide, pen] = [max(0, since - DRY + 0.44 - n * 0.12), spot(box.left + box.width * across, box.top + box.height * down)];
			if (slide < 0.26) fill(curve([[0, -3.6], [1.9, 0], [1.5, 1.7], [0, 2.4], [-1.5, 1.7], [-1.9, 0]]).map(([u, v]) => [round(pen[0]) + u, round(pen[1] + slide * slide * 240) + v]), C.spray);
		});
		close();
		if (off === 1 && !scene.cap) hangCap();
	}
	// The hole that Magikarp leaves, seen from above, and the water that jumps up around it: long tongues between the seven, short ones before them
	function drawCrown(x, y, since) {
		const frame = floor(since / 0.06);
		if (!CROWN_SIZES[frame]) return;
		const [hole, rim, long] = CROWN_SIZES[frame];
		const lean = (n) => (n + 0.25 * sin(n * 4.7)) / 14 * TAU - TAU / 4;
		const crown = curve(list(14, (n) => n).flatMap((n) => {
			const [tall, wide] = n % 2 ? [(frame < 4 ? long : long - 4) * (1 + 0.2 * sin(n * 2.6)), frame < 5 ? 2.4 : 1.7] : [long * 0.28, 1.6];
			// The valley, and then a neck, a thicker end and a neck. `aside` is in pixels.
			return [[-0.5, 0, 0], [0, 0.42, -wide * 0.8], [0, 0.82, -wide], [0, 1, 0], [0, 0.82, wide], [0, 0.42, wide * 0.8]].map(([turn, up, aside]) => {
				const [angle, r] = [lean(n) + turn / 14 * TAU, rim + tall * up];
				return [x + cos(angle) * r - sin(angle) * aside, y + sin(angle) * r + cos(angle) * aside];
			});
		}), 3);
		fill(crown.map(([u, v]) => [u + 2, v + 4]), C.soft[1]);
		fill(crown, C.spray, 2, 1);
		// Their ends come off.
		if (frame > 3) list(7, (n) => around(lean(n * 2 + 1), rim + long + frame * 2.4 - 9, x)).forEach((tip) => bead(tip.x, y + tip.y, 2.6 - frame * 0.2));
		fill(oval(x, y, rim, rim, 28), [0, C.spray[2], C.spray[1], C.spray[3]], 2, 1);
		// The light falls on the far wall of the hole.
		[[hole + 1, 0], [hole - 0.5, 0.7], [hole * 0.6, 1.1]].forEach(([size, off], n) => fill(oval(x - off, y - off, size), C.hole[n]));
	}

	// The wave of the dive runs over the edge of the pool, under the arrow and through the installed panel, and leaves the new number there.
	function drawWave(since) {
		const { left, top, sway, wave } = scene;
		const [pair, there] = [arrow.parentElement, installed].map((element) => element.getBoundingClientRect());
		const [x0, y0, x1, y1] = [there.left + 2 - left, there.top + 2 - top, there.right - 2 - left, there.bottom - 2 - top].map((n) => round(n / 2));
		const [stacked, band] = [y1 < 0, 110];  // Long enough to hide a whole line while it changes
		const far = (x, y) => {  // How far the wave has to go to get there. Its middle is ahead.
			const [u, v] = [x - pool.x, y - pool.y];
			return hypot(u, v) + (stacked ? 0 : 18 * (v / pool.y) ** 2);
		};
		const front = (far(x0, y0) + band + 6) * (1 - (1 - part(HIT + 0.05, HIT + 0.9, since)) ** 1.5);
		const [across, down] = [pool.w - x0, max(pool.h, y1) - min(0, y0)];
		Object.assign(wave.canvas.style, { left: `${left + 2 * x0 - pair.left}px`, top: `${top + 2 * min(0, y0) - pair.top}px` });
		open(wave, across, down);
		for (let row = 0; row < down; row += 1) for (let column = 0; column < across; column += 1) {
			const [x, y] = [column + x0, row + min(0, y0)];
			const [inPool, inPanel] = [x >= 0 && y >= 0, x <= x1 && y >= y0 && y < y1];
			const [along, way, fine] = [stacked ? x : y, far(x, y), grain(x, y)];
			const d = front - way + 3.4 * abs(sin(along * 0.2 + 1)) + 1.4 * sin(along * 0.63 - front * 0.06);
			if (d < -1.2 || d > (inPool ? 14 : band) || (inPool && hypot(x - pool.x, y - pool.y) < 32)) continue;
			// Between the panels nothing holds the water in, so it has an edge of its own.
			const bank = inPool || inPanel ? 9 : min(along, (stacked ? pool.w : pool.h) - 1 - along) - 2 - 1.6 * sin((stacked ? y : x) * 0.5 + front * 0.1);
			const tail = (inPool ? 14 : band) - d;
			if (bank < 0 || tail / (inPool ? 5 : inPanel ? 22 : 12) < fine) continue;
			const lace = sin(along * 0.8 + d * 1.1) + sin(along * 0.31 - d * 0.7);
			// The foam at its head, its lit face, its shaded back, and the water that follows
			let color = isLit((x - pool.x) / 1.25, (y - pool.y) / 1.25, sway) ? C.net : tail < 28 && tail > 12 && lace > 1.1 ? C.white : C.wet[0];
			if (d < 6) color = d < 2.2 || lace > 0.5 ? C.white : C.spray[2];
			else if (d < 11) color = C.thin[(d - 6) / 5 > fine ? 1 : 0];
			else if (d < 17) color = (d - 11) / 6 > fine ? C.wall : C.thin[1];
			else if ((d - 17) / 7 < fine) color = C.wall;
			if (bank < 1.6 && tail > 14) color = C.white;
			wave.pixels[row * across + column] = d < 0 ? C.spray[0] : color;
		}
		close();
		// The arrow and the cap ride over it. The text changes while it is under water.
		const reached = (element) => {
			const box = element.getBoundingClientRect();
			return front > 5 + far((box.left - left) / 2, (box.top + box.height / 2 - top) / 2);
		};
		if (!scene.rode && scene.cap && reached(arrow)) {
			scene.rode = true;
			[arrow, scene.cap.canvas].forEach((element, late) => move(element, [0, -4, -6, -6, -4, -2, 0, 1, 0], 420, late * 40));
		}
		if (!scene.arrived && reached(scene.copies[0])) arrive(since);
	}

	// ---------- Around it ----------
	const move = (element, steps, duration, delay) => scene.moves.push(element.animate(steps.map((y) => ({ translate: `0 ${y}px` })), { duration, delay, easing: 'steps(1)' }));
	function ladder() {
		open(scene.ladder = add('ladder', offer), 26, 24);
		const rail = stroke([...curve([[-9, 7], [-9, 3], [-6.5, 1], [-4, 3], [-4, 8]], 6).slice(0, 24), [-4, 15]], 1, 1);
		[1, -1].forEach((sign) => fill(rail.map(([x, y]) => [13 + sign * x, y]), C.steel));
		close();
	}
	function hangCap() {
		open(scene.cap = add('cap', arrow.parentElement), 18, 14);
		bathingCap(9, 9, 0, 0);
		close();
	}
	// The page has the new number at once. Copies of the old lines stay until the wave is there.
	const hold = () => [version, from].map((real) => {
		const copy = Object.assign(document.createElement('p'), { className: `${real.className} ballet-copy`, ariaHidden: 'true' });
		copy.append(...real.cloneNode(true).childNodes);
		real.classList.add('ballet-held');
		real.after(copy);
		return copy;
	});
	// The digits come up out of the water one after the other.
	function arrive(since) {
		scene.arrived = since;
		scene.copies[1].remove();
		from.classList.remove('ballet-held');
		scene.copies[0].replaceChildren(...[...scene.name].map((letter) => Object.assign(document.createElement('span'), { textContent: letter })));
		[...scene.copies[0].children].forEach((letter, at) => move(letter, [0, -4, -8, -8, -4, 0, 2, 0], 480, 80 + at * 45));
	}

	// The new number is there, and the panels are dry again.
	function dry() {
		scene.moves.forEach((one) => one.cancel());
		scene.copies.forEach((copy) => copy.remove());
		[version, from].forEach((real) => real.classList.remove('ballet-held'));
		['wave', 'show'].forEach((name) => scene[name]?.canvas.remove());
		Object.assign(scene, { moves: [], copies: [], wave: null, show: null });
	}
	function stop() {
		clearInterval(scene.clock);
		scene.watch?.forEach((watch) => watch.disconnect());
		dry();
		offer.classList.remove('ballet-pool', 'ballet-rest', 'ballet-guest');
		words.forEach((word) => word.classList.remove('ballet-ink'));
		link.style.translate = '';
		['floor', 'water', 'ladder', 'cap'].forEach((name) => scene[name]?.canvas.remove());
		scene = { moves: [], copies: [], phase: scene.phase, name: scene.name, guest: scene.guest };
	}
	// Nothing moves any more. Whoever comes back later finds no pool.
	function settle() {
		const done = scene.phase === 'done';
		if (!scene.fish) {
			stop();
			return done ? hangCap() : ladder();
		}
		clearInterval(scene.clock);
		scene.clock = null;
		dry();
		if (done && !scene.cap) hangCap();
		const again = () => { mixColors(); float(); };
		again();
		scene.watch = [new ResizeObserver(again), new MutationObserver(again)];
		scene.watch[0].observe(offer);
		scene.watch[1].observe(document.documentElement, { attributeFilter: ['data-theme'] });
	}
	// The picture at rest
	function float() {
		const failed = scene.phase !== 'done';
		Object.assign(scene, { act: failed ? 8 : 7, end: scene.time - END, dim: 1, ripples: [], drops: [] });
		draw(0);
		lie();
		scene.fish.forEach((s, i) => Object.assign(s, scene.berths[i], { gone: failed && i, cap: failed, rest: 1, roll: 0, shut: Number(!failed), long: 1, wide: 1, bend: 0, deep: 0, high: 0, wait: 0 }));
		draw(0);
	}
	// The panel belongs to its words again, and the pool to those who float there.
	function lie() {
		offer.classList.remove('ballet-pool');
		offer.classList.add('ballet-rest');
		words.forEach((word) => word.classList.remove('ballet-ink'));
		scene.berths = moor();
	}

	function draw(dt) {
		const box = offer.getBoundingClientRect();
		const [left, top] = [round(box.left) + 2, round(box.top) + 2];
		const [wide, tall] = [round(box.right) - 2 - left, round(box.bottom) - 2 - top];
		const [w, h] = [Math.ceil(wide / 2), Math.ceil(tall / 2)];
		if (pool.w !== w || pool.h !== h) {
			const picker = offer === releases ? value.parentElement.getBoundingClientRect() : { left: box.right, right: 0 };
			pool = { x: w - 50, y: floor(h / 2), w, h, reach: w + 10, box: [picker.left - left, picker.top - top, picker.right - left - 2, picker.bottom - top - 2].map((n) => round(n / 2)) };
			if (offer === releases) link.style.translate = `${date.offsetLeft + date.offsetWidth + 14 - link.offsetLeft}px 0`;  // It makes room and floats over to the date.
		}
		scene.time += dt;
		// A figure stays for a moment, however fast the install is.
		const act = scene.end ? scene.act : FIGURES.findLastIndex((percent) => scene.done >= percent);
		if (act !== scene.act && scene.time - scene.began > 0.7) Object.assign(scene, { act, began: scene.time });
		Object.assign(scene, { left, top });
		const since = scene.time - (scene.end || scene.began);
		// After the bow the lights go down, before another try they go on again.
		scene.dim = max(0, min(1, scene.dim + (scene.act > 6 && since > (scene.act === 8 ? 1 : BOW) ? dt / 1.3 : -dt * 2)));
		if (dt || !scene.berths) swim(dt, scene.act, since);
		const dim = round(scene.dim * 8) / 8;
		// The pool has the corners of the panel.
		const steps = [[0, 8], [4, 8], [4, 4], [8, 4], [8, 0]];
		const corners = [...steps, ...[...steps].reverse().map(([x, y]) => [wide - x, y]), ...steps.map(([x, y]) => [wide - x, tall - y]), ...[...steps].reverse().map(([x, y]) => [x, tall - y])];
		const clipPath = `polygon(${corners.map((spot) => `${spot.join('px ')}px`)})`;
		[[scene.floor, drawFloor, C.bleach ? 0.6 : 0.78], [scene.water, drawPool, 0.16]].forEach(([page, paint, dark]) => {
			Object.assign(page.canvas.style, { left: `${left - box.left}px`, top: `${top - box.top}px`, clipPath });
			open(page, w, h);
			paint(since);
			close(dim * dark);
		});
		return since;
	}
	function tick() {
		const now = performance.now();
		if (C.theme !== document.documentElement.dataset.theme) mixColors();
		const since = draw(min(0.1, (now - scene.last) / 1000));
		const { act, fish, splashes, berths } = scene;
		scene.last = now;
		offer.classList.toggle('ballet-pool', !berths);
		if (!berths) dye();
		if (act < 7) return;
		if (since > (act === 8 ? 5 : END)) return settle();
		if (!berths && since > (act === 8 ? 1.8 : CALM)) lie();
		if (act === 8) {
			fish.filter((s) => !s.gone && s.y < -pool.y - 12).forEach((s) => { s.gone = true; splash(s.x, 3 - pool.y, 5, 0.7); });
			return;
		}
		const bow = sin(part(BOW, BOW + 0.28, since) * PI);
		fish.forEach((s, i) => {
			const [wet, risen] = [since - HIT, i ? 1 : part(HIT + 0.3, HIT + 0.5, since)];
			Object.assign(s, { x: s.x * (1 - 0.18 * bow), y: s.y * (1 - 0.18 * bow), long: s.long * (1 - 0.5 * bow), shut: max(bow, s.rest, i && wet > 0 && wet < 0.4) });
			Object.assign(s, { gone: !i && since > SNAP && !risen, cap: since < SNAP, deep: 1 - risen, high: i && wet > 0 ? 0.3 * abs(sin(min(PI * 2, wet * 13))) * Math.exp(-wet * 4) : 0 });
		});
		if (splashes < 2 && since > (splashes ? HIT : SNAP)) {
			splash(0, 0, 12 + splashes * 8, 1.2 + splashes * 1.2);
			scene.splashes += 1;
		}
		if (since > DRY) return scene.show && dry();
		if (since > HIT) drawWave(since);
		if (since > SNAP) drawShow(since);
	}
	// What lies on tiles has the color of a mosaic.
	const dye = () => words.forEach((word) => {
		const box = word.getBoundingClientRect();
		word.classList.toggle('ballet-ink', scene.tiles - 13 > hypot((box.left + box.width / 2 - scene.left) / 2 - pool.x, (box.top + box.height / 2 - scene.top) / 2 - pool.y));
	});

	function begin(jump) {
		const full = Boolean(scene.berths);  // The pool is still there, so only the lights go on again.
		const { translate } = link.style;
		stop();
		if (full) link.style.translate = translate;
		pool = {};
		const fish = LATE.map((_, i) => {
			const { x: c, y: d } = around(i * 2.4, 1);
			const [x, y] = [26 * c + (i % 3 - 1) * 10, 17 * d];
			return { x, y, home: [x, y], edge: [x + 45 * c, y + 48 * d], turn: i * 2.4 + 3, aim: i, air: jump, wait: jump * (0.75 + i * 37 % 8 * 0.02), size: 1, high: 0, deep: 0, roll: 0, hurt: 0, shut: 0, rest: 0, cap: true };
		});
		ladder();
		Object.assign(scene, { fish, floor: add('floor', offer), water: add('water', offer), ripples: [], drops: [], splashes: 0, tide: 0 });
		Object.assign(scene, { time: jump && !full ? 0 : 5, dim: Number(full && !calm.matches), began: -1, act: 0, sway: 0, last: performance.now() });
		offer.querySelector('.side-frame').after(scene.floor.canvas);
		offer.classList.toggle('ballet-guest', scene.guest);
		if (!calm.matches) scene.clock = setInterval(tick, 50);
	}

	function update({ view, section, phase, percent, offer: { name } }) {
		const fresh = !scene;
		if (view !== 'stable') {
			if (!fresh) stop();
			scene = null;
			return;
		}
		const early = section === 'pre-release';
		if (early) name = 'Pre-release';  // This is what the page will say.
		if (fresh) [offer, words] = early ? [branch[0].closest('.side'), branch] : [releases, [title, badge, value, date, link]];
		scene ||= { moves: [], copies: [], guest: (section || 'stable') !== 'stable' };
		const changed = scene.phase !== phase;
		Object.assign(scene, { phase, name });
		mixColors();
		if (phase === 'installing') {
			if (changed) begin(fresh || calm.matches ? 0 : 1);
			scene.done = percent || 0;
			if (calm.matches && (changed || scene.act !== FIGURES.findLastIndex((least) => scene.done >= least))) {
				// A still picture for every figure
				scene.began = -1;
				draw(0);
				list(60, () => swim(0.05, scene.act, 6));
				Object.assign(scene, { ripples: [], drops: [] });
				draw(0);
				offer.classList.add('ballet-pool');
				dye();
			}
		} else if (changed && ['done', 'failed'].includes(phase)) {
			if (!scene.clock) return settle();
			scene.fish.forEach((s) => Object.assign(s, { wait: 0, air: 0, high: 0 }));
			Object.assign(scene, { end: scene.time, act: phase === 'done' ? 7 : 8 });
			if (phase !== 'done') return;
			Object.assign(scene, { show: add('show', document.body), wave: add('wave', arrow.parentElement), copies: hold() });
			arrow.before(scene.wave.canvas);
		} else if (changed) {
			stop();
			if (phase !== 'same') ladder();
		}
	}

	// Between two tabs the page still tells the old one's state for a moment, so only the last counts. Leaving
	// happens at once: the stylesheet is off by now, and without it the canvases would push the page down.
	let latest = null;
	window.updateAnimations['stable-ballet'] = (state) => {
		const waiting = latest;
		latest = state.view === 'stable' ? state : null;
		if (!latest) update(state);
		else if (!waiting) queueMicrotask(() => {
			if (latest) update(latest);
			latest = null;
		});
	};
})();
