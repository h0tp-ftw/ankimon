// Experimental: installing is a trade over a link cable. The Pokémon beside the
// installed version is that version. Its ball goes over to the other side while the
// new one comes across, both as far as the install is. The trade ends in the panel
// that says what is installed, because that is where the new version ends up.
(() => {
	'use strict';
	// Porygon, Porygon2 and Porygon-Z: whoever has the newest release has Porygon-Z,
	// the one with the most new tricks and the most quirks, like Experimental itself.
	const FAMILY = [137, 233, 474];
	const STEPS = 20;  // Must match section_animation.css.
	const BALL = `<svg class="trade-ball" viewBox="0 0 11 11" shape-rendering="crispEdges">
		<path class="outline" d="M3 0h5v1h1v1h1v1h1v5h-1v1h-1v1h-1v1h-5v-1h-1v-1h-1v-1h-1v-5h1v-1h1v-1h1z"/>
		<path class="top" d="M3 1h5v1h1v1h1v2h-3v-1h-3v1h-3v-2h1v-1h1z"/>
		<path class="white" d="M3 2h2v1h-1v1h-1zM1 6h3v1h3v-1h3v2h-1v1h-1v1h-5v-1h-1v-1h-1zM5 5h1v1h-1z"/></svg>`;
	let trade = null;
	let newest = '';
	const pairs = {};  // One for each section that it plays in
	let offered = '';

	window.updateAnimations['experimental-trade'] = ({ view, phase, percent, installed, offer, section }) => {
		const main = section === 'pre-release';
		if (main) offer = { name: section };  // It has no number, and is always the newest.
		if (view !== 'experimental' || phase === 'loading' || !offer.name) {
			trade?.remove();
			trade = null;
			return;
		}
		const working = phase === 'installing';
		const settled = !working && phase !== 'done';
		const older = !main && !document.getElementById('release-badge').classList.contains('hidden');
		// The picker opens on the newest release, also when a newer one came out since.
		if (!main && (!newest || (phase === 'idle' && !older && installed === newest))) newest = offer.name;
		// What is traded for what stays as it was when the install began.
		if (settled || !pairs[section]) {
			const mine = (main ? phase === 'same' : installed === newest) ? 2 : 1;
			pairs[section] = [mine, Math.min(2, mine + (older ? -1 : 1))];
		}
		if (!trade) {
			trade = document.createElement('div');
			trade.setAttribute('aria-hidden', 'true');
			trade.innerHTML = `<div class="trade-mon"><img alt=""></div><div class="trade-cable"><i class="trade-lane">${BALL}</i><i class="trade-lane">${BALL}</i></div>`;
			// First, so that every text and control is painted over it.
			document.querySelector('.pair').prepend(trade);
			// Sprites may not be downloaded yet. The trade goes on without them.
			const picture = trade.querySelector('img');
			picture.onerror = () => { picture.hidden = true; };
			picture.onload = () => { picture.hidden = false; };
			offered = '';
			// The player comes back to a trade that is on its way.
			trade.className = `trade${working ? ' late' : ''}`;
		} else if (!working) trade.classList.remove('late');

		const picture = trade.querySelector('img');
		const source = `../../user_files/sprites/front_default/${FAMILY[pairs[section][phase === 'done' ? 1 : 0]]}.png`;
		if (picture.getAttribute('src') !== source) picture.src = source;
		// A failed trade rolls back from where it was.
		if (phase !== 'failed') {
			const step = phase === 'done' ? STEPS : Math.round((percent || 0) / 100 * STEPS);
			trade.style.setProperty('--step-now', step);
			trade.style.setProperty('--turn', Math.floor(step / 4));
		}
		Object.assign(trade.dataset, { phase, section });
		// One hop when the tab opens or another version is chosen.
		if (settled && offered !== offer.name && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
			picture.animate({ translate: ['0 0', '0 -4px', '0 0'] }, { duration: 320, easing: 'steps(4)' });
		}
		offered = offer.name;
	};
})();
