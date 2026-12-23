// Developer: there is a bug in this one. A Joltik peeks out from behind the pull request,
// branch or tag. While that installs, it laces it to the installed version with a live
// thread, as far as the progress is, and at the end it lives behind the installed version.
(() => {
	'use strict';
	const PACE = 24;  // Milliseconds for each 4px it runs, so that a jump in the progress is still a run.
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const pair = document.querySelector('.pair');
	let scene = null;

	const line = (points) => `M${points[0].x} ${points[0].y}${points.map(({ x, y }) => `H${x}V${y}`).join('')}`;

	function build(view) {
		const root = document.createElement('div');
		root.className = 'lace';
		root.setAttribute('aria-hidden', 'true');
		root.innerHTML = `<svg>${['pegs', 'thread', 'signal', 'limp'].map((name) => `<path class="lace-${name}"/>`).join('')}</svg>
			<i class="lace-walker"><img src="../../user_files/sprites/front_default/595.png" alt=""></i>`;
		const [pegs, thread, signal, limp] = root.querySelectorAll('path');
		const walker = root.lastChild;
		const bug = walker.firstChild;
		bug.onerror = () => bug.remove();  // Without the picture, a spark spins the thread.
		pair.prepend(root);  // First, so that the panels cover it.
		scene = { view, root, pegs, thread, signal, limp, walker, bug, share: 0, runs: [] };
		scene.observer = new ResizeObserver(() => measure() && (pair.dataset.lace === 'failed' ? fall() : place(scene.share)));
		scene.observer.observe(pair);
		measure();
	}

	function clear() {
		scene?.observer.disconnect();
		scene?.root.remove();
		scene = null;
		delete pair.dataset.lace;
	}

	// Lays the thread on whole pixels: from the offer to the installed version and back,
	// around pegs on both, down the gap. Where the panels stack, the gap runs sideways.
	function measure() {
		const [mine, offer] = [...pair.querySelectorAll('.side')].filter((side) => side.offsetWidth).map((side) => side.getBoundingClientRect());
		const box = pair.getBoundingClientRect();
		const stacked = offer.top >= mine.bottom;
		const left = Math.round(stacked ? mine.left : mine.right);
		const top = Math.round(stacked ? mine.bottom : mine.top);
		const width = Math.round(stacked ? mine.right : offer.left) - left;
		const height = Math.round(stacked ? offer.top : mine.bottom) - top;
		const place = `left: ${left - box.left}px; top: ${top - box.top}px; width: ${width}px; height: ${height}px`;
		if (place === scene.place) return false;
		scene.root.style.cssText = place;

		const [along, across] = stacked ? [width, height] : [height, width];
		const inset = 18;
		const laps = 2 * Math.round((along - 2 * inset) / 46 - 0.5) + 1;  // Odd, to end on the other side.
		const pitch = (along - 2 * inset + 6) / laps;
		const columns = Math.ceil((across - 6) / 4);
		const points = [];
		for (let n = 0; n < laps * (columns + 1); n += 1) {
			const lap = Math.floor(n / (columns + 1));
			const column = n % (columns + 1);
			const gap = Math.min(across - 6, column * 4);
			const a = inset + 2 * Math.round((lap * pitch + (pitch - 6) * column / columns) / 2);
			const b = lap % 2 ? 3 + gap : across - 3 - gap;
			const [x, y] = stacked ? [a, b] : [b, a];
			const last = points[n - 1] || { x, y, length: 0 };
			points.push({ x, y, back: lap % 2, peg: !n || column === columns, length: last.length + Math.abs(x - last.x) + Math.abs(y - last.y) });
		}
		Object.assign(scene, { place, stacked, width, height, points, length: points.at(-1).length });
		scene.pegs.setAttribute('d', points.filter((point) => point.peg).map(({ x, y }) => (stacked
			? `M${x - 4} ${y < 9 ? 2 : height - 2}h14` : `M${x < 9 ? 2 : width - 2} ${y - 4}v14`)).join(''));
		scene.thread.setAttribute('d', line(points));
		scene.root.style.setProperty('--length', `${scene.length}px`);
		return true;
	}

	const pointAt = (share) => Math.round(share * (scene.points.length - 1));

	function look(n) {
		const { x, y, back, length } = scene.points[n];
		const within = (value, size) => Math.max(10, Math.min(size - 10, value));
		return {
			walker: { translate: `${within(x, scene.width)}px ${within(y, scene.height)}px`, scale: back ? '-1 1' : '1 1' },
			thread: { strokeDashoffset: scene.length - length },
		};
	}

	// The point it is at now, also in the middle of a run.
	function reached() {
		const progress = scene.runs[0]?.effect.getComputedTiming().progress;
		const to = pointAt(scene.share);
		return progress == null ? to : scene.from + Math.floor(progress * (to - scene.from));
	}

	function place(share) {
		scene.runs.forEach((run) => run.cancel());
		scene.runs = [];
		scene.share = share;
		const at = pointAt(share);
		Object.assign(scene.thread.style, look(at).thread);
		Object.assign(scene.walker.style, look(still.matches && share < 1 ? 0 : at).walker);
		scene.signal.setAttribute('d', line(scene.points.slice(0, at + 1)));
	}

	function run(share, pace = PACE) {
		const from = reached();
		const to = pointAt(share);
		place(share);
		if (still.matches || to <= from) return;
		scene.from = from;
		// Until it is there, the signal goes as far as the thread did.
		scene.signal.setAttribute('d', line(scene.points.slice(0, from + 1)));
		const frames = scene.points.slice(from, to + 1).map((_, n) => look(from + n));
		scene.runs = ['walker', 'thread'].map((name) => scene[name].animate(
			frames.map((frame) => ({ ...frame[name], easing: 'steps(1, end)' })), { duration: pace * (to - from) }));
		// It can end just after the player left the tab.
		const [walk] = scene.runs;
		walk.onfinish = () => { if (scene?.runs[0] === walk) place(share); };
	}

	// Nothing is connected any more: the thread hangs from its pegs and the Joltik drops.
	function fall() {
		place(reached() / (scene.points.length - 1));
		const { points, stacked, width, height, walker } = scene;
		const spun = points.slice(0, pointAt(scene.share) + 1);
		scene.limp.setAttribute('d', spun.filter((point) => point.peg && (!stacked || point.y < 9)).map(({ x, y }) => {
			const inward = stacked || x < 9 ? 4 : -4;
			return `M${x} ${y - 2}h${inward}v2h${inward}v${stacked ? 14 : 20}`;
		}).join(''));
		const floor = height - (stacked ? 12 : 16);
		walker.style.setProperty('--from', walker.style.translate);
		walker.style.setProperty('--steps', Math.max(1, Math.round((floor - parseInt(walker.style.translate.split(' ')[1], 10)) / 10)));
		Object.assign(walker.style, { translate: `${stacked ? spun.at(-1).x : Math.round(width / 2)}px ${floor}px`, scale: '1 -1' });
	}

	// Out from behind the panel, or back in first when something else is chosen.
	function peek(from, back) {
		if (still.matches) return;
		const away = scene.stacked ? `0 ${from * 28}px` : `${from * 34}px 0`;
		const out = [{ translate: away, easing: 'steps(5)' }, { translate: '0 0' }];
		scene.bug.animate(back ? [{ translate: '0 0', easing: 'steps(5)' }, { translate: away }, ...out] : out, { duration: back ? 900 : 450 });
	}

	window.updateAnimations['developer-wiring'] = ({ view, section, phase, percent, offer }) => {
		if (!['source', 'current'].includes(view) || phase === 'loading') return void clear();
		const fresh = scene?.view !== view;
		if (fresh) {
			clear();
			build(view);
		}
		const before = pair.dataset.lace;
		// Nobody is there while the list is on its way. A pre-release has no name to wait for.
		const now = phase === 'idle' && !offer.name && section !== 'pre-release' ? 'checking' : phase;
		pair.dataset.lace = now;
		if (now === 'installing') {
			if (before !== now) place(fresh ? (percent || 0) / 100 : 0);
			if (percent !== null) run(percent / 100);
		} else if (now === 'done') {
			if (before !== now) run(1, 400 / scene.points.length);
		} else if (now === 'failed') {
			if (before !== now) fall();
		} else {
			place(now === 'same' ? 1 : 0);
			const chosen = `${offer.type} ${offer.name}`;
			if (now !== 'checking' && (before !== now || scene.chosen !== chosen)) peek(now === 'same' ? -1 : 1, before === now);
			scene.chosen = chosen;
		}
	};
})();
