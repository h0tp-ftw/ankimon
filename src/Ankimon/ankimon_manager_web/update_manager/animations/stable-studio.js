// Stable: the window is an old daylight studio, and Zigzagoon has everybody up on the
// stand for a group photograph. One guest after another comes and sits down in the low light, and at
// a hundred percent the only one missing is he himself. That is what the empty stool is for. Then the
// print hangs on the page, everybody has gone home, and he sleeps on the steps in the evening light.
(() => {
	'use strict';
	// Milliseconds after the last percent: he hits the stool, the shutter falls, the photograph leaves for its
	// corner, it hangs there, and nothing moves any more. The last one is for a failure.
	const [LAND, FREEZE, LEAVE, HOME, SHOW, FAIL] = [1340, 1660, 2900, 4200, 6900, 2800];
	const [TICK, STEP] = [40, 0.8];  // The acts are timed in steps of 50 milliseconds, and there are 25 pictures a second.
	const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + 0.5) / 16); const { hypot, round, floor, ceil, max, min, sin, cos, sqrt, abs, PI } = Math;
	const clamp = (value, low = 0, high = 1) => min(high, max(low, value));
	const chance = (n) => abs(sin(n * 127.1 + 3.7) * 43758.5) % 1;  // The same every time
	const dither = (x, y) => BAYER[(y & 3) * 4 + (x & 3)]; const smooth = (part) => part * part * (3 - 2 * part); const within = (time, from, until) => clamp((time - from) / (until - from));
	const settling = (part) => 1 - cos(part * PI * 2.5) * (1 - part) ** 2;  // Goes a little too far and comes back
	const wave = (t) => abs((t % 1 + 1) % 1 - 0.5) * 2;  // 1, 0, 1: a zigzag
	const both = (run) => [-1, 1].forEach(run); const each = (left, top, right, bottom, run) => { for (let y = round(top); y < bottom; y += 1) for (let x = round(left); x < right; x += 1) run(x, y); };

	// Who is invited, with the place of each on its picture: left, top, right, bottom. The tall ones
	// stand in the upper rows, and the others from the front row up. The first two carry the slate.
	const TALL = '143:18,15,80,82 760:21,14,75,82 202:25,23,71,74 195:19,25,78,77 242:21,21,74,75 241:21,25,75,72 531:21,19,66,71 113:23,26,74,70 115:11,19,82,80 217:17,15,78,83 232:8,24,80,72 356:11,14,85,82 426:18,19,78,78 326:19,16,77,80 108:21,24,77,76 40:28,19,68,76 36:20,24,72,76 80:23,20,76,80';
	const SMALL = '4:30,29,68,71 25:31,24,70,70 39:32,30,66,65 133:30,21,67,68 54:33,24,67,69 393:33,28,60,63 722:33,30,63,65 501:33,30,62,66 831:25,30,66,70 7:29,29,67,68 1:28,30,63,63 52:27,23,68,72 175:33,34,57,62 58:24,26,72,68 446:28,25,64,71 258:29,27,68,69 495:28,30,68,67 498:29,25,62,64 816:30,23,66,69 300:25,27,71,67 311:30,26,61,69 312:31,26,67,69 152:33,28,72,72 155:32,28,74,65 158:27,30,64,66 37:20,28,73,74 216:34,30,61,66 246:31,28,65,72 255:36,27,61,70 298:29,25,73,68 302:27,27,69,70 327:29,22,64,72 331:19,30,73,67 352:25,21,71,75 363:29,31,68,65 387:32,27,63,69 390:32,27,62,72 399:27,29,69,68 403:25,30,72,66 417:26,24,70,73 427:32,19,64,76 438:34,23,63,73 440:34,27,63,69 447:26,25,68,70 504:27,30,71,70 509:26,23,70,72 511:24,27,64,69 519:34,32,66,69 546:23,34,73,62 570:28,24,68,71 572:21,26,78,75 607:35,29,62,66 613:35,29,62,65 650:31,24,65,71 653:29,26,67,69 656:32,30,64,65 659:30,19,66,77 667:28,24,68,71 674:34,27,62,69 684:30,31,66,65 702:25,30,71,66 725:24,28,71,68 728:28,28,68,67 731:33,27,63,69 734:18,32,79,67 755:36,21,56,71 761:30,30,66,66 775:25,32,70,70 777:28,28,68,68 810:29,26,65,68 813:30,20,63,71 819:27,23,69,72 835:30,26,64,69 183:27,31,70,65 194:26,34,67,65 209:27,28,66,67 60:29,35,77,69 104:22,27,63,66 132:30,33,66,62 231:28,34,65,65 360:30,28,69,68';
	const HATS = { 446: ['party', -2, 8, 8], 195: ['top', -7, 3], 54: ['straw', -2, 8, 6], 393: ['sailor', -2, 2], 722: ['bowler', 0, 2] };  // To the right of the middle, down, and how much hair it presses flat

	// Every color is mixed from the page's own: 'a 30 b' is 30% of a in b.
	const FIGURE = {  // The plain tone. The outline, the shade and the light come from it.
		fur: 'type-dark 82 type-ground 86 white', cream: 'type-ground 22 white 90 type-dark', mask: 'type-dark 52 black', nose: 'type-dark 30 black', white: 'white',
		iris: 'type-fire 45 type-dark 72 black', pink: 'type-fairy 74 type-fighting 80 white', scarf: 'type-grass 80 black', cap: 'type-water 34 type-steel 66 black',
		velvet: 'type-fighting 78 black', brass: 'type-ground 62 type-fire 74 black', leaf: 'type-grass 55 type-ice 58 black', wood: 'type-ground 30 type-dark 84 black', slate: 'type-ice 22 black', chalk: 'white 92 type-ice',
		cross: 'danger', straw: 'type-ground 72 white 92 type-dark', felt: 'type-dark 22 black', party: 'type-psychic 82 black', navy: 'type-water 62 black', rust: 'type-fire 68 type-dark 90 white', sky: 'type-steel 66 type-water 74 white',
	};
	const [TONES, STEPS] = [5, 6];  // Outline, shade, plain, light and shine of a figure
	const ROOM = {  // From dark to light in six steps: dark mode, light mode, and the photograph, which only looks at how bright it is
		iron: ['type-ice 5 bg-darker > type-ice 24 bg-dark', 'type-grass 20 type-steel 60 white > white 90 type-steel', 'black 70 white > black 40 white'],
		pane: ['type-flying 8 bg-dark > type-ice 22 bg-dark', 'type-ice 16 white > white', 'black 40 white > white'],
		wall: ['type-grass 40 type-ice 9 bg-darker > type-grass 50 type-ice 36 bg-dark', 'type-grass 50 type-ice 42 white > type-grass 40 type-ice 8 white', 'black 78 white > black 46 white'],
		sky: ['type-flying 40 type-water 26 bg-dark > type-ground 60 type-ice 52 bg-dark', 'type-flying 40 type-ice 36 white > type-ground 18 white', 'black 44 white > black 12 white'],
		hill: ['type-water 40 type-ghost 24 bg-dark > type-ice 70 white 52 bg-dark', 'type-ghost 40 type-ice 58 white > white', 'black 66 white > black 14 white'],
		lake: ['type-water 26 bg-dark > type-ice 52 bg-dark', 'type-water 40 type-ice 50 white > type-ice 20 white', 'black 62 white > black 30 white'],
		wood: ['type-dark 14 black > type-ground 28 type-dark 88 black', 'type-ground 40 type-dark 62 white > type-ground 24 white', 'black 92 white > black 56 white'],
		rug: ['type-water 14 black > type-water 60 type-ghost 52 black', 'type-water 60 type-steel 74 white > type-water 34 white', 'black 84 white > black 60 white'],
		flags: ['type-fire 46 bg-dark > type-fire 60 bg-dark', 'type-fire 70 white > type-fire 50 white', 'black 60 white > black 20 white'],
	};
	const numbered = (table, many) => Object.fromEntries(Object.keys(table).map((name, index) => [name, 1 + index * many])); const [M, R] = [numbered(FIGURE, TONES), numbered(ROOM, STEPS)];

	// ---------- Painting ----------
	// A figure is a pile of shapes, each lit from the upper right like something round. A shape
	// is a list of points, so that a figure can turn, squash and have any size.
	let [sheetWide, sheetHigh, cells, tones, owner, shapes, matrix] = [0, 0, [], [], [], [], []];
	function moved(x, y, run, wide = 1, tall = wide, turn = 0) {
		const [a, b, c, d, e, f] = matrix; const [A, B, C, D] = [cos(turn) * wide, sin(turn) * wide, -sin(turn) * tall, cos(turn) * tall]; const kept = matrix;
		matrix = [a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D, a * x + c * y + e, b * x + d * y + f]; run(); matrix = kept;
	}
	// `rim` gives it a line where it lies over something else, and `fur` lets its tones meet in zigzags.
	function shape(points, ink, { rim = 1, lift = 0, fur = 0, plain = 0 } = {}) {
		const path = points.map(([x, y]) => [matrix[0] * x + matrix[2] * y + matrix[4], matrix[1] * x + matrix[3] * y + matrix[5]]); let [left, right, top, bottom] = [1e4, -1e4, 1e4, -1e4];
		for (const [x, y] of path) { left = min(left, x); right = max(right, x); top = min(top, y); bottom = max(bottom, y); }
		const [middle, center, wide, tall] = [(left + right) / 2, (top + bottom) / 2, (right - left) / 2 + 0.5, (bottom - top) / 2 + 0.5]; const long = fur * hypot(matrix[0], matrix[1]);
		shapes.push(rim); const own = shapes.length - 1;
		for (let y = max(1, ceil(top - 0.5)); y < min(sheetHigh - 1, bottom); y += 1) {
			const [cuts, down] = [[], (y + 0.5 - center) / tall];
			for (let n = 0, last = path.length - 1; n < path.length; last = n, n += 1) {
				const [one, two] = [path[last], path[n]]; if ((one[1] <= y + 0.5) !== (two[1] <= y + 0.5)) cuts.push(one[0] + (y + 0.5 - one[1]) / (two[1] - one[1]) * (two[0] - one[0]));
			}
			cuts.sort((one, two) => one - two);
			for (let n = 0; n < cuts.length; n += 2) for (let x = max(1, round(cuts[n])), end = min(sheetWide - 1, round(cuts[n + 1])); x < end; x += 1) {
				const i = y * sheetWide + x; cells[i] = ink; owner[i] = own;
				if (plain) { tones[i] = 2 + lift; continue; }
				const across = (x + 0.5 - middle) / wide; const bulge = 1 - across * across - down * down;
				const edge = fur ? (wave((x - middle + (y - center) / 2) / long) - 0.5) * 0.95 : (dither(x, y) - 0.5) * 0.5;
				tones[i] = clamp(floor((0.55 * across - 0.75 * down + (bulge > 0 ? 0.45 * sqrt(bulge) : 0) + lift) * 1.9 + 1.75 + edge), 1, 4);
			}
		}
	}
	const oval = (x, y, wide, tall, ink, options) => shape(Array.from({ length: 28 }, (_, n) => [x + cos(n / 14 * PI) * wide, y + sin(n / 14 * PI) * tall]), ink, options);
	const flat = (lift = 0) => ({ rim: 0, plain: 1, lift });  // One tone, without a line
	const soft = (lift = 0, fur = 0) => ({ rim: 0, lift, fur });
	function limb(points, ink, options) {  // A limb through points [x, y, thickness]
		const [one, two] = [[], []];
		points.forEach(([x, y, thick], n) => {
			const [before, after] = [points[max(0, n - 1)], points[min(points.length - 1, n + 1)]]; const long = (hypot(after[0] - before[0], after[1] - before[1]) || 1) / thick;
			const [dx, dy] = [(after[0] - before[0]) / long, (after[1] - before[1]) / long]; if (!n) one.push([x - dx * 0.8, y - dy * 0.8]);
			one.push([x - dy, y + dx]); two.unshift([x + dy, y - dx]); if (n === points.length - 1) one.push([x + dx * 0.8, y + dy * 0.8]);
		});
		shape([...one, ...two], ink, options);
	}
	// Balls of fur, the lowest first: [x, y, half width, half height, color, spikes, their length].
	// The spikes go from one angle to another. The rest is smooth.
	const tufts = (list, from, to, options) => list.forEach(([x, y, wide, tall, ink, spikes, long]) => {
		const points = []; const step = (to - from) / spikes;
		for (let n = 0; n < spikes; n += 1) [[n, 1], [n + 0.5, 1 + long * (0.75 + 0.5 * chance(n * 3.7 + spikes))]].forEach(([at, far]) => {
			points.push([x + cos(from + at * step) * wide * far, y + sin(from + at * step) * tall * far]);
		});
		for (let at = to; at < from + 2 * PI - 0.01; at += 0.24) points.push([x + cos(at) * wide, y + sin(at) * tall]);
		shape(points, M[ink], { fur: 9, ...options });
	});
	const mirror = (side, points, dx = 0, wide = 1) => points.map(([x, y]) => [x * side * wide + dx, y]);
	const canvas = (wide, high) => Object.assign(document.createElement('canvas'), { width: wide, height: high });
	const sheets = {};  // Sheets for what is drawn anew with every frame
	function print(wide, high, color, name) {  // A picture from a list of colors, one for each pixel
		let sheet = sheets[name + wide];
		if (!sheet || sheet.picture.height !== high) {
			const picture = canvas(wide, high); const pen = picture.getContext('2d'); const image = pen.createImageData(wide, high);
			sheet = { picture, pen, image, out: new Uint32Array(image.data.buffer) }; if (name) sheets[name + wide] = sheet;
		}
		const { picture, pen, image, out } = sheet; for (let i = 0; i < out.length; i += 1) out[i] = color(i);
		pen.putImageData(image, 0, 0); return picture;
	}
	function sketch(wide, high, run, inks, name) {  // Runs a drawing on an empty sheet, with outlines in the ink of what they surround.
		const many = wide * high; [sheetWide, sheetHigh, shapes, matrix] = [wide, high, [0], [1, 0, 0, 1, 0, 0]];
		if (cells.length < many) [cells, tones, owner] = [new Uint8Array(many), new Uint8Array(many), new Uint16Array(many)];
		else { cells.fill(0, 0, many); owner.fill(0, 0, many); }
		run(); const above = (at, own) => (owner[at] > own && shapes[owner[at]] ? cells[at] : 0);
		return print(wide, high, (i) => {
			const [cell, own] = [cells[i], owner[i]]; const near = above(i - 1, own) || above(i + 1, own) || above(i - wide, own) || (i + wide < many ? above(i + wide, own) : 0);
			return cell ? inks[near ? cell : cell + tones[i]] : near ? inks[near] : 0;
		}, name);
	}

	// ---------- The photographer ----------
	// Zigzagoon, seen from the front (or, with `back`, from behind). 0, 0 is the middle of the head.
	function head({ look = [0, 0], lid = 0, joy = 0, brow = 0, mouth = 0, ears = [0, 0], turn = 0, cap = 1, back = 0, sad = 0 }) {
		const near = turn * 9;  // What stands out of the face moves further than the face when it turns
		const wide = (side) => 1 - side * turn * 0.16;
		both((side, n) => moved(side * (back ? 39 : 34) - near * 0.5, -26, () => {
			shape(mirror(side, [[-15, 8], [-11, -12], [-5, -24], [-4, -39], [2, -31], [8, -46], [11, -27], [17, -31], [15, -10], [16, 8]]), M.fur, { fur: 9 });
			if (!back) shape(mirror(side, [[-7, 6], [-4, -11], [1, -22], [3, -17], [7, -30], [9, -13], [9, 6]]), M.mask, soft(0.1, 7));
		}, 1, 1 - abs(ears[n]) * 0.25, side * (back ? 0.42 : 0.22) + ears[n]));
		tufts([[0, 0, 50, 41, 'fur', 13, 0.17]], -0.42, PI + 0.42, { fur: 10 });
		if (back) [[-16, 2], [8, 10], [22, -4], [-4, -10]].forEach(([x, y]) => shape([[x - 8, y - 6], [x + 8, y - 6], [x + 5, y + 3], [x + 2, y], [x - 1, y + 7], [x - 4, y]], M.fur, soft(-0.35)));
		else face();
		if (cap) moved(back ? 4 : -4 + near * 0.3, -36, () => flatCap(back), 1, 1, back ? 0.12 : -0.12);
		function face() {
			both((side) => shape(mirror(side, [[14, 14], [30, 4], [42, 2], [58, -2], [50, 9], [59, 13], [48, 19], [52, 28], [40, 28], [38, 38], [26, 33], [16, 38]], near * 0.4), M.cream, soft(side * 0.1, 8)));
			both((side) => moved(near * 0.8, 0, () => {  // The mask, and a light spot over each eye that tells the mood
				shape(mirror(side, [[-3, 9], [-3, -12], [8, -16], [22, -21], [38, -17], [51, -7], [57, 5], [46, 3], [47, 10], [36, 10], [22, 15], [8, 14]], 0, wide(side)), M.mask, soft(0, 8));
				const spot = mirror(side, [[-9, 3], [-6, -3], [0, -6], [3, -3], [9, -4], [8, 1], [11, 3], [2, 4]]);
				moved(side * 20 * wide(side), -23 - brow * 4, () => shape(spot, M.cream, soft(0.2)), wide(side), 1, side * (brow * -0.16 - sad * 0.55));
			}));
			both((side) => moved(side * 20 * wide(side) + near, -2, () => {
				if (joy || lid) return void limb([[-10, 4, 1.4], [-5, -3, 2.1], [0, -5, 2.4], [5, -3, 2.1], [10, 4, 1.4]].map(([x, y, thick]) => [x, joy ? y : -1 - y * 0.8, joy ? thick : thick * 1.3]), M.cream, soft(1));
				const [x, y] = [look[0] * 4.4, look[1] * 4 + 0.6];
				[[0, 0, 12, 13.5, 'white', { lift: 0.9 }], [x, y, 8.6, 10.2, 'iris', soft(-0.1)], [x, y + 5.4, 5.6, 3.4, 'iris', soft(0.7)], [x, y - 0.6, 5.6, 7, 'nose', flat(-1)],
					[x + 3, y - 4.6, 3, 3.3, 'white', flat(2)], [x - 3.4, y + 4, 1.4, 1.6, 'white', flat(2)]].forEach(([dx, dy, across, tall, ink, options]) => oval(dx, dy, across, tall, M[ink], options));
			}, 1 - side * turn * 0.12, 1));
			moved(near * 1.7, 0, () => {
				const open = { grin: 19, gasp: 10 }[mouth];
				if (open) shape([[-open, 21], [0, 25], [open, 21], [open * 0.86, 33], [open * 0.4, 41], [-open * 0.4, 41], [-open * 0.86, 33]], M.nose, { plain: 1, lift: -1 });
				if (open) oval(0, 38, open * 0.55, 5, M.pink, soft(0.2));
				shape([[-9, -12], [9, -12], [13, 2], [24, 11], [26, 19], [21, 27], [10, 30], [3, 26.5], [0, 25], [-3, 26.5], [-10, 30], [-21, 27], [-26, 19], [-24, 11], [-13, 2]], M.cream, soft(0.12));
				shape([[-5, -14], [5, -14], [8, 1], [-8, 1]], M.fur, soft(0.4, 7)); limb([[0, 13, 0.8], [0, 24, 0.8]], M.mask, flat(-1));
				if (mouth === 'blow') oval(0, 27, 5.5, 5, M.nose, { plain: 1, lift: -1 });
				else both((side) => limb(mouth === 'sad' ? [[0, 24, 0.9], [side * 7, 24.5, 0.9], [side * 13, 29, 0.9]] : [[0, 24, 0.8], [side * 6, 28.5, 0.9], [side * 13, 28, 0.9], [side * 18, 23, 0.8]], M.mask, flat(-1)));
				both((side) => [[15, 17], [19, 21], [13, 22]].forEach(([x, y]) => oval(x * side, y, 0.9, 0.9, M.mask, flat())));
				shape([[-11, 3], [-7, -1], [7, -1], [11, 3], [10, 8], [4, 13], [-4, 13], [-10, 8]], M.nose, { lift: -0.35 }); oval(3.5, 2.6, 4, 1.5, M.nose, flat(2));
			});
		}
	}
	function flatCap(back) {  // 0, 0 is where it sits on the head. From behind it has a band around the head instead of its peak.
		if (back) shape([[-33, 2], [0, 6], [33, 2], [34, 9], [19, 15], [0, 17], [-19, 15], [-34, 9]], M.cap, { lift: -0.1 });
		shape([[-33, 6], [-39, -4], [-37, -15], [-25, -25], [-6, -30], [16, -28], [32, -20], [38, -8], [34, 5], ...(back ? [[19, 10], [0, 12], [-19, 10]] : [[18, 0], [0, -2], [-18, 1]])], M.cap);
		[-22, -6, 11, 25].forEach((x) => limb([[x * 0.35, -28, 0.6], [x * 0.8, -18, 0.6], [x, -3 + abs(x) * 0.1, 0.6]], M.cap, flat(-1)));
		if (!back) shape([[-33, 7], [-22, -2], [0, -6], [22, -3], [34, 5], [38, 13], [22, 8], [0, 6], [-22, 9], [-37, 15]], M.cap, { lift: 0.25 }); oval(-2, -30, 4, 2.6, M.cap, { lift: 0.3 });
	}
	const paw = (x, y, turn = 0, pads = 0, size = 1) => moved(x, y, () => {  // A paw at the end of an arm. With `pads` it is pressed against the glass.
		[-9.5, 0, 9.5].forEach((toe) => limb([[toe, -6, 5.2], [toe * 1.25, -14 + abs(toe) * 0.3, 5]], M.cream, { lift: 0.05 })); oval(0, 0, 15, 12, M.cream, soft());
		if (pads) shape([[-8, 3], [-6, -3], [0, -5], [6, -3], [8, 3], [4, 7], [0, 5.5], [-4, 7]], M.pink, soft(0.1));
		[-11.5, 0, 11.5].forEach((toe) => {
			if (pads) oval(toe, -12 + abs(toe) * 0.25, 3, 3.6, M.pink, soft(0.2));
			else shape([[toe - 2.4, -16 + abs(toe) * 0.3], [toe + 2.4, -16 + abs(toe) * 0.3], [toe * 1.1, -23 + abs(toe) * 0.3]], M.white, { lift: 0.8 });
		});
	}, size, size, turn);
	function front({ left = [-26, 96, 3], right = [26, 96, 3], pads = 0, tail = 0, nod = 0, legs = 1, ...face }) {  // Sitting up. The arms end where the paws are.
		const { back } = face;
		const brush = () => moved(58, 104, () => tufts([[28, -34, 30, 40, 'fur', 15, 0.3], [24, -24, 25, 32, 'cream', 13, 0.34], [19, -14, 20, 24, 'fur', 11, 0.36], [14, -5, 15, 16, 'cream', 9, 0.36]], -2.85, 1.8), 1, 1, tail);
		if (!back) brush(); if (legs) both((side) => oval(side * 34, 134, 17, 9, M.cream));
		const coat = [[0, 92, 56, 48, 'fur', 22, 0.2], [0, 82, 49, 43, 'cream', 19, 0.22], [0, 72, 42, 38, 'fur', 17, 0.24], [0, 60, back ? 35 : 31, 35, 'cream', 13, 0.26], [0, 50, 28, 29, 'fur', 11, 0.28]];
		tufts(back ? coat : coat.slice(0, 4), -0.65, PI + 0.65); if (back) brush();
		const arms = () => both((side) => {
			const [x, y, turn] = side < 0 ? left : right;
			limb([[side * 40, 62, 12], [(side * 46 + x) / 2 + side * 12, (66 + y) / 2 + (y > 60 ? 0 : 8), 11], [x, y, 9.5]], M.cream, { fur: 8 });
			tufts([[side * 41, 62, 16, 15, 'fur', 7, 0.35]], side > 0 ? -0.6 : 0.8, side > 0 ? 2.3 : 3.8); paw(x, y, turn, side > 0 && pads);
		});
		if (back) arms();
		moved(0, nod, () => {
			if (!back) {
				shape([[-34, 37], [34, 37], [30, 51], [13, 57], [0, 58], [-13, 57], [-30, 51]], M.scarf); shape([[-3, 51], [-18, 67], [-13, 78], [0, 61]], M.scarf, { lift: -0.2 });
				shape([[3, 51], [14, 71], [23, 66], [8, 51]], M.scarf, { lift: 0.1 }); oval(1, 54, 7.5, 6, M.scarf, { lift: 0.25 });
			}
			head(face); if (back) shape([[-40, 33], [0, 42], [40, 33], [36, 46], [8, 52], [0, 66], [-8, 52], [-36, 46]], M.scarf);
		});
		if (!back) arms();
	}
	const runner = ({ stride = 0, pitch = 0, tail = 0, ...face }) => moved(0, 0, () => {  // Running to the right on all fours. `stride` goes from 0 to 1 for one bound.
		const leg = (x, y, late, far) => {
			const reach = sin((stride + late) * 2 * PI); const [ink, foot] = [far ? M.fur : M.cream, [x + reach * 27, y + 31 - abs(reach) * 9]];
			limb([[x, y, 13], [x + reach * 10 - 3, y + 16, 9], [...foot, 6.5]], ink, { lift: far ? -0.5 : 0, fur: 8 }); oval(foot[0] + 4, foot[1] + 2, 9, 6, ink, { lift: far ? -0.4 : 0.1 });
			if (!far) [5, 10].forEach((claw) => oval(foot[0] + claw, foot[1] + 4, 2.4, 2, M.white, { lift: 0.6 }));
		};
		moved(-50, -6, () => tufts([[-34, -24, 27, 24, 'cream', 11, 0.42], [-26, -18, 25, 22, 'fur', 11, 0.42], [-17, -11, 21, 19, 'cream', 11, 0.42], [-8, -4, 17, 16, 'fur', 11, 0.42]], PI * 0.62, PI * 1.85, { lift: 0.05 }), 1, 1, tail);
		leg(-30, 8, 0.58, 1); leg(30, 10, 0.06, 1);
		tufts([[-34, 0, 30, 28, 'fur', 11, 0.3], [-18, -2, 31, 30, 'cream', 11, 0.3], [-1, -3, 31, 31, 'fur', 11, 0.3], [15, -3, 30, 30, 'cream', 11, 0.3], [30, -4, 27, 28, 'fur', 11, 0.3]], PI * 0.42, PI * 1.68, { lift: 0.05 });
		leg(-32, 10, 0.5); leg(28, 12, 0);
		moved(54, -20, () => {
			shape([[-34, 26], [22, 30], [18, 46], [-14, 64], [-38, 48]], M.scarf); limb([[-30, 40, 6], [-48, 46 - tail * 12, 6], [-66, 42 + tail * 16, 3]], M.scarf); head({ turn: 1, ...face });
		}, 0.66, 0.66, -pitch * 0.6);
	}, 1, 1, pitch);

	// Belly across the stool, seen a little from the side. 0, 0 is the middle of the seat: the head and
	// the front paws hang down on the left, the hind legs kick on the right, and the tail stands up.
	function flop({ kick = 0, tail = 0, dangle = 0, ...face }) {
		const leg = (points, ink, turn, options = {}, pads = 0) => { limb(points, ink, { fur: 8, ...options }); const [x, y, thick] = points.at(-1); paw(x, y, turn, pads, thick / 11); };
		leg([[-52, -14, 11], [-64, 14, 10], [-66 - dangle * 5, 40, 9]], M.cream, PI + 0.12, { lift: -0.3 });
		leg([[48, -26, 14], [74, -42 - kick * 8, 11], [92, -62 - kick * 14, 9]], M.fur, 0.75, { lift: -0.35 }, 1);
		moved(44, -34, () => tufts([[4, -96, 13, 17, 'cream', 11, 0.42], [4, -80, 18, 18, 'fur', 13, 0.38], [3, -62, 21, 19, 'cream', 13, 0.36], [1, -44, 21, 18, 'fur', 13, 0.34], [0, -26, 18, 17, 'cream', 11, 0.32], [0, -10, 16, 15, 'fur', 11, 0.3]], -PI * 1.12, PI * 0.12), 1, 1, tail);
		tufts([[42, -24, 33, 29, 'fur', 13, 0.24], [24, -28, 33, 29, 'cream', 13, 0.22], [4, -29, 32, 28, 'fur', 13, 0.22], [-15, -28, 31, 28, 'cream', 13, 0.22], [-33, -24, 30, 27, 'fur', 13, 0.22]], -PI * 0.7, PI * 0.42, { lift: 0.05 });
		leg([[52, -14, 15], [82, -14 - kick * 10, 12], [106, -26 - kick * 20, 10]], M.cream, 1.05, {}, 1); leg([[-34, -8, 12], [-42, 18, 11], [-40 + dangle * 6, 46, 10]], M.cream, PI - 0.1);
		moved(-60, -38, () => { shape([[-6, 34], [40, 26], [44, 44], [20, 56], [-4, 50]], M.scarf); head({ cap: 0, ...face }); }, 0.88, 0.88, -0.1);
	}

	// ---------- The other guests ----------
	// With the sprites hidden, animals of eight kinds come instead, each with an outline of its own.
	// 0, 0 is between their feet. After the colors comes how high each is, and where a hat sits.
	const KIN = [['giraffe', 'straw brass', 146, 128], ['rabbit', 'white pink sky', 136, 90], ['elephant', 'cap navy sky', 102, 100], ['bird', 'scarf party brass sky', 110, 88], ['bear', 'velvet rust wood', 106, 102], ['cat', 'felt rust party', 108, 88], ['frog', 'leaf scarf', 82, 81], ['sheep', 'white pink straw', 102, 98]];
	function kin([kind, coats], seed, hat) {
		const names = coats.split(' '); const ink = M[names[floor(seed * 31) % names.length]]; const pale = kind === 'cat' && ink === M.felt ? M.white : M.cream;
		const eyes = (y, wide, size = 4.6) => both((side) => { oval(side * wide, y, size, size * 1.25, M.nose, flat(-1)); oval(side * wide + 1.6, y - 2, 1.7, 1.9, M.white, flat(2)); });
		const body = (wide, high, belly = 1) => { both((side) => oval(side * wide * 0.55, -5, 11, 6, ink)); oval(0, -high, wide, high * 0.94, ink); if (belly) oval(0, -high * 0.86, wide * 0.62, high * 0.7, pale, soft(0.1)); };
		const arms = (x, y) => both((side) => limb([[side * x, y, 7], [side * (x + 7), y + 14, 7], [side * (x - 4), y + 25, 6]], ink));
		const smile = (y, wide, gray = M.nose) => limb([[-wide, y, 0.9], [-wide * 0.4, y + 3.4, 1], [wide * 0.4, y + 3.4, 1], [wide, y, 0.9]], gray, flat(-1));
		({
			rabbit() {
				both((side) => { limb([[side * 9, -84, 7], [side * 13, -108, 8.5], [side * (seed > 0.5 && side > 0 ? 30 : 16), -130, 4]], ink); limb([[side * 10, -88, 3], [side * 13, -108, 4], [side * 14, -118, 2]], M.pink, soft(0.1)); });
				body(24, 26); arms(18, -46); oval(0, -70, 28, 23, ink); eyes(-72, 13); both((side) => oval(side * 9, -61, 9, 7, M.white, soft(0.4))); oval(0, -66, 3.6, 2.6, M.pink); shape([[-4, -57], [4, -57], [4, -50], [-4, -50]], M.white, { lift: 0.6 });
			},
			elephant() {
				both((side) => { oval(side * 38, -72, 22, 28, ink); oval(side * 38, -70, 14, 19, M.pink, soft(-0.1)); }); body(32, 28, 0); arms(26, -46); oval(0, -74, 29, 27, ink); eyes(-80, 15);
				both((side) => limb([[side * 12, -62, 3.6], [side * 17, -52, 2.6]], M.white, { lift: 0.5 })); limb([[0, -70, 10], [1, -50, 9], [8, -34, 8], [22, -32, 7], [28, -42, 6]], ink); [-58, -48, -39].forEach((y) => limb([[-6, y, 0.8], [6, y + 1, 0.8]], ink, flat(-1)));
			},
			bird() {
				both((side) => limb([[side * 10, -6, 2.5], [side * 14, -1, 3]], M.brass)); both((side) => limb([[side * 22, -56, 9], [side * 36, -38, 9], [side * 38, -20, 5]], ink)); oval(0, -44, 30, 42, ink); oval(0, -32, 20, 26, pale, soft(0.1));
				[[-9, -98], [0, -106], [9, -99]].forEach(([x, y]) => limb([[x * 0.4, -80, 4], [x, y, 2.5]], ink)); both((side) => oval(side * 13, -66, 10, 11, M.white, { lift: 0.5 })); eyes(-66, 11, 5); shape([[-10, -58], [0, -63], [10, -58], [0, -43]], M.brass, { lift: 0.3 });
			},
			bear() {
				both((side) => { oval(side * 22, -92, 12, 12, ink); oval(side * 22, -91, 6, 6, pale, soft(-0.1)); }); body(33, 30); arms(28, -50); oval(0, -72, 33, 28, ink); eyes(-76, 15); oval(0, -62, 16, 12, pale, { lift: 0.2 }); oval(0, -68, 6, 4, M.nose); smile(-60, 7);
			},
			giraffe() {
				body(24, 26, 0); arms(20, -44); limb([[0, -40, 13], [2, -80, 11], [4, -112, 11]], ink); both((side) => { limb([[4 + side * 7, -124, 2.4], [4 + side * 9, -140, 3.6]], M.mask); limb([[4 + side * 14, -122, 4], [4 + side * 30, -126, 5]], ink); });
				[[-5, -92, 5], [7, -80, 5], [-3, -66, 6], [8, -56, 5], [-10, -36, 7], [9, -30, 8], [-4, -18, 6]].forEach(([x, y, wide]) => oval(x, y, wide, wide * 0.8, M.wood, soft(0.2))); oval(4, -114, 19, 16, ink); oval(4, -103, 15, 10, pale, { lift: 0.2 });
				moved(4, 0, () => { eyes(-116, 11); smile(-102, 7); });
			},
			cat() {
				limb([[16, -8, 6], [40, -14, 6], [44, -38, 6], [36, -54, 5]], ink); both((side) => { shape(mirror(side, [[6, -80], [28, -106], [31, -70]]), ink); shape(mirror(side, [[14, -82], [26, -97], [27, -78]]), M.pink, soft()); });
				body(22, 25); arms(17, -44); oval(0, -66, 32, 23, ink); eyes(-68, 15); oval(0, -58, 12, 7, pale, soft(0.2)); oval(0, -62, 3.4, 2.4, M.pink); both((side) => [0, 5].forEach((y) => limb([[side * 17, -58 + y, 0.8], [side * 38, -62 + y * 2, 0.8]], pale, flat(1))));
			},
			frog() {
				if (hat) oval(0, -64, 18, 12, ink, { lift: -0.5 });  // A hat lies on its eyes, and no air shows between them.
				both((side) => { limb([[side * 26, -18, 11], [side * 42, -10, 9], [side * 44, -3, 6]], ink); oval(side * 21, -66, 13, 13, ink); oval(side * 21, -67, 8.5, 9, M.white, { lift: 0.5 }); }); oval(0, -26, 34, 26, ink); oval(0, -48, 40, 20, ink); oval(0, -20, 24, 17, pale, soft(0.1)); eyes(-66, 21, 4.6);
				limb([[-30, -48, 1], [-15, -39, 1.2], [15, -39, 1.2], [30, -48, 1]], M.nose, flat(-1)); both((side) => limb([[side * 24, -26, 5], [side * 18, -8, 5], [side * 14, -3, 5]], ink));
			},
			sheep() {
				both((side) => limb([[side * 12, -14, 6], [side * 13, -2, 6]], M.mask)); [[-20, -30], [20, -30], [-14, -48], [14, -48], [0, -22], [0, -42]].forEach(([x, y]) => oval(x, y, 20, 18, ink)); both((side) => limb([[side * 18, -76, 7], [side * 34, -82, 7], [side * 40, -66, 6], [side * 31, -57, 4]], M.brass));
				oval(0, -64, 20, 22, M.mask); [[-12, -84], [12, -84], [0, -90]].forEach(([x, y]) => oval(x, y, 11, 10, ink)); both((side) => { oval(side * 9, -67, 5.5, 6, M.white, { lift: 0.6 }); oval(side * 9 + 1, -66, 2.6, 3.4, M.nose, flat(-1)); }); oval(0, -52, 4, 2.6, M.pink);
			},
		})[kind]();
	}

	// ---------- The studio ----------
	function build(wide, high, mode, run) {  // A part of the room. `run` gets a function that paints: at a place, a material and how bright it is, from 0 to 5. The photograph has more contrast than the room.
		const own = new Uint8Array(wide * high);
		run((x, y, ink, level) => { if (x >= 0 && y >= 0 && x < wide && y < high) own[y * wide + x] = R[ink] + clamp(floor(mode === 2 ? level + dither(x, y) : 2 + (level - 2) * 0.72 + dither(x, y) * 0.5 + 0.25), 0, STEPS - 1); });
		return print(wide, high, (i) => inks.room[mode][own[i]]);
	}
	const paintWall = (mode) => build(W, H + place.lift, mode, (dot) => {  // Iron and glass over green panels, floor boards and a blue carpet
		const { eaves, last } = place;
		each(0, 0, W, eaves, (x, y) => {
			const [bar, cross] = [(x + (eaves - y) * 0.45 + 12) % 46, (y + 200 - round(eaves * 0.42)) % round(eaves * 0.55)];
			if (bar < 2 || cross < 1) dot(x, y, 'iron', bar < 1 ? 3.2 : 1.6);
			else dot(x, y, 'pane', 0.6 + x / W * 2.2 + (abs(bar - 12 - (cross > 9 ? 6 : 0)) < 2 ? 0.7 : 0));
		});
		each(0, eaves, W, last + 6, (x, y) => {
			const [across, down] = [(x + 9) % 42, (y - eaves) % 76];
			const edge = across < 4 || down < 5 ? 0.7 : across === 4 || down === 5 ? -1.3 : across === 41 || down === 75 ? 1.6 : across === 8 || down === 9 ? 0.6 : 0;
			dot(x, y, 'wall', 2.1 + (x / W - 0.5) * 1.6 - (y - eaves) / H * 1.8 + edge);
		});
		each(0, eaves - 1, W, eaves + 5, (x, y) => dot(x, y, 'iron', [4.6, 3, 2, 2, 1, 0][y - eaves + 1] + (y === eaves + 1 && x % 14 === 5 ? 2 : 0)));
		each(0, last + 5, W, H + place.lift, (x, y) => {  // The boards of the floor run towards us.
			const across = (x - W / 2) / (y - last + 40) * 46; const rug = place.rug + (y - last) * 0.5 - abs(x + 0.5 - W / 2);
			if (rug > 0) dot(x, y, 'rug', rug < 2 ? 1 : rug < 5 ? 4.8 : 2.8 + chance(x * 3 + y * 11) * 0.5);
			else dot(x, y, 'wood', (across / 17 + 100) % 1 < 0.06 ? 0.4 : 2.6 + chance(floor(across / 17)) * 0.8 - (y - last) / 60);
		});
	});

	// The canvas that rolls down: a lake in the mountains, painted by somebody who had never seen a
	// swan. Its neck has a kink, and its wings are a little too high.
	const SWAN = ['..www.........', '.wwowb........', '.ww...........', '..ww......ww..', '...ww...wwwww.', '..ww..wwwwwwww', '.ww..wwwwwwww.', '.wwwwwwwwwww..', '..wwwwwwwwd...', '....ddddd.....'];
	const paintScenery = (mode) => build(place.cloth.wide, place.cloth.tall, mode, (dot) => {
		const { wide, tall } = place.cloth; const shore = place.first - 58 - place.cloth.top;
		const ridge = (x, seed, rough) => [31, 17, 7].reduce((sum, long, n) => sum + wave(x / long / 2.4 + chance(seed + n) * 9) * rough / (n + 1), 0);
		each(0, 0, wide, tall, (x, y) => {
			const brush = (chance(floor(x / 11 + y * 0.31) + floor(y / 3) * 13) - 0.5) * 0.7; const [far, near] = [shore - 9 - ridge(x, 1, 17), shore - 1 - ridge(x + 60, 5, 6)];
			const cloud = [[0.16, 12, 26, 5], [0.45, 7, 34, 4], [0.74, 15, 30, 6], [0.9, 6, 20, 4]].some(([at, high, long, thick]) => hypot((x - at * wide) / long, (y - high) / (y > high ? thick * 0.5 : thick)) < 0.8 + wave(x / 9) * 0.3);
			const snow = y - far < 9 - (shore - far) * 0.02 + wave(x / 5) * 4 && shore - far > 24;
			if (x < 2 || x > wide - 3 || y > tall - 3) dot(x, y, 'sky', 4.4);
			else if (y >= shore) dot(x, y, 'lake', (shore * 2.2 - y * 1.2 > far ? 1.7 : 3.4) - (y - shore) / tall * 2 + brush + (chance(floor(x / 9 + y * 3.7) + y * 31) > 0.9 ? 1.4 : 0));
			else if (y >= near) dot(x, y, 'wall', 2.4 - (y - near) / 6 + brush);
			else if (y >= far) dot(x, y, 'hill', (snow ? 4.2 : 2) + (ridge(x + 2, 1, 17) < ridge(x - 2, 1, 17) ? 0.6 : -0.9) + brush * 0.6);
			else dot(x, y, 'sky', cloud ? 4.6 + brush : 1 + y / shore * 2.6 + brush);
		});
		SWAN.forEach((row, y) => [...row].forEach((key, x) => { if (key !== '.') dot(round(wide * 0.3) + x, shore + 1 + y, key === 'b' ? 'flags' : 'hill', { w: 5, o: 0, b: 4, d: 3.2 }[key]); }));
	});

	// One step of the stand: boards to stand on, their edge, and planks down to the next step. A
	// carpet runs up the middle. Behind the words of the rows the stand lies in a soft shadow.
	const calm = (x, y, words = place.words) => words.reduce((most, { left, top, right, bottom }) => max(most, clamp(1.5 - max(left - x, x - right, (top - y) * 1.7, (y - bottom) * 1.7, 0) / (place.narrow ? 5 : 14))), 0);
	const paintTier = (mode, tier, quiet) => build(W, place.step + 8, mode, (dot) => each(0, 0, W, place.step + 8, (x, y) => {
		const [plank, long] = [(x + tier * 19) % 34, (x + tier * 53 + (y < 3 ? 31 : 0)) % 97]; const rug = place.rug - (place.tiers - 1 - tier) * 2 - abs(x + 0.5 - W / 2);
		const light = (x / W - 0.5) * 0.8 - (place.tiers - 1 - tier) / place.tiers * 1.5 + (quiet ? calm(x, y + place.first + tier * place.step - 4) * (mode ? 2.2 : -2.6) : 0);
		if (rug > 0) dot(x, y, 'rug', (y < 6 ? 3.4 : y < 9 ? [4.6, 2.8, 0][y - 6] : 2 - max(0, 14 - y) * 0.2) + light + (rug < 2 ? -1 : rug < 5 ? 1.4 : 0));
		else if (y < 6) dot(x, y, 'wood', long < 1 || y === 2 ? 1.8 + light : 3.9 + light + (chance(floor(x / 9) + y * 17 + tier) - 0.5) * 0.7);
		else if (y < 9) dot(x, y, 'wood', [5 + light, 3.4 + light, 0][y - 6]);
		else dot(x, y, 'wood', plank < 1 ? 0.2 : (plank === 1 ? 2.3 : 1.6) + light - max(0, 14 - y) * 0.22 + (chance(floor(x / 34 + tier * 0.56) + tier * 7) - 0.5) * 0.8 - ((plank === 5 || plank === 29) && y === 15 ? 1.4 : 0));
	}));

	// ---------- Things ----------
	let things = {};
	function thing(key, wide, high, x, y, run, scale = 1, across = 1, palette = inks.figure) {  // Draws something once and keeps it. 0, 0 is at x, y of its picture.
		return things[key] ||= { x, y, picture: sketch(wide, high, () => moved(x, y, run, scale * across, scale), palette) };
	}
	const put = (to, { picture, x, y }, left, top) => to.drawImage(picture, round(left - x), round(top - y));
	function stool() {  // 0, 0 is the middle of the seat, and its feet are at 64.
		const leg = (side, one, two, thick, lift) => { limb([[side * one, 6, thick], [side * (one + two) / 2, 34, thick * 0.8], [side * two, 62, thick]], M.wood, { lift }); oval(side * two, 62, thick + 1, 3.5, M.wood, { lift }); };
		both((side) => leg(side, 20, 27, 3.6, -0.2)); limb([[-23, 44, 2.6], [23, 44, 2.6]], M.wood); both((side) => leg(side, 9, 11, 3.8, 0.2)); limb([[-24, 28, 2.4], [24, 28, 2.4]], M.wood, { lift: 0.2 });
		shape([[-31, 6], [31, 6], [29, 15], [-29, 15]], M.wood, { lift: 0.3 }); shape([[-29, -6], [-18, -10], [18, -10], [29, -6], [35, 1], [30, 9], [-30, 9], [-35, 1]], M.velvet);
		[-24, -16, -8, 0, 8, 16, 24].forEach((x) => oval(x, 8, 1.4, 1.4, M.brass, flat(1)));
	}
	const palm = () => thing('palm', 130, 130, 44, 118, () => {
		// Each leaf: its direction, how long it is, how far it hangs, and its light
		[[-2.3, 58, 22, -0.4], [-0.8, 62, 24, -0.4], [-1.75, 66, 8, -0.3], [-1.25, 70, 12, -0.2], [-2.7, 50, 40, -0.1], [-0.42, 62, 42, 0], [-1.95, 56, 22, 0.1], [-1.05, 56, 26, 0.15], [-0.12, 46, 40, 0.1]].forEach(([angle, long, droop, lift]) => {
			const spine = Array.from({ length: 9 }, (_, n) => [cos(angle) * long * n / 8, -34 + sin(angle) * long * n / 8 + droop * (n / 8) ** 2.2, sin((n + 0.6) / 9 * PI) * 9]);
			const edge = (side) => spine.flatMap(([x, y, thick]) => [[x, y + side * thick * 0.35], [x + cos(angle) * 5, y + side * thick]]);
			shape([...edge(-1), ...edge(1).reverse()], M.leaf, { lift, fur: 6 }); limb(spine.map(([x, y]) => [x, y, 0.6]), M.leaf, flat(1));
		});
		shape([[-17, -34], [17, -34], [15, -18], [11, 2], [-11, 2], [-15, -18]], M.brass); shape([[-20, -39], [20, -39], [20, -33], [-20, -33]], M.brass, { lift: 0.2 }); limb([[-14, -20, 0.7], [14, -20, 0.7]], M.brass, flat(-1));
	}, 1, 1, inks.dim);
	const curtain = () => thing('curtain', 40, H + place.lift + 9, 40, 0, () => {
		const [tie, end] = [H * 0.6, H + place.lift + 9];
		[[-22, -9, -0.15], [-13, -5, 0.05], [-5, 0, -0.25]].forEach(([hem, held, lift]) => {
			shape([[hem - 4, -9], [hem + 7, -9], [hem + 6, tie * 0.6], [held + 3, tie], [hem + 8, end], [hem - 5, end], [held - 4, tie], [hem - 5, tie * 0.6]], M.velvet, { lift });
		});
		shape([[-15, tie - 4], [2, tie - 7], [2, tie], [-14, tie + 3]], M.brass); oval(-13, tie + 12, 3, 5.5, M.brass);
	}, 1, 1, inks.dim);
	// Chalk: three by five for each sign. `dot` gets the places, and the length comes back, or 0 when a sign is not known.
	const CHALK = { 0: 31599, 1: 11415, 2: 29671, 3: 29647, 4: 23497, 5: 31183, 6: 31215, 7: 29257, 8: 31727, 9: 31695, '-': 448, E: 31143, '#': 24445, '.': 1 };
	function chalk(text, dot = () => {}) {
		if ([...text].some((sign) => !CHALK[sign])) return 0;
		return [...text].reduce((left, sign) => { for (let bit = 0; bit < 15; bit += 1) if (CHALK[sign] >> (14 - bit) & 1) dot(left + (sign === '.' ? 0 : bit % 3), floor(bit / 3)); return left + (sign === '.' ? 2 : 4); }, 0) - 1;
	}
	const board = (text, size = 2) => thing(`board ${text}${size}`, 110, 50, 55, 25, () => {  // The slate, with a cross, or a tick when the name is too long
		const long = text === 'x' ? 0 : chalk(text) * size; const [wide, high] = [long && long < 76 ? long / 2 + size * 2.5 : 27, size * 4.5]; const slab = (x, y, ink, options) => shape([[-x, -y], [x, -y], [x, y], [-x, y]], ink, options);
		slab(wide + 3, high + 3, M.wood, { lift: 0.2 }); slab(wide, high, M.slate, { plain: 1 });
		if (text === 'x') return void both((side) => limb([[-7 * side, -6, 1.7], [7 * side, 6, 1.7]], M.cross, soft(0.4)));
		if (text === 'gem') return void [[[-11, -2], [-6, -7], [6, -7], [11, -2], [0, 8], [-11, -2]], [[-10, -2], [10, -2]], [[-4, -2], [0, 7], [4, -2]]].forEach((line, n) => limb(line.map((point) => [...point, n ? 0.5 : 0.9]), M.chalk, flat(1)));
		const dot = (x, y) => shape([[x, y], [x + size, y], [x + size, y + size], [x, y + size]], M.chalk, flat(1));
		if (!long || long >= 76) limb([[-8, 0, 1.6], [-2, 6, 1.6], [9, -7, 1.6]], M.chalk, flat(1)); else chalk(text, (x, y) => dot(round(-long / 2) + x * size, y * size - round(size * 2.5)));
	});
	const HAT = {
		top: () => { shape([[-6, -16], [6, -16], [5, -2], [-5, -2]], M.felt, { lift: 0.3 }); shape([[-5, -5], [5, -5], [5, -2], [-5, -2]], M.velvet, soft(0.3)); oval(0, -1, 9, 2.2, M.felt, { lift: 0.4 }); },
		bowler: () => { oval(0, -5, 7, 6.5, M.felt, { lift: 0.3 }); oval(0, -1, 10, 2, M.felt, { lift: 0.5 }); },
		straw: () => { oval(0, -5, 7, 5, M.straw); shape([[-7, -4], [7, -4], [7, -1], [-7, -1]], M.scarf, soft()); oval(0, 0, 12, 2.6, M.straw, { lift: 0.2 }); },
		party: () => { shape([[0, -18], [7, 0], [-7, 0]], M.party); limb([[-3, -8, 0.8], [4, -5, 0.8]], M.chalk, flat(1)); oval(0, -18, 2.4, 2.4, M.chalk); },
		sailor: () => { oval(0, -6, 8.5, 4, M.white, { lift: 0.2 }); shape([[-7, -5], [7, -5], [7, 0], [4, 1], [-4, 1], [-7, 0]], M.navy, { lift: 0.2 }); limb([[-6, -1, 1], [-10, 4, 1]], M.navy); },
	};
	function hat(kind, side, mode, low) {  // It looks where its owner looks, and becomes quiet with him.
		const key = `hat ${[kind, side, mode, low]}`; if (things[key]) return things[key]; const own = thing(key, 30, 30, 15, 23, HAT[kind], 1, -side); hushed(own.picture, mode, low); return own;
	}
	function hushed(picture, mode, low) { const to = picture.getContext('2d'); to.globalCompositeOperation = 'source-atop'; fill(to, css(mode === 1 ? 'type-steel 40 white' : 'type-dark 26 type-ghost 30 black', [0, 0.34, 0.66][low]), 0, 0, picture.width, picture.height); }

	// ---------- The page ----------
	const page = document.querySelector('.app-container'); const box = document.getElementById('update-dialogue'); const stage = Object.assign(canvas(1, 1), { className: 'studio', ariaHidden: 'true' });
	const changes = document.getElementById('recent-changes'); const listed = () => changes.getClientRects().length > 0;  // They step aside while he works, see the styles.
	const pen = stage.getContext('2d'); const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches; const pictures = new Map();  // The guests' sprites
	const renew = () => { layout(); draw(); }; const resized = new ResizeObserver(() => { if (phase) renew(); });
	const restyled = new MutationObserver(renew);  // Another theme, or the sprites are hidden
	let [size, W, H] = [2, 0, 0];  // One pixel of the picture in pixels of the page, and the window in those
	let inks, place, rooms, rows, guests, photo, latest;
	let [phase, version, where, keys] = ['', '', 'stable', false];  // `where`: the section. `keys`: somebody uses the keyboard, so what has the focus stays in view
	let [timer, ticks, target, since] = [0, 0, 0, 0];  // `since` counts how long the room has been there.
	let shown = 0;  // The percent that the room has reached. It follows the real one smoothly.
	let began = null;  // When the ending began, while it runs
	let actor = null;  // What the photographer is doing: { act, at }
	let rested = '';  // How the last install ended, for as long as the room stays behind the page
	let jobs = [];  // Pictures to paint ahead, a few with every tick, so that no frame has to wait for them
	function mixColors(light) {
		const style = getComputedStyle(document.body); const probe = canvas(1, 1).getContext('2d', { willReadFrequently: true }); const known = {};
		const named = (name) => { probe.fillStyle = style.getPropertyValue(`--${name}`).trim() || name; probe.fillRect(0, 0, 1, 1); return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3); };
		const between = (one, two, part) => one.map((value, n) => value + (two[n] - value) * part);
		const color = (spec) => {
			const [first, ...rest] = spec.trim().split(' ').map((part) => (part > 0 ? Number(part) : known[part] ||= named(part))); return rest.reduce((mixed, other, n) => (n % 2 ? between(other, mixed, rest[n - 1] / 100) : mixed), first);
		};
		const solid = ([r, g, b], alpha = 1) => (round(alpha * 255) << 24 | round(b) << 16 | round(g) << 8 | round(r)) >>> 0;
		const [night, warm, dark, tan, pale] = ['type-ghost 26 black', 'type-ground 14 white', 'type-ground 12 type-dark 36 black', 'type-ground 26 type-dark 84 white', 'type-ground 14 white'].map(color);
		const room = [0, 1, 2].map((mode) => [0, ...Object.values(ROOM).flatMap((specs) => { const [low, high] = specs[mode].split('>').map(color); return Array.from({ length: STEPS }, (_, n) => solid(between(low, high, n / (STEPS - 1)))); })]);
		const figure = [[0, 0, 0], ...Object.values(FIGURE).map(color).flatMap((plain) => [between(plain, night, 0.8), between(plain, night, 0.36), plain, between(plain, warm, 0.32), between(plain, warm, 0.62)])];
		const palette = (tint) => figure.map((tone, n) => (n ? solid(tint(tone)) : 0));
		// `brown` is for whom the photograph shows best: the whole way from dark brown to cream. `dim` is for what stands before the light.
		const brown = palette(([r, g, b]) => { const bright = clamp((r * 0.3 + g * 0.59 + b * 0.11) / 118 - 0.16, 0, 2); return bright < 1 ? between(dark, tan, bright) : between(tan, pale, bright - 1); });
		inks = { light, color, room, brown, figure: palette((tone) => tone), dim: palette((tone) => (light ? tone : between(tone, night, 0.45))), low: [0, 1, 2, 3, 4].map((step) => palette((tone) => between(tone, color('bg-dark'), step * (light ? 0.13 : 0.12)))), css: {}, veil: (spec, alpha) => solid(color(spec), alpha) };
	}
	const css = (spec, alpha = 1) => inks.css[spec + alpha] ||= `#${[...inks.color(spec), alpha * 255].map((part) => round(part).toString(16).padStart(2, '0')).join('')}`;
	const fill = (to, color, ...rect) => { to.fillStyle = color; to.fillRect(...rect); };
	const meets = (one, list, more = 0) => list.some((two) => one.left - more < two.right && one.right + more > two.left && one.top - more < two.bottom && one.bottom + more > two.top);
	function layout() {
		const { width, height } = page.getBoundingClientRect();
		if (!width) return;
		size = max(2, ceil(width / 640)); [W, H] = [ceil(width / size), ceil(height / size)];
		const all = (query) => [...page.querySelectorAll(query)].filter((element) => element.getClientRects().length); const range = document.createRange();
		const at = (element, down = 0) => { const { left, top, right, bottom } = element.getBoundingClientRect(); return { left: floor(left / size), top: floor(top / size - down), right: ceil(right / size), bottom: ceil(bottom / size - down) }; };
		const text = (element) => { range.selectNodeContents(element); return at(range); };
		const light = document.documentElement.dataset.theme === 'light'; const hidden = document.body.classList.contains('ankimon-sprites-hidden'); const narrow = W < 300;
		const away = (Number.parseFloat(page.style.getPropertyValue('--studio-drop')) || 0) / size; const frame = at(box, away);
		const words = [...all('.group:not(.hidden, #recent-changes) :is(.px-heading, .px-name, #git-info)').map(text), ...all('.group:not(.hidden, #recent-changes) :is(.px-stepper, .px-switch, .px-button, .row-value)').map((element) => ({ ...at(element), left: text(element).left }))];
		const shape = JSON.stringify([width, height, light, hidden, listed(), frame.bottom, words, version]); const changed = place?.shape !== shape;
		if (!changed) return;
		const landing = (height - 10) / size - frame.bottom + frame.top; const margin = narrow ? 6 : W < 500 ? 9 : 12; const [left, right] = [words.filter((word) => word.left < W / 2), words.filter((word) => word.left >= W / 2)];
		const eaves = at(page.querySelector('.section-tabs:not(.hidden)')).bottom + 4; const step = narrow ? 22 : H < 320 ? 24 : 27; const last = H - 8;
		const tiers = clamp(floor((last - eaves - 74) / step) + 1, 1, 8);  // As many steps as fit under the words, and no more than there are guests for
		const scale = narrow ? 0.54 : W < 500 ? 0.62 : 0.68; const [middle, seat] = [W / 2, last + 6 - 64 * scale]; const aside = narrow ? 4 : 12; const chalky = W < 500 ? 2 : 3;
		// The room that the photographer needs in the picture: for his body, and above it for his cap and his tail. The slate has its own.
		const free = [{ left: middle - 112 * scale - aside, top: seat - 62 * scale - aside, right: middle + 118 * scale + aside, bottom: H }, { left: middle - 106 * scale - aside, top: seat - 176 * scale, right: middle + 76 * scale + aside, bottom: seat }];
		const half = (chalk(version) * chalky || 44) / 2 + 12; const slate = { half, chalky, x: round(narrow ? W - 7 - half : min(W * 0.31, free[0].left - half - 4)), y: narrow ? last - 10 : last - 46 - round(chalky * 4.5) };
		if (where !== 'stable' && !narrow) slate.x = min(slate.x, ...left.filter((word) => word.bottom > slate.y - 18).map((word) => word.left - half - 1));  // Longer names and lower rows than at home
		place = {
			shape, narrow, tiers, step, last, eaves, hidden, words, free, slate, scale, seat, list: listed() && at(changes).top < H - 6 ? at(changes) : null, first: last - (tiers - 1) * step, rug: 58 * scale, lift: max(0, round(last + 11 - landing + margin)),
			bottom: frame.bottom, right: frame.right, drop: max(0, round((landing - frame.top) * size)), foot: max(frame.bottom, ...words.map((word) => word.bottom)),
			between: [max(0, ...left.map((word) => word.right)), min(W, ...right.map((word) => word.left))],  // From the names of the rows to their controls
			solid: [frame, ...words, ...all('.side, .pair-arrow, #github-link').map((element) => at(element)), ...all('.nav-trigger, .px-nav, .px-tab, #section-title, #section-select').map(text)],
			cloth: { left: round(W * 0.145), wide: round(W * 0.71), top: eaves + 4, tall: last - eaves - 40 }, photo: { left: margin, top: margin, wide: W - 2 * margin, tall: round(landing) - 2 * margin },
		};
		mixColors(light); Object.assign(stage, { width: W, height: H }); Object.assign(stage.style, { width: `${W * size}px`, height: `${H * size}px` });
		[photo, rooms, rows, things] = [null, {}, [], {}]; invite(); const mode = light ? 1 : 0; const tier = [...Array(tiers).keys()];
		jobs = [...['wall', 'cloth', 'light', ...tier].map((part) => () => room(mode, part, 1)), ...tier.map((part) => () => room(mode, part)), ...['wall', 'cloth', 'light', ...tier].map((part) => () => room(2, part)), () => guests.forEach((guest) => portrait(guest, 2))];
	}
	// The parts of the room are painted when they are first needed. `quiet` is for as long as there are words in front of it.
	const room = (mode, part, quiet = 0) => rooms[[mode, part, part >= 0 && quiet]] ||= part === 'wall' ? paintWall(mode) : part === 'cloth' ? paintScenery(mode) : part === 'light' ? paintLight(mode) : part === 'empty' ? paintEmpty(mode) : part === 'evening' ? paintEvening() : paintTier(mode, part, quiet);
	function work(limit) { const start = performance.now(); while (jobs.length && performance.now() - start < limit) jobs.shift()(); }

	// ---------- The guests ----------
	const list = (text) => text.split(' ').map((entry) => { const [id, spot] = entry.split(':'); const [left, top, right, bottom] = spot.split(',').map(Number); return { id: Number(id), spot: [left, top], wide: right - left, high: bottom - top }; });
	const [tall, small, uninvited] = [TALL, SMALL, '92:16,21,81,76'].map(list);
	const outline = ({ x, foot, wide, high }) => ({ left: x - wide / 2, top: foot - high, right: x + wide / 2, bottom: foot });
	const bulk = ({ id }) => 0.4 + chance(id) * 0.07;  // The size of an animal
	function invite() {
		const { tiers, last, first, step, free, slate, solid, narrow, between: [from, until] } = place; const { hidden } = place;
		const dressed = (some, first, many) => some.map((guest, n) => { const kin = first + n * 3 % many; return { ...guest, kin, ...(hidden && { wide: 44, high: round(KIN[kin][2] * bulk(guest)) }) }; });
		const [big, little, pair] = [dressed(tall, 0, 5), dressed(small.slice(2), 1, 7), dressed(small.slice(0, 2), 4, 4)]; const seats = [];
		const taken = narrow ? free : [...free, { left: slate.x - slate.half - 4, right: slate.x + slate.half + 4, top: slate.y - 18, bottom: last }];
		const holders = narrow ? [] : pair.map((guest, n) => ({ ...guest, x: slate.x + (n ? 1 : -1) * 17, foot: last, tier: tiers - 1, pair: slate.x, at: 43, seed: 0.5 }));
		const spots = (left, right, odd) => { const many = max(right - left > 20 ? 1 : 0, round((right - left) / (W < 500 ? 40 : 44))) - odd; return Array.from({ length: max(0, many) }, (_, n) => left + (n + 0.5 + odd / 2) / (many + odd) * (right - left)); };
		for (let tier = tiers - 1; tier >= 0; tier -= 1) {  // From the front row up. The seats fill what the photographer leaves of each row.
			const foot = first + tier * step; const cuts = taken.filter(({ top, bottom }) => foot > top + 2 && foot - 40 < bottom).sort((one, two) => one.left - two.left); let edge = 0;
			[...cuts, { left: W, right: W }].forEach(({ left, right }) => { spots(edge, left, !cuts.length && tier % 2 ? 1 : 0).forEach((x) => seats.push({ tier, foot, x: round(x + (chance(x + tier * 17) - 0.5) * 4) })); edge = max(edge, right); });
		}
		seats.forEach((seat, n) => Object.assign(seat, { seed: chance(n * 1.7 + 3) }, ((seat.tier < tiers * 0.6 && n % 3 === 1 && big.length) || !little.length ? big : little).shift()));
		guests = seats.filter(({ id }) => id); guests.forEach((guest) => { guest.late = meets(outline(guest), solid, 3); });
		// Only a dozen come while it installs, from the middle outward, so nobody has to climb over anybody. All the others come for the picture.
		const early = guests.filter(({ late }) => !late).sort((one, two) => abs(one.x - W / 2) - abs(two.x - W / 2) + (one.seed - two.seed) * W * 0.3); early.splice(12).forEach((guest) => { guest.late = true; });
		early.forEach((guest, n) => { guest.at = (n + 0.6) * 99 / early.length; }); guests = [...guests.filter(({ late }) => late), ...early, ...holders];
		guests.forEach((guest) => {
			const { x, foot, tier } = guest; const side = x < W / 2 ? -1 : 1; const way = abs((side < 0 ? -34 : W + 34) - (guest.pair || x)); const path = outline({ ...guest, x, foot }); path[side < 0 ? 'left' : 'right'] = side < 0 ? 0 : W;
			// Whoever would pass behind words climbs up from behind the stand instead.
			Object.assign(guest, { side, way, hops: clamp(ceil(way / 30), 1, 4), walked: guest.late ? 9 : 0, sat: guest.late ? 99 : 0, climbs: guest.late || guest.pair || tier < tiers - 3 && way > 150 || meets({ ...path, top: path.top - 12 }, solid, 2) });
			if (guest.id === 831 && !guest.late) Object.assign(guest, { at: 74, side: 1, rolls: true, climbs: false }); if (phase && !guest.late && (guest.at <= shown || phase === 'done')) [guest.walked, guest.sat] = [guest.hops, 99];
		});
		[...guests, ...uninvited].forEach(({ id }) => {
			if (pictures.has(id) || place.hidden) return;
			const image = new Image(); pictures.set(id, image);
			image.onload = image.onerror = () => { image.over = true; if (phase && !timer && [...pictures.values()].every(({ over }) => over)) renew(); }; image.src = `../../user_files/sprites/front_default/${id}.png`;
		});
	}
	function portrait(guest, mode, low = 0) {  // The picture of a guest, looking to the middle, in the light of its row. Without a sprite it is an animal. `low`: how quiet it has become in its seat
		guest.pictures ||= []; const key = mode * 3 + low; const image = pictures.get(guest.id); const drawn = place.hidden || (image?.over && !image.naturalWidth); if (guest.pictures[key] || (!drawn && !image?.over)) return guest.pictures[key];
		const { id, spot: [left, top], wide, high, seed, side, tier, kin: kind = 1 } = guest; const scale = bulk(guest);
		const own = drawn && thing(`kin ${id}`, 64, 80, 32, 76, () => kin(KIN[kind], seed, HATS[id]), scale, -side).picture; const picture = own ? canvas(64, 80) : canvas(wide, high); const to = picture.getContext('2d');
		if (own) to.drawImage(own, 0, 0); else { if (side < 0) to.setTransform(-1, 0, 0, 1, wide, 0); to.drawImage(image, left, top, wide, high, 0, 0, wide, high); to.clearRect(0, 0, wide, HATS[id]?.[3] || 0); }
		to.globalCompositeOperation = 'source-atop'; const deep = [0.4, 0.4, 0][mode] * ((place.tiers - 1 - tier) / place.tiers) ** 1.3;
		fill(to, css(mode === 1 ? 'type-grass 20 type-steel 60 white' : 'type-grass 20 black', deep), 0, 0, picture.width, picture.height); hushed(picture, mode, low);
		return guest.pictures[key] = Object.assign(picture, { foot: own ? 77 : high, up: own ? round(KIN[kind][3] * scale) : 0 });
	}
	const HOP = [0, 6, 10, 10, 7, 0, 0];
	function climb(spot, part, high) {  // Up from behind the stand, over its edge, and down on the board
		if (part <= 0) return null;
		return { ...spot, y: spot.foot + round(part < 0.75 ? (high + 6) * (1 - smooth(part / 0.75)) - 6 : -6 * (1 - part) / 0.25), behind: part < 0.75, moves: part < 1 };
	}
	function now(guest, time) {  // Where a guest is: x, its height, its row, and how it stands. `time` is that of the ending, or 0.
		const { x, foot, tier, hops, walked, sat, side, seed, way, late, high, pair } = guest; const spot = { x, y: foot, foot, tier, squash: 0, low: sat > 14 ? 2 : sat > 7 ? 1 : 0 };
		if (late ? !time : !walked && shown < guest.at) return null;
		if (late) { const part = within(time, 300 + seed * 420, 680 + seed * 520); if (part < 1) return climb(spot, part, high); }  // The words have gone, and up they all come.
		if (walked < hops) {
			if (guest.climbs) return climb(spot, walked / hops, pair ? 84 : high);
			if (guest.rolls) { const left = x + (1 - walked / hops) * (W + 40 - x); return { ...spot, x: left, y: place.last + 3, roll: floor(-left / 9) }; }
			const part = walked % 1; const up = (HOP[floor(part * 6)] + (HOP[floor(part * 6) + 1] - HOP[floor(part * 6)]) * (part * 6 % 1)) * (pair ? 0.9 : 0.8 + seed * 0.3 + way / hops / 80);
			return { ...spot, x: x + side * way * (1 - walked / hops), y: foot - round(up), squash: walked > 0.5 && part < 0.15 ? 2 : 0, moves: true };
		}
		// The landing shakes the stand, most of all next to the stool.
		const far = hypot(x - W / 2, foot - place.last); const part = within(time, LAND + far * 0.4, LAND + far * 0.4 + 330); const bounce = part * (1 - part) * 4 * (2 + 14 * 0.98 ** far);
		return { ...spot, y: foot - round(bounce), moves: bounce > 0, bounce };
	}
	function stand(to, guest, mode, spot) {
		const { x, y, foot, squash, low, roll = null, behind, bounce = 0 } = spot; const picture = portrait(guest, mode, mode < 2 ? low : 0); if (!picture) return;
		const { width, height } = picture; const [left, top] = [round(x - width / 2), y - picture.foot]; const half = round(min(width, 44) * 0.32);
		if (!behind) { fill(to, css('black', 0.34), round(x) - half, foot, half * 2, 1); fill(to, css('black', 0.34), round(x) - half + 3, foot + 1, half * 2 - 6, 1); }
		if (roll !== null) {
			to.save(); to.translate(round(x), y - round(height / 2)); to.rotate(roll % 4 * PI / 2); to.drawImage(picture, -round(width / 2), -round(height / 2)); to.restore();
		} else to.drawImage(picture, left, top + squash, width, height - squash);
		if (guest.id === 25 && guest.pair) put(to, board(version, place.slate.chalky), x - 17, y - foot + place.slate.y);  // It lies on both their heads.
		const loose = mode < 2 ? bounce : 0;  // A hat jumps higher than its owner, but not in the photograph
		dress(to, guest, picture, x + (x - W / 2) * 0.004 * loose, y + squash - loose * 1.6, mode, mode < 2 ? low : 0);
	}
	function dress(to, { id, side }, { foot, up }, x, y, mode, low) {  // The hat of whoever has one
		if (!HATS[id]) return;
		const [kind, across, down] = HATS[id]; put(to, hat(kind, side, mode, low), x + (up ? 0 : across * side), y - (up || foot - down));
	}

	// ---------- The room and everybody in it ----------
	function scene(to, mode, lift, time) {
		const { left, wide, top, tall: long } = place.cloth; const quiet = time ? 0 : 1; to.save(); to.translate(0, -lift); to.drawImage(room(mode, 'wall'), 0, 0);
		// It rolls down behind everything, a little too far, and settles.
		const down = min(long, round(long * settling(within(shown, 9, 22)) * 0.96));
		if (down > 2) {
			to.drawImage(room(mode, 'cloth'), 0, long - down, wide, down, left, top, wide, down); fill(to, css('black', 0.3), left + 3, top + down, wide, 9);
			['type-dark 50 black', 'type-ground 34 type-dark', 'type-ground 60 white', 'type-ground 40 type-dark', 'type-dark 80 black', 'type-dark 40 black'].forEach((color, n) => fill(to, css(mode ? color : `${color} 62 black`), left - 3, top + down + n, wide + 6, 1));
		}
		bunting(to, mode, lift, within(shown, 58, 66));
		if (mode === 2) {  // Somebody who was not there when the picture was taken
			const ghost = portrait({ ...uninvited[0], tier: place.tiers - 1, side: 1, seed: 0.3 }, mode); to.globalAlpha = 0.8; if (ghost && !place.hidden) to.drawImage(ghost, round(W * 0.42), place.first - 90); to.globalAlpha = 1;
		}
		const spots = Array.from({ length: place.tiers }, () => []); guests.forEach((guest) => { const spot = now(guest, time); if (spot) spots[spot.tier].push([guest, spot]); });
		spots.forEach((row, tier) => {
			const y = place.first + tier * place.step - 4; const high = 84; row.forEach(([guest, spot]) => { if (spot.behind) stand(to, guest, mode, spot); });
			const ready = row.filter(([guest, spot]) => !spot.behind && !guest.rolls); const paint = (own) => { own.drawImage(room(mode, tier, quiet), 0, y); ready.forEach(([guest, spot]) => stand(own, guest, mode, spot)); };
			if (ready.some(([, spot]) => spot.moves) || mode === 2) paint(to);
			else {  // A row that sits still is painted once.
				const key = [quiet, ...ready.map(([guest, { low }]) => `${guest.id} ${low}${guest.pictures?.[mode * 3 + low] ? '+' : ''}`)].join();
				if (rows[tier]?.key !== key) { const picture = rows[tier]?.picture || canvas(W, place.step + 8 + high); const own = picture.getContext('2d'); own.setTransform(1, 0, 0, 1, 0, 0); own.clearRect(0, 0, W, picture.height); own.translate(0, high - y); paint(own); rows[tier] = { key, picture }; }
				to.drawImage(rows[tier].picture, 0, y - high);
			}
			// In the photograph the rows get paler and softer the further back they are.
			if (mode === 2) [[0.32, 0.4], [0.7, 0.24]].forEach(([part, alpha]) => { if (tier === max(0, round(place.tiers * part) - 1)) fill(to, css('white 92 black', alpha), 0, 0, W, H + lift); });
		});
		guests.forEach((guest) => { if (guest.rolls && guest.walked) stand(to, guest, mode, now(guest, time)); });
		if (place.narrow && time > 700) put(to, board(version, place.slate.chalky), place.slate.x, place.slate.y + 40 * (1 - settling(within(time, 700, 900))));
		to.restore();
	}
	function bunting(to, mode, lift, part) {
		const flags = ['type-fire', 'type-ice', 'type-ground', 'type-grass', 'type-psychic'].map((color) => css(mode ? `${color} 60 white` : `${color} 40 bg-dark`));
		// The first does not hang behind the words of the sidebar.
		if (part) [[mode < 2 && !lift ? 0.21 : -0.02, 0.36, 10], [0.33, 0.7, 15], [0.66, 1.02, 10]].forEach(([from, until, sag], line) => {
			const [start, long] = [round(W * from), round(W * (until - from))];
			for (let n = 0; n < long; n += 1) {
				const y = place.eaves + 12 + round(sag * 4 * n / long * (1 - n / long) - (1 - settling(part)) * 40); const flag = 10 - abs(n % 13 - 6) * 2;
				if (y < place.eaves + 3) continue;
				fill(to, css('type-dark 60 black'), start + n, y, 1, 1); if (flag > 0) fill(to, flags[(floor(n / 13) + line * 2) % 5], start + n, y + 1, 1, flag);
			}
		});
	}

	// The sun comes in through the roof in three beams. The large one falls on the stool, and outside of
	// them the room lies in its own shade.
	function inBeam(x, y, beams = 3) {
		const { eaves, last, scale } = place; const open = 0.4 + 0.6 * (y - eaves) / (last - eaves); let most = -1; if (y < eaves + 4) return most;
		for (const [at, wide] of [[0.5, 150 * scale], [-0.04, W * 0.07], [1.02, W * 0.08]].slice(0, beams)) most = max(most, 1 - abs(x - W * at - (last - y) * 0.52) / (wide * open));
		return most;
	}
	function paintLight(mode) {
		const deep = new Float32Array(W * (H + place.lift)); const { veil } = inks; for (let i = 0; i < deep.length; i += 1) { const [x, y] = [i % W, floor(i / W)]; deep[i] = inBeam(x, y) + (dither(x, y) - 0.5) * 0.12; }
		const [shade, half, edge, core] = mode === 1 ? [veil('type-steel 50 white', 0.42), veil('type-steel 50 white', 0.26), veil('white', 0.12), veil('white', 0.24)]
			: [veil('type-ghost 12 black', 0.46), veil('type-ghost 12 black', 0.28), veil('type-ground 60 white', 0.12), veil('type-ground 50 white', 0.24)];
		return { shade: print(W, H + place.lift, (i) => (deep[i] > 0 ? 0 : deep[i] > -0.25 ? half : shade)), beam: print(W, H + place.lift, (i) => (deep[i] > 0.4 ? core : deep[i] > 0 ? edge : 0)) };
	}
	function shine(to, mode, sun, lift) {
		const { shade, beam } = room(mode, 'light'); to.globalAlpha = 1 - 0.55 * sun; to.drawImage(shade, 0, -lift); to.globalAlpha = 0.2 + 0.8 * sun; to.drawImage(beam, 0, -lift); to.globalAlpha = 1;
	}
	// ---------- What the photographer does ----------
	const draft = (to, wide, high, x, y, run, scale, across = 1, turn = 0, palette = inks.figure) => {
		const [left, top, broad, tall] = [round(x - wide / 2), round(y - high * 0.6), round(wide), round(high)]; to.drawImage(sketch(broad, tall, () => moved(x - left, y - top, run, scale * across, scale, turn), palette, 'draft'), left, top);
	};
	function lens() {  // Close to the lens he fills the space between the words and beside the stool. In a narrow window he only looks in over the edge.
		const [from, until] = place.between; const scale = place.narrow ? 0.42 : clamp((H - place.bottom - 9) / 170, 0.34, 1.2);
		const x = place.narrow ? (from + until) / 2 : min(until - 62 * scale, from + (until - from) * 0.65);
		return { x, y: place.narrow ? H - 20 : max(place.bottom + 9 + 88 * scale, H - 84 * scale), scale, broad: clamp((min(until - x, x - from) - 7) / scale, 40, 112) };  // `broad`: how far his breath reaches, so that it stays clear of the words
	}
	const places = () => [1, -1].map((side) => W / 2 + side * 62 * place.scale).filter((x) => !meets({ left: x - 62 * place.scale, right: x + 62 * place.scale, top: place.last - 150 * place.scale, bottom: H }, place.words)); const spot = (n) => { const all = places(); return all.length ? all[n % all.length] : W / 2 + 62 * place.scale; };
	const enter = (act) => { actor = { turn: 0, x: W / 2, ...actor, act, at: 0 }; };
	function direct() {  // Each act runs to its end, and the next one depends on how far the install is.
		const { act } = actor; const hurry = shown > 25 && target > 90 ? 1.5 : 1; const late = shown > 85;
		if (act === 'wipe') actor.at = max(actor.at + STEP, min(actor.at + 3, shown * 6));  // The glass is clean at 12 percent.
		else actor.at += STEP * hurry;
		const { at } = actor; if (act === 'wipe' && at > 72) enter(place.narrow || late ? 'count' : 'in'); else if (act === 'in' && at > 17) enter('lead');
		else if (act === 'lead') {
			if (late || at > 72) enter(late ? 'out' : 'pat');
		} else if (act === 'pat' && (at > 40 || late)) enter(late ? 'out' : places().length > 1 ? 'trot' : 'lead');
		else if (act === 'trot' && at > 26) { actor.turn += 1; enter(late ? 'out' : 'lead'); } else if (act === 'out' && at > 13) enter('count');
	}
	const STROKES = [-34, -2, 31];  // How high the paw wipes, three times
	const swipe = (rub, n, wide = 88) => { const part = smooth(clamp(rub - n)); return (n % 2 ? -1 : 1) * (part * 2 - 1) * wide; };  // How far a wipe has come: from side to side, and then back
	function closeup(to, time, tint = inks.figure) {  // Large, right in front of the lens
		const { x, y, scale, broad } = lens(); const { act, at } = actor; const rise = 1 - settling(clamp(at / 9)); let [sunk, pose, misty] = [max(rise, rise * 0.1), {}, null];  // How far he is below the window, and what he looks like
		if (act === 'wipe') {
			const [breath, rub, gone] = [within(at, 11, 21), within(at, 25, 55) * 3, within(at, 55, 64)]; const stroke = min(2, floor(rub)); const across = clamp(swipe(rub, stroke), -74, 74);
			if (at < 11) pose = { look: [at < 8 ? 0 : -0.3, 0.1], brow: 0.3 + within(at, 8, 11), nod: -4 * within(at, 7, 11) };
			else if (at < 22) pose = { mouth: 'blow', brow: 1, nod: 3, look: [0, 0.2], ears: [-0.1, 0.1] };
			else if (at < 55) pose = { right: rub ? [across, STROKES[stroke] + 10 * cos(across / 58), across * 0.005] : [54, -20, 0.2], pads: 1, look: [clamp(across / 60, -0.9, 0.9), STROKES[stroke] * 0.015], turn: across * 0.003, brow: -0.3 };
			else pose = at < 66 ? { joy: 1, mouth: 'grin', brow: 1 } : { turn: -1, look: [-1, 0.2] };
			if (breath && gone < 1) misty = [breath, rub, gone]; if (at > 66) sunk = smooth(clamp((at - 66) / 6)) * 1.1;
		} else {
			// He counts them all, stops, and slowly understands.
			const [sweep, loop] = [-cos(at / 38 * 3 * PI), at > 150 ? 62 + (at - 150) % 130 : at]; const aside = smooth(clamp((loop - 49) / 9));
			if (at < 38) pose = { look: [sweep, -0.2], turn: sweep * 0.5, right: [54 + sweep * 10, 44 - abs(sin(at / 5 * PI)) * 6, 0.3], brow: 0.4 };
			else if (loop < 48) pose = { brow: 1, mouth: 'grin', joy: loop > 41 ? 1 : 0 };
			else if (loop < 78) pose = { turn: -aside, look: [-aside, 0.3], ears: [-0.25, 0.1], brow: loop > 64 ? 1 : 0, mouth: loop > 64 ? 'blow' : 0 };
			else pose = { brow: 1, ears: [0.12, -0.12], lid: loop % 34 < 3 ? 1 : 0 };
			if (rested === 'failed') pose = { look: [0, 0.5], brow: 0.4, sad: 1, mouth: 'sad', ears: [-0.7, 0.7], nod: 4, right: [24, 80, 0], left: [-24, 80, 0] };
		}
		if (time) {  // The idea, a press on the glass, and off he goes.
			const [pressed, off] = [sin(within(time, 60, 260) * PI), time > 250 ? -1 : 0];
			pose = { turn: off, look: [off, 0], mouth: 'grin', brow: 1.4, ears: [0.12, -0.12], nod: -5 * sin(within(time, 0, 180) * PI), right: pressed > 0.1 ? [34 - pressed * 14, 40 - pressed * 26, 0.1] : [40, 60, 0.2], pads: 1 }; sunk = smooth(within(time, 270, 390)) * 1.1;
		}
		if (sunk > 1) return;
		const low = !place.narrow || act === 'wipe' ? 0 : rested === 'failed' ? -9 : 30 * (1 - within(time, 0, 140)); const down = sunk * 190 * scale + low;
		draft(to, 280 * scale, 230 * scale, x, y + down, () => front({ legs: 0, tail: rested ? 0 : sin(ticks / 9) * 0.06, ...pose }), scale, 1, 0, tint); if (misty) fog(to, x, y, scale, broad, ...misty);
		if (rested !== 'failed') return;
		const high = min(y + 74 * scale, H - 16 - low) + down; put(to, board('x'), x, high); both((side) => draft(to, 24, 24, x + side * 20, high - 7, () => paw(0, 0, side * -0.2), 0.55, 1, 0, tint));
	}
	function fog(to, x, y, scale, broad, breath, rub, gone) {  // His breath on the glass lies over him and over the stand, in blocks of four. The paw wipes clear strips through it.
		const grown = 1.04 * smooth(breath) * (1 - gone * 0.9); const colors = [css('white 88 type-ice', 0.34), css('white 88 type-ice', 0.62)];
		for (let top = floor((y - 104 * scale) / 4) * 4; top < H; top += 4) for (let left = floor((x - 122 * scale) / 4) * 4, start = left, was = -1; left < x + 126 * scale; left += 4) {
			const [dx, dy] = [(left + 2 - x) / scale, (top + 2 - y) / scale]; const far = hypot(dx / broad, (dy - 2) / 92) + (wave(dx / 58 + dy / 74) - 0.5) * 0.07;
			const clear = STROKES.some((high, n) => (n % 2 ? -1 : 1) * dx < (n % 2 ? -1 : 1) * swipe(rub, n, broad * 1.15) && rub > n && abs(dy - high - 10 * cos(dx / 58)) < 17 + wave(dx / 31 + n) * 2 + gone * 22);
			const kind = far > grown || clear ? -1 : far > grown - 0.1 ? 0 : 1; const last = left + 4 >= x + 126 * scale;
			if (kind !== was || last) { if (was >= 0) fill(to, colors[was], start, top, left - start, 4); [start, was] = [left, kind]; }
		}
	}
	// Down on the floor he is smaller. A Zigzagoon cannot run straight.
	const runs = (to, x, y, pose, scale, across, turn) => draft(to, 270 * scale, 170 * scale, x, y, () => runner({ look: [0.7, 0], ...pose }), scale, across, turn);
	function dash(to, part, corners, [from, until], lift, start, foot) {
		const spots = corners.length - 1; const leg = min(spots - 1, floor(part * spots)); const [along, deep, stride] = [part * spots - leg, 1 - (1 - part) ** 1.5, part * spots * 1.5]; const [one, two] = [corners[leg], corners[leg + 1]];
		const scale = from + (until - from) * deep; const y = start + (foot - start) * deep - lift; actor.x = one + (two - one) * (1 - (1 - along) ** 1.6); if (along < 0.3 && leg) puff(to, one, y, along / 0.3, scale);
		runs(to, actor.x, y - 42 * scale - abs(sin(stride * PI)) * 13 * scale, { stride, pitch: sin(stride * 2 * PI) * 0.15, tail: sin(stride * 2 * PI + 1) * 0.3, mouth: 'grin', ears: [-0.6, -0.4] }, scale, two < one ? -1 : 1);
	}
	function landed(to, time, lift, palette = inks.figure, scale = place.scale, x = W / 2, seat = place.seat, up = 72) {  // On his belly on the stool, which gives way under him. The cap comes later.
		const [flight, y] = [within(time, LAND, LAND + 330), seat - lift]; const squash = time < LAND ? 0 : 0.24 * (1 - smooth(within(time, LAND + 170, LAND + 270))) - 0.05 * sin(within(time, LAND + 230, FREEZE) * PI); const sunk = squash * 40 * scale;
		draft(to, 110 * scale, 150 * scale, x, y + 64 * scale, () => moved(0, -64 * (1 - squash * 0.6), stool, 1 + squash * 0.25, 1 - squash * 0.6), scale, 1, 0, palette); if (time < LAND) return;
		draft(to, 290 * scale, 290 * scale, x, y + sunk, () => moved(0, -5, () => flop({ mouth: 'grin', ears: [-0.5, 0.5], look: [0, -0.1], brow: 1.3, kick: squash * 4 + 0.1, tail: -squash * 1.1, dangle: squash * 4 }), 1 + squash * 0.5, 1 - squash), scale, 1, 0, palette);
		draft(to, 100 * scale, 100 * scale, x - (62 + 8 * flight) * scale, y - (84 + up * sin(flight * PI * 0.55)) * scale, flatCap, scale * 0.88, 1, -0.2 - flight * 0.5, palette);
	}
	function onTheFloor(to, lift, time) {
		const { act, at } = actor; const near = lens(); const { scale, last } = place; const floorAt = last + 7;
		// In a narrow window there is no room for the stool until the words have gone. Then it slides in.
		if (time < 1180 || !time) landed(to, 0, lift, inks.figure, scale, W / 2 + (place.narrow ? 1 - settling(within(time, 420, 760)) : 0) * W * 0.7);
		if (time >= LAND) landed(to, time, lift);
		else if (time > 1180) {  // The leap
			landed(to, 0, lift); const part = within(time, 1180, LAND); actor.x = W * 0.7 + (W / 2 + 14 - W * 0.7) * part; const long = scale * (0.86 + part * 0.14);
			runs(to, actor.x, floorAt - 42 * long - lift - sin(part * PI * 0.62) * 66 * scale, { stride: 0.27, tail: -0.5, look: [0.7, 0.3], mouth: 'gasp', ears: [-0.7, -0.5], brow: 1 }, long, -1, -0.5 + part * 0.7);
		} else if (time > 640) dash(to, within(time, 640, 1180) ** 0.9, [-60, W * 0.8, W * 0.7], [scale * 0.8, scale * 0.86], lift, floorAt, floorAt);
		else if (time) return;
		else if (act === 'in') dash(to, min(1, at / 17), [near.x, W * 0.7, spot(0)], [min(1.1, near.scale), scale * 0.7], 0, H + 60, floorAt);
		else if (act === 'out') {
			const part = min(1, at / 13); const long = scale * 0.7 + part * 0.5; runs(to, actor.x + (near.x - actor.x) * part, floorAt - 42 * long + part * part * 150, { stride: at / 7, pitch: sin(at) * 0.1, ears: [-0.5, -0.3] }, long, near.x < actor.x ? -1 : 1);
		} else if (act === 'trot') {
			const [one, two] = [spot(actor.turn), spot(actor.turn + 1)]; actor.x = one + (two - one) * smooth(clamp(at / 26)); runs(to, actor.x, floorAt - 42 * scale * 0.72 - abs(sin(at / 7 * PI)) * 4, { stride: at / 14, look: [0.3, -0.6], tail: sin(at / 3) * 0.12 }, scale * 0.72, two < one ? -1 : 1);
		} else if (act === 'lead' || act === 'pat') {
			// Upright in the light, with his back to us: a little to the left, please. Then he pats the empty stool. This one is his.
			const beat = floor(at / 18) % 2 ? 1 : -1; const lean = beat * (2 * smooth(clamp(at % 18 / 8)) - 1); actor.x = spot(actor.turn); const side = actor.x > W / 2 ? 1 : -1; const pat = 6 * abs(sin(at / 5 * PI)) * (at < 32 ? 1 : 0);
			const pose = act === 'pat' ? { [side > 0 ? 'left' : 'right']: [side * -72, 40 - pat, side * -1], [side > 0 ? 'right' : 'left']: [side * 26, 92, side * 0.2], joy: at > 8 ? 1 : 0, mouth: 'grin', look: [-side, 0.3], turn: -side * 0.5, tail: sin(at / 3) * 0.12 }
				: { back: 1, left: [-86, 8 + lean * 24, -0.6 + lean * 0.3], right: [86, 8 - lean * 24, 0.6 + lean * 0.3], tail: 0.1 + lean * 0.1 };
			const long = scale * 0.68; draft(to, 300 * long, 390 * long, actor.x + lean * 2, floorAt - 142 * long, () => front(pose), long, 1, act === 'lead' ? lean * 0.05 : 0);
		}
	}
	function puff(to, x, y, part, scale) {
		[[-14, 0, 6], [-4, -5, 7], [7, -1, 5], [15, 2, 4]].forEach(([dx, dy, wide]) => {
			const reach = round(wide * scale * 1.4 * (1 - part * 0.6)); const [left, top] = [round(x + dx * scale * (1 + part)), round(y + dy * scale - part * 9)]; for (let row = -reach; row < reach; row += 1) { const half = round(sqrt(reach * reach - row * row)); fill(to, css(inks.light ? 'type-ground 40 type-dark' : 'type-ground 30 white', 0.55), left - half, top + row, half * 2, 1); }
		});
	}

	// ---------- The photograph ----------
	// All colors become browns, without a look at the pixels: gray, more contrast, then tinted from both ends.
	function tinted(to, wide, high, deep) {
		[['saturation', 'black'], ['overlay'], ['multiply', 'type-ground 26 white'], ['screen', 'type-dark 34 black'], ['color', 'type-ground 26 type-dark', 0.7]].forEach(([how, color, alpha]) => {
			to.globalCompositeOperation = how; if (color) fill(to, css(color, alpha), 0, 0, wide, high); else to.drawImage(to.canvas, 0, 0);
		});
		to.globalCompositeOperation = 'source-over'; const dark = [0, 0.24, 0.46, 0.66].map((alpha) => inks.veil('type-dark 26 black', alpha));
		to.drawImage(print(wide, high, (i) => { const [x, y] = [(i % wide + 0.5) / wide - 0.5, (floor(i / wide) + 0.5) / high - 0.5]; return dark[clamp(floor((hypot(x * 1.5, y * 1.5) - 0.62) * deep + dither(i % wide, floor(i / wide)) * 0.35), 0, 3)]; }), 0, 0);  // Dark corners
	}
	function develop() {
		if (photo?.full) return;
		const full = canvas(W, H); const to = full.getContext('2d'); const kept = shown; shown = 100; scene(to, 2, place.lift, FREEZE); shine(to, 2, 1, place.lift); shown = kept; const { left, top, wide, tall } = place.photo;
		const print = canvas(wide, tall); const own = print.getContext('2d'); own.drawImage(full, -left, -top); tinted(own, wide, tall, 7);
		own.translate(-left, -top); landed(own, FREEZE, place.lift, inks.brown); to.clearRect(0, 0, W, H); to.drawImage(print, left, top);
		const card = canvas(W, H); const all = card.getContext('2d'); all.drawImage(full, 0, 0); mount(all, 1); photo = { ...photo, full, card };
	}
	function mount(to, part) {  // Cream card with a cut edge. `part` is how far it has come in from the sides.
		const { left, top, wide, tall } = place.photo; const out = round((1 - part) * (H - top - tall)); const [l, t, r, b] = [max(0, left - out), max(0, top - out), min(W, left + wide + out), top + tall + out];
		const frame = (color, x, y, right, bottom) => [[x, y, right - x, 1], [x, bottom - 1, right - x, 1], [x, y, 1, bottom - y], [right - 1, y, 1, bottom - y]].forEach((rect) => fill(to, css(color), ...rect));
		[[0, 0, W, t], [0, b, W, H - b], [0, t, l, b - t], [r, t, W - r, b - t]].forEach((rect) => fill(to, css('type-ground 16 white 94 type-dark'), ...rect)); frame('type-ground 30 white 78 type-dark', l - 2, t - 2, r + 2, b + 2); frame('white', l - 1, t - 1, r + 1, b + 1);
	}
	function iris(to, part) {  // The brown spreads from him to the corners, with a stepped edge.
		const [x, y] = [W / 2, place.seat - place.lift - 30]; const reach = part * hypot(W / 2, max(y, H - y)) * 1.04;
		for (let top = 0; top < H; top += 6) { const far = abs(top + 3 - y); const half = far < reach ? ceil(sqrt(reach * reach - far * far) / 6) * 6 : 0; const left = max(0, round(x - half)); const wide = min(W, round(x + half)) - left; if (wide > 0 && half) to.drawImage(photo.full, left, top, wide, 6, left, top, wide, 6); }
	}
	// A small print stays behind, taped to the page. It is not the large one made small, but drawn for
	// its size: the photographer among a dozen of his guests.
	function souvenir() {
		const space = H - 6 - place.foot - 8; const [wide, tall] = [min(170, W - 60), min(114, space)]; if (place.narrow || tall < 58 || listed()) return null;
		if (photo?.small || !guests.length) return photo?.small;
		const [w, h] = [tall < 90 ? min(wide - 10, tall * 2) : wide - 10, tall - 19]; const [picture, small] = [canvas(w, h), canvas(w + 10, tall)]; const [to, card] = [picture.getContext('2d'), small.getContext('2d')]; const rows = h > 80 ? 2 : 1; const scale = rows > 1 ? 0.33 : 0.36;  // One row is a picture from close up.
		const up = rows > 1 ? 60 : (h - 19) / scale - 84;  // How high his cap flies: it is whole in the picture, or not in it.
		const { cloth: { wide: long }, step } = place; const [middle, front] = [round(w / 2), h - 8]; const shore = place.first - 58 - place.cloth.top; to.drawImage(room(2, 'cloth'), round((long - w) / 2), max(0, shore - 24), w, h, 0, 0, w, h);
		const seats = guests.filter(({ id, wide: own, high }) => pictureOf(id) && own < (place.hidden ? 45 : 42) && high < (rows > 1 ? 46 : 41)); const pick = (n) => seats[(n * 7 + 3) % seats.length];
		const row = (foot, tier, spots, first) => {
			to.drawImage(room(2, tier), round((W - w) / 2), 0, w, step + 8, 0, foot - 4, w, step + 8);
			spots.forEach((x, n) => { const guest = { ...pick(first + n), pictures: null, side: x < middle ? -1 : 1 }; const own = guest.id && portrait(guest, 2); if (!own) return; const left = round(x - own.width / 2); to.drawImage(own, left, foot - own.foot); dress(to, guest, own, left + floor(own.width / 2), foot, 2, 0); });
		};
		if (rows > 1) { row(front - 32, place.tiers - 2, [0.08, 0.24, 0.41, 0.72, 0.9].map((at) => at * w), 0); fill(to, css('white 92 black', 0.26), 0, 0, w, h); }
		row(rows > 1 ? front : h + 4, place.tiers - 1, [0.05, 0.2, 0.82, 0.96].map((at) => at * w), 7); tinted(to, w, h, 4); landed(to, FREEZE, 0, inks.brown, scale, middle, rows > 1 ? front + 4 - 64 * scale : h - 5, up > 4 ? up : 60);
		fill(card, css('type-dark 60 white'), 0, 0, w + 10, tall); fill(card, css('type-ground 16 white 94 type-dark'), 0, 0, w + 9, tall - 1); card.drawImage(picture, 5, 5);
		chalk(version, (x, y) => fill(card, css('type-dark 60 black'), round(w / 2 + 5 - chalk(version) / 2) + x, h + 8 + y, 1, 1)); if (version === 'gem') ['.#####.', '#.#.#.#', '.#.#.#.', '..#.#..', '...#...'].forEach((row, y) => [...row].forEach((dot, x) => dot === '#' && fill(card, css('type-dark 60 black'), round(w / 2 + 1.5) + x, h + 8 + y, 1, 1)));
		(photo ||= {}).small = small; return small;
	}
	const pictureOf = (id) => place.hidden || pictures.get(id)?.naturalWidth;
	// Where the print is in the end: taped to the page, or where there is no room for that, a tiny one beside him or under the dialogue box
	function keepsake() {
		const small = souvenir(); if (small) return [small, round(place.right - small.width - 1), H - 6 - small.height, small.width, small.height];
		const { x, long } = bed(); return [photo.card, ...(place.narrow ? [W - 38, place.bottom + 4, 28, 19] : [round(x + 62 * long), H - 25, 33, 22])];
	}

	// ---------- The evening ----------
	// Everybody has gone home. He sleeps on the steps beside the stool, and his cap hangs on the camera.
	function paintEmpty(mode) {
		const picture = canvas(W, H); const to = picture.getContext('2d'); const { cloth } = place; to.drawImage(room(mode, 'wall'), 0, 0); to.drawImage(room(mode, 'cloth'), cloth.left, cloth.top);
		for (let tier = 0; tier < place.tiers; tier += 1) to.drawImage(room(mode, tier, 1), 0, place.first + tier * place.step - 4);
		frame(to, 0); return picture;
	}
	// The low sun still falls on the stool. The rest of the room goes back to the color of the page, most of all behind words.
	function paintEvening() {
		const { light, veil } = inks; const warm = light ? 'type-ground 16 white' : 'type-fire 30 type-ground 13 bg-dark'; const words = place.list ? [...place.words, place.list] : place.words;
		const tones = [['bg-dark', 0.84], ['bg-dark', 0.77], [warm, 0.74], [warm, 0.66]].map(([color, alpha]) => veil(color, light ? alpha - 0.06 : alpha)); const hush = [0, 0.3, 0.6, 0.86].map((alpha) => veil('bg-dark', alpha));
		return {
			dusk: print(W, H, (i) => { const [x, y] = [i % W, floor(i / W)]; const deep = inBeam(x, y, 1) + (dither(x, y) - 0.5) * 0.12; return tones[deep > 0.4 ? 3 : deep > 0 ? 2 : deep > -0.25 ? 1 : 0]; }),
			hush: print(W, H, (i) => { const [x, y] = [i % W, floor(i / W)]; return hush[floor(calm(x, y, words) * 2.99 + dither(x, y) * 0.99)]; }),
		};
	}
	function camera() {  // On its three legs. 0, 0 is on the floor under it, and it looks to the left.
		[[-32, -2, -0.3], [34, -2, -0.3], [4, 4, 0.1]].forEach(([x, y, lift]) => limb([[4, -76, 3.6], [4 + (x - 4) * 0.5, -38, 3], [x, y, 2.4]], M.wood, { lift }));
		shape([[-14, -82], [26, -82], [26, -74], [-14, -74]], M.brass); shape([[6, -124], [32, -124], [32, -82], [6, -82]], M.wood, { lift: 0.2 });
		[3, 2, 1, 0].forEach((n) => shape([[8 - n * 7, -120 + n * 2.4], [0 - n * 7, -117 + n * 2.4], [0 - n * 7, -87 - n * 2.4], [8 - n * 7, -85 - n * 2.4]], M.slate, { lift: n % 2 ? 0.5 : 0 }));
		shape([[-30, -114], [-22, -114], [-22, -88], [-30, -88]], M.wood, { lift: 0.3 }); limb([[-30, -101, 7], [-40, -101, 7.5]], M.brass, { lift: 0.2 }); oval(-41, -101, 3, 6, M.nose, flat(-1));
		shape([[2, -127], [34, -128], [40, -108], [44, -74], [36, -66], [28, -72], [27, -100], [14, -116]], M.navy, { lift: -0.1 }); moved(19, -126, flatCap, 0.56, 0.56, 0.1);
	}
	// Curled up, with 0, 0 on the floor in the middle. The tail lies around him, and its tip comes up over his nose.
	function curled(tail, face) {
		tufts([[44, -36, 44, 35, 'fur', 15, 0.22], [26, -41, 46, 38, 'cream', 15, 0.2], [6, -43, 46, 40, 'fur', 15, 0.2], [-14, -41, 44, 38, 'cream', 15, 0.2], [-30, -37, 38, 34, 'fur', 13, 0.2]], -PI, 0.1);
		moved(-52, -40, () => head({ cap: 0, ...face }), 0.84, 0.84, -0.1); both((side) => oval(-56 + side * 15, -6, 14, 7, M.cream, { lift: 0.1 }));
		const way = [[84, -30], [74, -15], [54, -10], [32, -9], [10, -10], [-10, -14], [-26, -20], [-40, -24]]; const reach = 5 + 2 * tail;
		for (let n = 0; n < 8; n += 1) { const at = reach * n / 7; const [one, two] = [way[floor(at)], way[ceil(at)]]; const [x, y] = [0, 1].map((side) => one[side] + (two[side] - one[side]) * (at % 1)); tufts([[x, y - 5 * sin(tail * PI) * n / 7, 17 - n * 0.4, 15 - n * 0.5, n % 2 ? 'cream' : 'fur', 11, 0.3]], PI * 0.25, PI * 1.75, { lift: 0.05 }); }
	}
	const bed = () => {  // Where he sleeps: left of the stool, or where no words are. `sits`: whether there is room for him to sit up before that
		const { scale, narrow, last, words, list, between: [from, until] } = place; const long = scale * (narrow ? 0.7 : 0.86); const [left, right] = [W < 500 ? 40 : 62, W / 2 - 34 * scale];
		const fits = (x, high) => !meets({ left: x - 90 * long, right: x + 90 * long, top: last - high * long, bottom: H }, list ? [...words, list] : words);
		const x = narrow ? (from + until) / 2 : [(left + right) / 2, 64].find((at) => fits(at, 74)) ?? (left + right) / 2; return { x, long, sits: fits(x, 165) };
	};
	function evening(to, mode, time) {
		const { scale, last, seat, list, narrow } = place; const late = within(time, LEAVE + 300, 5900); const [floorAt, tint] = [last + 7, inks.low[round(late * 4)]]; const { dusk, hush } = room(mode, 'evening');
		to.drawImage(room(mode, 'empty'), 0, 0); to.globalAlpha = 0.45 + 0.55 * round(late * 10) / 10; to.drawImage(dusk, 0, 0); to.globalAlpha = 1;
		const { x, long, sits } = bed(); const [, until] = keepsake();
		if (!narrow && !list) {
			landed(to, 0, 0, tint); const gap = [W / 2 + 34 * scale, min(until, W)];
			if (gap[1] - gap[0] > 72 * scale) draft(to, 110 * scale, 175 * scale, (gap[0] + gap[1]) / 2, floorAt - 62 * scale, () => moved(0, 62, camera), scale, 1, 0, tint);
		}
		// He looks after the print, yawns, lies down, and at last the tail comes up.
		const [yawn, down, up, tail] = [within(time, 4250, 4950), within(time, 4950, 5130), within(time, 5130, 5500), smooth(within(time, 6000, 6450))];
		const face = yawn > 0.15 && yawn < 0.9 ? { mouth: 'grin', lid: 1, brow: 1, nod: -5, right: [22, 48, -0.5], ears: [-0.4, 0.4] } : yawn < 1 ? { look: [0.8, -0.1], turn: 0.5, brow: 0.5 } : { lid: 1, ears: [-0.35, 0.2] };
		if (sits && down < 1) draft(to, 330 * long, 330 * long, x, floorAt - 90 * long, () => moved(0, 90, () => moved(0, -142, () => front({ cap: 0, ...face })), 1 + down * 0.3, 1 - down * 0.5), long, 1, 0, tint);
		else { const low = sits ? 1 - settling(up) : 0; draft(to, 260 * long, 170 * long, x, floorAt - 50 * long, () => moved(0, 50, () => curled(tail, face), 1 + 0.16 * low, 1 - 0.3 * low), long, 1, 0, tint); }
		to.globalAlpha = round(within(time, LEAVE + 300, LEAVE + 900) * 6) / 6; to.drawImage(hush, 0, 0); to.globalAlpha = 1;
	}
	function hang(to) {
		const [picture, x, y, wide, high] = keepsake(); fill(to, css('black', inks.light ? 0.16 : 0.45), x + 2, y + 2, wide, high); to.imageSmoothingEnabled = picture === photo.card; to.drawImage(picture, x, y, wide, high); to.imageSmoothingEnabled = false;
		if (picture !== photo.card) fill(to, css('type-grass 60 type-ice', 0.8), x + round(wide / 2) - 11, y - 4, 22, 8);
	}

	// ---------- One frame ----------
	const frame = (to, lift) => { if (!place.narrow) put(to, palm(), W < 500 ? 16 : 27, place.last + 12 - lift); if (W - place.right > 8) put(to, curtain(), W + (W > 500 ? 0 : 9), -lift); };  // What stands nearest to us
	function draw() {
		if (!place) return;
		pen.imageSmoothingEnabled = false; const past = began === null ? 1e5 : max(1, performance.now() - began); const time = rested === 'done' ? past : 0; const mode = inks.light ? 1 : 0; if (time > 900) develop();
		if (time > FREEZE && actor.frozen && time < 2100) {  // Everybody holds still, so only the brown is new.
			iris(pen, ceil(within(time, FREEZE, FREEZE + 270) * 6) / 6); const card = smooth(within(time, 1920, 2080)); if (card) mount(pen, card); return;
		}
		pen.clearRect(0, 0, W, H);
		if (phase === 'idle' && !rested) draft(pen, 60, 50, lens().x, H + 3, () => head({ ears: [0, 0.3] }), 0.3);  // Two ears and a cap look in over the edge.
		if (phase !== 'installing' && !rested) return;
		if (time < 2100) {
			const till = min(time, FREEZE); const lift = round(place.lift * smooth(within(till, 120, 460))); const cloud = rested === 'failed' ? within(past, 0, 600) : 0; const late = rested === 'failed' ? within(past, 700, 2600) : 0;
			const sun = (0.35 * smooth(within(shown, 14, 24)) + 0.65 * smooth(within(shown, 58, 72))) * (1 - cloud);
			scene(pen, mode, lift, till); shine(pen, mode, sun, lift); if (rested !== 'failed') onTheFloor(pen, lift, till); else landed(pen, 0, lift); frame(pen, lift);
			const { dusk, hush } = late ? room(mode, 'evening') : {}; pen.globalAlpha = round(late * 10) / 10; if (late) pen.drawImage(dusk, 0, 0); pen.globalAlpha = 1;
			if (till < 420 && (time || ['wipe', 'count'].includes(actor.act)) && !(rested && place.list)) closeup(pen, till, inks.low[round(late * 3)]); actor.frozen = time > FREEZE; pen.globalAlpha = min(1, round(late * 18) / 6); if (late) pen.drawImage(hush, 0, 0); pen.globalAlpha = 1;
		} else if (time < LEAVE) { pen.drawImage(photo.full, 0, 0); mount(pen, 1); } else {
			evening(pen, mode, time); if (time >= HOME) hang(pen); else {  // The card gets smaller on the way to its corner. The last of the way it is the small print.
				const [small, x, y, wide, high] = keepsake(); const end = wide / W; const part = (1 - sqrt(1 - (1 - end * end) * within(time, LEAVE, HOME) ** 1.1)) / (1 - end); const at = (from, until) => round(from + (until - from) * part);
				const picture = part < 0.7 ? photo.card : small; pen.imageSmoothingEnabled = picture === photo.card; pen.drawImage(picture, at(0, x), at(0, y), at(W, wide), at(H, high));
			}
		}
		const seen = phase === 'installing' ? min(since, 8) / 8 : 1;
		if (seen < 1) { pen.globalCompositeOperation = 'destination-in'; fill(pen, css('black', seen), 0, 0, W, H); pen.globalCompositeOperation = 'source-over'; }  // The room comes in.
	}

	// ---------- Time ----------
	function tick() {
		const past = began === null ? null : performance.now() - began; ticks += 1; if (since || !jobs.length || jobs.length < place.tiers * 2 + 5) since += 1;
		if (phase === 'installing') { work(since ? 5 : 24); if (!since) return; shown += clamp((target - shown) * 0.13, 0, 1.8); if (since > 5) direct(); } else if (past > (rested === 'done' ? SHOW : FAIL)) return void settle();
		else if (rested === 'failed') actor.at = max(40, actor.at + STEP);
		else { shown = min(100, shown + 5); if (past > 420) { work(past > 900 ? 99 : 12); if (past > 700 && !jobs.length) develop(); } stepAside(past); }
		walk(rested === 'done' ? past : null); draw();
	}
	function walk(past) {
		guests.forEach((guest) => {
			if (guest.walked >= guest.hops) { guest.sat += STEP; return; } if (shown < guest.at && past === null) return;
			const late = past === null ? 0 : (guest.hops - guest.walked) / max(1, (1050 - past) / TICK); guest.walked = min(guest.hops, guest.walked + max((guest.rolls ? 0.3 : guest.climbs ? guest.hops * 0.12 : 0.17) * STEP, late, (target - shown) / 140));
		});
	}
	function stepAside(past) {  // When he has gone, the dialogue box goes to the bottom, where it is the caption, and comes back.
		const drop = place.drop * smooth(within(past, 360, 640)) - 6 * sin(within(past, 640, 780) * PI); page.dataset.studio = past > LEAVE + 1000 ? 'rest' : keys ? 'keys' : 'show'; page.style.setProperty('--studio-drop', `${round(drop * (1 - smooth(within(past, LEAVE + 150, LEAVE + 700))) / size) * size}px`);
	}
	function settle() {
		clearInterval(timer); clearTimeout(ahead); [timer, ahead, began] = [0, 0, null]; if (rested) page.dataset.studio = 'rest'; else delete page.dataset.studio; page.style.removeProperty('--studio-drop');
		if (!page.getAttribute('style')) page.removeAttribute('style'); if (phase) draw();
	}
	let ahead = 0;  // While nothing moves yet, the room is painted in small pieces.
	const rest = () => { work(8); ahead = jobs.length && phase === 'idle' ? setTimeout(rest, 60) : 0; };
	const typing = () => { keys = true; skip(); }; const skip = () => { if (rested === 'done' && began !== null) settle(); };  // Whoever wants the page back gets it at once.
	function update({ view, section = 'stable', phase: next, percent, offer }) {
		const was = phase; const listen = (on) => { const how = `${on ? 'add' : 'remove'}EventListener`; window[how]('keydown', typing, true); window[how]('pointerdown', skip, true); page[how]('scroll', renew, true); };
		if (view !== 'stable') { phase = rested = ''; jobs = []; settle(); listen(false); [resized, restyled].forEach((observer) => observer.disconnect()); return void stage.remove(); }
		if (rested && next !== 'installing') return;  // The room stays as it is until the next install.
		phase = next; target = percent ?? (next === 'installing' && was === next ? target : 0);
		if (section !== where) [where, version] = [section, ''];
		if (where === 'pre-release') version = 'gem'; else if (offer?.name && !['done', 'failed'].includes(next)) version = (offer.type === 'pr' ? '#' : '') + offer.name.replace(/^v/, '');
		if (next === was && !(next === 'installing' && still())) return;
		if (!stage.isConnected) { page.prepend(stage); listen(true); [page, box, changes].forEach((element) => resized.observe(element)); [document.documentElement, document.body].forEach((element) => restyled.observe(element, { attributeFilter: ['data-theme', 'class'] })); }
		layout(); const live = was === 'installing' && !still();
		if (phase === 'installing') {
			shown = was && !still() ? 0 : target;  // The player may come back in the middle.
			[since, photo, rested, keys, actor] = [was && !still() ? 0 : 8, null, '', false, null]; invite(); enter(shown < 12 ? 'wipe' : shown < 84 && !place.narrow ? 'lead' : 'count'); page.dataset.studio = 'room'; if (still()) actor.act = 'count'; else timer ||= setInterval(tick, TICK);
		} else {
			if (was === 'installing' && (phase === 'done' || phase === 'failed')) rested = phase;
			if (!live || rested !== 'done' || !['wipe', 'count'].includes(actor.act)) enter('count'); if (rested && live) began = performance.now(); else settle(); if (phase === 'idle' && !still()) ahead = setTimeout(rest, 300);
		}
		if (still() || !live) actor.at = max(actor.at, actor.act === 'count' ? 100 : 0);
		draw();
	}
	window.updateAnimations['stable-studio'] = (state) => {  // Between two tabs the page still tells the old one's state for a moment. Only the last counts.
		if (state.view !== 'stable') { latest = null; return update(state); }
		if (!latest) queueMicrotask(() => { const now = latest; latest = null; if (now) update(now); });
		latest = state;
	};
})();
