/* Developer: technical debt. A slot in the dialogue box prints a receipt with a line for every
   4% of the install, and each line pushes the paper further down, past the end of the window.
   Meowth peeks out from behind it. At the end he reads all of it, and he is in no hurry to pay. */
(() => {
	'use strict';
	const WIDE = 88;  // The paper. All sizes are pixels of the drawings, which are 3px on the page, or 2px.
	const STEP = 4;  // Percent on one line
	const BITS = ['A BIT', 'A BIT MORE', 'ANOTHER BIT', 'STILL A BIT', 'A GOOD BIT', 'A TINY BIT', 'ONE MORE BIT', 'MAKES A BYTE'];  // Eight of them
	// The receipt's own letters: columns of five pixels, one base 32 digit each, the lowest bit on top
	const FONT = Object.fromEntries(('Au5u Bvla Cvhh Dvhe Evlh Fv51 Gvht Hv4v Iv Jogv Kv4r Lvgg Mv242v Nv24v Ovhv Pv57 Qf9v Rv5r Snlt T1v1 Uvgv Vfgf Wv848v '
		+ 'Xr4r Y3s3 Zplj 0vhv 12v 2tln 3hlv 474v 5nlt 6vlt 711v 8vlv 9nlv #avava %p4j .g ,g8 -44 /o43 _ggg :a (eh )he +4e4').split(' ').map((letter) => [letter[0], letter.slice(1)]));

	// Meowth: o outline, k fur, p ear, c cream, s its shade, g gold, y its light, w white, b black,
	// t tongue, f feet, a sweat, e and r paper. What is the same on both sides is drawn once and mirrored.
	const SKULL = '.......oo.......s/......okko.......s/......okkko......s/.....okkkkko.....s/.....okpkkkko....s/.....okppkkkko...s/.....okpppkkkko..s/'
		+ '.....okppppkkkooooos/.....okkpppkooccccoooo/......okkppoccccccscccc/......okkpoccccccccccc/.......okocccccccccccc/.......occcccccccccccc/......occccccccccccccc/'
		+ '.....occcccccccccccccc/.....occcccccccccccccc/....occccccccccccccccc/ssssoccccccccccccccccc/....occccccccccccccccc/....occccccccccccccccc/....occccccccccccccccc/'
		+ '.sssoccccccccccccccccc/s...osccccccccccccccss/.....osccccccccccccccc/.....osscccccccccccccc/......osscccccccccccss/.......oosssccccssssss/.........ooossssssssss/............oooooooooo';
	const COIN = '..oo/.ogg/oggy/oggg/oyyg/oggg/oggg/oyyg/oggg/oggg/.oog/...o';
	const EYES = { open: ['..ooo/.owwwo/owwwwwo/owwwwwo/owwwwwo/owwwwwo/.owwwo/..ooo', 14], shut: ['..ooo/.ooooo/oo...oo/o.....o', 16], tight: ['oo/..oo/....oo/..oo/oo', 16] };
	const MOUTHS = {
		smile: ['o......oo......o/.oooooo..oooooo/..w..........w', 14, 24], gasp: ['.oooo/obbbbo/obbbbo/obttbo/.oooo', 19, 23], frown: ['..oooooo/.o......o/o........o', 17, 24],
		grin: ['oo................oo/.oooooooooooooooooo/..owwowwwwwwwwowwo/..obbbbbbbbbbbbbbo/...obbttttttttbbo/....oottttttttoo/......oooooooo', 12, 22],
	};
	const BODY = '....oooooooo/...occcccccc/...occcccccc/...occcccccc/...osccccccc/...osccccccc/....osccccss/.....ossssoo/.....occo/.....occo/....ooccoo/..oofccfco/..offofofo/..oooooooo';
	const TAIL = '......oooo/.....offffo/....offoofo/....ofo.ofo/.....o.offo/......offo/.....occo/....occo/..ooccoo/oocccoo/occcoo/oooo';
	const PAW = '..ooooo/.occccco/occcoooo/occcccco/occcoooo/occcccco/.osccco/..oooo';
	const LEG = 'oooooooo.oo/ccccccccoffo/ccccccccoffo/ooooooocoffo/.......oooo';
	const END = `...eeee/..erree/.errrree/${'errrrrre/'.repeat(16)}.errrree/..erree/...eeee`;  // Of the rolled-up receipt

	const dot = (x, y, size = 1) => `M${x} ${y}h${size}v${size}h-${size}z`;
	const box = (name, x, y, width, height) => `<path class="${name}" d="M${x} ${y}h${width}v${height}h-${width}z"/>`;
	const picture = (width, height, inside, name = '', sway = 0) => `<svg class="${name}" viewBox="0 0 ${width} ${height}" style="--w: ${width}; --h: ${height}; --sway: ${sway}" shape-rendering="crispEdges">${inside}</svg>`;
	const mirror = (rows, width) => rows.split('/').map((row) => [...row.padEnd(width, '.')].reverse().join('')).join('/');
	function draw(rows, left, top, name = '') {
		const paths = {};
		rows.split('/').forEach((row, y) => [...row].forEach((letter, x) => { if (letter !== '.') paths[letter] = (paths[letter] || '') + dot(left + x, top + y); }));
		return `<g class="${name}">${Object.entries(paths).map(([letter, d]) => `<path class="${letter}" d="${d}"/>${'cy'.includes(letter) ? `<path class="pale" d="${d}"/>` : ''}`).join('')}</g>`;
	}
	const both = (rows, half, left, top, name) => draw(rows, left, top, name) + draw(mirror(rows, half), 44 - left - half, top, name);
	const head = both(`occo${'/occo'.repeat(20)}`, 4, 4, -4, 'arms') + both(SKULL, 22, 0, 0) + `<g class="face">${both(COIN, 4, 18, 2)}
		${Object.entries(EYES).map(([name, [rows, y]]) => both(rows, 7, 9, y, name)).join('')}<path class="open b" d="M11 16h2v4h-2zM30 16h2v4h-2z"/>
		${Object.entries(MOUTHS).map(([name, [rows, x, y]]) => draw(rows, x, y, name)).join('')}</g>${draw('.a/.a/aaa/aaa/.a', 37, 9, 'frown')}`;

	function write(text, place, y, size = 1, name = 'ink', jump = 0) {
		let x = 0;
		let d = '';
		[...text].forEach((letter, index) => [...(FONT[letter] || '  '), ''].forEach((column) => {
			for (let row = 0; row < 5; row += 1) if ((parseInt(column, 32) >> row) & 1) d += dot(x, y + row * size + jump * ((index * 7) % 3), size);
			x += size;
		}));
		const left = { left: 5, right: WIDE - 5 - x + size, middle: Math.round((WIDE - x + size) / 2) }[place] ?? place;
		return `<path class="${name}" transform="translate(${left} 0)" d="${d}"/>`;
	}
	const priced = (text, price, y = 2) => write(text, 'left', y) + write(price, 'right', y);
	const rule = (y) => Array.from({ length: 13 }, (_, n) => box('ink', 5 + n * 6, y, 4, 1)).join('');
	const roll = (x, y, width, height) => box('edge', x + 1, y, width - 2, height) + box('edge', x, y + 1, width, height - 2) + box('paper', x + 1, y + 1, width - 2, height - 2)
		+ [0.6, 0.8].map((from) => box('shade', x + 1, y + Math.round(height * from), width - 2, height - Math.round(height * from) - 1)).join('');
	// Paper row by row: in folds, crumpled, and with teeth where it was torn off
	const folds = Array.from({ length: 20 }, (_, y) => [Math.min(y % 8, 7 - y % 8), y]).map(([x, y]) => box('paper', x, y, WIDE, 1) + (y % 8 > 3 ? box('shade', x, y, WIDE, 1) : '')
		+ (y % 4 === 3 ? box('edge', x, y, WIDE, 1) : y % 4 === 1 ? box('ink', x + 6, y, 9 + (y * 5) % 17, 1) + box('ink', x + 68, y, 12, 1) : '')).join('');
	const slip = [3, 1, 2, 0, 1, 0, 2, 1, 0, 0, 2, 1, 0, 2, 3, 5].map((x, y) => box('paper', x, y, 80 - x - (y * 5) % 4, 1) + (y < 9 ? box('shade', y + 5, y, 2, 1) + box('shade', 66 - y, y + 6, 2, 1) : '')).join('')
		+ write('TRY AGAIN', 6, 2, 2, 'ink', 1);
	const stub = box('paper', 0, 0, WIDE, 2) + Array.from({ length: 22 }, (_, n) => box('paper', n * 4, 2, 2, 1)).join('');

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [popup, dialogue] = ['update-modal', 'update-dialogue'].map((id) => document.getElementById(id));
	const scroller = document.querySelector('.content-scroll');
	let scene = null;
	let timers = [];
	const resized = new ResizeObserver(() => measure());
	const closed = new MutationObserver(() => play());

	function build() {
		const root = Object.assign(document.createElement('div'), { className: 'bill', ariaHidden: 'true' });
		root.innerHTML = `<i class="bill-slot"></i><div class="bill-room">${picture(44, 26, draw(TAIL, 31, 1) + both(BODY, 12, 10, 0), 'bill-body')}${picture(80, 16, slip, 'bill-slip')}
			<div class="bill-feed"><div class="bill-folds">${picture(WIDE, 20, folds)}</div><div class="bill-strip"><div class="bill-paper"></div><div class="bill-end"></div></div><div class="bill-roll"></div></div>
			${picture(WIDE, 3, stub, 'bill-stub')}${picture(44, 29, head, 'bill-head')}${picture(8, 8, draw(PAW, 0, 0), 'bill-paw left')}${picture(8, 8, draw(mirror(PAW, 8), 0, 0), 'bill-paw right')}</div>`;
		scene = { root };
		['feed', 'strip', 'paper', 'end', 'roll'].forEach((name) => { scene[name] = root.querySelector(`.bill-${name}`); });
		dialogue.append(root);
		resized.observe(scroller);
	}

	// The paper has room to the end of the window, or of the page if that is longer, so nothing scrolls further.
	function measure() {
		const content = scroller.firstElementChild;
		scene.under = dialogue.getBoundingClientRect().bottom - content.getBoundingClientRect().top;
		const room = Math.max(content.offsetHeight, scroller.clientHeight) - scene.under;
		scene.px = room > 240 && dialogue.offsetWidth > 700 ? 3 : 2;
		scene.room = room / scene.px;
		scene.root.style.cssText += `--room: ${room}px; --px: ${scene.px}px`;
	}

	const act = (name, face) => Object.assign(scene.root.dataset, { act: name, face });
	const put = (x, y) => { scene.root.style.cssText += `--x: ${x}; --y: ${Math.round(y)}`; };
	const long = (element) => Math.round(element.offsetHeight / scene.px);
	const move = (element, property, values, duration, steps) => (still.matches ? null : element.animate(
		{ [property]: values.map((value) => `${property === 'height' ? '' : '0 '}${value * scene.px}px`) }, { duration, easing: `steps(${Math.max(1, steps)})` }));

	// New lines come out of the slot and push the others down.
	function print(lines, moving) {
		const { paper, feed } = scene;
		const before = long(paper) - (parseFloat(getComputedStyle(feed).translate.split(' ')[1]) || 0) / scene.px;
		paper.insertAdjacentHTML('afterbegin', lines.map(([inside, height = 9]) => {
			scene.lines += 1;
			return picture(WIDE, height, inside, 'bill-line', [0, 1, 0, -1][Math.floor(scene.lines / 3) % 4]);  // Paper never hangs straight.
		}).reverse().join(''));
		const way = Math.round(long(paper) - before);
		scene.feeding?.cancel();
		if (moving && way) scene.feeding = move(feed, 'translate', [-way, 0], Math.min(600, 80 + way * 4), way);
	}

	function printUpTo(percent, detail, moving) {
		const lines = [];
		for (; scene.printed + STEP <= percent; scene.printed += STEP) {
			const price = `${scene.printed + STEP}%`;
			if (detail && detail !== scene.detail && scene.printed + 2 * STEP > percent) {
				// What it is doing now, on a black bar
				const rows = detail.toUpperCase().match(/\S.{0,16}(?!\S)|\S{1,17}/g);
				const last = rows.length * 7 - 5;
				lines.push([box('ink', 2, 0, WIDE - 4, last + 6) + rows.map((text, row) => write(text, 'left', row * 7 + 2, 1, 'paper')).join('') + write(price, 'right', last, 1, 'paper'), last + 7]);
				scene.detail = detail;
			} else lines.push([priced(price === '100%' ? 'THE LAST BIT' : BITS[(scene.printed / STEP) % 8], price)]);
		}
		if (!lines.length) return;
		print(lines, moving);
		// Meowth goes from side to side behind the paper, as soon as it can hide him. In a narrow window
		// he would hide the names beside it, so he looks over the edge of the window in front of it.
		if (scene.printed < 28) return;
		const left = Math.floor((scene.printed - 28) / 24) % 2;
		const narrow = dialogue.offsetWidth < 490;
		act('peek', 'watch');
		Object.assign(scene.root.dataset, { side: narrow ? 'front' : left ? 'left' : 'right', look: scene.lines % 2 ? 'up' : 'down' });
		put((left ? -1 : 1) * (narrow ? 20 : 46), narrow ? Math.min(scene.room, (scroller.getBoundingClientRect().bottom - dialogue.getBoundingClientRect().bottom) / scene.px) - 21 : Math.min(scene.printed < 52 ? 4 : 32, scene.room - 56));
	}

	function start({ type, name }) {
		stop();
		Object.assign(scene, { name: `${type === 'pr' ? 'PR #' : ''}${name}`.toUpperCase(), printed: 0, lines: 0, detail: '' });
		scene.paper.innerHTML = scene.feed.style.translate = scene.strip.style.height = '';
		scene.roll.innerHTML = picture(WIDE + 4, 7, roll(0, 0, WIDE + 4, 7));
		let bars = '';  // The name of what is being installed
		for (let x = 5, n = 0, wide; x < WIDE - 7; x += wide + 1 + n % 2, n += 1) {
			wide = 1 + scene.name.charCodeAt(n % scene.name.length) % 3;
			bars += box('ink', x, 28, wide, 7);
		}
		scene.end.innerHTML = picture(WIDE, 38, rule(0) + priced('TOTAL', '100%', 4) + write('PAY LATER', 'middle', 13, 2) + bars, 'bill-line');
		put(0, 4);
		act('print', 'watch');
		// In a small window the paper would hang below the edge.
		const from = scroller.scrollTop;
		scroller.scrollTop = Math.max(from, scene.under + Math.min(scene.room, 80) * scene.px - scroller.clientHeight);
		scene.scrolled = { from, to: scroller.scrollTop };
	}

	const scrollBack = () => { if (scene.scrolled?.to === scroller.scrollTop) scroller.scrollTop = scene.scrolled.from; };
	function stop() {
		timers.forEach(clearTimeout);
		closed.disconnect();
		delete scene.root.dataset.rest;
		[dialogue, ...scene.root.querySelectorAll('div')].forEach((element) => element.getAnimations().forEach((one) => one.cancel()));
	}
	// The end of an install waits until the player has closed the pop-up that reports it.
	function play() {
		if (!['done', 'failed'].includes(scene?.phase) || !popup.classList.contains('hidden')) return;
		stop();
		timers = [...(scene.phase === 'done' ? pay() : jam()), [4000, () => { scene.root.dataset.rest = ''; }], [4700, scrollBack]].map(([time, run]) => setTimeout(run, still.matches ? 0 : time));
	}

	function pay() {
		const { feed, strip } = scene;
		const y = Math.round(Math.max(1, Math.min(22, scene.room - 77)));
		let up = 0;
		act('duck', 'watch');
		put(0, y + 8);
		return [
			[240, () => act('hold', 'read')], [320, () => put(0, y)],
			// Paw over paw, a line at a time
			[450, () => {
				up = Math.max(0, long(scene.paper) - y - 31);
				feed.style.translate = `0 ${-up * scene.px}px`;
				move(feed, 'translate', [0, -up], 950, Math.ceil(up / 9));
			}],
			...[[1400, 'gasp'], [1900, 'left'], [2180, 'right'], [2460, 'happy']].map(([time, face]) => [time, () => act('total', face)]),
			// He lets go.
			[2760, () => { act('snap', 'gasp'); strip.style.height = `${(up + 6) * scene.px}px`; move(strip, 'height', [up + y + 69, up + 6], 260, 8); }],
			[2870, () => {
				act('wrap', 'gasp');
				scene.roll.innerHTML = picture(108, 27, draw(TAIL.split('/').reverse().join('/'), 80, 24) + roll(28, 5, 64, 22) + draw(END, 86, 5) + draw(LEG, 92, 9) + draw(LEG, 90, 17) + write('PAY LATER', 47, 12) + head, 'bill-wrap');
			}],
			[3030, () => { move(dialogue, 'translate', [0, -2, -2, 0], 200, 1); move(scene.roll, 'translate', [0, 5, 0, 2, 0], 560, 2); }],
			[3230, () => act('wrap', 'happy')],
		];
	}

	function jam() {
		put(0, scene.room + 6);
		act('jam', 'gasp');
		scene.strip.style.height = 0;
		move(scene.strip, 'height', [Math.min(long(scene.paper), scene.room), 0], 420, 10);
		return [...[23, 27, 24, 28, 25].map((y, index) => [600 + index * 180, () => { act('tug', index % 2 ? 'pull' : 'up'); put(0, y); }]),
			[1560, () => { act('tug', 'gasp'); put(0, 41); }], [1700, () => put(0, 37)], [2000, () => act('tug', 'frown')]];
	}

	window.updateAnimations['developer-receipt'] = ({ view, phase, percent, detail, offer }) => {
		if (!['source', 'current'].includes(view)) {
			if (!scene) return;
			stop();
			scrollBack();
			resized.disconnect();
			scene.root.remove();
			scene = null;
			return;
		}
		if (!scene) build();
		measure();
		const now = ['installing', 'done', 'failed'].includes(phase) ? phase : 'idle';
		const fresh = scene.phase !== now;
		scene.phase = now;
		if (fresh && now === 'idle') {
			stop();
			scene.name = '';
			act('idle');
		} else if (now === 'installing') {
			if (fresh) start(offer);
			// Whoever comes back finds what was printed in the meantime.
			printUpTo(percent || 0, detail, !(fresh && percent > 2 * STEP));
		} else if (fresh) {
			if (!scene.name) start(offer);
			if (now === 'done') {
				printUpTo(100, scene.detail, false);
				const [, month, day, year] = new Date().toDateString().toUpperCase().split(' ');
				print([[rule(1), 5], [priced('INSTALLED', `${Number(day)} ${month} ${year}`, 1)], [scene.name.length > 10 ? write(scene.name.slice(0, 20), 'middle', 6) : write(scene.name, 'middle', 3, 2), 17]], false);
			}
			closed.observe(popup, { attributeFilter: ['class'] });
			queueMicrotask(play);
		}
	};
})();
