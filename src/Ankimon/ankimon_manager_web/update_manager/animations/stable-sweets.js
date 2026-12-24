// Stable: a candy hall at night behind the page. Zollo the confectioner cranks a log of rock candy
// that grows with the install, and the slice he cuts from it has the new version running through it. Then they go to
// bed, and the hall stays behind the page with its lights out: the slice is a small medal, and one mouse is awake.
// As a guest it makes candy in the color of that section's gem, and one without a version gets a gem.
(() => {
	'use strict';
	const { abs, asin, atan2, ceil, cos, exp, floor, hypot, max, min, PI, round, sin, sqrt } = Math;
	const root = document.documentElement, words = document.getElementById('update-dialogue'), scroller = document.querySelector('.content-scroll');
	const canvas = Object.assign(document.createElement('canvas'), { className: 'sweets' }), pen = canvas.getContext('2d');
	canvas.setAttribute('aria-hidden', 'true'); canvas.style.position = 'fixed';  // Here too: the stylesheet may come a moment after the page is measured.
	const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((n) => (n + 0.5) / 16);
	const clamp = (value, low = 0, high = 1) => min(high, max(low, value)), mix = (from, to, share) => from + (to - from) * share, ease = (share) => share * share * (3 - 2 * share);
	const chance = (n) => abs(sin(n * 127.1 + 3.7) * 43758.5) % 1;  // The same every time
	const dither = (x, y) => BAYER[(y & 3) * 4 + (x & 3)];
	const each = (left, top, wide, high, run) => { for (let y = top; y < top + high; y++) for (let x = left; x < left + wide; x++) run(x, y, x - left, y - top); };

	// Every color is mixed from the page's own: 'a+b*.2' is a with 20% of b over it, and light mode
	// is after the bar. A material has five tones, from its outline to its shine.
	const NAMES = {
		plum: 'bg-dark+psychic*.11+ghost*.17 | white+fairy*.12', hall: 'bg-dark+psychic*.05+ghost*.12 | white+fairy*.2+ghost*.1',
		mortar: 'hall+black*.1+fire*.03 | hall+fire*.03', glow: 'fire+electric*.3 | fire+electric*.4', sheet: 'ghost+water*.15+black*.36 | white+ghost*.3', pink: 'psychic+white*.4 | fairy+white*.4',
	};
	const FIVE = {
		wall: ['hall+black*.04', 'hall', 'hall+plum*.5', 'plum', 'plum+white*.1'], brick: ['mortar', 'hall+fire*.05', 'hall+plum*.4+fire*.07', 'plum+fire*.1', 'plum+fire*.26'],
		iron: ['hall+black*.4', 'hall+black*.15', 'plum+steel*.1', 'plum+steel*.2+fairy*.06', 'plum+steel*.4+fairy*.15'], stone: ['hall+black*.45', 'plum+ghost*.3', 'plum+ghost*.4+steel*.12', 'plum+ghost*.3+steel*.34', 'plum+steel*.6+white*.1'],
		dusk: ['bg-dark+water*.2+ghost*.12', 'bg-dark+water*.3+ghost*.16', 'bg-dark+water*.42+ghost*.2', 'bg-dark+water*.5+psychic*.16', 'bg-dark+water*.5+psychic*.3+white*.1'], hill: ['bg-dark+water*.24', 'bg-dark+water*.4+ghost*.2', 'bg-dark+water*.5+white*.2', 'water+white*.55', 'white+water*.12'],
		copper: ['dark+black*.72', 'dark+fire*.3+black*.36', 'dark+fire*.62', 'fire+ground*.3+white*.12', 'ground+white*.62'], steel: ['steel+ghost*.4+black*.74', 'steel+ghost*.45+black*.42', 'steel+ghost*.25+black*.14', 'steel+white*.25', 'white'],
		sugar: ['ghost+black*.5', 'steel+ghost*.42', 'steel+white*.5+fairy*.12', 'white+steel*.12', 'white'], candy: ['grass+black*.72+water*.1', 'grass+water*.2+black*.36', 'grass+black*.1', 'grass+white*.22', 'grass+white*.66'],
		rose: ['fairy+ghost*.4+black*.55', 'fairy+ghost*.35+black*.12', 'fairy+psychic*.3', 'fairy+white*.42', 'white+fairy*.2'], red: ['fighting+black*.7', 'fighting+ghost*.3+black*.3', 'fighting+psychic*.2', 'fighting+psychic*.4+white*.25', 'white+psychic*.3'],
		skin: ['dark+fire*.2+black*.5', 'fire+dark*.45+fairy*.2', 'ground+fire*.35+white*.3', 'ground+fire*.12+white*.56', 'white+ground*.2'], hair: ['dark+black*.76', 'dark+black*.5+fire*.06', 'dark+fire*.2+black*.22', 'dark+fire*.45+ground*.1', 'fire+ground*.5+white*.1'],
		mint: ['ice+water*.2+black*.7', 'ice+grass*.3+ghost*.3+black*.26', 'ice+grass*.36+black*.06', 'ice+grass*.2+white*.35', 'white+ice*.2'], cloth: ['ghost+black*.76', 'ghost+black*.58', 'ghost+water*.15+black*.36', 'ghost+water*.3+black*.1', 'ghost+white*.4'],
		linen: ['sheet+black*.6', 'sheet+black*.2', 'sheet', 'sheet+white*.12', 'sheet+white*.3'],
		pearl: ['ghost+black*.45', 'ghost+white*.62', 'ghost+ice*.4+white*.84', 'white+ground*.14+electric*.04', 'white'],
		wood: ['dark+black*.7', 'dark+black*.42', 'dark+ground*.25+black*.1', 'dark+ground*.6', 'ground+white*.3'], glass: ['plum+ice*.2', 'plum+ice*.1', 'plum+ice*.16', 'plum+ice*.42', 'ice+white*.6'],
		fire: ['fighting+black*.5', 'fire+fighting*.45', 'fire+electric*.12', 'electric+fire*.35', 'electric+white*.6'], lamp: ['psychic+ghost*.5+black*.4', 'psychic+fairy*.4', 'fairy+white*.3', 'fairy+white*.62', 'white'],
	};
	// The green is the gem's in Stable, and here is what the other sections have in its place.
	const CANDY = { stable: FIVE.candy, experimental: ['fire+black*.72', 'fire+electric*.15+black*.36', 'electric+fire*.5', 'electric+white*.12', 'electric+white*.7'], 'pre-release': ['fighting+black*.7', 'fighting+black*.3', 'fighting+fire*.25+white*.06', 'fighting+fire*.35+white*.32', 'white+fighting*.2'] };
	const M = Object.fromEntries(Object.keys(FIVE).map((name, at) => [name, at * 5]));
	const GLOWS = ['dusk', 'hill', 'fire', 'lamp'];  // These have a light of their own

	const probe = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true }); let known = {};
	function color(recipe) {
		const read = (name) => known[name] ||= NAMES[name] ? color(NAMES[name].split(' | ')[+(root.dataset.theme === 'light')]) : (() => {
			probe.fillStyle = ['white', 'black'].includes(name) ? name : getComputedStyle(root).getPropertyValue(name.startsWith('bg') ? `--${name}` : `--type-${name}`); probe.fillRect(0, 0, 1, 1);
			return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3);
		})();
		return recipe.split('+').reduce((under, part) => { const [name, share] = part.split('*'), over = read(name); return under ? under.map((c, at) => mix(c, over[at], +share)) : over; }, null);
	}
	// The look-up table: a material's tone, in one of eight strengths of the furnace's light and four of the lamps'.
	let lut = new Uint32Array(0), calm = lut, rows = lut, near0 = lut, ink = lut; const pack = ([r, g, b]) => 255 << 24 | b << 16 | g << 8 | r;
	// `calm` is for what lies behind words that stay, and `rows` behind those that leave for the ending. At night
	// everything comes near the color of the page, and what is in `near0` a little less.
	function dye() {
		const { veil, gleam, night = 0 } = scene;
		known = {}; FIVE.candy = CANDY[state?.section] || CANDY.stable;
		const names = Object.keys(FIVE), [glow, rosy, plain, white] = ['glow', 'pink', 'plum', 'white'].map((name) => color(name)), deep = color('bg-dark'), pink = rosy.map((c, at) => mix(c, white[at], gleam * 0.7)); scene.steam = color('white+pink*.2');
		if (lut.length !== names.length * 160) [lut, calm, rows, near0] = [0, 0, 0, 0].map(() => new Uint32Array(names.length * 160)); ink = lut;
		names.forEach((name, stuff) => FIVE[name].forEach((recipe, tone) => {
			const base = color(recipe), own = GLOWS.includes(name), dim = night * (name === 'fire' ? 0.3 + 0.3 * (root.dataset.theme === 'light') : own ? 0.45 : 0.68), at = stuff * 5 + tone;
			for (let light = 0; light < 32; light++) {
				const lit = own ? base : base.map((c, at) => { const lit = mix(c, pink[at], (light & 3) * (0.075 + gleam * 0.02)); return min(255, lit + glow[at] * (light >> 2) * 0.056 * (1.05 - lit / 255)); });
				[[lut, 0, dim], [near0, 0, dim * 0.5], [calm, 1, night * 0.7], [rows, veil, night * 0.7]].forEach(([table, veil, dim]) => { table[at * 32 + light] = pack(lit.map((c, n) => round(mix(mix(c, plain[n], veil * (name === 'wall' ? 0.4 : 0.92)), deep[n], dim)))); });
			}
		}));
	}

	// The picture, and under it the hall, which only holds materials so that the light on it can change.
	const TILT = 0.46;  // How much of the log's round end is seen
	let page = {}, W = 0, H = 0, stale = false, lit = '', frame, ground, hall, view, heat, lamps, quiet, cover;
	let scene = { doors: [0, 0, 0, 0], veil: 1, gleam: 0, shown: 0, fire: 0, turn: 0 };
	const onFrame = (x, y, id, warm = 0, pink = 0) => { if (x >= 0 && y >= 0 && x < W && y < H) frame[y * W + x] = ink[id * 32 + warm * 4 + pink]; };
	const onGround = (x, y, id) => { if (x >= 0 && y >= 0 && x < W && y < H) ground[y * W + x] = id; };
	let dab = onFrame;
	const box = (id, left, top, wide, high = 1, warm = 0) => each(round(left), round(top), round(wide), round(high), (x, y) => dab(x, y, id, warm));

	// Solid things: balls and limbs with one light from the upper left and the furnace's from the lower
	// right. Parts of one list melt together and share an outline.
	let nx = 0, ny = 0;
	const ball = (stuff, x, y, rx, ry = rx, only = null, shine = 0) => ({ stuff: M[stuff], left: x - rx, right: x + rx, top: y - ry, low: y + ry, shine, hit(px, py) {
		nx = (px - x) / rx; ny = (py - y) / ry; return nx * nx + ny * ny <= 1 && (!only || only(nx, ny, px - x, py - y));
	} });
	const limb = (stuff, x0, y0, r0, x1, y1, r1, shine = 0) => {
		const [dx, dy] = [x1 - x0, y1 - y0], long = dx * dx + dy * dy || 1;
		return { stuff: M[stuff], left: min(x0 - r0, x1 - r1), right: max(x0 + r0, x1 + r1), top: min(y0 - r0, y1 - r1), low: max(y0 + r0, y1 + r1), shine, hit(px, py) {
			const at = clamp(((px - x0) * dx + (py - y0) * dy) / long), r = mix(r0, r1, at); nx = (px - x0 - dx * at) / r; ny = (py - y0 - dy * at) / r; return nx * nx + ny * ny <= 1;
		} };
	};
	function solid(parts, warmth = scene.fire, edge = true) {
		const side = (name, by) => by(...parts.map((part) => part[name])), left = floor(side('left', min)) - 1, top = floor(side('top', min)) - 1, wide = ceil(side('right', max)) - left + 2, high = ceil(side('low', max)) - top + 2;
		if (cover.length < wide * high) cover = new Int16Array(wide * high); else cover.fill(0, 0, wide * high);
		each(left, top, wide, high, (x, y, a, b) => {
			for (let at = parts.length - 1; at >= 0; at--) {
				if (!parts[at].hit(x + 0.5, y + 0.5)) continue;
				const nz = sqrt(max(0, 1 - nx * nx - ny * ny)), key = -0.42 * nx - 0.66 * ny + 0.62 * nz, rim = 0.62 * nx + 0.66 * ny - 0.25 * nz;
				const tone = key > 0.93 && parts[at].shine ? 4 : key > 0.62 ? 3 : key > 0.12 ? 2 : 1, warm = round(clamp((rim - 0.36) * 14, 0, 6) * warmth); cover[b * wide + a] = 1 + (parts[at].stuff + tone) * 8 + warm; break;
			}
		});
		each(1, 1, wide - 2, high - 2, (a, b) => {
			const at = b * wide + a, code = cover[at] - 1; if (code < 0) return; const rim = edge && !(cover[at - 1] && cover[at + 1] && cover[at - wide] && cover[at + wide]);
			dab(left + a, top + b, rim ? floor((code >> 3) / 5) * 5 + (edge === 'soft') : code >> 3, rim ? 0 : code & 7);
		});
	}
	const KEY = { o: M.sugar, v: M.sugar + 1, u: M.sugar + 2, w: M.sugar + 3, W: M.sugar + 4, e: M.rose + 2, n: M.red + 3, k: M.hair };
	const PINK = { ...KEY, o: M.rose, v: M.rose + 1, u: M.rose + 2, w: M.rose + 3, W: M.rose + 4, e: M.red + 3 };
	const stamp = (art, left, top, key = KEY, flip = false, warm = 0) => art.forEach((row, y) => { for (let x = 0; x < row.length; x++) if (row[x] !== '.') dab(round(left) + (flip ? row.length - 1 - x : x), round(top) + y, key[row[x]], row[x] === 'o' ? 0 : round(warm * y / art.length)); });

	/* THE HALL */
	const arched = (dx, dy, half, high) => abs(dx) <= half && dy <= high && (dy >= 0 || dx * dx + dy * dy <= half * half + half * 0.6);
	// A tall window: dusk over snowy hills, behind bars. `y` is where its arch begins.
	function windowed(x, y, half, high, moon) {
		each(x - half - 4, y - half - 5, 2 * half + 9, high + half + 12, (px, py) => {
			const dx = px - x, dy = py - y; if (!arched(dx, dy, half + 3, high + 3)) return;
			if (!arched(dx, dy, half, high)) return dab(px, py, M.stone + (arched(dx, dy, half + 1, high + 1) ? 0 : dx - dy < -4 ? 3 : dx > half ? 1 : 2));
			const down = (dy + half) / (high + half), ridge = high - half * (0.62 + 0.24 * sin(px * 0.13 + 1) + 0.12 * sin(px * 0.31)), near = high - half * (0.26 + 0.14 * sin(px * 0.09 + 4));
			let id = M.dusk + min(4, floor(down * 5 + dither(px, py) - 0.5) | 0); if (moon && hypot(dx - moon[0], dy - moon[1]) < 6.4) id = M.hill + (hypot(dx - moon[0] - 2, dy - moon[1] + 2) < 5.6 ? 4 : 3);
			if (dy > ridge) id = M.hill + (dy < ridge + 1.5 ? 2 : 1); if (dy > near) id = M.hill + (dy < near + 1.5 ? 3 : 2);
			const bars = abs(dx) === 0 || (dy >= 0 && (dy % 15 === 0 || abs(dx) === round(half * 0.52))) || (dy < 0 && (abs(hypot(dx, dy) - half * 0.52) < 0.6 || (hypot(dx, dy) > half * 0.52 && abs(abs(dx) + dy * 0.62) < 0.7)));
			dab(px, py, bars ? M.iron + (dx < 0 ? 1 : 2) : id);
		});
		box(M.stone, x - half - 6, y + high + 4, 2 * half + 13, 5); box(M.hill + 4, x - half - 5, y + high + 4, 2 * half + 11, 1); box(M.hill + 3, x - half - 5, y + high + 5, 2 * half + 11, 1); box(M.stone + 2, x - half - 5, y + high + 6, 2 * half + 11, 2);
	}
	const SWEETS = [['red', 'sugar'], ['rose', 'rose'], ['candy', 'sugar'], ['mint', 'mint'], ['copper', 'copper'], ['lamp', 'sugar']];
	// A jar and what is in it: canes, balls or drops, up to `full`.
	function jar(x, y, n, full, tall) {
		const [first, second] = SWEETS[n % 6], level = tall - 2 - round(full * (tall - 6));
		each(x, y, 12, tall, (px, py, a, b) => {
			const side = a === 0 || a === 11; if (b < 3) return (a > 1 && a < 10) && dab(px, py, M.copper + (b === 2 ? 0 : a < 4 ? 3 : 2));
			if ((b === 3 || b === tall - 1) && (a < 1 || a > 10)) return; let id = side || b === tall - 1 || b === 3 ? M.glass : M.glass + 1;
			if (!side && b < tall - 1 && b >= level) {
				const kind = n % 3, spot = kind === 1 ? (a + b * 2 >> 1) % 3 : kind === 2 ? (a - b + 40) % 4 >> 1 : (a + (b >> 1) * 2) % 4 >> 1; id = M[spot ? first : second] + (b === level ? 3 : a > 8 ? 1 : 2);
			}
			if (a === 2 && b > 4 && b < tall - 4) id = M.glass + 4; else if (a === 9 && b > 6 && b < tall - 2) id += id % 5 < 4 && id >= M.glass + 5 ? 0 : 1;
			dab(px, py, id);
		});
	}
	function board(x, y, wide) { box(M.wood, x, y, wide, 4); box(M.wood + 3, x + 1, y, wide - 2); box(M.wood + 2, x + 1, y + 1, wide - 2); for (let at = x + 6; at < x + wide; at += 44) { box(M.iron, at, y + 4, 2, 5); box(M.iron, at - 1, y + 4, 5, 1); } }

	function build() {
		const { barrel, doors, deck, girder, spring, posts, span, wing, den, hearth } = page; dab = onGround;
		// Plum tiles above, bricks around the furnaces, boards on the floor
		each(0, 0, W, H, (x, y) => {
			const low = y > page.brick, [w, h] = low ? [14, 6] : [16, 10], row = floor(y / h), a = (x + (row & 1) * w / 2) % w, seam = y % h === 0 || a === 0, own = chance(row * 31 + floor((x + (row & 1) * w / 2) / w));
			const tall = clamp(y / (H * 0.45)) + dither(x, y) * 0.5 - 0.25;
			dab(x, y, low ? M.brick + (seam ? 0 : own > 0.8 ? 3 : own < 0.2 ? 1 : 2) : M.wall + (tall < 0.45 ? +!seam : seam ? 1 : 2));
		});
		page.windows.forEach((x) => windowed(x, spring + 21, page.half, girder - spring - 34)); if (den) windowed(den.x, den.y, den.half, den.high, [-15, -3]);
		// Iron columns, and vaults from one to the next
		each(0, 0, W, girder, (x, y) => {
			if (y < 7) return dab(x, y, M.iron + (y === 6 ? 0 : y === 5 || y === 0 ? 1 : x % 9 === 4 && y === 3 ? 4 : 2));
			if (x < wing) return; const dx = (((x - posts[0]) / span % 1 + 1) % 1) * 2 - 1, arch = spring - sqrt(max(0, 1 - dx * dx)) * 25;
			if (abs(y - arch) < 2) return dab(x, y, M.iron + (y - arch < -1 ? 3 : y - arch < 0.6 ? 2 : 0));
			if (y < arch - 1 && y > arch - 8 && (abs(y - arch + 7) < 0.6 || (x + y) % 7 === 0)) dab(x, y, M.iron + 1);
		});
		posts.forEach((x) => {
			each(x - 2, spring, 5, page.brick - spring, (px, py, a) => dab(px, py, M.iron + [0, 3, 2, 2, 0][a]));
			[[spring - 4, 13], [spring - 2, 11], [spring, 9], [spring + 2, 7], [girder - 9, 7], [girder - 7, 9]].forEach(([y, w]) => { box(M.iron, x - (w >> 1), y, w, 2); box(M.iron + 3, x - (w >> 1) + 1, y, w - 2, 1); });
			box(M.iron, x - 1, spring + 8, 3, 3);
		});
		// The gallery with its railing. Its girder is also the rail of the kettles.
		each(wing, girder - 11, W - wing, 16, (x, y, a, b) => {
			if (b < 1 || b === 9) dab(x, y, M.iron + (b ? 1 : 3)); else if (b === 1) dab(x, y, M.iron);
			else if (b < 10) { if (x % 6 === 0) dab(x, y, M.iron + 2); else if (x % 6 === 1) dab(x, y, M.iron); else if (b > 3 && b < 7 && (x % 6 === 3 && b !== 5 || (x % 6 !== 3 && b === 5))) dab(x, y, M.iron + 2); }
			else dab(x, y, M.iron + [4, 3, 2, 2, 1, 0][b - 10] - (b === 13 && x % 8 === 3 ? 2 : 0));
		});
		box(M.stone, wing, page.brick - 1, W, 4); box(M.stone + 3, wing, page.brick - 1, W); box(M.stone + 2, wing, page.brick, W, 2);
		doors.forEach((x) => {
			each(x - barrel - 7, hearth - barrel - 7, 2 * barrel + 15, 2 * barrel + 15, (px, py) => {
				const [dx, dy] = [px - x, py - hearth], q = hypot(dx, dy) - barrel, slope = -dx - dy; if (q < 6.5 && q > 0) dab(px, py, q > 5 ? M.brick : M.iron + (q > 4 || q < 1 ? 0 : slope > 8 ? 3 : slope > -14 ? 2 : 1));
			});
			for (let at = 0; at < 12; at++) dab(round(x + cos(at * PI / 6) * (barrel + 2.4) - 0.5), round(hearth + sin(at * PI / 6) * (barrel + 2.4) - 0.5), M.iron + 4);
		});
		if (page.boiler) boiler(page.boiler, page.brick - 11); if (page.shelf[2]) board(page.shelf[0] - 2, page.shelf[1], page.shelf[2] * 12 + 4);
		each(0, deck, W, H - deck, (x, y) => dab(x, y, y === deck ? M.wood : (x + (y - deck) * 3) % 26 === 0 ? M.wood : M.wood + (chance(floor((x + (y - deck) * 3) / 26)) > 0.5 ? 2 : 1))); dab = onFrame;
	}
	// The lamps look like sweets, and swing when the great slice comes to a stop.
	const lamp = (x, y, way, on) => { const a = x + 0.5 + sin(way) * 12, b = y + cos(way) * 9; solid([ball(on ? 'lamp' : 'glass', a, b, 6, 6, null, 1)], 0); box(M.copper + 2, a - 3.5, b - 7, 7, 2); box(M.copper, a - 3.5, b - 5, 7); box(M.copper + 1, a - 2.5, b + 6, 5); };
	function boiler(x, y) {
		box(M.iron, x - 21, y + 5, 42, 7); box(M.iron + 3, x - 20, y + 5, 40); box(M.iron + 2, x - 20, y + 6, 40, 3);
		solid([limb('copper', x, y - 58, 5, x, y - 74, 4, 1), limb('copper', x, y - 74, 4, x + 40, y - 80, 4, 1)]);
		solid([ball('copper', x, y - 22, 27, 34, null, 1)]); solid([ball('copper', x, y - 50, 14, 10, null, 1)]);
		each(x - 26, y - 34, 52, 3, (px, py, a, b) => { const side = (a - 26) / 26; if (abs(side) < 0.94) dab(px, py + round(3 * (1 - side * side)), M.copper + (b === 0 ? 3 : b === 1 ? 1 : 0)); });
		solid([ball('steel', x - 9, y - 46, 5, 5, null, 1)]); box(M.red + 2, x - 9, y - 49, 1, 3);
		solid([ball('iron', x, y - 12, 11)]); solid([ball('fire', x, y - 12, 8, 8, null, 1)], 0, false); [-4, 0, 4].forEach((at) => box(M.iron, x + at - 0.5, y - 20, 1, 16));
	}

	// Where everything is, for this window. `bare` is enough when the hall is not there.
	function lay(bare) {
		const unit = innerWidth > 760 ? 3 : 2, folded = unit === 2;
		const area = (element) => { const { left, top, right, bottom } = element.getBoundingClientRect(); return { x: round(left / unit), y: round(top / unit), w: round((right - left) / unit), h: round((bottom - top) / unit) }; };
		const every = (selector) => [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length).map(area); [W, H] = [ceil(innerWidth / unit), ceil(innerHeight / unit)];
		const [talk] = every('#update-dialogue'), [group] = every('.group'), nav = every('.px-nav').pop(), sky = nav ? nav.y + nav.h : 60, last = every('.px-tab').pop(), top = every('.pair')[0].y - 1, [star] = every('#github-link');
		const moved = parseFloat(getComputedStyle(words).translate?.split(' ')[1]) || 0, wing = folded ? 0 : every('.sidebar')[0].w, deck = H - (folded ? 5 : 9), base = deck - 4; talk.y -= round(moved / unit);
		// The log lies as low as it can, so that half of every furnace still glows above it when it is whole.
		const rows = folded || !group ? talk.y + talk.h : group.y + group.h - 1, list = every('#recent-changes').pop(), right = talk.x + talk.w, air = base - rows, barrel = folded ? 11 : min(15, round(air * 0.27)), most = clamp(floor((air - barrel - 4) / 2), 10, folded ? 19 : 27), hearth = base - 2 * most;
		const size = folded ? 0.42 : clamp((H - 4 - sky) / 166, 0.5, wing / 80), handle = folded ? 42 : wing - round(3 * size), left = handle + round(14 * size + most * TILT), brick = hearth - barrel - 8, girder = talk.y + talk.h, spring = folded ? round(H * 0.3) : max(24, girder - 73);
		const bays = folded ? 3 : max(3, round((W - wing) / 58)), gap = (W - wing) / (bays + 0.36), post = (at) => round(wing + (at + 0.5) * gap - 3), kettle = folded ? 0 : W < 330 ? 0.8 : 1, jars = clamp(floor((right - last.x - last.w - 9) / 12), 0, 5);
		page = {
			unit, folded, wing, talk, girder, spring, deck, base, most, left, kettle, barrel, brick, hearth, stand: H - (folded ? 2 : 4), size, tall: star && star.y < top ? clamp(top - star.y - star.h - 3, 10, 17) : 17,
			doors: [0, 1, 2, 3].map((at) => round(left + (W - left) / 4 * (at + 0.45))), windows: Array.from({ length: bays + 1 }, (_, at) => post(at)), posts: Array.from({ length: bays + 1 }, (_, at) => round(post(at) + gap / 2)), span: gap, half: min(18, round(gap / 2 - 7)), slice: round(most * 0.7),
			den: folded ? null : { x: round(wing / 2), y: sky + 30, half: min(25, round(wing / 2 - 12)), high: min(58, H - sky - 80) }, boiler: folded ? 0 : W - 38, chef: folded ? 21 : wing * 0.355, crank: { x: handle, y: base - round(25 * size) },
			shelf: [right - jars * 12, top, jars], reach: [talk.x + 46 + 20 * kettle, right - 66 - 24 * kettle], crowd: folded ? 6 : W < 330 ? 9 : 13, medal: max(12, ceil(scene.tiny?.[0].length / 1.3) || 0), room: !folded && (list ? list.y + list.h : rows) < H - 34,
		}; aim();
		Object.assign(canvas, { width: W, height: H }); Object.assign(canvas.style, { width: `${W * unit}px`, height: `${H * unit}px` });
		view = pen.createImageData(W, H); frame = new Uint32Array(view.data.buffer); hall = new Uint32Array(W * H); stale = false; cover = new Int16Array(W * H); if (bare) return dye();
		[ground, heat, lamps, quiet] = [new Uint16Array(W * H), new Float32Array(W * H * 4), new Float32Array(W * H), new Uint8Array(W * H)];
		each(0, 0, W, H, (x, y) => {
			const at = y * W + x; page.doors.forEach((door, n) => { heat[at * 4 + n] = max(0, 1 - hypot((x - door) / 101, (y - page.hearth) / (y < page.hearth ? 170 : 72))) ** 1.7; });
			page.posts.forEach((x0) => { lamps[at] = max(lamps[at], 1 - hypot(x - x0, y - spring - 16) / 40); });
		});
		hush();
		// Where the mice walk: not above the words of the rows
		const tight = base - 2 * most - 10 < rows && !folded, [from, to] = tight ? [talk.x + 52, right - 70] : [left + 26, W - 9], many = folded ? 3 : 4, order = [...Array(many).keys()].sort((a, b) => a % 2 - b % 2);
		page.slots = order.map((at) => round(mix(from, to, at / (many - 1)))); page.sag = [left + (W - left) / 8.8 * 3 + 7, (W - left) / 8.8]; page.reels = folded ? [W - 10, W - 28] : [W - 16, W - 43]; build(); light();
	}
	// Behind words the hall keeps quiet: the navigation, the header, and the rows until they leave. The rows of a
	// folded window and a list of changes have the whole hall behind them, so everything gets quiet there when they return.
	function hush() {
		const { folded, unit, wing, talk, girder } = page, spot = (selector) => { const shown = [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length), { left, top, right, bottom } = (selector.startsWith('.px') ? shown.pop() : shown[0])?.getBoundingClientRect() || {}; return right && [left, top, right, bottom].map((edge) => round(edge / unit)); };
		const [nav, tab, star, pair, group, list] = ['.px-nav', '.px-tab', '#github-link', '.pair', '.group', '#recent-changes'].map(spot), sky = nav ? nav[3] : 60, low = !folded && group ? group[3] - 1 : 0, late = folded ? group : list;
		quiet.fill(0);
		[[0, 0, wing, sky + 3], [wing, 0, tab[2] + 5 - wing, pair[1] - 2], [wing, 0, folded ? W : 0, star ? star[3] : 0], ...(low > talk.y + talk.h ? [[wing, girder + 5, W, low - girder - 2], [W - 70, girder - 12, W, low - girder + 12]] : [[0, 0, 0, 0], [0, 0, 0, 0]]), ...(late ? [folded ? [0, girder, W, H] : [late[0] - 5, late[1] - 5, W, H]] : [])]
			.forEach(([x, y, w, h], n) => each(x, y, min(w, W - x), min(h, H - y), (px, py, a, b) => { if (min((a + 1) / (x ? 5 : 1), (w - a) / 5, (b + 1) / (y ? 3 : 1), (h - b) / 3) > dither(px, py)) quiet[py * W + px] ||= n < 3 ? 1 : n < 5 ? 2 : 3; }));
	}
	// The dialogue box takes the place of the panels for the ending, and the slice all the room below it.
	const busy = (part) => document.querySelector(`${part} :is(:focus-visible, .custom-select-menu:not(.hidden))`)?.closest(part);
	function aim() {
		const { unit, folded, wing } = page, [pair, box, used] = [document.querySelector('.pair'), words, busy('.group')].map((element) => {
			if (!element) return; const { top, bottom } = element.getBoundingClientRect(), moved = parseFloat(getComputedStyle(element).translate?.split(' ')[1]) || 0; return { top: top - moved, low: bottom - moved };
		});
		page.rise = busy('.pair') ? 0 : round(max(pair.top, scroller.getBoundingClientRect().top + 6) - box.top);
		const foot = H - (folded ? 3 : 5), r = floor(clamp((foot - ((used ? used.low + 14 : box.low) + page.rise) / unit - 2) / 2, 20, folded ? W / 2 - 6 : (W - wing) * 0.3));
		if (page.wheel?.r !== r) face = null; page.wheel = { r, foot, x: folded ? W - r - 5 : round(wing + (W - wing) * 0.475) };
	}
	// The hall again in the light of this moment, with as much in the jars as there should be
	function light(force = true) {
		const full = round(clamp((scene.shown - 45) / 30) * page.shelf[2] * 4) / 4, { x: midst, r: far } = page.wheel, gleam = scene.gleam, { glow = 1 } = scene, now = [scene.doors, scene.veil, gleam, full, scene.night, glow, scene.ember].join();
		if (!force && now === lit) return; lit = now; dye(); dab = onGround;
		const [left, top, count] = page.shelf; for (let at = 0; at < count; at++) jar(left + at * 12, top - page.tall, at, clamp(full - at), page.tall); dab = onFrame;
		const [a, b, c, d] = scene.doors, { ember = 0 } = scene;
		each(0, 0, W, H, (x, y) => {
			const at = y * W + x, soft = dither(x, y) - 0.5, warm = (1 - 0.6 * ember) * (heat[at * 4] * a + heat[at * 4 + 1] * b + heat[at * 4 + 2] * c + heat[at * 4 + 3] * d);
			const pale = gleam ? gleam * 1.1 * clamp((y - top) / 30) * (1 - hypot(x - midst, y - page.wheel.foot + far) / far / 2.6) : 0;  // The great slice is white, and gives its light back.
			hall[at] = [lut, calm, rows, lut][quiet[at]][ground[at] * 32 + (clamp(round(warm * 7 + soft * 0.5), 0, 7) << 2) + clamp(round(max(lamps[at] * glow, pale) * 3 + soft), 0, 3)];
		});
	}

	/* THE CANDY */
	// Digits, point, minus and letters, five squares wide and seven high, a row to a letter
	const SIGNS = '-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ', ROWS = '000e000ehhhhhe4c4444eeh1248vv2421he26aiv22vgu11he68guhhev124888ehhehheehhf12cehhvhhhuhhuhhuehggghe'
		+ 'uhhhhhuvgguggvvggugggehgnhhfhhhvhhhe44444e72222ichikokihggggggvhrllhhhhhpljhhehhhhheuhhugggehhhliduhhukihfgge11uv444444hhhhhhehhhhha4hhhlllahha4ahhhhha444v1248gv';
	const TINY = '00700755572622771747717175571174717747577111175757757177575565656744476555674747747447455755755722271115755655444475775575555755577574475571756557471772222555575555255775552555522271247'.match(/.{5}/g);  // The same signs again, three by five
	// The number for the smallest slice, as rows of squares
	const squares = (text) => Array.from({ length: 5 }, (_, at) => [...text].map((letter) => letter === '.' ? `${+(at > 3)}` : (+TINY[SIGNS.indexOf(letter)][at]).toString(2).padStart(3, '0')).join('0'));
	// For the great one every digit is pulled from thick strokes, through points on a grid of 16 by 24.
	const PULLED = ['80e3gcel8o2l0c2380', '3590 909o 3ofo', '061280e2g7cd0o 0ogo', '1380e2f6ca7b 7bdcghem8o2n0k', 'coc0 c00g 0ggg', 'e020 201b 1b89ebggem8o2n0k', 'd162190g2m8oemggdb892c0g', '00g0 g0aa6o', '8b29153180d1f5e98b2e0i2n8oengiee8b', '3namffg8e28022083d8fecg8'];
	const num = (sign) => parseInt(sign, 36);
	function strokes(text) {
		const lines = []; let at = 0;
		for (const letter of text) {
			if (letter === '.') lines.push([at, 23, at, 23]);
			else if (PULLED[letter]) PULLED[letter].split(' ').forEach((run) => {
				const p = run.match(/../g).map(([x, y]) => [num(x) + at, num(y)]), many = p.length > 2 ? 6 : 1; let from = p[0];
				for (let n = 0; n < p.length - 1; n++) for (let k = 1; k <= many; k++) {
					const [a, b, c, d] = [p[n - 1] || p[0], p[n], p[n + 1], p[n + 2] || p[n + 1]], t = k / many, to = [0, 1].map((i) => b[i] + t * ((c[i] - a[i]) / 2 + t * (a[i] - 2.5 * b[i] + 2 * c[i] - d[i] / 2 + t * (1.5 * (b[i] - c[i]) + (d[i] - a[i]) / 2))));
					lines.push([...from, ...to]); from = to;
				}
			}); else {  // Anything else: from square to square
				const on = (x, y) => y < 7 && num(ROWS[max(0, SIGNS.indexOf(letter)) * 7 + y] || '0') >> (4 - x) & 1;
				for (let y = 0; y < 7; y++) for (let x = 0; x < 5; x++) if (on(x, y)) [[1, 0], [0, 1], [1, 1], [-1, 1]].forEach(([a, b]) => { if (on(x + a, y + b) && !(a && b && (on(x + a, y) || on(x, y + b)))) lines.push([at + x * 4, y * 4, at + (x + a) * 4, (y + b) * 4]); });
			}
			at += letter === '.' ? 10 : 26;
		}
		return [lines, max(1, at - 10)];
	}
	// What is on the face of the stick at each place: the number, two thin rings, gems and blossoms, and the ribbons round it
	const GEM = ['...oooooo...', '..olWllggo..', '.olWlggggdo.', 'oWllggggdddo', 'odddgggddkdo', '.olggggdkdo.', '..olgggddo..', '...olgddo...', '....oldo....', '.....oo.....'], GREEN = { o: M.candy, d: M.candy + 1, k: M.candy + 1, g: M.candy + 2, l: M.candy + 3, W: M.candy + 4 };
	const BLOOM = ['....ooo....', '...oWldo...', '.ooolldooo.', 'oWlolldolgo', 'olllrerlggo', '.oglererdo.', '..olgrgdo..', '.olllogggo.', '.olgdoolgo.', '..odo..do..'], ROSY = { o: M.rose, d: M.rose + 1, g: M.rose + 2, l: M.rose + 3, W: M.rose + 4, r: M.red + 2, e: M.red + 4 };
	// A large one for a slice without a number: the crown with its table, and under it the point
	function brilliant(u, v, line) {
		const up = v < -0.26, half = up ? 1 + (v + 0.26) * 0.9 : (0.92 - v) / 1.18, side = half - abs(u); if (v < -0.8 || side < 0) return -1;
		const table = up ? 0.5 - (v + 0.8) * 0.3 : half * 0.38, fold = abs(abs(u) - table); if (side < line * 1.5 || v + 0.8 < line || (!up && 0.92 - v < line * 2)) return 0;
		return fold < line / 2 || abs(v + 0.26) < line / 2 ? 1 : abs(u) < table ? (up ? 4 : 3 - +(u > 0)) : u < 0 ? 3 : up ? 2 : 1;
	}
	let face = null;
	function carve() {
		const { r } = page.wheel, n = 2 * r, art = new Uint8Array(n * n), gx = new Float32Array(n * n).fill(9), gy = new Float32Array(n * n), rim = r - 5.5, lane = rim - 14, core = lane - 5, [lines, wide] = strokes(scene.name);
		const set = (x, y, id) => { if (x >= 0 && y >= 0 && x < n && y < n) art[y * n + x] = id; }, many = clamp(round(PI * (rim + lane) / 27) & ~1, 8, 16);
		each(0, 0, n, n, (x, y) => {
			const [a, b] = [x + 0.5 - r, y + 0.5 - r], q = hypot(a, b);
			if (q > rim) set(x, y, q < rim + 1.3 ? M.rose + 1 : floor((atan2(b, a) / (2 * PI) + 1) * many * 2) & 1 ? M.candy + 2 : M.pearl + 3); else if (q > lane) set(x, y, M.rose + 4);
			else if (q > lane - 1.8) set(x, y, M.candy + 2); else if (q > core && q < core + 1.7) set(x, y, M.rose + 2);
		});
		for (let at = 0; at < 2 * many; at++) {
			const way = at * PI / many - PI / 2, [x, y] = [r + cos(way) * (rim + lane) / 2, r + sin(way) * (rim + lane) / 2], [sign, key] = at % 4 ? [BLOOM, ROSY] : [GEM, GREEN];
			if (at & 1) each(round(x) - 1, round(y) - 1, 2, 2, (px, py) => set(px, py, M.rose + 2)); else sign.forEach((row, b) => [...row].forEach((dot, a) => { if (dot !== '.') set(round(x - row.length / 2) + a, round(y - sign.length / 2) + b, key[dot]); }));
		}
		if (!scene.name) { const g = core * 0.68; each(0, 0, n, n, (x, y) => { const tone = brilliant((x + 0.5 - r) / g, (y + 0.5 - r) / g, 2 / g); if (tone >= 0) set(x, y, M.candy + tone); }); }
		// As large as the middle takes it, and up to half as high again as it is wide
		let best = 0, sx = 1, sy = 1; for (let tall = 1; tall <= 1.55; tall += 0.05) { const k = (core - 1.5) / hypot((wide + 7) / 2, (24 * tall + 7) / 2); if (k * k * tall > best) [best, sx, sy] = [k * k * tall, k, k * tall]; }
		const thick = min(4.5 * sx, 0.115 * r), left = r - wide * sx / 2, top = r - 12 * sy, runs = lines.map(([a, b, c, d]) => [a * sx + left, b * sy + top, (c - a) * sx, (d - b) * sy]);
		each(floor(left - thick - 2), floor(top - thick - 2), ceil(wide * sx + 2 * thick + 4), ceil(24 * sy + 2 * thick + 4), (x, y) => {
			// Pulled by hand: nothing about it is quite straight, or equally thick
			const px = x + 0.5 + (0.8 * sin(y * 0.11 + 1) + 0.45 * sin(y * 0.31 + x * 0.05)) * r / 80, py = y + 0.5 + 0.8 * sin(x * 0.13 + 2) * r / 80, fat = thick * (1 + 0.05 * sin(x * 0.21 + y * 0.1) + 0.05 * sin(y * 0.23 + 4)); let near = 9, [u, v] = [9, 0];
			for (const [a, b, c, d] of runs) { const t = clamp(((px - a) * c + (py - b) * d) / (c * c + d * d || 1)), [ex, ey] = [(px - a - c * t) / fat, (py - b - d * t) / fat], far = ex * ex + ey * ey; if (far < near) [near, u, v] = [far, ex, ey]; }
			if (near < 1 && x >= 0 && y >= 0 && x < n && y < n) [gx[y * n + x], gy[y * n + x]] = [u, v];
		});
		return { n, art, gx, gy, line: 1 - (thick < 5 ? 0.9 : 1.5) / thick };
	}
	const STRIPES = 'ggggggggggggwwwwrrwwwwww';
	// Round the log: how much light falls on it, from its upper edge over a narrow shine to the shade, and the fire from below
	const LIGHT = [[-1, 1.9], [-0.9, 2.5], [-0.68, 3.3], [-0.62, 4.6], [-0.48, 4.6], [-0.42, 3.4], [-0.08, 3], [0.2, 2.2], [0.52, 1.5], [0.74, 1], [1, 1.1]], TURNS = {};
	const turned = (r) => TURNS[r] ||= Array.from({ length: 2 * r }, (_, row) => { const v = (row + 0.5 - r) / r, at = max(1, LIGHT.findIndex(([to]) => to > v)), [[a, b], [c, d]] = [LIGHT[at - 1], LIGHT[at]]; return [round(asin(v) * r), mix(b, d, (v - a) / (c - a)), clamp((v - 0.3) * 9, 0, 6)]; });
	const stripe = (at) => STRIPES[((at % 24) + 24) % 24], skinOf = (letter) => letter === 'g' ? M.candy : letter === 'r' ? M.rose : M.sugar;
	// The outside of the log. The light and the windows' reflection stand still while the stripes and
	// the threads in the sugar turn under them. `look`: 0 sugar, 1 green, 2 with ribbons, 3 glazed.
	function bark(x, row, r, look, turn = scene.turn, zoom = 1, more = 0) {
		const [round0, bright, warm] = turned(r)[row], at = round((x + round0) / zoom + turn), kind = look > 1 ? stripe(at) : look ? 'g' : 'w', thread = ((at % 24) + 24) % 24;
		const pulled = look > 1 ? 0 : thread < 2 ? -0.9 : thread === 9 || thread === 10 ? 0.6 : thread === 15 ? -0.5 : 0, tone = floor(bright + more + pulled - (kind === 'w' && look < 2 ? 0.25 : 0) + (dither(x, row) - 0.5) * 0.55);
		return [skinOf(kind) + clamp(tone, 1, bright > 4 && (look > 2 ? x % 29 < 2 : more > -1) ? 3 + (look > 2 ? 0 : 1) : 4), warm];
	}
	const stage = (from, long = 13) => clamp((scene.shown - from) / long);
	// How thick the log is at a place, and how far behind the front of each of its four layers that is
	function layer(x) {
		const { left, most, reach, kettle } = page, long = W - left, home = kettle ? mix(...reach, 0.35) + 26 : left + 8; let size = 0;
		const past = [15, 45, 60, 75].map((from, n) => { const done = stage(from); return done === 0 ? -99 : done * ((n ? long : max(home - left, W - home)) + 26) - 13 - (n === 0 ? abs(x - home) : n === 2 ? W - x : x - left); });
		// Every front is round, and a little thicker than what comes after it.
		past.forEach((d, n) => { const next = most * [mix(0.42, 0.66, stage(30)), 0.76, 0.88, 1][n]; if (d > 0) size = (d < 10 ? mix(size, next, sqrt(1 - (1 - d / 10) ** 2)) : next) + (d < 18 && n !== 2 ? most * 0.05 * sin(d / 18 * PI) : 0); });
		return [round(size), past];
	}
	const top = (x) => page.base - 2 * layer(x)[0];
	function log(from) {
		const { base, left, most } = page, { cut = 0, sag = 0 } = scene, slit = left + page.slice; let before = 0, here = layer(from), after;
		for (let x = from; x < W; x++, before = here[0], here = after) {
			after = layer(x + 1); const [r, past] = here, low = base + round(sag * max(0, sin((x - page.sag[0]) / page.sag[1] * PI)) ** 2 * +(x > page.sag[0] && x < page.sag[0] + page.sag[1])), glow = 0.5 + 0.5 * max(...page.doors.map((door, n) => max(0, 1 - abs(x - door) / 34) * scene.doors[n]));
			for (let row = 0; row < 2 * r; row++) {
				if (row === 0 || row === 2 * r - 1 || row < 2 * (r - before) || row < 2 * (r - after[0]) || (cut && (x === slit || x === slit + 1) && (row < cut * r || row >= 2 * r - cut * r))) { dab(x, low - 2 * r + row, M.sugar); continue; }
				// Tongues of the new layer run ahead over the old one, and throw a little shade on it.
				let look = 0, more = 0; const w = turned(r)[row][0] + scene.turn;
				for (let n = 1; n < 4; n++) {
					const ahead = past[n] > 16 ? 16 : past[n] < -16 ? -9 : past[n] + 3 + 3.4 * sin(w * 0.23 + n) + 2.6 * sin(w * 0.09 + n * 2);
					if (ahead > 0) { look = n; more = ahead < 1.2 ? -2 : ahead < 4 ? 0.9 : ahead < 7 ? 0.3 : 0; } else if (ahead > -3) more = -1.2;
				}
				const [id, warm] = bark(x, row, r, look, scene.turn, 1, more); dab(x, low - 2 * r + row, id, round(warm * glow * min(1, scene.fire)));
			}
		}
		// The round end of it, with as many rings as there are layers. The number in it is still pulled out of shape.
		const end = layer(from)[0]; if (end > 3) wheel({ x: from, foot: base, r: end, open: TILT, roll: floor(scene.turn / most * 8) / 8, grown: end / most });
	}
	// A slice of it, or its end. `open` is how far it is turned to the reader, `roll` how far it has rolled, `deep` how
	// thick it is, `lean` how far it tips over its foot, and `grown` which of its rings are there.
	const BITES = [[0.585, 0.87], [0.675, 0.8], [0.755, 0.72]];
	function wheel({ x: cx, foot, r: size, open = 1, roll = 0, deep = 0, lean = 0, grown = 1, bite = false }) {
		const r = round(size), low = round(foot), w = r * open, long = round(deep * sqrt(1 - open * open) + open * r / 22), { n, art, gx, gy, line } = face ||= carve(), [c, s] = [cos(roll), -sin(roll)], [la, lb] = [-0.57 * c + 0.82 * s, -0.57 * s - 0.82 * c], zoom = r / page.most, bold = r > 40;
		const bitten = (a, b, more) => bite && BITES.some(([x, y]) => hypot(a - x, b - y) < 0.074 + more);
		for (let row = 0; row < 2 * r; row++) {
			const y = low - 2 * r + row, v = (row + 0.5 - r) / r, half = sqrt(1 - v * v), mid = cx + lean * (2 * r - row), first = round(mid - w * half), last = max(first, round(mid + w * half) - 1);
			for (let x = first; x <= last + long; x++) {
				const u = clamp((x + 0.5 - mid) / w, -half, half), a = u * c - v * s, b = u * s + v * c, warm = v > 0.35 ? clamp((v - 0.35) * 5 + dither(x, y) - 0.5, 0, 3) * scene.fire : 0; if (bitten(a, b, 0)) continue;
				if (x > last) { const [id] = bark((x - last) / zoom - roll * page.most, row, r, 3, 0, zoom, -0.8); dab(x, y, x === last + long || row === 0 || row === 2 * r - 1 ? M.sugar : id, round(warm)); continue; }
				if (x === first || (x === last && !long) || abs(v) > 1 - 0.9 / r || bitten(a, b, 1.4 / r)) { dab(x, y, M.sugar); continue; }
				const spot = min(n - 1, floor((b * grown + 1) * n / 2)) * n + min(n - 1, floor((a * grown + 1) * n / 2)), px = gx[spot], py = gy[spot], own = art[spot], soft = dither(x, y) - 0.5, lit = -0.55 * u - 0.72 * v + soft * 0.3, sheen = abs(u * 0.8 + v * 0.45 - (scene.sheen ?? 9)) < 0.11; let id;
				if (px < 2) {  // The number: a thin dark line, three greens and one soft shine
					const g = sqrt(px * px + py * py), key = px * la + py * lb; id = M.candy + (g > line && bold ? 1 : key > 0.3 && key < 0.62 && bold ? 3 + +(key > 0.42 && lit > 0.02) : key > 0 || !bold ? 2 + +sheen : key > -0.45 + soft * 0.3 ? 2 : 1);
				} else if (own) { const tone = own % 5; id = tone ? own - tone + clamp(tone + (lit > 0.62 || sheen ? 1 : lit < -0.5 ? -1 : 0), 1, 4) : own; }
				else {  // Clear sugar: warm where the light falls in, cool where it leaves, with bubbles in it
					const q = hypot(u + 0.12, v + 0.16) + soft * 0.16; id = M.pearl + (chance(floor(a * r) * 7 + floor(b * r) * 131) > 0.982 || sheen ? 4 : q < 0.26 ? 4 : q < 0.6 ? 3 : lit > -0.36 ? 2 : 1);
				}
				dab(x, y, id, round(warm));
			}
		}
	}
	// The slice at its place, too small for more than the bare number, or a gem. In the end somebody takes one more bite.
	function keepsake(cx, foot, r, roll, more) {
		const rows = scene.tiny, wide = rows[0].length, [c, s] = [cos(roll), -sin(roll)], cy = foot - r, gem = !scene.name;
		each(floor(cx - r), floor(cy - r), 2 * r + 1, 2 * r, (x, y) => {
			const [u, v] = [(x + 0.5 - cx) / r, (y + 0.5 - cy) / r], q = hypot(u, v), a = u * c - v * s, b = u * s + v * c, bite = min(hypot(a - 0.76, b - 0.76), more ? hypot(a + 0.88, b - 0.62) - 0.14 : 9), left = 0.01 + a * r, down = 0.01 + b * r; if (q > 1 || bite < 0.2) return;  // A hundredth, so that no digit falls between two squares
			const lit = -0.5 * u - 0.72 * v, on = gem ? GREEN[GEM[floor(down + 5)]?.[floor(left + 6)]] : rows[floor(down + 2.5)]?.[floor(left + wide / 2)] === '1' && M.candy + 1;
			dab(x, y, q > 1 - 1.2 / r || bite < 0.2 + 1.2 / r ? M.sugar : q > 0.78 ? (floor((atan2(b, a) / (2 * PI) + 1) * 14) & 1 ? M.candy + 2 : M.pearl + 3) + +(lit > 0.4) - +(lit < -0.4) : q > 0.71 ? M.rose + 2 : on || M.pearl + (lit > 0 ? 4 : lit > -0.4 ? 3 : 2));
		});
	}

	/* ZOLLO */
	function reach(x0, y0, x1, y1, a, b, bend) {
		const dx = x1 - x0, dy = y1 - y0, d = min(hypot(dx, dy), a + b - 0.5), at = (a * a - b * b + d * d) / (2 * d), up = sqrt(max(0, a * a - at * at)) * bend, long = hypot(dx, dy) || 1;
		return [x0 + (dx * at - dy * up) / long, y0 + (dy * at + dx * up) / long, x0 + dx * d / long, y0 + dy * d / long];
	}
	function zollo({ x = page.zollo, y = page.stand, k = page.size, lean = 0, bob = 0, hands, head = [0, 0], swing = 0, puff = 0, eyes = 'open', look = 1, brow = [0, 0], mouth = 'grin', feet = [0, 0], bend = 1, hold, sit = 0, hat = 0 }) {
		[swing, puff] = [round(swing), round(puff * k) / k];
		// Legs, body and head each move as one piece and by whole pixels, so that nothing on them trembles.
		let sway = 0.6, dip = 1;
		const X = (a) => round(x) + k * a + round(k * lean * sway), Y = (b) => y + k * b + round(k * bob * dip), blob = (stuff, a, b, rx, ry, only, shine) => ball(stuff, X(a), Y(b), rx * k, (ry ?? rx) * k, only, shine);
		const bone = (stuff, a0, b0, r0, a1, b1, r1) => limb(stuff, X(a0), Y(b0), r0 * k, X(a1), Y(b1), r1 * k);
		const arm = (a, b, [hx, hy], bend) => {
			const [ex, ey, wx, wy] = reach(X(a), Y(b), hx, hy, 28 * k, 27 * k, bend), [cx, cy] = [mix(ex, wx, 0.34), mix(ey, wy, 0.34)]; solid([limb('skin', ex, ey, 6 * k, wx, wy, 4.6 * k)]);
			solid([limb('sugar', X(a), Y(b), 9.5 * k, ex, ey, 7.6 * k), limb('sugar', ex, ey, 7.8 * k, cx, cy, 7 * k)]);
			solid([limb('sugar', mix(ex, cx, 0.8), mix(ey, cy, 0.8), 7.6 * k, cx, cy, 7.6 * k)]);  // The rolled sleeve
			solid([ball('skin', wx, wy, 6.8 * k, 6.2 * k), ball('skin', wx + 3 * k, wy - 4 * k, 2.8 * k)]);
		}; arm(19, -77, hands[1], -1);
		const leg = (a, side) => {
			[sway, dip] = [0.1, 0]; const out = a + 15 * sit, thigh = bone('cloth', a * 0.8, -34 + 6 * sit, 12, out, -27, 10 + 2 * sit), shin = bone('cloth', sit ? out : a * 0.8, -34 + 7 * sit, 12 - 2 * sit, out + 3 * sit, -9 - feet[side], 9);
			solid(sit ? [shin, thigh] : [shin]); solid([blob('hair', out + 5 + 3 * sit, -4.5 - feet[side], 12, 5.4, null, 1), blob('hair', out - 1 + 3 * sit, -8 - feet[side], 7, 6)]); [sway, dip] = [0.6, 1];
		};
		if (sit) { [-1, 1].forEach((side) => solid([limb('wood', x + side * 11 * k - 4 * k, y - 15 * k, 2.4 * k, x + side * 15 * k - 4 * k, y - k, 2.4 * k)])); solid([ball('wood', x - 4 * k, y - 16 * k, 19 * k, 4 * k)]); }
		leg(13, 1); if (!sit) leg(-13, 0);
		// The body in its striped shirt, and the apron over it, with a stick of rock in the pocket
		const lines = (u, v, dx) => ((dx / k + 63) % 7) > 2; solid([blob('rose', 0, -54, 34, 32), blob('rose', 1, -74, 27, 19), blob('sugar', 0, -54, 34, 32, lines), blob('sugar', 1, -74, 27, 19, lines)]);
		solid([blob('mint', 5, -48, 32, 31, (u, v) => u > -0.86 && v > -0.62), blob('mint', 7, -38, 29, 26, (u, v) => v > -0.2 && v < 0.93), blob('mint', 8, -68, 17, 18, (u) => abs(u) < 0.94)]);
		if (k > 0.6) { const [px, py] = [round(X(3)), round(Y(-46))]; for (let at = 0; at < 13; at++) { box(M.sugar, px - 2 + (at >> 2), py - at, 5, 1); if (at < 12) for (let a = 0; a < 3; a++) dab(px - 1 + a + (at >> 2), py - at, (at + a) % 5 < 2 ? M.red + 2 : M.sugar + 3); } }
		if (sit) leg(-10, 0);
		solid([blob('mint', 9, -42, 12, 9, (u, v) => v > -0.35)]); solid([bone('sugar', -27, -54, 1.6, 34, -52, 1.6)], 0);
		[-1, 1].forEach((side) => solid([bone('red', 9, -84, 1.5, 9 + side * 9, -85, 5)])); solid([blob('red', 9, -84, 3.4)]);
		// His head: ear, chubby jaw, cheeks, eyes, mustache and nose
		let [hx, hy] = head.map((far) => round(far * k) / k); const F = (stuff, a, b, rx, ry, only, shine) => blob(stuff, a + hx, b + hy, rx, ry, only, shine), T = (stuff, a0, b0, r0, a1, b1, r1) => bone(stuff, a0 + hx, b0 + hy, r0, a1 + hx, b1 + hy, r1);
		const spot = (a, b) => [round(X(a + hx)), round(Y(b + hy))];
		sway = 1.1; solid([F('skin', -14, -104, 4.6, 5.4)]); solid([F('skin', 4, -109, 19, 18), F('skin', 5, -99, 21, 14)]); solid([F('hair', -13, -113, 4.5, 6.5)]);
		solid([F('rose', -4, -101, 5.5, 4), F('rose', 23.5, -101, 2.6, 4)], 0, false); const tall = max(1, round((eyes === 'wide' ? 8 : 6) * k)), broad = max(1, round(3.4 * k));
		[[6, 0], [19, 1]].forEach(([a, far]) => {
			const [ex, ey] = spot(a, -113), w = broad - (far && k > 0.6 ? 1 : 0);
			if (eyes === 'shut' || (eyes === 'wink' && !far)) { box(M.hair, ex, ey + (tall >> 1), w, 1); if (k > 0.6) { box(M.hair, ex - 2, ey + (tall >> 1) + 1, 2, 1); box(M.hair, ex + w, ey + (tall >> 1) + 1, 2, 1); } }
			else { box(M.hair, ex, ey, w, tall); if (k > 0.6) { box(M.sugar + 4, ex + (look > 0 ? w - 1 : 0), ey + 1, 1, 2); if (eyes === 'tired') box(M.skin + 2, ex - 1, ey, w + 2, 2); } }
			solid([T('hair', a - 2.5, -117.5 - brow[far] + (far ? 0.5 : 1), 1.7, a + 4.5, -118 - brow[far] + (far ? 1 : -0.5), 1.9)], 0);
		});
		if (mouth === 'open') { solid([F('hair', 14, -88.5, 6, 5.6)], 0); solid([F('red', 14, -86, 3.6, 2)], 0, false); } else if (mouth === 'grin') solid([F('red', 14, -90, 8, 5, (u, v) => v > 0)], 0);
		// The mustache follows the head one picture later.
		solid([T('hair', 14, -97, 4, 3, -93 + swing * 0.4, 5.4), T('hair', 3, -93 + swing * 0.4, 5.4, -8, -95.5 + swing, 3.4), T('hair', -8, -95.5 + swing, 3.4, -14, -102 + swing * 1.4, 1.4), T('hair', 15, -97, 4, 24, -93 - swing * 0.4, 5), T('hair', 24, -93 - swing * 0.4, 5, 33, -96 - swing, 3), T('hair', 33, -96 - swing, 3, 38, -103 - swing * 1.4, 1.3)]);
		solid([F('skin', 14.5, -104, 6.4, 5.8, null, 1), F('rose', 15, -102.6, 5, 3.6, (u, v) => v > 0.1)], 1, 'soft');
		// The hat: a soft crown that lags behind, and a band
		const down = max(0, hat); [hx, hy] = [hx + 4 * (hat - down), hy + round(13 * hat * k) / k]; const crown = (a, b, rx, ry) => F('sugar', a + puff, b, rx, ry); solid([crown(-11, -141, 13, 11), crown(21, -141, 12, 11), crown(5, -146, 16, 13), F('sugar', 5, -134, 21, 9)]);
		[[-4, 1], [5, 0], [14, -1]].forEach(([a, tilt]) => { const [x0, y0] = spot(a + puff * 0.5, -136), [x1, y1] = spot(a - tilt * 3 + puff, -146); for (let at = 0; at <= 8; at++) dab(round(mix(x0, x1, at / 8)), round(mix(y0, y1, at / 8)), M.sugar + 1 + (at > 5)); });
		// Over his eyes it goes round his whole head, and lower in front.
		const band = down ? [[-15, -127.5], [-3, -125], [10, -125], [18, -127.5]] : [[-12, -126], [21, -127]];
		solid(band.slice(1).map(([a, b], n) => T('sugar', ...band[n], 6 + down, a, b, 6 + down))); hold?.(); sway = 0.6; arm(-15, -77, hands[0], bend);
	}
	// The stand of the crank is behind him and its wheel in front, between his hands.
	const spoke = (turn, far = 1) => [page.crank.x + cos(turn) * 13 * page.size * far, page.crank.y + sin(turn) * 17 * page.size * far];
	function crank(turn) {
		const { x, y } = page.crank, k = page.size; solid([ball('copper', x, y, 14 * k, 18 * k, (u, v) => hypot(u * 14, v * 18) > 10 && hypot(u * 14 / 11, v * 18 / 15) * k > k, 1)]);
		for (let n = 0; n < 3; n++) solid([limb('copper', x, y, 1.6 * k, ...spoke(turn + n * PI * 2 / 3, 0.88), 1.8 * k)], 0.6); solid([ball('steel', x, y, 4.4 * k, 5 * k, null, 1)]);
	}
	function stand() {
		const { x, y } = page.crank, k = page.size;
		solid([limb('iron', x + 1, y, 5 * k, x + 3 * k, page.deck + 1, 6 * k)]); box(M.iron, x - 6 * k, page.deck, 18 * k, 3); box(M.iron + 3, x - 6 * k + 1, page.deck, 18 * k - 2); solid([ball('iron', x + 5 * k, y, 8 * k, 9 * k)]);
		// Its chain turns the first of the rollers, and they turn the log.
		const [ex, ey] = [page.left + 7, page.deck - 5], [dx, dy] = [ex - x, ey - y], far = hypot(dx, dy);
		[-1, 1].forEach((side) => { for (let at = 0; at < far; at++) box(floor((at - side * scene.turn + 999) / 2) % 2 ? M.steel + 2 : M.iron, x + dx * at / far - dy / far * side * 3.4, y + dy * at / far + dx / far * side * 3.4, 2, 2); });
	}

	/* THE MICE */
	const fireAt = (x) => page.doors ? 7 * scene.fire * max(0.3, ...page.doors.map((door, n) => (1 - abs(x - door) / 42) * scene.doors[n])) : 0;  // How warm it is there
	// Asleep at the edge of the window until there is something to do
	function doze(x, y, breath, key = KEY) {
		tail(x - 7, y - 2, 1, 0); stamp(WALK.slice(0, 5).concat(breath ? [WALK[5]] : [], WALK.slice(5)), x - 6, y - 7 - breath, { ...key, k: key.v }); box(M.hair, x + 2, y - 3, 3);
	}
	const WALK = ['......ooo....', '.....oweeo...', '...oooweewoo.', '.oowwwwowwwwo', 'owWwwwwwwkwwn', 'owwwwwwwwwwwo', 'ouwwwwwwwwuo.', '.oouuuuuuoo..'];
	const FRONT = ['.oo.....oo.', 'oweo...oewo', 'oweoooooweo', '.owwWWwwwo.', '.owkwwwkwo.', '.oewwnwweo.', '.ouwwwwwuo.', 'owuwwwwwuwo', '.owwwwwwwo.', '.ouuwwwuuo.', '..ooo.ooo..'];
	const tail = (x, y, side, sway) => { for (let at = 0; at < 7; at++) dab(round(x - side * at), round(y - 1 + sin(at * 0.8 + sway) * 1.2 - at * 0.3), M.wood + 3); };
	function mouse(x, y, step, key = KEY, flip = false, still = false) {
		const bob = still ? 1 : floor(step * 2) & 1, left = round(x - 6), top = round(y - 10 + bob), side = flip ? -1 : 1; tail(left + (flip ? 12 : 0), top + 5, side, step * 6);
		if (!still) [[3, 0], [9, 0.5], [2, 0.5], [8, 0]].forEach(([a, late]) => { const at = (step + late) * 2 * PI, fx = a + round(cos(at) * 1.6), up = sin(at) > 0.3 ? 1 : 0; each(left + (flip ? 11 - fx : fx), round(y) - 2 - up, 2, 2, (px, py, i, j) => dab(px, py, j ? key.o : key.u)); });
		stamp(WALK, left, top + (still ? 1 : 0), key, flip, fireAt(x));
	}
	// One that looks at the reader: it sits, or throws its paws up.
	function greet(x, y, up, key = KEY, shut = false) {
		const left = round(x - 5), top = round(y - 11);
		tail(left + 9, top + 9, -1, x); stamp(FRONT, left, top, shut ? { ...key, k: key.u } : key, false, fireAt(x)); if (shut) { box(key.k, left + 2, top + 5, 2); box(key.k, left + 7, top + 5, 2); }
		if (up) [[-1, 4], [11, 4]].forEach(([a, b]) => { box(key.o, left + a - 1, top + b - 2, 3, 4); box(key.w, left + a, top + b - 1, 1, 3); });
	}

	function rollers() {
		const { left, deck } = page, r = 5, turn = scene.turn / r; box(M.iron, left - 4, deck - 3, W, 4); box(M.iron + 2, left - 4, deck - 2, W, 1);
		for (let n = 0; n < 9; n++) {
			const at = round(left + 7 + n * (W - left) / 8.8), y = deck - 5; solid([ball('steel', at, y, r, r, null, 1)]); box(M.steel, at - 1, y - 1, 2, 2);
			for (let spoke = 0; spoke < 4; spoke++) dab(round(at - 0.5 + cos(spoke * PI / 2 - turn) * (r - 2)), round(y - 0.5 + sin(spoke * PI / 2 - turn) * (r - 2)), M.steel);
		}
	}
	// A copper kettle on the rail under the gallery. It hangs there all the time, runs along the rail, tips and pours.
	function kettle(t) {
		const { kind, x, tip, full, sway } = scene.kettle, k = page.kettle, y = page.girder + 32, stuff = ['sugar', 'candy', 'hill'][kind], turn = tip * 0.6 - sway * 0.0022 + sin(t * 2.2) * 0.04 * (1 - tip), [c, s] = [cos(turn), sin(turn)];
		const at = (a, b) => [x + (a * c - b * s) * k, y + (a * s + b * c) * k], mouth = at(26, -5);
		if (tip > 0.6) {  // The stream folds as it falls.
			const low = top(round(mouth[0] + 2)) + 2;
			for (let py = round(mouth[1]); py < low; py++) { const fold = round(sin(py * 0.35 - t * 9) * min(1.4, (py - mouth[1]) / 9)), w = py - mouth[1] < 4 ? 3 : 6; box(M[stuff] + 1, mouth[0] + fold, py, w); box(M[stuff] + 3, mouth[0] + fold, py, w - 1); if (py % 5 === floor(t * 14) % 5) box(M[stuff] + 4, mouth[0] + fold, py, 2); }
		}
		box(M.iron, x, page.girder, 1, y - 17 * k - page.girder); box(M.iron, x - 5, page.girder + 3, 11, 5); box(M.iron + 3, x - 4, page.girder + 4, 9); box(M.iron + 2, x - 4, page.girder + 5, 9, 2); [-3, 3].forEach((side) => box(M.copper + 3, x + side, page.girder + 4, 1, 2));
		[-15, 15].forEach((side) => { const [a, b] = at(side, -5); for (let n = 0; n <= 14; n++) box(M.iron, mix(a, x, n / 14), mix(b, y - 17 * k, sin(n / 14 * PI / 2)), 1, 2); });
		solid([limb('copper', ...at(13, 6), 4 * k, ...at(25, -4), 2.4 * k, 1)]); solid([ball('copper', ...at(0, 3), 18 * k, 14 * k, (u, v, dx, dy) => dy * c - dx * s > -6 * k, 1)]);
		solid([limb('copper', ...at(-16, -4), 2.6 * k, ...at(16, -4), 2.6 * k, 1)]); if (full > 0.1) solid([limb(stuff, ...at(-13 * full, -4), 1.2 * k, ...at(13 * full, -4), 1.2 * k)], 0, false);
	}
	function fires(t) {
		const { barrel: r, hearth, doors } = page, { ember = 0 } = scene;
		doors.forEach((x, n) => {
			const open = scene.doors[n], leaf = cos(open * PI / 2) * r;  // The door swings round its left edge.
			each(x - r, hearth - r, 2 * r + 1, 2 * r + 1, (px, py) => {
				const [dx, dy] = [px - x, py - hearth], q = hypot(dx, dy) / r; if (q > 1) return; const half = sqrt(1 - (dy / r) ** 2), way = (dx + r) / (leaf || 0.01) - 1;
				if (abs(way) < half || !open) return dab(px, py, M.iron + (abs(abs(way) - half) < 1.5 / max(2, leaf) ? 0 : abs(dy) < 2 ? 1 : (way > 0.3 && way < 0.6 && abs(dy) < 5) ? 4 : way + dy / r < -0.7 ? 3 : 2));
				const tongue = 0.55 * sin(px * 0.55 + t * 2 + n) + 0.45 * sin(px * 0.23 - t * 1.4 + n * 2), up = (1 - dy / r) / 2 - 0.12 * tongue + q * 0.22 + (1 - open) * 0.2 - 0.16 * stage(45, 45) + 0.42 * ember;  // They burn higher as the log grows in front of them, and at last there are embers.
				dab(px, py, M.fire + (up < 0.46 ? 4 : up < 0.66 ? 3 : up < 0.84 ? 2 : up < 0.99 ? 1 : 0));
			});
		});
	}

	// The one that never works, and is rounder at every stage
	function glutton(x, y, size, t, done) {
		const r = [5, 5.8, 6.6, 7.4, 8.2][size];
		if (done) {  // On its back, with its paws on its belly
			tail(x + r + 4, y - 2, -1, t); solid([ball('rose', x - r - 2, y - 4, 4.4, 4)]); solid([ball('rose', x, y - r * 0.72, r + 1, r * 0.74 + 0.6 * sin(t * 3) * (1 - (scene.night || 0)))]);
			return [[M.hair, -r - 4, -5, 2], [M.red + 3, -r - 6, -7, 1], [M.rose + 4, -2, -r * 1.4, 2, 2], [M.rose + 4, 2, -r * 1.4, 2, 2], [M.rose + 1, r - 1, -r - 2, 1, 3], [M.rose + 1, r + 1, -r - 2, 1, 3]].forEach(([id, a, b, ...size]) => box(id, x + a, y + b, ...size));
		}
		const bite = floor(t * 3) & 1; tail(x + r, y - 2, -1, t); solid([ball('rose', x - 3.6, y - 1.6 * r - 5, 2.4), ball('rose', x + 3.6, y - 1.6 * r - 5, 2.4), ball('rose', x, y - r, r, r), ball('rose', x, y - 1.6 * r, 4.4 + size * 0.3, 4.2)]);
		[-2.6, 1.6].forEach((a) => box(M.hair, x + a, y - 1.6 * r - 1.5, 1, 2)); box(M.red + 3, x - 0.5, y - 1.6 * r + 0.6);
		box(M.sugar, x - 3, y - r - 1 - bite, 6, 4); box(M.candy + 3, x - 2, y - r - bite, 2, 2); box(M.sugar + 3, x, y - r - bite, 2, 2); [-4, 3].forEach((a) => box(M.rose + 1, x + a, y - r + 1 - bite, 2, 2));
	}
	function reel(x, y, r, turn, stuff) {
		solid([ball('wood', x, y, r, r, null, 1)]); solid([ball(stuff, x, y, r * 0.78, r * 0.78, null, 1)]); solid([ball('wood', x, y, r * 0.34)]);
		for (let n = 0; n < 5; n++) dab(round(x - 0.5 + cos(turn + n * 1.257) * r * 0.88), round(y - 0.5 + sin(turn + n * 1.257) * r * 0.88), M.wood);
	}
	// Air: a flat, thin patch over what is there
	function mist(x, y, w, share, tint = scene.steam) {
		if (y < 0 || y >= H || share <= 0) return;
		for (let px = max(0, round(x - w / 2)); px < min(W, round(x + w / 2)); px++) { const at = round(y) * W + px, c = frame[at]; frame[at] = pack([0, 8, 16].map((shift, n) => round(mix(c >> shift & 255, tint[n], share)))); }
	}
	function steam(x, y, t, seed, many = 4, share = 0.2) {
		for (let n = 0; n < many; n++) {
			const age = (t * 0.24 + n / many + chance(seed)) % 1, high = round(1.5 + age * 4), left = x + sin(age * 5 + seed + n) * 4, low = y - age * 26;
			for (let row = -high; row <= high; row++) mist(left + (row & 1), low + row, (5 + age * 9) * 2 * sqrt(1 - (row / (high + 0.6)) ** 2), share * sin(age * PI));
		}
	}
	const puff = (x, y, age, side) => { if (age > 0 && age < 1) for (let n = 0; n < 3; n++) solid([ball('sugar', x + side * (3 + n * 5) * (0.4 + age), y - 2 - n % 2 * 3 - age * 3, max(0.8, (3.6 - n * 0.6) * (1 - age)))], 0, 'soft'); };

	const now = () => performance.now() / 1000, steps = (share, many = 6) => round(clamp(share) * many) / many, near = (value, goal, most) => value + clamp(goal - value, -most, most);
	const walker = (t, far, pace = 9) => [0, 1].map((side) => max(0, sin(t * pace + side * PI)) * far);

	// Where he is and what he does, for each part of the story
	function chef(t) {
		const { chef: home, size: k, stand: ground, left, slice, most, base } = page, chest = [home + 21 * k, ground - 62 * k], { act, since } = scene, age = t - since, axis = base - layer(left)[0];
		const crank0 = scene.turn * 2 * PI / 22, hand = (a, b) => [home + a * k, ground + b * k];
		if (act === 'enter') {
			const x = mix(-46 * k, home, age / 0.7), beat = sin(age * 13);
			return { x, lean: 6, bob: abs(beat) * 3, feet: walker(age, 5, 13), hands: [[x + (4 + 16 * beat) * k, ground - 46 * k], [x + (24 - 16 * beat) * k, ground - 46 * k]], head: [1, beat], swing: beat * 2, puff: -beat * 2 };
		}
		if (act === 'spit') { const rub = sin(age * 22) * 2.4 * k; return { x: home, lean: 5, bob: 3, hands: [[chest[0] + rub, chest[1] + rub], [chest[0] + 6 * k - rub, chest[1] - 2 * k - rub]], head: [3, 4], mouth: 'open', brow: [-1, -1], swing: -1 }; }
		if (act === 'crank') {
			const c = cos(crank0), s = sin(crank0), late = cos(crank0 - 0.9), blink = t % 3.7 < 0.12;
			return { x: home, lean: 9 + 1.5 * c, bob: 2 + 1.5 * s, hands: [spoke(crank0), spoke(crank0 + 0.8)], head: [1 + late, 1], swing: 2 * cos(crank0 - 1.5), puff: -1.6 * cos(crank0 - 1.7), eyes: blink ? 'shut' : 'open', brow: s > 0.2 ? [-2, -2] : [0, 0], crank: true };
		}
		const slit = left + slice, cutter = slit - 45 * k;
		if (act === 'ready') {  // He tries the wire, looks up, and one eyebrow rises. The words stay free until they go.
			const go = ease(clamp(age / 0.45)), pull = ease(clamp((age - 0.5) / 0.3)) * 5 + 1.5 * sin(t * 2), up = -66 + 3 * sin(t * 2);
			return { x: home, lean: 5 - pull * 0.6, hands: [[mix(chest[0], home + (4 - pull) * k, go), ground + up * k], [mix(chest[0] + 6, home + (38 + pull) * k, go), ground + (up - 3) * k]], head: age > 0.8 ? [-1, -1] : [2, 3], look: age > 0.8 ? -1 : 1, brow: age > 0.8 ? [5, -1] : [-1, -1], eyes: t % 3.7 < 0.12 ? 'shut' : 'open', swing: 2 * sin(t * 2 - 0.6), puff: -sin(t * 2 - 0.9), wire: true };
		}
		if (act === 'wire') {  // One step to the log, and round it goes.
			const go = ease(clamp((age - 0.18) / 0.32)), x = mix(home, cutter, go), d = 4 + 9 * scene.cut, back = clamp(scene.cut * 2) * 12;
			return { x, lean: 9 * go - back - 5 * sin(clamp(age / 0.3) * PI), bob: 4 * go - back * 0.2, feet: go > 0 && go < 1 ? walker(age, 5, 11) : [0, 0], hands: [[mix(home, slit - 4 - d, go), mix(ground - 66 * k, axis + 1, go)], [mix(home + 42 * k, slit + 4 + d * 0.8, go), mix(ground - 69 * k, axis - 2, go)]],
				head: [-2 * scene.cut, 0], brow: [-1, -1], swing: scene.cut * 4, puff: -scene.cut * 4, wire: true, round: go === 1 };
		}
		if (act === 'gasp') {  // It is on its way to the reader, and much larger than he thought: he steps back, and his hat jumps.
			const go = ease(clamp((age - 0.12) / 0.5)), up = ease(clamp((age - 0.05) / 0.22)), late = ease(clamp((age - 0.18) / 0.3)), x = mix(cutter, home + 8 * k, go), shake = sin(age * 15) * 2 * (1 - go);
			return { x, lean: mix(-3, -5, up), bob: mix(1.6, -3, up), wire: up < 0.4, feet: go > 0 && go < 1 ? walker(age, 5, 13) : [0, 0], hands: [[mix(slit - 17, x - 20 * k, up), mix(axis + 1, ground - (116 + shake) * k, up)], [mix(slit + 14, x + 47 * k, up), mix(axis - 2, ground - (114 - shake) * k, up)]],
				head: [-2 * up, -3 * late], swing: 7 * late, puff: -7 * late, eyes: 'wide', brow: [6 * up, 6 * up], mouth: 'open', bend: up > 0.5 ? -1 : 1 };
		}
		if (act === 'proud') {
			const go = ease(clamp(age / 0.35)), x = home + mix(8, 3, go) * k, twirl = max(0, age - 0.25), tip = [x + (-14 + 2 * cos(twirl * 9)) * k, ground + (-96 + 2.5 * sin(twirl * 9)) * k], bye = scene.wave;
			return { x, lean: mix(-5, -4, go), bob: mix(-3, 1.5 * sin(twirl * 4.5), go), hands: bye ? [hand(-18, -60), [x + (40 + 5 * sin(t * 12)) * k, ground - 122 * k]] : [[mix(x - 20 * k, tip[0], go), mix(ground - 116 * k, tip[1], go)], [mix(x + 47 * k, x + 33 * k, go), mix(ground - 114 * k, ground - 50 * k, go)]],
				head: [mix(-2, -1, go), mix(-3, sin(twirl * 4.5), go)], swing: mix(7, 2 + sin(twirl * 9), go), puff: mix(-7, 1, go), eyes: bye || go < 0.6 ? 'wide' : 'wink', brow: go < 0.6 ? [6, 6] : [3, 1], mouth: bye || go < 0.6 ? 'open' : 'grin', bend: go < 0.4 ? -1 : 1 };
		}
		if (act === 'bed') {  // He yawns and stretches, sits down on his stool, and his hat slides over his eyes.
			const wake = 1 - ease(clamp((age - 0.8) / 0.35)), yawn = ease(clamp(age / 0.3)) * wake, sit = steps((age - 0.8) / 0.35, 4), nod = ease(clamp((age - 1.2) / 0.4)), to = (from, up, rest) => hand(mix(mix(from[0], up[0], yawn), rest[0], sit), mix(mix(from[1], up[1], yawn), rest[1], sit));
			return { x: home + 3 * k * (1 - sit), lean: -2 * yawn + 2 * nod, bob: 6 * sit + 2 * nod, sit, hat: steps((age - 1.75) / 0.25, 3), hands: [to([-18, -60], [15, -91], [-2, -46]), to([40, -122], [50, -116], [22, -44])],
				head: [mix(-yawn, 3, nod), mix(-3 * yawn, 6, nod)], swing: -3 * yawn - 3 * nod, puff: -4 * yawn, eyes: 'shut', mouth: yawn > 0.4 ? 'open' : 'flat', brow: [2 * yawn, 2 * yawn], bend: 1 };
		}
		// It didn't work: he pushes his hat back, scratches his head and leans on the crank.
		const go = ease(clamp(age / 0.6)), scratch = age < 1.9 ? sin(age * 9) * 2 * go : 0;
		return { x: home, lean: 6 * go, bob: 3 * go, hands: [[mix(chest[0], home + (-15 + scratch) * k, go), mix(chest[1], ground - 124 * k, go)], spoke(-1.1)],
			head: [2 * go, 2 * go], swing: -4 * go, puff: -8 * go, bend: go > 0.3 ? -1 : 1, eyes: age > 0.3 && age < 0.45 ? 'shut' : 'tired', look: 1, brow: [3 * go, 1], mouth: 'flat', crank: true, crank0 };
	}
	// A wire with two grips: straight between his hands, or round the log and deeper in it with every pull
	function wire({ hands, round: around }) {
		const { left, slice, base, size } = page, slit = left + slice, r = layer(left)[0], axis = base - r, line = ([ax, ay], [bx, by]) => { for (let at = 0; at <= 60; at++) dab(round(mix(ax, bx, at / 60)), round(mix(ay, by, at / 60)), M.steel + 4); };
		if (around) each(slit, axis - r - 1, 1, 2 * r + 2, (x, y, a, b) => { if (b >= scene.cut * r && b <= 2 * r - scene.cut * r + 1) { dab(x, y, M.steel + 4); dab(x + 1, y, M.steel); } });
		if (around) hands.forEach((hand) => line(hand, [slit, axis])); else line(...hands);
		hands.forEach(([x, y]) => solid([limb('wood', x, y - 6 * size, 2, x, y + 6 * size, 2)], 0));
	}

	// The mice: first those that walk on the log, and later stand before it, then all who come to look.
	function crowd(t) {
		const { slots, stand: ground, wheel: { x, r }, crowd: many } = page, { act, shown } = scene, show = scene.show ? t - scene.show : -1;
		for (let n = 0; n < many; n++) {
			const key = n % 3 === 1 ? PINK : KEY, one = scene.mice[n] ||= {};
			const spot = (n * 5 + 3) % many;
			const home = x + r * 1.06 * ((spot + 0.5) / many * 2 - 1), row = ground + (spot % 2 ? 1 : -4) - page.folded;
			if (show >= 0.15) {
				one.at ??= t + chance(n) * 0.35; one.from ??= one.x ?? (n % 2 ? W + 10 + n * 3 : -12 - n * 2); one.high ??= one.y ?? row;
				const go = clamp((t - one.at) / 0.7), leave = max(0, show - GO + 0.1 - (1 - (home - x) / r) * 0.12), left = mix(one.from, home, ease(go));
				if (leave || go < 1) { mouse(leave ? home + leave * leave * 260 + leave * 40 : left, mix(one.high, row, clamp((show - 0.15) * 4) ** 2), t * 4 + n, key, !leave && one.from > home); continue; }
				// They hop when the wheel comes down, and then for joy.
				const hop = show < STOP + 0.35 ? max(0, sin(clamp((show - STOP + 0.04) / 0.36) * PI)) * 6 : max(0, sin(t * 7 + n * 2.4)) * 3;
				greet(left, row - round(hop), show > STOP && (show < STOP + 0.35 || sin(t * 7 + n * 2.4) > -0.3), key); continue;
			}
			const slot = slots[n], half = slots.length / 2; if (!slot || shown < (n < half ? 30 + n * 1.5 : 60 + (n - half) * 1.5)) continue;
			// It runs along the floor, jumps on, walks against the turn of the log, and climbs down when that stops.
			one.since ??= scene.early ? -99 : t; const age = t - one.since, far = (W + 12 - slot) / 150, up = clamp((age - far) / 0.35), high = top(round(slot)) + 1, floor = ground - (n % 2 ? 0 : 4);
			if (shown >= 90 && up === 1) one.down ??= t + (scene.early ? -9 : 0.15 + n * 0.05);
			const fall = one.down ? clamp((t - one.down) / 0.4) : 0, dip = abs(slot - page.sag[0] - page.sag[1] / 2) < 12 ? scene.sag : 0;
			one.x = mix(W + 12, slot, clamp(age / far)); one.y = (fall ? mix(high, floor, fall * fall) : mix(floor, high, up)) - sin((fall || up) * PI) * 9;
			if (act === 'sulk' && up === 1) greet(slot, high + dip, false, key, n === 1 && t - scene.since > 1.2);
			else if (fall === 1) greet(slot, floor, false, key, (t + n * 0.7) % 4 < 0.14);
			else mouse(one.x, one.y, up && !fall ? scene.turn / 7 + n * 0.13 : t * 4, key, !up);
		}
	}
	// The cloth for the night: two mice pull it over the log, up to its round end.
	function drape(share) {
		const { base, most, left, deck, slice, stand: ground } = page, edge = round(mix(W + 12, left + slice + 17, share)), high = base - 2 * most - 2;
		for (let x = max(0, edge); x < W; x++) {
			const at = x + 6 * sin(x * 0.045), fold = (at % 34) / 34, hem = deck + 2 - round(2.4 * abs(sin(at * PI / 34))), rise = x - edge < 6 ? 2 - (x - edge >> 1) : 0;
			for (let y = high + rise; y <= hem; y++) {
				const v = (y - high) / (hem - high), tone = 3.5 - v * 1.5 + (dither(x, y) - 0.5) * 0.4;
				// Each fold begins as a line at the shoulder, gets wider as it falls, and has its light beside it.
				const own = chance(floor(at / 34)) * 0.2, wide = clamp((v - 0.2 - own) * 1.6), dark = fold < 0.03 + 0.09 * wide, pale = fold < 0.06 + 0.26 * wide;
				dab(x, y, M.linen + (y === high + rise || y === hem || x === edge ? 0 : y === hem - 3 ? 3 : clamp(floor(tone) - (wide && dark ? 1 : 0) + (wide && pale && !dark ? 1 : 0), 1, 3)));
			}
		}
		if (share < 1) { mouse(edge - 3, high + 3, edge / 8, KEY, true); mouse(edge - 4, ground, edge / 8 + 0.5, PINK, true); } else { doze(edge + 30, high + 1, 0); doze(edge + 9, ground, 0, PINK); }
	}
	// Two run round with the ribbons.
	function helpers(t) {
		const { stand: ground, left, base, folded, reels } = page, { act } = scene;
		const wound = stage(60);
		reels.forEach((x, n) => { if (scene.reels > 0) { const at = W + 20 + n * 26 - (W + 20 + n * 26 - x) * ease(scene.reels); reel(at, ground - 11 * (folded ? 0.7 : 1), 12 * (folded ? 0.7 : 1), at / 12 + (wound < 1 ? wound * 40 : 0), n ? 'sugar' : 'rose'); } });
		if (wound > 0 && wound < 1 && act !== 'sulk') {
			const x = max(left + 12, W - wound * (W - left)), from = reels[1] - 6;
			[0, 1].forEach((n) => { for (let px = round(x); px < from; px++) { const share = (px - x) / max(1, from - x), y = mix(ground - 9, ground - 20, share ** 3) + sin(px * 0.16 - t * 7 + n * 2) * 1.6 * sin(share * PI) + n * 4; box(M[n ? 'rose' : 'sugar'], px, y, 1, 4); box(M[n ? 'rose' : 'sugar'] + 3, px, y, 1, 2); } });
			for (let y = base - 8; y < ground - 6; y++) { box(M.sugar + 3, x - 3, y, 3); box(M.rose + 2, x, y, 2); }
			mouse(x - 2, ground, x / 8, KEY, true); mouse(x + 13, ground, x / 8 + 0.5, PINK, true);
		}
	}

	// One stays awake beside the medal. When all the others sleep it takes a bite, and looks at us as if nothing had happened.
	const watcher = (x, runs, t) => { if (runs || scene.more === 1) mouse(x - 3, page.stand, t * 4, KEY, false, !runs); else greet(x - 9, page.stand, false); };
	// When the great slice stops, everything that stands or hangs there feels it.
	const shaken = (t, from = STOP) => { const age = scene.show ? t - scene.show - from : -1; return age > 0 && age < 1 ? exp(-age * 4) : 0; };
	function draw(t) {
		const { left, base, wheel: big, stand: ground, deck } = page, { alpha = 1, slice, act } = scene, jolt = shaken(t);
		scene.fire = min(1, scene.doors.reduce((sum, one) => sum + one) / 2) * (1 - 0.6 * (scene.ember || 0)); light(false); frame.set(hall); fires(scene.burn ?? t);
		const [shelfX, shelfY, jars] = page.shelf, beat = scene.show ? t - scene.show - STOP : 0, hop = (n) => round(jolt * 3.4 * abs(sin(beat * 13 + n * 1.9))), sway = jolt * 0.55 * sin(beat * 12);
		page.posts.forEach((x, n) => lamp(x, page.spring + 6, sway * (n & 1 ? 0.7 : 1), (scene.glow ?? 1) > n / page.posts.length));
		if (jolt) for (let n = 0; n < jars; n++) { const up = hop(n), x = shelfX + n * 12; if (up) { for (let row = shelfY - page.tall; row < shelfY; row++) frame.copyWithin((row - up) * W + x, row * W + x, row * W + x + 12); box(M.wood, x, shelfY - up, 12, up); } }
		if (jars > 2) greet(shelfX + 7, shelfY - page.tall + 1 - hop(0), false, KEY, !jolt && (scene.night > 0.4 || t % 3.4 < 0.14));
		if (slice?.bend) for (let x = max(0, round(slice.x - slice.r)); x < min(W, slice.x + slice.r); x++) {  // The boards give way under it.
			const down = round(slice.bend * cos(clamp((x - slice.x) / slice.r, -1, 1) * PI / 2) ** 2); for (let y = H - 1; down && y >= deck; y--) frame[y * W + x] = y - down < deck ? lut[M.wood * 32] : frame[(y - down) * W + x];
		}
		if (page.kettle) { kettle(t); if (scene.kettle.full > 0.5) steam(scene.kettle.x, page.girder + 28, t, 1, 2, 0.2); }
		stand(); log(slice ? left + page.slice + 3 : left); rollers();
		if (scene.cloth) drape(scene.cloth);
		const he = chef(t), turn = he.crank0 ?? scene.turn * 2 * PI / 22; if (!he.crank) crank(turn); helpers(t); if (!scene.show) crowd(t);
		zollo({ ...he, hold: () => { if (he.crank) crank(turn); if (he.wire) wire(he); } }); const size = clamp(floor(scene.shown / 15) - 1, 0, 4);
		if (slice) {
			// Its shadow, itself, and the sugar that flies up around its foot
			const flat = slice.r * mix(0.3, 1, slice.open), small = slice.r < page.medal * 1.3; for (let n = -3; n < 4; n++) mist(slice.x + flat * 0.12, slice.foot + n, flat * 1.7 * sqrt(1 - (n / 4) ** 2) * (abs(n) < 1 + slice.r / 24), 0.4, [0, 0, 0]);
			if (small) { ink = near0; keepsake(slice.x, slice.foot, round(slice.r), slice.roll, scene.more); watcher(slice.x - page.medal, slice.r > page.medal, t); ink = lut; } else wheel(slice);
			if (slice.dust) [-1, 1].forEach((side) => puff(slice.x + side * slice.r * 0.3, slice.foot + 1, slice.dust, side * mix(0.8, 1.8, slice.r / big.r)));
		}
		if (scene.show) crowd(t);
		if (!page.folded) {  // At the end he gets the first bite, and is full.
			const age = scene.show ? t - scene.show : 0, there = left + 13, goal = big.x + big.r * 0.62, go = ease(clamp((age - 0.1) / 1.1)), leap = clamp((age - BITE + 0.2) / 0.4);
			glutton(mix(there, goal, go), ground + 1 - round((go > 0 && go < 1 ? abs(sin(age * 13)) * 4 : 0) + sin(leap * PI) * 9), scene.show ? 4 : size, t, leap === 1);
		}
		if (alpha < 1) for (let at = 0; at < frame.length; at++) frame[at] = frame[at] & 0xffffff | round(alpha * 255) << 24; if (scene.late) { const plain = known['bg-dark'] ; for (let at = 0; at < frame.length; at++) if (quiet[at] === 3) { const c = frame[at]; frame[at] = pack([0, 8, 16].map((shift, n) => round(mix(c >> shift & 255, plain[n], 0.78 * scene.late)))); } }
		pen.putImageData(view, 0, 0);
	}

	/* THE STORY */
	const play = (act, t) => { if (scene.act !== act) Object.assign(scene, { act, since: t }); };
	function begin(t) {
		const percent = state.percent || 0, early = percent > 14;  // The player comes back halfway: it is all there already.
		scene = { night: scene.night || 0, alpha: scene.alpha === 1 ? 1 : 0, hatch: [0, 1, 2, 3].map((n) => +(early && abs(n - 0.5 - min(2, floor(max(0, percent - 15) / 30))) < 1)), doors: [0, 0, 0, 0], veil: 1, gleam: 0, fire: 0, turn: 0, speed: early ? 4 : 0, shown: early ? percent : 0, kettle: { kind: 0, x: 0, full: 1, tip: 0, sway: 0 }, reels: 0, cut: 0, sag: 0, mice: [], early, start: t, act: early ? 'crank' : 'enter', since: t };
		name(); lay(); scene.kettle.x = mix(...page.reach, 0.35);
	}
	// Only what it can write as a whole. A pre-release has no number.
	function name() { const [text] = (state.section !== 'pre-release' && String(state.offer?.name || '').toUpperCase().match(/^[-.\dA-Z]{1,9}$/)) || ['']; if (text !== scene.name) face = null; Object.assign(scene, { name: text, tiny: squares(text) }); }
	const TONNES = [[12, 28], [42, 58], [72, 88]];  // From where to where each kettle hangs: sugar, green, glaze
	function work(t, dt) {
		const age = t - scene.start, goal = state.percent ?? max(scene.shown, 14);  // Of unknown length: he only turns the empty rollers.
		scene.night = steps(near(scene.night, 0, dt * 3), 24); scene.shown = max(scene.shown, near(scene.shown, goal, 45 * dt)); scene.early &&= age < 0.1; scene.alpha = scene.alpha < 1 ? steps(age / 0.5) : 1;
		const { shown } = scene; const fire = min(2, floor(max(0, shown - 15) / 30)); if (age > 0.25) scene.hatch = scene.hatch.map((open, n) => near(open, +(n === fire || n === fire + 1), dt * 1.6)); scene.doors = scene.hatch.map((open) => steps(open, 5));
		if (shown >= 90) play('ready', t); else if (scene.act === 'enter' && age > 0.7) play('spit', t); else if (scene.act === 'spit' && (t - scene.since > 0.8 || shown > 14)) play('crank', t);
		scene.speed += ((scene.act === 'crank' ? 4 : 0) - scene.speed) * min(1, dt * 4); scene.turn += scene.speed * dt;
		scene.reels = near(scene.reels, +(shown > 55), dt * 2); cook(dt);
	}
	function cook(dt) {
		const pot = scene.kettle, { shown } = scene, { reach: [from, to], left } = page, next = TONNES.findIndex(([, end]) => shown < end), mine = next >= 0 && next === pot.kind && shown >= TONNES[next][0];
		// Between two layers it is filled again, and goes where the next one begins. It pours where the front of the layer is.
		if (next >= 0 && next !== pot.kind && pot.tip === 0) Object.assign(pot, { kind: next, full: 0 });
		const goal = scene.show ? W + 40 : pot.kind ? clamp(left + stage(pot.kind * 30 + 15) * (W - left + 26) - 26 - 26 * page.kettle, from, to) : mix(from, to, 0.35), x = near(pot.x, goal, dt * (scene.show ? 460 : mine ? 260 : 150));
		pot.sway = mix(pot.sway, dt ? (x - pot.x) / dt : 0, min(1, dt * 7)); pot.x = x;
		pot.full = near(pot.full, mine ? 0.3 : +(next >= 0), dt * (mine ? 0.5 : 1.6)); pot.tip = near(pot.tip, +(mine && !scene.show && shown >= TONNES[next][0] + 3), dt * 7);
	}
	// The ending, in seconds: the slice drops off the log, rolls towards the reader, stops, and rolls home, where it is a
	// small medal; the words return, he goes to bed, and the hall gets dark lamp by lamp.
	const DROP = 0.66, ROLL = 1, STOP = 1.74, BITE = 2.1, GO = 2.62, BACK = 3.05, HOME = 3.6, BED = 3.3, END = 6.2;
	const part = (age, from, to) => clamp((age - from) / (to - from));
	function sliced(age) {
		const { wheel: big, left, base, most, stand } = page, deep = page.slice, fall = part(age, DROP, DROP + 0.15), rest = max(0, age - DROP - 0.15);
		if (age < ROLL) return { x: left - 2 * fall, foot: mix(base, stand, fall * fall) - 3 * abs(sin(rest * 16)) * exp(-rest * 12), r: most, open: TILT, deep, lean: fall < 1 ? -0.2 * fall : -0.2 * cos(rest * 15) * exp(-rest * 5), dust: rest * 3 };
		// Its axle still lies along the log, so it comes straight at us first. Then it turns away to the right, along a quarter of a circle.
		const way = ease(part(age, ROLL - 0.05, STOP) ** 0.94), [c, s] = [cos(way * PI / 2), sin(way * PI / 2)], r = most / (1 - (1 - most / big.r) * s), k = age - STOP, rock = k > 0 ? 0.085 * sin(k * 13) * exp(-k * 3.6) : 0;
		if (age > GO) {  // One turn on its way, so that the number is upright again
			const go = ease(part(age, GO, HOME)), late = age - HOME, sway = late > 0 ? 0.3 * sin(late * 12) * exp(-late * 4) : 0;
			return { x: mix(big.x, W - page.medal - 7, go) + sway * page.medal, foot: mix(big.foot, H - 4, go), r: mix(big.r, page.medal, go ** 0.8), open: 1, deep: deep * (1 - go), roll: go * 2 * PI + sway, bite: true };
		}
		return { x: mix(left - 2, big.x, 1 - c) + rock * big.r, foot: mix(stand, big.foot, s), r, open: sqrt(TILT ** 2 + (1 - TILT ** 2) * s * s), deep: deep * r / most, lean: 0.13 * sin(way * PI), roll: (way - 1) * 2 * PI + rock, bite: age > BITE,
			dust: k * 2, bend: (page.folded ? 1.5 : 3) * s ** 3 * (1 + rock * 5) };
	}
	function show(t, dt) {
		if (scene.used) scene.show = min(scene.show, t - BACK);  // The player wants the page: it comes back at once.
		const age = t - scene.show, body = document.body, steady = (from, to, many) => steps(part(age, from, to), many);
		// What is missing is done while the words go.
		scene.shown = max(scene.shown, near(scene.shown, 100, dt * 260)); scene.reels = near(scene.reels, +(age < BACK), dt * 4); scene.speed = 0; cook(dt);
		scene.cut = floor(part(age, 0.48, DROP) * 8) / 8; scene.wave = age > GO + 0.05; play(age < DROP + 0.12 ? 'wire' : age < STOP + 0.2 ? 'gasp' : age < BED ? 'proud' : 'bed', t);
		if (age > DROP) scene.slice = sliced(age);
		scene.gleam = steady(1.1, STOP) * (1 - steady(GO + 0.1, HOME)); scene.sheen = age > 2 ? mix(-1.3, 1.4, part(age, 2, 2.42)) : 9;
		// Then the furnaces burn down, the cloth comes over the log, and one lamp after the other goes out.
		scene.veil = age < BACK ? 1 - steady(0, 0.3) : steady(BACK, BACK + 0.4); rest(steady(BACK + 0.4, 5.1, 9), 1, dt, steady(BACK - 0.3, BACK, 3)); scene.cloth = ease(part(age, BACK + 0.1, 4.4)); scene.more = age > 5.9 ? 2 : +(age > 5.4);
		if (age > 0.08 && age < BACK) body.style.setProperty('--rise', `${page.rise}px`); else body.style.removeProperty('--rise');
		body.dataset.sweets = age < BACK ? 'show' : 'rest'; return age > END;
	}
	// How far the hall has come to rest, and how quiet it is behind the words that return. Its fires move more and more slowly.
	function rest(share, depth, dt, late) {
		if (late && !scene.late) { hush(); light(); }  // The page may have other words by now.
		scene.burn = (scene.burn ?? now()) + dt * (1 - share); Object.assign(scene, { night: share * depth, ember: share, glow: 1 - share, late });
	}
	function sulk(t, dt) {
		const age = t - scene.since; play('sulk', t); scene.alpha = 1; scene.speed *= 1 - min(1, dt * 5); scene.turn += scene.speed * dt; scene.kettle.tip = 0; scene.cut = 0;
		scene.sag = round(ease(clamp((age - 0.7) / 0.9)) * 3); rest(steps((age - 0.8) / 2, 8), 0.8, dt, steps((age - 1.6) / 0.3, 3));
		document.body.dataset.sweets = age > 1.8 ? 'rest' : 'on'; return age > 3.2;
	}

	let state = null, timer = null;
	const using = ({ target }) => { if (scene.show && target.closest?.('.pair, .group')) scene.used = true; };
	const still = matchMedia('(prefers-reduced-motion: reduce)'), themed = new MutationObserver(renew);
	function run(scenario) {
		let last = now(); const tick = () => { const t = now(); if (stale) lay(); if (scenario(t, min(0.2, t - last))) { draw(t); settle(); } else draw(t); last = t; };
		clearInterval(timer); timer = setInterval(tick, 40); tick();
	}
	// Without movement: the hall as it is by now.
	function hold() {
		begin(0); Object.assign(scene, { alpha: 1, shown: state.percent ?? words.querySelector('progress')?.value ?? 30, early: true, act: 'crank', since: -9, reels: 1, start: -9, doors: scene.hatch });
		if (scene.shown >= 90) scene.act = 'ready';
		for (let n = 0; n < 9; n++) cook(0.4);
		document.body.dataset.sweets = 'on'; draw(0);
	}
	function release() { clearInterval(timer); timer = null; document.body.style.removeProperty('--rise'); if (!document.body.getAttribute('style')) document.body.removeAttribute('style'); }
	// When it is over the hall stays as it is, without a timer. Before anything has happened there is only a mouse, asleep at the edge.
	function settle() {
		release();
		if (scene.over) {
			lay(); Object.assign(scene, { alpha: 1, act: scene.over === 'done' ? 'bed' : 'sulk', since: -9, burn: scene.burn || 0, used: false, early: true, mice: [] });
			if (scene.over === 'done') { scene.show = -END; show(0, 9); } else { delete scene.show; sulk(0, 9); }
			draw(0); return;
		}
		delete document.body.dataset.sweets; scene = { alpha: 0, fire: 0, act: '', veil: 1, gleam: 0, doors: [0, 0, 0, 0], shown: 0 }; name(); lay(true);
		const sleep = (breath) => { frame.fill(0); if (page.room) doze(W - 24, H - 4, breath); pen.putImageData(view, 0, 0); };
		let breath = 0; sleep(0); if (page.room && !still.matches) timer = setInterval(() => sleep(breath ^= 1), 1100);
	}
	function renew(change) {
		if (scene.over && !timer && change?.type === 'scroll') return;  // What rests does not follow the words.
		stale = true; if (!timer && state.phase === 'installing') hold(); else if (!timer || !document.body.dataset.sweets) settle();
	}

	window.updateAnimations['stable-sweets'] = (next) => {
		const before = state?.phase; state = next;
		if (next.view !== 'stable') {
			if (canvas.isConnected) { release(); state = null; scene = {}; delete document.body.dataset.sweets; canvas.remove(); themed.disconnect(); ['resize', 'scroll'].forEach((change) => removeEventListener(change, renew, true)); ['focusin', 'pointerdown'].forEach((use) => removeEventListener(use, using, true)); }
			return;
		}
		if (!canvas.isConnected) { document.body.prepend(canvas); themed.observe(root, { attributeFilter: ['data-theme'] }); ['resize', 'scroll'].forEach((change) => addEventListener(change, renew, true)); ['focusin', 'pointerdown'].forEach((use) => addEventListener(use, using, true)); }
		const over = ['done', 'failed'].includes(next.phase) && next.phase;
		if (next.phase === 'installing') {
			if (still.matches) hold();
			else if (before !== 'installing') { begin(now()); document.body.dataset.sweets = 'on'; run(work); }
			return;
		}
		if (next.phase === before && (timer || scene.over)) return;
		if (before === 'installing') { if (over) scene.over = over; else scene = {}; }  // It may also stop without a result.
		if (over && before === 'installing') { name(); page.medal = max(12, ceil(scene.tiny[0].length / 1.3)); if (!still.matches) { if (over === 'done') { aim(); scene.show = now(); run(show); } else { play('sulk', now()); run(sulk); } return; } }
		settle();
	};
})();
