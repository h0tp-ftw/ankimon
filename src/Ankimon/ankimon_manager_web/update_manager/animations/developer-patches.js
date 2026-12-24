// Developer: what is installed stands in its panel as the Pokémon that official
// data made, Porygon2. The Dubious Disc is unofficial data, and it turns Porygon2
// into Porygon-Z. A pull request or side branch does the same to the add-on: while
// one installs, its pieces replace Porygon2's, as far as the install has come. Each
// has its own wrong colors. If it fails, they drop out and the old one is whole,
// just as the updater puts the old files back.
(() => {
	'use strict';
	// Column and row of every 8 x 8 piece with something in it. The eye is last.
	const PIECES = '25 42 11 34 03 20 33 14 31 26 13 41 02 24 35 21 43 04 15 32 01 23 36 05 30 12 22'.split(' ');
	const picture = (look) => `../../user_files/sprites/front_default/${look ? 474 : 233}.png`;
	let pictures = null;
	let latest = null;
	let box = null;
	let next = 0;

	// 0 for Porygon2: releases, tags and the main branch come from the maintainers.
	// Anything else is a Porygon-Z, with its colors turned this many degrees.
	const lookOf = (type, name) => (['pr', 'branch'].includes(type) && name !== 'main'
		? 60 + 30 * ([...name].reduce((sum, letter) => sum + letter.charCodeAt(), 0) % 10) : 0);

	function installedLook() {
		const [, name] = document.getElementById('installed-version').textContent.match(/^(?:PR #|(?:Git b|B)ranch )(.+)/) || [];
		return lookOf(name && 'branch', name);
	}

	// The stylesheet lies deeper than the page, so it gets the whole address.
	function style(prefix, look) {
		box.style.setProperty(`--${prefix}`, `url("${new URL(picture(look), document.baseURI)}")`);
		box.style.setProperty(`--${prefix}-hue`, `${look}deg`);
	}

	// In one piece. Porygon-Z's head is loose, so it turns by itself.
	function stand(look, move = '') {
		style('old', look);
		box.className = `porygon ${look ? 'loose' : ''} ${move}`;
		box.innerHTML = look ? '<b></b><b class="head"></b>' : '<b></b>';
	}

	function takeApart(look) {
		style('old', look);
		style('new', next);
		box.className = 'porygon';
		box.innerHTML = PIECES.map(([x, y]) => `<i style="--x:${x};--y:${y}"></i>`).join('');
	}

	function replace(count) {
		[...box.children].slice(0, count).forEach((piece) => piece.classList.add('new'));
	}

	function animate(state) {
		const before = latest;
		latest = state;
		const { view, phase, percent, offer } = state;
		if (!['source', 'current'].includes(view)) {
			box?.remove();
			box = null;
			return;
		}
		pictures ||= [0, 1].map((look) => Object.assign(new Image(), { onload: () => animate(latest), src: picture(look) }));
		if (phase === 'loading' || !pictures.every((image) => image.naturalWidth)) return;
		const opened = !box;
		if (opened) {
			box = document.createElement('div');
			box.setAttribute('aria-hidden', 'true');
			box.addEventListener('animationend', () => box?.classList.remove('look', 'dizzy'));
			document.getElementById('installed-version').parentElement.append(box);
		}
		const apart = box.querySelector('i');
		if (phase === 'installing') {
			if (!apart || before.phase !== phase) {
				next = lookOf(offer.type, offer.name);
				takeApart(installedLook());
			}
			replace(Math.floor((percent || 0) / 100 * PIECES.length));
		} else if (phase === 'done') {
			if (!apart) {
				if (opened || before.phase !== phase) stand(lookOf(offer.type, offer.name));
				return;
			}
			replace(PIECES.length);
			// The last pieces arrive before the new one tries out its head.
			const whole = box;
			Promise.allSettled(box.getAnimations({ subtree: true }).map((move) => move.finished))
				.then(() => { if (box === whole && latest.phase === phase) stand(next, 'dizzy'); });
		} else if (phase === 'failed' && apart) {
			box.classList.add('failed');
		} else if (opened || apart) {
			stand(installedLook(), opened ? 'look' : '');
		} else if (before.view === view && before.offer.name && before.offer.name !== offer.name) {
			// A look at the other panel, where something else was chosen.
			box.classList.add('look');
		}
	}
	window.updateAnimations['developer-patches'] = animate;
})();
