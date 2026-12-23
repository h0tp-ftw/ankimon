/* Developer: the To install panel is a sheet of origami paper, purple underneath like
   the Toxic Orb. Kartana, itself made of paper, folds it into a crane. Every fold is a real one:
   what is beyond the crease is mirrored over it. An install makes 16 of the 17 folds. The last
   one it makes when all is done, on a small crane, which stays on the edge of the panel. */
(() => {
	const FOLDS = 16;
	const CELL = 2;  // A pixel of the paper, in px
	const { round, floor, min, max, abs, sin, cos, sqrt, PI } = Math;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [popup, main, scroller] = ['#update-modal', '.main-content', '.content-scroll'].map((name) => document.querySelector(name));
	const hash = (n) => abs(sin(n * 91.7) * 4375.85) % 1;  // Looks random but stays the same
	const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
	const add = (a, b) => a.map((v, i) => v + b[i]);
	const plain = () => document.body.classList.contains('ankimon-sprites-hidden');  // Then the paper folds itself.
	const wave = (list, t) => list[t % list.length];
	const box = (x, y, w, h) => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
	let [s, ctx, unit] = [null, null, CELL];  // The scene, its canvas and the size of a pixel on it

	// ---------- Folding ----------
	// The crease is halfway between the point `from` and where it is laid, `to`.
	const crease = ({ from, to }) => ({ at: mix(from, to, 0.5), n: from.map((v, i) => (v - to[i]) / Math.hypot(from[0] - to[0], from[1] - to[1])) });
	const beyond = (p, { at, n }) => (p[0] - at[0]) * n[0] + (p[1] - at[1]) * n[1];
	const swing = (p, line, turn = -1) => add(p, line.n.map((v) => -v * beyond(p, line) * (1 - turn)));  // turn: 1 is flat, -1 folded over
	const cut = (points, line, side) => points.flatMap((p, i) => {
		const q = points[(i + 1) % points.length];
		const [a, b] = [p, q].map((point) => side * beyond(point, line));
		return [...(a >= 0 ? [p] : []), ...(a * b < 0 ? [mix(p, q, a / (a - b))] : [])];
	});
	// Folds the layers that belong to `part`, or all. `found` gets the creases: as the paper lies, and on the flat sheet.
	function fold(layers, step, turn = -1, found = []) {
		const line = crease(step);
		const [rest, flap] = [[], []];
		layers.forEach((layer) => {
			const goes = step.part && layer.part !== step.part ? [] : cut(layer.points, line, 1);
			const stays = goes.length ? cut(layer.points, line, -1) : layer.points;
			if (stays.length > 2) rest.push({ ...layer, points: stays });
			if (goes.length < 3) return;
			const ends = goes.filter((p) => abs(beyond(p, line)) < 0.01);
			if (ends.length > 1) found.push([ends, ends.map(layer.sheet)]);
			flap.push({ points: goes.map((p) => swing(p, line, turn)), part: layer.part + (step.part ? 0.5 : 0), back: layer.back !== turn < 0,
				tone: layer.tone + (turn < 0 && !step.part ? line.n[0] * 0.1 + line.n[1] * 0.16 : 0), sheet: (p) => layer.sheet(swing(p, line)) });
		});
		if (turn < 0 && !step.part) flap.reverse();  // A wing keeps its ridge in front.
		return [...rest, ...flap].sort((a, b) => a.part - b.part);
	}

	// All folds of a panel of w by h: an envelope, a small square, a crane.
	function plan(w, h) {
		const [x, y, d] = [w / 2, h / 2, min(27, h * 0.28)];
		const steps = [  // The corner with the badge is folded after the other three.
			[[w, h], [w - y, y]], [[0, h], [y, y]], [[0, 0], [y, y]], [[w, 0], [w - y, y]], [[0, y], [w * 2 / 3, y]], [[w, y], [w / 3, y]],
			[[x, h], [x, h / 3]], [[x, 0], [x, h * 2 / 3]], [[w * 2 / 3, y], [w / 3, y]], null,  // Opened, turned and pressed flat again
			[[-d, 0], [0, -0.414 * d]], [[d, 0], [0, -0.414 * d]], [[0, d], [0.75 * d, -1.4 * d], 1], [[0, d], [-1.25 * d, -0.95 * d], 2],
			[[0, d], [1.35 * d, -0.7 * d], 3], [[0, d], [-0.1 * d, -1.6 * d], 4], [[-1.25 * d, -0.95 * d], [-1.31 * d, -0.45 * d], 2.5],  // The head comes last.
		].map((step) => step && { from: step[0], to: step[1], part: step[2] });
		// Far wing, neck, tail and near wing. Each of them is a quarter of the sheet.
		const bird = [[-d, d, 1, 1, -0.26], [-d, 0, 1, -1, -0.04], [0, d, -1, 1, -0.12], [-d, d, -1, -1, 0.06]].map(([left, right, sx, sy, tone], i) => (
			{ points: [[0, -d], [right, 0], [0, d], [left, 0]], tone, part: i + 1, sheet: ([px, py]) => [x + sx * (py + d - px) / d / 2 * x, y + sy * (py + d + px) / d / 2 * y] }));
		const states = [[{ points: box(0, 0, w, h), back: false, tone: 0, part: 0, sheet: (p) => p }]];
		const creases = steps.map((step, k) => {
			const found = [];
			states.push(step ? fold(states[k], step, -1, found) : bird);
			if (step) step.ends = found.flatMap(([ends]) => ends);
			return found.map(([, ends]) => ends);
		});
		return { w, h, d, steps, states, creases };
	}

	// ---------- Drawing, in whole pixels ----------
	const ink = (name) => s.colors.getPropertyValue(`--${name}`);
	const paint = (color, alpha = 1) => Object.assign(ctx, { fillStyle: color, globalAlpha: alpha });
	const dot = (x, y, w = 1, h = 1) => ctx.fillRect(round(x) * unit, round(y) * unit, w * unit, h * unit);
	function rows(points) {
		const [top, bottom] = [min, max].map((most) => floor(most(...points.map((p) => p[1]))));
		return [...Array(bottom - top + 1).keys()].map((row) => {
			const y = top + row + 0.5;
			const ends = points.flatMap((p, i) => {
				const q = points.at(i - 1);
				return p[1] > y === q[1] > y ? [] : [round(p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]))];
			});
			return [min(...ends), y - 0.5, max(...ends) - min(...ends)];
		}).filter((row) => row[2] > 0);
	}
	// tone: above 0 is lighter, under 0 darker. edge: how dark the pixels at the edge are.
	function shape(points, color, tone = 0, edge = 0.45) {
		const all = rows(points);
		[[color, color ? 1 : 0], [tone > 0 ? 'white' : 'black', abs(tone)]].forEach(([style, alpha]) => {
			paint(style, alpha);
			if (alpha) all.forEach(([x, y, w]) => dot(x, y, w));
		});
		paint('black', edge);
		if (edge) all.forEach(([x, y, w], i) => {
			const near = [all[i - 1], all[i + 1]].map((row) => row || [1e9, 0, -2e9]);
			const from = min(x + w, max(x + 1, ...near.map((row) => row[0])));
			const to = max(from, min(x + w - 1, ...near.map((row) => row[0] + row[2])));
			dot(x, y, from - x);
			dot(to, y, x + w - to);
		});
	}
	function line([a, b], color = 'black', alpha = 1, dash = 0) {
		const long = max(1, round(max(abs(b[0] - a[0]), abs(b[1] - a[1]))));
		paint(color, alpha);
		for (let i = 0; i <= long; i += 1) if (!dash || i % (2 * dash) < dash) dot(...mix(a, b, i / long).map((v) => floor(v + 0.001)));
	}

	// A crumpled sheet: a net of triangles between a ball (open is 0) and the flat panel (1).
	function crumple(open, [cx, cy], radius, [x, y, w, h], spin = 0, strength = 1) {
		const point = (i, j) => {
			const [u, v] = [i / 4 - 1, j / 2.5 - 1].map((at, n) => at + (i % 8 && j % 5 ? (hash(i * 7 + j * 31 + n) - 0.5) * 0.3 : 0));
			const [bx, by] = [u * sqrt(1 - v * v / 2), v * sqrt(1 - u * u / 2)].map((at) => at * radius * (0.9 + 0.2 * hash(i * 5 + j * 3)));
			return mix([cx + bx * cos(spin) - by * sin(spin), cy + bx * sin(spin) + by * cos(spin)], [x + w * (u + 1) / 2, y + h * (v + 1) / 2], open);
		};
		for (let n = 0; n < 80; n += 1) {
			const [i, j] = [floor(n / 2) % 8, floor(n / 16)];
			shape([n % 2 ? point(i + 1, j + 1) : point(i, j), point(i + 1, j), point(i, j + 1)], open < 1 && ink(hash(n + 5) > 0.05 + open * 0.85 ? 'type-poison' : 'bg-card'),
				(hash(n) - 0.6) * strength * (open < 1 ? 0.7 - open * 0.4 : 0.2), 0);
		}
	}
	const creases = (folds, [x, y, w, h], strength) => s.plan.creases.slice(0, folds).flat().forEach((ends) => {
		const at = ends.map((p) => [x + 1 + p[0] * (w - 3) / s.plan.w, y + 1 + p[1] * (h - 3) / s.plan.h]);
		line(at, 'black', 0.25 * strength);
		line(at.map((p) => add(p, [0, 1])), 'white', 0.12 * strength);
	});

	// The small crane, which sits on the upper edge of the panel, after so many folds
	function crane(folds = FOLDS + 1) {
		const { states, steps, d } = s.plan;
		const k = floor(folds);
		const layers = folds % 1 ? fold(states[k], steps[k], cos(PI * (folds % 1))) : states[k];
		const low = max(...layers.flatMap(({ points }) => points.map((p) => p[1])));
		layers.forEach(({ points, tone }) => shape(points.map(([x, y]) => [s.nest + x * 17 / d, 2 + (y - low) * 17 / d]), ink('type-poison'), tone, 0.6));
	}

	// The picture is 57 by 60 pixels. Its rows move to lean over, its left blade moves by columns.
	function kartana([x, y], lean = 0, arm = 0, thin = 1) {
		if (plain() || !s.picture.naturalWidth || thin <= 0) return;
		const put = (sx, sy, w, h, dx, dy) => ctx.drawImage(s.picture, 18 + sx, 18 + sy, w, h,
			(round(x + 28 + (sx - 28) * thin) + round(dx)) * unit, (round(y) - 60 + sy + round(dy)) * unit, max(1, round(w * thin)) * unit, h * unit);
		paint('black');
		for (let row = 0; row < 60; row += 1) put(row > 23 && row < 34 ? 18 : 0, row, row > 23 && row < 34 ? 39 : 57, 1, lean * (1 - row / 60), 0);
		for (let column = 0; column < 18; column += 1) put(column, 24, 1, 10, lean * 0.55, arm * (1 - column / 18));
	}
	// The instructions hang on Kartana's right blade, upside down (turn 0.5). Later it folds them in half.
	function instructions([x, y], turn, sway = 0, half = false) {
		if (plain() || !s.picture.naturalWidth) return;
		const [c, n] = [cos(turn * 2 * PI), sin(turn * 2 * PI)];
		const place = (points) => points.map(([px, py]) => [x + 72 + px * c - py * n + sway * (py * c + 37) / 37, y - 23 + px * n + py * c]);
		shape(place(box(-29, -37, 58, half ? 37 : 74)), 'white', 0, 0.6);
		[box(-29, -37, 29, 37), box(0, 0, 29, 37)].slice(0, half ? 1 : 2).forEach((part) => shape(place(part), null, -0.08, 0.2));
		s.plan.states[FOLDS + 1].forEach(({ points, tone }) => shape(place(points.map((p) => [p[0] * 19 / s.plan.d, p[1] * 19 / s.plan.d - 5])), ink('type-poison'), tone, 0.6));
		if (!half) [14, 20, 6].forEach((to, i) => line(place([[-22, 20 + i * 5], [to, 20 + i * 5]]), 'black', 0.6));
	}
	// Its time is up when the install is complete.
	function clock(passed, ring = 0) {
		const [x, y] = add(s.wall, [ring, 0]);
		const round16 = (r) => [...Array(16).keys()].map((i) => [x + r * cos((i + 0.5) * PI / 8), y + r * sin((i + 0.5) * PI / 8)]);
		[box(x - 7, y - 9, 5, 3), box(x + 2, y - 9, 5, 3), box(x - 6, y + 7, 2, 2), box(x + 4, y + 7, 2, 2), round16(8)].forEach((part) => shape(part, ink('type-fighting'), 0, 0));
		shape(round16(6), 'white', 0, 0);
		[[passed, 4.5], [(11 + passed) / 12, 3]].forEach(([turn, long]) => line([[x - 0.5, y - 0.5], [x - 0.5 + long * sin(turn * 2 * PI), y - 0.5 - long * cos(turn * 2 * PI)]]));
	}
	// It lies along the next crease, which is drawn in dashes.
	function ruler(step, by, drop) {
		const { at, n } = crease(step);
		const reach = step.ends.map((p) => (p[1] - at[1]) * n[0] - (p[0] - at[0]) * n[1]);
		const [from, to] = [min(...reach) - 5, max(...reach) + 5];
		const point = (t, out, down = drop) => add(add(at, by), [n[0] * out - n[1] * t, n[1] * out + n[0] * t + down]);
		line([point(from + 5, 0, 0), point(to - 5, 0, 0)], ink('text-bright'), 1, 3);
		shape([point(from, 2), point(to, 2), point(to, 9), point(from, 9)], ink('type-steel'));
		for (let i = 0; from + 4 * i < to - 4; i += 1) line([point(from + 3 + 4 * i, 2.5), point(from + 3 + 4 * i, i % 5 ? 4.5 : 6.5)], 'black', 0.7);
	}

	// The page's cursor and focus can be in the panel while that is folded away. Then this one points
	// at the paper, or waits where the row will be back.
	function cursor(layers = [], by = [0, 0]) {
		const row = s.offer.querySelector('.current, :focus-visible');
		if (!row) return;
		const [xs, ys] = [0, 1].map((i) => layers.flatMap(({ points }) => points.map((p) => p[i] + by[i])));
		const [at, panel] = [row, s.offer].map((element) => element.getBoundingClientRect());
		const [x, y] = xs.length ? [max(-5, min(...xs) - 5), (min(...ys) + max(...ys)) / 2] : [1, (at.top + at.height / 2 - panel.top) / CELL];
		[['bg-dark', -1, [8, 8, 6, 4, 2]], ['cursor', 0, [6, 4, 2]]].forEach(([color, left, columns]) => {  // An edge keeps it clear of the paper.
			paint(ink(color));
			columns.forEach((high, i) => dot(x + left + i, y - high / 2, 1, high));
		});
	}

	// ---------- The scene ----------
	const small = (draws) => { unit = s.size; draws(); unit = CELL; };
	// The paper gets its place on the desk once it is small.
	const lies = (k, { w, h, d } = s.plan) => (k < 8 ? [0, 0] : add(s.desk, k > 15 ? [0, d / 2] : k > 9 ? [0, 0] : [k === 8 ? -w / 2 : -w * 5 / 12, -h / 2]));
	// The paper after so many folds. After 4.5, the fifth is half done.
	function sheet(folds, drop = 0) {
		const { steps, states, w, h, d } = s.plan;
		const [k, part] = [floor(folds), folds % 1];
		const by = mix(lies(k), part && steps[k] ? lies(k + 1) : lies(k), part).map(round);
		const opened = box(-1, -1, 2, 2).map(([x, y], i) => add([w * 5 / 12, h / 2], mix([x * w / 12, y * h / 6], [[0, -d], [d, 0], [0, d], [-d, 0]][i], part)));
		const layers = !part ? states[k] : steps[k] ? fold(states[k], steps[k], cos(PI * part)) : [{ points: opened, back: true, tone: 0 }];
		// Until the paper leaves its place, the bottom layer is the panel itself: what is left of it.
		s.offer.style.clipPath = folds > 7 ? 'inset(50%)' : `path("${rows(layers[0].points).map(([x, y, w2]) => `M${x * CELL} ${y * CELL}h${w2 * CELL}v${CELL}h${-w2 * CELL}z`).join('')}")`;
		layers.slice(folds > 7 ? 0 : 1).forEach((layer) => shape(layer.points.map((p) => add(p, by)), ink(layer.part || layer.back ? 'type-poison' : 'bg-card'), layer.tone));
		if (!part && steps[k]) ruler(steps[k], by, drop);
		if (folds > 2) cursor(layers, by);  // The third fold takes the row with it.
	}
	// Kartana starts on the edge of the panel, and hops down when that is folded.
	const feet = (move = min(1, max(0, s.folds - 7))) => add(mix(s.perch, s.floor, move), [0, -14 * sin(move * PI)]);
	// Where the panels stack, the sheet is held up so that the badge under it can be read.
	const hang = ([x, y]) => [x, min(s.size === 1 ? y - 15 : y, s.floor[1] - 15)];

	const acts = {
		// A corner of the sheet is folded. After an install, that sheet is your panel.
		rest() {
			if (s.phase === 'failed') small(() => { instructions(hang(s.perch), 0, 0, true); kartana(s.perch); });
			if (!['idle', 'done'].includes(s.phase)) return;
			const [x, y, w, h] = s.phase === 'done' ? s.own : [0, 0, s.plan.w, s.plan.h];
			const [back, right, corner, left] = box(x + w - 9, y + h - 9, 9, 9);
			shape([left, right, corner], ink('bg-dark'), 0, 0);
			shape([left, right, back], ink('type-poison'));
			if (s.phase === 'done') small(crane);
		},

		work(t) {
			const [busy, part] = [s.folds < s.goal, s.folds % 1];
			sheet(s.folds);
			small(() => {
				clock(s.percent / 100);
				instructions(hang(feet()), 0.5, busy ? 0 : wave([0, 1, 0, -1], t));
				kartana(feet(), busy ? -5 : wave([-3, -3, 2, 2], t), part ? 8 - part * 20 : wave([0, 3, 0, 0], t), min(1, s.shown / 4));
			});
		},

		// The alarm goes off: one fold is missing, but there is no more time for elegance.
		show(t) {
			const [[x, y, w, h], zoom, desk] = [s.own, s.size / 2, lies(FOLDS)];
			const after = (from, long) => min(1, max(0, (t - from) / long));
			const arc = (a, b, u, high) => add(mix(a, b, u), [0, -4 * high * u * (1 - u)]);
			const drop = max(0, t - 9) ** 2;
			const spot = add(mix(s.floor, [desk[0] / zoom - 28, desk[1] / zoom + 34], after(12, 3)), [0, [5, 6, 7, 38, 39, 42, 43, 86, 87].includes(t) ? -5 : 0]);
			const at = arc(spot, s.perch, after(44, 7), 20);  // Up on the edge again
			const [lean, arm] = t < 5 ? [-4, 0] : t < 15 ? [0, 0] : t < 21 ? [t % 2 * 6 - 3, t % 2 * 10] : t < 24 ? [6, -12] : t < 38 ? [-6, 8] : t < 52 ? [0, 0] : t < 70 ? [4, t % 3 * 5] : t < 81 ? [t < 77 ? -4 : 5, 0] : [0, 0];
			if (t < 15) sheet(FOLDS, drop);
			else if (t < 58) s.offer.style.clipPath = t < 50 ? 'inset(50%)' : `inset(0 0 ${100 - 12.5 * (t - 50)}% 0)`;
			if (t > 14 && t < 54) cursor();
			small(() => {
				if (t < 45) clock(1, t < 14 ? t % 2 : 0);
				if (t < 20) instructions(add(hang(s.floor), [0, drop]), 0.5 + drop / 900);
				// Now there is time: all the small folds again, a pause, and the one that was missing.
				// Once that is alone, the crane nods.
				if (t > 51) crane(t < 70 ? 10 + (t - 52) / 3 : FOLDS + ([0.75, 0.5, 0.5, 0.75][t - 98] || after(77, 4)));
				kartana(at, lean, arm, 1 - after(90, 5));
				if (t > 4 && t < 12 && !plain()) [box(at[0] + 14, at[1] - 68, 3, 5), box(at[0] + 14, at[1] - 61, 3, 2)].forEach((part) => shape(part, ink('danger'), 0, 0));
			});
			const [hand, rim] = [add(desk, [2, -44 * zoom]), [x + w * 0.66, y - 9 * zoom]];
			const ball = t < 24 ? mix(desk, hand, after(20, 3)) : t < 34 ? arc(hand, rim, after(24, 10), 24)
				: t < 38 ? arc(rim, add(rim, [-16, 0]), after(34, 4), 9) : add(rim, [-20, (t - 37) * 8]);  // Off the rim, and in
			const [open, strength] = [[0.1, 0.24, 0.2, 0.42, 0.6, 0.78, 0.92][t - 43] || 1, 1 - floor(after(54, 16) * 4) / 4];
			ctx.save();
			ctx.beginPath();
			ctx.rect(-1e4, -1e4, 2e4, t > 33 && t < 41 ? 1e4 + y * CELL : 2e4);
			ctx.clip();
			if (t > 14 && t < 41) crumple(0, ball, max(9, 27 - (t - 15) * 3) * zoom, s.own, t * 1.3);
			ctx.restore();
			if (t > 42) crumple(open, [x + w / 2, y + h / 2], 9 * zoom, s.own, 0, strength);
			if (t > 49) creases(FOLDS, s.own, strength);
			const roll = (t - 49) * s.plan.h / 8;  // The next sheet rolls down.
			if (t > 49 && t < 58) [[6, 0, 0.45], [3, -0.2, 0]].forEach(([size, tone, edge]) => shape(box(-1, roll - size, s.plan.w + 2, size), ink('type-poison'), tone, edge));
			return t > 102;
		},

		// Every crease pops open again, the last one first. Perhaps the instructions help.
		undo(t) {
			const calm = t - 8 - 2 * s.goal;
			s.folds = max(0, s.goal - ([0, 0.25, 0.25, 0, 0.25, 0.5, 0.25][t] ?? max(0, t - 7) / 2));
			if (calm < 0) sheet(s.folds);
			else creases(s.goal, [0, 0, s.plan.w, s.plan.h], 1 - floor(calm / 9) / 4);
			small(() => {
				instructions(hang(feet()), 0.5 + min(8, max(0, calm - 6)) / 16, 0, calm > 28);
				kartana(feet(), calm < 4 ? -3 : calm < 14 ? 4 : calm < 20 ? -2 : calm < 28 ? 5 : 0, calm < 0 ? t % 2 * 6 : 0);
			});
			return calm > 36;
		},
	};

	function draw() {
		s.canvas.width = s.width;  // This clears it.
		ctx.imageSmoothingEnabled = false;
		ctx.translate(...s.origin);
		s.offer.style.clipPath = '';
		if (!acts[s.act](s.t)) return;
		s.act = 'rest';
		draw();
	}
	function tick() {
		clearTimeout(s.timer);
		if (s.act === 'rest') return;
		s.shown += 1;
		const ready = s.act === 'work' && s.folds >= s.goal;
		if (ready && s.phase !== 'installing') {
			if (!popup.classList.contains('hidden')) return;  // It goes on when the player closes the pop-up.
			Object.assign(s, { act: s.phase === 'done' ? 'show' : 'undo', t: 0 });
		} else if (ready || s.act !== 'work') s.t += 1;
		else s.folds += s.goal - s.folds > 1 ? 0.5 : 0.25;  // Faster when it is behind
		draw();
		s.timer = setTimeout(tick, ready && s.act === 'work' && s.shown > 3 ? 420 : 45);
	}

	// Measures the panels, from the corner of the To install panel. Where they stack, Kartana is half as large.
	function measure() {
		s.canvas.style.top = `${-scroller.scrollTop}px`;
		const [owned, offer] = [...main.querySelectorAll('.pair .side')].filter((side) => side.offsetWidth);
		const [frame, own, panel, button] = [main, owned, offer, main.querySelector('#github-link')].map((element) => element.getBoundingClientRect());
		const [left, top, w, h] = [round(panel.left), round(panel.top), round(panel.width / CELL), round(panel.height / CELL)];
		const down = top - round(frame.top) + scroller.scrollTop;  // The header gets lower in a low window.
		const key = [left, down, w, h, frame.width, offer.getAttribute('aria-labelledby')].join();
		if (s.key === key) return false;
		if (s.offer) s.offer.style.clipPath = '';  // The page can still show the other view's panel at first.
		const size = own.bottom <= top ? 1 : 2;
		const margin = max(0, w * CELL / size - 145) / 2;
		const perch = size === 1 ? [w * CELL - max(106, h + 45), 2] : [(button.left - left) / 2 - 105, 9];
		const tabs = max(...[...main.querySelectorAll('.section-tabs button')].map((tab) => tab.getBoundingClientRect().right));
		Object.assign(s, {
			key, offer, size, width: frame.width, plan: plan(w, h), origin: [left - round(frame.left), down],
			own: [own.left - left, own.top - top, own.width, own.height].map((v) => round(v / CELL)),
			desk: [round((margin + 25) * size / CELL), round(h / 2)], floor: [margin + 43, h * CELL / size],
			perch, nest: round(max(perch[0] + 72, size === 1 ? 0 : (tabs - left) / 2 + 27)), wall: size === 1 ? [w - 40, -14] : [(own.right - left) / 4, 24],
		});
		s.canvas.height = s.origin[1] + panel.height + 10;
		return true;
	}
	function resize() {
		if (!measure()) return;
		if (s.act !== 'work') s.act = 'rest';  // No ending in half a page
		draw();
	}
	function clear() {
		if (!s) return;
		clearTimeout(s.timer);
		s.watchers.forEach((watcher) => watcher.disconnect());
		scroller.removeEventListener('scroll', measure);
		s.offer.style.clipPath = '';
		s.canvas.remove();
		s = null;
	}
	function build(view) {
		const canvas = Object.assign(document.createElement('canvas'), { className: 'origami', ariaHidden: 'true' });
		main.append(canvas);
		ctx = canvas.getContext('2d');
		s = { view, canvas, colors: getComputedStyle(canvas), picture: new Image(), act: 'rest', folds: 0, goal: 0, t: 0, percent: 0, shown: 4 };
		s.picture.onload = () => s && draw();
		if (!plain()) s.picture.src = '../../user_files/sprites/front_default/798.png';
		s.watchers = [new MutationObserver(tick), new ResizeObserver(resize), new MutationObserver(() => draw())];
		s.watchers[0].observe(popup, { attributeFilter: ['class'] });
		[main, main.querySelector('.pair')].forEach((part) => s.watchers[1].observe(part));
		s.watchers[2].observe(main.querySelector('#source-type-row'), { attributeFilter: ['class'] });  // The cursor
		[document.documentElement, document.body].forEach((part) => s.watchers[2].observe(part, { attributeFilter: ['class', 'data-theme'] }));
		scroller.addEventListener('scroll', measure, { passive: true });
	}

	window.updateAnimations['developer-fold'] = ({ view, section, phase, percent }) => {
		const mine = ['source', 'current'].includes(view);
		if (!mine || s?.view !== view) clear();
		if (!mine) return;
		const before = s?.phase;
		if (!s) build(view);
		s.canvas.dataset.section = section;
		measure();
		s.phase = phase;
		if (phase === 'installing') {
			if (before !== phase) Object.assign(s, { act: 'work', folds: 0, t: 0, shown: before === 'idle' && !still.matches ? 0 : 4 });
			s.percent = percent || 0;
			s.goal = floor(s.percent * FOLDS / 100);
			if (!before || still.matches) s.folds = s.goal;
		} else if (before === 'installing' && ['done', 'failed'].includes(phase) && !still.matches) {
			if (phase === 'done') Object.assign(s, { goal: FOLDS, percent: 100 });
		} else if (phase !== before) s.act = 'rest';
		draw();
		clearTimeout(s.timer);
		if (s.act !== 'rest' && !still.matches) s.timer = setTimeout(tick, 45);
	};
})();
