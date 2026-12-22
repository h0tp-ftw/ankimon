/* Developer: Komala is in charge of approvals, and Komala never wakes up. Its log is the
   handle of a rubber stamp. With each eleventh of an install it nods off a little further
   and thumps down somewhere else on the page. The word on the stamp falls asleep too, one
   letter at a time. The last thump is for its own forehead. */
(() => {
	'use strict';
	// One letter is one pixel. All but the log are a left half that ends in the middle.
	const EAR = '....ooooo..../..oobbbbboo../.obbbbbbbbbo./.obbbbbbbbbbo/obbbbdddbbbbo/obbbdeeeddbbb/obbdeeeeeedbb/obbdeeeeeeedb/obbdeeeeeeedb/.obdeeeeeeedb/.obbdeeeeeed./..oobdeeedo../....ooooo....';
	const FACE = '......oooooo/....oobbbbbb/..oobbbbbbbb/.obbbbbbbbbb/.obbbbbbbbbb/obbbbbbbbbbb/obbbwwwbbbbb/obbwwbbbbbbb/obbbbbbbbbnn/obbbbbbbbnnn/obbnbbbnbnnn/obbbnnnbbnnn/obbbbbbbbnnn/wobbbbbbbnnn/wwbbbbbbbbnn/.owwbbbbbbbb/.oowwbbbbnnb/...oowdddddd/.....ooooooo';
	const BODY = '...obbbbbbbbb/..obbbbbbbbbb/.obbbbbbbbbbb/.obbbbbbbbbbb/.obbbbbbbssss/obbbbbbbsssss/obbbbbbbsssss/obbbbbbbsssss/obbbbbbbsssss/obbbbbbbsssss/obdbbbbbsssss/obddbbbbbssss/obdddbbbbbsss/.oddddddddddd/.oooooooooooo';
	const ARM = '..oooo......./.obbbboo...../.obbbbbbnn.../.odbbbbbbnn../..odddddnn.../...ooooo.....';
	const FOOT = '..ooooo....../.obbbbboo..../obbbbbbbbo.../obbbbbbbnnn../oddbbbbbnn.../.ooooooo.....';
	const PAW = '.oooo..../obbbbo.../obbbbo.../odbbdo.../.nnnn....';
	const PLATE = '...ttttttttttttttttttttt/..tccccccccccccccccccccc/..tlllllllllllllllllllll/.ttttttttttttttttttttttt/.nnnnnnnnnnnnnnnnnnnnnnn/.ggggggggggggggggggggggg';
	const LOG = '..ttttttttt../.tccccccccct./tccttttccccct/ttccccccccctt/tlttttttttmmt/tllllllllmmmt/tlllltlllmmmt/tllllttllmmmt/tlllllllllmmt/tltlllllllmmt/tltllllltlmmt/tllllllltlmmt/tllllllllmmmt/tlllttlllmmmt/tllllllllmmmt/tlltllllllmmt/tllllllllmmmt';
	const OK = 'GGGGGGGGGGGGG/G...........G/G..GG..G..G.G/G.G..G.G.G..G/G.G..G.GGG..G/G..GG..G..G.G/G...........G/GGGGGGGGGGGGG';
	const FONT = {
		A: '.###./##.##/##.##/#####/##.##/##.##/##.##', P: '####./##.##/##.##/####./##.../##.../##...',
		R: '####./##.##/##.##/####./##.##/##.##/##.##', O: '.###./##.##/##.##/##.##/##.##/##.##/.###.',
		V: '##.##/##.##/##.##/##.##/##.##/.###./..#..', E: '#####/##.../##.../####./##.../##.../#####',
		D: '####./##.##/##.##/##.##/##.##/##.##/####.', Z: '#####/...##/..###/.###./###../##.../#####',
	};

	// A drawing is a list of [x, y, letter]. 0, 0 is the ground under Komala.
	const read = (art, left, top) => art.split('/').flatMap((row, y) => [...row].flatMap((letter, x) => (letter === '.' ? [] : [[left + x, top + y, letter]])));
	const both = (art, top, apart = 0) => read(art, 1 - art.indexOf('/'), top).flatMap(([x, y, letter]) => [[x - apart, y, letter], [apart - x, y, letter]]);
	const move = (cells, right, down) => cells.map(([x, y, letter]) => [x + right, y + down, letter]);
	const stand = (cells) => move(cells, 0, -1 - Math.max(...cells.map(([, y]) => y)));

	// Turns a drawing. Every new square asks what was there before, so no holes stay.
	function turn(cells, degrees) {
		const [across, down] = [Math.cos(degrees * Math.PI / 180), Math.sin(degrees * Math.PI / 180)];
		const before = new Map(cells.map(([x, y, letter]) => [x * 256 + y, letter]));
		const look = (x, y) => before.get(Math.round(x * across + y * down) * 256 + Math.round(y * across - x * down));
		const after = [];
		for (let y = -56; y < 56; y += 1) for (let x = -56; x < 56; x += 1) {
			// A square that touches only one other is a burr.
			if (look(x, y) && [look(x - 1, y), look(x + 1, y), look(x, y - 1), look(x, y + 1)].filter(Boolean).length > 1) after.push([x, y, look(x, y)]);
		}
		return after;
	}

	// One path for each color. What comes last in the list is in front.
	function draw(cells) {
		const paths = {};
		new Map(cells.map(([x, y, letter]) => [`${x} ${y}`, letter])).forEach((letter, at) => { paths[letter] = `${paths[letter] || ''}M${at}h1v1h-1z`; });
		return paths;
	}
	const picture = (cells) => Object.entries(draw(cells)).map(([letter, d]) => `<path class="${letter}" d="${d}"/>`).join('');

	// What it blows out of its nose
	function bubble(size, top = 15 - Math.floor(size / 2)) {
		const cells = Array.from({ length: size * size }, (_, n) => [n % size, Math.floor(n / size)]).flatMap(([x, y]) => {
			const far = Math.hypot(x + 0.5 - size / 2, y + 0.5 - size / 2) - size / 2;
			return far > 0 ? [] : [[4 + x, top + y, far > -1 ? 'o' : 'a']];
		});
		const shine = Math.ceil(size / 5) + 1;
		return size < 5 ? cells : [...cells, ...read(size > 8 ? '.ww/w./w' : 'w', 4 + shine, top + shine)];
	}
	const tool = (half = 23, more = '') => [...read(LOG + more, -6, -23 - more.length / 14), ...both(PLATE, -6).filter(([x]) => Math.abs(x) <= half)];
	const head = (ears, extra) => [...both(EAR, ears, 11), ...both(FACE, 1), ...read('h/h/h', -1, 11), ...extra];
	const hug = (drop, tilt, ears, extra = [], held = tool()) => stand([...both(BODY, -20), ...held, ...both(ARM, -20), ...both(FOOT, -12),
		...move(turn(move(head(ears, extra), 0, -18), tilt), 0, drop - 21)]);
	const mark = read(OK, -6, 1);
	const rolled = (degrees) => stand(turn(move(hug(0, 0, -1, mark, []), 0, 18), degrees));
	const drops = read('.gg....../.gg......./........../gg......../........../...g......', -34, -9);
	const POSES = {
		sit: () => hug(0, 0, 0), snore: () => hug(4, 0, 2, bubble(23, 13)),
		doze0: () => hug(0, 0, 0, bubble(3)), doze1: () => hug(1, 0, 0, bubble(5)),
		doze2: () => hug(2, 7, 1, bubble(7)), doze3: () => hug(2, 7, 1, bubble(9)),
		doze4: () => hug(4, 15, 2, bubble(10)), doze5: () => hug(4, 15, 2, bubble(13)),
		fly: () => turn(hug(-2, 0, -3), -11),
		slam: () => [...hug(5, 0, 3), ...drops, ...drops.map(([x, y, letter]) => [-x - 2, y - 2, letter])],
		empty: () => hug(3, 0, 2, bubble(9), []),
		bonk: () => [...hug(6, 0, 5, [], []), ...move(tool(), 0, -23)], marked: () => hug(1, 0, -2, mark, []),
		roll1: () => rolled(90), roll2: () => rolled(180), roll3: () => rolled(270),
		snug: () => [...stand(move(turn(tool(7, `/${LOG.slice(70)}`), -90), 22, 0)), ...both(PAW, -14, 4), ...move(head(1, [...mark, ...bubble(9)]), 0, -34)],
	};

	// One imprint. The word is written well twice, then the Zs take over.
	function ink(index, degrees, dry) {
		const word = 'APPROVED'.slice(0, 9 - index).padEnd(8, 'Z');
		const [across, down] = [Math.cos(degrees * Math.PI / 180), Math.sin(degrees * Math.PI / 180)];
		// Letters step up and down as a whole, so that they stay easy to read.
		const letters = dry ? [] : [...word].flatMap((letter, n) => read(FONT[letter], -2, -3).map(([x, y, tone]) => [
			Math.round((n * 6 - 21) * across) + x - Math.round(down * y), Math.round((n * 6 - 21) * down) + y, tone]));
		// Worn rubber: some spots of the edge stay blank.
		const edge = turn(Array.from({ length: 825 }, (_, n) => [n % 55 - 27, Math.floor(n / 55) - 7, '#']).filter(([x, y]) => Math.abs(x) > 25 || Math.abs(y) > 5), degrees)
			.filter(([x, y]) => (Math.imul((x >> 1) * 374761 + (y >> 1) * 668265 + index * 7919, 1274126177) >>> 16) % 100 > (dry ? 40 : 10));
		return draw([...edge, ...letters])['#'];
	}

	// Where it lands: the part of the page, how far across and down, and how crooked.
	const HOME = ['.pair', 0.42, 0];
	const WIDE = [
		['.pair', 0.8, 0.8, 4], ['.pair', 0.3, 0.86, -6], ['.sidebar', 0.5, 0.54, 8], ['.content-scroll', 0.7, 0.86, -9], ['#developer-subtabs', 0.62, 0.95, 11],
		['.pair', 0.38, 0.28, -13], ['.content-scroll', 0.3, 0.87, 16], ['.sidebar', 0.46, 0.84, -19], ['.pair', 0.92, 0.36, 22], ['.pair', 0.5, 0.72, -12],
	];
	const NARROW = [[0.62, 0.9], [0.7, 0.3], [0.3, 0.62], [0.2, 0.36], [0.8, 0.66], [0.45, 0.47], [0.2, 0.92], [0.76, 0.12], [0.82, 0.48], [0.5, 0.76]]
		.map((place, index) => ['.pair', ...place, WIDE[index][3]]);
	const spots = () => (innerWidth > 760 ? WIDE : NARROW);
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const popup = document.getElementById('update-modal');
	const pictures = {};
	let desk = null;

	const drawing = (name, content = '') => `<svg class="${name}" viewBox="0 0 1 1" shape-rendering="crispEdges" aria-hidden="true">${content}</svg>`;
	const shift = (element, x, y) => { element.style.translate = `calc(var(--unit) * ${x}) calc(var(--unit) * ${y})`; };
	function point([part, across, down]) {
		const box = document.querySelector(part).getBoundingClientRect();
		// Nothing of the panels shows above the tabs, however far the page is scrolled.
		const top = part === '.pair' ? document.querySelector('.content-scroll').getBoundingClientRect().top : 0;
		return [Math.round(box.left + box.width * across), Math.round(Math.max(top, box.top + box.height * down))];
	}
	function place() {
		const [left, top] = point(desk.at);
		desk.spot.style.cssText = `left: ${left}px; top: ${top}px`;
	}

	function show(pose, x = 0, y = 0) {
		pictures[pose] ||= picture(POSES[pose]());
		if (desk.pose !== pose) desk.komala.innerHTML = pictures[pose];
		desk.pose = pose;
		desk.komala.style.scale = pose === 'fly' && desk.left ? '-1 1' : '';  // It hangs behind the log.
		shift(desk.komala, x, y);
	}
	// The log without Komala
	const toss = (x, y, degrees = 0) => {
		desk.tool.innerHTML = picture(turn(move(tool(degrees < -45 ? 7 : 23), 0, 12), degrees));
		shift(desk.tool, x, y - 12);
	};
	const hide = () => desk.tool.replaceChildren();

	// Plays frames of [how long, pose, x, y, what happens]. Everything runs on this one timer.
	function act(frames, after) {
		clearTimeout(desk.timer);
		const next = () => {
			if (!frames.length) return after?.();
			const [time, pose, x, y, happen] = frames.shift();
			show(pose, x, y);
			happen?.();
			desk.timer = setTimeout(next, time);
		};
		next();
	}
	const jolt = (part) => { desk.jolts.push(document.querySelector(part).animate({ translate: ['0 3px', '0 -1px', '0'], easing: 'step-end' }, 180)); };
	function hop(to, height) {
		const from = point(desk.at);
		desk.at = to;
		place();
		const unit = desk.komala.getBoundingClientRect().width;
		const [x, y] = point(to).map((end, axis) => (from[axis] - end) / unit);
		desk.left = x > 0;
		return [0.12, 0.36, 0.62, 0.86].map((way) => [40, 'fly', Math.round(x * (1 - way)), Math.round(y * (1 - way) - 4 * height * way * (1 - way))]);
	}

	function press() {
		const index = desk.stamps.length;
		const [part, across, down, degrees] = spots()[index];
		const host = document.querySelector(part);
		host.insertAdjacentHTML('beforeend', drawing('approval', `<path d="${ink(index, degrees)}"/>`));
		const stamp = host.lastElementChild;
		stamp.style.cssText = `left: ${across * 100}%; top: ${down * 100}%`;
		desk.stamps.push({ stamp, index, degrees });
	}

	// Lands as often as the install has earned it, and nods off in between.
	function work() {
		const { due, stamps, depth, phase } = desk;
		desk.busy = stamps.length < due;
		if (desk.busy) {
			while (stamps.length < due - 1) press();
			const spot = spots()[stamps.length];
			act([...hop(spot, 24), [120, 'slam', 0, 0, () => { press(); jolt(spot[0]); }]], work);
		} else if (phase === 'installing' && !still.matches) {
			act([[700, `doze${depth * 2}`], [700, `doze${depth * 2 + 1}`]], work);
		} else show(`doze${depth * 2}`);
	}

	// All stamps come loose and sail down over the page.
	function shed() {
		const steps = [...Array(14).keys()];
		desk.stamps.splice(0).forEach(({ stamp, index, degrees }) => {
			const { left, top } = stamp.getBoundingClientRect();
			const side = index % 2 ? 1 : -1;
			desk.root.append(stamp);
			stamp.style.cssText = `left: ${left}px; top: ${top}px`;
			const time = { duration: 1250 + index % 4 * 110, delay: index * 7 % 10 * 35, fill: 'both' };
			const tilts = [14, 0, -14].map((more) => `path("${ink(index, degrees + side * more)}")`);
			stamp.firstChild.animate(steps.map((n) => ({ easing: 'step-end', d: tilts[Math.round(1 - Math.cos(n * 1.1))] })), time);
			stamp.animate(steps.map((n) => ({
				easing: 'step-end',
				translate: `${Math.round(Math.sin(n * 1.1) * 15) * side * 3}px ${n && Math.round((innerHeight - top + 90) * (n / 13) ** 1.5 - Math.abs(Math.cos(n * 1.1)) * 12)}px`,
			})), time).onfinish = () => stamp.remove();
		});
	}

	// The log bounces off without Komala and takes a while to come back.
	const approve = () => act([
		...hop(HOME, 30), [150, 'slam', 0, 0, () => jolt('.pair')],
		[50, 'empty', 0, 0, () => toss(0, -16)], [50, 'empty', 0, 0, () => toss(0, -50)], [560, 'empty', 0, 0, hide],
		[50, 'empty', 0, 0, () => toss(0, -60)], [280, 'bonk', 0, 0, () => { hide(); jolt('.sidebar'); jolt('.content-scroll'); shed(); }],
		[80, 'marked', 0, -2, () => toss(18, -34, -25)], [80, 'marked', 0, 0, () => toss(28, -22, -60)], [420, 'marked', 0, 0, () => toss(30, 4, -90)],
		[110, 'roll1', 6, 0], [110, 'roll2', 13, -2], [110, 'roll3', 18, 0], [0, 'snug', 14, 0, hide],
	]);

	// No ink left: an empty square, and the other stamps go the same way.
	function runDry() {
		const dry = () => {
			desk.spot.insertAdjacentHTML('afterbegin', drawing('approval dry', `<path d="${ink(0, -5, true)}"/>`));
			shift(desk.spot.firstChild, 54, -9);
		};
		if (still.matches) return dry(), show('snore');
		act([
			...hop(HOME, 30).map(([time, pose, x, y]) => [time, pose, x + 54, y - 7]), [320, 'slam', 54, -7, () => { dry(); jolt('.pair'); }],
			[60, 'fly', 40, -10, () => { desk.left = true; }], [60, 'fly', 18, -11], [160, 'slam'],
			...desk.stamps.splice(0).reverse().map(({ stamp, index, degrees }, n) => [130, `doze${Math.min(5, n >> 1)}`, 0, 0, () => {
				stamp.classList.add('dry');
				stamp.firstChild.setAttribute('d', ink(index, degrees, true));
				stamp.animate({ opacity: [1, 0] }, { delay: 260, duration: 600, easing: 'steps(3)', fill: 'forwards' }).onfinish = () => stamp.remove();
			}]), [0, 'snore'],
		]);
	}

	// The pop-up with the result would hide how it ends.
	function whenSeen(end) {
		const look = () => {
			if (!desk || !popup.classList.contains('hidden')) return;
			desk.watcher.disconnect();
			end();
		};
		desk.watcher = new MutationObserver(look);
		desk.watcher.observe(popup, { attributeFilter: ['class'] });
		queueMicrotask(look);
	}

	function clear() {
		if (!desk) return;
		clearTimeout(desk.timer);
		desk.watcher?.disconnect();
		desk.sizes.disconnect();
		desk.jolts.forEach((move) => move.cancel());
		removeEventListener('scroll', place, true);
		desk.root.remove();
		document.querySelectorAll('.approval').forEach((stamp) => stamp.remove());
		desk = null;
	}

	function build() {
		document.body.insertAdjacentHTML('beforeend', `<div class="approvals" aria-hidden="true"><i>${drawing('komala')}${drawing('komala')}</i></div>`);
		const root = document.body.lastElementChild;
		const spot = root.firstChild;
		desk = { root, spot, komala: spot.firstChild, tool: spot.lastChild, stamps: [], jolts: [], at: HOME, due: 0, depth: 0 };
		desk.sizes = new ResizeObserver(place);
		[root, document.querySelector('.pair')].forEach((element) => desk.sizes.observe(element));
		addEventListener('scroll', place, true);
		place();
		show('sit');
	}

	window.updateAnimations['developer-stamps'] = ({ view, phase, percent }) => {
		if (!['source', 'current'].includes(view)) return clear();
		const before = desk?.phase;
		const end = { done: approve, failed: runDry }[phase];
		if (before && before !== phase && !(before === 'installing' && end)) clear();
		if (!desk) build();
		desk.phase = phase;
		if (phase === 'installing') {
			const reached = (percent || 0) * 11 / 100;
			desk.due = Math.min(10, Math.floor(reached));  // The eleventh is for the end.
			desk.depth = Math.floor(reached % 1 * 3);
			// Whoever comes back to the tab finds the page as it is by now.
			if (!before || still.matches) {
				while (desk.stamps.length < desk.due) press();
				if (desk.due && !still.matches) desk.at = spots()[desk.due - 1];
				place();
			}
			if (!desk.busy) work();
		} else if (end && phase !== before) {
			if (before && !still.matches) return whenSeen(end);
			desk.stamps.splice(0).forEach(({ stamp }) => stamp.remove());
			if (phase === 'done') show('snug', 14);
			else runDry();
		}
	};
})();
