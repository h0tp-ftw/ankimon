// Experimental brings the new things first, sometimes with a bug in them. So an
// install grows an apple in the Installed panel, and the apple is an Applin.
// Without its picture it is a drawn apple, and there is a worm in it.
(() => {
	'use strict';
	// How far it is out of the ground, in pixels of its picture. The soil hides the lowest five.
	const LEAVES = 11, HIDING = 18, RIPE = 39, OUT = 41;
	const PICTURE = '../../user_files/sprites/front_default/840.png';
	const LEAF = `<path class="edge" d="M3 0h3v1h2v1h1v1h1v1h1v2h1v4h1v2h-4v-1h-2v-1h-1v-1h-1v-1h-1v-1h-1v-3h-1v-3h1z"/>
		<path d="M3 1h3v1h2v1h1v1h1v2h1v3h-1v-1h-1v-1h-1v-2h-1v-1h-1v-1h-1v1h1v2h1v1h1v1h1v1h1v1h1v-1h1v2h-3v-1h-2v-1h-1v-1h-1v-1h-1v-3h-1z"/>`;
	const DRAWN = `<svg class="sprout-drawn" viewBox="0 0 27 39" shape-rendering="crispEdges">
		<g class="sprout-leaf">${LEAF}<g transform="matrix(-1 0 0 1 27 0)">${LEAF}</g></g>
		<g class="sprout-worm"><path class="edge" d="M12 1h3v1h1v1h1v4h-1v7h-5v-7h-1v-4h1v-1h1z"/><path d="M12 2h3v1h1v4h-1v7h-3v-7h-1v-4h1z"/>
			<path class="ring" d="M12 8h3v1h-3zM12 11h3v1h-3z"/><path class="eyes" d="M12 4h1v2h-1zM14 4h1v2h-1z"/><path class="lids" d="M12 4h3v1h-3z"/></g>
		<path class="edge" d="M5 12h6v1h5v-1h6v1h2v1h1v1h1v2h1v10h-1v3h-1v2h-1v2h-1v1h-1v1h-1v1h-1v1h-5v-1h-3v1h-5v-1h-1v-1h-1v-1h-1v-1h-1v-2h-1v-2h-1v-3h-1v-10h1v-2h1v-1h1v-1h2z"/>
		<path class="shade" d="M5 13h17v1h2v1h1v2h1v10h-1v3h-1v2h-1v2h-1v1h-1v1h-1v1h-5v-1h-3v1h-5v-1h-1v-1h-1v-1h-1v-2h-1v-2h-1v-3h-1v-10h1v-2h1v-1h2z"/>
		<path d="M5 13h5v1h1v1h5v-1h1v-1h5v2h1v1h1v4h1v4h-1v4h-1v1h-1v2h-1v1h-1v1h-2v1h-2v1h-8v-1h-3v-1h-1v-1h-1v-2h-1v-3h-1v-10h1v-2h1v-1h2z"/>
		<path class="shine" d="M6 16h3v1h1v3h-1v1h-3v-1h-1v-3h1z"/><path class="stem" d="M12 9h1v1h1v4h-1v-4h-1z"/>
	</svg>`;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const byId = (id) => document.getElementById(id);
	let plot = null;
	let watchers = [];
	let out = 0;
	let last = {};

	function watch(Observer, react, element, options) {
		const observer = new Observer(react);
		observer.observe(element, options);
		watchers.push(observer);
	}

	function clear() {
		watchers.forEach((observer) => observer.disconnect());
		watchers = [];
		plot?.remove();
		plot = null;
		last = {};
	}

	function plant() {
		const bed = document.createElement('div');
		bed.className = 'sprout';
		bed.setAttribute('aria-hidden', 'true');
		bed.innerHTML = `<div class="sprout-hole"><i class="sprout-apple">${DRAWN}</i></div>
			<svg class="sprout-soil" viewBox="0 0 39 7" shape-rendering="crispEdges">
				<path d="M9 0h6v1h4v-1h7v1h5v1h3v1h2v1h2v1h1v2h-39v-2h1v-1h2v-1h2v-1h4z"/>
				<path d="M9 1h6v1h4v-1h7v1h5v1h3v1h2v1h2v2h-37v-2h2v-1h2v-1h4z"/>
				<path d="M8 4h2v1h-2zM16 3h1v1h-1zM22 5h3v1h-3zM29 4h2v1h-2zM13 5h1v1h-1z"/>
			</svg>`;
		const picture = new Image();
		picture.onload = () => bed.classList.add('ready');
		picture.onerror = () => bed.classList.add('missing');
		picture.src = PICTURE;
		plot = bed;
		out = 0;
		const panel = byId('installed-version').parentElement;
		panel.append(bed);
		// The panel gets higher when the text makes room, so this watches what is only as wide.
		watch(ResizeObserver, makeRoom, byId('update-dialogue'));
	}

	// A long version or date comes first: the apple gets smaller for it. If the text is still
	// in the way, it takes another line or ends earlier.
	function makeRoom() {
		const range = document.createRange();
		const covers = (id) => {
			range.selectNodeContents(byId(id));
			const text = range.getBoundingClientRect();
			const own = plot.getBoundingClientRect();
			return text.right > own.left && text.bottom > own.top;
		};
		['big', 'small', 'tight'].some((room) => {
			plot.dataset.room = room;
			return !['installed-version', 'installed-from'].some(covers);
		});
	}

	// The end of an install opens a pop-up over the page. The apple waits behind it,
	// so that the player sees what comes next.
	function afterPopup(act) {
		const bed = plot;
		const popup = byId('update-modal');
		const look = () => {
			if (!act || plot !== bed || !popup.classList.contains('hidden')) return;
			act();
			act = null;
		};
		watch(MutationObserver, look, popup, { attributeFilter: ['class'] });
		queueMicrotask(look);
	}

	// Up or down, one pixel of the picture at a time.
	function move(to, hop = 0) {
		const apple = plot.querySelector('.sprout-apple');
		const at = (rows, steps = 1) => ({ translate: `0 calc(var(--px) * ${-rows})`, easing: `steps(${steps})` });
		const way = Math.abs(to - out) + hop;
		apple.getAnimations().filter((one) => one.id === 'move').forEach((one) => one.cancel());
		apple.style.translate = at(to).translate;
		if (way && !still.matches) {
			apple.animate([at(out, way), ...(hop ? [at(to + hop, hop)] : []), at(to)], { id: 'move', duration: Math.min(600, 40 * (way + hop)) });
		}
		out = to;
	}

	window.updateAnimations['experimental-apple'] = ({ view, phase, percent, offer, section }) => {
		if (section === 'pre-release') offer = { name: section };  // It has no number, and is always the same one.
		if (view !== 'experimental' || phase === 'loading' || !offer.name) return clear();
		if (phase === 'checking' && plot) return;
		if (!plot) {
			plant();
			// Its line gets longer once a pre-release is installed.
			if (section === 'pre-release') watch(MutationObserver, makeRoom, byId('installed-from'), { childList: true, characterData: true, subtree: true });
		}
		makeRoom();
		const { phase: before, name } = last;
		last = { phase, name: offer.name };
		if (phase === 'done' || phase === 'failed') {
			if (phase === before) return;
			plot.dataset.phase = 'waiting';
			afterPopup(() => {
				plot.dataset.phase = phase;
				if (phase === 'done') move(OUT, 5);
				else move(HIDING);
			});
			return;
		}
		plot.dataset.phase = phase;
		if (phase === 'installing') {
			if (phase !== before || percent !== null) move(LEAVES + Math.round((RIPE - LEAVES) * (percent || 0) / 100));
		} else {
			// Another version is another seed.
			if (phase === before && offer.name !== name) out = 0;
			move(phase === 'same' ? OUT : LEAVES);
		}
	};
})();
