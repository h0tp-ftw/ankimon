// Stable: the point of the installed number drops into a giant shell in a dark cave. Every drop from
// the dialogue box adds a layer of mother-of-pearl, and the light of the pearl wakes the cave: glowing
// mushrooms, terraces of water, a bat, the arches, the nave. At the end the shell opens like a fan
// behind the whole window. The pearl flies home and stays as the point of the new number, and without
// its light the cave falls asleep behind the page. No pictures.
(() => {
	'use strict';
	const { abs, atan2, ceil, cos, floor, hypot, max, min, PI, round, sin, sqrt } = Math;
	const root = document.documentElement, body = document.body, css = getComputedStyle(root), version = document.getElementById('installed-version');
	const talk = document.getElementById('update-dialogue'), scroller = document.querySelector('.content-scroll'), still = matchMedia('(prefers-reduced-motion: reduce)');
	const within = (value, low = 0, high = 1) => min(high, max(low, value)), mix = (from, to, share) => from + (to - from) * share;
	const smooth = (part) => part * part * (3 - 2 * part), ease = (part) => smooth(within(part));
	const springy = (part) => { const x = within(part) - 1; return 1 + 2.4 * x ** 3 + 1.4 * x * x; };  // Goes a little too far, then settles
	const GRAIN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((step) => (step + 0.5) / 16 - 0.5);
	const grain = (x, y) => GRAIN[(y & 3) * 4 + (x & 3)];
	const RANDOM = new Float32Array(8192);
	for (let at = 0, seed = 7; at < 8192; at++) { seed = (seed * 48271) % 2147483647; RANDOM[at] = seed / 2147483647; }
	const chance = (at, seed = 0) => RANDOM[(at * 31 + seed * 977) & 8191];
	const wave = (x, seed) => { const at = floor(x); return mix(chance(at, seed), chance(at + 1, seed), smooth(x - at)); };
	const cloud = (x, y, seed) => { const at = floor(y); return mix(wave(x, seed + at * 7), wave(x, seed + at * 7 + 7), smooth(y - at)); };
	const KINDS = { rock: 'steel+ghost*.25', far: 'flying+steel*.45', front: 'ghost+black*.4', cap: 'grass+accent-blue*.5+ice*.2', gill: 'white+ice*.8', lime: 'white+ground*.55', pool: 'water+ice*.35', gem: 'fire+electric*.5' };
	const [ROCK, FAR, FRONT, CAP, GILL, LIME, POOL, GEM] = Object.keys(KINDS).map((name, at) => at);
	const TINTS = ['flying+steel*.5+water*.2', 'white+fairy*.5', 'grass+accent-blue*.45+ice*.45', 'water+ice*.3', 'fire+electric*.4', 'psychic+fairy*.6', 'ground+fire*.35+white*.3'];  // The last one is the shaft of daylight.
	const OWN = [0, 0, 0, 1, 1, 0, 2, 3], GLOW = [0, 0, 0, 2.3, 4.7, 0, 3.4, 4];  // Which lamp makes it shine by itself, and how much
	const COLUMN = Math.fround(1.3), OUTSIDE = 99;  // Where the page still is, or is again
	const NACRE = ['fairy', 'flying', 'ice'], RIBS = 15;
	let [home, back, front, number, glint, timer, waiting, state, page, W, H, day] = [];
	let resized = 0;
	let [rock, colors, shown, level, pictures, px, over, scene] = [];
	let [sprite, dot, flying, watch, installed] = [];  // The pearl that stays, and what was installed before

	// ---------- Colors ----------
	// Colors of the page over each other: a name, then how much of it.
	function shade(recipe) {
		return recipe.split('+').reduce((color, part) => {
			const [name, share = 1] = part.split('*');
			const value = { black: [0, 0, 0], white: [255, 255, 255] }[name] || (css.getPropertyValue(`--type-${name}`) || css.getPropertyValue(`--${name}`)).match(/[0-9a-f]{2}/gi).map((two) => parseInt(two, 16));
			return color ? color.map((old, at) => mix(old, value[at], +share)) : value;
		}, null);
	}
	const veil = (a, b, share) => a.map((old, at) => mix(old, b[at], share)), pack = ([r, g, b]) => ((255 << 24) | (round(b) << 16) | (round(g) << 8) | round(r)) >>> 0;
	const ramp = (list) => Uint32Array.from((Array.isArray(list) ? list : list.split(' ')).map((recipe) => pack(shade(recipe))));
	function mixColors() {
		const by = (dark, light) => ramp(day ? light : dark), white = [255, 255, 255];
		// Eight tones for every kind of rock in every light. In light mode the cave is alabaster, with a night of its own.
		const night = shade(day ? 'ghost+water*.12+steel*.1' : 'bg-dark+ghost*.3+dragon*.05'), haze = shade(day ? 'steel+flying*.3' : 'flying+steel*.3');
		colors = { cave: Object.entries(KINDS).flatMap(([kind, own]) => [...TINTS, day ? 'electric+fire*.25+white*.4' : 'ice+white*.4'].map((tint) => {
			const dark = kind === 'far' ? veil(night, haze, day ? 0.35 : 0.1) : kind === 'front' ? veil(night, [0, 0, 0], day ? 0.12 : 0.5) : night;
			const full = veil(shade(tint), shade(own), { cap: 0.6, pool: 0.6, gem: 0.6, far: 0.16 }[kind] || 0.34), lit = day ? veil(full, white, { cap: 0.05, pool: 0.1, gem: 0.1 }[kind] ?? 0.4) : full;
			return Uint32Array.from((day ? [0, 0.16, 0.34, 0.52, 0.7, 0.86, 1] : ['cap', 'gill', 'pool', 'lime', 'gem'].includes(kind) ? [0, 0.1, 0.24, 0.43, 0.64, 0.84, 1] : [0, 0.08, 0.18, 0.31, 0.47, 0.66, 0.87]).map((share) => pack(veil(dark, lit, share))).concat(pack(veil(lit, white, 0.62))));
		})),
			mother: NACRE.map((tint) => ramp(['ghost+black*.62', `ghost+black*.5+${tint}*.12`, `ghost+black*.2+${tint}*.25`, `ghost+flying*.35+${tint}*.35`, `flying+${tint}*.62+steel*.25`, `${tint}+steel*.35+white*.28`, `${tint}+steel*.2+white*.54`, `${tint}+white*.75`, `${tint}+white*.92`])),
			ball: NACRE.map((tint) => ramp([day ? 'ghost+black*.25' : 'ghost+flying*.3+black*.12', day ? `ghost+${tint}*.2` : `ghost+flying*.6+${tint}*.2`, `flying+${tint}*.5+white*.25`, `${tint}+flying*.25+white*.45`, `${tint}+white*.6`, `${tint}+white*.74`, `${tint}+white*.87`, 'white'])),
			crust: ramp('black+ghost*.4 ghost+black*.45+psychic*.2 psychic+ghost*.6+black*.25 psychic+ghost*.42 fairy+psychic*.35+white*.1 fairy+white*.45 white+fairy*.25'),
			mantle: ramp('black+poison*.22 poison+black*.62 poison+black*.4 poison+flying*.35 ice+black*.6+water*.25 ice+black*.42+water*.2 ice+black*.18 ice+white*.45 ice+white*.85'),
			bead: day ? ramp('ghost+black*.35 ghost+flying*.55 fairy+white*.08 ice+water*.12 flying+white*.08 fairy+white*.42 ice+white*.3 flying+white*.42 white') : ramp('ghost flying+ghost*.2 fairy+white*.36 ice+white*.36 flying+white*.36 fairy+white*.66 ice+white*.66 flying+white*.66 white'),
			eye: ramp('black water+black*.45 water+white*.3 water+white*.6 white'), night: pack(night),
			lake: by('water+black*.72+ghost*.2 steel+black*.3', 'water+steel*.5 white'), mist: by('ghost+steel*.4', 'white'),
			fall: by('water+black*.6 water+ice*.3+black*.25 ice+water*.3 ice+white*.6 white', 'water+steel*.4 water+white*.35 ice+water*.25+white*.2 ice+white*.7 white'),
			cup: ramp('ghost+black*.55 white fairy+white*.6 flying+white*.45 ice+white*.5 flying+ghost*.4'),
		};
		// Whoever lives here, in the dark, in half light and in full light: an outline, a shadow, the color, a light and a shine
		const coats = { fire: 'fire+fighting*.2', rose: 'psychic+fairy*.4', blue: 'water+ice*.1', leaf: 'grass+ice*.3', sand: 'ground+fire*.25', milk: 'white+steel*.25', plum: 'ghost+dragon*.25', fur: 'fire+ground*.35', ear: 'fairy+psychic*.3', bone: 'white+fairy*.15' };
		colors.coat = Object.fromEntries(Object.entries(coats).map(([name, own]) => [name, [0.62, 0.34, 0].map((dim) => Uint32Array.from([0.76, 0.36, 0, 0, 0].map((dark, at) => {
			const plain = veil(veil(shade(own), shade('ghost+black*.4'), dark), white, [0, 0, 0, 0.34, 0.75][at]); return pack(veil(plain, night, at ? dim : dim * 0.4));
		})))]));
		colors.page = shade('bg-dark');
	}

	// ---------- The cave, a relief ----------
	// Every form is a height for each pixel. Its slope decides later how much light it catches.
	function raise(height, depth, kind = ROCK, dim = 1, [x0, y0, x1, y1] = [0, 0, W, H]) {
		const { high, nx, ny, far, sort, dark } = rock;
		[x0, y0, x1, y1] = [max(0, floor(x0)), max(0, floor(y0)), min(W, ceil(x1)), min(H, ceil(y1))]; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) high[y * W + x] = height(x, y);
		for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
			const i = y * W + x, here = high[i]; if (!(here > 0)) continue;
			// At the edge of the window a form simply goes on.
			const l = x ? (x > x0 && high[i - 1] > 0 ? high[i - 1] : 0) : here, r = x < W - 1 ? (x < x1 - 1 && high[i + 1] > 0 ? high[i + 1] : 0) : here;
			const u = y ? (y > y0 && high[i - W] > 0 ? high[i - W] : 0) : here, d = y < H - 1 ? (y < y1 - 1 && high[i + W] > 0 ? high[i + W] : 0) : here;
			const gx = (l - r) / 2, gy = (u - d) / 2, long = hypot(gx, gy, 1); nx[i] = gx / long; ny[i] = gy / long; far[i] = depth; sort[i] = kind; dark[i] = dim;
		}
	}
	const dome = (x, r) => (x > -r && x < r ? sqrt(r * r - x * x) : 0);
	// Stone that has grown from the ceiling and from the floor until it met: three round flutes and a few collars
	function pillar(mid, w, seed, depth = 1.3, foot = page.lake) {
		raise((x, y) => {
			const t = within(y / foot), q = 1 - 0.34 * sin(PI * t) ** 1.3 + 0.7 * (1 - t) ** 7 + 0.45 * t ** 10, collar = 1 + 0.14 * ((y / 31 + chance(seed, 41)) % 1) ** 3; const at = x - mid - (wave(y / 44, seed) - 0.5) * w * 0.4;
			return max(...[[-0.5, 0.5], [0.05, 0.62], [0.56, 0.44]].map(([off, r]) => dome(at - off * w * q, r * w * q * collar)));
		}, depth, depth > 2 ? FAR : ROCK, 1, [mid - w * 2.4, 0, mid + w * 2.4, foot + 2]);
	}
	const tooth = (mid, top, long, w, depth, seed, kind = ROCK, dim = 1) => raise((x, y) => {
		const t = (y - top) / long; return t < 0 || t > 1 ? 0 : dome(x - mid - (wave(y / 14, seed + 170) - 0.5) * 3 * t, w * (1 - t) ** 0.75 * (0.9 + 0.16 * ((y / 9 + chance(seed)) % 1)) + 0.55);
	}, depth, kind, dim, [mid - w * 1.5 - 3, top, mid + w * 1.5 + 3, top + long + 1]);
	function gem(x, y, long, w, lean) {
		const [s, c] = [sin(lean), cos(lean)];
		raise((px, py) => {
			const up = (px - x) * s - (py - y) * c, out = (px - x) * c + (py - y) * s, half = w * min(1, (long - up) / (w * 1.5));
			return up > -1 && half > 0 && abs(out) < half ? 1 + 1.3 * (w - abs(out - w * 0.25)) - 0.4 * max(0, up - long + w * 1.5) : 0;
		}, 0.86, GEM, 1, [x - long, y - long, x + long, y + long]);
	}
	function mushroom(x, foot, tall, r, lean) {
		const top = foot - tall, wide = max(1.2, r * 0.17), stem = (y) => x - lean * ((foot - y) / tall) ** 2, mid = x - lean, high = r * 0.72;
		raise((px, y) => (y < foot + 2 ? dome(px - stem(y), wide * (1 + 0.9 * within((y - foot) / tall + 0.35) ** 2 * 3)) : 0), 0.82, GILL, 0.55, [x - r, top + 1, x + r, foot + 2]);
		// Under the hat the gills run together at the stem. They are what glows.
		raise((px, y) => { const u = (px - mid) / r, v = (y - top - 1) / (r * 0.3); return u * u + v * v < 0.94 && v > -0.4 ? 3 + 1.2 * cos(atan2(u, v + 1.3) * (r > 9 ? 26 : 14)) : 0; }, 0.81, GILL, 1.05, [mid - r, top - 3, mid + r, top + r * 0.3 + 3]);
		raise((px, y) => {
			const u = (px - mid) / r, v = (y - top) / (y > top ? r * 0.1 + 1.5 : high), q = u * u + v * v; return q < 1 ? r * 0.8 * sqrt(1 - q) : 0;
		}, 0.8, CAP, 1, [mid - r, top - high - 2, mid + r, top + r]);
		if (r > 7) for (const [a, b, size] of [[-0.48, -0.38, 0.17], [0.08, -0.7, 0.15], [0.44, -0.34, 0.2], [-0.06, -0.24, 0.13], [-0.78, -0.12, 0.08], [0.78, -0.1, 0.09]]) raise((px, y) => dome(hypot(px + 0.5 - mid - a * r, (y + 0.5 - top - b * high) * 1.25), size * r), 0.79, GILL, 1, [mid - r, top - high, mid + r, top]);
	}
	// A bowl of still water with a raised edge. What runs over it has built the folds below.
	function basin(left, right, top, tall, seed) {
		const [mid, half] = [(left + right) / 2, (right - left) / 2], arc = (x) => sqrt(max(0, 1 - ((x - mid) / half) ** 2)), sag = 5 * half / 22; const lip = (x) => top + sag * arc(x), area = [left, top - 6, right, top + tall + 8];
		raise((x, y) => { const v = (y - lip(x)) / (tall * (0.5 + 0.5 * arc(x))); return v >= 0 && v < 1 && arc(x) ? 1 + (half * 0.5 * arc(x) + 1.5 * abs(sin(x / 3.2 + seed))) * (1 - 0.55 * v * v) : 0; }, 0.88, LIME, 1, area);
		raise((x, y) => (arc(x) && y >= top - sag * 0.55 * arc(x) && y < lip(x) ? 3 : 0), 0.88, POOL, 1, area); raise((x, y) => (arc(x) && y >= lip(x) - 0.5 && y < lip(x) + 1.1 ? 4 + (lip(x) - y) * 0.9 : 0), 0.87, LIME, 1.25, area);
		if (mid < W + 6) page.pools.push({ x: round(mid), half: half * 0.8, y: round(top + sag * 0.3), lip, tall: tall * 0.86, seed });
	}
	function build() {
		const size = W * H, sheets = (names, kind) => names.split(' ').map((name) => [name, new kind(size)]); rock = Object.fromEntries([...sheets('high nx ny far dark limit ray rough', Float32Array), ...sheets('sort', Uint8Array)]);
		const { lake, cx, s, m, f, left, right, head, folded, low, box } = page; page.pools = [];
		// The far hall and three walls with an arch in each, larger and larger. Plain and pale: that is what makes them far.
		raise((x, y) => 5 + 2 * cloud(x / 40, y / 50, 60), 4, FAR);
		[-19, -9, 7, 16].forEach((dx, n) => pillar(cx + dx * s, 1.6 * s + 0.6, n + 70, 3.7));
		[[30, 62 * s, 3.2], [55, 88 * s, 2.5], [106, (lake - head) * 0.94, 1.8]].forEach(([half, h, depth], k) => {
			const [a, mid, thick] = [half * s, cx + (k * 4 - 8) * s, (5 + 4 * k) * s];
			raise((x, y) => {
				const up = within((lake - y) / h, 0, 1.6), open = (up >= 1 ? -10 * (up - 1) - 1 : a * (1 - up ** 2.3) ** 0.62) + (wave(y / 19, 90 + k + (x > mid ? 5 : 0)) - 0.5) * (3 + 2 * k) - abs(x - mid);
				return open >= 0 ? 0 : 1 + min(-open, thick) * 1.1 + 1.6 * cloud(x / 30, y / 40, 20 + k);
			}, depth, FAR);
			[-0.34, 0.12, 0.4].forEach((part, n) => tooth(mid + part * a, lake - h * (1 - abs(part) ** 2.3) ** 0.5 - 6, (8 + 12 * chance(n, 31 + k)) * s, 1.6 + k * 0.8, depth - 0.05, n + k * 5, FAR));
		});
		// The ceiling, a vault with a few great teeth
		const vault = (x) => head * (folded ? 0.95 : 0.28) + (folded ? 30 : 34) * f * within(abs(x - cx) / (W * 0.62)) ** 1.6 + 6 * wave(x / 19, 140);
		[0.03, 0.1, 0.19, 0.3, 0.41, 0.55, 0.67, 0.78, 0.86, 0.95].forEach((part, n) => tooth(part * W, vault(part * W) - 6, (16 + 34 * abs(part - 0.5) + 16 * chance(n, 61)) * f, (4 + 4 * chance(n, 62)) * f, 1.15, n));
		raise((x, y) => { const v = y / vault(x); return v < 1 ? 1 + 15 * sqrt(1 - v * v) + 5 * cloud(x / 17, y / 9, 141) : 0; }, 1.14);
		[[cx - 87 * s, 9 * s], [cx + 85 * s, 10 * s], [W * 0.985, 13 * f], [W * 0.012, 11 * f]].forEach(([x, w], n) => pillar(x, w, n));
		// The banks on both sides, and what stands on them
		const bank = page.bank = (x) => lake - (x < cx ? 3 + 21 * m * within((left - x) / left) ** 1.2 : 2 + 12 * m * within((x - right) / (W - right)));
		const shore = (from, to) => raise((x, y) => { const v = y - bank(x) - 2 * wave(x / 7, 150); return x > from && x < to && v > 0 && y < lake + 1 ? 2 + 7 * sqrt(within(v / 12)) + 2.5 * cloud(x / 11, y / 5, 151) : 0; }, 0.92, ROCK, 1, [from, 0, to, lake + 1]);
		shore(-1, left + 4);
		[[0.26, 41, 15, 4], [0.93, 35, 14, -5], [0.5, 64, 26, -2]].forEach(([part, tall, r, lean]) => {
			// Beside the sidebar they may not reach the words of a row.
			const x = left * part, foot = bank(x) + 2, fit = x + r * m < box.x || folded ? m : min(m, max(4, foot - low) / (tall + r)); mushroom(x, foot, tall * fit, r * fit, lean * fit);
		});
		shore(right - 3, W + 1);
		for (let row = 2; row >= 0; row--) for (let n = 2, wide = 62 * m; n >= 0; n--) { const x = right + 4 + row * 30 * m + n * wide; if (x < W + 4) basin(x - 1, x + wide + 1, lake - 11 * m - row * 15 * m + (n % 2) * 2, 16 * m + 3, row * 5 + n); }
		// A shelf in the wall for whoever sleeps under it, and the crystals that will wake him
		const { bat } = page, wall = bat.side < 0 ? W : 0;
		raise((x, y) => { const u = abs(x - wall) / bat.reach, v = (y - bat.y + 9 * f * (1 - u * 0.4)) / (9 * f * (1 - u * 0.4) + 1.5 * wave(x / 5, 160)); return u < 1 && v > 0 && v < 1 ? 2 + 9 * f * sqrt(1 - (2 * v - 1) ** 2) * sqrt(1 - u * u) : 0; }, 0.9, ROCK, 1, bat.side < 0 ? [W - bat.reach, 0, W, H] : [0, 0, bat.reach, H]);
		[[0.16, 15, 3.4, -0.35], [0.1, 10, 2.6, 0.5], [0.24, 9, 2.4, 0.35]].forEach(([part, long, w, lean]) => gem(wall + bat.side * part * bat.reach, bat.y - 5 * f, long * f, w * f, PI + lean * bat.side));
		// Nearest to us, and nearly black
		const edge = page.edge = (x) => { const u = 1 - min(x, W - x) / (118 * f); return u > 0 ? H - 2 - 25 * f * u ** 1.4 : H + 9; };
		raise((x, y) => { const v = y - edge(x) - 2 * wave(x / 6, 155); return v > 0 ? 1 + 6 * sqrt(within(v / 9)) : 0; }, 0.55, FRONT);
		[[1, 88, 12], [15, 52, 9], [28, 30, 6], [W - 2, 70, 11], [W - 16, 92, 9], [W - 30, 36, 7]].forEach(([x, tall, w], n) => raise((px, y) => {
			const mid = x < W / 2 ? x * f : W - (W - x) * f, up = (H + 2 - y) / (x < W / 2 ? tall * f : min(tall * f, H - low));
			return up < 1 && up > 0 ? dome(px - mid - (wave(y / 17, n + 156) - 0.5) * 4, w * f * (1 - up) ** 0.7 * (0.92 + 0.14 * ((y / 11 + n * 0.3) % 1)) + 0.5) : 0;
		}, 0.54, FRONT));
		// Behind the edge of something nearer it is dark, which sets the two apart. Behind words it is calm.
		const { far, dark, limit, ray, rough, sort } = rock, { calm, beam } = page, bx = cx - beam.x, by = page.cy - 4 * s, long = hypot(bx, by);
		for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) {
			for (const [near, share] of [[1, 0.5], [-1, 0.5], [W, 0.6], [-W, 0.55]]) if (far[i + near] < far[i] - 0.2) { dark[i] *= share; break; }
			limit[i] = max(0, sqrt(calm.reduce((best, { x: from, y: top, w, h }) => min(best, max(from - x, x - from - w, 0) ** 2 + max(top - y, y - top - h, 0) ** 2), 1e9)) + cloud(x / 9, y / 9, 8) * 5 - 5);
			rough[i] = grain(x, y) * 7 + (cloud(x / 12, y / 12, 77) - 0.5) * 9; const along = ((x - beam.x) * bx + y * by) / long, off = abs((x - beam.x) * by - y * bx) / long, half = 4 + along * 0.075;
			ray[i] = sort[i] !== FRONT && along < long && off < half ? (off > half * 0.72 ? 0.5 : 1) * (1 - 0.35 * along / long) : 0;
		}
	}
	// For each stage: the cool light from above, the strength and reach of the pearl's, and how many lamps are awake. The
	// last one is for the night: only moonlight, and a rest of glow in the mushrooms.
	const REST = 8, LEVELS = [[1.5, 1.4, 44, 0], [1.6, 2.6, 52, 1], [1.7, 3.6, 62, 2], [1.8, 4.4, 76, 3], [2, 5.2, 92, 4], [2.4, 6, 120, 5], [2.7, 6.6, 150, 5], [3.3, 7, 210, 5], [1.2, 0, 30, 1]];
	const tone = (value, x, y, most, soft = 0.42) => within(floor(value + grain(x, y) * soft + 0.5), 0, most);
	// The whole cave in the light of one stage
	function picture(at) {
		return pictures[at] ||= (() => {
			const { nx, ny, far, sort, dark, limit, ray } = rock, out = new Uint32Array(W * H), [air, power, reach, awake] = LEVELS[at], { cx, cy, s } = page;
			const pearl = { x: cx, y: at === 7 ? cy - 40 * page.s : cy - 6, z: 10, power, reach, tint: 1 }, night = at === REST ? 0.58 : 1, lamps = [pearl, ...page.lamps.slice(0, min(3, awake)).map((lamp) => ({ ...lamp, power: lamp.power * night * night }))];
			for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) {
				const a = nx[i], b = ny[i], c = sqrt(max(0, 1 - a * a - b * b)), z = far[i], kind = sort[i], own = OWN[kind], hue = grain(x, y) * 0.5, soft = hue * 14; let sum = air * (0.42 - 0.34 * b - 0.2 * a + 0.36 * c), most = sum, tint = 0;
				if (kind === FAR) {
					// Every wall is a tone paler than the one before it, and the thickness of an arch catches the light.
					const step = (z - 1.8) / 0.7, dx = cx - x, dy = cy - 12 * s - y, d = hypot(dx, dy), share = 1.3 / z, sx = round(cx - dx * share), sy = round(cy - 12 * s - dy * share);
					const shadow = step < 2 && sx >= 0 && sy >= 0 && sx < W && far[sy * W + sx] === COLUMN;
					sum = air * 0.45 + 0.3 + step * (awake > 4 ? 1.15 : awake > 3 ? 0.55 : 0.25) + max(0, (a * dx + b * dy) / d) * (awake > 3 ? 2.6 : 1.3) + (awake ? 1.5 : 0.7) * within(1.15 - d / reach / 1.3) - (shadow && awake ? 0.7 : 0); most = sum;
					tint = awake > 4 && step > 1.5 ? 6 : awake > 3 && d + soft < 112 * s ? 5 : d + soft < reach ? 1 : 0;
					for (const lamp of lamps.slice(1)) { const light = lamp.power * 0.55 / (1 + ((lamp.x - x) ** 2 + (lamp.y - y) ** 2) / lamp.reach ** 2) ** 2; sum += light; if (light + hue > 0.85) tint = lamp.tint; }
				} else for (const lamp of lamps) {
					const dx = lamp.x - x, dy = lamp.y - y, dz = lamp.z + z * 8, d = hypot(dx, dy), light = lamp.power * (0.16 + 0.84 * max(0, (a * dx + b * dy + c * dz) / hypot(d, dz))) / (1 + (d / lamp.reach) ** 2);
					sum += light; if (light * 1.25 + hue > most) { most = light * 1.25 + hue; tint = lamp.tint; }
				}
				if (ray[i] && z > 1) { sum += ray[i] * (at === REST ? 2.6 : 1.7); if (day || ray[i] > most * 0.4) tint = 7; }
				if (z === COLUMN) sum = sum * 1.25 - 1.3; sum *= dark[i]; if (kind === FRONT) sum = min(sum * 0.42, 1.7);
				if (sum > 4.2) sum = 4.2 + (sum - 4.2) * (kind === FAR ? 0.7 : 0.42);  // Nothing burns out.
				if (own && awake >= own) { sum = GLOW[kind] * night + (kind === CAP ? 1.7 * (c - 0.9 * b - 0.5 * a) : c) * min(1, dark[i]); tint = own + 1; }
				if (day) sum = sum * 0.92 + 0.2; if (at !== 7 && limit[i] < 5) tint = 0; if (at !== 7 && kind !== FRONT) sum = day ? max(sum, 6 - limit[i] * (own ? 0.5 : 0.26)) : min(sum, 1.2 + limit[i] * (own ? 0.4 : 0.17));
				out[i] = colors.cave[kind * 8 + tint][tone(sum, x, y, 7, own ? 0.12 : 0.3)];
			}
			return out;
		})();
	}

	// ---------- What lives in it ----------
	const ART = Object.fromEntries(Object.entries({
		cup: '...0000000000/001111111111100/0555544443333320/.05544443333220/..054444333320/...0044333200/.....00000', drop: '.4/.4/343/434/.3',
	}).map(([name, rows]) => [name, rows.split('/')]));
	function put(x, y, color, on = px) { if (x >= 0 && y >= 0 && x < W && y < H) on[y * W + x] = color; }
	const stamp = (name, x, y, paint, sunk = 0) => ART[name].slice(0, ART[name].length - sunk).forEach((row, down) => [...row].forEach((key, at) => { if (key !== '.') put(round(x) + at, round(y) + down, paint[key]); }));
	const blend = (a, b) => (((a >>> 1) & 0x7f7f7f) + ((b >>> 1) & 0x7f7f7f) + 0xff000000) >>> 0;
	const lit = (x, y) => { const at = level[within(round(y), 0, H - 1) * W + within(round(x), 0, W - 1)]; return at > 7 ? 0 : at; };
	const bright = (x, y, from = 3) => { const at = lit(x, y); return at > from + 1 ? 2 : at >= from ? 1 : 0; };
	// A body of round parts, lit from the side of the pearl: first the outline of all of them, then each part. An oval has
	// two radii, a limb two ends with a radius each. `skin` may change the tone of a part.
	function figure(ox, oy, k, flip, parts, bottom = H) {
		const way = flip ? -1 : 1;
		for (const edge of [1, 0]) for (const [coat, x, y, a, b, r, q, skin] of parts) {
			const limb = r !== undefined && r !== null, e = edge / k, [x0, x1, y0, y1] = limb ? [min(x - r, a - q), max(x + r, a + q), min(y - r, b - q), max(y + r, b + q)] : [x - a, x + a, y - b, y + b];
			const [from, to] = [ox + way * (flip ? x1 + e : x0 - e) * k, ox + way * (flip ? x0 - e : x1 + e) * k];
			for (let py = max(0, floor(oy + (y0 - e) * k)); py <= min(bottom, H - 1, oy + (y1 + e) * k); py++) for (let at = max(0, floor(from)); at <= min(W - 1, to); at++) {
				const lx = (at + 0.5 - ox) / k * way, ly = (py + 0.5 - oy) / k; let nx, ny, u = 0;
				if (limb) { const [dx, dy] = [a - x, b - y], long = dx * dx + dy * dy; u = long ? within(((lx - x) * dx + (ly - y) * dy) / long) : 0; const thick = mix(r, q, u) + e; [nx, ny] = [(lx - x - dx * u) / thick, (ly - y - dy * u) / thick]; }
				else [nx, ny] = [(lx - x) / (a + e), (ly - y) / (b + e)]; const flat = nx * nx + ny * ny; if (flat > 1) continue;
				if (edge) { px[py * W + at] = coat[0]; continue; }
				const value = 1.35 + 1.5 * nx - 1.6 * ny + 1.1 * sqrt(1 - flat) + (skin ? skin(nx, ny, u) : 0); px[py * W + at] = coat[tone(value, at, py, 4, 0.3)];
			}
		}
	}
	// An eye of any size. `lid` closes it from above: 0 is open, and at 1 it is a curved line.
	function eye(x, y, r, lx, ly, lid, white, iris, skin, top = -1, line = colors.eye[0]) {
		for (let dy = -ceil(r + 0.5); dy <= r + 0.5; dy++) for (let dx = -ceil(r + 0.5); dx <= r + 0.5; dx++) {
			const d = hypot(dx, dy); if (d > r + 0.45 || round(y) + dy < top) continue; const part = (dy + r) / (2 * r), pupil = hypot(dx - lx * r * 0.36, dy - ly * r * 0.36) < r * 0.5;
			put(round(x) + dx, round(y) + dy, d > r - 0.45 ? line : lid === 1 ? (dy === (abs(dx) < r * 0.5 ? 1 : 0) ? line : skin) : part < lid ? (part + 0.7 / r > lid ? line : skin) : dx === -max(1, round(r * 0.3)) && dy === dx ? colors.eye[4] : pupil ? colors.eye[0] : d < r * 0.78 && iris ? iris : white);
		}
	}
	const HOUSES = [
		// A turret and a snail's house
		(k) => [[k.rose, -5, -10, 9.5, 9, null, null, (x, y) => ((y * 2.2 + x * 0.8 + 9) % 1 < 0.3 ? -1.2 : 0)], [k.rose, -8, -19, 6, 5, null, null, (x, y) => ((y * 1.6 + x * 0.6 + 9) % 1 < 0.35 ? -1.2 : 0)], [k.rose, -10.500, -25, 3.4, 3.4], [k.rose, -12, -29, 1.4, 1.4]],
		(k) => [[k.sand, -6, -12, 11, 11.5, null, null, (x, y) => ((hypot(x + 0.15, y - 0.05) * 3.1 + atan2(y, x) / 2 / PI + 4) % 1 < 0.36 ? -1.7 : 0.2)]],
	];
	// Those who come to look are big enough to have a face. In the end they pull in their eyes and claws, and sleep.
	function hermit(crab, t) {
		const { x, y, k, flip, coat, house, n, from } = crab, nap = ease(scene.nap * 1.4 - n * 0.2); if (scene.percent < from) return;
		const age = t - (crab.since ??= t), walk = 1 - within(age / 1.3), gone = scene.failed ? ease((t - scene.failedAt - 0.4 - n * 0.09) / 0.9) : 0, far = (walk ** 1.5 + gone) * 46 * k, step = (walk > 0 && walk < 1) || (gone > 0 && gone < 1) ? t * 15 + n : 0;
		if (gone === 1) return;
		const bright3 = scene.light === null ? 0 : min(2, floor((scene.light + 1) / 2.6)), paint = Object.fromEntries(Object.entries(colors.coat).map(([name, dims]) => [name, dims[scene.failed ? 0 : scene.light === REST ? 1 : bright3]])); paint.night = Array(5).fill(colors.night);
		const cheer = scene.cheer ? within((t - scene.cheer - abs(x - page.cx) * 0.0016) * 5) : 0, hop = cheer ? 2.2 * abs(sin((t - scene.cheer) * 6.5 + n)) : 0, gasp = within(1 - abs(t - scene.passed - 0.12 - abs(x - page.cx) * 0.001 - 0.16) * 6);
		const [ox, oy] = [x + (flip ? far : -far), y - (hop + gasp * 1.6 + (step ? abs(sin(step)) : 0)) * k], own = paint[coat], lean = nap ? 0 : round(sin(t * 1.3 + n * 2)) / 2, tall = mix(-19, -13, nap);
		const bare = house === null && scene.cup < 1, roof = house === null ? (bare ? [[own, -2, -6, -9, -5, 4, 3], [paint.ear, -9, -5, -12, -11, 3, 1.8], [paint.ear, -12, -11, -8, -13, 1.8, 1.2]] : [[paint.bone, -5, -11, 10.5, 11, null, null, (u, v) => (v > 0.55 ? -1.5 : (v * 2.4 + 0.3 * sin(u * 4) + 9) % 1 < 0.3 ? -0.7 : 0.6)]]) : HOUSES[house](paint);
		const reach = mix(mix(-6 + lean, -21, max(cheer, gasp * 0.4)), -3, nap), other = mix(-3, -20 - 2 * sin(t * 12 + n), cheer), legs = [-3, 1.5, 6].map((at, leg) => [own, at, -5, at + 4 + (step ? 2.4 * sin(step + leg * 2.1) : 0), -1 - (step ? max(0, 2 * cos(step + leg * 2.1)) : 0), 1.7, 1.1]);
		figure(ox, oy, k, flip, [[own, 9, -7, 15.500, other, 1.6, 1.4], [own, 16.500, other - 2.5, 2.8, 3.4], ...legs, ...roof, [own, 5, -9, 7.4, 6.6, null, null, (u, v) => (v > 0.25 ? 0.9 : 0)], [own, 2, -12, 1.2 + lean, tall, 1.3, 1.1], [own, 9, -12, 10 + lean, tall, 1.3, 1.1]]);
		figure(ox, oy, k, flip, [[own, 11, -5, 17, reach + 1, 1.7, 1.8], [own, 18.500, reach - 3, 4.4, 5, null, null, (u, v) => (v < 0 && abs(u - 0.15) < 0.17 ? -4 : 0)]]);
		// The face: eyes on stalks that follow the pearl, a mouth, and cheeks
		const way = flip ? -1 : 1, at = (dx, dy) => [ox + way * dx * k, oy + dy * k], blink = wave(t * 0.7, n + 90) > 0.93 || scene.failed ? 1 : within(nap * 1.3), r = max(2, 3.5 * k), high = scene.pearl ? within((scene.pearl.y - oy + 18) / 40, -1, 1) : -1;
		[1.2, 9.8].forEach((dx) => eye(...at(dx + lean, tall - 2.5), r, way * 0.9, high, blink, paint.milk[4], null, own[2], -1, own[0]));
		const [mx, my] = at(6, -9), wide = max(1, round(2 * k)); for (let dx = -wide; dx <= wide; dx++) put(round(mx) + dx, round(my) + (abs(dx) === wide && cheer ? -1 : 0), own[0]); if (cheer || gasp > 0.3) for (let dx = 1 - wide; dx < wide; dx++) put(round(mx) + dx, round(my) + 1, own[0]);
		for (const side of [-1, 1]) for (const dx of [0, 1]) put(round(mx) + side * (wide + 2) + dx - (side < 0 ? 1 : 0), round(my), paint.ear[2]);
	}
	// A wing of the bat: skin between long fingers, open as far as `o`
	function web(ox, oy, k, dir, o, coat) {
		const at = (x, y) => [ox + dir * x * k, oy + y * k], wrist = [6 + 13 * o, 3 - 3 * o], tips = [[7 + 29 * o, 13 + o], [7 + 25 * o, 24 - 2 * o], [6 + 15 * o, 30 - 3 * o]], sag = (a, b) => [(a[0] + b[0]) / 2 - 3.2 * o, (a[1] + b[1]) / 2 - 3.5 * o];
		const edge = [[4, 7], wrist, tips[0], sag(tips[0], tips[1]), tips[1], sag(tips[1], tips[2]), tips[2], sag(tips[2], [5, 25]), [4, 25]].map((point) => at(...point)), [wx, wy] = at(...wrist), rays = tips.map((tip) => { const [x, y] = at(...tip); return atan2(y - wy, (x - wx) * dir); });
		const inside = (x, y) => edge.reduce((odd, [ax, ay], n) => { const [bx, by] = edge[(n + 1) % edge.length]; return (ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax ? !odd : odd; }, false);
		const xs = edge.map(([x]) => x), ys = edge.map(([, y]) => y);
		for (let y = floor(min(...ys)) - 1; y <= max(...ys) + 1; y++) for (let x = floor(min(...xs)) - 1; x <= max(...xs) + 1; x++) {
			if (!inside(x + 0.5, y + 0.5)) { if ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => inside(x + a + 0.5, y + b + 0.5))) put(x, y, coat[0]); continue; }
			const turn = atan2(y + 0.5 - wy, (x + 0.5 - wx) * dir), d = hypot(x + 0.5 - wx, y + 0.5 - wy), near = min(...rays.map((ray) => abs(turn - ray) * d));
			put(x, y, coat[near < 0.8 || hypot(x + 0.5 - wx, y + 0.5 - wy) < 1.6 * k ? 3 : near < 2.2 * k ? 1 : 2]);
		}
	}
	// He sleeps under the shelf, wrapped in his wings. At 45% he wakes, and there is somebody else in there.
	function sleeper(t) {
		const { bat, cx } = page, { x, y, k, side } = bat, up = scene.light > 2 && scene.light < REST, awake = scene.wake = within((scene.wake || 0) + (up ? 0.045 : -0.04)), wide = scene.cheer ? springy((t - scene.cheer) / 0.5) * (1 - ease((t - scene.cheer - 0.85) / 0.4)) : 0;
		const paint = Object.fromEntries(Object.entries(colors.coat).map(([name, dims]) => [name, dims[up ? bright(x, y + 20, 3) : scene.failed ? 0 : 1]])), wing = paint.plum, o = max(0.2 * ease(awake * 1.6 - 0.5), wide), sway = round(sin(t * 1.1) * (0.6 * (1 - scene.nap) + awake * 0.5));
		const ears = [-1, 1].flatMap((dir) => [[paint.fur, dir * 5 + sway, 36, dir * (8.5 + awake) + sway, 45 + awake, 3.4, 0.9], [paint.ear, dir * 5.4 + sway, 37.500, dir * (7.8 + awake) + sway, 43 + awake, 1.6, 0.5]]);
		if (o > 0.22) for (const dir of [-1, 1]) web(x, y, k, dir, o, wing);
		const cloak = o > 0.22 ? [] : [-1, 1].map((dir) => [wing, dir * 6, 6, dir * (4.3 + o * 16.5) + sway * 0.4, 25, 6, 4.4, (u, v, along) => (abs(u * dir - 0.3) < 0.12 ? 1 : along > 0.93 ? -1 : -0.2)]);
		figure(x, y, k, false, [[paint.fur, -3, -1, -3, 8, 1.1, 1.3], [paint.fur, 3, -1, 3, 8, 1.1, 1.3], ...ears, [paint.fur, sway * 0.4, 16, 8, 12, null, null, (u, v) => (u * u * 1.6 + (v + 0.1) ** 2 < 0.4 ? 0.9 : 0)], ...cloak, [paint.fur, sway, 31, 9.4, 8], [paint.sand, sway, 26.500, 3.6, 2.6]]);
		const at = (dx, dy) => [x + (dx + sway) * k, y + dy * k], dir = Math.sign(cx - x), lid = awake < 0.45 ? 1 : wide > 0.5 ? 0.35 : awake < 0.8 ? 0.5 : wave(t * 0.6, 95) > 0.94 ? 1 : 0;
		// Upside down, the lids close from below.
		if (lid === 1) [-3.6, 3.6].forEach((dx) => { const [ex, ey] = at(dx, 32.500); for (let n = -2; n <= 2; n++) put(round(ex) + n, round(ey) - (abs(n) === 2 ? 0 : 1), paint.fur[0]); });
		else [-4.3, 4.3].forEach((dx) => eye(...at(dx, 32.500), max(2, 3.7 * k), dir * 0.9, 0.7, lid * 0.8, paint.milk[4], null, paint.fur[1], -1, paint.fur[0]));
		const [nx, ny] = at(0, 28); put(round(nx), round(ny), paint.fur[0]); put(round(nx) - 1, round(ny), paint.fur[0]);
		if (awake > 0.75 && !wide) { const [bx, by] = at(1.5 - sway * 0.6, 19 + round(1.2 * sin(t * 0.8))); figure(bx, by, k, false, [[paint.fur, -2.5, 2, -3.5, 5.5, 1.4, 0.6], [paint.fur, 2.5, 2, 3.5, 5.5, 1.4, 0.6], [paint.fur, 0, 0, 3.7, 3.2]]); [-1.6, 1.6].forEach((dx) => { put(round(bx + dx * k), round(by + k), paint.fur[0]); }); }
	}

	// ---------- The shell ----------
	// One animal with one hinge: as many ribs above it as below. Every rib of a valve has its own length, and shares its edges.
	const SPAN = 1.7, BINS = 1360;
	function fan(hx, hy, up, squash, half, longs, glow, sheen) {
		const owner = new Int8Array(BINS).fill(-1), across = new Float32Array(BINS), long = max(...longs), { mother } = colors, { far } = rock;
		for (let at = 0; at < BINS; at++) { const turn = (at / BINS * 2 * SPAN - SPAN) / half * RIBS / 2 + RIBS / 2, n = floor(turn); if (n >= 0 && n < RIBS) { owner[at] = n; across[at] = (turn - n) * 2 - 1; } }
		const [from, to] = up ? [hy - long * squash, hy + long * squash * 0.1 + 1] : [hy + 1, hy + long * squash];
		for (let y = max(0, floor(from)); y < min(H, to); y++) for (let x = max(0, floor(hx - long)); x < min(W, hx + long + 1); x++) {
			const i = y * W + x; if (up && far[i] < 1) continue; const dx = x - hx, dy = (up ? hy - y : y - hy) / squash, turn = atan2(dx, dy), bin = floor((turn + SPAN) / SPAN / 2 * BINS), n = owner[bin]; if (!(n >= 0)) continue;
			const u = across[bin], part = hypot(dx, dy) / (longs[n] * (0.925 + 0.075 * sqrt(1 - u * u))); if (part > 1) continue;
			const edge = (1 - part) * longs[n], bow = 0.3 * (1 - u * u), band = 3 + part * 9.4 + bow + 0.6 * sin(part * 17) + 0.4 * u, grown = part * part * 24 + bow;
			let value = 2.2 + 1.2 * within(glow * 1.7) + glow * (3 - 0.9 * part) - 3 * abs(u) ** 2.4 - u * 0.8 - (grown % 1 < 0.16 ? 0.8 : 0) + 0.8 * sin(part * 21 + 2) - (part > 0.4 ? 0.7 * max(0, cos(u * 11)) ** 6 * abs(u) : 0);
			value += 2.6 * Math.exp(-(((turn - sheen) / 0.2) ** 2)); if (!up) value -= 1.2 * (1 - glow); if (up && edge < 1.4) value = 5.2 + glow * 2 + u * -0.8; else if (up && edge < 2.8) value -= 1.6;
			px[i] = mother[[0, 1, 2, 1][floor(band + grain(x, y) * 0.3) % 4]][tone(value, x, y, 8, 0.4)];
		}
	}
	// Its measures: at rest, and grown for the great picture. Before and after it lies `deep` in the lake.
	function shape() { const { s, cy, show } = page, g = scene.grow, S = show.s; return { A: mix(70 * s, 118 * S, g), drop: mix(7 * s, 21 * S, g), hy: mix(cy, show.hy, g) + round(scene.deep * 48 * s), foot: mix(25 * s, 43 * S, g) }; }
	function lid() {
		// Whole pixels only, and no going back and forth between two of them
		if (!(abs(scene.lift - scene.steady) < 0.7)) scene.steady = round(scene.lift);
		const { cx } = page, { glow, sheen, ribs } = scene, { A, hy, drop } = shape(), longs = ribs || Array(RIBS).fill(A), squash = ribs ? scene.squash : max(0.02, (scene.steady + 3) / A);
		if (ribs || squash > 0.5) { // The ears of the hinge, which every scallop has
			const { crust } = colors, wide = 0.42 * A, tall = 13 * A / 118;
			for (let y = round(hy - tall); y < hy + 3; y++) for (let x = round(cx - wide); x <= cx + wide; x++) if (rock.far[y * W + x] >= 1 && y > 0 && x >= 0 && x < W) put(x, y, crust[y < hy - tall + 1.5 ? 5 : tone(3 + glow - 1.6 * ((x - cx) % 5 === 0) - abs(x - cx) / wide, x, y, 5)]);
		}
		fan(cx, hy + 2, true, squash, 1.62, longs, glow, sheen);
	}
	// The lower valve. `rim` is what its front hides: the pearl lies in it and not on it.
	function valve(t) {
		const { cx, s } = page, { glow, ribs, swell, grow } = scene, { A, drop, hy, foot } = shape(), lift = scene.steady, { crust, mantle } = colors, thick = s * (1 + grow * 0.5);
		const rim = page.rim = { top: new Float32Array(W).fill(-1), low: new Float32Array(W).fill(H) };
		const lipped = (u) => 1.5 * thick * cos(Math.asin(within(u, -1, 1)) * 2 * RIBS), open = ribs || (lift + 3) / A > 0.62, back = open ? 0 : max(0, 30 * s * (1 - (lift + drop) / (44 * s)));  // How much of its outside still shows
		fan(cx, hy, false, (drop + 2) / A, PI / 2, Array(RIBS).fill(A), glow, 9);
		for (let x = ceil(cx - A); x <= cx + A; x++) {
			const u = (x - cx) / A, a = sqrt(max(0, 1 - u * u)), lower = hy + drop * a + lipped(u) * a, upper = open ? -1 : hy - lift * a + lipped(u) * a, top = hy - (lift + back) * a, base = hy + foot * (1 - abs(u) ** 2.6) ** 0.62;
			const ruffle = 1.3 * sin(x * 0.55 + t * 1.6) + 0.9 * sin(x * 0.23 - t * 1.1), stripe = sin(x * 0.55 + t * 1.6 + 1) > 0, flesh = max(upper, lower - (3.4 * thick + 1 + ruffle * max(s, 0.7) + swell) * min(1, a * 2.2));
			if (x < 0 || x >= W) continue; rim.top[x] = round(upper); rim.low[x] = round(flesh);
			for (let y = round(flesh); y < lower; y++) put(x, y, mantle[y < flesh + 1 ? (stripe ? 7 : 3) : (x * 3 + y * 5) % 11 === 0 ? 7 : (stripe ? 5 : 2) - ((y - flesh) / (lower - flesh) > 0.6 ? 1 : 0)]);
			// Outside, the ribs run together towards the hinge, with a line for every winter.
			const outside = (y, v, up) => {
				const lane = Math.asin(within(u / (1 - 0.55 * v), -1, 1)) * RIBS / PI, crest = cos((lane - round(lane)) * 2 * PI);
				put(x, y, crust[tone(1.6 + within(glow * 1.7) + 1.5 * crest * (1 - v * 0.4) + up * (1.3 * v - 0.3) - u * 0.45 - (abs((v * 4.2 + 0.2 * crest) % 1) < 0.17 ? 0.8 : 0) - 1.1 * abs(u) ** 3 + glow * max(0, 1 - v * 5) * 2, x, y, 6)]);
			};
			if (!open) {
				// The upper lip has flesh of its own.
				for (let y = round(upper); y < min(flesh, upper + 1 + (1.6 + ruffle * 0.5) * a * within(lift / 8)); y++) put(x, y, mantle[stripe ? 4 : 1]);
				if (upper - top > 2) for (let y = round(top); y < round(upper); y++) outside(y, within((upper - y) / (upper - top)), 1); if (a > 0.1) put(x, round(upper) - 1, crust[glow > 0.3 ? 5 : 4]);
			}
			for (let y = round(lower); y < base; y++) outside(y, within((y - lower) / max(1, base - lower)), -1); if (a > 0.1) put(x, round(lower), crust[glow > 0.3 ? 6 : 5]);
		}
		if (open) for (let dy = -4; dy <= 2; dy++) for (let dx = -11; dx <= 11; dx++) { const q = (dx / 11.5) ** 2 + ((dy + 1) / 3.6) ** 2; if (q < 1) put(cx + dx, round(hy) + dy, crust[tone(q > 0.72 ? 0.6 : 4.6 - dy * 0.6 - dx * 0.12 - (abs(dx) % 4 === 2 ? 1.4 : 0), dx, dy, 6, 0)]); }
		// A row of eyes along the lower lip, its face
		const small = s < 0.7, eyes = small ? 8 : 12, r = mix(small ? 1.4 : 2, small ? 2.4 : 3.4, grow);
		for (let n = 0; n < eyes; n++) {
			const part = n / (eyes - 1), u = (n - (eyes - 1) / 2) / (eyes / 2 + 0.15), x = round(cx + u * A), a = sqrt(1 - u * u), y = round(hy + drop * a - 3 * thick * a - 1.2), [lx, ly] = scene.look(part);
			eye(x, y, r, lx, ly, scene.lids(part), colors.eye[3], colors.eye[2], mantle[scene.lids(part) === 1 ? 4 : 3], rim.top[x]); rim.low[x] = min(rim.low[x], y - r);
		}
	}
	// A ball of nacre, lit from the upper left and by the water below. It is worked out at every size.
	function pearl(cx, cy, r, turn, clip, on = over, wide = W, high = H) {
		const { ball } = colors;
		for (let y = max(0, floor(cy - r)); y <= min(high - 1, cy + r); y++) for (let x = max(0, floor(cx - r)); x <= min(wide - 1, cx + r); x++) {
			const nx = (x + 0.5 - cx) / r, ny = (y + 0.5 - cy) / r, flat = nx * nx + ny * ny; if (flat > 1 || (clip && (y < clip.top[x] || y >= clip.low[x]))) continue;
			const nz = sqrt(1 - flat), light = max(0, -nx * 0.5 - ny * 0.62 + nz * 0.6), tilt = nx * 0.42 + ny * 0.9, around = atan2(nx * 0.9 - ny * 0.42, nz) + turn;
			const band = tilt * 2.1 + 0.32 * sin(around * 2) + 0.14 * sin(around * 5 + 1) + 6, shine = -nx * 0.42 - ny * 0.56 + nz * 0.71; let value = 1.2 + 5 * light + 2.4 * max(0, ny * 0.8 + nx * 0.35 - 0.45) + (band % 1 < 0.12 ? 0.5 : 0);
			if (r > 3 && flat > 1 - 2.2 / r) value -= day ? 2.4 : 0.8; if (r < 3) value = (day ? 1.6 : 6) - 2 * (nx + ny); if (shine > 0.978 || (r > 12 && nx * 0.62 + ny * 0.5 + nz * 0.6 > 0.997)) value = 9;
			on[y * wide + x] = ball[floor(band + grain(x, y) * 0.3) % 3][tone(value, x, y, 7)];
		}
	}
	// The great pearl gleams once, and the small one throws off a few sparks where it lands.
	function star(x, y, size, on = over) { for (let k = -size; k <= size; k++) { const far = abs(k), color = colors.ball[far % 3][far < size * 0.6 ? 7 : 5]; for (let w = far < size * 0.25 ? 1 : 0; w >= 0; w--) { put(x + k, y + w, color, on); put(x + w, y + k, color, on); } } }

	// ---------- Water and air ----------
	// The lake doubles what stands above it, darker and a little flatter.
	function lake(t) {
		const { lake: line, cx, s } = page;
		for (let y = line; y < H; y++) {
			const k = y - line, sway = round(sin(k * 1.7 + t * 1.3) * (0.4 + k * 0.05) * (1 - scene.calm)), out = abs((t - scene.splash) * 90 * s - k * 4 + 60 * s);
			for (let x = 0; x < W; x++) {
				const i = y * W + x; if (rock.sort[i] === FRONT) continue; const from = max(0, line - 2 - floor(k * 2.1)) * W + within(x + sway, 0, W - 1), color = over[from] || px[from] || shown[i], side = abs(x - cx);
				const sheen = k === 0 || (k % 3 === 1 && sin(x * 0.045 + k * 2.3 + chance(k, 3) * 9 + t * 0.25) > 0.8 + scene.calm * 0.12) || (t - scene.splash < 1.2 && k % 4 === 2 && side > out - 5 && side < out + 5);
				px[i] = blend(color, colors.lake[0]); if (sheen) px[i] = blend(px[i], blend(color, colors.lake[1]));
			}
		}
	}
	function mist(t, y, speed, seed, thick) {
		for (let row = -1; row < 2; row++) for (let x = 0; x < W; x++) {
			const i = (y + row) * W + x; if (rock.sort[i] !== FRONT && wave((x + t * speed) / 24, seed) - abs(row) * 0.16 + grain(x, y + row) * 0.22 > 1 - thick) px[i] = blend(px[i], blend(px[i], colors.mist[0]));
		}
	}
	// It comes out of a crack in the ceiling and falls into the lake, with spray where it lands. In the end it runs dry.
	function waterfall(t) {
		const { fall: { x, w, to } } = page, { fall } = colors, dry = ease(scene.calm * 1.2) ** 2 * to;
		if (!page.folded) for (let y = 0; y < 13; y++) for (let dx = -ceil(w * 0.6); dx <= w * 0.6; dx++) if (abs(dx) < w * 0.6 * (1 - (y / 13) ** 3) + chance(y, 209) && y < 11) put(x + dx, y, colors.night);
		for (let y = max(3, round(dry)); y < to; y++) {
			const wide = w / 2 * (0.82 + 0.3 * y / to) + 0.7 * sin(y / 5 - t * 6) * (y / to);
			for (let dx = -ceil(wide); dx <= wide; dx++) { const u = dx / wide; if (abs(u) > 1 || (y < 7 && abs(u) > y / 7)) continue; const i = y * W + x + dx; if ((y > to - 3 || rock.far[i] >= 1) && (!page.folded || rock.limit[i] > 3 || level[i] === 7)) put(x + dx, y, fall[tone(0.2 + 2.3 * wave((y - t * 62) / 13 + chance(dx + 20, 210) * 9, 211 + (dx + 20) % 7) - (abs(u) > 0.75 ? 0.9 : 0) + (dx === 0 ? 0.4 : 0), dx, y, 4, 0.2)]); }
		}
		if (dry < to) for (let n = 0; n < 16; n++) { const part = (t * (0.9 + 0.5 * chance(n, 212)) + chance(n, 213)) % 1, side = chance(n, 214) * 2 - 1, high = (6 + 9 * chance(n, 215)) * page.f; const [sx, sy] = [x + side * (w * 0.4 + part * w * 1.5), to - 1 - high * sin(part * PI) * (1 - abs(side) * 0.4)]; for (let k = part < 0.4 ? 1 : 0; k >= 0; k--) if (rock.sort[round(sy) * W + round(sx)] !== FRONT) put(round(sx) + k, round(sy), fall[part < 0.5 ? 3 : 2]); }
	}
	function springs(t) {
		const { fall } = colors, on = scene.light > 1 && scene.light < REST;
		for (const { x, y, half, lip, tall, seed } of page.pools) {
			if (lit(x, y) < 2 && !on) continue;
			for (let dx = -floor(half); dx < half; dx++) { const px0 = x + dx, i = y * W + px0; if (px0 >= 0 && px0 < W) for (const row of [-1, 1]) if (rock.sort[i + row * W] === POOL && sin(dx * 0.5 + row * 2 + t * 1.6 + seed) * sin(dx * 0.17 - t * 0.7) > 0.8) px[i + row * W] = fall[3]; }
			// What runs over the edge
			for (let n = 0; n < 3; n++) { const mid = round(x + (n - 1) * half * 0.62 + (chance(n, seed) - 0.5) * 5), wide = 1 + floor(chance(n, seed + 9) * 3); for (let dx = 0; dx < wide; dx++) { const sx = mid + dx, top = round(lip(sx)); for (let y1 = top; y1 < top + tall; y1++) if (sx >= 0 && sx < W && rock.sort[y1 * W + sx] === LIME) put(sx, y1, fall[tone(1.3 + 2.8 * wave((y1 - t * 24) / 5 + dx * 3.7 + n * 5, seed + 220), dx, y1, 4, 0)]); } }
		}
	}
	const SWELL = 0.18, FALL = 0.26;
	// A drop comes out under the dialogue box, hangs there until it is heavy enough, and lets go.
	function drops(t) {
		const { cx, tip, s } = page, { drop } = scene, top = scene.pearl ? scene.pearl.y - scene.pearl.r : page.cy, { fall } = colors;
		if (drop) {
			const age = t - drop.from;
			if (age < SWELL) { const size = ceil(age / SWELL * 5); for (let k = 0; k < size; k++) for (let x = -(k > 0 && k < 4 ? 2 : 1) + (size < 3 ? 1 : 0); x <= (k > 0 && k < 4 ? 2 : 1) - (size < 3 ? 1 : 0); x++) put(cx + x, tip + k, fall[k === 1 && x === -1 ? 4 : x > 0 ? 2 : 3]); } else stamp('drop', cx - 1, mix(tip, top - 4, ((age - SWELL) / FALL) ** 2), fall);
		}
		const age = t - scene.splash;
		if (age < 0.36) for (let n = 0; n < 11; n++) { const side = n - 5; put(round(cx + side * (2 + age * 20) * s), round(top - (1 - abs(side) * 0.13) * 74 * age * (1 - age * 2.8) * s - 1), fall[n % 2 ? 4 : 3]); }
	}
	// The first thin layer comes off the pearl and sails to somebody who can use it.
	function cup(t) {
		const { cx, cy, s, lake: line, bare, folded } = page, at = scene.cup; if (!(at > 0 && at < 1) || !bare || !scene.awake) return;
		const off = within(at / 0.16), sail = within((at - 0.16) / 0.74), jump = within((at - 0.9) / 0.1), beside = bare.x + 14 * bare.k + 10, from = max(cx - 80 * s, beside);
		const x = off < 1 ? mix(cx - 10 * s, from, off) : mix(mix(from, beside, smooth(sail)), bare.x - 5 * bare.k, smooth(jump)), y = off < 1 ? mix(cy - 8 * s, line + 5, off * off) - 26 * s * sin(off * PI) : mix(line + 5 + (sail > 0 && sin(t * 3) > 0 ? 1 : 0), bare.y - 18 * bare.k, jump) - 17 * sin(jump * PI);  // Over its eyes
		const sunk = folded && scene.failed ? floor(7 * within((t - scene.failedAt - 0.5) * 1.5)) : 0;  // In a folded window it would be left half behind the words.
		if (off === 1 && !jump && sunk < 7) for (let k = 0; k < 15; k++) put(round(x) + k - 7, round(y) + 2, colors.fall[2 + (k % 5 === 0)]); stamp('cup', x - 7, y - 5 + sunk, colors.cup, sunk);
	}
	function frame(t) {
		const { cx, lake: line } = page; px.set(shown); over.fill(0);
		// The front of the light is the brightest part of it.
		for (const { flare, order, tint } of scene.sweeps) if (flare) for (let j = flare[0]; j < flare[1]; j++) { const i = order[j]; if (rock.limit[i] > 8 && rock.sort[i] !== FRONT) px[i] = blend(px[i], colors.cave[ROCK * 8 + tint][level[i] > 2 ? 5 : 4]); }
		waterfall(t); if (scene.awake) lid(); springs(t); sleeper(t); if (scene.awake) valve(t); drops(t);
		if (scene.pearl) pearl(scene.pearl.x, scene.pearl.y, scene.pearl.r, scene.turn, scene.pearl.clip && page.rim); if (scene.point) pearl(scene.point.x, scene.point.y, scene.point.r, 0);
		lake(t); mist(t, line - 2, -4, 251, 0.44); cup(t); page.front.forEach((crab) => hermit(crab, t)); if (scene.dusk) dim(); if (scene.open) for (let i = 0; i < px.length; i++) if (level[i] === OUTSIDE) px[i] = 0; scene.spark?.(t);
	}

	// Without the pearl everything goes back to the color of the page: behind words first and nearly all the way, and least what was bright.
	function dim() {
		const { veil } = page, [r, g, b] = colors.page, near = r * 0.3 + g * 0.6 + b * 0.1;
		for (let i = 0; i < px.length; i++) {
			const c = px[i], [cr, cg, cb] = [c & 255, (c >> 8) & 255, (c >> 16) & 255], far = abs(cr * 0.3 + cg * 0.6 + cb * 0.1 - near), k = floor(max(scene.dusk * mix(0.9, day ? 0.7 : 0.42, within((far - 28) / 90)), within(scene.dusk * 1.7 - 0.25) * veil[i] * 0.94) * 20 + 0.5) / 20;
			px[i] = (0xff000000 | (mix(cb, b, k) << 16) | (mix(cg, g, k) << 8) | mix(cr, r, k)) >>> 0;
		}
	}

	// ---------- The page around it ----------
	const find = (selector) => [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length);
	// Where the page has its words, in pixels of the picture
	function read() {
		const unit = innerWidth > 760 ? 3 : 2, folded = unit === 2, area = ({ left, top, right, bottom }) => ({ x: left / unit, y: top / unit, w: (right - left) / unit, h: (bottom - top) / unit });
		const box = area(talk.getBoundingClientRect()), all = (selector) => find(selector).map((element) => area(element.getBoundingClientRect())); box.y += scroller.scrollTop / unit;
		const names = find('.group :is(.px-heading, .px-name)').map((element) => { const range = document.createRange(); range.selectNodeContents(element); return area(range.getBoundingClientRect()); });
		return { unit, folded, box, wing: folded ? 0 : all('.sidebar')[0].w, names, bars: all('.top-bar, .section-tabs, .update-tab-link, .nav-trigger'), controls: all('.group :is(.px-stepper, .px-switch)') };
	}
	function measure() {
		const now = read(), { unit, folded, box, names, wing } = now, before = page?.key, key = JSON.stringify([innerWidth, innerHeight, root.dataset.theme, box, wing, names], (name, value) => (typeof value === 'number' ? round(value) : value));
		if (key === before) return false;
		[W, H, day] = [ceil(innerWidth / unit), ceil(innerHeight / unit), root.dataset.theme === 'light']; page = Object.assign(now, { key });
		const line = H - (folded ? 16 : max(22, round(H * 0.11))), under = box.y + box.h, s = within((line - under) / 82, 0.5), f = folded ? 0.6 : within(H / 240, 0.7), head = 4 + box.h, label = folded ? 0 : max(0, ...names.map(({ x, w }) => x + w));
		// The shell lies in the middle of the window, or as near to it as the rows allow. For the great picture the box goes to the top.
		const cx = round(max(W / 2, label + 46 * s + 18)), S = min(1, (line - head) / 179, W / 290), hy = round(line - 40 * S), long = min(W / 2 - 4, W - cx + 10), left = cx - 70 * s - 10, right = cx + 70 * s + 10, m = within(min(s * 1.05, left / 100), 0.5);
		Object.assign(now, { s, f, m, cx, cy: round(line - 26 * s), lake: line, head, left, right, tip: ceil(under), low: max(under, ...[...names, ...now.controls].map(({ y, h }) => y + h)) + 4, show: { s: S, hy, long, tall: min((hy - head - 4) / 1.07, long * 1.2), r: 50 * S }, beam: { x: cx - 66 * s } });
		now.fall = folded ? { x: round(W - 28), w: 6, to: line } : { x: round((max(...now.bars.filter(({ x }) => x < wing / 2).map((bar) => bar.x + bar.w)) + box.x) / 2 - 1), w: 7, to: line };
		now.bat = folded ? { x: 13, y: ceil(under) + 5, side: 1, k: 0.5, reach: 38 } : { x: round(wing * 0.42), y: round(max(...now.bars.filter(({ x }) => x < wing * 0.4).map(({ y, h }) => y + h)) + 14 * f), side: 1, k: f * 0.95, reach: wing * 0.98 };
		// No smudges between the words: the header is calm as a whole, and in a folded window all of the page is.
		const around = (list) => { const [x, y] = ['x', 'y'].map((side) => min(...list.map((area) => area[side]))); return { x, y, w: max(...list.map((area) => area.x + area.w)) - x, h: max(...list.map((area) => area.y + area.h)) - y }; };
		now.calm = folded ? [{ x: 0, y: 0, w: W, h: under - 16 }] : [...now.bars, ...[names, now.controls].filter(({ length }) => length).map(around), { x: box.x, y: 0, w: W, h: under - 18 }];
		now.lamps = [
			{ x: left * 0.47, y: line - 44 * m, z: 14, power: 5.4, reach: 38 * m, tint: 2 }, { x: right + (W - right) * 0.6, y: line - 30 * m, z: 14, power: 4.6, reach: 42 * m, tint: 3 },
			{ x: now.bat.x - 16 * now.bat.k, y: now.bat.y + 8 * f, z: 12, power: 5.4, reach: 34 * f, tint: 4 }, { x: cx, y: line - 34 * s, tint: 5 }, { x: cx, y: line - 24 * s, tint: 6 }];
		return true;
	}
	function prepare() {
		if (!measure() && rock) return; mixColors(); build(); pictures = []; const { s, f, cx, lake: line, left, right, folded, unit, bank, edge } = page, size = W * H;
		[shown, px, over, level] = [new Uint32Array(size), new Uint32Array(size), new Uint32Array(size), new Uint8Array(size).fill(OUTSIDE)]; page.fall.to = round(min(line, bank(page.fall.x) + 2));
		// Whoever comes to look, one after the other
		page.front = [[88, null, 'fire', 1, 18], [W / f - (W < 330 ? 24 : 38), 0, 'blue', 1.06, 34], [W / f - 78, 1, 'leaf', 0.92, 58]].filter((seat, n, all) => { const mine = all.filter(([x]) => (x * f > W / 2) === (seat[0] * f > W / 2)); return mine.indexOf(seat) < floor(seat[0] * f > W / 2 ? (W - right) / 38 / max(f, 0.75) : left / 32 / f); })
			.map(([x, house, coat, k, from], n) => ({ x: round(x * f), y: round(edge(x * f)) + 2, house, coat, k: k * max(f, 0.72), from, n, flip: x * f > W / 2 })).sort((a, b) => a.y - b.y);
		page.bare = page.front.find(({ house }) => house === null);
		page.veil = Float32Array.from(rock.limit, (far, i) => { const y = floor(i / W), words = min(far, ...(folded ? [...page.names, ...page.controls] : []).map((area) => hypot(max(area.x - i % W, i % W - area.x - area.w, 0), max(area.y - y, y - area.y - area.h, 0)))); return 1 - ease(words / 22); });
		[back, front].forEach(({ canvas }) => { Object.assign(canvas, { width: W, height: H }); Object.assign(canvas.style, { width: `${W * unit}px`, height: `${H * unit}px` }); });
		home.sheets = [back, front].map((on) => { const image = on.createImageData(W, H); return { on, image, data: new Uint32Array(image.data.buffer) }; });
		const bar = document.querySelector('.sidebar').getBoundingClientRect(); ['left', 'top', 'width', 'height'].forEach((side) => { home.querySelector('.grotto-bar').style[side] = `${bar[side]}px`; }); if (number.isConnected) overlay(true);
		if (scene && scene.light !== null) { shown.set(picture(scene.light)); level.fill(scene.light); scene.open = false; scene.sweeps = []; }
	}
	// The number in three parts. When its point drops out, a paler one keeps the place, so that the number can always be read.
	function spell(text) { const [, before, dot, after] = /^([^.]*)(\.?)(.*)$/s.exec(text || ''); ['b', 'i', 'u'].forEach((part, n) => { number.querySelector(part).textContent = [before, dot, after][n]; }); }
	function slot() {
		const real = version.firstChild, at = version.textContent.indexOf('.'); let rect = number.isConnected ? number.querySelector('i').getBoundingClientRect() : null;
		if (!rect?.width && real) { const range = document.createRange(); range.setStart(real, max(0, at)); range.setEnd(real, max(0, at) + 1); rect = range.getBoundingClientRect(); }
		if (!rect?.width) rect = version.getBoundingClientRect();
		// Where the point stands in this font: near the foot of the line
		const [px, py] = [rect.left + min(rect.width / 2, 7), rect.top + rect.height * 0.722]; return { px, py, x: round(px / page.unit), y: round(py / page.unit), left: version.getBoundingClientRect().left / page.unit };
	}
	function overlay(on) {
		body.classList.toggle('grotto-number', on); if (!on) return number.remove(); const { offsetLeft, offsetTop, offsetWidth } = version;
		Object.assign(number.style, { left: `${offsetLeft}px`, top: `${offsetTop}px`, width: `${offsetWidth}px` }); if (!number.isConnected) version.after(number);
	}
	// For the great picture the words step back and the dialogue box goes to the top of the window.
	function stage(up, bare) {
		const on = body.classList.contains('grotto-show');
		if (up && !on) {
			const { top } = talk.getBoundingClientRect(); scene.scrolled = scroller.scrollTop; for (const [name, value] of [['scrolled', -scene.scrolled], ['head', ceil((page.head + 1) * page.unit)], ['scrollbar', scroller.offsetWidth - scroller.clientWidth]]) body.style.setProperty(`--grotto-${name}`, `${value}px`);
			body.classList.add('grotto-show'); talk.style.translate = `0 ${round(4 * page.unit - top)}px`; addEventListener('pointermove', touched);
		} else if (!up && on) {
			body.classList.remove('grotto-show'); for (const element of [talk, body]) { ['translate', '--grotto-scrolled', '--grotto-head', '--grotto-scrollbar'].forEach((name) => element.style.removeProperty(name)); if (!element.getAttribute('style')) element.removeAttribute('style'); }
			scroller.scrollTop = scene?.scrolled || 0; removeEventListener('pointermove', touched);
		}
		body.classList.toggle('grotto-bare', Boolean(bare)); if (!bare) { body.classList.remove('grotto-hand'); letGo(); }
	}
	// Whoever moves the mouse gets back what is under it.
	function touched({ clientX, clientY, movementX, movementY }) {
		if (!movementX && !movementY) return; body.classList.add('grotto-hand'); const under = document.elementFromPoint(clientX, clientY)?.closest('.sidebar, .top-bar, .section-tabs, .pair, .group'); letGo(); under?.classList.add('grotto-held');
	}
	const letGo = () => document.querySelector('.grotto-held')?.classList.remove('grotto-held');

	// ---------- What happens ----------
	const bend = (a, b, c, part) => (1 - part) ** 2 * a + 2 * part * (1 - part) * b + part * part * c;
	// From the number over its first digit, down beside the page, and in over the lake. No word is in the way.
	function way(part, seat) {
		const from = slot(), { box, s, cx, cy, folded, lake: line } = page, gutter = box.x - (folded ? 3.4 : 6), low = folded ? line - 14 * s : min(page.low, line - 6), high = from.y - (folded ? 11 : 9);
		if (part < 0.3) { const p = part / 0.3; return [bend(from.x, mix(from.x, from.left, 0.6), gutter, p), bend(from.y, high * 2 - from.y + 4, from.y + 3, p)]; }
		if (part < 0.62) { const p = (part - 0.3) / 0.32; return [gutter, mix(from.y + 3, low, p ** 1.5)]; }
		const p = smooth((part - 0.62) / 0.38) * 0.6 + (part - 0.62) / 0.38 * 0.4, q = 1 - p, by = [gutter, line + 2 * s, cx - 34 * s, cy - 54 * s];
		return [q ** 3 * gutter + 3 * q * q * p * by[0] + 3 * q * p * p * by[2] + p ** 3 * seat.x, q ** 3 * low + 3 * q * q * p * by[1] + 3 * q * p * p * by[3] + p ** 3 * seat.y];
	}
	const seat = (r) => ({ x: page.cx + 0.5, y: page.cy + 5 * page.s - r * 0.72 });
	const SIZES = [[0, 1.6], [4, 2.6], [15, 6], [30, 9], [45, 12], [60, 15], [75, 19], [90, 24], [101, 25]];
	function size(percent) { const at = max(1, SIZES.findIndex(([from]) => from > percent)), [[a, r], [b, q]] = [SIZES[at - 1], SIZES[at]]; return mix(r, q, (percent - a) / (b - a)) * max(page.s, 0.5); }
	const due = (percent) => min(6, floor(percent / 15));
	// Light runs out from what has just woken up, pixel by pixel. Dark runs in from afar to what goes out.
	function sweep(at, t, long = 0.85, away = false) {
		const from = (scene.light !== null && page.lamps[away ? at : at - 1]) || { x: page.cx, y: page.cy, tint: 1 }, size = W * H, keys = new Uint16Array(size), upto = new Uint32Array(1025), order = new Uint32Array(size);
		for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) upto[1 + (keys[i] = within(round((hypot(x - from.x, y - from.y) + rock.rough[i]) * 2 + 20), 0, 1022))]++; for (let key = 0; key < 1024; key++) upto[key + 1] += upto[key];
		const next = upto.slice(); for (let i = 0; i < size; i++) order[next[keys[i]]++] = i;
		scene.sweeps.push({ at, from: t, long, away, order, upto, tint: from.tint, most: upto.indexOf(size), done: away ? size : 0 }); scene.light = at;
	}
	function shine(t) {
		scene.sweeps = scene.sweeps.filter((ring) => {
			const { at, away, order, upto, most } = ring, part = within((t - ring.from) / ring.long), source = picture(at);
			const to = upto[round(most * (away ? 1 - ease(part) : 1 - (1 - part) ** 1.7))], [low, high] = away ? [to, ring.done] : [ring.done, to];
			for (let j = low; j < high; j++) { const i = order[j]; if (!away && level[i] !== OUTSIDE && level[i] > at) continue; shown[i] = source[i]; level[i] = at; }
			ring.flare = !away && part < 0.8 && [max(low, upto[max(0, upto.findIndex((count) => count >= to) - 14)]), to]; ring.done = to; if (part === 1) scene.open = false; return part < 1;
		});
	}
	function swing(dt, goal, force = 170, drag = 15) { for (let k = 0; k < 2; k++) { scene.speed += ((goal - scene.lift) * force - scene.speed * drag) * dt / 2; scene.lift += scene.speed * dt / 2; } }
	const toward = (part) => (part < 0.4 ? 1 : part > 0.6 ? -1 : 0);
	function begin() {
		prepare();
		scene = { percent: state.percent || 0, light: null, sweeps: [], open: true, awake: false, lift: 1.5, speed: 0, glow: 0.12, swell: 0, grow: 0, deep: 1, r: 1.6 * page.s, turn: 0, splash: -9, passed: -9, drop: null, last: -9, given: -1, cup: 0, wake: 0, cheer: 0, nap: 0, calm: 0, dusk: 0, sheen: 9, squash: 1, old: version.textContent, look: (part) => [toward(part), 0], lids: () => 0 };
		shown.fill(0); level.fill(OUTSIDE); page.front.forEach((crab) => { crab.since = undefined; });
	}
	const LAND = 1.35;
	function hit(t) {
		const { percent } = scene; Object.assign(scene, { splash: t, grown: scene.r, given: percent, drop: null });
		// One thing wakes at a time, even when an install runs faster than that.
		if (due(percent) > scene.light) { sweep(scene.first ? scene.light + 1 : due(percent), t); scene.passed = t; scene.first = true; }
	}
	function lying(dt) { const { r } = scene; scene.turn += dt * 0.7; scene.pearl = { ...seat(r), r, clip: true }; scene.glow = 0.15 + 0.85 * within(r / 22 / page.s); }
	function keep(t, dt) {
		const { s } = page, since = t - scene.splash; scene.percent = max(scene.percent, min(state.percent || 0, scene.percent + 45 * dt));
		const { percent } = scene; if (!scene.sweeps.length && scene.light === null) sweep(0, t, 0.7, true); scene.awake = true; scene.deep = max(0, 1 - springy((t - 0.62) / 0.58));
		// It comes up asleep, until something comes flying
		scene.lids = (part) => (t < 0.92 + part * 0.12 ? 1 : percent > 89 && since > 0.3 ? within((since - 0.3 - part * 0.3) * 4) : within(1 - abs(since - 0.36 - part * 0.5) * 9));
		if (t < LAND) {
			const part = within((t - 0.1) / (LAND - 0.1)), [x, y] = way(part, seat(scene.r)); number.classList.toggle('open', part > 0);
			scene.point = { x, y, r: part < 0.12 ? 1 : min(1.8, 1 + part) }; scene.look = (at) => [part > 0.8 ? toward(at) : -1, part > 0.75 ? -1 : 0]; return swing(dt, t < 0.9 ? 1.5 : 26 * s, 130);
		}
		if (scene.point) { scene.point = null; hit(t); scene.last = t - 0.3; }
		// One drop for every 4%, and time to follow each of them
		if (!scene.drop && t - scene.last > (due(percent) > scene.light ? 0.4 : 0.5) && percent < 100 && (due(percent) > scene.light || percent - scene.given >= (scene.given < 0 ? 1 : 3.9))) { scene.drop = { from: t }; scene.last = t; }
		if (scene.drop && t - scene.drop.from >= SWELL + FALL) hit(t); scene.r = mix(scene.grown, size(scene.given), springy((t - scene.splash - 0.08) / 0.3)); lying(dt); scene.cup = max(scene.cup, within((percent - 45) / 30, 0, 0.9));
		const open = max(9 * s, 1.72 * scene.r - 1 * s), gulp = since < 0.2 && t > LAND + 0.3; swing(dt, gulp ? max(1.5, 1.72 * scene.r - 9 * s) : open + 0.9 * sin(t * 1.4));
		scene.lift = max(scene.lift, scene.r > 13 * s ? 1.72 * scene.r - 3 * s : 1); scene.swell = percent > 89 ? 2.4 * sin(within((since - 0.2) / 1.1) * PI) : 0;
		scene.look = (part) => [toward(part), scene.drop ? (t - scene.drop.from > SWELL + FALL * 0.6 ? 0 : -1) : since < 0.3 ? 1 : 0];
	}
	const last = {}, shut = () => 1 - 7 * page.s, pair = (part) => [4, 5].includes(round(part * (page.s < 0.7 ? 7 : 11)));
	function arrive(t, dt, now) {
		const { cx, s, show } = page, A = 70 * s, full = show.r, rest = { x: cx + 0.5, y: round(show.hy - full - 8 * show.s + 1.5 * sin(now * 1.6)) }, fold = t - 2.42; if (!last.on) Object.assign(last, { on: true, lift: scene.lift, r: scene.r });
		stage(t > 0.2 && t < 3.25, t > 0.12 && t < 2.95); if (t >= 2.7) talk.style.translate = ''; body.classList.toggle('grotto-rest', t > 2.95);
		scene.point = null; scene.awake = true; scene.deep = 0; scene.percent = min(100, scene.percent + 120 * dt); scene.cup = max(scene.cup, within(t / 0.9, 0, 0.9));
		if (t < 0.4) { scene.drop ||= { from: now - 0.02 }; scene.look = (part) => [toward(part), -1]; }
		if (t >= 0.4 && !last.hit) { last.hit = true; dot = { name: state.offer.name }; dress(); hit(now); scene.sweeps = []; sweep(7, now, 0.9); scene.passed = now; }
		// All of its eyes follow the pearl home. Then they fall shut, one after the other. When it is dark, the shell opens a crack once more.
		const peek = ease(min(t - 5.65, 6.95 - t) / 0.3);
		if (t >= 0.4) scene.look = (part) => [t > 2.5 ? -0.8 : toward(part), -1]; scene.lids = (part) => (t < 0.3 ? 0 : t < 0.62 ? 1 - within((t - 0.46) * 12) : t > 4 ? min(within((t - 4.4 - part * 0.5) * 5), pair(part) ? 1 - peek : 1) : within(1 - abs(t - 1.5 - part * 0.5) * 9));
		scene.swell = 2.5 * sin(within((t - 0.28) / 0.4) * PI);
		// The lid rises as one and closed, then all of its ribs spread, the middle ones first, and the lower valve opens with them.
		const rise = t - 0.5, spread = t - 0.86, share = (far) => (fold < 0 ? springy((spread - far * 0.004) / 0.6) : 1 - ease((fold - (7 - far) * 0.02) / 0.75));
		if (rise < 0) { swing(dt, last.lift - (t > 0.3 ? 5 * s : 0)); scene.lift = max(scene.lift, 1.72 * scene.r - 3 * s); }
		else if (spread < 0) scene.lift = mix(last.lift, A, ease(rise / 0.4));
		else if (fold < 0.9) {
			scene.grow = share(2); scene.ribs = Array.from({ length: RIBS }, (none, n) => mix(shape().A, show.long, share(abs(n - 7)))); scene.squash = mix(fold < 0 ? 1 : 0.5, show.tall / show.long, share(3)); scene.lift = A;
		} else { scene.ribs = null; scene.grow = 0; scene.lift = mix(0.5 * A, shut(), ease((fold - 0.9) / 2)) + peek * 8 * s; }
		scene.sheen = t > 1.4 && t < 2.45 ? mix(-2.1, 2.1, (t - 1.4) / 1.05) : 9; scene.cheer = t > 1.3 && t < 2.6 ? now - t + 1.3 : 0;
		const big = ease((t - 0.5) / 0.85), away = within((t - 2.36) / 2);
		scene.turn += dt; scene.glow = t < 2.4 ? max(scene.glow, big) : 1 - 0.88 * away; scene.r = t < 0.5 ? last.r : mix(last.r, full, big);
		if (!away) scene.pearl = { x: rest.x, y: mix(seat(scene.r).y, rest.y, big), r: round(scene.r * 2) / 2, clip: big < 0.5 };
		else if (scene.pearl) { const { x, y, r } = scene.pearl, { unit } = page; scene.pearl = null; Object.assign(dot, { from: { x: x * unit, y: y * unit, wide: r * 2 * unit, unit, turn: scene.turn }, since: performance.now() }); home.append(sprite.canvas); fly(); }
		// Its light goes home with the pearl: one lamp after the other goes out, the water comes to rest, and everybody falls asleep.
		[2.4, 2.72, 3.05, 3.4, 3.75, 4.1, 4.45].forEach((from, n) => { if (t >= from && !last[from]) { last[from] = true; sweep(n < 6 ? 6 - n : REST, now, 0.55, true); } });
		Object.assign(scene, { calm: ease((t - 2.8) / 2.2), dusk: within((t - 2.6) / 2.6), nap: within((t - 4.4) / 1.2) });
		scene.spark = () => { const gleaming = sin(within((t - 1.62) / 0.5) * PI), { x, y, r } = scene.pearl || rest; if (gleaming > 0.1) star(round(x - r * 0.62), round(y - r * 0.7), round(gleaming * r * 0.5)); }; return t > 7;
	}
	// ---------- The pearl that stays ----------
	const DOT = 2, FLIGHT = 2.2;  // Dots of three pixels would make a square of a pearl this small
	// From the shell to the number the pearl is a picture of its own, so that it can take its time while the page is back.
	function bead(dots) {
		const { canvas } = sprite, r = dots / 2, far = (x, y) => hypot(x + 0.5 - r, y + 0.5 - r), inside = (x, y) => far(x, y) <= r - (dots === 6 ? 0.2 : 0);
		const image = sprite.createImageData(dots, dots), data = new Uint32Array(image.data.buffer), [line] = colors.bead, small = dots < 14; if (!small) pearl(r, r, r, dot.turn || 0, null, data, dots, dots);
		for (let y = 0, i = 0; y < dots; y++) for (let x = 0; x < dots; x++, i++) {
			if (!inside(x, y)) { data[i] = 0; continue; }
			const nx = (x + 0.5) / r - 1, ny = (y + 0.5) / r - 1, light = -nx * 0.62 - ny * 0.72, side = nx * 0.72 - ny * 0.5, edge = !(inside(x - 1, y) && inside(x + 1, y) && inside(x, y - 1) && inside(x, y + 1));
			if (small) data[i] = colors.bead[light > 0.42 ? 8 : light < -0.5 ? 1 : (light > 0.05 ? 5 : 2) + (side > 0.28 ? 2 : side < -0.28 ? 0 : 1)];
			// The smaller it gets, the darker its outline
			if (edge) data[i] = small ? (far(x, y) < r - 0.8 ? blend(data[i], line) : line) : dots > 30 ? data[i] : dots > 20 ? blend(data[i], line) : blend(blend(data[i], line), line);
		}
		if (canvas.width !== dots) canvas.width = canvas.height = dots;
		sprite.putImageData(image, 0, 0);
	}
	const lay = (x, y, wide) => Object.assign(sprite.canvas.style, { left: `${x}px`, top: `${y}px`, width: `${wide}px`, height: `${wide}px` });
	// Its place in the number: on the line of the digits, with the outline just below it
	function place() {
		const { left, right, top, bottom } = number.querySelector('i').getBoundingClientRect(), dots = round(parseFloat(getComputedStyle(number).fontSize) * 0.31), wide = dots * DOT;
		return { left, top, dots, wide, x: round((left + right - wide) / 2), y: round(bottom) + DOT - wide };
	}
	// A calm arc: up past the end of the words in the dialogue box, over the page, and in between the label and the
	// digits. The pearl gets smaller by the same share all the way.
	function fly() {
		const { from, since } = dot, time = (performance.now() - since) / 1000, part = smooth(within(time / FLIGHT)), to = place(), half = to.wide / 2;
		const wide = from.wide * (to.wide / from.wide) ** part, unit = wide > 48 ? from.unit : DOT, dots = max(to.dots, round(wide / unit)), end = { x: to.x + half, y: to.y + half };
		const rise = { x: from.x + 100, y: min(from.y, end.y) - 110 }, sink = { x: end.x + to.wide * 2, y: end.y - to.wide * 2.4 }, left = 1 - part;
		dot.turn = from.turn + time; bead(dots);
		lay(...['x', 'y'].map((side) => round(left ** 3 * from[side] + 3 * left * left * part * rise[side] + 3 * left * part * part * sink[side] + part ** 3 * end[side] - dots * unit / 2)), dots * unit);
		if (part < 1) flying = requestAnimationFrame(fly); else { settle(); shimmer(); }
	}
	// The number with the pearl as its point. The digits move apart for it, and the real text keeps its place without a color.
	function dress() {
		const light = root.dataset.theme === 'light', [before, point, after] = number.children, text = state.installed === installed ? dot.name : version.textContent;
		if (light !== day) { day = light; mixColors(); }
		overlay(true); number.className = `side-name grotto-word pearly${dot.home ? '' : ' open'}`; spell(text); point.textContent = '';
		// In a name without a point, or with one too far away to be seen, the pearl stands in front.
		if (!text.includes('.') || point.offsetLeft + point.offsetWidth > number.clientWidth) [before.textContent, after.textContent] = ['', text];
		if (dot.home) { const { left, top, dots, wide, x, y } = place(); bead(dots); point.append(sprite.canvas); lay(x - left, y - top, wide); }
		if (watch) return;
		watch = new ResizeObserver(dress); [version, point].forEach((part) => watch.observe(part));
	}
	const settle = () => { dot = { name: state.offer.name, ...dot, home: true }; dress(); };  // From now on it stays.
	// A thin band of mother-of-pearl runs from the pearl through the digits, and leaves its colors on them.
	function shimmer() {
		const parts = ['b', 'u'].map((name) => number.querySelector(name)), wide = parts.map((part) => part.getBoundingClientRect().width), speed = max(60, max(...wide) / 0.7);
		number.animate({ color: ['var(--text-bright)', 'var(--text-bright)'] }, 700);  // The dots of a name that is cut off come last
		parts.forEach((part, n) => {
			const time = (wide[n] + 12) / speed * 1000, ends = ['-12px 0, 100% 0, 0 0', 'calc(100% + 12px) 0, 100% 0, 0 0'].map((at) => (n ? at : at.replace(' 100% 0', ' 0 0')));
			part.animate({ backgroundPosition: n ? ends : ends.reverse(), backgroundSize: ['12px 100%, 100% 100%, auto', '12px 100%, 0 100%, auto'] }, { duration: time, easing: `steps(${max(1, ceil(wide[n] / 3))})` });
		});
	}
	const shy = (part) => ([3, 7, 8].includes(round(part * (page.s < 0.7 ? 7 : 11))) ? 0 : 1);
	function giveUp(t, dt, now) {
		if (!last.on) { Object.assign(last, { on: true }); Object.assign(scene, { failed: true, failedAt: now, drop: null, awake: true, deep: 0 }); sweep(REST, now, 1.2, true); }
		Object.assign(scene, { calm: ease((t - 0.6) / 1.8), dusk: within((t - 0.8) / 2.2) }); body.classList.toggle('grotto-rest', t > 1.2);
		// The point goes back the way it came: nothing is lost.
		const part = within((t - 0.1) / 1.1);
		if (part < 1) { const [x, y] = way(1 - part, seat(2)); scene.point = { x, y, r: part > 0.9 ? 1 : 1.8 }; } else if (scene.point) { scene.point = null; overlay(false); }
		scene.pearl = { ...seat(scene.r), r: scene.r, clip: true }; scene.glow += (0.16 - scene.glow) * 0.15; scene.swell = 0; if (scene.r > 4 * page.s) scene.r = max(4 * page.s, scene.r - dt * 14);
		swing(dt, 1.5 * page.s, 40, 12); scene.look = (at) => [t > 1.4 ? Math.sign(sin(t * 1.3)) : toward(at), 0]; scene.lids = (at) => (shy(at) ? within(t * 3 - at) : 0);
		return t > 4.2;
	}
	function paint(t) { frame(t); home.sheets.forEach(({ on, image, data }, n) => { data.set(n ? over : px); on.putImageData(image, 0, 0); }); }
	function run(phase) {
		if (phase === 'installing') { clear(); begin(); }
		body.classList.add('grotto'); spell(scene.old); overlay(true); Object.keys(last).forEach((key) => delete last[key]);
		// The clock of the scene goes on through all of its parts.
		const since = performance.now(), start = scene.clock || 0; let before = since;
		const tick = () => {
			const time = performance.now(), t = (time - since) / 1000, dt = min(0.1, (time - before) / 1000); before = time;
			if (phase === 'done' && resized > since) { hold(); if (!dot?.from) { settle(); shimmer(); } return; }  // In another window it is over at once.
			if (time - resized < 150) return;  // While the window is being pulled
			if (phase !== 'done') prepare(); scene.clock = start + t;
			if (scene.cup > 0 && (scene.cup < 0.16 || scene.cup >= 0.9)) scene.cup = min(1, scene.cup + dt / 5);  // What flies also lands, even when the percent stand still.
			const over = { installing: keep, done: arrive, failed: giveUp }[phase](t, dt, start + t) === true;
			shine(scene.clock); paint(scene.clock);
			if (over) { clearInterval(timer); timer = null; }  // From now on nothing moves.
		};
		clearInterval(timer); timer = setInterval(tick, 45); tick();
	}
	// Without movement: the cave as far as the light has come, or asleep behind the page once it is over
	function hold() {
		const asleep = state.phase !== 'installing', failed = state.phase === 'failed' || Boolean(scene?.failed), percent = asleep && !failed ? 100 : state.percent ?? scene?.percent ?? 0;
		clear(Boolean(dot)); begin(); const { s } = page; body.classList.add('grotto'); body.classList.toggle('grotto-rest', asleep);
		Object.assign(scene, { percent, light: asleep ? REST : due(percent), deep: 0, open: false, awake: true, failed, failedAt: -9, r: failed ? 4 * s : size(percent), clock: 9, cup: percent > 72 ? 1 : percent > 45 ? within((percent - 45) / 30, 0.16) : 0, wake: percent >= 45 && !asleep ? 1 : 0 });
		scene.lift = failed ? 1.5 * s : asleep ? shut() : max(9 * s, 1.72 * scene.r - s); lying(0);
		if (asleep) Object.assign(scene, { calm: 1, dusk: 1, nap: 1, glow: 0.12, lids: failed ? shy : () => 1 }); else { spell(scene.old); overlay(true); number.classList.add('open'); }
		if (asleep && !failed) scene.pearl = null; page.front.forEach((crab) => { crab.since = -9; }); shown.set(picture(scene.light)); level.fill(scene.light); paint(9);
	}
	// A glint on the point: a hint of what is to come
	function gleam() {
		glint.remove(); if (still.matches || !version.textContent.includes('.')) return; const { px, py } = slot(), { left, top } = version.closest('.side').getBoundingClientRect();
		Object.assign(glint.style, { left: `${round(px - left)}px`, top: `${round(py - top)}px` }); version.after(glint);
	}
	function clear(landed) {
		clearInterval(timer); stage(false); timer = scene = null; body.classList.remove('grotto', 'grotto-rest'); glint.remove();
		if (!landed) { cancelAnimationFrame(flying); watch?.disconnect(); sprite.canvas.remove(); dot = watch = null; number.className = 'side-name grotto-word'; overlay(false); }
		[back, front].forEach((on) => on.clearRect(0, 0, on.canvas.width, on.canvas.height));
	}
	const keyed = () => body.classList.add('grotto-keys');  // Only then the focus has to be seen in the picture
	function resize() { resized = performance.now(); clearTimeout(waiting); waiting = setTimeout(() => { if (!home || timer) return; if (scene) hold(); else if (glint.isConnected) { measure(); gleam(); } }, 160); }

	const themed = new MutationObserver(() => { if (dot) dress(); resized = performance.now(); if (scene && !timer) hold(); });

	window.updateAnimations['stable-grotto'] = (next) => {
		const before = state?.phase; state = next;
		if (next.view !== 'stable') {
			if (!home) return; clear(); clearTimeout(waiting); talk.getAnimations().forEach((move) => move.finish());  // The box is home at once
			home.remove(); themed.disconnect(); removeEventListener('resize', resize); removeEventListener('keydown', keyed); body.classList.remove('grotto-keys');
			[home, state, page, rock, pictures, shown, level, px, over] = []; return;
		}
		if (!home) {
			home = document.createElement('div'); home.className = 'grotto-home'; home.setAttribute('aria-hidden', 'true');
			home.innerHTML = '<i class="grotto-base"></i><i class="grotto-bar"></i><canvas class="grotto-behind"></canvas><canvas class="grotto-before"></canvas>';
			[back, front] = [...home.querySelectorAll('canvas')].map((canvas) => canvas.getContext('2d', { willReadFrequently: true }));
			[number, glint] = ['p', 'i'].map((tag) => { const element = document.createElement(tag); element.setAttribute('aria-hidden', 'true'); return element; });
			glint.className = 'grotto-glint'; sprite = document.createElement('canvas').getContext('2d'); sprite.canvas.className = 'grotto-pearl'; number.innerHTML = '<b></b><i></i><u></u>'; body.prepend(home); themed.observe(root, { attributeFilter: ['data-theme'] }); addEventListener('resize', resize); addEventListener('keydown', keyed);
		}
		const { phase } = next, ended = ['done', 'failed'].includes(phase) && before === 'installing' && scene;
		if (phase === 'installing' && before !== phase) installed = next.installed;
		// Once it is over, the cave sleeps, and the pearl stays, until the next install or another view.
		if (phase !== 'installing' && before !== 'installing' && (dot || scene)) { if (dot) dress(); return; }
		if (phase === before && (phase !== 'installing' || !still.matches)) return;
		if (still.matches && (ended || phase === 'installing')) { if (ended || !scene || due(next.percent) !== scene.light) hold(); if (phase === 'done') settle(); }
		else if (ended || phase === 'installing') run(phase);
		else { clear(); measure(); if (phase === 'idle') gleam(); }
	};
})();
