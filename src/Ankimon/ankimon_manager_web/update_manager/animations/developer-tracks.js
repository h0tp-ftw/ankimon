// Developer: the line to unreleased code isn't finished. A mine cart waits where
// the released track ends. While something installs, its driver throws one piece of
// track after another down in front of the cart and rides on, as far as the install is.
(() => {
	'use strict';
	const PIECE = 24;  // One piece of track, in pixels
	const START = 2;  // Pieces that are there from the start, under the cart
	const STOP = 36;  // Room for the sign at the other end
	const SIGNS = {
		pr: ['###......', '#.#..#...', '###.####.', '.#...#.#.', '.#.....#.', '.#.....#.', '###...###', '#.#...#.#', '###...###'],
		branch: ['###...###', '#.#...#.#', '###...###', '.#.....#.', '.#.....#.', '.#######.', '###......', '#.#......', '###......'],
		tag: ['#####....', '#....#...', '#.#...#..', '#......#.', '#.......#', '.#.....#.', '..#...#..', '...#.#...', '....#....'],
	};
	const draw = (rows) => rows.flatMap((row, y) => [...row].map((dot, x) => (dot === '#' ? `M${x} ${y}h1v1h-1z` : ''))).join('');
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	let scene = null;
	let shown = {};
	let laid = 0;
	let rolling = null;
	const pieces = () => Math.max(1, Math.floor((scene.root.clientWidth - STOP) / PIECE) - START);
	const resized = new ResizeObserver(() => { if (pieces() !== scene.track.children.length) show(shown, true); });
	const cartAt = () => parseFloat(getComputedStyle(scene.cart).translate) || 0;

	function build() {
		const root = document.createElement('div');
		root.className = 'siding';
		root.setAttribute('aria-hidden', 'true');
		root.innerHTML = `<div class="siding-line"><i class="siding-start"></i><div class="siding-track"></div>
			<svg class="siding-end" viewBox="0 0 8 10" shape-rendering="crispEdges"><path d="M1 4h1v6h-1zM6 4h1v6h-1z"/><path d="M0 0h8v5h-8z"/><path d="M1 1h2v1h-2zM5 1h2v1h-2zM2 2h4v1h-4zM1 3h2v1h-2zM5 3h2v1h-2z"/></svg>
			<div class="siding-cart"><div class="siding-ride"><img src="../../user_files/sprites/front_default/529.png" alt=""><i class="siding-next"></i>
				<svg viewBox="0 0 18 7" shape-rendering="crispEdges"><path d="M1 1h16v2h-16z"/><path d="M0 0h18v1h-18z"/><path d="M1 3h16v2h-1v1h-14v-1h-1z"/><path d="M3 4h4v3h-4zM11 4h4v3h-4z"/><path d="M4 5h2v1h-2zM12 5h2v1h-2z"/></svg></div></div>
			<div class="siding-sign"><svg viewBox="0 0 9 9" shape-rendering="crispEdges"><path/></svg></div></div>`;
		const find = (name) => root.querySelector(`.siding-${name}`);
		root.querySelector('img').addEventListener('error', (event) => event.target.remove());
		scene = { root, track: find('track'), cart: find('cart'), ride: find('ride'), sign: find('sign').firstChild };
		resized.observe(root);
	}

	function roll(to, moving) {
		const from = cartAt();
		rolling?.cancel();
		scene.cart.style.translate = `${to}px`;
		if (!moving || to <= from) return;
		const duration = Math.max(200, (to - from) * 4);  // Slower than the pieces land
		rolling = scene.cart.animate({ translate: [`${from}px`, `${to}px`] }, { duration, easing: `steps(${(to - from) / 4})` });
		// Loose track is bumpy.
		scene.ride.animate({ translate: ['0 0', '0 -2px', '0 0'], easing: 'steps(1)' }, { duration: 200, iterations: Math.ceil(duration / 200) });
	}

	function show(state, fresh) {
		const { phase, percent, offer } = state;
		const { root, track, sign } = scene;
		const count = pieces();
		if (track.children.length !== count) {
			track.replaceChildren(...Array.from({ length: count }, (_, index) => {
				const piece = document.createElement('i');
				piece.style.setProperty('--index', index);
				return piece;
			}));
			root.style.setProperty('--count', count);
			root.classList.toggle('cramped', count < 3);
			fresh = true;
		}
		const quiet = fresh || still.matches;
		const moving = !quiet && (phase === 'installing' || phase === 'done');
		const arrived = phase === 'done' || phase === 'same';
		const before = laid;
		if (arrived) laid = count;
		else if (phase === 'installing') laid = Math.round(count * (percent || 0) / 100);
		else laid = phase === 'failed' ? Math.min(laid, count - 1) : 0;
		root.dataset.phase = phase === 'installing' && percent === null ? 'waiting' : phase;
		root.style.setProperty('--laid', laid);
		const from = Math.round(cartAt() / PIECE);
		[...track.children].forEach((piece, index) => {
			piece.classList.toggle('laid', index < laid);
			if (!moving || index < before || index >= laid) return;
			// From over the driver's head to its place, in four pictures
			const back = Math.max(from - index, -3) * PIECE;
			const poses = [`${back}px -28px`, `${back / 2}px -34px`, '0 -18px', '0 -4px', '0 0'];
			const hidden = [0, ...Array(8).fill(1)];  // Until it is its turn
			piece.animate({ translate: poses, opacity: hidden, easing: 'steps(1)' }, { duration: 200, delay: (index - before) * 30, fill: 'backwards' });
		});
		// Without motion the cart waits at the start until the line is done.
		roll((arrived ? laid : still.matches ? 0 : Math.max(0, laid - 1)) * PIECE, moving);
		sign.firstChild.setAttribute('d', draw(SIGNS[offer.type] || SIGNS.tag));
		const other = shown.offer?.name && shown.offer.type + shown.offer.name !== offer.type + offer.name;
		if (!quiet && other) sign.animate({ scale: ['1 0', '1 .3', '1 .7', '1 1'], easing: 'steps(1)' }, 240);
		shown = state;
	}

	window.updateAnimations['developer-tracks'] = (state) => {
		if (!['source', 'current'].includes(state.view) || state.phase === 'loading') {
			resized.disconnect();
			scene?.root.remove();
			scene = null;
			return;
		}
		// The line runs beside the tabs, or beside the title when there are none.
		const tabs = document.getElementById('developer-subtabs');
		const host = tabs.classList.contains('hidden') ? document.querySelector('.top-bar') : tabs;
		const fresh = scene?.root.parentElement !== host || state.view !== shown.view;
		if (!scene) build();
		if (scene.root.parentElement !== host) host.insertBefore(scene.root, host.querySelector('#github-link'));
		show(state, fresh);
	};
})();
