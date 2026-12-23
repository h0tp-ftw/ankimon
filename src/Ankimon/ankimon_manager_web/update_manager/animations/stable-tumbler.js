// Stable: Darumaka sleeps with its arms and legs pulled in and swings back upright whatever the testers
// do, like a doll with a low heavy point. Each part of the install brings a stronger tester, until a
// Copperajah sits down on it. In the end it is the testers who have tipped over, and there they sleep.
// With sprites hidden, things from a shed test a wishing doll instead.
(() => {
	'use strict';
	// Milliseconds of a tick, pixels under the feet, the height of the picture, the doll's radius around its heavy point, and where a Copperajah sits
	const [TICK, FLOOR, H, R, SEAT] = [40, 6, 150, 21, 16];
	const TESTERS = { caterpie: 10, machop: 66, scraggy: 559, tauros: 128, copperajah: 879 }, NAMES = Object.keys(TESTERS);
	// Where they stand, how they make room for a Copperajah, and where they come up when there is only room for one at a time
	const HOMES = { caterpie: -97, machop: 66, scraggy: -62, tauros: 122, copperajah: 70 }, ASIDE = { ...HOMES, machop: 110, scraggy: -73, tauros: 158 }, NARROW = { caterpie: -50, machop: 54, scraggy: -50 };
	const NEXT = ['caterpie', 'machop', 'scraggy', 'tauros', 'tauros', 'scraggy', 'copperajah'];
	const TONES = {  // Each is a color and what is mixed into it.
		'#': 'dark black .72', w: 'white', W: 'white steel .55', k: 'black', g: 'electric white .75', h: 'ground white .5', i: 'ice white .55', I: 'water white .3', J: 'water black .2', K: 'water black .5',
		4: 'fighting psychic .42 fire .5 white .08', r: 'fighting psychic .2 fire .22', 2: 'fighting black .1', t: 'fighting black .32', 0: 'fighting black .5', l: 'ground', m: 'fire dark .55', n: 'dark black .2',
		Y: 'electric white .45', y: 'electric white .12', o: 'electric fire .45', S: 'fire white .5', s: 'fire white .28', z: 'fire dark .4', a: 'steel white .4', b: 'steel black .15', c: 'steel black .42',
		page: 'page', O: 'flying white .4', P: 'flying white .08', p: 'ghost flying .45', q: 'ghost black .02', v: 'ghost black .32', V: 'ghost black .6', d: 'steel black .62', e: 'grass black .15',
	};
	const FACES = {  // The right half, from the middle outwards. Row 0 is 27 above the heavy point.
		darumaka: ['................##', '.............###Yy#', '............#YYYyy#', '......###..#YYYyyy#', '.....#YYY##YYYyyy#', '....#YYYYYYYyyyyo#', '....#YYYYYYyyyyoo#', '....#YYYYyyyyyooo#', 's#..#yyyyyyyoooo#',
			'Ss#..#yyyyooooo#', 'SSs#..#########', 'SSs#..ttttttt', 'SSs#.trrrrrrrt', 'SSs#.trrrrrrrt', 'Sss#.trrrrrrrt', 'sss#.#trrrrrt#', 'ssz#..##ttt##', 'zz##....###', '###w#', 'wwwww#', 'wWwW#', '####', '', '', ''],
		wishing: [...Array(8).fill(''), 'oooooo', 'gggggggooo', 'ggggggggggo', 'ggg######gggo', 'gg#########ggo', 'gg###ggg####go', 'ggggg####g###go', 'gggg#wwww#g##go', 'ggg#wwwwww#gggo', 'ggg#wwwwww#gggo',
			'hgg#wwwwww#gggo', 'hggg#wwww#ggggo', 'hgggg####gg#go', 'hgg###ggggg#go', 'gg#######g##go', '2222ggg####go', '22gggggggooo', 'ooooooooo', ''],
	};
	const MARKS = ['.......oo', 'oo....oyyo', 'yyo...yyyyo', 'Yyy...oYyyo', 'Yyy...oYyyo', 'Yyy....yyyyo', 'Yyy....oyyyo', 'Yyy.....yyyo', 'yyo......yo', 'oo'];
	// Where an open eye goes, and how it looks. The other doll only gets its pupil painted in.
	const EYES = { darumaka: [5, 10, '.#######.', '#wwwwwww#', '#wwwwwww#', '#wwkkwww#', '#wwkkwww#', '#wwwwwww#', '.#wwwww#.', '..#####..'], wishing: [6, 17, 'kkk', 'kkk', 'kkk'] };
	const GLYPHS = {  // Four by seven pixels, a hexadecimal digit for each row
		0: '6999996', 1: '2622227', 2: '691248f', 3: '6916196', 4: '999f111', 5: 'f88e196', 6: '688e996', 7: 'f112244', 8: '6996996', 9: '6997116', E: 'f88e88f', '-': '000e000', '.': '00000cc' };
	const LIMBS = {  // What can be moved: the box it is in on the picture, the joint it turns around, and whether it is in front
		machop: { arm: [0, 28, 11, 45, 11, 32, 1], leg: [0, 47, 21, 99, 16, 46, 0], foot: [22, 47, 39, 99, 27, 46, 0], lap: [22, 47, 39, 99, 0, 0, 0, -99] }, scraggy: { near: [0, 33, 10, 49, 11, 34, 0], far: [22, 33, 29, 49, 22, 34, 0] },
		tauros: { front: [17, 50, 28, 75, 23, 50, 0], middle: [33, 52, 45, 75, 39, 50, 0], hind: [48, 42, 62, 75, 54, 44, 0] }, copperajah: { front: [42, 70, 63, 97, 52, 72, 1], hind: [63, 68, 80, 97, 71, 70, 1] },
	};
	// Closed eyes: each of these boxes takes the color of one of the picture's own dots, first the skin and then the lid.
	const LIDS = {
		caterpie: [[6, 5, 11, 7, 12, 5], [5, 7, 11, 13, 12, 8], [6, 10, 9, 11, 6, 8], [5, 9, 6, 10, 6, 8], [9, 9, 10, 10, 6, 8]],
		machop: [[22, 10, 27, 14, 16, 11], [22, 14, 28, 18, 28, 15], [13, 11, 15, 13, 16, 11], [23, 16, 26, 17, 12, 12], [22, 15, 23, 16, 12, 12], [26, 15, 27, 16, 12, 12], [12, 16, 14, 17, 12, 12]],
		scraggy: [[19, 12, 28, 22, 10, 12], [20, 22, 27, 23, 18, 22], [2, 17, 5, 22, 10, 12], [21, 19, 26, 20, 1, 19], [20, 18, 21, 19, 1, 19], [26, 18, 27, 19, 1, 19], [2, 19, 5, 20, 1, 19]],
		tauros: [[14, 26, 18, 32, 13, 25], [22, 29, 26, 35, 20, 29], [14, 29, 18, 30, 24, 29], [23, 31, 26, 32, 24, 29]],
		copperajah: [[39, 20, 49, 30, 42, 22], [39, 22, 40, 23, 45, 37], [40, 23, 41, 25, 45, 37], [41, 24, 47, 26, 45, 37], [42, 26, 46, 27, 45, 37], [42, 24, 46, 25, 42, 22], [47, 23, 48, 25, 45, 37], [48, 22, 49, 23, 45, 37]],
	};
	const LYING = { front: 75, middle: 60, hind: -70 };
	const still = matchMedia('(prefers-reduced-motion: reduce)'), resize = new ResizeObserver(() => { lay(); if (scene.timer || !scene.cast) draw(); else rest(); });
	const restyle = new MutationObserver(() => {  // Another theme, or the sprites are hidden
		if (scene.hidden !== hidden()) return update(state);
		Object.assign(scene, { inks: inks(scene.canvas), faces: {} }); if (scene.toys) scene.cast = shed();
		draw();
	});
	const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
	let scene = null, state = {}, photos = null;
	const hidden = () => document.body.classList.contains('ankimon-sprites-hidden'), find = (selector) => document.querySelector(selector), jump = () => NAMES.slice(0, 4).forEach((name, n) => put(name, { air: 9 + n * 2 }));
	const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
	const spin = (angle) => [Math.cos(angle * Math.PI / 180), Math.sin(angle * Math.PI / 180)];
	const each = (left, right, low, high, run) => { for (let y = Math.floor(low); y < high; y += 1) for (let x = Math.floor(left); x < right; x += 1) run(x, y); };
	const around = (x, y, test) => test(x + 1, y) && test(x - 1, y) && test(x, y + 1) && test(x, y - 1);
	// Colors as the canvas keeps them: alpha, blue, green, red
	const mix = (a, b, share) => [0, 8, 16].reduce((sum, bit) => sum | Math.round((a >> bit & 255) * (1 - share) + (b >> bit & 255) * share) << bit, 0xff000000) >>> 0;
	function inks(canvas) {
		const read = (name) => {
			pen.fillStyle = ['white', 'black'].includes(name) ? name : getComputedStyle(canvas).getPropertyValue(name === 'page' ? '--bg-dark' : `--type-${name}`);
			return pen.fillStyle.match(/\w\w/g).reduce((sum, part, n) => sum | parseInt(part, 16) << n * 8, 0xff000000) >>> 0;
		};
		const blend = ([first, ...more]) => more.reduce((ink, name, n) => (n % 2 ? ink : mix(ink, read(name), Number(more[n + 1]))), read(first));
		return Object.fromEntries(Object.entries(TONES).map(([tone, recipe]) => [tone, blend(recipe.split(' '))]));
	}
	// Scale2x: twice as large without a jagged edge. Twice in a row it lets a picture turn cleanly.
	function double({ w, h, ink }) {
		const big = new Uint32Array(w * h * 4), at = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : ink[y * w + x]);
		each(0, w, 0, h, (x, y) => {
			const [up, left, right, down, own, spot] = [at(x, y - 1), at(x - 1, y), at(x + 1, y), at(x, y + 1), at(x, y), (y * w * 2 + x) * 2];
			const corner = (a, b) => (up !== down && left !== right && a === b ? a : own);
			[big[spot], big[spot + 1], big[spot + w * 2], big[spot + w * 2 + 1]] = [corner(left, up), corner(right, up), corner(left, down), corner(right, down)];
		});
		return { w: w * 2, h: h * 2, ink: big };
	}
	const grid = (w, h, ink) => ({ w, h, ink, large: double(double({ w, h, ink })), small: {} });
	const carve = (w, h, tone) => grid(w, h, Uint32Array.from({ length: w * h }, (_, n) => scene.inks[tone(n % w, Math.floor(n / w))] || 0));
	// A picture without the empty space around it
	function cut(image, name) {
		const { width, height } = Object.assign(pen.canvas, { width: image.naturalWidth, height: image.naturalHeight });
		pen.drawImage(image, 0, 0);
		let [all, left, top, right, bottom] = [new Uint32Array(pen.getImageData(0, 0, width, height).data.buffer), width, height, 0, 0];
		each(0, width, 0, height, (x, y) => { if (all[y * width + x] >>> 31) [left, top, right, bottom] = [Math.min(left, x), Math.min(top, y), Math.max(right, x + 1), Math.max(bottom, y + 1)]; });
		const [w, h] = [right - left, bottom - top];
		const awake = Uint32Array.from({ length: w * h }, (_, n) => all[(top + Math.floor(n / w)) * width + (name === 'caterpie' ? right - 1 - n % w : left + n % w)]), asleep = awake.slice();
		LIDS[name].forEach(([x0, y0, x1, y1, x, y]) => each(x0, x1, y0, y1, (a, b) => { asleep[b * w + a] = awake[y * w + x]; }));
		return Object.assign(grid(w, h, awake), { asleep: grid(w, h, asleep) });
	}
	// The same five without a Pokémon: a pebble, a mallet, a crate, a ball and an anvil
	function shed() {
		const round = (w, h, ramp) => carve(w, h, (x, y) => {
			const [a, b] = [(x + 0.5) / w * 2 - 1, (y + 0.5) / h * 2 - 1];
			return Math.hypot(a, b) > 1 ? '' : Math.hypot(a, b) > 1 - 2.4 / h ? '#' : ramp[clamp(Math.floor(1.7 + a + b * 1.6), 0, 3)];
		});
		const sides = [[14, 66], [6, 67], [1, 67], [0, 67], [3, 67], [8, 67], [14, 66], [20, 64], [26, 58], ...Array(5).fill([29, 53]), ...Array(5).fill([30, 52]), [28, 54], [25, 57], [20, 62], ...Array(9).fill([14, 67])];
		const iron = (x, y) => y >= 0 && y < sides.length && x >= sides[y][0] && x <= sides[y][1];
		return {
			caterpie: round(18, 13, 'abcd'), machop: carve(27, 44, (x, y, head = y < 16, rim = Math.abs(x - 13)) => (!head && rim > 3 ? '' : (head ? !y || y > 14 || rim > 12 : rim > 2 || y > 42) ? '#' : head && rim > 8 ? (x < 13 ? 'a' : 'b') : x < (head ? 12 : 13) ? 'l' : y % 15 < 10 ? 'm' : 'n')), tauros: round(34, 34, 'IJJK'),
			scraggy: carve(36, 34, (x, y, edge = Math.min(x, y, 35 - x, 33 - y), beam = Math.abs(x - y - 1)) => (!edge || edge === 5 ? '#' : edge < 5 ? (x + y < 34 && edge < 2 ? 'h' : 'l') : beam < 4 ? (beam === 3 ? '#' : 'l') : x % 6 ? 'm' : 'n')),
			copperajah: carve(68, sides.length, (x, y, across = (x - sides[y][0]) / (sides[y][1] - sides[y][0])) => (!iron(x, y) ? '' : !around(x, y, iron) ? '#' : !iron(x, y - 2) ? 'a' : across > 0.75 || !iron(x, y + 4) ? 'd' : across < 0.3 ? 'b' : 'c')),
		};
	}
	// One pixel, that many to the right and that many above the floor
	function dot(x, y, ink, share = 1) {
		const { W, buffer, faded, inks: { page } } = scene, spot = (H - 1 - FLOOR - y) * W + x;
		if (x < 0 || x >= W || y >= H - FLOOR || y < -FLOOR) return;
		if (faded) ink = mix(ink, page, faded);
		buffer[spot] = share === 1 ? ink : buffer[spot] >>> 24 === 255 ? mix(buffer[spot], ink, share) : (ink & 0xffffff | Math.round(share * 255) << 24) >>> 0;
	}
	// The face with its eyes closed (0), the left (1), the right (2) or both open (3), and what is written on the belly in bold digits with an outline
	function face(eyes, label) {
		const kind = scene.toys ? 'wishing' : 'darumaka';
		if (scene.faces[kind + eyes + label]) return scene.faces[kind + eyes + label];
		const cells = Array(42 * 38).fill(''), [column, line, ...open] = EYES[kind];
		const set = (x, y, tone) => { if (tone !== '.') cells[y * 42 + x] = tone; };
		[...FACES[kind], ...(label ? [] : MARKS)].forEach((row, y) => [...row].forEach((tone, x) => { set(21 + x, y, tone); set(20 - x, y, tone); }));
		open.forEach((row, y) => [...row].forEach((tone, x) => { if (eyes & 1) set(20 - column - x, line + y, tone); if (eyes & 2) set(21 + column + x, line + y, tone); }));
		const glyphs = [...String(label || '')].filter((sign) => GLYPHS[sign]), width = (sign) => (sign === '.' ? 4 : 6);
		[1, 0].forEach((rim) => glyphs.reduce((left, sign) => {  // The outline first
			[...GLYPHS[sign]].flatMap((bits, y) => (y === 1 || y === 5 ? [bits, bits] : [bits])).forEach((bits, y) => each(0, 4, 0, 1, (x) => {
				if (parseInt(bits, 16) >> (3 - x) & 1) each(-rim, 2 + rim, -rim, 1 + rim, (a, b) => set(left + x + a, FACES[kind].length + 1 + y + b, rim ? '#' : y < 3 ? 'Y' : y < 6 ? 'y' : 'o'));
			}));
			return left + width(sign);
		}, Math.round(21.5 - glyphs.reduce((sum, sign) => sum + width(sign), 0) / 2)));
		return scene.faces[kind + eyes + label] = carve(42, 38, (x, y) => cells[y * 42 + x]);
	}
	// The doll at any angle. Its face turns with it and its brows a little later, but the light always comes from the upper left.
	function doll({ x, y, turn, tall, eyes, label, lag }) {
		const [ink, wide, [cos, sin], look] = [scene.inks, 1 + (1 - tall) * 0.5, spin(turn), face(eyes, label)];
		const back = (X, Y, dx = (X + 0.5 - x) / wide, dy = (Y + 0.5 - y) / tall - R) => [dx * cos - dy * sin, dx * sin + dy * cos, dx / R, dy / R];
		const inside = ([u, v]) => (v < 0 ? (u * u + v * v) / R / R : (Math.abs(u) * (1 + v * 0.004) / R) ** 2.2 + (v / R) ** 2.2) <= 1;
		const [{ w, h, ink: source }, k] = turn || lag || tall !== 1 ? [look.large, 4] : [look, 1];
		each(x - 40, x + 40, y - 1, y + 54, (X, Y) => {
			const [u, v, nx, ny] = back(X, Y), [body, column, row] = [inside([u, v]), Math.floor((u + 21 + lag * Math.max(0, v - 13) * 0.05) * k), Math.floor((27 - v) * k)];
			const mark = column >= 0 && row >= 0 && column < w && row < h ? source[row * w + column] : 0;
			if (!body && !mark) return;
			const light = 0.62 * Math.sqrt(Math.max(0, 1 - nx * nx - ny * ny)) - 0.45 * nx + 0.64 * ny;
			const edge = body && !around(X, Y, (a, b) => inside(back(a, b)));
			if (mark && !(edge && tall < 0.5)) dot(X, Y, light < 0.12 && mark !== ink['#'] ? mix(mark, ink[0], 0.3) : mark);
			else dot(X, Y, edge ? ink['#'] : ink[light > 0.9 ? 4 : light > 0.55 ? 'r' : light > 0.12 ? 2 : light > -0.3 ? 't' : 0]);
		});
	}
	// The cushion at any load: round without one (0), dented by the doll (1), or flat, with its ends up in the air (2)
	function cushion(middle, from = -36) {
		const { inks: ink, soft: { load, speed } } = scene, [dent, bent] = [clamp(load, -0.4, 1), clamp(load - 1, 0, 1.25)], flat = Math.min(1, bent);
		const shape = (X, far = Math.min(1, Math.abs(X + 0.5) / 36), up = Math.max(0, (far - 0.4) / 0.6) ** 1.7, puff = (1 - far ** 3.4) ** 0.62) => {
			const low = 11 * bent * up + 3.4 * (1 - puff), height = 14 * puff * (1 - 0.6 * flat) + 3.4 * flat * up - dent * (1 - flat) * (8.4 * Math.max(0, 1 - (far / 0.74) ** 2) ** 0.8 - 0.8);
			return [Math.round(low), Math.round(low + Math.max(4, height))];
		};
		each(from, 36, 0, 1, (X) => {
			const [low, top] = shape(X), [seam, slope, out] = [low + Math.round((top - low) * 0.42), shape(X + 4)[1] - shape(X - 4)[1], 34 - Math.floor(Math.abs(X + 0.5))];
			each(0, 1, low, top + 1, (_, Y) => {
				const [deep, fold] = [top - Y, out > 0 && out < 14 && Math.abs(Y - seam) === Math.round(1 + out * (Y > seam ? 0.38 : 0.24))];  // Folds run from the corners to the middle.
				const lit = clamp((deep === 1 ? 3 : deep * 2 + X / 6 < 7 + slope ? 2 : 1) - (slope < -2) - (X + deep * 2 > 24), 0, 3);
				dot(middle + X, Y, ink[!deep || Y === low || out < 0 ? '#' : Y === seam || (fold && Y < seam) ? 'V' : fold ? 'v' : Y > seam ? 'qpPO'[lit] : X + (seam - Y) * 3 < 16 ? 'q' : 'v']);
			});
		});
		// Its tassels lie on the floor, and fly up when the ends do.
		const [cos, sin] = spin(clamp(-34 + 92 * bent + 16 * speed, -60, 64)), [low, top] = shape(35);
		each(0, 20, -1, 2, (step, side) => {
			const [far, thread] = [step / 2, side * (step < 4 || step === 9 ? 0.4 : step < 9 ? 1.2 : 1 + (step - 10) * 0.18)], x = Math.floor(36 + cos * far - sin * thread);
			[x, -x - 1].forEach((X) => X >= from - 20 && dot(middle + X, Math.max(0, Math.round((low + top) / 2 + sin * far + cos * thread)), ink[side < 0 || step === 9 || step > 18 ? 'o' : side ? 'Y' : 'y']));
		});
	}
	// A tester. (x, y) is where its feet are, or its lowest point when it turns around its middle. It bends more the higher up.
	function show(name, { x, y, turn, flip, wide, tall, bend, mid, limbs, asleep }) {
		const { toys, cast: { [name]: awake } } = scene, picture = (asleep && awake.asleep) || awake, [cos, sin] = spin(turn), { w, h } = picture, [hub, high] = mid ? [h / 2, y + (Math.abs(h * cos) + Math.abs(w * sin)) / 2 * tall] : [0, y];
		const moved = toys ? [] : Object.entries(limbs).filter(([limb, angle]) => angle && LIMBS[name]?.[limb]).map(([limb, angle]) => { const [x0, y0, x1, y1, jx, jy, front, over = front ? 0 : 5] = LIMBS[name][limb]; return [x0, y0, x1, y1, jx, jy, front, over, ...spin(angle)]; });
		const at = (a, b) => (a < 0 || b < 0 || a >= w || b >= h ? 0 : picture.large.ink[Math.floor(b * 4) * w * 4 + Math.floor(a * 4)]);
		const limb = (a, b, wanted) => moved.reduce((found, [x0, y0, x1, y1, jx, jy, front, over, c, s]) => {
			if (found || front !== wanted) return found;
			const [la, lb] = [jx + (a - jx) * c + (b - jy) * s, jy - (a - jx) * s + (b - jy) * c];
			return la >= x0 && la < x1 && lb >= y0 - over && lb < y1 ? at(la, lb) : 0;
		}, 0);
		const reach = Math.hypot(w, h) * Math.max(wide, tall) + 4;
		each(x - reach, x + reach, Math.max(-FLOOR, high - reach), high + reach, (X, Y) => {
			const [dx, dy] = [X + 0.5 - x, Y + 0.5 - high], up = hub + (dx * sin + dy * cos) / tall;
			const [a, b] = [w / 2 + ((dx * cos - dy * sin) / wide - (toys ? 0 : bend) * (up / h) ** 2) * flip, h - up];
			if (a < -30 || b < -30 || a > w + 30 || b > h + 30) return;
			const ink = limb(a, b, 1) || (moved.some(([x0, y0, x1, y1]) => a >= x0 && a < x1 && b >= y0 && b < y1) ? 0 : at(a, b)) || limb(a, b, 0);
			if (ink) dot(X, Y, ink);
		});
	}
	// The bubble hangs from its nose, always level. In it stands whoever comes next, tiny and upside down:
	// each pixel is the average of those it stands for.
	function bubble(middle) {
		const { doll: d, clock, inks: ink, cast, next, act, toys } = scene;
		const r = d.label ? Math.round(clamp((scene.t - 66) / 2.5, 0, 4)) : Math.round(track(clock % 64, [0, 4], [30, 9, 0.7], [44, 9], [58, 4, 1.5])), [cos, sin] = spin(d.turn), up = d.label ? 9 : 5;
		const at = d.tall < 0.5 ? [-R * 1.45 - r, 5] : [up * sin - (d.label ? 7 : 4) * cos - r, (4 * sin + up * cos + R) * d.tall], [x, y] = [middle + Math.round(d.x + at[0]), Math.round(Math.max(r - 3, d.y + at[1]))];
		if (d.eyes && act === END) return each(0, scene.t > 43 ? 0 : 6, 0, 1, (n, _, [a, b] = spin(n * 60 + 15)) => dot(Math.round(x + a * (scene.t - 35) * 2.5), Math.round(y + b * (scene.t - 35) * 2.5), ink[n % 2 ? 'i' : 'I']));  // Waking up bursts it.
		if (!r || (d.eyes && toys)) return;
		const ring = (run) => each(-r, r + 1, -r, r + 1, (X, Y) => run(X, Y, Math.hypot(X, Y)));
		ring((X, Y, far) => { if (far <= r + 0.3) dot(x + X, y + Y, far > r - 0.7 ? ink.I : ink.i, far > r - 0.7 ? 1 : 0.45); });
		if (cast && next && r > 5) {
			const { w, h, ink: source, small } = cast[next], step = Math.max(w, h) / Math.round(r * 1.5), [cols, rows] = [Math.floor(w / step), Math.floor(h / step)];
			small[r] ||= Array.from({ length: cols * rows }, (_, n) => {
				const [found, left, top] = [[], n % cols * step, Math.floor(n / cols) * step];
				each(left, left + step, top, top + step, (a, b) => { if (a < w && b < h && source[b * w + a]) found.push(source[b * w + a]); });
				return found.length * 2 < step * step ? 0 : [0, 8, 16].reduce((sum, bit) => sum | found.reduce((all, color) => all + (color >> bit & 255), 0) / found.length << bit, 0xff000000) >>> 0;
			});
			small[r].forEach((color, n) => { if (color) dot(x - (cols >> 1) + n % cols, y - (rows >> 1) + Math.floor(n / cols), color); });
		}
		ring((X, Y, far) => { if (far < r - 1 && far > r - 2.6 && X < -1 && Y > 1) dot(x + X, y + Y, ink.w); });
	}
	// From one drawn position to the next: [tick, value, power]. A power above 1 gathers speed, one below 1 slows down.
	function track(t, [from, value], ...keys) {
		for (const [to, goal, power = 1] of keys) { if (t < to) return t <= from ? value : value + (goal - value) * ((t - from) / (to - from)) ** power; [from, value] = [to, goal]; }
		return value;
	}
	// The drawn moments of a hit: [tick, x, lean, width, power]. Who leans also bends, and who is pressed together gets taller.
	function moments(t, ...drawn) {
		const [x, lean, wide] = [[1, 0], [2, 0], [3, 1]].map(([part, usual]) => track(t, ...drawn.map((row) => [row[0], row[part] ?? usual, row[4]])));
		return { x, turn: lean, bend: lean * 0.55, wide, tall: wide ** -0.8 };
	}
	const arc = (t, from, to, height) => (t > from && t < to ? 4 * height * (t - from) * (to - t) / (to - from) ** 2 : 0);
	const jelly = (t) => (t >= 0 && t < 15 ? 0.15 * Math.cos(t * 0.95) * (1 - t / 15) : 0);
	// From side to side after a push. Each swing is smaller and a little quicker than the one before.
	function swing(t, size, beats = 5, keep = 0.62, first = 10) {
		if (t < 4) return t > 0 ? size * Math.sin(t * Math.PI / 8) : 0;
		for (let n = 0, left = t - 4, peak = size; n < beats; n += 1) {
			const [next, span] = [n === beats - 1 ? 0 : -peak * keep, first - n];
			if (left < span) return peak + (next - peak) * (1 - Math.cos(left / span * Math.PI)) / 2;
			[left, peak] = [left - span, next];
		}
		return 0;
	}
	const edge = () => Math.max(scene.middle, scene.W - scene.middle) + 52, put = (name, pose) => Object.assign(scene.poses[name], pose);
	const crawl = (s = Math.sin(scene.clock * 0.8)) => ({ wide: 1 + 0.12 * s, tall: 1 - 0.1 * s, bend: 3 * s });
	const gait = (size = 1, s = Math.sin(scene.clock * Math.PI / 4) * size) => ({ y: Math.abs(s) * 2, bend: s * 1.5, limbs: { leg: 24 * s, foot: -24 * s, arm: -16 * s, front: 30 * s, middle: -28 * s, hind: 26 * s } });
	const flail = (s = Math.sin(scene.clock * 1.3)) => ({ arm: 110 + 30 * s, leg: 35 * s, foot: -45 * s, near: 70 + 30 * s, far: -70 + 30 * s, front: 45 + 12 * s, middle: 38, hind: -50 - 12 * s });
	// It rolls on its round underside while it tilts, in steps of three degrees.
	const rock = (turn, more = {}) => Object.assign(scene.doll, { turn: Math.round(turn / 3) * 3, x: turn * Math.PI / 180 * R * 0.8, ...more });
	const hit = (x, y, from = 5, gap = 45) => scene.sparks.push({ x, y, from, gap, age: 0 });
	const dust = (x, count, reach = 8) => { for (let n = 0; n < count && scene.puffs.length < 14; n += 1) scene.puffs.push({ x: x + (n % 2 ? 1 : -1) * (reach + n), y: 1, dx: (n % 2 ? 1 : -1) * (0.8 + (n * 7 % 5) * 0.45), age: 0, size: 3 + (n * 5) % 3 }); };
	const on = (t, { [t]: event }) => event?.();  // What happens at this very tick
	function thud(x, strength, reach) {  // The whole page feels it.
		dust(x, 9, reach); jump(); scene.quake = 5;
		scene.hop = find('.update-content').animate([0, -strength, 1, 0].map((y) => ({ translate: `0 ${y}px` })), { duration: 240, easing: 'steps(3)' });
	}

	// Each act is a function of its own ticks. From tick `met` on, the bubble shows who comes next, and a
	// gate holds the act back until the install has got that far.
	const ACTS = [
		{ from: 0, who: 'caterpie', ticks: 60, met: 29, still: 28, play(t, at, home) {  // It draws back, and butts it with its head. The doll nods three times.
			put('caterpie', { ...moments(t, [0, at.caterpie], [16, -66], [23, -72, -15, 1.1, 0.5], [26, -73, -17, 1.12], [27, -57, 4, 1.18], [28, -44, 15, 0.76], [30, -43, 17, 0.82], [34, -66, -9, 1.06, 0.6], [39, -68, 5, 0.97], [44, -68], [58, home.caterpie]),
				...(t < 16 || t > 44 ? crawl() : {}), y: scene.toys ? arc(t, 18, 38, 40) : arc(t, 30, 36, 5) });
			on(t, { 28: () => hit(-23, 34) }); rock(swing(t - 28, 16, 6), { tall: 1 + jelly(t - 28) / 2 }); } },
		{ from: 15, who: 'machop', ticks: 76, met: 30, still: 32, play(t, at, home) {  // A proper chop, and it hurts him more.
			const hurt = t > 37 && t < 58;
			put('machop', { ...moments(t, [0, at.machop], [16, 62], [23, 67, 12, 1.06, 0.6], [27, 69, 16, 1.1], [28, 58, -3, 1.12], [29, 47, -15, 0.8], [32, 46, -17, 0.87], [37, 56, 7, 1.04, 0.5], [41, 57], [58, 57], [68, home.machop]), front: t > 26 && t < 40,
				y: arc(t, 40, 47, 7) + arc(t, 48, 54, 5), limbs: { arm: track(t, [16, 0], [23, 105, 0.6], [27, 125], [29, 24], [32, -8], [37, 40]) + (hurt ? 16 * Math.sin(t * 1.6) : 0), foot: hurt ? -34 : 0 }, ...(t < 16 || (t > 57 && t < 68) ? gait() : {}), ...(t > 67 ? { limbs: {} } : {}) });
			if (t > 30 && t < 42) put('caterpie', { turn: -10, bend: -7 });  // Too close for comfort
			on(t, { 29: () => hit(23, 38) }); rock(swing(t - 29, -66, 5, 0.66), { tall: 1 + jelly(t - 29) }); } },
		{ from: 30, who: 'scraggy', ticks: 132, met: 29, still: 42, gate: (t) => (t > 34 && t < 62 ? 32 + (t - 34) / 2.7 : 0), play(t, at, home) {  // Pressed flat, and let go finger by finger
			const { toys } = scene, held = t > 26 && t < 64, low = toys ? 15 : 4;
			put('scraggy', { ...moments(t, [0, at.scraggy], [12, -52], [16, -55, -10, 1.16, 0.6], [18, -50, 12, 0.86], [26, 4], [28, 4, 0, 1.06], [31, 4, 0, 0.96], [34, 4], [66, 4], [86, -46], [89, -46, 0, 0.8], [98, home.scraggy - 8], [118, home.scraggy - 8], [126, home.scraggy]), flip: t < 26 || t > 116 ? -1 : 1, front: toys, mid: t > 89 && t < 114,
				y: track(t, [18, 0], [24, 46, 0.6], [26, 46], [28, low, 2], [66, low], [72, 0]) + (t > 66 && t < 87 ? Math.abs(Math.sin((t - 66) * Math.PI / 5)) * 4 : 0) + arc(t, 89, 98, 16) + arc(t, 98, 103, 4), ...(t < 12 || t > 118 ? gait() : {}),
				...(t > 88 ? { turn: track(t, [89, 0], [98, -90], [108, -90], [114, 0]) } : {}), limbs: held ? { near: 28, far: -34 } : (t > 18 && t < 27) || (t > 88 && t < 100) ? flail() : {} });
			if (held) put('scraggy', { bend: 1.4 * Math.sin(t * 2.1) });  // He leans on it with all he has.
			scene.fingers = held && t > 27 && !toys ? clamp(8 - Math.floor((t - 36) / 3), 0, 8) : -1;
			on(t, { 28: () => dust(0, 8, 34), 89: () => hit(-36, 30), 99: () => dust(home.scraggy - 8, 5) }); rock(swing(t - 85, -54), { tall: track(t, [27, 1], [28, 0.16], [30, 0.34], [33, 0.25], [84, 0.25], [87, 1.2, 0.6], [90, 0.9], [93, 1.04], [95, 1]) }); } },
		{ from: 45, who: 'tauros', ticks: 104, met: 47, still: 47, play(t, at) {  // It paws the ground and charges. Right around goes the doll, a hand above the cushion.
			const far = scene.narrow ? -edge() : Math.max(-scene.middle + 10, -150), paw = t > 15 && t < 31 ? Math.sin((t - 15) * Math.PI / 5) : 0;
			put('tauros', { limbs: { front: 34 * paw }, ...moments(t, [0, at.tauros], [14, far], [20, far - 3, -5, 1.03], [31, far - 6, -7, 1.05], [34, far - 9, -8, 0.9], [37, far + 10, 7, 1.12, 1.4], [44, -72, 9, 1.12], [45, -58, 9, 0.84], [47, -56, 11, 0.79], [53, -62, -4, 1.05, 0.5], [56, -60], [72, edge(), 3, 1.08, 1.5]),
				...(t < 14 || (t > 34 && t < 45) || t > 55 ? gait(t < 14 ? 0.6 : 1.4) : {}), flip: -1, front: t > 33 && t < 52, here: t < 72 });
			if ([20, 25, 30, 36, 40, 58, 64].includes(t)) dust(scene.poses.tauros.x - (t < 34 ? -10 : 26), 3, 2);
			on(t, { 45: () => { hit(-22, 32); dust(-30, 4); }, 66: () => dust(0, 7, 34) }); rock(...(t < 66 ? [track(t, [45, 0], [66, 360, 0.8]), { x: 1.3 * arc(t, 45, 66, 14), y: 7 + arc(t, 45, 66, 26), tall: 1 + jelly(t - 45) }] : [swing(t - 62, 26), { tall: 1 - jelly(t - 66) }])); } },
		{ from: 60, who: 'tauros', ticks: 74, met: 21, still: 20, play(t, at) {  // It leans out of the way, towards the player, so its feet move down a little. Outside there is a wall.
			put('tauros', { x: track(t, [0, edge()], [6, edge()], [31, -edge()]), ...gait(1.4), turn: -8 + 4 * Math.cos(t * Math.PI / 4), wide: 1.1, tall: 0.94, flip: 1, here: t < 31 });
			if (t > 6 && t < 30 && t % 4 === 0) dust(scene.poses.tauros.x + 26, 3, 2);
			on(t, { 35: () => { thud(-scene.middle, 3); hit(-scene.middle, 30); } }); rock(t < 30 ? track(t, [4, 0], [14, 62, 1.4], [24, 66, 0.5], [30, 60]) : swing(t - 26, 60), { y: 7 - track(t, [6, 0], [14, 3], [26, 3], [34, 0]) }); } },
		{ from: 75, who: 'caterpie machop scraggy tauros', ticks: 78, met: 53, still: 76, gate: (t) => (t > 53 ? 77 + (t - 53) * 0.55 : 0), play(t, at) {  // One after the other they jump on top of it, and up it goes.
			const [{ toys, narrow, doll: d }, lifted] = [scene, Math.round(track(t, [54, 0], [76, 25]))], low = narrow ? -84 : 0;
			d.tall = track(t, [23, 1], [24, 0.15], [27, 0.33], [29, 0.24]) + lifted / 42 - [36, 44, 52].reduce((sum, land) => sum + (t >= land && t < land + 3 ? 0.05 : 0), 0) + (t > 54 ? 0.012 * Math.sin(t * 2.3) : 0);
			[['tauros', 14, 26, ...(toys ? [-17, 18, 0] : [3, 0, 0])], ['machop', 26, 18, ...(toys ? [17, 18, 0] : [12, 44, 90])], ['scraggy', 34, 22, ...(toys ? [2, 50, 0] : [44, 19, 0])], ['caterpie', 42, 11, ...(toys ? [2, 84, 0] : [-15, 51, 0])]].forEach(([name, from, height, x, above, turn], n, all) => {
				const [to, half] = [from + 10, clamp((t - from - 5) / 2, -1, 1)], sway = t < to ? 0 : (0.6 + lifted * 0.05) * (n + 1) * Math.sin((t - n * 3) * 0.28), mark = n ? at[name] : track(t, [0, at.tauros], [11, -66]);
				if (t < from) return put(name, { x: mark, ...(n || t > 10 ? {} : gait(1.4)), ...(n ? {} : { flip: -1 }), ...(t > from - 4 ? { wide: 1.12, tall: 0.86 } : {}), ...(narrow ? { y: low } : {}) });
				if (t === to) all.slice(0, n).forEach(([under]) => put(under, { land: 4 }));  // Those below feel it.
				put(name, { x: track(t, [from, mark], [to, x]) + sway, y: track(t, [from, low], [to, 42 * d.tall - 13 + above]) + arc(t, from, to, height), turn: track(t, [from, 0], [to, turn]) + sway, bend: sway * 1.5, front: true, mid: turn > 0, limbs: t < to ? flail() : { ...LYING, near: 125, far: -125, arm: 60 + sway * 8 } });
				if (!n && !toys) put(name, { flip: half < 0 ? -1 : 1, wide: Math.max(0.5, Math.abs(half)) });  // Tauros turns in the air.
			});
			on(t, { 24: () => dust(0, 9, 34) }); rock(0, { tall: d.tall }); } },
		{ from: 90, who: 'copperajah', ticks: 116, met: 92, still: 112, play(t, at) {  // Three steps that shake the floor. She makes sure where the stool is, and sits down.
			const { toys, narrow, start: { high } } = scene, heap = Math.max(high.scraggy, high.machop) > 20, side = toys ? 1 : track(t, ...(narrow ? [] : [[54, 1], [56, 0.5], [57, -0.5], [59, -1]]), [69, -1], [71, 0.8], [78, 0.8], [80, -1]);
			if (heap) ['caterpie', 'scraggy', 'machop', 'tauros'].forEach((name, n) => {  // Down they come, one after the other.
				const [from, to, lies] = [5 + n * 2, 18 + n * 2, name === 'machop' && !toys ? 90 : 0], turns = lies || (name === 'caterpie' && !toys);
				if (t <= to) put(name, { x: track(t, [2, at[name]], [to, narrow ? NARROW[name] ?? 40 : ASIDE[name]]), y: track(t, [2, high[name]], [from, high[name] + 9, 0.6], [to, 0, 1.7]), turn: track(t, [from, lies], [to, turns ? (lies ? 360 : -360) : 0]), mid: Boolean(turns), front: true, flip: HOMES[name] < 0 ? -1 : 1, limbs: flail() });
			});
			put('copperajah', { x: track(t, ...(narrow ? [[50, 34]] : [[24, edge()], [30, edge() - 34], [34, edge() - 34], [40, 108], [44, 108], [50, 68], [62, 68], [67, 42]]), [81, narrow ? 34 : 42], [86, toys ? 8 : SEAT]), front: true, wide: Math.max(0.45, Math.abs(side)), flip: side > 0 ? 1 : -1,
				y: toys && t > 84 ? track(t, [84, 0], [89, 44, 0.6], [91, 44], [98, 8, 2]) : arc(t, 24, 30, 5) + arc(t, 34, 40, 5) + arc(t, 44, 50, 5) + (narrow ? track(t, [50, -110], [60, 6, 0.6], [64, 0]) : 0), bend: track(t, [50, 0], [53, -7, 0.6], [57, 0], [71, 0], [73, -5], [78, -5], [81, 0], [89, 0], [93, 9], [98, -5, 2], [103, 0]),
				turn: toys ? 0 : track(t, [50, 0], [53, -4], [56, 0], [85, 0], [89, 6], [97, -22, 1.6], [100, -16], [104, -20]), limbs: t < 50 || (t > 61 && t < 68) || (t > 80 && t < 87) ? gait(0.7).limbs : { front: track(t, [89, 0], [99, 56]), hind: track(t, [89, 0], [99, 78]) } });
			on(t, { 30: () => thud(edge() - 34, 3), 40: () => thud(narrow ? edge() : 108, 3, 22), 50: () => thud(narrow ? edge() : 68, 3, 22), 97: () => thud(4, 2, 38) });
			rock(swing(t - 28, 16, 7), { tall: track(t, [2, at.tall], [6, heap ? 1.2 : 1, 0.6], [10, heap ? 0.9 : 1], [13, 1], [89, 1], [97, 0.08, 1.6]), gone: t > 96 }); } },
		{ who: '', ticks: 58, play(t) {  // The end: a quarter, half, and up. Five swings, one eye, the other eye, and there it stands.
			const { toys, narrow } = scene, tall = track(t, [5, 0.08], [8, 0.3, 0.6], [11, 0.3], [14, 0.54, 0.6], [17, 0.54], [20, 1.24, 0.6], [23, 0.86], [26, 1.06], [28, 1]), land = narrow ? 33 : 28;
			const down = track(t, [11, 0], [14, 11, 0.6], [17, 11], [20, 0]);  // She looks between her knees.
			put('copperajah', { x: track(t, [17, toys ? 8 : SEAT], [land, narrow ? 46 : ASIDE.copperajah]), here: !narrow || t < land, y: t < 17 ? (toys ? 8 : 0) + (tall - 0.08) * 42 : track(t, [17, 19], [20, 24, 0.5], [land, narrow ? -110 : 0, 2]), flip: toys ? 1 : -1, front: t < 25,
				turn: toys ? track(t, [17, 0], [22, 24], [28, 0]) : down - 20, bend: down * 0.6 + (t > 30 && t < 42 ? 4 * Math.sin(t * 0.9) : 0), limbs: { front: 56 + (t > 16 && t < 28 ? 24 * Math.sin(t) : 0), hind: 78 } });
			on(t, { [land]: () => thud(narrow ? edge() : ASIDE.copperajah, 5, 34), 47: () => hit(0, 30, 30, 22.5), 48: jump });
			rock(swing(t - 17, -46, 5, 0.62, 7), { tall, gone: t < 6, eyes: t < 38 ? 0 : t < 43 ? 1 : 3, label: t < 47 ? '' : state.offer.name }); } },
		{  // It still stands, but they don't: the big one drops on her bottom, and the others sink down against each other and
			// the cushion. All fall asleep, and it opens one eye once more. After a failure they give up as well.
			get who() { return state.phase === 'done' ? `caterpie machop scraggy ${scene.narrow ? '' : 'copperajah'}` : 'caterpie machop scraggy tauros'; }, ticks: 94, still: 94, play(t, at) {
				const { narrow, toys } = scene, won = state.phase === 'done', breath = 0.02 * Math.sin(t * 0.25) * clamp((90 - t) / 30, 0, 1), late = won && !narrow ? 28 : 2;
				if (won && !narrow) {  // She sways, slips and plumps down on her bottom. There she nods off, and sinks against Machop.
					const sits = track(t, [16, 0], [25, 1, 1.5]), nods = track(t, [38, 0], [41, 0.35, 0.6], [46, 0.2], [58, 1]);
					put('copperajah', { x: track(t, [15, at.copperajah], [25, 116]), front: true, flip: toys ? 1 : -1, asleep: t > 46, ...(toys ? { mid: true, turn: track(t, [12, 0], [16, -8], [25, 180, 2], [28, 168], [31, 180]) } : {
						y: arc(t, 16, 25, 5) - 7 * sits, turn: track(t, [3, 0], [9, -5], [16, 7], [25, -14, 1.5], [28, -20], [32, -16]) - 8 * nods, bend: -16 * nods, tall: 1 + breath - 0.05 * nods, limbs: { front: 56 * sits, hind: 78 * sits } }) });
					on(t, { 25: () => { dust(116, 9, 40); ['caterpie', 'scraggy'].forEach((name) => put(name, { air: 9 })); } });
				}
				[['scraggy', 0, ...(narrow ? [-42, -1, 14] : [-62, -2, -12]), -1], ['caterpie', 5, ...(narrow ? [toys ? 96 : 84, 0, -8] : [-94, 0, 22]), 1], ['machop', won && !narrow ? -26 : 2, toys ? 66 : 50, -9, -18, -1], ['tauros', 4, narrow ? edge() : 108, -14, 0, 1]].forEach(([name, wait, x, y, turn, flip]) => {
					if (won && name === 'tauros') return;
					const from = late + wait, to = from + 14, down = track(t, [to, 0], [to + 7, 1, 2]), walks = t > from && t < to && Math.abs(at[name] - x) > 6;
					put(name, { x: track(t, [from, at[name]], [to, x]), flip: down || Math.abs(at[name] - x) < 6 ? flip : at[name] > x ? 1 : -1, ...(walks ? (name === 'caterpie' ? crawl() : gait(0.7)) : {}), ...(down ? {
						y: toys && name !== 'machop' ? 0 : y * down, mid: toys, turn: (!toys ? turn : name === 'machop' ? 74 : 90) * down, tall: 1 + breath, bend: name === 'machop' ? -6 * down : 60 * breath, limbs: name === 'machop' ? { leg: 72 * down, lap: 1, arm: -50 * down } : name === 'tauros' ? LYING : {} } : {}), front: name !== 'tauros' && name !== 'scraggy', asleep: t > late + 30 });
				});
				scene.flag = !won && t > 19; scene.veil = Math.round(track(t, [46, 0], [66, 6])) / 20;
				rock(won ? swing(t - 25, 9, 4) : swing(t + 4, at.turn), { tall: won ? 1 : track(t, [0, at.tall], [4, 1.12], [7, 1]), eyes: !won ? 0 : toys || t < 60 ? 3 : t < 64 || (t > 79 && t < 88) ? 2 : 0, label: won ? state.offer.name : '' }); } },
	];
	const [LAST, END, FAIL] = [6, 7, 8], due = () => ACTS.slice(0, END).findLastIndex(({ from }) => (state.percent || 0) >= from);
	const places = ({ act, narrow } = scene) => (narrow ? { tauros: edge(), copperajah: edge(), ...NARROW } : act < LAST ? HOMES : { ...ASIDE, tauros: edge(), ...(act === FAIL && { copperajah: edge() }) });
	function begin(act) {
		const { poses, doll: { tall, turn }, clock, narrow } = scene, invited = act === FAIL ? [0, 1, 2, ...(state.phase === 'done' && !narrow ? [4] : [])] : act === LAST ? [4] : act === END ? (narrow ? [0, 1] : []) : [0, 1, 2, 3].slice(0, act + 1);
		const start = { tall, turn: clamp(turn > 180 ? turn - 360 : turn, -66, 66), high: {} };
		Object.assign(scene, { act, start, t: narrow && act === 3 ? 26 : 0, clock: act === END ? 17 : clock });
		NAMES.forEach((name, n) => {
			const pose = poses[name], outside = HOMES[name] < 0 || (n === 3 && act !== 4) ? -edge() : edge();
			if (!pose.here) Object.assign(pose, { here: invited.includes(n), sunk: 9, x: narrow && n < 3 ? NARROW[name] : outside });
			[start[name], start.high[name]] = [pose.x, pose.y];
		});
	}
	// Where everybody is at this tick. Who has no part in the act goes to their place and watches. Where
	// there is only room between the words, they wait below the edge of the window instead.
	function stage() {
		const { poses, clock, act, t, start, narrow, soft, doll: d } = scene, { play, who, met } = ACTS[act], [homes, before] = [places(), d.turn];
		NAMES.forEach((name, n) => {
			const [pose, busy] = [poses[name], who.includes(name) || (act === END && (n === 4 || (narrow && n < 2 && t > 28)))], way = homes[name] - pose.x;
			Object.assign(pose, { y: 0, turn: 0, asleep: false, wide: 1, tall: 1 - 0.015 * (1 + Math.sin(clock * 0.2 + n * 2)), bend: 4 * Math.sin(before * Math.PI / 180), mid: false, front: false, limbs: {}, flip: HOMES[name] < 0 ? -1 : 1 });
			pose.sunk = narrow ? clamp(pose.sunk + (busy ? -1 : pose.was < 3 ? 1 : 0), 0, 9) : 0;
			if (narrow && !busy && pose.sunk > 8) pose.x = homes[name];
			if (!narrow && Math.abs(way) > 4 && !busy) Object.assign(pose, { x: pose.x + clamp(way, -1, 1) * Math.min(act === END ? 11 : 5, Math.abs(way)), flip: way > 0 ? -1 : 1 }, n ? gait() : crawl());
			if (pose.air) pose.y += arc(pose.air -= 1, 0, 9, n === 3 ? 5 : 10);
		});
		Object.assign(scene, { fingers: -1, flag: false, veil: 0, next: act < END ? NEXT[t < met ? act : act + 1] : null }); rock(0, { y: 7, tall: 1, eyes: 0, label: '', gone: false }); play(t, start, homes);
		// Whatever flies gets longer, and whatever lands gives way and springs back.
		NAMES.forEach((name) => {
			const pose = poses[name], y = pose.y - (pose.sunk / 9) ** 2 * 84, [fall, lying] = [y - (pose.was ?? y), Math.abs(spin(pose.turn)[1]) > 0.7], lands = pose.fall < -2.6 && fall > -1;
			if (lands && pose.fall < -4.2 && pose.here && Math.abs(y) < 2) dust(pose.x, 4, 10);
			Object.assign(pose, { y, was: y, fall, land: lands ? 5 : Math.max(0, (pose.land || 0) - 1), force: lands ? clamp(-pose.fall / 5, 0.5, 1) : pose.force ?? 1 });
			const give = pose.land ? [0, -0.03, -0.07, 0.03, 0.13, 0.2][pose.land] * pose.force : -clamp(Math.abs(fall) * 0.022, 0, 0.14);
			pose[lying ? 'wide' : 'tall'] *= 1 - give; pose[lying ? 'tall' : 'wide'] *= 1 + give * 0.7;
		});
		const { here, x } = poses.tauros, swung = d.turn - before;
		d.lag = clamp((d.lag || 0) * 0.55 + (Math.abs(swung) > 90 ? 0 : swung), -9, 9);
		soft.speed = (soft.speed + ((d.gone ? 2 : d.y > 9 ? 0 : 1.45 - 0.45 * Math.min(1.4, d.tall)) - soft.load) * 0.34) * 0.72; soft.load += soft.speed;
		if ([3, 4].includes(act) && !narrow && here && Math.abs(x) < edge() - 2) NAMES.slice(0, 3).forEach((name) => { if (!poses[name].air && Math.abs(x - poses[name].x) < 34) poses[name].air = 9; });
	}
	// The install sets the pace: who is behind hurries, and what there is no time for is left out.
	function tick() {
		if (!scene.cast) return draw();
		const over = state.phase !== 'installing', goal = over ? LAST : due();
		Object.assign(scene, { clock: scene.clock + 1, quake: Math.max(0, scene.quake - 1) });
		for (let rate = scene.act > LAST ? 1 : over ? 5 : clamp(1 + goal - scene.act, 1, 3); rate; rate -= 1) {
			const { ticks, gate } = ACTS[scene.act];
			if (scene.t >= ticks && scene.act === FAIL) return rest();
			if (scene.t < ticks) scene.t += goal > scene.act || over || !(gate?.(scene.t) > (state.percent || 0)) ? 1 : 0;
			else if (over || goal > scene.act) begin(over ? (scene.act < END ? END : FAIL) : goal);
			stage();
		}
		draw();
	}
	// How things stay without a clock: asleep, asleep with the version on its belly, or with everybody worn out around it
	function rest() {
		const { phase, offer } = state, act = phase === 'installing' ? due() : phase === 'failed' || scene.stays ? FAIL : -1, busy = act >= 0;
		clearInterval(scene.timer); if (busy) begin(act);
		NAMES.forEach((name) => put(name, { here: busy && scene.poses[name].here, x: places()[name], was: 0, fall: 0, land: 0, air: 0 }));
		rock(0, { y: 7, tall: 1, eyes: phase === 'done' && scene.toys ? 3 : 0, label: phase === 'done' ? offer.name : '', gone: false, lag: 0 });
		Object.assign(scene, { timer: 0, clock: 40, quake: 0, soft: { load: 1, speed: 0 }, next: phase === 'idle' ? 'caterpie' : null });
		for (let n = 0; busy && n < 20; n += 1) { scene.t = ACTS[act].still; stage(); }  // Until all has settled
		Object.assign(scene, { puffs: [], sparks: [], ...(busy ? {} : { t: 99, flag: false, fingers: -1, veil: 0 }) }); draw();
	}
	// Scraggy's hands on the flat doll. It lets go one finger at a time.
	function hands(middle, { inks: ink, fingers } = scene) {
		if (fingers >= 0) each(0, 8, 0, 1, (n, _, [low, high] = n < fingers ? [12, 18] : [14, 22]) => each(0, 4, low, high + 1, (X, Y, rim = X % 3 === 0, end = Y === low || Y === high) => {
			if (!rim || !end) dot(middle + (n < 4 ? -25 : 13) + n % 4 * 3 + X, Y, end || (rim && (Y < 15 || Y > 17 || [0, 6].includes(n % 4 + X))) ? ink['#'] : ink.g);
		}));
	}
	// Caterpie keeps the minutes on a stand beside it, with the pencil in its mouth: a check mark for every
	// test. When all have given up, the sheet becomes a white flag.
	function minutes(middle) {
		const { poses: { caterpie: pose }, clock, act, t, flag, inks: ink, toys, narrow } = scene, [x, y] = [middle + Math.round(pose.x), Math.round(pose.y)];
		if (flag) {
			const pole = middle + 98, wave = (a) => Math.round(1.4 * Math.sin(a / 2.6 - t * 0.35));
			each(0, 3, 0, 36, (a, b) => dot(pole + a, b, ink[a === 1 ? (b > 33 ? 'Y' : 'm') : '#']));
			each(0, 17, 0, 12, (a, b) => dot(pole + 3 + a, 22 + b + wave(a), ink[a % 16 && b % 11 ? (wave(a + 1) < wave(a) ? 'b' : b < 3 || wave(a + 1) > wave(a) ? 'W' : 'w') : '#']));
		}
		if (narrow || toys || !pose.here) return;
		const [left, busy] = [middle + Math.round(Math.min(pose.x, HOMES.caterpie)) - 37, clock % 90 < 30 && clock % 4 < 2 ? 1 : 0];
		[[2, 0.2], [11, -0.2]].forEach(([foot, slant]) => each(-1, 3, 0, 13, (a, b) => dot(left + foot + a + Math.round((b - 12) * slant), b, ink[a < 0 || a > 1 ? '#' : a ? 'm' : 'l'])));
		each(0, 15, 12, 33, (a, b) => dot(left + a, b, ink[a % 14 === 0 || b === 12 || b === 32 ? '#' : a === 1 || b === 31 ? 'l' : a === 13 || b === 13 ? 'n' : flag || b > 29 ? 'm' : a === 11 || b === 15 ? 'W' : a === 12 || b === 14 ? 'n' : 'w']));
		each(4, 11, 29, 34, (a, b) => { if (b < 32 || (a > 5 && a < 9)) dot(left + a, b, ink[a === 4 || a === 10 || b === 29 || b === 33 ? '#' : b === 31 ? 'a' : 'b']); });
		if (act < FAIL) scene.passed = Math.min(6, act + (act < END && t > ACTS[act].met + 12 ? 1 : 0));
		for (let n = 0; !flag && n < scene.passed; n += 1) { [[3, 27], [4, 26], [5, 28]].forEach(([a, b]) => dot(left + a, b - n * 2, ink.e)); each(6, n % 2 ? 9 : 11, 0, 1, (a) => dot(left + a, 27 - n * 2, ink.d)); }
		if (act < END && Math.abs(pose.x - HOMES.caterpie) < 3 && pose.y < 1 && !pose.air) each(0, 9, 0, 3, (a, b) => dot(x - 20 + a + busy, 25 + b + (a > 4 ? 1 : 0), ink[a === 0 ? '#' : a < 3 ? 'h' : a > 7 ? 4 : ['o', 'y', 'Y'][b]]));
	}
	function draw() {
		const { W, middle, buffer, image, context, poses, doll: d, inks: ink, cast, quake } = scene;
		const here = NAMES.filter((name) => cast && poses[name].here).map((name) => [name, { ...poses[name], x: middle + Math.round(poses[name].x), y: Math.round(poses[name].y) }]);
		const all = (front) => here.forEach(([name, pose]) => { if (Boolean(pose.front) === front) show(name, pose); });
		const shadow = (x, half) => each(-half, half, -4, 2, (X, Y) => { if (((X + 0.5) / half) ** 2 + ((Y + 1.5) / 2.6) ** 2 < 1) dot(x + X, Y, ink.k, 0.35); });
		buffer.fill(0); shadow(middle, 42); here.forEach(([name, { x, y }]) => { if (y > -20) shadow(x, Math.max(0, Math.round(cast[name].w * 0.42 - y * 0.2))); });
		// Rays start outside of what was hit and stay behind everybody.
		scene.sparks = scene.sparks.map((spark) => ({ ...spark, age: spark.age + 1 })).filter(({ age }) => age < 8);
		scene.sparks.forEach(({ x, y, from, gap, age }) => each(0, 9, Math.max(0, age - 3) * 5, Math.min(age, 5) * 5 + 3, (n, step) => {
			const [c, d] = spin(n * gap), far = from + step / 2 * (n % 2 ? 0.7 : 1);
			each(0, gap < 45 ? 2 : 1, 0, 1, (wide) => dot(middle + Math.round(x + c * far - d * wide), Math.round(y + d * far + c * wide), step > Math.min(age, 5) * 5 - 4 ? ink.Y : n % 2 ? ink.y : ink.o));
		}));
		scene.faded = scene.veil; all(false); minutes(middle); scene.faded = 0; cushion(middle);
		if (!d.gone) doll({ ...d, x: middle + Math.round(d.x), y: Math.round(d.y) });
		else each(-25, 26, 6, 9, (X, Y) => { if (Math.abs(X) < 25 || Y === 7) dot(middle + X, Y, Math.abs(X) > 23 || Y === 6 ? ink['#'] : ink[Y > 7 ? 'r' : 2]); });  // This is left of it.
		hands(middle); scene.faded = scene.veil; all(true); scene.faded = 0; if (d.gone) cushion(middle, 25);
		// Dust: three round lumps that roll outwards
		scene.puffs = scene.puffs.map((puff) => ({ ...puff, x: puff.x + puff.dx * (15 - puff.age) / 9, y: puff.y + 0.3, age: puff.age + 1 })).filter(({ age }) => age < 15);
		scene.puffs.forEach(({ x, y, dx, age, size }) => {
			const r = size * Math.sin(Math.PI * (age / 15) ** 0.6), lumps = [0, 125, 235].map((angle) => spin(angle - dx * age * 14).map((way) => way * r * 0.62)), inside = (X, Y) => lumps.some(([a, b]) => Math.hypot(X - a, Y - b) < r * 0.75);
			each(-9, 10, -9, 10, (X, Y) => { if (inside(X, Y)) dot(middle + Math.round(x) + X, Math.round(y + r * 0.7) + Y, inside(X + 1, Y - 1) ? (inside(X - 1, Y + 2) && inside(X + 2, Y - 3) ? ink.W : inside(X + 2, Y - 3) ? ink.w : ink.b) : ink.c); });
		});
		bubble(middle); context.clearRect(0, 0, W, H); context.putImageData(image, 0, [0, 1, -2, 2, -1, 2][quake]);
	}
	// The scene is as large as fits under the dialogue box, in whole pixels. It stands under the rows, or
	// where that is too low, between the words on their left and their right.
	function lay() {
		const { left, width } = find('.main-content').getBoundingClientRect(), range = document.createRange(), up = innerHeight - find('.content-scroll').scrollTop;
		const box = (part) => { range.selectNodeContents(part); return (part.firstElementChild || range).getBoundingClientRect(); };
		const rows = [...document.querySelectorAll('.group .px-row')].filter((row) => row.offsetParent).map(({ children: [name, value] }) => [box(name), box(value)]);
		const [from, to] = [Math.max(left, ...rows.map(([name]) => name.right)), Math.min(left + width, ...rows.map(([, value]) => value.left))];
		const free = up - find('#update-dialogue').getBoundingClientRect().bottom, floor = up - Math.max(0, ...rows.map(([name]) => name.bottom));
		const px = clamp(Math.floor(Math.min(free / 118, width / 290, floor / 66)), 1, 3), W = Math.ceil(width / px), image = scene.context.createImageData(W, H);
		Object.assign(scene.canvas, { width: W, height: H }).style.cssText = `left: ${left}px; width: ${W * px}px; ${free < 104 ? 'display: none' : ''}`;
		Object.assign(scene, { W, image, buffer: new Uint32Array(image.data.buffer), middle: Math.round(((from + to) / 2 - left) / px), narrow: floor / px < 62 });
	}
	function build() {
		const canvas = Object.assign(document.createElement('canvas'), { className: 'tumbler-stage' });
		canvas.setAttribute('aria-hidden', 'true'); find('.main-content').prepend(canvas);
		const toys = hidden();
		const mine = scene = { canvas, context: canvas.getContext('2d'), hidden: toys, toys, faces: {}, clock: 40, quake: 0, veil: 0, passed: 6, puffs: [], sparks: [], fingers: -1, act: 0, t: 0, doll: {}, soft: { load: 1, speed: 0 }, inks: inks(canvas),
			poses: Object.fromEntries(NAMES.map((name) => [name, { x: 0, y: 0, turn: 0, bend: 0, flip: 1, wide: 1, tall: 1, limbs: {}, sunk: 9 }])) };
		rock(0, { y: 7, tall: 1, eyes: 0, label: '', lag: 0 }); lay();
		['.main-content', '#update-dialogue', '#channel-settings'].forEach((part) => resize.observe(find(part)));
		[document.documentElement, document.body].forEach((element) => restyle.observe(element, { attributeFilter: ['data-theme', 'class'] }));
		if (toys) { scene.cast = shed(); return; }
		const load = ([name, number], image = Object.assign(new Image(), { src: `../../user_files/sprites/front_default_gif/${number}.gif` })) => image.decode().then(() => cut(image, name));
		photos ||= Promise.all(Object.entries(TESTERS).map((tester) => load(tester)));
		photos.catch(() => null).then((pictures) => {
			if (scene === mine) Object.assign(scene, { cast: pictures ? Object.fromEntries(pictures.map((picture, n) => [NAMES[n], picture])) : shed(), toys: !pictures });
			if (scene === mine && !scene.timer) rest();
		});
	}
	function clear() {
		if (!scene) return;
		clearInterval(scene.timer); [resize, restyle].forEach((observer) => observer.disconnect()); scene.hop?.cancel(); scene.canvas.remove(); scene = null;
	}

	function update(next) {
		const last = state.view === next.view ? state.phase : '', { phase } = state = next;
		if (next.view !== 'stable') return clear();
		const stays = phase === 'done' && (last === 'installing' || scene?.stays);
		if (scene && scene.hidden !== hidden()) clear();
		const fresh = !scene && !build();
		scene.stays = stays;
		if (phase === 'installing' ? still.matches : fresh || (phase !== last && (last !== 'installing' || still.matches || !['done', 'failed'].includes(phase)))) return rest();
		if (phase === last && !fresh) return;
		if (phase !== 'done') begin(phase === 'failed' ? FAIL : due());
		else if (scene.act !== LAST) { begin(LAST); scene.t = Math.max(scene.start.high.scraggy, scene.start.high.machop) > 20 ? 1 : 22; }  // A Copperajah who isn't there yet has to hurry.
		scene.timer ||= setInterval(tick, TICK);
	}
	window.updateAnimations['stable-tumbler'] = update;
})();
