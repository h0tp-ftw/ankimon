// Developer: somewhere in every unreviewed change a semicolon is missing. This is it.
// It has two legs and its things in a bundle, and while the install runs it tries every
// gap in the dialogue box's sentence. Each one belongs to two letters, who throw it out.
// Meanwhile the page leans over a little more with every percent, because that is what a
// missing semicolon does, and nobody says a word about it until it has found its place.
(() => {
	'use strict';
	const LAST = { done: 'rests', failed: 'waits' };  // What stays on the page after the end
	const LEAN = 2;  // Degrees at the end
	const PUSH = 190;  // How long the letters take to throw it out, and how long it flies
	const FLY = 250;
	const part = (name, art, left, top) => `<path class="semi-${name}" d="${art.split('/').map((row, y) => [...row]
		.map((dot, x) => (dot === '.' ? '' : `M${left + x} ${top + y}h1v1h-1z`)).join('')).join('')}"/>`;
	const SEMI = `<svg viewBox="0 0 16 15" shape-rendering="crispEdges" focusable="false">
		<g class="semi-pack">${part('stick', 'X/.X/..X/..X/...X', 4, 4)}${part('cloth', '.XXXX/XXXXXX/XXXXXX/.XXXX/..XX', 0, 0)}${part('dots', '..X/...../X..X', 1, 0)}</g>
		${part('stand', '...X/X..X/XX.XX', 10, 12)}${part('stride', '...X/X...X/XX..XX', 9, 12)}
		<g class="semi-body">${part('ink', '..XXXX/.XXXXXX/.XXXXXX/.XXXXXX/.XXXX', 7, 8)}${part('ink', '.XXX/XX', 6, 13)}</g>
		<g class="semi-head">${part('ink', '.XXXX/XXXXXX/XXXXXX/XXXXXX/XXXXXX/.XXXX', 8, 0)}
			${part('eyes', 'XX.XX/XX.XX', 9, 2)}${part('eyes semi-pupils', 'X..X/X..X', 10, 2)}${part('lash', 'XX.XX', 9, 3)}</g>
		${part('puff', '.XX/XXXX/.XX', 16, 3)}</svg>`;
	// Ways to say no: how far the letter before it and the one after it lean in each
	// frame, what that does to its shape, and how often it turns over in the air.
	const NO = [
		[[4, 12, 18, 0], [-4, -12, -18, 0], ['0.9 1.05', '0.75 1.2', '0.6 1.35', '1 1'], 0],
		[[-10, -24, 28, 12], [0, 0, 8, 4], ['1 1', '1 1', '0.7 1.1', '1 1'], 1],
		[[-6, 6, -6, 6], [6, -6, 6, -6], ['1 1', '1 0.92', '1 0.86', '1 0.8'], 0],
		[[0, 0, -8, 0], [12, 20, -30, -12], ['1 1', '1.05 0.95', '0.6 1.15', '0.8 1.1'], -1],
	];

	const still = matchMedia('(prefers-reduced-motion: reduce)');
	const [box, modal, question] = ['update-dialogue', 'update-modal', 'update-question'].map((id) => document.getElementById(id));
	const page = document.querySelector('.app-container');
	let line = null;  // The parts of the scene, and where the semicolon is and wants to go
	let timers = [];
	const wait = (ms) => new Promise((then) => { timers.push(setTimeout(then, ms)); });
	const pose = (words, ms = 0) => { line.semi.dataset.pose = words; return ms && wait(ms); };
	const go = (x) => { line.x = x; line.semi.style.translate = `${x}px`; };
	const act = (element, name, frames, duration, delay = 0) => !still.matches
		&& element?.animate(frames.map((value) => ({ [name]: value, easing: 'step-end' })), { duration, delay });
	const lean = (element, angles, ...time) => act(element, 'rotate', angles.map((angle) => `${angle}deg`), ...time);

	// What was about to happen doesn't, and the page is as it was unless something else follows.
	function stop(follows) {
		timers.forEach(clearTimeout);
		timers = [];
		line.watcher?.disconnect();
		line.busy = false;
		box.classList.toggle('semi-on', Boolean(follows));
		if (follows) return;
		page.style.rotate = '';
		page.getAnimations().forEach((animation) => animation.cancel());
	}

	function build() {
		box.insertAdjacentHTML('beforeend', `<div class="semi-stage" aria-hidden="true"><div class="semi-row"><i class="semi">${SEMI}</i><span class="semi-text"></span></div></div>`);
		const root = box.lastElementChild;
		const [row, semi, body, pack, text] = ['.semi-row', '.semi', 'svg', '.semi-pack', '.semi-text'].map((name) => root.querySelector(name));
		line = { root, row, semi, body, pack, text, hops: 0 };
		window.addEventListener('resize', measure);
	}

	// The sentence in letters that can move. The long name of a branch is cut short:
	// the panel above has all of it.
	function write(words, phase) {
		const letters = [...(words.length > 34 ? `${words.slice(0, 33)}…` : words)];
		line.text.replaceChildren(...letters.map((letter) => Object.assign(document.createElement('b'),
			{ textContent: letter, className: /[A-Z0-9#bdfhiklt]/.test(letter) ? 'tall' : '' })));
		line.phase = line.root.dataset.phase = phase;
		line.letters = [...line.text.children];
		line.gaps = [...letters.keys()].filter((index) => letters[index] !== ' ').concat(letters.length);
		line.at = 0;
		measure();
	}

	// The letters are as large as the box allows and stand just above the bar.
	function measure() {
		const { root, row, text, letters, phase } = line;
		const words = box.querySelector('.dialogue-text');
		const narrow = innerWidth <= 535;
		root.style.cssText = '--size: 40px';
		// Beside them is what it is doing, and at the end the way to the empty place.
		const room = words.clientWidth - (phase !== 'installing' ? 110 : narrow ? 27 : 217);
		const size = Math.min(44, Math.floor(40 * room / (text.offsetWidth || 1)));
		line.unit = size < 34 || !letters.length ? 2 : 3;
		root.style.cssText = `--size: ${size}px; --unit: ${line.unit}px`;
		let [x, y] = [words.offsetLeft, words.offsetTop + words.offsetHeight / 2 + (narrow ? -3 : 8)];
		if (phase === 'rests') {  // Right behind the last letter of the real sentence
			const range = document.createRange();
			range.selectNodeContents(question);
			[x, y] = [x + range.getBoundingClientRect().width + 12, question.offsetTop + question.offsetHeight - 5];
		} else if (!letters.length) [x, y] = [box.clientWidth - 40, 20 - box.clientTop];  // Behind the box's upper edge
		row.style.cssText = `left: ${Math.round(x)}px; top: ${Math.round(y)}px`;
		if (letters.length) place(line.at);
	}

	// Opens a gap in front of a letter, puts the semicolon in it and wakes the two beside it.
	function place(gap) {
		const { letters, unit } = line;
		const [left, right] = line.beside = [letters[gap - 1], letters[gap]];
		const end = left ? left.offsetLeft + left.offsetWidth : 0;
		letters.forEach((letter, index) => {
			letter.style.translate = index >= gap ? `${9 * unit}px` : '';
			letter.style.setProperty('--in', index < gap ? 1 : -1);
			letter.classList.toggle('looks', line.beside.includes(letter) && letter.textContent !== ' ');
		});
		line.at = gap;
		go(Math.round((end + (right ? right.offsetLeft : end) + 9 * unit) / 2));
	}

	async function hop(gap, [before, after, shapes, turns], further = 0) {
		const { semi, body, text, unit, x: from } = line;
		line.beside.forEach((letter, index) => lean(letter, index ? after : before, PUSH + 60));
		act(body, 'scale', shapes, PUSH);
		await pose('shut', PUSH);
		place(gap);
		go(line.x + further);
		const [far, high] = [line.x - from, text.offsetHeight * 0.7 + 3 * unit];
		act(semi, 'translate', [0.55, 0.9, 1, 0.85, 0.45, 0].map((up, frame) => `${Math.round(from + far * (frame + 1) / 6)}px ${Math.round(-up * high)}px`), FLY);
		if (turns) lean(body, [45, 90, 180, 270, 360].map((angle) => angle * turns), FLY);
		await pose('flies', FLY);
		act(body, 'scale', ['1.3 0.65', '0.85 1.15', '1 1'], 120);
		await pose('in', 90);
	}

	async function walk(steps) {
		const { x, unit, semi } = line;
		const places = Array.from({ length: Math.abs(steps) + 1 }, (_, step) => x + Math.sign(steps) * step * 2 * unit);
		go(places.at(-1));
		act(semi, 'translate', places.map((place) => `${place}px`), Math.abs(steps) * 45);
		await pose(steps < 0 ? 'walks back' : 'walks', Math.abs(steps) * 45);
	}

	// The result opens as a pop-up over the page. The end waits until that is closed.
	const closed = () => wait(60).then(() => new Promise((then) => {
		line.watcher = new MutationObserver(() => modal.classList.contains('hidden') && then());
		line.watcher.observe(modal, { attributeFilter: ['class'] });
		if (modal.classList.contains('hidden')) then();
	}));

	// The letters shrink to the size of the real sentence, which then takes over.
	async function settle(phase) {
		if (line.letters?.length && phase !== 'idle' && !still.matches) {
			const small = parseFloat(getComputedStyle(question).fontSize) / line.text.offsetHeight - 1;
			const down = question.getBoundingClientRect().bottom - 5 - line.row.getBoundingClientRect().top;
			act(line.row, 'transform', [0.25, 0.5, 0.75, 1, 1].map((so) => `translateY(${Math.round(down * so)}px) scale(${1 + small * so})`), 280);
			await wait(270);
		}
		stop();
		go(0);
		pose(phase === 'rests' ? 'bare shut' : 'peeks');
		write('', phase);
	}

	async function done() {
		const { unit, letters, gaps, pack } = line;
		await wait(200);
		// All of them throw it out at once, and its things after it.
		letters.forEach((letter, index) => lean(letter, [-8, 14, 24, 0], 330, index * 8));
		act(pack, 'translate', ['-20px 6px', '-20px 6px', '-14px -6px', '-8px -12px', '-2px -8px', '0'], 420, PUSH);
		await hop(gaps.at(-1), NO[1], 20 * unit);
		await pose('flat shut', 420);
		await pose('back', 380);
		await walk(-9);
		await pose('bare shut sighs', 700);
		page.style.rotate = '';
		lean(page, [LEAN, -0.6, 0.3, 0], 320);
		letters.forEach((letter) => act(letter, 'translate', ['0', '0 -6px', '0 -3px', '0'], 320));
		await wait(420);
		settle('rests');
	}

	async function failed() {
		const { text, letters, unit, root } = line;
		await wait(700);
		await pose('bare caught', 600);
		await pose('dusts', 500);
		root.dataset.phase = 'leaves';
		page.style.rotate = '';
		letters.forEach((letter) => { letter.style.translate = ''; });
		await walk(Math.round((text.offsetWidth - line.x) / 2 / unit) + 14);
		settle('waits');
	}

	window.updateAnimations['developer-semicolon'] = async ({ view, phase, percent }) => {
		if (!['source', 'current'].includes(view)) {
			if (!line) return;
			stop();
			window.removeEventListener('resize', measure);
			line.root.remove();
			line = null;
			return;
		}
		if (!line) build();
		const before = line.phase;
		if (phase === 'installing') {
			if (before !== phase) {
				stop(phase);
				write(question.textContent, phase);
				pose('waits');
				act(line.row, 'scale', [0.4, 0.6, 0.8, 1], 200);
			}
			const inner = line.gaps.length - 3;
			if (still.matches) return place(line.gaps[Math.ceil(inner / 2)]);
			line.goal = percent === null ? line.at : line.gaps[1 + Math.floor(percent / 100 * inner)];
			page.style.rotate = `${((percent || 0) / 100 * LEAN).toFixed(2)}deg`;
			if (line.busy) return;
			line.busy = true;
			while (line.at !== line.goal) await hop(line.goal, NO[line.hops++ % NO.length]);
			line.busy = false;
		} else if (!['done', 'failed'].includes(phase)) {
			if (before !== 'idle') settle('idle');
		} else if (before === 'installing') {
			stop(phase);
			write(question.textContent.split(/[.:](?:\s|$)/)[0], phase);
			const word = line.text.textContent.lastIndexOf(' ') + 1;
			place(phase === 'done' ? line.gaps.at(-2) : word + Math.ceil((line.letters.length - word) / 2));
			pose(phase === 'done' ? 'in' : 'bare shut');
			await closed();
			if (still.matches) settle(LAST[phase]);
			else await (phase === 'done' ? done : failed)();
		} else if (!before || before === 'idle') settle(LAST[phase]);
	};
})();
