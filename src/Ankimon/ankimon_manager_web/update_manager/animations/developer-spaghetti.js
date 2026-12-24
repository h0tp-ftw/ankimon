// Developer: spaghetti code. All the outlines of the page turn out to be one very long noodle,
// and Munchlax slurps it up: what is left of the noodle is what is left to install.
// One pixel of the canvas is two of the page. Without sprites, a fork winds the noodle up.
(() => {
	'use strict';
	const TICK = 60;
	const SMACK = 950, SWELL = 1350, BURP = 1750, CALM = 2950;  // The end of a good install, in ms.
	const SNAP = 400, WOUND = 1500;  // And of a failed one.
	const BALLS = [0.13, 0.31, 0.47, 0.66, 0.84];  // Meatballs, by their place on the noodle.
	const BALL = '...#####... .##mmmmm##. .#mhhmmmm#. #mhhmmmmmm# #mhmmmmmmm# #mmmmmmmmm# #mmmmmmmmm# .#mmmmmmm#. .##mmmmm##. ...#####...';
	const BIB = 'wwrrwwrrwwr wwrrwwrrwwr rrwwrrwwrrw rrwwrrwwrrw wwrrwwrrwwr wwrrwwrrwwr .rwwrrwwrr. ..wrrwwrr..';
	const EYES = { happy: '.... .##. #..# #..#', shut: '#... .##. ...# .##. #...', cross: '#..# .##. .##. #..#' };
	const MOUTH = { o: '..###.. .#####. ####### ####### .#####. ..###..', wide: '..#######.. .#########. ########### ########### ###rrrrr### .#rrrrrrr#. ..#######..' };
	const WORD = ['##. #.# ##. #.# ##.', '#.# #.# #.# #.# ###', '##. #.# ##. #.# #.#', '##. #.# ##. #.. #..'];
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [popup, box, star] = ['update-modal', 'update-dialogue', 'github-link'].map((id) => document.getElementById(id));
	const [page, scroller, bar, pair] = ['.app-container', '.content-scroll', '.sidebar', '.pair'].map((part) => document.querySelector(part));
	let meal = null;
	let pen = null;

	const paint = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
	const mix = (name, share, other) => `color-mix(in srgb, ${paint(name)} ${share}%, ${other})`;
	const ease = (time, length) => { const t = Math.max(0, Math.min(1, time / length)); return t * t * (3 - 2 * t); };
	const hasSprite = () => meal.sprite.naturalWidth && !document.body.classList.contains('ankimon-sprites-hidden');

	// `colors` is one color, or what each letter of the art stands for.
	function stamp(art, x, y, colors, size = 1) {
		art.split(' ').forEach((row, down) => [...row].forEach((letter, along) => {
			if (letter === '.') return;
			pen.fillStyle = colors[letter] || colors;
			pen.fillRect(x + along * size, y + down * size, size, size);
		}));
	}

	// Points one canvas pixel apart along [x, y, part of the page, its color]. `round` softens the corners.
	function sample(way, round) {
		const top = scroller.getBoundingClientRect().top;
		const points = way.slice(1).flatMap(([bx, by, b, color], n) => {
			const [ax, ay, a] = way[n];
			const steps = Math.max(1, Math.round(Math.max(Math.abs(bx - ax), Math.abs(by - ay)) / 2));
			const focused = a && a === b && a.matches(':focus-visible');  // The keyboard's line stays in view.
			const scrolls = b && scroller.contains(b);
			return Array.from({ length: steps }, (_, k) => ({ x: (ax + (bx - ax) * k / steps) / 2, y: (ay + (by - ay) * k / steps) / 2 }))
				.map(({ x, y }) => ({ x, y, ink: a === b && color, hide: focused || (scrolls && y * 2 < top) }));
		});
		return points.map((point, n) => {
			const near = points.slice(Math.max(0, n - round), n + round + 1);
			const mean = (axis) => near.reduce((sum, other) => sum + other[axis], 0) / near.length;
			return { ...point, x: mean('x'), y: mean('y') };
		});
	}

	// The whole noodle, from the mouth: round the dialogue box, the new version, the button for
	// GitHub, the installed version and the tab, and along the edge of the sidebar.
	function lay(round) {
		const [mine, offer] = [...pair.querySelectorAll('.side')].filter((side) => side.offsetWidth);
		const tabs = [...document.querySelectorAll('.section-tabs [aria-current="true"]')].filter((tab) => tab.offsetWidth);
		const [m, o, b, s] = [mine, offer, box, bar].map((element) => element.getBoundingClientRect());
		const stacked = o.top >= m.bottom;
		const [seat, x, y] = stacked ? [offer, o.right - 58, o.top] : [box, (m.right + o.left) / 2, b.top];
		const joint = [x - 60, y + 1, seat, '--line-hover'];
		const rim = (of, corners) => {  // From the top left, clockwise: 0 1 2 3.
			const r = of.getBoundingClientRect();
			return [...corners].map((corner) => [corner % 3 ? r.right - 1 : r.left + 1, corner > 1 ? r.bottom - 1 : r.top + 1, of, of === box ? '--line-hover' : '--line']);
		};
		const way = [...[[-5, -50], [-14, -48], [-32, -36], [-42, -12]].map(([dx, dy]) => [x + dx, y + dy, scroller]), joint, ...(stacked
			? [rim(offer, '03'), rim(box, '03210'), rim(offer, '32103'), rim(mine, '321'), rim(star, '23012'), rim(mine, '1030')]
			// Between the panels it hangs over the arrow.
			: [rim(box, '0321'), [joint], rim(offer, '321'), rim(star, '23012'), rim(offer, '1030'), [[x, o.top + 14]], rim(mine, '123010')]).flat(),
		...tabs.flatMap((tab) => {
			const { left, right, bottom } = tab.getBoundingClientRect();
			return [left, right, left].map((edge) => [edge, bottom - 2, tab, '--accent-blue']);
		}),
		...(s.width < innerWidth / 2 ? [[s.right - 1, m.top - 12], [s.right - 1, 0], [s.right - 1, s.bottom]] : [[s.left, s.bottom - 1], [s.right, s.bottom - 1]])
			.map((point) => [...point, bar, '--border-main'])];
		// Where Munchlax sits, and where it falls down without covering a word: lower if there is little room.
		const fallen = { x: Math.round((stacked ? x : Math.min(x, o.left - 32)) / 2), sunk: !stacked && o.left - m.right < 50 ? 10 : 0 };
		return { points: sample(way, round), x: Math.round(x / 2), y: Math.round((y + 3) / 2), fallen };
	}

	// A part of the noodle, or of the outlines that it was.
	function strand(points, from, to, sway = () => 0, { outline = false, eaten = 0 } = {}) {
		const at = [];
		for (let n = Math.max(0, Math.round(from)); n < Math.min(points.length, to); n += 1) {
			const [point, a, b] = [points[n], points[n - 2] || points[n], points[n + 2] || points[n]];
			const [dx, dy] = [b.x - a.x, b.y - a.y];
			const off = sway(n) / (Math.max(Math.abs(dx), Math.abs(dy)) || 1);
			if (!point.hide && (point.ink || !outline)) at.push([Math.round(point.x - dy * off), Math.round(point.y + dx * off), n + Math.round(eaten), point.ink]);
		}
		if (outline) at.forEach(([x, y, n, ink], k) => {
			const last = at[k - 1];
			const [px, py] = last?.[2] === n - 1 && last[3] === ink ? last : [x, y];  // No holes where it wobbles.
			if (last?.[3] !== ink) pen.fillStyle = paint(ink);
			pen.fillRect(Math.min(x, px), Math.min(y, py), Math.abs(x - px) || 1, Math.abs(y - py) || 1);
		});
		else {
			[[paint('--type-dark'), -2, 5], [paint('--type-ground'), -1, 3], [mix('--type-ground', 45, 'white'), -1, 2]].forEach(([color, shift, size]) => {
				pen.fillStyle = color;
				at.forEach(([x, y]) => pen.fillRect(x + shift, y + shift, size, size));
			});
			pen.fillStyle = paint('--type-fighting');  // Drops of sauce show how fast it goes.
			at.forEach(([x, y, n]) => n % 29 === Math.floor(n / 29) * 11 % 29 && pen.fillRect(x - 1, y - 1, 2, 2));
		}
	}

	// A piece of its own around x and y, in pixels of the page.
	const piece = (x, y, way, sway) => strand(sample(way.map(([dx, dy]) => [x * 2 + dx, y * 2 + dy]), 3), 0, Infinity, sway);

	function meatballs(points, eaten, fall = 0) {
		const colors = { '#': mix('--type-dark', 40, 'black'), m: mix('--type-dark', 60, paint('--type-fighting')), h: mix('--type-ground', 60, paint('--type-dark')) };
		BALLS.map((share) => points[Math.round(share * points.length - eaten)]).filter((point) => point && !point.hide)
			.forEach(({ x, y }) => stamp(BALL, Math.round(x) - 5, Math.round(y + fall * fall / 1600) - 5, colors));
	}

	function rays(x, y, from, to, count) {
		const color = paint('--text-bright');
		for (let turn = 0; turn < 2 * Math.PI - 0.01; turn += 2 * Math.PI / count) {
			for (let r = from; r < to; r += 1) stamp('## ##', Math.round(x + Math.cos(turn) * r), Math.round(y + Math.sin(turn) * r), color);
		}
	}

	function munchlax({ eyes, look, mouth, cheeks = 0, head = [0, 0], full = 0 }) {
		const red = paint('--type-fighting');
		const part = (top, height, [dx, dy], wider) => pen.drawImage(meal.sprite, 28, 25 + top, 36, height, dx - wider, top + dy, 36 + 2 * wider, height);
		part(22, 24, [0, 0], Math.round(full * 3));
		// It has come prepared. The bib gives a little when the belly grows.
		[Math.round(full), 0].forEach((wider) => stamp(BIB, 9 - wider, 24, { w: 'white', r: red }));
		part(0, 24, head, 0);
		part(17, 6, head, cheeks);
		pen.translate(...head);
		[8, 16].forEach((x, right) => {
			if (eyes) {
				pen.drawImage(meal.sprite, 46, 53, 4, 5, x, 12, 4, 5);  // Fur over the open eye.
				stamp(right ? EYES[eyes].split(' ').map((row) => [...row].reverse().join('')).join(' ') : EYES[eyes], x, 12, 'black');
			} else if (look) {
				stamp('#### #### ####', x, 13, 'white');
				stamp('## ##', x + 1 + Math.sign(Math.round((look.x - meal.x) / 40)), 13 + (look.y > meal.y - 30), 'black');
			}
		});
		if (mouth !== 'wide') [[9, 21], [20, 20], [22, 21], [11, 22]].slice(0, Math.round(full * 4)).forEach((spot) => stamp('#', ...spot, red));
		if (mouth) stamp(MOUTH[mouth], mouth === 'o' ? 12 : 10, 17, { '#': 'black', r: red });
	}

	function fork({ mouth, full = 0 }) {
		[['black', 1], [paint('--type-steel'), 0]].forEach(([color, rim]) => [[14, 20, 3, 26], [8, 18, 15, 4], [8, 2, 2, 17], [12, 2, 2, 17], [17, 2, 2, 17], [21, 2, 2, 17]]
			.forEach(([x, y, width, height]) => { pen.fillStyle = color; pen.fillRect(x - rim, y - rim, width + 2 * rim, height + 2 * rim); }));
		const turn = meal.act === 'slurp' ? meal.beat / 3 : 0;
		const winding = Array.from({ length: 10 + Math.round(full * 34) }, (_, n) => [Math.cos(n * 0.8 + turn) * (4 + n / 2), Math.sin(n * 0.8 + turn) * (4 + n / 3)]);
		if (mouth !== 'wide') piece(15, 14, winding);
	}

	function eater(x, y, pose) {
		const roof = Math.max(y - 80, scroller.getBoundingClientRect().top / 2);
		pen.save();
		pen.beginPath();
		pen.rect(x - 60, roof, 120, Math.max(0, y - roof));  // It comes up from behind the line that it sits on.
		pen.clip();
		pen.translate(x, y + (pose.sunk || 0) - (pose.lying ? 18 : 23));
		if (pose.lying) pen.rotate(Math.PI / 2);
		pen.translate(-18, -23);
		(hasSprite() ? munchlax : fork)(pose);
		pen.restore();
	}

	// What is on the page in each act. The ones that leave it without its outlines return true.
	const ACTS = {
		// One end has come loose from the outline.
		idle: ({ x, y }) => piece(x, y, [[14, -14], [12, -24], [0, -26], [-6, -16], [0, -6], [-12, -2], [-36, -2]]),
		slurp({ points, x, y, all, eaten, end, time, beat }) {
			const front = all * ease(time - 200, 800);  // First the outlines turn into noodle.
			const last = Math.min(front, end);
			const sway = still.matches ? undefined : (n) => 1.1 * Math.sin(n / 8 + time / 110) + (n > 6 && n < 28 ? Math.sin(beat * 2.2 + n / 3) : 0)
				+ Math.max(0, 40 - end + n) / 8 * Math.sin(time / 80 + n / 7);
			const gulp = BALLS.some((share) => Math.abs(share * all - eaten + 25) < 40);
			strand(points, 30, last, sway, { eaten });
			if (front >= end) meatballs(points, eaten);
			eater(x, y, {
				look: points[Math.min(all - 1, Math.round(last))], mouth: 'o', cheeks: gulp ? 4 : [0, 0, 1, 1, 2, 1][beat % 6],
				head: [0, beat % 6 < 3 ? 0 : 1], full: eaten / all, sunk: Math.round(46 * (1 - ease(time, 260))),
			});
			strand(points, 0, Math.min(last, 31), sway, { eaten });
			return front >= end;
		},
		done({ points, x, y, all, time, beat }) {
			const since = time - BURP;
			if (time >= CALM) return eater(x, y, { eyes: 'happy', full: 0.5 });
			if (time < SMACK) {  // The last end whips round the page.
				const head = all * (1 - ease(time, SMACK));
				strand(points, head, head + 380, (n) => Math.min(6, (n - head) / 20) * Math.sin(n / 12 + time / 60), { eaten: time });
				eater(x, y, { look: points[Math.round(head)] || points[0], full: 1 });
			} else if (time < SWELL) {
				eater(x, y, { eyes: 'shut', head: [2, 0], full: 1 });
				piece(x, y, [[-34, -26], [-30, -42], [-12, -54], [8, -52], [18, -40], [16, -26]], (n) => Math.sin(beat * 2 + n / 4));
				rays(x - 4, y - 27, 17 + (time - SMACK) / 40, 23 + (time - SMACK) / 25, 10);
			} else if (since < 0) eater(x, y, { cheeks: 6 + Math.round(since / 80), head: [beat % 2, 1], full: 1 });
			else {
				strand(points, 0, all, (n) => 7 * (1 - since / (CALM - BURP)) ** 2 * Math.sin(n / 11) * Math.cos(since / 55), { outline: since > 420 });
				if (since < 300) rays(x - 3, y - 26, 22 + since / 12, 28 + since / 10, 14);
				eater(x, y, { eyes: 'shut', mouth: since < 700 && 'wide', full: 1 - since / 2400 });
				if (since < 900 && hasSprite()) WORD.forEach((letter, n) => {
					const [left, top] = [x - 34 + n * 17, y - 74 - Math.round(since / 90) + Math.round(3 * Math.sin(n * 1.8 + beat / 2))];
					[[-1, 0], [1, 0], [0, -1], [0, 1], [1, 1], [0, 2]].forEach(([dx, dy]) => stamp(letter, left + dx, top + dy, 'black', 4));
					stamp(letter, left, top, mix('--type-ground', 45, 'white'), 4);
				});
				meal.blast ||= [...pair.querySelectorAll('.side'), box].map((element) => element.animate([{ translate: '0 0', easing: 'steps(3)' },
					{ translate: element === box ? '0 10px' : `${element.matches('.offer') ? 10 : -10}px 0`, offset: 0.2, easing: 'steps(5)' }, { translate: '0 0' }], 700));
			}
			return true;
		},
		failed({ points, x, y, fallen, all, eaten, end, time, beat }) {
			const [since, pose] = [time - SNAP, { eyes: 'cross', full: eaten / all }];
			const lies = (hop) => eater(fallen.x, y - hop, { ...pose, lying: true, sunk: fallen.sunk });
			if (time >= WOUND) return lies(0);
			if (since < 0) {
				strand(points, 0, end, () => beat % 2, { eaten });
				eater(x, y, { ...pose, eyes: '', mouth: 'o', head: [2, 0] });
				strand(points, 0, 31, () => beat % 2, { eaten });
			} else {  // The loose end springs back and leaves the outlines behind it.
				const back = all * ease(since, WOUND - SNAP);
				strand(points, 0, back, undefined, { outline: true });
				strand(points, back, end, (n) => Math.sin(n / 8 + time / 60), { eaten });
				strand(points, back - 34, back, (n) => (back - n) / 4 * Math.sin((back - n) / 7 + time / 50));
				if (since < 200) rays(x - 24, y - 20, 4 + since / 30, 10 + since / 20, 8);
				if (since < 180) eater(x, y - 5, pose);
				else lies(Math.round(5 * Math.sin(Math.min((since - 180) / 60, Math.PI))));
			}
			meatballs(points, eaten, Math.max(0, since));
			return true;
		},
	};

	function draw() {
		const { canvas, act, since, target } = meal;
		const shown = meal.shown = Math.abs(target - meal.shown) < 0.002 ? target : meal.shown + (target - meal.shown) * 0.2;
		const [width, height] = [Math.ceil(innerWidth / 2), Math.ceil(innerHeight / 2)];
		if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height, style: `width: ${width * 2}px; height: ${height * 2}px` });
		pen.clearRect(0, 0, width, height);
		pen.imageSmoothingEnabled = false;
		const time = still.matches ? Infinity : performance.now() - since;
		meal.beat = still.matches ? 0 : Math.floor(performance.now() / TICK);
		const scene = act && lay(act === 'slurp' || (act === 'done' && time < BURP) ? 5 : 2);
		const all = scene ? scene.points.length : 0;
		Object.assign(meal, { x: scene.x, y: scene.y });
		const bare = Boolean(act && ACTS[act]({ ...scene, all, eaten: shown * all, end: Math.max(14, all - shown * all), time, beat: meal.beat }));
		page.toggleAttribute('data-noodle', bare);
		// It is at rest, or waits behind the pop-up.
		if ((!bare && act !== 'slurp') || (meal.next && shown === target)) meal.timer = clearInterval(meal.timer);
	}

	function play(act) {
		Object.assign(meal, { act, since: performance.now(), next: '', blast: null });
		if (!still.matches) meal.timer ||= setInterval(draw, TICK);
	}

	// The result pop-up comes first, and the ending when it closes.
	const ending = () => meal?.next && popup.classList.contains('hidden') && play(meal.next);

	function clear() {
		if (!meal) return;
		clearInterval(meal.timer);
		meal.blast?.forEach((shake) => shake.cancel());
		meal.watchers.forEach((watcher) => watcher.disconnect());
		scroller.removeEventListener('scroll', draw);
		meal.canvas.remove();
		page.removeAttribute('data-noodle');
		meal = null;
	}

	function serve(view) {
		const canvas = Object.assign(document.createElement('canvas'), { className: 'noodle', ariaHidden: 'true' });
		pen = canvas.getContext('2d');
		page.after(canvas);
		const watchers = [new MutationObserver(ending), new ResizeObserver(() => requestAnimationFrame(() => meal === mine && draw()))];
		const mine = meal = { view, canvas, watchers, sprite: new Image(), act: '', shown: 0, target: 0, since: 0 };
		meal.sprite.onload = () => meal === mine && draw();
		meal.sprite.src = '../../user_files/sprites/front_default/446.png';
		watchers[0].observe(popup, { attributeFilter: ['class'] });
		[page, pair].forEach((element) => watchers[1].observe(element));
		scroller.addEventListener('scroll', draw);
	}

	window.updateAnimations['developer-spaghetti'] = ({ view, section, phase, percent, offer }) => {
		if (!['source', 'current'].includes(view)) return void clear();
		const fresh = meal?.view !== view;
		if (fresh) {
			clear();
			serve(view);
		}
		const skip = fresh || still.matches;  // Straight to the picture of how it is.
		if (phase === 'installing') {
			const start = meal.act !== 'slurp';
			if (start || percent !== null) meal.target = (percent || 0) / 100;
			if (start || skip) meal.shown = skip ? meal.target : 0;
			if (start) play('slurp');
		} else if (phase !== 'done' && phase !== 'failed') {
			Object.assign(meal, { act: phase === 'idle' && (offer.name || section === 'pre-release') ? 'idle' : '', shown: 0, target: 0, next: '' });
		} else if (meal.act !== phase && meal.next !== phase) {
			if (phase === 'done') meal.target = 1;
			Object.assign(meal, skip ? { act: phase, since: -Infinity } : { next: phase });
			queueMicrotask(ending);
		}
		draw();
	};
})();
