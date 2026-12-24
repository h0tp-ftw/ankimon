/* Developer: the tape around a test area. Unreleased code comes fenced off, and
   installing it moves the tape around the player's own panel, because from then
   on the test runs there. The percentage is how much of the tape has moved. */
(() => {
	'use strict';
	const pair = document.querySelector('.pair');
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	// Longer titles and other window sizes give the tape another way round.
	const resize = new ResizeObserver(() => draw(true));
	let svg = null;
	let state = null;
	let route = {};

	const part = (selector) => svg.querySelector(selector);
	const shown = (selector) => [...pair.querySelectorAll(selector)].find((element) => element.offsetWidth);

	function build() {
		// A pixel of the picture is two on the screen, so each row starts two further.
		const stripes = Array.from({ length: 12 }, (_, row) => `M${row * 2} ${row * 2}h12v2h-12zm-24 0h12v2h-12z`).join('');
		pair.insertAdjacentHTML('beforeend', `<svg class="test-tape" aria-hidden="true" shape-rendering="crispEdges">
			<pattern id="tape-stripes" width="24" height="24" patternUnits="userSpaceOnUse">
				<path class="tape-dark" d="M0 0h24v24H0z"/><path class="tape-light" d="${stripes}"/>
			</pattern>
			<path class="tape tape-old"/><path class="tape tape-new"/>
			${'<g class="tape-post"><path d="M-3-5h6v2h2v6h-2v2h-6v-2h-2v-6h2z"/><path class="tape-hole" d="M-1-1h2v2h-2z"/></g>'.repeat(8)}
			<g class="tape-roll">
				<path class="tape-light" d="M-5-9h10v2h2v2h2v10h-2v2h-2v2h-10v-2h-2v-2h-2v-10h2v-2h2z"/>
				<path class="tape-dark" d="M-3-5h6v2h2v6h-2v2h-6v-2h-2v-6h2zM-5-9h4v2h-4zM-7-7h4v2h-4zM1 7h4v2h-4zM3 5h4v2h-4z"/>
				<path class="tape-hole" d="M-3-3h6v6h-6z"/>
			</g>
		</svg>`);
		svg = pair.lastElementChild;
	}

	// One way for the tape: around the offer, over the gap and around the player's
	// panel. It covers the frames and stays clear of the text inside them.
	function measure() {
		const home = pair.getBoundingClientRect();
		const [mine, offer] = ['.side:not(.offer)', '.side.offer'].map((selector) => {
			const box = shown(selector).getBoundingClientRect();
			return {
				left: Math.round(box.left - home.left) - 1, right: Math.round(box.right - home.left) + 1,
				top: Math.round(box.top - home.top) - 1, bottom: Math.round(box.bottom - home.top) + 1,
			};
		});
		// Panels above each other meet at the left edge, panels side by side at the top.
		const corners = ({ left, top, right, bottom }) => offer.top > mine.bottom
			? [[left, bottom], [left, top], [right, top], [right, bottom], [left, bottom]]
			: [[right, top], [left, top], [left, bottom], [right, bottom], [right, top]];
		const around = corners(offer);
		const points = [...around.slice(1), around[1], ...corners(mine)];
		let length = 0;
		const at = points.map(([x, y], index) => {
			const [fromX, fromY] = points[index - 1] || [x, y];
			return length += Math.abs(x - fromX) + Math.abs(y - fromY);
		});
		return { points, at, length, offerEnd: at[4], mineStart: at[5], d: `M${points.map((point) => point.join(' ')).join('L')}` };
	}

	function draw(moved) {
		if (!shown('.side.offer')) return;
		const last = route.d;
		route = measure();
		// The first call of the observer comes with nothing new to measure.
		if (moved && route.d === last) return;
		const { points, at, length, offerEnd, mineStart, d } = route;
		const { phase, percent, fresh, old } = state;
		const working = phase === 'installing' && !still.matches && (fresh || old);
		const share = phase === 'done' ? 1 : working ? (percent || 0) / 100 : 0;
		const tail = Math.round(share * mineStart);
		const head = Math.round(offerEnd + share * (length - offerEnd));
		svg.classList.toggle('at-once', moved);
		svg.classList.toggle('working', working);
		svg.classList.toggle('failed', phase === 'failed');
		const lay = (selector, from, to) => {
			part(selector).setAttribute('d', d);
			part(selector).style.strokeDasharray = `0 ${from} ${Math.max(0, to - from)} ${length}`;
		};
		lay('.tape-new', tail, fresh ? head : tail);
		lay('.tape-old', Math.max(head, mineStart), old ? length : 0);
		part('.tape-roll').style.offsetPath = `path("${d}")`;
		part('.tape-roll').style.offsetDistance = `${head}px`;
		svg.querySelectorAll('.tape-post').forEach((post, index) => {
			const corner = index + 1;
			post.setAttribute('transform', `translate(${points[corner].join(' ')})`);
			post.classList.toggle('up', fresh && at[corner] >= tail && at[corner] <= head);
		});
	}

	window.updateAnimations['developer-tape'] = (next) => {
		if (!['source', 'current'].includes(next.view)) {
			resize.disconnect();
			svg?.remove();
			svg = state = null;
			return;
		}
		if (!svg) build();
		const before = state || {};
		const badge = shown('.side.offer .px-badge');
		state = {
			...next,
			// The page knows what counts as unreleased. Nothing newer means nothing to fence off.
			fresh: badge?.textContent === 'Unreleased' && next.phase !== 'same',
			// Tape from an earlier test: what is installed now isn't a release either.
			old: /^(PR|Branch|Pre-release|Git)/.test(document.getElementById('installed-version').textContent),
		};
		// The tape of a view that was just opened is new, even if it goes the same way round.
		if (before.view !== next.view) route = {};
		draw(before.view !== next.view);
		resize.observe(pair);
		// Another choice gets a tape of its own.
		if (state.fresh && next.phase === 'idle' && next.view === before.view && next.offer.name !== before.offer.name && !still.matches) {
			part('.tape-new').animate([{ strokeDasharray: `0 0 0 ${route.length}` }, {}], { duration: 500, easing: 'steps(10)' });
		}
	};
})();
