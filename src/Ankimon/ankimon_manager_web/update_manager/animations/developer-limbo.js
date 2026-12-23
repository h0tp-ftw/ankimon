/* Developer: how low can the bar go? Nib and Nub hold it up in the middle of the rows and Limberto
   dances under it. Every tenth of an install it sinks a notch and he leans back further. */
(() => {
	'use strict';
	const TALL = 48;  // The stage, in its own pixels. Heights count up from its front edge.
	const BACK = 5;  // Where they stand: behind the bar, once it lies on the floor
	const BARS = [33, 30, 28, 25, 22, 20, 17, 14, 11, 9];  // Over BACK, one for each tenth
	const CRATES = [3, 3, 3, 2, 2, 1, 1, 1, 0, 0];  // Under each of the two
	const LAST = { done: 42, failed: 48 };  // How long each ending is, in ticks of 80 ms
	// A letter is a color with some black or white over it.
	const LOOKS = {
		v: ['--type-flying'], V: ['--type-flying', -0.3], u: ['--type-flying', 0.5], m: ['--type-ice'], M: ['--type-ice', 0.5], s: ['--type-psychic'], S: ['--type-psychic', 0.4],
		o: ['--type-fire'], O: ['--type-fire', -0.35], q: ['--type-fire', 0.45], t: ['--type-ground'], T: ['--type-ground', -0.45], r: ['--type-fighting', 0.15], R: ['--type-fighting', -0.2],
		W: ['white'], X: ['white', -0.22], K: ['black'], l: ['--line'], L: ['--line', -0.35], d: ['--text-muted'], D: ['--text-muted', 0.3], y: ['--type-electric'], g: ['--type-grass'],
	};
	const HEAD = ['...vvvvv....', '.vvvvvvvv...', '.vvvvvvvvv..', 'vvvvvvvvvvv.', 'vvvvvvvvvvvv', 'vvvvvvvvvvvv', 'vvvvvvvvvvv.', '.vvuuuuuuuu.', '...uuuuuu...'];
	const HOLDER = ['...ooooo...', '..ooooooo..', 'WWWWWWWWWWW', 'rrrrrrrrrrr', 'ooooooooooo', 'oooWWoooWWo', 'oooWKoooWKo', 'ooooooooooo', 'ooooqKKKqoo', '.oooqqqqqo.', '.OOO...OOO.'];
	const MOODS = {  // Other rows for the same face
		push: { 8: 'ooooWKWKWoo' }, cheer: { 7: 'ooooqKKKqoo', 8: 'ooooqKrKqoo' }, asleep: { 5: 'ooooooooooo', 6: 'oooKKoooKKo' },
		dizzy: { 5: 'oKoKoooKoKo', 6: 'ooKoooooKoo', 7: 'oKoKoooKoKo', 8: 'oooqqKqqooo' },
	};
	const CRATE = ['ttttttttttttt', 'tTTTTTTTTTttt', 'tTTTTTTTttTTt', 'tTTTTTttTTTTt', 'tTTTttTTTTTTt', 'tttTTTTTTTTTt', 'ttttttttttttt'];
	const SHOE = ['sss...', 'ssssS.', 'WWWWWW'];
	const GLOVES = [['W.W.W', 'W.W.W', 'WWWWW', '.WWW.'], ['.....', '.WW..', 'WWWWW', '.WWW.']];
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const popup = document.getElementById('update-modal');
	const beat = (tick, every = 6) => Math.floor(tick / every) % 2;
	const between = (from, to, part) => from + (to - from) * Math.min(1, Math.max(0, part));
	const arch = (part, high) => Math.round(high * Math.sin(between(0, Math.PI, part)));
	let stage = null;

	// ---------- Drawing: a figure is a heap of dots that gets its outline at the end ----------
	let ink = new Map();
	const dot = (x, y, letter) => ink.set(`${Math.round(x)},${Math.round(y)}`, letter);
	function box(x, y, wide, high, letter) {
		for (let part = 0; part < wide * high; part++) dot(x + part % wide, y + Math.floor(part / wide), letter);
	}
	function disc(x, y, wide, high, letter) {
		for (let dy = -6; dy <= 6; dy++) for (let dx = -6; dx <= 6; dx++) if ((dx / wide) ** 2 + (dy / high) ** 2 <= 1.08) dot(Math.round(x) + dx, Math.round(y) + dy, letter);
	}
	// A limb without bones, pulled towards a point between its ends
	function limb([ax, ay], [bx, by], [cx, cy], thick, thin, letter, band = letter) {
		for (let part = 0; part <= 1; part += 0.05) {
			const [a, b, c, wide] = [(1 - part) ** 2, 2 * part * (1 - part), part ** 2, between(thick, thin, part)];
			disc(a * ax + b * bx + c * cx, a * ay + b * by + c * cy, wide, wide, Math.floor(part * 9) % 3 === 2 ? band : letter);
		}
	}
	// A picture around its middle, turned and pressed flat
	function picture(rows, x, y, { turn = 0, flat = 1, flip = 1 } = {}) {
		const [sin, cos, wide, high] = [Math.sin(turn), Math.cos(turn), rows[0].length, rows.length];
		for (let dy = -8; dy <= 8; dy++) for (let dx = -8; dx <= 8; dx++) {
			const letter = rows[Math.floor(high / 2 + dx * sin - dy / flat * cos)]?.[Math.floor(wide / 2 + flip * (dx * cos + dy / flat * sin))];
			if (letter && letter !== '.') dot(x + dx, y + dy, letter);
		}
	}
	function paint(outlined = true) {
		const { brush, colors } = stage;
		const put = (x, y, letter, tone = LOOKS[letter][1]) => [[colors[letter], 1], [tone < 0 ? 'black' : 'white', Math.abs(tone || 0)]].forEach(([color, light]) => {
			brush.globalAlpha = light;
			brush.fillStyle = color;
			brush.fillRect(x, TALL - 1 - y, 1, 1);
		});
		const dots = [...ink].map(([place, letter]) => [...place.split(',').map(Number), letter]);
		if (outlined) dots.forEach(([x, y, letter]) => [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]].forEach((side) => { if (!ink.has(String(side))) put(...side, letter, -0.65); }));
		dots.forEach((each) => put(...each));
		ink = new Map();
	}
	const stamp = (...how) => { picture(...how); paint(); };
	const noodle = (...how) => { limb(...how); paint(); };

	// ---------- The cast ----------
	// `room` is what he has over his feet, `lean` goes from 0 (upright) to 1 (flat on his back).
	const leanUnder = (room) => between(0, 1, (30 - room) / 22);
	function limberto({ x, y = BACK, lean, room = 99, feet = [[3, 0], [-5, 0]], hands, face, tick = 0 }) {
		const [turn, sway] = [lean * 1.5, beat(tick) ? 1 : -1];
		const up = [-Math.sin(turn), Math.cos(turn)];
		const from = (point, along, ahead) => [point[0] + up[0] * along + up[1] * ahead, point[1] + up[1] * along - up[0] * ahead];
		const hip = [x - 3 * lean, y + 8 - 4 * lean];
		const neck = [hip[0] - 11 * Math.sin(turn * 0.85), hip[1] + 10.5 * Math.cos(turn * 0.95)];
		const spine = (part) => [between(hip[0], neck[0], part), between(hip[1], neck[1], part)];
		// Low under the bar his head is pressed as flat as it takes.
		const deep = 6 * Math.sin(turn) + 4.5 * Math.cos(turn);
		const flat = Math.min(1, (room - 1) / deep / 2);
		const skull = from(neck, 3.5, 1);
		skull[1] = Math.max(y + deep * flat, Math.min(skull[1], y + room - deep * flat));
		const leg = ([dx, dy], letter) => {
			const foot = [x + dx + 7 * lean, y + dy + 2];
			limb(hip, [Math.max(hip[0], foot[0]) + 3, Math.min(y + room, hip[1] + 3 * lean)], foot, 1.6, 1, letter);
			return () => { paint(); stamp(SHOE, foot[0] + 2, foot[1] - 1); };
		};
		const arm = ([ahead, high], letter, glove, outlined) => {
			const chest = spine(0.6);
			const hand = [chest[0] + ahead, Math.min(y + room - 2, Math.max(y + 1, chest[1] + high))];
			limb(chest, [chest[0] + ahead * 0.6, Math.min(chest[1], hand[1]) - 2], hand, 1, 1, letter);
			paint(outlined);
			disc(...hand, 1.4, 1.4, glove);
			paint();
		};
		const reach = hands || [[between(8, 10, lean), between(3 + 2 * sway, 5 + sway, lean)], [between(-8, -4, lean), -2 * sway - 4 * lean]];
		// The tail is a third leg: the further he leans, the more he sits on it.
		noodle(hip, [hip[0] - 7, y - 1], [hip[0] - 13 + 2 * lean, y + 5 - 4 * lean + sway * (1 - lean)], 2, 0.6, 'v', 'V');
		leg(feet[1], 'V')();
		arm(reach[1], 'V', 'X');
		[-0.8, 0, 0.8].forEach((fan) => {
			const root = from(skull, 3.5, -1 - fan);
			const tip = from(root, 5 - Math.abs(fan), -1 - fan * 5 + sway * 0.7);
			limb(root, from(root, 3, -fan * 2), [tip[0], Math.min(tip[1], y + room)], 1.2, 0.8, 'm', 'M');
		});
		paint();
		const shoe = leg(feet[0], 'v');
		limb(hip, [spine(0.5)[0] + 1.5 * lean, spine(0.5)[1] + lean], neck, 3, 2.3, 'v');
		for (let part = 0.1; part < 0.9; part += 0.1) box(spine(part)[0] + up[1] * 1.5, spine(part)[1] + 1.5 * lean, 2, 1, 'u');
		shoe();
		stamp(HEAD, ...skull, { turn, flat });
		// The face turns with the head, but its dots stay whole.
		const on = (along, ahead) => from(skull, along, ahead).map((at, axis) => Math.round(axis ? skull[1] + (at - skull[1]) * flat : at));
		const [ex, ey] = on(1, 1);
		const [shock, think, low] = [face === 'shock', face === 'think', lean >= 0.7];
		if (face === 'shut') box(ex - 1, ey, 3, 1, 'K');
		else {
			box(ex - 1, ey - 1, 3, 3, 'W');
			box(ex + (!shock && !low), ey - (lean < 0.35 && !face), shock || low ? 1 : 2, 2, 'K');
			if (think) box(ex - 1, ey + 1, 3, 1, 'V');
		}
		if (shock) disc(...on(-2, 4), 1, 1, 'K');
		else for (let tooth = think ? 3 : -1; tooth < 6; tooth++) dot(...on(-2, tooth), face === 'strain' && tooth % 2 ? 'W' : 'K');
		if (!face) [1, 2, 3].forEach((tongue) => dot(...on(-3, tongue), 'r'));
		box(...on(-1.4, -3), 2, 1, 's');
		[-2, -1, 0, 1, 2].forEach((flower) => dot(...from(neck, Math.abs(flower) > 1 ? -1 : -2, flower * 1.3), flower % 2 ? 'W' : 's'));  // A garland
		paint(false);
		arm(reach[0], 'v', 'W', lean < 0.6);
	}
	// Nib (side -1) or Nub (side 1). `hold` is how high the bar is over their feet.
	function holder({ x, y, side, hold = null, cheer = false, mood, squat = 0, turn = 0, tick = 0 }) {
		const rows = HOLDER.map((row, index) => MOODS[mood]?.[index] || row).filter((row, index) => !(squat > 0 && index === 4) && !(squat > 1 && index === 9));
		const arm = (shoulder, hand) => {
			limb([x + shoulder, y + 5], [x + (shoulder + hand[0]) / 2 + Math.sign(hand[0]), y + 4], [x + hand[0], y + hand[1]], 0.6, 0.6, 'o');
			disc(x + hand[0], y + hand[1], 1, 1, 'q');
			paint();
		};
		if (hold !== null) arm(-side * 3, [-side * 10, hold]);
		if (!turn) {
			const tip = [x + side * (2 + beat(tick)), y + rows.length + 2];
			limb([x, y + rows.length], [x, tip[1]], tip, 0.5, 0.5, 'o');
			disc(...tip, 1, 1, 'm');
		}
		stamp(rows, x, y + (rows.length >> 1), { turn, flip: -side });
		if (hold !== null) arm(-side * 6, [-side * 7, hold]);
		else if (!turn) [-1, 1].forEach((hand) => arm(hand * 6, cheer ? [hand * 8, 11 + hand * (beat(tick, 2) ? 1 : -1)] : [hand * 6, 2]));
	}
	const crate = (x, y, turn = 0) => stamp(CRATE, x, y + 3, { turn });
	function pole(from, to, low, lower = low) {
		for (let x = from; x <= to; x++) {
			const [y, pale] = [between(low, lower, (x - from) / (to - from)), Math.floor((x - from) / 5) % 2];
			dot(x, y + 1, pale ? 'W' : 'r');
			dot(x, y, pale ? 'X' : 'R');
		}
		paint();
	}
	function dust(mid, puffs, size) {
		for (let puff = 0; puff < puffs && size > 0; puff++) disc(mid + puff * 17 % 56 - 28 + (puff % 2 ? 2 : -2) * (6 - size), 4 + puff * 7 % 15, size, size * 0.8, puff % 2 ? 'D' : 'd');
		paint();
	}

	// ---------- The scene ----------
	function draw() {
		const { brush, wide, act, tick, bar, notch, lean, jolt, canvas } = stage;
		const [style, mid, done, failed] = [getComputedStyle(canvas), wide >> 1, act === 'done', act === 'failed'];
		stage.colors = Object.fromEntries(Object.entries(LOOKS).map(([letter, [color]]) => [letter, style.getPropertyValue(color).trim() || color]));
		brush.clearRect(0, 0, wide, TALL);
		const span = Math.min(56, mid - 12);
		const ends = [mid - span + 7, mid + span - 7];
		const each = (does) => [-1, 1].forEach((side) => does(side, mid + side * span));
		// One row of tiles behind the bar and one in front of it, and a light for every notch
		const lit = act === 'idle' || (failed && tick > 10) ? 0 : done ? 10 : notch + 1;
		const wire = (x) => TALL - 1 - Math.round(3 * Math.sin((x * 3 / wide % 1) * Math.PI));
		for (let x = 0; x < wide; x++) {
			for (let y = 0; y < 6; y++) dot(x, y, (Math.floor((x + y) / 9) + (y < 3)) % 2 ? 'l' : 'L');
			dot(x, wire(x), 'l');
		}
		for (let bulb = 0; bulb < 10; bulb++) {
			const x = Math.round((bulb + 0.5) * wide / 10);
			box(x, wire(x) - 3, 2, 3, bulb < lit ? 'symg'[bulb % 4] : 'L');
			if (bulb < lit && (bulb + beat(tick)) % 2) dot(x, wire(x) - 2, 'W');
		}
		paint(false);
		if (act === 'idle') {
			each((side, x) => { crate(x + side * 14, BACK); holder({ x, y: BACK - 1, side, squat: 1, mood: stage.asleep && 'asleep' }); });
			return pole(...ends, 2);
		}
		if (failed && tick > 11) return pile(mid);
		const crates = act === 'dance' ? Math.min(CRATES[notch], tick >> 1) : CRATES[notch];
		const [low, free, party] = [done ? between(bar, -2, (tick - 1) / 5) : bar, done && tick > 4, done && tick > 26];
		const tug = failed ? between(0, 1, (tick - 5) / 6) : 0;
		each((side, x) => {
			for (let count = 0; count < crates; count++) crate(x + count % 2 * side + side * tug * 6 * count, BACK + count * 7, tug * side * count * -0.5);
			const base = BACK + crates * 7;
			const hop = party && tick < LAST.done ? [0, 3, 4, 3, 0, 0][(tick + side + 1) % 6] : 0;
			holder({
				x: x - side * tug * 16, y: base + hop + arch(tug, 6) - tug * crates * 5, side, tick, cheer: party, hold: free ? null : low + BACK - base + 1,
				squat: free ? 0 : (jolt > 1) + (notch > 7), mood: failed ? 'dizzy' : party ? 'cheer' : !free && (notch > 5 || jolt) ? 'push' : '',
			});
		});
		stage.pops.forEach((age) => each((side, x) => crate(x + side * (4 + age * 5), BACK + Math.max(0, 5 * age - age * age), side * age * 0.5)));
		if (done) return finale(mid, ends, low);
		if (failed) {
			// Up too early: the crest takes the bar with it.
			const high = bar + between(0, 5, tick / 3);
			const mark = [mid + stage.x + 14, Math.min(34, bar + 12)];
			limberto({ x: mid + stage.x - tug * 5, y: BACK + Math.max(0, high - 31), lean: Math.max(leanUnder(high), tug * 0.9), face: 'shock', hands: [[7, 5], [-6, 3]] });
			pole(ends[0] + tug * 12, ends[1] - tug * 8, BACK + bar * (1 - tug * 0.9) + 2, BACK + bar * (1 - tug * 0.3) + 2);
			if (tick > 1 && tick < 9) { box(...mark, 2, 5, 's'); box(mark[0], mark[1] - 3, 2, 2, 's'); paint(); }
			return dust(mid, (tick - 6) * 2, 6);
		}
		// In from the left, then forwards and backwards on small steps
		const stroll = 12 - Math.abs((tick + 12) % 48 - 24);
		const lift = [0, 1, 2, 2, 1, 0][tick % 6];
		stage.x = Math.round(6 * lean + stroll * between(1, 0.6, lean) - Math.max(0, 14 - tick) * 6);
		limberto({
			x: mid + stage.x, lean, room: bar - 2, tick, face: jolt ? 'shock' : lean > 0.6 ? 'strain' : '',
			feet: beat(tick) ? [[3, 0], [-5, lift]] : [[3 + (lift > 0), lift], [-5, 0]],
		});
		pole(...ends, bar + BACK);
		if (lean > 0.6 && tick % 12 < 8) { box(mid + stage.x - 24 - tick % 12, BACK + 7 - tick % 4, 1, 2, 'm'); paint(false); }  // Sweat
	}
	// The bar can't go lower than the floor. He thinks about that, and then he just walks.
	function finale(mid, ends, low) {
		const { tick, lean } = stage;
		const x = mid + (stage.x ?? 6);
		if (tick < 21) {
			limberto({ x, lean: between(Math.min(lean, 0.85), 0, (tick - 14) / 5), face: tick < 15 ? 'think' : '', room: tick < 5 ? low + 12 : 99 });
			for (let mark = 0; mark < Math.min(3, (tick - 5) >> 1) && tick < 15; mark++) box(x - 21 + mark * 5, BACK + 20, 2, 2, 'W');
			return pole(...ends, low + BACK);
		}
		pole(...ends, 3);
		const [first, second, party] = [between(0, 1, (tick - 20) / 4), between(0, 1, (tick - 23) / 4), tick > 27];
		limberto({
			x: x + Math.round(4 * first), y: BACK - Math.round(5 * second) + (party && tick < LAST.done ? [0, 0, 1, 2, 1, 0][tick % 6] : 0), lean: 0, tick: party ? tick : 0,
			feet: party ? undefined : [[3 + arch(first, 3), arch(first, 9) - Math.round(5 * first * (1 - second))], [-5, arch(second, 5)]],
			hands: party ? [[9, 10], [-9, 10]] : [[8, -3], [-8, -3]], face: party ? '' : 'shut',
		});
		for (let bit = 0; party && tick < LAST.done && bit < 26; bit++) dot(ends[0] + bit * 37 % 98 + (tick + bit) % 3, Math.max(1, 44 - bit * 11 % 26 - (tick - 27) * (1.6 + bit % 3 * 0.6)), 'symg'[bit % 4]);
		paint(false);
	}
	// Everybody in one heap, and one hand that still has the rhythm
	function pile(mid) {
		const { tick } = stage;
		const [up, snap] = [between(0, 16, (tick - 16) / 3), tick > 18 ? beat(tick, 4) : 0];
		noodle([mid - 10, 6], [mid - 24, 9], [mid - 32, 4], 2, 0.6, 'v', 'V');
		noodle([mid - 2, 12], [mid - 7, 14 + up / 2], [mid - 3 + snap, 12 + up], 1, 1, 'v');
		stamp(GLOVES[snap], mid - 3 + snap, 14 + up);
		crate(mid + 3, 11, -0.35);
		holder({ x: mid - 15, y: 5, side: -1, mood: 'dizzy', turn: Math.PI });
		crate(mid + 18, 6, 0.6);
		crate(mid - 1, 4, 0.1);
		holder({ x: mid + 24, y: 4, side: 1, mood: 'dizzy', turn: -Math.PI / 2 });
		[33, 40].forEach((shoe) => stamp(SHOE, mid + shoe, 7, { turn: Math.PI / 2 }));
		pole(mid - 36, mid + 34, 3, 17);
		if (snap) [[5, 3], [6, 0], [-5, 3], [-6, 0], [0, 6]].forEach(([x, y]) => dot(mid - 2 + x, 15 + up + y, 'y'));
		paint(false);
		dust(mid, 14, 17 - tick);
	}

	// ---------- Time ----------
	function step() {
		stage.tick++;
		stage.pops = stage.pops.map((age) => age + 1).filter((age) => age < 9);
		if (stage.act === 'dance') {
			const way = BARS[stage.notch] - stage.bar;
			stage.bar += Math.sign(way) * Math.min(Math.abs(way), way > 0 ? 5 : Math.max(1, Math.ceil(-way / 3)));
			stage.jolt = Math.max(0, stage.jolt - 1);
			const bend = leanUnder(stage.bar - 2 - beat(stage.tick, 3)) - stage.lean;
			stage.lean += Math.sign(bend) * Math.min(Math.abs(bend), 0.2);
		} else if (stage.act === 'failed' && stage.tick === 11) {
			document.querySelectorAll('#update-dialogue, .side').forEach((part) => part.animate({ translate: ['0 0', '0 4px', '0 -2px', '0 2px', '0 0'], easing: 'steps(1)' }, 400));
		}
		if (stage.tick >= LAST[stage.act]) finish();
		else draw();
	}
	const rest = () => { stage.timer = clearInterval(stage.timer); };
	const run = () => { stage.timer ||= setInterval(step, 80); };
	function finish() {
		rest();
		stage.tick = LAST[stage.act];
		stage.canvas.classList.remove('limbo-live');
		draw();
	}
	// The result opens a pop-up. The ending waits until it is closed.
	function perform() {
		if (!stage?.waiting || !popup.classList.contains('hidden')) return;
		Object.assign(stage, { act: stage.waiting, tick: 0, jolt: 0, pops: [], waiting: null });
		if (still.matches) finish();
		else run();
	}

	// ---------- The page ----------
	const changed = new MutationObserver(() => { perform(); draw(); });
	const sized = new ResizeObserver(() => settle());
	function settle() {
		// In the free middle of the rows, or in the panel above when the rows are out of sight
		// (a guest gets the lower edge of the window there, because its panel is only two lines high).
		const host = !stage.guest && matchMedia('(max-width: 535px)').matches ? document.querySelector('.side:not(.offer)') : document.getElementById(stage.guest ? 'channel-row' : 'warning-row').parentElement;
		if (stage.canvas.parentElement !== host) host.append(stage.canvas);
		const { clientWidth, clientHeight } = stage.canvas;
		stage.canvas.width = stage.wide = Math.max(90, Math.min(200, Math.floor(clientWidth / (clientHeight / TALL || 2))));
		draw();
	}
	window.updateAnimations['developer-limbo'] = ({ view, section = 'developer', phase, percent }) => {
		if (!['source', 'current'].includes(view) || phase === 'loading') {
			if (!stage) return;
			rest();
			sized.disconnect();
			changed.disconnect();
			stage.canvas.remove();
			stage = null;
			return;
		}
		const fresh = !stage;
		if (fresh) {
			const canvas = Object.assign(document.createElement('canvas'), { className: 'limbo', height: TALL, ariaHidden: 'true' });
			stage = { canvas, brush: canvas.getContext('2d'), act: 'idle', pops: [], timer: 0, guest: section !== 'developer' };
			sized.observe(document.querySelector('.update-content'));
			changed.observe(popup, { attributeFilter: ['class'] });
			changed.observe(document.documentElement, { attributeFilter: ['data-theme'] });
		}
		if (phase === 'installing') {
			const notch = Math.min(9, Math.floor((percent || 0) / 10));
			if (stage.act !== 'dance') Object.assign(stage, { act: 'dance', tick: 0, notch, bar: 1, lean: 0, jolt: 0, waiting: null });
			else if (notch > stage.notch) {
				if (CRATES[notch] < CRATES[stage.notch]) stage.pops.push(0);
				Object.assign(stage, { notch, jolt: 4 });
			}
			if (fresh || still.matches) Object.assign(stage, { tick: 20, bar: BARS[notch], lean: leanUnder(BARS[notch] - 2), jolt: 0, pops: [] });
			stage.canvas.classList.add('limbo-live');
			if (!still.matches) run();
		} else if (phase === 'done' || phase === 'failed') {
			if (phase === 'done' || fresh) Object.assign(stage, { notch: 9, bar: BARS[9], lean: 1, jolt: 0 });
			if (fresh) Object.assign(stage, { act: phase, tick: LAST[phase] });
			else if (stage.act !== phase && !stage.waiting) {
				rest();
				stage.waiting = phase;
				setTimeout(perform, 50);
			}
		} else {
			rest();
			Object.assign(stage, { act: 'idle', tick: 0, waiting: null, asleep: phase === 'same' });
			stage.canvas.classList.remove('limbo-live');
		}
		settle();
	};
})();
