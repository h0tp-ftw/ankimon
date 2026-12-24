// Developer: an install that seems to go on forever, so somebody runs in a wheel. Zip, a
// ball of fur with a sweatband, naps under the arrow. While something installs the arrow
// is its wheel, and the lamps on the rim light up one by one as the install gets further.
(() => {
	'use strict';
	const CELL = 2;  // Pixels of the page in one of the picture
	const [LEFT, ABOVE] = [20, 30];  // Cells of the canvas to the left of the axle and above it
	const [LAMPS, RIM, TREAD] = [12, 14, 9];  // From the axle to the outside of the lamps, and down to the soles
	const FALL = 760;  // Cells per second, every second
	const DISC = Array.from({ length: 841 }, (_, cell) => [cell % 29 - RIM, Math.floor(cell / 29) - RIM]);  // The wheel's cells
	const INKS = {
		F: '--type-flying', D: '--type-ghost', B: '--type-psychic', O: '--type-fire', o: '--type-fighting', S: '--type-grass',
		R: '--line-hover', r: '--line', L: '--value', H: '--accent-shine', X: '--danger', d: '--bg-darker', W: 'white', K: 'black',
	};

	// Zip is made of parts: [picture, left, top]. The soles are in row 13 when it stands.
	const BODY = ['.....F.F...../...FFFFFFF.../..BBBBBBBBB../.FFFFWWFWWFF./FFFFFWWFWWFF./.FFFFWWFWWFFF/FFFFFFFFFFFF./.FFFFFFFFFFFF/..DFFFFFFFD../...DDDDDDD...', -1, 0];
	const NAP = ['....F.F....../..FFFFFFFFF../.BBBBBBBBBBB./BBKBBKBKBBKBB/FBBKKBBBKKBBF/FFFFFFFFFFFFF/.DFFFFFFFFOOO/..DDDDDDDDOOO', -1, 6];
	const FLAT = ['..FFF.F.FFF../.BBBBBBBBBBB./FFFFWWFFWWFFF/FFFFKKFFKKFFF/FFFFFFFFFFFFF/oooDDDDDDDOOO', -1, 8];
	const EYES = {
		ahead: ['.K..K/.K..K', 5, 4], down: ['KK.KK', 5, 5], cross: ['.K.K.', 5, 4],
		shut: ['FF.FF/FF.FF/KK.KK', 5, 3], dizzy: ['K..K./.K..K/K..K.', 5, 3],
	};
	const [GRIN, GASP] = [['KK', 7, 7], ['KK/BK', 7, 7]];
	const STRIDE = [
		['oo.............../.ooooo....OOO...O/............OOOO.', -3, 8],
		['..ooooo...OO...../.oo........OO..../............OO.../............OOOO.', -3, 10],
		['.....oo..OO....../...ooo...OO....../...o.....O......./.........OOO.....', -3, 10],
		['......OO...ooo.../....OOO......o.../...OO........o.../..OO.........oo..', -3, 10],
	];
	const OTHER = STRIDE.map(([art, ...at]) => [art.replace(/o/gi, (leg) => (leg === 'o' ? 'O' : 'o')), ...at]);
	const ARMS = [['D../.DD', 2, 6], ['D../.DD', 2, 6], ['DD', 5, 8], ['..D/DD.', 7, 6], ['..D/DD.', 7, 6], ['..D/DD.', 7, 6], ['DD', 5, 8], ['D../.DD', 2, 6]];
	const ENDS = { flutter: [['.BB../B..BB/..BB.', -4, 1], ['BB.../..BBB/.BB../B....', -4, 0]], hang: ['BB/B./.B', -1, 2], up: ['B./.B/BB/.B', 0, -2] };
	const DANGLE = ['o..O/o..O/o..O/oo.OO', 4, 10];
	const SPRAWL = ['O.........o/OO.......oo/..O.....o..', 0, 9];
	const ARMS_UP = ['D.............D/D.............D/.D...........D.', -2, 2];
	const SEATED = [['......oo/ooooooo', 4, 11], ['......OO/......OO/OOOOOOO', 3, 11]];
	const [LAMP, SEED] = [['LLL/LHL/LLL', 4, 11], ['SS/SS', 9, 9]];
	const place = ([art, left, top], x, y) => [art, left + x, top + y];
	const lowered = (parts, by) => parts.map((part) => place(part, 0, by));
	const running = (step, eyes = 'ahead') => {
		const legs = [...STRIDE, ...OTHER][step % 8];
		const dip = step % 4 === 2 ? 1 : step % 4 === 0 ? -1 : 0;
		return [legs, ...lowered([ENDS.flutter[(step >> 1) % 2], BODY, EYES[eyes], GRIN, ARMS[step % 8]], dip)];
	};
	const hanging = (eyes) => [DANGLE, ENDS.hang, BODY, EYES[eyes], ['K', 8, 7], ['D/D', 1, 7], ['D/D', 10, 7]];
	const falling = [SPRAWL, ENDS.up, BODY, EYES.cross, GASP, ARMS_UP];
	const sitting = (eyes) => [SEATED[0], ...lowered([ENDS.hang, BODY, EYES[eyes], GRIN], 4), SEATED[1], ['DD', 7, 11]];
	const stooping = [DANGLE, ...lowered([ENDS.hang, BODY, EYES.down, GRIN], 1), ['D./DD/.D', 9, 9], ['SS/SS', 10, 12]];

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const modal = document.getElementById('update-modal');
	let scene = null;

	// Only the light theme has a shine of its own.
	const ink = (name) => (INKS[name].startsWith('--') ? scene.colors.getPropertyValue(INKS[name]) || 'white' : INKS[name]);
	function dot(x, y, name, width = 1, height = 1) {
		scene.pen.fillStyle = ink(name);
		scene.pen.fillRect(LEFT + Math.round(x), ABOVE + Math.round(y), width, height);
	}

	// `x` is the middle of its feet and `y` the floor. In the wheel it can also be carried round.
	function zip(parts, x, y, { turn = 0, flip = false } = {}) {
		const cells = parts.flatMap(([art, left, top]) => art.split('/').flatMap((row, down) => [...row].flatMap((name, along) => (
			name === '.' ? [] : [[(flip ? 5 - left - along : left + along - 5), top + down - 14, name]]))));
		if (!turn) { cells.forEach(([across, up, name]) => dot(x + across, y + up, name)); return; }
		const at = new Map(cells.map(([across, up, name]) => [`${across},${up + TREAD + 1}`, name]));
		const [cos, sin] = [Math.cos(turn), Math.sin(turn)];
		DISC.forEach(([across, down]) => {
			const name = at.get(`${Math.round(across * cos + down * sin)},${Math.round(down * cos - across * sin)}`);
			if (name) dot(across, down, name);
		});
	}

	function wheel(x, y, turn, shining, { size = 1, lost = false, failed = false, fresh = false } = {}) {
		const round = (angle, far, name, width = 1) => {
			const [across, down] = [Math.sin(angle), -Math.cos(angle)].map((way) => way * far * size - (width - 1) / 2);
			dot(x + across, y + down, name, width, width);
		};
		for (let spoke = 0; spoke < 6; spoke += 1) for (let far = 2; far < 10; far += 1) round(turn + spoke * Math.PI / 3, far, 'r');
		DISC.forEach(([across, down]) => { if (Math.floor(Math.hypot(across, down) / size) === 10) dot(x + across, y + down, 'R'); });
		for (let lamp = lost ? 1 : 0; lamp < LAMPS; lamp += 1) {
			const angle = turn + lamp * 2 * Math.PI / LAMPS;
			const on = lamp < shining;
			const swell = fresh && lamp === shining - 1 ? 2 : 0;  // It has just come on
			round(angle, 12.4, on ? (failed ? 'X' : 'L') : 'r', 3 + swell);
			round(angle, 12.4, on ? 'H' : 'd', 1 + swell);
		}
		dot(x - 1, y - 1, 'R', 3, 3);
	}

	function measure() {
		const { canvas } = scene;
		const [pair, arrow] = [canvas.parentElement, document.getElementById('pair-arrow')];
		const box = document.getElementById('update-dialogue').getBoundingClientRect();
		const around = pair.getBoundingClientRect();
		const stacked = getComputedStyle(pair).gridTemplateColumns.split(' ').length === 1;
		const x = Math.round(around.left + arrow.offsetLeft + arrow.offsetWidth / 2);
		// One above the other, the panels have more room under the gap than over it.
		const y = Math.round(around.top + arrow.offsetTop + arrow.offsetHeight / 2) + (stacked ? 9 : 0);
		Object.assign(scene, {
			stacked, floor: Math.floor((box.top - y) / CELL), ledge: (box.right - x) / CELL - 4, edge: Math.ceil((innerWidth - x) / CELL),
			bar: stacked ? 9 : Math.round((arrow.offsetWidth / 2 + parseFloat(getComputedStyle(pair).columnGap)) / CELL),
		});
		Object.assign(canvas, { width: LEFT + scene.edge, height: ABOVE + scene.floor + 24 });
		canvas.style.cssText = `width: ${canvas.width * CELL}px; height: ${canvas.height * CELL}px; left: ${x - around.left - LEFT * CELL}px; top: ${y - around.top - ABOVE * CELL}px`;
	}

	// The axle comes out of the two panels, and goes back into them.
	function axle(out = 1) {
		const long = Math.round(scene.bar * Math.min(1, out));
		[-scene.bar, scene.bar - long].forEach((from) => (scene.stacked ? dot(0, from, 'R', 1, long) : dot(from, 0, 'R', long, 1)));
	}
	// The last lamp waits for the very end.
	const lit = () => Math.floor((scene.percent || 0) * LAMPS / 100);

	function stuck(parts, way) {
		axle();
		wheel(0, 0, scene.turn, lit(), { failed: true });
		zip(parts, 0, TREAD + 1, way);
	}

	// One step of something that falls, bounces on the dialogue box and may roll off its end.
	function fall(thing, step, radius) {
		const ground = thing.x > scene.ledge ? Infinity : scene.floor - radius;
		thing.vy += FALL * step;
		thing.x += thing.vx * step;
		thing.y += thing.vy * step;
		if (thing.y >= ground) Object.assign(thing, { y: ground, vy: thing.vy > 60 ? thing.vy * -0.35 : 0 });
		return thing.y === ground;
	}

	// What happens in each act, `time` seconds after it began and `step` after the last picture.
	const ACTS = {
		nap() { zip([NAP], 0, scene.floor); },
		// It wakes up and jumps into the wheel that opens where the arrow was.
		enter(time) {
			const leap = Math.min(1, Math.max(0, time - 0.2) / 0.3);
			axle(time * 4);
			wheel(0, 0, 0, 0, { size: Math.min(1, 0.3 + time * 3) });
			zip(leap ? running(0) : sitting('ahead'), 0, scene.floor + (TREAD + 1 - scene.floor) * leap - Math.sin(leap * Math.PI) * 9);
			if (leap === 1) begin('run');
		},
		run(time, step) {
			scene.speed += ((scene.percent === null ? 2 : 3.6 + scene.percent / 50) - scene.speed) * Math.min(1, step * 3);
			scene.turn += scene.speed * step;
			if (lit() > scene.had && !still.matches) scene.lighted = time;
			scene.had = lit();
			axle();
			wheel(0, 0, scene.turn, lit(), { fresh: time - scene.lighted < 0.25 });
			// Its legs keep up with the wheel. Now and then it looks how far down the floor is.
			zip(running(Math.floor(scene.turn * 2), time % 5 > 4.85 ? 'shut' : time % 9 > 8.2 ? 'down' : 'ahead'), 0, TREAD + 1);
			if (scene.percent > 55) [0, 0.5].forEach((later) => {
				const fly = (time * 1.6 + later) % 1;
				dot(-6 - fly * 5, -4 - Math.sin(fly * 3) * 3 + later * 3, 'L');  // Sweat
			});
		},
		// Every lamp is lit and the wheel has had enough. It drops one lamp as it goes.
		leave(time, step) {
			const { roller, lamp } = scene;
			scene.turn += (roller.x > 3 ? roller.vx / RIM : 7) * step;
			if (time > 0.3 && fall(roller, step, RIM - 1)) roller.vx = Math.min(360, roller.vx + 420 * step);
			if (time > 0.3 && fall(lamp, step, 0)) lamp.vx *= 0.8;
			if (roller.x > scene.edge + RIM) roller.gone ??= time;
			const alone = time - (roller.gone ?? time);
			if (time < 1) axle(2 - time * 2.5);
			if (!roller.gone) wheel(roller.x + (time < 0.3 ? Math.round(time * 25) % 2 : 0), roller.y, scene.turn, LAMPS, { lost: time > 0.3 });
			if (time > 0.3) zip([LAMP], lamp.x, lamp.y);
			scene.turning = alone < 1.1;
			const drop = Math.min(scene.floor, TREAD + 1 + FALL * Math.max(0, alone - 1.1) ** 2 / 2);
			// Nobody falls before they have looked down.
			if (alone < 0.4) zip(running(Math.floor(time * (alone ? 8 : 18))), 0, drop);
			else if (alone < 1.1) zip(hanging(alone < 0.55 ? 'ahead' : alone < 0.85 ? 'down' : 'cross'), 0, drop);
			else zip(drop < scene.floor ? falling : [FLAT], 0, drop);
			if (drop < scene.floor) scene.landed = time;
			else if (time - scene.landed > 0.3) begin('rest');
		},
		// It stops for a seed. The wheel doesn't.
		trip(time, step) {
			const late = time - 0.45;
			const far = 4 * Math.PI + 0.9;  // Twice round and a little further, and then it swings
			const round = late < 0 ? 0 : late < 1.9 ? far * (1 - (1 - late / 1.9) ** 1.4) : far - 0.9 + 0.9 * Math.cos((late - 1.9) * 7) * Math.exp((1.9 - late) * 2.6);
			scene.turn += late < 0 ? 4 * step : round - (scene.round || 0);
			scene.round = round;
			const parts = late < 0 ? stooping : late < 1.9 ? [...hanging('cross'), GASP, SEED] : [...sitting('dizzy'), SEED];
			stuck(parts, { turn: Math.round(round * 8 / Math.PI) * Math.PI / 8, flip: late >= 1.9 });
			if (late > 3) begin('rest');
		},
		// How it stays: with the lamp in its lap, or in the wheel, facing where it came from.
		rest() {
			if (scene.result === 'done') zip([...sitting('ahead'), place(LAMP, 7, -3), ['DD', 9, 10]], 0, scene.floor);
			else stuck([...sitting('dizzy'), SEED], { flip: true });
		},
	};

	function paint() {
		const now = performance.now() / 1000;
		const step = still.matches ? 0 : Math.min(0.1, now - scene.last);
		scene.last = now;
		scene.pen.clearRect(0, 0, scene.canvas.width, scene.canvas.height);
		ACTS[scene.act](still.matches ? 0 : now - scene.began, step);
		scene.canvas.classList.toggle('turning', scene.turning);
	}
	function begin(act) {
		const now = performance.now() / 1000;
		Object.assign(scene, { act, began: now, last: now, lighted: -1, turning: act === 'rest' ? scene.result === 'failed' : act !== 'nap' });
		clearInterval(scene.timer);
		if (['nap', 'rest'].includes(act) || still.matches) queueMicrotask(() => scene && paint());
		else scene.timer = setInterval(paint, 40);
	}
	// The pop-up with the result covers the page, so the ending waits until it is closed.
	function end() {
		if (!scene?.pending || !modal.classList.contains('hidden')) return;
		scene.pending = false;
		measure();
		Object.assign(scene, { round: 0, roller: { x: 0, y: 0, vx: 10, vy: -75 }, lamp: { x: -6, y: -9, vx: 18, vy: -110 } });
		begin(scene.result === 'done' ? 'leave' : 'trip');
	}

	window.updateAnimations['developer-wheel'] = ({ view, phase, percent }) => {
		if (!['source', 'current'].includes(view)) {
			clearInterval(scene?.timer);
			scene?.watching.forEach((one) => one.disconnect());
			scene?.canvas.remove();
			scene = null;
			return;
		}
		if (!scene) {
			const canvas = Object.assign(document.createElement('canvas'), { className: 'run-wheel', ariaHidden: 'true' });
			document.querySelector('.pair').append(canvas);
			const again = () => requestAnimationFrame(() => { if (scene) { measure(); paint(); } });
			scene = { canvas, pen: canvas.getContext('2d'), colors: getComputedStyle(document.documentElement), turn: 0, speed: 2, percent: 0, had: 0 };
			scene.watching = [[ResizeObserver, again, canvas.parentElement], [MutationObserver, again, document.documentElement, { attributeFilter: ['data-theme'] }],
				[MutationObserver, end, modal, { attributeFilter: ['class'] }]].map(([Watcher, tell, ...what]) => {
				const one = new Watcher(tell);
				one.observe(...what);
				return one;
			});
			measure();
			begin('nap');
		}
		const [at, calm] = [scene.act, still.matches];
		const busy = ['enter', 'run'].includes(at);
		if (phase === 'installing') {
			scene.percent = percent;
			if (!busy) begin(calm || (at === 'rest' && scene.result === 'failed') ? 'run' : 'enter');
			else if (calm) paint();
		} else if (phase === 'done' || phase === 'failed') {
			if (scene.result === phase) return;
			if (phase === 'failed') scene.percent = document.querySelector('#update-progress progress').value;
			Object.assign(scene, { result: phase, pending: busy && !calm });
			clearInterval(scene.timer);
			// Whoever comes back later finds how it ended.
			if (scene.pending) queueMicrotask(end);
			else begin('rest');
			return;
		} else if (at !== 'nap') begin('nap');
		scene.result = '';
	};
})();
