/* Developer: at the bottom of the page a tiny Diglett people lives through its history. An
   install takes it from a campfire to a city and a rocket, with a new kind of hat for each age. */
(() => {
	'use strict';
	const LOT = 36;  // Width of a building, in pixels of the drawing
	const STEP = 100;  // Milliseconds. All times below count in steps.
	const END = 34;  // Steps of the show at the end

	// Colors: one of the page's, and another one mixed in. A small letter is the shade.
	const INKS = {
		B: ['dark', 'fire', 0.5], N: ['psychic', 'white', 0.2], K: ['black'], W: ['steel', 'white', 0.7], S: ['steel', 'black', 0.25],
		D: ['dark'], U: ['ground', 'dark', 0.5], H: ['ground'], G: ['grass', 'black', 0.12], E: ['dark', 'black', 0.4],
		R: ['fighting', 'white', 0.1], F: ['fighting', 'dark', 0.5], O: ['fire'], Y: ['electric', 'white', 0.35], P: ['ghost'],
		M: ['steel', 'white', 0.3], C: ['water', 'black', 0.3], T: ['ice', 'black', 0.2], Q: ['water', 'black', 0.75],
	};

	// "Hn3,0,9,5" is a straw dome at 3,0 (from the ground), 9 wide and 5 high; o is a circle and ^ a
	// cone. "*4+6+0" draws it four times, 6 apart. L is a window, @ a Diglett with a hat. V and Z
	// change from house to house. The first building of an age stands in the middle. Where a
	// building has more than one string, the others take turns.
	const AGES = [[
		['S6,0,24,2 D9,1,18,3 d12,3,12,2 D30,0,1,11 d24,11,7,1 R22,10,3,3', 'O^12,4,12,14 Y^15,4,6,7', 'O^11,4,13,11 Y^14,4,6,8 O15,17,1,2', 'O^13,4,11,13 Y^16,4,5,6 O20,18,1,1'],
		['D16,22,1,7 D20,22,1,6 H^4,0,28,25 V^8,6,4,3*5+4+0 K^12,0,12,14 L^15,0,6,8'],
		['Sn2,0,32,22 F7,6,22,1 F7,11,22,1 F7,7,1,4 F28,7,1,4 F9,8,11,2 F12,14,2,3*3+5+0'],
		['S4,0,7,15 S25,0,7,15 S1,15,34,6 G3,20,9,1 G22,20,6,1 G5,19,3,1'],
		['Gn2,0,14,9 Gn19,0,16,10 Gn6,0,25,15 R9,4,2,2*4+6+0 R12,9,2,2*3+5+0'],
	], [
		['D17,26,2,4 U5,0,26,11 H^0,10,36,18 h1,9,2,1*9+4+0 Kn14,0,8,9 L8,4,3,3 L25,4,3,3'],
		['E0,0,36,1 D17,0,2,13 D11,11,14,1 H2,1,1,8*12+3+0 H1,6,3,4*12+3+0 @14,13,1,0'],
		['W12,0,12,20 F^10,20,16,8 L16,9,4,4 K15,0,5,6', 'D17,12,1,20 D8,22,20,1 W18,24,3,8 W14,12,3,8 W8,19,7,3 W21,23,7,3', 'D11,15,1,1*15+1+1 D25,15,1,1*15+-1+1 W22,27,4,4 W10,14,4,4 W10,27,4,4 W22,14,4,4'],
		['U1,0,15,8 H^0,8,18,12 Kn6,0,6,6 L2,3,2,2 U21,0,12,7 H^19,7,16,10 Kn25,0,5,5'],
		['S9,0,18,7 s9,3,18,1 D10,7,2,10 D24,7,2,10 F^6,16,24,8 D17,10,1,6 U15,8,5,4'],
	], [
		['S4,0,28,17 S9,17,3,3*4+5+0 S0,0,9,25 S27,0,9,25 S0,25,3,3*2+6+0 S27,25,3,3*2+6+0 Kn12,0,12,13 D13,0,1,11*4+3+0 L3,15,3,5 L30,15,3,5 @14,17,5,0 D4,25,1,9 D31,25,1,9', 'R5,31,6,3 R25,31,6,3', 'R5,30,5,3 R26,30,5,3'],
		['S0,0,36,10 S0,10,3,3*6+6+0 S12,0,12,21 D18,30,1,4 V^8,21,20,11 L16,13,4,6'],
		['F^0,12,36,14 W4,0,28,12 D4,0,2,12*3+13+0 D4,11,28,1 D4,5,28,1 L8,6,5,4*2+15+0 L15,15,6,4 K21,0,5,5'],
		['W5,0,26,10 V5,0,4,10*4+7+0 Kn15,0,6,8 V^1,10,34,14 W^12,10,12,14 D18,23,1,6', 'Y19,26,5,3', 'Y19,25,4,3'],
		['D3,4,30,3 D15,6,2,10 Do4,0,9,9 so7,3,3,3 Do23,0,9,9 so26,3,3,3 D8,9,1,1*18+1+1 S24,24,5,4 s5,6,5,5'],
	], [
		['F3,12,6,20 W3,28,6,2 F12,12,5,15 W12,24,5,2 F1,0,34,13 F^1,13,11,6*3+11+0 L4,5,4,5*3+7+0 K26,0,7,9', 'Mo2,33,8,6 Mo11,29,6,4', 'Mo3,35,9,7 Mo12,31,7,5', 'Mo4,38,9,7 Mo14,34,7,5'],
		['V9,5,16,9 V22,5,11,16 R21,20,13,2 S11,14,4,6 S10,19,6,2 S6,3,28,2 Do7,0,7,7*2+9+0 Do24,0,9,9 Y7,9,2,3 K24,9,7,6 @24,9,3,1 V22,9,11,1', 'Mo8,23,8,6', 'Mo12,27,9,7', 'Mo17,32,8,6'],
		['F11,0,14,26 V^8,26,20,10 S10,12,16,1 Wo12,13,12,12 L16,3,4,5', 'K18,19,1,5 K18,19,4,1', 'K18,19,1,5 K18,16,1,3', 'K18,19,1,5 K14,19,4,1'],
		['F4,0,28,20 f3,20,30,2 L7,4,4,5*3+9+0*2+0+8 D7,22,3,4*2+17+0 S0,24,36,1 W14,20,4,4 R20,20,3,4 C11,21,2,3'],
		['D8,0,2,14 D26,0,2,14 D9,5,18,1 D17,0,2,14 S5,14,26,13 s5,18,26,1*2+0+5 F^3,27,30,7 R22,16,1,1'],
	], [
		['S1,0,34,3 K5,1,2,1*6+5+0 R28,3,1,32 R33,3,1,32 R28,5,6,1*8+0+4', 'R30,35,2,2', ''],
		['S17,29,2,8 V6,0,24,20 V9,20,18,6 V13,26,10,4 L8,3,2,2*5+4+0*4+0+4 L12,21,2,3*3+5+0', 'R17,37,2,1', ''],
		['T5,0,26,29 S20,29,7,3 L7,3,5,2*4+6+0*6+0+4'],
		['P4,0,28,14 L7,3,3,3*4+6+0*2+0+6 D8,14,2,4 D26,14,2,4 S4,17,28,17 G6,19,24,13 @14,20,Z,0'],
		['W4,0,28,10 R3,9,30,2 L7,3,9,5 K22,0,6,7 No8,11,20,18 Qo15,17,6,6 W11,21,2,1 Y14,25,2,1 T22,24,2,1 Y24,17,1,2 W18,13,2,1 T12,15,1,2'],
	]];
	const HATS = [
		'WW.....WW/WWWWWWWWW/WW.....WW', '....H..../...HHH.../..HHHhh../HHHHHhhhh', '....RR.../..RRRR.../..SSSss../.SSSSsss.',
		'..PPPpp../..PPPpp../..RRRRR../PPPPPpppp', 'TTTTKtttt/....K..../..RRYRR../.RRRYRRR.', '........./.Y.Y.Y.Y./.YYYYYYY./.YRYYYRY.', '..TTKtt../....K..../..RRYRR../.RRRYRRR.',
	];
	const DIGLETT = '..BBB../.BBBBb./.BKBKb./BBKBKBb/BBNNNBb/BBBBBBb/BBBBBbb';
	const FLAG = ['.RRRR/.RRRR/.RRRR/.D/.D/.D/.D', 'RRRR/RRRR/RRRR/...D/...D/...D/...D'];
	const RELICS = ['WW..WW/.WWWW./WW..WW', '.UUU./..U../.UUU./UUUUU/.UUU.', 'D.S...../DSSSSSSS/D.S.....', '.S.S./SSSSS/.S.S./SSSSS/.S.S.'];
	const WOOD = 'D5,1,2,2*7+1+1 d17,1,2,2*7+-1+1 D11,1,2,8 S1,0,3,2*7+4+0 s2,0,2,1*7+4+0';
	const STICKS = ['D0,0,2,2*8+1+1 H8,0,2,2*8+-1+1', 'D1,1,2,2*8+1+0 D0,2,2,1*4+3+1 H8,0,2,2*8+-1+1'];
	// Three Diglett on their way: it isn't clear whether that makes them a Dugtrio.
	const ROCKET = 'S6,2,7,4 R0,1,4,8 R1,9,3,4 R15,1,4,8 R15,9,3,4 W4,5,11,23 R^4,28,11,10 S4,27,11,1 So5,6,9,7*3+0+7 Qo6,7,7,5*3+0+7 Bn7,7,5,4*3+0+7 K8,9,1,1*3+0+7 K10,9,1,1*3+0+7 N9,8,1,1*3+0+7';

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const modal = document.getElementById('update-modal');
	const scroller = document.querySelector('.content-scroll');
	const clamp = (value) => Math.max(0, Math.min(1, value));
	const random = (a, b = 0) => { const n = Math.sin(a * 127.1 + b * 311.7) * 43758.5; return n - Math.floor(n); };
	const inks = {};
	const sprites = new Map();
	let canvas = null;
	let pen = null;
	let size = {};  // Of the window, in pixels of the drawing
	let lots = [];  // Numbered from the middle, and in the order in which the nation spreads
	let shown = {};
	let years = 0;  // How far history has come. It follows the percentage.
	let ticks = 0;
	let clock = 0;  // Every other tick. Only the show needs more.
	let show = null;  // The ending: { failed, at: its step, leave: when the people begin to go }
	let waiting = 0;  // For the pop-up with the result to close
	let timer = null;
	let nudged = [];
	let scrolled = [];  // Where the page was before it made room, and since then

	// ---------- Drawing ----------
	function sheet(width, height) {
		const paper = Object.assign(document.createElement('canvas'), { width, height });
		return [paper, paper.getContext('2d', { willReadFrequently: true })];
	}

	function mixInks() {
		const [, ink] = sheet(1, 1);
		const style = getComputedStyle(document.documentElement);
		Object.entries(INKS).forEach(([letter, [base, other = base, share = 0]]) => [[letter, 0], [letter.toLowerCase(), 0.32]].forEach(([key, shade]) => {
			[[base, 1], [other, share], ['black', shade]].forEach(([name, alpha]) => {
				ink.globalAlpha = alpha;
				ink.fillStyle = style.getPropertyValue(`--type-${name}`).trim() || name;
				ink.fillRect(0, 0, 1, 1);
			});
			inks[key] = `rgb(${ink.getImageData(0, 0, 1, 1).data.slice(0, 3)})`;
		}));
	}

	function box(to, letter, x, y, w, h) {
		to.fillStyle = inks[letter];
		to.fillRect(Math.round(x), Math.round(y), w, h);
	}

	const stamp = (to, art, left, top) => art.split('/').forEach((row, y) => [...row].forEach((letter, x) => {
		if (letter !== '.') box(to, letter, left + x, top + y, 1, 1);
	}));

	// Row by row from the ground, with the light from the left
	function shape(to, letter, form, x, y, w, h) {
		for (let row = 0; row < h; row += 1) {
			const part = { '^': 1 - row / h, n: Math.sqrt(1 - (row / h) ** 2), o: Math.sqrt(1 - ((2 * row + 1) / h - 1) ** 2) }[form] ?? 1;
			const width = Math.max(2 - w % 2, w - 2 * Math.round((w - w * part) / 2));
			const dark = width > 3 && letter !== 'Y' ? Math.ceil(width * 0.3) : 0;
			box(to, letter, x + (w - width) / 2, y - row - 1, width, 1);
			box(to, letter.toLowerCase(), x + (w + width) / 2 - dark, y - row - 1, dark, 1);
		}
	}

	function build(to, plan, left, ground, lit = true, seed = 0) {
		const parts = plan.replace(/V/g, 'RCPT'[seed]).replace(/Z/g, 4 - seed).matchAll(/(\S)([\^on]?)(-?\d+),(-?\d+),(\d+),(\d+)(\S*)/g);
		for (const [, letter, form, x, y, w, h, copies] of parts) {
			[...copies.matchAll(/\*(\d+)\+(-?\d+)\+(\d+)/g)].reduce((all, [, count, dx, dy]) => all.flatMap(([px, py]) =>
				Array.from({ length: count }, (_, n) => [px + n * dx, py - n * dy])), [[left + +x, ground - y]]).forEach(([px, py]) => {
				if (letter === '@') to.drawImage(diglett(w), 0, 0, 11, 12, px - 2, py - 12, 11, 12);
				else shape(to, letter !== 'L' ? letter : lit && random(px + seed, py) < 0.75 ? 'Y' : 'Q', form, px, py, +w, +h);
			});
		}
	}

	// Every sprite is drawn once and gets a black outline.
	function sprite(key, width, height, paint) {
		if (!sprites.has(key)) {
			const [inner, ink] = sheet(width, height);
			const [outer, line] = sheet(width, height);
			paint(ink);
			[[-1, 0], [1, 0], [0, -1], [0, 1]].forEach(([x, y]) => line.drawImage(inner, x, y));
			line.globalCompositeOperation = 'source-in';
			box(line, 'K', 0, 0, width, height);
			line.globalCompositeOperation = 'source-over';
			line.drawImage(inner, 0, 0);
			sprites.set(key, outer);
		}
		return sprites.get(key);
	}
	const diglett = (hat, asleep = false) => sprite(`diglett ${hat} ${asleep}`, 11, 13, (ink) => {
		stamp(ink, asleep ? DIGLETT.replace(/K/g, 'b') : DIGLETT, 2, 5);
		if (HATS[hat]) stamp(ink, HATS[hat], 1, +hat ? 2 : 3);
	});
	// Whoever is in a hurry builds it from wood.
	const rocket = (wood, flame = 0) => sprite(`rocket ${wood} ${flame}`, 26, 54, (ink) =>
		build(ink, `${['', 'O^6,-7,7,9', 'O6,-4,7,6 Y7,-7,5,9'][flame]} ${wood ? ROCKET.replace(/W/g, 'D').replace(/R/g, 'H') : ROCKET}`, 3, 45));

	// ---------- The land ----------
	const spot = (element) => {
		const { left, top, width, height } = element.getBoundingClientRect();
		return [(left + width / 2) / size.scale, size.height - (innerHeight - top - height / 2) / size.scale];
	};

	function measure() {
		const scale = innerWidth > 950 && innerHeight > 640 ? 3 : 2;
		const [width, height] = [innerWidth, innerHeight].map((side) => Math.ceil(side / scale));
		size = { scale, width, height, earth: scale === 3 ? 12 : 7 };
		size.middle = Math.round(spot(document.querySelector('.pair'))[0]);
		size.sky = spot(document.querySelector('.top-bar'))[1];
		Object.assign(canvas, { width, height });
		canvas.style.width = `${width * scale}px`;
		pen.imageSmoothingEnabled = false;
		lots = Array.from({ length: 2 * Math.ceil(width / LOT) }, (_, n) => (n % 2 ? 1 : -1) * Math.ceil(n / 2))
			.map((lot) => ({ lot, x: size.middle + lot * LOT })).filter(({ x }) => x > -LOT / 2 && x < width + LOT / 2);
	}

	const ageAt = (year) => Math.max(0, Math.min(4, Math.floor(year / 20)));
	// How much of a building is out of the ground. The middle is ahead of its time, and at the end
	// the outskirts go first, after their lights.
	function drawLot({ lot, x }, index) {
		const now = years - index / lots.length * 13;
		const since = now - ageAt(now) * 20;
		const falling = now >= 20 && since < 2;
		const age = ageAt(now) - falling;
		const over = show ? show.at - show.leave - (lots.length - index) * 0.5 : 0;
		let up = clamp(falling ? 1 - since / 2 : (since + (age ? -2 : 6)) / 4) * clamp(1 - (over - 2) / 3);
		if (still.matches) up = Math.round(up);
		// What an age leaves behind stays in the ground.
		if (age) size.relics.push([RELICS[index % age], x - 14 + index * 5 % 20]);
		if (!up) return;
		const kind = lot && 1 + (lot + 400 + age) % 4;
		const [plan, ...turns] = AGES[age][kind];
		const turn = turns[Math.floor(clock / 4 + index) % turns.length] || '';
		const top = size.ground - 47 + Math.round((1 - up) * 47);
		const [lit, seed] = [over <= 0, Math.abs(lot >> 2) % 4];
		if (!lot && age === 4 && !show) pen.drawImage(rocket(false), x - 13, top + 1);
		pen.drawImage(sprite([age, kind, turn, lit, seed].join(), 40, 50, (ink) => build(ink, `${plan} ${turn}`, 2, 48, lit, seed)), x - 20 + (up < 1 ? clock % 2 : 0), top);
		for (let clod = up < 1 ? 9 : 0; clod > 0; clod -= 1) {
			box(pen, 'E', x - 18 + random(clock, clod + index) * 36, size.ground - random(clod, clock + index) * 7, 2, 2);
		}
	}

	// ---------- The people ----------
	function drawDiglett(x, hat, down = 0, flag = -1, asleep = false) {
		const y = size.ground + 4;
		const high = Math.min(12, Math.round(12 - down));
		if (high > 0) pen.drawImage(diglett(hat === 4 && clock % 2 ? 6 : hat, asleep), 0, 0, 11, high, x - 5, Math.round(y + Math.min(down, 0)) - high, 11, high);
		if (high > 6 && flag >= 0) stamp(pen, FLAG[flag].replace(/R/g, 'RCPT'[x & 3]), flag ? x - 9 : x + 5, y - 11);
		[[-5, 2], [-3, 3], [0, 2], [2, 3], [4, 2]].forEach(([left, side], n) => box(pen, n % 2 ? 'D' : 'E', x + left, y - 1 - n % 2, side, side));
	}

	// Two at each building. They come up, look around and move on underground.
	function drawPerson(who) {
		const place = (trip) => lots[who % lots.length].x + (who < lots.length ? 11 : -11) + Math.round(random(who, trip) * 14 - 7);
		const [trip, now] = still.matches ? [0, 9] : [Math.floor((clock + who * 13) / 38), (clock + who * 13) % 38];
		const missing = Math.max(0, who / lots.length * 38 - years - 6) * 4;
		const leaving = show ? Math.max(0, (show.at - show.leave - 1 - (2 * lots.length - who) * 0.35) * 5) : 0;
		if (missing + leaving > 12) return;
		const digging = show || now < 27 ? 0 : now < 30 ? (now - 27) * 5 : now < 35 ? 12 : (37 - now) * 4;
		const x = place(trip) + (show ? 0 : Math.round((place(trip + 1) - place(trip)) * clamp((now - 30) / 5)));
		const flag = show && !show.failed && show.at > 2 ? Math.floor(clock / 3 + who) % 2 : -1;
		const hop = show && (clock + who) % 4 < 2 ? -2 : 0;
		drawDiglett(x, ageAt(years - who % lots.length / lots.length * 13 - 2), Math.max(missing, leaving, digging) || hop, flag, now % 17 === 5);
	}

	// ---------- The rocket ----------
	// Up between the panels, a turn to the left, and out over the title
	function route(at) {
		const climb = size.ground - size.sky - 48;
		const far = (climb + size.middle + 60) * clamp((at - 7) / 19) ** 1.7;
		const turn = Math.max(0, Math.min(Math.PI / 2, (far - climb) / 26));
		return [size.middle - 26 * (1 - Math.cos(turn)) - Math.max(0, far - climb - 41), size.ground - 22 - Math.min(far, climb) - 26 * Math.sin(turn), turn];
	}

	function smoke(letter, x, y, old) {
		const wide = Math.round(old < 0 ? 0 : old < 5 ? 5 + old * 2 : 23 - old * 2.5);
		if (wide > 1) shape(pen, letter, 'o', Math.round(x - wide / 2), Math.round(y + wide / 2), wide, wide);
	}

	function drawRocket({ failed, at }) {
		const wood = years < 60;
		let [x, y, turn, center, flame] = [size.middle, size.ground + 2, 0, 45, 0];
		if (failed) {
			// It comes out of the ground, coughs three times and falls over.
			if (years < 87) y += Math.round(44 * (1 - clamp(at / 3)));
			if (at > 3 && at < 9 && at % 2 < 1) y -= 2;
			turn = Math.max(0, Math.min(4, Math.floor(at - 9))) * Math.PI / 8;
			y -= Math.round(8 * Math.sin(turn));
			for (let puff = 3; puff < 9; puff += 2) smoke('s', x + (puff - 6) * 5, size.ground - (at - puff) * 3, at - puff);
		} else {
			for (let puff = Math.floor(at * 2) / 2; puff > 3 && puff > at - 9; puff -= 0.5) {
				const [left, top, bend] = route(puff);
				const wide = puff < 9 ? (puff % 1 ? 6 : -6) * (at - puff) * random(puff) : 0;
				smoke('M', left + wide + 20 * Math.sin(bend), top + 20 * Math.cos(bend), at - puff);
			}
			[x, y, turn] = route(at);
			center = 22;
			if (at > 3) flame = 1 + clock % 2;
			if (at < 7) x += clock % 2;
		}
		pen.save();
		pen.translate(Math.round(x), Math.round(y));
		pen.rotate(-Math.round(turn / Math.PI * 8) * Math.PI / 8);
		pen.drawImage(rocket(wood, flame), -13, -center);
		pen.restore();
	}

	// ---------- The page ----------
	// The earth, and what stays on it when nothing goes on. That comes up as the show ends.
	function drawGround(phase, up) {
		const good = ['done', 'same'].includes(phase);
		const [low, x] = [Math.round(12 * (1 - up)), size.middle + (phase === 'failed' ? 20 : 0)];
		if (up && good) lots.forEach((lot, n) => stamp(pen, '.R./RYR/.G./.G./.G.'.replace(/R/g, 'RNC'[n % 3]), lot.x + 5 - n * 7 % 20, size.ground - 5 + low));
		else if (up) pen.drawImage(sprite('firewood', 28, 14, (ink) => build(ink, WOOD, 2, 13)), x - 14, size.ground - 12 + low);
		[['E', 3, size.height], ['g', 2, 1], ['G', 0, 2]].forEach(([letter, down, high]) => box(pen, letter, 0, size.ground + down, size.width, high));
		for (let at = 0; at < size.width; at += 1) {
			const blade = Math.floor(random(at) * 12);
			if (blade < 4) box(pen, blade ? 'G' : 'g', at, size.ground - blade, 1, blade);
			else if (random(at) > 0.95) box(pen, 'D', at, size.ground + 5 + random(at, 1) * 16, 2, 2);
		}
		if (size.scale === 3) size.relics.forEach(([relic, left]) => stamp(pen, relic, left, size.ground + 6));
		if (!up) return;
		drawDiglett(good ? x : x + 24, good ? 4 : phase === 'failed' ? 0 : -1, phase === 'failed' || good ? low : 1, good ? Math.floor(clock / 3) % 2 : -1);
		if (phase !== 'failed' || up < 1) return;
		// One stick on the other. It worked the last time.
		pen.drawImage(sprite(`sticks ${clock % 2}`, 13, 11, (ink) => build(ink, STICKS[clock % 2], 1, 10)), x + 7, size.ground - 9);
		if (clock % 5 === 0) stamp(pen, 'Y.Y/.../.Y.', x + 11, size.ground - 13);
	}

	function draw() {
		const lift = clamp((show ? END - show.at : years + 6) / 4);
		size.ground = size.height - 5 - Math.round((size.earth - 5) * lift);
		size.relics = [];
		pen.clearRect(0, 0, size.width, size.height);
		lots.reduceRight((_, lot, index) => drawLot(lot, index), 0);
		if (show?.failed) drawRocket(show);
		drawGround(shown.phase, show ? clamp((show.at - show.leave - 10) / 4) : 0);
		for (let who = 2 * lots.length - 1; who >= 0; who -= 1) drawPerson(who);
		if (show && !show.failed) drawRocket(show);
	}

	// The page jumps when the rocket falls, or gets out of the way at the moment it passes.
	function start(failed) {
		waiting = 0;
		show = { failed, at: 0, leave: failed ? 12 : 15 };
		canvas.classList.add('launch');
		(failed ? [['#update-dialogue', ['0', '0 4px', '0', '0 2px', '0']]] : [
			['#update-dialogue', ['0', '0 -10px', '0 3px', '0']],
			['.side:not(.offer)', ['0', '-10px 0', '3px 0', '0']],
			['.side.offer', ['0', '10px 0', '-3px 0', '0']],
			['#pair-arrow', ['0', '0 -8px', '0'], ['0deg', '-90deg', '-90deg', '0deg']],
			['#section-title', ['0', '0 5px', '0'], ['0deg', '-7deg', '4deg', '0deg'], 0],
		]).forEach(([selector, translate, rotate = ['0deg'], axis = 1]) => document.querySelectorAll(selector).forEach((element) => {
			let at = failed ? 13 : 6;
			while (!failed && at < 26 && route(at)[axis] > spot(element)[axis]) at += 0.5;
			nudged.push(element.animate({ translate, rotate, easing: 'steps(3)' }, { duration: 700, delay: at * STEP }));
		}));
	}

	function rest() {
		timer = clearInterval(timer);
		nudged.forEach((animation) => animation.cancel());
		[nudged, show, waiting] = [[], null, 0];
		const untouched = scroller.scrollTop === scrolled[1];
		scroller.classList.remove('ages-floor');
		if (untouched) [scroller.scrollTop] = scrolled;
		scrolled = [];
		canvas.classList.remove('launch');
		measure();
		if (scroller.scrollHeight > scroller.clientHeight + 1) return;  // No room
		Object.assign(size, { ground: size.height - 5, relics: [] });
		if (shown.phase === 'failed') drawRocket({ failed: true, at: END });
		drawGround(shown.phase, 1);
	}

	function beat() {
		ticks += 1;
		clock = ticks >> 1;
		if (show) {
			show.at += 0.5;
			if (show.at < END) draw();
			else rest();
		} else if (ticks % 2) {
			const goal = shown.phase === 'installing' ? shown.percent || 0 : shown.phase === 'done' ? 100 : years;
			years = Math.min(goal, years + Math.max(1.5, (goal - years) / 2));
			draw();
			if (!waiting || years < goal) return;
			if (!modal.classList.contains('hidden')) timer = clearInterval(timer);
			else if ((waiting += 1) > 4) start(shown.phase === 'failed');
		}
	}
	const closed = new MutationObserver(() => { if (waiting) timer ||= setInterval(beat, STEP / 2); });
	const resized = new ResizeObserver(() => {
		if (timer || waiting || shown.phase === 'installing') {
			measure();
			draw();
		} else rest();
	});

	window.updateAnimations['developer-ages'] = (state) => {
		const before = shown;
		shown = state;
		if (!['source', 'current'].includes(state.view)) {
			if (!canvas) return;
			rest();
			closed.disconnect();
			resized.disconnect();
			canvas.remove();
			[canvas, shown] = [null, {}];
			return;
		}
		if (!canvas) {
			[canvas, pen] = sheet(1, 1);
			Object.assign(canvas, { className: 'ages', ariaHidden: 'true' });
			document.body.append(canvas);
			mixInks();
			closed.observe(modal, { attributeFilter: ['class'] });
			[scroller.firstElementChild, document.body].forEach((element) => resized.observe(element));
		}
		if (state.phase === 'installing') {
			if (before.phase !== 'installing') {
				rest();
				years = before.view ? -6 : state.percent || -6;
				scroller.style.setProperty('--ages-floor', `${(size.earth + 31) * size.scale}px`);
				scroller.classList.add('ages-floor');
				scrolled = [scroller.scrollTop];
				document.getElementById('update-dialogue').scrollIntoView({ block: 'nearest' });
				scrolled.push(scroller.scrollTop);
			}
			if (still.matches) {
				years = state.percent || 0;
				draw();
			} else timer ||= setInterval(beat, STEP / 2);
		} else if (['done', 'failed'].includes(state.phase) && before.phase === 'installing' && timer) waiting = 1;
		else if (!waiting && !show || state.phase !== before.phase) rest();
	};
})();
