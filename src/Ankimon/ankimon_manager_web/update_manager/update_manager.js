(() => {
	'use strict';

	let bridge = null;
	let navBridge = null;
	let updateData = null;
	let updateLoadFailed = '';
	let developerData = null;
	let developerLoading = false;
	let developerLoadFailed = false;
	let developerWarningShown = false;
	let selectedTab = 'releases';
	let selectedSourceType = 'pr';
	let selectedTarget = '';
	let sourcePage = 0;
	let releasePage = 0;
	let selectedRelease = '';
	let channelSaving = false;
	let branchCanUpdate = false;
	let gitPullAllowed = false;
	let spriteUpdateAvailable = false;
	let spriteCheckUpToDate = false;
	let spriteProblem = '';
	let newestSpriteDate = '';
	let restartNeeded = false;
	let selectedBranchView = 'main';
	let selectedDeveloperView = 'pr';
	let selectedReleaseView = null;
	// Nobody chose the tab that is open, so the followed channel may replace it.
	let guessedReleaseView = false;
	const busyOperations = new Set();
	let toastTimer = null;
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
	const RATE_LIMIT_MESSAGE = 'Connection rate limited, pika try again soon.';
	const PAGE_SIZE = 50;
	// The version list gets a search box once it is longer than this.
	const SEARCH_FROM = 12;
	const SPRITE_FILES_SHOWN = 200;
	const CHANNEL_LABELS = { stable: 'Stable', experimental: 'Experimental', main: 'Pre-release' };
	const HIGH_RISK_UPDATE_MESSAGE = 'These changes haven’t been released yet and may break Ankimon.';
	const HIGH_RISK_ARM_DELAY_MS = 800;
	// What the dialogue box says while the cursor is on nothing in particular.
	const VIEW_HELP = {
		stable: 'The safest choice. Stable is tested the longest.\nNew features arrive later.',
		experimental: 'New features come here first.\nExperimental can have more bugs than Stable.',
		'pre-release': 'The riskiest choice. It changes from day to day.\nBack up your save before you try it.',
		pr: 'Pull requests are changes that wait for review.\nOnly install code you trust.',
		branch: 'Side branches hold unfinished work.\nOnly install code you trust.',
		tag: 'Tags mark points in Ankimon’s history.\nMost of them match a release.',
		current: 'This is the code you are running now.',
		token: 'A token lets Ankimon ask GitHub more often.\nMake a fine-grained one with public read access.',
		sprites: 'Compares your pictures with the newest set.\nNothing is downloaded until you install.',
	};
	const TAB_ICONS = { releases: 'rare-candy', sprites: 'poke-doll', developer: 'dubious-disc' };
	// From safest to riskiest. The tabs show the same ones.
	const RISK_ICONS = { stable: 'grass-gem', experimental: 'electric-gem', 'pre-release': 'fire-gem' };
	// en-GB pins the "17 Nov 2026, 10:58" shape; the time zone is the viewer's.
	const DAY = { day: 'numeric', month: 'short', year: 'numeric' };
	const SOURCE_DATE_FORMAT = new Intl.DateTimeFormat('en-GB', { ...DAY, hour: '2-digit', minute: '2-digit', hour12: false });
	const SHORT_DATE_FORMAT = new Intl.DateTimeFormat('en-GB', DAY);
	const LONG_DATE_FORMAT = new Intl.DateTimeFormat('en-GB', { ...DAY, month: 'long' });
	const requestCount = new Intl.NumberFormat().format;
	const resetClock = new Intl.DateTimeFormat([], { hour: '2-digit', minute: '2-digit' });

	const byId = (id) => document.getElementById(id);
	const accessPanel = byId('github-access');
	const tokenInput = byId('github-token');
	const setText = (id, value) => { byId(id).textContent = value; };
	const setVisible = (element, visible) => element.classList.toggle('hidden', !visible);
	// Rendered at all: false for display:none on the element or any ancestor.
	const isShown = (element) => element.getClientRects().length > 0;

	// Sprites may still be downloading when the updater is first opened.
	document.querySelectorAll('.sidebar img, .px-tab img, #operation-status img').forEach((image) => {
		const hideMissing = () => image.classList.add('hidden');
		image.addEventListener('error', hideMissing);
		image.addEventListener('load', () => image.classList.remove('hidden'));
		if (image.complete && !image.naturalWidth) hideMissing();
	});

	function make(tag, className = '', ...content) {
		const element = document.createElement(tag);
		element.className = className;
		element.append(...content);
		return element;
	}

	function markCurrent(buttons, isCurrent) {
		buttons.forEach((button) => button.setAttribute('aria-current', String(isCurrent(button))));
	}

	function setSwitch(button, on) {
		button.setAttribute('aria-checked', String(on));
		button.textContent = on ? 'On' : 'Off';
	}

	const isOn = (button) => button.getAttribute('aria-checked') === 'true';

	function formatDate(format, value) {
		if (value === null || value === undefined || value === '') return '';
		const date = new Date(value);
		return Number.isNaN(date.getTime()) ? '' : format.format(date);
	}

	function showToast(message) {
		const toast = byId('toast');
		toast.textContent = message;
		toast.classList.add('visible', 'error');
		clearTimeout(toastTimer);
		toastTimer = setTimeout(() => toast.classList.remove('visible'), 3000);
	}

	// ---- Dialogue box: the one place for progress, results and help ----

	let work = null;  // An install or a check that is running: { text, percent }
	let notice = null;  // How it ended: { text, detail, percent, failed }
	let pointed = null;  // The part under the mouse or keyboard that has help
	let pointTimer = null;

	const WAITING = {
		'github-token': 'Verifying token with GitHub',
		load: 'Checking for updates',
		developer: 'Loading developer options',
	};

	function currentView() {
		return { releases: selectedReleaseView, developer: selectedDeveloperView }[selectedTab] || selectedTab;
	}

	function boxContent() {
		if (work) return work;
		if (notice) return notice;
		const waiting = Object.keys(WAITING).find((kind) => busyOperations.has(kind));
		if (waiting) return { text: WAITING[waiting], percent: null };
		const lookup = currentView() === 'pr' && pullRequestLookupNotice();
		if (lookup?.percent === null) return lookup;
		const focused = document.activeElement?.closest('[data-help]');
		let part = pointed?.isConnected ? pointed : focused?.matches(':focus-visible') ? focused : null;
		// The section that is open says what it shows, or what is wrong with it.
		if (part?.matches('[aria-current="true"]')) part = null;
		if (lookup && !part) return lookup;
		const problem = problemText(viewError());
		const help = part ? part.dataset.help : problem ||
			(restartNeeded ? 'Update complete.\nRestart Anki to use the new version.'
				: selectedTab === 'sprites' && spriteCheckUpToDate ? 'You have the newest pictures.'
				: VIEW_HELP[currentView()] || '');
		const [text, detail] = help.split('\n');
		return { text, detail, icon: part?.closest('[data-icon]')?.dataset.icon };
	}

	function renderStatus() {
		const { text, detail = '', percent, failed = false, icon = RISK_ICONS[currentView()] || TAB_ICONS[selectedTab] } = boxContent();
		const box = byId('operation-status');
		const set = (id, value) => { if (byId(id).textContent !== value) setText(id, value); };
		set('help-text', text);
		set('help-detail', detail);
		// A running task keeps to one line, so that a long name can't move the page.
		byId('help-text').title = percent === undefined || failed ? '' : text;
		const image = box.querySelector('img');
		const source = `../../user_files/sprites/items/${icon}.png`;
		if (image.getAttribute('src') !== source) image.setAttribute('src', source);
		const bar = byId('operation-progress');
		setVisible(bar, percent !== undefined);
		if (percent === undefined) return;
		const progress = bar.querySelector('progress');
		if (percent === null) progress.removeAttribute('value');
		else progress.value = percent;
		progress.classList.toggle('failed', failed);
		bar.querySelector('output').textContent = percent === null ? '' : `${percent}%`;
	}

	// Python sends some progress text with trailing dots; none are shown.
	function showWork(change) {
		if (change.text) change.text = change.text.replace(/\s*(?:\.{3}|\u2026)$/, '');
		if ('percent' in change && change.percent !== null) {
			change.percent = Math.max(0, Math.min(100, Number(change.percent) || 0));
		}
		notice = null;
		work = { text: 'Preparing update', percent: null, ...work, ...change };
		renderStatus();
	}

	function endWork(result) {
		const percent = work?.percent;
		work = null;
		notice = result.failed && percent ? { ...result, percent } : result;
		renderStatus();
	}

	function pointAt(target) {
		const part = target.closest?.('[data-help]') || null;
		clearTimeout(pointTimer);
		// Crossing the space between two parts doesn't bring the first text back.
		pointTimer = setTimeout(() => {
			pointed = part;
			renderStatus();
		}, part ? 0 : 150);
	}

	document.addEventListener('pointerover', (event) => pointAt(event.target));
	document.addEventListener('focusin', (event) => pointAt(event.target));
	// A result stays until the player does something else.
	for (const type of ['pointerdown', 'keydown']) {
		document.addEventListener(type, () => {
			if (!notice || modalSession) return;
			notice = null;
			renderStatus();
		}, true);
	}

	// ---- Problems with GitHub ----

	// The error of the list that is open now: 'rate_limited', 'connection', ...
	function viewError() {
		const view = currentView();
		if (view === 'sprites') return spriteProblem;
		if (view === 'token') return '';
		if (['pr', 'branch', 'tag'].includes(view)) {
			return developerLoadFailed ? 'api_error' : developerData?.errors?.[view] || '';
		}
		if (!updateData) return updateLoadFailed && 'load';
		if (view === 'pre-release') return updateData.main_error || updateData.main_commits_error || '';
		return (view === 'current' ? updateData.branch_error : updateData.releases_error) || '';
	}

	function problemText(error) {
		if (!error) return '';
		if (error === 'rate_limited') {
			const reset = byId('github-reset').textContent;
			const hint = accessPanel.dataset.state === 'anonymous' ? 'A GitHub token raises the limit.' : '';
			return `${RATE_LIMIT_MESSAGE}\n${reset ? `${reset}. ` : ''}${hint}`;
		}
		if (error === 'connection') return 'Could not reach GitHub.\nCheck your connection and try again.';
		if (error === 'not_found') return 'Could not find this source on GitHub.\nIt may have been renamed or deleted.';
		if (error === 'load') return `Could not check for updates.\n${updateLoadFailed}`;
		if (error === 'api_error') return 'GitHub could not answer.\nPlease try again later.';
		return error;
	}

	// The way out of a problem. Without a list to show, it takes the whole shelf.
	function offerFix(shelf, error, empty = true) {
		const button = shelf.querySelector('.problem-btn');
		setVisible(button, Boolean(error));
		shelf.classList.toggle('problem', Boolean(error) && empty);
		button.classList.toggle('primary', empty);
		const limited = error === 'rate_limited';
		button.textContent = !limited ? 'Try again'
			: accessPanel.dataset.state === 'anonymous' ? 'Add GitHub token' : 'View GitHub limit';
		button.onclick = () => {
			if (limited) {
				if (selectedTab !== 'developer') switchTab('developer');
				switchDeveloperView('token');
				tokenInput.focus();
			} else if (shelf.id === 'developer-view-source') loadDeveloper();
			else bridge.loadData();
		};
	}

	// ---- Pop-ups ----

	// The controls in the modal card a Tab can land on right now; the delayed
	// confirm button joins once it is armed.
	function modalControls(card) {
		return [...card.querySelectorAll('a[href], button, input, select, summary, [tabindex]')]
			.filter((element) => element.tabIndex >= 0 && !element.disabled && isShown(element));
	}

	// Back to the control that opened the modal; if it has since been
	// disabled, hidden or removed, to the open sub-tab, then the section.
	function restoreFocusAfterModal(opener) {
		const canFocus = (element) => Boolean(element) &&
			element !== document.body &&
			element.isConnected &&
			!element.disabled &&
			isShown(element) &&
			!element.closest('[inert]');
		const target = [
			opener,
			document.querySelector('.tab-panel.active .px-tab[aria-current="true"]'),
			document.querySelector('.update-tab-link[aria-current="true"]'),
		].find(canFocus);
		if (target) target.focus();
	}

	function switchRow(text, on = false) {
		const button = make('button', 'px-switch');
		button.type = 'button';
		button.setAttribute('role', 'switch');
		button.setAttribute('aria-label', text);
		setSwitch(button, on);
		button.addEventListener('click', () => {
			setSwitch(button, !isOn(button));
			button.dispatchEvent(new Event('change'));
		});
		return { row: make('div', 'px-row', make('span', 'px-name', text), button), button };
	}

	function showModal(title, message, confirmLabel, onConfirm, { showCancel = true, requireTrust = false } = {}) {
		const modal = byId('update-modal');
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
		messageElement.replaceChildren(message instanceof Node ? message : make('p', '', message));
		setText('modal-confirm', confirmLabel);
		setVisible(byId('modal-cancel'), showCancel);
		modal.classList.remove('hidden');
		const modalCard = modal.querySelector('.update-modal-card');
		messageElement.scrollTop = 0;
		const confirm = byId('modal-confirm');
		const cancel = byId('modal-cancel');
		clearTimeout(modalArmTimer);
		confirm.disabled = requireTrust;
		if (requireTrust) {
			// Keep both deliberate actions in one dialog. A fast second click
			// cannot install the source, even if the switch is on.
			const { row, button } = switchRow('I trust this source');
			messageElement.appendChild(row);
			let armed = false;
			const syncTrust = () => { confirm.disabled = !armed || !isOn(button); };
			button.addEventListener('change', syncTrust);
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
			const arrow = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[event.key];
			if (event.key !== 'Tab' && (!arrow || event.target.matches('pre'))) return;
			// Tab, Shift+Tab and the arrows cycle through the card's controls only; a
			// focus that strayed outside the card (a click on the backdrop) comes back.
			event.preventDefault();
			const controls = modalControls(modalCard);
			if (!controls.length) return;
			const index = controls.indexOf(document.activeElement);
			const step = arrow || (event.shiftKey ? -1 : 1);
			const next = index < 0
				? controls[step < 0 ? controls.length - 1 : 0]
				: controls[(index + step + controls.length) % controls.length];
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
			appContainer.removeAttribute('inert');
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
			detach: () => document.removeEventListener('keydown', onKey),
		};
		appContainer.setAttribute('inert', '');
		(showCancel ? cancel : confirm).focus();
	}

	function setCodeError(message, traceback) {
		if (!work) endWork({ text: 'Something went wrong in Ankimon.', detail: message });
		const button = byId('code-error');
		setVisible(button, true);
		button.onclick = () => {
			const details = make('pre', 'px-field', traceback || message || 'No traceback was provided.');
			details.id = 'code-error-traceback';
			details.tabIndex = 0;
			showModal('Code error [Traceback]', details, 'Close', null, { showCancel: false });
		};
	}

	// ---- GitHub token ----

	window.onGitHubAccess = ({ state, remaining, limit, reset }) => {
		const labels = {
			anonymous: 'Without a token, GitHub allows only a few requests an hour.',
			saved: 'Your token is saved.',
			session: 'Secure storage is unavailable. This token will be forgotten when Anki quits.',
			rejected: 'GitHub rejected the token. Using anonymous requests until you replace it.',
			unavailable: 'Could not read the saved token. Using anonymous requests.',
		};
		accessPanel.dataset.state = state;
		setText('github-token-state', labels[state]);
		const resetTime = new Date(reset * 1000);
		const known = limit && resetTime > new Date();
		setText('github-quota', known
			? `${requestCount(remaining)} of ${requestCount(limit)} requests left`
			: state === 'anonymous' ? 'No token' : 'GitHub token');
		setText('github-reset', known ? `Resets at ${resetClock.format(resetTime)}` : '');
		const configured = state !== 'anonymous';
		setVisible(byId('github-token-remove'), configured);
		tokenInput.placeholder = configured ? 'Paste a new token' : 'Paste a token';
		setText('github-token-save', configured ? 'Replace' : 'Save');
	};

	window.onGitHubTokenChanged = ({ error }) => {
		const messages = {
			format: 'Paste just the token.\nLeave out spaces and a prefix such as Bearer.',
			invalid: 'GitHub rejected this token.\nCheck the value and its expiration date.',
			denied: 'GitHub blocked verification.\nCheck public read access or try again later.',
			connection: 'Could not reach GitHub to verify the token.\nTry again later.',
			storage: 'Could not update the token.\nCheck your system password manager.',
			busy: 'Wait for the current update check to finish.\nThen try again.',
		};
		if (error) {
			const [text, detail] = messages[error].split('\n');
			endWork({ text, detail });
			if (selectedTab === 'developer') switchDeveloperView('token');
			if (isShown(tokenInput)) tokenInput.focus();
			return;
		}
		const state = accessPanel.dataset.state;
		endWork(state === 'anonymous' ? { text: 'Token removed.' } : {
			text: state === 'session' ? 'Token active for this session.' : 'GitHub token saved.',
			detail: 'Ankimon can check for updates more often now.',
		});
		developerData = null;
		developerLoading = true;
		if (prLookupFailure) {
			prLookupFailure = null;
			byId('pr-search').value = '';
		}
		if (spriteProblem === 'rate_limited') setSpriteResult('Not checked yet');
		renderDeveloperTargets();
		// The field was disabled meanwhile, which drops the cursor.
		if (document.activeElement === document.body) focusTab();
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
			focusTab();
		}
	});
	document.addEventListener('visibilitychange', () => {
		if (document.hidden) clearTokenInput();
	});
	byId('github-token-create').addEventListener('click', () => {
		if (bridge) bridge.openGitHubTokenPage((opened) => {
			if (!opened) showToast('Could not open GitHub token settings.');
		});
	});
	byId('github-token-save').addEventListener('click', () => {
		if (!bridge || !tokenInput.value.trim()) return;
		bridge.setGitHubToken(tokenInput.value);
		clearTokenInput();
	});
	byId('github-token-remove').addEventListener('click', () => {
		if (!bridge) return;
		showModal('Remove GitHub token?', 'Updates will use anonymous requests. The token will still exist on GitHub.', 'Remove', () => {
			clearTokenInput();
			bridge.setGitHubToken('');
		});
	});

	// ---- Lists ----

	// Fills a list with tiles. The chosen tile is the list's one Tab stop, and
	// its details are beside the list. An entry without a value is only a mark.
	function renderOptions(list, entries, selectedValue, emptyMessage, onSelect) {
		const hadFocus = list.contains(document.activeElement);
		list.replaceChildren(...entries.map((entry) => {
			const cells = entry.cells.map((text) => make('span', text === 'Installed' ? 'installed' : '', text));
			if (!entry.value) {
				const mark = make('div', 'shelf-item mark', ...cells);
				mark.setAttribute('aria-hidden', 'true');
				return mark;
			}
			const option = make('button', 'shelf-item px-tile', ...cells);
			option.type = 'button';
			option.setAttribute('role', 'option');
			option.dataset.value = entry.value;
			if (entry.help) option.dataset.help = entry.help;
			const choose = (chosen) => {
				option.setAttribute('aria-selected', String(chosen));
				option.tabIndex = chosen ? 0 : -1;
			};
			choose(entry.value === selectedValue);
			option.addEventListener('click', () => {
				list.querySelectorAll('[aria-selected="true"]').forEach((item) => {
					item.setAttribute('aria-selected', 'false');
					item.tabIndex = -1;
				});
				choose(true);
				onSelect(entry.value);
			});
			return option;
		}));
		if (!entries.length) list.append(make('p', 'shelf-empty', emptyMessage));
		if (hadFocus) focusList();
	}

	// Fifty tiles a page. Returns the open page's entries.
	function pageOf(entries, prefix, page) {
		const pageCount = Math.max(1, Math.ceil(entries.length / PAGE_SIZE));
		page = Math.min(page, pageCount - 1);
		const first = page * PAGE_SIZE;
		const shown = entries.slice(first, first + PAGE_SIZE);
		setVisible(byId(`${prefix}-pagination`), pageCount > 1);
		setText(`${prefix}-page-summary`, `${first + 1} to ${first + shown.length} of ${entries.length}`);
		byId(`${prefix}-page-prev`).disabled = page === 0;
		byId(`${prefix}-page-next`).disabled = page >= pageCount - 1;
		return [shown, page];
	}

	function currentBusy() {
		return busyOperations.size > 0;
	}

	function viewingChannel() {
		return selectedReleaseView === 'pre-release' ? 'main' : selectedReleaseView;
	}

	function channelReleases() {
		return (updateData?.releases || []).filter((release) => release.channel === viewingChannel());
	}

	function isInstalledRelease(release) {
		if (!release || !updateData) return false;
		const source = updateData.state || {};
		if (updateData.git_clone || source.source_type === 'branch' || source.source_type === 'pr') {
			return false;
		}
		return release.name === (source.source_name || updateData.version);
	}

	function updateButtonStates() {
		const busy = currentBusy();
		tokenInput.disabled = busyOperations.has('github-token');
		byId('github-token-save').disabled = busy || !tokenInput.value.trim();
		byId('github-token-remove').disabled = busy;
		for (const id of ['channel-select', 'channel-previous', 'channel-next']) byId(id).disabled = busy || !updateData;
		byId('branch-update-btn').disabled = busy || !branchCanUpdate;
		byId('git-pull-btn').disabled = busy || !gitPullAllowed;
		byId('release-install-btn').disabled = busy || !selectedRelease;
		byId('developer-install-btn').disabled = busy || !developerData || !selectedTarget;
		byId('sprites-check-btn').disabled = busy || spriteCheckUpToDate;
		byId('sprites-install-btn').disabled = busy || !spriteUpdateAvailable;
		document.querySelectorAll('.problem-btn').forEach((button) => { button.disabled = busy; });
		keepFocus();
	}

	// ---- Releases ----

	function releaseWord(release) {
		if (isInstalledRelease(release)) return 'Installed';
		if (release.latest) return 'Newest';
		if (release.older) return 'Older';
		return ['unknown', release.name].includes(updateData.version) ? '' : 'Newer';
	}

	function releaseHelp(release) {
		if (isInstalledRelease(release)) return 'You are playing this version now.';
		if (release.older) return 'Back up your save before you go back.\nBackup Manager is in the menu at the top.';
		return 'Your save and settings stay in place.\nRestart Anki after installing.';
	}

	function renderReleases() {
		const list = channelReleases();
		if (!list.some((release) => release.name === selectedRelease)) {
			selectedRelease = (list.find((release) => release.latest) || list[0])?.name || '';
		}
		setVisible(byId('release-search-field'), list.length > SEARCH_FROM);
		renderReleaseOptions();
	}

	function renderReleaseOptions() {
		const list = channelReleases();
		const query = normalizeTagSearch(byId('release-search').value.trim());
		const found = list.filter((release) => normalizeTagSearch(release.name).includes(query));
		let shown;
		[shown, releasePage] = pageOf(found, 'release', releasePage);
		// The chosen version is always one that the list shows.
		if (!shown.some((release) => release.name === selectedRelease)) selectedRelease = shown[0]?.name || '';
		const entries = shown.map((release) => ({
			value: release.name,
			cells: [release.name, formatDate(SHORT_DATE_FORMAT, release.published_at), releaseWord(release)],
			help: releaseHelp(release),
		}));
		// A version from the other channel is marked at its place among these.
		const elsewhere = (updateData?.releases || []).find(isInstalledRelease);
		if (elsewhere && !query && elsewhere.channel !== viewingChannel()) {
			const place = found.findIndex((release) => release.older);
			const at = (place < 0 ? found.length : place) - releasePage * PAGE_SIZE;
			if (at >= 0 && at <= entries.length) {
				entries.splice(at, 0, { cells: [elsewhere.name, CHANNEL_LABELS[elsewhere.channel], 'Installed'] });
			}
		}
		renderOptions(
			byId('release-select'),
			entries,
			selectedRelease,
			list.length ? 'No matching versions'
				: `No ${CHANNEL_LABELS[viewingChannel()].toLowerCase()} versions are available`,
			(name) => {
				selectedRelease = name;
				renderReleaseDetail();
			},
		);
		renderReleaseDetail();
	}

	function renderReleaseDetail() {
		const list = channelReleases();
		const release = list.find((entry) => entry.name === selectedRelease);
		const error = viewError();
		const installed = isInstalledRelease(release);
		offerFix(byId('release-view-releases'), error, !list.length);
		setText('release-title', release ? release.name : error ? 'Could not check' : '');
		setText('release-date', release ? formatDate(LONG_DATE_FORMAT, release.published_at) : '');
		setVisible(byId('release-notes'), Boolean(release));
		const latest = list.find((entry) => entry.latest);
		const yours = list.findIndex(isInstalledRelease);
		const apart = yours < 0 ? 0 : Math.abs(yours - list.indexOf(release));
		const than = (word) => `${apart ? `${apart} version${apart > 1 ? 's' : ''} ${word}` : word[0].toUpperCase() + word.slice(1)} than your ${updateData.version}.`;
		let status = '';
		if (installed) {
			status = release.latest ? 'You’re up to date.' : `You have this version. ${latest?.name} is the newest.`;
		} else if (release?.older) {
			status = `${than('older')} Newer features and save data may not work in it.`;
		} else if (release && isMainInstalled(updateData)) {
			status = 'Takes you from the pre-release back to a published version.';
		} else if (release) {
			status = release.name === updateData.version ? 'The published release of the version you have.'
				: updateData.version === 'unknown' ? 'Available to install.' : than('newer');
		}
		setText('release-status', status);
		const button = byId('release-install-btn');
		button.textContent = `Install ${selectedRelease}`;
		if (release) button.dataset.help = releaseHelp(release);
		setVisible(button, Boolean(release) && !installed);
		updateButtonStates();
		renderStatus();
	}

	function renderCommits(commits, entries) {
		commits.replaceChildren(...entries.map((commit) => {
			const sha = String(commit.sha || '');
			const cells = [make('span', '', commit.message || ''), make('code', '', sha)];
			if (!/^[\da-f]{7,40}$/i.test(sha)) return make('li', 'shelf-item', ...cells);
			const link = make('a', 'commit-link shelf-item px-tile', ...cells);
			link.href = '#';
			link.dataset.help = 'Opens this change on GitHub.';
			link.addEventListener('click', (event) => {
				event.preventDefault();
				openGitHubTarget(
					`https://github.com/h0tp-ftw/ankimon/commit/${encodeURIComponent(sha)}`,
					'Could not open the commit in your browser.',
				);
			});
			return make('li', '', link);
		}));
	}

	function isMainInstalled(data) {
		if (data.git_clone) return data.git_info?.branch === 'main';
		return data.state?.source_type === 'branch' && (data.state.source_name || 'main') === 'main';
	}

	// The commits of main (Pre-release) or of the installed source (Developer).
	function renderBranch(data) {
		const gitInfo = data?.git_info || {};
		const active = data?.active_branch || 'main';
		const localSha = typeof data?.local_sha === 'string' ? data.local_sha : '';
		const inPreRelease = selectedBranchView === 'main';
		const remoteSha = (inPreRelease ? data?.main_remote_sha : data?.remote_sha) || '';
		const compareSha = (inPreRelease ? data?.main_commit_sha : localSha) || '';
		const entries = (inPreRelease ? data?.main_commits : data?.current_commits) || [];
		// A missing list of changes doesn't stop an install. A missing commit does.
		const error = remoteSha ? '' : viewError() || 'api_error';
		offerFix(byId('branch-update-view'), error || viewError(), Boolean(error) && inPreRelease);

		// A saved main SHA on a release or PR is a comparison point. Even when
		// that SHA matches the remote, switching to main is still a real action.
		const switchingToMain = inPreRelease && !(data && isMainInstalled(data));
		const hasChanges = switchingToMain || compareSha !== remoteSha;
		const relation = data?.relation || data?.state?.git_relation || null;
		let checkout = '';
		let blocked = '';
		if (data?.git_clone) {
			if (active === 'detached') checkout = 'This checkout is detached. Choose a branch before updating.';
			else if (gitInfo.dirty) checkout = 'Commit or stash your local changes before updating.';
			const apart = localSha === data.remote_sha ? '' : {
				behind: `Your branch is ahead of ${active} on GitHub.`,
				diverged: `Your branch has diverged from ${active} on GitHub.`,
			}[relation] || '';
			blocked = checkout || (!switchingToMain && hasChanges ? apart : '');
			byId('git-notice').dataset.help = `A Git checkout gets no notifications.\n${checkout || apart || 'Commit or stash your changes before you switch.'}`;
		}
		// A checkout updates its own branch with Fast-forward, in the sidebar.
		branchCanUpdate = Boolean(data && remoteSha && !blocked && hasChanges && (inPreRelease || !data.git_clone));

		setText('branch-updates-title', inPreRelease ? 'Recent changes on main' : 'Changes to your installed source');
		const commits = byId('recent-commits');
		renderCommits(commits, entries);
		if (!entries.length) commits.append(make('li', 'shelf-empty', viewError() ? 'Could not load the changes'
			: hasChanges ? 'See the changes on GitHub' : 'No new changes'));

		const source = inPreRelease ? { sourceType: 'branch', sourceName: 'main' } : sourceLinkTarget('installed');
		const changes = `${entries.length || ''} new change${entries.length === 1 ? '' : 's'}`.trim();
		byId('active-branch-title').classList.toggle('long', source.sourceType === 'branch' && source.sourceName !== 'main');
		setText('active-branch-title', !inPreRelease ? (active === 'detached' ? 'Detached checkout' : sourceLinkLabel(source.sourceType, source.sourceName))
			: error ? 'Could not check'
			: switchingToMain ? 'Newest changes' : hasChanges ? changes[0].toUpperCase() + changes.slice(1) : 'Up to date');
		byId('branch-ref').replaceChildren(...(data && active !== 'detached' ? [
			...(inPreRelease && remoteSha ? [`main at ${remoteSha.slice(0, 7)}`] : []),
			...(!inPreRelease && data.installed_pr ? [data.installed_pr.title] : []),
			sourceLink(source, 'View on GitHub'),
		] : []));
		setText('branch-status', !data || error ? '' : blocked ||
			(!hasChanges ? 'You have every change so far.'
				: inPreRelease || isHighRiskTarget({ type: data.source_type, name: data.source_name })
					? HIGH_RISK_UPDATE_MESSAGE : 'An update is available.'));
		const branchButton = byId('branch-update-btn');
		branchButton.textContent = switchingToMain ? 'Switch to pre-release'
			: inPreRelease ? 'Update now' : 'Update installed source';
		setVisible(branchButton, branchCanUpdate);

		// What is installed, on Developer only.
		const hasBranchViews = Boolean(data?.show_branch_views);
		const mainCommitSha = data?.main_commit_sha || '';
		setVisible(byId('installed-source'), !inPreRelease);
		setText('installed-commit', localSha.slice(0, 7) || 'Unknown');
		setText('commit-date', formatDate(SOURCE_DATE_FORMAT, data?.commit_date) || 'Unknown');
		setVisible(byId('pre-release-source-row'), hasBranchViews);
		setText('pre-release-commit', mainCommitSha.slice(0, 7) || 'Unknown');
		setText('pre-release-commit-date', formatDate(SOURCE_DATE_FORMAT, data?.main_commit_date) || 'Unknown');
		setText('last-update-installed', (Number(data?.installed_at) > 0 &&
			formatDate(SOURCE_DATE_FORMAT, Number(data.installed_at) * 1000)) || 'Never');

		setText('git-info', [active, gitInfo.sha].filter(Boolean).join(' at '));
		gitPullAllowed = Boolean(
			data?.git_clone &&
			gitInfo.branch &&
			gitInfo.branch !== 'HEAD' &&
			!gitInfo.dirty &&
			data.remote_sha &&
			!['behind', 'diverged'].includes(relation),
		);
	}

	function switchReleaseView(view, guessed = false) {
		guessedReleaseView = guessed;
		if (selectedReleaseView !== view) {
			selectedRelease = '';
			releasePage = 0;
			byId('release-search').value = '';
		}
		selectedReleaseView = view;
		markCurrent(document.querySelectorAll('[data-release-view]'), (button) => button.dataset.releaseView === view);
		const preRelease = view === 'pre-release';
		setVisible(byId('release-view-releases'), !preRelease);
		setVisible(byId('release-view-pre-release'), preRelease);
		if (!updateData && !updateLoadFailed) return;
		if (preRelease) {
			byId('release-view-pre-release').prepend(byId('branch-update-view'));
			selectedBranchView = 'main';
			renderBranch(updateData);
		} else {
			renderReleases();
		}
		updateButtonStates();
		renderStatus();
	}

	// ---- Notifications, in the sidebar for every section ----

	// Browsing versions never opts the user into a different update feed.
	function renderChannel() {
		if (!updateData) return;
		const { channel, git_clone: git, state, skip_until: skipUntil } = updateData;
		const branch = state?.source_type === 'branch' && state.source_name;
		// The startup poll follows an installed branch only.
		const mainWaits = channel === 'main' && !branch && state?.source_type;
		const select = byId('channel-select');
		const main = select.querySelector('[value="main"]');
		main.disabled = branch !== 'main';
		main.textContent = branch && branch !== 'main' ? 'Side branch' : CHANNEL_LABELS.main;
		select.value = channel;
		const paused = Number(skipUntil) > Date.now() / 1000;
		const until = paused ? `Paused until ${formatDate(LONG_DATE_FORMAT, skipUntil * 1000)}.` : '';
		byId('channel-stepper').classList.toggle('waiting', paused || Boolean(mainWaits));
		byId('channel-stepper').dataset.help = [
			mainWaits ? 'No news until you switch to the pre-release.'
				: channel !== 'main' ? `You hear about each new ${CHANNEL_LABELS[channel]} version.`
				: `You hear about changes to the ${branch || 'main'} branch.`,
			until || (branch === 'main' ? '' : 'To pick Pre-release, switch to it first.'),
		].join('\n');
		const snooze = byId('branch-snooze');
		setSwitch(snooze, paused);
		snooze.parentElement.dataset.help = `${until || 'Hides news about updates for a week.'}\nYou can still install updates here.`;
		setSwitch(byId('sprites-snooze'), Boolean(updateData.sprite_snoozed));
		const onSprites = selectedTab === 'sprites';
		setVisible(byId('channel-settings'), !git);
		setVisible(byId('git-notice'), git);
		setVisible(snooze.parentElement, !onSprites && !git);
		setVisible(byId('sprites-snooze').parentElement, onSprites);
		setText('notify-toggle', onSprites ? (updateData.sprite_snoozed ? 'Sprites paused' : 'Notifications')
			: git ? 'Git checkout' : paused ? 'Notify: paused' : `Notify: ${select.selectedOptions[0].textContent}`);
	}

	function setChannel(target) {
		if (!bridge || !updateData || channelSaving || currentBusy() || target === updateData.channel) {
			renderChannel();
			return;
		}
		channelSaving = true;
		bridge.setChannel(target, (saved) => {
			channelSaving = false;
			if (saved) updateData.channel = target;
			else showToast('Could not save the update channel. Try again.');
			renderChannel();
			renderStatus();
		});
	}

	function stepChannel(offset) {
		const select = byId('channel-select');
		const choices = [...select.options].filter((option) => !option.disabled);
		const index = choices.indexOf(select.selectedOptions[0]);
		const next = index < 0 && offset < 0 ? choices.length - 1 : (index + offset + choices.length) % choices.length;
		select.value = choices[next].value;
		setChannel(select.value);
	}

	function wireSnooze(id, save, saved) {
		const button = byId(id);
		button.addEventListener('click', () => {
			if (!bridge || !updateData) return;
			const on = !isOn(button);
			save(on, (done) => {
				if (done) saved(on);
				else showToast('Could not save the pause. Try again.');
				renderChannel();
				renderStatus();
			});
		});
	}
	wireSnooze('branch-snooze', (on, done) => bridge.setBranchSnooze(on, done), (on) => {
		updateData.skip_until = on ? Date.now() / 1000 + 604800 : 0;
	});
	wireSnooze('sprites-snooze', (on, done) => bridge.setSpriteSnooze(on, done), (on) => {
		updateData.sprite_snoozed = on;
	});

	// In a narrow window the notifications are a pop-up on this button.
	function openNotifications(open) {
		byId('notifications').classList.toggle('open', open);
		byId('notifications').classList.toggle('px-box', open);
		byId('notify-toggle').setAttribute('aria-expanded', String(open));
	}
	byId('notify-toggle').addEventListener('click', () => {
		openNotifications(!byId('notifications').classList.contains('open'));
	});
	for (const type of ['pointerdown', 'focusin']) {
		document.addEventListener(type, (event) => {
			if (!event.target.closest('#notifications, #notify-toggle')) openNotifications(false);
		});
	}
	matchMedia('(max-width: 760px)').addEventListener('change', () => openNotifications(false));

	// ---- Header ----

	function renderVersion(data) {
		const state = data.state || {};
		let version = '';
		if (data.git_clone) {
			version = 'Git checkout';
		} else if (state.source_type === 'branch' && state.source_name === 'main') {
			version = 'Pre-release';
		} else if (state.source_type === 'branch') {
			version = `Branch ${state.source_name}`;
		} else if (state.source_type === 'pr') {
			version = `PR #${state.source_name}`;
		} else if (state.source_type === 'tag') {
			version = `Tag ${state.source_name}`;
		} else if (data.version !== 'unknown') {
			version = data.experimental_build ? 'Experimental' : 'Stable';
		}
		const installed = byId('installed-version');
		installed.replaceChildren('Installed: ', make('strong', '', data.version), ' ', make('span', 'installed-source-detail', version));
		installed.title = version;
	}

	// ---- Developer ----

	function loadDeveloper() {
		developerLoading = true;
		developerLoadFailed = false;
		bridge.loadDeveloperData();
	}

	function showDeveloperWarningIfNeeded(force = false) {
		if (!bridge || (!force && developerWarningShown)) return;
		bridge.getDeveloperWarningHidden((hidden) => {
			if (modalSession) return;
			if (!force && (hidden || developerWarningShown || selectedTab !== 'developer')) return;
			developerWarningShown = true;
			const { row, button } = switchRow('Don’t show this again', Boolean(hidden));
			const content = document.createDocumentFragment();
			content.append(make('p', '', 'Pull requests and branches are for testing. They can change your save or stop Ankimon from loading. Only install code you trust.'), row);
			showModal(
				'Testing changes in Ankimon',
				content,
				'Got it',
				() => bridge.setDeveloperWarningHidden(isOn(button), (saved) => {
					if (!saved) showToast('Could not save the developer warning setting.');
				}),
				{ showCancel: false },
			);
		});
	}

	function switchDeveloperView(view) {
		if (view === 'current' && !hasInstalledSource()) view = 'pr';
		if (view !== 'token') clearTokenInput();
		selectedDeveloperView = view;
		markCurrent(document.querySelectorAll('[data-developer-view]'), (button) => button.dataset.developerView === view);
		const isList = !['current', 'token'].includes(view);
		setVisible(byId('developer-view-source'), isList);
		setVisible(byId('developer-view-current'), view === 'current');
		setVisible(accessPanel, view === 'token');
		if (isList && selectedSourceType !== view) {
			selectedSourceType = view;
			sourcePage = 0;
			clearTimeout(prLookupTimer);
			prLookupFailure = null;
			byId('pr-search').value = '';
			renderDeveloperTargets(true);
		} else if (isList) {
			renderDeveloperTargets();
		} else if (view === 'current') {
			selectedBranchView = 'current';
			byId('developer-view-current').prepend(byId('branch-update-view'));
			renderBranch(updateData);
		}
		updateButtonStates();
		renderStatus();
	}

	function hasInstalledSource() {
		return Boolean(updateData && (updateData.state?.source_type || updateData.git_clone));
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
		const loaded = Array.isArray(developerData?.prs) ? developerData.prs : [];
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
			renderStatus();
			if (bridge) bridge.lookupPullRequest(number);
		}, PR_LOOKUP_DELAY_MS);
	}

	// What the dialogue box says about the number in the search, or null.
	function pullRequestLookupNotice() {
		const number = searchedPullRequestNumber();
		if (!number || isListedPullRequest(number)) return null;
		if (prLookupFailure?.number === number) {
			const [text, detail] = problemText(prLookupFailure.status).split('\n');
			return { text, detail };
		}
		if (prLookupsInFlight.has(number)) return { text: `Looking up #${number}`, percent: null };
		// Matches such as #1055 for "10" stay listed, so say what they are.
		const matches = byId('source-target').querySelector('[role="option"]');
		return {
			merged: { text: `#${number} was merged.`, detail: 'Its changes are already in the pre-release.' },
			closed: { text: `#${number} is closed.`, detail: 'Only open pull requests can be installed.' },
			not_found: { text: `No pull request #${number}.`, detail: matches ? `The list shows others that contain ${number}.` : 'Check the number and try again.' },
		}[prLookupOutcomes.get(number)] || null;
	}

	function sourceEntries() {
		const entries = {
			pr: pullRequestEntries(),
			branch: (developerData?.branches || []).filter((entry) => entry.name !== 'main'),
			tag: developerData?.tags || [],
		}[selectedSourceType];
		return entries.map((entry) => ({ ...entry, value: String(entry.number ?? entry.name) }));
	}

	function isInstalledSource(value) {
		const state = updateData?.state || {};
		return !updateData?.git_clone && state.source_type === selectedSourceType && String(state.source_name) === value;
	}

	function renderDeveloperTargets(resetSelection = false) {
		const type = selectedSourceType;
		const search = byId('pr-search');
		const list = byId('source-target');
		const names = { pr: 'pull requests', branch: 'side branches', tag: 'tags' }[type];
		search.placeholder = type === 'pr' ? 'Search by number or title' : `Search ${names}`;
		search.setAttribute('aria-label', `Search ${names}`);
		list.setAttribute('aria-label', names);
		const all = sourceEntries();
		const query = search.value.trim().toLocaleLowerCase();
		const numberQuery = query.replace(/^#/, '');
		const entries = all.filter((entry) => type === 'pr'
			? entry.value.includes(numberQuery) || String(entry.title || '').toLocaleLowerCase().includes(query)
			: type === 'tag' ? normalizeTagSearch(entry.name).includes(normalizeTagSearch(query))
			: entry.name.toLocaleLowerCase().includes(query));
		let shown;
		[shown, sourcePage] = pageOf(entries, 'pr', sourcePage);
		// A pull request found by number is listed first but never becomes
		// the default pick; the first loaded one stays that.
		if (resetSelection || !shown.some((entry) => entry.value === selectedTarget)) {
			const first = String(developerData?.prs?.[0]?.number);
			selectedTarget = (shown.find((entry) => !query && entry.value === first) || shown[0])?.value || '';
		}
		renderOptions(
			list,
			shown.map((entry) => ({
				value: entry.value,
				cells: [
					...(type === 'pr' ? [`#${entry.number}`, entry.title] : [entry.name]),
					isInstalledSource(entry.value) ? 'Installed' : '',
				],
			})),
			selectedTarget,
			!developerData && !developerLoadFailed ? '' : all.length ? `No matching ${names}` : `No ${names} to show`,
			(value) => {
				selectedTarget = value;
				renderTarget();
			},
		);
		list.dataset.type = type;
		if (resetSelection) list.scrollTop = 0;
		renderTarget();
	}

	function renderTarget() {
		const type = selectedSourceType;
		const entry = sourceEntries().find((item) => item.value === selectedTarget);
		const error = viewError();
		const label = entry && sourceLinkLabel(type, entry.value).replace('PR ', '');
		const title = byId('source-title');
		offerFix(byId('developer-view-source'), error, !sourceEntries().length);
		title.textContent = label || (error ? 'Could not check' : '');
		title.classList.toggle('long', Boolean(entry) && type === 'branch');
		byId('source-ref').replaceChildren(...(entry ? [
			...(entry.head_ref ? [entry.head_ref] : []),
			sourceLink({ sourceType: type, sourceName: entry.value }, 'View on GitHub'),
		] : []));
		const release = type === 'tag' && updateData?.releases.some((item) => item.name === entry?.name);
		setText('source-status', !entry ? '' : entry.title ||
			(type === 'branch' ? HIGH_RISK_UPDATE_MESSAGE : release ? 'The same code as the release.' : 'This tag doesn’t match a published release.'));
		const button = byId('developer-install-btn');
		button.textContent = type === 'branch' ? 'Install this branch' : `Install ${type === 'pr' ? 'PR ' : ''}${label}`;
		setVisible(button, Boolean(entry));
		updateButtonStates();
		renderStatus();
	}

	// ---- Sections ----

	function switchTab(tab) {
		selectedTab = tab;
		if (tab !== 'developer') clearTokenInput();
		markCurrent(document.querySelectorAll('.update-tab-link'), (button) => button.dataset.tab === tab);
		document.querySelectorAll('.tab-panel').forEach((panel) => {
			panel.classList.toggle('active', panel.id === `panel-${tab}`);
		});
		byId('section-select').value = tab;
		setText('section-title', byId('section-select').selectedOptions[0].textContent);
		setVisible(byId('developer-warning-info'), tab === 'developer');
		renderChannel();
		if (tab === 'developer') {
			if (!developerData && !developerLoading && bridge) loadDeveloper();
			switchDeveloperView(selectedDeveloperView);
			showDeveloperWarningIfNeeded();
		} else if (tab === 'releases') {
			switchReleaseView(selectedReleaseView || 'stable', guessedReleaseView || !selectedReleaseView);
		}
		renderStatus();
	}

	// ---- Installing ----

	function startInstall(sourceType, sourceName) {
		showWork({ text: 'Preparing update', percent: null });
		bridge.installUpdate(sourceType, sourceName, (result) => {
			if (result && result.success === false) {
				endWork({ text: 'Update could not be started.', detail: result.message, failed: true });
			}
		});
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
		const link = make('a', 'px-link out', label);
		link.href = '#';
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
		if (!navBridge?.openBackupManager) {
			return make('p', '', 'Back up your save first in Ankimon → Saves & Backups → Backup Manager.');
		}
		const link = make('button', 'px-link', 'Back up your save');
		link.type = 'button';
		link.addEventListener('click', () => {
			byId('modal-cancel').click();
			navBridge.openBackupManager();
		});
		return make('p', '', link, ' before installing.');
	}

	function install(sourceType, sourceName, prTitle = '') {
		if (!bridge || !updateData || currentBusy()) return;
		const target = sourceLinkTarget(sourceType, sourceName);
		const { sourceType: type, sourceName: name } = target;
		const requireTrust = isHighRiskTarget({ type, name });
		const release = ['tag', 'release'].includes(type)
			? updateData.releases.find((entry) => entry.name === name) : null;
		const preRelease = type === 'branch' && name === 'main' && !updateData.git_clone;
		const updating = sourceType === 'installed' || (preRelease && isMainInstalled(updateData));
		const action = sourceType === 'current' ? 'Fast-forward' : updating ? 'Update' : 'Install';
		const label = preRelease ? 'the pre-release'
			: type === 'branch' ? `branch ${name}`
			: type === 'tag' ? `tag ${name}`
			: sourceLinkLabel(type, name);
		const linkText = type === 'pr' ? prTitle || 'View pull request'
			: type === 'release' ? 'Release notes' : 'View on GitHub';
		const content = document.createDocumentFragment();
		content.append(make('p', '', sourceLink(target, linkText)));

		const replacing = installedExternalSource();
		if (replacing && (replacing.sourceType !== type || replacing.sourceName !== name)) {
			const previousName = replacing.sourceType === 'branch'
				? `branch ${replacing.sourceName}` : `PR #${replacing.sourceName}`;
			content.append(make('p', '', 'This will replace ', sourceLink(replacing, previousName), '.'));
		}

		const returning = release && isMainInstalled(updateData);
		let explanation = 'Your save and settings stay in place. Restart Anki after installing.';
		if (requireTrust) {
			const reason = type === 'pr'
				? 'This pull request may not have been reviewed yet.'
				: type === 'tag' ? 'This tag doesn’t match a published release.'
				: 'This branch contains unreleased changes.';
			explanation = `${reason} Its code will run in Anki and could change your save or stop Ankimon from loading.`;
		} else if (release?.older) {
			explanation = `This version is older than ${updateData.version}. Newer features and save data may not work in it.`;
		} else if (returning) {
			explanation = 'Changes made since this release won’t be available after you switch back.';
		}
		content.append(make('p', '', explanation));
		if (returning && name === updateData.compared_release && updateData.release_lost_commits?.length) {
			const list = make('ul', 'commit-list lost-commit-list');
			renderCommits(list, updateData.release_lost_commits);
			content.append(make('details', '', make('summary', '', 'Changes missing from this release'), list));
		}
		if (updateData.git_clone) {
			content.append(make('p', '', 'This changes your Git checkout. Your local branches and commits are kept.'));
		}
		if (requireTrust || release?.older || returning) content.append(backupAdvice());
		showModal(
			`${action} ${label}?`, content, action,
			() => startInstall(sourceType, sourceName),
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
			if (!opened) showToast(errorMessage);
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
		const ref = (sourceName || 'main').split('/').map(encodeURIComponent).join('/');
		const path = { pr: 'pull', release: 'releases/tag' }[sourceType] || 'tree';
		return `https://github.com/h0tp-ftw/ankimon/${path}/${ref}`;
	}

	function installActiveBranch() {
		if (!updateData || !branchCanUpdate) return;
		if (selectedBranchView === 'main' || isMainInstalled(updateData)) install('branch', 'main');
		else install('installed', 'current', updateData.installed_pr?.title);
	}

	// ---- Sprites ----

	// The outcome of a check: a headline beside the New / Changed / Removed
	// files. Without paths the three groups stay, with a dash for a count.
	function renderSpriteDates() {
		setText('sprites-installed-date', updateData
			? formatDate(SHORT_DATE_FORMAT, updateData.sprites_updated_at * 1000 || '') || 'Unknown' : '');
		setText('sprites-newest-date', formatDate(SHORT_DATE_FORMAT, newestSpriteDate) ||
			(spriteCheckUpToDate ? 'Same as yours' : 'Not checked yet'));
	}

	function setSpriteResult(message, paths = null, problem = '') {
		spriteProblem = problem;
		setText('sprites-result-status', message);
		document.querySelectorAll('#sprites-counts .sprite-count').forEach((group) => {
			const files = paths ? paths[group.dataset.count] || [] : [];
			group.querySelector('.sprite-count-value').textContent = paths ? requestCount(files.length) : '–';
			const items = files.slice(0, SPRITE_FILES_SHOWN).map((path) => {
				const cut = path.lastIndexOf('/') + 1;
				return make('li', 'shelf-item', make('span', '', path.slice(cut)), make('span', '', path.slice(0, cut - 1)));
			});
			if (files.length > items.length) {
				items.push(make('li', 'shelf-item', make('span', '', `And ${requestCount(files.length - items.length)} more`)));
			}
			group.querySelector('ul').replaceChildren(...items);
		});
		const list = byId('sprites-counts');
		if (paths) list.tabIndex = 0;
		else list.removeAttribute('tabindex');
		offerFix(document.querySelector('#panel-sprites .shelf'), problem === 'rate_limited' ? problem : '');
		setVisible(byId('sprites-install-btn'), spriteUpdateAvailable);
		setVisible(byId('sprites-check-btn'), !spriteCheckUpToDate);
		byId('sprites-check-btn').classList.toggle('primary', !spriteUpdateAvailable && problem !== 'rate_limited');
		renderSpriteDates();
		updateButtonStates();
		renderStatus();
	}

	// ---- Replies from Python ----

	window.onUpdateData = (data) => {
		updateData = data;
		updateLoadFailed = '';
		spriteCheckUpToDate = Boolean(data.sprite_check_up_to_date);
		if (spriteCheckUpToDate) setSpriteResult('Up to date', {});
		renderVersion(data);
		renderChannel();
		renderSpriteDates();
		setVisible(document.querySelector('[data-developer-view="current"]'), hasInstalledSource());
		const initialView = data.channel === 'main' ? 'pre-release' : data.channel;
		if (guessedReleaseView) selectedReleaseView = null;
		// A refresh keeps the list that is open.
		if (selectedTab === 'developer') {
			selectedReleaseView ||= initialView || 'stable';
			renderBranch(data);
			switchDeveloperView(selectedDeveloperView);
		} else {
			switchReleaseView(selectedReleaseView || initialView || 'stable');
			if (selectedReleaseView !== 'pre-release') renderBranch(data);
		}
		updateButtonStates();
	};

	window.onDeveloperData = (data) => {
		developerData = data;
		developerLoading = false;
		developerLoadFailed = false;
		renderDeveloperTargets();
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
			prLookupFailure = { number, status: ['rate_limited', 'connection'].includes(status) ? status : 'api_error' };
		}
		// The pull request that was typed, not a partial match.
		if (status === 'open' && data.pr) selectedTarget = number;
		renderDeveloperTargets();
	};

	window.onDeveloperLoadFailed = () => {
		developerLoading = false;
		developerLoadFailed = true;
		renderDeveloperTargets();
	};

	window.onUpdateLoadFailed = (data) => {
		updateLoadFailed = data.message || 'Please try again later.';
		if (updateData) endWork({ text: 'Could not check for updates.', detail: updateLoadFailed });
		else {
			setText('installed-version', 'Installed: Unknown');
			switchReleaseView(selectedReleaseView || 'stable', guessedReleaseView || !selectedReleaseView);
		}
	};

	window.onUpdateCodeError = (data) => {
		setCodeError(data.message, data.traceback);
	};

	window.onUpdateOperation = (data) => {
		if (data.busy) busyOperations.add(data.kind);
		else busyOperations.delete(data.kind);
		if (data.busy && data.kind === 'developer') {
			developerLoading = true;
			developerLoadFailed = false;
		}
		if (!data.busy && data.kind === 'developer' && !developerData) developerLoading = false;
		if (data.busy && data.kind === 'sprites-check') showWork({ text: 'Checking for sprite updates', percent: 0 });
		if (data.busy && data.kind === 'sprites-install') showWork({ text: 'Updating sprites', percent: 0 });
		updateButtonStates();
		renderStatus();
	};

	window.onUpdateInstallStarted = (data) => {
		showWork({
			text: data.label ? `Downloading ${data.label}` : 'Preparing update',
			percent: updateData?.git_clone ? 0 : null,
		});
	};

	window.onUpdateProgress = (data) => showWork({ percent: data.percent });
	window.onUpdateStatus = (data) => showWork({ text: data.message });
	window.onSpritesCheckProgress = (data) => {
		showWork({ text: data.message || 'Checking for sprite updates', percent: data.percent });
	};

	window.onUpdateFinished = (data) => {
		if (data.success) {
			restartNeeded = true;
			const detail = (data.status || data.message || '').replace(/^Update complete[.!]?\s*/i, '');
			endWork({ text: 'Update complete.', detail: detail || 'Restart Anki to use the new version.' });
			showModal('Update complete', 'Restart Anki to use the new version.', 'Close', null, { showCancel: false });
			return;
		}
		const message = data.message || 'The update failed.';
		endWork({ text: message, failed: true });
		showModal('Update failed', message, 'Close', null, { showCancel: false });
	};

	window.onSpritesChecked = (result) => {
		work = null;
		spriteUpdateAvailable = result.status === 'update_available';
		spriteCheckUpToDate = result.status === 'up_to_date';
		newestSpriteDate = result.remote_date || newestSpriteDate;
		if (spriteCheckUpToDate) setSpriteResult('Up to date', {});
		else if (result.status === 'error') {
			setSpriteResult('Could not check', null, result.rate_limited ? 'rate_limited' : `Could not check for sprites.\n${result.error}`);
		} else if (spriteUpdateAvailable) {
			const count = ['added', 'modified', 'deleted'].reduce((sum, key) => sum + (result[key]?.length || 0), 0);
			setSpriteResult(`${requestCount(count)} sprite${count === 1 ? '' : 's'} to update`, result);
		}
	};

	window.onSpritesCheckFailed = (data) => {
		window.onSpritesChecked({ status: 'error', rate_limited: data.rate_limited, error: data.message });
	};

	window.onSpriteProgress = (data) => showWork({ percent: data.percent });
	window.onSpriteStatus = (data) => showWork({ text: data.message });

	window.onSpritesFinished = (data) => {
		// After a failure the same files can be tried again.
		spriteUpdateAvailable = !data.success && spriteUpdateAvailable;
		if (data.success) {
			if (updateData) updateData.sprites_updated_at = Date.now() / 1000;
			setSpriteResult('Sprites updated');
			endWork({ text: 'Update complete.', detail: data.message });
		} else endWork({ text: `Update failed. ${data.message}`, failed: true });
		updateButtonStates();
	};

	window.refreshUpdateManager = () => {
		if (bridge) bridge.loadData();
	};

	// ---- Keyboard: sections on the left, tabs above, list, then its details ----

	function focusOn(element) {
		if (!element || element.disabled || !isShown(element)) return false;
		element.focus({ preventScroll: true });
		element.scrollIntoView({ block: 'nearest', inline: 'nearest' });
		return true;
	}

	const shown = (selector, root = document) => [...root.querySelectorAll(selector)]
		.filter((element) => !element.disabled && isShown(element));
	const openShelf = () => shown('.shelf')[0];
	const listItems = () => shown('.shelf-list :is(button, a)', openShelf());
	const pagerButtons = () => shown('.pager button', openShelf());
	const detailControls = () => shown(':is(.shelf-detail, .token-editor) :is(button, a)', openShelf());
	const searchField = () => shown('.search-field input', openShelf())[0];

	// A pressed button is disabled while its work runs, and may be gone after it.
	// The cursor then goes back to it, or to what is there instead.
	let lastFocused = null;
	document.addEventListener('pointerdown', () => { lastFocused = null; }, true);
	document.addEventListener('focusin', (event) => { lastFocused = event.target; });

	function keepFocus() {
		const active = document.activeElement;
		if (!lastFocused || modalSession || currentBusy()) return;
		if (active !== document.body && !active.disabled && isShown(active)) return;
		if (!focusOn(lastFocused)) focusDetail() || focusList() || focusSection();
	}

	// In a narrow window a dropdown stands in for the sections.
	function focusSection() {
		return focusOn(document.querySelector('.update-tab-link[aria-current="true"]')) || focusOn(byId('section-select'));
	}

	const headerControls = () => shown('.top-bar :is(select, button)');

	function focusHeader() {
		return focusOn(headerControls()[0]);
	}

	function stepSection() {
		const select = byId('section-select');
		select.selectedIndex = (select.selectedIndex + 1) % select.length;
		switchTab(select.value);
		focusOn(select);
	}

	function focusTab() {
		return focusOn(shown('.px-tab[aria-current="true"]')[0]);
	}

	// Where the cursor enters the left side: the chosen entry, else the first.
	function listEntry() {
		const items = listItems();
		return items.find((item) => item.getAttribute('aria-selected') === 'true') || items[0] ||
			shown('#sprites-counts[tabindex], #github-token')[0];
	}

	function focusList() {
		return focusOn(listEntry()) || focusDetail();
	}

	// The one main action, or the first control if there is none.
	function focusDetail() {
		const controls = detailControls();
		return focusOn(controls.find((button) => button.matches('.primary')) || controls[0]);
	}

	// Returns true if the key moved the cursor.
	function onArrowKey(key, target) {
		const offset = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[key];
		const jump = { Home: 0, End: -1 }[key];
		if (!offset && jump === undefined) return false;
		const vertical = !['ArrowLeft', 'ArrowRight'].includes(key);
		const step = (group) => group[jump === undefined ? group.indexOf(target) + offset : (jump + group.length) % group.length];

		const side = shown('.sidebar :is(.update-tab-link, #channel-select, #git-pull-btn, .px-switch)');
		if (side.includes(target)) {
			if (vertical) {
				const next = step(side) || side[offset > 0 ? 0 : side.length - 1];
				focusOn(next);
				if (next.dataset.tab) switchTab(next.dataset.tab);
			} else if (target.matches('select')) stepChannel(offset);
			// A switch moves with the key: left is off, right is on.
			else if (target.matches('.px-switch')) {
				if (isOn(target) !== offset > 0) target.click();
			} else return offset > 0 && (focusTab() || focusList());
			return true;
		}
		const header = headerControls();
		if (header.includes(target)) {
			if (key === 'ArrowUp') return focusOn(byId('notify-toggle')) || true;
			if (key === 'ArrowDown') return focusTab() || focusList();
			return focusOn(step(header)) || (offset < 0 && focusSection()) || true;
		}
		if (target.matches('#notify-toggle')) {
			if (key !== 'ArrowDown') return true;
			return focusOn(shown('#notifications.open :is(select, #git-pull-btn, .px-switch)')[0]) || focusHeader();
		}
		if (target.matches('.px-tab')) {
			if (key === 'ArrowUp') return focusHeader() || true;
			if (key === 'ArrowDown') return focusList();
			const next = step(shown('.px-tab'));
			if (next) next.click();
			return next ? focusOn(next) : offset < 0 && focusSection();
		}
		if (target.matches('input')) {
			if (!vertical || !offset) return false;
			return offset < 0 ? focusTab() || focusHeader() || true : target === tokenInput ? focusDetail() : focusList();
		}
		const items = listItems();
		if (items.includes(target)) {
			if (!vertical) return offset > 0 ? focusDetail() : focusSection();
			const next = step(items);
			if (next) {
				focusOn(next);
				if (next.matches('[role="option"]')) next.click();
				return true;
			}
			// Past the ends: up to the search or the tabs, down to the pages or the details.
			return offset > 0 ? focusOn(pagerButtons().at(-1)) || focusDetail() || true
				: focusOn(searchField()) || focusTab() || focusHeader() || true;
		}
		const pages = pagerButtons();
		if (pages.includes(target)) {
			if (key === 'ArrowUp') return focusOn(items.at(-1));
			return (!vertical && focusOn(step(pages))) || (offset > 0 ? focusDetail() : focusSection()) || true;
		}
		if (target.matches('#sprites-counts')) {
			if (!vertical) return offset > 0 ? focusDetail() : focusSection();
			return offset < 0 && !target.scrollTop && focusHeader();
		}
		const controls = detailControls();
		if (controls.includes(target)) {
			const entry = listEntry();
			if (key === 'ArrowLeft') return focusOn(entry) || focusSection();
			const next = step(controls);
			if (next || key !== 'ArrowUp') return focusOn(next) || true;
			const stacked = entry?.getBoundingClientRect().bottom <= target.getBoundingClientRect().top;
			return (stacked && focusOn(entry)) || focusTab() || focusHeader() || true;
		}
		return target === document.body && vertical && focusList();
	}

	document.addEventListener('keydown', (event) => {
		if (event.defaultPrevented || event.isComposing || modalSession ||
			event.metaKey || event.ctrlKey || event.altKey || event.shiftKey ||
			!byId('nav-menu').classList.contains('hidden')) return;
		const target = document.activeElement;
		const { key } = event;
		const field = searchField();
		if (key === 'Escape' && byId('notifications').classList.contains('open')) {
			openNotifications(false);
			byId('notify-toggle').focus();
		} else if (key === 'Escape' && target === field && field.value) {
			field.value = '';
			field.dispatchEvent(new Event('input'));
		} else if (key === '/' && field && !target.matches('input')) {
			focusOn(field);
			field.select();
		} else if ((key === 'Enter' || key === ' ') && target.matches('#channel-select')) {
			stepChannel(1);
		} else if ((key === 'Enter' || key === ' ') && target.matches('#section-select')) {
			stepSection();
		} else if ((key === 'Enter' || key === ' ') && target.matches('[role="option"]')) {
			// The arrows have chosen it already, so this goes on to Install.
			focusDetail();
		} else if (key === ' ' && target.matches('a')) {
			target.click();
		} else if (!onArrowKey(key, target)) return;
		event.preventDefault();
	});

	// ---- Controls ----

	document.querySelectorAll('.update-tab-link').forEach((button) => {
		button.addEventListener('click', () => switchTab(button.dataset.tab));
	});
	byId('section-select').addEventListener('change', (event) => switchTab(event.target.value));
	byId('developer-warning-info').addEventListener('click', () => {
		showDeveloperWarningIfNeeded(true);
	});
	document.querySelectorAll('[data-developer-view]').forEach((button) => {
		button.addEventListener('click', () => switchDeveloperView(button.dataset.developerView));
	});
	document.querySelectorAll('[data-release-view]').forEach((button) => {
		button.addEventListener('click', () => switchReleaseView(button.dataset.releaseView));
	});
	byId('release-search').addEventListener('input', () => {
		releasePage = 0;
		renderReleaseOptions();
	});
	byId('pr-search').addEventListener('input', () => {
		sourcePage = 0;
		// A new search retries a lookup that failed (rate limit, offline).
		prLookupFailure = null;
		renderDeveloperTargets();
		schedulePullRequestLookup();
	});
	for (const [id, offset] of [['page-prev', -1], ['page-next', 1]]) {
		byId(`release-${id}`).addEventListener('click', () => {
			releasePage += offset;
			renderReleaseOptions();
			byId('release-select').scrollTop = 0;
			if (byId(`release-${id}`).disabled) focusList();
		});
		byId(`pr-${id}`).addEventListener('click', () => {
			sourcePage += offset;
			renderDeveloperTargets();
			byId('source-target').scrollTop = 0;
			if (byId(`pr-${id}`).disabled) focusList();
		});
	}
	byId('github-link').addEventListener('click', () => {
		if (bridge) {
			bridge.openGitHub((opened) => {
				if (!opened) showToast('Could not open Ankimon on GitHub.');
			});
		}
	});
	byId('channel-select').addEventListener('change', (event) => setChannel(event.target.value));
	byId('channel-previous').addEventListener('click', () => stepChannel(-1));
	byId('channel-next').addEventListener('click', () => stepChannel(1));
	// A click anywhere on a row works its switch. A label does so by itself.
	document.addEventListener('click', (event) => {
		if (!event.target.closest('button, label')) event.target.closest('.px-row')?.querySelector('.px-switch').click();
	});
	byId('channel-stepper').addEventListener('click', (event) => {
		if (event.target === event.currentTarget && !byId('channel-select').disabled) stepChannel(1);
	});
	byId('branch-update-btn').addEventListener('click', installActiveBranch);
	byId('git-pull-btn').addEventListener('click', () => install('current', 'current'));
	byId('release-notes').addEventListener('click', () => {
		openGitHubTarget(sourceUrl('release', selectedRelease), 'Could not open the release notes.');
	});
	byId('release-install-btn').addEventListener('click', () => {
		if (channelReleases().some((release) => release.name === selectedRelease)) {
			install('release', selectedRelease);
		}
	});
	byId('developer-install-btn').addEventListener('click', () => {
		const entry = developerData && sourceEntries().find((item) => item.value === selectedTarget);
		if (entry) install(selectedSourceType, entry.value, entry.title);
	});
	byId('sprites-check-btn').addEventListener('click', () => {
		if (!bridge || spriteCheckUpToDate) return;
		spriteUpdateAvailable = false;
		setSpriteResult('Not checked yet');
		bridge.checkSprites();
	});
	byId('sprites-install-btn').addEventListener('click', () => {
		if (!bridge) return;
		bridge.installSprites((result) => {
			if (result && result.success === false) endWork({ text: 'Update could not be started.', detail: result.message, failed: true });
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
