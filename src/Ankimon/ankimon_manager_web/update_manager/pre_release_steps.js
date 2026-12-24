// The playful steps before some pre-release installs. showPreReleaseStep in
// update_manager.js opens the pop-up with the step's template in it (root) and
// lends the page's helpers. A step ends by enabling the main button, and does
// nothing more once isOpen() is false. The action is "Install" or "Update".
window.preReleaseSteps = (() => {
	'use strict';

	// Lets the mouse carry a loose part in steps of 4px, inside an area. Wherever
	// it is let go, that is a click on its grip, and the click puts the part in.
	function carry(part, grip, area) {
		grip.addEventListener('pointerdown', (down) => {
			if (down.button || !part.matches('.loose')) return;
			grip.setPointerCapture(down.pointerId);
			const from = part.getBoundingClientRect();
			const limit = area.getBoundingClientRect();
			const snap = (distance, low, high) => `${Math.round(Math.max(Math.min(low, 0), Math.min(Math.max(high, 0), distance)) / 4) * 4}px`;
			grip.onpointermove = (move) => {
				if (!grip.hasPointerCapture(down.pointerId)) return;
				part.style.setProperty('--dx', snap(move.clientX - down.clientX, limit.left - from.left, limit.right - from.right));
				part.style.setProperty('--dy', snap(move.clientY - down.clientY, limit.top - from.top, limit.bottom - from.bottom));
			};
		});
	}

	// The pre-release isn't finished, so its Install button isn't either: put in
	// the spring, put on the cap, press it.
	function button({ root, action, data, isOpen, byId, setText, backupAdvice }) {
		const kit = root.querySelector('.kit');
		const [bench, spring, cap] = ['bench', 'spring', 'cap'].map((name) => kit.querySelector(`.kit-${name}`));
		const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
		const animate = (element, frames, options) => still || element.animate(frames, options).finished;
		const facts = ['Neither is the pre-release, so things can break.', 'You can spring back to Stable or Experimental at any time.', backupAdvice()];
		const verb = action.toLowerCase();
		const hints = ['Put in the spring.', 'Now put on the cap.', `Press the button to ${verb}.`, `Starting the ${verb}.`];
		let done = 0;
		const show = (count) => {
			done = count;
			kit.dataset.done = done;
			if (facts[done]) kit.querySelector('.kit-fact').replaceChildren(facts[done]);
			kit.querySelector('.kit-hint').textContent = hints[done];
			spring.classList.toggle('loose', done === 0);
			cap.classList.toggle('loose', done === 1);
		};
		// Lifts a part from where it is and drops it in, and the spring settles.
		const putIn = async (part) => {
			const { translate, rotate } = getComputedStyle(part);
			part.classList.replace('loose', 'in');
			part.removeAttribute('style');
			const rest = parseFloat(getComputedStyle(part).translate.split(' ')[1]);
			if (rotate !== 'none') animate(part, { rotate: [rotate, '90deg', '0deg'], easing: 'step-end' }, 200);
			await animate(part, [{ translate, easing: 'steps(5)' }, { translate: `0px ${rest - 28}px`, easing: 'steps(3)' }, {}], 440);
			if (!isOpen()) return;
			animate(bench, { '--push': ['20px', '-8px', '8px', '-4px', '0px'], easing: 'step-end' }, 480);
			show(done + 1);
		};
		spring.addEventListener('click', async () => {
			if (!spring.matches('.loose')) return;
			await putIn(spring);
			if (document.activeElement === spring) cap.focus();
			spring.disabled = true;
			spring.ariaHidden = 'true';
		});
		cap.addEventListener('click', async () => {
			if (cap.matches('.loose')) {
				await putIn(cap);
				if (!isOpen()) return;
				cap.removeAttribute('aria-label');
				setText('modal-title', 'The button is ready');
			} else if (done === 0 && spring.matches('.loose')) {
				spring.focus();
				animate(spring, { marginBottom: ['16px', '8px', '0px'], easing: 'step-end' }, 360);
			} else if (done === 2) {
				show(3);
				setTimeout(() => {
					if (!isOpen()) return;
					byId('modal-confirm').disabled = false;
					byId('modal-confirm').click();
				}, 700);
			}
		});
		carry(spring, spring, bench);
		carry(cap, cap, bench);
		cap.firstChild.textContent = action;
		cap.setAttribute('aria-label', `Put on the ${action} cap`);
		kit.querySelector('.kit-commit').textContent = (data.main_remote_sha || '').slice(0, 7);
		show(0);
	}

	// Our own snack-stall dumplings: the color of each flavor, then the color of its
	// topping (glaze, sesame, toast or a leaf) and its path from the top middle.
	const FLAVORS = [
		['ground', 'type-fire', 'M-3 0h6v1h2v1h1v1h-2v1h-2v-1h-3v1h-1v-1h-4v-1h1v-1h2z'],
		['steel', 'ink', 'M-5 3h1v1h-1zM-3 2h1v1h-1zM-1 3h1v1h-1zM2 2h1v1h-1zM4 3h1v1h-1z'],
		['grass', 'type-dark', 'M-3 2h2v1h-1v1h-2v-1h1zM0 2h2v1h-1v1h-2v-1h1zM3 2h2v1h-1v1h-2v-1h1z'],
		['fairy', 'type-grass', 'M2 2h4v1h1v1h-3v-1h-2z'],
		['flying', 'type-fire', 'M-3 0h6v1h2v1h1v1h-1v1h-1v-1h-4v1h-2v-1h-3v-1h1v-1h1z'],
		['ice', 'ink', 'M-4 2h1v1h-1zM-2 3h1v1h-1zM0 2h1v1h-1zM3 3h1v1h-1zM4 2h1v1h-1z'],
		['fire', 'type-grass', 'M-6 2h4v1h-2v1h-3v-1h1z'],
	];
	// How tall they are, so that every stack fills the coat. Each covers two rows
	// of the one below it.
	const HEIGHTS = { 3: [12, 14, 15], 4: [9, 10, 11, 13], 5: [8, 8, 9, 10, 10] };

	// The pixel rows of a plump round shape, from its top middle.
	function plump(width, height) {
		return Array.from({ length: height }, (_, row) => {
			const half = Math.round(width / 2 * (1 - Math.abs((row + 0.5) / height * 2 - 1) ** 2.3) ** (1 / 2.3));
			return `M${-half} ${row}h${2 * half}v1h${-2 * half}z`;
		}).join('');
	}

	// One dumpling for each of the newest changes. The commit picks the flavor,
	// size and mood from those that are left, so no two in a stack are alike.
	function drawFamily(commits) {
		const count = Math.max(3, Math.min(5, commits.length));
		const flavors = [...FLAVORS];
		const heights = [...HEIGHTS[count]];
		let top = 7;
		return Array.from({ length: count }, (_, index) => {
			const look = parseInt(String(commits[index]?.sha).slice(0, 7), 16) || 77 * (index + 3);
			const [[color, topping, shape]] = flavors.splice(look % flavors.length, 1);
			const [height] = heights.splice((look >> 4) % heights.length, 1);
			const width = Math.min(index ? 22 : 20, 2 * Math.ceil(height / 2 + 4));  // The head fits the collar.
			const face = Math.floor(height / 2);
			const dumpling = document.createElementNS('http://www.w3.org/2000/svg', 'g');
			dumpling.setAttribute('class', `dumpling ${index === count - 1 ? '' : top < 18 ? 'lean-4' : 'lean-2'} ${['', 'smiles', 'dozes'][(look >> 8) % 3]}`);
			dumpling.setAttribute('style', `--flavor: var(--type-${color}); --topping: var(--${topping}); --up: ${count - 1 - index}; --beat: ${3 + look % 23 / 10}s`);
			dumpling.innerHTML = `<title></title><g><g transform="translate(18 ${top})">
				<path class="skin" d="${plump(width, height)}"/><path class="paper" opacity="0.32" d="${plump(width, height)}"/>
				<path class="paper" opacity="0.45" d="${plump(width - 2, height - 1)}"/><path class="topping" d="${shape}"/><path class="paper" opacity="0.75" d="M${3 - width / 2} 2h2v1h-1v1h-1z"/>
				<g class="face" transform="translate(0 ${face})"><path class="cheeks" d="M-6 2h2v1h-2zM4 2h2v1h-2z"/>
					<path class="eye" d="M-3 0h1v2h-1z"/><path class="eye right" d="M2 0h1v2h-1z"/><path class="smile" d="M-1 2h2v1h-2z"/><path class="gasp" d="M-1 2h2v2h-2z"/></g></g></g>`;
			dumpling.firstChild.textContent = commits[index]?.message || '';
			top += height - 2;
			return dumpling;
		}).reverse();
	}

	// A stranger at the door. Each poke knocks a button off the coat, the third one
	// the coat: it was a stack of dango, one for each new change.
	function coat({ root, action, data, isOpen, byId, setText, backupAdvice }) {
		const confirm = byId('modal-confirm');
		const figure = root.querySelector('.poke-figure');
		const notes = root.querySelectorAll('.poke-notes p');
		const said = [
			['A button pops off.', 'It isn’t finished, so things can break.'],
			['Another button pops off.', backupAdvice()],
			['The coat falls off. It was a stack of dango, and they look at you.', 'You can go back to Stable or Experimental at any time.'],
		];
		const family = drawFamily(data.main_commits || []);
		let pokes = 0;
		let pause = null;
		const poke = (direction) => {
			figure.style.setProperty('--push', direction);
			figure.classList.remove('poked');
			void figure.offsetWidth;  // Starts the movement again.
			figure.classList.add('poked');
			if (pokes < 3) {
				const heard = document.createElement('span');
				heard.className = 'sr-only';
				heard.textContent = said[pokes][0];
				notes[pokes].append(heard, said[pokes][1]);
				pokes += 1;
				figure.classList.add(`poke-${pokes}`);
				if (pokes === 3) setText('modal-title', 'It’s a stack of dango in a coat');
			}
			if (pokes < 3 || !confirm.disabled) return;
			// Wait for a pause, so that quick pokes can't install anything. The focus
			// stays on the figure, so that slow ones with Enter can't either.
			clearTimeout(pause);
			pause = setTimeout(() => { if (isOpen()) confirm.disabled = false; }, 800);
		};
		// It is poked from the side the mouse is on, or towards the arrow key.
		const away = (event) => (event.clientX > figure.getBoundingClientRect().left + figure.offsetWidth / 2 ? -1 : 1);
		figure.addEventListener('pointermove', (event) => figure.style.setProperty('--push', away(event)));
		figure.addEventListener('click', (event) => poke(event.detail ? away(event) : 1));
		figure.addEventListener('keydown', (event) => {
			if (!/Left|Right/.test(event.key)) return;
			event.preventDefault();
			if (!event.repeat) poke(event.key === 'ArrowLeft' ? -1 : 1);
		});
		figure.style.setProperty('--top', family.length - 1);
		figure.querySelector('.family').append(...family);
		setText('modal-confirm', `${action} anyway`);
	}

	// The pop-up isn't finished either: put in its last three parts, the button
	// that installs too. One screw is left over.
	function parts({ root, action, isOpen, byId, backupAdvice }) {
		const confirm = byId('modal-confirm');
		const status = root.querySelector('[role="status"]');
		const loose = [...root.querySelectorAll('.loose')];
		root.querySelector('.part-exit').append(backupAdvice(), byId('modal-cancel'));
		root.querySelector('.part-install').prepend(confirm);
		status.textContent = `Put in the last three parts, then press ${action}.`;
		loose.forEach((part) => {
			const grip = part.querySelector('.part-grip');
			grip.setAttribute('aria-label', `Put in place: ${part.textContent}`);
			grip.addEventListener('pointerenter', () => grip.focus());
			carry(part, grip, byId('update-modal'));
			grip.addEventListener('click', async () => {
				part.classList.remove('loose');
				part.removeAttribute('style');
				grip.remove();
				const left = loose.filter((other) => other.matches('.loose'));
				left[0]?.querySelector('.part-grip').focus();
				const flight = part.getAnimations();
				await Promise.allSettled(flight.map((animation) => animation.finished));
				if (!isOpen()) return;
				if (flight.length) part.closest('.update-modal-card').animate({ translate: ['0 4px', '0 0'] }, { duration: 160, easing: 'steps(2)' });
				status.textContent = ['One screw left over. It’s probably fine.', 'One part to go.', 'Two parts to go.'][left.length];
				if (left.length) return;
				root.querySelectorAll('.part').forEach((element) => element.classList.add('whole'));
				confirm.disabled = false;
				// Unless the player has moved on to another button.
				if (document.activeElement === document.body) confirm.focus();
			});
		});
	}

	return { button, coat, parts };
})();
