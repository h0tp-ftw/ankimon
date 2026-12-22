// Pre-release: Cosmoem is 10 cm tall and weighs 999.9 kg. While main installs, it sits on the
// dialogue box, and the page sags around it like a hammock, one notch for every 4 percent.
(() => {
	'use strict';
	const COSMOEM = `
		.........##......... .......##yg##....... ..#...#yygggb#...#.. ..##..#ygyggb#..##.. ..#yb.#yggggb#.bg#..
		..#ygb#bygbbb#bgg#.. .#.#ggbbnlnnbbgg#.#. #yy##ybnnppnnbg##yg# #yyyybnp####lnbyyyg# #yygbbn######nbbggg#
		#yyyybl######nbyyyg# #ygggbnyy##yynbgggg# #gbbbbnp####pnbbbbg# .#gggggbnnnnlbggggb# .##gg#ybbnnnbbg#gb#.
		...##ybb#byb#bgb##.. ...#ygg#yygg##ggb#.. ...#gb##yggb#.#b##.. ....##..#gb#...#.... .........##.........`;
	// What bends. Every part moves by itself, so that a click still lands where it aims.
	const PARTS = `.top-bar > *, #release-subtabs .px-tab, .side, .pair-arrow, #update-dialogue,
		.group > .px-heading, .group .px-row > *, .sidebar-nav .px-nav`;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const box = document.getElementById('update-dialogue');
	const clamp = (value) => Math.min(1, Math.max(0, value));
	const flatten = (part, element) => {
		Object.assign(element.style, { translate: '', filter: '' });
		element.classList.remove('thrown');
	};
	let page = null;
	let before = '';
	let made = 0;

	// How deep the page hangs at a point across the window: under the weight, and when it tips to the left.
	const sag = (x) => (1 - clamp((Math.abs(x - page.middle) - 16) / ((x < page.middle ? page.middle : innerWidth - page.middle) - 16))) ** 1.7;
	const tip = (x) => clamp(1 - x / innerWidth) ** 1.4;

	function build() {
		const tones = {};
		COSMOEM.trim().split(/\s+/).forEach((row, y) => [...row].forEach((tone, x) => {
			if (tone !== '.') tones[tone] = (tones[tone] || '') + `M${x} ${y}h1v1h-1z`;
		}));
		const paths = Object.entries(tones).map(([tone, d]) => `<path class="${tone}" d="${d}"/>`).join('');
		document.body.insertAdjacentHTML('beforeend', `<div class="heavy" aria-hidden="true"><svg></svg><svg shape-rendering="crispEdges"><path/></svg>
			<div class="cosmoem"><svg viewBox="0 0 20 20" shape-rendering="crispEdges">${paths}</svg><b>999.9 kg</b></div></div>`);
		const root = document.body.lastChild;
		page = { root, bends: root.children[0], floor: root.children[1], cosmoem: root.children[2], parts: new Map(), copies: [], depth: 0, tilt: 0, lift: 14, goal: 0 };
		page.watch = new ResizeObserver(() => {
			measure();
			if (still.matches && before !== 'idle') end(before);
			else pose();
		});
		[document.body, document.querySelector('.pair'), box].forEach((part) => page.watch.observe(part));
		addEventListener('scroll', place, true);
	}

	function clear() {
		if (!page) return;
		clearInterval(page.timer);
		page.watch?.disconnect();
		clearTimeout(page.last);
		removeEventListener('scroll', place, true);
		page.depth = page.tilt = 0;
		pose();
		page.parts.forEach(flatten);
		page.root.remove();
		page = null;
	}

	// Finds the parts and gives each one a map of how it bends.
	function measure() {
		const known = page.parts;  // By element. A part that is still the same keeps its map.
		const { left: start, width: wide, height: high, top } = box.getBoundingClientRect();
		const line = top - (known.get(box)?.shift || 0);
		page.x = page.middle = Math.round(start + wide / 2);
		page.most = Math.max(60, Math.round(innerWidth * 0.127));
		page.parts = new Map();
		document.querySelectorAll(PARTS).forEach((element) => {
			const { left, top: y, width, height } = element.getBoundingClientRect();
			if (!width) return;
			const old = known.get(element);
			known.delete(element);
			const key = [left, width, height, innerWidth].join();
			const part = old?.key === key ? old : { ...bendable(element, left, width, height, old), key };
			const middle = part.middle = y - (old?.shift || 0) + height / 2;
			// The box carries the weight. The farther a part is from it, the less it moves.
			part.pull = Math.max(0.15, 1 - (middle < line ? (line - middle) / 270 : Math.max(0, middle - line - high) / 430));
			page.parts.set(element, part);
		});
		known.forEach(flatten);
	}

	// A displacement map moves each column of a part by whole pixels, so its text stays sharp. Red
	// holds the sag and green the tip. The part itself moves by what happens at one point of it.
	function bendable(element, left, width, height, old) {
		old?.filter.remove();
		const wide = Math.ceil(width) + 48;  // The cursor hangs outside of its row.
		const hold = left + width * (element === box ? 0.92 : 0.5);  // The box's button is what counts.
		const bends = [sag, tip].map((shape) => Array.from({ length: wide }, (_, x) => shape(left - 24 + x) - shape(hold)));
		const reach = Math.max(0.02, ...bends.flat().map(Math.abs));
		const map = Object.assign(document.createElement('canvas'), { width: wide, height: 1 }).getContext('2d');
		const row = map.createImageData(wide, 1);
		for (let x = 0; x < wide; x += 1) row.data.set([...bends.map((bend) => 127.5 - bend[x] / reach * 127.5), 0, 255], x * 4);
		map.putImageData(row, 0, 0);
		const room = Math.ceil(reach * page.most * 1.3) + 8;
		const area = `x="-24" y="${-room}" width="${wide}" height="${Math.ceil(height) + room * 2}"`;
		page.bends.insertAdjacentHTML('beforeend', `<filter id="heavy-${made += 1}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB" ${area}>
			<feImage href="${map.canvas.toDataURL()}" preserveAspectRatio="none" ${area}/><feColorMatrix result="map"/>
			<feDisplacementMap in="SourceGraphic" in2="map" xChannelSelector="R" yChannelSelector="G"/></filter>`);
		const filter = page.bends.lastChild;
		return { filter, reach, hold, shift: 0, mix: filter.children[1], bend: filter.children[2] };
	}

	// Hangs a part this many pixels deep under the weight, and this many at the left edge.
	function hang(part, element, down, aside = 0) {
		const all = Math.abs(down) + Math.abs(aside) || 1;
		const [p, q] = [down / all, aside / all];
		part.mix.setAttribute('values', `0 0 0 0 0.5 ${p} ${q} 0 0 ${(1 - p - q) / 2} 0 0 0 0 0 0 0 0 0 1`);
		part.bend.setAttribute('scale', 2 * part.reach * all);
		part.shift = Math.round(down * sag(part.hold) + aside * tip(part.hold));
		element.style.translate = part.shift ? `0 ${part.shift}px` : '';
		element.style.filter = all > 1 ? `url(#${part.filter.id})` : '';
	}

	function place() {
		page.ground = box.getBoundingClientRect().top - page.parts.get(box).shift + page.depth * sag(page.x) + page.tilt * tip(page.x);
		page.cosmoem.style.translate = `${Math.round(page.x) - 20}px ${Math.round(page.y ?? page.ground - page.lift) - 38}px`;
	}

	function pose(bent = ({ pull }) => [page.depth * pull, page.tilt * pull]) {
		page.parts.forEach((part, element) => hang(part, element, ...bent(part)));
		place();
		// The version and the badge are loose. Once it is steep enough, they slip towards the middle.
		Object.entries({ 'installed-version': page.depth, 'branch-badge': page.depth + page.tilt }).forEach(([id, deep], index) => {
			const item = document.getElementById(id);
			const far = 2 * Math.round(clamp(deep / page.most * 1.6 - 0.6) * item.closest('.side').offsetWidth * 0.15);
			item.style.translate = far ? `${index ? -far : far}px` : '';
		});
	}

	function run(step) {
		clearInterval(page.timer);
		let ticks = 0;
		page.timer = setInterval(() => step((ticks += 1) / 20), 50);
	}

	// Follows the install and creaks every time it gives way. The first time, Cosmoem touches down
	// like a feather, and the page needs a moment to notice.
	function sink(wait = 0) {
		let creaks = 0;
		page.landing = Boolean(wait);
		run((time) => {
			page.lift = Math.max(0, wait * 20 - Math.round(time * 20) * 2);
			if (time < wait) return place();
			page.landing = false;
			const left = page.goal - page.depth;
			if (left > 0 && !creaks) page.depth += Math.min(left, Math.max(5, left * 0.4));
			else page.depth = page.goal + [7, -4, 2, 0][creaks];
			page.tilt = [0, 5, -4, 0][creaks];
			if (left <= 0 || creaks) creaks += 1;
			if (page.depth > page.most * 0.45) page.root.classList.add('tagged');
			pose();
			if (creaks > 3) clearInterval(page.timer);
		});
	}

	// It weighs nothing after all, and is well on its way before the page notices. The page twangs
	// up, throws the tabs across the header and catches them from left to right. Only pictures of
	// them fly: the tabs stay in their places, a little dimmed, and take every click.
	function floatOff() {
		const [deep, start] = [page.depth, page.ground];
		const { left, width } = box.getBoundingClientRect();
		const swing = (time) => {
			const now = time < 0 ? deep : deep * Math.cos(time * 11) * Math.exp(time * -2);
			return Math.abs(now) < 2 ? 0 : now;
		};
		run((time) => {
			if (time > 3) return clear();
			page.y = start - 2 * Math.round(Math.max(0, time - 0.15) ** 1.4 * 75);
			page.x = page.middle + 2 * Math.round(Math.sin(time * 5) * 4);
			page.depth = swing(time - 0.7);
			pose(({ pull }) => {
				const now = swing(time - 0.7 - (1 - pull) * 0.12);
				// On the way up everything moves as one, or the panels would run into each other.
				return [now * (now > 0 ? pull : 0.55)];
			});
			document.querySelectorAll('#release-subtabs .px-tab').forEach((tab, index) => {
				const flight = (time - 0.84) / (0.85 + index * 0.17);
				const part = page.parts.get(tab);
				if (flight <= 0 || !part) return;
				hang(part, tab, flight < 1 ? 0 : Math.max(0, 16 - Math.round((flight - 1) * 100)));
				const copy = page.copies[index] ||= page.root.insertBefore(Object.assign(document.createElement('span'), {
					className: 'px-tab', innerHTML: tab.innerHTML, ariaCurrent: tab.ariaCurrent, style: `color: ${getComputedStyle(tab).color}`,
				}), page.cosmoem);
				tab.classList.toggle('thrown', flight < 1);
				if (flight >= 1) return copy.remove();
				const { left: x, top: y } = tab.getBoundingClientRect();
				// Up first and then across, so that none of them covers another one's place.
				const away = (left + width * [0.72, 0.46, 0.2][index] - part.hold) * Math.sin(flight * Math.PI) ** 2;
				const up = (1 - Math.abs(flight * 2 - 1) ** 3) * [66, 46, 26][index];
				copy.style.translate = `${Math.round(x + away)}px ${Math.round(y - up)}px`;
				copy.style.rotate = `${Math.floor(flight * 4) * [90, -90, 90][index]}deg`;
			});
		});
	}

	// The end of the page on the left, and the bottom of the window with a dent of this many pixels.
	const edge = () => Math.max(box.getBoundingClientRect().left - 20, 26);
	function dent(deep, low = 0) {
		let line = 'M-4 99';
		for (let x = 0; x < innerWidth + 8; x += 4) line += `V${26 + 2 * Math.round(deep / 2 * (1 - clamp((Math.abs(x - page.x) - 14) / 44)))}H${x}`;
		page.floor.firstChild.setAttribute('d', `${line}V99z`);
		page.floor.style.translate = `0 ${Math.round(low)}px`;
	}

	// The page tips over, and it slides off the edge into the bottom of the window. Then the page
	// creaks back up, one level at a time from below, and the dent pops out last.
	function slideOff() {
		const [deep, off, floor] = [page.depth, edge(), innerHeight - 4];
		const steep = Math.max(deep, page.most * 0.8);
		let ledge = 0;
		run((time) => {
			const slid = clamp((time - 0.2) / 0.7) ** 2;
			const fall = time - 0.9;
			page.x = page.middle + (off - page.middle) * slid;
			page.depth = deep * (1 - slid);
			page.tilt = steep * clamp(time / 0.6);
			if (fall <= 0) return pose();
			ledge ||= page.ground;
			const since = fall - Math.sqrt(Math.max(0, floor - ledge) / 3750);
			if (since > 1.6) return clear();
			page.y = since < 0 ? ledge + 3750 * fall * fall : floor + Math.max(0, since - 0.5) * 110;
			if (since < 0) dent(0, Math.max(0, 36 - fall * 160));
			else dent(since < 1.15 ? 30 + Math.max(0, since - 0.5) * 60 : [12, -8][Math.floor(since * 20 - 22.9)] || 0, Math.max(0, since - 1.4) * 200);
			page.tilt = 0;
			pose(({ pull, middle }) => {
				const up = Math.floor(since * 20 - 4 - clamp(1 - middle / innerHeight) * 13);
				return [0, steep * pull * (since > 0 && since < 0.1 ? 1.12 : [1, 0.75, 0.75, 0.4, 0.4, 0.12][Math.max(0, up)] || 0)];
			});
		});
	}

	// With reduced motion there is one picture of each: hanging, up in the air, or down in its dent.
	function end(phase) {
		page.root.classList.add('tagged');
		if (phase === 'done') page.cosmoem.lastChild.textContent = '0.0 kg';
		if (still.matches) {
			Object.assign(page, { depth: phase === 'installing' ? page.most * 0.6 : 0, lift: phase === 'done' ? 34 : 0 });
			if (phase === 'failed') Object.assign(page, { x: edge(), y: innerHeight - 4 });
			if (phase === 'failed') dent(30);
			return pose();
		}
		// The swing needs the room above the panels, unless the page scrolls.
		const { scrollHeight, clientHeight } = box.closest('.content-scroll');
		page.root.classList.toggle('roomy', scrollHeight <= clientHeight);
		measure();
		pose();
		if (phase === 'done') floatOff();
		else slideOff();
	}

	window.updateAnimations['pre-release-heavy'] = ({ view, phase, percent }) => {
		const last = before;
		before = view === 'pre-release' ? phase : '';
		const over = before === 'done' || before === 'failed';
		if (!over && before !== last) clear();
		if (!over && !['idle', 'installing'].includes(before)) return;
		// Whoever comes back to a result has missed the show.
		if (over && last !== 'installing' && !still.matches) return;
		if (!page) build();
		measure();
		if (phase === 'idle') return pose();
		if (still.matches) return end(phase);
		if (phase !== 'failed') page.goal = page.most * (0.14 + 0.86 * (phase === 'done' ? 25 : Math.ceil(percent / 4)) / 25);
		if (!last) Object.assign(page, { depth: page.goal, lift: 0 });
		if (!page.landing) sink(page.lift && 0.7);
		if (!over) return;
		// It sinks one last time before the show starts.
		page.last = setTimeout(end, 450, phase);
	};
})();
