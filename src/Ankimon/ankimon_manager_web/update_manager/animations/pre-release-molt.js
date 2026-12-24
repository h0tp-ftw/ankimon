// Pre-release: the Installed panel is an old skin. It dries and splits down its back, and a
// fresh panel with the new version works its way out, as far as the install has come. What
// stays behind is an empty shell with the old number on it, and that makes it a Shedinja. In the
// end that hangs over the dialogue box by its halo, and the fresh panel, hard but for its face, shuts its eyes.
(() => {
	'use strict';
	const CELL = 3;   // Size of a pixel, as in the arrow.
	const ROOM = 10;  // Cells around the panel, for legs and drops.
	// Tones are colors of the page over each other: a name, then how much of it.
	const TONES = {
		'#': 'dark+black*.55', t: 'ground+dark*.3', h: 'ground+white*.35', d: 'ground+dark*.62', g: 'steel+dark*.5', G: 'steel+dark*.2',
		k: 'black', w: 'white', s: 'dark+steel*.45', S: 'steel+white*.45', y: 'white+electric*.3', p: 'psychic+white*.35', '%': 'dark+black*.75',
		m: 'ice+white*.45+grass*.2', M: 'ice+grass*.45+black*.2', o: 'grass+ice*.3+black*.55',
	};
	const rows = (map) => map.trim().split(/\s+/);
	const both = (half) => rows(half).map((row) => row + [...row].reverse().join(''));
	const [OPEN, UP, SHUT, SCARED, GLAD, PEEK, FEELER, PAW, ...LEGS] = [
		'.kk.......kk. kwkk.....kwkk kkkk.....kkkk .kk..kkk..kk. pp.........pp',
		'.wk.......wk. kkkk.....kkkk kkkk..k..kkkk .kk..k.k..kk. pp....k....pp',
		'kk.........kk ..kk.....kk.. kk..kkkkk..kk ....k.k.k.... pp..kkkkk..pp',
		'.www.....www. wwwww...wwwww wwkww...wwkww .www..k..www. .....k.k.....',
		'.kk.......kk. k..k.....k..k .....k.k..... pp....k....pp', '.........kwk. .kk......kkk. k..k.k.k..k.. pp....k....pp',
		'.oo oM. oM.', '..ooo. .ommmo ommmmo omomo. .o.o..',
		'...#####.. ###hhhhh#. hhhtt##tt# ttt##..#t# ###....#t# .......#d# ........#.', '.###. ttht# ##td# ..##.',
		'###....... hhh##..... ttthh###.. ###ttthh#. ...###tt#. ......#d#. .......#..'].map(rows);
	const HALO = both('....ssssss ..ssyyyyyy ssyywwssss syyss..... ssyyyyssss ..ssSSyyyy ....ssssss');
	// Shedinja from the front, its left half, and one of its wings.
	const SHELL = both(`.###............ .#hh#........... .#hht#..######## ..#htt##hhhhhhhh ..#tthhhhhhttttt .#tthhhhtttttttd
		.#thhttttttttttt #tthttttttttttdt #ttttttttttttttd #ttttttttttttttt #tttt#######tttt #tttt#kkkkk#tttt #ddttt#kkk#ttttt
		.#ddttt###tttttt .#ddtttttttttttt ..##ddddtttttttd .#hh###ddddddddd #hhtt#G######### #httt#GGGGGGGGGG #httt#gggggggggg
		#dttd########### .#dd#.#GGGGGGGGG ..##..#ggggggggg .......######### ........#GGGGGGG .........##ggggg ...........#####`);
	const WING = rows(`..........###.. .......###hht#. .....##htttt#.. ...##htttt##... .##htttt##..... #httttt#..####. #tttttd###hhtt#
		#ttttthhhtttt#. #dttttttttt##.. #ddttttt###.... .#ddttttdd##... ..##ddttthht#.. ....###dttt#... .......####....`);
	const JAG = [0, 0, 1, 1, 0, -1, -1, 0, 1, 0, 0, -1, 0, 1, 1, 0];
	const GAP = '    ';  // Between two facts on a line: as wide as the gap on the page
	const TEXTS = ['installed-title', 'installed-version', 'installed-from'].map((id) => document.getElementById(id));
	const [side, box] = [TEXTS[1].closest('.side'), document.getElementById('update-dialogue')];
	const css = getComputedStyle(document.documentElement);
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const within = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
	let state = {};
	let [skin, sky, coat, onSeen, phase] = [null, null, null, null, ''];  // The canvas on the panel, the one above it and the one in the box.
	let old = [];  // What the panel said before.
	let [wide, high, middle] = [0, 0, 0];  // In cells.
	let [target, shown, beat, timer] = [0, 0, 0, 0];

	// A canvas whose unit is a cell.
	function canvas(name, w, h, parent, from = 0) {
		const unit = CELL * devicePixelRatio;
		const element = Object.assign(document.createElement('canvas'), { className: name, width: w * unit, height: h * unit, ariaHidden: 'true' });
		Object.assign(element.style, { width: `${w * CELL}px`, height: `${h * CELL}px` });
		parent?.append(element);
		const pen = element.getContext('2d');
		pen.setTransform(unit, 0, 0, unit, from * unit, from * unit);
		return pen;
	}

	function paint(pen, tone, x, y, w = 1, h = 1) {
		const alpha = pen.globalAlpha;
		(TONES[tone] || tone).split('+').map((layer) => layer.split('*')).forEach(([name, part = 1]) => {
			pen.globalAlpha = alpha * part;
			pen.fillStyle = css.getPropertyValue(`--type-${name}`) || css.getPropertyValue(`--${name}`) || name;
			pen.fillRect(x, y, w, h);
		});
		pen.globalAlpha = alpha;
	}

	// A picture around the column x. `turn` makes it narrower, as if it turned round.
	const stamp = (pen, map, x, y, turn = 1, flip = 1) => map.forEach((row, down) => [...row].forEach((tone, across) => {
		if (tone !== '.') paint(pen, tone, x + Math.round(flip * (across + 0.5 - row.length / 2) * turn - 0.5), y + down);
	}));
	// The outline of something given as a start and an end in every row.
	const outline = (pen, spans, line) => spans.forEach(([from, to], y) => {
		const [up, down] = [spans[y - 1], spans[y + 1]].map((next) => next || [to, from]);
		const right = within(Math.min(up[1], down[1]), from, to - 1);
		paint(pen, line, from, y, within(Math.max(up[0], down[0]), from + 1, to) - from);
		paint(pen, line, right, y, to - right);
	});
	// The words of the panel and where they stand. In Developer it says more, and names can be long.
	const guest = () => ['experimental', 'developer'].includes(state.section);
	const more = () => [...side.querySelectorAll('.source-details :is(dt, dd > *, dd:not(:has(*)))')].filter((element) => element.getClientRects().length);
	const read = () => [...TEXTS, ...more()].map((element) => {
		const { font, color, textAlign } = getComputedStyle(element.querySelector('a') || element);
		const align = textAlign === 'right' ? 'right' : 'left';
		const facts = element === TEXTS[2] ? [...element.children] : [];
		const range = document.createRange();
		range.selectNodeContents(facts.at(align === 'right' ? -1 : 0) || element);
		const [box, home] = [range.getBoundingClientRect(), side.getBoundingClientRect()];
		const limit = guest() && element === TEXTS[1] && element.clientWidth;
		const text = facts.map((fact) => fact.textContent).join(GAP) || element.textContent;
		return { text, font, color, align, limit, x: box[align] - home.left, y: box.top - home.top, height: box.height };
	});
	// What the panel will say about the new version
	function news() {
		const { section, offer: { type, name } = {} } = state;
		const text = (id) => document.getElementById(id).textContent;
		if (section === 'experimental') return [name, `Experimental${GAP}${text('release-date')}`];
		if (section !== 'developer') return ['Pre-release', text('branch-commit')];
		return [{ pr: `PR #${name}`, tag: `Tag ${name}`, branch: name === 'main' ? 'Pre-release' : `Branch ${name}` }[type] || name];
	}
	// Half the width of the split in a row, or -1 where the back is still whole.
	const split = (y, h, open, deep) => (y >= h * deep ? -1
		: Math.max(0, Math.round(open * 13 * (1 - y / (h * deep)) ** 0.7 + (open > 0.4 && JAG[(y * 5) % 16] * 0.8))));

	function write(pen, words, alpha, ink) {
		pen.save();
		pen.scale(1 / CELL, 1 / CELL);
		words.forEach(({ text, font, color, align, x, y, room, limit }) => {
			Object.assign(pen, { font, textAlign: align, fillStyle: ink || color, globalAlpha: alpha });
			if (limit && pen.measureText(text).width > limit) {
				while (pen.measureText(`${text}…`).width > limit) text = text.slice(0, -1);
				text += '…';
			}
			pen.fillText(text, x, y + pen.measureText(text).fontBoundingBoxAscent, room);
		});
		pen.restore();
	}

	// The old skin with its split back, around the column x.
	function husk(pen, x, y, w, h, { dry, open, deep, words, number, fade, hollow }) {
		const left = x - Math.floor(w / 2);
		pen.save();
		pen.translate(left, y);
		const inset = Array.from({ length: h }, (_, row) => (dry > 0.4 ? [3, 1, 1] : [1])[Math.min(row, h - 1 - row)] || 0);
		inset.forEach((cut, row) => paint(pen, `bg-card+dark*${Math.min(1, dry * 1.4)}+ground*${dry * 0.72}`, cut, row, w - 2 * cut));
		outline(pen, inset.map((cut) => [cut, w - cut]), `line+dark*${dry}+black*${dry * 0.45}`);
		// Light on the shoulders, shade below, and the rings of an insect's back, clear of the number.
		paint(pen, `ground*${dry}+white*${dry * 0.35}`, 2, 1, w - 4);
		paint(pen, `dark*${dry * 0.6}`, 1, h - 3, w - 2, 2);
		[1, w - 3].forEach((at) => paint(pen, `dark*${dry * 0.45}`, at, 2, 2, h - 5));
		for (let at = 3; at < w - 3; at += 1) [number.y - 6, number.y + number.height].forEach((ring) => {
			const row = Math.round(ring / CELL) + Math.round(h * 0.13 * (1 - (at / w * 2 - 1) ** 2));
			if (row < h - 3) [[0.75, 0, 1], [0.22, -2, 2]].forEach(([part, up, size]) => paint(pen, `dark*${dry * part}`, at, row + up, 1, size));
		});
		write(pen, words, dry < 0.5 ? 1 : fade, dry < 0.5 ? '' : 'black');
		// The edges of the split curl back.
		for (let row = 0; split(row, h, open, deep) >= 0; row += 1) {
			const half = split(row, h, open, deep);
			const curl = Math.min(3, Math.floor(half / 2));
			const from = x - left - half + (half < 3 ? JAG[row % 16] : 0);
			if (curl) [['#', curl + 1], [row ? 'h' : '#', curl], ['d', 1]].forEach(([tone, out]) => paint(pen, tone, from - out, row, 2 * (half + out)));
			else paint(pen, half ? '#' : dry > 0.4 ? 'h' : 'line-hover', from - 1, row);
			pen.clearRect(from, row, 2 * half || 1, 1);
			if (hollow) paint(pen, '%', from, row, 2 * half || 1);
		}
		pen.restore();
	}

	// Paws on both edges of the split.
	function hold(y, open, deep, press) {
		const out = Math.max(0, split(y, high, open, deep)) + 3 + press;
		[-1, 1].forEach((flip) => stamp(skin, PAW, middle + flip * out, y + press, 1, -flip));
	}

	const green = (soft, shine) => `bg-card+ice*${soft}+white*${shine * soft}+grass*${0.2 * soft}`;
	function look(face, x, top) {
		stamp(skin, face, x, top + 3);
		[-1, 1].forEach((flip) => stamp(skin, FEELER, x + flip * 6, top - 3, 1, flip));
	}

	// `p` is how far the fresh panel is out, and `soft` how soft it still is.
	function draw({ p = shown, dry = Math.round(within(p * 2.4) * 6) / 6, open = within((p - 0.06) / 0.34), deep = within(0.2 + p * 5, 0, 0.93),
		soft = 1, dx = 0, dy = 0, face = OPEN, press = 0, sway = 0, lift = 0, drops = ROOM, paws = p > 0.1 }) {
		const pen = skin;
		pen.clearRect(-ROOM, -ROOM, 999, 999);
		if (dry > 0.3) LEGS.forEach((leg, n) => [-1, 1].forEach((flip) => {
			const out = leg[0].length / 2 - 1;
			stamp(pen, leg, flip < 0 ? -out : wide + out, Math.round((high - 9) * (0.16 + n * 0.38)) + lift + n % 2, 1, flip);
		}));
		husk(pen, middle, lift, wide, high, { dry, open, deep, words: old, number: old[1], fade: 0.95 - dry * 0.45, hollow: true });
		pen.globalCompositeOperation = 'destination-over';  // Hides the page's own panel.
		paint(pen, 'bg-dark', 0, 0, wide, high);
		pen.globalCompositeOperation = 'source-over';
		if (p < 0.16) {
			// Somebody is in there.
			if (split(8, high, open, deep) > 2 && face !== SHUT) stamp(pen, ['ww..ww', 'wk..wk'], middle, 8);
			if (paws) hold(4, open, deep, press);
			return;
		}
		// It comes head first, and what is out unfolds to its full width.
		const top = Math.round(high * 0.5 * (1 - within((p - 0.12) / 0.26))) + dy + press;
		const flat = (y) => { const s = within((within((p - 0.24) / 0.76) * 1.42 - y / high) / 0.42); return s * s * (3 - 2 * s); };
		const spans = [];
		for (let y = top; y < high + dy; y += 1) {
			const [s, slit] = [flat(y), split(Math.max(0, y), high, open, deep)];
			if (slit < 0 && s < 0.06) break;
			const fold = Math.round(9 * s * (1 - s) * Math.sin(y * 1.3 + beat * 0.8));
			const half = Math.round(Math.max(y - top < 9 ? 9 : 2, slit - 1) * (1 - s) + wide / 2 * s) - Math.round(([3, 1, 1][y - top] || 0) * (1 - s));
			const lean = middle + Math.round(sway * (1 - y / high)) + dx;
			spans.push([lean - half - Math.max(0, fold), lean + half - Math.min(0, fold) - (s === 1 ? wide % 2 : 0)]);
		}
		pen.save();
		pen.translate(0, top);
		spans.forEach(([from, to], y) => paint(pen, `black*${0.3 * soft}`, from + 1, y + 1, to - from));
		spans.forEach(([from, to], y) => {
			const [s, size] = [flat(y + top), to - from];
			paint(pen, green(soft, y < 3 ? 0.7 : 0.45), from, y, size);
			[0.86, 0.91].forEach((at, n) => paint(pen, `white*${0.35 * soft}`, Math.round(from + size * (at - y / high * 0.18)), y, Math.ceil(size * (0.035 - n * 0.02))));
			paint(pen, `black*${0.12 * soft}`, to - 3, y, 2);
			// Pleats, where it is still pulled together.
			if (s < 0.92 && y > 6) [-0.82, -0.58, -0.3, 0.3, 0.58, 0.82].forEach((part) => {
				const [here, there] = [spans[y], spans[y - 1]].map(([a, b]) => Math.round((a + b + part * (b - a)) / 2));
				paint(pen, `grass*${0.7 * (1 - s)}+black*${0.35 * (1 - s)}`, Math.min(here, there), y, within(Math.abs(here - there), 1, 9));
			});
		});
		outline(pen, spans, 'line');
		pen.globalAlpha = soft;
		outline(pen, spans, 'o');
		// Words can't be read in a fold, so they come where it is flat.
		pen.beginPath();
		pen.rect(-ROOM, 0, 999, spans.filter((_, y) => flat(y + top) > 0.97).length);
		pen.clip();
		pen.translate(dx + sway, 0);
		const texts = [old[0].text, ...news()];
		if (soft < 0.5) write(pen, read(), 1 - soft);
		else write(pen, old.map((word, index) => ({ ...word, text: texts[index] || '' })), soft * 0.75, 'black');
		pen.restore();
		look(face, middle + dx + sway, top);
		// The paws push where it comes out of the split, until nothing of the split is left to see.
		const over = (y) => spans[y - top][1] - middle - split(y, high, open, deep);
		let grip = Math.min(high - 8, top + spans.length - 8);
		while (grip > top + 9 && over(grip) < 4) grip -= 1;
		if (paws && over(grip) < 16) hold(grip, open, deep, press);
		for (let n = 0; n < 12 && drops >= 0; n += 1) {
			const out = drops * (1 + n % 3 * 0.6);
			if (out < ROOM) paint(pen, 'm', Math.round(n % 2 ? wide + out - 2 : 1 - out), Math.round(n * 7 % high + out * out * 0.12 - 3), 1, 2);
		}
	}

	// The shell above the panel: `up` cells of it are out, and the panel hides the rest.
	function ghost({ up, narrow = 1, turn = 1, front = false, halo = true }) {
		const [pen, x, y] = [sky, middle + 20, sky.floor - up];
		pen.clearRect(0, 0, 999, 999);
		if (front) return shedinja(pen, x, y - 2, turn);
		const w = Math.round((wide + (38 - wide) * narrow) * turn);
		// Two pre-releases have the same name, so there it is the commit.
		const text = old[1].text === 'Pre-release' ? old[2].text.split(GAP)[1] || '' : guest() && old[1].text.length > 14 ? old[1].text.split(' ')[0] : old[1].text;
		const number = { ...old[1], text, align: 'center', x: w * CELL / 2, y: 40, room: 90 };
		if (narrow) [-1, 1].forEach((flip) => stamp(pen, WING, x + flip * Math.round(24 * turn), y + 1, turn, flip));
		husk(pen, x, y, w, Math.round(high + (24 - high) * narrow), { dry: 1, open: (1 - narrow * 0.45) * turn, deep: 0.9 - narrow * 0.35,
			words: [number], number, fade: turn < 1 ? 0 : 0.55 });
		return halo && stamp(pen, HALO, x, y - 9, Math.max(turn, 0.5));
	}

	// `sway` moves all of it but the halo.
	function shedinja(pen, x, y, turn = 1, sway = 0) {
		[-1, 1].forEach((flip) => stamp(pen, WING, x + sway + flip * Math.round(21 * turn), y + 2, turn, flip));
		stamp(pen, SHELL, x + sway, y, turn);
		stamp(pen, HALO, x, y - 8, Math.max(turn, 0.5));
	}

	// The end: the shell on the line of the dialogue box, behind its words, and the panel that is glad to
	// be out. All of it is as hard as the page by now, only its head is still green.
	function settled(face, sway = 0) {
		[skin, coat].forEach((pen) => pen.clearRect(-ROOM, -ROOM, 999, 999));
		const head = [7, 9, 10, 11, 11, 11, 11, 10, 9, 7].map((half) => [spot() - half, spot() + half + 1]);
		head.forEach(([from, to], y) => paint(skin, green(1, y < 3 ? 0.7 : 0.45), from, y, to - from));
		outline(skin, head, 'o');
		look(face, spot(), 0);
		if (sway === null) return;
		[skin, coat].forEach((pen) => pen.canvas.classList.add('hung'));
		shedinja(coat, 30, 9, 1, sway);
	}
	// The middle of the panel, or a place between the words of a narrow one
	const spot = () => (innerWidth < 536 ? 43 : middle);

	// A crack at the top, and after a failed install the paws that keep it shut.
	function hint(shut) {
		skin.clearRect(-ROOM, -ROOM, 999, 999);
		skin.save();
		if (shut && innerWidth < 536) skin.translate(-4, 0);  // Clear of the words on a phone
		JAG.slice(0, 8).forEach((jag, y) => ['line-hover', '%'].forEach((tone, at) => paint(skin, tone, middle + jag - 1 + at, y)));
		if (shut) hold(2, 0, 1, 0);
		skin.restore();
	}

	// It gathers its strength, and then it is a bit further out.
	function working() {
		beat += 1;
		const step = (beat + 3) % 12;
		if (step > 3) shown += (target - shown) * 0.4;
		draw({ press: Number(step < 4), dy: step === 4 ? -1 : 0, sway: [0, 2, 2, 0, 0, -2, -2][step] || 0, face: step < 4 ? SHUT : OPEN });
	}

	// It pops free, shakes itself dry, wonders about the halo and hardens. The shell floats over to the
	// dialogue box and hangs itself up there, and the panel, which looked after it, shuts its eyes.
	function done(t) {
		if (t < 18) draw({ p: 1, lift: t < 3 ? 0 : -2, dx: [2, -2, 2, -2, 2, -1, 1][t - 3] || 0, dy: [-1, -3, -2][t] || 0, drops: t - 3, paws: false,
			face: t < 10 ? SHUT : t < 12 ? OPEN : UP, soft: within((18 - t) / 4) });
		const { top, left } = side.getBoundingClientRect();
		if (t === 3 && top > 60) {
			sky = canvas('molt-sky', wide + 40, Math.floor(top) / CELL, document.body);
			Object.assign(sky, { floor: Math.floor(top / CELL) }).canvas.style.left = `${Math.round(left) - 20 * CELL}px`;
		}
		if (t < 18 && !sky) return true;
		const [out, hung] = [sky && Math.min(27, sky.floor - 11), t - (sky ? 57 : 18)];  // With room for the halo.
		if (hung >= 0) {
			sky = void sky?.canvas.remove();
			settled(hung > 5 && hung !== 20 && hung !== 21 ? GLAD : hung > 5 ? PEEK : OPEN, [2, 2, -2, -2, 1, 1, -1, -1][hung]);
			return hung < 23;
		}
		if (t > 17) settled(t < 39 ? UP : OPEN, null);
		if (t > 38) {
			const [far, home] = [(t - 38) / 19, coat.canvas.getBoundingClientRect()];
			const way = [(home.left - left) / CELL + 30 - middle, home.top / CELL + 11 - sky.floor + out];
			sky.canvas.style.translate = [way[0] * Math.sin(far * Math.PI / 2), way[1] * far ** 2].map((cells) => `${Math.round(cells) * CELL}px`).join(' ');
		}
		ghost(t < 18 ? { up: 3, narrow: 0, halo: t > 9 && (t < 12 || t > 14) }
			: t < 29 ? { up: Math.min(out, 3 + (t - 17) * 3), narrow: within((t - 17) / 6) }
				: { up: out, turn: [0.65, 0.25, 0.25, 0.65][t - 29], front: t > 30 });
		return true;
	}

	// It shivers, backs in and pulls the split shut in three tugs, like somebody closing a coat.
	function failed(t) {
		const tug = Math.floor((t - 20) / 4);
		if (t < 8) draw({ dx: t % 2 ? 1 : -1, face: SCARED });
		else if (t < 20) draw({ p: shown + (0.12 - shown) * (t - 7) / 12, face: SHUT, press: Number(t % 3 === 0) });
		else if (t < 32) draw({ p: 0.12, open: [0.36, 0.2, 0.09][tug], deep: [0.8, 0.6, 0.4][tug], dry: [0.3, 0.17, 0][tug], press: Number(t % 4 < 2) });
		else hint(true);
		return t < 32;
	}

	function stop() {
		timer = clearInterval(timer);
		onSeen?.disconnect();
		sky = void sky?.canvas.remove();
	}

	function run(scene) {
		let t = 0;
		stop();
		timer = setInterval(() => { t += 1; if (scene(t - 1) === false) stop(); }, 70);
	}

	// The pop-up with the result would hide how it ends, so that waits until it is closed.
	function whenSeen(scene) {
		const popup = document.getElementById('update-modal');
		const look = () => popup.classList.contains('hidden') && run(scene);
		onSeen = new MutationObserver(look);
		onSeen.observe(popup, { attributeFilter: ['class'] });
		queueMicrotask(look);
	}

	function layout() {
		const area = side.getBoundingClientRect();
		[wide, high] = [area.width, area.height].map((size) => Math.ceil(size / CELL));
		middle = Math.floor(wide / 2);
		clean();
		skin = canvas('molt', wide + 2 * ROOM, high + 2 * ROOM, side, ROOM);
		if (phase === 'done') coat = canvas('molt-coat', 60, 34, box);
		else old = read();
		if (phase === 'installing') draw({});
		else if (phase !== 'done') hint(phase === 'failed');
		else if (!timer) settled(GLAD);
	}
	const clean = () => { [skin, coat] = [skin, coat].map((pen) => void pen?.canvas.remove()); };
	const again = new MutationObserver(layout);

	window.updateAnimations['pre-release-molt'] = (next) => {
		const { view, phase: now, percent } = state = next;
		const before = phase;
		phase = view === 'pre-release' ? now : '';
		if (phase === 'installing') target = (percent || 0) / 100 * 0.97;
		if (phase === before && !(phase === 'installing' && still.matches)) return;
		stop();
		// Whoever comes back to a result finds the plain page.
		if (!['idle', 'installing'].includes(phase) && !(before && ['done', 'failed'].includes(phase))) {
			removeEventListener('resize', layout);
			again.disconnect();
			clean();
			return;
		}
		// Whoever comes back to the tab finds it as far out as it is by now.
		if (phase === 'installing') shown = before && !still.matches ? 0 : target;
		layout();
		addEventListener('resize', layout);
		again.observe(document.documentElement, { attributeFilter: ['data-theme'] });
		if (still.matches || phase === 'idle') return;
		if (phase === 'installing') return run(working);
		[skin, coat].forEach((pen) => pen?.canvas.classList.remove('hung'));
		coat?.clearRect(0, 0, 99, 99);
		draw(phase === 'done' ? { p: 0.97 } : { face: SCARED });
		whenSeen(phase === 'done' ? done : failed);
	};
})();
