// Developer: there is a bug in this one, right under the page. A bump wanders about beneath
// both panels, as far as the progress is, and every letter rides up over its back. At the end
// the far corner peels up like a sticker and Blipbug climbs out, with better manners than you
// would expect. When the install fails, it lies flat and hopes that nobody noticed.
(() => {
	'use strict';
	const [CELL, TICK] = [2, 36];  // A pixel of the picture in px, also between two points of the path, and a step in ms.
	const EDGE = 12;  // The picture is this much larger than the panels, because their edges rise as well.
	const PICTURE = '<img src="../../user_files/sprites/front_default/824.png" alt="">';
	// The ending, two ticks each: how much of the corner is up, where Blipbug's feet are from
	// the corner and the floor, where it looks (-1 is right) and how far its feet slipped.
	const SHOW = [[10], [26], [44], [60], [70], [76], [72, -24, -12], [72, -16, -4], [72, -8, 4], [72, -8, 4], [72, -14, 4], [72, -14, 4], [72, -8, 4],
		[72, -30, -26], [72, -62, -44], [72, -90, -22], [72, -98, 0], ...[-6, 6, -6, 6, -6, 6, -6, 6].map((feet) => [72, -98 - feet / 3, 0, 1, feet]), [72, -98, 0], [72, -98, 0, -1],
		[58, -88, 0, -1, 4], [40, -74, 0, -1], [22, -60, 0, -1, 4], [8, -46, 0, -1], [4, -40, 0, -1, 4], [8, -30, -14, -1], [0, -28, 0, -1], [6, -28, -14, -1],
		[0, -28, 0, -1], [0, -28, 0], [0, -28, 0], [0, -4, -10, -1], [0, 18, 0, -1, 4], [0, 42, -10, -1], [0, 68, 0, -1]];
	const [OUT, PRESS] = [13, 27];  // When it is out of its hole, and when it starts to press the corner flat.
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const pair = document.querySelector('.pair');
	const popup = document.getElementById('update-modal');
	const styleOf = (name, element = document.body) => getComputedStyle(element).getPropertyValue(name).trim();
	let scene = null;

	function build(view) {
		const root = Object.assign(document.createElement('div'), { className: 'bump', ariaHidden: 'true', innerHTML: `<canvas></canvas><div class="bump-bug"><i>${PICTURE}${PICTURE}</i></div>` });
		pair.append(root);
		scene = { view, root, bug: root.lastChild, pen: root.firstChild.getContext('2d'), letters: [], at: 0, time: 0, frame: 0, flat: 0.5 };
		// The page can change its words, colors and size while the letters lie over it.
		const renew = () => { scene.stale = true; if (!wake()) { measure(); draw(); } };
		const [size, words] = scene.watchers = [new ResizeObserver(renew), new MutationObserver(renew)];
		const attributes = { attributeFilter: ['class', 'disabled', 'hidden', 'data-theme'] };
		pair.querySelectorAll('.side').forEach((side) => words.observe(side, { ...attributes, childList: true, characterData: true, subtree: true }));
		[document.documentElement, popup].forEach((element) => words.observe(element, attributes));
		size.observe(pair);
		measure();
	}

	const wake = () => !still.matches && scene.phase !== 'idle' && !scene.over && (scene.timer ||= setInterval(tick, TICK));
	const rest = () => { scene.timer = clearInterval(scene.timer); };
	function end() {
		scene.over = true;
		rest();
		settle();
		scene.bug.style.cssText = '';
		draw();
	}
	function clear() {
		if (scene) end();
		scene?.watchers.forEach((watcher) => watcher.disconnect());
		scene?.root.remove();
		scene = null;
	}

	// Where everything is, in pixels from the corner of the pair.
	function measure() {
		const box = pair.getBoundingClientRect();
		const place = (element) => {
			const { left, top, width, height } = element.getBoundingClientRect();
			return { element, x: Math.round(left - box.left), y: Math.round(top - box.top), w: Math.round(width), h: Math.round(height) };
		};
		const shown = (selector) => [...pair.querySelectorAll(selector)].filter((element) => element.offsetWidth).map(place);
		const [a, b] = shown('.side');
		const floor = place(document.getElementById('update-dialogue')).y + 3;
		const { pen, pen: { canvas } } = scene;
		[canvas.width, canvas.height] = [box.width + 2 * EDGE, floor + EDGE].map((size) => Math.ceil(size / CELL));
		canvas.style.width = `${canvas.width * CELL}px`;
		pen.setTransform(1 / CELL, 0, 0, 1 / CELL, EDGE / CELL, EDGE / CELL);

		// Down through the installed version, under the arrow, once around in the other panel and
		// to its far corner. Where the panels stack, the arrow is in the middle.
		const [A, B] = [a, b].map((side) => (x, y) => `${side.x + side.w * x} ${side.y + side.h * y} `);
		const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
		path.setAttribute('d', `M${A(0.78, 0.32)}L${A(0.24, 0.32)}C${A(0, 0.32)}${A(0, 0.76)}${A(0.22, 0.76)}${b.y >= a.y + a.h
			? `L${A(0.32, 0.76)}C${A(0.5, 0.76)}${A(0.5, 0.86)}${A(0.5, 1)}L${B(0.5, 0.1)}C${B(0.5, 0.45)}${B(0.4, 0.56)}`
			: `L${A(0.78, 0.76)}C${A(0.96, 0.76)}${A(0.94, 0.5)}${B(-0.07, 0.5)}C${B(0.08, 0.5)}${B(0.06, 0.78)}${B(0.24, 0.78)}L${B(0.5, 0.78)}C${B(0.72, 0.78)}${B(0.72, 0.54)}${B(0.5, 0.54)}L`
		}${B(0.26, 0.55)}C${B(0, 0.56)}${B(0, 0.82)}${B(0.24, 0.8)}L${B(0.7, 0.8)}L${b.x + b.w - 34} ${b.y + b.h - 32}`);
		const track = Array.from({ length: Math.floor(path.getTotalLength() / CELL) }, (_, n) => path.getPointAtLength(n * CELL));
		if (scene.track) scene.at = Math.round(scene.at / scene.track.length * track.length);
		const [page, line, shine] = ['--bg-dark', '--line', '--line-hover'].map((name) => styleOf(name));
		// The tones go from the slope that has the light to the one that has none.
		const tones = document.documentElement.dataset.theme === 'light' ? [['white', 0.9], ['black', 0.02], ['black', 0.07], ['black', 0.16], ['black', 0.3]]
			: [[shine, 0.56], [shine, 0.34], [shine, 0.18], ['black', 0.12], ['black', 0.4]];
		const frames = shown('.side-frame, .custom-select-trigger').map((frame) => ({ ...frame, fill: styleOf('background-color', frame.element), line: styleOf('--line', frame.element) }));
		Object.assign(scene, { box, b, floor, track, page, line, shine, tones, frames, arrow: shown('.pair-arrow')[0], stale: false });
		if (scene.letters.length) spell();
	}

	// Lays a copy of each letter over the real one. A text that is cut off stays as it is.
	function spell() {
		settle();
		const { box, root, letters } = scene;
		const range = document.createRange();
		const texts = document.createTreeWalker(pair, NodeFilter.SHOW_TEXT);
		while (texts.nextNode()) {
			const { currentNode: text, currentNode: { parentElement: parent } } = texts;
			const line = parent.closest('.side-name, .custom-select-value') || parent;
			if (root.contains(parent) || !parent.offsetWidth || parent.closest('select') || line.scrollWidth > line.clientWidth + 1) continue;
			const { color, fontSize, fontWeight } = getComputedStyle(parent);
			const add = (className, textContent, left, middle) => {
				const { top, height } = range.getBoundingClientRect();
				const copy = Object.assign(document.createElement('b'), { className, textContent });
				Object.assign(copy.style, { left: `${left - box.left}px`, top: `${top - box.top}px`, transformOrigin: `${middle}px 60%`, color, fontSize, fontWeight });
				letters.push({ copy, x: left - box.left + middle, y: top - box.top + height / 2, settling: 0 });
				root.append(copy);
			};
			for (const { 0: letter, index } of text.data.matchAll(/\S\p{M}*/gu)) {
				range.setStart(text, index);
				range.setEnd(text, index + letter.length);
				add('', letter, range.getBoundingClientRect().left, range.getBoundingClientRect().width / 2);
				parent.dataset.bump = '';
			}
			// The little arrow of a link counts as a letter, too.
			if (parent.matches('.px-link.out')) add('px-link out', text.data, parent.getBoundingClientRect().left, parent.offsetWidth - 5);
		}
	}

	function settle() {
		scene.letters.splice(0).forEach(({ copy }) => copy.remove());
		pair.querySelectorAll('[data-bump]').forEach((element) => element.removeAttribute('data-bump'));
		scene.arrow.element.style.translate = '';
	}

	// Its shape under the paper, all of it round: [x, y, radius, height].
	function body() {
		const { track, at, flat, time, phase } = scene;
		const on = (n) => track[Math.min(track.length - 1, Math.round(n))] || { x: track[0].x - n * CELL, y: track[0].y };
		const length = 15 + 4 * Math.sin(at / 7);  // It gathers and stretches like a caterpillar.
		const shape = [[at, 27, 15], [at - length / 2, 20, 24 - length * 0.8], [at - length, 16, 9]]
			.map(([n, radius, height]) => [on(n).x, on(n).y, radius * (1.25 - flat / 4), height * flat]);
		const way = Math.atan2(on(at + 4).y - on(at - 4).y, on(at + 4).x - on(at - 4).x);
		const out = phase === 'idle' ? 14 : Math.round(22 * (flat - 0.3) / 0.7);
		[-1, 1].forEach((side) => {
			const turn = way + side * (0.42 + 0.14 * Math.sin(time / 4 + side));
			for (let far = 26; far < 26 + out; far += 4) shape.push([on(at).x + Math.cos(turn) * far, on(at).y + Math.sin(turn) * far, far > 43 ? 7 : 5, 5]);
		});
		return shape;
	}

	// The color of the paper there, with nothing under it.
	const paper = (px, py) => scene.frames.reduce((color, { x, y, w, h, fill, line }) => {
		const [dx, dy] = [Math.min(px - x, x + w - px), Math.min(py - y, y + h - py)];
		return dx < 0 || dy < 0 || (dx < 2 && dy < 2) ? color : dx < 2 || dy < 2 ? line : fill;
	}, scene.page);
	const dot = (color, alpha, x, y, w = CELL, h = CELL) => Object.assign(scene.pen, { globalAlpha: alpha, fillStyle: color }).fillRect(x, y, w, h);

	function draw() {
		const { pen, flat, letters, arrow, loose, slip, tones } = scene;
		pen.clearRect(-EDGE, -EDGE, pen.canvas.width * CELL, pen.canvas.height * CELL);
		if (!scene.phase || scene.gone) return;
		const shape = body();
		const rise = (x, y) => shape.reduce((top, [cx, cy, radius, height]) => Math.max(top, height * (1 - ((x - cx) ** 2 + (y - cy) ** 2) / radius ** 2)), 0);
		const [left, top, right, bottom] = [[0, -1], [1, -1], [0, 1], [1, 1]].map(([axis, way]) => (
			way * CELL * Math.round(Math.max(...shape.map((round) => way * round[axis] + round[2] + 6)) / CELL)));
		for (let y = top; y < bottom; y += CELL) {
			for (let x = left; x < right; x += CELL) {
				const high = rise(x + 1, y + 1);
				if (!high) { if (rise(x - 3, y - 4)) dot('black', 0.25, x, y); continue; }
				// Paper is only drawn where it isn't what it was. The light comes from the top left.
				const color = letters.length ? paper(x + 1, y + 1 + high * 0.85) : '';
				if (color && color !== paper(x + 1, y + 1)) dot(color, 1, x, y);
				const light = 1.1 / (flat + 0.25) * ((rise(x + 3, y + 1) - rise(x - 1, y + 1)) * 0.7 + rise(x + 1, y + 3) - rise(x + 1, y - 1));
				dot(...tones[[2.4, 0.9, -0.9, -2.4, -Infinity].findIndex((least) => light > least)], x, y);
			}
		}
		const lift = (x, y) => Math.round(rise(x, y) * 0.85);
		if (letters.length) arrow.element.style.translate = `0 ${-lift(arrow.x + arrow.w / 2, arrow.y + arrow.h / 2)}px`;
		letters.forEach((letter, n) => {
			const { x, y, copy, settling } = letter;
			const up = lift(x, y);
			if (!up && !settling) return;
			letter.settling = up ? 5 : settling - 1;
			// It leans with the slope, and wobbles a little once it is back on the ground.
			const lean = up ? 12 * Math.round((lift(x - 5, y) - lift(x + 5, y)) / 4) : [0, 0, 6, 0, -6][letter.settling];
			const off = n === loose?.n ? slip : 0;  // Off its back to the right, and over.
			copy.style.transform = `translate(${Math.round(off * 46)}px, ${Math.round(6 * off - up * (1 - off))}px) rotate(${off ? 15 * Math.round(off * 7) : lean}deg)`;
		});
	}

	function tick() {
		if (scene.stale) measure();
		const { phase, at, track, loose, share } = scene;
		const left = (loose ? loose.at : Math.round(share * (track.length - 1))) - at;
		// The pop-up tells the result first.
		if (phase !== 'installing' && !popup.classList.contains('hidden') && (!left || phase === 'failed')) return rest();
		scene.time += 1;
		if (!scene.frame) scene.flat = Math.min(1, scene.flat + 0.1);
		if (left) scene.at += Math.sign(left) * Math.ceil(Math.abs(left) / 5);
		else if (phase !== 'installing') (phase === 'done' ? leave : hide)(Math.floor(scene.frame += 0.5));
		if (!scene.gone && !scene.over) draw();
	}

	// The corner folds over along a diagonal. Blipbug is first in the hole and then beside it.
	function leave(frame) {
		const { bug, b, floor, page, line, shine } = scene;
		if (!scene.gone) settle();
		scene.gone = true;
		draw();
		if (frame >= SHOW.length) return end();
		const [corner, foot] = [b.x + b.w, b.y + b.h].map((at) => CELL * Math.ceil(at / CELL));
		const [peel, x, y, face = 1, feet = 0] = SHOW[frame];
		for (let u = CELL; u <= peel; u += CELL) {
			for (let v = CELL; v <= peel; v += CELL) {
				const fold = u + v - peel;
				dot(fold < 0 ? page : u > peel - CELL || v > peel - CELL || fold < 5 ? shine : line, 1, corner - u, foot - v);
				if (fold < 0) dot('black', fold > -9 ? 0.85 : 0.65, corner - u, foot - v);
				else if (fold > 7 && (u + v) % 12 === 0 && (u - v) % 12 === 0) dot('black', 0.25, corner - u, foot - v);  // Glue
			}
		}
		if (x === undefined) return;
		if (!bug.offsetWidth || !bug.querySelector('img').naturalWidth) {  // Without its picture only two eyes look out.
			if (frame >= OUT) scene.frame = Math.max(frame, PRESS);
			else if (frame !== 9) [38, 24].forEach((eye) => { dot('white', 1, corner - eye, foot - 26, 10, 14); dot('black', 1, corner - eye + (frame % 4 > 1 ? 4 : 2), foot - 20, 4, 6); });
			return;
		}
		bug.style.cssText = `visibility: visible; ${frame < OUT ? `clip-path: polygon(${corner - peel}px ${foot}px, ${corner}px ${foot - peel}px, ${corner}px ${foot}px)` : ''}; ${frame < 8 ? 'filter: brightness(0.4)' : ''}`;
		bug.firstChild.style.transform = `translate(${corner + x}px, ${floor + y}px) scaleX(${face})`;
		bug.querySelector('img + img').style.left = `${feet - 96}px`;
		if (feet && frame < PRESS) [1, 2, 3].forEach((n) => dot(styleOf('--type-dark'), 1, corner - 98 + Math.sign(feet) * (14 + n * 8), floor - 6 - (n * 6 + frame * 4) % 16, 6, 4));
	}

	// Flat as it can, until a letter slides off its back. It puts that back and tries again.
	function hide(frame) {
		const over = (from, to) => Math.max(0, Math.min(1, (frame - from) / (to - from)));
		scene.flat = 1 - 0.7 * over(5, 10) + 0.5 * (over(54, 56) - over(59, 62));
		scene.slip = over(20, 28) - over(56, 58);
		if (frame > 64) end();
	}
	// The nearest letter with the path right under it, better still one with room beside it.
	function hideout() {
		const { track, letters, at } = scene;
		const cost = (spot) => Math.abs(spot.at - at) + 400 * letters.some(({ x, y }) => Math.abs(y - spot.y) < 9 && x > spot.x && x < spot.x + 70);
		return letters.map(({ x, y }, n) => ({ n, x, y, at: track.findIndex((point) => Math.hypot(point.x - x, point.y - y) < 12) }))
			.filter((spot) => spot.at >= 0).sort((one, other) => cost(one) - cost(other))[0] || { at };
	}

	window.updateAnimations['developer-bump'] = ({ view, phase, percent, offer }) => {
		if (!['source', 'current'].includes(view) || ['checking', 'same'].includes(phase) || !offer.name) return void clear();
		// Something else was chosen, or it is tried again.
		if (scene?.view !== view || (['idle', 'installing'].includes(phase) && ![phase, 'idle'].includes(scene.phase))) clear();
		const fresh = !scene;
		if (fresh) build(view);
		scene.phase = scene.root.dataset.phase = phase;
		if (phase !== 'idle' && !scene.over) {
			scene.share = (phase === 'done' ? 100 : phase === 'failed' ? document.querySelector('#update-progress progress').value : percent || 0) / 100;
			if (fresh || (still.matches && phase === 'failed')) scene.at = Math.round(scene.share * (scene.track.length - 1));
			if (still.matches) Object.assign(scene, { flat: phase === 'failed' ? 0.3 : 1, gone: phase === 'done' });
			else if (!scene.letters.length) spell();
			if (phase === 'failed') scene.loose ||= hideout();
			wake();
		}
		draw();
	};
})();
