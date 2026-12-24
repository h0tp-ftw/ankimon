/* Developer: every change needs a reviewer. This one is a Peerwit, a bird with a red pen
   that stands far away in the corner and stares. Nobody ever sees it move, but with each
   part of the install it is one size closer, until its eye fills the corner. In the end it
   has backed off just like that, and sits on a panel with one eye open. */
(() => {
	'use strict';

	const NEAR = 7;  // The last size of an install
	const NEARER = [2.2, 7, 4.6, 3.2];  // The ending has two more, and two on the way back, each as a multiple of that size.
	// A last long look, two more jumps, and then it is farther away each time: size and time
	const ENDING = [[7, 750], [8, 450], [9, 700], [10, 300], [11, 300], [8, 220], [7, 240], [6, 220], [5, 220], [4, 220], [3, 220], ['seat', 2400]];
	const PIXEL = [2, 2, 2, 3, 3, 4, 4, 4, 4, 4, 4, 4];
	const PUPIL = [0.4, 0.4, 0.4, 0.42, 0.44, 0.46, 0.5, 0.56, 0.72, 0.94, 0.86, 0.78];
	const SEAT = 4.45;  // From its eyes down to what it sits on, in eyes
	const LIDS = { open: -0.7, half: 0.05, shut: 0.8 };  // How far down, in eyes
	// Far away it is too small to work out, so it is drawn by hand: front, back, eyes shut.
	const TINY = ['...b.b.R/.BBBBBRB/BIIIBIIIB/BIKIBIKIB/BIIINIIIB/bBBBNBBBb/.bPBBBPb/..BPBPb/..BBWBb/...bbb/...N.N/...N.N',
		'.R.b.b/.BRBBBBB/BBBBBBBBB/BBBBBBBBB/BBBBBBBBB/bBBBBBBBb/.bPPPPPb/..BBBBb/..BDBDb/...DbD/...N.N/...N.N',
		'//BBBBBBBBB/BDDDBDDDB/BBBBNBBBB'].map((map) => map.split('/'));
	// The other tones are one of the colors with some black over it.
	const SHADES = { b: ['B', 0.22], D: ['B', 0.45], O: ['B', 0.7], l: ['L', 0.25], i: ['I', 0.25], j: ['I', 0.5], n: ['N', 0.3] };

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const modal = document.getElementById('update-modal');
	const dialogue = document.getElementById('update-dialogue');
	const pair = document.querySelector('.pair');
	const bird = Object.assign(document.createElement('div'), { className: 'peerwit', ariaHidden: 'true' });
	const closed = new MutationObserver(() => modal.classList.contains('hidden') && ending(0));
	let timer = 0;
	let drawn = '';
	let look = null;  // Where the eyes are, and how far their pupils can go
	let player = null;  // Where the pointer was last

	// One path for each tone, a row of equal pixels at a time.
	function paint([left, top, right, bottom], tone) {
		const paths = {};
		for (let y = top; y < bottom; y += 1) {
			for (let x = left, from = left, last = ''; x <= right; x += 1) {
				const next = x < right ? tone(x + 0.5, y + 0.5) || '' : '';
				if (next === last) continue;
				if (last) paths[last] = `${paths[last] || ''}M${from} ${y}h${x - from}v1h${from - x}z`;
				from = x;
				last = next;
			}
		}
		return Object.entries(paths).map(([letter, d]) => {
			const [color, shade] = SHADES[letter] || [letter];
			return `<path class="${color}" d="${d}"/>${shade ? `<path opacity="${shade}" d="${d}"/>` : ''}`;
		}).join('');
	}

	const line = (x, y, x1, y1, x2, y2) => {
		const t = Math.max(0, Math.min(1, ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2)));
		return Math.hypot(x - x1 - t * (x2 - x1), y - y1 - t * (y2 - y1));
	};
	const round = (x, y, width, height, power) => Math.abs(x / width) ** power + Math.abs(y / height) ** power;

	// What is at this place, in eyes from the middle between the two. `eye` is that size in pixels.
	function feathers(x, y, eye, back, sits) {
		const side = Math.abs(x);
		if (sits && !back && y > 4.2 && Math.abs(side - 0.72) < 0.36) return y > 4.85 && Math.abs(Math.abs(side - 0.72) - 0.18) < 0.07 ? 'n' : y < 5.1 ? 'N' : '';
		if (sits && y > SEAT) return back && side < 0.5 && y < 5.4 ? 'D' : '';  // Its tail hangs over the edge.
		const thin = Math.max(0.09, 0.5 / eye);
		const odd = (Math.floor(x * eye) + Math.floor(y * eye)) % 2;
		const row = Math.floor(y * 1.7);
		const across = (((x * 1.3 + row / 2) % 1) + 1) % 1 - 0.5;
		const scale = eye > 7 && Math.abs(y * 1.7 - row - 0.85 + 2 * across * across) / Math.hypot(1.7, 5.2 * across) < 0.55 / eye;
		const shaded = (amount) => amount > 1 || (amount > 0.72 && odd);
		if (!back) {
			if (side / 0.52 + Math.abs(y - 0.78) / 0.5 < 1) return y > 0.8 ? 'n' : 'N';
			if (Math.hypot(side - 1.12, y) < 1.16) return 'D';
			if (side < 1.45 && Math.abs(y - 1.17 - 0.09 * side * side) < thin * 0.7) return 'O';
			if (y > 2.75 && y < 3.75 && side < 0.66) {
				if (y < 3.02) return 'P';
				return Math.min(line(x, y, -0.3, 3.36, -0.08, 3.56), line(x, y, -0.08, 3.56, 0.32, 3.18)) < thin ? 'G' : 'W';
			}
			if (y > 1.4 && y < 2.75 && Math.abs(side - 1.3 * (2.75 - y) / 1.35) < thin * 1.2) return 'P';
		} else if (side < 1.75 && Math.abs(y - 1.55 + 0.1 * side * side) < thin * 1.2) return 'P';
		if (round(x, y + 0.05, 2.45, 1.55, 3) < 1) return shaded(x / 3.4 + y / 1.9 + 0.12) || (scale && (back || y < -0.6)) ? 'b' : 'B';
		if (round(x, y - 3, 1.85, 2.15, 2.5) < 1) {
			if (back) return side < (y - 2.6) * 0.32 ? (Math.abs(side - 0.32) < thin / 2 ? 'O' : 'D') : scale || shaded(x / 2 + 0.3) ? 'D' : 'b';
			const wing = 1.32 - 0.1 * (y - 3) ** 2;
			if (side > wing) return side < wing + 2 * thin || scale ? 'D' : 'b';
			return scale ? 'b' : shaded(x / 2.4 + y / 9 + 0.22) ? 'l' : 'L';
		}
		const crest = Math.min(line(x, y, -0.2, -1.4, -0.62, -2.15), line(x, y, 0.1, -1.4, 0.16, -2.5), line(x, y, 0.45, -1.4, 1, -2.1));
		if (crest < Math.max(0.14, thin)) return 'b';
		if (line(back ? -x : x, y, 1.5, -1, 2.35, -2.55) < Math.max(0.15, thin)) return y < -2.2 ? 'W' : 'R';
		if (side < 0.5 && y > 4.8 && y < 5.6) return 'D';
		if (y > 4.8 && y < 6.3 && (Math.abs(side - 0.68) < thin || (y > 6.3 - 2 * thin && Math.abs(side - 0.78) < 0.42))) return y < 5.55 ? 'n' : 'N';
		return '';
	}

	// The page as its pupil shows it: title, two panels, and how far the bar really is.
	function reflection(size, most) {
		if (size < 7) return `<path class="W" d="M${-Math.ceil(size / 2)} ${-Math.ceil(size / 2)}h${Math.ceil(size / 4)}v${Math.ceil(size / 4)}h${-Math.ceil(size / 4)}z"/>`;
		const wide = Math.round(Math.min(size * 1.25, 58, most) / 2) * 2 + 1;
		const thick = Math.ceil(wide / 40);
		const panel = Math.round((wide - 5 * thick) / 2);
		const high = Math.round(panel * 0.6);
		const bar = high + 2 * thick;
		const block = (x, y, w, h, name = 'glint') => `<rect class="${name}" x="${x - (wide >> 1)}" y="${y - Math.round(wide * 0.3)}" width="${w}" height="${h}"/>`;
		const frame = (x, y, w, h) => block(x, y, w, thick) + block(x, y + h - thick, w, thick) + block(x, y + thick, thick, h - 2 * thick) + block(x + w - thick, y + thick, thick, h - 2 * thick);
		return block(0, -3 * thick, Math.round(wide * 0.3), thick)
			+ [0, wide - panel].map((x) => (high < 5 ? block(x, 0, panel, high)
				: frame(x, 0, panel, high) + block(x + 2 * thick, 2 * thick, Math.round(panel * 0.4), thick, 'word'))).join('')
			+ block(panel + thick, high >> 1, wide - 2 * panel - 2 * thick, thick, 'word')
			+ frame(0, bar, wide, 5 * thick) + block(2 * thick, bar + 2 * thick, wide - 4 * thick, thick, 'word bar');
	}

	// Where it sits in the end: on the upper edge of the panel on the right, between the tabs and the button in the
	// corner. If the panels are above each other, it is a part of the page and sits between them, beside the words.
	function findSeat() {
		const area = (selector) => [...document.querySelectorAll(selector)].filter((element) => element.offsetWidth).map((element) => element.getBoundingClientRect());
		const [[page], [scroller], [button], tabs, [first, panel]] = ['.main-content', '.content-scroll', '#github-link', '.section-tabs button', '.side'].map(area);
		if (panel.top > first.top) return { ground: Math.round(panel.top - first.top), middle: Math.round(panel.width - 44), eye: 5.5, inside: true };
		const [left, right] = [Math.max(panel.left, tabs.at(-1).right) + 12, button.left - 12];
		return { ground: Math.round(panel.top), middle: Math.round((left + right) / 2), eye: Math.min((panel.top - page.top - 8) / 7.1, (right - left) / 5.4, 14) / 2, gone: panel.top < scroller.top };
	}

	function draw(stage, back) {
		const [wide, high] = [innerWidth, innerHeight];
		const seat = stage === 'seat' && findSeat();
		// In a small window the dialogue box is the ground, and there it stands in front of the panels.
		const box = dialogue.getBoundingClientRect();
		const small = high - box.bottom < 120;
		const ground = seat ? seat.ground : small ? Math.max(200, Math.round(box.top)) : high;
		bird.classList.toggle('gone', Boolean(seat.gone));
		const key = [stage, back, wide, high, ground, seat.middle].join();
		if (key === drawn) return;
		drawn = key;
		if (seat.inside) pair.append(bird); else dialogue.before(bird);
		bird.classList.toggle('small', small);
		bird.classList.toggle('seated', Boolean(seat));
		const pixel = PIXEL[stage] || 2;
		look = null;
		if (!stage) {
			const part = (map, from, to) => paint([0, from, 9, to], (x, y) => (map[Math.floor(y)] || '')[Math.floor(x)]?.replace('.', ''));
			const map = TINY[back ? 1 : 0];
			bird.innerHTML = `<svg viewBox="0 0 9 12" width="18" height="24">${part(map, 0, 12)}${back ? '' : `<g class="tiny-lids">${part(TINY[2], 2, 5)}</g>`}</svg>`;
			bird.style.left = `${wide - 50}px`;
			bird.style.top = `${ground - 24}px`;
			return;
		}
		// Every size is as many times larger as the one before it.
		const last = Math.min(1.5 * high, 240 + wide);
		const height = stage > NEAR ? last * NEARER[stage - NEAR - 1] : 24 * (last / 24) ** (stage / NEAR);
		const eye = seat.eye || height / 8.9 / pixel;
		const apart = Math.round(1.12 * eye);
		// Its feet leave the window when it comes close. In the end one eye stays where it is.
		const free = small ? 220 : high - box.bottom;
		const up = Math.round(seat ? SEAT * eye : Math.min(6.3 * eye, Math.max(110, free * 0.55) / pixel));
		const right = stage < 6 ? 26 + 2.6 * eye * pixel : stage === 6 ? 2.2 * eye * pixel : 1.3 * last / 8.9 - apart * pixel;
		const x = Math.round((seat.middle ?? wide - right) / pixel);
		const area = [Math.max(-x, -Math.ceil(2.8 * eye)), Math.max(up - Math.ceil(ground / pixel), -Math.ceil(2.9 * eye)),
			Math.min(Math.ceil(wide / pixel) - x, Math.ceil(2.8 * eye)), up + (seat && Math.ceil(eye))];
		const tone = (px, py) => feathers(px / eye, py / eye, eye, back, seat);
		let picture = paint(area, (px, py) => tone(px, py) || ([[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => tone(px + dx, py + dy)) ? 'O' : ''));
		if (!back) {
			const hole = (PUPIL[stage] || 0.5) * eye;
			const spot = [-eye - 2, -eye - 2, eye + 2, eye + 2].map(Math.round);
			const iris = paint(spot, (px, py) => {
				const far = Math.hypot(px, py) / eye;
				const ray = Math.sin(Math.atan2(py, px) * 26) + Math.sin(Math.atan2(py, px) * 11 + 2);
				return far > 1 ? '' : far > 0.93 && eye > 6 ? 'j' : eye > 9 && (ray > 1.1 - far || far * eye < hole + 0.1 * eye) ? 'i' : 'I';
			});
			const pupil = paint(spot, (px, py) => (Math.hypot(px, py) < hole ? 'K' : '')) + reflection(hole, 2.6 * last / 8.9 / pixel - 4);
			const lids = Object.entries(LIDS).map(([name, down]) => `<g class="lid ${name}">${paint(spot, (px, py) => (
				Math.hypot(px, py) > eye * 1.06 || py > down * eye ? '' : py > down * eye - Math.max(1, eye / 9) ? 'O' : name === 'open' ? 'b' : 'B'))}</g>`).join('');
			picture += [-apart, apart].map((at) => `<g transform="translate(${at})">${iris}<g class="pupil">${pupil}</g>${lids}</g>`).join('');
			look = { x: x * pixel, y: ground - up * pixel, far: seat || stage > NEAR ? 0 : Math.round((1 - PUPIL[stage]) * eye * 0.6) };
		}
		const [width, tall] = [area[2] - area[0], area[3] - area[1]];
		bird.innerHTML = `<svg viewBox="${area[0]} ${area[1]} ${width} ${tall}" width="${width * pixel}" height="${tall * pixel}">${picture}</svg>`;
		bird.style.left = `${(x + area[0]) * pixel}px`;
		bird.style.top = `${ground - (up - area[1]) * pixel}px`;
		stare();
	}

	// It stares at the player, who is where the pointer is.
	function stare(event) {
		player = event || player;
		if (!look || !player || still.matches) return;
		const [x, y] = [player.clientX - look.x, player.clientY - look.y];
		const far = Math.max(Math.hypot(x, y), 200);
		bird.style.setProperty('--look', `${Math.round(x / far * look.far)}px, ${Math.round(y / far * look.far)}px`);
	}

	let shown = { phase: '' };
	const redraw = () => draw(shown.stage, shown.phase === 'failed');

	function ending(beat) {
		if (!modal.classList.contains('hidden')) {
			closed.observe(modal, { attributes: true, attributeFilter: ['class'] });
			return;
		}
		if (!ENDING[beat]) { stop(); return; }
		[shown.stage] = ENDING[beat];
		bird.dataset.beat = shown.stage === 'seat' ? 'seat' : beat;
		redraw();
		timer = setTimeout(ending, ENDING[beat][1], beat + 1);
	}

	function stop() {
		clearTimeout(timer);
		closed.disconnect();
		removeEventListener('pointermove', stare);
		delete bird.dataset.beat;
	}

	window.updateAnimations['developer-closer'] = ({ view, phase, percent }) => {
		if (!['source', 'current'].includes(view)) {
			stop();
			bird.remove();
			['resize', 'scroll'].forEach((name) => removeEventListener(name, redraw, true));
			shown = { phase: '' };
			drawn = '';
			return;
		}
		if (!shown.phase) {
			['resize', 'scroll'].forEach((name) => addEventListener(name, redraw, true));
		}
		const worked = shown.phase === 'installing';
		if (['done', 'failed'].includes(phase) && shown.phase === phase) { redraw(); return; }
		stop();
		const reached = phase === 'installing' ? percent || 0 : phase === 'failed' ? document.querySelector('#update-progress progress').value : 0;
		let stage = Math.min(NEAR, Math.floor(reached / 100 * (NEAR + 1)));
		if (still.matches && phase === 'installing') stage = 3;
		if (still.matches && ['done', 'failed'].includes(phase)) stage = 'seat';
		else if (phase === 'done' && worked) stage = NEAR;
		if (phase === 'installing') addEventListener('pointermove', stare);
		shown = { phase, stage };
		bird.dataset.phase = phase;
		bird.style.setProperty('--full', phase === 'done' ? 1 : reached / 100);
		redraw();
		// The result opens over the page in a moment, and the ending waits for it to close.
		if (stage === NEAR && phase === 'done') timer = setTimeout(ending, 200, 0);
		// After a failure it has turned its back, and that is also how it sits.
		if (stage && phase === 'failed') timer = setTimeout(ending, 1100, ENDING.length - 1);
	};
})();
