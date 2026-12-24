// Developer installs code that nobody may have read yet. The two panels are a diff,
// old on the left and new on the right, so the gap between them is where its signs
// go. While something installs, the arrow falls apart into minus signs. They are
// asleep, and the progress wakes them one by one: the lid of an eye that opens is
// the stroke that makes a plus. If the install fails, they all nod off again.
(() => {
	'use strict';
	const VIEWS = ['source', 'current'];
	const SIGNS = 4;
	const EYE = 'M4 4h3v3h-3z';
	const LASH = '<path class="sign-lash" d="M4 5h3v1h-3z"/>';
	// 11 by 11 pixels. The strokes start behind the bar and move out of it.
	const SIGN = `<svg class="sign" viewBox="0 0 11 11" shape-rendering="crispEdges" focusable="false">
		<path class="sign-foot" d="${EYE}"/><path class="sign-brow" d="M3 4h5v1h-5z"/><path class="sign-cheek" d="M3 6h5v1h-5z"/>
		<path class="sign-bar" d="M0 4h11v3h-11z"/>
		<g class="sign-eye"><path class="sign-white" d="${EYE}"/><path class="sign-pupil" d="M5 5h1v1h-1z"/>
			<g class="sign-blink"><path d="${EYE}"/>${LASH}</g></g>
		<path class="sign-lid" d="${EYE}"/>${LASH}</svg>`;
	let lastOffer = '';

	window.updateAnimations['developer-signs'] = ({ view, phase, percent, offer }) => {
		const arrow = document.getElementById('pair-arrow');
		const alive = arrow.classList.contains('alive');
		if (!VIEWS.includes(view)) {
			if (alive) arrow.replaceChildren();
			arrow.classList.remove('alive');
			delete arrow.dataset.signs;
			lastOffer = '';
			return;
		}
		if (!alive) {
			arrow.innerHTML = SIGN.repeat(SIGNS);
			[...arrow.children].forEach((sign, index) => sign.style.setProperty('--place', index - (SIGNS - 1) / 2));
			arrow.classList.add('alive');
		}

		const apart = ['installing', 'done', 'failed'].includes(phase);
		if (apart) arrow.dataset.signs = phase;
		else delete arrow.dataset.signs;
		[...arrow.children].forEach((sign, index) => {
			// Every sign has an equal part of the work. This is how much of its own is done.
			const part = phase === 'done' ? 1 : phase === 'installing' ? (percent || 0) * SIGNS / 100 - index : -1;
			sign.dataset.eye = part < 0.5 ? 'shut' : part < 1 ? 'half' : 'open';
			sign.classList.toggle('stirs', part >= 0 && part < 1);
		});

		// The arrow is one of them: it opens an eye for whatever is chosen on the right.
		const chosen = offer.name && `${view} ${offer.type} ${offer.name}`;
		const [eye] = arrow.children;
		if (phase !== 'idle' || chosen !== lastOffer) eye.classList.remove('peeks');
		if (phase === 'idle' && chosen && chosen !== lastOffer) {
			eye.getBoundingClientRect();  // So that the animation starts again.
			eye.classList.add('peeks');
		}
		lastOffer = chosen;
	};
})();
