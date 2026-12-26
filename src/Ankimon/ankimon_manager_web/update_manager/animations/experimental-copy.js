// Experimental: Ditto copies the new version number. It looks at the right panel and
// leaves the number behind in the left one, a letter for every part of the install that
// is through. It becomes the last letter itself, but only when everything worked.
// Without sprites a crayon does all that, and gets shorter instead.
(() => {
	'use strict';
	const rows = (map) => map.trim().split(/\s+/);
	// # body, s shade, h shine, e eyes, m mouth. Ditto gets smaller as it gives itself away.
	const BLOBS = [`
		.......##.........
		......#h##.##.....
		.###.######h##....
		.#hh###########...
		.##############...
		..##e####e#####...
		..#############...
		..#m###########...
		..##mmmmm######s..
		.#############sss.
		sss########sssssss
		ssssssssssssssssss`,
	`.....##...... .##.#h##..... .#h#######... ..#e###e##... ..########s..
		..mmmmm###s.. .########sss. sss####ssssss sssssssssssss`,
	'...##.... .##h##... .#e##e#.. .######s. .#mmm#ss. ss###ssss sssssssss'].map(rows);
	const ASLEEP = BLOBS[0].map((row, y) => ({ 5: '..#ee###ee#####...', 7: '..#############...', 8: '..####mm#######s..' })[y] || row);
	const PUDDLE = rows(`
		......####...###.......
		...h###########h##.....
		..#####e#####e#######..
		.#####################.
		.sss#####mmm######ssss.
		sssss###m###m####ssssss
		sssssssssssssssssssssss`);
	// The crayons in their place: # wax, p paper, d dark. Each is as wide as the Ditto it stands for.
	const LOOKS = [...BLOBS, ASLEEP, PUDDLE];
	const CRAYONS = [`
		......pdd####.....
		.....pppdd##dd....
		....pppppdddd.....
		...pppppppdd......
		..ddppppppp.......
		..#ddppppp........
		.###ddppp.........
		.####ddp..........
		.####dd...........
		#####.............
		##................`,
	`...pd####.... ..dppd##d.... ..#dppddd.... .###dppd.....
		.####dp...... .####dd...... #####........ ##...........`,
	'...###... ..####d.. .#####d.. .####dd.. ####d.... ##.......', `
		...dpppppppppd###.
		.##dpppppppppd####
		###dpppppppppd####
		.##dpppppppppddddd
		...dpppppppppdddd.`, `
		...dppp.........ppd###.
		.##dpppp......ppppd####
		###dppp..#.....pppd####
		.##dpppp....#.ppppddddd
		...dppp........pppdddd.`].map(rows);
	const LAST = rows('#######. ##e##e## ######## ###..... #######. ##mmm##. #######. ###..... ######## #######.');
	// The other letters: a base-32 digit for the pixels of each row.
	const FONT = {
		0: 'evrrrrve', 1: '6ee666ff', 2: 'uv3fuovv', 3: 'uv3773vu', 4: 'rrrvv333', 5: 'vvouv3vu',
		6: 'fvouvrve', 7: 'vv376ccc', 8: 'evrevrve', 9: 'evrvf3vu', '.': '33', '-': '77000',
	};
	const letter = (char) => [...FONT[char] || 'vvvvvvvv'].map((row) => parseInt(row, 32).toString(2)
		.padStart({ 1: 4, '.': 2, '-': 3 }[char] || 5, '0').replace(/0/g, '.').replace(/1/g, '#'));
	// A letter that has yet to take shape. It still hangs on to Ditto.
	const lump = (width, height) => Array.from({ length: height }, (_, y) => (y ? '#'.repeat(width) : `.${'#'.repeat(width - 2)}.`));
	const sum = (maps) => maps.reduce((width, map) => width + map[0].length + 1, 0);
	// Pixels as a path that stands on the floor of the picture, 12 cells down.
	const draw = (map, marks, left) => map.map((row, y) => [...row.matchAll(new RegExp(`[${marks}]+`, 'g'))]
		.map(({ 0: run, index }) => `M${left + index} ${12 - map.length + y}h${run.length}v1h-${run.length}z`).join('')).join('');
	const down = (cells) => ({ transform: `translateY(${cells}px)` });

	const calm = matchMedia('(prefers-reduced-motion: reduce)');
	const popup = document.getElementById('update-modal');
	let ditto = null;  // The picture, only while Experimental is open.
	let last = {};
	let letters = [];
	let progress = 0;  // Counted in letters.
	let copied = 0;
	let shaping = null;
	let place = 0;
	let onSeen = null;
	const part = (name) => ditto.querySelector(`.ditto-${name}`);

	function move(element, frames, duration, steps, options) {
		return calm.matches ? null : element.animate(frames, { duration, easing: `steps(${steps})`, ...options });
	}

	function show(map) {
		const paint = (look, parts) => Object.entries(parts)
			.forEach(([name, marks]) => part(name).setAttribute('d', draw(look, marks, -map[0].length)));
		paint(map, { body: '#hem', shine: 'h', face: 'em', shade: 's' });
		paint(CRAYONS[LOOKS.indexOf(map)] || [], { wax: '#pd', paper: 'p', dark: 'd' });
		ditto.dataset.width = map[0].length;
	}

	// The number ends where Ditto begins, so it slides on with every letter.
	function slide(still) {
		const begun = part('word').childElementCount;
		const old = place;
		place = -sum(letters.slice(0, begun)) - (calm.matches ? sum(letters.slice(begun)) + LAST[0].length : Number(ditto.dataset.width));
		part('word').style.transform = `translateX(${place}px)`;
		if (old && old !== place && !still) move(part('word'), [{ transform: `translateX(${old}px)` }, {}], 240, Math.abs(old - place));
	}

	function copy(still) {
		if (shaping || progress <= copied) return;
		const map = letters[copied];
		const piece = part('word').children[copied] || part('word').appendChild(document.createElementNS(ditto.namespaceURI, 'path'));
		const shape = (cells) => draw(cells, '#', sum(letters.slice(0, copied)));
		const whole = progress >= copied + 1;
		const raw = lump(map[0].length + 1, Math.min(map.length, Math.ceil((progress - copied) * map.length)));
		piece.setAttribute('d', shape(whole ? map : raw));
		slide(still);
		if (!whole) return;
		const shaped = () => {
			shaping = null;
			copied += 1;
			show(BLOBS[Math.floor(copied / letters.length * 2.99)]);
			slide(true);
			if (copied < letters.length) copy(still);
			else if (last.phase === 'done') whenSeen(finish);
		};
		// It takes shape from the top.
		const half = raw.map((row, y) => (y < map.length / 2 ? map[y] : row));
		shaping = still ? null : move(piece, [raw, half, map, map].map((cells) => ({ d: `path("${shape(cells)}")` })), 270, 1);
		if (shaping) shaping.onfinish = shaped;
		else shaped();
	}

	// The pop-up with the result would hide how it ends, so that waits until it is closed.
	function whenSeen(end) {
		ditto.setAttribute('class', 'ditto');
		const look = () => {
			if (!popup.classList.contains('hidden')) return;
			onSeen.disconnect();
			end();
		};
		onSeen = new MutationObserver(look);
		onSeen.observe(popup, { attributeFilter: ['class'] });
		queueMicrotask(look);
	}

	function finish() {
		ditto.setAttribute('class', 'ditto done');
		show(LAST);
		slide();
		const block = lump(8, 10);
		move(part('body'), [block, block, LAST, LAST].map((cells) => ({ d: `path("${draw(cells, '#em', -8)}")` })), 480, 1);
		[...part('word').children, part('blob')].forEach((element, index) => {
			move(element, [down(0), down(-2), down(0)], 320, 2, { delay: 480 + index * 80 });
		});
	}

	function collapse() {
		[...part('word').children].forEach((piece) => { piece.style.transform = down(12).transform; move(piece, [down(0), {}], 480, 12); });
		show(PUDDLE);
		['blob', 'crayon'].forEach((name) => move(part(name), [down(-4), down(0)], 320, 4));
	}

	function stop() {
		onSeen?.disconnect();
		shaping?.cancel();
		shaping = null;
	}

	// The installed version stays readable: without room for both, Ditto goes up beside the heading.
	function fit() {
		const name = document.getElementById('installed-version');
		delete ditto.dataset.above;
		const text = document.createRange();
		text.selectNodeContents(name);
		const cell = Math.floor((name.clientWidth - text.getBoundingClientRect().width - 12) / (sum(letters) + LAST[0].length));
		ditto.style.setProperty('--cell', `${Math.max(2, Math.min(3, cell))}px`);
		if (cell < 2) ditto.dataset.above = '';
	}
	const resized = new ResizeObserver(fit);

	window.updateAnimations['experimental-copy'] = ({ view, phase, percent, offer }) => {
		const before = last;
		last = { phase, name: offer.name };
		if (view !== 'experimental' || !offer.name) {
			stop();
			resized.disconnect();
			ditto?.remove();
			ditto = null;
			return;
		}
		if (['loading', 'checking'].includes(phase)) return;
		const opened = !ditto;
		if (opened) {
			const installed = document.getElementById('installed-version');
			installed.insertAdjacentHTML('afterend', `<svg class="ditto" viewBox="-64 0 64 12" shape-rendering="crispEdges" aria-hidden="true">
				<g class="ditto-word"></g><g class="ditto-blob"><g class="ditto-head"><path class="ditto-body"/><path class="ditto-shine"/><path
				class="ditto-face"/></g><path class="ditto-shade"/></g><g class="ditto-crayon"><path class="ditto-wax"/><path
				class="ditto-paper"/><path class="ditto-dark"/></g></svg>`);
			ditto = installed.nextElementSibling;
			resized.observe(document.getElementById('update-dialogue'));  // As wide as the page, and never changed by this
		}
		if (opened || before.name !== offer.name) letters = [...offer.name.toUpperCase().replace(/E$/, '')].map(letter);
		fit();
		const changed = opened || before.phase !== phase;
		if (opened || (changed && !['done', 'failed'].includes(phase))) {
			stop();
			copied = progress = place = 0;
			part('word').replaceChildren();
			show(phase === 'same' ? ASLEEP : BLOBS[0]);
			ditto.setAttribute('class', `ditto ${phase}`);
		}
		if (['idle', 'same'].includes(phase)) {
			// It comes up once, and notices when something else is chosen.
			if (opened) ['blob', 'crayon'].forEach((name) => move(part(name), [down(12), down(0)], 360, 6));
			else if (changed || before.name !== offer.name) ['head', 'crayon'].forEach((name) => move(part(name), [down(0), down(2), down(0)], 300, 2));
		} else if (phase === 'installing') {
			progress = Math.min(letters.length, (percent || 0) / 100 * (letters.length + 1));
			copy(opened);
		} else if (changed && phase === 'done') {
			progress = letters.length;
			if (copied < progress) copy(opened);
			else whenSeen(finish);
		} else if (changed) {
			stop();
			whenSeen(collapse);
		}
	};
})();
