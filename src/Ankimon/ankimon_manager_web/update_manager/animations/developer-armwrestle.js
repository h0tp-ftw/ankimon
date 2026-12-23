// Developer installs code that has to be merged with what the player has, and the two
// panels settle that conflict by arm wrestling. The angle of the arms is the progress:
// the installed version starts ahead, and the new one brings it down to the dialogue box.
(() => {
	'use strict';
	const pair = document.querySelector('.pair');
	const table = document.getElementById('update-dialogue');
	const popup = document.getElementById('update-modal');
	// Pixels of the picture, two of the page wide. x counts from its middle, y from the table.
	const PX = 2, HALF = 95, HIGH = 104, UNDER = 20;
	const AHEAD = 36, BEATEN = -60;  // Degrees at 0 and at 100 percent
	const PAINT = { '-1': 'type-water', 1: 'type-psychic' };  // The installed version has the left arm.
	// Where everybody is while nothing happens. `lift` is how much of Patrat shows.
	const REST = { tilt: AHEAD, near: 0, grow: 0, limp: 0, apart: 0, lift: 0, hug: 0, bob: 0, sulk: 0, flex: 0 };
	const CALM = { idle: { lift: 16 }, done: { lift: 40, card: 'type-grass' }, failed: { lift: 40, grow: 1, limp: 1 } };

	const mix = (from, to, share) => from + (to - from) * share;
	const line = (from, to) => (share) => [mix(from[0], to[0], share), mix(from[1], to[1], share)];
	const ramp = (time, from, to) => Math.min(1, Math.max(0, (time - from) / (to - from)));
	const beat = (time) => Math.round(time / 80) % 2;

	let scene = null;  // Two canvases: one behind the panels, one in front of them
	let place = null;
	let state = null;
	let pose = REST;
	let timer = null;
	let ending = null;  // Waits for the player to close the pop-up
	let hops = [];
	let ink = null;
	// Pictures don't move on a canvas, so this Patrat really never blinks.
	const patrat = new Image();
	patrat.onload = () => scene && draw();

	// ---------- Drawing ----------
	function dip(paint, alpha = 1) {
		ink.globalAlpha = alpha;
		ink.fillStyle = ['black', 'white'].includes(paint) ? paint : getComputedStyle(pair).getPropertyValue(`--${paint}`);
	}
	function box(paint, x, y, width, height, alpha) {
		dip(paint, alpha);
		ink.fillRect(Math.round(x), Math.round(y), width, height);
	}

	// A thick line of whole pixels: a disc for every bit of the way. First the outline,
	// then the shade, the color and a light that comes from the top left.
	function tube(way, radius, paint) {
		const card = paint === 'bg-card';
		[
			[card ? 'line' : 'black', 1, (r) => r + (card ? 1.7 : 1.1), 0], [paint, 1, (r) => r, 0],
			...(card ? [] : [['black', 0.3, (r) => r, 0], [paint, 1, (r) => r - 1, 0.18], ['white', 0.35, (r) => r * 0.3, 0.42]]),
		].forEach(([color, alpha, size, shift]) => {
			dip(color, alpha);
			ink.beginPath();
			for (let share = 0; share <= 1; share += 1 / 32) {
				const r = size(radius(share));
				const [x, y] = way(share).map((value) => Math.round(value - shift * radius(share)));
				for (let row = Math.ceil(-r); row <= r; row += 1) {
					const half = Math.floor(Math.sqrt(r * r - row * row) + 0.3);
					if (half || r < 2) ink.rect(x - half, y + row, 2 * half + 1, 1);
				}
			}
			ink.fill();
		});
	}
	const dab = (from, to, radius, paint) => tube(line(from, to), () => radius, paint);

	function hand([x, y], side, limp) {
		dab([x, y], [x, y + 1], 7, PAINT[side]);
		for (let n = 0; n < 4; n += 1) {
			// A limp one hangs over the edge of the table.
			if (limp) dab([x - 6 + n * 4, y + 3], [x - 7 + n * 4.4, y + 8 + (n % 3) * 1.5], 1.6, PAINT[side]);
			else dab([x - side * 2, y - 6 + n * 4], [x - side * 8, y - 6 + n * 4], 1.8, PAINT[side]);
		}
	}

	function clasp([x, y], lean) {
		const [sin, cos] = [Math.sin(lean), Math.cos(lean)];
		const part = (side, radius, ...ends) => dab(...ends.map(([up, along]) => [x + up * sin + along * cos, y - up * cos + along * sin]), radius, PAINT[side]);
		const fingers = (side, from, to) => [6, 1.8, -2.4, -6.6].forEach((up) => part(side, 1.9, [up, from], [up - 1, to]));
		fingers(-1, 6, 14);
		part(-1, 7.4, [2, -3], [-4, -3]);
		part(1, 7.4, [2, 4], [-4, 4]);
		fingers(1, 1, -9);
		part(-1, 2.8, [7, -8], [9, -1]);
		part(-1, 2.4, [9, -1], [7, 5]);
	}

	function arm(side, shoulder, elbow, wrist, clip) {
		const { limp, flex, grow } = pose;
		const upper = line(shoulder, elbow), fore = line(elbow, wrist);
		const thick = (share) => mix(6 + (2.5 + flex) * Math.sin(Math.PI * share), 3.6 + Math.sin(share * 14), limp) * mix(0.6, 1, grow);
		ink.save();
		ink.beginPath();
		ink.rect(...clip);
		ink.clip();
		tube((share) => limp ? line(upper(share), fore(share))(mix(0.2, 1, share)) : upper(mix(0.3, 1, share)), thick, PAINT[side]);
		// The sleeve is a part of the panel and grows out of its frame.
		tube((share) => upper(share * 0.3), () => mix(5, 9, grow) - 4 * limp, 'bg-card');
		ink.restore();
		if (limp) return;
		tube(fore, (share) => thick(share ** 0.7) - 1.6 * share, PAINT[side]);
		// The old hand wears a sweatband, the new one is still patched up.
		const [x, y] = fore(side < 0 ? 0.66 : 0.42);
		if (side < 0) dab([x, y], fore(0.76), 5.8 * grow, 'white');
		else if (grow === 1) [['black', 5, 2], ['black', 2, 5], ['type-ground', 4, 1], ['type-ground', 1, 4]].forEach(([paint, wide, high]) => box(paint, x - wide, y - high, 2 * wide + 1, 2 * high + 1));
	}

	function referee(x, y) {
		// He stands on a pile of flashcards.
		for (let top = y + 55, n = 0; top < 0; top += 4, n += 7) {
			box('black', x + 5 + n % 5, top, 34, 4);
			box('white', x + 6 + n % 5, top + 1, 32, 3);
			box('type-steel', x + 6 + n % 5, top + 3, 32, 1);
		}
		ink.globalAlpha = 1;
		ink.drawImage(patrat, x, y);
		for (let stripe = 14; stripe < 36; stripe += 3) {
			box(stripe % 2 ? 'black' : 'white', x + stripe, y + (stripe < 31 ? 25 : 34), Math.min(3, 36 - stripe), stripe < 31 ? 20 : 11, 0.8);
		}
		if (pose.shut) [[11, 8, 5], [20, 7, 7]].forEach(([left, top, width]) => {
			ink.globalAlpha = 1;
			ink.drawImage(patrat, 16, 5, 1, 1, x + left, y + top, width, 7);  // Eyelids the color of his forehead
			box('black', x + left, y + top + 4, width, 1);
		});
		if (!pose.card) return;
		// His verdict: a check mark or a cross
		const [left, top] = [x + 11, y + 23];
		box('black', left, top, 21, 15);
		box('white', left + 1, top + 1, 19, 13);
		for (let n = 0; n < 9; n += 1) {
			if (pose.card === 'type-grass') box(pose.card, left + 5 + n, top + 6 + (n < 3 ? n : 4 - n), 2, 3);
			else [n, 8 - n].forEach((row) => box(pose.card, left + 5 + n, top + 3 + row, 3, 1));
		}
	}

	function draw() {
		const { apart, tilt, hug, limp, near, bob, sulk } = pose;
		const { stacked } = place;
		const [out, tuck] = [place.out, place.tuck].map((length) => 2 * Math.round(length * apart / 2));
		pair.classList.toggle('apart', apart > 0);
		pair.style.cssText = `--out: ${out}px; --tuck: ${tuck}px; --sulk: ${sulk}deg`;
		const [back, front] = scene.map((canvas) => {
			canvas.width = 2 * HALF;  // This empties it.
			const paper = canvas.getContext('2d');
			paper.translate(HALF, HIGH);
			paper.imageSmoothingEnabled = false;
			return paper;
		});
		const left = stacked ? mix(-34, -26, limp) : (place.left - out - tuck) / PX;
		const right = stacked ? -left : (place.right + out) / PX;
		const middle = Math.round((left + right) / 2);
		ink = back;
		if (patrat.naturalWidth && !document.body.classList.contains('ankimon-sprites-hidden')) referee(middle - 23, -Math.round(pose.lift));
		ink = front;
		if (!pose.grow) return;

		const lean = tilt * Math.PI / 180;
		const reach = mix(stacked ? 31 : 39, 24, hug);
		const grip = [middle + reach * Math.sin(lean), -6 - reach * Math.cos(lean) + bob - 5 * hug];
		[-1, 1].forEach((side) => {
			const mine = side < 0;
			const shoulder = [mine ? left : right, stacked ? (mine ? -(place.high + tuck) / PX : 1) : mix(-36, mix(-10, -21, apart), limp) + (mine ? sulk * place.skew : 0)];
			// The winner's elbow slides after the hands.
			const bent = [middle + side * (mine ? 18 : 18 - 13 * Math.max(0, -Math.sin(lean))), mix(-8, -17, hug)];
			const elbow = line(bent, [mix(shoulder[0], middle, 0.5), -3])(limp);
			const wrist = line(line([middle + side * 13, grip[1]], grip)(near), [middle + side * (stacked ? 12 : 7.5), stacked ? -10 : -6])(limp);
			const [x, y] = stacked ? [-HALF, mine && !place.low ? shoulder[1] - 1 : -HIGH] : [mine ? left - 1 : -HALF, -HIGH];
			const clip = [x, y, stacked || mine ? 2 * HALF : HALF + right + 1, stacked && !mine ? HIGH + 1 : 2 * HIGH];
			const [from, to] = [elbow, wrist].map((point) => line(shoulder, point)(pose.grow));
			arm(side, shoulder, from, to, clip);
			if (near < 1 || limp) hand(to, side, limp > 0.5);
		});
		if (near === 1 && !limp) clasp(grip, lean);
		pose.extra?.(...grip, left);
	}

	const sweat = (time) => (x, y) => [0, 1, 2, 3].forEach((n) => {
		const age = (time / 900 + n * 0.27) % 1;
		const [left, top] = [x + (n % 2 ? 1 : -1) * (13 + 16 * age), y - 6 - n * 2 - 14 * age + 40 * age * age];
		if (age < 0.7) [['black', 1, 4, 5], ['type-ice', 0, 2, 3], ['white', 0, 1, 1]].forEach(([paint, edge, wide, high]) => box(paint, left - edge, top - edge, wide, high));
	});
	// Stars where the hands come down, then gloom over the panel that lost.
	const blow = (age) => (x, y, left) => {
		for (let ray = 0; ray < 18 && age < 320; ray += 1) {
			const angle = Math.PI * (ray % 6) / 6, far = 16 + age / 25 + 2 * Math.floor(ray / 6);
			box('text-bright', x - far * Math.cos(angle), y - far * Math.sin(angle), 3, 3);
		}
		if (age > 320 && pose.sulk) [9, 15, 7, 12].forEach((long, n) => box('line-hover', (place.stacked ? -8 : left - 24) + n * 5, place.stacked ? -place.lift - 24 : 12 - HIGH, 2, Math.min(long, (age - 320) / 25)));
	};
	const cramp = (x, y) => [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].forEach((n) => [-1, 1].forEach((side) => box('danger', x + side * (17 + 2 * Math.abs(n % 6 - 3)) - 1, y - 12 + n * 2, 3, 2)));

	// ---------- Movement ----------
	// The clock calls act(milliseconds) until that says it is over.
	function play(act) {
		const since = performance.now();
		const tick = () => act(performance.now() - since) ? draw() : rest();
		clearInterval(timer);
		timer = setInterval(tick, 80);
		tick();
	}

	function rest() {
		clearInterval(timer);
		timer = null;
		pose = { ...REST, ...CALM[state.phase] };
		// Between stacked panels there is no edge for the hands to hang over, so he holds up a card.
		if (place.stacked && pose.limp) Object.assign(pose, { grow: 0, limp: 0, card: 'danger' });
		if (state.phase === 'installing') Object.assign(pose, { apart: 1, grow: 1, near: 1, tilt: 0, lift: place.lift });
		draw();
	}

	function match() {
		let tilt = AHEAD;
		return (time) => {
			const near = ramp(time, 480, 640);
			if (near === 1) tilt += (mix(AHEAD, BEATEN, (state.percent || 0) / 100) - tilt) * 0.35;
			pose = {
				...REST, near, apart: ramp(time, 0, 320), grow: ramp(time, 80, 480), lift: mix(16, place.lift, ramp(time, 160, 640)),
				// They sway, they shake, and now and then the installed version fights back.
				tilt: tilt + near * (3 * Math.sin(time / 330) + 45 * Math.max(0, Math.sin(time / 900) - 0.8)),
				bob: near * beat(time), flex: near * (0.6 + 0.8 * Math.sin(time / 260)), extra: near === 1 ? sweat(time) : null,
			};
			return true;
		};
	}

	// The whole page hops, first what is close to the blow.
	function quake() {
		const top = (part) => part.getBoundingClientRect().top;
		hops = [...document.querySelectorAll('#update-dialogue, .side.offer, .group, .section-tabs, .top-bar, .sidebar-header, .px-nav')].map((part) => part.animate(
			[0, -10, 0, -4, 0].map((y) => ({ translate: `0 ${y}px`, easing: 'steps(3)' })),
			{ duration: 480, delay: Math.abs(top(part) - top(table)) * 0.9, composite: 'add' },
		));
	}

	const ENDINGS = {
		done: (from) => (time) => {
			const back = ramp(time, 200, 600), down = ramp(time, 740, 880), up = ramp(time, 1850, 2100), home = ramp(time, 2800, 3150);
			if (down === 1 && !hops.length) quake();
			pose = {
				...REST, near: home ? 0 : 1, grow: 1 - home, apart: 1 - home, lift: mix(place.lift, 40, home), hug: up,
				tilt: mix(mix(mix(from, from + 32, back), -90, down * down), 0, up), sulk: down === 1 ? 3 * (1 - up) : 0,
				bob: down < 1 ? beat(time) : up === 1 ? Math.round(4 * Math.sin((time - 2100) / 75)) : 0,
				extra: down < 1 ? sweat(time) : blow(time - 880),
			};
			return time < 3150;
		},
		failed: (from) => (time) => {
			const stiff = time < 520 ? 1 : 0, home = ramp(time, 2300, 2650);
			pose = {
				...REST, near: 1, grow: place.stacked ? 1 - home : 1, apart: 1 - home, lift: mix(place.lift, 40, home), limp: ramp(time, 520, 860) ** 2,
				tilt: from + stiff * (6 * beat(time) - 3), flex: stiff * 3 * beat(time), extra: stiff ? cramp : null,
				shut: (time > 1250 && time < 1520) || (time > 1750 && time < 1900),
			};
			return time < 2650;
		},
	};

	// ---------- The page ----------
	function measure() {
		const [mine, offer] = ['.side:not(.offer)', '.side.offer'].map((one) => [...pair.querySelectorAll(one)].find((side) => side.offsetWidth));
		const home = pair.getBoundingClientRect();
		const stacked = offer.offsetTop > mine.offsetTop;
		// Stacked panels are only empty at the right, beside what the player has.
		const middle = Math.round(stacked ? offer.offsetWidth - 90 : (mine.offsetWidth + offer.offsetLeft) / 2);
		const top = stacked ? offer.offsetTop : table.offsetTop - pair.offsetTop;
		const text = document.createRange();
		// Smaller windows hide the details meanwhile, so only the version needs its place.
		const ends = [...mine.querySelectorAll(innerWidth > 950 ? '.side-name, dd' : '.side-name')].map((part) => {
			text.selectNodeContents(part);
			return text.getBoundingClientRect().right - mine.getBoundingClientRect().left;
		});
		// The panels make room: they step aside, and what is empty in the player's one folds away.
		// In Releases that is only two lines high. It stays whole there, and they wrestle in front of it.
		const details = mine.querySelector('.source-details');
		const low = stacked && !details.offsetHeight;
		const free = low ? 0 : stacked ? mine.offsetHeight - details.offsetTop - 4 : Math.min(56, mine.offsetWidth - Math.max(...ends) - 16);
		place = {
			stacked, low, left: mine.offsetWidth - middle, right: offer.offsetLeft - middle, high: offer.offsetTop - mine.offsetHeight, tuck: Math.max(0, free),
			// How far a degree of sulking moves the edge where the arm starts
			skew: stacked ? (middle - 34 * PX - mine.offsetWidth / 2) * Math.PI / 180 / PX : 1.6,
			out: stacked ? 0 : Math.min(24, home.left - pair.closest('.content-scroll').getBoundingClientRect().left - 8),
		};
		place.lift = Math.min(71, (stacked ? place.high + (low ? mine.offsetHeight : place.tuck) : top) / PX - 2);
		scene.forEach((canvas) => Object.assign(canvas.style, {
			left: `${Math.round(home.left + middle - HALF * PX) - home.left}px`, top: `${Math.round(home.top + top - HIGH * PX) - home.top}px`,
		}));
	}

	const size = new ResizeObserver(() => {
		if (!pair.offsetWidth) return;
		measure();
		if (timer || ending) draw();
		else rest();  // What he holds up depends on how the panels stand.
	});
	const watch = new MutationObserver(look);
	function look() {
		if (ending && popup.classList.contains('hidden')) {
			play(ending);
			ending = null;
		} else if (scene) draw();  // In other colors, or without sprites
	}

	function leave() {
		size.disconnect();
		watch.disconnect();
		scene?.forEach((canvas) => canvas.remove());
		pair.classList.remove('apart');
		pair.removeAttribute('style');
		scene = state = null;
	}

	function enter() {
		scene = [HIGH, HIGH + UNDER].map((height) => Object.assign(document.createElement('canvas'), { className: 'wrestle', height, ariaHidden: 'true' }));
		pair.append(...scene);
		patrat.src ||= '../../user_files/sprites/front_default_gif/504.gif';
		size.observe(pair);
		[popup, document.body].forEach((element) => watch.observe(element, { attributeFilter: ['class'] }));
		watch.observe(document.documentElement, { attributeFilter: ['data-theme'] });
	}

	window.updateAnimations['developer-armwrestle'] = (next) => {
		const before = state;
		const { view, phase } = state = next;
		if (view === before?.view && phase === before.phase) return;  // The match reads the percentage.
		clearInterval(timer);
		hops.forEach((hop) => hop.cancel());
		hops = [];
		ending = null;
		if (!['source', 'current'].includes(view)) return leave();
		if (!scene) enter();
		measure();
		if (matchMedia('(prefers-reduced-motion: reduce)').matches) rest();
		else if (phase === 'installing') play(match());
		else if (before?.phase === 'installing' && ENDINGS[phase]) {
			ending = ENDINGS[phase](pose.tilt);
			queueMicrotask(look);
		} else rest();
	};
})();
