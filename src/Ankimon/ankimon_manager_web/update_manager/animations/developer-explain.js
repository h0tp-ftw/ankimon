/* Developer: the To install panel explains itself to Psyduck. What it says fills one
   speech bubble with scribbles and diagrams, as far as the install has come, until the
   bubble runs over half the page. It makes room for all that has to stay readable, and
   for what has the focus or is under the mouse. */
(() => {
	'use strict';
	const PX = 2;     // A pixel of the picture on the page. Everything below counts in these.
	const GROW = 60;  // The bubble opens further in the time it takes to write this many pixels.

	// Strokes on a grid of 36 x 32, two base-36 digits a point. B, P, G and R are colors,
	// C is a circle (x, y, radius) and > ends in an arrowhead.
	const DOODLES = [
		'2kyk> C8k2 Ckk2 B8kcdibocr8o4k6n9t7x2> BCib2 Pq4u8 Pu4q8',            // A side branch gets lost
		'22c2c92922 m3x3xamam3 cjnjnrcrcj Be5k6> Bscqipl> Bbm6h6b>',           // It works because it works
		'Ccfb 1f9f ffnf Ccf3 Pl7w3> Plmwr> Pc4c0 Gt9w9 Gshxh',                 // All parts of a Poké Ball
		'312qxr B4m9idkian6q9sown RCso5 Rgtnq>',                               // Better and better, and then
		'DUCK Pq5s2w3w6t9tc Ptftg',                                            // The listener
		'BCdg9 PCmg9 gcj9 ghkb hkkg jmlj',                                     // Both are true
		'iekghidffal9qeolgo8j8af4p3w9xiuo>',                                   // In short
		'4ea8k7rdx8wkrfklak4e C9d1 Refgjil Rmbmg R0r9n> gsjqmspqssvqys',       // A red herring
		'Gc3l3lbcbc3 bbmbmjbjbb Bajkjkrajaj arnrnwawar Po2q8 Prbtg Poito',     // Do not pull that one out
		'2qaogcc857 57agkkq9p4h5eahkpqxt> R3r7v R7r3v',                        // You are here
		'7988d5i4m7r8tcregi9g6d79 Bgjgp> 8r8wdygzmyowor 8rcpgokpormtguct8r',   // Put it in the cloud
		'C4g4 bgfg dedi jbrbrljljb tfwf tiwi Pzdzg PCzk1',                     // Simple as that
		'Ciec Bi6ieoh ao7t qott Px6z4 Pxdzf',                                  // It will not take long
		'h2n7rgppht9p7gb7h2 7gbjfejjnerg Pu5w3y5w8wa Pwdwe G382a G1i3i',       // Wait for it
	];
	// Psyduck as an outline that fits its picture
	const DUCK = '4584e4i6l8nfmilklmpoorltjulwfxdv7v7x0v2t1q1m2k1h1f2d1a2745';
	const FACE = 'f0g4 j0h3 2d7cbe9i2k C492 Cc92 4959 c9d9';
	// Joined-up letters that nobody can read. They start and end on the line, which is at 7.
	const LETTERS = ['0704132437', '07051427', '07040617363437', '0706251413162737', '0753513140465667',
		'070413242724334447', '071434392a1947', '0706163637'];
	// How to cross something out, each time in its own temper, on a grid of 9 x 9
	const STRIKES = ['138216843688', '18812892', '1187811824', '128123832484367617'];
	const INK = { '': '--text-bright', B: '--value', P: '--type-psychic', G: '--type-grass', R: '--danger' };

	const points = (digits) => digits.match(/../g).map((pair) => [...pair].map((digit) => parseInt(digit, 36)));
	const length = (strokes) => strokes.reduce((sum, { cells }) => sum + cells.length, 0);
	// Every pixel on the way from point to point
	const trace = (path) => path.flatMap(([x, y], n) => {
		const [fromX, fromY] = path[n - 1] || [x, y];
		const steps = Math.max(1, Math.round(Math.max(Math.abs(x - fromX), Math.abs(y - fromY))));
		return Array.from({ length: steps }, (_, i) => [Math.round(fromX + (x - fromX) * (i + 1) / steps), Math.round(fromY + (y - fromY) * (i + 1) / steps)]);
	});
	const sketch = (text, left, top, scale) => text.replace('DUCK', `${DUCK} ${FACE}`).split(' ').map((stroke) => {
		const [, color, circle, digits, arrow] = stroke.match(/^([BPGR]?)(C?)(\w*)(>?)$/);
		let path = points(digits);
		const around = ([x, y], radius, turn) => [x + radius * Math.cos(turn), y + radius * Math.sin(turn)];
		if (circle) path = Array.from({ length: 13 }, (_, n) => around(path[0], parseInt(digits[2], 36), n * Math.PI / 6));
		path = path.map(([x, y]) => [left + x * scale, top + y * scale]);
		if (arrow) {
			const [from, tip] = path.slice(-2);
			const back = Math.atan2(from[1] - tip[1], from[0] - tip[0]);
			path.push(around(tip, 6, back + 0.6), tip, around(tip, 6, back - 0.6));
		}
		return { color, cells: trace(path) };
	});

	let seed;
	const chance = () => { seed = seed * 16807 % 2147483647; return seed / 2147483647; };
	const pick = (list) => list[Math.floor(chance() * list.length)];
	function scribble(left, right, y) {
		const strokes = [];
		for (let x = left; x < right - 8; x += 5) {
			const from = x;
			const path = [];
			for (let letters = 2 + Math.floor(chance() * 5); letters && x < right - 4; letters -= 1) {
				path.push(...points(pick(LETTERS)).map(([a, b]) => [x + a, y - 7 + b]));
				x = path.at(-1)[0];
			}
			// Some words matter, and some were wrong.
			const color = pick('BPR              ').trim();
			strokes.push({ color: color === 'R' ? '' : color, cells: trace(path) });
			if (color) strokes.push({ color, cells: trace(color === 'R' ? [[from, y - 1], [x, y - 3]] : [[from, y + 3], [x, y + 3]]) });
		}
		return strokes;
	}

	// A drawing with writing around it, or only writing. A part has the same words every time.
	function write([left, top, right, bottom], part) {
		const number = part - 1;
		seed = part * 99991;
		const scale = Math.min((right - left) / 36, (bottom - top) / 32, 1.6);
		const drawn = number % 3 && scale > 0.75;
		const beside = right - left - 36 * scale > 24;
		const at = !beside ? (left + right) / 2 - 18 * scale : number % 2 ? right - 36 * scale : left;
		const strokes = drawn ? sketch(DOODLES[Math.floor(number * 2 / 3) % DOODLES.length], at, top, scale) : [];
		for (let line = Math.round(top) + 7; line <= bottom; line += 12) {
			const level = drawn && line < top + 32 * scale + 11;
			if (level && !beside) continue;
			const from = Math.round(level && at === left ? at + 36 * scale + 5 : left);
			const to = level && at !== left ? at - 5 : right;
			strokes.push(...scribble(from, to - chance() * chance() * (to - from) * 0.8, line));
		}
		return strokes;
	}

	// Rectangles for a frame whose corners go in steps, as in the dialogue box, and its tail
	const frame = ([left, top, right, bottom], i) => (right - left < 20 ? [[2, 0], [0, 2]] : [[4, 0], [2, 2], [0, 4]])
		.map(([a, b]) => [left + i + a, top + i + b, right - left - 2 * (i + a), bottom - top - 2 * (i + b)]);
	const tail = ([left, top, right, bottom], i, down) => [...i ? '4444422' : '88866442'].map((size, n) => (down
		? [Math.floor((left + right - size) / 2), bottom - i + n, Number(size), 1] : [right - i + n, Math.floor((top + bottom - size) / 2), 1, Number(size)]));

	// What the bubble makes room for just now. Tabs and sections stay together.
	const WANTED = '.app-container :is(nav, .px-row, button, a, select, input):is(:hover, :focus-visible, :has(:focus-visible)):not(nav *, .px-row *, .offer *, .nav-menu *)';
	const rooms = () => [...document.querySelectorAll(WANTED)].map((element) => {
		const [nav, row] = [element.matches('nav'), element.matches('.px-row')];
		const boxes = [...nav ? element.children : [element]].map((part) => part.getBoundingClientRect());
		const edge = (side, out) => Math.round(out * Math.max(...boxes.map((box) => box[side] * out)) / PX);
		// The cursor hangs beside a row, and tabs have a panel close below them.
		return [edge('left', -1) - (row ? 14 : 4), edge('top', -1) - (row ? 0 : 4), edge('right', 1) + 4, edge('bottom', 1) + (row ? 0 : nav ? 1 : 4)];
	});
	// What is left of an area around a room: strips that overlap in the corners, and none too thin to be a bubble
	const around = ([left, top, right, bottom], [x0, y0, x1, y1], least = 20) => (x0 >= right || x1 <= left || y0 >= bottom || y1 <= top ? [[left, top, right, bottom]]
		: [[left, top, right, y0], [left, y1, right, bottom], [left, top, x0, bottom], [x1, top, right, bottom]].filter((strip) => narrow(strip) >= least));
	const narrow = ([left, top, right, bottom]) => Math.min(right - left, bottom - top);

	// Where the bubble goes: over what is installed, over the title and down the sidebar,
	// then under the dialogue box. It leaves out Psyduck, the box and the panel that talks.
	function layout() {
		const [duck, small, offer, pair, box] = [scene.querySelector('.explain-duck'), scene.querySelector('.explain-start'),
			scene.parentElement, scene.closest('.pair'), document.getElementById('update-dialogue')].map((element) => {
			const { left, top, right, bottom } = element.getBoundingClientRect();
			return [left, top, right, bottom].map((edge) => Math.round(edge / PX));
		});
		const right = page.width - 4;
		const side = pair[0] - 3;  // Of the sidebar
		const left = Math.max(4, side - 10);
		const low = Math.min(page.height - 4, box[3] + 88);
		const down = offer[1] > pair[1] + 9;
		// Each area is a frame, and they overlap: its left, top, right and bottom, which of these
		// opens it, and whether it is filled from the left.
		const areas = down ? [[8, duck[1] - 13, duck[0] - 3, offer[1] - 5, 0, false], [4, 4, right, duck[1] - 3, 1, true]] : [
			[left, pair[1] - 14, small[0] + 17, duck[1] - 3, 0, false],
			[left + 4, duck[1] - 13, duck[0] - 3, box[1] - 3, 3, true],
			[Math.max(4, left - 4), 4, right, pair[1] - 2, 1, true],
		];
		if (!down && side > 60) areas.push([4, 4, side, low - 5, 0, false], [left, box[3] + 3, right, low, 2, true]);
		const start = [small[0], small[1], small[0] + 17, small[1] + 17];
		const parts = [{ area: 0, from: start, to: start, start: -GROW, strokes: [] }];
		const holes = rooms();
		let units = 0;
		areas.filter(([x0, y0, x1, y1]) => x1 - x0 > 25 && y1 - y0 > 25).forEach(([x0, y0, x1, y1, opens, forth], area) => {
			const [columns, rows] = [Math.max(1, Math.round((x1 - x0) / 85)), Math.max(1, Math.round((y1 - y0) / 70))];
			const [w, h] = [(x1 - x0 - 10) / columns, (y1 - y0 - 10) / rows];
			for (let n = 0; n < columns * rows; n += 1) {
				const [row, column] = [Math.floor(n / columns), n % columns];
				const [wide, high] = [row ? x1 - x0 : Math.round((column + 1) * w) + 10, Math.round((row + 1) * h) + 10];
				const to = [forth ? x0 : x1 - wide, opens === 1 ? y1 - high : y0, forth ? x0 + wide : x1, opens === 1 ? y1 : y0 + high];
				const from = n ? parts.at(-1).to : to.map((edge, i) => (i === opens ? to[(i + 2) % 4] + (i < 2 ? -12 : 12) : edge));
				const [x, y] = [x0 + 9 + w * (forth ? column : columns - 1 - column), y0 + 9 + h * (opens === 1 ? rows - 1 - row : row)];
				const cell = holes.reduce((space, [left, top, right, bottom]) => space && around(space, [left - 7, top - 7, right + 7, bottom + 7], 11)
					.sort((a, b) => narrow(b) - narrow(a))[0], [x, y, x + w - 8, y + h - 8]);
				const strokes = cell ? write(cell, parts.length) : [];
				// It talks here for as long as it would with all the room.
				const time = length(write([x, y, x + w - 8, y + h - 8], parts.length));
				parts.push({ area: area + 1, from, to, cell, strokes, start: units, pace: length(strokes) / time });
				units += GROW + time;
			}
		});
		// The install is through in the middle of a line.
		const last = parts.at(-1).start + GROW;
		return { parts, holes, down, duck, box, end: last + (units - last) * 0.6 };
	}

	const popup = document.getElementById('update-modal');
	const calm = matchMedia('(prefers-reduced-motion: reduce)');
	let scene, page, plan;  // Psyduck and the start of the bubble, the big bubble, and what will be in it
	let at = 0;             // How much has been said
	let goal = 0;           // How far the install is
	let ending, closing, sizes, timer;

	function draw() {
		const { parts, holes, down, duck, box, end } = plan;
		const context = page.getContext('2d');
		const style = getComputedStyle(page);
		const paint = (name) => { context.fillStyle = style.getPropertyValue(name); };
		const during = (from, ticks) => (ending ? Math.min(1, Math.max(0, (ending.tick - from) / ticks)) : 0);
		const units = at * end;
		const begun = parts.filter(({ start }) => start < units);
		const shown = begun.slice(0, Math.max(1, Math.ceil(begun.length * (1 - during(22, 14)))));
		const frames = [];
		shown.forEach(({ area, from, to, start }) => {
			const grown = Math.min(1, (units - start) / GROW);
			frames[area] = from.map((edge, n) => Math.round(edge + (to[n] - edge) * grown));
		});
		const areas = holes.reduce((left, hole) => left.flatMap((area) => around(area, hole)), frames);
		context.clearRect(0, 0, page.width, page.height);
		[['--text-bright', 0], ['--bg-card', 2]].forEach(([color, i]) => {
			paint(color);
			[...areas.flatMap((edges) => frame(edges, i)), ...tail(frames[0], i, down)].forEach((rect) => context.fillRect(...rect));
		});

		let pen = null;
		let words = begun.reduce((sum, { strokes }) => sum + strokes.length, 0);
		const all = words;
		begun.forEach(({ start, pace, strokes }, n) => {
			let ink = (units - start - GROW) * pace;
			strokes.forEach(({ color, cells }) => {
				words -= 1;
				// Nobody listens: what it said last drops out first.
				const fall = ending?.failed ? Math.max(0, ending.tick - 7 - 14 * words / all) : 0;
				if (ink > 0 && (fall || n < shown.length)) {
					paint(INK[color]);
					cells.slice(0, ink).forEach(([x, y]) => context.fillRect(x, y + Math.floor(fall * fall * 0.7), 1, 1));
					pen = cells[Math.min(cells.length, Math.ceil(ink)) - 1];
				}
				ink -= cells.length;
			});
		});
		if (ending?.failed) {
			// Falls behind the dialogue box
			[box, ...holes].forEach(([left, top, right, bottom]) => context.clearRect(left, top, right - left, bottom - top));
			return;
		}
		// It works. Forget all of that.
		paint(INK.R);
		shown.slice(1).forEach(({ cell }, n) => {
			if (!cell) return;
			const [left, top, right, bottom] = cell;
			const line = trace(points(STRIKES[n % STRIKES.length]).map(([x, y]) => [left + (right - left) * x / 9, top + (bottom - top) * y / 9]));
			line.slice(0, line.length * Math.max(0, during(5, 14) * begun.length - n)).forEach((cell) => { context.fillRect(...cell, 2, 2); pen = cell; });
		});
		// Psyduck follows every word with its eyes.
		if (!pen) return;
		const [aside, below] = [pen[0] - (duck[0] + duck[2]) / 2, pen[1] - duck[1] - 12];
		if (Math.abs(aside) > 20) scene.style.setProperty('--face', aside < 0 ? 1 : -1);
		scene.style.setProperty('--ahead', Math.abs(aside) > 20 ? '-1px' : '0px');
		scene.style.setProperty('--below', `${Math.abs(below) > 24 ? Math.sign(below) : 0}px`);
	}

	const run = () => { timer ||= setTimeout(step, 70); };
	function step() {
		timer = undefined;
		if (!ending) at = Math.min(goal, at + Math.max(0.002, (goal - at) * 0.25));
		else if ((ending.tick += 1) > 37) {
			close();
			scene.classList.add('fresh');
			return;
		} else if (ending.failed && ending.tick < 7) at += 0.003;  // It takes a while to notice.
		draw();
		scene.classList.toggle('talking', !ending && at < goal);
		if (ending || at < goal) run();
	}

	function resize() {
		page.width = Math.ceil(innerWidth / PX);
		page.height = Math.ceil(innerHeight / PX);
		page.style.width = `${page.width * PX}px`;
		plan = layout();
		draw();
	}

	const look = () => { if (String(rooms()) !== String(plan?.holes)) resize(); };
	function listen(how) {
		['focusin', 'focusout', 'pointerover', 'pointerout'].forEach((type) => document[how](type, look));
		window[how]('resize', resize);
		window[how]('scroll', resize, true);
	}

	function open() {
		page = Object.assign(document.createElement('canvas'), { className: 'explain-page', ariaHidden: 'true' });
		document.body.append(page);
		scene.classList.add('big');
		at = goal;
		queueMicrotask(() => page && resize());  // The panel may still be hidden when its view opens.
		listen('addEventListener');
		sizes = new ResizeObserver(resize);  // On a second visit the stylesheet comes a moment later.
		sizes.observe(scene.parentElement);
	}

	function close() {
		timer = clearTimeout(timer);
		closing?.disconnect();
		sizes?.disconnect();
		ending = null;
		page = page?.remove();
		listen('removeEventListener');
		scene.className = 'explain';
		scene.removeAttribute('style');
	}

	function build() {
		const path = (rects, name) => `<path class="${name}" d="${rects.map(([x, y, w, h]) => `M${x} ${y}h${w}v${h}h-${w}z`).join('')}"/>`;
		const pixels = (text) => sketch(text, 0, 0, 1.3).flatMap(({ cells }) => cells.map((cell) => [...cell, 1, 1]));
		const small = [0, 0, 17, 17];
		const speech = (down) => `<g class="${down ? 'under' : 'beside'}">${[0, 2].map((i) => path([...frame(small, i), ...tail(small, i, down)], i ? 'fill' : 'line')).join('')}</g>`;
		scene = Object.assign(document.createElement('div'), { className: 'explain', ariaHidden: 'true' });
		scene.innerHTML = `
			<i class="explain-duck"><img src="../../user_files/sprites/front_default/54.png" alt=""><svg viewBox="0 0 34 45">
				<g class="eyes">${path([[7, 12, 1, 1], [18, 13, 1, 1]], 'white')}${path([[7, 12, 1, 1], [18, 13, 1, 1]], 'pupils')}
				<g class="lids">${path([[5, 11, 5, 3], [16, 12, 6, 3]], 'lid')}${path([[5, 14, 5, 1], [16, 15, 6, 1]], '')}</g></g>
				${path(pixels('DUCK'), 'sketch')}${path(pixels(DUCK).filter((_, n) => n % 5 < 3), 'gone')}</svg></i>
			<svg class="explain-start" viewBox="0 0 25 25">${speech(false)}${speech(true)}
				<g class="dots">${[3, 7, 11].map((x) => path([[x, 8, 2, 2]], 'ink')).join('')}</g>${path([[7, 3, 3, 7], [7, 11, 3, 3]], 'ink mark')}</svg>
			<img class="explain-berry" src="../../user_files/sprites/items/oran-berry.png" alt="">`;
		scene.querySelector('img').onerror = ({ target }) => { target.closest('.explain').dataset.plain = ''; };
	}

	window.updateAnimations['developer-explain'] = ({ view, phase, percent }) => {
		const panel = ['source', 'current'].includes(view)
			&& [...document.querySelectorAll('.offer')].find(({ dataset }) => dataset.views.split(' ').includes(view));
		const over = ['done', 'failed'].includes(phase);
		if (panel && ending && over) return;
		const show = panel && page && over && !calm.matches;
		if (scene && !show && (ending || !panel || phase !== 'installing')) close();
		if (!panel) {
			scene = scene?.remove();
			return;
		}
		if (!scene) build();
		if (scene.parentElement !== panel) panel.append(scene);
		scene.dataset.phase = phase;
		if (show) {
			// The pop-up tells the result first. The panel hears about it when that is closed.
			timer = clearTimeout(timer);
			if (phase === 'done') at = 1;
			ending = { failed: phase === 'failed', tick: 0 };
			scene.classList.remove('talking');
			resize();  // The box may have a longer text now.
			const start = () => { if (popup.classList.contains('hidden')) run(); };
			closing = new MutationObserver(start);
			closing.observe(popup, { attributeFilter: ['class'] });
			queueMicrotask(start);
		} else if (phase === 'installing' && percent !== null) {
			goal = calm.matches ? 0.35 : percent / 100;
			if (!page) open();
			else if (at !== goal) run();
		}
	};
})();
