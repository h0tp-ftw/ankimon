// Pre-release: its panel is a jack-in-the-box. The crank on its side turns with every percent and
// the lid jumps more and more, so the player knows where the scare will come from. Then that box
// is empty, and Spoink shoots out of the Installed panel instead. When its spring is tired, it
// comes out of the right box after all, looks over the rim and stays there.
(() => {
	'use strict';
	// The ending, in milliseconds: the wrong box opens, Spoink comes, folds in, both lids clap shut,
	// the wrong one folds up, Spoink looks out of the right one, winks.
	const [OPEN, LAUNCH, FOLD, CLAP, AWAY, HOME, WINK, END] = [250, 1200, 3000, 3200, 3600, 4000, 5600, 5800];
	const [TICK, REST] = [50, 34];  // One picture, and the length of Spoink's spring. Sizes are in pixels of the picture.
	const GEM = ['..X..', '.XXX.', 'XXXXX', '.XXX.', '..X..'];
	const NOTE = ['.XXX', '.X.X', '.X..', 'XX..', 'XX..'];
	const MOTH = [['XX.....XX', 'XXX...XXX', 'XXXX.XXXX', '.XXX.XXX.', '..XX.XX..', '.XX...XX.'], ['...X.X...', '..XX.XX..', '..XX.XX..', '..XX.XX..', '...X.X...', '...X.X...']];
	const COLORS = { red: '--accent-red', pink: '--type-psychic', steel: '--type-steel', card: '--bg-card', blue: '--value', text: '--text-bright', muted: '--text-muted' };
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const byId = (id) => document.getElementById(id);
	const mine = byId('installed-title').closest('.side');
	let offer = byId('branch-target').closest('.side');  // Whichever panel is on the right
	let state = {};
	const [modal, scroller] = [byId('update-modal'), document.querySelector('.content-scroll')];
	const spoink = Object.assign(new Image(), { src: '../../user_files/sprites/front_default/325.png' });
	const ink = {};
	let scene;
	let ctx;

	const mix = (from, to, share) => from + (to - from) * Math.max(0, Math.min(1, share));
	function plot(color, x, y, w = 1, h = w, alpha = 1) {
		ctx.globalAlpha = alpha;
		ctx.fillStyle = ink[color] || color;
		ctx.fillRect(x, y, w, h);
	}
	const stamp = (rows, color, x, y) => rows.forEach((row, dy) => [...row].forEach((dot, dx) => dot === 'X' && plot(color, x + dx, y + dy)));

	// What it says on the sign. A branch or tag with a long name has only its kind on it.
	function nameOf({ section, offer: { type, name } = {} }) {
		if (!['experimental', 'developer'].includes(section)) return byId('branch-commit').textContent.trim();
		return type === 'pr' ? `PR ${name}` : name && name.length < 15 ? name : { branch: 'Branch', tag: 'Tag' }[type] || 'New';
	}

	// From here on, 0, 0 is the corner of this panel and 1 is one pixel of the picture.
	function enter(side) {
		const { k, p } = scene;
		const { left, top, width, height } = side.getBoundingClientRect();
		ctx.setTransform(k * p, 0, 0, k * p, k * Math.round(left), k * Math.round(top));
		return { left, w: Math.round(width) / p, h: Math.round(height) / p };
	}

	// A strip with a white diamond on every 8 pixels. Either end can be higher, and then it is dark under it.
	function strip(color, from, to, y, left, right) {
		const count = Math.round((to - from) / 8);
		for (let n = 0, x = from; n < count; n += 1) {
			const wide = (n + 1 < count ? from + Math.round((n + 1) * (to - from) / count) : to) - x;
			const up = Math.round(mix(left, right, n / (count - 1)));
			plot('black', x, y - up + 5, wide, Math.max(0, up));
			plot(color, x, y - up, wide, 5);
			stamp(GEM, 'white', x + Math.round(wide / 2) - 3, y - up);
			plot('white', x, y - up, wide, 1, 0.4);
			plot('black', x, y - up + 4, wide, 1, 0.35);
			x += wide;
		}
	}

	// The panel's frame becomes the front of a box, clear of its text. The base sticks out a little.
	function crate({ w, h }, color, share = 1) {
		for (const x of [0, w - 2]) plot(color, x, h * (1 - share), 2, h * share);
		if (share === 1) strip(color, -1, w + 1, h - 4, 0, 0);
	}

	function lid({ w }, color, left = 0, right = left) {
		strip(color, -2, w + 2, -4, left, right);
		const [x, y] = [Math.round(w / 2) - 3, -1 - Math.round((left + right) / 2)];
		plot('black', x, y, 7);
		plot('steel', x + 1, y + 1, 5);
		plot('black', x + 3, y + 3, 1, 2);
	}

	// It stands up behind the box and leans away, so it gets narrower. `inside` comes out between it and the rim.
	function openLid({ w }, color, high, inside) {
		for (let n = 0; n < high; n += 1) {
			const x = -2 + (n >> 2);
			plot(color, x, -6 - n, w - 2 * x, 1);
			if (n > 1 && n < high - 2) plot('black', x + 3, -6 - n, w - 2 * x - 6, 1, n % 4 < 2 ? 0.5 : 0.62);
		}
		plot('black', -1, -5, w + 2, 5);
		inside?.();
		plot(color, -2, -1, w + 4, 2);
		plot('white', -2, -1, w + 4, 1, 0.45);
	}

	// Rods with one black line around all of them
	function rods(...list) {
		for (const line of [1, 0]) {
			for (const [x0, y0, x1, y1, size, color] of list) {
				const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
				for (let n = 0; n <= steps; n += 1) plot(line ? 'black' : color, Math.round(mix(x0, x1, n / steps)) - line, Math.round(mix(y0, y1, n / steps)) - line, size + 2 * line);
			}
		}
	}

	// Seen from the front and a little from above, so its handle goes round and not just up and down.
	function crank({ left, w, h }, percent) {
		const turn = Math.PI * (1.2 + percent / 10);
		const x = Math.floor(Math.min(w - 2, (innerWidth - left) / scene.p - 14));  // A phone has less room beside the panel.
		const y = Math.round(h * 0.54);
		const [endX, endY] = [x + 1 - Math.round(5 * Math.sin(turn)), y - Math.round(12 * Math.cos(turn) - 3 * Math.sin(turn))];
		rods([x - 1, y - 1, x, y, 4, 'muted'], [x + 1, y, endX, endY, 2, 'steel'], [endX + 2, endY, endX + 6, endY, 3, 'pink']);
	}

	// A spring along a curve, with its turns equally far apart. The far halves come first, so that they overlap.
	function coil([a, b, c, d], turns, radius) {
		const at = (t) => [0, 1].map((i) => (1 - t) ** 3 * a[i] + 3 * (1 - t) ** 2 * t * b[i] + 3 * (1 - t) * t * t * c[i] + t ** 3 * d[i]);
		const path = Array.from({ length: 240 }, (_, n) => [at(n / 240), at((n + 1) / 240)])
			.map(([[x, y], [nextX, nextY]]) => [x, y, nextX - x, nextY - y, Math.hypot(nextX - x, nextY - y) || 1]);
		const total = path.reduce((sum, step) => sum + step[4], 0);
		let run = 0;
		const spots = path.map(([x, y, dx, dy, size]) => {
			const turn = (run += size) / total * turns * 2 * Math.PI;
			const [out, along] = [radius * Math.cos(turn) / size, 1.5 * Math.sin(turn) / size];
			return [Math.round(x - dy * out + dx * along) - 1, Math.round(y + dx * out + dy * along) - 1, Math.sin(turn) > 0];
		});
		for (const near of [false, true]) {
			const half = spots.filter((spot) => spot[2] === near);
			half.forEach(([x, y]) => plot('black', x - 1, y - 1, 4));
			half.forEach(([x, y]) => plot(near ? 'steel' : 'muted', x, y, 2));
		}
	}

	// The new version, balanced on the pearl. The board and its letters tip in steps.
	function sign(x, y, tip) {
		ctx.font = `700 ${19 / scene.p}px Outfit, sans-serif`;
		const wide = Math.ceil(ctx.measureText(scene.name).width) + 8;
		const step = (at) => y + Math.round(tip * (at / wide - 0.5));
		x -= wide >> 1;
		for (const [color, out] of [['black', 1], ['blue', 0], ['card', -1]]) {
			for (let n = -out; n < wide + out; n += 1) plot(color, x + n, step(n) - 11 - out, 1, 11 + 2 * out);
		}
		ctx.fillStyle = ink.text;
		[...scene.name].reduce((at, letter) => {
			ctx.fillText(letter, x + at, step(at) - 3);
			return at + ctx.measureText(letter).width;
		}, 4);
	}

	// How long the spring is and how far it leans: Spoink shoots up, whips from side to side and folds in.
	function swing(time, reach) {
		const s = (time - LAUNCH) / 1000;
		const fold = (time - FOLD) / (CLAP - FOLD);
		if (fold >= 0) return [fold < 0.3 ? REST + 5 : mix(REST, -46, fold / 0.7 - 0.43), 0];
		return [s < 0.1 ? mix(-46, REST * 1.3, s * 10) : REST * (1 + 0.3 * Math.exp(-3 * s) * Math.cos(14 * s - 1.4)),
			reach * Math.exp(-1.4 * s) * Math.sin(8 * Math.max(0, s - 0.05))];
	}

	// Spoink or, without sprites, its pearl. Only what is out of the box is to be seen. `y` is where its body ends.
	const seen = () => spoink.naturalWidth && !document.body.classList.contains('ankimon-sprites-hidden');
	function body(x, y, tilt, wink) {
		if (!seen()) {
			for (const [color, out] of [['black', 1], ['pink', 0]]) {
				for (const [half, high] of [[11, 14], [9, 18], [7, 22]]) plot(color, x - half - out, y - 10 - high / 2 - out, 2 * half + 2 * out, high + 2 * out);
			}
			return plot('white', x - 6, y - 17, 4);
		}
		ctx.globalAlpha = 1;
		ctx.scale(-1, 1);  // Turned around, it looks into the page. Its own short spring stays off.
		for (let row = 0; row < 37; row += 1) ctx.drawImage(spoink, 33, 23 + row, 26, 1, -14 - Math.round(x + tilt * (37 - row)), y - 36 + row, 26, 1);
		ctx.scale(-1, 1);
		if (wink) [[3, 17], [-4, 19]].forEach(([eye, down]) => plot('steel', x + eye + Math.round(tilt * (37 - down)), y - 36 + down, 2, 1));
		return undefined;
	}
	function above(draws) {
		ctx.save();
		ctx.beginPath();
		ctx.rect(-500, -500, 2000, 499);
		ctx.clip();  // It comes out of the box, not through its front.
		draws();
		ctx.restore();
	}

	const pop = ({ w }, t) => above(() => {
		const [[long, lean], [longer, leaner]] = [t, t - 90].map((time) => swing(time, Math.min(46, w * 0.4)));
		const foot = Math.round(w / 2);
		const [x, y] = [Math.round(foot + lean), Math.round(-4 - long + Math.min(16, lean * lean / 4 / REST))];
		const tilt = mix(-0.4, 0.4, 0.5 + lean / 48);
		if (long > 0) coil([[foot, 0], [foot, y * 0.6], [x - tilt * 20, y + 14], [x, y]], 5, 5);
		body(x, y, tilt);
		const hop = Math.round(mix(0, 6, (longer - long) / 12));
		sign(Math.round(x + (seen() ? tilt * 37 - 4 : 0) + (leaner - lean) * 0.3), y - (seen() ? 36 : 22) - hop, mix(-8, 8, 0.5 + (lean - leaner) / 32));
	});

	// It rises as far as it can, and that is up to its arms. On a phone that is beside the words of the panel above.
	const peek = ({ w }, t) => above(() => {
		const s = Math.max(0, t - HOME - 200) / 1000;
		const up = s < 0.5 ? mix(0, 32, s * 2) : 28 + 4 * Math.exp(-3 * (s - 0.5)) * Math.cos(9 * (s - 0.5));
		body(Math.round(w * (innerWidth < 536 ? 0.8 : 0.4)), Math.round(36 - up), 0, t >= WINK && t < END);
	});

	function drawInstalling({ age, shown, hop, notes }) {
		const box = enter(offer);
		const high = ([16, 11, 5, 0, 3, 1][age] || 0) + (hop ? hop.high * [0.5, 0.9, 1, 0.8, 0.3, 0][hop.age] : 0);
		const [left, right] = shown <= 40 ? [0, 0] : age & 2 ? [0, 1] : [1, 0];
		crate(box, 'red', Math.min(1, age / 4));
		crank(box, shown);
		lid(box, 'red', high * (hop?.left ?? 1) + left, high * (hop?.right ?? 1) + right);
		notes.forEach((note) => stamp(NOTE, 'blue', Math.round(box.w * note.at) + (note.age >> 2) % 2, -10 - note.age));
	}

	function drawDone({ t, push }) {
		const down = t < CLAP ? mix(0, push, (t - LAUNCH) / 150) : mix(push, 0, (t - CLAP) / 150);
		scroller.style.translate = `0 ${Math.round(down) * scene.p}px`;
		[[offer, 'red', OPEN], [mine, 'pink', LAUNCH]].forEach(([side, color, from], n) => {
			if (n && t < from) return;
			const [box, low] = [enter(side), n && t > AWAY ? (t - AWAY) / 300 : 0];
			if (low > 1) return;
			crate(box, color, 1 - low);
			if (!n) crank(box, 100);
			if (!n && t >= HOME) openLid(box, color, scene.p === 3 ? Math.min(9, (t - HOME) / 40) : 0, () => peek(box, t));  // Without the lid where it would reach the tabs
			else if (t < from || t >= CLAP) lid(box, color, t >= CLAP && t < CLAP + 100 ? 2 : -low * box.h);
			else openLid(box, color, [7, 17, 13][Math.floor((t - from) / 60)] || 14, n ? () => pop(box, t) : null);
			// Dust flies up at both ends of a box that just burst open or shut.
			const age = t - (t < CLAP ? from : CLAP);
			for (let dot = 0; age >= 0 && age < 250 && dot < 8; dot += 1) {
				const far = (dot % 4 + 2) * (1 + age / 50);
				plot('muted', Math.round(dot < 4 ? -far : box.w + far), Math.round(-2 - (dot * 5 % 9) * (0.5 + age / 120)), 2);
			}
			const up = (t - from - 250) / 50;  // All that comes out of the wrong box is a moth.
			if (n || up <= 0) return;
			const [x, y] = [Math.round(box.w / 2 + up * 0.5 + 6 * Math.sin(up / 4)), Math.round(-9 - up - up * up / 90)];
			for (const [color, dx, dy] of [['black', 1, 0], ['black', -1, 0], ['black', 0, 1], ['black', 0, -1], ['steel', 0, 0]]) stamp(MOTH[(up >> 1) % 2], color, x + dx, y + dy);
		});
	}

	function drawFailed({ t, p, k, loose }) {
		const box = enter(offer);
		const [x, y] = [Math.floor(box.w) - 2, Math.round(box.h * 0.54)];
		const badge = offer.querySelector('.px-badge').getBoundingClientRect();
		const foot = badge.width ? Math.round((badge.left - box.left) / p) + 6 : Math.round(box.w * 0.8);
		const low = offer.querySelector('.px-field') ? 11 : 24;  // It never hangs over a control.
		const shut = t >= 2600;
		crate(box, 'red');
		rods([x - 1, y - 1, x, y, 4, 'muted']);
		if (t > 500 && !shut) openLid(box, 'red', Math.round(mix(2, 14, (t - 500) / 400)));
		if (shut) coil([[foot - 18, 1], [foot - 24, 1], [foot - 24, 6], [foot - 24, low]], low / 6, 4);
		else if (t > 1000) {
			// The bare spring comes up, leans out over the edge and bobs twice.
			const [out, over] = [mix(0.65, 1, (t - 1000) / 200), mix(0, 1, (t - 1250) / 250)];
			const bob = 7 * Math.exp((1500 - t) / 600) * Math.sin(Math.max(0, t - 1500) / 90);
			coil([[foot, 0], [foot, -24 * out], [foot - 25 * over, -26 * out], [foot - 24 * over, mix(-34 * out, low - 2 + bob * low / 24, over)]], 9, 4);
		}
		if (t <= 500 || shut) lid(box, 'red', 0, shut ? (t < 2700 ? 6 : 3) : 0);
		if (!loose) return;
		ctx.setTransform(k * p, 0, 0, k * p, k * loose.x, k * loose.y);
		const [dx, dy] = [Math.cos(loose.turn), Math.sin(loose.turn)].map((part) => Math.round(6 * part));
		rods([-dx - 1, -dy - 1, -dx, -dy, 3, 'muted'], [-dx, -dy, dx, dy, 2, 'steel'], [dx - 1, dy, dx + 1, dy, 3, 'pink']);
	}

	// Another tab of Developer has another panel there.
	function look() {
		const open = document.querySelector('.side.offer:not([hidden])');
		if (!open || open === offer) return;
		offer.style.translate = '';
		scene?.watchers?.[0].unobserve(offer);
		offer = open;
		scene?.watchers?.[0].observe(offer);
	}

	function draw() {
		look();
		const { canvas, phase, t } = scene;
		const k = scene.k = Math.ceil(devicePixelRatio);
		const [width, height] = [innerWidth * k, innerHeight * k];
		if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
		// Scrolled down, it stays under the tabs like the panels. Only Spoink gets out.
		canvas.style.clipPath = scroller.scrollTop && (phase !== 'done' || t >= END) ? `inset(${scroller.getBoundingClientRect().top}px 0 0)` : '';
		const style = getComputedStyle(document.documentElement);
		for (const name in COLORS) ink[name] = style.getPropertyValue(COLORS[name]).trim();
		const paint = { experimental: '--type-electric', developer: '--type-poison' }[state.section];
		if (paint) ink.red = style.getPropertyValue(paint).trim();
		canvas.classList.toggle('calm', t >= { done: HOME, failed: 2600 }[phase]);
		scene.p = innerWidth > 950 ? 3 : 2;
		ctx = canvas.getContext('2d');
		ctx.setTransform(1, 0, 0, 1, 0, 0);
		ctx.clearRect(0, 0, width, height);
		ctx.imageSmoothingEnabled = false;
		if (phase === 'installing') drawInstalling(scene);
		else if (phase === 'done') drawDone(scene);
		else if (phase === 'failed') drawFailed(scene);
		else if (['idle', 'checking'].includes(phase)) crank(enter(offer), 0);
	}

	// The further it is, the higher and more often the lid jumps. A note gets out each time. In the end the box jumps too.
	function wind() {
		const { p, percent, shown, notes } = scene;
		const share = shown / 100;
		scene.age += 1;
		scene.shown = Math.min(percent, shown + Math.max(0.5, (percent - shown) / 4));
		scene.notes = notes.filter((note) => (note.age += 1) < 16);
		if (scene.hop && (scene.hop.age += 1) > 5) scene.hop = null;
		if (!scene.hop && (scene.rest -= 1) < 0) {
			const [low, first] = [Math.random() * 0.5, !scene.first];
			scene.hop = { age: 0, high: 2 + Math.round(share * (7 + Math.random() * 4)), left: first ? 1 : low, right: first ? low : 1 };
			Object.assign(scene, { first, rest: mix(16, Math.random() * 3, share) });
			scene.notes.push({ age: 0, at: 0.35 + Math.random() * 0.6 });
		}
		offer.style.translate = share > 0.5 && [1, 2].includes(scene.hop?.age) ? `${scene.first ? -p : 0}px ${-p}px` : '';
	}

	// The crank drops onto the dialogue box, tumbles along it and falls off its end.
	function tumble() {
		const { left, top } = byId('update-dialogue').getBoundingClientRect();
		const [{ p }, panel] = [scene, offer.getBoundingClientRect()];
		const loose = scene.loose ||= { x: Math.round(Math.min(innerWidth - 8 * p, panel.right + 3 * p)), y: Math.round(panel.top) + 24 * p, fall: -4 * p, turn: 1.6 };
		loose.turn -= 0.5;
		loose.x -= Math.round(innerWidth / 200) * p;
		loose.y += loose.fall += p;
		const floor = Math.round(top) - Math.round(3 + 6 * Math.abs(Math.sin(loose.turn))) * p;
		if (loose.x > left - 3 * p && loose.y > floor) Object.assign(loose, { y: floor, fall: loose.fall > 4 * p ? -(loose.fall >> 1) : 0 });
		return loose.y < innerHeight + 60;
	}

	function tick() {
		if (scene.phase === 'installing') wind();
		else if (!modal.classList.contains('hidden')) return run(false);  // It goes on when the pop-up closes.
		else {
			scene.t += TICK;
			const rolling = scene.phase === 'failed' && scene.t > 150 && tumble();
			if (scene.t >= END && !rolling) {
				scene.over = true;
				run(false);
				scroller.style.translate = '';
			}
		}
		draw();
	}

	function run(on = ['installing', 'done', 'failed'].includes(scene.phase) && !scene.over) {
		clearInterval(scene.timer);
		if (on) scene.timer = setInterval(tick, TICK);
	}

	window.updateAnimations['pre-release-crank'] = (next) => {
		const { view, phase, percent } = state = next;
		const late = !scene;
		if (late && ['done', 'failed'].includes(phase)) return;  // Whoever comes back later has missed it.
		if (view !== 'pre-release') {
			if (late) return;
			run(false);
			scene.watchers.forEach((watcher) => watcher.disconnect());
			scroller.removeEventListener('scroll', draw);
			scene.canvas.remove();
			scroller.style.translate = offer.style.translate = '';
			return void (scene = null);
		}
		look();
		if (late) {
			scene = { canvas: Object.assign(document.createElement('canvas'), { className: 'crank-stage', ariaHidden: 'true' }) };
			document.body.append(scene.canvas);
			scene.watchers = [new ResizeObserver(draw), new MutationObserver(() => run()), new MutationObserver(draw)];
			[offer, scroller].forEach((part) => scene.watchers[0].observe(part));
			scene.watchers[1].observe(modal, { attributeFilter: ['class'] });
			[document.documentElement, document.body].forEach((part) => scene.watchers[2].observe(part, { attributeFilter: ['data-theme', 'class'] }));
			scroller.addEventListener('scroll', draw);
		}
		if (scene.phase !== phase) {
			offer.style.translate = scroller.style.translate = '';
			// Without motion, it goes straight to the end.
			Object.assign(scene, { phase, t: still.matches ? 9999 : 0, over: still.matches, loose: null });
			if (phase === 'installing') {
				Object.assign(scene, { age: late || still.matches ? 9 : 0, shown: late ? percent || 0 : 0, percent: 0, rest: 12, notes: [],
					hop: still.matches && { age: 2, high: 4, left: 1, right: 0.2 }, name: nameOf(state) });
			}
			scene.name ||= nameOf(state);
			// Spoink needs room above its box, so the page gives way when it comes out.
			scene.push = Math.max(6, REST + 56 - Math.round(mine.getBoundingClientRect().top / (innerWidth > 950 ? 3 : 2)));
			run();
		}
		if (percent !== null) scene.percent = percent;
		draw();
	};
})();
