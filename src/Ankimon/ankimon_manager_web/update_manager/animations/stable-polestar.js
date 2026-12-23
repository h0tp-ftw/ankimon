// Stable: a night goes by behind the page. The sky turns around the green gem on
// the tab as far as the install is, and every star draws its trail, while the gem
// alone stays. In the end the stars are the Little Bear, with the gem on its tail.
// Then the village goes to bed, and the night stays behind the page.
// It also plays for Experimental and Pre-release, around the gem of their own tab.
(() => {
	'use strict';
	const TURN = 2.1;  // How far the sky turns: eight hours of a night
	const SHOW = 3400;  // Milliseconds from the last percent until the page is back,
	const REST = 6200;  // until everybody is asleep and nothing moves any more,
	const FAIL = 2900;  // and until then after a failure
	const DOME = 20;  // Radius of the observatory's dome
	const LEVELS = 96;  // Room for the palette, once for each of three levels of dimming
	const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + 0.5) / 16);
	const GEMS = { stable: 'type-grass', experimental: 'type-electric', 'pre-release': 'type-fire' };  // The tabs, and the color of each gem
	const DIPPER = [[8, 48], [25, 35], [42, 47], [27, 59]];  // The four of the seven stars on the bear's body
	const { hypot, round, floor, ceil, max, min, sin, cos, sqrt, abs, atan2, PI } = Math;

	// Every color is mixed from the page's own: 'a 30 b' is 30% of a in b. Paper and ink are
	// the night and its lights, or a printed star chart in light mode (after the bar).
	const trail = (dark, light = dark) => ['20 paper', '38 paper', '68 paper', '62 ink'].map((mix) => `${dark} ${mix} | ${light} ${mix}`);
	const PALETTE = {
		clear: ['paper'], chart: ['value 17 paper'],
		sky: Array.from({ length: 10 }, (_, n) => (n < 5 ? `type-water ${2 + n * 3} paper | value ${1 + n * 1.2} paper`
			: `type-fairy ${n * 18 - 70} type-water ${n * 3 + 1} paper | type-ground ${n * 4 - 16} paper`)),
		land: ['type-water 4 paper | value 9 paper', 'type-water 11 paper | value 17 paper', 'type-water 19 paper | value 26 paper', 'type-water 31 paper | value 40 paper', 'type-water 15 paper | value 14 paper'],
		cloud: ['text-muted 13 paper', 'text-muted 20 paper', 'text-muted 28 paper', 'text-muted 38 paper'],
		trail: [...trail('value'), ...trail('text-bright'), ...trail('type-fairy', 'danger')],
		pine: ['bg-darker | value 66 paper', 'type-water 21 paper | value 44 paper', 'type-water 20 paper | value 23 paper'],
		oak: ['type-grass 34 type-water 9 paper | type-grass 30 value 52 paper', 'type-grass 38 type-water 21 paper | type-grass 34 value 34 paper'],
		roof: ['type-fire 14 paper | danger 60 paper', 'type-fire 27 paper | danger 40 paper'],
		wall: ['type-steel 17 paper | text-main 40 paper', 'type-steel 33 paper | text-main 16 paper'],
		steel: ['type-steel 22 paper | text-main 66 type-steel', 'type-steel 44 paper | text-main 32 type-steel', 'type-steel 72 paper | type-steel', 'type-steel 50 ink | type-steel 35 white'],
		moon: ['type-electric 32 white', 'type-ground 72 white | type-ground 80 type-fire', 'type-ground 58 paper | type-ground 55 ink'],
		// The bear's three coats, in shadow, plain and lit: fur, muzzle and the inside of the ears. Then the stars in them.
		coat: ['type-fire 12 paper | type-fire 56 black 80 white', 'type-fire 21 paper | type-fire 74 black 74 white', 'type-fire 33 paper | type-fire 80 type-ground 64 white',
			'type-ground 40 type-fire 34 paper | type-ground 62 type-fire 66 white', 'type-ground 45 type-fire 52 paper | type-ground 80 type-fire 48 white', 'type-ground 55 type-fire 72 paper | type-ground 28 white',
			'type-fighting 60 type-fire 9 paper | type-fire 40 black 88 white', 'type-fighting 55 type-fire 15 paper | type-fire 46 black 76 white', 'type-fighting 50 type-fire 22 paper | type-fire 52 black 66 white'],
		dots: ['type-fire 45 paper | type-fire 34 black', 'type-fire 80 paper | type-fire 48 black', 'type-fire 62 white | type-fire 66 black',
			'type-ground 60 type-fire 70 paper | type-fire 52 black', 'type-ground 75 type-fire | type-fire 60 type-ground 80 black', 'type-ground 40 white | type-ground 60 type-fire',
			'type-fire 34 paper | type-fire 70 white', 'type-fire 46 paper | type-fire 60 white', 'type-fire 60 paper | type-fire 50 white'],
		rim: ['type-fire 24 paper | type-fire 26 black', 'type-fire 50 paper | type-fire 34 black'],
		gem: ['gem 55 paper', 'gem', 'gem 45 ink'],
		lamp: ['type-fire 66 white | type-fire 80 ink'], ember: ['accent-red 36 paper | accent-red 70 paper'], dawn: ['type-fairy 60 type-fire 34 paper | type-fairy 60 type-fire 30 paper'],
		core: ['ink'], line: ['type-ground 22 ink'], dark: ['bg-darker | text-bright'], shine: ['white'], gloss: ['type-steel 44 bg-darker | type-steel 50 text-bright'],
		tongue: ['type-psychic 66 black', 'type-psychic 64 white'],
	};
	const C = {};  // Where each of them starts
	Object.entries(PALETTE).reduce((start, [name, colors]) => { C[name] = start; return start + colors.length; }, 0);

	const page = document.querySelector('.app-container');
	const box = document.getElementById('update-dialogue');
	// One canvas behind the page, and one in front of it that swallows the page for the ending.
	const [backdrop, curtain] = ['polestar', 'polestar polestar-curtain'].map((className) => Object.assign(document.createElement('canvas'), { className, ariaHidden: 'true' }));
	const lut = new Uint32Array(3 * LEVELS);
	const renew = () => { layout(); draw(); };
	const resized = new ResizeObserver(renew);
	const restyled = new MutationObserver(renew);  // Another theme, or the sprites are hidden
	const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
	const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
	const chance = (n) => abs(sin(n * 127.1 + 3.7) * 43758.5) % 1;  // The same every time
	const dither = (x, y) => BAYER[(y & 3) * 4 + (x & 3)];
	const each = (left, top, right, bottom, run) => { for (let y = top; y < bottom; y += 1) for (let x = left; x < right; x += 1) run(x, y); };

	let size;  // One pixel of the picture in pixels of the page
	let light, W, H, picture, screen, buf, base, land, chart, dim;
	let pole, ground, drop, landing, stars, rims, windows, chimneys, dome, bear;
	let [phase, section, tab] = ['', '', null];
	let [timer, ticks, target] = [0, 0, 0];
	let shown = 0;  // The percent that the sky has reached. It follows the real one smoothly.
	let began = null;  // When the ending began, while it runs
	let stay = 0;  // How far the dialogue box has gone back to make room
	let [stays, again] = [false, false];  // The night stays after an install. Another try goes on from there.
	let late = 0;  // How deep the night has become since then

	function mixColors() {
		const style = getComputedStyle(document.body);
		const probe = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
		const named = (name) => {
			if (name === 'paper') return color('type-water 5 bg-darker | bg-dark');
			if (name === 'ink') return color('white | black');
			if (name === 'gem') return named(GEMS[section]);
			probe.fillStyle = style.getPropertyValue(`--${name}`).trim() || name;
			probe.fillRect(0, 0, 1, 1);
			return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3);
		};
		const known = {};
		const color = (spec) => {
			const sides = spec.split(' | ');
			const [first, ...rest] = (light && sides[1] || sides[0]).split(' ').map((part) => (part > 0 ? Number(part) : known[part] ||= named(part)));
			return rest.reduce((mixed, other, n) => (n % 2 ? mixed.map((part, index) => (part * rest[n - 1] + other[index] * (100 - rest[n - 1])) / 100) : mixed), first);
		};
		const sky = color(PALETTE.sky[4]);
		const asleep = (index) => late * (index >= C.steel && index < C.moon ? 0.68 : index >= C.cloud && index < C.trail ? 0.58 : (index >= C.land && index < C.cloud) || (index >= C.pine && index < C.moon) || index === C.dark || index === C.chart ? 0.42 : 0);  // Less light on the land
		Object.values(PALETTE).flat().forEach((spec, index) => [0, 0.5, 0.82].forEach((away, level) => {
			// Behind words only the lights are dimmer, not the sky itself. Trails keep to their two dimmest tones.
			const loud = level && index > C.trail && index < C.trail + 12 && (index - C.trail) % 4;
			const [r, g, b] = color(loud ? Object.values(PALETTE).flat()[index - loud + 1] : spec)
				.map((part, n) => round(part + (sky[n] - part) * max(asleep(index), index < C.trail + 12 ? 0 : away)));
			lut[level * LEVELS + index] = index ? (255 << 24 | b << 16 | g << 8 | r) >>> 0 : 0;
		}));
	}

	// ---------- The place ----------
	const spot = (x, y) => (x >= 0 && y >= 0 && x < W && y < H ? y * W + x : -1);
	const build = (x, y, color) => { land[spot(x, y)] = color; };
	const dot = (i, color) => { if (i >= 0 && !land[i]) buf[i] = color; };  // Behind the hills
	const put = (x, y, color) => dot(spot(round(x), round(y)), color);
	const cross = (x, y, color, arm, tips = color) => {
		for (let n = 1; n <= arm; n += 1) [[n, 0], [-n, 0], [0, n], [0, -n]].forEach(([dx, dy]) => put(x + dx, y + dy, n > 1 && n === arm ? tips : color));
		put(x, y, C.core);
	};
	const stamp = (rows, x, y, colors, paint) => rows.forEach((row, dy) => [...row].forEach((key, dx) => { if (key !== '.') paint(x + dx, y + dy, colors[key]); }));
	const measure = (element) => Object.fromEntries(Object.entries(element.getBoundingClientRect().toJSON()).map(([side, value]) => [side, value / size]));

	// The pixels that a star passes while the sky turns, one after the other and without corners.
	function arc(radius, start) {
		const path = [];
		for (let turned = 0; turned <= TURN; turned += 0.7 / radius) {
			const [x, y] = [round(pole.x + radius * cos(start - turned)), round(pole.y + radius * sin(start - turned))];
			const [last, before] = [path[path.length - 1], path[path.length - 2]];
			if (last && last[0] === x && last[1] === y) continue;
			if (before && abs(before[0] - x) < 2 && abs(before[1] - y) < 2) path.pop();
			path.push([x, y]);
		}
		return path;
	}

	// The sky is quiet in the sidebar and around the tabs, and empty right beside a word. Only the
	// star next to the gem is as bright there as anywhere. The land is only dimmer right behind a word.
	function hush() {
		const range = document.createRange();
		const lower = (left, top, right, bottom, level, soft = 0) => each(max(0, floor(left)), max(0, floor(top)), min(W, right), min(H, bottom), (x, y) => {
			if (abs(hypot(x - pole.x, y - pole.y) - pole.ring) < 2 || (level < 2 && land[y * W + x]) || dither(x, y) * soft > min(right - x, bottom - y)) return;
			dim[y * W + x] = max(dim[y * W + x], level);
		});
		dim.fill(0);
		const [side, tabs] = ['.sidebar-nav', '.section-tabs:not(.hidden)'].map((name) => measure(page.querySelector(name)));
		lower(0, 0, side.right + 8, side.bottom + 26, 1, 20);
		lower(0, 0, W + 20, tabs.bottom + 6, 1, 8);
		page.querySelectorAll('#section-title, #section-select, .px-tab, .nav-trigger, .px-nav, .group :is(.px-heading, .px-name, .px-stepper, .px-switch), #git-info, .commit-list code').forEach((words) => {
			range.selectNodeContents(words);
			const { left, top, right, bottom } = { ...measure(range.getClientRects().length ? range : words), ...(words.matches('.px-switch') && { right: measure(words).right }) };
			const rows = words.closest('.group') ? 4 : -2;  // Nothing shines between two rows either.
			if (right > left) [[11, 1], [5, 2]].forEach(([air, level]) => lower(left - air, top - air - rows, right + air, bottom + air + rows, level));
		});
	}

	function layout() {
		const { width, height } = page.getBoundingClientRect();
		if (!width) return;
		light = document.documentElement.dataset.theme === 'light';
		mixColors();
		size = width > 1700 ? 3 : 2;
		[W, H] = [ceil(width / size), ceil(height / size)];
		[backdrop, curtain].forEach((canvas) => {
			Object.assign(canvas, { width: W, height: H });
			Object.assign(canvas.style, { width: `${W * size}px`, height: `${H * size}px` });
		});
		picture = backdrop.getContext('2d').createImageData(W, H);
		screen = new Uint32Array(picture.data.buffer);
		[buf, base, land, chart, dim] = Array.from({ length: 5 }, () => new Uint8Array(W * H));
		// The gem is the pole. Without pictures a drawn one stands in the margin.
		const image = tab.querySelector('img');
		const drawn = !image.offsetWidth || (image.complete && !image.naturalWidth) || document.body.classList.contains('ankimon-sprites-hidden');
		const gem = measure(drawn ? tab : image);
		pole = { drawn, x: floor(drawn ? max(3, gem.left - 6) : (gem.left + gem.right - 1) / 2), y: floor((gem.top + gem.bottom - 1) / 2), ring: 11, start: -PI / 2 };
		// A guest has another tab's name close on the left. The star beside the gem stays clear of it.
		const guest = section !== 'stable';
		if (guest) Object.assign(pole, drawn ? { x: round((measure(tab.previousElementSibling).right + gem.left) / 2), ring: 13, start: -0.5 } : { start: -PI / 2 - 0.18 });

		// For the end the box goes down to the bottom, and the bear sits behind the hills over it.
		const frame = box.getBoundingClientRect();
		const moved = Number.parseFloat(page.style.getPropertyValue('--polestar-drop')) || 0;
		drop = max(0, round(height - 10 - frame.bottom + moved));
		landing = frame.top - moved + drop;
		const shelf = landing / size;
		ground = round(max(shelf - 20, (frame.bottom - moved) / size + (W < 300 ? 30 : 10)));
		const seat = min(ground + 5, shelf + 3);
		let scale = min((seat - 8) / 66, (W - pole.x - 18) / 62);
		let least = 0;
		if (guest) {  // There is less room on the right. The head is beside the name of the tab or below it, where it can be larger.
			const name = measure(tab);
			[least, scale] = [[name.right + 3, seat - 8], [pole.x + 8, seat - name.bottom - 4]].map(([from, tall]) => [from, min(tall / 66, (W - from - 3) / 56)]).sort((a, b) => b[1] - a[1])[0];
		}
		const [wide, high] = [ceil(70 * scale), ceil(72 * scale)];
		bear = { scale, wide, high, x: round(max(least - 3 * scale, pole.x + 14 + (W - pole.x - 18 - 62 * scale) * 0.6)), y: round(seat - 65 * scale), kinds: new Uint8Array(wide * high), shades: new Float32Array(wide * high) };
		bear.moon = { x: round(bear.x + 33 * scale), radius: round(6.7 * scale) };

		hush();
		drawLand();
		hush();  // Now that the land is there
		each(0, 0, light ? W : 0, H, (x, y) => {  // The printed chart has circles and hours.
			const far = hypot(x - pole.x, y - pole.y);
			if (abs(far % 45 - 22) < 0.5 || (far > 22 && (x + y) % 2 && abs(sin(atan2(y - pole.y, x - pole.x) * 6)) * far < 2.4)) chart[y * W + x] = 1;
		});

		// Short trails near the gem and long ones far away, about as many in every ring.
		const flat = (path) => Int32Array.from(path, ([x, y]) => spot(x, y));
		const far = hypot(max(pole.x, W - pole.x), max(pole.y, H - pole.y));
		stars = [{ cells: flat(arc(pole.ring, pole.start)), hue: 1, bright: 2, radius: pole.ring, appears: 0, beat: 0 }];
		for (let radius = pole.ring + 4, n = 1; radius < far; radius += 0.9 + 1.5 * chance(n), n += 1) {
			const lots = [0.3, 0.5, 0.7, 0.9].map((shift) => chance(n + shift));
			const start = lots[1] * 2 * PI;
			const bright = lots[0] > 0.87 ? 2 : lots[0] > 0.5 ? 1 : 0;
			stars.push({ cells: flat(arc(radius, start)), twin: bright > 1 && flat(arc(radius + 1, start)), hue: lots[2] > 0.78 ? 2 : lots[2] > 0.52 ? 1 : 0, bright, radius, appears: lots[3], beat: n });
		}
		stars.sort((a, b) => a.bright - b.bright);
		drawSky();
	}

	// Roof and wall, each lit and in shadow, chimney, window and door
	const HOUSES = {
		cottage: ['........c...', '...RRRRRc...', '..RrrrrRrR..', '.RrrrrrRrrR.', 'RrrrrrrRrrrR', '.wwwwwwwWWW.', '.woowoowWWW.', '.woowoowWWW.', '.wwwwwwwWWW.'],
		gable: ['.....R......', '....RrR.....', '...RrrR.c...', '..RrrrrRc...', '.RrrrrrrR...', '..wwwwwW....', '..woowwW....', '..woowwW....', '..wwwooW....', '..wwwooW....'],
		long: ['...........c....', '..rrrrrrrrrcRR..', '.rrrrrrrrrrrrRR.', 'rrrrrrrrrrrrrRRR', '.wwwwwwwwwwwwWW.', '.woowwdwwoowwWW.', '.woowwdwwoowwWW.', '.wwwwwdwwwwwwWW.'],
		tall: ['....RR....', '...RrrR...', '..RrrrrR..', '..RrrrrR..', '.RrrrrrrR.', '.RrrrrrrR.', '..wwwwwW..', '..woowwW..', '..woowwW..', '..wwwwwW..', '..wdwooW..', '..wdwooW..', '..wdwwwW..'],
		chapel: ['...l...........', '..lll..........', '...l...........', '...R...........', '..rRR..........', '..rRR..........', '..rRR..........', '.rrRRR.........', '.rrRRR.........', 'rrrrRRR........',
			'.wwwWW.RRRRR...', '.wooWWRrrrrrR..', '.wooWRrrrrrrrR.', '.wwwRrrrrrrrrrR', '.wwwWwwwwwwwwW.', '.wdwWwoowwoowW.', '.wdwWwoowwoowW.', '.wdwWwwwwwwwwW.'],
		barn: ['......RRRRRR......', '....RRrrrrrrRR....', '..RRrrrroorrrrRR..', '.RrrrrrroorrrrrrR.', 'RRrrrrrrrrrrrrrrRR', '..rrrrrrrrrrrrrr..', '..rrrWWWWWWWWrrr..', '..rrrWdWddWdWrrr..', '..rrrWddWWddWrrr..', '..rrrWddWWddWrrr..', '..rrrWdWddWdWrrr..', '..rrrWWWWWWWWrrr..'],
		mill: ['....RR....', '...RrrR...', '..RrrrrR..', '..RrrrrR..', '..wwwwWW..', '..wwwwWW..', '..wwwwWW..', '.wwwwwwWW.', '.wwoowwWW.', '.wwoowwWW.', '.wwwwwwWW.', '.wwwwwwWW.', 'wwwwwwwwWW', 'wwwwoowwWW', 'wwwwoowwWW', 'wwwwwwwwWW', 'wwwddwwwWW', 'wwwddwwwWW'],
	};
	// Where they stand: across the picture, and how far below the edge of the hill.
	const VILLAGE = [['mill', 0.125, 2], ['long', 0.325, 3], ['gable', 0.362, 2], ['gable', 0.41, 7], ['cottage', 0.385, 9], ['chapel', 0.468, 2], ['long', 0.44, 9], ['tall', 0.51, 3], ['cottage', 0.54, 3], ['cottage', 0.905, 3],
		['barn', 0.105, 40], ['cottage', 0.165, 33], ['gable', 0.62, 38]];
	const HAMLET = [['gable', 0.375, 15], ['long', 0.51, 22], ['cottage', 0.7, 18]];

	// 'spread' is the width of a tree against its height.
	const pine = (x, foot, tall, spread = 0.34, distant = 0) => each(-20, 0, 20, tall, (dx, y) => {
		const bough = y / max(4, tall / 5) % 1;
		const half = y > tall - 3 ? 1 : (y / tall * 0.6 + bough * 0.4) * tall * spread;
		if (abs(dx) <= half) build(x + dx, foot - tall + y, C.pine + (distant ? 2 : dx < -half * 0.25 && bough > 0.35 && y < tall - 3 ? 1 : 0));
	});
	const oak = (x, foot, tall) => {
		const crown = tall * 0.36;
		each(0, 0, 2, 4, (dx, y) => build(x + dx, foot - 4 + y, C.pine));
		[[0, 0, 1], [-0.7, 0.55, 0.72], [0.8, 0.5, 0.75]].forEach(([left, down, part]) => each(-12, -12, 13, 13, (dx, dy) => {
			if (hypot(dx, dy) <= crown * part) build(x + round(left * crown) + dx, round(foot - tall + crown * (1 + down)) + dy, C.oak + (dx + dy * 1.3 < crown * (dither(dx + 12, dy + 12) - 0.9) ? 1 : 0));
		}));
	};

	function drawLand() {
		const narrow = W < 300;
		const town = round(W * (narrow ? 0.2 : 0.43));
		const shelf = landing / size;
		dome = { x: round(W * (narrow ? 0.5 : 0.8)) };
		const bump = (x, middle, wide) => Math.exp(-(((x - middle) / wide) ** 2));
		const slope = (x) => ground + 17 - 4 * sin(x / 37 + 2) - 1.5 * sin(x / 13) - 11 * bump(x, dome.x, 38)
			+ (narrow ? 7 * bump(x, town, 50) : -8 * Math.exp(-(((x - W * 0.42) / W / 0.15) ** 4)) - 8 * bump(x, W * 0.13, 32) - 6 * bump(x, W * 0.915, 24));
		const near = (x) => round(slope(x));
		const ridge = (x) => round(ground + 2 - 6 * sin(x / 41 + 1) - 3 * sin(x / 17) - 1.5 * sin(x / 7));
		[rims, windows, chimneys] = [[], [], []];
		for (let x = 0; x < W; x += 1) {
			const [far, crest] = [ridge(x), near(x)];
			const lit = clamp((slope(x - 3) - slope(x + 3)) / 3 + 0.5);  // A slope that faces the gem
			rims.push([far * W + x, x], [crest * W + x, x]);
			for (let y = far; y < H; y += 1) {
				const deep = y - crest;
				const tuft = deep > 3 && chance(x * 3.1 + y * 17.3) > 0.985 ? 1 : 0;
				build(x, y, C.land + (deep < 0 ? (y === far ? 2 : 4) : clamp(round((deep < 1 ? 3.3 : 2.7 - deep / 11) * (0.55 + 0.45 * lit) + dither(x, y) - 0.5 + tuft), 0, narrow ? 1 : 3)));  // In a narrow window it lies behind words.
			}
		}
		// Woods on the far ridge, small and pale, except where the bear is going to sit
		for (let x = 2; x < W; x += round(2 + 6 * chance(x + 0.3))) {
			if (sin(x / 19) + sin(x / 7.3) * 0.5 > -0.35 && (x < bear.x + 12 * bear.scale || x > dome.x)) pine(x, ridge(x) + 1, 4 + round(5 * chance(x + 0.7)), 0.4, 1);
		}

		// A lane winds from the village to the front, and a path leads from it to the farm.
		const top = near(town) + 3;
		const lane = (y) => { const far = (y - top) / (H - top); return town + 8 - W * 0.13 * far + 15 * sin(far * 6.5) * sqrt(max(0, far)); };
		const tread = (x, y) => { if (y > near(x)) build(x, y, C.land + (dither(x, y) < (y - top) / 50 ? 2 : 3)); };
		if (!narrow) {
			for (let y = top; y < H; y += 1) each(round(lane(y) - 0.5 - (y - top) / 14), y, round(lane(y) + 1.5 + (y - top) / 14), y + 1, tread);
			for (let x = round(W * 0.19); x < lane(top + 27); x += 1) each(x, top + 27 + round(3 * sin(x / 17)), x + 1, top + 29 + round(3 * sin(x / 17)), tread);
		}

		// A fence beside the farm
		for (let x = round(W * 0.165) + 9; !narrow && x < W * 0.26; x += 1) each(0, 0, 1, x % 6 ? 1 : 3, (_, up) => build(x, near(x) + 32 + up, C.pine + 1));

		// The houses. Their windows light up at dusk and go out one by one. A few stay awake all night.
		const things = [];
		const colors = { r: C.roof + 1, R: C.roof, w: C.wall + 1, W: C.wall, c: C.wall, l: C.steel + 1, o: C.dark, d: C.dark };
		(narrow ? HAMLET : VILLAGE).forEach(([kind, across, deep], index) => {
			const rows = HOUSES[kind];
			const x = round(W * across) - 6;
			// In the end the dialogue box comes down between them and hides none by half.
			const edge = near(x + 6);
			const foot = narrow || deep > 9 ? min(edge + deep, narrow ? H - 7 : H) : clamp(floor(shelf) - 2, edge + 1, edge + deep);
			things.push({ x, right: x + rows[0].length, foot, draw: () => {
				stamp(rows, x, foot - rows.length, colors, build);
				if (kind !== 'mill') return;
				for (let n = 2; n < 13; n += 1) [0.5, 2.07, 3.64, 5.21].forEach((turn) => [0, 1, 2].forEach((wide) => {
					if (!wide || (n > 4 && (wide > 1 || n % 3 === 0))) build(round(x + 4.5 + cos(turn) * n - sin(turn) * wide), round(foot - 15 + sin(turn) * n + cos(turn) * wide), C.steel + (wide ? 0 : 1));
				}));
			} });
			rows.forEach((row, dy) => [...row.matchAll(/oo/g)].forEach(({ index: pane }) => {
				const lot = chance(index * 3 + pane);
				const awake = !dy || narrow ? index === 1 : [8, 11].includes(index);  // Two lights are left in the end.
				windows.push({ x: x + pane, y: foot - rows.length + dy, on: 3 + lot * 9, off: awake || lot > 0.7 ? 200 : 38 + lot * 75, bed: awake ? 2 : lot * 7 % 1 });
			}));
			if (!narrow && [1, 8, 11].includes(index)) chimneys.push([x + rows[0].indexOf('c'), foot - rows.length - 1]);
		});

		// Trees in groups, larger the closer they are. None stands behind a word, before a house, the
		// observatory or another tree, or on the lane, and where the bear will sit they are low.
		for (let n = 0; n < W / 1.6; n += 1) {
			const [x, far, more, sort] = [0.1, 0.3, 0.6, 0.8].map((shift) => chance(n * 1.9 + shift));
			const at = round(x * W);
			const deep = round(2 + far * far * (narrow ? 20 : 46));
			const [foot, tall] = [near(at) + deep, round((8 + deep * 0.22 + more * 9) * (narrow ? 0.7 : 1))];
			if (sin(at / 21 + deep / 7) + sin(at / 8.7) * 0.6 < 0.1 - more * 0.5 || abs(at - lane(foot)) < 6 + deep / 6) continue;
			if (abs(at - dome.x) < 31 && foot - tall < near(dome.x) + 5) continue;
			if (deep < 12 && max(more, sort) > 0.6 && abs(at - bear.x - 24 * bear.scale) < 24 * bear.scale) continue;
			if ([-4, 4].some((side) => [foot - tall, foot].some((y) => dim[spot(at + side, y)] > 1))) continue;
			if (things.some((other) => at + tall * 0.4 > other.x && at - tall * 0.4 < other.right && foot > other.foot - 3 && foot - tall < other.foot)) continue;
			things.push({ x: at - 2, right: at + 2, foot, draw: () => (sort > 0.76 ? oak(at, foot, round(tall * 0.8)) : pine(at, foot, tall, 0.26 + 0.16 * sort)) });
		}
		things.sort((a, b) => a.foot - b.foot).forEach((thing) => thing.draw());
		// Closer by and larger, in the corners
		if (!narrow) [[33, 21], [4, 50], [19, 35], [W - 30, 18], [W - 5, 44], [W - 18, 29]].forEach(([x, tall]) => pine(x, H + 2, tall));

		// The observatory's house. Its dome turns, so that is drawn each time.
		dome.y = near(dome.x) - 10;
		each(-DOME - 2, 0, DOME + 3, 14, (x, y) => {
			if (y > 1 && abs(x) > DOME - 1) return;
			const tone = 2.7 - 2.6 * abs(x / DOME + 0.42) ** 1.6 + (y < 1 ? 0.8 : y === 2 || y > 12 ? -1 : 0) + (dither(x, y) - 0.5) * 0.4;
			const door = y > 5 && abs(x - 1) < (y === 6 ? 2 : 3);
			build(dome.x + x, dome.y + y, door ? C.dark : C.steel + clamp(round(tone), 0, 3));
		});
		[[-12, 5], [-12, 6], [0, 4]].forEach(([x, y]) => windows.push({ x: dome.x + x, y: dome.y + y, on: 5, off: 200, bed: 0.3 }));
	}

	// Dusk is warm over the hills and midnight is not. The last hour is warm again, until all are asleep.
	function drawSky() {
		const night = max(sin(clamp(shown / 100) * PI), late) + late * 0.5;
		each(0, 0, W, H, (x, y) => {
			const height = min(1, y / (ground + 4)) ** 1.7 * (9.6 - 3 * night);
			base[y * W + x] = land[y * W + x] || (chart[y * W + x] ? C.chart : C.sky + min(9, floor(height + dither(x, y))));
		});
	}

	// ---------- What moves ----------
	function drawStars(turned, dusk, tail, fade, quiet) {
		for (const { cells, twin, bright, hue, radius, appears, beat } of stars) {
			if (dusk < appears) continue;
			const head = clamp(round(turned / TURN * cells.length), 0, cells.length - 1);
			const color = C.trail + hue * 4;
			for (let j = round(head * tail(radius)); j < head; j += 1) {
				const near = (head - j) / (head + 1);
				const tone = clamp(bright + (near < 0.16 ? 1 : near < 0.5 ? 0 : -1) - fade, 0, 3);
				if (twin) dot(twin[j] ?? -1, color + max(0, tone - 1));
				dot(cells[j], color + tone);
			}
			if (fade > 1 || cells[head] < 0) continue;
			const wink = (dusk - appears < 0.12 && dusk < 1) || (ticks + beat * 7) % 47 < 5;
			if (quiet || !bright) dot(cells[head], color + (wink ? 3 : quiet ? bright : 2));
			else cross(cells[head] % W, floor(cells[head] / W), color + (wink || bright > 1 ? 3 : 1), bright + (wink && bright > 1 ? 1 : 0), color + 1);
		}
	}
	function drawDome(open, turn) {
		each(-DOME, -DOME, DOME + 1, 0, (x, y) => {
			const half = sqrt(DOME * DOME - (y + 0.4) ** 2);
			if (abs(x) > half) return;
			const slit = abs(x - half * sin(turn)) / cos(turn);
			const seam = abs(((Math.asin(x / (half + 0.4)) - turn) / 0.55 % 1 + 1) % 1 - 0.5) < 0.05;
			const tone = -(x * 0.62 + y * 0.78) / DOME * 2.7 + 0.9 + dither(x, y) * 0.7 - (seam || y > -2 ? 1 : 0);  // Lit from the gem's side
			const color = open && y < -3 && slit < 4.6 * open + 1 ? (slit > 4.6 * open ? C.steel + 3 : y > -6 ? C.ember : C.dark) : C.steel + clamp(floor(tone), 0, 3);
			buf[spot(dome.x + x, dome.y + y)] = color;
		});
		each(-2, 0, 3, 15 * open, (x, n) => {  // The telescope looks out of it.
			buf[spot(round(dome.x + (DOME * 0.7 + n * 0.95) * sin(turn) + x), round(dome.y - DOME * 0.42 - n * 0.95))] = C.steel + (n > 13 || x < -1 ? 3 : x < 1 ? 2 : 1);
		});
	}
	function drawMoon(place) {
		const { radius } = bear.moon;
		const [x, y] = [round(place.x), round(place.y)];
		each(-radius, -radius, radius + 1, radius + 1, (dx, dy) => {
			const out = hypot(dx, dy) - radius;
			const inner = hypot(dx - radius * 0.31, dy - radius * 0.24) / radius - 0.87;
			if (out <= 0.3 && inner > 0) put(x + dx, y + dy, C.moon + (inner < 0.04 || (light && out > -0.8) ? 2 : inner < 0.13 + 0.1 * dither(dx, dy) ? 1 : 0));
		});
		if (y - radius < ground) rims.forEach(([i, at]) => {  // It gives the hills a bright edge, less so when it is high up.
			const near = 1 - abs(at - x) / radius / 3.4 - clamp((ground - y) / radius / 9, 0, 0.6);
			if (land[i] >= C.land && land[i] < C.land + 5 && near + dither(at, 0) * 0.3 > 0.2) buf[i] = near > 0.72 ? C.moon + 1 : near > 0.42 ? C.moon + 2 : C.land + 3;
		});
	}
	const moonrise = (risen) => ({ x: bear.moon.x - 30 * (1 - risen), y: ground + bear.moon.radius * (1.3 - 1.9 * sin(risen * PI / 2)) });

	// The bear is made of ovals: x, y, half width, half height, turn and kind. The last covers the others.
	function bearShapes({ lift, lick, head, nod, wag, eyes, perk }) {
		const limb = (x, y, toX, toY, thick, kind = 'fur', joined = 0) => [(x + toX) / 2, (y + toY) / 2, hypot(toX - x, toY - y) / 2 + thick, thick, atan2(toY - y, toX - x), kind, joined];
		// The head turns on its neck, and the ears follow a moment later.
		const turned = (x, y, late = 0) => [30 + (x - 30) * cos(head) - (y - 33) * sin(head), 33 + nod + late + (x - 30) * sin(head) + (y - 33) * cos(head)];
		const oval = (x, y, wide, high, turn, kind, late) => [...turned(x, y, late), wide, high, turn + head, kind];
		const curve = (x, y, wide, high, thick) => [limb(...turned(x - wide, y + high), ...turned(x, y), thick, 'dark'), limb(...turned(x, y), ...turned(x + wide, y + high), thick, 'dark')];
		// Asleep, happy, or open, and then with the gem's light in them.
		const eye = (x, y, wide, state) => (state === 'asleep' ? curve(x, y + 1.6, wide, -1.5, 0.7) : state === 'happy' ? curve(x, y, wide, 2.1, 0.75) : [
			oval(x, y, wide, wide * 1.28 * state, 0, 'dark'), oval(x + 0.2, y + wide * 0.62, wide * 0.62, wide * 0.42 * state, 0, 'gloss'), oval(x, y + wide * 0.28, wide * 0.72, wide * 0.5 * state, 0, 'dark'),
			oval(x - wide * 0.22, y - wide * 0.45 * state, wide * 0.42, wide * 0.46 * state, 0, 'shine'), oval(x + wide * 0.4, y + wide * 0.4, 0.5, 0.5 * state, 0, 'glint')]);
		const ear = -nod * 0.7 - perk;
		const elbow = [37 + 5 * lift, 48.5 + 2.5 * lift];
		const paw = [43 + 6.6 * lift, 52 - 12.4 * lift - nod * lift + sin(lick * PI) * 0.8];
		const reach = atan2(paw[1] - elbow[1], paw[0] - elbow[0]);
		const tip = [paw[0] - 3 + lick, paw[1] + 1 - 3.4 * lick];
		const parts = [
			[7.5 - abs(wag) * 1.5, 50 + wag * 4, 6.8, 6.3, 0, 'fur'], [47, 60, 6, 4.6, 0, 'fur'], [26, 47, 14.5, 15, 0.12, 'fur'],
			[30, 58.5, 11.5, 6, 0, 'fur'], [41.5, 59.4, 4.8, 5, 0, 'cream'], limb(43, 44, 48.5, 47, 3.5),
			oval(12, 10, 8.5, 8.5, 0, 'fur', ear), oval(12.9, 11.4, 5, 5.3, 0, 'inner', ear),
			oval(49.5, 6.8, 7.5, 8, 0, 'fur', ear), oval(49.6, 8.4, 4.2, 5, 0.2, 'inner', ear),
			oval(31, 22, 20, 15.5, 0.05, 'fur'), oval(42.5, 29.4, 12, 6.9, -0.05, 'cream'), ...(lick > 0 ? [oval(46.6, 33.4, 3, 1.8, 0, 'dark')] : curve(46.6, 32.8, 3.8, -1.2, 0.5)), limb(...turned(48.4, 26), ...turned(46.6, 32.6), 0.42, 'dark'),
			oval(49, 25, 3.5, 2.4, 0.1, 'dark'), oval(48.2, 24.1, 1.7, 0.7, 0.1, 'gloss'),
			...eye(26.5, 23.6, 2.9, eyes[0]), ...eye(44.6, 19.2, 2.5, eyes[1]),
			limb(33, 43, ...elbow, 4.6), limb(...elbow, ...paw, 4.3, 'fur', 1),
		];
		const arm = parts.length - 1;
		if (lick > 0) parts.push(limb(...turned(46.4, 35.4), ...tip, 2.4, 'lap'), limb(...turned(46.2, 35.2), tip[0] - 0.3, tip[1] - 0.5, 1.7, 'tongue'), limb(...turned(46.4, 35), ...tip, 0.3, 'lap'));
		// Each claw grows out of a toe, so they tilt with the paw.
		[-0.8, 0.8, 0].forEach((side) => [[3, 6.2, 1.4, 'edge'], [3, 5.8, 0.9, 'claw'], [2.4, 2.7, 1.6, 'toe']].forEach(([from, to, thick, kind]) => {
			parts.push(limb(...[from, to].flatMap((far) => [paw[0] + far * cos(reach + side), paw[1] + far * sin(reach + side)]), thick, kind, kind === 'toe' ? parts.length - arm : 0));
		}));
		return parts;
	}
	const COATS = { fur: 0, toe: 0, cream: 3, inner: 6 };
	function drawBear(filled, gone, pose) {
		const { scale, wide, high, kinds, shades } = bear;
		const [left, top] = [bear.x - round(4 * scale), bear.y - round(4 * scale)];
		const shapes = bearShapes(pose).map(([x, y, a, b, turn, kind, joined]) => ({ x: (x + 4) * scale, y: (y + 4) * scale, a: a * scale, b: b * scale, c: cos(turn), s: sin(turn), coat: COATS[kind], kind, joined }));
		const solid = { dark: C.dark, gloss: C.gloss, shine: C.shine, glint: C.gem + 1, lap: C.tongue, tongue: C.tongue + 1, claw: C.moon, edge: C.rim };
		kinds.fill(0);
		shapes.forEach((shape, index) => {
			const { a, b, c, s } = shape;
			const reach = max(a, b);
			each(max(0, round(shape.x - reach)), max(0, round(shape.y - reach)), min(wide, shape.x + reach), min(high, shape.y + reach), (x, y) => {
				const [dx, dy] = [x - shape.x, y - shape.y];
				const [u, v] = [(dx * c + dy * s) / a, (dy * c - dx * s) / b];
				if (u * u + v * v >= 1) return;
				kinds[y * wide + x] = index + 1;
				shades[y * wide + x] = sqrt(1 - u * u - v * v) * 0.7 - (u * c - v * s) * 0.5 - (u * s + v * c) * 0.75 - 0.25;  // Round, and lit from the gem's side
			});
		});
		// Its stars come out from the feet to the ears, and the coat fills in behind them. In the end the coat goes first.
		const step = scale > 3.4 ? 4 : 3;
		const shadow = round(scale * 1.2);
		const out = (x, y, lot) => filled > (1 - y / high) * 0.8 + lot * 0.08 && gone < 0.35 + lot * 0.65;
		each(0, 0, wide, high, (x, y) => {
			const i = y * wide + x;
			const own = kinds[i];
			if (!own) return;
			const n = floor(y / step) * 97 + floor(x / step);
			const lot = chance(n * 1.37);
			const { coat, kind, joined } = shapes[own - 1];
			const there = filled > (1 - y / high) * 0.8 + 0.08 + dither(x, y) * 0.12 && gone * 2 < dither(x, y);
			if (coat === undefined) return void (there && put(left + x, top + y, solid[kind]));
			const over = kinds[i - shadow * wide - floor(shadow / 2)];  // What lies on top of it throws a shadow.
			const shade = shades[i] - (over > own && shapes[over - 1].coat !== undefined && over - shapes[over - 1].joined !== own ? 0.8 : 0);
			const tone = (more) => clamp(floor(shade * 1.35 + 1.15 + more), 0, 2);
			const edge = [i - 1, i + 1, i - wide, i + wide].some((beside) => kinds[beside] < own && (!joined || kinds[beside] !== own - joined));
			const [dx, dy] = [x % step - floor(lot * 2), y % step - floor(chance(n + 0.5) * 2)];
			const large = light ? 2 - tone((lot - 0.5) * 0.8) : tone((lot - 0.5) * 0.8);
			const wink = lot > 0.94 && (ticks + n) % 29 < 6;
			const star = lot * 97 % 1 < (coat > 5 ? 0.35 : 0.4 + large * 0.25) && (wink ? hypot(dx - 1, dy - 1) < 1.2 : max(dx, dy) < (large > 1 || (large && lot > 0.55) ? 2 : 1) && min(dx, dy) >= 0);
			if (star && out(x, y, lot)) put(left + x, top + y, C.dots + coat + (light ? 2 - large : large));
			else if (there) put(left + x, top + y, edge ? C.rim + (shade > -0.3 ? 1 : 0) : C.coat + coat + tone((dither(x, y) - 0.5) * 0.9));
		});
		// The brightest stand around the edges.
		shapes.forEach(({ x, y, a, b, c, s, coat, kind, joined }, index) => {
			const count = coat < 6 && kind !== 'toe' ? round(PI * (a + b) / step) : 0;
			for (let n = 0; n < count; n += 1) {
				const [dx, dy] = [cos(n / count * 2 * PI) * (a - 1), sin(n / count * 2 * PI) * (b - 1)];
				const at = [round(x + dx * c - dy * s), round(y + dx * s + dy * c)];
				const i = at[1] * wide + at[0];
				if (kinds[i] !== index + 1 || !out(...at, chance(n * 3.3)) || (joined && [-3, 0, 3].some((off) => kinds[i + off] === index + 1 - joined || kinds[i + off * wide] === index + 1 - joined))) continue;
				each(...at, at[0] + 2, at[1] + 2, (...cell) => put(left + cell[0], top + cell[1], light ? C.rim : shades[i] > -0.45 ? C.line : C.dots + coat + 1));
			}
		});
	}

	function drawEnding(during) {
		const ease = (part) => 1 - (1 - part) ** 3;
		const wave = (start, end) => sin(during(start, end) * PI);
		// Asleep while it fills in. It wakes, sees the reader, licks its paw, looks again and winks.
		const awake = ease(during(1580, 1760));
		const lift = ease(during(1880, 2030)) * (1 - ease(during(2330, 2480)));
		const lick = during(2010, 2330) % 1;
		const wag = sin(during(2460, 2700) * 2 * PI);
		const gone = during(2700, 2980);
		const open = lick > 0 ? 'happy' : awake > 0.8 ? 1 : awake > 0 ? 0.45 : 'asleep';
		const nod = 2.4 * (1 - awake) - wave(1600, 1860) * 1.6 - sin(lick * 2 * PI) * 1.2 + wave(1860, 2010) * 1.2;
		const head = 0.07 * (1 - awake) - 0.05 * lift + 0.05 * wave(2460, 2860);
		if (gone < 1) drawBear(during(1020, 1540), gone, { wag, nod, head, lift, lick, perk: wave(1600, 1760) * 1.6, eyes: [open, wave(2520, 2680) > 0.3 ? 'happy' : open] });
		// The moon climbs until it is where a Teddiursa has it. When the bear is gone it sets.
		const climb = ease(during(250, 1000));
		const from = moonrise(clamp((shown - 74) / 26));
		const to = { x: bear.x + (30 + 3 * cos(head) + 20.5 * sin(head)) * bear.scale, y: bear.y + (33 + nod + 3 * sin(head) - 20.5 * cos(head)) * bear.scale };
		const down = (1 - cos(during(2900, 4700) * PI)) / 2;
		const end = moonrise(0.1);
		const way = (side) => from[side] + (to[side] - from[side]) * climb + (end[side] - to[side]) * down;
		if (down < 1) drawMoon({ x: way('x'), y: way('y') });
		// Seven stars light up, the gem last, and lines join them. Only the gem's end of the tail holds still.
		const body = DIPPER.map(([x, y]) => [bear.x + x * bear.scale, bear.y + y * bear.scale]);
		const [x, y] = [body[0][0] - pole.x, body[0][1] - pole.y];
		const along = (part, sag) => [pole.x + x * part - sag * y / 9, pole.y + y * part + sag * x / 9];
		const seven = [[pole.x, pole.y], along(0.36, 1 + wag), along(0.7, 1.1 - wag * 0.8), ...body];
		const since = (star) => during(620, 1050) * 7 - (star + 6) % 7;
		[[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 3]].forEach(([a, b]) => {
			const [dx, dy] = [seven[b][0] - seven[a][0], seven[b][1] - seven[a][1]];
			const steps = round(max(abs(dx), abs(dy)));
			for (let n = 5; n < min(steps - 4, steps * min(since(a), since(b))); n += 1) if (n % 4 !== 3) put(seven[a][0] + dx * n / steps, seven[a][1] + dy * n / steps, C.trail + (late > 0.4 ? 1 : 2));
		});
		seven.forEach((place, star) => { if (star && since(star) > 0) cross(...place, C.trail + 3, since(star) < 1.4 ? 5 : gone ? 2 : 3, C.trail + (gone ? 1 : 2)); });
		// In the end the gem and its star shine once more. They are what stays.
		drawGem(round(5 * during(1000, 1100) - 2 * during(1200, 1400) + 4 * wave(2480, 2720) - 3 * during(2850, 2950) + 4 * wave(5300, 6000)));
		if (gone) drawStar(2 + round(3 * wave(5300, 6000)));
	}
	function drawStar(arm, dawn = 1) {  // The one beside the gem
		const [x, y] = arc(pole.ring, pole.start).at(-dawn);
		cross(x, y, C.trail + 4 + dawn * 2, arm, C.trail + 5);
		if (!dawn) put(x, y, C.trail + 6);
	}
	const drawCloud = (x) => stamp(['...ww.....', '..wwwwww..', '.wwwwwwwww', 'gwwwwwgggg', '.gggggggg.'], x, pole.y - pole.ring - 2, { w: C.steel + 2, g: C.steel + 1 }, put);
	function drawGem(rays = 0) {
		if (pole.drawn) stamp(['.lmmd.', 'llmmdd', 'lmmmdd', '.lmdd.', '..md..'], pole.x - 3, pole.y - 2, { l: C.gem + 2, m: C.gem + 1, d: C.gem }, put);
		for (let n = 6; n < 6 + rays; n += 1) [[-1, 0], [0, 1], [0, -1], [0.7, 0.7], [-0.7, 0.7], [0.7, -0.7], [-0.7, -0.7]].forEach(([dx, dy], index) => {
			if (index < 3 || n < 6 + rays / 2) put(pole.x + dx * n, pole.y + dy * n, C.gem + (n < 6 + rays / 2 ? 2 : 1));
		});
	}

	// A shooting star, and somebody who goes home against the turning of the sky.
	function drawVisitors() {
		for (let n = 0; n < 200; n += 1) {
			const at = (shown - 31) / 7 - n / W;
			if (at < 0 || at > 1) continue;
			put(W * 0.86 * at, H * (0.32 + 0.44 * at), n < 9 ? C.core : C.trail + 7 - floor(n / 50));
			if (n < 70) put(W * 0.86 * at, H * (0.32 + 0.44 * at) - 1, C.trail + (n < 24 ? 7 : 5));
		}
		const way = (shown - 38) / 34;
		if (way <= 0 || way >= 1) return;
		const radius = hypot(W * 0.5 - pole.x, ground - 24 - pole.y);
		const [x, y] = [round(pole.x + radius * cos(0.15 + way * 1.9)), round(pole.y + radius * sin(0.15 + way * 1.9))];
		const wink = ticks % 28;
		if (wink > 6) cross(x, y, C.trail + 10, 1);
		else stamp(['...p...', '...P...', 'pPPrPPp', '.PrrrP.', '..PrP..', '.PP.PP.', '.p...p.'], x - 3, y - 3, { p: C.trail + 9, P: C.trail + 10, r: wink < 4 ? C.ember : C.trail + 11 }, put);
	}
	function drawSmoke() {  // It leaves a chimney in puffs, which grow, drift and fade. In the end only one stove is still warm.
		chimneys.forEach(([x, y], lane) => {
			for (let n = 0; n < 9; n += 1) {
				const rise = (n + lane * 0.4 + ticks / 24) % 9 / 9;
				if (lane !== 1 && rise < late * 1.2) continue;
				const at = [round(x + rise * 6 + 1.6 * sin(rise * 6 + lane * 2)), round(y + 1 - rise * 15)];
				each(-1, -1, 3, 3, (dx, dy) => { if (hypot(dx - 0.4, dy - 0.4) < 0.7 + rise * 1.3 && dither(at[0] + dx, at[1] + dy) > rise * 1.2 - 0.25) buf[spot(at[0] + dx, at[1] + dy)] = C.cloud + (rise < 0.3 ? 3 : rise < 0.65 ? 2 : 1); });
			}
		});
	}
	function drawClouds(part) {
		[[0.42, 1], [0.68, -1], [0.92, 1]].forEach(([height, side], layer) => {
			const front = (1 - cos(clamp(part * 1.3 - layer * 0.15) * PI)) / 2 * (W + 90);
			for (let x = 0; x < W; x += 1) {
				const behind = front - (side > 0 ? x : W - x);
				const along = x + layer * 9;
				let puff = 0;
				for (let n = floor(along / 26) - 1; n < along / 26 + 2; n += 1) puff = max(puff, sqrt(max(0, (15 + 11 * chance(n + layer * 40 + 9)) ** 2 - (along - n * 26) ** 2)));
				const crest = round(ground + 10 - (ground * (1 - height) + 10) * (1 - (1 - clamp(behind / 90)) ** 2) - puff * clamp(behind / 12));
				for (let y = crest; behind > 0 && y < ground + 20; y += 1) put(x, y, C.cloud + layer + (y < crest + 2 ? 1 : 0));
			}
		});
	}

	// ---------- One frame ----------
	function draw() {
		if (!stars) return;
		const past = began === null ? Infinity : performance.now() - began;
		const during = (start, end) => (stays ? clamp((past - start) / (end - start)) : 0);
		const [showing, failing] = [stays && phase === 'done', stays && phase === 'failed'];
		if (phase !== 'installing' && !stays) {  // Before it, and when the page was built again: one star beside the gem
			buf.fill(0);
			if (phase === 'failed') drawCloud(pole.x - 5);
			else drawStar(phase === 'done' ? 2 : 1, phase === 'done' ? 1 : 0);
			drawGem();
			return paint(backdrop, 2);
		}
		buf.set(base);
		// The sky stops with a jolt. Then every trail runs back into its star.
		const jolt = showing ? sin(during(0, 260) * 3 * PI) * (1 - during(0, 260)) * 0.012 : 0;
		const tail = showing ? (radius) => during(230 + radius * 0.3, 530 + radius * 0.3) ** 3 : () => 0;
		drawStars(shown / 100 * TURN + jolt, clamp(shown / 11), tail, failing ? floor(during(200, 1300) * 3) : 0, showing && during(700, 701));
		if (showing) drawEnding(during);
		else {
			drawVisitors();
			drawGem();
			if (shown > 74) drawMoon(moonrise(clamp((shown - 74) / 26) * (1 - during(0, 900))));
			if (failing || again) drawClouds(failing ? during(0, 1400) : 1 - shown / 12);  // For another try they part.
			if (failing && past > 1600) drawCloud(pole.x - 5 - round(9 * (1 - during(1600, 2300))));
		}
		const [evening, dark] = failing ? [900, 1700] : [3100, 2200];
		windows.forEach(({ x, y, on, off, bed }) => { if (shown > on && shown < off && during(evening, evening + dark) <= bed && !dim[y * W + x - 2] && !dim[y * W + x + 3]) buf.fill(C.lamp, y * W + x, y * W + x + 2); });
		drawSmoke();
		drawDome(clamp((shown - 13) / 5) * (1 - (failing ? during(0, 700) : during(3300, 4100))), (shown / 100 - 0.6) * (failing ? 1 - during(300, 1300) : 1));
		// The page comes back in front of the same night that covered it.
		const covers = showing && past < SHOW;
		if (!covers || past < 400 || past > 2900) paint(backdrop, stays || again ? 1 : clamp(shown / 9));
		if (covers) paint(curtain, during(40, 380) - during(2990, 3380), past > 2900);
	}

	// How much of the picture is there: night falls from the top. For the ending it falls once more, in front of
	// the page, so that no part of the page is ever half there, and leaves it again from the hills upward.
	function paint(canvas, part, leaves) {
		const words = part > 1 || canvas === curtain ? 0 : 1;
		const band = canvas === curtain ? 0.14 : 0.35;
		for (let y = 0, i = 0; y < H; y += 1) {
			const there = (part * (1 + band) - y / H) / band;
			for (let x = 0; x < W; x += 1, i += 1) {
				const over = there - dither(x, y);
				const color = words && dim[i] > 1 && ((buf[i] >= C.trail && buf[i] < C.trail + 12) || buf[i] === C.core) ? base[i] : buf[i];
				if (color >= C.gem && color < C.gem + 3) screen[i] = lut[color];  // The gem always stays.
				else screen[i] = over < 0 ? 0 : lut[(over < 0.2 && there < 0.95 && !leaves ? C.dawn : color) + dim[i] * words * LEVELS];
			}
		}
		canvas.getContext('2d').putImageData(picture, 0, 0);
	}

	// ---------- Time ----------
	function tick() {
		ticks += 1;
		const past = performance.now() - began;
		if (phase === 'installing') {
			const before = shown;
			// Without news it still creeps on a little, so that the sky never stands quite still.
			shown += max(clamp((target - shown) * 0.13, 0, 1.5), (min(target + 3, 100) - shown) * 0.004, 0);
			if (again) age(1 - shown / 12);
			if (floor(shown / 6) !== floor(before / 6)) drawSky();
		} else {
			if (phase === 'done') stepAside(past);
			if (past > (phase === 'done' ? REST : FAIL)) settle();
			age(began === null ? 1 : (past - (phase === 'done' ? 3000 : 500)) / 2000);
		}
		draw();
	}
	function age(part) {
		const next = floor(clamp(part) * 6) / 6;
		if (next === late) return;
		late = next;
		mixColors();
		drawSky();
	}

	// When the page is gone the box falls, bounces once, and rises again before the page is back. It never
	// lands on what has the keyboard focus: then it stays where it is, or goes back there.
	function stepAside(past) {
		if (past > SHOW) return void (page.dataset.polestar === 'show' && settle(began));
		const [fall, bounce, back] = [[340, 620], [620, 790], [2720, 3000]].map(([start, end]) => clamp((past - start) / (end - start)));
		const focus = page.querySelector('.group :focus-visible')?.closest('.px-row').getBoundingClientRect();
		const taken = focus && focus.bottom > landing ? 1 : 0;
		stay = clamp(stay + (taken || -1) * 0.34);
		page.dataset.polestar = 'show';
		page.style.setProperty('--polestar-drop', `${round((drop * fall ** 2 - 8 * sin(bounce * PI)) * (1 - back) ** 2 * (1 - stay))}px`);
	}
	function settle(goesOn = null) {
		if (goesOn === null) timer = clearInterval(timer);
		began = goesOn;
		if (stays) page.dataset.polestar = 'night';
		else delete page.dataset.polestar;
		page.style.removeProperty('--polestar-drop');
		if (!page.getAttribute('style')) page.removeAttribute('style');
	}
	const scrolled = () => {
		hush();
		if (stays && !timer) draw();
	};

	function update({ view, phase: next, percent, section: where }) {
		if (view !== 'stable') {
			stays = false;
			settle();
			[resized, restyled].forEach((observer) => observer.disconnect());
			page.removeEventListener('scroll', scrolled, true);
			page.querySelectorAll('.polestar').forEach((piece) => piece.remove());
			return void (phase = '');
		}
		const was = phase;
		phase = next;
		section = GEMS[where] ? where : 'stable';
		tab = document.querySelector(`[data-release-view="${section}"]`);
		target = percent ?? (next === 'installing' && was === next ? target : 0);
		if (next === was && !(next === 'installing' && still())) return;
		if (phase === 'installing' && was !== phase) again = stays;
		stays = was === 'installing' && ['done', 'failed'].includes(phase);
		late = Number(still() ? stays : again && phase === 'installing');
		if (phase === 'installing') {
			page.dataset.polestar = 'night';
			shown = still() ? target - target % 12 : was ? 0 : target;  // The player may come back in the middle.
			if (!still()) timer ||= setInterval(tick, 50);
		} else if (stays && !still()) began = performance.now();
		else {
			if (stays && phase === 'done') shown = 100;
			settle();
		}
		renew();
		if (backdrop.isConnected) return;
		page.prepend(backdrop, curtain);
		page.addEventListener('scroll', scrolled, true);
		[page, box, document.getElementById('recent-changes')].forEach((element) => resized.observe(element));  // The list of changes may go, and trees grow there.
		[document.documentElement, document.body].forEach((element) => restyled.observe(element, { attributeFilter: ['data-theme', 'class'] }));
	}

	// Between two tabs the page still tells the old one's state for a moment. Only the last counts.
	let latest = null;
	window.updateAnimations['stable-polestar'] = (state) => {
		if (state.view !== 'stable') {  // At once, or the page scrolls to where the box is now.
			latest = null;
			return update(state);
		}
		if (!latest) queueMicrotask(() => {
			const now = latest;
			latest = null;
			if (now) update(now);
		});
		latest = state;
	};
})();
