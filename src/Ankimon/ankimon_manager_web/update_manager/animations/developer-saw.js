/* Developer: a side branch grows out of the page. Aipom sits on the far end of it and
   saws through the wood between itself and the page. Cartoon rules apply: when the saw
   is through, the branch stays up and everything else falls. */
(() => {
	'use strict';
	// One letter is one pixel, and its color is a stack of layers from developer-saw.css.
	const INK = {
		k: 'black', W: 'white', A: 'fur blue', L: 'fur blue light', D: 'fur blue dim', C: 'skin pale', c: 'skin pale dim', m: 'red dim',
		b: 'bark', h: 'bark light', d: 'bark dim', S: 'steel', s: 'steel dim', r: 'red', l: 'leaf', v: 'leaf dim', n: 'mark',
	};
	const ART = {
		head: '..............kk/.....kkk.....kLLk......kkk/...kkLLLk....kLLk.....kLLLkk/..kLLLLLAk..kkLAk....kALLLLLk/.kLLLLLAAAkkLLAkkkkkkAAALLLLAk/.kLLAAAAAAkLLLLLLLLLLAAAAAAAAk/.kLAAcccAALLLLLLLLLLLLAAcccAAk/.kAAcCCCcALLLLLLLLLLLLAcCCCcAk/.kAAcCCCcAACCCLLLLCCCAAcCCCcDk/..kAAcCCcACCCCCLLCCCCCAcCCcADk/..kDAAccAACCCCCCCCCCCCAAccADk/...kDAAAAACCCCCCCCCCCCAAAADDk/....kkDDAACCCCCCCCCCCCAADDkk/......kkAACCCCCCCCCCCCAAkk/.......kACCCCCCCCCCCCCCAk/.......kcCCCCCCCCCCCCCCck/........kcCCCCCCCCCCCCck/.........kkccccccccccckk/...........kkkkkkkkkkk',
		body: '.kAAAAAAAAk/kAACCCCCCAAk/kALCCCCCCADk/kALCCCCCCADk/kALCCCCCCADk/kAACCCCCCADk/kAAACCCCADDk/kAAAAAAAADDk/kDAAAAAADDDk/.kkkkkkkkkk',
		foot: '.kkkk/kCCCCk/kCCCck/.kkkk', hand: '.kk/kCCk/kCck/.kk', palm: 'kk.k.k/kCkCkCk/kCCCCCk/.kCCck/..kkk',
		fist: '.kkkkkk/kCCCCCCk/kCkCkCkk/kCcCcCck/kccccck/.kkkkk', open: '...kkkk/.kkCCCCkk/kCCCCCCCck/kCCkCCkCck/kCCkCCkCck/.kkkCckkk/...kkk',
		grip: '..kkkkk/.krrrrrk/krrkkkrrk/krk...krk/krrkkkrrk/.krrrrrk/..kkkkk',
		happy: '..kkk....kkk/.kkkkk..kkkkk/kk...kkkk...kk', wide: '.WWWW...WWWW/WWWWWW.WWWWWW/WWkkWW.WWkkWW/WWkkWW.WWkkWW/.WWWW...WWWW',
		down: '.WWWW...WWWW/WWWWWW.WWWWWW/WWWWWW.WWWWWW/WkkWWW.WkkWWW/.kkW....kkW', away: '.WWkk...WWkk/WWWkkW.WWWkkW/WWWWWW.WWWWWW/WWWWWW.WWWWWW/.WWWW...WWWW',
		shut: 'kkkkk..kkkkk/.ccc....ccc',
		grin: 'kkkkkkkkkk/kWWSWWSWWk/.kWWSWWWk/..kkkkkk', oh: '.kk/kmmk/kmmk/.kk', flat: 'kkkkkk', blow: '.kkk/kmmk/.kkk', wry: '......kk/kkkkkk',
		note: '..nnnnn/..n...n/..n...n/nnn.nnn/nnn.nnn', ask: '.nnnn/nn..nn/....nn/..nnn/..nn/./..nn', dots: 'nn..nn..nn/nn..nn..nn', tooth: '.W/SSS',
		bang: 'n....n....n/.n...n...n/..n.....n/././nn.......nn/././..n.....n/.n...n...n/n....n....n',
		sprig: '.......kkkkkk/......kllllllk/.....klllvvllk/....bkvvvlllk/...bb.kkkkkk.kkkk/..bb.......kllllk/bbb......bbklvvllk/bbbbbbbbbb.kvllllk/.b..bb......kkkkk/.....bb.kkkk/......bkllllk/.......kvvlllk/.......kkvvvk/.........kkk',
		twig: '.kkkkk/klllllk/kvvllllk.kkk/.kkvvvlkklllk/....kkbklllvk/......bkvvkk/......bbkk/......bb/......bb',
		puff: '......ssss....sss/...ssSSSSs..sSSSss/..sSSSSSSSssSSSSSSs/.sSSSSSSSSSSSSSSSSSs/sSSSSSSSSSSSSSSSSSSSs/sSSSSSSSSSSSSSSSSSSSs',
	};
	const PLACE = { happy: [9, 9], shut: [10, 10], grin: [10, 13], oh: [13, 13], blow: [11, 13], flat: [12, 15], wry: [12, 14] };
	const THICK = 12;   // Of the branch, in pixels of the picture
	const GROUND = 21;  // From the top of the branch down to the panels
	const TICK = 100;
	const SHOW = 3100;
	const STROKE = [0, 1, 2, 3, 2, 1];
	const HANG = [[42, -2], [54, -3], [54, 13]];  // The tail when it holds nothing
	// A place for each grain of sawdust, one for each percent.
	const HEAP = Array.from({ length: 333 }, (_, n) => [n % 37 - 18, Math.floor(n / 37)])
		.sort(([a, b], [c, d]) => b * 2.2 + Math.abs(a + 0.3) - d * 2.2 - Math.abs(c + 0.3));
	const main = document.querySelector('.main-content');
	const popup = document.getElementById('update-modal');
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const skip = () => show.forEach((one) => one.finish());
	const resize = new ResizeObserver(() => { skip(); place(); draw(); });
	const closed = new MutationObserver(() => perform());

	let page = null;   // What falls: the trunk, the stub and the sawdust
	let scene = null;  // What doesn't: Aipom, the saw and the far end of the branch
	let size = { stub: 60, end: 88, floor: 300, hold: 64 };  // Wood left and right of the cut, down to the window's edge, and to the saw behind his back
	let count = 0;     // Ticks since the install began
	let busy = 0;      // Ticks of sawing that the last bit of progress is good for
	let [state, timer, reached, waiting, show] = [null, 0, 0, false, []];

	// The last pixel in a place is the one on top. One path for each color.
	function paint(svg, picture) {
		const cells = new Map();
		picture((x, y, ink) => cells.set(`${x} ${y}`, ink));
		const paths = {};
		cells.forEach((ink, at) => { paths[ink] = `${paths[ink] || ''}M${at}h1v1h-1z`; });
		svg.innerHTML = Object.entries(paths).map(([ink, d]) => INK[ink].split(' ').map((layer) => `<path class="${layer}" d="${d}"/>`).join('')).join('');
	}
	const art = (put, name, left, top, turned) => ART[name].split('/').forEach((row, y) => [...row].forEach((ink, x) => {
		if (ink !== '.') turned ? put(left + y, top - x, ink) : put(left + x, top + y, ink);
	}));

	// Arms, legs and the tail: a bent line, lit from above.
	function limb(put, [from, bend, to], thick = 2) {
		const cells = new Set();
		for (let n = 0; n <= 1; n += 0.025) for (let m = 0; m < thick * thick; m += 1) {
			const [x, y] = [0, 1].map((axis) => Math.round(from[axis] * (1 - n) ** 2 + 2 * bend[axis] * (1 - n) * n + to[axis] * n ** 2));
			cells.add(`${x + m % thick} ${y + Math.floor(m / thick)}`);
		}
		const all = [...cells].map((cell) => cell.split(' ').map(Number));
		all.forEach(([x, y]) => [[x - 1, y], [x + 1, y], [x, y - 1], [x, y + 1]].forEach((at) => put(...at, 'k')));
		all.forEach(([x, y]) => put(x, y, !cells.has(`${x} ${y - 1}`) ? 'L' : thick > 2 && !cells.has(`${x} ${y + 1}`) ? 'D' : 'A'));
	}

	// The saw points along (dx, dy) and hangs down from that line, teeth below.
	function saw(put, [x, y, dx, dy, teeth]) {
		for (let n = 0; n < 23; n += 1) {
			const [left, top, deep] = [x + n * dx, y + n * dy, n > 21 ? 4 : 6 - (n >> 3)];
			const tooth = n < 21 && Math.floor(n / 3) < teeth && 2 - n % 3;
			for (let m = -1; m <= deep + (tooth > 0); m += 1) put(left, top + m, m < 0 || n > 21 || m >= deep + tooth ? 'k' : m ? 'S' : 'W');
		}
		art(put, 'grip', x - (dx < 0 ? 0 : 8), y - (dy > 0 ? 3 : dy ? -1 : 0));
	}

	function aipom(put, { eyes = 'happy', mouth = 'grin', head = [0, 0], listens, arms = [[36, -1], [49, -3]], shrugs, swing = 0 }) {
		[[34, 33 - swing], [41, 41 + swing]].forEach(([hip, foot]) => {
			limb(put, [[hip, -1], [hip, 4], [foot, 7]]);
			art(put, 'foot', foot - 2, 8);
		});
		art((x, y, ink) => put(x + (listens ? Math.floor(y / 2) : 0), y, ink), 'body', 31, -9);
		arms.forEach(([x, y], side) => {
			limb(put, [[side ? 41 : 31, -8], shrugs ? [side ? 48 : 25, -2] : [side ? 47 : x < 30 ? 24 : 28, side ? -8 : -4], [x, y - 1]]);
			art(put, shrugs ? 'palm' : 'hand', x - (shrugs ? 2 : 1), y - (shrugs ? 5 : 1));
		});
		// With one ear on the wood, the whole head lies on its side.
		const [left, top] = listens ? [14, 2] : [22 + head[0], -28 + head[1]];
		['head', eyes, mouth].forEach((name, layer) => {
			const [x, y] = layer ? PLACE[name] || [10, 8] : [0, 0];
			art(put, name, left + (listens ? y : x), top + (listens ? -x : y), listens);
		});
	}

	// Is there wood? The page has everything left of the cut, at 0, and the rest stays up.
	const wood = ({ tip, cut, broken }) => (x, y) => {
		const at = x + size.stub;
		if (y < 0 || y >= GROUND || x >= tip || (x > -1 && x < 2 && (broken || y < cut))) return false;
		if (y < THICK) return at >= ([5, 3, 2, 1, 1][y] || 0) && y < THICK - Math.max(0, Math.floor((x - 48) / (size.end - 48) * 6));
		const root = [1, 2, 4][y - GROUND + 3] || 0;
		return x < 0 && at >= -root && at < 13 + root + ([6, 4, 2, 1, 1][y - THICK] || 0);
	};

	// Bark: light from above, an outline and some grain.
	function bark(put, tree, from, to) {
		const inside = wood(tree);
		for (let y = 0; y < GROUND; y += 1) for (let x = from; x < to; x += 1) {
			if (!inside(x, y)) continue;
			const edge = !inside(x, y - 1) || !inside(x, y + 1) || !inside(x - 1, y) || !inside(x + 1, y);
			const grain = y % 3 === 1 && (x * 3 + y * 11 + (x >> 4) * 7 + 9000) % 23 < 9;
			const knot = [-52, -26, 12, 60].some((at) => Math.abs(x - at) + Math.abs(y - 5) * 2 === 4);
			put(x, y, edge ? 'k' : !inside(x, y - 2) ? 'h' : !inside(x, y + 2) || grain || knot ? 'd' : 'b');
		}
		// Fresh wood shows where the saw has been.
		for (let y = 1; y < (tree.broken ? THICK - 1 : tree.cut); y += 1) {
			(tree.broken ? [-3, -2, -1, 2, 3, 4] : [-1, 2]).filter((x) => x >= from && x < to)
				.forEach((x) => put(x, y, Math.abs(x - 0.5) > 3 ? 'k' : (y * 5 + x) % 4 ? 'C' : 'c'));
		}
		if (tree.seam) for (let y = 0; y < THICK; y += 1) if (from < 2 && to > 1) put(y % 4 > 1 ? 1 : 0, y, 'k');
	}

	function draw() {
		if (!state) return;
		const pose = { cut: Math.floor(reached * (THICK - 1) / 100), tip: size.end, ...moment() };
		const { blade, tail, thrown, marks = [], bounce = 0, up = 0, left = 7, tick } = pose;
		paint(page, (put) => {
			art(put, 'twig', 3 - size.stub, -8);
			bark(put, pose, -size.stub - 5, Math.min(0, pose.tip));
			if (pose.tip < 0) art(put, 'sprig', pose.tip - 1, -4);
			HEAP.slice(0, reached).forEach(([x, y]) => put(x, GROUND - 1 - y, ((x * 31 + y * 17) ^ (x * y)) & 3 ? 'C' : 'c'));
		});
		paint(scene, (put) => {
			if (pose.tip < 0) return;
			const low = (x, y, ink) => put(x, y + bounce, ink);
			const seat = (x, y, ink) => low(x, y - up, ink);
			if (tail !== HANG) limb(put, tail, 3);
			if (blade) saw(put, blade);
			if (tail !== HANG) art(put, 'fist', tail[2][0] - 2, tail[2][1] - 2);
			bark(low, pose, 0, pose.tip);
			art(low, 'sprig', pose.tip - 2, -5);
			// The blade comes out of the wood on this side of the branch.
			if (blade && blade[3] > 0) saw((x, y, ink) => { if (x < 2) put(x, y, ink); }, blade);
			if (pose.dust) [0, 1, 2, 3].forEach((n) => {
				const y = pose.cut + (count * 3 + n * 5) % 16;
				if (y < GROUND) put((n * 5 + count) % 7 - 3, y, n % 2 ? 'C' : 'c');
			});
			for (let n = 0; n < 7 - left; n += 1) art(put, 'tooth', 6 - n * 6 - (n > 0) * 4, Math.min(GROUND - 2, 4 + Math.floor((tick - n * 1.4) * 4)));
			if (tail === HANG) limb(seat, tail, 3);
			if (tail === HANG) art(seat, 'open', 51, 12);
			if (thrown) saw(put, thrown);
			aipom(seat, pose);
			marks.forEach(([name, x, y]) => art(put, name, x, y));
		});
	}

	// The tail holds the saw: down with the cut, to and fro along the blade.
	function sawing(stroke, more = {}) {
		const [x, y] = [9 + stroke * 2, Math.floor(reached * (THICK - 1) / 100) - 14 - stroke * 2];
		return { blade: [x, y, -1, 1, 7], tail: [[32, -5], [19, 5], [x + 6, y]], head: [0, stroke > 1 ? 1 : 0], ...more };
	}

	// What Aipom does right now, and where the saw is.
	function moment() {
		const sprout = Math.min(-1, 20 - size.stub);
		const tick = show.length ? Math.floor(show[0].currentTime / TICK) : 99;
		if (state.phase === 'installing' || waiting) {
			if (still.matches) return sawing(0);
			const tip = Math.min(size.end, Math.round(sprout + (count + 1) / 7 * (size.end - sprout)));
			if (count < 11) return { tip, tail: HANG, eyes: 'wide', up: [99, 99, 99, 99, 99, 99, 44, 26, 10, 0, 2][count], cut: 0 };
			return sawing(busy ? STROKE[count % 6] : 0, { dust: busy, swing: busy ? 1 - (count >> 2) % 2 * 2 : 0 });
		}
		return state.phase === 'done' ? finished(tick) : state.phase === 'failed' ? failed(tick) : { tip: sprout, cut: 0 };
	}

	function finished(tick) {
		const proud = { broken: true, blade: [11, -14, -1, -1, 7], tail: [[32, -5], [22, 1], [15, -11]] };
		if (tick < 3) return sawing(3, { broken: true, marks: [['bang', -4, -1]] });
		if (tick < 10) return proud;
		if (tick < 12) return { ...proud, eyes: 'wide' };
		const puff = tick < 18 ? [['puff', 6, size.floor - [2, 5, 7, 6, 4, 2][tick - 12]]] : [];
		if (tick < 16) return { ...proud, eyes: 'down', mouth: 'oh', head: [-3, 2], marks: puff };
		const hidden = { broken: tick < 28, seam: true, cut: 0, blade: [size.hold, -6, 1, 0, 7], tail: [[42, -5], [size.hold - 14, -1], [size.hold - 8, -4]] };
		if (tick < 19) return { ...hidden, eyes: 'wide', mouth: 'flat', marks: [...puff, ['dots', 7, -20]] };
		const beat = tick > 30 ? 1 : (tick - 19 >> 1) % 4;
		return { ...hidden, eyes: 'away', mouth: 'blow', bounce: tick === 28 ? 1 : 0,
			marks: [tick === 28 || tick === 29 ? ['bang', -4, -1] : ['note', 12 - beat, -14 - beat * 4]] };
	}

	function failed(tick) {
		const left = Math.max(0, 7 - Math.ceil(tick / 1.4));
		const gone = { tick, left };
		if (tick < 14) {
			const pose = sawing(STROKE[tick % 6], gone);
			pose.blade[4] = left;
			return tick < 10 ? pose : { ...pose, eyes: 'wide', mouth: 'flat' };
		}
		const run = Math.min(4, tick - 14) * 4;
		if (tick < 19) return { ...gone, blade: [15, -14, -1, 0, 0], tail: [[32, -5], [26, 2], [20, -12]], eyes: 'down', mouth: 'flat', head: [-1, 1], arms: [[13 - run, -6], [49, -3]] };
		if (tick < 25) return { ...gone, tail: HANG, listens: true, eyes: tick < 23 ? 'shut' : 'wide', mouth: 'flat', arms: [[28, -2], [49, -3]] };
		const way = (tick - 24) / 6;
		const turn = [[-1, -1], [1, -1], [1, 0], [1, 1]][tick % 4];
		if (way < 1) return { ...gone, tail: HANG, eyes: 'shut', mouth: 'wry', thrown: [Math.round(16 + way * (size.hold - 17)), Math.round(-14 - 44 * way * (1 - way) + way * 8), ...turn, 0] };
		return { ...gone, tail: HANG, blade: [size.hold, -6, 1, 0, 0], eyes: 'wide', mouth: 'wry', shrugs: true, arms: [[20, -9], [50, -8]], marks: [['ask', 10, -26]] };
	}

	// Right of the tabs, over the panels and left of the button in the header.
	function place() {
		const box = (selector) => [...main.querySelectorAll(selector)].filter((element) => element.offsetWidth).pop()?.getBoundingClientRect();
		const [tab, star, pair, offer, home] = [box('.section-tabs button'), box('#github-link'), box('.pair'), box('.side.offer'), main.getBoundingClientRect()];
		let panel = box('.side:not(.offer)');
		if (![tab, panel, star, pair, offer].every(Boolean)) return;
		// Three tabs leave no room for it in a small window. There it grows out of the lower panel.
		const low = tab.right > pair.right - 150;
		main.classList.toggle('sawn-low', low);
		if (low) panel = offer;
		const root = Math.round(low ? pair.right - 182 : tab.right + 8);
		const cut = Math.round(Math.max(root + 26, Math.min(root + 170, panel.right - 32, star.left - 108)));
		const top = Math.round(panel.top + main.querySelector('.content-scroll').scrollTop) - GROUND * 2;
		size = { stub: (cut - root) >> 1, end: Math.min(88, (pair.right - cut - 36) >> 1), floor: (innerHeight - top) >> 1, hold: low ? 52 : 64 };
		page.style.translate = `${cut - Math.round(home.left)}px ${top - Math.round(home.top)}px`;
		scene.style.translate = `${cut}px ${top}px`;
	}

	// Out of the bottom of the window, and back up from below, heave by heave.
	function fall(element, late, lean) {
		const far = innerHeight + 60;
		const at = (time, y, turn = 0) => ({ offset: time / SHOW, transform: `translateY(${Math.round(y)}px) rotate(${turn * lean}deg)`, easing: 'step-end' });
		const frames = [at(0, late ? 0 : 4)];
		for (let n = 0; n < 11; n += 1) frames.push(at(500 + late + n * 45, 4 + far * (n / 10) ** 2, n * 0.4));
		[0.78, 0.7, 0.66, 0.66, 0.44, 0.36, 0.32, 0.32, 0.12, 0.05, 0.02, 0.02, -0.01, 0].forEach((part, n) => {
			frames.push(at(1950 + late / 2 + n * 60, far * part, n > 11 ? 0 : (n >> 2) % 2 ? 1 : -1));
		});
		return element.animate([...frames, at(SHOW, 0)], { duration: SHOW });
	}

	function perform() {
		if (!waiting || !popup.classList.contains('hidden')) return;
		stop();
		if (!still.matches) {
			show = state.phase === 'done' ? [fall(main, 0, 1), fall(document.querySelector('.sidebar'), 300, -1)] : [scene.animate([], { duration: 3200 })];
			show[0].finished.then(stop, () => {});
			timer = setInterval(draw, TICK / 2);
			// Whoever wants to go on gets the page back at once.
			['pointerdown', 'keydown'].forEach((name) => document.addEventListener(name, skip, true));
			draw();
		}
	}

	function stop() {
		clearInterval(timer);
		closed.disconnect();
		show.forEach((one) => one.cancel());
		[waiting, show] = [false, []];
		['pointerdown', 'keydown'].forEach((name) => document.removeEventListener(name, skip, true));
		draw();
	}

	window.updateAnimations['developer-saw'] = (next) => {
		const last = state?.phase;
		if (!['source', 'current'].includes(next.view)) {
			resize.disconnect();
			state = null;
			stop();
			[page, scene].forEach((svg) => svg?.remove());
			main.classList.remove('sawn-low');
			page = scene = null;
			return;
		}
		if (!page) {
			[page, scene] = [main, main.parentElement].map((parent) => {
				parent.insertAdjacentHTML('beforeend', '<svg class="sawn" viewBox="0 0 1 1" shape-rendering="crispEdges" aria-hidden="true"></svg>');
				return parent.lastElementChild;
			});
			place();
			[main, main.querySelector('.pair')].forEach((element) => resize.observe(element));
		}
		state = next;
		const { phase, percent } = next;
		if (phase !== last) {
			stop();
			if (phase === 'installing') {
				count = percent > 20 ? 11 : 0;
				if (!still.matches) timer = setInterval(() => { count += 1; busy = Math.max(0, busy - 1); draw(); }, TICK);
			} else if (last === 'installing' && ['done', 'failed'].includes(phase)) {
				waiting = true;
				closed.observe(popup, { attributeFilter: ['class'] });
				queueMicrotask(perform);
			}
		}
		if (phase === 'installing' && percent !== reached) busy = 12;
		reached = phase === 'done' ? 100 : phase === 'installing' ? percent || 0
			: phase === 'failed' ? document.querySelector('#update-progress progress').value : 0;
		draw();
	};
})();
