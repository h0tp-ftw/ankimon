// Stable: a sand garden. The floor of the whole window fills with sand, the panels are its stones, and
// Sandslash rakes it lane by lane as far as the install is, walking backwards, until it stands on the
// last bare patch, in the corner under the sidebar. How it gets off that without a footprint is the
// ending, and then it gets dark and it sleeps there, beside the finished garden.
(() => {
	'use strict';
	const CELL = 2, LANE = 8;  // Pixels of the window in one square, and squares in one groove
	const TICK = 45;  // Milliseconds from one picture to the next
	// Parts of everybody: rows of letters from INKS, where a number repeats the letter before it.
	const PARTS = {
		head: '_13kk _8k_3kBbk_3k _7kBk__kBbk__kbk _7kBbk_kBbk_kbbk _3k_3kBbbkBb3kb3k_3k _3kk__kkbbkBb3kbbkk__kk _3kyk3ykbkbyYbkbkYk3Yk kk_ky6kybyYbYky5Yk_kk kBkky19Ykkbk kBBky19YkBbk _kBby19Ybbk __kbywk4y7Yk4wYbk '
			+ '__kkwwkweky7Ykewkwwkk kkBkwwkeekwy6wkeekwwkbkk kBBbkw6y6w6kbBbk _kBbdkcw5y4w5skdbbk __kbbdkkcw3k4w3skkdbbk _3k3__k3ccsscsk3__k3 _11k6', shut: '_w5y8w5 wwkwwky8kwwkww w3kkwwy6wwkkw3',
		gaze: 'k4y7k4wy4 kweky7kwekw3yy keekwy5wkeekw5 _w4y6w8 __cwwy4w8c _4ck4w6c',
		body: '_4k3ykksc6skkYk3 _k3y4kc9sky3Yk3 kBkky3kc11skyyYkkbk _kBky3kc11skyyYkbk __kkYykc13skyYkk _kBk4c13sk4bk _kbkwkwkkc9skkwkwkbk __kkwkwkwkc7skwkwkwkk _3kwkwkwkkscsscskkwkwkwk _4k_k3YYk6YYk3_k _5kwYwYk_6kYwYwk '
			+ '_5k7_4k7', sit: '_4k3ykksc6skkYk3 _k3y4kc9sky3Yk3 kBkky3kc11skyyYkkbk _kBky3kc11skyyYkbk __kkYyk3c9sk3yYkk _k5y3kc7skyyYk5 _kwkwky4kscsscsky3Ykwkwk kwkwkkwYwYk8YwYwkkwkwk _k_k_kwYwYk_6kYwYwk_k_k _6k4_8k4',
		chin: '_3k4 __kwkwk _kwkwkk _kw3kk _kky3k __ky3k __kYYkk',
		back: '_14kk _9k_3kBBk_3k _8kBk__kBBk__kBk _8kBbk_kBBk_kBbk _4k_3kBbbkBbbBkBbbk__k _4kk__kkbbkBbbBkbbkk_kk _4kykkBkbbkBbbBkbbkBkyk _kk_kykBBbkbkBbbBkbkBBbkk_kk _kBk4BbbkdkBb3kdkBbbk3Bk _kBBk3Bb3kkdbbdkkBb3kkBBk '
			+ '__kBbk3bbdkBkddkBkbbdkkBbk kk_kbbkBkddkBBkkBbbkdkBkbbk wwk3dkBBkkBBbkkBbbkkBBkdk3 wkwk4BbbkBbbkkb3kBbbkkBBk kwwyk3b3kkbdBkbdkkb3kBBbk _ky3k3bdkBkkBBkkBkbdkBbbk __kyykBBk3BBkBbkBbbk3Bbkk '
			+ '_3kkBBbbkkBbbkkBb3kBk4yk _4kBb3dkbbdkkb3dkBBkkyyk _4kkbbdk3dkBBkddkBBbbkyyk _3k__k4BBkkBbk5bbdkkww _6ky3kBb5dkyyk4wkw _5ky3Ykkb4dky3Yk_kwkw _5kwYwYYk7wYwYk__k_k _5k7YYyyk7 _12kYyk _13kk',
		torso: '_9kk_3k _7kkBBk_kBk_3k _3k3__kBBbkkBbk_kBk _3kBBk4BbbkBbbkkBbkk_3k _4kBBbbkkbbkkb3kkbkyk_kyk _kk__kkBbbkkbbkkbbkky3kkyyk _kBk5b3kkbdk4y8k _kB3bk4bbk5y11k __kkBb3kBk3BBkky11k _k5bbkB3kkBbky4k4y3kk '
			+ 'kB4k5Bbbkbbkyw3kweky3kk _kkBBb3kBkkbbkdkcw3keekwwykk _3k3bbkBBk7cw9kk _k9BBbkBBk3cw6k3 kB5bkBkkbbkkBbk4c4kk _kkBBbbkBBbk7yyk5 _3k6BbbkBkky4Yk _k3B3bk3bkky6kck kB4b4k4y7kcck _k10y8Ykcck _5kky11Ykccsk '
			+ 'k5y5YYy4Y3kccsk ky5Y3kkY7kkscsk _k8__kY7k4 _11kY6k', wink: 'w5 wkwwk wwkkw', arm1: '__k3 _ky3k _ky4kk _kYy5kk __kYYy5kk _3kkYYyykwwk _5k4wwkk _6kwkw3k _6kwwkkwk _7kwwkk _8kkwk',
		arm2: '__k3 _ky3k _ky4k _kYy3k _kYy4k __kYy3k _3kYykwk _3kwkwwk _3kwkwkw _3kwkwkw _4k_k_k', point: '_16kk __k11_kkwk _ky10kkwwkk _ky10kw4k _kYy3Y5k5 __k11wwk _13k3', feet1: '_kY3k _kY4k3 _kY3wYwk _k8',
		feet2: '__kYYk __kY3k3 _3kYwYwYk _3k7',
		claw: '__kk_5kk_5kk _kwwk_3kwwk_3kwwk _kwwck__kwwck__kwwck _kwwcsk_kwwcsk_kwwcsk __kwwsk__kwwsk__kwwsk __kwwcsk_kwwcsk_kwwcsk _3kwwskk_kwwsk__kwwsk _3kwwcsk_kwwcsk_kwwsk _3kwwcsk3wwcsk3wwsk _3ky3Ykky4YkkyyYk '
			+ '_3ky4Yky5YkyyYk _4ky13YYk _4ky13YYk _5ky11YYk _6ky9YYk _7ky7YYk _7ky7YYk _7ky7YYk _7ky7YYk _7ky7YYk',
		hook: '_9k10 _6k3y10k3 _4kky16kk _3ky20k __ky4Yky5Yky8Yk _kwwyyYkkwwyyYkkwwyyYy3YYk _kwwcsYkkwwcsYkkwwcsYy3YYk kwwcsk3wwcsk3wwcskkYy3YYk kwwsk__kwwsk__kwwsk_kYy3YYk kwwsk__kwwsk__kwwsk_kYy3YYk '
			+ 'kwwsk__kwwsk__kwwsk_kYy3YYk kwwcsk_kwwcsk_kwwcskkYy3YYk _kwwsk__kwwsk__kwwskkYy3YYk _kwwck__kwwck__kwwckkYy3YYk __kwwk_3kwwk_3kwwkkYy3YYk _3kk_5kk_5kk_kYy3YYk _20kYy3YYk _20kYy3YYk _20kYy3YYk _20kYy3YYk',
		leaf1: '_12nn _3n7_nn _nnL6lnn nL6nnlln nL3n3l4n nLnnl6n nnl7nn _n8', leaf2: 'nn _nn_n7 __nnL6lnn __nLnnL5lln __nl3n3LLlln _3nl6nnln _3nnl7nn _5n8', leaf3: '_12nn __n11 nnL7lln _n10',
		sandile: '_3k4 __kt3k6 _ktk4t4k4 _ktkwekkt3kwekk kktkeekt4keektkk ktktkkt5k4t3k kt14k4 kkT10k3T3k _k17', pebble: '_5k5 _3kkRRgRRkk __kRg3R4rk _kRggR4rRRrk _kRgR7rrk kR4rR5rrk kR7rRr3k krrR6r4k _kkr8kk _3k8',
		dwebble: '_5k5 _3kkRRgRRkk __kRg3R4rk _kRggR4rRRrk k3gk3R4rrk kwekwekrR3rrk k3ok3oRRr3k ko7kr4k kOoOo3kOkrrkk kokkokOkokkOk _k__kk_kk_kk',
		rakeup: '_6k _5kuk _5kUk _5kuk _5kuk _5kUk _5kuk _5kuk _5kUk _5kuk _5kuk _5kUk _5kuk _4kkukk _3kukukuk __kuk_k_kuk _k11 kuUuUuUuUuUuk k13 kuk_kuk_kuk kUk_kUk_kUk _k_3k_3k',
		rakeside: '_k kuk kUuk _kUuk __kuUk _3kUuk _4kUuk _5kuUk _6kUuk _7kUuk _8kuUk _9kUuk__kk _10kUuk_kuk _11kuUkkuk _12kUukuk _13kUkukk _12k4ukuk _12ku4kuk _12k5ukk _15kukk _16k',
		heap: '_8aa _6aaq4 _4aaqqiq3iq_6q _a_aqqiqqiq3iqi_a__qi', mound: '_6f6 _4ffh6ff __ffh4ih5ii _fh3ih3iihhi3jj fhhih3iihhiijiij3 fhihhihi3hiijjijjmm _m17',
	};
	// A pose is made of parts, each with its place. A fourth number is the width to mirror it in.
	const FRONT = [['body', 0, 17], ['head', 0, 0]], SIDE = [['torso', 0, 0], ['feet1', 11, 23]], SIT = [['sit', 0, 17], ['head', 0, 0]], NAP = ['shut', 4, 11];
	const POSES = {
		front: FRONT, shut: [...FRONT, NAP], left: [...FRONT, ['gaze', 4, 11]], right: [...FRONT, ['gaze', 4, 11, 20]],
		think: [...FRONT, ['gaze', 4, 11, 20], ['chin', 16, 17]], bow: [['body', 0, 17], ['head', 0, 5], ['shut', 4, 16]],
		side: [...SIDE, ['arm1', 15, 14]], side2: [['torso', 0, 0], ['feet2', 9, 23], ['arm2', 15, 14]],
		point: [...SIDE, ['point', 15, 14]], squint: [...SIDE, ['wink', 20, 9], ['point', 15, 14]],
		sit: SIT, sigh: [...SIT, NAP], sitLeft: [...SIT, ['gaze', 4, 11]], sitRight: [...SIT, ['gaze', 4, 11, 20]], back: [['back', 0, 0]],
	};
	// When sprites are hidden, a bamboo rake does all of it alone.
	const TOOL = { side: 'rakeside', side2: 'rakeside', point: 'rakeside', squint: 'rakeside', bow: 'rakeside', claw: 'rakeup', hook: 'rakeside' };
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const all = (selector) => [...document.querySelectorAll(selector)].filter((part) => part.getClientRects().length);
	const pen = (width, height, name = '') => {
		const canvas = Object.assign(document.createElement('canvas'), { width, height, className: name });
		canvas.setAttribute('aria-hidden', 'true');
		return canvas.getContext('2d');
	};
	const MESH = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];  // The order in which 4 by 4 squares fade
	const luck = (n) => Math.abs(Math.sin(n * 12.9898) * 43758.5) % 1;
	const clamp = (value, least, most) => Math.max(least, Math.min(most, value));
	const blend = (from, to, part) => from.map((value, n) => Math.round(value + (to[n] - value) * part));
	const room = () => document.querySelector('.app-container');
	const hidden = () => document.body.classList.contains('ankimon-sprites-hidden');
	const changed = new ResizeObserver(relay), looks = new Map();
	const paint = () => `${document.documentElement.dataset.theme} ${hidden()}`;
	const themed = new MutationObserver(() => {  // Another theme, or sprites hidden or shown
		if (!scene || scene.paint === paint()) return;
		const { way } = scene; start(phase === 'installing');
		if (phase !== 'installing') { scene.way = way; rest(); } else if (still.matches) picture();
	});
	let scene = null, timer = 0, phase = '', percent = 0, unknown = false, inks = null;

	// The page's colors as numbers, whatever the theme writes them as.
	function color(name) {
		const paper = pen(1, 1);
		paper.fillStyle = getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim() || name;
		return [1, 3, 5].map((at) => parseInt(paper.fillStyle.slice(at, at + 2), 16));
	}
	function mixInks() {
		const [yellow, tan, brown, fire, steel, green, black, white] = ['type-electric', 'type-ground', 'type-dark', 'type-fire', 'type-steel', 'type-grass', 'black', 'white'].map(color);
		const amber = blend(fire, yellow, 0.5), hide = blend(fire, tan, 0.55), cane = blend(yellow, tan, 0.6);
		const all = { k: blend(black, brown, 0.28), e: black, w: white, y: yellow, Y: blend(yellow, brown, 0.32), B: blend(amber, black, 0.2), b: blend(amber, black, 0.42), d: blend(amber, black, 0.66),
			c: blend(tan, white, 0.7), s: blend(tan, white, 0.25), t: hide, T: blend(hide, brown, 0.5), g: steel, R: blend(steel, brown, 0.2), r: blend(steel, brown, 0.45), o: fire, O: blend(fire, black, 0.3),
			l: green, L: blend(green, white, 0.35), n: blend(green, black, 0.45), u: cane, U: blend(cane, brown, 0.45) };
		// Sand in the air and in heaps has the colors of the ground: a and q are the two that show up best.
		const [m, j, i, h, f] = sandTones(), light = inLight();
		Object.assign(all, { m, j, i, h, f, a: light ? m : f, q: light ? j : h });
		return Object.fromEntries(Object.entries(all).map(([letter, tone]) => [letter, `#${tone.map((part) => part.toString(16).padStart(2, '0')).join('')}`]));
	}
	// Sand from dark to bright (0 to 4), the shadow of a stone, and three greens of moss.
	const LEVELS = 12, NONE = 99;  // Steps from day to dusk, and what is not sand
	const inLight = () => document.documentElement.dataset.theme === 'light';
	function sandTones() {
		const light = inLight(), [page, tan, brown, black, white, moss] = ['bg-dark', 'type-ground', 'type-dark', 'black', 'white', 'type-grass'].map(color);
		// In the dark it lies in moonlight: gray sand with a little brown, and cool shadows.
		const earth = light ? tan : blend(blend(tan, brown, 0.6), white, 0.1), sand = blend(page, earth, light ? 0.26 : 0.32), soft = light ? 0.55 : 0.4;
		const lit = blend(sand, light ? white : blend(earth, white, 0.2), light ? 0.95 : 0.4), shade = light ? blend(sand, blend(tan, brown, 0.3), 0.55) : blend(sand, blend(page, black, 0.4), 0.6);
		return [shade, blend(sand, shade, soft), sand, blend(sand, lit, soft), lit, light ? blend(sand, brown, 0.55) : blend(sand, black, 0.8),
			...[0.72, 0.55, 0.35].map((deep, n) => (light ? blend(moss, brown, 0.45 - n * 0.22) : blend(moss, black, deep)))];
	}

	// Where the stones are, in squares. Words lie on a flat place of their own.
	function findStones(home) {
		const range = document.createRange(), scroll = document.querySelector('.content-scroll').getBoundingClientRect();
		const box = (part) => {
			range.selectNodeContents(part);
			const { left, right, top, bottom } = (part.matches('h2, h3, .px-name, .px-nav:not([aria-current="true"])') ? range : part).getBoundingClientRect(), first = part.closest('.content-scroll') ? scroll.top : -99;
			return { left: (left - home.left) / CELL, right: (right - home.left) / CELL, top: (Math.max(top, first) - home.top) / CELL, bottom: (Math.max(bottom, first) - home.top) / CELL };
		};
		const around = (selector, more) => {
			const boxes = all(selector).map(box).filter(({ top, bottom }) => bottom > top), side = (name, pick) => pick(...boxes.map((one) => one[name]));
			return boxes.length ? [{ left: side('left', Math.min), right: side('right', Math.max), top: side('top', Math.min) + 1, bottom: side('bottom', Math.max) - 1, ...more }] : [];
		};
		return [...['.side', '#update-dialogue', '#github-link', '.sidebar-nav [aria-current="true"]'].flatMap(all).map(box).map((place, n) => ({ ...place, solid: place.bottom > place.top, rings: n > 2 ? 1 : 2 })),
			...['.nav-trigger', '.sidebar-nav .px-nav:not([aria-current="true"])', 'h2, #section-select', '.section-tabs .px-tab', '.group .px-heading, .group .px-name', '.group .px-stepper, .group .px-switch'].flatMap((parts) => around(parts, { rings: 1, flat: 5 }))];
	}

	// Plans the garden for the window as it is: the stones, the way Sandslash goes, and for every square
	// how it looks before and after raking and when its turn is.
	function lay() {
		const { sand: { canvas } } = scene, home = room().getBoundingClientRect(), side = document.querySelector('.sidebar').getBoundingClientRect();
		const w = Math.ceil(home.width / CELL), h = Math.ceil(home.height / CELL), size = w * h, stones = findStones(home), [first, second, box] = stones;
		[canvas, scene.stage.canvas].forEach((one) => { Object.assign(one, { width: w, height: h }).style.width = `${w * CELL}px`; });
		const tabs = Math.max(...all('.section-tabs .px-tab').map((tab) => tab.getBoundingClientRect().right));
		const away = (x, y) => {
			let far = 1e9, found = null, right = 0, down = 0;
			for (const stone of stones) {
				const dx = x - clamp(x, stone.left, stone.right), dy = y - clamp(y, stone.top, stone.bottom), long = dx * dx + dy * dy;
				if (long < far) [far, found, right, down] = [long, stone, dx, dy];
			}
			return [Math.sqrt(far), found, right, down];
		};
		// The last patch is in the corner under the sidebar. In a narrow window, where that is a bar at the
		// top, it is where there is most room below. The pebble lies in the other corner.
		const corner = side.width < home.width / 2 ? side.width / CELL : 0, middle = corner ? corner / 2 : w * 0.36;
		let spot = { x: middle, y: h - 20 }, best = -1e9;
		for (let y = Math.ceil(box.bottom) + 14; y < h - 12; y += 2) for (let x = 20; x < (corner || w) - 20; x += 2) {
			const value = Math.min(away(x, y)[0], 34, h - y, x) - Math.abs(x - middle) * 0.08 - Math.abs(y - h * 0.84) * 0.05;
			if (value > best) [best, spot] = [value, { x, y }];
		}
		const rock = { x: w - 40, y: h - 15 }, pebble = away(rock.x, rock.y)[0] > 16 && rock.x - spot.x > 90 ? rock : null;
		// Along the tabs, down the right edge, and back to the middle.
		const top = Math.round(first.top) - 4, edge = w - (w < 300 ? 5 : 12), clear = away(edge - 40, spot.y)[0] > 12 ? spot.y : Math.round(box.bottom) + 20;
		const stops = [[Math.round(Math.max((tabs - home.left) / CELL + 22, edge - 80)), top], [edge, top], [edge, clear], [spot.x, clear], [spot.x, spot.y]];
		const legs = [];
		let long = 0, last = 0;
		stops.slice(1).forEach(([toX, toY], n) => {
			const [x, y] = stops[n], far = Math.abs(toX - x) + Math.abs(toY - y);
			if (far) legs.push({ x, y, dx: Math.sign(toX - x), dy: Math.sign(toY - y), start: long, long: far });
			long += far;
		});
		// Lines run on from where it rakes, so the near ones come first, like a wake. Below the dialogue
		// box they wait until it comes by there itself: it must never step on a finished line.
		const turn = (x, y, late) => Math.min(...legs.map((leg, n) => {
			if (n < 2 ? y > box.bottom + 4 && (n < 1 || x < edge - 14) : y < box.bottom + 4) return 1e5;
			const along = (x - leg.x) * leg.dx + (y - leg.y) * leg.dy, beside = Math.abs((x - leg.x) * leg.dy) + Math.abs((y - leg.y) * leg.dx);
			const from = clamp(along - beside / 0.75, 0, leg.long);
			return leg.start + from + 1.25 * Math.hypot(along - from, beside) + late * Math.min(1, beside / 26);
		}));
		const raked = new Uint8Array(size), rough = new Uint8Array(size), dusk = new Uint8Array(size), melts = new Uint8Array(size), order = new Float32Array(size), lane = new Uint16Array(size), cover = new Float32Array(size);
		for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
			const at = y * w + x, px = x + 0.5, py = y + 0.5, [near, stone, dx, dy] = away(px, py), far = Math.max(0, near - (stone.flat || 0));
			const clump = 0.5 + 0.25 * Math.sin(x / 17 + 2 * Math.sin(y / 13)) + 0.25 * Math.sin(y / 19 + 2 * Math.sin(x / 23));
			// The evening comes from far away and leaves some light around the one who rests. The rest of the garden
			// stays, too, as far as moonlight shows it.
			const mesh = MESH[(y & 3) << 2 | x & 3] / 16;
			dusk[at] = clamp(0.2 + 0.7 * Math.hypot((px - spot.x) / w / 0.5, (py - spot.y) / h / 0.6), 0, 0.74) * LEVELS + mesh;
			cover[at] = 0.02 + 0.6 * clump * Math.min(1, near / 40) + 0.36 * luck(at);
			const grain = 0.5 + (luck(x * 7.3 + y * 131) - 0.5) * (far ? 1 : 0.9);  // Calmer behind words
			rough[at] = grain < 0.04 ? 1 : grain > 0.97 ? 3 : 2;
			if (!near && stone.solid) { raked[at] = NONE; continue; }
			const [sx, sy, bx, by] = [px - spot.x, py - spot.y, px - rock.x, py - rock.y];
			const toSpot = Math.hypot(sx, sy), toRock = pebble ? Math.hypot(bx, by) : 999;
			let line = y + 300, slope = 0.3, id = 0;
			if (toSpot < 38 && toSpot < far + 4) [line, slope, id] = [toSpot + 2, (sx + sy) / toSpot * 0.71, 100];
			else if (toRock < 22) [line, slope, id] = [toRock + 2, (bx + by) / toRock * 0.4, 200];
			else if (far < stone.rings * LANE) [line, slope, id] = [far, (dx + dy) / (near || 1) * 0.4, 400 + 10 * stones.indexOf(stone)];
			// Light comes from the upper left, so a groove has one dark and one lit edge.
			const light = far && slope * [-1, 0, 1][Math.floor(line) % LANE] || 0, tone = light > 0.45 ? 4 : light > 0.08 ? 3 : light < -0.45 ? 0 : light < -0.08 ? 1 : 2;
			raked[at] = tone === 2 && grain < 0.015 ? 1 + 2 * (at % 2) : tone;
			lane[at] = far && id + Math.floor(line / LANE);
			melts[at] = stone.flat && far < (id === 100 ? 6 : 32) * (1 - mesh);  // Lines do not run up to the words then.
			order[at] = turn(px, py, luck(lane[at]) * 46 * Math.min(1, near / 12));
			if (toSpot < 13) order[at] = 1e6 + 13 - toSpot;
			else last = Math.max(last, order[at]);
		}
		// Footprints, all over the place
		const print = [[-2, -2], [0, -3], [2, -2], [-1, -1], [0, -1], [1, -1], [-1, 0], [0, 0], [1, 0], [0, 1]];
		for (let trail = 0; trail < size / 14000; trail += 1) {
			let [x, y, way] = [luck(trail + 1) * w, luck(trail + 60) * h, Math.floor(luck(trail + 30) * 4)];
			for (let step = 0; step < 12; step += 1) {
				if (luck(trail * 20 + step) < 0.2) way += 1;
				const [ax, ay] = [[0, -1], [1, 0], [0, 1], [-1, 0]][way % 4], foot = step % 2 ? 3 : -3;
				[x, y] = [x + ax * 8, y + ay * 8];
				[[1, 4], [0, 0]].forEach(([shift, tone]) => print.forEach(([right, back]) => {
					const px = Math.round(x - ay * (right + foot) - ax * back) + shift, py = Math.round(y + ax * (right + foot) - ay * back) + shift;
					if (px >= 0 && py >= 0 && px < w && py < h && lane[py * w + px]) rough[py * w + px] = tone;
				}));
			}
		}
		// A stone has a hard shadow, and moss at its foot.
		stones.filter(({ solid }) => solid).forEach((stone) => {
			const [left, right, up, down] = [stone.left, stone.right, stone.top, stone.bottom].map(Math.round);
			const set = (x, y, tone) => {
				if (x >= 0 && y >= 0 && x < w && y < h) [rough[y * w + x], raked[y * w + x], order[y * w + x]] = [tone, 1, Infinity];
			};
			for (let y = up + 2; y < down + 3; y += 1) for (let x = y < down ? right : left + 2; x < right + 3; x += 1) set(x, y, 5);
			for (let x = left - 3; x < right + 4; x += 1) {
				const corner = Math.min(x - left, right - x), high = Math.min(4, Math.round(2.2 * Math.sin(x / 5 + down) + 1.5 * Math.sin(x / 2.3 + left) + (corner < 14 ? 2.6 : -1.6)));
				for (let n = 0; n < high; n += 1) set(x, down - 1 + n + Math.min(0, corner), n === high - 1 ? 6 : luck(x * 3 + n) > 0.45 ? 8 : 7);
			}
		});
		Object.assign(scene, { w, h, drawn: '', scrolled: document.querySelector('.content-scroll').scrollTop, at: { x: stops[0][0], y: top + 3 }, raked, rough, order, lane, cover, dusk, melts, last, legs, long, spot, pebble, seat: [Math.round((box.left + box.right) / 2), Math.round(box.top)], wake: new Uint8Array(size) });
	}
	// How far the raking is at a part of the install. It is on the last patch a little before the end.
	const due = (part) => (part < 0.88 ? clamp(part / 0.88, 0, 1) * scene.long : scene.long + (Math.min(1, part) - 0.88) / 0.12 * (scene.last - scene.long));
	function place(way) {
		const leg = scene.legs.find(({ start, long }) => way <= start + long) || scene.legs[scene.legs.length - 1], along = clamp(way - leg.start, 0, leg.long);
		return { x: leg.x + leg.dx * along, y: leg.y + leg.dy * along, dx: leg.dx, dy: leg.dy };
	}

	// Paints a pose once. Its canvas has the feet at the bottom and its middle at 14.
	function look(name) {
		const title = hidden() ? TOOL[name] || (POSES[name] ? 'rakeup' : name) : name;
		if (looks.has(title)) return looks.get(title);
		const parts = (POSES[title] || [[title, 0, 0]]).map(([part, ...where]) => [PARTS[part].split(' ').map((row) => [...row.matchAll(/(\D)(\d*)/g)].map(([, letter, count]) => [letter, Number(count || 1)])), ...where]);
		const wide = parts.flatMap(([rows, left]) => rows.map((row) => row.reduce((sum, [, count]) => sum + count, left)));
		const paper = pen(Math.max(...wide), Math.max(...parts.map(([rows, , top]) => top + rows.length)));
		parts.forEach(([rows, left, top, mirror]) => rows.forEach((row, y) => {
			let x = 0;
			row.forEach(([letter, count]) => {
				paper.fillStyle = inks[letter];
				if (letter !== '_') paper.fillRect(left + (mirror ? mirror - x - count : x), top + y, count, 1);
				x += count;
			});
		}));
		looks.set(title, paper.canvas);
		return paper.canvas;
	}
	// Draws it standing at x, y. What is `under` the ground is not seen.
	function show(name, x, y, { flip = false, under = 0, over = false } = {}) {
		const { stage } = scene, picture = look(name), high = picture.height - Math.round(under), half = POSES[name] && !hidden() ? 14 : picture.width >> 1;
		if (high <= 0) return;
		stage.save();
		stage.translate(Math.round(x), Math.round(y) - (over ? 0 : high));
		stage.scale(flip ? -1 : 1, over ? -1 : 1);
		stage.drawImage(picture, 0, over ? under : 0, picture.width, high, -half, 0, picture.width, high);
		stage.restore();
	}
	const dab = (tone, x, y, wide = 1, high = 1, on = scene.stage) => {
		on.fillStyle = inks[tone];
		on.fillRect(Math.round(x), Math.round(y), wide, high);
	};
	const shadow = (x, y, wide = hidden() ? 14 : 22) => [[wide, 0], [wide - 4, 1], [wide - 4, -1]].forEach(([long, down]) => dab('k', x - long / 2, y + down - 1, long));
	// Grains fly up from one place and come down again.
	function spray(x, y, age, count = 14, wide = 1.7) {
		for (let n = 0; n < count; n += 1) {
			const up = (2.4 + 2.6 * luck(n + 7)) * age - 0.55 * age * age;
			if (up > -2) dab(n % 3 ? 'a' : 'q', x + (luck(n + 1) - 0.5) * (12 + wide * 5 * age), y - up, 1 + n % 2);
		}
	}
	// Curled up, it is a ball of spines that turns.
	function ball(x, y, turn, ground) {
		if (hidden()) return show('front', x, ground + 2, { under: y + 13 - ground });
		for (let down = -12; down <= 12; down += 1) for (let right = -12; right <= 12 && y + down < ground; right += 1) {
			const far = Math.hypot(right, down), around = ((Math.atan2(down, right) - turn) / Math.PI * 5 % 10 + 10) % 10, rim = 9.4 + 2.6 * Math.abs(around % 1 - 0.5) * 2, scale = (around + Math.floor(far / 3.4) * 0.5 + far * 0.12) % 1;
			if (far < rim + 1) dab(far > rim || scale < 0.2 ? 'k' : right + down > 9 ? 'd' : scale < 0.5 && right + down < 5 ? 'B' : 'b', x + right, y + down);
		}
	}

	// Draws the floor. A gust after a failure comes from the left in one slanted front and blows sand
	// over the lines, but not over all of them, and not around a stone. The footprints stay.
	const SLANT = 0.45, front = (part) => part * (scene.w + scene.h * SLANT + 180) - 50;
	function drawSand(fall, way, evening = 0, wind = -1e9) {
		const { sand, w, h, raked, rough, order, lane, cover, dusk, melts, wake, tones, beat, act, swimmer } = scene, late = Math.round(evening * 24) / 24, now = [fall, way, wind, late, (swimmer || act === 'squint') && beat].join();
		if (scene.drawn === now) return;
		scene.drawn = now;
		const picture = sand.createImageData(w, h), out = new Uint32Array(picture.data.buffer);
		for (let y = 0; y < h; y += 1) {
			const edge = wind - y * SLANT - 5 * Math.sin(y / 11) - 3 * Math.sin(y / 4.3);
			for (let x = 0; x < w; x += 1) {
				const at = y * w + x;
				if (raked[at] === NONE || cover[at] > fall) continue;
				const smooth = melts[at] && late > 0.3 || lane[at] < 400 && cover[at] > 0.26 && edge - x > MESH[(y & 3) << 2 | x & 3] / 16 * 44 - 44;
				out[at] = tones[Math.min(LEVELS, Math.floor(dusk[at] * late))][order[at] === Infinity || order[at] > way ? rough[at] : smooth ? cover[at] * 1e3 % 1 < 0.03 ? 3 : 2 : wake[at] ? wake[at] - 1 : lane[at] && order[at] > way - 3 ? 4 : raked[at]];
			}
		}
		sand.putImageData(picture, 0, 0);
	}

	// ---------- While it installs ----------
	const LASTS = { arrive: 7, bow: 8, point: 9, squint: 26, look: 30 };  // How long it does each thing, in pictures
	const act = (name) => Object.assign(scene, { act: name, since: scene.beat });
	// It faces what it has raked. On its way down that is away from us, and on the last patch it looks around.
	function gardener() {
		const { act: name, beat, since, way, long } = scene, age = beat - since, { x, y, dx, dy } = place(way + 12), step = Math.floor(way / 9) % 2, feet = y + 3;
		scene.at = { x, y: feet };
		if (!name) return;
		if (name === 'arrive') spray(x, feet, age);
		else shadow(x, feet);
		if (name === 'arrive') return show('front', x, feet, { under: Math.max(0, 29 - 5 * age) });
		if (name === 'bow') return show(age > 1 && age < 8 ? 'bow' : 'front', x, feet);
		if (['look', 'wait'].includes(name) || (name === 'rake' && way >= long - 2)) return show(['front', 'left', 'left', 'front', 'right', 'right', 'shut'][Math.floor(beat / 5) % 7], x, feet);
		if (dy) return show('back', x, feet - step, { flip: step > 0, over: hidden() });
		const pose = name === 'point' || (name === 'squint' && age < 15) ? name : step || (name === 'squint' && age % 6 > 2) ? 'side2' : 'side';
		show(pose, x, feet - (pose === 'side2' ? 1 : 0), { flip: dx > 0 });
		if (pose === 'side') [[17, 1], [19, -1], [21, 1]].forEach(([right, up]) => dab('a', x - Math.sign(dx) * right, feet - 1 - up - beat % 2));
	}
	// One groove beside it turns out to be a single square too low. It does that one again.
	function crooked() {
		const { w, wake, raked, at } = scene, top = Math.floor((at.y - 6) / LANE) * LANE;
		for (let n = 0; n < 26 * LANE; n += 1) {
			const here = (top + n % LANE) * w + Math.round(at.x) + (20 + Math.floor(n / LANE));
			if (raked[here] < 5 && raked[here - w] < 5) wake[here] = raked[here - w] + 1;
		}
	}
	// Somebody swims through the finished part, is shown the way out, and the wake is raked over.
	function swim() {
		const { swimmer, w, h, wake, raked, lane, at } = scene;
		const age = swimmer.age += phase === 'done' ? 2 : 1, from = swimmer.y, x = w + 12 - 8 * Math.min(age, 13), y = from + 6 * Math.max(0, age - 21), down = y > from;
		for (let along = -4; along < 8 && y < h + 12 && (age <= 13 || down); along += 1) for (let side = -6; side <= 6; side += 1) {
			const px = x + (down ? side : along), py = y + (down ? along - 6 : side), here = py * w + px, edge = Math.abs(side);
			if (px < 0 || py < 0 || px >= w || py >= h || raked[here] === NONE) continue;
			wake[here] = edge === 6 ? 5 : edge === 5 ? 1 : luck(here) < 0.4 ? 2 : luck(here) > 0.75 ? 4 : 3;
		}
		if (age === 13 || (age === 14 && scene.act !== 'point')) act('point');
		if (y < h + 9 && hidden()) spray(x + 4, y, age % 4 + 1, 7, 0.5);
		else if (y < h + 9) show('sandile', x + 6, y + 5 - (age >> 1) % 2);
		if (age > 23) wake.forEach((tone, here) => { if (tone && luck(lane[here]) * 7 + Math.abs(here % w - at.x) / 22 < age - 24) wake[here] = 0; });
		if (age > 23 && !wake.some(Boolean)) scene.swimmer = null;
	}
	// The raking keeps up with the install. When there is nothing to do, it checks its work.
	function work() {
		// A download may not say how far it is. Then the raking begins by itself, up to about where the next news comes.
		const { beat } = scene, more = Math.max(percent, unknown ? Math.min(34, scene.shown + 0.3) : 0, scene.shown) - scene.shown;
		scene.shown += Math.min(more, Math.max(0.4, more * 0.3));
		const fall = scene.fall = Math.max(scene.fall, Math.min(1, scene.fall + 0.045, scene.shown / 15)), left = due((scene.shown - 15) / 85) - scene.way;
		if (!scene.act && scene.shown > 3) act('arrive');
		if (LASTS[scene.act] < beat - scene.since) act(scene.act === 'arrive' ? 'wait' : 'rake');
		if (phase === 'done' && ['look', 'squint'].includes(scene.act)) act('rake');
		if (scene.act === 'wait' && scene.shown > 11) act('bow');
		if (scene.act === 'rake') {
			scene.way += Math.max(0, Math.min(left, clamp(left * 0.2, 0.4, phase === 'done' ? 40 : 16)));
			scene.idle = left > 1 ? 0 : scene.idle + 1;
			if (scene.idle > 34 && phase === 'installing') act('look');
		}
		const { x, dx } = place(scene.way + 12), { w, h, pebble } = scene;
		if (!scene.swam && scene.act === 'rake' && dx < 0 && w - x > 126 && w > 300 && scene.shown > 50 && h - scene.at.y > 40) Object.assign(scene, { swam: true, swimmer: { age: 0, y: Math.round(scene.at.y) - 2 } });
		// There is no time for this in a quick install.
		if (!scene.checked && scene.act === 'rake' && dx < 0 && w - x > 76 && beat > scene.shown * 1.8) {
			act('squint');
			crooked();
			scene.checked = true;
		}
		if (!scene.swimmer && (scene.act !== 'squint' || beat - scene.since > 18)) scene.wake.fill(0);
		drawSand(fall, scene.way);
		if (pebble && fall > 0) show('pebble', pebble.x, pebble.y + 4 - 60 * (1 - fall));
		if (fall > 0 && fall < 1) {  // It comes down between the panels and the words.
			for (let n = 0; n < 160; n += 1) {
				const x = Math.floor(luck(n) * w), y = Math.floor((luck(n + 99) * h + beat * (9 + 5 * luck(n + 40))) % h);
				if (scene.lane[y * w + x]) dab(n % 3 ? 'q' : 'a', x, y, 1, 2 + n % 3, scene.sand);
			}
			scene.drawn = '';
		}
		gardener();
		if (scene.swimmer) swim();
	}

	// ---------- Endings ----------
	const leaf = (x, y, lean) => show(lean < -0.4 ? 'leaf2' : lean > 0.4 ? 'leaf1' : 'leaf3', x, y);
	// What the claw does: whether it is bent, how far right of its goal it is, and how deep in the sand.
	const REACH = [[0, 0, 13], [0, 0, 5], [0, 0, 0], [0, 0, 1], [0, 0, 1], [0, 0, 1], [1, 3, 0], [1, 2, 3], [1, 2, 3], [1, 1, 3], [1, 1, 3], [1, 0, 3], [1, 0, 3],
		[1, 3, 1], [0, 0, 0], [0, 0, 1], [0, 0, 1], [1, 1, 0], [1, 0, 5], [1, 0, 5], [1, 0, 2], [0, 0, 7], [0, 0, 14]];
	// It digs itself in, the rings close over it, one leaf comes down, but not quite in the middle, and is put right.
	// Then it gets dark. It comes up under the leaf, looks at its garden, and sleeps in the middle of it. When the leaf
	// slips once more, that is all right.
	function finish(age) {
		const { spot: { x, y }, last, long, pebble } = scene, feet = y + 3, reach = age - 26, late = age - 50, dusk = clamp(late / 60, 0, 1);
		scene.way = Math.min(last, scene.way + Math.max(45, (last - long) / 8));
		drawSand(1, age < 10 ? scene.way : 1e6 + (age - 10) * 1.8, dusk);
		if (pebble) show(age > 4 && age < 58 ? 'dwebble' : 'pebble', pebble.x, pebble.y + 4);
		if (age < 5) {
			shadow(x, feet);
			show(age < 4 ? 'think' : 'bow', x, feet);
		} else if (age < 13) {
			const rise = [8, 13, 14, 10, 1, -8, -17, -25][age - 5];
			if (age < 10) shadow(x, feet, 22 - rise / 2);
			ball(x, feet - 13 - rise, age * 0.9, feet);
		}
		if (age > 8 && age < 16) spray(x, feet, (age - 8) * 0.9, 24);
		if (age < 8) return true;
		const [bent, right, deep] = REACH[reach] || [0, 0, 0], off = reach < 7 ? 2 : reach < 13 ? right : 0, tall = look('sit').height, up = Math.round(tall * (1 - (1 - clamp((late - 4) / 14, 0, 1)) ** 2)), slip = clamp(late - 46, 0, hidden() ? 2 : 3);  // On a rake it would fall.
		if (up) {
			if (up === tall) shadow(x, feet);
			show(late < 20 ? 'sigh' : late < 25 ? 'sit' : late < 31 ? 'sitLeft' : late < 37 ? 'sitRight' : late < 51 ? 'sigh' : late < 60 ? 'sitRight' : 'sigh', x, feet, { under: tall - up });
			if (late < 18) spray(x, feet, 1 + late % 4, 9, 1);
		}
		if (age < 18) {
			const part = (age - 7) / 11, swing = Math.sin(part * 7.8) * (1 - part);
			leaf(x + 2 + 20 * swing, y + 4 - 104 * (1 - part), Math.cos(part * 7.8));
		} else leaf(x + off + 2 * slip, y + 4 - Math.max(0, up - 4) + slip, bent && deep > 4 ? 0 : 1);
		if (reach >= 0 && reach < 25) {
			const rake = hidden();
			if (REACH[reach]) show(bent ? 'hook' : 'claw', x + (bent ? 16 + right : 25), feet, { under: deep + (rake && bent ? 4 : 0), over: rake, flip: rake && bent > 0 });
			show('mound', x + 27, feet + 2, { under: reach < 1 || reach === 23 ? 3 : reach > 23 ? 5 : 0 });
			if (reach < 6) spray(x + 26, feet - 1, reach + 1, 12, 0.6);
		}
		darken(dusk);
		return late < 64;
	}
	// Everybody on the sand has the evening's light too.
	function darken(dusk) {
		const { stage, w, h } = scene;
		Object.assign(stage, { globalCompositeOperation: 'source-atop', globalAlpha: 0.32 * dusk, fillStyle: getComputedStyle(document.documentElement).getPropertyValue('--bg-dark') });
		stage.fillRect(0, 0, w, h);
		Object.assign(stage, { globalCompositeOperation: 'source-over', globalAlpha: 1 });
	}
	// A gust takes most of the lines. It rolls up onto the dialogue box, shakes out its claws, and sits there in the evening.
	function giveUp(age) {
		const { way, seat, pebble, at } = scene, [toX, toY] = seat, dusk = clamp((age - 24) / 50, 0, 1);
		drawSand(Math.min(1, scene.fall + age / 16), way, dusk, age < 16 ? front(age / 15) : 1e9);
		if (pebble) show('pebble', pebble.x, pebble.y + 4);
		if (age < 22) {
			shadow(at.x, at.y);
			show(age < 4 ? 'left' : age < 12 ? 'shut' : age < 18 ? 'right' : 'shut', at.x + (age > 3 && age < 12 ? age % 2 : 0), at.y, { under: scene.act ? 0 : Math.max(0, 29 - 5 * age) });  // It may not have come out yet.
		} else if (age < 32) {
			const part = (age - 21) / 11;
			ball(at.x + (toX - at.x) * part, at.y - 13 + (toY - at.y) * part - 34 * Math.sin(Math.PI * part), age, 1e9);
		} else {
			const shake = age > 34 && age < 44;
			show(shake || age > 62 && age < 66 ? 'sigh' : 'sit', toX + (shake ? age % 2 : 0), toY + (hidden() ? 0 : 4));
			if (shake) [-10, -8, 9, 11].forEach((side, n) => dab(n % 2 ? 'a' : 'q', toX + side, toY + 3 + (age * 3 + n * 4) % 12));
		}
		darken(dusk * 0.6);
		return age < 76;
	}

	function draw() {
		scene.beat += 1;
		scene.stage.clearRect(0, 0, scene.w, scene.h);
		// The last lines come first, then the show.
		if (phase === 'installing' || (phase === 'done' && !scene.age && (scene.swimmer || scene.act !== 'rake' || scene.way < scene.long))) return work();
		scene.age = (scene.age ?? 0) + 1;
		if (!(phase === 'done' ? finish : giveUp)(scene.age)) rest();
	}
	// The garden in the evening. Nothing moves any more.
	function rest() {
		if (!scene) start();
		timer = clearInterval(timer);
		scene.stage.clearRect(0, 0, scene.w, scene.h);
		(phase === 'done' ? finish : giveUp)(999);
	}
	function picture() {  // One still picture, for players who don't want anything to move
		const { spot, pebble } = scene;
		scene.stage.clearRect(0, 0, scene.w, scene.h);
		drawSand(1, due(Math.floor(percent / 10) / 10));
		if (pebble) show('pebble', pebble.x, pebble.y + 4);
		show('front', spot.x, spot.y + 3);
	}

	// ---------- Coming and going ----------
	function clear() {
		timer = clearInterval(timer);
		[changed, themed].forEach((watch) => watch.disconnect());
		document.querySelector('.content-scroll').removeEventListener('scroll', relay);
		document.querySelectorAll('.garden, .garden-bit').forEach((part) => part.remove());
		scene = null;
	}
	// Before an install a little sand lies there, as a picture of its own that stays with its part of the page.
	function settle() {
		clear();
		if (phase !== 'idle') return;
		inks ??= mixInks();
		const picture = look('heap'), copy = pen(picture.width, picture.height, 'garden-bit');
		copy.drawImage(picture, 0, 0);
		copy.canvas.style.width = `${picture.width * CELL}px`;
		all('.pair')[0]?.append(copy.canvas);
	}
	function start(seen) {
		const fall = scene ? 1 : 0;  // The next try finds the sand of the one before
		clear();
		looks.clear();
		inks = mixInks();
		const sand = pen(1, 1, 'garden'), stage = pen(1, 1, 'garden stage'), page = color('bg-dark');
		// The same nine tones for every step of the evening, closer and closer to the color of the page
		const tones = Array.from({ length: LEVELS + 1 }, (_, level) => sandTones().map((tone) => blend(tone, page, level / LEVELS)).map(([r, g, b]) => (255 << 24 | b << 16 | g << 8 | r) >>> 0));
		room().append(sand.canvas, stage.canvas);
		scene = { sand, stage, tones, beat: 0, since: 0, idle: 0, way: 0, shown: 0, fall, paint: paint() };
		lay();
		// Whoever comes back to the tab finds it at work.
		if (seen) Object.assign(scene, { act: 'rake', shown: percent, fall: 1, way: due((percent - 15) / 85) });
		changed.observe(room());
		[document.documentElement, document.body].forEach((part) => themed.observe(part, { attributes: true, attributeFilter: ['data-theme', 'class'] }));
		document.querySelector('.content-scroll').addEventListener('scroll', relay);
		if (!still.matches) timer = setInterval(draw, TICK);
	}
	function relay() {
		const { width, height } = room().getBoundingClientRect(), { w, h, scrolled } = scene;
		if (Math.ceil(width / CELL) === w && Math.ceil(height / CELL) === h && document.querySelector('.content-scroll').scrollTop === scrolled) return;
		lay();
		if (phase !== 'installing') return rest();
		Object.assign(scene, { swimmer: null, way: due((scene.shown - 15) / 85) });
		if (still.matches) picture();
	}

	window.updateAnimations['stable-garden'] = (state) => {
		const last = phase;
		phase = state.view === 'stable' ? state.phase : '';
		if (phase === 'installing') {
			percent = state.percent || 0;
			unknown = !percent;
			if (last !== phase) start(!last);
			if (still.matches) picture();
		} else if (['done', 'failed'].includes(phase)) {
			if (phase === 'done') percent = 100;
			unknown = false;
			if (last !== phase && !(last === 'installing' && timer)) rest();  // Otherwise the ending follows by itself.
		} else if (last !== phase) settle();
	};
})();
