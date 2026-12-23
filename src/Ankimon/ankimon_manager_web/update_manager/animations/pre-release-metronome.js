/* Pre-release: Tuttut is a metronome with a mind of its own, and its pendulum is a
   finger. Nobody knows what a wag will do, not even Tuttut, and that is also true of
   code from this morning. Each tenth of an install is one wag and one harmless mishap
   somewhere on the page. Nothing here is measured or moved for good: the stylesheet
   makes the mishaps from the names in data-wrong, so without the stage there are none. */
(() => {
	'use strict';

	// One letter is one pixel. O outline, B body, P wood, W glove, S rod, R red, C sweat,
	// M trail of the finger; a small letter is the same color in the shade.
	const BODY = '........PPPPPPpp/.......PPPPPPPPpp/.......OBBBBBBbbO/......OBBBBBBBBbbO/......OBBBBBBBBbbO/'
		+ '.....OBBBBBBBBBBbbO/.....OBBBBBBBBBBbbO/....OBBBBBBBBBBBBbbO/....OBBBBBBBBBBBBbbO/....OBBBBBBBBBBBBbbO/'
		+ '...OBBBBBBBBBBBBBBbbO/...OBBBBBBBBBBBBBBbbO/...OBBBBBBBBBBBBBBbbO/..OBBBBBBBBBBBBBBBBbbO/..OBBBBBBBBBBBBBBBBbbO/'
		+ '..OBBBBBBBBBBBBBBBBbbO/.OBBBBBBBBBBBBBBBBBBbbO/.OBBBBBBBBBBBBBBBBBBbbO/.OBBBBBBBBBBBBBBBBBBbbO/PPPPPPPPPPPPPPPPPPPPPppp/'
		+ 'PPPPPPPPPPPPPPPPPPPPPppp/.pppppppppppppppppppppp/..PPPPp..........PPPPp/..PPPPPP.........PPPPPP';
	const TIE = 'RR....RR/RRRrrRRR/RRRrrRRR/RR....RR';
	// The index finger stands on the edge of the fist, so that it can only mean "tut, tut".
	const POINT = '..OOO/.OWWWO/.OWWWO/.OWWWO/.OWWWO/.OWWWOOOOO/.OWWWOWOWWO/OOWWWOWOWOWO/OWOOOOWOWOWO/OWWWWWOOOOWO/.OWWWWWWWWO/..OPPPPPPO';
	const SLANT = '.........OOO/........OWWWO/.......OWWWO/......OWWWO/.....OWWWOO/.OOOOWWWOWWO/OWWOWWWOWOWWO/OWWWOOOWOWOWO/.OWWWWWOOWWO/.OPWWWWWWWO/.OPPWWWWOO/..OPPOOO';
	const EYES = '.OOOO.OOOO/OWWWWOWWWWO/OWWWWOWWWWO/OWWWWOWWWWO/OWWWWOWWWWO/.OOOO.OOOO';
	const LIDS = '.OOOO.OOOO/ObbbbObbbbO/OOOOOOOOOOO/OWWWWOWWWWO/OWWWWOWWWWO/OWWWWOWWWWO/.OOOO.OOOO';
	const SHUT = 'OO.......OO/..O.....O/...O...O/..O.....O/OO.......OO';
	const FACES = {
		smug: [[LIDS, 6, 4], ['OOOO', 13, 1], ['......O/OOOOOO', 9, 13]],
		blank: [[EYES, 6, 5], ['OOO...OOO', 7, 3], ['OOOO', 10, 13]],
		strain: [[SHUT, 6, 5], ['O.O.O.O/.O.O.O', 8, 12]],
		glad: [['.OOO...OOO/O...O.O...O', 6, 7], ['O......O/.OOOOOO', 8, 12]],
		coy: [[EYES, 6, 5], ['..OO...OO/OO.......OO', 6, 2], ['.OO/O..O/.OO', 10, 12], ['.C/CCC/CCC/.C', 1, 1]],
		asleep: [['O...O.O...O/.OOO...OOO', 6, 8], ['OO', 11, 13]],
	};
	const BURST = ['..W/..W/WW.WW/..W/..W', '....W/.W.....W/..W...W//W.......W//..W...W/.W.....W/....W', 'W.........W/////.////W.........W'];

	function draw([part, left, top], lean = 0) {
		const rows = part.split('/');
		const paths = {};
		rows.forEach((row, y) => [...row].forEach((letter, x) => {
			if (letter === '.') return;
			paths[letter] = `${paths[letter] || ''}M${left + x + Math.round((rows.length - 1 - y) * lean)} ${top + y}h1v1h-1z`;
		}));
		return Object.entries(paths).map(([letter, d]) => `<path class="${letter}" d="${d}"/>`).join('');
	}
	const sideways = (part) => Array.from({ length: 12 }, (_, x) => part.split('/').map((row) => row[x] || '.').reverse().join('')).join('/');

	// The rod goes from the wooden cap to the wrist, with the red weight halfway.
	const rod = (x, y) => Array.from({ length: 12 }, (_, n) => draw([y < 14 ? 'SSs' : 'SSs/SSs', Math.round(27 + (x - 28) * n / 11), Math.round(20 + (y - 20) * n / 11)])).join('')
		+ draw(['ORRRRrO/ORRRRrO', Math.round(25 + (x - 28) * 0.45), Math.round(20 + (y - 21) * 0.45)]);
	const TRAIL = Array.from({ length: 60 }, (_, n) => draw([n > 40 ? 'MMM/MMM/MMM' : n > 18 ? 'MM/MM' : 'M',
		Math.round(27 + 21 * Math.sin((n - 32) / 30)), Math.round(23 - 21 * Math.cos((n - 32) / 30))])).join('');
	const ARMS = [
		rod(28, 13) + draw([POINT, 24, 1]),
		rod(33, 14) + draw([POINT, 29, 2], 0.3),
		rod(37, 17) + draw([SLANT, 34, 5]),
		rod(40, 21) + draw([sideways(POINT), 40, 17]),
	];
	const TIP = [47, 4];  // Of the arm that casts
	const HIDDEN = draw(['SSSSSSSSss/SSSSSSSSSss/.........SSs/..........SSs/..........SSs/...........SSs/..........SSs/.........SSs', 28, 21]) + draw([sideways(POINT), 30, 28]);

	// Where each star goes. All of these still work while they are the wrong way round.
	const MISHAPS = {
		title: '#section-title, #section-select', sides: '.pair', sidebar: '.sidebar', badge: '.offer .px-badge, #update-dialogue > img', tabs: '.section-tabs',
		button: '#github-link', arrow: '#pair-arrow', box: '#update-dialogue', rows: '#channel-settings, #recent-changes, #token-row',
	};
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const byId = (id) => document.getElementById(id);
	const visible = (selector) => [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length);
	const timers = new Set();
	const wrong = new Set();
	let stage = null, sky = null, watchers = [], moves = [];
	let last = '', order = [], sent = 0, queue = [], flying = [], side = 1;

	const wait = (time) => new Promise((resolve) => {
		const timer = setTimeout(() => timers.delete(timer) && resolve(), time);
		timers.add(timer);
	});
	// Whatever was waiting for its moment never gets it.
	function stop() {
		timers.forEach(clearTimeout);
		timers.clear();
		sky?.replaceChildren();
	}
	function clear() {
		stop();
		watchers.forEach((watcher) => watcher.disconnect());
		moves.forEach((move) => move.cancel());
		[stage, sky].forEach((element) => element?.remove());
		wrong.clear();
		[stage, sky, watchers, moves, last] = [null, null, [], [], ''];
	}

	function build() {
		[stage, sky] = ['tut', 'tut-sky'].map((className) => Object.assign(document.createElement('div'), { className, ariaHidden: 'true' }));
		stage.innerHTML = `<svg viewBox="0 0 56 45" shape-rendering="crispEdges"><g class="hidden-arm">${HIDDEN}</g><g class="trail">${TRAIL}</g>
			<g transform="translate(16 21)">${draw([BODY, 0, 0])}${draw([TIE, 8, 15])}${Object.entries(FACES)
	.map(([name, parts]) => `<g class="face ${name}">${parts.map((part) => draw(part)).join('')}</g>`).join('')}
			<g class="pupils">${draw(['OO...OO/OO...OO', 8, 7])}</g></g>${ARMS.map((arm) => `<g class="arm">${arm}</g>`).join('')}</svg>`;
		document.querySelector('.pair').append(stage);
		document.body.append(sky);
		// It stands under the dialogue box, however high that is.
		const put = () => {
			const [box, pair] = [byId('update-dialogue'), stage?.parentElement];
			if (pair) stage.style.top = `${box.offsetTop + box.offsetHeight - pair.offsetTop}px`;
		};
		put();
		// One frame later, because its own place can change these sizes.
		const place = new ResizeObserver(() => requestAnimationFrame(put));
		[byId('update-dialogue'), stage.parentElement].forEach((part) => place.observe(part));
		watchers.push(place);
	}

	// arm: -3 to 3 from left to right, or null behind its back. The eyes follow the finger.
	function pose(arm, face, { look = Math.sign(arm), up = 0, trail = false, lean = 0, dip = 0 } = {}) {
		const show = (selector, shown, flipped) => stage.querySelectorAll(selector).forEach((one, n) => {
			one.toggleAttribute('hidden', !shown(n));
			one.setAttribute('transform', flipped ? 'matrix(-1 0 0 1 56 0)' : '');
		});
		show('.arm', (n) => arm !== null && n === Math.abs(arm), arm < 0);
		show('.hidden-arm', () => arm === null);
		show('.trail', () => trail, side < 0);
		stage.dataset.face = face;
		stage.querySelector('.pupils').setAttribute('transform', `translate(${Math.sign(look)} ${-up})`);
		stage.firstChild.style.translate = `calc(var(--px) * ${lean}) calc(var(--px) * ${dip})`;
	}

	// The panels change places, one in an arc over the other. The rest is in the stylesheet.
	function set(name, on, time = 420) {
		const panels = name === 'sides' ? visible('.pair > .side') : [];
		const from = panels.map((panel) => panel.getBoundingClientRect());
		wrong[on ? 'add' : 'delete'](name);
		stage.dataset.wrong = [...wrong].join(' ');
		panels.forEach((panel, n) => {
			const to = panel.getBoundingClientRect();
			const [x, y] = [from[n].x - to.x, from[n].y - to.y];
			moves.push(panel.animate({ translate: [`${x}px ${y}px`, `${x / 2}px ${y / 2 + (n ? -8 : 10)}px`, '0 0'], easing: 'steps(4)' }, time));
		});
	}

	// A star jumps off the fingertip, and where it lands something goes wrong.
	async function cast(name) {
		const goal = visible(MISHAPS[name])[0]?.getBoundingClientRect();
		flying.push(name);
		if (goal) {
			const own = stage.firstChild.getBoundingClientRect();
			const [x, y] = TIP;
			const star = document.createElement('i');
			star.innerHTML = `<svg viewBox="0 0 33 11" shape-rendering="crispEdges">${BURST.map((part, n) => draw([part, n * 11 + [3, 1, 0][n], [3, 1, 0][n]])).join('')}</svg>`;
			sky.append(star);
			const at = [own.x + own.width * (side > 0 ? x : 56 - x) / 56, own.y + own.height * y / 45];
			const to = [goal.x + goal.width / 2, Math.min(goal.y + goal.height / 2, innerHeight - 30)];
			star.animate({ translate: [at, to].map((point) => point.map((value) => `${Math.round(value)}px`).join(' ')) }, { duration: 240, easing: 'steps(6)', fill: 'forwards' });
			await wait(250);
			star.className = 'landed';
			wait(360).then(() => star.remove());
		}
		flying = flying.filter((one) => one !== name);
		set(name, true);
	}

	const beat = (time, ...how) => { pose(...how); return wait(time); };
	async function keepTime() {
		for (;;) {
			side = -side;
			if (queue.length) {
				await beat(110, -2 * side, 'smug', { lean: -side });
				await beat(70, 0, 'smug', { look: side, trail: true });
				// When the install is faster than the finger, one wag does two things.
				queue.splice(0, queue.length > 1 ? 2 : 1).forEach(cast);
				await beat(170, 2 * side, 'smug', { lean: side });
			} else {
				await beat(130, 0, 'smug');
				for (let n = 0; n < 7 && !queue.length; n++) await beat(80, side, 'smug');
			}
		}
	}

	async function finish() {
		side = 1;
		for (let n = 0; n < 5; n++) await beat(90, -3, 'strain', { lean: n % 2 ? -2 : -1, dip: 1 });
		await beat(80, 0, 'strain', { trail: true });
		await beat(140, 3, 'blank', { lean: 2 });
		await beat(430, 3, 'blank', { look: 0 });
		await beat(330, 1, 'blank', { up: 1 });
		for (let n = 0; n < 4; n++) await beat(90, n % 2, 'blank', { look: 1, up: 1 });
		// Then everything goes back, the last one first.
		for (const name of [...wrong].reverse()) {
			set(name, false, 180);
			await beat(95, 1, 'blank', { look: wrong.size % 2 ? 1 : -1 });
		}
		for (let n = 0; n < 4; n++) await beat(110, 0, 'glad', { dip: 1 - n % 2 });
		settle('done');
	}

	async function fail() {
		await beat(200, -2, 'smug', { lean: -1 });
		for (let n = 0; n < 7; n++) await beat(90, 0, 'strain', { lean: n % 2 });
		settle('failed');
	}

	// How it stands when the show is over, and all the time without movement.
	function settle(phase) {
		wrong.clear();
		stage.dataset.wrong = '';
		delete stage.dataset.loose;
		if (phase === 'failed') pose(null, 'coy', { look: -1, up: 1 });
		else pose(0, phase === 'done' ? 'glad' : phase === 'same' ? 'asleep' : 'smug', { look: 0 });
	}

	// The result opens a pop-up over the page. The ending waits until it is closed.
	function afterPopup(show) {
		const popup = byId('update-modal');
		const watcher = new MutationObserver(look);
		function look() {
			if (!show || !stage || !popup.classList.contains('hidden')) return;
			watcher.disconnect();
			show();
			show = null;
		}
		watcher.observe(popup, { attributeFilter: ['class'] });
		watchers.push(watcher);
		queueMicrotask(look);
	}

	window.updateAnimations['pre-release-metronome'] = ({ view, phase, percent, section }) => {
		if (view !== 'pre-release') return clear();
		if (!stage) build();
		stage.dataset.section = section;
		const before = last;
		last = phase;
		if (phase === 'installing' && !still.matches) {
			if (before !== phase) {
				stop();
				settle(phase);
				stage.dataset.loose = '';
				order = Object.keys(MISHAPS).map((name) => [Math.random(), name]).sort().map(([, name]) => name);
				[queue, flying, sent] = [[], [], 0];
				keepTime();
			}
			while (sent < Math.min(order.length, Math.floor((percent || 0) / 10))) queue.push(order[sent++]);
			return;
		}
		if (phase === before) return;
		stop();
		if (before !== 'installing' || still.matches || !['done', 'failed'].includes(phase)) return settle(phase);
		[...flying, ...(phase === 'done' ? [...queue, ...order.slice(sent)] : [])].forEach((name) => set(name, true));
		pose(side, 'smug');
		afterPopup(phase === 'done' ? finish : fail);
	};
})();
