// Pre-release: the feature freeze. The window freezes over from its corners, exactly as
// far as the install is, and next to it a Lickitung is less and less able not to lick it. In the end
// it thaws back into its corners, and Lickitung sits in a puddle with the last piece of ice.
(() => {
	'use strict';
	const PACE = 70;  // Milliseconds from one picture to the next
	const CELL = 2;  // Pixels of the window in one square of ice
	const LAST = { done: 66, failed: 46 };  // The endings, in pictures
	const [SEAT, LOLLY] = [6, 17];  // How deep it sits in the puddle, and the height of the last piece of ice
	// The sprite has its tongue out. These parts are painted over it in its own colors, taken from these
	// places: the body behind the tongue, then a mouth and eyes. Each part has its place and its rows,
	// where a number repeats the letter before it, _ leaves the sprite and . makes a hole.
	const COLORS = { a: [46, 25], b: [42, 25], c: [44, 24], d: [33, 42], e: [39, 25], f: [48, 44], g: [34, 27], h: [41, 39], i: [39, 24], j: [46, 50], k: [42, 33], m: [32, 71], n: [33, 31] };
	const PARTS = {
		body: [1, 13, '_10ab_5b6__c _11b11aa _9cac_b7aaccaa _14c6__a4 _10cab7a7 _11cab4a5ia3 _11c_ia6iia4 _11baggcci4a4 _10b4a10 _9b4a8 _8aabba9_f3 _7a6ca5f6 _6a5cca3f7 _6c7aaf5 _5.6caaf5'
			+ ' _4.6caaf6_3j3 _4.6caf7__jj _3.6caaf6__jj _3.6caf7_j3_bb __.7caf7_jj__b __.7caf6_j3bb _.8ciaf5_jjb _.8cia6_4a _.7cgiia5_4a3bb .7cgbbgiaf6jj .6cgb3agf4_4j .5cgbeebaagff_5j'
			+ ' .5cgbeebbagaf .5cab5agaa_a .5cab4aagaa .5caabba3gf_a_4ff _.4cia6gff _.5cia5giff __.4ciia3gi_3f5 _3.4cci3gc_5i3 _5.6'],
		full: [4, 12, '_4cc __ccaabb_12bba_3c _cabbe3_11b4_3c _cabe4bb_8b6__c cabbeebbcbb__bb__ab6__c cab7cc__cc_b8__c caab7_4b10__c _caa__b16__ic __ccaabb_b11_3ic _4c3a4_b4_4iic _6c4ii_3i4cc'
			+ ' _7aa_c9aa_fa'],
		open: [10, 13, '_ga_5ac5 __ca4ccg6 .ca_c3g9c __g13c _.cg11c __.cg9c __g_cig6c _8c4i'],
		frown: [11, 13, '_12a__a _12b_a caa_3c5bba _3bb_b5_c _ca_c_4b3_c _7b'],
		wide: [11, 5, '_13g4 _12gn4g _c_10gn4g cnnc_8gcn3g cncc_8gn_nng _cc_10gg_g'],
		happy: [12, 7, '_13bb _c_10b__b bbc_10bbc _b_11bb'],
		tight: [11, 7, '_13ccb __b_10bb_c bbcc_9bb_c _cb_10c_b'],
		sad: [12, 6, '_12a4 _12a4 aa_10c__c _c_10gc _13g'],
		cap: [14, 0, '_5n7 _3n11 _n15 n4mn5mn6 nnm__mn3m__mn4 m_5mnm_4mnm'],
	};
	// What it does while the ice comes closer: mouth, eyes and how far the tongue is out
	const TEMPTED = [
		[['shut'], ['shut'], ['shut'], ['shut'], ['shut', 'happy']],
		[['shut'], ['shut'], ['full', '', 12], ['full', '', 18], ['full', 'wide']],
		[['full'], ['full', 'tight'], ['full', 'wide', 34], ['full', 'wide', 46], ['full', 'tight']],
		[['full', 'tight'], ['full', 'wide', 70], ['full', 'happy', 96], ['full', 'wide'], ['full', 'tight']],
	];
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const modal = document.getElementById('update-modal');
	const sprite = new Image(), looks = new Map();
	const watched = new MutationObserver(run), changed = new MutationObserver(again), resized = new ResizeObserver(again);
	let scene = null, timer = 0, soon = 0, later = 0, beat = 0, reach = 0;
	let phase = '', ending = '', level = 0, goal = 0, frame = 0;
	const mix = (from, to, part) => from + (to - from) * part;
	const luck = (n) => Math.abs(Math.sin(n * 12.9898) * 43758.5) % 1;
	const here = () => sprite.naturalWidth === 96 && !document.body.classList.contains('ankimon-sprites-hidden');
	const pen = (width, height, options) => Object.assign(document.createElement('canvas'), { width, height }).getContext('2d', options);
	const dab = (paper, color, x, y, wide = 1, high = 1) => {
		paper.fillStyle = scene.tints[color] || color;
		paper.fillRect(Math.round(x), Math.round(y), wide, high);
	};

	// The frost of the whole window: when each square freezes, in percent, and its color.
	function grow(w, h, ice, water, white) {
		const size = w * h, far = Math.hypot(w, h) / 2;
		const time = new Float32Array(size).fill(1e9), away = new Float32Array(size).fill(1e9);
		const twig = new Uint8Array(size), plate = new Uint8Array(size), ink = new Uint32Array(size);
		let seed = 11;
		const random = () => (seed = seed * 48271 % 2147483647) / 2147483647;
		// A stem has branches, and a branch has twigs. All of them stop at another frond.
		function frond(x, y, angle, length, start, order, id, bend = 0) {
			for (let step = 0; step < length; step += 1) {
				x += Math.cos(angle);
				y += Math.sin(angle);
				angle += bend;
				const at = Math.floor(y) * w + Math.floor(x), gap = order === 3 ? 5 : 3, part = step / length;
				if (x < 0 || y < 0 || x >= w || y >= h || (twig[at] && plate[at] !== id)) return;
				if (id > 20 || start + step < time[at]) [time[at], away[at], twig[at], plate[at]] = [start + step, 0, order, id];
				if (order === 1 || step % gap !== 1) continue;
				const side = step % (2 * gap) === 1 ? 1 : -1;
				const long = order === 3 ? far * 0.24 * Math.sin(Math.PI * (0.1 + 0.9 * part)) * (0.6 + 0.6 * random()) : (1 - part) * Math.min(9, length / 3);
				frond(x, y, angle + side * 0.95, long, start + step, order - 1, id, -side * 0.006);
			}
		}
		// In each corner one goes to the middle, and two more start farther along either edge.
		[[0, 0], [w - 1, h - 1], [w - 1, 0], [0, h - 1]].forEach(([x, y], corner) => {
			[[0, 0, 0.75], [0.17, 0, 1.15], [0, 0.24, 0.3], [0.34, 0, 1.3], [0, 0.44, 0.15]].forEach(([across, down, slope], n) => {
				const lean = slope + 0.3 * (random() - 0.5);
				frond(Math.abs(x - w * across), Math.abs(y - h * down), Math.atan2((y ? -1 : 1) * Math.sin(lean), (x ? -1 : 1) * Math.cos(lean)),
					far * (0.5 + 0.4 * random()), across * w + down * h, 3, 1 + corner * 5 + n, (random() - 0.5) * 0.012);
			});
		});
		// Between them the ice is a film that spreads from the fronds, a little unevenly.
		for (const way of [1, -1]) {
			for (let n = w; n < size; n += 1) {
				const at = way > 0 ? n : size - 1 - n;
				for (const [back, cost] of [[1, 1], [w, 1], [w + 1, 1.4], [w - 1, 1.4]]) {
					const from = at - way * back, later = time[from] + cost * (1.2 + random());
					if (later < time[at]) [time[at], away[at], plate[at]] = [later, away[from] + cost, plate[from]];
				}
			}
		}
		// Ice flowers open where there is room.
		for (let n = 0, id = 21; n < size / 2500; n += 1) {
			const x = Math.floor(random() * w), y = Math.floor(random() * h), room = away[y * w + x], start = time[y * w + x], turn = random();
			for (let arm = 0; room > 16 && arm < 6; arm += 1) frond(x, y, turn + arm * Math.PI / 3, Math.min(26, room), start, 2, id);
			id += room > 16 ? 1 : 0;
		}
		// The front has splinters. At 30 percent, 30 percent of the window is frozen.
		const counts = new Uint32Array(8000), slot = (at) => Math.min(7999, Math.floor(time[at] * 2500 / far));
		for (let at = 0; at < size; at += 1) {
			const x = at % w, y = (at - x) / w;
			if (!twig[at]) time[at] += 16 * ((x + 2 * y) / 37 % 1) + 11 * ((x - 2 * y + 2 * h) / 23 % 1);
			counts[slot(at)] += 1;
		}
		counts.forEach((count, n) => { counts[n] = count + (counts[n - 1] || 0); });
		const color = (from, to, part, alpha) => [alpha * 255, ...[2, 1, 0].map((n) => mix(from[n], to[n], part))].reduce((all, one) => (all << 8 | one) >>> 0, 0);
		const twigs = [0, color(water, white, 0.5, 0.6), color(ice, white, 0.6, 0.75), color(ice, white, 1, 0.92)];
		const films = [0, 1, 2, 3, 4].map((n) => [0.4, 0.5].map((alpha) => color(n ? ice : white, water, n ? 0.25 + n / 9 : 0.4, alpha)));
		for (let at = 0; at < size; at += 1) {
			time[at] = counts[slot(at)] / size * 100;
			const grain = (at % w % 2 * 2 + Math.floor(at / w) % 2 * 3) % 4 / 4;
			const seam = plate[at] !== plate[at + 1] || plate[at] !== (plate[at + w] ?? plate[at]);
			ink[at] = twigs[twig[at] || (seam ? 2 : 0)] || films[Math.min(4, Math.floor(away[at] / 4 + grain))][time[at] < 45 + 20 * grain ? 1 : 0];
		}
		return { time, twig, ink, rim: color(ice, water, 0.7, 0.9), shine: twigs[3], thinner: [0, color(ice, water, 0.6, 0.3), color(ice, water, 0.5, 0.14)] };
	}

	// The words of the page with their lines, except in the dialogue box.
	function words() {
		const nodes = document.createTreeWalker(document.querySelector('.app-container'), NodeFilter.SHOW_TEXT), range = document.createRange(), found = [];
		while (nodes.nextNode()) {
			range.selectNodeContents(nodes.currentNode);
			const rect = range.getBoundingClientRect(), text = nodes.currentNode.data.trim(), element = nodes.currentNode.parentElement;
			if (rect.width && text && !element.closest('#update-dialogue, option')) found.push({ element, text, rect, lines: [...range.getClientRects()] });
		}
		return found;
	}
	// Toward words and controls the ice gets thinner, and over them it is clear as glass (2), so
	// that the page can be read all the way.
	function thinIce(w, h, top) {
		const thin = new Uint8Array(w * h);
		const parts = [...document.querySelectorAll('.app-logo, .nav-chevron, .px-nav img, .px-tab, #github-link, #section-select, .px-badge, .px-link, .pair-arrow, .px-stepper > *, .px-switch, .custom-select-trigger')];
		const areas = [...words().flatMap(({ element, lines }) => lines.map((rect) => [element, rect])), ...parts.map((element) => [element, element.getBoundingClientRect()])];
		areas.filter(([, rect]) => rect.width).forEach(([element, rect]) => {
			// Only the right end of a switch has a picture in it.
			const left = (element.matches('.px-switch') ? Math.max(rect.left, rect.right - 36) : rect.left) / CELL, right = rect.right / CELL, high = rect.top / CELL, low = rect.bottom / CELL;
			const first = element.closest('.content-scroll') ? Math.round(top / CELL) : 0;
			for (let y = Math.max(first, Math.floor(high) - 9); y < Math.min(h, low + 9); y += 1) {
				for (let x = Math.max(0, Math.floor(left) - 9); x < Math.min(w, right + 9); x += 1) {
					const away = Math.hypot(Math.max(left - x, x - right, 0), Math.max(high - y, y - low, 0));
					const near = away + 1.3 * Math.sin(x / 3 + y / 5) + Math.sin(x / 7 - y / 2) + (x % 2 * 2 + y % 2 * 3) % 4 / 2;
					thin[y * w + x] = Math.max(thin[y * w + x], away < 1 || near < 2.5 ? 2 : near < 6 ? 1 : 0);
				}
			}
		});
		return thin;
	}

	// Where everything is now: what stays free of ice, the icicles, and Lickitung's place.
	function place() {
		if (!scene) return;
		const { ice, stage } = scene, w = Math.ceil(innerWidth / CELL), h = Math.ceil(innerHeight / CELL);
		const rects = (selector) => [...document.querySelectorAll(selector)].map((element) => element.getBoundingClientRect()).filter((rect) => rect.width);
		const cells = (rect, more) => [rect.left - more, rect.top - more, rect.right + more, rect.bottom + more].map((side) => Math.round(side / CELL));
		if (ice.canvas.width !== w || ice.canvas.height !== h) {
			if (ending) frame = 99;  // The rest of a show would not fit.
			Object.assign(ice.canvas, { width: w, height: h });
			scene.frost = null;
		}
		if (!scene.frost && (phase === 'installing' || ending === 'done')) {
			['ice', 'water', 'white'].forEach((color, n) => dab(ice, color, n, 0));
			const { data } = ice.getImageData(0, 0, 3, 1);
			scene.frost = grow(w, h, data.slice(0, 3), data.slice(4, 7), data.slice(8, 11));
		}
		const [{ top }] = rects('.content-scroll'), [box] = rects('#update-dialogue'), [github] = rects('#github-link');
		const [title] = rects('#section-title, #section-select'), sides = rects('.side'), tabs = rects('.section-tabs .px-tab').pop() || title;
		// The dialogue box never freezes. The focus and the page's row melt holes of their own, and the
		// gold cursor that hangs to the left of a name is part of them.
		const hole = cells(box, 0), melted = [...document.querySelectorAll(':focus-visible, .current .px-name')].map((element) => {
			const { left, top: from, right, bottom } = element.getBoundingClientRect(), cursor = parseFloat(getComputedStyle(element, '::before').left) || 0;
			return cells({ left: left + Math.min(0, cursor), top: from, right, bottom }, 5);
		});
		hole[1] = Math.max(hole[1], Math.round(top / CELL));
		scene.holes = [hole, ...melted].filter(([, from, , to]) => to > from);
		const thin = scene.thin = scene.frost && thinIce(w, h, top);
		const edges = [[{ left: 0, right: innerWidth, bottom: 0 }, 26], ...rects('#github-link, #section-title, .sidebar-header, [aria-current="true"]').map((rect) => [rect, 10]),
			...[...sides.map((rect) => [rect, 7]), [box, 22]].filter(([rect]) => rect.bottom > top)];
		scene.icicles = scene.frost && edges.flatMap(([rect, long], edge) => {
			const row = [], y = Math.round(rect.bottom / CELL);
			for (let x = Math.round(rect.left / CELL) + 3; y < h && x < rect.right / CELL - 3; x += 4 + Math.floor(luck(row.length + edge * 9) * 97 % 9)) {
				// It ends above the next words.
				let full = 3 + Math.floor(luck(row.length + edge * 70) ** 2 * long);
				for (let down = 0; down < full; down += 1) if ([-2, 0, 2].some((side) => thin[(y + down) * w + x + side] > 1)) full = down;
				row.push({ x, y, long: full, when: scene.frost.time[Math.max(0, y - 1) * w + x] });
			}
			return row;
		});
		// It stands on the panels, beside the tabs. Without its picture there is only a very long tongue from outside.
		const ledge = Math.max(sides[0].top, top), pixel = github.left - tabs.right >= 114 && ledge >= 104 ? 2 : 1;
		const seat = Math.round((pixel > 1 ? github.left : sides[1].right - 4) / pixel) - 58, width = Math.ceil(innerWidth / pixel);
		Object.assign(stage.canvas, { width, height: Math.ceil(innerHeight / pixel) });
		ice.canvas.style.width = `${w * CELL}px`;
		stage.canvas.style.width = `${width * pixel}px`;
		Object.assign(scene, { pixel, width, wet: seat + 30, home: here() ? seat : width - 12, feet: Math.round(ledge / pixel), drawn: -1, gone: sides[0].top < top - 24,
			pin: [(title.left + title.width * 0.7) / innerWidth, (title.top + title.height * 0.55) / innerHeight] });
		draw();
	}

	// `front` is how far it is frozen now, in percent. `thaws` counts the pictures since the ice broke into round
	// lumps, which slide off in their own time.
	function drawIce(thaws, front) {
		const { ice, frost: { time, ink, rim, shine, thinner }, thin, holes, icicles } = scene, { width: w, height: h } = ice.canvas;
		const picture = ice.createImageData(w, h), out = new Uint32Array(picture.data.buffer), falls = [];
		for (let at = 0; at < out.length; at += 1) {
			if (time[at] > front) continue;
			if (!thaws) {
				out[at] = thinner[thin[at]] || ink[at];
				continue;
			}
			const x = at % w, y = (at - x) / w, across = x + 40 + 9 * Math.sin(y / 11) + 5 * Math.sin(y / 4), down = y + 36 + 9 * Math.sin(x / 13) + 4 * Math.sin(x / 5);
			const id = Math.floor(across / 40) * 99 + Math.floor(down / 36);
			const left = Math.max(9 + id % 8, 34 - 2.5 * thaws) - Math.hypot(across % 40 - 20, down % 36 - 18);
			falls[id] ??= Math.floor(Math.max(0, thaws - 3 - luck(id) * 11) ** 2 * 0.9) * w;
			if (left > 0) out[at + falls[id]] = left > 2 ? thinner[thin[at]] || ink[at] : at % 5 ? rim : shine;
		}
		ice.putImageData(picture, 0, 0);
		icicles.forEach(({ x, y, long, when }, index) => {
			const now = Math.round(long * Math.min(1, (front - when) / 25)), fall = Math.max(0, thaws - luck(index) * 11) ** 2 * 1.6;
			for (let row = 0; row < now; row += 1) {
				const half = Math.round(Math.min(3, 1 + long / 7) * (1 - row / now));
				dab(ice, 'ice', x - half, y + row + fall, 2 * half + 1);
				if (half) dab(ice, 'water', x + half, y + row + fall);
				dab(ice, 'white', x - half, y + row + fall, half > 1 ? 2 : 1);
			}
		});
		holes.forEach(([left, top, right, bottom]) => ice.clearRect(left, top, right - left, bottom - top));
	}

	// One look of Lickitung, painted once. It only copies the sprite, as a page from a file may not read it.
	function look(parts) {
		const name = parts.join();
		if (looks.has(name)) return looks.get(name);
		const paper = pen(58, 56);
		paper.imageSmoothingEnabled = false;
		paper.drawImage(sprite, -20, -22);
		parts.filter((part) => PARTS[part]).forEach((part) => PARTS[part][2].split(' ').forEach((row, line) => {
			let [x, y] = PARTS[part];
			for (const [, letter, count = 1] of row.matchAll(/(\D)(\d+)?/g)) {
				if (letter !== '_') paper.clearRect(x, y + line, count, 1);
				if (COLORS[letter]) paper.drawImage(sprite, ...COLORS[letter], 1, 1, x, y + line, count, 1);
				x += Number(count);
			}
		}));
		looks.set(name, paper.canvas);
		return paper.canvas;
	}
	// Draws it, leaning back if it has to, and tells where its mouth is.
	function lickitung(x, feet, parts, lean = 0, flip = false) {
		const { stage } = scene;
		stage.save();
		stage.translate(Math.round(x) + (flip ? 58 : 0), feet - 54);
		if (flip) stage.scale(-1, 1);
		for (let row = 0; here() && row < 56 - Math.max(0, feet - scene.feet); row += 1) stage.drawImage(look(parts), 0, row, 58, 1, Math.round((54 - row) * lean), row, 58, 1);
		stage.restore();
		return [Math.round(x + 18 + 36 * lean), feet - 37];
	}
	// The tongue is a row of upright strips, thinner in the middle when it is pulled long.
	function tongue([x, y], [toX, toY], sag) {
		const { stage } = scene, long = Math.round(x - toX);
		stage.imageSmoothingEnabled = false;
		[['c', 1, 'black'], ['h', 0, 'fire'], ['d', -1.6, 'psychic'], ['h', -9, 'fire']].forEach(([letter, more, instead]) => {
			for (let step = letter === 'c' ? 4 : 0; step <= long + 6 + more; step += 1) {
				const part = Math.min(1, step / long), end = Math.max(0, step + 1 - long - more) / 7;
				const wide = mix(5, 7, part ** 3) - Math.min(2.6, long / 150) * Math.sin(Math.PI * part) ** 0.5 + more;
				const half = Math.max(0.5, wide * Math.sqrt(Math.max(0, 1 - end * end)));
				const top = Math.round(mix(y, toY, part) + 4 * sag * part * (1 - part) - half - (more < 0 ? 0.6 : 0));
				if (here()) stage.drawImage(sprite, ...COLORS[letter], 1, 1, x - step, top, 1, Math.round(2 * half));
				else dab(stage, instead, x - step, top, 1, Math.round(2 * half));
			}
		});
	}

	// The ice with the page's print in it: its frames and words, and a hole for the dialogue box.
	function castSheet(scale) {
		const { ice, holes: [box], tints } = scene, small = scale < 0.4, size = (value) => Math.round(value * scale);
		const paper = pen(Math.ceil(innerWidth * scale), Math.ceil(innerHeight * scale)), { width, height } = paper.canvas;
		if (small) dab(paper, 'ice', 0, 0, width, height);
		paper.drawImage(ice.canvas, 0, 0, width, height);
		paper.strokeStyle = paper.fillStyle = tints.water;
		paper.textBaseline = 'middle';
		document.querySelectorAll('.side, .sidebar, #github-link, .px-nav[aria-current="true"], .px-tab img, .px-switch').forEach((element) => {
			const rect = element.getBoundingClientRect();
			if (rect.width) paper.strokeRect(size(rect.left) + 0.5, size(rect.top) + 0.5, size(rect.width) - 1, size(rect.height) - 1);
		});
		words().forEach(({ element, text, rect }) => {
			const { fontWeight, fontSize, fontFamily } = getComputedStyle(element);
			paper.font = `${fontWeight} ${parseFloat(fontSize) * scale}px ${fontFamily}`;
			if (small) paper.fillRect(size(rect.left), size(rect.top + rect.height * 0.35), size(rect.width), Math.max(1, size(rect.height * 0.4)));
			else paper.fillText(text, rect.left * scale, (rect.top + rect.height / 2) * scale, rect.width * scale);
		});
		const [left, top, right, bottom] = box.map((side) => size(side * CELL));
		paper.clearRect(left, top, right - left, bottom - top);
		if (small) paper.strokeRect(0.5, 0.5, width - 1, height - 1);
		dab(paper, 'white', 0, 0, width - 1);
		dab(paper, 'white', 0, 0, 1, height - 1);
		return paper.canvas;
	}
	function drawSheet(sheet, [x, y], turn, scale, [across, down]) {
		const { stage } = scene;
		stage.save();
		stage.imageSmoothingEnabled = false;
		stage.translate(Math.round(x), Math.round(y));
		stage.rotate(turn);
		stage.scale(scale, scale);
		stage.drawImage(sheet, -Math.round(across * sheet.width), -Math.round(down * sheet.height));
		stage.restore();
	}
	// Splinters fly off, and fall.
	function chips(x, y, n, wide, high) {
		for (let chip = 0; chip < 8 + high / 3; chip += 1) {
			dab(scene.stage, chip % 3 ? 'ice' : 'white', x + (luck(chip + 1) - 0.5) * (wide + 14 * n), y + luck(chip + 50) * high + (chip % 5 - 3) * 2 * n + 2 * n * n, 2 + chip % 3, 1 + chip % 3);
		}
	}
	// Cracks run from the title over the whole window, but not over the dialogue box.
	function cracks([x, y], part) {
		const { stage, holes, pixel, width } = scene;
		for (let ray = 0; ray < 9; ray += 1) {
			for (let step = 0, atX = x, atY = y, angle = 0; step < part * width * 0.8; step += 1) {
				if (step % 11 === 0) angle = ray * 0.7 + 0.2 + (luck(step + ray * 7) - 0.5) * 2;
				atX += Math.cos(angle);
				atY += Math.sin(angle);
				dab(stage, 'water', atX + 1, atY + 1);
				dab(stage, 'white', atX, atY, step < 60 ? 2 : 1);
			}
		}
		holes.map((hole) => hole.map((side) => side * CELL / pixel)).forEach(([left, top, right, bottom]) => stage.clearRect(left, top, right - left, bottom - top));
	}

	// It keeps its tongue in its mouth, more or less.
	function tempted() {
		const { pixel, pin, home, feet } = scene;
		const [mouth, eyes = '', out = 0] = TEMPTED[Math.min(3, Math.floor(level / 25))][still.matches ? 0 : Math.floor(beat / 5) % 5];
		reach = Math.round(mix(reach, out * 2 / pixel, 0.5));
		const licks = reach > 3, shake = level > 75 && !licks ? beat % 2 : 0;
		const from = lickitung(home + shake, feet, ['body', licks ? 'open' : mouth, level > 60 ? 'cap' : '', eyes]);
		const slope = (pin[1] * innerHeight / pixel - from[1]) / (home - pin[0] * innerWidth / pixel);
		if (licks) tongue(from, [from[0] - 6 - reach, from[1] + 5 + reach * slope + 3 * Math.sin(beat)], reach / 9);
	}

	const tiny = () => Math.sqrt(33000 / (innerWidth * innerHeight)) * (scene.pixel > 1 ? 1 : 0.7);
	// Done: it licks the title, is stuck, pulls, and takes the whole sheet of ice along. That melts on its tongue.
	function takeAway() {
		const { pixel, feet, home, pin, width } = scene, n = frame;
		const title = [pin[0] * innerWidth / pixel, pin[1] * innerHeight / pixel];
		const scale = tiny();
		scene.sheet ||= castSheet(1 / CELL);
		scene.small ||= castSheet(scale / pixel);
		// The sheet hangs by the title, so its middle comes to be under the tongue.
		const { width: wide, height: high } = scene.small;
		const hang = Math.PI / 2 - Math.atan2(high * (0.5 - pin[1]), wide * (0.5 - pin[0]));
		const size = here() ? mix(1, LOLLY / high, Math.max(0, Math.min(1, Math.floor((n - 30) / 2) / 12))) : 1;
		const room = (wide * (1 - pin[0]) * Math.cos(hang) + high * pin[1] * Math.sin(hang)) * size + 6;
		// Three tugs, each to a new place and a little back, and then it hops home. A tongue alone just goes.
		const tug = Math.floor((n - 8) / 4), strain = (n - 8) % 4, hop = Math.max(0, n - 33), edge = Math.max(home, width - 62);
		const x = n < 8 ? home : n < 20 ? mix(home, edge, Math.min(1, (tug + [0.3, 1.1, 1.2, 1][strain]) / 3)) : here() ? mix(edge, home, Math.min(1, hop / 9)) : edge + hop * (room + wide + 20) / 11;
		if (n > 54) return resting(n === 60 || n === 61 ? 'wide' : 'happy');
		const lean = n < 8 || n > 23 ? 0 : n < 20 ? [0.06, 0.3, 0.36, 0.2][strain] : 0.42 - (n - 20) * 0.1;
		const eyes = n < 4 || n === 7 || (n > 19 && n < 25) ? 'wide' : n < 7 || n > 24 ? 'happy' : strain === 3 ? 'wide' : 'tight';
		const floor = feet - (hop < 9 && hop % 2 * 4) + Math.max(0, Math.min(SEAT, n - 44)), from = [Math.round(x + 18 + 36 * lean), floor - 37];
		const out = Math.min(1, (n + 1) / 4), way = Math.max(0, Math.min(1, (n - 20) / 7));
		let tip = [mix(from[0], title[0], out), mix(from[1], title[1], out)];
		if (n < 20) cracks(title, (n - 8) / 11);
		else {
			tip = [mix(title[0], from[0] - room, way), mix(title[1], from[1] + 10, way) - 12 * Math.sin(Math.PI * way)];
			const swing = way < 1 ? 1.35 * hang * way * way - 0.25 * Math.sin(way * 3) : hang * (1 + 0.35 * Math.cos((n - 27) * 0.9) * 0.86 ** (n - 27));
			const now = mix(1, scale, way ** 0.6);
			drawSheet(way < 0.5 ? scene.sheet : scene.small, tip, swing, way < 0.5 ? now * CELL / pixel : now / scale * size, pin);
			if (n < 30) chips(width / 2, 0, n - 19, width, 90);
		}
		lickitung(x, floor, ['body', 'open', eyes], lean);
		tongue(from, tip, n < 8 ? 12 : n < 20 ? [6, 0, 0, 3][strain] + (n % 2 ? 2 : -2) : way < 1 ? 4 : 6 * size);
		if (n === 3 || n === 4) chips(...title, n - 2, 0, 0);
		if (here() && n > 32 && n % 3) drop(tip[0] + n * 7 % 9 - 4, Math.min(feet - 4, tip[1] + 30 * size + n % 3 * 12));
		puddle(n - 36);
	}
	// It sits in what is left of the ice, with one piece to lick.
	function resting(eyes) {
		const { home, feet, pixel } = scene;
		scene.small ||= castSheet(tiny() / pixel);
		lickitung(home, feet + SEAT, [eyes]);
		if (here()) drawSheet(scene.small, [home + 8, feet - 9], 0.2, LOLLY / scene.small.height, [0.5, 0.5]);
		puddle(99);
	}

	function drop(right, down) {
		dab(scene.stage, 'water', right + 1, down, 1, 4);
		dab(scene.stage, 'water', right, down + 1, 3, 2);
	}
	// Failed: a thaw. One drip lands on the tongue that was out already, and it stays there, sadly.
	function thaw() {
		const { home, feet, wet } = scene, n = frame;
		lickitung(home, feet + Math.max(0, Math.min(SEAT, n - 28)), n < 16 ? [] : ['body', n > 22 ? 'frown' : n % 4 < 2 ? 'full' : 'shut', n > 22 && (n < 38 || n > 40) ? 'sad' : 'happy']);
		puddle(n);
		if (here() && n > 8 && n < 16) drop(wet - 21, mix(-6, feet - 26, (n - 8) / 7));
		if (here() && n === 16) [[-6, -4], [4, -5], [-1, -8]].forEach(([right, up]) => drop(wet - 21 + right, feet - 24 + up));
	}
	// It lies on the edge of the panel, behind Lickitung and in front of it. Without Lickitung an ice cube melts in it.
	function puddle(n) {
		const { stage, wet, feet } = scene, wide = 38 * Math.min(1, n / 18), y = feet - 12 - 8 * Math.max(0, 18 - n);
		if (n < 1) return;
		if (!here()) [['water', 0, 15], ['ice', 1, 13], ['white', 2, 4]].forEach(([color, edge, size]) => dab(stage, color, wet - 8 + edge, y + edge, size, size));
		const line = (color, x, row, long, alpha = 1) => {
			Object.assign(stage, { globalAlpha: alpha, globalCompositeOperation: row < 1 ? 'destination-over' : 'source-over' });
			dab(stage, color, wet + x, feet + row, long);
		};
		if (n > 17) [[-24, 1, 8], [13, 2, 11], [22, -1, 7]].forEach(([x, row, long]) => line('ice', x, row, long));
		for (let row = -3; row < 4; row += 1) {
			const half = Math.round(wide * Math.sqrt(1 - (row / 3.6) ** 2) + Math.sin(row * 2)), rim = Math.abs(row) === 3 ? half : 2;
			[-half, half - rim].forEach((x) => line('water', x, row, rim));
			line('water', rim - half, row, 2 * (half - rim), 0.5);
		}
		Object.assign(stage, { globalAlpha: 1, globalCompositeOperation: 'source-over' });
	}

	function draw() {
		const { stage, ice, home, feet } = scene, over = frame > LAST[ending], thaws = ending === 'failed' ? frame : 0;
		const cold = thaws > LAST.failed ? 0 : level;
		// When the sheet of ice is off, there is still frost. It goes back the way it came.
		const melted = ending === 'done' ? Math.max(0, Math.min(1, (frame - 19) / 38)) : 0, front = mix(cold, innerWidth > 535 ? 7 : 3, melted ** 1.25);
		stage.clearRect(0, 0, stage.canvas.width, stage.canvas.height);
		if (scene.drawn !== front + thaws * 1000) {
			scene.drawn = front + thaws * 1000;
			if (cold) drawIce(thaws, front);
			else ice.clearRect(0, 0, ice.canvas.width, ice.canvas.height);
			ice.canvas.style.opacity = melted ? 1 - 0.55 * melted : '';
			scene.root.classList.toggle('solid', cold > 70 && !melted);
		}
		if (over && scene.gone) return;  // The panel is scrolled away, and so is what sits on it.
		if (over) {
			if (ending === 'done') resting('happy');
			else {
				lickitung(home, feet + SEAT, ['body', 'frown', 'sad']);
				puddle(99);
			}
		} else if (ending && frame) (ending === 'done' ? takeAway : thaw)();
		else if (ending === 'failed') lickitung(home, feet, ['wide']);
		else tempted();
	}
	function tick() {
		beat += 1;
		if (level < goal) level = Math.min(goal, level + Math.max(0.6, (goal - level) / 5));
		else if (ending && modal.classList.contains('hidden')) frame += 1;
		else if (ending) stop();  // Until the player has closed the result
		if (frame > LAST[ending]) stop();
		draw();
	}
	function stop() {
		clearInterval(timer);
		timer = 0;
	}
	function run() {
		if (!scene || timer) return;
		if (still.matches) {
			level = goal;
			if (ending && modal.classList.contains('hidden')) frame = 99;
		} else if (level < goal || phase === 'installing' || frame <= LAST[ending]) timer = setInterval(tick, PACE);
		draw();
	}

	// Many changes at once are one new look at the page.
	function again() {
		cancelAnimationFrame(soon);
		clearTimeout(later);
		// Frost for another size takes a moment to grow. At rest it waits until the window has its new size.
		if (frame > LAST[ending] && scene.ice.canvas.width !== Math.ceil(innerWidth / CELL)) later = setTimeout(place, 200);
		else soon = requestAnimationFrame(place);
	}
	function build() {
		const root = Object.assign(document.createElement('div'), { className: 'freeze', ariaHidden: 'true' });
		const ice = pen(1, 1, { willReadFrequently: true }), stage = pen(1, 1), quit = new AbortController(), { signal } = quit;
		root.append(ice.canvas, stage.canvas);
		document.body.append(root);
		const tints = Object.fromEntries(['ice', 'water', 'fire', 'psychic'].map((name) => [name, getComputedStyle(root).getPropertyValue(`--type-${name}`)]));
		scene = { root, ice, stage, tints, quit };
		['focusin', 'focusout', 'scroll'].forEach((name) => document.addEventListener(name, again, { capture: true, passive: true, signal }));
		addEventListener('resize', again, { signal });
		sprite.addEventListener('load', again, { signal });
		sprite.src = '../../user_files/sprites/front_default/108.png';
		document.querySelectorAll('.pair, #update-dialogue').forEach((part) => resized.observe(part));
		watched.observe(modal, { attributeFilter: ['class'] });
		changed.observe(document.body, { attributeFilter: ['class'] });  // Sprites can be hidden at any time.
		changed.observe(document.querySelector('.update-content'), { attributeFilter: ['class'], childList: true, subtree: true });
		place();
	}
	function clear() {
		stop();
		cancelAnimationFrame(soon);
		clearTimeout(later);
		watched.disconnect();
		changed.disconnect();
		resized.disconnect();
		scene?.quit.abort();
		scene?.root.remove();
		looks.clear();
		scene = null;
		phase = ending = '';
		level = goal = frame = 0;
	}

	function update({ view, phase: next, percent }) {
		if (view !== 'pre-release') return clear();
		const before = phase;
		phase = next;
		if (!scene) build();
		if (phase === 'done' || phase === 'failed') {
			if (before === phase) return;
			if (before !== 'installing') return clear();
			ending = phase;
			frame = 0;
			goal = phase === 'done' ? 100 : level;
			place();
		} else {
			ending = '';
			goal = phase === 'installing' ? percent || 0 : 0;
			level = before === phase ? Math.min(level, goal) : 0;
			frame = 0;
			if (before === phase) return run();
			beat = reach = 0;
			scene.sheet = scene.small = null;
			place();
		}
		run();
	}

	// Between two tabs the page still tells the old one's state for a moment. Only the last counts.
	let latest = null;
	window.updateAnimations['pre-release-freeze'] = (state) => {
		if (!latest) {
			queueMicrotask(() => {
				const state = latest;
				latest = null;
				update(state);
			});
		}
		latest = state;
	};
})();
