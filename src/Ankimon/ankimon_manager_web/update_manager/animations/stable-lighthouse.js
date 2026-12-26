// Stable: night falls over the page and the sidebar becomes a lighthouse. Bram the walrus cranks
// the light round by hand, and each time it finds Hester the goose, she has brought the crate with
// the new version as much nearer as the install has got. Then he turns the lamp down, they fall asleep, and the
// place stays behind the page: at night in dark mode, in the haze of the morning in light mode. No sprites.
(() => {
	'use strict';
	// Tones are colors of the page over each other: a name, then how much of it.
	const TONES = {
		k: 'water+black*.9', w: 'steel+white*.88', v: 'steel+white*.4', u: 'steel+ghost*.3',
		o: 'fire', O: 'fire+black*.35', r: 'fighting+white*.08', R: 'fighting+black*.28', D: 'fighting+black*.58',
		b: 'ground+white*.15', B: 'ground+dark*.35', n: 'ground+dark*.75', N: 'ground+dark*.8+black*.45', t: 'steel+ghost*.4+black*.4',
		h: 'grass+white*.4', g: 'grass+ice*.25+black*.12', G: 'grass+ice*.2+black*.4', d: 'grass+water*.3+black*.64',
		s: 'dark+fire*.35+white*.25', S: 'dark+fire*.32', z: 'dark+fire*.15+black*.35', c: 'ground+white*.5', C: 'ground+dark*.3+white*.15',
		e: 'steel+ground*.3+white*.6', f: 'steel+ground*.35+white*.1', i: 'steel+ground*.35+black*.28', p: 'steel+white*.5', P: 'steel', q: 'steel+black*.3', Q: 'steel+black*.55', y: 'electric+white*.7', Y: 'electric+white*.35',
		beam: 'electric+fire*.4', core: 'electric+fire*.2+white*.35',
	};
	// The gem of each section in three tones
	const GEMS = {
		stable: ['grass+white*.4', 'grass+ice*.25+black*.12', 'grass+ice*.2+black*.4'], experimental: ['electric+white*.6', 'electric+fire*.15', 'electric+fire*.35+black*.35'],
		'pre-release': ['fire+white*.55', 'fire+fighting*.5', 'fighting+black*.3'],
	};
	// The evening, from the last of the day up to the first of the night
	const EVENING = {
		dark: ['fairy+black*.8', 'fairy+fire*.3+black*.52', 'fairy+psychic*.4+black*.6', 'fairy+ghost*.6+black*.62', 'ghost+water*.25+black*.62', 'ghost+water*.6+black*.7'],
		light: ['fire+white*.8', 'fire+fairy*.5+white*.5', 'fairy+white*.3', 'fairy+ghost*.5+white*.12', 'ghost+water*.3+black*.12', 'ghost+water*.6+black*.42'],
	};
	const GRAIN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
	const ART = Object.fromEntries(Object.entries({
		keeper: '....kkkkkkk/...khhgggGGk/..khhggggGGGk/..khgggggGGGGk/..kdddddddddddk/.khggggggGGGGGGkk/khgkkkkkkkkkkkkGGk/kkksssssssssssSkkk/..kssssssssssSSk/..ksskksssskkSSk/..ksskksssskkSSk/.kkscccckkccccSzk/.kccccckkkkcccccCk/kccCcCccccccCcCcCk/kcccccCkccCcccccCk/.kCCCwwkCCkwwCCCk/..kkkwvkkkkwvkkk/..kgGkvkgGkvkGdk/.khggGkggGGkGGddk/.khggggggwGGGGddk/.khggggggGGGGGddk/.kGggggggwGGGGddk/..kGGGGGGGGGGddk/..kzzzkkkkkkzzzk/..kkkkk....kkkkk',
		yawn: '..kssssssssssSSk/..kkksssssssskkk/..kskkssssskkSSk/.kkcccckkkkccccSk/.kccckkkkkkkkcccCk/kccckDDDDDDDDkccCk/kcCkDDRRRRRRDDkcCk/.kCkwwRRRRRRwwkCk/..kkwvDDDDDDwvkk', up: '......kk/.....kssk/....kksSk/...khgkk/..khgGk/.kGgGk/..kkk',
		mid: 'kkkkk.kk/hggggkssk/GGGGGksSk/kkkkk.kk', down: '.kkk/khgGk/.khgGk/..kGGdkk/...kkkssk/.....ksSk/......kk', peer: 'kkkkkk/ssssSSk/kkkkgGk/....khGk/....khGk/....khGk/....kgGk/...khgGk/...kgGk/...kkk',
		near: '.....kkkkk/...kkwwwwwkk/..kwwwwwwwwvk/kkkwwwkwwwwvk/koowwwkwwwwvvk/kooowwwwwwwvvk/kOOOkwwwwwvvk/.kkkkkwwwvvk/.....krrrrrRk/.....kRrrrRRDk/......kRRRRDkrkk/.....kwwwwvkkRrrk/.....kwwwwvvkkRDk/....kwwwwwvvk.kk/....kwwwwwwvvk/...kwwwwwwwwvvkkkkkkkkkkkkkkkkk.....kk/..kwwwwwwwwwwvvvvvvvvvvvvvvvvvvkkkkkvk/..kwwwwwwwwwwwwwvvvvvvvvvvvvvvvvvvvvk/.kwwwwwwwwwwkkkwwwwwwvvvvvvvvvvvvvuk/.kwwwwwwwwwkvvvkwwwwwwwwwwvvvvvvvukk/.kwwwwwwwwwkvvvvkkwwwwwwwwwwwvvvukvk/.kvwwwwwwwwkuvvvvvkkkkwwwwwkkvuuuuk/.kvwwwwwwwwwkuvvvvvvvvkkkkkvvuuutk/..kvvwwwwwwwwkkuuuuvvvvvvuuuuuttk/..kuvvvwwwwwwwwkkkkuuuuuuuuutttk',
		asleep: '.........kkkkkkk/.......kkwwwwwwwkk/......kwwwwwwwwwwwk/.....kwwwwwwwwwwwwvk/....kkwwwwwwkkkkwwvvk/...krkwwwwwwwwwwwwvkkkk/..kkrrkwwwwwwwwwwvvkoook/..kwRrrkwwwwwwwwvvkOOOkkk/..kwwRrrkkwwwwvvkkkkkwwvkk/.kwwwwRRrrkkkkkkwwwwwwwwvvkkkkk.....kk/.kwwwwwwRRvvvvvvvvvvwwwwwwvvvvvkkkkkvk/.kwwwwwwwwwwwwwwvvvvvvvvvvvvvvvvvvvvk/kwwwwwwwwwwwkkkwwwwwwvvvvvvvvvvvvvuk/kwwwwwwwwwwkvvvkwwwwwwwwwwvvvvvvvukk/kwwwwwwwwwwkvvvvkkwwwwwwwwwwwvvvukvk/kvwwwwwwwwwkuvvvvvkkkkwwwwwkkvuuuuk/.kvwwwwwwwwwkuvvvvvvvvkkkkkvvuuutk/..kvvwwwwwwwwkkuuuuvvvvvvuuuuuttk/..kuvvvwwwwwwwwkkkkuuuuuuuuutttk',
		honk: '.....kkkkk/...kkwwwwwkk/kkkwwwwwwwwvk/koowwwkwwwwvk/kkoowwkwwwwvvk/.kkkRwwwwwwvvk/kooookwwwwvvk/.kkkkkwwwvvk',
		middle: '...kkkk/..kwwwvk/kokwkwvk/koOwwwvk.kkkkkkkkk/.kkwwvk..kbbbbbbBk/..krrRk..kBnnnnnnk/..kRRDkrkkbwwwwwBk/..kwwvk.kkBwwwwwnk/..kwwvvkkkBnnnnnnk...k/.kwwwwvvvkkkkkkkkkkkvk/kwwwwwwwwvvvvvvvvvvvk/kwwwwwkkkwwwwwvvvvvuk/kwwwwkvvvkkwwwwwvvuk/kvwwwwkuvvvkkkkkuuuk/.kvvwwwkkuuuvvvuuuk',
		far: '.kkkk/kwkwvk/oowwvkkkkkkk/.kkwvkkbbbBk/..krRkkwwwnk/.kwwvkkBBnnk.k/kwwwwvvkkkkkkvk/kwwwwvvvvvvvuk/kvwwwwwvvvuuk', gull: '..kkkk/.kwwwwk/.kwwkwkkk/.kwwwwooOk/.kwwwvkkk/kwwwwwvk/kuuuuwwvk/kPuuuuuvk/.kPPuuuukk/..kkktttttk/...kkkkkkk/....oo',
		duck: '...kkkk/..kwwwwk/.kwwwwkkkkk/kuuuuwwoooOk/kPPuuuuvkkk/.kkkttttk/....oo', wing: '.kk/kuPkk/.kuuPk.kkkk/..kuuPkwwwwk/...kuuwwwkwkk/...kwwwwwwooOk/..kwwwwwvvkkk/.kvvvvvvkk/kvkkkkkk/kk',
		flap: '.......kkkk/......kwwwwk/...kkkwwwkwkk/..kwwwwwwwooOk/.kuuuwwwvvkkk/kvkuuPvvkk/kkkuuPkk/..kuPk/..kPk/...k',
		lens: '...kkkkk/..kYyyyYk/.kYyyyyyYk/.kkkkkkkkk/kYyywwwyyYk/kkkkkkkkkkk/kYywwwwwyYk/kYywwwwwyYk/kYywwwwwyYk/kkkkkkkkkkk/kYyywwwyyYk/.kkkkkkkkk/.kYyyyyyYk/..kkkkkkk/....QPq/....QPq/...QPPqq/..kkkkkkk',
		rock: '......kkkkk/....kkpPPqqk/...kpPPPqqqQkk/..kpPpPqqqQQPqk/..kPPPPqqqqQQqqk/.kpPPPqqqqQQQqQQk/.kPPPqqqqqQQQQQQQk/kPPPqqqqQQQQQQQQQk/kPqqqqqQQQQQQQQQkk', stone: '...kkkk/..kpPqqk/.kpPPqqQkk/.kPPqqqQPqk/kPPqqqQQQqQk/kPqqqQQQQQQk',
		roof: '...................k/...................k/..................kkk/.................krRDk/.................kRRDk/...............kkkkkkkkk/............kkkrrrrRRRDDkkk/.........kkkrrrrrRRRRRRDDDDkkk/.......kkrrrrrrrrRRRRRRRDDDDDDkk/.....kkrrrrrrrrrrRRRRRRRRDDDDDDDkk/....kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk/....kpppPPPPPPPPPPPPPPPPPPqqqqqqqQk/....kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk',
		gem: '.jjjjjxx/jjxxxxxXx/jxxxxxXXx/.jxxxXXx/..jxXXx/...jXx/....x', sign: '.jjxxx./jjxxxxX/.jxxxX./..xxX../...X...',
		bald: '.......k/......k.k/.....kkkkkkk/...kkccssssSkk/..kccssssssssSSk/..kcsssssssssSSk/..kssssssssssSSk', reach: '.kkkkkk/kssssSSk/kSkSkgGk/.kkkkhGk/....khGk/....khGk/....khGk/....khGk/....khGk/....khGk/....khGk/....khGk/....kgGk/...khgGk/...kgGk/...kkk',
		spread: '..............kk/...........kkkwwk/.........kkwwwwwk/.......kkwwwwwwvk.kk/......kwwwwwwwvkkkwwk/.....kwwwwwwwvwwwwwwk/....kwwwwwwwvwwwwwvk/....kwwwwwwvwwwwvvkkk/...kwwwwwwwwwwvvwwwwwk/...kwwwwwwwwwvwwwwwvk/...kwwwwwwwwwwwwvvkk/..kwwwwwwwwwwwvvkk/..kvwwwwwwwwwvvk/..kuvvwwwwwwvvk/..kuuvvvvvvvvk',
		tall: '.....kkkkk/...kkwwwwwkk/..kwwwwwwwwvk/.kwwwwkkwwwvk/koowwkwwkwwvvk/kooowwwwwwwvvk/kOOOkwwwwwvvk/.kkkkkwwwvvk', puff: '..eee/.eeeeff/eeeffeff/eefefffi/effffiii/.fiffii/..ii', puffs: '.ee/eeff/eefff/effii/.fii', pufft: '.e/eff/.i',
	}).map(([name, map]) => [name, map.split('/')]));
	const FONT = Object.assign('75557 26227 71747 71717 55711 74717 74757 71122 75757 75717'.split(' '), { E: '74647' });
	const BOXES = '.side-frame, #update-dialogue, #github-link, .px-nav[aria-current="true"]';
	const PLACES = '.nav-trigger, .px-nav, .top-bar, .section-tabs, .pair-arrow, .group > *';
	const LOAD = 15;  // Where the crate stands on her back
	const root = document.documentElement;
	const version = document.getElementById('installed-version');
	const css = getComputedStyle(root);
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const within = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
	const steps = (t, long, many) => Math.floor(within(t / long) * many) / many;
	const mix = (from, to, share) => from + (to - from) * within(share);
	const curve = (from, by, to, share) => (1 - share) ** 2 * from + 2 * share * (1 - share) * by + share ** 2 * to;
	const find = (selector) => [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length);
	const pen = (canvas = document.createElement('canvas')) => canvas.getContext('2d', { willReadFrequently: true });
	const dot = pen();
	let [home, back, front, number, timer, state, page, drawn] = [];  // page: what was measured. drawn: the key of what is prepared
	let [light, spare, edges, boxes, tower, bright, night, morning] = [];
	let [scene, colors, pictures] = [{}, {}, {}];

	function tone(name) {
		return colors[name] ||= (() => {
			(TONES[name] || name).split('+').map((part) => part.split('*')).forEach(([color, share = 1]) => {
				dot.globalAlpha = share; dot.fillStyle = css.getPropertyValue(`--type-${color}`) || css.getPropertyValue(`--${color}`) || color; dot.fillRect(0, 0, 1, 1);
			});
			return `#${[...dot.getImageData(0, 0, 1, 1).data].slice(0, 3).map((part) => part.toString(16).padStart(2, '0')).join('')}`;
		})();
	}
	function box(on, color, x, y, w = 1, h = 1) { on.fillStyle = tone(color); on.fillRect(...[x, y, w, h].map(Math.round)); }
	// A color thinned out on a grid of 4 by 4 pixels, so that two tones meet without a line
	function thin(on, color, share, x, y, w = page.wide, h = 1) {
		const level = Math.round(within(share) * 16);
		on.fillStyle = pictures[`${color} ${level}`] ||= (() => {
			const tile = pen();
			Object.assign(tile.canvas, { width: 4, height: 4 }); GRAIN.forEach((step, at) => step < level && box(tile, color, at % 4, at >> 2));
			return on.createPattern(tile.canvas, 'repeat');
		})();
		on.fillRect(...[x, y, w, h].map(Math.round));
	}
	const boxed = (on, x, y, list) => list.forEach(([color, left, top, w, h]) => box(on, color, x + left, y + top, w, h));
	// Canvas would soften slanted edges, so shapes are filled one row of pixels at a time.
	function shape(on, color, points) {
		const rows = points.map((point) => point[1]);
		for (let y = Math.max(0, Math.floor(Math.min(...rows))); y < Math.min(page.high, Math.max(...rows)); y++) {
			const cuts = points.flatMap(([x1, y1], at) => {
				const [x2, y2] = points[(at + 1) % points.length];
				return (y1 <= y + 0.5) === (y2 <= y + 0.5) ? [] : [x1 + (y + 0.5 - y1) / (y2 - y1) * (x2 - x1)];
			});
			if (cuts.length) box(on, color, Math.min(...cuts), y, Math.max(1, Math.max(...cuts) - Math.min(...cuts)));
		}
	}
	function picture(name, tones = {}) {
		return pictures[name + (tones.y || '')] ||= (() => {
			const on = pen();
			Object.assign(on.canvas, { width: Math.max(...ART[name].map((row) => row.length)), height: ART[name].length });
			ART[name].forEach((row, y) => [...row].forEach((letter, x) => letter !== '.' && box(on, tones[letter] || letter, x, y)));
			return on.canvas;
		})();
	}
	function put(on, name, x, y, flip, tones) {
		const image = picture(name, tones);
		on.save(); on.translate(Math.round(x) + (flip ? image.width : 0), Math.round(y)); on.scale(flip ? -1 : 1, 1); on.drawImage(image, 0, 0); on.restore();
	}
	function erase(on, paint) { on.globalCompositeOperation = 'destination-out'; paint(); on.globalCompositeOperation = 'source-over'; }
	function faint(on, share, paint) { on.globalAlpha = share; paint(); on.globalAlpha = 1; }
	function layer(on = pen()) {
		const { wide, high, unit } = page;
		if (on.canvas.width === wide && on.canvas.height === high) on.clearRect(0, 0, wide, high);
		else { Object.assign(on.canvas, { width: wide, height: high }); Object.assign(on.canvas.style, { width: `${wide * unit}px`, height: `${high * unit}px` }); }
		return on;
	}

	function area({ left, top, right, bottom }, element) {
		const [x, y] = [left, top].map((edge) => Math.round(edge / page.unit));
		return { element, x, y, w: Math.round(right / page.unit) - x, h: Math.round(bottom / page.unit) - y };
	}
	function measure() {
		const unit = innerWidth > 760 ? 3 : 2, [wide, high, folded] = [Math.ceil(innerWidth / unit), Math.ceil(innerHeight / unit), unit === 2];
		page = { unit, wide, high, folded };
		const every = (selector) => find(selector).map((element) => area(element.getBoundingClientRect(), element));
		const [[talk], [bar], [list]] = ['#update-dialogue', '.sidebar', '#recent-changes'].map(every), mine = every('.side:not(.offer)')[0];
		// A folded window has no sidebar, so a shorter tower stands under the dialogue box.
		const above = folded ? talk : every('.px-nav').pop(), top = above.y + above.h + (folded ? 1 : 6), middle = folded ? 22 : Math.round(bar.w / 2);
		const [group] = every('.group'), rows = group ? group.y + group.h : 0, sea = folded ? high - 19 : Math.round(within(rows + 8, high - 56, high - 36));
		const floor = top + 41, pier = folded ? middle + 50 : Math.min(middle + 50, bar.w + 14);
		Object.assign(page, {
			pier, bar, mine, middle, top, floor, sea, deep: high - sea, lamp: { x: middle + 10, y: floor - 11 }, rail: { x: middle + 21, y: floor - 8 },
			rocks: { x: Math.round(mix(pier + 40, wide * 0.9, 0.3)), y: sea + Math.round((high - sea) * (folded ? 0.42 : 0.27)) },
			window: folded ? { x: 1, y: high - 21 } : { x: middle - 1, y: floor + 25 }, boxes: every(BOXES), places: every(PLACES), group, band: high / 14,
			// The words that stand where the sea or the tower is
			words: folded ? [0, top - 1, wide, high] : list && [list.x - 6, list.y - 6, list.w + 12, high],
			// Behind words only the faintest part of the light stays, or they could not be read.
			quiet: [[-9, -9, wide + 18, mine.y + 9], [-9, -9, bar.w * 0.6 + 9, top + 9], ...(group && !folded ? [[group.x - 4, group.y - 4, wide, group.h + 8]] : [])],
		});
		page.key = JSON.stringify([wide, high, sea, root.dataset.theme, ...page.boxes.map(({ x, y, w, h }) => [x, y, w, h])]);
	}

	// What only changes with the window: the panels that stand in the light, the night and the tower.
	function prepare() {
		if (drawn === page.key) return;
		drawn = page.key; [colors, pictures] = [{}, {}]; [boxes, edges, tower, bright, night] = [boxes, edges, tower, bright, night].map((on) => layer(on));
		page.boxes.forEach(({ x, y, w, h }) => { boxed(boxes, x, y, [['black', 1, 0, w - 2, h], ['black', 0, 1, w, h - 2]]); box(edges, 'y', x, y + 2, 1, h - 4); });
		const { wide, high, sea, deep: depth } = page;
		const shades = (from, to, list, soft) => list.forEach(([at, shade], row) => {
			for (let y = Math.round(mix(from, to, at)); y < to; y++) thin(night, deep(shade), row ? (y - mix(from, to, at)) / soft : 1, 0, y);
		});
		shades(0, sea, [[0, 0.89], [0.2, 0.865], [0.42, 0.84], [0.64, 0.815], [0.84, 0.79]], 14);
		shades(sea, high, [[0, 0.7], [0.18, 0.76], [0.42, 0.81], [0.7, 0.86]], 1); build(bright); tower.drawImage(bright.canvas, 0, 0);
		tower.globalCompositeOperation = 'source-atop'; faint(tower, 0.4, () => box(tower, 'k', 0, 0, wide, high)); tower.globalCompositeOperation = 'source-over';
	}

	// The tower tapers and is lit from the left, like everything else.
	function build(on) {
		const { middle, floor, sea, pier } = page;
		for (let y = floor + 6; y < sea + 9; y++) {
			const foot = y > sea - 5, half = foot ? 21 : Math.round(mix(12, 17, (y - floor) / (sea - floor))), red = !foot && Math.floor((y - floor - 6) / 14) % 2;
			for (let x = -half; x <= half; x++) {
				const side = [0.16, 0.5, 0.8, 2].findIndex((edge) => (x + half) / (2 * half) < edge), joint = (y - floor) % 4 === 3 && (x + (y - floor) % 8 * 2 + 64) % 9 < 6;
				box(on, Math.abs(x) === half || y === sea - 4 ? 'k' : (red ? 'rrRD' : joint ? 'PqQt' : 'pPqQ')[side], middle + x, y);
			}
		}
		for (let y = floor + 25; y < sea - 10; y += 28) boxed(on, middle, y, [['k', -2, -1, 5, 6], ['Q', -1, 0, 3, 4]]);
		for (let x = middle + 26; x < pier; x += 11) boxed(on, x, sea, [['k', -1, 0, 5, 18], ['n', 0, 0, 2, 17], ['N', 2, 0, 1, 17]]);
		const long = pier - middle - 21;
		boxed(on, middle + 21, sea, [['k', 0, -4, long + 1, 6], ['b', 0, -3, long, 1], ['B', 0, -2, long, 1], ['n', 0, -1, long, 2]]);
		for (let x = middle + 25; x < pier - 2; x += 7) box(on, 'N', x, sea - 3, 1, 3);
		for (let x = -23; x < 23; x += 7) box(on, 'v', middle + x, sea + 8 + (x & 1), 5, 1);
	}

	const day = () => root.dataset.theme === 'light';
	const deep = (shade) => scene.pale ? `water+ice*.4+white*${(0.3 + shade * 0.6).toFixed(2)}` : `water+black*${(shade - (day() ? 0.14 : 0)).toFixed(2)}`;
	// 0 is day, 7 is night, and between them are the tones of the evening. Dusk comes down from the
	// title and dawn climbs up from the water, so the day is always below `edge`.
	const hour = (y) => within((scene.edge - y) / page.band, 0, 7);
	const line = (at) => Math.round(within(scene.edge - at * page.band, 0, page.high));  // The height where that hour is
	const next = (y) => within(1 - (Math.ceil(hour(y)) - hour(y)) * page.band / 7);  // How much of the next tone is in it already
	function sky() {
		const tones = EVENING[day() ? 'light' : 'dark'];
		back.drawImage(night.canvas, 0, 0);
		for (let y = line(7); y < line(0); y++) {
			const step = Math.min(6, Math.floor(hour(y)));
			if (step > 5) thin(back, tones[5], 1 - next(y), 0, y);
			else { box(back, tones[Math.max(0, step - 1)], 0, y, page.wide); if (step) thin(back, tones[step], next(y), 0, y); }
		}
		faint(back, 0.25, () => box(back, day() ? 'water' : 'water+black*.6', 0, Math.max(page.sea, line(7)), page.wide, page.high));
	}
	// Where it is day the night is gone, and with it all that stood in it.
	function wake(t) {
		const { bar, high } = page;
		erase(back, () => { for (let y = line(1); y < high; y++) thin(back, 'black', 1 - (hour(y) && next(y)), 0, y); });
		back.globalCompositeOperation = 'destination-over'; if (scene.stays && day()) back.drawImage(haze(t), 0, 0); box(back, 'bg-side', 0, 0, bar.w, bar.h); back.globalCompositeOperation = 'source-over';
	}
	const hush = (color, share) => [0, 2, 4].forEach((inside) => { const [x, y, w, h] = page.words; faint(back, 0.38 * share, () => box(back, color, x + inside, y + inside, w - 2 * inside, h)); });  // Behind words
	// The same place in the light of the morning, far away and pale
	function haze(t) {
		const [evening, { lit }] = [back, scene];
		back = morning = layer(morning); Object.assign(scene, { pale: true, lit: false });
		water(back, t); if (scene.fog) fog(back, t, 0.4); lighthouse(); spare.clearRect(0, 0, page.wide, page.high); boat(t); back.drawImage(spare.canvas, 0, 0);
		back.globalCompositeOperation = 'source-atop'; faint(back, 0.5, () => box(back, 'bg-dark', 0, 0, page.wide, page.high)); back.globalCompositeOperation = 'source-over';
		if (page.words) erase(back, () => hush('black', 1));
		back = evening; Object.assign(scene, { pale: false, lit });
		return morning.canvas;
	}
	const SWELL = '000011112222211110000001122222221100000111110000';
	function water(on, t, lit) {
		[[0, 0.7, 0.3, 3], [9, 0.76, 0.42, -4], [21, 0.81, 0.52, 6], [35, 0.86, 0.6, -8]].forEach(([down, shade, crest, speed], row) => {
			const tile = pictures[`wave ${row}${lit ? ' lit' : scene.pale ? ' pale' : ''}`] ||= (() => {
				const on = pen();
				Object.assign(on.canvas, { width: 48, height: 7 });
				[...SWELL].forEach((lift, x) => {
					if (!lit) box(on, deep(shade), x, 2 - lift, 1, 1 + +lift);
					if (+lift) box(on, lit ? lift > 1 ? 'w' : 'y' : deep(crest), x, 2 - lift);
					if ((x + row * 7) % 24 < 5 + row) box(on, lit ? 'Y' : deep((shade + crest) / 2), x, 6);
				});
				return on.canvas;
			})();
			for (let x = Math.floor(t * speed + row * 17) % 48 - 48; x < page.wide; x += 48) on.drawImage(tile, x, page.sea + Math.round(down * page.deep / 50));
		});
	}

	function fan(on, color, half) {
		const { lamp: { x, y }, wide, high } = page;
		shape(on, color, [[x, y], ...[-half, 0, half].map((turn) => [x + (wide + high) * Math.cos(scene.angle + turn), y + (wide + high) * Math.sin(scene.angle + turn)])]);
	}
	// Each shadow points away from the light, so it swings round behind its thing as the light passes.
	function shadows(length, share) {
		spare.clearRect(0, 0, page.wide, page.high); spare.drawImage(boxes.canvas, 0, 0);
		for (let done = 1; done < length; done *= 2) {
			const step = Math.min(done, length - done);
			spare.drawImage(spare.canvas, Math.round(step * Math.cos(scene.angle)), Math.round(step * Math.sin(scene.angle)));
		}
		erase(spare, () => thin(spare, 'black', 1 - share, 0, 0, page.wide, page.high)); erase(light, () => light.drawImage(spare.canvas, 0, 0));
	}
	function masked(on, paint) {  // Only what the light touches
		spare.clearRect(0, 0, page.wide, page.high); paint(); spare.globalCompositeOperation = 'destination-in'; spare.drawImage(light.canvas, 0, 0);
		spare.globalCompositeOperation = 'source-over'; on.drawImage(spare.canvas, 0, 0);
	}
	function shine() {
		[light, spare] = [layer(light), layer(spare)];
		if (!scene.beam) return;
		fan(spare, 'beam', scene.spread); fan(spare, 'core', scene.spread * 0.45);
		erase(spare, () => page.quiet.forEach(([x, y, w, h]) => { for (let at = 0; at < 3; at++) thin(spare, 'black', (at + 1) / 3, x + at, y + at, w - 2 * at, h - 2 * at); }));
		faint(light, 0.35, () => fan(light, 'beam', scene.spread * 2)); light.drawImage(spare.canvas, 0, 0);
		if (scene.low) erase(light, () => faint(light, scene.low, () => box(light, 'black', 0, 0, page.wide, page.high)));
		masked(front, () => spare.drawImage(edges.canvas, 0, 0));  // The near edge of each panel
		[[22, 1], [26, 0.6], [30, 0.3]].forEach(([length, share]) => shadows(length * scene.long, share)); back.globalCompositeOperation = 'lighter';
		faint(back, (0.4 + 0.08 * scene.fog) * within(1 - scene.dawn * 4), () => back.drawImage(light.canvas, 0, 0)); back.globalCompositeOperation = 'source-over';
		// Second look: the light falls through the gem on the tab and lands on the edge of the window.
		const [gem] = find(`[data-release-view="${state.section || 'stable'}"] img`).map((image) => area(image.getBoundingClientRect()));
		const way = gem && Math.atan2(gem.y + gem.h / 2 - page.lamp.y, gem.x + gem.w / 2 - page.lamp.x);
		if (gem && Math.cos(scene.angle - way) > Math.cos(scene.spread)) put(back, 'gem', page.lamp.x - page.lamp.y / Math.tan(way) - 4, 1);
	}

	// Where she is, how big she looks from there, and round the rocks.
	function place(percent) {
		const share = within((percent - 6) / 88), { wide, sea, pier, deep: depth } = page, x = mix(wide * 0.9, pier + 3, share);
		const rock = 1 - within(Math.abs(x - page.rocks.x) / (wide * 0.12));
		return { name: share < 0.26 ? 'far' : share < 0.7 ? 'middle' : 'near', x: Math.round(x), y: Math.round(sea + mix(depth * 0.2, depth * 0.72, share) + rock * depth * 0.2) };
	}
	const label = () => [...scene.label].filter((letter) => /[\d.E-]/.test(letter));
	const size = () => (scene.label ? 5 : 21) + label().reduce((sum, letter) => sum + (letter === '.' ? 2 : 4), 0);
	// The print on a board. A board that lies down shows fewer rows of it.
	function print(on, x, y, rows = [0, 1, 2, 3, 4]) {
		box(on, 'c', x - 1, y - 1, size() - 4, rows.length + 2);
		// A pre-release has no number, so its crate has the gem on it.
		if (!scene.label) rows.forEach((line, at) => [...ART.sign[line]].forEach((color, dot) => color !== '.' && box(on, color, x + 4 + dot, y + at)));
		label().reduce((left, letter) => {
			rows.forEach((line, at) => [4, 2, 1].forEach((bit, dot) => ({ '.': line > 3 && !dot, '-': line === 2 }[letter] ?? FONT[letter][line] & bit) && box(on, 'N', left + dot, y + at)));
			return left + (letter === '.' ? 2 : 4);
		}, x);
	}
	const board = (on, x, y, w, h) => boxed(on, x, y, [['k', 0, 0, w, h], ['B', 1, 1, w - 2, h - 2], ['b', 1, 1, w - 2, 1], ['b', 1, 1, 1, h - 2], ['n', 1, h - 2, w - 2, 1], ['n', w - 2, 1, 1, h - 2]]);
	function crate(on, x, y, flat) {
		const w = size();
		if (flat) { board(on, x - 2, y + 5, w + 4, 9); return print(on, x + 3, y + 8, [0, 1, 3, 4]); }
		board(on, x, y, w, 14); boxed(on, x, y, [['n', 1, 3, w - 2, 1], ['b', 1, 4, w - 2, 1], ['n', 1, 11, w - 2, 1], ['B', 1, 12, w - 2, 1]]);
		print(on, x + 3, y + 5);
	}
	function hester(t) {
		const { name, x, y: base, flip, loaded = true, honk, tall = 0, wing, wag = 0, eye } = scene.goose, image = picture(name), { width: long, height } = image;
		const y = base - height + (Math.floor(t * 1.6) % 2 && name !== 'far' ? 1 : 0);
		if (name === 'near' && loaded) crate(spare, flip ? x + long - LOAD - size() : x + LOAD, y + 2);
		if (wing) put(spare, 'spread', x + 13, y + 8 - wing);
		if (tall || wag) {
			// Her neck gets longer between the scarf and the wing, and her tail goes its own way.
			const part = (left, top, w, h, down) => spare.drawImage(image, left, top, w, h, x + left, y + top + down, w, h);
			part(0, 14, 29, 11, 0); part(29, 14, 10, 11, wag);
			for (let up = 1; up <= tall; up++) part(0, 14, 14, 1, -up);
			part(0, 8, 18, 6, -tall); put(spare, 'tall', x, y - tall);
		} else put(spare, name, x, y, flip);
		if (honk) put(spare, 'honk', x, y);
		if (eye) boxed(spare, x + 12, y + 3, [['w', 0, 0, 4, 2], ['k', 1, 0, 2, 2], ['w', 1, 0]]);
		// Her wake, over the line where she meets the water.
		const beat = Math.floor(t * 4) % 3;
		[['w', -1 - beat, 0.3], ['w', long * 0.36, 0.2], ['w', long * 0.64 + beat, 0.4], ['u', 3 - beat, 0.24], ['u', long * 0.42 + beat, 0.36]]
			.forEach(([color, left, part]) => (color === 'w' || name !== 'far') && box(spare, color, x + left, base + (color === 'w' ? -1 : 1), long * part, 1));
	}
	// The light lies on the water around her.
	function pool(t) {
		const { name, x, y } = scene.goose, long = picture(name).width;
		[[-2, 0.8, 0.4], [-1, 1.15, 0.6], [0, 1.4, 0.8], [1, 1.5, 0.9], [2, 1.4, 0.8], [3, 1.1, 0.6], [4, 0.7, 0.4]].slice(...(name === 'near' ? [] : [1, 6]))
			.forEach(([down, part, share]) => thin(spare, down & 1 ? 'y' : 'Y', share, x + long * (1 - part) / 2 + Math.round(Math.sin(t * 3 + down)), y + down, long * part));
	}
	// She and the rocks, on a sheet of their own
	function boat(t) {
		const { x, y } = page.rocks;
		if (scene.rocks) { [['stone', 14, 7], ['rock', -6, 9]].forEach(([name, left, up]) => put(spare, name, x + left, y - up)); box(spare, 'v', x - 8, y - 1, 36, 1); }
		hester(t);
	}
	function fog(on, t, share) {
		const { wide, sea, high } = page, away = (1 - scene.fog) * wide * 1.2;
		faint(on, share, () => [[0.05, -26, 0.42, 5], [0.55, -14, 0.5, -4], [0.2, 4, 0.36, 7], [0.68, 16, 0.44, -6]].forEach(([left, down, part, speed], at) => {
			const w = Math.round(wide * part), x = Math.round((left * wide + t * speed + wide * 9) % (wide + w)) - w + (at % 2 ? away : -away);
			[[16, w - 40, 2, 0.5], [12, w - 30, 2, 1], [5, w - 14, 3, 1], [0, w, 3, 1], [9, w - 22, 2, 1], [14, w - 30, 2, 0.5]].reduce((y, [inside, long, tall, share]) => { thin(on, 'P', share, x + inside, y, long, tall); return y + tall; }, Math.min(sea + down, high - 14));
		}));
	}

	function bram() {
		const { pose, rise = 1, lean = 0, cap, slip = 0 } = scene.keeper, { middle, floor, top } = page, figure = pen();
		Object.assign(figure.canvas, { width: 34, height: 31 }); put(figure, 'keeper', 4, 6);
		if (pose === 'yawn') put(figure, pose, 4, 14);
		// The cap comes off with the ends of its brim.
		const bare = () => { [[4, 6, 18, 7], [4, 13, 2, 1], [20, 13, 2, 1]].forEach((part) => figure.clearRect(...part)); put(figure, 'bald', 4, 6); };
		const wear = (x, y) => [[0, 0, 18, 7], [0, 7, 2, 1], [16, 7, 2, 1]].forEach(([left, top, w, h]) => figure.drawImage(picture('keeper'), left, top, w, h, x + left, y + top, w, h));
		if (pose === 'nap') {  // His eyes are shut, and then the cap slides over them, with his whole head in it.
			bare(); [8, 14].forEach((x) => { box(figure, 's', x, 15, 4, 2); box(figure, 'k', x, 16, 4); });
			figure.clearRect(4, 6, 18, 5 + slip); wear(4, 6 + slip);
		} else if (cap) {
			bare(); put(figure, 'reach', 18, 9 - cap); wear(5, 6 - cap);
		} else put(figure, ...{ peer: ['peer', 14, 13], back: ['up', 16, 18], yawn: ['peer', 16, 17], dim: [Math.round(scene.low * 6) % 2 ? 'mid' : 'down', 16, 23] }[pose]
			|| [['up', 17, 18], ['mid', 17, 23], ['down', 17, 24], ['mid', 16, 24]][Math.floor(scene.angle * 3 + 60) % 4]);
		back.save(); back.beginPath(); back.rect(middle - 17, top + 6, 36, floor - top - 6); back.clip();
		// He bends from the feet, so a row moves more the higher it is.
		for (let row = 0; row < 31; row++) back.drawImage(figure.canvas, 0, row, 34, 1, middle - 20 + Math.round(lean * (30 - row) / 24), floor - 31 + Math.round((1 - rise) * 26) + row, 34, 1);
		back.restore();
	}
	const pane = (on, { x, y }) => boxed(on, x, y, [['k', -1, -1, 5, 6], ['Y', 0, 0, 3, 4], ['y', 0, 0, 2, 2], ['n', 0, 2, 3, 1]]);
	function lighthouse() {
		const { middle, floor, top, sea, pier, lamp, rail, folded } = page, { lit, lamps, low = 0, pale } = scene, at = (list) => boxed(back, middle, 0, list);
		back.drawImage(tower.canvas, 0, 0);
		const from = pale ? 0 : line(6), left = page.high - from;
		if (left) back.drawImage(bright.canvas, 0, from, page.wide, left, 0, from, page.wide, left);
		// The lamp room, from the back wall to the railing in front.
		at([[lit ? `electric+black*${0.5 + 0.22 * low}+fire*.12` : deep(0.7), -16, top + 13, 33, floor - top - 13]]);
		if (lit) at([[`electric+black*${0.3 + 0.33 * low}+white*${0.1 - 0.1 * low}`, 1, top + 17, 16, 21], [`electric+black*${0.12 + 0.36 * low}+white*${0.2 - 0.2 * low}`, 3, top + 21, 14, 14]]);
		at([-6, 5].map((x) => [lit ? `electric+black*${0.68 + 0.17 * low}` : deep(0.8), x, top + 13, 1, 28]));
		put(back, 'lens', lamp.x - 5, floor - 18, false, lit && low < 0.5 ? undefined : lit && low < 1 ? { y: 'electric+black*.35', Y: 'electric+black*.5', w: 'electric+white*.4' } : { y: 'q', Y: 'q', w: 'P' });
		if (lit && low === 1) boxed(back, lamp.x, floor - 11, [['Y', -1, 0, 3, 3], ['y', 0, -1, 1, 3]]);  // Only a little flame
		bram();
		at([-18, 16].flatMap((x) => [['k', x, top + 12, 4, 30], ['P', x + 1, top + 12, 1, 30], ['q', x + 2, top + 12, 1, 30]])); put(back, 'roof', middle - 19, top);
		at([['k', -23, floor, 47, 5], ['P', -22, floor + 1, 45, 1], ['q', -22, floor + 2, 45, 2], ['k', -16, floor + 5, 33, 2], ['Q', -15, floor + 5, 31, 1]]);
		at([...[-22, -11, 0, 11, 22].map((x) => ['k', x, floor - 8, 1, 8]), ['q', -22, floor - 8, 45, 1], ['k', -22, floor - 7, 45, 1]]);
		// The gull keeps its head down while the light is thick enough to walk on.
		const ducks = scene.beam && scene.fog > 0.4 && Math.abs(scene.angle) < 0.6;
		if (!scene.flight) put(back, ducks ? 'duck' : 'gull', rail.x - 7, rail.y - (ducks ? 6 : 11));
		if (!folded && !pale) pane(back, page.window);  // The window that was lit before there was a tower
		for (let post = 0; post < 4; post++) {
			const x = 26 + post * Math.floor((pier - middle - 28) / 3);
			at([['k', x - 1, sea - 9, 3, 5], ['q', x, sea - 8, 1, 5], ['k', x - 2, sea - 13, 5, 6], [post < lamps ? 'Y' : 'Q', x - 1, sea - 12, 3, 4]]);
			if (post < lamps) at([['y', x - 1, sea - 12, 2, 3], ['ground+black*.2', x - 1, sea + 12 + post % 2 * 2, 3, 1]]);
		}
	}

	// The crate comes down on the installed version, with its floor right under the feet of the number.
	const landing = () => { const { x, y, h } = area(version.getBoundingClientRect()); return { w: size(), x: x - 3, y: Math.round(y + h / 2) + (page.folded ? 5 : 4) }; };
	const perch = () => {
		const x = page.mine.x + page.mine.w - 17;
		// Under a tab's name there is only room to sit.
		const low = scene.hush || find('.px-tab').some((tab) => area(tab.getBoundingClientRect()).x + area(tab.getBoundingClientRect()).w > x);
		return { name: low ? 'duck' : 'gull', x, y: page.mine.y - (low ? 6 : 11) };
	};
	// The lid jumps, the front with the print on it falls toward the reader, the sides fall open,
	// and there it is. All the boards end up under the number.
	function unpacked(step) {
		const { x, y, w } = landing();
		// A board from one edge to the other: outline, wood, and the shade along its lower side.
		const plank = (x1, y1, x2, y2, h = 3, lean = 0) => [['k', 0, 0, h], ['B', 1, 1, h - 1], ['b', 1, 1, h > 3 ? h - 2 : 2]]
			.forEach(([color, inside, top, low]) => shape(front, color, [[x1 + inside + lean * top, y1 + top], [x2 - inside + lean * top, y2 + top], [x2 - inside + lean * low, y2 + low], [x1 + inside + lean * low, y1 + low]]));
		if (step < 2) {
			crate(front, x, y - 14); boxed(front, x, y, [['k', 0, -14, w, step ? 14 : 4], ['Y', 1, -13, w - 2, step ? 12 : 3], ['y', 3, -12, w - 6, step ? 9 : 2]]);
			if (step) [1, w - 3].forEach((side) => box(front, 'B', x + side, y - 12, 2, 11));
			if (step) board(front, x - 1, y - 8, w + 2, 9);
			if (step) print(front, x + 3, y - 5, [0, 1, 3, 4]);
		} else if (step < 3) {
			plank(x - 5, y - 9, x + 1, y - 3, 6); plank(x + w - 1, y - 3, x + w + 5, y - 9, 6); board(front, x - 1, y - 1, w + 2, 6); print(front, x + 3, y + 1, [0, 3]);
		} else {
			// They lie on the floor now, so each is wider at the side of the reader.
			plank(x - 7, y - 1, x, y - 1, 6, -0.6); plank(x + w, y - 1, x + w + 7, y - 1, 6, 0.6);
			[['k', -1, 5, 0], ['c', 0, 4, 1]].forEach(([color, top, low, inside]) => shape(front, color, [[x + inside - top * 0.6, y + top], [x + w - inside + top * 0.6, y + top], [x + w - inside + low * 0.6, y + low], [x + inside - low * 0.6, y + low]]));
			print(front, x + 3, y + 1, [0, 3]); box(front, 'B', x - 1, y + 3, w + 2);
		}
		plank(...[[x - 1, y - 19, x + w + 1, y - 19, 4], [x + 4, y - 20, x + w + 3, y - 26, 4], [x + w + 1, y - 23, x + w + 12, y - 10, 7], [x + w + 10, y - 1, x + 2 * w + 7, y - 4, 4], [x + w + 10, y - 1, x + 2 * w + 8, y - 1, 6, 0.6]][step]);
	}
	const PUFFS = ['pufft', 'puff', 'puff', 'puffs', 'puffs', 'pufft'];
	// Dust rolls away from both ends of what came down.
	function dust(age, x, y, w) {
		[[0, 0, 0], [3, 2, 1], [8, 0, 2]].forEach(([out, up, late]) => [-1, 1].forEach((side) => {
			const at = Math.floor(age * 16) - late;
			if (!PUFFS[at]) return;
			const { width, height } = picture(PUFFS[at]);
			put(front, PUFFS[at], (side < 0 ? x : x + w) + side * (2 + out + at * 1.5) - width / 2, y - up - at / 2 - height, side < 0);
		}));
	}
	// The page changes its number as soon as the install is over. Ours stands in for it until
	// the crate is open: first the old one, then nothing, then the new one in the same place.
	function stand(text) {
		const { left, top, width } = version.getBoundingClientRect(), { fontSize, lineHeight } = getComputedStyle(version);
		version.style.visibility = 'hidden'; number.textContent = text;
		Object.assign(number.style, { left: `${left}px`, top: `${top}px`, width: `${width}px`, fontSize, lineHeight });
	}
	// What passes in front of the page: the rope, the crate, its dust and the gull.
	function foreground(t) {
		const { rope, flight } = scene, { rail } = page;
		if (rope) {
			const [dx, dy] = [(rope.x - rail.x) * rope.share, (rope.y - rail.y) * rope.share], steps = Math.max(Math.abs(dx), Math.abs(dy));
			for (let at = 0; at <= steps; at++) {
				const [x, y] = [rail.x + dx * at / steps, rail.y + dy * at / steps + (rope.slack ? Math.sin(at / steps * Math.PI) * 7 : 0)];
				box(front, 'k', x - 1, y, 3, 1); box(front, at % 4 < 2 ? 'b' : 'B', x, y);
			}
		}
		if (scene.crate) crate(front, scene.crate.x, Math.round(scene.crate.y), scene.crate.flat);
		if (scene.open >= 0) unpacked(scene.open);
		scene.dust?.forEach((age) => { const { x, y, w } = landing(); dust(age, x, y, w); });
		if (flight) {
			const to = perch();
			put(front, flight === 1 ? to.name : Math.floor(t * 8) % 2 ? 'wing' : 'flap', mix(rail.x - 7, to.x, flight ** 1.4), mix(rail.y - 12, to.y, flight) - 70 * flight * (1 - flight));
		}
	}

	function draw(t) {
		[back, front] = [layer(back), layer(front)]; prepare(); scene.edge = (page.high + 7 * page.band) * Math.min(scene.dusk, 1 - scene.dawn); sky();
		for (let at = 0; at < 24; at++) faint(back, (Math.floor(t * 1.5) + at) % 11 ? 0.35 : 0.8, () => box(back, 'v', (at * 97 + 31) % page.wide, (at * 53 + 7) % (page.sea - 6)));
		// The waves are dark at night, and shine as long as there is some evening left.
		const glow = line(5.5);
		[[0, glow, 1], [glow, page.high, 0.75]].forEach(([top, low, share], lit) => {
			back.save(); back.beginPath(); back.rect(0, top, page.wide, low - top); back.clip(); faint(back, share, () => water(back, t, lit)); back.restore();
		});
		if (scene.fog) fog(back, t, 0.1);
		shine();
		// The light picks out the waves first, and what floats on them.
		masked(back, () => { water(spare, t, true); pool(t); boat(t); if (scene.fog) fog(spare, t, 0.3); });
		// By the lamps on the pier she can be seen in the dark as well, and dawn finds her first.
		const { goose } = scene, found = scene.dawn ? within(Math.ceil((goose.y - line(6)) / page.band * 3) / 3) : 0;
		lighthouse();
		if (scene.thick) fog(back, t + 40, 0.5 * scene.thick);
		const asked = page.folded && !scene.veil && page.group?.element.matches(':hover, :focus-within');
		if (asked) box(back, deep(0.86), 0, page.top - 1, page.wide, page.high);  // The rows want their place back.
		wake(t);
		// Day takes her whole and not row by row, or it would cut off her head.
		const gone = scene.dawn ? within(Math.ceil((goose.y + 4 - line(0)) / picture(goose.name).height * 1.5) / 4) : 0;
		spare.clearRect(0, 0, page.wide, page.high);
		if (!asked) boat(t);
		faint(back, Math.max(found, scene.seen ?? 0.15 * scene.lamps) * (1 - gone), () => back.drawImage(spare.canvas, 0, 0));
		// Then everything out there goes dim, and most of all behind words.
		if (scene.veil && !day()) { faint(back, 0.4 * scene.veil, () => box(back, deep(0.84), 0, 0, page.wide, page.high)); if (page.words) hush(deep(0.86), within(scene.veil * 4)); }
		document.body.classList.toggle('light-low', scene.veil >= 0.25);  // The words are back
		foreground(t);
		page.places.forEach(({ element, y, h }) => element.classList.toggle('after-dark', hour(y + h / 2) > 3.5));
	}

	function bearing(x, y) {
		const [right, down] = [x - page.lamp.x, y - page.lamp.y];
		scene.spread = within((scene.goose.name === 'near' ? 25 : 17) / Math.hypot(right, down), 0.11, 0.22);  // Wide enough for all of her
		return Math.atan2(down, right);
	}
	function aim() { const { width, height } = picture(scene.goose.name); return bearing(scene.goose.x + width / 2, scene.goose.y - height / 2); }
	// The light slows down where it finds something, rests there for a moment, and goes on round.
	function turn(t, dt) {
		const { percent } = scene;
		if (Math.abs(scene.angle - scene.goal) > 0.42) {
			// It is dark out there, so she gets on.
			scene.goose = place(percent); scene.goal = aim(); scene.glide = 0;
		}
		if (scene.wait > 0) { scene.wait -= dt; scene.glide += dt * 2.5; if (scene.glide >= 1) { scene.glide -= 1; scene.goose.x -= 1; scene.angle = scene.goal = aim(); } return; }
		const left = scene.goal - scene.angle, next = scene.angle + dt * (left > 0 ? 0.9 + Math.min(2, left * 2.6) : Math.min(9, 1.6 - left * 7));
		const found = left > 0 && next >= scene.goal;
		scene.angle = found ? scene.goal : next > 5 ? next - 2 * Math.PI : next;
		if (found) scene.wait = within(t / Math.max(percent, 1) * 4, 0.55, 1.5);  // A long install has calmer rounds.
	}

	function keep(t, dt) {
		const percent = scene.percent = Math.max(scene.percent, state.percent || 0);
		scene.dusk = scene.again && !day() ? 1 : within(t / 0.95); scene.lit = t > 0.95 || (t > 0.8 && t < 0.87); scene.beam = t > 0.95; scene.rocks = percent > 48;
		scene.lamps = within(Math.floor((percent - 70) / 5), 0, 4); scene.fog += within((percent > 42 ? percent > 80 ? 0.5 : 1 : 0) - scene.fog, -dt, dt);
		if (scene.beam) turn(t, dt);
		scene.keeper = { pose: scene.wait > 0 ? 'peer' : 'crank', rise: Math.floor(within((t - 0.5) / 0.35) * 5) / 5 };
	}
	function arrive(t, dt) {
		const { top, middle, unit, mine } = page, spot = landing(), frame = (from) => Math.floor((t - from) / 0.05 + 0.01);
		// The rope pulls, and she feels it.
		const goose = scene.goose = { ...place(100), loaded: t < 0.4, honk: t > 0.55 && t < 0.95 };
		if (t > 0.3) goose.y += t < 0.4 ? 1 : t < 0.55 ? -2 : 0;
		const start = { x: goose.x + LOAD, y: goose.y - 23 }, peak = { x: middle + 34, y: top + 6 };
		scene.fog = Math.max(0, scene.fog - dt * 2); scene.keeper = { pose: 'crank' };
		scene.rope = t > 0.05 && t < 0.4 && { x: start.x + spot.w / 2, y: start.y, share: within((t - 0.05) / 0.18), slack: t < 0.28 };
		if (t > 0.4 && t < 0.78) {
			const up = within((t - 0.4) / 0.38) ** 1.7;
			scene.crate = { x: curve(start.x, middle + 26, peak.x, up), y: curve(start.y, start.y - 30, peak.y, up) };
			scene.rope = { x: scene.crate.x + spot.w / 2, y: scene.crate.y, share: 1 }; scene.keeper = { pose: 'back', lean: up > 0.2 ? -6 : -2 };
		} else if (t >= 0.78) {
			const over = within((t - 0.78) / 0.4), after = t - 1.18, hit = after > 0 && after < 0.09;
			scene.crate = { x: mix(peak.x, spot.x, over), y: mix(peak.y, spot.y - 14, over) - 130 * over * (1 - over), flat: hit };
			if (after > 0.09 && after < 0.24) scene.crate.y -= after < 0.18 ? 4 : 2;
			mine.element.style.translate = hit ? `0 ${unit}px` : ''; scene.dust = [after, t - 2.85];
			scene.keeper = t < 0.95 ? { pose: 'back', lean: -3 } : { pose: 'peer' };
		}
		if (t > 1.42) [scene.crate, scene.open] = [null, t > 2.85 ? -1 : [0, 0, 1, 1, 2, 2, 3][frame(1.42)] ?? 4];
		stand(t < 1.18 ? scene.old : t > 1.62 ? scene.label || 'Pre-release' : '');
		scene.goal = t < 0.45 || t > 1.62 ? aim() : t < 1.18 ? bearing(scene.crate.x + 9, scene.crate.y + 7) : scene.goal;
		scene.angle += (scene.goal - scene.angle) * (t < 0.4 || t > 1.6 ? 0.55 : 0.9);
		// The light comes back for her: it is her crate that he takes his cap off to.
		if (t > 1.75) {
			Object.assign(goose, { tall: [1, 3, 5, 6, 6, 6, 6, 6, 6, 5, 4, 2, 1][frame(1.75)] || 0, wing: [3, 6, 8, 8, 7, 8, 7, 8, 6, 4, 2][frame(1.75)] || 0, wag: t > 2.05 && t < 2.4 ? [1, -1][frame(2.05) % 2] : 0 });
			scene.keeper = t < 1.85 ? { pose: 'peer' } : t < 2.4 ? { cap: [2, 4, 5, 5, 5, 5, 5, 5, 5, 4, 2][frame(1.85)] || 2, rise: t > 1.9 && t < 2.35 ? 0.92 : 1, lean: t > 1.95 && t < 2.3 ? 3 : 0 } : retire(t - 2.4);
		}
		scene.beam = !(scene.low === 1); scene.stays = true; scene.dawn = day() ? within((t - 2.2) / 2.6) ** 1.15 : 0; scene.long = t > 1.6 ? 1 : 1 - within((t - 1.25) / 0.3);
		scene.flight = within((t - 2.5) / 0.65);
		if (t > 2.85) release();
		return t > 6.5;
	}
	// The light is turned down step by step, and with it the sea and the lamps on the pier. He yawns and nods off
	// beside it, she puts her head under her wing, and at last she looks with one eye if it is still burning.
	function retire(t) {
		Object.assign(scene, { low: steps(t - 0.05, 1.5, 6), lamps: 4 - steps(t - 0.4, 1.5, 3) * 3, seen: 0.6, pace: 1 - within((t - 0.3) / 2.8), veil: steps(t - 0.2, 2, 8), hush: t > 2.9 });
		if (t > 1.7) Object.assign(scene.goose, { name: 'asleep', eye: t > 3.4 && t < 3.9 });
		return t < 1.6 ? { pose: 'dim', lean: 2 } : t < 2.2 ? { pose: 'yawn', lean: -2 } : { pose: 'nap', rise: 1 - 0.12 * steps(t - 2.1, 0.3, 3), lean: 4 * steps(t - 2.1, 0.3, 4), slip: 4 * steps(t - 2.8, 0.25, 4) };
	}
	const away = (went) => {
		const from = place(scene.percent), name = went > 0.5 && from.name === 'near' ? 'middle' : went > 0.75 ? 'far' : from.name;
		return { name, x: Math.min(from.x + went * page.wide * 0.35, page.wide * (went < 1 ? 1.4 : 0.93)), y: from.y - went * 8, flip: true };
	};
	function turnBack(t) {
		scene.goose = { ...away(within((t - 0.7) / 1.5)), flip: t > 0.6 }; scene.goal = aim();
		scene.angle += (scene.goal - scene.angle) * 0.6; scene.fog = Math.min(1, scene.fog + 0.1); scene.thick = within(t / 0.6);
		scene.beam = t < 0.4 || (t > 0.75 && t < 1.1) || (t > 1.45 && t < 1.8);  // Two slow blinks: turn back.
		scene.keeper = t < 1.1 || t > 2.6 ? { pose: 'peer' } : { pose: 'back', lean: Math.floor(t * 5) % 2 }; scene.dawn = day() ? within((t - 1.8) / 2) ** 1.15 : 0; scene.stays = true;
		// The place stays: the lamp is low, he looks after her, and in the end he lights one on the pier for the next time.
		if (t > 1.8) Object.assign(scene, { low: 1, lamps: +(t > 3.5), pace: 1 - within((t - 1.8) / 1.6), veil: steps(t - 1.8, 1.4, 7) });
		scene.lit = scene.beam || t > 2.1; scene.seen = Math.max(0.15 * scene.lamps, within(t - 1.2) * 0.6);
		return t > 3.9;
	}

	function begin() {
		document.body.classList.add('light-kept'); measure();
		const percent = state.percent || 0;
		scene = { again: scene.over, stays: Boolean(scene.over), tide: performance.now() / 1000, pace: 1, label: state.section === 'pre-release' ? '' : state.offer.name || '', percent, old: version.textContent, dusk: 1, dawn: 0, long: 1, fog: 0, lamps: 0, angle: -1.25, goal: 9, wait: 0, spread: 0.11, goose: place(percent) };
	}
	function run(phase) {
		if (phase === 'installing') begin();
		else Object.assign(scene, { dusk: 1, lamps: phase === 'done' ? 4 : scene.lamps });
		const since = performance.now();
		let last = since;
		const tick = () => {
			const now = performance.now();
			const dt = Math.min(0.2, (now - last) / 1000);
			measure(); last = now; scene.tide += dt * scene.pace;
			if ({ installing: keep, done: arrive, failed: turnBack }[phase]((now - since) / 1000, dt)) settle();
			else draw(scene.tide);
		};
		clearInterval(timer); timer = setInterval(tick, 50); tick();
	}
	// Without movement: the light rests on her, wherever she is by now.
	function hold() {
		begin();
		const { percent } = scene;
		Object.assign(scene, { beam: true, lit: true, angle: aim(), rocks: percent > 48, lamps: within(Math.floor((percent - 70) / 5), 0, 4), keeper: { pose: 'peer' } });
		draw(0);
	}
	function stop() { clearInterval(timer); timer = null; release(); }
	// The page has its own number back.
	function release() {
		number.textContent = '';
		[version, version.closest('.side')].forEach((element) => {
			['visibility', 'translate'].forEach((name) => element.style.removeProperty(name));
			if (!element.getAttribute('style')) element.removeAttribute('style');
		});
	}
	function wipe() { ['light-kept', 'light-low', 'after-dark'].forEach((name) => document.querySelectorAll(`.${name}`).forEach((element) => element.classList.remove(name))); }
	function settle() { stop(); rest(); }
	// Nothing moves any more. The place is still there after an install, and before one there is only a window with a light.
	function rest(change) {
		if (timer) return;
		if (state.phase === 'installing') { hold(); return; }
		const { over } = scene, failed = over === 'failed';
		if (over && change?.type === 'scroll') { page.mine = area(page.mine.element.getBoundingClientRect(), page.mine.element); front = layer(front); foreground(0); return; }
		measure();
		if (over) {
			document.body.classList.add('light-kept');
			Object.assign(scene, { stays: true, dusk: 1, dawn: +day(), low: 1, lit: true, beam: false, veil: 1, seen: 0.6, hush: true, lamps: 1, fog: +failed, thick: +failed, flight: +!failed, rope: null, crate: null, open: -1, dust: null,
				keeper: failed ? { pose: 'peer' } : { pose: 'nap', rise: 0.88, lean: 4, slip: 4 }, goose: failed ? away(1) : { ...place(100), name: 'asleep' } });
			draw(scene.tide);
		} else {
			wipe(); [back, front, colors, pictures, drawn] = [layer(back), layer(front), {}, {}, '']; pane(front, page.window);
		}
	}
	const themed = new MutationObserver(rest);

	window.updateAnimations['stable-lighthouse'] = (next) => {
		const before = state?.phase;
		state = next;
		if (next.view !== 'stable') {
			if (!home) return;
			stop(); wipe(); scene = {}; home.remove(); themed.disconnect(); ['resize', 'scroll'].forEach((change) => removeEventListener(change, rest, true)); [home, state, page, drawn] = [];
			return;
		}
		if (!home) {
			[TONES.j, TONES.x, TONES.X] = GEMS[next.section] || GEMS.stable;
			home = document.createElement('div'); home.className = 'keepers-light'; home.setAttribute('aria-hidden', 'true');
			home.style.height = 0;  // Coming back, the stylesheet is a moment late, and the page would be measured too low.
			home.innerHTML = '<canvas class="behind"></canvas><canvas class="before"></canvas><b class="side-name"></b>';
			[back, front] = ['.behind', '.before'].map((name) => pen(home.querySelector(name))); number = home.lastElementChild; document.body.prepend(home);
			['resize', 'scroll'].forEach((change) => addEventListener(change, rest, true)); themed.observe(root, { attributeFilter: ['data-theme'] });
		}
		const over = ['done', 'failed'].includes(next.phase) && next.phase;
		if (next.phase === 'installing') { if (still.matches) hold(); else if (before !== 'installing') run('installing'); return; }
		if (next.phase === before && (timer || scene.over)) return;
		if (before === 'installing') { if (over) scene.over = over; else scene = {}; }  // It may also stop without a result.
		if (over && before === 'installing' && !still.matches) run(over); else settle();
	};
})();
