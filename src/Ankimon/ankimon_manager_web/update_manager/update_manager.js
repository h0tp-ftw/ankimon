(() => {
	'use strict';

	let bridge = null;
	let navBridge = null;
	let updateData = null;
	let developerData = null;
	let developerLoading = false;
	let developerLoadFailed = false;
	let developerWarningShown = false;
	let selectedSourceType = 'pr';
	let selectedTarget = '';
	let sourcePage = 0;
	let releasePage = 0;
	let selectedRelease = '';
	let latestRelease = null;
	let channelSaving = false;
	let branchCanUpdate = false;
	let gitPullAllowed = false;
	let spriteUpdateAvailable = false;
	let spriteCheckUpToDate = false;
	let selectedBranchView = 'main';
	let selectedDeveloperView = 'source';
	let selectedReleaseView = null;
	let activeProgressKey = '';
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
	const RATE_LIMIT_MESSAGE = 'Connection rate limited, pika try again soon!';
	const DROPDOWN_PAGE_SIZE = 50;
	const CHANNEL_LABELS = { stable: 'Stable', experimental: 'Experimental', main: 'Pre-release' };
	const HIGH_RISK_UPDATE_MESSAGE = 'These changes haven’t been released yet and may break Ankimon.';
	const HIGH_RISK_ARM_DELAY_MS = 800;
	// 'checking' is the spinner shown until the first result; listing it here
	// means every re-render that clears the tones also clears it.
	const STATUS_TONES = ['checking', 'success', 'warning', 'error', 'rate-limit', 'neutral', 'high-risk'];
	// en-GB pins the "17 Nov 2026, 10:58" shape; the time zone is the viewer's.
	const SOURCE_DATE_FORMAT = new Intl.DateTimeFormat('en-GB', {
		day: 'numeric',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit',
		hour12: false,
	});
	const requestCount = new Intl.NumberFormat().format;
	const resetClock = new Intl.DateTimeFormat([], { hour: '2-digit', minute: '2-digit' });
	const accessWarnings = {
		session: 'Secure storage is unavailable. This token will be forgotten when Anki quits.',
		rejected: 'GitHub rejected the token. Using anonymous requests until you replace it.',
		unavailable: 'Could not read the saved token. Using anonymous requests.',
	};

	const byId = (id) => document.getElementById(id);
	const accessPanel = byId('github-access');
	const tokenInput = byId('github-token');
	const setText = (id, value) => { byId(id).textContent = value; };
	const setVisible = (element, visible) => element.classList.toggle('hidden', !visible);
	// Rendered at all: false for display:none on the element or any ancestor.
	const isShown = (element) => element.getClientRects().length > 0;

	// Sprites may still be downloading when the updater is first opened.
	document.querySelectorAll('.sidebar img').forEach((image) => {
		const hideMissing = () => image.classList.add('hidden');
		image.addEventListener('error', hideMissing);
		image.addEventListener('load', () => image.classList.remove('hidden'));
		if (image.complete && !image.naturalWidth) hideMissing();
	});

	// The selected sidebar tab is the current page; sub-tabs are toggle buttons.
	function markSidebarTab(button, active) {
		button.classList.toggle('active', active);
		if (active) button.setAttribute('aria-current', 'page');
		else button.removeAttribute('aria-current');
	}

	function markSubtab(button, active) {
		button.classList.toggle('active', active);
		button.setAttribute('aria-pressed', String(active));
	}

	// The wheel always scrolls the page; the keyboard moves between tabs.
	// Arrow keys step through one row (wrapping at the ends), Home/End jump to
	// its first/last tab, and hidden tabs are skipped. The tab is focused
	// before it is activated, so a modal it opens hands focus back to it.
	function wireTabKeys(container, selector, previousKey, nextKey) {
		container.addEventListener('keydown', (event) => {
			const current = event.target.closest(selector);
			if (!current || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
			const tabs = [...container.querySelectorAll(selector)]
				.filter((tab) => !tab.disabled && isShown(tab));
			const index = tabs.indexOf(current);
			if (index < 0) return;
			const target = {
				[previousKey]: tabs[(index - 1 + tabs.length) % tabs.length],
				[nextKey]: tabs[(index + 1) % tabs.length],
				Home: tabs[0],
				End: tabs[tabs.length - 1],
			}[event.key];
			if (!target) return;
			event.preventDefault();
			target.focus();
			if (target !== current || !target.classList.contains('active')) target.click();
		});
	}

	function showToast(message, isError = false) {
		const toast = byId('toast');
		toast.textContent = message;
		toast.classList.toggle('error', isError);
		toast.classList.add('visible');
		clearTimeout(toastTimer);
		toastTimer = setTimeout(() => toast.classList.remove('visible'), 3000);
	}

	// The controls in the modal card a Tab can land on right now; the delayed
	// confirm button joins once it is armed.
	function modalControls(card) {
		return [...card.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]')]
			.filter((element) => element.tabIndex >= 0 && !element.disabled && isShown(element));
	}

	// Back to the control that opened the modal; if it has since been
	// disabled, hidden or removed, to the open panel's active sub-tab, then
	// the active sidebar tab.
	function restoreFocusAfterModal(opener) {
		const canFocus = (element) => Boolean(element) &&
			element !== document.body &&
			element.isConnected &&
			!element.disabled &&
			typeof element.focus === 'function' &&
			isShown(element) &&
			!element.closest('[inert]');
		const panel = document.querySelector('.tab-panel.active');
		const target = [
			opener,
			panel && panel.querySelector('.branch-subtab.active'),
			document.querySelector('.update-tab-link.active'),
		].find(canFocus);
		if (target) target.focus();
	}

	function checkboxRow(text, checked = false) {
		const row = document.createElement('label');
		row.className = 'check-row';
		const checkbox = document.createElement('input');
		checkbox.className = 'custom-checkbox';
		checkbox.type = 'checkbox';
		checkbox.checked = checked;
		const indicator = document.createElement('span');
		indicator.className = 'checkbox-indicator';
		indicator.setAttribute('aria-hidden', 'true');
		row.append(checkbox, indicator, document.createTextNode(text));
		return { row, checkbox };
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
		messageElement.replaceChildren();
		if (message instanceof Node) messageElement.appendChild(message);
		else messageElement.textContent = message;
		setText('modal-confirm', confirmLabel);
		setVisible(byId('modal-cancel'), showCancel);
		modal.classList.remove('hidden');
		const modalCard = modal.querySelector('.update-modal-card');
		modalCard.scrollTop = 0;
		messageElement.scrollTop = 0;
		const confirm = byId('modal-confirm');
		const cancel = byId('modal-cancel');
		confirm.classList.toggle('btn-danger', requireTrust);
		confirm.classList.toggle('btn-primary', !requireTrust);
		clearTimeout(modalArmTimer);
		confirm.disabled = requireTrust;
		if (requireTrust) {
			// Keep both deliberate actions in one dialog. A fast second click
			// cannot install the source, even if the box has been checked.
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
			if (event.key !== 'Tab') return;
			// Tab and Shift+Tab cycle through the card's controls only; a focus
			// that strayed outside the card (a click on the backdrop) comes back.
			event.preventDefault();
			const controls = modalControls(modalCard);
			if (!controls.length) return;
			const index = controls.indexOf(document.activeElement);
			const step = event.shiftKey ? -1 : 1;
			const next = index < 0
				? controls[event.shiftKey ? controls.length - 1 : 0]
				: controls[(index + step + controls.length) % controls.length];
			next.focus();
		};
		const close = () => {
			modal.classList.add('hidden');
			clearTimeout(modalArmTimer);
			confirm.disabled = false;
			confirm.classList.remove('btn-danger');
			confirm.classList.add('btn-primary');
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
			detach: () => document.removeEventListener('keydown', onKey),
		};
		if (appContainer) appContainer.setAttribute('inert', '');
		(showCancel ? cancel : confirm).focus();
	}

	function setCodeError(message, traceback) {
		setText('code-error-traceback', traceback || message || 'No traceback was provided.');
		byId('code-error').classList.remove('hidden');
	}

	function setOperationStatus(message, visible = true) {
		setText('operation-status', message || '');
		setVisible(byId('operation-status'), visible && Boolean(message));
	}

	function setProgressMessage(element, message, result = '') {
		const progressContainer = element.closest('.operation-progress, .sprite-progress');
		if (progressContainer) progressContainer.dataset.result = result;
		// Python sends some progress text with trailing dots; none are shown.
		message = String(message || '').replace(/\s*(?:\.{3}|\u2026)$/, '');
		element.replaceChildren();
		element.classList.remove(
			'progress-message-complete',
			'progress-message-failure',
			'progress-message-rate-limit',
			'progress-message-sprite-success',
			'progress-message-sprite-warning',
		);
		if (result === 'rate-limit') {
			element.classList.add('progress-message-rate-limit');
			element.textContent = message;
			return;
		}
		if (result === 'failure') {
			element.classList.add('progress-message-failure');
			element.textContent = message;
			return;
		}
		if (result === 'complete') {
			element.classList.add('progress-message-complete');
			const match = message.match(/^(Update complete\.)(.*)$/);
			if (match) {
				const heading = document.createElement('strong');
				heading.textContent = match[1];
				element.append(heading, document.createTextNode(match[2]));
				return;
			}
		}
		if (result === 'sprite-success') {
			element.classList.add('progress-message-sprite-success');
		} else if (result === 'sprite-warning') {
			element.classList.add('progress-message-sprite-warning');
		}
		element.textContent = message || '';
	}

	function activeProgressContainer() {
		if (!activeProgressKey) return null;
		const container = byId(`${activeProgressKey}-progress`);
		if (!container) throw new Error(`Missing progress container: ${activeProgressKey}`);
		return container;
	}

	function setActiveProgressMessage(message, result = '') {
		const container = activeProgressContainer();
		if (container) {
			setProgressMessage(
				container.querySelector('.progress-label span'),
				message,
				result,
			);
		}
	}

	function setOperationProgress(value, visible = true, indeterminate = false) {
		const container = activeProgressContainer();
		if (!container) return;
		const progress = container.querySelector('progress');
		if (indeterminate) {
			progress.removeAttribute('value');
			container.querySelector('output').textContent = '';
		} else {
			const percent = Math.max(0, Math.min(100, Number(value) || 0));
			progress.value = percent;
			container.querySelector('output').textContent = `${percent}%`;
		}
		setVisible(container, visible);
	}

	function setSpriteProgress(value, message = null, result = '') {
		const container = byId('sprites-progress');
		const progress = container.querySelector('progress');
		const percent = Math.max(0, Math.min(100, Number(value) || 0));
		progress.value = percent;
		container.querySelector('output').textContent = `${percent}%`;
		if (message !== null) {
			setProgressMessage(byId('sprites-status'), message, result);
		}
	}

	// The outcome of a sprite check: one status line and, when the update
	// changes anything, the New / Changed / Removed counts under it. The
	// progress block is for work in flight only, so it steps aside. An empty
	// message clears the outcome (a new check or an install has started).
	function setSpriteResult(message, tone = '', counts = null) {
		const statusLine = byId('sprites-result-status');
		statusLine.classList.remove(...STATUS_TONES);
		if (tone) statusLine.classList.add(tone);
		statusLine.textContent = message || '';
		if (tone === 'rate-limit') offerToken(statusLine);
		const countList = byId('sprites-counts');
		let total = 0;
		countList.querySelectorAll('.sprite-count').forEach((item) => {
			const value = counts ? Number(counts[item.dataset.count]) || 0 : 0;
			total += value;
			item.querySelector('.sprite-count-value').textContent = String(value);
			item.classList.toggle('is-zero', value === 0);
		});
		setVisible(countList, total > 0);
		setVisible(byId('sprites-result'), Boolean(message));
		if (message) setVisible(byId('sprites-progress'), false);
	}

	function beginSpriteCheck() {
		setSpriteResult('');
		setSpriteProgress(0, 'Checking for sprite updates');
		setVisible(byId('sprites-progress'), true);
	}

	function setDeveloperStatus(message) {
		setText('developer-status', message || '');
		setVisible(byId('developer-status'), Boolean(message));
	}

	function tokenFeedback(message, tone = 'warning') {
		const line = byId('github-token-feedback');
		line.textContent = message || '';
		line.classList.remove(...STATUS_TONES);
		if (message) line.classList.add(tone);
		setVisible(line, Boolean(message));
	}

	function offerToken(line) {
		const link = document.createElement('button');
		link.type = 'button';
		link.className = 'source-link token-link';
		link.textContent = accessPanel.dataset.state === 'anonymous' ? 'Add GitHub token' : 'View GitHub limit';
		link.addEventListener('click', () => {
			if (!byId('panel-developer').classList.contains('active')) switchTab('developer');
			accessPanel.open = true;
			tokenInput.focus();
			accessPanel.scrollIntoView({ block: 'center' });
		});
		line.appendChild(link);
	}

	window.onGitHubAccess = ({ state, remaining, limit, reset }) => {
		const labels = {
			anonymous: 'Anonymous', saved: 'Saved', session: 'Session only',
			rejected: 'Token expired or invalid', unavailable: 'Token unavailable',
		};
		const previous = accessPanel.dataset.state;
		accessPanel.dataset.state = state;
		setText('github-token-state', labels[state]);
		const resetTime = new Date(reset * 1000);
		const quota = limit && resetTime > new Date()
			? `${requestCount(remaining)} of ${requestCount(limit)} requests left · Resets at ${resetClock.format(resetTime)}`
			: '';
		setText('github-quota', quota);
		byId('github-quota').classList.toggle('empty-quota', remaining === 0);
		const configured = state !== 'anonymous';
		setVisible(byId('github-token-remove'), configured);
		tokenInput.placeholder = configured
			? 'Paste a replacement token'
			: 'Paste a personal access token';
		setText('github-token-save', configured ? 'Replace & refresh' : 'Save & refresh');
		if (previous !== state) {
			tokenFeedback(accessWarnings[state]);
			if (accessWarnings[state]) accessPanel.open = true;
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
		if (error) {
			accessPanel.open = true;
			tokenFeedback(messages[error], 'error');
			tokenInput.focus();
			return;
		}
		const state = accessPanel.dataset.state;
		tokenFeedback(accessWarnings[state]);
		if (state !== 'session') {
			accessPanel.open = false;
			if (accessPanel.contains(document.activeElement)) accessPanel.querySelector('summary').focus();
		}
		showToast(state === 'anonymous' ? 'Token removed' :
			state === 'session' ? 'Token active for this session' : 'GitHub token saved');
		developerData = null;
		developerLoading = true;
		if (prLookupFailure) {
			prLookupFailure = null;
			byId('pr-search').value = '';
		}
		byId('source-target').querySelector('.custom-select-trigger').disabled = true;
		setDropdownLabel('source-target', 'Refreshing sources…');
		setVisible(byId('source-rate-limit-status'), false);
		if (byId('sprites-result-status').classList.contains('rate-limit')) setSpriteResult('');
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
		bridge.setGitHubToken(tokenInput.value);
		clearTokenInput();
		tokenFeedback('Verifying token with GitHub', 'checking');
	});
	byId('github-token-remove').addEventListener('click', () => {
		if (!bridge) return;
		showModal('Remove GitHub token?', 'Updates will use anonymous requests. The token will still exist on GitHub.', 'Remove', () => {
			clearTokenInput();
			bridge.setGitHubToken('');
		});
	});

	// One format for every installed-source date, in the viewer's local time:
	// "17 Nov 2026, 10:58". Returns '' for a missing or unparseable value.
	function formatSourceDate(value) {
		if (value === null || value === undefined || value === '') return '';
		const date = new Date(value);
		return Number.isNaN(date.getTime()) ? '' : SOURCE_DATE_FORMAT.format(date);
	}

	// A missing value shows a plain muted placeholder instead.
	function setSourceDetail(id, value, placeholder) {
		const element = byId(id);
		element.textContent = value || placeholder;
		element.classList.toggle('source-detail-placeholder', !value);
	}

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

	// The keyboard highlight (is-active) is remembered by value, so it
	// survives the list re-rendering on a search, a page change or a reload.
	function highlightOption(dropdown, option, scroll = true) {
		dropdownOptions(dropdown).forEach((item) => {
			item.classList.toggle('is-active', item === option);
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

	function wireDropdown(dropdown, onOpen = null) {
		const trigger = dropdown.querySelector('.custom-select-trigger');
		const menu = dropdown.querySelector('.custom-select-menu');
		const search = menu.querySelector('input[type="search"]');
		const openDropdown = () => {
			closeDropdowns(dropdown);
			dropdown.classList.add('open');
			menu.classList.remove('hidden');
			trigger.setAttribute('aria-expanded', 'true');
			const options = menu.querySelector('.custom-select-options');
			if (options) options.scrollTop = 0;
			syncDropdownScrollSpace();
			if (onOpen) onOpen();
			const choices = dropdownOptions(dropdown);
			highlightOption(
				dropdown,
				choices.find((option) => option.getAttribute('aria-selected') === 'true') ||
					choices[0] || null,
			);
			if (search && !search.classList.contains('hidden')) search.focus();
		};
		trigger.addEventListener('click', (event) => {
			event.stopPropagation();
			if (dropdown.classList.contains('open')) {
				closeDropdown(dropdown);
				return;
			}
			openDropdown();
		});
		// Closed: ArrowDown, Enter or Space on the trigger opens the menu.
		// Open: ArrowUp/ArrowDown move the highlight, Home/End jump to the ends,
		// Enter picks the highlighted option and Escape closes; both return
		// focus to the trigger. Typing (Space included) still goes to the search
		// box, and options and page buttons keep their own Enter.
		dropdown.addEventListener('keydown', (event) => {
			if (event.altKey || event.ctrlKey || event.metaKey) return;
			const onTrigger = event.target === trigger;
			if (!dropdown.classList.contains('open')) {
				if (onTrigger && ['ArrowDown', 'Enter', ' '].includes(event.key)) {
					event.preventDefault();
					openDropdown();
				}
				return;
			}
			const options = dropdownOptions(dropdown);
			const current = options.findIndex((option) => option.classList.contains('is-active'));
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
			if (!next) return;
			highlightOption(dropdown, next);
			// An option reached with Tab keeps the focus moving with the highlight.
			if (options.includes(event.target)) next.focus();
		});
		menu.addEventListener('focusin', (event) => {
			const option = event.target.closest('.custom-select-option');
			if (option) highlightOption(dropdown, option, false);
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
			const pageButton = event.target.closest('.dropdown-page-controls button');
			if (pageButton && pageButton.disabled && search) search.focus();
		});
		menu.addEventListener('wheel', (event) => {
			event.stopPropagation();
			const options = menu.querySelector('.custom-select-options');
			if (!options || !options.contains(event.target)) {
				event.preventDefault();
				return;
			}
			const maxScroll = options.scrollHeight - options.clientHeight;
			const atStart = options.scrollTop <= 0;
			const atEnd = options.scrollTop >= maxScroll - 1;
			if (maxScroll <= 0 || (event.deltaY < 0 && atStart) ||
				(event.deltaY > 0 && atEnd)) {
				event.preventDefault();
			}
		}, { passive: false });
	}

	function setDropdownLabel(dropdownId, label) {
		byId(dropdownId).querySelector('.custom-select-value').textContent =
			label || 'Select an option';
	}

	function renderOptions(dropdownId, entries, selectedValue, emptyMessage, onSelect) {
		const dropdown = byId(dropdownId);
		const options = dropdown.querySelector('.custom-select-options');
		options.replaceChildren();
		if (!entries.length) {
			const empty = document.createElement('div');
			empty.className = 'custom-select-empty';
			empty.textContent = emptyMessage;
			options.appendChild(empty);
			return;
		}
		entries.forEach((entry) => {
			const option = document.createElement('button');
			option.type = 'button';
			option.className = 'custom-select-option';
			option.setAttribute('role', 'option');
			option.setAttribute('aria-selected', String(entry.value === selectedValue));
			option.dataset.value = entry.value;
			option.textContent = entry.label;
			option.addEventListener('click', () => {
				// The list is not re-rendered on a pick; mark the new choice now
				// so the menu reopens on it.
				options.querySelectorAll('.custom-select-option').forEach((item) => {
					item.setAttribute('aria-selected', String(item === option));
				});
				onSelect(entry);
				// A pick hands focus back to the dropdown it was made in.
				dropdown.querySelector('.custom-select-trigger').focus();
			});
			options.appendChild(option);
		});
		restoreHighlight(dropdown);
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
		byId('channel-switch').disabled = busy || !updateData || channelSaving;
		byId('branch-update-btn').disabled = busy || !branchCanUpdate;
		byId('git-pull-btn').disabled = busy || !gitPullAllowed;
		byId('latest-release-btn').disabled = busy || !latestRelease || isInstalledRelease(latestRelease);
		byId('release-install-btn').disabled = busy || !selectedRelease;
		byId('developer-install-btn').disabled = busy || !developerData || !selectedTarget;
		byId('sprites-check-btn').disabled = busy || spriteCheckUpToDate;
		byId('sprites-install-btn').disabled = busy || !spriteUpdateAvailable;
	}

	function renderCommits(commits, entries) {
		commits.replaceChildren();
		entries.forEach((commit) => {
			const item = document.createElement('li');
			const sha = String(commit.sha || '');
			if (/^[\da-f]{7,40}$/i.test(sha)) {
				const link = document.createElement('a');
				link.href = '#';
				link.className = 'commit-link';
				link.textContent = sha;
				link.addEventListener('click', (event) => {
					event.preventDefault();
					openGitHubTarget(
						`https://github.com/h0tp-ftw/ankimon/commit/${encodeURIComponent(sha)}`,
						'Could not open the commit in your browser.',
					);
				});
				item.append(link, document.createTextNode(commit.message || ''));
			} else {
				const code = document.createElement('code');
				code.textContent = sha;
				item.append(code, document.createTextNode(commit.message || ''));
			}
			commits.appendChild(item);
		});
	}

	function isMainInstalled(data) {
		if (data.git_clone) return data.git_info?.branch === 'main';
		return data.state?.source_type === 'branch' && (data.state.source_name || 'main') === 'main';
	}

	function renderBranch(data) {
		const state = data.state || {};
		const gitInfo = data.git_info || {};
		const active = data.active_branch || 'main';
		const localSha = typeof data.local_sha === 'string' ? data.local_sha : '';
		const hasBranchViews = Boolean(data.show_branch_views);
		const inPreRelease = selectedBranchView === 'main';
		const viewData = inPreRelease
			? {
				localSha: data.main_commit_sha || '',
				remoteSha: data.main_remote_sha || '',
				error: data.main_error,
				commits: data.main_commits || [],
				targetName: 'main',
			}
			: {
				localSha,
				remoteSha: data.remote_sha || '',
				error: data.branch_error,
				commits: data.current_commits || [],
				targetName: data.query_branch || active,
			};
		const remoteSha = viewData.remoteSha;
		const compareSha = viewData.localSha;
		const relation = data.relation || state.git_relation || null;
		const developerSubtabs = byId('developer-subtabs');
		setVisible(developerSubtabs, hasBranchViews);
		setVisible(byId('installed-source'), Boolean(state.source_type || data.git_clone));
		const activeBranchTitle = byId('active-branch-title');
		activeBranchTitle.replaceChildren('Installed source: ');
		if (data.source_type && data.source_name && active !== 'detached') {
			// The developer details identify the actual GitHub ref, including main.
			activeBranchTitle.append(sourceLink(
				sourceLinkTarget('installed'),
				sourceLinkLabel(data.source_type, data.source_name),
			));
		} else {
			activeBranchTitle.append(active);
		}
		const mainCommitSha = data.main_commit_sha || (data.source_type === 'branch' &&
			data.source_name === 'main' ? localSha : '');
		setText('branch-updates-title', inPreRelease ? 'Recent changes on main' : 'Changes to your installed source');
		setSourceDetail('installed-commit', localSha.slice(0, 7), 'Unknown');
		setSourceDetail(
			'commit-date',
			typeof data.commit_date === 'string' ? formatSourceDate(data.commit_date) : '',
			'Unknown',
		);
		setVisible(byId('pre-release-source-row'), hasBranchViews);
		setSourceDetail(
			'pre-release-commit',
			hasBranchViews ? mainCommitSha.slice(0, 7) : '',
			'Unknown',
		);
		setSourceDetail(
			'pre-release-commit-date',
			hasBranchViews && typeof data.main_commit_date === 'string'
				? formatSourceDate(data.main_commit_date)
				: '',
			'Unknown',
		);
		setSourceDetail(
			'last-update-installed',
			Number(data.installed_at) > 0
				? formatSourceDate(Number(data.installed_at) * 1000)
				: '',
			'Never',
		);

		// A saved main SHA on a release or PR is a comparison point. Even when
		// that SHA matches the remote, switching to main is still a real action.
		const switchingToMain = inPreRelease && !isMainInstalled(data);
		const hasChanges = switchingToMain || compareSha !== remoteSha;
		let blocked = '';
		if (data.git_clone && active === 'detached') {
			blocked = 'This checkout is detached. Choose a branch before updating.';
		} else if (data.git_clone && gitInfo.dirty) {
			blocked = 'Commit or stash your local changes before updating.';
		} else if (data.git_clone && !switchingToMain && hasChanges) {
			if (relation === 'behind') blocked = `Your branch is ahead of ${active} on GitHub.`;
			if (relation === 'diverged') blocked = `Your branch has diverged from ${active} on GitHub.`;
		}

		const status = byId('branch-status');
		status.classList.remove(...STATUS_TONES);
		const historyError = inPreRelease && data.main_commits_error;
		const highRisk = inPreRelease ||
			isHighRiskTarget({ type: data.source_type, name: data.source_name });
		if (viewData.error === 'rate_limited' || historyError === 'rate_limited') {
			status.textContent = RATE_LIMIT_MESSAGE;
			status.classList.add('rate-limit');
			offerToken(status);
		} else if (!remoteSha) {
			if (viewData.error === 'not_found') {
				const label = inPreRelease ? 'the main branch' :
					sourceLinkLabel(data.source_type, viewData.targetName);
				status.textContent = `Could not find ${label} on GitHub.`;
				status.classList.add('warning');
			} else if (viewData.error === 'api_error') {
				status.textContent = 'GitHub could not verify this source. Please try again later.';
				status.classList.add('warning');
			} else {
				status.textContent = viewData.error === 'connection'
					? 'Could not reach GitHub. Check your connection and try again.'
					: 'Could not check connection.';
				status.classList.add('error');
			}
		} else if (blocked) {
			status.textContent = blocked;
			status.classList.add('warning');
		} else if (historyError) {
			status.textContent = 'GitHub could not load recent changes. Please try again later.';
			status.classList.add('warning');
		} else if (!hasChanges) {
			status.textContent = 'Up to date';
			status.classList.add('success');
		} else if (highRisk) {
			status.textContent = HIGH_RISK_UPDATE_MESSAGE;
			status.classList.add('high-risk');
		} else {
			status.textContent = `Update available (${remoteSha.slice(0, 7)})`;
			status.classList.add('warning');
		}

		branchCanUpdate = Boolean(remoteSha && !blocked && hasChanges);
		const branchButton = byId('branch-update-btn');
		branchButton.textContent = switchingToMain ? 'Switch to pre-release'
			: inPreRelease ? 'Update now' : 'Update installed source';
		setVisible(branchButton, branchCanUpdate);
		const commits = byId('recent-commits');
		renderCommits(commits, viewData.commits);
		setVisible(commits, viewData.commits.length > 0);
		setVisible(byId('git-notice'), data.git_clone);
		setText('git-info', [active, gitInfo.sha].filter(Boolean).join(' · '));
		gitPullAllowed = Boolean(
			data.git_clone &&
			gitInfo.branch &&
			gitInfo.branch !== 'HEAD' &&
			!gitInfo.dirty &&
			data.remote_sha &&
			!['behind', 'diverged'].includes(relation),
		);
	}

	function switchDeveloperView(view) {
		selectedDeveloperView = view === 'current' && updateData?.show_branch_views ? 'current' : 'source';
		byId('developer-subtabs').querySelectorAll('.branch-subtab').forEach((button) => {
			markSubtab(button, button.dataset.developerView === selectedDeveloperView);
		});
		document.querySelectorAll('#panel-developer .subtab-panel').forEach((panel) => {
			panel.classList.toggle('active', panel.id === `developer-view-${selectedDeveloperView}`);
		});
		if (selectedDeveloperView === 'current') {
			selectedBranchView = 'current';
			byId('developer-view-current').prepend(byId('branch-update-view'));
			renderBranch(updateData);
		}
		updateButtonStates();
	}

	function switchReleaseView(view) {
		if (selectedReleaseView !== view) {
			selectedRelease = '';
			releasePage = 0;
			byId('release-select').querySelector('.custom-select-search').value = '';
		}
		selectedReleaseView = view;
		byId('release-subtabs').querySelectorAll('.branch-subtab').forEach((button) => {
			markSubtab(button, button.dataset.releaseView === selectedReleaseView);
		});
		const preRelease = view === 'pre-release';
		byId('release-view-releases').classList.toggle('active', !preRelease);
		byId('release-view-pre-release').classList.toggle('active', preRelease);
		if (preRelease) {
			byId('release-view-pre-release').prepend(byId('branch-update-view'));
			selectedBranchView = 'main';
			if (updateData) renderBranch(updateData);
		} else if (updateData) {
			renderReleases();
		}
		if (updateData) renderChannel();
		updateButtonStates();
	}

	// Browsing versions never opts the user into a different update feed.
	function renderChannel() {
		setVisible(byId('channel-settings'), !updateData.git_clone);
		const { channel, state } = updateData;
		const target = viewingChannel();
		const branch = state?.source_type === 'branch' && state.source_name;
		const following = channel === 'main'
			? branch && branch !== 'main' ? `the ${branch} branch` : 'pre-release changes'
			: `${CHANNEL_LABELS[channel]} releases`;
		setText('channel-label', channel === 'main' && !branch && state?.source_type
			? 'Pre-release notifications resume when you install the main branch.'
			: `Ankimon checks for ${following}.`);
		const button = byId('channel-switch');
		// The startup poll follows an installed branch only.
		setVisible(button, channel !== target && (target !== 'main' || branch === 'main'));
		button.textContent = `Switch to ${CHANNEL_LABELS[target]}`;
	}

	function showDeveloperWarningIfNeeded(force = false) {
		if (!bridge || (!force && developerWarningShown)) return;
		bridge.getDeveloperWarningHidden((hidden) => {
			if (modalSession) return;
			if (!force && (hidden || developerWarningShown || !byId('panel-developer').classList.contains('active'))) return;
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

	function renderReleases() {
		const list = channelReleases();
		const channel = CHANNEL_LABELS[viewingChannel()];
		const error = updateData.releases_error;
		latestRelease = list.find((release) => release.latest) || null;
		const latestLabel = byId('latest-release-label');
		latestLabel.classList.remove(...STATUS_TONES);
		setText('latest-release-title', latestRelease
			? `${channel} ${latestRelease.name}` : `${channel} releases`);
		setVisible(byId('release-meta'), Boolean(latestRelease));
		if (error === 'rate_limited') {
			latestLabel.textContent = RATE_LIMIT_MESSAGE;
			latestLabel.classList.add('rate-limit');
			offerToken(latestLabel);
		} else if (!latestRelease) {
			latestLabel.textContent = error
				? 'Could not check for updates.'
				: `No ${channel.toLowerCase()} releases are available.`;
			latestLabel.classList.add('warning');
		} else {
			const date = new Date(latestRelease.published_at || '');
			setText('release-date', Number.isNaN(date.getTime()) ? '' :
				date.toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }));
			if (isInstalledRelease(latestRelease)) {
				latestLabel.textContent = 'You’re up to date';
				latestLabel.classList.add('success');
			} else if (latestRelease.older) {
				latestLabel.textContent = `Older than your installed version (${updateData.version})`;
				latestLabel.classList.add('warning');
			} else {
				latestLabel.textContent = latestRelease.name === updateData.version
					? 'Switch back to the published release' : 'Available to install';
			}
		}
		const latestButton = byId('latest-release-btn');
		const canInstall = latestRelease && !isInstalledRelease(latestRelease);
		if (canInstall) latestButton.textContent = `Install ${latestRelease.name}`;
		setVisible(latestButton, Boolean(canInstall));

		if (!list.some((release) => release.name === selectedRelease)) selectedRelease = '';
		setVisible(byId('specific-release'), list.length > 1 || isInstalledRelease(latestRelease));
		renderReleaseOptions();
	}

	function renderReleaseOptions() {
		const list = channelReleases();
		const query = byId('release-select').querySelector('.custom-select-search')
			.value.trim().toLocaleLowerCase();
		const normalizedQuery = normalizeTagSearch(query);
		const entries = list
			.filter((release) => normalizeTagSearch(release.name).includes(normalizedQuery))
			.map((release) => ({ value: release.name, label: release.name }));
		const selected = list.find((release) => release.name === selectedRelease);
		const releaseError = updateData && updateData.releases_error;
		const noReleasesLabel = releaseError === 'rate_limited'
			? '-'
			: releaseError ? 'Could not load releases' : 'No releases found';
		setDropdownLabel(
			'release-select',
			selected ? selected.name : list.length ? 'Choose a version' : noReleasesLabel,
		);
		const pagination = byId('release-pagination');
		const pageCount = Math.max(1, Math.ceil(entries.length / DROPDOWN_PAGE_SIZE));
		releasePage = Math.min(releasePage, pageCount - 1);
		const visibleEntries = entries.slice(
			releasePage * DROPDOWN_PAGE_SIZE,
			(releasePage + 1) * DROPDOWN_PAGE_SIZE,
		);
		pagination.classList.toggle('hidden', list.length <= DROPDOWN_PAGE_SIZE);
		const first = releasePage * DROPDOWN_PAGE_SIZE + 1;
		const last = releasePage * DROPDOWN_PAGE_SIZE + visibleEntries.length;
		setText(
			'release-page-summary',
			visibleEntries.length ? `Showing release ${first} to ${last}` : 'No matching releases',
		);
		byId('release-page-prev').disabled = releasePage === 0;
		byId('release-page-next').disabled = releasePage >= pageCount - 1;
		renderOptions(
			'release-select',
			visibleEntries,
			selectedRelease,
			list.length ? 'No matching releases' : noReleasesLabel,
			(entry) => {
				selectedRelease = entry.value;
				setDropdownLabel('release-select', entry.label);
				closeDropdown(byId('release-select'));
				updateButtonStates();
			},
		);
		syncDropdownScrollSpace();
	}

	function renderVersion(data) {
		const state = data.state || {};
		let version = '';
		if (state.source_type === 'branch' && state.source_name === 'main') {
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
		installed.replaceChildren(document.createTextNode(`Installed: ${data.version}`));
		if (version) {
			const source = document.createElement('span');
			source.className = 'installed-source-detail';
			source.textContent = version;
			installed.appendChild(source);
		}
	}

	function renderSourceTypes() {
		const types = [
			{ value: 'pr', label: 'Pull request' },
			{ value: 'branch', label: 'Side branch' },
			{ value: 'tag', label: 'Tag' },
		];
		const selected = types.find((entry) => entry.value === selectedSourceType) || types[0];
		setDropdownLabel('source-type-select', selected.label);
		renderOptions(
			'source-type-select',
			types,
			selectedSourceType,
			'No source types found',
			(entry) => {
				selectedSourceType = entry.value;
				selectedTarget = '';
				sourcePage = 0;
				clearTimeout(prLookupTimer);
				prLookupFailure = null;
				byId('pr-search').value = '';
				setDropdownLabel('source-type-select', entry.label);
				closeDropdown(byId('source-type-select'));
				renderDeveloperTargets(true);
			},
		);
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
			renderDeveloperTargets(false);
			if (bridge) bridge.lookupPullRequest(number);
		}, PR_LOOKUP_DELAY_MS);
	}

	// The status line the search's lookup puts above the options, or null.
	function pullRequestLookupNotice() {
		const number = selectedSourceType === 'pr' ? searchedPullRequestNumber() : '';
		if (!number || isListedPullRequest(number)) return null;
		const outcome = prLookupOutcomes.get(number);
		if (outcome === 'merged') return { text: `#${number} was merged`, tone: 'neutral' };
		if (outcome === 'closed') return { text: `#${number} is closed`, tone: 'neutral' };
		if (outcome === 'not_found') return { text: `No pull request #${number}`, tone: 'neutral' };
		if (prLookupFailure && prLookupFailure.number === number) {
			if (prLookupFailure.status === 'rate_limited') {
				return { text: RATE_LIMIT_MESSAGE, tone: 'rate-limit' };
			}
			if (prLookupFailure.status === 'connection') {
				return {
					text: 'Could not reach GitHub. Check your connection and try again.',
					tone: 'error',
				};
			}
			return {
				text: `GitHub could not look up #${number}. Please try again later.`,
				tone: 'warning',
			};
		}
		if (prLookupsInFlight.has(number)) {
			return { text: `Looking up #${number}`, tone: 'checking' };
		}
		return null;
	}

	// A status line at the top of a dropdown's list, in place of its "no
	// matches" line. It is not an option, so the keyboard skips it.
	function showOptionsNotice(dropdown, notice) {
		const options = dropdown.querySelector('.custom-select-options');
		const empty = options.querySelector('.custom-select-empty');
		if (empty) empty.remove();
		const line = document.createElement('div');
		line.className = `custom-select-notice status-text ${notice.tone}`;
		line.textContent = notice.text;
		options.prepend(line);
	}

	function renderDeveloperTargets(resetSelection = false) {
		if (!developerData) return;
		const type = selectedSourceType;
		const fields = byId('target-fields');
		const search = byId('pr-search');
		const label = byId('target-label');
		const pagination = byId('pr-pagination');
		const targetMenu = byId('source-target').querySelector('.custom-select-menu');
		const options = {
			pr: { label: 'Pull request', entries: pullRequestEntries() },
			branch: {
				label: 'Side branch',
				entries: (developerData.branches || []).filter((entry) => entry.name !== 'main'),
			},
			tag: { label: 'Tag', entries: developerData.tags || [] },
		};
		targetMenu.classList.remove('paged-menu');
		fields.classList.remove('hidden');
		label.textContent = options[type].label;
		search.placeholder = type === 'pr'
			? 'Search pull requests by number or title'
			: `Search ${type === 'branch' ? 'side branches' : 'tags'}`;
		search.setAttribute('aria-label', type === 'pr'
			? 'Search pull requests'
			: `Search ${type === 'branch' ? 'side branches' : 'tags'}`);
		const query = search.value.trim().toLocaleLowerCase();
		const numberQuery = query.startsWith('#') ? query.slice(1) : query;
		const entries = options[type].entries.filter((entry) => {
			if (!query) return true;
			if (type === 'pr') {
				return String(entry.number).toLocaleLowerCase().includes(numberQuery) ||
					String(entry.title || '').toLocaleLowerCase().includes(query);
			}
			if (type === 'tag') {
				return normalizeTagSearch(entry.name).includes(normalizeTagSearch(query));
			}
			return String(entry.name).toLocaleLowerCase().includes(query);
		});
		const pageCount = Math.max(1, Math.ceil(entries.length / DROPDOWN_PAGE_SIZE));
		sourcePage = Math.min(sourcePage, pageCount - 1);
		const visibleEntries = type === 'pr' || type === 'tag'
			? entries.slice(sourcePage * DROPDOWN_PAGE_SIZE, (sourcePage + 1) * DROPDOWN_PAGE_SIZE)
			: entries;
		const showPagination = type === 'pr' ||
			(type === 'tag' && options[type].entries.length > DROPDOWN_PAGE_SIZE);
		pagination.classList.toggle('hidden', !showPagination);
		pagination.setAttribute(
			'aria-label',
			type === 'tag' ? 'Tag pages' : 'Pull request pages',
		);
		targetMenu.classList.toggle('paged-menu', showPagination);
		// The footer is the two page arrows only; their disabled states are
		// the page indicator.
		if (showPagination) {
			byId('pr-page-prev').setAttribute(
				'aria-label',
				type === 'tag' ? 'Previous tag page' : 'Previous pull request page',
			);
			byId('pr-page-next').setAttribute(
				'aria-label',
				type === 'tag' ? 'Next tag page' : 'Next pull request page',
			);
			byId('pr-page-prev').disabled = sourcePage === 0;
			byId('pr-page-next').disabled = sourcePage >= pageCount - 1;
		}
		const valueFor = (entry) => type === 'pr' ? String(entry.number) : entry.name;
		const labelFor = (entry) => type === 'pr'
			? `#${entry.number} — ${entry.title}`
			: entry.name;
		// A pull request found by number is listed first but never becomes
		// the default pick; the first loaded one stays that.
		const defaultEntry = (type === 'pr' && (developerData.prs || [])[0]) ||
			options[type].entries[0];
		if (resetSelection || !options[type].entries.some((entry) => valueFor(entry) === selectedTarget)) {
			selectedTarget = defaultEntry ? valueFor(defaultEntry) : '';
		}
		const selectedEntry = options[type].entries.find((entry) => valueFor(entry) === selectedTarget);
		const error = developerData.errors && developerData.errors[type];
		const emptyLabels = {
			pr: 'No PRs found',
			branch: 'No branches found',
			tag: 'No tags found',
		};
		const unavailableLabels = {
			pr: 'Could not load PRs',
			branch: 'Could not load branches',
			tag: 'Could not load tags',
		};
		const noSources = options[type].entries.length === 0;
		const rateLimited = noSources && error === 'rate_limited';
		const emptyLabel = rateLimited
			? '-'
			: error ? unavailableLabels[type] : emptyLabels[type];
		const targetDropdown = byId('source-target');
		const targetTrigger = targetDropdown.querySelector('.custom-select-trigger');
		targetTrigger.disabled = noSources;
		if (noSources) closeDropdown(targetDropdown);
		setText('source-rate-limit-status', rateLimited ? RATE_LIMIT_MESSAGE : '');
		setVisible(byId('source-rate-limit-status'), rateLimited);
		setDropdownLabel(
			'source-target',
			selectedEntry ? labelFor(selectedEntry) : noSources ? emptyLabel : '',
		);
		renderOptions(
			'source-target',
			visibleEntries.map((entry) => ({ value: valueFor(entry), label: labelFor(entry) })),
			selectedTarget,
			noSources
				? emptyLabel
				: type === 'pr' ? 'No matching open pull requests' :
					(type === 'branch' ? 'No matching side branches' : 'No matching tags'),
			(entry) => {
				selectedTarget = entry.value;
				setDropdownLabel('source-target', entry.label);
				closeDropdown(byId('source-target'));
				updateButtonStates();
			},
		);
		// A search for a pull request number the list lacks: "Looking up",
		// then why it cannot be listed. An open one is listed as an option.
		let lookupNotice = type === 'pr' ? pullRequestLookupNotice() : null;
		// "No pull request #10" would contradict loaded matches such as #1055.
		if (lookupNotice && lookupNotice.tone === 'neutral' &&
			!targetDropdown.querySelector('.custom-select-empty')) lookupNotice = null;
		if (lookupNotice) showOptionsNotice(targetDropdown, lookupNotice);
		// Screen readers hear the same line, or the option a lookup found;
		// the list itself is rebuilt on every keystroke and is not a live region.
		const searchedNumber = type === 'pr' ? searchedPullRequestNumber() : '';
		const foundEntry = searchedNumber ? lookedUpPrs.get(searchedNumber) : null;
		const lookupMessage = lookupNotice
			? lookupNotice.text
			: foundEntry ? labelFor(foundEntry) : '';
		const lookupStatus = byId('pr-lookup-status');
		if (lookupStatus.textContent !== lookupMessage) lookupStatus.textContent = lookupMessage;
		if (type === 'pr' || type === 'tag') {
			byId('source-target').querySelector('.custom-select-options').scrollTop = 0;
		}
		updateButtonStates();
		syncDropdownScrollSpace();
	}

	function switchTab(tab) {
		closeDropdowns();
		document.querySelector('.content-scroll').scrollTop = 0;
		if (tab !== 'developer') clearTokenInput();
		document.querySelectorAll('.update-tab-link').forEach((button) => {
			markSidebarTab(button, button.dataset.tab === tab);
		});
		document.querySelectorAll('.tab-panel').forEach((panel) => {
			panel.classList.toggle('active', panel.id === `panel-${tab}`);
		});
		byId('github-link').classList.toggle('hidden', tab === 'sprites');
		if (tab === 'developer' && !developerData && !developerLoading && bridge) {
			developerLoading = true;
			developerLoadFailed = false;
			setDeveloperStatus('Loading developer options');
			bridge.loadDeveloperData();
		}
		if (tab === 'developer') {
			switchDeveloperView(selectedDeveloperView);
			showDeveloperWarningIfNeeded();
		} else if (tab === 'releases') {
			switchReleaseView(selectedReleaseView || 'stable');
		}
	}

	function startInstall(sourceType, sourceName, progressKey) {
		activeProgressKey = progressKey;
		setActiveProgressMessage('Preparing update');
		setOperationProgress(0, true, true);
		setOperationStatus('', false);
		bridge.installUpdate(sourceType, sourceName, (result) => {
			if (result && result.success === false) {
				setOperationProgress(0, true);
				setActiveProgressMessage(
					result.message || 'Update could not be started.',
					'failure',
				);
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
		const link = document.createElement('a');
		link.href = '#';
		link.className = 'source-link';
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
		link.className = 'source-link';
		link.textContent = 'Back up your save';
		link.addEventListener('click', () => {
			byId('modal-cancel').click();
			navBridge.openBackupManager();
		});
		advice.append(link, ' before installing.');
		return advice;
	}

	function install(sourceType, sourceName, progressKey, prTitle = '') {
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
		const content = document.createDocumentFragment();
		const details = document.createElement('p');
		const linkText = type === 'pr' ? prTitle || 'View pull request'
			: type === 'release' ? 'Release notes' : 'View on GitHub';
		details.append(sourceLink(target, linkText + ' ↗'));
		content.append(details);

		const replacing = installedExternalSource();
		if (replacing && (replacing.sourceType !== type || replacing.sourceName !== name)) {
			const previous = document.createElement('p');
			const previousName = replacing.sourceType === 'branch'
				? `branch ${replacing.sourceName}` : `PR #${replacing.sourceName}`;
			previous.append('This will replace ', sourceLink(replacing, previousName), '.');
			content.append(previous);
		}

		const returning = release && isMainInstalled(updateData);
		const explanation = document.createElement('p');
		if (requireTrust) {
			const reason = type === 'pr'
				? 'This pull request may not have been reviewed yet.'
				: type === 'tag' ? 'This tag doesn’t match a published release.'
				: 'This branch contains unreleased changes.';
			explanation.textContent = `${reason} Its code will run in Anki and could change your save or stop Ankimon from loading.`;
		} else if (release?.older) {
			explanation.textContent = `This version is older than ${updateData.version}. Newer features and save data may not work in it.`;
		} else if (returning) {
			explanation.textContent = 'Changes made since this release won’t be available after you switch back.';
		} else {
			explanation.textContent = 'Your save and settings stay in place. Restart Anki after installing.';
		}
		content.append(explanation);
		if (returning && name === updateData.compared_release && updateData.release_lost_commits?.length) {
			const changes = document.createElement('details');
			const summary = document.createElement('summary');
			summary.textContent = 'Changes missing from this release';
			const list = document.createElement('ul');
			list.className = 'commit-list lost-commit-list';
			renderCommits(list, updateData.release_lost_commits);
			changes.append(summary, list);
			content.append(changes);
		}
		if (updateData.git_clone) {
			const git = document.createElement('p');
			git.textContent = 'This changes your Git checkout. Your local branches and commits are kept.';
			content.append(git);
		}
		if (requireTrust || release?.older || returning) content.append(backupAdvice());
		showModal(
			`${action} ${label}?`, content, action,
			() => startInstall(sourceType, sourceName, progressKey),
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

	function installActiveBranch() {
		if (!updateData || !branchCanUpdate) return;
		if (selectedBranchView === 'main') {
			install('branch', 'main', 'pre-release');
		} else if (updateData.show_branch_views) {
			install('installed', 'current', 'developer-current', updateData.installed_pr?.title);
		}
	}

	window.onUpdateData = (data) => {
		updateData = data;
		if ([data.releases_error, data.main_error, data.branch_error].includes('rate_limited')) {
			accessPanel.open = true;
		}
		spriteCheckUpToDate = Boolean(data.sprite_check_up_to_date);
		renderVersion(data);
		const initialView = data.channel === 'main' ? 'pre-release' : data.channel;
		const view = selectedReleaseView || initialView || 'stable';
		// A refresh can change whether an installed source has updates. Keep
		// the shared commit list attached to whichever view is visible.
		if (!data.show_branch_views) switchDeveloperView('source');
		if (byId('panel-developer').classList.contains('active') && selectedDeveloperView === 'current') {
			switchDeveloperView('current');
		} else {
			if (view !== 'pre-release') renderBranch(data);
			switchReleaseView(view);
		}
		byId('branch-snooze').checked = Number(data.skip_until) > Date.now() / 1000;
		byId('sprites-snooze').checked = Boolean(data.sprite_snoozed);
		updateButtonStates();
		if (developerData) renderDeveloperTargets();
	};

	window.onDeveloperData = (data) => {
		developerData = data;
		if (Object.values(data.errors || {}).includes('rate_limited')) accessPanel.open = true;
		developerLoading = false;
		developerLoadFailed = false;
		setDeveloperStatus('');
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
			prLookupFailure = { number, status };
		}
		// Enter should pick the pull request that was typed, not a partial
		// match that held the highlight while the lookup ran.
		if (status === 'open' && data.pr) byId('source-target').dataset.activeValue = number;
		renderDeveloperTargets(false);
	};

	window.onDeveloperLoadFailed = (data) => {
		developerLoading = false;
		developerLoadFailed = true;
		if (!developerData) setDropdownLabel('source-target', 'Could not load sources');
		setDeveloperStatus(`Could not load developer options: ${data.message}`);
	};

	window.onUpdateLoadFailed = (data) => {
		setOperationStatus(`Could not check for updates: ${data.message}`);
		// Nothing else will resolve a line still showing the spinner.
		['latest-release-label', 'branch-status'].forEach((id) => {
			const line = byId(id);
			if (!line.classList.contains('checking')) return;
			line.classList.remove(...STATUS_TONES);
			line.classList.add('error');
			line.textContent = 'Could not check for updates';
		});
	};

	window.onUpdateCodeError = (data) => {
		setCodeError(data.message, data.traceback);
	};

	window.onUpdateOperation = (data) => {
		if (data.busy) busyOperations.add(data.kind);
		else busyOperations.delete(data.kind);
		if (data.busy && data.kind === 'load') setOperationStatus('Checking for updates');
		if (data.busy && data.kind === 'developer') {
			developerLoading = true;
			developerLoadFailed = false;
			setDeveloperStatus('Loading developer options');
		}
		if (!data.busy && data.kind === 'developer' && !developerData && !developerLoadFailed) {
			developerLoading = false;
			setDeveloperStatus('');
		}
		if (data.busy && data.kind === 'sprites-check') beginSpriteCheck();
		if (data.busy && data.kind === 'sprites-install') {
			setSpriteResult('');
			byId('sprites-progress').classList.remove('hidden');
			setSpriteProgress(0, 'Updating sprites');
		}
		if (!data.busy && data.kind === 'load' && !currentBusy()) setOperationStatus('', false);
		updateButtonStates();
	};

	window.onUpdateInstallStarted = (data) => {
		setOperationStatus('', false);
		setActiveProgressMessage(
			data.label ? `Downloading ${data.label}` : 'Preparing update',
		);
		setOperationProgress(0, true, !updateData || !updateData.git_clone);
	};

	window.onUpdateProgress = (data) => setOperationProgress(data.percent, true);
	window.onUpdateStatus = (data) => {
		setOperationStatus('', false);
		setActiveProgressMessage(data.message);
	};
	window.onSpritesCheckProgress = (data) => {
		setSpriteProgress(data.percent, data.message || 'Checking for sprite updates');
	};

	window.onUpdateFinished = (data) => {
		const progressMessage = data.success
			? `Update complete. ${(data.status || data.message || '')
				.replace(/^Update complete[.!]?\s*/i, '')}`.trim()
			: (data.message || 'Update failed.');
		setActiveProgressMessage(
			progressMessage,
			data.success ? 'complete' : 'failure',
		);
		setOperationStatus('', false);
		setOperationProgress(data.success ? 100 : 0, true);
		if (data.success) {
			showModal(
				'Update complete',
				'Restart Anki to use the new version.',
				'Close',
				null,
				{ showCancel: false },
			);
		} else {
			showModal('Update failed', data.message || 'The update failed.', 'Close', null, { showCancel: false });
		}
	};

	window.onSpritesChecked = (result) => {
		if (result.rate_limited) accessPanel.open = true;
		byId('sprites-install-btn').classList.add('hidden');
		spriteUpdateAvailable = result.status === 'update_available';
		spriteCheckUpToDate = result.status === 'up_to_date';
		const count = (paths) => (Array.isArray(paths) ? paths.length : 0);
		if (result.status === 'up_to_date') {
			setSpriteResult('Sprites are up to date', 'success');
		} else if (result.status === 'error') {
			setSpriteResult(
				result.rate_limited
					? RATE_LIMIT_MESSAGE
					: `Error checking updates: ${result.error}`,
				result.rate_limited ? 'rate-limit' : 'error',
			);
		} else if (spriteUpdateAvailable) {
			setSpriteResult('Sprite update available', 'warning', {
				added: count(result.added),
				modified: count(result.modified),
				deleted: count(result.deleted),
			});
			byId('sprites-install-btn').classList.remove('hidden');
		}
		updateButtonStates();
	};

	window.onSpritesCheckFailed = (data) => {
		const rateLimited = data.rate_limited;
		setSpriteResult(
			rateLimited
				? RATE_LIMIT_MESSAGE
				: `Error checking sprite updates: ${data.message}`,
			rateLimited ? 'rate-limit' : 'error',
		);
		spriteCheckUpToDate = false;
	};

	window.onSpriteProgress = (data) => {
		setSpriteProgress(data.percent);
	};

	window.onSpriteStatus = (data) => {
		setSpriteProgress(
			Number(byId('sprites-progress').querySelector('progress').value),
			data.message,
		);
	};

	window.onSpritesFinished = (data) => {
		spriteUpdateAvailable = false;
		byId('sprites-install-btn').classList.add('hidden');
		const message = data.success
			? `Update complete. ${data.message}`
			: `Update failed: ${data.message}`;
		setSpriteProgress(data.success ? 100 : Number(
			byId('sprites-progress').querySelector('progress').value,
		), message, data.success ? 'complete' : 'failure');
	};

	window.refreshUpdateManager = () => {
		if (bridge) bridge.loadData();
	};

	document.querySelectorAll('.update-tab-link').forEach((button) => {
		button.addEventListener('click', () => switchTab(button.dataset.tab));
	});
	byId('developer-warning-info').addEventListener('click', () => {
		showDeveloperWarningIfNeeded(true);
	});
	byId('developer-subtabs').querySelectorAll('[data-developer-view]').forEach((button) => {
		button.addEventListener('click', () => switchDeveloperView(button.dataset.developerView));
	});
	byId('release-subtabs').querySelectorAll('[data-release-view]').forEach((button) => {
		button.addEventListener('click', () => switchReleaseView(button.dataset.releaseView));
	});
	wireTabKeys(document.querySelector('.sidebar-nav'), '.update-tab-link', 'ArrowUp', 'ArrowDown');
	wireTabKeys(byId('release-subtabs'), '.branch-subtab', 'ArrowLeft', 'ArrowRight');
	wireTabKeys(byId('developer-subtabs'), '.branch-subtab', 'ArrowLeft', 'ArrowRight');
	// Initial state, before any switch function has run.
	document.querySelectorAll('.update-tab-link').forEach((button) => {
		markSidebarTab(button, button.classList.contains('active'));
	});
	document.querySelectorAll('.branch-subtab').forEach((button) => {
		markSubtab(button, button.classList.contains('active'));
	});

	document.querySelectorAll('.custom-select').forEach((dropdown) => wireDropdown(dropdown));
	document.addEventListener('click', () => closeDropdowns());
	document.addEventListener('keydown', (event) => {
		if (event.key === 'Escape') closeDropdowns();
	});
	renderSourceTypes();
	// Typing starts a new search, so its first match is highlighted rather
	// than the option kept from before; paging and reloads still keep it.
	byId('release-select').querySelector('.custom-select-search')
		.addEventListener('input', () => {
			releasePage = 0;
			byId('release-select').dataset.activeValue = '';
			renderReleaseOptions();
		});
	byId('pr-search').addEventListener('input', () => {
		sourcePage = 0;
		byId('source-target').dataset.activeValue = '';
		// A new search retries a lookup that failed (rate limit, offline).
		prLookupFailure = null;
		renderDeveloperTargets(false);
		schedulePullRequestLookup();
	});
	byId('pr-page-prev').addEventListener('click', () => {
		if (sourcePage > 0) {
			sourcePage -= 1;
			renderDeveloperTargets(false);
		}
	});
	byId('pr-page-next').addEventListener('click', () => {
		if (!byId('pr-page-next').disabled) {
			sourcePage += 1;
			renderDeveloperTargets(false);
		}
	});
	byId('release-page-prev').addEventListener('click', () => {
		if (releasePage > 0) {
			releasePage -= 1;
			renderReleaseOptions();
		}
	});
	byId('release-page-next').addEventListener('click', () => {
		if (!byId('release-page-next').disabled) {
			releasePage += 1;
			renderReleaseOptions();
		}
	});
	window.addEventListener('resize', syncDropdownScrollSpace);
	byId('github-link').addEventListener('click', () => {
		if (bridge) {
			bridge.openGitHub((opened) => {
				if (!opened) showToast('Could not open Ankimon on GitHub.', true);
			});
		}
	});

	byId('channel-switch').addEventListener('click', () => {
		const target = viewingChannel();
		if (!bridge || !updateData || channelSaving || currentBusy() || target === updateData.channel) return;
		channelSaving = true;
		updateButtonStates();
		bridge.setChannel(target, (saved) => {
			channelSaving = false;
			if (saved) {
				const returnFocus = document.activeElement === byId('channel-switch');
				updateData.channel = target;
				renderChannel();
				if (returnFocus) byId('release-subtabs').querySelector('.active').focus({ preventScroll: true });
			} else {
				showToast('Could not save the update channel. Try again.', true);
			}
			updateButtonStates();
		});
	});

	byId('branch-snooze').addEventListener('change', (event) => {
		if (bridge) {
			bridge.setBranchSnooze(event.target.checked, (saved) => {
				if (!saved) showToast('Could not save update snooze setting.', true);
			});
		}
	});

	byId('sprites-snooze').addEventListener('change', (event) => {
		if (bridge) {
			bridge.setSpriteSnooze(event.target.checked, (saved) => {
				if (!saved) showToast('Could not save sprite snooze setting.', true);
			});
		}
	});

	byId('branch-update-btn').addEventListener('click', installActiveBranch);
	byId('git-pull-btn').addEventListener('click', () => install('current', 'current', 'git'));
	byId('release-notes').addEventListener('click', () => {
		if (latestRelease) openGitHubTarget(sourceUrl('release', latestRelease.name), 'Could not open the release notes.');
	});
	byId('latest-release-btn').addEventListener('click', () => {
		if (latestRelease) install('release', latestRelease.name, 'release');
	});
	byId('release-install-btn').addEventListener('click', () => {
		if (channelReleases().some((release) => release.name === selectedRelease)) {
			install('release', selectedRelease, 'release');
		}
	});

	byId('developer-install-btn').addEventListener('click', () => {
		const source = selectedSourceType;
		const value = selectedTarget;
		if (!value || !developerData) return;
		const entry = source === 'pr'
			? pullRequestEntries().find((pr) => String(pr.number) === value)
			: source === 'branch'
				? (developerData.branches || []).find((branch) => branch.name === value)
				: (developerData.tags || []).find((tag) => tag.name === value);
		if (entry) install(source, value, 'developer-source', entry.title);
	});

	byId('sprites-check-btn').addEventListener('click', () => {
		if (!bridge || spriteCheckUpToDate) return;
		spriteUpdateAvailable = false;
		byId('sprites-install-btn').classList.add('hidden');
		beginSpriteCheck();
		bridge.checkSprites();
	});

	byId('sprites-install-btn').addEventListener('click', () => {
		if (!bridge) return;
		bridge.installSprites((result) => {
			if (result && result.success === false) showToast(result.message, true);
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
