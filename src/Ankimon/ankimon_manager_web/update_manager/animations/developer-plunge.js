// Developer: installing somebody's branch is a leap. Sobble edges out on a springboard
// that bends deeper with every step, over the dialogue box as its pool, and three judges
// wait. The leap itself plays when the pop-up with the result has closed.
(() => {
	'use strict';
	const pair = document.querySelector('.pair');
	const pool = document.getElementById('update-dialogue');
	const popup = document.getElementById('update-modal');
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const theme = getComputedStyle(document.documentElement);
	const part = (from, to, now) => Math.min(1, Math.max(0, (now - from) / (to - from)));
	const START = 24;  // From the panel to where Sobble waits for the first percent
	const JUDGES = [4, 24, 44];

	// More faces for Sobble's own picture, as "color x,y,width,height". The colors are pixels of
	// the picture, or of the drop of water that jumps while there are no pictures.
	const INK = { f: [45, 40], l: [40, 48], a: [37, 45], j: [48, 45], d: [35, 46] };
	const LIDS = 'f34,43,4,6 f44,42,7,8';
	const WHITES = 'j34,43,3,6 j45,43,5,7';
	const FEAR = 'l37,51,8,1 a37,52,1,1 a38,51,2,1 a40,52,2,1 a42,51,2,1 a44,52,1,1';
	const FACES = {
		down: `${WHITES} d34,46,3,3 d45,46,3,4 j34,46,1,1 j45,46,1,1 ${FEAR}`,
		shut: `${LIDS} ${FEAR} a34,44,1,1 a35,45,1,1 a36,46,1,1 a35,47,1,1 a34,48,1,1 a49,43,1,1 a48,44,1,1 a47,45,1,1 a46,46,1,1 a47,47,1,1 a48,48,1,1 a49,49,1,1`,
		happy: `${LIDS} a34,47,1,1 a35,46,1,1 a36,45,1,1 a37,46,1,1 a45,47,1,1 a46,46,1,1 a47,45,2,1 a49,46,1,1 a50,47,1,1 l38,51,7,1 a37,50,1,1 a38,51,1,1 a39,52,5,1 a44,51,1,1 a45,50,1,1`,
		cry: `${LIDS} a34,46,1,1 a35,47,2,1 a37,46,1,1 a45,46,1,1 a46,47,4,1 a50,46,1,1 a37,51,8,3 a38,50,6,5 j39,50,4,1 j35,48,1,5 j47,48,1,6 j49,48,1,4`,
	};
	const TEN = ['.##...#####.', '###..##...##', ...Array(8).fill('.##..##...##'), '####..#####.'];
	const SMUDGE = ['.i....w.....', 'iwi.wwwiw...', '.wwwwwwwwwi.', 'iw#www##www.', 'ww##ww#ww#w.', '.w#w#w#www#i', 'wwwwww##www.', 'ww#w#ww##w..', '.iwwwwwwwwi.', '..ww..ww.w..', '..w....w....', '..i....w....', '.......w....', '......wwi...'];
	const DYE = { '#': 'black', w: '--type-water', i: '--type-ice' };

	const picture = new Image();
	const [doll, drop] = [72, 96].map((size) => {
		const pen = document.createElement('canvas').getContext('2d');
		pen.canvas.width = pen.canvas.height = size;
		return pen;
	});
	let watchers = [];
	let s = null;  // The scene

	// Places, in pixels of the drawing. In a narrow window the panels are above each other.
	function measure() {
		const [mine, offer] = ['.side:not(.offer)', '.side.offer'].map((name) => [...pair.querySelectorAll(name)].find((side) => side.offsetWidth));
		const stacked = offer.offsetTop > mine.offsetTop + 9;
		const bottom = pool.offsetTop - pair.offsetTop;
		const top = stacked ? Math.round(offer.offsetHeight / 2) : 0;
		const water = Math.floor(bottom / 2);
		const edge = Math.round((stacked ? pair.offsetWidth : offer.offsetLeft) / 2);
		const length = Math.min(140, edge - 90);
		return { mine, offer, stacked, bottom, top, water, edge, length, level: top + 50, landing: edge - length - 14, deepest: Math.min(water - top - 65, length * 0.4) };
	}

	// The canvas lies behind the panels, or over the whole page for the leap.
	function place(over) {
		const { canvas } = s.pen;
		const at = pair.getBoundingClientRect();
		s.size = `${pair.offsetWidth} ${pair.offsetHeight}`;
		[s.left, s.top] = [at.left, at.top].map((edge) => (over ? Math.ceil(edge / 2) : 0));
		canvas.width = over ? innerWidth / 2 + 1 : pair.offsetWidth / 2;
		canvas.height = over ? innerHeight / 2 + 1 : s.at.water + 3;
		canvas.style.cssText = `width: ${canvas.width * 2}px; height: ${canvas.height * 2}px; left: ${over && at.left - s.left * 2}px; top: ${over && at.top - s.top * 2}px`;
		canvas.classList.toggle('over', over);
		(over ? document.body : pair).append(canvas);
	}

	// Installed sinks behind the pool. In a narrow window the other panel moves up over it.
	function clear(now) {
		const { mine, offer, stacked, bottom } = s.at;
		const far = stacked ? offer.offsetTop - mine.offsetTop : bottom;
		const gap = (stacked ? offer.offsetTop : bottom) - mine.offsetHeight - mine.offsetTop;
		const timing = { duration: 480, easing: 'steps(12)', fill: 'both' };
		s.moves = [mine.animate({ clipPath: [-gap, far - gap + 4].map((cut) => `inset(-2px -2px ${cut}px)`), translate: ['0', stacked ? '0' : `0 ${far}px`] }, timing)];
		if (stacked) s.moves.push(offer.animate({ translate: ['0', `0 ${-far}px`] }, timing));
		if (now) s.moves.forEach((move) => move.finish());
		pair.classList.add('plunge-stage');
	}

	function restore() {
		s.moves.forEach((move) => move.cancel());
		pair.classList.remove('plunge-stage');
		pool.style.filter = '';
		s.ripple?.remove();
		s.ripple = null;
	}

	// ---------- Drawing ----------
	function box(x, y, w, h, fill, pen = s.pen) {
		pen.fillStyle = fill.startsWith('--') ? theme.getPropertyValue(fill) : fill;
		pen.fillRect(...[x, y, w, h].map(Math.round));
	}

	// How far the board hangs down at a distance from the panel, under a weight at another one
	const curve = (x, weight) => (x < weight ? x * x * (3 * weight - x) : weight * weight * (3 * x - weight)) / (2 * s.at.length ** 3);
	const weight = () => (s.on ? Math.max(4, s.far) : s.at.length);
	const sag = (x) => s.bend * curve(x, weight()) / curve(s.at.length, weight());

	// The drop has its eyes, its mouth and its feet where Sobble has them, so that it can do the same.
	function pour() {
		const half = (row) => Math.round(row < 42 ? 2 + ((row - 24) / 18) ** 1.5 * 12 : 14 * Math.sqrt(1 - ((row - 48) / 20) ** 2));
		const fill = (x, y, w, h, color) => box(x, y, w, h, color, drop);
		[33, 45].forEach((x) => { fill(x, 63, 8, 6, 'black'); fill(x + 1, 63, 6, 5, '--type-water'); });
		for (let row = 24; row < 66; row += 1) {
			const middle = 43 + Math.round((Math.max(0, 42 - row) / 18) ** 2 * 6);
			const inner = Math.min(half(row - 1) || 0, half(row), half(row + 1)) - 1;
			const belly = Math.round(9 * Math.sqrt(1 - ((row - 55) / 9) ** 2)) || 0;
			fill(middle - half(row), row, half(row) * 2, 1, 'black');
			if (inner > 0) fill(middle - inner, row, inner * 2, 1, '--type-water');
			if (row > 33 && row < 56) fill(middle - inner + 1, row, 2, 1, '--type-ice');
			fill(42 - belly, row, belly * 2, 1, '--type-ice');
		}
		fill(34, 43, 4, 6, 'black');
		fill(45, 42, 5, 8, 'black');
		fill(35, 44, 2, 2, 'white');
		fill(47, 44, 2, 2, 'white');
		fill(39, 52, 5, 1, 'black');
	}

	// Sobble with its feet at a place. It can lean and duck. On a slope whole columns
	// move, so that both feet touch the board; in the air it turns around its middle.
	function sobble(x, y, face, { lean = 0, duck = 0, slope = 0, spin = null } = {}) {
		const hidden = document.body.classList.contains('ankimon-sprites-hidden');
		if (!hidden && !picture.complete) return;
		const body = hidden || !picture.naturalWidth ? drop.canvas : picture;
		const shift = (row) => Math.round(lean * ((69 - row) / 46) ** 1.5) - 8;
		const down = (row) => 66 - Math.round((69 - row) * (1 - duck));
		doll.imageSmoothingEnabled = s.pen.imageSmoothingEnabled = false;
		doll.clearRect(0, 0, 72, 72);
		for (let row = 23; row < 69; row += 1) doll.drawImage(body, 0, row, 96, 1, shift(row), down(row), 96, 1);
		FACES[face]?.split(' ').forEach((mark) => {
			const [left, top, width, height] = mark.slice(1).split(',').map(Number);
			for (let row = top; row < top + height; row += 1) doll.drawImage(body, ...INK[mark[0]], 1, 1, left + shift(row), down(row), width, 1);
		});
		s.pen.save();
		s.pen.translate(Math.round(x), Math.round(y));
		s.pen.rotate(spin || 0);
		s.pen.transform(1, slope, 0, 1, 0, 0);
		s.pen.drawImage(doll.canvas, -36, spin === null ? -66 : -46);
		s.pen.restore();
	}

	function board() {
		const { edge, level, stacked, top } = s.at;
		const shown = Math.round(s.at.length * s.out);
		if (stacked) box(edge - 6, top, 4, (level - top + 9) * s.out, '--line-hover');
		else for (let x = 0; x < 14 * s.out; x += 1) box(edge - x, level + 15 - x * 0.7, 1, 3, '--line-hover');
		for (let x = 0; x < shown; x += 1) {
			const red = shown - x < 12 && shown - x > 3;
			box(edge - x - 1, level + sag(x), 1, 4 - x / shown, '--selection-line');
			box(edge - x - 1, level + sag(x), 1, 2, red ? '--type-fighting' : x % 4 ? '--type-ice' : '--type-water');
			if (!red) box(edge - x - 1, level + sag(x), 1, 1, '--text-bright');
		}
		if (shown > 20) { box(edge - 17, level + 4, 6, 6, '--line-hover'); box(edge - 15, level + 6, 2, 2, '--bg-dark'); }
	}

	// The judges watch with their faces, and show their other side at the end.
	function judge(index) {
		const { water } = s.at;
		const turn = s.turn[index];
		const curl = s.curl * (1 - index * 0.15);
		const width = [18, 14, 8, 2, 8, 14, 18][turn];
		const left = JUDGES[index] + 9 - width / 2;
		const foot = water - 1 - [0, 3, 6, 7, 6, 3, 0][turn] + (1 - part(index * 3, index * 3 + 6, s.rise)) * 30;
		// The card is made of rows, counted from its foot, so that it can curl over.
		const dot = (x, from, w, h, fill) => {
			for (let row = from; row > from - h; row -= 1) {
				const over = (curl * Math.max(0, row - 11) / 13) ** 2;
				box(left + x + over * 11, foot - row + over * 7, w, 1, fill);
			}
		};
		if (width === 18) [4, 12].forEach((x) => box(left + x, foot - 1, 2, 2, '--line-hover'));
		dot(0, 24, width, 23, '--line-hover');
		dot(1, 23, width - 2, 21, 'white');
		if (turn === 6) (index < 2 ? TEN : SMUDGE).forEach((row, y) => [...row].forEach((dye, x) => DYE[dye] && dot(3 + x, (index < 2 ? 18 : 20) - y, 1, 1, DYE[dye])));
		if (turn) return;
		const across = Math.max(-2, Math.min(2, Math.round((s.eye.x - left - 9) / 22)));
		const up = Math.max(-1, Math.min(2, Math.round((water - 16 - s.eye.y) / 26)));
		if (curl) [3, 11].forEach((x) => { dot(x, 15, 4, 1, 'black'); dot(x + 1, 14, 1, 9, '--type-water'); dot(x + 2, 14, 1, 9, '--type-ice'); });
		else [5, 11].forEach((x) => dot(x + across, 16 + up, 2, 3, 'black'));
		dot(7 + (curl ? 0 : across), curl ? 9 : 10 + up, 4, curl ? 3 : s.on ? 1 : 4, 'black');
		if (index === 2) for (let x = 1; x < 17; x += 1) dot(x, 23, 1, Math.min(21, s.wet * 3 - x * 5 % 7 - 3), x % 4 ? '--type-water' : '--type-ice');
	}

	function draw() {
		const { pen, act, mood, at: { water, edge, level, stacked, mine, offer } } = s;
		pen.setTransform(1, 0, 0, 1, 0, 0);
		pen.clearRect(0, 0, pen.canvas.width, pen.canvas.height);
		pen.translate(s.left, s.top);
		pen.save();
		pen.beginPath();
		pen.rect(-999, -999, 9999, 999 + water);
		pen.clip();  // Nothing shows under the edge of the pool.
		if (act === 'still' || s.home) {
			// Round the corner of the panel, or in the slit between two: a look, a swim or a good cry
			const [face, x, y] = { idle: ['open', -5, 0], done: ['happy', 1 - (offer.offsetLeft - mine.offsetLeft - mine.offsetWidth) / 4, 12], failed: ['cry', -9, 0] }[mood];
			const away = (1 - s.shown) * 50;
			if (stacked) sobble(edge - 34 + away, offer.offsetTop / 2 + 14, face);
			else sobble(edge + x + (y ? 0 : away), water + y + (y ? away : 0), face);
			if (mood !== 'idle' && !stacked) { box(edge - 28, water - 1, 27, 1, '--type-water'); box(edge - 23, water - 1, 9, 1, '--type-ice'); }
		}
		if (act !== 'still') {
			board();
			const { far, hide, flight } = s;
			if (flight) sobble(flight.x, flight.y, 'shut', { spin: flight.spin, duck: flight.spin % (2 * Math.PI) ? 0.18 : 0 });
			else if (hide < 1) sobble(edge - far + (stacked ? 0 : hide * 46), level + sag(far) - s.hop - (stacked ? hide * 56 : 0), s.face, { ...s, slope: s.on ? (sag(far - 6) - sag(far + 6)) / 12 : 0 });
			JUDGES.forEach((_, index) => judge(index));
			if (s.wet && s.wet < 28) splash(s.wet);
		}
		s.drops.forEach(({ x, y, size, fill }) => box(x, y, size, size, fill));
		pen.restore();
		// The box's upper edge is the surface.
		for (let x = 4; act !== 'still' && x < (pair.offsetWidth / 2 - 4) * s.out; x += 1) {
			const wave = (x + (s.time >> 3)) % 14;
			const y = water + ring(x * 2) / 2;
			box(x, y, 1, 2, wave > 8 ? '--type-ice' : '--type-water');
			if (wave < 6) box(x, y - 1 - (wave > 1 && wave < 4), 1, 2, '--type-water');
		}
	}

	// ---------- Water ----------
	const spray = (x, y, vx, vy, size = 2) => s.drops.push({ x, y, vx, vy, size, fill: ['--type-ice', '--type-water', '--value'][s.drops.length % 3] });

	// A crown first, then a column out of its middle with a drop on top, all in upright streaks
	function splash(age) {
		const { water, landing } = s.at;
		const crown = Math.sin(part(0, 12, age) * Math.PI) * 30;
		const column = Math.sin(part(3, 28, age) * Math.PI) * 60;
		for (let x = -26; x <= 26; x += 1) {
			const rim = Math.abs(x) - 9 - age;
			const high = (0.75 + (x * x * 7 + (age >> 1) * 5) % 11 / 40) * Math.max(column * Math.exp(-x * x / 14), 9 * Math.exp(-x * x / 90) * (column > 0), rim < 1 && rim > -7 ? crown * (1 + rim / 9) : 0);
			box(landing + x, water - high, 1, high, x % 3 ? '--type-water' : '--type-ice');
			if (high > 5) box(landing + x, water - high, 1, x % 4 ? 2 : high / 2, x % 4 ? '--type-ice' : 'white');
		}
		if (column > 20) { box(landing - 3, water - column - 6, 6, 6, '--type-water'); box(landing - 2, water - column - 5, 2, 2, 'white'); }
	}

	// Rings run through the box, words and all: strips of it move up and down as they pass.
	const STRIP = 6;
	function ring(x) {
		const away = Math.abs(x - s.at.landing * 2);
		return Math.round(Math.sin(away / 26 - s.wet * 0.55) * 6 * part(0, 50, s.wet * 34 - away) * Math.exp(-s.wet / 13 - away / 900)) * 2;
	}
	function ripple() {
		if (!s.ripple) {
			const area = `y="-16" height="${pool.offsetHeight + 32}"`;
			const strips = Array.from({ length: Math.ceil(pool.offsetWidth / STRIP) }, (_, n) => `<feFlood x="${n * STRIP}" width="${STRIP}" ${area} flood-color="gray" result="s${n}"/>`);
			document.body.insertAdjacentHTML('beforeend', `<svg class="plunge-ripple" aria-hidden="true"><filter id="plunge-ripple" x="0" width="${pool.offsetWidth}" ${area}
				filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" color-interpolation-filters="sRGB">${strips.join('')}
				<feMerge result="map">${strips.map((_, n) => `<feMergeNode in="s${n}"/>`).join('')}</feMerge>
				<feDisplacementMap in="SourceGraphic" in2="map" scale="32" xChannelSelector="R" yChannelSelector="A"/></filter></svg>`);
			s.ripple = document.body.lastElementChild;
		}
		s.ripple.querySelectorAll('feFlood').forEach((strip, n) => strip.setAttribute('flood-opacity', 0.5 - ring(n * STRIP) / 32));
		pool.style.filter = 'url(#plunge-ripple)';
	}

	// ---------- What happens, in ticks of 40 ms ----------
	const goal = () => START + (s.at.length - 6 - START) * s.percent / 100;

	// One small step at a time, and each one shakes the board. True when it is there.
	function walk(to, longest = 8) {
		if (!s.step && Math.abs(to - s.far) < 2) return true;
		s.step = (s.step || 5) - 1;
		s.hop = [0, 1, 2, 1, 0][s.step];
		if (s.step === 2) s.far += Math.max(-longest, Math.min(longest, Math.round(to - s.far)));
		if (!s.step) s.speed += 2;
		return false;
	}

	const acts = {
		install(time) {
			s.out = part(4, 12, time);
			s.rise = time - 6;
			if (time === 12) s.speed = 9;
			s.hide = 1 - part(14, 24, time);
			s.on = s.hide < 0.5;
			const there = !s.hide && walk(goal());
			const mind = time % 74;  // A blink, a look down, a shiver: the further out, the more
			s.face = mind > 68 && mind < 71 ? 'shut' : mind > 30 ? 'down' : 'open';
			s.lean = (mind > 30 && mind < 62 ? -2 : 0) + ((time >> 1) % 2 && time % 40 > 18 - s.percent / 6 ? 1 : 0);
			if (s.percent > 30 && time % 26 === 0) spray(s.eye.x + 13, s.eye.y - 6, 0.7, -1.6);
			// The result is up: it gets to its place behind the pop-up and holds its breath.
			if (s.over && there && time > 40 && Math.abs(s.speed) < 0.3) stop();
		},
		done(time) {
			const { at } = s;
			if (time < 13) {
				s.face = time < 5 ? 'down' : 'shut';
				s.lean = time < 5 ? -5 : 0;
				s.duck = part(7, 11, time) * 0.24;
				if (time === 8) s.speed += 5;
				return;
			}
			if (time === 13) {
				s.from = { x: at.edge - s.far, y: at.level + sag(s.far) - 20 };
				s.on = false;
				place(true);
			}
			// Up to the top of the window and down in one curve, with three turns and a half
			const air = (time - 13) / 28;
			const peak = Math.min(s.from.y - 60, 27 - s.top);
			const rise = Math.sqrt(s.from.y - peak);
			const now = air * (rise + Math.sqrt(at.water - 16 - peak)) - rise;
			s.flight = { x: s.from.x + (at.landing - s.from.x) * Math.min(1, air), y: peak + now * now, spin: -Math.PI * 7 * Math.min(1, air * 1.12) };
			if (air < 1 && time % 2) spray(s.flight.x, s.flight.y, Math.cos(s.flight.spin) * 3, Math.sin(s.flight.spin) * 3 - 1);
			const wet = s.wet = Math.max(0, time - 41);
			if (wet === 1) for (let n = 0; n < 70; n += 1) spray(at.landing + n % 9 - 5, at.water - 3, (n * 0.618 % 1 - 0.5) * 11, -3 - n * 0.7549 % 1 * 7, 2 + n % 3 % 2);
			if (wet && wet < 38) ripple();
			s.turn = JUDGES.map((_, index) => Math.max(0, Math.min(6, wet - 5 - index * 4)));
			if (wet > 24 && wet < 38 && wet % 7 === 0) spray(JUDGES[2] + 10, at.water - 8, 0, 0);
			if (wet > 37) leave(wet - 38);
		},
		failed(time) {
			s.face = time < 13 ? 'down' : 'cry';
			s.lean = time < 10 ? -Math.min(6, time) : time < 13 ? 3 : (time >> 1) % 2 * 2 - 1;
			s.curl = part(20, 40, time);
			s.hide = part(56, 62, time);
			if (time === 24) s.stride = Math.max(8, Math.ceil((s.far - 10) / 7));
			if (time > 24 && time < 57) walk(10, s.stride);
			if (time > 12 && time < 52) [[-5, -1], [9, 1.4]].forEach(([x, way]) => [0, 1].forEach((n) => spray(s.eye.x + x, s.eye.y + 2, way * (1.4 + n * 0.9 + time % 3 * 0.2), -3 - n - time % 4 * 0.2, 2 + n)));
			if (time > 20 && time < 78 && time % 3 === 0) spray(JUDGES[time % 9 / 3] + 6 + s.curl * 4, s.at.water - 9, 0.4, -0.6);
			if (time === 57) { s.on = false; s.speed = -20; }  // The board has the last word.
			if (time > 77) leave(time - 78);
		},
	};

	// The panels come back, and Sobble shows up where it stays.
	function leave(time) {
		if (!time) {
			s.moves.forEach((move) => move.reverse());
			Object.assign(s, { home: true, flight: null, on: false });
			place(false);
		}
		s.hide = 1;
		s.out = 1 - part(0, 8, time);
		s.rise = 12 - time * 2;
		s.shown = part(5, 11, time);
		if (time > 12) settle();
	}

	function tick() {
		const { level, edge, length, deepest, water } = s.at;
		// The board is a spring, with Sobble on it or without.
		const rest = s.on ? deepest * curve(length, weight()) : 0;
		s.speed = (s.speed + (rest - s.bend) * (s.on ? 0.22 : 0.9)) * (s.on ? 0.8 : 0.94);
		s.bend += s.speed;
		s.drops.forEach((drop) => { drop.x += drop.vx; drop.y += drop.vy; drop.vy += 0.45; });
		s.drops = s.drops.filter((drop) => drop.y < water);
		s.eye = s.flight || { x: edge - s.far - 4, y: level + sag(s.far) - 23 };
		// A quick install ends before Sobble is out there, so it hurries.
		if (s.act === 'install' || s.time || walk(goal(), 14)) s.time += 1;
		if (s.time) acts[s.act](s.time);
		draw();
	}

	const stop = () => clearInterval(s.timer);
	function play(act, state) {
		stop();
		Object.assign(s, { act, time: 0 }, state);
		s.timer = setInterval(tick, 40);
	}

	// One still picture beside a page that is whole
	function settle() {
		stop();
		restore();
		Object.assign(s, { act: 'still', home: false, drops: [], shown: 1, at: measure() });
		place(false);
		draw();
	}

	// Follows the window, the theme and the pop-up: when that closes, everybody can see the show.
	function look() {
		if (!s) return;
		if (s.act === 'still') settle();
		else if (s.size !== `${pair.offsetWidth} ${pair.offsetHeight}`) {
			restore();
			s.at = measure();
			clear(true);
			place(Boolean(s.flight));
		}
		if (s.over && s.act === 'install' && popup.classList.contains('hidden')) play(s.mood, { out: 1, rise: 99, hide: 0, on: true });
	}

	function build() {
		s = { pen: document.createElement('canvas').getContext('2d'), act: 'still', moves: [] };
		s.pen.canvas.className = 'plunge';
		s.pen.canvas.setAttribute('aria-hidden', 'true');
		pour();
		picture.onload = picture.onerror = look;
		picture.src = '../../user_files/sprites/front_default/816.png';
		watchers = [new MutationObserver(look), new ResizeObserver(() => requestAnimationFrame(look))];
		[popup, document.body, document.documentElement].forEach((element) => watchers[0].observe(element, { attributeFilter: ['class', 'data-theme'] }));
		watchers[1].observe(pair);
	}

	window.updateAnimations['developer-plunge'] = ({ view, phase, percent }) => {
		const shown = ['source', 'current'].includes(view);
		if (!shown && s) {
			stop();
			restore();
			watchers.forEach((watcher) => watcher.disconnect());
			s.pen.canvas.remove();
			s = null;
		}
		if (!shown) return;
		const fresh = !s;
		if (fresh) build();
		const ended = phase === 'done' || phase === 'failed';
		s.mood = ended ? phase : 'idle';
		if (phase === 'installing' && !still.matches) {
			s.percent = percent || 0;
			if (s.act === 'install' && !s.over) return;
			settle();
			clear(fresh);
			play('install', { time: fresh ? 30 : 0, far: fresh ? goal() : START, bend: 0, speed: 0, step: 0, hop: 0, duck: 0, over: false, wet: 0, curl: 0, turn: [0, 0, 0] });
		} else if (ended && s.act !== 'still') {
			if (phase === 'done') s.percent = 100;
			s.over = true;
			setTimeout(look, 60);  // Without a pop-up it goes on at once.
		} else settle();
	};
})();
