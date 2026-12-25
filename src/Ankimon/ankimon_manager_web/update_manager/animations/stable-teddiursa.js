// Stable: a night goes by behind the page. The sky turns around the green gem on
// the tab as far as the install is, and every star draws its trail, while the gem
// alone stays. In the end all the stars fly together and are a Teddiursa, who comes
// down so hard that the village falls to pieces. He shakes himself until the stars fly
// home, and the night stays behind the page.
// It also plays for Experimental and Pre-release, around the gem of their own tab.
(() => {
	'use strict';
	const TURN = 2.1;  // How far the sky turns: eight hours of a night
	const SHOW = 6320;  // Milliseconds from the last percent until the page is back,
	const REST = 9100;  // until everybody is asleep and nothing moves any more,
	const FAIL = 2900;  // and until then after a failure
	const DOME = 20;  // Radius of the observatory's dome
	const LEVELS = 128;  // Room for the palette, once for each of three levels of dimming
	const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + 0.5) / 16);
	const GEMS = { stable: 'type-grass', experimental: 'type-electric', 'pre-release': 'type-fire' };  // The tabs, and the color of each gem
	const { hypot, round, floor, ceil, max, min, sin, cos, sqrt, abs, atan2, exp, PI } = Math;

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
		gem: ['gem 55 paper', 'gem', 'gem 45 ink'],
		lamp: ['type-fire 66 white | type-fire 80 ink'], ember: ['accent-red 36 paper | accent-red 70 paper'], dawn: ['type-fairy 60 type-fire 34 paper | type-fairy 60 type-fire 30 paper'],
		core: ['ink'], dark: ['bg-darker | text-bright'],
		dust: ['type-ground 18 text-muted 26 paper', 'type-ground 26 text-muted 42 paper', 'type-ground 34 text-muted 58 paper'],
	};
	// Teddiursa and the light that he is made of
	const TINTS = {
		ink: 'type-fighting 22 type-ghost 34 bg-darker | type-fighting 30 type-ghost 45 black',
		fur: 'type-fire 84 type-ground', shade: 'type-fire 66 type-dark | type-fire 72 type-dark', light: 'type-fire 56 type-electric', brow: 'type-fire 50 type-dark', inner: 'type-fire 34 type-dark 80 black | type-fire 40 type-dark',
		oat: 'type-ground 40 white', oat2: 'type-ground 74 type-fire 70 white', blush: 'type-psychic 42 type-ground 70 white', pad: 'type-ground 46 white',
		eye: 'type-ghost 16 black', white: 'white', deep: 'type-fighting 45 black', tongue: 'type-psychic 70 white',
		spark: 'white | type-electric 24 white', gold: 'type-electric 60 white | type-electric 62 type-fire', amber: 'type-electric 45 type-fire | type-fire 80 type-electric', ember: 'type-fire 45 paper',
		halo1: 'type-fire 14 type-water 30 paper | type-electric 34 paper', halo2: 'type-fire 7 type-water 19 paper | type-electric 22 paper', halo3: 'type-water 11 paper | type-electric 11 paper',
		hill1: 'type-fire 62 paper | type-electric 70 type-fire 60 paper', hill2: 'type-fire 34 type-water 34 paper | type-electric 44 value 30 paper',
	};
	PALETTE.tints = Object.values(TINTS);
	const C = {};  // Where each of them starts
	Object.entries(PALETTE).reduce((start, [name, colors]) => { C[name] = start; return start + colors.length; }, 0);
	const TONE = Object.fromEntries(Object.keys(TINTS).map((name, n) => [name, C.tints + n]));

	const page = document.querySelector('.app-container');
	const box = document.getElementById('update-dialogue');
	// One canvas behind the page, and one in front of it that swallows the page for the ending.
	const [backdrop, curtain] = ['polestar', 'polestar polestar-curtain'].map((className) => Object.assign(document.createElement('canvas'), { className, ariaHidden: 'true' }));
	curtain.addEventListener('click', () => { if (began !== null) began = min(began, performance.now() - DRY - 200); });  // On to where the page comes back
	const lut = new Uint32Array(3 * LEVELS);
	const renew = () => { layout(); draw(); };
	const resized = new ResizeObserver(renew);
	const restyled = new MutationObserver(renew);  // Another theme, or the sprites are hidden
	const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
	const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
	const chance = (n) => abs(sin(n * 127.1 + 3.7) * 43758.5) % 1;  // The same every time
	const dither = (x, y) => BAYER[(y & 3) * 4 + (x & 3)];
	const each = (left, top, right, bottom, run) => { for (let y = top; y < bottom; y += 1) for (let x = left; x < right; x += 1) run(x, y); };

	const poses = new Map();  // The bear in the poses of the last pictures
	let size;  // One pixel of the picture in pixels of the page
	let light, W, H, picture, screen, buf, spare, base, chart, dim;
	let land, whole, bare, scene;  // The one in the picture: with the village, without it, or while it falls
	let deep, lifts, crests, skyline;  // How close the trees are, how far the ground is lifted, and where the hills begin
	let pole, ground, drop, landing, rises, shelf, stars, rims, windows, chimneys, dome, bear, flight, buildings, observatory;
	let [phase, section, tab] = ['', '', null];
	let [timer, ticks, target] = [0, 0, 0];
	let shown = 0;  // The percent that the sky has reached. It follows the real one smoothly.
	let turning = false;  // The install is done before the sky is: it turns on to the end first.
	let [fell, shaken] = [0, 0];  // How far the village has fallen down, and what the land shows of it
	let began = null;  // When the ending began, while it runs
	let stay = 0;  // How far the dialogue box has gone back to make room
	let [stays, again] = [false, false];  // The night stays after an install. Another try goes on from there.
	let warm = 0;  // How much of the bear's light falls on the village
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
		const [sky, glow] = [color(PALETTE.sky[4]), color(light ? 'type-fire 46 black' : 'type-fire 55 white')];
		const asleep = (index) => late * (index >= C.steel && index < C.moon ? 0.68 : index >= C.cloud && index < C.trail ? 0.58 : (index >= C.land && index < C.cloud) || (index >= C.pine && index < C.moon) || index === C.dark || index === C.chart ? 0.42 : 0);  // Less light on the land
		Object.values(PALETTE).flat().forEach((spec, index) => [0, 0.5, 0.82].forEach((away, level) => {
			// Behind words only the lights are dimmer, not the sky itself. Trails keep to their two dimmest tones.
			const loud = level && index > C.trail && index < C.trail + 12 && (index - C.trail) % 4;
			const [r, g, b] = color(loud ? Object.values(PALETTE).flat()[index - loud + 1] : spec)
				.map((part, n) => part + (glow[n] - part) * (index >= C.roof && index < C.steel ? warm * 0.42 : index >= C.steel && index < C.moon ? warm * 0.12 : 0))
				.map((part, n) => round(part + (sky[n] - part) * max(asleep(index), index < C.trail + 12 ? 0 : away)));
			lut[level * LEVELS + index] = index ? (255 << 24 | b << 16 | g << 8 | r) >>> 0 : 0;
		}));
	}

	// ---------- The place ----------
	const spot = (x, y) => (x >= 0 && y >= 0 && x < W && y < H ? y * W + x : -1);
	let layer = 0;  // How close something is that is being built
	const build = (x, y, color) => {
		const i = spot(x, y);
		if (i < 0) return;
		land[i] = color;
		if (land === bare) deep[i] = layer;
	};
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
		[buf, spare, base, whole, bare, scene, chart, dim] = Array.from({ length: 8 }, () => new Uint8Array(W * H));
		[deep, lifts, crests] = [W * H, W, W].map((many) => new Int16Array(many));
		land = bare;
		// The gem is the pole. Without pictures a drawn one stands in the margin.
		const image = tab.querySelector('img');
		const drawn = !image.offsetWidth || (image.complete && !image.naturalWidth) || document.body.classList.contains('ankimon-sprites-hidden');
		const gem = measure(drawn ? tab : image);
		pole = { drawn, x: floor(drawn ? max(3, gem.left - 6) : (gem.left + gem.right - 1) / 2), y: floor((gem.top + gem.bottom - 1) / 2), ring: 11, start: -PI / 2 };
		// A guest has another tab's name close on the left. The star beside the gem stays clear of it.
		const guest = section !== 'stable';
		if (guest) Object.assign(pole, drawn ? { x: round((measure(tab.previousElementSibling).right + gem.left) / 2), ring: 13, start: -0.5 } : { start: -PI / 2 - 0.18 });

		// For the end the box goes down to the bottom, and the bear sits behind the hills over it. In a narrow window
		// the village would be behind it there. Then it goes up to the tabs, and the bear sits below it.
		const frame = box.getBoundingClientRect();
		const top = frame.top - (Number.parseFloat(page.style.getPropertyValue('--polestar-drop')) || 0);
		const under = (top + frame.height) / size + (W < 300 ? 30 : 10);
		const [highest, lowest] = [max(10, tab.getBoundingClientRect().bottom + 12), max(top, height - 10 - frame.height)];
		const roof = (highest + frame.height) / size + 4;
		rises = under > lowest / size - 14 && under + 5 - roof > 100;
		landing = round(rises ? highest : lowest);
		drop = landing - round(top);
		shelf = rises ? H : landing / size;
		ground = round(rises ? min(under, H - 34) : max(shelf - 20, under));
		const seat = min(ground + 5, shelf + 3);
		const [unitsWide, unitsHigh] = [114, 109];  // His feet are behind the hills.
		let room = [W - pole.x - 18, seat - 8];
		let least = pole.x + 14;
		if (rises) [least, room] = [5, [W - 10, seat - roof]];
		else if (guest) {
			const name = measure(tab);
			[least, room] = [[name.right + 3, seat - 8], [pole.x + 8, seat - name.bottom - 4]].map(([from, tall]) => [from, [W - from - 3, tall]]).sort((one, two) => min(two[1][0] / unitsWide, two[1][1] / unitsHigh) - min(one[1][0] / unitsWide, one[1][1] / unitsHigh))[0];
		}
		const scale = min(room[0] / unitsWide, room[1] / unitsHigh);
		const [wide, high] = [ceil(unitsWide * scale), ceil((unitsHigh + 4) * scale)];
		bear = { scale, wide, high, seat: round(seat - high + 4 * scale), x: round(max(least, least + (W - 4 - least - wide) * 0.6)), y: round(seat - high + 4 * scale) };
		bear.moon = { x: round(bear.x + BROW[0] * scale), radius: max(5, round(8.5 * scale)), risen: max(6, round(11 * scale)) };  // It is larger while it is low.
		poses.clear();
		flight = null;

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
		dome = { x: round(W * (narrow ? 0.5 : 0.8)) };
		const bump = (x, middle, wide) => Math.exp(-(((x - middle) / wide) ** 2));
		const slope = (x) => ground + 17 - 4 * sin(x / 37 + 2) - 1.5 * sin(x / 13) - 11 * bump(x, dome.x, 38)
			+ (narrow ? 7 * bump(x, town, 50) : -8 * Math.exp(-(((x - W * 0.42) / W / 0.15) ** 4)) - 8 * bump(x, W * 0.13, 32) - 6 * bump(x, W * 0.915, 24));
		const near = (x) => round(slope(x));
		const ridge = (x) => round(ground + 2 - 6 * sin(x / 41 + 1) - 3 * sin(x / 17) - 1.5 * sin(x / 7));
		[rims, windows, chimneys, buildings, layer] = [[], [], [], [], 0];
		for (let x = 0; x < W; x += 1) {
			const [far, crest] = [ridge(x), near(x)];
			const lit = clamp((slope(x - 3) - slope(x + 3)) / 3 + 0.5);  // A slope that faces the gem
			rims.push([far * W + x, x], [crest * W + x, x]);
			crests[x] = crest;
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
			const awake = narrow ? index === 1 : [8, 11].includes(index);  // Two lights are left in the end.
			const cells = rows.flatMap((row, dy) => [...row].map((key, dx) => [dx, rows.length - 1 - dy, colors[key], dy]).filter(([, , color]) => color !== undefined));
			const building = { index, kind, x, foot, low: foot - 1, wide: rows[0].length, cells, awake, sails: kind === 'mill' };
			buildings.push(building);
			things.push({ x, right: x + rows[0].length, foot, building });
			rows.forEach((row, dy) => [...row.matchAll(/oo/g)].forEach(({ index: pane }) => {
				const lot = chance(index * 3 + pane);
				windows.push({ x: x + pane, y: foot - rows.length + dy, on: 3 + lot * 9, off: awake || lot > 0.7 ? 200 : 38 + lot * 75, bed: awake ? 2 : lot * 7 % 1, building });
			}));
			if (!narrow && [1, 8, 11].includes(index)) chimneys.push([x + rows[0].indexOf('c'), foot - rows.length - 1, building]);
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
		things.sort((one, two) => one.foot - two.foot);
		// The observatory's house. Its dome turns, so that is drawn each time.
		dome.y = near(dome.x) - 10;
		const walls = [];
		each(-DOME - 2, 0, DOME + 3, 14, (x, y) => {
			if (y > 1 && abs(x) > DOME - 1) return;
			const tone = 2.7 - 2.6 * abs(x / DOME + 0.42) ** 1.6 + (y < 1 ? 0.8 : y === 2 || y > 12 ? -1 : 0) + (dither(x, y) - 0.5) * 0.4;
			const door = y > 5 && abs(x - 1) < (y === 6 ? 2 : 3);
			walls.push([x + DOME + 2, 13 - y, door ? C.dark : C.steel + clamp(round(tone), 0, 3), y]);
		});
		observatory = { index: 20, x: dome.x - DOME - 2, foot: dome.y + 14, low: dome.y + 13, wide: DOME * 2 + 5, cells: walls };
		buildings.push(observatory);
		[[-12, 5], [-12, 6], [0, 4]].forEach(([x, y]) => windows.push({ x: dome.x + x, y: dome.y + y, on: 5, off: 200, bed: 0.3, building: observatory }));
		// The wave comes to one after the other. A single house stays up a while longer.
		buildings.forEach((building) => { building.starts = building === observatory ? 110 : building.kind === 'tall' ? 1750 : 130 + abs(building.x + building.wide / 2 - middle()) / SPEED + 90 * chance(building.index + 0.2); });

		// Once without the village and once with it
		whole.set(bare);
		[bare, whole].forEach((one) => {
			land = one;
			things.forEach((thing) => {
				layer = thing.foot;
				if (!thing.building) thing.draw();
				else if (land === whole) stand(thing.building);
			});
			layer = H;
			// Closer by and larger, in the corners
			if (!narrow) [[33, 21], [4, 50], [19, 35], [W - 30, 18], [W - 5, 44], [W - 18, 29]].forEach(([x, tall]) => pine(x, H + 2, tall));
		});
		stand(observatory);
		skyline = max(0, min(floor(whole.findIndex(Boolean) / W), dome.y - DOME - 8) - 24);
		shaken = 0;
	}
	function stand({ x, low, cells: all, sails }) {
		all.forEach(([dx, up, color]) => build(x + dx, low - up, color));
		if (sails) drawSails(x + 4.5, low - 14, 0.5, build);
	}

	// Dusk is warm over the hills and midnight is not. The last hour is warm again, until all are asleep.
	function drawSky() {
		const night = max(sin(clamp(shown / 100) * PI), late) + late * 0.5;
		each(0, 0, W, H, (x, y) => {
			const height = min(1, y / (ground + 4)) ** 1.7 * (9.6 - 3 * night);
			base[y * W + x] = chart[y * W + x] ? C.chart : C.sky + min(9, floor(height + dither(x, y)));
		});
	}

	// ---------- What moves ----------
	function drawStars(turned, dusk, tail, fade, past) {
		const quiet = past >= LEAVE;
		for (const [index, { cells, twin, bright, hue, radius, appears, beat }] of stars.entries()) {
			if (dusk < appears || (quiet && past < SHOW + 300 && past < (flight ||= planFlight()).flock[index].home)) continue;  // On its way to the bear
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
	function domeCells(open, turn, dab, alone) {
		each(-DOME, -DOME, DOME + 1, 0, (x, y) => {
			const half = sqrt(DOME * DOME - (y + 0.4) ** 2);
			if (abs(x) > half) return;
			const slit = abs(x - half * sin(turn)) / cos(turn);
			const seam = abs(((Math.asin(x / (half + 0.4)) - turn) / 0.55 % 1 + 1) % 1 - 0.5) < 0.05;
			const tone = -(x * 0.62 + y * 0.78) / DOME * 2.7 + 0.9 + dither(x, y) * 0.7 - (seam || y > -2 ? 1 : 0);  // Lit from the gem's side
			const color = open && y < -3 && slit < 4.6 * open + 1 ? (slit > 4.6 * open ? C.steel + 3 : y > -6 ? C.ember : C.dark) : C.steel + clamp(floor(tone), 0, 3);
			dab(x, y, color);
		});
		if (!alone) each(-2, 0, 3, 15 * open, (x, n) => {  // The telescope looks out of it.
			dab(round((DOME * 0.7 + n * 0.95) * sin(turn) + x), round(-DOME * 0.42 - n * 0.95), C.steel + (n > 13 || x < -1 ? 3 : x < 1 ? 2 : 1));
		});
	}
	function drawMoon(place, radius = bear.moon.risen) {
		const [x, y] = [round(place.x), round(place.y)];
		each(-radius, -radius, radius + 1, radius + 1, (dx, dy) => {
			const out = hypot(dx, dy) - radius;
			const inner = hypot(dx - radius * 0.31, dy - radius * 0.24) / radius - 0.87;
			if (out <= 0.3 && inner > 0) put(x + dx, y + dy, C.moon + (inner < 0.04 || (light && out > -0.8) ? 2 : inner < 0.13 + 0.1 * dither(dx, dy) ? 1 : 0));
		});
		if (y - radius < ground) rims.forEach(([rim, at]) => {  // It gives the hills a bright edge, less so when it is high up.
			const i = rim - lifts[at] * W;
			const near = 1 - abs(at - x) / radius / 3.4 - clamp((ground - y) / radius / 9, 0, 0.6);
			if (land[i] >= C.land && land[i] < C.land + 5 && near + dither(at, 0) * 0.3 > 0.2) buf[i] = near > 0.72 ? C.moon + 1 : near > 0.42 ? C.moon + 2 : C.land + 3;
		});
	}
	// ---------- The village falls down ----------
	// He comes down with all his weight. A wave runs through the hills, and what it reaches falls: roofs
	// break in the middle, towers tip over, walls become rubble. Times are milliseconds since then.
	const SPEED = 0.5;  // How far the wave runs in one of them
	const SETTLED = 2800;  // When nothing moves any more
	const FALL = 79;  // How long something falls for one cell. For four it is twice as long.
	// What stays in one piece: from and to which column and row, how far it tips over, and how far away it lands
	const BREAKS = {
		cottage: [[0, 6, 0, 5, 0.42, 0], [6, 12, 0, 5, -0.36, 1]],
		gable: [[0, 6, 0, 5, 0.3, -2], [6, 12, 0, 5, 0.75, 3]],
		long: [[0, 8, 0, 4, 0.3, 0], [8, 16, 0, 4, -0.34, 0]],
		tall: [[0, 10, 0, 7, 1.3, 9]],
		chapel: [[0, 7, 0, 10, -1.45, -9], [7, 11, 10, 14, 0.4, 0], [11, 15, 10, 14, -0.4, 1]],
		barn: [[0, 9, 0, 6, 0.28, -1], [9, 18, 0, 6, -0.42, 1]],
		mill: [[0, 10, 0, 4, -1.2, -11], [0, 10, 4, 11, -0.7, -4]],
	};
	const middle = () => bear.x + bear.wide * 0.47;
	// How far the ground is lifted. Where he sits it stays pressed down.
	function heave(x, q) {
		const far = abs(x - middle());
		const behind = q * SPEED - far;
		const hump = (from, long, high) => (behind > from && behind < from + long ? high * sin((behind - from) / long * PI) * exp(-far / 340) : 0);
		const seat = far / bear.wide / 0.37;
		const pressed = clamp(q / 70) * (seat < 1 ? -5 * sqrt(1 - seat * seat) : seat < 1.25 ? 2 * sin((seat - 1) * 4 * PI) : 0);
		return round(hump(0, 90, 11) + hump(110, 70, 4) + pressed);
	}

	// Where every cell of a building comes to rest: some of the wall stays up, and the rest makes a heap.
	function wreck({ index, kind, cells: all, wide }) {
		const pieces = (BREAKS[kind] || []).map(([left, right, top, bottom, tip, off]) => {
			const own = all.filter(([x, , , row]) => x >= left && x < right && row >= top && row < bottom);
			const [low, high] = [min, max].map((pick) => pick(...own.map(([, up]) => up)));
			const center = [(left + right - 1) / 2, (low + high) / 2];
			return { tip, off, middle: center, reach: ceil(hypot(right - left, high - low) / 2) + 1, picture: new Map(own.map(([x, up, color]) => [`${x} ${up}`, color])) };
		});
		const kept = new Set(pieces.flatMap((piece) => [...piece.picture.keys()]));
		const loose = all.filter(([x, up]) => !kept.has(`${x} ${up}`)).sort((a, b) => a[1] - b[1]);
		const tall = max(...loose.map(([, up]) => up)) + 1;
		const heap = {};
		const at = (x) => heap[x] || 0;
		const stump = (x) => min(kind ? 4 : 7, tall * (0.16 + 0.42 * chance(index * 9 + floor(x / 3))));
		const rubble = [];
		loose.forEach(([x, up, color], n) => {
			if (up < stump(x) && !(kind && color === C.dark)) {
				heap[x] = max(at(x), up + 1);
				return rubble.push({ x, up, color, toX: x, to: up, starts: 0, stays: true });
			}
			const lot = chance(index * 31 + n * 0.7);
			let to = x + round((x - wide / 2) * 0.22 + (lot - 0.5) * 5);
			const fate = chance(n * 1.3 + index);
			if (fate < (kind ? 0.3 : 0.5)) return rubble.push({ x, up, color, toX: to + (lot - 0.5) * 26, to: 0, starts: 20 + 120 * lot, lost: true, jump: n % 2 ? 0 : 4 + 34 * fate });
			for (let k = 0; k < 9; k += 1) {
				const side = at(to - 1) < at(to + 1) ? -1 : 1;
				if (at(to + side) >= at(to) - (lot > 0.5 ? 0 : 1)) break;
				to += side;
			}
			rubble.push({ x, up, color, toX: to, to: at(to), starts: 60 + 90 * lot });
			return void (heap[to] = at(to) + 1);
		});
		pieces.forEach((piece) => {
			// It lies on the highest rubble below it, and sinks in a little.
			const [[cx, cy], c, s] = [piece.middle, cos(piece.tip), sin(piece.tip)];
			piece.to = max(...[...piece.picture.keys()].map((key) => {
				const [right, over] = key.split(' ').map((value, n) => value - (n ? cy : cx));
				return at(round(cx + piece.off + right * c + over * s)) - (over * c - right * s);
			})) - 1.5;
		});
		return { pieces, rubble };
	}
	// Behind the trees that stand closer
	const place = (x, y, color, foot) => { const i = spot(round(x), round(y)); if (i >= 0 && deep[i] <= foot) land[i] = color; };
	function drawCell({ x: from, up, color, toX, to, starts, lost, jump = 1 }, x, low, foot, since) {
		const p = clamp((since - starts) / (FALL * (sqrt(max(1, up - to)) + (jump > 1 ? 1.4 * sqrt(jump) : 0))));
		if (lost && p === 1) return;  // It is dust.
		const [atX, atUp] = [x + from + (toX - from) * p, up + (to - up) * p * p + 4 * jump * p * (1 - p)];
		place(atX, low - atUp, color, foot);
		if (jump > 9 && p) [[1, 0], [0, 1], [1, 1]].forEach(([dx, dy]) => place(atX + dx, low - atUp + dy, color, foot));
	}
	function drawPiece({ tip, off, middle: [cx, cy], reach, picture: own, to }, x, foot, q) {
		const falls = FALL * sqrt(max(2, cy - to));
		const p = clamp(q / falls);
		const bounce = sin(part(q, falls, falls + 150) * PI) * 1.6;
		const [turn, up] = [tip * p ** 1.6, cy + (to - cy) * p * p + bounce];
		const [c, s] = [cos(turn), sin(turn)];
		each(-reach, -reach, reach + 1, reach + 1, (dx, dy) => {
			const [fromX, fromUp] = [round(cx + dx * c + dy * s), round(cy + dx * s - dy * c)];
			const color = own.get(`${fromX} ${fromUp}`);
			if (color && !(p === 1 && chance(fromX * 3.7 + fromUp * 1.9 + cx) < 0.1)) place(x + cx + off * p + dx, foot - up + dy, color, foot);
		});
	}
	function drawBuilding(building, q) {
		const { x, foot, wide, cells: all, starts, sails } = building;
		const since = q - starts;
		const low = foot - 1 - heave(x + wide / 2, q);
		building.fallen = since > 0;
		building.low = low;
		if (since <= 0) {  // It trembles before it falls.
			const loose = since > -160 && q > 0 ? (floor(since / 50) % 2 ? 1 : 0) : 0;
			all.forEach(([dx, up, color]) => place(x + dx + loose, low - up, color, foot));
			if (sails) drawSails(x + 4.5, low - 14, 0.5, (...cell) => place(...cell, foot));
			return;
		}
		const { pieces, rubble } = building.wreck ||= wreck(building);
		rubble.forEach((cell) => { if (cell.stays) place(x + cell.x, low - cell.up, cell.color, foot); });
		pieces.forEach((piece) => drawPiece(piece, x, low, since - 40));
		rubble.forEach((cell) => { if (!cell.stays) drawCell(cell, x, low, foot, since); });
		// The sails come off, and roll down the hill like a wheel.
		if (sails) {
			const falls = clamp(since / 280);
			const rolls = max(0, since - 230) * 0.085 * (1 + since / 2600);
			const at = x + 4.5 - rolls;
			if (at > -14) drawSails(at, low - 14 + 3 * falls * falls + rolls * 0.12 - abs(sin(max(0, since - 280) / 190)) * 2.4 * exp(-since / 900), 0.5 - rolls / 12, (...cell) => place(...cell, foot + 9));
		}
	}
	const drawSails = (x, y, turned, dab) => {
		for (let n = 2; n < 13; n += 1) [0, 1.57, 3.14, 4.71].forEach((quarter) => [0, 1, 2].forEach((wide) => {
			const turn = quarter + turned;
			if (!wide || (n > 4 && (wide > 1 || n % 3 === 0))) dab(round(x + cos(turn) * n - sin(turn) * wide), round(y + sin(turn) * n + cos(turn) * wide), C.steel + (wide ? 0 : 1));
		}));
	};

	// The dome of the observatory cracks, tips over and sinks into its walls. The telescope falls out of it.
	const TELESCOPE = ['................GBBBBBBG.', '.........GBBBBBBGssssssGl', '....GBBBBGssssssGssssssGl', 'ggggGssssGssssssGssssssGl', 'ggggGSSSSGSSSSSSGSSSSSSGl', '....GBBBBGSSSSSSGSSSSSSGl', '.........GBBBBBBGSSSSSSGl', '................GBBBBBBG.'];
	const SLIPS = 240;  // When it does
	function drawObservatory(q, [open, turn]) {
		const since = q - observatory.starts;
		const { foot } = observatory;
		drawBuilding(observatory, q);
		const top = dome.y - heave(dome.x, q);
		if (since <= 0) return void domeCells(open, turn, (x, y, color) => place(dome.x + x + (since > -120 && floor(since / 50) % 2 ? 1 : 0), top + y, color, foot));
		const [cracks, tips] = [part(since, 0, 200), part(since, SLIPS, SLIPS + 420)];
		const lean = 0.52 * tips ** 1.6 - 0.07 * sin(part(since, SLIPS + 420, SLIPS + 600) * PI);
		const [c, s] = [cos(lean), sin(lean)];
		const shell = new Map();
		domeCells(open, turn, (x, y, color) => shell.set(`${x} ${y}`, color), since > SLIPS);
		const shook = since < SLIPS ? floor(since / 50) % 2 : 0;
		each(-DOME - 8, -DOME - 16, DOME + 12, 14, (dx, dy) => {
			const [x, y] = [round(dx * c + dy * s), round(-dx * s + dy * c)];
			const color = shell.get(`${x} ${y}`);
			if (!color || (tips > 0.7 && hypot(x + 13, y + 14) < 5.5 + 2.5 * chance(x * 1.7 + y))) return;  // In the end a piece is missing.
			const crack = -y > DOME * (1 - cracks) && abs(x + 5 + y * 0.45 - (abs(y % 6) - 3)) < 0.8;
			place(dome.x + dx + 4 * tips + shook, top + dy + 7 * tips * tips, crack ? C.dark : color, foot);
		});
		// The heap lies before it.
		observatory.wreck.rubble.forEach((cell) => { if (!cell.stays || cell.up < 4) drawCell(cell, observatory.x, observatory.low, foot, cell.stays ? 1e4 : since); });
		if (since > SLIPS) drawTelescope(since - SLIPS);
	}
	function drawTelescope(since) {
		const free = (x) => ![-9, 0, 9].some((side) => dim[spot(x + side, crests[x] + 3)]);  // Not behind a word
		const toX = [46, 54, 38, 30].map((far) => min(W - 15, dome.x + far)).find(free) ?? min(W - 15, dome.x + 46);
		const toY = crests[toX] - lifts[toX] + 3;
		const [falls, hops, rolls] = [part(since, 0, 560), part(since, 560, 780), part(since, 780, 900)];
		const x = between(dome.x + 9, toX, falls * 0.8 + hops * 0.15 + rolls * 0.05);
		const y = falls < 1 ? between(dome.y - 15, toY, falls * falls) - sin(falls * PI) * 14 : toY - sin(hops * PI) * 6 - sin(rolls * PI) * 2;
		const turn = -1.17 + 1.41 * falls ** 1.3 + sin(hops * PI) * 0.4;
		const [c, s] = [cos(turn), sin(turn)];
		const colors = { B: C.steel, S: C.steel + 1, s: C.steel + 2, G: C.moon + 2, g: C.moon + 1, l: C.trail + 2 };
		each(-14, -14, 15, 15, (dx, dy) => {
			const key = TELESCOPE[round(dy * c - dx * s + 3.5)]?.[round(12 + dx * c + dy * s)];
			if (key && key !== '.') place(x + dx, y + dy, colors[key], H);
		});
	}

	// Dust rises where something has come down, spreads and thins out.
	function drawDust(x, foot, q, { count, wide, size: big, high, long = 800, behind }) {
		for (let n = 0; n < count; n += 1) {
			const lots = [0.1, 0.4, 0.7].map((shift) => chance(n * 1.7 + x * 0.31 + shift));
			const old = (q - lots[0] * 180) / (long * (0.6 + 0.4 * lots[1]));
			if (old <= 0 || old >= 1) continue;
			const side = (n + 0.5) / count * 2 - 1;
			const [cx, cy] = [round(x + side * wide * (0.45 + 0.75 * ease(old))), round(foot - high * lots[2] * ease(old))];
			const radius = big * (0.45 + 0.55 * lots[1]) * (0.5 + 0.7 * ease(old));
			each(floor(-radius), floor(-radius), ceil(radius) + 1, ceil(radius) + 1, (dx, dy) => {
				const i = spot(cx + dx, cy + dy);
				if (i < 0 || (behind && land[i]) || hypot(dx, dy) > radius || dither(cx + dx, cy + dy) < old * 1.5 - 0.5) return;
				buf[i] = C.dust + (dy < radius * -0.45 ? 2 : dy < radius * 0.35 ? 1 : 0);
			});
		}
	}
	function drawAllDust(q) {
		[-1, 1].forEach((side) => drawDust(middle() + side * bear.wide * 0.43, ground + 5, q, { count: 9, wide: bear.wide * 0.16, size: 9, high: 15, long: 700, behind: true }));  // It rises behind the hills.
		buildings.forEach(({ x, wide, low, starts, kind }) => drawDust(x + wide / 2, low + 2, q - starts - 330, kind ? { count: 4, wide: wide * 0.8, size: 3, high: 6, long: 600 } : { count: 9, wide: 36, size: 5, high: 10, long: 900 }));
	}

	// The hills, the trees and what is left of the houses
	function shakeLand(q, aim) {
		if (q === shaken) return;
		shaken = q;
		if (!q) {
			land = whole;
			lifts.fill(0);
			return buildings.forEach((building) => Object.assign(building, { fallen: false, low: building.foot - 1 }));
		}
		land = scene;
		for (let x = 0; x < W; x += 1) {
			const up = lifts[x] = heave(x, q);
			for (let y = skyline, i = y * W + x; y < H; y += 1, i += W) land[i] = y + up >= 0 ? bare[min(H - 1, y + up) * W + x] : 0;
		}
		buildings.forEach((building) => (building.kind ? drawBuilding(building, q) : drawObservatory(q, aim)));
	}

	// ---------- Drawing him: crisp pixels from curves ----------
	const paths = new Map();
	// A path of M, L, C and Z as lists of points
	function points(path) {
		if (paths.has(path)) return paths.get(path);
		const lines = [];
		path.match(/[MLCZ][^MLCZ]*/g).forEach((step) => {
			const line = lines[lines.length - 1];
			const n = (step.slice(1).match(/-?[\d.]+/g) || []).map(Number);
			if (step[0] === 'M') lines.push([n]);
			else if (step[0] === 'L') line.push(n);
			else if (step[0] === 'Z') line.closed = true;
			else {
				const [x, y] = line[line.length - 1];
				for (let k = 1; k <= 14; k += 1) {
					const [t, u] = [k / 14, 1 - k / 14];
					line.push([0, 1].map((side) => u * u * u * (side ? y : x) + 3 * u * u * t * n[side] + 3 * u * t * t * n[2 + side] + t * t * t * n[4 + side]));
				}
			}
		});
		paths.set(path, lines);
		return lines;
	}
	const oval = (x, y, wide, high) => { const [a, b] = [wide * 0.5523, high * 0.5523]; return `M${x - wide} ${y}C${x - wide} ${y - b} ${x - a} ${y - high} ${x} ${y - high}C${x + a} ${y - high} ${x + wide} ${y - b} ${x + wide} ${y}C${x + wide} ${y + b} ${x + a} ${y + high} ${x} ${y + high}C${x - a} ${y + high} ${x - wide} ${y + b} ${x - wide} ${y}Z`; };
	// A line that swells and thins as a shape of its own, with the sharp corners of a brush
	const strokes = new Map();
	function stroke(path, widths) {
		const key = `${path}${widths}`;
		if (strokes.has(key)) return strokes.get(key);
		const shape = points(path).map((line) => {
			const { closed } = line;
			const at = line.filter(([x, y], n) => !n || hypot(x - line[n - 1][0], y - line[n - 1][1]) > 0.05);
			if (closed && hypot(at[0][0] - at[at.length - 1][0], at[0][1] - at[at.length - 1][1]) < 0.05) at.pop();
			const count = at.length;
			const gone = [0];
			for (let n = 1; n <= count; n += 1) gone.push(gone[n - 1] + hypot(at[n % count][0] - at[n - 1][0], at[n % count][1] - at[n - 1][1]));
			const all = gone[closed ? count : count - 1];
			const way = (n) => {
				const [[x, y], [toX, toY]] = [at[(n + count) % count], at[(n + 1) % count]];
				const long = hypot(toX - x, toY - y) || 1;
				return [(toX - x) / long, (toY - y) / long];
			};
			const sides = [[], []];
			at.forEach(([x, y], n) => {
				const [from, to] = closed ? [way(n - 1), way(n)] : [way(max(0, n - 1)), way(min(count - 2, n))];
				const [dx, dy] = [from[0] + to[0], from[1] + to[1]];
				const long = hypot(dx, dy) || 1;
				const place = gone[n] / all * (widths.length - 1);
				const low = min(widths.length - 2, floor(place));
				const half = (widths[low] + (widths[low + 1] - widths[low]) * (place - low)) / 2 * min(1.7, 2 / max(0.2, long));
				sides.forEach((side, index) => { const off = (index ? -half : half) / long; side.push([x - dy * off, y + dx * off]); });
			});
			const ring = (corners) => `M${corners.map(([x, y]) => `${x.toFixed(2)} ${y.toFixed(2)}`).join('L')}Z`;
			const [left, right] = [sides[0], sides[1].reverse()];
			return closed ? ring(left) + ring(right) : ring([...left, ...right]);
		}).join('');
		strokes.set(key, shape);
		return shape;
	}
	let cells, parts, names, matrix;  // The picture being drawn, and which part of him each cell belongs to
	const within = (name) => names[name] ||= Object.keys(names).length + 1;
	// Draws turned, resized and moved around a point.
	function group([x, y], { turn = 0, size: [sx, sy] = [1, 1], move: [dx, dy] = [0, 0] }, run) {
		const before = matrix;
		const [a, b, c, d] = [cos(turn) * sx, sin(turn) * sx, -sin(turn) * sy, cos(turn) * sy];
		const [e, f] = [x + dx - a * x - c * y, y + dy - b * x - d * y];
		const [A, B, D, E, X, Y] = before;
		matrix = [A * a + D * b, B * a + E * b, A * c + D * d, B * c + E * d, A * e + D * f + X, B * e + E * f + Y];
		run();
		matrix = before;
	}
	// Fills a path. A 'part' can be painted on later by its name, with 'inside'.
	function fill(path, color, { part: name, inside } = {}) {
		const { wide, high } = bear;
		const [a, b, c, d, e, f] = matrix;
		const [tone, own] = [TONE[color], inside ? within(inside) : name ? within(name) : 255];
		const edges = [];
		let [top, bottom] = [Infinity, -Infinity];
		points(path).forEach((line) => {
			const at = line.map(([x, y]) => [a * x + c * y + e, b * x + d * y + f]);
			at.forEach(([x, y], n) => {
				const [toX, toY] = at[(n + 1) % at.length];
				[top, bottom] = [min(top, y), max(bottom, y)];
				if (y !== toY) edges.push([x, y, toX, toY]);
			});
		});
		for (let y = max(0, floor(top)); y <= min(high - 1, ceil(bottom)); y += 1) {
			const hits = [];
			for (const [x0, y0, x1, y1] of edges) if ((y0 <= y + 0.5) !== (y1 <= y + 0.5)) hits.push([x0 + (y + 0.5 - y0) / (y1 - y0) * (x1 - x0), y1 > y0 ? 1 : -1]);
			hits.sort((one, two) => one[0] - two[0]);
			let wind = 0;
			for (let n = 0; n < hits.length - 1; n += 1) {
				wind += hits[n][1];
				if (!wind) continue;
				const end = y * wide + min(wide, ceil(hits[n + 1][0] - 0.5));
				for (let i = y * wide + max(0, ceil(hits[n][0] - 0.5)); i < end; i += 1) {
					if (inside && parts[i] !== own) continue;
					cells[i] = tone;
					if (!inside) parts[i] = own;
				}
			}
		}
	}
	// Paints the side of a part that lies to the right and below, as wide as that.
	function shade(name, right, down, color) {
		const { wide, high, scale } = bear;
		const [own, dx, dy] = [within(name), round(right * scale), round(down * scale)];
		each(0, 0, wide, high, (x, y) => {
			if (parts[y * wide + x] !== own) return;
			const [toX, toY] = [x + dx, y + dy];
			if (toX < 0 || toY < 0 || toX >= wide || toY >= high || parts[toY * wide + toX] !== own) cells[y * wide + x] = TONE[color];
		});
	}
	const ink = (path, widths = [1.4, 2.6, 1.6, 2.8, 1.8, 2.8, 1.4]) => fill(stroke(path, widths), 'ink');

	// ---------- Teddiursa ----------
	const [HEAD, MUZZLE, EAR, INNER, BODY, TAIL, FOOT, PAD] = [  // Tousled on top, and cheeks that end in two shags of fur
		'M50 12C54 11 58 11 62 12C71 13 79 17 83 24C86 29 87 32 88 36C93 40 96 45 97 51C97 54 98 56 100 58C97 59 94 59 92 58C92 61 93 63 95 64C90 66 86 65 83 63C78 67 68 70 57 70C46 70 36 68 30 64C26 66 21 66 17 65C19 63 20 61 20 59C17 60 13 60 10 58C13 56 14 54 14 51C15 45 18 40 24 36C24 32 25 28 28 24C33 17 40 13 50 12Z',
		'M37 57C36 50 43 45 50 44C54 43 59 43 63 44C70 45 77 50 76 57C75 65 67 70 57 70C46 70 38 65 37 57Z',
		'M24 34C15 30 9 21 12 13C14 6 21 4 28 6C35 7 41 13 43 22Z',
		'M26 32C18 27 15 20 17 15C19 11 24 10 28 12C33 13 37 17 38 21C34 20 33 21 33 23C30 22 28 24 29 26C27 26 26 28 26 32Z',
		'M40 60C32 68 25 79 23 90C22 99 29 106 38 107L75 107C84 106 91 99 90 90C88 79 80 68 73 60Z',
		'M84 101C90 106 101 105 106 98C110 91 106 83 99 81C92 80 86 85 84 91Z',
		'M11 95C9 91 10 87 14 86C14 82 20 80 23 83C26 80 32 81 33 85C37 85 39 89 37 92C39 97 38 103 34 106C29 110 20 110 16 107C12 104 11 100 11 95Z',
		'M17 99C17 95 21 95 23 93C26 92 32 94 32 99C32 104 28 106 24 106C20 106 17 103 17 99Z',
	];
	// One paw on his tummy, and the other on his knee or in the air. They are open at the shoulder.
	const [RESTING, HANGING, WAVING, PALM] = [
		'M42 63C34 65 27 72 24 80C22 87 26 92 32 92C35 96 43 95 45 91C48 88 45 84 40 82C41 78 45 74 50 71',
		'M66 59C75 61 82 69 86 78C89 83 91 88 89 92C87 97 78 98 75 94C72 91 73 87 75 85C74 79 70 75 64 72',
		'M80 65C84 64 87 62.5 88 60C84 55 86 47 91 45C93 42 97 42 99 44C104 43 108 47 107 53C107 58 104 61 101 62C100 71 94 78 84 80L79 80',
		'M92 54C92 50 100 49 101 53C102 58 93 59 92 54Z',
	];
	// The shadow keeps to his right, away from the gem.
	const [DUSK, CHIN, SIDE] = ['M74 12C82 21 84 30 83 38C83 46 86 50 90 54L104 60L104 30L88 12Z', 'M22 68C44 68 68 67 80 60C86 56 89 52 92 46L106 48L106 78L20 78Z', 'M76 62C82 74 82 86 74 93C66 99 54 101 34 101L34 112L98 112L98 62Z'];
	const [BROW, NECK] = [[57.5, 27], [56, 68]];  // Where the moon goes, and what his head turns around
	const leans = ({ tilt = 0, nod = 0 }) => [tilt * 0.1, nod * 2.5];
	const mirrored = (run) => group([56.5, 0], { size: [-1, 1] }, run);

	function drawBear({ eyes = 'open', look: [lookX, lookY] = [0, 0], mouth = '', wave = 0, wag = 0, perk = 0, ...head }) {
		group([87, 95], { turn: wag * 0.22 }, () => {
			fill(TAIL, 'fur', { part: 'tail' });
			shade('tail', 2.5, 2.5, 'shade');
			ink(TAIL, [1.4, 2.6, 1.6, 2.4, 1.4]);
		});
		fill(BODY, 'fur', { part: 'body' });
		fill(SIDE, 'shade', { inside: 'body' });
		ink(BODY);
		const foot = (part, turn, right) => group([24, 96], { turn, move: [right, 0] }, () => {
			fill(FOOT, 'fur', { part });
			shade(part, 1.8, 1.8, 'shade');
			fill(PAD, 'pad', { inside: part });
			[[15.5, 90], [23, 87.5], [31, 89.5]].forEach(([x, y]) => fill(oval(x, y, 2.4, 2.1), 'pad', { inside: part }));
			ink(FOOT, [1.4, 1.6, 1.4, 2.6, 2.8, 1.4]);
		});
		foot('left foot', -0.12, 0);
		mirrored(() => foot('right foot', -0.16, 1.5));
		fill(RESTING, 'fur');
		ink(RESTING, [0.6, 1.4, 2.6, 1.6, 2.8, 1.6, 0.8]);
		if (!wave) {
			fill(HANGING, 'fur', { part: 'arm' });
			shade('arm', 2.5, 0, 'shade');
			ink(HANGING, [0.6, 1.6, 2.6, 1.6, 2.8, 1.6, 0.8]);
		}
		const raised = (run) => group([78, 78], { turn: (1 - wave) * 0.8 + (wave > 0.5 ? sin(wave * 40) * 0.06 : 0), size: [0.86 + wave * 0.14, 0.86 + wave * 0.14], move: [wave * 3 - 3, 0] }, run);
		if (wave) raised(() => fill('M64 74L74 67.4L80 65L86 63L86 79L64 81Z', 'fur'));  // His side has no outline where the arm begins. His chin is in front of it.
		const [turn, down] = leans(head);
		group([56, 66], { turn, move: [0, down] }, () => {
			const ear = (part, dark) => group([32, 26], { turn: perk * 0.14 }, () => {
				fill(EAR, 'fur', { part });
				if (dark) shade(part, 3, 2, 'shade');
				fill(INNER, 'inner', { inside: part });
				ink(EAR, [0.8, 2.6, 1.6, 2.4, 1]);
			});
			ear('left ear');
			mirrored(() => ear('right ear', true));
			fill(HEAD, 'fur', { part: 'head' });
			shade('head', -3, -3.4, 'light');
			[DUSK, CHIN].forEach((path) => fill(path, 'shade', { inside: 'head' }));
			const face = { move: [lookX * 1.1, lookY * 0.8 + down * 0.56] };
			group([0, 0], face, () => {
				fill(MUZZLE, 'oat', { part: 'muzzle' });
				shade('muzzle', 2.5, 2.5, 'oat2');
			});
			ink(HEAD, [1.2, 1.4, 2, 1.6, 2.4, 2, 1.4, 2.6, 1.4, 2.4, 2.8, 2.4, 1.4, 2.6, 1.4, 2, 2.4, 1.6, 1.2]);
			group([0, 0], face, () => {
				const up = mouth === 'oh' ? 29.5 : eyes === 'open' ? 32 : 33.5;
				[(run) => run(), mirrored].forEach((side) => side(() => {
					fill(`M35 ${up}C36 ${up - 4} 41 ${up - 6} 45 ${up - 4}C44 ${up} 39 ${up + 1} 35 ${up}Z`, 'brow');
					fill('M22 56C24 52 31 52 33 56C31 59 24 60 22 56Z', 'blush');
				}));
				[38.5, 73.5].forEach((x) => {  // Both at the same height, and as far from his nose
					if (eyes === 'happy') return ink(`M${x - 6} 48C${x - 4} 40 ${x + 4} 40 ${x + 6} 48`, [1, 3, 1]);
					if (eyes === 'shut') return ink(`M${x - 6} 44C${x - 3} 50 ${x + 3} 50 ${x + 6} 44`, [1, 2.8, 1]);
					const [ex, ey] = [x + lookX * 1.2, 44.5 + lookY];
					fill(`M${ex} ${ey - 7}C${ex + 4} ${ey - 7} ${ex + 5.4} ${ey - 3} ${ex + 5.2} ${ey + 1}C${ex + 5} ${ey + 5} ${ex + 3} ${ey + 6.6} ${ex} ${ey + 6.6}C${ex - 3} ${ey + 6.6} ${ex - 5} ${ey + 5} ${ex - 5.2} ${ey + 1}C${ex - 5.4} ${ey - 3} ${ex - 4} ${ey - 7} ${ex} ${ey - 7}Z`, 'eye');
					fill(oval(ex - 1.7, ey - 2.8, 2.1, 2.5), 'white');
					return fill(oval(ex + 2, ey + 3.2, 1.1, 1.1), 'white');
				});
				if (mouth === 'open') {
					fill('M48 56C53 58 59 58 64 56C64 63 60 67 56 67C52 67 48 63 48 56Z', 'deep', { part: 'mouth' });
					fill('M48 67C50 61 62 61 64 67L62 71L50 71Z', 'tongue', { inside: 'mouth' });
				}
				if (mouth === 'oh') fill(oval(56, 60.5, 3.4, 4.2), 'deep');
				else ink('M46 55C48 60 54 60 56 56C58 60 64 60 66 55', [0.8, 1.8, 1.4, 1.8, 0.8]);
				fill('M49.5 46C50 42.5 62 42.5 62.5 46C63.5 50 59 53.5 56 53.5C53 53.5 48.5 50 49.5 46Z', 'ink');
				fill('M51.5 46C52 44.5 56 44.3 57 45.3C56 47 53 47.4 51.5 46Z', 'white');
				ink('M56 52L56 56.5', [1.4, 1.4]);
			});
		});
		if (wave) raised(() => {
			if (wave > 0.7) fill('M78 66C83 65 87 63 89 58L93 54L82 60Z', 'ink');  // No sky shines through between his chin and his arm.
			fill(WAVING, 'fur', { part: 'arm' });
			fill(PALM, 'pad', { inside: 'arm' });
			[[91, 49.5], [95.5, 47], [100.5, 48.5]].forEach(([x, y]) => fill(oval(x, y, 1.4, 1.3), 'pad', { inside: 'arm' }));
			ink(WAVING.replace('L79 80', ''), [1.2, 1.8, 1.8, 2.8, 1.6, 2.8, 2.4, 2, 0.2]);
		});
	}
	// His picture in a pose. Drawing it takes a while, so the last ones are kept.
	function posed(pose) {
		const key = JSON.stringify(pose);
		if (!poses.has(key)) {
			if (poses.size > 24) poses.clear();
			[cells, parts] = [new Uint8Array(bear.wide * bear.high), new Uint8Array(bear.wide * bear.high)];
			[names, matrix] = [{}, [bear.scale, 0, 0, bear.scale, 0, 2 * bear.scale]];
			drawBear(pose);
			poses.set(key, cells);
		}
		return poses.get(key);
	}

	// ---------- The ending: every star flies into the bear ----------
	//  700 the first star leaves, and lights his nose   1100 all go at once, in rivers   2250 the sky is empty
	// 2330 the star beside the gem comes last, to his brow: he is the only light in the sky
	// 2440 he drops   2600 he is down, the ground shakes and the village falls   3900 he waves   4350 the last house falls
	// 4740 he ducks   4840 he shakes himself and loses the stars, his nose last   6070 all are home
	const [LEAVE, LAST, DROP, THUD, DUCK, SHAKE, DRY] = [700, 2330, 2440, 2600, 4740, 4840, 5460];
	const REACH = 64;  // How far the light of the first star spreads on him. The others reach half as far.
	const NOSE = [56, 57];
	const between = (from, to, part) => from + (to - from) * part;
	const part = (t, start, end) => clamp((t - start) / (end - start));
	const wave = (t, start, end) => sin(part(t, start, end) * PI);
	const ease = (value) => 1 - (1 - value) ** 3;
	const smooth = (value) => value * value * (3 - 2 * value);
	const steps = (value, count) => round(value * count) / count;  // Few poses, as each has to be drawn
	const bezier = ([a, b, c, d], t) => [0, 1].map((side) => (1 - t) ** 3 * a[side] + 3 * (1 - t) ** 2 * t * b[side] + 3 * (1 - t) * t * t * c[side] + t ** 3 * d[side]);
	const moonrise = (risen) => ({ x: bear.moon.x - 30 * (1 - risen), y: ground + bear.moon.risen * (1.3 - 1.9 * sin(risen * PI / 2)) });

	// Where every star flies to and when, and when each of his cells lights up and goes out again
	function planFlight() {
		const { x: left, y: top, wide, high, scale } = bear;
		const asleep = posed({ eyes: 'shut' });
		const nose = NOSE.map((side) => side * scale);
		const flock = stars.map((star, n) => {
			const cell = star.cells[star.cells.length - 1];
			const away = cell < 0;  // Out of the picture
			const beside = chance(n + 0.13) < 0.55;
			return { n, tint: C.trail + star.hue * 4, bright: star.bright, last: star.radius === pole.ring, x: !away ? cell % W : beside ? -20 - 60 * chance(n + 0.2) : W * chance(n + 0.4),
				y: !away ? floor(cell / W) : beside ? ground * chance(n + 0.6) : -14 - 30 * chance(n + 0.7), rank: (star.radius === pole.ring ? 9 : 0) + (away ? 0.4 : 0) + chance(n + 0.31) - star.bright * 0.2 };
		});
		// Places on him, spread evenly, from his nose outwards
		const places = [];
		for (let n = 0; places.length < flock.length && n < 30000; n += 1) {
			const [x, y] = [floor(chance(n * 1.7 + 0.5) * wide), floor(chance(n * 2.3 + 0.9) * high)];
			const apart = n < 8000 ? 9 : n < 20000 ? 5 : 0;
			const i = spot(left + x, top + y);
			if (asleep[y * wide + x] && i >= 0 && !land[i] && !(apart && places.some((other) => hypot(other[0] - x, other[1] - y) < apart))) places.push([x, y]);
		}
		const off = ([x, y]) => hypot(x - nose[0], y - nose[1]);
		places.sort((one, two) => off(one) - off(two)).unshift(nose.map(round));
		const widest = off(places[places.length - 1]) * 0.9;
		// The rivers, from every side of the sky
		const tall = min(high, ground - top);
		const rivers = [
			[[-30, ground * 0.1], [left * 0.42, ground * 0.02], [left * 0.4, ground * 0.86], [0.34, 0.42]],
			[[-30, ground * 0.92], [left * 0.36, ground * 1.02], [left * 0.62, ground * 0.86], [0.3, 0.62]],
			[[left * 0.35, -30], [left * 0.95, ground * 0.5], [left + wide * 0.1, -ground * 0.3], [0.6, 0.25]],
			[[W + 30, ground * 0.04], [W + 4, ground * 0.66], [left + wide * 1.12, ground * 0.05], [0.66, 0.42]],
			[[W + 30, ground * 0.92], [W - 10, ground], [left + wide * 1.1, ground * 0.6], [0.64, 0.62]],
		].map(([from, one, two, [x, y]]) => [from, one, two, [left + wide * x, top + tall * y]]);
		const [lit, gone] = [LAST - 40, DRY + 60].map((time) => new Float32Array(wide * high).fill(time));
		const ray = Float32Array.from({ length: (REACH + 1) ** 2 }, (_, i) => ((i % (REACH + 1)) ** 0.7 + floor(i / (REACH + 1)) ** 0.7) ** (1 / 0.7));  // The light spreads in the shape of a star.
		[...flock].sort((one, two) => one.rank - two.rank).forEach((star, k) => {
			star.early = k < 5;  // A few find him before the others.
			star.to = star.last ? BROW.map((side) => side * scale) : places[min(places.length - 1, k)];
			star.leaves = star.last ? LAST - 460 : LEAVE + (star.early ? [0, 190, 310, 390, 440][k] : 400 + 430 * (k / flock.length) ** 0.8);
			const nearest = rivers.map((river, w) => {
				const [far, at] = Array.from({ length: 21 }, (_, n) => { const [x, y] = bezier(river, n * 0.04); return [hypot(x - star.x, y - star.y), n * 0.04]; }).sort((one, two) => one[0] - two[0])[0];
				return [far + 30 * chance(k + w * 0.17), at, river];
			}).sort((one, two) => one[0] - two[0])[0];
			[star.from, star.river] = [min(0.85, nearest[1] + 0.08), nearest[2]];
			star.lane = [(chance(k + 0.77) - 0.5) * 16, (chance(k + 0.55) - 0.5) * 16];
			star.lands = star.last ? LAST : star.early ? star.leaves + 460 : min(LAST - 130 * chance(k + 0.4), star.leaves + 420 + 330 * (1 - star.from) + 60 * chance(k + 0.9));
			star.flies = star.last ? DRY - 40 : SHAKE + 30 + 500 * max(0, 1 - off(star.to) / widest) ** 0.75 + 40 * chance(k + 0.21);  // The outer ones go first.
			star.home = min(SHOW - 220, star.flies + 480 + 160 * chance(k + 0.37));
			if (star.last) return;
			const [reach, slow] = k ? [REACH / 2, 8] : [REACH, 12];
			const [cx, cy] = star.to.map(round);
			each(max(0, cx - reach), max(0, cy - reach), min(wide, cx + reach + 1), min(high, cy + reach + 1), (x, y) => {
				if (hypot(x - cx, y - cy) > reach) return;
				const [i, far] = [y * wide + x, ray[abs(y - cy) * (REACH + 1) + abs(x - cx)]];
				lit[i] = min(lit[i], min(LAST - 260, star.lands) + far * slow);
				gone[i] = min(gone[i], star.flies + far * 7);
			});
		});
		// The hills before him, with how near he is: they are in his light.
		const crest = [];
		for (let x = 0; x < W; x += 1) {
			const near = min(1, (1 - abs(x - left - wide / 2) / wide / 0.95) * 1.6);
			let y = max(0, floor(ground - 20));
			while (y < H && !land[y * W + x]) y += 1;
			if (near > 0 && y < H - 14) crest.push([x, y, near]);
		}
		return { flock, lit, gone, crest };
	}

	// To him: out of its place into the river, and out of that to its own place on him
	function inward({ x, y, to, from, river, lane, last, early }, along) {
		const s = clamp(along) ** 1.5;
		const [toX, toY] = [bear.x + to[0], bear.y + to[1]];
		if (last) return bezier([[x, y], [x + 20, y + 70], [between(x, toX, 0.6), toY - 30], [toX, toY]], s);  // Never over his face
		if (early) return bezier([[x, y], [x - 30, y - 40], [between(x, toX, 0.5), toY - 50], [toX, toY]], s);
		const [flowX, flowY] = bezier(river, between(from, 1, s));
		const [into, onto] = [smooth(min(1, s / 0.55)), smooth(max(0, (s - 0.72) / 0.28))];
		return [between(between(x, flowX + lane[0] * (1 - onto), into), toX, onto), between(between(y, flowY + lane[1] * (1 - onto), into), toY, onto)];
	}
	function homeward({ x, y, to }, along) {
		const [fromX, fromY] = [bear.x + to[0], bear.y + to[1]];
		const side = to[0] < bear.wide / 2 ? -1 : 1;
		return bezier([[fromX, fromY], [fromX + side * 70, fromY - 60], [between(fromX, x, 0.6) + side * 20, min(fromY, y) - 30], [x, y]], 1 - (1 - clamp(along)) ** 2.2);
	}
	function drawComet(star, way, along, long, warm) {
		let [x, y] = way(star, along);
		const head = [round(x), round(y)];
		for (let n = 1, run = 0; run < long && n < 60 && along - (n - 1) * 0.012 > 0; n += 1) {
			const [toX, toY] = way(star, along - n * 0.012);
			const far = hypot(toX - x, toY - y);
			const count = max(1, floor(far));
			for (let k = 0; k < count && run + k < long; k += 1) {
				const tone = 2 - floor((run + k) / long * 3);
				put(between(x, toX, k / count), between(y, toY, k / count), warm ? TONE[['ember', 'amber', 'gold'][tone]] : star.tint + tone);
			}
			run += far;
			[x, y] = [toX, toY];
		}
		cross(...head, warm ? TONE.gold : star.tint + 3, star.last ? 4 : star.bright > 1 || star.early ? 2 : 1);
	}
	function drawFlight(star, t) {
		const { x, y, tint, bright, last, leaves, lands, flies, home } = star;
		if (t < leaves) {  // It trembles before it goes.
			if (last) return drawStar(t > leaves - 200 ? 4 : 2);
			const loose = leaves - t < 130 ? round(sin(t / 16 + star.n)) : 0;
			if (bright) return cross(x + loose, y, tint + (bright > 1 || loose ? 3 : 1), bright, tint + 1);
			return put(x + loose, y, tint + (loose ? 3 : 1));
		}
		if (t < lands) {
			const along = part(t, leaves, lands);
			return drawComet(star, inward, along, last ? 70 : star.early ? 45 : 16 + 34 * along, along > 0.7);
		}
		if (t >= flies && t < home) {
			const along = part(t, flies, home);
			return drawComet(star, homeward, along, 26 * (1 - along) + 4, along < 0.35);
		}
		if (t >= home && t < home + 200 && bright) cross(x, y, tint + 3, bright, tint + 1);
		else if (t >= home && t < home + 360) put(x, y, tint + (t < home + 180 ? 2 : 1));  // A small one fades to its own light.
	}

	// The sky gets darker as it empties, and light again as they come home. He shines, in three hard steps.
	function drawGlow(t) {
		const empty = smooth(part(t, 1100, 2200)) * (1 - smooth(part(t, SHAKE + 230, SHAKE + 1180)));
		if (empty) each(0, 0, W, min(H, ground + 12), (x, y) => {
			const tone = buf[y * W + x] - C.sky;
			if (tone > 0 && tone < 10) buf[y * W + x] -= min(tone, floor(empty * 4 + dither(x + 1, y + 2)));
		});
		const shining = ease(part(t, LAST, LAST + 400)) * (1 - part(t, SHAKE + 120, DRY + 80) ** 2);
		if (!shining) return;
		const [x, y] = [bear.x + bear.wide / 2, bear.y + bear.high * 0.45];
		[[0.94, 'halo3'], [0.74, 'halo2'], [0.56, 'halo1']].forEach(([share, name]) => {
			const radius = share * max(bear.wide, bear.high) * shining;
			for (let row = max(0, ceil(y - radius)); row < min(H, ground + 12, y + radius); row += 1) {
				const half = sqrt(radius * radius - (row - y) ** 2);
				for (let i = row * W + max(0, ceil(x - half)), end = row * W + min(W, floor(x + half)); i < end; i += 1) dot(i, TONE[name]);
			}
		});
		flight.crest.forEach(([at, top, near]) => {
			for (let deep = 0; deep < near * 12 * shining; deep += 1) {
				const i = (top - lifts[at] + deep) * W + at;
				if (land[i] >= C.land && land[i] < C.land + 5 && deep + dither(at, top + deep) * 4 < near * 12 * shining) buf[i] = TONE[deep < near * 3 - dither(at, 1) ? 'hill1' : 'hill2'];
			}
		});
	}

	// Returns how far the gem shines.
	function drawEnding(t) {
		// He hangs over the hills until he is whole. Then he comes down, and sits a little deeper than he should.
		bear.y = bear.seat + (t < DROP ? -12 : round(-12 + 15 * part(t, DROP, THUD) ** 2));
		if (t > SHOW + 400) {
			drawStar(2);
			return 0;
		}
		flight ||= planFlight();
		const { flock, lit, gone } = flight;
		const last = flock.find((star) => star.last);
		drawGlow(t);
		if (t >= LEAVE) flock.forEach((star) => { if (!star.last) drawFlight(star, t); });

		// He sleeps until he is down. He looks at what he has done, on both sides, and waves as if nothing had happened.
		// The last house falls anyway. Then he ducks and shakes himself.
		const shaking = t >= SHAKE;
		const turn = (t - SHAKE) / 215 * 2 * PI;
		const pose = { eyes: t < THUD || t >= DUCK ? 'shut' : 'open', perk: steps(wave(t, THUD, THUD + 450) + wave(t, 4380, DUCK), 2) };
		if ((t > THUD && t < 3850) || (t > 4400 && t < DUCK)) pose.mouth = 'oh';
		if (t > 2800 && t < 3850) pose.look = [t < 3400 ? 1.7 : -1.7, 1.7];
		if (t > 4420 && t < DUCK) pose.look = [-1.7, 1.7];
		if (t > 3900 && t < 4400) Object.assign(pose, { eyes: 'happy', mouth: 'open', wave: steps(part(t, 3880, 4000) * (1 - part(t, 4280, 4400)) * (0.8 + 0.2 * sin(t / 55)), 5), wag: steps(sin(t / 90), 2) });
		if (shaking) pose.tilt = steps(-sin(turn) * wave(t, SHAKE - 120, DRY + 160), 2);
		else if (t >= DUCK) pose.nod = steps(part(t, DUCK, SHAKE - 30), 2);
		const sway = (y) => (shaking ? round(sin(turn - (1 - y / bear.high) * 0.9) * 4.5 * bear.scale * (1 - y / bear.high * 0.85) * wave(t, SHAKE - 100, DRY + 200)) : 0);
		// He is stretched while he drops, and flat for a moment when he is down.
		const flat = t < THUD ? -0.05 * part(t, DROP, DROP + 80) : 0.13 * exp((THUD - t) / 130) * cos((t - THUD) / 52);
		const [across, along] = [1 + flat * 0.7, 1 - flat];
		const [toX, toY] = [bear.x + BROW[0] * bear.scale, bear.y + bear.high - (bear.high - BROW[1] * bear.scale) * along];
		if (t > LEAVE + 300 && t < DRY + 200) {
			const shape = posed(pose);
			const glint = (t - LAST) * 0.9;  // The light of the last star runs over him.
			each(-12, -12, bear.wide + 12, bear.high, (x, y) => {
				const [ownX, ownY] = [floor((x + 0.5 - bear.wide / 2) / across + bear.wide / 2), floor((y + 0.5 - bear.high) / along + bear.high)];
				if (ownX < 0 || ownY < 0 || ownX >= bear.wide) return;
				const i = ownY * bear.wide + ownX;
				const [since, left] = [t - lit[i], gone[i] - t];
				if (!shape[i] || since < 0 || left < 0) return;
				const soft = since + dither(x, y) * 16;
				let color = soft < 30 ? TONE.spark : soft < 55 || left < 24 ? TONE.gold : soft < 85 || left < 50 ? TONE.amber : shape[i];
				const band = glint > 0 && glint < 460 ? glint - hypot(bear.x + x - toX, bear.y + y - toY) + dither(x, y) * 3 : 0;
				if (band > 0 && band < 20) color = band > 6 && band < 16 ? TONE.spark : TONE.gold;
				put(bear.x + x + sway(y), bear.y + y, color);
			});
		}

		// The moon climbs to his brow, and stays on it however he moves. When he is gone, it sets.
		const [from, down] = [moonrise(1), moonrise(0)];
		const [up, sets] = [ease(part(t, 250, 1000)), part(t, DRY + 20, DRY + 480) ** 2];
		const [lean, nod] = t > LAST && t < DRY + 100 ? leans(pose) : leans({});
		const [dx, dy] = NECK.map((side, n) => BROW[n] - side);
		const [right, low] = [dx * (cos(lean) - 1) - dy * sin(lean), dx * sin(lean) + dy * (cos(lean) - 1) + nod];
		if (sets < 1) drawMoon({ x: between(from.x, toX, up) + right * bear.scale + sway(toY - bear.y), y: between(between(from.y, toY, up) + low * bear.scale, down.y, sets) }, round(between(bear.moon.risen, bear.moon.radius, up)));
		// The star beside the gem comes last, and is the last one home. The gem greets it both times.
		if (t >= LEAVE) drawFlight(last, t);
		if (t >= LAST && t < LAST + 260) cross(toX, toY, TONE.gold, round(bear.scale * 9 * (1 - part(t, LAST, LAST + 260)) + 2), TONE.amber);
		if (t >= last.home) drawStar(t < last.home + 160 ? 3 : 2);
		return round(4 * wave(t, LAST - 60, LAST + 300) + 3 * wave(t, last.home, last.home + 300));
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
	function drawSmoke() {  // It leaves a chimney in puffs, which grow, drift and fade. In the end only one stove is still warm, or a fire beside what was a house.
		chimneys.forEach(([left, over, { x: at, foot, low, fallen, awake }], lane) => {
			if (fallen && !awake) return;
			const [x, y] = fallen ? [at - 3, low - 3] : [left, over + low - foot + 1];
			for (let n = 0; n < 9; n += 1) {
				const rise = (n + lane * 0.4 + ticks / 24) % 9 / 9;
				if (lane !== 1 && rise < late * 1.2) continue;
				const puff = [round(x + rise * 6 + 1.6 * sin(rise * 6 + lane * 2)), round(y + 1 - rise * 15)];
				each(-1, -1, 3, 3, (dx, dy) => { if (hypot(dx - 0.4, dy - 0.4) < 0.7 + rise * 1.3 && dither(puff[0] + dx, puff[1] + dy) > rise * 1.2 - 0.25) buf[spot(puff[0] + dx, puff[1] + dy)] = C.cloud + (rise < 0.3 ? 3 : rise < 0.65 ? 2 : 1); });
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
	const putOver = (x, y, color) => { const i = spot(x, y); if (i >= 0) buf[i] = color; };  // Before the hills
	function shift(right, down) {
		if (!right && !down) return;
		for (let y = 0; y < H; y += 1) {
			const from = clamp(y - down, 0, H - 1) * W;
			spare.set(buf.subarray(from + max(0, -right), from + W - max(0, right)), y * W + max(0, right));
			for (let x = 0; x < abs(right); x += 1) {  // The edge is a mirror, as there is nothing behind it.
				const [to, own] = right > 0 ? [x, right - x] : [W - 1 - x, W - 1 + right + x];
				spare[y * W + to] = buf[from + own];
			}
		}
		[buf, spare] = [spare, buf];
	}
	function draw() {
		if (!stars) return;
		const past = began === null ? Infinity : performance.now() - began;
		const during = (start, end) => (stays && !turning ? clamp((past - start) / (end - start)) : 0);
		const [showing, failing] = [stays && !turning && phase === 'done', stays && phase === 'failed'];
		if (phase !== 'installing' && !stays) {  // Before it, and when the page was built again: one star beside the gem
			buf.fill(0);
			fell = 0;
			if (phase === 'failed') drawCloud(pole.x - 5);
			else drawStar(phase === 'done' ? 2 : 1, phase === 'done' ? 1 : 0);
			drawGem();
			return paint(backdrop, 2);
		}
		const falling = !still() && (showing ? clamp(past - THUD, 0, SETTLED) : fell * (failing ? 1 - during(0, 900) : clamp(1 - shown / 12))) || 0;  // For the next install all is built again.
		if (showing || !falling) fell = falling;
		const aim = [clamp((shown - 13) / 5) * (1 - (failing ? during(0, 700) : during(SHOW - 100, SHOW + 700))), (shown / 100 - 0.6) * (failing ? 1 - during(300, 1300) : 1)];
		shakeLand(falling, aim);
		buf.set(base);
		for (let i = skyline * W; i < W * H; i += 1) if (land[i]) buf[i] = land[i];
		// The sky stops with a jolt. Then every trail runs back into its star.
		const jolt = showing ? sin(during(0, 260) * 3 * PI) * (1 - during(0, 260)) * 0.012 : 0;
		const tail = showing ? (radius) => during(230 + radius * 0.3, 530 + radius * 0.3) ** 3 : () => 0;
		drawStars(shown / 100 * TURN + jolt, clamp(shown / 11), tail, failing ? floor(during(200, 1300) * 3) : 0, showing ? past : 0);
		const rays = showing ? drawEnding(past) : 0;
		if (!showing) {
			drawVisitors();
			if (shown > 74) drawMoon(moonrise(clamp((shown - 74) / 26) * (1 - during(0, 900))));
			if (failing || again) drawClouds(failing ? during(0, 1400) : 1 - shown / 12);  // For another try they part.
			if (failing && past > 1600) drawCloud(pole.x - 5 - round(9 * (1 - during(1600, 2300))));
		}
		const [evening, dark] = failing ? [900, 1700] : [SHOW - 300, 2200];
		windows.forEach(({ x, y: high, on, off, bed, building }) => {
			const y = high + building.low - building.foot + 1;
			if (!building.fallen && shown > on && shown < off && during(evening, evening + dark) <= bed && !dim[y * W + x - 2] && !dim[y * W + x + 3]) buf.fill(C.lamp, y * W + x, y * W + x + 2);
		});
		buildings.forEach(({ x, low, starts, awake }) => {  // Whoever is still awake sits by a fire.
			if (awake && falling > starts + 900) stamp(ticks % 4 > 1 ? ['.f.', 'ff.', 'eee'] : ['.f.', '.ff', 'eee'], x - 4, low - 2, { f: C.lamp, e: C.ember }, putOver);
		});
		drawSmoke();
		if (!falling) domeCells(...aim, (x, y, color) => putOver(dome.x + x, dome.y + y, color));
		else if (showing) drawAllDust(falling);
		// The ground trembles while the stars come, and shakes when he is down.
		if (showing && past > 1500 && past < THUD + 1400) {
			const hard = past < THUD ? (ticks % 3 ? 0 : part(past, 1300, DROP)) : 7 * exp((THUD - past) / 260);
			shift(round(hard * (ticks % 2 ? 0.8 : -0.8)), round(hard * cos((past - THUD) / 60)));
		}
		drawGem(rays);
		// The page comes back in front of the same night that covered it.
		const covers = showing && past < SHOW;
		if (!covers || past < 400 || past > SHOW - 500) paint(backdrop, (stays && !turning) || again ? 1 : clamp(shown / 9));
		if (covers) paint(curtain, during(40, 380) - during(SHOW - 410, SHOW - 20), past > SHOW - 500);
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
	function warmUp(part) {
		const next = floor(clamp(part) * 4) / 4;
		if (next === warm) return;
		warm = next;
		mixColors();
	}
	function tick() {
		ticks += 1;
		const past = performance.now() - began;
		if (phase === 'installing' || turning) {
			const before = shown;
			// Without news the sky still creeps on a little, so that it never stands quite still. A download
			// often can't say how far it is. Then the sky turns by itself, up to where the next news comes.
			const ahead = max(target ? (min(target + 3, 100) - shown) * 0.004 : (45 - shown) * 0.008, shown < 95 ? 0.04 : 0);
			shown = min(100, shown + (turning ? 2.2 : max(clamp((target - shown) * 0.13, 0, 1.5), ahead)));
			if (again) age(1 - shown / 12);
			if (floor(shown / 6) !== floor(before / 6)) drawSky();
			if (turning && shown === 100) [turning, began] = [false, performance.now()];
		} else {
			if (phase === 'done') {
				stepAside(past);
				warmUp((past - LAST) / 200 - max(0, past - SHAKE) / 150);
			}
			if (past > (phase === 'done' ? REST : FAIL)) settle();
			age(began === null ? 1 : (past - (phase === 'done' ? SHOW - 400 : 500)) / 2000);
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
		const [fall, bounce, back] = [[340, 620], [620, 790], [SHOW - 680, SHOW - 400]].map(([start, end]) => clamp((past - start) / (end - start)));
		const focus = page.querySelector(rises ? '.side :focus-visible' : '.group :focus-visible')?.closest(rises ? '.side' : '.px-row').getBoundingClientRect();
		const taken = focus && focus.bottom > landing ? 1 : 0;
		stay = clamp(stay + (taken || -1) * 0.34);
		page.dataset.polestar = 'show';
		const hop = past > THUD ? 15 * exp((THUD - past) / 200) * abs(sin((past - THUD) / 75)) : 0;  // It jumps when he comes down.
		page.style.setProperty('--polestar-drop', `${round((drop * fall ** 2 - (rises ? -1 : 1) * (8 * sin(bounce * PI) + hop)) * (1 - back) ** 2 * (1 - stay))}px`);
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
			[stays, turning, fell, warm] = [false, false, 0, 0];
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
		turning = stays && phase === 'done' && !still();
		late = Number(still() ? stays : again && phase === 'installing');
		if (phase === 'installing') {
			[began, stay] = [null, 0];
			page.style.removeProperty('--polestar-drop');
			page.dataset.polestar = 'night';
			shown = still() ? target - target % 12 : was ? 0 : target;  // The player may come back in the middle.
			if (!still()) timer ||= setInterval(tick, 50);
		} else if (stays && !still()) {
			began = turning ? null : performance.now();
			timer ||= setInterval(tick, 50);
		} else {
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
	window.updateAnimations['stable-teddiursa'] = (state) => {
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
