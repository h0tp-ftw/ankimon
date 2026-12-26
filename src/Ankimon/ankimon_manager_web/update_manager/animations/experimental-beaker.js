// Experimental: what is installed is a Ditto in a beaker. Installing drips the
// new version into it. The mixture changes color with the percentage and settles
// into a Ditto again. Its color says whether it matches the right panel.
(() => {
	'use strict';
	// Whole pixels, drawn on a grid. The inner svg cuts everything off at the glass.
	const DRAWING = `<svg viewBox="0 -8 34 29" shape-rendering="crispEdges">
		<path class="inside" d="M2 0h30v20h-30z"/>
		<svg x="2" width="30" height="20">
			<g class="ditto">
				<path class="goo" d="M11 5h3v1h-3zM10 6h5v1h-5zM18 6h4v1h-4zM4 7h3v1h-3zM10 7h6v1h-6zM17 7h6v1h-6zM3 8h22v1h-22zM3 9h23v1h-23zM3 10h24v1h-24zM4 11h24v2h-24zM3 13h25v1h-25zM3 14h26v1h-26zM2 15h28v1h-28zM1 16h29v1h-29zM0 17h30v3h-30z"/>
				<path class="shade" d="M15 7h1v1h-1zM14 8h1v1h-1zM24 8h1v1h-1zM24 9h2v1h-2zM25 10h2v1h-2zM26 11h2v1h-2zM27 15h3v1h-3zM1 16h2v1h-2zM24 16h6v1h-6zM0 17h5v1h-5zM20 17h1v1h-1zM22 17h8v1h-8zM0 18h8v1h-8zM16 18h1v1h-1zM18 18h12v1h-12zM0 19h30v1h-30z"/>
				<path class="shine" d="M11 5h2v1h-2zM10 6h3v1h-3zM18 6h3v2h-3zM4 7h2v1h-2zM11 7h2v1h-2zM3 8h3v1h-3zM19 8h2v1h-2zM4 9h2v1h-2z"/>
			</g>
			<svg class="mixture" y="8" width="30" height="12">
				<path class="old" d="M0 0h30v12h-30z"/>
				<path class="new" d="M1 0h1v1h-1zM7 0h2v1h-2zM14 0h1v1h-1zM19 0h2v1h-2zM27 0h1v1h-1zM0 1h3v1h-3zM5 1h5v1h-5zM12 1h4v1h-4zM18 1h5v1h-5zM25 1h4v1h-4zM0 2h30v12h-30z"/>
				<path class="shine" d="M0 0h30v1h-30z"/>
			</svg>
			<path class="splash old" d="M16 5h1v1h-1zM18 7h2v1h-2zM25 7h2v1h-2zM28 4h1v1h-1z"/>
			<g class="face">
				<g data-phases="idle same loading checking"><path class="eyes" d="M9 9h2v2h-2zM16 9h2v2h-2z"/><path d="M8 12h1v1h-1zM9 13h2v1h-2zM11 14h6v1h-6zM17 13h1v1h-1z"/></g>
				<g data-phases="installing"><path class="eyes" d="M9 11h2v2h-2zM16 11h2v2h-2z"/><path d="M12 14h3v4h-3zM11 15h5v2h-5z"/></g>
				<g data-phases="done"><path d="M8 10h1v1h-1zM9 9h2v1h-2zM11 10h1v1h-1zM15 10h1v1h-1zM16 9h2v1h-2zM18 10h1v1h-1zM9 12h9v1h-9zM10 13h7v1h-7zM11 14h5v1h-5z"/></g>
				<g data-phases="failed"><path d="M8 9h1v1h-1zM10 9h1v1h-1zM9 10h1v1h-1zM8 11h1v1h-1zM10 11h1v1h-1zM16 9h1v1h-1zM18 9h1v1h-1zM17 10h1v1h-1zM16 11h1v1h-1zM18 11h1v1h-1zM9 14h1v1h-1zM10 13h2v1h-2zM12 14h2v1h-2zM14 13h2v1h-2zM16 14h2v1h-2z"/></g>
			</g>
		</svg>
		<path class="drop" d="M24 0h1v2h-1zM23 2h3v1h-3zM22 3h5v2h-5zM23 5h3v1h-3z"/>
		<path class="shelf" d="M-2 21h42v1h-42z"/>
		<path class="glass" d="M0 0h3v1h-3zM31 0h3v1h-3zM1 1h1v19h-1zM32 1h1v19h-1zM2 20h30v1h-30zM28 8h4v1h-4zM30 11h2v1h-2zM29 14h3v1h-3zM30 17h2v1h-2z"/>
		<path class="shine" d="M3 2h1v5h-1z"/>
		<path class="tube"/><path class="tube filling" pathLength="1"/>
	</svg>`;
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const arrow = document.getElementById('pair-arrow');
	let lab = null;
	let state = {};
	let falling = null;
	const words = new MutationObserver(() => place());  // The line gets longer once a pre-release is installed.
	const part = (name) => lab.querySelector(name);

	// The next drop waits until the percentage has moved on, so an install that
	// hangs stops dripping. Without a percentage nobody can tell, and it goes on.
	function drip(delay = 0) {
		if (falling || still.matches) return;
		const from = state.percent;
		const heights = [-6, -6, -6, -5, -3, 0, 3, 6, 8, 9, 10, 11, 12, 13, 14, 14];
		const step = (name, frames) => part(name).animate(frames.map((frame) => ({ ...frame, easing: 'steps(1)' })), { duration: 960, delay });
		falling = step('.drop', heights.map((y) => ({ opacity: 1, transform: `translateY(${y}px)` })));
		step('.splash', heights.map((y) => ({ opacity: Number(y === 6 || y === 8) })));
		step('[data-phases="installing"] .eyes', heights.map((y) => ({ transform: y < 6 ? 'translate(2px, -2px)' : 'translate(1px, 0)' })));
		falling.onfinish = () => {
			falling = null;
			if (state.phase === 'installing' && (from === null || state.percent !== from)) drip();
		};
	}

	// Uses the arrow's pixels, or smaller ones. Where the last line leaves no room beside
	// it, the beaker stands above that line on a shelf, or below it on the next panel.
	// Beside a long name there is only room for a small one, next to the heading.
	function place() {
		const words = ['installed-version', 'installed-from'].map((id) => {
			const text = document.getElementById(id);
			const range = document.createRange();
			range.selectNodeContents(text);
			const line = text.getBoundingClientRect();
			const { left, right, bottom } = range.getBoundingClientRect();
			return { left, right: Math.min(right, line.right), top: line.top, bottom };  // A long name is cut off.
		});
		const crowded = () => {  // The tube can come up beside the glass.
			const box = lab.getBoundingClientRect();
			return words.some((word) => word.right + 4 > box.left && word.left < box.right + 5 * size && word.bottom > box.top);
		};
		let size = arrow.offsetWidth / 9;
		lab.classList.remove('moved', 'small');
		do lab.style.setProperty('--u', `${size}px`); while (crowded() && --size > 1);
		if (size < 2) {
			const above = (line, pixel) => {
				lab.style.setProperty('--u', `${pixel}px`);
				lab.style.setProperty('--shelf', `${Math.ceil(lab.parentElement.getBoundingClientRect().bottom - line.top) + 1 + 2 * pixel}px`);
			};
			lab.classList.add('moved');
			above(words[1], 2);
			const box = lab.getBoundingClientRect();
			if (words[0].right + 4 > box.left && box.bottom < words[1].bottom) {
				lab.classList.add('small');
				above(words[0], 1);
			}
		}
		arrow.classList.toggle('dripping', state.phase === 'installing');
	}

	window.updateAnimations['experimental-beaker'] = (now) => {
		const before = state;
		state = now;
		if (now.view !== 'experimental') {
			if (!lab) return;
			removeEventListener('resize', place);
			words.disconnect();
			arrow.classList.remove('dripping');
			falling?.cancel();
			lab.remove();
			lab = falling = null;
			return;
		}
		if (!lab) {
			lab = document.createElement('div');
			lab.className = 'lab';
			lab.setAttribute('aria-hidden', 'true');
			lab.innerHTML = DRAWING;
			document.querySelector('.pair .side-frame').after(lab);
			addEventListener('resize', place);
			if (now.section === 'pre-release') words.observe(document.getElementById('installed-from'), { childList: true, characterData: true, subtree: true });
		} else if (before.offer.name !== now.offer.name && !still.matches) {
			part('.eyes').animate({ transform: ['none', 'translateX(3px)', 'translateX(3px)', 'none'] }, { duration: 900, easing: 'steps(3)' });
		}
		Object.assign(lab.dataset, { phase: now.phase, section: now.section });
		part('.new').style.transform = `translateY(${now.phase === 'done' ? -2 : 12 - Math.round((now.percent || 0) * 0.14)}px)`;
		place();
		if (now.phase === 'installing') drip(before.phase === 'installing' ? 0 : 400);  // The tube fills first.
	};
})();
