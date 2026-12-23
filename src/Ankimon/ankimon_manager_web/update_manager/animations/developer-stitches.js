/* Developer: a pull request is a patch, so Sewaddle, the Sewing Pokémon, sews it on.
   Each stitch between the two panels is a twelfth of the install, or an eighth where they are low. */
(() => {
	const STITCHES = 12;
	const HOP = 240;
	const BODY = 18;  // From Sewaddle's middle to its feet, in px.
	const BANK = 3;  // The holes are this many pixels of the picture inside a panel.
	const TORN = [[0, 0], [0, 1], [1, 0], [1, 1], [2, 0], [2, 1], [3, 0], [3, 1], [4, 1], [5, 2], [5, 3], [6, 4]];
	const HTML = `<svg shape-rendering="crispEdges">
		<pattern id="seam-yarn" width="4" height="4" patternUnits="userSpaceOnUse"><path class="yarn" d="M0 0h4v4h-4z"/><path class="twist" d="M0 0h1v1h-1zM1 1h1v1h-1zM2 2h1v1h-1zM3 3h1v1h-1z"/></pattern>
		<path class="holes"/>${'<path class="under"/><path class="over"/>'.repeat(STITCHES / 2)}<path class="bow" d="M0 0h3v1h-3zM6 0h3v1h-3zM0 1h1v1h-1zM3 1h1v1h-1zM5 1h1v1h-1zM8 1h1v1h-1zM0 2h1v1h-1zM3 2h3v1h-3zM8 2h1v1h-1zM0 3h3v1h-3zM4 3h1v1h-1zM6 3h3v1h-3zM2 4h1v1h-1zM6 4h1v1h-1zM1 5h1v1h-1zM7 5h1v1h-1z"/></svg>
		<span class="tailor right"><img src="../../user_files/sprites/front_default/540.png" alt=""><svg class="needle" viewBox="0 0 12 9" shape-rendering="crispEdges">
		<path d="M9 0h2v1h-2zM8 1h1v1h-1zM11 1h1v1h-1zM8 2h1v1h-1zM10 2h2v1h-2zM6 3h5v1h-5zM5 4h4v1h-4zM4 5h3v1h-3zM2 6h3v1h-3zM1 7h2v1h-2zM0 8h1v1h-1z"/></svg></span>`;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const pair = document.querySelector('.pair');
	let seam = null;

	// All is planned from top to bottom. Where the panels stack, it runs from left to right.
	const turned = (across, along) => (seam.stacked ? [along, across] : [across, along]);
	const cell = (across, along) => `M${turned(across, along)}h1v1h-1z`;
	const stitches = () => (seam.size < 140 ? 8 : STITCHES);
	const sew = () => { seam.count = Math.floor(seam.reached * stitches() / 100); };
	// The thread goes nearly straight over the gap, then back under the panels to the next hole.
	const hole = (index) => 3 + Math.round((Math.floor(index / 2) + index % 2 / 4) * (seam.size - 48) / seam.unit * 2 / stitches());

	function stitch(index) {
		const { width, phase } = seam;
		const [from, to, back] = [hole(index), hole(index + 1), index % 2];
		if (phase === 'failed') {  // The thread has snapped, and its ends hang down.
			return back ? '' : TORN.map(([depth, drop]) => cell(depth, from + drop) + cell(width - 1 - depth, to + drop)).join('');
		}
		return [...Array(width).keys()].map((step) => {
			const across = back ? width - 1 - step : step;
			const along = from + Math.round((to - from) * step / (width - 1));
			if (back) return step < BANK || step >= width - BANK ? '' : cell(across, along + 1);
			return cell(across, along) + cell(across, along + 1);
		}).join('');
	}

	// Measures the gap between the panels. A pixel here is as large as the arrow's.
	function measure() {
		const box = pair.getBoundingClientRect();
		const [own, offer] = [...pair.querySelectorAll('.side')].filter((side) => side.offsetWidth).map((side) => side.getBoundingClientRect());
		const stacked = offer.top >= own.bottom;
		const unit = pair.querySelector('.pair-arrow').offsetWidth / 9;
		const [start, end] = (stacked ? [own.bottom, offer.top] : [own.right, offer.left]).map(Math.round);
		const gap = end - start;
		const width = Math.round(gap / unit) + 2 * BANK;
		const edge = Math.round((width * unit - gap) / 2);
		const [left, top] = stacked ? [Math.round(own.left), start - edge] : [start - edge, Math.round(own.top)];
		const style = `left:${left - box.left}px;top:${top - box.top}px;--unit:${unit}px`;
		const size = Math.round(stacked ? own.width : own.height);
		if (seam.style === style && seam.size === size) return false;
		Object.assign(seam, { style, stacked, unit, size, gap, width, edge });
		seam.root.style.cssText = style;
		return true;
	}

	function draw() {
		const { root, threads, count, width, unit, size } = seam;
		const [w, h] = turned(width, Math.floor(size / unit));
		root.firstChild.setAttribute('viewBox', `0 0 ${w} ${h}`);
		root.firstChild.style.cssText = `width:${w * unit}px;height:${h * unit}px`;
		threads.forEach((path, index) => path.setAttribute('d', index < count ? stitch(index) : ''));
		root.querySelector('.holes').setAttribute('d', threads.slice(0, stitches()).map((path, index) => cell(index % 2 ? width - 1 : 0, hole(index))).join(''));
		const [x, y] = turned(0, hole(stitches()));
		root.querySelector('.bow').setAttribute('transform', `translate(${x - 2} ${y - 1})`);
	}

	// Where Sewaddle's middle goes. It stays off the text in the panels.
	function home() {
		const { phase, stacked, size, unit, count, edge, gap } = seam;
		const middle = edge + gap / 2;
		if (phase === 'idle') return turned(middle, stacked ? BODY + 3 : Math.round((size - 9 * unit) / 2) - BODY + 2);  // On the arrow
		if (phase !== 'installing' || still.matches) return turned(middle, size - BODY);
		const inset = stacked ? 8 : 2;
		return turned(edge + (count % 2 ? gap - inset : inset), Math.max(BODY, hole(count) * unit));
	}

	function move(lift) {
		const { tailor, unit, at } = seam;
		const [x, y] = seam.at = home();
		tailor.style.translate = `${x}px ${y}px`;
		if (!at || still.matches) return;
		if (x !== at[0]) tailor.classList.toggle('right', x > at[0]);
		tailor.animate([0, 0.7, 1, 0.7, 0].map((height, frame) => ({
			translate: [x, y].map((to, axis) => `${Math.round(at[axis] + (to - at[axis]) * frame / 4 - axis * height * lift * unit)}px`).join(' '),
			easing: 'step-start',
		})), HOP);
	}

	function build() {
		const root = document.createElement('div');
		root.className = 'seam';
		root.setAttribute('aria-hidden', 'true');
		root.innerHTML = HTML;
		// Without its picture, a needle does the work alone.
		root.querySelector('img').addEventListener('error', () => root.classList.add('plain'));
		pair.append(root);
		const [under, over] = ['.under', '.over'].map((name) => root.querySelectorAll(name));
		seam = { root, tailor: root.querySelector('.tailor'), threads: [...under].flatMap((path, index) => [over[index], path]) };
		seam.watcher = new ResizeObserver(() => {
			if (!measure()) return;
			sew();
			draw();
			seam.at = null;  // The window changed, so this is no hop.
			move();
		});
		seam.watcher.observe(pair);
	}

	function clear() {
		seam?.watcher.disconnect();
		seam?.root.remove();
		seam = null;
		pair.classList.remove('sewing');
	}

	window.updateAnimations['developer-stitches'] = ({ view, section, phase, percent, offer }) => {
		const busy = ['installing', 'done', 'failed'].includes(phase);
		if (!['source', 'current'].includes(view) || !(busy || phase === 'idle')) return clear();
		if (!seam) build();
		const before = { ...seam };
		// After a failure only the bar still knows how far it got.
		const reached = phase === 'done' ? 100 : phase === 'failed' ? document.querySelector('#update-progress progress').value : percent || 0;
		const moved = measure();
		Object.assign(seam, { phase, reached: busy ? reached : 0, name: `${offer.type} ${offer.name}` });
		sew();
		Object.assign(seam.root.dataset, { phase, section });
		pair.classList.toggle('sewing', phase === 'installing' || phase === 'done');
		if (!moved && ['phase', 'count', 'name'].every((key) => seam[key] === before[key])) return;
		draw();
		move(phase === 'failed' ? 0 : 3);
		if (still.matches || phase !== 'installing' || !(seam.count > before.count)) return;
		const ahead = seam.count % 2;
		const unsewn = seam.stacked ? (ahead ? '0 0 100%' : '100% 0 0') : (ahead ? '0 100% 0 0' : '0 0 0 100%');
		seam.threads[seam.count - 1].animate([{ clipPath: `inset(${unsewn})` }, { clipPath: 'inset(0)' }], { duration: HOP, easing: 'steps(4, start)' });
	};
})();
