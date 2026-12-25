// Pre-release: Electrode sits between the panels while a spark eats the fuse on its head, which runs
// once around the window. If the install works, the page blows up and the explosion runs backwards until
// all is whole, but for the smoke, which clears slowly, and the soot. If not, the fuse was a dud: Electrode
// rolls away, a broom sweeps up the ash, and then somebody looks over the edge of the box again.
(() => {
	'use strict';
	// Where each picture starts on Electrode, which is 26 squares wide, and its rows.
	const ART = {
		mad: ['4 4', '###..........###', '..###......###..', '....##....##....', '.....##..##.....'],
		sad: ['4 4', '....##....##....', '..###......###..', '##............##'],
		wide: ['4 4', '.wwww......wwww.', 'wwwwww....wwwwww', 'wwwwww....wwwwww', 'wwwwww....wwwwww', 'wwwwww....wwwwww', '.wwww......wwww.'],
		dots: ['7 9', '##......##', '##......##', '##......##'],
		shut: ['4 8', 'wwwwww....wwwwww'],
		smirk: ['5 16', '#............###', '.##.......###w#.', '...#######www#..', '.........####...'],
		grin: ['4 15', '##..............##', '.################.', '.#wwwtwwwtwwwtww#.', '..#wwtwwwtwwwtw#..', '...##wtwwtwwt##...', '.....########.....'],
		laugh: ['4 14', '##..............##', '.################.', '.#wwwtwwwtwwwtww#.', '.#wwwtwwwtwwwtww#.', '..#rrrrrrrrrrrr#..',
			'..##wtwwtwwtww##..', '....#wtwwtwww#....', '.....########.....'],
		tape: ['8 0', '.nnnnnnnn.', 'nnnnnnnnnn', 'nnbnnbnnbn', '.nnnnnnnn.'],
		stub: ['12 -5', '..bnb', '.nb..', '.bn..', '.nb..', '.bn..'],
		star: ['-4 -4', '....2....', '.3..2..3.', '..2.1.2..', '...111...', '221111122', '...111...', '..2.1.2..', '.3..2..3.', '....2....'],
		broom: ['-5 -3', 'n.nn.nn.nn', 'nnbnnbnnbn', 'nnbnnbnnbn', '.nbnnbnnb.', '..rrrrrr..', ...Array(8).fill('....bb....')],
	};
	const TONES = {
		'#': 'black', w: 'white', t: 'var(--type-steel)', r: 'var(--type-fighting)', d: 'var(--type-fighting); fill-opacity: 0.6',
		f: 'var(--type-fire)', n: 'var(--type-normal)', b: 'var(--type-dark)', a: 'var(--line)', 1: 'var(--flame-1)', 2: 'var(--flame-2)', 3: 'var(--flame-3)',
	};
	// The fuse is twisted from two threads, and only one of them leaves ash.
	const CORD = Array.from({ length: 16 }, (_, n) => [[0, 1].includes((n % 4 - Math.floor(n / 4) + 4) % 4) ? 'b' : 'n', n % 4, Math.floor(n / 4)]);
	const FACES = {
		peek: 'mad dots tape stub', smirk: 'mad dots tape smirk', grin: 'mad dots tape grin', laugh: 'mad dots tape laugh',
		sorry: 'sad dots tape', sad: 'sad dots tape grin', soot: 'wide dots grin', shut: 'shut grin',
	};
	const RAMPS = [[1, 2, 3, 3], [0, 1, 2, 3], [0, 1, 5, 6], [4, 5, 6, 7]];  // From fire to smoke, each from shade to light
	const [TICK, FAR, ALONE, HAZE] = [60, 13, 15, 32];  // Milliseconds, then ticks: until all is out of sight, how long it stays away, and how long the smoke does
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const pair = document.querySelector('.pair');
	const app = document.querySelector('.app-container');
	const scroller = document.querySelector('.content-scroll');
	const moved = () => (scene.clock ? settle() : lay());
	const size = () => [innerWidth, innerHeight, pair.offsetHeight].join();
	const resize = new ResizeObserver(() => { if (scene.size !== size()) moved(); });
	const themed = new MutationObserver(moved);
	let scene = null;
	let state = {};

	function picture(squares) {
		const tones = {};
		squares.forEach(([tone, x, y]) => { tones[tone] = `${tones[tone] || ''}M${x} ${y}h1v1h-1z`; });
		return Object.keys(tones).filter((tone) => TONES[tone]).map((tone) => `<path style="fill: ${TONES[tone]}" d="${tones[tone]}"/>`).join('');
	}

	function draw(name) {
		const [at, ...rows] = ART[name];
		return `<g class="${name}"><g transform="translate(${at})">${picture(rows.flatMap((row, y) => [...row].map((tone, x) => [tone, x, y])))}</g></g>`;
	}

	// White above, red below, and the light comes from the upper left. Under it is what an explosion leaves.
	function ball() {
		const squares = Array.from({ length: 26 * 26 }, (_, n) => {
			const [x, y] = [n % 26, Math.floor(n / 26)];
			const from = (cx, cy) => Math.hypot(x + 0.5 - cx, y + 0.5 - cy);
			const seam = 11.5 + 3.2 * Math.cos((x - 12.5) / 9);
			if (from(13, 13) > 12) return [from(13, 13) > 13 ? '.' : '#', x, y];
			if (y < seam) return [from(10, 10.5) > 10.6 ? 't' : 'w', x, y];
			return [from(10.5, 10) > 13.6 ? 'd' : y < seam + 2 && x > 2 && x < 19 ? 'f' : 'r', x, y];
		});
		return `${picture(squares.map(([tone, x, y]) => [tone === '.' ? tone : '#', x, y]))}<g class="ball">${picture(squares)}</g>`;
	}

	function build() {
		clear();
		const crumbs = ['24px 12px', '-21px 15px', '9px 30px', '-12px -18px', '18px -15px'].map((to) => `<path class="crumb" style="--to: ${to}" d="M0 0h1v1h-1z"/>`);
		const stage = Object.assign(document.createElement('div'), { className: 'fuse-stage', ariaHidden: 'true' });
		stage.innerHTML = `<div class="fuse-page"></div><svg class="fuse-line" shape-rendering="crispEdges">
			<pattern id="fuse-cord" width="4" height="4" patternUnits="userSpaceOnUse">${picture(CORD)}</pattern>
			<pattern id="fuse-ash" width="4" height="4" patternUnits="userSpaceOnUse">${picture(CORD.map(([tone, x, y]) => [tone === 'b' ? 'a' : '.', x, y]))}</pattern>
			<path class="ash"/><path class="cord"/>
			<g class="spark">${draw('star')}${crumbs.join('')}</g>${draw('broom')}</svg><canvas class="soot"></canvas><canvas class="smoke"></canvas><div class="fuse-page"></div>
			<svg class="electrode" viewBox="0 0 26 26" shape-rendering="crispEdges" aria-hidden="true"><g class="body">
			${ball()}${Object.keys(ART).slice(0, 10).map(draw).join('')}</g></svg>`;
		document.body.append(stage);
		const [electrode, line, cord, canvas, dots] = ['.electrode', '.fuse-line', '.cord', '.smoke', '.dots'].map((part) => stage.querySelector(part));
		scene = { stage, electrode, line, cord, canvas, dots };
		electrode.dataset.section = state.section;
		pair.append(electrode);
	}

	// The fuse and the soot are drawn for one window, and follow the page when it scrolls.
	function follow() {
		lay();
		[pair, document.documentElement].forEach((element) => resize.observe(element));
		themed.observe(document.documentElement, { attributeFilter: ['data-theme'] });
		scroller.addEventListener('scroll', moved);
	}

	function clear() {
		if (!scene) return;
		stop();
		[resize, themed].forEach((observer) => observer.disconnect());
		scroller.removeEventListener('scroll', moved);
		[scene.stage, scene.electrode, scene.haze].forEach((part) => part?.remove());
		scene = null;
	}

	// The way of the fuse: once around the window and in to Electrode's head, past the tabs. Where the
	// panels stack, it comes in between them. If Electrode scrolls away, the end stays under the tabs.
	function lay() {
		const px = Number(getComputedStyle(scene.stage).getPropertyValue('--px'));
		const arrow = pair.querySelector('.pair-arrow').getBoundingClientRect();
		const [x, y] = [Math.round(arrow.x + arrow.width / 2), Math.round(arrow.y + arrow.height / 2)];
		const [edge, right, bottom] = [3 * px, innerWidth - 3 * px, innerHeight - 3 * px];
		const [above, over, level, top] = [pair.getBoundingClientRect().top - 2 * px, y - 16 * px, y, y - 12 * px]
			.map((at) => Math.round(Math.max(scroller.getBoundingClientRect().top, at)));
		const free = Math.max(x, Math.round(document.querySelector('.section-tabs:not([hidden]) button:last-child').getBoundingClientRect().right) + 14);
		const points = innerWidth <= 535
			? [[right, level + 24], [right, bottom], [edge, bottom], [edge, edge], [right, edge], [right, level], [x + 17 * px, level], [x + 17 * px, over], [x, over], [x, top]]
			: [[free + 24, edge], [right, edge], [right, bottom], [edge, bottom], [edge, edge], [free, edge], [free, above], [x, above], [x, top]];
		const way = `M${points.join('L')}`;
		scene.line.querySelectorAll('.ash, .cord').forEach((path) => path.setAttribute('d', way));
		const length = scene.cord.getTotalLength();
		Object.assign(scene, { px, x, y, length, size: size() });
		scene.stage.style.cssText = `--x: ${x}px; --y: ${y}px; --length: ${length}px; --way: path("${way}")`;
		scene.line.querySelectorAll('pattern').forEach((pattern) => pattern.setAttribute('patternTransform', `scale(${px})`));
		burn(scene.burnt || 0);
		if (scene.haze) scorch();
	}

	// Burns the fuse down to here, but the last inch waits for the result. Electrode never takes its eyes off the spark.
	function burn(share) {
		const { cord, length, x, y } = scene;
		const spent = share < 1 ? Math.round(Math.min(share * length, length - 50)) : length;
		const spark = cord.getPointAtLength(spent);
		const far = Math.hypot(spark.x - x, spark.y - y);
		scene.burnt = share;
		scene.line.style.setProperty('--fuse-burnt', spent);
		scene.dots.style.translate = `${Math.round((spark.x - x) / far * 2)}px ${Math.round((spark.y - y) / far)}px`;
	}

	function face(name) {
		scene.electrode.dataset.face = name;
		scene.electrode.querySelectorAll('.body > g:not(.ball)').forEach((part) => {
			part.style.display = FACES[name].split(' ').includes(part.classList[0]) ? '' : 'none';
		});
		if (['sorry', 'sad', 'soot', 'shut'].includes(name)) scene.dots.style.translate = '';  // Now it looks at the player.
	}

	// A cloud from the bang (0) until it is gone (1). One from Electrode's head is cold from the start.
	const cloud = (age, count, size, above = 0, cold = above) => Array.from({ length: age < 1 ? count : 0 }, (_, n) => {
		// Steps of the golden angle spread the puffs without a table.
		const cell = 2 * scene.px, reach = (0.1 + (n * 0.755) % 1) * size * (1 - (1 - age) ** 2.4);
		return [scene.x / cell + Math.cos(n * 2.4) * reach, (scene.y - above) / cell + Math.sin(n * 2.4) * reach * 0.9 - age * age * size * 0.2,
			size * (0.13 + 0.17 * ((n * 0.57) % 1)) * Math.min(1, age * 4) * Math.sqrt(Math.min(1, (1 - age) * 1.7)), cold ? 3 : Math.min(3, Math.floor(age * 5 + (n % 4) * 0.35))];
	});

	// Round puffs in blocks of two pixels. Each has its place, its radius and its ramp.
	function smoke(puffs, canvas = scene.canvas) {
		const cell = 2 * scene.px;
		const [width, height] = [innerWidth, innerHeight].map((length) => Math.ceil(length / cell));
		const pen = canvas.getContext('2d', { willReadFrequently: true });
		Object.assign(canvas, { width, height }).style.width = `${width * cell}px`;
		const colors = ['--type-fighting', '--type-fire', '--type-electric', '--flash', '--smoke-1', '--smoke-2', '--smoke-3', '--smoke-4'].map((name) => {
			pen.fillStyle = getComputedStyle(scene.stage).getPropertyValue(name);
			pen.fillRect(0, 0, 1, 1);
			return new Uint32Array(pen.getImageData(0, 0, 1, 1).data.buffer)[0];
		});
		const image = pen.createImageData(width, height);
		const pixels = new Uint32Array(image.data.buffer);
		const depth = new Float32Array(pixels.length);
		puffs.forEach(([atX, atY, radius, ramp], n) => {
			for (let row = Math.max(0, Math.ceil(atY - radius)); row < Math.min(height, atY + radius); row += 1) {
				for (let column = Math.max(0, Math.ceil(atX - radius)); column < Math.min(width, atX + radius); column += 1) {
					const [dx, dy, spot] = [(column - atX) / radius, (row - atY) / radius, row * width + column];
					const lift = (1 - dx * dx - dy * dy) * radius;
					if (lift <= 0 || lift + n % 5 <= depth[spot]) continue;
					depth[spot] = lift + n % 5;
					const light = Math.floor(1.9 - 1.3 * dx - 1.7 * dy + ((row + column) % 2 ? 0.25 : -0.25));
					pixels[spot] = colors[RAMPS[ramp][Math.max(0, Math.min(3, light))]];
				}
			}
		});
		pen.putImageData(image, 0, 0);
	}

	// What stays of it: a bank of smoke along the floor, behind the page, and soot on the edges that were close.
	function scorch() {
		const { stage, haze, px, x, y } = scene;
		const [wide, high] = [innerWidth, innerHeight].map((length) => length / 2 / px);
		smoke(Array.from({ length: Math.ceil(wide / 6) }, (_, n) => {
			const [along, big] = [(n * 0.618) % 1, (n * 0.37) % 1];
			const radius = 5 + 10 * big * (0.4 + Math.abs(along - 0.5));
			return [along * wide, high - radius * (0.2 + 0.6 * ((n * 0.53) % 1)), radius, 3];
		}), haze);
		const soot = stage.querySelector('.soot');
		Object.assign(soot, { width: innerWidth / px, height: innerHeight / px }).style.width = `${soot.width * px}px`;
		const pen = soot.getContext('2d');
		const top = scroller.getBoundingClientRect().top / px;
		[...document.querySelectorAll('.side-frame, #update-dialogue')].forEach((frame) => {
			const [left, up, right, down] = ['left', 'top', 'right', 'bottom'].map((side) => Math.round(frame.getBoundingClientRect()[side] / px));
			for (let row = Math.max(up, Math.ceil(top)); row < down; row += 1) {
				for (let column = left; column < right; column += 1) {
					const deep = Math.min(column - left, right - 1 - column, row - up, down - 1 - row);
					if (deep > 3) { column = right - 5; continue; }
					const grain = (column * 73 + row * 179 + column * row * 7) % 17 / 17;
					const black = 1.25 - Math.hypot(column - x / px, row - y / px) / 95 - deep * 0.22 - grain * 0.5;
					if (black <= 0) continue;
					pen.globalAlpha = black > 0.5 ? 0.85 : black > 0.25 ? 0.6 : 0.35;
					pen.fillRect(column, row, 1, 1);
				}
			}
		});
	}

	// The page once for every square of it, and each copy shows only its own. The real one stays in place, unseen.
	function shatter() {
		const side = 40 * scene.px;
		const page = app.cloneNode(true);
		// What is typed there is nobody else's business, and that includes a copy.
		page.querySelectorAll('[type="password"]').forEach((field) => { field.value = ''; field.removeAttribute('id'); });
		if (state.section !== 'pre-release') {  // A copy of a dropdown forgets what was chosen, and here that may name the version.
			const [real, copies] = [app, page].map((part) => part.querySelectorAll('select'));
			real.forEach(({ value }, index) => [...copies[index]].forEach((option) => option.toggleAttribute('selected', option.value === value)));
		}
		page.querySelectorAll('[hidden], .hidden, .electrode').forEach((part) => part.remove());
		scene.chunks = [];
		for (let top = 0; top < innerHeight; top += side) {
			for (let left = 0; left < innerWidth; left += side) {
				const n = scene.chunks.length;
				const chunk = Object.assign(document.createElement('div'), { className: 'fuse-chunk' });
				chunk.style.cssText = `left: ${left}px; top: ${top}px; width: ${side}px; height: ${side}px`;
				chunk.appendChild(page.cloneNode(true)).style.cssText = `left: ${-left}px; top: ${-top}px`;
				const [dx, dy, near] = [left + side / 2 - scene.x, top + side / 2 - scene.y, (n * 5) % 7 / 10];
				scene.stage.querySelector(near > 0.45 ? '.smoke ~ .fuse-page' : '.fuse-page').append(chunk);  // A few fly in front of the smoke.
				scene.chunks.push({ chunk, dx, dy, near, turns: (n * 7) % 5 - 2 });
			}
		}
		const { scrollTop } = scroller;
		scene.stage.querySelectorAll('.content-scroll').forEach((copy) => { copy.scrollTop = scrollTop; });
		app.classList.add('fuse-gone');
		scene.stage.append(scene.electrode);
	}

	function fly(age) {
		const push = (Math.hypot(innerWidth, innerHeight) + 200) * (1 - (1 - age) ** 1.15);
		scene.chunks.forEach(({ chunk, dx, dy, near, turns }) => {
			const go = push * (0.65 + near / 2) / Math.hypot(dx, dy);
			chunk.style.transform = `translate(${Math.round(dx * go)}px, ${Math.round(dy * go + 260 * age * age)}px) rotate(${Math.round(turns * age * 3) * 90}deg) scale(${1 + near * age})`;
		});
	}

	// An ending has one clock, so that the explosion can run backwards. Whoever goes on doesn't wait for it.
	function run(play) {
		let tick = 0;
		const next = () => play(tick++);
		scene.clock = setInterval(next, TICK);
		['keydown', 'pointerdown'].forEach((kind) => addEventListener(kind, settle, true));
		next();
	}
	function end() {
		stop();
		face('laugh');
		scene.stage.dataset.act = 'rush';
		burn(1);
		run(state.phase === 'done' ? bang : dud);
	}

	function stop() {
		scene.clock = clearInterval(scene.clock);
		app.classList.remove('fuse-gone');
		['keydown', 'pointerdown'].forEach((kind) => removeEventListener(kind, settle, true));
	}

	function pose(name) {
		build();
		scene.stage.dataset.act = name === 'soot' ? 'soot' : 'over';
		face(name);
		if (name !== 'soot') return;
		app.append(scene.haze = Object.assign(document.createElement('canvas'), { className: 'fuse-haze', ariaHidden: 'true' }));
		scene.stage.querySelectorAll('.spark, .broom').forEach((part) => part.remove());
		scene.burnt = 1;
		follow();
	}

	// How it stays: the page is whole, with Electrode on it.
	const settle = () => pose(state.phase === 'done' ? 'soot' : 'sorry');

	// The page falls back into its place with a cloud of dust, which gets thinner and thinner.
	const dust = (tick) => cloud(0.12 + 0.88 * (1 - (1 - tick / HAZE) ** 1.5), 44, 0.045 * Math.hypot(innerWidth, innerHeight) + 14, 0, true);

	// Electrode swells until the page cracks. Everything flies off, and after a moment alone it all comes back.
	function bang(tick) {
		const { stage, electrode, canvas, px } = scene;
		const flown = tick - 14;
		const back = 2 * FAR + ALONE - flown;
		if (tick === 8 || tick === 11) electrode.style.setProperty('--swell', tick < 11 ? 1 : 2);
		if (tick === 11) shatter();
		if (flown === 0) stage.dataset.act = 'bang';
		if (flown === 1) canvas.before(electrode);  // The smoke hides how it changes.
		if (flown === 4 || flown === FAR + 9) face('soot');
		if (flown === FAR + 7) face('shut');
		if (back === 4) electrode.style.setProperty('--swell', 0);
		if (tick > 11) {
			// The smoke is still there when the last square is gone, and only just before Electrode is alone it has cleared.
			const age = flown > 0 ? Math.min(flown, back) / FAR : (tick - 11) * 0.005;
			if (age <= 1) fly(age);
			smoke([...cloud(age < 0.4 ? age : 0.4 + (age - 0.4) * 0.6 / (ALONE * 0.4 / FAR + 0.6), 56, 0.07 * Math.hypot(innerWidth, innerHeight) + 24),
				...(age > 1 ? cloud((flown - FAR) / ALONE, 4, 12, 65 + 13 * px) : back < 6 ? dust(6 - back) : [])]);
		}
		if (back) return;
		settle();
		run(clearUp);
	}
	// The last smoke comes out of Electrode's head, and it blinks once more.
	function clearUp(tick) {
		const late = tick - HAZE;
		smoke(late < 0 ? dust(tick + 6) : cloud(late / 11, 4, 9, 17 * scene.px));
		if (late === 5) face('shut');
		if (late === 8) face('soot');
		if (late === 11) stop();
	}

	// The spark arrives and goes out. The grin turns upside down, Electrode rolls off along the top of the
	// dialogue box, and a broom goes the way of the spark.
	function dud(tick) {
		const { stage, electrode, line, px, y, length } = scene;
		const out = tick - 28;
		if (tick === 12) stage.dataset.act = 'out';
		if (tick >= 12 && tick <= 21) smoke(cloud((tick - 12) / 9, 4, 9, 17 * px));
		if (tick === 21) face('sad');
		if (out < 0) return;
		if (!out) {
			stage.append(electrode);
			stage.dataset.act = 'sweep';
			line.style.setProperty('--fuse-swept', length);
		}
		const floor = innerWidth > 535 ? document.getElementById('update-dialogue').getBoundingClientRect().top - 13 * px - y : 0;
		const way = Math.max(0, out - 2) * 10 * px;
		electrode.style.translate = `${way}px ${Math.min(floor, out * out * 3)}px`;
		electrode.firstChild.style.rotate = `${Math.floor(way / 20 / px) * 90}deg`;
		if (out === 22) settle();
	}

	window.updateAnimations['pre-release-fuse'] = (next) => {
		const { view, phase, percent } = next;
		const last = state.view === view ? state.phase : '';
		state = next;
		if (view !== 'pre-release' || !['idle', 'installing', 'done', 'failed'].includes(phase)) return clear();
		if (phase === 'installing') {
			if (phase !== last) {
				build();
				scene.stage.dataset.act = last ? 'lit' : 'burning';
				scene.electrode.classList.toggle('up', Boolean(last));
				follow();
			}
			if (percent !== null) burn(Math.min(0.9999, percent / 100));
			face(percent < 35 ? 'smirk' : percent < 70 ? 'grin' : 'laugh');
		} else if (phase !== last) {
			if (phase === 'idle') return pose('peek');
			if (last !== 'installing' || still.matches) return settle();
			end();
		}
	};
})();
