/* Sprites: both panels are pages of a photo album. A check turns your prints over
   one by one to read their backs. Each picture that has been downloaded leaves the
   right page and slips into its mount on yours, from first to last. */
(() => {
	'use strict';

	const SLOTS = 4;  // The stylesheet shows as many as the panel has room for.
	const PAW = 'M4 0h2v2H4zM1 2h2v2H1zM7 2h2v2H7zM4 3h2v1h1v1h1v3H2V5h1V4h1z';
	const BAG = 'M3 0h4v1h1v1h2v6H0V2h2V1h1zM3 1v1h4V1zM4 4v2h2V4z';
	const svg = (width, height, body) => `<svg viewBox="0 0 ${width} ${height}" shape-rendering="crispEdges">${body}</svg>`;
	const FRONT = svg(14, 16, `<path class="paper" d="M0 0h14v16H0z"/><path class="sky" d="M1 1h12v11H1z"/>
		<g transform="translate(2 3)" fill-rule="evenodd"><path class="paw" d="${PAW}"/><path class="bag" d="${BAG}"/></g>`);
	const BACK = svg(14, 16, '<path class="paper" d="M0 0h14v16H0z"/><path class="ink" d="M2 3h7v1H2zM2 6h10v1H2zM2 9h8v1H2zM2 12h4v1H2z"/>');
	const MOUNT = svg(16, 18, '<path class="ink" d="M0 0h4v1H1v3H0zM12 0h4v4h-1V1h-3zM0 14h1v3h3v1H0zM15 14h1v4h-4v-1h3z"/>');
	const SLOT = `<i class="album-slot">${MOUNT}<span class="album-print"><b>${FRONT}</b><b>${BACK}</b></span><span class="album-print over"><b>${FRONT}</b></span></i>`;
	const still = matchMedia('(prefers-reduced-motion: reduce)');

	let pages = null;  // Yours and the latest
	let work = null;   // The files of this update, in the order they are downloaded
	let phase = '';

	const build = () => ['your-sprites-title', 'new-sprites-title'].map((title) => {
		const page = document.createElement('div');
		page.className = 'album';
		page.setAttribute('aria-hidden', 'true');
		page.innerHTML = SLOT.repeat(SLOTS);
		document.getElementById(title).closest('.side').append(page);
		return page;
	});

	// Every step is a whole pixel of the print.
	const steps = (print, stops, duration, delay = 0) => {
		const pixel = print.closest('.album-slot').offsetWidth / 16;
		if (still.matches || !pixel || print.getAnimations().length) return;
		print.animate(stops.map((y) => ({ translate: `0 ${Math.round(y / pixel) * pixel}px`, visibility: 'visible', easing: 'step-end' })),
			{ duration, delay, fill: 'backwards' });
	};
	const slide = (print, from, to, delay) => steps(print, [0, 1, 2, 3, 4, 5, 6, 6].map((n) => from + (to - from) * n / 6), 300, delay);

	window.updateAnimations['sprites-album'] = ({ view, phase: next, percent, files }) => {
		if (view !== 'sprites') {
			pages?.forEach((page) => page.remove());
			pages = work = null;
			phase = '';
			return;
		}
		pages ||= build();
		const before = phase;
		phase = next;
		const failed = phase === 'failed';
		// The page forgets the files when the work ends, but the album still shows them.
		if (files && work?.files !== files) {
			const list = ['added', 'modified', 'deleted'].flatMap((kind) => (files[kind] || []).map((path) => ({ kind, path: String(path) })));
			work = list.length ? { files, list, done: 0 } : null;
		} else if (!files && !failed && phase !== 'done') work = null;

		const [yours, latest] = pages;
		const seen = [...yours.children].filter((slot) => slot.offsetTop === yours.children[0].offsetTop).length;
		const total = work?.list.length || 0;
		const used = Math.min(seen, total);
		const first = (slot) => Math.ceil(slot * total / used);
		const was = work?.done;
		if (phase === 'done' && work) work.done = total;
		// The updater ends its downloads at 95%.
		if (phase === 'installing' && work) work.done = Math.min(total, Math.round((percent || 0) / 95 * total));
		const done = work?.done || 0;
		latest.hidden = !work;

		// On a narrow window your page is above the other, so prints come from below.
		const below = getComputedStyle(yours).flexWrap === 'wrap-reverse';
		const above = (page) => -(page.children[0].offsetTop + page.children[0].offsetHeight);
		const entry = below ? yours.clientHeight - yours.children[0].offsetTop : above(yours);

		[...yours.children].forEach((mine, slot) => {
			const theirs = latest.children[slot];
			const file = slot < used ? work.list[first(slot)] : null;
			const got = Boolean(file) && done > first(slot);
			const removed = file?.kind === 'deleted';
			const stuck = failed && Boolean(file) && slot === Math.floor(done * used / total);
			const over = mine.querySelector('.over');
			// The old print stays underneath until the first new one lies on it.
			const landed = over.classList.contains('on') && (mine.dataset.under === 'new' || !over.getAnimations().length);
			let under = 'new';
			if (file && !(got && landed)) under = file.kind === 'added' ? 'empty' : 'old';
			if (got && removed) under = 'empty';
			mine.dataset.under = under;
			theirs.dataset.under = !file || removed || done >= first(slot + 1) ? 'empty' : 'new';
			[mine, theirs].forEach((side) => side.classList.toggle('item', Boolean(file?.path.startsWith('items/'))));
			mine.classList.toggle('removed', removed);
			mine.classList.toggle('turned', phase === 'checking' && slot === Math.min(seen - 1, Math.floor((percent || 0) / 100 * seen)));
			over.classList.toggle('on', (got || stuck) && !removed);
			over.classList.toggle('stuck', stuck);
			const pixel = mine.offsetWidth / 16;
			over.style.translate = stuck ? `0 ${Math.round(entry * 0.3 / pixel) * pixel}px` : '';

			if (before === 'checking' && phase === 'idle' && file && !removed) slide(theirs.querySelector('.album-print'), above(latest), 0, slot * 90);
			if (done > was && file && slot === Math.floor((done - 1) * used / total)) {
				if (!removed) slide(theirs.querySelector('.over'), 0, above(latest));
				slide(over, removed ? 0 : entry, removed ? above(yours) : 0, removed ? 0 : 100);
			}
			// All there: the prints hop once, one after another.
			if ((before === 'installing' && phase === 'done') || (before === 'checking' && phase === 'same')) {
				steps(mine, [0, -2 * pixel, -3 * pixel, -2 * pixel, 0], 300, 520 + slot * 100);
			}
		});
		yours.classList.toggle('receiving', phase === 'installing');
	};
})();
