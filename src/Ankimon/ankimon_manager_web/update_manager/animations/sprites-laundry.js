// Sprites: a red sock got in with the wash. Every picture that has been downloaded comes out of
// the wringer and onto a clothesline, pinker than the one before, until the door bursts and the
// sock takes its color back. One canvas lies over the page, in dots of 2 x 2 pixels (1 x 1 where
// there is little room), and a clock of 50 ms runs only while something moves.
(() => {
	'use strict';
	const WIDE = 84, HIGH = 84;  // The machine, in dots. Its wringer reaches 62 further left.
	const MOST = 7;  // Pictures in one wash, however many files there are
	const UP = 14;   // Room above the line, for ears and horns
	const ART = {
		sock: `..xxxxxxxxxxx....... .xllhlhmhmhmsx...... .xccccccccccsx...... .xlhhlhmhmhmsx...... .xccccccccccsx...... .xlhhlhmhmhmsx...... .xxssssssssdxx...... ..xlhhhmmmmsx.......
			..xlhhhmmmmsx....... ..xlhhhmmmmsx....... ..xlhhhmmmmsx....... ..xlhhhmmmmsx....... ..xlhhhmmmmsx....... ..xlhhhmmmmmsx...... .xclhhhmmmmmmsxx.... xccclhhhmmmmmmmsxx.. xcccchhhmmmmmmcccsx.
			xcccchhhmmmmmccccssx .xcccshhmmmmmccccssx .xssshhmmmmmmccccssx ..xxsmmmmmmmsccsssx. ....xxssssssssssxx.. ......xxxxxxxxxx....`,
		// The same sock from near by, for the glass, the flight and the line
		big: `....xxxxxxxxxxxxxxx........... ...xlhhhshhsmmsmsdsx.......... ..xllhhhshhsmmsmsdssx......... ..xwwccclcclclhllmhhx......... ..xwwccclcclclhllmhhx......... ..xllhhhshhsmmsmsdssx.........
			..xwwccclcclclhllmhhx......... ..xwwccclcclclhllmhhx......... ..xsssssssssddddddddx......... ...xllhhhhmmmmmsssdx.......... ...xllhhhhmmmmmsssdx.......... ...xllhhhhmmmmmsssdx..........
			...xllhhhhmmmmmsssdx.......... ...xllhhhhmmmmmsssdx.......... ...xllhhhcmcmmmsssdx.......... ...xllhhhhcmmmmsssdx.......... ...xllhhhcmcmmmsssdx.......... ...xllhhhhmmmmmsssdx..........
			...xllhhhhmmmmmsssdx.......... ...xllhhhhmmmmmsssdx.......... ..xssshhhhmmmsshhssx.......... .xcccsshhmmmsmhmssslxx........ .xcccccshmmmmmssmmshllxx...... xccccccssmmmmsmmmmmmhhlmxx....
			xcccccccsmmmmmmmmmmmmmhswwxx.. xccccccccsmmmmmmmmmmmmmsccwwx. xlcccccccsmmmmmmmmmmmmsscccllx xllccccccsmmmmmmmmmmmmsccccllx xllllccccsmmmmmmmmmmmmsccclllx xhllllllldssssssssssssdllllllx
			.xhlllllldssssssssssssddlllllx ..xhhlllldsssssssssssssdllllx. ...xxhhhddddddddddddddddllxx.. .....xxxxxxxxxxxxxxxxxxxxx....`,
		peg: '.OOO. OpppO OpbqO OssdO OpbqO OpOqO OpOqO .O.O.',
	};
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const { round, floor, ceil, sin, cos, exp, min, max, abs, sign, PI } = Math;
	const clamp = (value, low, high) => max(low, min(high, value));
	let pen = null;    // What is being drawn on
	let yard = null;   // Everything that is on the page
	let known = null;  // The files of the last update. The page forgets them when the work ends.

	// ---------- Drawing ----------
	const canvas = (width, height) => Object.assign(document.createElement('canvas'), { width: max(1, width), height: max(1, height) }).getContext('2d', { willReadFrequently: true });
	const px = (paint, x, y, w = 1, h = 1) => { pen.fillStyle = paint; pen.fillRect(x, y, w, h); };
	const half = (y, rx, ry) => floor(rx * Math.sqrt(max(0, 1 - y * y / ((ry + .4) * (ry + .4)))) + .35);
	const disc = (paint, cx, cy, rx, ry = rx) => { for (let y = -ry; y <= ry; y += 1) { const w = half(y, rx, ry); px(paint, cx - w, cy + y, w * 2 + 1); } };
	const each = (list, work) => list.forEach((item, n) => work(...item, n));
	function draw(w, h, work) {
		const before = pen;
		pen = canvas(w, h);
		work();
		const { canvas: picture } = pen;
		pen = before;
		return picture;
	}
	function only(shape) {
		pen.globalCompositeOperation = 'destination-in';
		pen.drawImage(shape, 0, 0);
		pen.globalCompositeOperation = 'source-over';
	}
	function mix(first, second, share) {
		const one = canvas(1, 1);
		each([[first, 1], [second, share]], (fillStyle, globalAlpha) => Object.assign(one, { fillStyle, globalAlpha }).fillRect(0, 0, 1, 1));
		return `#${[...one.getImageData(0, 0, 1, 1).data.slice(0, 3)].map((part) => part.toString(16).padStart(2, '0')).join('')}`;
	}
	// Light to dark, with w for the shine and x for the outline
	const ramp = (paint) => ({ w: 'white', c: mix(paint, 'white', .62), l: mix(paint, 'white', .5), h: mix(paint, 'white', .22), m: paint, s: mix(paint, 'black', .22), d: mix(paint, 'black', .42), x: mix(paint, 'black', .74) });
	const stitch = (art, tones) => {
		const rows = art.split(/\s+/);
		return draw(rows[0].length, rows.length, () => rows.forEach((row, y) => [...row].forEach((tone, x) => { if (tones[tone]) px(tones[tone], x, y); })));
	};
	const turned = (picture, quarters) => {
		const { width: w, height: h } = picture, flat = quarters % 2;
		return draw(flat ? h : w, flat ? w : h, () => {
			pen.translate(pen.canvas.width / 2, pen.canvas.height / 2);
			pen.rotate(quarters * PI / 2);
			pen.drawImage(picture, -w / 2, -h / 2);
		});
	};

	// ---------- Cloth ----------
	// Cuts a picture out, finds two places for the pegs and lets it hang from there: each column
	// moves up or down, so that the pegs are level, the middle sags and the ends droop.
	function hang(image, scale = 1) {
		let w = max(1, round((image.naturalWidth || image.width) * scale));
		const h = max(1, round((image.naturalHeight || image.height) * scale));
		const whole = draw(w, h, () => { pen.imageSmoothingEnabled = false; pen.drawImage(image, 0, 0, w, h); });
		let ends;  // The first and the last dot of every column
		try {
			const { data } = whole.getContext('2d').getImageData(0, 0, w, h);
			ends = Array.from({ length: w }, (_, x) => { const solid = Array.from({ length: h }, (__, y) => y).filter((y) => data[(y * w + x) * 4 + 3] > 60); return solid.length ? [solid[0], solid.at(-1)] : null; });
		} catch { ends = Array.from({ length: w }, (_, x) => (x > w * .2 && x < w * .8 ? [round(h * .2), round(h * .8)] : null)); }
		const from = ends.findIndex(Boolean);
		if (from < 0) return null;
		ends = ends.slice(from, ends.findLastIndex(Boolean) + 1).map((end) => end || [h, 0]);
		w = ends.length;
		const top = ends.map(([y]) => y), high = min(...top), tall = max(...ends.map(([, y]) => y)) - high + 1;
		// Pegs like a high spot, not too close to the middle.
		const bite = (low, limit, ideal) => {
			const cost = (x) => top[x] + abs(x - w * ideal) * .3;
			return top.reduce((best, _, x) => (x >= w * low && x <= w * limit && cost(x) < cost(best) ? x : best), min(w - 1, round(w * ideal)));
		};
		const a = bite(.06, .42, .2), b = max(a + 4, bite(.58, .94, .8));
		const slope = clamp(((top[b] ?? top[a]) - top[a]) / (b - a), -.3, .3), base = min(top[a], (top[b] ?? top[a]) - slope * (b - a));
		const shift = (x, limp) => {
			const out = max(a - x, x - b);
			return UP - round(base + slope * (x - a)) + (limp ? round(out > 0 ? min(5, out * .3) : 2.2 * sin(PI * (x - a) / (b - a))) : 0);
		};
		const sheet = (limp) => draw(w, UP + tall + 14, () => { for (let x = 0; x < w; x += 1) pen.drawImage(whole, from + x, 0, 1, h, x, shift(x, limp), 1, h); });
		return {
			w, tall, wet: sheet(true), dry: sheet(false), plain: draw(w, tall, () => pen.drawImage(whole, -from, -high)), dyed: {},
			pegs: [a, b].map((x) => [x - round(w / 2), clamp((top[x] ?? 0) + shift(x) - UP, 0, 6)]),
			drips: [.3, .5, .7].map((share) => floor(w * share)).map((x) => [x - round(w / 2), ends[x][1] + shift(x, true) - UP + 1]),
		};
	}
	// The dye keeps to the shape of the picture, and dark parts turn pink as well. The first one is
	// clean but for a blush on its hem. When the pink leaves, the true color climbs up in six steps,
	// and the pink is darkest just above it.
	function dye(cloth, level, dry, front = 0) {
		const plain = dry ? cloth.dry : cloth.wet, { width: w, height: h } = plain;
		if (!level) return plain;
		return cloth.dyed[`${level}${dry}${front}`] ||= draw(w, h, () => {
			const { pink, berry } = yard, share = [.4, .24, .35, .48, .64, .82, 1][level - 1], hem = UP + cloth.tall - 5, deep = mix(pink.m, berry.m, share), edge = mix(deep, berry.d, .45);
			pen.drawImage(plain, 0, 0);
			each([['multiply', mix(pink.h, berry.h, share), .85], ['color', deep, 1], ['screen', berry.s, .35]], (blend, paint, part) => {
				Object.assign(pen, { globalCompositeOperation: blend, globalAlpha: min(1, share * part) });
				if (level > 1) px(paint, 0, 0, w, h);
				else for (let x = 0; x < w; x += 1) px(paint, x, hem - x % 2, 1, h);
			});
			Object.assign(pen, { globalAlpha: 1, globalCompositeOperation: 'source-atop' });
			for (let x = 0; front && x < w; x += 1) {
				const y = UP + cloth.tall + 3 - round((cloth.tall + 3) * front / 6 + 1.6 * sin(x * .32 + front * 2));
				px(edge, x, y - 2, 1, 2);
				pen.drawImage(plain, x, y, 1, h, x, y, 1, h);
			}
			only(plain);
		});
	}
	// What hangs there when a picture can't be shown: a pillowcase, a towel, long johns
	const LINEN = [
		({ x, l, m, s, w }) => draw(40, 46, () => {
			px(x, 0, 0, 40, 46); px(w, 1, 1, 38, 44); px(l, 26, 1, 7, 44); px(m, 33, 1, 6, 44); px(m, 9, 5, 1, 26); px(m, 21, 9, 1, 24);
			px(s, 1, 36, 38); px(m, 1, 37, 38); [8, 19, 30].forEach((at) => px(x, at, 40, 2, 2));
		}),
		({ x, l, m, w }) => draw(28, 50, () => {
			px(x, 0, 0, 28, 47); px(w, 1, 1, 26, 45); px(l, 20, 1, 7, 45); px(m, 24, 1, 3, 45);
			[6, 11, 34, 39].forEach((y) => { px(yard.sea.h, 1, y, 26, 3); px(yard.sea.m, 20, y, 7, 3); });
			for (let at = 1; at < 28; at += 3) px(x, at, 47, 1, 3);
		}),
		({ x, l, m, s, w }) => draw(34, 54, () => {
			for (let y = 0; y < 54; y += 1) {
				const out = max(0, floor((y - 16) / 12));
				[3 - out, 16 + out].forEach((at) => px(x, at, y, 15));
				if (y && y < 53) [4 - out, (y < 18 ? 15 : 17) + out].forEach((at) => { px(y === 5 || y === 48 ? s : w, at, y, y < 18 && at > 9 ? 15 : 13); px(l, at + 7, y, 3); px(m, at + 10, y, 3); });
			}
			px(x, 16, 6, 2, 10); [8, 11].forEach((y) => px(yard.sea.m, 20, y, 2, 2));
		}),
	];

	// ---------- The machine ----------
	// Everything on it that never moves. The light comes from the top left.
	const buildBody = () => draw(WIDE, HIGH, () => {
		const { enamel: { x, w, l, m, s, d }, sea } = yard;
		px(x, 1, 3, 82, 77); px(m, 2, 4, 80, 75); px(l, 2, 4, 76, 74); px(w, 2, 4, 3, 73); px(s, 78, 6, 4, 73); px(s, 3, 77, 78, 2); px(d, 80, 8, 2, 71);
		px(x, 0, 0, 84, 6); px(w, 1, 1, 82, 2); px(l, 1, 3, 82); px(s, 1, 4, 82);
		// The panel with the soap drawer
		px(sea.h, 2, 7, 80, 17); px(sea.l, 2, 7, 80); px(sea.m, 76, 8, 6, 16); px(sea.s, 2, 23, 80); px(x, 2, 24, 80);
		px(x, 6, 10, 32, 11); px(l, 7, 11, 30, 9); px(w, 7, 11, 30); px(s, 7, 19, 30); px(d, 13, 14, 18, 3); px(x, 13, 14, 18);
		disc(s, 42, 51, 26); disc(m, 42, 52, 25); disc(d, 42, 51, 24);
	});
	// The chrome ring of the door, narrower while it swings
	function ring(cx, rx) {
		const { x, w, l, m, s, d } = yard.chrome, lit = cx - (rx > 12);
		each([[x, 0, 0], [d, 1, 0], [w, 3, -1], [m, 3, 0], [s, 4, 1], [l, 4, -1], [x, 5, 0]], (paint, less, y) => disc(paint, paint === w ? lit : cx, 51 + y, max(1, round(rx - less * (.4 + .6 * rx / 24))), 24 - less));
	}
	// What is behind the glass, 41 x 41 dots
	const drum = ({ picture, level, turn, spin, press, heap, slide, peek }) => draw(41, 41, () => {
		const { red, tin, tint, art, enamel } = yard;
		disc(enamel.x, 20, 20, 20); disc(tin.d, 20, 19, 18); disc(tin.x, 20, 20, 16);
		for (let n = 0; n < 9; n += 1) { const at = (n + turn / 8) * PI * 2 / 9; px(tin.d, 20 + round(sin(at) * 13), 20 + round(cos(at) * 13), 2, 2); }
		if (spin) {
			// Too fast to see: three smeared rings with streaks running round
			each([[18, tint.s], [16, tint.m], [13, tint.l], [10, 'white'], [8, tint.h], [6, red.m], [4, tint.s], [2, tin.x]], (r, paint) => disc(paint, 20, 20, r));
			each([[17, 0, 'white'], [14, 2.1, tint.s], [11, 4.2, tint.m], [15, 3.3, tint.l], [7, 1, red.h]], (r, from, paint) => { for (let n = 0; n < 12; n += 1) { const at = from + turn * 1.9 + n * .1; px(paint, 20 + round(sin(at) * r), 20 - round(cos(at) * r)); } });
		} else if (picture) {
			// Up along the wall in quarter turns and down again, or flat against the glass
			const poses = [[0, 7, 0], [6, 5, 0], [11, 0, 1], [9, -7, 1], [3, -10, 2], [-3, -4, 2], [-3, 3, 3], [0, 8, 3]];
			const [dx, dy, quarters] = heap ? [0, 13, 0] : press ? [0, 1, 0] : poses[floor(turn) % 8];
			const seen = turned(picture, quarters), high = heap ? round(seen.height * .45) : seen.height;
			pen.drawImage(seen, 20 + dx - (seen.width >> 1), 20 + dy - (high >> 1), seen.width, high);
			if (heap) pen.drawImage(art.peg, 24, 40 - min(24, high));
		}
		if (peek) pen.drawImage(turned(art.sock, 3), 16, 23);
		if (level > 0) {
			const y = 40 - level;
			pen.globalAlpha = .5; px(tint.m, 0, y, 41, 41); pen.globalAlpha = 1;
			for (let x = 0; x < 41; x += 1) px(tint.l, x, y + round(sin(x * .5 + turn * 1.1)));
			for (let n = 0; n < 8; n += 1) { const r = 2 + (n * 5 + floor(turn / 2)) % 3, x = 2 + n * 5 + (floor(turn / 3) + n) % 2, up = y - 1 - (n * 3 + floor(turn / 2)) % 3; disc(tint.h, x, up, r); disc('white', x - (r > 2), up - 1, r - 1); }
		}
		if (slide !== null) { pen.globalAlpha = .35; px(red.h, 9, 0, 14, max(0, slide + 6)); pen.globalAlpha = 1; pen.drawImage(art.big, 5, slide); }
		pen.globalAlpha = .55;
		for (let n = 0; n < 9; n += 1) { px('white', 5 + n, 13 - n, 2); if (n < 4) px('white', 10 + n, 16 - n, 2); }
		pen.globalAlpha = 1;
		only(art.glass);
	});
	const machine = (look) => draw(WIDE + 80, HIGH + 70, () => {
		const { enamel, chrome, rubber, art, tint, sea, red, straw, tin } = yard, line = yard.line - yard.ground + HIGH;
		pen.translate(64, 66);
		// The wringer, on a pipe beside the machine. Cloth comes out where its rollers meet.
		each([[-7, 44 - line], [-55, 24]], (x, h) => { px(chrome.x, x, line - 13, 6, h); px(chrome.m, x + 1, line - 12, 4, h - 2); px('white', x + 1, line - 12, 1, h - 2); px(chrome.s, x + 4, line - 12, 1, h - 2); });
		[10, 26].forEach((y) => { px(chrome.x, -8, y, 11, 5); px(chrome.l, -7, y + 1, 9); px(chrome.s, -7, y + 2, 9, 2); });
		px(chrome.x, -56, line - 14, 56, 4); px(chrome.l, -55, line - 13, 54); px(chrome.s, -55, line - 12, 54);
		px(chrome.x, -31, line - 18, 6, 5); px(chrome.l, -30, line - 17, 4); px(chrome.s, -30, line - 16, 4, 2);
		[line - 9, line].forEach((y, low) => {
			px(rubber.x, -49, y, 42, 9);
			[...'mlhhmsd'].forEach((tone, row) => px(rubber[tone], -48, y + 1 + row, 40));
			for (let at = 0; at < 6; at += 1) { const row = ((low ? -look.roll : look.roll) % 7 + at * 3 + 7) % 7; px(row < 4 ? rubber.m : rubber.s, -46 + at * 7, y + 1 + row, 3); }
		});
		disc(chrome.x, -57, line, 5); disc(chrome.m, -57, line, 4); disc(chrome.l, -58, line - 1, 2); disc(chrome.x, -57, line, 1);
		const crank = look.roll * PI / 3.5, handle = [-57 + round(sin(crank) * 4), line - round(cos(crank) * 4)];
		disc(straw.x, ...handle, 2); disc(straw.h, ...handle, 1);

		pen.drawImage(art.body, 0, 0);
		each([[9, 3], [15, 4], [23, 3], [29, 4], [34, 2]].slice(0, look.foam), (x, r, n) => { const y = 20 + n % 2; disc(tint.x, x, y, r + 1); disc(tint.h, x, y, r); disc('white', x - 1, y - 1, r - 1); });
		// The knob points at the real percentage, and its scale turns red up to there.
		for (let n = 0; n <= 10; n += 1) { const at = (n - 5) * PI / 6.6; px(look.knob * 10 >= n && look.dead < .5 ? red.m : sea.s, 59 + round(sin(at) * 8.6), 15 - round(cos(at) * 8), 1 + (n % 5 === 0)); }
		disc(enamel.x, 59, 15, 6); disc(enamel.d, 59, 15, 5); disc('white', 58, 14, 4); disc(enamel.l, 59, 15, 4);
		const rests = (look.knob * 10 - 5) * PI / 6.6, point = rests + (PI - rests) * look.dead, steep = abs(sin(point)) < .5;
		for (let r = 1; r < 6; r += 1) px(red.m, 59 + round(sin(point) * r) - steep, 15 - round(cos(point) * r), 1 + steep, 2 - steep);
		disc(enamel.x, 74, 12, 2); disc(look.dead ? red.h : yard.lamp, 74, 12, 1);

		const open = look.door > 0, wide = round(24 * cos(look.door * PI * .6));
		if (open) { disc(rubber.x, 42, 51, 24); disc(tin.s, 42, 51, 23); disc(tin.m, 41, 50, 22); disc(enamel.x, 42, 51, 21); } else ring(42, 24);
		pen.drawImage(drum(look), 22, 31);
		// The other sock, if you look closely
		if (look.toe) pen.drawImage(art.sock, 0, 22 - look.toe, 20, look.toe, 38, 67, 20, look.toe);
		if (open) {
			const at = 17 + wide, pane = max(2, abs(wide) - 5);
			ring(at, max(4, abs(wide)));
			disc(sea.s, at, 51, pane, 19); disc(sea.m, at, 51, pane, 17);
			for (let n = 0; n < 6; n += 1) px(sea.l, at - (pane >> 1) + (n >> 1), 43 - n * 2, 1, 2);
		}
		px(chrome.x, 13, 45, 6, 15); px(chrome.l, 14, 46, 4, 6); px(chrome.s, 14, 53, 4, 6);
		if (!open) { px(chrome.x, 63, 46, 7, 13); px('white', 64, 47, 5, 2); px(chrome.l, 64, 49, 5, 4); px(chrome.s, 64, 53, 5, 5); }
	});

	// ---------- The pictures ----------
	const hidden = () => document.body.classList.contains('ankimon-sprites-hidden');
	function load(item, fresh) {
		const image = new Image(), mine = yard;
		item.asked = true;
		image.onload = () => {
			if (yard !== mine) return;
			item.art = hang(image, item.path.startsWith('items/') && image.naturalWidth > 60 ? .5 : 1);
			if (!yard.timer) rest(yard.mode);
		};
		image.src = `../../user_files/sprites/${item.path.split('/').map(encodeURIComponent).join('/')}${fresh ? `?v=${Date.now()}` : ''}`;
	}
	// The picture itself, or linen as long as there is none
	function cloth(item, old = false) {
		if (item.sock) return yard.knit;
		const show = item.path && !hidden();
		if (show && !item.asked) load(item, !old);
		return (show && item.art) || yard.linens[item.n % 3];
	}
	function plan(files, detail) {
		if (files) {
			const get = ['added', 'modified'].flatMap((kind) => (files[kind] || []).map((path) => ({ path: String(path), old: kind === 'modified' })));
			known = { get, share: get.length ? 1 + (files.deleted || []).length / get.length : 1, count: min(MOST, get.length || 3) };
		} else if (!known?.get.length) known = { get: [], share: 1, count: min(MOST, Number(detail?.match(/^\D*\d+\/(\d+)/)?.[1]) || known?.count || 3) };
	}
	// Of 2000 files it shows the one that is finished at every seventh of the way.
	function picture(n) {
		const { get, count } = known, file = get[ceil((n + .9) * get.length / count) - 1];
		return { n, path: file?.path, old: file?.old, level: count > 1 ? 1 + round(n / (count - 1) * 6) : 5, front: 0, x: 0, amp: 0, lag: 0, hops: [], wet: 90 };
	}
	// The updater ends its downloads at 95%.
	const due = () => (yard.goal >= 100 ? known.count : min(known.count, floor(yard.goal / 95 * known.share * known.count + .08)));
	const out = () => yard.items.length;  // Those that have been hung up

	// ---------- The line ----------
	// A drop on the line pulls it down as it runs along.
	const lineAt = (x) => {
		const u = clamp(x / yard.W, 0, 1);
		return yard.line + round(4 * u * (1 - u) * yard.sag + yard.twang * sin(u * PI * 3) * cos(yard.tick * 2.2) + yard.beads.reduce((sum, bead) => sum + 6 * max(0, 1 - abs(x - bead.x) / 34) ** 1.5, 0));
	};
	const onLine = () => [...yard.items, ...(yard.sock ? [yard.sock] : [])];
	// The newest hangs beside the wringer and the oldest is reeled off to the left. Without the
	// machine they all come back and spread out over the whole line.
	function layout() {
		const all = onLine().reverse(), wide = all.map((item) => cloth(item).w);
		let right = yard.home - yard.creep - 64, gap = 6, room = yard.W - 6, fit = all.length;
		if (yard.gone) {
			fit = wide.filter((w, n) => { room -= w + 1; return room > 0 || n < 2; }).length;
			gap = (yard.W - wide.slice(0, fit).reduce((sum, w) => sum + w, 0)) / (fit + 1);
			right = yard.W - gap;
		}
		all.forEach((item, n) => { item.goal = n < fit ? round(right - wide[n] / 2) : -60; right -= wide[n] + gap; });
	}
	function pull() {
		layout();
		onLine().forEach((item) => {
			item.hops.shift();
			if (item.sock && !item.hung) return;
			const far = item.goal - item.x, move = sign(far) * min(abs(far), clamp(floor(abs(far) * .4), 1, yard.gone ? 26 : 16));
			item.x += move;
			item.lag += (clamp(-move * .7, -8, 8) - item.lag) * .45;
			item.amp = max(yard.calm ? 0 : 1.1, item.amp * .9, abs(move) * .35);
			if (item.wet > 0 && !yard.calm && (item.wet -= 1) % 14 === item.n % 14) { const [x, y] = cloth(item).drips[floor(item.wet / 14) % 3]; drop(item.x + x, lineAt(item.x) + y, item.level); }
		});
	}
	const drop = (x, y, level = 0, vx = 0, vy = 0, size = 1) => yard.drops.push({ x, y, vx, vy, size, life: 0, paint: level > 7 ? yard.red.m : level > 5 ? yard.berry.h : level > 2 ? yard.pink.h : level ? yard.pink.l : yard.sea.l });
	const leap = (item, high = 3, wait = 0) => { item.hops = [...Array(wait + 1).fill(0), 1 - high, -high, -high, 1 - high, 0, 1, 0]; };
	function hangUp(item) {
		Object.assign(item, { x: yard.home - yard.creep - 28, amp: 3 });
		yard.items.push(item);
		yard.twang = 2.5;
		yard.feed = null;
	}
	// One picture after the other comes through the wringer. If several wait, it hurries.
	function wring(rush) {
		const waiting = due() - out() - (yard.feed ? 1 : 0);
		if (waiting > 0) yard.feed ||= { item: picture(out()), part: rush || waiting > 1 ? 0 : -.3, late: 0 };
		const { feed } = yard;
		if (!feed) return;
		// Give the file a moment to load.
		cloth(feed.item);
		if (feed.item.path && !feed.item.art && !hidden() && (feed.late += 1) < 6) return;
		feed.part = min(1, feed.part + (rush ? .34 : waiting > 0 ? .25 : .07));
		yard.roll += 1;
		yard.puddle = min(27, yard.puddle + .35);
		if (yard.tick % 2) drop(yard.home - yard.creep - 48 + (yard.tick * 7) % 40, yard.line + 8, feed.item.level);
		if (feed.part === 1) hangUp(feed.item);
	}
	// What is still in the wringer when it ends hangs there at once, and the others make room.
	function hurry() {
		if (out() >= due()) return;
		while (out() < due()) hangUp(yard.feed?.item || picture(out()));
		layout();
		yard.items.forEach((item) => { item.x = item.goal; });
	}

	// ---------- What happens ----------
	function thud(far = 1) {
		document.querySelectorAll('.side.offer, #update-dialogue').forEach((part) => yard.moved.push(part.animate([{ translate: `0 ${far}px` }, { translate: '0 0' }], { duration: 110, easing: 'steps(2)' })));
	}
	// It waddles: up on one foot, down, up on the other.
	function walk(to) {
		const far = to - yard.x;
		yard.x += sign(far) * min(abs(far), clamp(ceil(abs(far) * .28), 2, 30));
		yard.step += 1;
		Object.assign(yard, far ? { tilt: [2, 3, 0, -2, -3, 0][yard.step % 6], hop: [-2, -3, 0][yard.step % 3] } : { tilt: 0, hop: 0 });
		return !far;
	}
	// The line shoots across, the machine comes in with its mouth open, and the hum makes the
	// socks slide off the panel and straight into it, just before it shuts.
	function arrive(t) {
		yard.rope = min(1, t / 4);
		if (t === 4) yard.twang = 5;
		if (!walk(yard.home) && !yard.hop) { thud(); yard.perch += 1; }
		yard.door = t < 19 ? 1 : t < 20 ? .35 : 0;
		yard.fall = max(0, t - 9);
		yard.squat = [5, -3, 2][t - 19] || 0;
		if (t === 19) thud();
		yard.ready = t > 20;
	}
	function run() {
		const { shown, tick } = yard, spin = shown >= 75 && shown < 90, stop = shown >= 90;
		yard.squat = spin && !yard.spin ? 5 : yard.squat * .5;
		Object.assign(yard, { spin, wash: yard.wash + 1, turn: yard.turn + (spin ? 1 : stop ? 0 : .3), level: yard.level + clamp((spin || stop ? 0 : 16) - yard.level, -1, 1), foam: stop ? max(0, yard.foam - .2) : clamp((shown - 42) / 5, 0, 5) });
		// It dances from one foot to the other.
		Object.assign(yard, spin ? { hop: -(tick % 2), sway: [1, 1, -1, -1][tick % 4], paw: tick % 2 ? tick >> 1 & 1 : null } : { hop: yard.wash % 7 === 3 ? -1 : 0, sway: 0, paw: null, tilt: 0 });
		// The spin cycle walks the machine to the left, and the pictures jump on their pegs.
		if (spin) yard.creep = round((shown - 75) / 15 * 12);
		if (spin && tick % 4 === 0) { yard.twang = 2; yard.items.forEach((item, n) => { if (!item.hops.length) leap(item, 2, n % 3); }); }
		if (stop) { yard.slide ??= tick; const since = tick - yard.slide; if (since < 14) yard.tilt = round(3 * cos(since * .9) * (1 - since / 14)); }
		yard.x = yard.home - yard.creep + yard.sway;
		if (shown >= 60 && !yard.bubbled) { yard.bubbled = true; yard.fizz.push({ x: yard.x + 8, y: yard.ground - 68, r: 5, vx: -.7, life: 0 }); }
		wring(false);
	}
	function done(e) {
		const { items, sock } = yard, g = e - yard.full;
		Object.assign(yard, { spin: false, level: 0, foam: 0, tilt: 0, hop: 0, sway: 0, paw: null, squat: yard.squat * .5 });
		if (e < 7) {
			// A deep breath, with the culprit behind the glass
			yard.slide = (yard.slide ?? yard.tick) - 6;
			yard.squat = [0, 1, 3, 5, 6, 0, -5][e];
			wring(true);
			return;
		}
		if (e === 7) {
			hurry();
			thud(2);
			yard.fizz.forEach((one) => { one.life = -1; });
			Object.assign(yard, { door: 1, slide: null, wave: 0, squat: -6 });
			Object.assign(sock, { fly: 0, from: [yard.x + 42, yard.ground - 34] });
			for (let n = 0; n < 11; n += 1) drop(yard.x + 30 + n * 5 % 23, yard.ground - 26 - n * 7 % 11, n % 3 ? 7 : 4, (n - 5.4) * .8, -2.5 - n * 7 % 11 * .42, 1 + n % 2);
		}
		yard.wave += 1;
		if (sock.fly !== null && (sock.fly += 1) === 9) {
			Object.assign(sock, { fly: null, hung: true, x: sock.goal, amp: 5, lag: -9 });
			yard.twang = 6;
			thud();
			// From the left to the right, each gives its pink back. Those out of sight are clean already.
			const seen = items.filter((item, n) => item.goal >= 0 || n === items.length - 1);
			items.forEach((item, n) => { leap(item, 3, (items.length - n) >> 1); if (!seen.includes(item)) item.level = 0; });
			seen.forEach((item, n) => Object.assign(item, { since: e + n * 3, trip: 4 + round((sock.goal - item.goal) / 55) }));
			Object.assign(yard, { share: seen.length, full: seen.at(-1).since + 6 + seen.at(-1).trip });
		}
		items.forEach((item) => {
			if (!item.level || !item.since) return;
			item.front = clamp(e - item.since, 0, 6);
			if (item.front < 6) return;
			Object.assign(item, { level: 0, front: 0, wet: 0 });
			leap(item, 4);
			yard.beads.push({ from: item.goal, x: item.goal, age: 0, trip: item.trip });
		});
		if (g === 6) drop(sock.x + 4, lineAt(sock.x) + 36, 9, 0, 0, 2);
		// A gust: everything flies up, flaps and comes down dry.
		onLine().forEach((item, n) => { item.wind = [.2, .5, .85, 1, .85, 1, .9, .95, .7, .3, -.15, -.35, -.2, 0, .12, .06][g + 1 - (n >> 1)] || 0; item.dried = g > 5; });
		// The other sock looks out before the door shuts.
		yard.toe = [2, 5, 8, 8, 9, 9, 8, 8, 9, 6, 2][g + 9] || 0;
		if (yard.wave > 5) yard.puddle = yard.wave < REACH.length ? 60 : max(0, yard.puddle - (g > 0 ? 7 : 0));
		if (g > 1) yard.door = g > 2 ? 0 : .35;
		if (g === 3) { yard.squat = 3; thud(); }
		yard.gone = g > 5;
		if (g > 4) walk(yard.W + 74);
		yard.calm = g > 12;
		if (g > 21) rest('done');
	}
	function failed(f) {
		// The knob lets go and swings until it hangs down. The line sags.
		Object.assign(yard, { spin: false, tilt: 0, hop: 0, sway: 0, paw: null, squat: yard.squat * .5, foam: max(0, yard.foam - .5), sagGoal: 13, calm: f > 34, heap: yard.level < 6, dead: f < 4 ? 0 : [.2, .6, 1.15, 1.3, 1.05, .85, .95, 1.08][f - 4] || 1 });
		if (f < 6) wring(true);
		if (f === 6) hurry();
		// It coughs up its suds, and the water glugs down.
		const cough = [2, 11, 17].findIndex((at) => f >= at && f < at + 3);
		if (cough >= 0) Object.assign(yard, { squat: [6, 0, -3][f % 3], tilt: [-2, 3, 1][f % 3], hop: [0, -3, 0][f % 3] });
		if (f === 2 || f === 11 || f === 17) { thud(); for (let n = 0; n < 9 - cough * 2; n += 1) yard.fizz.push({ x: yard.x + 10 + n * 3, y: yard.ground - 64 - n % 3 * 3, r: 2 + n % 3, vx: (n - 5) * .4, life: 48 + n * 3 }); }
		if (f > 8 && f % 4 === 0) yard.level = max(0, yard.level - 3);
		yard.items.forEach((item, n) => { if (f > 10 + n * 2 && f % 2) item.level = max(0, item.level - 1); });
		// At last one foot gives way.
		if (f >= 32) yard.tilt = f === 33 ? 4 : 3;
		if (f === 32) thud();
		if (f > 52) rest('failed');
	}
	function step() {
		const { mode, sock } = yard;
		yard.tick += 1;
		yard.shown += clamp(yard.goal - yard.shown, 0, 3);
		if (!yard.ready) { arrive(yard.tick - yard.since); if (yard.ready) yard.since = yard.tick; } else ({ run, done, failed })[mode](yard.tick - yard.since);
		if (!yard.timer) return;
		yard.sag += clamp(yard.sagGoal + yard.items.length * .4 - yard.sag, -.6, .6);
		yard.twang = yard.twang < .4 ? 0 : yard.twang * .82;
		pull();
		yard.beads = yard.beads.filter((bead) => {
			const u = min(1, (bead.age += 1) / bead.trip), before = bead.x;
			bead.x = round(bead.from + (sock.x - bead.from) * u * u * (3 - 2 * u));
			bead.pace = bead.x - before;
			if (u < 1) return true;
			// One more step of red, and the sock swells for a moment.
			sock.fill = min(sock.tall, sock.fill + ceil(sock.tall / yard.share));
			sock.swell = 2;
			leap(sock, sock.fill === sock.tall ? 5 : 2);
			return false;
		});
		if (sock?.swell) sock.swell -= 1;
		// Below zero, a drop splashes and a bubble pops.
		[yard.drops, yard.fizz].forEach((list) => list.forEach((one) => { one.life += one.life < 0 ? -1 : 1; }));
		yard.drops.forEach((one) => { if (one.life > 0) { one.vy += .55; one.x += one.vx; one.y += one.vy; if (one.y >= yard.ground) one.life = -1; } });
		yard.fizz.forEach((one) => { if (one.life > 0) { one.y -= one.r > 3 ? 2.4 : 1.4; one.x += sin(one.life * .2) * .6 + (one.vx || 0); if (one.y - one.r < yard.lid || (one.life > 74 && one.r < 5)) one.life = -1; } });
		['drops', 'fizz'].forEach((list) => { yard[list] = yard[list].filter(({ life }) => life > -4); });
		render();
	}

	// ---------- One frame ----------
	const sockFace = ({ fill, swell, tall }) => yard.art[`sock${fill}${swell > 0}`] ||= draw(34, UP + tall + 4, () => {
		const { art, red } = yard, face = draw(30, tall, () => {
			pen.drawImage(art.pale, 0, 0);
			if (fill) pen.drawImage(art.big, 0, tall - fill, 30, fill, 0, tall - fill, 30, fill);
			if (fill && fill < tall) { pen.globalCompositeOperation = 'source-atop'; px(red.d, 1, tall - fill - 1, 28); }
		});
		// Swollen, it is two dots wider and higher around its middle.
		if (swell > 0) each([[0, 12, 0, 12], [12, 1, 12, 3], [13, 17, 15, 17]], (x, w, to, wide) => { pen.drawImage(face, x, 0, w, 15, 1 + to, UP, wide, 15); pen.drawImage(face, x, 14, w, 20, 1 + to, UP + 14, wide, 22); });
		else pen.drawImage(face, 2, UP);
	});
	// Row by row, so that the lower part follows a little later
	function drawHung(item) {
		const { tall, pegs } = cloth(item), look = item.sock ? sockFace(item) : dye(cloth(item), item.level, item.dried, item.front);
		const { width: w, height: h } = look, y = lineAt(item.x) + (item.hops[0] || 0), x = round(item.x) - (w >> 1);
		// In the wind it bends like an arc, steeper towards the hem, which flaps.
		const wind = item.wind || .001, arc = 2 * tall / wind;
		const place = (row) => {
			const down = max(0, row - UP), u = (down / tall) ** 1.4, angle = wind * (.5 + .5 * down / tall), flap = wind > .5 ? 2.4 * sin(down * .16 - yard.tick * 1.7) : 0;
			return [round((item.amp * sin(yard.tick * .3 + item.n * 1.7 - down * .09) + item.lag + flap) * u - arc * (cos(wind / 2) - cos(angle))), row < UP ? row - UP : round(arc * (sin(angle) - sin(wind / 2)))];
		};
		for (let row = 0, rows; row < h; row += rows) {
			const [dx, dy] = place(row);
			rows = 1;
			for (let next; row + rows < h && (next = place(row + rows)) && next[0] === dx && next[1] === dy + rows;) rows += 1;
			pen.drawImage(look, 0, row, w, rows, x + dx, y + dy, w, rows);
		}
		each(pegs, (dx, dy) => pen.drawImage(yard.art.peg, round(item.x) + dx - 2, y + dy - 4));
	}
	// Folded over the top edge of the panel, then tumbling down and in through the round opening
	function drawPair() {
		const { art, lie, red, ground, x: left } = yard;
		if (lie) each([[-13, 0], [6, 1]], (dx, late) => {
			const f = yard.fall - late, x = lie.x + dx, far = (f / 7) ** 1.9;
			if (f > 8) return;
			if (f < 1) {
				const leg = 5 + min(4, yard.perch) - late * 3;
				px(red.x, x + 3, lie.y - 3, 9); px(red.x, x + 2, lie.y - 2, 11); px(red.l, x + 3, lie.y - 2, 9);
				pen.drawImage(art.sock, 0, 7, 20, 1, x, lie.y - 1, 20, leg); pen.drawImage(art.sock, 0, 8, 20, 14, x, lie.y - 1 + leg, 20, 14);
				return;
			}
			pen.save();
			if (f > 6) { pen.beginPath(); pen.rect(left + 23, ground - 52, 38, f > 7 ? 26 : 38); pen.clip(); }
			pen.drawImage(turned(art.sock, (f >> 1) + late), round(lie.x - 3 + dx * (1 - far) + (left + 34 - lie.x) * min(1, far)), min(ground - 48, round(lie.y + (ground - 48 - lie.y) * far)) + (f > 7 ? 6 : 0));
			pen.restore();
		});
	}
	// Water on the floor, seen a little from above. The flood runs apart in two crests, and they
	// break and settle into a round puddle.
	function drawPool(water, c, reach, high = 0) {
		const { ground, tick } = yard, deep = min(3.4, reach * .2);
		for (let at = -reach; at <= reach; at += 1) {
			const edge = reach - abs(at), bend = Math.sqrt(1 - (at / (reach + .6)) ** 2), crest = high ? exp(-(((edge - 9) / 10) ** 2)) : 0;
			const top = ground - round(max(bend * deep * .7, high * (.22 + .78 * crest) * min(1, .35 + edge / 6)) + (high ? sin(at * .22 - tick * 1.3) : 0)), foot = ground + 1 + round(bend * deep);
			px(water.d, c + at, foot);
			px(water.m, c + at, top, 1, foot - top);
			px(water.s, c + at, max(top + 1, foot - 2 - ceil(high * .3 * crest)), 1, min(foot - top - 1, 2 + ceil(high * .3 * crest)));
			px(water.h, c + at, top, 1, 1 + ceil(crest * 6 * min(1, high / 12)));
			px(crest * high > 5 ? 'white' : water.l, c + at, top, 1, 1 + round(crest * min(3, high / 9)));
		}
		if (reach > 12) [[-.55, 9], [-.1, 5], [.4, 7]].forEach(([at, wide], n) => px(n === 1 ? 'white' : water.l, c + round(at * reach), ground + n % 2, wide));
	}
	const REACH = [0, 8, 22, 44, 68, 92, 112, 128, 140, 148, 152, 152, 146, 134, 118, 102, 88, 76, 66, 60];
	const CREST = [0, 34, 36, 33, 30, 27, 23, 19, 15, 11, 7, 4, 2, 1];
	function drawFlood() {
		const { wave, x, ground, water } = yard, c = x + 42, reach = REACH[wave] ?? yard.puddle, high = CREST[wave] || 0;
		// The drum empties in one go: a round belly of water first, then a tongue over the lip.
		if (wave < 9) {
			const top = ground - [0, 52, 51, 46, 38, 30, 24, 18, 14][wave];
			for (let y = top; y <= ground; y += 1) {
				const w = y < ground - 24 ? half(y - ground + 33, 19, 19) : max(12, 19 - wave) + round((y - ground + 24) * (.1 + wave * .05));
				px(water.m, c - w, y, w * 2 + 1); px(water.h, c - w + 2, y, w >> 1); px(water.s, c + w - 4, y, 5);
				[-9, -2, 6].forEach((at, n) => { if ((y + 90 - wave * 5 + n * 7) % 17 < 11) px(n === 1 ? 'white' : water.l, c + round(at * w / 15), y, 2); });
			}
			for (let n = 0; n < 4; n += 1) disc('white', c - 12 + n * 8, top + n % 2, 2 + (n + wave) % 2);
		}
		if (reach > 1) drawPool(water, c, round(reach), high);
		// Foam on the crests. It is thrown ahead when they break, and then it lies there and pops.
		const thrown = max(0, wave - 6);
		for (let n = 0; n < 6 && wave < 16 - n % 3; n += 1) [-1, 1].forEach((side) => {
			const spot = [c + side * (min(reach, 148) - 3 - n * 5 + thrown * (n % 3)), min(ground + n % 3, ground + 1 - round(high * [.55, .9, 1.02, .9, .65, .5][n]) - (thrown < 5 ? n % 3 * thrown : 0))], r = n % 2 + (wave < 6);
			disc(water.h, ...spot, r + 1); disc('white', ...spot, r);
		});
	}
	function drawMachine() {
		const { W, art, mode, ground, line, home, x, sea, pink, berry, enamel, tilt } = yard, y = ground - HIGH, next = out() + (yard.feed ? 1 : 0), at = round(yard.shown);
		// The cable gets tight when it walks.
		for (let far = x + WIDE - 2; far < W; far += 1) { const u = (far - x - WIDE) / max(1, W - x - WIDE); px(yard.cable, far, y + 62 + round(4 * u * (1 - u) * max(0, 12 - yard.creep)), 1, 2); }
		// Clear water, then milky, then pinker and pinker, like the pictures that come out of it
		const red = clamp((at - 12) / 80, 0, 1);
		if (yard.tinted !== at) Object.assign(yard, { tinted: at, tint: ramp(mix(mix(sea.h, 'white', clamp(at / 25, 0, .7)), mix(pink.m, berry.m, red * .7), red ** .8)) });
		if (yard.puddle > 1 && (yard.wave || 0) < 6) drawPool(yard.tint, home - 28, round(yard.puddle));
		// In there is the next one: a changed picture still looks old, a new one is a blank cloth.
		if (yard.within?.n !== next) yard.within = next < known.count ? picture(next) : null;
		const inside = mode !== 'done' && yard.ready ? yard.within : null, washing = mode === 'run' && !yard.spin;
		const look = machine({
			...yard, picture: inside && (inside.old ? cloth(inside, true) : yard.linens[inside.n % 3]).plain, press: washing && inside?.old && yard.wash % 46 > 28, peek: washing && yard.shown > 25 && yard.wash % 90 > 78,
			slide: yard.slide === null ? null : min(3, floor((yard.tick - yard.slide) / 2) - 16), level: round(yard.level), foam: round(yard.foam), knob: yard.shown / 100,
		});
		// The feet stay on the floor as long as they reach it, and when it sinks they are squeezed.
		const lean = (n) => round(tilt * (n / 3 - .5)), left = round(x);
		pen.globalAlpha = .3; disc('black', left + 42, ground, 45, 2); pen.globalAlpha = 1;
		[8, 62].forEach((from, n) => {
			const top = y + 79 + yard.hop + lean(1 + n * 2), high = yard.paw === n ? 3 : clamp(ground - top, 2, 6);
			px(enamel.x, left + from, top, 14, high); px(enamel.d, left + from + 1, top, 12, high - 1); px(enamel.s, left + from + 1, top, 8, high - 1);
		});
		// It leans in four pieces, cut where no step crosses the door, the drawer or the knob, and its
		// top goes over further.
		const { width: w, height: h } = look, squat = round(yard.squat), squeezed = (row) => round(squat + row * (h - squat) / h);
		each([[89, h, 0, 81, 132], [66, 91, .5, 108, 134], [0, 66, .9, 108, 134]], (from, end, over, one, two) => [0, 57, one, two].forEach((at, n, all) => {
			const wide = (all[n + 1] ?? w) - at, to = squeezed(from);
			pen.drawImage(look, at, from, wide, end - from, left - 64 + at + round(tilt * over), y - 66 + yard.hop + lean(n) + to, wide, squeezed(end) - to);
		}));
		if (yard.feed?.part > 0) {
			const { item, part } = yard.feed, { tall } = cloth(item), sheet = dye(cloth(item), item.level), all = tall + 6, rows = round(all * part);
			pen.drawImage(sheet, 0, UP + all - rows, sheet.width, rows, x - 28 - (sheet.width >> 1), line, sheet.width, rows);
		}
	}
	const blob = (x, y, rx, ry) => { const { berry } = yard; disc(berry.x, x, y, rx, ry); disc(berry.m, x, y, max(0, rx - 1), max(0, ry - 1)); px(berry.l, x - (rx >> 1), y - (ry >> 1), max(1, rx >> 1)); if (rx > 3) { px('white', x - 2, y - 1, 2); px(berry.s, x - 1, y + 2, 3); } };
	function render() {
		const { W, H, art, mode, ground, line, sock, chrome, pink, berry } = yard, around = !['idle', 'same'].includes(mode), falling = around && !yard.ready;
		pen = yard.stage;
		pen.clearRect(0, 0, W, H);
		if (mode === 'idle' || (falling && yard.fall < 1)) drawPair();
		if (!around || yard.flat) return;
		for (let x = round(W * (1 - yard.rope)); x < W; x += 1) px((x >> 1) % 3 ? yard.rope1 : yard.rope2, x, lineAt(x));
		if (yard.rope === 1) [0, W - 3].forEach((x) => { px(chrome.d, x, line - 2, 3, 5); px(chrome.l, x, line - 1, 2, 2); });
		onLine().forEach((item) => { if (item.sock && !item.hung) yard.knit.pegs.forEach(([dx]) => pen.drawImage(art.peg, item.goal + dx - 2, lineAt(item.goal) - 4)); else drawHung(item); });
		// The pink gathers over the pegs, and then a fat drop of it runs along the line.
		yard.items.forEach(({ x, front }) => { if (front > 1) blob(x, lineAt(x) + 1, front - 1, max(1, front - 2)); });
		yard.beads.forEach(({ x, pace }) => { for (let far = 4; far < 4 + min(26, pace); far += 1) px(far > 14 ? pink.h : berry.m, x - far, lineAt(x - far), 1, far > 9 ? 1 : 2); blob(x, lineAt(x) + 2, 5, 4); });
		if (yard.x < W + 60) drawMachine();
		if (falling && yard.fall > 0) drawPair();
		if (yard.wave !== null) drawFlood();
		if (sock?.fly) { const u = sock.fly / 9, [x, y] = sock.from, seen = turned(art.pale, sock.fly >> 1); pen.drawImage(seen, round(x + (sock.goal - x) * u) - (seen.width >> 1), round(y + (line + 14 - y) * u - sin(PI * u) * 56) - (seen.height >> 1)); }
		yard.drops.forEach(({ x, y, size, paint, life }) => { if (life < 0) [life - 1, 1 - life].forEach((far) => px(paint, round(x) + far, ground)); else px(paint, round(x), round(y), size, size + 2); });
		yard.fizz.forEach(({ x, y, r, life }) => {
			const [a, b] = [round(x), round(y)];
			if (life < 0) each([[0, -1], [1, 0], [0, 1], [-1, 0]], (dx, dy) => px(pink.l, a + dx * (r - life), b + dy * (r - life)));
			else { disc(pink.s, a, b, r); disc(pink.l, a, b, r - 1); disc(pink.h, a + (r > 2), b + (r > 2), max(0, r - 2)); px('white', a - (r >> 1), b - (r >> 1), 1 + (r > 3), 1 + (r > 3)); }
		});
	}

	// ---------- What the page says ----------
	function tones() {
		const css = getComputedStyle(document.documentElement), value = (name) => css.getPropertyValue(`--${name}`).trim();
		const [steel, water, ice, ground, fighting, psychic, fire] = ['steel', 'water', 'ice', 'ground', 'fighting', 'psychic', 'fire'].map((name) => value(`type-${name}`));
		const white = mix(steel, 'white', .8), sea = ramp(mix(ice, water, .35)), red = ramp(mix(fighting, fire, .12)), pink = ramp(mix(mix(fighting, psychic, .6), 'white', .3)), berry = ramp(mix(mix(mix(fighting, psychic, .6), value('type-poison'), .3), 'black', .1)), straw = ramp(ground), chrome = ramp(mix(steel, water, .12));
		Object.assign(yard, {
			sea, red, pink, berry, straw, chrome, tin: ramp(mix(steel, 'black', .45)), rubber: ramp(mix(ground, 'white', .55)), water: ramp(mix(pink.m, berry.m, .45)), tinted: null, lamp: value('type-grass'), rope1: value('text-muted'), rope2: mix(value('text-muted'), ground, .6), cable: mix(steel, 'black', .3),
			enamel: { l: white, m: mix(steel, 'white', .5), s: mix(steel, 'white', .08), d: mix(steel, 'black', .28), x: mix(steel, 'black', .8), w: 'white' },
			linen: { l: white, m: mix(steel, 'white', .45), s: steel, x: mix(steel, 'black', .72), w: 'white' },
		});
		yard.art = {
			sock: stitch(ART.sock, red), big: stitch(ART.big, red), pale: stitch(ART.big, { ...ramp(mix(pink.m, 'white', .35)), x: pink.x }), glass: draw(41, 41, () => disc('black', 20, 20, 19)), body: buildBody(),
			peg: stitch(ART.peg, { O: straw.x, p: straw.h, b: straw.m, q: straw.s, s: chrome.l, d: chrome.s }),
		};
		yard.linens = LINEN.map((make) => hang(make(yard.linen)));
		yard.knit = { ...hang(yard.art.big), pegs: [[-9, 1], [2, 1]] };
	}
	// The washing goes into the empty space under the page.
	function measure() {
		const box = (selector) => document.querySelector(selector)?.getBoundingClientRect(), main = box('.main-content');
		const free = innerHeight - max(0, ...[...document.querySelectorAll('.update-content > *')].map((part) => part.getBoundingClientRect()).filter(({ height }) => height).map(({ bottom }) => bottom));
		const k = free > 195 && main.width > 560 ? 2 : 1, W = ceil(main.width / k), H = ceil((innerHeight - main.top) / k), room = floor(free / k), panel = box('.side.offer:not([hidden]) > .side-frame');
		// Where there is little room the machine keeps to the left of the switch. A long message
		// about a failure pushes it down, and the edge of the window hides its feet.
		const words = document.createRange(), knob = [...document.querySelectorAll('.update-content .px-switch')].find((one) => one.offsetWidth);
		if (knob) words.selectNodeContents(knob);
		const clear = room < 100 && knob ? floor((words.getBoundingClientRect().left - main.left) / k) - WIDE - 8 : W;
		const home = min(W - WIDE - 4, clear, floor((box('.pair').right - main.left) / k) - WIDE), moved = W !== yard.W || home !== yard.home, ground = H - 2 - clamp(room - 60, -30, k > 1 ? 8 : 3);
		Object.assign(yard, { W, H, home, ground, lid: ceil((box('#update-dialogue').bottom - main.top) / k), flat: room < 30, line: ground - clamp(room - (k > 1 ? 24 : 11), 72, 124) });
		const layer = yard.stage.canvas;
		if (layer.width !== W || layer.height !== H) Object.assign(layer, { width: W, height: H });
		Object.assign(layer.style, { left: `${round(main.left)}px`, top: `${round(main.top)}px`, width: `${W * k}px`, height: `${H * k}px` });
		if (!moved || !yard.items) return;
		if (yard.ready && !yard.gone) yard.x = yard.home - yard.creep;
		yard.drops = [];
		layout();
		onLine().forEach((item) => { item.x = item.goal; });
	}
	const START = {
		tick: 0, since: 0, goal: 0, shown: 0, full: Infinity, share: 1, sway: 0, paw: null, feed: null, sock: null, within: null, ready: false, rope: 0, perch: 0, fall: 0, creep: 0, gone: false, calm: false, step: 0, tilt: 0, hop: 0, squat: 0, door: 0,
		level: 0, turn: 0, spin: false, wash: 0, foam: 0, roll: 0, slide: null, toe: 0, heap: false, dead: 0, bubbled: false, puddle: 0, wave: null, sag: 3, sagGoal: 3, twang: 0,
	};
	const newSock = () => ({ sock: true, n: 9, tall: 34, swell: 0, x: 0, goal: 0, fly: null, hung: false, fill: 0, amp: 0, lag: 0, hops: [], wet: 0 });
	const stop = () => { clearInterval(yard.timer); yard.timer = 0; };
	const reset = () => { stop(); Object.assign(yard, START, { items: [], drops: [], fizz: [], beads: [], x: yard.W + 66 }); };
	const start = (mode) => { Object.assign(yard, { mode, since: yard.tick }); yard.timer ||= setInterval(step, 50); };
	// How each phase looks when nothing moves
	function rest(mode) {
		stop();
		yard.mode = mode;
		if (known && mode !== 'idle' && mode !== 'same') {
			while (out() < due()) yard.items.push(picture(out()));
			Object.assign(yard, { rope: 1, ready: true, door: 0, feed: null, spin: false, hop: 0, tilt: 0, sway: 0, paw: null, squat: 0, foam: 0, toe: 0, drops: [], fizz: [], beads: [], twang: 0, wave: null, calm: true, shown: yard.goal, x: yard.home - yard.creep });
			if (mode === 'run') yard.level = 14;
			if (mode === 'failed') Object.assign(yard, { dead: 1, heap: true, level: 0, slide: null, sag: 13, tilt: 3 });
			if (mode === 'done') { Object.assign(yard, { gone: true, x: yard.W + 99 }); yard.sock = { ...newSock(), hung: true, fill: 34 }; }
			layout();
			onLine().forEach((item) => { Object.assign(item, { x: item.goal, front: 0, amp: 0, lag: 0, wind: 0, hops: [] }, mode === 'run' ? {} : { level: 0, dried: mode === 'done' }); });
		}
		render();
	}
	const again = () => { if (yard) { measure(); if (!yard.timer) rest(yard.mode); } };

	function enter() {
		yard = { stage: canvas(1, 1), moved: [], mode: '' };
		yard.stage.canvas.className = 'laundry';
		yard.stage.canvas.setAttribute('aria-hidden', 'true');
		document.querySelector('.main-content').append(yard.stage.canvas);
		tones();
		measure();
		reset();
		yard.watch = new ResizeObserver(again);
		[document.body, document.querySelector('.update-content')].forEach((part) => yard.watch.observe(part));
		yard.theme = new MutationObserver(() => { tones(); yard.items.forEach(({ art }) => { if (art) art.dyed = {}; }); again(); });
		each([[document.documentElement, 'data-theme'], [document.body, 'class']], (part, name) => yard.theme.observe(part, { attributes: true, attributeFilter: [name] }));
		addEventListener('scroll', again, true);
	}
	function leave() {
		if (!yard) return;
		stop();
		[yard.watch, yard.theme].forEach((observer) => observer.disconnect());
		removeEventListener('scroll', again, true);
		yard.moved.forEach((animation) => animation.cancel());
		yard.stage.canvas.remove();
		yard = null;
	}

	window.updateAnimations['sprites-laundry'] = ({ view, phase, percent, detail, files }) => {
		if (view !== 'sprites') return leave();
		if (yard) measure(); else enter();
		const { mode } = yard, ended = phase === 'done' || phase === 'failed', quiet = still.matches || yard.flat;
		if (files || phase === 'installing') plan(files, detail);
		if (phase === 'installing') {
			if (mode !== 'run') reset();
			known.goal = yard.goal = percent ?? yard.goal;
			// Back from another tab, the wash goes on where it is.
			if (quiet || (mode !== 'run' && yard.goal > 20)) { rest('run'); yard.calm = false; }
			if (!quiet && (mode !== 'run' || !yard.timer)) start('run');
		} else if (ended && mode === 'run' && yard.timer) {
			if (phase === 'done') { yard.goal = 100; yard.sock = newSock(); }
			start(phase);
		} else if (ended && mode !== phase) {
			known ||= { get: [], share: 1, count: 3 };
			reset();
			yard.goal = phase === 'done' ? 100 : known.goal || 0;
			rest(phase);
		} else if (!ended) { reset(); rest(phase === 'same' ? 'same' : 'idle'); }
	};
})();
