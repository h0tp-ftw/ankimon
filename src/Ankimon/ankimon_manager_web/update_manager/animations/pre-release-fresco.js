// Pre-release: the red gem is an old master in a gilded frame, and a small Smeargle restores it.
// Every 3 percent is one more brush stroke, but its back is in the way. What it has made of
// the painting only shows at the end, when the frame fills the window. Then everybody steps back while the
// museum turns its lights down. The page hangs on the same wall, and the painting beside it, over the sidebar.
(() => {
	'use strict';
	// One letter is one pixel in one color of INK. From the left: Smeargle from behind, the face that
	// goes over that, a sheet with somebody under it, the arm and tail, and two parts of the frame.
	const SHEET = `
		...........oo...............osssccccccccssssso......................p...........oooooo.ooo
		..........occo.............oboooooooooooooooobo....................ppp.........ohhhyyoohhyo
		..........occo............obbbocccccccccccsobbbo...................pppp........ohyyynohyyyno
		.......oooocccoooo........obbbocEWWEccEWWEsobbbo..................pppqp........ohynooyyyonno
		.....oocccccccccccoo......obbdocKkwBccKkwBsobbdo..................ppqqq........oyyohhhyyyooo
		....occcccccccccccsso.....obbdockkwwcckkwwsobbdo...................pqqo........oynohooohyyo
		...occccccccccccccssso....obdoosrrccooccrrsoobdo...................occo.........ooyhoyohyyyo
		...occccccccccccccssso....oddo.omccccccccmo.oddo....................osso.......ohyyyhhhyyynyo
		..occcccccccccccccsssso....oo..ocmmmmmmmmco..oo......................osoo......ohyyyyyyyynno
		..occccccccccccccssssso.........occccccsso......................oooooocccoo....oyynoyyynnoo
		..osccccccccccccsssssso..........bbbbbbbb.....................oocccccoccsoso....onnonyyno
		...osssccccccccssssso.........................................sccccsscsssoso.....oo.onno
		..oboosssssssssssooobo.................ooooo..................ssssooooooooso.........oyo
		.obbbooooooooooooobbbbo.............ooossswwoo...........pp...oooo......ocso..........o
		.obbbdosscccccsssobbbbo..........ooowwwwwswwwwoo........ppp.............ocso
		.obbdossccccccccssobbdo........oowwwsswwwwswwwwwoo......pqq............ocso..........ooooooo
		.obdoosssssssssssoobddo......oowwwwwwwswwwwwwswwwwo.....occo..........ocso.........oohyohoyhoo
		.oddo.obbbbbbbbbo.oddo......owwwsoooooooooooowwswwwo....oco........ooocso.........ohyohyyyhoyho
		..oo..odddbbddddo..oo......owwwsoobbboobbbooowwswwwwoo.occo.....ooocccso.........ohyohyyyyyhoyho
		.......occcccccsso........owwwsooobkkoobkkoooowwwsswwwooco.....occcssoo..........oyohyyohoyyhoyo
		....oooccccccccccsso.....owwswsooobkkoobkkoooowwwwwwswwwco......ooooo...........oooyyyohhhoyyyooo
		...occcocccccccccssso....owwwwwsooooooooooooosswwwsswwwswwwo...................ohhyonyoyyyoynoyhho
		..occsooccgcgcgccssso....osswwwwwssssssssssswwwwswwwwwsswwwwo..................oyynoonyyyyynoonyyo
		..ocso.occgcgcgccssso.....oosssswwwwwsswwwwwwssssswwwwwsssoo....................onno.ooooooo.onno
		..occo.occcgggcccssso.......ooooooooooooooooooooooooooooooo......................oo...........oo
		...oo..occgggggccssso
		.......occcgggccsssso
		.......occcccccccssso
		......occcccccccssso
		.....occcccccccccssso
		.....ocscsooocccssso
		.....obbbo...obbbbo
		....occcso...occcso
		....oooooo...oooooo`.trim().split('\n').map((row) => row.trim());
	const [BACK, FACE, HEAP, ARM, CORNER, CREST] = [[0, 0], [25, 0], [25, 12], [62, 0], [79, 0], [79, 15]];
	// A color of the page, and how much white and black go over it.
	const INK = {
		o: ['dark', 0, 0.6], b: ['dark'], d: ['dark', 0, 0.3], m: ['dark', 0, 0.45], c: ['rock', 0.72], s: ['rock', 0.6, 0.22], r: ['rock', 0.72],
		g: ['grass', 0, 0.3], p: ['grass'], q: ['grass', 0, 0.3], h: ['ground', 0.55], y: ['ground'], n: ['ground', 0, 0.35],
		w: ['white'], k: ['black'], W: ['white'], K: ['black'], B: ['white'], E: ['dark'],
	};
	const FRONT = { ...INK, g: INK.c };
	const HAPPY = { ...FRONT, w: INK.c, k: INK.c, E: INK.c, W: INK.o, K: INK.o, B: INK.o, r: ['fire', 0.45] };
	const LINEN = { ...INK, w: ['steel', 0.75], s: ['steel', 0.3], b: ['white'] };

	const theme = getComputedStyle(document.documentElement);
	const colors = {};
	function fill(context, width, height, ink) {
		for (let at = 0; at < width * height; at += 1) {
			const [x, y] = [at % width, Math.floor(at / width)];
			const [name, white, black] = ink(x, y) || [];
			if (name) colors[name] ||= theme.getPropertyValue(`--type-${name}`) || name;
			[[colors[name], name ? 1 : 0], ['white', white], ['black', black]].forEach(([fillStyle, globalAlpha]) => {
				if (globalAlpha) Object.assign(context, { fillStyle, globalAlpha }).fillRect(x, y, 1, 1);
			});
		}
	}
	const drawn = ([left, top], inks = INK) => (x, y) => inks[SHEET[top + y][left + x]];

	// As a guest in Experimental or Developer it paints the yellow gem or the toxic orb: the same colors, but a little changed.
	const HUES = {
		experimental: { fire: ['electric', 0.05], ground: ['electric', 0.2], fighting: ['electric', 0, 0.3] },
		developer: { fire: ['poison', 0.4], fighting: ['poison', 0.05, 0.1], poison: ['ground', 0, 0.1] },
	};
	let section = '';
	const hue = (paint) => (x, y) => {
		const [name, white = 0, black = 0] = paint(x, y) || [];
		const [other, lighter = 0, darker = 0] = HUES[section]?.[name] || [name];
		return name && [other, Math.min(1, white + lighter), Math.min(1, black + darker)];
	};

	// The painting, 44 by 44: as it was, and as Smeargle leaves it.
	const far = (x, y, left, top, wide, high) => Math.hypot((x - left) / wide, (y - top) / high);
	const SPOTS = [[13, 19, 4], [19, 25, 3], [28, 22, 5], [27, 10, 4], [18, 7, 2]];
	function masterpiece(x, y) {
		const orb = section === 'developer' ? far(x, y, 21.5, 17, 13.5, 13.5) : 2;
		if (orb < 1) {
			if (orb > 0.92) return ['fighting', 0, 0.5];
			if (far(x, y, 15.5, 11, 2.6, 2.2) < 1) return ['white'];
			return SPOTS.some(([left, top, size]) => far(x, y, left, top, size, size) < 1) ? ['fighting', 0, 0.2] : ['fire', 0, far(x, y, 16, 11, 20, 20) / 4];
		}
		const off = (x - 21.5) / (y < 12 ? 9 + (y - 4) * 0.8 : 15.4 - (y - 12) * 0.86);
		const ruff = far(x, y, 21.5, 32, 15, 5);
		const glow = far(x, y, 18, 15, 30, 30) + (x + y) % 2 * 0.12;
		if (section !== 'developer' && y > 3 && y < 30 && Math.abs(off) <= 1) {
			if (y === 4 || Math.abs(off) > 0.92) return ['fighting', 0, 0.6];
			if (y > 12) return [['fire', 0.1], ['white'], ['fire', 0.2], ['fighting', 0.1], ['fighting', 0, 0.2]][Math.floor(off * 2.5 + 2.5)];
			return y === 12 ? ['fighting', 0.1] : Math.abs((off + 1) * 1.5 % 1 - 0.5) * 16 < y - 4 ? ['ground', 0.3] : ['fire', 0.1];
		}
		if (ruff < 1) return ruff > 0.85 ? ['steel', 0, 0.45] : x % 3 ? ['white', 0, 0.05] : ['steel', 0.2, 0.15];
		if (y > 33 && Math.abs(x - 21.5) < 11 + (y - 33) * 1.1) return x === 21 && y % 3 === 0 ? ['ground', 0.3] : ['ghost', 0, 0.68];
		return ['dark', 0, glow < 0.62 ? 0.15 : glow < 0.86 ? 0.35 : glow < 1.1 ? 0.5 : 0.65];
	}
	function improved(x, y) {
		const bristle = (Math.floor(x / 4) * 73 + y * 179 + Math.floor(x / 4) * y * 7) % 17 * 0.012;
		const lump = Math.sin(y / 2.1) * 0.7 + Math.sin(x / 2.7) * 0.6;
		const [left, right] = [far(x, y, 15.5, 15, 4.6, 5.2), far(x, y, 28, 13, 3.4, 3.2)];
		const width = 15 * Math.sin(Math.PI * Math.min(1, Math.max(0, (y - 2 + lump) / 30)) ** 0.62) ** 0.5;
		const face = Math.abs(x - 21.5 + lump * 0.5) / (width || 1);
		if (left < 1) return far(x, y, 17, 17, 1.7, 1.7) < 1 ? ['black'] : left > 0.76 ? INK.o : ['white'];
		if (right < 1) return far(x, y, 29, 11.5, 1.2, 1.2) < 1 ? ['black'] : right > 0.7 ? INK.o : ['white'];
		if (x > 11 && x < 31 && Math.abs(y - 26.5 + ((x - 21) / 8) ** 2 * 3 + (x - 21) * 0.08) < 1) return ['fighting', 0, 0.6];
		if (x > 24 && x < 32 && Math.abs(y - 7.5 + (x - 27) * 0.3) < 0.7) return INK.m;
		if (y > 2 && face < 1) {
			if (face > 0.9 || y < 4) return ['fighting', 0, 0.3 + bristle];
			return far(x, y, 22, 21, 2.4, 1.6) < 1 ? ['fighting', 0, 0.1] : x + y * 0.4 < 28 ? ['fire', 0.12 + bristle] : ['fighting', 0.2 + bristle];
		}
		if (far(x, y, 21, 34, 17, 4.6) + lump * 0.07 < 1) return Math.abs(y - 33 - Math.abs(x % 6 - 3)) < 1 ? ['steel', 0, 0.2] : ['white', 0, bristle / 2];
		return y > 34 && Math.abs(x - 22) < 15 + lump ? ['poison', bristle] : ['water', bristle, 0.25];
	}
	// 32 strokes from the bottom to the top, four in a row, there and back.
	const STROKES = 32;
	function stroke(x, y) {
		const row = Math.min(7, Math.max(0, Math.floor((43 - y + Math.sin(x / 5) * 1.5) / 5.5)));
		const along = (row % 2 ? 43 - x : x) + y * 7 % 5 - 2;
		return row * 4 + Math.min(3, Math.max(0, Math.floor(along / 11)));
	}

	function gilding(x, y) {
		const crest = y < 10 && x > 20 && x < 40 && drawn(CREST)(x - 21, y);
		const [across, down] = [Math.min(x, 61 - x), Math.min(y - 4, 65 - y)];
		const deep = Math.min(across, down);
		const lit = deep === x || deep === y - 4;
		return crest || (deep >= 0 && across < 14 && down < 14 && drawn(CORNER)(across, down)) || [INK.o, ['ground', lit ? 0.6 : 0, 0.1],
			['ground', (x + y) % 4 < 2 ? 0.4 : 0, 0.1], ['ground', 0, 0.2], ['ground', 0, 0.55], ['ground', lit ? 0 : 0.4, 0.1], ['ground'],
			['ground', lit ? 0 : 0.3, lit ? 0.45 : 0], ['dark', 0, 0.75]][deep];
	}
	const cord = (x, y) => (far(x, y, 15.5, 2, 1.6, 1.6) < 1 ? ['steel', 0.4] : Math.floor(Math.abs(x - 15.5) * 0.7 + 2) === y && ['dark', 0.2]);
	const ladder = (x, y) => (x < 3 || x > 14 ? ['fire', x % 15 ? 0.1 : 0.4, x % 15 === 2 ? 0.6 : 0.35]
		: y % 9 === 4 ? ['fire', 0.3, 0.3] : y % 9 === 5 && ['fire', 0, 0.6]);
	// The paw that holds on to the frame.
	const grip = (x, y) => {
		const deep = Math.min(x, 6 - x) - (y > 5 ? 1 : 0);
		return deep + y > 0 && deep >= 0 && (deep * y === 0 || (y === 5 && deep === 1) ? INK.o : x > 3 ? INK.s : INK.c);
	};
	// A dust sheet, with a bulge where Smeargle hangs.
	const linen = (x, y) => {
		const fold = Math.sin(x / 3.2) + Math.sin(x / 7 + y / 19);
		const hem = 76 + fold * 1.5;
		const bulge = far(x, y, 36, 26, 14, 19) < 1 && (far(x, y, 32, 22, 14, 19) < 1 ? 0.85 : 0.15);
		return y <= hem && (x % 71 === 0 || y === 0 || y > hem - 1 ? INK.o : ['steel', bulge || (fold > 0.7 ? 0.8 : fold > -0.5 ? 0.6 : 0.3)]);
	};

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const pair = document.querySelector('.pair');
	const page = document.querySelector('.app-container');
	const icon = document.querySelector('#update-dialogue img');
	let later = 0;
	// It hangs up the wallpaper again once the window has its new size.
	const resized = new ResizeObserver(() => {
		clearTimeout(later);
		if (scene.size !== windowed()) later = setTimeout(rest, 150);
	});
	const themed = new MutationObserver(() => rest());
	// Without its icon the dialogue box has no room, so it hangs in the new version's panel. The icon goes in a
	// narrow window and with the sprites, and that can be long before there is a next percentage.
	const move = () => scene?.stage.classList.toggle('moved', !icon.offsetWidth);
	const iconed = new ResizeObserver(move);
	const windowed = () => `${innerWidth} ${innerHeight} ${document.documentElement.dataset.theme}`;
	let last = '';
	let scene = null;  // { stage, fresh, strokes, watch, show, night, size, aside }
	const clear = () => {
		clearTimeout(later);
		scene?.watch?.disconnect();
		[resized, themed, iconed].forEach((observer) => observer.disconnect());
		[scene?.show, scene?.night, scene?.stage].forEach((part) => part?.remove());
		scene = null;
	};
	const place = (element, values) => Object.entries(values).forEach(([name, value]) => element.style.setProperty(`--${name}`, value));

	// A part of the scene. With a place and a size it is a picture. Its name is also that of its animations.
	function make(parent, name, [left, top, width, height] = [], ink) {
		const element = Object.assign(document.createElement(ink ? 'canvas' : 'div'), { className: `fresco-${name}`, ariaHidden: 'true' }, ink && { width, height });
		if (ink) Object.assign(element.style, { left: `${left}px`, top: `${top}px` });
		place(element, { show: `fresco-show-${name}`, dusk: `fresco-dusk-${name}`, fall: `fresco-fall-${name}` });
		parent.append(element);
		if (ink) fill(element.getContext('2d'), width, height, ink);
		return element;
	}

	function build() {
		clear();
		const stage = make(pair, 'stage');
		make(stage, 'cord', [22, 1, 32, 14], cord);
		make(stage, 'painting', [16, 21, 44, 44], hue(masterpiece));
		scene = { stage, strokes: 0, fresh: make(stage, 'fresh', [16, 21, 44, 44], () => null).getContext('2d') };
		make(stage, 'dot', [46, 39, 2, 2], () => INK.o);
		make(stage, 'gilding', [7, 8, 62, 66], gilding);
		const crew = make(stage, 'crew');
		make(crew, 'ladder', [3, 34, 18, 120], ladder);
		const smeargle = make(make(crew, 'climber'), 'smeargle');
		make(smeargle, 'arm', [18, 7, 16, 21], drawn(ARM));
		make(smeargle, 'grip', [16, -5, 7, 25], grip);
		make(smeargle, 'back', [0, 0, 24, 34], drawn(BACK));
		[['front', FRONT], ['happy', HAPPY]].forEach(([mood, inks]) => {
			make(smeargle, mood, [0, 0, 24, 34], (x, y) => (y > 10 && y < 22 ? drawn(FACE, inks)(x, y - 11) : drawn(BACK, inks)(x, y)));
		});
		make(stage, 'linen', [2, 8, 72, 80], linen);
		make(stage, 'heap', [20, 76, 36, 13], drawn(HEAP, LINEN));
	}

	function paint(count) {
		fill(scene.fresh, 44, 44, (x, y) => stroke(x, y) >= scene.strokes && stroke(x, y) < count && hue(improved)(x, y));
		scene.strokes = Math.max(count, scene.strokes);
		// Smeargle goes where the stroke is, but never so far that it gives the painting away.
		const [row, along] = [Math.floor((scene.strokes - 1) / 4), (scene.strokes + 3) % 4 * 11 + 6];
		const x = row % 2 ? 43 - along : along;
		const [y, side] = [53 - Math.round(row * 5.5), x < 22 ? -1 : 1];
		place(scene.stage, { x: `${Math.min(30, Math.max(22, 4 + x - side * 12))}px`, y: `${Math.max(20, y)}px`, reach: `${Math.min(0, y - 20)}px`, side });
	}

	function hang() {
		pair.append(scene.stage);
		move();
		iconed.observe(icon);
	}

	// The result pop-up opens first, so the ending waits until the player has closed it.
	function afterPopUp(act) {
		const popup = document.getElementById('update-modal');
		const look = () => {
			if (scene?.watch !== watch || !popup.classList.contains('hidden')) return;
			watch.disconnect();
			act();
		};
		const watch = scene.watch = new MutationObserver(look);
		watch.observe(popup, { attributeFilter: ['class'] });
		queueMicrotask(look);
	}

	// Green wallpaper, brightest around the painting, and a baseboard in the last rows. In light mode it is a bright room.
	const wallpaper = (rows, x, y, bright) => (column, row) => {
		const up = rows - row;
		const plank = up === 5 || column % 12 === 0;
		if (up < 7) return up === 6 ? ['dark', bright ? 0.7 : 0.1] : bright ? ['dark', plank ? 0.55 : 0.65] : ['dark', 0, plank ? 0.65 : 0.45];
		const light = far(column, row, x, y, 40, 44) + (column + row) % 2 * 0.06;
		const gem = Math.abs((column + Math.floor(row / 8) % 2 * 6) % 12 - 5) + Math.abs(row % 8 - 3) < 2 ? 0.07 : 0;
		const ring = [0.9, 1.1, 1.35, Infinity].findIndex((end) => light < end);
		return bright ? ['grass', [0.82, 0.79, 0.76, 0.73][ring] - gem] : ['grass', 0, [0.62, 0.7, 0.77, 0.83][ring] - gem];
	};

	// The wall behind the page. The painting hangs in the empty part of the sidebar, and Smeargle stands in front of
	// it. A narrow window has no sidebar, so there both stay where they were. For the show the wall is so much nearer
	// that the painting is at `to`, with `scale` pixels of the window for each of its own.
	function museum({ left, top }, scale = 3, to) {
		scene.night?.remove();
		const nav = document.querySelector('.sidebar-nav').lastElementChild.getBoundingClientRect();
		const aside = scene.aside = nav.width ? [3, 2].find((size) => innerHeight - nav.bottom > 118 * size) : 0;
		const home = aside ? [Math.round((nav.left + nav.width / 2) / aside - 38) * aside, innerHeight - 119 * aside] : [left, top].map(Math.round);
		const near = to || home;
		// How far the wall goes on either side of the painting's corner, so that it always fills the window
		const [[x, right], [y, below]] = [innerWidth, innerHeight].map((length, side) => [Math.ceil(Math.max(home[side] / 3, near[side] / scale)),
			Math.ceil(Math.max((length - home[side]) / 3, (length - near[side]) / scale))]);
		const night = scene.night = make(page, 'night');
		const bright = document.documentElement.dataset.theme === 'light';
		make(night, 'wall', [0, 0, x + right, y + below], wallpaper(y + Math.ceil((innerHeight - home[1]) / 3), x + 38 * (aside || 1) / 3, y + 34 * (aside || 1) / 3, bright));
		const corner = ([left, top], size) => `${left - x * size}px ${top - y * size}px`;
		place(night, { near: corner(near, scale), far: corner(home, 3), scale, low: bright ? 0.4 : 0.28 });
		place(scene.stage, { home: home.map((length) => `${length}px`).join(' '), 'home-scale': aside || 1, 'home-x': aside ? '41px' : '34px', 'home-y': aside ? '82px' : '53px' });
		scene.size = windowed();
	}

	// The same scene as large as whole pixels allow. The page is away for as long as that.
	function unveil() {
		const spot = scene.stage.getBoundingClientRect();
		const scale = Math.max(2, Math.floor(Math.min(innerWidth / 62, innerHeight / 67)));
		const columns = Math.ceil(innerWidth / scale);
		const beside = columns > 90;  // Or Smeargle climbs down, below the frame.
		const start = Math.round(columns / 2) - (beside ? 42 : 38);
		const to = [start * scale, Math.round(innerHeight / 2 - (beside ? 41 : 52) * scale)];
		const show = scene.show = make(document.body, 'show');
		show.append(scene.stage);
		museum(spot, scale, to);
		scene.night.classList.add('near');
		place(show, {
			from: `${Math.round(spot.left)}px ${Math.round(spot.top)}px`, to: `${to[0]}px ${to[1]}px`, scale,
			steps: `steps(${scale - 1})`, 'aside-x': `${beside ? Math.min(69, columns - start - 33) : 40}px`, 'aside-y': beside ? '32px' : '70px', sink: beside ? 0 : '44px', away: beside ? '130px' : '200px',
		});
		show.onanimationend = ({ animationName }) => { if (animationName === 'fresco-dusk-stage') rest(); };
	}

	// How it stays, without any clock. Only a new size or theme of the window draws it again.
	function rest() {
		const { stage, show } = scene;
		stage.dataset.phase = 'done';
		hang();
		if (scene.size !== windowed()) museum(stage.getBoundingClientRect());
		scene.night.classList.remove('near');
		if (scene.aside) scene.night.append(stage);
		show?.remove();
		resized.observe(page);
		themed.observe(document.documentElement, { attributeFilter: ['data-theme'] });
	}

	window.updateAnimations['pre-release-fresco'] = ({ view, phase, percent, section: where }) => {
		section = where;
		const before = last;
		last = view === 'pre-release' ? phase : '';
		if (!last) clear();
		if (!last || (phase === before && phase !== 'installing')) return;
		const ends = before === 'installing' && phase !== before && !still.matches;
		if (phase === 'done' && before !== 'installing') return clear();
		if (!scene || !(ends || phase === before)) build();
		if (['installing', 'done'].includes(phase)) paint(phase === 'done' ? STROKES : Math.floor((percent || 0) / 100 * STROKES));
		hang();
		Object.assign(scene.stage.dataset, { phase: ends ? 'waiting' : phase, section });
		if (phase === 'done' && !ends) rest();
		if (ends) afterPopUp(phase === 'done' ? unveil : () => { scene.stage.dataset.phase = 'falling'; });
	};
})();
