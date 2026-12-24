(() => {
	'use strict';

	let bridge = null;
	let navBridge = null;
	let updateData = null;
	let loadError = '';
	let developerData = null;
	let developerLoading = false;
	let developerLoadError = '';
	let developerWarningShown = false;
	let access = { state: 'anonymous' };
	// Where the player is. The release tab is unknown until the data arrives.
	let section = 'releases';
	let selectedReleaseView = null;
	let selectedDeveloperView = 'source';
	let currentRow = null;
	// What each picker offers right now.
	let selectedRelease = '';
	let selectedSourceType = 'pr';
	let selectedTarget = '';
	const pickerPages = {};
	// The dialogue box asks this question unless an operation has something to say.
	let question = { text: 'Checking for updates' };
	let operation = null;
	// This view's box has held a button, so it keeps the room for one.
	let roomy = false;
	// The box's button had the focus before it was switched off or replaced.
	// Until there is a button again, the focus waits on the tab or section.
	let actionHadFocus = false;
	let waitingFocus = null;
	const busyOperations = new Set();
	let channelSaving = false;
	let branchCanUpdate = false;
	let gitPullAllowed = false;
	let gitHelp = '';
	let spriteCheck = { status: '' };
	let newestSpriteDate = '';
	let waiting = { version: false, sprites: null };  // What has the sparkle
	let toastTimer = null;
	let resetTimer = null;
	let modalArmTimer = null;
	// The open modal's opener and key handler, so a modal shown over another
	// one can take them over instead of stacking a second handler.
	let modalSession = null;
	// A pull request searched for by number that the loaded list lacks is
	// looked up on GitHub. For the rest of the session: the open ones found
	// (by number, oldest first), every other answer GitHub gave ('closed',
	// 'merged', 'not_found'), and the numbers still waiting for a reply. A
	// failed lookup (rate limit, offline) is kept for its search only, so
	// typing it again retries.
	const lookedUpPrs = new Map();
	const prLookupOutcomes = new Map();
	const prLookupsInFlight = new Set();
	let prLookupFailure = null;
	let prLookupTimer = null;
	const PR_LOOKUP_DELAY_MS = 350;
	const RATE_LIMIT_MESSAGE = 'GitHub’s hourly limit is used up';
	const OFFLINE_MESSAGE = 'Check your connection and try again.';
	const DROPDOWN_PAGE_SIZE = 50;
	const SECTIONS = { releases: 'Releases', sprites: 'Sprites', developer: 'Developer' };
	const CHANNEL_LABELS = { stable: 'Stable', experimental: 'Experimental', main: 'Pre-release' };
	const HIGH_RISK_UPDATE_MESSAGE = 'Unreleased changes can break Ankimon.';
	const HIGH_RISK_ARM_DELAY_MS = 800;
	// The releases go from safest to riskiest. Their tabs show the same gems.
	const VIEW_ICONS = {
		stable: 'grass-gem', experimental: 'electric-gem', 'pre-release': 'fire-gem',
		sprites: 'poke-doll', source: 'toxic-orb', current: 'toxic-orb',
	};
	const INSTALLS = ['latest-release-btn', 'branch-update-btn', 'developer-install-btn'];
	const SAVE_IS_KEPT = 'Your save and settings stay in place.';
	const SOURCES = {
		pr: {
			search: 'pull requests by number or title', none: 'No pull requests found',
			help: 'A pull request is a change that waits for review.',
			risk: 'This pull request may not have been reviewed yet.',
		},
		branch: {
			search: 'side branches', none: 'No side branches found',
			help: 'A side branch holds work that isn’t finished yet.',
			risk: 'This branch contains unreleased changes.',
		},
		tag: {
			search: 'tags', none: 'No tags found',
			help: 'A tag marks one version, including old test builds.',
			risk: 'This tag doesn’t match a published release.',
		},
	};
	// en-GB pins the "17 Nov 2026, 10:58" shape; the time zone is the viewer's.
	const DAY = { day: 'numeric', month: 'short', year: 'numeric' };
	const DAY_FORMAT = new Intl.DateTimeFormat('en-GB', DAY);
	const SOURCE_DATE_FORMAT = new Intl.DateTimeFormat('en-GB', { ...DAY, hour: '2-digit', minute: '2-digit', hour12: false });
	const requestCount = new Intl.NumberFormat().format;
	const resetClock = new Intl.DateTimeFormat([], { hour: '2-digit', minute: '2-digit' });
	const KEYCHAIN_LOCKED = ['Keychain locked', 'Keychain error -128'];  // -128 is Cancel.
	// It is open and still refuses. Only locking and unlocking it helps, which affects
	// every app, so say so first: Ankimon locks it only after this reason was shown.
	const KEYCHAIN_REFUSED = 'Keychain error -25293';

	// The reason names the password store and its error number, so a report says what went wrong.
	function accessWarning({ state, reason = '' }) {
		const why = reason && ` (${reason})`;
		return {
			session: keychainRefused({ state, reason }) ? 'Saved until Anki restarts.'
				: `Could not save the token${why}. It will only be saved until Anki restarts.`,
			rejected: 'GitHub rejected the token. Ankimon works without it until you replace it.',
			unavailable: `Could not read the saved token${why}. Restart Anki to try again, or replace it.`,
		}[state];
	}

	// Whether the keychain's password can help. After any other error macOS asks for none.
	function keychainRefused({ state, reason }) {
		return state === 'session' && [...KEYCHAIN_LOCKED, KEYCHAIN_REFUSED].includes(reason);
	}

	const byId = (id) => document.getElementById(id);
	const all = (selector) => [...document.querySelectorAll(selector)];
	const accessPanel = byId('github-access');
	const tokenInput = byId('github-token');
	const channelSelect = byId('channel-select');
	const sourceTypeSelect = byId('source-type-select');
	// Leaves the same text alone, so a screen reader doesn't repeat it.
	const setText = (id, value) => { if (byId(id).textContent !== value) byId(id).textContent = value; };
	// Each fact on a line is an element of its own, so that there is a gap between them.
	const setFacts = (id, facts) => byId(id).replaceChildren(...facts.filter(Boolean).flatMap((fact, index) => {
		const part = Object.assign(document.createElement('span'), { textContent: fact });
		return index ? [' ', part] : [part];
	}));
	const setVisible = (element, visible) => element.classList.toggle('hidden', !visible);
	const plural = (count, word) => `${requestCount(count)} ${word}${count === 1 ? '' : 's'}`;
	// Rendered at all: false for display:none on the element or any ancestor.
	const isShown = (element) => element.getClientRects().length > 0;

	// Sprites may still be downloading when the updater is first opened.
	all('.sidebar img, .px-tab img, #update-dialogue img').forEach((image) => {
		const hideMissing = () => image.classList.add('hidden');
		image.addEventListener('error', hideMissing);
		image.addEventListener('load', () => image.classList.remove('hidden'));
		if (image.complete && !image.naturalWidth) hideMissing();
	});

	function currentView() {
		if (section === 'releases') return selectedReleaseView || 'stable';
		return section === 'developer' ? selectedDeveloperView : section;
	}

	function renderPage() {
		const view = currentView();
		all('[data-views]').forEach((element) => {
			element.hidden = !element.dataset.views.split(' ').includes(view);
		});
		all('.update-tab-link').forEach((button) => button.setAttribute('aria-current', String(button.dataset.tab === section)));
		all('[data-release-view]').forEach((button) => button.setAttribute('aria-current', String(button.dataset.releaseView === selectedReleaseView)));
		all('[data-developer-view]').forEach((button) => button.setAttribute('aria-current', String(button.dataset.developerView === selectedDeveloperView)));
		setText('section-title', SECTIONS[section]);
		byId('section-select').value = section;
		// A newer commit on a side branch is installed under Developer.
		const isSideBranch = updateData?.channel === 'main' && Boolean(installedExternalSource());
		markSection('releases', waiting.version && !isSideBranch, 'A new version is waiting');
		markSection('developer', waiting.version && isSideBranch, 'A new version is waiting');
		markSection('sprites', waiting.sprites, 'New sprites are waiting');
		if (updateData) {
			setVisible(byId('developer-subtabs'), updateData.show_branch_views);
			renderVersion(updateData);
			renderChannel();
			if (view === 'sprites') renderSprites();
			else if (view === 'source') renderDeveloperTargets();
			else if (view === 'pre-release' || view === 'current') renderBranch(updateData);
			else renderReleases();
		}
		renderDialogue();
	}

	// The sparkle in the sidebar. A small window has a list instead, which says it.
	function markSection(name, found, label) {
		const mark = document.querySelector(`[data-tab="${name}"] .px-alert`);
		mark.hidden = !found;
		mark.setAttribute('aria-label', label);
		byId('section-select').querySelector(`[value="${name}"]`).textContent = SECTIONS[name] + (found ? ' (new)' : '');
	}

	// ---------- Dialogue box ----------
	function ask(text, detail = '', { action = '', label = '', same = false, error = false } = {}) {
		if (waiting.sprites && INSTALLS.includes(action)) detail += ' New sprites come with it.';
		question = { text, detail, action, label, same, error };
	}

	// When GitHub starts counting again, or '' if it isn't counting.
	function resetTime() {
		const time = new Date(access.reset * 1000);
		return access.limit && time > new Date() ? resetClock.format(time) : '';
	}

	// A token raises the limit. Whoever has one already, or has waited long
	// enough, can only try again.
	function askForToken(retry = { action: 'retry-btn' }) {
		const time = resetTime();
		if (time && access.state === 'anonymous') {
			ask(RATE_LIMIT_MESSAGE, `Try again after ${time}, or add a GitHub token for a higher limit.`, { action: 'token-offer-btn' });
		} else if (time || !access.limit) ask(RATE_LIMIT_MESSAGE, time ? `Try again after ${time}.` : 'Try again later.', retry);
		else ask('GitHub is counting from zero again', 'You can check again now.', retry);
	}

	// For a check that failed: what GitHub or the connection did, and Try again.
	function askToRetry(text, error) {
		ask(text, error === 'connection' ? OFFLINE_MESSAGE : 'GitHub had a problem. Try again later.', { action: 'retry-btn', error: true });
	}

	function loadingText(view) {
		if (busyOperations.has('load') || (!updateData && !loadError)) return 'Checking for updates';
		return view === 'source' && developerLoading ? 'Loading pull requests and branches' : '';
	}

	// The question with each row's help lies unseen behind the text, so the box is
	// always as high as the longest one and no row moves away from the mouse.
	function keepRoomForHelp(question, showBar) {
		byId('dialogue-room').replaceChildren(...(showBar || !updateData ? []
			: Object.keys(ROW_HELP).filter((id) => isShown(byId(id)))).map((id) => {
			const room = document.createElement('div');
			[question, ROW_HELP[id]()].forEach((text) => {
				room.append(Object.assign(document.createElement('p'), { textContent: text }));
			});
			return room;
		}));
	}

	// The box keeps its height while something runs and shows how it ended.
	function holdHeight(hold) {
		const box = byId('update-dialogue');
		box.style.minHeight = hold ? `${box.offsetHeight}px` : '';
	}

	// ---------- Animations ----------
	// Every section has several animations, which take turns. Some play in more than one.
	// Python names the one of each section, which stays the same until Anki restarts. Its
	// two files are loaded when its section opens: window.updateAnimations[name](state)
	// is called for every change and tidies up when another view is open.
	const ANIMATED = {
		stable: 'stable', experimental: 'experimental', 'pre-release': 'pre-release', sprites: 'sprites', source: 'developer', current: 'developer',
	};
	const animationFiles = new Map();
	let animation = null;  // The one on the page: { name, section, play, sheet }
	let animatedState = '';
	window.updateAnimations = {};

	function loadAnimation(name) {
		if (!animationFiles.has(name)) {
			const link = Object.assign(document.createElement('link'), { rel: 'stylesheet', href: `animations/${name}.css` });
			const script = Object.assign(document.createElement('script'), { src: `animations/${name}.js` });
			const loaded = (file) => new Promise((resolve, reject) => {
				file.onload = resolve;
				file.onerror = reject;
			});
			// The sheet is off until its animation is on the page. It is switched itself, because
			// a link that is switched on loads its file again, and can lose it for good.
			const styles = loaded(link).then(() => {
				link.sheet.disabled = true;
				return link.sheet;
			});
			// Without its files the page simply stays still.
			animationFiles.set(name, Promise.all([styles, loaded(script)]).then(([sheet]) => sheet, () => null));
			document.head.append(link, script);
		}
		return animationFiles.get(name);
	}

	// A guest from another section is told that its own view is open for as long as this one is.
	function playAnimation(state) {
		const { name, section, play } = animation;
		const open = ANIMATED[state.view] === section;
		const home = Object.keys(ANIMATED).find((view) => name.startsWith(`${ANIMATED[view]}-`));
		try {
			play({ ...state, section, view: name.startsWith(`${section}-`) ? state.view : open ? home : '' });
		} catch (error) {
			// An animation never gets in the way of an update. The page stays still from here on.
			animation.play = null;
			console.error(error);
			return;
		}
		// It has its turn when the player sees an install end well. After a failure, or when they were
		// somewhere else, it is still new.
		if (!operation) return;
		if (operation.watched && open && state.phase === 'done') bridge.animationPlayed(name);
		operation.watched = open && state.phase === 'installing';
		operation.begun ||= operation.watched;
	}

	function animate(state) {
		const section = ANIMATED[state.view];
		if (animation && animation.section !== section) {
			// It sees that its view is gone and clears up. Nothing on the page is still on its
			// way back then. The next visit has the same one.
			if (animation.play) playAnimation(state);
			document.getAnimations().filter((move) => move instanceof CSSTransition).forEach((move) => move.finish());
			if (animation.sheet) animation.sheet.disabled = true;
			animation = null;
		}
		const name = updateData?.animations?.[section];
		if (!animation && name) {
			const mine = animation = { name, section };
			loadAnimation(name).then((sheet) => {
				if (animation !== mine || !sheet) return;
				sheet.disabled = false;
				Object.assign(mine, { sheet, play: window.updateAnimations[name] });
				// An install that a pop-up started is quicker than these files. It has a beginning too.
				const now = JSON.parse(animatedState);
				if (now.phase === 'installing' && !operation.begun) playAnimation({ ...now, phase: 'idle', percent: null, detail: '' });
				playAnimation(now);
			});
			return;
		}
		if (animation?.play) playAnimation(state);
	}

	function animateSection(view, task, asked) {
		if (!updateData) return;
		const { state: source = {}, version } = updateData;
		const running = Boolean(task && !task.result);
		const state = JSON.stringify({
			view,
			phase: task?.result === 'complete' ? 'done' : task?.result === 'failure' ? 'failed'
				: running ? (task.installing ? 'installing' : 'checking') : asked.same ? 'same' : 'idle',
			percent: running ? task.percent ?? null : null,
			detail: running ? task.detail || '' : '',
			installed: version,
			offer: {
				source: { type: selectedSourceType, name: selectedTarget },
				current: { type: source.source_type, name: String(source.source_name || '') },
				sprites: { type: 'sprites', name: newestSpriteDate },
			}[view] || { type: 'release', name: selectedRelease },
			files: view === 'sprites' ? spriteCheck.files || null : null,
		});
		if (state === animatedState) return;
		animatedState = state;
		animate(JSON.parse(state));
	}

	// An operation in progress shows everywhere and says what it is for. Its
	// result shows only where it began.
	function renderDialogue() {
		const view = currentView();
		const loading = loadingText(view);
		const running = Boolean(operation && !operation.result);
		const task = running || operation?.view === view ? operation
			: loading ? { text: loading, percent: null } : null;
		const asked = loadError && !(updateData && ['sprites', 'source'].includes(view)) ? {
			text: 'Could not check for updates', detail: loadError, action: 'retry-btn', error: true,
		} : question;
		const { text, detail, error = false } = task || asked;
		const failed = task?.result === 'failure';
		const showBar = Boolean(task) && task.result !== 'complete';
		if (task?.result) task.seen = true;
		roomy ||= Boolean(asked.action || operation || view === 'source');
		byId('update-dialogue').classList.toggle('roomy', roomy);
		byId('update-dialogue').classList.toggle('working', showBar);
		setText('update-question', text);
		byId('update-question').classList.toggle('is-error', error || failed);
		setText('update-detail', (!showBar && ROW_HELP[currentRow?.id]?.()) || detail || '');
		keepRoomForHelp(text, showBar);
		byId('update-detail').title = showBar ? detail || '' : '';
		setVisible(byId('update-progress'), showBar);
		if (showBar) {
			const bar = byId('update-progress').querySelector('progress');
			const percent = failed ? task.percent || 0 : task.percent;
			bar.classList.toggle('failed', failed);
			if (percent === null) bar.removeAttribute('value');
			else bar.value = percent;
			byId('update-progress').querySelector('output').textContent = percent === null ? '' : `${percent}%`;
		}
		all('.dialogue-actions button').forEach((button) => {
			const shown = button.id === asked.action && !running && task?.result !== 'complete';
			setVisible(button, shown);
			if (shown && asked.label) button.textContent = asked.label;
		});
		byId('pair-arrow').classList.toggle('same', Boolean(asked.same));
		byId('pair-arrow').classList.toggle('moving', Boolean(running && operation.installing && operation.view === view));
		const icon = byId('update-dialogue').querySelector('img');
		const about = running ? operation.view : view;
		const source = icon.src.replace(/[^/]+$/, `${VIEW_ICONS[about]}.png`);
		if (icon.src !== source) icon.src = source;
		animateSection(view, running && operation.view !== view ? null : task, asked);
		const actions = document.querySelector('.dialogue-actions');
		actionHadFocus ||= actions.contains(document.activeElement);
		updateButtonStates();
		// Hand the focus to the button that took its place.
		const next = actions.querySelector('button:not(.hidden, :disabled)');
		const active = document.activeElement;
		if (actionHadFocus && !modalSession && (active === document.body || active === waitingFocus || actions.contains(active))) {
			if (next) {
				if (active !== next) next.focus();
			} else if (active !== waitingFocus) {
				focusTab() || focusSection();
				actionHadFocus = true;
				waitingFocus = document.activeElement;
			}
		}
	}

	// `text` says what the work is for and `detail` what it is doing. Python
	// ends some of its text with dots; none are shown.
	function setOperation(changes) {
		if (!operation || operation.result) {
			operation = { view: currentView(), percent: null };
			holdHeight(true);
		}
		Object.assign(operation, changes);
		['text', 'detail'].forEach((key) => {
			operation[key] = String(operation[key] || '').replace(/\s*(?:\.{3}|…)$/, '');
		});
		renderDialogue();
	}

	const setPercent = (value) => setOperation({ percent: Math.max(0, Math.min(100, Number(value) || 0)) });

	function finishOperation(success, message, detail) {
		setOperation(success ? { result: 'complete', text: 'Update complete', detail } : { result: 'failure', text: message, detail: '' });
	}

	// A result that came in while the player was elsewhere waits for them.
	function forgetResult() {
		if (operation?.seen) operation = null;
	}

	function updateButtonStates() {
		const busy = busyOperations.size > 0;
		// What is being installed stays in the pair until that is done.
		const locked = Boolean(operation && !operation.result && operation.view === currentView());
		byId('release-select').querySelector('.custom-select-trigger').disabled = locked || !selectedRelease;
		byId('source-target-trigger').disabled = locked || !developerData || !selectedTarget;
		all('#source-type-row .px-stepper > *').forEach((control) => { control.disabled = locked; });
		tokenInput.readOnly = busyOperations.has('github-token');  // Disabling it would drop the focus.
		byId('github-token-save').disabled = busy || !tokenInput.value.trim();
		byId('github-token-remove').disabled = busy;
		byId('github-token-keep').disabled = busyOperations.has('keychain') || busyOperations.has('github-token');
		byId('git-pull-btn').disabled = busy || !gitPullAllowed;
		all('.dialogue-actions button').forEach((button) => { button.disabled = busy && button.id !== 'token-offer-btn'; });
	}

	// ---------- Rows ----------
	// The dialogue box explains the row with the cursor on its second line.
	const ROW_HELP = {
		'channel-row': () => {
			const { channel, state } = updateData;
			const branch = state?.source_type === 'branch' && state.source_name;
			if (channel !== 'main') {
				return selectedReleaseView === 'pre-release' && branch !== 'main' ? 'To hear about Pre-release, install it first.'
					: `You’ll hear about new ${CHANNEL_LABELS[channel]} releases.`;
			}
			if (!branch && state?.source_type) return 'Messages start again when you install Pre-release.';
			return branch && branch !== 'main' ? `You’ll hear about new changes on ${branch}.` : 'You’ll hear about every new change.';
		},
		'branch-snooze-row': () => Number(updateData.skip_until) > Date.now() / 1000
			? `No update messages until ${DAY_FORMAT.format(updateData.skip_until * 1000)}.`
			: 'Hides update messages for a week.',
		'sprites-snooze-row': () => updateData?.sprite_snoozed
			? 'No sparkle for new sprites this week.' : 'Hides the sparkle for new sprites for a week.',
		'source-type-row': () => SOURCES[selectedSourceType].help,
		'token-row': () => accessPanel.open ? 'Use a fine-grained token with public read access.'
			: `A token raises GitHub’s limit.${resetTime() ? ` ${requestCount(access.remaining)}/${requestCount(access.limit)} checks left.` : ''}`,
		'warning-row': () => 'What untested code can do to your save.',
		'git-row': () => gitHelp,
	};

	// The token editor belongs to the row that opens it.
	const rowOf = (element) => element.closest('.px-row') || element.closest('details')?.querySelector('.px-row');

	function selectRow(row) {
		if (row === currentRow) return;
		currentRow?.classList.remove('current');
		currentRow = row;
		row?.classList.add('current');
		renderDialogue();
	}

	function setSwitch(id, on) {
		byId(id).setAttribute('aria-pressed', String(on));
		setText(id, on ? 'On' : 'Off');
	}

	// Settings' named choices: the arrows skip a choice that can't be made.
	function wireStepper(select, onChange) {
		const [previous, next] = select.parentElement.querySelectorAll('.px-arrow');
		const step = (offset) => {
			const choices = [...select.options].filter((option) => option.selected || !option.disabled);
			const index = choices.findIndex((option) => option.selected) + offset;
			select.value = choices[(index + choices.length) % choices.length].value;
			onChange();
		};
		previous.addEventListener('click', () => step(-1));
		next.addEventListener('click', () => step(1));
		select.addEventListener('change', onChange);
	}

	function showToast(message, isError = false) {
		const toast = byId('toast');
		toast.textContent = message;
		toast.classList.toggle('error', isError);
		toast.classList.add('visible');
		clearTimeout(toastTimer);
		toastTimer = setTimeout(() => toast.classList.remove('visible'), 3000);
	}

	// ---------- Pop-ups ----------
	// The controls in the modal card a Tab can land on right now; the delayed
	// confirm button joins once it is armed.
	function modalControls(card) {
		return [...card.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]')]
			.filter((element) => element.tabIndex >= 0 && !element.disabled && isShown(element));
	}

	// Back to the control that opened the modal; if it has since been
	// disabled, hidden or removed, to the dialogue box's button, then the open
	// tab or section.
	function restoreFocusAfterModal(opener) {
		const canFocus = (element) => Boolean(element) &&
			element !== document.body &&
			element.isConnected &&
			!element.disabled &&
			typeof element.focus === 'function' &&
			isShown(element) &&
			!element.closest('[inert]');
		const target = [
			opener,
			...all('.dialogue-actions button'),
			...all('.branch-subtab[aria-current="true"], .update-tab-link[aria-current="true"]'),
			byId('section-select'),
		].find(canFocus);
		if (target) target.focus();
	}

	function checkboxRow(text, checked = false) {
		const row = document.createElement('label');
		row.className = 'check-row px-tile';
		const checkbox = document.createElement('input');
		checkbox.type = 'checkbox';
		checkbox.className = 'px-switch';
		checkbox.checked = checked;
		const paint = () => checkbox.setAttribute('aria-checked', String(checkbox.checked));
		checkbox.addEventListener('change', paint);
		paint();
		row.append(checkbox, text);
		return { row, checkbox };
	}

	function showModal(title, message, confirmLabel, onConfirm, { showCancel = true, requireTrust = false, step = '' } = {}) {
		const modal = byId('update-modal');
		const confirm = byId('modal-confirm');
		const cancel = byId('modal-cancel');
		// A modal shown while another is open replaces it: drop the old key
		// handler and keep the first opener, so focus still goes back there.
		let opener = document.activeElement;
		if (modalSession) {
			opener = modalSession.opener;
			modalSession.detach();
			modalSession = null;
		}
		if (opener && modal.contains(opener)) opener = null;
		setText('modal-title', title);
		const messageElement = byId('modal-message');
		if (typeof message === 'string') {
			const paragraph = document.createElement('p');
			paragraph.textContent = message;
			message = paragraph;
		}
		// A pre-release step may have moved the buttons.
		modal.querySelector('.modal-actions').append(cancel, confirm);
		messageElement.replaceChildren(message);
		setText('modal-cancel', step ? 'Not now' : 'Cancel');
		setText('modal-confirm', confirmLabel);
		setVisible(cancel, showCancel);
		modal.classList.remove('hidden');
		const modalCard = modal.querySelector('.update-modal-card');
		modalCard.dataset.step = step;
		modalCard.scrollTop = 0;
		messageElement.scrollTop = 0;
		clearTimeout(modalArmTimer);
		confirm.disabled = requireTrust || Boolean(step);  // The step enables it at its end.
		if (requireTrust) {
			// Keep both deliberate actions in one dialog. A fast second click
			// cannot install the source, even if the switch is on.
			const { row, checkbox } = checkboxRow('I trust this source');
			messageElement.appendChild(row);
			let armed = false;
			const syncTrust = () => { confirm.disabled = !armed || !checkbox.checked; };
			checkbox.addEventListener('change', syncTrust);
			modalArmTimer = setTimeout(() => {
				armed = true;
				syncTrust();
			}, HIGH_RISK_ARM_DELAY_MS);
		}
		// The page behind the modal is inert while it is open: no focus, no
		// clicks, hidden from assistive tech.
		const appContainer = document.querySelector('.app-container');
		const onKey = (event) => {
			if (event.key === 'Escape') {
				close();
				return;
			}
			// In a step the arrow keys move too, and Enter held down counts once.
			if (step && event.repeat && event.key === 'Enter') event.preventDefault();
			const arrow = step && !event.defaultPrevented && /^Arrow/.test(event.key);
			if (event.key !== 'Tab' && !arrow) return;
			// Tab and Shift+Tab cycle through the card's controls only; a focus
			// that strayed outside the card (a click on the backdrop) comes back.
			event.preventDefault();
			const controls = modalControls(modalCard);
			if (!controls.length) return;
			const index = controls.indexOf(document.activeElement);
			const back = event.shiftKey || /Up|Left/.test(event.key);
			const next = index < 0
				? controls[back ? controls.length - 1 : 0]
				: controls[(index + (back ? -1 : 1) + controls.length) % controls.length];
			next.focus();
		};
		const close = () => {
			modal.classList.add('hidden');
			clearTimeout(modalArmTimer);
			confirm.disabled = false;
			confirm.onclick = null;
			cancel.onclick = null;
			document.removeEventListener('keydown', onKey);
			modalSession = null;
			// Leave inert first: nothing inside an inert page can take focus.
			if (appContainer) appContainer.removeAttribute('inert');
			restoreFocusAfterModal(opener);
		};
		confirm.onclick = () => {
			if (confirm.disabled) return;
			close();
			if (onConfirm) onConfirm();
		};
		cancel.onclick = close;
		document.addEventListener('keydown', onKey);
		modalSession = {
			opener,
			close,
			detach: () => document.removeEventListener('keydown', onKey),
		};
		if (appContainer) appContainer.setAttribute('inert', '');
		(step ? messageElement.querySelector('button') : showCancel ? cancel : confirm).focus();
	}

	function setCodeError(message, traceback) {
		setText('code-error-traceback', traceback || message || 'No traceback was provided.');
		byId('code-error').classList.remove('hidden');
	}

	// ---------- GitHub token ----------
	function tokenFeedback(message, isError = false, canKeep = false) {
		setText('github-token-feedback', message || '');
		setVisible(byId('github-token-keep'), canKeep);
		byId('github-token-feedback').classList.toggle('is-error', isError);
		tokenInput.setAttribute('aria-invalid', String(isError));
	}

	let savingToken = false;

	function showAccessWarning() {
		tokenFeedback(accessWarning(access), false, keychainRefused(access));
	}

	function openTokenEditor() {
		if (section !== 'developer') switchTab('developer');
		accessPanel.open = true;
		tokenInput.focus();
		accessPanel.scrollIntoView({ block: 'nearest' });
	}

	window.onGitHubAccess = (status) => {
		const { state } = status;
		const labels = {
			anonymous: 'Not set', saved: 'Saved', session: 'This session',
			rejected: 'Expired', unavailable: 'Unavailable',
		};
		const previous = access.state;
		access = status;
		clearTimeout(resetTimer);
		if (resetTime()) resetTimer = setTimeout(renderPage, status.reset * 1000 - Date.now() + 1000);
		setText('github-token-state', labels[state]);
		const configured = state !== 'anonymous';
		setVisible(byId('github-token-remove'), configured);
		tokenInput.placeholder = configured
			? 'Paste a replacement token'
			: 'Paste a personal access token';
		setText('github-token-save', configured ? 'Replace' : 'Save');
		if (previous !== state) {
			showAccessWarning();
			if (accessWarning(status)) accessPanel.open = true;
		}
	};

	window.onGitHubTokenChanged = ({ error }) => {
		const messages = {
			format: 'Paste just the token, without spaces or a prefix such as Bearer.',
			invalid: 'GitHub rejected this token. Check the value and its expiration date.',
			denied: 'GitHub blocked verification. Check public read access or try again later.',
			connection: 'Could not reach GitHub to verify the token. Try again later.',
			storage: 'Could not update the token. Check your system password manager.',
			busy: 'Wait for the current update check to finish, then try again.',
		};
		// Only right after a save, and never over something else.
		const ask = savingToken && !error && keychainRefused(access)
			&& section === 'developer' && !modalSession && !document.hidden;
		savingToken = false;
		if (error) {
			accessPanel.open = true;
			tokenFeedback(messages[error], true);
			tokenInput.focus();
			return;
		}
		const { state } = access;
		showAccessWarning();
		if (state !== 'session') {
			accessPanel.open = false;
			if (accessPanel.contains(document.activeElement)) accessPanel.querySelector('summary').focus();
		}
		if (!ask) {
			showToast(state === 'anonymous' ? 'Token removed' :
				state === 'session' ? 'Token active for this session' : 'GitHub token saved');
		}
		developerData = null;
		developerLoading = true;
		if (prLookupFailure) {
			prLookupFailure = null;
			byId('pr-search').value = '';
		}
		if (spriteCheck.status === 'rate_limited') spriteCheck = { status: '' };
		renderPage();
		if (ask) askToKeepToken();
	};

	// A Mac did not save the token. Ask before macOS wants a password, so that it is
	// clear why, and show in the same pop-up how it went.
	let keepSession = null;

	function askToKeepToken() {
		const template = byId('step-keep-token');
		showModal(template.title, template.content.cloneNode(true), '', null, { showCancel: false, step: 'keep-token' });
		const session = keepSession = modalSession;
		const modal = byId('update-modal');
		const choices = [byId('keep-forever'), byId('keep-until-restart')];
		describeSession();
		if (access.reason === KEYCHAIN_REFUSED) setText('keep-note', 'Your Mac locks your keychain, then asks for its password');
		choices.forEach((choice) => {
			choice.addEventListener('focus', () => choices.forEach((other) => {
				other.parentElement.classList.toggle('current', other === choice);
			}));
			choice.addEventListener('mouseenter', () => choice.focus());
		});
		choices[0].addEventListener('click', () => {
			waitForKeychain(true, 'Waiting for your Mac');
			bridge.unlockKeychain();
		});
		choices[1].addEventListener('click', session.close);
		modal.addEventListener('click', function outside(event) {
			if (modalSession !== session) modal.removeEventListener('click', outside);
			else if (event.target === modal) session.close();
		});
	}

	function describeSession() {
		byId('keep-until-restart').querySelector('small').textContent = KEYCHAIN_LOCKED.includes(access.reason)
			? 'Your keychain stays locked' : 'Your Mac refused to save it';
	}

	function waitForKeychain(waiting, note) {
		byId('keep-forever').disabled = byId('keep-until-restart').disabled = waiting;
		setText('keep-note', note);
	}

	window.onKeychainAnswer = () => {
		const asking = Boolean(modalSession) && modalSession === keepSession;
		showAccessWarning();
		if (access.state === 'session') {
			if (!asking) return;
			waitForKeychain(false, KEYCHAIN_LOCKED.includes(access.reason) ? 'Your keychain is still locked'
				: access.reason === KEYCHAIN_REFUSED ? 'Not saved (error -25293). To try again, your Mac locks your keychain and asks for its password'
					: `Your Mac did not save it${access.reason ? ` (${access.reason})` : ''}`);
			describeSession();
			byId('keep-forever').focus();
			return;
		}
		if (asking) modalSession.close();
		if (access.state !== 'saved') return;
		// The link that opened the pop-up is gone, so something else takes the focus.
		const takeFocus = asking || accessPanel.contains(document.activeElement);
		// Closing the editor would clear another token that is being entered.
		const entering = Boolean(tokenInput.value);
		if (!entering) accessPanel.open = false;
		if (takeFocus) (entering ? tokenInput : accessPanel.querySelector('summary')).focus();
		showToast('GitHub token saved');
	};

	function clearTokenInput() {
		tokenInput.value = '';
		byId('github-token-save').disabled = true;
	}

	tokenInput.addEventListener('input', updateButtonStates);
	tokenInput.addEventListener('keydown', (event) => {
		if (event.key === 'Enter') byId('github-token-save').click();
		if (event.key === 'Escape') {
			clearTokenInput();
			accessPanel.open = false;
			accessPanel.querySelector('summary').focus();
		}
	});
	accessPanel.addEventListener('toggle', () => {
		if (!accessPanel.open) clearTokenInput();
		else if (accessPanel.contains(document.activeElement)) accessPanel.scrollIntoView({ block: 'nearest' });
		renderDialogue();
	});
	document.addEventListener('visibilitychange', () => {
		if (document.hidden) clearTokenInput();
	});
	byId('github-token-create').addEventListener('click', () => {
		if (bridge) bridge.openGitHubTokenPage((opened) => {
			if (!opened) showToast('Could not open GitHub token settings.', true);
		});
	});
	byId('github-token-save').addEventListener('click', () => {
		if (!bridge || !tokenInput.value.trim()) return;
		savingToken = true;
		bridge.setGitHubToken(tokenInput.value);
		clearTokenInput();
		tokenInput.focus();
		tokenFeedback('Checking the token with GitHub');
	});
	byId('github-token-remove').addEventListener('click', () => {
		if (!bridge) return;
		showModal('Remove GitHub token?', 'Ankimon will check for updates without it. The token will still exist on GitHub.', 'Remove', () => {
			clearTokenInput();
			tokenInput.focus();
			bridge.setGitHubToken('');
		});
	});

	byId('github-token-keep').addEventListener('click', () => {
		if (bridge) askToKeepToken();
	});

	// ---------- Pickers ----------
	function closeDropdown(dropdown) {
		dropdown.classList.remove('open');
		dropdown.querySelector('.custom-select-menu').classList.add('hidden');
		dropdown.querySelector('.custom-select-trigger').setAttribute('aria-expanded', 'false');
		dropdown.classList.remove('opens-up');
	}

	// Keep the picker anchored to the field. Only its options scroll, so the
	// search box and page controls stay in reach in a short window.
	function syncDropdownScrollSpace() {
		const dropdown = document.querySelector('.custom-select.open');
		if (!dropdown) return;
		const bounds = document.querySelector('.content-scroll').getBoundingClientRect();
		const field = dropdown.getBoundingClientRect();
		const above = field.top - bounds.top - 16;
		const below = bounds.bottom - field.bottom - 16;
		// Very short windows have room for a picker only if it overlaps its
		// trigger. Keep both the search field and page controls on screen.
		const overlap = Math.max(above, below) < 160;
		const opensUp = !overlap && below < 300 && above > below;
		const height = overlap ? bounds.height - 16 : opensUp ? above : below;
		dropdown.classList.toggle('opens-up', opensUp);
		dropdown.style.setProperty('--menu-height', `${height}px`);
		if (overlap) dropdown.style.setProperty('--menu-top', `${bounds.top + 8 - field.top}px`);
		else dropdown.style.removeProperty('--menu-top');
	}

	function closeDropdowns(except = null) {
		document.querySelectorAll('.custom-select.open').forEach((dropdown) => {
			if (dropdown !== except) closeDropdown(dropdown);
		});
	}

	function dropdownOptions(dropdown) {
		return [...dropdown.querySelectorAll('.custom-select-option')];
	}

	// The choice with the cursor is remembered by value, so it survives the
	// list re-rendering on a search, a page change or a reload.
	function highlightOption(dropdown, option, scroll = true) {
		dropdownOptions(dropdown).forEach((item) => {
			item.classList.toggle('current', item === option);
		});
		dropdown.dataset.activeValue = option ? option.dataset.value : '';
		if (option && scroll) option.scrollIntoView({ block: 'nearest' });
	}

	function restoreHighlight(dropdown) {
		if (!dropdown.classList.contains('open')) return;
		const options = dropdownOptions(dropdown);
		const kept = options.find((option) => option.dataset.value === dropdown.dataset.activeValue);
		highlightOption(dropdown, kept || options[0] || null, false);
	}

	function wireDropdown(dropdown) {
		const trigger = dropdown.querySelector('.custom-select-trigger');
		const menu = dropdown.querySelector('.custom-select-menu');
		const search = menu.querySelector('input[type="search"]');
		const openDropdown = () => {
			closeDropdowns(dropdown);
			dropdown.classList.add('open');
			menu.classList.remove('hidden');
			trigger.setAttribute('aria-expanded', 'true');
			menu.querySelector('.custom-select-options').scrollTop = 0;
			syncDropdownScrollSpace();
			const choices = dropdownOptions(dropdown);
			highlightOption(
				dropdown,
				choices.find((option) => option.getAttribute('aria-selected') === 'true') ||
					choices[0] || null,
			);
			search.focus();
		};
		trigger.addEventListener('click', (event) => {
			event.stopPropagation();
			if (dropdown.classList.contains('open')) {
				closeDropdown(dropdown);
				return;
			}
			openDropdown();
		});
		// Closed: Enter or Space on the trigger opens the menu; the arrow keys
		// leave it, as they do in Settings.
		// Open: ArrowUp/ArrowDown move the highlight, Home/End jump to the ends,
		// Enter picks the highlighted option and Escape closes; both return
		// focus to the trigger. Typing (Space included) still goes to the search
		// box, and options and page buttons keep their own Enter.
		dropdown.addEventListener('keydown', (event) => {
			if (event.altKey || event.ctrlKey || event.metaKey) return;
			const onTrigger = event.target === trigger;
			if (!dropdown.classList.contains('open')) return;
			const options = dropdownOptions(dropdown);
			const current = options.findIndex((option) => option.classList.contains('current'));
			let next = null;
			if (event.key === 'Escape') {
				event.preventDefault();
				closeDropdown(dropdown);
				trigger.focus();
				return;
			} else if (event.key === 'Enter' || event.key === ' ') {
				const picks = onTrigger || (event.key === 'Enter' && event.target === search);
				if (!picks) return;
				event.preventDefault();
				if (current >= 0) {
					options[current].click();
				} else if (onTrigger) {
					closeDropdown(dropdown);
				}
				return;
			} else if (event.key === 'ArrowDown') {
				next = options[Math.min(options.length - 1, current + 1)];
			} else if (event.key === 'ArrowUp') {
				next = options[Math.max(0, current - 1)];
			} else if ((event.key === 'Home' || event.key === 'End') && !event.shiftKey) {
				next = event.key === 'Home' ? options[0] : options[options.length - 1];
			} else {
				return;
			}
			event.preventDefault();
			// Past the last or first one, go on to the next page.
			const [previousPage, nextPage] = menu.querySelectorAll('.dropdown-pagination button');
			const turn = next === options[current] && { ArrowDown: nextPage, ArrowUp: previousPage }[event.key];
			if (turn && isShown(turn) && !turn.disabled) {
				turn.click();
				next = dropdownOptions(dropdown).at(turn === nextPage ? 0 : -1);
				search.focus();
			}
			if (!next) return;
			highlightOption(dropdown, next);
			// An option reached with Tab keeps the focus moving with the highlight.
			if (options.includes(event.target)) next.focus();
		});
		menu.addEventListener('focusin', (event) => {
			const option = event.target.closest('.custom-select-option');
			if (option) highlightOption(dropdown, option, false);
		});
		// The cursor goes to the choice under the mouse, and typing still searches.
		menu.addEventListener('pointermove', (event) => {
			const option = event.pointerType === 'mouse' && event.target.closest('.custom-select-option');
			if (option && !option.classList.contains('current')) highlightOption(dropdown, option, false);
		});
		// Tabbing away closes the menu. A click on the menu's empty space moves
		// focus nowhere (no relatedTarget) and leaves it open.
		dropdown.addEventListener('focusout', (event) => {
			if (dropdown.classList.contains('open') && event.relatedTarget &&
				!dropdown.contains(event.relatedTarget)) {
				closeDropdown(dropdown);
			}
		});
		menu.addEventListener('click', (event) => {
			event.stopPropagation();
			// A page button that just became disabled has dropped focus; keep it
			// in the menu so the keyboard still works there.
			const pageButton = event.target.closest('.dropdown-pagination button');
			if (pageButton && pageButton.disabled) search.focus();
		});
	}

	// One page of a picker's list. An entry's note stands at the right, such as
	// a release's date.
	function renderOptions(dropdownId, entries, selectedValue, emptyMessage, onSelect) {
		const dropdown = byId(dropdownId);
		const options = dropdown.querySelector('.custom-select-options');
		const pageCount = Math.max(1, Math.ceil(entries.length / DROPDOWN_PAGE_SIZE));
		const page = pickerPages[dropdownId] = Math.min(pickerPages[dropdownId] || 0, pageCount - 1);
		const first = page * DROPDOWN_PAGE_SIZE;
		const visibleEntries = entries.slice(first, first + DROPDOWN_PAGE_SIZE);
		const [previous, next] = dropdown.querySelectorAll('.dropdown-pagination button');
		setVisible(dropdown.querySelector('.dropdown-pagination'), pageCount > 1);
		previous.disabled = page === 0;
		next.disabled = page >= pageCount - 1;
		dropdown.querySelector('.page-summary').textContent = `${first + 1} to ${first + visibleEntries.length} of ${entries.length}`;
		options.replaceChildren(...visibleEntries.map((entry) => {
			const option = document.createElement('button');
			option.type = 'button';
			option.className = 'custom-select-option';
			option.setAttribute('role', 'option');
			option.setAttribute('aria-selected', String(entry.value === selectedValue));
			option.dataset.value = entry.value;
			if (entry.note) option.dataset.note = entry.note;
			const name = document.createElement('span');
			name.className = 'px-name';
			const label = document.createElement('span');
			label.textContent = entry.label;
			if (entry.number) {
				const number = document.createElement('b');
				number.textContent = `#${entry.number}`;
				name.append(number, ' ');
			}
			name.append(label);
			option.append(name);
			option.addEventListener('click', () => {
				closeDropdown(dropdown);
				forgetResult();
				onSelect(entry.value);
				// A pick hands focus back to the dropdown it was made in.
				dropdown.querySelector('.custom-select-trigger').focus();
			});
			return option;
		}));
		if (!entries.length) showOptionsNotice(dropdown, emptyMessage);
		restoreHighlight(dropdown);
		syncDropdownScrollSpace();
	}

	// A line in place of the list. It is not an option, so the keyboard skips it.
	function showOptionsNotice(dropdown, message) {
		const line = document.createElement('p');
		line.className = 'custom-select-empty';
		line.textContent = message;
		dropdown.querySelector('.custom-select-empty')?.remove();
		dropdown.querySelector('.custom-select-options').prepend(line);
	}

	// ---------- Installed ----------
	// One format for every installed-source date, in the viewer's local time:
	// "17 Nov 2026, 10:58". Returns '' for a missing or unparseable value.
	function formatSourceDate(value, format = SOURCE_DATE_FORMAT) {
		if (value === null || value === undefined || value === '') return '';
		const date = new Date(value);
		return Number.isNaN(date.getTime()) ? '' : format.format(date);
	}

	// The day, with the time on a tooltip.
	function setDay(id, value) {
		setText(id, formatSourceDate(value, DAY_FORMAT));
		byId(id).title = formatSourceDate(value);
	}

	function renderVersion(data) {
		const { source_type: type, source_name: name } = data.state || {};
		const number = data.version === 'unknown' ? '' : data.version;
		const channel = number && (data.experimental_build ? 'Experimental' : 'Stable');
		const commit = String(data.local_sha || '').slice(0, 7);
		// A release goes by its number. For anything else the number only says
		// which release it grew from.
		let version = '';
		if (data.git_clone) version = data.active_branch === 'detached' ? 'Detached commit' : `Git branch ${data.active_branch}`;
		else if (type === 'branch') version = name === 'main' ? 'Pre-release' : `Branch ${name}`;
		else if (type === 'pr') version = `PR #${name}`;
		else if (type === 'tag') version = `Tag ${name}`;
		const release = data.releases.find(isInstalledRelease);
		const day = formatSourceDate(release?.published_at || data.commit_date, DAY_FORMAT);
		const title = version || number || 'Unknown version';
		byId('installed-version').replaceChildren(section === 'developer' && (type || data.git_clone) && data.active_branch !== 'detached'
			? sourceLink(sourceLinkTarget('installed'), title) : title);
		byId('installed-version').title = title;
		setFacts('installed-from', version ? [number, commit, day] : [channel, day]);

		setVisible(document.querySelector('.source-details'), Boolean(type || data.git_clone));
		setText('version-label', version ? 'Version' : 'Release');
		setText('version-number', (version ? number : channel) || 'Unknown');
		const mainCommit = data.main_commit_sha || (type === 'branch' && name === 'main' ? data.local_sha : '');
		setText('installed-commit', commit || 'Unknown');
		setDay('commit-date', data.commit_date);
		all('.pre-release-source-row').forEach((element) => setVisible(element, data.show_branch_views));
		setText('pre-release-commit', String(mainCommit || '').slice(0, 7) || 'Unknown');
		setDay('pre-release-commit-date', data.main_commit_date);
		setText('last-update-installed', Number(data.installed_at) > 0 ? formatSourceDate(data.installed_at * 1000) : 'Never');
	}

	function isMainInstalled(data) {
		if (data.git_clone) return data.git_info?.branch === 'main';
		return data.state?.source_type === 'branch' && (data.state.source_name || 'main') === 'main';
	}

	function isInstalledRelease(release) {
		if (!release || !updateData) return false;
		const source = updateData.state || {};
		if (updateData.git_clone || source.source_type === 'branch' || source.source_type === 'pr') {
			return false;
		}
		return release.name === (source.source_name || updateData.version);
	}

	// ---------- Releases ----------
	function channelReleases() {
		return (updateData?.releases || []).filter((release) => release.channel === selectedReleaseView);
	}

	function renderReleases() {
		const list = channelReleases();
		const channel = CHANNEL_LABELS[selectedReleaseView];
		const latest = list.find((release) => release.latest) || list[0];
		const release = list.find((entry) => entry.name === selectedRelease) || latest;
		selectedRelease = release?.name || '';
		setText('latest-release-title', channel);
		setVisible(byId('release-badge'), Boolean(release?.older));
		setText('release-date', formatSourceDate(release?.published_at, DAY_FORMAT));
		setVisible(byId('release-notes'), Boolean(release));
		setText('release-value', release ? release.name : 'Not available');
		renderReleaseOptions();

		const { releases_error: error, version } = updateData;
		const replacing = installedExternalSource();
		const install = { action: 'latest-release-btn', label: `Install ${selectedRelease}` };
		if (error === 'rate_limited') askForToken();
		else if (!release && error) askToRetry('Could not check for updates', error);
		else if (!release) ask(`There are no ${channel} releases yet`);
		else if (isInstalledRelease(release)) {
			ask(release === latest ? 'You’re up to date' : `You already have ${release.name}`,
				`${latest.name} is the newest ${channel} release.`, { same: true });
		} else if (release.older) {
			ask(`${release.name} is older than your ${version}. Install it anyway?`, 'Newer features and save data may not work in it.', install);
		} else if (release.name === version) {
			ask(`Go back to the published ${version}?`, replacing ? `This will replace ${nameOf(replacing)}.`
				: 'You’ll lose the changes made since this release.', install);
		} else {
			ask(version === 'unknown' ? `Install ${release.name}?` : `${release.name} is newer than yours. Install it now?`, replacing ? `This will replace ${nameOf(replacing)}.` : SAVE_IS_KEPT, install);
		}
	}

	function renderReleaseOptions() {
		const search = normalizeTagSearch(byId('release-select').querySelector('.custom-select-search').value.trim());
		renderOptions(
			'release-select',
			channelReleases()
				.filter((release) => normalizeTagSearch(release.name).includes(search))
				.map((release) => ({
					value: release.name, label: release.name,
					note: isInstalledRelease(release) ? 'Installed' : formatSourceDate(release.published_at, DAY_FORMAT),
				})),
			selectedRelease,
			'No matching releases',
			(name) => {
				selectedRelease = name;
				renderPage();
			},
		);
	}

	// Browsing versions never opts the user into a different update feed.
	function renderChannel() {
		const { channel, state, git_clone: gitClone, skip_until: skipUntil } = updateData;
		const branch = state?.source_type === 'branch' && state.source_name;
		setVisible(byId('channel-settings'), !gitClone);
		// The startup poll follows an installed branch only.
		const main = channelSelect.querySelector('[value="main"]');
		main.disabled = branch !== 'main';
		main.textContent = channel === 'main' && branch && branch !== 'main' ? 'This branch' : CHANNEL_LABELS.main;
		if (!channelSaving) channelSelect.value = channel;
		setSwitch('branch-snooze', Number(skipUntil) > Date.now() / 1000);
		setSwitch('sprites-snooze', Boolean(updateData.sprite_snoozed));
	}

	function saveChannel() {
		const target = channelSelect.value;
		if (!bridge || channelSaving || target === updateData.channel) return;
		channelSaving = true;
		bridge.setChannel(target, (saved) => {
			channelSaving = false;
			if (saved) updateData.channel = target;
			else showToast('Could not save the update channel. Try again.', true);
			// The player took another choice while this one was being saved.
			if (saved && channelSelect.value !== target) return saveChannel();
			renderChannel();
			renderDialogue();
		});
	}

	// ---------- Commits ----------
	function commitLink(sha, label, className) {
		const link = document.createElement('a');
		link.href = '#';
		link.className = className;
		link.textContent = label;
		link.addEventListener('click', (event) => {
			event.preventDefault();
			openGitHubTarget(
				`https://github.com/h0tp-ftw/ankimon/commit/${encodeURIComponent(sha)}`,
				'Could not open the commit in your browser.',
			);
		});
		return link;
	}

	function renderCommits(commits, entries) {
		commits.replaceChildren(...entries.map((commit) => {
			const item = document.createElement('li');
			const sha = String(commit.sha || '');
			const code = document.createElement('code');
			code.textContent = sha;
			item.className = 'px-row';
			item.append(/^[\da-f]{7,40}$/i.test(sha)
				? commitLink(sha, commit.message || sha, 'px-name commit-link')
				: commit.message || '', code);
			return item;
		}));
	}

	// A long list makes the page slow. The message still counts every change.
	const MOST_CHANGES_SHOWN = 15;

	// The newest commit of main (Pre-release) or of the installed source.
	function renderBranch(data) {
		const state = data.state || {};
		const gitInfo = data.git_info || {};
		const active = data.active_branch || 'main';
		const inPreRelease = section === 'releases';
		const localSha = (inPreRelease ? data.main_commit_sha : data.local_sha) || '';
		const remoteSha = (inPreRelease ? data.main_remote_sha : data.remote_sha) || '';
		const error = inPreRelease ? data.main_error : data.branch_error;
		const historyError = inPreRelease && data.main_commits_error;
		const commits = (inPreRelease ? data.main_commits : data.current_commits) || [];
		const label = inPreRelease ? 'Main branch' : sourceLinkLabel(data.source_type, data.source_name);
		const relation = data.relation || state.git_relation || null;
		const highRisk = inPreRelease || isHighRiskTarget({ type: data.source_type, name: data.source_name });

		// A saved main SHA on a release or PR is a comparison point. Even when
		// that SHA matches the remote, switching to main is still a real action.
		const switchingToMain = inPreRelease && !isMainInstalled(data);
		const hasChanges = switchingToMain || localSha !== remoteSha;
		let blocked = '';
		if (data.git_clone && active === 'detached') {
			blocked = 'This checkout is detached. Choose a branch before updating.';
		} else if (data.git_clone && gitInfo.dirty) {
			blocked = 'Commit or stash your local changes before updating.';
		} else if (data.git_clone && !switchingToMain && hasChanges) {
			if (relation === 'behind') blocked = `Your branch is ahead of ${active} on GitHub.`;
			if (relation === 'diverged') blocked = `Your branch has diverged from ${active} on GitHub.`;
		}
		branchCanUpdate = Boolean(remoteSha && !blocked && hasChanges);

		// Without a saved SHA to compare with, the list is just the latest commits.
		const changes = localSha && hasChanges && commits.length ? plural(commits.length, 'change') : '';
		setText('branch-target', inPreRelease ? 'Pre-release' : 'On GitHub');
		setVisible(byId('branch-badge'), Boolean(remoteSha && highRisk));
		byId('branch-commit').replaceChildren(remoteSha
			? commitLink(remoteSha, remoteSha.slice(0, 7), 'px-link out') : 'Not available');
		setFacts('branch-changes', [label, changes]);
		setText('branch-updates-title', inPreRelease ? 'Recent changes on main' : `Changes in ${label}`);
		renderCommits(byId('recent-commits'), commits.slice(0, MOST_CHANGES_SHOWN));
		setText('recent-limit', `This only shows the last ${MOST_CHANGES_SHOWN} to prevent a stack overflow.`);
		setVisible(byId('recent-limit'), commits.length > MOST_CHANGES_SHOWN);
		setVisible(byId('recent-changes'), commits.length > 0);

		const update = { action: 'branch-update-btn', label: switchingToMain ? 'Switch to pre-release' : 'Update now' };
		if (error === 'rate_limited' || (historyError === 'rate_limited' && !branchCanUpdate)) askForToken();
		else if (!remoteSha && error === 'not_found') {
			ask(`Could not find ${inPreRelease ? 'the main branch' : label} on GitHub`, inPreRelease ? '' : 'It may have been renamed or deleted.', { error: true });
		} else if (!remoteSha) askToRetry('Could not check for updates', error);
		else if (blocked) ask(blocked);
		else if (historyError) ask('Could not load the recent changes', 'You can still update.', branchCanUpdate ? update : {});
		else if (!hasChanges) {
			ask('You’re up to date', data.source_type === 'release' && !inPreRelease ? `${label} hasn’t changed since it came out.`
				: `You have the newest change in ${inPreRelease ? 'the main branch' : label}.`, { same: true });
		} else if (switchingToMain) ask('Want to try the newest changes early?', HIGH_RISK_UPDATE_MESSAGE, update);
		else ask(`${changes || 'An update'} ${changes && commits.length > 1 ? 'are' : 'is'} ready. Update now?`, highRisk ? HIGH_RISK_UPDATE_MESSAGE : SAVE_IS_KEPT, update);
	}

	function renderGit(data) {
		const { branch, sha, dirty } = data.git_info || {};
		setVisible(byId('git-notice'), data.git_clone);
		setFacts('git-info', [data.active_branch, sha]);
		const apart = {
			behind: `Your branch is ahead of ${data.active_branch} on GitHub.`,
			diverged: `Your branch has diverged from ${data.active_branch} on GitHub.`,
		}[data.relation || data.state?.git_relation];
		gitPullAllowed = Boolean(data.git_clone && branch && branch !== 'HEAD' && !dirty && data.remote_sha && !apart);
		gitHelp = data.active_branch === 'detached' ? 'This checkout is detached. Choose a branch before updating.'
			: dirty ? 'Commit or stash your local changes before updating.'
			: apart || 'Moves your branch to the newest commit.';
	}

	// ---------- Developer ----------
	function showDeveloperWarningIfNeeded(force = false) {
		if (!bridge || (!force && developerWarningShown)) return;
		bridge.getDeveloperWarningHidden((hidden) => {
			if (modalSession) return;
			if (!force && (hidden || developerWarningShown || section !== 'developer')) return;
			developerWarningShown = true;
			const content = document.createDocumentFragment();
			const warning = document.createElement('p');
			warning.textContent = 'Pull requests and branches are for testing. They can change your save or stop Ankimon from loading. Only install code you trust.';
			const { row, checkbox } = checkboxRow('Don’t show this again', Boolean(hidden));
			content.append(warning, row);
			showModal(
				'Testing changes in Ankimon',
				content,
				'Got it',
				() => bridge.setDeveloperWarningHidden(checkbox.checked, (saved) => {
					if (!saved) showToast('Could not save the developer warning setting.', true);
				}),
				{ showCancel: false },
			);
		});
	}

	function normalizeTagSearch(value) {
		return value.toLocaleLowerCase().replace(/[.-]/g, '');
	}

	// The pull request number the search names ("1055" or "#1055"), else ''.
	function searchedPullRequestNumber() {
		const match = byId('pr-search').value.trim().match(/^#?(\d{1,12})$/);
		const number = match ? Number(match[1]) : 0;
		return number >= 1 ? String(number) : '';
	}

	// The loaded pull requests and the ones found by number, one entry per
	// number. Found ones come first (newest lookup on top); a loaded entry
	// wins over a found one, since it was fetched more recently.
	function pullRequestEntries() {
		const loaded = developerData && Array.isArray(developerData.prs)
			? developerData.prs
			: [];
		const loadedNumbers = new Set(loaded.map((entry) => String(entry.number)));
		const found = [...lookedUpPrs.values()]
			.filter((entry) => !loadedNumbers.has(String(entry.number)))
			.reverse();
		return [...found, ...loaded];
	}

	function isListedPullRequest(number) {
		return pullRequestEntries().some((entry) => String(entry.number) === number);
	}

	// The number the current search should look up: a pull request number
	// that no listed entry has and GitHub has not already answered for.
	function pullRequestNumberToLookUp() {
		if (!developerData || selectedSourceType !== 'pr') return '';
		const number = searchedPullRequestNumber();
		if (!number || prLookupOutcomes.has(number) || isListedPullRequest(number)) return '';
		return number;
	}

	// Called on every keystroke in the search; the lookup starts once typing
	// pauses, and a number already on its way is not asked for twice.
	function schedulePullRequestLookup() {
		clearTimeout(prLookupTimer);
		if (!pullRequestNumberToLookUp()) return;
		prLookupTimer = setTimeout(() => {
			const number = pullRequestNumberToLookUp();
			if (!number || prLookupsInFlight.has(number)) return;
			prLookupsInFlight.add(number);
			renderSourceOptions();
			if (bridge) bridge.lookupPullRequest(number);
		}, PR_LOOKUP_DELAY_MS);
	}

	// The status line the search's lookup puts above the options, or null.
	function pullRequestLookupNotice() {
		const number = selectedSourceType === 'pr' ? searchedPullRequestNumber() : '';
		if (!number || isListedPullRequest(number)) return null;
		const outcome = prLookupOutcomes.get(number);
		if (outcome === 'merged') return { text: `#${number} was merged`, final: true };
		if (outcome === 'closed') return { text: `#${number} is closed`, final: true };
		if (outcome === 'not_found') return { text: `No pull request #${number}`, final: true };
		if (prLookupFailure && prLookupFailure.number === number) {
			if (prLookupFailure.status === 'rate_limited') {
				return { text: RATE_LIMIT_MESSAGE };
			}
			if (prLookupFailure.status === 'connection') {
				return { text: 'Could not reach GitHub. Check your connection and try again.' };
			}
			return { text: `GitHub could not look up #${number}. Try again later.` };
		}
		if (prLookupsInFlight.has(number)) {
			return { text: `Looking up #${number}` };
		}
		return null;
	}

	function sourceEntries(type) {
		if (type === 'pr') return pullRequestEntries();
		if (type === 'tag') return developerData?.tags || [];
		return (developerData?.branches || []).filter((entry) => entry.name !== 'main');
	}

	function renderDeveloperTargets() {
		const type = selectedSourceType;
		const source = SOURCES[type];
		const entries = sourceEntries(type);
		const valueFor = (entry) => type === 'pr' ? String(entry.number) : entry.name;
		// A pull request found by number is listed first but never becomes
		// the default pick; the first loaded one stays that.
		// While the lists reload, the choice is kept.
		const selected = developerData && (entries.find((entry) => valueFor(entry) === selectedTarget)
			|| (type === 'pr' && developerData.prs?.[0]) || entries[0]);
		if (developerData) selectedTarget = selected ? valueFor(selected) : '';
		const error = developerData?.errors?.[type];
		sourceTypeSelect.value = type;
		setText('source-target-value', !developerData ? developerLoadError ? 'Not available' : 'Loading'
			: !selected ? 'Not available' : type === 'pr' ? `#${selectedTarget}` : selectedTarget);
		byId('source-target-trigger').title = selected && type !== 'pr' ? selectedTarget : '';
		renderSourceOptions();

		const highRisk = Boolean(selected) && isHighRiskTarget({ type, name: selectedTarget });
		const release = type === 'tag' && updateData.releases.find((entry) => entry.name === selectedTarget);
		setVisible(byId('source-badge'), highRisk || Boolean(release?.older));
		setText('source-badge', highRisk ? 'Unreleased' : 'Older');
		setFacts('source-target-note', !selected ? [] : type === 'pr' ? [selected.title]
			: release ? [`${CHANNEL_LABELS[release.channel] || 'Published'} release`, formatSourceDate(release.published_at, DAY_FORMAT)] : []);

		const install = { action: 'developer-install-btn', label: 'Install' };
		const installed = sourceLinkTarget('installed');
		const label = nameOf({ sourceType: type, sourceName: selectedTarget });
		if (developerLoadError) ask('Could not load pull requests and branches', developerLoadError, { action: 'retry-btn', error: true });
		else if (!selected && error === 'rate_limited') askForToken();
		else if (!selected && error) askToRetry(`Could not load ${source.search.split(' by ')[0]}`, error);
		else if (!selected) ask(source.none);
		else if (isInstalledRelease(release) || (installed.sourceType === type && installed.sourceName === selectedTarget)) {
			ask(`You already have ${release ? selectedTarget : label}. Install it again?`, highRisk ? 'You’ll get its newest changes.' : SAVE_IS_KEPT, install);
		} else if (highRisk) ask(`${label[0].toUpperCase()}${label.slice(1)} is unreleased. Install it anyway?`, 'It may not have been reviewed yet.', install);
		else if (release?.older) ask(`${selectedTarget} is older than your ${updateData.version}. Install it anyway?`, 'Newer features and save data may not work in it.', install);
		else ask(`Install ${label}?`, SAVE_IS_KEPT, install);
	}

	function renderSourceOptions() {
		const type = selectedSourceType;
		const search = byId('pr-search');
		search.placeholder = `Search ${SOURCES[type].search}`;
		search.setAttribute('aria-label', search.placeholder);
		const query = search.value.trim().toLocaleLowerCase();
		const numberQuery = query.replace(/^#/, '');
		const entries = sourceEntries(type).filter((entry) => {
			if (type === 'pr') {
				return String(entry.number).includes(numberQuery) || String(entry.title || '').toLocaleLowerCase().includes(query);
			}
			return type === 'tag' ? normalizeTagSearch(entry.name).includes(normalizeTagSearch(query))
				: entry.name.toLocaleLowerCase().includes(query);
		}).map((entry) => type === 'pr'
			? { value: String(entry.number), number: entry.number, label: entry.title }
			: { value: entry.name, label: entry.name });
		renderOptions('source-target', entries, selectedTarget,
			type === 'pr' ? 'No matching open pull requests' : type === 'branch' ? 'No matching side branches' : 'No matching tags',
			(value) => {
				selectedTarget = value;
				renderPage();
			});
		// A search for a pull request number the list lacks: "Looking up",
		// then why it cannot be listed. An open one is listed as an option.
		// "No pull request #10" would contradict loaded matches such as #1055.
		const notice = pullRequestLookupNotice();
		if (notice && (!notice.final || !entries.length)) showOptionsNotice(byId('source-target'), notice.text);
		// Screen readers hear the same line, or the option a lookup found;
		// the list itself is rebuilt on every keystroke and is not a live region.
		const found = type === 'pr' && lookedUpPrs.get(searchedPullRequestNumber());
		setText('pr-lookup-status', notice ? notice.text : found ? `#${found.number} ${found.title}` : '');
		byId('source-target').querySelector('.custom-select-options').scrollTop = 0;
	}

	// ---------- Sprites ----------
	function renderSprites() {
		const { status, counts, error } = spriteCheck;
		const total = counts ? counts.added + counts.modified + counts.deleted : 0;
		all('#sprites-counts li').forEach((item) => {
			item.querySelector('b').textContent = requestCount(counts?.[item.dataset.count] || 0);
		});
		setVisible(byId('sprites-counts'), Boolean(counts));
		setVisible(byId('sprites-result-status'), !counts);
		setText('sprites-result-status', status === 'up_to_date' ? 'Nothing new' : 'On GitHub');
		// Sprites have no version numbers, so their dates stand in for them.
		setText('sprites-installed-date', formatSourceDate(updateData.sprites_updated_at * 1000 || '', DAY_FORMAT) || 'Unknown date');
		setText('sprites-newest-date', formatSourceDate(newestSpriteDate, DAY_FORMAT) ||
			(status === 'up_to_date' ? 'Same as yours' : 'Not checked yet'));
		if (status === 'rate_limited') askForToken({ action: 'sprites-check-btn', label: 'Try again' });
		else if (status === 'error') ask('Could not check for new sprites', error, { action: 'sprites-check-btn', label: 'Try again', error: true });
		else if (status === 'up_to_date') ask('Your sprites are up to date', 'You have the newest pictures.', { same: true });
		else if (status === 'update_available') {
			ask(`${plural(total, 'sprite')} can be updated. Install ${total === 1 ? 'it' : 'them'} now?`, 'Only pictures change. Your Pokémon stay the same.', { action: 'sprites-install-btn' });
		} else ask('Check GitHub for new sprites?', 'Nothing is downloaded until you say so.', { action: 'sprites-check-btn', label: 'Check for updates' });
	}

	// ---------- Views ----------
	function switchView() {
		closeDropdowns();
		forgetResult();
		holdHeight(false);
		roomy = false;
		selectRow(null);
		document.querySelector('.content-scroll').scrollTop = 0;
		renderPage();
	}

	function switchReleaseView(view) {
		if (selectedReleaseView !== view) {
			// Back where an install began, show what is being installed.
			selectedRelease = operation?.view === view ? operation.release : '';
			pickerPages['release-select'] = 0;
			byId('release-select').querySelector('.custom-select-search').value = '';
		}
		selectedReleaseView = view;
		switchView();
	}

	function switchDeveloperView(view) {
		selectedDeveloperView = view === 'current' && updateData?.show_branch_views ? 'current' : 'source';
		switchView();
	}

	function switchTab(tab) {
		if (tab !== 'developer') clearTokenInput();
		section = tab;
		if (tab === 'developer' && !developerData && !developerLoading) loadDeveloperData();
		switchView();
		if (tab === 'developer') showDeveloperWarningIfNeeded();
	}

	function loadDeveloperData() {
		if (!bridge) return;
		developerLoading = true;
		developerLoadError = '';
		bridge.loadDeveloperData();
	}

	// ---------- Installing ----------
	function startInstall(sourceType, sourceName, text) {
		setOperation({ text, detail: 'Preparing', installing: true, release: sourceType === 'release' ? sourceName : '' });
		byId('update-dialogue').scrollIntoView({ block: 'nearest' });
		bridge.installUpdate(sourceType, sourceName, (result) => {
			if (result && result.success === false) finishOperation(false, result.message || 'Update could not be started.');
		});
	}

	// "Update Now" in a pop-up outside this page was the question, so nothing is asked again.
	// Python keeps it until the page is free, and forgets it when the window is closed.
	function askForPrompted() {
		if (bridge && updateData && !busyOperations.size) bridge.takePrompted(installPrompted);
	}

	function installPrompted(prompted) {
		if (!prompted) return;
		const { source_type: type, source_name: name } = prompted;
		modalSession?.close();
		const preRelease = type === 'branch' && name === 'main';
		section = type === 'release' || preRelease ? 'releases' : 'developer';
		if (section === 'developer') selectedDeveloperView = updateData.show_branch_views ? 'current' : 'source';
		else selectedReleaseView = preRelease ? 'pre-release' : updateData.releases.find((entry) => entry.name === name).channel;
		selectedRelease = type === 'release' ? name : '';
		switchView();
		if (section === 'developer' && !developerData && !developerLoading) loadDeveloperData();
		// A Git checkout has to be clean first, so there the player goes on from here.
		if (updateData.git_clone) return;
		const [source, target, text] = type === 'release' ? [type, name, `Installing ${name}`]
			: preRelease ? [type, name, 'Updating the pre-release'] : ['installed', 'current', `Updating branch ${name}`];
		startInstall(source, target, text);
	}

	function installedExternalSource() {
		if (!updateData) return null;
		const source = sourceLinkTarget('installed');
		return source.sourceType === 'pr' ||
			(source.sourceType === 'branch' && source.sourceName !== 'main')
			? source
			: null;
	}

	function sourceLink(target, label) {
		const link = document.createElement('a');
		link.href = '#';
		link.className = 'px-link out';
		link.textContent = label;
		link.addEventListener('click', (event) => {
			event.preventDefault();
			openGitHubTarget(
				sourceUrl(target.sourceType, target.sourceName),
				'Could not open the selected source in your browser.',
			);
		});
		return link;
	}

	function backupAdvice() {
		const advice = document.createElement('p');
		if (!navBridge?.openBackupManager) {
			advice.textContent = 'Back up your save first in Ankimon → Saves & Backups → Backup Manager.';
			return advice;
		}
		const link = document.createElement('button');
		link.type = 'button';
		link.className = 'px-link';
		link.textContent = 'Back up your save';
		link.addEventListener('click', () => {
			byId('modal-cancel').click();
			navBridge.openBackupManager();
		});
		advice.append(link, ' before installing.');
		return advice;
	}

	// Some pre-release installs start with a playful step that says what it is.
	// Python picks which one, if any, and pre_release_steps.js runs it.
	function showPreReleaseStep(name, start) {
		if (!Object.prototype.hasOwnProperty.call(window.preReleaseSteps, name)) return start();
		const template = byId(`step-${name}`);
		const action = isMainInstalled(updateData) ? 'Update' : 'Install';
		showModal(template.title, template.content.cloneNode(true), action, () => {
			bridge.finishPreReleaseStep(name, () => {});
			start();
		}, { step: name });
		const session = modalSession;
		const isOpen = () => modalSession === session;
		window.preReleaseSteps[name]({ root: byId('modal-message'), action, data: updateData, isOpen, byId, setText, backupAdvice });
	}

	function install(sourceType, sourceName, prTitle = '') {
		if (!bridge || !updateData || busyOperations.size) return;
		const target = sourceLinkTarget(sourceType, sourceName);
		const { sourceType: type, sourceName: name } = target;
		const requireTrust = isHighRiskTarget({ type, name });
		const release = ['tag', 'release'].includes(type)
			? updateData.releases.find((entry) => entry.name === name) : null;
		const preRelease = type === 'branch' && name === 'main' && !updateData.git_clone;
		const updating = sourceType === 'installed' || (preRelease && isMainInstalled(updateData));
		const action = sourceType === 'current' ? 'Fast-forward' : updating ? 'Update' : 'Install';
		const label = preRelease ? 'the pre-release' : type === 'release' ? name : nameOf(target);
		const content = document.createDocumentFragment();
		const details = document.createElement('p');
		const linkText = type === 'pr' ? prTitle || 'View pull request'
			: type === 'release' ? 'Release notes' : 'View on GitHub';
		details.append(sourceLink(target, linkText));
		content.append(details);

		const replacing = installedExternalSource();
		if (replacing && (replacing.sourceType !== type || replacing.sourceName !== name)) {
			const previous = document.createElement('p');
			previous.append('This will replace ', sourceLink(replacing, nameOf(replacing)), '.');
			content.append(previous);
		}

		const returning = release && isMainInstalled(updateData);
		const explanation = document.createElement('p');
		if (requireTrust) {
			explanation.textContent = `${SOURCES[type].risk} Its code will run in Anki and could change your save or stop Ankimon from loading.`;
		} else if (release?.older) {
			explanation.textContent = `This version is older than ${updateData.version}. Newer features and save data may not work in it.`;
		} else if (returning) {
			explanation.textContent = 'Changes made since this release won’t be available after you switch back.';
		} else {
			explanation.textContent = `${SAVE_IS_KEPT} Restart Anki after installing.`;
		}
		content.append(explanation);
		if (returning && name === updateData.compared_release && updateData.release_lost_commits?.length) {
			const changes = document.createElement('details');
			const summary = document.createElement('summary');
			summary.textContent = 'Changes missing from this release';
			const list = document.createElement('ul');
			list.className = 'commit-list';
			renderCommits(list, updateData.release_lost_commits);
			changes.append(summary, list);
			content.append(changes);
		}
		if (updateData.git_clone) {
			const git = document.createElement('p');
			git.textContent = 'This changes your Git checkout, so commit or stash your changes first. Your local branches and commits are kept.';
			content.append(git);
		}
		if (requireTrust || release?.older || returning) content.append(backupAdvice());
		const start = () => startInstall(sourceType, sourceName, `${action === 'Install' ? 'Installing' : 'Updating'} ${label}`);
		// Asked now, so that the step follows this pop-up without a gap.
		let step = '';
		if (preRelease) bridge.getPreReleaseStep((name) => { step = name; });
		showModal(
			`${action} ${label}?`, content, action,
			() => (preRelease ? showPreReleaseStep(step, start) : start()),
			{ requireTrust },
		);
	}

	function isHighRiskTarget(target) {
		if (target.type === 'release') return false;
		return !(target.type === 'tag' &&
			updateData.releases.some((release) => release.name === target.name));
	}

	function openGitHubTarget(target, errorMessage) {
		if (!bridge) return;
		bridge.openGitHubTarget(target, (opened) => {
			if (!opened) showToast(errorMessage, true);
		});
	}

	function sourceLinkTarget(sourceType, sourceName) {
		if (sourceType === 'installed' && updateData) {
			return {
				sourceType: updateData.source_type || 'branch',
				sourceName: updateData.source_name || 'main',
			};
		}
		if (sourceType === 'current' && updateData && updateData.git_info) {
			return {
				sourceType: 'branch',
				sourceName: updateData.git_info.branch || 'main',
			};
		}
		return { sourceType, sourceName };
	}

	function sourceLinkLabel(sourceType, sourceName) {
		if (sourceType === 'pr') return `PR #${sourceName}`;
		return sourceName || 'main';
	}

	function sourceUrl(sourceType, sourceName) {
		const target = sourceLinkTarget(sourceType, sourceName);
		const name = target.sourceName;
		const ref = (name || 'main').split('/').map(encodeURIComponent).join('/');
		if (target.sourceType === 'pr') return `https://github.com/h0tp-ftw/ankimon/pull/${ref}`;
		if (target.sourceType === 'release') return `https://github.com/h0tp-ftw/ankimon/releases/tag/${ref}`;
		if (target.sourceType === 'tag') return `https://github.com/h0tp-ftw/ankimon/tree/${ref}`;
		return `https://github.com/h0tp-ftw/ankimon/tree/${ref}`;
	}

	// "PR #1186", "branch fix/hud" or "tag 2.03", for the middle of a sentence.
	function nameOf({ sourceType, sourceName: name }) {
		return sourceType === 'pr' ? `PR #${name}` : `${sourceType} ${name}`;
	}

	function installActiveBranch() {
		if (!updateData || !branchCanUpdate) return;
		if (section === 'releases') install('branch', 'main');
		else if (updateData.show_branch_views) install('installed', 'current', updateData.installed_pr?.title);
	}

	// ---------- Replies from Python ----------
	window.onUpdateData = (data) => {
		updateData = data;
		loadError = '';
		if ([data.releases_error, data.main_error, data.branch_error].includes('rate_limited')) {
			accessPanel.open = true;
		}
		if (data.sprite_check_up_to_date && !waiting.sprites) spriteCheck = { status: 'up_to_date' };
		selectedReleaseView ||= data.channel === 'main' ? 'pre-release' : data.channel || 'stable';
		if (!data.show_branch_views) selectedDeveloperView = 'source';
		renderGit(data);
		renderPage();
		askForPrompted();
	};

	// Python looks for updates by itself. New sprites it found need no second check.
	window.onWaitingUpdates = (data) => {
		waiting = data;
		if (data.sprites && ['', 'up_to_date'].includes(spriteCheck.status)) showSprites(data.sprites);
		renderPage();
	};

	window.onDeveloperData = (data) => {
		developerData = data;
		if (Object.values(data.errors || {}).includes('rate_limited')) accessPanel.open = true;
		developerLoading = false;
		developerLoadError = '';
		renderPage();
	};

	// The reply to bridge.lookupPullRequest. An answer is kept for the session
	// even when the search has moved on (an open pull request is installable
	// from now on), but only a reply for the current search is shown.
	window.onPullRequestLookup = (data) => {
		const number = String((data && data.number) || '');
		const status = data && data.status;
		prLookupsInFlight.delete(number);
		if (status === 'open' && data.pr) {
			lookedUpPrs.delete(number);
			lookedUpPrs.set(number, data.pr);
		} else if (['closed', 'merged', 'not_found'].includes(status)) {
			prLookupOutcomes.set(number, status);
		}
		if (selectedSourceType !== 'pr' || searchedPullRequestNumber() !== number) return;
		if (!['open', 'closed', 'merged', 'not_found'].includes(status)) {
			prLookupFailure = { number, status };
		}
		// Enter should pick the pull request that was typed, not a partial
		// match that held the highlight while the lookup ran.
		if (status === 'open' && data.pr) byId('source-target').dataset.activeValue = number;
		renderSourceOptions();
	};

	window.onDeveloperLoadFailed = (data) => {
		developerLoading = false;
		developerLoadError = data.message || OFFLINE_MESSAGE;
		renderPage();
	};

	window.onUpdateLoadFailed = (data) => {
		loadError = data.message || OFFLINE_MESSAGE;
		renderPage();
	};

	window.onUpdateCodeError = (data) => {
		setCodeError(data.message, data.traceback);
	};

	window.onUpdateOperation = (data) => {
		if (data.busy) busyOperations.add(data.kind);
		else busyOperations.delete(data.kind);
		if (data.kind === 'load' && data.busy) loadError = '';
		if (data.kind === 'developer') developerLoading = data.busy;
		if (data.busy && data.kind === 'sprites-check') {
			spriteCheck = { status: '' };
			setOperation({ view: 'sprites', text: 'Checking for sprite updates', percent: 0 });
		}
		if (data.busy && data.kind === 'sprites-install') setOperation({ view: 'sprites', text: 'Updating sprites', percent: 0, installing: true });
		renderDialogue();
		askForPrompted();
	};

	window.onUpdateInstallStarted = () => {
		setOperation({ detail: 'Downloading', percent: updateData?.git_clone ? 0 : null });
	};

	window.onUpdateProgress = (data) => setPercent(data.percent);
	window.onUpdateStatus = (data) => setOperation({ detail: data.message });

	window.onUpdateFinished = (data) => {
		const status = (data.status || data.message || '').replace(/^Update complete[.!]?\s*/i, '');
		if (data.sprites) spritesAreNew();
		else if (data.success && data.sprites === null) spriteCheck = { status: '' };
		const missing = data.sprites === false ? ' The sprites could not be updated. You can try again under Sprites.' : '';
		finishOperation(data.success, data.message || 'The update failed.', (status || 'Restart Anki to use the new version.') + missing);
		// Where the install began the dialogue box says it, and a pop-up would
		// cover the end of the animation. Anywhere else only a pop-up can tell.
		if (operation.view === currentView()) return;
		if (data.success) {
			showModal(
				'Update complete',
				`Restart Anki to use the new version.${missing}`,
				'Close',
				null,
				{ showCancel: false },
			);
		} else {
			showModal('Update failed', data.message || 'The update failed.', 'Close', null, { showCancel: false });
		}
	};

	function spritesAreNew() {
		spriteCheck = { status: 'up_to_date' };
		if (updateData) updateData.sprites_updated_at = Date.now() / 1000;
	}

	function setSpriteCheck(result) {
		spriteCheck = result;
		operation = null;
		renderPage();
	}

	window.onSpritesCheckProgress = (data) => {
		setOperation({ detail: data.message });
		setPercent(data.percent);
	};

	function showSprites(result) {
		newestSpriteDate = result.remote_date || newestSpriteDate;
		const count = (paths) => (Array.isArray(paths) ? paths.length : 0);
		spriteCheck = {
			status: result.rate_limited ? 'rate_limited' : result.status,
			error: result.error,
			files: result.status === 'update_available'
				? { added: result.added, modified: result.modified, deleted: result.deleted } : null,
			counts: result.status === 'update_available' && {
				added: count(result.added), modified: count(result.modified), deleted: count(result.deleted),
			},
		};
	}

	window.onSpritesChecked = (result) => {
		if (result.rate_limited) accessPanel.open = true;
		showSprites(result);
		setSpriteCheck(spriteCheck);
	};

	window.onSpritesCheckFailed = (data) => {
		setSpriteCheck({ status: data.rate_limited ? 'rate_limited' : 'error', error: data.message });
	};

	window.onSpriteProgress = (data) => setPercent(data.percent);
	window.onSpriteStatus = (data) => setOperation({ detail: data.message });

	window.onSpritesFinished = (data) => {
		if (data.success) spritesAreNew();
		else if (waiting.sprites) showSprites(waiting.sprites);
		else spriteCheck = { status: '' };
		finishOperation(data.success, `Update failed: ${data.message}`, data.message);
		renderPage();
	};

	window.refreshUpdateManager = () => {
		if (bridge) bridge.loadData();
	};

	// ---------- Keyboard ----------
	// The places the arrow keys stop at, from the top of the page down.
	const STOPS = '.side :is(button.px-name, .custom-select-trigger, .px-link), .dialogue-actions button, .group :is(button.px-name, a.px-name, summary), [open] .token-editor :is(input, button)';

	function focusOn(element) {
		if (!element || !isShown(element)) return false;
		element.focus({ preventScroll: true });
		element.scrollIntoView({ block: 'nearest', inline: 'nearest' });
		return true;
	}

	const openSection = () => document.querySelector('.update-tab-link[aria-current="true"]');
	const focusSection = () => focusOn(openSection()) || focusOn(byId('section-select'));
	const focusHeader = () => focusOn(byId('section-select')) || focusOn(byId('github-link'));
	const focusTab = () => focusOn(all('.branch-subtab[aria-current="true"]').find(isShown));

	// Sections are on the left, tabs are above and everything else is below, so
	// the arrow keys move between them like a D-pad, as in Settings. A narrow
	// window has the sections above the tabs, in a select. Returns true if the
	// key did something.
	function moveFocus(key, target) {
		const vertical = key === 'ArrowUp' || key === 'ArrowDown';
		const offset = key === 'ArrowUp' || key === 'ArrowLeft' ? -1 : 1;
		const stops = all(STOPS).filter((stop) => !stop.disabled && isShown(stop));
		if (target.matches('#github-link')) {
			if (offset < 0) return vertical || focusOn(byId('section-select')) || focusSection();
			return !vertical || focusTab() || focusOn(stops[0]);
		}
		const folded = target.matches('#section-select');
		if (folded || target.matches('.update-tab-link')) {
			if (vertical === folded) {
				if (offset > 0) focusTab() || focusOn(stops[0]);
				else if (folded) focusOn(byId('github-link'));
				return true;
			}
			const links = all('.update-tab-link');
			const link = links[(links.indexOf(folded ? openSection() : target) + offset + links.length) % links.length];
			// Focus first, so that a pop-up it opens hands the focus back to it.
			focusOn(link);
			link.click();
			return true;
		}
		if (target.matches('.branch-subtab')) {
			if (vertical) return offset > 0 ? focusOn(stops[0]) : focusHeader();
			const tabs = [...target.parentElement.children];
			const tab = tabs[tabs.indexOf(target) + offset];
			tab?.click();
			return tab ? focusOn(tab) : offset < 0 && focusSection();
		}
		const row = target === document.body ? currentRow : rowOf(target);
		if (vertical) {
			const index = stops.indexOf(stops.includes(target) ? target : stops.find((stop) => row?.contains(stop)));
			if (index <= 0 && offset < 0 && (focusTab() || focusHeader())) return true;
			return focusOn(stops[index < 0 ? 0 : (index + offset + stops.length) % stops.length]);
		}
		const toggle = row?.querySelector('.px-switch');
		const arrow = row?.querySelector(offset < 0 ? '.px-stepper .previous' : '.px-stepper .px-arrow:not(.previous)');
		// A switch moves with the key: left is off, right is on.
		const isSet = toggle && (toggle.getAttribute('aria-pressed') === 'true') === offset > 0;
		if (isSet || (!toggle && !arrow)) return offset < 0 && focusSection();
		focusOn(row.querySelector('.px-name'));
		(arrow || toggle).click();
		return true;
	}

	document.addEventListener('keydown', (event) => {
		if (event.key === 'Escape') closeDropdowns();
		if (!/^Arrow/.test(event.key) || event.defaultPrevented || event.isComposing || modalSession
			|| event.altKey || event.ctrlKey || event.metaKey || event.shiftKey
			|| !byId('nav-menu').classList.contains('hidden')) return;
		const target = document.activeElement;
		// Left and right move in the text of a field.
		if (target.closest('.custom-select.open') || (target.matches('input') && !/Up|Down/.test(event.key))) return;
		if (moveFocus(event.key, target)) event.preventDefault();
	});

	// The cursor follows the mouse and the keyboard. It leaves for the question
	// when the mouse reaches the pair or the dialogue box.
	const content = document.querySelector('.update-content');
	document.addEventListener('focusin', (event) => {
		actionHadFocus = Boolean(event.target.closest('.dialogue-actions'));
		waitingFocus = null;
		if (!modalSession) selectRow(rowOf(event.target));
	});
	// A click elsewhere lets go of the button, so nothing pulls the page back.
	document.addEventListener('pointerdown', (event) => {
		if (!event.target.closest('.dialogue-actions')) actionHadFocus = false;
	}, true);
	content.addEventListener('pointermove', (event) => {
		if (event.pointerType !== 'mouse' || event.buttons) return;
		const row = rowOf(event.target);
		if (row || event.target.closest('.pair, #update-dialogue')) selectRow(row);
	});
	// A click anywhere on a row works its control. Enter and Space on a name
	// arrive here as clicks too.
	content.addEventListener('click', (event) => {
		const row = event.target.closest('.px-row');
		if (!row || row.matches('summary') || event.target.closest('.px-stepper button, .px-switch, .row-action')) return;
		selectRow(row);
		const control = row.querySelector('.px-switch, .px-stepper .px-arrow:not(.previous), .row-action');
		if (control) control.click();
		else if (!event.target.closest('.px-name')) row.querySelector('a, button').click();
	});

	// ---------- Wiring ----------
	all('.update-tab-link').forEach((button) => {
		button.addEventListener('click', () => switchTab(button.dataset.tab));
	});
	byId('section-select').addEventListener('change', (event) => switchTab(event.target.value));
	all('[data-release-view]').forEach((button) => {
		button.addEventListener('click', () => switchReleaseView(button.dataset.releaseView));
	});
	all('[data-developer-view]').forEach((button) => {
		button.addEventListener('click', () => switchDeveloperView(button.dataset.developerView));
	});
	byId('developer-warning-info').addEventListener('click', () => showDeveloperWarningIfNeeded(true));

	all('.custom-select').forEach((dropdown) => {
		const render = dropdown.id === 'release-select' ? renderReleaseOptions : renderSourceOptions;
		wireDropdown(dropdown);
		dropdown.querySelectorAll('.dropdown-pagination button').forEach((button, index) => {
			button.addEventListener('click', () => {
				pickerPages[dropdown.id] += index ? 1 : -1;
				render();
				dropdown.querySelector('.custom-select-options').scrollTop = 0;
			});
		});
		// Typing starts a new search, so its first match is highlighted rather
		// than the option kept from before; paging and reloads still keep it.
		dropdown.querySelector('.custom-select-search').addEventListener('input', () => {
			pickerPages[dropdown.id] = 0;
			dropdown.dataset.activeValue = '';
			// A new search retries a lookup that failed (rate limit, offline).
			prLookupFailure = null;
			render();
			if (render === renderSourceOptions) schedulePullRequestLookup();
		});
	});
	document.addEventListener('click', () => closeDropdowns());
	window.addEventListener('resize', () => {
		holdHeight(false);
		syncDropdownScrollSpace();
	});

	wireStepper(channelSelect, saveChannel);
	wireStepper(sourceTypeSelect, () => {
		selectedSourceType = sourceTypeSelect.value;
		selectedTarget = '';
		pickerPages['source-target'] = 0;
		clearTimeout(prLookupTimer);
		prLookupFailure = null;
		byId('pr-search').value = '';
		forgetResult();
		renderPage();
	});

	byId('branch-snooze').addEventListener('click', () => {
		const paused = byId('branch-snooze').getAttribute('aria-pressed') !== 'true';
		if (bridge) bridge.setBranchSnooze(paused, (saved) => {
			if (saved) updateData.skip_until = paused ? Date.now() / 1000 + 604800 : 0;
			else showToast('Could not save update snooze setting.', true);
			renderChannel();
			renderDialogue();
		});
	});
	byId('sprites-snooze').addEventListener('click', () => {
		const paused = byId('sprites-snooze').getAttribute('aria-pressed') !== 'true';
		if (bridge && updateData) bridge.setSpriteSnooze(paused, (saved) => {
			if (saved) updateData.sprite_snoozed = paused;
			else showToast('Could not save sprite snooze setting.', true);
			renderChannel();
			renderDialogue();
		});
	});

	byId('github-link').addEventListener('click', () => {
		if (bridge) bridge.openGitHub((opened) => {
			if (!opened) showToast('Could not open Ankimon on GitHub.', true);
		});
	});
	byId('release-notes').addEventListener('click', () => {
		openGitHubTarget(sourceUrl('release', selectedRelease), 'Could not open the release notes.');
	});
	byId('latest-release-btn').addEventListener('click', () => install('release', selectedRelease));
	byId('branch-update-btn').addEventListener('click', installActiveBranch);
	byId('git-pull-btn').addEventListener('click', () => install('current', 'current'));
	byId('developer-install-btn').addEventListener('click', () => {
		const entry = selectedSourceType === 'pr' && pullRequestEntries().find((pr) => String(pr.number) === selectedTarget);
		if (selectedTarget) install(selectedSourceType, selectedTarget, entry?.title);
	});
	byId('token-offer-btn').addEventListener('click', openTokenEditor);
	byId('retry-btn').addEventListener('click', () => {
		if (!bridge) return;
		if (updateData && !loadError && section === 'developer' && selectedDeveloperView === 'source') loadDeveloperData();
		else bridge.loadData();
	});
	byId('sprites-check-btn').addEventListener('click', () => {
		if (bridge) bridge.checkSprites();
	});
	byId('sprites-install-btn').addEventListener('click', () => {
		if (bridge) bridge.installSprites((result) => {
			if (result && result.success === false) finishOperation(false, result.message);
		});
	});

	if (typeof qt !== 'undefined' && qt.webChannelTransport) {
		new QWebChannel(qt.webChannelTransport, (channel) => {
			bridge = channel.objects.update;
			navBridge = channel.objects.nav;
			window.wireNavSwitcher(navBridge);
			bridge.loadData();
		});
	}
})();
