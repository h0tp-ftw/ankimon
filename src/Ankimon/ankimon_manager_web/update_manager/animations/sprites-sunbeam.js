// Sprites: late sun falls through a leaded window into the empty lower half of the page, and every
// pane is one of the new pictures. Its front edge stands under the end of the progress bar. For each
// picture the light jumps ahead, and Semolina, a heavy white cat, shuffles after the warm patch
// until the print lies on her fur. In the end the sun sets, and she sleeps on in the dark window with
// the last picture still on her. All of it is painted dot by dot on two canvases: what the light does
// to the page, and the window with the cat.
(() => {
	'use strict';
	// '3k' is kkk; '.' is an empty dot, or an empty row.
	const unpack = (rows) => rows.split(' ').map((row) => row.replace(/(\d+)(\D)/g, (_, count, sign) => sign.repeat(count)));
	// Her head from the front: outline k, fur w, shade s and d, line l, ear p, nose n, eye b and c.
	// The right ear is bent. The big one is for the floor, the small one for the dialogue box.
	const HEADS = [{
		wide: 22, middle: [10.5, 9], eyes: [3, 13, 8], tongue: [9, 14, 3],
		rows: unpack('..kk .kwwk10.4k .kwpwk7.kk4wkk .kwppw7k9wk .kwppw12wsssdk .kwpw12wsddddk .k14wwsddkk k19wk k20wk k20wk k20wk k20wk k8w3n9wk .k8wn9wk .k7wkwk8wk ..k16wk 3.kk12wkk 5.12k'),
		looks: { shut: unpack('. . l3.l .3l.'), glad: unpack('. . .3l. l3.l'), open: unpack('.3k. kbkbk kokbk .kbk.'), half: unpack('. 5k kbkbk .3k.') },
	}, {
		wide: 44, middle: [21.5, 18], eyes: [8, 27, 17], tongue: [19, 31, 5],
		rows: unpack('6.kk 5.kwwk 5.k3wk23.5k 5.k4wkk20.k5wkk 4.k7wk17.kk8wkk 4.kwwp5wk15.k11wk 4.kw3p5wk13.k3wll8wk 4.kw4p5wk12.k3wdl8wk 3.kww6p4wk10.k4wsll8sk 3.kww7p4w10k6wdl8sk 3.kww8p19wsll7sk 3.kww3ps4p3wswwswws10wdl7dk 3.kww4psp5wswwswws10wsll6dk 3.k3ws3ws6wswsws12wdll4dk 3.k4ws11ws14wsdlldllk 3.k32wsdllddk ..k34wsddsk ..k35wsswk .k40wk .k40wk .k40wk .k40wk .k40wk .k40wk .k40wk .k17w6n17wk .k17wnoo3n17wk ..k10ws6w4n7ws9wk ..k7ws10wll11ws6wk 3.k17wll17wk 4.k7ws5w3lww3l6ws6wk 5.kk30wkk 7.kk26wkk 9.4k18w4k'),
		looks: {
			shut: unpack('. . . . k7.k kk5.kk .3k.3k 3.3k'), glad: unpack('. . . 3.3k .3k.3k kk5.kk k7.k'),
			open: unpack('..5k .kk3bkk kkb3kbkk kboo3kbk kboo3kbk kbb3kbbk kcb3kbck .kk3ckk ..5k'), half: unpack('. . . 9k k7bk kbookkbbk kcbbkbbck .kcckcck ..5k'),
		},
	}];
	// How she lies: hip, middle and chest (x, y, radius), then points of the tail (5), of the near
	// front and hind leg and the far ones (3 each: joint, knee, paw), and the head. y is up.
	const POSES = {
		loaf: [-12, 10, 10.5, 0, 11.5, 11, 10, 9.5, 9, -18, 5, -21, 2.6, -15, 2.4, -8, 2.4, -1, 2.8, 9, 6, 13, 3, 17, 2.4, -9, 7, -4, 3.4, 2, 2.4, 9, 6, 15, 3, 20, 2.4, -9, 7, -4, 3.4, 2, 2.4, 18, 13],
		feel: [-12, 10, 10.5, 0, 11.5, 11, 10, 9.5, 9, -18, 4, -24, 2.6, -30, 2.4, -36, 3, -40, 6, 9, 6, 13, 3, 17, 2.4, -9, 7, -4, 3.4, 2, 2.4, 9, 6, 15, 3, 20, 2.4, -9, 7, -4, 3.4, 2, 2.4, 18, 13],
		crawl: [-11, 10.5, 10, 7, 9, 9, 20, 8.5, 8.5, -18, 5, -24, 3, -30, 2.4, -36, 3, -41, 6, 19, 6, 24, 3, 29, 2.4, -8, 7, -3, 3.4, 3, 2.4, 19, 6, 26, 3, 32, 2.4, -8, 7, -3, 3.4, 3, 2.4, 29, 12],
		back: [-12, 9.5, 10, 0, 10, 10.5, 11, 8.5, 8.5, -20, 4, -26, 2.6, -32, 2.4, -38, 2.6, -43, 4.5, 7, 13, 5, 20, 9, 22, -8, 13, -14, 20, -9, 25, 12, 13, 13, 20, 17, 21, -13, 12, -20, 18, -18, 24, 24, 8.5],
		reach: [-13, 10, 10.5, 0, 10.5, 10, 11, 8.5, 8.5, -21, 4, -27, 2.6, -33, 2.4, -38, 4, -40, 8, 12, 6, 22, 3, 31, 2.4, -10, 7, -5, 3.4, 1, 2.4, 11, 5, 16, 3, 21, 2.4, -10, 7, -5, 3.4, 1, 2.4, 19, 12],
		long: [-24, 9, 9, -5, 8.8, 8, 14, 8, 7.5, -32, 10, -38, 13, -42, 18, -41, 23, -37, 25, 17, 5, 28, 2.8, 38, 2.4, -25, 6, -34, 3, -42, 2.4, 17, 5, 30, 3.4, 42, 2.8, -25, 6, -36, 3.6, -46, 2.8, 24, 11],
		hump: [-6, 12, 9.5, 4, 14, 9, 14, 9, 8, -15, 11, -21, 9, -27, 7, -32, 8, -36, 12, 16, 6, 24, 3, 31, 2.4, -5, 8, -4, 4, -2, 2.4, 16, 6, 26, 3, 35, 2.4, -5, 8, -1, 4, 2, 2.4, 23, 13],
		bask: [-13, 10, 10.5, -1, 12, 10, 9, 14, 8.5, -21, 4, -27, 2.6, -33, 2.4, -38, 4, -40, 8, 10, 9, 14, 3.4, 21, 2.4, -10, 7, -5, 3.4, 1, 2.4, 10, 9, 18, 3.4, 26, 2.4, -10, 7, -5, 3.4, 1, 2.4, 15, 25],
		sit: [-11, 11, 11.5, -5, 17, 11.5, 4, 24, 8.5, -20, 4, -26, 2.6, -32, 2.4, -38, 3, -41, 6, 9, 17, 11, 9, 12, 2.4, -8, 7, -3, 3.6, 3, 2.4, 11, 17, 15, 9, 17, 2.4, -8, 7, -3, 3.4, 3, 2.4, 11, 34],
		lick: [-11, 11, 11.5, -5, 17, 11.5, 2, 22, 9, -20, 4, -26, 2.6, -32, 2.4, -38, 3, -41, 6, 8, 16, 10, 9, 12, 2.4, -8, 7, -3, 3.6, 3, 2.4, 10, 16, 14, 9, 17, 2.4, -8, 7, -3, 3.4, 3, 2.4, -3, 34],
		bow: [-12, 20, 9.4, 0, 16, 10, 12, 10, 8, -18, 23, -22, 28, -23, 34, -20, 39, -15, 41, 14, 8, 24, 3, 32, 2.4, -13, 16, -12, 8, -14, 2.4, 14, 8, 27, 3, 36, 2.4, -11, 16, -8, 8, -9, 2.4, 21, 14],
		walk: [-13, 17.5, 10, 0, 17.5, 11, 12, 18.5, 9, -20, 22, -25, 26, -28, 31, -27, 36, -23, 39, 12, 15, 13, 8, 14, 2.4, -13, 15, -11, 8, -14, 2.4, 14, 15, 18, 8, 20, 2.4, -12, 15, -6, 8, -7, 2.4, 22, 28],
		ball: [-5, 10, 10.5, 1, 11.5, 11, 6, 9.5, 9.5, -14, 6, -13, 2.8, -5, 2.5, 4, 2.6, 12, 5, 8, 6, 10, 3, 12, 2.4, -6, 7, -3, 3.4, 2, 2.4, 8, 6, 10, 3, 12, 2.4, -6, 7, -3, 3.4, 2, 2.4, 10, 12],
	};
	POSES.side = POSES.loaf.map((value, n) => (value + POSES.back[n]) / 2);

	// Her own canvas; (middle, floor) is where (0, 0) of a pose is.
	function newCat(big) {
		const wide = big ? 208 : 104, high = big ? 104 : 60;
		return { wide, high, middle: wide / 2, floor: high - 5, scale: big ? 1.85 : 1, head: HEADS[big ? 1 : 0], ...Object.fromEntries(['tone', 'bend', 'part'].map((name) => [name, new Int8Array(wide * high)])) };
	}

	// Rounds a chain of circles off into a limb with an outline, and notes which way each dot faces.
	function limb(cat, points, { seam = 9, far = 0, part = 0, around = false }) {
		const { wide, high, middle, floor } = cat, size = (sign, axis) => sign * Math.max(...points.map((point) => sign * point[axis] + point[2] + 2));
		for (let y = Math.max(0, Math.floor(size(-1, 1))); y <= Math.min(floor, size(1, 1)); y += 1) for (let x = Math.max(-middle, Math.floor(size(-1, 0))); x <= Math.min(wide - middle - 1, size(1, 0)); x += 1) {
			let deep = -9, faceX = 0, faceY = 0, along = 0;
			for (let n = 0; n + 1 < points.length; n += 1) {
				const [ax, ay, ar] = points[n], [bx, by, br] = points[n + 1], dx = bx - ax, dy = by - ay;
				const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
				const r = ar + (br - ar) * t, offX = x - ax - dx * t, offY = y - ay - dy * t, inside = r - Math.hypot(offX, offY);
				if (inside > deep) [deep, faceX, faceY, along] = [inside, offX / r, offY / r, n + t];
			}
			const at = (floor - y) * wide + x + middle;
			if (deep <= -1) continue;
			if (deep <= 0) {
				// Between two parts of her only the side in the shade gets a line.
				if (!cat.tone[at]) cat.tone[at] = 1;
				else if (cat.tone[at] > 1 && along >= seam && (around || faceY * .8 - faceX * .5 < -.15)) cat.tone[at] = 5;
				continue;
			}
			const light = faceY * .7 - faceX * .45 + Math.sqrt(Math.max(0, 1 - faceX * faceX - faceY * faceY)) * .55 - far;
			cat.tone[at] = light > .36 ? 2 : light > -.05 ? 3 : 4;
			[cat.bend[at], cat.part[at]] = [Math.round(faceX * 1.6), part];
		}
	}

	function stampHead(cat, x, y, { turn = 0, eyes = 'shut', tongue = 0, hears = false }) {
		const { wide, middle, floor, head } = cat, [midX, midY] = head.middle;
		const put = (row, col, sign) => {
			if (!sign || sign === '.') return;
			let [dx, dy] = [col - midX, midY - row];
			for (let n = 0; n < turn; n += 1) [dx, dy] = [dy, -dx];
			const up = Math.round(y + dy), across = Math.floor(x + dx) + middle;
			if (up < 0 || up > floor || across < 0 || across >= wide) return;
			const at = (floor - up) * wide + across, faceX = dx / midX, faceY = dy / midY, light = faceY * .7 - faceX * .45 + .5;
			cat.tone[at] = { k: 1, s: 3, d: 4, l: 5, p: 6, n: 7, o: 8, b: 9, c: 10, w: light > .1 ? 2 : light > -.16 ? 3 : 4 }[sign];
			[cat.bend[at], cat.part[at]] = [0, 2];
		};
		const stamp = (rows, left, top) => rows.forEach((line, row) => [...line].forEach((sign, col) => put(top + row, left + col, sign)));
		const [left, right = left] = eyes.split(' '), [near, far, high] = head.eyes, [tip, under, broad] = head.tongue;
		// Something to hear: the bent ear stands up like the other one.
		const { rows, wide: last } = head, up = (row, col) => hears && row < last * .36 && col > last * .56;
		rows.forEach((line, row) => { for (let col = 0; col < last; col += 1) put(row, col, line[up(row, col) ? last - 1 - col : col]); });
		stamp(head.looks[left], near, high);
		stamp(head.looks[right], far, high);
		for (let n = 0; n < tongue; n += 1) stamp([n === tongue - 1 ? `.${'n'.repeat(broad - 2)}` : 'n'.repeat(broad)], tip, under + n);
	}

	function drawCat(cat, pose, look = {}) {
		cat.tone.fill(0);
		const { scale } = cat, at = (n) => pose[n] * scale, thick = scale > 1 ? scale * 1.05 : 1;
		const chain = (from, radii) => radii.map((r, n) => [at(from + 2 * n), at(from + 2 * n + 1), r * scale]);
		const tail = () => limb(cat, chain(9, [3, 2.8, 2.6, 2.4, 2]), { seam: look.over ? .4 : 9, around: true });
		if (!look.over) tail();
		limb(cat, chain(37, [7, 3.6, 2.8]), { far: .4 });
		limb(cat, chain(31, [5, 3, 2.7]), { far: .4 });
		limb(cat, [0, 3, 6].map((n) => [at(n), at(n + 1), pose[n + 2] * thick]), { seam: 0, part: 1 });
		limb(cat, chain(25, [7, 3.6, 2.8]), { seam: 0, part: 1 });
		limb(cat, chain(19, [5, 3, 2.7]), { seam: .7 });
		// Toes
		if (scale > 1) [23, 29].forEach((paw) => [-2, 2].forEach((toe) => [0, 1, 2, 3].forEach((up) => {
			const dot = (cat.floor - Math.round(at(paw + 1) - 4.4 + up)) * cat.wide + Math.round(at(paw)) + toe + cat.middle;
			if (cat.tone[dot] > 1) cat.tone[dot] = 5;
		})));
		if (look.over !== 2) stampHead(cat, at(43), at(44), look);
		if (look.over) tail();
	}

	// ---------- The glass ----------
	const GRID = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
	const dither = (x, y) => (GRID[(y & 3) * 4 + (x & 3)] + .5) / 16;
	const mix = (a, b, share) => a.map((value, n) => value + (b[n] - value) * share);
	const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
	const find = (selector) => document.querySelector(selector), rect = (selector) => find(selector).getBoundingClientRect();
	const brush = (width, height) => Object.assign(document.createElement('canvas'), { width, height }).getContext('2d', { willReadFrequently: true });
	const make = (parent, tag, name) => {
		const element = Object.assign(document.createElement(tag), { className: name });
		element.setAttribute('aria-hidden', 'true');
		parent.append(element);
		return element;
	};

	// The colors come from the stylesheets, so that they follow the theme.
	function palette() {
		const pen = brush(1, 1), root = getComputedStyle(document.documentElement);
		const get = (name) => {
			pen.fillStyle = root.getPropertyValue(`--${name}`).trim() || name;
			pen.fillRect(0, 0, 1, 1);
			return [...pen.getImageData(0, 0, 1, 1).data].slice(0, 3);
		};
		const [white, black, line] = ['white', 'black', 'line'].map(get);
		const [steel, ghost, fire, electric, fairy, psychic, flying, fighting, water, brown, ground] = ['steel', 'ghost', 'fire', 'electric', 'fairy', 'psychic', 'flying', 'fighting', 'water', 'dark', 'ground'].map((name) => get(`type-${name}`));
		const day = document.documentElement.dataset.theme === 'light';
		return {
			day, white, black, line, glass: [electric, flying, fighting, water], brown,
			pale: mix(white, electric, day ? .5 : .34), shine: mix(white, electric, day ? .3 : .14), gold: mix(mix(electric, fire, day ? .42 : .55), white, .25),
			lead: day ? mix(brown, black, .3) : mix(black, brown, .3),
			// The color of the late afternoon, and of her fur where the sun doesn't reach
			dusk: day ? mix(white, mix(ground, fire, .35), .3) : mix(fire, psychic, .4), evening: day ? mix(mix(ghost, water, .5), white, .7) : mix(mix(ghost, water, .5), black, .5), night: day ? mix(steel, white, .4) : mix(steel, ghost, .12).map((value) => value * .72),
			// What a dot of the cat is made of, by the number it has in its tone
			fur: [null, mix(mix(ghost, steel, .3), black, .46), white, mix(white, steel, .55), mix(steel, ghost, .12), mix(steel, ghost, .55), mix(fairy, white, .35), psychic, white, mix(water, white, .15), mix(water, white, .6)],
		};
	}

	// A rose of colored glass, for a picture that is hidden or isn't there
	function rose(colors, kind, size) {
		const parts = [6, 8, 5, 10][kind % 4], half = size / 2, rings = [.24, .62, 1].map((share) => (half - 1) * share);
		const dots = Array.from({ length: size * size }, (_, at) => {
			const x = at % size + .5 - half, y = Math.floor(at / size) + .5 - half, r = Math.hypot(x, y), ring = rings.findIndex((end) => r < end);
			if (ring < 0) return r < half ? colors.lead : null;
			const turn = ((Math.atan2(y, x) / Math.PI / 2 + 1) * parts + (ring === 2 ? .5 : 0)) % parts, off = Math.abs(turn - Math.round(turn)) / parts * Math.PI * 2 * r;
			return ring && (off < .8 || r - rings[ring - 1] < 1.4) ? colors.lead : colors.glass[ring ? (Math.floor(turn) % 2 + ring + kind) % 4 : kind % 4];
		});
		return { width: size, height: size, dots };
	}

	// Brings a picture, without its empty edges, to at most so many dots.
	function sized(source, wide, high) {
		const scale = Math.min(1, wide / source.width, high / source.height), pen = brush(Math.max(1, Math.round(source.width * scale)), Math.max(1, Math.round(source.height * scale)));
		const { width, height } = pen.canvas;
		Object.assign(pen, { imageSmoothingEnabled: scale < 1, imageSmoothingQuality: 'high' }).drawImage(source, 0, 0, width, height);
		const { data } = pen.getImageData(0, 0, width, height);
		return { width, height, dots: Array.from({ length: width * height }, (_, n) => (data[n * 4 + 3] > 110 ? [...data.slice(n * 4, n * 4 + 3)] : null)) };
	}
	function trim(image) {
		const { naturalWidth: width, naturalHeight: height } = image, pen = brush(width, height), seen = [];
		pen.drawImage(image, 0, 0);
		pen.getImageData(0, 0, width, height).data.forEach((value, n) => { if (n % 4 === 3 && value > 60) seen.push((n - 3) / 4); });
		if (!seen.length) return null;
		const [left, right] = seen.reduce(([low, high], at) => [Math.min(low, at % width), Math.max(high, at % width)], [width, 0]);
		const top = Math.floor(seen[0] / width), out = brush(right - left + 1, Math.floor(seen.at(-1) / width) - top + 1);
		out.drawImage(image, -left, -top);
		return out.canvas;
	}
	const hidden = () => document.body.classList.contains('ankimon-sprites-hidden');
	async function load(path = '') {
		if (hidden() || !/^\w+\/[^\\/]+\.(png|gif)$/i.test(path)) return null;
		const image = new Image();
		image.src = `../../user_files/sprites/${path.split('/').map(encodeURIComponent).join('/')}?v=${Date.now()}`;
		return image.decode().then(() => trim(image)).catch(() => null);  // Not there yet, or never
	}
	const dotOf = (glass, x, up) => (!glass || x < 0 || up < 0 || x >= glass.width || up >= glass.height ? null : glass.dots[(glass.height - 1 - up) * glass.width + x]);

	// What the sun throws on a dot: a color, or null in the shade. `up` counts from the floor; `fur` is
	// 1 on her, 2 on her face and 3 on the floor, which both stay without the picture. That stands
	// free: there is only a thin lead frame around the pane, and one bar above it.
	let share = 0;  // How strong the last color is on the wall
	function cast(stage, x, up, fur) {
		const { open, glass, spot, colors, low, bar, drain, night, print } = stage;
		if (x < open.from || x >= open.to || (open.sill || !fur) && up < open.sill) return null;
		const half = (open.to - open.from) / 2, side = (x + .5 - open.from - half) / half, above = open.top - Math.round(open.arch * side * side) - up;
		if (above <= 0) return null;
		const edge = Math.min(x - open.from, open.to - 1 - x, above - 1, open.sill ? up - open.sill : 9);
		let color = null;
		share = .88;
		if (fur && fur < 3) {
			if (edge < 2) return null;
		} else if (half < 9) {
			// Only a crack is open: the light has no frame, and it fades out towards the top.
			if (stage.rest && up > dither(x, up) * open.top + 6 * (stage.big || 0)) return null;
			color = colors.shine;
		} else if (edge < 1) [color, share] = [colors.pale, .4];
		else if (edge < 3 || up === bar || up === bar + 1) [color, share] = [colors.lead, .94];
		else if (up > bar) {
			const at = (x - open.from) % 17;
			[color, share] = at < 1 ? [colors.lead, .94] : [colors.glass[(Math.floor((x - open.from) / 17) * 3 + 1) % 4], .88];
		}
		// In the dark the print is on her alone, not on the wall around her.
		if (!color && !(fur > 1) && !(print && night === 1 && !fur) && (color = dotOf(glass, x - spot[0], up - spot[1]))) {
			share = .97;
			if (low) color = [color[0], color[1] * (1 - .05 * low), color[2] * (1 - .15 * low)];
		}
		if (!color) color = low && low * 1.35 - up / open.top * .95 > dither(x, up) ? colors.gold : (x * 2 + up) % 58 < 5 || (x * 2 + up) % 58 === 9 ? colors.shine : colors.pale;
		if (drain) {
			// A bank of cloud takes the color.
			const gray = (color[0] + color[1] + color[2]) / 3;
			color = mix(color, [gray, gray, gray], clamp((drain * 9 - (x - open.from)) / 30, 0, 1));
		}
		// Then it only shows the last of the evening.
		if (night) {
			color = mix(color, colors.evening, night * .88);
			share *= 1 - night * .5;
		}
		return color;
	}

	// ---------- Painting ----------
	// The shadow of a small bird on the bar: at rest, leaning over to see, and off when the sun sets
	const BIRD = [unpack('7.3k 6.5k 6.7k 5.6k 3.8k .10k 10k 3k..4k 6.k.k 6.k.k'), unpack('. . kk .4k ..7k 3.9k 4.9k 4.9k 5.k.k.3k 5.k.k3.k'),
		unpack('kk8.kk .3k4.3k ..4k.4k 3.11k 4.7k .8k kk'), unpack('. kk .11k ..12k 4.7k 3.4k.3k ..3k3.kk')];

	// What the light does to the whole page: the late afternoon, and the beam that comes in from the
	// top left. This canvas is blended with the page, so every word stays as it is.
	function paintLight(stage) {
		const { colors, columns, rows, edge, depth, dusk, low, open, light, night } = stage, { day } = colors, level = Math.round(dusk * 32) / 32, tone = mix(colors.dusk, colors.evening, night);
		const shine = open.to - open.from > 8 && !stage.drain && stage.glow === 1 ? Math.min(1, (open.to - open.from) / 60) * level * Math.max(0, 1 - night * 2) : 0;
		const key = [columns, rows, day, level, low, shine && [open.from, open.to, open.top, open.sill, shine]].join();
		if (stage.lightKey === key) return;
		stage.lightKey = key;
		const { data } = light.image, sourceX = -60, sourceY = -110, ray = (x, y) => [x - sourceX, y - sourceY];
		const [ax, ay] = ray(open.to, edge - open.top + 4), [bx, by] = ray(Math.max(open.from, stage.clip), edge + depth - open.sill), far = Math.hypot(ax, ay);
		const full = (day ? .5 : .1 + low * .08) * level, ramp = [1, .5, .85, .35, 1, .6, .9];
		for (let y = 0, at = 0; y < rows; y += 1) for (let x = 0; x < columns; x += 1, at += 4) {
			let tint = full * clamp(1.3 - (x / columns + y / rows) * .3, 0, 1), beam = 0;
			if (shine && x < open.to && y < edge && !(x >= open.from && y >= edge - open.sill)) {
				const [vx, vy] = [x - sourceX, y - sourceY], over = ax * vy - ay * vx, under = by * vx - bx * vy;
				if (over > 0 && under > 0) beam = Math.floor((.4 + .6 * Math.hypot(vx, vy) / far) * ramp[Math.floor(over / (over + under) * 7)] * shine * 3 + dither(x, y)) / 3;
			}
			for (let n = 0; n < 3; n += 1) {
				if (day) data[at + n] = 255 - (255 - tone[n]) * tint * (1 - beam * .85);
				else data[at + n] = tone[n] * tint + (low > .5 ? colors.gold : colors.pale)[n] * beam * .085;
			}
			data[at + 3] = 255;
		}
		light.putImageData(light.image, 0, 0);
	}

	// The floor, the window that the sun throws on wall and floor, the cat, and the dust
	function paintScene(stage) {
		const { colors, columns, rows, clip, edge, base, depth, tick, open, big, scene, cat, bar, glow, dim, print, fade = 1, dusk, night } = stage, { data } = scene.image, { day } = colors;
		data.fill(0);
		const put = (x, y, color, alpha) => {
			if (x < clip || y < 0 || x >= columns || y >= rows) return;
			const at = (y * columns + x) * 4, under = data[at + 3] / 255, sum = alpha + under * (1 - alpha);
			for (let n = 0; n < 3; n += 1) data[at + n] = (color[n] * alpha + data[at + n] * under * (1 - alpha)) / sum;
			data[at + 3] = sum * 255;
		};
		const left = stage.x - cat.middle, furAt = (x, y) => (x < 0 || x >= cat.wide || y < 0 || y > cat.floor ? 0 : cat.tone[y * cat.wide + x]), top = base - 1 - cat.floor;
		if (big && dusk) for (let x = clip; x < columns; x += 1) for (let y = 0; y + edge < rows; y += 1) {
			// Boards. They come and go with the afternoon, and stay in the evening.
			if (!night && dusk <= dither(x, y)) continue;
			const board = y > depth * .45 ? 1 : 0, seam = (x + y + board * 47) % 94 === 0 || y === Math.floor(depth * .45) + 1;
			if (y === 0) put(x, edge, colors.line, .9);
			else put(x, edge + y, seam ? colors.lead : colors.brown, seam ? (day ? .3 : .6) : day ? .16 : .2);
		}

		const fly = stage.away ? tick - stage.away : 0, bird = BIRD[fly ? 2 + (fly >> 1) % 2 : stage.lean ? 1 : 0], perch = [open.from + Math.round((open.to - open.from) * .3) - 6 + fly * 5, bar + 1 + bird.length + fly * 3];
		if (glow && open.to > open.from) for (let y = Math.max(0, edge - open.top); y < edge + (open.sill ? 0 : depth); y += 1) for (let x = Math.max(clip, open.from - depth); x < Math.min(columns, open.to); x += 1) {
			// On the floor the light bends toward you.
			const low = y - edge, up = low < 0 ? -low - 1 : 0, across = low < 0 ? x : x + low;
			if (glow < 1 && dither(x, y) > glow) continue;
			let color = cast(stage, across, up, low < 0 ? 0 : 3);
			if (!color) continue;
			let strength = share;
			if (low >= 0 && open.to - open.from > 18 && (across < open.from + 3 || across > open.to - 4 || low > depth - 4)) [color, strength] = low > depth - 2 || across === open.from || across === open.to - 1 ? [colors.pale, .4 * share] : [colors.lead, share];
			else if (low >= 0) strength *= .86;
			if (stage.bird && bird[perch[1] - up]?.[x - perch[0]] === 'k') [color, strength] = [colors.lead, share];
			// Her own shadow falls on the wall behind her.
			if (furAt(x - 5 - left, y - 3 - top)) color = mix(color, colors.lead, day ? .42 : .6);
			put(x, y, color, strength);
		}

		// Under her it is dark.
		if (fade >= 1) for (let x = 0; x < cat.wide; x += 1) for (let y = 0; y < 2; y += 1) if (furAt(x - y, cat.floor) && (y === 0 || dither(x, y) < .6)) put(left + x, base + y, colors.black, day ? .22 : .5);
		for (let at = 0; at < cat.tone.length; at += 1) {
			const tone = cat.tone[at];
			if (!tone) continue;
			const col = at % cat.wide, x = left + col, y = top + Math.floor(at / cat.wide), part = cat.part[at], up = edge - 1 - y;
			if (fade <= dither(x, y)) continue;
			let color = colors.fur[tone].map((value, n) => value * (1 - dim + dim * colors.night[n] / 255)), light = null;
			// The print shifts by a dot or two where it falls on her, and her outline hardly shows in it.
			// Nothing of it comes out again below the tail that lies over her.
			if (print && part === 1 && !(stage.look.over && y >= base - 3)) light = dotOf(stage.glass, x - stage.spot[0] - Math.round(stage.smear * Math.max(0, 1 - Math.abs(up - stage.spot[1] - stage.glass.height + 9) / 13)), up - stage.spot[1]);
			const seen = part !== 2 && dotOf(stage.glass, x - cat.bend[at] - stage.spot[0], up - stage.spot[1]);
			if (light) share = .88;
			else if (glow > dither(x, y) && (light = cast(stage, x - cat.bend[at], up, part === 2 ? 2 : 1)) && !seen) light = mix(light, colors.white, .4);
			if (light) {
				const strength = Math.min(1, share / .88);
				color = tone === 1 ? mix(color, light, (seen ? .7 : .22) * strength) : tone > 5 ? mix(color, light, .1 * strength) : mix(color, light.map((value, n) => value * colors.fur[tone === 5 ? 4 : tone][n] / 255), strength);
			}
			put(x, y, color, 1);
		}

		if (!stage.still && !night && glow === 1 && open.to - open.from > 40 && !stage.drain) for (let n = 0; n < 26; n += 1) {
			const x = Math.floor(open.from - 50 + (n * 37 + tick * (.1 + n % 3 * .08)) % (open.to - open.from + 50)), y = Math.floor(edge - open.top - 22 + (n * 29 + tick * (.05 + n % 4 * .04)) % (open.top + 16)), shine = (tick + n * 7) % (26 + n % 9);
			if (shine < 7) put(x, y, day ? colors.gold : colors.white, [.25, .5, .8, 1, .8, .5, .25][shine] * dusk);
		}
		scene.putImageData(scene.image, 0, 0);
	}

	// ---------- What she does ----------
	// For each picture the sun leaves her and she curls up. The picture stands on the wall for a
	// while, she opens one eye, and shuffles in: pose, ticks, how far she has come by then, her look.
	const COLD = [['ball', 3, 0, { over: 1 }], ['ball', 9, 0, { over: 1 }], ['ball', 4, 0, { over: 1, eyes: 'shut open' }]];
	const SHUFFLE = [['crawl', 3, .4, { eyes: 'half' }], ['hump', 3, .65, { eyes: 'half' }], ['crawl', 3, 1]];
	const HOLD = 16, SLIDE = 9;
	// From this percentage on she takes the warmth in her own way, with her middle so far behind the front edge.
	const ACTS = [
		[0, 28, [['loaf', 3, 1, { over: 1 }]]],
		[15, 30, [['feel', 3, 1], ['pat', 2, 1, { eyes: 'half' }], ['feel', 2, 1, { eyes: 'half' }], ['pat', 2, 1], ['feel', 3, 1]]],
		[30, 24, [['side', 2, 1, { turn: 1 }], ['back', 3, 1, { turn: 2, eyes: 'glad' }], ['wriggle', 2, 1, { turn: 2, eyes: 'glad' }], ['back', 2, 1, { turn: 2, eyes: 'glad' }], ['wriggle', 2, 1, { turn: 2, eyes: 'glad' }], ['back', 3, 1, { turn: 2, eyes: 'glad' }]]],
		[45, 30, [['reach', 4, 1, { eyes: 'half' }], ['reach', 4, 1, { eyes: 'open', hears: true }], ['reach', 3, 1, { eyes: 'half', hears: true }]]],
		[60, 40, [['hump', 2, 1, { eyes: 'half' }], ['long', 4, 1, { eyes: 'glad' }], ['longer', 3, 1, { eyes: 'glad' }], ['long', 4, 1]]],
		[75, 28, [['hump', 3, 1], ['bask', 4, 1, { eyes: 'glad' }]]],
		[90, 24, [['sit', 4, 1, { eyes: 'half' }], ['sit', 1, 1, { eyes: 'open' }]]],
	];
	// The sun has set, but the last picture doesn't lick off, so she sleeps in it. One eye still sees to that.
	const ENDING = [['sit', 3, 1, { eyes: 'half' }], ['sit', 5, 1, { eyes: 'open' }], ['down', 2, 1, { eyes: 'open' }],
		...[1, 2, 3].flatMap(() => [['lick', 1, 1, { tongue: 5 }], ['lickup', 2, 1, { tongue: 5 }], ['down', 1, 1]]),
		['stare', 8, 1, { eyes: 'open' }], ['shrug', 2, 1, { eyes: 'half' }], ['bow', 3, 1, { eyes: 'glad' }], ['bow', 3, 1, { eyes: 'glad' }], ['loaf', 10, 1, { eyes: 'half' }],
		['ball', 5, 1, { over: 1 }], ['ball', 16, 1, { over: 1 }], ['ball', 9, 1, { over: 1, eyes: 'shut open' }], ['ball', 6, 1, { over: 1 }]];
	const SMEAR = { lick: [3], lickup: [6, 8], down: [-3] };
	const FAILING = [['', 9, 0], ['', 10, 0, { eyes: 'shut open' }], ['ball', 6, 1, { over: 1 }], ['ball', 99, 1, { over: 1 }]];
	const change = (name, changes) => Object.assign([...POSES[name]], changes);
	Object.assign(POSES, {
		pat: change('feel', { 14: 3.5, 15: -35, 16: 6, 17: -38, 18: 9, 21: 18, 22: 8, 23: 25, 24: 7 }),
		wriggle: change('back', { 3: 1, 4: 11.5, 19: 5, 21: 2, 23: 5, 31: 15, 33: 16, 35: 21, 27: -11, 29: -5, 39: -23, 41: -22, 42: 22, 43: 23 }),
		longer: change('long', { 0: -26, 6: 16, 12: 15, 14: 21, 16: 27, 21: 31, 23: 42, 27: -37, 29: -46, 33: 33, 35: 46, 39: -39, 41: -50, 43: 27 }),
		lickup: change('lick', { 7: 23, 43: -2, 44: 37 }), down: change('lick', { 44: 35.5 }), stare: change('lick', { 44: 35.5 }), shrug: change('sit', { 4: 19, 7: 26, 44: 34, 43: 10 }),
	});

	const TICK = 50, still = matchMedia('(prefers-reduced-motion: reduce)');
	let stage = null, known = [], changed = [], arrived = [], shown = '';

	// The box around the words of an element
	function words(element) {
		const range = document.createRange();
		range.selectNodeContents(element);
		return range.getBoundingClientRect();
	}
	// The widest place beside the words of a panel. In a low window there is no room for a floor under
	// the rows, so she lies there, on the edge of the dialogue box.
	function nook(dot) {
		const box = rect('#update-dialogue'), all = [...document.querySelectorAll('.pair .side:not([hidden]) :is(.px-heading, .side-name, .side-foot), #section-title, #github-link')].map(words).filter(({ width }) => width);
		return [...document.querySelectorAll('.pair .side:not([hidden])')].map((side) => side.getBoundingClientRect()).filter(({ bottom }) => box.top - bottom < 40).map(({ left, right }) => {
			const near = all.filter((text) => text.left >= left && text.right <= right && text.bottom > box.top - 60 * dot), from = Math.min(Math.max(left, ...near.map((text) => text.right)) + 8, right - 52 * dot);
			return { from, to: right - 4, top: Math.max(0, ...all.filter((text) => text.right > from && text.left < right && !near.includes(text)).map(({ bottom }) => bottom + 4)) };
		}).sort((a, b) => b.to - b.from - a.to + a.from)[0];
	}

	// Where everything on the page is, in dots. True when the window has another size.
	function measure() {
		const box = rect('#update-dialogue'), bar = rect('#update-progress progress'), rows = Math.max(...[...document.querySelectorAll('.update-content > *, .update-content .group')].map((part) => part.getBoundingClientRect().bottom));
		const free = innerHeight - rows - 12, big = free >= 180, dot = free > 460 && innerWidth > 1100 ? 3 : 2, across = Math.ceil(innerWidth / dot) + 1, down = Math.ceil(innerHeight / dot) + 1;
		const offset = big ? innerHeight % dot : Math.round(box.top) % dot, day = document.documentElement.dataset.theme === 'light', key = [across, down, big, dot, offset, Math.round(box.top), day].join();
		if (bar.width && !stage.ending) stage.track = [bar.left + 4, bar.right - 4].map((value) => value / dot);
		if (stage.key === key) return false;
		const size = [across, big, dot].join(), resized = stage.size !== size;
		if (stage.colors.day !== day) stage.colors = palette();
		if (stage.big !== big) Object.assign(stage, { big, cat: newCat(big) });
		for (const pen of [stage.light, stage.scene]) if (pen) {
			Object.assign(pen.canvas, { width: across, height: down }).style.cssText = `width: ${across * dot}px; height: ${down * dot}px; top: ${offset - dot}px`;
			pen.image = pen.createImageData(across, down);
		}
		const y = (value) => Math.round((value - offset) / dot) + 1;
		Object.assign(stage, { key, size, dot, columns: across, rows: down, lightKey: '' });
		if (big) {
			const all = Math.floor(free / dot), depth = clamp(Math.round(all * .14), 12, 20), tall = Math.min(120, all - depth);
			const clip = Math.ceil(rect('.main-content').left / dot);
			Object.assign(stage, { clip, depth, edge: down - 1 - depth, base: down - 1 - Math.floor(depth * .42), tall, wide: 150, bar: tall - 18, gap: all < 130 ? 12 : 0, limit: [118, tall - 22], right: across - 30 });
		} else {
			const { from, to, top } = nook(dot), edge = y(box.top), clip = Math.ceil(from / dot);
			Object.assign(stage, { clip, depth: 0, edge, base: edge, tall: Math.min(92, Math.floor((box.top - top) / dot)), wide: 64, gap: 0, right: Math.floor(to / dot) });
			Object.assign(stage, { bar: 999, limit: [Math.min(58, stage.right - clip - 8), Math.max(24, stage.tall - 36)] });
		}
		return resized;
	}
	// The front edge of the light stands under the end of the bar.
	function frontAt(percent, glass) {
		const { big, clip, right, track } = stage;
		return Math.round(big ? Math.max(track[0] + (track[1] - track[0]) * percent / 100, glass ? clip + glass.width + 15 : 0) : Math.min(clip + 62, right) + Math.max(0, right - clip - 62) * percent / 100);
	}
	const placeOf = (act, percent) => {
		const { big, clip, cat, gap } = stage, glass = stage.next || stage.glass, front = frontAt(percent, glass);
		// As long as there is little room for the light, she only peeks around the sidebar.
		return Math.round(big ? act || glass && front > clip + 100 ? front - gap - ACTS[act][1] * cat.scale - 22 : clip - (glass ? 28 : 14) : clamp(front - 38, clip + 24, stage.right - 36));
	};
	const printed = () => (stage.big ? [66, 48] : [38, 26]);
	const actAt = (percent) => ACTS.findLastIndex(([from]) => percent >= from);
	const sizeOf = (source, [wide, high]) => {
		const kind = hidden() ? source.rose || 0 : source.rose, key = [wide, high, kind].join();
		if (!source.sizes?.[key]) source.sizes = { ...source.sizes, [key]: kind === undefined ? sized(source.canvas, wide, high) : rose(stage.colors, kind, Math.min(wide, high, 76)) };
		return source.sizes[key];
	};

	// Where the window is open, and where the picture stands: on the wall, or on her. `way` is from 0 to 1.
	function frame() {
		const { big, clip, glass, cat, front, way, base, edge, pose, x, act } = stage, narrow = glass ? glass.width + 15 : 60;
		const width = big ? narrow + (stage.wide - narrow) * way : stage.wide, open = { to: front, from: front - Math.round(width), sill: big ? 0 : Math.round(26 * (1 - way)), top: stage.tall + Math.round(stage.low * 6) * (stage.tall > 110), arch: big ? 11 : 6 };
		if (!big) open.from = Math.max(clip, open.from);
		if (glass) {
			const { width: wide, height: high } = glass, { scale } = cat, middle = pose[3] * scale, free = pose[43] * scale - (scale > 1 ? 17 : 8), over = high > pose[44] * scale - 20 * scale / 1.85;
			const wall = [big ? front - 8 - wide : Math.round((open.from + open.to - wide) / 2), big ? Math.max(4, Math.round((stage.bar - high) * .4)) : 29];
			const worn = act === 6 ? [x + middle - wide / 2 - 2 * scale, pose[4] * scale - high / 2 - base + edge] : [x + (over ? Math.min(middle - 4, free - wide / 2) : middle - 4) - wide / 2, 3 - base + edge];
			worn[0] = Math.max(worn[0], big ? clip + 4 : Math.min(open.from + 3, front - wide - 3));
			stage.spot = wall.map((value, n) => Math.round(value + (worn[n] - value) * way));
			if (big && !stage.ending) open.from = Math.min(open.from, stage.spot[0] - 5);
		}
		stage.open = open;
	}

	// Shows how it looks at a percentage, without the way there.
	function settle(percent) {
		measure();
		if (stage.source) stage.glass = sizeOf(stage.source, stage.limit);
		const act = actAt(percent), [name, , , look = {}] = poses(ACTS[act][2]).at(-1);
		Object.assign(stage, { percent, act, look, pose: [...POSES[name]], low: percent > 75 ? 1 : 0, way: 1, bird: act > 0, steps: [], step: null });
		stage.front = frontAt(percent, stage.glass);
		stage.x = placeOf(act, percent);
	}
	// She has no room for the long stretch on the dialogue box, and there her tail stays below the words.
	const poses = (steps) => (stage.big ? steps : steps.map(([name, ...rest]) => [{ long: 'reach', longer: 'reach', pat: 'feel' }[name] || name, ...rest]));

	function begin(percent) {
		const layer = (name) => make(find('.app-container'), 'canvas', name).getContext('2d');
		stage = {
			light: layer('sunbeam sunbeam-light'), scene: layer('sunbeam'), colors: palette(), tick: 0, target: percent, act: 0, jump: -99, steps: [], dusk: 1, night: 0, dim: 1, fade: 1, glow: 1, smear: 0,
			slot: -1, tries: 0, track: [180, 520], born: performance.now(), rested: 0, roses: 0, spot: [0, 0], still: still.matches,
		};
		settle(percent);
		if (still.matches) return;
		// At the start the light comes in. Coming back halfway, it is there.
		if (percent < 15) Object.assign(stage, { dusk: 0, glow: 0, fade: -.4 });
		stage.timer = setInterval(run, TICK);
	}
	function end() {
		clearInterval(stage?.timer);
		tidy('.sunbeam');
		stage = null;
	}
	// What stands still follows the window when that changes.
	function again({ type }) {
		if (stage?.timer) {
			if (!type && stage.source) stage.glass = sizeOf(stage.source, stage.ending ? printed() : stage.limit);
			return;
		}
		if (type !== 'scroll' && find('.sunbeam-panes')) {
			tidy('.sunbeam-panes');
			panes();
		}
		if (stage?.rest) rest(stage.rest);
		else if (stage) {
			settle(stage.percent);
			paint();
		}
	}

	const looks = new MutationObserver(() => again({}));

	// The pictures come in as they arrive; with many of them, one for each eighth of the way. A file
	// is there once the work goes on. A new one may be there before; a changed one has its old look.
	function arrive(detail, percent) {
		const [, number, total, path] = /\((\d+)\/(\d+)\): (.+)$/.exec(detail) || [], here = stage, { wish } = here, slot = Math.floor((number - 1) * Math.min(8, total) / total);
		const show = (file, at) => load(file).then((canvas) => {
			if (stage !== here || here.rest || !canvas || at <= here.slot) return;
			const source = { canvas, path: file };
			here.slot = at;
			arrived.push(source);
			if (!file.startsWith('items')) here.friend = source;
			if (!here.still) here.waiting = source;
			else {
				here.source = source;
				settle(here.percent);
				paint();
			}
		});
		// In case only items have come by the end
		if (percent > 40 && !here.friend) load(known.find((file) => !file.startsWith('items'))).then((canvas) => { if (canvas) here.friend ||= { canvas }; });
		if (wish && (path !== wish.path || percent !== wish.percent)) {
			show(wish.path, wish.slot);
			here.wish = null;
		}
		if (!path || slot <= here.slot || path === wish?.path || (here.tries += 1) > 4 * (slot + 1)) return;
		here.wish = { path, slot, percent };
		if (!changed.includes(path)) show(path, slot);
	}

	// The light goes out over her and comes on again further ahead, with another picture.
	function jump(source, steps) {
		const { tick, big, x, clip } = stage, next = stage.next = source && sizeOf(source, stage.ending ? printed() : stage.limit);
		// She shrinks back from where the new light falls.
		const from = big && next && !stage.ending ? Math.max(Math.min(x, clip - 14), Math.min(x, frontAt(stage.percent, next) - next.width - 58)) : x;
		Object.assign(stage, { jump: tick, steps: poses(steps), step: null, from, to: null });
	}

	// One tick: first the light, then the cat. True when it is all over.
	function advance() {
		const { ending } = stage, tick = stage.tick += 1, since = ending ? tick - stage.ended : 0;
		stage.percent = Math.min(stage.target, stage.percent + Math.max(1.2, (stage.target - stage.percent) * .25));
		stage.fade = Math.min(1, stage.fade + .1);
		stage.lean = stage.act > 2 && tick % 70 > 14;
		if (!ending) stage.dusk = Math.max(stage.dusk, Math.min(1, tick / 9));
		if (ending !== 'failed') stage.low = clamp(Math.round((stage.percent - 73) / 2.5), 0, 8) / 8;

		// The next picture, once she has enjoyed this one for a moment, or the next act
		const due = actAt(stage.target), idle = !stage.steps.length && !stage.step;
		if (idle && !stage.resting) stage.rested = tick;
		stage.resting = idle;
		if (!ending && idle && tick > 8 && tick - stage.rested > 7 && (stage.waiting || due > stage.act && tick - stage.rested > 24)) {
			stage.percent = stage.target;
			const source = stage.waiting || (stage.slot < 0 ? { rose: stage.roses += 1 } : stage.source), far = placeOf(due, stage.percent) - stage.x;
			Object.assign(stage, { waiting: null, source, act: due });
			jump(source, [...COLD, ...(far > 120 ? [['dash', Math.ceil(far / 26), 1, { eyes: 'open' }]] : stage.big && frontAt(stage.percent) < stage.clip + 100 ? [] : SHUFFLE), ...ACTS[due][2]]);
		}
		if (ending === 'done' && !stage.closing) {
			// The last picture is always a Pokémon.
			stage.closing = tick;
			stage.act = 6;
			stage.percent = 100;
			stage.source = stage.friend || stage.source || { rose: stage.roses };
			jump(stage.source, [['dash', clamp(Math.ceil((placeOf(6, 100) - stage.x) / 45), 3, 6), 1, { eyes: 'open' }], ...ENDING]);
		} else if (ending === 'failed' && !stage.closing) {
			stage.closing = tick;
			Object.assign(stage, { steps: [...FAILING], step: null, from: stage.x, to: stage.big ? Math.max(stage.x, stage.clip + 48) : stage.x });
		}

		const age = tick - stage.jump;
		if (stage.jump > 0) {
			if (age === 1) Object.assign(stage, { glass: stage.next, next: null, bird: stage.act > 0 && !ending || stage.bird && ending });
			stage.glow = [.5, 0, .5][age] ?? 1;
			stage.way = ending === 'done' ? 1 : age < HOLD ? age < 1 ? stage.way : 0 : 1 - (1 - Math.min(1, (age - HOLD) / SLIDE)) ** 2;
		} else stage.glow = clamp((tick - 2) / 6, stage.glow, 1);
		const goal = frontAt(stage.percent, stage.glass);
		if (age === 1) stage.front = goal;
		else if (age >= HOLD) stage.front += clamp(goal - stage.front, -8, 9);

		if (!stage.step && stage.steps.length) {
			const [name, ticks, way, look = {}] = stage.steps.shift();
			if (way && stage.to === null) stage.to = placeOf(stage.act, stage.percent);
			Object.assign(stage, { look, step: { name, ticks, way, n: 0, pose: [...stage.pose], x: stage.x } });
			if (ending === 'done' && name === 'sit' && look.eyes === 'open') stage.sunset = tick;
			if (ending === 'done' && name === 'loaf') panes(true);
		}
		if (stage.step) {
			const { name, ticks, way, pose, x } = stage.step, n = stage.step.n += 1, part = n / ticks, dash = stage.dash = name === 'dash', eased = dash ? part : 1 - (1 - part) ** 2;
			if (name) stage.pose = POSES[dash ? 'walk' : name].map((value, at) => pose[at] + (value - pose[at]) * Math.min(1, dash ? part * 3 : eased));
			stage.x = Math.round(x + (stage.from + ((stage.to ?? stage.from) - stage.from) * way - x) * eased);
			stage.smear = SMEAR[name]?.[n - 1] || 0;
			if (part >= 1) stage.step = null;
		}
		stage.x = Math.round(stage.x);

		if (ending === 'failed') {
			stage.drain = since;
			evening((since - 8) / 32);
			return since > 40;
		}
		if (stage.sunset) {
			// The sun sets while she looks at you. What it threw on her stays.
			stage.away ||= stage.bird && tick;
			evening((tick - stage.sunset) / 60);
		}
		return ending === 'done' && stage.sunset && !stage.step && !stage.steps.length;
	}
	function evening(part) {
		const night = clamp(part, 0, 1), done = stage.ending === 'done';
		Object.assign(stage, { night, dusk: 1 - night * .5, dim: done ? 1 - Math.min(.5, night * 2) : 1, print: done });
		if (!stage.big) stage.glow = 1 - night;  // A window over the panels would be in the way.
	}

	// Breath, tail and paws go on by themselves.
	function alive() {
		const { tick, act, dash, step } = stage, pose = [...stage.pose], breath = Math.sin(tick / 8), sway = Math.sin(tick / 10);
		const add = (changes) => Object.entries(changes).forEach(([n, value]) => { pose[n] += value; });
		if (dash) {
			const turn = tick * Math.PI * 2 / 7, bob = Math.cos(turn * 2) * .5;
			[[19, 0, 13], [25, 1.5, -13], [31, 3.1, 14], [37, 4.6, -12]].forEach(([at, late, root]) => {
				const paw = root + 14 * Math.cos(turn + late), lift = Math.max(0, -Math.sin(turn + late)) * 6;
				pose.splice(at + 2, 4, (root + paw) / 2 + 1.5, 8 + lift * .7, paw, 2.4 + lift);
			});
			add({ 1: bob, 4: bob, 7: bob, 44: bob, 15: sway * 2, 17: sway * 3 });
		} else if (step?.name !== 'stare') {
			add({ 2: breath * .4, 4: breath * .5, 5: breath * .6 });
			if (!stage.look.over) add({ 16: Math.max(0, sway) * 2, 17: sway, 18: Math.max(0, sway) * (stage.big ? 4 : 2) });
			// The paw on the edge of the light pats after it.
			if (act === 3 && stage.resting) add({ 22: [2.5, 4, 3, 1.5][tick % 24] || 0, 24: [5, 8, 6, 3][tick % 24] || 0 });
		}
		return pose;
	}

	function paint() {
		const { act, tick, ending, rest: asleep, cat } = stage, blink = tick % 80 - 68;
		if (stage.pose && stage.front) frame();
		if (asleep === 'idle') {
			cat.tone.fill(0);
			if (stage.big) limb(cat, [[-20, 4.5, 5.4], [8, 4.5, 5.2], [19, 7, 5], [25, 13, 4.6], [25, 19, 3.8]], {});
		// Sitting in the sun, she blinks at you, slowly.
		} else drawCat(cat, stage.still || asleep ? stage.pose : alive(), !ending && stage.resting && act === 6 && blink > 0 ? { eyes: blink > 2 && blink < 9 ? 'shut' : 'half' } : stage.look);
		if (stage.light) paintLight(stage);
		paintScene(stage);
	}
	function run() {
		if (measure() && !stage.ending) settle(stage.percent);
		// A slow computer skips pictures, not time.
		const due = Math.min(30, Math.floor((performance.now() - stage.born) / TICK) - stage.tick);
		for (let n = 0; n < due; n += 1) if (advance()) return rest(stage.ending);
		if (due > 0) paint();
	}

	// ---------- What stays ----------
	const tidy = (names) => document.querySelectorAll(names).forEach((element) => element.remove());

	// The evening after an install: she sleeps where she is, and the window is dark.
	function sleep(ending) {
		clearInterval(stage.timer);
		const { key, x } = stage, done = ending === 'done', percent = done ? 100 : stage.percent;
		Object.assign(stage, { rest: ending, timer: 0, still: true, ending, drain: done ? 0 : 99 });
		settle(percent);
		// The bar may be gone by then. It ended here.
		if (stage.key !== key) stage.track[1] = (rect('#update-dialogue').right - 104) / stage.dot;
		if (done) stage.glass = sizeOf(stage.source, printed());
		Object.assign(stage, { pose: [...POSES.ball], look: { over: 1 }, glow: 1, fade: 1, smear: 0, bird: false, front: frontAt(percent, stage.glass) });
		stage.x = done || stage.key !== key ? placeOf(stage.act, percent) : x;
		evening(1);
		paint();
	}

	// Before an install the window is only open a crack, and the tip of a tail lies in the light. If one
	// failed while nobody looked, she sleeps there, a gray ball.
	function rest(name) {
		if (stage?.light) return void sleep(name);
		const from = stage?.x || 0;
		end();
		stage = { rest: name, scene: make(find('.app-container'), 'canvas', 'sunbeam').getContext('2d'), colors: palette(), track: [180, 520], tick: 0, still: true, dusk: 0, dim: 1, low: 0, spot: [0, 0], look: { over: 1 }, open: { from: 0, to: 0 } };
		measure();
		const { clip, big, tall, cat } = stage, room = [clip + (big ? 48 : 22), (big ? stage.columns : stage.right) - 26 * cat.scale];
		if (name === 'failed') Object.assign(stage, { pose: POSES.ball, x: Math.round(clamp(from, ...room)) });
		else Object.assign(stage, { x: clip, glow: 1, open: { from: clip + 13, to: clip + (big ? 26 : 29), sill: 0, top: big ? tall - 24 : 40, arch: 4 } });
		paint();
	}

	// Leaded panes with some of the new pictures, in the free half of Your sprites
	function panes(fresh) {
		const side = find('#your-sprites-title').closest('.side'), box = make(side, 'div', `sunbeam-panes${fresh ? ' fresh' : ''}`), frame = side.getBoundingClientRect(), colors = palette();
		const [title, date, foot] = ['.px-heading', '.side-name', '.side-foot'].map((name) => words(side.querySelector(name))), beside = foot.left > date.right;
		// In a low window she may sleep there, too.
		const cat = stage && !stage.big && rect('#update-dialogue').top - frame.bottom < 40 && (stage.x - 24) * stage.dot, from = Math.max(title.right, date.right, beside ? 0 : foot.right) + 12;
		const to = Math.min(beside ? foot.left - 12 : frame.right - 14, cat > from + 40 && cat < frame.right ? cat : Infinity), count = clamp(Math.floor((to - from + 6) / 72), 1, Math.min(4, known.length || 4));
		const wide = Math.min(46, Math.floor(((to - from + 6) / count - 6) / 2)), high = Math.floor((frame.height - 16) / 2);
		Object.assign(box.style, { left: `${Math.round(from - frame.left)}px`, right: `${Math.round(frame.right - to)}px` });
		const all = Array.from({ length: count }, () => Object.assign(make(box, 'canvas', ''), { width: wide, height: high }));
		all.forEach((canvas) => { canvas.style.cssText = `width: ${wide * 2}px; height: ${high * 2}px`; });
		// A few more are asked for than there are panes, because some may not load.
		const old = hidden() ? [] : arrived.slice(-count), tries = Math.min(12, known.length);
		Promise.all(old.length === count ? old : Array.from({ length: tries }, (_, n) => load(known[Math.floor(n * known.length / tries)]).then((canvas) => canvas && { canvas }))).then((found) => {
			const pictures = found.filter(Boolean), step = Math.max(1, pictures.length / count);
			if (pictures.length) arrived = pictures;
			all.forEach((canvas, n) => paintPane(canvas, colors, pictures[Math.floor(n * step)], n));
		});
	}
	function paintPane(canvas, colors, source, n) {
		const { width, height } = canvas, pen = canvas.getContext('2d'), image = pen.createImageData(width, height), high = height - 15, glass = source ? sized(source.canvas, width - 8, high) : rose(colors, n, Math.min(width - 8, high));
		const at = [Math.floor((width - glass.width) / 2), 2 + Math.floor((high - glass.height) / 3)];
		const pane = { colors, glass, spot: at, low: 0, bar: height - 10, open: { from: 0, to: width, sill: 0, top: height, arch: 5 } };
		for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
			const up = height - 1 - y, color = cast(pane, x, up), picture = dotOf(glass, x - at[0], up - at[1]);
			// The light fades out towards the bottom.
			if (color && (picture || up / height * 2.6 > dither(x, y) + .05)) image.data.set([...color, 255 * share], (y * width + x) * 4);
		}
		pen.putImageData(image, 0, 0);
	}

	window.updateAnimations['sprites-sunbeam'] = ({ view, phase, percent, detail, files }) => {
		const here = view === 'sprites', went = shown === 'installing' && stage, running = went && !still.matches;
		if (here && phase === 'installing' && shown !== 'installing') arrived = [];
		shown = here ? phase : '';
		if (here && stage?.ending === phase) return;
		['resize', 'scroll'].forEach((type) => (here ? addEventListener : removeEventListener)(type, again, true));
		looks.disconnect();
		if (here) [document.documentElement, document.body].forEach((part) => looks.observe(part, { attributeFilter: ['class', 'data-theme'] }));
		if (files) [known, changed] = [[files.added, files.modified], [files.modified]].map((lists) => lists.flatMap((list) => (Array.isArray(list) ? list : [])).map(String));
		tidy('.sunbeam-panes');
		if (here && phase === 'installing') {
			if (stage?.ending || stage?.rest) end();
			if (!stage) begin(percent || 0);
			stage.target = Math.max(stage.target, percent || 0);
			arrive(detail, percent);
			if (!still.matches) return;
			settle(stage.target);
			paint();
		} else if (here && running && /^(done|failed)$/.test(phase)) {
			Object.assign(stage, { ending: phase, ended: stage.tick, target: phase === 'done' ? 100 : stage.target });
		} else if (here && went && /^(done|failed)$/.test(phase)) {
			stage.source = stage.friend || stage.source || { rose: 0 };
			sleep(phase);
			if (phase === 'done') panes();
		} else {
			end();
			if (!here) return;
			if (phase === 'done') panes();
			else if (phase !== 'same') rest(phase === 'failed' ? 'failed' : 'idle');
		}
	};
})();
