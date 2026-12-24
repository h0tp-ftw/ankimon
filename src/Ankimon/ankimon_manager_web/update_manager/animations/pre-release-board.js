// Pre-release: the newest code runs late, so an old station board drops in over the
// title and pushes the page down. Its flaps rattle on until each one has found its
// letter, one by one as the install goes on, and the bottom row finds new excuses. In the
// end it folds up into a small sign in the header, and the last leaf comes down on it.
(() => {
	'use strict';
	// Every sign has seven rows of five dots, in base 32.
	const DRUM = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-%.';
	const DOTS = '0000000ehhvhhhuhhuhhuehgggheuhhhhhuvgguggvvgguggg'
		+ 'ehgnhhehhhvhhhe44444e72222ichikokihggggggvhrllhhhhhpljhhehhhhheuhhugggehhhliduhhukihfgge11uv444444hhhhhhehhhhha4hhhlllahha4ahh'
		+ 'hhha444v1248gvehjlphe4c4444eeh1248vv2421he26aiv22vgu11he68guhhev124888ehhehheehhf12c000e000op248j300000cc';
	const EXCUSES = [['SNORLAX ON THE LINE', 143, 'ice'], ['DRIVER ASLEEP', 287, 'psychic'], ['WRONG KIND OF LEAVES', 275, 'grass'],
		['STUNFISK IN THE GAP', 618, 'electric'], ['SIGNAL CHANGED COLOR', 352, 'fire'], ['STUCK BEHIND TORKOAL', 324, 'normal'],
		['NOT A TREE ON THE LINE', 185, 'water'], ['MAGNEMITE HAS THE RAILS', 81, 'ground'], ['ONLY RUNNING NORTH', 299, 'fairy'],
		['ICE CREAM ON THE LINE', 582, 'dragon']];
	const LAST = { done: 'ON TIME', failed: 'DELAYED' };  // What the sign says then
	const TRAIN = ['MIND THE ORTHWORM', 968, 'ground'];
	const PAPER = Object.fromEntries([...EXCUSES, TRAIN].map(([, number, type]) => [number, type]));
	const LEAVES = [[6, 'fire', 0], [24, 'ground', 90], [45, 'grass', 180], [60, 'ground', 0], [77, 'fire', 90], [93, 'fire', 180]];
	const LEAF = ['M5 0h3v1h1v3h-1v2h-1v1h-3v-1h-1v1h-1v1h-1v1h-1v-2h1v-1h1v-3h1v-1h2z', 'M1 7h1v-1h1v-1h1v-1h1v-1h1v1h-1v1h-1v1h-1v1h-1v1h-1z'];
	const [DIM, WHITE, LATE, COUNT] = '0123';  // Tones of a letter
	const SLACK = 38;  // Of chain, 24 pixels of it above the window for the bounce, as in the CSS
	const PUSH = 56;  // How far the page goes down, as in the CSS
	const BEAT = 50;  // Milliseconds. A flap falls in three of them.
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [header, main, content, pair, tabs, popup, commit, title, button] = ['.top-bar', '.main-content', '.content-scroll', '.pair', '#release-subtabs',
		'#update-modal', '#branch-commit', '#section-title', '#github-link'].map((name) => document.querySelector(name));
	const source = (number) => `../../user_files/sprites/front_default/${number}.png`;
	const images = {};
	const faces = new Map();
	const sizeOf = () => [header.clientWidth, header.clientHeight].join();
	const resized = new ResizeObserver(() => scene.board.isConnected && scene.size !== sizeOf() && layOut());
	const recolored = new MutationObserver(() => scene.phase === 'rest' && layOut());
	const closed = new MutationObserver(finish);
	let scene = null;

	const bare = (number) => document.body.classList.contains('ankimon-sprites-hidden') || !images[number]?.naturalWidth;
	const tint = (type) => getComputedStyle(main).getPropertyValue(`--type-${type}`);
	function dab(color, alpha, x, y, w, h, pen = scene.pen) {
		Object.assign(pen, { fillStyle: color, globalAlpha: alpha }).fillRect(x, y, w, h);
		pen.globalAlpha = 1;
	}

	// The train and its line. Beside the percentage there is room for 20 letters.
	const timetable = ({ section, offer }) => (section === 'experimental' ? [offer.name.length > 12 ? 'NEW RELEASE' : `RELEASE ${offer.name.toUpperCase()}`, 'TRIAL RUN']
		: [`PRE-RELEASE ${commit.textContent.trim().slice(0, 7).toUpperCase()}`, 'MAIN LINE']);

	// What is on a flap: a letter and its tone, or the number of a picture.
	function face(cell, sign) {
		const { w, h } = cell;
		const image = PAPER[sign] && !bare(sign) && images[sign];
		const key = `${sign}/${w}/${Boolean(image)}`;
		if (faces.has(key)) return faces.get(key);
		const pen = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d');
		dab(tint(PAPER[sign] || 'steel'), 1, 0, 0, w, h, pen);
		dab('black', cell === scene.picture ? 0.35 : 0.8, 0, 0, w, h, pen);
		dab('white', 0.07, 0, 0, w, h >> 1, pen);
		const { picture, dot } = scene;
		if (image) pen.drawImage(image, (w - image.naturalWidth) >> 1, (h - image.naturalHeight) >> 1);
		else if (cell === picture) {
			pen.setTransform(6, 0, 0, 6, (w >> 1) - 27, (h >> 1) - 27);
			LEAF.forEach((path, n) => Object.assign(pen, { fillStyle: tint(['grass', 'dark'][n]) }).fill(new Path2D(path)));
			pen.resetTransform();
		} else for (let n = 0; n < 35; n += 1) {
			const [[letter, tone], x, y] = [sign, n % 5, Math.floor(n / 5)];
			if (parseInt(DOTS[DRUM.indexOf(letter) * 7 + y], 32) & 16 >> x) dab([tint('steel'), 'white', tint('fire'), tint('ice')][tone],
				tone === DIM ? 0.45 : 1, ((w - 5 * dot + 1) >> 1) + x * dot, ((h - 7 * dot) >> 1) + y * dot, dot, dot, pen);
		}
		dab('black', 0.6, 0, (h >> 1) - 1, w, scene.dot - 1, pen);  // The hinge, thinner than a dot
		faces.set(key, pen.canvas);
		return pen.canvas;
	}

	function draw(cell) {
		const { x, y, w, h, step, at, to } = cell;
		const { pen } = scene;
		const [old, next, half] = [face(cell, at), face(cell, to || at), h >> 1];
		pen.drawImage(next, 0, 0, w, half, x, y, w, half);
		pen.drawImage(old, 0, half, w, h - half, x, y + half, w, h - half);
		if (!to) return;
		// The upper half falls over the lower one and has the next sign on its back.
		const fold = Math.round(half * [0.6, 0.15, 0.6][step]);
		const top = y + half - (step < 2 ? fold : 0);
		pen.drawImage(step < 2 ? old : next, 0, step < 2 ? 0 : half, w, half, x, top, w, fold);
		dab(step === 1 ? 'white' : 'black', 0.25, x, top, w, fold);
	}

	// `left` is how many signs still come before its own: endless while it is loose, -1 at rest.
	function turn(cell) {
		const { at, to, goal, left } = cell;
		if (cell.wait > 0) cell.wait -= 1;
		else if (to && cell.step < 2) cell.step += 1;
		else if (to || left >= 0) {
			const any = DRUM[1 + Math.floor(Math.random() * 36)] + DIM;
			const next = left === 0 ? goal : left < 0 || (left === Infinity && Math.random() < scene.lazy) ? '' : any;
			Object.assign(cell, { at: to || at, to: next, step: 0, left: left - 1 });
		} else return false;
		draw(cell);
		return true;
	}
	function set(cell, goal, left, wait = 0) {
		Object.assign(cell, { goal, left, wait });
		if (still.matches) draw(Object.assign(cell, { left: -1, at: left === Infinity ? ` ${DIM}` : goal }));
	}
	const write = (row, text, tone, left = 2, from = 0) => scene.rows[row].slice(from).forEach((cell, n) => {
		const goal = (text[n] || ' ') + tone;
		if (cell.goal !== goal || cell.left === Infinity) set(cell, goal, left, left && n / 2);
	});

	// The frame on its chains, with two signal lamps under it
	function hang([left, top, width, high]) {
		const { pen } = scene;
		pen.clearRect(0, -SLACK, pen.canvas.width, pen.canvas.height);
		scene.lamps = [0.13, 0.87].map((part) => [left + Math.round(width * part), top + high]);
		for (const [x] of scene.lamps) for (let y = top; y > -48; y -= 12) {
			dab(tint('steel'), 0.8, x - 4, y - 8, 8, 8);
			pen.clearRect(x - 2, y - 6, 4, 4);
			dab(tint('steel'), 0.6, x - 1, y - 12, 2, 6);
		}
		for (const [inset, color, alpha] of [[0, tint('steel'), 1], [0, 'black', 0.3], [4, 'black', 0.7]]) {
			for (const n of [0, 2, 4]) dab(color, alpha, left + inset + n, top + inset + 4 - n, width - 2 * (inset + n), high - 2 * (inset + 4 - n));
		}
		light();
	}

	function layOut() {
		stop();
		faces.clear();
		const { pen, phase, board } = scene;
		scene.size = sizeOf();
		const wide = scene.wide = header.clientWidth;
		const high = header.clientHeight + PUSH - 18;
		const dot = scene.dot = wide < 500 ? 2 : 3;
		const room = wide - (dot === 2 ? 76 : 90);  // Beside the picture
		const width = Math.min(8 * dot, Math.floor(room / 24));  // No row needs more than 24.
		const columns = Math.floor(room / width);
		const left = wide - 6 - columns * width;
		const height = Math.floor((high - 9) / 3);
		Object.assign(pen.canvas, { width: wide, height: SLACK + high + 5 });
		pen.translate(0, SLACK);
		const cell = (at, x, y, w, h) => ({ at, x, y, w, h, goal: at, to: '', step: 0, left: -1, wait: 0 });
		const row = (from, y, count) => Array.from({ length: count }, (_, n) => cell(` ${WHITE}`, from + n * width, y, width - 2, height - 3));
		// Folded up, it is one line in the middle between the title and the button.
		const [start, end] = [title.offsetWidth ? title : title.nextElementSibling, button].map((part, n) => part.getBoundingClientRect()[n ? 'left' : 'right'] - header.getBoundingClientRect().left);
		const small = LAST.done.length * width + 10;
		scene.full = [0, 0, wide, high];
		scene.sign = [Math.round((start + end - small) / 2), Math.max(3, ((header.clientHeight - height - 14) >> 1) - 14), small, height + 9];
		if (phase === 'rest') {
			const [x, y] = scene.sign;
			hang(scene.sign);
			scene.cells = row(x + 6, y + 6, LAST.done.length);
			scene.cells.forEach((one, n) => draw(Object.assign(one, { at: LAST[scene.over][n] + (scene.over === 'done' ? COUNT : LATE) })));
			Object.assign(scene.leaves[0].style, { left: `${x + Math.round(small * 0.68)}px`, top: `${y + SLACK + 1}px` });
			board.append(scene.leaves[0]);
			light(scene.over === 'done' ? 'grass' : 'fire');
			return place();
		}
		board.style.setProperty('--reach', `${high + 19}px`);  // From here even its lamps are out of the window.
		hang(scene.full);
		scene.picture = cell('leaf', 6, 6, left - 10, high - 12);
		scene.rows = [0, 1, 2].map((n) => row(left, 6 + n * height, columns));
		scene.cells = [scene.picture, ...scene.rows.flat()];
		scene.cells.forEach(draw);
		place();
		if (phase !== 'installing') return rest();
		write(1, scene.track, COUNT, 2, columns - 9);
		say(EXCUSES[0]);
		settle();
		return run();
	}

	// The two lamps take turns while the train is late. In the end one color stays.
	const light = (color, one) => scene.lamps.forEach(([x, y], n) => [6, 4].forEach((half, row) =>
		dab(tint(color && one !== n ? color : 'dark'), 1, x - half, y + 3 * row, 2 * half, 3 - row)));
	function place() {
		const rail = Math.round(content.offsetTop + pair.getBoundingClientRect().bottom - content.getBoundingClientRect().top);
		scene.line.style.setProperty('--rail', `${rail}px`);
		scene.line.hidden = scene.phase === 'rest' && rail < content.offsetTop;  // Scrolled away, like the panels
	}

	function run() {
		if (!still.matches) scene.timer ||= setInterval(() => {
			scene.beat += 1;
			if (scene.phase !== 'rest' && scene.beat % 16 === 0) light('fire', scene.beat >> 4 & 1);
			if (scene.phase === 'installing' && scene.beat % 50 === 0) say(EXCUSES[scene.beat / 50 % EXCUSES.length]);
			if (!scene.cells.filter(turn).length) stop();
		}, BEAT);
	}
	const stop = () => { scene.timer = clearInterval(scene.timer); };
	const after = (wait, act) => scene.later.push(setTimeout(act, wait));
	const move = (part, places, duration, steps, more) => !still.matches && scene.moves.push(
		part.animate(places.map((translate) => ({ translate, easing: `steps(${steps})` })), { duration, fill: 'both', ...more }));
	function say([text, number]) {
		write(2, text, LATE);
		set(scene.picture, number, 0);
	}

	// Which letters find their place first is a surprise, but the last one stays the last.
	function settle(percent = scene.percent) {
		[scene.train, 'NOW ARRIVING'].forEach((text, row) => [...text].forEach((letter, n) => {
			const cell = scene.rows[row][n];
			const found = percent === 100 || (n === 11 ? 1 : (n * 0.618 + row * 0.33) % 1) < percent / 100;
			const goal = letter + (found ? WHITE : DIM);
			if (letter !== ' ' && cell.goal !== goal) set(cell, goal, ...(found ? [n === 11 ? 4 : 3] : [Infinity, n / 2]));
		}));
		write(0, (percent === null ? '' : `${percent}%`).padStart(4), COUNT, 0, scene.rows[0].length - 4);
	}

	// Down it goes with the page, or up.
	const push = (on) => [main, scene.line].forEach((part) => part.classList.toggle('board-out', on));

	function start(state) {
		const [train, track] = timetable(state);
		Object.assign(scene, { phase: 'installing', train, track, beat: 0, lazy: 0.6 });
		layOut();
		header.append(scene.board);
		document.body.append(scene.line);
		push(true);
		const bounce = (first, base) => [`0 ${first}`, ...[12, -6, 4, 0].map((more) => `0 ${base + more}px`)];
		move(scene.board, bounce('calc(-1 * var(--reach))', 0), 720, 4);
		[tabs, content, scene.line].forEach((part) => move(part, bounce('0', PUSH), 720, 4));
		scene.leaves.forEach((leaf, n) => move(leaf, ['0 -160px', '14px -110px', '-8px -60px', '10px -24px', '0 0'], 1500, 4, { delay: n * 170 }));
	}

	// The result comes with a pop-up. The rest is for when the player has closed it.
	function finish() {
		if (!scene || !popup.classList.contains('hidden')) return;
		closed.disconnect();
		const end = { done: arrive, failed: cancel }[scene.over];
		if (!end) return void clear();
		end();
		if (still.matches) after(2500, rest);
		else run();
	}

	function arrive() {
		settle(100);
		say(TRAIN);
		if (still.matches) return;
		after(750, () => move(scene.board, ['0 0', '0 4px', '0 -2px', '0 0'], 200, 1));
		after(950, () => {  // Once everybody could read it
			const { line, dot, board, cells, wide, leaves } = scene;
			const from = innerWidth + 200;  // With the dark of the tunnel in front of it
			const way = from + 180 * dot + 200;
			const when = (x) => (from - x) / way * 1500;
			const beam = Array.from({ length: 20 }, (_, n) => `M${76 - 4 * n} ${20 - n}h${4 - (n >> 3)}v${6 + 2 * n}h${(n >> 3) - 4}z`).join('');
			line.insertAdjacentHTML('beforeend', `<div class="board-train${bare(TRAIN[1]) ? ' plain' : ''}" style="--dot:${dot}px">
				${`<b><img src="${source(TRAIN[1])}" alt=""></b>`.repeat(3)}<svg viewBox="0 0 86 46" shape-rendering="crispEdges"><path d="${beam}" opacity=".45"/>
				<path fill="black" d="M79 20h6v6h-6z"/><path d="M80 21h4v4h-4z"/><path fill="white" d="M81 22h2v2h-2z"/></svg></div>`);
			move(line.lastChild, [`${from}px 0`, `${from - way}px 0`], 1500, 60);
			// Everything thunders, and the draft goes through the flaps and the leaves.
			move(main.parentElement, ['0 0', '2px 0', '0 2px', '-2px 0', '0 -2px', '0 0'], 400, 1, { iterations: 3, delay: 150 });
			const edge = board.getBoundingClientRect().left;
			move(board, ['0 0', '-4px -4px', '-6px 0', '-2px -4px', '2px 0', '0 -2px', '0 0'], 900, 1, { delay: when(edge + wide) });
			cells.forEach((cell) => set(cell, cell.goal, cell === scene.picture ? 0 : 4, when(edge + cell.x) / BEAT));
			run();
			leaves.forEach((leaf, n) => move(leaf, ['0 0', `-40px ${-50 - n * 9}px`, `-90px ${-20 - n * 5}px`, `-170px ${-90 - n * 11}px`, `-300px ${-innerHeight}px`],
				900, 5, { delay: when(leaf.getBoundingClientRect().left + 30) }));
		});
		after(2600, rest);
	}

	function cancel() {
		scene.lazy = 0;  // Every flap at once, and then none
		if (!still.matches) scene.rows.flat().forEach((cell, n) => set(cell, cell.goal, Infinity, n % 3));
		after(still.matches ? 0 : 750, () => {
			[[scene.train, WHITE], ['NOT RUNNING TODAY', LATE], ['', WHITE]].forEach(([text, tone], row) => write(row, text, tone, 0));
			set(scene.picture, 'leaf', 0);
		});
		if (still.matches) return;
		// Somebody comes for the train, reads the board and goes home.
		scene.line.insertAdjacentHTML('beforeend', `<div class="board-guest"><img src="${source(831)}" alt=""></div>`);
		const guest = scene.line.lastChild;
		const walk = (...way) => {
			guest.classList.toggle('home', way[0] === 1);
			move(guest, way.map((part) => `${-part * Math.min(330, innerWidth * 0.6)}px 0`), 900, 18);
			move(guest.firstChild, ['0 0', '0 -8px', '0 0'], 180, 2, { iterations: 5 });
		};
		after(400, () => walk(0, 1));
		after(2000, () => walk(1, 0));
		after(2150, rest);
	}

	// The page goes back up, and the board folds up around its last line. Then nothing moves any more.
	function rest() {
		stop();
		scene.later.splice(0).forEach(clearTimeout);
		scene.phase = 'rest';
		push(false);
		// Only the leaves that are clear of all words stay on the line.
		for (const n of [1, 4, 5]) scene.leaves[n].style.opacity = 0;
		if (still.matches) return layOut();
		[tabs, content, scene.line].forEach((part) => move(part, [`0 ${PUSH}px`, '0 0'], 420, 6));
		const { full, sign, leaves: [leaf] } = scene;
		for (let n = 1; n < 7; n += 1) after(n * 70, () => hang(full.map((from, at) => Math.round(from + (sign[at] - from) * n / 6))));
		after(560, () => {
			layOut();
			light();
			scene.cells.forEach((cell, n) => {
				const goal = cell.at;
				set(Object.assign(cell, { at: ` ${WHITE}` }), goal, 3, n * 2);
				draw(cell);
			});
			run();
			leaf.getAnimations().forEach((one) => one.cancel());
			move(leaf, ['0 -160px', '14px -120px', '-10px -84px', '10px -52px', '-8px -24px', '0 0'], 2200, 4, { delay: 900 });
		});
		return after(1900, () => {
			light(scene.over === 'done' ? 'grass' : 'fire');
			scene.line.querySelector('div')?.remove();  // Whoever was on the line is gone.
		});
	}

	function clear() {
		if (!scene) return;
		stop();
		closed.disconnect();
		scene.later.splice(0).forEach(clearTimeout);
		scene.moves.splice(0).forEach((one) => one.cancel());
		[resized, recolored].forEach((observer) => observer.disconnect());
		removeEventListener('scroll', place, true);
		[scene.board, scene.line].forEach((part) => part.remove());
		push(false);
		scene = null;
	}

	function build() {
		// The stylesheet can be a moment later than the first measurement, so the position is not in it.
		const [board, line] = [['station-board', 'absolute'], ['board-line', 'fixed']].map(([className, position]) =>
			Object.assign(document.createElement('div'), { className, style: `position: ${position}`, ariaHidden: 'true' }));
		board.innerHTML = '<canvas></canvas>';
		line.innerHTML = `<i></i>${LEAVES.map(([left, type, angle]) => `<svg viewBox="0 0 9 9" shape-rendering="crispEdges" style="left:${left}%;rotate:${angle}deg;fill:var(--type-${type})">
			${LEAF.map((path) => `<path d="${path}"/>`).join('')}</svg>`).join('')}`;
		scene = { board, line, leaves: [...line.children].slice(1), pen: board.firstChild.getContext('2d'), later: [], moves: [] };
		// Loaded before they are needed: a flap can't wait for its picture.
		for (const number of Object.keys(PAPER)) images[number] ||= Object.assign(new Image(), { src: source(number) });
		resized.observe(header);
		recolored.observe(document.documentElement, { attributeFilter: ['data-theme'] });
		addEventListener('scroll', place, true);
	}

	window.updateAnimations['pre-release-board'] = (state) => {
		const { view, phase, percent } = state;
		if (view !== 'pre-release' || phase === 'loading' || (scene?.over && scene.over !== phase)) clear();
		if (view !== 'pre-release' || phase === 'loading') return;
		if (!scene) build();
		if (phase === 'installing') {
			scene.percent = percent;
			if (scene.phase === 'installing') settle();
			else start(state);
		} else if (scene.phase === 'installing') {
			Object.assign(scene, { phase, over: phase });
			stop();
			closed.observe(popup, { attributeFilter: ['class'] });
			queueMicrotask(finish);  // Or there is no pop-up.
		}
	};
})();
