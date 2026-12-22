// Pre-release: the red gem is an old master in a gilded frame, and a small Smeargle restores it.
// Every 3 percent is one more brush stroke, but its back is in the way. What it has made of
// the painting only shows at the end, when the frame fills the window.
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

	// The painting, 44 by 44: as it was, and as Smeargle leaves it.
	const far = (x, y, left, top, wide, high) => Math.hypot((x - left) / wide, (y - top) / high);
	function masterpiece(x, y) {
		const off = (x - 21.5) / (y < 12 ? 9 + (y - 4) * 0.8 : 15.4 - (y - 12) * 0.86);
		const ruff = far(x, y, 21.5, 32, 15, 5);
		const glow = far(x, y, 18, 15, 30, 30) + (x + y) % 2 * 0.12;
		if (y > 3 && y < 30 && Math.abs(off) <= 1) {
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
	let last = '';
	let scene = null;  // { stage, fresh, strokes, watch, show }
	const clear = () => {
		scene?.watch?.disconnect();
		[scene?.show, scene?.stage].forEach((part) => part?.remove());
		scene = null;
	};
	const place = (element, values) => Object.entries(values).forEach(([name, value]) => element.style.setProperty(`--${name}`, value));

	// A part of the scene. With a place and a size it is a picture. Its name is also that of its animations.
	function make(parent, name, [left, top, width, height] = [], ink) {
		const element = Object.assign(document.createElement(ink ? 'canvas' : 'div'), { className: `fresco-${name}`, ariaHidden: 'true' }, ink && { width, height });
		if (ink) Object.assign(element.style, { left: `${left}px`, top: `${top}px` });
		place(element, { show: `fresco-show-${name}`, fall: `fresco-fall-${name}` });
		parent.append(element);
		if (ink) fill(element.getContext('2d'), width, height, ink);
		return element;
	}

	function build() {
		clear();
		const stage = make(document.querySelector('.pair'), 'stage');
		make(stage, 'cord', [22, 1, 32, 14], cord);
		make(stage, 'painting', [16, 21, 44, 44], masterpiece);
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
		fill(scene.fresh, 44, 44, (x, y) => stroke(x, y) >= scene.strokes && stroke(x, y) < count && improved(x, y));
		scene.strokes = Math.max(count, scene.strokes);
		// Smeargle goes where the stroke is, but never so far that it gives the painting away.
		const [row, along] = [Math.floor((scene.strokes - 1) / 4), (scene.strokes + 3) % 4 * 11 + 6];
		const x = row % 2 ? 43 - along : along;
		const [y, side] = [53 - Math.round(row * 5.5), x < 22 ? -1 : 1];
		place(scene.stage, { x: `${Math.min(30, Math.max(22, 4 + x - side * 12))}px`, y: `${Math.max(20, y)}px`, reach: `${Math.min(0, y - 20)}px`, side });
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

	// The same scene on the wall of a museum, as large as whole pixels allow.
	function unveil() {
		const { left, top } = scene.stage.getBoundingClientRect();
		const scale = Math.max(2, Math.floor(Math.min(innerWidth / 62, innerHeight / 67)));
		const [columns, rows] = [Math.ceil(innerWidth / scale), Math.ceil(innerHeight / scale)];
		const beside = columns > 90;  // Or Smeargle climbs down, below the frame.
		const start = Math.round(columns / 2) - (beside ? 42 : 38);
		const show = scene.show = make(document.body, 'show');
		make(show, 'wall', [0, 0, columns, rows], (x, y) => {
			const up = rows - y;
			if (beside && up < 9) return up === 8 ? ['dark', 0.1] : ['dark', 0, x % 12 && up !== 7 ? 0.45 : 0.65];
			const light = far(x, y, start + 38, 26, 40, 44) + (x + y) % 2 * 0.06;
			const gem = Math.abs((x + Math.floor(y / 8) % 2 * 6) % 12 - 5) + Math.abs(y % 8 - 3) < 2 ? 0.07 : 0;
			return ['grass', 0, (light < 0.9 ? 0.62 : light < 1.1 ? 0.7 : light < 1.35 ? 0.77 : 0.83) - gem];
		});
		show.append(scene.stage);
		place(show, {
			from: `${Math.round(left)}px ${Math.round(top)}px`, to: `${start * scale}px ${Math.round(innerHeight / 2 - (beside ? 41 : 52) * scale)}px`, scale,
			steps: `steps(${scale - 1})`, 'aside-x': `${beside ? Math.min(69, columns - start - 33) : 40}px`, 'aside-y': beside ? '32px' : '70px', sink: beside ? 0 : '44px',
		});
		show.firstChild.onanimationend = clear;
	}

	window.updateAnimations['pre-release-fresco'] = ({ view, phase, percent }) => {
		const before = last;
		last = view === 'pre-release' ? phase : '';
		if (!last) clear();
		if (!last || (phase === before && phase !== 'installing')) return;
		const ends = before === 'installing' && phase !== before && !still.matches;
		if (phase === 'done' && !ends && !still.matches) return clear();
		if (!scene || !(ends || phase === before)) build();
		if (['installing', 'done'].includes(phase)) paint(phase === 'done' ? STROKES : Math.floor((percent || 0) / 100 * STROKES));
		// Without its icon the dialogue box has no room, so it hangs in the new version's panel.
		scene.stage.classList.toggle('moved', !document.querySelector('#update-dialogue img').offsetWidth);
		scene.stage.dataset.phase = ends ? 'waiting' : phase;
		if (ends) afterPopUp(phase === 'done' ? unveil : () => { scene.stage.dataset.phase = 'falling'; });
	};
})();
