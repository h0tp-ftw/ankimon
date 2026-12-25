// Experimental: the new version waits in a cloud over the installed one. An
// install rains it down, so the cloud is what is still to come. Castform, an
// experiment itself, changes its form with the weather.
(() => {
	'use strict';
	const WIDTH = 72;
	const MIDDLE = 8;  // Of the cloud. The rain starts behind it.
	const FALL = 45;  // The rain repeats after this height.
	const FORMS = { idle: 351, checking: 351, installing: 10014, done: 10013, same: 10013, failed: 10015 };
	const PUFFS = [[7, 10, 5], [16, 7, 6], [26, 9, 6], [35, 6, 6], [45, 8, 7], [56, 7, 6], [65, 10, 5]];
	const DROPS = [5, 9, 13, 17, 21, 26, 30, 34, 38, 42, 47, 51, 55, 59, 63, 67].map((x, index) => [x, index * 17 % FALL]);
	const panel = document.getElementById('installed-version').closest('.side');
	const scene = Object.assign(document.createElement('div'), {
		className: 'forecast',
		ariaHidden: 'true',
		innerHTML: '<svg class="cloud" shape-rendering="crispEdges"><path/><path class="lit"/><path class="shade"/></svg>'
			+ '<div class="castform"></div><svg class="sun" shape-rendering="crispEdges"><path d="M17 2h2v5h-2zM7 7h2v2h-2zM27 7h2v2h-2zM9 9h2v2h-2zM15 9h6v1h-6zM25 9h2v2h-2zM13 10h10v1h-10zM12 11h12v1h-12zM11 12h14v1h-14zM10 13h16v2h-16zM9 15h18v6h-18zM2 17h5v2h-5zM29 17h5v2h-5zM10 21h16v2h-16zM11 23h14v1h-14zM12 24h12v1h-12zM9 25h2v2h-2zM13 25h10v1h-10zM25 25h2v2h-2zM15 26h6v1h-6zM7 27h2v2h-2zM27 27h2v2h-2zM17 29h2v5h-2z"/></svg><svg class="rain" shape-rendering="crispEdges"><path/></svg>',
	});
	const [cloud, castform, , rain] = scene.children;
	// One frame later, because its own place can change the size of the panel.
	const resized = new ResizeObserver(() => requestAnimationFrame(() => scene.isConnected && place()));
	const reworded = new MutationObserver(place);
	let shown = {};

	// What is left of the cloud after `percent` came down, and the rain or snow under it.
	function drawSky(percent, snow) {
		const size = Math.sqrt(1 - percent / 100);
		const cloudy = (x, y) => size > 0 && PUFFS.some(([left, top, radius]) =>
			Math.hypot((x - WIDTH / 2) / size + WIDTH / 2 - left, (y - MIDDLE) / size + MIDDLE - top) < radius);
		const tones = ['', '', ''];
		for (let y = 0; y < 2 * MIDDLE; y += 1) {
			for (let x = 0; x < WIDTH; x += 1) {
				if (cloudy(x, y)) tones[cloudy(x, y - 2) ? cloudy(x, y + 3) ? 0 : 2 : 1] += `M${x} ${y}h1v1h-1z`;
			}
		}
		tones.forEach((path, index) => cloud.children[index].setAttribute('d', path));
		rain.style.setProperty('--cloud-base', `${Math.ceil(6 * size)}px`);
		rain.firstChild.setAttribute('d', DROPS.filter(([x]) => cloudy(x, MIDDLE))
			.flatMap(([x, y]) => [-1, 0, 1, 2].map((n) => `M${x} ${y + n * FALL}${snow ? 'h1v1h1v1h-1v1h-1v-1h-1v-1h1z' : 'h1v4h-1z'}`)).join(''));
	}

	// The scene takes free space beside the panel's text, as large as it fits. Where the last
	// line is too long, it stays above it, or goes down to the next panel when they are stacked.
	// Where the name is too long as well, that moves down for it.
	function place() {
		scene.classList.remove('over');
		if (fit()) return;
		scene.classList.add('over');
		fit();
	}

	function fit() {
		const box = panel.getBoundingClientRect();
		const texts = [...panel.querySelectorAll('.px-heading, .side-name, .side-foot')].map((text) => {
			const range = document.createRange();
			range.selectNodeContents(text);
			const { left, right, top, bottom } = range.getBoundingClientRect();
			return { left, right: Math.min(right, text.getBoundingClientRect().right), top, bottom };  // A long name is cut off.
		}).filter((text) => text.right > text.left);
		const last = texts.at(-1);
		const next = panel.parentElement.querySelector('.offer:not([hidden])').getBoundingClientRect();
		const beside = { top: box.top + 2, bottom: box.bottom - 2 };
		const spot = [
			...[2, 1].flatMap((pixel) => [box.right - 2, ...texts.map((text) => text.left - 6)].map((right) => ({ ...beside, pixel, right }))),
			{ ...beside, pixel: 1, right: box.right - 2, bottom: last?.top - 4 },
			{ ...beside, pixel: 1, right: box.right - 2, bottom: texts.at(-2)?.top - 1 },
			{ pixel: 1, right: box.right - 14, top: last?.bottom + 2, bottom: next.top },
		].find(({ pixel, right, top, bottom }) => {
			const left = right - WIDTH * pixel;
			return bottom - top >= 57 * pixel && left > box.left
				&& texts.every((text) => text.right + 6 <= left || text.left >= right || text.top >= bottom || text.bottom <= top);
		});
		scene.hidden = !spot;
		if (!spot) return false;
		scene.style.top = `${Math.round(spot.top - box.top)}px`;
		scene.style.right = `${Math.round(box.right - spot.right)}px`;
		scene.style.height = `${Math.floor((spot.bottom - spot.top) / spot.pixel)}px`;
		scene.style.transform = `scale(${spot.pixel})`;
		return true;
	}

	// The old form stays beside the new one, so that the CSS can swap them.
	function turnInto(form) {
		const next = new Image();
		next.alt = '';
		next.onerror = () => next.isConnected && castform.replaceChildren();  // The player doesn't have this picture.
		next.src = `../../user_files/sprites/front_default/${form}.png`;
		castform.replaceChildren(...[...castform.children].slice(-1), next);
	}

	function update({ view, phase, percent, offer, section }) {
		if (section === 'pre-release') offer = { name: section };  // It has no number, and is always the same one.
		if (view !== 'experimental' || !FORMS[phase]) {
			resized.disconnect();
			reworded.disconnect();
			scene.remove();
			castform.replaceChildren();
			shown = {};
			return;
		}
		if (!scene.isConnected) {
			panel.querySelector('.side-frame').after(scene);
			place();
			resized.observe(panel);
			// Its line gets longer once a pre-release is installed.
			if (section === 'pre-release') reworded.observe(document.getElementById('installed-from'), { childList: true, characterData: true, subtree: true });
		}
		const coming = ['idle', 'installing', 'failed'].includes(phase) && offer.name;
		// A failed install keeps the rest of its cloud. By now only the bar knows how much that is.
		const fallen = phase === 'failed' ? document.querySelector('#update-progress progress').value : percent || 0;
		drawSky(coming ? fallen : 100, phase === 'failed');
		if (FORMS[phase] !== FORMS[shown.phase]) turnInto(FORMS[phase]);
		scene.dataset.phase = phase;
		place();
		// Another version is another cloud. It comes over from the right panel.
		if (phase === 'idle' && coming && coming !== shown.coming && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
			cloud.animate({ transform: [`translateX(${WIDTH}px)`, 'none'] }, { duration: 900, easing: 'steps(12)' });
		}
		shown = { phase, coming };
	}

	// Between two tabs the page still tells the old one's state for a moment. Only the last counts.
	let latest = null;
	window.updateAnimations['experimental-weather'] = (state) => {
		if (!latest) {
			queueMicrotask(() => {
				update(latest);
				latest = null;
			});
		}
		latest = state;
	};
})();
