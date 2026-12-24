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
			+ '<div class="castform"></div><svg class="rain" shape-rendering="crispEdges"><path/></svg>',
	});
	const [cloud, castform, rain] = scene.children;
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

	// The scene takes free space beside the panel's text, as large as it fits,
	// or steps aside for a long text.
	function place() {
		const box = panel.getBoundingClientRect();
		const texts = [...panel.querySelectorAll('.px-heading, .side-name, .side-foot')].map((text) => {
			const range = document.createRange();
			range.selectNodeContents(text);
			return range.getBoundingClientRect();
		}).filter((text) => text.width);
		const spot = [2, 1].flatMap((pixel) => [box.right - 2, ...texts.map((text) => text.left - 6)].map((right) => ({ pixel, right })))
			.find(({ pixel, right }) => {
				const left = right - WIDTH * pixel;
				return box.height >= 57 * pixel + 4 && left > box.left && texts.every((text) => text.right + 6 <= left || text.left >= right);
			});
		scene.hidden = !spot;
		if (!spot) return;
		scene.style.right = `${Math.round(box.right - spot.right)}px`;
		scene.style.height = `${Math.floor((box.height - 4) / spot.pixel)}px`;
		scene.style.transform = `scale(${spot.pixel})`;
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
