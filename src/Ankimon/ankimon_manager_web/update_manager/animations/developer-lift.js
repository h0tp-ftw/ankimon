// Developer: one small parcel is to go up in the lift. At every floor somebody else squeezes in, because
// there is always room for one more little thing. The lift is as high up as the install is far.
(() => {
	'use strict';
	// A letter is a square of a picture: [type color, lighter or darker, turns green in the face].
	const TONES = {
		k: ['black'], w: ['white'], r: ['fighting'], s: ['poison'], b: ['water'], n: ['water', -0.5], a: ['water', 0.25, 1], A: ['water', -0.1, 1], q: ['fairy', 0.35], Q: ['fairy'],
		c: ['ground', 0.6, 1], C: ['ground', 0.3, 1], e: ['electric', 0.2, 1], E: ['electric', -0.15, 1], f: ['grass'], F: ['grass', -0.35], o: ['dark', 0.15], O: ['dark', -0.15],
		p: ['ghost'], P: ['ghost', -0.3], l: ['steel', 0.5], g: ['steel'], G: ['steel', -0.3], i: ['steel', 0.5, 1], h: ['steel', 0, 1], H: ['steel', -0.3, 1],
	};
	// A body is made of pictures [rows, x, y] and of boulders [x, y, radius]. The face depends on the mood.
	const [X, ILL] = ['k.k/.k./k.k', '.kk..kk/k..kk'];  // A dizzy eye and a queasy mouth
	const HEAD = '..k/.khk/.khk/.khik/.khHk.kkk/.khhkkhhhkk/khhhhhhhhhHk/khhhhhhhhHHHk/khhhhhhhhHHHk/khhhhhhhHHHk/khhkkkkHHHk/.kkrrrkkHk/.khkkkhhk/..kkkkkk';
	const onixFace = (x) => ({ calm: [['kk/.wk', x + 4, 7]], up: [['wk/ww', x + 4, 7]], sick: [[X, x + 3, 6]] });
	const coil = (x, from) => Array.from({ length: 11 }, (_, n) => (from + 31 * n) * Math.PI / 180)
		.map((a) => [x + 7.6 * Math.cos(a), 9.5 + 6.6 * Math.sin(a), 3.3]);
	const WHO = {
		togepi: { w: 12, h: 15, calm: [['k....k/k....k/..rr', 3, 4]], up: [['k....k/k....k/./...k', 3, 3]], sick: [[X, 2, 3], [X, 7, 3], ['k.k/.k', 4, 6]], body: [['..k..k..k/.kckkckkck/.kcckcckcckk/kcccccccccck/kcccccccccck/kcccccccccck/kccccccccCCk/kwccwccwcCwk/kwwwwwwwwwwk/kwrrwwwwbwwk/kwwrwwwbbbwk/.kwwwwwwwwk/.kkwwwwwwkk/.kcckkkkcck/..kk....kk', 0, 0]] },
		wobbuffet: { w: 22, h: 20, calm: [['k.......k/.kk...kk/k.......k', 8, 4], ['kkkkkkk/.krrrk/..kkk', 9, 8]], up: [['kkk..kkk', 9, 3], ['kk/kk', 12, 7]], sick: [[X, 8, 3], [X, 14, 3], [ILL, 9, 8]], body: [['..........kkkkkk/.kk.....kkaaaaaakk/kaak...kaaaaaaaaaak/kaak..kaaaaaaaaaaaak/kaaak.kaaaaaaaaaaaak/.kaaakkaaaaaaaaaaaak/.kaaaaaaaaaaaaaaaaaak/..kaaaaaaaaaaaaaaakaak/...kkaaaaaaaaaaaaAkkak/.....kaaaaaaaaaaaAkkak/.....kaaaaaaaaaaAAkaak/.....kaaaaaaaaaaAAaak/......kaaaaaaaaaAkkk/......kaaaaaaaaAAk/......kaaaaaaaaAAk/......kaaaaaaaAAkkkkk/.....kaaaaaaaaaAkkwkkk/....kaaaAaaaaAaaAkkkk/....kaakkaaaakkaak/.....kk..kkkk..kk', 0, 0]] },
		onix: { w: 24, h: 24, ...onixFace(0), body: [[23.5, 16.5, 1.6], [22, 19, 2], [19, 20.6, 2.5], [15, 20.8, 3], [11.8, 18, 3.2], [13.5, 13.6, 3.5], [18, 11.8, 4], [20.6, 7.2, 4.2], [16, 4.6, 4.4], [HEAD, 0, 1]] },
		// Onix fits only when it is tied in a bow.
		bow: { w: 42, h: 22, ...onixFace(14), body: [[37.6, 17, 1.5], [35, 18.8, 1.9], [31.5, 19.6, 2.3], [27.5, 18.6, 2.6], [24, 16, 3], ...coil(32.5, 205), ...coil(9.5, 25), [17, 8, 3.2], [25, 8, 3.2], [17.5, 13, 3.4], [25, 13, 3.4], [HEAD, 14, 1]] },
		snorlax: { w: 27, h: 23, calm: [['kkk...kkk/./..w...w/..kkkkk', 6, 7]], up: [['kkk...kkk/./...kk/...kk', 6, 6]], sick: [[X, 6, 5], [X, 12, 5], [ILL, 7, 9]], body: [['......kk........kk/.....knnk......knnk/.....knnnkkkkkknnnk/....knnnnnnnnnnnnnnk/....knnccccnnccccnnk/...knncccccccccccccnnk/...knccccccccccccccnnk/kk.knccccccccccccccnnk..kk/nnkknccccccccccccccnnkkknnk/nnnnnncccccccccccccnnnnnnnk/knnnnnncccccccccccnnnnnnnk/.knnnncccccccccccccnnnnnk/..knnccccccccccccccccnnk/..knccccccccccccccccccnk/.knncccccccccccccccccCnnk/.kncccccccccccccccccccCnk/.kncccccccccccccccccccCnk/kkkkccccccccccccccccckkkkk/kccckcccccccccccccccCkccck/kcoockcccccccccccccCkcoocck/kcoockccccccccccccCCkcoocck/kccccknkkkkkkkkkkknnkccccck/.kkkkkk...........kkkkkkkk', 0, 0]] },
		exeggutor: { w: 24, h: 24, calm: [['k..k.....k...k/k..k.....k...k/..........k..k/kkkk.......kk', 3, 11]], up: [['k..k.....k...k/k..k.....k...k/./.kk........k', 3, 10]], sick: [[X, 2, 11], [X, 6, 11], [X, 12, 11], [X, 16, 11]], body: [['...kkk.....kkk......kk/..kfffkk.kkfffk..kkkffk/...kkfffkfffkk.kkffffk/.kkkkffffffffkkffffkkkk/kffffffffffffffffffffffk/.kkkkfFffffffffffFffkkk/...kffFkffFfffFkkfffk/..kffkk.kfFffk..kkkffk/..kkk.kkkkFFkkkkk..kkk/...kkkeeekkkkeeeekk/..keeeeeeekeeeeeeeek/.keeeeeeeekeeeeeeeeek/.keeeeeeeekeeeeeeeeek/.keeeeeeeEkeeeeeeeeEk/.kEeeeeeEEkkeeeeeeEEk/..kEEEEEEkkkkEEEEEEk/...kkkkkkookkkkkkkk/......koooooook/......kooooooook/.....kooOOOOOook/.....koooooooooook/....kooOOOOOOOOook/....kooookkkkkoook/....kkkkk....kkkkk', 0, 0]] },
		stunky: { w: 24, h: 20, body: [['................kkk/..............kkpppk.kk/.............kccppppkppk/............kccppppppppk/............kccpppppkkk/...kk.......kcccpppppppk/..kcck......kccppppppppk/..kccck.....kccpppppkkk/.kkccckkk...kccppppppppk/kppcccpppk..kccpppppppk/kpppccppppkkccccppppkk/kpppppppppcccccpppk/kppppppppkcccppppk/kppppppppkppppppppk/kcppppppckppppppppk/kccccccccpppppppPPk/.kcccccckppppppPPk/..kkkkkkppkkkkppk/......kppk..kppk/......kkk...kkk', 0, 0], ['kkk..kkk/wwk..wwk/wkk..wkk', 1, 10], ['k....k/.kkkk', 2, 15]] },
		parcel: { w: 10, h: 8, body: [['kkkkkkkkkk/kqqqssqqqk/kqqqssqqqk/kkkkkkkkkk/kQQQssQQQk/kQQQssQQQk/kQQQssQQQk/kkkkkkkkkk', 0, 0]] }, puff: { w: 17, h: 12, body: [[4, 8, 3.4], [13, 8, 3.4], [8.5, 6.2, 4.8]] },
	};
	// Where everybody is when so many are in the lift: [x, y, layer]. Then how far across the page the
	// stench throws them, and by how many quarter turns.
	const CROWD = {
		togepi: { spots: [[17, 0, 5], [2, 0, 5], [5, -4, 1], [6, -1, 3]], far: 0.97, turns: 14 }, wobbuffet: { spots: [, [14, 0, 2], [25, -1, 2], [29, -2, 2]], far: 0.62, turns: 5 },
		onix: { spots: [,, [1, 0, 4], [1, 4, 4]], far: 0.04, turns: 4 }, snorlax: { spots: [,,, [10, -5, 1]], far: 0.34, turns: 6 },
		exeggutor: { spots: [,,,, [13, -18, 0]], far: 0.8, turns: -3 }, stunky: { spots: [[-6, 0, 7]] },
	};

	function paths(parts) {
		const cells = {};
		parts.forEach(([art, left, top]) => {
			if (typeof art === 'string') art.split('/').forEach((row, y) => [...row].forEach((letter, x) => { if (letter !== '.') cells[[left + x, top + y]] = letter; }));
			else for (let n = 0; n < 144; n += 1) {  // A boulder has its light from the upper left.
				const [x, y] = [Math.round(art) - 6 + n % 12, Math.round(left) - 6 + Math.floor(n / 12)];
				const [far, dark] = [Math.hypot(x + 0.5 - art, y + 0.5 - left), (x + 0.5 - art + (y + 0.5 - left) * 1.2) / top];
				if (far <= top + 0.3) cells[[x, y]] = far > top - 0.7 ? 'k' : dark < -0.75 ? 'l' : dark > 0.55 ? 'G' : 'g';
			}
		});
		const tones = {};
		Object.entries(cells).forEach(([at, letter]) => { tones[letter] = `${tones[letter] || ''}M${at}h1v1h-1z`; });
		return Object.entries(tones).map(([letter, d]) => {
			const [type, light, face] = TONES[letter];
			const fill = 'kw'.includes(letter) ? type : face ? `var(--face, var(--type-${type}))` : `var(--type-${type})`;
			return `<path d="${d}" style="fill: ${fill}"/>${light ? `<path d="${d}" fill="${light > 0 ? 'white' : 'black'}" opacity="${Math.abs(light)}"/>` : ''}`;
		}).join('');
	}
	function picture(name) {
		const { w, h, ...parts } = WHO[name];
		return `<svg viewBox="0 0 ${w} ${h}" style="--w: ${w}; --h: ${h}" shape-rendering="crispEdges">${['body', 'calm', 'up', 'sick']
			.map((part) => (parts[part] ? `<g class="${part}">${paths(parts[part])}</g>` : '')).join('')}</svg>`;
	}

	const reduced = matchMedia('(prefers-reduced-motion: reduce)');
	const modal = document.getElementById('update-modal');
	let lift;
	let shown = '';  // The phase on the page
	let progress = 0;
	let ended = false;  // The end has been seen.
	let timer = 0;  // One thing happens after another, so there is only ever one.
	// A quick lift takes no time and moves nothing: it shows how things stand. What still waited for
	// another lift never goes on.
	const wait = (ms, mine = lift) => new Promise((go) => {
		if (mine.quick) queueMicrotask(() => lift === mine && go());
		else timer = setTimeout(go, ms);
	});
	const move = (element, frames, options) => { if (!lift.quick) element.animate(frames, options); };
	const closed = new MutationObserver(() => { if (modal.classList.contains('hidden')) finish(); });
	const at = ([x, y]) => `calc(var(--u) * ${Math.round(x)}) calc(var(--u) * ${Math.round(y)})`;
	const put = (rider, spot) => { rider.style.translate = at(spot); };
	// In an arc and by whole squares, tumbling by quarter turns.
	function hop(rider, [x0, y0], [x1, y1], ms, height, turns = 0) {
		const count = Math.round(ms / 45);
		move(rider, Array.from({ length: count + 1 }, (_, n) => n / count).map((t) => ({ easing: 'steps(1)', rotate: `${Math.round(turns * t) * 90}deg`,
			translate: at([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t - 4 * height * t * (1 - t)]) })), ms);
		put(rider, [x1, y1]);
		rider.style.rotate = `${turns * 90}deg`;
	}
	function rider(name, home, spot) {
		home.insertAdjacentHTML('beforeend', `<i class="lift-rider" data-who="${name}" style="translate: ${at(spot)}">${picture(name)}${name === 'onix' ? picture('bow') : ''}</i>`);
		return home.lastElementChild;
	}
	// A place on the landing is a place beside the lift, so nobody jumps when they change over.
	const outside = (name, strip = lift.strip) => [strip ? -1 - WHO[name].w : -2 - Math.max(WHO[name].w, 14 + WHO[name].w / 2), 0];

	function clear() {
		clearTimeout(timer);
		closed.disconnect();
		removeEventListener('resize', resized);
		lift = lift?.root.remove();
	}
	function build() {
		clear();
		// In a small window the sidebar is a strip at the top, too low for a lift. A view onto the shaft
		// opens in the panel of what is installed then, or above the tabs if that panel is narrow too.
		const [sidebar, pair, panel, last, link, scroll] = ['.sidebar', '.pair', '.side', '.sidebar-nav > :last-child', '#github-link', '.content-scroll'].map((part) => document.querySelector(part));
		const strip = !last.offsetHeight;
		const stacked = strip && innerWidth < 536;
		// Behind the words of the panels, and below a list that is open
		(stacked ? pair : sidebar).insertAdjacentHTML(stacked ? 'afterbegin' : 'beforeend', `<div class="lift" data-phase="${shown}" aria-hidden="true"><div class="lift-view"><div class="lift-house"><i class="lift-shaft"></i>
			<div class="lift-cage"><i class="lift-rope"></i><div class="lift-car"><i class="lift-lamp"></i><i class="lift-gate"></i><i class="lift-gate"></i><div class="lift-inside"></div></div></div></div></div></div>`);
		const root = document.querySelector('.lift');
		const [view, house, shaft, cage, car, inside] = ['view', 'house', 'shaft', 'cage', 'car', 'inside'].map((part) => root.querySelector(`.lift-${part}`));
		// From the last section down to the ground
		const box = (element) => element.getBoundingClientRect();
		const top = stacked ? 2 : strip ? 0 : box(last).bottom + 6;
		const high = stacked ? panel.offsetHeight - 4 : (strip ? box(scroll).top : innerHeight) - top;
		const u = strip || sidebar.clientWidth < 236 ? 2 : 3;
		const count = strip ? 6 : Math.max(3, Math.min(7, Math.floor(high / (28 * u))));
		const cell = Math.floor(strip ? 30 : high / count / u);
		root.classList.toggle('strip', strip);
		root.style.cssText = `--u: ${u}px; bottom: ${stacked ? box(pair).bottom - box(scroll.firstElementChild).bottom : 0}px`;
		view.style.cssText = `top: ${top}px; right: ${stacked ? 2 : strip ? innerWidth - box(link).left - 2 : 0}px; height: ${high}px`;
		const names = [...Object.keys(CROWD).slice(0, count - 2), 'stunky'];
		shaft.insertAdjacentHTML('afterend', [...names, ''].map((name, floor) => `<div class="lift-floor ${name && 'called'}" style="--i: ${floor}; bottom: calc(var(--u) * ${floor * cell}); height: calc(var(--u) * ${cell})">
			<b>${floor || 'G'}</b><i class="lift-call"></i><div class="lift-spot"></div></div>`).join(''));
		const spots = root.querySelectorAll('.lift-spot');
		// A house that is higher than its view goes down by the difference on the way up.
		lift = { root, strip, u, cell, house, cage, car, inside, gates: root.querySelectorAll('.lift-gate'), top: count - 1, at: 0, y: 0, aboard: 0,
			sinks: strip ? 1 - (high / u - cell - 14) / (count - 1) / cell : 0,
			parcel: rider('parcel', inside, [35, 0]), riders: names.map((name, floor) => rider(name, spots[floor], outside(name, strip))) };
		addEventListener('resize', resized);
	}

	const open = (gate, on) => lift.gates[gate].classList.toggle('open', on);
	const sag = (depth) => move(lift.car, { translate: [at([0, depth]), at([0, 0])] }, { duration: 160, easing: 'steps(2)' });
	async function board(guest, pace = 1) {
		open(0, true);
		await wait(90 * pace);
		guest.closest('.lift-floor').classList.remove('called');
		guest.querySelector('svg:has(+ svg)')?.remove();  // Onix ties itself up.
		lift.inside.append(guest);
		lift.aboard += 1;
		lift.riders.slice(0, lift.aboard).forEach((other) => {  // Everybody who is in makes room.
			const spot = CROWD[other.dataset.who].spots.slice(0, lift.aboard).pop();
			other.style.zIndex = spot[2];
			if (other === guest) hop(guest, outside(guest.dataset.who), spot, 270 * pace, 7);
			else put(other, spot);
		});
		await wait(270 * pace);
		open(0, false);
		sag(Math.min(3, lift.aboard));
		await wait(110 * pace);
	}
	// Moves by whole squares, the lift and the house at the same time.
	function ride(to, ms) {
		const { y: from, cage, house, sinks } = lift;
		const y = Math.round(to * lift.cell);
		const count = Math.abs(y - from);
		Object.assign(lift, { at: to, y });
		[[cage, -1], [house, sinks]].forEach(([element, way]) => {
			element.style.translate = at([0, way * y]);
			if (count && way) move(element, Array.from({ length: count + 1 }, (_, n) => ({ easing: 'steps(1)', translate: at([0, way * (from + (y - from) * n / count)]) })), ms);
		});
		return wait(ms);
	}
	// Up as far as the install is, in a hurry when it is behind. Whoever waits at the last floor but
	// one waits for the result.
	async function run() {
		if (lift.busy) return;
		lift.busy = true;
		for (;;) {
			const goal = progress / 100 * (lift.top - 1);
			const next = Math.min(goal, lift.aboard);
			const pace = goal - lift.at > 0.3 ? 0.5 : 1;
			if (lift.at === lift.aboard && lift.aboard < lift.top - 1) await board(lift.riders[lift.aboard], pace);
			else if (next > lift.at) await ride(next, Math.max(60, (next - lift.at) * 360 * pace));
			else break;
		}
		lift.busy = false;
	}

	async function finish() {
		const { root, riders, parcel, strip, u } = lift;
		const [others, stunky] = [riders.slice(0, lift.aboard), riders[riders.length - 1]];
		closed.disconnect();
		ended = true;
		if (shown === 'failed') {  // Everybody studies the ceiling, nobody gets off, and it is a long way down.
			root.dataset.mood = 'up';
			await ride(0, lift.y * 110);
			return sag(2);
		}
		await wait(150);
		await board(stunky);
		root.dataset.mood = 'silent';
		await wait(850);
		root.dataset.mood = 'sick';
		await wait(400);
		open(1, true);
		const page = root.getBoundingClientRect();
		const place = (element) => { const box = element.getBoundingClientRect(); return [(box.left - page.left) / u, (box.bottom - page.bottom) / u]; };
		const [x, y] = place(lift.car);
		for (let n = 0; n < 18 && !lift.quick; n += 1) {
			const [puff, far] = [rider('puff', root, [0, 0]), 14 + n * 11 % 17 * 2];
			hop(puff, [x + 14 + n % 4 * 5, y - 4 - n % 3 * 5], [x + 22 + Math.cos(n * 2.4) * far * 1.5, y - 8 + Math.sin(n * 2.4) * far], 360 + n * 7 % 6 * 80, 3);
			put(puff, [0, 400]);  // Gone with the wind
		}
		// They come down in the empty space under the page, or out of sight if there is none.
		const side = strip ? 0 : page.width;
		const full = document.querySelector('.update-content').getBoundingClientRect().bottom > innerHeight - 24 * u;
		others.forEach((other) => {
			const [{ far, turns }, from] = [CROWD[other.dataset.who], place(other)];
			root.append(other);
			hop(other, from, [(side + far * (innerWidth - side - 44 * u)) / u, Math.max(0, innerHeight - page.bottom) / u + (full ? 60 : 0)], 620 + far * 260, 34, turns);
		});
		sag(-3);
		await wait(560);
		put(stunky, [9, 0]);  // All that space.
		await wait(260);
		await ride(lift.top, 420);
		open(0, true);
		put(parcel, [8, -14]);
		await wait(280);
		const [x0] = outside('stunky');
		put(stunky, [x0, 0]);
		put(parcel, [x0 - 1, -14]);
	}

	// How things stand, or from the ground floor for whoever saw it begin.
	async function show(quick) {
		build();
		if (['idle', 'same', 'checking'].includes(shown)) return;
		lift.quick = quick;
		lift.root.classList.add(quick ? 'still' : 'fresh');
		await run();
		if (!quick || (reduced.matches && shown === 'installing')) return;
		if (reduced.matches || ended) return void finish();
		lift.quick = false;
		lift.root.classList.remove('still');
		if (shown === 'installing') return void run();
		await wait(150);  // The pop-up with the result opens first.
		if (modal.classList.contains('hidden')) finish();
		else closed.observe(modal, { attributeFilter: ['class'] });
	}
	const resized = () => show(true);

	window.updateAnimations['developer-lift'] = ({ view, phase, percent }) => {
		const before = shown;
		shown = ['source', 'current'].includes(view) ? phase : '';
		if (!shown) return clear();
		if (phase === 'installing') progress = Math.max(before === phase ? progress : 0, percent || 0);
		else if (phase === 'done') progress = 100;
		else if (phase === 'failed') progress = document.querySelector('#update-progress progress').value;
		if (before === phase && lift) return phase === 'installing' && (reduced.matches ? resized() : run());
		ended = false;
		show(reduced.matches || phase !== 'installing' || !before || percent > 10);
	};
})();
