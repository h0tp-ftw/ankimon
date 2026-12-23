// Pre-release is still half baked, so the dialogue box is a toaster and the panels are two slices.
// They brown as far as the install is. In the end the toaster stands there cold, with crumbs on it,
// and whoever ate the toast has bitten off a corner of the panel too. One unit is 3 pixels.
(() => {
	'use strict';
	// In units: how far a slice rises above its panel, the glow over the toaster, its top, its walls, a bite
	const [UNIT, CROWN, LIGHT, TOP, WALL, BITE] = [3, 3, 18, 6, 4, 19];
	// From dough to charcoal, then the rest: a color of the page, another over it, and how much of it
	const COLORS = {
		0: ['ground', 'white', 0.8], 1: ['ground', 'white', 0.55], 2: ['ground', 'white', 0.2], 3: ['ground', 'fire', 0.45],
		4: ['fire', 'dark', 0.6], 5: ['dark', 'black', 0.15], 6: ['dark', 'black', 0.55], 7: ['dark', 'black', 0.82],
		fire: ['fire', 'fighting', 0.2], hot: ['fire', 'white', 0.55], smoke: ['steel', 'black', 0.3], slot: ['dark', 'black', 0.9],
		page: ['bg-dark', 'black', 0], shine: ['steel', 'white', 0.65], steel: ['steel', 'white', 0.1], shade: ['steel', 'black', 0.35], foot: ['steel', 'black', 0.65],
	};
	// The red gem of Pre-release browns into the installed slice. Its right half, from the middle outward.
	const GEM = `#####.... +#+++#... ++#+++#.. +++#+++#. ######### ++++#++#. +++#++#..
		++#++#... +#++#.... #++#..... #+#...... ##....... #........`.split(/\s+/);
	// Developer has the toxic orb.
	const ORB = `......#####...... ....##+++++##.... ...#+++++++++#... ..#+++++++##++#.. .#++##+++####++#. .#++##+++####++#.
		#+++++++++##++++# #+++++++++++++++# #++###++++++++++# #+#####+++++##++# #+#####++++####+# #++###+++++####+#
		.#++++++++++##+#. .#+++++##++++++#. ..#++++##+++++#.. ...##+++++++##... .....#######.....`.split(/\s+/);
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	let toaster = null;
	let before = '';

	const units = (pixels) => Math.round(pixels / UNIT);
	const dither = (x, y) => ([0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5][(y & 3) * 4 + (x & 3)] + 0.5) / 16;
	const chance = (x, y = 0) => Math.abs(Math.sin(x * 127.1 + y * 311.7) * 43758.5) % 1;
	const patches = (x, y = 0) => 0.5 + Math.sin(x + 2 * Math.sin(y + x * 0.37)) * Math.cos(y * 0.8 - x * 0.53) / 2;
	const sinkOf = (side) => parseFloat(getComputedStyle(side).getPropertyValue('--sink'));
	const stage = (words) => { toaster.pair.dataset.toast = words; };  // How far it is, for the stylesheet
	const show = (state) => { Object.assign(toaster, state); toaster.slices.forEach(paintSlice); };

	function mixColors() {
		const page = getComputedStyle(document.body);
		const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
		return Object.fromEntries(Object.entries(COLORS).map(([name, [under, over, much]]) => {
			[[under, 1], [over, much]].forEach(([color, alpha]) => {
				Object.assign(pen, { globalAlpha: alpha, fillStyle: (page.getPropertyValue(`--type-${color}`) || page.getPropertyValue(`--${color}`)).trim() || color });
				pen.fillRect(0, 0, 1, 1);
			});
			return [name, pen.getImageData(0, 0, 1, 1).data];
		}));
	}

	// Asks for the color of every unit. No answer leaves it open.
	function paint(canvas, width, height, color) {
		Object.assign(canvas, { width, height }).style.width = `${width * UNIT}px`;
		const pen = canvas.getContext('2d');
		const picture = pen.createImageData(width, height);
		for (let n = 0; n < width * height; n += 1) {
			const name = color(n % width, Math.floor(n / width)) ?? '';
			if (name !== '') picture.data.set(toaster.colors[name], n * 4);
		}
		pen.putImageData(picture, 0, 0);
	}

	// heat: how brown it is. risen: how far the dough has come up. eaten: how many bites are gone.
	// fallen: how far the burnt crust has come off.
	function paintSlice({ side, canvas, index }) {
		const { heat, risen, eaten, burnt, fallen, lit, gap } = toaster;
		const [width, height, stacked] = [units(side.offsetWidth), units(side.offsetHeight) + CROWN, innerWidth < 536];
		const lip = lit && (index || !stacked) ? height + units(gap - sinkOf(side)) - 4 : 999;
		paint(canvas, width, height + 6, (x, row) => {
			// The crust comes off in strips that let go one after the other.
			const loose = Math.max(0, fallen * 1.7 - chance(Math.floor((x + chance(row >> 1) * 3) / 6), index) * 0.7);
			const y = Math.floor(row - loose * loose * (height + 8) - (1 - risen) * height);
			const inset = y < 6 ? [6, 4, 3, 2, 1, 1][y] : y < 12 ? 0 : y === 12 ? 1 : 2 + Math.max(0, 3 - height + y);
			const edge = Math.min(x - inset, width - 1 - x - inset, y - Math.round(patches(x / 13 + index * 4)), height - 1 - y);
			if (y < 0 || edge < 0) return '';
			for (let bite = 0; bite < eaten; bite += 1) {
				const [across, down] = [x - width + bite * BITE, y - height / 2 + (bite % 2 ? 4 : -4)];
				if (Math.hypot(across, down) < 26 + 1.7 * Math.cos(Math.atan2(down, across) * 11)) return '';
			}
			const [grain, patch, dots] = [chance(x, y + index * 70), patches(x / 11 + index * 5, y / 5), dither(x, y)];
			if (burnt) return grain > (edge < 2 ? 0.8 : 0.994) ? 'fire' : edge < 2 ? 4 + edge * 2 : Math.floor(6 + patch * 1.1 + dots * 0.6);
			if (y < lip && dots < (y - lip + 5) / 7) return 'hot';
			if (edge < 2) return Math.floor(1.7 + heat * 2.4 + (edge < 1 ? 0.9 : 0) + dots * 0.6);
			const [down, right] = [y - (stacked ? 13 : 8), x - width + 18];
			const mark = index ? '' : toaster.orb ? ORB[down]?.[right + 8] : GEM[down]?.[Math.abs(right)];
			const brown = heat * (1.05 + Math.max(0, 9 - edge) * 0.2 + (y % 9 < 3 ? 0.55 : 0) + patch * 0.8 - (mark === '+' ? 0.5 : 0));
			return Math.max(0, Math.min(5, Math.floor(brown + dots + (grain > 0.965 ? 1 : 0.1) + (mark === '#' ? Math.max(0, heat - 0.12) * 2.6 : 0))));
		});
	}

	// The toaster stands around the dialogue box, which is its front. The slices go between its layers.
	function paintToaster() {
		const { pair, box, slices, gap, layers } = toaster;
		const [width, height] = [units(box.offsetWidth) + 2 * WALL, LIGHT + TOP + units(box.offsetHeight) + WALL];
		const slots = slices.map(({ side }) => [units(side.offsetLeft) + WALL - 1, units(side.offsetLeft + side.offsetWidth) + WALL]);
		const far = (x) => Math.min(...slots.map(([from, to]) => Math.max(from - x, x - to, 0)));
		const layer = {
			glow: (x, y) => (y <= LIGHT && dither(x, y) < ((y + 1) / LIGHT) ** 2 * 0.75 - far(x) * 0.05 ? (y > LIGHT - 4 ? 'hot' : 'fire') : ''),
			back: (x, y) => (Math.min(x, width - 1 - x) < 3 - y + LIGHT || y < LIGHT ? '' : y === LIGHT ? 'shine' : far(x) ? 'steel' : 'slot'),
			wire: (x, y) => (far(x) || y < LIGHT + 2 || y > LIGHT + 3 ? '' : y - LIGHT - 2 === ((x >> 1) & 1) ? 'hot' : 'fire'),
			front: (x, y) => {
				const [across, up] = [Math.min(x, width - 1 - x), height - 1 - y];
				if (y < LIGHT + 4) return y > LIGHT + 1 && !far(x) ? 'slot' : '';
				if (up < 2) return across > 8 && across < 22 ? 'foot' : '';
				if (up < 4) return across < 4 - up ? '' : up === 3 ? 'shade' : 'foot';
				if (y === LIGHT + 4) return (x >> 2) % 9 === 4 ? 'steel' : 'shine';
				return (x < WALL ? ['shade', 'shine', 'shine'] : ['foot', 'shade'])[across] || 'steel';
			},
		};
		Object.entries(layer).forEach(([name, color]) => {
			paint(layers[name], width, name === 'front' ? height : LIGHT + TOP, color);
			layers[name].style.top = `${pair.offsetHeight + gap - (LIGHT + TOP) * UNIT}px`;
		});
	}

	// What stays on the dialogue box: a few crumbs, or the burnt crust
	function paintLitter(much = 1) {
		const { box, slices, litter, burnt } = toaster;
		paint(litter, units(box.offsetWidth), 5, (x, y) => {
			const { side } = slices.find((slice) => x * UNIT < slice.side.offsetLeft + slice.side.offsetWidth) || slices[1];
			const along = (x * UNIT - side.offsetLeft - 15) / (side.offsetWidth - 30);
			const high = burnt ? (Math.sin(along * Math.PI) * 3.4 + chance(x >> 1) * 2.2 - 0.8) * much : chance(x >> 1, 3) * 20 - 17;
			return along < 0 || along > 1 || 5 - y > high ? '' : (burnt ? 5 : 2) + Math.floor(chance(burnt ? x : x >> 1, y) * 3);
		});
	}

	// A corner of the panel where nothing is written, seen from that corner. Under its paint it is toast.
	const TEETH = [[0, 0, 8], [8.7, 2.3, 4.2], [6.4, 6.4, 4.2], [2.3, 8.7, 4.2]];
	const paintBite = () => paint(toaster.bite, 17, 17, (x, y) => {
		const [across, down, much] = [16.5 - x, innerWidth < 536 ? 16.5 - y : y + 0.5, toaster.bitten];
		const far = Math.min(...TEETH.map(([a, b, wide]) => Math.hypot(across - a * much, down - b * much) - wide * much));
		return !much || far >= 3 ? '' : far < 0 ? 'page' : 1 + Math.floor(far);
	});

	function add(parent, name, tag = 'canvas') {
		const element = Object.assign(document.createElement(tag), { className: `toast-${name}`, ariaHidden: 'true' });
		parent.append(element);
		toaster.added.push(element);
		return element;
	}

	// Plays a list of [milliseconds, what happens then]. A new list takes the place of the old one.
	function play([next, ...rest]) {
		clearTimeout(toaster.timer);
		if (next) toaster.timer = setTimeout(() => { next[1](); play(rest); }, next[0]);
	}
	const frames = (count, ms, draw) => Array.from({ length: count }, (_, index) => [ms, () => draw((index + 1) / count)]);

	function clear() {
		if (!toaster) return;
		play([]);
		cancelAnimationFrame(toaster.frame);
		toaster.watchers.forEach((watcher) => watcher.disconnect());
		toaster.moves.forEach((move) => move.cancel());
		toaster.added.forEach((element) => element.remove());
		delete toaster.pair.dataset.toast;
		toaster.pair.style.removeProperty('--gap');
		toaster = null;
	}

	function build() {
		clear();
		const [pair, box] = [document.querySelector('.pair'), document.getElementById('update-dialogue')];
		toaster = { pair, box, added: [], watchers: [], moves: [], heat: 0, risen: 1, eaten: 0, bitten: 0, fallen: 0 };
		add(box, 'lever', 'i');
	}

	function plugIn() {
		const { pair, box } = toaster;
		toaster.colors = mixColors();
		toaster.layers = Object.fromEntries(['glow', 'back', 'front', 'wire'].map((name) => [name, add(pair, `shell ${name}`)]));
		toaster.slices = [...pair.querySelectorAll('.side:not([hidden])')].map((side, index) => ({ side, index, canvas: add(side, 'slice') }));
		toaster.litter = add(box, 'litter');
		toaster.bite = add(toaster.slices[0].side, 'bite');
		// Six pictures of one thread of smoke, side by side
		toaster.smoke = ['a', 'b', 'c', 'd'].map((name) => add(pair, `smoke ${name}`, 'i'));
		toaster.smoke.forEach((thread) => paint(thread.appendChild(document.createElement('canvas')), 54, 20, (x, y) => {
			const off = Math.abs(x % 9 - 4 - Math.sin((19 - y) / 3.4 - Math.floor(x / 9) * Math.PI / 3) * Math.min(2.6, (19 - y) / 5));
			return off < (y > 14 ? 0.6 : y > 6 ? 1.6 : 1.2) && dither(x, y) > (10 - y) / 12 ? 'smoke' : '';
		}));
		// The panels change their size with the window.
		const fit = () => {
			toaster.gap = box.offsetTop - pair.offsetTop - pair.offsetHeight;
			pair.style.setProperty('--gap', `${toaster.gap}px`);
			paintToaster();
			if (pair.dataset.toast !== '') return show();
			paintBite();
			return paintLitter();
		};
		fit();
		const soon = () => { cancelAnimationFrame(toaster.frame); toaster.frame = requestAnimationFrame(fit); };
		toaster.watchers.push(new ResizeObserver(soon), new MutationObserver(() => { toaster.colors = mixColors(); soon(); }));
		toaster.watchers[1].observe(document.documentElement, { attributeFilter: ['data-theme'] });
		// Whoever opens the list of versions doesn't wait for the end.
		const list = new MutationObserver(() => {
			if (!toaster.air) return;
			play([]);
			toaster.moves.splice(0).forEach((move) => move.cancel());
			toaster.air = toaster.air.remove();
			settle();
		});
		pair.querySelectorAll('.custom-select-trigger').forEach((trigger) => list.observe(trigger, { attributeFilter: ['aria-expanded'] }));
		[pair, box].forEach((element) => toaster.watchers[0].observe(element));
		toaster.watchers.push(list);
	}

	function move(element, steps, options) {
		toaster.moves.push(element.animate(steps.map((step) => ({ ...step, easing: 'steps(1)' })), options));
		return toaster.moves.at(-1);
	}

	// from and to: which part of the slice they come from
	function crumbs({ side, index }, count, wild, colors, from = 0, to = 1) {
		const { left, bottom, width } = side.getBoundingClientRect();
		for (let n = 0; n < count; n += 1) {
			const crumb = add(toaster.air, `crumb${n % 5 > 2 ? ' big' : ''}`, 'i');
			const [a, b] = [chance(n, index + wild), chance(n, 7 + index)];
			crumb.style.cssText = `left: ${left + 6 + (from + a * (to - from)) * (width - 12)}px; top: ${bottom - 6}px; background: var(--type-${colors[n % colors.length]})`;
			move(crumb, Array.from({ length: 16 }, (_, t) => ({
				translate: `${units((a - 0.5) * 9 * t * wild) * UNIT}px ${units(2.6 * t * t - (8 + b * 20) * wild * t) * UNIT}px`,
			})), { duration: 700 + b * 400 }).onfinish = () => crumb.remove();
		}
	}

	// It is ready: up out of the slots, over once in the air and down again on their places
	function leap() {
		stage('bread air');
		show({ lit: false });
		toaster.slices.forEach((slice, index) => {
			const { side, canvas } = slice;
			const { left, top } = side.getBoundingClientRect();
			const [deep, high] = [sinkOf(side), Math.min(top + 6, 150) - index * 24];
			canvas.style.cssText += `left: ${left}px; top: ${top - CROWN * UNIT}px`;
			toaster.air.append(canvas);
			crumbs(slice, 18, 0.8, ['ground', 'dark', 'fire']);
			const flight = move(canvas, Array.from({ length: 25 }, (_, n) => {
				const [t, turn] = [n / 24, Math.round(Math.cos(n / 12 * Math.PI) * 8) / 8];
				return { translate: `0 ${units(deep * (1 - t) - 4 * high * t * (1 - t)) * UNIT}px`, scale: `1 ${turn || 0.08}` };
			}), { duration: 1050, delay: index * 130, fill: 'both' });
			flight.onfinish = () => {
				flight.cancel();
				canvas.style.left = canvas.style.top = '';
				side.append(canvas);
				crumbs(slice, 34, 1, ['ground', 'dark', 'ground', 'fire']);
				move(side, [{ scale: '1 .8' }, { scale: '1 1.08', translate: '0 -9px' }, { translate: '0 -6px' }, { scale: '1 .94' }, {}], 330);
				move(toaster.box, [{ translate: '0 6px' }, { translate: '0 -3px' }, {}], 200);
			};
		});
	}

	// What stays: the toaster without its light, the crumbs, and the bite once it is taken
	function settle(bitten = 1) {
		const { layers, smoke, slices, burnt } = toaster;
		[layers.glow, layers.wire, ...smoke.slice(burnt ? 1 : 0), ...slices.map(({ canvas }) => canvas)].forEach((element) => element.remove());
		stage('');
		toaster.bitten = burnt ? 0 : bitten;
		paintBite();
		paintLitter();
		if (bitten && toaster.air && !burnt) crumbs(slices[0], 5, 0.35, ['ground', 'dark', 'ground'], 0.9, 1);
	}

	// The slices are printed and eaten, and the panels are under them.
	const toasted = () => [[60, leap], [1240, () => stage('bread print')], [1000, () => paintLitter()], ...frames(10, 85, (much) => {
		stage(much > 0.65 ? 'plate' : 'bread eat');
		show({ eaten: Math.ceil(much * (units(toaster.slices[0].side.offsetWidth) / BITE + 1)) });
		toaster.slices.forEach((slice) => crumbs(slice, 5, 0.35, ['ground', 'dark', 'ground'], 0.9 - much, 1 - much));
	}), [60, () => settle(0)], [1100, () => settle(0.6)], [160, settle]];
	// They creep up black, and the burnt crust comes off the same panels as before.
	const scorched = () => [[60, () => stage('bread burnt creep')], [1500, () => toaster.slices.forEach((slice) => crumbs(slice, 16, 0.4, ['dark']))],
		...frames(14, 70, (much) => {
			if (much > 0.4) stage('plate');
			show({ fallen: much });
			paintLitter(much);
		}), [60, settle]];

	function end(burnt) {
		play([]);
		toaster.burnt = burnt;
		if (still.matches) return settle();
		toaster.smoke.forEach((thread) => { thread.hidden = false; });
		toaster.air = add(document.body, 'air', 'i');
		show({ risen: 1, heat: 1 });
		stage(burnt ? 'bread burnt down' : 'bread down hot');
		// The pop-up with the result covers all this, so the end waits until it closes.
		const [mine, popup] = [toaster, document.getElementById('update-modal')];
		const look = () => {
			if (toaster !== mine || !popup.classList.contains('hidden')) return;
			closed.disconnect();
			play(burnt ? scorched() : toasted());
		};
		const closed = new MutationObserver(look);
		closed.observe(popup, { attributeFilter: ['class'] });
		toaster.watchers.push(closed);
		return queueMicrotask(look);
	}

	window.updateAnimations['pre-release-toast'] = ({ view, phase, percent, section }) => {
		const last = before;
		before = view === 'pre-release' ? phase : '';
		if (!before) return clear();
		const [working, over] = [phase === 'installing', phase === 'done' || phase === 'failed'];
		if (phase === last && !working) return undefined;
		if (!toaster || (phase !== last && !over)) build();
		// Whoever comes back to a result finds the plain page.
		if (!working && !(over && last === 'installing')) return undefined;
		toaster.orb = section === 'developer';
		if (!toaster.layers) plugIn();
		if (over) return end(phase === 'failed');
		toaster.heat = Math.max(toaster.heat, (percent || 0) / 100);
		toaster.smoke.forEach((thread, index) => { thread.hidden = toaster.heat < 0.35 + index * 0.15; });
		if (last === phase) return toaster.lit ? show() : undefined;
		// Whoever comes back to the tab finds the slices in the toaster.
		const sunk = [[0, () => stage('in bread down hot')], [400, () => show({ lit: true })]];
		if (!last || still.matches) return sunk.forEach(([, act]) => act());
		show({ risen: 0 });
		return play([...frames(6, 45, (much) => { stage(much > 0.6 ? 'in bread' : 'in'); show({ risen: much }); }), [160, () => {}], ...sunk]);
	};
})();
