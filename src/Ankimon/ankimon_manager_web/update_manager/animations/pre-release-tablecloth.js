// Pre-release: the ground it stands on changes from day to day. So the whole page lies
// on a checked cloth, and Mr. Rime pulls it out from under everything, exactly as far
// as the install is. Then he folds it over his arm, and it stays there. One pixel of both canvases is
// one pixel of his picture.
(() => {
	'use strict';
	const BEAT = 80, CHECK = 12;  // Milliseconds for one drawing; the size of a check
	const PARTS = `.nav-trigger, .sidebar-nav .px-nav, #section-title, #section-select, #github-link, .px-tab, .pair > .side,
		#update-dialogue, .group .px-heading, .group .px-row > *`;
	const READY = { hat: 0, glove: [21, 41], eyes: '', foot: 0, cane: 0, lean: 0, shaking: false, clink: [], flip: true, spread: 0, sheet: null, fold: false, hint: false };
	// What is different when nothing moves
	const REST = { idle: { hint: true, pulled: 0, heap: 0 }, installing: { spread: 1 }, done: { flip: false, heap: 0, fold: true }, failed: { flip: false, heap: 0.5 } };
	// Without his picture a drawn waiter does the work, with every part in the same place: color, x, y, width, height, opacity.
	const WAITER = `ghost 43 23 9 1,ghost 41 24 13 1,ghost 40 25 15 2,fighting 40 27 15 1,ghost 36 28 21 2,white 37 31 17 6,white 38 37 15 2,white 40 39 11 2,
		fire 37 31 17 6 .35,fire 38 37 15 2 .35,fire 40 39 11 2 .35,black 39 32 2 3,black 47 32 2 3,black 39 36 1 1,black 51 36 1 1,black 40 37 11 1,black 42 38 3 1,
		black 46 38 3 1,ghost 39 42 18 1,ghost 38 43 20 10,white 44 42 8 10,fighting 45 42 2 3,fighting 47 43 2 1,fighting 49 42 2 3,black 47 47 1 1,black 47 50 1 1,
		white 38 53 20 7,ghost 40 60 7 9,ghost 51 60 7 9,steel 36 69 11 1,steel 35 70 12 3,steel 51 69 10 1,steel 51 70 11 3,ghost 58 42 7 2,white 66 39 6 1,white 65 40 8 3,
		white 66 43 6 1,black 68 41 1 2,black 70 41 1 2,ground 68 47 2 26,white 24 39 6 1,white 23 40 8 4,white 24 44 6 1,black 23 41 3 1,black 23 43 3 1,ghost 29 45 4 2`
		.split(',').map((one) => one.trim().split(' '));
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const canvas = (size) => Object.assign(document.createElement('canvas'), size);
	const pen = canvas({ width: 96, height: 96 }).getContext('2d');
	const [back, front] = ['cloth-back', 'cloth-front'].map((className) => canvas({ className, ariaHidden: 'true' }));
	const plain = canvas({ width: 96, height: 96 });
	const rime = new Image();
	const root = document.querySelector('.app-container');
	const modal = document.getElementById('update-modal');
	const stage = { parts: [] };  // The size of the page, what lies on it, and the threads of the cloth
	const act = {};  // What the next drawing shows
	let [goal, before, timer] = [0, '', 0];

	function measure() {
		const tall = innerWidth <= 760;  // Without a sidebar he stands below and pulls the cloth down.
		const px = tall ? 2 : 3;
		const [w, h] = [root.clientWidth, root.clientHeight].map((side) => Math.ceil(side / px));
		for (const one of [back, front]) Object.assign(one, { width: w, height: h }).style.width = `${w * px}px`;
		const light = document.documentElement.dataset.theme === 'light';
		const [page, red, ink] = ['--bg-dark', '--type-fighting', '--text-bright'].map((name) => getComputedStyle(root).getPropertyValue(name).trim());
		const brush = plain.getContext('2d');
		for (const line of [1, 0]) for (const [tone, ...box] of WAITER) {  // First the black line around him
			const [x, y, width, height, share = 1] = box.map(Number);
			const fillStyle = line ? 'black' : getComputedStyle(root).getPropertyValue(`--type-${tone}`).trim() || tone;
			Object.assign(brush, { fillStyle, globalAlpha: line || share }).fillRect(x - line, y - line, width + 2 * line, height + 2 * line);
		}
		const vat = canvas({ width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
		const dye = (...layers) => {
			for (const [fillStyle, globalAlpha] of [[page, 1], ...layers]) Object.assign(vat, { fillStyle, globalAlpha }).fillRect(0, 0, 1, 1);
			return new Uint32Array(vat.getImageData(0, 0, 1, 1).data.buffer)[0];
		};
		// White, pink where one red thread crosses it, and red; each in a fold, flat and in the light. In dark mode it is night.
		const checks = [0, 0.5, 1].map((share) => [['black', light ? 0.12 : 0.34], ['black', 0], ['white', light ? 0.45 : 0.12]]
			.map((fold) => dye(['white', light ? 1 : 0.32], [red, share * (light ? 0.42 : 0.72)], fold)));
		const parts = [...document.querySelectorAll(PARTS)].filter((one) => one.getClientRects().length).map((one) => {
			const { left, top, width, height } = one.getBoundingClientRect();
			return { one, x: Math.round((left + Math.min(60, width / 2)) / px), y: Math.round((top + height / 2) / px) };
		});
		Object.assign(stage, { tall, px, w, h, ink, checks, parts, size: `${root.clientWidth} ${root.clientHeight}`, home: tall ? [(w >> 1) - 50, h - 77] : [-19, h - 78],
			hem: dye(['white', light ? 1 : 0.62]), seam: dye(['white', 0.3], [red, 0.8]), edge: dye(['black', light ? 0.45 : 0.7]) });
	}

	const check = (u, v, crease = 0) => stage.checks[(Math.floor(u / CHECK) & 1) + (Math.floor(v / CHECK) & 1)][crease > 0.5 ? 2 : crease < -0.5 ? 0 : 1];
	function weave(paper, left, top, width, height, thread) {
		const pixels = new Uint32Array(width * height);
		for (let index = 0; index < pixels.length; index += 1) pixels[index] = thread(index % width, Math.floor(index / width));
		const scrap = canvas({ width, height });
		scrap.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(pixels.buffer), width), 0, 0);
		paper.drawImage(scrap, left, top);
	}

	// The cloth while he has hold of it: a is the way it goes from his hand, b runs across it.
	function lay({ pulled, spread, lean }) {
		const { tall, w, h, home } = stage;
		const [gx, gy] = [home[0] + 74 + lean, home[1] + 46];
		const sides = tall ? [gx, w - gx] : [gy, h - gy];
		const far = (tall ? gy : w - gx) + 9;
		const held = Math.min(1, pulled * 7);
		const open = Array.from({ length: far + 200 }, (_, index) => (index > 200
			? 1 - held * Math.exp(-(((index - 200) / (14 + 46 * pulled ** 3)) ** 1.3)) : (1 - held) * Math.exp((index - 200) * held / 6)));
		return (x, y) => {
			const [a, b] = tall ? [gy - y, x - gx] : [x - gx, y - gy];
			const side = sides[b < 0 ? 0 : 1] + 7;
			const n = b / side / open[a + 200];
			if (!(Math.abs(n) < 1)) return null;
			const hem = far * (1 - pulled) + 8 + 26 * Math.sin(Math.PI * pulled) * n * n + 1.5 * Math.sin(n * 13) - a;
			if (hem < -2 || (spread < 1 && Math.hypot(Math.floor(a / CHECK), Math.floor(n * side / CHECK)) * CHECK >= spread * (w + h) * 0.8)) return null;
			return { a, n, u: a + lean + far * pulled, v: n * side, hem, rim: (1 - Math.abs(n)) * side * open[a + 200] };
		};
	}

	// Mr. Rime is cut out of his picture: the hat, the free hand, the legs and the cane move by themselves.
	function dress({ hat, glove, eyes, foot, cane }) {
		const who = document.body.classList.contains('ankimon-sprites-hidden') || (rime.complete && !rime.naturalWidth) ? plain : rime;
		const cut = ([x, y, w, h, dx = 0, dy = 0]) => pen.drawImage(who, x, y, w, h, x + dx, y + dy, w, h);
		const dot = ([from, x, y, w = 1, h = 1]) => pen.drawImage(who, ...from, 1, 1, x, y, w, h);
		const [SKIN, INK, BLUE, SHADE, WHITE, HAIR] = [[43, 35], [42, 37], [31, 46], [37, 46], [42, 57], [44, 26]];
		pen.clearRect(0, 0, 96, 96);
		pen.imageSmoothingEnabled = false;
		[[20, 60, 30, 16, 0, foot === 1 ? -3 : 0], [50, 60, 13, 16, 0, foot === 2 ? -3 : 0], [20, 17, 56, 21], [35, 38, 28, 22], [60, 38, 16, 8, cane], [63, 46, 13, 30, cane]].forEach(cut);
		if (cane) dot([BLUE, 60, 42, cane, 2]);
		if (hat) {
			const more = who === plain ? 4 : 0;  // The drawn waiter has a wider head.
			pen.clearRect(35, 22, 23, 9);
			[[INK, 43, 24, 9, 7], [INK, 41, 25, 13, 6], [INK, 40, 27, 15, 5], [SKIN, 43, 25, 9, 7], [SKIN, 41, 27, 13, 5]].forEach(([from, x, y, w, h]) => dot([from, x - more, y, w + more, h]));
			[[HAIR, 46, 22, 1, 3], [HAIR, 48, 21, 1, 4]].forEach(dot);
			cut([35, 22, 23, 9, 1, -hat]);
		}
		if (eyes) for (const [x, y, way] of [[37, 32, 1], [46, 31, -1]]) {
			dot([eyes === 'wide' ? INK : SKIN, x, y, 6, 7]);
			if (eyes === 'wide') [[WHITE, x, y, 6, 6], [INK, x + 1, y + 2, 2, 3]].forEach(dot);
			else [0, 1, 2, 1, 0].forEach((dx, dy) => dot([INK, x + 2 + way * (dx - 1), y + 1 + dy, 2, 1]));
		}
		// A hand above the shoulder has its elbow outside, clear of his face.
		const joints = [[36, 46], ...(glove[1] < 29 ? [[29, 40]] : []), [glove[0] + 8, glove[1] + 7]];
		for (const [tone, down] of [[SHADE, 1], [BLUE, 0]]) joints.slice(1).forEach(([x, y], index) => {
			const [fromX, fromY] = joints[index];
			for (let way = 0; way <= 1; way += 1 / 32) dot([tone, Math.round(fromX + (x - fromX) * way), Math.round(fromY + (y - fromY) * way) + down, 2, 2]);
		});
		pen.drawImage(who, 22, 38, 11, 9, ...glove, 11, 9);
	}

	function paint() {
		const { home, tall, w, h, hem, seam, edge } = stage;
		const { flip, lean, heap, pulled, spread } = act;
		const at = lay(act);
		const [below, ink] = [back, front].map((one) => one.getContext('2d'));
		for (const paper of [below, ink]) paper.clearRect(0, 0, w, h);
		if (spread) weave(below, 0, 0, w, h, (x, y) => {
			const spot = at(x, y);
			if (!spot || spot.hem < 0) return spot ? edge : 0;
			if (spot.hem < 2 || (spot.rim < 2 && pulled)) return hem;
			if (Math.floor(spot.hem) === 4 && Math.floor(spot.v) % 4 < 2) return seam;
			const folds = 1.5 * Math.sin(spot.n * 26 + 1.3 * Math.sin(spot.a / 19)) * Math.exp(-spot.a / 50) + Math.sin(spot.hem / 4) * Math.exp(-spot.hem / 13);
			const crease = folds * Math.min(1, pulled * 6);
			return check(spot.u + crease * 2, spot.v, crease);
		});
		// Idle: a corner of the page is loose, and somebody already has hold of it.
		if (act.hint) weave(ink, 0, h - 34, w, 34, (x, y) => {
			const deep = (tall ? 17 - Math.abs(x - home[0] - 82) : 34 - x) - (33 - y);
			return deep < 0 ? 0 : deep < 2 ? hem : deep === 4 && x % 4 < 2 ? seam : check(x + 5, y + 2);
		});
		dress(act);
		const [left, top] = [Math.round(act.x), Math.round(act.y)];
		if (flip) ink.setTransform(-1, 0, 0, 1, 2 * left + 96, 0);
		for (let y = 0; y < 96; y += 1) ink.drawImage(pen.canvas, 0, y, 96, 1, left + Math.round(lean * Math.max(0, 74 - y) / 32) * (flip ? -1 : 1), top + y, 96, 1);
		ink.resetTransform();
		// In front of him, by its two upper corners
		if (act.sheet) {
			const [width, height] = act.sheet;
			weave(ink, left + 48 - (width >> 1), top + 42, width, height, (x, y) => {
				const deep = Math.min(x, y, width - 1 - x, height - 1 - y);
				return !deep ? edge : deep < 3 ? hem : deep === 4 && (x + y) % 4 < 2 ? seam : check(x * 1.6, y * 1.6, Math.sin(x * 0.5 + y * 0.08));
			});
		}
		// Folded over his arm, as a waiter has it: two layers, each with a corner down
		if (act.fold) weave(ink, left + (flip ? 23 : 56), top + 41, 17, 28, (x, y) => {
			const end = (x < 9 ? 19 : 25) - (x % 9 >> 1) - y;
			if (end < 0 || (!y && x % 16 === 0)) return 0;
			return !end || x === 9 || x % 16 === 0 ? edge : end < 3 ? hem : end === 4 && x % 2 ? seam : check(x * 2, y * 2, y < 2 ? 1 : x % 9 === 1 ? -1 : 0);
		});
		if (heap) weave(ink, home[0] + 6, h - 48, 84, 48, (x, y) => {
			const deep = (4 + 30 * heap) * (1 - (Math.abs(x - 42) / (24 + 16 * heap)) ** 2.6) * (1 + 0.13 * Math.sin(x * 0.42 + heap * 9)) - (48 - y);
			const crease = Math.sin(x * 0.42 + 2.4 * Math.sin(y * 0.16 + heap * 9)) + 0.5 * Math.sin(y * 0.6 - x * 0.2);
			return deep <= 0 ? 0 : deep < 1 ? edge : deep < 2.5 ? hem : check(x * 1.4 + 7 * Math.sin(y * 0.23), y * 1.5 + 6 * Math.sin(x * 0.25) + heap * 60, crease);
		});
		ink.fillStyle = stage.ink;
		for (const [x, y] of act.clink) ink.fillRect(x, y, 1, 1);
		// What lies on the cloth rattles while he pulls, and hops once when the cloth is gone from under it.
		act.beat = (act.beat || 0) + 1;
		stage.parts.forEach((part, index) => {
			const on = spread > 0 && at(part.x, part.y)?.hem > 0;
			const beat = act.beat + index;
			const [dx, dy] = part.one.id === 'update-dialogue' ? [0, beat % 4 >> 1] : [beat * 7 % 3 - 1, beat * 5 % 3 - 1];  // The box has to be read.
			part.one.style.translate = still.matches ? '' : part.on === !on ? '0 -4px' : on && act.shaking ? `${dx}px ${dy}px` : '';
			part.one.classList.toggle('on-cloth', on);
			part.on = on;
		});
	}

	// A scene is a row of drawings. Each yield is one of them, held for as many beats as it says.
	function run(scene) {
		clearTimeout(timer);
		const { value, done } = scene.next();
		paint();
		timer = done ? 0 : setTimeout(run, BEAT * (value || 1), scene);
	}
	function* show(...poses) { for (const one of poses) yield void Object.assign(act, one); }

	function* enter() {
		const { tall, home: [x, y] } = stage;
		Object.assign(act, READY, { pulled: 0, heap: 0 });
		for (let n = 7; n >= 0; n -= 1) yield* show({ x: tall ? x : x - n * 8, y: tall ? y + n * 8 : y, foot: n && n % 2 + 1, spread: 1 - n / 8 });
		yield 2;
		yield* pull();
	}

	// One heave after another, until he has caught up with the install
	function* pull() {
		while (goal - act.pulled > 0.002) {
			for (const lean of [2, -2, -6, -9]) {
				act.heap = act.pulled = Math.min(goal, act.pulled + Math.max(0.004, (goal - act.pulled) / 2));
				yield* show({ lean, eyes: lean < 0 ? 'shut' : '', shaking: true });
			}
			yield* show({ lean: -7, eyes: '', shaking: false }, { lean: -3 }, { lean: 0 });
		}
	}

	function* tiptoe(x, y, steps) {
		const [dx, dy] = [(x - act.x) / steps, (y - act.y) / steps];
		for (let n = steps - 1; n >= 0; n -= 1) yield* show({ x: x - dx * n, y: y - dy * n - (n % 2 ? 3 : 0), foot: n && n % 2 + 1, lean: n % 2 ? 2 : 0 });
	}

	const tip = (hat) => ({ hat, glove: [27, 22 - hat] });  // His hat

	function* bow() {
		yield* show({ lean: -9, eyes: 'shut' }, {}, {}, { pulled: 1.1, heap: 0.7, lean: -4, eyes: '' }, { pulled: 1.2, heap: 0.35, lean: 4 }, { pulled: 1.3, heap: 0.1, lean: 7 });
		Object.assign(act, READY, { heap: 0 });
		for (const sheet of [[50, 34], [50, 17], [25, 17]]) { act.sheet = sheet; yield 2; }
		Object.assign(act, READY, REST.done, { flip: true });
		yield 3;  // Nothing has moved.
		yield* show(...[2, 6, 10, 10, 10].map(tip));
		// The last letter of the title falls over with a tiny clink.
		const title = stage.title = [...document.querySelectorAll('#section-title, .nav-trigger h1')].filter((one) => one.getClientRects().length).pop();
		const letter = Object.assign(document.createElement('span'), { className: 'cloth-letter', textContent: title.textContent.slice(-1) });
		title.replaceChildren(title.textContent.slice(0, -1), letter);
		const { right, top, height } = letter.getBoundingClientRect();
		const [x, y] = [right, top + height * 0.78].map((side) => Math.round(side / stage.px));
		const clink = [[9, -4], [10, -4], [11, -4], [8, -8], [9, -9], [10, -10], [4, -9], [4, -10], [4, -11], [0, -8], [-1, -9], [-2, -10]].map(([dx, dy]) => [x + dx, y + dy]);
		const turn = (degrees, pose = {}) => { letter.style.rotate = `${degrees}deg`; return show(pose); };
		for (const degrees of [12, 40, 90, 78, 90]) yield* turn(degrees, degrees > 40 ? { eyes: 'wide', clink } : {});
		act.clink = [];
		yield 3;
		Object.assign(act, READY, REST.done);
		yield* tiptoe(x - 16, y - 32, 8);
		for (const degrees of [64, 28, 0]) yield* turn(degrees, { glove: [24 - degrees / 9, 30 - degrees / 12] });
		for (let n = 0; n < 9; n += 1) yield* show({ glove: [n === 4 || n === 5 ? 25 : 22, 27 + n % 2] });  // Just in case
		tidy();
		act.glove = READY.glove;
		yield* tiptoe(...stage.home, 7);
		yield 3;
		// Where was he? This time nothing falls over.
		yield* show(...[2, 6, 10].map(tip), { lean: 3, eyes: 'shut' });
		yield 4;
		yield* show({ lean: 0, eyes: '' }, ...[6, 2].map(tip), { hat: 0, glove: READY.glove });
	}

	function* snag() {
		yield* show(...[-6, -9, -11, -9, -12].map((lean) => ({ lean, eyes: 'shut', shaking: true })));
		const { pulled } = act;
		const drag = pile();
		for (const way of [0.04, 0.16, 0.36, 0.64, 1]) {
			drag(way);
			yield* show({ pulled: pulled + (1.3 - pulled) * way, heap: Math.max(act.heap, way), lean: Math.round(12 * way - 10), eyes: 'wide', hat: Math.ceil(way * 10) });
		}
		Object.assign(act, READY, REST.failed, { heap: 1, eyes: 'wide' });
		yield 5;
		act.eyes = '';
		for (const flip of [false, true, false]) { act.flip = flip; yield 5; }
		// Three pushes with the cane, and everything is back in its place.
		const [x, y] = stage.home;
		for (const [way, cane, step] of [[0.9, 0, 0], [0.62, 6, 6], [0.58, 2, 10], [0.3, 7, 16], [0.26, 2, 20], [0.05, 8, 26], [0, 4, 26]]) {
			drag(way);
			yield* show({ cane, x: x + step, foot: step % 4 ? 1 : 0, lean: cane > 4 ? 4 : 0, heap: 0.5 + way / 2 });
		}
		tidy();
		act.cane = 0;
		yield* tiptoe(x, y, 4);
	}

	// Copies of the panels and the arrow can leave the page's own frame. They fall in a heap around him, and the arrow points at him.
	function pile() {
		const { tall, px, home: [x, y] } = stage;
		const [middle, floor] = [(x + 48) * px, stage.h * px];
		const pair = document.querySelector('.pair');
		const { left, top, width } = pair.getBoundingClientRect();
		const copy = stage.pile = Object.assign(pair.cloneNode(true), { className: 'pair cloth-pile', inert: true });
		for (const one of copy.querySelectorAll('[id]')) one.removeAttribute('id');
		Object.assign(copy.style, { left: `${left}px`, top: `${top}px`, width: `${width}px` });
		root.insertBefore(copy, front);
		pair.style.opacity = 0;
		const places = tall ? [[middle - 16, floor - 66, -7], [middle, y * px + 26, 0], [middle + 14, floor - 36, 6]]
			: [[middle + 4, floor - 230, 72], [middle, y * px + 26, 90], [middle + 150, floor - 120, -26]];
		const things = [...copy.children].filter((one) => one.getClientRects().length).map((one, index) => [one, one.getBoundingClientRect(), ...places[index]]);
		return (way) => things.forEach(([one, box, toX, toY, turn]) => {
			one.style.translate = `${Math.round((toX - box.left - box.width / 2) * way)}px ${Math.round((toY - box.top - box.height / 2) * way)}px`;
			one.style.rotate = `${Math.round(turn * way)}deg`;
		});
	}

	// Every part of the page is back as it was.
	function tidy() {
		stage.pile?.remove();
		document.querySelector('.pair').style.opacity = '';
		if (stage.title) stage.title.textContent = stage.title.textContent;
		stage.title = stage.pile = null;
		for (const { one } of stage.parts) { one.style.translate = ''; one.classList.remove('on-cloth'); }
	}
	function stop() {
		timer = clearTimeout(timer) || 0;
		closed.disconnect();
		tidy();
	}
	function rest() {
		stop();
		measure();
		const [x, y] = stage.home;
		Object.assign(act, READY, { x, y }, REST[before]);
		if (before === 'installing') act.heap = act.pulled = goal;
		if (before === 'idle') Object.assign(act, stage.tall ? { y: stage.h - 40 } : { x: -64 });
		paint();
	}

	const resized = new ResizeObserver(() => { if (`${root.clientWidth} ${root.clientHeight}` !== stage.size) rest(); });
	const changed = new MutationObserver(() => { if (!timer) rest(); });  // The theme, or sprites that are hidden
	// The result opens a pop-up over the page. He waits behind it, with the last corner in his hand.
	const look = () => {
		if (!modal.classList.contains('hidden') || !['done', 'failed'].includes(before)) return;
		closed.disconnect();
		run(before === 'done' ? bow() : snag());
	};
	const closed = new MutationObserver(look);

	window.updateAnimations['pre-release-tablecloth'] = ({ view, phase, percent }) => {
		const last = before;
		before = view === 'pre-release' && REST[phase] && (last || ['idle', 'installing'].includes(phase)) ? phase : '';
		if (!before && last) {
			stop();
			resized.disconnect();
			changed.disconnect();
			back.remove();
			front.remove();
		}
		if (!before || (phase === last && phase !== 'installing')) return;
		if (percent !== null || phase !== last) goal = still.matches ? Math.floor(percent / 25) / 4 : percent / 100;
		if (!last) {
			root.append(back, front);
			resized.observe(root);
			changed.observe(document.documentElement, { attributeFilter: ['data-theme'] });
			changed.observe(document.body, { attributeFilter: ['class'] });
		}
		if (still.matches || !last || phase === 'idle') return rest();
		if (phase === last) {
			if (!timer && (goal - act.pulled >= 0.02 || goal === 1)) run(pull());
			return;
		}
		stop();
		measure();
		if (phase === 'installing') return run(enter());
		if (phase === 'done') act.pulled = act.heap = 1;
		Object.assign(act, READY, { spread: 1 });
		paint();
		closed.observe(modal, { attributeFilter: ['class'] });
		queueMicrotask(look);
	};
	rime.onload = rime.onerror = () => { if (before && !timer) paint(); };
	rime.src = '../../user_files/sprites/front_default/866.png';
})();
