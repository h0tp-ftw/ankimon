// Sprites: a fitting room. The curtain closes while a picture is fetched and
// opens on the one that has just been saved.
(() => {
	const SHIRT = 'M4 4h1v1h3V4h1v1h2v1h2v3h-2v7H2V9H0V6h2V5h2z';
	const HANGER = 'M5 0h3v2H7v1H6V2h1V1H5zM5 3h3v1H5zM3 4h2v1H3zM8 4h2v1H8zM1 5h2v1H1zM10 5h2v1h-2z';
	const RAIL = '<path fill="var(--line)" d="M0 1h156v1H0z"/>';
	const HUES = ['flying', 'grass', 'fire', 'water', 'fairy', 'steel', 'ghost'];
	const FOLDS = [36, 28, 20, 12, 8];  // Width of half the curtain, from closed to open.
	const still = matchMedia('(prefers-reduced-motion: reduce)');
	// Where the panels are so narrow that the date needs the booth's place, it stands under the rows.
	const narrow = matchMedia('(min-width: 536px) and (max-width: 629px), (min-width: 761px) and (max-width: 839px)');
	const place = ({ element }) => (narrow.matches ? document.querySelector('.update-content') : document.getElementById('new-sprites-title').parentElement).append(element);
	narrow.addEventListener('change', () => { if (room) place(room); });
	let room = null;
	let files = [];

	const shirt = (hue, x = 0) => `<g transform="translate(${x})"><path fill="var(--text-muted)" d="${HANGER}"/><path class="cloth" fill="var(--type-${hue})" d="${SHIRT}"/><path class="cloth" fill="var(--bg-dark)" opacity=".25" d="M9 9h2v7H2v-1h7z"/></g>`;
	const wardrobe = (count) => Array.from({ length: count }, (_, n) => shirt(HUES[n % HUES.length], n * 12)).join('');

	function build() {
		const element = document.createElement('div');
		element.className = 'fitting';
		element.setAttribute('aria-hidden', 'true');
		element.innerHTML = `<div class="fitting-booth">
			<svg class="fitting-clothes" viewBox="0 0 156 17" shape-rendering="crispEdges">${RAIL}${wardrobe(13)}</svg>
			<svg class="fitting-shirt" viewBox="0 0 36 17" shape-rendering="crispEdges">${RAIL}${shirt('fairy', 12)}</svg>
			<img alt=""><i class="fitting-curtain"></i><i class="fitting-curtain"></i></div>
			${'<i class="fitting-bulb"></i>'.repeat(10)}`;
		place({ element });
		const all = (selector) => [...element.querySelectorAll(selector)];
		all('.fitting-bulb').forEach((bulb, n) => { bulb.style.cssText = `--n: ${n}; --row: ${n >> 1}`; });
		return { element, curtains: all('.fitting-curtain'), bulbs: all('.fitting-bulb'), open: false, asked: '', next: null };
	}

	function leave() {
		const { element } = room;
		room = null;
		element.getAnimations({ subtree: true }).forEach((animation) => animation.cancel());
		element.remove();
	}

	// Leaving the tab cancels the animation, which ends the wait too.
	const wait = (element, frames, duration) => element.animate(frames, { duration }).finished.catch(() => {});

	async function draw(here, open) {
		if (here.open === open) return;
		here.open = open;
		here.element.classList.toggle('open', open);
		if (still.matches) return;
		const frames = FOLDS.map((width) => ({ width: `${width}px`, easing: 'steps(1)' }));
		if (!open) frames.reverse();
		await Promise.all(here.curtains.map((curtain) => wait(curtain, frames, 360)));
	}

	// A picture that can't be shown is a plain shirt.
	async function dress({ element }, { look, path = '' }) {
		if (look === 'picture') {
			const picture = element.querySelector('img');
			const file = still.matches ? path.replace(/_gif\/(.+)\.gif$/, '/$1.png') : path;
			picture.classList.toggle('whole', !/\/\d+\.png$/.test(file));
			picture.src = `../../user_files/sprites/${file.split('/').map(encodeURIComponent).join('/')}?v=${Date.now()}`;
			look = await picture.decode().then(() => 'picture', () => 'shirt');
			element.querySelector('.fitting-shirt [fill*=type]').setAttribute('fill', `var(--type-${HUES[Math.max(0, files.indexOf(path)) % HUES.length]})`);
		}
		element.dataset.look = look;
	}

	// One change behind the curtain at a time. Of all that came in meanwhile,
	// only the newest is next, so 2000 files are as calm as 7.
	async function ask(here, scene) {
		const asked = JSON.stringify(scene);
		if (here.asked === asked) return;
		here.asked = asked;
		here.next = scene;
		if (here.busy) return;
		here.busy = true;
		while (here.next && here === room) {
			const wanted = here.next;
			const { look, stay, fallen } = wanted;
			here.next = null;
			here.element.classList.remove('fallen');
			await draw(here, false);
			if (look) await dress(here, wanted);
			if (here !== room) break;
			here.element.classList.toggle('fallen', Boolean(fallen));
			if (!look || (still.matches && !stay)) continue;
			await draw(here, true);
			if (!stay) {
				await wait(here.element, null, 560);
				if (!here.next?.stay) await draw(here, false);
			}
		}
		here.busy = false;
	}

	window.updateAnimations['sprites-booth'] = ({ view, phase, percent, detail, files: found }) => {
		if (view !== 'sprites') {
			if (room) leave();
			return;
		}
		room ||= build();
		if (found) files = [...found.added, ...found.modified];
		const { element, bulbs } = room;
		element.dataset.phase = phase;
		if (phase === 'checking') element.style.setProperty('--shirt', Math.floor((percent || 0) / 10));
		// The bar still knows how far a failed update came.
		const reached = phase === 'done' ? 100 : phase === 'installing' ? percent || 0
			: phase === 'failed' ? document.querySelector('#update-progress progress').value : 0;
		bulbs.forEach((bulb, n) => bulb.classList.toggle('on', n < Math.floor(reached / 10)));
		const picture = (path) => (path ? { look: 'picture', path } : { look: 'hanger' });
		if (phase === 'checking') ask(room, { look: 'clothes', stay: true });
		else if (phase === 'installing') {
			// "Downloading (3/7)" means that the second file is saved.
			const at = Number(detail.match(/^Downloading \((\d+)/)?.[1] || (detail.startsWith('Saving') ? files.length + 1 : 0));
			ask(room, at > 1 ? picture(files[at - 2]) : { look: '' });
		} else if (phase === 'done') ask(room, { ...picture(files.at(-1)), stay: true });
		else if (phase === 'failed') ask(room, { look: 'hanger', stay: true, fallen: true });
		else if (phase === 'same') ask(room, { look: 'hanger', stay: true });
		// Before the update: one that will change, as it looks now.
		else if (phase === 'idle' && found) ask(room, { ...(found.modified.length ? picture(found.modified[0]) : { look: 'shirt' }), stay: true });
		else ask(room, { look: '' });
	};
})();
