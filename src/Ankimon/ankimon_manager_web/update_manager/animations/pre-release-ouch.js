// Pre-release: whoever installs it will feel it later. A Shellder bites Slowpoke's very long
// tail, and an X-ray shows how far the "ouch" is on its way to the brain. It walks as far as
// the install is and sits down whenever that waits. All of it is painted here, on a canvas:
// round parts that melt together, each with an outline and three tones.
(() => {
	'use strict';
	const TICK = 90;
	const REACH = 0.85;  // The part of the way that is done when the install is over: up to the neck
	const BITE = 9;      // Ticks until the "ouch" sets off
	const JUMP = 21;     // The tick of the ending when Slowpoke has finally felt it
	const LIFT = [0, 0.45, 0.8, 1, 1, 0.94, 0.75, 0.45, 0];
	const LAND = JUMP + LIFT.length - 1;
	const LETTERS = [[0, '###/#.#/#.#/###'], [4, '#.#/#.#/#.#/###'], [8, '##/#./#./##'], [11, '#../#../###/#.#/#.#/#.#'], [15, '#/#/#/#/./#']];
	const SMILE = '#...........#/.#.........#./..#########..';
	const COLORS = {
		pink: 'psychic 1 fire 0.35 white 0.32', tan: 'ground 1 white 0.4', purple: 'flying 1 ghost 0.4', shell: 'steel 1 flying 0.3 black 0.2',
		tongue: 'fire 1 fighting 0.45', ouch: 'psychic 1 white 0.25', bone: 'ice 1 white 0.45', ray: 'water 1 black 0.45', glass: 'water 1 black 0.86',
		steel: 'steel 1', white: 'white 1', black: 'black 1',
	};
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const narrow = matchMedia('(max-width: 760px)');
	const popup = document.getElementById('update-modal');
	const within = (low, value, high) => Math.max(low, Math.min(high, value));
	let W, H, context, picture, deep, lit, flesh, clip, tones, scene = null;

	// ---------- Paint ----------
	// Every color is mixed from the type colors: plain, in the light, in the shade, as an outline.
	function mixColors() {
		const pot = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
		const page = getComputedStyle(document.documentElement);
		const mix = (recipe) => {
			for (const [, color, alpha] of recipe.matchAll(/(\w+) ([\d.]+)/g)) {
				pot.globalAlpha = alpha;
				pot.fillStyle = page.getPropertyValue(`--type-${color}`).trim() || color;
				pot.fillRect(0, 0, 1, 1);
			}
			return [...pot.getImageData(0, 0, 1, 1).data];
		};
		tones = Object.fromEntries(Object.entries(COLORS).map(([name, recipe]) => [name, ['', ' white 0.32', ' black 0.2', ' black 0.76'].map((last) => mix(recipe + last))]));
	}
	function dot(x, y, color) {
		[x, y] = [Math.round(x), Math.round(y)];
		if (x >= clip[0] && y >= clip[1] && x < clip[2] && y < clip[3]) picture.data.set(scene.ghost ? tones.white[0] : color, (y * W + x) * 4);
	}
	const stamp = (rows, x, y, color) => rows.split('/').forEach((row, down) => [...row].forEach((cell, right) => cell === '#' && dot(x + right, y + down, color)));

	const beside = (map, at) => (at % W && map[at - 1] > 0) || (at % W < W - 1 && map[at + 1] > 0) || map[at - W] > 0 || map[at + W] > 0;

	// Ellipses [x, y, width, height] that melt into one shape
	function blob(parts, name, edge = true) {
		const [plain, light, dark, outline] = tones[name];
		deep.fill(0);
		for (const [cx, cy, rx, ry = rx] of parts) {
			for (let y = Math.max(0, Math.ceil(cy - ry)); y <= Math.min(H - 1, cy + ry); y += 1) {
				for (let x = Math.max(0, Math.ceil(cx - rx)); x <= Math.min(W - 1, cx + rx); x += 1) {
					const [nx, ny, at] = [(x - cx) / rx, (y - cy) / ry, y * W + x];
					const depth = (1 - Math.hypot(nx, ny)) * Math.min(rx, ry);
					if (depth > deep[at]) [deep[at], lit[at]] = [depth, nx * 0.6 + ny * 0.8];
				}
			}
		}
		deep.forEach((depth, at) => {
			const [x, y] = [at % W, Math.floor(at / W)];
			flesh[at] = Math.max(flesh[at], depth);
			if (depth > 0) dot(x, y, lit[at] > 0.5 ? dark : lit[at] < -0.35 && depth > 1.2 ? light : plain);
			else if (edge && beside(deep, at)) dot(x, y, outline);
		});
	}

	// A smooth line through points [x, y, width], one step for each pixel
	const line = (points) => points.slice(1).flatMap((c, n) => {
		const [a, b, d] = [points[Math.max(0, n - 1)], points[n], points[n + 2] || c];
		const length = Math.max(1, Math.round(Math.hypot(c[0] - b[0], c[1] - b[1])));
		return Array.from({ length }, (_, k) => b.map((from, i) => {
			const t = (k + 1) / length;
			return from + (c[i] - a[i]) * t / 2 + (2 * a[i] - 5 * from + 4 * c[i] - d[i]) * t * t / 2 + (3 * from - a[i] - 3 * c[i] + d[i]) * t * t * t / 2;
		}));
	});

	// ---------- Who is in it ----------
	// The tail from its tip to the body. `short` pulls it in like a spring.
	function tailOf(F, short) {
		const { left: X, flat, t, phase } = scene;
		const sway = phase === 'installing' ? Math.round(Math.sin(t / 9) * 1.4) : 0;
		const long = flat ? [[W - 27, F - 21 + sway, 6.5], [W - 48, F - 24, 8], [X + (W - X) * 0.62, F - 36 - sway, 8.5], [X + (W - X) * 0.46, F - 28, 8.5], [X + 76, F - 13 + sway, 9], [X + 62, F - 12, 9], [X + 47, F - 14, 9]]
			: [[X + 23, 17 + sway, 6.5], [X + 34, 12, 7.5], [X + 46, 15, 8.5], [X + 51 + sway, 32, 8.5], [X + 48 - sway, F / 2 - 1, 8.5], [X + 52, F - 34, 9], [X + 47, F - 14, 9]];
		const curl = [[70, -31, 5], [70, -30, 5], [70, -26, 6], [68, -20, 7], [63, -15, 8], [55, -13, 9], [47, -14, 9]];
		return line(long.map((point, n) => point.map((value, i) => value + (curl[n][i] + [X, F, 0][i] - value) * short)));
	}

	function eye(x, y, r, { shut, wide } = {}) {
		if (shut) return stamp('.###./#...#', x - 2, y, tones.pink[3]);
		blob([[x, y, r + (wide ? 1 : 0)]], 'white');
		stamp(wide ? '#' : '#/#', x, y, tones.black[0]);
	}

	// Paints shapes [color, part, part...] at a place of their own, squashed after a fall.
	const painter = (X, F, squash = 0) => (...shapes) => shapes.forEach(([name, ...parts]) => blob(parts.map(([x, y, rx, ry = rx]) => [X + x, F + y * (1 - squash), rx * (1 + squash / 2), ry * (1 - squash)]), name));
	const claws = (X, F, ...places) => places.forEach(([x, y]) => stamp('#.#.#', X + x, F + y, tones.white[0]));

	// Smiling at nothing, or for once not
	function face(X, F, { left, right, open }, smile = tones.tan[3]) {
		stamp('#...#', X + 5, F - 17, smile);
		if (open) blob([[X + 10, F - 9, 5, 4]], 'tongue');
		else stamp(SMILE, X + 4, F - 12, smile);
		eye(X + 6, F - 22, 3.4, left);
		eye(X + 19, F - 23, 3.8, right);
	}

	function slowpoke(F, tail, look, ears, breath) {
		const [X, part] = [scene.left, painter(scene.left, F)];
		blob(tail.flatMap((step, n) => [step.map((value, i) => (value + tail[Math.max(0, n - 1)][i]) / 2), step]), 'pink');
		blob(tail.slice(0, 7).map(([x, y, r]) => [x, y, r - 0.4]), 'white', false);
		part(['pink', [37, -14 - breath, 20, 13 + breath], [46, -12, 13, 11.5]], ['pink', [44, -3, 7, 3]], ['pink', [49, -9, 8, 7.5]], ['pink', [23, -4, 7, 3.5]],
			['pink', [4.5, -28 - ears, 3.5, 4]], ['pink', [25, -29 - ears, 4, 4.5]], ['pink', [15, -19 - breath, 14, 11]], ['tan', [10, -13, 11, 6.5]]);
		stamp('.##/#../.#', X + 24, F - 31 - ears, tones.pink[2]);
		face(X, F, look);
		part(['pink', [8, -3, 6, 3.4]]);
		claws(X, F, [2, -2], [16, -3], [37, -2]);
	}

	// Open towards the tail, or shut around it. `gape` opens it further and `look` moves its eyes.
	function shellder(x, y, { gape = 0, look = [1, 0], shut, bite, tongue }) {
		const d = scene.flat ? -1 : 1;
		const part = (name, ...parts) => parts.forEach(([px, py, ...size]) => blob([[x + d * px, y + py, ...size]], name));
		part('black', [1, 2, 10, 6 + gape / 2]);
		if (bite) blob(bite.slice(0, 9).map(([px, py, r]) => [px, py + 1, r - 2]), 'white');
		part('purple', [-1, 8 + gape, 11, 4]);
		if (tongue) part('tongue', [5, 8 + gape, 4, 3], [6, 11 + gape, 3, 3]);
		[[[-9, -7, 3], [-15, -13, 1]], [[4, -9, 3], [8, -17, 1]]].forEach((spike) => blob(line(spike).map(([px, py, r]) => [x + d * px, y + py - gape, r]), 'purple'));
		part('purple', [-7, -5 - gape, 6, 6], [8, -5 - gape, 5.5, 5.5], [0.5, -7 - gape, 6, 7.5]);
		[-5, 2].forEach((k) => {
			part(shut ? 'purple' : 'white', [k, 1 - gape / 2, 3, 3.4]);
			if (!shut) stamp('#/#', x + d * (k + look[0]), y + look[1] - gape / 2, tones.black[0]);
		});
	}

	function slowbro(X, F, open, squash) {
		const part = painter(X, F, squash);
		const down = (y) => F + Math.round(y * (1 - squash));
		// The shell with its spikes, its mouth around the tail, its eye
		part(...[[[59, -36, 3], [55, -45, 1]], [[64, -36, 3], [68, -44, 1]], [[64, -29, 3], [71, -33, 1]]].map((spike) => ['shell', ...line(spike)]),
			['shell', [61, -34, 6, 6]], ['shell', [60, -26, 9, 8]], ['shell', [57, -13, 11.5, 12]], ['black', [52, -7, 6, 5]], ['pink', [44, -8, 8, 5.5], [50, -8, 3.5, 4]], ['white', [55, -17, 3, 2.6]]);
		stamp('.#.#./#.#.#', X + 49, down(-12), tones.white[0]);
		stamp('#', X + 54, down(-17), tones.black[0]);
		part(['pink', [30, -22, 16, 19]], ['tan', [25, -18, 11, 14]]);
		[-25, -19, -13].forEach((y) => stamp('#'.repeat(17), X + 17, down(y), tones.tan[2]));
		part(['pink', [17, -3, 7, 3.6]], ['pink', [40, -3, 7.5, 3.6]], ['pink', [14, -57, 3.4, 4]], ['pink', [36, -57, 4, 4.4]], ['pink', [25, -47, 13.5, 11]], ['tan', [20, -42, 11, 6.5]]);
		claws(X, F, [11, -2], [34, -2]);
		face(X + 10, down(-29 + squash * 25), { open, left: { wide: open }, right: { wide: open } });
		part(['pink', [13, -27, 5, 3.4], [16, -25, 4, 3.4]], ['pink', [37, -28, 4, 6], [33, -24, 5, 3.4]]);
	}

	// The word itself: `mood` is walk, wait, sit, sleep or shout, and (x, y) is between its feet.
	function ouch(x, y, mood, t, size = 1) {
		const lifted = mood === 'walk' ? t % 4 : -1;
		const legs = { walk: 2, wait: 2, sleep: 3 }[mood] || 0;
		// Sitting, it lets two feet dangle.
		const foot = (n) => (mood === 'sit' ? n % 3 && (Math.floor(t / 6) + n) % 2 + 1 : legs && (n === lifted ? -2 : -1));
		const cells = LETTERS.slice(0, mood === 'shout' ? 5 : 4).flatMap(([at, rows], n) => {
			const up = legs + (n === lifted ? 1 : 0);
			const letter = rows.split('/').flatMap((row, down, { length }) => [...row].map((cell, k) => cell === '#' && [at + k, down - length - up, 'ouch']));
			return [...letter, mood !== 'sleep' && foot(n) && [at + (n === 2 ? 0 : 1), foot(n), 'white']];
		}).filter(Boolean);
		[1, 0].forEach((by) => cells.forEach(([cx, cy, name]) => {
			for (let n = -by; n < size + by; n += 1) for (let m = -by; m < size + by; m += 1) dot(x + (cx - 7) * size + n, y + cy * size + m, tones[name][by * 3]);
		}));
		if (mood === 'sit' && t % 24 > 11) stamp('.#/##/##', x + 9, y - 9 + t % 4, tones.bone[1]);
		if (mood !== 'sleep') return;
		// Its bed
		stamp(`.${'#'.repeat(16)}./${Array(3).fill('#'.repeat(18)).join('/')}`, x - 9, y - 2, tones.purple[3]);
		stamp('################/################', x - 8, y - 1, tones.purple[0]);
		stamp('##/##/##/##/##', x - 10, y - 5, tones.purple[1]);
		stamp('#...#...#...#.../..#...#...#...#.', x - 8, y - 1, tones.purple[1]);
		[[9, -8], [11, -14]].forEach(([right, up], n) => t > 11 + n * 5 && stamp('####/..#./.#../####', x + right, y + up, tones.bone[1]));
	}

	// The screen shows what is behind it: bones like the rungs of a ladder.
	function xray(x, y, way) {
		const [w, h] = [36, 32];
		const [left, top] = [within(1, Math.round(x - w / 2), W - w - 1), within(1, Math.round(y - h / 2), H - h - 1)];
		for (let py = 0; py < h; py += 1) {
			for (let px = 0; px < w; px += 1) {
				const [across, along] = [Math.min(px, w - 1 - px), Math.min(py, h - 1 - py)];
				const [rim, depth] = [Math.min(across, along), flesh[(top + py) * W + left + px]];
				if (across + along > 1) dot(left + px, top + py, !rim || across + along === 2 ? tones.steel[3] : rim === 1 ? tones.steel[0] : depth > 2 ? tones.ray[2] : depth > 0 ? tones.ray[1] : tones.glass[0]);
			}
		}
		clip = [left + 2, top + 2, left + w - 2, top + h - 2];
		way.forEach(([px, py], n) => {
			if (n % 6 > 1) return;
			const [[ax, ay], [bx, by]] = [way[Math.max(0, n - 2)], way[Math.min(way.length - 1, n + 2)]];
			const long = Math.hypot(bx - ax, by - ay) || 1;
			for (let k = -4; k <= 4; k += 1) dot(Math.round(px) - (by - ay) / long * k, Math.round(py) + (bx - ax) / long * k, tones.bone[0]);
		});
	}

	// ---------- One picture ----------
	function draw() {
		if (scene.box.hidden) return;
		paint();
		// While it changes in the air there is only its outline.
		if (scene.ghost) flesh.forEach((depth, at) => !depth && beside(flesh, at) && picture.data.set(tones.shell[3], at * 4));
		context.putImageData(picture, 0, 0);
	}

	function paint() {
		const { phase, t, floor, flat, left: X } = scene;
		const [working, done, failed] = ['installing', 'done', 'failed'].map((name) => phase === name);
		const jump = done ? t - JUMP : -1;
		const F = floor - Math.round((LIFT[Math.max(0, jump)] || 0) * (H - 68));
		[picture.data, flesh].forEach((sheet) => sheet.fill(0));
		clip = [0, 0, W, H];
		scene.ghost = false;
		if (jump > 0 && t < LAND) ouch(W / 2 - 3, floor - 16, 'shout', t, 3);
		scene.ghost = jump === 3 || jump === 4;
		if (jump >= 4) {
			const x = flat ? X : X - 8;
			const since = t - LAND;
			slowbro(x, F, since < 3, [0.2, 0.08][since] || 0);
			if (since >= 0) ouch(x + 26, F - 58 + (since ? since < 4 ? -3 : 0 : 10), since < 4 ? 'wait' : 'still', t);
			if (since >= 0 && since < 4) [-1, 1].forEach((side) => blob([[x + 29 + side * (22 + since * 5), floor - 2 - since, 4 - since * 0.7, 2.4]], 'white'));
			return;
		}

		const tail = tailOf(F, within(0, jump / 3, 1));
		const way = line([...tail.filter((_, n) => n % 9 === 0), [X + 36, F - 14, 9], [X + 26, F - 13, 9]]);
		const [tipX, tipY] = tail[0];
		const shock = done && t >= JUMP - 3;
		const slow = shock ? -1 : working || done ? t % 46 : failed ? t - 24 : t - 6;  // One eye after the other
		const look = { left: { shut: slow >= 0 && slow < 3, wide: shock }, right: { shut: slow > 3 && slow < 7, wide: shock }, open: jump >= 0 };
		slowpoke(F, tail, look, shock ? 2 : 0, working && t % 24 > 11 ? 1 : 0);

		// Shellder looks at the tail, bites, waits for an answer, and at last gives up.
		const d = flat ? -1 : 1;
		const [hold, away] = [tipX - 10 * d, flat ? W : 0];
		if (working && t < 6) shellder(hold + (away - hold) * [1, 1.3, 0.9, 0.5, 0.1, 0][t], tipY, { gape: [1, 2, 3, 4, 4, 0][t] });
		else if (working || done || (failed && t < 16)) {
			const [bored, open] = [working ? t % 60 : failed ? t * 3 : 0, failed && t > 13];
			shellder(hold, tipY, { bite: !open && tail, gape: open ? 3 : bored > 55 ? 1 : 0, look: bored < 25 ? [0, 1] : bored < 40 ? [1, 1] : [-1, 0], shut: bored > 52 && bored < 55 });
		} else if (failed) {
			const walk = Math.max(0, t - 25);
			const ground = flat ? floor - 10 : F - 40;  // Slowpoke's head
			shellder(hold - d * walk * 4, tipY + (ground - tipY) * Math.min(1, (t - 15) / 5) ** 2 - walk % 2 * 2, { look: t < 23 ? [1, 0] : [-1, 0], shut: t === 21, tongue: walk });
		} else if (phase !== 'same') shellder(away, tipY, { tongue: true });

		if ((working && t < BITE - 2) || (done && t > JUMP - 3) || !(working || done || failed)) return;
		const [x, y] = way[Math.round(scene.u * (way.length - 1))];
		// At last the screen stands still: a skull, and a brain that would rather sleep.
		const near = within(0, (scene.u - REACH) * 8, 1);
		xray(x + (X + 17 - x) * near, y + (F - 20 - y) * near, way);
		if (near) {
			face(X, F, look, tones.bone[0]);
			stamp('..##.##../.#######./#########/#########/.#######.', X + 8, F - 33, tones.pink[1]);
			stamp(t > 15 ? '#...#' : '##.##', X + 10, F - 30, tones.pink[3]);
		}
		ouch(x, y + 4, failed ? (t < 4 ? 'wait' : t < 9 ? 'sit' : 'sleep') : scene.idle > 14 ? 'sit' : scene.idle > 1 ? 'wait' : 'walk', t);
	}

	// ---------- On the page ----------
	const ending = () => scene.phase === 'done' || scene.phase === 'failed';
	const over = () => scene.t >= ({ installing: Infinity, done: LAND + 7, failed: 36 }[scene.phase] || 16);

	// It rests twice on its way, and whenever the install does.
	const placeAt = (p) => REACH * (p < 32 ? p / 32 * 0.36 : p < 38 ? 0.36 : p < 64 ? 0.36 + (p - 38) / 26 * 0.32 : p < 70 ? 0.68 : 0.68 + (p - 70) / 30 * 0.32);

	function tick() {
		scene.t += 1;
		const { t, phase } = scene;
		const done = phase === 'done';
		if (phase === 'installing' ? t > BITE : done && t < 8) {
			const step = (done ? 1 : placeAt(scene.percent)) - scene.u;
			scene.idle = Math.abs(step) < 0.004 ? scene.idle + 1 : 0;
			scene.u += Math.abs(step) < 0.012 ? step : step * 0.45;
		}
		draw();
		if (done && t === JUMP + 2) hop([-10, -18, -14, -6]);
		if (done && t === LAND) hop([6, -2]);
		if (over()) stop();
	}

	// The whole page hops with it.
	function hop(places) {
		const translate = [0, ...places, 0].map((y) => `0 ${y}px`);
		scene.hop = document.querySelector('.app-container').animate({ translate, boxShadow: ['none', 'none'], easing: 'step-end' }, TICK * places.length);
	}

	// The ending waits until the player has closed the pop-up. Without movement its picture
	// stays for as long as the show would take.
	function run() {
		if (!scene || scene.clock || (ending() && !popup.classList.contains('hidden'))) return;
		if (!still.matches && !over()) scene.clock = setInterval(tick, TICK);
		else if (still.matches && ending()) scene.clock = setTimeout(stop, 3000);
	}

	// The drawer goes too, so the rows have all of their space again.
	function stop() {
		clearInterval(scene.clock);  // Ends a timeout as well
		scene.clock = 0;
		scene.box.classList.remove('open');
	}

	// The sidebar's empty half, or a drawer under the rows where there is no sidebar
	function measure() {
		const [flat, size] = narrow.matches ? [true, 2] : [false, 3];
		const parent = document.querySelector(flat ? '.main-content' : '.sidebar');
		if (scene.box.parentElement !== parent) parent.append(scene.box);
		const { width, bottom } = parent.getBoundingClientRect();
		W = Math.floor(Math.min(width, 480) / size);
		H = flat ? 110 : Math.min(176, Math.floor((bottom - document.querySelector('.px-nav:last-child').getBoundingClientRect().bottom - 8) / size));
		scene.box.classList.toggle('flat', flat);
		scene.box.hidden = H < 100;
		if (H < 100) return;
		const canvas = Object.assign(scene.box.firstChild, { width: W, height: H });
		canvas.style.width = `${W * size}px`;
		context = canvas.getContext('2d');
		picture = context.createImageData(W, H);
		[deep, lit, flesh] = [1, 2, 3].map(() => new Float32Array(W * H));
		Object.assign(scene, { flat, floor: H - 3, left: flat ? 5 : Math.max(2, Math.floor((W - 62) / 2)) });
		draw();
	}

	window.updateAnimations['pre-release-ouch'] = ({ view, phase, percent }) => {
		if (view !== 'pre-release') {
			if (!scene) return;
			stop();
			scene.hop?.cancel();
			scene.seen.disconnect();
			removeEventListener('resize', measure);
			scene.box.remove();
			scene = null;
			return;
		}
		const fresh = !scene;
		if (fresh) {
			mixColors();
			const box = Object.assign(document.createElement('div'), { className: 'ouch', innerHTML: '<canvas></canvas>' });
			box.setAttribute('aria-hidden', 'true');
			scene = { box, u: 0, idle: 0, percent: 0, seen: new MutationObserver(run) };
			scene.seen.observe(popup, { attributeFilter: ['class'] });
			addEventListener('resize', measure);
		}
		if (phase === 'installing') scene.percent = percent || 0;
		if (scene.phase === phase && !(still.matches && phase === 'installing')) return;
		// Without movement there is only the picture, and whoever comes back finds it where it is by now.
		const late = still.matches || (fresh && (phase === 'installing' ? percent > 4 : ['done', 'failed'].includes(phase)));
		if (late) scene.u = placeAt(phase === 'failed' ? document.querySelector('#update-progress progress').value : scene.percent);
		else if (phase === 'installing') scene.u = 0;
		scene.t = !late ? 0 : phase === 'installing' ? 20 : 99;
		scene.phase = phase;
		stop();
		scene.box.classList.toggle('open', phase === 'installing' || (ending() && (still.matches || !over())));
		measure();
		queueMicrotask(run);
	};
})();
