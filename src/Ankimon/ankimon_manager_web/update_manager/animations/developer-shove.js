// Developer: a force push, taken literally. Hariyama puts its palm on the left edge and
// shoves the whole page out of the window. What leaves on the right comes back in on the
// left, so once around is one install, and at the end the page catches up with Hariyama.
(() => {
	'use strict';
	const FRAME = 130;  // Width of one pose, in pixels of the sprite. The palm ends at 120.
	// How far each row leans to the right, from 0 at the feet to 1 at the top, and where the feet are.
	const POSES = [
		{ lean: (up) => 34 * up ** 1.2 }, { lean: (up) => 25 * up ** 1.4, back: -3, front: 4 },  // Shoving
		{ lean: () => 0 }, { lean: (up) => 18 * Math.sin(up * Math.PI) },  // Proud, and shoved in the back
		{ lean: (up) => -22 * up ** 1.3, back: 2, front: 6 }, { lean: (up) => -28 * up ** 1.3, back: 1, front: 8 },  // Losing ground
	];
	// A big hand on two feet stands in when sprites are hidden or missing: color, x, y, width and height.
	const HAND = [['fire', 24, 14, 13, 30], ['fire', 38, 10, 13, 34], ['fire', 52, 13, 13, 30], ['fire', 60, 40, 26, 12],
		['fire', 24, 38, 42, 25], ['ground', 28, 62, 34, 9], ['ground', 30, 70, 13, 14], ['ground', 47, 70, 13, 16]];
	// Whoever watches from the dark behind the page. An o is an eye.
	const CROWD = [
		'..##....##............................#..........##......##..........................', '..###..###...........................###.........###....###..............#..#........',
		'..###..###........######............##.##........##########...............##.........', '..########......##########........########......############........##############...',
		'.##########....############......##########.....############.......################..', '.##o####o##....###o####o###.....############....##o######o##......####o######o######.',
		'.##o####o##....###o####o###.....##o######o##....##o######o##......####o######o######.', '.##########....############.....##o######o##....############......##################.',
		'############..##############....############...##############.....##################.', '############..##############...##############..##############....####################',
	];
	const dots = (letter) => CROWD.flatMap((row, y) => [...row].map((dot, x) => (dot === letter ? `M${x} ${y}h1v1h-1z` : ''))).join('');
	const svg = (name, width, height, ...paths) => `<svg class="${name}" viewBox="0 0 ${width} ${height}" shape-rendering="crispEdges">${paths.map((d) => `<path d="${d}"/>`).join('')}</svg>`;
	const HALL = `<svg shape-rendering="crispEdges"><defs>
		<pattern id="shove-crowd" width="88" height="10" patternUnits="userSpaceOnUse"><path class="heads" d="${dots('#')}"/><path fill="white" d="${dots('o')}"/></pattern>
		<pattern id="shove-drape" width="72" height="40" patternUnits="userSpaceOnUse"><path class="heads" d="M0 0h72v12h-6v4h-9v3h-11v2h-20v-2h-11v-3h-9v-4h-6z"/>
			<path class="fold" d="M8 0h3v13h-3zM21 0h4v17h-4zM35 0h3v19h-3zM48 0h4v17h-4zM62 0h3v13h-3z"/><path fill="white" d="M0 12h6v4h9v3h11v2h20v-2h11v-3h9v-4h6v3h-4v4h-9v3h-11v2h-24v-2h-11v-3h-9v-4h-4z"/>
			<path class="tassel" d="M71 9h1v5h2v18h-6v-18h3zM0 9h1v5h2v18h-6v-18h3z"/><path class="fold" d="M68 17h4v2h-4zM0 17h3v2h-3zM70 22h1v10h-1zM1 22h1v10h-1z"/></pattern></defs>
		<rect width="100%" height="40" fill="url(#shove-drape)"/>${[2, 1, 0].map((row) => `<g class="row" style="--row: ${row}"><rect x="-88" width="200%" height="10" fill="url(#shove-crowd)"/></g>`).join('')}</svg>`;
	const DIRT = svg('dirt', 16, 7, 'M5 0h4v1h3v2h2v2h2v2h-16v-2h2v-2h2v-2h1z', 'M6 1h3v2h2v2h3v1h-12v-1h2v-2h2z', 'M6 1h3v1h-1v1h-2v2h-2v-2h2z');
	const HIT = svg('shove-hit', 13, 13, 'M6 0h1v3h1v1h1v-1h1v-1h1v1h-1v1h-1v1h1v1h3v1h-3v1h-1v1h1v1h1v1h-1v-1h-1v-1h-1v1h-1v3h-1v-3h-1v-1h-1v1h-1v1h-1v-1h1v-1h1v-1h-1v-1h-3v-1h3v-1h1v-1h-1v-1h-1v-1h1v1h1v1h1v-1h1z');
	// What the crowd throws: where it lands, where it comes from, how high, how late, and whether it stays.
	const CUSHIONS = [[44, 40, 62, 0, 1], [71, -50, 80, 0.1, 1], [78, -20, 48, 0.25, 1], [12, 55, 74, 0.15], [90, -70, 56, 0.3], [30, 30, 88, 0.2], [58, -40, 40, 0.05], [20, 15, 52, 0.35]]
		.map(([x, from, high, late, stays]) => `<i class="shove-cushion${stays ? ' stays' : ''}" style="--x: ${x}%; --from: ${from}vw; --high: ${high}vh; --late: ${late}s">${svg('', 20, 10,
			'M0 0h3v1h14v-1h3v3h-1v4h1v3h-3v-1h-14v1h-3v-3h1v-4h-1z', 'M1 1h1v1h16v-1h1v1h-1v6h1v1h-1v-1h-16v1h-1v-1h1v-6h-1z', 'M2 2h16v2h-16z', 'M9 4h2v2h-2z')}</i>`).join('');

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const modal = document.getElementById('update-modal');
	const page = document.querySelector('.app-container');
	let set = null;  // What stands on the stage
	let before = '';  // The phase before
	let reached = 0;
	let wall = 0;  // Where the page's left edge is while it is on its way
	let mouse = -1;  // Where the mouse is, unless the keyboard was used last
	const runs = [];
	let slide = null;
	let timer = 0;
	const lap = () => innerWidth + set.gap;
	const goal = () => set.gap + Math.round((innerWidth - set.gap - 10 * set.dot) * reached / 100 / set.dot) * set.dot;
	const sized = new ResizeObserver(() => { measure(); if (wall) move(goal()); });
	const changed = new MutationObserver((records) => { if (records.some(({ target }) => target !== page)) mirror(); });
	const closed = new MutationObserver(() => ending());

	function measure() {
		set.dot = innerWidth < 1000 ? 2 : 3;
		set.gap = Math.min(96, Math.floor(innerWidth * 0.4 / set.dot)) * set.dot;
		set.stage.style.setProperty('--dot', `${set.dot}px`);
		set.hall.style.setProperty('--dot', set.dot);
	}

	// Every pose is the same sprite, bent row by row, so that its pixels stay whole.
	function pose(canvas) {
		const paint = canvas.getContext('2d');
		const draw = (art) => POSES.forEach(({ lean, back = 0, front = 0 }, index) => {
			for (let y = 10; y < 87; y += 1) {
				const x = index * FRAME + 34 + Math.round(lean((86 - y) / 76)) - Math.round(lean(0.53));
				// Each foot shuffles on its own, over a strip that closes the gap between them.
				paint.drawImage(art, 41, y, 9, 1, x + 41, y - 8, 9, 1);
				paint.drawImage(art, 0, y, 45, 1, x + (y > 69 ? back : 0), y - 8, 45, 1);
				paint.drawImage(art, 45, y, 51, 1, x + 45 + (y > 76 ? front : 0), y - 8, 51, 1);
			}
		});
		const byHand = () => {
			const art = Object.assign(document.createElement('canvas'), { width: 96, height: 96 });
			const pen = art.getContext('2d');
			HAND.forEach(([, ...area]) => pen.fillRect(...area));  // The outline
			HAND.forEach(([color, x, y, width, height]) => {
				pen.fillStyle = getComputedStyle(page).getPropertyValue(`--type-${color}`);
				pen.fillRect(x + 1, y + 1, width - 2, height - 2);
			});
			draw(art);
		};
		if (document.body.classList.contains('ankimon-sprites-hidden')) byHand();
		else Object.assign(new Image(), { onload: ({ target }) => draw(target), onerror: byHand, src: '../../user_files/sprites/front_default/297.png' });
	}

	function build() {
		page.insertAdjacentHTML('afterend', `<div class="shove-hall" aria-hidden="true">${HALL}</div><div class="shove" aria-hidden="true"><div class="shove-copy" inert></div>
			<i class="shove-scratch"></i><div class="shove-ring"><i class="shove-steps"></i><i class="shove-furrows"></i><p><b></b><span></span><output></output></p>
			<div class="shove-man"><div><canvas width="${FRAME * POSES.length}" height="80"></canvas></div><i></i><i></i>${DIRT}${DIRT}</div>${HIT}</div>${CUSHIONS}</div>`);
		set = { hall: page.nextElementSibling };
		set.stage = set.hall.nextElementSibling;
		['copy', 'ring', 'steps', 'furrows', 'man'].forEach((name) => { set[name] = set.stage.querySelector(`.shove-${name}`); });
		pose(set.stage.querySelector('canvas'));
		measure();
		sized.observe(document.documentElement);
	}

	// The part that has come back in is a picture of the page.
	function mirror() {
		const twin = page.cloneNode(true);
		twin.removeAttribute('style');
		const choices = page.querySelectorAll('select');
		twin.querySelectorAll('select').forEach((select, index) => { select.selectedIndex = choices[index].selectedIndex; });
		// The arrow keys pass over whatever is disabled, so they stay in the real page.
		twin.querySelectorAll('*').forEach((part) => {
			part.classList.remove('update-tab-link');
			Object.defineProperty(part, 'disabled', { get: () => true, set() {} });
		});
		set.copy.replaceChildren(twin);
		twin.querySelector('.content-scroll').scrollTop = page.querySelector('.content-scroll').scrollTop;
	}

	// The real page is always the part under the mouse or with the keyboard's focus, so all of it works.
	function place(side, from = wall, timing) {
		const { dot, gap, copy } = set;
		let right = side ?? (mouse >= 0 ? mouse >= wall - gap / 2 : wall < innerWidth / 2);
		let aside = () => 0;
		let lift = 0;
		const focused = side === undefined && mouse < 0 && document.activeElement.closest('.app-container *');
		if (focused) {
			// Nobody would see the focus between the two parts or under the ring, so its part moves
			// over until all of it shows, with the cursor, which hangs to the left of a name.
			const [spot, home] = [focused.querySelector('.px-name') || focused, page].map((part) => part.getBoundingClientRect());
			const bottom = spot.bottom - home.top;
			lift = Math.max(0, Math.round(bottom + 54 + 24 * dot - innerHeight));
			const low = bottom - lift > innerHeight - 46 - 85 * dot;  // Where Hariyama can stand in front of it
			const left = Math.round(Math.max(0, spot.left - home.left - 24));
			const width = Math.round(Math.min(spot.width + 32, gap, low ? (innerWidth - gap) / 2 : gap));
			const back = (at) => Math.max(0, at + left + width - innerWidth);
			const ahead = (at) => Math.max(0, lap() - at - left);
			// The shorter way, unless Hariyama is in it.
			const behind = (is) => (low && is ? 2 * lap() : 0);
			right = back(wall) + behind(wall + width > innerWidth) <= ahead(wall) + behind(width > wall - gap);
			aside = right ? (at) => -back(at) : ahead;
		}
		// It keeps the focus still while the rest moves on.
		const [start, end] = [from, wall].map((at) => `${aside(at) - (right ? 0 : lap())}px ${-lift}px`);
		page.style.translate = end;
		copy.style.translate = `${right ? -lap() : 0}px ${-lift}px`;
		slide?.cancel();
		slide = timing ? page.animate({ translate: [start, end] }, timing) : null;
	}
	// A click brings the focus along, and the page must not slip away from under it.
	const follow = (event) => { if (event.type !== 'focusin') mouse = event.clientX ?? -1; place(); };
	const listen = (change) => ['pointermove', 'pointerdown', 'keydown', 'focusin'].forEach((kind) => window[`${change}EventListener`](kind, follow));

	// Frames are [when, where, easing until the next one].
	const run = (part, duration, frames) => runs.push(part.animate(
		frames.map(([offset, x, easing = 'steps(1)']) => ({ offset, transform: `translateX(${x}px)`, easing })), { duration, fill: 'forwards' }));
	const stop = () => { runs.splice(0).forEach((each) => each.cancel()); slide?.cancel(); };

	function move(to, duration = 0) {
		const from = wall && new DOMMatrix(getComputedStyle(set.man).transform).m41;
		wall = to;
		stop();
		const easing = `steps(${Math.max(1, Math.round(Math.abs(to - from) / set.dot))})`;
		[page, set.copy, set.man].forEach((part) => {
			part.style.transform = `translateX(${to}px)`;
			if (duration) run(part, duration, [[0, from, easing], [1, to]]);
		});
		place(undefined, from, duration && { duration, easing });
	}

	// Nothing that was moved stays moved.
	function settle() {
		clearTimeout(timer);
		[changed, closed].forEach((observer) => observer.disconnect());
		listen('remove');
		stop();
		wall = 0;
		page.style.transform = page.style.translate = '';
		set?.man.style.removeProperty('transform');
		set?.copy.replaceChildren();
	}

	// The pop-up with the result dims the page, so the ending waits until it is closed.
	function ending() {
		if (!modal.classList.contains('hidden')) return;
		closed.disconnect();
		listen('remove');
		const { dot, gap, man, copy, stage, furrows } = set;
		const won = stage.dataset.phase === 'done';
		const start = wall;
		const out = innerWidth;
		place(!won);
		wall = 0;
		stage.dataset.phase = won ? 'winning' : 'losing';
		if (won) {
			// The page that has gone around takes a run-up, hits Hariyama in the back and keeps pushing.
			const [time, hit, end] = [2800, out + gap - 80 * dot, lap()];
			run(copy, time, [[0, start, 'steps(10)'], [0.05, out], [0.051, out + 2 * dot], [1, out + 2 * dot]]);
			run(page, time, [[0, start, 'steps(10)'], [0.05, out], [0.3, out, 'steps(6)'], [0.39, out - 18 * dot], [0.46, out - 18 * dot, 'steps(7)'], [0.5, hit],
				[0.56, hit, 'steps(30)'], [0.74, end - 20 * dot, 'steps(5)'], [0.77, end], [0.79, end - 5 * dot], [0.81, end - 2 * dot], [0.83, end], [1, end]]);
			run(man, time, [[0, start, 'steps(10)'], [0.05, out], [0.56, out, 'steps(30)'], [0.74, out + 60 * dot, 'steps(12)'], [0.77, out + 120 * dot], [1, out + 120 * dot]]);
		} else {
			const time = Math.min(1700, 500 + start * 2);
			const steps = `steps(${Math.round(start / dot)})`;
			[page, copy, man].forEach((part) => run(part, time, [[0, start, steps], [1, 0]]));
			// Each heel has its own furrow, and the far one is a little behind.
			const [near, far] = [start - 8 * dot, start - 50 * dot];
			const ploughed = (by) => `polygon(${far - by}px 0, ${far}px 0, ${far}px 50%, ${near}px 50%, ${near}px 100%, ${near - by}px 100%, ${near - by}px 50%, ${far - by}px 50%)`;
			runs.push(furrows.animate({ clipPath: [ploughed(0), ploughed(start)] }, { duration: time, easing: steps, fill: 'forwards' }));
			stage.style.setProperty('--start', `${far}px`);
		}
		timer = setTimeout(() => {
			settle();
			stage.dataset.phase = won ? 'won' : 'lost';
		}, won ? 3100 : 2000);
	}

	window.updateAnimations['developer-shove'] = ({ view, phase, percent, detail }) => {
		const last = before;
		before = ['source', 'current'].includes(view) ? phase : '';
		if (!before) {
			settle();
			sized.disconnect();
			[set?.hall, set?.stage].forEach((part) => part?.remove());
			set = null;
			return;
		}
		if (!set) build();
		const { stage, ring, steps, gap } = set;
		ring.querySelector('b').textContent = document.getElementById('update-question').textContent;
		ring.querySelector('span').textContent = detail;
		if (phase === 'installing') {
			if (last !== phase) settle();
			reached = percent ?? (last === phase ? reached : 0);
			ring.querySelector('output').textContent = percent === null ? '' : `${percent}%`;
			stage.dataset.phase = phase;
			if (last !== phase) listen('add');
			if (still.matches) return place();
			if (last !== phase) {
				mirror();
				changed.observe(page, { subtree: true, childList: true, characterData: true, attributes: true });
			}
			steps.style.width = `${Math.max(0, wall - gap / 2)}px`;
			// Whoever comes back to this section finds the page where it is by now.
			move(goal(), last === phase ? 260 : last && 900);
		} else if (phase !== last && last === 'installing' && ['done', 'failed'].includes(phase) && wall) {
			if (phase === 'done') reached = 100;
			stage.dataset.phase = phase;
			move(goal(), 260);
			timer = setTimeout(() => {
				closed.observe(modal, { attributes: true, attributeFilter: ['class'] });
				ending();
			}, 300);
		} else if (phase !== last) {
			settle();
			stage.dataset.phase = { done: 'won', failed: 'lost' }[phase] || phase;
		}
	};
})();
