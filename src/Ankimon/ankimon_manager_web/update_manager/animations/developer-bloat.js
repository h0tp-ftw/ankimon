/* Developer: every version is a little bigger than the last. Wigglytuff, the Balloon Pokémon, blows up
   the Installed panel, a puff for each bit of progress. At the end it gets away, flies round the window
   until it is empty, and Wigglytuff hangs it back up. If the install fails, the air goes back the way it came. */
(() => {
	'use strict';
	const { abs, sin, cos, max, min, round, floor, ceil, hypot, atan2, exp, PI } = Math;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const find = (selector) => document.querySelector(selector);
	const [pair, popup, panel] = [find('.pair'), find('#update-modal'), find('#installed-title').closest('.side')];
	const paper = (width, height) => Object.assign(document.createElement('canvas'), { width, height }).getContext('2d', { willReadFrequently: true });
	const part = (value, from, to) => max(0, min(1, (value - from) / (to - from)));
	const mix = (from, to, share) => from + (to - from) * share;
	const between = (from, to, share, hop = 0) => ({ x: mix(from.x, to.x, share), y: mix(from.y, to.y, share) - hop * 4 * share * (1 - share) });
	const color = (name) => getComputedStyle(pair).getPropertyValue(name);
	const even = (value) => round(value / 2) * 2;  // The page is drawn two pixels at a time, and so is this.
	let scene = null;
	let [home, side, scroll, stacked, size, ground, gap, stand, mouth, full, perch] = [];  // Places on the page, see measure()
	const fill = (name, x, y, width, height = width) => { scene.stage.fillStyle = color(name); scene.stage.fillRect(even(x), even(y), width, height); };

	// ---------- The panel ----------
	// Its words, at twice the size so that they can be stretched, and the colors of its rubber.
	function print() {
		const key = [home.width, home.height, color('--bg-card'), panel.textContent].join();
		if (scene.key === key) return;
		const ink = paper(home.width * 2, home.height * 2);
		const colors = ['--bg-card', '--accent-blue', '--line-hover'].map((name) => {
			ink.fillStyle = color(name);
			ink.fillRect(0, 0, 1, 1);
			return [...ink.getImageData(0, 0, 1, 1).data];
		});
		ink.clearRect(0, 0, 1, 1);
		ink.scale(2, 2);
		const range = new Range();
		let right = 0;
		for (const texts = document.createTreeWalker(panel, NodeFilter.SHOW_TEXT); texts.nextNode();) {
			const text = texts.currentNode;
			const look = getComputedStyle(text.parentElement);
			Object.assign(ink, { font: `${look.fontWeight} ${look.fontSize} ${look.fontFamily}`, fillStyle: look.color });
			for (const { 0: word, index } of text.data.matchAll(/\S+/g)) {
				range.setStart(text, index);
				range.setEnd(text, index + word.length);
				const at = range.getBoundingClientRect();
				if (at.width) ink.fillText(word, at.x - home.x, at.y - home.y + ink.measureText('').fontBoundingBoxAscent);
				right = max(right, at.right - home.x);
			}
		}
		Object.assign(scene, { key, colors, words: min(home.width, right + 26) * 2, ink: ink.getImageData(0, 0, ink.canvas.width, ink.canvas.height), shape: '' });
	}

	// Draws rubber. `at` gives the light at a place, from -1 to 1, or nothing outside, and
	// leaves the spot of the print that is seen there in U and V. The same shape is drawn once.
	let [U, V] = [0, 0];
	function rubber(x, y, cols, rows, air, shape, at) {
		if (scene.shape !== shape.join()) {
			const { ink, colors: [card, blue, line] } = scene;
			const sheet = paper(cols * 2, rows * 2);
			const image = sheet.createImageData(cols * 2, rows * 2);
			const cells = [];
			for (let n = 0; n < cols * rows; n += 1) {
				const light = at((n % cols) * 2 + 1 - cols, floor(n / cols) * 2 + 1 - rows);
				cells.push(light === undefined ? null : { light, u: U, v: V });
			}
			const shades = [[0, 0.4], [0, 0.2], [0, 0], [255, 0.14], [255, 0.32], [255, 0.85]].map(([to, share]) => card.map((value, n) => mix(mix(value, blue[n], 0.46 * air), to, share)));
			cells.forEach((cell, n) => {
				if (!cell) return;
				const [col, row] = [n % cols, floor(n / cols)];
				const edge = !col || col === cols - 1 || [n - 1, n + 1, n - cols, n + cols].some((other) => !cells[other]);
				const shade = edge ? line : shades[cell.light > 1 ? 5 : max(0, min(4, round(1.75 + cell.light * 2.4 + ((col + row) % 2) / 2)))];
				const [next, below] = [cells[n + 1], cells[n + cols]].map((other) => (edge || other.u < 0 ? cell : other));
				for (let k = 0; k < 4; k += 1) {
					const [right, down] = [k & 1, k >> 1];
					const [u, v] = [cell.u + ((next.u - cell.u) * right + (below.u - cell.u) * down) / 2, cell.v + ((next.v - cell.v) * right + (below.v - cell.v) * down) / 2];
					const [from, to] = [(floor(v) * ink.width + floor(u)) * 4, ((row * 2 + down) * cols * 2 + col * 2 + right) * 4];
					const word = edge || u < 0 ? 0 : (ink.data[from + 3] || 0) / 255;
					for (let c = 0; c < 3; c += 1) image.data[to + c] = word ? mix(shade[c], ink.data[from + c], word) : shade[c];
					image.data[to + 3] = 255;
				}
			});
			sheet.putImageData(image, 0, 0);
			Object.assign(scene, { shape: shape.join(), sheet: sheet.canvas });
		}
		scene.stage.drawImage(scene.sheet, even(x) - cols, even(y) - rows);
	}

	// Full of air: the more, the rounder. Its neck goes to `to` or, while it turns, trails behind it.
	function balloon({ x, y, A, B, air, turn = 0, to = { x: x + 1, y }, lump = -1 }) {
		const n = 1 / (0.02 + 0.4 * air ** 0.7);
		const far = hypot(to.x - x, to.y - y);
		const [ax, ay, tx, ty] = [(to.x - x) / far, (to.y - y) / far, cos(turn), sin(turn)];
		const reach = 1 / ((abs(ax) / A) ** n + (abs(ay) / B) ** n) ** (1 / n);
		const end = turn ? reach + 16 : far;
		const half = turn ? ceil(hypot(A, B)) + 20 : 0;
		const { width, height } = scene.ink;
		const wide = mix(width, scene.words, air) / 2;
		rubber(x, y, half || ceil(A) + 60, half || ceil(B) + 10, air, [even(A), even(B), air, turn, lump, round(far)], (px, py) => {
			const [lx, ly] = [px * tx + py * ty, py * tx - px * ty];
			const [qx, qy, along] = [abs(lx) / A, abs(ly) / B, lx * ax + ly * ay];
			const edge = (qx ** n + qy ** n) ** (1 / n);
			if (edge > 1) {
				U = -1;
				const thick = (turn && along > end - 5 ? 7 : 4) + 6 * max(0, 1 - abs(along - mix(end, reach, lump)) / 10);
				return along > reach - 6 && along < end && abs(ly * ax - lx * ay) < thick ? -0.2 : undefined;
			}
			const stretch = (1 + (edge / (max(qx, qy) || 1) - 1) * edge ** 2) * (1 - 0.3 * air * (1 - edge ** 2));
			U = max(0, wide * (1 + lx / A * stretch));
			V = max(0, min(height - 2, height / 2 * (1 + ly / B * stretch)));
			// The light comes from the top left, with a shine that follows the edge.
			const [sx, sy, angle] = [px / (half || A), py / (half || B), atan2(py * (half ? 1 : A / B), px) / PI * 180];
			return air > 0.25 && edge > 0.83 && edge < 0.9 && angle > -150 && angle < -108 && abs(angle + 118) > 3 ? 2
				: air * (0.12 - 0.75 * sy * abs(sy) - 0.5 * sx * abs(sx) - 0.5 * edge ** 6);
		});
	}

	// Without air it hangs in folds, which are gone where Wigglytuff has been.
	function limp({ x, y, width, height, droop = 0, smooth = -1e4, air = 0.3 }) {
		rubber(x, y + height / 2, ceil(width / 2) + 10, ceil(height / 2) + 26, air, [width, height, droop, smooth, air], (px, py) => {
			const left = px + width / 2;
			const loose = part(left, smooth, smooth + 50);
			const fold = left / width * 7 * PI + sin(py / 25);
			const u = (left + sin(py / 11 + left / 30) * 4 * loose) / width;
			const v = (py + height / 2 - droop * (1 - (2 * px / width) ** 2)) / (height + sin(fold) * 7 * loose);
			[U, V] = [u * scene.ink.width, v * scene.ink.height];
			return u < 0 || u >= 1 || v < 0 || v >= 1 ? undefined : cos(fold) * loose * 0.8;
		});
	}

	// ---------- Wigglytuff ----------
	const picture = Object.assign(new Image(), { src: '../../user_files/sprites/front_default/40.png', onload: () => scene && draw() });
	const [face, body] = [paper(40, 57), paper(120, 100)];
	face.imageSmoothingEnabled = body.imageSmoothingEnabled = false;
	// Where its picture has each color, so that a new face has the right ones.
	const PAINT = { skin: [43, 43], blush: [59, 59], line: [42, 39], dark: [33, 59], white: [41, 55], red: [45, 49] };
	const paint = (sheet, name, ...at) => sheet.drawImage(picture, ...PAINT[name], 1, 1, ...at);
	const SHUT = [['skin', 6, 19, 8, 9], ['skin', 19, 19, 9, 10]];
	const FACES = {
		hold: [],
		blow: [...SHUT, ['blush', 5, 27, 4, 2], ['blush', 25, 29, 5, 2], ...[0, 1, 2, 1, 0].flatMap((x, y) => [['dark', 7 + x * 2, 21 + y, 2, 1], ['dark', 25 - x * 2, 21 + y, 2, 1]])],
		tired: [...SHUT, ['dark', 7, 24, 6, 1], ['dark', 20, 24, 7, 1]],
		shock: [['white', 7, 20, 6, 7], ['white', 20, 20, 7, 7], ['dark', 9, 22, 2, 2], ['dark', 22, 22, 2, 2], ['line', 13, 29, 6, 6], ['red', 14, 30, 4, 4]],
	};

	// Stands with its feet at x, y. Air makes some rows of the picture wider and higher.
	function wigglytuff({ x, y }, mood, { chest = 0, cheeks = 0, swell = 0, squash = 0, ears = 1, back = false } = {}) {
		if (!scene.pictures) return;
		face.clearRect(0, 0, 40, 57);
		face.drawImage(picture, 28, 19, 40, 57, 0, 0, 40, 57);
		if (mood) [['white', 12, 29, 8, 3], ...FACES[mood]].forEach((dab) => paint(face, ...dab));
		const lines = [];
		for (let row = 0, height = 0; row < 57; row += 1) {
			height += (row < 18 ? ears : row < 51 ? 1 + 0.6 * swell + 0.08 * chest : 1) * (1 - squash);
			while (lines.length < round(height)) lines.push(row);
		}
		body.clearRect(0, 0, 120, 100);
		lines.forEach((row, line) => {
			const near = (middle, rows) => exp(-(((row - middle) / rows) ** 2));
			const more = round(20 * (swell * (0.3 + 0.55 * near(34, 15)) + 0.16 * chest * near(38, 9) + 0.2 * cheeks * near(29, 5) + 0.7 * squash));
			body.drawImage(face.canvas, 0, row, 40, 1, 40 - more, 95 - lines.length + line, 40 + 2 * more, 1);
		});
		scene.stage.setTransform(back ? -size : size, 0, 0, size, round(x), round(y));
		scene.stage.drawImage(body.canvas, -60, -95);
		scene.stage.setTransform(1, 0, 0, 1, 0, 0);
	}

	// ---------- The scene ----------
	function measure() {
		const all = pair.getBoundingClientRect();
		[home, side, scroll, ground] = [panel, find('.sidebar'), find('.content-scroll'), find('#update-dialogue')].map((element) => element.getBoundingClientRect());
		stacked = home.width > all.width * 0.8;
		[size, gap] = [stacked ? 1 : 2, all.x + all.width / 2];
		ground = stacked ? home.bottom + find('.pair-arrow').offsetHeight + 10 : ground.top;
		stand = { x: stacked ? home.right - 16 : gap + 8 + 8 * scene.air, y: ground };
		mouth = { x: stand.x - 6 * size, y: ground - 26 * size };
		perch = stacked ? { x: side.right - 105, y: side.bottom } : { x: gap, y: max(116, scroll.top + 12) };
		const [A, B] = [home.width * (stacked ? 0.47 : 0.54), home.height * (stacked ? 0.68 : 0.74)];
		full = { x: home.x + home.width / 2 - (stacked ? 8 : 0), y: ground - 4 - B, A, B };
	}

	function blown(wobble = 0, lump = -1) {
		const { air, stage } = scene;
		const [x, y] = [mix(home.x + home.width / 2, full.x, air), mix(home.y + home.height / 2, full.y, air)];
		balloon({ x, y, air, to: mouth, lump, A: mix(home.width / 2, full.A, air) * (1 + wobble), B: mix(home.height / 2, full.B, air) * (1 - wobble) });
		if (!scene.pictures) return;
		// Its lips and a paw are in front of the neck.
		paint(stage, 'blush', mouth.x - size, mouth.y - 3 * size, 3 * size, 6 * size);
		paint(stage, 'line', mouth.x + 2 * size, mouth.y - 2 * size, size, 4 * size);
		stage.drawImage(picture, 28, 44, 7, 8, mouth.x - 10 * size, round(mouth.y - (6 * (mouth.y - y) / (mouth.x - x) + 3) * size), 7 * size, 8 * size);
	}

	// Each of these three draws one moment and says whether there is more to come.
	// One breath in and one out for each bit of progress. When it stops, so does the air.
	function inflate(now) {
		if (now - scene.beat > 620 && scene.goal > scene.air) Object.assign(scene, { beat: now, from: scene.air });
		const [beat, age] = [now - scene.beat, now - scene.since];
		const [busy, out, after] = [beat < 620, part(beat, 220, 460), max(0, beat - 460)];
		const blowing = out > 0 && out < 1;
		if (busy) scene.air = mix(scene.from, scene.goal, out);
		if (home.bottom > scroll.top) {
			wigglytuff({ x: stand.x, y: stand.y * (1 - (1 - part(age, 0, 280)) ** 2) }, blowing ? 'blow' : 'hold', {
				chest: busy ? mix(part(beat, 0, 200), -0.4, out) : 0.5 + 0.5 * sin(now / 260), cheeks: busy ? part(beat, 160, 260) - part(beat, 460, 560) : 0,
				squash: age < 280 ? 0 : 0.15 * (1 - part(age, 280, 420)),
			});
			blown(blowing ? 0.02 * out : 0.03 * sin(after / 40) * exp(-after / 150), blowing ? out : -1);
		}
		return busy || scene.phase === 'installing';
	}

	// Round the window, up through the gap, past the title and onto the sidebar, in one smooth curve
	function flight(share) {
		const [width, height] = [innerWidth, innerHeight];
		const way = [[full.x, full.y], [mix(gap, width, 0.4), 60], [width - 90, height * 0.4], [width * 0.75, height * 0.82], [width * 0.5, height * 0.7], [width * 0.62, height * 0.55], [width * 0.6, height * 0.88],
			...(stacked ? [[width * 0.95, home.bottom + 18], [width * 0.1, home.bottom + 18]] : [[gap, ground + 90], [gap, home.y + 20]]),
			[gap - 20, 40], [mix(full.x, gap, 0.5), scroll.top - 10], [full.x - 30, 24], [mix(side.x, side.right, 0.62), 70], [mix(side.x, side.right, 0.5), 20]];
		const at = max(0, share) * (way.length - 1);
		const n = min(way.length - 2, floor(at));
		const t = at - n;
		const [a, b, c, d] = [-1, 0, 1, 2].map((k) => way[max(0, min(way.length - 1, n + k))]);
		const [x, y] = [0, 1].map((k) => b[k] + ((c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t ** 3) / 2);
		return { x, y };
	}

	function escape(t) {
		const [flying, leap, back, hang, up, rest] = [[420, 1700], [1700, 1980], [2020, 2360], [2360, 2960], [2960, 3240], [3240, 3340]].map((when) => part(t, ...when));
		if (!flying) {
			// A bit of string for the knot. That takes a paw.
			wigglytuff(stand, 'hold');
			blown(0.012 * sin(t / 22));
			for (let n = scene.pictures ? -12 : 13; n <= 12; n += 1) fill('--danger', stand.x + 18 * size + n * 0.7 + sin(n / 3 + t / 70) * 2, stand.y - (22 + 14 * part(t, 0, 160)) * size + n * n * 0.2, 2, 6);
			return true;
		}
		if (hang === 1) {
			// The real panel is back, with a label on the string.
			pair.dataset.bloat = 'whole';
			if (scene.label.textContent && !scene.label.isConnected) panel.append(scene.label);
			wigglytuff(between({ x: home.right - 20, y: ground }, perch, up, 40), '', { squash: up === 1 ? 0.14 * (1 - rest) : 0 });
			return rest < 1;
		}
		// The wall where it hung, with its two nails
		fill('--bg-darker', home.x + 2, home.y + 2, home.width - 4, home.height - 4);
		[home.x + 10, home.right - 16].forEach((x) => fill('--text-muted', x, home.y + 4, 6));
		const top = mix(side.x, side.right, 0.5);
		const [low, high] = [{ x: home.x + 60, y: ground }, { x: top, y: (stacked ? 48 : 94) + 40 * size }];
		if (flying < 1) {
			const [share, flap, left] = [flying ** 0.85, 0.16 * sin(t / 21), 1 - part(flying, 0, 0.35) * 0.62 - part(flying, 0.35, 1) * 0.14];
			const [at, ahead, tail] = [flight(share), flight(share + 0.01), floor(full.A * left / 26)];
			for (let n = 24 + tail; n > tail; n -= 1) {
				const [puff, big] = [flight(share - 0.007 * n), max(4, 20 - (n - tail) * 3)];
				if (share > 0.007 * n) fill(n % 2 ? '--text-main' : '--text-muted', puff.x + sin(n * 2.4) * big / 3 - big / 2, puff.y + cos(n * 2.4) * big / 3 - big / 2, big);
			}
			wigglytuff(between(stand, low, part(t, 1150, 1450), 60), 'shock');
			balloon({ ...at, A: full.A * left * (1 + flap), B: full.B * left * (1 - flap), air: max(0.35, 1 - flying), turn: atan2(at.y - ahead.y, at.x - ahead.x) || 0.01 });
		} else if (!back) {
			// Over the top of the sidebar. Wigglytuff leaps after it.
			limp({ x: top, y: 4, width: stacked ? 150 : side.width * 0.84, height: (stacked ? 60 : 118) * (0.7 + 0.3 * part(t, 1700, 1800)), droop: -14 });
			wigglytuff({ x: mix(low.x, high.x, leap), y: mix(low.y, high.y, 1 - (1 - leap) ** 2) }, 'hold');
		} else if (!hang) {
			const at = between(high, low, back ** 1.4, 30);
			wigglytuff(at, 'hold', { back: true });
			limp({ x: at.x, y: at.y - 57 * size, width: 70 * size, height: 26 * size, droop: -8 * size });
		} else {
			const hand = mix(40, home.width - 20, part(hang, 0.2, 1));
			limp({ x: home.x + home.width / 2, y: home.y, width: home.width, height: home.height * part(hang, 0, 0.18), smooth: hang < 0.2 ? -1 : hand - 20, droop: 5 * (1 - hang), air: 0.3 * (1 - hang) });
			wigglytuff({ x: home.x + hand, y: ground - 6 * abs(sin(hang * 14)) }, 'hold', { back: true });
		}
		return true;
	}

	function empty(t) {
		const [gulp, rise, drift] = [[350, 1250], [1300, 2100], [2100, 3000]].map((when) => part(t, ...when));
		const off = { x: stand.x + (stacked ? -8 : 14), y: ground };
		if (!rise) {
			const swell = min(1, gulp + 0.05 * sin(gulp * 6 * PI));
			scene.air = scene.from * (1 - gulp);
			wigglytuff(between(stand, off, swell), gulp ? 'shock' : 'tired', { swell, chest: gulp ? 0 : sin(t / 60) * 0.5 });
			blown(gulp ? 0.03 * sin(t / 40) : 0, gulp ? 1 - (gulp * 4) % 1 : -1);
			// Without pictures the air just comes out.
			for (let n = scene.pictures || !gulp ? 5 : 0; n < 5; n += 1) fill('--text-main', mouth.x + n * 12 + (t / 9) % 12, mouth.y - 5 + sin(n * 2 + t / 60) * n * 3, 12 - 2 * n);
			return true;
		}
		pair.dataset.bloat = 'whole';
		const ceiling = { x: perch.x + (stacked ? 0 : 70), y: 66 * size };
		const at = drift ? between(ceiling, { ...ceiling, x: perch.x }, drift) : between(off, ceiling, rise ** 1.3);
		wigglytuff({ x: at.x + 9 * sin(rise * 2 * PI), y: at.y + 7 * abs(sin(drift * 3 * PI)) }, 'shock', { swell: 1, ears: drift ? 0.4 : 1 });
		return drift < 1;
	}

	function draw() {
		const { stage, shown, phase } = scene;
		Object.assign(stage.canvas, { width: innerWidth, height: innerHeight });
		stage.imageSmoothingEnabled = false;
		scene.pictures = picture.naturalWidth && !document.body.classList.contains('ankimon-sprites-hidden');
		measure();
		print();
		const now = performance.now();
		if (shown ? (phase === 'done' ? escape : empty)(now - shown) : inflate(now)) return;
		clearInterval(scene.timer);
		scene.timer = 0;
	}

	// The ending waits until the player has closed the pop-up with the result.
	function look() {
		if (!scene || scene.shown || scene.phase === 'installing' || !popup.classList.contains('hidden')) return;
		Object.assign(scene, { shown: still.matches ? -1e6 : performance.now(), from: scene.air });
		scene.timer ||= setInterval(draw, 40);
	}

	function start(name) {
		const [now, air] = still.matches ? [-1e4, 0.6] : [performance.now(), 0];
		scene = { stage: paper(1, 1), watch: new MutationObserver(look), leave: new AbortController(), phase: 'installing', air, goal: air, from: air, beat: now, since: now };
		scene.label = Object.assign(document.createElement('i'), { className: 'bloat-label px-notch', textContent: name, ariaHidden: 'true' });
		document.body.append(Object.assign(scene.stage.canvas, { className: 'bloat', ariaHidden: 'true' }));
		scene.watch.observe(popup, { attributeFilter: ['class'] });
		['resize', 'scroll'].forEach((name) => addEventListener(name, () => scene.timer || draw(), { capture: true, signal: scene.leave.signal }));
		pair.dataset.bloat = 'out';
		if (!still.matches) scene.timer = setInterval(draw, 40);
		draw();
	}

	function clear() {
		clearInterval(scene.timer);
		scene.leave.abort();
		scene.watch.disconnect();
		[scene.stage.canvas, scene.label].forEach((element) => element.remove());
		scene = null;
	}

	window.updateAnimations['developer-bloat'] = ({ view, phase, percent, offer }) => {
		const [mine, ended] = [['source', 'current'].includes(view), ['done', 'failed'].includes(phase)];
		if (scene && !(mine && (ended || phase === scene.phase))) clear();
		if (!mine) delete pair.dataset.bloat;
		else if (phase === 'installing' && !scene) start(offer.type === 'pr' ? `PR #${offer.name}` : offer.name || 'Pre-release');
		else if (!scene) pair.dataset.bloat = 'idle';
		if (!scene) return;
		scene.phase = phase;
		if (!still.matches) scene.goal = phase === 'done' ? 1 : phase === 'failed' ? scene.air : max(scene.goal, percent / 100);
		if (ended) queueMicrotask(look);
	};
})();
