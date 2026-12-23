// Stable: the window is a sunlit sea. One shy little Wishiwashi is joined by more with every percent,
// until hundreds of them turn into one face with the dialogue box for a mouth, and swim past. Then the
// sea goes dark and still, and the little one from the beginning sleeps under the box. Also for Experimental.
(() => {
	'use strict';
	// Tones are colors of the page over each other: a name, then how much of it. With ! it multiplies.
	const SEA = 'water+ice!1+ice!1';
	const TONES = {
		k: `${SEA}+black*.8`, w: 'white', lit: 'water+ice*.4+white*.1', back: 'water+ice!1+black*.06', deep: 'water+ice!1+black*.36', side: 'flying+ice*.5+white*.66',
		under: 'flying+water*.5+white*.3', fin: 'steel+water*.35', cheek: 'psychic+white*.45', hush: `${SEA}+black*.42`,
		i0: `${SEA}+black*.3`, i1: `${SEA}`, i2: 'water+ice!1', i3: 'water+ice*.6', i4: 'ice', i5: 'ice+white*.5', shade: 'flying+water*.25+ice*.3+white*.45',
		g0: `grass+${SEA}*.6+black*.5`, g1: 'grass+water!.9+black*.38', g2: 'grass+bug*.35+water!.5+black*.08', g3: 'grass+bug*.45+white*.12',
		r0: 'rock+ghost*.7+water!1+black*.68', r1: 'ghost+rock*.3+water!.8+black*.42', r2: 'ghost+rock*.4+water!.6+black*.12', r3: 'rock+ghost*.5+steel*.25', r4: 'rock+steel*.6+white*.15',
		s0: 'ground+water*.62+black*.52', s1: 'ground+water*.52+black*.34', s2: 'ground+water*.32+black*.16', s3: 'ground+ice*.2+white*.12',
	};
	// What light mode has instead, and what only one of the two has
	const LIGHT = { ray: 'white', mass: 'water+ice*.45+white*.22', brim: 'water+ice!1+black*.12', near: 'ice+water*.45+white*.4', nearer: 'ice+water*.3+white*.55', sea: 'ice+water*.4+white*.5', dusk: 'white+ice*.32', hush: 'water+ice!1+black*.42', s0: 'ground+water*.35+black*.1', s1: 'ground+water*.2+white*.1', s2: 'ground+white*.35', s3: 'ground+white*.62', r1: 'ghost+rock*.4+black*.28', r2: 'ghost+rock*.5+white*.06', r3: 'rock+ghost*.4+steel*.4', r4: 'rock+steel*.6+white*.35' };
	const DARK = { ray: 'ice+white*.2', mass: `${SEA}+black*.42`, brim: `${SEA}+black*.62`, near: `${SEA}+black*.82`, nearer: `${SEA}+black*.6`, sea: `${SEA}+bg-darker*.55`, dusk: `${SEA}+bg-darker*.8` };
	// Each coral in four tones, from its shadow to its light
	const CORAL = Object.fromEntries(['fairy', 'psychic', 'fire', 'poison', 'ice'].map((name) => [name, [`${name}+water!1+black*.5`, `${name}+water!.6+black*.15`, name, `${name}+white*.42`]]));
	const GRAIN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5], FOLDER = '../../user_files/sprites/front_default/';
	const root = document.documentElement, css = getComputedStyle(root), still = matchMedia('(prefers-reduced-motion: reduce)');
	const { sin, cos, abs, hypot, floor, ceil, round, sqrt, PI } = Math, within = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
	const mix = (from, to, share) => from + (to - from) * within(share), ease = (share) => within(share) ** 2 * (3 - 2 * within(share));
	const chance = (seed) => { const value = sin(seed * 12.9898 + 4.1) * 43758.5453; return value - floor(value); };
	const grain = (x, y) => (GRAIN[(x & 3) + (y & 3) * 4] + 0.5) / 16;
	const pick = (tones, value, x, y) => tones[within(floor(value * (tones.length - 1) + grain(x, y)), 0, tones.length - 1)];
	const pen = (width = 1, height = 1) => Object.assign(document.createElement('canvas'), { width, height }).getContext('2d', { willReadFrequently: true });
	const dot = pen();
	let [sea, nose, page, made, scene, state, timer, words, moved = [0, 0, 0], aside = 0, later] = [];  // page: what was measured. made: what was painted for it. moved: how far the words are from their place, and the tab from its own
	let [colors, inks, art] = [{}, {}, new Map()]; const kept = (key, make) => { if (!art.has(key)) art.set(key, make()); return art.get(key); };
	function ink(name) {
		return inks[name] ||= (() => {
			((page.light ? LIGHT : DARK)[name] || TONES[name] || name).split('+').forEach((part) => {
				const [color, share = 1] = part.split(/[*!]/); dot.globalCompositeOperation = part.includes('!') ? 'multiply' : 'source-over'; dot.globalAlpha = share;
				dot.fillStyle = css.getPropertyValue(`--type-${color}`) || css.getPropertyValue(`--${color}`) || color; dot.fillRect(0, 0, 1, 1);
			});
			return new Uint32Array(dot.getImageData(0, 0, 1, 1).data.buffer)[0];
		})();
	}
	const tone = (name) => colors[name] ||= `#${[0, 8, 16].map((by) => (ink(name) >> by & 255).toString(16).padStart(2, '0')).join('')}`;
	// A picture from a rule that names the tone of each pixel, and perhaps one for how solid it is there
	function paint(width, height, rule, solid = () => 1) {
		const on = pen(width, height), sheet = on.createImageData(width, height), dots = new Uint32Array(sheet.data.buffer);
		for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) { const name = rule(x, y); if (name) dots[x + y * width] = (ink(name) & 0xffffff | round(solid(x, y) * 255) << 24) >>> 0; }
		on.putImageData(sheet, 0, 0);
		return on.canvas;
	}
	function box(on, color, x, y, w = 1, h = 1) { on.fillStyle = tone(color); on.fillRect(round(x), round(y), round(w), round(h)); }
	function disc(on, color, x, y, rx, ry = rx) {
		on.fillStyle = tone(color);
		for (let row = floor(y - ry); row <= y + ry; row++) { const half = rx * sqrt(1 - ((row + 0.5 - y) / ry) ** 2); if (half > 0.3) on.fillRect(round(x - half), row, Math.max(1, round(2 * half)), 1); }
	}
	function over(on, how, share, run) { on.globalCompositeOperation = how; on.globalAlpha = share; run(); on.globalAlpha = 1; on.globalCompositeOperation = 'source-over'; }
	function tinted(image, color, share, how = 'source-atop') {
		const on = pen(image.width, image.height); on.drawImage(image, 0, 0);
		over(on, how, share, () => box(on, color, 0, 0, image.width, image.height)); over(on, 'destination-in', 1, () => on.drawImage(image, 0, 0));
		return on.canvas;
	}
	function outlined(image, color = 'k') {
		const on = pen(image.width, image.height), line = tinted(image, color, 1);
		[[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([x, y]) => on.drawImage(line, x, y)); on.drawImage(image, 0, 0);
		return on.canvas;
	}
	// A picture that swims: each column (or row) goes up and down with a wave that grows toward the tail.
	const bend = ({ beat, reach, slope = 0 }, part, long) => round(reach * part ** 1.5 * sin(2 * PI * (part * 0.9 - beat / 6)) + slope * (part - 0.5) * long) + ceil(reach + abs(slope) * long / 2);
	function swimming(image, how) {
		const { width, height } = image, { flip, rows } = how, long = rows ? height : width, room = 2 * ceil(how.reach + abs(how.slope || 0) * width / 2), on = pen(width + (rows ? room : 0), height + (rows ? 0 : room));
		if (flip) { on.translate(on.canvas.width, 0); on.scale(-1, 1); }
		for (let at = 0; at < long; at++) {
			const by = bend(how, at / long, long);
			if (rows) on.drawImage(image, 0, at, width, 1, by, at, width, 1); else on.drawImage(image, at, 0, 1, height, at, by, 1, height);
		}
		return on.canvas;
	}
	const put = (on, image, x, y) => on.drawImage(image, round(x - image.width / 2), round(y - image.height / 2));
	// ---------- The fish ----------
	// From its nose at u = 0 to its tail at 1, with v down. The little one and the giant have the same body.
	const girth = (u) => u > 0 && u < 0.82 ? 0.235 * Math.max(sin(PI * within(u / 0.8) ** 0.62) ** 0.7, u > 0.5 ? 0.22 : 0) : 0;
	function anatomy(u, v) {
		const r = girth(u), tail = (u - 0.74) / 0.26, crest = Math.min((u - 0.34) / 0.17, (0.68 - u) / 0.1);
		if (abs(v) < r) return v < r * (0.12 * sin(u * 21) - 0.3) ? 'back' : v > r * 0.5 ? 'belly' : 'side';
		if (tail > 0 && tail <= 1 && abs(v) < 0.05 + 0.19 * tail && abs(v) > (tail - 0.5) * 0.3) return 'tail';
		if (crest > 0 && v < 0 && v > -r - 0.15 * within(crest)) return 'crest';
		return u > 0.36 && u < 0.5 && v > 0 && v < r + 0.11 * within((u - 0.34) / 0.1) ? 'fin' : '';
	}
	// A large wet eye. It looks at a point given in parts of its radius. Its lid, from 0 to 1, is a skin of fish like all around it.
	const IRIS = ['i0', 'i1', 'i2', 'i3', 'i4', 'i5'];
	function eye(r, [left, down] = [0, 0], lid = 0, lean = 0) {
		const size = 2 * ceil(r + 1) + 1, mid = size / 2 - 0.5, layer = (rule) => paint(size, size, (px, py) => { const [x, y] = [(px - mid) / r, (py - mid) / r]; return rule(x, y, hypot(x, y), px, py); });
		const edge = (x) => 2.1 * lid - 1 + lean * x * (1 - lid) - 0.16 * (1 - x * x) * (lid > 0 && lid < 0.9), lash = Math.max(0.07, 1.6 / r);
		const ball = layer((x, y, d, px, py) => {
			if (d > 1 + 0.6 / r) return '';
			if (d > 1 - 0.7 / r) return 'k'; const [a, b] = [x - left, y - down], e = hypot(a, b);
			if (hypot(a - 0.24, b + 0.3) < 0.23 || hypot(a + 0.25, b - 0.3) < 0.085) return 'w';
			if (e < 0.47) return b > 0.16 && e > 0.38 ? 'i0' : 'k';
			if (e < 0.8) return e > 0.8 - 0.8 / r ? 'i0' : pick(IRIS, 0.42 + 0.75 * b - 0.12 * a - (e > 0.7 ? 0.22 : 0), px, py);
			if (r > 6 && d > 0.86 && y > 0.25 + 0.4 * grain(px, py)) return 'i5';
			return pick(['side', 'shade', 'w', 'w'], 0.5 + 0.6 * x + 0.3 * y + 0.1 * d - (lid && y < edge(x) + 0.16 ? 0.5 : 0), px, py);
		});
		if (!lid) return ball; const on = ball.getContext('2d');
		if (r < 10) {  // One fish has a lid of its own skin, and closed it is no more than a line.
			on.drawImage(layer((x, y, d, px, py) => lid > 0.9 ? d > 1 + 0.6 / r ? '' : abs(y - 0.42 + 0.5 * x * x) < 0.6 / r && abs(x) < 0.95 ? 'k' : y < -0.3 ? 'back' : pick(['side', 'w'], 0.9, px, py) : d <= 1 - 0.7 / r && y < edge(x) ? y > edge(x) - lash ? 'k' : 'back' : ''), 0, 0);
			return ball;
		}
		const skin = layer((x, y, d) => d <= 1 - 0.7 / r && y < edge(x) ? 'mass' : '').getContext('2d'), long = r > 20 ? 23 : 13;
		over(skin, 'source-atop', 1, () => { for (let at = 0; at < 80; at++) { const row = floor(at / 8), [x, y] = long > 20 ? [(at % 8 + row % 2 / 2) * 9.6, size - row * 10.5] : [(at % 8 + row % 2 / 2) * 7, row * 4]; put(skin, little(long, y < size * 0.2 ? 3 : x + size - y > size * 1.3 ? 1 : y > size * 0.7 ? 3 : 2, 0, +(x < mid), long > 20 ? -5 : 0), x, y); } });
		on.drawImage(skin.canvas, 0, 0);
		// Closed, it smiles.
		on.drawImage(layer((x, y, d) => d < 1 && (lid > 0.9 ? abs(x) < 0.8 && abs(y - 0.5 + 0.42 * x * x) < lash : y < edge(x) && y > edge(x) - lash) ? 'k' : ''), 0, 0);
		return ball;
	}
	// The tints a fish can have, and for each length the pixels of its eye. A 23 is one of the face.
	const LOOKS = [['w', 0], ['back', 0.22], ['back', 0.52], ['i1', 0.6], ['hush', 0.78], ['psychic', 0.4], ['i5', 0.3], ['water+ice!.7+black*.12', 0.9, 'multiply'], ['water+ice!.4+white*.2', 0.9, 'multiply']];
	const EYES = { 13: ['', 'kw', 'kk'], 18: ['.kk', 'kkwk', 'kkkk', '.ii'], 23: ['kkw', 'kkk', 'kkk'], 24: ['.kkk', 'kkwwk', 'kkwwk', 'kiiik', '.kkk'], 38: ['..kkk', '.kkkkk', 'kkkwwkk', 'kkkwwkk', 'kikkkik', '.kiiik', '..kkk'] };
	// One little fish, drawn at any length. The large ones have an outline and more of everything.
	const FRY = '...dddd...../.ddlllbdd..d/dbbbbbbbbddb/dwwwbbbbbbd./dwwwwwwwbddb/.dwwwwwd...d/..duuud.....'.split('/');
	const fry = (long) => kept(`fry ${long}`, () => {
		if (long === 13) return paint(13, 9, (x, y) => ({ d: 'deep', b: 'back', l: 'lit', w: 'w', u: 'under' })[FRY[y - 1]?.[x]]);
		const high = 2 * ceil(long * 0.4) + 1, mid = high >> 1, at = (x, y) => anatomy((x - 0.5) / long, (y - mid) / long);
		const on = paint(long + 2, high, (x, y) => {
			const zone = at(x, y);
			if (!zone) return ''; const [up, low] = [!at(x, y - 1), !at(x, y + 1)], [u, v] = [(x - 0.5) / long, (y - mid) / long];
			if (long > 16 && (up || !at(x - 1, y) || !at(x + 1, y))) return 'k';
			if (low) return long > 16 ? 'k' : 'under';
			if (zone === 'tail' || zone === 'fin' || zone === 'crest') return zone === 'crest' ? pick(['deep', 'back', 'lit'], 0.5 + 2 * (u - 0.5) - 3 * (v + 0.25), x, y) : (x + y) % 3 && long > 30 ? 'side' : 'fin';
			if (long > 30 && hypot((u - 0.34) / 0.045, (v - 0.075) / 0.028) < 1) return 'cheek';
			if (long > 60 && u > 0.36 && abs(hypot((u - 0.2) / 0.22, v / 0.2) - 1) < 1 / long + 0.012) return zone === 'back' ? 'deep' : 'under';  // The edge of its gill
			if (zone === 'back') return pick(['deep', 'back', 'lit'], 0.55 - 3.4 * (v + girth(u) * 0.55), x, y);
			return zone === 'belly' ? pick(['under', 'side', 'w'], 1.5 - 5 * v, x, y) : pick(['side', 'w'], 0.8 - 2 * v, x, y);
		}).getContext('2d');
		if (long > 30) for (let x = 0; x < long * 0.07; x++) box(on, 'k', 2 + x, mid + long * 0.075 + x * 0.3, 1, long > 60 ? 2 : 1);
		return on.canvas;
	});
	// Its nose goes up or down by steps of 18 degrees. From the third step on it is the steeper picture on its side.
	// The eye comes last, on its own pixels, and always with the light in the upper right.
	const aim = (dx, dy) => within(round(Math.atan2(-dy, abs(dx)) / PI * 10), -5, 5);
	function little(long, look, beat, right, pitch) {
		return kept(long * 1e4 + look * 1000 + beat * 100 + right * 50 + pitch + 10, () => {
			const turn = abs(pitch) > 2 ? Math.sign(pitch) : 0, how = { beat, reach: long * 0.055, slope: (pitch - 5 * turn) * 0.36, flip: right }, body = tinted(fry(long), ...LOOKS[look]), swum = swimming(body, how), { width, height } = swum;
			const dots = EYES[long === 30 ? 24 : long], broad = dots ? Math.max(...dots.map((row) => row.length)) : 0, tall = dots?.length, left = dots ? round(long * 0.13) + (broad - 1) / 2 : long * 0.2 + 1;
			let x = right ? width - 1 - left : left, y = (body.height >> 1) + bend(how, left / width, width) + (dots ? (tall - 1) / 2 - (tall >> 1) : -long * 0.03);
			const on = pen(turn ? height : width, turn ? width : height), clockwise = turn > 0 === !right;
			if (turn) { on.setTransform(0, clockwise ? 1 : -1, clockwise ? -1 : 1, 0, clockwise ? height : 0, clockwise ? 0 : width); [x, y] = clockwise ? [height - 1 - y, x] : [y, width - 1 - x]; }
			on.drawImage(swum, 0, 0); on.setTransform(1, 0, 0, 1, 0, 0);
			if (dots) dots.forEach((row, down) => [...row].forEach((color, at) => color !== '.' && box(on, { i: 'i4' }[color] || color, x - (broad - 1) / 2 + at, y - (tall - 1) / 2 + down)));
			else put(on, eye(long * 0.098), x + 0.5, y + 0.5);
			return Object.assign(on.canvas, { eye: [x, y] });
		});
	}
	// One dark shape behind all who are close together, a little larger than they are. Each adds to it as soon as three others are beside it.
	function mass(on) {
		const { wide, high } = page, CELL = 4, cols = ceil(wide / CELL) + 2, rows = ceil(high / CELL) + 2, sum = new Float32Array(cols * rows), bins = new Map(), key = (x, y) => (x >> 5) * 1000 + (y >> 5), sheet = made.sheet ||= on.createImageData(wide, high), dots = made.dots ||= new Uint32Array(sheet.data.buffer), [inner, brim] = [ink('mass'), ink('brim')];
		const list = scene.fish.filter((one) => one.packed && one.long < 31 && one.x > -30 && one.x < wide + 30);
		list.forEach((one) => { const at = key(one.x, one.y); if (bins.has(at)) bins.get(at).push(one); else bins.set(at, [one]); });
		list.forEach((one) => {
			let near = -1;
			for (let at = 0; at < 9 && near < 3; at++) for (const other of bins.get(key(one.x + (at % 3 - 1) * 32, one.y + (floor(at / 3) - 1) * 32)) || []) if (hypot(other.x - one.x, other.y - one.y) < one.long * 0.95) near++;
			one.bond = within((one.bond || 0) + (near >= 3 ? 0.2 : -0.2));
			const r = one.long > 20 ? 17 : one.long * 0.88, [cx, cy, reach] = [one.x / CELL + 0.5, one.y / CELL + 0.5, r / CELL];
			if (one.bond) for (let y = Math.max(0, ceil(cy - reach)); y <= cy + reach && y < rows; y++) for (let x = Math.max(0, ceil(cx - reach)); x <= cx + reach && x < cols; x++) { const far = ((x - cx) ** 2 + (y - cy) ** 2) / reach ** 2; if (far < 1) sum[x + y * cols] += one.bond * (1 - far) ** 2; }
		});
		dots.fill(0);
		for (let row = 0; row < rows - 1; row++) for (let col = 0; col < cols - 1; col++) {
			const at = col + row * cols, [a, b, c, d] = [sum[at], sum[at + 1], sum[at + cols], sum[at + cols + 1]]; if (Math.max(a, b, c, d) < EDGE) continue;
			for (let y = 0; y < CELL; y++) for (let x = 0; x < CELL; x++) {
				const px = col * CELL + x - 2, py = row * CELL + y - 2, u = (x + 0.5) / CELL, v = (y + 0.5) / CELL, value = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
				if (value > EDGE && px >= 0 && py >= 0 && px < wide && py < high) dots[px + py * wide] = value > EDGE + 0.14 ? inner : brim;
			}
		}
		made.shape ||= pen(wide, high); made.shape.putImageData(sheet, 0, 0); on.drawImage(made.shape.canvas, 0, 0);
	}
	const EDGE = 0.26;
	// ---------- The place ----------
	function stones(x, y, size, seed = 0) {  // Rock, or a cluster: how far to the next crack, and which way this side faces
		let [near, next, lean] = [9, 9, 0]; const [left, top] = [floor(x / size), floor(y / size)];
		for (let at = 0; at < 9; at++) {
			const [a, b] = [left + at % 3 - 1, top + floor(at / 3) - 1], key = a * 57 + b * 113 + seed, dx = x / size - a - chance(key), dy = y / size - b - chance(key + 0.5), d = hypot(dx, dy);
			if (d < near) [next, near, lean] = [near, d, dx * 0.7 - dy]; else if (d < next) next = d;
		}
		return { crack: next - near, lean };
	}
	const water = (bright) => paint(page.wide, page.high, (x, y) => {
		const glow = Math.exp(-(((x - page.x) / (page.wide * 0.4)) ** 2) - ((y - page.y + 8) / (page.high * 0.23)) ** 2);
		const value = 0.51 + (page.folded ? 0.22 : 0.37) * y / page.high - glow * 0.76 - 0.5 * Math.exp(-y / 3.5) + 0.025 * sin(x / 23 + y / 9);
		return pick(page.tones[bright], value, x, y);
	});
	// The water in front of all that is not the subject: thin where the shoal is, dense at the edges. At night it leaves only a little light around the bed.
	const haze = (night) => paint(page.wide, page.high, () => 'dusk', (x, y) => {
		const { wide, high, bed, folded } = page, share = night ? mix(0.55, 0.9, hypot((x - bed.x) / (wide * (folded ? 0.2 : 0.42)), (y - bed.y - 20) / (high * (folded ? 0.1 : 0.32))) - 0.3) : mix(0.22, 0.72, hypot((x - page.x) / (wide * 0.5), (y - page.y) / (high * 0.62)) - 0.45);
		return floor(share * 12 + grain(x, y)) / 12;
	});
	// Light that falls from the upper right. It thins out toward the sand.
	const shaft = (wide) => kept(`shaft ${wide}`, () => {
		const long = round(page.high * 0.84), lean = round(long * 0.46), width = lean + wide * 2;
		return paint(width, long, (x, y) => {
			const across = (x - lean * (1 - y / long)) / (wide * (1 + 0.7 * y / long)), share = 1.6 - 1.6 * y / long;
			return across > 0 && across < 1 && grain(x, y) < share * (across < 0.12 || across > 0.86 ? 0.5 : 1) ? 'ray' : '';
		}, (_, y) => mix(0.33, 1, (y - page.talk.y - page.talk.h) / (page.top - page.talk.y - page.talk.h) * 0.8));  // Faint behind the words
	});
	function reef(row) {
		const { wide, high } = page, base = high * (row ? 0.86 : 0.79), hills = Array.from({ length: wide }, (_, x) => base - 9 * sin(x / 31 + row * 2) - 6 * sin(x / 13 + row) - 3 * sin(x / 5.3) - 2 * stones(x, row * 9, 7).crack);
		return paint(wide, high, (x, y) => {
			const up = hills[x]; if (y < up - 15) return ''; const twig = y < up && stones(x, y / 6, 5, row * 7);
			if (y < up && (y < up - 15 * chance(floor(x / 19) + row) || twig.crack < 0.35 || twig.lean > 0.2)) return '';
			return page.tones.far[row][y < up + 1.5 || stones(x, y, 13, row).lean > 0.3 + 0.5 * grain(x, y) + (y - up) / 40 ? 1 : 0];
		});
	}
	function kelp(beat) {
		return kept(`kelp ${beat}`, () => {
			const { column, high, kelp: top, folded } = page, on = pen(column + 16, high);
			const stalks = folded ? [[3, 0.2]] : [[0.3, 0.55], [0.78, 0.7], [0.12, 0.3], [0.48, 0], [0.92, 0.45]].map(([x, low]) => [x * column, low]);
			stalks.forEach(([x, low], at) => {
				const front = folded || at > 1, dark = front ? 1 : 0, tall = (high - top) * (1 - low * 0.5), way = (up) => x + sin(up / 34 + at * 1.9) * 3 + sin(beat * PI / 4 + up / 40 + at) * 5 * (up / tall) ** 1.4;
				for (let up = 0; up < tall; up++) { box(on, `g${dark}`, way(up) - 1, high - up, 3); box(on, `g${dark + 1}`, way(up) + 1, high - up); }
				for (let up = 6 + at * 2 % 7, leaf = 0; up < tall + 2; up += 8, leaf++) {
					const side = leaf % 2 ? 1 : -1, long = (folded ? 6 : 15) * Math.min(1, 0.35 + (tall - up) / 40);
					for (let out = 0; out < long; out++) {
						const part = out / long, thick = 1 + 4.2 * sin(PI * part ** 0.75), px = way(up) + side * (out + 1), py = high - up - 6 * sin(part * 2.2) + 3 * part * part + 1.6 * sin(beat * PI / 4 - part * 3 + leaf + at);
						box(on, `g${dark}`, px, py - thick / 2, 1, thick + 1); box(on, `g${dark + 1}`, px, py - thick / 2, 1, thick * (side > 0 ? 0.75 : 0.5)); if (side > 0 || part < 0.4) box(on, `g${dark + 2}`, px, py - thick / 2);
					}
					disc(on, `g${dark + 1}`, way(up) + side * 2, high - up, 1.6); box(on, `g${dark + 2}`, way(up) + side * 2, high - up - 2);
				}
			});
			return on.canvas;
		});
	}
	const ROCK = ['r0', 'r1', 'r2', 'r3', 'r4'];
	function gate() {
		const { w, h } = page.arch, rough = (x, y) => 3.4 * sin(x / 7.3 + y / 11) + 2.2 * sin(x / 3.9 - y / 4.7) + 1.4 * stones(x, y, 11).crack * 4;
		const inside = (x, y) => {
			const by = rough(x, y), hull = hypot((x - w * 0.56) / (w * 0.56 + by), (y - h * 1.1) / (h * 1.06 + by)) < 1, hole = hypot((x - w * 0.42) / (w * 0.235 - by * 0.5), (y - h * 0.98) / (h * 0.62 - by * 0.6)) < 1;
			return hull && !hole;
		};
		return outlined(paint(w, h, (x, y) => {
			if (!inside(x, y)) return '';
			const { crack, lean } = stones(x + 40, y * 1.25, 17), top = !inside(x, y - 3) || !inside(x + 1, y - 2), roof = !inside(x, y + 7) || !inside(x, y + 3);
			if (top && !(x > w * 0.2 && x < w * 0.64 && y > h * 0.7)) return stones(x, y, 5).crack > 0.3 ? 'g3' : 'g2';
			if (crack < 0.09) return 'r0';
			return pick(ROCK, 0.36 + lean * 0.62 + 0.3 * (x / w - 0.5) - 0.34 * (y / h - 0.4) - (roof ? 0.35 : 0) + (chance(x * 7 + y * 31) > 0.9 ? 0.16 : 0), x, y);
		}));
	}
	// A coral that branches: limbs of discs, first the shade, then the color, then the light on the right.
	function twigs(w, h, tones, { split = 4, lean = 0.5, thick = 3, seed = 1, start = [[0.5, -PI / 2]], bare }) {
		const on = pen(w, h), limbs = [];
		const grow = (x, y, angle, long, fat, left, key) => {
			for (let at = 0; at < long; at++) { x += cos(angle); y += sin(angle); angle += (chance(key + at) - 0.5) * 0.24 - 0.02 * (angle + PI / 2); limbs.push([x, y, fat - at / long * 0.4, left === 0 && at > long - 3]); }
			if (left) [-1, 1].forEach((side) => grow(x, y, angle + side * lean * (0.7 + 0.6 * chance(key + side)), long * (0.7 + 0.25 * chance(key + side * 3)), fat * 0.8, left - 1, key * 2 + side));
		};
		start.forEach(([x, angle], at) => grow(w * x, h, angle, h / (split + 0.4), thick, split - 1, seed + at * 5));
		limbs.forEach(([x, y, r]) => disc(on, tones[0], x - 0.6, y + 0.5, r + 0.4)); limbs.forEach(([x, y, r]) => disc(on, tones[1], x, y, r));
		limbs.forEach(([x, y, r]) => disc(on, tones[2], x + 0.7, y - 0.3, r * 0.6)); limbs.forEach(([x, y, r, tip]) => tip && disc(on, tones[3], x, y, r * 0.8));
		return bare ? on.canvas : outlined(on.canvas);
	}
	const dome = (w, h, tones, seed) => outlined(paint(w + 2, h + 2, (px, py) => {  // Brain coral
		const [x, y] = [(px - w / 2 - 0.5) / (w / 2), (h - py) / (h - 1)], d = hypot(x, y);
		if (d > 1 || y < 0) return '';
		return sin(px * 0.95 + 2.6 * sin(py * 0.62 + seed) + seed) > 0.35 ? tones[0] : pick(tones, 0.42 + 0.5 * x + 0.5 * y - 0.3 * d * d, px, py);
	}));
	const plates = (w, h, tones) => outlined(paint(w + 2, h + 2, (x, y) => {  // Table coral
		for (const [part, up, wide] of [[0.5, 0.12, 0.5], [0.24, 0.42, 0.25], [0.8, 0.5, 0.21]]) {
			const dx = (x - w * part) / (w * wide), dy = y - h * up - 3 * dx * dx + 2;
			if (abs(dx) < 1 && dy > 0 && dy < 7 * sqrt(1 - dx * dx) + 1) return dy < 2 ? tones[3] : dy < 3.5 ? tones[2 - (x % 3 === 0)] : tones[(x * 3 + y) % 5 ? 1 : 0];
		}
		const foot = abs(x - w * 0.5 + (y - h * 0.4) * 0.08) < w * (0.07 + 0.08 * ((y / h - 0.5) * 2) ** 2), arm = [[0.24, 1], [0.8, -1]].some(([part, side]) => y > h * 0.5 && abs(x - w * part - side * (y - h * 0.5) * 0.9) < 2.6 && (x - w * 0.5) * side < 0);
		return y > h * 0.2 && (foot || arm) ? tones[x > w * 0.5 ? 1 : 0] : '';
	}));
	const pipes = (w, h, tones, list) => outlined(paint(w + 2, h + 2, (x, y) => {  // Tube sponge
		for (const [part, tall, r] of list) {
			const top = h * (1 - tall), bend = 2 * sin((y - top) / 13 + part * 9), dx = (x - w * part - bend) / r, dy = (y - top) / (r * 0.55);
			if (hypot(dx, dy) < 1) return hypot(dx, dy) < 0.62 ? 'k' : tones[3];
			if (abs(dx) < 1 - 0.08 * sin(y * 0.8) && y > top) return pick(tones, 0.4 + 0.45 * dx - 0.1 * (y - top) / h + (sin(y * 0.8) > 0.6 ? 0.15 : 0), x, y);
		}
		return '';
	}));
	const near = (left) => {  // The dark shapes in the corners of the picture
		if (left) return twigs(84, 84, ['near', 'near', 'nearer', 'nearer'], { split: 6, lean: 0.5, thick: 1.8, seed: 8, start: [[0.02, -1.25], [0.2, -1.2]], bare: true });
		return pipes(60, 46, ['near', 'near', 'near', 'nearer'], [[0.8, 0.96, 11], [0.44, 0.62, 9], [0.14, 0.4, 6]]);
	};
	const dune = (x) => 2.4 * sin(x / 37 + 1) + 1.4 * sin(x / 15);
	// What stands on the sand: where, and what
	function garden() {
		const { fairy, fire, poison, ice } = CORAL, small = page.wide < 500 ? 0.75 : 1, px = (value) => round(value * small);
		if (page.folded) return [];  // Words are there
		return [
			[0.262, () => twigs(px(44), px(50), fairy, { split: 4, lean: 0.55, thick: 3.1 * small, seed: 2, start: [[0.42, -1.9], [0.58, -1.2]] })],
			[0.226, () => pipes(px(34), px(34), poison, [[0.22, 0.62, 4 * small], [0.52, 0.96, 5 * small], [0.8, 0.5, 4 * small]])], [0.335, () => dome(px(34), px(19), ice, 1)],
			[0.645, () => twigs(px(30), px(25), fire, { split: 3, thick: 2.2 * small, seed: 9, start: [[0.3, -2], [0.6, -1.3]] })], [0.722, () => plates(px(64), px(38), poison)],
		].filter((_, at) => !page.tight || at !== 3);
	}
	function ground() {
		const { wide, high, floor: sand } = page;
		return paint(wide, high, (x, y) => {
			const deep = y - sand - dune(x);
			if (deep < 0) return ''; const ripple = sin(y * 1.9 + 1.7 * sin(x / 19 + y / 6)), lamp = Math.exp(-(((x - page.x) / (wide * 0.3)) ** 2));
			return chance(x * 3.1 + y * 77) > 0.992 ? 's0' : pick(['s0', 's1', 's2', 's3'], 0.16 + 0.5 * lamp + 0.2 * ripple + (deep < 1.5 ? 0.3 : 0) - 0.012 * deep, x, y);
		});
	}
	// ---------- How they stand ----------
	// Places like the seeds of a sunflower: as close as fish can be, and never in rows.
	function seeds(apart, most, keep) {
		const list = [];
		for (let at = 0; at < most; at++) {
			const r = apart * sqrt(at + 0.5), angle = at * 2.399963, x = r * cos(angle) * 1.36 + (chance(at) - 0.5) * apart * 0.7, y = r * sin(angle) * 0.73 + (chance(at + 0.3) - 0.5) * apart * 0.4, place = keep(x, y);
			if (place) list.push(place);
		}
		return list;
	}
	const turned = (list, size) => list.map((place, at) => ({ place, ring: floor(at / size), angle: Math.atan2(place.y, place.x) })).sort((a, b) => a.ring - b.ring || a.angle - b.angle).map(({ place }) => place);
	function muster() {
		const { big, face, wide, high } = page, { x: cx, y: cy, rx, eyes, r } = face, { mouth } = face;
		made.side = turned(seeds(4.2, 2600, (x, y) => {
			for (let s = 0.12; s < 1.62; s += 0.03) { const zone = anatomy(x / s / big + 0.46, y / s / big); if (zone && zone !== 'fin') return { x, y, s }; }
		}).sort((a, b) => a.s - b.s), 24);
		made.full = made.side.findIndex(({ s }) => s > 1); made.ball = turned(seeds(4.4, made.full, (x, y) => ({ x, y })), 24);
		// The face: rows of noses that all point at the mouth. Light falls on its forehead, the eyes are in the middle tone, and the sides and the chin are dark.
		const { up, low } = face, small = within(rx / 276, 0.75), rim = [], list = made.front = [];
		const seat = (x, y, dx, dy, look, more) => { const [nx, ny] = [(x - cx) / rx, (y - cy) / (y < cy ? up : low)]; list.push({ x, y, look, d: hypot(nx, ny), right: abs(dx) > 0.12 * abs(dy) ? dx > 0 : x < cx, pitch: aim(dx, dy), out: [-dx / hypot(dx, dy), -dy / hypot(dx, dy)], long: 23, ...more }); };
		// Two fins and a crest: rays of fish. They swing around their root, the tips a little later.
		const fan = (x, y, base, open, many, tall, swing, layer, hinge) => { for (let ray = 0; ray < many; ray++) for (let at = 0; at < tall - (abs(ray - (many - 1) / 2) > many / 3); at++) {
			const off = ray - (many - 1) / 2, far = (5 + at * 13) * small, angle = base + off * open, root = [x + (layer > -8 ? off * 13 * small : 0), y + (layer > -8 ? off * off * 1.2 : 0)];
			seat(root[0] + far * cos(angle), root[1] + far * sin(angle), -cos(angle), -sin(angle), at === tall - 1 ? 0 : ray % 2 ? 2 : 3, { fan: { root, far, angle, swing }, layer, hinge, lip: 70 + far });
		} };
		fan(cx + rx * 0.82, cy + low * 0.5, 0.52, 0.26, 6, 5, 0.2, -9, [face.wide * 0.9, 24]); fan(cx - rx * 0.82, cy + low * 0.5, PI - 0.52, 0.26, 6, 5, -0.2, -9, [-face.wide * 0.9, 24]); fan(cx, cy - up + 8, -PI / 2, 0.15, 7, 3, 0.07, -5, [0, face.lips(0)[0]]);
		// The right half of the edge of the mouth, with the way out of it. The left half mirrors it.
		for (let x = 0; x <= face.wide; x += 2) rim.push([x, face.lips(x)[0]]);
		for (let at = 0; at <= 300; at++) { const x = face.wide * (1 - (at / 300) ** 2.2); rim.push([x, face.lips(x)[1]]); }
		const edge = rim.flatMap(([x, y], at) => {
			const [a, b] = [rim[Math.max(0, at - 1)], rim[Math.min(rim.length - 1, at + 1)]], long = hypot(b[0] - a[0], b[1] - a[1]) || 1, way = Math.atan2(a[0] - b[0], b[1] - a[1]);
			if (rim[at + 1]?.[0] !== x) return [{ x, y, way }];
			return Array.from({ length: 60 }, (_, part) => ({ x, y, way: -PI / 2 + part / 60 * PI / 2 }));  // Its corner
		});
		const along = (far, apart, first, run) => {
			const line = edge.map(({ x, y, way }) => [x + far * cos(way), y + far * sin(way), cos(way), sin(way)]), step = line.map(([x, y], at) => at ? hypot(x - line[at - 1][0], y - line[at - 1][1]) : 0), all = step.reduce((sum, one) => sum + one, 0), each = all / round(all / apart);
			let gone = each * (1 - first) + 0.01;
			line.forEach(([x, y, ox, oy], at) => { gone += step[at]; if (gone >= each) { gone -= each; run(cx + x, cy + y, ox, oy, [x - far * ox, y - far * oy]); if (x > 3) run(cx - x, cy + y, -ox, oy, [far * ox - x, y - far * oy]); } });
		};
		for (let row = 0; row < 22; row++) along(27 + row * 10.5, 9.6, row % 2 / 2, (ex, ey, ox, oy, hinge) => {
			// The rows above bulge like the forehead, and none stands quite straight.
			const px = ex + chance(ex + ey * 3) * 2 - 1, py = ey + chance(ex * 5 + ey) * 2 - 1 - (ey < mouth.y - 20 ? row * 1.7 * (1 - 5 * ((ex - cx) / rx) ** 2) : 0);
			const nx = (px - cx) / rx, ny = (py - cy) / (py < cy ? up : low), k = py < cy ? 1.8 : 2, d = (abs(nx) ** k + abs(ny) ** k) ** (1 / k), out = eyes.map((ex) => [(px - ex) * (ex > cx ? 1 : -1) / r, (py - face.eye) / r]), ring = Math.min(...out.map(([a, b]) => hypot(a, b)));
			if (d > 1 && ring > 1.3 || px < -14 || px > wide + 14 || py > high + 9 || ring < 1.02) return;
			const loose = chance(px * 3 + py) - 0.5, lit = 1 - hypot((nx - 0.06) / 0.4, (ny + 0.9) / 0.5) + 0.16 * loose, dark = Math.max(abs(nx) - 0.8, ny - 0.36 - 0.12 * nx * nx) + 0.06 * loose;
			let look = lit > 0.4 ? 6 : lit > 0.14 ? 0 : lit > -0.08 ? 1 : dark > 0.2 ? 7 : dark > 0.08 ? 8 : dark > 0 ? 3 : 2;
			if (out.some(([a, b]) => hypot((a - 1.72) / 0.8, (b - 0.6) / 0.4) < 1)) look = 5;
			seat(px, py, -ox - 0.3 * (px - cx) / rx, -oy, look, { layer: 0, hinge, lip: 27 + row * 10.5, out: [ox, oy] });
		});
		// The lips are larger fish that lie along the edge, from the middle to its corners.
		along(10, 19, 0.5, (x, y, ox, oy, hinge) => { if (x > -16 && x < wide + 16) seat(x, y, abs(oy) * Math.sign(x - cx), y < cy - 12 ? ox * Math.sign(x - cx) * 0.9 : -abs(ox), y < cy ? 1 : 0, { long: 30, layer: 5, hinge, lip: 10, out: [ox, oy] }); });
	}
	// Inside the mouth: some light around the box, a tongue, and shadow under the lips. The last two pictures are without the light.
	const GAPE = [0, 0.25, 0.6, 1, 0.8, 0.4], opened = (share) => [mix(0.84, 1, share), mix(0.5, 1, share)];
	function throat(stage) {
		const { mouth, wide, lips } = page.face, [w, h] = [2 * ceil(wide) + 4, mouth.h + 90], [sx, sy] = opened(GAPE[stage + 1]), tones = [['k', 'i0', 'i0', 'i1', 'i2', 'i3', 'i4'], ['k', 'k', 'i0', 'i0', 'i1', 'i2'], ['k', 'k', 'k', 'i0']][Math.max(0, stage - 2)], pink = CORAL.psychic;
		return paint(w, h, (px, py) => {
			const [x, y] = [(px - w / 2) / sx, (py - h / 2) / sy], [above, below] = lips(Math.min(abs(x), wide)), deep = Math.min(y - above, below - y, (wide - abs(x)) * 1.3), box = hypot(Math.max(0, abs(x) - mouth.w / 2), Math.max(0, abs(y) - mouth.h / 2));
			if (abs(x) > wide || deep < -1) return '';
			if (deep < 2) return 'k';
			const side = x / wide / 0.4, bump = (y - mouth.h / 2 - 8 - 12 * side ** 4) / 18;  // The tongue, with a furrow
			if (bump > 0 && abs(side) < 1) return pick(stage > 2 ? pink.slice(0, 2) : pink, 0.78 - 0.6 * bump + 0.2 * side - (abs(x) < 3 - 2 * bump ? 0.3 : 0), px, py);
			return pick(tones, 0.94 - box / 22 - 0.35 / Math.max(1, deep / 3) - 0.24 * within(0.5 - y / 30), px, py);
		});
	}
	function measure() {
		const [wide, high] = [innerWidth, innerHeight].map((long) => Math.max(160, ceil(long / 2))), folded = innerWidth <= 760, light = root.dataset.theme === 'light';
		const [talk, group, bar, nav] = ['#update-dialogue', '.group', '.sidebar', '.px-nav'].map((selector) => {
			const element = [...document.querySelectorAll(selector)].filter((one) => one.getClientRects().length).pop();
			if (!element) return { x: 0, y: 0, w: 0, h: 0 };
			const { left, top, width, height } = element.getBoundingClientRect(), [dx, dy] = element.closest('.main-content') ? moved : [0, 0];
			return { x: round((left - dx) / 2), y: round((top - dy) / 2), w: round(width / 2), h: round(height / 2) };
		});
		const hidden = document.body.classList.contains('ankimon-sprites-hidden'), key = JSON.stringify([wide, high, light, hidden, talk, group.y + group.h]);
		if (made?.key === key && (made.front || scene?.still)) return false;
		const top = folded ? high - 66 : round(within(group.y + group.h + 1, high * 0.6, high - 72)), sand = high - (folded ? 7 : 13), w = folded ? 0 : round(Math.min(140, wide * 0.24, (high - top - 2) / 0.79));
		const arch = { x: wide - w, y: high - round(w * 0.79), w, h: round(w * 0.79) }, big = round(Math.min(246, (sand - top + 14) * 2.15)), column = folded ? 7 : bar.w;
		// The mouth is the dialogue box, which moves to the middle of the window and a little down. lips(x) tells how high and how low it is open there: it smiles.
		const r = Math.max(8, Math.min(33, round(talk.w * 0.105), round(talk.y / 2 - 16))), gone = folded ? { x: 0, y: 0 } : { x: round(wide / 2 - talk.x - talk.w / 2), y: round(high * 0.055) }, mouth = { ...talk, x: talk.x + gone.x, y: talk.y + gone.y }, cx = mouth.x + talk.w / 2, cy = mouth.y + talk.h / 2, eye = mouth.y - r - 30, reach = Math.min(talk.w * 0.245, wide / 2 - r - 14), corner = talk.w / 2 + 18;
		const lips = (x) => { const part = x / corner, end = -talk.h / 2 - 6; return [end - 9 * (1 - part * part), end + (talk.h + (folded ? 21 : 33)) * (1 - part ** 5) ** 0.2]; };
		const face = { x: cx, y: cy, mouth, gone, lips, wide: corner, eye, r, eyes: [cx - reach, cx + reach], rx: folded ? 150 : corner + 41, up: cy - eye + r + (folded ? 22 : 2), low: folded ? high - cy + 50 : high - cy - 32 };
		const list = (make) => Array.from({ length: 10 }, (_, at) => make(at / 9));
		page = {
			wide, high, folded, hidden, talk, bar, column, free: [group.x + 64, group.x + group.w - 95], rows: document.querySelector('.group:not(.hidden, [hidden])'), top, big, face, arch, light, floor: sand, x: folded ? wide / 2 : round(Math.max((column + arch.x) / 2, group.x + 61 + big * 0.46)), tight: sand - top < 80, y: round(sand - big * 0.235), kelp: folded ? round(high * 0.42) : nav.y + nav.h + 8,
			tones: light ? { 0: list((at) => `white+ice*${mix(0.2, 0.58, at)}+water*${mix(0, 0.25, at)}`), 1: list((at) => `white+ice*${mix(0.1, 0.7, at)}+water*${mix(0, 0.3, at)}`), far: [['ice+water*.4+white*.45', 'ice+water*.25+white*.6'], ['ice+water*.5+white*.28', 'ice+water*.4+white*.45']] }
				: { 0: list((at) => `${SEA}+ice*${mix(0.3, 0, at * 2.6)}+bg-darker*${mix(0.12, 0.88, at)}`), 1: list((at) => `${SEA}+ice*${mix(0.55, 0.06, at)}+bg-darker*${mix(0, 0.3, at)}`), far: [[`${SEA}+bg-darker*.5`, `${SEA}+bg-darker*.38`], [`${SEA}+bg-darker*.66`, `${SEA}+bg-darker*.5`]] },
		};
		page.bed = { x: page.x - (page.tight && !folded ? 20 : 0), y: mix(top, sand, page.tight ? 0.5 : 0.36), long: folded ? 38 : page.tight ? 50 : 65 };
		[colors, inks, art] = [{}, {}, new Map()]; made = { key };
		if (!scene?.still) { muster(); Object.assign(made, { bright: water(1), mouths: [0, 1, 2, 3, 4].map(throat) }); }
		Object.assign(made, { calm: water(0), haze: haze(false), dark: haze(true), reefs: [reef(0), reef(1)], corals: garden().map(([part, make]) => [part, make()]), sand: ground(), gate: w && gate(), corners: folded ? [] : [near(true), near(false)] });
		if (scene?.order) regroup();
		return true;
	}
	// ---------- The others ----------
	// Who lives here: number, where, how high up the kelp or (below 0) the arch, and from which percent
	const HOMES = [[222, 0.29, 0, 15], [120, 0.89, -0.89, 18], [116, 0.045, 0.47, 24], [116, 0.165, 0.33, 28]];
	// How their eyes close: which part of the picture covers which other
	const SHUT = { 116: [[45, 43, 46, 39, 6, 7], [40, 43, 40, 39, 2, 3], [46, 41, 47, 44, 4, 1], [46, 41, 46, 43, 1, 1], [46, 41, 51, 43, 1, 1]], 222: [[35, 51, 34, 50, 1, 2], [34, 52, 33, 52, 2, 1], [40, 51, 39, 51, 1, 1]] };
	const photos = {};
	// Without its picture every kind is a plain fish of its own color and shape.
	const plain = (kind) => kept(`plain ${kind}`, () => {
		const long = 26 + kind % 5 * 7, fat = 1 + kind % 3 * 0.35, high = round(long * 0.8 * fat) | 1, tones = Object.values(CORAL)[kind % 5], at = (x, y) => anatomy((x - 0.5) / long, (y - high / 2 + 0.5) / long / fat);
		const image = outlined(paint(long + 2, high, (x, y) => ({ back: tones[1], side: kind % 2 && x % 9 < 4 ? tones[1] : tones[2], belly: tones[3], '': '' })[at(x, y)] ?? tones[(x + y) % 2]));
		box(image.getContext('2d'), 'w', long * 0.2, high / 2 - 2, 3, 3); box(image.getContext('2d'), 'k', long * 0.2, high / 2 - 2, 2, 2);
		return image;
	});
	function body(kind) {
		if (page.hidden) return plain(kind);
		const photo = photos[kind] ||= Object.assign(new Image(), { src: `${FOLDER}${kind}.png`, onload: () => { if (scene && !timer) draw(); } });  // A still picture waits for it
		return photo.complete ? photo.naturalWidth ? photo : plain(kind) : null;
	}
	const asleep = (kind) => kept(`asleep ${kind}`, () => { const photo = body(kind), on = pen(photo.width, photo.height); on.drawImage(photo, 0, 0); (SHUT[kind] || []).forEach(([x, y, ...to]) => on.drawImage(photo, x, y, 1, 1, ...to)); return on.canvas; });
	// Farther away there is more water in front of it.
	function animal(kind, beat, right, depth, { slope = 0, rows = false, tired = false } = {}) {
		const image = body(kind);
		return image && kept(`${kind} ${beat} ${right} ${depth} ${slope} ${tired} ${image.width}`, () => swimming(tinted(tired ? asleep(kind) : image, 'sea', [0.91, 0.46, 0.14][depth]), { beat, reach: rows ? 1.6 : 2.6, flip: right, slope, rows }));
	}
	function drawHomes() {
		HOMES.forEach(([kind, part, up, from], at) => {
			const since = scene.homes[at] ??= scene.percent >= from ? scene.time - (scene.settled ? 9 : 0) : undefined, y = up ? page.high - (up > 0 ? up * (page.high - page.kelp) : -up * page.arch.h) : page.floor + dune(part * page.wide) - 14;
			if (since === undefined || page.folded || up < 0 && y < page.top + 16 || !body(kind)?.naturalWidth) return;
			put(sea, animal(kind, floor(scene.time * 1.6 + at) % 6, at % 2, 2, { rows: true, tired: scene.night > 0.4 + at * 0.12 }), part * page.wide, mix(page.high + 40, y + (up > 0 ? 3 * sin(scene.time * 0.8 + at) : 0), ease((scene.time - since) / 0.7)));
		});
	}
	// ---------- The shoal ----------
	const COUNT = [[0, 1], [6, 1], [15, 3], [30, 14], [45, 60], [60, 130], [75, 240], [90, 350], [100, 385]];
	function count(percent) {
		const at = Math.max(1, COUNT.findIndex(([to]) => to >= percent)), [[a, from], [b, to]] = [COUNT[at - 1], COUNT[at]], many = mix(from, to, (percent - a) / (b - a));
		return Math.max(1, round(many < 20 ? many : many * mix(1, made.full / 350, (many - 20) / 100)));
	}
	const wander = (t) => ({ x: page.x + Math.min(99, (page.folded ? page.wide : page.arch.x) - page.x - 42) * sin(t * 0.55 + 0.3), y: (page.top + page.floor) / 2 + (page.floor - page.top) * 0.24 * sin(t * 1.1) });
	function join(at, all) {
		const { wide, high, top } = page, side = chance(at * 1.7), left = side < 0.5, y = mix(top + 8, page.floor - 4, chance(at * 2.3));
		const start = !all ? [left ? -12 - 30 * chance(at) : wide + 12 + 30 * chance(at), y] : [[-20, y * 0.9], [wide + 20, y * 0.9], [wide * chance(at * 3.1), -16], [wide * chance(at * 3.1), high + 16]][floor(side * 4)];
		return { x: start[0], y: start[1], own: chance(at + 0.7), right: left, pitch: 0, look: 1, long: 13, seat: at };
	}
	// Where this one belongs while the install runs
	function post(one, at) {
		const { percent, time } = scene, slow = time + one.own * 6;
		if (percent < 26) { const back = at * 0.42, here = wander(scene.path - back), next = wander(scene.path - back + 0.1); return { ...here, right: next.x > here.x, pitch: (here.y - next.y) * 0.6, look: 0, long: 24 }; }
		const tight = percent > 57, { x, y } = made.ball[at] || { x: 0, y: 0 };
		if (percent < 70) {
			const middle = wander(scene.path), calm = percent < 42 ? 1 : 0.35, wide = percent < 42 ? Math.min(2.5, (page.floor - page.top) / 43) : tight ? 1 : 1.32, turn = percent < 42 ? 0 : scene.spin, [a, b] = [x / 1.36, y / 0.73], [p, q] = [a * cos(turn) - b * sin(turn), a * sin(turn) + b * cos(turn)];
			const light = 0.012 * p * wide - 0.03 * q * wide;
			return { x: mix(page.x, middle.x, calm) + p * 1.36 * wide + 1.5 * cos(slow), y: mix(page.y, middle.y, calm) + q * 0.73 * wide + 1.5 * sin(slow * 1.3), right: percent < 42 ? wander(scene.path + 0.1).x > middle.x : q > 0, pitch: percent < 42 ? 0 : q ? -p / abs(q) * 0.4 * (q > 0 ? 1 : -1) : 0,
				look: light > 0.16 ? 0 : light > -0.3 ? 1 : 2, long: percent + one.own * 8 < 36 ? 24 : percent + one.own * 8 < 60 ? 18 : 13 };
		}
		return giant(one, at, page.x, page.y);
	}
	// One place in the giant that is seen from the side, with the colors a little one has there. It moves as one body: the wave runs from its head to its tail.
	const span = () => scene.size * page.big;
	function giant(one, at, x, y) {
		const spot = made.side[at % made.side.length], long = span(), [u, v] = [spot.x / long + 0.46, spot.y / long], zone = anatomy(u, v), light = 0.5 * (u - 0.45) - 2.2 * v + 0.14 * (one.own - 0.5);
		const rim = v / (girth(u) || 1), look = { back: rim < -0.8 && u > 0.2 ? 1 : light > 0.36 || one.own > 0.8 ? 2 : 3, crest: v < -0.27 ? 1 : 2 + (one.own < 0.7), tail: 1 + (v > 0) + (one.own > 0.7), side: light > -0.1 ? 0 : 1, belly: rim < 0.8 ? 0 : 2 - (u > 0.4) }[zone] ?? 1;
		return { x: x + spot.x, y: y + spot.y + 26 * Math.max(0, u - 0.45) ** 2 * sin(scene.time * 2.6 - u * 4) + 1.5 * sin(scene.time * 1.1), right: false, pitch: -(u - 0.42) * v * 14, look: hypot((u - 0.34) / 0.05, (v - 0.075) / 0.032) < 1 ? 5 : look, long: 13, beat: scene.time * 7 - u * 9 };
	}
	function swim(one, to, dt, eager = 1) {
		const [dx, dy] = [to.x - one.x, to.y - one.y], far = hypot(dx, dy), step = 1 - (0.9 - 0.05 * one.own) ** (dt * 24 * eager), quick = Math.max(0, far * step / Math.max(dt, 0.001));
		one.x += dx * step; one.y += dy * step; one.beat = to.beat !== undefined && far < 9 ? 60 + to.beat : (one.beat || one.own * 6) + dt * (6 + Math.min(14, quick / 9));
		if (scene.phase !== 'done' && (one.x < page.free[0] || one.x > page.free[1])) one.y = Math.max(one.y, Math.min(page.top + 6, page.floor));  // Not behind the words of the rows
		const travels = far > 14;
		// It turns when it is sure, and one of them is always sure of the wrong thing.
		one.right = travels ? dx > 0 : one.seat === scene.odd ? !to.right : to.right; one.pitch = travels ? within(-dy / Math.max(9, abs(dx)) * 2, -2, 2) : to.pitch; one.look = to.look; one.long = to.long; one.lag = [to.x - one.x, to.y - one.y];
	}
	const image = (one) => little(one.long, one.look, one.long > 40 ? floor((one.beat || 0) / 2) % 3 * 2 : floor(one.beat || 0) % 6, +Boolean(one.right), within(round(one.pitch), one.long < 18 ? -1 : -5, one.long < 18 ? 1 : 5));
	function draw() {
		const { wide, high } = page, on = sea, { time } = scene;
		if (on.canvas.width !== wide || on.canvas.height !== high) { Object.assign(on.canvas, { width: wide, height: high }); Object.assign(on.canvas.style, { width: `${wide * 2}px`, height: `${high * 2}px` }); }
		on.drawImage(made.calm, 0, 0); if (scene.bright) over(on, 'source-over', scene.bright, () => on.drawImage(made.bright, 0, 0));
		for (let x = 0; x < wide; x += 3) { const wave = sin(x / 9 + time * 1.4) + sin(x / 5.3 - time * 0.9); if (wave > 0.2) box(on, wave > 1.1 ? 'w' : 'i5', x, wave > 1.4 ? 1 : 0, 3); if (wave < -0.9) box(on, 'i4', x, 3 + (x & 1), 4); }
		[[0.5, 30], [0.72, 48], [0.92, 30]].slice(page.folded).forEach(([part, fat], at) => { const ray = shaft(fat); over(on, 'source-over', (0.13 + 0.3 * scene.bright) * (0.75 + 0.25 * sin(time * 0.6 + at * 2)) * scene.sun * (1 - scene.night), () => on.drawImage(ray, round(part * wide - ray.width + fat + 5 * sin(time * 0.23 + at) + 60 * (1 - scene.sun)), 0)); });
		on.globalAlpha = 1 - 0.55 * scene.bright; made.reefs.forEach((reef) => on.drawImage(reef, 0, 0)); on.globalAlpha = 1;
		// One large quiet shape passes far away.
		if (scene.percent >= 45 && !page.folded && scene.night < 1) { scene.far ??= time - (scene.settled ? 9 : 0); const ray = animal(226, floor(time * 1.5) % 6, false, 0); if (ray) put(on, ray, wide + 50 - (time - scene.far) * 14, mix(56, page.top, 0.2) + 4 * sin(time * 0.5)); }
		on.drawImage(kelp(floor(time * 3) & 7), 0, round((1 - scene.rise) * (high - page.kelp)));
		if (made.gate) on.drawImage(made.gate, page.arch.x, page.arch.y);
		made.corals.forEach(([part, coral], at) => on.drawImage(coral, round(part * wide - coral.width / 2), round(page.floor + dune(part * wide) - coral.height + 4 + at % 3)));
		drawHomes(); on.drawImage(made.sand, 0, 0); made.corners.forEach((corner, at) => on.drawImage(corner, at ? wide - corner.width + 4 : -4, high - corner.height + 2));
		if (scene.shade > 8) over(on, 'source-over', 0.3, () => disc(on, 'k', page.x, page.floor + 6, scene.shade, 4));
		on.drawImage(made.haze, 0, 0); if (scene.night) night();
		if (scene.shark) { const { x, y, right, slope = 0, quick } = scene.shark, shark = animal(319, floor(time * quick) % 6, +right, 2, { slope }); if (shark) put(on, shark, x, y); }
		drawShoal();
		// In a folded window the rows get their place back when they are asked for.
		const low = page.talk.y + page.talk.h;
		if (page.folded && scene.phase === 'installing' && page.rows?.matches(':hover, :focus-within')) over(on, 'source-over', 0.86, () => on.drawImage(made.calm, 0, low, wide, high - low, 0, low, wide, high - low));
		veil(); if (scene.last) drawLast(scene.last);
	}
	// Less and less light, but for a little moon that comes down to the bed
	function night() {
		const { bed } = page, ray = shaft(46), part = bed.y / ray.height;
		over(sea, 'source-over', scene.night, () => sea.drawImage(made.dark, 0, 0));
		over(sea, 'source-over', 0.2 * scene.night, () => sea.drawImage(ray, round(bed.x - (ray.width - 92) * (1 - part) - 23 * (1 + 0.7 * part)), 0));
	}
	// The one who stays. It is closer than the others were, and there is water in front of it too.
	function drawLast(one) {
		const picture = image(one), on = pen(picture.width, picture.height), [x, y] = picture.eye, r = one.long * 0.098; on.drawImage(picture, 0, 0);
		if (one.long > 30) put(on, eye(r, one.gaze, one.lid), x + 0.5, y + 0.5);
		put(sea, tinted(on.canvas, 'dusk', one.shade), one.x, one.y);
		if (one.air) over(sea, 'source-over', 0.6, () => put(sea, bubble(round(one.air * 5)), one.x - one.long * 0.51 - one.air * 4, one.y - one.air * 2));
	}
	const bubble = (r) => paint(2 * r + 1, 2 * r + 1, (x, y) => { const far = hypot(x - r, y - r); return far > r + 0.3 || far < r - 0.9 && (x !== r + 1 || y !== r - 1 && y !== r - 2) ? '' : page.light ? 'i2' : 'i5'; });
	function drawShoal() {
		const { fish, eyes, mouth } = scene, order = scene.order || fish.map((_, at) => fish.length - 1 - at); mass(sea);
		if (mouth) put(sea, made.mouths[mouth - 1], page.face.x, page.face.y + scene.bob);
		order.forEach((at) => { const one = fish[at]; if (one && one.x > -60 && one.x < page.wide + 60) put(sea, image(one), one.x, one.y); });
		eyes?.forEach(({ x, y, r, look, lid, lean }) => put(sea, eye(r, look, lid, lean), x, y));
		scene.close?.forEach((one) => put(sea, image(one), one.x, one.y));
	}
	// Between the page and the sea is a band of dither, 4 by 4 pixels, so that it ends without a line. The sea comes from the top down.
	function veil() {
		const { wide, high, bar } = page, band = 48, front = scene.flood * (high + band);
		if (scene.flood >= 1) return;
		const thin = (level) => kept(`thin ${level}`, () => sea.createPattern(paint(4, 4, (x, y) => grain(x, y) < level / 16 ? 'black' : ''), 'repeat'));
		over(sea, 'destination-out', 1, () => { for (let y = 0; y < high; y += 6) { sea.fillStyle = thin(round(16 - 16 * within((front - y) / band))); sea.fillRect(0, y, wide, 6); } });
		over(sea, 'destination-over', 1, () => box(sea, 'bg-side', 0, 0, bar.w, bar.h));
	}
	// ---------- What happens ----------
	function keep(t, dt) {
		const was = scene.percent, goal = Math.max(scene.goal, state.percent ?? 0), p = scene.percent = Math.min(goal, scene.percent + 45 * dt);
		scene.haste += ((p - was) / Math.max(dt, 0.01) / 9 - scene.haste) * 0.12;  // A quick install has quick fish
		Object.assign(scene, { goal, flood: scene.flooded ? 1 : floor(within(t / 0.8) * 8) / 8, sun: ease((t - 0.3) / 0.9), rise: scene.flooded ? 1 : ease((t - 0.35) / 1.1), bright: Math.max(0, scene.bright - dt * 2), night: Math.max(0, scene.night - dt * 1.5), last: null, path: scene.path + dt * mix(0.4, 1, (p - 6) / 12), spin: scene.spin - dt * 0.4 });
		while (scene.fish.length < count(p)) scene.fish.push(join(scene.fish.length));
		const [first] = scene.fish;
		if (t < 1.5 && !scene.flooded && p < 18) {  // The first one comes out from behind the box, looks left, looks right, and is alone.
			const { x, y } = peek(), out = ease((t - 0.35) / 0.5);
			Object.assign(first, { x: x - 10 * out, y: y + 26 * out, right: t > 1.05, pitch: t < 0.8 ? -2 : 0, look: 0, long: 24, beat: t * 7 });
		} else scene.fish.forEach((one, at) => { swim(one, post(one, at), dt, 1 + scene.haste); one.packed = p > 55 && hypot(...one.lag) < 16; });
		grow(dt); scene.shade = p < 42 ? 0 : p < 70 ? 1.36 * 5 * sqrt(scene.fish.length) : span() * 0.44;
		scene.odd = scene.time % 5 < 1.1 ? floor(scene.fish.length * 0.62) : -1; shark(p, dt);
		scene.look = Math.max(0, Math.min(1, (scene.look || 0) + (p >= 88 ? dt * (1.6 + scene.haste) : 0))); scene.eyes = scene.look ? [sideEye(page.x, page.y)] : null;
		if (moved[0] || moved[2]) glide(moved[0] ? floor(moved[0] / page.face.gone.x * 3.5) / 10 : 0);  // The next install came before the end of this one
	}
	// How large the giant is by now. And where: the eye stays in the head, so it goes where most of the fish are.
	function grow(dt) {
		const there = scene.phase === 'done' ? scene.fish.filter(({ lag }) => lag && hypot(...lag) < 16).length : scene.fish.length, to = made.side[within(there, 1, made.side.length) - 1].s;
		scene.size = scene.size ? Math.max(scene.size, mix(scene.size, to, dt * 5)) : to;
	}
	function sideEye(x, y) {
		const long = span(), heart = scene.fish.slice(0, 160).filter((one) => one.lag), lag = [0, 1].map((way) => heart.reduce((sum, one) => sum + one.lag[way], 0) / (heart.length || 1)), blink = scene.time % 4 < 0.16 ? 1 : 0;
		return { x: x - long * 0.265 - lag[0], y: y - long * 0.04 + 1.5 * sin(scene.time * 1.1) - lag[1], r: long * 0.056, look: scene.gaze || [-0.12, 0.05 * sin(scene.time)], lid: Math.max(blink, 1.1 - ease(scene.look)), lean: -0.4 };
	}
	const peek = () => ({ x: page.talk.x + page.talk.w - (page.folded ? 92 : 112), y: page.talk.y + page.talk.h - 6 });
	// He waits beside the arch until there is enough for him, comes closer, and finds somebody much larger.
	function shark(p, dt) {
		const { x, wide, big, top, y } = page, from = wide + 50, stop = Math.min(wide - 60, x + big * 0.5 + 34), rest = stop + 26, high = Math.max(top + 36, y - 26); if (p < 60 || page.folded) return;
		if (p < 90) { const t = scene.hunt = (scene.hunt ?? 0) + dt; scene.shark = { x: mix(from, rest, ease(t / 1.6)) + 4 * sin(t * 0.9), y: high + 3 * sin(t * 1.3), right: false, quick: 4 }; return; }
		const t = scene.fled = (scene.fled ?? -dt) + dt;
		scene.shark = t < 0.6 ? { x: mix(scene.near ??= scene.shark?.x ?? from, stop, ease(t / 0.6)), y: high, right: false, quick: 10 } : t < 0.95 ? { x: stop + 6 * ease((t - 0.6) / 0.2), y: high - 2, right: false, slope: 0.3, quick: 2 } : t < 1.5 ? { x: stop + 6 + (t - 0.95) * 420, y: high - 4, right: true, quick: 16 } : null;
	}
	// At the end each of them gets a place in the face: the nose goes to the middle, the tail to the rim.
	function regroup() {
		const { fish } = scene, { front } = made, rank = (list, by, then) => list.map((_, at) => at).sort((a, b) => by(list[a]) - by(list[b])).map((at, place) => [at, floor(place / 40)]).sort((a, b) => a[1] - b[1] || then(list[a[0]]) - then(list[b[0]])).map(([at]) => at);
		const seats = rank(front, (one) => one.d, (one) => one.y);
		while (fish.length < front.length) fish.push(join(fish.length, true));
		fish.length = front.length;
		rank(fish, (one) => one.x, (one) => one.y).forEach((at, place) => { Object.assign(fish[at], { from: { x: fish[at].x, y: fish[at].y }, to: front[seats[place]], late: 0.2 * place / front.length }); });
		// The very first one has the place in the middle of the forehead.
		const away = ({ to }) => hypot(to.x - page.face.x + 8, to.y - page.face.eye + page.face.r * 0.7), lost = fish.reduce((a, b) => away(b) < away(a) ? b : a), [first] = fish;
		[first.to, lost.to] = [{ ...lost.to, look: 0 }, first.to];
		// The fins are behind the head and the lips before it, and that stays so.
		const depth = ({ to }) => to.layer + to.d; scene.order = fish.map((_, at) => at).sort((a, b) => depth(fish[a]) - depth(fish[b]));
	}
	const LENGTHS = [30, 38, 50, 65, 82, 100, 125, 150];  // In how many sizes a fish that comes closer is painted
	const sized = (long, least = 30) => LENGTHS.filter((step) => step <= long).pop() || least;
	// A few pass close by, beside the box and never over it: from here to there in halves of the window, when, and how long.
	const CLOSE = [[-0.4, -0.5, -1.9, -0.8, 0.1, 150], [0.4, 0.5, 1.9, 0.8, 0.22, 150], [-0.3, 0.55, -1.9, 0.6, 0.34, 125]];
	function passBy(rush) {
		const { x, y } = page.face, half = page.wide / 2, small = page.folded ? 0.6 : Math.min(1, page.wide / 560);
		scene.close = CLOSE.map(([x0, y0, x1, y1, from, long], at) => {
			const share = (rush - from) / 0.5, go = within(share) ** 1.5, place = (a, b) => [x + half * a, y + (b < 0 ? y : page.high - y) * b], [ax, ay] = place(x0, y0), [bx, by] = place(x1, y1);
			return share > 0 && share < 1 && { x: mix(ax, bx, go), y: mix(ay, by, go), long: sized(within(0.22 + share ** 0.8 * 1.1) * long * small), look: 0, right: bx > ax, pitch: aim(bx - ax, by - ay), beat: share * 16 + at };
		}).filter(Boolean);
		scene.close.forEach(part);
	}
	// What has the focus keeps its place on the page, and the fish leave room around it.
	function part(one) {
		(scene.kept || []).forEach(({ x, y, w, h }) => {
			const [dx, dy, wide, high] = [one.x - x, one.y - y, w + one.long * 0.5 + 4, h + one.long * 0.42 + 4];
			if (abs(dx) < wide && abs(dy) < high) { if (wide - abs(dx) < high - abs(dy)) one.x = x + wide * (dx < 0 ? -1 : 1); else one.y = y + high * (dy < 0 ? -1 : 1); }
		});
	}
	const SHOW = { words: 0.3, turn: 0.75, open: 1.32, look: 1.45, gulp: 2.2, rush: 2.36, back: 3.1, gone: 3.26, end: 6.9 };
	function arrive(t, dt) {
		const { face, high } = page, { fish } = scene, up = ease((t - SHOW.words) / 0.4), [mx, my] = [mix(page.x, face.x - 20, up), mix(page.y + 3 * ease(t / 0.2), high * 0.6, up)];
		scene.percent = 100; if (scene.shark) shark(100, dt); scene.sun = Math.min(1, scene.sun + dt * 2); scene.rise = Math.min(1, scene.rise + dt * 2); scene.flood = 1; scene.look = 1; scene.gaze = [0, -0.16 + 0.16 * up];
		scene.bright = floor(within(t / 0.9) * 8) / 8;
		// First the words go, then what is left glides to the middle. It is back in its place before the others return.
		document.body.classList.toggle('sea-only', t < SHOW.back); glide(ease((t - SHOW.words) / 0.42) - ease((t - SHOW.back + 0.4) / 0.4));
		scene.kept = t < SHOW.back ? [...document.querySelectorAll('.px-tab:is(:focus-visible, [aria-expanded="true"])')].map((tab) => tab.getBoundingClientRect()).map(({ left, top, width, height }) => ({ x: (left + width / 2) / 2, y: (top + height / 2) / 2, w: width / 4, h: height / 4 })) : [];
		grow(dt); scene.bob = 0;
		if (t < SHOW.turn) {
			for (let at = fish.length; at < made.front.length; at++) fish[at] = Object.assign(join(at, true), { wait: SHOW.words - 0.05 + 0.16 * chance(at * 5.1) });
			fish.forEach((one, at) => { one.packed = !one.wait || hypot(...(one.lag || [99, 0])) < 14; if (!(one.wait > t)) swim(one, giant(one, at, mx, my), dt, 2.4); part(one); });
			scene.eyes = [sideEye(mx, my)];
			return false;
		}
		if (!scene.order && t < SHOW.gone) regroup();
		const turn = t - SHOW.turn, rush = t - SHOW.rush, z = 1 - 0.05 * ease((t - SHOW.gulp) / 0.14), leave = (x, own = 0.5) => within((rush - 0.26 * (1 - Math.min(1, 2 * abs(x - face.x) / page.wide)) - 0.14 * own) / 0.62), away = (x, go) => (x < face.x ? -1 : 1) * (page.wide / 2 + 70) * go ** 1.8;
		// It opens its mouth and shuts it again before they go, so that its light is out by then. The head rises and sinks as one piece.
		const open = scene.mouth = t < SHOW.open || t >= SHOW.gulp + 0.13 ? 0 : t < SHOW.gulp ? Math.min(3, 1 + floor((t - SHOW.open) / 0.07)) : 4 + (t > SHOW.gulp + 0.05), bob = scene.bob = rush > 0 ? 0 : round(1.5 * sin(turn * 2.8)), [wider, higher] = opened(GAPE[open]);
		if (rush < 0 && t > SHOW.look) fry(LENGTHS[floor((t - SHOW.look) / 0.09) % 8]);  // Painted in advance, one at a time
		if (t < SHOW.gone) fish.forEach((one, at) => {
			if (!at && rush > 0) { one.x = -999; return; }
			const { from, to } = one, p = ease((turn - one.late) / 0.46), go = leave(to.x, one.own);
			if (go === 1) { one.x = -999; return; }
			let [tx, ty, beat] = [to.x, to.y, 0];
			if (to.fan) { const { root, far, angle, swing } = to.fan, now = angle + swing * sin(scene.time * 2.7 - far / 45); [tx, ty] = [root[0] + far * cos(now), root[1] + far * sin(now)]; }
			tx += to.hinge[0] * (wider - 1); ty += to.hinge[1] * (higher - 1);  // The jaws are stiff
			// All stand still, but every 0.8 seconds one slow wave runs from the mouth to the rim: a beat of the tail, a step aside and back.
			const wave = (t - SHOW.open) / 0.8 - to.lip / 230, ripple = wave > 0 && rush < 0 ? (wave - floor(wave)) / 0.36 : 1;
			if (ripple < 1) { const step = 1.7 * sin(PI * ripple); tx += to.out[0] * step; ty += to.out[1] * step; beat = 6 * ripple; }
			const [x, y] = [mix(from.x, tx, p), mix(from.y, ty, p) - 26 * sin(PI * p) * (to.right ? 1 : -1)];
			one.beat = p === 1 && !go ? beat : one.beat + dt * 16; one.x = face.x + (x - face.x) * z + away(to.x, go); one.y = face.y + (y - face.y) * (z + 0.4 * go) + bob; one.packed = go < 0.1;
			one.long = go ? sized(23 * (1 + 1.6 * go * one.own), 23) : p < 0.35 ? 13 : p < 0.7 ? 18 : to.long; one.look = p < 0.5 ? one.look : go > 0.5 ? 3 : go > 0.15 ? Math.max(2, to.look % 7) : to.look;
			// The one in the middle of the forehead looks the wrong way, notices it and spins round.
			const spin = !at && floor((t - SHOW.look - 0.3) / 0.09), wrong = !at && (spin < 0 || spin === 1);
			if (p > 0.04 && p < 0.8) { one.right = to.x > from.x; one.pitch = aim(to.x - from.x, to.y - from.y); }
			else if (go) { one.right = to.x > face.x; one.pitch = round((face.y > to.y ? 1.4 : -1.4) * one.own); } else if (p >= 0.8) { one.right = to.right !== wrong; one.pitch = to.pitch * (wrong ? -1 : 1); }
			part(one);
		});
		scene.shade = 0; if (rush > 0) { passBy(rush); evening(rush); } if (t >= SHOW.gone) Object.assign(scene, { fish: fish.slice(0, 1), order: null, close: null });
		// The eye of the giant becomes the right one. The left one comes round the nose. They close before all go, each with its half.
		const p = ease(turn / 0.6), was = sideEye(mx, my), see = t - SHOW.look, blink = [0.35, 0.8, 1, 1, 1, 0.8, 0.4][floor((see - 0.3) / 0.05)] || floor(ease((t - SHOW.gulp) / 0.2) * 4) / 4, look = see < 0 ? [0, 0] : see < 0.26 ? [0, 0.2] : [0, 0.03];
		scene.eyes = face.eyes.map((x, at) => ({
			x: face.x + (mix(at ? was.x : was.x - 14, face.x + (x - face.x) * wider, p) - face.x) * z + away(x, leave(x)), y: face.y + (mix(was.y, face.eye + face.lips(0)[0] * (higher - 1), p) - face.y) * z + bob, r: (at ? mix(was.r, face.r, p) : face.r * ease((turn - 0.25) / 0.4)) * z * (1 - leave(x)), look: [look[0] * (at ? 1 : -1), look[1]], lid: Math.max(0.14, blink), lean: at ? 0.42 : -0.42,
		})).filter(({ r }) => r > 1);
		return t > SHOW.end;
	}
	// The light goes, the water comes to rest, and the very first one has missed the start. It slips under the dialogue
	// box as on the day it came out of there, looks at you once, and sleeps.
	function evening(t) {
		const { bed, face } = page, down = ease((t - 0.7) / 1.7), night = floor(ease((t - 0.4) / 3.2) * 16) / 16;
		Object.assign(scene, { night, bright: Math.min(scene.bright, floor(16 - 16 * ease((t + 0.1) / 2.8)) / 16), last: {
			x: mix(face.x - 8, bed.x, down), y: mix(face.eye - face.r * 0.7, bed.y, down) + 3 * (1 - ease((t - 1.6) / 2.4)) * sin(t * 2.2), long: sized(mix(24, bed.long, t / 0.6), 24), look: 0,
			right: t > 0.2 && t < 0.45, pitch: -3 * sin(PI * down), beat: Math.min(12, 13 - 13 * Math.exp(-0.7 * t)), gaze: t > 2.5 && t < 3.2 ? [0.02, -0.06] : [-0.24, 0.04], lid: t < 3.2 ? 0 : t < 3.4 ? 0.4 : t < 3.55 ? 0.65 : t < 3.7 ? 0.4 : t < 3.9 ? 0.7 : 1, shade: 0.42 * night, air: ease((t - 4.1) / 0.4),
		} });
	}
	// Nothing is lost: it gets dark, they swim home in small groups, and the first one stays and looks up to the box.
	function turnBack(t, dt) {
		const { wide, column, high, bed } = page, [first] = scene.fish, from = scene.from ??= { x: first?.x || bed.x, y: first?.y || bed.y }, night = floor(ease(t / 2) * 16) / 16, on = ease(t / 1.8);
		Object.assign(scene, { flood: 1, look: 0, shade: 0, eyes: null, order: null, night, sun: Math.min(1, scene.sun + dt * 2), rise: Math.min(1, scene.rise + dt * 2), bright: Math.max(0, scene.bright - dt * 3) }); if (scene.shark) shark(100, dt);
		scene.fish.forEach((one, at) => {
			const group = at % 7, away = t - 0.25 - group * 0.14; one.packed = false;
			if (!at) { one.x = -999; return; }
			if (away < 0) { one.beat += dt * 6; return; }
			const left = group % 2 || page.folded && group % 3, door = left ? [column * 0.4 - 20 * chance(group), mix(high * 0.55, high * 0.9, chance(group * 3))] : [wide - page.arch.w * 0.58, high - page.arch.h * 0.4];
			swim(one, { x: door[0] + 30 * (one.own - 0.5), y: door[1] + 24 * (chance(at) - 0.5), right: !left, pitch: 0, look: 1, long: 13 }, dt, 1.1);
			one.look = page.folded ? 4 : within(floor(1 + away * 4.5), 1, 4); if (away > 0.95) one.x = -999;
		});
		scene.last = { x: mix(from.x, bed.x, on), y: mix(from.y, bed.y, on) + 3 * (1 - ease((t - 1) / 1.8)) * sin(t * 2.2), long: sized(mix(24, bed.long, t / 1.2), 24), look: 0, right: on < 0.9 && bed.x > from.x, pitch: 1, beat: Math.min(12, 13 - 13 * Math.exp(-0.8 * t)), gaze: [-0.2, -0.08], lid: t < 1.6 ? 0 : t < 1.75 ? 1 : 0.22, shade: 0.42 * night };
		return t > 3;
	}
	const fresh = (before, more) => ({
		phase: 'installing', time: before?.time || 1, percent: 0, homes: before?.homes || [], far: before?.far, night: before?.night || 0, path: 1.2, spin: 0, bright: 0, sun: 1, rise: 1, flood: 1, look: 0, haste: 0, bob: 0, shade: 0,
		fish: [before?.last || before?.fish[0]].filter(Boolean).map(({ x, y, beat }) => ({ x, y, beat, own: chance(0.7), seat: 0, right: true, pitch: 0, look: 0, long: 24 })), ...more,
	});
	function begin(settled) {
		const percent = state.percent ?? 0, from = settled && percent > 5; scene = fresh(scene, { percent: from ? percent : 0, goal: percent, settled: from, flooded: from || Boolean(scene) });
		document.body.classList.add('at-sea', 'under-way'); document.body.classList.remove('sea-only'); measure();
		if (!from) return;
		while (scene.fish.length < count(percent)) scene.fish.push(join(scene.fish.length));
		grow(0); scene.fish.forEach((one, at) => { Object.assign(one, post(one, at), { packed: percent > 55, bond: 1, beat: one.own * 6 }); });
		if (percent >= 88) scene.look = 1; keep(9, 0);
	}
	function run(phase) {
		if (phase === 'installing') begin(!scene); else { scene.phase = phase; document.body.classList.remove('under-way'); }
		const since = performance.now(); let last = since;
		const tick = () => {
			const now = performance.now(), dt = Math.min(0.2, (now - last) / 1000); last = now; scene.time += dt * (1 - scene.night); measure();  // At night time itself comes to rest
			const over = { installing: keep, done: arrive, failed: turnBack }[phase]((now - since) / 1000, dt);
			if (over) rest(phase); else draw();
		};
		stop(); timer = setInterval(tick, 42); tick();
	}
	// Nothing moves any more: the sea at night and the one who stays. It is also all there is without the show.
	function rest(phase) {
		stop(); scene ||= fresh(null, { percent: 100, settled: true }); document.body.classList.remove('sea-only', 'under-way'); document.body.classList.add('at-sea');
		Object.assign(scene, { phase, still: true, fish: [], order: null, eyes: null, close: null, mouth: 0, shark: null, shade: 0, sun: 1, rise: 1, flood: 1, bright: 0 }); measure(); glide(0);
		if (phase === 'done') evening(99); else turnBack(99, 0); draw();
	}
	// Without movement: a still picture of how far it is
	function hold() { stop(); scene = null; begin(true); if (!scene.fish.length) keep(1.4, 0); draw(); }
	function stop() { clearInterval(timer); timer = null; }
	// How far a tab that stays has to go to the left, so that it is not over the left eye. Only a guest's tab reaches that far.
	function makeRoom() {
		const tab = document.querySelector('#release-subtabs .px-tab[aria-current="true"]')?.getBoundingClientRect(), { gone, eye, eyes, r } = page.face;
		if ((state?.section || 'stable') === 'stable' || !tab?.width || tab.bottom / 2 + gone.y + 6 < eye - r) return 0;
		return Math.min(0, Math.max(5 - tab.left / 2 - gone.x, eyes[0] - r - 9 - tab.right / 2 - gone.x));
	}
	function glide(share) {
		if (share && !moved.some(Boolean)) aside = makeRoom();
		const to = [page.face.gone.x, page.face.gone.y, aside].map((far) => 2 * round(far * share) || 0);
		if (String(to) === String(moved)) return; moved = to; words.style.transform = to[0] || to[1] ? `translate(${to[0]}px, ${to[1]}px)` : '';
		if (to[2]) words.style.setProperty('--aside', `${to[2]}px`); else words.style.removeProperty('--aside');
		if (!words.getAttribute('style')) words.removeAttribute('style');
	}
	// The plain page. Until the next install only the nose and an eye of somebody are to be seen under the box.
	function settle() {
		stop(); if (page) glide(0); scene = null; document.body.classList.remove('at-sea', 'sea-only', 'under-way');
		if (!state) return; wait(); if (!still.matches) timer = setInterval(() => { wait(true); setTimeout(() => nose && wait(), 170); }, 6000);
	}
	function wait(blink) {
		measure(); const { x, y } = peek(), fish = little(24, 0, 1, 0, 0), on = nose;
		Object.assign(on.canvas, { width: 26, height: 14 }); Object.assign(on.canvas.style, { width: '52px', height: '28px', left: `${(x - 13) * 2}px`, top: `${(page.talk.y + page.talk.h) * 2}px` });
		on.translate(13, 0); on.rotate(-PI / 2); on.drawImage(fish, -13, -(fish.height >> 1)); on.setTransform(1, 0, 0, 1, 0, 0); if (blink) box(on, 'deep', 6, 4, 7, 6);
	}
	function changed({ type } = {}) {
		if (!sea || timer && scene || scene?.still && type === 'scroll') return;
		if (type === 'resize') { clearTimeout(later); later = setTimeout(changed, 90); return; }  // The picture is painted once, for the window that it gets
		if (!scene) wait(); else if (measure()) { if (scene.still) rest(state.phase); else hold(); }
	}
	const theme = new MutationObserver(changed);
	window.updateAnimations['stable-shoal'] = (next) => {
		const before = state?.phase; state = next;
		if (next.view !== 'stable') {
			if (!sea) return;
			state = null; settle(); sea.canvas.remove(); nose.canvas.remove(); ['resize', 'scroll'].forEach((change) => removeEventListener(change, changed, true)); theme.disconnect();
			[sea, nose, page, made] = []; words = null;
			return;
		}
		if (!sea) {
			[sea, nose] = ['shoal', 'shoal nose'].map((name) => { const on = pen(); on.canvas.className = name; on.canvas.setAttribute('aria-hidden', 'true'); document.body.prepend(on.canvas); return on; });
			words = document.querySelector('.main-content'); ['resize', 'scroll'].forEach((change) => addEventListener(change, changed, true)); [root, document.body].forEach((part) => theme.observe(part, { attributes: true, attributeFilter: ['data-theme', 'class'] }));
		}
		const { phase } = next, show = ['installing', 'done', 'failed'].includes(phase); nose.canvas.hidden = show;
		if (phase === 'installing') { if (still.matches) hold(); else if (before !== phase) run(phase); }
		else if (show) { if (before === phase) return; if (before === 'installing' && !still.matches) run(phase); else rest(phase); }
		else if (phase !== before || phase === 'idle' && !timer) settle();
	};
})();
