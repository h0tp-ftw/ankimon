/* Developer: who wrote this? Five of the shiftiest Pokémon line up against a height
   chart, and each fifth of the install clears one of them, until a single one is left. */
(() => {
	'use strict';

	// The sprites have no poses, so each one points with a piece of its own picture:
	// x, y, width and height of the piece, how to turn it, from which column it grows and how
	// far, and where the shoulder is. `eyes` are for the dark. `leave` is how it walks off:
	// time, steps, hops, and the stops along the way.
	const SUSPECTS = [
		{ number: 570, eyes: [[10, 31, 5, 7], [25, 31, 6, 7]], arm: [17, 45, 8, 18], turn: 'leg', grow: [7, 8], joint: [17, 42], leave: [1100, 22, 6, [0, 0], [1, 0]] },
		{ number: 827, eyes: [[5, 36, 6, 4], [18, 36, 8, 4]], arm: [11, 52, 8, 20], turn: 'leg', grow: [7, 8], joint: [15, 45], leave: [1900, 6, 0, [0, 0], [0.1, 0], [0.1, 0], [0.45, 0], [0.45, 0], [1, 0]] },
		{ number: 859, eyes: [[17, 18, 6, 11], [33, 20, 10, 10]], arm: [0, 34, 24, 8], grow: [6, 16], joint: [23, 34] },
		{ number: 678, eyes: [[12, 28, 5, 6], [26, 28, 7, 6]], arm: [5, 42, 12, 8], grow: [4, 14], joint: [16, 42], leave: [1400, 24, 0, [0, -6], [0.5, -14], [1, -6]] },
		{ number: 198, eyes: [[9, 23, 5, 4], [18, 23, 6, 6]], arm: [33, 27, 24, 24], turn: 'wing', grow: [2, 4], joint: [17, 30], leave: [1000, 8, 6, [0, 0], [0.1, -8], [1, -60]] },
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
	let [state, scene, pictures, ending] = [null, null, null, null];
	const part = (selector) => scene.querySelector(selector);
	const later = (ms, then) => timers.push(setTimeout(then, ms));
	const move = (element, frames, options) => still.matches || element.animate(frames, { fill: 'backwards', ...options });
	const hop = ({ body }, times, delay = 0) => move(body, [{ translate: '0 0' }, { translate: '0 -8px' }], { duration: 80, delay, iterations: times * 2, direction: 'alternate', easing: 'steps(2)' });

	// Draws the body row by row and the arm column by column, so that both bend without breaking a pixel.
	function pose({ element, body, image, eyes, arm: [x, y, w, h], turn, grow: [from, most], joint }, { lean = 0, reach = -1, dark = false } = {}) {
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
		for (let row = 0; row < height; row += 1) page.drawImage(image, 0, row, width, 1, ROOM - shift(row), row, width, 1);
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

	function peek(there) {
		if (!scene) {
			scene = Object.assign(document.createElement('div'), { className: 'lineup', ariaHidden: 'true', innerHTML: '<i class="lineup-peek"><canvas height="50"></canvas></i>' });
			content.before(scene);
			part('canvas').getContext('2d').drawImage(SUSPECTS[1].image, 0, 0);
			// Once the panels have scrolled away there is no edge to look over.
			(content.onscroll = () => { scene.firstChild.hidden = content.scrollTop > 0; })();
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
			${SUSPECTS.map(({ image }, slot) => `<i class="suspect" style="--slot: ${slot}; --w: ${image.naturalWidth}; --h: ${image.naturalHeight}">
				<b><img src="${image.src}" alt=""><canvas></canvas></b>${['halo', 'cleared', 'drop', 'drop', 'note'].map(draw).join('')}</i>`).join('')}</div></div>`);
		scene.querySelectorAll('.suspect').forEach((element, slot) => {
			const suspect = Object.assign(SUSPECTS[slot], { element, slot, body: element.querySelector('b') });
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
		[[-5, -1], [3, 0], [14, 1.2], [10, 1]].slice(still.matches ? 3 : 0).forEach(([lean, reach], index) => later(index * 80, () => pose(LAST, { lean, reach })));
		later(400, () => ORDER.forEach((suspect) => {
			const left = suspect.element.matches('.gone');
			pose(suspect, { lean: 10, reach: 1 });
			if (left) walkIn(suspect, suspect.slot * 50);
		}));
		later(800, blame);
		['caught', 'turned'].forEach((name, index) => later(1300 + index * 400, () => part('.culprit').classList.add(name)));
		later(3000, close);
	}

	// The lamp goes along its rail to the disc in the dialogue box, which grows eyes.
	function blame() {
		const [lamp, row, disc] = [part('.lineup-lamp'), part('.lineup-row'), box.querySelector('img')];
		const [{ left, bottom }, at, top] = [box, disc, scene].map((element) => element.getBoundingClientRect());
		// A narrow window has no room for the disc, so there it only comes for this.
		const middle = Math.round((at.width ? at.left + at.width / 2 : left + 50) - top.left);
		const depth = Math.round((at.width ? at.bottom - 3 : bottom - 30) - top.bottom);
		scene.dataset.act = 'blame';
		lamp.style.left = `${middle - row.offsetLeft + row.offsetWidth / 2}px`;
		scene.insertAdjacentHTML('beforeend', `<i class="culprit" style="left: ${middle}px; top: calc(100% + ${depth}px)">
			${beam(80, Math.round(top.height) + depth - lamp.offsetTop - 14)}<b><img src="${disc.src}" alt="">${draw('eyes')}${draw('pupils')}</b>${draw('drop')}</i>`);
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
			SUSPECTS.forEach((suspect) => pose(suspect, { lean: still.matches ? 0 : lean }));
		}));
		later(3100, close);
	}

	function close() {
		scene.dataset.act = 'over';
		scene.classList.remove('open');
		later(still.matches ? 0 : 420, () => {
			clear();
			peek(state.phase === 'failed');
		});
	}
	function clear() {
		timers.splice(0).forEach(clearTimeout);
		ending?.disconnect();
		scene?.remove();
		content.onscroll = ending = scene = null;
	}

	function show({ phase, percent }) {
		if (phase === 'installing') {
			if (ending) clear();
			if (!scene?.classList.contains('open')) open(percent);
			question(percent);
		} else if (['done', 'failed'].includes(phase) && scene?.classList.contains('open')) {
			// The result covers the page until the player closes it.
			const look = () => {
				if (scene.dataset.act !== 'watch' || !popup.classList.contains('hidden')) return;
				timers.splice(0).forEach(clearTimeout);
				scene.getAnimations({ subtree: true }).forEach((one) => one.cancel());
				(phase === 'done' ? accuse : lightsOut)();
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
		const here = ['source', 'current'].includes(next.view) && !document.body.classList.contains('ankimon-sprites-hidden');
		if (!here || state?.view !== next.view) clear();
		state = next;
		if (!here) return;
		pictures ||= Promise.all(SUSPECTS.map((suspect) => {
			suspect.image = Object.assign(new Image(), { src: `../../user_files/sprites/front_default_gif/${suspect.number}.gif` });
			return suspect.image.decode();
		}));
		// Without their pictures nobody shows up.
		pictures.then(() => { if (state === next) show(next); }, () => {});
	};
})();
