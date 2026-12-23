// Developer: the page is only scenery. It swings round, and on its plywood back Timburr hammers
// in one nail for every tenth of the install. Nobody checked how long the nails are. In the end
// the page is ajar like a door, there is still a light on behind it, and Timburr sleeps beside the gap.
(() => {
	'use strict';
	// Drawn at half size, so one pixel of the picture is 2px. A slash starts a new row.
	const HEAD = '..kkkkkkk/kkksssssskk/kwwwwwwwsssk/ksssssssssssk/kddddddkddsssk/kkkkkkkk.kkdsk/...........kkk';
	const STICK = '//////....krrk/....krrk/....krrk/....krrk/....krrk/....krrk/....kkkk';
	const STUMP = '//....b.g/....gbkb/....krrk/....krrk/....krrk/....krrk/....krrk/....krrk/....krrk/....krrk/....kkkk';
	const POINT = '..g...b/.g.bb.g/..kkkkkk/b.kwwwwwwkkk/.bkssssssssswk/g.kddddddkkk/..kkkkkkk/.b.gb.g/...g..b';
	const FLAT = '..g..b/.gkkk.g/.kwwsk/gkwssdkb/.ksddk/.gkkk.b/..b..g';
	const CROSS = 'w....w/.w..w/..ww/..ww/.w..w/w....w';
	const BURST = 'w...w...w/.w..w..w///ww.....ww///.w..w..w/w...w...w';
	const EYE = '..kkkkk/.kwwwwwk/kwwwwwwwk/kwwwwwwwk/kwkkwwwwk/kwkkwwwwk/kwwwwwwwk/kwwwwwwwk/.kwwwwwk/..kkkkk';
	const ALARM = 'kkkk/krrk/krrk/krrk/krrk/kkkk/krrk/kkkk';
	const DOTS = 'kkkk.kkkk.kkkk/kwwk.kwwk.kwwk/kwwk.kwwk.kwwk/kkkk.kkkk.kkkk';
	const INK = { k: 'black', w: 'white', s: '--type-steel', d: '--line-hover', r: '--type-fighting', g: '--type-ground', b: '--type-dark', n: '--type-normal' };
	// What each nail goes through, and how far along it. The last one finds a round letter of the title by itself.
	const SPOTS = [['#warning-row, #channel-row', 0.4], ['#token-row, #branch-snooze-row', 0.68], ['.offer .side-foot', 0.5], ['.source-details, #installed-from', 0.55], ['.offer .custom-select, .offer .side-name', 0.8],
		['#pair-arrow', 0.4], ['#installed-version', 0.12], ['.offer .px-badge', 0.4], ['#github-link', 0.55], ['#section-title, #section-select']];
	const LOW = 0.35;  // The lamp in the end
	const LONG = 11;  // How far a nail sticks out before the first blow
	const HANDS = { up: [6, 9], down: [6, 21], high: [15, 0] };  // From where the hammer lands
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [app, main] = ['.app-container', '.main-content'].map((selector) => document.querySelector(selector));
	const popup = document.getElementById('update-modal');
	// A copy of the first picture, because his arm has to move and the rest must not
	const sprite = document.createElement('canvas');
	const timburr = Object.assign(new Image(), { src: '../../user_files/sprites/front_default_gif/532.gif', onload: () => sprite.getContext('2d').drawImage(timburr, 0, 0) });
	let [set, shown, timer, pen] = [null, {}, 0, null];
	const [resized, seen] = [new ResizeObserver(() => requestAnimationFrame(() => set && measure())), new MutationObserver(() => look())];
	// Other colors, or sprites that come or go
	const looks = () => document.documentElement.dataset.theme + document.body.classList.contains('ankimon-sprites-hidden');
	const repaint = new MutationObserver(() => {
		if (set.looks === looks()) return;
		set.size = '';
		measure();
	});
	const visible = (selector) => [...main.querySelectorAll(selector)].filter((element) => element.offsetWidth);

	function box(ink, x, y, w, h, alpha = 1) {
		Object.assign(pen, { globalAlpha: alpha, fillStyle: set.ink[ink] });
		pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
	}
	const stamp = (art, x, y, alpha) => art.split('/').forEach((row, down) => [...row].forEach((ink, across) => { if (ink !== '.') box(ink, x + across, y + down, 1, 1, alpha); }));
	const at = (x, y, way, paint) => { pen.save(); pen.translate(Math.round(x), Math.round(y)); pen.scale(way, 1); paint(); pen.restore(); };

	// ---------- The back of the page ----------
	function drawWood() {
		pen = set.wood.getContext('2d');
		const { edge, wood: { width: W, height: H } } = set;
		const dark = document.documentElement.dataset.theme === 'light' ? 0 : 0.3;
		let seed = 11;  // The same grain every time
		const any = (from, to) => Math.round(from + (seed = seed * 16807 % 2147483647) / 2147483647 * (to - from));
		const timber = (x, y, w, h) => {
			box('k', x + 2, y + 3, w, h, 0.35); box('b', x, y, w, h); box('g', x, y, w, h, 0.7 - dark);
			for (let n = 0; n < (w + h) / 18; n += 1) box('k', x + any(0, w - 3), y + any(1, h - 2), w > h ? any(9, 40) : 1, w > h ? 1 : any(9, 40), 0.16);
			box('w', x, y, w, 1, 0.3); box('w', x, y, 1, h, 0.3); box('k', x, y + h - 1, w, 1, 0.6); box('k', x + w - 1, y, 1, h, 0.6);
		};
		box('b', 0, 0, W, H); box('g', 0, 0, W, H, 0.5 - dark); box('k', 0, 0, W, H, dark * 0.7);
		for (let y = 0; y < H; y += 97) {
			for (let x = y % 2 * -70; x < W; x += 158) { box('k', x, y, 158, 97, any(0, 14) / 100); box('k', x, y, 158, 1, 0.5); box('k', x, y, 1, 97, 0.5); }
		}
		for (let y = 3; y < H; y += any(2, 5)) {
			for (let x = any(0, 40); x < W; x += any(20, 90)) box(any(0, 3) ? 'k' : 'w', x, y + any(0, 2), any(8, 60), 1, 0.1);
		}
		// Two braces run from the dialogue box to the floor.
		const { offsetTop, offsetHeight } = visible('#update-dialogue')[0];
		const [top, floor] = [Math.round((offsetTop + offsetHeight / 2) / 2), H - 13];
		for (let y = top; y < floor; y += 1) {
			const x = Math.round((y - top) / (floor - top) * (W / 2 - 40));
			[x, W - x - 13].forEach((left) => { box('k', left + 14, y + 2, 4, 1, 0.3); box('b', left, y, 14, 1); box('g', left, y, 14, 1, 0.64 - dark); box('k', left + 13, y, 1, 1, 0.6); });
		}
		timber(0, 0, W, 7); timber(0, floor, W, 13); timber(0, 0, edge, H); timber(W - edge, 0, edge, H);
		// Sandbags, so that it doesn't fall over
		[edge + 23, W - edge - 23].forEach((middle) => [10, 8, 5, 5, 15, 23, 28, 31, 33, 34, 34, 34, 34, 33, 31].forEach((wide, row) => {
			box('k', middle - wide / 2 - 1, H - 20 + row, wide + 2, 2); box([2, 3].includes(row) ? 'r' : 'n', middle - wide / 2, H - 20 + row, wide, 1);
			box('k', middle + wide / 5, H - 20 + row, wide * 0.3, 1, 0.3);
		}));
	}

	// ---------- Nails and Timburr ----------
	const place = (index) => (set.back ? set.act.width - set.nails[index].x : set.nails[index].x);
	const side = (index) => (place(index) + 74 < set.act.width ? 1 : -1);  // He stands where there is room.
	const out = (index) => Math.round(!set.back ? (set.nails[index].flat ? 0 : 9) : LONG * Math.max(0, Math.min(1, 1 + index - set.driven / 10)));
	const station = (index) => ({ x: place(index) + side(index) * (out(index) + 2), y: set.nails[index].y, way: side(index) });

	function drawNail(index) {
		const long = out(index);
		if (!set.back) return stamp(long ? POINT : FLAT, -4, long ? -4 : -3);
		if (long === LONG && index !== set.at) return stamp(CROSS, -3, -3, 0.75);
		if (!long) [[-5, -3], [4, -4], [-4, 4], [5, 4]].forEach(([x, y]) => box('k', x, y, 2, 1, 0.6));
		box('k', 0, 2, long + 3, 3, 0.35); box('k', -1, -2, long + 2, 4); box('s', 0, -1, long, 1); box('d', 0, 0, long, 1);
		box('k', long - 1, -4, 4, 8); box('s', long, -3, 2, 6); box('w', long, -3, 1, 3);
	}

	// Without his picture, somebody under a cardboard box does the work.
	function drawBox({ arm, eye, down }) {
		const [handX, handY] = [HANDS[arm][0] - 4, HANDS[arm][1] + 18 + down];
		[18, 36].forEach((x) => { box('k', x, 54, 12, 7); box('r', x + 1, 55, 10, 5); });
		box('k', 12, 8 + down, 44, 48); box('b', 13, 9 + down, 42, 46); box('g', 13, 9 + down, 42, 46, 0.72);
		box('w', 13, 9 + down, 42, 1, 0.5); box('k', 45, 9 + down, 10, 46, 0.2); box('w', 29, 9 + down, 8, 7, 0.4);
		stamp('..k/..k/..k/kkkkk/.kkk/..k', 46, 44 + down, 0.6);  // This way up
		box('k', 15, 17 + down, 26, 11);
		const tall = { shut: 1, wide: 9 }[eye] || 6;
		[18, 30].forEach((x) => { box('w', x, 18 + down + (9 - tall) / 2, 7, tall); if (tall > 1) box('k', x + 1, 21 + down, 3, 3); });
		[['k', 7], ['r', 5]].forEach(([ink, size]) => {
			for (let part = 0; part <= 8; part += 1) box(ink, 18 + (handX - 18) * part / 8 - size / 2, 36 + down + (handY - 36 - down) * part / 8 - size / 2, size, size);
		});
		box('k', handX - 4, handY - 4, 9, 8); box('w', handX - 3, handY - 3, 7, 6);
	}

	// Drawn from where the hammer lands, looking to the left
	function drawCrew({ y: top, arm, eye, down = 0, over, tool = [HEAD, STICK] }) {
		const [handX, handY] = HANDS[arm];
		const here = timburr.naturalWidth && !document.body.classList.contains('ankimon-sprites-hidden');
		if (set.back) {
			[9, 66].forEach((x) => {
				box('k', x - 1, -999, 4, 1041); box('n', x, -999, 2, 1041);
				for (let row = -Math.round(top); row < 42; row += 4) box('k', x + (row & 4 ? 1 : 0), row, 1, 2, 0.4);
			});
			box('k', 0, 42, 76, 8); box('b', 1, 43, 74, 6); box('g', 1, 43, 74, 6, 0.6); box('w', 1, 43, 74, 1, 0.4); box('k', 1, 47, 74, 2, 0.3);
		}
		at(4, -18, 1, () => {
			const copy = (x, y, w, h, toX = x, toY = y, toW = w, toH = h) => pen.drawImage(sprite, x, y, w, h, toX, toY, toW, toH);
			if (here) {
				Object.assign(pen, { imageSmoothingEnabled: false, globalAlpha: 1 });
				copy(0, 42, 60, 19); copy(16, 0, 44, 42, 16, down); copy(0, 0, 16, 29, 0, down);
				if (eye) copy(26, 5, 9, 6, 22, 14 + down, 11, 12);
				if (eye === 'shut') box('k', 24, 21 + down, 8, 1);
				if (eye === 'wide') stamp(EYE, 22, 15);
				at(17, 33 + down, 1, () => {
					if (arm === 'up') pen.scale(1, -1);
					if (arm === 'high') pen.rotate(Math.PI / 2);
					copy(0, 29, 17, 13, -17, -4);
				});
			} else drawBox({ arm, eye, down });
			if (over) stamp(over, over === ALARM && here ? 1 : 14, over === ALARM ? -5 : -11);
		});
		tool.forEach((part) => stamp(part, handX - 6, handY - 12 + down));
	}

	// The page is a door: its outer edge is a little shorter, and behind it is the curtain in the light of a lamp.
	function drawGap() {
		const { wood: { width: W, height: H }, gap, lamp } = set;
		const left = W - gap;
		[3, 2, 1].forEach((deep, step) => [0, H - deep].forEach((y) => box('k', left - 33 - step * 30, y, 30, deep, 0.3)));
		box('k', left, 0, gap, H, 0.55);
		for (let x = left; x < W; x += 1) box('r', x, 0, 1, H, [0.5, 0.36, 0.2, 0.1, 0.24, 0.4][(x - left) % 6]);
		for (let step = 0; step < 8; step += 1) box('g', left, H * step / 9, gap, H - H * step / 9, lamp * 0.13);
		[['b', 1], ['n', 0.8], ['b', 1]].forEach(([ink, alpha], x) => box(ink, left - 3 + x, 0, 1, H, alpha));
	}

	function draw() {
		const { act, wood, crew } = set;
		pen = act.getContext('2d');
		pen.clearRect(0, 0, act.width, act.height);
		pen.save();
		pen.scale(act.width / wood.width, act.width / wood.width);
		if (main.classList.contains('page-ajar')) drawGap();
		pen.restore();
		if (set.nailed) set.nails.forEach((nail, index) => at(place(index), nail.y + nail.drop, side(index), () => drawNail(index)));
		if (crew) at(crew.x, crew.y, crew.way, () => drawCrew(crew));
		set.bits.forEach(({ art, x, y, turn = 0 }) => at(x, y, 1, () => { pen.rotate(turn * Math.PI / 2); stamp(art, -5, -4); }));
	}

	// ---------- The show ----------
	// Each step of a generator is one picture. Only one of them runs at a time.
	function run(script, pace) {
		clearTimeout(timer);
		const next = () => {
			set.bits = set.bits.filter((bit) => { bit.x += bit.fast[0]; bit.y += bit.fast[1]; bit.fast[1] += bit.pull; return bit.left-- > 0; });
			const { done } = script.next();
			draw();
			if (!done || set.bits.length) timer = setTimeout(next, pace);
		};
		next();
	}
	const pose = (arm, eye = '', down = 0) => Object.assign(set.crew, { arm, eye, down });
	const turnTo = (back, ajar = false) => {
		set.back = main.classList.toggle('page-back', back);
		main.classList.toggle('page-ajar', ajar);
	};
	function* rest(steps) { while (steps--) yield; }

	function* swing(back, angles = [8, 26, 50, 76, 104, 132, 160, 187, 177]) {
		main.classList.add('page-swings');
		for (const angle of angles) {
			if (angle > 90 && set.back !== back) { turnTo(back, !back); set.crew = null; }
			if (!back) app.style.setProperty('--dusk', Math.max(0.25, angle / 120 - 0.5).toFixed(2));
			main.style.transform = `perspective(1500px) translateZ(${Math.round(Math.sin(angle / 57.3) * main.offsetWidth / -4)}px) rotateY(${angle + (back ? 0 : 180)}deg)`;
			yield;
		}
		main.style.transform = '';
		main.classList.remove('page-swings');
		app.style.removeProperty('--dusk');
	}

	function* travel(index, steps, hop = 0) {
		const [{ x, y }, goal] = [set.crew, station(index)];
		pose(hop ? 'high' : 'down').way = goal.way;
		for (let step = 1; step <= steps; step += 1) {
			Object.assign(set.crew, { x: x + (goal.x - x) * step / steps, y: y + (goal.y - y) * step / steps - (step < steps ? hop : 0) });
			yield;
		}
	}

	function land(index) {
		const { x, y } = Object.assign(pose('up', 'shut', 1), station(index));
		set.bits.push({ art: BURST, x, y, left: 1, fast: [0, 0], pull: 0 }, ...[[-3, -3], [-1, -5], [2, -4]].map((fast) => ({ art: 'gg/gg', x, y, left: 7, fast, pull: 1 })));
	}

	function* install() {
		yield* swing(true);
		set.nailed = true;
		for (let wait = 0; set.driven < 100; wait += 1) {
			const index = Math.floor(set.driven / 10);
			const quick = set.goal - set.driven > 8;
			if (set.at !== index) {
				set.crew ||= { x: station(index).x, y: -70 };
				yield* travel(index, quick ? 2 : 6);
				set.at = index;
			} else if (set.goal > set.driven) {
				pose('high');
				yield* rest(quick ? 1 : 3);
				set.driven = Math.min(set.goal, index * 10 + 10);
				land(index);
				yield* rest(quick ? 1 : 3);
			} else {
				// Nothing new to hammer in: he takes aim, taps the nail and blinks.
				pose(wait % 18 > 13 ? 'up' : 'down', wait % 31 > 28 ? 'shut' : '', wait % 18 === 15 ? 1 : 0);
				yield;
			}
		}
		if (set.crew) pose('high');  // Nobody came if every nail was in already.
	}

	// The page swings to the front again, slowly and heavily, while the light on the curtain goes down.
	function* leave() {
		set.lamp = 1;
		yield* swing(false, [...Array(42).keys()].map((step) => (step < 12 ? 90 * (step / 12) ** 1.6 : 180 - Math.acos(1 - ((42 - step) / 31) ** 1.5) * 57.3)));
	}

	// He comes in through the gap and sits down beside it, and the lamp behind it burns down.
	function* nap(tool, awake) {
		set.nailed = false;
		const seat = findSeat();
		if (!seat) set.crew = null;
		else {
			set.crew = { ...seat, tool, arm: 'down' };
			for (let step = 9; step >= 0; step -= 1) { Object.assign(set.crew, { x: seat.x + step * 7, y: seat.y - step % 2 * 3 }); yield; }
		}
		for (let step = 0; step < 29; step += 1) {
			set.lamp = Math.max(LOW, 1 - Math.floor(step / 3) * 0.1);
			const sleeps = !awake && step > 13;
			if (seat) pose('down', [6, 7, 10, 11].includes(step) || (sleeps && (step < 21 || step > 26)) ? 'shut' : '', sleeps ? 1 : 0).over = awake && step > 13 && DOTS;
			yield;
		}
	}

	function* finish() {
		set.driven = 100;
		yield* leave();
		yield* rest(4);
		// He leans round the edge to see how it looks.
		set.crew = { x: set.act.width + 8, y: set.act.height * 0.3, way: 1, arm: 'down' };
		for (let step = 0; step < 3; step += 1) { set.crew.x -= 16; yield; }
		yield* rest(2);
		pose('down', 'wide').over = ALARM;
		yield* rest(6);
		set.crew.over = '';
		for (const index of [...Array(9).keys()].sort((one, other) => set.nails[other].x - set.nails[one].x).concat(9)) {
			yield* travel(index, 2, 9);
			set.nails[index].flat = true;
			land(index);
			yield;
		}
		// The last blow shakes the page, and what is left of the nails falls off.
		for (let step = 0; step < 10; step += 1) {
			main.style.transform = step < 2 ? 'translateY(4px)' : '';
			set.nails.forEach((nail, index) => { nail.drop = 3 * Math.max(0, step - index % 3) ** 2; });
			if (step > 3) pose('down').y += (step - 4) ** 2 * 5 - 8;
			yield;
		}
		yield* nap();
		settle();
	}

	function* giveUp() {
		const { crew, act: { width } } = set;
		if (crew) {
			pose('high');
			yield* rest(3);
			// The head comes off over his shoulder and leaves on the far side.
			crew.tool = [STUMP];
			const way = crew.x < width / 2 ? 1 : -1;
			const head = { art: HEAD, x: crew.x + 14 * crew.way, y: crew.y - 8, left: 24, fast: [way * width / 30, -9], pull: 0.9, turn: 0 };
			set.bits.push(head);
			for (let step = 0; step < 24; step += 1) {
				head.turn += way;
				pose(step < 3 ? 'high' : 'up', step > 3 && step < 11 ? 'wide' : [15, 16, 20, 21].includes(step) ? 'shut' : '').over = step > 11 && DOTS;
				yield;
			}
		}
		set.nailed = false;
		yield* leave();
		document.getElementById('pair-arrow').after(set.sign);
		yield* nap([STUMP], true);
		settle();
	}

	// The pop-up with the result comes first.
	function look() {
		if (!set?.ending || !popup.classList.contains('hidden')) return;
		seen.disconnect();
		if (set.back && set.ending !== settle) run(set.ending(), 46); else settle();
	}

	// On the floor beside the gap, below the rows. If there is little room, a pixel of the picture is only one pixel here.
	function findSeat() {
		const { act, wood: { width, height }, gap } = set;
		const room = main.getBoundingClientRect().bottom - visible('.group').pop().getBoundingClientRect().bottom;
		const fine = room < 146 ? 2 : 1;
		Object.assign(act, { width: width * fine, height: height * fine });
		return room > 61 && { x: act.width - gap * fine - 67, y: act.height - 43, way: 1 };
	}

	// How it stays: ajar, with a low light and Timburr asleep. After a failure he is awake and a sign is up.
	function settle() {
		clearTimeout(timer);
		const [done, failed] = ['done', 'failed'].map((phase) => shown.phase === phase);
		turnTo(false, done || failed);
		app.style.removeProperty('--dusk');
		main.style.transform = '';
		main.classList.remove('page-swings');
		Object.assign(set, { nailed: false, bits: [], ending: null, crew: null, lamp: LOW });
		const seat = (done || failed) && findSeat();
		if (seat) set.crew = { ...seat, arm: 'down', ...(done ? { eye: 'shut', down: 1 } : { tool: [STUMP], over: DOTS }) };
		if (failed) document.getElementById('pair-arrow').after(set.sign);
		else set.sign.remove();
		draw();
	}

	// ---------- Setting up ----------
	function measure() {
		const { transform } = main.style;
		main.style.transform = 'none';  // The page as it is from the front
		const [home, pair] = [main, visible('.pair')[0]].map((element) => element.getBoundingClientRect());
		const [width, height] = [Math.ceil(home.width / 2), Math.ceil(home.height / 2)];
		if (set.size !== `${width} ${height}`) {
			set.size = `${width} ${height}`;
			const style = getComputedStyle(main);
			set.ink = Object.fromEntries(Object.entries(INK).map(([letter, name]) => [letter, style.getPropertyValue(name) || name]));
			const ajar = main.classList.contains('page-ajar');
			main.classList.remove('page-ajar');
			const { offsetLeft } = visible('.top-bar')[0];
			main.classList.toggle('page-ajar', ajar);
			set.edge = Math.min(14, Math.floor(offsetLeft / 2) - 2);
			set.gap = Math.max(4, Math.min(12, Math.floor(offsetLeft) - 22));
			set.looks = looks();
			main.style.setProperty('--gap', `${set.gap * 2 + 6}px`);
			[set.wood, set.act].forEach((canvas) => { Object.assign(canvas, { width, height }).style.width = `${width * 2}px`; });
			drawWood();
		}
		set.nails = SPOTS.map(([selector, share], index) => {
			const [target] = visible(selector);
			let area = target?.getBoundingClientRect();
			if (index === 9 && target) {
				const { font, letterSpacing, paddingLeft } = getComputedStyle(target);
				const word = (target.selectedOptions?.[0] || target).textContent;
				const round = word.search(/[ao]/);  // Developer or Releases
				pen.font = font;
				share = (parseFloat(paddingLeft) + pen.measureText(word.slice(0, round)).width + pen.measureText(word[round]).width / 2 + (round + 0.5) * (parseFloat(letterSpacing) || 0)) / area.width;
			} else if (!target || area.bottom > home.bottom - 20) {
				// It isn't on the page now, so the nail goes through one of the panels.
				area = { left: pair.left, top: pair.top, width: pair.width, height: pair.height * (0.3 + index % 3 * 0.6) };
				share = 0.2 + index * 0.23 % 0.6;
			}
			return { drop: 0, ...set.nails?.[index], x: Math.round((area.left + area.width * share - home.left) / 2), y: Math.round((area.top + area.height / 2 - home.top) / 2) + (index === 9) };
		});
		main.style.transform = transform;
		if (set.back && set.crew && set.at >= 0) Object.assign(set.crew, station(set.at));
		if (['done', 'failed'].includes(shown.phase) && !set.ending) settle(); else draw();
	}

	function clear() {
		clearTimeout(timer);
		[resized, seen, repaint].forEach((observer) => observer.disconnect());
		main.removeEventListener('scroll', measure, true);
		main.classList.remove('page-stage', 'page-back', 'page-swings', 'page-ajar');
		main.style.transform = '';
		main.style.removeProperty('--gap');
		app.style.removeProperty('--dusk');
		main.querySelectorAll('[class^="stage-"]').forEach((element) => element.remove());
		[set, shown] = [null, {}];
	}

	window.updateAnimations['developer-backstage'] = (state) => {
		if (!['source', 'current'].includes(state.view)) { if (set) clear(); return; }
		const last = shown.phase;
		const installing = state.phase === 'installing';
		shown = state;
		if (!set) {
			main.classList.add('page-stage');
			main.insertAdjacentHTML('beforeend', `<div class="stage-wood" aria-hidden="true"><canvas></canvas><p class="stage-price"><small>1 page, wide</small><b>₽ 980</b><small>sold as seen</small></p>
				<p class="stage-up">▲ this way up ▲</p></div><canvas class="stage-act" aria-hidden="true"></canvas><b class="stage-sign px-notch" aria-hidden="true">back <br>soon</b>`);
			const [wood, act, sign] = ['wood canvas', 'act', 'sign'].map((name) => main.querySelector(`.stage-${name}`));
			set = { wood, act, sign, bits: [], driven: 0, back: false };
			sign.remove();
			measure();
			[main, main.querySelector('.update-content')].forEach((element) => resized.observe(element));
			repaint.observe(document.documentElement, { attributeFilter: ['data-theme'] });
			repaint.observe(document.body, { attributeFilter: ['class'] });
			main.addEventListener('scroll', measure, true);  // Nails stay in what they went through.
		}
		if (installing) set.goal = state.percent || 0;
		if (installing && state.phase !== last) {
			// Whoever comes back to the tab finds the nails that are in by now.
			settle();
			Object.assign(set, { driven: Math.floor(set.goal / 10) * 10, at: -1, nails: null, size: '' });
			measure();
			if (!still.matches) { run(install(), 65); return; }
			turnTo(true);
			Object.assign(set, { nailed: true, crew: { ...station(9), arm: 'down' } });
		}
		if (installing && still.matches) {
			set.driven = set.goal;
			draw();
		} else if (state.phase === last) {
			return;
		} else if (last === 'installing' && !still.matches) {
			// Behind the pop-up he hammers in what is left.
			if (state.phase === 'failed') clearTimeout(timer);
			set.goal = 100;
			set.ending = { done: finish, failed: giveUp }[state.phase] || settle;
			seen.observe(popup, { attributeFilter: ['class'] });
			queueMicrotask(look);
		} else settle();
	};
})();
