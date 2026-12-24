// Developer: the bigger picture. While it installs, the view pulls back from the page: it
// is a sign in a forest, the forest grows on Torterra, Torterra stands on a Wailord, the
// Wailord swims in a goldfish bowl, and the bowl stands on the dialogue box of this page.
// There it stays, and the Wailord falls asleep in it.
(() => {
	'use strict';
	const { abs, ceil, floor, log, max, min, round, sin, sqrt } = Math;
	const byId = (id) => document.getElementById(id);
	const [app, popup] = [document.querySelector('.app-container'), byId('update-modal')];
	const STOPS = [0, 14, 38, 66, 100];  // Percent at which the page, sign, Torterra, Wailord and bowl fill the view
	const BOWL = { x: 48, y: 52, rx: 78, ry: 66, rim: -4, base: 112, water: 43 };  // In pixels of the Wailord
	const [RIM, BASE] = [BOWL.rim, BOWL.base].map((y) => (y - BOWL.y) / BOWL.ry);
	// The forest covers the shell. Nearer trees come later, and none hides the sign or its path.
	const NAP = 42;  // Ticks until it sleeps: it blows once more, sinks to the gravel, and one last bubble rises.
	const TREES = Array.from({ length: 96 }, (_, n) => {
		const luck = (by) => abs(sin((n + 1) * by) * 97) % 1;
		const [size, down] = [32 + luck(5.1) * 20 + n / 8, n * 2];
		const gap = down < size + 6 ? 46 + size * 0.4 : 16 + down * 0.12 + size * 0.3;
		const x = (n % 2 ? 1 : -1) * (gap + luck(3.7) * max(0, 300 - n * 0.6 - gap));
		return { x, y: 210 - 210 * sqrt(1 - (x / 350) ** 2) + down, size, pine: luck(7.3) > 0.6, shade: n / 800 - 0.3 };
	});
	const photos = {};
	let scene = null;
	let pen, W, H, fine, P;   // The page's size, and how many of its pixels make one of the picture
	let middle, home, table;  // Where the view looks, and where the dialogue box and the bowl are
	let [inks, sketch, views, show] = [{}, [], [], []];
	let [mode, timer, beat, aside] = ['rest', 0, 0, false];
	let [depth, goal] = [0, 0];  // A depth of 1.5 is halfway from the sign to Torterra
	let bowl = null;  // The one that stands on the page in the end
	let [calm, spilled, late] = [0, 0, 0];  // How quiet it is in there, how much water is missing, and since when

	// ---------- A pen that only knows whole pixels ----------
	function fill(x, y, w, h, color, shade = 0, alpha = 1) {
		inks[color] ||= getComputedStyle(scene).getPropertyValue(`--${color}`).trim() || color;
		[[inks[color], alpha], [shade < 0 ? 'black' : 'white', alpha * abs(shade)]].forEach(([ink, strength]) => {
			Object.assign(pen, { fillStyle: ink, globalAlpha: strength });
			if (strength) pen.fillRect(x, y, w, h);
		});
	}
	function pixels(on, x, y, w, h) {
		const [left, top, right, bottom] = [on.x + x * on.s, on.y + y * on.s, on.x + (x + w) * on.s, on.y + (y + h) * on.s].map((n) => round(n / P));
		return [left, top, max(1, right - left), max(1, bottom - top)];
	}
	const rect = (on, x, y, w, h, ...ink) => min(w, h) * on.s > P * 0.3 && fill(...pixels(on, x, y, w, h), ...ink);
	function disc(on, x, y, rx, ry, color, shade, alpha, from = -1, to = 1) {
		const [cx, cy, wide, high] = [on.x + x * on.s, on.y + y * on.s, rx * on.s, ry * on.s].map((n) => n / P);
		for (let row = max(0, round(cy + from * high)); row < min(H / P, round(cy + to * high)); row += 1) {
			const half = wide * sqrt(max(0, 1 - ((row + 0.5 - cy) / high) ** 2));
			fill(round(cx - half), row, max(1, round(cx + half) - round(cx - half)), 1, color, shade, alpha);
		}
	}
	const hidden = () => document.body.classList.contains('ankimon-sprites-hidden');
	function photo(on, number) {
		const image = hidden() ? {} : photos[number] ||= Object.assign(new Image(), { src: `../../user_files/sprites/front_default/${number}.png`, onload: () => scene && drawBowl() });
		if (!image.naturalWidth) return false;
		Object.assign(pen, { globalAlpha: 1, imageSmoothingEnabled: on.s < P });
		pen.drawImage(image, ...pixels(on, 0, 0, 96, 96));
		return true;
	}

	// ---------- Worlds in worlds ----------
	const nest = (on, x, y, s) => ({ x: on.x + x * on.s, y: on.y + y * on.s, s: on.s * s });
	function worlds(whale = { x: 0, y: 0, s: 1 }) {
		const [tortoise, small] = [nest(whale, 33.5, 19.4, 0.1), min(76 / W, 50 / H)];
		const forest = nest(tortoise, 38, 37, 1 / 14);
		return { whale, tortoise, forest, page: nest(forest, -W * small / 2, -6 - H * small, small),
			outside: nest(whale, BOWL.x - table.x * table.s, BOWL.base - table.y * table.s, table.s) };
	}
	const look = (on, x, y, zoom) => ({ x: on.x + x * on.s, y: on.y + y * on.s, k: zoom / on.s });
	// Between two views, one spot stays where it is and everything else shrinks towards it.
	function camera() {
		const from = max(0, min(floor(depth), views.length - 2));
		const [a, b] = [views[from], views[from + 1]];
		const k = a.k ** (1 - depth + from) * b.k ** (depth - from);
		const [x, y] = ['x', 'y'].map((axis) => {
			const still = (a[axis] * a.k - b[axis] * b.k) / (a.k - b.k);
			return still + (b[axis] - still) * b.k / k;
		});
		return { x, y, k };
	}

	// ---------- What there is to see ----------
	function drawPage(on) {
		sketch.forEach(([x, y, w, h, ink, line]) => {
			pen.globalAlpha = 1;
			if (ink.src) return !hidden() && ink.naturalWidth && w * on.s > P && pen.drawImage(ink, ...pixels(on, x, y, w, h));
			if (line === 'words') return on.s < 1 && rect(on, x, y, w, h, ink);
			const inset = line ? max(P / on.s, line === 'line-hover' ? 3 : 2) : 0;
			if (line) rect(on, x, y, w, h, line);
			rect(on, x + inset, y + inset, w - 2 * inset, h - 2 * inset, ink);
		});
	}
	function drawCloud(on, x, y, size) {
		const drift = x + (beat * 0.04 + abs(x)) % 20 - 10;
		disc(on, drift, y, size, size * 0.3, 'white', 0, 0.7);
		disc(on, drift - size * 0.2, y - size * 0.2, size * 0.5, size * 0.34, 'white', 0, 0.7);
	}
	function drawTree(on, { x, y, size, pine, shade }) {
		if (abs(on.x + x * on.s - W / 2) > W / 2 + size * on.s || on.y + (y - size) * on.s > H) return;
		const wind = floor(beat / 7 + x / 60) % 4 ? 0 : 1 / size;
		rect(on, x - size * 0.06, y - size * 0.4, size * 0.12, size * 0.4, 'type-dark', shade);
		if (!pine) {
			[[0, 0.56, 0.37, 0.25, -0.32], [wind, 0.76, 0.3, 0.25, -0.32], [-0.13, 0.62, 0.22, 0.17, 0], [0.15, 0.66, 0.18, 0.16, -0.06],
				[wind - 0.02, 0.81, 0.22, 0.17, 0.02], [wind - 0.07, 0.86, 0.11, 0.08, 0.2], [-0.19, 0.67, 0.08, 0.06, 0.16]]
				.forEach(([across, up, rx, ry, light]) => disc(on, x + across * size, y - up * size, rx * size, ry * size, 'leaf', shade + light));
		} else for (let n = 0; n < 9; n += 1) {
			const half = size * (0.04 + floor(n / 3) * 0.06 + (n % 3) * 0.06);
			[[2, -0.22], [1.1, -0.05], [0.35, 0.12]].forEach(([wide, light]) => rect(on, x - half + (n < 3 ? wind * size : 0), y - size * (1 - n * 0.095), half * wide, size * 0.1, 'leaf', shade + light));
		}
	}
	function drawForest(on, page, real) {
		[[-105, -92, 20], [88, -104, 15]].forEach((cloud) => drawCloud(on, ...cloud));
		for (let n = 0; n < 9; n += 1) rect(on, (beat * 0.6 + 90) % 420 - 210 - floor(n / 3) * 13 + n % 3 * 3, -80 + n * 3 % 8 + (n % 3 === 1 ? floor(beat / 3) % 2 : 0), 3, 1.4, 'text-main', -0.3);  // Birds
		disc(on, 0, 210, 350, 210, 'leaf', -0.12, 1, -1, 0.02);
		for (let n = 0; n < 24; n += 1) disc(on, sin(n * 0.7) * (3 + n / 3), 14 + n * 8, 9 + n * 0.8, 6, 'type-ground', -0.35);
		TREES.forEach(({ x, y }, n) => [0, 2, 4].forEach((blade) => rect(on, blade - x * 0.8, y * 0.9 + 6 - blade % 4 / 2, 1, 2, n % 5 ? 'leaf' : 'white', n % 5 && -0.35)));
		TREES.slice(0, 14).forEach((tree) => drawTree(on, tree));
		const [w, h] = [W * page.s / on.s, H * page.s / on.s];
		disc(on, 0, 14, w * 0.62, 4, 'black', 0, 0.3);
		[-1, 1].forEach((side) => [[6, -0.25], [2, 0]].forEach(([thick, shade]) => rect(on, side * w * 0.3 - 3, -6, thick, 20, 'type-dark', shade)));
		[[5, 11, h + 10, -0.35], [4, 10, h + 8, 0], [10, 15, 6, -0.35], [8, 18, 5, 0.15]].forEach(([out, up, high, shade]) => rect(on, -w / 2 - out, -h - up, w + 2 * out, high, 'type-dark', shade));
		if (real) pen.clearRect(...pixels(page, 0, 0, W, H));
		else drawPage(page);
		TREES.slice(14).forEach((tree) => drawTree(on, tree));
	}
	function drawTortoise(on) {
		[[-22, 4, 13], [108, 18, 13], [74, -14, 10]].forEach((cloud) => drawCloud(on, ...cloud));
		if (!photo(on, 389)) {
			[20, 52, 70].forEach((x) => rect(on, x, 62, 12, 24, 'type-dark'));
			disc(on, 45, 60, 32, 24, 'leaf', -0.35, 1, -1, 0.2);
			disc(on, 24, 64, 11, 9, 'leaf', -0.2);
			rect(on, 33, 61, 2, 4, 'white');
			drawTree(on, { x: 62, y: 46, size: 44, shade: -0.2 });
		}
		const failed = mode === 'failed';
		if (failed) disc(on, 34, 63, 4, 5, 'white');
		if (failed) rect(on, 33, 62, 2, 2, 'black');
		// What is far away starts out in the mist.
		fill(0, 0, W, H, 'selection-line', 0, min(1, log(max(1, on.s / P / (failed ? 5.5 : 1))) / log(failed ? 2 : 11)));
	}
	// Column by column, as far as the glass goes.
	function drawWater(on, level, ...ink) {
		for (let column = 0; column < W / P; column += 1) {
			const x = ((column + 0.5) * P - on.x) / on.s - BOWL.x;
			const half = (BOWL.ry - 2.5) * sqrt(max(0, 1 - (x / (BOWL.rx - 3)) ** 2));
			const top = max(BOWL.y - half, level + spilled + round(sin(x / 5 + beat / 5)) * 0.6 * (1 - calm));
			const [, first, , height] = pixels(on, 0, top, 1, min(BOWL.y + half, BOWL.base - 2) - top);
			if (half && top < BOWL.y + half) fill(column, first, 1, height, ...ink);
		}
	}
	function drawWhale(on, swimmer) {
		disc(on, BOWL.x, BOWL.y, BOWL.rx, BOWL.ry, 'type-ice', 0.2, 1, RIM, BASE);
		disc(on, BOWL.x, BOWL.y, BOWL.rx - 3, BOWL.ry - 2.5, 'selection-line', 0, 1, RIM, BASE);
		drawWater(on, BOWL.water, 'type-water', -0.25);
		// Gravel, and the castle that every goldfish has.
		for (let n = 0; n < 31; n += 1) disc(on, 18 + n * 2, 110 - abs(sin(n * 7)) * 4, 2.4, 2, ['type-fairy', 'type-ice', 'type-flying'][n % 3], -0.2);
		[[63, 92, 5, 17], [74, 92, 5, 17], [68, 97, 6, 12], [62, 90, 2, 2], [66, 90, 2, 2], [73, 90, 2, 2], [77, 90, 2, 2]].forEach((stone) => rect(on, ...stone, 'type-fairy'));
		rect(on, 70, 103, 3, 6, 'black', 0, 0.5);
		const seen = photo(swimmer, 321);
		if (!seen) {
			[[86, 20, 12, 4], [83, 32, 3, 16], [48, 55, 42, 29]].forEach((part) => disc(swimmer, ...part, 'accent-blue', -0.1));
			disc(swimmer, 38, 62, 32, 21, 'white', -0.1);
			rect(swimmer, 72, 50, 2, 3, 'black');
		}
		if (calm < 0.5 || spilled) return;
		const eye = seen ? 54 : 71;
		rect(swimmer, eye, 49, 3, 4, 'type-water', -0.3);
		rect(swimmer, eye - 1, 51, 6, 2, 'black');
	}
	function drawGlass(on, since = beat % 70) {
		drawWater(on, BOWL.water + 3, 'type-water', 0, 0.45);
		for (let n = 0; n < 4 && !calm; n += 1) rect(on, 8 + n * 23, 104 - (beat * 0.8 + n * 17) % 56, 2, 2, 'white', 0, 0.6);
		rect(on, BOWL.x - 45, BOWL.rim - 3, 90, 4, 'type-ice', 0.3);
		[[-16, 26, 4, 24], [-11, 16, 4, 10], [106, 70, 3, 12]].forEach((shine) => rect(on, ...shine, 'white', 0, 0.7));
		// The Wailord blows now and then, and once more at the end.
		for (let n = 0; n < 14; n += 1) {
			const t = since / 14 * 1.5 - n % 3 * 0.2;
			if (!spilled && t > 0 && t < 1) rect(on, 52 + (n - 6.5) * (1 + t * 11), 24 - (300 + n * 47 % 80) * t + (390 + n * 47 % 80) * t * t, 5 - 2 * t, 5 - 2 * t, 'type-ice', 0.5);
		}
	}

	function draw() {
		P = depth > 4 ? max(1, round(fine + (1 - fine) * (depth - 4))) : fine;
		const { canvas } = pen;
		if (canvas.width !== ceil(W / P) || canvas.height !== ceil(H / P)) {
			Object.assign(canvas, { width: ceil(W / P), height: ceil(H / P) });
			canvas.style.width = `${canvas.width * P}px`;
		}
		pen.clearRect(0, 0, W, H);
		const { x, y, k } = camera();
		const [left, top] = [middle.x - x * k, middle.y - y * k];
		const { whale, tortoise, forest, page, outside } = worlds({ x: left, y: top, s: k });
		const ending = mode === 'done' && depth > 4;
		// The page itself shrinks at first. After that it is back in its place under the
		// picture, so that everything on it still works, and only a sketch goes on shrinking.
		const real = ending ? outside : page.s > 0.3 ? page : null;
		const moved = real && abs(real.s - 1) > 1e-4;
		app.style.transformOrigin = moved ? '0 0' : '';
		app.style.transform = moved ? `translate(${real.x}px, ${real.y}px) scale(${real.s})` : '';
		if (depth) {
			if (!ending && k < fine * 2.9) drawPage(outside);
			drawWhale(whale, whale);
			drawTortoise(tortoise);
			if (forest.s > P / 40) drawForest(forest, page, real === page);
			drawGlass(whale);
		}
		// Four nails hold the page. They are all that shows while nothing installs.
		if (!ending) [6, W - 14].forEach((x) => [6, H - 14].forEach((y) => [[8, -0.35], [4, 0]].forEach(([size, shade]) => rect(page, x, y, size, size, 'type-steel', shade))));
		// A tab that the player points at shows through, and so does the focus.
		aside = false;
		if (!real && navigator.userActivation?.hasBeenActive !== false) app.querySelectorAll(':is(.px-nav, .px-tab, #section-select):hover, :focus-visible').forEach((control) => {
			const at = control.getBoundingClientRect();
			aside ||= at.bottom > H - 125;
			pen.clearRect(...pixels({ x: at.x, y: at.y, s: 1 }, -8, -6, at.width + 16, at.height + 12));
		});
	}

	// The bowl on the page, in pixels of the screen. In the end nothing in it moves any more.
	function drawBowl() {
		const kept = [pen, W, H, P];
		[pen, { width: W, height: H }, P] = [bowl.getContext('2d'), bowl, 1];
		pen.clearRect(0, 0, W, H);
		const s = W / 2 / BOWL.rx;
		const way = min(1, max(0, (late - 13) / 18));
		calm = way * way * (3 - 2 * way);
		const on = { x: W / 2 - BOWL.x * s, y: H - BOWL.base * s, s };
		const { whale, tortoise } = worlds(nest(on, 0, calm * 21, 1));
		drawWhale(on, whale);
		drawTortoise(tortoise);
		drawGlass(on, late);
		const up = 74 - (late - 32) * 3.5;
		if (!spilled && calm === 1 && up > BOWL.water) rect(on, 24, up, 4, 4, 'white', 0, 0.7);
		calm = 0;
		[pen, W, H, P] = kept;
	}
	function doze() {
		late += 1;
		beat += 1;
		drawBowl();
		if (late < NAP) return;
		clearInterval(timer);
		timer = 0;
	}

	function measure() {
		app.style.transform = '';
		[W, H] = [innerWidth, innerHeight];
		fine = P = max(2, min(round(W / 300), floor((H - 110) / 150)));
		home = byId('update-dialogue').getBoundingClientRect();
		// Between the two panels, or inside the dialogue box if one panel is above the other
		(W > 535 ? document.querySelector('.pair') : byId('update-dialogue')).append(bowl);
		const wide = W > 950 ? 72 : 64;
		Object.assign(bowl, { width: wide, height: wide });
		const place = bowl.getBoundingClientRect();
		table = { x: place.x + wide / 2, y: min(place.bottom, H - 2), s: 2 * BOWL.rx / wide };
		middle = { x: W / 2, y: (H - 110) / 2 };
		const { whale, tortoise, forest, page, outside } = worlds();
		views = [look(page, middle.x, middle.y, 1), look(forest, 0, -26, P), look(tortoise, 48, 46, P),
			look(whale, 48, 41, 3 * P), look(whale, 48, 54, P), look(outside, middle.x, middle.y, 1)];
		// The sketch: a rectangle for whatever has a background, a frame, a picture or words.
		sketch = [[0, 0, W, H, 'bg-dark']];
		const scroller = document.querySelector('.content-scroll');
		app.querySelectorAll('*').forEach((element) => {
			const first = scroller.contains(element) ? scroller.getBoundingClientRect().y : 0;
			const add = (x, y, w, h, ...ink) => w > 1 && min(y + h, H) > max(y, first) && sketch.push([x, max(y, first), w, min(y + h, H) - max(y, first), ...ink]);
			const { x, y, width, height } = element.getBoundingClientRect();
			const { visibility, backgroundColor, backgroundSize, boxShadow, color } = getComputedStyle(element);
			if (visibility === 'hidden') return;
			if (element.matches('.pair-arrow')) for (let n = 0; n < 6; n += 1) add(x + n * 4, y + (n < 3 ? 9 : (n - 3) * 4), 4, n < 3 ? 9 : 27 - (n - 3) * 8, 'value');
			else if (element.matches('.px-box')) add(x, y, width, height, 'bg-card', 'line-hover');
			// A button is its line, and the plate inside it is a pseudo-element. A field has both in its background.
			else if (element.matches('.px-button, .px-panel') && getComputedStyle(element, '::before').content !== 'none') add(x, y, width, height, getComputedStyle(element, '::before').backgroundColor, backgroundColor);
			else if (backgroundSize.startsWith('calc(100% - ')) add(x, y, width, height, getComputedStyle(element).getPropertyValue('--plate').trim(), backgroundColor);
			else add(x, y, width, height, element.src ? element : backgroundColor, /^(.+\)) 0px 0px 0px 2px inset/.exec(boxShadow)?.[1]);
			[...element.childNodes].filter((node) => node.nodeType === 3 && node.data.trim()).forEach((node) => {
				const words = document.createRange();
				words.selectNode(node);
				const at = words.getBoundingClientRect();
				add(at.x, at.y + at.height * 0.3, at.width, at.height * 0.42, color, 'words');
			});
		});
	}

	// ---------- When it moves ----------
	// The dialogue box stays with the player, at the bottom of the screen as in the games. It
	// is a copy, because the real one shrinks with the page.
	function moveBox() {
		const copy = scene.querySelector('.px-box');
		const way = min(1, max(0, depth) * 2.5);
		const [x, y] = [(W - home.width) / 2, aside ? 12 : H - copy.offsetHeight - 12 + max(0, depth - 4) * 400];
		copy.style.translate = `${round(home.x + (x - home.x) * way)}px ${round(home.y + (y - home.y) * way)}px`;
	}
	function copyBox() {
		const [before, copy] = [scene.querySelector('.px-box'), byId('update-dialogue').cloneNode(true)];
		copy.querySelector('.dialogue-actions').remove();
		copy.style.cssText = `margin: 0; width: ${home.width}px; min-height: ${W > 535 ? home.height : 76}px`;
		if (before) copy.firstElementChild.replaceWith(before.firstElementChild);  // A new picture would blink.
		before?.remove();
		scene.append(copy);
		moveBox();
	}
	function tick() {
		beat += 1;
		if (mode === 'work') depth = abs(goal - depth) < 0.004 ? goal : depth + max(-0.16, min(depth > 3.3 ? 0.03 : 0.16, (goal - depth) * 0.3));
		else if (show.length) depth = show.shift();
		else return settle(mode);
		draw();
		moveBox();
	}
	function run(next) {
		mode = next;
		timer = setInterval(tick, 70);
	}
	// The next bit of progress starts it again.
	function stop() {
		clearInterval(timer);
		[mode, timer, depth, goal] = ['rest', 0, 0, 0];
		scene.querySelector('.px-box')?.remove();
		measure();
		draw();
		late = NAP;
		drawBowl();
	}
	// How it stays: the bowl on the dialogue box, asleep, or awake and with half of its water spilled
	function settle(phase, slowly = phase === 'done') {
		[bowl.dataset.on, spilled] = [phase, phase === 'failed' ? 26 : 0];
		stop();
		if (!slowly) return;
		late = 0;
		timer = setInterval(doze, 70);
	}
	const resized = () => (['done', 'failed'].includes(mode) ? settle(mode, false) : stop());
	// Once the player has closed the pop-up with the result, or at once if there is none.
	function finish() {
		if (!['done', 'failed'].includes(mode) || timer || !scene.querySelector('.px-box') || !popup.classList.contains('hidden')) return;
		// It failed before anything moved.
		if (!depth) {
			settle(mode);
			return;
		}
		if (mode === 'done') {
			measure();
			// Slowly out of the bowl and on into the page, as calmly as a breath
			show = Array.from({ length: 54 }, (_, n) => {
				const way = ((n + 1) / 54) ** 1.15;
				return depth + way * way * (3 - 2 * way) * (5 - depth);
			});
		} else {
			// Back in like a rubber band, past Torterra, who didn't expect that.
			const far = depth > 0.9;
			views = far ? [...views.slice(0, 2), look(worlds().tortoise, 38, 60, 5 * P), camera()] : [views[0], camera()];
			show = [...(far ? [2.7, 2.4, 2.1, 2, 2, 2, 2, 2, 2, 2, 1.8, 1.5, 1.2, 1] : []), 0.84, 0.7, 0.57, 0.45, 0.34, 0.24, 0.15, 0.08, 0.03, -0.012, 0.006, -0.003, 0];
			depth = views.length - 1;
			// The jolt has spilled half of the water.
			[bowl.dataset.on, spilled] = [mode, 26];
			drawBowl();
		}
		run(mode);
	}
	const closed = new MutationObserver(finish);
	const repaint = new MutationObserver(() => {
		inks = {};
		drawBowl();
	});

	window.updateAnimations['developer-zoom'] = ({ view, phase, percent }) => {
		inks = {};
		if (!['source', 'current'].includes(view)) {
			if (!scene) return;
			stop();
			[closed, repaint].forEach((observer) => observer.disconnect());
			bowl.remove();
			removeEventListener('resize', resized);
			app.removeAttribute('style');
			scene.remove();
			scene = null;
			return;
		}
		if (!scene) {
			scene = Object.assign(document.createElement('div'), { className: 'zoom', innerHTML: '<canvas></canvas>' });
			scene.setAttribute('aria-hidden', 'true');
			document.body.append(scene);
			pen = scene.firstChild.getContext('2d');
			bowl = Object.assign(document.createElement('canvas'), { className: 'zoom-bowl', ariaHidden: 'true' });
			repaint.observe(document.documentElement, { attributeFilter: ['data-theme'] });
			repaint.observe(document.body, { attributeFilter: ['class'] });
			closed.observe(popup, { attributes: true, attributeFilter: ['class'] });
			addEventListener('resize', resized);
			stop();
		}
		if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
			// Only the last picture: the bowl on the dialogue box.
			if (['installing', 'done', 'failed'].includes(phase)) settle(phase, false);
		} else if (phase === 'installing') {
			if (mode !== 'work') {
				delete bowl.dataset.on;
				spilled = 0;
				stop();
				run('work');
			}
			// It lingers at every view. While the length is unknown, it only leans back a little.
			const from = max(0, STOPS.findIndex((stop) => stop >= percent) - 1);
			const way = (percent - STOPS[from]) / (STOPS[from + 1] - STOPS[from]);
			goal = percent === null ? max(goal, 0.12) : from + way - sin(way * 2 * Math.PI) / 8;
			copyBox();
		} else if (!['done', 'failed'].includes(phase)) {
			delete bowl.dataset.on;
			if (mode !== 'rest' || timer) stop();
		} else if (mode === 'work') {
			clearInterval(timer);
			[mode, timer] = [phase, 0];
			if (phase === 'done') depth = max(3.5, depth);
			draw();
			copyBox();
			queueMicrotask(finish);  // The page opens the pop-up right after this.
		}
	};
})();
