/* Sprites: your set and the newest one are two pictures made of squares. A check
   compares them column by column, and an install carries the squares over to yours. */
(() => {
	const WIDTH = 12;
	// A mountain and a tree by the sea. Each letter is one of the --type-* colors in shop.css.
	const PICTURE = 'ssssssssssss' + 'sppsssssssss'
		+ 'sppscsssssss' + 'ssscccsssgss'
		+ 'ssmmcddsgggs' + 'smmmmdddgggs'
		+ 'bbbbbbbbbtbb' + 'wwwwwwbwwwww';
	const COLORS = { s: 'ice', p: 'fairy', c: 'steel', m: 'ghost', d: 'dark', g: 'bug', t: 'dark', b: 'ground', w: 'water' };
	const HEIGHT = PICTURE.length / WIDTH;
	const MOST = 42;  // More sprites than this share their squares, so that the picture stays one.
	const PACE = 14;  // Milliseconds for each square of the way
	const still = matchMedia('(prefers-reduced-motion: reduce)');

	let mine = null;  // Your picture and the newest: { side, box, squares, bar }
	let newest = null;
	let before = '';  // The phase before this one
	let changes = [];  // The squares that differ, in the order they download: { at, look, removed }
	let sent = 0;
	let nextStart = 0;
	let landed = 0;  // When the last square on its way arrives
	let column = 0;  // How far the check has come

	const colorOf = (at) => `--color: var(--type-${COLORS[PICTURE[at]]})`;

	function draw(id) {
		const side = document.getElementById(id).closest('.side');
		const box = Object.assign(document.createElement('div'), { className: 'mosaic', ariaHidden: 'true' });
		box.innerHTML = `<svg viewBox="0 0 ${WIDTH} ${HEIGHT}" shape-rendering="crispEdges">${[...PICTURE].map((_, at) => (
			`<rect x="${at % WIDTH}" y="${Math.floor(at / WIDTH)}" width="1" height="1" style="${colorOf(at)}"/>`
		)).join('')}<rect class="mosaic-bar" width="1" height="${HEIGHT}"/></svg>`;
		side.append(box);
		const squares = [...box.querySelectorAll('rect')];
		return { side, box, bar: squares.pop(), squares };
	}

	function clear() {
		document.querySelectorAll('.mosaic, .mosaic-lost').forEach((element) => element.remove());
		mine = newest = null;
		before = '';
	}

	function show(square, look, wait = 0) {
		square.style.setProperty('--wait', `${Math.round(wait)}ms`);
		square.setAttribute('class', look);
	}

	function findChanges({ added, modified, deleted }) {
		const all = added.length + modified.length + deleted.length;
		const count = Math.min(all, MOST);
		let at = 34;
		return Array.from({ length: count }, (_, index) => {
			const file = Math.floor(index * all / count);
			at = at * 5 % 97;  // Visits 1 to 96 in no visible order, each of them once.
			return { at: at - 1, look: file < added.length ? 'missing' : 'old', removed: file >= all - deleted.length };
		});
	}

	// How many squares have been downloaded. Python counts the files up to 95 percent.
	const arrived = (percent) => Math.min(changes.length, Math.round((percent || 0) / 95 * changes.length));

	// Moves the bar over both pictures. The newest one shows as far as it has come.
	function compare(target) {
		const from = column;
		const pace = 40;
		[mine, newest].forEach(({ bar }) => {
			bar.style.transition = `transform ${Math.max(0, target - from) * pace}ms steps(${Math.max(1, target - from)})`;
			bar.style.transform = `translateX(${target}px)`;
		});
		newest.squares.forEach((square, at) => {
			const x = at % WIDTH;
			if (x >= from && x < target) show(square, '', (x - from + 1) * pace);
		});
		column = target;
		return Math.max(0, target - from) * pace;
	}

	// Carries a copy of a new square from `start` to `end`: up, along the top of the panels
	// and down, so that it crosses no text. Panels above each other have their pictures in
	// one line, and the way is straight. Returns the time until it arrives.
	function carry(piece, start, end, delay = 0) {
		const here = piece.getBoundingClientRect();
		const place = (element) => {
			const { left, top } = element.getBoundingClientRect();
			return [Math.round(left - here.left), Math.round(top - here.top)];
		};
		const from = place(start);
		const to = place(end);
		const stacked = Math.abs(place(mine.box)[0] - place(newest.box)[0]) < 1;
		const lane = stacked ? to[1] : place(newest.side)[1] - here.height - 2;
		const stops = [from, [from[0], lane], [to[0], lane], to];
		const steps = stops.map(([x, y], index) => {
			const [nextX, nextY] = stops[index + 1] || [x, y];
			return Math.round((Math.abs(nextX - x) + Math.abs(nextY - y)) / here.height);
		});
		const sum = (counts) => counts.reduce((all, count) => all + count, 0);
		const total = sum(steps) || 1;
		const frames = stops.map(([x, y], index) => (
			{ translate: `${x}px ${y}px`, offset: sum(steps.slice(0, index)) / total, easing: `steps(${steps[index] || 1})` }
		));
		const flight = piece.animate(frames, { duration: total * PACE, delay, fill: 'backwards' });
		if (end !== piece) flight.onfinish = () => piece.remove();
		return delay + total * PACE;
	}

	function cut({ at }, parent, name) {
		const piece = Object.assign(document.createElement('i'), { className: name, ariaHidden: 'true' });
		piece.style.cssText = `${colorOf(at)}; --x: ${at % WIDTH}; --y: ${Math.floor(at / WIDTH)}`;
		parent.append(piece);
		return piece;
	}

	function send(count) {
		for (; sent < count; sent += 1) {
			const change = changes[sent];
			const square = mine.squares[change.at];
			const now = performance.now();
			let wait = 0;
			// A removed sprite has nothing to download.
			if (!still.matches && !change.removed) {
				const delay = Math.max(0, nextStart - now);
				wait = carry(cut(change, newest.box, 'mosaic-piece'), newest.squares[change.at], square, delay);
				nextStart = now + delay + 60;
			}
			show(square, '', wait);
			landed = Math.max(landed, now + wait);
		}
	}

	window.updateAnimations['sprites-squares'] = ({ view, phase, percent, files }) => {
		if (view !== 'sprites') return void (mine && clear());
		if (!mine) {
			mine = draw('your-sprites-title');
			newest = draw('new-sprites-title');
			// Back from another section: what has arrived so far is there already.
			if (['installing', 'done', 'failed'].includes(phase)) {
				sent = Math.max(sent, arrived(percent));
				changes.slice(sent).forEach(({ at, look }) => show(mine.squares[at], look));
			}
		}
		const changed = phase !== before;
		const checked = before === 'checking';
		before = phase;
		[mine, newest].forEach(({ box }) => box.classList.toggle('checking', phase === 'checking'));

		if (phase === 'installing') send(arrived(percent));
		else if (phase === 'checking') {
			if (changed) {
				document.querySelector('.mosaic-lost')?.remove();
				column = 0;
				mine.squares.forEach((square) => show(square, ''));
				newest.squares.forEach((square) => show(square, 'missing'));
			}
			compare(Math.min(WIDTH - 1, Math.floor((percent || 0) * WIDTH / 100)));
		} else if (phase === 'done' && changed) {
			send(changes.length);
			// Now they are the same: the bar goes over both once more.
			if (!still.matches) [mine, newest].forEach(({ bar }) => bar.animate(
				{ transform: ['translateX(-1px)', `translateX(${WIDTH}px)`] },
				{ duration: 650, delay: Math.max(0, landed - performance.now()) + 150, easing: `steps(${WIDTH + 1})` },
			));
		} else if (phase === 'failed' && changed && changes[sent]) {
			// The next one falls down between the panels. What arrived stays.
			const piece = cut(changes[sent], newest.side, 'mosaic-lost');
			if (!still.matches) carry(piece, newest.squares[changes[sent].at], piece);
		} else if (['loading', 'idle', 'same'].includes(phase)) {
			// The newest picture is blank until a check has read it. Then the squares that
			// differ drop out of yours, one after another.
			const known = Boolean(files) || phase === 'same';
			const wait = checked && known ? compare(WIDTH) + 150 : 0;
			if (!wait) newest.squares.forEach((square) => show(square, known ? '' : 'missing'));
			changes = files ? findChanges(files) : [];
			sent = 0;
			changes.forEach(({ at, look }, index) => show(mine.squares[at], look, wait && wait + index * 500 / changes.length));
		}
	};
})();
