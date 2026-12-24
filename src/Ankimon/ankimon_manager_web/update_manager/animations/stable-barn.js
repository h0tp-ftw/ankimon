// Stable: a barn at night. The empty halves of the two panels are stalls, and nobody can sleep because
// Rapidash's mane burns so brightly. It turns itself down with every percent, and the animals below
// settle down one after another, until a straw lands on its nose and everybody jumps up once more. Then
// they all go back to sleep and stay there, in moonlight or, on a light page, in the haze of the morning.
// All of it is drawn in dots of 2 x 2 pixels: the stalls on a clock of 70 ms, the barn on one of 35.
(() => {
	'use strict';
	// Each head: its picture, the corner and size to cut out, and inside that the eye, the mouth
	// and the patch (with a dot of skin) that covers the eye. `rows` leaves out the flames: start
	// and length of what stays, line by line. `gaps` are closed with other parts of the picture,
	// and `over` is painted on top: a lighter face and four thick braids for the dark gray Mudsdale.
	const HEADS = {
		rapidash: { number: 78, x: 14, y: 20, w: 27, h: 42, eye: [15, 14], mouth: [10, 22], patch: [17, 14, 1, 1, 14, 12, 3, 4],
			rows: 'g1 f3 42f3 43e4 53e5 55e5 2365e5 2i 3h 4g 5g 6f 6f 7f 7f 8e 8e 9e 9e 9e 9e 9f ae be cd ec eb eb eb eb fa fa fa fa eb eb dc dc cd cd af 9g' },
		ponyta: { number: 77, x: 26, y: 28, w: 19, h: 30, eye: [10, 9], mouth: [2, 13], patch: [13, 8, 1, 1, 8, 7, 4, 4],
			rows: '12 13d4 13c5 22a7 2297 2388 3288 3388 3d 2e 2f 1g 1g 1g 2g 3499 9a 9a 98 98 98 98 98 89 89 89 89 89 89 89',
			gaps: [[10, 5, 1, 1, 4, 4, 6, 4], [3, 6, 1, 1, 4, 4, 2, 1], [3, 6, 1, 1, 6, 3, 7, 1], [1, 0, 3, 5, 12, -1, 3, 5]] },
		mudsdale: { number: 750, x: 10, y: 14, w: 38, h: 46, eye: [9, 18], mouth: [4, 25], patch: [10, 15, 1, 1, 7, 17, 5, 3], over: 'mane' },
		blitzle: { number: 522, x: 27, y: 17, w: 23, h: 38, eye: [12, 22], mouth: [4, 28], patch: [15, 22, 1, 1, 11, 20, 3, 5] },
	};
	const TONES = {
		k: ['black', 0], w: ['white', 0], O: ['straw', -.78], l: ['straw', .45], h: ['straw', 0], m: ['straw', -.2], s: ['straw', -.42],
		r: ['fighting', 0], R: ['fighting', -.35], x: ['steel', -.84], a: ['steel', .3], b: ['steel', -.05], c: ['steel', -.3], d: ['steel', -.52], e: ['steel', -.64], f: ['steel', -.75],
		i: ['ice', 0], I: ['ice', .4], j: ['ice', -.35], J: ['ice', -.6], U: ['wood', -.4], u: ['wood', -.22], v: ['wood', .02], V: ['wood', .2], X: ['wood', .42], W: ['wood', -.75],
		q: ['mud', .45], P: ['mud', .15], p: ['mud', -.15], o: ['hide', .14], n: ['hide', -.12],
	};
	const ART = {
		hat: `.......OOOOOOOO....... .....OOlllhhhhmOO..... .....OlhhhmhhhhmO..... ....OlhhmhhhhmhhmO.... ....OlhhhhhmhhhhmO....
			....OrrrrrrrrrrrrO.... .OOOORRRRRRRRRRRROOOO. OlllhhhhmhhhhmhhhhmmsO .OsmmhmmmmmhmmmmmmssO. ...OOOOOOOOOOOOOOOO...`,
		shoe: `...xxxxxxx... ..xabbccddx.. .xaxcccccxdx. xabcdxxxxccdx xacdx...xacdx xaxdx...xaxdx xacdx...xacdx
			xacdx...xacdx .xaxdx.xaxdx. .xacdx.xacdx. xabbdx.xabbdx xaccdx.xaccdx .xxxx...xxxx.`,
		bolt: `xxxxxxxxx xbaaaaabx xcccccccx xxxxbbxxx ...xbbx.. ...xccx.. ...xxxx..`,
		hinge: `xx............ xdddaddddaddd. xxxxxxxxxxxxxx xx............`,
		lamp: `.....xxxxx..... .....xabcx..... ...OOOOOOOOO... ..OllhhhhhmmsO.. .OllhhhhhhmmssO. .OlhhhhhhmmmssO. ..OhhhhhmmmssO.. ...OOhhmmssOO... .....OOOOO..... ....OlhhmmsO... ....OOOOOOOO...`,
		mane: `..............xx...................... ................xxx................... .............xffeeexxx................ .b......qq....fddeeeeexx.............. .bd....q..d...fddeeedeeexx............
			.b....qccdd...fddeeeedeeeex........... .b...qcccdd...xdddeefxeeedex.......... .b..q.cccd...dxdddeefxeeeexexx........ ..c.qccccd...dxcddeefxdeefxeeex....... ..c.qccccd..d.xccdeeefxeefxdeefx......
			..c.qccccd.dd.xccdeeefxeeefxeefxx..... ...b.ccccddd..xccdeeefxeeefxeeefx..... ..bb.ccccccdd.xccdeeefxdeefxdeefxx.... ..bbbcccccccddxccdeeefxdeeefxeefxex... ..bbbcccccccdxxccdeeefxdeeefxeeefxex..
			..bbbcc.ccc.dxxccdeeefxdeeefxeeefxeex. ..bbdcc.ccd.dxxccdeeefxdeeefxdeeefxex. ..bbdccc.dddcxxdddeeefxdeeefxdeeefxeex ..b..dc....dcxfxdddeefxdeeefxdeeefxeee ...q.dcc...d.xxPPPPpppxddeeefxeeefxeee
			...q..dcdddc.xxPPPPpppxfffffxdeeefxex. ...q..........xPPPPpppxPPPpppxdeefxdex ...q..........xPPPPpppxPPPpppxffffxdee ...q...........xPPPppxPPPPpppxPPpppxff ...q...........nxPPppxPPPPpppxPPpppxPP
			...q...........nxxxxxnxPPPppxPPPpppxPP ....q..........xnnnnnnnxPPpxxPPPPppxPP ...............xnnnnnnnxxxxxoxPPppxPPP ...............xnnnnnnnnoooooxxxxxxxPP ................xnnnnnnnoooooooooooxxx
			................xnnnnnnnoooooooooooooo ................xnnnnnnnoooooooooooooo ................xnnnnnnooooooooooooooo ................xnnnnnnooooooooooooooo ...............xnnnnnnnooooooooooooooo
			...............xnnnnnnnooooooooooooooo ...............xnnnnnnoooooooooooooooo`,
		lantern: `.....xxx..... ....xeeax.... ...xe...ax... ...x.....x... ....xxxxx.... ....xcbax.... ...xdcbbax... ..xdccbbbax.. ..xxxxxxxxx.. ..xeJjjIiax.. ..xdJJjjIax..
			..xdJJkjIax.. ..xdJJkjjax.. ..xdJkkjjax.. ..xdJkkkjax.. ..xdJxxxjax.. ..xxxxxxxxx.. ..xdccbbbax.. .xdcccbbbbax. .xxxxxxxxxxx.`,
		pail: `.....xxxxxxx..... ...xx.......xx... ..x...........x.. .x.............x. xxxxxxxxxxxxxxxxx xJJjjjjjjjjjiiiIx xUxxxxxxxxxxxxxVx xUuWuvvWvvvWVVVXx xedddccccbbbbaaax .xUuWuvvWvvWvVXx. .xUuWuvvWvvWvVXx. .xUuWuvvWvvWvVXx.
			.xedddcccbbbbaax. ..xUWuvvWvvWVXx.. ..xUWuvvWvvWVXx.. ..xxxxxxxxxxxxx..`,
		can: `....xxxxxxxxx.... ....xddcbbaax.... ...xedccbbbaax... ...xxxxxxxxxxx... ....xedccbbax.... ....xedccbbax.... ....xedccbbax.... ...xeddccbbbax... ..xedddccbbbbax.. .xeddddcccbbbaax. xeddddcccbbbbaaax xeddddcccbbbbaaax
			xxxxxxxxxxxxxxxxx xeddddcccbbbbaaax xeddddcccbbbbaaax xeddddcccbbbbaaax xeddddcccbbbbaaax xeddddcccbbbbaaax xeddddcccbbbbaaax xeddddcccbbbbaaax xeddddcccbbbbaaax xxxxxxxxxxxxxxxxx xeddddcccbbbbaaax xeddddcccbbbbaaax xxxxxxxxxxxxxxxxx`,
		up: 'a.....a ab.m.ba .bbmbb. ..cmc.. ...m...', down: '....... ...m... .bbmbb. abcmcba a.....a', sit: '..m.m.. ...m... ..cmc.. .bcmcb. bbcmcbb',  // A moth
		// Eyes, the last two for the dark
		open: '....... .kkk... ....k.. ..kwk.. ..kkk.. ..kk... .......', squint: '....... ....... .....k. .kkkk.. ..wk... ....... .......',
		closed: '....... ....... ....... .k...k. ..kkk.. ....... .......', happy: '....... ....... ....... ..kkk.. .k...k. ....... .......',
		tight: '....... ....... .k..... ..k.... ...k... ..k.... .k.....', stare: '....... ....... kkkkkk. .wwkw.. .wwkw.. .kkkk.. .......',
		wide: '.kkkkk. kkwwwkk kwwwwwk kwwwwwk kwwwwwk kkwwwkk .kkkkk.', slit: '....... ....... ....... .wwkww. ..wkw.. ....... .......',
		lid: '....... ....... ....... ....... .dddd.. ....... .......',
	};
	// Seven rows of five dots, each row one digit in base 32
	const DIGITS = { 0: 'errrrre', 1: '6e6666f', 2: 'er36cov', 3: 'er363re', 4: '37frv33', 5: 'vou33re', 6: 'eourrre', 7: 'v366ccc', 8: 'errerre', 9: 'errrf3e', '.': '0000033', '-': '000v000', E: 'voouoov' };
	// Where the licks of a mane grow: x, y, share of its height, half their width, lean
	const MANE = [[9, 7, .6, 5, -.25], [12, 7, .86, 6, -.05], [17, 8, 1, 7, .12], [19, 11, .93, 7, .32], [21, 15, .8, 6.5, .5], [22, 19, .66, 6, .7], [23, 23, .52, 5, .9], [25, 27, .38, 4, 1.1]];
	const TUFT = [[5, 5, .8, 4, -.3], [8, 3, 1, 5, 0], [12, 2, .85, 5, .4], [15, 4, .6, 4, .8], [16, 9, .5, 3, 1], [17, 14, .4, 3, 1.1]];
	const WICK = [[11, 10, .7, 4, -.35], [14, 10, 1, 7, 0], [17, 10, .75, 4, .4]];
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const dialogue = document.getElementById('update-dialogue');
	const paints = { black: 'black', white: 'white' };
	let pen = null;  // What is being drawn on
	let page = null;
	let plate = 0;  // How wide the plate with the version is

	const at = (frames, tick) => frames[Math.max(0, Math.min(frames.length - 1, Math.floor(tick)))];
	const canvas = (width, height, willReadFrequently = false) => Object.assign(Object.assign(document.createElement('canvas'), { width, height }).getContext('2d', { willReadFrequently }), { imageSmoothingEnabled: false });

	// ---------- Drawing ----------
	const fill = (paint, x, y, w = 1, h = 1) => { pen.fillStyle = paint; pen.fillRect(x, y, w, h); };
	function dab(name, shade, ...where) {
		fill(paints[name], ...where);
		pen.globalAlpha = Math.abs(shade);
		fill(shade < 0 ? 'black' : 'white', ...where);
		pen.globalAlpha = 1;
	}
	const dot = (...layers) => {
		const one = canvas(1, 1);
		layers.forEach(([fillStyle, globalAlpha]) => Object.assign(one, { fillStyle, globalAlpha }).fillRect(0, 0, 1, 1));
		return one;
	};
	const mix = (first, second, share) => dot([first, 1], [second, share]).createPattern(dot([first, 1], [second, share]).canvas, 'repeat');
	// A picture of its own, or everything inside a part of the present one
	function draw(w, h, work, often) {
		const before = pen;
		pen = canvas(w, h, often);
		work();
		const { canvas: picture } = pen;
		pen = before;
		return picture;
	}
	function within(x, y, w, h, work) {
		pen.save();
		pen.beginPath();
		pen.rect(x, y, w, h);
		pen.clip();
		work();
		pen.restore();
	}
	const paint = (art) => {
		const rows = art.split(/\s+/);
		return draw(rows[0].length, rows.length, () => rows.forEach((row, y) => [...row].forEach((tone, x) => { if (TONES[tone]) dab(...TONES[tone], x, y); })));
	};
	const cutOut = ({ image, x, y, w, h, rows, over, gaps = [] }) => draw(w, h, () => {
		rows?.split(' ').forEach((row, line) => row.match(/../g).forEach(([from, length]) => fill('black', parseInt(from, 36), line, parseInt(length, 36))));
		if (rows) pen.globalCompositeOperation = 'source-in';
		pen.drawImage(image, -x, -y);
		pen.globalCompositeOperation = 'source-over';
		gaps.forEach(([fromX, fromY, ...rest]) => pen.drawImage(image, x + fromX, y + fromY, ...rest));
		if (over) pen.drawImage(page.art[over], 0, 0);
	});

	// A lick of flame: rows that sway more the higher they are, round at the root and pointed at the tip.
	function lick(x, y, size, wide, lean, beat, layer) {
		const high = size * [1.04, 1, .82, .56, .3][layer];
		for (let row = -3; row < high; row += 1) {
			const u = Math.max(0, row) / size, v = Math.max(0, row) / high;
			const half = wide * (v < .22 ? .8 + v * .9 : (1 - v) ** .72 * 1.2) - [0, .6, 1.5, 3.1, 4.6][layer] * wide / 7 + Math.min(0, row) * .7;
			if (half < .35) continue;
			const middle = x + lean * size * .55 * u ** 1.15 + Math.sin(beat - u * 5.5) * u ** 1.2 * wide * .8 + (layer ? 0 : .8);
			const left = Math.round(middle - half);
			pen.fillRect(left, Math.round(y - row), Math.max(1, Math.round(middle + half) - left), 1);
		}
	}
	// From the red edge to the pale heart. Low flames are blue while it turns itself down.
	function burn(roots, x, y, high, beat) {
		const size = roots === TUFT ? high * .4 : high;
		for (let layer = 0; layer < 5 && high > 1.5; layer += 1) {
			pen.fillStyle = (high > 9 || page.hot ? page.fire : page.blue)[layer];
			roots.forEach(([dx, dy, share, wide, lean], n) => lick(x + dx, y + dy, size * share * (.88 + .14 * Math.sin(beat * .7 + n * 2.3)), wide * (.4 + .6 * Math.min(1, size / 40)), lean + page.wind, beat + n * 2.1, layer));
		}
	}
	function straw(x, y, slope, length = 8) {
		for (let k = 0; k < length; k += 1) {
			dab('straw', k % 3 ? .1 : .4, Math.round(x + k), Math.round(y + k * slope));
			if (k && k < length - 2) dab('straw', -.35, Math.round(x + k), Math.round(y + k * slope) + 1);
		}
	}

	// ---------- Wood ----------
	const notch = (x, y, w, h) => [[x, y], [x + w - 1, y], [x, y + h - 1], [x + w - 1, y + h - 1]].forEach((corner) => pen.clearRect(...corner, 1, 1));
	function planks(w, h, shift) {
		dab('wood', -.85, 0, 0, w, h);
		for (let n = 0, x = 0; x < w - 1; n += 1, x += 10) {
			const wide = Math.min(9, w - x);
			const tone = [0, -.1, .08, -.04, .04, -.13][(n + shift) % 6];
			[[tone, x, wide], [tone + .16, x, 1], [-.32, x + wide - 1, 1]].forEach(([shade, left, across]) => dab('wood', shade, left, 0, across, h));
			for (let k = 0; k * 8 < h - 5 && wide > 6; k += 1) dab('wood', -.24, x + 2 + (n * 5 + k * 3) % 5, 2 + k * 8 + n * 3 % 3, 1, 2 + (n + k) % 2);
		}
	}
	function rail(y, w, h) {
		[[.4, y, 1], [.14, y + 1, h - 2], [-.15, y + h - 1, 1], [-.66, y + h, 1]].forEach(([shade, top, high]) => dab('wood', shade, 0, top, w, high));
		for (let k = 5; k < w - 6; k += 17) dab('wood', -.12, k, y + 1 + k % 2, 5);
	}
	// Hinges are on the outside, bolts beside the arrow.
	function buildStall(stall, right) {
		const { w, h, door } = stall;
		const inner = w - 8;
		stall.back = draw(w, h, () => {
			for (let x = -2, n = right; x < w; x += 9, n += 1) { dab('wood', [-.72, -.76, -.7, -.78][n % 4], x, 0, 9, h); dab('wood', -.92, x, 0, 1, h); }
			dab('wood', -.92, 0, 5, w, 2);
			notch(0, 0, w, h);
		});
		stall.beams = draw(w, h, () => {
			[0, w - 4].forEach((x) => { dab('wood', -.82, x, 0, 4, h); dab('wood', .06, x + 1, 1, 2, h - 2); dab('wood', .3, x + 1, 1, 1, h - 2); });
			[[-.82, 0, 0, w, 5], [.34, 1, 1, w - 2, 1], [.08, 1, 2, w - 2, 2]].forEach((beam) => dab('wood', ...beam));
			for (let k = 9; k < w - 9; k += 23) dab('wood', -.14, k, 2 + k % 2, 7);
			notch(0, 0, w, h);
		});
		stall.low = draw(inner, door, () => {
			planks(inner, door, right * 3);
			rail(0, inner, 4);
			if (door > 16) rail(door - 4, inner, 3);
			pen.drawImage(page.art.bolt, right ? 2 : inner - 11, 6);
			if (right) { pen.translate(inner, 0); pen.scale(-1, 1); }
			pen.drawImage(page.art.hinge, 0, 6);
		});
		stall.high = draw(inner, h - door - 5, () => { planks(inner, h, right * 3 + 1); rail(1, inner, 3); rail(h - door - 9, inner, 3); });
		stall.shut = draw(w, h, () => [[stall.beams, 0, 0], [stall.high, 4, 5], [stall.low, 4, h - door]].forEach((part) => pen.drawImage(...part)));
	}
	// The horseshoe, and the version on a plate that hangs from it
	const lettersOf = (name) => [...String(name)].filter((letter) => DIGITS[letter]);
	const plateOf = (letters) => letters.reduce((sum, letter) => sum + (letter === '.' ? 3 : 6), 7);
	function buildSign(name) {
		const letters = lettersOf(name), wide = plateOf(letters);
		return draw(wide, 27, () => {
			dab('wood', -.82, 0, 15, wide, 12);
			[[.3, 1, 16, wide - 2, 10], [.6, 1, 16, wide - 2, 1], [-.12, 1, 25, wide - 2, 1], [.12, 2, 20, 5, 1], [.12, wide - 8, 23, 5, 1]].forEach((part) => dab('straw', ...part));
			notch(0, 15, wide, 12);
			let x = 4;
			letters.forEach((letter) => {
				[...DIGITS[letter]].forEach((bits, y) => { for (let bit = 0; bit < 5; bit += 1) if (parseInt(bits, 32) >> bit & 1) dab('wood', -.8, x + (letter === '.' ? 1 : 4) - bit, y + 17); });
				x += letter === '.' ? 3 : 6;
			});
			const left = (wide - 13) >> 1;
			[2, 10].forEach((ring) => dab('steel', -.45, left + ring, 12, 1, 4));
			pen.drawImage(page.art.shoe, left, 0);
		});
	}
	// It drops out of the roof, leans, the chains lean more and the plate stays level.
	function hang(lean, drop = 0) {
		const { sign, nail, stacked } = page;
		if (sign && lean !== undefined) within(0, nail.y - 3, 9999, 99, () => {
			for (let row = 0; row < 16; row += 1) {
				const high = row < 15 ? 1 : 12, shift = Math.round((row < 12 ? row - 2 : row * 1.5 - 8) * lean);
				pen.drawImage(sign, 0, row, sign.width, high, nail.x - (sign.width >> 1) + shift, nail.y - 3 + row + drop, sign.width, high);
			}
		});
		// On a bare panel a nail without its sign would look like a speck of dirt.
		if (!stacked || lean !== undefined) [[-.8, nail.x - 1, nail.y - 1, 3, 3], [.2, nail.x, nail.y]].forEach((part) => dab('steel', ...part));
	}

	// ---------- Heads ----------
	function head(name, x, y, { flip = false, eye = '', look = [0, 0], blush = false, tears = 0, hay = 0, hat = null, rim = 0, moon = 0 } = {}) {
		const { w, eye: [ex, ey], mouth: [mx, my], patch } = HEADS[name];
		const picture = page.heads[name];
		pen.save();
		pen.translate(Math.round(x), Math.round(y));
		if (flip) { pen.translate(w, 0); pen.scale(-1, 1); }
		if (picture) {
			// Two edges catch the light: the one towards the mane, later the one towards the moon.
			[[rim, 0, -1, 0], [moon, 1, 1, -1]].forEach(([alpha, edge, ...by]) => { pen.globalAlpha = alpha; pen.drawImage(page.rims[name][edge], ...by); });
			pen.globalAlpha = 1;
			pen.drawImage(picture, 0, 0);
			if (eye) { pen.drawImage(picture, ...patch); pen.drawImage(page.art[eye], ex - 3, ey - 3); }
			if (blush) [[-2, 5], [0, 5], [2, 5], [-3, 6], [-1, 6], [1, 6]].forEach(([dx, dy]) => dab('fairy', 0, ex + dx, ey + dy));
			if (tears) dab('ice', .3, ex - 2, ey + 2, 2, tears);
		} else if (page.dark) {
			// Without pictures: a pair of tired eyes in the dark
			const seen = page.art[{ wide: 'wide', squint: 'slit', closed: 'lid', tight: 'lid', happy: 'lid' }[eye] || 'stare'];
			[-8, 1].forEach((side) => pen.drawImage(seen, ex + side, ey - 3));
		}
		if (eye === 'wide') (picture ? [0] : [-5, 4]).forEach((side) => fill('black', ex + side + look[0], ey + look[1], look[2] || 2, look[2] || 2));
		if (hay) {
			[0, 0, 1, 1, hay, hay, 1 + hay].forEach((up, n) => { dab('straw', n % 2 * .3, mx - n, my - up); dab('straw', -.2, mx - n + 1, my + 1 - up + (n > 2) * hay); });
		}
		if (hat !== null) {
			// Pulled over his eyes it has his forehead in it, and only the mane is left to see behind it.
			if (picture && hat > 9) [[9, 10, 7], [16, 15, 4]].forEach(([left, top, wide]) => fill('white', left, top, wide, hat - 9));
			pen.drawImage(page.art.hat, 0, hat);
		}
		pen.restore();
	}

	// ---------- Light ----------
	const DITHER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + .5) / 16 - .5);
	// In the stalls every dot gets darker with its distance from the mane.
	function shine(target) {
		const { width, height } = target.canvas;
		const picture = target.createImageData(width, height);
		const dots = new Uint32Array(picture.data.buffer);
		const { L, R, glow, dusk, gate } = page;
		const shades = page.shades[document.documentElement.dataset.theme === 'light' ? 1 : 0][dusk];
		const reach = gate > 4 ? (24 + glow * 4.8) * 1.6 : 1;
		const sx = R.x + (L.w > 88 ? 28 : 18), sy = R.y + R.h - R.door - 17 - glow * .3, wall = L.x + L.w;
		for (let y = 0, n = 0; y < height; y += 1) for (let x = 0; x < width; x += 1, n += 1) {
			// The stall on the left stays a tone lighter once it is late, or nobody could see them sleep.
			dots[n] = shades[Math.min(x > wall || since(60) < 0 ? 5 : 4, Math.max(0, Math.floor(Math.hypot(x - sx, (y - sy) * 1.1) / reach * 4.4 + DITHER[(y & 3) * 4 + (x & 3)] * .3 + .4)))];
		}
		target.putImageData(picture, 0, 0);
	}
	// Only when it changes
	function light() {
		const { dusk, glow, gate } = page;
		const now = [dusk, glow, gate > 4, since(60) < 0, document.documentElement.dataset.theme].join();
		if (page.lit === now) return;
		page.lit = now;
		if (dusk) shine(page.glare);
		else page.glare.clearRect(0, 0, 9999, 9999);
		// The fire tints the panel beside it, behind the words.
		const { panel, R } = page, { width, height } = panel.canvas, strong = gate > 4 ? Math.min(1.25, glow / 40) : 0;
		panel.clearRect(0, 0, width, height);
		panel.fillStyle = paints.fire;
		for (let y = 0; strong && y < height; y += 1) for (let x = 0; x < width; x += 1) {
			const tone = Math.floor(4.4 * strong - Math.hypot(width - R.w - x + 16, (y - height * .4) * 1.1) / 24 + DITHER[(y & 3) * 4 + (x & 3)] * .9 + .5);
			if (tone < 1 || x > width - R.w) continue;
			panel.globalAlpha = Math.min(4, tone) * .075;
			panel.fillRect(x, y, 1, 1);
		}
	}

	// ---------- Acting: every list has one entry for each tick ----------
	// The mane at every percent: a little lower with each, and a notch lower at every beat.
	const HEIGHTS = [[0, 44], [14, 41], [15, 35], [29, 32], [30, 28], [44, 26], [45, 21], [59, 19], [60, 14], [74, 12], [75, 8], [89, 6], [90, 0], [101, 0]];
	const BEATS = [15, 30, 45, 60, 75, 90];
	const STAGES = [8, 22, 38, 66, 80];  // And when the others settle down
	const OPENING = [0, 1, 2, 3, 4, 4, 5, 5, 5, 6, 7, 8, 9, 10];
	const CLOSING = [10, 9, 8, 7, 6, 5, 5, 4, 3, 2, 1, 0];
	const SINK = [0, -1, 3, 9, 18, 30, 40];
	const SHAKE = [0, 1, -1, 1, 0, -1, 0];
	const SWING = [0, .25, .5, .55, .35, 0, -.3, -.45, -.4, -.2, 0, .18, .24, .15, 0, -.1, -.12, -.05, 0];
	const SNEEZE = 12;
	// When the morning comes, on a light page, and when nothing moves any more
	const DAWN = { done: SNEEZE + 26, failed: 38 }, END = { done: SNEEZE + 75, failed: 87 };
	const since = (beat, lag = 0) => page.tick - (page.began[beat] ?? Infinity) - lag;
	const breath = (slow, shift = 0) => Math.floor((page.tick + shift) / slow) % 2;
	function height(percent) {
		const n = HEIGHTS.findIndex(([from]) => from > percent);
		const [[from, high], [to, low]] = HEIGHTS.slice(n - 1);
		return high + (low - high) * (percent - from) / (to - from);
	}

	// Rapidash, and Ponyta half a second later: with every notch it bows and shuts its eyes.
	// The first time it has to be told, and is embarrassed.
	function polite(lag) {
		const told = since(15, lag);
		const bows = BEATS.some((beat) => since(beat, lag) > (beat === 15 ? 11 : 3) && since(beat, lag) < (beat === 15 ? 21 : 11));
		const eye = bows || since(90, lag) > 0 ? 'closed' : told > 4 && told < 12 ? 'wide' : since(60, lag) > 0 || (page.tick + lag) % 40 < 2 ? 'squint' : lag ? '' : 'open';
		const bow = BEATS.slice(1).reduce((sum, beat) => sum + at([0, -1, -1, 1, 2, 2, 1, 0], since(beat, lag)), 0);
		return [0, bow + at([0, 0, 0, 0, -2, -3, -3, -3, -3, -3, -2, 1, 2, 2, 2, 2, 1, 0], told) + (since(75, lag) > 9) + (since(90, lag) > 12 && breath(14)),
			{ eye, look: [-1, 0], blush: told > 11 && since(45, lag) < 14 }];
	}
	function turnDown() {
		const cough = since(15), pull = since(30), stop = since(45), doze = since(60), late = since(90);
		const chew = 1 + (stop < 30 && breath(page.shown < 15 ? 4 : page.shown < 30 ? 6 : page.shown < 45 ? 8 : 13));
		const nod = stop > 0 && since(75) < 0 ? at([0, 0, 0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 4, 5, -2, -3, -1, 0], stop % 36) : 0;
		const pose = {
			r: polite(0), p: polite(7),
			m: [at([0, -1, -2, -2, 4, 2, 0, -2, -2, 4, 2, 0], cough), at([0, -2, -5, -6, -2, -1, -1, -5, -6, -2, 0, 0], cough) + at([0, 1, 1, 2, 3], doze / 4) + at([0, 1, 2, 3], late / 3) + (doze > 20 && breath(16)),
				{ eye: cough > 0 && cough < 11 ? 'tight' : doze > 0 ? 'closed' : 'squint', hay: chew }],
			b: [0, at([0, 0, 0, -1, 1, 2, 1, 0], pull) + at([0, 0, 0, 0, 2, 1, 0, 0, 0, 2, 1, 0], cough) + nod + at([0, 1, 2, 4], since(75) / 2) + (since(75) > 8 && breath(15, 6)),
				{ eye: stop > 3 ? 'closed' : 'squint', hat: stop < 1 ? at([9, 8, 7, 7, 11, 13, 14, 12, 13], pull) : at([13, 13, 13, 13, 13, 14, 14, 14, 14, 14, 14, 14, 14, 14, 15, 16, 14], stop) + (stop > 17 && breath(15, 6)) }],
		};
		// Ponyta's chin slides off the door. It wakes up, and then it is gone except for the ears.
		pose.p[1] += at([0, 0, 1, 1, 2, 2, 3, 3, -2, -3, -2, -1, 0, 2, 5, 9, 12, 11], doze);
		pose.p[0] += doze > 40 && doze % 31 < 2;
		if (doze > 0) pose.p[2].eye = doze > 7 && doze < 11 ? 'open' : 'closed';
		// The moth lands on the beam, and a loose straw sways down like a feather and makes Rapidash's nose dip.
		if (late <= 6) pose.loose = late > 4 ? .3 : -.4;
		else {
			pose.straw = [at([14, 10, 5, 1, -2, -3, -1, 3, 8, 12, 13, 11, 7, 3, 0, -1, 0, 0], late - 6), at([-24, -23, -21, -20, -19, -17, -15, -13, -12, -11, -9, -7, -5, -4, -3, -2, -1, 0], late - 6),
				at([-.4, -.3, -.1, .2, .4, .1, -.2, -.4, -.5, -.2, .2, .4, .3, .1, 0, 0, .1, 0], late - 6)];
			pose.r[1] += at([0, 1, 0], late - 22);
		}
		// It flares up once more before each notch.
		const flare = BEATS.some((beat) => beat > 15 && since(beat) >= 0 && since(beat) < 2) ? 4 : 0;
		page.size += Math.max(-3, Math.min(5, height(cough < 11 ? Math.min(14, page.shown) : page.shown) + flare - page.size));
		return pose;
	}
	// The nose twitches, the eyes water, one long breath in. Then it all travels to the left: the
	// light and the straw, a jolt from panel to panel, the two over there, and last the horseshoe.
	function sneeze() {
		const e = page.tick - page.from, after = e - SNEEZE;
		const look = (startled, ahead) => after < 7 ? startled : after > 8 ? ahead : [ahead[0], ahead[1] - 1];
		const r = [at([0, -1, 0, 1, 0, 1, 2, 3, 4, 5, 5, 6, -4, -6, -6, -4, -2, -1, 0], e), at([1, 0, 1, 1, 0, 0, -2, -4, -5, -6, -7, -7, 3, 5, 4, 3, 1, 0, -2, -2], e) + at(SINK, e - 34),
			{ eye: after < 3 ? (e < 6 ? 'closed' : 'tight') : after < 19 ? 'wide' : 'happy', look: look([0, 0, 1], page.stacked ? [-1, -2] : [-2, -1]), tears: e > 2 && after < 0 ? 1 + (e > 6) * 2 : 0, blush: after > 18 }];
		if (after < 0) {
			// After a quick install the mane still has to go down, and the straw to fall.
			const pose = turnDown();
			page.size = Math.max(0, Math.min(page.size, (SNEEZE - 2 - e) * 5));
			return { ...pose, r, loose: 0, straw: [0, at([0, -1, 0, -1, 0, -1, 0, 1, 0, -1, 0, -1], e) + (page.landed ? 0 : at([-24, -20, -15, -11, -7, -4, -2, 0], e)), 0] };
		}
		// Up with a jerk, a little too far, and down again behind the closing planks
		const low = page.stacked ? .4 : 1;  // The tabs are close above the upper stall.
		const up = (high, lag, asleep, start, most = Math.round(high * (start > 31 ? 1 : low))) => at([asleep, asleep + 1, -most >> 1, -most, -most - 2, -most, 1 - most, -most], after - lag) + at(SINK, e - start);
		const eyes = (lag) => after < lag ? 'closed' : e > 32 ? 'squint' : 'wide';
		const behind = look([-1, 0, 1], page.stacked ? [1, -1] : [-2, 0]);  // Beside the upper stall it hangs behind them.
		const air = after - 3, drop = after - 5;  // The hat, up and down again, and the horseshoe
		const gate = at(CLOSING, e - 35);
		page.flood = at([6, 24, 44, 99], after);
		Object.assign(page, { gate, dusk: Math.min(5, gate), hot: true, size: after < 19 ? at([34, 56, 62, 58, 52, 48, 46, 44], after) : at([47, 40, 30, 20, 12], after - 19) });
		return {
			r, m: [at([0, 0, 0, -2, -3, -1, 0], after - 2), up(7, 2, 7, 30), { eye: eyes(4), look: behind, hay: after < 4 ? 1 : 0 }],
			p: [at([0, 0, 0, 0, 0, 0, 0, -3, -4, -3, -1, 0], after - 12), up(5, 0, 11, 32), { eye: after < 2 ? 'closed' : after > 17 && after < 21 ? 'tight' : after > 23 ? 'happy' : 'wide', look: look([-1, 0, 1], page.stacked ? [-1, -2] : [-2, -1]), blush: after > 23 }],
			b: [at([0, 0, -1, -2, 0], after - 2), up(6, 1, 4, 29), { eye: eyes(3), look: behind, hat: air < 0 ? 14 : air > 8 ? at([13, 8, 9], air - 9) : null }],
			hat: air >= 0 && air < 9 ? [air, (air * air * 1.1 - air * 10) * low] : null,
			fly: Math.min(1, (after + 1) / 5), rain: after, spray: after < 6 ? after + 1 : 0, shake: [at(SHAKE, after - 1), at(SHAKE, after + 1)],
			jump: at(['offer', 'arrow', 'installed', 'installed', ''], after),
			drop, lean: drop < 0 ? undefined : at(SWING, drop - 2),
		};
	}
	// It failed: a draft, nobody gets to sleep, and four faces chew and look at the player.
	function draft() {
		const f = page.tick - page.from;
		const face = (n, more) => {
			const chew = Math.floor((f + n * 3) / 4) % 2;
			return [0, at([0, -3, -5, -5, -4, -3, -2, -1, 0], f) + (f > 14 && chew), { eye: f < 10 + n ? 'wide' : f > 22 + n && f < 25 + n ? 'closed' : 'stare', hay: f > 11 + n ? 1 + chew : 0, ...more }];
		};
		const gate = at(CLOSING, f - 31);
		Object.assign(page, { gate, dusk: Math.min(5, gate), wind: Math.max(0, 1.6 - f * .13), hot: true, size: page.size + Math.max(-3, Math.min(3, 22 - page.size)) });
		return { r: face(0), p: face(1), m: face(2), b: face(3, { hat: 9 }), shake: f < 13 ? [0, 1].map((side) => [1, -1, 0, 1, 0, -1][(f + side * 3) % 6]) : null, draft: f < 16 ? f + 1 : 0 };
	}

	// ---------- The picture ----------
	function scene() {
		const { stage, scratch, tick, size, pose, gate, mode, stacked, art, dark, pair } = page;
		// A panel that jumps takes its stall along.
		const { jump } = pose;
		if (jump) pair.dataset.jump = jump;
		else delete pair.dataset.jump;
		const [L, R] = [page.L, page.R].map((stall, n) => ({ ...stall, y: stall.y - (jump === ['installed', 'offer'][n]) }));
		// What the light falls on is drawn apart first.
		const lit = (work) => {
			pen = scratch;
			pen.clearRect(0, 0, 9999, 9999);
			work();
			pen.globalCompositeOperation = 'source-atop';
			pen.drawImage(page.glare.canvas, 0, 0);
			pen.globalCompositeOperation = 'source-over';
			pen = stage;
			pen.drawImage(scratch.canvas, 0, 0);
		};
		pen = stage;
		pen.clearRect(0, 0, 9999, 9999);
		if (!gate) {
			if (mode === 'idle') straw(R.x + R.w - 1, R.y + 17, -.4);
			if (mode === 'done') hang(0);
			moth();
			return;
		}
		if (gate < 5) {
			// The planks come out of the edge of the frame like a folding screen.
			const open = [0, .2, .5, .85, 1][gate];
			lit(() => [L, R].forEach(({ shut, x, y, w, h }) => pen.drawImage(shut, x + w - Math.round(w * open), y, Math.round(w * open), h)));
			hang(pose.lean);
			moth();
			return;
		}
		// In a narrow stall Mudsdale stands behind Blitzle.
		const [m, b, r, p] = L.w > 88 ? [[6, -28], [42, -30], 14, 33] : [[-9, -31], [24, -28], 4, 24];
		const topL = L.y + L.h - L.door, topR = R.y + R.h - R.door;
		const rx = R.x + r + pose.r[0], ry = topR - 24 + (dark ? Math.min(4, pose.r[1]) : pose.r[1]);
		const qx = R.x + R.w - p + pose.p[0], qy = topR - 15 + pose.p[1];
		const bx = L.x + b[0] + pose.b[0], by = topL + b[1] + pose.b[1];
		lit(() => {
			const moon = mode === 'run' || (mode === 'done' && tick - page.from < SNEEZE) ? Math.min(1, Math.max(0, since(75) / 12)) : 0;
			[L, R].forEach(({ back, beams, x, y, w, h, door }, side) => {
				pen.drawImage(back, x, y);
				pen.drawImage(beams, x, y);
				// Moonlight comes through some of the gaps in the back wall.
				for (let k = 7, n = side; moon && k < w - 4; k += 9, n += 1) {
					pen.globalAlpha = moon * [.75, .2, .5, .3, .6][n % 5];
					fill(paints.ice, x + k, y + 7, 1, h - door - 7);
					pen.globalAlpha = moon * [.16, 0, .1, 0, .12][n % 5];
					for (let row = 0; row < h - door - 7; row += 1) if (k - row * .6 > 5) fill(paints.ice, Math.round(x + k - row * .6), y + 7 + row, 4 + (row >> 3));
				}
				pen.globalAlpha = 1;
			});
			const edge = { flip: true, rim: Math.min(1, size / 50), moon: moon * .45 };
			within(L.x + 3, 0, L.w, L.y + L.h - 4, () => {
				head('mudsdale', L.x + m[0] + pose.m[0], topL + m[1] + pose.m[1], { ...edge, ...pose.m[2] });
				head('blitzle', bx, by, { ...edge, ...pose.b[2] });
			});
			if (dark) [7, 21].forEach((chain) => dab('steel', -.4, rx + chain, R.y + 5, 1, ry + 9 - R.y));
		});
		// With one panel above the other, the mane goes up behind the upper door.
		const roof = stacked ? L.y + L.h : 0;
		within(R.x + 3, roof, 999, topR + 4 - roof, () => {
			burn(dark ? WICK : MANE, rx, ry, size, tick * .8);
			if (!dark) burn(TUFT, qx, qy, page.past[0], tick * .9 + 2);
			// Tips come loose and go out.
			for (let n = 0; n < 5 && size > 14; n += 1) {
				const life = (tick + n * 5) % 17;
				const dot = life < 3 ? 2 : 1;
				if (life < 7) fill(page.fire[life < 2 ? 3 : life < 5 ? 2 : 1], Math.round(rx + 14 + n * 6 + Math.sin(tick + n) + life * .5), Math.round(ry + 8 - size * (.95 - n * .1) - life * 2), dot, dot);
			}
			if (size > 1.5) return;
			// One ember, which glows with its breath
			const [low, high] = breath(9) || pose.r[1] < -2 ? [2, 3] : [1, 2];
			[[low, 9, 4, 4, 3], [0, 10, 3, 2, 1], [high, 10, 4, 2, 2]].forEach(([tone, dx, dy, ...dots]) => fill(page.fire[tone], rx + dx + dark * 3, ry + dy + dark * 5, ...dots));
		});
		lit(() => {
			within(R.x + 3, 0, R.w - 4, R.y + R.h - 4, () => {
				if (dark) pen.drawImage(art.lamp, rx + 7, ry + 10);
				else head('rapidash', rx, ry, pose.r[2]);
				head('ponyta', qx, qy, pose.p[2]);
			});
			if (pose.straw) straw(rx + 3 + pose.straw[0], ry + 13 + pose.straw[1], pose.straw[2]);
			if (pose.loose) straw(R.x + r + 17, R.y + 2, pose.loose);
			[L, R].forEach(({ low, high, x, y, w, h, door }, side) => {
				pen.drawImage(low, x + 4 + (pose.shake?.[side] || 0), y + h - door);
				const wide = Math.round(high.width * [1, .8, .5, .22, .08, 0][gate - 5]);
				if (wide) pen.drawImage(high, side ? x + w - 4 - wide : x + 4, y + 5, wide, high.height);
			});
			hang(pose.lean, at([-19, -8, 3, 1, 0], pose.drop));
		});
		// The straw shoots across, hits the beam beside the nail and stays there, quivering.
		if (pose.fly !== undefined) {
			const { nail } = page, far = pose.fly;
			straw(Math.round(rx - 4 + (nail.x + 4 - rx) * far), Math.round(ry + 14 + (nail.y - 14 - ry) * far - 40 * far * (1 - far)), far < 1 ? .15 : at([.9, -.2, .7, 0, .5, .2, .35], pose.drop + 1), far < 1 ? 11 : 7);
			if (pose.drop > 1 && pose.drop < 4) [-1, 1].forEach((side) => [[7, -1], [9, 3], [8, 7]].forEach(([dx, dy]) => fill('white', nail.x + side * (dx + pose.drop * 2) - (side < 0), nail.y + dy, 2, 1)));
		}
		moth(rx, ry);
		if (pose.hat) {
			const [air, rise] = pose.hat;
			pen.save();
			pen.translate(Math.round(bx + 12 - Math.sin(air * .35) * 5), Math.round(topL - 17 + rise));
			pen.rotate(Math.floor(air / 2) % 4 * Math.PI / 2);
			pen.drawImage(art.hat, -11, -5);
			pen.restore();
		}
		for (let n = 0; n < pose.spray * 3; n += 1) fill(n % 3 ? paints.ice : 'white', Math.round(rx + 6 - pose.spray * (3 + n * 1.7 % 5)), Math.round(ry + 21 + (n * 2.7 % 9 - 4) * pose.spray * .45 + pose.spray ** 2 * .15), pose.spray < 4 ? 2 : 1);
		// Hay from the loft. Some of it stays on the doors, and none falls in front of the number.
		for (let n = 0; pose.rain > 0 && n < 26; n += 1) {
			const { x, y, w, h, door } = n % 2 ? L : R;
			const fall = pose.rain - 1 - n % 2 * 3 - n * 5 % 11, floor = n % 3 ? 999 : y + h - door - 1;
			const drop = y - 3 + fall * (1.2 + n % 4 * .4) + fall * fall * .07;
			if (fall > 0 && (n % 3 || gate > 9)) straw(x + 3 + (n * n * 13 + n * 29) % (w - (n % 2 && !stacked ? 42 : 12)) + Math.sin(fall * .6 + n) * 2, Math.min(drop, floor), drop < floor ? Math.sin(fall * .5 + n * n) * .7 : 0, 5 + n % 4);
		}
		// The draft blows through the stalls and between the panels, and not over the words.
		pen.save();
		pen.beginPath();
		[L, R].forEach(({ x, y, w, h }) => pen.rect(x, y, w, h));
		if (!stacked) pen.rect(L.x, L.y, L.w + 26, L.h);
		pen.clip();
		for (let n = 0; pose.draft && n < 9; n += 1) {
			const x = L.x - 40 + pose.draft * 26 - n * 31 % 170, y = L.y + 5 + n * 23 % (L.h - 8);
			pen.globalAlpha = n % 3 ? .5 : 1;
			if (n % 3) [[0, 0, 13 - n], [5, 1, 11 - n]].forEach(([dx, dy, w]) => fill(paints.ice, x + dx, y + dy, w));
			else straw(x, y, Math.sin(pose.draft + n) * .5, 6);
			pen.globalAlpha = 1;
		}
		pen.restore();
	}

	// It circles the last flame, goes up to the beam when that is out, and ends on the horseshoe.
	function moth(rx, ry) {
		const { R, nail, sign, tick, mode, gate, art } = page, came = since(75), late = since(90);
		const after = mode === 'done' ? (gate ? tick - page.from - SNEEZE : 99) : -1;
		if (mode !== 'done' && (mode !== 'run' || came < 1)) return;
		const beam = [R.x + (page.L.w > 88 ? 38 : 28), R.y - 4];
		let [from, to, part] = [beam, [nail.x + (sign.width >> 1) - 7, nail.y + 7], (after - 1) / 24];
		if (after < 0) {
			const round = [rx + 12 + Math.cos(tick * .3) * (page.L.w > 88 ? 21 : 14), ry + 3 + Math.sin(tick * .3) * 9];
			[from, to, part] = late > 0 ? [round, beam, late / 6] : [[R.x - (page.L.w > 88 ? 34 : 4), R.y - 14], round, came / 11];
		}
		part = Math.max(0, Math.min(1, part));
		const sits = to === beam || after >= 0 ? part === 1 : false;
		const [x, y] = [0, 1].map((n) => Math.round(from[n] + (to[n] - from[n]) * part + (sits ? 0 : [Math.sin(tick * .5) * 2, Math.sin(tick * .9) * 2 - (after < 0 ? 0 : 40 * part * (1 - part))][n])));
		pen.drawImage(sits ? (tick % 23 < 2 && gate ? art.up : art.sit) : tick % 2 ? art.up : art.down, x, y);
	}

	// ---------- The barn behind the page, in dots of the whole window ----------
	const noise = (n) => ((Math.sin(n * 127.1 + 3.3) * 43758.5453) % 1 + 1) % 1;
	function boards(x0, x1, y0, y1, shade, seed) {
		for (let x = x0, n = seed; x < x1; n += 1) {
			const wide = 9 + Math.floor(noise(n) * 5), tone = shade + noise(n + .5) * .13 - .06, right = x + wide - 2;
			dab('wood', tone, x, y0, wide - 1, y1 - y0);
			dab('wood', tone + .1, right, y0, 1, y1 - y0);
			dab('wood', tone - .09, x, y0, 1, y1 - y0);
			dab('wood', -.93, x + wide - 1, y0, 1, y1 - y0);
			for (let k = 0, y = y0 + noise(n + .1) * 20; y < y1; k += 1) {
				const high = 5 + Math.floor(noise(n * 3 + k) * 18);
				dab('wood', tone - .08, x + 2 + Math.floor(noise(n + k * .37) * (wide - 5)), Math.round(y), 1, Math.min(high, y1 - Math.round(y)));
				y += high * (.5 + noise(n + k * .71));
			}
			for (let k = 0, y = y0 + 12 + noise(n + .3) * 90; y < y1 - 8; k += 1, y += 60 + noise(n + k + .9) * 90) {
				const joint = Math.round(y);
				if (noise(n + k * .19) > .55) [[-.2, 1, 0, 3, 5], [-.34, 2, 1, 1, 3], [-.12, 1, -1, 3, 1]].forEach(([darker, dx, dy, w, h]) => dab('wood', tone + darker, x + dx + 1, joint + dy + 9, w, h));
				else [[-.9, 0, 0, wide - 1, 1], [tone + .12, 0, 1, wide - 1, 1], [-.95, 2, -3, 1, 1], [-.95, wide - 4, -3, 1, 1], [-.95, 2, 4, 1, 1], [-.95, wide - 4, 4, 1, 1]].forEach(([to, dx, dy, w, h]) => dab('wood', to, x + dx, joint + dy, w, h));
			}
			x += wide;
		}
	}
	// Planks that run towards the player from a point behind the wall
	function planking(g) {
		const { W, H, fy } = g, eye = fy - 150, middle = W * .52;
		for (let y = fy; y < H; y += 1) {
			const scale = (y - eye) / 150, near = (y - fy) / (H - fy);
			for (let n = -Math.ceil(W / 24); n <= W / 24; n += 1) {
				const x = Math.round(middle + n * 13 * scale), wide = Math.round(middle + (n + 1) * 13 * scale) - x;
				if (x > W || x + wide < 0) continue;
				const part = Math.floor((y - fy + noise(n) * 70) / (34 + noise(n + .2) * 30)), first = Math.floor((y - 1 - fy + noise(n) * 70) / (34 + noise(n + .2) * 30)) !== part;
				const tone = -.2 + noise(n * 5 + part) * .14 - .07 - (y < fy + 3 ? .4 - (y - fy) * .12 : 0);
				dab('wood', first ? -.85 : tone, x, y, wide, 1);
				if (!first) { dab('wood', -.82, x, y, 1, 1); dab('wood', tone + .09, x + wide - 1, y, 1, 1); }
				if (noise(n * 7 + Math.floor((y + n * 11) / 7)) > .45) dab('wood', tone - .1, x + 3 + Math.floor(noise(n * 7 + Math.floor((y + n * 11) / 7) + .5) * (wide - 6)), y, 1 + Math.round(near), 1);
				if (!first && (y - fy + noise(n) * 70) % (34 + noise(n + .2) * 30) > 2 && (y - fy + noise(n) * 70) % (34 + noise(n + .2) * 30) < 4) [3, wide - 4].forEach((dx) => dab('wood', -.9, x + dx, y, 1 + Math.round(near), 1));
			}
		}
	}
	function beam(x, y, w, h) {
		[[-.85, 0, 0, w, h + 1], [.05, 0, 1, w, h - 2], [.36, 0, 0, w, 1], [.16, 0, 1, w, 1], [-.22, 0, h - 2, w, 2]].forEach(([shade, dx, dy, ...size]) => dab('wood', shade, x + dx, y + dy, ...size));
		for (let k = 4; k < w - 8; k += 11 + Math.floor(noise(k + y) * 14)) dab('wood', -.1, x + k, y + 2 + Math.floor(noise(k) * (h - 4)), 4 + Math.floor(noise(k + .4) * 9), 1);
	}
	function post(x, y, w, h) {
		[[-.88, -1, w + 2], [.02, 0, w], [-.24, 0, 2], [.2, w - 2, 1], [.42, w - 1, 1]].forEach(([shade, dx, wide]) => dab('wood', shade, x + dx, y, wide, h));
		for (let k = 5; k < h - 8; k += 9 + Math.floor(noise(k + x) * 12)) dab('wood', -.12, x + 2 + Math.floor(noise(k + .3) * (w - 4)), y + k, 1, 4 + Math.floor(noise(k + .6) * 12));
	}
	// A brace between a post and a beam, down to the right (1) or to the left (-1)
	function brace(x, y, size, way) {
		for (let row = 0; row < size; row += 1) {
			const left = Math.round(x + (way > 0 ? size - row : row - size) - (way > 0 ? 0 : 6));
			[[-.86, -1, 8], [0, 0, 6], [.3, 5, 1], [-.22, 0, 1]].forEach(([shade, dx, wide]) => dab('wood', shade, left + dx, y + row, wide, 1));
		}
	}
	const blade = (x, y, slope, length, tone) => { for (let k = 0; k < length; k += 1) dab('straw', tone + (k === length - 1 ? .12 : 0), Math.round(x + k), Math.round(y - k * slope)); };
	// A heap of straw: five tones from the lower left to the upper right, and blades that lie down its slopes
	function heap(left, base, w, h, seed = 1, flat = 2.3, light = 0) {
		const top = (x) => h * Math.max(0, 1 - Math.abs(x / w * 2 - 1) ** flat) ** .8 * (.94 + .04 * Math.sin(x * .083 + seed * 2) + .03 * Math.sin(x * .19 + seed)) + (Math.sin(x * .61 + seed) + Math.sin(x * 1.7)) * .7;
		const tone = (x, up) => light - .6 + up * .42 + x / w * .16 + Math.max(-.12, Math.min(.12, (top(x - 4) - top(x + 4)) * .02));
		for (let x = 0; x < w; x += 1) for (let y = 1, high = Math.round(top(x)); y <= high; y += 1) dab('straw', y < 3 ? -.8 : Math.round((tone(x, y / high) + DITHER[(y & 3) * 4 + (x & 3)] * .1) * 8) / 8, left + x, base - y);
		for (let n = 0; n < w * h * .055 + w * .5; n += 1) {
			const x = noise(n + seed) * w, high = top(x), up = noise(n * 1.7 + seed * 3) ** .75;
			if (high < 3) continue;
			const slope = Math.max(-1.3, Math.min(1.3, (top(x + 5) - top(x - 5)) / 10)) * (.4 + up * .6) + noise(n + .6) * .8 - .4;
			blade(left + x - 4, base - high * up, slope, 5 + noise(n + .8) * 6, tone(x, up) + (noise(n * 2.3) > .4 ? .22 : -.2));
		}
		for (let x = 2; x < w; x += 5 + noise(x) * 9) blade(left + x - 2, base - top(x) + 1, (noise(x + seed) - .4) * 1.8, 3 + noise(x + .5) * 5, tone(x, 1) + .15);
	}
	function bale(x, base, w, h) {
		const deep = 7;
		dab('straw', -.85, x - 1, base - h - 1, w + 2, h + 2);
		dab('straw', -.18, x, base - h, w, h);
		for (let n = 0; n < w * h * .22; n += 1) blade(x + noise(n + x) * (w - 5), base - 1 - noise(n * 1.3 + x) * (h - 2), (noise(n + .3) - .5) * .5, 3 + noise(n + .7) * 3, -.42 + noise(n * 1.9) * .5 + n / w / h * .3);
		for (let row = 0; row < deep; row += 1) { const left = x + 8 - row - 1; dab('straw', -.85, left - 1, base - h - deep + row, w + 2 - 0, 1); dab('straw', .22, left, base - h - deep + row, w, 1); }
		for (let n = 0; n < w * .9; n += 1) blade(x + 7 + noise(n + x + 9) * (w - 9), base - h - 1 - noise(n + .4) * (deep - 2), (noise(n + .8) - .5) * .3, 4, noise(n * 1.7) * .5);
		[.24, .72].forEach((part) => {
			const at = Math.round(x + w * part);
			dab('straw', -.72, at - 1, base - h, 3, h);
			dab('fighting', -.3, at, base - h, 1, h);
			for (let row = 0; row < deep; row += 1) dab('fighting', -.05, at + 7 - row, base - h - deep + row, 1, 1);
		});
	}
	// Outside: a sky in four tones, stars and a moon, hills and a fence. By `day` it has another color.
	function outside(x, y, w, h, day) {
		const { water } = paints, sky = [.8, .73, .64, .52].map((share) => (day ? mix(paints[day], 'white', 1 - share) : mix(mix(water, paints.dragon, .35), 'black', share)));
		for (let row = 0; row < h; row += 1) for (let column = 0; column < w; column += 1) fill(sky[Math.max(0, Math.min(3, Math.floor(row / h * 4.6 + DITHER[(row & 3) * 4 + (column & 3)])))], x + column, y + row);
		for (let n = 0; !day && n < w * h / 90; n += 1) fill(noise(n + 4) > .7 ? 'white' : paints.ice, x + Math.floor(noise(n) * w), y + Math.floor(noise(n + .5) * h * .6));
		const moonX = x + w - 11, moonY = y + 17;
		for (let row = -7; row <= 7; row += 1) { const half = Math.round(Math.sqrt(54 - row * row)); if (half && day !== 'steel') { fill(day ? paints.electric : paints.moon, moonX - half, moonY + row, half * 2 + 1); } }
		if (!day) [[-3, -3, 3, 2], [2, 1, 2, 2], [-4, 3, 2, 1], [0, 5, 3, 1], [1, -5, 2, 1]].forEach(([dx, dy, ...size]) => fill(paints.crater, moonX + dx, moonY + dy, ...size));
		const hill = day ? mix(paints.grass, water, .5) : mix(mix(water, paints.dragon, .4), 'black', .86), grass = day ? paints.grass : mix(mix(paints.grass, water, .5), 'black', .74);
		for (let column = 0; column < w; column += 1) {
			fill(hill, x + column, y + h - 25 - Math.round(Math.sin(column * .09 + 1) * 5), 1, 40);
			const blades = Math.round(noise(column) * 3);
			fill(grass, x + column, y + h - 10 - blades, 1, 10 + blades);
			if (column % 9 < 2) fill(hill, x + column, y + h - 20, 1, 11);
		}
		[17, 13].forEach((up) => fill(hill, x, y + h - up, w, 2));
	}
	function cobweb(x, y, size, way) {
		pen.globalAlpha = .34;
		const spokes = [.02, .4, .85, 1.25, 1.55];
		const point = (angle, far) => [x + way * Math.cos(angle) * far, y + Math.sin(angle) * far];
		const line = ([x0, y0], [x1, y1]) => { const steps = Math.ceil(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0))); for (let k = 0; k <= steps; k += 1) pen.fillRect(Math.round(x0 + (x1 - x0) * k / steps), Math.round(y0 + (y1 - y0) * k / steps), 1, 1); };
		pen.fillStyle = 'white';
		spokes.forEach((angle, n) => line(point(angle, 0), point(angle, size * (1 - n % 2 * .16))));
		[.3, .52, .74, .93].forEach((far) => spokes.slice(1).forEach((angle, n) => {
			const [from, to] = [point(spokes[n], size * far * (1 - n % 2 * .16)), point(angle, size * far * (1 - (n + 1) % 2 * .16))];
			const sag = [(from[0] + to[0]) / 2 - way * size * .05, (from[1] + to[1]) / 2 - size * .05];
			line(from, sag); line(sag, to);
		}));
		pen.globalAlpha = 1;
	}
	function door({ x, w, y, h, leaf }, day) {
		within(x, y, w, h, () => outside(x, y, w, h, day));
		[[x - 5, y - 5, 5, h + 5], [x + w, y - 5, 5, h + 5]].forEach((side) => post(...side));
		beam(x - 7, y - 9, w + 14, 8);
		// The leaf stands open into the night, so it gets lower and narrower towards its edge.
		for (let column = 0; column < leaf; column += 1) {
			const cut = Math.round(column * .2), plank = Math.floor(column / 5);
			dab('wood', column % 5 === 4 ? -.86 : -.42 + plank * .05, x + column, y + cut, 1, h - cut - Math.round(column * .1));
			[.12, .8].forEach((part) => [[.05, 0], [-.05, 1], [-.1, 2], [-.1, 3], [-.7, 4]].forEach(([shade, row]) => dab('wood', shade, x + column, Math.round(y + cut + (h - cut * 1.5) * part) + row)));
			dab('wood', -.12, x + column, Math.round(y + 14 + cut * .4 + (h - 34) * column / leaf), 1, 4);
		}
		dab('wood', .2, x + leaf - 1, y + Math.round(leaf * .2), 1, h - Math.round(leaf * .3));
	}
	function ladder(x, top, base) {
		const slant = 10, high = base - top;
		for (let row = 0; row < high; row += 1) {
			const left = Math.round(x - slant * row / high);
			if (row % 11 === 6) [[.28, 0], [0, 1], [-.75, 2]].forEach(([shade, down]) => dab('wood', shade, left + 2, top + row + down, 13, 1));
			[0, 14].forEach((side) => [[-.85, -1, 5], [.04, 0, 3], [.34, 2, 1]].forEach(([shade, dx, wide]) => dab('wood', shade, left + side + dx, top + row, wide, 1)));
		}
	}

	// A coil of rope and a horse's collar on their pegs, a fork in the hay, and a mouse at home
	function ring(x, y, w, h, thick, name, tones) {
		for (let row = -h; row <= h; row += 1) for (let column = -w; column <= w; column += 1) {
			const far = Math.hypot(column / w, row / h), inner = Math.hypot(column / (w - thick), row / (h - thick));
			if (far <= 1 && inner >= 1) dab(name, far > .9 || inner < 1.14 ? -.8 : tones[Math.max(0, Math.min(tones.length - 1, Math.floor((column / w - row / h + 1.4) / 2.8 * tones.length)))], x + column, y + row);
		}
	}
	function tack(g) {
		const { labels, controls, talk, stack } = g, left = labels + 32, right = controls - 32, y = talk.b + 24;
		[[left, 11, 14, 5], [left + 1, 8, 11, 3]].forEach(([x, w, h, thick]) => ring(x, y, w, h, thick, 'straw', [-.55, -.35, -.15, .05]));
		dab('straw', -.4, left - 4, y + 13, 2, 12); dab('straw', -.1, left - 3, y + 13, 1, 12);
		ring(right, y + 3, 12, 18, 6, 'mud', [-.6, -.42, -.2, .05]);
		ring(right, y + 3, 8, 14, 2, 'steel', [-.4, -.2, .1, .3]);
		[[left, y - 15], [right, y - 17]].forEach(([x, top]) => [[-.85, -2, 5, 4], [.1, -1, 3, 2], [.4, 0, 2, 1]].forEach(([shade, dx, w, h]) => dab('wood', shade, x + dx, top, w, h)));
		// The fork: its handle leans out of the hay.
		for (let k = 0; k < 64; k += 1) [[-.85, -1, 5], [.02, 0, 3], [.36, 2, 1]].forEach(([shade, dx, w]) => dab('wood', shade, Math.round(stack.x + 14 + k * .42) + dx, stack.y - stack.h * .86 + k, w, 1));
		[[-.85, -4, -3, 11, 5], [.08, -3, -2, 9, 3], [.36, -3, -2, 9, 1]].forEach(([shade, dx, dy, w, h]) => dab('wood', shade, stack.x + 14 + dx, Math.round(stack.y - stack.h * .86) + dy, w, h));
	}

	// Everything that stands still
	function buildRoom(g) {
		const { W, H, side, l, r, fy, beamY, beamH, loft, gate } = g;
		page.stack = draw(W, H, () => {
			const { x, y, w, h } = g.stack;
			if (g.wide || g.mid) [[.02, .5, .55, 3, -.06], [.5, .48, .5, 7, -.02], [.17, .64, 1, 2, 0], [.3, .42, .42, 5, -.03], [0, .4, .3, 9, .02], [.56, .42, .28, 4, .06]].forEach(([from, wide, high, seed, light]) => heap(Math.round(x + w * from), y, Math.round(w * wide), h * high, seed, 2, light));
		});
		// The haystack has a long shadow of its own.
		page.still = draw(W, H, () => { pen.transform(1, 0, 1.2, -.13, g.stack.x, g.stack.y); pen.drawImage(page.stack, -g.stack.x, -g.stack.y); });
		return draw(W, H, () => {
			boards(0, W, 0, fy, -.46, 1);
			planking(g);
			// The roof: rafters behind the title, lost in the dark
				beam(Math.max(0, g.postL), beamY, W, beamH);
			if (side) {
				door(gate);
				beam(0, loft, g.postL, 9);
				dab('black', -.5, 0, loft + 10, g.postL, 4);
			}
			post(g.postL, 0, g.postW, H);
			post(g.postR, 0, g.postW, H);
			[[g.postL + g.postW, beamY + beamH, 16, 1], [g.postR, beamY + beamH, 16, -1]].forEach((part) => (g.wide || g.mid) && brace(...part));
			if (side) {
				heap(-14, loft + 1, g.postL * .86, 36, 5, 2);
				ladder(g.postL - 22, loft - 20, fy + 34);
				cobweb(0, loft + 14, 20, 1);
			}
			if (g.wide || g.mid) {
				bale(r - 34, g.perch + 30, 54, 24);
				if (g.wide) bale(l - 6, fy + 26, 44, 20);
				[g.cast.herdier, g.cast.miltank, side && g.late, ...g.cast.wooloo].forEach((bed) => bed && heap(Math.round(bed[0]) - 52, bed[1] + 2, 104, 9, bed[0], 1.5, .04));
				if (g.wide) tack(g);
				pen.drawImage(page.stack, 0, 0);
				for (let n = 0; n < W * (H - fy) / 420; n += 1) blade(noise(n + 50) * W, fy + 6 + noise(n + 51.5) * (H - fy - 6), noise(n + .77) - .5, 4 + noise(n) * 5, noise(n + .1) * .4 - .35);
			}
		});
	}

	// ---------- Who lives there ----------
	// Pictures of the player's, twice as large with smooth edges, or as they are for the small ones and
	// in a folded window. Every number is a place in the picture: boxes for the eyes, the mouth and the
	// head, dots of its skin and its darkest line, where each foot begins, and what is not drawn at all.
	// `legs` is how many rows they fold away to lie down. Then they spread, and lay out the paws, hooves or
	// tail in `more`: a drawing, where it goes, and for each letter the place whose color it takes (k is ink).
	const BARN = {
		miltank: { number: 241, crop: [21, 25, 54, 47], size: 2, legs: 0, eyes: [[41, 34, 4, 4], [34, 34, 1, 2]], skin: [42, 38], ink: [41, 36], mouth: [34, 41, 6, 5], head: [[28, 25, 31, 20], [35, 45, 16, 1], [35, 46, 14, 1], [36, 47, 12, 1], [36, 48, 9, 1], [39, 49, 5, 1]], hole: [[28, 25, 31, 20]] },
		wooloo: { number: 831, crop: [25, 30, 41, 40], size: 2, legs: 5, spread: 4, eyes: [[41, 44, 4, 5]], skin: [38, 46], ink: [38, 53], mouth: [35, 49, 6, 5], head: [],
			more: [['..kkkkk. .kpoook. kppookk. .kkkkk..', 33, 62, { p: [40, 66], o: [40, 64] }]] },
		herdier: { number: 507, crop: [21, 21, 51, 53], size: 2, legs: 12, fold: [57, 31, 12, 15], feet: [21, 32, 40], behind: [23, 22], eyes: [[26, 41, 3, 3], [34, 42, 4, 4]], skin: [32, 38], ink: [28, 47], mouth: [26, 48, 7, 5], head: [[21, 21, 27, 26], [21, 47, 19, 8]], hole: [[21, 21, 27, 26], [21, 47, 19, 5]],
			more: [['...bbbbbbbbbbbb .bboorrrrrrrrrr booorrrrrrrrrrr bobobrrrrrrrrrr .bbbbkkkkkkkkkk', 19, 56, { b: [39, 62], o: [38, 70], r: [41, 61] }], ['...bbbbbbbbbbbbbbbbbbbbb .bboorrrrrrrrrrrrrrrrrrk booorrrrrrrrrrrrrrrrrrrk bobobrrrrrrrrrrrrrrrrrk. .bbbbkkkkkkkkkkkkkkkkkk..', 13, 60, { b: [39, 62], o: [38, 70], r: [41, 61] }],
				['...................kkkk.. ...............kkkkvvvdk. ...........kkkkvvvvvvvddk .......kkkkvvvvvvvvvvvddk ..kkkkkvvvvvvvvvvvvvvdddk .kvvvvvvvvvvvvvvvvvdddddk kvvvvvvvvvddvvvvdddddddk. kkvvvddddddddddddddkkkk.. ..kkkkkkkkkkkkkkkkkk.....', 49, 57, { v: [45, 51], d: [60, 57] }]] },
		lechonk: { number: 915, crop: [28, 32, 39, 32], size: 2, legs: 4, spread: 2, feet: [15, 25], eyes: [[42, 47, 6, 5]], skin: [44, 56], ink: [44, 47], mouth: [0, 0, 0, 0], head: [],
			more: [['..kkkkkkkk. .kpgggggggk kpqggggggdk kpqkgggdddk .kkkkkkkkk.', 30, 57, { p: [48, 62], q: [37, 61], g: [50, 40], d: [58, 55] }]] },
		skitty: { number: 300, crop: [25, 27, 46, 40], size: 1, legs: 3, feet: [16], drop: [[56, 28, 1, 5], [57, 27, 14, 27], [52, 51, 11, 11]], eyes: [[31, 47, 3, 3], [38, 47, 5, 3]], skin: [36, 48], ink: [39, 48], mouth: [35, 51, 3, 3], head: [[25, 32, 32, 23]], hole: [[25, 32, 32, 21]] },
		torchic: { number: 255, crop: [36, 27, 25, 43], size: 1, legs: 6, spread: 2, eyes: [[36, 46, 3, 4], [47, 45, 4, 6]], skin: [44, 47], ink: [36, 47], mouth: [0, 0, 0, 0], head: [] },
		rowlet: { number: 722, crop: [33, 30, 30, 35], size: 1, legs: 5, behind: [33, 30], eyes: [[39, 37, 4, 6], [49, 38, 4, 6]], skin: [38, 40], ink: [39, 39], mouth: [0, 0, 0, 0], head: [[33, 30, 30, 17]], hole: [[33, 30, 30, 14]] },
	};
	const SIDE = 14;  // Room beside somebody who lies down, for paws and tails
	// Every dot becomes four, and corners are filled in, so a small picture grows without blocks (Scale2x).
	function double(picture) {
		const { width: w, height: h } = picture;
		const from = new Uint32Array(picture.getContext('2d').getImageData(0, 0, w, h).data.buffer);
		const target = canvas(w * 2, h * 2), data = target.createImageData(w * 2, h * 2), to = new Uint32Array(data.data.buffer);
		const one = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : from[y * w + x]);
		for (let y = 0, n = 0; y < h; y += 1) for (let x = 0; x < w; x += 1, n += 1) {
			const [up, right, left, down] = [one(x, y - 1), one(x + 1, y), one(x - 1, y), one(x, y + 1)], corner = up !== down && left !== right;
			const place = (y * w * 2 + x) * 2;
			to[place] = corner && left === up ? up : from[n];
			to[place + 1] = corner && up === right ? right : from[n];
			to[place + w * 2] = corner && down === left ? left : from[n];
			to[place + w * 2 + 1] = corner && right === down ? right : from[n];
		}
		target.putImageData(data, 0, 0);
		return target.canvas;
	}
	const oval = (paint, x, y, w, h) => { for (let row = 0; row < h; row += 1) { const cut = Math.round((1 - Math.sqrt(1 - ((row + .5) / h * 2 - 1) ** 2)) * w / 2); fill(paint, x + cut, y + row, w - cut * 2); } };
	const large = (name) => (BARN[name].size === 2 && page.g.side ? 2 : 1);
	const grown = (name, picture) => (large(name) === 2 ? double(picture) : picture);
	const spot = (name, [x, y]) => page.faces[[name, x, y]] ??= (() => { const one = canvas(1, 1); one.drawImage(BARN[name].image, -x, -y); return one.createPattern(one.canvas, 'repeat'); })();
	// A face is the picture with other eyes: up, squint, shut, wide or ahead (looking back or forward), cross, yawn, bark
	function faced(name, face) {
		const { image, back, behind, crop: [cx, cy, w, h], eyes, skin, ink, mouth, drop = [] } = BARN[name];
		return page.faces[`${name} ${face}`] ??= draw(w, h, () => {
			const from = face === 'back' ? [back, ...behind] : [image, cx, cy];
			pen.drawImage(from[0], -from[1], -from[2]);
			drop.forEach(([x, y, ...size]) => pen.clearRect(x - cx, y - cy, ...size));
			if (face === 'up' || face === 'back') return;
			const [plain, dark] = [skin, ink].map((place) => spot(name, place));
			eyes.forEach(([left, top, wide, high]) => {
				const x = left - cx, y = top - cy, low = y + (high >> 1);
				if (['wide', 'ahead', 'cross', 'bark'].includes(face)) {
					if (wide < 2) { fill(dark, x, y - 2, 2, 5); fill('white', x, y - 1, face === 'cross' ? 2 : 1, 3); fill('black', x + (face === 'cross'), y, 1, 2); return; }  // An eye at the edge of the face
					oval(dark, x - 1, y - 1, wide + 2, high + 2);
					oval('white', x, y, wide, high);
					if (high > 4) fill(paints.steel, x + 1, y, wide - 2);
					fill('black', x + (face !== 'wide' ? +(wide > 4) : wide > 3 ? wide - 2 : 2), y + (wide > 3) + (face === 'cross'), wide > 3 ? 2 : 1, 2);
					return;
				}
				if (wide < 2) { fill(plain, x, y, wide, high); return; }
				if (face === 'squint') { fill(plain, x, y, wide, low - y); fill(dark, x, low, wide); return; }
				fill(plain, x, y, wide, high);
				if (face === 'yawn') { fill(dark, x, low + 1, wide); fill(dark, x + 1, low, wide - 2); } else { fill(dark, x, low, wide); fill(plain, x + 1, low, wide - 2); fill(dark, x + 1, low + 1, wide - 2); }
			});
			if (face === 'yawn' || face === 'bark') {
				const [x, y, wide, high] = [mouth[0] - cx, mouth[1] - cy, mouth[2], mouth[3]];
				oval(dark, x - 1, y - 1, wide + 2, high + 2);
				oval(paints.throat, x, y, wide, high);
				fill(paints.fairy, x + 1, y + high - 2, wide - 2, 2);
			}
		}, true);
	}
	// Lying down it spreads towards the floor, and the dark line goes on below it with round ends.
	function lying(name, face) {
		const { crop: [cx, cy, w, h], legs, ink, head, hole = head, fold, spread = 0, more = [] } = BARN[name], base = h - legs, one = faced(name, face);
		return page.faces[`${name} ${face} lying`] ??= draw(w + SIDE * 2, base + 6, () => {
			const clear = ([x, y, ...size]) => pen.clearRect(x - cx + SIDE, y - cy, ...size);
			for (let row = 0; row < base; row += 1) { const out = Math.round(spread * Math.max(0, row / base * 2 - 1) ** 2); pen.drawImage(one, 0, row, w, 1, SIDE - out, row, w + out * 2, 1); }
			if (fold) { clear(fold); [[0, 0, 5], [5, 1, 3]].forEach(([dx, dy, across]) => fill(spot(name, ink), fold[0] - cx + SIDE + dx, fold[1] + fold[3] - cy + dy, across)); }
			const { data } = pen.getImageData(0, 0, w + SIDE * 2, base), wide = w + SIDE * 2, solid = (x, y) => y < base && data[(y * wide + x) * 4 + 3] > 99;
			[3, 2, 1, 1].forEach((cut, up) => {
				const row = base - 1 - up, filled = [...Array(wide).keys()].filter((x) => solid(x, row));
				[...filled.slice(0, cut), ...filled.slice(-cut)].forEach((x) => { data[(row * wide + x) * 4 + 3] = 0; pen.clearRect(x, row, 1, 1); });
			});
			for (let y = base - 4; y < base; y += 1) for (let x = 1; x < wide - 1; x += 1) if (solid(x, y) && !(solid(x, y + 1) && solid(x - 1, y) && solid(x + 1, y))) fill(spot(name, ink), x, y);
			hole.forEach(clear);
			more.forEach(([art, x, y, places]) => art.split(' ').forEach((row, down) => [...row].forEach((tone, n) => { if (tone !== '.') fill(tone === 'k' ? spot(name, ink) : spot(name, places[tone]), x - cx + SIDE + n, y - cy + down); })));
		}, true);
	}
	// One part of it: the head, the legs, the rest, or all of it lying down
	function piece(name, face, part) {
		return page.parts[[name, face, part]] ??= (() => {
			if (part === 'lying') return grown(name, lying(name, face));
			const { crop: [cx, cy, w, h], legs, head, hole = head } = BARN[name], size = large(name), whole = grown(name, faced(name, face));
			return draw(w * size, h * size, () => {
				const boxes = (part === 'head' ? head : face === 'back' ? [] : hole).map(([x, y, wide, high]) => [(x - cx) * size, (y - cy) * size, wide * size, high * size]);
				if (part === 'head') return boxes.forEach((box) => pen.drawImage(whole, ...box, ...box));
				pen.drawImage(whole, 0, 0);
				if (part === 'legs') return pen.clearRect(0, 0, 999, (h - legs) * size);
				pen.clearRect(0, (h - legs) * size, 999, 999);
				boxes.forEach((box) => pen.clearRect(...box));
			});
		})();
	}
	// `sink` folds the legs or, below zero, stretches them to its toes, and in the end it lies. `grow` makes
	// the body taller, `step` lifts one foot after the other, and hx and hy move the head, `mind` turns it.
	function resident(name, { x, y, flip = false, face = 'up', lie = false, sink = 0, grow = 0, plump = 0, hx = 0, hy = 0, step = null, mind = null }) {
		const { crop: [, cy, w, h], legs, feet = [], head } = BARN[name], size = large(name);
		const wide = w * size, fold = legs * size, high = h * size - fold, left = -Math.round(wide / 2), down = Math.round(Math.min(sink, fold)), tall = Math.round(high + grow);
		const look = flip && face === 'wide' ? 'ahead' : face, stamp = (part, ...where) => pen.drawImage(piece(name, part === 'head' && mind ? mind.face : look, part), ...where);
		pen.save();
		pen.translate(Math.round(x), Math.round(y));
		if (flip) pen.scale(-1, 1);
		const top = (lie ? 0 : down - fold) - tall, neck = head.length ? (head[0][1] + head[0][3] - cy) * size / high : 0;
		if (lie) {
			const { width, height } = piece(name, look, 'lying');
			stamp('lying', 0, 0, width, height, left - SIDE * size - (plump >> 1), top, width + plump, Math.round(height * tall / high));
		} else {
			if (fold > down) [0, ...feet].forEach((foot, n) => {
				const from = foot * size, across = (feet[n] ?? w) * size - from, lift = step === null ? 0 : Math.round(Math.max(0, Math.sin(step + n * Math.PI)) * 1.6 * size);
				stamp('legs', from, high, across, down < 0 ? fold : fold - down, left + from, down - fold - lift, across, fold - down);
			});
			stamp('body', 0, 0, wide, high, left - (plump >> 1), top, wide + plump, tall);
		}
		// The head goes up with the neck, not with the top of the back.
		if (head.length && face !== 'back') {
			if (mind?.flip) pen.scale(-1, 1);
			stamp('head', 0, 0, wide, h * size, left + Math.round(hx), top + Math.round(hy + grow * neck), wide, h * size);
		}
		pen.restore();
	}
	// Without pictures there is a pile of straw with a pair of eyes in it. It does whatever they would do.
	function nest(name, { x, y, face, sink = 0, grow = 0, hx = 0 }) {
		const { crop: [, , w, h] } = BARN[name], size = large(name), wide = w * size, high = Math.round(h * size * .62);
		const pile = page.parts[`${name} pile`] ??= draw(wide, high, () => { heap(0, high, wide, high - 3, w, 2); [[-.8, 0], [-.93, 1]].forEach(([shade, by]) => { pen.globalAlpha = -shade; oval('black', Math.round(wide * .22) + by, Math.round(high * .36) + by, Math.round(wide * .56) - by * 2, Math.round(high * .4) - by * 2); pen.globalAlpha = 1; }); });
		const wild = ['wide', 'cross', 'bark'].includes(face), eye = wild ? 'wide' : { squint: 'slit', shut: 'lid', yawn: 'lid' }[face] || 'stare', big = size === 2 ? (page.parts[`${eye} eye`] ??= double(page.art[eye])) : page.art[eye];
		const tall = Math.round(high + grow - sink / 2), left = Math.round(x - wide / 2), top = Math.round(y) - tall;
		pen.drawImage(pile, 0, 0, wide, high, left, top, wide, tall);
		[-8, 1].forEach((side) => {
			const ex = Math.round(x + hx + side * size), ey = top + Math.round(high * .56 - 3.5 * size);
			pen.drawImage(big, ex, ey);
			if (wild) fill('black', ex + 4 * size, ey + 2 * size, 2 * size, 2 * size);
		});
	}
	// Skitty's tail is one rope of dots from behind it to the three beads, whatever it does with it.
	const TAIL = [[[2, -8], [7, -8], [11, -11], [12, -16], [13, -23], [14, -31]], [[2, -9], [8, -8], [14, -6], [19, -6], [24, -9], [27, -15]], [[3, -9], [9, -7], [12, -3], [7, 0], [0, -1], [-13, -5]]];
	function plume(x, y, over, sway, wild) {
		const points = TAIL[0].map((_, n) => [0, 1].map((axis) => glide(TAIL.map((pose) => pose[n][axis]), over * 2) + (axis ? 0 : sway * (n / 5) ** 2)));
		const along = (u) => [0, 1].map((axis) => glide(points.map((point) => point[axis]), u * 5) + [x, y][axis]);
		const [end, before] = [along(1), along(.9)], away = Math.atan2(end[1] - before[1], end[0] - before[0]);
		[-.75, 0, .75].forEach((turn) => {
			const [bx, by] = [0, 1].map((axis) => end[axis] + [Math.cos, Math.sin][axis](away + turn) * (6 + wild));
			for (let k = 0; k < 5; k += 1) fill(spot('skitty', [52, 60]), Math.round(end[0] + (bx - end[0]) * k / 5), Math.round(end[1] + (by - end[1]) * k / 5));
			fill(spot('skitty', [54, 58]), Math.round(bx) - 1, Math.round(by) - 1, 3, 3);
			fill(spot('skitty', [57, 31]), Math.round(bx) - 1, Math.round(by) - 1, 2, 2);
		});
		// Every hair on end
		for (let n = 0; wild > .5 && n < 14; n += 1) {
			const [px, py] = along(.56 + Math.floor(n / 2) * .07), turn = away + (n % 2 ? 1.25 : -1.25);
			for (let k = 0; k < 6 + wild * 1.5; k += 1) fill(spot('skitty', k > 5 + wild / 2 ? [58, 46] : [62, 49]), Math.round(px + Math.cos(turn) * k), Math.round(py + Math.sin(turn) * k), 2, 1);
		}
		// First the dark edge all along, then the colors: a thin tan stem, and from its middle on a pink plume
		[[1, [52, 60], [58, 46]], [0, [53, 59], [62, 49]], [-1.6, null, [61, 40]]].forEach(([more, stem, pink], layer) => {
			for (let k = 0; k <= 44; k += 1) {
				const u = k / 44, thick = u < .5 ? 0 : 4.3 * Math.sin((u - .5) / .5 * Math.PI * .84 + .32) ** .7 + wild * .5, [px, py] = along(u), r = (u < .5 ? 1 : thick) + more;
				if (r < .6 || (u < .5 && !stem)) continue;
				oval(spot('skitty', u < .5 ? stem : pink), Math.round(px - r) - (layer > 1), Math.round(py - r) - (layer > 1), Math.round(r * 2), Math.round(r * 2));
			}
		});
	}
	// Torchic with every feather on end: a ball with a ragged edge behind its face
	function puff(x, y, size) {
		const [edge, dark, light, pale] = [[36, 47], [45, 55], [45, 40], [42, 43]].map((place) => spot('torchic', place));
		for (let row = -size - 4; row <= size + 2; row += 1) for (let column = -size - 4; column <= size + 4; column += 1) {
			const angle = Math.atan2(row, column), spike = Math.abs((angle / Math.PI * 11 + 22) % 1 - .5) * 2, far = Math.hypot(column, row) - spike * size * .16;
			if (far > size) continue;
			const up = (column - row) / size, fringe = (Math.abs(column) + 40) % 7 < 2 && (row + (Math.abs(column) >> 2) + 40) % 8 < 2;
			fill(far > size - 1.4 ? edge : fringe || up < -.75 ? dark : up > 1 && !fringe ? pale : light, Math.round(x) + column, Math.round(y) + row);
		}
	}

	// ---------- Light over the barn ----------
	// How far every dot is from the mane, and what stands between them. From this, one pass gives the
	// light on the walls and the floor. Whoever stands in the room gets a light of their own in stand().
	function plan() {
		const box = (part) => { const { left, top, right, bottom } = (part.at ? document.querySelector(part) : part).getBoundingClientRect(); return { x: Math.round(left / 2), y: Math.round(top / 2), r: Math.round(right / 2), b: Math.round(bottom / 2) }; };
		const scrolled = Math.round(document.querySelector('.content-scroll').scrollTop / 2);
		const W = Math.ceil(innerWidth / 2) + 1, H = Math.ceil(innerHeight / 2) + 1;
		const [bar, talk, rows, offer, own] = ['.sidebar', '#update-dialogue', '#channel-settings', '.side.offer:not([hidden])', '.side:not(.offer, [hidden])'].map((part) => { const { x, y, r, b } = box(part); return { x, y: y + scrolled, r, b: b + scrolled }; });
		const nav = box('.sidebar-nav > :last-child'), side = bar.b > H / 2 ? bar.r : 0;
		const words = [...document.querySelectorAll('#channel-settings .px-name')].map(box), uses = [...document.querySelectorAll('#channel-settings :is(.px-stepper, .px-switch)')].map(box);
		const labels = Math.max(...words.map(({ r }) => r)), controls = Math.min(...uses.map(({ x }) => x));
		const fy = Math.min(rows.b + 14, H - 34), ground = Math.max(H - 9, fy + 50);
		const middle = Math.round((labels + controls) / 2);
		// Where there is room for whom. Under the words nobody may be tall, only in the free middle.
		const under = H - rows.b, wide = W > 480 && under > 100, mid = !wide && W > 380 && under > 60, free = controls - labels;
		// Three sheep in a heap: one at the foot of the haystack, one in front of it, and one that leans on that
		const [from, to] = [talk.x + 137, talk.r - 175];
		const heap = [[from, ground - 15, 0, true], [Math.round((from + to) / 2), ground + 1, 1, false], [to, ground + 2, 2, false]].slice(to - from < 90 ? 1 : 0);
		const g = page.g = {
			wide, mid,
			W, H, side, l: talk.x, r: talk.r, talk, rows, labels, controls, middle, fy, ground, beamY: offer.b, beamH: Math.max(5, talk.y - offer.b), offer, own,
			postW: Math.max(5, Math.min(8, (talk.x - side) >> 1)), loft: nav.b + Math.round((H - nav.b) * .2),
			sx: offer.r - 72, sy: offer.b - 32,
			stack: wide ? { x: middle - 112, y: fy + 52, w: 224, h: fy + 2 - talk.b } : { x: middle - (side ? 92 : 34), y: fy + 30, w: side ? 184 : 68, h: 52 },
			cast: wide ? { rowlet: 1, skitty: 1, torchic: 1, lechonk: 1, herdier: [talk.x + 32, ground - 3], wooloo: heap, miltank: [talk.r - 68, ground] }
				: mid ? { rowlet: 1, lechonk: 1, wooloo: [[labels - 22, ground + 13, 0, true], [controls + 24, ground + 11, 2, false]], miltank: [middle, ground + 2] }
					: { lechonk: side, wooloo: (free > 230 ? [[-66, 1, 0, true], [-2, 5, 1, false], [58, 5, 2, false]] : [[0, 0, 1, false]]).map(([dx, dy, ...rest]) => [middle + dx, H - 3 + dy, ...rest]) },
		};
		g.perch = g.ground - (wide ? 62 : 44);
		g.postL = side ? Math.round((side + talk.x - g.postW) / 2) : -99;
		g.postR = Math.round((W - 1 + talk.r - g.postW) / 2);
		g.gate = { x: 14, w: 52, leaf: 22, y: g.loft + 22, h: fy + 3 - g.loft - 22 };
		g.late = [g.gate.x + g.gate.leaf + 34, fy + 5 + Math.min(56, ground - fy - 8)];  // Where Lechonk drops down
		const key = JSON.stringify(g);
		if (page.key === key) return false;  // Painting the room takes a tenth of a second.
		Object.assign(page, { key, faces: {}, parts: {} });
		['barn', 'walls', 'wallLight', 'cast', 'veil', 'falls', 'moonFalls', 'patch'].forEach((name) => { Object.assign(page[name].canvas, { width: W, height: H }); page[name].imageSmoothingEnabled = false; });
		Object.assign(page.barn.canvas.style, { width: `${W * 2}px`, height: `${H * 2}px` });
		const away = (x, y) => Math.min(1, Math.hypot(x - g.gate.x, y - g.gate.y - g.gate.h / 2) / Math.hypot(W, H));  // From the door
		page.words = [...document.querySelectorAll('.sidebar, .nav-trigger, .update-tab-link, .top-bar > *, .px-tab, .side, .pair-arrow, .group :is(.px-heading, .px-name, .px-stepper, .px-switch)')].map((word) => {
			// A heading is as wide as the page, but its words are not.
			const text = document.createRange();
			text.selectNodeContents(word);
			const { x, y, r, b } = box(word.matches('.px-heading') ? text : word);
			return { word, x, y, r, b, far: Math.hypot((x + r) / 2 - g.sx, (y + b) / 2 - g.sy), away: away((x + r) / 2, (y + b) / 2) };
		});
		page.whole = Math.hypot(Math.max(g.sx, W - g.sx), Math.max(g.sy, H - g.sy) * 1.05) + 60;
		page.room = buildRoom(g);
		field(g, away);
		moonlight(g);
		page.shedAt = '';
		return true;
	}
	function field({ W, H, side, l, r, sx, sy, talk, rows, labels, controls, fy, offer, own, postL }, from) {
		const [far, near, calm, block, grain, turns, away] = [0, 0, 0, 0, 0, 0, 0].map(() => new Float32Array(W * H));
		Object.assign(page, { far, near, calm, block, grain, turns, away });
		const close = (x, y, left, right, top, base, reach) => Math.max(0, 1 - Math.hypot(Math.max(left - x, x - right, 0) / reach, Math.max(top - y, y - base, 0) / 20));
		for (let y = 0, n = 0; y < H; y += 1) for (let x = 0; x < W; x += 1, n += 1) {
			far[n] = turns[n] = Math.hypot(x - sx, (y - sy) * 1.05);
			away[n] = from(x, y);
			near[n] = (y < fy ? far[n] * 1.45 : far[n] * .8) ** .7;
			grain[n] = DITHER[(y & 3) * 4 + (x & 3)] * .5 + .5;
			// The light falls through the planks of the stall's door: a fan of rays that starts under it, shows
			// faintly on the wall and clearly on the floor. The dialogue box, the left panel and the post keep
			// it off the wall behind them.
			const past = sy + (y - sy) * (own.r - sx) / (x - sx);
			const ray = y > offer.b ? ((x - sx) * (offer.b - sy) / (y - sy) + 804) % 12 : 0, soft = Math.min(1, Math.abs(((ray + 2.2) % 12) - 6) / .5 - 5.6);
			if (y >= fy) block[n] = .5 + soft * 1.15;
			else if (y > talk.b) block[n] = 1.5 * Math.min(1, (fy - y) / 30 + .4) + soft * .45;
			else if (side && ((x < own.x && past > own.y && past < own.b) || (x > postL - 13 && x < postL))) block[n] = .8;
			// Behind the tips of the flame the wood is darkest, so that their red edge stands out.
			else block[n] = 1.4 * Math.max(0, 1 - Math.hypot((x - sx - 5) / 30, (y - offer.y + 6) / 26));
			// Around the words the barn stays calm.
			calm[n] = Math.max(close(x, y, l, labels, rows.y + 6, rows.b - 8, 24) * 2.2, close(x, y, controls + 10, r, rows.y + 6, rows.b - 8, 24) * 2.2, close(x, y, l, l + 180, 10, 46, 60) * 1.8, close(x, y, 0, side - 30, 10, 88, 24) * 1.8);
		}
		// On a light page a word turns white in the same moment as the night arrives behind all of it.
		page.words.forEach(({ word, x, y, r, b, far: at }) => {
			if (word.matches('.sidebar, .side')) return;
			for (let row = Math.max(0, y - 2); row < Math.min(H, b + 2); row += 1) turns.fill(at, row * W + Math.max(0, x - 3), row * W + Math.min(W, r + 3));
		});
	}
	const bright = () => document.documentElement.dataset.theme === 'light';
	function shed() {
		const { near, calm, block, grain, blaze: glow, wallLight, walls } = page;
		const { W, H, side, gate } = page.g, tones = page.tones[+bright()].wall;
		const picture = wallLight.createImageData(W, H), dots = new Uint32Array(picture.data.buffer);
		// One fire in a dark barn: only the sneeze brings out the first three tones.
		const flash = Math.max(0, Math.min(1, (glow - 26) / 30)), share = 4.4 / (1 + glow * 11) ** .7 * (1 - flash * .35), last = tones.length - 1, first = 2.6 * (1 - flash), fan = Math.min(1, glow / 10);
		for (let n = 0; n < near.length; n += 1) dots[n] = tones[Math.min(last, Math.max(0, Math.min(last - 1.6, first + near[n] * share + block[n] * fan) + calm[n] + grain[n] | 0))];
		wallLight.putImageData(picture, 0, 0);
		// The night outside has a light of its own.
		if (side) wallLight.clearRect(gate.x + gate.leaf, gate.y, gate.w - gate.leaf, gate.h);
		walls.drawImage(page.room, 0, 0);
		walls.drawImage(wallLight.canvas, 0, 0);
	}
	// The moon stands behind the door. Its light lies on the floor in pale patches that fan out from there
	// and from two gaps between the boards, and fade towards the player. On the wall the gaps are faint.
	function moonlight({ W, H, l, fy, talk, labels, controls, gate, side, wide, middle }) {
		const { calm, grain } = page, free = controls - labels;
		const gaps = wide ? [.2, .35, .8].map((share) => Math.round(labels + 14 + (free - 28) * share)) : [];
		const patches = side ? [[gate.x + gate.leaf + 1, gate.x + gate.w - 1, .5, 1.35, 1], ...(wide ? [[labels + 6, labels + 13, .95, 1.2, .75], [controls - 88, controls - 80, 1.25, 1.55, .75]] : [])] : [[middle - 14, middle + 14, -.8, 1, .75]];
		page.moonFloor = draw(W, H, () => {
			const picture = pen.createImageData(W, H);
			for (let y = fy + 3; y < H; y += 1) for (let x = 0; x < W; x += 1) {
				const n = y * W + x, down = y - fy;
				const seen = Math.max(...patches.map(([from, to, left, right, strong]) => Math.min(1, Math.min(x - from - down * left, to + down * right - x) / (2 + down * .1)) * strong)) * (1 - .75 * down / (H - fy)) * Math.max(0, Math.min(1, 1.6 - calm[n]));  // Not near a word
				picture.data[n * 4 + 3] = [0, 95, 165, 225][Math.max(0, Math.min(3, seen * 3.2 + (grain[n] - .5) * 2 | 0))];
			}
			pen.putImageData(picture, 0, 0);
			pen.globalCompositeOperation = 'source-in';
			// The boards themselves get lighter, and the gaps between them stay dark.
			pen.drawImage(draw(W, H, () => { pen.drawImage(page.room, 0, 0); pen.globalCompositeOperation = 'multiply'; fill(mix(paints.ice, 'white', .3), 0, 0, W, H); Object.assign(pen, { globalCompositeOperation: 'source-over', globalAlpha: .42 }); fill(mix(paints.ice, paints.water, .4), 0, 0, W, H); }), 0, 0);
			pen.globalCompositeOperation = 'destination-out';
			pen.drawImage(page.stack, 0, 0);
			if (wide) pen.clearRect(l - 7, 0, 60, fy + 28);  // The bale
		});
		page.moonWall = draw(W, H, () => {
			pen.globalAlpha = .26;
			gaps.forEach((x, n) => [[.1, .2], [.34, .46], [.62, .7]].forEach(([from, to], k) => { if (k !== n) fill(paints.ice, x, Math.round(talk.b + (fy - talk.b) * (from + n * .05)), 1, Math.round((fy - talk.b) * (to - from))); }));
			if (side) fill(paints.ice, gate.x + gate.leaf, gate.y, 1, gate.h);
			Object.assign(pen, { globalAlpha: 1, globalCompositeOperation: 'destination-out' });
			pen.drawImage(page.stack, 0, 0);
		});
	}
	const glide = (list, t) => { const n = Math.max(0, Math.min(list.length - 1, t)), low = Math.floor(n); return list[low] + ((list[low + 1] ?? list[low]) - list[low]) * (n - low); };
	const part = (t, length) => Math.max(0, Math.min(1, t / length));
	const bare = (name) => page.dark || BARN[name].missing;
	// Everybody is drawn apart first, so that the light falls on nobody else: the colors, the side away
	// from the fire, the light, which makes the colors darker and leaves black lines black, and two edges.
	const ROOM = [180, 150, 90, 124];  // Its size, and where the feet are
	function stand({ x, y, w = 0, h = 0, floor = y, turn = 1, lean = 0, pitch = 0, edge = 0, low = 0, glints = [], casts, paint, front, above }) {
		const { sketch, copy, tint, rim, falls, moonFalls, cast, moon, blaze, g } = page, [wide, high, cx, cy] = ROOM, [X, Y] = [Math.round(x), Math.round(floor)];
		const clean = (layer) => { pen = layer; pen.clearRect(0, 0, wide, high); return pen; };
		const over = (layer, how, alpha, work) => { pen = layer; Object.assign(pen, { globalCompositeOperation: how, globalAlpha: alpha }); work(); Object.assign(pen, { globalCompositeOperation: 'source-over', globalAlpha: 1 }); };
		clean(sketch).save();
		pen.translate(cx - X, cy - Y);
		paint();
		pen.restore();
		if (turn !== 1 || lean || pitch) {
			clean(copy).drawImage(sketch.canvas, 0, 0);
			clean(sketch).save();
			pen.translate(cx, cy);
			pen.transform(turn, pitch, -lean / 64, 1, 0, 0);
			pen.drawImage(copy.canvas, -cx, -cy);
			pen.restore();
		}
		// How much of the fire's light gets here
		const reach = 40 + blaze * 11, warm = Math.min(1.35, 1.55 / (1 + (Math.hypot(X - g.sx, (Y - 30 - g.sy) * 1.05) / reach) ** 2)) * Math.min(1, blaze / 3);
		// A long shadow away from the fire, and one away from the door in the patch of moonlight
		if (casts) [[falls, warm > .05, 1.15 + Math.max(0, g.sx - X) / 900, -.13], [moonFalls, moon, -.9, -.22]].forEach(([layer, seen, along, down]) => {
			if (!seen) return;
			layer.save();
			layer.transform(1, 0, along, down, X, Y - 1);
			layer.drawImage(sketch.canvas, -cx, -cy);
			layer.restore();
		});
		clean(rim).drawImage(sketch.canvas, 0, 0);
		if (front) { pen = sketch; pen.save(); pen.translate(cx - X, cy - Y); front(); pen.restore(); }
		clean(copy).drawImage(sketch.canvas, 0, 0);
		if (w && warm) over(copy, 'source-atop', Math.min(1, warm * 1.5), () => pen.drawImage(shaded(w, h), 0, 0));
		const { night, ember, flame } = page.tones[page.day ? 2 : +bright()];
		pen = tint;
		[[night, 1], [ember, Math.min(1, warm * 2)], [flame, Math.max(0, Math.min(1, warm * 2 - 1))], ['white', Math.max(0, Math.min(.8, warm * 2 - 2))], ['black', .3 * (1 - moon) * (1 - Math.min(1, warm * 2))]].forEach(([color, alpha]) => { pen.globalAlpha = alpha; if (alpha) fill(color, 0, 0, wide, high); });
		over(tint, 'multiply', 1, () => pen.drawImage(copy.canvas, 0, 0));
		over(tint, 'destination-in', 1, () => pen.drawImage(copy.canvas, 0, 0));
		if (moon && glints.length) over(tint, 'source-atop', moon * .5, () => glints.forEach(([dx, dy, dots = 2]) => fill(paints.ice, cx + dx, cy + dy, dots, 1)));
		[['fire', Math.min(.9, warm), 1], ['ice', moon * .7, -1]].forEach(([color, alpha, dx]) => {
			if (alpha < .04) return;
			over(rim, 'source-in', 1, () => fill(paints[color], 0, 0, wide, high));
			over(tint, 'destination-over', alpha, () => pen.drawImage(rim.canvas, dx, -1));
		});
		if (above) { pen = tint; pen.save(); pen.translate(cx - X, cy - Y); above(); pen.restore(); }
		pen = cast;
		// Under whoever lies there it is darkest.
		if (low > .5) [[-.04, -1], [.04, 0]].forEach(([less, dy]) => { pen.globalAlpha = .6; const half = Math.round(w * (.5 - less)); fill('black', X - half, Y + dy, half * 2, 1); pen.globalAlpha = 1; });
		within(edge, 0, 9999, 9999, () => pen.drawImage(tint.canvas, X - cx, Y - cy));
	}
	// The side away from the fire, for a body of this size: two tones that end in dots
	const shaded = (w, h) => page.parts[`${w} ${h}`] ??= draw(ROOM[0], ROOM[1], () => {
		for (let y = 0; y < ROOM[1]; y += 1) for (let x = 0; x < ROOM[0]; x += 1) {
			const away = (y - ROOM[3] + h / 2) / h * 1.15 - (x - ROOM[2]) / w * 1.5 + DITHER[(y & 3) * 4 + (x & 3)] * .16;
			pen.globalAlpha = away > .34 ? .46 : away > -.12 ? .25 : 0;
			if (pen.globalAlpha) fill('black', x, y);
		}
	});
	function barn() {
		const { barn: view, walls, cast, falls, moonFalls, patch, g, mode, from, whole } = page, now = page.tick + page.half;
		const burst = now - from - (mode === 'done' ? SNEEZE : 0), light = bright();
		// While it installs, the fire is lower than it could be. The room takes a moment to light up, and
		// in the end the light leaves it again before the flame gets small.
		const aim = page.glow * (mode === 'run' ? .6 : mode === 'done' ? (burst < 0 ? .6 : glide([1, 1, .85, .7, .55, .45], (burst - 6) / 3)) : glide([.9, .7, .5, .35], (burst - 22) / 4));
		const glow = page.blaze = Math.max(page.blaze - 2, Math.min(Math.round(aim), page.blaze + (mode === 'run' ? 2 : 12)));
		const lit = [glow, light].join();
		if (page.shedAt !== lit) { page.shedAt = lit; shed(); }
		// The moon comes up as the fire goes down, fades when that flares up, and is there again at the end.
		const risen = part(now - (page.began[45] ?? Infinity) - 5, 24);
		const moon = page.moon = mode === 'run' || burst < 0 ? risen : Math.max(risen * (1 - part(burst, 3)), part(burst - (mode === 'done' ? 18 : 34), 7));
		falls.clearRect(0, 0, g.W, g.H);
		if (glow > 1) falls.drawImage(page.still, 0, 0);
		gather(now);
		view.globalCompositeOperation = 'source-over';
		view.drawImage(walls.canvas, 0, 0);
		pen = view;
		if (moon) {
			patch.globalCompositeOperation = 'copy';
			patch.drawImage(page.moonFloor, 0, 0);
			patch.globalCompositeOperation = 'destination-out';
			patch.drawImage(moonFalls.canvas, 0, 0);
			view.globalAlpha = moon;
			[page.moonWall, patch.canvas].forEach((layer) => view.drawImage(layer, 0, 0));
		}
		// All shadows are one, so they get no darker where they meet.
		falls.globalCompositeOperation = 'source-in';
		falls.fillStyle = 'black';
		falls.fillRect(0, 0, g.W, g.H);
		falls.globalCompositeOperation = 'source-over';
		view.globalAlpha = Math.min(.68, glow / 20);
		view.drawImage(falls.canvas, 0, 0);
		view.globalAlpha = 1;
		view.drawImage(cast.canvas, 0, 0);
		air(now);
		// In the end the page is in front of it: the night gets a little darker, or it gets light outside.
		const late = mode === 'run' ? 0 : part(burst - (mode === 'done' ? 26 : 44), light ? 14 : 30);
		if (late && light) {
			view.globalAlpha = late;
			view.drawImage(outdoors(), 0, 0);
			view.globalAlpha = late * .3;
			fill(paints.water, 0, 0, g.W, g.H);
		} else if (late) {
			view.globalAlpha = late * .42;
			fill('black', 0, 0, g.W, g.H);
		}
		view.globalAlpha = 1;
		// The night comes out of the stall, and the words turn white as it passes them. On a light page
		// the morning takes its place in the end.
		const reach = whole * (mode === 'run' && !(page.slept && !light) ? 1 - (1 - part(now - from, 15)) ** 2 : 1), dawn = mode === 'run' ? 0 : light * part(now - from - DAWN[mode], 49);
		if (reach < whole || dawn) {
			const { veil, grain } = page, far = light ? page.turns : page.far, picture = veil.createImageData(g.W, g.H), dots = new Uint32Array(picture.data.buffer);
			for (let n = 0; n < far.length; n += 1) {
				if (dawn) dots[n] = Math.floor(night(dawn, page.away[n]) * 12 + grain[n]) / 12 * 255 << 24;
				// Behind a word there are no single dots: it is there or it is not.
				else if (far[n] + (far[n] === page.far[n] ? 5 + grain[n] * 50 : 30) < reach) dots[n] = 0xff000000;
			}
			veil.putImageData(picture, 0, 0);
			view.globalCompositeOperation = 'destination-in';
			view.drawImage(veil.canvas, 0, 0);
			if (page.slept) { view.globalCompositeOperation = 'destination-over'; view.drawImage(morning(now), 0, 0); }
		}
		dusk(reach, dawn);
	}
	const outdoors = () => page.parts[`door ${page.slept}`] ??= draw(page.g.W, page.g.H, () => { if (page.g.side) door(page.g.gate, page.slept === 'failed' ? 'steel' : 'ice'); });
	const gather = (now) => {
		[page.cast, page.moonFalls].forEach((layer) => layer.clearRect(0, 0, 9999, 9999));
		crew(now).forEach(stand);
	};
	// The same barn in the morning. It is so pale because most of the page shows through, more of it around
	// the words. After a failed install there is no sun.
	function morning(now) {
		const { W, H } = page.g, { cast, moonFalls, parts, calm, grain, slept, blaze, moon } = page;
		const only = (how, alpha, work) => { Object.assign(pen, { globalCompositeOperation: how, globalAlpha: alpha }); work(); Object.assign(pen, { globalCompositeOperation: 'source-over', globalAlpha: 1 }); };
		const haze = parts.haze ??= draw(W, H, () => {
			const picture = pen.createImageData(W, H);
			for (let n = 0; n < calm.length; n += 1) picture.data[n * 4 + 3] = [60, 70, 80, 90][Math.max(0, Math.min(3, 3.6 - calm[n] * 3 + grain[n] - .5 | 0))];
			pen.putImageData(picture, 0, 0);
		});
		const room = parts[`morning ${slept}`] ??= draw(W, H, () => {
			pen.drawImage(page.room, 0, 0);
			pen.drawImage(outdoors(), 0, 0);
			only('destination-in', .27, () => fill('black', 0, 0, W, H));
			if (slept === 'failed') return;
			only('destination-out', 1, () => pen.drawImage(page.moonFloor, 0, 0));
			const sun = draw(W, H, () => { pen.drawImage(page.moonFloor, 0, 0); only('source-in', 1, () => fill(paints.electric, 0, 0, W, H)); });
			only('source-over', .4, () => pen.drawImage(sun, 0, 0));
		});
		Object.assign(page, { day: true, blaze: 0, moon: 1 });
		gather(now);
		Object.assign(page, { day: false, blaze, moon });
		return draw(W, H, () => {
			pen.drawImage(room, 0, 0);
			only('source-over', .2, () => pen.drawImage(moonFalls.canvas, 0, 0));
			pen.drawImage(cast.canvas, 0, 0);
			only('destination-in', 1, () => pen.drawImage(haze, 0, 0));
		});
	}
	// It gets light everywhere together, at the door a little earlier: how much of the night is left at a place
	const night = (dawn, away) => 1 - part(dawn * 1.25 - away * .25, 1);
	function dusk(reach, dawn = 0) {
		page.words.forEach(({ word, far, away }) => {
			const left = dawn ? night(dawn, away) : Number(far + 30 < reach);
			word.classList.toggle('after-dark', left > 0);
			word.classList.toggle('at-dawn', left > 0 && left < .66);
			word.style.setProperty('--night', left > 0 && left < 1 ? `${Math.round(left * 100)}%` : '');
		});
	}

	// Everybody settles down in a way of their own, and wakes up in one as well.
	function crew(now) {
		const { g, mode, from, size, art } = page, { middle } = g, lost = mode === 'failed', left = mode === 'run' ? 99 : END[mode] - now + from;
		const e = mode === 'done' ? now - from - SNEEZE : lost ? now - from : -1, late = lost ? 14 : 0;
		const past = (beat, lag = 0) => now - (page.began[beat] ?? Infinity) - lag;
		const breath = (shift, deep = 2) => deep * (.5 + .5 * Math.sin(now * .16 + shift) * part(left, 20));
		// Since when somebody is awake again. Then they stare, get heavy eyes, and are back in bed at `bed`,
		// in the order in which the light leaves them. If nothing came of it, they are cross first.
		const woken = (lag) => (e >= lag ? e - lag : null);
		const lies = (a, asleep, bed, slow = 3) => (a === null ? asleep : Math.max(asleep * (1 - part(a, 1.5)), part(e - bed - late, slow)));
		const stare = (a, bed) => (e > bed + late - 3.5 || (lost && a > 14) ? 'squint' : a > 9.4 && a < 10.6 ? 'shut' : 'wide');
		const awake = (shift) => (!(size > 9 || lost) || (now + shift) % 46 > 34 ? 'up' : 'squint');
		const list = [];
		// Straw lies in front of where they sleep.
		const add = (name, pose, more = {}) => {
			const { image, back = image, crop: [, , w, h] } = BARN[name], size = large(name), hidden = bare(name);
			if (!g.cast[name] || !(hidden || (image?.naturalWidth && back?.naturalWidth))) return;
			const { floor = pose.y, turn, lean, pitch, edge, low, glints, before, after, above, bed } = more;
			list.push({ x: pose.x, y: pose.y, floor, w: w * size, h: h * size, turn, lean, pitch, edge, low, glints, casts: floor > g.fy && name !== 'torchic',
				above: hidden ? null : above, paint: () => { if (!hidden) before?.(); (hidden ? nest : resident)(name, pose); if (!hidden) after?.(); }, front: bed && (() => tuft(bed, floor, w * size)) });
		};
		const thing = (name, x, y, draws) => list.push({ x, y, paint: draws || (() => pen.drawImage(art[name], Math.round(x - art[name].width / 2), y - art[name].height)) });
		{	// Rowlet has slept all day. It wakes when the others are asleep. At a noise only its head turns, all the
			// way round. When the morning has come, it is the last to shut its eyes.
			const t = past(80), a = woken(3), round = a === null || a > 12 ? 0 : Math.floor(a / 1.5);
			add('rowlet', { x: g.postL - 46, y: g.loft + 1, face: a === null && t < 6 ? (t > 0 ? 'squint' : 'shut') : 'up', grow: a === null ? breath(1, 1.4) : 0,
				hx: round ? [0, 2, 3, -1, 0, 1, -3, -2][round % 8] : t > 14 && a === null ? glide([0, 1, 2, 2, 2, 2, 1, 0, -1, -2, -2, -2, -1, 0], (now % 80) / 3) : 0,
				mind: a !== null ? { face: round > 2 && round < 6 ? 'back' : a < 14 ? 'wide' : bright() && left < 14 ? (left > 11 ? 'squint' : 'shut') : left > 5 && (now % 40) < 2 ? 'shut' : 'up', flip: round === 6 || round === 7 } : null });
		}
		if (g.wide) {	// Skitty kneads the top of the haystack, and then its tail comes round it and over its nose.
			const t = past(22), a = woken(1), low = lies(a, part(t - 5, 5), 19), knead = a === null && t < 5;
			const over = lies(a, part(t - 8, 9), 20, 5), [px, py] = [middle + 6, g.stack.y - g.stack.h + 9];
			const up = a === null ? 0 : (py - 46 - g.talk.b) * glide([0, 0, .7, 1, 1, .9, .6, .2, 0, .12, 0], a), wild = a === null ? 0 : 2 * (1 - part(a - 9, 4));
			add('skitty', { x: px + (knead ? Math.sin(now * .55) * 1.2 : 0), y: py - up, lie: low > .95, face: a !== null && low < .5 ? stare(a, 19) : low > .5 ? 'shut' : 'up', sink: low * 3, hy: low * 7 + (knead ? Math.abs(Math.sin(now * .55)) * 1.4 : 0), hx: low * 2, step: knead ? now * .55 : null, grow: a !== null && a < 9 ? up / 5 : low * breath(0, 1.5) },
				{ floor: py, low, after: () => plume(px, Math.round(py - up), Math.max(0, over), Math.sin(now * .22) * 2.5 * (1 - low), wild), bed: px });
		}
		if (g.wide) {	// Torchic hops about on its bale, and fluffs itself up into a ball.
			const t = past(66), a = woken(1.5), low = lies(a, part(t, 4), 22), hop = a === null && low === 0 ? Math.max(0, Math.sin(now * .5)) * 3 * ((now % 60) < 24) : 0;
			const fluff = a === null ? 0 : glide([0, 4, 15, 21, 22, 20, 21, 21], a) * (1 - part(e - 18 - late, 4));
			add('torchic', { x: g.r - 5, y: g.perch - hop - (a === null ? 0 : glide([0, 2, 5, 4, 1, 0], a)), lie: low > .95, face: a !== null && low < .5 ? stare(a, 22) : low > .5 ? 'shut' : awake(9), sink: low * 6, plump: low * 3, grow: low * (breath(2, 2) - 3), flip: a === null && (now % 60) > 40 && !low },
				{ floor: g.perch, low, before: () => { if (fluff > 3) puff(g.r - 5, g.perch - 22, Math.round(fluff)); } });
		}
		{	// Lechonk is late. It squeezes in from behind the door on tiptoe, stands still when somebody stirs, and
			// drops down in the straw. At the sneeze it freezes with one foot in the air, as if it had been him,
			// and if it was still on its way, it goes on when the others lie down.
			const a = woken(4), t = past(45) - Math.min(a || 0, 12 + late), low = Math.min(lies(a, 1, 16), part(t - 32, 3)), door = g.gate.x + g.gate.leaf;
			const stop = t > 10 && t < 15, tip = t > 0 && t < 30, across = part(t, 10) * .56 + part(t - 15, 8) * .44, down = part(t - 23, 7);
			const caught = a !== null && e < 17.5 + late;
			if (t > 0) add('lechonk', { x: door - 40 + across * 82 - down * 8, y: g.fy + 5 + down * (g.late[1] - g.fy - 5), flip: true, lie: low > .95 && down === 1, face: caught ? (stare(a, 16) === 'shut' ? 'wide' : stare(a, 16)) : stop ? 'wide' : low > .5 ? 'shut' : 'up', sink: caught ? glide([4, -3, -6], a) : low * 8 - (tip ? 4 : 0),
				step: caught ? 1.6 : tip ? (stop ? 1.6 : t * .9) : null, grow: caught ? glide([0, 3, 1, 2], a) : tip && !stop ? Math.sin(t * 1.8) * 1.5 : low * breath(3) + glide([0, -4, -7, -3, 0], t - 33) },
			{ edge: down ? 0 : door, low: low * (down === 1), glints: low > .9 ? [[-24, -44], [-19, -47, 3], [-28, -38]] : [] });
			if (g.side) thing('', ...g.late, () => tuft(...g.late, 78));
		}
		// The sheep. One yawn sets off the next, from the dark end of the row to the bright one. The last one
		// leans on the one before. At the sneeze each bumps into the next, and three round balls land.
		g.cast.wooloo.forEach(([wx, wy, n, flip]) => {
			const bed = [20, 21.5, 23][n], a = woken(g.cast.wooloo.length > 1 ? [6.5, 4, 1.5][n] : 1.5), t = past(38, n * 6), tight = g.mid || !g.side;
			const low = lies(a, part(t - 11, 4), bed), yawns = a === null && t > 0 && t < 11, ball = a !== null && a > 7.5 && !lost ? 1 - part(e - bed, 6) : 0;
			const up = a === null ? 0 : (g.mid ? 0 : tight ? 3 : 11) * glide([0, 0, .55, .9, 1, .92, .65, .2, 0, .14, .1, 0], a), peek = n === 2 && e > 27.5 && e < 30 && !lost;
			const shove = a === null || tight ? 0 : glide([0, -4, -8, -8, -7, -5, -3, -1, 0], a), rests = n === 2 && !g.mid ? lies(a, part(t - 18, 7), 25, 4) : 0;
			const x = wx + shove - rests * 7, tilt = low ? 0 : [2.5 + Math.sin(now * .07) * 1.5, Math.sin(now * .09 + 2) * 1.2, -1.5][n];
			add('wooloo', { x, y: wy - up, flip, lie: low > .95 || ball > 0, face: a !== null && low < .5 ? stare(a, bed) : peek ? 'up' : yawns ? 'yawn' : low > .5 || (a === null && t >= 11) ? 'shut' : awake(n * 13), sink: low * 10,
				plump: a !== null ? glide([0, 4, 8, 8, 6, 4, 4, 8, 14, 11, 9, 9], a) * (tight ? .4 : 1) * (lost ? 1 - part(a - 9, 4) : low > .5 ? 0 : 1) : low * 5 * (low < .96) - (yawns ? glide([0, 2, 4, 5, 5, 4, 2, 0], t) : 0),
				grow: a !== null && low < .5 ? glide([0, -5, 4, 6, 4, 1, -2, -9, -7, -1, 1, 0], a) * (g.mid ? .4 : 1) : (yawns ? glide([0, 1, 4, 7, 8, 8, 7, 4, 0, -3, -2, 0], t) : 0) + glide([0, -5, -3, 1, 0], t - 14.5) * (a === null) + low * breath(n * 1.4, 3) },
			{ floor: wy, low, lean: tilt - rests * 9, bed: wx - 2, glints: low > .9 ? [[-24, -56, 3], [-29, -50], [-18, -60, 4], [-33, -42]] : [],
				after: n === 1 && large('wooloo') === 2 ? () => [[-22, -61, .5], [8, -66, -.3], [14, -62, .2]].forEach(([dx, dy, slope]) => straw(x + dx, wy - up + dy + low * 10, slope, 9)) : null });
		});
		{	// Herdier turns round twice before it lies down, with its paws out and its chin on them. At the
			// sneeze it scrambles up, front legs first, and barks at the door, which is the wrong way. After
			// a failed install it lies there with its eyes open for a while.
			const t = past(8), a = woken(2), low = lies(a, glide([0, .45, 1], (t - 28) / 1.5), 17.5), chin = lies(a, part(t - 31, 4), 18.5);
			const round = a === null && t > 2 && t < 28 ? (t - 2) / 13 * Math.PI * 2 : 0, view = round - Math.PI / 4, away = Math.sin(view) > 0, left = Math.cos(view) > 0;
			const barks = a !== null && a > 6.5 && a < 9.5, [hx, hy] = g.cast.herdier || [0, 0], x = hx + (round ? 6 - Math.cos(view) * 8 : 0), y = hy - (round ? (Math.sin(view) + .7) * 3 : 0);
			add('herdier', { x, y: y - (round ? Math.abs(Math.sin(round * 4)) * 2 : 0) - (barks ? glide([0, 2, 3, 1, 0], (a - 6.5) * 1.4) : 0), lie: low > .98, face: round && away ? 'back' : barks ? 'bark' : a !== null && low < .5 ? stare(a, 17.5) : lost && left > 12 ? 'up' : chin > .8 ? 'shut' : a !== null ? 'squint' : awake(20), flip: Boolean(round) && away === left,
				sink: low * 24, grow: a !== null && a < 6 ? glide([0, 3, 4, 2, 0], a) : low > .98 ? chin * breath(5, 2) + glide([-5, -3, 0], t - 31) * (a === null) : 0, step: round ? round * 4 : null, hy: chin * 14 + (barks ? -4 : 0) + (round || chin ? 0 : Math.round(Math.sin(now * .13))), hx: barks ? -3 : 0 },
			{ floor: y, low, turn: round ? Math.min(1, .4 + .84 * Math.abs(Math.cos(view))) : 1, pitch: a === null ? 0 : glide([0, .1, .2, .16, .06, 0], a), bed: hx + 4, glints: low > .98 ? [[12, -34, 3], [22, -33, 3], [2, -31]] : [],
				above: barks ? () => [[-52, -54, -.5], [-55, -47, 0], [-52, -40, .5]].forEach(([dx, dy, slope]) => { for (let k = 0; k < 6; k += 1) fill('white', Math.round(x + dx - k - (a - 6.5) * 2), Math.round(y + dy + k * slope)); }) : null });
		}
		{	// Miltank chews, yawns last and widest, and nods off by and by. The sneeze does not lift her: her
			// bubble bursts, and two ticks later she squints at her nose.
			const yawn = past(38, 20), t = past(45, 10), a = woken(1), yawns = a === null && yawn > 0 && yawn < 13, low = lies(a, part(t - 26, 4), 26);
			const nod = a !== null ? low * 9 : t > 0 ? glide([0, 0, 1, 3, 5, 7, 2, 0, 0, 1, 3, 5, 8, 9, 3, 1, 2, 5, 8, 9], t / 1.5) : Math.floor(now / 4) % 2, [mx, my] = g.cast.miltank || [0, 0];
			const face = a !== null && low < .5 ? (a < 2.5 ? 'squint' : lost ? stare(a, 26) : e > 23 ? 'squint' : 'cross') : yawns ? 'yawn' : low > .5 || (t > 4 && nod > 4) ? 'shut' : awake(30);
			add('miltank', { x: mx, y: my, face, hy: yawns ? glide([0, -1, -3, -5, -6, -6, -6, -5, -3, -1, 0], yawn) : a !== null && low < .5 ? glide([9, 9, 3, -2, -3, -2, -1, 0], a) : nod, hx: yawns ? 1 : -nod / 4,
				grow: a !== null && low < .5 ? glide([0, 0, 2, 3, 1, 0], a) : (yawns ? glide([0, 1, 3, 5, 6, 6, 5, 3, 1, 0], yawn) : 0) + low * breath(4, 3) },
			{ low: .6, bed: mx - 8, glints: low > .9 ? [[-27, -29, 3], [-30, -24], [-18, -88, 3]] : [], above: () => {
				// The bubble at her nose grows and shrinks with her breath.
				const r = a !== null ? (a < 2.5 ? 7 + Math.round(a * 2) : 0) : low < 1 ? 0 : 2 + Math.round(breath(4, 6)), [bx, by] = [Math.round(mx - 31 - r * .8), Math.round(my - 58 + r * .4)];
				if (!r) return;
				if (a !== null) return [[-1, -.4], [-.6, .8], [.5, -.9], [.9, .5], [0, 1]].forEach(([dx, dy]) => fill(paints.ice, Math.round(bx + dx * r), Math.round(by + dy * r), 2, 1));
				pen.globalAlpha = .7;
				oval(paints.ice, bx - r, by - r, r * 2, r * 2);
				if (r > 2) oval(paints.water, bx - r + 1, by - r + 1, r * 2 - 2, r * 2 - 2);
				pen.globalAlpha = 1;
				fill('white', bx + (r >> 2), by - (r >> 1) - (r > 5), 1 + (r > 4), 1 + (r > 5));
			} });
		}
		if (g.side) {	// The lamp on its post, a pail and a can of milk
			const swing = mode === 'done' && e > 0 ? glide([0, 1, 2, 1, -1, -2, -2, -1, 0, 1, 1, 0, -1, 0], e / 1.4) : 0, [x, y] = [g.postL + 4, g.beamY + g.beamH + 2];
			thing('lantern', x, y + 22, () => { for (let row = 0; row < 22; row += 1) pen.drawImage(art.lantern, 0, row, 13, 1, x - 6 + Math.round(swing * row / 14), y + row, 13, 1); });
			thing('pail', 15, g.fy + 41);
			if (g.wide) thing('can', g.r - 1, g.ground - 1);
		}
		return list;
	}
	// A few blades in front of whoever sleeps there
	function tuft(x, floor, wide) {
		const picture = page.parts[`straw ${wide}`] ??= draw(wide + 16, 12, () => { for (let n = 0; n < wide * .4; n += 1) { const at = noise(n + wide), side = [.16, .52, .83][n % 3] + (at - .5) * .22; blade(side * wide + 4, 11 - noise(n + .4) * (n % 3 === 1 ? 2 : 5), (noise(n + .7) - .5) * 1.5, 4 + noise(n + .2) * 6, noise(n * 1.3) * .5 - .35); } });
		pen.drawImage(picture, Math.round(x - wide / 2 - 8), floor - 9);
	}
	// What is in the air: dust in the light, and straw
	function air(now) {
		const { g, mode, from, blaze: glow, moon } = page;
		const after = mode === 'done' ? now - from - SNEEZE : -1;
		for (let n = 0; n < 26; n += 1) {
			const x = noise(n) * g.W + Math.sin(now * .03 + n) * 9, y = g.H - (noise(n + .3) * g.H + now * (.12 + noise(n + .6) * .16)) % g.H, far = Math.hypot(x - g.sx, y - g.sy);
			const seen = Math.max(glow > 5 && far < glow * 11 ? .45 : 0, moon * .3 * (y > g.talk.b && x < g.l));
			if (!seen || (y > g.rows.y && y < g.rows.b && (x < g.labels + 4 || x > g.controls - 4))) continue;
			pen.globalAlpha = seen;
			fill(glow > 5 ? paints.straw : paints.ice, Math.round(x), Math.round(y));
			pen.globalAlpha = 1;
		}
		const free = g.controls - g.labels;  // The straw flies up between the words.
		for (let n = 0; after > 0 && after < 40 && n < free / 5; n += 1) {
			const x = g.middle + (noise(n) - .5) * free * .6, up = 6 + noise(n + .2) * 7, t = after - noise(n + .7) * 2;
			const y = g.stack.y - noise(n + .4) * g.stack.h * .8 - up * t + .55 * t * t;
			if (t > 0 && y < g.H) straw(x + (noise(n + .9) - .5) * free / 32 * t, y, Math.sin(t * .6 + n) * .8, 5 + n % 4);
		}
		for (let n = 0; mode === 'failed' && n < 18; n += 1) {
			const t = now - from - noise(n) * 14;
			if (t > 0) straw(t * (22 + noise(n + .1) * 16) - 20, g.fy + 8 + noise(n + .2) * (g.H - g.fy - 12) - Math.abs(Math.sin(t * .4 + n)) * 14, Math.sin(t * .7 + n) * .7, 6);
		}
	}

	// ---------- One tick after the other ----------
	function show() {
		page.past = [...page.past, page.size].slice(-8);
		page.glow = Math.round(Math.min(page.flood, page.size) * at([0, 0, 0, 0, 0, .3, .55, .85, 1], page.gate) / 2) * 2;
		light();
		scene();
	}
	function tick() {
		page.tick += 1;
		if (page.mode === 'run') {
			const opened = page.tick - page.from;
			page.gate = at(OPENING, opened);
			page.dusk = Math.min(5, opened);
			if (opened > 12) page.shown = Math.min(page.goal, page.shown + Math.max(.7, (page.goal - page.shown) * .2));
			[...BEATS, ...STAGES].forEach((beat) => { if (page.shown >= beat) page.began[beat] ??= page.tick; });
		}
		page.pose = { run: turnDown, done: sneeze, failed: draft }[page.mode]();
		show();
		if (page.mode === 'run') return;
		if (!page.gate) page.stage.canvas.classList.remove('up');
		if (page.tick - page.from >= END[page.mode]) rest(page.mode);
	}
	// The barn moves twice as often as the stalls.
	function pulse() {
		page.half = page.half ? 0 : .5;
		if (!page.half) tick();
		if (page?.timer) barn();
	}
	// Nothing moves any more: the barn asleep after a show, or else the plain page
	function rest(mode) {
		const { barn: view, slept, began, tick } = page;
		clearInterval(page.timer);
		Object.assign(page, { mode, timer: null, gate: 0, dusk: 0, wind: 0, flood: 99, hot: false, glow: 0, blaze: 0, half: 0, pose: {}, slept: mode in END && slept });
		page.stage.canvas.classList.remove('up');
		view.clearRect(0, 0, 9999, 9999);
		dusk(0);
		if (page.slept) {
			page.from = tick - END[mode];
			[...BEATS, ...STAGES].forEach((beat) => { if (mode === 'done' || beat in began) began[beat] = -99; });
		}
		again();
	}
	const inside = () => page.mode === 'run' || page.slept;
	function again() {
		light();
		scene();
		if (inside() && !page.timer) barn();
	}
	function start(mode) {
		Object.assign(page, { mode, from: page.tick });
		page.stage.canvas.classList.add('up');
		plan();
		if (!still.matches) page.timer ||= setInterval(pulse, 35);
	}
	// Without movement: one picture for every part of the install.
	function hold(percent) {
		const reached = [...BEATS, ...STAGES].filter((beat) => beat <= percent);
		if (page.gate && reached.length === Object.keys(page.began).length) return;
		Object.assign(page, { tick: 40, from: -99, gate: 10, dusk: 5, shown: percent, began: Object.fromEntries(reached.map((beat) => [beat, -99])) });
		page.pose = turnDown();
		page.size = height(percent);
		page.past = [];
		show();
		page.blaze = Math.round(page.glow * .6);
		barn();
	}

	// One panel above the other: the date is in the corner, so the nail is beside the stall. A plate
	// that would hang over the edge of its panel, or over the stall, moves its nail to the left.
	function drive() {
		const { L, stacked } = page, x = L.x + (stacked ? -20 : L.w > 88 ? L.w - 18 : L.w - 16);
		const right = x + plate - (plate >> 1), edge = stacked ? L.x - 4 : L.x + L.w;
		page.nail = { x: right > edge ? x - (right - edge) - (stacked ? 0 : 3) : x, y: L.y + 3 };
	}
	function measure() {
		const [left, right] = [...document.querySelectorAll('.side:not([hidden]) > .side-frame')].map((side) => side.getBoundingClientRect());
		const edge = document.querySelector('.content-scroll').getBoundingClientRect().top;
		const x = page.x = Math.round(right.right) % 2 + (Math.round(left.left) - 25 & ~1);
		const y = page.y = Math.round(left.top) - 64;
		[page.L, page.R] = [left, right].map((rect) => {
			const w = Math.floor(rect.width / 4), h = Math.ceil(rect.height / 2 - .1);
			return { x: Math.ceil((Math.round(rect.right) - x) / 2) - w, y: Math.round((rect.top - y) / 2), w, h, door: h > 45 ? 23 : 13 };
		});
		const { L, R } = page;
		buildStall(L, 0);
		buildStall(R, 1);
		page.lit = '';
		page.stacked = R.y > L.y + L.h;
		drive();
		const size = { width: Math.ceil((Math.min(innerWidth, right.right + 24) - x) / 2), height: Math.ceil((right.bottom + 15 - y) / 2) };
		[page.stage, page.scratch, page.glare].forEach((layer) => Object.assign(layer.canvas, size));
		Object.assign(page.panel.canvas, { width: Math.floor(right.width / 2) - 2, height: Math.floor(right.height / 2) - 2 });
		Object.assign(page.panel.canvas.style, { width: `${page.panel.canvas.width * 2}px`, height: `${page.panel.canvas.height * 2}px` });
		Object.assign(page.stage.canvas.style, { left: `${x}px`, top: `${y}px`, width: `${size.width * 2}px`, height: `${size.height * 2}px` });
		if (inside() && plan()) barn();
		// The mane may rise over the tabs, but what scrolls away goes under them.
		page.stage.canvas.style.clipPath = left.top < edge ? `inset(${edge - y}px 0 0)` : '';
		light();
		scene();
	}
	const isHidden = () => document.body.classList.contains('ankimon-sprites-hidden');
	// Sprites that are hidden or missing leave an oil lamp and eyes in the dark.
	function pictures() {
		if (page.hidden) return;
		const load = (number, folder, done, failed) => Object.assign(new Image(), {
			onload: () => { if (page?.hidden === false) { done?.(); if (!page.timer) again(); } },
			onerror: () => { if (page) failed(); },
			src: `../../user_files/sprites/${folder}/${number}.png`,
		});
		Object.entries(HEADS).forEach(([name, horse]) => {
			horse.image = load(horse.number, 'front_default', () => {
				if (page.dark) return;
				const picture = page.heads[name] = cutOut(horse);
				page.rims[name] = [paints.fire, paints.ice].map((color) => draw(horse.w, horse.h, () => { pen.drawImage(picture, 0, 0); pen.globalCompositeOperation = 'source-in'; fill(color, 0, 0, horse.w, horse.h); }));
			}, () => Object.assign(page, { dark: true, heads: {} }));
		});
		Object.values(BARN).forEach((one) => {
			const missing = () => { one.missing = true; };
			one.image = load(one.number, 'front_default', null, missing);
			if (one.behind) one.back = load(one.number, 'back_default', null, missing);
		});
	}
	// Another theme, or the sprites come or go
	function renew() {
		const hidden = isHidden();
		if (hidden !== page.hidden) {
			Object.assign(page, { hidden, dark: hidden, heads: {} });
			pictures();
		}
		again();
	}
	function build() {
		const css = getComputedStyle(document.documentElement);
		const type = (name) => css.getPropertyValue(`--type-${name}`).trim();
		// A color as a number, for the dots of the light
		const number = (color, alpha) => new Uint32Array(dot([color, alpha]).getImageData(0, 0, 1, 1).data.buffer)[0];
		['fighting', 'steel', 'ice', 'fire', 'electric', 'fairy', 'water', 'dragon', 'grass'].forEach((name) => { paints[name] = type(name); });
		Object.assign(paints, { straw: type('ground'), wood: mix(type('dark'), type('fire'), .3) });
		const { fire, fighting, electric, water, ice } = paints;
		Object.assign(paints, { mud: mix(fighting, paints.straw, .3), hide: mix(type('dark'), fighting, .25), moon: mix(ice, 'white', .7), crater: mix(ice, 'white', .35), throat: mix(fighting, 'black', .55) });
		// The evening: black on a dark page. A light page turns blue-violet, and the fire on it cream.
		const deep = mix(mix(water, paints.dragon, .4), 'black', .8);
		const evening = (colors, alphas) => [0, 1, 2, 3, 4, 5].map((dusk) => alphas.map((alpha, n) => number(colors[n], alpha * dusk / 5)));
		const dark = [fire, fire, fire, 'black', 'black', 'black'];
		// On the walls and the floor, from the flash of the sneeze to the night, and on whoever stands there
		const ash = mix('black', fire, .1);
		const tones = (sky, night) => ({ wall: [[fire, .3], [fire, .18], [fire, .07], [ash, .14], [ash, .32], [ash, .48], [mix(ash, sky, .4), .62], [mix(ash, sky, .7), .74], [sky, .83], [sky, .9], [sky, .94]].map((tone) => number(...tone)),
			night, ember: mix(mix(fire, 'white', .4), 'black', .44), flame: mix(fire, 'white', .62) });
		page = {
			heads: {}, rims: {}, pair: document.querySelector('.pair'), hidden: isHidden(), dark: isHidden(), mode: 'idle', timer: null, pose: {}, began: {},
			tick: 0, from: 0, gate: 0, dusk: 0, size: 44, glow: 44, wind: 0, flood: 99, past: [], shown: 0, goal: 0,
			stage: canvas(1, 1), scratch: canvas(1, 1), glare: canvas(1, 1), half: 0, blaze: 0, faces: {}, parts: {}, words: [],
			...Object.fromEntries(['barn', 'walls', 'wallLight', 'cast', 'veil', 'falls', 'moonFalls', 'patch', 'panel'].map((name) => [name, canvas(1, 1)])),
			...Object.fromEntries(['sketch', 'copy', 'tint', 'rim'].map((name) => [name, canvas(ROOM[0], ROOM[1])])),
			fire: [fighting, mix(fighting, fire, .55), fire, electric, mix(electric, 'white', .55)],
			blue: [mix(water, 'black', .35), water, mix(water, ice, .6), ice, 'white'],
			shades: [evening(dark, [.26, .16, .06, .08, .18, .27]), evening([fire, fire, fire, deep, deep, deep], [.24, .14, .05, .08, .18, .27])],
			tones: [tones(mix(mix(water, paints.dragon, .15), 'black', .88), mix(mix(mix(water, ice, .35), paints.steel, .3), 'black', .47)), tones(mix(mix(water, paints.dragon, .4), 'black', .78), mix(mix(mix(water, paints.dragon, .25), paints.steel, .35), 'black', .42)), { night: mix('white', paints.straw, .12) }],
			art: Object.fromEntries(Object.entries(ART).map(([name, art]) => [name, paint(art)])),
		};
		[[page.stage, 'stalls', page.pair], [page.barn, 'barn', document.querySelector('.app-container')], [page.panel, 'stall-glow', document.querySelector('.side.offer:not([hidden])')]].forEach(([{ canvas: layer }, name, parent]) => {
			layer.className = name;
			layer.setAttribute('aria-hidden', 'true');
			parent.append(layer);
		});
		pictures();
		page.watch = new ResizeObserver(measure);
		[document.body, page.pair, dialogue].forEach((part) => page.watch.observe(part));
		page.looks = new MutationObserver(renew);
		[[document.documentElement, 'data-theme'], [document.body, 'class']].forEach(([part, name]) => page.looks.observe(part, { attributeFilter: [name] }));
		addEventListener('scroll', measure, true);
		measure();
	}
	function clear() {
		if (!page) return;
		clearInterval(page.timer);
		[page.watch, page.looks].forEach((watch) => watch.disconnect());
		removeEventListener('scroll', measure, true);
		[page.stage, page.barn, page.panel].forEach((layer) => layer.canvas.remove());
		delete page.pair.dataset.jump;
		dusk(0);
		page = null;
	}

	window.updateAnimations['stable-barn'] = ({ view, section, phase, percent, offer }) => {
		if (view !== 'stable') return clear();
		plate = plateOf(lettersOf(offer.name));
		if (!page) build();
		else {
			const { x } = page.nail;
			drive();
			if (page.nail.x !== x) measure();
		}
		page.stage.canvas.classList.toggle('guest', (section || 'stable') !== 'stable');
		const ended = phase === 'done' || phase === 'failed';
		if (phase === 'installing') {
			if (page.mode !== 'run') {
				// Back from another tab, it goes on where it is.
				const shown = percent > 20 ? percent : 0;
				Object.assign(page, { sign: buildSign(offer.name), shown, goal: shown, size: height(shown), past: [], pose: {}, wind: 0, flood: 99, hot: false, began: Object.fromEntries([...BEATS, ...STAGES].filter((beat) => beat <= shown).map((beat) => [beat, -99])) });
				start('run');
			}
			page.goal = percent ?? page.goal;
			if (still.matches) hold(page.goal);
		} else if (ended && page.mode !== phase) {
			page.slept = page.mode === 'run' && phase;  // Whoever comes back later finds the plain page.
			if (page.slept && page.timer) {
				Object.assign(page, { gate: 10, landed: since(90) > 22 });
				if (phase === 'done') { page.shown = 100; [...BEATS, ...STAGES].forEach((beat) => { page.began[beat] ??= page.tick; }); }
				start(phase);
			} else {
				page.sign = buildSign(offer.name);
				rest(phase);
			}
		} else if (!ended && page.mode !== phase && phase !== 'checking') rest(phase === 'same' ? 'same' : 'idle');
	};
})();
