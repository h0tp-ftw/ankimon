// Developer: what is installed stands in its panel as the Pokémon that official
// data made, Porygon2. The Dubious Disc is unofficial data, and it turns Porygon2
// into Porygon-Z. A pull request or side branch does the same to the add-on: while
// one installs, its pieces replace Porygon2's, as far as the install has come. Each
// has its own wrong colors. If it fails, they drop out and the old one is whole,
// just as the updater puts the old files back. Without sprites the data is on a floppy
// disk: an official one, and a copy that somebody has labeled by hand.
(() => {
	'use strict';
	// Column and row of every 8 x 8 piece with something in it. The eye is last.
	const PIECES = '25 42 11 34 03 20 33 14 31 26 13 41 02 24 35 21 43 04 15 32 01 23 36 05 30 12 22'.split(' ');
	const DISK_PIECES = '31 05 43 12 25 02 41 14 33 21 45 03 15 42 11 35 23 01 44 13 32 04 22 24 34'.split(' ');
	const sprite = (look) => `../../user_files/sprites/front_default/${look ? 474 : 233}.png`;
	const hidden = () => document.body.classList.contains('ankimon-sprites-hidden');
	const missing = () => pictures.some((image) => !image.naturalWidth);
	let pictures = null;
	let plain = false;  // The box has the disk.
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

	// Parts of a disk: a color, how strong it is, and where: x, y, width and height
	const DISK = [
		['black', 1, 1, 0, 28, 34], ['black', 1, 0, 1, 30, 32], ['black', 1, 1, 2, 30, 32], ['black', 1, 3, 3, 29, 30],
		['water', 1, 1, 1, 28, 32], ['water', 1, 1, 2, 29, 31], ['water', 1, 1, 3, 30, 30],
		['white', 0.4, 1, 1, 28, 1], ['white', 0.4, 1, 2, 1, 31], ['black', 0.3, 30, 3, 1, 30], ['black', 0.3, 1, 32, 29, 1],
		['black', 1, 7, 0, 18, 13], ['steel', 1, 8, 1, 16, 11], ['white', 0.5, 8, 1, 16, 2], ['black', 1, 17, 3, 4, 7],
	];
	const OFFICIAL = [
		['black', 1, 4, 17, 24, 15], ['white', 1, 5, 18, 22, 13], ['water', 1, 5, 18, 22, 2], ['steel', 1, 7, 22, 8, 2], ['steel', 1, 7, 26, 8, 2],
		...[2, 3, 4, 3, 2, 1, 0].map((down, x) => ['grass', 1, 17 + x, 22 + down, 2, 2]),
	];
	// It is crooked, held by tape, and nobody knows what is on it.
	const DUBIOUS = [
		...[0, 1, 2, 3, 4, 5].map((n) => ['black', 1, 4 + n * 4, 18 - n, 4, 14]),
		...[0, 1, 2, 3, 4, 5].map((n) => ['white', 1, n ? 4 + n * 4 : 5, 19 - n, n % 5 ? 4 : 3, 12]),
		['fighting', 1, 13, 17, 6, 2], ['fighting', 1, 18, 19, 2, 3], ['fighting', 1, 15, 21, 4, 2], ['fighting', 1, 15, 23, 2, 2], ['fighting', 1, 15, 26, 2, 2],
		['electric', 1, 3, 16, 6, 3], ['electric', 1, 25, 12, 5, 3],
	];
	// It has the size of a sprite, and lies where the box looks for the Pokémon.
	function disk(look) {
		const canvas = Object.assign(document.createElement('canvas'), { width: 96, height: 96 });
		const pen = canvas.getContext('2d');
		const theme = getComputedStyle(document.documentElement);
		[...DISK, ...(look ? DUBIOUS : OFFICIAL)].forEach(([color, globalAlpha, x, y, width, height]) => {
			Object.assign(pen, { fillStyle: theme.getPropertyValue(`--type-${color}`) || color, globalAlpha }).fillRect(31 + x, 31 + y, width, height);
		});
		return canvas.toDataURL();
	}

	// The stylesheet lies deeper than the page, so it gets the whole address.
	function style(prefix, look) {
		box.style.setProperty(`--${prefix}`, `url("${new URL(plain ? disk(look) : sprite(look), document.baseURI)}")`);
		box.style.setProperty(`--${prefix}-hue`, `${look}deg`);
	}

	// In one piece. Porygon-Z's head is loose, so it turns by itself. So does the shutter of a disk.
	function stand(look, move = '') {
		const loose = look || plain;
		style('old', look);
		box.className = `porygon ${plain ? 'disk' : ''} ${loose ? 'loose' : ''} ${move}`;
		box.innerHTML = loose ? '<b></b><b class="head"></b>' : '<b></b>';
	}

	function takeApart(look) {
		style('old', look);
		style('new', next);
		box.className = `porygon ${plain ? 'disk' : ''}`;
		box.innerHTML = (plain ? DISK_PIECES : PIECES).map(([x, y]) => `<i style="--x:${x};--y:${y}"></i>`).join('');
	}

	function replace(count) {
		[...box.children].slice(0, count).forEach((piece) => piece.classList.add('new'));
	}

	function clear() {
		restyle.disconnect();
		box?.remove();
		box = null;
	}
	// The player can hide the sprites at any time, and they can come late. The other one is
	// as far as this one was.
	const choose = () => {
		if (box && plain === (hidden() || missing())) return;
		clear();
		animate(latest);
	};
	const restyle = new MutationObserver(choose);

	function animate(state) {
		const before = latest;
		latest = state;
		const { view, phase, percent, offer } = state;
		if (!['source', 'current'].includes(view)) {
			clear();
			return;
		}
		pictures ||= [0, 1].map((look) => Object.assign(new Image(), { onload: choose, onerror: choose, src: sprite(look) }));
		if (phase === 'loading' || !(hidden() || pictures.every((image) => image.complete))) return;
		const opened = !box;
		if (opened) {
			plain = hidden() || missing();
			restyle.observe(document.body, { attributeFilter: ['class'] });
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
			replace(Math.floor((percent || 0) / 100 * box.children.length));
		} else if (phase === 'done') {
			if (!apart) {
				if (opened || before.phase !== phase) stand(lookOf(offer.type, offer.name));
				return;
			}
			replace(box.children.length);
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
