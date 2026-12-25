/* Developer: who wrote this? Five of the shiftiest Pokémon line up against a height
   chart, and each fifth of the install clears one of them, until a single one is left.
   In the end they are tired of standing, so they sit down there and the light goes low.
   Without sprites, the suspects are the avatars of accounts that have no picture. */
(() => {
	'use strict';

	// The sprites have no poses, so each one points with a piece of its own picture:
	// x, y, width and height of the piece, how to turn it, from which column it grows and how
	// far, and where the shoulder is. `eyes` are for the dark. `leave` is how it walks off:
	// time, steps, hops, and the stops along the way. `sit` folds the legs up: from which row and
	// how many. `head` can nod: where it ends, and from which row and column on it is the body.
	// `lid` is where to find the colors of a closed eye.
	const SUSPECTS = [
		{ number: 570, eyes: [[10, 31, 5, 7], [25, 31, 6, 7]], arm: [17, 45, 8, 18], turn: 'leg', grow: [7, 8], joint: [17, 42], sit: [51, 8], head: [45, 45, 47], lid: [[19, 34], [10, 40]], leave: [1100, 22, 6, [0, 0], [1, 0]] },
		{ number: 827, eyes: [[5, 36, 6, 4], [18, 36, 8, 4]], arm: [11, 52, 8, 20], turn: 'leg', grow: [7, 8], joint: [15, 45], sit: [49, 7], head: [45, 36, 30], lid: [[22, 35], [15, 28]], leave: [1900, 6, 0, [0, 0], [0.1, 0], [0.1, 0], [0.45, 0], [0.45, 0], [1, 0]] },
		{ number: 859, eyes: [[17, 18, 6, 11], [33, 20, 10, 10]], arm: [0, 34, 24, 8], grow: [6, 16], joint: [23, 34], sit: [45, 11], head: [34, 34, 67], lid: [[30, 20], [30, 8]] },
		{ number: 678, eyes: [[12, 28, 5, 6], [26, 28, 7, 6]], arm: [5, 42, 12, 8], grow: [4, 14], joint: [16, 42], sit: [56, 12], head: [37, 24, 33], lid: [[20, 33], [30, 45]], leave: [1400, 24, 0, [0, -6], [0.5, -14], [1, -6]] },
		{ number: 198, eyes: [[9, 23, 5, 4], [18, 23, 6, 6]], arm: [33, 27, 24, 24], turn: 'wing', grow: [2, 4], joint: [17, 30], sit: [57, 5], head: [37, 27, 34], lid: [[12, 16], [25, 45]], leave: [1000, 8, 6, [0, 0], [0.1, -8], [1, -60]] },
	];
	const SPRITES = SUSPECTS.map((suspect) => ({ ...suspect, duck: 0, src: `../../user_files/sprites/front_default_gif/${suspect.number}.gif` }));
	// Such an avatar is blocks in one color, the same on both sides. This is the left half and the
	// middle: o is an eye, m the mouth and a an arm. The number says where the eyes look.
	const AVATARS = [
		['grass', 4, '#../.#./.##/.o#/.##/a##/.#.'], ['fire', 1, '##./##./###/#o#/.##/a##/.##/.#.'], ['psychic', 4, '#.#/###/#o#/##m/.##/a##/.#.'],
		['electric', 1, '..#/.##/.o#/.##/a##/.##/###/#.#'], ['water', 4, '.##/.##/.o#/.##/a##/.##/#.#'],
	];
	const LAST = SUSPECTS[2];          // Impidimp is never cleared.
	const ORDER = [4, 0, 3, 1].map((who) => SUSPECTS[who]);
	const SHUFFLED = [2, 4, 3, 1, 0];  // Where they stand once the light is back
	const ROOM = 44;                   // Of the canvas, left of the sprite, for the arm

	// One letter is one pixel and one color.
	const ART = {
		shade: '.......LL......./.....LLLLLL...../....LLLLLLLL..../...LLLLLLLLLL.../..LLLLLLLLLLLL../.DDDDDDDDDDDDDD./.....WWWWWW...../......WWWW......',
		cleared: '.WWWWWWWWW./WWWWWWWWWWW/WWWWWWWWGWW/WWWWWWWGGWW/WWGWWGGWWWW/WWGGGGWWWWW/WWWGGWWWWWW/WWWWWWWWWWW/.WWWWWWWWW./....WWW..../....WW...../....W......',
		halo: '...WWWWWWWWW.../.WW.........WW./WW...........WW/.WW.........WW./...WWWWWWWWW...',
		drop: '..B../..B../.BBB./BWBBB/BWBBB/.BBB.', note: '..NNNNN/..N...N/..N...N/.NN..NN/NNN.NNN/NN..NN.',
		eyes: `KKKKKK.KKKKKK/${'KWWWWK.KWWWWK/'.repeat(5)}KKKKKK.KKKKKK`, pupils: 'KK.....KK/KK.....KK',
		at20: 'NNN.NNN/..N.N.N/NNN.N.N/N...N.N/NNN.NNN', at40: 'N.N.NNN/N.N.N.N/NNN.N.N/..N.N.N/..N.NNN', at60: 'NNN.NNN/N...N.N/NNN.N.N/N.N.N.N/NNN.NNN',
	};
	const svg = (name, w, h, paths) => `<svg class="${name}" style="--w: ${w}; --h: ${h}" viewBox="0 0 ${w} ${h}" shape-rendering="crispEdges">${paths.join('')}</svg>`;
	const draw = (name, _, all, rows = ART[name].split('/')) => svg(name, rows[0].length, rows.length, rows.flatMap((row, y) =>
		[...row.matchAll(/(\w)\1*/g)].map(({ 0: { length }, 1: letter, index }) => `<path class="${letter}" d="M${index} ${y}h${length}v1h-${length}z"/>`)));
	// Light widens by whole pixels, from 16 to `wide`.
	const beam = (wide, long) => svg('beam', wide, long, Array.from({ length: (wide - 12) / 4 }, (_, row, all = (wide - 12) / 4) =>
		`<path d="M${wide / 2 - 8 - row * 2} ${Math.round(row * long / all)}h${16 + row * 4}V${Math.round((row + 1) * long / all)}h-${16 + row * 4}z"/>`));

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [popup, box, content] = ['#update-modal', '#update-dialogue', '.content-scroll'].map((selector) => document.querySelector(selector));
	const timers = [];
	let [state, scene, looks, hidden, ending, rested] = [null, null, null, null, null, ''];
	const part = (selector) => scene.querySelector(selector);
	const later = (ms, then) => timers.push(setTimeout(then, ms));
	const move = (element, frames, options) => still.matches || element.animate(frames, { fill: 'backwards', ...options });
	const hop = ({ body }, times, delay = 0) => move(body, [{ translate: '0 0' }, { translate: '0 -8px' }], { duration: 80, delay, iterations: times * 2, direction: 'alternate', easing: 'steps(2)' });

	// A picture made of rectangles: a color, how strong it is, and where
	function sketch(width, height, parts) {
		const canvas = Object.assign(document.createElement('canvas'), { width, height });
		const [pen, theme] = [canvas.getContext('2d'), getComputedStyle(document.documentElement)];
		parts.forEach(([color, globalAlpha, ...at]) => Object.assign(pen, { fillStyle: theme.getPropertyValue(`--type-${color}`) || color, globalAlpha }).fillRect(...at));
		return canvas.toDataURL();
	}
	// It bends like the sprites, at the same kind of places. Its arms stay behind the edge, so it ducks lower.
	function avatar([dye, glance, art]) {
		const rows = art.split('/').map((half) => half + half[1] + half[0]);
		const height = rows.length * 8 + 2;
		const blocks = rows.flatMap((row, y) => [...row].map((kind, x) => ({ kind, x: x * 8 + 1, y: y * 8 + 1, above: rows[y - 1]?.[x], below: rows[y + 1]?.[x] }))).filter(({ kind }) => kind !== '.');
		const empty = (kind = '.') => kind === '.';
		const eyes = blocks.filter(({ kind }) => kind === 'o').map(({ x, y }) => [x, y + 2, 8, 6]);
		const shoulder = blocks.find(({ kind }) => kind === 'a').y - 1;
		const src = sketch(42, height, [...blocks.map(({ x, y }) => ['black', 1, x - 1, y - 1, 10, 10]), ...blocks.flatMap(({ kind, x, y, above, below }) => [
			[dye, 1, x, y, 8, 8], ['white', empty(above) ? 0.4 : 0, x, y, 8, 2], ['black', empty(below) ? 0.3 : 0, x, y + 6, 8, 2], ['black', kind === 'm' ? 1 : 0, x, y + 2, 8, 2],
			...(kind === 'o' ? [['white', 1, x, y + 2, 8, 6], ['black', 1, x, y + 2, 8, 1], ['black', 1, x + glance, y + 3, 3, 4]] : []),
		])]);
		return { src, eyes, arm: [0, shoulder, 9, 10], turn: '', grow: [4, 18], joint: [8, shoulder], sit: [height - 8, 6], head: [shoulder, shoulder, 0], lid: [[eyes[0][0], eyes[0][1] - 1], [eyes[0][0], eyes[0][1]]], duck: 8 };
	}
	// What they accuse when the picture in the dialogue box isn't there either
	const ball = () => sketch(32, 32, [['black', 1, 0, 15], ['poison', 1, 0, 14], ['black', 0.3, 0, 14], ['poison', 1, 1, 12]].flatMap(([color, alpha, up, far]) =>
		Array.from({ length: far * 2 }, (_, row, half = Math.round(Math.sqrt(far ** 2 - (row + 0.5 - far) ** 2))) => [color, alpha, 16 - up - half, 16 - up - far + row, half * 2, 1])).concat([['white', 1, 8, 6, 4, 2], ['white', 1, 7, 8, 3, 2]]));

	// Everybody's looks. They are all avatars as soon as one sprite is missing.
	function cast() {
		const bare = document.body.classList.contains('ankimon-sprites-hidden');
		if (bare === hidden) return looks;
		hidden = bare;
		const load = (all) => Promise.all(all.map((look) => {
			look.image ||= Object.assign(new Image(), { src: look.src });
			return look.image.decode();
		})).then(() => all);
		const mine = looks = (bare ? Promise.reject() : load(SPRITES)).catch(() => load(AVATARS.map(avatar))).then((all) => (looks === mine ? wear(all) : looks));
		return mine;
	}
	// The player can hide the sprites at any time. Everybody goes on with what they were doing.
	const recast = new MutationObserver(cast);
	function wear(all) {
		all.forEach((look, slot) => Object.assign(SUSPECTS[slot], look));
		if (!scene) return;
		overEdge();
		const orb = part('.culprit img');
		if (orb) orb.src = blamed();
		SUSPECTS.filter(({ element }) => scene.contains(element)).forEach((suspect) => {
			dress(suspect);
			if (!suspect.how) return;
			// Only the looks are new. Who was cleared stays cleared.
			const { className } = suspect.element;
			pose(suspect, suspect.how);
			suspect.element.className = className;
		});
	}
	function dress({ element, body, image }) {
		element.style.setProperty('--w', image.naturalWidth);
		element.style.setProperty('--h', image.naturalHeight);
		body.querySelector('img').src = image.src;
	}
	function blamed(orb = box.querySelector('img')) {
		return hidden || !orb.naturalWidth ? ball() : orb.src;
	}

	// Draws the body row by row and the arm column by column, so that both bend without breaking a pixel.
	function pose(suspect, how = {}) {
		suspect.how = how;
		const { lean = 0, reach = -1, dark = false, low = 0, nod = 0, sleepy = 0 } = how;
		const { element, body, image, eyes, arm: [x, y, w, h], turn, grow: [from, most], joint, sit: [knee, legs], head: [neck, side, edge] } = suspect;
		const { naturalWidth: width, naturalHeight: height } = image;
		const paper = (canvas, wide, high) => Object.assign(canvas, { width: wide, height: high }).getContext('2d');
		const page = paper(body.querySelector('canvas'), ROOM + width, height);
		element.className = 'suspect puppet';
		if (dark) {
			page.fillStyle = 'white';
			eyes.forEach(([left, top, wide, high]) => page.fillRect(ROOM + left, top, wide, high));
			eyes.forEach(([left, top, , high]) => page.clearRect(ROOM + left + 1, top + (high >> 1) - 1, 2, 2));
			return;
		}
		const shift = (row) => Math.round(lean * (1 - row / height));
		const strip = (row, left, right, down = 0) => page.drawImage(image, left, row, right - left, 1, ROOM + left - shift(row), row + down, right - left, 1);
		for (let row = side; row < height; row += 1) if (row < knee || row >= knee + low) strip(row, row < neck ? edge : 0, width, row < knee ? low : 0);
		for (let row = 0; row < neck; row += 1) strip(row, 0, row < side ? width : edge, low + nod);
		if (sleepy) shut(page, suspect, ROOM - shift(eyes[0][1]), low + nod, sleepy);
		if (reach < 0) return;
		const [long, thick] = turn === 'leg' ? [h, w] : [w, h];
		const limb = document.createElement('canvas');
		const paint = paper(limb, long, thick);
		if (turn) paint.transform(...(turn === 'leg' ? [0, 1, -1, 0, h, 0] : [-1, 0, 0, 1, w, 0]));
		paint.drawImage(image, x, y, w, h, 0, 0, w, h);
		const longer = Math.round(most * reach);
		for (let at = 0; at < long + longer; at += 1) {
			page.drawImage(limb, long - 1 - (at < from ? at : Math.max(from, at - longer)), 0, 1, thick,
				ROOM + joint[0] - shift(joint[1]) - at, joint[1] + Math.round(at * 0.4), 1, thick);
		}
	}

	// Lids in a color of the sprite, down to where it is dreaming
	function shut(page, { image, eyes, lid: [skin, lash] }, left, top, share) {
		const dye = ([fromX, fromY], ...where) => page.drawImage(image, fromX, fromY, 1, 1, ...where);
		page.imageSmoothingEnabled = false;
		eyes.forEach(([x, y, w, h]) => {
			const deep = Math.ceil((h + 1) * share);
			dye(skin, left + x, top + y, w, deep);
			dye(lash, left + x, top + y + deep - 1 - (share === 1 ? 2 : 0), w, 1);
		});
	}

	function overEdge() {
		const [page, { image, duck }] = [part('canvas').getContext('2d'), SUSPECTS[1]];
		page.clearRect(0, 0, 300, 50);
		page.drawImage(image, 0, duck);
		if (rested) shut(page, SUSPECTS[1], 0, duck, rested === 'done' ? 1 : 0.5);
	}
	function peek(there) {
		if (!scene) {
			scene = Object.assign(document.createElement('div'), { className: 'lineup', ariaHidden: 'true', innerHTML: '<i class="lineup-peek"><canvas height="50"></canvas></i>' });
			content.before(scene);
			overEdge();
			// Once the panels have scrolled away there is no edge to look over, only one to sleep on.
			(content.onscroll = () => { scene.classList.toggle('scrolled', content.scrollTop > 0); })();
		}
		scene.dataset.act = there ? 'peek' : '';
	}

	function open(percent) {
		peek(false);
		// The page moves down for the wall. Without room for that, it hangs over the panels.
		if (box.getBoundingClientRect().bottom + parseInt(getComputedStyle(scene).getPropertyValue('--wall'), 10) > innerHeight) {
			scene.style.setProperty('--wall', `${[...document.querySelectorAll('.side')].find((side) => side.offsetHeight).offsetHeight}px`);
			scene.classList.add('over');
			content.firstElementChild.prepend(scene);
		}
		scene.insertAdjacentHTML('beforeend', `<div class="lineup-view"><div class="lineup-row">
			${['at20', 'at40', 'at60'].map((mark) => draw(mark).repeat(2)).join('')}<i class="lineup-lamp">${beam(116, 200)}${draw('shade')}</i>
			${SUSPECTS.map((_, slot) => `<i class="suspect" style="--slot: ${slot}">
				<b><img alt=""><canvas></canvas></b>${['halo', 'cleared', 'drop', 'drop', 'note'].map(draw).join('')}</i>`).join('')}</div></div>`);
		scene.querySelectorAll('.suspect').forEach((element, slot) => {
			const suspect = Object.assign(SUSPECTS[slot], { element, slot, body: element.querySelector('b'), how: null });
			dress(suspect);
			if (still.matches) pose(suspect);
			if (ORDER.slice(0, Math.floor(percent / 20)).includes(suspect)) element.classList.add('gone');
			else walkIn(suspect, slot * 70);
		});
		scene.dataset.act = 'watch';
		void scene.offsetHeight;
		scene.classList.add('open');
	}

	// To the edge of the window, which is where they come from and go to.
	const away = ({ element }) => scene.offsetWidth - part('.lineup-row').offsetLeft - element.offsetLeft + part('.lineup-row').offsetWidth / 2 + 60;
	function walkIn(suspect, delay) {
		move(suspect.element, [{ translate: `${away(suspect)}px 0` }, { translate: '0 0' }], { duration: 380, delay, easing: 'steps(9)' });
		hop(suspect, 2, delay);
	}
	function letGo(suspect) {
		const { element, leave: [duration, steps, hops, ...stops] } = suspect;
		if (element.matches('.free, .gone')) return;
		element.classList.add('free');
		hop(suspect, 2);
		later(still.matches ? 0 : 380, () => {
			const far = away(suspect);
			// Murkrow takes something along that isn't its own.
			const load = suspect === ORDER[0] ? [[part('.at60 + .at60'), [[0, 0], [0, 0], [1, -60]]]] : [];
			[[element, stops], ...load].forEach(([who, way]) => {
				who.classList.add('gone');
				move(who, way.map(([x, y]) => ({ translate: `${x * far}px ${y}px`, visibility: 'visible', easing: `steps(${steps})` })), { duration });
			});
			hop(suspect, hops);
		});
	}

	// The lamp comes down on whoever is being asked, all the way to the head.
	function question(percent) {
		const cleared = Math.min(4, Math.floor(percent / 20));
		const share = percent / 20 - cleared;
		const asked = percent === null ? null : ORDER[cleared] || LAST;
		const lamp = part('.lineup-lamp');
		ORDER.slice(0, cleared).forEach(letGo);
		SUSPECTS.forEach((suspect) => ['asked', 'sweats'].forEach((name, index) => suspect.element.classList.toggle(name, suspect === asked && share >= index * 0.4)));
		lamp.classList.toggle('searching', !asked);
		lamp.style.setProperty('--slot', (asked || LAST).slot);
		lamp.style.setProperty('--low', asked ? `${Math.round(share * (asked.element.offsetTop - lamp.offsetTop - 18) / 2) * 2}px` : 0);
	}

	// They all know who it was.
	function accuse() {
		scene.dataset.act = 'accuse';
		[[-5, -1], [3, 0], [14, 1.2], [10, 1]].forEach(([lean, reach], index) => later(index * 80, () => pose(LAST, { lean, reach })));
		later(400, () => ORDER.forEach((suspect) => {
			const left = suspect.element.matches('.gone');
			pose(suspect, { lean: 10, reach: 1 });
			if (left) walkIn(suspect, suspect.slot * 50);
		}));
		later(800, blame);
		['caught', 'turned'].forEach((name, index) => later(1300 + index * 400, () => part('.culprit').classList.add(name)));
		later(2500, () => rest('done'));
	}

	// The lamp goes along its rail to the orb in the dialogue box, which grows eyes.
	function blame() {
		const [lamp, row, orb] = [part('.lineup-lamp'), part('.lineup-row'), box.querySelector('img')];
		const [{ left, bottom }, at, top] = [box, orb, scene].map((element) => element.getBoundingClientRect());
		// A narrow window has no room for the orb, so there it only comes for this.
		const middle = Math.round((at.width ? at.left + at.width / 2 : left + 50) - top.left);
		const depth = Math.round((at.width ? at.bottom : bottom - 30) - top.bottom);
		scene.dataset.act = 'blame';
		lamp.style.left = `${middle - row.offsetLeft + row.offsetWidth / 2}px`;
		scene.insertAdjacentHTML('beforeend', `<i class="culprit ${at.width ? '' : 'alone'}" style="left: ${middle}px; top: calc(100% + ${depth}px)">
			${beam(80, Math.round(top.height) + depth - lamp.offsetTop - 14)}<b><img src="${blamed(orb)}" alt="">${draw('eyes')}${draw('pupils')}</b>${draw('drop')}</i>`);
	}

	// Nobody has seen anything: they swap places in the dark, then rock and whistle.
	function lightsOut() {
		scene.dataset.act = 'dark';
		SUSPECTS.forEach((suspect) => pose(suspect, { dark: true }));
		part('.lineup-lamp').style.setProperty('--slot', 2);
		later(400, () => SUSPECTS.forEach((suspect, index) => {
			suspect.element.style.setProperty('--slot', SHUFFLED[index]);
			hop(suspect, 3);
		}));
		[3, -3, 3, -3, 3].forEach((lean, index) => later(1200 + index * 380, () => {
			scene.dataset.act = 'innocent';
			SUSPECTS.forEach((suspect) => pose(suspect, { lean }));
		}));
		later(3100, () => rest('failed'));
	}

	// The wall gets lower and darker, and one after another they sit down and doze off. After a failure
	// they stay awake, because it isn't over. Where the wall hangs over the panels, only Nickit stays.
	function rest(phase) {
		const doze = () => {
			rested = phase;
			scene.classList.add('dozes');
			overEdge();
		};
		ending.disconnect();
		if (scene.matches('.over')) {
			scene.classList.remove('open');
			later(still.matches ? 0 : 420, () => {
				clear();
				peek(true);
				doze();
			});
			return;
		}
		doze();
		scene.classList.toggle('awake', phase === 'failed');
		scene.dataset.act = 'rest';
		part('.lineup-lamp').style.left = '';
		part('.lineup-lamp').style.setProperty('--slot', 2);
		[1, 0, 4, 3, 2].forEach((who, turn) => {
			const suspect = SUSPECTS[who];
			const { sit: [, legs], element } = suspect;
			const sits = [[0, { sleepy: 0.5 }], [400, { low: legs >> 1, sleepy: 0.5 }], [470, { low: legs, sleepy: 0.5 }]];
			if (phase === 'done') sits.push([900, { low: legs, nod: 1, sleepy: 1 }], [1000, { low: legs, nod: 3, sleepy: 1 }]);
			if (still.matches) sits.splice(0, sits.length - 1);
			sits.forEach(([ms, how]) => later(still.matches ? 0 : ms + (ms && turn * 330), () => {
				pose(suspect, how);
				element.style.setProperty('--down', how.low || 0);
			}));
		});
		// The orb has a look whether they are all asleep.
		const orb = part('.culprit');
		[[2700, 'peeks'], [3300, 'caught']].forEach(([ms, name]) => later(ms, () => orb?.classList.add(name)));
		later(3800, () => {
			orb?.remove();
			scene.classList.add('quiet');
		});
	}
	function clear() {
		timers.splice(0).forEach(clearTimeout);
		ending?.disconnect();
		scene?.remove();
		content.onscroll = ending = scene = null;
		rested = '';
	}

	function show({ phase, percent }) {
		if (rested === phase) return;
		if (phase === 'installing') {
			if (ending || rested) clear();
			if (!scene?.classList.contains('open')) open(percent);
			question(percent);
		} else if (['done', 'failed'].includes(phase) && scene?.classList.contains('open')) {
			// The result covers the page until the player closes it.
			const look = () => {
				if (scene.dataset.act !== 'watch' || !popup.classList.contains('hidden')) return;
				timers.splice(0).forEach(clearTimeout);
				scene.getAnimations({ subtree: true }).forEach((one) => one.cancel());
				if (still.matches) rest(phase); else (phase === 'done' ? accuse : lightsOut)();
			};
			ending ||= new MutationObserver(look);
			ending.observe(popup, { attributeFilter: ['class'] });
			look();
		} else {
			if (scene && !['', 'peek'].includes(scene.dataset.act)) clear();
			peek(!['same', 'done'].includes(phase));
		}
	}

	window.updateAnimations['developer-blame'] = (next) => {
		const here = ['source', 'current'].includes(next.view);
		if (!here || state?.view !== next.view) clear();
		state = next;
		if (!here) return recast.disconnect();
		recast.observe(document.body, { attributeFilter: ['class'] });
		cast().then(() => { if (state === next) show(next); });
	};
})();
