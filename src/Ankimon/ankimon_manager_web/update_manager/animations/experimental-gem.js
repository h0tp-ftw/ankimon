// Experimental: the new version is the yellow gem, still inside a boulder. A pick digs it out
// while it installs, one chunk for every 6 percent. If the install fails, the boulder caves in.
(() => {
	'use strict';
	// electric-gem.png at its real size. Drawn here, so it also shows when sprites are hidden.
	const GEM = `
		....##########....
		...#yyppppppym#...
		..#pyyppppppyyp#..
		.#pppmmmmmmmmppp#.
		#pppywppppppymypp#
		#mpywwwppppyyymmm#
		#mmwwwwwppyyyyyym#
		.#ymwwwwwyyyyyyd#.
		..#pmddmmdddddmd#.
		...#pmmmmddddmm#..
		....#wmmmdddmy#...
		.....#wmmddmy#....
		......#pmmmy#.....
		.......#pmy#......
		........#m#.......
		.........#........`;
	// toxic-orb.png, for a visit to Developer.
	const ORB = `
		......######......
		....##yyyyyy##....
		...#yyyyymmmyy#...
		..#ypwymmddddmy#..
		.#ypwwpmddooodyy#.
		.#yywwpmddooodmy#.
		#yymmyymddddddmyy#
		#yymmmmmmddddmmyy#
		#ymddddmmmddmmmyy#
		#yddddddmymmmmmmy#
		#yddooddmymmdddmy#
		#yddooddmymddddmy#
		.#ydddddmmmddodm#.
		.#ymddmmmmmddddy#.
		..#yymmmdmmmddy#..
		...#yymddddmyy#...
		....##yyyyyy##....
		......######......`;
	const RAISED = `
		....#####...
		..##hhhhh#..
		.#hhh####...
		.#hhww#.....
		#hh#www#....
		#h#.#www#...
		#h#..#www#..
		#h#...#ww#..
		.#.....##...`;
	const STRUCK = `
		...###.....
		..#hh#.....
		.#hh#......
		.#h#######.
		#hhwwwwwww#
		#hhwwwwwww#
		.#h#######.
		.#hh#...c..
		..#hh#.....
		c..###.c...`;
	// Where the boulder starts and ends in each row, and the middles of its chunks in digging order.
	const LEFT = [8, 6, 4, 3, 2, 2, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 2, 3, 5];
	const RIGHT = [16, 18, 20, 21, 22, 22, 23, 23, 23, 24, 24, 24, 24, 24, 24, 24, 24, 23, 23, 22, 21, 18];
	const CHUNKS = [[11, 1], [17, 3], [5, 4], [12, 7], [20, 8], [6, 9], [15, 11], [2, 13], [10, 13],
		[21, 14], [6, 16], [15, 16], [9, 20], [15, 21], [2, 19], [20, 19]];
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	let dig = null;
	let before = '';
	const square = (x, y) => `M${x} ${y}h1v1h-1z`;
	const paths = (tones) => Object.entries(tones).map(([tone, d]) => `<path class="${tone}" d="${d}"/>`).join('');

	function picture(art, top = 0) {
		const tones = {};
		const add = (tone, x, y) => { tones[tone] = (tones[tone] || '') + square(x, top + y); };
		art.trim().split('\n').forEach((row, y) => [...row.trim()].forEach((letter, x) => {
			if (letter === '#') add('ink', x, y);
			else if (letter !== '.') ['base', letter].forEach((tone) => add(tone, x, y));
		}));
		return paths(tones);
	}

	// Every square belongs to the nearest chunk, whose edges get their light from the upper left.
	function boulder() {
		const owner = (x, y) => {
			if (!(x >= LEFT[y] && x < RIGHT[y])) return -1;
			const far = CHUNKS.map(([cx, cy]) => Math.hypot(x + 0.5 - cx, y + 0.5 - cy));
			return far.indexOf(Math.min(...far));
		};
		const chunks = CHUNKS.map(() => ({ rock: '', lit: '', dark: '', ink: '' }));
		LEFT.forEach((start, y) => {
			for (let x = start; x < RIGHT[y]; x += 1) {
				const own = owner(x, y);
				const [up, left, down, right] = [owner(x, y - 1), owner(x - 1, y), owner(x, y + 1), owner(x + 1, y)];
				const tone = Math.min(up, left, down, right) < 0 ? 'ink' : down !== own || right !== own ? 'dark'
					: up !== own || left !== own ? 'lit' : 'rock';
				chunks[own][tone] += square(x, y);
			}
		});
		// --out is the way it falls, and --slump how far it sinks in a cave-in.
		return chunks.map((tones, index) => `<g class="chunk" style="--out: ${CHUNKS[index][0] < 12 ? -1 : 1}px;
			--slump: ${Math.round((22 - CHUNKS[index][1]) * 0.4)}px">${paths(tones)}</g>`).join('');
	}

	function build(section) {
		dig?.svg.remove();
		document.querySelector('.pair').insertAdjacentHTML('beforeend', `<svg class="dig" data-section="${section}" viewBox="0 0 24 22" shape-rendering="crispEdges" aria-hidden="true">
			<g class="gem"><g transform="translate(3 ${section === 'developer' ? 2 : 3})">${picture(section === 'developer' ? ORB : GEM)}</g><path class="glint" d="M16 4h1v3h3v1h-3v3h-1v-3h-3v-1h3z"/></g>
			${boulder()}<g class="pick"><g class="raised">${picture(RAISED)}</g><g class="struck">${picture(STRUCK, 4)}</g></g></svg>`);
		const svg = document.querySelector('.dig');
		dig = { svg, chunks: svg.querySelectorAll('.chunk'), pick: svg.querySelector('.pick'), gone: 0, due: 0 };
		// The pick sets the pace: what was installed since its last blow comes off with this one.
		['animationstart', 'animationiteration'].forEach((blow) => svg.querySelector('.struck').addEventListener(blow, () => knockOff(true)));
	}

	function knockOff(falling) {
		for (; dig.gone < dig.due; dig.gone += 1) {
			dig.chunks[dig.gone].setAttribute('class', falling ? 'chunk gone falling' : 'chunk gone');
		}
		// The pick swings from the side with more room, so it never reaches the text in the panels.
		const [x, y] = CHUNKS[Math.min(dig.gone, CHUNKS.length - 1)];
		const side = x < 12 ? 1 : -1;
		dig.pick.style.translate = `${x - side * 4}px ${y - 13}px`;  // Its tip is at 4, 13.
		dig.pick.style.scale = `${side} 1`;
	}

	window.updateAnimations['experimental-gem'] = ({ view, phase, percent, section }) => {
		const last = before;
		before = view === 'experimental' ? phase : '';
		if (!['installing', 'done', 'failed'].includes(before)) {
			dig?.svg.remove();
			dig = null;
			return;
		}
		const started = phase !== last;
		if (!dig || (started && phase === 'installing')) build(section);
		dig.svg.dataset.phase = phase;
		if (phase !== 'installing') dig.pick.remove();
		if (phase === 'failed' || (phase === 'done' && !started)) return;
		// The last chunk waits for the result.
		const chunks = phase === 'done' ? CHUNKS.length : Math.min(CHUNKS.length - 1, Math.floor((percent || 0) / 100 * CHUNKS.length));
		dig.due = Math.max(dig.due, chunks);
		// Whoever comes back to the tab finds the boulder as it is by now.
		if (phase === 'installing' && started && last) dig.svg.classList.add('landing');
		if (started || still.matches) knockOff(phase === 'done' && Boolean(last));
	};
})();
