// Pre-release: the power fails while the newest code goes in. Litwick's light grows with the
// install, and whoever is up to something in the dark backs away from it, until the lights come
// back on. What they took is a copy: the part itself stays in its place, unseen.
(() => {
	'use strict';
	const CELL = 4;  // One pixel of the darkness. A pixel of a picture is two on the screen.
	const START = 64;  // How far Litwick's light reaches at first
	const INK = { w: 'white', k: 'black', r: 'var(--accent-red)', i: 'var(--type-ice)', g: 'var(--type-grass)',
		o: 'var(--type-fire)', p: 'var(--type-dragon)', v: 'var(--type-flying)', s: 'var(--type-steel)', d: 'var(--line-hover)' };
	// All points are pixels of the 96 x 96 pictures: the feet, the middle of the face, and where the "!"
	// and the eyes go. `stands` puts the feet on the page. `holds` is from there: x, y, turn, size.
	const THIEVES = [
		{ number: 19, takes: ['.pair-arrow'], flees: [-900, 60], feet: [46, 65], face: [40, 45], bang: [32, 22],
			stands: ({ low, top, box, row }) => (low ? [58, top] : [box.left + 172, row.bottom + 7]), holds: () => [-32, -20, -20, 1],
			eyes: [35, 43, '.www...www./wwwww.wwwww/wwrww.wwrww/wwrww.wwrww/.www...www.///...ww.ww/...ww.ww/...ww.ww'] },
		{ number: 302, takes: ['#branch-badge', '#source-badge', '#release-badge', '#release-notes', '#source-title'], front: true, flees: [-40, -520], feet: [48, 70], face: [42, 42], bang: [58, 14],
			stands: ({ low, home, box }) => (low ? [138, home.top + 79] : [box.right - 50, box.top]), holds: () => [-54, -36, -9, 1],
			eyes: [30, 38, '....iiii.........iiii/...iiiiii.......iiiiii/..iiiwwiii.....iiiwwiii/..iiwwwwii.....iiwwwwii/..iiwwwwii.....iiwwwwii/..iiiwwiii.....iiiwwiii/...iiiiii.......iiiiii/....iiii.........iiii'] },
		{ number: 509, takes: ['#github-link'], flees: [420, 0], feet: [48, 72], face: [52, 43], bang: [36, 23],
			stands: ({ top }) => [innerWidth - 50, Math.max(102, top)], holds: () => [-102, -42, -12, 1],
			eyes: [41, 40, 'gg...................gg/gggg...............gggg/.ggkkgg.........ggkkgg/.gggkkggg.....gggkkggg/..ggkkggg.....gggkkgg/...gkkgg.......ggkkg'] },
		{ number: 94, takes: ['#section-title', '.nav-trigger h1'], flees: [0, 700], feet: [46, 76], face: [40, 44], bang: [36, 9],
			stands: ({ low, box }) => (low ? [75, innerHeight] : [box.left * 0.32, box.bottom]), holds: (width) => [34 + width / 2, -44, 7, 1],
			eyes: [28, 36, 'rr.....................rr/rrrr.................rrrr/rrrrrr.............rrrrrr/.rrrrrrr.........rrrrrrr/.rrrrkkrr.......rrkkrrrr/..rrrkkrr.......rrkkrrr/...rrrrrr.......rrrrrr/....rrrr.........rrrr////........................w/.......................ww/.....................www/...w................wwww/....w...........www.www/....w.www.wwww.wwwwwwww/......www.wwww.wwwww.w/......wwwwwwwwwwwwww/.......www.wwww.www/.........w.wwww.w'] },
		{ number: 163, takes: ['#branch-snooze', '#warning-row .row-value'], front: true, flees: [420, -420], feet: [45, 69], face: [43, 41], bang: [22, 21],
			stands: ({ row }) => [row.right - 34, row.top + row.height / 2 + 14], holds: (width) => [34 - width, -14, 0, 2],
			eyes: [31, 36, '...ooooo.....ooooo/.ooooooooo.ooooooooo/.oookkkooo.oookkkooo/oookkwkkoooookkwkkooo/oookkkkkoooookkkkkooo/oookkkkkoooookkkkkooo/.oookkkooo.oookkkooo/.ooooooooo.ooooooooo/...ooooo.....ooooo'] },
	];
	const shade = (rows) => `....dd..................dd/...dddd................dddd/...ddddd..dddddddddd..ddddd/...${'d'.repeat(24)}/..${'d'.repeat(26)}/.${'d'.repeat(28)}${`/${'d'.repeat(30)}`.repeat(rows)}/.ddddddd...dddddddd...ddddddd/..ddddd.....dddddd.....ddddd`;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const pair = document.querySelector('.pair');
	const shown = (selector) => [...document.querySelectorAll(selector)].find((element) => element.getClientRects().length);
	const rect = (selector) => shown(selector)?.getBoundingClientRect();
	// The stylesheet may come a moment after a visit starts. Until then nothing shows or takes up room.
	const make = (className, innerHTML) => Object.assign(document.createElement('div'), { className, innerHTML, ariaHidden: 'true', style: 'position: absolute; opacity: 0' });
	const picture = (number) => `<img src="../../user_files/sprites/front_default/${number}.png" alt="">`;
	const drawing = (name, x, y, rows, box = '0 0 96 96') => `<svg class="${name}" viewBox="${box}" shape-rendering="crispEdges">${rows.split('/').map((row, down) =>
		row.replace(/([a-z])\1*/g, (run, ink, along) => `<path fill="${INK[ink]}" d="M${x + along} ${y + down}h${run.length}v1h-${run.length}z"/>`).replace(/\./g, '')).join('')}</svg>`;
	let wick = null;
	let night = null;  // The blackout, while there is one
	let last = '';
	let where = '';

	// It is drawn twice, one under the other. The CSS goes back and forth between them for the flicker.
	function paint([x, y], radius) {
		const [wide, high] = [innerWidth, innerHeight].map((size) => Math.ceil(size / CELL));
		const { dark, veil, rooms } = night;
		const [pen, dots] = [dark.getContext('2d'), new OffscreenCanvas(2, 2)];
		Object.assign(dark, { width: wide, height: 2 * high });
		dark.style.width = `${wide * CELL}px`;
		[0, 1].forEach((at) => dots.getContext('2d').fillRect(at, at, 1, 1));
		const checked = pen.createPattern(dots, 'repeat');
		Object.assign(pen, { fillStyle: veil === 'half' ? checked : 'black' }).fillRect(0, 0, wide, 2 * high);
		const disc = (frame, share, fill, strength) => {
			const reach = radius * share / CELL - frame;
			Object.assign(pen, { fillStyle: fill, globalAlpha: strength });
			for (let row = Math.max(0, Math.ceil(y / CELL - reach)); reach > 1 && row <= Math.min(high - 1, y / CELL + reach); row += 1) {
				const half = Math.round(Math.sqrt(reach ** 2 - (row - y / CELL) ** 2));
				pen.fillRect(Math.round(x / CELL) - half, frame * high + row, 2 * half + 1, 1);
			}
		};
		// What the player points at or has the focus on is lit, too.
		const lit = ['#nav-menu:not(.hidden)', ':focus-visible', ':is(button, select, summary, input):hover'].map(rect)
			.filter(Boolean).map((at) => [at.left - CELL, at.top - CELL, at.right + CELL, at.bottom + CELL]);
		[0, 1].forEach((frame) => {
			pen.globalCompositeOperation = 'destination-out';
			[[1.03, checked, 0.5], [1, 'black', 0.4], [0.84, checked, 0.5], [0.8, 'black', 0.55], [0.6, checked, 0.6], [0.56, 'black', 1]].forEach((ring) => disc(frame, ...ring));
			pen.globalCompositeOperation = 'source-over';
			disc(frame, 1, getComputedStyle(dark).getPropertyValue('--type-dragon'), 0.09);
			[...lit, ...rooms].map((room) => room.map((edge) => Math.round(edge / CELL)))
				.forEach(([left, top, right, bottom]) => pen.clearRect(left, frame * high + top, right - left, Math.min(bottom, high) - top));
		});
	}

	// Puts everything where the page has it now, and as far as the install is.
	function layout() {
		wick.dataset.pose = night?.pose || (last === 'failed' ? 'out' : 'peeking');
		const [box, home, low, arrow] = [rect('#update-dialogue'), rect('.pair'), innerWidth <= 535, shown('.pair-arrow')];
		// Where the panels stack, Experimental has a link in that corner and room beside it. Developer has no room at all, so there it only comes when it is dark.
		wick.classList.toggle('away', low && where === 'developer' && !night);
		const left = Math.round(low ? where === 'experimental' ? home.width / 2 - 40 : home.width - 130 : arrow.offsetLeft + arrow.offsetWidth / 2 - 27);
		wick.style.left = `${left}px`;
		wick.style.top = `${Math.round(box.top - home.top) - 100}px`;
		if (!night) return;
		// The dialogue box stays out of all this. This is its outline.
		night.stage.style.clipPath = `path(evenodd, "M0 0H${innerWidth}V${innerHeight}H0zM${box.left + 8} ${box.top}H${box.right - 8}v4h4v4h4V${box.bottom - 8}h-4v4h-4v4H${box.left + 8}v-4h-4v-4h-4V${box.top + 8}h4v-4h4z")`;
		const center = [home.left + left + 27, box.top - 44];
		const page = { low, box, home, top: rect('.content-scroll').top, row: rect('#branch-snooze') || rect('#warning-row .row-value') || new DOMRect(box.right - 184, box.bottom + 96, 184, 34) };
		night.thieves.forEach((thief) => {
			thief.at = thief.stands(page).map((at, axis) => Math.round(Math.min(at, [innerWidth, innerHeight - 6][axis])));
			thief.element.style.inset = `${thief.at[1] - 2 * thief.feet[1]}px auto auto ${thief.at[0] - 2 * thief.feet[0]}px`;
			thief.way = thief.face.map((at, axis) => thief.at[axis] + 2 * (at - thief.feet[axis]) - center[axis]);
			thief.far = Math.hypot(...thief.way);
		});
		const reach = Math.max(START, Math.min(...night.thieves.map(({ far }) => far)) - 48) - START;
		const percent = still.matches ? 100 : night.percent;
		night.thieves.forEach((thief, index) => {
			// They hold out until the light is close, and then scurry back a good bit.
			const step = Math.min(5, Math.floor((percent + 5 * index) / 20) + 1);
			thief.element.classList.toggle('awake', percent >= 7 * index);
			thief.element.style.translate = thief.way.map((part) => `${-2 * Math.round(part / thief.far * (1 - step / 5) * reach / 2)}px`).join(' ');
			if (thief.step && thief.step !== step) thief.element.querySelector('.eyes').animate({ scale: ['1 0.2', '1 0.2', '1 1'], easing: 'steps(1)' }, 420);
			thief.step = step;
		});
		paint(center, night.lit * (START + reach * percent / 100));
	}

	function fallDark() {
		const thieves = THIEVES.map((thief) => {
			const element = make('thief', drawing('shade', thief.face[0] - 15, thief.face[1] - 14, shade(thief.feet[1] - thief.face[1] + 6)) + picture(thief.number)
				+ drawing('eyes', ...thief.eyes) + drawing('bang', ...thief.bang, '.kkkkkk/kwwwwwwk/kwwrrwwk/kwwrrwwk/kwwrrwwk/kwwwwwwk/kwwrrwwk/kwwwwwwk/.kwkkkk/.kk'));
			element.querySelector('img').onerror = () => element.classList.add('unseen');
			return { ...thief, element };
		});
		const stage = Object.assign(make('blackout', '<canvas></canvas>'), { inert: true });
		document.body.append(stage);
		stage.append(...thieves.map(({ element }) => element));
		pair.classList.add('blacked-out');
		night = { stage, thieves, dark: stage.firstChild, pose: 'lit', veil: 'full', rooms: [], lit: 1, percent: 0, unseen: [], listening: new AbortController() };
		const look = () => requestAnimationFrame(() => night?.stage === stage && layout());
		['scroll', 'click', 'pointerover', 'focusin', 'focusout'].forEach((type) => document.addEventListener(type, look, { capture: true, passive: true, signal: night.listening.signal }));
	}

	function lightUp() {
		if (!night) return;
		night.listening.abort();
		[...night.stage.getAnimations({ subtree: true }), ...night.unseen].forEach((animation) => animation.cancel());
		night.stage.remove();
		night = null;
		pair.classList.remove('blacked-out');
	}

	// Leaving the tab cancels this, and with it the rest of the show.
	const wait = (time) => night.stage.animate([], time).finished;
	async function play(...steps) {
		for (const [changes, time] of steps) {
			Object.assign(night, changes);
			layout();
			await wait(time);
		}
	}
	async function end(show) {
		await night.starting;
		await wait(450);
		await show();
		lightUp();
		layout();
	}

	function take({ takes, holds, at, front }) {
		const part = takes.map(shown).find(Boolean);
		if (!part) return [];
		const [there, copy] = [part.getBoundingClientRect(), part.cloneNode(true)];
		const [from, to] = [part, copy].map((element) => [element, ...element.querySelectorAll('*')]);
		from.forEach((element, index) => {
			const look = getComputedStyle(element);
			for (const name of look) to[index].style.setProperty(name, look.getPropertyValue(name));
			to[index].removeAttribute('id');
		});
		const [x, y, turn, size] = holds(there.width);
		Object.assign(copy.style, { position: 'absolute', inset: 'auto', left: `${there.left}px`, top: `${there.top}px`, zIndex: front ? 2 : 0, margin: 0, opacity: 1, animation: 'none', transition: 'none',
			translate: `${at[0] + x - there.left - there.width / 2}px ${at[1] + y - there.top - there.height / 2}px`, rotate: `${turn}deg`, scale: size });
		night.stage.append(copy);
		night.unseen.push(part.animate({ opacity: [0, 0] }, 5000));
		return [copy];
	}

	// The lights are back on, and there they stand.
	async function caught() {
		const taken = night.thieves.flatMap(take);
		night.stage.classList.add('caught');
		await play([{ veil: 'half', lit: 0 }, 150]);
		night.dark.remove();
		await wait(1250);
		night.stage.classList.add('sorry');
		taken.forEach((copy) => copy.animate({ translate: '0 0', rotate: '0deg', scale: 1 }, { duration: 350, easing: 'steps(6)', fill: 'forwards' }));
		await wait(400);
		[...taken, ...night.unseen].forEach((one) => (one.remove ? one.remove() : one.cancel()));
		pair.classList.remove('blacked-out');
		night.thieves.forEach(({ element, flees: [x, y] }) => element.animate({ translate: `${x}px ${y}px` }, { duration: 750, easing: 'steps(15)', fill: 'forwards' }));
		await play([{ pose: 'peeking' }, 750]);
	}

	// The flame dies, the eyes close, and the lights come back one part of the page at a time.
	async function blownOut() {
		await play([{ lit: 0.6 }, 170], [{ lit: 1 }, 170], [{ lit: 0.4 }, 170], [{ lit: 0, pose: 'out' }, 500]);
		for (const { element } of night.thieves) {
			element.remove();
			await wait(110);
		}
		pair.classList.remove('blacked-out');
		const [{ left, top }, { bottom }] = ['.content-scroll', '#update-dialogue'].map(rect);
		const rooms = [[0, 0, left, innerHeight], [left, 0, innerWidth, top], [left, top, innerWidth, bottom]];
		await play(...rooms.map((_, index) => [{ rooms: rooms.slice(0, index + 1) }, 280]));
	}

	const resized = new ResizeObserver(() => wick && layout());
	function light() {
		wick = make('wick', `<div>${picture(607)}${drawing('candle', 37, 44, `......k/..wwwwwwwww/.wwwwwwwwwww${'/swwwwwwwwwwws'.repeat(4)}${'/swwwkkwwkkwws'.repeat(4)}${'/sswwwwwwwwwss'.repeat(6)}${'/ssswwwwwwwsss'.repeat(4)}/sssssssssssss`, '35 16 27 50')}
			${drawing('candle flame', 40, 36, '...p/..pp/..ppp/.ppvpp/.pvvpp/.pvwvp/.pvwvp/..pvp', '35 16 27 50')}</div>${drawing('smoke', 41, 39, '....d/.....d/.....d/....d/...d/..d/..d/...d/....d', '35 16 27 50')}`);
		wick.querySelector('img').onerror = () => wick?.classList.add('unseen');
		pair.append(wick);
		resized.observe(document.body);
		resized.observe(pair);
	}

	window.updateAnimations['pre-release-blackout'] = ({ view, phase, percent, section }) => {
		const before = last;
		where = section;
		last = view === 'pre-release' ? phase : '';
		if (!last) {
			lightUp();
			resized.disconnect();
			wick?.remove();
			wick = null;
			return;
		}
		if (!wick) light();
		if (phase === 'installing' && before !== phase) lightUp();  // The last show may still be on.
		const starts = phase === 'installing' && !night;
		const show = { done: caught, failed: blownOut }[phase];
		if (starts) fallDark();
		if (night) night.percent = phase === 'done' ? 100 : Math.max(night.percent, percent || 0);
		if (starts && before && !still.matches) {
			night.starting = play([{ veil: 'half', lit: 0, pose: 'peeking' }, 200], [{ veil: 'full' }, 500], [{ lit: 0.6, pose: 'lit' }, 150], [{ lit: 1 }, 0]).catch(() => {});
		} else if (night && show && !still.matches) {
			if (phase !== before) end(show).catch(() => {});
		} else {
			// Whoever comes back to the tab finds the lights already out, or on again.
			if (phase !== 'installing') lightUp();
			layout();
		}
	};
})();
