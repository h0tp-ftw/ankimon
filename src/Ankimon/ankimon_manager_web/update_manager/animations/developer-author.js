/* Developer: behind every pull request, side branch and tag is somebody who waits for
   somebody to try it. They sit on the dialogue box with their laptop, looking different
   for each one. While it installs, your trainer walks over to them. */
(() => {
	'use strict';

	// One letter is one pixel and everybody looks left; CSS turns the trainer around.
	// H hair, S skin, E eyes ahead, e eyes down, C clothes, W badge, P backpack,
	// B trousers, V shoes, L laptop, G its screen, M a mark in the air.
	const CAP = '..CCCCC../.CCWCCCC/CCCCCCCC/.SESESHH/.SeSeSS';
	const HEADS = [
		'.HHHHH/HHHHHHH/SSSSHHH/SESESHH/SeSeSS',
		'.HHHHH/HHHHHHHH/SSSHHHHH/SESESHHH/SeSeSHHH/.....HH',
		'.HHHH.HH/HHHHHHHH/SSSSHHH/SESESHH/SeSeSS',
		'HHHHHHH/HHHHHHHH/HSSHHHHH/SESESHHH/SeSeSHH',
	];
	const COAT = '.CCCCCP/CCCCCCPP/SCCCCCPP/.CCCCCP';
	const SHIRT = '.CCCCC/CCCCCCC/SCCCCCS/.CCCCC';
	const ARMS_UP = 'S........S/C........C/C........C/CC......CC/.CCCCCCCC/..CCCCC/..CCCCC/..CCCCC';
	const LAPTOP = 'LLLLG/LLLLG/.LLWLG/.LLLLG/..LLLLG/..LLLLLLLLL';
	const SEAT = '..CCCCC/.CCCCCC/.CCCCCC/BBBBBBB';
	const STAND = '.BBBBB/.BB.BB/.VV.VV';
	const STRIDE = '.BBBBB/BB...BB/VV...VV';
	const PASS = '.BBBBB/..BBB/..VVV';
	const NOTICE = 'MM/MM/MM/MM/../MM';
	const DOTS = 'M.M.M';

	// Each pose is a list of parts with their place: [part, x, y, where the eyes look].
	const trainer = [STAND, STRIDE, STAND, PASS].map((legs) => [[COAT, 6, 5], [CAP, 5, 0], [legs, 6, 9]]);
	trainer.push([[COAT, 6, 5], [CAP, 5, 0, 'e'], [STAND, 6, 9], [DOTS, 0, 0]]);
	const author = (head) => {
		const seat = (hands, eyes) => [[SEAT, 6, 8], ['VV', 4, 11], [LAPTOP, 0, 5], ['SS', hands, 9], [head, 6, 3, eyes]];
		return [
			seat(7, 'e'), seat(8, 'e'), seat(7), [...seat(7), [NOTICE, 15, 2]],
			[[SHIRT, 6, 5], [head, 6, 0], [STAND, 6, 9]],
			[[ARMS_UP, 5, 1], [head, 6, 0], [STAND, 6, 9]],
		];
	};

	// All poses side by side in one picture, one path for each color.
	const WIDTH = 18;
	function draw(poses) {
		const cells = {};
		poses.forEach((parts, pose) => parts.forEach(([part, left, top, eyes = 'E']) => {
			part.split('/').forEach((row, y) => [...row].forEach((letter, x) => {
				if (letter === '.') return;
				cells[[pose * WIDTH + left + x, top + y]] = 'Ee'.includes(letter) && letter !== eyes ? 'S' : letter.toUpperCase();
			}));
		}));
		const paths = {};
		Object.entries(cells).forEach(([at, letter]) => { paths[letter] = `${paths[letter] || ''}M${at}h1v1h-1z`; });
		return `<svg viewBox="0 0 ${WIDTH * poses.length} 12" shape-rendering="crispEdges">${Object.entries(paths)
			.map(([letter, d]) => `<path class="${letter}" d="${d}"/>${letter === 'S' ? `<path class="pale" d="${d}"/>` : ''}`).join('')}</svg>`;
	}

	// The same pull request always has the same author.
	const HAIR = ['dark', 'normal', 'fighting', 'steel', 'ghost'];
	const SKIN = ['--light: 0.6', '--light: 0.35', '--light: 0.3; --lit: black'];
	const CLOTHES = ['psychic', 'ice', 'flying', 'poison', 'fairy', 'steel'];
	function dress(element, name) {
		const seed = [...name].reduce((sum, letter) => Math.imul(sum ^ letter.charCodeAt(0), 16777619) >>> 0, 2166136261);
		const pick = (list, by) => list[Math.floor(seed / by) % list.length];
		element.innerHTML = draw(author(pick(HEADS, 7)));
		element.style.cssText = `--hair: var(--type-${pick(HAIR, 53)}); --clothes: var(--type-${pick(CLOTHES, 401)}); ${pick(SKIN, 3001)}`;
	}

	let scene = null;
	let steps = null;
	let waiting = '';  // Who sits there
	let visited = '';  // Who the trainer went to last
	window.updateAnimations['developer-author'] = ({ view, phase, percent, offer }) => {
		// Nobody waits behind a release, main or a list that is still loading.
		if (!['source', 'current'].includes(view) || phase === 'loading' || !offer.name
			|| offer.type === 'release' || (offer.type === 'branch' && offer.name === 'main')) {
			steps?.cancel();
			scene?.remove();
			scene = null;
			return;
		}
		const name = `${offer.type} ${offer.name}`;
		if (phase === 'installing') visited = name;
		// The result stays on the page, but it isn't about whoever is chosen next.
		else if (['done', 'failed'].includes(phase) && name !== visited) phase = 'idle';
		if (!scene) {
			scene = document.createElement('div');
			scene.className = 'visit';
			scene.setAttribute('aria-hidden', 'true');
			scene.innerHTML = `<i class="visit-you">${draw(trainer)}</i>`;
			document.querySelector('.pair').append(scene);
			waiting = '';
		}
		if (waiting !== name) {
			// A new element, so that whoever sits down looks up once.
			scene.querySelector('.visit-author')?.remove();
			const element = document.createElement('i');
			element.className = 'visit-author';
			dress(element, name);
			scene.append(element);
			waiting = name;
		}
		const reached = phase === 'done' ? 100 : phase === 'installing' ? percent || 0
			: phase === 'failed' ? document.querySelector('#update-progress progress').value : 0;
		const moved = phase === 'installing' && scene.style.getPropertyValue('--reached') !== String(reached);
		scene.style.setProperty('--reached', reached);
		scene.dataset.phase = phase === 'installing' && percent === null ? 'preparing' : phase;
		scene.classList.toggle('near', reached >= 60 && phase !== 'done');
		// Two steps for each bit of progress: when the progress stops, so does the trainer.
		if (moved && reached && steps?.playState !== 'running' && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
			steps = scene.querySelector('.visit-you svg').animate({ translate: ['0', `${-4 * WIDTH * 2}px`] }, { duration: 480, easing: 'steps(4)' });
		}
	};
})();
