// Sprites: heads, bellies, feet. Three wooden blocks turn on a peg, and Pib, a small chick,
// hits them round with a spoon: every new picture comes as a head, then a belly, then feet.
// All of it is painted square by square into one canvas, the pictures too.
(() => {
	'use strict';
	const BEAT = 50, WIDE = 64, BASE = 8;  // Milliseconds per drawing; a face in squares; the turntable
	// Head, belly and feet: how many rows each has, its first row, and how high its block stands and has its middle
	const ROWS = [38, 15, 13], FROM = [0, 38, 53], STANDS = [38, 22, 8], MIDDLE = [57, 29, 14], FACE = WIDE * 66;
	const SUNK = -39;  // While nothing is installed, only the head looks out from below.
	// Each tone is one paint over the other, with how much of it.
	const PAINT = `@ water 1 black .8, k black 1, w white 1, s steel 1 white .55, S steel 1 black .1,
		a water 1 steel .6 white .42, b water 1 steel .62 white .06, c water 1 steel .4 black .3,
		o fire 1 ground .45, O fire 1 black .12, M fighting 1 black .55, T psychic 1 white .35, p psychic .55 white .5,
		l ground 1 white .42, m ground 1 fire .25 white .08, n ground 1 fire .3 black .24, N ground 1 dark .7 black .5,
		e ground 1 white .84, f ground 1 white .7 dark .12, r fighting 1 fire .45, R fighting 1 black .1, q fighting 1 black .42, y electric 1 white .1, Y electric 1 fire .5,
		g grass 1 white .15, G grass 1 black .18, H grass 1 black .45, i steel 1 white .5, j steel 1 black .12, J steel 1 black .42, u water 1 white .3, v water 1, V water 1 black .35, h fairy 1 white .5`;
	const ART = {
		shut: '.@@@@@@./@oooooO@/@ooooOO@/.@oOOO@./..@@@@..', round: '.@@@@./@oooO@/@oMMO@/@OMMO@/.@@@@.',
		laugh: '.@@@@@@@./@oooooooO@/@oMMMMMO@/@OMMMMMO@/.@MTTTM@./..@OOO@../...@@@...',
		'laugh+': '.@@@@@@@@@@@@@./@ooooooooooooO@/@oMMMMMMMMMMMO@/@OMMMMMMMMMMMO@/.@OMMMMMMMMMO@./..@OMTTTTTMO@../...@OOOOOOO@.../....@@@@@@@....',
		'o+': '.kkk./kwwkk/kwwkk/kkkkk/kkkkk/kkkkk/.kkk.', '^+': '..kkkk../.kkkkkk./kk....kk/k......k', S: 'bbbbb/.b.../..b../...b./bbbbb', '-+': 'k.....k/kkkkkkk/.kkkkk.', u: 'k...k/.kkk.',
		o: 'kkk/kkk/kkk/kkk', '-': 'kkk', '^': '.kk./k..k', h: 'kkkk/.kk./.kk.', x: 'kk../..kk/kk..', X: '..kk/kk../..kk', w: '.kkk./kwwwk/kwkkk/kwkkk/.kkk.', '@': '.kkk./k...k/k.k.k/k.kk./.k...',
		z: 'bbb/.b./bbb', Z: 'bbbbb/...b./..b../.b.../bbbbb', star: '..y../.yyy./yyyyy/.yyy./.y.y.', heart: '.r.r./rrrrr/rrrrr/.rrr./..r..', chip: '.ll./l..m/.nm.', curl: 'll../..m./..nn', drop: 'u./vu', foot: '.@oO@.../.@oO@.../@oooo@@./@oOoOoO@/.@@@@@@.',
	};
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
	const mix = (from, to, share) => from + (to - from) * share;
	const canvas = Object.assign(document.createElement('canvas'), { className: 'mixup' });
	canvas.setAttribute('aria-hidden', 'true');
	const tones = {};
	let sheet = null;  // What is painted on: its size, where 0, 0 is, and the squares
	let act = null;    // Everything that moves. Gone when another tab is open.
	let [before, timer, kept] = ['', 0, null];  // The last phase, and the picture that was put together last

	// ---------- Paint ----------
	function dot(x, y, tone) {
		const { w, h, low = h, ox, oy, flip, px } = sheet;
		const column = flip ? ox - 1 - Math.floor(x) : ox + Math.floor(x), row = oy + Math.floor(y), at = row * w + column, paint = tones[tone] ?? tone;
		// Clear paint stays behind the rest.
		if (column >= 0 && column < w && row >= 0 && row < low && (paint >>> 24 === 255 || !px[at])) px[at] = paint;
	}
	// Squares inside a shape: far says how far out one is, from 0 to 1. The outermost ones are the line.
	function fill(x, y, reach, far, tone, line = '@') {
		for (let py = Math.floor(y - reach); py <= y + reach; py += 1) for (let px = Math.floor(x - reach); px <= x + reach; px += 1) {
			const [dx, dy] = [px + 0.5 - x, py + 0.5 - y];
			if (far(dx, dy) > 1) continue;
			const edge = line && [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([ax, ay]) => far(dx + ax, dy + ay) > 1), paint = !edge ? tone(dx, dy) : line.call ? line(dx, dy) : line;
			if (paint) dot(px, py, paint);
		}
	}
	// The light comes from the upper left.
	const lit = (paints, u, v) => { const light = -u * 0.5 - v * 0.8; return paints[light > 0.4 ? 0 : light > -0.36 ? 1 : 2]; };
	const oval = (x, y, rx, ry, paints, line) => fill(x, y, Math.max(rx, ry), (dx, dy) => (dx / rx) ** 2 + (dy / ry) ** 2, (dx, dy) => lit(paints, dx / rx, dy / ry), line);
	function limb(x, y, toX, toY, from, to, paints, seam = 0) {
		const [lx, ly] = [toX - x, toY - y], long = Math.hypot(lx, ly) || 1, along = (dx, dy) => clamp((dx * lx + dy * ly) / long ** 2);
		fill(x, y, long + from + to, (dx, dy) => { const at = along(dx, dy); return Math.hypot(dx - lx * at, dy - ly * at) / mix(from, to, at); },
			(dx, dy) => { const at = along(dx, dy); return lit(paints, (dx - lx * at) / from, (dy - ly * at) / from); },
			(dx, dy) => (along(dx, dy) < seam ? '' : '@'));  // Where it grows out of the body there is no line.
	}
	const stamp = (name, x, y) => ART[name].split('/').forEach((row, down) => [...row].forEach((tone, right) => tone !== '.' && dot(Math.round(x) + right, Math.round(y) + down, tone)));
	const middle = (name, x, y) => stamp(name, x - ART[name].indexOf('/') / 2, y - ART[name].split('/').length / 2);
	const box = (x, y, w, h, paints, line = '@') => { for (let at = 0; at < w * h; at += 1) {
		const [dx, dy] = [at % w, Math.floor(at / w)], edge = !dx || !dy || dx === w - 1 || dy === h - 1;
		if (!((!dx || dx === w - 1) && (!dy || dy === h - 1))) dot(x + dx, y + dy, line && edge ? line : paints[dx < w * 0.25 || dy < 2 ? 0 : dx > w * 0.78 ? 2 : 1]);
	} };
	const pen = (width, height) => Object.assign(document.createElement('canvas'), { width, height }).getContext('2d', { willReadFrequently: true });
	function mixPaint() {
		const vat = pen(1, 1), style = getComputedStyle(document.documentElement);
		for (const line of PAINT.split(',')) {
			const [tone, ...words] = line.trim().split(' ');
			for (let at = 0; at < words.length; at += 2) Object.assign(vat, { fillStyle: style.getPropertyValue(`--type-${words[at]}`).trim() || words[at], globalAlpha: Number(words[at + 1]) }).fillRect(0, 0, 1, 1);
			tones[tone] = new Uint32Array(vat.getImageData(0, 0, 1, 1).data.buffer)[0];
		}
		Object.assign(tones, { '~': 0x73ffffff, _: 0x50000000 });  // Clear: the trace of the spoon, and a shadow
	}
	// The same paint in the light or in the shade
	const shade = (paint, share) => (0xff000000 | [16, 8, 0].reduce((sum, shift) => (sum << 8) | Math.min(255, ((paint >> shift) & 255) * share), 0)) >>> 0;

	// ---------- Pictures ----------
	// Twice as large, with smooth edges instead of steps
	function double({ w, h, px }) {
		const at = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : px[y * w + x]);
		return { w: w * 2, h: h * 2, px: Uint32Array.from({ length: w * h * 4 }, (_, index) => {
			const [x, y, aside, up] = [index % (w * 2) >> 1, Math.floor(index / w / 4), index % 2 * 2 - 1, Math.floor(index / w / 2) % 2 * 2 - 1];
			const [one, two] = [at(x + aside, y), at(x, y + up)];
			return one === two && one !== at(x - aside, y) && two !== at(x, y - up) ? one : at(x, y);
		}) };
	}
	// Smaller by leaving out whole rows or columns, evenly spread: always the one that differs least from the one before
	function fewer(count, goal, long, at) {
		const drop = Math.max(0, count - goal), out = new Set(), sums = Array.from({ length: count }, (_, line) => {
			let sum = 0;
			for (let place = 0; place < long; place += 1) { const [one, two] = [at(line, place), at(Math.max(0, line - 1), place)]; if (one !== two) sum += one && two ? 1 : 3; }
			return sum;
		});
		for (let part = 0; part < drop; part += 1) {
			const [from, to] = [part, part + 1].map((share) => Math.floor(share * count / drop)), some = sums.slice(from, to);
			out.add(from + some.indexOf(Math.min(...some)));
		}
		return [...sums.keys()].filter((line) => !out.has(line));
	}
	// A picture without its empty edges, as high as the three blocks
	function trim(image) {
		const [w, h] = [Math.min(200, image.naturalWidth), Math.min(200, image.naturalHeight)], on = pen(w, h);
		on.drawImage(image, 0, 0, w, h);
		const all = new Uint32Array(on.getImageData(0, 0, w, h).data.buffer).map((paint) => (paint >>> 24 < 128 ? 0 : paint | 0xff000000));
		const rows = [...Array(h).keys()].filter((y) => all.subarray(y * w, y * w + w).some(Boolean)), columns = [...Array(w).keys()].filter((x) => rows.some((y) => all[y * w + x]));
		if (!rows.length) return null;
		const [left, top, wide, high] = [columns[0], rows[0], columns.at(-1) - columns[0] + 1, rows.at(-1) - rows[0] + 1];
		return { w: wide, h: high, px: Uint32Array.from({ length: wide * high }, (_, at) => all[(top + Math.floor(at / wide)) * w + left + at % wide]) };
	}
	// The neck is the narrowest row near the middle, the lowest one if there are several. Without a neck
	// the cut is a bit lower still, so that the whole face is on the head.
	function neck({ w, h, px }) {
		const [from, to] = [0.45, 0.65].map((share) => Math.round(h * share)), wide = [];
		for (let y = from; y <= to; y += 1) for (let x = 0, long = wide[y - from] = 0; x < w; x += 1) { long = px[y * w + x] ? long + 1 : 0; wide[y - from] = Math.max(long, wide[y - from]); }
		const least = Math.min(...wide);
		return least < Math.min(wide[0], wide.at(-1)) * 0.95 ? from + wide.findLastIndex((one) => one <= least * 1.08) : Math.round(h * 0.62);
	}
	function fit(picture) {
		let cut = neck(picture);
		while (cut < ROWS[0] || picture.h - cut < ROWS[1] + ROWS[2]) { picture = double(picture); cut *= 2; }
		const { w, h, px } = picture, near = Math.round(w * 66 / h), wide = Math.min(w, Math.max(Math.min(near, WIDE - 4), Math.round(near * 0.68)));
		const part = (from, to, goal) => fewer(to - from, goal, w, (y, x) => px[(from + y) * w + x]).map((y) => from + y);
		const rows = [...part(0, cut, ROWS[0]), ...part(cut, h, ROWS[1] + ROWS[2])], columns = fewer(w, wide, h, (x, y) => px[y * w + x]);
		const out = new Uint32Array(FACE), left = Math.floor((WIDE - wide) / 2);
		rows.forEach((y, row) => columns.forEach((x, column) => { const to = left + column; if (to > 0 && to < WIDE - 1) out[row * WIDE + to] = px[y * w + x]; }));
		return out;
	}
	// On its block: cream paint under it, and what is left of its head for the egg on the bib
	function finish(art) {
		const px = art.map((paint, at) => paint || tones[(at % WIDE * 7 + (at >> 6) * 13) % 61 === 0 ? 'f' : 'e']), full = new Uint8Array(66);
		for (let at = 0; at < WIDE * ROWS[0]; at += 1) if (art[at]) full[Math.floor((at >> 6) / 6.4) * 11 + Math.floor(at % WIDE / 5.9)] += 1;
		return { px, art, egg: [...full].map((count) => count > 17) };
	}
	function onto(px, draw) {
		const back = sheet;
		sheet = { w: WIDE, h: 66, ox: 0, oy: 0, px }; draw(); sheet = back;
		return px;
	}
	// Bare wood, and when something new is waiting a question painted in dots
	function wood(asks) {
		const px = Uint32Array.from({ length: FACE }, (_, at) => {
			const [x, y] = [at % WIDE, at >> 6], line = (y + Math.sin(x * 0.13 + (y / 7 | 0) * 2) * 1.5 + 7.3) % 7.3;
			return tones[line < 0.9 ? 'n' : line > 6.4 ? 'l' : 'm'];
		});
		if (asks) onto(px, () => { for (const [x, y] of [[20, 12], [24, 7], [31, 5], [38, 7], [42, 13], [39, 19], [33, 23], [32, 33]]) oval(x, y, 3.4, 3.4, 'rRq', ''); });
		return { px, art: px, egg: [] };
	}
	// Ours: a king, a teapot, a cactus, a robot and a snowman. Boxes, squares, ovals, cones and limbs: x, y, size, paint
	const PAINTED = [
		'c32 66 24 56 rRq s29 38 7 24 wsS s31 42 2 2 kkk s31 48 2 2 kkk s31 54 2 2 kkk b11 60 42 6 wsS o32 27 17 11 wsS s24 22 3 5 kkk s38 22 3 5 kkk s19 28 5 2 TTT s41 28 5 2 TTT s28 30 9 2 kkk s29 32 7 1 MMM c16 16 7 13 yYO c32 16 9 15 yYO c48 16 7 13 yYO b13 12 38 7 yYO o16 4 3 3 rRq o32 3 3 3 rRq o48 4 3 3 rRq o32 15 3 3 uvV',
		'l14 28 5 15 uvV l50 17 59 21 uvV l59 21 57 32 uvV l57 32 48 33 uvV b20 39 26 15 wsS s21 45 24 3 rRq o32 60 25 5 wsS o32 58 16 3 SSS o32 25 19 13 uvV o32 12 13 5 uvV o32 5 4 4 yYO s24 20 3 5 kkk s38 20 3 5 kkk s19 27 5 2 hhh s41 27 5 2 hhh s29 28 7 2 kkk s30 30 5 1 MMM',
		'l12 12 13 25 gGH l13 25 26 31 gGH l52 6 52 18 gGH l52 18 40 27 gGH o32 30 13 25 gGH o32 6 6 4 hpT o32 6 2 2 yYO s25 18 3 5 kkk s37 18 3 5 kkk s28 26 9 2 kkk s29 28 7 1 MMM s21 32 2 3 www s41 34 2 3 www s26 41 2 3 www s36 43 2 3 www b19 53 26 13 mnN b14 48 36 7 lmn',
		'b31 4 3 8 iJJ o32 4 4 4 rRq b8 17 6 10 rRq b50 17 6 10 rRq b12 9 40 28 ijJ o22 20 7 7 wsS o42 20 7 7 wsS o23 20 3 4 kkk o41 20 3 4 kkk b22 30 20 5 kkk s25 31 2 3 www s31 31 2 3 www s37 31 2 3 www l15 43 6 50 ijJ l49 43 58 50 ijJ b27 36 10 4 JJJ b17 39 30 16 rRq s22 43 20 8 ijJ o27 47 3 3 yYO o37 47 3 3 gGH b20 54 8 8 ijJ b36 54 8 8 ijJ b13 60 17 6 rRq b34 60 17 6 rRq',
		'o32 61 23 9 wsS o32 47 18 11 wsS s31 47 3 3 kkk s31 54 3 3 kkk o32 26 16 13 wsS b16 37 32 6 rRq b40 41 7 11 rRq b21 1 22 13 vVV s22 9 20 3 yYY b14 13 36 4 vVV s25 20 3 5 kkk s37 20 3 5 kkk s29 25 7 3 ooO s25 26 14 2 OOM s25 31 2 2 kkk s29 33 2 2 kkk s33 33 2 2 kkk s37 31 2 2 kkk',
	];
	const painted = (index) => onto(new Uint32Array(FACE), () => PAINTED[index % PAINTED.length].match(/[a-z][\d. ]+ \w+/g).forEach((shape) => {
		const [x, y, w, h, paints] = shape.slice(1).split(' ').map((part) => (/^[\d.]+$/.test(part) ? Number(part) : part));
		if (shape[0] === 'o') oval(x, y, w, h, paints);
		else if (shape[0] === 'l') limb(x, y, w, h, 5, 4.5, paints);
		else if (shape[0] === 'b') box(x, y, w, h, paints);
		else if (shape[0] === 's') box(x, y, w, h, paints, '');
		else fill(x, y - h / 2, h, (dx, dy) => (Math.abs(dy) > h / 2 ? 2 : Math.abs(dx) / (w * (dy / h + 0.5) + 0.5)), (dx) => paints[dx < -w * 0.3 ? 0 : dx > w * 0.35 ? 2 : 1]);
	}));

	// ---------- The toy ----------
	// How wide the new and the old side are while a block turns, and how far it sticks out
	const FOLD = [[0, 64, 0], [14, 56, 2], [36, 38, 4], [54, 18, 3], [64, 5, 1], [64, 0, 2], [64, 0, -1]];
	const TURN = [1, 2, 3, 4, 5, 6], RUSH = [2, 4], GENTLE = [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5];
	function block(index, { now, next, fold = 0, x = 0, y = 0 }) {
		const [fresh, old, out] = FOLD[fold], tall = ROWS[index], wide = fresh + old, bottom = -STANDS[index] - Math.round(y), left = Math.round(x + out - wide / 2);
		for (let column = -1; column <= wide; column += 1) for (let row = -1; row <= tall; row += 1) {
			const side = column < 0 || column === wide, cap = row < 0 || row === tall;
			let paint = side && cap ? 0 : tones.N;  // The corners are cut.
			if (!side && !cap) {
				const [part, into, face] = column < fresh ? [fresh, column, next] : [old, column - fresh, now];
				const across = Math.floor((into + 0.5) * WIDE / part), turned = fresh && old;
				const light = [1.1, 1][column] || { 1: 0.78, 2: 0.9 }[wide - column] || 1;
				paint = shade(face.px[(FROM[index] + row) * WIDE + (sheet.flip ? WIDE - 1 - across : across)],
					turned && column === fresh ? 1.2 : light * (turned ? (column < fresh ? 1.03 : 0.66) : 1) * (row ? row === tall - 1 ? 0.82 : 1 : 1.12));
			}
			if (paint) dot(left + column, bottom - tall + row, paint);
		}
	}
	function tower() {
		const { blocks, sway, table } = act, lift = Math.max(0, act.lift), lean = (up) => Math.round(sway * up / 80), scarf = act.pib?.scarf || 0;
		const top = -77 - lift - scarf - act.knob - blocks[0].y;
		if (!lift) for (let column = -36; column <= 36; column += 1) dot(column, -1, '_');
		if (blocks[0].gone) box(-2, -STANDS[0] - 11, 5, 14, 'lmn', 'N');  // The bare peg
		else {
			box(lean(80) - 2, top - 4, 5, 30, 'lmn', 'N');
			oval(lean(90) + 0.5, top - 8, 6, 6, 'rRq');
			[[-3, -11], [-2, -12], [-3, -10]].forEach(([dx, dy]) => dot(lean(90) + dx, top + dy, 'w'));
		}
		const base = -BASE - lift;
		box(-37, base, 75, BASE, 'mmm', 'N');
		for (let column = -36; column < 37; column += 1) { dot(column, base + 1, 'l'); dot(column, base + BASE - 2, 'n'); }
		for (let at = 0; at < 10; at += 1) { const way = (at + table) / 5 * Math.PI; if (Math.cos(way) > 0) box(Math.round(Math.sin(way) * 34) - 1, base + 3, 3, 2, 'rRR', ''); }
		[2, 1, 0].forEach((index) => blocks[index].gone || block(index, { ...blocks[index], x: (blocks[index].x || 0) + lean(MIDDLE[index]), y: blocks[index].y + lift + (index ? 0 : scarf) }));
	}
	// The head in the air: painted as always, and then turned
	function toss({ x, up, spin, ...look }) {
		const { w, h, ox, oy, flip, px } = sheet, way = spin * Math.PI / (flip ? -180 : 180), [cos, sin] = [Math.cos(way), Math.sin(way)], own = { w: 90, h: 90, ox: 45, oy: 64, flip, px: new Uint32Array(8100) }, back = sheet;
		sheet = own; block(0, { ...look, y: -STANDS[0] }); sheet = back;
		const [left, top] = [Math.round(flip ? ox - x : ox + x), Math.round(oy - up)];
		for (let dy = -45; dy < 45; dy += 1) for (let dx = -45; dx < 45; dx += 1) {
			const [sx, sy] = [Math.floor((dx + 0.5) * cos - (dy + 0.5) * sin) + 45, Math.floor((dx + 0.5) * sin + (dy + 0.5) * cos) + 45], paint = sx >= 0 && sx < 90 && sy >= 0 && sy < 90 && own.px[sy * 90 + sx];
			if (paint && left + dx >= 0 && left + dx < w && top + dy >= 0 && top + dy < h) px[(top + dy) * w + left + dx] = paint;
		}
	}

	// ---------- Pib ----------
	// x, y: his feet, y upwards. fat squashes him, tilt tips him over (degrees), look moves his face.
	// hand is where he holds the spoon, seen from his middle; angle is where it points: 0 at the blocks, 90 up.
	function spoon(x, y, angle, slide = 0) {
		const [ax, ay] = [Math.cos(angle * Math.PI / 180), -Math.sin(angle * Math.PI / 180)];
		[x, y] = [x - ax * slide, y - ay * slide];  // How far from the middle he holds it
		limb(x - ax * 5, y - ay * 5, x + ax * 21, y + ay * 21, 2, 1.8, 'lmn');
		const [bx, by] = [x + ax * 25, y + ay * 25], far = (rx, ry) => (dx, dy) => ((dx * ax + dy * ay) / rx) ** 2 + ((dy * ax - dx * ay) / ry) ** 2;
		fill(bx, by, 8, far(6.6, 4.9), (dx, dy) => lit('llm', dx / 6, dy / 6));
		fill(bx, by, 6, far(4, 2.5), (dx, dy) => (dx + dy < 0 ? 'n' : 'm'), '');
	}
	const TUFT = [1.6, 2.1, 2.8, 3.4, 3.7, 3.5, 3, 2.3, 1.6];
	const crest = (place, lag) => { for (const line of [1, 0]) TUFT.forEach((wide, step) => {
		const [tx, ty] = place(lag * (step / 8) ** 1.6, step);
		fill(tx, ty, 5, (dx, dy) => Math.hypot(dx, dy) / (wide - 1 + line), (dx) => (line ? '@' : step > 4 ? (dx < -0.4 ? 'r' : dx > 1 ? 'q' : 'R') : dx < -0.8 ? 'a' : dx > 0.8 ? 'c' : 'b'), '');
	}); };
	const cheek = (x, y, wide = 3) => { for (let at = 0; at < wide * 2; at += 1) dot(Math.round(x) + at % wide, Math.round(y) + (at >= wide), 'p'); };
	// Somebody else's head, made of him: its outline, his feathers and his face, all strained
	function squeeze({ like, x }) {
		const spots = [], side = (at) => (sheet.flip ? 63 - at : at) - 32 + x, filled = (column, row) => column >= 0 && column < WIDE && row >= 0 && like.art[row * WIDE + column];
		for (let row = 0; row < ROWS[0]; row += 1) for (let column = 0; column < WIDE; column += 1) if (filled(column, row)) spots.push([column, row]);
		const [mx, my] = [0, 1].map((part) => spots.reduce((sum, spot) => sum + spot[part], 0) / (spots.length || 1)), up = (row) => row - STANDS[0] - ROWS[0], cx = side(mx);
		crest((dx, step) => [cx + dx, up(spots.find(([column]) => Math.abs(column - mx) < 2)?.[1] || 0) - step], 0);
		for (const [column, row] of spots) {
			const edge = !filled(column - 1, row) || !filled(column + 1, row) || !filled(column, row - 1);
			dot(side(column), up(row), edge ? '@' : row === 35 ? 'r' : row === 36 ? 'R' : lit('abc', (side(column) - cx) / 22, (row - my) / 17));
		}
		[-1, 1].forEach((way) => { oval(cx + way * 15, up(my) + 5, 5, 4.5, 'abb'); cheek(cx + way * 15 - 2, up(my) + 4, 5); });
		middle('X', cx - 7, up(my) - 1); middle('x', cx + 8, up(my) - 1); middle('shut', cx, up(my) + 6);
	}
	// Flat as a collar between a head and a belly. His feet, his bib and his tuft stick out.
	function collar({ scarf, eyes = 'o', beak = 'shut', asleep, lag }) {
		const cy = -STANDS[0] - scarf / 2, ry = scarf / 2 + 2, fringe = (dx) => 2.6 - Math.abs((Math.floor(dx) + 63) % 6 - 2.5);
		crest((dx, step) => [35 + step + dx * 0.4, cy - 2 - step], lag);
		for (const way of [-1, 1]) {
			for (const finger of [2, 1, 0]) limb(way * 22, cy + finger, way * (43 - finger * 5), cy + finger * 3 + 9 - scarf, 3.5, 2, 'abc', 0.3);
			stamp('foot', way * 20 - 4, cy + ry - 1);
		}
		fill(0, cy + ry, 8, (dx, dy) => (dy < 0 ? 2 : Math.hypot(dx / 7.5, dy / 7)), (dx, dy) => (Math.abs(dx) < 4 && dy < 4 ? (dy > 2 ? 'Y' : 'y') : dx > 3 ? 's' : 'w'), (dx) => (Math.floor(dx + 20) % 2 ? 'r' : 'w'));
		fill(0, cy, 32, (dx, dy) => (dx / 31) ** 4 + (dy / (ry + (dy > 0 ? fringe(dx) : 0))) ** 2, (dx, dy) => (Math.abs(dx) < 9 && dy > ry - 1 ? 'r' : dy > ry * 0.55 ? 'c' : dy < -ry * 0.35 ? 'a' : 'b'));
		[-8, 8].forEach((x, index) => { middle(eyes === '1' ? 'ou'[index] : eyes === 'x' && index ? 'X' : eyes, x, cy - 0.5); if (eyes === '1' && !index) dot(Math.round(x - 1.5), Math.round(cy - 2.5), 'w'); cheek(x + (index ? 4 : -7), cy + 1); });
		middle(beak, 0, cy + 1.5);
		if (asleep) { middle(sheet.flip ? 'S' : 'Z', -44, cy - 11); middle('z', -50, cy - 19); }
	}
	function pib({ x, y = 0, fat = 0, tilt = 0, look = [0, 0], eyes = 'o', beak = 'shut', hand, angle = 90, behind, wings = [], feet = [0, 0], lag = 0, egg = [], big = 0, slide, stars }) {
		const [rx, ry] = [mix(15, 28, big) + fat, mix(14, 20.5, big) - fat * 0.8], large = (name) => (big > 0.6 && ART[`${name}+`] ? `${name}+` : name), [cx, cy] = [x, -y - 4 - ry];
		const [cos, sin] = [Math.cos(tilt * Math.PI / 180), Math.sin(tilt * Math.PI / 180)];
		const at = (dx, dy) => [cx + (dx * cos - dy * sin) * rx / 15, cy + (dx * sin + dy * cos) * ry / 14];
		const grip = hand && [cx + hand[0], cy - hand[1]], holds = hand && hand[0] > -3 ? 1 : 0;
		const wing = (index) => {
			const own = wings[index] || (hand && !behind && index === holds && hand), way = index ? 1 : -1;
			limb(...at(way * 10.5, 1.5), ...(own ? [cx + own[0], cy - own[1]] : at(way * 15.5, 6)), 4.6 + big, 3 + big, 'abc', 0.3);
		};
		const face = [look[0], look[1] - 1.5], turned = Math.abs(look[0]) > 3 ? Number(look[0] < 0) : -1;
		const rear = behind || (hand && hand[0] < -6);  // Swung back, the spoon is behind him too.
		if (hand && rear) spoon(...grip, angle, slide);
		if (turned >= 0) wing(turned);  // The far one is behind him.
		[-6, 6].forEach((side, index) => { const [fx, fy] = at(side + look[0] * 0.3, 14); stamp('foot', fx - 3 + index, Math.min(-6 - y, fy - 1) - feet[index]); });
		crest((dx, step) => at(look[0] * 0.3 + dx, -13 - step), lag);
		// The body is a ball with the bib tied around it, so both turn with his face.
		fill(cx, cy, Math.max(rx, ry), (dx, dy) => (dx / rx) ** 2 + (dy / ry) ** 2, (dx, dy) => {
			const [u, v] = [(dx * cos + dy * sin) * 15 / rx, (dy * cos - dx * sin) * 14 / ry];
			const [bu, bv] = [u - face[0] * 0.9, v - face[1] - 4.6 - (u - face[0] * 0.9) ** 2 * 0.012], far = Math.hypot(bu / 8.6, bv / 8.2);
			if (bv > -1 && bv < 1) return bv < 0 ? 'r' : 'R';
			if (bv > 0 && far < 1) {
				const [ex, ey] = [Math.floor(bu + 5.5), Math.floor(bv - 0.8)];
				if (far > 0.84) return Math.floor(Math.atan2(bv, bu) * 6) % 2 ? 'r' : 'w';
				return ex >= 0 && ex < 11 && egg[ey * 11 + ex] ? (ey > 3 ? 'Y' : 'y') : bu > 3 ? 's' : 'w';
			}
			return lit('abc', dx / rx, dy / ry);
		});
		const spots = [-6, 6].map((side) => at(face[0] + side * (Math.sign(side) === Math.sign(face[0]) ? 1 - Math.abs(face[0]) * 0.07 : 1), face[1] - 1.5));
		spots.forEach(([ex, ey], index) => {
			middle(eyes === 'x' && index ? 'X' : large(eyes), ex, ey);
			if (eyes === 'o' && big < 0.6) dot(Math.round(ex - 1.5), Math.round(ey - 2), 'w');
			if (big > 0.6) cheek(ex + (index ? 2 : -6), ey + 6, 5); else cheek(ex + (index ? 1.5 : -3.5), ey + 3);
		});
		middle(large(beak), ...at(face[0] * 1.15, face[1] + 1.6));
		if (hand && !rear) spoon(...grip, angle, slide);
		[0, 1].forEach((index) => index !== turned && wing(index));
		if (stars !== undefined) [0, 2.1, 4.2].forEach((off) => middle('star', cx + Math.cos(stars + off) * 15, cy - ry - 5 + Math.sin(stars + off) * 4));
	}

	// ---------- What Pib does ----------
	// His movements are flip-books, one drawing after the other: "3/1 x-52 f3 h-9,-2 a150 e- !hit" is 3 ticks long (1 in a
	// hurry, else left out). x, y: where; f: fat, squashed; t: tilt; l: where he looks; e: eyes; b: beak; h and a: hand and angle
	// of the spoon, h alone: it lies on the floor; s: the angle it came from; d: held further down; v and w: his wings; z: his feet; g: grown;
	// c: how high he is as a collar; !: what happens then.
	const HOME = -50, REST = { x: HOME, look: [4, 0], hand: [10, -3], angle: 80 };
	const KEYS = { x: 'x', y: 'y', f: 'fat', t: 'tilt', l: 'look', h: 'hand', a: 'angle', s: 'swing', z: 'feet', g: 'big', k: 'stars', d: 'slide', c: 'scarf', e: 'eyes', b: 'beak' };
	function drawing(text) {
		const [time, ...words] = text.trim().split(/\s+/), pose = { ...REST }, row = { pose, long: time.split('/').map(Number) };
		for (const [key, ...rest] of words) {
			const word = rest.join(''), value = word.includes(',') ? word.split(',').map(Number) : word ? Number(word) : null;
			if (key === '!') row.event = word;
			else if (key === '+') pose[word] = true;
			else if (key === 'v' || key === 'w') (pose.wings ||= [])[Number(key === 'w')] = value;
			else pose[KEYS[key]] = 'eb'.includes(key) ? word : value;
		}
		return row;
	}
	const each = (count, draw) => Array.from({ length: count }, (_, at) => draw(at)).join(';');
	function* run(script, events = {}) {
		for (const { pose, long, event } of script.split(';').map(drawing)) {
			const left = long[act.quick ? 1 : 0] || 0;
			if (left && event) (events[event] || EVENTS[event])();
			for (let at = 0; at < left; at += 1) { act.pib = pose; yield; }
		}
	}
	const throwUp = (kind, x, up, more) => act.bits.push({ kind, x, up, age: 0, ...more });
	const dust = (x, up = 2) => [-1, 1].forEach((way) => throwUp('dust', x + way * 9, up, { vx: way * 1.5, vy: 0.5 }));
	const chips = (x, up) => [-2.4, 1.4, 2.6].forEach((vx, at) => throwUp('chip', x, up, { vx, vy: 4.5 + at }));
	const bump = (power) => act.blocks.forEach((one, index) => { one.fall = power * (1.5 - index * 0.35); });
	const EVENTS = { land: () => dust(HOME), thud: () => { dust(HOME); bump(1.4); }, egg: () => { act.egg = shows(0).egg; } };
	// The page feels it: its parts go up two pixels and settle in two steps, those far from the toy last.
	const shown = (selector) => [...document.querySelectorAll(selector)].filter((one) => one.getClientRects().length);
	const jolt = (selector, by = -2) => canvas.hidden || shown(selector).reverse().forEach((part, at) => part.animate([by, by / 2, 0].map((y) => ({ translate: `0 ${y}px`, easing: 'steps(1)' })), { id: 'mixup', duration: 170 + at * 80, delay: at * 40 }));
	const near = () => (sheet.flip ? '.side' : '.sidebar-nav .px-nav');  // What is beside the toy
	const shows = (index) => act.blocks[index].queue.at(-1)?.face || act.blocks[index].now;
	const turn = (index, faces, folds = TURN) => faces.forEach((face, at) => act.blocks[index].queue.push({ face, folds: at === faces.length - 1 ? folds : RUSH }));
	function hit(index, faces, folds, power = 1) {
		turn(index, faces, folds);
		act.push = 1.6 * power * (index === 2 ? 0.5 : 1);
		throwUp('pow', -34, MIDDLE[index] + (index ? 0 : 8));
		if (power > 1) chips(-32, MIDDLE[index]);
		jolt(near());
	}
	const HITS = [  // The head: he has to jump. The belly: from the shoulder. The feet: low around himself.
		`3/1 f3 h-9,-2 a150 l4,-3; 2 f6 h-10,-4 a166 l4,-4 e-; 1/1 y10 f-4 h-3,12 a130 l4,-3; 1 y20 f-3 h5,13 a102 l4,-3; 2/2 y24 f-1 h9,7 a46 s126 ex l4,-3 !hit;
			2 y20 f-1 h9,8 a70 l4,-3; 1/1 y8 f-3 h10,7 a92 l4,-3; 2/1 f6 h10,-5 a70 l4,-4 !land; 2 f1 l4,-4`,
		'3/1 x-52 t-10 f1 h-11,4 a150 l4,-1; 3/1 x-53 t-15 f3 h-13,3 a172 e- l4,-1; 2/2 x-50 t8 h9,-1 a26 s150 d4 ex l5,0 !hit; 2/1 t4 h9,0 a50 l5,-1; 2 l4,-2',
		'3/1 x-52 f2 t8 h-14,-4 a176 l4,3; 3/1 x-53 f4 t12 h-16,-4 a188 e- l4,3; 2/2 x-52 f1 t-7 h-1,-8 a6 s-170 ex l4,1 !hit; 2/1 x-51 t-3 h3,-7 a22 l4,2; 2 l4,2',
	];
	const whack = (index, face, power) => run(HITS[index], { hit: () => hit(index, [face], TURN, power) });
	// He holds it back, and then he can't. The egg on his bib takes the shape of the head that is on top.
	const laugh = () => run(`4/2 f-3 ew l4,-4; 5 f-1 ew l0,0; 3/1 f4 ex l0,1 !egg; ${each(10, (at) => `1/1 e^ blaugh l${at % 8 < 4 ? 1 : -1},-1 ${at % 4 < 2 ? 'f4 h13,-5 a58' : 'y2 h13,-1 a70'}`)};
		1 h t-25 e^ blaugh l0,-1 v-14,9 w15,9 z0,3; 1 h x-48 y2 t-58 e^ blaugh l0,-1 v-14,9 w12,12; 2 h x-47 y-2 t-92 f5 ex blaugh l0,-1 v-12,-9 w12,14 !thud;
		${each(16, (at) => `1 h x-47 y-2 ex blaugh v-12,-9 z${at % 8 < 4 ? '4,0' : '0,4'} ${at % 4 < 2 ? 't-84 f2 w11,8' : 't-92 w11,6'}`)}; 1 h x-48 t-55 f2 e^; 1 h y7 t-12 f-3 e^; 2 f4 e^ l2,0 !land; 3 e^ l3,-1`);

	const SCENES = [
		// The first whole picture. There is nothing funny about it.
		function* (face) {
			for (const index of [0, 1, 2]) yield* whack(index, face);
			yield* run('4 l4,-4; 3; 4 l4,3; 9 l0,0 eh; 7 l0,0 eh f2 v-18,4 h15,3 a62; 3 l0,0 eh');
		},
		// The new head lands on the old belly.
		function* (face) { yield* whack(0, face); yield* laugh(); yield* whack(1, face); },
		// Three different pictures at once: his best so far
		function* (face) {
			yield* whack(0, face);
			yield* run(`5 f-3 ew l4,-3; 2 h f3 l4,-2; 1 h x-45 y6 f-2 l5,-1 v-12,9 w16,9; 1 h x-40 y4 l5,-1 v-6,10 w17,8;
				${each(20, (at) => `1 h x-37 t10 l5,-1 e^ ${at % 6 < 3 ? 'f1 v13,8 w17,-1' : 'v13,7 w17,-2'} ${at % 6 === 2 ? '!heart' : ''}`)}; 2 h x-43 l4,-2; 2 h x-47 l4,-2; 3 f3 l4,2; 6 l4,-2 e^`,
			{ heart: () => throwUp('heart', -44 + act.tick % 3 * 4, 44, { vx: act.tick % 2 ? 0.5 : -0.4, vy: 1.3 }) });
		},
		// Too hard: the belly goes round four times, and his head with it.
		function* (face) {
			const others = [act.faces.at(-2) || face, act.wood, act.faces[0] || face];
			yield* run(`5 x-53 t-14 f3 h-13,3 a172 l4,-1; ${each(4, (at) => `1 x${at % 2 - 54} t-20 f5 h-14,2 a184 ex l4,-1`)}; 2 x-50 t9 h9,-1 a24 s160 d4 ex l5,0 !hit;
				${each(16, (at) => `1 l${Math.round(Math.cos(at * 1.55) * 5)},-1 ew h12,-6 a40 f${at % 2}`)}; ${each(18, (at) => `1 x${HOME + Math.round(Math.sin(at / 2.6) * 3)} t${Math.round(Math.sin(at / 2.6) * 13)} e@ bround l0,0 h12,-9 a12 k${at * 0.4}`)};
				2 l-4,0 e-; 2 e-; 2 l-3,0 e-; 5 f1`, { hit: () => hit(1, [...others, ...others, face], TURN, 2.4) });
			yield* whack(2, face);
		},
		// From the turntable he reaches the head. Then he hits what he is standing on.
		function* (face) {
			yield* run(`2 f4 l4,-3; 1 x-45 y10 f-2 h4,8 l4,-3; 2 x-39 y8 f4 l4,-5; 4 x-39 y8 f-4 h5,11 a104 l4,-5; 3 x-39 y8 f-5 h1,12 a136 e- l4,-5; 2 x-39 y8 f-5 h6,13 a72 s136 ex l4,-5 !head;
				5 x-39 y8 f-2 h7,8 l4,-5; 3 x-39 y8 f1 h-11,6 a160 l4,4; 2 x-39 y8 f3 h-12,7 a172 l4,4 e-; 2 x-39 y8 f3 h4,-5 a-30 s150 l4,4 ex !feet;
				${[-37, -34, -29, -23, -16, -9, -4, -1, 0].map((x, at) => `1 x${x} y8 f-1 t${at < 6 ? -8 : 3} ew bround l${Math.max(0, 4 - at)},0 h13,2 a30 v-16,${6 + at % 2 * 3}`).join(';')};
				8 x0 y8 l0,0 h13,-3 ew; 2 x0 y8 l0,0 h13,-3 e-; 4 x0 y8 l4,1 h13,-3; 4 x0 y8 l-4,1 h13,-3; 2 x0 y8 f4 l-4,2 h13,-3; 1 x-14 y18 f-3 l-4,0 h12,4; 1 x-28 y21 f-2 l-4,0 h12,6; 1 x-41 y12 f-3 l-2,0 h12,6; 3 f5 l0,1 !land; 4`,
			{ head: () => hit(0, [face]), feet: () => { hit(2, [face], [1, 1, 2, 2, 3, 3, 4, 4, 5, 6]); act.ride = 9; } });
		},
	];
	// Two thirds match. The last one gets the smallest possible tap.
	function* shy(face) {
		yield* whack(0, face); yield* whack(1, face);
		const hide = 'h-7,-7 a24 +behind';
		yield* run(`3 l4,3; 10 l0,0 ${hide}; 2 l0,0 e- ${hide}; 5 l4,3 ${hide}; 7 l-2,-3 bround ${hide}; 3 x-53 l4,3 h11,-4 a24; 4 x-53 l4,3 h12,-3 a14 e-; 2 x-53 l4,3 h14,-3 a4 !tap; 13 x-53 l4,3 f-2 h10,-4 a34 ew; 6 l4,-1 f-1; 8 l0,0 e^ f1`,
			{ tap: () => { turn(2, [face], GENTLE); throwUp('pow', -34, MIDDLE[2] - 2, { small: true }); } });
	}
	// Nothing new: he looks about, and after a while he turns the spoon round and chews on it.
	function* wait() {
		for (let at = 0; act.ready <= act.seen || act.ready >= act.goal; at += 1) {
			const chew = at - 60, part = at % 44, munch = chew % 8 < 4;
			if (at === 52 && !act.seen) yield* whack(0, act.wood);  // Not even one yet: the same question again
			act.pib = drawing(chew < 0 ? `1 l${part < 16 ? '4,-3' : part < 28 ? '4,1' : part < 38 ? '0,0' : '3,0'} f${Number(at % 12 > 5)} ${part > 35 && part < 38 ? 'e-' : ''}`
				: chew < 4 ? `1 l3,1 h11,${chew - 6} a${[50, 20, -10, -40][chew]}`
				: `1 f1 l3,${chew % 90 < 60 ? 0 : -3} h13,${munch ? -5 : -6} d6 a${munch ? -30 : -27} ${munch ? 'bround' : ''} e${chew % 90 > 84 ? '-' : chew % 90 < 40 ? 'h' : 'o'}`).pose;
			yield;
		}
	}
	// It ducks, jumps up from below and lands.
	function* rise() {
		for (const lift of act.lift < 0 ? (act.quick ? [-20, 9, 13] : [-43, -46, -45, -22, 2, 13, 17, 15, 7]) : []) { Object.assign(act, { lift, knob: lift < 13 ? 0 : 2 }); yield; }
		if (act.lift) { Object.assign(act, { lift: 0, knob: 0, push: 1 }); bump(3); dust(-38); dust(38); jolt(near()); }
	}
	function* enter() {
		act.pib = null;
		yield* rise();
		const walk = (count, pose) => each(count, (at) => `1/1 x${mix(-84, HOME, (at + 1) / count)} ${pose(at)}`);
		if (act.quick) yield* run(`${walk(4, (at) => `y${at % 2 * 3} t16 l5,0 h-10,2 a165 z${at % 2 ? '3,0' : '0,3'}`)}; 1/1 x-46 t-14 f2 h-10,5 a140 !land`);
		else {
			yield* run(`${walk(15, (at) => `y${Number(at % 4 > 1)} h-11,-5 a202 ${at % 8 < 4 ? 't7 z2,0' : 't-5 z0,2'}`)}; 4/1 l4,-4 h-11,-5 a202;
				1 y8 f-3 h-11,-2 a190; 1 y11 f-2 h-11,0 a180; 1 y4 f-3 h-11,2 a170; 4 f7 h-13,-4 a176 e- l2,1 !bump; 3 f2 l4,-2 h-13,-4 a176`, { bump: () => { bump(4.4); dust(HOME); act.push = 0.8; } });
			// He spits in no hands at all.
			const spit = '2 h l0,3 v-7,-2 w7,-2 f2; 2 h l0,3 v-7,-2 w7,-2 f-1 bround !spit';
			if (!act.ready) yield* run(`4 h l0,3 v-7,-2 w7,-2; ${spit}; ${spit}; ${each(10, (at) => `1 h l0,3 eh ${at % 2 ? 'v-5,1 w2,-1' : 'v-3,-1 w4,1'}`)}; 3 f3 l4,2`,
				{ spit: () => [-3, 3].forEach((dx) => throwUp('drop', HOME + dx, 18, { vx: dx / 6, vy: -0.4 })) });
		}
	}
	function* install() {
		if (!act.late) yield* enter();
		for (;;) {
			yield* wait();
			const { ready } = act, face = act.faces[ready - 1];
			if (act.quick) {  // In a hurry he takes the newest one each time, for the next block in the row.
				for (let left = 2; left && shows(act.hits % 3) === face; left -= 1) act.hits += 1;
				yield* whack(act.hits++ % 3, face, 1.2);
				if ((act.beats += 1) === 4) yield* laugh();
				act.seen = [0, 1, 2].every((index) => shows(index) === face) ? ready : ready - 1;
			} else {
				act.seen = ready;
				yield* ready === act.goal - 1 ? shy(face) : SCENES[act.scene % SCENES.length](face);
				act.scene += 1;
			}
		}
	}

	// ---------- The endings ----------
	// The picture that is put together in the end: somebody with feet, if there is one
	const newest = () => act.last ||= act.faces.findLast((face) => face?.alive) || act.faces.filter(Boolean).at(-1) || kept;
	// Where the head flies after the last hit: over the panels, back along the top edge of the dialogue box in one roll
	// over its four sides, and in the end down on the toy. On its way it turns through all the new pictures.
	function* flight(own, others) {
		const { near: from, far, ledge, floor } = sheet, stop = Math.max(from + 34, ledge > 60 ? 34 : 74), start = Math.min(stop + 204, far - 32);
		const face = (at) => (at > 0 && at < 7 && others.length ? others[(at - 1) % others.length] : own);
		const show = (x, up, spin, at = 7, fold = 0) => { act.flying = { x, up, spin, fold, now: face(at), next: face(at + 1) }; };
		const arc = (one, two, top) => { const high = (Math.sqrt(top - one) + Math.sqrt(top - two)) ** 2; return (share) => mix(one, two, share) + high * share * (1 - share); };
		const out = arc(MIDDLE[0], ledge + 19, Math.max(ledge + 70, Math.min(floor - 40, ledge + 170)));
		for (let at = 1; at < 10; at += 1) { show(mix(0, start, at / 10), out(at / 10), at * 36, Math.floor(at / 3), [0, 2, 4][at % 3]); yield; }
		const clack = (x) => { for (const way of [-1, 1]) throwUp('dust', x + way * 30, ledge + 2, { vx: way * 2, vy: 0.4 }); };
		show(start, ledge + 19, 0, 3); clack(start); yield; yield;
		let foot = start - 32;  // It tips over the corner in front of it.
		for (const [side, steps] of [[45, 90], [40, 90], [35, 70, 90], [25, 55, 90]].entries()) {
			const [a, b] = side % 2 ? [19, 32] : [32, 19];
			for (const step of steps) {
				const way = step * Math.PI / 180;
				show(foot + a * Math.cos(way) - b * Math.sin(way), ledge + a * Math.sin(way) + b * Math.cos(way), side * 90 + step, 3 + side + (step === 90), step === 90 ? 0 : step < 50 ? 2 : 4);
				yield;
			}
			foot -= 2 * b;
		}
		// It stands there and watches, with one last wobble.
		const rock = (spin) => show(stop - Math.sign(spin), ledge + 19 + Math.abs(spin) * 0.4, spin);
		for (const spin of [5, 0, -3, 0]) { rock(spin); yield; }
		while (!act.call) yield;
		for (const spin of [-6, -9]) { rock(spin); yield; }
		const home = arc(ledge + 19, 60, Math.max(ledge + 34, 142));
		for (let at = 1; at < 7; at += 1) { show(mix(stop, 0, at / 7), home(at / 7), Math.sin(at / 7 * Math.PI) * 26); yield; }
	}
	// The picture is put together, all three at once. It bores him, so he puts his own head on it.
	function* finale() {
		yield* rise();
		act.open = true; layout();
		const all = act.faces.filter(Boolean), { x, y = 0 } = act.pib || { x: -84 }, sit = 'h x0 y29 l0,0 +over', others = [...all, act.wood, ...all, act.wood].slice(-3);
		[2, 1, 0].forEach((index, order) => { act.blocks[index].queue = []; turn(index, [...others.slice(0, order), null], [3, 4, 5, 6]); });
		yield* run(`1 x${mix(x, HOME, 0.4)} y${y * 0.5 + 3} f-2 ew; 1 x${mix(x, HOME, 0.8)} y${y * 0.2 + 2} ew l4,3; 1 x-52 f2 ew l4,-3; 1 l4,-4 !pop; 2 l0,0 eh;
			1 x-52 f4 h-12,-1 a172 l4,-4; 2 x-53 f7 h-13,-4 a186 l4,-5 e-; 1 y13 f-4 h0,13 a118 l4,-4; 2 x-46 y25 f-2 h10,8 a50 s146 l4,-3 ex !off; 1 h x-47 y12 f-3 l4,-5; 1 h x-47 f6 l4,-5 !land;
			2 h x-47 l3,-5 ew bround; 1 h x-47 l5,-5 ew bround; 1 h x-47 f4 l5,-2; 1 h x-43 y14 f-3 t6 l4,-3 z0,3 v-13,2 w13,11; 1 h x-34 y27 f-3 t6 l4,-3 z3,0 v-13,10 w13,3; 1 h x-23 y40 f-3 t6 l4,-3 z0,3 v-13,2 w13,11; 1 h x-10 y49 f-3 t6 l2,-1 z3,0 v-13,10 w13,3;
			1 ${sit} y33 f5 ex !sit; 1 ${sit} f7 e-; ${each(5, (at) => `1 h x${at % 2} +shape ${at === 2 ? '!strain' : ''}`)};
			1 ${sit} g0.5 f-3 ex !puff; 1 ${sit} g1.05 f4 e^ v-36,10 w36,10; 1 ${sit} g0.95 f-4 e^ blaugh v-37,2 w37,2; 1 ${sit} g1.02 f2 e^ blaugh v-38,9 w38,9; 1 ${sit} g1 f-1 e^ blaugh v-37,5 w37,5; 2 ${sit} g1 e^ blaugh v-38,8 w38,8;
			1 ${sit} g1 e- l0,1 !call; 3 ${sit} g1 l-5,-1 v-34,-6 w34,-6; 1 ${sit} g1 e- l0,0 v-34,-6 w34,-6; 3 ${sit} g1 l5,-1 v-34,-6 w34,-6; 1 ${sit} g0.95 l3,-4 bround v-36,2 w36,2;
			1 h c2 ex !squash; 1 h c5 ex; 1 h c10 ex; 1 h c6 ex; 2 h c8 eu; 4 h c7 e1; 1 h c9 e1; 2 h c6 eu bround !sigh; 1 h c7 eu`,
		{ pop: () => { act.pop = 5; }, sit: () => { bump(2); act.push = 0.8; }, puff: () => { bump(2.4); chips(0, 66); }, call: () => { act.call = true; },
			strain: () => [-22, 22].forEach((dx) => throwUp('drop', dx, 70, { vx: dx / 16, vy: 3 })), sigh: () => throwUp('dust', 2, 36, { vx: 1.6, vy: -0.2 }),
			off: () => { const face = newest(); act.blocks[0].gone = true; act.flight = flight(face, all.filter((one) => one !== face).slice(-6)); Object.assign(act, { push: 2.6 }); throwUp('pow', -34, 66); chips(-30, 62); jolt(near(), -4); },
			squash: () => { Object.assign(act, { flight: null, flying: null, push: 2, pop: 5 }); Object.assign(act.blocks[0], { gone: false, y: 0, fall: 0, now: newest(), queue: [] }); bump(2); chips(0, 44); dust(-40, 40); dust(40, 40); jolt(near(), -4); } });
	}
	// The belly jams halfway. He pushes, looks under it, looks at you, and has never seen that spoon before.
	function* flop() {
		yield* rise();
		const { x, y = 0 } = act.pib || { x: -84 }, face = newest() || act.wood, { wood: bare } = act;
		act.blocks.forEach((one, index) => { Object.assign(one, { queue: [], fold: 0, at: undefined }); if (index !== 1 && one.now !== face) turn(index, [face], [2, 3, 4, 5, 6]); });
		yield* run(`1 x${mix(x, HOME, 0.5)} y${y * 0.4}; 3 x-52 t-10 f1 h-11,4 a150 l4,-1; 3 x-53 t-15 f3 h-13,3 a172 e- l4,-1; 2 x-50 t9 h9,-1 a24 s160 d4 ex l5,0 !jam; ${each(6, (at) => `1 x-52 t2 ex h9,0 d4 f${at % 2} a${28 + (at % 2 ? 9 : -5) * (1 - at / 7)}`)}; 6 x-52 ew l4,-4 f-2;
			${each(12, (at) => `1 h t16 l5,-1 ex v14,9 w16,0 ${at % 2 ? 'x-38 f2' : 'x-39'} ${at % 4 === 1 ? '!shove' : ''}`)}; 2 h x-44 l5,0; 7 h x-43 t24 f1 l5,-4; 8 x-47 l0,0 ew bround; 2 x-47 l0,0 e-;
			3 x-49 f3 l3,2 h6,-9 a16; 4 x-49 f6 l3,3 h3,-10 a4; 3 h f3 l0,1; 2 h x-51 l-3,-1`,
		{ shove: () => { act.push = 0.8; }, jam: () => { Object.assign(act.blocks[1], { now: bare, queue: [{ face: bare, folds: [1, 2] }], stuck: true }); act.push = 5; throwUp('pow', -34, MIDDLE[1]); chips(-30, MIDDLE[1]); jolt(near(), -4); } });
	}
	// While GitHub is asked, the block that looks out turns slowly. If something is waiting, it asks what that is.
	function* look() {
		if (act.lift > SUNK) for (const lift of [2, -6, -20, -33, SUNK]) { act.lift = lift; yield; }  // Something still stands there.
		act.pib = null;
		for (;;) { turn(0, [act.plain], GENTLE); for (let left = 20; left; left -= 1) yield; }
	}
	function* ask() { Object.assign(act, { lift: SUNK, pib: null, pop: 5 }); turn(0, [act.plain, act.wood]); for (let left = 12; left; left -= 1) yield; }
	// What stays: a still picture, without a timer
	function settle(scene) {
		timer = clearInterval(timer);
		const [good, bad] = [scene === 'done', scene === 'failed'], face = ((good || bad) && newest()) || (good ? finish(painted(0)) : scene === 'idle' ? act.plain : act.wood);
		if (good) kept = face;
		Object.assign(act, { rest: scene, play: null, flight: null, open: false, call: false, lift: good || bad ? 0 : SUNK, sway: 0, push: 0, knob: 0, bits: [], flying: null, lag: 0 });
		act.blocks = [0, 1, 2].map((index) => ({ now: bad && index === 1 ? act.wood : face, next: act.wood, queue: [], y: 0, x: bad ? [-3, 1, 2][index] : 0, fold: bad && index === 1 ? 2 : 0 }));
		act.pib = bad ? drawing('1 h x-51 l-3,-2 bround').pose : good ? drawing('1 h c7 eu +asleep').pose : null;
		again();
	}

	// ---------- Running it ----------
	const DRAW = {
		dust: ({ x, up, age }) => age < 6 && oval(x, -up, 4 - age * 0.55, 3.4 - age * 0.5, 'wsS', ''),
		chip: ({ x, up, age }) => stamp(age % 4 < 2 ? 'chip' : 'curl', x, -up),
		drop: ({ x, up }) => stamp('drop', x, -up),
		heart: ({ x, up, age }) => age < 18 && stamp('heart', x + (age % 8 < 4 ? 0 : 1), -up),
		pow: ({ x, up, age, small }) => { for (let at = 0; age < 3 && at < 8; at += 1) for (let far = 2 + age * 3; far < (small ? 3 : at % 2 ? 5 : 7) + age * 3; far += 1) dot(x + Math.cos(at * Math.PI / 4) * far, Math.sin(at * Math.PI / 4) * far - up, age ? 'l' : 'w'); },
	};
	function paint() {
		const { w, h, px } = sheet, { pib: pose, bits, flying, egg, lag } = act, me = () => (pose.scarf ? collar({ ...pose, lag }) : pose.shape ? squeeze({ ...pose, like: newest() }) : pib({ ...pose, egg, lag }));
		px.fill(0);
		sheet.oy = sheet.floor - Math.min(0, act.lift);  // Less than nothing: everything sinks below the edge.
		tower();
		if (pose && !pose.hand) spoon(HOME - 11, -3, 2);
		if (pose?.swing) {  // The trace of the spoon: thick where it is now
			const [cx, cy] = [pose.x + pose.hand[0], -(pose.y || 0) - 18 - pose.hand[1]], low = pose.swing < 0 ? 0.35 : 1;
			for (let at = 0; at < 1; at += 0.012) for (let far = 17 + at * 11; far < 29; far += 0.7) { const way = mix(pose.angle, pose.swing, at) * Math.PI / 180; dot(cx + Math.cos(way) * far, cy - Math.sin(way) * far * low, '~'); }
		}
		if (pose?.over) sheet.low = sheet.oy - STANDS[0];  // He sits on the belly, so what is below that is hidden.
		if (pose) me();
		sheet.low = h;
		if (flying) toss(flying);
		bits.forEach((bit) => DRAW[bit.kind](bit));
		canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(px.buffer), w, h), 0, 0);
	}
	function move(one) {
		const [job] = one.queue;
		one.fold = 0;
		if (job) {
			one.next = job.face || newest() || act.wood;
			one.at = Math.min((one.at ?? -1) + 1, job.folds.length - 1);
			one.fold = job.folds[one.at];
			if (one.at === job.folds.length - 1 && !one.stuck) {
				Object.assign(one, { now: one.next, at: undefined }).queue.shift();
				if (!one.queue.length) act.push += 0.5;  // Clack
			}
		}
		if (!one.fall && !one.y) return;
		one.y += one.fall; one.fall -= 1.6;
		if (one.y > 0) return;
		Object.assign(one, { y: 0, fall: one.fall < -4 ? 2.4 : 0 });
	}
	function step() {
		const old = act.pib; act.tick += 1;
		if (act.play.next().done) { settle(act.after); return; }
		act.blocks.forEach(move);
		// The tower gives way and swings back.
		act.speed = (act.speed + act.push - act.sway * 0.55) * 0.72; act.sway += act.speed; act.push = 0;
		if (act.pop) act.knob = [0, 1, 3, 5, 6][act.pop -= 1];
		if (act.ride) { act.ride -= 1; act.table += 0.28; }
		// His tuft follows a little late.
		const [dx, dy, turned] = act.pib && old ? [act.pib.x - old.x, (act.pib.y || 0) - (old.y || 0), act.pib.look[0] - old.look[0]] : [0, 0, 0];
		act.whip = (act.whip - dx * 0.5 + dy * 0.25 - turned * 0.3 - act.lag * 0.5) * 0.7;
		act.lag = clamp(act.lag + act.whip, -7, 7);
		act.bits = act.bits.filter((bit) => (bit.age += 1) < (bit.kind === 'chip' ? 11 : 24) && (bit.up += bit.vy || 0) > 0);
		for (const bit of act.bits) { bit.x += bit.vx || 0; if (bit.kind === 'chip' || bit.kind === 'drop') bit.vy -= 1.1; }
		act.flight?.next();
		paint();
	}
	// The toy stands at the bottom of the sidebar. In a narrow window it stands on the dialogue box, in front of the
	// empty side of both panels, or if those are side by side at the bottom of the window. Pib comes from the right there.
	// For the whole ending the canvas is as wide as the page. It is not in the sidebar, which scrolls, and nothing
	// on the page moves below the head, so that a browser never puts the layers in a wrong order for a moment.
	function layout() {
		const [bar, tab, row, pair, talk] = ['.sidebar', '.sidebar-nav .px-nav', '.update-content .px-row', '.pair', '#update-dialogue'].map((selector) => shown(selector).at(-1)?.getBoundingClientRect());
		const wide = innerWidth > 760, stacked = innerWidth < 536, free = stacked ? 999 : innerHeight - (wide ? tab : row || talk).bottom;
		const unit = !stacked && free > 200 ? 2 : 1, room = Math.floor(bar.width / 2), host = stacked ? document.querySelector('.pair') : document.body, all = Math.ceil(innerWidth / unit);
		if (canvas.parentNode !== host) host.append(canvas);
		const w = act.open ? all : wide ? room + 14 : 130, h = stacked ? Math.floor(talk.top - pair.top) + 24 : Math.ceil(innerHeight / unit);
		const ox = wide ? 67 + Math.max(0, Math.floor((room - 105) / 2)) : w - Math.floor((innerWidth - pair.right) / unit) - 67, left = wide ? 0 : innerWidth - w * unit;
		// Where the dialogue box begins and ends for the toy, and how high its upper edge is
		const ends = [talk.left, talk.right].map((edge) => Math.round((edge - left) / unit - ox) * (wide ? 1 : -1)).sort((one, two) => one - two);
		sheet = { w, h, ox, floor: h - (stacked ? 0 : 2), flip: !wide, low: h, px: new Uint32Array(w * h), near: ends[0], far: ends[1], ledge: stacked ? 0 : Math.round((innerHeight - talk.top) / unit) - 2 };
		Object.assign(canvas, { width: w, height: h, hidden: free < 110 });
		Object.assign(canvas.style, { position: stacked ? 'absolute' : 'fixed', left: `${stacked ? left - Math.round(pair.left) : left}px`, bottom: stacked ? `${Math.round(pair.bottom - talk.top)}px` : '0', width: `${w * unit}px`, height: `${h * unit}px` });
	}
	function again() { layout(); paint(); }

	// ---------- The files ----------
	function begin(files) {
		// At most eight pictures, evenly over the install. at says how many files must be there before one is.
		const list = [...(files?.added || []), ...(files?.modified || [])].map(String), goal = Math.min(8, list.length || 7), total = list.length || goal;
		const samples = Array.from({ length: goal }, (_, index) => {
			const [from, to] = [index, index + 1].map((part) => Math.ceil(part * total / goal)), at = list.slice(from, to).findLastIndex((path) => path.startsWith('front'));
			return { at: at < 0 ? to : from + at + 1, path: list[at < 0 ? to - 1 : from + at] };
		});
		const [plain, asks] = act ? [act.plain, act.wood] : [wood(false), wood(true)];
		act = {
			plain, wood: asks, samples, goal, total, all: total + (files?.deleted?.length || 0), known: list.length > 0, have: 0, ready: 0, seen: 0, came: 0, faces: [], flight: null, call: false,
			tick: 0, scene: 0, hits: 0, beats: 0, quick: false, late: 0, egg: [], bits: [], lift: SUNK, sway: 0, speed: 0, push: 0, knob: 0, pop: 0, ride: 0, table: 0, lag: 0, whip: 0,
			blocks: [0, 1, 2].map(() => ({ now: asks, next: asks, queue: [], y: 0, fall: 0 })),
		};
		canvas.removeAttribute('data-pictures');
	}
	function load(have) {
		const mine = act;
		act.have = Math.max(act.have, have);
		act.samples.forEach((sample, index) => {
			if (sample.asked || sample.at > act.have) return;
			sample.asked = true;
			const ready = (art, alive) => { mine.faces[index] = { ...finish(art), alive }; if (mine === act) arrive(); };
			const own = () => ready(painted(index));  // One of ours for a picture that can't be shown
			if (!sample.path || document.body.classList.contains('ankimon-sprites-hidden')) { own(); return; }
			const image = new Image();
			image.onerror = own;
			image.onload = () => {
				let picture = null;
				try { picture = trim(image); } catch { /* A page that may not read its own files */ }
				if (!picture) { own(); return; }
				if (mine === act) canvas.setAttribute('data-pictures', '');
				ready(fit(picture), sample.path.startsWith('front'));
			};
			image.src = `../../user_files/sprites/${sample.path.split('/').map(encodeURIComponent).join('/')}?v=${Date.now()}`;
		});
	}
	function arrive() {
		let ready = 0;
		while (act.faces[ready]) ready += 1;
		if (ready === act.ready) return;
		act.quick = act.live && (act.tick - act.came) / (ready - act.ready) < 14;
		Object.assign(act, { came: act.tick, ready });
		if (act.rest) { act.last = null; settle(act.rest); }
		else if (ready <= act.late || still.matches) {  // Whoever comes back finds the blocks as far as they are by now.
			act.blocks.forEach((one, index) => { one.now = act.faces[Math.max(0, ready - 1 - index)]; });
			act.seen = ready;
			again();
		}
	}
	function start(play, after) {
		if (still.matches) { settle(after); return; }
		Object.assign(act, { play, after, rest: '' });
		again();
		timer ||= setInterval(step, BEAT);
	}

	window.updateAnimations['sprites-mixup'] = ({ view, phase, percent, detail, files }) => {
		const last = before, fresh = phase !== last;
		before = view === 'sprites' ? phase : '';
		if (!before) {
			timer = clearInterval(timer); act = null;
			removeEventListener('resize', again); canvas.remove();
			document.getAnimations().forEach((one) => one.id === 'mixup' && one.cancel());
			return;
		}
		if (!act) { mixPaint(); begin(files); addEventListener('resize', again); }
		if (phase === 'installing') {
			if (fresh) { timer = clearInterval(timer); begin(files); }
			// "Downloading (3/7)" means that two are there.
			const next = act.known && detail?.match(/\((\d+)\/\d+\)/)?.[1], have = Math.max(next ? next - 1 : 0, Math.min(act.total, Math.round((percent || 0) / 95 * act.all)));
			if (fresh) {
				Object.assign(act, { live: true, late: last ? 0 : Math.max(0.5, act.samples.filter(({ at }) => at <= have).length) });
				if (!last || still.matches) Object.assign(act, { lift: 0, pib: drawing('1').pose });
				if (still.matches) again(); else start(install(), '');
			}
			load(have);
		} else if (phase === 'done' || phase === 'failed') {
			act.live = act.quick = false;
			if (last === 'installing') { if (phase === 'done') load(act.total); start(phase === 'done' ? finale() : flop(), phase); }
			else if (fresh) {
				if (files) { begin(files); act.samples.splice(0, act.goal - 1); }
				settle(phase);
				if (files && phase === 'done') load(act.total);
			}
		} else if (phase === 'checking') {
			if (fresh) { const { lift, blocks, pib: he } = act; begin(null); settle('idle'); if (!lift) Object.assign(act, { lift, blocks, pib: he }); start(look(), 'idle'); }
		} else {
			const rest = phase === 'idle' && files ? 'asks' : 'idle';
			if (last === 'checking' && rest === 'asks') start(ask(), rest);
			else if (fresh || (act.rest && act.rest !== rest)) settle(rest);
		}
	};
})();
